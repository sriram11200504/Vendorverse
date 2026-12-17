"""End-to-end tests on the synthetic dataset (local memory backend, deterministic agent).

Run: cd backend && .venv/bin/python -m pytest -q
"""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ.update({"DATABASE_PATH": f"{_tmp}/t.db", "UPLOAD_DIR": f"{_tmp}/up", "MEMORY_BACKEND": "local",
                   "GROQ_API_KEY": "", "HINDSIGHT_API_KEY": ""})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from scripts.seed import seed  # noqa: E402

client = TestClient(app)

EXPECTED = {
    "S1_NFT-2627-0633.pdf": [],
    "S2_GPS-26-27-1302.pdf": ["price_mismatch"],
    "S3_NFT-2627-0641.pdf": ["quantity_mismatch"],
    "S4_SLIS-26-27-0335.pdf": ["duplicate_invoice"],
    "S5_GPS-26-27-1310.pdf": ["missing_po"],
    "S6_NFT-2627-0652.pdf": ["missing_grn"],
    "S7_GPS-26-27-1315.pdf": ["tax_rate_mismatch"],
    "S8_SLIS-26-27-0462.pdf": ["unexpected_line_item", "vendor_mismatch"],
}


@pytest.fixture(autouse=True)
def fresh():
    seed(with_memory=True)


def process(group, name):
    r = client.post(f"/api/samples/{group}/{name}/process")
    assert r.status_code == 200, r.text
    return r.json()["invoice"]


def test_health():
    h = client.get("/api/health").json()
    assert h["memory"]["backend"] == "local" and h["memory"]["is_hindsight"] is False


def test_seed_counts():
    k = client.get("/api/dashboard").json()["kpis"]
    assert k["total_invoices"] == 12 and k["exceptions_detected"] == 5 and k["resolved_exceptions"] == 4


@pytest.mark.parametrize("name,types", EXPECTED.items())
def test_scenarios(name, types):
    assert process("scenarios", name)["match_result"]["exception_types"] == types


def test_d1_freight_amount():
    inv = process("demo", "D1_SLIS-26-27-0418.pdf")
    ex = inv["match_result"]["exceptions"][0]
    assert ex["type"] == "unexpected_freight" and ex["difference"] == 30000.0
    assert inv["extracted"]["subtotal"] == 450000.0 and inv["extracted"]["taxable_value"] == 480000.0


def test_memory_changes_second_recommendation_and_isolation():
    d1 = process("demo", "D1_SLIS-26-27-0418.pdf")
    r1 = client.post(f"/api/invoices/{d1['id']}/investigate").json()
    # Godavari's freight history must not leak into Sri Lakshmi's investigation
    assert all(m["metadata"]["vendor_id"] == "V-1001" for m in r1["memory"]["memories"])
    assert not any(m["is_similar_incident"] for m in r1["memory"]["memories"])

    dec = client.post(f"/api/invoices/{d1['id']}/decision", json={
        "action": "approve", "reviewer": "Anitha Rao", "notes": "Freight not on PO", "final_outcome": "Credit note received",
        "credit_note_number": "CN-SLIS-0044", "credit_note_amount": 35400}).json()
    assert dec["memory"]["ok"] is True

    d2 = process("demo", "D2_SLIS-26-27-0457.pdf")
    r2 = client.post(f"/api/invoices/{d2['id']}/investigate").json()
    similar = [m for m in r2["memory"]["memories"] if m["is_similar_incident"]]
    assert similar and similar[0]["metadata"]["invoice_number"] == "SLIS/26-27/0418"
    assert r2["memory_changed_action"] is True
    assert r2["with_memory"]["recommendation"]["recommended_action"] == "request_credit_note"

    d3 = process("demo", "D3_KHPL-INV-0007.pdf")
    r3 = client.post(f"/api/invoices/{d3['id']}/investigate").json()
    assert all(m["metadata"]["vendor_id"] == "V-1004" for m in r3["memory"]["memories"])
    assert r3["memory_changed_action"] is False


def test_decision_guards():
    d1 = process("demo", "D1_SLIS-26-27-0418.pdf")
    assert client.post(f"/api/invoices/{d1['id']}/decision", json={"action": "approve", "reviewer": "AR"}).status_code == 422
    r = client.post(f"/api/invoices/{d1['id']}/decision", json={"action": "request_evidence", "reviewer": "AR", "notes": "Need freight proof"}).json()
    assert r["memory"]["skipped"] is True  # interim actions are not retained as outcomes


def test_upload_validation_and_duplicate_file():
    assert client.post("/api/invoices/upload", files={"file": ("x.txt", b"hello", "text/plain")}).status_code == 415
    assert client.post("/api/invoices/upload", files={"file": ("x.pdf", b"not a pdf", "application/pdf")}).status_code == 415
    pdf = (Path(__file__).resolve().parents[2] / "data/invoices/scenarios/S1_NFT-2627-0633.pdf").read_bytes()
    assert client.post("/api/invoices/upload", files={"file": ("a.pdf", pdf, "application/pdf")}).status_code == 200
    assert client.post("/api/invoices/upload", files={"file": ("a.pdf", pdf, "application/pdf")}).status_code == 409


def test_insights_leakage_and_vendor_dna():
    ins = client.get("/api/insights").json()
    lk = ins["leakage"]
    # seed: credit notes CN-SLIS-0031 (3,304), CN-GPS-0092 (14,632), CN-GPS-0107 (11,564); duplicate rejected (66,670)
    assert lk["recovered_credit_notes"] == 29500.0 and lk["credit_notes"] == 3
    assert lk["blocked_rejections"] == 66670.0 and lk["protected_total"] == 96170.0
    dna = {v["id"]: v for v in ins["vendors"]}
    assert dna["V-1002"]["repeat_patterns"][0]["type"] == "unexpected_freight"
    assert dna["V-1004"]["watch_level"] == "new"
    assert ins["growth"][-1]["total"] >= 11


def test_deja_vu_only_same_vendor_after_resolution():
    d1 = process("demo", "D1_SLIS-26-27-0418.pdf")
    # Godavari's freight history must not show up as Sri Lakshmi precedent
    assert client.get(f"/api/invoices/{d1['id']}/deja-vu").json()["precedents"] == []
    client.post(f"/api/invoices/{d1['id']}/decision", json={
        "action": "approve", "reviewer": "Anitha Rao", "notes": "Freight not on PO", "final_outcome": "Credit note received",
        "credit_note_number": "CN-SLIS-0044", "credit_note_amount": 35400})
    d2 = process("demo", "D2_SLIS-26-27-0457.pdf")
    prec = client.get(f"/api/invoices/{d2['id']}/deja-vu").json()["precedents"]
    assert prec[0]["invoice_number"] == "SLIS/26-27/0418" and prec[0]["credit_note_number"] == "CN-SLIS-0044"
    q = client.get("/api/insights").json()["queue"]
    assert any(x["id"] == d2["id"] and x["precedents"] for x in q)


def test_ask_requires_vendor_and_is_honest_on_local():
    r = client.post("/api/ask", json={"question": "Who over-charges freight?"}).json()
    assert r["needs_vendor"] is True
    r = client.post("/api/ask", json={"question": "How do we handle Godavari freight?"}).json()
    assert r["vendor"]["id"] == "V-1002" and r["detected_vendor"] is True
    assert r["answer"] is None and r["reflect_ok"] is False  # reflect is Hindsight-only; never faked locally
    assert all(m["metadata"]["vendor_id"] == "V-1002" for m in r["memories"])
    assert client.post("/api/ask", json={"question": "hello there", "vendor_id": "V-9999"}).status_code == 404


TESTING_EXPECTED = {
    "T01_GPS-26-27-1338.pdf": ["unexpected_freight"],
    "T02_SLIS-26-27-0471.pdf": ["price_mismatch"],
    "T03_NFT-2627-0668.pdf": ["freight_over_allowance"],
    "T04_NFT-2627-0672.pdf": ["possible_duplicate"],
    "T05_KHPL-INV-0011.pdf": [],
    "T06_KHPL-INV-0014.pdf": ["unexpected_freight", "price_mismatch"],
    "T07_NFT-2627-0675.pdf": ["unexpected_line_item"],
    "T08_CEC-2026-1183.pdf": ["missing_po", "unknown_vendor"],
    "T09_SLIS-26-27-0479.pdf": ["arithmetic_error"],
    "T10_GPS-26-27-1344.pdf": ["quantity_mismatch"],
    "T11_SLIS-26-27-0483.pdf": [],
}


@pytest.mark.parametrize("name,types", TESTING_EXPECTED.items())
def test_testing_pack(name, types):
    inv = process("testing", name)
    assert sorted(inv["match_result"]["exception_types"]) == sorted(types)


def test_testing_pack_deja_vu():
    t01 = process("testing", "T01_GPS-26-27-1338.pdf")
    prec = client.get(f"/api/invoices/{t01['id']}/deja-vu").json()["precedents"]
    assert [p["credit_note_number"] for p in prec] == ["CN-GPS-0107", "CN-GPS-0092"]


NEW_VENDOR_PDF = Path(__file__).resolve().parents[2] / "data" / "invoices" / "new_vendors" / "N01_BST-26-27-0193.pdf"


def _upload(path):
    r = client.post("/api/invoices/upload", files={"file": (path.name, path.read_bytes(), "application/pdf")})
    assert r.status_code == 200, r.text
    return r.json()["invoice"]


@pytest.mark.skipif(not NEW_VENDOR_PDF.exists(), reason="new-vendor sample PDFs not generated")
def test_onboard_new_vendor_from_invoice():
    inv = _upload(NEW_VENDOR_PDF)
    assert inv["vendor_id"] is None and "unknown_vendor" in inv["match_result"]["exception_types"]
    prop = client.get(f"/api/invoices/{inv['id']}/vendor-proposal").json()
    assert prop["prefill"]["gstin"] == "36AAJFB6612D1Z4" and prop["prefill"]["city"] == "Secunderabad" and prop["can_onboard"]
    v = {**prop["prefill"], "freight_terms": prop["options"]["freight_terms"][0]}
    # category is not on the invoice: the reviewer must supply it
    assert client.post(f"/api/invoices/{inv['id']}/onboard-vendor", json={"reviewer": "Anitha Rao", "vendor": v}).status_code == 422
    r = client.post(f"/api/invoices/{inv['id']}/onboard-vendor",
                    json={"reviewer": "Anitha Rao", "vendor": {**v, "category": "Steel plates", "contact_name": "S. Reddy"}}).json()
    vid = r["vendor"]["id"]
    assert vid == "V-1005" and r["memory"]["ok"] is True
    assert r["linked"][0]["before"] == ["missing_po", "unknown_vendor"] and r["linked"][0]["after"] == ["missing_po"]
    assert r["invoice"]["invoice"]["vendor_id"] == vid and r["invoice"]["onboarding"][0]["reviewer"] == "Anitha Rao"
    # vendor now has history: profile, onboarding record and a remembered profile fact
    prof = client.get(f"/api/vendors/{vid}").json()
    assert prof["stats"]["invoices"] == 1 and prof["onboarding"][0]["invoice_id"] == inv["id"]
    mems = client.get(f"/api/vendors/{vid}/memories").json()["items"]
    assert any("NEW VENDOR" in m["text"] for m in mems)
    # cannot onboard the same invoice twice; same GSTIN cannot be added twice
    assert client.get(f"/api/invoices/{inv['id']}/vendor-proposal").status_code == 409


def test_onboarding_blocks_existing_gstin():
    t08 = process("testing", "T08_CEC-2026-1183.pdf")
    prop = client.get(f"/api/invoices/{t08['id']}/vendor-proposal").json()
    v = {**prop["prefill"], "gstin": "36AAKFS4821K1Z5", "category": "x", "freight_terms": "y", "payment_terms": "Net 30 days"}
    r = client.post(f"/api/invoices/{t08['id']}/onboard-vendor", json={"reviewer": "Anitha Rao", "vendor": v})
    assert r.status_code == 409 and r.json()["detail"]["vendor"]["id"] == "V-1001"


JOURNEY_EXPECTED = {"J02": ["price_mismatch"], "J03": ["duplicate_invoice"], "J04": ["unexpected_freight"], "J05": ["quantity_mismatch"],
                    "J06": ["arithmetic_error"], "J07": ["unexpected_line_item"], "J08": ["missing_grn"], "J09": ["price_mismatch"],
                    "J10": ["vendor_mismatch"], "J11": []}


def test_new_vendor_journey():
    samples = {s["key"]: s["name"] for s in client.get("/api/samples").json() if s["group"] == "new_vendor"}
    assert len(samples) == 11
    j1 = process("new_vendor", samples["J01"])
    assert j1["match_result"]["exception_types"] == ["unknown_vendor"]
    prop = client.get(f"/api/invoices/{j1['id']}/vendor-proposal").json()
    assert len(prop["waiting_pos"]) == 10
    r = client.post(f"/api/invoices/{j1['id']}/onboard-vendor", json={"reviewer": "Anitha Rao", "vendor": {
        **prop["prefill"], "category": "Hydraulic spares", "freight_terms": prop["options"]["freight_terms"][0]}}).json()
    vid = r["vendor"]["id"]
    assert len(r["claimed_pos"]) == 10 and r["invoice"]["invoice"]["status"] == "matched"
    got = {}
    for k in sorted(JOURNEY_EXPECTED):
        inv = process("new_vendor", samples[k])
        assert inv["vendor_id"] == vid
        got[k] = inv
        assert inv["match_result"]["exception_types"] == JOURNEY_EXPECTED[k], k
        if k == "J02":  # resolve the first price mistake so J09 can recall it
            assert client.post(f"/api/invoices/{inv['id']}/decision", json={
                "action": "approve", "reviewer": "Anitha Rao", "notes": "Billed above PO price",
                "final_outcome": "Vendor issued credit note for the price difference", "credit_note_number": "CN-NHT-0001",
                "credit_note_amount": 2950}).status_code == 200
    dv = client.get(f"/api/invoices/{got['J09']['id']}/deja-vu").json()
    assert any("CN-NHT-0001" in str(p) for p in (dv.get("precedents") or dv.get("items") or [dv]))
