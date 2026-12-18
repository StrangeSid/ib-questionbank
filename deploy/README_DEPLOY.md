# Deploy guide — The Question Book

Static site + Pages Functions on Cloudflare. The site is open (no login); progress is saved only in browser local storage, figures are served from R2. Live instance: [exams.sidevv.xyz](https://exams.sidevv.xyz).

## What gets deployed

| Piece | Where |
|---|---|
| Site (single-page app + generated `data/` chunks) | `staging/` — a copy of `site/` plus `functions/`, built before each deploy |
| API (`/api/me`, `/api/progress`) | Pages Functions in `functions/api/` — still deployed, but **unused by the frontend** |
| Images (`/img/*`) | Pages Function in `functions/img/` serving the private R2 bucket |
| Progress store (unused backend) | D1 database `ibqb-progress` (binding `DB`), schema in `schema.sql` |
| Images | R2 bucket `ibqb-images` (binding `IMAGES`) — stays private, no public domain |
| Progress (frontend) | Browser local storage only (`qb-state-v1`, `qb-theme-v1`) — no account, no server sync |

Earlier plans used Cloudflare Access as the login gate, then Clerk sign-in; both were removed on 2026-12-13 (see [`../docs/HOSTING.md`](../docs/HOSTING.md)). The `/api/*` functions remain in `functions/` and fail closed (401) without a Clerk session if probed directly, but the frontend does not call them; `/img/*` is served by its function as before. No auth provider, publishable key, or Pages secret is needed to deploy the current frontend.

## Prerequisites

- A Cloudflare account with a domain on Cloudflare, and `wrangler` logged in (`npx wrangler login`).
- No auth provider or secrets are needed for the frontend (the site is open; progress is local-only).
- Generated site data: `site/data/manifest.json` + per-subject chunks + `search-index__*.json` (see the README’s Quick start).

## One-time setup

1. **D1 database** (existing unused backend — skip if it already exists; only needed if reviving `/api/progress`):
   ```bash
   cd deploy
   npx wrangler d1 create ibqb-progress
   npx wrangler d1 execute ibqb-progress --remote --file=./schema.sql
   ```
   Put the returned `database_id` into `wrangler.toml` (`[[d1_databases]]`, binding `DB`).
2. **R2 bucket** (skip if it exists):
   ```bash
   npx wrangler r2 bucket create ibqb-images
   ```
   Keep it private: no `r2.dev` subdomain, no custom domain. Upload scripts live in `pipeline/assets/` (`upload_r2.py` for corpus figures, `upload_rh.py` for RevisionHub figures; both resume-safely overwrite by key `<lane>/<basename>`).
3. **Staging copy:** `staging/` must contain the current `site/` (index, `_headers`, `data/`) and a copy of `functions/`. Refresh it before every deploy:
   ```bash
   cp site/index.html deploy/staging/index.html
   cp site/_headers deploy/staging/_headers
   rsync -a --delete site/data/ deploy/staging/data/
   rsync -a --delete deploy/functions/ deploy/staging/functions/
   ```
4. **Custom domain:** Workers & Pages → `ib-questionbook` → Custom domains → attach your subdomain (e.g. `exams.sidevv.xyz`). Use the dashboard flow — it creates the proxied DNS record itself; don’t hand-create the CNAME. No login gate or Access application is put in front of it.

## Deploy

```bash
cd deploy
npx tsc --noEmit -p tsconfig.json   # typecheck functions
npx wrangler pages deploy staging --project-name ib-questionbook --branch main
```

Wrangler prints the per-deployment URL (`https://<id>.ib-questionbook.pages.dev`); the custom domain updates with each production deploy.

## Verify

- [ ] Open the site (any browser, no account): it opens directly to content — no sign-in gate and no redirect on load.
- [ ] Mark a question *Got it right*, reload — the mark persists (browser local storage; check `qb-state-v1` in devtools).
- [ ] (Unused backend, optional probe) `GET /api/me` may return 401 — the frontend does not call it, so this does not affect the site.
- [ ] A question with figures shows its images (stem figures and any markscheme figures).
- [ ] Search a common word (e.g. “market”): results appear promptly, page stays responsive.
- [ ] `data/manifest.json` and a sample `search-index__*.json` return 200.

## Backups & notes

- Current frontend progress lives only in each browser's local storage (`qb-state-v1`); there is no server copy to export or back up. `npx wrangler d1 export ibqb-progress --remote --output=backup.sql` exports only the legacy, unused D1 backend store.
- `wrangler.toml` in this directory is reference for bindings (`DB` → `ibqb-progress`, `IMAGES` → `ibqb-images`); the deployed project config lives in Cloudflare (Pages project `ib-questionbook`).
- `index.html` is served `no-cache` via `_headers`.

## Run log 24 — 2026-12-10 KaTeX maths rendering (vendored)

Proper mathematical notation in practice surfaces (stem, sub-parts,
markscheme lines, booklet formulas) via vendored KaTeX 0.16.11
(`site/vendor/katex/`: min js/css + 20 woff2 fonts + LICENSE, 596K total,
relative paths so file:// works). `renderRich()` applies at practice/booklet
render sites only (lists/search previews stay plain):
- PRIMARY: data-lane delimited segments — `\(...\)` inline and `\[...\]`
  display — rendered as-is via KaTeX, never re-scanned (no double-wrapping).
- FALLBACK (undelimited PDF text): conservative detector — unicode
  super/subscripts, symbol/Greek chars, equation tokens (=, ^, _), function
  names, numeric fractions (`\frac`), units (`m/s²` -> `\mathrm{m/s^{2}}`),
  chemical tokens (H2O, C6H12O6, and element subscripts inside compound
  equation tokens). Prose (NZ$24, dates, Paper 2, codes) stays plain;
  verified zero .katex elements on a prose-only Eco P1 record. Results are
  cached per field text; markscheme texifies only on reveal.
Verified: Maths integral record renders ∫ properly; capsicum PED markscheme
renders the 9/11 fraction stacked; Chemistry equation renders with →/Δ in
math italics; Physics markscheme texifies on reveal (3 elements). Honest
limit: PDF extraction space-tokenises formulas ("Fe 2 O 3 (s)"), so
subscript position is lost in the source and cannot be reconstructed
client-side — the delimited data-lane text fixes this properly when it lands.
Deploy `5f27947b`.

## Run log 25 — 2026-12-13 texified notation merged + deployed

All lane texify outputs merged into master. Backup first:
`data/master/questions.jsonl` → `data/backup-prefixed/pre-texify-merge/questions.jsonl`
(sha256 `e2861c8b…` before merge). `pipeline/texify-merge/apply_texify.py`
applied all 6861 texify records (maths 3199, physics 1527, chemistry 1436,
economics 237, bm 94, biology 265, ess 32, geography 20, psychology 9,
cs 7, sports 31, dt 4; languages/history/digital-society 0) matched by
id + subject + part/markscheme labels + stem signature, per master line
(duplicate ids resolved by best fingerprint; identical copies in order) —
0 unmatched/ambiguous/mismatched. Verified per-line against the backup
that only stem/part/markscheme text changed; master sha256 after:
`3194c00c…`; re-running the merge is byte-identical (idempotent).
Per-group counts: `pipeline/texify-merge/SUMMARY.md` + `MERGE_LOG.md`.

Site data rebuilt from the merged master: `convert_master.py` exit 0
(111 chunks, 29834 questions == master per subject, max chunk
2,544,581 bytes). `build_search_index.py` now strips TeX delimiters/
commands before tokenizing (brace contents kept as tokens, so
`\frac{40-55}{55}` indexes as 40/55); indexes rebuilt via
`build_search_index.py` (largest: chemistry 4,106,116 bytes, all
≤ 20 MiB/subject) and `validate_site.py` RESULT OK (exit 0).
Restaged `site/` → `deploy/staging/` preserving `functions/` (refreshed
from `deploy/functions/`) and deployed:
https://227f7d50.ib-questionbook.pages.dev (deployment `227f7d50`).

Live verification (headless Chrome/CDP against the deployment URL):
maths integral record stem renders ∫₁⁹ properly (.katex=1; that record's
chunk carries no per-part markscheme lines, so there is no reveal to
check); chemistry record stem .katex=1 and markscheme-after-reveal
.katex=6; capsicum `ECON-HL-2023-05-TZ0-P3-Q01` markscheme-after-reveal
.katex=12 with stacked `\frac` fractions rendering (its stem is prose);
prose Eco P1 record `RH-ECON-23393-P1-Q01` .katex=0; search
"elasticity capsicum" top hit is the capsicum PED question; gibberish
search returns "No matches" in ~508 ms with the page responsive.
Screenshots (local evidence, not committed):
`/tmp/verify-maths-integral.png`, `/tmp/verify-capsicum-ms.png`.
Data payloads (`data/texify/*.jsonl`, master, `site/data/`, staging)
remain git-ignored; the commits carry tooling only.

## Run log 25 — 2026-12-13 maths notation in list previews

Question list/search/home preview snippets now render through the cached
`renderRich` (delimited primary + fallback detector, display segments forced
inline, truncation never slices a delimited span). The Predicted Maths row
"Find the values of \(u_{2}, u_{3}, u_{4}\) and \(u_{5}\)" now shows proper
subscripts with no raw delimiters in topic lists, subject-question lists,
search results, home matches and the revisit shelf. Eco 2.11 topic page
(95 rows) renders in ~11ms in-page — no lazy rendering needed. Deploy
`9c6a3071`.

## Run log 26 — 2026-12-13 natural unit/subunit order in filter options

Filter panels now sort by hierarchy instead of lexicographically: units
ascending (1,2,...10 numeric; A–E themes; B4<B10 natural segments), topics
grouped level-agnostically by unit (SL/AHL interleaved by subunit number,
unit pseudo-entries first, SL before AHL only on exact ties), Finding
summary and checkbox state use the same comparator
(compareTopicCodes/compareUnits/segCmp). Verified parser assertions +
Maths AA/Eco/Physics panel order headless and on deployment `9e2487c0`.
Note: this deploy carries the parallel dark-lane palette already present in
the working tree (evening ground #100d0b) — untouched by this change.

## Run log 27 — 2026-12-13 topic titles + mapping merged (local only, NOT deployed)

Backup: `data/master/questions.jsonl` →
`data/backup-prefixed/pre-topicfix/questions.jsonl` (sha256 `3194c00c…`
pre-merge). Lane titles consolidated (932 titles, 20 subjects, 0 conflicts)
into tracked `site/tools/topic_titles.json` via
`pipeline/topicfix-merge/consolidate_titles.py`; `convert_master.py` now
looks up (subject, code) titles before the legacy unit-title/code
fallbacks (including sibling-sequence derivation for English "Text N"
codes), so no topic falls back to displaying its raw code.
`pipeline/topicfix-merge/apply_topicfix.py` applied 4757 corrections
vs backup — languages 6 (renumber), bm-psych 222, history 2010, sciences
791, maths-cs-eco 430, ess-geo 431, dt-ds-sports 867 of 869 (2 already
correct) — matched by id + subject + lane stem_sig, empty `topic_codes`
only (languages renumber excepted), `topic_history` appended on change:
0 unmatched/ambiguous/mismatched, reruns idempotent. Per-subject counts
in `pipeline/topicfix-merge/SUMMARY.md` + `MERGE_LOG.md`.
`remaining-review_corrections.jsonl` was ABSENT at apply time and is
EXCLUDED from this merge (flagged in that SUMMARY); remaining empty
topic_codes: 6848 → 2097, mostly sciences (Bio 607, Chem 836, Phys 634).

Regenerated chunks (`convert_master.py` exit 0; 29834 questions ==
master per subject) and search indexes (`build_search_index.py`,
TeX-strip retained; largest chemistry 4,182,765 bytes), `validate_site.py`
RESULT OK. Restaged `site/` → `deploy/staging/` only — NOT deployed.
Verified locally against staging served on port 8145: English, BM,
Psychology, History, Physics and CS topic lists show human titles
(History: 99 topics, 2 unmapped left; mapped History practice heading
human); searches "Cold War" (History), "Asymmetric information" (Eco),
"Advertisement" (English) return sensible top hits; gibberish search
graceful (~508 ms). Screenshots (local, not committed):
`/tmp/topicfix-{english-a,bm,psychology,history,physics,cs}-topics.png`,
`/tmp/topicfix-history-practice.png`.

Committed locally only (tooling + this log; the ux-v2 `site/index.html`
port committed exactly as prepared):
- `feat: topic titles and unmapped mapping for all subjects`
- `feat: port ux-v2 controls to Question Book`
NOT pushed and NOT deployed. To publish after approval:
`git push origin main`, then
`cd deploy && npx wrangler pages deploy staging --project-name ib-questionbook --branch main`.

## Run log 28 — 2026-12-13 remaining-review mapping merged (local only, NOT deployed)

Backup: master (post-topicfix sha256 `f0eafdfc…`) →
`data/backup-prefixed/pre-remaining-review/questions.jsonl`.
`pipeline/topicfix-merge/apply_remaining.py` applied all 1839
remaining-review rows — 1826 assignments (empty `topic_codes` only)
plus 13 AUDIT-REVISED replacements (last in file; replace codes) —
matched by id + subject + per-lane stem_sig (primary recipe 1779 rows,
60 no-sig single-candidate rows; 0 unmatched/ambiguous/mismatched),
plus merger-added `OPT-SPORT` assigned to the 15 still-empty pre-2019
Psychology Paper 3 sport-option records (`PESTLE-PSY-*.BP.TZ0.13/14/15`;
title added via the `consolidate_titles.py` OVERLAY). Empty
`topic_codes`: 2097 → 256 (left: Biology 48, Chemistry 110, Physics 95,
History 1, Sports 2; 46 SL-labelled P3 records intentionally carry
HL-only codes per the lane). Reruns byte-identical (master sha256
`44ea6315…`). Details: `pipeline/topicfix-merge/SUMMARY-remaining.md`
+ `MERGE_LOG.md`. Regenerated chunks (29834 == master) and search
indexes (largest chemistry 4,190,511 bytes), `validate_site.py` OK;
restaged `site/` → `deploy/staging/` only — NOT deployed. Verified
locally on staging (port 8145): Psychology topics list shows the
`OPT-SPORT` row "Paper 3 option · Sport psychology (pre-2019 HL
subtopic 9)" with 15 q; History topics human; search "Cold War" top
hit sensible. Screenshots (local): `/tmp/rr-psych-topics.png`,
`/tmp/rr-history-topics.png`. Committed locally only:
`feat: map remaining unmapped questions (multi-unit review)`.
NOT pushed and NOT deployed. To publish after approval:
`git push origin main`, then
`cd deploy && npx wrangler pages deploy staging --project-name ib-questionbook --branch main`.

## Run log 29 — 2026-12-13 topicfix pushed + deployed (after approval)

At user approval ("push and deploy"): pushed local topicfix commits
`642c76a` (topic titles/mapping), `4f500ad` (ux-v2 port), `ca97636`
(remaining-review mapping) to `origin/main` (`ca97636d…`); pre-checks
(stage ≡ site: index md5 identical, functions synced, manifest same;
tsc clean). Deployed restaged staging:
https://69d840db.ib-questionbook.pages.dev (also live on
https://exams.sidevv.xyz/). Verified live on both URLs (headless):
manifest 200; English/BM/Psychology/History human topic titles
(Psych `OPT-SPORT` row 15 q); mapped History practice opens with human
heading; Units & Topics popup tri-state works (partial selection →
indeterminate, unit click → all topics selected/checked) and Clear
filter resets to All; capsicum practice shows 2 figures and
markscheme KaTeX after reveal (12); searches "Cold War" and
"elasticity capsicum" top hits sensible. Screenshots (local):
`/tmp/live2-{history,psych}-topics.png`.

## Run log 30 — 2026-12-13 CS aligned to FA2027 guide (filter + prune), deployed

CS questions realigned from the old cs-2012 tree (1.1–7.1, A.1–D.4) to the
FA2027 tree only (A1.1–B4.1, 25 subtopics from the official 2027 guide,
syllabus roadmap pp.26–27). Audit of all 283 CS records
(`pipeline/topicfix/cs2027/audit_align.py`, lexicon from guide
understandings, deterministic rules + 11 documented part-read overrides):
ALIGN 181, PARTIAL 32 (pruned: minority-part / weak cross-area / HL-only
content on SL records), PRUNE 70. Backup before apply:
`data/backup-prefixed/pre-cs2027/questions.jsonl` (sha256 `44ea6315…` →
`d37cdcbb…`; non-CS lines byte-identical). `apply_realign.py`: aligned
records recoded to 2027 with `topic_history` append
`{from, to, source: "cs2027-realign"}`; 102 pruned records removed from
master and archived in `data/topicfix/cs2027_pruned.jsonl` (payload,
git-ignored). Whole old options B (modelling/simulation) and C (web
science) pruned except HL ANN/genetic-algorithm questions remapped to
A4.3; old 1.1 systems-in-organizations pruned entirely.
CS titles in `site/tools/topic_titles.json` replaced with 2027 roadmap
titles. Regenerated chunks (29732 == master; CS 181),
`build_search_index.py`, `validate_site.py` RESULT OK; restaged
`site/` → `deploy/staging/`; deployed
https://1caa3a43.ib-questionbook.pages.dev (deployment `1caa3a43`,
also live on exams.sidevv.xyz). Verified locally and live (headless
Chrome/CDP, `pipeline/topicfix/cs2027/verify_cs.js`): CS topics page
shows only 2027 codes/titles (181 questions · 20 topics, no Unmapped
row), search "packet switching" hits CS, search "dark web" (pruned
old-only) returns no CS hits. Screenshots (local, not committed):
`/tmp/cs2027-topics.png`, `/tmp/cs2027-live-topics.png`.

## Run log 27 — 2026-12-13 Your-set scoping of default page, counts and search

With a non-empty Your set, the default Contents page shows only set subjects,
home/margin stats (`overallStats`) are scoped to the set, the strip Subject
dropdown lists All + set subjects only, home question matches and global
search default scope are restricted to the set (intent subject chips
intersect with the set scope; an explicit strip subject still wins). A saved
subject filter outside the set is cleared on home-route renders; deep links
to non-set subjects still render, with that subject appended to the strip
options so the control stays truthful. Empty set restores full contents.
Verified headless (scoped home 3084 total for Eco+Maths AA, strip options
All+set, "projectile" scoped to 0, stale-filter clear on cold load, deep-link
Physics renders) and on deployment `82936c3c`. This deploy also carries the
locally prepared ux-v2 control/picker/icon port.

## Run log 31 — 2026-12-13 English full passage texts restored + deployed

Backup: master (sha256 `d37cdcbb…`, post-CS-merge; English records
verified drift-free vs the pre-remaining-review backup) →
`data/backup-prefixed/pre-english-texts/questions.jsonl`.
`pipeline/topicfix-merge/apply_english_texts.py` restored full P1
passage stems on 18 master records (12 real + 6 predicted;
`text_missing_copyright` dropped, `no_guiding_question` kept only on
SportNZ + the apartment split pair, other flags kept) and split the
corrupt-merged `ENLL-HL-2025-05-TZ1-P1-text1` into 4 records
(HL/SL × m25 apartment advertisement / n25 BBC Sanyal online article;
new `tt-online-article` + SL `tt-advertisement` codes titled in
`site/tools/topic_titles.json`). English records 67 → 70 (Lang & Lit
HL 13→14, SL 0→2); no English P1 stem retains "Removed for copyright".
Reruns idempotent (master sha256 `e7ff0157…`). Regenerated chunks
(29735 == master; english-a 62) + search indexes, `validate_site.py`
OK; restaged and deployed https://3fb01335.ib-questionbook.pages.dev.
Verified locally and live: HL/SL m25 apartment and HL/SL n25 BBC full
texts in practice (3518/4298 chars); phrase searches "ultimate
sanctuary" and "South Perth" top-hit the split advertisement records.
Screenshot (local): `/tmp/eng-hl-practice.png`. Blocked image-only
predicted records remain snippet-only per the lane report.

## Run log 32 — 2026-12-13 English visual texts embedded + SL Paper 1 expansion

Backup: master (sha256 `e7ff0157…`) →
`data/backup-prefixed/pre-english-visuals-questions.jsonl`.
`pipeline/topicfix/english-visuals/{build_visuals,apply_visuals}.py`
appended 12 SL P1 twin records (batch1 SL ids cloned into the restored HL
record shape; stems byte-unchanged per apply-script assertion) — master
SL P1 2 → 14 (the old master dedupe had collapsed SL/HL-identical texts
into HL-only records, SL ids surviving only in `sources[]`). Visual-type
P1 passages (10 real combinations × HL/SL + 4 predicted) now carry
250-DPI source-page renders in `assets` (`location:"stem"`, 46 PNGs in
`data/corpus/english-visuals/`, R2 `ibqb-images` keys `english/<basename>`,
each GET byte-verified); the old batch1 crop refs (`languages/assets/…`)
404'd because the uploader never resolved that path shape — figures were
silently removed by the renderer's `onerror`. A narrow branch in
`site/tools/convert_master.py` emits `/img/english/<basename>` URLs for
these refs (english chunks: 46 `/img/english/` refs, 0 `../assets/`).
Regenerated chunks (29747 == master; english-a 74) + search indexes,
`validate_site.py` OK; restaged and deployed
https://72fd21f1.ib-questionbook.pages.dev. Verified live headless:
SL P1 = 14, HL advertisement / cartoon / infographic practice pages show
their graphics (`naturalWidth>0`, screenshots read back). Corpus PNGs
stay local (gitignored); R2 serves the deployed copies. Redacted-PDF
visuals (m25 apartment ad, SportNZ) remain text-only — see
`data/topicfix/english-visuals_SUMMARY.md`.

## Run log 33 — 2026-12-13 apartment advertisement image embedded (ENLL m25 TZ1)

The m25 TZ1 Text 1 advertisement ("Discover your ultimate sanctuary!" —
South Perth listing whose IB PDF pages are copyright-redacted, verified
0 images on those pages) now embeds the ad's own visuals: main living
photo, balcony skyline/Swan River photo, and the Bourkes floorplan/site
plan PNGs (1600px, <2MB) fetched from the original listing (Wayback
2024-02-24 gallery/CDN URLs; `fetch_ad_image.py` + `ad_image_sources.json`
in `pipeline/topicfix/english-visuals/`). Backup
`data/backup-prefixed/pre-english-ad-image/questions.jsonl` (sha256
`a3f770d0…`); `apply_ad_image.py` added identical `location:"stem"`
assets + `visual_stimulus` flags to ENLL-SL/HL-2025-05-TZ1-P1-text1 only
(master sha256 `a0163324…`); R2 keys `english/ENLL-2025-05-TZ1-P1-text1-ad{1,2,3}.png`
byte-verified. Regenerated chunks (29747 == master; english_visuals
entries 52) + search indexes, `validate_site.py` OK; restaged and
deployed https://059cbc33.ib-questionbook.pages.dev. Verified live on
exams.sidevv.xyz: both SL and HL records load all 3 images
(`naturalWidth>0`); screenshot read back.

## Run log 34 — 2026-12-14 visual asset corrections merged + deployed

Backup: master (sha256 `a0163324…`) →
`data/backup-prefixed/pre-visual-fix/questions.jsonl`.
`pipeline/topicfix-merge/apply_visual_assets.py` applied all 3079
visual-fix correction rows (languages 62: replace 34 with explicit
`/img/languages/…` urls, append 21, drop 7 trailing; bio-chem 1247
append/1429 assets; phys-maths 1266 append/1526; econ-bm 504 =
replace 483 + append 21/801) — matched by id+subject with cohort
disambiguation for duplicate ids (0 unmatched/ambiguous), assets
fields only, reruns byte-identical (master sha256 `3f7b618d…`).
`convert_master.py` now passes explicit `/img/` asset urls through
verbatim (3815 entries). Regenerated chunks (29747 == master) +
search indexes, `validate_site.py` OK; restaged and deployed
https://2cae8130.ib-questionbook.pages.dev. Verified locally and
live: French P2R passage, Bio MCQ diagram, SportNZ visuals, Econ
given-data tables, Phys/Maths graphs all render (naturalWidth>0);
100/100 sampled new R2 keys HTTP 200; dropped trailing asset absent.
Screenshots (local): `/tmp/vislive-{french,bio,sportnz,econ}.png`.
Remaining gaps: 7 copyright-suppressed French passages (no source),
70 bio-chem QB6 unmatched, 82 maths symbolic-extended skips.

## Run log 28 — 2026-12-14 CS code formatting + code answer boxes

Inspection: master CS text already preserves lines/indentation (0/181 chunk
records had newlines only because convert_slice.clean() collapsed all
whitespace). Fix scoped to CS: clean_preserve() in the converter +
regenerated chunks (validate_site OK, CS 181 records, 123 stems with
line structure). No master reflow applied (script + evidence in
pipeline/topicfix/visual-cs-code-fix/, backup gitignored). Renderer:
CS code lines group into <pre class="codebox"> (never texified), inline
<code class="icode"> spans in prose, markscheme code treated the same on
reveal; code-answer parts (CS + write/code/algorithm wording or code in
stem/neighbouring part) get monospace boxes with Tab=4 spaces/Shift+Tab
dedent, persistence unchanged. Verified Java/pseudocode/MS rendering,
Tab+persist, maths unchanged, phone internal scroll; deployed `292fa345`.

## Run log 35 — 2026-12-17 case-study / stimulus paragraph reflow + deployed

Fixed "wall of text" long BM/Economics stems (root causes: lane extractors
collapsing whitespace, converter `clean()` flattening every non-CS subject).
New shared helper `pipeline/structured_text.py` (blank-line/vertical-gap
paragraphs, `## `/`Text A:`/marker blocks, numbered stimulus paragraphs,
bullets, markdown pipe tables incl. PDF aligned-row conversion, page-furniture
strip). Updated lanes: `eco-bm-psych/{extract,segment,build}.py`,
`economics/extract_segment.py`, `economics-old/extract_old.py`,
`predicted-economics/build_questions.py`, `revisionhub/map.py`,
`qb6/parse.py`, `pestle/extract_pestle.py`. `revisionhub/map.py` also strips
`![[shared-context:...]]` placeholders from parts/markschemes (118 records).
All lanes regenerated (exit 0; counts unchanged except qb6 5115→5114 from
stale EXEX keys); lane backups in
`data/backup-prefixed/pre-format-fix/<lane>/`. Master text fields refreshed
through new downstream lane `pipeline/format-fix/apply_text_reflow.py`
(master backup `data/backup-prefixed/pre-format-fix-master/questions.jsonl`,
sha256 `3f7b618d…`; changed 20,771 records; texified master fields left
untouched, 2 long Econ stems tex-merged; pre-existing texify fields preserved;
final master sha256 `4c86fe82…`). Converter: `site/tools/convert_slice.py`
uses `clean_structured` for non-CS (CS keeps `clean_preserve`);
`convert_master.py:scheme_lines` uses it; renderer in `site/index.html` adds
`mdh` headings, `mdlist` bullets/numbers and `mdtable` pipe tables for
practice stems/parts (CS path untouched; `previewRich` flattens newlines).
Regenerated chunks (29,747 == master, 111 files, 53.8 MiB) + search indexes;
`validate_site.py` `RESULT OK`; report verification PASS (all 11
`bm__*.json`/`economics__*.json` stems > 1000 chars have `\n\n`, zero_para=0);
`headless_check.js` `RESULT OK`; BM/Economics tables and headings/bullets
DOM-checked + screenshots read back; restaged and deployed
https://bba74504.ib-questionbook.pages.dev; live exams.sidevv.xyz verified
with cache-buster (bm__bm-2024__2.json 46 long stems, 0 without `\n\n`).
Docs/evidence: `pipeline/format-fix/{README,SUMMARY,APPLY_LOG}.md`,
`screenshots` under `/private/var/.../opencode/shot_*2.png`.

## Run log 36 — 2026-12-17 practice split layout (context left, questions right)

Practice screen now removes the right marginal metadata (`marginPractice()`
deleted; `marginEl` empty on practice) and uses a subject-agnostic two-pane
split (`docs/PRACTICE_SPLIT_LAYOUT.md`): left `.practice-context` holds
practice-head + stem/case study/text/diagram + stem figures and is sticky with
its own internal scroll (`100vh - head-h - 88px`, hairline divider; `--head-h`
synced from `.runhead` height); right `.practice-questions` scrolls with the
page and holds a `Questions` eyebrow, all parts/working/markschemes/self-mark
controls, bookmark/status/nav. Split condition = `(stem non-empty || visible
stem figures) && parts.length > 0` for all subjects; no-context (RevisionHub
parts-only) and parts-less records keep a single reading column
(`.layout.single`, margin hidden). `render()` clears `practice-layout` on
navigation. Responsive <=1000px stacks context above questions (static,
underline divider; label hidden); print resets to static flow. Validated:
inline script syntax OK; `headless_check.js` RESULT OK; DOM/CDP harness 52/52
PASS (BM case study sticky/internal scroll, Maths diagram split, English-A,
History, ECON no-stem fallback, widths 1280/1000/900/390 no overflow,
navigation cleanup); screenshots `/var/folders/.../qb-practice-split-shots/`.
Deployed https://3ae9e789.ib-questionbook.pages.dev (live exams.sidevv.xyz
verified with cache-buster: practice split markup present).

## Run log 37 — 2026-12-17 smooth practice split + case-study extraction + R2 upload

1. **Smooth side-by-side practice split** (committed `81b55dd`, `site/index.html`,
   `docs/PRACTICE_SPLIT_LAYOUT.md`): replaced full `view.innerHTML` rebuilds on
   markscheme reveal, self-mark, and bookmark with in-place DOM updates
   (`toggleMarkschemeInPlace`, `updateSelfMarkInPlace`, `updateBookmarkInPlace`,
   `toggleStimulusInPlace`); moved to `doom-ed`-style `.practice-toolbar`
   (`Hide stimulus` / `Show stimulus` + `Formula booklet`), 65ch left reading
   pane with smart sticky (`syncContextSticky()`, no cramped `-88px` inner
   scroll trap), right `.practice-meta` replacing placeholder `Questions` label,
   single-part duplicate text suppression, `.table-scroll` wrappers, bounded
   `.qfig img` height (`420px`), and `.stmt-link` PDF fallback card.
2. **Case-study & stimulus extraction across all affected lanes**:
   - `eco-bm-psych`: `extract.py` skips cover/copyright/instructions/blank/watermark
     pages; `segment.py` recovers full BM P1 case studies (93 records, `[5]`/`[10]`
     line numbers preserved, prompts moved to `parts`), BM P2 case studies &
     tables (104), BM P3 resources (7), Psych P3 research studies (6), and Eco
     P2/P3 extracts/interstitial context (14); `build.py` drops raw `.pdf`
     `statement` assets (`0` left), fixes Psych 2027 specimen P2 Q5 & P3
     resource booklet, and crops 76 real figure exhibits to PNGs.
   - `qb6`: `parse.py` collects all `div.t_qn_q_resource` / `div.q_resource`
     blocks (233 mapped / 219 master records across Economics, Chem, Phys, Bio).
   - `economics` & `economics-old`: strips `Blank page`/`Please do not write`/
     watermarks/combined headers, preserves P3 interstitial context & multi-page
     exhibits (`18` + `12` P3 records).
   - `languages`, `predicted-economics`, `predicted-humlang`, `maths`,
     `revisionhub`: extracts French P2R + English P1 passages, removes P2/BM
     `3500`/`6000`/`700` char caps, fixes `MATHS-AA-SL-2023-11-TZ2-P1-Q07`
     split across `"Please do not write"`, resolves RH markband rubrics and
     recovers `sharedContextMap` / `content` image assets.
3. **Master, R2, chunks, and live deploy**:
   - `pipeline/case-study-fix/apply_case_studies.py` updated `966` master
     records (`sha256` `d0ce1bb8…`); regenerated `site/data/` (`29,747` records
     == master, `0` `.pdf`/`statement` assets across all `site/data/*.json`).
   - `pipeline/case-study-fix/upload_r2.py`: uploaded `93` new `eco-bm-psych` /
     `economics` PNGs to R2 `ibqb-images` (`280/280` live).
   - Validated: `validate_site.py` `RESULT OK`; `headless_check.js` `RESULT OK`
     (16/16); `verify_split.js` `RESULT OK` (20/20).
   - Restaged `site/` + `functions/` → `deploy/staging/` and deployed
     `https://e4e6ac0d.ib-questionbook.pages.dev` (`exams.sidevv.xyz` verified
     live: `practice-toolbar` present, `BM-HLSL-2024-05-TZ1-P1-Q01` stem `6635`
     chars with `0` PDF assets, `/img/eco-bm-psych/2024-11_bm_p1_hlsl_tz1_paper_p3_fig1.png`
     HTTP 200).

## Run log 38 — 2026-12-18 French listening audio clips + markscheme reflow + deployed

1. **Latest diff audited:** uncommitted changes add listening-audio export
   (`site/tools/convert_master.py`: `kind=audio` -> R2 `/img/<lane>/<file>`,
   duration carried; `site/index.html`: `<audio controls>` player, optional
   collapsible `[Audio Transcript]` stem, toggle sticky sync), markscheme/currency
   reflow (`pipeline/structured_text.py`: `clean_markscheme_lines`,
   `strip_margin_line_numbers`, `split_swallowed_bullet_paragraphs`, `$m/$bn`
   escaping; `convert_slice.py`/`convert_master.py:scheme_lines` use it), and
   untracked `pipeline/languages/match_listening_audio.py` (index -> ffmpeg
   probes -> faster-whisper -> clip matching -> mapping/master audio assets,
   27 clips in `data/corpus/languages/audio/clips/`). `site/data/` already
   regenerated (29,747 records, 27 audio assets; validate_site `RESULT OK`,
   `headless_check.js` `RESULT OK`; fallback 4.02 MiB < 5 MiB). Note: full
   markscheme lines are no longer capped at 12 (total chunk payloads 63.6 MiB).
2. **R2 upload:** all 27 MP3 clips (56,092,797 bytes total) PUT to
   `ibqb-images` at `languages/<filename>.mp3` with `Content-Type: audio/mpeg`;
   27/27 HEAD live 200 with matching Content-Length, Range request returns 206.
3. **Functions + staging:** `deploy/staging/functions/img/[[path]].ts` had newer
   audio MIME types + HTTP Range/206 support (not yet in source); copied back to
   `deploy/functions/img/[[path]].ts`. Synced `site/` into `deploy/staging/`
   (preserving `functions/` and `_routes.json`).
4. **Deploy + live verify:** deployed
   `https://42898f5c.ib-questionbook.pages.dev`; cache-busted live
   `exams.sidevv.xyz` index has audio/transcript markup; Chrome CDP live
   practice (FRENCHB-SL-2025-05-TZ0-P2L-textA) shows 5 parts, audio duration
   146.39 s, playback advanced and seek to 30 s worked over 206 range
   responses; transcript toggle opens. Known pre-existing data caveat: 5
   French listening records still have placeholder part text (`1. [–1–]`).
