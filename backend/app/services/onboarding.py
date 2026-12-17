"""New-vendor onboarding from an invoice: propose -> human review/edit -> add to vendor master -> re-check invoices -> remember.

Nothing is added automatically. The proposal is pre-filled only from what is printed on the invoice PDF; fields that the
invoice does not contain (category, freight terms) must be entered by the reviewer. Every edit is recorded.
"""
from __future__ import annotations

import difflib
import re
from datetime import date
from pathlib import Path
from typing import Any

import pymupdf as fitz

from .. import db
from .matching import three_way_match
from .memory import memory
from .pipeline import (FINAL_STATUSES, WorkflowError, _invoice_row, _norm_name, _prior_invoices, all_vendors,
                       compose_resolution_memory, get_grns, get_invoice_detail, get_po, get_vendor, resolve_vendor)

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
STATES = {
    "01": "Jammu & Kashmir", "03": "Punjab", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh",
    "24": "Gujarat", "27": "Maharashtra", "29": "Karnataka", "30": "Goa", "32": "Kerala", "33": "Tamil Nadu",
    "36": "Telangana", "37": "Andhra Pradesh",
}
FREIGHT_OPTIONS = [
    "FOR Destination - freight included in unit price",
    "Ex-Works - freight billed at actuals up to the PO freight allowance",
    "Freight billed separately as agreed per PO",
]
PAYMENT_OPTIONS = ["Net 15 days", "Net 30 days", "Net 45 days", "Net 60 days", "Advance"]
REQUIRED = ["name", "gstin", "address", "city", "category", "payment_terms", "freight_terms"]


class Conflict(Exception):
    def __init__(self, message: str, vendor: dict[str, Any] | None = None):
        super().__init__(message)
        self.vendor = vendor


def _is_unknown(inv: dict[str, Any]) -> bool:
    return not inv["vendor_id"]


def _header_from_pdf(inv_id: str) -> dict[str, Any]:
    """Address lines and e-mail printed above the invoice title (text layer only; nothing is inferred)."""
    row = db.query_one("SELECT file_path FROM invoices WHERE id = ?", (inv_id,))
    if not row or not row["file_path"] or not Path(row["file_path"]).exists():
        return {}
    with fitz.open(row["file_path"]) as doc:
        lines = [ln.strip() for ln in doc[0].get_text("text").splitlines() if ln.strip()]
    address, email = [], None
    for ln in lines[1:12]:
        if re.match(r"(TAX\s+)?INVOICE$", ln, re.I):
            break
        if m := re.match(r"e-?mail\s*[:\-]\s*(\S+@\S+)", ln, re.I):
            email = m.group(1)
            continue
        if re.match(r"GSTIN", ln, re.I):
            continue
        address.append(ln)
    city = state = pincode = None
    if address and (m := re.match(r"\s*([^,]+),\s*([A-Za-z &]+?)\s+(\d{6})\s*$", address[-1])):
        city, state, pincode = m.group(1).strip(), m.group(2).strip(), m.group(3)
    return {"address": address, "email": email, "city": city, "state": state, "pincode": pincode}


def _net_days(terms: str | None) -> int | None:
    m = re.search(r"(\d+)", terms or "")
    return int(m.group(1)) if m else (0 if (terms or "").lower().startswith("advance") else None)


def _next_vendor_id() -> str:
    nums = [int(m.group(1)) for v in all_vendors() if (m := re.match(r"V-(\d+)$", v["id"]))]
    return f"V-{(max(nums) + 1) if nums else 1001}"


def _same_vendor_invoices(name: str | None, gstin: str | None) -> list[dict[str, Any]]:
    """Other unknown-vendor invoices that carry the same GSTIN (or, without GSTIN, the same name)."""
    out = []
    for r in db.query("SELECT id, invoice_number, invoice_date, total_amount, status, extracted FROM invoices WHERE vendor_id IS NULL"):
        ext = db.loads(r.pop("extracted"), {}) or {}
        if (gstin and ext.get("vendor_gstin") == gstin) or (not gstin and name and _norm_name(ext.get("vendor_name")) == _norm_name(name)):
            out.append(r)
    return out


def _waiting_pos(gstin: str | None) -> list[dict[str, Any]]:
    """POs procurement raised for a vendor that is not in the vendor master yet (vendor_id empty, GSTIN on the PO)."""
    if not gstin:
        return []
    out = []
    for r in db.query("SELECT po_number, po_date, data FROM purchase_orders WHERE vendor_id = ''"):
        d = db.loads(r["data"], {}) or {}
        if (d.get("vendor_gstin") or "").upper() == gstin.upper():
            out.append({"po_number": r["po_number"], "po_date": r["po_date"],
                        "value": round(sum(l["quantity"] * l["unit_price"] for l in d.get("lines", [])), 2)})
    return out


def _claim_pos(gstin: str, vendor_id: str) -> list[str]:
    claimed = [p["po_number"] for p in _waiting_pos(gstin)]
    with db.tx() as c:
        for po_no in claimed:
            row = c.execute("SELECT data FROM purchase_orders WHERE po_number=?", (po_no,)).fetchone()
            d = {**db.loads(row[0], {}), "vendor_id": vendor_id}
            c.execute("UPDATE purchase_orders SET vendor_id=?, data=? WHERE po_number=?", (vendor_id, db.dumps(d), po_no))
    return claimed


def run_checks(name: str | None, gstin: str | None, state: str | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    checks: list[dict[str, Any]] = []
    vendors = all_vendors()
    ok_fmt = bool(gstin and GSTIN_RE.match(gstin))
    checks.append({"id": "gstin_format", "label": "GSTIN format is valid", "ok": ok_fmt, "blocking": True,
                   "detail": gstin or "No GSTIN found on the invoice"})
    if ok_fmt:
        st = STATES.get(gstin[:2])
        if st and state:
            same = st.lower() == state.lower()
            checks.append({"id": "gstin_state", "label": "GSTIN state matches the address", "ok": same, "blocking": False,
                           "detail": f"GSTIN code {gstin[:2]} = {st}; address says {state}"})
        dup = next((v for v in vendors if v.get("gstin") == gstin), None)
        checks.append({"id": "gstin_unique", "label": "GSTIN is not already in the vendor database", "ok": dup is None, "blocking": True,
                       "detail": f"Already registered as {dup['name']} ({dup['id']})" if dup else "No existing vendor has this GSTIN"})
        pan = gstin[2:12]
        same_pan = [v for v in vendors if (v.get("gstin") or "")[2:12] == pan and v.get("gstin") != gstin]
        checks.append({"id": "pan_unique", "label": "No other registration of the same company (PAN)", "ok": not same_pan, "blocking": False,
                       "detail": ", ".join(f"{v['name']} ({v['id']})" for v in same_pan) or f"PAN {pan} is new"})
    similar = []
    if name:
        for v in vendors:
            ratio = difflib.SequenceMatcher(None, _norm_name(name), _norm_name(v["name"])).ratio()
            if ratio >= 0.72:
                similar.append({"id": v["id"], "name": v["name"], "gstin": v.get("gstin"), "similarity": round(ratio, 2)})
    checks.append({"id": "name_unique", "label": "No vendor with a similar name", "ok": not similar, "blocking": False,
                   "detail": ", ".join(f"{s['name']} ({int(s['similarity'] * 100)}% similar)" for s in similar) or "Name is new"})
    return checks, similar


def proposal(inv_id: str) -> dict[str, Any]:
    inv = _invoice_row(inv_id)
    if not _is_unknown(inv):
        raise WorkflowError(f"Invoice {inv_id} is already linked to vendor {inv['vendor_id']}")
    ext = inv["extracted"] or {}
    head = _header_from_pdf(inv_id)
    gstin = (ext.get("vendor_gstin") or "").upper() or None
    state = head.get("state") or (STATES.get(gstin[:2]) if gstin else None)
    prefill = {
        "name": ext.get("vendor_name"), "gstin": gstin, "address": head.get("address") or [], "city": head.get("city"),
        "state": state, "pincode": head.get("pincode"), "contact_email": head.get("email"), "contact_name": None,
        "payment_terms": ext.get("payment_terms"), "freight_terms": None, "category": None,
        "supplier_code": ext.get("vendor_id"),
    }
    source = {k: ("invoice PDF" if v else "needs input") for k, v in prefill.items()}
    checks, similar = run_checks(prefill["name"], gstin, state)
    items = [li.get("description") for li in ext.get("line_items") or [] if li.get("description")]
    return {
        "invoice_id": inv_id, "invoice_number": inv["invoice_number"], "next_vendor_id": _next_vendor_id(),
        "prefill": prefill, "source": source, "checks": checks, "similar_vendors": similar,
        "can_onboard": all(c["ok"] for c in checks if c["blocking"]),
        "items_billed": items, "freight_on_invoice": ext.get("freight") or 0,
        "will_link": _same_vendor_invoices(prefill["name"], gstin),
        "waiting_pos": _waiting_pos(gstin),
        "options": {"freight_terms": FREIGHT_OPTIONS, "payment_terms": PAYMENT_OPTIONS},
        "required": REQUIRED,
    }


def _rematch(inv_id: str) -> dict[str, Any]:
    inv = _invoice_row(inv_id)
    ext = inv["extracted"]
    before = inv["match_result"].get("exception_types", [])
    vendor, issues = resolve_vendor(ext)
    po = get_po(ext.get("po_number"))
    match = three_way_match(ext, vendor, issues, po, get_grns(po["po_number"]) if po else [], _prior_invoices(inv_id))
    status = inv["status"]
    if status in ("exception", "matched"):
        status = "matched" if match["status"] == "matched" else "exception"
    with db.tx() as c:
        c.execute("UPDATE invoices SET vendor_id=?, vendor_name=?, match_result=?, status=?, updated_at=? WHERE id=?",
                  (vendor["id"] if vendor else None, vendor["name"] if vendor else inv["vendor_name"], db.dumps(match), status,
                   db.now_iso(), inv_id))
    return {"id": inv_id, "invoice_number": inv["invoice_number"], "vendor_id": vendor["id"] if vendor else None,
            "before": before, "after": match.get("exception_types", []), "status": status}


def _retain_past_decision(inv_id: str) -> dict[str, Any] | None:
    """A final decision taken while the vendor was unknown was not remembered; remember it now that the vendor is known."""
    d = db.query_one("SELECT * FROM decisions WHERE invoice_id=? AND action IN ('approve','reject') AND retained=0 ORDER BY id DESC LIMIT 1",
                     (inv_id,))
    if not d:
        return None
    inv = _invoice_row(inv_id)
    vendor = get_vendor(inv["vendor_id"])
    content, meta = compose_resolution_memory(inv, vendor, d, None)
    doc_id = f"resolution-{inv_id}"
    res = memory.retain(vendor_id=vendor["id"], content=content, document_id=doc_id, metadata=meta, timestamp=d["created_at"],
                        context="Accounts payable invoice resolution confirmed by a human reviewer (retained after vendor onboarding)",
                        invoice_id=inv_id, extra_tags=["type:resolution"])
    with db.tx() as c:
        c.execute("UPDATE decisions SET retained=?, memory_document_id=?, memory_error=? WHERE id=?",
                  (int(res["ok"]), doc_id, res.get("error"), d["id"]))
    return {"invoice_id": inv_id, "ok": res["ok"], "error": res.get("error")}


def onboard(inv_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    reviewer = (payload.get("reviewer") or "").strip()
    if not reviewer:
        raise WorkflowError("Reviewer name is required")
    prop = proposal(inv_id)
    f = {k: (v.strip() if isinstance(v, str) else v) for k, v in (payload.get("vendor") or {}).items()}
    f["gstin"] = (f.get("gstin") or "").upper()
    if isinstance(f.get("address"), str):
        f["address"] = [ln.strip() for ln in f["address"].splitlines() if ln.strip()]
    missing = [k for k in REQUIRED if not f.get(k)]
    if missing:
        raise WorkflowError("Please fill in: " + ", ".join(k.replace("_", " ") for k in missing))
    checks, _ = run_checks(f["name"], f["gstin"], f.get("state"))
    blocking = [c for c in checks if c["blocking"] and not c["ok"]]
    if blocking:
        existing = next((v for v in all_vendors() if v.get("gstin") == f["gstin"]), None)
        if existing:
            raise Conflict(f"{existing['name']} ({existing['id']}) already has GSTIN {f['gstin']}. Link the invoice to that vendor instead.",
                           existing)
        raise WorkflowError("; ".join(f"{c['label']}: {c['detail']}" for c in blocking))

    vid = _next_vendor_id()
    today = date.today().isoformat()
    vendor = {
        "id": vid, "name": f["name"], "city": f["city"], "state": f.get("state"), "pincode": f.get("pincode"), "address": f["address"],
        "gstin": f["gstin"], "category": f["category"], "payment_terms": f["payment_terms"], "net_days": _net_days(f["payment_terms"]),
        "freight_terms": f["freight_terms"], "contact_name": f.get("contact_name") or "Not provided",
        "contact_email": f.get("contact_email") or "Not provided", "supplier_code": f.get("supplier_code"),
        "onboarded_on": today, "onboarded_from_invoice": inv_id, "onboarded_by": reviewer, "onboarding_source": "invoice_review",
    }
    edits = [{"field": k, "from_invoice": prop["prefill"].get(k), "approved": vendor.get(k)}
             for k in ("name", "gstin", "address", "city", "state", "pincode", "contact_email", "payment_terms", "supplier_code")
             if (prop["prefill"].get(k) or None) != (vendor.get(k) or None)]
    with db.tx() as c:
        c.execute("INSERT INTO vendors(id, name, gstin, data) VALUES (?,?,?,?)", (vid, vendor["name"], vendor["gstin"], db.dumps(vendor)))

    # POs procurement raised before the vendor existed now belong to it.
    claimed = _claim_pos(vendor["gstin"], vid)
    if claimed:
        vendor["purchase_orders_claimed"] = claimed
        with db.tx() as c:
            c.execute("UPDATE vendors SET data=? WHERE id=?", (db.dumps(vendor), vid))

    # Re-check this invoice and any other unknown invoices from the same GSTIN, now that the vendor exists.
    targets = [inv_id] + [w["id"] for w in prop["will_link"] if w["id"] != inv_id]
    linked = [_rematch(i) for i in targets]
    past = [r for r in (_retain_past_decision(i) for i in targets) if r]

    content = (
        f"VENDOR MASTER FACT (verified business data): {vendor['name']} (vendor_id {vid}), GSTIN {vendor['gstin']}, located in "
        f"{vendor['city']}{', ' + vendor['state'] if vendor.get('state') else ''}, supplies {vendor['category']} to Deccan Precision Components. "
        f"Payment terms: {vendor['payment_terms']}. Freight terms: {vendor['freight_terms']}. "
        f"NEW VENDOR: onboarded on {today} by {reviewer} after reviewing their first invoice "
        f"{prop['invoice_number']}; no purchase or exception history existed before this date."
    )
    mem = memory.retain(vendor_id=vid, content=content, document_id=f"vendor-profile-{vid}", context="Vendor master data record (new vendor onboarding)",
                        metadata={"record_type": "vendor_master_fact", "vendor_name": vendor["name"], "onboarded_from_invoice": inv_id,
                                  "onboarded_by": reviewer},
                        timestamp=db.now_iso(), invoice_id=inv_id, extra_tags=["type:vendor_profile"])
    with db.tx() as c:
        c.execute("INSERT INTO vendor_onboarding(vendor_id, invoice_id, reviewer, extracted, approved, edits, checks, linked_invoices, "
                  "memory_ok, memory_error, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (vid, inv_id, reviewer, db.dumps(prop["prefill"]), db.dumps(vendor), db.dumps(edits), db.dumps(checks),
                   db.dumps(linked), int(mem["ok"]), mem.get("error"), db.now_iso()))
    return {"vendor": vendor, "edits": edits, "linked": linked, "claimed_pos": claimed, "past_decisions_retained": past,
            "memory": {"ok": mem["ok"], "error": mem.get("error"), "backend": mem.get("backend")},
            "invoice": get_invoice_detail(inv_id)}


def link_existing(inv_id: str, vendor_id: str, reviewer: str) -> dict[str, Any]:
    """The reviewer says this invoice belongs to a vendor that already exists (e.g. GSTIN conflict). Re-check against that vendor."""
    v = get_vendor(vendor_id)
    if not v:
        raise WorkflowError("Vendor not found")
    inv = _invoice_row(inv_id)
    if inv["status"] in FINAL_STATUSES:
        raise WorkflowError("Final invoices cannot be re-linked")
    ext = {**inv["extracted"], "vendor_id": v["id"]}  # the reviewer's identification
    with db.tx() as c:
        c.execute("UPDATE invoices SET extracted=? WHERE id=?", (db.dumps(ext), inv_id))
    res = _rematch(inv_id)
    with db.tx() as c:
        c.execute("INSERT INTO vendor_onboarding(vendor_id, invoice_id, reviewer, extracted, approved, edits, checks, linked_invoices, "
                  "memory_ok, memory_error, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (v["id"], inv_id, reviewer, db.dumps(inv["extracted"]), db.dumps({"linked_to_existing": v["id"]}), "[]", "[]",
                   db.dumps([res]), 0, None, db.now_iso()))
    return {"vendor": v, "linked": [res], "invoice": get_invoice_detail(inv_id)}


def history(vendor_id: str | None = None, invoice_id: str | None = None) -> list[dict[str, Any]]:
    q, args = "SELECT * FROM vendor_onboarding WHERE 1=1", []
    if vendor_id:
        q += " AND vendor_id=?"; args.append(vendor_id)
    if invoice_id:
        q += " AND (invoice_id=? OR linked_invoices LIKE ?)"; args += [invoice_id, f'%"{invoice_id}"%']
    rows = db.query(q + " ORDER BY id", tuple(args))
    for r in rows:
        for k in ("extracted", "approved", "edits", "checks", "linked_invoices"):
            r[k] = db.loads(r[k], None)
    return rows
