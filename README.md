# VendorSense

**The AI agent that remembers every vendor's behaviour.**

VendorSense is an Accounts Payable exception-intelligence agent built for **HackWith Hyderabad 4.0** ("AI Agents That Learn Using Hindsight").
It three-way-matches vendor invoices against purchase orders and goods receipts, recalls what happened with **that vendor** before from
**Hindsight** memory, drafts an evidence-backed recommendation, and retains the **human-verified** outcome so the next invoice from the
same vendor is investigated more intelligently.

> All company, vendor, people and transaction data in this repository is **synthetic demo data**. It does not represent a real customer or deployment.

---

## Why memory matters here

AP teams see the same vendor-specific edge cases over and over: a supplier that keeps adding freight to FOR-destination orders, one that bills
from an old price list, a clerk who re-sends paid invoices. A conventional matching tool flags the mismatch every time and forgets the
resolution. VendorSense remembers it.

| | Without memory | With Hindsight memory |
|---|---|---|
| Sri Lakshmi bills an unsupported INR 18,500 freight charge | "Hold & request supporting documents" (generic) | "Request a credit note before approval. This vendor billed unsupported freight on SLIS/26-27/0418, resolved via credit note CN-SLIS-0044. Flag the repeat to procurement." |

Both columns are produced live, side by side, for every investigation. That is the before/after the organisers asked for.

---

## Signature features

| Feature | Problem it solves | How it works |
|---|---|---|
| **Leakage shield** | Teams can't see what repeat vendor errors cost them | Sums credit notes and rejected invoices recorded by humans, plus disputed amounts on open exceptions. Deterministic; no AI estimates. |
| **Déjà vu alert** | Reviewers re-investigate problems the team already solved | The moment an invoice opens, matches its exception types against this vendor's past human decisions and shows the precedent (for example "credit note CN-SLIS-0044"). No AI call; same-vendor only. |
| **Ask the memory** | Know-how leaves when senior staff leave | Ask a plain-English question; VendorSense scopes it to one vendor, runs Hindsight `recall` + `reflect`, and cites the remembered items. On the local fallback it returns recalled items only and says reflect is unavailable. |
| **Vendor DNA + watch score** | Habits are invisible in a flat invoice list | One coloured tile per invoice by exception type; a transparent score (exception rate × 40 + 25 per repeating pattern + 5 per open exception; fewer than 3 invoices = "new"). |
| **Memory constellation & knowledge growth** | Judges and users can't "see" memory | Live view of lessons per vendor in Hindsight and cumulative human-verified lessons over time. |
| **Handover playbook** | Onboarding a new AP executive | Vendor page → print a one-page profile with Hindsight's reflect summary and the vendor's DNA. |
| **⌘K command palette** | Speed | Jump to any invoice, vendor or page, or send a question to Ask the memory. |

## Architecture

```
React (Vite + Tailwind)  ──REST──►  FastAPI
                                       │
     ┌─────────────────────────────────┼───────────────────────────────────┐
     │ extraction.py   PyMuPDF text → fields; missing values flagged, never guessed
     │ matching.py     deterministic Decimal three-way match (Invoice ↔ PO ↔ GRN)
     │ memory.py       Hindsight retain / recall / reflect, vendor-scoped tags + isolation guard
     │ agent.py        tool-based orchestration → Groq structured JSON → schema validation → fallback
     │ pipeline.py     ingest → match → investigate → human decision → retain
     └─────────────────────────────────┬───────────────────────────────────┘
                                       │
                         SQLite (POs, GRNs, invoices, decisions, audit log)
                         Hindsight Cloud bank `deccan-precision-ap`
```

Full detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · Hindsight usage: [docs/HINDSIGHT.md](docs/HINDSIGHT.md)

### Key design rules
- **LLM never does arithmetic.** All money math is Python `Decimal` in `matching.py`. The LLM receives the computed results.
- **Facts vs. suggestions vs. verified outcomes are separated.** Only final human decisions (approve/reject) are retained as
  `HUMAN-VERIFIED AP RESOLUTION`. Interim actions are audited but not retained. AI suggestions are stored *inside* that memory, labelled as suggestions.
- **Vendor isolation.** Every memory carries tag `vendor:<VENDOR_ID>`. Recall uses `tags_match="all_strict"`, and a client-side guard drops anything that names another vendor.
- **No silent memory.** If Hindsight is down, the UI says retrieval failed and the agent proceeds as a first occurrence.
- **Human in the loop.** VendorSense never approves or pays. Every decision needs a reviewer name; exceptions need notes and a final outcome.

---

## Quick start (local)

Prerequisites: Python 3.11+ (tested on 3.12), Node 20+ (tested on 26).

```bash
git clone <your-repo-url> vendorsense && cd vendorsense
cp .env.example backend/.env       # add HINDSIGHT_API_KEY and GROQ_API_KEY
```

**Backend**
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m scripts.build_dataset   # (optional) regenerate synthetic PDFs; they are already committed
.venv/bin/python -m scripts.seed            # load DB + retain vendor history into memory
.venv/bin/uvicorn app.main:app --port 8000
```

**Frontend** (new terminal)
```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (proxies /api to :8000)
```

**Tests**
```bash
cd backend && .venv/bin/python -m pytest -q
```

### Running without keys
- No `HINDSIGHT_API_KEY` → memory uses a **local fallback store**, shown in the UI with an amber "Local fallback (NOT Hindsight)" badge. Use this only for offline development. The submission demo must run on Hindsight.
- No `GROQ_API_KEY` → the agent uses a **deterministic rule-based recommender**, also labelled in the UI. This is also the safety net if Groq rate-limits during the live demo.

### Demo rehearsal reset
```bash
cd backend && .venv/bin/python -m scripts.seed --reset-memory
```
This deletes and re-creates the Hindsight bank, then re-seeds history. Seeding with Hindsight makes ~16 sequential retain calls.
The **Reset demo** button on the dashboard does the same (enabled while `ALLOW_RESET=true`).

---

## Live demo path (deterministic)

| Step | Invoice | What judges see |
|---|---|---|
| 1 | **D1** `SLIS/26-27/0418`, Sri Lakshmi | PO INR 4,50,000 = GRN INR 4,50,000, invoice taxable value INR 4,80,000 → **INR 30,000 unexpected freight**. Memory recalls Sri Lakshmi's past (a price dispute), but no freight history. Godavari's freight history is **not** leaked. Recommendation: hold & request documents. |
| 2 | Human resolution | Reviewer approves net of credit note `CN-SLIS-0044`. The verified outcome is **retained to Hindsight**, and the retained text is shown on screen. |
| 3 | **D2** `SLIS/26-27/0457`, same vendor | INR 18,500 freight. Hindsight recalls D1. "Memory changed the action" → **request credit note**, citing the precedent. |
| 4 | **D3** `KHPL/INV/0007`, new vendor | Similar freight charge, no history → generic recommendation (memory isolation). |
| 5 | Memory inspector | The recall query, tags, recalled memories with timestamps and relevance reasons, influence on the recommendation, and the retain/recall log. |

Full script, pitch and fallback plan: [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)

## Synthetic dataset
- 4 vendors: 3 established vendors plus Kakatiya Hydraulics, a new vendor onboarded 28-Nov-2026
- 19 POs, 18 GRNs
- **12 historical invoices**, **5 historical exceptions**, **4 human-verified resolutions** (one exception is still under investigation)
- Godavari Packaging has **repeated freight-charge discrepancies** (Aug and Oct 2026)
- **3 live-demo invoices** and **8 edge-case scenarios**: perfect match, price, quantity, duplicate, missing PO, missing GRN, tax-rate, vendor mismatch

Generated by [`backend/scripts/build_dataset.py`](backend/scripts/build_dataset.py). The PDFs are in [`data/invoices/`](data/invoices/).

## API (summary)

New: `GET /api/insights`, `GET /api/insights/vendors/{id}`, `GET /api/invoices/{id}/deja-vu`, `POST /api/ask {question, vendor_id?}`.
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Memory and LLM status |
| GET | `/api/dashboard` | KPIs, recent invoices, vendors |
| POST | `/api/invoices/upload` | Upload a PDF (multipart `file`) |
| POST | `/api/samples/{group}/{name}/process` | Process a bundled sample PDF |
| GET | `/api/invoices/{id}` | Invoice, extraction, match, PO/GRN, investigation, decisions |
| POST | `/api/invoices/{id}/investigate` | Recall + reasoning (with- and without-memory) |
| POST | `/api/invoices/{id}/decision` | `{action, reviewer, notes, final_outcome, credit_note_number, credit_note_amount}` |
| GET | `/api/vendors/{id}` · `/memories?q=` · POST `/reflect` | Vendor profile, memory browse/recall, Hindsight reflect |
| GET | `/api/memory/events` · `/api/memory/investigations` | Memory inspection |

Interactive docs: http://localhost:8000/docs

## Known limitations (honest list)
- **OCR is not implemented.** Scanned or image PDFs are rejected with a clear message.
- The extractor targets text-based invoices with labelled fields and `code … qty uom price amount` rows. Arbitrary vendor layouts would need an LLM-assisted extractor.
- Cumulative quantity tracking across multiple invoices against one PO is not implemented. The duplicate check catches identical numbers and same-amount invoices within 30 days.
- Single tenant (one company bank). See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#production-path) for tenant isolation.
- No authentication. The reviewer name is free text. Production needs SSO and role-based approval limits.

## Event compliance
See [REQUIREMENTS.md](REQUIREMENTS.md) for the requirement checklist and [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md).
