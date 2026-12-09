#!/usr/bin/env python3
"""Build the deduped recent→older paper INVENTORY for all launch subjects.

Reads ONLY the local index (read-only):
  ~/ib-resource-scraping/store/index.sqlite  (fts table: paper/markscheme/specimen rows)
  ~/ib-resource-scraping/manifests/*.json    (supplemental mirror URLs, no download)

Writes (repo-relative to ib-questionbank/):
  data/inventory/papers.jsonl    one deduped entry per line (recent session first)
  data/inventory/SUMMARY.md      counts table subject x era x level + gaps + validation log
  data/inventory/ambiguous.jsonl rows whose subject/course match was ambiguous (not guessed)

Dedup key: (subject, course, level, session, tz, paper, component).
Pairing: markscheme rows join papers on (session, tz, paper, component) with
  level-compatibility (exact, or either side HLSL/UNK). Cross-tz matches are NOT
  paired (different exams); they surface as flag `ms-other-tz-only`.

Era boundaries come from syllabus-map/* (see ERA_RULES below). SCHEMA.md era
values are used verbatim; `eng-2013` is an inventory-local extension for pre-2021
English A (SCHEMA lists only eng-2026/eng-2021), and Hindi A Literature reuses
the eng-* eras (same Group 1 guide cycle; assumption, flagged in SUMMARY).

Traps excluded (counted, never emitted as entries):
  MYP rows (`-la-emergent/capable/proficient`, eassessment, level=MYP),
  medium-language papers (non-English-medium variants of non-language subjects),
  out-of-scope courses (English B/ab, French/German/Spanish A, Hindi ab-initio
  folders, Further Maths / Math Studies / old unnamed Maths, non-launch subjects),
  folder rows (index.html), topical compilations (`topic-*`, cheatsheets).

Usage:
  python3 pipeline/inventory/build_inventory.py [--db PATH] [--out DIR]
Exit code 0 on success (validation asserts inside; traceback + nonzero on failure).
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------

HOME = Path.home()
DEFAULT_DB = HOME / "ib-resource-scraping" / "store" / "index.sqlite"
MANIFEST_DIR = HOME / "ib-resource-scraping" / "manifests"

REPO = Path(__file__).resolve().parents[2]  # ib-questionbank/
DEFAULT_OUT = REPO / "data" / "inventory"

MONTHS = {
    "may": "05", "november": "11", "nov": "11",
    "january": "01", "february": "02", "march": "03", "april": "04",
    "june": "06", "july": "07", "august": "08", "september": "09",
    "october": "10", "december": "12",
}

SESS_RE = re.compile(r"^(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})$", re.I)
TITLE_SESS_PREFIX_RE = re.compile(r"^([mn])(\d{2})[-_\s]", re.I)          # m26-, n25- ...
TITLE_SESS_WORD_RE = re.compile(r"^(nov|may)[-_\s]?(\d{2,4})\b", re.I)    # nov_26, may-2025 ...
TITLE_SESS_YEAR_RE = re.compile(r"(?:^|[-_\s])(nov|may)[-_\s]?(20\d{2})\b", re.I)

TZ_RE = re.compile(r"\btz\s?([0-3]|a\s*&\s*b|[ab])\b", re.I)

MYP_TRAP_RES = [
    re.compile(r"(-|_)la(-|_)(emergent|capable|proficient)\b", re.I),
    re.compile(r"\beassessment\b", re.I),
    re.compile(r"(^|[-_\s])myp([-_\s]|$|\d)", re.I),
]
# Medium-language: non-English-medium variants. Checked ONLY for non-language
# subjects (for language subjects the trailing language tag IS the subject).
MEDIUM_RES = [
    re.compile(r"_(french|spanish|german|chinese|japanese|portuguese|arabic)(\.\w+)?(\.pdf)?$", re.I),
    re.compile(r"\((french|spanish|german|chinese|japanese)\)", re.I),
    re.compile(r"\.(french|spanish|german)\b", re.I),
    re.compile(r"_(fr|es|de)(\.pdf)?$", re.I),
]
TOPICAL_RES = [
    re.compile(r"^topic[-_\s]", re.I),
    re.compile(r"\bcheatsheet\b", re.I),
    re.compile(r"\bworkbook\b", re.I),
    re.compile(r"^(mcq|structured|exam-style|short-answer)[-_\s]", re.I),
    re.compile(r"(^|[-_\s])(mock|predict(ed|ion)?)([-_\s]|$)", re.I),
]
NONFILE_RES = [
    re.compile(r"index\.html?$", re.I),
    re.compile(r"/$"),
]
# Old xtreme dup-disambiguation hash: "..._HL_French.226e.pdf", "..._markscheme.2c7.pdf"
XTREME_HASH_RE = re.compile(r"\.([0-9a-f]{3,4})(\.pdf)?$", re.I)
# Fully coded stems (2224-5004 style numeric codes, uuids, bare hashes)
CODED_STEM_RE = re.compile(r"^(\d{4,}[-_\s]?\d{2,}|[0-9a-f]{8,}(-[0-9a-f]{4,})+|[0-9a-f]{16,})$", re.I)

LANGUAGE_SUBJECTS = {"English", "French", "Spanish", "German", "Hindi"}

# --------------------------------------------------------------------------
# Subject matchers.
# Each entry: key used in (subject, course) output. `tests` get normalized text;
# first matching rule wins inside a family; families are tried in FAMILY_ORDER
# so that e.g. Lang&Lit beats Literature, ab-initio beats B.
# --------------------------------------------------------------------------

def _has(t: str, *words: str) -> bool:
    return all(w in t for w in words)


def match_english_lit(t: str) -> bool:
    if "english" not in t:
        return False
    if "ab_initio" in t or "abinitio" in t or re.search(r"english[_\s-]*b(?![a-z0-9])", t):
        return False
    if _has(t, "language") or "l&l" in t or "langlit" in t or "lang_lit" in t or "lang_and_lit" in t:
        return False  # Lang&Lit family
    return bool(
        re.search(r"english[_\s-]*a[_\s-]*literature", t)
        or re.search(r"english[_\s-]*a1(?![a-z0-9])", t)
        or ("english" in t and "literature" in t)
    )


def match_english_langlit(t: str) -> bool:
    if "english" not in t:
        return False
    if "ab_initio" in t or "abinitio" in t or re.search(r"english[_\s-]*b(?![a-z0-9])", t):
        return False
    return bool(
        re.search(r"english[_\s-]*a[_\s-]*language", t)
        or "l&l" in t or "langlit" in t or "lang_lit" in t or "lang_and_lit" in t
        or re.search(r"english[_\s-]*ll(?![a-z0-9])", t)
        or re.search(r"english[_\s-]*a2(?![a-z0-9])", t)  # pre-2013 A2 = Lang&Lit
        or ("english" in t and "language" in t and "literature" in t)
    )


def _lang_b(t: str, lang: str) -> bool:
    if lang not in t:
        return False
    if "ab_initio" in t or "abinitio" in t or re.search(rf"{lang}[_\s-]*ab(?![a-z0-9])", t):
        return False
    if re.search(rf"{lang}[_\s-]*a1?(?![a-z0-9])", t) and not re.search(rf"{lang}[_\s-]*b(?![a-z0-9])", t):
        return False  # A-course of same language
    return bool(re.search(rf"{lang}[_\s-]*b(?![a-z0-9])", t) or re.search(rf"{lang}\s+b(?![a-z0-9])", t))


def _lang_ab(t: str, lang: str) -> bool:
    if lang not in t:
        return False
    return bool("ab_initio" in t or "abinitio" in t or re.search(rf"{lang}[_\s-]*ab(?![a-z0-9])", t))


def match_french_b(t: str) -> bool: return _lang_b(t, "french")
def match_french_ab(t: str) -> bool: return _lang_ab(t, "french")
def match_spanish_b(t: str) -> bool: return _lang_b(t, "spanish")
def match_spanish_ab(t: str) -> bool: return _lang_ab(t, "spanish")
def match_german_b(t: str) -> bool: return _lang_b(t, "german")
def match_german_ab(t: str) -> bool: return _lang_ab(t, "german")


def match_hindi_b(t: str) -> bool:
    if "hindi" not in t or not re.search(r"hindi[_\s-]*b(?![a-z0-9])", t):
        return False
    return not ("ab_initio" in t or "abinitio" in t)


def match_hindi_alit(t: str) -> bool:
    if "hindi" not in t:
        return False
    if re.search(r"hindi[_\s-]*b(?![a-z0-9])", t):
        return False
    return bool(
        re.search(r"hindi[_\s-]*a[_\s-]*lit", t)
        or re.search(r"hindi[_\s-]*a1(?![a-z0-9])", t)
        or re.search(r"hindi[_\s-]*a(?![a-z0-9])", t)
    )


def match_maths_aa(t: str) -> bool:
    if "math" not in t:
        return False
    return bool(
        re.search(r"mathematics[_\s-]*aa(?![a-z0-9])", t)
        or re.search(r"maths?[_\s-]*aa(?![a-z0-9])", t)
        or ("analysis" in t and "approach" in t)
    )


def match_maths_ai(t: str) -> bool:
    if "math" not in t:
        return False
    return bool(
        re.search(r"mathematics[_\s-]*ai(?![a-z0-9])", t)
        or re.search(r"maths?[_\s-]*ai(?![a-z0-9])", t)
        or ("application" in t and "interpretation" in t)
    )


def _single(word: str):
    def _m(t: str) -> bool:
        return word in t
    return _m


def match_economics(t: str) -> bool:
    return "economic" in t and "business" not in t


def match_bm(t: str) -> bool:
    return "business" in t and ("manag" in t or "admin" in t)


def match_physics(t: str) -> bool:
    if "physic" not in t:
        return False
    return not ("physical_education" in t or "physicaleducation" in t)


def match_chemistry(t: str) -> bool: return "chemist" in t
def match_biology(t: str) -> bool: return "biolog" in t
def match_psychology(t: str) -> bool: return "psycholog" in t


def match_cs(t: str) -> bool:
    return "computer" in t and "science" in t


# (subject, course, matcher) — order matters only for ambiguity detection
# (Lang&Lit checked before Literature inside the english family via matchers).
SUBJECT_RULES = [
    ("English", "LangLit", match_english_langlit),
    ("English", "Literature", match_english_lit),
    ("French", "B", match_french_b),
    ("French", "ab initio", match_french_ab),
    ("Spanish", "B", match_spanish_b),
    ("Spanish", "ab initio", match_spanish_ab),
    ("German", "B", match_german_b),
    ("German", "ab initio", match_german_ab),
    ("Hindi", "B", match_hindi_b),
    ("Hindi", "A Lit", match_hindi_alit),
    ("Maths", "AA", match_maths_aa),
    ("Maths", "AI", match_maths_ai),
    ("Economics", "core", match_economics),
    ("Business Management", "core", match_bm),
    ("Physics", "core", match_physics),
    ("Chemistry", "core", match_chemistry),
    ("Biology", "core", match_biology),
    ("Psychology", "core", match_psychology),
    ("Computer Science", "core", match_cs),
]

# Out-of-scope course traps: matched family but excluded course.
TRAP_RES = [
    ("english-b", re.compile(r"english[_\s-]*b(?![a-z0-9])|english[_\s-]*ab(?![a-z0-9])|english.*ab_initio", re.I)),
    ("english-ab", re.compile(r"english.*ab_initio", re.I)),
    ("french-a", re.compile(r"french[_\s-]*a1?(?![a-z0-9])", re.I)),
    ("spanish-a", re.compile(r"spanish[_\s-]*a1?(?![a-z0-9])", re.I)),
    ("german-a", re.compile(r"german[_\s-]*a1?(?![a-z0-9])", re.I)),
    ("hindi-ab-nonexistent", re.compile(r"hindi[_\s-]*ab(?![a-z0-9])|hindi.*ab_initio", re.I)),
    ("further-maths", re.compile(r"further[_\s-]*math", re.I)),
    ("math-studies", re.compile(r"math.*stud|stud.*math", re.I)),
]

# --------------------------------------------------------------------------
# Era rules  (session (year, month) -> (era, is_current))
# Boundaries per syllabus-map/*.md (see module docstring for eng-2013 note).
# --------------------------------------------------------------------------

def era_maths(sess):  # 2021 first assessment ... Nov 2028
    return ("maths-2021", True) if sess >= (2021, 5) else ("maths-superseded", False)


def era_sci(sess):  # first assessment May 2025 (2028 maintenance same tree)
    return ("sci-2025", True) if sess >= (2025, 5) else ("sci-2016", False)


def era_eng(sess):  # 2021 guide M21-N25; 2026 guide from M26
    if sess >= (2026, 5):
        return ("eng-2026", True)
    if sess >= (2021, 5):
        return ("eng-2021", False)
    return ("eng-2013", False)


def era_lang(sess):  # 2020 guide Nov 2020 -> Nov 2028 (May 2020 cancelled)
    return ("lang2020", True) if sess >= (2020, 11) else ("lang2013", False)


def era_eco(sess):  # first assessment May 2022
    return ("eco-2022", True) if sess >= (2022, 5) else ("eco-2013", False)


def era_bm(sess):  # first assessment May 2024 (NOT 2022)
    return ("bm-2024", True) if sess >= (2024, 5) else ("bm-2016", False)


ERA_BY_SUBJECT = {
    "Maths": era_maths,
    "Biology": era_sci,
    "Chemistry": era_sci,
    "Physics": era_sci,
    "English": era_eng,
    "Hindi": era_eng,  # Hindi A Lit follows Group-1 guide cycle; Hindi B follows lang2020
    "French": era_lang,
    "Spanish": era_lang,
    "German": era_lang,
    "Economics": era_eco,
    "Business Management": era_bm,
    "Psychology": None,  # handled inline (dated -> psy-2019; specimen -> psy-2027)
    "Computer Science": None,  # handled inline (dated -> cs-2012; specimen -> cs-2027)
}


# Current-era value per subject for specimen rows (specimens embody the live
# syllabus even though they carry no exam session).
SPECIMEN_ERA = {
    "Maths": "maths-2021", "Biology": "sci-2025", "Chemistry": "sci-2025",
    "Physics": "sci-2025", "English": "eng-2026", "French": "lang2020",
    "Spanish": "lang2020", "German": "lang2020", "Economics": "eco-2022",
    "Business Management": "bm-2024", "Psychology": "psy-2027",
    "Computer Science": "cs-2027",
}


def hindi_era(course, sess):
    if course == "B":
        return era_lang(sess)
    return era_eng(sess)  # A Lit


# --------------------------------------------------------------------------
# Normalisation helpers
# --------------------------------------------------------------------------

def norm_text(title: str, url: str) -> str:
    base = unquote(url.rsplit("/", 1)[-1])
    return f"{title} {base}".lower().replace("%20", " ")


def file_ok(url: str) -> bool:
    u = unquote(url).lower()
    if any(r.search(u) for r in NONFILE_RES):
        return False
    base = u.rsplit("/", 1)[-1]
    return "." in base  # extensionless rows are folder listings, not files


def parse_session(sess_col: str, title: str, ts: str):
    """Return ((year, month) | None, session_str, inferred_bool)."""
    m = SESS_RE.match((sess_col or "").strip())
    if m:
        mon = m.group(1).lower()
        year = int(m.group(2))
        month = int(MONTHS[mon])
        return (year, month), f"{year}-{month:02d}", False
    t = title.strip().lower()
    m = TITLE_SESS_PREFIX_RE.match(t) or TITLE_SESS_WORD_RE.match(t)
    if m:
        year2 = int(m.group(2))
        year = 2000 + year2 if year2 < 100 else year2
        month = 5 if m.group(1).lower() == "m" else 11
        if m.group(1).lower().startswith("may"):
            month = 5
        elif m.group(1).lower().startswith("nov"):
            month = 11
        return (year, month), f"{year}-{month:02d}", True
    m = TITLE_SESS_YEAR_RE.search(t)
    if m:
        year = int(m.group(2))
        month = 5 if m.group(1).lower() == "may" else 11
        return (year, month), f"{year}-{month:02d}", True
    return None, "unknown", False


def parse_tz(tz_col: str, text: str) -> str:
    if (tz_col or "").strip():
        return tz_col.strip().upper().replace(" ", "")
    m = TZ_RE.search(text)
    if not m:
        return ""
    v = m.group(1).upper().replace(" ", "")
    if "A" in v and "B" in v:
        return "TZA&B"
    if v in ("A", "B"):
        return "TZ" + v
    return "TZ" + v


def parse_level(level_col: str, text: str, course: str, subject: str) -> tuple[str, bool]:
    """Return (level, inferred). ab initio is SL-only -> default SL."""
    lc = (level_col or "").strip().upper()
    if lc in ("SL", "HL"):
        return lc, False
    if re.search(r"hl[_\s-]*sl|sl[_\s-]*hl|hlsl", text):
        return "HLSL", False
    if re.search(r"(^|[^a-z])hl([^a-z]|$)", text):
        return "HL", False
    if re.search(r"(^|[^a-z])sl([^a-z]|$)", text):
        return "SL", False
    if course == "ab initio":
        return "SL", True
    return "UNK", True


def parse_paper(text: str, subject: str, course: str):
    """Return (paper, component, flags_append)."""
    flags = []
    t = text
    if "pre-released_statement" in t or "pre_released_statement" in t or "pre-released-statement" in t:
        return "1-statement", "", ["prereleased-statement"]
    if "specimen" in t:
        return "specimen", "", ["specimen-only"]
    component = ""
    if "listening" in t:
        component = "listening"
    elif "reading" in t:
        component = "reading"
    m = re.search(r"paper[_\s-]*([123])(?:[_\s-]*([ab]))?(?![a-z0-9])", t)
    if m:
        paper = m.group(1) + (m.group(2).upper() if m.group(2) else "")
        return paper, component, flags
    m = re.search(r"(?:^|[^a-z0-9])p\s?([123])([ab])?(?![a-z0-9])", t)
    if m and ("paper" in t or "p1" in t or "p2" in t or "p3" in t or "qp" in t):
        paper = m.group(1) + (m.group(2).upper() if m.group(2) else "")
        return paper, component, flags
    if component:
        # Listening/reading booklets without a paper number belong to P2
        # in the current B/ab model; flag the inference.
        return "2", component, flags + ["paper-inferred-from-component"]
    return "UNK", component, flags + ["paper-unknown"]


def level_compatible(a: str, b: str) -> bool:
    if a == b:
        return True
    if "HLSL" in (a, b) or "UNK" in (a, b):
        return True
    return False


def stem_key(title: str) -> str:
    """Identity stem for paper-numberless rows: same file modulo the
    markscheme token and dup markers. Used ONLY to keep distinct numberless
    files from merging (never to guess a paper number)."""
    s = unquote(title or "").lower()
    s = re.sub(r"\.pdf$", "", s)
    s = re.sub(r"mark[_\s-]*schemes?", "", s)
    s = re.sub(r"([_\s-]+|^)ms([_\s-]+|$)", " ", s)
    s = re.sub(r"[_\s-]+(2|3|x1)$", "", s)  # mirror dup markers
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"\s+", "-", s)


# --------------------------------------------------------------------------
# Main build
# --------------------------------------------------------------------------

def load_manifest_urls() -> tuple[dict[str, set[str]], int]:
    """Map normalised basename -> set(urls) for .pdf files in manifests."""
    mapping: dict[str, set[str]] = defaultdict(set)
    total = 0
    if not MANIFEST_DIR.is_dir():
        return mapping, 0
    for path in sorted(MANIFEST_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text())
        except Exception:
            continue
        items = data if isinstance(data, list) else []
        for it in items:
            if not isinstance(it, dict):
                continue
            url = it.get("url", "")
            name = it.get("filename") or it.get("name") or url.rsplit("/", 1)[-1]
            if not url or not name:
                continue
            uname = unquote(str(name)).lower()
            if not uname.endswith(".pdf"):
                continue
            mapping[uname].add(url)
            total += 1
    return mapping, total


def main() -> int:
    ap = argparse.ArgumentParser(description="Build deduped paper inventory (local index only).")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    cur = con.cursor()
    rows = cur.execute(
        "SELECT kind,title,url,source,subject,extra,ts,rtype,level,sess,yr,tz"
        " FROM fts WHERE rtype IN ('paper','markscheme','specimen')"
    ).fetchall()
    con.close()

    manifest_map, manifest_files = load_manifest_urls()

    counts = Counter()
    excluded_traps: list[dict] = []
    ambiguous: list[dict] = []
    # key -> {"subject","course","paper_rows":[...],"ms_rows":[...]}
    groups: dict[tuple, dict] = {}

    for (kind, title, url, source, subj_col, extra, ts, rtype, level_col, sess_col, yr, tz_col) in rows:
        counts["fts_in"] += 1
        if not file_ok(url):
            counts["excluded_nonfile"] += 1
            continue
        text = norm_text(title or "", url or "")
        stem = unquote((url or "").rsplit("/", 1)[-1]).lower()
        if stem.endswith(".pdf"):
            stem = stem[:-4]

        # --- traps -------------------------------------------------------
        if (level_col or "").strip().upper() == "MYP" or any(r.search(text) for r in MYP_TRAP_RES):
            counts["excluded_trap_myp"] += 1
            excluded_traps.append({"trap": "myp", "title": title, "url": url})
            continue
        if any(r.search(text) for r in TOPICAL_RES):
            counts["excluded_topical"] += 1
            continue
        if "grade-boundar" in text or "eassessment" in text:
            counts["excluded_trap_myp"] += 1
            excluded_traps.append({"trap": "myp-or-boundary", "title": title, "url": url})
            continue

        # --- subject matching -------------------------------------------
        hits = [(s, c) for (s, c, fn) in SUBJECT_RULES if fn(text)]
        if len(hits) > 1:
            # Same-family double hits are impossible by construction (matchers
            # are mutually exclusive); anything multi-hit is genuinely ambiguous.
            counts["ambiguous_multi"] += 1
            ambiguous.append({"reason": "multi-subject-match",
                              "matches": [f"{s}/{c}" for s, c in hits],
                              "title": title, "url": url,
                              "rtype": rtype, "sess": sess_col, "tz": tz_col,
                              "level": level_col})
            continue
        if not hits:
            # Out-of-scope course trap? (matched family, excluded course)
            trapped = False
            for trap_name, rx in TRAP_RES:
                if rx.search(text):
                    counts[f"excluded_trap_{trap_name}"] += 1
                    excluded_traps.append({"trap": trap_name, "title": title, "url": url})
                    trapped = True
                    break
            if trapped:
                continue
            # Old unnamed maths (pre-2021 SL/HL, no AA/AI) -> superseded, reject.
            if "math" in text and "further" not in text and "stud" not in text:
                counts["excluded_superseded_maths"] += 1
                excluded_traps.append({"trap": "maths-pre2021-unnamed", "title": title, "url": url})
                continue
            counts["unmatched_other_subject"] += 1
            continue
        subject, course = hits[0]

        # Single hit but out-of-scope course of same language? (defensive;
        # matchers already exclude these, this catches odd phrasings)
        if subject == "English" and re.search(r"english[_\s-]*b(?![a-z0-9])", text):
            counts["excluded_trap_english-b"] += 1
            excluded_traps.append({"trap": "english-b", "title": title, "url": url})
            continue

        # --- medium-language trap (non-language subjects only) -----------
        if subject not in LANGUAGE_SUBJECTS and any(r.search(text) for r in MEDIUM_RES):
            counts["excluded_trap_medium"] += 1
            excluded_traps.append({"trap": "medium-language", "title": title,
                                   "url": url, "subject_guess": subject})
            continue

        # --- session / tz / level / paper --------------------------------
        sess_tuple, session, sess_inferred = parse_session(sess_col or "", title or "", ts or "")
        tz = parse_tz(tz_col or "", text)
        level, level_inferred = parse_level(level_col or "", text, course, subject)
        paper, component, pflags = parse_paper(text, subject, course)

        # --- rtype (with correction for old `_m.pdf` markschemes) --------
        eff_rtype = rtype
        rtype_flags = []
        if rtype == "paper" and text.strip().endswith("_m.pdf"):
            eff_rtype = "markscheme"
            rtype_flags.append("rtype-corrected-_m.pdf")
        if eff_rtype not in ("paper", "markscheme", "specimen"):
            counts["unmatched_bad_rtype"] += 1
            continue

        # --- session (specimens carry no exam session by nature) ----------
        is_specimen = eff_rtype == "specimen" or "specimen" in text
        if session == "unknown" and is_specimen:
            session, sess_tuple, sess_inferred = "specimen", None, False
        if session == "unknown":
            counts["ambiguous_no_session"] += 1
            ambiguous.append({"reason": "no-session",
                              "match": f"{subject}/{course}",
                              "title": title, "url": url, "rtype": rtype,
                              "tz": tz_col, "level": level_col,
                              "source": source, "ts": ts})
            continue
        if paper == "UNK":
            nstem = stem_key(title or "")
        else:
            nstem = ""

        # --- era ----------------------------------------------------------
        if is_specimen:
            if subject == "Hindi":
                era = "lang2020" if course == "B" else "eng-2026"
            else:
                era = SPECIMEN_ERA[subject]
            is_current = True
        elif subject == "Psychology":
            era, is_current = ("psy-2019", False)
        elif subject == "Computer Science":
            era, is_current = ("cs-2012", False)
        elif subject == "Hindi":
            era, is_current = hindi_era(course, sess_tuple)
        else:
            era, is_current = ERA_BY_SUBJECT[subject](sess_tuple)

        session_key = "specimen" if is_specimen else session

        key = (subject, course, level, session_key, tz, paper, component)
        if paper == "UNK":
            key = key + (nstem,)  # keep distinct numberless files apart
        g = groups.setdefault(key, {"subject": subject, "course": course,
                                    "level": level, "session": session_key,
                                    "sess_tuple": sess_tuple, "tz": tz,
                                    "paper": paper, "component": component,
                                    "era": era, "is_current": is_current,
                                    "paper_rows": [], "ms_rows": [],
                                    "extra_flags": set(pflags + rtype_flags)})
        # Era conflicts within a group should not happen (era derives from
        # session+subject); keep first, flag if divergent.
        if g["era"] != era:
            g["extra_flags"].add("era-conflict")
        if paper == "UNK":
            g["extra_flags"].add("paper-unknown")
        if sess_inferred:
            g["extra_flags"].add("session-inferred-from-title")
        if level_inferred and level == "UNK":
            g["extra_flags"].add("level-unknown")
        elif level_inferred:
            g["extra_flags"].add("level-inferred")
        if CODED_STEM_RE.match(stem):
            g["extra_flags"].add("coded-filename")
        if XTREME_HASH_RE.search(unquote((url or "").rsplit("/", 1)[-1])):
            g["extra_flags"].add("xtreme-dup-hash")
        if not unquote((url or "").rsplit("/", 1)[-1]).lower().endswith(".pdf"):
            g["extra_flags"].add("non-pdf-file")
        if subject in ("French", "Spanish", "German", "Hindi") and sess_tuple in ((2021, 5), (2021, 11)):
            g["extra_flags"].add("covid-no-listening")
        if eff_rtype == "specimen":
            g["extra_flags"].add("specimen-only")

        row = {"title": title, "url": url, "source": source,
               "level_col": level_col, "sess_col": sess_col, "tz_col": tz_col}
        if eff_rtype == "paper":
            g["paper_rows"].append(row)
        elif eff_rtype == "markscheme":
            g["ms_rows"].append(row)
        else:
            # Specimen PDF: single file serves as both paper + ms holder.
            g["paper_rows"].append(row)
        counts["candidate_rows"] += 1

    # --- supplemental manifest URLs (same normalised basename, new host) --
    manifest_added = 0
    for g in groups.values():
        for row in g["paper_rows"] + g["ms_rows"]:
            bname = unquote((row["url"] or "").rsplit("/", 1)[-1]).lower()
            for murl in manifest_map.get(bname, ()):
                if "://" not in murl:
                    continue
                host = murl.split("/")[2]
                existing = {r["url"] for r in g["paper_rows"]} | {r["url"] for r in g["ms_rows"]}
                if murl not in existing and not any(host in u for u in existing):
                    (g["paper_rows"] if row in g["paper_rows"] else g["ms_rows"]).append(
                        {"title": row["title"], "url": murl, "source": "manifest",
                         "level_col": "", "sess_col": "", "tz_col": ""})
                    manifest_added += 1

    # --- build entries ----------------------------------------------------
    entries = []
    for key, g in groups.items():
        paper_urls = sorted({r["url"] for r in g["paper_rows"]})
        ms_urls = sorted({r["url"] for r in g["ms_rows"]})
        if g["session"] == "specimen":
            paired = True  # single specimen PDF holds papers + markschemes
            ms_urls = sorted(set(ms_urls) | set(paper_urls))
        else:
            paired = len(ms_urls) > 0
        flags = set(g["extra_flags"])
        flags.add("current-era" if g["is_current"] else "old-era")
        if not paired:
            flags.add("no-markscheme")
        if not paper_urls:
            flags.add("no-paper")
        if not ms_urls and g["session"] != "specimen":
            # Any MS for same (subject,course,level-compat,paper,component)
            # under a different session/tz? -> hint for backfill order.
            pass
        entries.append({
            "subject": g["subject"], "course": g["course"], "level": g["level"],
            "era": g["era"], "session": g["session"], "tz": g["tz"],
            "paper": g["paper"] + (f"-{g['component']}" if g["component"] else ""),
            "urls": paper_urls, "markscheme_urls": ms_urls,
            "paired": paired, "flags": sorted(flags),
        })
        counts["entries"] += 1
        if paired:
            counts["entries_paired"] += 1

    # ms-other-tz-only: MS exists for same subject/course/paper/component/
    # level-compat in same session but every MS sits under a different tz.
    ms_by_sesspaper: dict[tuple, set[str]] = defaultdict(set)
    for e in entries:
        if e["markscheme_urls"]:
            ms_by_sesspaper[(e["subject"], e["course"], e["level"],
                             e["session"], e["paper"])].add(e["tz"])
    for e in entries:
        if not e["paired"] and e["session"] != "specimen":
            for lvl in {e["level"], "HLSL", "UNK"}:
                if ms_by_sesspaper.get((e["subject"], e["course"], lvl,
                                        e["session"], e["paper"])):
                    e["flags"].append("ms-other-tz-only")
                    e["flags"].sort()
                    break

    def sort_key(e):
        sess = e["session"]
        if sess == "specimen":
            rank = (9999, 99)
        else:
            y, m = int(sess[:4]), int(sess[5:7])
            rank = (y, m)
        return (-rank[0], -rank[1], e["subject"], e["course"],
                e["level"], e["paper"], e["tz"])

    entries.sort(key=sort_key)

    # --- validation -------------------------------------------------------
    # Groups dict keys are unique by construction; entries mirror groups 1:1.
    assert len(entries) == len(groups), "ENTRY/GROUP MISMATCH"
    # Base 6-tuple must be unique except for paper-unknown stem splits.
    seen: dict[tuple, int] = {}
    for e in entries:
        k = (e["subject"], e["course"], e["level"], e["session"],
             e["tz"], e["paper"])
        seen[k] = seen.get(k, 0) + 1
        if seen[k] > 1:
            assert e["paper"] == "UNK", f"DUP KEYS {k}"
    sess_keys = [(e["subject"], e["course"], e["level"], e["session"],
                  e["tz"], e["paper"]) for e in entries if e["session"] != "specimen"]
    assert sess_keys == sorted(sess_keys,
                               key=lambda k: (-int(k[3][:4]), -int(k[3][5:7]),
                                              k[0], k[1], k[2], k[5], k[4])), "NOT SORTED DESC"
    trap_total = sum(v for k, v in counts.items() if k.startswith("excluded_trap"))
    nontrap_excl = (counts["excluded_nonfile"] + counts["excluded_topical"]
                    + counts["excluded_superseded_maths"])
    amb_total = len(ambiguous)

    # --- write outputs ----------------------------------------------------
    with open(out_dir / "papers.jsonl", "w") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(out_dir / "ambiguous.jsonl", "w") as f:
        for a in ambiguous:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")

    # SUMMARY.md
    by_cell: dict[tuple, list[dict]] = defaultdict(list)
    for e in entries:
        by_cell[(e["subject"], e["course"], e["era"], e["level"])].append(e)
    lines = []
    lines.append("# Paper inventory — deduped recent→older (local index only)")
    lines.append("")
    lines.append(f"Built from local `~/ib-resource-scraping/store/index.sqlite` fts "
                 f"+ `manifests/*.json`. No network. No PDFs downloaded (inventory only).")
    lines.append("")
    lines.append("## Totals")
    lines.append("")
    lines.append(f"- fts paper/markscheme/specimen rows scanned: **{counts['fts_in']}**")
    lines.append(f"- candidate rows (launch subjects): **{counts['candidate_rows']}**")
    lines.append(f"- deduped entries: **{counts['entries']}** "
                 f"(paired {counts['entries_paired']} = "
                 f"{100.0 * counts['entries_paired'] / max(1, counts['entries']):.1f}%)")
    lines.append(f"- manifests: {manifest_files} pdf rows indexed, "
                 f"{manifest_added} supplemental mirror URLs merged")
    lines.append(f"- excluded traps: **{trap_total}** "
                 f"(myp {counts['excluded_trap_myp']}, medium-language "
                 f"{counts['excluded_trap_medium']}, english-b/ab "
                 f"{counts['excluded_trap_english-b']}, same-language-A "
                 f"{counts['excluded_trap_french-a'] + counts['excluded_trap_spanish-a'] + counts['excluded_trap_german-a']}, "
                 f"hindi-ab {counts['excluded_trap_hindi-ab-nonexistent']}, "
                 f"further/studies-maths {counts['excluded_trap_further-maths'] + counts['excluded_trap_math-studies']})")
    lines.append(f"- excluded non-past-paper rows: **{nontrap_excl}** "
                 f"(folder/nonfile {counts['excluded_nonfile']}, topical/mocks "
                 f"{counts['excluded_topical']}, superseded-maths "
                 f"{counts['excluded_superseded_maths']})")
    lines.append(f"- ambiguous rows (listed in `ambiguous.jsonl`, not guessed): **{amb_total}**")
    lines.append(f"  (multi-subject {counts['ambiguous_multi']}, no-session "
                 f"{counts['ambiguous_no_session']})")
    lines.append(f"- unmatched (non-launch subjects, kept out): {counts['unmatched_other_subject']}")
    lines.append("")
    lines.append("Course key: B / ab initio (languages); Literature / LangLit (English A);")
    lines.append("A Lit (Hindi A Literature); AA / AI (Maths); core (single-course subjects).")
    lines.append("Level HLSL = shared HL+SL file. Era `eng-2013` is inventory-local for")
    lines.append("pre-2021 English A (SCHEMA lists only eng-2026/eng-2021); Hindi A Lit")
    lines.append("reuses eng-* eras (same Group-1 cycle, assumption).")
    lines.append("")
    lines.append("## Counts: subject × era × level")
    lines.append("")
    lines.append("| Subject | Course | Era | Lvl | Entries | w/ Paper | Paired % | Sessions present | Gaps |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for (subj, course, era, lvl) in sorted(by_cell):
        cell = by_cell[(subj, course, era, lvl)]
        n = len(cell)
        npaper = sum(1 for e in cell if e["urls"])
        npaired = sum(1 for e in cell if e["paired"])
        pct = 100.0 * npaired / n if n else 0.0
        sess = sorted({e["session"] for e in cell if e["session"] != "specimen"},
                      reverse=True)
        if any(e["session"] == "specimen" for e in cell):
            sess_disp = "specimen" + (f", {len(sess)} dated: " + ",".join(sess[:6])
                                     + ("…" if len(sess) > 6 else "") if sess else "")
        else:
            sess_disp = f"{len(sess)}: " + ",".join(sess[:8]) + ("…" if len(sess) > 8 else "")
        gaps = []
        if npair_gap := (n - npaired):
            gaps.append(f"{npair_gap} no-MS")
        if nopaper := sum(1 for e in cell if not e["urls"]):
            gaps.append(f"{nopaper} no-paper")
        if subj == "German" and course == "ab initio" and era == "lang2020":
            gaps.append("Nov sessions missing after N20 (known)")
        if subj == "Hindi" and course == "B":
            gaps.append("May-only (no Nov)")
        if subj in ("Computer Science",) and era == "cs-2027":
            gaps.append("specimen-only; first papers May 2027")
        if subj == "Psychology" and era == "psy-2027":
            gaps.append("specimen-only; first papers May 2027")
        lines.append(f"| {subj} | {course} | {era} | {lvl} | {n} | {npaper} | "
                     f"{pct:.0f}% | {sess_disp} | {'; '.join(gaps) or '—'} |")
    lines.append("")
    lines.append("## Cross-cutting gaps / traps")
    lines.append("")
    lines.append("- Listening audio unattributable for B/ab (booklets present; tag `audio=missing` at mapping).")
    lines.append("- Nov 2026: present for some subjects (BL Dec uploads), missing for most.")
    lines.append("- MYP `-la-emergent/capable/proficient`, medium-language variants, English B,")
    lines.append("  same-language A-courses, Further/Studies maths, topical PDFs:")
    lines.append("  excluded and counted above, never emitted as entries.")
    lines.append("- Language B/ab M21/N21 ran without listening (flag `covid-no-listening`).")
    lines.append("- BL `topic-*` booklets are topical compilations, not past papers (excluded).")
    lines.append("")
    lines.append("## Validation")
    lines.append("")
    lines.append(f"- `{args.db}` opened read-only (`mode=ro`); no downloads.")
    lines.append(f"- asserts: no duplicate (subject,course,level,session,tz,paper) keys;")
    lines.append("  dated sessions sorted descending (specimen entries first).")
    lines.append(f"- ambiguous rows: {amb_total} in `ambiguous.jsonl` "
                 "(multi-match / no-session).")
    lines.append("")
    lines.append("## Ambiguous rows (not guessed)")
    lines.append("")
    by_reason: dict[str, list[dict]] = defaultdict(list)
    for a in ambiguous:
        by_reason[a["reason"]].append(a)
    for reason in sorted(by_reason):
        rows_r = by_reason[reason]
        lines.append(f"### {reason} ({len(rows_r)})")
        lines.append("")
        for a in rows_r[:40]:
            det = a.get("matches") or [a.get("match", "?")]
            lines.append(f"- {', '.join(det)} :: {a['title']} :: {a['url']}")
        if len(rows_r) > 40:
            lines.append(f"- … +{len(rows_r) - 40} more in `ambiguous.jsonl`")
        lines.append("")
    (out_dir / "SUMMARY.md").write_text("\n".join(lines))
    print(f"fts rows scanned:        {counts['fts_in']}")
    print(f"candidate rows:          {counts['candidate_rows']}")
    print(f"deduped entries:         {counts['entries']} "
          f"(paired {counts['entries_paired']})")
    print(f"manifest pdf rows:       {manifest_files}, urls merged: {manifest_added}")
    print(f"excluded traps total:    {trap_total}")
    print(f"ambiguous rows:          {amb_total}")
    print(f"wrote {out_dir / 'papers.jsonl'}, SUMMARY.md, ambiguous.jsonl")
    return 0


if __name__ == "__main__":
    sys.exit(main())