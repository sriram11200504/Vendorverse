"""Business workflow: ingest -> match -> investigate (recall + reason) -> human decision -> retain."""
from __future__ import annotations

import hashlib
import re
import uuid
from datetime import date
from typing import Any

from .. import db
from ..config import settings
from . import agent
from .extraction import extract_invoice
from .matching import three_way_match
from .memory import memory

FINAL_STATUSES = {"approved", "rejected"}
OPEN_REVIEW_STATUSES = {"exception", "pending_review", "under_investigation", "awaiting_evidence"}
DECISION_STATUS = {"approve": "approved", "reject": "rejected", "request_evidence": "awaiting_evidence",
                   "under_investigation": "under_investigation"}
DECISION_LABEL = {"approve": "APPROVED", "reject": "REJECTED", "request_evidence": "ADDITIONAL EVIDENCE REQUESTED",
                  "under_investigation": "MARKED UNDER INVESTIGATION"}


class DuplicateFile(Exception):
    def __init__(self, invoice_id: str):
        super().__init__(invoice_id)
        self.invoice_id = invoice_id


class WorkflowError(Exception):
    pass


# --------------------------------------------------------------------------- lookups

def get_vendor(vendor_id: str | None) -> dict[str, Any] | None:
    if not vendor_id:
        return None
    row = db.query_one("SELECT data FROM vendors WHERE id = ?", (vendor_id,))
    return db.loads(row["data"]) if row else None


def all_vendors() -> list[dict[str, Any]]:
    return [db.loads(r["data"]) for r in db.query("SELECT data FROM vendors ORDER BY id")]


def get_po(po_number: str | None) -> dict[str, Any] | None:
    if not po_number:
        return None
    row = db.query_one("SELECT data FROM purchase_orders WHERE upper(po_number) = upper(?)", (po_number,))
    return db.loads(row["data"]) if row else None


def get_grns(po_number: str | None) -> list[dict[str, Any]]:
    if not po_number:
        return []
    return [db.loads(r["data"]) for r in db.query("SELECT data FROM grns WHERE upper(po_number) = upper(?) ORDER BY received_date", (po_number,))]


def _norm_name(s: str | None) -> str:
    s = (s or "").lower()
    s = re.sub(r"\b(pvt|private|ltd|limited|llp|co|company|and|the)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


def resolve_vendor(ext: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Identify the vendor from code, GSTIN and name; report any disagreement instead of guessing."""
    vendors = all_vendors()
    code = (ext.get("vendor_id") or "").upper()
    by_code = next((v for v in vendors if code and (v["id"].upper() == code or (v.get("supplier_code") or "").upper() == code)), None)
    by_gstin = next((v for v in vendors if ext.get("vendor_gstin") and v.get("gstin") == ext["vendor_gstin"]), None)
    by_name = next((v for v in vendors if ext.get("vendor_name") and _norm_name(v["name"]) == _norm_name(ext["vendor_name"])), None)
    vendor = by_code or by_gstin or by_name
    issues: list[str] = []
    if vendor:
        if by_code and by_gstin and by_code["id"] != by_gstin["id"]:
            issues.append(f"Vendor code {ext['vendor_id']} belongs to {by_code['name']} but GSTIN {ext['vendor_gstin']} belongs to {by_gstin['name']}")
        elif ext.get("vendor_gstin") and vendor.get("gstin") and ext["vendor_gstin"] != vendor["gstin"]:
            issues.append(f"GSTIN on invoice ({ext['vendor_gstin']}) differs from vendor master ({vendor['gstin']})")
        if ext.get("vendor_name") and _norm_name(ext["vendor_name"]) != _norm_name(vendor["name"]):
            issues.append(f"Name on invoice '{ext['vendor_name']}' differs from vendor master '{vendor['name']}'")
    return vendor, issues


def _prior_invoices(exclude_id: str | None = None) -> list[dict[str, Any]]:
    return db.query("SELECT id, vendor_id, invoice_number, invoice_date, total_amount, status FROM invoices WHERE id != ? ORDER BY created_at",
                    (exclude_id or "",))


def _next_invoice_id() -> str:
    row = db.query_one("SELECT id FROM invoices WHERE id LIKE 'INV-%' ORDER BY id DESC LIMIT 1")
    n = int(row["id"].split("-")[1]) + 1 if row else 1001
    return f"INV-{n:05d}"


# --------------------------------------------------------------------------- ingest

def process_document(pdf_bytes: bytes, file_name: str, source: str = "upload", created_at: str | None = None,
                     forced_status: str | None = None) -> dict[str, Any]:
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    if source == "upload":
        existing = db.query_one("SELECT id FROM invoices WHERE file_sha256 = ? AND source = 'upload'", (sha,))
        if existing:
            raise DuplicateFile(existing["id"])

    ext = extract_invoice(pdf_bytes)
    vendor, vendor_issues = resolve_vendor(ext)
    po = get_po(ext.get("po_number"))
    grns = get_grns(po["po_number"]) if po else []
    inv_id = _next_invoice_id()
    match = three_way_match(ext, vendor, vendor_issues, po, grns, _prior_invoices(inv_id))
    status = forced_status or ("matched" if match["status"] == "matched" else "exception")

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    path = settings.upload_dir / f"{inv_id}.pdf"
    path.write_bytes(pdf_bytes)
    ts = created_at or db.now_iso()
    with db.tx() as c:
        c.execute(
            "INSERT INTO invoices(id, vendor_id, vendor_name, invoice_number, invoice_date, po_number, total_amount, status, source, "
            "file_name, file_path, file_sha256, extracted, match_result, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (inv_id, vendor["id"] if vendor else None, vendor["name"] if vendor else ext.get("vendor_name"), ext.get("invoice_number"),
             ext.get("invoice_date"), ext.get("po_number"), ext.get("total_amount"), status, source, file_name, str(path), sha,
             db.dumps(ext), db.dumps(match), ts, ts),
        )
    return get_invoice_detail(inv_id)


# --------------------------------------------------------------------------- read models

def _invoice_row(inv_id: str) -> dict[str, Any]:
    row = db.query_one("SELECT * FROM invoices WHERE id = ?", (inv_id,))
    if not row:
        raise WorkflowError(f"Invoice {inv_id} not found")
    row["extracted"] = db.loads(row["extracted"], {})
    row["match_result"] = db.loads(row["match_result"], {})
    row.pop("file_path", None)
    return row


def latest_investigation(inv_id: str) -> dict[str, Any] | None:
    row = db.query_one("SELECT * FROM investigations WHERE invoice_id = ? ORDER BY created_at DESC LIMIT 1", (inv_id,))
    return {**db.loads(row["result"]), "id": row["id"], "created_at": row["created_at"]} if row else None


def get_invoice_detail(inv_id: str) -> dict[str, Any]:
    inv = _invoice_row(inv_id)
    po = get_po(inv["po_number"])
    return {
        "invoice": inv,
        "vendor": get_vendor(inv["vendor_id"]),
        "purchase_order": po,
        "grns": get_grns(po["po_number"]) if po else [],
        "investigation": latest_investigation(inv_id),
        "decisions": db.query("SELECT * FROM decisions WHERE invoice_id = ? ORDER BY id", (inv_id,)),
        "memory_events": db.query("SELECT id, created_at, operation, backend, success, error, latency_ms FROM memory_events "
                                  "WHERE invoice_id = ? ORDER BY id", (inv_id,)),
        "onboarding": _onboarding_rows("(invoice_id = ? OR linked_invoices LIKE ?)", (inv_id, f'%"{inv_id}"%')),
    }


def _onboarding_rows(where: str, args: tuple) -> list[dict[str, Any]]:
    rows = db.query(f"SELECT id, vendor_id, invoice_id, reviewer, edits, linked_invoices, memory_ok, memory_error, created_at, approved "
                    f"FROM vendor_onboarding WHERE {where} ORDER BY id", args)
    for r in rows:
        for k in ("edits", "linked_invoices", "approved"):
            r[k] = db.loads(r[k], None)
    return rows


# --------------------------------------------------------------------------- investigate

def build_recall_query(vendor: dict[str, Any], match: dict[str, Any]) -> str:
    types = ", ".join(t.replace("_", " ") for t in match["exception_types"]) or "no exceptions"
    return (f"Past invoice exceptions, billing discrepancies, credit notes and human-verified resolutions for vendor "
            f"{vendor['name']} ({vendor['id']}). Current invoice issues: {types}. Freight and payment terms.")


def investigate(inv_id: str) -> dict[str, Any]:
    inv = _invoice_row(inv_id)
    ext, match = inv["extracted"], inv["match_result"]
    vendor = get_vendor(inv["vendor_id"])
    po = get_po(inv["po_number"])
    grns = get_grns(po["po_number"]) if po else []
    trace = [
        {"step": "load_documents", "tool": "sqlite", "ok": True,
         "detail": f"Invoice {inv['invoice_number']}, PO {po['po_number'] if po else 'not found'}, {len(grns)} GRN(s)"},
        {"step": "three_way_match", "tool": "matching_engine (deterministic)", "ok": True,
         "detail": f"{len(match['exceptions'])} exception(s): {', '.join(match['exception_types']) or 'none'}"},
    ]

    if vendor:
        query = build_recall_query(vendor, match)
        recall = memory.recall_vendor(vendor_id=vendor["id"], query=query, invoice_id=inv_id)
        trace.append({"step": "recall_vendor_memory", "tool": f"{recall['label']}.recall", "ok": recall["ok"],
                      "detail": (f"{len(recall['results'])} memories for tag vendor:{vendor['id']} (all_strict); "
                                 f"{recall['excluded_by_isolation_guard']} excluded by isolation guard") if recall["ok"] else recall.get("error"),
                      "event_id": recall["event_id"]})
    else:
        recall = {"ok": False, "backend": memory.backend, "label": memory.label, "results": [], "excluded_by_isolation_guard": 0,
                  "error": "Vendor not identified: memory recall skipped to avoid attributing another vendor's history.", "request": None}
        trace.append({"step": "recall_vendor_memory", "tool": "skipped", "ok": False, "detail": recall["error"]})

    related = agent.relate_memories(recall["results"], match["exception_types"])
    trace.append({"step": "relate_memories", "tool": "similarity (deterministic)", "ok": True,
                  "detail": f"{sum(r['is_similar_incident'] for r in related)} similar incident(s), {sum(r['is_verified'] for r in related)} human-verified"})

    prev = latest_investigation(inv_id)
    recs = agent.recommend(ext, po, grns, match, vendor, related, baseline=prev["without_memory"] if prev else None)
    wm = recs["with_memory"]
    trace.append({"step": "reason", "tool": f"groq:{wm.get('model')}" if wm["mode"] == "llm" else "deterministic_fallback",
                  "ok": True, "detail": wm.get("fallback_reason") or "Structured JSON validated against schema"})

    cited = {mi["memory_id"]: mi["how_it_influenced"] for mi in wm["recommendation"]["memory_influence"]}
    for r in related:
        r["influence"] = cited.get(r["id"])

    result = {
        "invoice_id": inv_id,
        "vendor_id": vendor["id"] if vendor else None,
        "memory": {"ok": recall["ok"], "backend": recall["backend"], "label": recall["label"], "error": recall.get("error"),
                   "request": recall.get("request"), "excluded_by_isolation_guard": recall["excluded_by_isolation_guard"],
                   "event_id": recall.get("event_id"), "memories": related},
        **recs,
        "trace": trace,
        "disclaimer": "AI-generated recommendation. A human reviewer must decide; no payment is executed by VendorSense.",
    }
    iid = f"IVG-{uuid.uuid4().hex[:8]}"
    with db.tx() as c:
        c.execute("INSERT INTO investigations(id, invoice_id, created_at, result) VALUES (?,?,?,?)", (iid, inv_id, db.now_iso(), db.dumps(result)))
        if inv["status"] == "exception":
            c.execute("UPDATE invoices SET status='pending_review', updated_at=? WHERE id=?", (db.now_iso(), inv_id))
    return {**result, "id": iid}


# --------------------------------------------------------------------------- decide + retain

def compose_resolution_memory(inv: dict[str, Any], vendor: dict[str, Any], decision: dict[str, Any],
                              ai_rec: dict[str, Any] | None) -> tuple[str, dict[str, str]]:
    match = inv["match_result"]
    ex_lines = [f"- {e['title']}: {e['description']}" + (f" (difference INR {e['difference']:,.2f})" if e.get("difference") else "")
                for e in match.get("exceptions", [])] or ["- None: invoice matched PO and GRN."]
    parts = [
        f"HUMAN-VERIFIED AP RESOLUTION for vendor {vendor['name']} (vendor_id {vendor['id']}).",
        f"Invoice {inv['invoice_number']} dated {inv['invoice_date']} against PO {inv['po_number']}, total invoiced INR {inv['total_amount']:,.2f}.",
        "Exceptions found by the deterministic three-way match:",
        *ex_lines,
    ]
    if ai_rec:
        parts.append(f"AI suggestion at the time (not a decision): {ai_rec['action_label']}. {ai_rec['action_detail']}")
    else:
        parts.append("No AI suggestion was recorded; this case was resolved manually.")
    parts.append(f"Human decision by {decision['reviewer']} on {decision['created_at'][:10]}: {DECISION_LABEL[decision['action']]}.")
    if decision.get("notes"):
        parts.append(f"Reviewer notes: {decision['notes']}")
    if decision.get("final_outcome"):
        parts.append(f"Final outcome: {decision['final_outcome']}")
    if decision.get("credit_note_number"):
        parts.append(f"Credit note {decision['credit_note_number']} for INR {float(decision.get('credit_note_amount') or 0):,.2f} was issued by the vendor.")
    if ai_rec:
        agreed = _agrees(ai_rec["recommended_action"], decision["action"])
        parts.append("The reviewer agreed with the AI suggestion." if agreed else "The reviewer overrode the AI suggestion.")
    meta = {
        "record_type": "human_verified_resolution",
        "vendor_id": vendor["id"],
        "vendor_name": vendor["name"],
        "invoice_id": inv["id"],
        "invoice_number": inv["invoice_number"] or "",
        "po_number": inv["po_number"] or "",
        "exception_types": ",".join(match.get("exception_types", [])),
        "decision": decision["action"],
        "decided_by": decision["reviewer"],
        "decided_at": decision["created_at"],
        "amount_disputed": f"{sum(abs(e.get('difference') or 0) for e in match.get('exceptions', [])):.2f}",
        "credit_note_number": decision.get("credit_note_number") or "",
        "ai_recommended_action": ai_rec["recommended_action"] if ai_rec else "",
    }
    return "\n".join(parts), meta


def _agrees(ai_action: str, human_action: str) -> bool:
    return {"approve": {"approve"}, "reject": {"reject"},
            "request_credit_note": {"request_evidence", "approve", "under_investigation"},
            "hold_request_documentation": {"request_evidence", "under_investigation"},
            "escalate": {"under_investigation", "reject"}}.get(ai_action, set()).__contains__(human_action)


def decide(inv_id: str, payload: dict[str, Any], decided_at: str | None = None) -> dict[str, Any]:
    action = payload.get("action")
    if action not in DECISION_STATUS:
        raise WorkflowError(f"Invalid action '{action}'")
    reviewer = (payload.get("reviewer") or "").strip()
    if not reviewer:
        raise WorkflowError("Reviewer name is required")
    inv = _invoice_row(inv_id)
    if inv["status"] in FINAL_STATUSES:
        raise WorkflowError(f"Invoice is already {inv['status']}; final decisions cannot be changed")
    has_ex = bool(inv["match_result"].get("exceptions"))
    notes = (payload.get("notes") or "").strip()
    if has_ex and not notes:
        raise WorkflowError("Reviewer notes are required when the invoice has exceptions")
    if action in {"approve", "reject"} and has_ex and not (payload.get("final_outcome") or "").strip():
        raise WorkflowError("Final outcome is required to close an invoice with exceptions")

    inv_rec = latest_investigation(inv_id)
    ai_rec = inv_rec["with_memory"]["recommendation"] if inv_rec else None
    created = decided_at or db.now_iso()
    decision = {
        "invoice_id": inv_id, "action": action, "notes": notes, "final_outcome": (payload.get("final_outcome") or "").strip() or None,
        "credit_note_number": (payload.get("credit_note_number") or "").strip() or None,
        "credit_note_amount": float(payload["credit_note_amount"]) if payload.get("credit_note_amount") not in (None, "") else None,
        "reviewer": reviewer, "ai_recommended_action": ai_rec["recommended_action"] if ai_rec else None,
        "investigation_id": inv_rec["id"] if inv_rec else None, "created_at": created,
    }
    with db.tx() as c:
        cur = c.execute(
            "INSERT INTO decisions(invoice_id, action, notes, final_outcome, credit_note_number, credit_note_amount, reviewer, "
            "ai_recommended_action, investigation_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            tuple(decision[k] for k in ("invoice_id", "action", "notes", "final_outcome", "credit_note_number", "credit_note_amount",
                                         "reviewer", "ai_recommended_action", "investigation_id", "created_at")),
        )
        decision_id = cur.lastrowid
        c.execute("UPDATE invoices SET status=?, updated_at=? WHERE id=?", (DECISION_STATUS[action], db.now_iso(), inv_id))

    retain_result = None
    vendor = get_vendor(inv["vendor_id"])
    if action in {"approve", "reject"}:
        if vendor:
            content, meta = compose_resolution_memory(inv, vendor, decision, ai_rec)
            doc_id = f"resolution-{inv_id}"
            retain_result = memory.retain(vendor_id=vendor["id"], content=content, document_id=doc_id, metadata=meta,
                                          context="Accounts payable invoice exception resolution confirmed by a human reviewer",
                                          timestamp=created, invoice_id=inv_id, extra_tags=["type:resolution"])
            retain_result["content"] = content
            with db.tx() as c:
                c.execute("UPDATE decisions SET retained=?, memory_document_id=?, memory_error=? WHERE id=?",
                          (int(retain_result["ok"]), doc_id, retain_result.get("error"), decision_id))
        else:
            retain_result = {"ok": False, "error": "Vendor not identified; outcome not retained to avoid misattribution."}
    else:
        retain_result = {"ok": None, "skipped": True,
                         "reason": "Interim action: only final human-verified outcomes are retained as memory."}
    return {"decision": {**decision, "id": decision_id}, "memory": retain_result, "invoice": get_invoice_detail(inv_id)}


def retain_vendor_profile(vendor: dict[str, Any], timestamp: str | None = None) -> dict[str, Any]:
    content = (
        f"VENDOR MASTER FACT (verified business data): {vendor['name']} (vendor_id {vendor['id']}), GSTIN {vendor.get('gstin')}, "
        f"located in {vendor.get('city')}, supplies {vendor.get('category')} to Deccan Precision Components. "
        f"Payment terms: {vendor.get('payment_terms')}. Freight terms: {vendor.get('freight_terms')}. "
        f"Onboarded on {vendor.get('onboarded_on')}."
    )
    return memory.retain(vendor_id=vendor["id"], content=content, document_id=f"vendor-profile-{vendor['id']}",
                         context="Vendor master data record",
                         metadata={"record_type": "vendor_master_fact", "vendor_name": vendor["name"]},
                         timestamp=timestamp, extra_tags=["type:vendor_profile"])


# --------------------------------------------------------------------------- dashboards

def dashboard() -> dict[str, Any]:
    invs = db.query("SELECT id, vendor_id, vendor_name, invoice_number, invoice_date, total_amount, status, source, match_result, created_at "
                    "FROM invoices ORDER BY created_at DESC")
    for i in invs:
        m = db.loads(i.pop("match_result"), {})
        i["exception_count"] = len(m.get("exceptions", []))
        i["exception_types"] = m.get("exception_types", [])
        i["top_severity"] = m["exceptions"][0]["severity"] if m.get("exceptions") else None
        i["variance"] = (m.get("totals") or {}).get("total_variance")
    with_ex = [i for i in invs if i["exception_count"]]
    by_cat: dict[str, int] = {}
    for i in with_ex:
        m = db.loads(db.query_one("SELECT match_result FROM invoices WHERE id=?", (i["id"],))["match_result"])
        for e in m["exceptions"]:
            by_cat[e["category"]] = by_cat.get(e["category"], 0) + 1
    vendors = []
    for v in all_vendors():
        vi = [i for i in invs if i["vendor_id"] == v["id"]]
        vendors.append({"id": v["id"], "name": v["name"], "category": v["category"], "invoices": len(vi),
                        "exceptions": sum(1 for i in vi if i["exception_count"]),
                        "open": sum(1 for i in vi if i["status"] in OPEN_REVIEW_STATUSES),
                        "billed": round(sum(i["total_amount"] or 0 for i in vi), 2)})
    return {
        "company": settings.company_name,
        "kpis": {
            "total_invoices": len(invs),
            "matched": sum(1 for i in invs if not i["exception_count"]),
            "exceptions_detected": len(with_ex),
            "pending_review": sum(1 for i in invs if i["status"] in OPEN_REVIEW_STATUSES),
            "resolved_exceptions": sum(1 for i in with_ex if i["status"] in FINAL_STATUSES),
            "value_under_review": round(sum(i["total_amount"] or 0 for i in invs if i["status"] in OPEN_REVIEW_STATUSES), 2),
            "memories_retained": db.query_one("SELECT COUNT(*) n FROM memory_events WHERE operation='retain' AND success=1")["n"],
        },
        "exceptions_by_category": by_cat,
        "recent_invoices": invs[:12],
        "vendors": vendors,
    }


def vendor_profile(vendor_id: str) -> dict[str, Any]:
    v = get_vendor(vendor_id)
    if not v:
        raise WorkflowError(f"Vendor {vendor_id} not found")
    invs = db.query("SELECT id, invoice_number, invoice_date, po_number, total_amount, status, source, match_result FROM invoices "
                    "WHERE vendor_id=? ORDER BY invoice_date DESC", (vendor_id,))
    exceptions = []
    for i in invs:
        m = db.loads(i.pop("match_result"), {})
        i["exception_types"] = m.get("exception_types", [])
        i["exception_count"] = len(m.get("exceptions", []))
        for e in m.get("exceptions", []):
            exceptions.append({**e, "invoice_id": i["id"], "invoice_number": i["invoice_number"], "invoice_date": i["invoice_date"], "status": i["status"]})
    decisions = db.query("SELECT d.*, i.invoice_number FROM decisions d JOIN invoices i ON i.id=d.invoice_id WHERE i.vendor_id=? ORDER BY d.created_at DESC",
                         (vendor_id,))
    pattern: dict[str, int] = {}
    for e in exceptions:
        pattern[e["type"]] = pattern.get(e["type"], 0) + 1
    return {
        "vendor": v,
        "invoices": invs,
        "exceptions": exceptions,
        "resolutions": decisions,
        "repeated_patterns": [{"type": k, "count": n} for k, n in sorted(pattern.items(), key=lambda x: -x[1]) if n >= 2],
        "exception_counts": pattern,
        "outstanding": [i for i in invs if i["status"] in OPEN_REVIEW_STATUSES],
        "stats": {"invoices": len(invs), "with_exceptions": sum(1 for i in invs if i["exception_count"]),
                  "billed": round(sum(i["total_amount"] or 0 for i in invs), 2),
                  "credit_notes": sum(1 for d in decisions if d["credit_note_number"])},
        "onboarding": _onboarding_rows("vendor_id = ?", (vendor_id,)),
        "as_of": date.today().isoformat(),
    }
