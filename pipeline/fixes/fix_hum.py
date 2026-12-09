#!/usr/bin/env python3
"""Deterministic fixes Batch B (F1-F13 script-class items) for
economics / economics-old / eco-bm-psych / languages lanes.

Source of defects: data/review/languages-eco-bm-psych-REVIEW.md + CONSISTENCY.md.
Idempotent: every fix recomputes from immutable inputs (part text/topic_codes,
corpus txt) or only fills absent values, so a second run changes nothing.
Usage: python3 pipeline/fixes/fix_hum.py [--dry-run]
Writes: data/mapping/{economics,economics-old,eco-bm-psych,languages}/questions.jsonl
        syllabus-map/eco-bm-psych.md (Eco errata line only)
Backups (pre-fix hashes): data/backup-prefixed/pre-fix-B/ (made by operator).
Does NOT touch topic_codes (LLM retag is separate), maths/sciences/predicted/
pestle/qb6/revisionhub, or any papers.json.
"""
import json, os, re, sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pipeline", "eco-bm-psych"))
import ms_parse  # noqa: E402  (read-only reuse of _strip_echo)

DRY = "--dry-run" in sys.argv
COUNTS = Counter()
SAMPLES = []


def note(key, n=1, sample=None):
    COUNTS[key] += n
    if sample and len(SAMPLES) < 400:
        SAMPLES.append(f"{key}: {sample}")


def load(lane):
    return [json.loads(l) for l in open(os.path.join(ROOT, "data/mapping", lane, "questions.jsonl"))]


def save(lane, recs):
    if DRY:
        return
    path = os.path.join(ROOT, "data/mapping", lane, "questions.jsonl")
    with open(path, "w") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def corpus_txt(lane_dir, basename):
    p = os.path.join(ROOT, "data/corpus", lane_dir, "text", basename)
    return open(p).read() if os.path.exists(p) else None


# ------------------------------------------------------------------ MS parse (widened)
# ms_parse.S/P allow at most 10/8 leading spaces; IB MS indents bare "(ii)" echoes
# by 11+ spaces (e.g. economics 2024-05 P2 MS line 107), so they never split.
Q_RE = re.compile(r"^\s{0,4}(\d{1,2})\.\s*(?=[(A-Z0-9\"'])")
P_RE = re.compile(r"^\s{0,30}\(([a-h])\)\s*(?:\(([ivx]+)\))?\s*")
S_RE = re.compile(r"^\s{0,30}\(([ivx]+)\)\s+")
PAGE_RE = re.compile(r"^\s*(?:\u2013\s*\d+\s*\u2013|\d{4}\s*[\u2013-]\s*\d{4}[A-Z]?\s*$|Turn over\s*$)")
NOISE_RE = ms_parse.NOISE


def parse_wide(text):
    blocks, cur = {}, (None, None, None)
    for line in text.splitlines():
        if NOISE_RE.match(line) or PAGE_RE.match(line):
            continue
        s = line.rstrip()
        if not s.strip():
            continue
        mq = Q_RE.match(s)
        if mq:
            rest = s[mq.end():]
            mp0 = re.match(r"^\s*\(([a-h])\)\s*(?:\(([ivx]+)\))?\s*", rest)
            cur = (mq.group(1), mp0.group(1), mp0.group(2)) if mp0 else (mq.group(1), None, None)
            blocks.setdefault(cur, []).append(s)
            continue
        mp = P_RE.match(s)
        if mp:
            cur = (cur[0], mp.group(1), mp.group(2))
            blocks.setdefault(cur, []).append(s)
            continue
        ms = S_RE.match(s)
        if ms and cur[0] is not None:
            cur = (cur[0], cur[1], ms.group(1))
            blocks.setdefault(cur, []).append(s)
            continue
        blocks.setdefault(cur, []).append(s)
    return {k: "\n".join(v).strip() for k, v in blocks.items()}


def strict_ms_wide(parsed, q_no, label):
    """Exact-key lookup only (no letter-level fallback): unambiguous alignment."""
    m = re.match(r"^([a-h])(?:\(([ivx]+)\))?$", label or "")
    if not m:
        return ""
    v = parsed.get((str(q_no), m.group(1), m.group(2)), "")
    return ms_parse._strip_echo(v) if v.strip() else ""


# ------------------------------------------------------------------ HL / AO / difficulty (F1/F3/F4)
# Guide truth (REVIEW sec.1 + syllabus-map Eco tree): HL-only WHOLE topics are
# 2.4, 2.10, 2.11, 2.12. Shared topics carry HL-only sub-topics, matched by the
# keyword patterns below (2.1 income/substitution effects & diminishing marginal
# utility; 2.2 diminishing marginal returns/increasing marginal costs; 2.3 surplus
# calculations; 2.5 PED along straight-line demand & primary-commodity PED;
# 2.6 primary-commodity PES; 2.7 nudges & stakeholder-effect calculations
# (tax incidence/tariff revenue/quota rent); 2.8 welfare-loss calculations;
# 3.3 weighted CPI, sustainable debt, Phillips curve; 3.4 Lorenz construction &
# average-tax-rate calculations (NOT bare Lorenz/Gini defines, which are SL);
# 3.5 money creation/multiplier/money market; 3.6 Keynesian multiplier
# calculations, crowding out, automatic stabilisers; 4.1 comparative-advantage
# calculations; 4.2 tariff/quota/subsidy stakeholder calculations; 4.4 trade
# creation/diversion & monetary union; 4.5 fixed-vs-floating; 4.6 Marshall-Lerner
# & J-curve; 2.11 theory-of-consumer/firm terms as keyword backstop).
# Code-only membership in 2.6/2.8/2.9 (SL-shared) no longer flags HL.
HL_WHOLE = {"2.4", "2.10", "2.11", "2.12"}
HL_KW = re.compile(
    r"income effect|substitution effect|diminishing marginal utility|diminishing marginal returns|increasing marginal costs?"
    r"|calculat\w*[^.]{0,80}(consumer surplus|producer surplus)|(consumer surplus|producer surplus)[^.]{0,80}calculat"
    r"|straight-line demand|primary commodit\w*[^.]{0,80}(lower|low|higher|less elastic)|(lower|low)\b[^.]{0,40}primary commodit"
    r"|\bnudges?\b|welfare loss|deadweight|tax incidence"
    r"|weighted (?:cpi|consumer price|price index)|sustainable (?:government )?debt|phillips curve"
    r"|construct\w*[^.]{0,40}lorenz|lorenz[^.]{0,40}(construct|draw|calculat)|draw[^.]{0,40}lorenz|average tax rate"
    r"|money creation|money multiplier|money market"
    r"|keynesian multiplier|multiplier[^.]{0,40}calculat|calculat[^.]{0,40}multiplier"
    r"|crowding out|automatic stabili[sz]ers?"
    r"|comparative advantage[^.]{0,80}calculat|calculat[^.]{0,80}comparative advantage|opportunity cost[^.]{0,40}calculat"
    r"|tariff[^.]{0,60}(revenue|incidence|welfare)|quota rent"
    r"|trade (?:creation|diversion)|\bmonetary union\b"
    r"|fixed (?:vs|versus) floating|pegged exchange|marshall[- ]lerner|j[- ]curve"
    r"|theory of (?:the )?(?:consumer|firm)|production function|price discrimination|marginal (?:cost|revenue) (?:curve|analysis)",
    re.I)
CALC = re.compile(r"\b(calculate|compute|determine the (?:value|amount)|find the (?:value|amount))\b", re.I)


def hl_flag(part, codes, course):
    if course == "SL":
        return False
    return bool(set(codes or []) & HL_WHOLE) or bool(HL_KW.search(part.get("text", "") or ""))


def ao_new(part):
    ct = (part.get("command_term") or "").lower()
    t = part.get("text", "") or ""
    m = part.get("marks") or 0
    if ct in ("evaluate", "justify", "recommend") or "to what extent" in t.lower() \
            or (m >= 10 and ct in ("discuss", "examine")):
        return "AO3"
    if ct in ("define", "state", "identify", "outline", "distinguish between", "describe"):
        return "AO1"  # before table/figure regex: fixes "Define ... in Table N" -> AO2 artefact
    if ct in ("calculate", "comment", "analyse", "analyze", "apply", "compare and contrast",
              "construct", "sketch", "draw"):
        return "AO2"  # Sketch/Draw -> AO2 regardless of capitalisation
    if re.search(r"\b(figure|table|data|extract|in this (?:context|country))", t, re.I):
        return "AO2"
    if ct == "explain" and m >= 4:
        return "AO2"
    return "AO2" if m >= 4 else "AO1"


def difficulty_part_new(part):
    ct = (part.get("command_term") or "").lower()
    t = part.get("text", "") or ""
    m = part.get("marks") or 0
    evaluative = ct in ("evaluate", "justify", "recommend", "discuss", "examine") \
        or "to what extent" in t.lower()
    if m >= 10 and evaluative:
        return "enrichment"
    if m >= 10 or m >= 5:
        return "hard"
    if m >= 4 and (ct in ("calculate", "analyse", "analyze", "apply", "comment",
                          "compare and contrast", "construct") or CALC.search(t)):
        return "hard"
    return "core"


def difficulty_q_new(parts, paper=None):
    # enrichment iff synoptic P3 or >=2 enrichment parts (every IB question has
    # one >=10mk evaluative part, so a single one does not make the question
    # enrichment); else hard iff any hard/enrichment part; else core.
    if paper == "3":
        return "enrichment"
    ds = [p.get("difficulty_guess") for p in parts]
    if ds.count("enrichment") >= 2:
        return "enrichment"
    if "hard" in ds or "enrichment" in ds:
        return "hard"
    return "core"


def refresh_flags(rec, flag, present):
    flags = rec.setdefault("review_flags", [])
    if present and flag not in flags:
        flags.append(flag)
    if not present and flag in flags:
        flags.remove(flag)


# ------------------------------------------------------------------ economics lanes
def fix_econ_lane(lane, corpus_dir, with_hl):
    recs = load(lane)
    before = {r["id"]: (len(r.get("parts", [])), len((r.get("markscheme") or {}).get("parts") or {})) for r in recs}
    parsed_cache = {}
    for r in recs:
        parts = r.get("parts", [])
        if with_hl:
            changed_hl = False
            for p in parts:
                new = hl_flag(p, p.get("topic_codes"), r.get("course"))
                if p.get("hl_extension_guess") != new:
                    changed_hl = True
                    note("econ_hl_flag_changed", sample=f"{r['id']} {p['label']} {p.get('hl_extension_guess')}->{new} codes={p.get('topic_codes')}")
                    p["hl_extension_guess"] = new
            if changed_hl:
                refresh_flags(r, "hl_extension", any(p.get("hl_extension_guess") for p in parts))
        for p in parts:
            new_ao = ao_new(p)
            if p.get("ao_guess") != new_ao:
                note("econ_ao_changed", sample=f"{r['id']} {p['label']} {p.get('ao_guess')}->{new_ao} ct={p.get('command_term')}")
                p["ao_guess"] = new_ao
            new_d = difficulty_part_new(p)
            if p.get("difficulty_guess") != new_d:
                note("econ_difficulty_part_changed", sample=f"{r['id']} {p['label']} {p.get('difficulty_guess')}->{new_d} marks={p.get('marks')} ct={p.get('command_term')}")
                p["difficulty_guess"] = new_d
        if parts:
            new_qd = difficulty_q_new(parts, str(r.get("paper")))
            if r.get("difficulty_guess") != new_qd:
                note("econ_difficulty_q_changed", sample=f"{r['id']} {r.get('difficulty_guess')}->{new_qd}")
                r["difficulty_guess"] = new_qd
            new_ao_set = sorted({p.get("ao_guess") for p in parts if p.get("ao_guess")})
            if new_ao_set and r.get("ao_guess") != new_ao_set:
                note("econ_ao_q_changed", sample=r["id"])
                r["ao_guess"] = new_ao_set
        # MS realign: fill only absent labels, exact-key widened parse
        ms = r.setdefault("markscheme", {})
        msp = ms.setdefault("parts", {})
        ms_file = (r.get("source") or {}).get("ms_file")
        if ms_file and parts:
            if ms_file not in parsed_cache:
                txt = corpus_txt(corpus_dir, os.path.splitext(os.path.basename(ms_file))[0] + ".txt")
                parsed_cache[ms_file] = parse_wide(txt) if txt else {}
            parsed = parsed_cache[ms_file]
            for p in parts:
                if p["label"] in msp and str(msp[p["label"]]).strip():
                    continue
                ans = strict_ms_wide(parsed, r.get("q_no"), p["label"])
                if ans:
                    msp[p["label"]] = ans[:2000]
                    note("econ_ms_recovered", sample=f"{r['id']} {p['label']}")
            refresh_flags(r, "ms_partial", any(p["label"] not in msp or not str(msp[p["label"]]).strip() for p in parts))
    # E4 source mislabel annotation (REVIEW sec.1.1): MS labels Q02 a(x) as (ix)
    for r in recs:
        if r["id"] == "ECON-HL-2025-11-TZ0-P3-Q02":
            if "ms_mislabel_source" not in r.get("review_flags", []):
                r.setdefault("review_flags", []).append("ms_mislabel_source")
                note("econ_ms_mislabel_annotated", sample=r["id"])
    save(lane, recs)
    after_ms = sum(1 for r in recs for p in r.get("parts", []) if p["label"] in ((r.get("markscheme") or {}).get("parts") or {}) and str(((r.get("markscheme") or {}).get("parts") or {})[p["label"]]).strip())
    total_parts = sum(len(r.get("parts", [])) for r in recs)
    print(f"{lane}: records={len(recs)} parts={total_parts} ms_present={after_ms} (before_parts_ms={sum(v[1] for v in before.values())})")


# ------------------------------------------------------------------ eco-bm-psych
PSY_HEADINGS = ["Psychology of human relationships", "Developmental psychology", "Health psychology",
                "Biological psychology", "Cognitive psychology", "Sociocultural psychology",
                "Abnormal psychology"]


def fix_psych_bleed(recs):
    for r in recs:
        if r.get("subject") != "Psychology":
            continue
        s = r.get("stem_text") or ""
        for h in PSY_HEADINGS:
            if s.rstrip().endswith(h) and len(s) > len(h) + 10:
                cut = s.rstrip()[: -len(h)].rstrip()
                if cut.endswith("."):
                    r["stem_text"] = cut
                    note("psy_stem_heading_stripped", sample=f"{r['id']} -{h!r} len {len(s)}->{len(cut)}")
                break


def fix_bm_q03b(recs):
    for r in recs:
        if r["id"] != "BM-HLSL-2025-05-TZ3-P1-Q03":
            continue
        if "(b)" in (r.get("stem_text") or "") and r.get("total_marks") == 4:
            note("bm_q03b_already_present")
            return
        ms_file = (r.get("source") or {}).get("paper_file", "")
        txt = corpus_txt("eco-bm-psych", os.path.splitext(os.path.basename(ms_file))[0] + ".txt") or ""
        ma = re.search(r"\(a\)\s+(Describe one non-financial reward.*?)(\s{2,}|\[2\])", txt, re.S)
        mb = re.search(r"\(b\)\s+(Describe one financial reward.*?)(\s{2,}|\[2\])", txt, re.S)
        if not (ma and mb):
            note("bm_q03b_NOT_recovered", sample=r["id"])
            if "part_b_missing_source" not in r.get("review_flags", []):
                r.setdefault("review_flags", []).append("part_b_missing_source")
            return
        a_text = re.sub(r"\s+", " ", ma.group(1)).strip()
        b_text = re.sub(r"\s+", " ", mb.group(1)).strip()
        a_text = re.sub(r"\s*\[2\]\s*$", "", a_text).strip()
        b_text = re.sub(r"\s*\[2\]\s*$", "", b_text).strip()
        r["stem_text"] = f"(a) {a_text} (b) {b_text}"
        r["total_marks"] = 4
        note("bm_q03b_recovered", sample=f"{r['id']} b={b_text!r} total 2->4 (MS whole already contained (b) text)")


def fix_bm_p3_criteria(recs):
    for r in recs:
        if r.get("subject") != "Business Management" or str(r.get("paper")) != "3":
            continue
        ms_file = (r.get("source") or {}).get("ms_file", "")
        txt = corpus_txt("eco-bm-psych", os.path.splitext(os.path.basename(ms_file))[0] + ".txt") or ""
        titled_colon, titled_dash = {}, {}
        for line in txt.splitlines():
            m = re.match(r"\s*Criterion\s+([A-D])\s*[:\u2013-]\s*(.+?)\s*$", line)
            if not m:
                continue
            letter, title = m.group(1), m.group(2).strip()
            bucket = titled_colon if ":" in line.split("Criterion")[1][:4] else titled_dash
            bucket.setdefault(letter, f"{letter}: {title}")
        chosen = titled_colon if len(titled_colon) == 4 else titled_dash
        if len(chosen) != 4:
            note("bm_p3_criteria_NOT_found", sample=r["id"])
            continue
        crit = [chosen[L] for L in "ABCD"]
        for p in r.get("parts", []):
            if str(p.get("label")) == "3":
                if p.get("criteria") != crit:
                    p["criteria"] = crit
                    note("bm_p3_criteria_added", sample=f"{r['id']} {crit}")


def _norm_ws(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def fix_specimen_ms(recs):
    txt = corpus_txt("eco-bm-psych", "2027-specimen_psych_p0_na_na_specimen.txt")
    if not txt:
        note("psy_specimen_txt_missing")
        return
    lines = txt.splitlines()
    region_starts = [i for i, l in enumerate(lines) if l.strip() == "Markscheme"]
    if len(region_starts) != 3:
        note("psy_specimen_regions_unexpected", sample=str(region_starts))
        return
    # marker lines: "N.   <stem...>" sequential within each MS region
    marker_re = re.compile(r"^\s*(\d)\.\s{2,}\S")
    for r in recs:
        if r.get("era") != "psy-2027":
            continue
        paper = int(r["paper"])
        start = region_starts[paper - 1]
        end = region_starts[paper] if paper < 3 else len(lines)
        markers = [i for i in range(start, end) if marker_re.match(lines[i])]
        qno = str(int(r["q_no"]))
        stem_head = _norm_ws(re.sub(r"\x08", "", r.get("stem_text", "")))[:40]
        found = None
        for k, mi in enumerate(markers):
            if marker_re.match(lines[mi]).group(1) != qno:
                continue
            head = _norm_ws(lines[mi])
            head = re.sub(r"^\d+\.\s+", "", head)
            joined = _norm_ws(" ".join(lines[mi:mi + 4]))
            joined = re.sub(r"^\d+\.\s+", "", joined)
            if stem_head and (joined.startswith(stem_head[:30]) or head.startswith(stem_head[:30])):
                nxt = markers[k + 1] if k + 1 < len(markers) else end
                found = "\n".join(lines[mi:nxt])
                break
        if not found:
            note("psy_specimen_ms_NOT_segmented", sample=r["id"])
            continue
        keep = []
        for l in found.splitlines():
            if re.match(r"^\s*(\u2013\s*\d+\s*\u2013|www\.|XXXX)", l):
                continue
            keep.append(l.rstrip())
        block = "\n".join(keep).strip()
        m = re.search(r"\[\d{1,2}\]", block)
        if m and m.start() < 500:
            block = block[m.end():].strip()
        block = _norm_ws(block)[:4000]
        ms = r.setdefault("markscheme", {})
        if ms.get("parts", {}).get("whole") != block:
            ms["parts"] = {"whole": block}
            note("psy_specimen_ms_segmented", sample=f"{r['id']} len={len(block)}")


# ------------------------------------------------------------------ languages
def clean_part_text(s):
    if s is None:
        return s
    orig = s
    ep = r"(?=\s*\d{2}EP\d{2}\s*[\u2013-]\s*\d+\s*[\u2013-]\s*\d{4}|\s*$)"
    s = re.sub(r"\s*Notes/Notas:.*?" + ep, " ", s)
    s = re.sub(r"\s*(?:Do not write on this page|Veuillez ne pas \u00e9crire sur cette page|No escriba en esta p\u00e1gina).*?" + ep, " ", s)
    s = re.sub(r"\s*Turn over / Tournez la page / V\u00e9ase al dorso\s*", " ", s)
    s = re.sub(r"\s*\d{2}EP\d{2}\s*[\u2013-]\s*\d+\s*[\u2013-]\s*\d{4}\s*[\u2013-]\s*\d{3,4}\s*", " ", s)
    s = re.sub(r"^\s*\[\s*[-\u2013]\s*\d+\s*[-\u2013]\s*\]\s*", "", s)
    if "\ufffd" in s or "\x08" in s:
        s = s.replace("\x08", " ")
        s = re.sub(r"\ufffd+", " ", s)
        s = re.sub(r" {2,}", " ", s)
    return s.strip()


def subst_len(s):
    return len(re.sub(r"[^A-Za-z\u00c0-\u00ff0-9]", "", clean_part_text(s) or ""))


def basename_index():
    idx = set()
    base = os.path.join(ROOT, "data/corpus/languages")
    for dp, _dn, fn in os.walk(base):
        idx.update(fn)
    return idx


def parse_n25_ms(txt):
    """Column-aware parse of Nov-2025 FR reading MS (bare question numbers,
    multi-line target-answer column). Header labels sit centred over their
    columns, so the target column start is detected from the data rows
    (modal answer-start index per section); Accepter/Ne-pas columns and the
    Points column are separated from target text by wide gaps."""
    sections, cur_sec = [], None
    for line in txt.splitlines():
        if "R\u00e9ponse cible" in line and "Question" in line:
            cur_sec = []
            sections.append(cur_sec)
            continue
        if cur_sec is not None:
            cur_sec.append(line)
    out = {}
    marker = re.compile(r"^\s{0,3}(\d{1,2})\s{2,}")
    for sec in sections:
        starts = Counter()
        for line in sec:
            m = marker.match(line)
            if m:
                rest = line[m.end():]
                lead = len(rest) - len(rest.lstrip())
                starts[m.end() + lead] += 1
        if not starts:
            continue
        rstart = starts.most_common(1)[0][0]
        cur, expected = None, None
        for line in sec:
            if re.match(r"^\s*Texte\s+[ABC]\b", line) or re.search(r"\bTotal\b", line) \
                    and re.match(r"^\s*\d{1,2}\.\s+Total\b", line):
                cur = None
                continue
            m = marker.match(line)
            if m and (expected is None or int(m.group(1)) == expected):
                cur = m.group(1)
                expected = int(cur) + 1
                seg = line[rstart:] if len(line) > rstart else ""
                apos = rstart + (len(seg) - len(seg.lstrip())) if seg.strip() else None
                chunk = re.split(r"\s{3,}", seg.strip())[0] if seg.strip() and apos is not None and apos <= rstart + 1 else ""
                out[cur] = chunk
                continue
            if cur is not None and len(line) > rstart and line[rstart] != " " and line[:rstart].strip() == "":
                chunk = re.split(r"\s{3,}", line[rstart:].strip())[0]
                if chunk:
                    out[cur] = (out[cur] + " " + chunk).strip()
    return {k: re.sub(r"\s+", " ", v).strip() for k, v in out.items()}


def lang_corpus_dir(name):
    for sub in ("french-b", "french-ab", "english-ll"):
        p = os.path.join(ROOT, "data/corpus/languages", sub)
        for dp, _dn, fn in os.walk(p):
            if name in fn:
                return dp
    return None


def fix_languages():
    recs = load("languages")
    idx = basename_index()
    n25_cache = {}
    for r in recs:
        # .pdf.pdf -> .pdf (verify stripped basename exists in corpus)
        src = r.get("source") or {}
        for key in ("paper_file", "ms_file", "text_booklet_file"):
            v = src.get(key)
            if v and ".pdf.pdf" in v:
                nv = v.replace(".pdf.pdf", ".pdf")
                if os.path.basename(nv) in idx:
                    src[key] = nv
                    note("lang_pdfpdf_fixed", sample=f"{r['id']} {key}")
                else:
                    note("lang_pdfpdf_NOT_on_disk", sample=f"{r['id']} {key} {nv}")
        ms = r.get("markscheme") or {}
        v = ms.get("source_file")
        if v and ".pdf.pdf" in v:
            nv = v.replace(".pdf.pdf", ".pdf")
            if os.path.basename(nv) in idx:
                ms["source_file"] = nv
                note("lang_pdfpdf_fixed_ms", sample=r["id"])
        # junk listening parts: P2L, no options, <12 substantive chars after
        # stripping replacement glyphs / page markers (extraction garbage only;
        # legit short cloze stems carry options and are kept)
        parts = r.get("parts", [])
        if str(r.get("paper")) == "2L":
            kept = []
            for p in parts:
                if not p.get("options") and subst_len(p.get("text")) < 12:
                    note("lang_junk_part_removed", sample=f"{r['id']} label={p['label']} text={p.get('text')!r}")
                else:
                    kept.append(p)
            if len(kept) != len(parts):
                r["parts"] = parts = kept
                if "junk_parts_removed" not in r.get("review_flags", []):
                    r.setdefault("review_flags", []).append("junk_parts_removed")
        for p in parts:
            ct = clean_part_text(p.get("text"))
            if ct != p.get("text"):
                note("lang_part_text_cleaned", sample=f"{r['id']} {p['label']}")
                p["text"] = ct
        # dedupe review flags (F9/L5)
        flags = r.get("review_flags")
        if flags:
            ded = list(dict.fromkeys(flags))
            if ded != flags:
                r["review_flags"] = ded
                note("lang_dup_flags_deduped", sample=r["id"])
        # N25 FR reading MS (12 records: 2025-11, paper 2R, empty MS parts)
        ms = r.get("markscheme") or {}
        if r.get("session") == "2025-11" and str(r.get("paper")) == "2R" and not (ms.get("parts") or {}):
            ms_name = (r.get("source") or {}).get("ms_file")
            if ms_name:
                if ms_name not in n25_cache:
                    d = lang_corpus_dir(ms_name)
                    txt = open(os.path.join(d, ms_name.rsplit(".pdf", 1)[0] + ".txt")).read() if d else ""
                    n25_cache[ms_name] = parse_n25_ms(txt) if txt else {}
                answers = n25_cache[ms_name]
                new_parts = {}
                for p in r.get("parts", []):
                    a = answers.get(str(p["label"]), "")
                    new_parts[str(p["label"])] = a
                    if a:
                        note("lang_n25_ms_answer", sample=f"{r['id']} {p['label']}={a[:60]!r}")
                    else:
                        note("lang_n25_ms_still_empty", sample=f"{r['id']} {p['label']}")
                if any(new_parts.values()):
                    r.setdefault("markscheme", {})["parts"] = new_parts
                    note("lang_n25_record_fixed", sample=r["id"])
                else:
                    note("lang_n25_record_NOT_fixed", sample=r["id"])
    save("languages", recs)
    n_rec = sum(1 for r in recs if "junk_parts_removed" in (r.get("review_flags") or []))
    print(f"languages: records={len(recs)} parts={sum(len(r.get('parts', [])) for r in recs)} junk_records={n_rec}")


# ------------------------------------------------------------------ syllabus errata
ERRATA = ("> Errata (2026-12-09, REVIEW \u00a71): Eco Unit 2 runs 2.1\u20132.12; 2.12 "
          "\u2018market\u2019s inability to achieve equity\u2019 is real and HL-only. "
          "HL-only whole subtopics: 2.4, 2.10, 2.11, 2.12.")


def fix_syllabus():
    path = os.path.join(ROOT, "syllabus-map/eco-bm-psych.md")
    txt = open(path).read()
    if "Errata (2026-12-09" in txt:
        note("syllabus_errata_present")
        return
    anchor = "Quant tagging:"
    if anchor not in txt:
        note("syllabus_errata_NOT_inserted")
        return
    txt = txt.replace(anchor, ERRATA + "\n" + anchor, 1)
    if not DRY:
        open(path, "w").write(txt)
    note("syllabus_errata_inserted")


def main():
    fix_econ_lane("economics", "economics", with_hl=True)
    fix_econ_lane("economics-old", "economics-old", with_hl=False)
    ebp = load("eco-bm-psych")
    fix_psych_bleed(ebp)
    fix_bm_q03b(ebp)
    fix_bm_p3_criteria(ebp)
    fix_specimen_ms(ebp)
    save("eco-bm-psych", ebp)
    print(f"eco-bm-psych: records={len(ebp)}")
    fix_languages()
    fix_syllabus()
    print("MODE:", "dry-run (no writes)" if DRY else "APPLIED")
    for k in sorted(COUNTS):
        print(f"COUNT {k} = {COUNTS[k]}")
    for s in SAMPLES[:int(os.environ.get("SAMPLES", "60"))]:
        print("SAMPLE", s)


if __name__ == "__main__":
    main()
