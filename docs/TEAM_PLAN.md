# 8-hour execution plan (4-member team)

The codebase is already built and tested end to end in offline mode (local memory, deterministic agent). On the day, the work is:
**connect the real services, verify, harden, personalise, present.** This plan follows that order.

Roles: **M1** Frontend · **M2** Python/AI · **M3** Full-stack/data · **M4** UX, testing, pitch & submission

| Hour | M1 Frontend | M2 Python/AI | M3 Full-stack/data | M4 UX/test/pitch | Done when |
|---|---|---|---|---|---|
| **1 · Setup** | Clone, `npm install`, run UI | Hindsight Cloud account, promo code in Billing, API key; Groq key; fill `backend/.env` | Create the GitHub repo, push, branch rules; check every teammate can run the backend | **Everyone installs Band AI desktop** (mandatory); set up the Band workspace (see below); open the Content Guide | Header shows **Hindsight** and **Groq**; `pytest` green |
| **2 · Extraction** | Polish the Upload page | Smoke-test Hindsight: `python -m scripts.seed --reset-memory` → 0 failures | Generate any extra PDFs; try a hand-made PDF | Write test cases from the 8 scenarios | All 11 sample PDFs extract correctly |
| **3 · Matching** | Match tab tweaks | Check the Groq JSON output on D1/D2 (look at the trace) | Add a 2nd demo storyline if time allows | Edge-case testing: bad files, >10 MB, scanned PDF | Every scenario produces the expected exception |
| **4 · Hindsight** | Memory inspector polish | Tune the recall query/budget; try Reflect on Godavari | Check `memory_events` against what the Hindsight UI shows | Capture screenshots of the Hindsight Cloud UI showing the bank | D2 recalls D1 **on Hindsight**; D1 recalls no Godavari items |
| **5 · Agent + HITL** | Resolution UX | Prompt tuning: citations and facts vs assumptions | Make sure every API failure surfaces in the UI | Draft the 3-min pitch from `DEMO_SCRIPT.md` | "Memory changed the action" shows on D2 with the LLM |
| **6 · Integration** | Responsive check at 1280/1440 | (Optional) deploy backend to Render | (Optional) deploy frontend to Vercel | Full rehearsal #1 with a timer | A complete demo with zero manual fixes |
| **7 · Hardening** | Fix rehearsal issues | Run the failure drills (bad keys) and confirm the banners | README/docs final pass; `.env` not committed | **Content deliverables** (article, social post, video) per the Content Guide | Checklists in `SUBMISSION_CHECKLIST.md` ticked |
| **8 · Submit** | Final UI freeze | Final reset + seed | Tag the release, verify the GitHub links work logged out | Record the demo video; submit the forms; rehearsal #2 | Everything submitted 30 min before the deadline |

## Band AI desktop (mandatory per the PDF)
The PDF requires that participants "download and use Band AI desktop" (https://www.band.ai) but doesn't say how. Suggested use, not claimed as done:
- Each member installs Band and signs in. Create one team workspace "VendorSense".
- Use it for coding collaboration: a planning/architecture agent thread, a frontend thread, a backend thread, and a review/testing thread, each linked to this repo.
- **Keep evidence:** screenshots of the Band workspace and agents, saved in `docs/band/`. The content deliverables may ask for them.
- Don't add Band features to the product; the PDF doesn't ask for that.

> ⚠️ We have not verified Band's current features. Check its docs on the day and adjust the threads above.

## Dependencies
Hindsight key → seed → D1/D2 demo → video. Groq key is optional (deterministic fallback). Content Guide → content deliverables (blocked until we have it).
