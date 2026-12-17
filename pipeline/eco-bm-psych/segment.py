#!/usr/bin/env python3
"""Segment Eco/BM/Psych question papers into question/part records.

Input : data/corpus/eco-bm-psych/text/<stem>.txt (pdftotext -layout)
Output: pipeline/eco-bm-psych/segments.json  (raw, before tagging/pairing)

Design notes
------------
* Only question papers (role == "paper") and the 2027 Psychology specimen
  are segmented; markschemes are handled by build.py.
* Every paper profile is explicit: paper structure varies too much for a
  single generic regex.
* Marks are read from trailing [n] tokens; when absent the part keeps
  marks=None and the record gets a "missing_marks" review flag.
* Diagram prompts are classified per part:
    student_drawn  -> "Using ... diagram", "Sketch/Draw ..."
    given_data     -> "Using Figure/Table ..." without a draw instruction
    none
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
ROOT = os.path.dirname(os.path.dirname(HERE))

import structured_text as st  # noqa: E402
TEXTDIR = os.path.join(ROOT, "data", "corpus", "eco-bm-psych", "text")
MANIFEST = os.path.join(ROOT, "data", "mapping", "eco-bm-psych", "papers.json")
OUT = os.path.join(HERE, "segments.json")

NOISE = [
    re.compile(r"^\s*[–-]\s*\d{1,3}\s*[–-](?:\s+\d{4}\s*[–-]\s*\d{4}[A-Z]?)?\s*$"),
    re.compile(r"^\s*\d{4}\s*[–-]\s*\d{4}[A-Z]?\s*$"),
    re.compile(r"^\s*\d{2}[A-Z]{1,2}\d{2}\s*$"),
    re.compile(r"^\s*www\.brilliantlearning\.in\s*$", re.I),
    re.compile(r"^\s*Turn over\s*$"),
    re.compile(r"^\s*\(This question continues on (?:the following page|page \d+)\)\s*$"),
    re.compile(r"^\s*\(Question \d+ continued\)\s*$"),
    re.compile(r"^\s*Please do not write on this page\.\s*$"),
    re.compile(r"^\s*Answers written on this page\s*$"),
    re.compile(r"^\s*will not be marked\.\s*$"),
    re.compile(r"^\s*(?:\d+\s+pages\s+)?©\s*International Baccalaureate Organization\b"),
    re.compile(r"^\s*Disclaimer:"),
    re.compile(r"^\s*References:"),
]
FOOTER_START = re.compile(r"^\s*(Disclaimer:|References:|All other texts, graphics|Content used in IB assessments)")
INLINE_WM_RE = re.compile(r"\s*www\.brilliantlearning\.in\b", re.I)


def clean_line(s):
    import unicodedata
    s = s.replace("\t", "    ").replace("\u00a0", " ").replace("\u2009", " ")
    out = []
    for ch in s:
        if ch in "\ufffd\u0000":
            continue
        if unicodedata.category(ch) in ("Co", "Cf", "Cc"):
            continue
        out.append(ch)
    s = "".join(out)
    s = INLINE_WM_RE.sub("", s)
    # strip leftover page-code / footer runs
    s = re.sub(r"\s*\d{4}[E]?\d{2}\s*[–-]\s*\d+[A-Z]?\s*[–-]\s*\d{4}[A-Z]?\s*$", "", s)
    s = re.sub(r"\s*[–-]\s*\d{1,3}\s*[–-]\s*\d{4}\s*[–-]\s*\d{4}[A-Z]?\s*$", "", s)
    s = re.sub(r"\s+\d{2}[A-Z]{1,2}\d{2}\s*$", "", s)
    return s.rstrip()


def load(path):
    raw = open(path, encoding="utf-8", errors="replace").read().replace("\f", "\n")
    out = []
    for raw_l in raw.splitlines():
        l = clean_line(raw_l)
        if any(p.match(l) for p in NOISE):
            continue
        out.append(l)
    return out


def _prep_stimulus_lines(lines, keep_linenos=False):
    """Normalise IB bullets (y / ¾) and optional margin line numbers ([5], [10], ...)."""
    out = []
    for l in lines:
        if keep_linenos:
            mb = re.match(r"^\s*(\d{1,3})\s{2,}(?:y|¾)\s+(\S.*)$", l)
            if mb and 5 <= int(mb.group(1)) <= 200 and int(mb.group(1)) % 5 == 0:
                out.append(f"- [{mb.group(1)}] {mb.group(2)}")
                continue
            ml = re.match(r"^\s*(\d{1,3})\s{2,}(\S.*)$", l)
            if ml and 5 <= int(ml.group(1)) <= 200 and int(ml.group(1)) % 5 == 0:
                out.append(f"[{ml.group(1)}] {ml.group(2)}")
                continue
        my = re.match(r"^\s*(?:y|¾)\s+(\S.*)$", l)
        if my:
            out.append(f"- {my.group(1)}")
            continue
        out.append(l)
    return out


def _split_at_marks(seg_lines):
    """Split a part's lines at the last [n] marks token into (prompt_lines, after_lines)."""
    mk_idx = None
    for idx, l in enumerate(seg_lines):
        if re.search(r"\[\d{1,2}(?:\s*marks?)?\]", l):
            mk_idx = idx
    if mk_idx is None:
        return seg_lines, []
    # keep any line up to mk_idx; if text follows [n] on the same line, split it
    head = list(seg_lines[:mk_idx])
    tail = list(seg_lines[mk_idx + 1:])
    m = re.search(r"\[\d{1,2}(?:\s*marks?)?\]", seg_lines[mk_idx])
    head.append(seg_lines[mk_idx][:m.end()])
    rest = seg_lines[mk_idx][m.end():].strip()
    if rest:
        tail.insert(0, rest)
    return head, tail


def _clean_interstitial(lines):
    """Filter answer-box stubs / blank axis noise from interstitial lines."""
    cleaned = []
    for l in lines:
        if FOOTER_START.search(l):
            break
        s = l.strip()
        if not s:
            cleaned.append(l)
            continue
        if re.match(r"^(?:Total:|Net present value \(NPV\):|\$)\s*$", s):
            continue
        cleaned.append(l)
    return cleaned


def find_mark(text):
    m = re.search(r"\[(\d{1,2})\s*(?:marks?)?\]\s*$", text.strip())
    if m:
        return int(m.group(1))
    return None


def strip_mark(text):
    return re.sub(r"\s*\[\d{1,2}\s*(?:marks?)?\]\s*$", "", text.strip())


COMMAND_TERMS = [
    "To what extent", "Compare and contrast", "Distinguish between", "Construct",
    "Calculate", "Comment", "Define", "Describe", "Discuss", "Draw", "Evaluate",
    "Examine", "Explain", "Identify", "Justify", "Label", "Outline", "Recommend",
    "Sketch", "State", "Suggest", "Analyse", "Analyze", "Apply", "Demonstrate",
]


def command_term(text):
    t = text.strip()
    for ct in COMMAND_TERMS:
        if t.lower().startswith(ct.lower()):
            return ct
    # command term often follows "Using ..., "
    m = re.match(r"(?:Using|With reference to|Referring to)[^,]{0,120},\s*([A-Za-z ]{3,25})", t)
    if m:
        for ct in COMMAND_TERMS:
            if m.group(1).lower().startswith(ct.lower()):
                return ct
    for ct in COMMAND_TERMS:
        if re.search(r"\b" + re.escape(ct) + r"\b", t[:160], re.I):
            return ct
    return None


DRAW = re.compile(r"\b(diagram|curve|PPC|AD/AS|Lorenz|sketch|draw|construct)\b", re.I)
GIVEN = re.compile(r"\b(Figure|Table|Graph|Chart)\s*\d|source\s*\d|data provided", re.I)


def diagram_kind(text):
    t = text
    if re.search(r"\b(sketch|draw|construct)\b", t, re.I) or re.search(
            r"using (?:an? )?(?:[a-z/\- ]{0,40})?diagram", t, re.I):
        return "student_drawn"
    if GIVEN.search(t):
        return "given_data"
    if DRAW.search(t):
        return "student_drawn"
    return "none"


def mkpart(label, text, marks=None):
    raw = st.join_structured_lines(text) if isinstance(text, list) else st.reflow_text(text)
    raw = re.sub(r"\b\d{2}[A-Z]{1,2}\d{2}\b", " ", raw)
    raw = re.sub(r"\b\d{4}[ \t]*[–-][ \t]*\d{4}[A-Z]?\b", " ", raw)
    raw = re.sub(r"[ \t]*[–-][ \t]*\d{1,3}[ \t]*[–-][ \t]*", " ", raw)
    raw = re.sub(r"[ \t]*[–-][ \t]*\d{1,3}[ \t]*$", " ", raw)
    raw = st.clean_structured(raw)
    raw = re.sub(r"^\([a-h]\)\s*", "", raw)
    m0 = re.search(r"\[\d{1,2}\]", raw)
    if m0:
        raw = raw[:m0.end()]
    found = find_mark(raw)
    text = st.clean_structured(strip_mark(raw)).strip()
    return {
        "label": label,
        "text": text,
        "marks": marks if marks is not None else found,
        "command_term": command_term(text),
        "diagram": diagram_kind(text),
    }


def join_lines(lines):
    return st.join_structured_lines(lines)


def slice_by_markers(lines, marker_re, start=0, stop_re=None):
    """Return [(match, start_idx, end_idx)] for line-start markers."""
    hits = []
    stop_at = len(lines)
    for i in range(start, len(lines)):
        if stop_re and stop_re.search(lines[i]):
            stop_at = i
            break
        m = marker_re.match(lines[i])
        if m:
            hits.append((m, i))
    spans = []
    for k, (m, i) in enumerate(hits):
        end = hits[k + 1][1] if k + 1 < len(hits) else stop_at
        spans.append((m, i, end))
    return spans


# ---------------------------------------------------------------- Economics
def eco_p1(lines):
    qs = []
    spans = slice_by_markers(lines, re.compile(r"^\s*(\d)\.\s+\(a\)(.*)$"),
                             stop_re=FOOTER_START)
    for m, i, end in spans:
        block = lines[i:end]
        # split at (b)
        bidx = None
        for j, l in enumerate(block):
            if re.match(r"^\s*\(b\)\s*", l):
                bidx = j
                break
        if bidx is None:
            continue
        a_txt = [re.sub(r"^\s*\d\.\s+", "", block[0])] + block[1:bidx]
        b_txt = [re.sub(r"^\s*\(b\)\s*", "", block[bidx])] + block[bidx + 1:]
        a = mkpart("a", join_lines(a_txt))
        b = mkpart("b", join_lines(b_txt))
        qs.append({"q_no": m.group(1), "stem_text": "", "parts": [a, b], "section": None})
    return qs


def eco_p2(lines):
    qs = []
    spans = slice_by_markers(lines, re.compile(r"^\s*(\d)\.\s+Read the extracts"),
                             stop_re=FOOTER_START)
    for m, i, end in spans:
        block = lines[i:end]
        # case title: first "Text A — ..." line
        title = ""
        for l in block:
            mm = re.search(r"Text [A-Z]\s*[—–-]\s*(.+)$", l)
            if mm:
                title = mm.group(1).strip()
                break
        # locate part markers
        pmarks = []
        for j, l in enumerate(block):
            mm = re.match(r"^\s*\(([a-h])\)\s*(?:\(([ivx]+)\))?\s*(.*)$", l)
            if mm:
                pmarks.append((mm, j))
        stem_lines = [re.sub(r"^\s*\d\.\s+", "", block[0])] + (
            block[1:pmarks[0][1]] if pmarks else block[1:2]
        )
        stem_text = join_lines(_prep_stimulus_lines(stem_lines, keep_linenos=False))
        parts = []
        for k, (mm, j) in enumerate(pmarks):
            endj = pmarks[k + 1][1] if k + 1 < len(pmarks) else len(block)
            seg = [mm.group(3)] + block[j + 1:endj]
            letter = mm.group(1)
            sub = mm.group(2)
            text = join_lines(seg)
            first_label = f"{letter}({sub})" if sub else letter
            chunks = re.split(r"\((ii|iii|iv|v|vi|vii|viii|ix|x)\)\s+", text)
            if len(chunks) >= 3 and letter in "ab":
                if chunks[0].strip():
                    parts.append(mkpart(first_label, chunks[0]))
                for z in range(1, len(chunks), 2):
                    parts.append(mkpart(f"{letter}({chunks[z]})", chunks[z + 1]))
            else:
                parts.append(mkpart(first_label, text))
        qs.append({"q_no": m.group(1), "stem_text": stem_text,
                   "case_title": title, "parts": parts, "section": None})
    return qs


def _is_lorenz_grid(prompt_lines, tail_lines):
    """Detect blank student-drawn Lorenz curve grid lines after [marks]."""
    ptxt = " ".join(prompt_lines).lower()
    if "lorenz curve" not in ptxt or not any(w in ptxt for w in ("construct", "sketch", "draw")):
        return False
    nonempty = [l.strip() for l in tail_lines if l.strip()]
    return all(
        re.match(r"^(?:Figure\s+\d+|Cumulative\s+%\s+of\s+(?:income|households)|[\d\s]+)$", l, re.I)
        for l in nonempty
    )


def eco_p3(lines):
    qs = []
    spans = slice_by_markers(lines, re.compile(r"^\s*(\d)\.\s+[A-Z]"),
                             stop_re=FOOTER_START)
    for m, i, end in spans:
        block = lines[i:end]
        # intro = text before first (a)
        aidx = None
        for j, l in enumerate(block):
            if re.match(r"^\s*\(a\)\s*", l):
                aidx = j
                break
        if aidx is None:
            continue
        stem_lines = [re.sub(r"^\s*\d\.\s+", "", block[0])] + block[1:aidx]
        parts = []
        bstart = None
        for j in range(aidx, len(block)):
            if re.match(r"^\s*\(b\)\s*", block[j]):
                bstart = j
                break
        aend = bstart if bstart else len(block)
        # subparts within (a)
        sub = []
        for j in range(aidx, aend):
            l = block[j]
            if j == aidx:
                l = re.sub(r"^\s*\(a\)\s*", "", l)
            mm = re.match(r"^\s*\((i|ii|iii|iv|v|vi|vii|viii|ix|x)\)\s*(.*)$", l)
            if mm:
                sub.append((mm, j))
        for k, (mm, j) in enumerate(sub):
            endj = sub[k + 1][1] if k + 1 < len(sub) else aend
            first = mm.group(2)
            if j == aidx:
                first = re.sub(r"^\s*\(a\)\s*", "", first)
            seg_lines = [first] + block[j + 1:endj]
            head, tail = _split_at_marks(seg_lines)
            parts.append(mkpart(f"a({mm.group(1)})", join_lines(head)))
            tail = _clean_interstitial(tail)
            if any(l.strip() for l in tail) and not _is_lorenz_grid(head, tail):
                stem_lines.extend([""] + tail)
        if bstart is not None:
            b_seg = [re.sub(r"^\s*\(b\)\s*", "", block[bstart])] + block[bstart + 1:]
            head, _ = _split_at_marks(b_seg)
            parts.append(mkpart("b", join_lines(head)))
        stem_text = join_lines(_prep_stimulus_lines(stem_lines, keep_linenos=False))
        qs.append({"q_no": m.group(1), "stem_text": stem_text, "parts": parts, "section": None})
    return qs


# ------------------------------------------------------------ Business Mgmt
def bm_p1(lines):
    title = ""
    for l in lines[:140]:
        mm = re.match(r"^\s*([^\n]{2,70}\([A-Za-z0-9&]{1,8}\))\s*$", l)
        if mm:
            title = mm.group(1).strip()
            break
    sec_a = next((i for i, l in enumerate(lines) if re.match(r"^\s*Section A\s*$", l)), None)
    sec_b = next((i for i, l in enumerate(lines) if re.match(r"^\s*Section B\s*$", l)), None)
    if sec_a is None:
        return []

    case_lines = []
    inserted_title_gap = False
    for l in lines[:sec_a]:
        if FOOTER_START.search(l):
            break
        case_lines.append(l)
        if not inserted_title_gap and title and l.strip() == title:
            case_lines.append("")
            inserted_title_gap = True
    case_study = join_lines(_prep_stimulus_lines(case_lines, keep_linenos=True))

    qs = []

    def parse_slice(sl, section):
        spans = slice_by_markers(sl, re.compile(r"^\s*(\d)\.\s+(.+)$"), stop_re=FOOTER_START)
        for m, i, end in spans:
            q_no = m.group(1)
            q_lines = [re.sub(r"^\s*\d\.\s+", "", sl[i])] + sl[i + 1:end]
            sub_hits = []
            for z, ql in enumerate(q_lines):
                sm = re.match(r"^\s*\(([a-h])\)\s*(.*)$", ql)
                if sm:
                    sub_hits.append((sm, z))
            if sub_hits:
                q_parts = []
                for k, (sm, z) in enumerate(sub_hits):
                    endz = sub_hits[k + 1][1] if k + 1 < len(sub_hits) else len(q_lines)
                    ptxt = join_lines([sm.group(2)] + q_lines[z + 1:endz])
                    q_parts.append(mkpart(sm.group(1), ptxt))
            else:
                q_parts = [mkpart(str(q_no), join_lines(q_lines))]
            total_m = sum(p["marks"] or 0 for p in q_parts) or None
            qs.append({"q_no": q_no, "stem_text": case_study, "parts": q_parts,
                       "section": section, "marks": total_m, "case_title": title,
                       "command_term": q_parts[0]["command_term"] if q_parts else None})

    parse_slice(lines[sec_a:sec_b] if sec_b else lines[sec_a:], "A")
    if sec_b:
        parse_slice(lines[sec_b:], "B")
    return qs


def _split_subparts(letter, part_lines):
    """Split a part block on line-start (i)/(ii)/... markers; return (parts, tail_lines)."""
    subs = []
    for j, l in enumerate(part_lines):
        mm = re.match(r"^\s*\((i|ii|iii|iv|v|vi)\)\s*(.*)$", l)
        if mm:
            subs.append((mm, j))
    if not subs:
        return None, []
    parts = []
    tail_after = []
    for k, (mm, j) in enumerate(subs):
        endj = subs[k + 1][1] if k + 1 < len(subs) else len(part_lines)
        seg = [mm.group(2)] + part_lines[j + 1:endj]
        head, tail = _split_at_marks(seg)
        parts.append(mkpart(f"{letter}({mm.group(1)})", join_lines(head)))
        if k + 1 == len(subs):
            tail_after = tail
    return parts, tail_after


def bm_p2(lines):
    sec_a = next((i for i, l in enumerate(lines) if re.match(r"^\s*Section A\s*$", l)), None)
    sec_b = next((i for i, l in enumerate(lines) if re.match(r"^\s*Section B\s*$", l)), None)
    if sec_a is None:
        return []
    qs = []
    # Question titles in BM P2 start at column 0 and carry no brackets / URLs;
    # the reference list at the end does, so it is filtered out.
    qre = re.compile(r"^(\d)\.\s+(.+)$")
    qempty = re.compile(r"^(\d)\.\s*$")

    def parse_slice(sl, section, first_no):
        spans = []
        expected = first_no
        for j, l in enumerate(sl):
            if FOOTER_START.search(l):
                break
            m = qre.match(l)
            if not m:
                m = qempty.match(l)
                if not m:
                    continue
            if "[" in l or "http" in l or "Available at" in l:
                continue
            if int(m.group(1)) != expected:
                continue
            spans.append((m, j))
            expected += 1
        for k, (m, j) in enumerate(spans):
            end = spans[k + 1][1] if k + 1 < len(spans) else len(sl)
            qno = m.group(1)
            inline_title = (m.group(2) if m.lastindex and m.lastindex >= 2 else "").strip()
            block = sl[j + 1:end]
            for bi, bl in enumerate(block):
                if FOOTER_START.search(bl):
                    block = block[:bi]
                    break
            pmarks = []
            for z, l in enumerate(block):
                mm = re.match(r"^\s*\(([a-h])\)\s*(.*)$", l)
                if mm:
                    pmarks.append((mm, z))
            stem_lines = ([inline_title] if inline_title else []) + (
                block[:pmarks[0][1]] if pmarks else block
            )
            parts = []
            for kk, (mm, z) in enumerate(pmarks):
                endj = pmarks[kk + 1][1] if kk + 1 < len(pmarks) else len(block)
                plines = [mm.group(2)] + block[z + 1:endj]
                subs, tail_sub = _split_subparts(mm.group(1), plines)
                if subs:
                    parts.extend(subs)
                    tail_clean = _clean_interstitial(tail_sub)
                else:
                    head, tail = _split_at_marks(plines)
                    parts.append(mkpart(mm.group(1), join_lines(head)))
                    tail_clean = _clean_interstitial(tail)
                if kk + 1 < len(pmarks) and any(l.strip() for l in tail_clean):
                    stem_lines.extend([""] + tail_clean)
            stem_text = join_lines(_prep_stimulus_lines(stem_lines, keep_linenos=False))
            qs.append({"q_no": qno, "stem_text": stem_text, "parts": parts, "section": section})

    parse_slice(lines[sec_a:sec_b] if sec_b else lines[sec_a:], "A", 1)
    if sec_b:
        next_no = 1
        for q in qs:
            next_no = max(next_no, int(q["q_no"]) + 1)
        parse_slice(lines[sec_b:], "B", next_no)
    return qs


def bm_p3(lines):
    title = ""
    for l in lines[:140]:
        mm = re.match(r"^\s*([^\n]{2,70}\([A-Za-z0-9&]{1,8}\))\s*$", l)
        if mm:
            title = mm.group(1).strip()
            break
    spans = slice_by_markers(lines, re.compile(r"^\s*(\d)\.\s+(.+)$"), stop_re=FOOTER_START)
    if not spans:
        return []
    stem_text = join_lines(_prep_stimulus_lines(lines[:spans[0][1]], keep_linenos=False))
    parts = []
    for m, i, end in spans:
        txt = join_lines(_prep_stimulus_lines([re.sub(r"^\s*\d\.\s+", "", lines[i])] + lines[i + 1:end]))
        parts.append(mkpart(m.group(1), txt))
    if not parts:
        return []
    return [{"q_no": "1", "stem_text": stem_text, "case_title": title, "parts": parts, "section": None}]


# --------------------------------------------------------------- Psychology
PSY_HEADINGS = {
    "biological approach": "CORE-BIO",
    "cognitive approach": "CORE-COG",
    "sociocultural approach": "CORE-SOCIO",
    "abnormal psychology": "OPT-ABNORMAL",
    "developmental psychology": "OPT-DEVELOPMENTAL",
    "health psychology": "OPT-HEALTH",
    "psychology of human relationships": "OPT-HR",
}


def heading_at(lines, idx):
    for j in range(idx, max(-1, idx - 30), -1):
        for k, v in PSY_HEADINGS.items():
            if lines[j].strip().lower().startswith(k):
                return v
    return None


def psych_p1(lines):
    sec_a = next((i for i, l in enumerate(lines) if re.match(r"^\s*Section A\s*$", l)), None)
    sec_b = next((i for i, l in enumerate(lines) if re.match(r"^\s*Section B\s*$", l)), None)
    qs = []
    if sec_a is None:
        return qs
    spans = slice_by_markers(lines, re.compile(r"^\s*(\d)\.\s+(.+)$"),
                             start=sec_a, stop_re=FOOTER_START)
    for m, i, end in spans:
        section = "A" if (sec_b is None or i < sec_b) else "B"
        txt = join_lines([re.sub(r"^\s*\d\.\s+", "", lines[i])] + lines[i + 1:end])
        p = mkpart("", txt)
        qs.append({"q_no": m.group(1), "stem_text": p["text"], "parts": [], "section": section,
                   "marks": p["marks"], "command_term": p["command_term"],
                   "area": heading_at(lines, i) if section == "A" else None})
    return qs


def psych_p2(lines):
    spans = slice_by_markers(lines, re.compile(r"^\s*(\d{1,2})\.\s+(.+)$"), stop_re=FOOTER_START)
    qs = []
    for m, i, end in spans:
        txt = join_lines([re.sub(r"^\s*\d{1,2}\.\s+", "", lines[i])] + lines[i + 1:end])
        p = mkpart("", txt)
        qs.append({"q_no": m.group(1), "stem_text": p["text"], "parts": [], "section": None,
                   "marks": p["marks"], "command_term": p["command_term"],
                   "area": heading_at(lines, i)})
    return qs


def psych_p3(lines):
    spans = slice_by_markers(lines, re.compile(r"^\s*(\d)\.\s+(.+)$"), stop_re=FOOTER_START)
    if not spans:
        return []
    stim_lines = []
    for l in lines[:spans[0][1]]:
        if re.match(r"^\s*Answer all of the following", l):
            break
        stim_lines.append(l)
    stimulus = join_lines(_prep_stimulus_lines(stim_lines, keep_linenos=True))
    qs = []
    for m, i, end in spans:
        block = lines[i:end]
        # subparts (a)(b)(c); (a) may sit on the question-number line
        pmarks = []
        first = re.sub(r"^\s*\d\.\s+", "", block[0])
        mm0 = re.match(r"^\((a)\)\s*(.*)$", first)
        if mm0:
            pmarks.append((mm0, 0, True))
        for j in range(1, len(block)):
            mm = re.match(r"^\s*\(([a-c])\)\s*(.*)$", block[j])
            if mm:
                pmarks.append((mm, j, False))
        if not pmarks:
            txt = join_lines([re.sub(r"^\s*\d\.\s+", "", block[0])] + block[1:])
            p = mkpart("", txt)
            stem = (stimulus + "\n\n" + p["text"]).strip() if stimulus else p["text"]
            qs.append({"q_no": m.group(1), "stem_text": stem, "parts": [], "section": None,
                       "marks": p["marks"], "command_term": p["command_term"]})
            continue
        parts = []
        for k, (mm, j, inline) in enumerate(pmarks):
            endj = pmarks[k + 1][1] if k + 1 < len(pmarks) else len(block)
            txt = join_lines([mm.group(2)] + block[j + 1:endj])
            parts.append(mkpart(mm.group(1), txt))
        qs.append({"q_no": m.group(1), "stem_text": stimulus, "parts": parts, "section": None})
    return qs


# ------------------------------------------------------------------ dispatch
PROFILES = {
    ("Economics", "1"): eco_p1,
    ("Economics", "2"): eco_p2,
    ("Economics", "3"): eco_p3,
    ("Business Management", "1"): bm_p1,
    ("Business Management", "2"): bm_p2,
    ("Business Management", "3"): bm_p3,
    ("Psychology", "1"): psych_p1,
    ("Psychology", "2"): psych_p2,
    ("Psychology", "3"): psych_p3,
}


def text_path(paper_file):
    stem = os.path.splitext(os.path.basename(paper_file))[0]
    return os.path.join(TEXTDIR, stem + ".txt")


def main():
    manifest = json.load(open(MANIFEST))["files"]
    results = []
    problems = []
    for f in manifest:
        if f["role"] != "paper":
            continue
        fn = PROFILES.get((f["subject"], f["paper"]))
        if not fn:
            problems.append({"file": f["file"], "reason": "no profile"})
            continue
        path = text_path(f["file"])
        if not os.path.exists(path):
            problems.append({"file": f["file"], "reason": "no text"})
            continue
        lines = load(path)
        qs = fn(lines)
        for q in qs:
            q.update(subject=f["subject"], session=f["session"], tz=f["tz"],
                     paper=f["paper"], level=f["level"], source_file=f["file"])
            if "total" not in q:
                q["total_marks"] = sum(p["marks"] or 0 for p in q["parts"]) or q.get("marks")
        results.append({"paper": f["file"], "questions": qs,
                        "n": len(qs), "subject": f["subject"], "paper_no": f["paper"],
                        "session": f["session"], "tz": f["tz"], "level": f["level"]})
        if not qs:
            problems.append({"file": f["file"], "reason": "zero questions"})
        print(f'{f["session"]} {f["subject"][:4]} P{f["paper"]} {f["level"] or "-":5s} '
              f'{f["tz"] or "-":4s} q={len(qs):3d} {os.path.basename(f["file"])}')

    # specimen (new Psych syllabus) handled separately in build.py
    with open(OUT, "w") as fh:
        json.dump({"papers": results, "problems": problems}, fh, indent=1)
    total = sum(r["n"] for r in results)
    print(f"\n{len(results)} papers, {total} questions -> {OUT}")
    for p in problems:
        print("PROBLEM", p)


if __name__ == "__main__":
    sys.exit(main())
