# Working rules (standing)

1. **Economics first** — in every batch, pull, classification, analysis and review, Economics goes first.
2. **All lanes, always** — every classify/analyse/review pass must look into ALL lanes/sources found so far: past-paper mapping (maths, sciences, languages, eco-bm-psych, economics, economics-old), RevisionHub pull, Pestle, official QB6, alt-sources (SME/RDA/etc.), **and predicted papers**.
3. **Predicted papers are in scope** — predicted/mock sets may contain relevant questions. Analyse, classify (aligned/partial/not vs latest syllabus), and review them like other lanes — but keep provenance separate and honest (`Predicted · <publisher>`, never labelled as IB past papers), in their own `data/mapping/predicted-*/` outputs.
4. **Honest provenance** — every record states its true source type (IB past paper / official IB Questionbank / RevisionHub / Pestle / predicted / SME-original…). No mislabelling originals or predictions as past papers.
5. **Latest syllabus first** — align to current subject guide eras (see `syllabus-map/`); older-era questions only with honest era tags + cross-era relevance judgment.
6. **Local index only** for discovery/downloads (`[ib-resource-scraping](https://github.com/StrangeSid/ib-resource-scraping) (a local corpus, not included in this repo)`), never Vercel. Safari logged-in session may be used read-only for gated sites (RevisionHub).
7. **Models:** Muse Ember 1.1 Free #max via `opencode-go` by default.
8. **Document in repo, not chat** — mappings, verdicts, reviews land in `docs/`, `syllabus-map/`, `data/mapping/*/SUMMARY.md`, `data/review/`.
