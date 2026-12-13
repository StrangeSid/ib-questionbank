# Texify — Physics + Chemistry (physchem lane)

Pre-processing lane output: plain-text math spans in stem / parts / markscheme parts wrapped as `\( ... \)`. Non-math text is byte-identical; existing LaTeX spans are preserved byte-identical. Parallel lanes (Maths / Bio+rest / Eco+BM+Psych+Languages) produce sibling files for later merge.

- Master input (read-only): `data/master/questions.jsonl`
- Outputs (changed-only): `data/texify/physics.jsonl`, `data/texify/chemistry.jsonl`
- Script: `pipeline/texify/physchem/texify_physchem.py` (`texify(text, subject=None)` reusable)

## Counts

| Subject | scanned | changed (written) | unchanged |
|---|---|---|---|
| Physics | 6180 | 1527 | 4653 |
| Chemistry | 9036 | 1436 | 7600 |

## Method (summary)

- Protected spans (never touched): `$...$`, `$$...$$`, `\[...\]`, `\(...\)`, `\begin..\end`, markdown links/images, URLs, stray `\command` tokens.
- Chemistry: chem equations (formulae + `+`/`→`/`⇌`, coefficients, state symbols as `\mathrm{(g)}` etc.), standalone formulae `H2O`/`SO4^2-`/`Fe3+` -> `\mathrm{H_2O}`, `\mathrm{SO_4}^{2-}`, `\mathrm{Fe}^{3+}`, `[X]` concentration brackets, ΔH/ΔS/ΔG terms, Kc/Kp.
- Physics/general: equations with `=`/inequalities, unicode super/subscripts (`x²`, `10⁻³`, `H₂O`, `x₀²`), `∫√πΔθλμσφ≤≥≠±×÷∞→∝` symbols, powers/log/exp, sci notation `2.5×10^4`, fractions `a/b`, `(expr)/(expr)` -> `\frac`, value+unit quantities only when mathy (powered/slashed/Ω/°C units -> `\mathrm{m\,s^{-2}}` style), vectors `\vec{V}`.
- Conservative guards: dates (`12/05/2026`) never become fractions, `[1]` mark references never become brackets, `%` only inside math spans, no spans across newlines, spaced/garbled formulae are not rejoined.

## Validation

- JSONL parse of both outputs (read-back) — asserted in script.
- Balanced delimiters: `\(` count == `\)` count on every texified field — asserted in script.
- Prose-unchanged: prose segments outside `\( ... \)` spans in the texified text appear byte-identical and in order in the original (alignment check, asserted in script for every field; protected `$...$` spans lie inside those segments and are therefore also checked byte-identical).
- Idempotence on spot-checks: `texify(texify(x)) == texify(x)` — asserted in script.
- Command: `python3 pipeline/texify/physchem/texify_physchem.py` (assertions must pass; exit code reported by the lane runner).

## Spot-checks (before / after)

### Chemistry — combustion / H2O equation — `CHEM-HL-2025-05-TZ2-P1A-Q20`

Before:

```text
What is the coefficient of oxygen when the equation for the complete combustion of ethanol is balanced using the smallest whole numbers? __ C2H5OH + __ O2 → __ CO2 + __ H2O
A. 1
B. 2
C. 3
D. 7
```

After:

```text
What is the coefficient of oxygen when the equation for the complete combustion of ethanol is balanced using the smallest whole numbers?\(\underline{\hspace{1cm}}\mathrm{C_{2}H_{5}OH} + \underline{\hspace{1cm}}\mathrm{O_{2}} \rightarrow \underline{\hspace{1cm}}\mathrm{CO_{2}} + \underline{\hspace{1cm}}\mathrm{H_{2}O}\)
A. 1
B. 2
C. 3
D. 7
```

### Chemistry — enthalpy change ΔH = value with kJ unit (nearest plain ΔH text; Hess/Born-Haber cycle diagrams are image-stripped in master) — `PESTLE-CHMLEG-17N.1.SL.TZ0.13`

Before:

```text
Which statement is correct for this reaction? 
 Fe 2 O 3 (s) + 3CO (g) → 2Fe (s) + 3CO 2 (g) ΔH = −26.6 kJ 
 A. 13.3 kJ are released for every mole of Fe produced. 
 B. 26.6 kJ are absorbed for every mole of Fe produced. 
 C. 53.2 kJ are released for every mole of Fe produced. 
 D. 26.6 kJ are released for every mole of Fe produced.
```

After:

```text
Which statement is correct for this reaction? 
\(Fe 2 O 3 (s) + 3CO (g) \rightarrow 2Fe (s) + 3CO 2 (g) \Delta H = -26.6 \mathrm{kJ}\) 
 A. 13.3 kJ are released for every mole of Fe produced. 
 B. 26.6 kJ are absorbed for every mole of Fe produced. 
 C. 53.2 kJ are released for every mole of Fe produced. 
 D. 26.6 kJ are released for every mole of Fe produced.
```

### Chemistry — equilibrium constant calc [X] brackets — `CHEM-HL-2025-05-TZ3-P1B-Q01`

Before:

```text
The equilibrium was investigated at 0 °C and it was found that 0.00732 moles of NO2, remained in the container from the original 0.0100 moles. Determine the value of the equilibrium constant, K for this equilibrium at 0 °C. K = [N2O4] [NO2]2
```

After:

```text
The equilibrium was investigated at \(0^{\circ}\mathrm{C}\) and it was found that 0.00732 moles of \(\mathrm{NO_{2}}\), remained in the container from the original 0.0100 moles. Determine the value of the equilibrium constant, K for this equilibrium at \(0^{\circ}\mathrm{C}\).\(K = [\mathrm{N_{2}O_{4}}] [\mathrm{NO_{2}}]^{2}\)
```

### Physics — SHM equation — `PHYS-HL-2026-05-TZ3-P1A-Q17`

Before:

```text
The displacement x at time t of an object performing simple harmonic motion is x = 0.04 sin(5t + 0.1). What is the acceleration of the object?
A. −0.2 cos(5t + 0.1)
B. −0.2 sin(5t + 0.1)
C. −cos(5t + 0.1)
D. −sin(5t + 0.1)
```

After:

```text
The displacement x at time t of an object performing simple harmonic motion is \(x = 0.04 \sin (5t + 0.1)\). What is the acceleration of the object?
A. −0.2 \(\cos (5t + 0.1)\)
B. −0.2 \(\sin (5t + 0.1)\)
C. −\(\cos (5t + 0.1)\)
D. −\(\sin (5t + 0.1)\)
```

### Physics — circuit calc with Ω units (markscheme) — `PESTLE-PHYLEG-17M.3.SL.TZ2.2`

Before:

```text
V = E – Ir 
 large triangle to find gradient and correct read-offs from the line
 OR 
use of intercept E = 1.5 V and another correct data point 
 internal resistance = 0.60 Ω 
 For MP1 – do not award if only 
 R 
 = 
 V 
 I 
 is used. 
 For MP2 points at least 1A apart must be used. 
 For MP3 accept final answers in the range of 0.55 Ω to 0.65 Ω. 
 [3 marks]
```

After:

```text
\(V = E - Ir\) 
 large triangle to find gradient and correct read-offs from the line
 OR 
use of intercept \(E = 1.5 \mathrm{V}\) and another correct data point 
 internal resistance = \(0.60\,\Omega\) 
 For MP1 – do not award if only 
 R 
 = 
 V 
 I 
 is used. 
 For MP2 points at least 1A apart must be used. 
 For MP3 accept final answers in the range of \(0.55\,\Omega\) to \(0.65\,\Omega\). 
 [3 marks]
```

### Physics — radiation law L ∝ T⁴ (markscheme) — `PRED-RDA-PHYS-HL-SET2-1B-Q01`

Before:

```text
- luminosity depends on temperature (L ∝ T⁴) - variation in luminosity implies variation in surface temperature Must link variation to temperature
```

After:

```text
- luminosity depends on temperature (\(L \propto T^{4}\)) - variation in luminosity implies variation in surface temperature Must link variation to temperature
```

### Chemistry — combustion enthalpy, state symbols (g)/(l) — `CHEM-HL-2025-05-TZ3-P2-Q09`

Before:

```text
(i) Outline two advantages of using ethanol as a fuel instead of gasoline (petrol). (ii) Calculate the enthalpy change for the combustion of ethanol in kJ mol–1. Use section 12 of the data booklet. C2H5OH(l) + 3O2 (g) → 2CO2 (g) + 3H2O (g)
```

After:

```text
(i) Outline two advantages of using ethanol as a fuel instead of gasoline (petrol). (ii) Calculate the enthalpy change for the combustion of ethanol in \(\mathrm{kJ\,mol^{-1}}\). Use section 12 of the data booklet.\(\mathrm{C_{2}H_{5}OH}\mathrm{(l)} + 3\mathrm{O_{2}}\mathrm{(g)} \rightarrow 2\mathrm{CO_{2}}\mathrm{(g)} + 3\mathrm{H_{2}O}\mathrm{(g)}\)
```

### Physics — fraction λ/T and unit rate m s-1 (markscheme) — `PHYS-SL-2025-05-TZ3-P2-Q02`

Before:

```text
(i) Wavelength = 0.68 «m» ✔ Period = 0.002 «s» ✔ Accept 0.67 – 0.70 m for wavelength. (ii) v = «λ/T = 0.68 / 0.002 = » 340 «m s-1» ✔ Allow ECF from 2ai Allow v = 335 – 350 m s-1
```

After:

```text
(i) Wavelength = 0.68 «m» ✔ Period = 0.002 «s» ✔ Accept 0.67 – 0.70 m for wavelength. (ii) v = «\(\frac{\lambda}{T} = \frac{0.68}{0.002}\) = » 340 «\(\mathrm{m\,s^{-1}}\)» ✔ Allow ECF from 2ai Allow \(v = 335 - 350 \mathrm{m\,s^{-1}}\)
```

## Hard cases

- Layout-garbled spaced formulae/equations are NOT joined (conservative): `H 2 O`, `Fe 2 O 3`, `Δ H f`, and MS equations split one token per line (e.g. `L = σ A T 4` over newlines in PESTLE-PHYLEG-17M.3.SL.TZ2.11) are left as plain text apart from isolated symbols; no math span crosses a newline.
- Spaced powers inside an otherwise detected span are normalised (`mol -1` -> mol^{-1}, `mm 2` -> mm^{2} after a value); a standalone `mol -1` with no value is also wrapped, but spaced-digit joins are not invented for ordinary prose numbers.
- Private-use glyph U+F083 between chemistry formulae is treated as the equilibrium arrow (⇌) — seen in 2025 papers (e.g. CHEM-HL-2026-05-TZ3-P1A-Q30). Other PUA glyphs are left untouched.
- `∆HÖ` (degree sign garbled as Ö in some OCR text) and similar single-glyph corruptions are not repaired (Δ may wrap alone and Ö stays as text); only ΔH/ΔS/ΔG with a real ° get the ^\circ treatment. Hess/Born-Haber cycle records are mostly unchanged: their formulae/values were stripped to images or blanks in the master, or their MS equations are already $...$ LaTeX.
- Radical • formulae (Cl•, •CH3) inside a detected chem equation get ^{\bullet}; otherwise they fall back to per-formula wrapping.
- Blank coefficients (`__ C2H5OH + __ O2 → ...`) become \underline{\hspace{1cm}} inside a detected chem equation.
- Caret-less charge ambiguity: single-element ions follow the spec (Fe3+ -> ^{3+}); common flattened multi-element ions use a small dictionary (SO42-, CO32-, NO3- ...). Unlisted flattened forms keep their digits as subscripts with a magnitude-1 charge.
- Percentages are only wrapped when inside an already-mathy span (`50 %` in prose stays prose); inside math they become \%.
- Already-LaTeX spans ($...$, $$...$$, \mathrm{...}) are preserved byte-identical — many markscheme texts are already texified upstream.
- Bare LaTeX fragments whose $ delimiters were dropped upstream (\Delta G^{...}, \mathrm{CuSO}_{4}) are protected byte-identical rather than re-wrapped, so a fragment is never split across a new \( ... \) boundary.
- Diagram-caption token runs in stems (e.g. `45° v = 2.0 m s-1 D = 1.80 m P`) can be wrapped as one equation span because the tokens alternate legally; no tokens are invented or rejoined, but the caption is not split into separate equations.
