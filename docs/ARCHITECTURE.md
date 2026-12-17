# VendorSense architecture

## Components
```
frontend/ (React 19, Vite, Tailwind v4, lucide-react, react-router)
  pages/Dashboard, Upload, Invoices, InvoiceDetail (extraction · 3-way match · investigation · resolution · audit),
        Vendors, VendorProfile, MemoryInspector

backend/ (FastAPI, Python 3.12)
  app/main.py                REST API, upload validation, error mapping
  app/config.py              env-driven settings (no secrets in code)
  app/db.py                  SQLite schema + helpers (JSON columns)
  app/services/extraction.py PyMuPDF row reconstruction → regex fields → line items → arithmetic validation
  app/services/matching.py   Decimal three-way match → typed exceptions with severity, evidence, difference
  app/services/memory.py     Hindsight client wrapper (retain/recall/reflect/list), isolation guard, event log, local fallback
  app/services/agent.py      orchestration trace, deterministic memory relation, Groq JSON + pydantic validation, fallback
  app/services/pipeline.py   workflow: ingest, investigate, decide, retain, read models
  scripts/build_dataset.py   synthetic data + invoice PDFs
  scripts/seed.py            reset DB, push historical invoices through the real pipeline, retain history
  tests/test_flow.py         14 end-to-end tests
```

## Investigation sequence
```
User ──► POST /invoices/{id}/investigate
          1. load_documents       SQLite: invoice, PO, GRNs
          2. three_way_match      (already computed at ingest; deterministic)
          3. recall_vendor_memory Hindsight.recall(tags=[vendor:id], all_strict) ──► isolation guard
          4. relate_memories      overlap of exception types, verified flag, age (deterministic)
          5. reason               Groq gpt-oss-120b (fallback qwen3-32b), temperature 0, JSON mode
                                  run twice in parallel: with memories / without memories
          6. validate             pydantic schema; drop uncited memory ids; retry once; else rule-based fallback
        ◄── recommendation + trace + memories (persisted in investigations)

User ──► POST /invoices/{id}/decision {approve|reject|request_evidence|under_investigation}
          guards: reviewer required; notes + final outcome required when exceptions exist; final decisions immutable
          approve/reject ──► Hindsight.retain(human-verified resolution, timestamp=decision time)
```

## Exception taxonomy (matching.py)
| Type | Category | Severity rule |
|---|---|---|
| duplicate_invoice, missing_po, vendor_mismatch, unknown_vendor | Integrity / Documentation | always high |
| missing_grn, missing_fields, possible_duplicate, arithmetic_error | Documentation / Integrity | medium |
| price_mismatch, quantity_mismatch, unexpected_line_item, unexpected_freight, freight_over_allowance, tax_rate_mismatch | Pricing / Quantity / Charges / Tax | by amount: ≥ 25k high, ≥ 5k medium, else low |

Expected payable = Σ min(invoiced, accepted) × PO price + allowed freight, plus GST at the PO rate. The variance shown is invoice total − expected payable.

## Data model (SQLite)
`vendors`, `purchase_orders`, `grns` (JSON lines) · `invoices` (extracted + match_result JSON, status, sha256) ·
`investigations` (full agent output) · `decisions` (audit, retained flag, memory error) · `memory_events` (every memory call) ·
`local_memories` (offline fallback only).

Invoice status flow: `exception → pending_review → (awaiting_evidence | under_investigation)* → approved | rejected`; clean invoices go `matched → approved`.

## Security & reliability
- Secrets only from env (`.env` git-ignored); `.env.example` provided.
- Upload: `.pdf` extension + `%PDF` magic bytes + 10 MB cap + 10-page cap; scanned PDFs rejected; exact-file re-upload → 409 with the existing id.
- Timeouts: Hindsight 60 s, 2 attempts; Groq 45 s, 2 models × 2 attempts, then deterministic fallback.
- No autonomous financial actions. "Approve" only changes a status.
- Full audit trail per invoice (ingest, memory calls, decisions).
- CORS restricted to configured origins; `ALLOW_RESET` gate on the demo reset endpoint.

## Deployment
- **Local** (primary for judging): `uvicorn` + `vite`.
- **Backend on Render:** build `pip install -r backend/requirements.txt`; start `cd backend && python -m scripts.seed && uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set the env vars from `.env.example` and `ALLOW_RESET=false`. SQLite on Render's free disk is ephemeral, which is acceptable for a demo but not for production.
- **Frontend on Vercel:** root `frontend`, build `npm run build`, output `dist`, env `VITE_API_BASE=https://<render-app>`. Add the Vercel origin to `CORS_ORIGINS`. Add a SPA rewrite (`vercel.json`: `{"rewrites":[{"source":"/(.*)","destination":"/"}]}`).

## Production path
- **Tenant isolation:** one Hindsight bank per customer company (banks are strictly isolated) plus the vendor tags inside it; the bank id derived server-side from the authenticated tenant, never from the client.
- **Access control:** SSO, roles (AP executive / AP lead / auditor), approval limits by amount, maker-checker on approvals.
- Postgres instead of SQLite; object storage for PDFs; async workers for extraction and retain.
- ERP connectors (Tally, SAP B1, Zoho Books) to pull POs/GRNs instead of seed data.
- LLM-assisted extraction and OCR for arbitrary layouts and scanned invoices.
