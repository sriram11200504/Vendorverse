# Submission checklists

Source: official PDF, p8 "Important Rules" and "Submission Requirements". Items marked ⛔ depend on the **Content Guide**, which is referenced but was not attached. Get it from the organisers.

## 1. Master team checklist (from the PDF)
- [ ] **GitHub repository** with clean, documented code
- [ ] **Demo video** showing the agent in action
- [ ] **Live project demo** to judges
- [ ] **Explanation of how Hindsight memory is used** → [docs/HINDSIGHT.md](HINDSIGHT.md) (plus a README section)
- [ ] Project **built using Hindsight** and the memory use is clearly visible (header badge, memory inspector, with/without panel)
- [ ] ⛔ Project **shared based on challenges from the official Content Guide**
- [ ] Every participant **downloaded and used Band AI desktop**, with evidence kept in `docs/band/`

## 2. Individual participant checklist (every team member)
- [ ] ⛔ **Article** as described in the Content Guide
- [ ] ⛔ **Social media post** as described in the Content Guide
- [ ] ⛔ **Video** as described in the Content Guide
- [ ] Band AI desktop installed and used
- [ ] Unknown until we get the Content Guide: platforms, word/duration limits, mandatory hashtags or tags, links, deadlines

## 3. GitHub checklist
- [ ] Repo is public, or shared with the judges if private is allowed (not specified in the PDF)
- [ ] README: problem, architecture, setup, demo path, limitations
- [ ] `.env.example` present; **no real keys** in history (`git log -p | grep -i "api_key="` is clean)
- [ ] `backend/requirements.txt`, `frontend/package.json`, and `pytest` passes
- [ ] Synthetic data clearly labelled
- [ ] Links to the demo video and docs
- [ ] Check the repo renders correctly when logged out

## 4. Demo video checklist
- [ ] Shows Hindsight as the backend (not the local fallback)
- [ ] Interaction 1 → human resolution → retain → interaction 2 → memory changed the action
- [ ] Memory inspector shown
- [ ] Length and format: not stated in the PDF. Check the Content Guide or ask the organisers
- [ ] The link works in a private window

## 5. Judging-day checklist
- [ ] Laptop charged, charger, HDMI/USB-C adapter
- [ ] `scripts.seed --reset-memory` run just before presenting
- [ ] Hindsight and Groq badges green
- [ ] Backup: demo video downloaded locally plus screenshots
- [ ] Each member knows their part of the 3-minute pitch
- [ ] Be ready for: "How is this different from RAG?" (Answer: memories are human-verified outcomes retained over time, vendor-isolated, with timestamps and provenance, and Hindsight extracts facts and observations instead of us chunking documents.) "What if the AI is wrong?" (Answer: it only recommends; humans decide; arithmetic is deterministic.)

## Open questions for the organisers
1. Content Guide link: article/post/video specifics, hashtags, deadlines
2. Submission portal and deadline time
3. Demo video length and hosting format
4. Required evidence of Band AI usage
