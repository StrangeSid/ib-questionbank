#!/usr/bin/env python3
"""Texify Economics / BM / Psychology / Languages question text with LaTeX.

Pre-processing lane (Eco priority). Reads data/master/questions.jsonl
(read-only), emits changed-only per-group JSONL records
{id, stem, parts, markscheme} to data/texify/{economics,bm,psychology,
languages}.jsonl. Master/site/deploy are never modified.

texify(text, group='generic') is reusable:
  - wraps mathy spans in \\(...\\), fractions -> \\frac, unicode
    sub/superscripts -> TeX, symbols -> commands (\\Delta, \\times, \\div ...)
  - currency amounts (NZ$24, $285 000, GHc66.40, KZT 17 129.45 ...) stay TEXT
  - existing math ($...$ with TeX, $$...$$, \\(...\\)) is protected, never
    re-wrapped; URLs / markdown links / HTML / code / Devanagari runs are
    protected byte-for-byte
  - stacked 2-D fraction layouts in Economics MS (PV formula workings
    flattened to lines) are reconstructed for the two high-precision
    shapes: the double-%Delta PED/YED/XED layout and the simple
    NUM / "Label =" / NUM layout. Other stacked layouts are left alone
    (reported as hard cases).
  - group='languages': prose stays prose; only isolated mathy spans
    (scientific notation, unicode-superscript units, calc-adjacent %)
    are wrapped.
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

STATS = {"stacked_double": 0, "stacked_simple": 0, "calc_lines": 0}

GROUPS = {
    "economics": ["Economics"],
    "bm": ["Business Management"],
    "psychology": ["Psychology"],
    # Actual subject values in data/master/questions.jsonl (checked
    # 2026-12-13): there are NO Spanish/German/Hindi subjects in master;
    # languages present are French B, French ab initio and English A *.
    "languages": [
        "French B",
        "French ab initio",
        "English A Lang & Lit",
        "English A: Language & Literature",
        "English A: Literature",
    ],
}

FORMULA_NAMES = ["PED", "YED", "XED", "NPV", "ARR", "Gini", "CS", "SD", "MRP"]
FORMULA_RE = r"(?:PED|YED|XED|NPV|ARR|Gini|CS|SD|MRP)"
NUM = r"[-−–]?\d{1,3}(?:[ , ]\d{3})+(?:\.\d+)?|[-−–]?\d+(?:\.\d+)?"
SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹"
SUBDIG = "₀₁₂₃₄₅₆₇₈₉"
SUPMAP = dict(zip(SUP, "0123456789"))
SUBMAP = dict(zip(SUBDIG, "0123456789"))
MATH_LETTER = "A-Za-z\U0001d400-\U0001d7ff"
PH_RE = re.compile(r"@@P(\d+)@@")

# ---------------------------------------------------------------- folding

def _fold(text):
    """Fold Mathematical Alphanumeric codepoints to ASCII (length keeping)."""
    out = []
    for ch in text:
        if 0x1D400 <= ord(ch) <= 0x1D7FF:
            folded = unicodedata.normalize("NFKC", ch)
            out.append(folded if len(folded) == 1 and ord(folded) < 128 else ch)
        else:
            out.append(ch)
    return "".join(out)


def _clean_num(num):
    return re.sub(r"[ , ]", "", num.strip()).replace("−", "-").replace("–", "-")


def _is_year_pair(a, b):
    return (
        re.fullmatch(r"\d{4}", a or "") and re.fullmatch(r"\d{4}", b or "")
        and 1000 <= int(a) <= 2999 and 1000 <= int(b) <= 2999
    )

# ---------------------------------------------------------------- protection

def _is_math_dollar(content):
    if "\\$" in content or "\n" in content or len(content) > 240:
        return False
    if re.search(r"\\[a-zA-Z]", content):
        return True
    if "^" in content or "_" in content:
        return True
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,2}", content))


def _dollar_math_spans(text):
    spans = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n and text[i + 1] == "$":
            i += 2
            continue
        if ch != "$":
            i += 1
            continue
        j = i + 1
        while j < n:
            if text[j] == "\n":
                break
            if text[j] == "\\" and j + 1 < n and text[j + 1] == "$":
                j += 2
                continue
            if text[j] == "$":
                break
            j += 1
        if j < n and text[j] == "$" and _is_math_dollar(text[i + 1:j]):
            spans.append((i, j + 1, "math"))
            i = j + 1
        else:
            i += 1
    return spans


MONEY_RE = re.compile(
    r"(?:\\\$|NZ\$|HK\$|US\$|A\$|C\$|R\$|S\$|\$|£|€|¥|¢|₱|₫|GH¢)\s*-?\d[\d,.\d]*(?:[   ]\d{3})*(?:\.\d+)?"
    r"|\b(?:KZT|MNT|NZD|USD|HKD|AUD|CAD|GBP|EUR|JPY|CNY|INR|SGD|LKR|PKR|BDT)\s+\d[\d,]*(?:[   ]\d{3})*(?:\.\d+)?"
)

def _protect(text):
    candidates = []
    for m in re.finditer(r"\$\$.*?\$\$", text, re.S):
        candidates.append((m.start(), m.end(), "math"))
    for m in re.finditer(r"\\\[.*?\\\]", text, re.S):
        candidates.append((m.start(), m.end(), "math"))
    for m in re.finditer(r"\\\(.*?\\\)", text, re.S):
        candidates.append((m.start(), m.end(), "math"))
    candidates.extend(_dollar_math_spans(text))
    for m in re.finditer(r"https?://[^\s)]+", text):
        end = m.end()
        while end > m.start() and text[end - 1] in ".,;":
            end -= 1
        candidates.append((m.start(), end, "other"))
    for m in re.finditer(r"www\.[^\s)]+", text):
        candidates.append((m.start(), m.end(), "other"))
    for m in re.finditer(r"!?\[[^\]]*\]\([^)]*\)", text):
        candidates.append((m.start(), m.end(), "other"))
    for m in re.finditer(r"</?[A-Za-z][^>\n]*>", text):
        candidates.append((m.start(), m.end(), "other"))
    for m in re.finditer(r"`[^`\n]+`", text):
        candidates.append((m.start(), m.end(), "other"))
    for m in MONEY_RE.finditer(text):
        candidates.append((m.start(), m.end(), "money"))
    for m in re.finditer(r"[^\s]*[\u0900-\u097f][^\s]*", text):
        candidates.append((m.start(), m.end(), "other"))

    accepted = []
    for start, end, kind in sorted(candidates, key=lambda c: (c[0], -(c[1] - c[0]))):
        if any(start < e and s < end for s, e, _ in accepted):
            continue
        accepted.append((start, end, kind))
    accepted.sort()
    store = []  # (kind, original)
    out = text
    for start, end, kind in reversed(accepted):
        idx = len(store)
        store.append((kind, text[start:end]))
        out = out[:start] + "@@P%d@@" % idx + out[end:]
    # placeholders were inserted right-to-left; ids in text refer to store idx
    return out, store


def _restore(text, store):
    def repl(m):
        return store[int(m.group(1))][1]
    return PH_RE.sub(repl, text)


def _ph_kind(tok, store):
    m = PH_RE.search(tok)
    if not m:
        return None
    return store[int(m.group(1))][0]

# ---------------------------------------------------------------- span -> TeX

SYMBOL_MAP = [
    ("×", r" \times "), ("÷", r" \div "), ("−", "-"), ("–", "-"),
    ("≤", r"\leq"), ("≥", r"\geq"), ("≠", r"\neq"), ("≈", r"\approx"),
    ("∞", r"\infty"), ("√", r"\sqrt"), ("±", r"\pm"), ("·", r"\cdot"),
    ("π", r"\pi"), ("μ", r"\mu"), ("α", r"\alpha"), ("β", r"\beta"),
    ("γ", r"\gamma"), ("δ", r"\delta"), ("θ", r"\theta"), ("λ", r"\lambda"),
    ("ρ", r"\rho"), ("σ", r"\sigma"), ("τ", r"\tau"), ("φ", r"\phi"),
    ("ω", r"\omega"), ("∆", r"\Delta"), ("Δ", r"\Delta"),
]


def _to_tex(span):
    s = _fold(span).replace("−", "-").replace("–", "-")
    # repeating decimal: digit + combining overline
    s = re.sub(r"(\d)̅", r"\\overline{\1}", s)
    s = re.sub(r"([⁰¹²³⁴⁵⁶⁷⁸⁹]+)",
               lambda m: "^{" + "".join(SUPMAP[c] for c in m.group(1)) + "}", s)
    s = re.sub(r"([₀₁₂₃₄₅₆₇₈₉]+)",
               lambda m: "_{" + "".join(SUBMAP[c] for c in m.group(1)) + "}", s)
    # thousand separators: "40 000" -> 40000, "17 129.45" -> 17129.45
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"(\d)[  ](\d{3})(?!\d)", r"\1\2", s)
    # fractions (simple numeric), iterate for chains
    for _ in range(3):
        s2 = re.sub(r"(-?\d+(?:\.\d+)?)\s*/\s*(-?\d+(?:\.\d+)?)",
                    r"\\frac{\1}{\2}", s)
        if s2 == s:
            break
        s = s2
    # percent (escape; %Delta tokens handled next on the escaped form)
    s = re.sub(r"[  ]+%", "%", s)
    s = s.replace("%", r"\%")
    s = re.sub(r"\\%\s*[∆Δ]\s*([A-Z])([a-z])?(?:\(([A-Za-z])\))?",
               lambda m: r"\%\Delta " + m.group(1)
               + (r"_{" + m.group(2) + "}" if m.group(2) else "")
               + (("(" + m.group(3) + ")") if m.group(3) else ""), s)
    for old, new in SYMBOL_MAP:
        s = s.replace(old, new)
    # standalone x multiplication between numbers/parens
    s = re.sub(r"(?<=[\d\)])\s*x\s*(?=[\d\(])", r" \\times ", s)
    s = re.sub(r"\bQd\b", "Q_d", s)
    s = re.sub(r"\bQs\b", "Q_s", s)
    s = re.sub(r"\b(PED|YED|XED|NPV|ARR|Gini|CS|SD|MRP)\b", r"\\mathrm{\1}", s)
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()

# ---------------------------------------------------------------- stacked layouts

STACKED_DOUBLE_RE = re.compile(
    r"(?m)^[ \t]*\(?\s*(-?\d[\d  ,]*?)\s*[−-]\s*(-?\d[\d  ,]*?)\)?[ \t]*\n"
    r"[ \t]*%\s*[∆Δ]\s*[^\s\n]+\s+(-?\d[\d  ,]*?)\s+(-?\d[\d  .]*?)[ \t]*\n"
    r"[ \t]*([A-Z]{2,})\s*=\s*=\s*\(?\s*(-?\d[\d  ,]*?)\s*[−-]\s*(-?\d[\d  ,]*?)\)?\s*=\s*\n"
    r"[ \t]*%\s*[∆Δ]\s*[^\s\n]+\s+(-?\d[\d  .]*?)[ \t]*\n"
    r"[ \t]*(-?\d[\d  ,]*)[ \t]*$"
)


def _stacked_double(text):
    folded = _fold(text)  # length-preserving: indices align with original
    out = []
    last = 0
    for m in STACKED_DOUBLE_RE.finditer(folded):
        a, b, b2, p1, name, c, d, p2, d2 = m.groups()
        if _clean_num(b) != _clean_num(b2) or _clean_num(d) != _clean_num(d2):
            continue  # columns do not line up: leave untouched
        STATS["stacked_double"] += 1
        A, B, C, D = _clean_num(a), _clean_num(b), _clean_num(c), _clean_num(d)
        out.append(text[last:m.start()])
        out.append(r"\(\mathrm{%s} = \frac{\frac{%s-%s}{%s}}{\frac{%s-%s}{%s}}"
                   r" = \frac{%s}{%s}\)"
                   % (name, A, B, B, C, D, D, _clean_num(p1), _clean_num(p2)))
        last = m.end()
    out.append(text[last:])
    return "".join(out)


def _is_pure_num(s):
    return bool(re.fullmatch(r"\(?-?\d(?:[\d  ,.]*\d)?\)?", s))


def _stacked_simple(text):
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        done = False
        if i + 2 < len(lines):
            a, b, c = lines[i].strip(), lines[i + 1].strip(), lines[i + 2].strip()
            mb = re.fullmatch(r"([A-Za-z][A-Za-z0-9 /&\-\u2013]{0,48}?)\s*=", b)
            if ("|" not in a + b + c and mb and _is_pure_num(a)
                    and _is_pure_num(c) and a and c):
                label = mb.group(1).strip()
                if len(label.split()) <= 5:
                    A = _clean_num(a.strip("()"))
                    C = _clean_num(c.strip("()"))
                    if re.fullmatch(r"[A-Za-z]{2,6}", label):
                        out.append(r"\(\mathrm{%s} = \frac{%s}{%s}\)" % (label, A, C))
                    else:
                        out.append(r"%s = \(\frac{%s}{%s}\)" % (label, A, C))
                    STATS["stacked_simple"] += 1
                    i += 3
                    done = True
        if not done:
            out.append(lines[i])
            i += 1
    return "\n".join(out)

# ---------------------------------------------------------------- inline patterns

_PCTDELTA = r"%\s*[∆Δ]\s*[" + MATH_LETTER + r"]{1,2}\s*(?:\([A-Za-z]\))?"


def _scientific(chunk):
    def repl(m):
        sup = "".join(SUPMAP[c] for c in m.group(2))
        return r"\(" + m.group(1) + r" \times 10^{" + sup + r"}\)"
    chunk = re.sub(r"(\d+(?:\.\d+)?)\s*[x×]\s*10([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", repl, chunk)
    chunk = re.sub(r"(?<![\dA-Za-z])10([⁰¹²³⁴⁵⁶⁷⁸⁹]+)",
                   lambda m: r"\(10^{" + "".join(SUPMAP[c] for c in m.group(1)) + r"}\)",
                   chunk)
    return chunk


def _superscript_units(chunk):
    def repl(m):
        sup = "".join(SUPMAP[c] for c in m.group(3))
        return (r"\(" + m.group(1) + r"\,\mathrm{" + m.group(2)
                + r"}^{" + sup + r"}\)")
    chunk = re.sub(r"(?<![A-Za-z])(\d+(?:\.\d+)?)[  ]([A-Za-z]{1,3})([⁰¹²³⁴⁵⁶⁷⁸⁹]+)(?![A-Za-z])",
                   repl, chunk)
    return chunk


def _stats(chunk):
    chunk = re.sub(r"(?<![A-Za-z0-9])t\s*\(\s*(\d+)\s*\)\s*=\s*(-?\d+(?:\.\d+)?)",
                   r"\(t(\1) = \2\)", chunk)
    chunk = re.sub(r"(?<![A-Za-z0-9])r\s*\(\s*(\d+)\s*\)\s*=\s*(-?\.?\d+(?:\.\d+)?)",
                   r"\(r(\1) = \2\)", chunk)
    chunk = re.sub(r"(?<![A-Za-z0-9])t\s*=\s*(-?\d+(?:\.\d+)?)",
                   r"\(t = \1\)", chunk)
    chunk = re.sub(r"(?<![A-Za-z0-9])r\s*=\s*(-?\.?\d+(?:\.\d+)?)",
                   r"\(r = \1\)", chunk)
    chunk = re.sub(r"(?<![A-Za-z0-9])p\s*([<>=])\s*(\d*\.?\d+)",
                   r"\(p \1 \2\)", chunk)
    chunk = re.sub(r"(?<![A-Za-z0-9])N\s*=\s*(\d[\d,]*)\b",
                   r"\(N = \1\)", chunk)
    chunk = re.sub(r"(?<![A-Za-z0-9])SD\s*=\s*(-?[\d.]+)",
                   r"\(\\mathrm{SD} = \1\)", chunk)
    chunk = re.sub(r"(?<![A-Za-z0-9])M\s*=\s*(-?[\d.]+)",
                   r"\(M = \1\)", chunk)
    return chunk


def _psych_percent(chunk, ctx_low):
    keys = ("results showed", "scored", "participants", "significant",
            "were able to recall", "response rate")

    def repl(m):
        start = max(chunk.rfind(". ", 0, m.start()), chunk.rfind("\n", 0, m.start())) + 1
        nxt = chunk.find(". ", m.end())
        end = nxt if nxt != -1 else len(chunk)
        sentence = chunk[start:end].lower()
        if any(k in sentence for k in keys):
            return r"\(" + m.group(1) + r"\%\)"
        return m.group(0)
    return re.sub(r"(\d+(?:\.\d+)?)\s*%", repl, chunk)


_RUN_TOKEN_RES = [
    re.compile(r"%\s*[∆Δ]\s*[" + MATH_LETTER + r"]{1,2}\s*(?:\([A-Za-z]\))?"),
    re.compile(r"\([^\n()]*\)"),
    re.compile(NUM),
    re.compile(r"[×÷/+\-=<>≤≥]"),
    re.compile(r"%"),
    re.compile(r"\)"),
    re.compile(r"\b[A-Za-z]\b"),
]


def _scan_run(chunk, pos):
    """Consume a mathy run starting at pos; return (end, numeric_count)."""
    end = pos
    numeric = 0
    while True:
        p = pos
        while p < len(chunk) and chunk[p] in " \t":
            p += 1
        matched = False
        for idx, rx in enumerate(_RUN_TOKEN_RES):
            m = rx.match(chunk, p)
            if m:
                if idx == 2:
                    numeric += 1
                end = m.end()
                pos = m.end()
                matched = True
                break
        if not matched:
            break
    return end, numeric


def _formula_equations(chunk):
    out = []
    pos = 0
    pat = re.compile(r"(?<![A-Za-z0-9])(" + FORMULA_RE + r")\s*=\s*")
    while True:
        m = pat.search(chunk, pos)
        if not m:
            out.append(chunk[pos:])
            break
        end, numeric = _scan_run(chunk, m.end())
        # do not swallow an unmatched prose closing paren, e.g. "(YED = +3.0)"
        while end > m.end() and chunk[end - 1] == ")" and \
                chunk[m.start():end].count(")") > chunk[m.start():end].count("("):
            end -= 1
        if numeric >= 1 and end > m.end():
            out.append(chunk[pos:m.start()])
            out.append(r"\(" + _to_tex(chunk[m.start():end]) + r"\)")
            pos = end
        else:
            out.append(chunk[pos:m.end()])
            pos = m.end()
    return "".join(out)


def _pctdelta(chunk, ctx_low):
    ctx_ok = ("=" in ctx_low or "formula" in ctx_low or "working" in ctx_low
              or re.search(r"\b(PED|YED|XED)\b", ctx_low))
    if not ctx_ok:
        return chunk
    frac_pat = re.compile("(" + _PCTDELTA + r")\s*/\s*(" + _PCTDELTA + ")")

    def frac_repl(m):
        return r"\(" + _to_tex_combo(m.group(1)) + r"\)" if False else \
            r"\(\frac{" + _pctdelta_tex(m.group(1)) + "}{" + _pctdelta_tex(m.group(2)) + r"}\)"
    chunk = frac_pat.sub(frac_repl, chunk)

    def single_repl(m):
        tok = m.group(0)
        folded = re.sub(r"\s+", "", _fold(tok))
        if re.fullmatch(r"%[∆Δ][A-Z][a-z]?(\([A-Za-z]\))?", folded):
            return r"\(" + _pctdelta_tex(tok) + r"\)"
        return tok
    chunk = re.sub(_PCTDELTA + r"(?![A-Za-z\U0001d400-\U0001d7ff])", single_repl, chunk)
    return chunk


def _pctdelta_tex(tok):
    return _to_tex(tok)


def _to_tex_combo(tok):
    return _to_tex(tok)


def _fractions(chunk, ctx):
    # parenthesised: (a/b)
    def paren_repl(m):
        a, b = _clean_num(m.group(1)), _clean_num(m.group(2))
        if _is_year_pair(a, b):
            return m.group(0)
        return r"\(\left(\frac{" + a + "}{" + b + r"}\right)\)"
    chunk = re.sub(r"\(\s*(" + NUM + r")\s*/\s*(" + NUM + r")\s*\)", paren_repl, chunk)

    ctx_ok = ("=" in ctx or "×" in ctx or "÷" in ctx or "%" in ctx)
    if ctx_ok:
        def spaced_repl(m):
            a, b = _clean_num(m.group(1)), _clean_num(m.group(2))
            if _is_year_pair(a, b):
                return m.group(0)
            return r"\(\frac{" + a + "}{" + b + r"}\)"
        chunk = re.sub(r"(?<![\dA-Za-z/.\-])(" + NUM + r")\s+/\s+(" + NUM + r")(?![\d/])",
                       spaced_repl, chunk)
    if "=" in ctx or "×" in ctx or "÷" in ctx:
        small = r"\d{1,3}(?:\.\d+)?"
        chunk = re.sub(r"(?<![\dA-Za-z/.\-])(" + small + r")\s*/\s*(" + small + r")(?![\d/])",
                       lambda m: r"\(\frac{" + _clean_num(m.group(1)) + "}{"
                       + _clean_num(m.group(2)) + r"}\)", chunk)
    # repeating decimal glyph (digit + combining overline)
    chunk = re.sub(r"(\d+\.\d*?)(\d)̅(\d*)",
                   r"\(\1\\overline{\2}\3\)", chunk)
    return chunk


def _inline_chunk(chunk, group, ctx):
    ctx_low = ctx.lower()
    chunk = _scientific(chunk)
    chunk = _superscript_units(chunk)
    if group in ("psychology", "generic"):
        chunk = _stats(chunk)
    if group == "psychology":
        chunk = _psych_percent(chunk, ctx_low)
    if group in ("economics", "bm", "generic"):
        chunk = _formula_equations(chunk)
        chunk = _pctdelta(chunk, ctx_low)
        chunk = _fractions(chunk, ctx)
    elif group == "languages":
        if "=" in ctx or "÷" in ctx or "×" in ctx:
            chunk = re.sub(r"\(\s*(" + NUM + r")\s*/\s*(" + NUM + r")\s*\)",
                           lambda m: r"\(\left(\frac{" + _clean_num(m.group(1))
                           + "}{" + _clean_num(m.group(2)) + r"}\right)\)"
                           if not _is_year_pair(_clean_num(m.group(1)), _clean_num(m.group(2)))
                           else m.group(0), chunk)
            chunk = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\(\1\\%\)", chunk)
    return chunk


def _inline(line, group, store):
    ctx = PH_RE.sub(" ", line)
    parts = re.split(r"@@P\d+@@", line)
    # rejoin placeholders between chunks
    phs = PH_RE.findall(line)
    out = []
    for i, part in enumerate(parts):
        out.append(_inline_chunk(part, group, ctx))
        if i < len(phs):
            out.append("@@P%s@@" % phs[i])
    return "".join(out)

# ---------------------------------------------------------------- calc lines

CURRENCY_CODES = {"KZT", "MNT", "NZD", "USD", "HKD", "AUD", "CAD", "GBP",
                  "EUR", "JPY", "CNY", "INR", "SGD", "LKR", "PKR", "BDT"}


def _classify(tok, store):
    if "@@P" in tok:
        kind = _ph_kind(tok, store)
        if kind == "money":
            return "money"
        if kind == "math":
            return "mathph"
        return "plain"
    t = tok.strip(".,;:!?")
    if re.search(r"\d", t):
        if t in CURRENCY_CODES or "¢" in t or "$" in t or "£" in t or "€" in t:
            return "money"
        return "math"
    if t in CURRENCY_CODES:
        return "money"
    if re.fullmatch(r"[×÷+\-=<>≤≥/]+", t) or t in ("–", "—", "−"):
        return "op"
    if re.fullmatch(FORMULA_RE + r"=?", t):
        return "formula"
    if re.fullmatch(r"%[∆Δ].*", t):
        return "math"
    if re.fullmatch(r"[A-Za-z]", t):
        return "var"
    return "plain"


def _startable(tok, kind):
    t = tok.strip(".,;:!?")
    if kind == "formula":
        return True
    if kind == "op" and t == "=":
        return True
    if kind == "math" and t and (t[0].isdigit() or t[0] == "("
                                 or t[0] in "%∆Δ"
                                 or (t[0] in "-−" and len(t) > 1 and t[1].isdigit())
                                 or t[0].isdigit()):
        return True
    return False


def _calc_line(line, group, store):
    if "|" in line or line.lstrip().startswith("#") or len(line) > 320:
        return None
    toks = [(m.group(), m.start(), m.end()) for m in re.finditer(r"\S+", line)]
    if len(toks) < 2 or len(toks) > 40:
        return None
    kinds = [_classify(t, store) for t, _, _ in toks]
    if "mathph" in kinds:
        return None
    start = next((i for i, (t, _, _) in enumerate(toks)
                  if kinds[i] in ("math", "formula", "op") and _startable(t, kinds[i])), None)
    if start is None:
        return None
    # label year ("Real GDP in 2015 = ..."): start the span at '=' instead
    while (start + 1 < len(toks) and kinds[start] == "math"
           and re.fullmatch(r"(?:19|20)\d\d", toks[start][0].strip(".,;:!?"))
           and toks[start + 1][0].strip(".,;:!?") == "="):
        start += 1
    # formula name followed by a plain word ("ARR is ..."): start after it
    while (start + 1 < len(toks) and kinds[start] == "formula"
           and kinds[start + 1] == "plain"):
        start += 2
    cands = [i for i in range(start, len(toks))
             if kinds[i] in ("math", "op", "formula", "var")]
    if not cands:
        return None
    end = max(cands)
    # truncate at first money token inside the span
    for i in range(start, end + 1):
        if kinds[i] == "money":
            end = i - 1
            break
    while end >= start and kinds[end] == "op":
        end -= 1
    if end < start:
        return None
    seg_kinds = kinds[start:end + 1]
    numeric = sum(1 for i in range(start, end + 1)
                  if kinds[i] == "math" and re.search(r"\d", toks[i][0]))
    has_op = any(re.search(r"[=×÷/∆Δ]", toks[i][0]) and "@@P" not in toks[i][0]
                 for i in range(start, end + 1))
    plain = [k for k in seg_kinds if k == "plain"]
    consec = 0
    max_consec = 0
    for k in seg_kinds:
        consec = consec + 1 if k == "plain" else 0
        max_consec = max(max_consec, consec)
    mathy = sum(1 for k in seg_kinds if k in ("math", "op", "formula", "var"))
    if numeric < 2 or not has_op or len(plain) > 2 or max_consec > 1:
        return None
    if mathy / max(1, len(seg_kinds)) < 0.7:
        return None
    span_text = line[toks[start][1]:toks[end][2]]
    span_end = toks[end][2]
    while span_text.endswith(")") and span_text.count(")") > span_text.count("("):
        span_text = span_text[:-1]
        span_end -= 1
    while span_text and span_text[-1] in ".,;:":
        span_text = span_text[:-1]
        span_end -= 1
    if "@@P" in span_text or "|" in span_text:
        return None
    if re.search(r"\.\s+[A-Z][a-z]{3,}", span_text):
        return None
    tex = _to_tex(span_text)
    if "@@P" in tex or not re.search(r"\d", tex):
        return None
    STATS["calc_lines"] += 1
    prefix = _inline(line[:toks[start][1]], group, store)
    suffix = _inline(line[span_end:], group, store)
    return prefix + r"\(" + tex + r"\)" + suffix

# ---------------------------------------------------------------- languages

def _texify_languages(text):
    protected, store = _protect(text)
    out_lines = []
    for line in protected.split("\n"):
        out_lines.append(_inline(line, "languages", store))
    return _restore("\n".join(out_lines), store)

# ---------------------------------------------------------------- main texify

def texify(text, group="generic", allow_calc=True):
    """Wrap mathy spans in \\(...\\) LaTeX. group: economics|bm|psychology|
    languages|generic (see module docstring). allow_calc=False disables
    whole-line calc wrapping (used for stems/parts, whose flattened data
    tables must stay untouched; workings live in markschemes)."""
    if not isinstance(text, str) or not text:
        return text
    if group == "languages":
        return _texify_languages(text)
    text = _stacked_double(text)
    text = _stacked_simple(text)
    protected, store = _protect(text)
    calc_groups = ("economics", "bm", "generic")
    out_lines = []
    for line in protected.split("\n"):
        new = _calc_line(line, group, store) if (allow_calc and group in calc_groups) else None
        out_lines.append(new if new is not None else _inline(line, group, store))
    return _restore("\n".join(out_lines), store)

# ---------------------------------------------------------------- record / CLI

def transform_record(rec, group):
    stem_src = rec.get("stem_text")
    stem = texify(stem_src, group, allow_calc=False) if isinstance(stem_src, str) else stem_src

    parts_src = rec.get("parts")
    parts = parts_src
    if isinstance(parts_src, list):
        parts = []
        for p in parts_src:
            if isinstance(p, dict) and isinstance(p.get("text"), str):
                p2 = dict(p)
                p2["text"] = texify(p["text"], group, allow_calc=False)
                parts.append(p2)
            else:
                parts.append(p)
    elif isinstance(parts_src, dict):
        parts = {k: (texify(v, group) if isinstance(v, str) else v)
                 for k, v in parts_src.items()}
    elif isinstance(parts_src, str):
        parts = texify(parts_src, group, allow_calc=False)

    ms_src = rec.get("markscheme")
    markscheme = ms_src
    if isinstance(ms_src, dict) and isinstance(ms_src.get("parts"), dict):
        markscheme = dict(ms_src)
        markscheme["parts"] = {
            k: (texify(v, group) if isinstance(v, str) else v)
            for k, v in ms_src["parts"].items()
        }
    elif isinstance(ms_src, str):
        markscheme = texify(ms_src, group)

    changed = (stem != stem_src or parts != parts_src or markscheme != ms_src)
    return changed, {"id": rec.get("id"), "stem": stem,
                     "parts": parts, "markscheme": markscheme}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--master", default="data/master/questions.jsonl")
    ap.add_argument("--out-dir", default="data/texify")
    ap.add_argument("--groups", default=",".join(GROUPS))
    args = ap.parse_args(argv)

    groups = [g.strip() for g in args.groups.split(",") if g.strip()]
    subject_to_group = {}
    for g, subs in GROUPS.items():
        for s in subs:
            subject_to_group[s] = g

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    handles = {g: open(out_dir / ("%s.jsonl" % g), "w", encoding="utf-8")
               for g in groups}
    scanned = {g: 0 for g in groups}
    changed = {g: 0 for g in groups}
    try:
        with open(args.master, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                g = subject_to_group.get(rec.get("subject"))
                if g not in handles:
                    continue
                scanned[g] += 1
                is_changed, out_rec = transform_record(rec, g)
                if is_changed:
                    changed[g] += 1
                    handles[g].write(json.dumps(out_rec, ensure_ascii=False) + "\n")
    finally:
        for h in handles.values():
            h.close()
    for g in groups:
        print("%s scanned=%d changed=%d" % (g, scanned[g], changed[g]))
    print("stats:", STATS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
