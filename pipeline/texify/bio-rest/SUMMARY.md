# Texify — Biology + remaining science/humanities (bio-rest lane)

Conservative LaTeX pass over `data/master/questions.jsonl` (read-only).
Changed-only records written to `data/texify/<slug>.jsonl` as
`{id, stem, parts, markscheme}` (`stem` = texified `stem_text`; `parts` /
`markscheme` keep master structure with texified text values).
Master, site and deploy were not modified.

## Script

`pipeline/texify/bio-rest/texify_bio_rest.py`

- `texify(text, subject=None, context=None)` — reusable; `subject` accepts a
  slug (`biology`, `cs`, ...) or a full master subject name;
  `context` is `"stem" | "part" | "markscheme" | None` (None = strict).
- CLI: `python3 pipeline/texify/bio-rest/texify_bio_rest.py [--dry-run]`
  (defaults: master `data/master/questions.jsonl`, out `data/texify/`).
  Prints a JSON summary of per-subject totals/changed/errors.

## Rules applied

Protected spans are never re-processed: existing `$...$` / `\(...\)`,
HTML tags, `<smiles>` blocks, markdown links/images, URLs, fenced/inline code.

- **Biology** (full pass): chemical formulae compact ASCII
  (`CO2` → `\(\mathrm{CO_{2}}\)`), spaced OCR forms (`C 6 H 12 O 6` → one
  formula; `CO 2` → `\(\mathrm{CO_{2}}\)`), unicode sub/superscripts
  (`FADH₂`, `NAD⁺`, `Fe²⁺`, `G₂`, `T₄`), simple ions (`Ca2+`, `Na+`, `H+`),
  formula chains/equations merged into one span with `+` / `\to` / `=`
  (incl. the word-`to` respiration shape when the RHS is a `+` chain),
  Hardy–Weinberg (`p2 +2pq +q2 = 1` and `p²+2pq+q²=1` →
  `\(p^2 + 2pq + q^2 = 1\)`, plus `2pq×N=...` workings), pH only with
  inequalities (`pH < 7`; plain `pH 7.2` untouched), stats symbols
  (`p < 0.05`, `χ² = ...`, `SD = ...`, `σ = ...`, `x̄`),
  `mol dm-3`/`mmol litre –1` style units with adjacent values,
  value-adjacent units (`26°C`, `1000 µm`, `5 cm³`, bare degrees),
  `×10^n` in caret/unicode/OCR-flattened forms, % -change workings.
  Plain species without digits (ATP, ADP, NADH, NaCl, HCl) stay text.
- **Computer Science**: only isolated pure-math spans — complexity
  (`O(n log n)` → `\(O(n \log n)\)`, `Olog(n)` → `\(O(\log n)\)`),
  binary/hex subscripts (`1010₂` → `\(1010_2\)`), powers (`2^8`),
  numeric `×` workings. Code blocks/identifiers untouched; when in doubt,
  unchanged.
- **ESS / Geography / DT / Sports**: worked-calc idioms — % change with
  `×100` → `\frac{...}{...} \times 100 = ...\%` (including OCR-flattened
  forms validated against the stated result), numeric `×`/`÷` chains with
  `=`, fractions on visibly-calc lines, value+unit (`°C`, `µm`, `cm³`,
  `mol dm-3` where applicable), `×10^n`, whitelist/generic chemical
  formulae (`CO2`, `CH4`, `O2`, `VO2`/`VO₂max` in Sports). Prose
  percentages/dates untouched.
- **History / Digital Society**: same strict calc rules only
  (History: no chemical formulae; DS: CS-style complexity/binary rules
  enabled). Result was **zero changed records** for both — reported as-is.

Explicit false-positive exclusions (found by auditing wrapped spans):
Creative Commons licence tokens (`CC BY 3.0`, `CC0`), F1/F2 generations,
PS1/PS2 photosystems, `SPF50`, DOI strings (`10.1183/09031936...`),
mark allocations (`[4×1 mark]`), virus subtypes (`H1N1`), `G3P`, `B12`,
counts of 0, counts > 60, and all-`1` counts (`PS1`).

## Counts (master → changed-only output)

| subject (file) | master total | changed | unchanged | changed % | changed fields (stem/part/ms-part instances) |
|---|---:|---:|---:|---:|---|
| biology (`biology.jsonl`) | 4868 | 265 | 4603 | 5.4% | 116 / 67 / 197 |
| cs (`cs.jsonl`) | 283 | 7 | 276 | 2.5% | 1 / 0 / 6 |
| ess (`ess.jsonl`) | 160 | 32 | 128 | 20.0% | 2 / 6 / 43 |
| geography (`geography.jsonl`) | 271 | 20 | 251 | 7.4% | 2 / 4 / 20 |
| history (`history.jsonl`) | 2012 | 0 | 2012 | 0.0% | — |
| dt (`dt.jsonl`) | 320 | 4 | 316 | 1.3% | 1 / 0 / 3 |
| digital-society (`digital-society.jsonl`) | 60 | 0 | 60 | 0.0% | — |
| sports (`sports.jsonl`) | 489 | 31 | 458 | 6.3% | 5 / 5 / 28 |
| **total** | **8463** | **359** | **8104** | 4.2% | |

Output files exist for every subject present in master (all eight);
`history.jsonl` and `digital-society.jsonl` are legitimately empty (0 changed).

Notes on honesty of the low rates: ESS has **zero** `kWh`/`MJ` hits in
master (its changes are % workings + `CO2`/`O2` + `°C`); Geography changes
are mostly `×10^12` reservoirs, degrees and `CO2`; DT only 4 records
(3× `CO2`, 1× `°C`).

## Validation

Commands run from `ib-questionbank/` (all exit 0):

1. `python3 -m py_compile pipeline/texify/bio-rest/texify_bio_rest.py` → exit 0.
2. `python3 pipeline/texify/bio-rest/texify_bio_rest.py --dry-run` → exit 0
   (counts above; `error_count: 0`).
3. `python3 pipeline/texify/bio-rest/texify_bio_rest.py` → exit 0 (writes outputs).
4. Inline validation script over all eight outputs (not saved; write-scope):
   - JSONL parse: 359/359 records parse, 0 errors.
   - Record shape exactly `{id, stem, parts, markscheme}`: 0 violations.
   - Balanced `\(` vs `\)` per text field: 0 unbalanced fields
     (master target fields also have 0 pre-existing unbalanced).
   - No private-use placeholder characters left: 0.
   - Every output id exists in master under the matching subject: 0 mismatches.
   - Changed-only verified: every output record differs from its master
     record in ≥1 field: 0 unchanged records leaked into outputs.
   - `git status --short -- data/master pipeline/SCHEMA.md` → clean
     (master/SCHEMA untouched).
5. Synthetic `texify()` cases (~45): respiration equations (spaced, compact,
   `->`, `→`, word-`to`), Hardy–Weinberg (ASCII/unicode/working), CS
   complexity/binary/powers/code protection, % idioms (all variants),
   `mol dm-3` (incl. newline-split), `°C`/`µm`/`cm³`, DOI/mark-allocation/
   licence/generation exclusions, HTML/URL protection — all behaved as
   documented; three bugs found this way (placeholder-name collision,
   coefficient-adjacent formulae, spaced-fragment fusion) were fixed and re-tested.

### Spot-checks (≥6; old → new excerpts)

1. **Bio Hardy–Weinberg** — `BIO-HL-2025-05-TZ1-P1B-Q04` ms:d:
   `p2 +2pq +q2 = 1` → `\(p^2 + 2pq + q^2 = 1\)`.
   Also `BIO-HL-2025-11-TZ3-P1A-Q38` stem (NBSP form) → same.
2. **Bio respiration / ETC species** — `PRED-RDA-BIO-HL-M26-1A-Q27` stem:
   `NADH, FADH₂, O₂ NAD⁺, FAD, H₂O, ATP` →
   `NADH, \(\mathrm{FADH_{2}}\), \(\mathrm{O_{2}}\) \(\mathrm{NAD}^{+}\), FAD, \(\mathrm{H_{2}O}\), ATP`.
   Synthetic direct `texify()` (no verbatim `C6H12O6+6O2` equation exists in
   master target records): `C6H12O6 + 6O2 → 6CO2 + 6H2O` →
   `\(\mathrm{C_{6}H_{12}O_{6}} + 6\mathrm{O_{2}} \to 6\mathrm{CO_{2}} + 6\mathrm{H_{2}O}\)`.
   Real merged example: ESS `SO3 + H2O → H2SO4` in `PESTLE-ESS-19M.2.SL.TZ0.4`.
3. **Bio units** — `BIO-SL-2019-11-TZ0-P1B-Q1a` ms:a:
   `0.26 mol dm\n–3` → `\(0.26\ \mathrm{mol}\,\mathrm{dm}^{-3}\)`.
4. **CS complexity** — `PESTLE-CS-17N.2.HL.TZ0.18` ms:c:
   `Olog(n) is better than O(n)` → `\(O(\log n)\) is better than \(O(n)\)`;
   `PESTLE-CS-18M.1.SL.TZ0.3`: `2^8/16^2/256` → `\(2^{8}\)/\(16^{2}\)/256`.
5. **ESS energy/% calc** — `PESTLE-ESS-18N.1.SL.TZ0.7` ms:a:
   `(500 − 19)/500 × 100` → `\(\frac{500 - 19}{500} \times 100\)`;
   `PESTLE-ESS-17M.2.SL.TZ0.3` ms:a (OCR-flattened):
   `4 × 100 11.7 = 34%` → `\(\frac{4 \times 100}{11.7} = 34\%\)`.
6. **Geography ×10^12** — `PESTLE-GEO-16N.2.BP.4` ms:c:
   `10 000 × 10 12 kilograms` → `\(10000 \times 10^{12}\) kilograms`.

## Hard cases / known limitations (deliberately left unchanged)

- OCR-flattened workings with the fraction bar lost and no result to
  validate, e.g. ESS `(14.46 − 6.58) 10 = 0.788%` (natural increase) —
  ambiguous, left alone. The `481 500 × 100 ;` and `605 798 × 100 = 75.81%`
  forms *were* wrapped (markscheme-only rule / result-checked).
- OCR-spaced decimals (`106 . 5 × 365`, `38 , 872 . 5`, `= 1 . 2 MJ`):
  partially-matching numbers would corrupt values, so these are left —
  a number-joining pre-pass would be needed first.
- Spaced formulae where OCR dropped the operator between two products
  (`H 2 O H 2 CO 3` in a decarboxylation MCQ): wrapped as one concatenated
  formula — every subscript is still correct, only the missing
  `+`/separator is not invented. Newline-separated MCQ option labels are
  no longer fused (fixed).
- `$` currency pairs are protected as TeX spans (conservative miss if a
  formula sat between two prices on one line).
- Word-form maths left alone: `mean = 10`, “Coefficient of variation =
  standard deviation ÷ mean × 100 %” (Sports MCQ), plain `pH 7.2`,
  `1/5 of the box`, acceptance lists (`Accept 28.57 / 28.6 / 29`).
- Literal `%Δ` workings do not occur in target subjects; the only `Δ` is
  the gene name `CCR5Δ32`, correctly untouched.
- `µmol dm-3` is wrapped (micro prefix handled); superscript units in
  flattened ASCII (`cm2`) only wrap on calc-looking lines / in markschemes.

## Files

- `pipeline/texify/bio-rest/texify_bio_rest.py` (script)
- `pipeline/texify/bio-rest/SUMMARY.md` (this file)
- `data/texify/{biology,cs,ess,geography,history,dt,digital-society,sports}.jsonl`
  (changed-only; `data/**/*.jsonl` is gitignored in this repo — files are on disk)
