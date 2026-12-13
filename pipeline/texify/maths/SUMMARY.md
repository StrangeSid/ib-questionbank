# Texify — Mathematics AA/AI (pre-processing lane)

Math spans in `stem_text`, part texts and markscheme part texts are wrapped
in `\( ... \)` with TeX commands. Everything else is preserved byte-for-byte
(original slices outside a wrapped span are emitted verbatim). Master,
site and deploy were NOT modified.

## Files

- Script: `pipeline/texify/maths/texify_maths.py`
  (`texify(text) -> text`, deterministic; CLI defaults resolve paths from
  the repo root; `--input`/`--output`/`--max-records` overridable)
- Output: `data/texify/maths.jsonl` — one JSON object per CHANGED master
  record line: `{"id", "stem", "parts": [{"label", "text"}],
  "markscheme": {"parts": {label: text}}}` (UTF-8, `ensure_ascii=False`)
- This summary: `data/texify/SUMMARY.md`

Subject filter uses the actual master values `Mathematics AA` (1691 lines)
and `Mathematics AI` (1658 lines) = 3349 examined record lines
(3310 unique ids; 39 ids are duplicated in master — output is per master
line, so the merge lane inherits that duplication).

## Counts (final run, exit 0)

```
$ python3 pipeline/texify/maths/texify_maths.py
{
  "examined": 3349,
  "changed": 3199,
  "unchanged": 150,
  "segments_wrapped": 53186,
  "avg_segments_per_changed_record": 16.63,
  "avg_segments_per_examined_record": 15.88
}
```

Output file: 3199 lines, 3171 unique ids. It contains 53189 `\(...\)`
spans in total: 53186 wrapped by this script + 3 pre-existing in master
(protected untouched). Unchanged (150 lines) are records with no
recognisable math text — mostly pure-prose records and source records
whose maths is blank/missing in the extraction (e.g. several
`MATHS-*-2021-*` records whose stems read "Solve the equation .").

## Rules implemented (see script docstring for detail)

- Wrap only recognised math spans (equations/relations, function calls
  and function words, integrals/sums/roots, unicode super/subscripts,
  explicit `^`/`_`, greek/symbol tokens, tuples/intervals, vector arrows,
  binomial `C a b`, derivative patterns, `e^x` patterns, spaced
  coefficient products). Prose, dates/times, "Paper 2", percentages,
  money and bare numbers stay outside.
- TeX conversion inside spans: unicode super/subscripts → `^{...}`/`_{...}`;
  ∫√∑/Σ∏ πθλμσφ Δ ≤≥≠≈≡±∞° ∈∪∩ and ℝℚℤℂℕ → `\mathbb{...}` (incl. `ℤ^{+}`);
  slash fractions between math operands → `\frac{}{}` (dates and
  capital-letter label ratios like `P/Y` excluded);
  `f(x)`, `f'(x)`, `f''(x)`, composition `f(g(x))`, `P(X\ge1)`, trig/log
  (`\sin`, `\log_{2}` for spaced `log 2 x`), spaced derivatives
  (`d y d x` → `\frac{dy}{dx}`, `d 2 y d x 2` → `\frac{d^{2}y}{dx^{2}}`),
  `dy/dx` slash form, binomial `\binom{}{}` (max/min token rule),
  `\overrightarrow{AB}`/`\vec{r}`/`\angle AOB`, degrees `^\circ`,
  units after values (`5 m s⁻²` → `5\mathrm{m\,s^{-2}}`, `km/h` ratios),
  integral/sum spaced ascending limits only (`∫ 1 9` → `\int_{1}^{9}`,
  `Σ r = 1 n` → `\sum_{r=1}^{n}`), `;`/`|`-row matrices →
  `\begin{matrix}` only when row entry counts are equal and ≥2×2.
- Spaced-token (Pestle) heuristics, bounded: `u n`→`u_n`, `u 8`/`S 8`→
  subscript, term-initial single-digit `x 2`→`x^{2}`, digit `1`→subscript
  at term starts, `(x+1) 7`→power, `f x`→`f(x)`, `e x`/`e 2 x`→exponent.
  Ambiguous spaced scripts stay baseline-spaced inside the span
  (`x\ 2`, `1\ 2` — no invented fractions).
- Weak single variables wrap only after cue phrases
  ("value of k", "in terms of x", "where …", "common difference, d");
  hyphenated labels (`x-axis`) and the article "a" are excluded.
- Spans do not cross lines, except consecutive single-math-token lines
  (token-per-line layouts) are joined when the joined sequence
  qualifies and passes garble guards (no ≥3 identical consecutive
  tokens, no `()`/`++`/`--`, no adjacent identical TeX commands).
- Already-texified `\(...\)`, `$$...$$` and mathy `$...$` spans are
  protected. Context-confirmed Symbol-font PUA glyphs are mapped in
  spans only (`\uf03d`→`=`, `\uf0a1/\uf0a4`→ℝ, `\uf0a2`→ℤ, `\uf0a3`→ℂ,
  `\uf071`→θ, `\uf0bc`→≈, …); other PUA/bracket fragments break spans.
- `texify` iterates to a fixed point (max 6 passes), so it is idempotent.
- 3 source fields contain pre-existing stray `\)` artifacts (garbled
  √ extraction): the stray backslash is dropped (the `)` glyph kept)
  so output delimiters are never unbalanced.

## Validation (commands + results)

1. Build: `python3 pipeline/texify/maths/texify_maths.py` → exit 0,
   stats above (~13 s).
2. JSONL parse + balance + label-structure check (heredoc python3 over
   master + output) → exit 0:
   `lines=3199 unbalanced=0 bracketbad=0 bracebad=0 labelbad=[]`
   (every output field: count `\(` == count `\)`, count `\[` == `\]`,
   every span's braces balanced; part/markscheme labels match a master
   record with the same id — master has 39 duplicated ids).
3. Idempotency over all output fields (heredoc):
   `idempotency fields 27135 non-idempotent 0`.
4. Pure-prose assertion: stems matching letters/basic punctuation only,
   ≥5 words (5 such stems in the maths slice) →
   `pure-prose stems=5 changed_by_texify=0`.
5. Spot-checks below (8 records, before/after read back from master
   and output).

Not run (out of lane scope): merge into master, chunk regeneration,
site build, deploy.

## Spot-checks (before → after)

1. Integration — `PESTLE-MAA-22M.1.AHL.TZ1.1` (stem)
   - B: `Find the value of ∫ 1 9 3 x - 5 x d x .`
   - A: `Find the value of \(\int_{1}^{9}3x - 5xdx\) .`
2. Differentiation — `PESTLE-MAA-21N.1.SL.TZ0.5` (stem; part a is
   `f ′ ( 4 )` → `\(f'(4)\)`)
   - B: `The function f is defined for all x ∈ ℝ . The line with equation y = 6 x - 1 is the tangent to the graph of f at x = 4 .` + `g x = x 2 - 3 x and h x = f g x`
   - A: `The function f is defined for all \(x \in \mathbb{R}\) . The line with equation \(y = 6x - 1\) is the tangent to the graph of \(f\) at \(x = 4\) .` + `\(g(x) = x^{2} - 3x\) and \(h(x) = f(g(x))\)`
3. Sequences — `PESTLE-MAA-22M.1.SL.TZ2.2` (stem; part a `u 1` → `\(u_{1}\)`)
   - B: `The n th term of an arithmetic sequence is given by u n = 15 - 3 n .`
   - A: `The n th term of an arithmetic sequence is given by \(u_{n} = 15 - 3n\) .`
4. Binomial — `PESTLE-MAA-22M.1.SL.TZ2.6` (stem)
   - B: `Consider the binomial expansion ( x + 1 ) 7 = x 7 + a x 6 + b x 5 + 35 x 4 + … + 1 where x ≠ 0 and a , b ∈ ℤ + .`
   - A: `Consider the binomial expansion \((x + 1)^{7} = x^{7} + ax^{6} + bx^{5} + 35x^{4} + \dots + 1\) where \(x \ne 0\) and \(a, b \in \mathbb{Z}^{+}\) .`
5. Vectors/matrices AI — `PESTLE-MAI-22M.1.AHL.TZ2.15` (stem)
   - B: `The equation of the line y = m x + c can be expressed in vector form r = a + λ b .` … `The matrix M is defined by 6 3 4 2 .`
   - A: `The equation of the line \(y = mx + c\) can be expressed in vector form \(r = a + \lambda b\) .` … `The matrix M is defined by 6 3 4 2 .` (flattened matrix numbers left linear — see hard cases)
6. Statistics notation — `PESTLE-MAA-21N.2.SL.TZ0.4` (markscheme a)
   - B: `X ~ B 30 , 0 . 05` … `attempt to find P X ≥ 1 (M1)` … `1 - P X = 0`
   - A: `\(X \sim B\ 30, 0.05\)` … `attempt to find \(P(X\ge1)\) (M1)` … `\(1 - P(X=0)\)`
7. Compact unicode superscripts — `PRED-RDA-MATHSAA-HL-M26-P1-Q01` (stem)
   - B: `The function 𝑓 is defined by 𝑓(𝑥) = 𝑥³ − 6𝑥² + 9𝑥 for 𝑥 ∈ ℝ.`
   - A: `The function 𝑓 is defined by \(f(x) = x^{3} - 6x^{2} + 9x\) for \(x \in \mathbb{R}\).`
8. Summation with limits — `PESTLE-MAA-21M.1.AHL.TZ2.12` (part d)
   - B: `Using mathematical induction and the result from part (b), prove that Σ r = 1 n arctan 1 2 r 2 = arctan n n + 1 for n ∈ ℤ + .`
   - A: `Using mathematical induction and the result from part (b), prove that \(\sum_{r=1}^{n}\arctan 1\ 2r\ 2 = \arctan nn + 1\) for \(n \in \mathbb{Z}^{+}\) .` (inner flattened fractions kept linear — see hard cases)

## Remaining hard cases

- Flattened fractions without slash (`1 2`, `π 4`, `9 14`): kept as
  spaced atoms inside the span (`\(x > 1\ 2\)`); converting them to
  `\frac` would invent numerator/denominator grouping that the
  linearised text does not carry.
- Stacked/column-wise garbled markscheme layouts (2023+ PDF extracts):
  repeated-glyph columns, PUA bracket fragments (`\uf8eb`…), stacked
  fractions/integrals whose extraction order is not reading order.
  Only fragments that parse on one line (or guarded token-runs) are
  wrapped; the rest is left as-is.
- Flattened matrices/vectors with no separators (AI `6 3 4 2`,
  `a = 0 c`): wrapped linear only; `\begin{matrix}` is used solely for
  explicit `;`/`|` row patterns with equal entry counts.
- Spaced script ambiguity: `x 2` (power vs subscript vs product),
  `sin 2 x` (sin 2x vs sin²x), `ω 1 , ω 2` lists, `r 2 h`, `10 k km 3`
  exponents on numbers/units. Heuristics in the script handle the
  common cases; the remainder stays baseline-spaced, honestly.
- Integral limits that are not ascending spaced number pairs or
  explicit (`∫ 0 π 3 …`, `∫ π 3 π …` fraction limits): left as
  `\int …` without limits rather than guessing the partition.
- Differentials with lost slash after an operand (`… xydydx …`,
  `2ydydx = …`): joined linear; the `\frac{dy}{dx}` pattern only
  fires at term starts / with an explicit slash, to avoid rewriting
  double-integral `dx dy` endings.
- Conditional-probability bars lost as hair spaces in source
  (`P R ␣␣ B 1`): tokens join linear (`PRB\ 1…`); `P(X=…)` grouping
  has a guard against spaced-fraction right-hand sides.
- Records whose maths is blank in the source extraction (several
  `MATHS-*-2021-*`): nothing to wrap; counted in unchanged.
- Rare garble splits (e.g. "undetermined" → `undeter\min ed` in one
  markscheme): preserved token-faithfully, not rewritten.
- Duplicate ids in master (39 ids): output preserves one line per
  master line (3199 lines / 3171 unique ids); dedup is upstream's call.
