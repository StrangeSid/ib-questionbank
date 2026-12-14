# P0 language visuals fix — phase 1 (assets + R2 + corrections, NO master edit)

Date: 2026-12-14 · Master sha256 unchanged `a0163324c5fb4f5a…` (verified;
merge lane applies corrections). Audit basis:
`pipeline/topicfix/visual-audit/REPORT.md` §§1–3, 5, 6.

Deliverables:
- `data/topicfix/visual-languages_assets.jsonl` — **62 correction rows**
  (34 `replace` existing French, 21 `append` new, 7 `drop` trailing)
- `data/corpus/visual-fix-languages/` — **21 new PNGs** (16 French renders,
  2 SportNZ, 2 BBC, 1 RV)
- `pipeline/topicfix/visual-languages/{build_visuals.py, build_corrections.py,
  upload_r2.py, shot_web.js, upload_manifest.json, upload_summary.json,
  build_report.json}`

## Counts

| Item | Count | Detail |
|---|---:|---|
| FR34 uploaded to R2 `languages/` | 34/34 | pre-check pages.dev HEAD was 0/34 (never uploaded; previous run died before any upload — no partial state found) |
| FR16 rendered + uploaded | 16/16 | 250dpi full pages; title verified on rendered page 16/16 |
| SportNZ visuals | 2 files → HL+SL records | campaign banner + infographic |
| BBC visuals | 2 files → HL+SL records | author portrait + family photo |
| RV T2 | 1 file | cropped review page (see below) |
| Trailing drops | 7 | all verified guiding-only (see below) |
| Copyright-suppressed skipped | 7 | PDF pages verified "Supprimé…" with no title — left as-is |
| **R2 keys uploaded + verified** | **55/55** | REST GET byte-length == local for all; pages.dev HEAD 200 ×55, other 0 |

R2 keys: `languages/french-{b,ab}-…-P2R-text{X}-p{N}.png` ×50 (34 existing +
16 new), `english/ENLL-2025-05-TZ3-P1-text1-web{1,2}.png`,
`english/ENLL-2025-11-TZ1-P1-text1-web{,2}.png`,
`english/PRED-RV-ENGLL-HLSL-M25-P1-T2-p1.png` (full list in
`upload_summary.json`).

## Task notes

1. **FR34 upload-only** — files already in `data/corpus/languages/assets/`,
   master entries already correct; corrections rows are idempotent
   `replace` restatements so the merge lane can apply uniformly. No master
   change strictly required for these to go live (site already requests
   `/img/languages/<basename>`).
2. **FR16 renders** — per REPORT §3b exact PDF+page; saved under
   `data/corpus/visual-fix-languages/` (not `languages/assets/`, per scope);
   corrections `file` fields point there, resolver handles either location.
   The 7 suppressed (§3c) were re-verified: booklet pages contain
   "Supprimé…" and no passage title (Nutri-score ×2, Le bibliobus ×2,
   Le wingfoil ×3) — skipped, no corrections rows.
3. **SportNZ** (ENLL-HL/SL-2025-05-TZ3-P1-text1): IB PDF pp.3–4 redacted.
   Headless screenshots of both the local Wayback HTML (unstyled/broken
   assets over file://) and the Wayback replay URL (blank — 302-chain
   capture) were unusable, so the campaign's own media from the archived
   page HTML was embedded instead: `itstime.gif` banner first frame
   (Black Ferns "IT'S TIME" hero, the visual in the IB screenshot) +
   `itstimeinfographic.jpg` research infographic. **These embed original
   web visuals; the IB PDF itself is redacted.**
4. **BBC** (ENLL-HL/SL-2025-11-TZ1-P1-text1): IB PDF redacted. Embedded
   original BBC article visuals: og:image author portrait (624×351) and
   the childhood family photo (`ychef…/p0ft12hl.jpg`, captioned "Mithu
   Sanyal as a child, with her parents" — the image actually printed in
   the IB paper per markscheme's triangular-family-pose note).
   **Original web visuals, not IB PDF renders.**
5. **RV T2** (PRED-RV-ENGLL-HLSL-M25-P1-T2): review sits entirely on
   RV PDF p.1 — cropped intro→credit line (hero motorcycle photo + full
   review). An initial p.2 crop turned out to be RV solutions UI, not
   stimulus; deleted and re-cropped (single asset).
6. **Trailing drops (7)** — all verified against stems: TZ3-2025 text2 ×2
   and TZ1-2026 text2 ×2 are guiding-question-only pages; TZ3-2026 text2
   ×2 carry the glossary on p6 but the glossary text (virtuosic, G-force,
   …) is **already in stem_text** (verified programmatically), so dropping
   loses nothing; UNK T1 p4 is guiding-only (drop), UNK T2 p5 comic kept
   (not in drop list). Stimulus-page assets retained on every record.
   Dropped R2 objects remain in the bucket (harmless; keys become
   unreferenced after merge).

## Corrections semantics for merge lane

- `replace` (34 FR): set record assets to the single listed entry
  (= existing entry; idempotent).
- `append` (21): append listed entries (FR16 ×1 each; SportNZ ×2 files ×2
  records; BBC ×2 files ×2 records; RV ×1).
- `drop` (7): remove the listed entry (match by `file`) from assets.

## Validation

```
python3 pipeline/topicfix/visual-languages/build_visuals.py    # FR16 16/16 titles on page; SUPPR 7/7 redacted
python3 pipeline/topicfix/visual-languages/build_corrections.py # 62 rows: replace34 append21 drop7
python3 pipeline/topicfix/visual-languages/upload_r2.py         # REST failures=0; pages.dev HEAD 200=55 other=0
shasum -a 256 data/master/questions.jsonl                       # a0163324… unchanged
```

Visual spot-checks read back: French textC page (full passage legible),
SportNZ banner, BBC family photo, RV review crop (hero photo + text),
ad024/floorplan pattern N/A here. Remaining gaps: 7 suppressed French
passages (no source text exists in released booklets), SportNZ/BBC embed
web-original visuals rather than IB page layout, RV T2 stem text itself
still truncated (image now carries the full review), UNK ENGLL full-page
renders retained as-is except the p4 drop.
