# VendorSense: Requirements & Compliance Checklist

Source of truth: *HackWith Hyderabad 4.0 Problem Statement.pdf* (9 pages, read in full).
Status key: ⬜ not started · 🟨 in progress · ✅ done · ⛔ blocked

Last updated: 2026-12-17 (MVP built and tested offline; Hindsight Cloud and Groq not yet connected)

---

## 1. What the PDF actually says

### Mandatory (the PDF uses "must")
| # | Requirement | PDF source | Status |
|---|---|---|---|
| M1 | Every team must build its project with **Hindsight** | p2, Required Technology | 🟨 code complete against SDK v1.3.2; **not yet run against Hindsight Cloud (no key)** |
| M2 | Participants must **download and use Band AI desktop** (https://www.band.ai) | p2 | ⬜ each team member does this ([docs/TEAM_PLAN.md](docs/TEAM_PLAN.md)) |
| M3 | The project must **clearly show how Hindsight memory is used** | p8, Important Rules | ✅ memory inspector, with/without panel, retain receipt |
| M4 | Teams must also share their project based on challenges in the **official Content Guide** | p8 | ⛔ guide not attached |
| M5 | **GitHub repository** with clean, documented code | p8, Submission | 🟨 code + README done; repo not yet pushed |
| M6 | **Demo video** showing the agent in action | p8 | ⬜ script ready ([docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)) |
| M7 | **Live project demo** to the judges | p8 | 🟨 deterministic demo path works locally |
| M8 | **Every team member** completes an **Article, a Social Media post and a Video**, as the Content Guide describes | p8 | ⛔ guide not attached |
| M9 | **Explanation of how Hindsight memory is used** in the solution | p8 | ✅ [docs/HINDSIGHT.md](docs/HINDSIGHT.md) |

### Recommended (the PDF suggests, doesn't require)
| # | Recommendation | PDF source |
|---|---|---|
| R1 | Use any LLM. Groq is suggested (fast, free tier) | p3 |
| R2 | Suggested models: `openai/gpt-oss-120b` and `qwen/qwen3-32b`. **The agent must be ready to handle function-calling errors** | p3 |
| R3 | Hindsight Cloud or the open-source version. Promo code `MEMHACK1218` gives $50 of credits; add it in Billing **after** registering | p2 |
| R4 | Hindsight Community Slack for questions | p2 |
| R5 | Make memory the star and show a clear **before/after**: generic without memory, much better with it | p4 |
| R6 | The value should be obvious **within 60 seconds** of the demo. Tell a story | p4, p8 |
| R7 | Show the learning curve over several interactions | p8 |
| R8 | Keep scope tight: one workflow, one persona, one value proposition | p8 |
| R9 | Use realistic data (Kaggle or HuggingFace, or realistic synthetic data) | p8 |
| R10 | Avoid student-centric projects | p5 |

### Optional
- Coding agents: Code.in, Jules, opencode, or by hand (p3). This list doesn't replace the Band requirement (M2).
- OpenClaw plus the Hindsight plugin (p3). We won't use it.
- Inspiration repo: github.com/vectorize-io/self-driving-agents (p5).

### Judging criteria (p9)
| Criterion | Weight | What judges look for | How VendorSense answers it |
|---|---|---|---|
| Innovation | 30% | A fresh take on a real problem that goes beyond chatbot territory | Vendor-behaviour memory over 3-way match, not OCR or a chatbot |
| Use of Hindsight Memory | 25% | Memory central to the value; the agent clearly improves over time | Interaction 1 vs 2 on the same vendor, a memory-inspection screen, a with/without-memory comparison |
| Technical Implementation | 20% | Clean, well-architected, functional code that handles edge cases | Deterministic matching engine, schema-validated LLM output, failure fallbacks |
| User Experience | 15% | Intuitive; the demo flow tells a story | A scripted two-invoice story in the enterprise UI |
| Real-world Impact | 10% | A genuine problem with a path to adoption | AP exceptions are listed in the PDF itself (p7) as a target use case |

**The project fits the brief.** "Accounts Payable Agent" is one of the organizers' own listed ideas (p7): *"Learns vendor patterns, payment terms, common discrepancies… Remembers past exceptions and resolutions."*

---

## 2. Gaps and ambiguities (need answers)

| # | Issue | Why it matters |
|---|---|---|
| G1 | **The Content Guide is referenced but not attached** (p8: "see official link") | It defines the article, social post and video for every member: platforms, length, hashtags, deadlines. We can't plan M4 or M8 without it |
| G2 | **The PDF names no submission deadline, portal or format** | We need the submission form or link and the cut-off time |
| G3 | **Demo video: no length or hosting format is given** | We need to know whether YouTube, Loom or Drive is expected, and any length limit |
| G4 | **No required evidence of Band AI usage is specified** | We'll keep screenshots and notes in the repo as evidence anyway |
| G5 | **Team size isn't stated in the PDF** | The 4-member plan is your assumption; please confirm it |
| G6 | **Your brief was cut off at "How you must work with me", rule 20** | Please paste the rest if more rules followed |
| G7 | "Eight-hour offline hackathon at Microsoft Hyderabad" and "20,000+ applicants" aren't in this PDF | Fine as context, but neither is a requirement |

---

## 3. Hindsight API facts (verified against the official docs, 2026-12-17)

Docs moved: `hindsight.vectorize.io` now redirects to `hindsight.ai/oss/`, and the repo is now `github.com/hindsightai/hindsight`.

- Install with `pip install hindsight-client`, then `from hindsight_client import Hindsight`.
- Cloud client: `Hindsight(base_url="https://api.hindsight.ai", api_key=..., timeout=30.0)`. The docs don't name an env var, so we'll define `HINDSIGHT_API_KEY` ourselves.
- `create_bank(bank_id, name, mission, disposition={...})`. Banks are strictly isolated.
- `retain(bank_id, content, context, timestamp, document_id, metadata={str: str}, retain_async=False)`. It is **synchronous by default**. Hindsight extracts facts from the content rather than storing it verbatim. `document_id` upserts.
- `recall(bank_id, query, types, max_tokens, budget, tags, tags_match)`. Results include `text`, `type`, `metadata`, `tags`, `document_id`, `mentioned_at` and `scores`, which feed the Memory Inspection screen directly.
- `reflect(bank_id, query, budget, tags, tags_match, response_schema)` returns `text` and `based_on` (the memories used), plus `structured_output` when you pass a schema.
- Async twins exist for each call: `aretain`, `arecall`, `areflect`.

**Checked locally against the installed SDK (v1.3.2):** `retain(..., tags=[...])` exists, so the tags question is resolved. The other method signatures match.

**Still to test against Hindsight Cloud:**
- The docs don't say whether `retain` auto-creates a missing bank.
- The docs give no metadata filter for recall on the server side.

**Isolation decision for vendors:** company-level bank `deccan-precision-ap`, with every vendor memory tagged `vendor:<VENDOR_ID>`. Recall uses `tags_match="all_strict"`, because the default `any` also returns untagged memories. We also filter on `metadata.vendor_id` in our own code as a second check. Fallback if tags fail in testing: one bank per vendor.

---

## 4. Running task list

### Completed
- ✅ Read the official PDF in full and extracted its requirements
- ✅ Checked the Hindsight SDK signatures against the installed package
- ✅ Backend: extraction, three-way matching, memory layer, agent, human-in-the-loop resolution, audit, REST API
- ✅ Synthetic dataset: 4 vendors, 19 POs, 18 GRNs, 12 historical invoices / 5 exceptions / 4 verified resolutions, 3 demo + 8 scenario PDFs
- ✅ Frontend: dashboard, upload, invoices, invoice detail (extraction, match, investigation, resolution, audit), vendors, vendor profile, memory inspector
- ✅ 14 automated tests passing (local memory backend, deterministic agent)
- ✅ Browser walkthrough of D1 → resolution → D2 ("memory changed the action")
- ✅ Docs: README, ARCHITECTURE, HINDSIGHT, DEMO_SCRIPT (pitch), TEAM_PLAN, SUBMISSION_CHECKLIST, .env.example

### Pending
- ⬜ Add `HINDSIGHT_API_KEY` and run `python -m scripts.seed --reset-memory` against Hindsight Cloud
- ⬜ Add `GROQ_API_KEY` and check the LLM JSON output on D1/D2/D3
- ⬜ Push to GitHub
- ⬜ Band AI desktop: every member installs it and keeps evidence
- ⬜ Demo video; optional Render/Vercel deployment

### Blocked
- ⛔ Content deliverables (M4, M8): waiting on the Content Guide
- ⛔ Submission portal, deadline and video format: not in the PDF
