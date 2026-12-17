# Demo script & 3-minute pitch

## Before going on stage (T-15 min)
1. `cd backend && .venv/bin/python -m scripts.seed --reset-memory`. The output must end with `Memory failures: 0`.
2. Start the backend (`uvicorn app.main:app --port 8000`) and the frontend (`npm run dev`).
3. The header must show **Hindsight · deccan-precision-ap** (purple/green) and **Groq · openai/gpt-oss-120b**. If it shows "Local fallback", the key is not loaded. Fix it before you present.
4. Open tabs: Dashboard · Upload · Memory inspector.
5. Do one dry run of D1, then reset again (step 1).

## 3-minute pitch (≈ 420 words)

**[0:00 · Problem]** Deccan Precision Components, a Hyderabad manufacturer (synthetic demo company), receives hundreds of supplier invoices a month. Every one has to be matched against the purchase order and the goods receipt note. The matching is the easy part. The hard part is the exceptions: the same vendors make the same "mistakes" again and again, and only the senior AP person remembers how they were resolved last time.

**[0:25 · Limitation]** Today's invoice tools flag the mismatch and then forget. Every exception is investigated as if it were the first one.

**[0:40 · Our approach]** VendorSense is an AP exception agent with **persistent vendor memory** built on Hindsight. We are not just automating invoice processing. **We are giving finance departments persistent institutional memory.**

**[0:55 · Live demo, interaction 1]** Sri Lakshmi Industrial Supplies sends invoice 0418. The PO and GRN are both ₹4.5 lakh; the invoice says ₹4.8 lakh. Deterministic Python finds a **₹30,000 freight charge** that isn't on a freight-included PO. No LLM arithmetic. VendorSense recalls Sri Lakshmi's history from Hindsight: a past price dispute, but no freight issue. Godavari Packaging has two freight incidents in memory, and *none* of them leak in. The recommendation is generic: hold and ask for documents. Our AP lead records the real outcome: credit note CN-SLIS-0044. **That verified outcome is retained to Hindsight.** Here's the exact memory.

**[1:50 · Interaction 2]** Two weeks later Sri Lakshmi sends invoice 0457 with ₹18,500 freight. Same agent, same rules. Left: without memory, "hold and ask". Right: with memory, **"request a credit note before approval. This vendor did this on invoice 0418 and it ended in a credit note. Flag the repeat to procurement."** Memory changed the action.

**[2:20 · Memory inspector]** Judges can see exactly which memory was recalled, when it was remembered, why it was relevant (same vendor, same exception type, human-verified), and how it changed the recommendation. AI suggestions, human decisions and verified facts are kept separate. A human approves every invoice; VendorSense never pays anything.

**[2:40 · Impact & future]** AP is one of the organisers' own suggested agents for a reason: thousands of invoices, recurring edge cases. Next steps: ERP connectors for Tally and SAP, OCR, and one isolated Hindsight bank per customer. VendorSense turns every resolved exception into knowledge the team keeps.

*(Do not quote accuracy, savings or ROI figures. We have not measured any.)*

## Click path
| # | Action | Say |
|---|---|---|
| 1 | Dashboard | "12 historical invoices, 5 exceptions, 4 human-verified resolutions, all in memory." |
| 2 | Vendors → Godavari | "Two freight incidents. Remember this vendor." |
| 3 | Upload → **D1 SLIS/26-27/0418** | Extraction tab: fields read from the PDF |
| 4 | Three-way match tab | ₹4,50,000 / ₹4,50,000 / ₹4,80,000 → ₹30,000 freight exception |
| 5 | AI investigation → Run | Recalled memories are Sri Lakshmi only; no similar incident |
| 6 | Human resolution → Approve, notes, outcome, CN-SLIS-0044, ₹35,400 → Submit | The purple "retained to Hindsight" box |
| 7 | Memory inspector | The retain event with its timestamp |
| 8 | Upload → **D2 SLIS/26-27/0457** → Investigation → Run | "Memory changed the action", side by side |
| 9 | Scroll to the recalled memory card | "Similar incident · Human-verified · Influence on recommendation" |
| 10 | Memory inspector → expand D2 | Recall request JSON (tags, all_strict), memories, influence |
| 11 | (If time) Upload **D3 Kakatiya** | New vendor, no memory, no leakage |

## If something fails
| Failure | Fallback |
|---|---|
| Groq slow or rate-limited | The agent auto-falls back to the deterministic recommender (labelled); the memory effect still shows |
| Hindsight down | The UI shows "Memory retrieval failed". Switch to the pre-recorded demo video. Do **not** switch to the local store and call it Hindsight |
| Wi-Fi down | Pre-recorded video plus screenshots in `docs/screenshots/` (record these during rehearsal) |
| Recall timing | Retain is synchronous, so D2 can recall D1 immediately. If the very first recall looks thin, re-run the investigation once |

## Demo video checklist (2–3 min)
- [ ] Screen plus voice-over follow the click path above
- [ ] The header clearly shows Hindsight (not the local fallback)
- [ ] Show the with/without comparison and the memory inspector
- [ ] Say "synthetic demo data" once
- [ ] Upload (YouTube unlisted or Drive); check the link in a private window
