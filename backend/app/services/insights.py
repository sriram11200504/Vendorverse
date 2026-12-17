"""Deterministic insights over the AP records: leakage, déjà-vu precedents, vendor behaviour DNA, learning feed.

Every number here is computed from stored invoices and human decisions; nothing is estimated by the LLM.
"Ask the memory" is the only function that calls Hindsight (recall + reflect) and it says so in its output.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from .. import db
from .matching import TITLES
from .memory import memory
from .pipeline import FINAL_STATUSES, OPEN_REVIEW_STATUSES, all_vendors, get_vendor


def _invoices() -> list[dict[str, Any]]:
    rows = db.query("SELECT id, vendor_id, vendor_name, invoice_number, invoice_date, total_amount, status, match_result, created_at "
                    "FROM invoices ORDER BY invoice_date, created_at")
    for r in rows:
        r["match"] = db.loads(r.pop("match_result"), {}) or {}
        r["exceptions"] = r["match"].get("exceptions", [])
    return rows


def _final_decisions() -> dict[str, dict[str, Any]]:
    """Latest final (approve/reject) decision per invoice."""
    out: dict[str, dict[str, Any]] = {}
    for d in db.query("SELECT * FROM decisions WHERE action IN ('approve','reject') ORDER BY id"):
        out[d["invoice_id"]] = d
    return out


def _disputed(inv: dict[str, Any]) -> float:
    return round(sum(abs(e.get("difference") or 0) for e in inv["exceptions"]), 2)


# --------------------------------------------------------------------------- leakage shield
def leakage() -> dict[str, Any]:
    invs = _invoices()
    dec = _final_decisions()
    recovered_cn, blocked, at_risk = 0.0, 0.0, 0.0
    cn_count = blocked_count = 0
    for i in invs:
        d = dec.get(i["id"])
        if d and i["exceptions"]:
            if d["action"] == "approve" and d.get("credit_note_amount"):
                recovered_cn += float(d["credit_note_amount"]); cn_count += 1
            elif d["action"] == "reject":
                blocked += float(i["total_amount"] or 0); blocked_count += 1
        if i["status"] in OPEN_REVIEW_STATUSES and i["exceptions"]:
            at_risk += _disputed(i)
    repeats = sum(1 for p in precedents_all(invs, dec).values() if p)
    return {
        "recovered_credit_notes": round(recovered_cn, 2), "credit_notes": cn_count,
        "blocked_rejections": round(blocked, 2), "rejections": blocked_count,
        "protected_total": round(recovered_cn + blocked, 2),
        "at_risk_open": round(at_risk, 2),
        "open_exceptions": sum(1 for i in invs if i["status"] in OPEN_REVIEW_STATUSES and i["exceptions"]),
        "repeat_exceptions": repeats,
        "basis": "Credit notes and rejected invoices recorded by human reviewers; at-risk = disputed differences on open exceptions.",
    }


# --------------------------------------------------------------------------- déjà vu
def _precedents_for(inv: dict[str, Any], invs: list[dict[str, Any]], dec: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    types = {e["type"] for e in inv["exceptions"]}
    if not types or not inv["vendor_id"]:
        return []
    out = []
    for p in invs:
        if p["id"] == inv["id"] or p["vendor_id"] != inv["vendor_id"] or p["id"] not in dec:
            continue
        if (p["invoice_date"] or "") > (inv["invoice_date"] or "9999"):
            continue
        shared = types & {e["type"] for e in p["exceptions"]}
        if not shared:
            continue
        d = dec[p["id"]]
        out.append({
            "invoice_id": p["id"], "invoice_number": p["invoice_number"], "invoice_date": p["invoice_date"],
            "shared_types": sorted(shared), "shared_titles": [TITLES[t] for t in sorted(shared)],
            "decision": d["action"], "reviewer": d["reviewer"], "decided_at": d["created_at"],
            "final_outcome": d.get("final_outcome"), "credit_note_number": d.get("credit_note_number"),
            "credit_note_amount": d.get("credit_note_amount"), "disputed": _disputed(p),
            "retained_to_memory": bool(d.get("retained")),
        })
    out.sort(key=lambda x: x["invoice_date"] or "", reverse=True)
    return out


def precedents_all(invs=None, dec=None) -> dict[str, list[dict[str, Any]]]:
    invs = invs if invs is not None else _invoices()
    dec = dec if dec is not None else _final_decisions()
    return {i["id"]: _precedents_for(i, invs, dec) for i in invs if i["exceptions"]}


def deja_vu(invoice_id: str) -> dict[str, Any]:
    invs = _invoices()
    inv = next((i for i in invs if i["id"] == invoice_id), None)
    if not inv:
        return {"precedents": []}
    prec = _precedents_for(inv, invs, _final_decisions())
    return {"invoice_id": invoice_id, "vendor_id": inv["vendor_id"], "precedents": prec,
            "source": "Human decision records (deterministic match on vendor + exception type)"}


# --------------------------------------------------------------------------- vendor DNA
def vendor_dna(vendor_id: str | None = None) -> list[dict[str, Any]]:
    invs = _invoices()
    dec = _final_decisions()
    out = []
    for v in all_vendors():
        if vendor_id and v["id"] != vendor_id:
            continue
        vi = [i for i in invs if i["vendor_id"] == v["id"]]
        ex = [i for i in vi if i["exceptions"]]
        type_counts = Counter(e["type"] for i in ex for e in i["exceptions"])
        repeats = {t: n for t, n in type_counts.items() if n >= 2}
        open_n = sum(1 for i in vi if i["status"] in OPEN_REVIEW_STATUSES)
        rate = len(ex) / len(vi) if vi else 0
        # Transparent watch score (0-100): exception rate x 40, +25 per repeating pattern, +5 per open exception.
        score = min(100, round(rate * 40 + 25 * len(repeats) + 5 * open_n))
        level = "new" if len(vi) < 3 else "high" if score >= 55 else "medium" if score >= 30 else "low"
        timeline = [{
            "invoice_id": i["id"], "invoice_number": i["invoice_number"], "date": i["invoice_date"], "status": i["status"],
            "types": [e["type"] for e in i["exceptions"]], "disputed": _disputed(i),
            "credit_note": (dec.get(i["id"]) or {}).get("credit_note_number"),
        } for i in vi]
        recovered = sum(float((dec.get(i["id"]) or {}).get("credit_note_amount") or 0) for i in vi)
        out.append({
            "id": v["id"], "name": v["name"], "category": v["category"], "invoices": len(vi), "with_exceptions": len(ex),
            "exception_rate": round(rate, 3), "type_counts": {TITLES[t]: n for t, n in type_counts.most_common()},
            "repeat_patterns": [{"type": t, "title": TITLES[t], "count": n} for t, n in sorted(repeats.items(), key=lambda x: -x[1])],
            "open": open_n, "watch_score": score, "watch_level": level, "recovered": round(recovered, 2),
            "score_basis": "exception rate × 40 + 25 per repeating pattern + 5 per open exception (max 100); fewer than 3 invoices = new",
            "memories": db.query_one("SELECT COUNT(*) n FROM memory_events WHERE operation='retain' AND success=1 AND vendor_id=?",
                                     (v["id"],))["n"],
            "timeline": timeline,
        })
    out.sort(key=lambda x: -x["watch_score"])
    return out


# --------------------------------------------------------------------------- learning feed
def learning_feed(limit: int = 8) -> list[dict[str, Any]]:
    rows = db.query("SELECT d.*, i.invoice_number, i.vendor_id, i.vendor_name, i.match_result FROM decisions d "
                    "JOIN invoices i ON i.id = d.invoice_id WHERE d.retained = 1 ORDER BY d.created_at DESC LIMIT ?", (limit,))
    out = []
    for r in rows:
        m = db.loads(r.pop("match_result"), {}) or {}
        ex = m.get("exceptions", [])
        if ex:
            lesson = f"{r['vendor_name']}: {ex[0]['title'].lower()} on {r['invoice_number']}"
            lesson += f" → resolved with credit note {r['credit_note_number']}" if r.get("credit_note_number") else \
                      (" → rejected" if r["action"] == "reject" else " → approved after review")
        else:
            lesson = f"{r['vendor_name']}: clean invoice {r['invoice_number']} approved"
        out.append({"invoice_id": r["invoice_id"], "vendor_id": r["vendor_id"], "lesson": lesson, "reviewer": r["reviewer"],
                    "at": r["created_at"], "had_exception": bool(ex), "memory_document_id": r.get("memory_document_id")})
    return out


def knowledge_growth() -> list[dict[str, Any]]:
    """Cumulative human-verified lessons by the date the lesson happened (retain timestamp)."""
    rows = db.query("SELECT json_extract(request,'$.timestamp') ts, json_extract(request,'$.metadata.record_type') rt "
                    "FROM memory_events WHERE operation='retain' AND success=1")
    by_month: dict[str, int] = defaultdict(int)
    for r in rows:
        if r["rt"] == "human_verified_resolution" and r["ts"]:
            by_month[r["ts"][:7]] += 1
    total, out = 0, []
    for mth in sorted(by_month):
        total += by_month[mth]
        out.append({"month": mth, "added": by_month[mth], "total": total})
    return out


def review_queue() -> list[dict[str, Any]]:
    invs = _invoices()
    prec = precedents_all(invs, _final_decisions())
    out = []
    for i in reversed(invs):
        if i["status"] not in OPEN_REVIEW_STATUSES:
            continue
        out.append({"id": i["id"], "invoice_number": i["invoice_number"], "vendor_id": i["vendor_id"], "vendor_name": i["vendor_name"],
                    "invoice_date": i["invoice_date"], "total_amount": i["total_amount"], "status": i["status"],
                    "exceptions": [{"type": e["type"], "title": e["title"], "severity": e["severity"], "difference": e.get("difference")}
                                   for e in i["exceptions"]],
                    "disputed": _disputed(i), "precedents": prec.get(i["id"], [])[:2]})
    return out


def overview() -> dict[str, Any]:
    dna = vendor_dna()
    return {"leakage": leakage(), "queue": review_queue(), "vendors": [{k: v for k, v in d.items() if k != "timeline"} for d in dna],
            "learning": learning_feed(), "growth": knowledge_growth()}


# --------------------------------------------------------------------------- ask the memory
def _detect_vendor(question: str) -> dict[str, Any] | None:
    q = question.lower()
    for v in all_vendors():
        names = [v["name"].lower(), v["id"].lower()] + [w for w in re.findall(r"[a-z]{5,}", v["name"].lower())
                                                       if w not in {"industrial", "supplies", "solutions", "packaging", "fasteners",
                                                                    "tools", "hydraulics", "private", "limited"}]
        if any(n in q for n in names):
            return v
    return None


def ask(question: str, vendor_id: str | None = None) -> dict[str, Any]:
    vendor = get_vendor(vendor_id) if vendor_id else _detect_vendor(question)
    if not vendor:
        return {"ok": False, "needs_vendor": True, "question": question,
                "message": "Which vendor is this about? Vendor memories are kept separate, so pick one to search.",
                "vendors": [{"id": v["id"], "name": v["name"]} for v in all_vendors()]}
    recall = memory.recall_vendor(vendor_id=vendor["id"], query=question, budget="mid", max_tokens=2000)
    reflect = memory.reflect_vendor(vendor_id=vendor["id"], query=(
        f"{question}\n\nAnswer for an accounts payable executive at Deccan Precision Components about vendor {vendor['name']}. "
        "Use only remembered, human-verified outcomes and vendor facts. Be concise (max 6 sentences). If memory does not "
        "contain the answer, say so plainly."))
    return {
        "ok": recall["ok"] or reflect["ok"], "question": question, "vendor": {"id": vendor["id"], "name": vendor["name"]},
        "backend": memory.backend, "detected_vendor": not vendor_id,
        "answer": reflect.get("text"), "reflect_ok": reflect["ok"], "reflect_error": reflect.get("error"),
        "based_on": reflect.get("based_on", [])[:6],
        "memories": recall.get("results", [])[:6], "recall_ok": recall["ok"], "recall_error": recall.get("error"),
        "events": [recall.get("event_id"), reflect.get("event_id")],
    }
