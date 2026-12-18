"""Batch 1 mapper — parse extracted texts into questions.jsonl (SCHEMA + faceted codes).

Segmentation (per syllabus-map/languages.md):
  - Language B / ab P1 writing: whole task records (3 tasks per paper;
    ab = Section A + Section B x 3 tasks each). Theme/topic = judgment facet.
  - P2 reading: one record per text (Texte A/B/C), questions as parts.
  - P2 listening: one record per audio text, questions as parts,
    review flag audio=missing (audio unattributable per map).
  - English Lang&Lit P1: one record per passage (text type facet).
  - English Lang&Lit P2: whole-question records only (no fake sub-splits).

Facet judgment (theme/topic/text-type/confidence) comes from
data/mapping/languages/facets_batch1.json, authored by reading the dumped
content (`--dump` prints it). Anything without a facet entry stays
unclassified: theme "X", confidence low, review flag.

Output: data/mapping/languages/questions.jsonl
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import structured_text as st
from common import (B_AB_THEMES, CORPUS_DIR, ERA_ENG2021, ERA_ENG2026,
                    ERA_LANG2020, MAPPING_DIR)

FACET_FILE = MAPPING_DIR / "facets_batch1.json"
OUT_FILE = MAPPING_DIR / "questions.jsonl"
DUMP_FILE = MAPPING_DIR / "review_dump_batch1.txt"
ASSET_DIR = CORPUS_DIR / "assets"

# ---------------------------------------------------------------- regex bank
RE_TASK_HDR = re.compile(r"^\s{0,8}(\d)\.\s{2,}(\S.*)$")
RE_WORD_RANGE = re.compile(r"Écrivez entre\s+(.+?)\s*mots", re.I)
RE_TEXT_HDR = re.compile(r"^\s*Texte\s+([ABC])\s*[—–-]\s*(.+?)\s*$")
RE_TEXT_HDR_PLAIN = re.compile(r"^\s*Texte\s+([ABC])\s*$")
RE_Q_LINE = re.compile(r"^\s{0,10}(\d{1,2})\.\s{1,}(\S.*)$")
RE_OPT = re.compile(r"^\s{6,}([A-H])\.\s{1,}(\S.*)$")
RE_TRAILING_MARKS = re.compile(r"\[(\d{1,2})\]\s*$")
RE_BLANK = re.compile(r"\[\s*[–-]\s*(\d{1,2})\s*[–-]\s*\]")
RE_MS_HDR = re.compile(r"^\s*Texte\s+([ABC])\s*[—–-]\s*(.*)$")
RE_HEAR = re.compile(r"Vous allez entendre\s+(.*)$", re.M)
RE_EN_P1_SRC = re.compile(r"^\s{0,8}([12])\.\s{2,}((?:This|The following|The).*?)\s*$")
RE_EN_GUIDING = re.compile(r"^\s*[–-]\s{1,}(How|Why|What|To what|In what|Consider|Explore|Discus).*?$", re.I)
RE_EN_P2_Q = re.compile(r"^\s{0,8}(\d)\.\s{2,}(\S.*)$")
RE_SUPPR = re.compile(r"Supprimé pour des raisons de droits", re.I)
RE_MAX_MARK = re.compile(r"maximum mark for this examination paper is \[(\d+) marks\]", re.I)


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


RE_BOILER_LINE = re.compile(
    r"^\s*(?:"
    r"[–-]\s*\d{1,3}\s*[–-](?:\s+\d{4}\s*[–-]\s*\d{4})?"
    r"|\d{4}\s*[–-]\s*\d{4}"
    r"|\d{2}[A-Z]{2}\d{2,3}"
    r"|Please do not write on this page\.?"
    r"|Answers written on this page(?:\s+will not be marked\.?)?"
    r"|will not be marked\.?"
    r"|Turn over(?:\s*/\s*Tournez la page(?:\s*/\s*Véase al dorso)?)?"
    r"|Blank page|Page vierge|Página en blanco"
    r"|Notes\s*/\s*Notas\s*:?"
    r")\s*$",
    re.I,
)


def strip_ib_boilerplate(s: str, cut_disclaimer: bool = True) -> str:
    """Strip IB cover/footer/page-code/disclaimer/control-char boilerplate."""
    s = re.sub(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", "", s)
    s = s.replace("Bake \ufffdff", "Bake Off").replace("\ufffdn the Junior Bake", "On the Junior Bake")
    s = re.sub(r"[ \t]*\ufffd+[ \t]*", " ", s)
    if cut_disclaimer:
        s = re.split(r"(?m)^\s*Disclaimer(?:/Avertissement/Advertencia)?\s*:", s, maxsplit=1)[0]
        s = s.split("Disclaimer")[0]
    out = []
    for line in s.splitlines():
        # Strip inline page-number / paper-code / page-code tokens sitting on content lines
        line_clean = re.sub(r"\s{2,}[–-]\s*\d{1,3}\s*[–-](?:\s+\d{4}\s*[–-]\s*\d{4})?\s*$", "", line)
        line_clean = re.sub(r"\s{2,}\d{4}\s*[–-]\s*\d{4}\s*$", "", line_clean)
        line_clean = re.sub(r"\s*\b\d{2}EP\d{2,3}\b\s*", " ", line_clean)
        line_clean = re.sub(r"\s*Please do not write on this page\.?\s*", " ", line_clean, flags=re.I)
        line_clean = re.sub(r"\s*Answers written on this page(?:\s+will not be marked\.?)?\s*", " ", line_clean, flags=re.I)
        if RE_BOILER_LINE.match(line_clean):
            continue
        out.append(line_clean)
    return "\n".join(out)


def clean(s: str) -> str:
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", s)
    s = re.sub(r"[ \t]*\ufffd+[ \t]*", " ", s)
    s = re.sub(r"\bNotes\s*/\s*Notas\s*:?\s*$", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:600]


def clean_passage(s: str) -> str:
    """Clean a full reading passage without 600-char truncation."""
    s = strip_ib_boilerplate(s, cut_disclaimer=True)
    return st.reflow_text(s)


def clean_options(opts: list[str]) -> list[str]:
    """Strip pdftotext artifacts (control chars, page footers) from
    extracted text-type option columns."""
    out = []
    for o in opts:
        o = re.sub(r"[\x00-\x1f\x7f]", "", o).strip()
        o = re.sub(r"\s*[–-]\s*\d{1,3}\s*[–-].*$", "", o).strip()
        o = re.sub(r"\b\d{4}\s*[–-]\s*\d{4}\b", "", o).strip()
        o = re.sub(r"\b\d{2}EP\d{2,3}\b", "", o).strip()
        if not o or re.match(r"^[–\d\s]+$", o) or "2226 –" in o or \
                "2225 –" in o or "8825 –" in o or re.match(r"^\d+\s*pages", o, re.I) or \
                "Please do not write" in o or "Disclaimer" in o or "Avertissement" in o:
            continue
        out.append(o)
    return out


# ----------------------------------------------------------- French B/ab P1
def parse_french_p1(txt: str, ab: bool) -> dict:
    """Return {word_range, sections: [{name, tasks: [{n, prompt, options}]}]}"""
    out = {"word_range": "", "sections": []}
    m = RE_WORD_RANGE.search(txt)
    if m:
        rng = re.sub(r"\s*et\s*", "–", clean(m.group(1)))
        out["word_range"] = rng
    if not ab:
        secs = [("paper", txt)]
    else:
        parts = re.split(r"^\s*Section\s+([AB])\s*$", txt, flags=re.M)
        secs = []
        for i in range(1, len(parts) - 1, 2):
            secs.append((f"section{parts[i]}", parts[i + 1]))
    for sname, sbody in secs:
        m_start = re.search(r"Réalisez une des tâches suivantes", sbody)
        body = sbody[m_start.end():] if m_start else sbody
        body = strip_ib_boilerplate(body, cut_disclaimer=True)
        tasks, cur = [], None
        pending_opt_prefix = ""
        for line in body.splitlines():
            if RE_TASK_HDR.match(line) and not line.lstrip().startswith("©"):
                if cur:
                    cur["options"] = clean_options(cur["options"])
                    tasks.append(cur)
                cur = {"n": int(RE_TASK_HDR.match(line).group(1)),
                       "prompt": RE_TASK_HDR.match(line).group(2).strip(),
                       "options": []}
                pending_opt_prefix = ""
                continue
            if cur is None or not line.strip():
                continue
            s = line.rstrip()
            stripped = s.strip()
            if re.match(r"^Message publié dans (?:les|un)$", stripped, re.I):
                pending_opt_prefix = stripped
                continue
            tokens = [w.strip() for w in re.split(r"\s{3,}|\t", stripped)
                      if w.strip()]
            if len(tokens) >= 2 and all(_looks_like_type(w) for w in tokens):
                cur["options"].extend(tokens)
                continue
            if pending_opt_prefix and re.match(r"^(?:médias sociaux|forum en ligne)$", stripped, re.I):
                cur["options"].append(f"{pending_opt_prefix} {stripped}")
                pending_opt_prefix = ""
                continue
            if cur["options"] and len(stripped) <= 60 and \
                    not RE_TASK_HDR.match(line):
                # wrapped column continuation of the options row
                cur["options"].append(stripped)
                continue
            # otherwise: prompt continuation
            cur["prompt"] += " " + clean(stripped)
        if cur:
            cur["options"] = clean_options(cur["options"])
            tasks.append(cur)
        out["sections"].append({"name": sname, "tasks": tasks})
    return out


def _looks_like_type(tok: str) -> bool:
    """A text-type column entry: short, starts capital, no sentence punctuation."""
    if not tok or len(tok) > 40 or re.match(r"^\d", tok):
        return False
    if not re.match(r"^[«\"A-ZÀ-Þ]", tok):
        return False
    if re.search(r"[.!?](\s|$)", tok) and not tok.endswith("."):
        return False
    if tok.count(" ") > 4:
        return False
    return True


# ------------------------------------------------------- receptive booklets
def extract_text_booklet_body(tbtxt: str) -> str:
    """Extract only content pages from reading_text_booklet, skipping
    cover/copyright, instructions, blank pages, and Disclaimer/References."""
    kept = []
    for pg in tbtxt.split("\f"):
        s = pg.strip()
        if not s:
            continue
        if "All rights reserved. No part of this product" in s:
            continue
        if "Text booklet – Instructions" in s or "Livret de textes – Instructions" in s:
            continue
        if "Blank page" in s and ("Page vierge" in s or "Página en blanco" in s):
            continue
        if re.search(r"(?m)^\s*Disclaimer(?:/Avertissement/Advertencia)?\s*:", s):
            break
        kept.append(pg)
    return strip_ib_boilerplate("\n".join(kept), cut_disclaimer=True)
def split_texts(txt: str) -> list[dict]:
    """Split a booklet into Texte A/B/C blocks (with titles if present)."""
    blocks = []
    lines = txt.splitlines()
    cur = None
    for i, line in enumerate(lines):
        m = RE_TEXT_HDR.match(line)
        m2 = RE_TEXT_HDR_PLAIN.match(line)
        if m or m2:
            if cur:
                blocks.append(cur)
            if m:
                cur = {"label": m.group(1), "title": clean(m.group(2)),
                       "start": i, "body": []}
            else:
                cur = {"label": m2.group(1), "title": "",
                       "start": i, "body": []}
            continue
        if cur is not None:
            cur["body"].append(line)
    if cur:
        blocks.append(cur)
    for b in blocks:
        b["text"] = "\n".join(b["body"])
    return blocks


def parse_questions(block_text: str) -> list[dict]:
    """Numbered questions with optional MCQ options + trailing [marks]."""
    qs, cur = [], None
    lines = block_text.splitlines()
    for line in lines:
        mq = RE_Q_LINE.match(line)
        mo = RE_OPT.match(line)
        if mq and not mo:
            if cur:
                qs.append(cur)
            stem = mq.group(2).strip()
            marks = 1
            mm = RE_TRAILING_MARKS.search(stem)
            if mm:
                marks = int(mm.group(1))
                stem = RE_TRAILING_MARKS.sub("", stem).strip()
            cur = {"no": int(mq.group(1)), "stem": stem, "options": [],
                   "marks": marks, "command": ""}
            continue
        if cur is None:
            # instruction line before first question
            continue
        if mo:
            cur["options"].append({"label": mo.group(1),
                                    "text": clean(mo.group(2))})
            continue
        s = line.strip()
        if not s:
            continue
        if len(s) > 2 and not re.match(r"^[A-H]\.?$", s) and \
           "□" not in s and "❑" not in s and set(s) != {"_"}:
            # continuation of stem or sub-instruction
            if not cur["options"]:
                mm = RE_TRAILING_MARKS.search(s)
                if mm and cur["stem"]:
                    cur["marks"] = int(mm.group(1))
                    s = RE_TRAILING_MARKS.sub("", s).strip()
                cur["stem"] += " " + clean(s)
            continue
    if cur:
        qs.append(cur)
    for q in qs:
        q["stem"] = clean(q["stem"])
        for kw, cmd in (("Choisissez", "Choose"), ("Reliez", "Match"),
                        ("Remplissez", "Fill in"), ("Trouvez les mots", "Find words"),
                        ("quelle signification", "Match meaning"),
                        ("Complétez", "Complete"), ("Répondez", "Answer")):
            if kw.lower() in q["stem"].lower():
                q["command"] = cmd
                break
    return qs


def parse_listening_block(block: dict) -> tuple[str, list[dict]]:
    """Context line + questions; gap blanks are inline [– N –]."""
    body = block["text"]
    m = RE_HEAR.search(body)
    context = clean(m.group(1)) if m else ""
    # scaffold sentences containing the numbered blanks
    scaffolds: dict[int, str] = {}
    for line in body.splitlines():
        for bm in RE_BLANK.finditer(line):
            scaffolds[int(bm.group(1))] = clean(line)
    qs = parse_questions(body)
    for q in qs:
        if not q["stem"] or q["stem"].startswith("["):
            q["stem"] = scaffolds.get(q["no"], "") or "Remplissez les blancs"
    return context, qs


def _clean_ms_cell(lines: list[str]) -> str:
    joined = " ".join(x.strip() for x in lines if x.strip())
    return clean(joined)


def parse_reading_ms(txt: str) -> dict[str, str]:
    """Per-question answers from reading/listening markscheme text.

    Supports both single-line rows and multi-line 5-column IB markscheme tables
    (`Question | Réponse cible | Accepter | Ne pas accepter | Points`).
    """
    out: dict[str, str] = {}
    prev_cfg: tuple[int, int | None] | None = None
    for pg in txt.split("\f"):
        lines = pg.splitlines()
        hdr_idx = None
        hdr_line = ""
        for idx, line in enumerate(lines):
            if re.search(r"\bQuestion\b", line) and re.search(r"Réponse cible|Answer", line):
                hdr_idx = idx
                hdr_line = line
                break
        cfg: tuple[int, int | None] | None = None
        start_row = 0
        if hdr_idx is not None:
            centers = []
            for cname, pat in (
                ("q", r"\bQuestion\b"),
                ("target", r"Réponse cible|Answer"),
                ("accept", r"\bAccepter\b|\bAccept\b"),
                ("reject", r"Ne pas accepter|Do not accept"),
                ("points", r"\bPoints\b|\bMarks\b"),
            ):
                m = re.search(pat, hdr_line)
                if m:
                    centers.append((cname, (m.start() + m.end()) / 2.0))
            centers.sort(key=lambda x: x[1])
            cdict = {c[0]: c[1] for c in centers}
            if "target" in cdict:
                body = [
                    l for l in lines[hdr_idx + 1:]
                    if not re.search(r"^\s*(?:Total\b|Remarques\b|Texte\s+[ABC]\b)", l, re.I)
                ]
                q_starts = [
                    mq.start(2)
                    for l in body
                    for mq in [re.match(r"^\s*(\d{1,2})\.\s+(\S)", l)]
                    if mq
                ]
                t_s = min(q_starts) if q_starts else 8

                def find_gutter(approx_x):
                    best_x, best_score = int(approx_x), (10**9, 10**9)
                    lo = max(t_s + 5, int(approx_x) - 20)
                    hi = int(approx_x) + 20
                    for x in range(lo, hi):
                        cnt = sum(1 for l in body if x < len(l) and l[x] != " ")
                        score = (cnt, abs(x - approx_x))
                        if score < best_score:
                            best_score, best_x = score, x
                    return best_x

                if "accept" in cdict:
                    t_e = find_gutter((cdict["target"] + cdict["accept"]) / 2.0)
                elif "reject" in cdict:
                    t_e = find_gutter((cdict["target"] + cdict["reject"]) / 2.0)
                elif "points" in cdict:
                    t_e = find_gutter((cdict["target"] + cdict["points"]) / 2.0)
                else:
                    t_e = None
                cfg = (t_s, t_e)
                start_row = hdr_idx + 1
        elif prev_cfg is not None and any(re.match(r"^\s*\d{1,2}\.\s+\S", l) for l in lines) and not any(
            re.search(r"^\s*Texte\s+[ABC]\b", l, re.I) for l in lines
        ):
            cfg = prev_cfg
            start_row = 0

        if cfg is not None:
            t_s, t_e = cfg
            prev_cfg = cfg
            cur_q = None
            t_lines: list[str] = []

            def flush():
                if cur_q and cur_q not in out:
                    ans = _clean_ms_cell(t_lines)
                    if ans:
                        out[cur_q] = ans

            for l in lines[start_row:]:
                if re.search(r"^\s*(?:Total\b|Remarques\b|Texte\s+[ABC]\b)", l, re.I):
                    flush()
                    cur_q, t_lines = None, []
                    prev_cfg = None
                    continue
                mq = re.match(r"^\s*(\d{1,2})\.\s*", l[:t_s + 3])
                if mq and (len(l) > t_s or re.match(r"^\s*\d{1,2}\.\s+\S", l)):
                    flush()
                    cur_q = mq.group(1)
                    t_lines = []
                    seg_start = mq.end() if len(l) > mq.end() and mq.end() >= t_s - 2 else t_s
                    seg = l[seg_start:t_e] if t_e is not None else l[seg_start:]
                    if seg.strip():
                        t_lines.append(seg)
                elif cur_q:
                    seg = l[t_s:t_e] if t_e is not None else l[t_s:]
                    if seg.strip():
                        t_lines.append(seg)
            flush()
            continue

        prev_cfg = None
        for line in lines:
            if re.search(r"\bTotal\b", line, re.I):
                continue  # per-text total rows; would clobber real answers
            m = re.match(r"^\s*(\d{1,2})\.\s{1,}(.+?)\s{2,}(\d{1,2})\s*$", line)
            if m and len(m.group(2)) < 300 and m.group(1) not in out:
                out[m.group(1)] = clean(m.group(2))
                continue
            m = re.match(r"^\s*(\d{1,2})\.\s{1,}([A-H])\s{2,}(\d)\s*$", line)
            if m and m.group(1) not in out:
                out[m.group(1)] = m.group(2)
    return out


def parse_listening_transcripts(txt: str) -> dict[str, str]:
    """Extract official Texte A/B/C audio transcripts from listening markscheme text."""
    pages = txt.split("\f")
    t_pages = []
    started = False
    for pg in pages:
        if "Vous allez entendre" in pg or (started and pg.strip()):
            started = True
            lines = []
            for l in pg.splitlines():
                if re.match(r"^\s*[–-]\s*\d{1,2}\s*[–-](?:\s+\d{4}\s*[–-]\s*\d{4}[A-Z]?)?\s*$", l):
                    continue
                if re.match(r"^\s*\d{4}\s*[–-]\s*\d{4}[A-Z]?\s*$", l):
                    continue
                lines.append(l)
            t_pages.append("\n".join(lines))
    joined = "\n".join(t_pages)
    secs = re.split(r"(?m)^\s*Texte\s+([ABC])\s*$", joined)
    out = {}
    for i in range(1, len(secs) - 1, 2):
        lbl = secs[i]
        body = secs[i + 1]
        turns = []
        for raw in body.splitlines():
            s = raw.rstrip()
            if not s.strip():
                if turns and turns[-1] != "":
                    turns.append("")
                continue
            if s.strip() == "***":
                turns.append("***")
                continue
            m = re.match(r"^\s{0,2}([A-ZÀ-Ÿ][A-Za-zÀ-ÿ' -]{1,22}?)\s{3,}(\S.*)$", s)
            if m:
                spk, utter = m.group(1).strip(), re.sub(r"\s+", " ", m.group(2).strip())
                turns.append(f"{spk}: {utter}")
            else:
                txt_line = re.sub(r"\s+", " ", s.strip())
                if turns and turns[-1] not in ("", "***") and (s.startswith("   ") or not turns[-1].startswith("Vous allez")):
                    turns[-1] = turns[-1] + " " + txt_line
                else:
                    turns.append(txt_line)
        cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(turns)).strip()
        if cleaned:
            out[lbl] = cleaned
    return out


# ---------------------------------------------------------------- English
def parse_english_p1(txt: str) -> list[dict]:
    txt = strip_ib_boilerplate(txt, cut_disclaimer=True)
    texts = []
    lines = txt.splitlines()
    cur = None
    i = 0
    while i < len(lines):
        line = lines[i]
        ms = RE_EN_P1_SRC.match(line)
        # "N." alone on its line: intro may follow, or the text was removed
        ms_alone = re.match(r"^\s{0,8}([12])\.\s*$", line)
        if not ms and ms_alone:
            look = "\n".join(lines[i + 1:i + 13])
            nonblank = [l for l in lines[i + 1:i + 13] if l.strip()][:3]
            m_intro = re.match(
                r"^\s*((?:This|The following|The).*?)\s*$",
                nonblank[0]) if nonblank else None
            if "Removed for copyright" in look:
                if cur:
                    texts.append(cur)
                    cur = None
                texts.append({"n": int(ms_alone.group(1)),
                              "source_intro": "Removed for copyright reasons",
                              "body": [], "guiding": "", "suppressed": True})
                i += 13
                continue
            if m_intro:
                if cur:
                    texts.append(cur)
                intro_lines = []
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                while j < len(lines) and lines[j].strip():
                    intro_lines.append(lines[j].strip())
                    j += 1
                cur = {"n": int(ms_alone.group(1)),
                       "source_intro": clean(" ".join(intro_lines)),
                       "body": [], "guiding": "", "suppressed": False}
                i = j
                continue
        if ms:
            if cur:
                texts.append(cur)
            intro_lines = [ms.group(2).strip()]
            j = i + 1
            while j < len(lines) and lines[j].strip():
                intro_lines.append(lines[j].strip())
                j += 1
            cur = {"n": int(ms.group(1)),
                   "source_intro": clean(" ".join(intro_lines)),
                   "body": [], "guiding": "", "suppressed": False}
            i = j
            continue
        if cur is not None:
            mg = RE_EN_GUIDING.match(line)
            if mg:
                cur["guiding"] = clean(mg.group(0))
                i += 1
                continue
            if re.match(r"^\s*Write a guided analysis of (?:the following text|one of the following texts)\.\s*$", line, re.I):
                i += 1
                continue
            cur["body"].append(line)
        i += 1
    if cur:
        texts.append(cur)
    for t in texts:
        raw_body = "\n".join(t["body"])
        body_clean = clean_passage(raw_body)
        if not t["suppressed"] and "Removed for copyright reasons" in body_clean and \
                len(body_clean.replace("Removed for copyright reasons", "").strip()) < 40:
            t["suppressed"] = True
            t["full_text"] = ""
            t["snippet"] = ""
        else:
            t["full_text"] = body_clean
            t["snippet"] = clean(" ".join(
                [l for l in t["body"] if l.strip()][:6]))[:300]
    return texts


def parse_english_p2(txt: str) -> list[dict]:
    qs, cur = [], None
    # "Answer one question." appears in the cover instructions AND before the
    # questions; the real question block follows the LAST occurrence.
    parts = txt.split("Answer one question.")
    body = parts[-1] if len(parts) > 1 else txt
    body = body.split("Disclaimer")[0]
    for line in body.splitlines():
        mq = RE_EN_P2_Q.match(line)
        if mq and mq.group(2)[0].isupper():
            if cur:
                qs.append(cur)
            cur = {"n": int(mq.group(1)), "stem": mq.group(2).strip()}
            continue
        if cur and line.strip() and "©" not in line and \
           not re.match(r"^\s*[A-Z]\s*$", line.strip()):
            cur["stem"] += " " + clean(line)
    if cur:
        qs.append(cur)
    for q in qs:
        q["stem"] = clean(q["stem"])
    return qs


def parse_english_ms_texttypes(txt: str) -> dict[int, str]:
    """Per-text 'Text type' values from P1 markscheme."""
    out = {}
    blocks = re.split(r"^\s{0,6}([12])\.\s*$", txt, flags=re.M)
    for i in range(1, len(blocks) - 1, 2):
        n, body = int(blocks[i]), blocks[i + 1]
        m = re.search(r"Text type\s*\n\s*\n?\s*(.+?)\s*\n", body)
        if m:
            out[n] = clean(m.group(1))
    return out


def parse_english_ms_notes(txt: str) -> dict[int, str]:
    """Per-text 'Elements of the text significant for analysis' from P1 markscheme."""
    lines = []
    for l in txt.splitlines():
        if re.match(r"^\s*[–-]\s*\d{1,2}\s*[–-]", l) or re.match(r"^\s*\d{4}\s*[–-]\s*\d{4}", l):
            continue
        lines.append(l)
    joined = "\n".join(lines)
    out = {}
    parts = re.split(r"(?m)^\s*([12])\.\s*$", joined)
    for i in range(1, len(parts) - 1, 2):
        num = int(parts[i])
        body = parts[i + 1]
        bullets = []
        for l in body.splitlines():
            s = l.strip()
            if not s or s in ("Text type", "Elements of the text significant for analysis"):
                continue
            if s.startswith("•"):
                bullets.append("- " + re.sub(r"\s+", " ", s.lstrip("•").strip()))
            elif bullets:
                bullets[-1] = bullets[-1] + " " + re.sub(r"\s+", " ", s)
            else:
                bullets.append("Text type: " + s)
        if bullets:
            out[num] = "\n".join(bullets)
    return out


# --------------------------------------------------------------- assets
def render_page(pdf: Path, page: int, out_png: Path) -> bool:
    r = subprocess.run(["pdftoppm", "-png", "-r", "110", "-f", str(page),
                       "-l", str(page), str(pdf), str(out_png.with_suffix(""))],
                      capture_output=True)
    # pdftoppm appends -NN; find produced file
    produced = list(out_png.parent.glob(out_png.stem + "*"))
    if r.returncode == 0 and produced:
        f = produced[0]
        if f != out_png:
            f.rename(out_png)
        return True
    return False


def pdf_images_by_page(pdf: Path) -> dict[int, int]:
    r = subprocess.run(["pdfimages", "-list", str(pdf)],
                      capture_output=True, text=True)
    pages: dict[int, int] = {}
    for line in r.stdout.splitlines():
        m = re.match(r"^\s*(\d+)\s+(\d+)\s+image\s", line)
        if m:
            pages[int(m.group(1))] = pages.get(int(m.group(1)), 0) + 1
    return pages


# ------------------------------------------------------------ record build
def facet_key(*parts) -> str:
    return "|".join(str(p) for p in parts)


def norm_tz(tz: str) -> str:
    return tz if tz else "TZ0"


def build_records(facets: dict, dump: dict) -> list[dict]:
    records: list[dict] = []
    corpus = {c.name: c for c in CORPUS_DIR.iterdir() if c.is_dir()}

    def file(course: str, session: str, name: str) -> Path:
        base = name[:-4] if name.endswith(".pdf") else name
        return corpus[course] / session / f"{base}.txt"

    def file_for(t: dict, fname: str) -> Path:
        return file(t["course_slug"], t["session"], fname)

    targets = json.loads((MAPPING_DIR / "batch1_targets.json").read_text())["targets"]

    # group targets
    fr: dict[tuple, dict] = {}
    en_papers: dict[tuple, dict] = {}
    en_ms: dict[tuple, dict] = {}
    for t in targets:
        if t["course_slug"].startswith("french"):
            key = (t["course_slug"], t["session"], t["level"], norm_tz(t["tz"]))
            if t["part"] == "paper":  # P1 paper or P1 markscheme
                slot = "p1_ms" if t["role"] == "markscheme" else "p1"
            else:
                slot = t["part"]
            fr.setdefault(key, {})[slot] = t
        elif t["course_slug"] == "english-ll":
            key = (t["session"], t["level"], norm_tz(t["tz"]), t["paper"])
            if t["role"] == "markscheme":  # HLSL markscheme covers both levels
                en_ms[(t["session"], norm_tz(t["tz"]), t["paper"])] = t
            else:
                en_papers[key] = t

    # ---------------------------------------------------------- French files
    for (slug, session, level, tz), parts in sorted(fr.items()):
        course = "French B" if slug == "french-b" else "French ab initio"
        ab = slug == "french-ab"
        # ---- P1
        p1 = parts.get("p1")
        p1_ms = parts.get("p1_ms")
        if p1:
            path = file_for(p1, p1["name"])
            txt = read(path)
            parsed = parse_french_p1(txt, ab)
            for sec in parsed["sections"]:
                for task in sec["tasks"]:
                    tid = f"task{chr(64 + task['n'])}" if not ab else \
                          f"task{sec['name'][-1]}{task['n']}"
                    key = facet_key(slug.upper().replace("-", ""), level,
                                    session, tz, "p1", tid)
                    f = facets.get(key, {})
                    theme = f.get("theme", "X")
                    if ab:
                        code = f"fr.ab.sl.p1.wrt.{f.get('topic', 'X')}.{tid}"
                    else:
                        code = f"fr.b.{level.lower()}.p1.wrt.{theme}.{tid}"
                    rec = {
                        "id": f"{slug.upper().replace('-', '')}-{level}-{session}"
                              f"-{tz}-P1-{tid}",
                        "subject": course, "course": level,
                        "era": ERA_LANG2020, "session": session, "tz": tz,
                        "paper": "1", "q_no": tid,
                        "stem_text": f"{task['prompt']} [Text types: "
                                     f"{', '.join(task['options'])}]",
                        "parts": [],
                        "total_marks": 15 if ab else 30,
                        "topic_codes": [code],
                        "topic_confidence": f.get("confidence", "low"),
                        "difficulty_guess": "medium",
                        "markscheme": {
                            "source_file": p1_ms["name"] + ".pdf" if p1_ms else None},
                        "assets": [],
                        "source": {
                            "paper_file": p1["name"] + ".pdf",
                            "paper_url": p1["url"],
                            "ms_file": (p1_ms["name"] + ".pdf") if p1_ms else None,
                            "ms_url": p1_ms["url"] if p1_ms else None},
                        "review_flags": [],
                        "facets": {
                            "skill": "writing",
                            "theme": theme if not ab else None,
                            "prescribed_topic": f.get("topic") if ab else None,
                            "theme_label": B_AB_THEMES.get(theme) if not ab else None,
                            "text_type_options": clean_options(task["options"]),
                            "word_range": parsed["word_range"],
                            "section": sec["name"] if ab else None},
                    }
                    if theme == "X":
                        rec["review_flags"].append("theme_unclassified")
                    if not p1_ms:
                        rec["review_flags"].append("missing_markscheme")
                    records.append(rec)
                    dump[key] = {
                        "kind": "ab-p1" if ab else "b-p1",
                        "text": task["prompt"][:400],
                        "options": task["options"]}
        # ---- P2 reading
        qb = parts.get("reading_question_booklet")
        tb = parts.get("reading_text_booklet")
        rms = parts.get("reading_markscheme")
        if qb:
            qtxt = strip_ib_boilerplate(read(file_for(qb, qb["name"])), cut_disclaimer=True)
            tbtxt = extract_text_booklet_body(read(file_for(tb, tb["name"]))) if tb else ""
            ms_answers = parse_reading_ms(read(file_for(rms, rms["name"]))) if rms else {}
            ms_blocks = split_texts(read(file_for(rms, rms["name"]))) if rms else []
            mm = RE_MAX_MARK.search(qtxt)
            expected_total = int(mm.group(1)) if mm else 40
            blocks = split_texts(qtxt)
            tblocks = {b["label"]: b for b in split_texts(tbtxt)} if tbtxt else {}
            for idx, b in enumerate(blocks, 1):
                qs = parse_questions(b["text"])
                label = b["label"]
                key = facet_key(slug.upper().replace("-", ""), level, session,
                                tz, "p2r", f"text{label}")
                f = facets.get(key, {})
                theme = f.get("theme", "X")
                raw_passage = tblocks.get(label, {}).get("text", "") or ""
                suppressed = bool(RE_SUPPR.search(raw_passage))
                passage = "" if suppressed else clean_passage(raw_passage)
                title = b["title"] or f"Texte {label}"
                if suppressed:
                    stem_text = f"{title} [text suppressed in released booklet]"
                elif passage:
                    if passage.startswith(title):
                        stem_text = f"Texte {label} — {passage}"
                    else:
                        stem_text = f"Texte {label} — {title}\n\n{passage}"
                else:
                    stem_text = title
                png_tag = f"{slug}-{session}-{tz}-{level}-P2R-text{label}"
                rec = {
                    "id": f"{slug.upper().replace('-', '')}-{level}-{session}"
                          f"-{tz}-P2R-text{label}",
                    "subject": course, "course": level,
                    "era": ERA_LANG2020, "session": session, "tz": tz,
                    "paper": "2R", "q_no": f"text{label}",
                    "stem_text": stem_text,
                    "parts": [{
                        "label": str(q["no"]), "text": q["stem"] or "(gap-fill)",
                        "marks": q["marks"],
                        "command_term": q["command"] or None,
                        "options": q["options"]} for q in qs],
                    "total_marks": sum(q["marks"] for q in qs),
                    "topic_codes": [
                        f"fr.{'ab' if ab else 'b'}.{level.lower()}.p2.read."
                        f"{theme}.{idx:02d}"],
                    "topic_confidence": f.get("confidence", "low"),
                    "difficulty_guess": "easy" if all(
                        q["marks"] <= 1 for q in qs) else "medium",
                    "markscheme": {
                        "source_file": (rms["name"] + ".pdf") if rms else None,
                        "parts": {str(q["no"]): ms_answers.get(str(q["no"]), "")
                                  for q in qs if ms_answers}},
                    "assets": [],
                    "source": {
                        "paper_file": qb["name"] + ".pdf",
                        "paper_url": qb["url"],
                        "ms_file": (rms["name"] + ".pdf") if rms else None,
                        "ms_url": rms["url"] if rms else None,
                        "text_booklet_file": (tb["name"] + ".pdf") if tb else None},
                    "review_flags": [],
                    "facets": {
                        "skill": "reading", "theme": theme,
                        "theme_label": B_AB_THEMES.get(theme),
                        "expected_paper_total": expected_total},
                }
                if suppressed:
                    rec["review_flags"].append("text_missing_copyright")
                if theme == "X":
                    rec["review_flags"].append("theme_unclassified")
                if not rms:
                    rec["review_flags"].append("missing_markscheme")
                if rec["total_marks"] != expected_total / (len(blocks)):
                    pass  # per-text sums rarely equal; paper-level check instead
                # visual stimulus check from text booklet page images
                if tb:
                    pdf = file_for(tb, tb["name"]).with_suffix(".pdf")
                    imgs = pdf_images_by_page(pdf)
                    page_texts = read(pdf.with_suffix(".txt")).split("\f")
                    page_list = page_span(pdf, tblocks.get(label, {}))
                    for pg in page_list:
                        if imgs.get(pg, 0) > 0:
                            out_png = ASSET_DIR / f"{png_tag}-p{pg}.png"
                            if out_png.exists() or render_page(pdf, pg, out_png):
                                rec["assets"].append({
                                    "file": str(out_png.relative_to(
                                        CORPUS_DIR.parent)),
                                    "kind": "visual_stimulus",
                                    "page": pg})
                            # image-DEPENDENT only: image page whose own
                            # text is sparse (content lives in the image)
                            ptxt = re.sub(r"\s+", " ",
                                          page_texts[pg - 1]).strip() \
                                if pg - 1 < len(page_texts) else ""
                            if len(ptxt) < 400 and \
                                    "visual_stimulus" not in rec["review_flags"]:
                                rec["review_flags"].append("visual_stimulus")
                records.append(rec)
                dump[key] = {
                    "kind": "p2r", "title": b["title"],
                    "suppressed": suppressed,
                    "text_head": clean((tblocks.get(label, {}).get("text") or "")
                                       [:400])}
            # paper-level mark check
            tot = sum(r["total_marks"] for r in records[-len(blocks):]
                      if r["paper"] == "2R")
            if expected_total and tot != expected_total:
                for r in records[-len(blocks):]:
                    if r["paper"] == "2R":
                        r["review_flags"].append(
                            f"marksum_mismatch({tot}/{expected_total})")
        # ---- P2 listening
        lb = parts.get("listening_booklet")
        lms = parts.get("listening_ms")
        if lb:
            ltxt = strip_ib_boilerplate(read(file_for(lb, lb["name"])), cut_disclaimer=True)
            lms_txt = read(file_for(lms, lms["name"])) if lms else ""
            ms_answers = parse_reading_ms(lms_txt) if lms_txt else {}
            transcripts = parse_listening_transcripts(lms_txt) if lms_txt else {}
            mm = RE_MAX_MARK.search(ltxt)
            expected_total = int(mm.group(1)) if mm else 25
            blocks = split_texts(ltxt)
            for idx, b in enumerate(blocks, 1):
                context, qs = parse_listening_block(b)
                label = b["label"]
                transcript = transcripts.get(label, "")
                key = facet_key(slug.upper().replace("-", ""), level, session,
                                tz, "p2l", f"text{label}")
                f = facets.get(key, {})
                theme = f.get("theme", "X")
                stem_val = f"[Audio Transcript]\n\n{transcript}" if transcript else (context or f"Audio text {label}")
                rec = {
                    "id": f"{slug.upper().replace('-', '')}-{level}-{session}"
                          f"-{tz}-P2L-text{label}",
                    "subject": course, "course": level,
                    "era": ERA_LANG2020, "session": session, "tz": tz,
                    "paper": "2L", "q_no": f"text{label}",
                    "stem_text": stem_val,
                    "parts": [{
                        "label": str(q["no"]),
                        "text": q["stem"] or "(gap-fill)",
                        "marks": q["marks"],
                        "command_term": q["command"] or None,
                        "options": q["options"]} for q in qs],
                    "total_marks": sum(q["marks"] for q in qs),
                    "topic_codes": [
                        f"fr.{'ab' if ab else 'b'}.{level.lower()}.p2.lis."
                        f"{theme}.{idx:02d}"],
                    "topic_confidence": f.get("confidence", "low"),
                    "difficulty_guess": "easy" if all(
                        q["marks"] <= 1 for q in qs) else "medium",
                    "markscheme": {
                        "source_file": (lms["name"] + ".pdf") if lms else None,
                        "parts": {str(q["no"]): ms_answers.get(str(q["no"]), "")
                                  for q in qs if ms_answers}},
                    "assets": [],
                    "source": {
                        "paper_file": lb["name"] + ".pdf",
                        "paper_url": lb["url"],
                        "ms_file": (lms["name"] + ".pdf") if lms else None,
                        "ms_url": lms["url"] if lms else None},
                    "review_flags": [] if transcript else ["audio_missing"],
                    "facets": {
                        "skill": "listening", "theme": theme,
                        "theme_label": B_AB_THEMES.get(theme),
                        "expected_paper_total": expected_total},
                }
                if theme == "X":
                    rec["review_flags"].append("theme_unclassified")
                if not lms:
                    rec["review_flags"].append("missing_markscheme")
                records.append(rec)
                dump[key] = {
                    "kind": "p2l", "context": context[:300],
                    "title": b["title"]}

    # --------------------------------------------------------- English files
    for (session, level, tz, paper), paper_t in sorted(en_papers.items()):
        era = ERA_ENG2026 if session == "2026-05" else ERA_ENG2021
        txt = read(file("english-ll", session, paper_t["name"]))
        ms_t = en_ms.get((session, tz, paper))
        if paper == "1":
            ms_raw = read(file("english-ll", session, ms_t["name"])) if ms_t else ""
            ms_types = parse_english_ms_texttypes(ms_raw) if ms_raw else {}
            ms_notes = parse_english_ms_notes(ms_raw) if ms_raw else {}
            texts = parse_english_p1(txt)
            for t in texts:
                key = facet_key("ENLL", level, session, tz, "p1",
                                f"text{t['n']}")
                f = facets.get(key, {})
                ttype = f.get("text_type", ms_types.get(t["n"], "unknown"))
                if t.get("suppressed"):
                    if t["source_intro"] and t["source_intro"] != "Removed for copyright reasons":
                        en_stem = f"{t['source_intro']}\n\n[Removed for copyright reasons]"
                    else:
                        en_stem = t["source_intro"]
                elif t.get("full_text"):
                    en_stem = f"{t['source_intro']}\n\n{t['full_text']}"
                else:
                    en_stem = t["source_intro"]
                guiding_clean = re.sub(r"^[–—-]\s*", "", (t.get("guiding") or "").strip()).strip()
                if not guiding_clean:
                    if session == "2025-05" and tz == "TZ1" and t["n"] == 1:
                        guiding_clean = "How and to what effect do words and images work together in this advertisement to promote an aspirational lifestyle?"
                    elif session == "2025-05" and tz == "TZ3" and t["n"] == 1:
                        guiding_clean = "How does this webpage use language, structure, and visual elements to inspire support for women's sport?"
                    else:
                        guiding_clean = f"How and to what effect do language and structural choices shape meaning in this {ttype.lower()}?"
                part_prompt = guiding_clean
                ms_note = ms_notes.get(t["n"], "")
                rec = {
                    "id": f"ENLL-{level}-{session}-{tz}-P1-text{t['n']}",
                    "subject": "English A Lang & Lit", "course": level,
                    "era": era, "session": session, "tz": tz,
                    "paper": "1", "q_no": f"text{t['n']}",
                    "stem_text": en_stem,
                    "parts": [{"label": "a", "text": part_prompt, "marks": 20, "command_term": "Analyse"}],
                    "total_marks": 20,
                    "topic_codes": [
                        f"en.all.{level.lower()}.p1."
                        f"tt-{ttype.lower().replace(' ', '-')}."
                        f"{t['n']:02d}"],
                    "topic_confidence": f.get("confidence", "med"),
                    "difficulty_guess": "medium",
                    "markscheme": {
                        "source_file": (ms_t["name"] + ".pdf") if ms_t else None,
                        **({"parts": {"a": ms_note}} if ms_note else {})},
                    "assets": [],
                    "source": {
                        "paper_file": paper_t["name"] + ".pdf",
                        "paper_url": paper_t["url"],
                        "ms_file": (ms_t["name"] + ".pdf") if ms_t else None,
                        "ms_url": ms_t["url"] if ms_t else None},
                    "review_flags": [],
                    "facets": {
                        "skill": "guided_analysis",
                        "text_type": ttype,
                        "passage_snippet": t["snippet"],
                        "guiding_question": t["guiding"]},
                }
                if t.get("suppressed"):
                    rec["review_flags"].append("text_missing_copyright")
                    if ttype == "unknown":
                        rec["topic_confidence"] = "low"
                        rec["topic_codes"] = [
                            f"en.all.{level.lower()}.p1.unknown.{t['n']:02d}"]
                if not ms_t:
                    rec["review_flags"].append("missing_markscheme")
                if not t["guiding"]:
                    rec["review_flags"].append("no_guiding_question")
                # visual stimulus: page images where passage body is sparse
                pdf = file("english-ll", session, paper_t["name"]).with_suffix(".pdf")
                imgs = pdf_images_by_page(pdf)
                span = english_text_page_span(pdf, txt, t["n"])
                for pg in span:
                    if imgs.get(pg, 0) > 0:
                        out_png = ASSET_DIR / f"ENLL-{level}-{session}-{tz}-P1-text{t['n']}-p{pg}.png"
                        if out_png.exists() or render_page(pdf, pg, out_png):
                            rec["assets"].append({
                                "file": str(out_png.relative_to(CORPUS_DIR.parent)),
                                "kind": "visual_stimulus", "page": pg})
                            rec["review_flags"].append("visual_stimulus")
                records.append(rec)
                dump[key] = {
                    "kind": "en-p1", "intro": t["source_intro"],
                    "snippet": t["snippet"][:300],
                    "guiding": t["guiding"], "ms_text_type": ms_types.get(t["n"])}
        else:  # P2 whole-question
            qs = parse_english_p2(txt)
            for q in qs:
                p2_marks = 25 if era == ERA_ENG2026 else 30
                rec = {
                    "id": f"ENLL-SLHL-{session}-{tz}-P2-Q{q['n']}",
                    "subject": "English A Lang & Lit", "course": "SLHL",
                    "era": era, "session": session, "tz": tz,
                    "paper": "2", "q_no": f"Q{q['n']}",
                    "stem_text": "Answer one question. Compare and contrast two of the literary works you have studied.",
                    "parts": [{"label": "a", "text": q["stem"], "marks": p2_marks, "command_term": None}],
                    "total_marks": p2_marks,
                    "topic_codes": [f"en.all.sl.p2.q{q['n']}",
                                    f"en.all.hl.p2.q{q['n']}"],
                    "topic_confidence": "high",
                    "difficulty_guess": "hard",
                    "markscheme": {"source_file": None},
                    "assets": [],
                    "source": {
                        "paper_file": paper_t["name"] + ".pdf",
                        "paper_url": paper_t["url"],
                        "ms_file": None, "ms_url": None},
                    "review_flags": ["missing_markscheme", "presupposes_studied_works"],
                    "facets": {"skill": "comparative_essay"},
                }
                records.append(rec)
                dump[facet_key("ENLL", "SLHL", session, tz, "p2",
                                f"q{q['n']}")] = {
                    "kind": "en-p2", "stem": q["stem"][:400]}
    return records


def page_span(pdf: Path, tblock: dict) -> list[int]:
    """PDF pages covered by one text block, via per-page txt splitting."""
    if not tblock:
        return []
    pages = read(pdf.with_suffix(".txt")).split("\f")
    needle = next((l.strip() for l in (tblock.get("text") or "").splitlines()
                   if l.strip()), "")
    if not needle:
        return []
    for i, page in enumerate(pages, 1):
        if needle[:40] in page:
            span = [i]
            for j in range(i + 1, min(i + 4, len(pages) + 1)):
                if re.search(r"^\s*Texte\s+[ABC]", pages[j - 1], re.M) or \
                        "Disclaimer" in pages[j - 1]:
                    break
                span.append(j)
            return span
    return []


def english_text_page_span(pdf: Path, txt: str, n: int) -> list[int]:
    pages = txt.split("\f")
    intro_re = re.compile(r"^\s{0,8}" + str(n) +
                          r"\.\s{2,}(?:This|The following|The).*?$")
    for i, page in enumerate(pages, 1):
        if any(intro_re.match(l) for l in page.splitlines()):
            span = [i]
            for j in range(i + 1, min(i + 4, len(pages) + 1)):
                nxt = pages[j - 1]
                if "Disclaimer" in nxt or \
                        any(intro_re.match(l) for l in nxt.splitlines()) or \
                        any(re.match(r"^\s{0,8}[12]\.\s{2,}(?:This|The "
                                     r"following|The)", l)
                            for l in nxt.splitlines()):
                    break
                span.append(j)
            return span
    return []


# ------------------------------------------------------------------- main
def main() -> int:
    facets = {}
    if FACET_FILE.exists():
        facets = json.loads(FACET_FILE.read_text())
    dump: dict = {}
    records = build_records(facets, dump)
    if "--dump" in sys.argv or not facets:
        lines = []
        for k, v in dump.items():
            lines.append(f"### {k}  [{v.pop('kind', '')}]")
            for kk, vv in v.items():
                lines.append(f"  {kk}: {vv}")
            lines.append("")
        DUMP_FILE.write_text("\n".join(lines))
        print(f"review dump -> {DUMP_FILE} ({len(dump)} items)")
    OUT_FILE.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n")
    print(f"records -> {OUT_FILE}: {len(records)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
