"""VendorSense API."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import db
from .config import settings
from .services import agent, pipeline
from .services.extraction import ExtractionError
from .services.memory import memory

log = logging.getLogger("vendorsense")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.get_conn()
    if not db.query_one("SELECT 1 FROM vendors LIMIT 1"):
        log.warning("Database is empty. Run: python -m scripts.seed")
    else:
        from scripts.seed import sync_reference_data  # picks up POs/GRNs added to seed.json (e.g. the testing pack)
        added = sync_reference_data()
        if any(added.values()):
            log.info("Added reference data from seed.json: %s", added)
    yield


app = FastAPI(title="VendorSense API", version="1.0.0", lifespan=lifespan,
              description="Vendor exception intelligence agent with Hindsight memory (synthetic demo data).")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])


def _wf(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except pipeline.WorkflowError as exc:
        msg = str(exc)
        raise HTTPException(status_code=404 if "not found" in msg else 409 if "already" in msg else 422, detail=msg)


# ----------------------------------------------------------------------------- health

@app.get("/api/health")
def health():
    return {"status": "ok", "company": settings.company_name, "memory": memory.status(), "llm": agent.llm_status(),
            "seeded": bool(db.query_one("SELECT 1 FROM vendors LIMIT 1"))}


@app.get("/api/dashboard")
def dashboard():
    return pipeline.dashboard()


# ----------------------------------------------------------------------------- invoices

@app.get("/api/invoices")
def list_invoices(status: str | None = None, vendor_id: str | None = None):
    sql, params = "SELECT id, vendor_id, vendor_name, invoice_number, invoice_date, po_number, total_amount, status, source, match_result, created_at FROM invoices WHERE 1=1", []
    if status:
        sql += " AND status = ?"
        params.append(status)
    if vendor_id:
        sql += " AND vendor_id = ?"
        params.append(vendor_id)
    rows = db.query(sql + " ORDER BY created_at DESC", tuple(params))
    for r in rows:
        m = db.loads(r.pop("match_result"), {})
        r["exception_types"] = m.get("exception_types", [])
        r["exception_count"] = len(m.get("exceptions", []))
    return rows


async def _read_upload(file: UploadFile) -> bytes:
    name = (file.filename or "").lower()
    if not name.endswith(".pdf"):
        raise HTTPException(415, "Only PDF files are accepted")
    data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(415, "File content is not a PDF")
    return data


def _ingest(data: bytes, name: str):
    try:
        return pipeline.process_document(data, name)
    except pipeline.DuplicateFile as dup:
        raise HTTPException(409, detail={"message": "This exact file was already uploaded.", "invoice_id": dup.invoice_id})
    except ExtractionError as exc:
        raise HTTPException(422, detail=str(exc))


@app.post("/api/invoices/upload")
async def upload_invoice(file: UploadFile = File(...)):
    data = await _read_upload(file)
    return _ingest(data, Path(file.filename or "invoice.pdf").name)


@app.get("/api/invoices/{invoice_id}")
def invoice_detail(invoice_id: str):
    return _wf(pipeline.get_invoice_detail, invoice_id)


@app.get("/api/invoices/{invoice_id}/file")
def invoice_file(invoice_id: str):
    row = db.query_one("SELECT file_path, file_name FROM invoices WHERE id = ?", (invoice_id,))
    if not row or not row["file_path"] or not Path(row["file_path"]).exists():
        raise HTTPException(404, "File not found")
    return FileResponse(row["file_path"], media_type="application/pdf", filename=row["file_name"],
                        content_disposition_type="inline")


@app.post("/api/invoices/{invoice_id}/investigate")
def investigate(invoice_id: str):
    return _wf(pipeline.investigate, invoice_id)


class DecisionIn(BaseModel):
    action: Literal["approve", "reject", "request_evidence", "under_investigation"]
    reviewer: str = Field(min_length=2, max_length=80)
    notes: str = Field(default="", max_length=2000)
    final_outcome: str | None = Field(default=None, max_length=1000)
    credit_note_number: str | None = Field(default=None, max_length=60)
    credit_note_amount: float | None = Field(default=None, ge=0)


@app.post("/api/invoices/{invoice_id}/decision")
def decide(invoice_id: str, body: DecisionIn):
    return _wf(pipeline.decide, invoice_id, body.model_dump())


# ----------------------------------------------------------------------------- sample invoices (demo reliability)

def _samples() -> list[dict]:
    out = []
    for group in ("demo", "scenarios", "testing", "new_vendor"):
        d = settings.sample_dir / group
        if d.exists():
            for p in sorted(d.glob("*.pdf")):
                out.append({"group": group, "name": p.name, "size": p.stat().st_size})
    return out


@app.get("/api/samples")
def samples():
    manifest = settings.sample_dir / "manifest.json"
    meta = {m["file"]: m for m in db.loads(manifest.read_text(), [])} if manifest.exists() else {}
    return [{**s, **meta.get(s["name"], {})} for s in _samples()]


@app.post("/api/samples/{group}/{name}/process")
def process_sample(group: Literal["demo", "scenarios", "testing", "new_vendor"], name: str):
    valid = {(s["group"], s["name"]) for s in _samples()}
    if (group, name) not in valid:
        raise HTTPException(404, "Sample not found")
    return _ingest((settings.sample_dir / group / name).read_bytes(), name)


@app.get("/api/samples/{group}/{name}")
def sample_file(group: Literal["demo", "scenarios", "testing", "new_vendor"], name: str):
    valid = {(s["group"], s["name"]) for s in _samples()}
    if (group, name) not in valid:
        raise HTTPException(404, "Sample not found")
    return FileResponse(settings.sample_dir / group / name, media_type="application/pdf", content_disposition_type="inline")


# ----------------------------------------------------------------------------- vendors

@app.get("/api/vendors")
def vendors():
    return pipeline.dashboard()["vendors"]


@app.get("/api/vendors/{vendor_id}")
def vendor(vendor_id: str):
    return _wf(pipeline.vendor_profile, vendor_id)


@app.get("/api/vendors/{vendor_id}/memories")
def vendor_memories(vendor_id: str, q: str | None = Query(default=None, max_length=300)):
    v = pipeline.get_vendor(vendor_id)
    if not v:
        raise HTTPException(404, "Vendor not found")
    if q:
        return memory.recall_vendor(vendor_id=vendor_id, query=q)
    return memory.list_vendor_memories(vendor_id)


@app.post("/api/vendors/{vendor_id}/reflect")
def vendor_reflect(vendor_id: str):
    v = pipeline.get_vendor(vendor_id)
    if not v:
        raise HTTPException(404, "Vendor not found")
    q = (f"Summarise {v['name']}'s billing behaviour with Deccan Precision: recurring invoice exceptions, how they were resolved, "
         f"credit notes issued, and what an AP executive should check first on this vendor's next invoice. "
         f"Only use human-verified outcomes and vendor master facts.")
    return memory.reflect_vendor(vendor_id=vendor_id, query=q)


# ----------------------------------------------------------------------------- memory inspection

@app.get("/api/memory/status")
def memory_status():
    return memory.status()


@app.get("/api/memory/events")
def memory_events(limit: int = Query(default=100, le=500), vendor_id: str | None = None, operation: str | None = None):
    sql, params = "SELECT * FROM memory_events WHERE 1=1", []
    if vendor_id:
        sql += " AND vendor_id = ?"
        params.append(vendor_id)
    if operation:
        sql += " AND operation = ?"
        params.append(operation)
    rows = db.query(sql + " ORDER BY id DESC LIMIT ?", tuple(params + [limit]))
    for r in rows:
        r["request"] = db.loads(r["request"])
        r["response"] = db.loads(r["response"])
    return rows


@app.get("/api/memory/investigations")
def memory_investigations(limit: int = 50):
    rows = db.query("SELECT v.id, v.invoice_id, v.created_at, v.result, i.invoice_number, i.vendor_name FROM investigations v "
                    "JOIN invoices i ON i.id = v.invoice_id ORDER BY v.created_at DESC LIMIT ?", (limit,))
    out = []
    for r in rows:
        res = db.loads(r.pop("result"))
        out.append({**r, "memory": res["memory"], "memory_changed_action": res.get("memory_changed_action"),
                    "with_action": res["with_memory"]["recommendation"]["action_label"],
                    "without_action": res["without_memory"]["recommendation"]["action_label"],
                    "memory_influence": res["with_memory"]["recommendation"]["memory_influence"]})
    return out


# ----------------------------------------------------------------------------- insights (deterministic) + ask memory

class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    vendor_id: str | None = Field(default=None, max_length=20)


@app.get("/api/insights")
def insights_overview():
    from .services import insights
    return insights.overview()


@app.get("/api/insights/vendors/{vendor_id}")
def insights_vendor(vendor_id: str):
    from .services import insights
    out = insights.vendor_dna(vendor_id)
    if not out:
        raise HTTPException(404, "Vendor not found")
    return out[0]


@app.get("/api/invoices/{invoice_id}/deja-vu")
def invoice_deja_vu(invoice_id: str):
    from .services import insights
    return insights.deja_vu(invoice_id)


@app.post("/api/ask")
def ask_memory(body: AskIn):
    from .services import insights
    if body.vendor_id and not pipeline.get_vendor(body.vendor_id):
        raise HTTPException(404, "Vendor not found")
    return insights.ask(body.question.strip(), body.vendor_id)


# ----------------------------------------------------------------------------- new vendor onboarding (human-reviewed)

class OnboardIn(BaseModel):
    reviewer: str = Field(min_length=2, max_length=80)
    vendor: dict


class LinkIn(BaseModel):
    reviewer: str = Field(min_length=2, max_length=80)
    vendor_id: str = Field(max_length=20)


@app.get("/api/invoices/{invoice_id}/vendor-proposal")
def vendor_proposal(invoice_id: str):
    from .services import onboarding
    return _wf(onboarding.proposal, invoice_id)


@app.post("/api/invoices/{invoice_id}/onboard-vendor")
def onboard_vendor(invoice_id: str, body: OnboardIn):
    from .services import onboarding
    try:
        return _wf(onboarding.onboard, invoice_id, body.model_dump())
    except onboarding.Conflict as exc:
        raise HTTPException(409, {"message": str(exc), "vendor": exc.vendor})


@app.post("/api/invoices/{invoice_id}/link-vendor")
def link_vendor(invoice_id: str, body: LinkIn):
    from .services import onboarding
    return _wf(onboarding.link_existing, invoice_id, body.vendor_id, body.reviewer)


@app.get("/api/onboarding")
def onboarding_history(vendor_id: str | None = None, invoice_id: str | None = None):
    from .services import onboarding
    return onboarding.history(vendor_id, invoice_id)


# ----------------------------------------------------------------------------- admin (demo rehearsal)

@app.post("/api/admin/reset")
def admin_reset(include_memory: bool = False):
    if not settings.allow_reset:
        raise HTTPException(403, "Reset disabled (ALLOW_RESET=false)")
    from scripts.seed import seed  # local import: scripts package lives next to app

    return seed(reset_memory=include_memory)
