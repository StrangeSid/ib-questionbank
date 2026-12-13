# English Paper 1 visuals + SL/HL expansion — apply, embed, deploy (2026-12-13)

Commit: `feat: embed English visual texts, expand SL Paper 1 records` ·
Deploy: https://72fd21f1.ib-questionbook.pages.dev (Cloudflare Pages
`ib-questionbook`, branch main) · Master sha256 after apply:
`a3f770d0ac889001f00109e1d9e2b1b82620c0bc2c08b59bdb0937a8ed1f81b8`
(29,735 → 29,747 records; backup `data/backup-prefixed/pre-english-visuals-questions.jsonl`
sha256 `e7ff01579f72780ef0280e9974e037ab1476e8c6538b9a9e05e74b1eb3b1cc1f`).

## Why was SL so little? (collapse explanation)

Batch1 (`data/mapping/languages/questions.jsonl`) has true per-level records:
English P1 = HL 14 + SL 14 (m25 6+6, n25 4+4, m26 4+4), P2 = 32 SLHL.
Master dedupe merged each SL/HL pair — SL and HL papers carry identical
passages per TZ (verified in the previous lane) — into a single record whose
`course` is the HL canonical record (`dup_group_size=2`, SL id only inside
`sources[]`). After the previous lane's split of the one corrupt merge, master
held HL P1 = 14 but SL P1 = 2 (only the two split-created TZ1 records), i.e.
the SL tab looked nearly empty even though batch1 SL twins existed all along.
(Predicted HLSL records additionally classify as HL in the site's
`levelBaseOf` `/HL/` test — see Remaining gaps.)

Counts per subject × level × paper, master before → after this phase:

| Subject | Level | P1 before→after | P2 |
|---|---|---|---|
| English A Lang & Lit | HL | 14 → 14 | — |
| English A Lang & Lit | SL | 2 → **14** | — |
| English A Lang & Lit | SLHL | — | 32 |
| English A: Language & Literature | HL | 2 → 2 | — |
| English A: Language & Literature | HLSL | 4 → 4 | 8 |
| English A: Literature | HLSL | 4 → 4 | 4 |

## SL expansion (12 twins)

For every collapsed HL record (`dup_group_size=2`) a twin was cloned from the
HL master shape with identity fields from the batch1 SL record (id, SL
`source` paper file/URL, SL `topic_codes` e.g. `en.all.sl.p1.tt-website.01`,
SL facets), `stem_text` = restored full text for that prov from
`english-texts_corrections.jsonl`, `sources`/`canonical_source` = the SL
source entry, `dup_group_size=1`, flag `english_visuals_sl_expansion`.
Full twin records: `data/topicfix/english-visuals_expansions.jsonl`
(gitignored payload, same convention as other lanes; generator committed).
Twins (ids = batch1 SL ids, collision-checked against master):

ENLL-SL-2025-05-TZ1-P1-text2 · TZ2-P1-text1 · TZ2-P1-text2 · TZ3-P1-text1 ·
TZ3-P1-text2 · ENLL-SL-2025-11-TZ1-P1-text2 · TZ3-P1-text1 · TZ3-P1-text2 ·
ENLL-SL-2026-05-TZ1-P1-text1 · TZ1-P1-text2 · TZ3-P1-text1 · TZ3-P1-text2.
Existing HL records kept as-is except `assets` (below). No HL-only records
existed anywhere (the 2 pre-existing SL split records needed no HL twin).

## Visual inventory + embedded graphics

Visual = batch1 `visual_stimulus` flag (graphics/layout carry meaning) for
real papers; text-type judgment for predicted. Text-only types (article,
speech/poem/novel prose, BBC online article) got no image.

Per real combination (× HL+SL = 2 records, 2 page renders each): Website
(Redwoods), Infographic (Digital Nation), Advertorial (Romper), Manifesto
(Gate Theatre), Interview/magazine (Whizz Pop Bang), Fact sheet (NRSPP),
Opinion Piece (The Press), Cartoon/Comic strip (Nina Paley), Advertisement
(Nebraska), Blog entry (AYO) = **10 types × 2 levels = 20 records, 40 PNGs**.
Predicted visuals: infographic (RDA ENGLL M26 T2, 1p), opinion-article
screenshot pages (RDA ENGLL UNK T1, 3p), comic (UNK T2, 1p), digital brochure
(RV M25 T1, 1 cropped tall render) = **4 records, 6 PNGs**. Literature P1:
no visuals (poem/novel/play/memoir prose).

Renders: PyMuPDF, 250 DPI full source-PDF pages from the intro page through
the guiding-question page (each IB page holds a single text), saved
`data/corpus/english-visuals/<record-id>-p<pdfpage>.png` (2067×2924 typical).
RV brochure exception: tall webpage-print cropped intro→Text-2 heading at
2000px wide (literal 250 DPI would exceed PNG limits). Batch1's 110-DPI
crops under `data/corpus/languages/assets/` were superseded (their master
refs `languages/assets/…` resolved in the converter but not in the R2
uploader, so figures 404'd and the renderer's `onerror` hid them — the bug
behind "graphics not showing").

Master asset entries (existing schema + location):
`{"file":"data/corpus/english-visuals/<base>","kind":"visual_stimulus","location":"stem","page":<pdfpage>}`
on 24 records (HL 10 + SL 10 incl. twins + predicted 4); `english_visuals`
flag added there. Stem texts byte-unchanged (asserted in apply script).

Converter: narrow branch in `site/tools/convert_master.py` —
`data/corpus/english-visuals/*` refs emit `url:/img/english/<basename>`,
`key:english:<sha1>` (all other refs unchanged; `site/index.html` untouched,
its renderer passes `/img/…` through). Regen: `convert_master.py` (111 chunks,
29,747 questions, `english_visuals=46` asset entries), `build_search_index.py`,
`validate_site.py` **RESULT OK**. English chunks (`english-a__*`,
`literature__*`): 46 `/img/english/` refs, **0** `../assets/` refs.

## R2 upload (bucket `ibqb-images`, keys `english/<basename>`)

46 PNGs (~85 MB total) uploaded via Cloudflare REST API
(`pipeline/topicfix/english-visuals/upload_r2_english.py`); every key
GET-verified byte-length == local file. First attempt via per-file
`wrangler r2 object put` mostly failed (`fetch failed`, 9/46) — REST rerun
completed 46/46 (1 transient connection reset recovered on resume).
Local PNGs stay in `data/corpus/english-visuals/` as corpus (gitignored;
R2 holds the deployed copies at `/img/english/<basename>`).

## Deploy + verification

Staging refreshed (`site/index.html`, `_headers`, `site/data/`,
`functions/` → `deploy/staging/`), `tsc --noEmit` OK,
`wrangler pages deploy staging --project-name ib-questionbook --branch main`
→ **https://72fd21f1.ib-questionbook.pages.dev**.

Headless-Chrome verification (`verify_live.js`, screenshots read back):
english-a total 74; byLevel HL 16 / SL 14 / HLSL 12 / SLHL 32 in raw course
terms; **SL P1 = 14 records, HL P1 = 16** (14 real + 2 RV predicted HL).
Practice pages load images with `naturalWidth>0` under `/img/english/`:
HL Nebraska advertisement (both pages), HL cartoon (both pages), HL
infographic (both pages), SL Nebraska advertisement — screenshots confirm
the advertisement/comic graphics render under the restored text.
Local staging content is identical to the deployed bytes (same rsync source);
`/img/*` only resolves on the deployed project (Pages Function + R2), so
visual screenshots were taken against the deployment URL.

## Remaining visual gaps

- **m25 TZ1 t1 apartment advertisement + m25 TZ3 t1 Sport NZ website:** the
  IB released PDFs redact these passages, so there is no page to render.
  Texts are restored (previous lane); images would need the listing photos /
  a Wayback screenshot of the campaign page — not done here.
- **BBC online article (n25 TZ1 t1):** paper includes a family photo; prose
  type, no image embedded (existing text-only treatment).
- **RV M25 T2 review:** webpage-print with bike photos; not classified
  visual and its stem is still truncated (chrome-interleaved) — untouched.
- **Predicted UNK ENGLL T1/T2 stems** remain truncated intro-only in master;
  their full passage pages are now embedded as images (mitigation, not a
  text restore — OCR still pending).
- **HLSL predicted records classify as HL** in the site level filter
  (`levelBaseOf` tests `/HL/`), so SL tab = 14 real SL P1 only; fixing that
  is an `index.html` change (out of scope here).
- Some renders' last page is guiding-question-only (authentic page range
  intro→guiding inclusive; e.g. Nebraska p6 is near-blank).
- HL records keep `dup_group_size=2` (kept as-is per instructions; converter
  ignores the field).

## Commands run

```
python3 pipeline/topicfix/english-visuals/build_visuals.py   # census, 46 renders, 12 twins
python3 pipeline/topicfix/english-visuals/apply_visuals.py   # backup-checked apply (idempotent)
python3 site/tools/convert_master.py                         # english_visuals=46, 29747 questions
python3 site/tools/build_search_index.py
python3 site/tools/validate_site.py                          # RESULT OK
python3 pipeline/topicfix/english-visuals/upload_r2_english.py  # 46/46 R2 verified
npx tsc --noEmit -p tsconfig.json                            # deploy/
npx wrangler pages deploy staging --project-name ib-questionbook --branch main  # 72fd21f1
node pipeline/topicfix/english-visuals/verify_live.js <deploy-url> /tmp/english-visuals-verify2  # RESULT OK
```

## Addendum 2026-12-13 — apartment advertisement image (ENLL 2025-05 TZ1 Text 1)

The one remaining redacted-PDF visual gap now embeds the ad's own visuals.
IB PDF check first: TZ1 SL/HL PDF pp.3–4 contain **0 images** and only
"Removed for copyright reasons" text — nothing embeddable there (not used).

Source: identified original listing (Unit 114/154 Mill Point Road, South
Perth, Bourkes). Wayback capture 2024-02-24 of the listing page
(`pipeline/topicfix/english-visuals/bourkes-wayback-20240224.html`) yields
the gallery + floorplan URLs. A Bourkes-page screenshot was not used: it
would embed page chrome and duplicate the stem text; instead the ad's
visual content itself is embedded — exactly the photographs/floorplan the
markscheme describes (skyline+river photo vs unimpressive interior,
floorplan, coloured Bourkes logo):

| File (`data/corpus/english-visuals/`) | Content | Source URL | Size |
|---|---|---|---|
| `ENLL-2025-05-TZ1-P1-text1-ad1.png` | main photo: living interior | bourkes.com.au/wp-content/uploads/2024/01/1P9435-South-Perth.jpg | 1600×1067, 1,906,438 B |
| `ENLL-2025-05-TZ1-P1-text1-ad2.png` | balcony: Perth skyline + Swan River | …/1P9435-South-Perth-1.jpg | 1600×1067, 1,740,615 B |
| `ENLL-2025-05-TZ1-P1-text1-ad3.png` | floorplan + site plan sheet | agentboxcdn.com.au/…/1P9435/fp/170435469147075982-rsz.jpg | 1600×2262, 874,911 B |

Converted by `fetch_ad_image.py` (PNG, ≤1600px wide, <2MB asserted;
provenance in `ad_image_sources.json`). Applied by `apply_ad_image.py`
(backup `data/backup-prefixed/pre-english-ad-image/questions.jsonl`,
sha256 `a3f770d0…` → master `a0163324…`): both
`ENLL-SL-2025-05-TZ1-P1-text1` and `ENLL-HL-2025-05-TZ1-P1-text1` gained
the same 3 `location:"stem"` assets + `visual_stimulus`/`english_visuals`
flags; stems unchanged. R2: `english/ENLL-2025-05-TZ1-P1-text1-ad{1,2,3}.png`
uploaded + GET byte-verified. Regen (`english_visuals` entries 46→52),
`validate_site.py` OK, restaged, deployed
https://059cbc33.ib-questionbook.pages.dev. Live verify on
exams.sidevv.xyz (`verify_live.js`): both records show all 3 images
`naturalWidth>0` under `/img/english/` (1600×1067 / 1600×2262), RESULT OK;
screenshot `/tmp/english-ad-verify/sl-apartment-ad.png` read back.
