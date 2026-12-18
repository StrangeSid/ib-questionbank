#!/usr/bin/env python3
"""Shared paragraph-aware text cleaning / line joining.

Used by the PDF extraction lanes (`eco-bm-psych`, `economics`, `economics-old`,
`predicted-economics`), the structured-source mappers (`revisionhub`, `qb6`,
`pestle`) and the site exporter (`site/tools/convert_slice.py`).

Design contract (see the case-study formatting report / docs):
  * blank lines and PDF vertical gaps become paragraph breaks (``\\n\\n``);
    three or more consecutive newlines collapse to ``\\n\\n``;
  * soft-wrapped prose lines inside one block are joined with a single space;
  * markdown headings (``## ``/``### ``) and extract/resource markers
    (``Text A:``, ``Text A — ...``, ``Resource 1:``, ``Extract 1:``,
    ``Source 1:``, ``Figure 1:``, ``Table 1:``, ``[Case Study]``,
    ``Case study:``) stay on their own line with ``\\n\\n`` around them;
  * numbered stimulus paragraphs (``1. ...`` long items, raw ``1   ...``
    extract numbering) become their own paragraphs (``\\n\\n``); short numbered
    list items and bullet items stay on separate lines (``\\n`` adjacent);
  * markdown pipe tables and aligned PDF table rows stay on separate lines,
    PDF table rows are normalised to markdown pipe rows;
  * PDF private-use glyphs (U+F000..U+F8FF), control chars and dotted leaders
    are stripped; horizontal space runs collapse to single spaces.

Public API
----------
clean_structured(text, preserve_indent=False)
    Artifact-strip + per-line horizontal normalisation that keeps the existing
    line/paragraph structure. Used by the site exporter and mappers on text
    that is already structured.
clean_markscheme_lines(raw, preserve_indent=False)
    Reflows raw markscheme text into clean logical lines (merging soft PDF line
    wraps, preserving bullets, tables, display math, and award rubrics).
join_structured_lines(lines)
    Paragraph-aware join over raw layout lines (PDF / scraped lines).
reflow_text(text)
    Same join over a text blob split on newlines.
"""
import re

PUA_RE = re.compile(r"[\uf000-\uf8ff]")
UFFFD_RUN_RE = re.compile(r"[ \t]*\ufffd{2,}[ \t]*")
# control chars except \n (0x0a) and \t (0x09)
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
LEADER_RE = re.compile(r"(?:\.\s*){4,}")
HSPACE_RE = re.compile(r"[ \t]+")
NOTES_NOTAS_RE = re.compile(r"^\s*Notes\s*/\s*Notas\s*:?\s*$", re.I)
NESTED_DISPLAY_TEX_RE = re.compile(r"\$\$\\+\(([^$\n]+?)\\+\)\$\$")
NESTED_TEX_RE = re.compile(r"\$(\\\([^$\n]+?\\\))\$?")
MATHPIX_MARKED_RE = re.compile(
    r"(?:\\\(|\\)?\[(\d+)\]\s*!\[\](?:\\\)|\\)?\((https://cdn\.mathpix\.com/[^\n)]+(?:\([^\n)]*\)[^\n)]*)*)\)"
)
MATHPIX_IMG_RE = re.compile(
    r"(?:\\\(|\\)?\[[^\]]*\]\s*!\[\](?:\\\)|\\)?\((https://cdn\.mathpix\.com/[^\n)]+(?:\([^\n)]*\)[^\n)]*)*)\)"
    r"|!\[[^\]]*\]\((https://cdn\.mathpix\.com/[^\n)]+(?:\([^\n)]*\)[^\n)]*)*)\)"
)
MATH_HINT_RE = re.compile(r"\\[%A-Za-z]+|[\^_{}<>=×÷±]")
CURRENCY_FOLLOW_RE = re.compile(
    r"^(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:[\u2009\u202f\u00a0 ]\d{3})*(?:\.\d+)?(?:\s*(?:million|billion|trillion|thousand|mn|bn|m|b|k)\b)?(?![A-Za-z])|\(?\s*000s?\s*\)|\(\s*(?:m|bn|millions?)\s*\))",
    re.I,
)
CURRENCY_UNIT_RE = re.compile(r"^\s*(?:m|bn|mn|b|k|000s?|millions?|billions?)\b", re.I)
CURRENCY_PROSE_RE = re.compile(
    r"\b(?:million|billion|trillion|thousand|fee|fees|cost|costs|revenue|profit|profits|ticket|tickets|each|income|sales|budget|offered|estimates|running|setup|invest|salary|price|worth|total|pay|pays|earned|saving|save|per)\b",
    re.I,
)


def escape_currency_dollars(text):
    """Escape unescaped currency $ signs (e.g. $5 million, $50, US$20, $m $m) without
    disturbing $$...$$, \\(...\\), \\[...\\], or valid inline $...$ math spans."""
    if not text or "$" not in text:
        return text
    out = []
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("$$", i):
            j = text.find("$$", i + 2)
            if j != -1:
                out.append(text[i:j + 2])
                i = j + 2
                continue
        if text.startswith("\\(", i):
            j = text.find("\\)", i + 2)
            if j != -1:
                out.append(text[i:j + 2])
                i = j + 2
                continue
        if text.startswith("\\[", i):
            j = text.find("\\]", i + 2)
            if j != -1:
                out.append(text[i:j + 2])
                i = j + 2
                continue
        if text[i] == "\\" and i + 1 < n:
            out.append(text[i:i + 2])
            i += 2
            continue
        if text[i] == "$":
            if i > 0 and text[i - 1] == "(" and i + 1 < n and text[i + 1] == ")":
                out.append("\\$")
                i += 1
                continue
            after = text[i + 1:i + 45]
            line_end = text.find("\n", i + 1)
            limit = n if line_end == -1 else line_end
            close = -1
            k = i + 1
            while k < limit:
                if text[k] == "\\" and k + 1 < limit:
                    k += 2
                    continue
                if text[k] == "$":
                    close = k
                    break
                k += 1
            if close != -1:
                inner = text[i + 1:close]
                after_close = text[close + 1:close + 25]
                is_currency_span = (
                    (
                        not MATH_HINT_RE.search(inner)
                        and (
                            bool(re.match(r"^\s*\d", after_close))
                            or (bool(CURRENCY_FOLLOW_RE.match(after)) and bool(CURRENCY_PROSE_RE.search(inner)))
                            or (bool(CURRENCY_UNIT_RE.match(after)) and bool(CURRENCY_UNIT_RE.match(after_close)))
                            or (bool(CURRENCY_UNIT_RE.match(inner.strip())) and bool(CURRENCY_UNIT_RE.match(after_close)))
                        )
                    )
                    or (
                        not re.search(r"\\[A-Za-z]+|[\^_{}<>]", inner)
                        and bool(CURRENCY_FOLLOW_RE.match(after))
                        and bool(re.match(r"^\s*\d", after_close))
                    )
                )
                if not is_currency_span:
                    out.append(text[i:close + 1])
                    i = close + 1
                    continue
            prev2 = text[max(0, i - 2):i].upper()
            if CURRENCY_FOLLOW_RE.match(after) or CURRENCY_UNIT_RE.match(after) or prev2 in ("US", "NZ", "AU", "CA", "HK", "SG"):
                out.append("\\$")
                i += 1
                continue
        out.append(text[i])
        i += 1
    return "".join(out)


MARGIN_LINE_NUM_RE = re.compile(r"(?:^|(?<=\s))\[(\d{1,3})\](?=\s|$)")


def strip_margin_line_numbers(text):
    """Remove IB PDF margin line numbers ([5], [10], [15], ...) interleaved into
    case-study/extract prose, only when sequential multiples of 5 are present so
    mark allocations like '[10]' at the end of a prompt are untouched."""
    if not text or "[" not in text:
        return text
    nums = [
        int(m.group(1))
        for m in MARGIN_LINE_NUM_RE.finditer(text)
        if 5 <= int(m.group(1)) <= 150 and int(m.group(1)) % 5 == 0
    ]
    if len(nums) < 2:
        return text
    num_set = set(nums)
    if not any((n + 5) in num_set for n in num_set):
        return text

    def _repl(m):
        val = int(m.group(1))
        if 5 <= val <= 150 and val % 5 == 0:
            return ""
        return m.group(0)

    cleaned = MARGIN_LINE_NUM_RE.sub(_repl, text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n[ \t]+", "\n", cleaned)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    return cleaned.strip()


def split_swallowed_bullet_paragraphs(text):
    """If a case-study bullet line swallowed the following body paragraph because
    the PDF lacked a vertical gap, split the trailing paragraph out cleanly."""
    if not text or ("- " not in text and "• " not in text and "* " not in text):
        return text
    out_lines = []
    for line in text.split("\n"):
        if re.match(r"^[-*•]\s+", line) and len(line) > 180:
            m = re.search(r"^([-*•]\s+.{25,}?[.!?])\s+([A-Z\"“'(\[].{70,})$", line)
            if m:
                out_lines.append(m.group(1).strip())
                out_lines.append("")
                out_lines.append(m.group(2).strip())
                continue
        out_lines.append(line)
    res = "\n".join(out_lines)
    return re.sub(r"\n{3,}", "\n\n", res).strip()


MD_HEADING_RE = re.compile(r"^\s{0,3}#{1,4}\s+\S")
MARKER_RES = (
    re.compile(r"^\s*Text\s+[A-Z0-9]\s*(?:[—–\-:]|\s*$)", re.I),
    re.compile(r"^\s*Resource\s+(?:\d+|[A-Z])\s*(?:[—–\-:]|\s*$)", re.I),
    re.compile(r"^\s*Extract\s+\d+\s*(?:[—–\-:]|\s*$)", re.I),
    re.compile(r"^\s*Source\s+\d+\s*(?:[—–\-:]|\s*$)", re.I),
    re.compile(r"^\s*Figure\s+\d+\s*(?:[—–\-:]|\s*$)", re.I),
    re.compile(r"^\s*Table\s+\d+\s*(?:[—–\-:]|\s*$)", re.I),
    re.compile(r"^\s*\[(?:Case\s+Study|Shared\s+context|Shared\s+Context|Stimulus)\]\s*$", re.I),
    re.compile(r"^\s*Case\s+study\s*:", re.I),
)
BULLET_RE = re.compile(r"^\s*[-*•·▪◦●○–]\s+(\S.*)$")
NUM_PARA_RE = re.compile(r"^\s*(\d{1,2})\s{2,}(\S.*)$")
NUM_DOT_RE = re.compile(r"^\s*(\d{1,2})[.)]\s+(\S.*)$")
PIPE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
QUOTE_RE = re.compile(r"^\s*>\s?")
CELL_NUM_RE = re.compile(r"^[\d$+\-–—][\d\.,%$()+\-–—*]*$")
PAGE_NOISE_RES = (
    re.compile(r"^[–-]\s*\d{1,2}\s*[–-]\s+\d{4}\s*[–-]\s*\d{4}$"),
    re.compile(r"^\d{4}\s*[–-]\s*\d{4}[A-Z]?$"),
    re.compile(r"^www\.\S+$", re.I),
    re.compile(r"^\d+\s+pages\s+©"),
    re.compile(r"^©\s*International Baccalaureate"),
    re.compile(r"^Turn over$"),
    re.compile(r"^\(This question continues on the following page\)$"),
    re.compile(r"^\(Question \d+ continued\)$"),
    NOTES_NOTAS_RE,
)

MS_BULLET_RE = re.compile(r"^\s*[•·▪◦●○*-]\s+(\S.*)$")
MS_STRUCTURAL_START_RE = re.compile(
    r"^(?:"
    r"Award\s+\[|N\.?B\.?\b|Notes?:|Note\b|Accept\b|Do\s+not\b|Alternative\b|"
    r"Method\s+\d+|EITHER\b|OR\b|AND\b|Maximum\b|Max\b|Total\b|Level\s+\d+|Markband\b|"
    r"Marks?\s+Level|Part\s*\(|Section\s+[A-Z]\b|Statement\s+of\b|"
    r"\*\*|##|\$\$|\\\(|\\\[|[=⇒→∴]|"
    r"(?:\([a-z0-9ivx]+\)|\d+[.)])\s+|"
    r"(?:M|A|R|N|AG|FT|ECF)\d\b|"
    r"\|.*\|$"
    r")",
    re.I,
)
MS_FINANCIAL_ROW_RE = re.compile(
    r"^(?:\\?\$[mMbBkK]\b(?:\s+\\?\$[mMbBkK]\b)*|"
    r"[A-Za-z][A-Za-z0-9 /\-–—()&']{1,48}\s+(?:\(?[\d.,]+\)?|X)\s*$|"
    r"(?:Non-current|Current)\s+(?:assets|liabilities)|Equity|Assets|Liabilities|Financed\s+by|Represented\s+by)$",
    re.I,
)
MS_TRAILING_NOISE_RE = re.compile(r"^Section\s+[A-Z]\s*$", re.I)


def _sanitize(text):
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    s = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    s = PUA_RE.sub("", s)
    s = UFFFD_RUN_RE.sub(" ", s)
    s = CTRL_RE.sub("", s)
    s = NESTED_DISPLAY_TEX_RE.sub(r"$$\1$$", s)
    s = NESTED_TEX_RE.sub(r"\1", s)
    s = MATHPIX_MARKED_RE.sub(r"[\1]", s)
    s = MATHPIX_IMG_RE.sub("", s)
    return s


def _collapse_line(s):
    """Collapse horizontal whitespace and strip dotted leaders inside a line."""
    s = LEADER_RE.sub("… ", s)
    s = HSPACE_RE.sub(" ", s)
    return s.strip()


def clean_structured(text, preserve_indent=False):
    """Structure-preserving cleaner: collapse horizontal space runs per line,
    keep line breaks / paragraph breaks, collapse 3+ newlines to two.
    Artifacts removed: PDF PUA glyphs, control chars, dotted leaders.
    With preserve_indent=True leading indentation is kept (CS code blocks)."""
    s = _sanitize(text)
    if not s:
        return ""
    out = []
    for raw in s.split("\n"):
        if preserve_indent:
            stripped = raw.strip()
            if not stripped:
                out.append("")
                continue
            indent = len(raw) - len(raw.lstrip(" \t"))
            lead = raw[:indent].replace("\t", "    ")
            body = _collapse_line(stripped)
            out.append(lead + body)
        else:
            out.append(_collapse_line(raw))
    res = "\n".join(out)
    res = re.sub(r"\n{3,}", "\n\n", res)
    res = res.strip("\n")
    if not preserve_indent:
        res = strip_margin_line_numbers(res)
        res = split_swallowed_bullet_paragraphs(res)
        res = escape_currency_dollars(res)
    return res.rstrip()


def clean_markscheme_lines(raw, preserve_indent=False):
    """Reflow raw markscheme text into clean logical lines.

    - Preserves CS code indentation when preserve_indent=True.
    - Preserves display math blocks ($$...$$), Markdown pipe tables (|...|),
      financial statement rows, and explicit rubric/award/bullet starts.
    - Normalizes bullet prefixes (•, ·, ▪, ◦, ●, *, -) to `- `.
    - Rejoins soft PDF line wraps onto the preceding prose/bullet/rubric line.
    - Escapes currency $ signs (including `$m $m`).
    """
    if not raw:
        return []
    s = _sanitize(raw)
    if not s:
        return []
    if preserve_indent:
        cleaned = clean_structured(s, preserve_indent=True)
        return [ln for ln in cleaned.split("\n") if ln.strip()]

    raw_lines = [_collapse_line(ln) for ln in s.split("\n")]
    out = []
    in_math_block = False

    for line in raw_lines:
        if not line:
            continue
        if any(rx.match(line) for rx in PAGE_NOISE_RES):
            continue

        if line == "$$":
            in_math_block = not in_math_block
            out.append(line)
            continue
        if in_math_block:
            out.append(line)
            continue

        line = escape_currency_dollars(line)

        bm = MS_BULLET_RE.match(line)
        if bm:
            out.append("- " + bm.group(1).strip())
            continue

        if PIPE_ROW_RE.match(line):
            out.append(line)
            continue

        if out:
            prev = out[-1]
            prev_is_pipe = PIPE_ROW_RE.match(prev) is not None
            prev_is_fin = MS_FINANCIAL_ROW_RE.match(prev) is not None
            cur_is_fin = MS_FINANCIAL_ROW_RE.match(line) is not None
            cur_is_struct = MS_STRUCTURAL_START_RE.match(line) is not None

            if not prev_is_pipe and not prev_is_fin and not cur_is_fin and not cur_is_struct:
                starts_lower = bool(re.match(r"^[a-z]", line)) and not re.match(
                    r"^(?:or|and|e\.g\.|i\.e\.|etc\.|[a-z]\)|[ivx]+\))\b", line
                )
                prev_unfinished = (
                    len(prev) >= 35
                    and not prev.endswith((".", "!", "?", ":", ";", "]", "$$", "\\)", "\\]"))
                    and not prev.startswith("$$")
                )
                # Also join when previous line was a bullet or Award/Note line that wrapped mid-sentence
                if starts_lower or prev_unfinished:
                    out[-1] = prev + " " + line
                    continue

        out.append(line)

    while out and MS_TRAILING_NOISE_RE.match(out[-1]):
        out.pop()

    return out


def _is_marker(s):
    return any(rx.match(s) for rx in MARKER_RES)


def _tabular_cells(raw):
    """Return cell list if `raw` looks like an aligned multi-column PDF row."""
    s = raw.strip()
    if not s:
        return None
    if PIPE_ROW_RE.match(s):
        return None
    # a line ending in a marks bracket is a question/part line, never a table row
    if re.search(r"\[\d{1,2}(?:\s*marks?)?\]\s*$", s):
        return None
    parts = re.split(r"[ \t]{2,}", s)
    if len(parts) < 2:
        return None
    parts = [p.strip() for p in parts]
    if any(not p for p in parts):
        return None
    if len(parts) >= 3:
        return parts
    # two cells: accept when the right cell is numeric/short (key value row or
    # table header year pair) and the line does not read like a wrapped prose
    # sentence ending with terminal punctuation.
    right = parts[1]
    if s.endswith((".", "?", "!")):
        return None
    if CELL_NUM_RE.match(right) or len(right) <= 24:
        return parts
    return None


def _classify(raw):
    """Return (kind, payload) for one raw line."""
    if "\t" in raw:
        tab = raw.replace("\t", "    ")
    else:
        tab = raw
    s = tab.strip()
    if not s:
        return ("blank", "")
    if any(rx.match(_collapse_line(s)) for rx in PAGE_NOISE_RES):
        return ("blank", "")
    if MD_HEADING_RE.match(tab):
        return ("head", s)
    if _is_marker(s):
        return ("marker", _collapse_line(s))
    if PIPE_ROW_RE.match(s):
        return ("pipe", _collapse_line(s))
    if QUOTE_RE.match(s):
        return ("quote", _collapse_line(s))
    m = BULLET_RE.match(tab)
    if m:
        content = _collapse_line(m.group(1))
        return ("bullet", "- " + content)
    m = NUM_PARA_RE.match(tab)
    if m:
        # raw layout numbered paragraph ("     1   Economic reforms ...")
        return ("numpara", _collapse_line(m.group(0)))
    m = NUM_DOT_RE.match(tab)
    if m:
        return ("numdot", (m.group(1), _collapse_line(m.group(2))))
    cells = _tabular_cells(raw)
    if cells:
        return ("row", cells)
    return ("cont", _collapse_line(s))


def _prepare(lines):
    """Classify lines and resolve contextual ambiguities:
    * numbered `N.` runs: long items are stimulus paragraphs (numpara),
      short items are list entries (li_ordered);
    * blank lines between two consecutive table/pipe rows are dropped so the
      table stays one block.
    """
    kinds = []
    for raw in lines:
        raw = raw if isinstance(raw, str) else str(raw)
        kinds.append(_classify(raw))
    n = len(kinds)
    # numbered-dot runs
    i = 0
    while i < n:
        if kinds[i][0] == "numdot":
            j = i
            while j < n and kinds[j][0] == "numdot":
                j += 1
            run = kinds[i:j]
            avg = sum(len(x[1][1]) for x in run) / max(1, len(run))
            mode = "numpara" if avg >= 60 else "li_ordered"
            for k in range(i, j):
                num, txt = kinds[k][1]
                if mode == "numpara":
                    kinds[k] = ("numpara", f"{num}. {txt}")
                else:
                    kinds[k] = ("li", f"{num}. {txt}")
            i = j
        else:
            i += 1
    # merge short wrapped label fragments that sit directly between/after PDF
    # table rows into the previous row's first cell (e.g. "GDP growth" /
    # "rate (%)", "Exports of" / "goods and" / "services" / "(US$ billions)").
    last_row = None
    for i in range(n):
        if kinds[i][0] == "row":
            last_row = i
            continue
        if kinds[i][0] == "cont" and last_row is not None:
            text = kinds[i][1]
            if text and len(text) <= 40 and not text.endswith((".", "?", "!")):
                rk, cells = kinds[last_row]
                cells = list(cells)
                cells[0] = (cells[0] + " " + text).strip()
                kinds[last_row] = (rk, cells)
                kinds[i] = ("ignore", "")
                continue
        last_row = None

    # drop blank lines inside table blocks (look at nearest non-blank before/after)
    def is_tbl(k):
        return k in ("row", "pipe")
    i = 0
    while i < n:
        if kinds[i][0] == "blank":
            j = i
            while j < n and kinds[j][0] == "blank":
                j += 1
            prev = kinds[i - 1] if i > 0 else ("blank", "")
            nxt = kinds[j] if j < n else ("blank", "")
            if is_tbl(prev[0]) and is_tbl(nxt[0]):
                for k in range(i, j):
                    kinds[k] = ("ignore", "")
            i = j
        else:
            i += 1
    return kinds


def join_structured_lines(lines):
    """Paragraph-aware join. Returns text with \\n\\n between blocks and
    \\n between adjacent list items / table rows."""
    if isinstance(lines, str):
        lines = lines.split("\n")
    lines = [_sanitize(x if isinstance(x, str) else str(x)) for x in lines]
    kinds = _prepare(lines)
    items = []          # [kind, text]  kind in para|marker|li|row|pipe|quote
    open_idx = None

    def push(kind, text, continuable=False):
        nonlocal open_idx
        items.append([kind, text])
        open_idx = len(items) - 1 if continuable else None

    for kind, payload in kinds:
        if kind in ("blank", "ignore", ""):
            open_idx = None
            continue
        if kind == "head":
            push("para", payload)
        elif kind == "marker":
            push("marker", payload, continuable=True)
        elif kind == "quote":
            items.append(["quote", payload])
            open_idx = len(items) - 1
        elif kind in ("row", "pipe"):
            if kind == "row":
                cells = payload
                txt = "| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |"
            else:
                txt = payload
            # adjacent row/pipe items are rendered with a single \n
            items.append([kind, txt])
            open_idx = None
        elif kind in ("bullet", "li"):
            items.append(["li", payload])
            open_idx = len(items) - 1
        elif kind == "numpara":
            push("para", payload, continuable=True)
        else:  # cont
            if open_idx is not None and items[open_idx][0] in ("para", "li", "quote", "marker"):
                prev = items[open_idx]
                if prev[0] == "marker":
                    if prev[1].endswith((".", "?", "!", ":")) or payload[:1].isupper():
                        push("para", payload, continuable=True)
                    else:
                        prev[1] = prev[1] + " " + payload
                elif prev[0] == "li" and prev[1].endswith((".", "!", "?")) and payload[:1].isupper():
                    # Do not let a completed bullet swallow the following body paragraph
                    push("para", payload, continuable=True)
                else:
                    prev[1] = prev[1] + " " + payload
            else:
                push("para", payload, continuable=True)

    out = []
    for idx, (kind, text) in enumerate(items):
        if idx:
            prev_kind = items[idx - 1][0]
            if kind in ("li",) and prev_kind == "li":
                out.append("\n")
            elif kind in ("row", "pipe") and prev_kind in ("row", "pipe"):
                out.append("\n")
            elif kind == "quote" and prev_kind == "quote":
                out.append("\n")
            else:
                out.append("\n\n")
        out.append(text)
    res = "".join(out)
    res = re.sub(r"\n{3,}", "\n\n", res).strip("\n")
    return res


def reflow_text(text):
    """Join a text blob as structured lines (blank lines = paragraph breaks)."""
    s = _sanitize(text)
    if not s:
        return ""
    return join_structured_lines(s.split("\n"))
