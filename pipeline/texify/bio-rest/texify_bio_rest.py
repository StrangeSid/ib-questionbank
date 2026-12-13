#!/usr/bin/env python3
"""Conservative LaTeX texifier for Biology + remaining subjects (bio-rest lane).

Wraps quantitative spans in ``\\( ... \\)`` (KaTeX-style inline math):
unicode sub/superscripts -> TeX, chemical formulae -> ``\\mathrm{...}``,
worked % -change / arithmetic calc lines -> ``\\frac`` / ``\\times`` etc.
Everything else is preserved as-is.

Subjects handled (slugs used for output filenames):
    biology, cs, ess, geography, history, dt, digital-society, sports

Design notes (conservative pass, see SUMMARY.md in this directory):
  * Protected spans are never re-processed: existing ``$...$`` / ``\\(...\\)``,
    HTML tags, <smiles> blocks, markdown links/images, URLs, fenced and
    inline code.
  * Biology gets the full treatment: generic element-parsed chemical formulae
    (compact ASCII + spaced OCR forms + unicode sub/superscripts), charges,
    Hardy-Weinberg, pH inequalities, stats notation, mol dm-3 style units,
    degree/micro/superscript units adjacent to values.
  * CS gets ONLY pure-math spans: complexity O(...) isolated in prose,
    binary/hex subscripts, arithmetic/power workings.  Code is untouched.
  * ESS/Geo/DT/Digital Society/Sports/History: worked-calc idioms only
    (% change with x100, numeric x/div chains with "=", fractions/units on
    lines that are visibly workings).  Plain prose numbers/%/dates untouched.
  * Plain-text species without digits (ATP, ADP, NADH, NaCl) stay text.

Public API:
    texify(text, subject=None, context=None) -> str

    subject: slug ("biology", "cs", ...) or full master subject name, or None
             (None = Biology-like generic treatment).
    context: "stem" | "part" | "markscheme" | None (None = strict/stem-like).

CLI:
    python3 texify_bio_rest.py [--master PATH] [--out-dir PATH] [--dry-run]

    Reads data/master/questions.jsonl, writes changed-only records
    {id, stem, parts, markscheme} to data/texify/<slug>.jsonl per subject
    present in master.  `stem` is texified `stem_text`; `parts` keeps the
    master part dicts with texified `text`; `markscheme` keeps the master
    structure (dict with `parts` mapping, or string) with texified values.
    Prints a JSON summary (per-subject totals/changed) to stdout.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# --------------------------------------------------------------------------
# Subject configuration
# --------------------------------------------------------------------------

SUBJECT_SLUGS = [
    "biology", "cs", "ess", "geography", "history", "dt",
    "digital-society", "sports",
]

_FULL_NAME_TO_SLUG = {
    "biology": "biology",
    "computer science": "cs",
    "environmental systems and societies": "ess",
    "environmental systems & societies": "ess",
    "geography": "geography",
    "history": "history",
    "design technology": "dt",
    "digital society": "digital-society",
    "sports exercise health science": "sports",
    "sports, exercise and health science": "sports",
    "sports exercise and health science": "sports",
}


def _slugify_subject(subject):
    if subject is None:
        return None
    s = str(subject).strip().lower()
    if s in SUBJECT_SLUGS:
        return s
    if s in _FULL_NAME_TO_SLUG:
        return _FULL_NAME_TO_SLUG[s]
    return s  # unknown subject: treated like strict generic below


class _Cfg:
    __slots__ = ("slug", "chem_mode", "units", "mol_dm", "unicode_species",
                 "hw", "stats", "complexity", "binary", "plain_units")

    def __init__(self, slug):
        self.slug = slug
        if slug in ("biology", "ess", "sports", "geography"):
            self.chem_mode = "generic"
        elif slug in ("dt", "digital-society"):
            self.chem_mode = "whitelist"
        else:  # cs, history, unknown-with-no-chem, None handled by caller
            self.chem_mode = None
        self.units = slug in ("biology", "ess", "geography", "dt", "sports")
        self.mol_dm = slug in ("biology", "ess", "sports")
        self.unicode_species = slug in (
            "biology", "ess", "geography", "dt", "sports")
        self.hw = slug in ("biology", "ess")
        self.stats = slug in ("biology", "ess", "geography", "sports")
        self.complexity = slug in ("cs", "digital-society")
        self.binary = slug in ("cs", "digital-society")
        self.plain_units = slug in (
            "biology", "ess", "geography", "dt", "sports")


# --------------------------------------------------------------------------
# Unicode sub/super scripts
# --------------------------------------------------------------------------

SUB_MAP = {
    "\u2080": "0", "\u2081": "1", "\u2082": "2", "\u2083": "3",
    "\u2084": "4", "\u2085": "5", "\u2086": "6", "\u2087": "7",
    "\u2088": "8", "\u2089": "9", "\u2090": "a", "\u2091": "e",
    "\u2095": "h", "\u1d62": "i", "\u2c7c": "j", "\u2096": "k",
    "\u2097": "l", "\u2098": "m", "\u2099": "n", "\u2092": "o",
    "\u209a": "p", "\u1d63": "r", "\u209b": "s", "\u209c": "t",
    "\u2093": "x", "\u2094": "\u0259", "\u208a": "+", "\u208b": "-",
    "\u208c": "=", "\u208d": "(", "\u208e": ")",
}
SUP_MAP = {
    "\u2070": "0", "\u00b9": "1", "\u00b2": "2", "\u00b3": "3",
    "\u2074": "4", "\u2075": "5", "\u2076": "6", "\u2077": "7",
    "\u2078": "8", "\u2079": "9", "\u207a": "+", "\u207b": "-",
    "\u207c": "=", "\u207d": "(", "\u207e": ")",
    "\u207f": "n", "\u2071": "i",
}
_SUB_CHARS = "".join(SUB_MAP)
_SUP_CHARS = "".join(SUP_MAP)
SUB_CLASS = "[" + "".join(re.escape(c) for c in _SUB_CHARS) + "]"
SUP_CLASS = "[" + "".join(re.escape(c) for c in _SUP_CHARS) + "]"
SUBSUP_CLASS = "[" + "".join(re.escape(c) for c in (_SUB_CHARS + _SUP_CHARS)) + "]"


def _map_run(run, table):
    return "".join(table.get(c, c) for c in run)


# --------------------------------------------------------------------------
# Chemical formula parsing / conversion
# --------------------------------------------------------------------------

ELEMENTS = {
    "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg",
    "Al", "Si", "P", "S", "Cl", "Ar", "K", "Ca", "Sc", "Ti", "V", "Cr",
    "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga", "Ge", "As", "Se", "Br",
    "Kr", "Rb", "Sr", "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd",
    "Ag", "Cd", "In", "Sn", "Sb", "Te", "I", "Xe", "Cs", "Ba", "La",
    "Pt", "Au", "Hg", "Pb", "Bi", "U",
}
_DIATOMIC = {"H", "N", "O", "Cl", "Br", "I"}  # F excluded: F1/F2 = generations in Bio
_SPACED_OK_ELEMENTS = {
    "H", "B", "C", "N", "O", "F", "Na", "Mg", "Al", "Si", "P", "S",
    "Cl", "K", "Ca", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn",
    "Se", "Br", "I",
}
_WHITELIST_FORMULAS = {
    "H2O", "CO2", "CH4", "O2", "N2", "H2", "Cl2", "Br2", "I2", "F2",
    "C6H12O6", "H2O2", "SO2", "NO2", "CO", "O3",
}
_SPECIAL_FORMULA_TEX = {
    "FADH2": r"\mathrm{FADH_2}",
    "NADH2": r"\mathrm{NADH_2}",
    "VO2max": r"\mathrm{VO_2max}",
    "VO2": r"\mathrm{VO_2}",
    "G3P": None,  # explicit deny marker handled by caller (identifier)
}
_DENY_FORMULAS = {
    "G3P", "B12", "H1N1", "H5N1", "H3N2", "H7N9", "H9N2", "F1", "F2",
    "CC0",
}
_VIRUS_RE = re.compile(r"^[A-Z]\d[A-Z]\d+$")


def _parse_formula(token, allowed=None):
    """Parse token into [(element, count_str_or_None), ...] or None.

    Requires at least one explicit count; single-element formulas only for
    diatomics (H2, O2, ...).  Counts of 0 / with leading zero are rejected
    (they are licence/version tokens like CC0, never chemistry)."""
    if not token or len(token) > 14:
        return None
    if token in _DENY_FORMULAS or _VIRUS_RE.match(token):
        return None
    if re.fullmatch(r"CC(BY)?\d*", token) or re.fullmatch(r"SPF\d*", token) \
            or re.fullmatch(r"PS\d+", token):  # PS1/PS2 = photosystems
        return None
    allowed = allowed or ELEMENTS
    parts = []
    i, n = 0, len(token)
    has_digit = False
    while i < n:
        if not token[i].isupper():
            return None
        two = token[i:i + 2]
        if len(two) == 2 and two in allowed:
            el, i = two, i + 2
        elif token[i] in allowed:
            el, i = token[i], i + 1
        else:
            return None
        j = i
        while j < n and token[j].isdigit():
            j += 1
        count = token[i:j] or None
        if count:
            if count.startswith("0") or int(count) > 60:
                return None
            has_digit = True
        parts.append((el, count))
        i = j
    if not has_digit or not parts:
        return None
    # explicit subscripts of 1 everywhere are identifiers (PS1, H1...),
    # never chemistry (convention omits 1)
    counts = [c for _e, c in parts if c]
    if counts and all(c == "1" for c in counts):
        return None
    if len(parts) == 1 and parts[0][0] not in _DIATOMIC:
        return None
    return parts


def _formula_tex(token, parts=None, allowed=None):
    if token in _SPECIAL_FORMULA_TEX and _SPECIAL_FORMULA_TEX[token]:
        return _SPECIAL_FORMULA_TEX[token]
    if parts is None:
        parts = _parse_formula(token, allowed=allowed)
    if parts is None:
        return None
    inner = "".join(
        el + (("_{%s}" % cnt) if cnt else "") for el, cnt in parts)
    return r"\mathrm{%s}" % inner


_ION_ALPHA = {
    "H", "Na", "K", "Ca", "Mg", "Fe", "Cl", "Zn", "Cu", "Mn", "Al",
    "OH", "Cr",
}

# --------------------------------------------------------------------------
# Placeholder store for protected / already-wrapped spans
# --------------------------------------------------------------------------

_PH_OPEN = "\ue000"
_PH_CLOSE = "\ue001"
_PLACEHOLDER_RE = re.compile(_PH_OPEN + r"(\d+)" + _PH_CLOSE)


class _Store:
    def __init__(self):
        self.items = []  # list of (kind, payload)  kind: raw|math|formula

    def add(self, kind, payload):
        idx = len(self.items)
        self.items.append((kind, payload))
        return "%s%d%s" % (_PH_OPEN, idx, _PH_CLOSE)

    def get(self, idx):
        return self.items[idx]


# --------------------------------------------------------------------------
# Protection of pre-existing spans
# --------------------------------------------------------------------------

_PROTECT_RE = re.compile(
    r"(?P<fence>```[\s\S]*?```)"
    r"|(?P<smiles><smiles>[\s\S]*?</smiles>)"
    r"|(?P<code>`[^`\n]+`)"
    r"|(?P<paren_tex>\\\([\s\S]{1,400}?\\\))"
    r"|(?P<disp_tex>\$\$[\s\S]{1,400}?\$\$)"
    r"|(?P<dol_tex>\$[^\$]{1,200}?\$)"
    r"|(?P<mdlink>!?\[[^\]]*\]\([^)\s]+(?:\s+\"[^\"]*\")?\))"
    r"|(?P<url>https?://[^\s)\]]+)"
    r"|(?P<tag><[A-Za-z/!][^>\n]*>)",
    re.IGNORECASE,
)


def _protect(text, store):
    def repl(m):
        kind = m.lastgroup
        if kind == "dol_tex":
            content = m.group(0)[1:-1]
            # Broadly protect $-spans (this corpus uses them for TeX).
            # Currency pairs accidentally protected are simply left
            # unchanged, which is the conservative outcome anyway.
            if "\n\n" in content:
                return m.group(0)
        return store.add("raw", m.group(0))

    return _PROTECT_RE.sub(repl, text)


def _restore(text, store):
    def repl(m):
        try:
            kind, payload = store.get(int(m.group(1)))
        except Exception:
            return m.group(0)
        if kind == "raw":
            return payload
        return r"\(" + payload + r"\)"

    return _PLACEHOLDER_RE.sub(repl, text)


def _wrap(store, interior, kind="math"):
    return store.add(kind, interior)


# --------------------------------------------------------------------------
# Shared regex fragments
# --------------------------------------------------------------------------

NUM = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
VAL = r"(?:-?\d+(?:\.\d+)?(?:\s*[\u2013\u2014\-]\s*-?\d+(?:\.\d+)?)?)"
VAL10 = r"(?:\d{1,3}(?:[\s\u00a0]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
SUB_OP = r"[\u2212\-]"


def _clean_num(s):
    return s.replace(" ", "").replace("\u00a0", "").replace(",", "")


def _clean_val(s):
    s = s.strip()
    s = re.sub(r"[\u2013\u2014\u2212]", "-", s)
    s = re.sub(r"\s+", " ", s)
    return s


def _line_around(text, start, end):
    lo = text.rfind("\n", 0, start) + 1
    hi = text.find("\n", end)
    if hi == -1:
        hi = len(text)
    return text[lo:hi]


def _window_around(text, start, end, width=80):
    return text[max(0, start - width):start] + text[end:end + width]


def _preceded_by_spaced_decimal(text, start):
    """OCR '106 . 5 x 365': a match starting at '5' is mid-number."""
    prefix = text[max(0, start - 6):start]
    return bool(re.search(r"\d\s*[.,]\s*$", prefix))


def _approx(computed, stated, tol_abs=1.05, tol_rel=0.035):
    try:
        c, s = float(computed), float(stated)
    except Exception:
        return False
    return abs(c - s) <= max(tol_abs, tol_rel * abs(s))


# --------------------------------------------------------------------------
# Stage: Hardy-Weinberg
# --------------------------------------------------------------------------

_HW_EQ_RE = re.compile(
    r"(?<![A-Za-z0-9])p\s*(?:2|\u00b2)\s*\+\s*2\s*p\s*q\s*\+\s*q\s*"
    r"(?:2|\u00b2)\s*=\s*1(?![\d.])")
_HW_TERM_RE = re.compile(
    r"(?<![A-Za-z0-9])2pq\s*(?:\u00d7|x|\*)\s*"
    r"([A-Za-z]|\d+(?:\.\d+)?)"
    r"((?:\s*(?:\u00d7|x|\*)\s*\d+(?:\.\d+)?)*)"
    r"\s*=\s*(\d+(?:\.\d+)?(?:\s*(?:\u00d7|x|\*)\s*\d+(?:\.\d+)?)*"
    r"(?:\s*=\s*\d+(?:\.\d+)?)?)(?![\d.])")


def _stage_hw(text, store):
    text = _HW_EQ_RE.sub(
        lambda m: _wrap(store, r"p^2 + 2pq + q^2 = 1"), text)

    def repl(m):
        whole = m.group(0)
        if len(whole) > 120:
            return whole
        conv = (whole.replace("\u00d7", r" \times ")
                .replace("x", r" \times ").replace("*", r" \times "))
        conv = conv.replace("=", " = ")
        conv = re.sub(r"\s+", " ", conv).strip()
        return _wrap(store, conv)

    text = _HW_TERM_RE.sub(repl, text)
    return text


# --------------------------------------------------------------------------
# Stage: pH inequalities, statistics notation
# --------------------------------------------------------------------------

_PH_INEQ_RE = re.compile(
    r"(?<![A-Za-z])pH\s*([<>\u2264\u2265]=?)\s*(-?\d+(?:\.\d+)?)")
_PVAL_RE = re.compile(
    r"(?<![A-Za-z0-9_])p\s*([<>\u2264\u2265]=?|=)\s*(0\.\d+)(?![\d])")
_CHI_EQ_RE = re.compile(
    r"\u03c7\s*(?:\u00b2|2)(?!\d)\s*=\s*(" + NUM + r")")
_CHI_RE = re.compile(r"\u03c7\s*(?:\u00b2|2)(?!\d)")
_SD_EQ_RE = re.compile(r"(?<![A-Za-z0-9_])(SD)\s*=\s*(-?" + NUM + r")")
_GREEK_EQ_RE = re.compile(
    r"(?<![A-Za-z\u00b5\u03bc])([\u03bc\u03c3\u03b8\u03bb])\s*=\s*"
    r"(-?" + NUM + r")")
_XBAR_RE = re.compile(r"(?<![A-Za-z])x[\u0304\u0305]")
_GREEK_TEX = {
    "\u03bc": r"\mu", "\u03c3": r"\sigma", "\u03b8": r"\theta",
    "\u03bb": r"\lambda",
}
_OP_TEX = {"<": "<", ">": ">", "\u2264": r"\le", "\u2265": r"\ge"}


def _stage_stats(text, store, cfg):
    if not cfg.stats:
        return text

    def op_tex(op):
        if op.startswith("\u2264"):
            return r"\le" + ("=" if op.endswith("=") else "")
        if op.startswith("\u2265"):
            return r"\ge" + ("=" if op.endswith("=") else "")
        return op

    text = _PH_INEQ_RE.sub(
        lambda m: _wrap(store, r"\mathrm{pH} %s %s" % (op_tex(m.group(1)), m.group(2))),
        text)
    text = _PVAL_RE.sub(
        lambda m: _wrap(store, "p %s %s" % (op_tex(m.group(1)), m.group(2))),
        text)
    text = _CHI_EQ_RE.sub(
        lambda m: _wrap(store, r"\chi^2 = %s" % m.group(1)), text)
    text = _CHI_RE.sub(lambda m: _wrap(store, r"\chi^2"), text)
    text = _SD_EQ_RE.sub(
        lambda m: _wrap(store, r"\mathrm{SD} = %s" % m.group(2)), text)
    text = _GREEK_EQ_RE.sub(
        lambda m: _wrap(store, "%s = %s" % (_GREEK_TEX.get(m.group(1), m.group(1)), m.group(2))),
        text)
    text = _XBAR_RE.sub(lambda m: _wrap(store, r"\bar{x}"), text)
    return text


# --------------------------------------------------------------------------
# Stage: CS complexity + binary/hex subscripts
# --------------------------------------------------------------------------

_CPLX_LOG_RE = re.compile(r"\bO\s*log\s*\(\s*n\s*\)")
_CPLX_RE = re.compile(r"\bO\s*\(\s*([^()\[\]]{1,40}?)\s*\)")
_BIN_UNI_RE = re.compile(r"(?<![A-Za-z0-9_])([01]{2,})\s*\u2082(?![0-9])")
_BIN_ASCII_RE = re.compile(r"(?<![A-Za-z0-9_])([01]{3,})_2(?![0-9])")
_HEX_UNI_RE = re.compile(r"(?<![A-Za-z0-9_])([0-9A-Fa-f]{2,})\s*\u2081\u2086(?![0-9])")


def _cplx_tex(content):
    c = " ".join(content.split())
    if "n" not in c:
        return None
    if re.search(r"[^nlog0123456789^+\-\s]", c):
        return None
    c = c.replace("log", r"\log ")
    c = re.sub(r"\s+", " ", c).strip()
    c = re.sub(r"\\\s+", r"\\ ", c)  # keep single space after \log
    c = re.sub(r"\^(-?\d+)", r"^{\1}", c)
    c = re.sub(r"\^([A-Za-z])", r"^{\1}", c)
    return "O(%s)" % c


def _stage_cs(text, store, cfg):
    if cfg.complexity:
        text = _CPLX_LOG_RE.sub(lambda m: _wrap(store, r"O(\log n)"), text)

        def repl(m):
            tex = _cplx_tex(m.group(1))
            return _wrap(store, tex) if tex else m.group(0)

        text = _CPLX_RE.sub(repl, text)
    if cfg.binary:
        text = _BIN_UNI_RE.sub(
            lambda m: _wrap(store, "%s_2" % m.group(1)), text)
        text = _BIN_ASCII_RE.sub(
            lambda m: _wrap(store, "%s_2" % m.group(1)), text)
        text = _HEX_UNI_RE.sub(
            lambda m: _wrap(store, "%s_{16}" % m.group(1)), text)
    return text


# --------------------------------------------------------------------------
# Stage: x10 powers (caret, unicode superscript, OCR-flattened)
# --------------------------------------------------------------------------

def _stage_x10(text, store):
    # caret with value: 10000 x 10^12  (multiplication sign)
    pat = re.compile(r"(?<![\d.])(" + VAL10 + r")\s*\u00d7\s*10\s*\^\s*(-?\d+)(?![\d])")
    text = pat.sub(
        lambda m: _wrap(store, "%s \\times 10^{%s}" % (_clean_num(m.group(1)), m.group(2))),
        text)
    # caret standalone
    pat = re.compile(r"(?<![\d.\u00d7])10\s*\^\s*(-?\d+)(?![\d])")
    text = pat.sub(lambda m: _wrap(store, "10^{%s}" % m.group(1)), text)
    # unicode superscript with value
    pat = re.compile(
        r"(?<![\d.])(" + VAL10 + r")\s*\u00d7\s*10(" + SUP_CLASS + r"+)")
    def uni_val(m):
        exp = _map_run(m.group(2), SUP_MAP)
        if not re.fullmatch(r"-?\d+", exp):
            return m.group(0)
        return _wrap(store, "%s \\times 10^{%s}" % (_clean_num(m.group(1)), exp))
    text = pat.sub(uni_val, text)
    # unicode superscript standalone 10^-3
    pat = re.compile(r"(?<![\d.])10(" + SUP_CLASS + r"+)")
    def uni_alone(m):
        exp = _map_run(m.group(1), SUP_MAP)
        if not re.fullmatch(r"-?\d+", exp):
            return m.group(0)
        return _wrap(store, "10^{%s}" % exp)
    text = pat.sub(uni_alone, text)
    # OCR-flattened with value: 10000 x 10 12 kilograms
    pat = re.compile(
        r"(?<![\d.])(" + VAL10 + r")\s*\u00d7\s*10[\s\u00a0]+(\d{1,2})(?![\dA-Za-z])")
    def flat(m):
        exp = m.group(2)
        if int(exp) > 15 or int(exp) < 2:
            return m.group(0)
        return _wrap(store, "%s \\times 10^{%s}" % (_clean_num(m.group(1)), exp))
    text = pat.sub(flat, text)
    return text


# --------------------------------------------------------------------------
# Stage: mol dm-3 style units
# --------------------------------------------------------------------------

_MOL_RE = re.compile(
    r"(?<![\w.])((?:-?\d+(?:\.\d+)?(?:\s*[\u2013\u2014\-]\s*-?\d+(?:\.\d+)?)?)\s*)?"
    r"((?:\u00b5|\u03bc)?mol)\s*(dm|litre|litres|l)\s*\^?\s*"
    r"(-1|\u20131|\u22121|\u207b\u00b9|-3|\u20133|\u22123|\u207b\u00b3)(?![\d])")


def _stage_mol(text, store, cfg):
    if not cfg.mol_dm:
        return text

    def repl(m):
        val, unit_word, _mid, exp_raw = m.group(1), m.group(2), m.group(3), m.group(4)
        exp = _map_run(exp_raw, SUP_MAP) if exp_raw[0] in SUP_MAP else exp_raw
        exp = exp.replace("\u2013", "-").replace("\u2212", "-")
        prefix = ""
        if unit_word.startswith(("\u00b5", "\u03bc")):
            prefix = r"\mu"
        interior = r"%s\mathrm{mol}\,\mathrm{dm}^{%s}" % (prefix, exp)
        if val:
            interior = "%s\\ %s" % (_clean_val(val), interior)
        return _wrap(store, interior)

    return _MOL_RE.sub(repl, text)


# --------------------------------------------------------------------------
# Stage: value + unicode units (degC, um, cm3, degree, flattened cm2 in calc)
# --------------------------------------------------------------------------

_UNIT_SUP_OK = {"cm", "dm", "mm", "km", "m", "nm"}


def _stage_value_units(text, store, cfg, context):
    if not cfg.units:
        return text
    # degree Celsius
    pat = re.compile(r"(?<![\d.])(" + VAL + r")\s*\u00b0\s*C(?![A-Za-z])")
    text = pat.sub(
        lambda m: _wrap(store, r"%s\ ^{\circ}\mathrm{C}" % _clean_val(m.group(1))),
        text)
    # micrometres
    pat = re.compile(
        r"(?<![\d.])(" + VAL + r")\s*(?:\u00b5m|\u03bcm)(?![A-Za-z])")
    text = pat.sub(
        lambda m: _wrap(store, r"%s\ \mu\mathrm{m}" % _clean_val(m.group(1))),
        text)
    # numeric superscript units: cm3, dm3, m2 ...
    pat = re.compile(
        r"(?<![\d.])(?P<val>-?\d+(?:\.\d+)?(?:\s*[\u2013\u2014\-]\s*-?\d+(?:\.\d+)?)?)"
        r"\s*(?P<unit>[A-Za-z]{1,3})(?P<sup>[\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079]+)"
        r"(?![A-Za-z0-9])")
    def sup_repl(m):
        if m.group("unit") not in _UNIT_SUP_OK:
            return m.group(0)
        exp = _map_run(m.group("sup"), SUP_MAP)
        return _wrap(store, r"%s\ \mathrm{%s}^{%s}" % (
            _clean_val(m.group("val")), m.group("unit"), exp))
    text = pat.sub(sup_repl, text)
    # bare degrees: 35°
    pat = re.compile(r"(?<![\d.])(-?\d+(?:\.\d+)?)\s*\u00b0(?![A-Za-z])")
    text = pat.sub(
        lambda m: _wrap(store, r"%s^{\circ}" % m.group(1)), text)
    # flattened ascii squared/cubed units only in calc-looking lines / MS
    pat = re.compile(
        r"(?<![\d.])(?P<val>-?\d+(?:\.\d+)?)\s*(?P<unit>km|cm|mm|dm|m)(?P<exp>[23])"
        r"(?![A-Za-z0-9])")
    def flat_repl(m):
        line = _line_around(m.string, m.start(), m.end())
        if not (context == "markscheme" or "=" in line or "\u00d7" in line
                or "\u00f7" in line):
            return m.group(0)
        return _wrap(store, r"%s\ \mathrm{%s}^{%s}" % (
            m.group("val"), m.group("unit"), m.group("exp")))
    text = pat.sub(flat_repl, text)
    return text


# --------------------------------------------------------------------------
# Stage: spaced chemical formulae (OCR: "C 6 H 12 O 6", "CO 2")
# --------------------------------------------------------------------------

_SPACED_FRAG = r"[A-Z][a-z]?(?:[A-Z][a-z]?)*"
# separators are spaces/tabs only: a newline almost always introduces the
# next MCQ option label ("CO 2\nB. ..."), which must not be fused in.
_SPACED_RE = re.compile(
    r"(?<![A-Za-z_])(?:"
    + _SPACED_FRAG + r"(?:[ \t]+\d+)?)"
    r"(?:[ \t]+(?:"
    + _SPACED_FRAG + r"(?:[ \t]+\d+)?|\d+))*(?![A-Za-z0-9_])")


def _stage_spaced_chem(text, store, cfg):
    if not cfg.chem_mode:
        return text

    def repl(m):
        whole = m.group(0)
        suffix = ""
        # trailing single capital + "." is an MCQ option label
        # ("CO 2 B. ..."), not part of the formula: wrap the prefix only
        frag_matches = list(re.finditer(r"\S+", whole))
        if frag_matches and m.string[m.end():m.end() + 1] == ".":
            last = frag_matches[-1]
            if len(last.group(0)) == 1 and last.group(0).isupper() \
                    and len(frag_matches) >= 3:
                suffix = whole[last.start():]
                whole = whole[:last.start()].rstrip()
        frags = whole.split()
        if len(frags) < 2:
            return m.group(0)
        if not any(f.isdigit() for f in frags):
            return m.group(0)
        stripped = "".join(frags)
        if cfg.chem_mode == "generic":
            # restricted element set: kills licence/word false positives
            # such as "CC BY 3" (Yttrium is not a biology-context element)
            tex = _formula_tex(stripped, allowed=_SPACED_OK_ELEMENTS)
            if not tex:
                return m.group(0)
        else:
            if stripped not in _WHITELIST_FORMULAS:
                return m.group(0)
            tex = _formula_tex(stripped)
            if not tex:
                return m.group(0)
        return _wrap(store, tex, kind="formula") + suffix

    return _SPACED_RE.sub(repl, text)


# --------------------------------------------------------------------------
# Stage: unicode sub/superscript species & variables
# --------------------------------------------------------------------------

_UNI_TOKEN_RE = re.compile(
    r"(?<![A-Za-z_])([A-Za-z][A-Za-z0-9]*?(?:"
    + SUBSUP_CLASS + r"+[A-Za-z0-9]*)+)(?![A-Za-z0-9_])")
_UNI_DIGIT_RE = re.compile(
    r"(?<![\w.])(-?\d+(?:\.\d+)?)(" + SUP_CLASS + r"+)(?![A-Za-z0-9])")


def _convert_unicode_token(token):
    # VO2max special case (VO + subscript 2 + max)
    if token.startswith("VO") and token.endswith("max") and "\u2082" in token:
        return r"\mathrm{VO_2max}"
    parts = []  # (kind, text) kind base|sub|sup
    for m in re.finditer(r"[A-Za-z0-9]+|" + SUBSUP_CLASS + r"+", token):
        s = m.group(0)
        if s[0] in SUB_MAP:
            parts.append(("sub", _map_run(s, {**SUB_MAP, **SUP_MAP})))
        elif s[0] in SUP_MAP:
            parts.append(("sup", _map_run(s, {**SUB_MAP, **SUP_MAP})))
        else:
            parts.append(("base", s))
    alpha = "".join(t for k, t in parts if k == "base")
    alpha_letters = "".join(c for c in alpha if c.isalpha())
    if alpha_letters == "log":
        out = r"\log"
        for k, t in parts:
            if k == "sub":
                out += "_{%s}" % t
            elif k == "sup":
                out += "^{%s}" % t
        return out
    is_mathrm = (
        (len(alpha_letters) == 1 and alpha_letters in ELEMENTS)
        or (len(alpha_letters) >= 2 and (
            re.fullmatch(r"[A-Z][a-z]?", alpha_letters)
            or re.fullmatch(r"[A-Z]+", alpha_letters)
            or alpha_letters in ("cm", "dm", "mm", "km", "nm", "mol", "kg", "mg")
        ))
    )
    if not is_mathrm:
        # reject plain english words carrying a stray superscript
        if len(alpha_letters) > 2 and not re.fullmatch(r"[A-Z][a-z]?", alpha_letters):
            return None
        if len(alpha_letters) > 1 and alpha_letters.islower() \
                and alpha_letters not in ("cm", "dm", "mm", "km", "nm", "mol"):
            return None
        out = ""
        for k, t in parts:
            if k == "base":
                out += t
            elif k == "sub":
                out += "_{%s}" % t
            else:
                out += "^{%s}" % t
        return out
    # mathrm: base+sub inside \mathrm{...}, sup outside
    out = ""
    buf = ""
    for k, t in parts:
        if k == "base":
            buf += t
        elif k == "sub":
            buf += "_{%s}" % t
        else:
            if buf:
                out += r"\mathrm{%s}" % buf
                buf = ""
            out += "^{%s}" % t
    if buf:
        out += r"\mathrm{%s}" % buf
    return out


def _stage_unicode(text, store, cfg):
    if not cfg.unicode_species:
        return text

    def repl(m):
        tex = _convert_unicode_token(m.group(1))
        if tex is None:
            return m.group(0)
        kind = "formula" if r"\mathrm" in tex else "math"
        return _wrap(store, tex, kind=kind)

    text = _UNI_TOKEN_RE.sub(repl, text)

    def drepl(m):
        exp = _map_run(m.group(2), SUP_MAP)
        if not re.fullmatch(r"-?\d+", exp):
            return m.group(0)
        return _wrap(store, "%s^{%s}" % (m.group(1), exp))

    text = _UNI_DIGIT_RE.sub(drepl, text)
    return text


# --------------------------------------------------------------------------
# Stage: compact ASCII chemical formulae + simple ions
# --------------------------------------------------------------------------

_ION_RE = re.compile(
    r"(?<![A-Za-z_])([A-Z][a-z]?|[A-Z]{2,})(\d)?([+\-])(?![A-Za-z0-9])")
_COMPACT_RE = re.compile(
    r"(?<![A-Za-z_])[A-Z][A-Za-z0-9]*\d[A-Za-z0-9]*(?![A-Za-z0-9_])")


def _stage_compact_chem(text, store, cfg):
    if not cfg.chem_mode:
        return text
    # simple ions first (Bio/ESS/Sports/Geo generic mode only)
    if cfg.chem_mode == "generic":
        def ion_repl(m):
            alpha, digit, sign = m.group(1), m.group(2), m.group(3)
            if alpha not in _ION_ALPHA:
                return m.group(0)
            if alpha == "OH" and digit:
                return m.group(0)
            if digit and int(digit) > 3:
                return m.group(0)
            tex = r"\mathrm{%s}^{%s%s}" % (alpha, digit or "", sign)
            return _wrap(store, tex, kind="formula")
        text = _ION_RE.sub(ion_repl, text)

    def repl(m):
        token = m.group(0)
        if token in _DENY_FORMULAS:
            return token
        if token in _SPECIAL_FORMULA_TEX and _SPECIAL_FORMULA_TEX[token]:
            return _wrap(store, _SPECIAL_FORMULA_TEX[token], kind="formula")
        if cfg.chem_mode == "generic":
            tex = _formula_tex(token)
            if not tex:
                return token
            return _wrap(store, tex, kind="formula")
        else:
            if token not in _WHITELIST_FORMULAS:
                return token
            tex = _formula_tex(token)
            if not tex:
                return token
            return _wrap(store, tex, kind="formula")

    text = _COMPACT_RE.sub(repl, text)
    return text


# --------------------------------------------------------------------------
# Stage: merge formula chains (equations)
# --------------------------------------------------------------------------

def _ph_pattern():
    return _PH_OPEN + r"(\d+)" + _PH_CLOSE


def _merge_parse(match_text, store, allow_word_to=False):
    """Return merged interior or None if segments aren't all formulas."""
    phs = list(_PLACEHOLDER_RE.finditer(match_text))
    if len(phs) < 2:
        return None
    interiors = []
    for ph in phs:
        kind, payload = store.get(int(ph.group(1)))
        if kind != "formula":
            return None
        interiors.append(payload)
    pieces = []
    prev_end = 0
    for i, ph in enumerate(phs):
        seg = match_text[prev_end:ph.start()]
        if i == 0:
            m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)?\s*", seg)
            if not m:
                return None
            coeff = m.group(1) or ""
            pieces.append((coeff + interiors[i]) if coeff else interiors[i])
        else:
            if allow_word_to:
                m = re.fullmatch(
                    r"\s*to\s*(\d+(?:\.\d+)?)?\s*", seg)
                op_tex = r"\to"
            else:
                m = re.fullmatch(
                    r"\s*(\+|\u2192|\u27f6|->|=)\s*(\d+(?:\.\d+)?)?\s*", seg)
                op_tex = None
            if not m:
                return None
            if allow_word_to:
                coeff = m.group(1) or ""
                pieces.append(op_tex)
                pieces.append((coeff + interiors[i]) if coeff else interiors[i])
            else:
                op = m.group(1)
                op_tex = {"+": "+", "=": "=", "\u2192": r"\to",
                          "\u27f6": r"\to", "->": r"\to"}[op]
                coeff = m.group(2) or ""
                pieces.append(op_tex)
                pieces.append((coeff + interiors[i]) if coeff else interiors[i])
        prev_end = ph.end()
    return " ".join(pieces) if not allow_word_to else " ".join(pieces)


def _stage_merge_formulas(text, store, cfg):
    if not cfg.chem_mode:
        return text
    ph = _ph_pattern()
    coeff = r"(?:\d+(?:\.\d+)?\s*)?"
    pat = re.compile(
        coeff + ph + r"(?:\s*(?:\+|\u2192|\u27f6|->|=)\s*" + coeff + ph + r")+")

    def repl(m):
        merged = _merge_parse(m.group(0), store, allow_word_to=False)
        if merged is None:
            return m.group(0)
        return _wrap(store, merged, kind="formula")

    text = pat.sub(repl, text)
    # word "to" equations: FORMULA to FORMULA + FORMULA ... (respiration)
    pat2 = re.compile(ph + r"\s+to\s+" + coeff + ph)
    def repl2(m):
        merged = _merge_parse(m.group(0), store, allow_word_to=True)
        if merged is None:
            return m.group(0)
        # require rhs to be a +-chain (merged interior contains " + ";
        # a charge superscript like ^{2+} must not trigger this)
        phs = list(_PLACEHOLDER_RE.finditer(m.group(0)))
        _k, rhs = store.get(int(phs[-1].group(1)))
        if " + " not in rhs:
            return m.group(0)
        return _wrap(store, merged, kind="formula")
    text = pat2.sub(repl2, text)
    # second symbol pass in case to-merge created new neighbours
    text = pat.sub(repl, text)
    return text


# --------------------------------------------------------------------------
# Stage: percentage-change idioms and worked arithmetic
# --------------------------------------------------------------------------

def _stage_pct_idioms(text, store, context):
    # V1: (A - B) / B x 100 (= C%)?
    pat1 = re.compile(
        r"\(?\s*(" + NUM + r")\s*" + SUB_OP + r"\s*(" + NUM + r")\s*\)?\s*"
        r"/\s*(" + NUM + r")\s*\u00d7\s*100"
        r"(?:\s*=\s*(" + NUM + r")\s*\(?%\)?)?")
    def v1(m):
        a, b, b2, c = m.group(1), m.group(2), m.group(3), m.group(4)
        try:
            if float(b2.replace(",", "")) not in (
                    float(a.replace(",", "")), float(b.replace(",", ""))):
                return m.group(0)
        except Exception:
            return m.group(0)
        tex = r"\frac{%s - %s}{%s} \times 100" % (a, b, b2)
        if c is not None:
            computed = (float(a.replace(",", "")) - float(b.replace(",", ""))) \
                / float(b2.replace(",", "")) * 100
            if not _approx(computed, c):
                return m.group(0)
            tex += " = " + c + r"\%"
        return _wrap(store, tex)
    text = pat1.sub(v1, text)

    # V2: (A - B) x 100 / B (= C%)?
    pat2 = re.compile(
        r"\(?\s*(" + NUM + r")\s*" + SUB_OP + r"\s*(" + NUM + r")\s*\)?\s*"
        r"\u00d7\s*100\s*/\s*(" + NUM + r")"
        r"(?:\s*=\s*(" + NUM + r")\s*\(?%\)?)?")
    def v2(m):
        a, b, b2, c = m.group(1), m.group(2), m.group(3), m.group(4)
        try:
            if float(b2.replace(",", "")) not in (
                    float(a.replace(",", "")), float(b.replace(",", ""))):
                return m.group(0)
        except Exception:
            return m.group(0)
        tex = r"\frac{(%s - %s) \times 100}{%s}" % (a, b, b2)
        if c is not None:
            computed = (float(a.replace(",", "")) - float(b.replace(",", ""))) \
                * 100 / float(b2.replace(",", ""))
            if not _approx(computed, c):
                return m.group(0)
            tex += " = " + c + r"\%"
        return _wrap(store, tex)
    text = pat2.sub(v2, text)

    # V3: A / B x 100 (= C%)?
    pat3 = re.compile(
        r"(?<![\d.])(" + NUM + r")\s*/\s*(" + NUM + r")\s*\u00d7\s*100"
        r"(?:\s*=\s*(" + NUM + r")\s*\(?%\)?)?")
    def v3(m):
        a, b, c = m.group(1), m.group(2), m.group(3)
        tex = r"\frac{%s}{%s} \times 100" % (a, b)
        if c is not None:
            computed = float(a.replace(",", "")) / float(b.replace(",", "")) * 100
            if not _approx(computed, c):
                return m.group(0)
            tex += " = " + c + r"\%"
        return _wrap(store, tex)
    text = pat3.sub(v3, text)

    # V4: A x 100 / B (= C%)?
    pat4 = re.compile(
        r"(?<![\d.])(" + NUM + r")\s*\u00d7\s*100\s*/\s*(" + NUM + r")"
        r"(?:\s*=\s*(" + NUM + r")\s*\(?%\)?)?")
    def v4(m):
        a, b, c = m.group(1), m.group(2), m.group(3)
        tex = r"\frac{%s \times 100}{%s}" % (a, b)
        if c is not None:
            computed = float(a.replace(",", "")) * 100 / float(b.replace(",", ""))
            if not _approx(computed, c):
                return m.group(0)
            tex += " = " + c + r"\%"
        return _wrap(store, tex)
    text = pat4.sub(v4, text)

    # V5 flattened: A x 100 B = C%   (slash lost in OCR layout)
    pat5 = re.compile(
        r"(?<![\d.])(" + NUM + r")\s*\u00d7\s*100\s+(" + NUM + r")\s*=\s*"
        r"(" + NUM + r")\s*%")
    def v5(m):
        a, b, c = m.group(1), m.group(2), m.group(3)
        computed = float(a.replace(",", "")) * 100 / float(b.replace(",", ""))
        if not _approx(computed, c):
            return m.group(0)
        return _wrap(store, r"\frac{%s \times 100}{%s} = " % (a, b) + c + r"\%")
    text = pat5.sub(v5, text)

    # V6 flattened: A - B B x 100 (= C%)?  (divisor repeated, slash lost)
    pat6 = re.compile(
        r"(?<![\d.])(" + NUM + r")\s*" + SUB_OP + r"\s*(" + NUM + r")\s+"
        r"(" + NUM + r")\s*\u00d7\s*100"
        r"(?:\s*=\s*(" + NUM + r")\s*\(?%\)?)?")
    def v6(m):
        a, b, b2, c = m.group(1), m.group(2), m.group(3), m.group(4)
        try:
            if float(b2.replace(",", "")) not in (
                    float(a.replace(",", "")), float(b.replace(",", ""))):
                return m.group(0)
        except Exception:
            return m.group(0)
        tex = r"\frac{%s - %s}{%s} \times 100" % (a, b, b2)
        if c is not None:
            computed = (float(a.replace(",", "")) - float(b.replace(",", ""))) \
                / float(b2.replace(",", "")) * 100
            if not _approx(computed, c):
                return m.group(0)
            tex += " = " + c + r"\%"
        return _wrap(store, tex)
    text = pat6.sub(v6, text)

    # V7 flattened: ( A B x 100 ) = C%   (fraction bar lost, parentheses kept)
    pat7 = re.compile(
        r"\(\s*(" + NUM + r")\s+(" + NUM + r")\s*\u00d7\s*100\s*\)\s*=\s*"
        r"(" + NUM + r")\s*\(?%\)?")
    def v7(m):
        a, b, c = m.group(1), m.group(2), m.group(3)
        computed = float(a.replace(",", "")) / float(b.replace(",", "")) * 100
        if not _approx(computed, c):
            return m.group(0)
        return _wrap(store, r"\frac{%s}{%s} \times 100 = " % (a, b) + c + r"\%")
    text = pat7.sub(v7, text)

    # V8 flattened no-result, markscheme only, parentheses required nearby
    if context == "markscheme":
        pat8 = re.compile(
            r"(?<![\d.])\(?\s*(" + NUM + r")\s+(" + NUM + r")\s*\u00d7\s*100\s*\)?"
            r"(?=\s*(?:[;,\n\)]|$))")
        def v8(m):
            # the lookahead in pat8 (terminator / end) is the gate here;
            # parenthesised forms also pass via the consumed ")"
            a, b = m.group(1), m.group(2)
            if float(b.replace(",", "")) == 0:
                return m.group(0)
            return _wrap(store, r"\frac{%s}{%s} \times 100" % (a, b))
        text = pat8.sub(v8, text)
    return text


_EXP = r"(?:\^\-?\d+)?"
_TERM = NUM + _EXP
_CHAIN_RE = re.compile(
    r"(?<![\d.\[])(" + _TERM + r"(?:\s*[\u00d7\u00f7]\s*" + _TERM + r")+"
    r"(?:\s*=\s*" + _TERM + r"(?:\s*[\u00d7\u00f7]\s*" + _TERM + r")*)*)"
    r"(?P<suffix>\s*(?:%|kWh|MJ|kJ|kW|MW|GW|kg|mg|cm|mm|km|nm|dm)(?![A-Za-z]))?")


def _stage_numeric_chains(text, store, context):
    def repl(m):
        whole = m.group(1)
        suffix = (m.group("suffix") or "").strip()
        if len(whole) > 160:
            return m.group(0)
        if _preceded_by_spaced_decimal(m.string, m.start()):
            return m.group(0)
        if re.search(r"\d[ \t]$", m.string[max(0, m.start() - 3):m.start()]):
            return m.group(0)  # OCR-split number, e.g. "57 690 x 100"
        if m.string[m.end():m.end() + 5].lstrip().startswith("mark"):
            return m.group(0)  # [4x1 mark] allocations are not workings
        if "=" not in whole and context != "markscheme":
            return m.group(0)
        if "\u00d7" not in whole and "\u00f7" not in whole:
            return m.group(0)
        conv = re.sub(r"\^(-?\d+)", r"^{\1}", whole)
        conv = conv.replace("\u00d7", r"\times ").replace("\u00f7", r"\div ")
        conv = re.sub(r"[\u2212\u2013\u2014]", "-", conv)
        conv = re.sub(r"\s+", " ", conv).strip()
        conv = conv.replace(r"\times  ", r"\times ").replace(r"\div  ", r"\div ")
        if suffix == "%":
            conv += r"\%"
        elif suffix:
            conv += r"\ \mathrm{%s}" % suffix
        return _wrap(store, conv)

    return _CHAIN_RE.sub(repl, text)


_FRAC_RE = re.compile(
    r"(?<![\d.])(" + NUM + r")\s*/\s*(" + NUM + r")(?![\d])"
    r"(?:\s*=\s*(" + NUM + r")\s*(%)?)?")


def _stage_fractions(text, store, context):
    def repl(m):
        a, b = m.group(1), m.group(2)
        try:
            fa = float(a.replace(",", ""))
            fb = float(b.replace(",", ""))
        except Exception:
            return m.group(0)
        if fb == 0:
            return m.group(0)
        if fa >= 1900 and fb >= 1900:
            return m.group(0)  # year-like ranges, not fractions
        if _preceded_by_spaced_decimal(m.string, m.start()):
            return m.group(0)
        # exponent adjacency: 2^8/16^2 is powers, not a fraction
        if m.string[:m.start()].rstrip().endswith("^"):
            return m.group(0)
        if m.string[m.end(2):m.end(2) + 1] == "^":
            return m.group(0)
        # alternatives lists "28.57 / 28.6 / 29" and Accept ranges
        if m.string[m.end():m.end() + 12].lstrip().startswith("/"):
            return m.group(0)
        if m.string[:m.start()].rstrip().endswith("/"):
            return m.group(0)
        if "accept" in m.string[max(0, m.start() - 40):m.start()].lower():
            return m.group(0)
        if re.search(r"\d[ \t]$", m.string[max(0, m.start() - 3):m.start()]):
            return m.group(0)  # OCR-split number, e.g. "57 690 x 100"
        if m.group(3) is None and m.string[:m.start()].rstrip().endswith("="):
            return m.group(0)  # bare answer value after "=", not a fraction
        # DOI-like tokens (10.1183/09031936.00048514) have implausibly
        # long digit runs for a worked fraction
        if sum(c.isdigit() for c in a) > 7 or sum(c.isdigit() for c in b) > 7:
            return m.group(0)
        window = _window_around(m.string, m.start(), m.end())
        if "*" in window:
            return m.group(0)  # code-like line (identifiers * ...), leave it
        has_calc = ("=" in window
                    or "\u00d7100" in window.replace(" ", ""))
        if context == "markscheme":
            has_calc = has_calc or ("\u00d7" in window and "=" in window)
        if not has_calc and m.group(3) is None:
            return m.group(0)
        if m.group(3) is not None and not has_calc:
            # explicit = result in the match itself is calc context
            has_calc = True
        tex = r"\frac{%s}{%s}" % (a, b)
        if m.group(3) is not None:
            tex += " = " + m.group(3) + (r"\%" if m.group(4) else "")
        return _wrap(store, tex)

    return _FRAC_RE.sub(repl, text)


_PLAIN_UNIT_RE = re.compile(
    r"(?<![\d.])(" + NUM + r")\s*(kWh|MJ|kJ|kW|MW|GW|kg|mg|cm|mm|km|nm|dm)"
    r"(?![A-Za-z0-9])")


def _stage_plain_calc_units(text, store, cfg):
    if not cfg.plain_units:
        return text

    def repl(m):
        if _preceded_by_spaced_decimal(m.string, m.start()):
            return m.group(0)
        window = _window_around(m.string, m.start(), m.end(), width=50)
        if "=" not in window:
            return m.group(0)
        return _wrap(store, r"%s\ \mathrm{%s}" % (m.group(1), m.group(2)))

    return _PLAIN_UNIT_RE.sub(repl, text)


_POW_RE = re.compile(
    r"(?<![\w.])([A-Za-z]|\d+(?:\.\d+)?)\^(-?\d+)(?![\w])")


def _stage_powers(text, store):
    return _POW_RE.sub(
        lambda m: _wrap(store, "%s^{%s}" % (m.group(1), m.group(2))), text)


# --------------------------------------------------------------------------
# Public texify()
# --------------------------------------------------------------------------

def texify(text, subject=None, context=None):
    """Texify a single text field. See module docstring for parameters."""
    if not isinstance(text, str) or not text:
        return text
    slug = _slugify_subject(subject) if subject is not None else "biology"
    cfg = _Cfg(slug)
    store = _Store()
    out = _protect(text, store)
    out = _stage_hw(out, store) if cfg.hw else out
    out = _stage_stats(out, store, cfg)
    out = _stage_cs(out, store, cfg)
    out = _stage_x10(out, store)
    out = _stage_mol(out, store, cfg)
    out = _stage_value_units(out, store, cfg, context)
    out = _stage_spaced_chem(out, store, cfg)
    out = _stage_unicode(out, store, cfg)
    out = _stage_compact_chem(out, store, cfg)
    out = _stage_merge_formulas(out, store, cfg)
    out = _stage_pct_idioms(out, store, context)
    out = _stage_numeric_chains(out, store, context)
    out = _stage_fractions(out, store, context)
    out = _stage_plain_calc_units(out, store, cfg)
    out = _stage_powers(out, store)
    out = _restore(out, store)
    return out


# --------------------------------------------------------------------------
# Record handling / CLI
# --------------------------------------------------------------------------

def _texify_parts(parts, slug, context):
    if not isinstance(parts, list):
        return parts
    new = []
    for p in parts:
        if isinstance(p, dict) and isinstance(p.get("text"), str):
            q = dict(p)
            q["text"] = texify(p["text"], subject=slug, context=context)
            new.append(q)
        else:
            new.append(p)
    return new


def _texify_markscheme(ms, slug):
    if isinstance(ms, str):
        return texify(ms, subject=slug, context="markscheme")
    if isinstance(ms, dict):
        out = dict(ms)
        parts = ms.get("parts")
        if isinstance(parts, dict):
            out["parts"] = {
                k: (texify(v, subject=slug, context="markscheme")
                    if isinstance(v, str) else v)
                for k, v in parts.items()
            }
        elif isinstance(parts, list):
            out["parts"] = _texify_parts(parts, slug, "markscheme")
        return out
    return ms


def texify_record(record, slug):
    stem_src = record.get("stem_text")
    stem = texify(stem_src, subject=slug, context="stem") \
        if isinstance(stem_src, str) else stem_src
    parts = _texify_parts(record.get("parts"), slug, "part")
    ms = _texify_markscheme(record.get("markscheme"), slug)
    changed = not (stem == stem_src and parts == record.get("parts")
                   and ms == record.get("markscheme"))
    return {"id": record.get("id"), "stem": stem, "parts": parts,
            "markscheme": ms}, changed


def main(argv=None):
    repo_root = Path(__file__).resolve().parents[3]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--master", default=str(repo_root / "data" / "master" / "questions.jsonl"))
    ap.add_argument("--out-dir", default=str(repo_root / "data" / "texify"))
    ap.add_argument("--dry-run", action="store_true",
                    help="count only; write nothing")
    args = ap.parse_args(argv)

    totals = {s: 0 for s in SUBJECT_SLUGS}
    changed_counts = {s: 0 for s in SUBJECT_SLUGS}
    errors = []
    out_dir = Path(args.out_dir)
    handles = {}
    if not args.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)
        for s in SUBJECT_SLUGS:
            handles[s] = open(out_dir / ("%s.jsonl" % s), "w", encoding="utf-8")

    try:
        with open(args.master, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                slug = _slugify_subject(rec.get("subject"))
                if slug not in SUBJECT_SLUGS:
                    continue
                totals[slug] += 1
                try:
                    out_rec, changed = texify_record(rec, slug)
                except Exception as exc:  # never lose a record to one failure
                    errors.append({"id": rec.get("id"), "slug": slug,
                                   "error": "%s: %s" % (type(exc).__name__, exc)})
                    continue
                if changed:
                    changed_counts[slug] += 1
                    if handles:
                        handles[slug].write(
                            json.dumps(out_rec, ensure_ascii=False) + "\n")
    finally:
        for h in handles.values():
            h.close()

    # only subjects present in master get an output file
    if not args.dry_run:
        for s in SUBJECT_SLUGS:
            if totals[s] == 0:
                p = out_dir / ("%s.jsonl" % s)
                if p.exists():
                    p.unlink()

    summary = {
        "master": args.master,
        "dry_run": bool(args.dry_run),
        "subjects": {
            s: {"total": totals[s], "changed": changed_counts[s],
                "unchanged": totals[s] - changed_counts[s]}
            for s in SUBJECT_SLUGS
        },
        "total_records": sum(totals.values()),
        "total_changed": sum(changed_counts.values()),
        "errors": errors[:20],
        "error_count": len(errors),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
