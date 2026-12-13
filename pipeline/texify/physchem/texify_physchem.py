#!/usr/bin/env python3
"""Texify Physics + Chemistry question text with LaTeX delimiters.

Pre-processing lane (physchem). Reads data/master/questions.jsonl subject
slice (Physics/Chemistry), texifies stem / parts / markscheme-part texts,
writes changed-only records {id, stem, parts, markscheme} to
data/texify/{physics,chemistry}.jsonl plus SUMMARY.md.

Rules (conservative; non-math text byte-identical):
 - Existing LaTeX ($...$, $$...$$, \\[...\\], \\(...\\), \\begin..\\end,
   markdown links/images, URLs) is protected byte-identical.
 - Math spans from plain text are wrapped in \\( ... \\): unicode
   super/subscripts, Greek/math symbols, fractions, equations with
   =/inequalities, powers/log/exp, sci notation, value+unit quantities
   when already mathy (powers/slash/Omega/degC), vectors (Physics).
 - Chemistry ASCII formulae (H2O, SO4^2-, Fe3+) -> \\mathrm{H_2O},
   \\mathrm{SO_4}^{2-}, \\mathrm{Fe}^{3+}; state symbols (aq)/(l)/(g)/(s)
   stay upright via \\mathrm{(g)}; chem equations with -> / <=> joiners;
   concentration brackets [X]; DeltaH/DeltaS/DeltaG terms; Kc/Kp...
 - No joining of layout-garbled spaced formulae (H 2 O) and no math
   spans across newlines (line-split MS equations left alone).
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

__all__ = ["texify", "texify_record", "main"]

# ---------------------------------------------------------------- constants
ELEMENTS = set(
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co "
    "Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb "
    "Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re "
    "Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu".split()
)

# flattened caret-less ions whose trailing digits are subscripts, not charge
KNOWN_IONS = {
    "SO42-": ("SO4", "2-"), "CO32-": ("CO3", "2-"), "NO3-": ("NO3", "-"),
    "PO43-": ("PO4", "3-"), "HSO4-": ("HSO4", "-"), "HCO3-": ("HCO3", "-"),
    "OH-": ("OH", "-"), "Cl-": ("Cl", "-"), "Cr2O72-": ("Cr2O7", "2-"),
    "MnO4-": ("MnO4", "-"), "NO2-": ("NO2", "-"), "SO32-": ("SO3", "2-"),
    "CO32--": ("CO3", "2-"),
}

SUP_MAP = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5",
           "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "⁻": "-", "⁺": "+",
           "ⁿ": "n", "ⁱ": "i"}
SUB_MAP = {"₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4", "₅": "5",
           "₆": "6", "₇": "7", "₈": "8", "₉": "9", "₋": "-", "₊": "+",
           "ₐ": "a", "ₑ": "e", "ₓ": "x", "ₕ": "h", "ₖ": "k", "ₗ": "l",
           "ₘ": "m", "ₙ": "n", "ₒ": "o", "ₚ": "p", "ᵣ": "r", "ₛ": "s",
           "ₜ": "t", "ᵤ": "u", "ᵥ": "v"}
SUP_CHARS = "".join(SUP_MAP)
SUB_CHARS = "".join(SUB_MAP)
UNI_SUB_DIGITS = "₀₁₂₃₄₅₆₇₈₉"
DIGCLS = "0-9" + UNI_SUB_DIGITS
DIGSET = set("0123456789" + UNI_SUB_DIGITS)

GREEK_MAP = {
    "α": r"\alpha ", "β": r"\beta ", "γ": r"\gamma ", "δ": r"\delta ",
    "ε": r"\epsilon ", "ζ": r"\zeta ", "η": r"\eta ", "θ": r"\theta ",
    "ι": r"\iota ", "κ": r"\kappa ", "λ": r"\lambda ", "μ": r"\mu ",
    "ν": r"\nu ", "ξ": r"\xi ", "π": r"\pi ", "ρ": r"\rho ",
    "σ": r"\sigma ", "τ": r"\tau ", "υ": r"\upsilon ", "φ": r"\phi ",
    "χ": r"\chi ", "ψ": r"\psi ", "ω": r"\omega ",
    "Γ": r"\Gamma ", "Δ": r"\Delta ", "Θ": r"\Theta ", "Λ": r"\Lambda ",
    "Ξ": r"\Xi ", "Π": r"\Pi ", "Σ": r"\Sigma ", "Φ": r"\Phi ",
    "Ψ": r"\Psi ", "Ω": r"\Omega ",
    "∆": r"\Delta ",
}
OPS_MAP = {
    "≤": r"\le ", "≥": r"\ge ", "≠": r"\ne ", "±": r"\pm ",
    "×": r"\times ", "÷": r"\div ", "∞": r"\infty ", "∫": r"\int ",
    "∝": r"\propto ", "→": r"\rightarrow ", "⇌": r"\rightleftharpoons ",
    "≈": r"\approx ", "∼": r"\sim ", "~": r"\sim ", "·": r"\cdot ",
    "*": r"\times ",
}
GREEK_CHARS = "".join(GREEK_MAP)

UNIT_BASES = [
    "mol", "kJ", "kPa", "kcal", "cal", "dm", "cm", "mm", "km", "kg", "mg", "nm",
    "µm", "μm", "kW", "MW", "eV", "Hz", "Pa", "atm", "rad", "Bq", "Gy",
    "Sv", "µ", "μ",
    "N", "J", "W", "V", "A", "K", "C", "F", "T", "H", "g", "m", "s", "L",
]
UNIT_BASES_SORTED = sorted(set(UNIT_BASES), key=len, reverse=True)
POWER_BASES = set(UNIT_BASES)
SPACED_DIGIT_BASES = {"dm", "cm", "mm", "m", "s", "mol", "kg"}
# attached unsigned digit powers (dm3, m2) only for real unit bases;
# signed powers (mol-1, s-1) are accepted for any unit base
UNSIGNED_POWER_BASES = {"dm", "cm", "mm", "km", "mol", "kg", "m", "s"}
FUNC_NAMES = ["arcsin", "arccos", "arctan", "sinh", "cosh", "tanh",
              "asin", "acos", "atan", "sin", "cos", "tan", "sec", "csc",
              "cot", "log", "ln", "exp", "sqrt"]
STOPWORDS2 = {"is", "in", "to", "on", "of", "as", "it", "an", "be", "or",
              "at", "by", "if", "so", "no", "do"}
WS_SP = r"[ \t    ]*"
WS_CHARS = " \t    "

PROTECTED_RE = re.compile(
    r"\$\$.*?\$\$"
    r"|\\begin\{[^}]+\}.*?\\end\{[^}]+\}"
    r"|\\\[.*?\]"
    r"|\\\(.*?\\\)"
    r"|\$(?:(?!\$\$|\n\s*\n).)*?\$(?!\$)"
    r"|!?\[[^\]]*\]\([^)]*\)"
    r"|https?://\S+"
    r"|www\.\S+"
    # bare LaTeX fragments outside $...$ (Mathpix dropped the delimiters):
    # a command plus its braced group, one following letter with optional
    # super/subscript (\Delta G^{...}), and further super/sub/braced groups
    r"|\\[a-zA-Z]+(?:\{[^}]*\})?(?:\s*[A-Za-z](?:\^\{[^}]*\}|_\{[^}]*\})?)?(?:\s*(?:\^\{[^}]*\}|_\{[^}]*\}|\{[^}]*\}))*",
    re.S,
)

_ATOM = rf"(?:[A-Z][a-z]?[{DIGCLS}]*|\([^()\n]*\)[{DIGCLS}]*)"
_CORE_RE = re.compile(rf"(?:{_ATOM}+)(?:\.[{DIGCLS}]*(?:{_ATOM}+))*")
_STATE_RE = re.compile(rf"{WS_SP}\(\s*(aq|l|g|s)\s*\)")


def _dig_norm(dstr: str) -> str:
    out = []
    for ch in dstr:
        if ch in SUB_MAP:
            out.append(SUB_MAP[ch])
        elif ch in SUP_MAP:
            out.append(SUP_MAP[ch])
        else:
            out.append(ch)
    return "".join(out)


def _boundary_before(s: str, i: int) -> bool:
    if i <= 0:
        return True
    c = s[i - 1]
    return not (c.isalnum() or c == "_")


def _boundary_after(s: str, i: int) -> bool:
    if i >= len(s):
        return True
    c = s[i]
    return not (c.isalnum() or c == "_")


# ------------------------------------------------------------ chem formulae
def _parse_core(core: str):
    """Validate a formula core; return (tex_no_wrap, has_digit, n_units).

    tex is the unwrapped form like H_{2}O / (OH)_{2} (caller wraps in
    \\mathrm). Returns None if invalid (bad element, zero subscript...).
    """
    segments = core.split(".")
    seg_texs = []
    has_digit = False
    n_units = 0
    for si, seg in enumerate(segments):
        i = 0
        coeff = ""
        if si > 0:
            while i < len(seg) and seg[i] in DIGSET:
                coeff += seg[i]
                i += 1
        texs = []
        while i < len(seg):
            ch = seg[i]
            if ch == "(":
                j = seg.find(")", i)
                if j < 0:
                    return None
                inner = seg[i + 1:j]
                parsed = _parse_core(inner)
                if parsed is None:
                    return None
                itex, ihas, _n = parsed
                has_digit = has_digit or ihas
                i = j + 1
                d = ""
                while i < len(seg) and seg[i] in DIGSET:
                    d += seg[i]
                    i += 1
                if d:
                    dn = _dig_norm(d)
                    if dn == "0":
                        return None
                    has_digit = True
                    texs.append(f"({itex})_{{{dn}}}")
                else:
                    texs.append(f"({itex})")
                n_units += 1
            elif ch.isupper():
                sym = ch
                i += 1
                if i < len(seg) and seg[i].islower():
                    sym += seg[i]
                    i += 1
                if sym not in ELEMENTS:
                    return None
                d = ""
                while i < len(seg) and seg[i] in DIGSET:
                    d += seg[i]
                    i += 1
                if d:
                    dn = _dig_norm(d)
                    if dn == "0":
                        return None
                    has_digit = True
                    if dn == "1" and len(segments) == 1 and si == 0:
                        texs.append(f"{sym}_{{1}}")
                    else:
                        texs.append(f"{sym}_{{{dn}}}")
                else:
                    texs.append(sym)
                n_units += 1
            else:
                return None
        if not texs:
            return None
        seg_tex = _dig_norm(coeff) + "".join(texs)
        seg_texs.append(seg_tex)
    return (r"\cdot".join(seg_texs), has_digit, n_units)


def _formula_match_at(s, i, allow_no_digit=False, allow_plain_charge=True):
    """Match a chemical formula at s[i:]. Returns dict or None."""
    m = _CORE_RE.match(s, i)
    if not m:
        return None
    core = m.group()
    end = m.end()
    parsed = _parse_core(core)
    if parsed is None:
        # Backtrack to the longest parseable atom-boundary prefix. This
        # drops trailing state groups like (l)/(aq) that the core regex
        # greedily consumed as formula groups (C2H5OH(l) -> C2H5OH).
        cand_ends = sorted({am.end() for am in re.finditer(_ATOM, core)},
                           reverse=True)
        for cand in cand_ends:
            if cand == len(core):
                continue
            p2 = _parse_core(core[:cand])
            if p2 is not None:
                core = core[:cand]
                end = i + cand
                parsed = p2
                break
        if parsed is None:
            return None
    _tex, has_digit, n_units = parsed
    charge = None
    core_for_tex = core
    # caret charge: ^2-, ^-, ^3+, ^2
    m2 = re.match(r"\^\s*(\d{0,2}[+-]|[+-]|\d+|\+{1,2}|-{1,2})", s[end:end + 8])
    if m2:
        charge = m2.group(1).replace(" ", "")
        end += m2.end()
    elif allow_plain_charge and end < len(s) and s[end] in "+-":
        m3 = re.match(r"[+-]{1,2}", s[end:end + 2])
        sign = m3.group(0)
        after = end + len(sign)
        nxt = s[after] if after < len(s) else ""
        # do not eat a binary +/- operator glued to the next formula
        # (but a following state symbol (aq)/(l)/(g)/(s) means it IS a charge)
        state_ahead = bool(re.match(r"\((?:aq|l|g|s)\)", s[after:after + 5]))
        if not (nxt.isupper() or nxt.isdigit()
                or (nxt == "(" and not state_ahead)):
            raw = core + sign
            if raw in KNOWN_IONS:
                core_for_tex, charge = KNOWN_IONS[raw]
                parsed2 = _parse_core(core_for_tex)
                if parsed2 is None:
                    return None
                has_digit = parsed2[1]
                end += len(sign)
            elif len(sign) == 1 or sign in ("++", "--"):
                if "+" in sign and "-" in sign:
                    pass
                elif n_units == 1 and "." not in core and "(" not in core:
                    # single element: trailing digits are the charge (Fe3+)
                    # core is Element+digits: split them off
                    mm = re.match(r"^([A-Z][a-z]?)", core)
                    sym = mm.group(1)
                    rest = core[len(sym):]
                    dn = _dig_norm(rest)
                    if dn in ("", "1"):
                        charge = sign
                    else:
                        charge = dn + sign
                    core_for_tex = sym
                    has_digit = False
                    end += len(sign)
                elif core[-1].isalpha() or core[-1] == ")":
                    charge = sign
                    end += len(sign)
                elif core[-1] in DIGSET or core[-1].isdigit():
                    # multi-unit ending in subscript digit: sign is charge
                    # with magnitude 1 omitted (HCO3-); known ions above
                    # handled the common flattened 2-/3- spellings.
                    charge = sign
                    end += len(sign)
    if not allow_no_digit and not has_digit and not charge:
        return None
    if end < len(s) and (s[end].isalnum() or s[end] == "_"):
        return None
    tex_core = _parse_core(core_for_tex)
    if tex_core is None:
        return None
    tex = r"\mathrm{" + tex_core[0] + "}"
    if charge:
        tex += "^{" + charge + "}"
    return {"end": end, "tex": tex, "core": core_for_tex,
            "charge": charge, "has_digit": has_digit}


def _match_state(s, pos):
    m = _STATE_RE.match(s, pos)
    if not m:
        return None
    return (m.end(), r"\mathrm{(" + m.group(1) + ")}")


# ------------------------------------------------------------------- units
def _match_unit_base(s, p):
    if p >= len(s):
        return None
    ch = s[p]
    if ch == "°":
        end = p + 1
        suf = ""
        if end < len(s) and s[end] in "CF":
            suf = s[end]
            end += 1
        return ("°" + suf, end, "deg")
    if ch == "Ω":
        return ("Ω", p + 1, "omega")
    m = re.match(r"[mkM]Ω", s[p:p + 2])
    if m:
        return (m.group(0), p + 2, "omega")
    for base in UNIT_BASES_SORTED:
        if s.startswith(base, p):
            return (base, p + len(base), "alpha")
    return None


def _unitseq_parse(s, pos, allow_spaced_digit=False):
    """Parse a unit sequence at pos. Returns (end, pieces, has_qual) or None.

    pieces: list of (base, power_or_None, kind). has_qual is True when a
    power, slash, Omega or degree is present (i.e. the sequence is
    unambiguously a unit-rate / powered unit).
    """
    pieces = []
    p = pos
    last_end = pos
    quals = False
    denominator = False
    while True:
        save = p
        while p < len(s) and s[p] in WS_CHARS:
            p += 1
        if p < len(s) and s[p] == "/" and pieces:
            q = p + 1
            while q < len(s) and s[q] in WS_CHARS:
                q += 1
            if _match_unit_base(s, q):
                denominator = True
                quals = True
                p = q
            else:
                break
        bm = _match_unit_base(s, p)
        if not bm:
            p = save
            break
        base, p, kind = bm
        if kind in ("omega", "deg"):
            quals = True
        power = None
        if p < len(s) and s[p] in SUP_MAP:
            run = ""
            while p < len(s) and s[p] in SUP_MAP:
                run += SUP_MAP[s[p]]
                p += 1
            try:
                power = int(run)
                quals = True
            except ValueError:
                power = None
        else:
            m = re.match(r"\^\s*(?:\{?([-+]?\d+)\}?)", s[p:p + 8]) if p < len(s) and s[p] == "^" else None
            if m:
                power = int(m.group(1))
                p += m.end()
                quals = True
            elif base in POWER_BASES and kind == "alpha":
                m = re.match(r"[-−–]\d{1,2}(?!\d)", s[p:p + 4])
                m2 = re.match(rf"[{DIGCLS}]{{1,2}}(?![{DIGCLS}0-9])", s[p:p + 3])
                if m and (p + m.end() >= len(s) or not (s[p + m.end()].isalnum())):
                    power = int(m.group(0).replace("−", "-").replace("–", "-"))
                    p += m.end()
                    quals = True
                elif m2:
                    dn = _dig_norm(m2.group(0))
                    if base in UNSIGNED_POWER_BASES and dn.isdigit() and int(dn) <= 12:
                        power = int(dn)
                        p += m2.end()
                        quals = True
                    else:
                        pass
                else:
                    # spaced power: "mol -1", "mm 2"
                    q = p
                    while q < len(s) and s[q] in WS_CHARS:
                        q += 1
                    if q > p and q < len(s):
                        m3 = re.match(r"[-−–]\s*\d{1,2}(?!\d)", s[q:q + 6])
                        if m3:
                            txt = re.sub(r"\s", "", m3.group(0)).replace("−", "-").replace("–", "-")
                            power = int(txt)
                            p = q + m3.end()
                            quals = True
                        elif allow_spaced_digit and base in SPACED_DIGIT_BASES:
                            m4 = re.match(r"\d(?!\d)", s[q:q + 2])
                            if m4:
                                power = int(m4.group(0))
                                p = q + 1
                                quals = True
        if denominator:
            power = -1 if power is None else -power
            denominator = False
            quals = True
        pieces.append((base, power, kind))
        last_end = p
        if p >= len(s):
            break
        # loop continues only if a next base / slash follows; guarded at top
        nxt = s[p]
        if nxt == "/" or nxt in WS_CHARS or nxt.isalpha() or nxt == "°" or nxt == "Ω":
            continue
        break
    if not pieces:
        return None
    return (last_end, pieces, quals)


def _units_tex(pieces) -> str:
    parts = []
    buf = []

    def flush():
        if buf:
            parts.append(r"\mathrm{" + r"\,".join(buf) + "}")
            buf.clear()

    for base, power, kind in pieces:
        psuf = ("^{" + str(power) + "}") if power is not None else ""
        if kind == "deg":
            flush()
            suf = base[1:]
            parts.append(r"^{\circ}" + (r"\mathrm{" + suf + "}" if suf else ""))
        elif kind == "omega":
            flush()
            if base == "Ω":
                parts.append(r"\Omega" + psuf)
            else:
                parts.append(r"\mathrm{" + base[:-1] + r"}\Omega" + psuf)
        else:
            buf.append(base + psuf)
    flush()
    return r"\,".join(parts)


# ------------------------------------------------------- math sequence parse
_OP_CHARS = set("=<>≤≥≠∝+−-–—×÷*/^→⇌_")
_STRONG_OPS = {"=", "≤", "≥", "≠", "∝", "×", "÷", "^", "→", "⇌", "<", ">"}
_ATOM_VAR_TYPES = {"var", "greek", "func", "chem", "sqrt", "int"}


def _parse_atom(s, pos, subject, prev_type, prev_sep, depth=0):
    """Parse one math atom at pos. Returns (end, text, type) or None."""
    if pos >= len(s):
        return None
    ch = s[pos]
    is_chem = subject in (None, "Chemistry")
    # number (incl. leading-dot decimal, trailing % / unicode superscript)
    m = re.match(r"\d+(?:\.\d+)?|\.\d+", s[pos:pos + 24])
    if m:
        end = pos + m.end()
        if end < len(s) and s[end] == "%":
            end += 1
        while end < len(s) and s[end] in SUP_MAP:
            end += 1
        return (end, s[pos:end], "num")
    # radical / integral / plusminus prefixes
    if ch == "√":
        return (pos + 1, ch, "sqrt")
    if ch == "∫":
        return (pos + 1, ch, "int")
    if ch == "±" and prev_type in (None, "op"):
        return (pos + 1, ch, "symbol")
    if ch == "Ω":
        return (pos + 1, ch, "symbol")
    if ch == "°":
        end = pos + 1
        if end < len(s) and s[end] in "CF":
            end += 1
        return (end, s[pos:end], "symbol")
    if ch in GREEK_MAP:
        end = pos + 1
        while end < len(s) and (s[end] in SUB_MAP or s[end] in SUP_MAP):
            end += 1
        return (end, s[pos:end], "greek")
    if ch == "(" and depth < 3:
        # matching close paren on same line
        d = 0
        j = pos
        while j < len(s):
            if s[j] == "\n":
                return None
            if s[j] == "(":
                d += 1
            elif s[j] == ")":
                d -= 1
                if d == 0:
                    break
            j += 1
        if j >= len(s) or d != 0:
            return None
        inner = s[pos + 1:j].strip()
        if not inner:
            return None
        sub = _parse_seq(inner, 0, subject, depth + 1)
        if sub is None or sub["end"] != len(inner):
            return None
        return (j + 1, s[pos:j + 1], "paren")
    if ch == "[" and depth < 3:
        j = s.find("]", pos)
        if j < 0 or "\n" in s[pos:j]:
            return None
        content = s[pos + 1:j].strip()
        if not content:
            return None
        ok = False
        if is_chem:
            fm = _formula_match_at(content, 0, allow_no_digit=True)
            if fm and fm["end"] == len(content) and (
                    fm["has_digit"] or fm["charge"] or len(content) >= 2):
                ok = True
        if not ok:
            sub = _parse_seq(content, 0, subject, depth + 1)
            if sub is not None and sub["end"] == len(content) and sub["has_var"]:
                ok = True
        if not ok:
            return None
        return (j + 1, s[pos:j + 1], "bracket")
    if ch.isalpha():
        # --- letter run ---
        mrun = re.match(r"[A-Za-z]+", s[pos:])
        if not mrun:
            return None
        run = mrun.group(0)
        # function names (allow glued single-letter operand: sinx)
        for fn in FUNC_NAMES:
            if run.startswith(fn):
                rem = run[len(fn):]
                if rem == "" or len(rem) == 1:
                    return (pos + len(fn), fn, "func")
        # chemistry symbol tokens
        if is_chem and run in ("Kc", "Kp", "Kw", "Ka", "Kb"):
            return (pos + 2, run, "var")
        if is_chem and run == "pH":
            return (pos + 2, run, "var")
        # chemistry formula atom (needs digit or charge)
        if is_chem and ch.isupper():
            fm = _formula_match_at(s, pos, allow_no_digit=False)
            if fm:
                return (fm["end"], s[pos:fm["end"]], "chem")
        # unit atom after a number / another unit
        if prev_type in ("num", "unit"):
            pu = _unitseq_parse(s, pos)
            if pu and _boundary_after(s, pu[0]):
                return (pu[0], s[pos:pu[0]], "unit")
        if len(run) == 1:
            end = pos + 1
            # subscript: unicode run, _digits/_letters, or bare trailing 0 (x0)
            while end < len(s) and s[end] in SUB_MAP:
                end += 1
            if end < len(s) and s[end] == "_":
                msub = re.match(r"_[0-9]+|_[A-Za-z]+", s[end:end + 12])
                if msub:
                    end += msub.end()
            elif (end < len(s) and s[end] == "0"
                    and (end + 1 >= len(s) or not (s[end + 1].isalnum() or s[end + 1] == "_"))):
                end += 1
            while end < len(s) and s[end] in SUP_MAP:
                end += 1
            return (end, s[pos:end], "var")
        if len(run) == 2:
            # split into two single-letter variables only when glued to an
            # operator/start (u+at, E=mc^2) -- not a spaced English word
            if prev_sep in ("op", "none") or (
                    prev_sep == "start" and run not in STOPWORDS2):
                end = pos + 1
                while end < len(s) and s[end] in SUB_MAP:
                    end += 1
                while end < len(s) and s[end] in SUP_MAP:
                    end += 1
                return (end, s[pos:end], "var")
            return None
        return None
    return None


def _parse_seq(s, start, subject, depth=0):
    """Parse a maximal math-token sequence (no newlines inside)."""
    tokens = []          # list of (kind, text); kind 'op' or atom type
    pos = start
    last_end = start
    strong = False
    has_var = False
    last_was_op = True   # at start, treat as op-context for run splitting
    prev_type = None
    guard = 0
    while pos < len(s) and guard < 250:
        guard += 1
        had_space = False
        while pos < len(s) and s[pos] in WS_CHARS:
            pos += 1
            had_space = True
        if pos >= len(s):
            break
        ch = s[pos]
        if ch == "\n" or ch in ".?!;:\"'":
            break
        if ch in _OP_CHARS:
            if not tokens and ch not in "+-":
                break
            # peek: an atom must follow the operator (allow unary +/-/±)
            p2 = pos + 1
            while p2 < len(s) and s[p2] in WS_CHARS:
                p2 += 1
            if p2 >= len(s) or s[p2] == "\n":
                break
            if s[p2] in "+-−–±":
                p3 = p2 + 1
                while p3 < len(s) and s[p3] in WS_CHARS:
                    p3 += 1
                if p3 >= len(s) or s[p3] == "\n":
                    break
                p2 = p3
            peek = _parse_atom(s, p2, subject, "op", "op", depth)
            if peek is None:
                break
            if ch in _STRONG_OPS:
                strong = True
            tokens.append(("op", ch))
            pos += 1
            last_was_op = True
            prev_type = "op"
            continue
        if tokens and last_was_op:
            prev_sep = "op"
        elif not tokens:
            prev_sep = "start"
        elif had_space:
            prev_sep = "space"
        else:
            prev_sep = "none"
        atom = _parse_atom(s, pos, subject, prev_type, prev_sep, depth)
        if atom is None:
            break
        end, text, atype = atom
        tokens.append((atype, text))
        if atype in _ATOM_VAR_TYPES:
            has_var = True
        if atype in ("sqrt", "int"):
            strong = True
        if atype == "paren":
            inner = text[1:-1]
            if any(c.isalpha() or c in GREEK_MAP for c in inner):
                has_var = True
        if atype == "bracket":
            has_var = True
        prev_type = atype
        last_was_op = False
        pos = end
        last_end = end
    if not tokens:
        return None
    return {"end": last_end, "text": s[start:last_end], "tokens": tokens,
            "strong": strong, "has_var": has_var}


# ------------------------------------------------------------- convert_math
_DELTA_RE = re.compile(r"[Δ∆]([A-Z])(°|º)?([a-z])?")


def _convert_math(s: str, subject) -> str:
    is_chem = subject in (None, "Chemistry")
    s = (s.replace(" ", " ").replace(" ", " ")
           .replace(" ", " ").replace(" ", " ")
           .replace(" ", "").replace("−", "-")
           .replace("–", "-").replace("—", "-"))
    placeholders = []

    def stash(tex):
        placeholders.append(tex)
        return f"\x00{len(placeholders) - 1}\x00"

    def delta_repl(m):
        letter, deg, sub = m.group(1), m.group(2), m.group(3)
        if sub and not deg and sub != "f":
            return m.group(0)
        tex = r"\Delta " + letter
        if deg:
            tex += r"^{\circ}"
        if sub:
            tex += "_{" + sub + "}"
        return stash(tex)

    s = _DELTA_RE.sub(delta_repl, s)
    if is_chem:
        s = re.sub(r"\b(Kc|Kp|Kw|Ka|Kb)\b",
                   lambda m: stash("K_" + "{" + m.group(1)[1] + "}"), s)
    # chemistry formulae -> stashed \mathrm{...}
    if is_chem:
        out = []
        i = 0
        while i < len(s):
            fm = None
            if (s[i].isupper() or s[i] == "(") and _boundary_before(s, i):
                fm = _formula_match_at(s, i, allow_no_digit=False)
            if fm:
                end = fm["end"]
                tex = fm["tex"]
                st = _match_state(s, end)
                if st:
                    end, st_tex = st
                    tex = tex + st_tex
                out.append(stash(tex))
                i = end
            else:
                out.append(s[i])
                i += 1
        s = "".join(out)
    s = re.sub(r"\bsqrt\b\s*", "√", s)
    s = re.sub(r"\b(log|ln)(\d+)", r"\1_{\2}", s)
    # unicode super/subscripts
    def sup_repl(m):
        return "^{" + "".join(SUP_MAP.get(c, c) for c in m.group(0)) + "}"

    def sub_repl(m):
        return "_{" + "".join(SUB_MAP.get(c, c) for c in m.group(0)) + "}"

    s = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺ⁿⁱ]+", sup_repl, s)
    s = re.sub(r"[₀₁₂₃₄₅₆₇₈₉₋₊ₐₑₓₕₖₗₘₙₒₚᵣₛₜᵤᵥ]+", sub_repl, s)
    # square-root operands (repeat for nesting)
    for _ in range(4):
        s2 = re.sub(
            r"√\s*(\([^()]*\)|\d+(?:\.\d+)?|[A-Za-zα-ωΑ-Ω∆θλμπσφ])",
            r"\\sqrt{\1}", s)
        if s2 == s:
            break
        s = s2
    # degree-C handled before generic degree
    s = re.sub(r"°([CF])", r"^{\\circ}\\mathrm{\1}", s)
    s = s.replace("°", r"^{\circ}")
    for ch, cmd in list(GREEK_MAP.items()) + list(OPS_MAP.items()):
        if ch in s:
            s = s.replace(ch, cmd)
    s = s.replace("%", r"\%")
    # function names -> commands (sin x -> \sin x); spans reaching here are
    # already validated math-token sequences, so these words are functions
    s = re.sub(r"(?<![A-Za-z])(arcsin|arccos|arctan|sinh|cosh|tanh|sin|cos|tan|sec|csc|cot|log|ln|exp)(?![A-Za-z])",
               r"\\\1 ", s)
    # bare subscript-0 variables: x0 -> x_{0}
    s = re.sub(r"(?<![A-Za-z0-9_\\])([A-Za-z])0(?![0-9A-Za-z])", r"\1_{0}", s)
    # power / subscript grouping: ^x -> ^{x}, _0 -> _{0}, ]2 -> ]^{2}, )2 -> )^{2}
    s = re.sub(r"\^\s*(\\[a-zA-Z]+|\x00\d+\x00|-?\d+(?:\.\d+)?|[A-Za-z])",
               r"^{\1}", s)
    s = re.sub(r"_\s*(\\[a-zA-Z]+|\x00\d+\x00|-?\d+(?:\.\d+)?|[A-Za-z]+)",
               r"_{\1}", s)
    s = re.sub(r"([\])])(\d{1,2})(?![\d])", r"\1^{\2}", s)
    # unit sequences -> \mathrm{...}
    s = _convert_units(s)
    # fractions a/b -> \frac{a}{b} (repeat for chains)
    s = _convert_fracs(s)
    # restore placeholders
    def restore(m):
        idx = int(m.group(1))
        return placeholders[idx] if idx < len(placeholders) else m.group(0)

    s = re.sub(r"\x00(\d+)\x00", restore, s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\s+([)\],])", r"\1", s)
    s = re.sub(r"([(\[])\s+", r"\1", s)
    return s.strip()


def _frac_repl(m, whole):
    txt = m.group(0)
    return txt  # placeholder replaced by _convert_units-order pass below


def _convert_units(s: str) -> str:
    out = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\":
            m = re.match(r"\\[a-zA-Z]+", s[i:])
            if m:
                out.append(m.group(0))
                i += m.end()
                continue
            out.append(ch)
            i += 1
            continue
        if ch.isalpha() or ch in ("Ω", "°"):
            # find prev meaningful char
            prev = ""
            j = len(out) - 1
            while j >= 0 and out[j] == " ":
                j -= 1
            if j >= 0:
                prev = out[j][-1] if out[j] else ""
            pu = _unitseq_parse(s, i, allow_spaced_digit=True)
            if pu and _boundary_after(s, pu[0]):
                end, pieces, quals = pu
                # the trailing letter check: bases must not be mid-word
                nxt = s[end] if end < len(s) else ""
                if not (nxt.isalpha() or nxt == "_"):
                    # Accept a powered/slashed unit only in a value-like
                    # position (after a digit, operator, opener, closing
                    # power brace or a chem placeholder) -- never glued
                    # after a variable letter (sigma A T^4 must not become
                    # units). A plain unit is accepted after a digit.
                    accept = False
                    if prev.isdigit() or prev == "\x00":
                        accept = True
                    elif prev == "":
                        accept = quals
                    elif quals and prev in "=<>+*/([,),}]":
                        accept = True
                    if accept:
                        out.append(_units_tex(pieces))
                        i = end
                        continue
            out.append(ch)
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _convert_fracs(s: str) -> str:
    atom = (r"(?:\\mathrm\{[^}]*\}|\x00\d+\x00|\\[a-zA-Z]+(?:\{[^}]*\})?"
            r"|\([^()]*\)|\[[^\]]*\]|\d+(?:\.\d+)?|[A-Za-z])"
            r"(?:\^\{[^}]+\})?")
    pat = re.compile(rf"({atom})\s*/\s*({atom})")
    for _ in range(8):
        s2 = pat.sub(lambda m: r"\frac{" + m.group(1) + "}{" + m.group(2) + "}", s, count=1)
        if s2 == s:
            break
        s = s2
    return s


# ---------------------------------------------------------------- detectors
def _det_chem_equation(s, i, subject):
    if subject not in (None, "Chemistry"):
        return None
    is_chem = True
    pos = i
    terms = []
    joiners = []
    while True:
        save = pos
        while pos < len(s) and s[pos] in WS_CHARS:
            pos += 1
        coeff_tex = ""
        m = re.match(r"\d+(?:\.\d+)?|_+", s[pos:pos + 12])
        coeff_end = pos
        if m:
            q = pos + m.end()
            while q < len(s) and s[q] in WS_CHARS:
                q += 1
            if q < len(s) and (s[q].isupper() or s[q] == "(" or s[q] == "•"):
                coeff_tex = (r"\underline{\hspace{1cm}}" if m.group(0).startswith("_")
                             else m.group(0))
                coeff_end = q
        bullet_pre = False
        if coeff_end < len(s) and s[coeff_end] == "•":
            bullet_pre = True
            coeff_end += 1
            while coeff_end < len(s) and s[coeff_end] in WS_CHARS:
                coeff_end += 1
        fm = _formula_match_at(s, coeff_end, allow_no_digit=True)
        if not fm:
            if not terms:
                return None
            pos = save
            break
        pos = fm["end"]
        tex = coeff_tex + (r"^{\bullet}" if bullet_pre else "") + fm["tex"]
        if pos < len(s) and s[pos] == "•":
            tex += r"^{\bullet}"
            pos += 1
        st = _match_state(s, pos)
        if st:
            pos, st_tex = st
            tex += st_tex
        terms.append(tex)
        save2 = pos
        while pos < len(s) and s[pos] in WS_CHARS:
            pos += 1
        if pos < len(s) and s[pos] in "+→⇌\uf083":
            jch = s[pos]
            joiners.append(jch)
            pos += 1
            continue
        pos = save2
        break
    if len(terms) < 2 or not any(j in "→⇌\uf083" for j in joiners):
        return None
    if not _boundary_after(s, pos):
        return None
    join_tex = {"+": " + ", "→": r" \rightarrow ", "⇌": r" \rightleftharpoons ",
                "\uf083": r" \rightleftharpoons "}
    tex = terms[0]
    for jch, term in zip(joiners, terms[1:]):
        tex += join_tex.get(jch, " + ") + term
    # trailing DeltaH = value unit, e.g. "... ΔH = −26.6 kJ"
    save = pos
    j = pos
    while j < len(s) and s[j] in WS_CHARS:
        j += 1
    if j < len(s) and s[j] in "Δ∆":
        seq = _parse_seq(s, j, subject)
        if seq and seq["strong"] and "=" in seq["text"]:
            tex += " " + _convert_math(seq["text"], subject)
            pos = seq["end"]
            return (pos, tex)
    return (pos, tex)


def _det_sci(s, i, subject):
    if not s[i].isdigit():
        return None
    m = re.match(r"(\d+(?:\.\d+)?)\s*(?:×|x|\*)\s*10", s[i:i + 40])
    if not m:
        # bare 10^power
        m2 = re.match(r"10(?:\^\s*[-+]?\d+|[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)", s[i:i + 20])
        if not m2:
            return None
        raw = m2.group(0)
        pm = re.search(r"\^\s*([-+]?\d+)|([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)$", raw)
        if pm.group(1):
            power = pm.group(1)
        else:
            power = "".join(SUP_MAP.get(c, c) for c in pm.group(2))
        end = i + m2.end()
        tex = "10^{" + power + "}"
        return _sci_units(s, end, tex)
    rest = s[i + m.end():i + m.end() + 16]
    pm = re.match(r"\^\s*[-+]?\d+|[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+|\s*[-−–]\s*\d+|\s\d+", rest)
    if not pm:
        return None
    ptxt = pm.group(0).strip()
    if ptxt.startswith("^"):
        power = re.sub(r"[\^\s]", "", ptxt)
    elif ptxt[0] in SUP_MAP:
        power = "".join(SUP_MAP.get(c, c) for c in ptxt)
    else:
        power = re.sub(r"\s", "", ptxt).replace("−", "-").replace("–", "-")
    end = i + m.end() + pm.end()
    tex = m.group(1) + r"\times10^{" + power + "}"
    return _sci_units(s, end, tex)


def _sci_units(s, end, tex):
    pu = _unitseq_parse(s, end)
    if pu and _boundary_after(s, pu[0]):
        e2, pieces, _q = pu
        ut = _units_tex(pieces)
        if ut.startswith("^{"):
            tex += ut
        else:
            tex += r"\," + ut
        end = e2
    if end < len(s) and (s[end].isalnum() or s[end] == "_"):
        return None
    return (end, tex)


def _det_value_unit(s, i, subject):
    m = re.match(r"\d+(?:\.\d+)?|\.\d+", s[i:i + 24])
    if not m:
        return None
    end = i + m.end()
    pu = _unitseq_parse(s, end, allow_spaced_digit=True)
    if not pu:
        return None
    e2, pieces, quals = pu
    if not quals or not _boundary_after(s, e2):
        return None
    ut = _units_tex(pieces)
    num = m.group(0)
    tex = num + (ut if ut.startswith("^{") else r"\," + ut)
    return (e2, tex)


def _det_fraction(s, i, subject):
    # (expr)/(expr)
    m = re.match(r"\(([^()\n]*)\)[ \t    ]*/[ \t    ]*\(([^()\n]*)\)", s[i:i + 200])
    if m:
        ok = True
        for inner in (m.group(1), m.group(2)):
            inner = inner.strip()
            if not inner:
                ok = False
                break
            sub = _parse_seq(inner, 0, subject)
            if sub is None or sub["end"] != len(inner):
                if _formula_match_at(inner, 0, allow_no_digit=True) is None:
                    ok = False
                    break
        if ok:
            return (i + m.end(), _convert_math(m.group(0), subject))
    # bracket/bracket (chemistry Kc expressions, standalone)
    if subject in (None, "Chemistry"):
        m = re.match(r"\[[^\]\n]*\][ \t    ]*/[ \t    ]*\[[^\]\n]*\](?:\^\d+|\d)?", s[i:i + 200])
        if m:
            return (i + m.end(), _convert_math(m.group(0), subject))
    # atom/atom (not a date chain)
    atom = rf"(?:\d+(?:\.\d+)?|[A-Za-z]|[α-ωΑ-Ω∆Δθλμπσφ])(?:\{{|\^[-+]?\d+|[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺])?"
    m = re.match(rf"({atom})[ \t    ]*/[ \t    ]*({atom})", s[i:i + 60])
    if m:
        # letter/letter acronyms (B/D, A/S ...) are prose, not fractions;
        # Greek-involving forms (λ/T) and number forms stay mathy
        n1, n2 = m.group(1)[0], m.group(2)[0]
        if n1.isascii() and n1.isalpha() and n2.isascii() and n2.isalpha():
            return None
        end = i + m.end()
        # date guards: digit/digit/digit chains are prose dates
        if end < len(s) and s[end] == "/":
            return None
        if i > 0 and s[i - 1] == "/":
            return None
        if end < len(s) and (s[end].isalnum() or s[end] == "_"):
            return None
        return (end, _convert_math(m.group(0), subject))
    return None


def _det_equation(s, i, subject):
    window = s[i:i + 120]
    if not any(c in window for c in "=≤≥≠∝×÷^√∫→⇌<"):
        return None
    seq = _parse_seq(s, i, subject)
    if seq is None:
        return None
    atoms = [t for t in seq["tokens"] if t[0] != "op"]
    if not (seq["strong"] and seq["has_var"] and len(atoms) >= 2):
        return None
    if len(seq["text"]) < 3:
        return None
    if not _boundary_after(s, seq["end"]):
        # allow sentence punctuation right after (boundary_after only
        # rejects alphanumerics, so this is a word-continuation guard)
        return None
    return (seq["end"], _convert_math(seq["text"], subject))


def _det_chem_formula(s, i, subject):
    if subject not in (None, "Chemistry"):
        return None
    fm = _formula_match_at(s, i, allow_no_digit=False)
    if not fm:
        return None
    end = fm["end"]
    tex = fm["tex"]
    st = _match_state(s, end)
    if st:
        end, st_tex = st
        tex += st_tex
    return (end, tex)


def _det_delta(s, i, subject):
    if s[i] not in "Δ∆":
        return None
    m = re.match(r"[Δ∆]([A-Z])(°|º)?([a-z])?", s[i:i + 6])
    if not m:
        # Δ followed by a single greek/variable: Δx, ΔT handled above (T is
        # [A-Z]); Δθ etc:
        m2 = re.match(r"[Δ∆]([α-ωΑ-Ωθλμπσφω])", s[i:i + 4])
        if m2:
            return (i + m2.end(), r"\Delta " + _convert_math(m2.group(1), subject))
        return None
    letter, deg, sub = m.group(1), m.group(2), m.group(3)
    if sub and not deg and sub != "f":
        # e.g. ΔHf only with the f kept attached is fine; ΔHa.. is prose-ish
        if sub not in "f":
            end = i + 2 + (1 if deg else 0)
            if not _boundary_after(s, end):
                return None
            tex = r"\Delta " + letter + (r"^{\circ}" if deg else "")
            return (end, tex)
    end = i + m.end()
    tex = r"\Delta " + letter
    if deg:
        tex += r"^{\circ}"
    if sub:
        tex += "_{" + sub + "}"
    if not _boundary_after(s, end):
        return None
    return (end, tex)


def _det_unitseq(s, i, subject):
    pu = _unitseq_parse(s, i)
    if not pu:
        return None
    end, pieces, quals = pu
    if not quals or not _boundary_after(s, end):
        return None
    if re.fullmatch(r"[A-Z](?:/[A-Z])+", s[i:end]):
        return None
    return (end, _units_tex(pieces))


def _det_unicode_script(s, i, subject):
    m = re.match(r"[A-Za-zα-ωΑ-Ω∆Δθλμπσφω0-9°/−⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺₀₁₂₃₄₅₆₇₈₉₋₊]+", s[i:i + 60])
    if not m:
        return None
    tok = m.group(0)
    if not any(c in SUP_MAP or c in SUB_MAP for c in tok):
        return None
    if tok.startswith("/") or tok.endswith("/"):
        return None
    if not any(c.isalnum() or c in GREEK_MAP for c in tok):
        return None
    return (i + m.end(), _convert_math(tok, subject))


def _det_power(s, i, subject):
    m = re.match(r"(?:\([^()\n]*\)|\d+(?:\.\d+)?|[A-Za-z]|[α-ωΑ-Ω∆θλμπσφ])\s*\^\s*\{?[-+]?(?:\d+(?:\.\d+)?|[A-Za-z])\}?", s[i:i + 60])
    if m and "^" in m.group(0):
        if not _boundary_after(s, i + m.end()):
            return None
        return (i + m.end(), _convert_math(m.group(0), subject))
    m = re.match(r"[A-Za-z](?:_\d+|_[A-Za-z]+)", s[i:i + 20])
    if m:
        return (i + m.end(), _convert_math(m.group(0), subject))
    return None


def _det_vector(s, i, subject):
    if subject == "Chemistry":
        return None
    m = re.match(r"[A-Za-zα-ωΑ-Ωθλμπσφω](?:⃗|→)", s[i:i + 4])
    if m:
        letter = m.group(0)[0]
        tex = r"\vec{" + _convert_math(letter, subject) + "}"
        return (i + m.end(), tex)
    return None


def _det_function(s, i, subject):
    m = re.match(r"(arcsin|arccos|arctan|sinh|cosh|tanh|sin|cos|tan|sec|csc|cot|log|ln|exp|sqrt)(?![A-Za-z])", s[i:i + 12])
    if not m:
        return None
    end = i + m.end()
    # optional power: sin^2 x
    mend = end
    mp = re.match(r"\s*\^\s*\{?[-+]?(?:\d+|[A-Za-z])\}?", s[end:end + 12])
    if mp:
        mend = end + mp.end()
    # optional log base digit
    if m.group(1) in ("log", "ln"):
        mb = re.match(r"\d+", s[mend:mend + 4])
        if mb:
            mend += mb.end()
    # operand: paren group / number / greek / single var
    j = mend
    while j < len(s) and s[j] in WS_CHARS:
        j += 1
    if j >= len(s):
        return None
    atom = _parse_atom(s, j, subject, "func", "space")
    if atom is None:
        return None
    if atom[2] in ("num", "var", "greek") and not _boundary_after(s, atom[0]):
        return None
    func_tex_raw = s[i:atom[0]]
    return (atom[0], _convert_math(func_tex_raw, subject))


def _det_symbol(s, i, subject):
    ch = s[i]
    if ch == "√":
        j = i + 1
        while j < len(s) and s[j] in WS_CHARS:
            j += 1
        atom = _parse_atom(s, j, subject, None, "space")
        if atom:
            return (atom[0], _convert_math(s[i:atom[0]], subject))
        return None
    if ch == "±":
        j = i + 1
        while j < len(s) and s[j] in WS_CHARS:
            j += 1
        atom = _parse_atom(s, j, subject, None, "space")
        if atom:
            return (atom[0], _convert_math(s[i:atom[0]], subject))
        return None
    if ch in GREEK_MAP or ch == "Ω":
        return (i + 1, _convert_math(ch, subject))
    if ch == "∞":
        return (i + 1, r"\infty")
    return None


def _det_kc(s, i, subject):
    if subject == "Physics":
        return None
    m = re.match(r"(Kc|Kp|Kw|Ka|Kb)\b", s[i:i + 4])
    if m:
        return (i + m.end(), "K_{" + m.group(1)[1] + "}")
    return None


_DETECTORS = [
    _det_chem_equation,
    _det_sci,
    _det_value_unit,
    _det_equation,
    _det_fraction,
    _det_chem_formula,
    _det_delta,
    _det_unitseq,
    _det_unicode_script,
    _det_power,
    _det_vector,
    _det_function,
    _det_symbol,
    _det_kc,
]


def _is_mark_bracket(s: str, i: int, end: int) -> bool:
    """True when s[i:end] is the digit-ish content of a [...] mark shell
    such as [1], [1/2], [2 max] -- markscheme punctuation, not math."""
    a = i - 1
    while a >= 0 and s[a] == " ":
        a -= 1
    b = end
    while b < len(s) and s[b] == " ":
        b += 1
    if a < 0 or b >= len(s) or s[a] != "[" or s[b] != "]":
        return False
    content = s[a + 1:b]
    return bool(re.fullmatch(r"[\d\s./×x*^+\-−–]+", content))


def _texify_chunk(s: str, subject) -> str:
    out = []
    i = 0
    while i < len(s):
        matched = None
        if _boundary_before(s, i):
            for det in _DETECTORS:
                r = det(s, i, subject)
                if r and r[0] > i:
                    matched = r
                    break
        if matched and _is_mark_bracket(s, i, matched[0]):
            matched = None
        if matched:
            end, tex = matched
            out.append(r"\(" + tex + r"\)")
            i = end
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def texify(text, subject=None):
    """Wrap math spans in plain Physics/Chemistry text with \\( ... \\).

    subject: 'Physics', 'Chemistry', or None (both rule sets, conservative).
    Existing LaTeX spans are preserved byte-identical. Non-math text is
    returned byte-identical.
    """
    if not text or not isinstance(text, str):
        return text
    out = []
    last = 0
    for m in PROTECTED_RE.finditer(text):
        if m.start() > last:
            out.append(_texify_chunk(text[last:m.start()], subject))
        out.append(m.group(0))
        last = m.end()
    if last < len(text):
        out.append(_texify_chunk(text[last:], subject))
    return "".join(out)


# --------------------------------------------------------------- record glue
def _texify_ms_value(v, subject):
    if isinstance(v, str):
        return texify(v, subject)
    return v


def texify_record(record: dict) -> dict:
    subject = record.get("subject")
    rec = copy.deepcopy(record)
    if isinstance(rec.get("stem_text"), str):
        rec["stem_text"] = texify(rec["stem_text"], subject)
    for p in rec.get("parts") or []:
        if isinstance(p, dict) and isinstance(p.get("text"), str):
            p["text"] = texify(p["text"], subject)
    ms = rec.get("markscheme")
    if isinstance(ms, dict) and isinstance(ms.get("parts"), dict):
        for k, v in list(ms["parts"].items()):
            ms["parts"][k] = _texify_ms_value(v, subject)
    return rec


def _output_record(orig: dict, new: dict) -> dict:
    return {
        "id": orig.get("id"),
        "stem": new.get("stem_text") or "",
        "parts": new.get("parts") or [],
        "markscheme": new.get("markscheme") or {},
    }


def _field_pairs(orig: dict, new: dict):
    pairs = []
    pairs.append((orig.get("stem_text") or "", new.get("stem_text") or ""))
    op = orig.get("parts") or []
    np_ = new.get("parts") or []
    for o, n in zip(op, np_):
        if isinstance(o, dict) and isinstance(n, dict):
            pairs.append((o.get("text") or "", n.get("text") or ""))
    oms = ((orig.get("markscheme") or {}).get("parts") or {})
    nms = ((new.get("markscheme") or {}).get("parts") or {})
    if isinstance(oms, dict) and isinstance(nms, dict):
        for k in oms:
            if isinstance(oms.get(k), str):
                pairs.append((oms[k], nms.get(k) or ""))
    return pairs


_STRIP_RE = re.compile(
    r"\$\$.*?\$\$|\\\[.*?\\\]|\\\(.*?\\\)|\$(?:(?!\$\$|\n\s*\n).)*?\$(?!\$)",
    re.S)


def _strip_math(text: str) -> str:
    return _STRIP_RE.sub("", text)


_NEW_SPAN_RE = re.compile(r"\\\(.*?\\\)", re.S)


def _prose_preserved(orig: str, new: str) -> bool:
    """Non-math prose segments of `new` (text outside \\( ... \\) spans)
    must appear byte-identical, in order, in `orig`. Protected $...$
    spans are inside the prose pieces, so they are checked byte-identical
    too."""
    pieces = _NEW_SPAN_RE.split(new)
    if not pieces:
        return orig == new
    pos = 0
    for idx, piece in enumerate(pieces):
        if piece == "":
            continue
        if idx == 0:
            if not orig.startswith(piece):
                return False
            pos = len(piece)
        else:
            found = orig.find(piece, pos)
            if found < 0:
                return False
            pos = found + len(piece)
    return True


def _balanced(text: str) -> bool:
    return text.count(r"\(") == text.count(r"\)")


# --------------------------------------------------------------- spot checks
# (category, record id, locator) locator: ("stem",) | ("part_contains", s)
# | ("ms_contains", s)
SPOT_CHECKS = [
    ("Chemistry — combustion / H2O equation",
     "CHEM-HL-2025-05-TZ2-P1A-Q20", ("stem",)),
    ("Chemistry — enthalpy change ΔH = value with kJ unit (nearest plain "
     "ΔH text; Hess/Born-Haber cycle diagrams are image-stripped in master)",
     "PESTLE-CHMLEG-17N.1.SL.TZ0.13", ("stem_contains", "ΔH")),
    ("Chemistry — equilibrium constant calc [X] brackets",
     "CHEM-HL-2025-05-TZ3-P1B-Q01", ("part_contains", "K =")),
    ("Physics — SHM equation",
     "PHYS-HL-2026-05-TZ3-P1A-Q17", ("stem",)),
    ("Physics — circuit calc with Ω units (markscheme)",
     "PESTLE-PHYLEG-17M.3.SL.TZ2.2", ("ms_contains", "Ω")),
    ("Physics — radiation law L ∝ T⁴ (markscheme)",
     "PRED-RDA-PHYS-HL-SET2-1B-Q01", ("ms_contains", "∝")),
    ("Chemistry — combustion enthalpy, state symbols (g)/(l)",
     "CHEM-HL-2025-05-TZ3-P2-Q09", ("part_contains", "C2H5OH")),
    ("Physics — fraction λ/T and unit rate m s-1 (markscheme)",
     "PHYS-SL-2025-05-TZ3-P2-Q02", ("ms_contains", "λ/T")),
]


def _locate_text(record: dict, locator):
    kind = locator[0]
    if kind == "stem":
        return record.get("stem_text") or ""
    if kind == "stem_contains":
        t = record.get("stem_text") or ""
        return t
    if kind == "part_contains":
        needle = locator[1]
        for p in record.get("parts") or []:
            if isinstance(p, dict) and needle in (p.get("text") or ""):
                return p["text"]
        parts = record.get("parts") or []
        return parts[0].get("text", "") if parts and isinstance(parts[0], dict) else ""
    if kind == "ms_contains":
        needle = locator[1]
        parts = ((record.get("markscheme") or {}).get("parts") or {})
        for v in parts.values():
            if isinstance(v, str) and needle in v:
                return v
        for v in parts.values():
            if isinstance(v, str) and v:
                return v
        return ""
    return ""


HARD_CASES = [
    "Layout-garbled spaced formulae/equations are NOT joined (conservative): "
    "`H 2 O`, `Fe 2 O 3`, `Δ H f`, and MS equations split one token per line "
    "(e.g. `L = σ A T 4` over newlines in PESTLE-PHYLEG-17M.3.SL.TZ2.11) are "
    "left as plain text apart from isolated symbols; no math span crosses a newline.",
    "Spaced powers inside an otherwise detected span are normalised "
    "(`mol -1` -> mol^{-1}, `mm 2` -> mm^{2} after a value); a standalone "
    "`mol -1` with no value is also wrapped, but spaced-digit joins are not "
    "invented for ordinary prose numbers.",
    "Private-use glyph U+F083 between chemistry formulae is treated as the "
    "equilibrium arrow (⇌) — seen in 2025 papers (e.g. CHEM-HL-2026-05-TZ3-P1A-Q30). "
    "Other PUA glyphs are left untouched.",
    "`∆HÖ` (degree sign garbled as Ö in some OCR text) and similar single-glyph "
    "corruptions are not repaired (Δ may wrap alone and Ö stays as text); "
    "only ΔH/ΔS/ΔG with a real ° get the ^\\circ treatment. Hess/Born-Haber "
    "cycle records are mostly unchanged: their formulae/values were stripped "
    "to images or blanks in the master, or their MS equations are already "
    "$...$ LaTeX.",
    "Radical • formulae (Cl•, •CH3) inside a detected chem equation get "
    "^{\\bullet}; otherwise they fall back to per-formula wrapping.",
    "Blank coefficients (`__ C2H5OH + __ O2 → ...`) become "
    "\\underline{\\hspace{1cm}} inside a detected chem equation.",
    "Caret-less charge ambiguity: single-element ions follow the spec "
    "(Fe3+ -> ^{3+}); common flattened multi-element ions use a small "
    "dictionary (SO42-, CO32-, NO3- ...). Unlisted flattened forms keep "
    "their digits as subscripts with a magnitude-1 charge.",
    "Percentages are only wrapped when inside an already-mathy span "
    "(`50 %` in prose stays prose); inside math they become \\%.",
    "Already-LaTeX spans ($...$, $$...$$, \\mathrm{...}) are preserved "
    "byte-identical — many markscheme texts are already texified upstream.",
    "Bare LaTeX fragments whose $ delimiters were dropped upstream "
    "(\\Delta G^{...}, \\mathrm{CuSO}_{4}) are protected byte-identical "
    "rather than re-wrapped, so a fragment is never split across a new "
    "\\( ... \\) boundary.",
    "Diagram-caption token runs in stems (e.g. `45° v = 2.0 m s-1 D = 1.80 m P`) "
    "can be wrapped as one equation span because the tokens alternate "
    "legally; no tokens are invented or rejoined, but the caption is not "
    "split into separate equations.",
]


def build_summary(stats, spot_results, master_rel, out_rel):
    lines = []
    lines.append("# Texify — Physics + Chemistry (physchem lane)")
    lines.append("")
    lines.append("Pre-processing lane output: plain-text math spans in stem / "
                 "parts / markscheme parts wrapped as `\\( ... \\)`. "
                 "Non-math text is byte-identical; existing LaTeX spans are "
                 "preserved byte-identical. Parallel lanes (Maths / Bio+rest / "
                 "Eco+BM+Psych+Languages) produce sibling files for later merge.")
    lines.append("")
    lines.append(f"- Master input (read-only): `{master_rel}`")
    lines.append(f"- Outputs (changed-only): `{out_rel}/physics.jsonl`, "
                 f"`{out_rel}/chemistry.jsonl`")
    lines.append("- Script: `pipeline/texify/physchem/texify_physchem.py` "
                 "(`texify(text, subject=None)` reusable)")
    lines.append("")
    lines.append("## Counts")
    lines.append("")
    lines.append("| Subject | scanned | changed (written) | unchanged |")
    lines.append("|---|---|---|---|")
    for subj in ("Physics", "Chemistry"):
        st = stats.get(subj, {})
        lines.append(f"| {subj} | {st.get('total', 0)} | {st.get('changed', 0)} | "
                     f"{st.get('unchanged', 0)} |")
    lines.append("")
    lines.append("## Method (summary)")
    lines.append("")
    lines.append("- Protected spans (never touched): `$...$`, `$$...$$`, "
                 "`\\[...\\]`, `\\(...\\)`, `\\begin..\\end`, markdown "
                 "links/images, URLs, stray `\\command` tokens.")
    lines.append("- Chemistry: chem equations (formulae + `+`/`→`/`⇌`, "
                 "coefficients, state symbols as `\\mathrm{(g)}` etc.), "
                 "standalone formulae `H2O`/`SO4^2-`/`Fe3+` -> "
                 "`\\mathrm{H_2O}`, `\\mathrm{SO_4}^{2-}`, `\\mathrm{Fe}^{3+}`, "
                 "`[X]` concentration brackets, ΔH/ΔS/ΔG terms, Kc/Kp.")
    lines.append("- Physics/general: equations with `=`/inequalities, "
                 "unicode super/subscripts (`x²`, `10⁻³`, `H₂O`, `x₀²`), "
                 "`∫√πΔθλμσφ≤≥≠±×÷∞→∝` symbols, powers/log/exp, sci notation "
                 "`2.5×10^4`, fractions `a/b`, `(expr)/(expr)` -> `\\frac`, "
                 "value+unit quantities only when mathy (powered/slashed/"
                 "Ω/°C units -> `\\mathrm{m\\,s^{-2}}` style), vectors `\\vec{V}`.")
    lines.append("- Conservative guards: dates (`12/05/2026`) never become "
                 "fractions, `[1]` mark references never become brackets, "
                 "`%` only inside math spans, no spans across newlines, "
                 "spaced/garbled formulae are not rejoined.")
    lines.append("")
    lines.append("## Validation")
    lines.append("")
    lines.append("- JSONL parse of both outputs (read-back) — asserted in script.")
    lines.append("- Balanced delimiters: `\\(` count == `\\)` count on every "
                 "texified field — asserted in script.")
    lines.append("- Prose-unchanged: prose segments outside `\\( ... \\)` "
                 "spans in the texified text appear byte-identical and in "
                 "order in the original (alignment check, asserted in script "
                 "for every field; protected `$...$` spans lie inside those "
                 "segments and are therefore also checked byte-identical).")
    lines.append("- Idempotence on spot-checks: `texify(texify(x)) == texify(x)` "
                 "— asserted in script.")
    lines.append("- Command: `python3 pipeline/texify/physchem/texify_physchem.py` "
                 "(assertions must pass; exit code reported by the lane runner).")
    lines.append("")
    lines.append("## Spot-checks (before / after)")
    lines.append("")
    for cat, rid, before, after in spot_results:
        lines.append(f"### {cat} — `{rid}`")
        lines.append("")
        lines.append("Before:")
        lines.append("")
        lines.append("```text")
        lines.append(before[:900])
        lines.append("```")
        lines.append("")
        lines.append("After:")
        lines.append("")
        lines.append("```text")
        lines.append(after[:900])
        lines.append("```")
        lines.append("")
    lines.append("## Hard cases")
    lines.append("")
    for hc in HARD_CASES:
        lines.append(f"- {hc}")
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[3]
    ap.add_argument("--master", default=str(root / "data/master/questions.jsonl"))
    ap.add_argument("--out-dir", default=str(root / "data/texify"))
    ap.add_argument("--limit", type=int, default=0,
                    help="debug: max records per subject (0 = all)")
    ap.add_argument("--no-summary", action="store_true")
    args = ap.parse_args(argv)

    master = Path(args.master)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {"Physics": out_dir / "physics.jsonl",
             "Chemistry": out_dir / "chemistry.jsonl"}
    handles = {k: open(v, "w", encoding="utf-8") for k, v in files.items()}
    stats = {s: {"total": 0, "changed": 0, "unchanged": 0}
             for s in ("Physics", "Chemistry")}
    spot_ids = {rid for _c, rid, _l in SPOT_CHECKS}
    spot_records = {}
    try:
        with open(master, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                subj = rec.get("subject")
                if subj not in files:
                    continue
                if args.limit and stats[subj]["total"] >= args.limit:
                    continue
                stats[subj]["total"] += 1
                if rec.get("id") in spot_ids:
                    spot_records[rec["id"]] = rec
                new = texify_record(rec)
                # validation: balanced + prose-unchanged on every field
                for o_text, n_text in _field_pairs(rec, new):
                    assert _balanced(n_text), (rec.get("id"), n_text[:200])
                    assert _prose_preserved(o_text, n_text), (
                        rec.get("id"), o_text[:300], n_text[:300])
                changed = any(o != n for o, n in _field_pairs(rec, new))
                if changed:
                    stats[subj]["changed"] += 1
                    handles[subj].write(
                        json.dumps(_output_record(rec, new), ensure_ascii=False) + "\n")
                else:
                    stats[subj]["unchanged"] += 1
    finally:
        for h in handles.values():
            h.close()

    # read-back JSONL parse validation
    for subj, path in files.items():
        n = 0
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    d = json.loads(line)
                    assert {"id", "stem", "parts", "markscheme"} <= set(d), d
                    n += 1
        assert n == stats[subj]["changed"], (subj, n, stats[subj])

    spot_results = []
    for cat, rid, loc in SPOT_CHECKS:
        rec0 = spot_records.get(rid)
        if rec0 is None:
            # fall back: re-read master for this id
            with open(master, encoding="utf-8") as f:
                for line in f:
                    if rid in line:
                        d = json.loads(line)
                        if d.get("id") == rid:
                            rec0 = d
                            break
        assert rec0 is not None, f"spot-check id not found: {rid}"
        before = _locate_text(rec0, loc)
        after = texify(before, rec0.get("subject"))
        assert _balanced(after), rid
        assert texify(after, rec0.get("subject")) == after, f"not idempotent: {rid}"
        spot_results.append((cat, rid, before, after))

    if not args.no_summary:
        try:
            master_rel = master.relative_to(root)
        except ValueError:
            master_rel = master
        try:
            out_rel = out_dir.relative_to(root)
        except ValueError:
            out_rel = out_dir
        summary = build_summary(stats, spot_results, str(master_rel), str(out_rel))
        (out_dir / "SUMMARY.md").write_text(summary, encoding="utf-8")
        # lane-local copy (parallel lanes own the shared data/texify/SUMMARY.md
        # at merge time; this copy survives clobbering)
        lane_summary = Path(__file__).resolve().parent / "SUMMARY.md"
        lane_summary.write_text(summary, encoding="utf-8")

    print(json.dumps({"stats": stats,
                      "files": {k: str(v) for k, v in files.items()}}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
