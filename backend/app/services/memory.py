"""Vendor memory layer.

Primary backend: Hindsight (official `hindsight-client` SDK, verified against v1.3.2 signatures):
    Hindsight(base_url, api_key, timeout, max_attempts)
    create_bank(bank_id, name, mission, background, ...)
    retain(bank_id, content, timestamp, context, document_id, metadata, tags, ...)
    recall(bank_id, query, types, max_tokens, budget, tags, tags_match, ...)
    reflect(bank_id, query, budget, context, max_tokens, response_schema, tags, tags_match, include_facts, ...)
    list_memories(bank_id, type, search_query, limit, offset, tags, tags_match, document_id, ...)

Isolation: one company-level bank; every memory is tagged `vendor:<VENDOR_ID>` and recall/reflect use
tags_match="all_strict" (untagged memories excluded). A second, client-side guard drops any result
whose tags/metadata name a different vendor and reports how many were dropped.

Fallback backend "local": an explicitly-labelled SQLite keyword store used only when no Hindsight key is
configured (offline development / rehearsal). The UI always shows which backend produced a memory.
Backend "disabled": memory calls fail loudly with a clear status; nothing is fabricated.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any

from .. import db
from ..config import settings

BANK_MISSION = (
    "You are the institutional memory of the Accounts Payable team at Deccan Precision Components Pvt. Ltd., "
    "a Hyderabad manufacturer. Remember vendor-specific billing behaviour, invoice exceptions, payment and freight "
    "terms, credit notes, and HUMAN-VERIFIED resolutions. Always keep track of which vendor (vendor_id) a fact "
    "belongs to. Distinguish AI suggestions from human-confirmed outcomes."
)

HINDSIGHT_LABEL = "Hindsight Cloud"
LOCAL_LABEL = "Local fallback store (NOT Hindsight)"


def vendor_tag(vendor_id: str) -> str:
    return f"vendor:{vendor_id}"


class MemoryUnavailable(Exception):
    pass


class MemoryService:
    def __init__(self) -> None:
        self.backend = settings.resolved_memory_backend
        self.bank_id = settings.hindsight_bank_id
        self._client = None
        self._bank_ready = False
        self.last_error: str | None = None
        self.last_ok_at: str | None = None

    # ------------------------------------------------------------------ infra
    @property
    def label(self) -> str:
        return {"hindsight": HINDSIGHT_LABEL, "local": LOCAL_LABEL}.get(self.backend, "Memory disabled")

    def _hs(self):
        if self.backend != "hindsight":
            raise MemoryUnavailable("Hindsight backend not active")
        if not settings.hindsight_api_key:
            raise MemoryUnavailable("HINDSIGHT_API_KEY is not set")
        if self._client is None:
            from hindsight_client import Hindsight

            self._client = Hindsight(
                base_url=settings.hindsight_base_url,
                api_key=settings.hindsight_api_key,
                timeout=settings.hindsight_timeout,
                max_attempts=2,
            )
        return self._client

    def ensure_bank(self) -> None:
        if self.backend != "hindsight" or self._bank_ready:
            return
        client = self._hs()
        try:
            client.create_bank(
                bank_id=self.bank_id,
                name="Deccan Precision - Accounts Payable vendor memory",
                mission=BANK_MISSION,
                background="Synthetic demo company for HackWith Hyderabad 4.0. All data is fictional.",
            )
        except Exception as exc:  # bank probably exists already; surface anything else on first real call
            msg = str(exc).lower()
            if "exist" not in msg and "409" not in msg and "conflict" not in msg:
                self.last_error = f"create_bank: {exc}"
        self._bank_ready = True

    def status(self) -> dict[str, Any]:
        configured = self.backend == "local" or (self.backend == "hindsight" and bool(settings.hindsight_api_key))
        return {
            "backend": self.backend,
            "label": self.label,
            "is_hindsight": self.backend == "hindsight",
            "configured": configured,
            "bank_id": self.bank_id if self.backend == "hindsight" else "local",
            "base_url": settings.hindsight_base_url if self.backend == "hindsight" else None,
            "last_error": self.last_error,
            "last_ok_at": self.last_ok_at,
        }

    def _log(self, op: str, vendor_id: str | None, invoice_id: str | None, request: dict, response: Any,
             ok: bool, error: str | None, started: float) -> int:
        with db.tx() as c:
            cur = c.execute(
                "INSERT INTO memory_events(created_at, operation, backend, vendor_id, invoice_id, request, response, success, error, latency_ms) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (db.now_iso(), op, self.backend, vendor_id, invoice_id, db.dumps(request), db.dumps(response), int(ok), error,
                 int((time.monotonic() - started) * 1000)),
            )
            return cur.lastrowid

    def _mark(self, ok: bool, err: str | None = None) -> None:
        if ok:
            self.last_ok_at = db.now_iso()
            self.last_error = None
        else:
            self.last_error = err

    # ------------------------------------------------------------------ RETAIN
    def retain(self, *, vendor_id: str, content: str, context: str, document_id: str, metadata: dict[str, str],
               timestamp: str | None = None, invoice_id: str | None = None, extra_tags: list[str] | None = None) -> dict[str, Any]:
        tags = [vendor_tag(vendor_id)] + (extra_tags or [])
        metadata = {k: str(v) for k, v in {**metadata, "vendor_id": vendor_id}.items() if v is not None}
        request = {"bank_id": self.bank_id, "document_id": document_id, "context": context, "tags": tags,
                   "metadata": metadata, "timestamp": timestamp, "content": content}
        started = time.monotonic()
        try:
            if self.backend == "hindsight":
                self.ensure_bank()
                resp = self._hs().retain(
                    bank_id=self.bank_id, content=content, context=context, document_id=document_id,
                    metadata=metadata, tags=tags, timestamp=timestamp, retain_async=False,
                )
                result = {"success": bool(resp.success), "items_count": resp.items_count,
                          "usage": resp.usage.model_dump() if resp.usage else None}
            elif self.backend == "local":
                with db.tx() as c:
                    c.execute(
                        "INSERT INTO local_memories(document_id, vendor_id, content, context, metadata, tags, timestamp, created_at) "
                        "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(document_id) DO UPDATE SET content=excluded.content, "
                        "context=excluded.context, metadata=excluded.metadata, tags=excluded.tags, timestamp=excluded.timestamp",
                        (document_id, vendor_id, content, context, db.dumps(metadata), db.dumps(tags), timestamp or db.now_iso(), db.now_iso()),
                    )
                result = {"success": True, "items_count": 1}
            else:
                raise MemoryUnavailable("Memory backend disabled")
            event_id = self._log("retain", vendor_id, invoice_id, request, result, True, None, started)
            self._mark(True)
            return {"ok": True, "backend": self.backend, "event_id": event_id, "document_id": document_id, **result}
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            event_id = self._log("retain", vendor_id, invoice_id, request, None, False, err, started)
            self._mark(False, err)
            return {"ok": False, "backend": self.backend, "event_id": event_id, "document_id": document_id, "error": err}

    # ------------------------------------------------------------------ RECALL
    def recall_vendor(self, *, vendor_id: str, query: str, invoice_id: str | None = None, budget: str = "mid",
                      max_tokens: int = 3000) -> dict[str, Any]:
        tags = [vendor_tag(vendor_id)]
        request = {"bank_id": self.bank_id, "query": query, "tags": tags, "tags_match": "all_strict",
                   "budget": budget, "max_tokens": max_tokens}
        started = time.monotonic()
        try:
            if self.backend == "hindsight":
                self.ensure_bank()
                resp = self._hs().recall(
                    bank_id=self.bank_id, query=query, tags=tags, tags_match="all_strict",
                    budget=budget, max_tokens=max_tokens, types=["world", "experience", "observation"],
                )
                raw = [self._norm_hs(r) for r in resp.results]
            elif self.backend == "local":
                raw = self._local_recall(vendor_id, query)
            else:
                raise MemoryUnavailable("Memory backend disabled")

            raw = [self._enrich(r) for r in raw]
            kept, dropped = [], []
            for r in raw:
                (dropped if self._foreign(r, vendor_id) else kept).append(r)
            result = {"results": kept, "excluded_by_isolation_guard": len(dropped),
                      "excluded_examples": [d["text"][:160] for d in dropped[:3]]}
            event_id = self._log("recall", vendor_id, invoice_id, request,
                                 {"count": len(kept), "excluded": len(dropped), "results": kept}, True, None, started)
            self._mark(True)
            return {"ok": True, "backend": self.backend, "label": self.label, "event_id": event_id, "request": request, **result}
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            event_id = self._log("recall", vendor_id, invoice_id, request, None, False, err, started)
            self._mark(False, err)
            return {"ok": False, "backend": self.backend, "label": self.label, "event_id": event_id, "request": request,
                    "results": [], "excluded_by_isolation_guard": 0, "error": err}

    @staticmethod
    def _enrich(r: dict[str, Any]) -> dict[str, Any]:
        """Hindsight returns extracted facts; if a fact lacks the source document's metadata, join it back
        from our own retain log by document_id (provenance only; Hindsight still decides what is recalled)."""
        md = r.get("metadata") or {}
        if md.get("record_type") or not r.get("document_id"):
            return r
        ev = db.query_one(
            "SELECT request FROM memory_events WHERE operation='retain' AND success=1 "
            "AND json_extract(request, '$.document_id') = ? ORDER BY id DESC LIMIT 1", (r["document_id"],))
        if ev:
            src = (db.loads(ev["request"]) or {}).get("metadata") or {}
            r = {**r, "metadata": {**src, **md}, "metadata_source": "retain_log"}
        return r

    @staticmethod
    def _foreign(r: dict[str, Any], vendor_id: str) -> bool:
        tags = r.get("tags") or []
        vt = [t for t in tags if t.startswith("vendor:")]
        if vt and vendor_tag(vendor_id) not in vt:
            return True
        mv = (r.get("metadata") or {}).get("vendor_id")
        return bool(mv) and mv != vendor_id

    @staticmethod
    def _norm_hs(r: Any) -> dict[str, Any]:
        scores = r.scores.model_dump() if getattr(r, "scores", None) else {}
        return {
            "id": r.id, "text": r.text, "type": r.type, "context": r.context,
            "document_id": r.document_id, "metadata": r.metadata or {}, "tags": r.tags or [],
            "mentioned_at": r.mentioned_at, "occurred_start": r.occurred_start, "occurred_end": r.occurred_end,
            "score": scores.get("final"), "scores": scores, "source": "hindsight",
        }

    def _local_recall(self, vendor_id: str, query: str, limit: int = 8) -> list[dict[str, Any]]:
        q = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
        rows = db.query("SELECT * FROM local_memories WHERE vendor_id = ?", (vendor_id,))
        out = []
        for r in rows:
            tags = db.loads(r["tags"], [])
            if vendor_tag(vendor_id) not in tags:  # same strict tag rule as Hindsight all_strict
                continue
            words = set(re.findall(r"[a-z0-9]{3,}", (r["content"] + " " + (r["context"] or "")).lower()))
            score = len(q & words) / max(len(q), 1)
            out.append({
                "id": f"local-{r['id']}", "text": r["content"], "type": "world", "context": r["context"],
                "document_id": r["document_id"], "metadata": db.loads(r["metadata"], {}), "tags": tags,
                "mentioned_at": r["timestamp"], "occurred_start": r["timestamp"], "occurred_end": None,
                "score": round(score, 3), "scores": {"keyword": round(score, 3)}, "source": "local",
            })
        out.sort(key=lambda x: x["score"] or 0, reverse=True)
        return [o for o in out if (o["score"] or 0) > 0][:limit]

    # ------------------------------------------------------------------ REFLECT
    def reflect_vendor(self, *, vendor_id: str, query: str, invoice_id: str | None = None) -> dict[str, Any]:
        tags = [vendor_tag(vendor_id)]
        request = {"bank_id": self.bank_id, "query": query, "tags": tags, "tags_match": "all_strict", "budget": "mid"}
        started = time.monotonic()
        try:
            if self.backend != "hindsight":
                raise MemoryUnavailable("Reflect is a Hindsight capability; it is unavailable on the local fallback store.")
            self.ensure_bank()
            resp = self._hs().reflect(bank_id=self.bank_id, query=query, tags=tags, tags_match="all_strict",
                                      budget="mid", include_facts=True)
            based_on = []
            if resp.based_on and resp.based_on.memories:
                based_on = [{"id": m.id, "text": m.text, "document_id": m.document_id, "metadata": m.metadata or {},
                             "tags": m.tags or [], "mentioned_at": m.mentioned_at} for m in resp.based_on.memories]
            based_on = [b for b in based_on if not self._foreign(b, vendor_id)]
            result = {"text": resp.text, "based_on": based_on}
            event_id = self._log("reflect", vendor_id, invoice_id, request, result, True, None, started)
            self._mark(True)
            return {"ok": True, "backend": self.backend, "event_id": event_id, **result}
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            event_id = self._log("reflect", vendor_id, invoice_id, request, None, False, err, started)
            if self.backend == "hindsight":
                self._mark(False, err)
            return {"ok": False, "backend": self.backend, "event_id": event_id, "error": err, "text": None, "based_on": []}

    # ------------------------------------------------------------------ BROWSE
    def list_vendor_memories(self, vendor_id: str, limit: int = 100) -> dict[str, Any]:
        try:
            if self.backend == "hindsight":
                self.ensure_bank()
                resp = self._hs().list_memories(bank_id=self.bank_id, tags=[vendor_tag(vendor_id)], tags_match="all_strict", limit=limit)
                items = [{"id": i.id, "text": i.text, "type": i.fact_type, "document_id": i.document_id, "metadata": i.metadata or {},
                          "tags": i.tags or [], "mentioned_at": i.mentioned_at, "occurred_start": i.occurred_start,
                          "source": "hindsight"} for i in resp.items]
                return {"ok": True, "backend": self.backend, "total": resp.total, "items": items}
            if self.backend == "local":
                rows = db.query("SELECT * FROM local_memories WHERE vendor_id=? ORDER BY timestamp DESC", (vendor_id,))
                items = [{"id": f"local-{r['id']}", "text": r["content"], "type": "world", "document_id": r["document_id"],
                          "metadata": db.loads(r["metadata"], {}), "tags": db.loads(r["tags"], []), "mentioned_at": r["timestamp"],
                          "occurred_start": r["timestamp"], "source": "local"} for r in rows]
                return {"ok": True, "backend": self.backend, "total": len(items), "items": items}
            raise MemoryUnavailable("Memory backend disabled")
        except Exception as exc:
            return {"ok": False, "backend": self.backend, "error": f"{type(exc).__name__}: {exc}", "items": [], "total": 0}

    def reset_bank(self) -> dict[str, Any]:
        """Delete all memories (demo rehearsal only)."""
        if self.backend == "hindsight":
            try:
                self._hs().delete_bank(bank_id=self.bank_id)
            except Exception as exc:
                return {"ok": False, "error": str(exc)}
            self._bank_ready = False
            self.ensure_bank()
            return {"ok": True}
        with db.tx() as c:
            c.execute("DELETE FROM local_memories")
        return {"ok": True}


memory = MemoryService()


def iso(dt: str | datetime | None) -> str | None:
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.astimezone(timezone.utc).isoformat()
    return dt
