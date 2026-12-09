"""Shared helpers for the languages question-mapping lane.

Discovery ONLY from the local index (~/ib-resource-scraping/store/index.sqlite).
Downloads use index URLs; brilliantlearning (open WP media) and xtremepape.rs
(direct fdscript host) need no Cloudflare clearance; the CF connectors
(dufs/tfm) are NOT used by batch 1.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import time
from pathlib import Path

PROJ = Path("/Users/sid/Documents/proj/ib-questionbank")
INDEX = Path.home() / "ib-resource-scraping/store/index.sqlite"
MAPPING_DIR = PROJ / "data/mapping/languages"
CORPUS_DIR = PROJ / "data/corpus/languages"

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

# ---------------------------------------------------------------------------
# Eras (syllabus-map/languages.md). Never blend eras; key every question.
# ---------------------------------------------------------------------------
ERA_LANG2020 = "lang2020"     # Language B / ab initio, Nov 2020 -> Nov 2028
ERA_ENG2026 = "eng-2026"      # English A 2026 guide (first exams May 2026)
ERA_ENG2021 = "eng-2021"      # English A 2021 guide (May 2021 - Nov 2025)

B_AB_THEMES = {"A": "Identities", "B": "Experiences", "C": "Human ingenuity",
               "D": "Social organization", "E": "Sharing the planet"}

SESSIONS = {"m26": "2026-05", "n25": "2025-11", "m25": "2025-05"}
SESSION_ORDER = ["m26", "n25", "m25"]  # recent -> older

# ---------------------------------------------------------------------------
# Index access
# ---------------------------------------------------------------------------

def q(sql: str, args: tuple = ()) -> list[dict]:
    con = sqlite3.connect(f"file:{INDEX}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def find_by_name(name_like: str, source: str | None = None) -> list[dict]:
    where = "name LIKE ?"
    args: tuple = (name_like,)
    if source:
        where += " AND source = ?"
        args = (name_like, source)
    return q(f"SELECT url, source, name, size, parent FROM remote_files WHERE {where}", args)


# ---------------------------------------------------------------------------
# Target selection
# ---------------------------------------------------------------------------

def bl_french_rows(course: str, sess: str) -> list[dict]:
    """brilliantlearning rows for one course ('french_b'/'french_ab') + session."""
    return q(
        "SELECT url, source, name, size, parent FROM remote_files "
        "WHERE source='brilliantlearning' AND name LIKE ? AND name LIKE ? "
        "ORDER BY name",
        (f"{sess}-%{course}%", f"{sess}-%"),
    )


def xtreme_english_ll_rows(sess_dir: str) -> list[dict]:
    """xtreme rows for English A Lang&Lit in one session dir (e.g. 'May 2026')."""
    return q(
        "SELECT url, source, name, size, parent FROM remote_files "
        "WHERE source='xtreme' AND parent LIKE ? AND name LIKE ? "
        "AND name NOT LIKE '%markscheme%' ORDER BY name",
        (f"%{sess_dir} Examination Session/Studies in language and literature%",
         "%English_A_Language_and_literature%"),
    ) + q(
        "SELECT url, source, name, size, parent FROM remote_files "
        "WHERE source='xtreme' AND parent LIKE ? AND name LIKE ? "
        "AND name LIKE '%markscheme%' ORDER BY name",
        (f"%{sess_dir} Examination Session/Studies in language and literature%",
         "%English_A_Language_and_literature%"),
    )


def classify_french(name: str) -> dict | None:
    """Parse a brilliantlearning french slug into structured target bits.

    Slugs look like:
      m26-french_b_paper_1_tz1_hl_markscheme_french
      m26-french_b_paper_2_reading_comprehension_text_booklet_tz1_hl_french
      m26-french_ab_initio_listening_comprehension_sl_french
    Returns dict(course_slug, course, level, paper, tz, role, part, session).
    """
    n = name.lower()
    if not n.endswith("_french"):
        return None
    body = n[: -len("_french")]
    m = re.match(r"^([mn])(\d\d)-", body)
    if not m:
        return None
    sess = f"{m.group(1)}{m.group(2)}"
    is_ms = "_markscheme" in body
    body = body.replace("_markscheme", "")
    if "-french_ab_initio_" in body:
        course_slug, course = "french-ab", "French ab initio"
        body = body.replace(f"{sess}-french_ab_initio_", "")
    elif "-french_b_" in body:
        course_slug, course = "french-b", "French B"
        body = body.replace(f"{sess}-french_b_", "")
    else:
        return None
    # body now like: paper_1_tz1_hl | listening_comprehension_hl |
    # paper_2_reading_comprehension_question_booklet_tz1_hl
    if "listening_comprehension" in body:
        paper = "2"
        part = "listening_ms" if is_ms else "listening_booklet"
    elif "reading_comprehension" in body:
        paper = "2"
        if "question_booklet" in body:
            part = "reading_question_booklet"
        elif "text_booklet" in body:
            part = "reading_text_booklet"
        else:
            # bare reading markscheme (joined booklet+MS row)
            if not is_ms:
                return None
            part = "reading_markscheme"
    elif body.startswith("paper_1"):
        paper, part = "1", "paper"
    else:
        return None
    tz = ""
    m = re.search(r"tz(\d)", body)
    if m:
        tz = f"TZ{m.group(1)}"
    level = ""
    if body.endswith("_hl"):
        level = "HL"
    elif body.endswith("_sl"):
        level = "SL"
    return {"course_slug": course_slug, "course": course, "level": level,
            "paper": paper, "tz": tz,
            "role": "markscheme" if is_ms else "paper", "part": part,
            "session": SESSIONS[sess]}


def session_key(sess_slug: str) -> str:
    return SESSIONS[sess_slug]


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str, dest: Path, referer: str, timeout: int = 120) -> tuple[bool, str]:
    """Download one file with browser UA. Returns (ok, err)."""
    from urllib.parse import quote
    safe_url = quote(url, safe=":/?#[]@!$&'()*+,;=")  # encode spaces only
    try:
        r = subprocess.run(
            ["curl", "-sS", "-L", "--fail", "--retry", "2",
             "-A", UA, "-H", f"Referer: {referer}",
             "--max-time", str(timeout), safe_url, "-o", str(dest)],
            capture_output=True, text=True, timeout=timeout + 30)
        return r.returncode == 0, (r.stderr or "").strip()[:300]
    except subprocess.TimeoutExpired:
        return False, "curl timeout"


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------

def pdftotext(pdf: Path, out: Path | None = None, layout: bool = True,
              first: int | None = None, last: int | None = None) -> str:
    """Extract text with poppler pdftotext.

    out=None  -> pipe to stdout, do NOT touch any file (safe for spot-checks;
                 never clobber the corpus sidecars used by the mapper).
    out=Path   -> write to that path and return its text.
    """
    cmd = ["pdftotext"]
    if layout:
        cmd.append("-layout")
    if first:
        cmd += ["-f", str(first)]
    if last:
        cmd += ["-l", str(last)]
    if out is None:
        r = subprocess.run(cmd + [str(pdf), "-"], capture_output=True,
                           check=True)
        return r.stdout.decode("utf-8", errors="replace")
    cmd += [str(pdf), str(out)]
    subprocess.run(cmd, check=True, capture_output=True)
    return out.read_text(encoding="utf-8", errors="replace")


def pdf_pages(pdf: Path) -> int:
    r = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True)
    m = re.search(r"Pages:\s+(\d+)", r.stdout)
    return int(m.group(1)) if m else 0
