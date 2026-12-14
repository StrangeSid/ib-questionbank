# CS code formatting — inspection summary (2026-12-14)

## Evidence
- Site chunks before this fix: 0/181 CS records preserved any newline in
  stem/parts. Master (`data/master/questions.jsonl`) DOES preserve line
  breaks and indentation (e.g. PESTLE-CS-18M.2.SL.TZ0.11 stem_text has
  `public class Visits\n{\n private String hotelCode; ...`).
- Root cause was therefore the **chunk converter**, not the master data:
  `convert_slice.clean()` collapsed all whitespace (`re.sub(r"\s+", " ")`)
  when building site chunks.

## Decision
- No master reflow applied. `reflow_cs_code.py` (dry-run only, kept for
  reference) would have touched 13 records/16 fields; unnecessary once the
  converter preserves lines. Full master backup taken before evaluation:
  `master-questions.jsonl.bak` (gitignored, local only).
- Fix landed in `site/tools/convert_slice.py`: `clean_preserve()` (per-line
  horizontal collapse, keeps newlines + leading indentation) used for CS
  stem/parts only; all other subjects keep the previous `clean()`.
- Renderer (`site/index.html`): CS records get code-line grouping into
  `<pre class="codebox">` (never texified), inline `<code class="icode">`
  spans in prose lines, and code-mode answer boxes (monospace, Tab inserts
  4 spaces, Shift+Tab dedents) for code-answer parts. Previews use inline
  spans only (no pre blocks). Non-CS rendering unchanged.

## Regeneration
- `convert_master.py` rerun: 29,747 questions (master had been pruned by
  the FA2027 CS lane; counts validate against master per subject).
- `build_search_index.py` rerun (14.1 MiB total). `validate_site.py` exit 0.
