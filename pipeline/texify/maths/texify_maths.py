#!/usr/bin/env python3
"""Texify Mathematics AA/AI question text with ``\\( ... \\)`` delimiters.

Deterministic, conservative pre-processing lane.

Reads ``data/master/questions.jsonl`` (read-only), filters records whose
``subject`` is ``Mathematics AA`` or ``Mathematics AI``, texifies
``stem_text``, each part's ``text`` and each markscheme part text, and
writes only CHANGED records to ``data/texify/maths.jsonl`` as::

    {"id": ..., "stem": ..., "parts": [{"label": ..., "text": ...}],
     "markscheme": {"parts": {"<label>": "..."}}}

Public API: ``texify(text) -> text`` (idempotent; already-texified
``\\(...\\)`` / ``$$...$$`` / ``$...$`` spans are protected).

Design notes (conservative by construction):

* Prose outside a recognised math span is preserved byte-for-byte
  (original slices are emitted verbatim; only the inside of a wrapped
  span is rewritten).
* Spans do not cross a newline, with one guarded exception:
  consecutive lines that each contain exactly one math token
  (token-per-line linearised layouts) are joined into a single span
  only when the joined token sequence qualifies as math on its own.
  Vertically stacked fractions in markschemes remain partly
  unwrapped (their linearised token order is ambiguous).
* Spaced-token sources (Pestle) lose superscript/subscript position.
  A small set of documented heuristics reattaches spaced scripts
  (``u n`` -> ``u_n``, term-final ``x 2`` -> ``x^2``, ``f x`` -> ``f(x)``,
  ``e x`` -> ``e^x``); everything else stays linearly spaced inside
  the span (e.g. ``1 2`` is NOT invented into a fraction).
* Explicit slash fractions, unicode super/subscripts, greek/symbol
  characters, integral/sum limits in explicit ``^``/``_`` or compact
  unicode form, and unambiguous ``;``/``|``-row matrices are converted.
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path

__all__ = ["texify", "MATHS_SUBJECTS"]

MATHS_SUBJECTS = {"Mathematics AA", "Mathematics AI"}

# ---------------------------------------------------------------------------
# Character maps
# ---------------------------------------------------------------------------

SUPER_MAP = {
    "\u2070": "0", "\u00b9": "1", "\u00b2": "2", "\u00b3": "3",
    "\u2074": "4", "\u2075": "5", "\u2076": "6", "\u2077": "7",
    "\u2078": "8", "\u2079": "9", "\u207a": "+", "\u207b": "-",
    "\u207c": "=", "\u207d": "(", "\u207e": ")", "\u207f": "n",
    "\u02b0": "h", "\u02b3": "?", "\u02e3": "x", "\u02b8": "y",
    "\u02b9": "?", "\u1dbb": "?", "\u1d62": "i", "\u02b2": "j",
    "\u1d43": "a", "\u1d47": "b", "\u1d9c": "c", "\u1d48": "d",
    "\u1d49": "e", "\u1da0": "f", "\u1d4d": "g", "\u02b0": "h",
    "\u1d4f": "k", "\u02e1": "l", "\u1d50": "m", "\u1d52": "o",
    "\u1d56": "p", "\u02b3": "r", "\u02e2": "s", "\u1d57": "t",
    "\u1d58": "u", "\u1d5b": "v", "\u02b7": "w", "\u02b8": "y",
    "\u1da9": "o",
}
# drop placeholder entries whose value is not a plain ascii char we trust
SUPER_MAP = {k: v for k, v in SUPER_MAP.items() if v != "?"}

SUB_MAP = {
    "\u2080": "0", "\u2081": "1", "\u2082": "2", "\u2083": "3",
    "\u2084": "4", "\u2085": "5", "\u2086": "6", "\u2087": "7",
    "\u2088": "8", "\u2089": "9", "\u208a": "+", "\u208b": "-",
    "\u208c": "=", "\u208d": "(", "\u208e": ")", "\u2093": "x",
    "\u2090": "a", "\u2091": "e", "\u2092": "o", "\u2095": "h",
    "\u2096": "k", "\u2097": "l", "\u2098": "m", "\u2099": "n",
    "\u209a": "p", "\u209b": "s", "\u209c": "t",
}

GREEK_MAP = {
    "\u03b1": "alpha", "\u03b2": "beta", "\u03b3": "gamma",
    "\u03b4": "delta", "\u03b5": "epsilon", "\u03f5": "epsilon",
    "\u03b6": "zeta", "\u03b7": "eta", "\u03b8": "theta",
    "\u03d1": "theta", "\u03b9": "iota", "\u03ba": "kappa",
    "\u03bb": "lambda", "\u03bc": "mu", "\u03bd": "nu",
    "\u03be": "xi", "\u03bf": "omicron", "\u03c0": "pi",
    "\u03d6": "pi", "\u03c1": "rho", "\u03f1": "rho",
    "\u03c3": "sigma", "\u03c2": "sigma", "\u03c4": "tau",
    "\u03c5": "upsilon", "\u03c6": "phi", "\u03d5": "phi",
    "\u03c7": "chi", "\u03c8": "psi", "\u03c9": "omega",
    "\u0393": "Gamma", "\u0394": "Delta", "\u2206": "Delta",
    "\u0398": "Theta", "\u039b": "Lambda", "\u039e": "Xi",
    "\u03a5": "Upsilon", "\u03a6": "Phi", "\u03a8": "Psi",
    "\u03a9": "Omega",
}

SYMBOL_MAP = {
    "\u221e": r"\infty", "\u222b": r"\int", "\u221a": r"\sqrt",
    "\u2211": r"\sum", "\u220f": r"\prod", "\u03a3": r"\Sigma",
    "\u03a0": r"\Pi", "\u2192": r"\to", "\u21d2": r"\Rightarrow",
    "\u27f9": r"\Rightarrow", "\u27fa": r"\Leftrightarrow",
    "\u2194": r"\leftrightarrow", "\u2234": r"\therefore",
    "\u2235": r"\because", "\u2208": r"\in", "\u2209": r"\notin",
    "\u222a": r"\cup", "\u2229": r"\cap", "\u2282": r"\subset",
    "\u2286": r"\subseteq", "\u2283": r"\supset",
    "\u2287": r"\supseteq", "\u2205": r"\emptyset",
    "\u00d7": r"\times", "\u00f7": r"\div", "\u00b7": r"\cdot",
    "\u2219": r"\cdot", "\u2022": r"\cdot", "\u00b1": r"\pm",
    "\u2264": r"\le", "\u2a7d": r"\le", "\u2265": r"\ge",
    "\u2a7e": r"\ge", "\u2260": r"\ne", "\u2248": r"\approx",
    "\u2261": r"\equiv", "\u221d": r"\propto", "\u223c": r"\sim",
    "\u2218": r"\circ", "\u2113": r"\ell", "\u2102": r"\mathbb{C}",
    "\u211d": r"\mathbb{R}", "\u211a": r"\mathbb{Q}",
    "\u2124": r"\mathbb{Z}", "\u2115": r"\mathbb{N}",
    "\u2220": r"\angle", "\u2227": r"\wedge", "\u2225": r"\parallel",
    "\u2026": r"\dots",
}

# Private-use (Symbol-font) characters with context-confirmed meanings
# in this corpus.  Unconfirmed PUA glyphs are left alone (they break
# spans, so garbled stacked lines stay mostly unwrapped).
PUA_MAP = {
    "\uf03d": "=", "\uf02d": "-", "\uf02b": "+",
    "\uf028": "(", "\uf029": ")", "\uf03c": "<", "\uf03e": ">",
    "\uf0a1": "\u211d", "\uf0a4": "\u211d", "\uf0a2": "\u2124",
    "\uf0a3": "\u2102", "\uf071": "\u03b8", "\uf070": "\u03c0",
    "\uf06f": "\u2218", "\uf0b4": "\u00d7", "\uf067": "\u00b7",
    "\uf0bc": "\u2248",
}

FUNCTIONS = {
    "sin", "cos", "tan", "sec", "csc", "cot", "cosec",
    "sinh", "cosh", "tanh", "coth",
    "arcsin", "arccos", "arctan", "asin", "acos", "atan",
    "log", "ln", "lg", "exp", "lim", "max", "min", "sup", "inf",
    "det", "gcd", "lcm", "mod", "sqrt",
}
FUNC_TEX = {
    "cosec": r"\csc", "asin": r"\arcsin", "acos": r"\arccos",
    "atan": r"\arctan",
}

UNIT_MULTI = {"km", "cm", "mm", "kg", "mg", "ml", "dm", "nm", "rad"}
UNIT_SINGLE_VARS = {"m", "s", "g", "h"}

STOP_UPPER = {
    "OR", "AND", "IF", "THEN", "ELSE", "NOTE", "METHOD", "EITHER",
    "LHS", "RHS", "TOTAL", "GIVEN", "TAKE", "USE", "USING", "LET",
    "THE", "FOR", "IN", "ON", "TO", "OF", "IS", "ARE", "BE", "BY",
    "AG", "EG", "IE", "WLOG", "QED",
}
DIFF_IDENTS = {"dx", "dy", "dz", "dt", "du", "dv", "ds", "dr", "dh"}

SUBSCRIPT_DIGIT_LETTERS = {"u", "S", "T", "l", "r", "Q", "P", "A"}
SUBSCRIPT_N_LETTERS = {"u", "S", "a", "T", "v", "w"}
POWER_LETTERS = {
    "x", "y", "z", "t", "n", "k", "m", "p", "q", "a", "b", "c", "d",
    "s", "w", "v", "h",
}

REL_OPS = {
    "=", "<", ">", "<=", ">=", "~", "\u2264", "\u2a7d", "\u2265", "\u2a7e",
    "\u2260", "\u2248", "\u2261", "\u2208", "\u2209", "\u2282",
    "\u2286", "\u2283", "\u2287", "\u27fa", "\u21d2", "\u27f9",
}
SET_SYMS = {"\u211d", "\u211a", "\u2124", "\u2102", "\u2115"}
BINOPS = REL_OPS | {
    "+", "-", "\u222a", "\u2229", "\u2194", "\u2192", "\u2218",
    "\u2227", "\u2225",
}
STRONG_SYMS = {
    "\u222b", "\u221a", "\u2211", "\u03a3", "\u220f", "\u221e",
    "\u00b0", "\u2208", "\u222a", "\u2229", "\u2218", "\u211d",
    "\u211a", "\u2124", "\u2102", "\u2115", "\u2220", "\u21d2",
    "\u2192", "\u2113",
}

# ---------------------------------------------------------------------------
# View transform (1-to-1) + tokeniser
# ---------------------------------------------------------------------------


def _view_char(ch: str) -> str:
    if ch in PUA_MAP:
        return PUA_MAP[ch]
    if ch in SYMBOL_MAP or ch in GREEK_MAP:
        return ch  # e.g. ℝ must not NFKC-collapse to "R"
    if ch in ("\u2009", "\u200a", "\xa0", "\u202f", "\u2061"):
        return " "
    if ch in ("\u2212", "\u2013"):
        return "-"
    if ch in SUPER_MAP or ch in SUB_MAP:
        return ch
    nfkc = unicodedata.normalize("NFKC", ch)
    if len(nfkc) == 1 and nfkc != ch:
        return nfkc
    return ch


_SUPER_RE = "".join(re.escape(c) for c in SUPER_MAP)
_SUB_RE = "".join(re.escape(c) for c in SUB_MAP)
_GREEK_RE = "".join(re.escape(c) for c in GREEK_MAP)
# Sigma / Pi are tokenised as symbols (summation/product handling).
_SYM_RE = "".join(re.escape(c) for c in SYMBOL_MAP if c not in GREEK_MAP)

_TOKEN_RE = re.compile(
    r"(?P<space>[ \t]+)"
    r"|(?P<number>\d+(?:[ \t]*\.[ \t]*\d+)?|\.\d+)"
    r"|(?P<mark>(?:(?:M|A|R)\d+)+(?![A-Za-z0-9])|AG\b)"
    r"|(?P<ellipsis>\.\.\.|\u2026)"
    r"|(?P<ident>[A-Za-z]+)"
    r"|(?P<sup>[" + _SUPER_RE + r"]+)"
    r"|(?P<sub>[" + _SUB_RE + r"]+)"
    r"|(?P<greek>[" + _GREEK_RE + r"])"
    r"|(?P<sym>[" + _SYM_RE + r"])"
    r"|(?P<op>[+\-*/^_=<>(),;:|!%~\[\]{}′″°ˆ'])"
    r"|(?P<other>.)"
)


def _translate_script(text: str, table: dict) -> str:
    return "".join(table.get(c, c) for c in text)


_FUNCS_BY_LEN = sorted(FUNCTIONS, key=len, reverse=True)

# Common short English / maths-prose words.  All-lowercase runs NOT in
# this set (e.g. compact "xdx", "xy", "sinx") are split into single
# letter variables; runs in this set stay whole words.
_ENGLISH_STOP = {
    "the", "of", "to", "is", "and", "for", "in", "on", "or", "at", "an",
    "be", "by", "from", "with", "are", "was", "were", "has", "had",
    "have", "been", "not", "but", "can", "could", "will", "would",
    "shall", "should", "may", "might", "must", "that", "this", "these",
    "those", "then", "than", "when", "what", "which", "while", "where",
    "there", "their", "they", "them", "into", "over", "under", "upon",
    "each", "other", "both", "also", "just", "only", "even", "still",
    "now", "here", "how", "why", "all", "any", "some", "none", "one",
    "two", "four", "five", "six", "seven", "eight", "nine", "ten",
    "find", "show", "prove", "using", "used", "use", "uses", "let",
    "know", "like", "make", "made", "take", "give", "given", "seen",
    "see", "got", "get", "put", "set", "add", "less", "more", "most",
    "least", "much", "many", "same", "term", "terms", "value", "values",
    "point", "line", "lines", "plane", "graph", "curve", "angle",
    "area", "base", "side", "sides", "form", "case", "part", "parts",
    "type", "kind", "sort", "list", "data", "mean", "mode", "rate",
    "ratio", "total", "sum", "real", "whole", "half", "twice", "left",
    "right", "top", "axis", "root", "roots", "sign", "mark", "marks",
    "answer", "correct", "wrong", "award", "accept", "allow", "note",
    "method", "attempt", "working", "solution", "evidence", "consider",
    "suppose", "assume", "example", "eg", "ie", "etc", "exact",
    "exactly", "positive", "negative", "constant", "variable",
    "function", "sequence", "series", "number", "numbers", "digit",
    "integer", "integers", "rational", "random", "probability",
    "distribution", "median", "expected", "diagram", "following",
    "shown", "below", "above", "between", "through", "first", "second",
    "third", "three", "perimeter", "length", "width", "height",
    "radius", "centre", "center", "origin", "vertex", "common",
    "difference", "gradient", "intercept", "tangent", "parallel",
    "perpendicular", "distance", "speed", "time", "hours", "hour",
    "minutes", "seconds", "metres", "meters", "units",
    "as", "if", "it", "do", "so", "up", "us", "we", "he", "me", "my",
    "go", "no", "end", "per", "via", "own", "new", "old", "far", "yet",
    "ever", "well", "back", "next", "last", "very", "such", "tell",
    "ask", "call", "keep", "held", "hold", "lead", "turn", "move",
    "live", "work", "play", "open", "unit", "zero", "pair", "test",
    "exam", "sine", "cosine", "tangent", "secant", "cosecant", "logs",
    "within", "without", "inside", "outside", "around", "along",
    "across", "towards", "against", "behind", "beyond", "during",
    "sect", "sins", "tans", "mint", "mine", "mini", "sinus", "true",
    "thus", "rest", "down", "self",
}


def _split_letter_run(text: str, start: int):
    out = []
    i = 0
    while i < len(text):
        two = text[i:i + 2]
        if len(two) == 2 and two in DIFF_IDENTS and two.islower():
            out.append(("IDENT", two, start + i))
            i += 2
            continue
        if i > 0:
            matched = None
            for fname in _FUNCS_BY_LEN:
                if len(fname) >= 3 and text[i:i + len(fname)] == fname \
                        and len(text) - (i + len(fname)) <= 2:
                    matched = fname
                    break
            if matched:
                out.append(("FUNC", matched, start + i))
                i += len(matched)
                continue
        out.append(("VAR", text[i], start + i))
        i += 1
    return out


def _ident_subtokens(text, start, adjacent_left, adjacent_right_compact):
    low = text.lower()
    if low in FUNCTIONS:
        return [("FUNC", text, start)]
    if low in UNIT_MULTI:
        return [("UNIT", text, start)]
    if len(text) == 1:
        return [("VAR", text, start)]
    if text.isupper() and len(text) <= 5 and text not in STOP_UPPER:
        return [("IDENT", text, start)]
    if low in DIFF_IDENTS:
        return [("IDENT", text, start)]
    if not text.islower():
        return [("WORD", text, start)]
    if low in _ENGLISH_STOP:
        return [("WORD", text, start)]
    for fname in _FUNCS_BY_LEN:
        if low.startswith(fname) and len(text) > len(fname) \
                and len(text) - len(fname) <= 3 \
                and ((adjacent_left or adjacent_right_compact)
                     or (len(text) - len(fname) == 1 and len(text) <= 5)):
            return ([("FUNC", fname, start)]
                    + _split_letter_run(text[len(fname):], start + len(fname)))
    if len(text) <= 4 and (adjacent_left or adjacent_right_compact):
        return _split_letter_run(text, start)
    if len(text) >= 5 and adjacent_left and adjacent_right_compact:
        subs = _split_letter_run(text, start)
        if any(typ in ("FUNC", "IDENT") for typ, _, _ in subs):
            return subs
    return [("WORD", text, start)]


def _tokenize(line_view: str) -> list:
    toks = []
    prev_end = 0
    for m in _TOKEN_RE.finditer(line_view):
        kind = m.lastgroup
        if kind == "space":
            continue
        text = m.group()
        tok = {
            "type": None, "text": text,
            "space_before": m.start() > prev_end and bool(toks),
            "start": m.start(), "end": m.end(),
        }
        prev_end = m.end()
        if kind == "ident":
            _nxt = line_view[m.end():m.end() + 1]
            _adj_right = bool(_nxt) and not _nxt.isspace() \
                and _nxt not in ".,;:\"'-" and not _nxt.isalpha()
            _adj_left = bool(toks) and not tok["space_before"] \
                and toks[-1]["text"] not in ("-", ".")
            _subs = _ident_subtokens(
                text, m.start(), _adj_left, _adj_right)
            if len(_subs) > 1:
                for _typ, _txt, _st in _subs:
                    toks.append({
                        "type": _typ, "text": _txt,
                        "space_before": tok["space_before"] if _st == m.start() else False,
                        "start": _st, "end": _st + len(_txt),
                    })
                continue
        if kind == "number":
            tok["type"] = "NUMBER"
        elif kind == "mark":
            tok["type"] = "MARK"
        elif kind == "ellipsis":
            tok["type"] = "SYM"
            tok["text"] = "\u2026"
        elif kind == "ident":
            low = text.lower()
            if low in FUNCTIONS:
                tok["type"] = "FUNC"
            elif low in UNIT_MULTI:
                tok["type"] = "UNIT"
            elif len(text) == 1:
                tok["type"] = "VAR"
            elif text.isupper() and len(text) <= 5 and text not in STOP_UPPER:
                tok["type"] = "IDENT"
            elif low in DIFF_IDENTS:
                tok["type"] = "IDENT"
            else:
                tok["type"] = "WORD"
        elif kind == "sup":
            tok["type"] = "SUP"
            tok["text"] = _translate_script(text, SUPER_MAP)
        elif kind == "sub":
            tok["type"] = "SUB"
            tok["text"] = _translate_script(text, SUB_MAP)
        elif kind == "greek":
            tok["type"] = "GREEK"
        elif kind == "sym":
            tok["type"] = "SYM"
        elif kind == "op":
            tok["type"] = "OP"
        else:
            tok["type"] = "OTHER"
        toks.append(tok)
    return toks


# ---------------------------------------------------------------------------
# Span detection
# ---------------------------------------------------------------------------

_OPENERS = {"(", "[", "{"}
_CLOSERS = {")", "]", "}"}
_TRAILING = {
    "+", "-", "*", "/", "^", "_", "=", "<", ">", "<=", ">=",
    "\u2264", "\u2a7d", "\u2265", "\u2a7e", "\u2260", "\u00d7",
    "\u00b7", ",", ";", ":", "|", "(", "[", "{",
}
_ATOM_START_TYPES = {"NUMBER", "VAR", "GREEK", "FUNC", "UNIT", "IDENT",
                     "UNITGROUP", "VEC", "ANGLE", "SUP", "SUB"}
_ATOM_START_TEXTS = {
    "(", "[", "{", "|", "\u222b", "\u221a", "\u2211", "\u03a3",
    "\u220f", "\u03a0", "\u221e", "\u211d", "\u211a", "\u2124",
    "\u2102", "\u2115", "\u2113", "\u02c6", "\u2220",
}


def _can_start_atom(tok) -> bool:
    if tok is None:
        return False
    if tok["type"] in _ATOM_START_TYPES and tok["type"] not in ("SUP", "SUB"):
        return True
    return tok["text"] in _ATOM_START_TEXTS


def _is_startable(toks, i: int) -> bool:
    tok = toks[i]
    if tok["type"] in ("NUMBER", "VAR", "FUNC", "UNIT", "GREEK"):
        return True
    if tok["type"] == "IDENT":
        return True
    if tok["text"] in _ATOM_START_TEXTS:
        if tok["text"] == "|":
            return any(t["text"] == "|" for t in toks[i + 1:])
        return True
    if tok["text"] == "-" and i + 1 < len(toks):
        nxt = toks[i + 1]
        return nxt["type"] in ("NUMBER", "VAR", "GREEK") or nxt["text"] in _OPENERS
    return False


def _prev_operand_end(seq) -> bool:
    if not seq:
        return False
    t = seq[-1]
    return t["type"] in ("NUMBER", "VAR", "GREEK", "IDENT", "SUP", "SUB") \
        or t["text"] in (")", "]", "}", "!", "%")


def _extend(toks, i: int):
    """Maximal math-token sequence from i, trimmed. Returns (end_idx, seq)."""
    seq = []
    j = i
    while j < len(toks):
        t = toks[j]
        if t["type"] in ("WORD", "OTHER", "MARK"):
            break
        if seq:
            if (t["text"] == "(" and j + 2 < len(toks)
                    and toks[j + 1]["type"] == "MARK"
                    and toks[j + 2]["text"] == ")" and _prev_operand_end(seq)):
                break
            if (t["text"] == "[" and j + 2 < len(toks)
                    and toks[j + 1]["type"] == "NUMBER"
                    and toks[j + 2]["text"] == "]" and _prev_operand_end(seq)):
                break
            if t["end"] - toks[i]["start"] > 260:
                break
        seq.append(t)
        j += 1
    end = j
    # trim trailing operators / separators (but keep a postfix "+" of
    # a number-set symbol, e.g. ℤ+, ℝ+)
    while seq and seq[-1]["text"] in _TRAILING:
        if (seq[-1]["text"] == "+" and len(seq) >= 2
                and seq[-2]["text"] in SET_SYMS):
            break
        seq.pop()
        end -= 1
    # trim trailing unmatched closers
    changed = True
    while changed and seq:
        changed = False
        last = seq[-1]["text"]
        if last in _CLOSERS:
            opener = {")": "(", "]": "[", "}": "{"}[last]
            if sum(1 for t in seq if t["text"] == opener) == 0:
                seq.pop()
                end -= 1
                changed = True
    if not seq:
        return i + 1, []
    # leading unmatched opener -> reject this start (inner will be retried)
    if seq[0]["text"] in _OPENERS:
        closer = {"(": ")", "[": "]", "{": "}"}[seq[0]["text"]]
        if sum(1 for t in seq if t["text"] == closer) == 0:
            return i + 1, []
    return end, seq


def _binom_pair(a: dict, b: dict):
    """Return (top, bottom) token texts for a binomial pair, or None."""
    def is_num(t):
        return t["type"] == "NUMBER" and t["text"].replace(" ", "").isdigit()
    def is_var(t):
        return t["type"] in ("VAR", "GREEK")
    if is_num(a) and is_num(b):
        ai, bi = int(a["text"].replace(" ", "")), int(b["text"].replace(" ", ""))
        return (a, b) if ai >= bi else (b, a)
    if is_num(a) and is_var(b):
        return (a, b)
    if is_var(a) and is_num(b):
        return (b, a)
    if a["text"] == "r" and b["text"] == "n":
        return (b, a)
    if b["text"] == "n" and is_var(a):
        return (b, a)
    if a["text"] == "n" and is_var(b):
        return (a, b)
    return None


def _qualify(seq, line_view: str) -> bool:
    if len(seq) == 1:
        t = seq[0]
        return t["type"] == "GREEK" or t["text"] in STRONG_SYMS
    texts = [t["text"] for t in seq]
    slice_view = line_view[seq[0]["start"]:seq[-1]["end"]]
    if re.search(r"\d\s*/\s*\d\s*/\s*\d", slice_view):
        return False  # date
    if seq[0]["text"] == "(" and len(seq) > 2 and seq[1]["type"] == "MARK":
        return False
    if all(t["type"] == "NUMBER" or t["text"] == "," for t in seq):
        return False  # pure number list / thousands
    if (len(seq) == 3 and seq[0]["text"] in "[(" and seq[1]["type"] == "NUMBER"
            and seq[2]["text"] in "])"):
        return False  # (n) / [n] enumeration or mark allocation
    # exact unit ratio with a leading bare number only, e.g. "5 m/s"
    if (len(seq) <= 5 and "/" in texts
            and not any(t in REL_OPS for t in texts)
            and all(t["type"] in ("NUMBER", "VAR", "UNIT") or t["text"] == "/"
                    for t in seq)
            and all(t["text"] in UNIT_SINGLE_VARS or t["type"] in ("NUMBER", "UNIT")
                    for t in seq if t["type"] in ("VAR", "UNIT"))):
        # allow only if other strong cues present (none here)
        if not any(t["type"] in ("GREEK", "FUNC") for t in seq):
            return False

    has_rel = any(t in REL_OPS or t == "\u2192" for t in texts)
    has_var = any(t["type"] in ("VAR", "GREEK", "IDENT") for t in seq)
    has_num = any(t["type"] == "NUMBER" for t in seq)
    has_func = any(t["type"] == "FUNC" for t in seq)
    has_greek_sym = any(t["type"] == "GREEK" or t["text"] in STRONG_SYMS
                        for t in seq)

    # Q1 relation / implication / limit arrow, with operands around it
    if has_rel and (has_var or has_num):
        return True
    # Q2 integral / sum / sqrt
    if any(t in ("\u222b", "\u2211", "\u03a3", "\u221a") for t in texts):
        return True
    # Q3 function word with an argument after it
    for k, t in enumerate(seq):
        if t["type"] == "FUNC" and k + 1 < len(seq):
            return True
    # Q7b number-set symbols qualify on their own (ℝ, ℤ+ ...)
    if any(t["text"] in SET_SYMS for t in seq):
        return True
    # Q4b prime on a variable: f'(4), f''
    for k, t in enumerate(seq):
        if t["text"] in ("\u2032", "'", "\u2033") and k > 0 \
                and seq[k - 1]["type"] in ("VAR", "IDENT"):
            return True
    # Q4 function call f(x) / spaced f x / P(X)
    for k, t in enumerate(seq):
        if t["type"] == "VAR" and t["text"] in "fghPE" and k + 1 < len(seq):
            nxt = seq[k + 1]
            if nxt["text"] == "(":
                return True
            if t["text"] in "fg" and _can_start_atom(nxt) and nxt["space_before"]:
                return True
            if t["text"] == "h" and nxt["type"] in ("VAR", "GREEK") \
                    and nxt["space_before"]:
                return True
    # Q5 unicode scripts
    if any(t["type"] in ("SUP", "SUB") for t in seq):
        return True
    # Q6 explicit ^ / _
    for k, t in enumerate(seq):
        if t["text"] in ("^", "_") and 0 < k < len(seq) - 1:
            return True
    # Q7 greek / strong symbols (incl. number + degree)
    if has_greek_sym and (has_var or has_num or has_func):
        return True
    if "\u00b0" in texts and has_num:
        return True
    # Q8 tuple / interval
    if (seq[0]["text"] in "([{" and seq[-1]["text"] in ")]}"
            and any(t["text"] == "," for t in seq)
            and all(t["type"] in ("NUMBER", "VAR", "GREEK", "IDENT", "FUNC")
                    or t["text"] in "+-*/^_,()[]{}"
                    or t["type"] in ("SUP", "SUB") for t in seq)):
        return True
    # Q9 vector arrow AB -> (limit arrows already handled by Q1)
    for k, t in enumerate(seq):
        if t["text"] == "\u2192" and k > 0 and seq[k - 1]["type"] in ("IDENT", "VAR"):
            if seq[k - 1]["type"] == "IDENT":
                return True
    # Q10 binomial C a b
    for k, t in enumerate(seq):
        if (t["type"] == "VAR" and t["text"] == "C" and k + 2 < len(seq)
                and seq[k + 1]["type"] in ("NUMBER", "VAR", "GREEK")
                and seq[k + 2]["type"] in ("NUMBER", "VAR", "GREEK")
                and _binom_pair(seq[k + 1], seq[k + 2]) is not None):
            return True
    # Q11 derivative dy/dx or spaced d y d x / d 2 y d x 2
    for k in range(len(seq) - 3):
        w = texts[k:k + 4]
        if w[0] == "d" and w[2] == "d" and seq[k + 1]["type"] in ("VAR", "GREEK") \
                and seq[k + 3]["type"] in ("VAR", "GREEK"):
            return True
        if w[0] == "d" and w[1] == "/" and w[2] == "d":
            return True
    for k in range(len(seq) - 5):
        w = texts[k:k + 6]
        if (w[0] == "d" and seq[k + 1]["type"] == "NUMBER"
                and seq[k + 2]["type"] in ("VAR", "GREEK") and w[3] == "d"
                and seq[k + 4]["type"] in ("VAR", "GREEK")
                and seq[k + 5]["type"] == "NUMBER"):
            return True
    # Q8b point/function label directly followed by a coordinate tuple
    for k, t in enumerate(seq):
        if t["type"] in ("VAR", "IDENT") and k + 1 < len(seq) \
                and seq[k + 1]["text"] == "(":
            depth = 0
            has_comma = False
            for u in seq[k + 1:]:
                if u["text"] == "(":
                    depth += 1
                elif u["text"] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                elif u["text"] == "," and depth == 1:
                    has_comma = True
            if has_comma:
                return True
    # Q12 e-exponent pattern
    for k, t in enumerate(seq):
        if t["type"] == "VAR" and t["text"] == "e" and k + 1 < len(seq):
            nxt = seq[k + 1]
            if nxt["type"] in ("VAR", "GREEK") and nxt["space_before"]:
                return True
            if nxt["type"] == "NUMBER" and k + 2 < len(seq) \
                    and seq[k + 2]["type"] in ("VAR", "GREEK"):
                return True
            if nxt["text"] == "-":
                return True
    # Q16 bracketed matrix / system rows separated by ; or |
    if seq[0]["text"] in "([" and (";" in texts or "|" in texts):
        return True
    # Q15 factorial
    for k, t in enumerate(seq):
        if t["text"] == "!" and k > 0 and seq[k - 1]["text"] in (")", "]") \
                or (t["text"] == "!" and k > 0 and seq[k - 1]["type"] in ("VAR", "NUMBER")):
            return True
    # Q13 operator expression with variables
    has_op = any(t in ("+", "-", "*", "/", "\u00d7", "\u00b7", "\u2219", "\u2022")
                 for t in texts)
    if has_op and has_var and (has_num or sum(1 for t in seq if t["type"] == "VAR") >= 2
                               or has_func):
        return True
    # Q14 coefficient product: 2x, 2 pi (greek already Q7), x1 compact
    if seq[0]["type"] == "NUMBER" and len(seq) > 1 \
            and seq[1]["type"] in ("VAR", "GREEK"):
        return True
    if seq[0]["type"] in ("VAR", "GREEK") and len(seq) > 1 \
            and seq[1]["type"] == "NUMBER" and not seq[1]["space_before"]:
        return True
    return False


_WEAK_RE = re.compile(
    r"\b(?:value|values|terms?|in terms of|where|when|find|calculate|"
    r"determine|given(?:\s+that)?|let|Let|show that|prove that|of|"
    r"equals?)\s+(?:the\s+|a\s+|an\s+)?$"
    r"|\b(?:common difference|first term|second term|value|term|"
    r"difference|constant|variable)\s*,\s*$"
)


def _weak_single(seq, line_view: str) -> bool:
    # single variable, or spaced "u 1" / "u n" style pair, directly
    # after a math-cue phrase ("value of k", "in terms of x", ...)
    if len(seq) == 1 and seq[0]["type"] == "VAR":
        tok = seq[0]
        if tok["end"] < len(line_view) and line_view[tok["end"]] == "-":
            return False  # x-axis, y-intercept, ...
        if tok["text"] == "a" and re.match(r"\s+[a-z]{2,}", line_view[tok["end"]:]):
            return False  # the article "a", not the variable a
        if tok["text"] == "I":
            return False  # pronoun
    elif len(seq) == 2 and seq[0]["type"] == "VAR" \
            and ((seq[1]["type"] == "NUMBER" and seq[1]["space_before"])
                 or (seq[1]["type"] == "VAR" and seq[1]["text"] == "n")
                 or seq[1]["type"] == "VAR"):
        tok = seq[0]
    else:
        return False
    before = line_view[max(0, tok["start"] - 70):tok["start"]]
    return bool(_WEAK_RE.search(before))


# ---------------------------------------------------------------------------
# Conversion of one recognised span to TeX body
# ---------------------------------------------------------------------------


def _var_tex(tok) -> str:
    if tok["type"] == "GREEK":
        return "\\" + GREEK_MAP[tok["text"]]
    if tok["type"] == "FUNC":
        return FUNC_TEX.get(tok["text"].lower(), "\\" + tok["text"].lower())
    return tok["text"]


def _join_tex(a: str, b: str) -> str:
    if a and b and re.search(r"\\[A-Za-z]+$", a) and b[0].isalpha():
        return a + " " + b
    return a + b


def _op_tex(text: str) -> str:
    m = {
        "+": " + ", "-": " - ", "=": " = ", "<": " < ", ">": " > ",
        "<=": r" \le ", ">=": r" \ge ", "\u2264": r" \le ",
        "\u2a7d": r" \le ", "\u2265": r" \ge ", "\u2a7e": r" \ge ",
        "\u2260": r" \ne ", "\u2248": r" \approx ",
        "\u2261": r" \equiv ", "\u2208": r" \in ", "\u2209": r" \notin ",
        "\u2282": r" \subset ", "\u2286": r" \subseteq ",
        "\u2283": r" \supset ", "\u2287": r" \supseteq ",
        "\u222a": r" \cup ", "\u2229": r" \cap ",
        "\u2192": r" \to ", "\u21d2": r" \Rightarrow ",
        "\u27f9": r" \Rightarrow ", "\u27fa": r" \Leftrightarrow ",
        "\u2194": r" \leftrightarrow ", "~": r" \sim ",
        "\u2218": r" \circ ",
        "\u2227": r" \wedge ", "\u2225": r" \parallel ",
        "*": r" \times ", "\u00d7": r" \times ",
        "\u00b7": r" \cdot ", "\u2219": r" \cdot ", "\u2022": r" \cdot ",
    }
    return m.get(text, " " + text + " ")


def _unitgroup_tex(tok) -> str:
    parts = tok.get("parts", [(tok["text"], None)])
    sep = tok.get("unit_sep", r"\,")
    frags = []
    for name, script in parts:
        frag = r"\mathrm{" + name + "}"
        frags.append(frag)
        if script:
            typ, txt = script
            frags[-1] = frag + ("^{" + txt + "}" if typ == "SUP"
                                else "_{" + txt + "}")
    if sep == "/":
        return "/".join(frags)
    # scripts belong inside the mathrm group for a tidy rendering
    inner = []
    for name, script in parts:
        s = name
        if script:
            typ, txt = script
            s += ("^{" + txt + "}" if typ == "SUP" else "_{" + txt + "}")
        inner.append(s)
    return r"\mathrm{" + r"\,".join(inner) + "}"


def _simple_token(tok) -> str:
    typ, text = tok["type"], tok["text"]
    if typ in ("NUMBER", "VAR", "IDENT"):
        return text
    if typ == "GREEK":
        return "\\" + GREEK_MAP[text]
    if typ == "FUNC":
        return FUNC_TEX.get(text.lower(), "\\" + text.lower())
    if typ == "UNIT":
        return r"\mathrm{" + text + "}"
    if typ == "UNITGROUP":
        return _unitgroup_tex(tok)
    if typ == "VEC":
        return (r"\overrightarrow{" + text + "}" if len(text) > 1
                else r"\vec{" + text + "}")
    if typ == "ANGLE":
        return r"\angle " + text
    if typ == "SUP":
        return "^{" + text + "}"
    if typ == "SUB":
        return "_{" + text + "}"
    if typ == "SYM":
        return SYMBOL_MAP.get(text, text)
    if text in ("<=", "\u2264", "\u2a7d"):
        return r"\le"
    if text in (">=", "\u2265", "\u2a7e"):
        return r"\ge"
    if text in ("\u2032", "'"):
        return "'"
    if text == "\u2033":
        return "''"
    if text == "\u00b0":
        return r"^\circ"
    if text == "%":
        return r"\%"
    if text == "~":
        return r"\sim"
    if text == "{":
        return r"\{"
    if text == "}":
        return r"\}"
    if text == "/":
        return "/"
    return text


def _preprocess(toks_in):
    out = []
    i = 0
    n = len(toks_in)
    while i < n:
        t = toks_in[i]
        # <= / >= merges
        if t["text"] in ("<", ">") and i + 1 < n and toks_in[i + 1]["text"] == "=":
            nt = dict(t)
            nt["text"] = t["text"] + "="
            nt["end"] = toks_in[i + 1]["end"]
            out.append(nt)
            i += 2
            continue
        # angle A O ^ B
        if (t["type"] == "VAR" and t["text"].isupper() and i + 3 < n
                and toks_in[i + 1]["type"] == "VAR"
                and toks_in[i + 1]["text"].isupper()
                and toks_in[i + 2]["text"] == "^"
                and toks_in[i + 3]["type"] == "VAR"
                and toks_in[i + 3]["text"].isupper()):
            out.append({"type": "ANGLE",
                        "text": t["text"] + toks_in[i + 1]["text"] + toks_in[i + 3]["text"],
                        "space_before": t["space_before"],
                        "start": t["start"], "end": toks_in[i + 3]["end"]})
            i += 4
            continue
        # angle OP ^ Q with wedge
        if (t["type"] == "IDENT" and t["text"].isupper() and i + 2 < n
                and toks_in[i + 1]["text"] == "\u2227"
                and toks_in[i + 2]["type"] == "VAR"
                and toks_in[i + 2]["text"].isupper()):
            out.append({"type": "ANGLE", "text": t["text"] + toks_in[i + 2]["text"],
                        "space_before": t["space_before"],
                        "start": t["start"], "end": toks_in[i + 2]["end"]})
            i += 3
            continue
        # vector arrow
        if t["type"] in ("VAR", "IDENT") and i + 1 < n and toks_in[i + 1]["text"] == "\u2192":
            after = toks_in[i + 2] if i + 2 < n else None
            if (t["type"] == "IDENT" or after is None
                    or after["text"] in BINOPS or after["text"] in _CLOSERS
                    or after["text"] in (",", ";")):
                out.append({"type": "VEC", "text": t["text"],
                            "space_before": t["space_before"],
                            "start": t["start"], "end": toks_in[i + 1]["end"]})
                i += 2
                continue
        out.append(t)
        i += 1

    # unit groups / ratios after a numeric or closing value
    def prev_is_value(lst):
        if not lst:
            return False
        last = lst[-1]
        return last["type"] == "NUMBER" or last["text"] in (")", "]", "}")

    out2 = []
    i = 0
    n = len(out)
    while i < n:
        t = out[i]
        # unit ratio m/s, km/h
        if (prev_is_value(out2)
                and (t["type"] == "UNIT" or (t["type"] == "VAR" and t["text"] in UNIT_SINGLE_VARS))
                and i + 2 < n and out[i + 1]["text"] == "/"
                and (out[i + 2]["type"] == "UNIT"
                     or (out[i + 2]["type"] == "VAR" and out[i + 2]["text"] in UNIT_SINGLE_VARS))):
            out2.append({"type": "UNITGROUP", "text": t["text"],
                         "parts": [(t["text"], None), (out[i + 2]["text"], None)],
                         "unit_sep": "/",
                         "space_before": t["space_before"],
                         "start": t["start"], "end": out[i + 2]["end"]})
            i += 3
            continue
        # unit sequence "m s<SUP-2>" after a value
        if prev_is_value(out2) and t["type"] == "VAR" and t["text"] in UNIT_SINGLE_VARS:
            parts = []
            j = i
            has_script = False
            while j < n:
                u = out[j]
                if u["type"] == "UNIT" or (u["type"] == "VAR" and u["text"] in UNIT_SINGLE_VARS):
                    script = None
                    if j + 1 < n and out[j + 1]["type"] in ("SUP", "SUB"):
                        script = (out[j + 1]["type"], out[j + 1]["text"])
                        has_script = True
                        j += 1
                    parts.append((u["text"], script))
                    j += 1
                    continue
                break
            if len(parts) >= 2 or has_script:
                out2.append({"type": "UNITGROUP", "text": t["text"],
                             "parts": parts,
                             "space_before": t["space_before"],
                             "start": t["start"], "end": out[j - 1]["end"]})
                i = j
                continue
        out2.append(t)
        i += 1
    return out2


def _split_top(tokens, sep):
    rows = [[]]
    depth = 0
    for tok in tokens:
        if tok["text"] in _OPENERS:
            depth += 1
        elif tok["text"] in _CLOSERS:
            depth -= 1
        if depth == 0 and tok["text"] == sep:
            rows.append([])
        else:
            rows[-1].append(tok)
    return rows


def _atom_groups(row):
    """Split a matrix row (no commas) into single-atom token groups."""
    groups = []
    i = 0
    while i < len(row):
        grp = [row[i]]
        i += 1
        if grp[0]["text"] == "-" and i < len(row):
            grp.append(row[i])
            i += 1
        if grp[0]["text"] in _OPENERS:
            depth = 1
            while i < len(row) and depth:
                grp.append(row[i])
                if row[i]["text"] in _OPENERS:
                    depth += 1
                elif row[i]["text"] in _CLOSERS:
                    depth -= 1
                i += 1
            groups.append(grp)
            continue
        if grp[0]["type"] == "FUNC" and i < len(row) and _can_start_atom(row[i]):
            grp.append(row[i])
            i += 1
        while i < len(row) and row[i]["type"] in ("SUP", "SUB"):
            grp.append(row[i])
            i += 1
        while i + 1 < len(row) and row[i]["text"] in ("^", "_"):
            grp.append(row[i])
            grp.append(row[i + 1])
            i += 2
            while i < len(row) and row[i]["type"] in ("SUP", "SUB"):
                grp.append(row[i])
                i += 1
        groups.append(grp)
    return groups


def _convert_fragment(tokens) -> str:
    if not tokens:
        return ""
    parser = _Parser(list(tokens))
    return parser.parse_all()


def _try_matrix(inner, opener):
    rows = _split_top(inner, ";")
    sep_used = ";"
    if len(rows) < 2 and opener == "[":
        rows = _split_top(inner, "|")
        sep_used = "|"
    if len(rows) < 2:
        return None
    row_entries = []
    for row in rows:
        if not row:
            return None
        if any(t["text"] == "," for t in row):
            entries = _split_top(row, ",")
        else:
            entries = _atom_groups(row)
        if any(not e for e in entries):
            return None
        row_entries.append(entries)
    counts = {len(r) for r in row_entries}
    if len(counts) != 1 or next(iter(counts)) < 2:
        return None
    tex_rows = [" & ".join(_convert_fragment(e) for e in entries)
                for entries in row_entries]
    body = r"\begin{matrix}" + r" \\ ".join(tex_rows) + r"\end{matrix}"
    if opener == "[":
        return r"\left[" + body + r"\right]"
    return r"\left(" + body + r"\right)"


def _try_cases(inner):
    rows = _split_top(inner, ";")
    if len(rows) < 2:
        return None
    if not all(any(t["text"] == "=" for t in row) for row in rows):
        return None
    tex_rows = [_convert_fragment(r) for r in rows]
    return r"\begin{cases}" + r" \\ ".join(tex_rows) + r"\end{cases}"


class _ParseFail(Exception):
    pass


class _Parser:
    def __init__(self, toks):
        self.toks = toks
        self.i = 0
        self.prev_type = "start"
        self.prev_tok_type = None
        self.last_atom_kind = None
        self._suppress = False

    def peek(self, off=0):
        j = self.i + off
        return self.toks[j] if 0 <= j < len(self.toks) else None

    def consume(self):
        tok = self.toks[self.i]
        self.i += 1
        self.prev_tok_type = tok["type"]
        txt = tok["text"]
        if txt in REL_OPS or txt in ("\u2192", "\u21d2", "\u27fa"):
            self.prev_type = "relation"
        elif txt in ("+", "-"):
            self.prev_type = "operator"
        elif txt in _OPENERS:
            self.prev_type = "open"
        elif txt == ",":
            self.prev_type = "comma"
        elif txt in ("*", "/", "\u00d7", "\u00b7", "^", "_"):
            self.prev_type = "operator"
        else:
            self.prev_type = "operand"
        return tok

    # -- top level ------------------------------------------------------
    def parse_all(self):
        if not self.toks:
            return ""
        try:
            s = self.parse_expression(set())
        except _ParseFail:
            s = ""
        guard = 0
        while self.i < len(self.toks) and guard < 10000:
            guard += 1
            start = self.i
            t = self.peek()
            if t["text"] in _CLOSERS or t["text"] in (",", ";"):
                frag = _simple_token(self.consume())
                s = (s + frag) if t["text"] in _CLOSERS else (s + frag + " ")
                continue
            try:
                frag = self.parse_expression(set())
            except _ParseFail:
                frag = _simple_token(self.consume()) if self.i < len(self.toks) else ""
            if self.i == start and self.i < len(self.toks):
                frag = _simple_token(self.consume())
            s = _join_tex(s, frag) if not (s.endswith(" ") or frag.startswith(" ")) else s + frag
        return s.strip()

    def parse_expression(self, stop):
        left = self.parse_term(stop)
        while True:
            t = self.peek()
            if t is None or t["text"] in stop or t["text"] in _CLOSERS:
                break
            if t["text"] == ";" and ";" not in stop:
                break
            if t["text"] in BINOPS:
                op = self.consume()
                right = self.parse_term(stop)
                left = left + _op_tex(op["text"]) + right
                continue
            break
        return left

    def parse_term(self, stop):
        left = self.parse_unary(stop)
        left_kind = self.last_atom_kind
        while True:
            t = self.peek()
            if t is None or t["text"] in stop or t["text"] in _CLOSERS or t["text"] == ";":
                break
            if t["text"] == "/":
                self.consume()
                den = self.parse_factor_chain(stop)
                left = r"\frac{" + left + "}{" + den + "}"
                left_kind = "frac"
                self.last_atom_kind = "frac"
                continue
            if t["text"] in ("*", "\u00d7", "\u00b7", "\u2219", "\u2022"):
                op = self.consume()
                right = self.parse_unary(stop)
                left = left + _op_tex(op["text"]) + right
                left_kind = self.last_atom_kind
                continue
            if _can_start_atom(t):
                right_tok = t
                right = self.parse_atom_with_postfix(stop)
                left = self._implicit_join(left, right, left_kind, right_tok)
                left_kind = self.last_atom_kind
                continue
            break
        return left

    def parse_factor_chain(self, stop):
        left = self.parse_unary(stop)
        left_kind = self.last_atom_kind
        while True:
            t = self.peek()
            if t is None or t["text"] in stop or t["text"] in _CLOSERS or t["text"] in (";", "/"):
                break
            if t["text"] in ("*", "\u00d7", "\u00b7", "\u2219", "\u2022"):
                op = self.consume()
                right = self.parse_unary(stop)
                left = left + _op_tex(op["text"]) + right
                left_kind = self.last_atom_kind
                continue
            if _can_start_atom(t):
                right_tok = t
                right = self.parse_atom_with_postfix(stop)
                left = self._implicit_join(left, right, left_kind, right_tok)
                left_kind = self.last_atom_kind
                continue
            break
        return left

    def _implicit_join(self, left, right, left_kind, right_tok):
        if right_tok["type"] == "NUMBER" and right_tok["space_before"] \
                and left_kind in ("number", "var", "greek"):
            return left + r"\ " + right
        return _join_tex(left, right)

    def parse_unary(self, stop):
        t = self.peek()
        if t is not None and t["text"] == "-" and "-" not in stop:
            self.consume()
            return "-" + self.parse_unary(stop)
        if t is not None and t["text"] == "+" and "+" not in stop:
            self.consume()
            return "+" + self.parse_unary(stop)
        if t is not None and t["text"] == "\u02c6":
            self.consume()
            operand = self.parse_atom_with_postfix(stop)
            if len(operand) == 1 and operand.isupper():
                return r"\angle " + operand
            return r"\hat{" + operand + "}"
        return self.parse_atom_with_postfix(stop)

    def parse_atom_with_postfix(self, stop):
        s = self.parse_atom(stop)
        kind = self.last_atom_kind
        scripted = False
        while True:
            t = self.peek()
            if t is None or t["text"] in stop:
                break
            if (kind == "group" and t["type"] == "NUMBER" and t["space_before"]
                    and t["text"].replace(" ", "").isdigit()
                    and len(t["text"].replace(" ", "")) <= 3):
                self.consume()
                s += "^{" + t["text"].replace(" ", "") + "}"
                scripted = True
                continue
            if t["type"] == "SUP":
                self.consume()
                s += "^{" + t["text"] + "}"
                scripted = True
                continue
            if t["type"] == "SUB":
                self.consume()
                s += "_{" + t["text"] + "}"
                scripted = True
                continue
            if t["text"] == "^":
                self.consume()
                s += "^{" + self.parse_script_arg(stop) + "}"
                scripted = True
                continue
            if t["text"] == "_":
                self.consume()
                s += "_{" + self.parse_script_arg(stop) + "}"
                scripted = True
                continue
            if t["text"] in ("\u2032", "'"):
                self.consume()
                s += "'"
                scripted = True
                continue
            if t["text"] == "\u2033":
                self.consume()
                s += "''"
                scripted = True
                continue
            if t["text"] == "!":
                self.consume()
                s += "!"
                scripted = True
                continue
            if t["text"] == "\u00b0":
                self.consume()
                s += r"^\circ"
                scripted = True
                continue
            if t["text"] == "%":
                self.consume()
                s += r"\%"
                scripted = True
                continue
            if kind == "set" and t["text"] == "+":
                nxt = self.peek(1)
                if nxt is None or not _can_start_atom(nxt):
                    self.consume()
                    s += "^{+}"
                    scripted = True
                    continue
            break
        if scripted:
            self.last_atom_kind = "scripted"
        return s

    def parse_script_arg(self, stop):
        t = self.peek()
        if t is None or t["text"] in stop:
            return ""
        if t["text"] == "-":
            self.consume()
            return "-" + self.parse_script_arg(stop)
        if t["text"] == "+":
            self.consume()
            return self.parse_script_arg(stop)
        if _can_start_atom(t):
            return self.parse_atom(stop)
        return _simple_token(self.consume())

    # -- lookahead helpers ---------------------------------------------
    def _try_binom(self, stop):
        t1, t2 = self.peek(), self.peek(1)
        if t1 is None or t2 is None:
            return None
        if t1["type"] not in ("NUMBER", "VAR", "GREEK") or t2["type"] not in ("NUMBER", "VAR", "GREEK"):
            return None
        pair = _binom_pair(t1, t2)
        if pair is None:
            return None
        top, bottom = pair
        self.consume()
        self.consume()
        return r"\binom{" + _var_tex(top) + "}{" + _var_tex(bottom) + "}"

    def _try_e_exponent(self, stop):
        t1 = self.peek()
        if t1 is None or t1["text"] in stop:
            return None
        if t1["text"] == "(":
            return self.parse_atom(stop)
        if t1["type"] == "NUMBER" and t1["space_before"]:
            t2 = self.peek(1)
            if t2 is not None and t2["type"] in ("VAR", "GREEK") and t2["space_before"]:
                self.consume()
                v = self.consume()
                return t1["text"].replace(" ", "") + _var_tex(v)
            return None
        if t1["text"] == "-":
            t2 = self.peek(1)
            if t2 is not None and t2["type"] == "NUMBER":
                t3 = self.peek(2)
                self.consume()
                num = self.consume()
                if t3 is not None and t3["type"] in ("VAR", "GREEK") and t3["space_before"]:
                    v = self.consume()
                    return "-" + num["text"].replace(" ", "") + _var_tex(v)
                return "-" + num["text"].replace(" ", "")
            if t2 is not None and t2["type"] in ("VAR", "GREEK"):
                self.consume()
                v = self.consume()
                return "-" + _var_tex(v)
            return None
        if t1["type"] in ("VAR", "GREEK") and t1["space_before"]:
            v = self.consume()
            return _var_tex(v)
        return None

    def _try_spaced_script(self, base_char, is_greek, prev_type, prev_tok_type, stop):
        t1 = self.peek()
        if t1 is None or not t1["space_before"] or t1["text"] in stop:
            return None
        if not is_greek and t1["type"] == "VAR" and t1["text"] == "n" \
                and base_char in SUBSCRIPT_N_LETTERS:
            self.consume()
            return "_{n}"
        if not is_greek and t1["text"] == "\u221e" and base_char in ("S", "s", "u"):
            self.consume()
            return r"_{\infty}"
        if t1["type"] != "NUMBER" or not t1["text"].replace(" ", "").isdigit():
            return None
        d_text = t1["text"].replace(" ", "")
        d = int(d_text)
        at_term_start = prev_type in ("start", "operator", "relation",
                                      "open", "comma")
        if is_greek:
            if base_char == "\u03c9" or d == 1:
                self.consume()
                return "_{" + d_text + "}"
            return None
        if base_char in ("f", "g", "e"):
            return None
        if d == 1:
            if at_term_start or (prev_tok_type == "NUMBER"
                                 and base_char in SUBSCRIPT_DIGIT_LETTERS):
                self.consume()
                return "_{1}"
            return None
        if base_char in SUBSCRIPT_DIGIT_LETTERS and at_term_start:
            self.consume()
            return "_{" + d_text + "}"
        if len(d_text) > 1:
            return None  # e.g. a bound "a 10", not a power
        if base_char in POWER_LETTERS:
            self.consume()
            return "^{" + d_text + "}"
        return None

    def _integral_limits(self, tex):
        t1, t2, t3 = self.peek(), self.peek(1), self.peek(2)

        def clean(tok):
            return tok["text"].replace(" ", "")

        def fnum(tok):
            try:
                return float(clean(tok))
            except ValueError:
                return None
        if (t1 is not None and t2 is not None and t3 is not None
                and t1["type"] == "NUMBER" and t2["type"] == "NUMBER"
                and t1["space_before"] and t2["space_before"]):
            f1, f2 = fnum(t1), fnum(t2)
            if f1 is not None and f2 is not None and f1 < f2 and _can_start_atom(t3):
                self.consume()
                self.consume()
                return tex + "_{" + clean(t1) + "}^{" + clean(t2) + "}"
        if (t1 is not None and t2 is not None and t3 is not None
                and t1["type"] == "GREEK" and t1["text"] == "\u03c0"
                and t2["type"] == "NUMBER" and t2["space_before"]
                and t3["type"] == "GREEK" and t3["text"] == "\u03c0"):
            num = clean(t2)
            self.consume()
            self.consume()
            self.consume()
            return tex + r"_{\pi}^{" + num + r"\pi}"
        return tex

    def _sum_limits(self, tex):
        t1, t2, t3, t4 = self.peek(), self.peek(1), self.peek(2), self.peek(3)
        if (t1 is not None and t2 is not None and t3 is not None and t4 is not None
                and t1["type"] == "VAR" and t2["text"] == "="
                and (t3["type"] == "NUMBER" or t3["text"] == "\u221e")
                and t1["space_before"] and _can_start_atom(t4)):
            lower = t1["text"] + "=" + (t3["text"].replace(" ", "")
                                        if t3["type"] == "NUMBER" else r"\infty")
            upper = _var_tex(t4) if t4["type"] in ("VAR", "GREEK") \
                else t4["text"].replace(" ", "") if t4["type"] == "NUMBER" \
                else _simple_token(t4)
            for _ in range(4):
                self.consume()
            return tex + "_{" + lower + "}^{" + upper + "}"
        return tex

    # -- atoms ----------------------------------------------------------
    def parse_atom(self, stop):
        t = self.peek()
        if t is None or t["text"] in stop or t["text"] in _CLOSERS \
                or t["text"] in BINOPS or t["text"] in ("*", "/"):
            raise _ParseFail()
        suppress = self._suppress
        self._suppress = False
        prev_type = self.prev_type
        prev_tok_type = self.prev_tok_type

        if t["type"] == "NUMBER":
            self.consume()
            self.last_atom_kind = "number"
            return t["text"].replace(" ", "")

        if t["type"] == "UNIT":
            self.consume()
            self.last_atom_kind = "unit"
            return r"\mathrm{" + t["text"] + "}"

        if t["type"] == "UNITGROUP":
            self.consume()
            self.last_atom_kind = "unit"
            return _unitgroup_tex(t)

        if t["type"] == "VEC":
            self.consume()
            self.last_atom_kind = "vec"
            return (r"\overrightarrow{" + t["text"] + "}" if len(t["text"]) > 1
                    else r"\vec{" + t["text"] + "}")

        if t["type"] == "ANGLE":
            self.consume()
            self.last_atom_kind = "angle"
            return r"\angle " + t["text"]

        if t["type"] == "IDENT":
            self.consume()
            self.last_atom_kind = "ident"
            return t["text"]

        if t["text"] in _OPENERS:
            return self._parse_group(stop)

        if t["text"] == "|":
            self.consume()
            inner = self.parse_expression({"|"})
            if self.peek() is not None and self.peek()["text"] == "|":
                self.consume()
            self.last_atom_kind = "group"
            return "|" + inner + "|"

        if t["type"] == "FUNC":
            return self._parse_func(stop)

        if t["text"] == "\u222b":
            self.consume()
            self.last_atom_kind = "integral"
            return self._integral_limits(r"\int")

        if t["text"] in ("\u2211", "\u03a3"):
            self.consume()
            self.last_atom_kind = "sum"
            return self._sum_limits(r"\sum")

        if t["text"] == "\u220f":
            self.consume()
            self.last_atom_kind = "sum"
            return self._sum_limits(r"\prod")

        if t["text"] == "\u03a0":
            self.consume()
            nxt = self.peek()
            self.last_atom_kind = "var"
            if nxt is not None and nxt["text"] in ("_", "^", "("):
                return r"\prod"
            return r"\Pi"

        if t["text"] == "\u221a":
            self.consume()
            nxt = self.peek()
            if nxt is not None and nxt["text"] not in stop and _can_start_atom(nxt):
                arg = self.parse_atom(stop)
                self.last_atom_kind = "func"
                return r"\sqrt{" + arg + "}"
            self.last_atom_kind = "func"
            return r"\sqrt{}"

        if t["text"] == "\u00b0":
            self.consume()
            self.last_atom_kind = "var"
            return r"^\circ"

        if t["type"] == "SYM":
            self.consume()
            self.last_atom_kind = "set" if t["text"] in SET_SYMS else "var"
            return SYMBOL_MAP.get(t["text"], t["text"])

        if t["type"] == "GREEK":
            self.consume()
            tex = "\\" + GREEK_MAP[t["text"]]
            self.last_atom_kind = "greek"
            if not suppress:
                script = self._try_spaced_script(t["text"], True, prev_type, prev_tok_type, stop)
                if script:
                    tex += script
            return tex

        if t["type"] == "VAR":
            base = t["text"]
            self.consume()
            self.last_atom_kind = "var"
            if suppress:
                return base
            if base == "d" and prev_type in (
                    "start", "operator", "relation", "open", "comma"):
                t1, t2, t3 = self.peek(), self.peek(1), self.peek(2)
                t4, t5 = self.peek(3), self.peek(4)
                if (t1 is not None and t1["type"] == "NUMBER"
                        and t1["text"].replace(" ", "").isdigit()
                        and t2 is not None and t2["type"] in ("VAR", "GREEK")
                        and t3 is not None and t3["text"] == "d"
                        and t4 is not None and t4["type"] in ("VAR", "GREEK")
                        and t5 is not None and t5["type"] == "NUMBER"
                        and t5["text"].replace(" ", "").isdigit()):
                    for _ in range(5):
                        self.consume()
                    self.last_atom_kind = "frac"
                    return (r"\frac{d^{" + t1["text"].replace(" ", "") + "}"
                            + _var_tex(t2) + r"}{d" + _var_tex(t4)
                            + "^{" + t5["text"].replace(" ", "") + "}}")
                if (t1 is not None and t1["type"] in ("VAR", "GREEK")
                        and t2 is not None and t2["text"] == "d"
                        and t3 is not None and t3["type"] in ("VAR", "GREEK")):
                    self.consume()
                    self.consume()
                    self.consume()
                    self.last_atom_kind = "frac"
                    return r"\frac{d" + _var_tex(t1) + r"}{d" + _var_tex(t3) + "}"
            if base == "C":
                binom = self._try_binom(stop)
                if binom is not None:
                    self.last_atom_kind = "binom"
                    return binom
            if base in ("f", "g", "h"):
                # prime(s) before the argument: f' ( x ), f' x -> f'(x)
                _primes = ""
                while self.peek() is not None \
                        and self.peek()["text"] in ("\u2032", "'", "\u2033") \
                        and self.peek()["text"] not in stop:
                    _primes += "''" if self.consume()["text"] == "\u2033" else "'"
                if _primes:
                    nxt = self.peek()
                    if nxt is not None and nxt["text"] == "(" and nxt["text"] not in stop:
                        grp = self.parse_atom(stop)
                        self.last_atom_kind = "funcall"
                        return base + _primes + grp
                    if nxt is not None and _can_start_atom(nxt) and nxt["space_before"] \
                            and nxt["text"] not in stop \
                            and (base in ("f", "g")
                                 or (base == "h" and nxt["type"] in ("VAR", "GREEK"))):
                        self._suppress = True
                        arg = self.parse_atom(stop)
                        self.last_atom_kind = "funcall"
                        return base + _primes + "(" + arg + ")"
                    self.last_atom_kind = "var"
                    return base + _primes
                nxt = self.peek()
                if nxt is not None and nxt["text"] == "(" and nxt["text"] not in stop:
                    grp = self.parse_atom(stop)
                    self.last_atom_kind = "funcall"
                    return base + grp
                if nxt is not None and _can_start_atom(nxt) and nxt["space_before"] \
                        and nxt["text"] not in stop \
                        and (base in ("f", "g")
                             or (base == "h" and nxt["type"] in ("VAR", "GREEK"))):
                    # composition: f g x -> f(g(x))
                    nxt2 = self.peek(1)
                    if (nxt["type"] == "VAR" and nxt["text"] in ("f", "g", "h")
                            and nxt2 is not None and _can_start_atom(nxt2)
                            and nxt2["space_before"] and nxt2["text"] not in stop):
                        self.consume()
                        if nxt2["text"] == "(":
                            inner = self.parse_atom(stop)
                            arg = nxt["text"] + inner
                        else:
                            self._suppress = True
                            inner = self.parse_atom(stop)
                            arg = nxt["text"] + "(" + inner + ")"
                        self.last_atom_kind = "funcall"
                        return base + "(" + arg + ")"
                    self._suppress = True
                    arg = self.parse_atom(stop)
                    self.last_atom_kind = "funcall"
                    return base + "(" + arg + ")"
            if base in ("P", "E"):
                t1, t2, t3 = self.peek(), self.peek(1), self.peek(2)
                t4 = self.peek(3)
                if (t1 is not None and t2 is not None and t3 is not None
                        and t1["type"] == "VAR" and t2["text"] in REL_OPS
                        and _can_start_atom(t3)
                        and not (t4 is not None and t4["type"] == "NUMBER"
                                 and t4["space_before"])):
                    self.consume()
                    op = self.consume()
                    self._suppress = True
                    arg = self.parse_atom(stop)
                    self.last_atom_kind = "funcall"
                    return base + "(" + t1["text"] + _op_tex(op["text"]).strip() + arg + ")"
                if (t1 is not None and t1["type"] == "VAR" and t1["space_before"]
                        and (t2 is None or t2["text"] in stop or t2["text"] in BINOPS
                             or t2["text"] in _CLOSERS or t2["text"] in (",", ";"))):
                    self.consume()
                    self.last_atom_kind = "funcall"
                    return base + "(" + t1["text"] + ")"
            if base == "e":
                exp = self._try_e_exponent(stop)
                if exp is not None:
                    return "e^{" + exp + "}"
            # unit sequence starting here (e.g. s<SUP> after a value)
            nxt = self.peek()
            if (base in UNIT_SINGLE_VARS and nxt is not None
                    and nxt["type"] in ("SUP", "SUB")
                    and prev_type == "operand"):
                parts = []
                first_script = (nxt["type"], nxt["text"])
                parts.append((base, first_script))
                self.consume()
                while True:
                    u = self.peek()
                    if u is not None and (u["type"] == "UNIT"
                                          or (u["type"] == "VAR" and u["text"] in UNIT_SINGLE_VARS)):
                        self.consume()
                        script = None
                        u2 = self.peek()
                        if u2 is not None and u2["type"] in ("SUP", "SUB"):
                            script = (u2["type"], u2["text"])
                            self.consume()
                        parts.append((u["text"], script))
                        continue
                    break
                self.last_atom_kind = "unit"
                return _unitgroup_tex({"type": "UNITGROUP", "text": base, "parts": parts})
            script = self._try_spaced_script(base, False, prev_type, prev_tok_type, stop)
            if script:
                return base + script
            return base

        raise _ParseFail()

    def _parse_func(self, stop):
        t = self.consume()
        name = t["text"].lower()
        self.last_atom_kind = "func"
        if name == "sqrt":
            nxt = self.peek()
            if nxt is not None and nxt["text"] not in stop and _can_start_atom(nxt):
                arg = self.parse_atom(stop)
                return r"\sqrt{" + arg + "}"
            return r"\sqrt{}"
        tex = FUNC_TEX.get(name, "\\" + name)
        # power on the function itself: \sin^{2} x (explicit ^ or unicode sup)
        nxt = self.peek()
        if nxt is not None and nxt["type"] == "SUP":
            self.consume()
            tex += "^{" + nxt["text"] + "}"
        elif nxt is not None and nxt["text"] == "^":
            self.consume()
            tex += "^{" + self.parse_script_arg(stop) + "}"
        # log base: \log_{8} 27 (spaced)
        if name == "log":
            t1, t2 = self.peek(), self.peek(1)
            if (t1 is not None and t2 is not None and _can_start_atom(t1)
                    and _can_start_atom(t2) and t1["text"] != "("):
                base_arg = self.parse_atom(stop)
                tex += "_{" + base_arg + "}"
        nxt = self.peek()
        if nxt is not None and nxt["text"] == "(" and nxt["text"] not in stop:
            grp = self.parse_atom(stop)
            tex = _join_tex(tex, grp)
        elif nxt is not None and _can_start_atom(nxt) and nxt["text"] not in stop:
            arg = self.parse_atom_with_postfix(stop)
            if arg and not arg.startswith("\\") and not arg.startswith("("):
                tex = tex + " " + arg
            else:
                tex = _join_tex(tex, arg)
        return tex

    def _parse_group(self, stop):
        opener_tok = self.consume()
        opener = opener_tok["text"]
        closer = {"(": ")", "[": "]", "{": "}"}[opener]
        start = self.i
        depth = 1
        match = None
        for idx in range(start, len(self.toks)):
            txt = self.toks[idx]["text"]
            if txt in _OPENERS:
                depth += 1
            elif txt in _CLOSERS:
                depth -= 1
                if depth == 0:
                    match = idx
                    break
        inner_end = match if match is not None else len(self.toks)
        inner = self.toks[start:inner_end]
        if opener in "[(":
            mat = _try_matrix(inner, opener)
            if mat is not None:
                self.i = inner_end + (1 if match is not None else 0)
                self.last_atom_kind = "group"
                return mat
        if opener == "{":
            cases = _try_cases(inner)
            if cases is not None:
                self.i = inner_end + (1 if match is not None else 0)
                self.last_atom_kind = "group"
                return cases
        if not inner:
            inner_tex = ""
        else:
            inner_tex = self.parse_expression({closer})
            # consume any leftover inner tokens literally
            while self.i < inner_end:
                inner_tex = _join_tex(inner_tex, _simple_token(self.consume()))
        matched_closer = closer
        if self.peek() is not None and self.peek()["text"] in _CLOSERS:
            matched_closer = self.peek()["text"]
            self.consume()
        elif match is not None and self.i < match:
            matched_closer = self.toks[match]["text"]
            self.i = match + 1
        self.last_atom_kind = "group"
        open_tex = r"\{" if opener == "{" else opener
        close_tex = r"\}" if matched_closer == "}" else matched_closer
        return open_tex + inner_tex + close_tex


def _braces_balanced(s: str) -> bool:
    depth = 0
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth < 0:
                return False
        i += 1
    return depth == 0


def _convert_tokens(seq) -> str:
    toks = _preprocess(list(seq))
    parser = _Parser(toks)
    try:
        result = parser.parse_all()
    except Exception:
        result = None
    if result is None or not _braces_balanced(result):
        # linear fallback: every token rendered simply, still balanced
        parts = []
        for tok in toks:
            frag = _simple_token(tok)
            if tok["text"] in BINOPS:
                parts.append(" " + frag.strip() + " ")
            else:
                parts.append(frag)
        result = "".join(parts).strip()
        result = re.sub(r" {2,}", " ", result)
    return result


# ---------------------------------------------------------------------------
# Line / text drivers
# ---------------------------------------------------------------------------


def _texify_line(line: str):
    view = "".join(_view_char(c) for c in line)
    toks = _tokenize(view)
    out = []
    last = 0
    segs = 0
    i = 0
    while i < len(toks):
        if not _is_startable(toks, i):
            i += 1
            continue
        end_idx, seq = _extend(toks, i)
        if not seq:
            i += 1
            continue
        if _qualify(seq, view) or _weak_single(seq, view):
            converted = _convert_tokens(seq)
            if converted.strip() and _braces_balanced(converted):
                out.append(line[last:seq[0]["start"]])
                out.append(r"\(" + converted + r"\)")
                last = seq[-1]["end"]
                segs += 1
                i = end_idx
                continue
        i += 1
    out.append(line[last:])
    return "".join(out), segs


_PROTECTED_RE = re.compile(
    r"\\\([\s\S]*?\\\)"
    r"|\\\[[\s\S]*?\\\]"
    r"|\$\$[\s\S]*?\$\$"
    r"|\$(?=[^\n$]*[\\^_{}])[^\n$]*?\$"
)


def _fix_stray_delimiters(text: str) -> str:
    """Neutralise pre-existing stray ``\\(`` / ``\\)`` artifacts.

    A handful of source fields contain orphan ``\\)`` glyphs (garbled
    extraction).  Paired spans (generated here or protected originals)
    are left untouched; an orphan closer loses its backslash (the ``)``
    glyph is kept) and an orphan opener likewise, so the output never
    contains unbalanced ``\\(`` delimiters.
    """
    out = []
    stack = []  # indices in out of currently open "\(" pieces
    i = 0
    while i < len(text):
        if text.startswith("\\(", i):
            stack.append(len(out))
            out.append("\\(")
            i += 2
        elif text.startswith("\\)", i):
            if stack:
                stack.pop()
                out.append("\\)")
            else:
                out.append(")")
            i += 2
        else:
            out.append(text[i])
            i += 1
    for idx in stack:
        out[idx] = "("
    return "".join(out)


def _try_token_run(run):
    """Join single-token lines into one span if the sequence qualifies.

    Returns (converted, consumed_count) or None.
    """
    seq = []
    pos = 0
    for idx, tok in enumerate(run):
        nt = dict(tok)
        nt["space_before"] = idx > 0
        nt["start"] = pos
        pos += len(tok["text"]) + 1
        nt["end"] = pos - 1
        seq.append(nt)
    joined = " ".join(t["text"] for t in seq)
    if len(joined) > 260:
        return None
    consumed = len(seq)
    while seq and seq[-1]["text"] in _TRAILING and not (
            seq[-1]["text"] == "+" and len(seq) >= 2
            and seq[-2]["text"] in SET_SYMS):
        seq.pop()
        consumed -= 1
    while seq and seq[-1]["text"] in _CLOSERS:
        opener = {")": "(", "]": "[", "}": "{"}[seq[-1]["text"]]
        if sum(1 for t in seq if t["text"] == opener) == 0:
            seq.pop()
            consumed -= 1
        else:
            break
    if len(seq) < 3:
        return None
    if seq[0]["text"] in _OPENERS:
        closer = {"(": ")", "[": "]", "{": "}"}[seq[0]["text"]]
        if sum(1 for t in seq if t["text"] == closer) == 0:
            return None
    if not _qualify(seq, joined):
        return None
    # Guards against column-wise stacked layouts (repeated glyphs,
    # empty groups, doubled operators/commands): their linearised
    # order is scrambled, so leave them to per-line fragments.
    streak = 1
    for a, b in zip(run, run[1:]):
        if a["type"] == b["type"] and a["text"] == b["text"]:
            streak += 1
            if streak >= 3:
                return None
        else:
            streak = 1
    converted = _convert_tokens(seq)
    if not converted.strip() or not _braces_balanced(converted):
        return None
    if "()" in converted or "++" in converted or "--" in converted:
        return None
    if re.search(r"(\\[A-Za-z]+)\1", converted):
        return None
    return converted, consumed


def _texify_lines(lines):
    views = ["".join(_view_char(c) for c in ln) for ln in lines]
    toks_per_line = [_tokenize(v) for v in views]
    out = []
    total = 0
    i = 0
    while i < len(lines):
        run = []
        j = i
        while j < len(lines) and len(toks_per_line[j]) == 1 \
                and toks_per_line[j][0]["type"] not in ("WORD", "OTHER", "MARK"):
            run.append(toks_per_line[j][0])
            j += 1
        if len(run) >= 3:
            tried = _try_token_run(run)
            if tried is not None:
                converted, consumed = tried
                out.append(r"\(" + converted + r"\)")
                total += 1
                i += consumed
                continue
        new_line, c = _texify_line(lines[i])
        out.append(new_line)
        total += c
        i += 1
    return "\n".join(out), total


def _texify_once(text: str):
    parts = []
    total = 0
    last = 0
    for m in _PROTECTED_RE.finditer(text):
        chunk = text[last:m.start()]
        new_chunk, c = _texify_lines(chunk.split("\n"))
        parts.append(new_chunk)
        total += c
        parts.append(m.group())
        last = m.end()
    chunk = text[last:]
    new_chunk, c = _texify_lines(chunk.split("\n"))
    parts.append(new_chunk)
    total += c
    return _fix_stray_delimiters("".join(parts)), total


def _texify_with_count(text: str):
    """Texify to a fixed point (bounded), returning (text, new_segments).

    One pass can occasionally expose a further span adjacent to a
    newly created one (e.g. a continuation on following single-token
    lines, or a weak variable next to a new span).  Iterating until
    stable makes ``texify`` idempotent; wrapped spans from earlier
    passes are protected, so the segment count is monotonic.
    """
    total = 0
    cur = text
    for _ in range(6):
        new_text, c = _texify_once(cur)
        total += c
        if new_text == cur:
            break
        cur = new_text
    return cur, total


def texify(text):
    """Return *text* with math spans wrapped in ``\\( ... \\)`` TeX.

    Prose outside recognised math spans is preserved byte-for-byte.
    Already-texified spans are left untouched.  ``None`` passes through.
    """
    if text is None:
        return None
    if not isinstance(text, str):
        text = str(text)
    new_text, _ = _texify_with_count(text)
    return new_text


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _record_texts(rec):
    stem = rec.get("stem_text") or ""
    parts = rec.get("parts") or []
    ms = rec.get("markscheme") or {}
    ms_parts = ms.get("parts") if isinstance(ms, dict) else {}
    if not isinstance(ms_parts, dict):
        ms_parts = {}
    return stem, parts, ms_parts


def main(argv=None) -> int:
    root = Path(__file__).resolve().parents[3]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", default=str(root / "data/master/questions.jsonl"))
    ap.add_argument("--output", default=str(root / "data/texify/maths.jsonl"))
    ap.add_argument("--max-records", type=int, default=None,
                    help="debug: only examine the first N maths records")
    args = ap.parse_args(argv)

    in_path = Path(args.input)
    out_path = Path(args.output)
    if not in_path.exists():
        ap.error(f"input not found: {in_path}")

    examined = changed = unchanged = 0
    segments = 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with in_path.open(encoding="utf-8") as fin, \
            out_path.open("w", encoding="utf-8") as fout:
        for line in fin:
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("subject") not in MATHS_SUBJECTS:
                continue
            if args.max_records is not None and examined >= args.max_records:
                break
            examined += 1
            stem, parts, ms_parts = _record_texts(rec)
            new_stem, c = _texify_with_count(stem)
            segments += c
            is_changed = new_stem != stem
            new_parts = []
            for p in parts:
                ptext = p.get("text") or ""
                ntext, c = _texify_with_count(ptext)
                segments += c
                if ntext != ptext:
                    is_changed = True
                new_parts.append({"label": p.get("label"), "text": ntext})
            new_ms = {}
            for label, mtext in ms_parts.items():
                mtext = mtext or ""
                ntext, c = _texify_with_count(mtext)
                segments += c
                if ntext != mtext:
                    is_changed = True
                new_ms[label] = ntext
            if is_changed:
                changed += 1
                out_rec = {
                    "id": rec.get("id"),
                    "stem": new_stem,
                    "parts": new_parts,
                    "markscheme": {"parts": new_ms},
                }
                fout.write(json.dumps(out_rec, ensure_ascii=False) + "\n")
            else:
                unchanged += 1

    stats = {
        "examined": examined,
        "changed": changed,
        "unchanged": unchanged,
        "segments_wrapped": segments,
        "avg_segments_per_changed_record": (
            round(segments / changed, 2) if changed else 0),
        "avg_segments_per_examined_record": (
            round(segments / examined, 2) if examined else 0),
    }
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
