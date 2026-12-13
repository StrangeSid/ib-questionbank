# English texts (SL+HL) — full-passage restore, corrections-only phase

User decision applied: keep **all** English P1 passage texts, SL and HL — no
copyright suppression. This phase is corrections-only: nothing in master /
site / deploy was modified (CS lane owns master concurrently). Outputs:

- `data/topicfix/english-texts_corrections.jsonl` — **34 rows**
  (schema: `{id, subject, level, prov, session, tz, paper, q_no,
  stem_text_full, parts, status, master_levels_present, split_needed, basis}`;
  `parts` copied unchanged from master — P1 records have `parts: []`)
- `pipeline/topicfix/english-texts/{extract_p1.py, build_corrections.py,
  recovered_texts.json, census.json, corpus/}` — extraction + recovered
  source snapshots (`corpus/`: SportNZ Wayback HTML/txt, Bourkes listing HTML,
  BBC original + IB-excerpt reproduction HTML, `extracted_dump.txt`)

## Key findings (read before merging)

1. **No master P1 record contained a full passage.** Batch1 stems were
   truncated intro + guiding question (~60–220 chars; longer passage lived
   only as a ≤300-char `facets.passage_snippet`). "With-full-text" in the
   census below is therefore **0 everywhere for P1** under the strict
   definition (full body inside `stem_text`); `snippet_only` = intro +
   snippet present, body absent from the record.
2. **The IB released PDFs themselves redact 3 of the 14 real P1 combinations**
   ("Removed for copyright reasons" printed in the paper, both SL and HL
   files, checked — corpus SHA256 match `papers.json`, xtreme/BL mirrors in
   `~/ib-resource-scraping/store/index.sqlite` are the same redacted release;
   no unredacted mirror exists in the local catalog). Those 3 bodies cannot
   come from `pdftotext` at all; they were recovered from the identified
   originals and verified phrase-by-phrase against markscheme quotes
   (see Recovered originals).
3. **Master dedupe collapsed SL+HL** for every real P1 combination (canonical
   record is the HL batch record, `dup_group_size=2`, SL id in `sources[]`).
   SL and HL papers carry the **same two passages per TZ** — verified by
   extracting both files per combination (10/11 PDF combos byte-identical
   after footer-code stripping; the m25 TZ1 infographic differs only in
   pdftotext column order between the SL/HL files — stem uses the HL
   extraction for both rows). So no text is lost by the collapse, but level
   identity is.
4. **One master record is corrupt-merged:** `ENLL-HL-2025-05-TZ1-P1-text1`
   merges **4 batch records from 2 sessions × 2 levels** whose stems were
   identically "Removed for copyright reasons" — m25 TZ1 Text 1 (apartment
   advertisement) and n25 TZ1 Text 1 (BBC language-loss article) are
   different texts. Split-needed: see below.

## Census — master English records (67)

Classes: `suppressed_full` = `text_missing_copyright` flag / stem is the
Removed placeholder · `suppressed_partial` = intro present, body removed in
PDF (Removed marker in snippet) · `snippet_only` = P1 intro+snippet, no full
body in stem · `question_only_p2` = P2 stem is the essay question itself
(no passage expected).

| Subject | Level (master `course`) | Paper | Total | Full-in-stem | Snippet-only | Suppressed (full/partial) | Question-only |
|---|---|---|---|---|---|---|---|
| English A Lang & Lit | HL | 1 | 13 | 0 | 11 | 1 / 1 | 0 |
| English A Lang & Lit | SLHL | 2 | 32 | 0 | 0 | 0 / 0 | 32 |
| English A: Language & Literature | HL | 1 | 2 | 0 | 2 | 0 / 0 | 0 |
| English A: Language & Literature | HLSL | 1 | 4 | 0 | 4 | 0 / 0 | 0 |
| English A: Language & Literature | HLSL | 2 | 8 | 0 | 0 | 0 / 0 | 8 |
| English A: Literature | HLSL | 1 | 4 | 0 | 4 | 0 / 0 | 0 |
| English A: Literature | HLSL | 2 | 4 | 0 | 0 | 0 / 0 | 4 |

Batch1 (`data/mapping/languages/questions.jsonl`, 60 English records) at true
level granularity: P1 = 28 (HL 14 + SL 14; per session m25: 6+6, n25: 4+4,
m26: 4+4), of which per level **2 suppressed-full** (m25 TZ1/t1, n25 TZ1/t1),
**1 suppressed-partial** (m25 TZ3/t1), 11 snippet-only; P2 = 32 whole-question
records (SLHL), unaffected by this phase. The other 12 batch1
`text_missing_copyright` records are French (out of scope here).

Real P1 combinations (14) and restore status — each exists as HL+SL pair:

| Session/TZ/Text | In released PDF? | Restore route | `stem_text_full` chars |
|---|---|---|---|
| 2025-05 TZ1 t1 (advertisement) | **Removed** | recovered original | 3522 |
| 2025-05 TZ1 t2 (infographic) | yes | `pdftotext -layout` | 3121 |
| 2025-05 TZ2 t1 (website) | yes | `pdftotext -layout` | 2044 |
| 2025-05 TZ2 t2 (advertorial) | yes | `pdftotext -layout` | 4836 |
| 2025-05 TZ3 t1 (Sport NZ website) | **Removed** (intro survives in PDF) | recovered original | 2761 |
| 2025-05 TZ3 t2 (manifesto) | yes | `pdftotext -layout` | 1942 |
| 2025-11 TZ1 t1 (online article) | **Removed** | recovered original (IB excerpt) | 4315 |
| 2025-11 TZ1 t2 (fact sheet) | yes | `pdftotext -layout` | 2210 |
| 2025-11 TZ3 t1 (magazine) | yes | `pdftotext -layout` | 2622 |
| 2025-11 TZ3 t2 (opinion piece) | yes | `pdftotext -layout` | 3860 |
| 2026-05 TZ1 t1 (article) | yes | `pdftotext -layout` | 3455 |
| 2026-05 TZ1 t2 (advertisement) | yes (slogan+gloss only; rest is image) | `pdftotext -layout` | 267 |
| 2026-05 TZ3 t1 (comic strip) | yes (speech text) | `pdftotext -layout` | 892 |
| 2026-05 TZ3 t2 (blog entry) | yes | `pdftotext -layout` | 2895 |

## Restored count

34 correction rows = **28 real batch-level rows (HL 14 + SL 14; 11 PDF +
3 recovered-original per level)** + **6 predicted master rows**
(`restored_pdf_predicted`, HLSL): RDA ENGLL M26 T1/T2, RDA ENLIT M26 T1/T2,
RDA ENLIT UNK T1/T2 — extracted from their predicted-paper PDFs under
`data/corpus/predicted-humlang/papers/`; HL/SL file pairs for the two M26
papers verified text-identical. Row `id` is the master canonical id; `prov`
is the batch1 record id (HL+SL rows share the same `stem_text_full` where
texts are identical). Predicted ENGLL M26 T2 stem is intro + source URL only
(infographic is an image in that PDF).

## Recovered originals (the 3 redacted combinations)

Basis per row carries `redacted_pdf`, markscheme PDF/page, identified source
and quote checks. Markscheme = HLSL P1 marking notes for that TZ (p.4).

- **2025-05 TZ1 t1 — apartment advertisement.** Identified: Bourkes listing
  copy for Unit 114, 154 Mill Point Road, South Perth ("Discover your
  ultimate sanctuary! …"), sold 6 Jan 2024, "$569,000 Offers" (oldlistings).
  **21/21** markscheme quoted phrases verified in the recovered body
  (incl. "unparalleled lifestyle experience", "tested daily by the
  caretaker", "cultivate and gather your own herbs…", sanctuary bookends).
  Guiding question was on the redacted pages — **not recovered, not
  invented** (stem has no guiding line; keep `no_guiding_question`).
- **2025-11 TZ1 t1 — BBC Future article** by Mithu Sanyal, "'I can't say my
  own name': The pain of language loss in families". Recovered text is the
  **IB-adapted excerpt** as reproduced by a teacher practice page (incl. IB
  source line "Source adapted for the examination" and guiding question
  "How and to what effect is narrative voice used in this text?"), cross-
  checked against the BBC original; **7/7** markscheme phrases verified.
  Guiding question recovered → drop `text_missing_copyright` +
  `no_guiding_question` on merge.
- **2025-05 TZ3 t1 — Sport NZ "It's Time" campaign page.** Body copy from
  Wayback capture 2023-04-06 of sportnz.org.nz/its-time (saved in
  `corpus/`); **12/12** markscheme phrases verified ("Watch. Follow.
  Support.", "That's right Aotearoa", "level playing field", …). Intro line
  is the PDF's own. Guiding question **not recovered** (a Reddit recall
  paraphrases it — not used as verbatim). Image-overlay text (e.g. the
  "she'll be right"→"brilliant" slogan graphic, Silver Ferns photo) is not
  in the HTML text layer and remains unrecovered; existing page-crop assets
  are the visual reference.

Caveat for merge lane: for these 3, exact IB excerpt boundaries/layout
(screenshots) cannot be verified against the redacted PDF — only
identification + markscheme quotes. `basis.method` says so explicitly.

## Split-needed (new-record proposals)

**Only one master record needs splitting.** All ids below already exist in
batch1 (`data/mapping/languages/questions.jsonl`) — nothing invented:

| Proposed record id | Session × level | Text | Stem from correction rows (prov) |
|---|---|---|---|
| `ENLL-HL-2025-05-TZ1-P1-text1` | 2025-05 HL | apartment advertisement (recovered) | prov = same id |
| `ENLL-SL-2025-05-TZ1-P1-text1` | 2025-05 SL | apartment advertisement (recovered) | prov = same id |
| `ENLL-HL-2025-11-TZ1-P1-text1` | 2025-11 HL | BBC article (recovered IB excerpt) | prov = same id |
| `ENLL-SL-2025-11-TZ1-P1-text1` | 2025-11 SL | BBC article (recovered IB excerpt) | prov = same id |

Delete the merged master record; create these 4 from their batch1 records
(all non-stem fields from batch1 — note the merged master's
`topic_codes`/`text_type` are m25's "Advertisement" and are wrong for the
two n25 records; batch1 n25 records carry `unknown.01`/low confidence —
merge lane may retopic from the markscheme "Online article").

**No other split is needed for text reasons:** the other 12 real master P1
records each merge HL+SL files whose passages are identical (asserted in
validation). *Optional* per-level expansion (if the site wants separate
SL/HL records regardless): every real P1 master record splits into its
`ENLL-HL-…` / `ENLL-SL-…` batch pair (ids in `sources[]`, one correction row
per prov already emitted) — 13 master records → 28 level records, 16 after
the mandatory split above → then 28 with full expansion.

## Blockers (not restored; stems remain intro-only)

| Master record | Why | Next step |
|---|---|---|
| `PRED-RV-ENGLL-HLSL-M25-P1-T1` | Brochure is an image in the RV webpage-print PDF (only its FDA citation is text) | Fetch FDA original `digitalmedia.hhs.gov/tobacco/print_materials/CTP-252` (URL in current stem) or OCR the brochure page |
| `PRED-RV-ENGLL-HLSL-M25-P1-T2` | Review text present but interleaved with RV site chrome/UI in a webpage print | Manual segmentation (review body runs from intro line to "…harmful addiction."; RV UI guiding question is on the solutions pages) |
| `PRED-RDA-ENGLL-HLSL-UNK-P1-T1/T2` | Passage pages are images only (text layer = instructions/guiding lines; PDF pp.2–3, 5) | OCR (tesseract available) + manual check; T2 is a comic — layout will be approximate |

Also unrecovered everywhere: guiding questions for m25 TZ1 t1 and m25 TZ3 t1
(redacted pages); visual-only content (photos, floor plan, infographic and
comic artwork) stays referenced via existing `visual_stimulus` page-crop
assets — stems carry the text layer only.

## Merge instructions (later apply lane)

1. For each correction row with `split_needed=false`, group by `id`: set
   master `stem_text` := `stem_text_full` (identical across the HL/SL rows
   of that id). Keep `parts`, flags except: drop `text_missing_copyright`
   wherever present (all rows now have bodies); drop `no_guiding_question`
   only where the recovered/PDF guiding question is in the stem
   (all PDF rows + BBC row; **keep it** for apartment + SportNZ rows).
   Keep `visual_stimulus` flags (assets still the visual reference).
2. `ENLL-HL-2025-05-TZ1-P1-text1`: apply the 4-row split table above first,
   then step 1 per proposed record (drop both flags on the BBC pair; keep
   `no_guiding_question`, drop `text_missing_copyright`, on the apartment
   pair). Real P1 count: 13 → 16 records (28 if per-level expansion chosen).
3. Predicted rows: replace `stem_text` likewise; keep
   `guiding_question_not_in_paper_text_layer` on the two RDA ENGLL M26
   records (their PDF has no guiding question) and `sl_hl_identical_texts`
   (still true). Do not create predicted rows for the 3 blocked records.
4. Re-run site conversion; sanity-check: no English P1 stem contains
   "Removed for copyright"; every real P1 stem length > 250 chars except
   the visual-only Nebraska advertisement (267).

## Validation log

Commands (from repo root):

```
python3 pipeline/topicfix/english-texts/extract_p1.py       → 14 PDFs, 28 blocks
python3 pipeline/topicfix/english-texts/build_corrections.py → exit 0, problems: NONE
```

Checks asserted in `build_corrections.py`:

- **Suppression markers gone:** no `stem_text_full` contains
  "Removed for copyright" / `text_missing_copyright` — PASS (34/34 rows).
- **Spot-check 6 vs fresh `pdftotext`** (head+tail 60 chars of each body
  re-found in a fresh extraction of the HL PDF): 2025-05 TZ2 t1, TZ2 t2,
  2025-11 TZ1 t2, TZ3 t2, 2026-05 TZ1 t1, TZ3 t2 — **6/6 PASS**.
- **SL vs HL:** PDF combos identical after footer-code stripping —
  **10/11 PASS**; m25 TZ1 t2 infographic differs only in extracted column
  order (same content; HL extraction used for both rows). Predicted M26
  HL/SL pairs (ENGLL, ENLIT): identical — PASS. (Assertion "SL≠HL where
  papers differ" is vacuous for real P1: SL/HL papers use identical
  passages per TZ by design.)
- **Recovered-quote checks:** apartment 21/21, BBC 7/7, SportNZ 12/12 — PASS.
- **Counts:** HL P1 restored 14/14 batch records (11 PDF + 3 recovered),
  SL P1 14/14, predicted HLSL P1 6/10 (4 blocked above); P2 untouched.

Skipped (not assigned): French `text_missing_copyright` records (8), site
conversion, OCR for image-only predicted PDFs.
