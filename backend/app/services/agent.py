"""AI investigation agent.

Orchestration is deterministic and tool-based (each step is recorded in a trace):
  1. load_documents      -> invoice, PO, GRN (DB)
  2. three_way_match     -> deterministic exceptions (matching.py)
  3. recall_vendor_memory-> Hindsight recall, vendor-scoped
  4. relate_memories     -> deterministic similarity (exception-type overlap, recency)
  5. reason              -> LLM (Groq) produces a structured JSON recommendation
  6. validate            -> pydantic schema + citation check; retry, then deterministic fallback

The LLM never does arithmetic: every number it may cite is precomputed and passed in.
The agent only recommends. Nothing is approved or paid automatically.
"""
from __future__ import annotations

import json
import re
import time
from datetime import date, datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..config import settings

Action = Literal["approve", "hold_request_documentation", "request_credit_note", "reject", "escalate"]

ACTION_LABELS = {
    "approve": "Approve for payment",
    "hold_request_documentation": "Hold & request supporting documents",
    "request_credit_note": "Request credit note before approval",
    "reject": "Reject invoice",
    "escalate": "Escalate to AP lead / procurement",
}


class MemoryInfluence(BaseModel):
    memory_id: str
    how_it_influenced: str


class Recommendation(BaseModel):
    summary: str
    historical_comparison: str
    similarity_explanation: str
    recommended_action: Action
    action_detail: str
    supporting_evidence: list[str] = Field(default_factory=list)
    facts: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    evidence_strength: Literal["low", "medium", "high"]
    evidence_strength_reason: str
    memory_influence: list[MemoryInfluence] = Field(default_factory=list)
    draft_vendor_message: str | None = None


SYSTEM_PROMPT = """You are VendorSense, an Accounts Payable exception investigator for Deccan Precision Components Pvt. Ltd. (Hyderabad, India).
You receive (a) the current invoice, PO and GRN, (b) the deterministic three-way-match result, and (c) memories recalled from the company's
Hindsight vendor memory for THIS vendor only.

Rules:
- Never perform or re-check arithmetic. Quote amounts exactly as given in the match result. Currency is INR.
- Only cite memories by the exact memory ids provided. Do not invent past incidents, credit notes, people or dates.
- If no memories are provided, say plainly that there is no prior history with this vendor and do not imply otherwise.
- Memories labelled HUMAN-VERIFIED are confirmed outcomes; anything else (including prior AI suggestions) is context only.
- "facts" = statements directly supported by the documents, match result or memories. "assumptions" = your inferences.
- You recommend; a human decides. Never state that the invoice has been approved or paid.
- recommended_action must be one of: approve, hold_request_documentation, request_credit_note, reject, escalate.
- draft_vendor_message: a short, polite email to the vendor if the action needs vendor input, else null.
Return ONLY a JSON object with keys: summary, historical_comparison, similarity_explanation, recommended_action, action_detail,
supporting_evidence (list), facts (list), assumptions (list), missing_information (list), evidence_strength (low|medium|high),
evidence_strength_reason, memory_influence (list of {memory_id, how_it_influenced}), draft_vendor_message."""


# --------------------------------------------------------------------------- similarity (deterministic)

def relate_memories(memories: list[dict[str, Any]], exception_types: list[str], today: date | None = None) -> list[dict[str, Any]]:
    """Explain, without the LLM, why each recalled memory is relevant."""
    today = today or date.today()
    cur = set(exception_types)
    related = []
    for m in memories:
        md = m.get("metadata") or {}
        past = set(filter(None, (md.get("exception_types") or "").split(",")))
        overlap = sorted(cur & past)
        tag_vendor = next((t.split(":", 1)[1] for t in (m.get("tags") or []) if t.startswith("vendor:")), None)
        who = md.get("vendor_name") or md.get("vendor_id") or (f"tag vendor:{tag_vendor}" if tag_vendor else None)
        reasons = [f"Same vendor ({who})" if who else "Same vendor (scoped recall)"]
        if overlap:
            reasons.append("Same exception type: " + ", ".join(t.replace("_", " ") for t in overlap))
        if md.get("record_type") == "human_verified_resolution":
            reasons.append("Human-verified outcome")
        when = m.get("occurred_start") or m.get("mentioned_at") or md.get("decided_at")
        days = None
        if when:
            try:
                days = (today - datetime.fromisoformat(str(when).replace("Z", "+00:00")).date()).days
                reasons.append(f"{days} days ago")
            except ValueError:
                pass
        related.append({
            **m,
            "matched_exception_types": overlap,
            "relevance_reasons": reasons,
            "days_ago": days,
            "is_verified": md.get("record_type") == "human_verified_resolution",
            "is_similar_incident": bool(overlap),
        })
    related.sort(key=lambda r: (not r["is_similar_incident"], not r["is_verified"], -(r.get("score") or 0)))
    return related


# --------------------------------------------------------------------------- LLM

def llm_status() -> dict[str, Any]:
    return {"provider": "groq", "configured": bool(settings.groq_api_key), "model": settings.groq_model,
            "fallback_model": settings.groq_fallback_model,
            "mode": "llm" if settings.groq_api_key else "deterministic_fallback"}


class RateLimited(Exception):
    def __init__(self, wait_s: float | None, detail: str):
        super().__init__(detail)
        self.wait_s = wait_s


def _reset_seconds(value: str | None) -> float | None:
    """Parse Groq reset values like '7.66s', '1m2.5s', '450ms'."""
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        pass
    total, found = 0.0, False
    for num, unit in re.findall(r"([0-9.]+)(ms|h|m|s)", value):
        found = True
        total += float(num) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
    return total if found else None


def _call_groq(messages: list[dict[str, str]], model: str) -> str:
    body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": 1500,
            "response_format": {"type": "json_object"}}
    if model.startswith("openai/gpt-oss"):
        body["reasoning_effort"] = "low"  # fewer hidden reasoning tokens -> stays under the free-tier TPM limit
    resp = httpx.post(f"{settings.groq_base_url}/chat/completions",
                      headers={"Authorization": f"Bearer {settings.groq_api_key}"}, json=body, timeout=settings.llm_timeout)
    if resp.status_code == 429:
        wait = _reset_seconds(resp.headers.get("retry-after")) or _reset_seconds(resp.headers.get("x-ratelimit-reset-tokens"))
        raise RateLimited(wait, resp.text[:300])
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def _parse_json(text: str) -> dict[str, Any]:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not m:
        raise ValueError("No JSON object in model output")
    return json.loads(m.group(0))


MAX_RATE_LIMIT_WAIT_S = 12.0
LAST_RESORT_MODEL = "openai/gpt-oss-20b"
_unavailable_models: set[str] = set()


def _model_chain() -> list[str]:
    chain = []
    for m in (settings.groq_model, settings.groq_fallback_model, LAST_RESORT_MODEL):
        if m and m not in chain and m not in _unavailable_models:
            chain.append(m)
    return chain


def _llm_recommend(context: dict[str, Any], memory_ids: set[str]) -> tuple[Recommendation, dict[str, Any]]:
    """Primary model -> fallback model(s). Rate limits: wait once if the reset is short, else move on
    (never burn the daily request quota on blind retries). Schema failures get one corrective retry."""
    base = [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False, default=str, separators=(",", ":"))}]
    attempts = []
    for model in _model_chain():
        messages, waited, fixed = list(base), False, False
        while True:
            t0 = time.monotonic()
            try:
                raw = _call_groq(messages, model)
                rec = Recommendation.model_validate(_parse_json(raw))
                bad = [mi.memory_id for mi in rec.memory_influence if mi.memory_id not in memory_ids]
                rec.memory_influence = [mi for mi in rec.memory_influence if mi.memory_id in memory_ids]
                attempts.append({"model": model, "ok": True, "ms": int((time.monotonic() - t0) * 1000), "dropped_citations": bad})
                return rec, {"mode": "llm", "model": model, "attempts": attempts}
            except RateLimited as exc:
                attempts.append({"model": model, "ok": False, "error": f"429 rate limited (reset in {exc.wait_s}s)"})
                if not waited and exc.wait_s is not None and exc.wait_s <= MAX_RATE_LIMIT_WAIT_S:
                    waited = True
                    time.sleep(exc.wait_s + 0.5)
                    continue
                break
            except httpx.HTTPStatusError as exc:
                attempts.append({"model": model, "ok": False, "error": f"HTTP {exc.response.status_code}: {exc.response.text[:200]}"})
                if exc.response.status_code == 404:
                    _unavailable_models.add(model)
                break
            except (ValueError, ValidationError, KeyError, json.JSONDecodeError) as exc:
                attempts.append({"model": model, "ok": False, "ms": int((time.monotonic() - t0) * 1000), "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
                if not fixed:
                    fixed = True
                    messages = base + [{"role": "user", "content": f"Your last output was invalid: {str(exc)[:400]}. Return corrected JSON only."}]
                    continue
                break
            except httpx.HTTPError as exc:
                attempts.append({"model": model, "ok": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
                break
    raise RuntimeError(json.dumps(attempts))


# --------------------------------------------------------------------------- deterministic fallback

def deterministic_recommend(match: dict[str, Any], related: list[dict[str, Any]], vendor: dict[str, Any] | None) -> Recommendation:
    """Rule-based recommendation used when the LLM is unavailable (and for a reproducible demo path)."""
    ex = match["exceptions"]
    types = set(match["exception_types"])
    similar = [r for r in related if r["is_similar_incident"]]
    verified_similar = [r for r in similar if r["is_verified"]]
    vname = vendor["name"] if vendor else "Unknown vendor"
    facts = [f"{e['title']}: {e['description']}" for e in ex] or ["All three-way match checks passed."]
    evidence = [ev for e in ex for ev in e["evidence"]][:8]
    infl, assumptions, missing = [], [], []

    if not ex:
        action, detail = "approve", "All checks passed. Approve for payment per standard terms (human approval required)."
        strength, reason = "high", "Invoice, PO and GRN agree on every checked field."
    elif types & {"duplicate_invoice"}:
        action, detail = "reject", "Reject as duplicate and notify the vendor; do not pay twice."
        strength, reason = "high", "Exact invoice-number match with a prior record from the same vendor."
    elif types & {"missing_po", "vendor_mismatch", "unknown_vendor"}:
        action, detail = "escalate", "Escalate to procurement: the invoice cannot be tied to a valid PO/vendor."
        strength, reason = "high", "Required master/PO linkage is absent or contradictory."
        missing.append("Valid purchase order raised on this vendor")
    elif types & {"unexpected_freight", "freight_over_allowance"}:
        fr = next(e for e in ex if e["type"] in {"unexpected_freight", "freight_over_allowance"})
        if verified_similar:
            prev = verified_similar[0]
            md = prev.get("metadata") or {}
            cn = md.get("credit_note_number")
            action = "request_credit_note"
            detail = (f"Hold payment and request a credit note for the freight of INR {fr['difference']:,.2f}. This vendor billed unsupported freight "
                      f"before (invoice {md.get('invoice_number')}, resolved {md.get('decided_at', '')[:10]}"
                      + (f" via credit note {cn}" if cn else "") + "). Ask for written freight authorisation; flag repeat behaviour to procurement.")
            strength, reason = "high", "Deterministic exception plus a human-verified precedent of the same type for this vendor."
            infl = [{"memory_id": r["id"], "how_it_influenced": "Precedent of the same exception type changed the action from a generic query to a credit-note request."} for r in verified_similar[:3]]
        else:
            action = "hold_request_documentation"
            detail = (f"Hold payment and ask the vendor to justify the freight of INR {fr['difference']:,.2f}, which is not on the PO "
                      f"(terms: {vendor.get('freight_terms') if vendor else 'n/a'}).")
            strength, reason = "medium", "Deterministic exception, but no prior history of this exception with this vendor."
        missing.append("Freight authorisation or revised PO from procurement")
    elif types & {"price_mismatch"}:
        action = "request_credit_note" if verified_similar else "hold_request_documentation"
        detail = "Request a revised invoice or credit note at the PO price." if verified_similar else "Confirm agreed price with the buyer before approving."
        strength, reason = ("high" if verified_similar else "medium"), "Price differs from PO; " + ("same issue resolved before." if verified_similar else "no precedent.")
        missing.append("Approved price revision, if any")
    elif types & {"quantity_mismatch", "missing_grn"}:
        action, detail = "hold_request_documentation", "Hold until stores confirms receipt; pay only accepted quantities."
        strength, reason = "medium", "Quantities on invoice exceed goods accepted / no GRN posted."
        missing.append("GRN or stores confirmation of delivered quantity")
    else:
        action, detail = "escalate", "Route to AP lead for manual review."
        strength, reason = "low", "Exception pattern not covered by standard rules."

    if similar:
        hist = f"{len(similar)} similar past record(s) recalled for {vname}: " + "; ".join(r["text"][:140] for r in similar[:2])
        sim = "Matched on: " + ", ".join(sorted({t for r in similar for t in r["matched_exception_types"]})).replace("_", " ")
    elif related:
        hist = f"{len(related)} memory record(s) recalled for {vname}, but none involve the current exception type(s)."
        sim = "No past incident of the same type for this vendor."
    else:
        hist = f"No prior history with {vname} was recalled from memory."
        sim = "Not applicable: no memories."
    if not related:
        assumptions.append("Treating this as a first occurrence because no vendor memory was available.")

    return Recommendation(
        summary=f"{len(ex)} exception(s) detected on this invoice from {vname}." if ex else f"Invoice from {vname} fully matched.",
        historical_comparison=hist, similarity_explanation=sim, recommended_action=action, action_detail=detail,
        supporting_evidence=evidence, facts=facts, assumptions=assumptions, missing_information=missing,
        evidence_strength=strength, evidence_strength_reason=reason, memory_influence=infl, draft_vendor_message=None,
    )


# --------------------------------------------------------------------------- public entry

LLM_MEMORY_LIMIT = 8


def _context(invoice, po, grns, match, vendor, memories) -> dict[str, Any]:
    """Compact, token-frugal context (free-tier Groq allows ~8K tokens/minute)."""
    ex = [{k: e.get(k) for k in ("id", "type", "title", "severity", "description", "expected", "actual", "difference")} for e in match["exceptions"]]
    return {
        "vendor": {k: vendor.get(k) for k in ("id", "name", "payment_terms", "freight_terms")} if vendor else None,
        "invoice": {k: invoice.get(k) for k in ("invoice_number", "invoice_date", "po_number", "subtotal", "freight", "taxable_value",
                                                  "tax_rate", "tax_amount", "total_amount")},
        "po": {"po_number": po["po_number"], "freight_allowed": po.get("freight_allowed"), "freight_terms": po.get("freight_terms")} if po else None,
        "grn_numbers": [g["grn_number"] for g in grns],
        "match": {"status": match["status"], "exceptions": ex,
                  "totals": {k: (match.get("totals") or {}).get(k) for k in ("po_subtotal", "invoice_taxable", "expected_total", "invoice_total", "total_variance")}},
        "memories": [{"memory_id": m["id"], "text": (m.get("text") or "")[:240], "verified": m.get("is_verified"),
                      "same_exception_type": m.get("matched_exception_types") or [],
                      "when": (m.get("occurred_start") or m.get("mentioned_at") or "")[:10],
                      "invoice": (m.get("metadata") or {}).get("invoice_number")} for m in memories[:LLM_MEMORY_LIMIT]],
    }


def recommend(invoice, po, grns, match, vendor, related, baseline: dict[str, Any] | None = None) -> dict[str, Any]:
    """With-memory and without-memory recommendations (the before/after view).
    Runs sequentially (with-memory first) to stay within LLM rate limits; a previous LLM baseline for the
    same invoice is reused because it does not depend on memory."""
    def run(mem: list[dict[str, Any]]) -> dict[str, Any]:
        ids = {m["id"] for m in mem[:LLM_MEMORY_LIMIT]}
        if settings.groq_api_key:
            try:
                rec, meta = _llm_recommend(_context(invoice, po, grns, match, vendor, mem), ids)
                return {"recommendation": rec.model_dump(), **meta}
            except RuntimeError as exc:
                rec = deterministic_recommend(match, mem, vendor)
                return {"recommendation": rec.model_dump(), "mode": "deterministic_fallback",
                        "fallback_reason": "LLM unavailable (rate limit or error) after fallbacks", "attempts": json.loads(str(exc))}
        rec = deterministic_recommend(match, mem, vendor)
        return {"recommendation": rec.model_dump(), "mode": "deterministic_fallback", "fallback_reason": "GROQ_API_KEY not set"}

    with_mem = run(related)
    if baseline and baseline.get("mode") == "llm":
        without_mem = {**baseline, "reused": True}
    else:
        without_mem = run([])
    # Keep the comparison like-for-like: if only one side reached the LLM, show both from the deterministic agent too.
    if with_mem["mode"] != without_mem["mode"]:
        note = "Comparison shown with the deterministic agent on both sides because the LLM answered only one side."
        with_mem = {"recommendation": deterministic_recommend(match, related, vendor).model_dump(), "mode": "deterministic_fallback",
                    "fallback_reason": note, "llm_attempt": with_mem}
        without_mem = {"recommendation": deterministic_recommend(match, [], vendor).model_dump(), "mode": "deterministic_fallback",
                       "fallback_reason": note}
    for r in (with_mem, without_mem):
        r["recommendation"]["action_label"] = ACTION_LABELS[r["recommendation"]["recommended_action"]]
    return {"with_memory": with_mem, "without_memory": without_mem,
            "memory_changed_action": with_mem["recommendation"]["recommended_action"] != without_mem["recommendation"]["recommended_action"]}
