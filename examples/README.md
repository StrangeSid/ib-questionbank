# examples/ — synthetic format samples

Two **invented** records that illustrate the question-record format defined
in `pipeline/SCHEMA.md`. They are **not** real exam questions: the stems,
parts, and markscheme notes were written for this repository purely to show
the shape of a record.

| File | Records | Real exam content |
|---|---|---|
| `synthetic-samples.json` | 2 (1 Economics-style, 1 Mathematics-style) | None — synthetic, flagged `synthetic: true` |

Each record carries `_sample_note` / `review_flags: ["synthetic_sample"]`
so it can never be mistaken for bank data, and `source` fields say
`synthetic — none`. The production banks themselves (real past-paper and
predicted-paper questions) are **not** in this public repository; the
per-directory placeholder READMEs under `data/` and `site/data/` describe
what the local data looks like, how large it is, and which `pipeline/`
scripts regenerate it from the local source corpus.

See also the worked example record inside `pipeline/SCHEMA.md`.
