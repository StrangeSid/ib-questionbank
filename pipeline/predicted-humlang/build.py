#!/usr/bin/env python3
"""Segment predicted BM/Psych/English papers -> data/mapping/predicted-humlang/.

Provenance SEPARATE lane: every record provenance.type == "predicted" with
verbatim cover header. Never merged into past-paper lanes.
Cohort logic (syllabus-map):
 - BM m26 vs bm-2024 (P2 SL40/HL50 separate stimuli SecA/B; P3 2+6+17;
   HL-only subtopics in an SL paper -> not-aligned; NO P1/statement in index)
 - Psych m26+UNK vs psy-2019 (P1 49, P2 22/44, P3 24). NOT psy-2027 format
   (specimen: P1 35 A/B/C, P2 35 own-practicals) -> no 2027-format set exists.
 - English m26 vs eng-2026 (Lit P2 = 25 marks confirms); UNK/RV vs eng-2026:
   P1 unchanged -> aligned, P2 30-mark era -> partial.
Identical SL+HL bodies (Psych P1/P2, English P1) emitted once as HLSL.
Dedup: normalised stem-hash vs eco-bm-psych + languages + predicted-stem maps.
Topic tagging reuses pipeline/eco-bm-psych/taxonomy.py (read-only import).
Outputs: questions.jsonl (aligned+partial only), papers.json, SUMMARY.md
"""
import hashlib, json, os, re, sys

REPO = "/Users/sid/Documents/proj/ib-questionbank"
TAXDIR = os.path.join(REPO, "pipeline/eco-bm-psych")
sys.path.insert(0, TAXDIR)
from taxonomy import tag_bm, tag_psy_old, _score, BM as BM_RULES  # noqa

CORPUS = os.path.join(REPO, "data/corpus/predicted-humlang")
OUT = os.path.join(REPO, "data/mapping/predicted-humlang")
TEXT = os.path.join(CORPUS, "text")

HL_ONLY_BM = {"2.5", "2.7", "3.6", "3.9", "4.3", "4.6", "5.3", "5.6", "5.7", "5.8", "5.9"}
COMMANDS = ["Define", "Calculate", "Explain", "Describe", "Outline", "Identify",
            "State", "Comment", "Discuss", "Evaluate", "Recommend", "Suggest",
            "Distinguish", "Construct", "Determine", "Analyse", "Analyze",
            "Examine", "Compare", "Using", "Suggest", "Restate"]

PUB_RDA = "RevisionDojo (Revision Dojo Archive)"
VERBATIM = {
    "BM-M26": "M26 Predicted Paper / Prepared by RevisionDojo",
    "PSY-M26": "M26 Predicted paper / Prepared by RevisionDojo",
    "PSY-UNK": "revisiondojo.com (no Prepared-by line on cover)",
    "ENGLL-M26": "M26 Prediction Exam / Prepared by RevisionDojo",
    "ENLIT-M26": "Predicted Paper 1 / Predicted Paper 2 — revisiondojo.com",
    "EN-UNK": "Predicted Paper 1 / Predicted Paper 2 — revisiondojo.com",
    "RV-M25": "IB English LangLit HL / Prediction Exam May 2025 / Answer both questions below. (RV web print, EduBridge banner)",
}


def strip_boiler(t):
    t = re.sub(r"[\u200b\u200e\u200f\ufeff\uf000-\uf8ff]", "", t)
    t = re.sub(r"\(This question continues[^)]*\)", " ", t, flags=re.I)
    t = re.sub(r"\(Question\s+\d+\s+continued\)", " ", t, flags=re.I)
    t = re.sub(r"(?im)^\s*revisiondojo\.com\s*$", "", t)
    t = re.sub(r"\b(?:www\.)?revisiondojo\.com\b", "", t, flags=re.I)
    t = re.sub(r"(?<!\d)[–-]\s*\d{1,3}\s*[–-](?!\d)", " ", t)
    t = re.sub(r"(?im)^\s*Turn over\.?\s*$", "", t)
    return t


def clean(t):
    t = strip_boiler(t)
    t = t.replace("\f", " ")
    return re.sub(r"\s+", " ", t).strip()


def read(canon):
    p = os.path.join(TEXT, canon[:-4] + ".txt")
    if not os.path.exists(p):
        return ""
    t = open(p, encoding="utf-8", errors="replace").read()
    return re.sub(r"[\u200b\u200e\u200f\ufeff]", "", t)


def _strip_ms_cover(raw_txt):
    """Drop cover/instructions/markbands preamble from markscheme text."""
    pages = raw_txt.split("\f")
    # Drop page 1 cover if multi-page PDF
    if len(pages) > 1 and any(w in pages[0] for w in ("Markscheme", "Marking notes", "Instructions to candidates", "Predicted Paper", "Predicted paper", "Markscheme / Sample")):
        # For UNK P1/P2/P3 MS where content starts on page 1 or 2, keep pages containing questions
        p0_has_q = bool(re.search(r"(?m)^\s*(?:1\.|Section A|Abnormal psychology|Text 1\b)", pages[0]))
        if not p0_has_q:
            pages = pages[1:]
    kept = []
    for pg in pages:
        s = pg.strip()
        if not s:
            continue
        if ("Instructions to candidates" in s and "Do not open this examination paper" in s) or \
           ("General marking instructions" in s and "guidelines to assist marking" in s) or \
           ("confidential and for the exclusive use" in s):
            continue
        if re.search(r"(?:Section [AB] markbands|Paper 2 assessment criteria|Assessment Criteria|markbands (?:on page|below) should be used)", s) and \
           not re.search(r"(?m)^\s*(?:Section [AB]\s*$|Abnormal psychology|1\.\s+|1a\.)", s):
            continue
        kept.append(pg)
    txt = "\n".join(kept) if kept else raw_txt
    txt = re.sub(r"(?is)^.*?Instructions to candidates:.*?\[\d+\s*marks\]\.?", "", txt)
    return clean(txt)


def ms_excerpt(ms_canon, stem, qno="", hint=""):
    if not ms_canon:
        return ""
    raw = read(ms_canon)
    if not raw:
        return ""
    txt = _strip_ms_cover(raw)
    if not txt:
        txt = clean(raw)
    qnum = re.sub(r"^(?:text|[A-Z]+-)", "", str(qno)) if qno else ""
    probe_src = clean(hint or stem)
    i = -1
    if qnum and probe_src:
        m = re.search(r"(?:^|\s)" + re.escape(qnum) + r"\.\s+" + re.escape(probe_src[:20]), txt, re.I)
        if m:
            i = m.start()
    if i < 0 and len(probe_src) >= 6:
        for klen in (48, 30, len(probe_src)):
            if len(probe_src) >= klen:
                pos = txt.lower().find(probe_src.lower()[:klen])
                if pos >= 0:
                    i = pos
                    break
    if i < 0 and len(probe_src) >= 16:
        alnum = re.sub(r"[^a-z0-9 ]", "", probe_src.lower())[:24].strip()
        if alnum:
            i = txt.lower().find(alnum)
    if i < 0 and qnum:
        m = re.search(r"(?:^|\s)" + re.escape(qnum) + r"(?:a\.|\(a\)\.?|\.\s*(?:\([a-d]\)|Text type|[A-Z]))", txt)
        if m:
            i = m.start()
    if i >= 0:
        return txt[i: i + 2200].lstrip()
    return txt[:1800].strip()


def command_of(text):
    for c in COMMANDS:
        if re.search(r"\b" + c + r"\b", text[:60], re.I):
            return c
    return None


def norm_hash(s):
    n = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return hashlib.sha256(n.encode()).hexdigest()


def existing_hashes():
    h = {}
    for rel in ["data/mapping/eco-bm-psych/questions.jsonl",
                "data/mapping/languages/questions.jsonl",
                "data/mapping/predicted-stem/questions.jsonl"]:
        p = os.path.join(REPO, rel)
        if not os.path.exists(p):
            continue
        for line in open(p, encoding="utf-8", errors="replace"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            stem = r.get("stem_text", "") or ""
            parts = " ".join(x.get("text", "") for x in r.get("parts", []) if isinstance(x, dict))
            h[norm_hash(stem + " " + parts)] = r.get("id", rel)
            if stem:
                h[norm_hash(stem)] = r.get("id", rel)
    return h


EXISTING = existing_hashes()
records, examined = [], []
seen_local = {}


def emit(rec, dedup_text=None):
    """rec dict; returns True if emitted (aligned/partial, not dup)."""
    examined.append(rec)
    dtext = dedup_text if dedup_text is not None else rec["stem_text"]
    stem_key = norm_hash(dtext + " " + " ".join(p["text"] for p in rec["parts"]))
    rec["_stem_hash"] = stem_key
    if rec["verdict"] == "not-aligned":
        return False
    if stem_key in EXISTING:
        rec["verdict"] = "not-aligned"
        rec["verdict_reason"] = (rec.get("verdict_reason", "") + f" duplicate of existing {EXISTING[stem_key]}").strip()
        return False
    if stem_key in seen_local:
        rec["verdict_reason"] = (rec.get("verdict_reason", "") +
                                 f" exact duplicate within lane of {seen_local[stem_key]}").strip()
        examined[-1] = rec
        return False
    seen_local[stem_key] = rec["id"]
    records.append(rec)
    return True


def base(id_, subject, course, era, session, paper, q_no, stem, parts, total,
         codes, conf, difficulty, ms_canon, paper_canon, pub_key, verdict, reason,
         facets=None, flags=None, src_pub=None, verbatim=None, ms_hint=""):
    return {
        "id": id_, "subject": subject, "course": course, "era": era,
        "session": session, "tz": "", "paper": paper, "q_no": q_no,
        "stem_text": stem, "parts": parts, "total_marks": total,
        "topic_codes": codes, "topic_confidence": conf,
        "difficulty_guess": difficulty,
        "markscheme": {"source_file": f"data/corpus/predicted-humlang/markschemes/{ms_canon}" if ms_canon else "",
                       "parts": ({"whole": ms_excerpt(ms_canon, stem, qno=q_no, hint=ms_hint)} if ms_canon else {})},
        "assets": [], "source": {"paper_file": f"data/corpus/predicted-humlang/papers/{paper_canon}",
                                 "paper_url": "", "ms_file": f"data/corpus/predicted-humlang/markschemes/{ms_canon}" if ms_canon else "",
                                 "ms_url": ""},
        "provenance": {"type": "predicted",
                       "publisher_verbatim": verbatim or VERBATIM[pub_key],
                       "collection_label": pub_key,
                       "publisher": src_pub or PUB_RDA},
        "verdict": verdict, "verdict_reason": reason,
        "review_flags": flags or [],
        **({"facets": facets} if facets else {}),
    }


# ---------------------------------------------------------------- BM
def parse_bm_parts(block):
    heads = list(re.finditer(r"\(([a-d])\)(?:\((i|ii|iii|iv)\))?\s+", block))
    parts = []
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(block)
        seg = clean(block[m.end():end])
        seg = re.sub(r"revisiondojo\.com.*$", "", seg).strip()
        mk = re.findall(r"\[(\d+)\]", seg)
        marks = int(mk[-1]) if mk else None
        txt = re.sub(r"\s*\[\d+\]\s*$", "", seg).strip()
        label = m.group(1) + (f"({m.group(2)})" if m.group(2) else "")
        parts.append({"label": label, "text": txt, "marks": marks,
                      "command_term": command_of(txt)})
    return parts


def bm_difficulty(parts):
    tot = sum(p["marks"] or 0 for p in parts)
    mx = max((p["marks"] or 0) for p in parts) if parts else 0
    if mx >= 9:  # long discuss/evaluate/recommend part (SecB extended, P3c)
        return "enrichment"
    if tot >= 5 or mx >= 4 or len(parts) >= 3:
        return "hard"
    return "core"


def build_bm():
    jobs = [
        ("RDA-BM-SL-M26-P2.pdf", "RDA-BM-SL-M26-P2MS.pdf", "SL", "2"),
        ("RDA-BM-HL-M26-P2.pdf", "RDA-BM-HL-M26-P2MS.pdf", "HL", "2"),
    ]
    for canon, mscanon, course, paper in jobs:
        txt = read(canon)
        secb = txt.find("Section B")
        heads = list(re.finditer(r"(?m)^\s*(\d+)\.\s+([A-Z][^\n]{2,50})\s*$", txt))
        for hi, m in enumerate(heads):
            qno = m.group(1); title = clean(m.group(2))
            start = m.start(); end = heads[hi + 1].start() if hi + 1 < len(heads) else len(txt)
            block = txt[start:end]
            parts = parse_bm_parts(block)
            if not parts:
                continue
            pre = block[:block.find("(" + parts[0]["label"][0] + ")")] if parts else block
            stem = clean(pre)
            stem = re.sub(r"^\d+\.\s*", "", stem)
            if stem.startswith(title):
                stem = stem[len(title):].strip(" .:-")
            # Tag on PARTS text only: stimulus narrative otherwise primes
            # false codes (e.g. social-enterprise prose -> 1.2/2.1 noise).
            all_text = " ".join(p["text"] for p in parts)
            codes, conf, tools = tag_bm(all_text)
            # augment with weight-1 taxonomy hits tag_bm drops (e.g. "cooperative"->1.2)
            scores, _h = _score(BM_RULES, all_text)
            extra = [c for c, s in sorted(scores.items(), key=lambda kv: -kv[1])
                     if s >= 1 and c not in codes]
            for c in extra:
                if len(codes) >= 3:
                    break
                codes.append(c)
                conf = "med"
            verdict, reason = "aligned", "bm-2024 format: P2 SecA/SecB separate stimuli, marks as printed"
            hl_hit = sorted(set(codes) & HL_ONLY_BM)
            if course == "SL" and hl_hit:
                if set(codes) <= HL_ONLY_BM:
                    verdict, reason = "not-aligned", f"HL-only subtopic(s) {hl_hit} in SL paper (bm-2024 HL flags)"
                else:
                    verdict, reason = "partial", f"contains HL-extension subtopic(s) {hl_hit} within mixed SL question"
            total = sum(p["marks"] or 0 for p in parts) or None
            sec = "B" if start > secb else "A"
            rec = base(f"PRED-RDA-BM-{course}-M26-P{paper}-Q{qno}", "Business Management",
                       course, "bm-2024", "predicted-M26", paper, qno,
                       f"[{title}] {stem}" if stem else title, parts, total,
                       codes, conf, bm_difficulty(parts), mscanon, canon, "BM-M26",
                       verdict, reason,
                       facets={"case_title": title, "section": sec, "toolkit": tools},
                       flags=(["hl_extension_in_sl"] if (course == "SL" and hl_hit) else []) +
                             (["part_marks_not_printed_in_extract"] if any(p["marks"] is None for p in parts) else []),
                       ms_hint=parts[0]["text"])
            emit(rec)
    # P3
    canon, mscanon = "RDA-BM-HL-M26-P3.pdf", "RDA-BM-HL-M26-P3MS.pdf"
    txt = read(canon)
    gb_pos = txt.find("GreenBite (GB)")
    q_start_m = re.search(r"(?m)^\s*1\.\s+With reference to business management", txt)
    res_raw = txt[gb_pos:q_start_m.start()] if (gb_pos >= 0 and q_start_m) else ""
    res_raw = re.sub(r"Companies, products, or individuals named in the stimulus.*?coincidental\.", "", res_raw, flags=re.S)
    res_text = clean(res_raw)
    body = txt[txt.rfind("fictitious"):] if "fictitious" in txt else txt
    for m in re.finditer(r"(?ms)^\s*(\d+)\.\s+(.+?)(?=\n\s*\d+\.\s+|\Z)", body):
        qno, qtext = m.group(1), clean(m.group(2))
        mk = re.findall(r"\[(\d+)\]", qtext)
        marks = int(mk[-1]) if mk else None
        qtext = re.sub(r"\s*\[\d+\]\s*$", "", qtext)
        diff = {2: "core", 6: "hard", 17: "enrichment"}.get(marks, "hard")
        # P3 tags from question + resource content actually read (Res1 circular
        # model/premium pricing; Res2 batch->mass production + ARR investment;
        # Res3 STEEPLE extract; Res5 quality recall). Q3 is a whole-case plan.
        p3_tags = {
            "1": (["1.1"], "med", ["TOOL.CIRCULAR"]),
            "2": (["5.1", "4.5"], "med", ["TOOL.CIRCULAR"]),
            "3": (["5.2", "3.8"], "low", ["TOOL.STEEPLE", "TOOL.CIRCULAR", "TOOL.ANSOFF"]),
        }
        codes, conf, tools = p3_tags.get(qno, ([], "low", []))
        full_stem = f"{res_text} Question {qno}: {qtext}" if res_text else qtext
        emit(base(f"PRED-RDA-BM-HL-M26-P3-Q{qno}", "Business Management", "HL",
                  "bm-2024", "predicted-M26", "3", qno,
                  full_stem,
                  [], marks, codes, conf, diff, mscanon, canon, "BM-M26", "aligned",
                  "bm-2024 P3 format 2+6+17, unseen social-enterprise stimulus with resources",
                  facets={"case_title": "GreenBite (GB)", "stimulus": "Resources 1-5 in paper PDF", "toolkit": tools},
                  flags=["resource4_email_blank_in_text_extract"] if qno == "3" else [],
                  ms_hint=qtext))


# ---------------------------------------------------------------- Psych (psy-2019)
PSY27_NOTE = "not psy-2027 format (specimen P1[35] A/B/C, P2[35] own-practicals vs this [49]/[22-44]/[24])"


def psy_area_from_heading(h):
    h = h.lower()
    if "biolog" in h: return "CORE-BIO"
    if "cognit" in h: return "CORE-COG"
    if "sociocultur" in h: return "CORE-SOCIO"
    if "abnormal" in h: return "OPT-ABNORMAL"
    if "development" in h: return "OPT-DEVELOPMENTAL"
    if "health" in h: return "OPT-HEALTH"
    if "human relationships" in h: return "OPT-HR"
    return None


def build_psy_p1(canon, mscanon, coll, pubkey, skip_q5=False):
    txt = read(canon)
    secb = txt.find("Section B")
    # area headings with positions
    heads = [(m.start(), clean(m.group(0))) for m in re.finditer(
        r"(?m)^\s*(Biological approach[^\n]*|Cognitive approach[^\n]*|Sociocultural approach[^\n]*)\s*$", txt)]
    for m in re.finditer(r"(?m)^\s*(\d+)\.\s+(.+?)(?=\n\s*\d+\.\s+|\n\s*Section B|\Z)", txt, re.S):
        qno = m.group(1)
        if int(qno) > 6:
            continue
        if skip_q5 and qno == "5":
            continue  # M26 P1 SecB Q5 differs SL vs HL; emitted per-level below
        qtext = clean(m.group(2))
        mk = re.findall(r"\[(\d+)\]", qtext)
        marks = int(mk[-1]) if mk else (22 if int(qno) > 3 else 9)
        qtext = re.sub(r"\s*\[\d+\]\s*$", "", qtext)
        qtext = re.sub(r"revisiondojo\.com.*$", "", qtext).strip()
        # strip next section's heading swallowed by lookahead (e.g. "[9] Sociocultural approach...")
        qtext = re.sub(r"\s*\[9\]\s*(Biological|Cognitive|Sociocultural) approach.*$", "", qtext).strip()
        qtext = re.sub(r"\s+(Biological|Cognitive|Sociocultural) approach to understanding behavi\w*$", "", qtext).strip()
        area = None
        for pos, h in heads:
            if pos < m.start():
                area = psy_area_from_heading(h)
        if int(qno) > 3:  # Section B essays run bio / cog / socio in both sets
            area = {4: "CORE-BIO", 5: "CORE-COG", 6: "CORE-SOCIO"}.get(int(qno), area)
        codes, conf = tag_psy_old(qtext, area)
        diff = "enrichment" if marks >= 22 else "hard"
        sec = "B" if m.start() > secb else "A"
        emit(base(f"PRED-RDA-PSY-HLSL-{coll}-P1-Q{qno}", "Psychology", "HLSL",
                  "psy-2019", f"predicted-{coll}", "1", qno, qtext, [], marks,
                  codes, conf, diff, mscanon, canon, pubkey, "aligned",
                  f"psy-2019 P1 {'Section B essay' if sec=='B' else 'Section A SAQ'} [49 total]; {PSY27_NOTE}",
                  facets={"section": sec, "levels_shared": ["SL", "HL"], "psy2027_format_check": PSY27_NOTE},
                  flags=["sl_hl_identical_paper"]))


def build_psy_p2(canon, mscanon, coll, pubkey, sl_cover_flag=False):
    txt = read(canon)
    opt_heads = [(m.start(), clean(m.group(0))) for m in re.finditer(
        r"(?m)^\s*(Abnormal psychology|Developmental psychology|Health psychology|Psychology of human relationships)\s*$", txt)]
    # numbered items after each heading
    for oi, (pos, h) in enumerate(opt_heads):
        area = psy_area_from_heading(h)
        endpos = opt_heads[oi + 1][0] if oi + 1 < len(opt_heads) else len(txt)
        seg = txt[pos:endpos]
        items = list(re.finditer(r"(?m)^\s*(\d+)\.\s+", seg))
        for ii, m in enumerate(items):
            s = m.start(); e = items[ii + 1].start() if ii + 1 < len(items) else len(seg)
            qtext = clean(seg[m.end():e])
            qtext = re.sub(r"revisiondojo\.com.*$", "", qtext).strip()[:600]
            if len(qtext) < 15:
                continue
            codes, conf = tag_psy_old(qtext, area)
            qno = f"{area.replace('OPT-','')}-{m.group(1)}"
            flags = ["sl_hl_identical_paper"]
            if sl_cover_flag:
                flags.append("sl_variant_cover_duration_2h_error")
            emit(base(f"PRED-RDA-PSY-HLSL-{coll}-P2-Q{qno}", "Psychology", "HLSL",
                      "psy-2019", f"predicted-{coll}", "2", qno, qtext, [], 22,
                      codes, conf, "enrichment", mscanon, canon, pubkey, "aligned",
                      f"psy-2019 P2 option question (SL 1-of options / HL 2-of-2-options, [22]); {PSY27_NOTE}",
                      facets={"option": h, "levels_shared": ["SL", "HL"], "psy2027_format_check": PSY27_NOTE},
                      flags=flags))


def build_psy_p3(canon, mscanon, coll, pubkey):
    txt = read(canon)
    ans_pos = txt.find("Answer all of the following three questions")
    stim_start = txt.find("The stimulus material below")
    if coll == "UNK" and "This is a fabricated story" in txt:
        stim_start = txt.find("This is a fabricated story")
    study_raw = txt[stim_start:ans_pos] if (stim_start >= 0 and ans_pos > stim_start) else ""
    study_text = clean(study_raw)
    body = txt[ans_pos:]
    for m in re.finditer(r"(?ms)^\s*(\d+)\.\s+(.+?)(?=\n\s*\d+\.\s+|\nDisclaimer|\Z)", body):
        qno, qtext = m.group(1), clean(m.group(2))
        if qno == "1":
            sub = []
            for sm in re.finditer(r"\(([a-cс])\)\s+(.+?)(?=\([a-cс]\)|\Z)", qtext):
                st = clean(sm.group(2))
                mk = re.findall(r"\[(\d+)\]", st)
                lab = "c" if sm.group(1) == "с" else sm.group(1)
                sub.append({"label": lab, "text": re.sub(r"\s*\[\d+\]\s*$", "", st),
                            "marks": int(mk[-1]) if mk else 3, "command_term": command_of(st)})
            q_stem = " ".join(f"({p['label']}) {p['text']}" for p in sub) if sub else qtext[:300]
            full_stem = f"{study_text} {q_stem}".strip() if study_text else q_stem
            codes, conf = tag_psy_old(qtext, "RESEARCH")
            emit(base(f"PRED-RDA-PSY-HL-{coll}-P3-Q{qno}", "Psychology", "HL",
                      "psy-2019", f"predicted-{coll}", "3", qno, full_stem, sub, 9,
                      codes, conf, "hard", mscanon, canon, pubkey, "aligned",
                      f"psy-2019 P3 stimulus question [24 total]; {PSY27_NOTE}",
                      facets={"psy2027_format_check": PSY27_NOTE},
                      flags=["resource_booklet_integrated_in_paper"],
                      ms_hint=sub[0]["text"] if sub else q_stem),
                 dedup_text=q_stem)
        else:
            mk = re.findall(r"\[(\d+)\]", qtext)
            marks = int(mk[-1]) if mk else None
            qtext = re.sub(r"\s*\[\d+\]\s*$", "", qtext)
            qtext = re.sub(r"Disclaimer:.*$", "", qtext).strip()
            full_stem = f"{study_text} Question {qno}: {qtext}".strip() if study_text else qtext
            codes, conf = tag_psy_old(qtext, "RESEARCH")
            emit(base(f"PRED-RDA-PSY-HL-{coll}-P3-Q{qno}", "Psychology", "HL",
                      "psy-2019", f"predicted-{coll}", "3", qno,
                      full_stem, [], marks,
                      codes, conf, "hard", mscanon, canon, pubkey, "aligned",
                      f"psy-2019 P3 stimulus question [24 total]; {PSY27_NOTE}",
                      facets={"psy2027_format_check": PSY27_NOTE},
                      flags=["resource_booklet_integrated_in_paper"],
                      ms_hint=qtext),
                 dedup_text=(qtext if coll == "M26" else None))


def build_psy_p1_q5(canon, mscanon, course):
    txt = read(canon)
    m = re.search(r"(?m)^\s*5\.\s+(.+?)\s*\[22\]", txt, re.S)
    if not m:
        return
    qtext = clean(m.group(1))
    codes, conf = tag_psy_old(qtext, "CORE-COG")
    lev = course
    emit(base(f"PRED-RDA-PSY-{lev}-M26-P1-Q5", "Psychology", lev,
              "psy-2019", "predicted-M26", "1", "5", qtext, [], 22,
              codes, conf, "enrichment", mscanon, canon, "PSY-M26", "aligned",
              f"psy-2019 P1 Section B essay Q5 ({lev} variant; SL/HL SecB Q5 wording differs in this predicted set); {PSY27_NOTE}",
              facets={"section": "B", "psy2027_format_check": PSY27_NOTE},
              flags=["sl_hl_q5_variant"]))


def build_psy():
    build_psy_p1("RDA-PSY-HL-M26-P1.pdf", "RDA-PSY-HL-M26-P1MS.pdf", "M26", "PSY-M26", skip_q5=True)
    build_psy_p1_q5("RDA-PSY-SL-M26-P1.pdf", "RDA-PSY-SL-M26-P1MS.pdf", "SL")
    build_psy_p1_q5("RDA-PSY-HL-M26-P1.pdf", "RDA-PSY-HL-M26-P1MS.pdf", "HL")
    build_psy_p1("RDA-PSY-HLSL-UNK-P1.pdf", "RDA-PSY-HLSL-UNK-P1MS.pdf", "UNK", "PSY-UNK")
    build_psy_p2("RDA-PSY-HL-M26-P2.pdf", "RDA-PSY-HL-M26-P2MS.pdf", "M26", "PSY-M26")
    build_psy_p2("RDA-PSY-HL-UNK-P2.pdf", "RDA-PSY-HL-UNK-P2MS.pdf", "UNK", "PSY-UNK", sl_cover_flag=True)
    build_psy_p3("RDA-PSY-HL-M26-P3.pdf", "RDA-PSY-HL-M26-P3MS.pdf", "M26", "PSY-M26")
    build_psy_p3("RDA-PSY-HL-UNK-P3.pdf", "RDA-PSY-HL-UNK-P3MS.pdf", "UNK", "PSY-UNK")


# ---------------------------------------------------------------- English
ENG_P1_FACETS = {
    "RDA-ENGLL-HL-M26-P1.pdf": [
        {"text_type": "speech", "title": "AI opportunity for everyone — UN keynote transcript (Google CEO)"},
        {"text_type": "infographic", "title": "Visual Capitalist ranked-values infographic"}],
    "RDA-ENLIT-HL-M26-P1.pdf": [
        {"form": "poetry", "title": "The Cartography of Returning — poem by Lena Soderqvist"},
        {"form": "fiction", "title": "The Linden Season — novel extract by Caris Montague"}],
    "RDA-ENGLL-HLSL-UNK-P1.pdf": [
        {"text_type": "opinion article (blog)", "title": "LSE Impact Blog opinion article"},
        {"text_type": "comic", "title": "Solar System Science Comic (NC Museum of Natural Sciences)"}],
    "RDA-ENLIT-HLSL-UNK-P1.pdf": [
        {"form": "drama", "title": "The Glass Menagerie — play extract by Tennessee Williams"},
        {"form": "non-fiction", "title": "The Year of Magical Thinking — memoir extract by Joan Didion"}],
    "RV-ENGLL-HLSL-M25-P1.pdf": [
        {"text_type": "digital brochure (infographic)", "title": "Small Device, Big Problem — vaping pros/cons brochure"},
        {"text_type": "review article", "title": "Motorcycle review article (Triumph Speedmaster)"}],
}
ENG_CODE = {
    ("RDA-ENGLL-HL-M26-P1.pdf", 1): "en.ll.hs.p1.speech.01",
    ("RDA-ENGLL-HL-M26-P1.pdf", 2): "en.ll.hs.p1.infographic.01",
    ("RDA-ENLIT-HL-M26-P1.pdf", 1): "en.alit.hs.p1.poetry.01",
    ("RDA-ENLIT-HL-M26-P1.pdf", 2): "en.alit.hs.p1.fiction.01",
    ("RDA-ENGLL-HLSL-UNK-P1.pdf", 1): "en.ll.hs.p1.blog.01",
    ("RDA-ENGLL-HLSL-UNK-P1.pdf", 2): "en.ll.hs.p1.comic.01",
    ("RDA-ENLIT-HLSL-UNK-P1.pdf", 1): "en.alit.hs.p1.drama.01",
    ("RDA-ENLIT-HLSL-UNK-P1.pdf", 2): "en.alit.hs.p1.nonfiction.01",
    ("RV-ENGLL-HLSL-M25-P1.pdf", 1): "en.ll.hl.p1.brochure.01",
    ("RV-ENGLL-HLSL-M25-P1.pdf", 2): "en.ll.hl.p1.review.01",
}


def build_eng_p1(canon, mscanon, coll, pubkey, era, course, verdict_default, reason_default, src_pub=None, verbatim=None):
    txt = read(canon)
    starts = [m.start() for m in re.finditer(r"Write a guided analysis of the following text\.", txt)]
    if not starts:
        starts = [m.start() for m in re.finditer(r"Write a guided analysis of one of the following texts\.", txt)]
    subj = "English A: Language & Literature" if "ENGLL" in canon else "English A: Literature"
    for i, s in enumerate(starts[:2]):
        e = starts[i + 1] if i + 1 < len(starts) else len(txt)
        seg = txt[s:e]
        # RV web print repeats paper+MS and has trailing nav footer; trim both
        seg = seg.split("May '25 Prediction Exams")[0]
        seg = re.split(r"(?m)^\s*Text\s+2\s*$", seg)[0]
        seg = re.split(r"(?m)^\s*All content on this website has been developed independently", seg)[0]
        seg = re.sub(r"(?is)\s+Subjects\s+Help\s+General.*$", "", seg)
        raw_lines = [clean(x) for x in seg.splitlines() if clean(x)]
        # Drop leading instruction line
        if raw_lines and re.match(r"^Write a guided analysis of", raw_lines[0], re.I):
            raw_lines = raw_lines[1:]
        intro = " ".join(raw_lines[:3])[:400] if raw_lines else ""
        guiding = ""
        body_lines = []
        j = 0
        while j < len(raw_lines):
            ln = raw_lines[j]
            if not guiding and re.match(r"^[—–-]\s+(?:How|Explore|Why|What|To what|In what|Consider|Discuss|Analyse|Analyze)\b", ln, re.I):
                guiding = ln
                if not guiding.endswith("?") and j + 1 < len(raw_lines):
                    guiding += " " + raw_lines[j + 1]
                    j += 1
            else:
                body_lines.append(ln)
            j += 1
        full_body = clean(" ".join(body_lines))
        facet = dict(ENG_P1_FACETS.get(canon, [{}] * 2)[i])
        facet.update({"skill": "guided analysis", "guiding_question_present": bool(guiding),
                      "guiding_question": guiding or None,
                      "levels_shared": ["SL", "HL"] if course == "HLSL" else [course],
                      "sl_marks": 20, "hl_marks": 40})
        verdict, reason = verdict_default, reason_default
        flags = ["sl_hl_identical_texts"] if course == "HLSL" else []
        if not guiding:
            flags.append("guiding_question_not_in_paper_text_layer")
            if verdict == "aligned":
                verdict, reason = "partial", (reason_default +
                    "; guiding question not printed in paper text layer (see marking notes/MS) — task still usable from stimulus text")
        stem = (f"Text {i+1}: {full_body} " + (f"Guiding question: {guiding}" if guiding else
                "Guided analysis (guiding question absent from paper extract; analyse a technical/formal aspect)."))
        stem = clean(stem)
        code = ENG_CODE.get((canon, i + 1), f"en.p1.text{i+1}")
        ms_hint = intro.lstrip("12. ")[:40] if "UNK" in canon else f"Text {i+1}"
        emit(base(f"PRED-{canon[:-4]}-T{i+1}", subj, course, era, f"predicted-{coll}", "1",
                  f"text{i+1}", stem, [], (40 if course == "HL" else 20), [code], "high" if guiding else "med",
                  "hard", mscanon, canon, pubkey, verdict, reason,
                  facets=facet, flags=flags, src_pub=src_pub, verbatim=verbatim,
                  ms_hint=ms_hint))


def build_eng_p2(canon, mscanon, coll, pubkey, era, marks, verdict, reason, src_pub=None, verbatim=None, rv=False):
    subj = "English A: Language & Literature" if "ENGLL" in canon else "English A: Literature"
    txt = read(canon)
    qs = []
    if rv:
        for m in re.finditer(r"(?ms)Q(\d)\s*\n.*?Hard\s*\n(.+?)\n\s*Mark Scheme & Solution", txt):
            qs.append((m.group(1), clean(m.group(2))[:500]))
    else:
        body = txt
        for m in re.finditer(r"(?m)^\s*(\d+)\.\s+(.+?)(?=\n\s*\d+\.\s+|\n\s*revisiondojo\.com|\Z)", body, re.S):
            qt = clean(m.group(2))
            if len(qt) > 25 and "following text" not in qt.lower():
                qs.append((m.group(1), re.sub(r"revisiondojo\.com.*$", "", qt).strip()[:600]))
    for qno, qt in qs[:4]:
        code = (f"en.ll.hl.p2.q{qno}" if "ENGLL" in canon and "RV" in canon else
                f"en.alit.hs.p2.q{qno}" if "ENLIT" in canon else f"en.ll.hs.p2.q{qno}")
        emit(base(f"PRED-{canon[:-4]}-Q{qno}", subj, "HLSL", era, f"predicted-{coll}", "2",
                  qno, qt, [], marks, [code], "high", "enrichment", mscanon, canon,
                  pubkey, verdict, reason,
                  facets={"task": "comparative essay on two studied works", "expected_paper_total": marks},
                  flags=(["web_print_no_marks_total_stated"] if rv else []),
                  src_pub=src_pub, verbatim=verbatim))


def build_eng():
    build_eng_p1("RDA-ENGLL-HL-M26-P1.pdf", "RDA-ENGLL-HL-M26-P1MS.pdf", "M26", "ENGLL-M26",
                 "eng-2026", "HLSL", "aligned",
                 "eng-2026 P1: SL 20 (1 of 2) / HL 40 (both), guided analysis format unchanged from eng-2021; SL/HL bodies identical, HL file parsed")
    build_eng_p1("RDA-ENLIT-HL-M26-P1.pdf", "RDA-ENLIT-HLSL-M26-P1MS.pdf", "M26", "ENLIT-M26",
                 "eng-2026", "HLSL", "aligned",
                 "eng-2026 P1 guided analysis, guiding questions printed")
    build_eng_p1("RDA-ENGLL-HLSL-UNK-P1.pdf", "RDA-ENGLL-HLSL-UNK-P1MS.pdf", "UNK", "EN-UNK",
                 "eng-2021", "HLSL", "aligned",
                 "P1 format/marks unchanged eng-2021 -> eng-2026; usable for current cohort")
    build_eng_p1("RDA-ENLIT-HLSL-UNK-P1.pdf", "RDA-ENLIT-HLSL-UNK-P1MS.pdf", "UNK", "EN-UNK",
                 "eng-2021", "HLSL", "aligned",
                 "P1 format/marks unchanged eng-2021 -> eng-2026; usable for current cohort")
    rv_pub = "Revision Village clone (RV - Other Materials, EduBridge web print)"
    build_eng_p1("RV-ENGLL-HLSL-M25-P1.pdf", "", "M25", "RV-M25", "eng-2021", "HL", "partial",
                 "RV M25 web-print prediction (HL only, answer both); P1 texts/guiding usable, no SL choice or marks total in print",
                 src_pub=rv_pub)
    build_eng_p2("RDA-ENLIT-HLSL-M26-P2.pdf", "RDA-ENLIT-HLSL-M26-P2MS.pdf", "M26", "ENLIT-M26",
                 "eng-2026", 25, "aligned",
                 "eng-2026 P2 confirmed: cover maximum [25 marks] (was 30 under eng-2021)")
    build_eng_p2("RDA-ENGLL-HLSL-UNK-P2.pdf", "RDA-ENGLL-HLSL-UNK-P2MS.pdf", "UNK", "EN-UNK",
                 "eng-2021", 30, "partial",
                 "eng-2021 P2 prompts (30-mark paper superseded by eng-2026 25 marks); essay prompts reusable for current cohort")
    build_eng_p2("RV-ENGLL-HLSL-M25-P2.pdf", "", "M25", "RV-M25", "eng-2021", 30, "partial",
                 "RV M25 (eng-2021 era) P2 prompts incl. inline mark-scheme ideas; 30-mark era superseded by eng-2026 25",
                 src_pub=rv_pub, rv=True)


def write_summary():
    from collections import Counter
    emit_by = Counter(r["subject"] for r in records)
    era_by = Counter(r["era"] for r in records)
    topic_by = {}
    for r in records:
        for c in r["topic_codes"] or ["(none)"]:
            topic_by.setdefault((r["subject"], r["era"]), Counter())[c] += 1
    excl = [r for r in examined if r["verdict"] == "not-aligned"]
    lines = []
    lines.append("# Predicted BM / Psychology / English — SUMMARY")
    lines.append("")
    lines.append("Separate **predicted/revision-practice** lane. Provenance per record: "
                 "`provenance.type == \"predicted\"` + verbatim cover/publisher header. "
                 "NEVER labelled as IB past papers; never merged into eco-bm-psych/languages lanes. "
                 "Discovery: local index only (`~/ib-resource-scraping/store/index.sqlite`); "
                 "downloads via `pipeline/predicted-humlang/fetch_papers.py` (UC-harvest tfm).")
    lines.append("")
    lines.append(f"Documents: 42 files downloaded (22 papers + 20 markscheme/model files; full manifest in `papers.json`). "
                 f"Questions examined: {len(examined)}; emitted (aligned+partial): {len(records)}; excluded: {len(excl)}.")
    lines.append("")
    lines.append("## Index inventory (predicted/mock, local index only)")
    lines.append("")
    lines.append("| Subject lane | Sets found | Files | Notes |")
    lines.append("|---|---|---|---|")
    lines.append("| Business Management | RDA m26: P2 SL, P2 HL, P3 HL (+MS) = 3 papers | 6 | **No P1 and no pre-released statement in index** — P1 practice impossible from this lane |")
    lines.append("| Psychology | RDA m26 (P1 SL/HL, P2 SL/HL, P3 HL) + older unprefixed set (P1 HLSL, P2 SL/HL, P3 HL), each +MS | 18 | No psy-2027-format set (see below) |")
    lines.append("| English A Lang&Lit | RDA m26 P1 SL/HL (+MS) = 2 papers; older unprefixed P1+P2 (+model) ; RV Prediction Exam M25 P1+P2 (web print) | 4 + 4 + 2 | **No m26 Lang&Lit P2 in index** |")
    lines.append("| English A Literature | RDA m26 eng-lit P1 SL, P1 HL, P2 (+MS); older unprefixed P1 (+model answers) | 6 + 2 | m26 P2 cover = [25 marks] => eng-2026 format |")
    lines.append("| French B / ab initio predicted/mock | 0 | 0 | Keyword search (french/predict/mock/practice) returns only Oxford 2012 textbook + StudyIB teaching pages. Recorded zero honestly |")
    lines.append("| Spanish B / ab initio predicted/mock | 0 | 0 | Only Oxford 2012 textbook (+ Maths practice in Spanish). Recorded zero |")
    lines.append("| German B / ab initio predicted/mock | 0 | 0 | No hits at all. Recorded zero |")
    lines.append("| Hindi B / Hindi A Lit predicted/mock | 0 | 0 | Only `Hindi A Samples.pdf` teaching samples; no predicted papers. Recorded zero |")
    lines.append("| brilliantlearning mocks (BM/Psych/Eng/Lang) | 0 | 0 | BL mocks/predicted in index are Maths AA/AI only |")
    lines.append("")
    lines.append("## Format-alignment table (per paper doc)")
    lines.append("")
    lines.append("| src | subject | level | coll | paper | cover marks | status | segmented (emitted/examined) | reasons |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    rows = [
        ("RDA", "Business Mgmt", "SL", "M26", "P2", "[40] 1h30 SecA all + SecB 1-of-2, separate stimuli", "aligned", "4/4", ""),
        ("RDA", "Business Mgmt", "HL", "M26", "P2", "[50] 1h45 SecA 3 stimuli + SecB 1-of-2", "aligned", "5/5", "HL-extension subtopics present legitimately (3.6/4.3/5.3/5.7/2.5)"),
        ("RDA", "Business Mgmt", "HL", "M26", "P3", "[25] 1h15 social-enterprise stimulus, Q 2+6+17", "aligned", "3/3", "Resource 4 (email) blank in text layer — visual asset needed for full fidelity"),
        ("RDA", "Psychology", "SL+HL", "M26", "P1", "[49] 2h SecA 3x[9] + SecB 1-of-3 [22]", "aligned", "7/7", "Old-syllabus shape; SecB Q5 wording differs SL vs HL variant (emitted per level), rest identical SL=HL"),
        ("RDA", "Psychology", "SL+HL", "M26", "P2", "[22]/[44] 4 options x3 Qs", "aligned", "12/12", "SL 1-of / HL 2-different-options choice rules in facets"),
        ("RDA", "Psychology", "HL", "M26", "P3", "[24] stimulus, Q1(a-c)+Q2+Q3", "aligned", "2/3", "Old P3 research-methodology stimulus; Q2 ethics prompt excluded as stem-hash duplicate of real PSY-HL-2026-05-TZ0-P3-Q02"),
        ("RDA", "Psychology", "HLSL", "UNK", "P1", "[49] 2h", "aligned", "6/6", "Older unprefixed set, same old format"),
        ("RDA", "Psychology", "SL+HL", "UNK", "P2", "[22]/[44]", "aligned", "11/12", "1 excluded: HR Q2 stem is verbatim identical to real past-paper PSY-SL-2026-05-TZ2-P2-Q10 (dedup vs existing maps) — treat whole UNK set with provenance caution. SL variant cover wrongly states 2 hours (HL correct)"),
        ("RDA", "Psychology", "HL", "UNK", "P3", "[24] stimulus", "aligned", "3/3", ""),
        ("RDA", "English Lang&Lit", "SL+HL", "M26", "P1", "SL[20] 1-of-2 / HL[40] both", "partial", "2/2", "eng-2026 texts (UN AI keynote speech; Visual Capitalist infographic) but guiding questions not printed in paper text layer — MS lists focus elements; text 2 is image infographic"),
        ("RDA", "English Literature", "SL+HL", "M26", "P1", "SL[20] / HL[40]", "aligned", "2/2", "Poem + novel extract, guiding questions printed; SL/HL bodies identical"),
        ("RDA", "English Literature", "HLSL", "M26", "P2", "[25] 1h45, 4 questions", "aligned", "4/4", "Cover [25 marks] confirms eng-2026 (P2 was 30 under eng-2021)"),
        ("RDA", "English Lang&Lit", "HLSL", "UNK", "P1", "SL[20] / HL[40] combined paper", "aligned", "2/2", "Blog opinion article + comic; P1 unchanged eng-2021->eng-2026 (era tagged eng-2021)"),
        ("RDA", "English Literature", "HLSL", "UNK", "P1", "SL[20] / HL[40] combined paper", "aligned", "2/2", "Glass Menagerie (drama) + Year of Magical Thinking (memoir)"),
        ("RDA", "English A (Lit/Lang&Lit)", "HLSL", "UNK", "P2", "[30] 1h45, 4 questions", "partial", "4/4", "eng-2021 30-mark P2 superseded by eng-2026 25; prompts reusable"),
        ("RV", "English Lang&Lit", "HL", "M25", "P1", "web print, answer both, no marks total", "partial", "2/2", "RV-clone web screenshot (EduBridge banner); HL only, vaping brochure + bike review; inline MS in same print"),
        ("RV", "English Lang&Lit", "HL", "M25", "P2", "web print, 4 Qs, inline mark schemes", "partial", "4/4", "eng-2021 era (May 2025); prompts + possible-ideas MS usable, marks superseded"),
    ]
    for r in rows:
        lines.append("| " + " | ".join(r) + " |")
    lines.append("")
    lines.append("**Psychology 2027 check (negative, verified):** specimen (`2027-specimen_psych...`, P1 [35] Sections A/B/C, P2 [35] Section A own class practicals + B unseen study, P3 HL resource booklet) "
                 "matches NO predicted set found. All RDA Psych sets are psy-2019 shape ([49]/[22-44]/[24]). No gold psy-2027 predicted material exists in the local index.")
    lines.append("")
    lines.append("## Emitted counts")
    lines.append("")
    lines.append(f"- By subject: " + ", ".join(f"{k}={v}" for k, v in sorted(emit_by.items())))
    lines.append(f"- By era: " + ", ".join(f"{k}={v}" for k, v in sorted(era_by.items())))
    lines.append(f"- Excluded not-aligned/dup: {len(excl)}" + (": " + "; ".join(r["id"] for r in excl) if excl else ""))
    lines.append("")
    lines.append("### Topic codes (emitted, per subject x era)")
    lines.append("")
    for (subj, era), cnt in sorted(topic_by.items()):
        top = ", ".join(f"{c}:{n}" for c, n in cnt.most_common())
        lines.append(f"- **{subj}** ({era}): {top}")
    lines.append("")
    lines.append("## Failures / blockers / honest gaps")
    lines.append("")
    lines.append("- BM P1 (case-study statement + paper) absent from index predicted collections — BM lane covers P2/P3 practice only; P1 must come from past papers/specimen.")
    lines.append("- English Lang&Lit m26 P2 absent (only P1 SL/HL in index); Lit m26 P2 present. Current-cohort Lang&Lit P2 practice = UNK/RV eng-2021 prompts (partial).")
    lines.append("- French/Spanish/German/Hindi predicted papers: zero in local index (see inventory). No supplement lane exists for B/ab initio predicted practice.")
    lines.append("- Stem-hash dedup vs existing maps excluded " + str(len(excl)) + " predicted prompt(s) verbatim-identical to real past-paper prompts (" + "; ".join(r["id"] + " = " + (r["verdict_reason"].split("duplicate of existing ")[-1] if "duplicate of existing " in r["verdict_reason"] else "not-aligned") for r in excl) + ") — predicted sets reuse generic past-paper boilerplate; provenance caution applies, emitted prompts are the non-colliding remainder.")
    lines.append("- Text-layer losses (assets needed for full fidelity): BM P3 Resource 4 email (blank extract), ENGLL m26 P1 text 2 infographic (image), RV prints include website chrome.")
    lines.append("- BM P2 some part marks not printed in extract (flagged per record); totals are sums of printed part marks.")
    lines.append("## Spot-check log")
    lines.append("")
    lines.append("See `validation_report.json` (validator re-reads `questions.jsonl` stems against corpus `text/*.txt` extracts; >=3 spot-checks incl. 1 BM, 1 Psych, 1 English).")
    lines.append("")
    lines.append("## Bottom line per subject / cohort")
    lines.append("")
    lines.append("- **Business Management (bm-2024, current cohort incl. May/Nov 2026): USABLE** for P2 (SL+HL) and P3 (HL) practice — formats/marks exactly bm-2024, HL-extension correctly confined to HL papers. No P1 coverage.")
    lines.append("- **Psychology psy-2019 (last assessment Nov 2026): USABLE now** — m26 set is correctly old-syllabus with exact [49]/[22-44]/[24] shapes for the final 2026 cohort. **Psychology psy-2027 (first May 2027): NOT usable as format practice** — no 2027-format predicted set exists; content overlaps only topically (mapped in facets as psy2027_format_check). Keep strictly out of any 2027 tree.")
    lines.append("- **English A eng-2026 (first assessed May 2026, current cohort): USABLE with gaps** — Lit m26 P1+P2 aligned (P2 [25] confirmed); Lang&Lit m26 P1 aligned texts but partial (no printed guiding questions, no m26 P2). UNK/RV sets are eng-2021: P1 prompts fully reusable (format unchanged), P2 prompts partial (30-mark era).")
    lines.append("- **French/Spanish/German/Hindi B/ab (lang2020): NOTHING** — zero predicted/mock papers in local index; past-paper lane only.")
    lines.append("")
    with open(os.path.join(OUT, "SUMMARY.md"), "w") as f:
        f.write("\n".join(lines) + "\n")


def main():
    build_bm(); build_psy(); build_eng()
    os.makedirs(OUT, exist_ok=True)
    # strip internal keys, write jsonl
    clean_recs = []
    for r in records:
        r2 = {k: v for k, v in r.items() if not k.startswith("_")}
        clean_recs.append(r2)
    with open(os.path.join(OUT, "questions.jsonl"), "w") as f:
        for r in clean_recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # papers.json from fetch log
    log = json.load(open(os.path.join(CORPUS, "fetch_log.json")))
    files = []
    urlmap = {e["canon"]: e for e in log["files"]}
    canons = set(urlmap)
    for r in clean_recs:  # fill source URLs from index fetch log
        pc = os.path.basename(r["source"]["paper_file"])
        mc = os.path.basename(r["source"]["ms_file"]) if r["source"]["ms_file"] else ""
        if pc in urlmap:
            r["source"]["paper_url"] = urlmap[pc]["url"]
        if mc in urlmap:
            r["source"]["ms_url"] = urlmap[mc]["url"]
    with open(os.path.join(OUT, "questions.jsonl"), "w") as f:
        for r in clean_recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for e in log["files"]:
        cand = e["canon"].replace("MS.pdf", ".pdf") if e["role"] == "markscheme" else (e["canon"][:-4] + "MS.pdf")
        if e["canon"] == "RDA-ENLIT-HLSL-M26-P1MS.pdf":
            cand = "RDA-ENLIT-SL-M26-P1.pdf"
        files.append({
            "file": e.get("file", ""), "filename": e["canon"], "orig_name": e["orig_name"],
            "parent": e["parent"], "url": e["url"], "bytes": e.get("bytes"),
            "sha256": e.get("sha256", ""), "role": e["role"],
            "provenance": {"type": "predicted", "publisher": "RevisionDojo (Revision Dojo Archive)" if e["canon"].startswith("RDA") else "Revision Village clone (RV - Other Materials)"},
            "paired_with": cand if cand in canons else "",
        })
    with open(os.path.join(OUT, "papers.json"), "w") as f:
        json.dump({"files": files, "n": len(files)}, f, indent=1, ensure_ascii=False)
    with open(os.path.join(OUT, "examined.json"), "w") as f:
        ex = [{k: v for k, v in r.items() if not k.startswith("_")} for r in examined]
        json.dump(ex, f, indent=1, ensure_ascii=False)
    write_summary()
    print(f"examined={len(examined)} emitted={len(records)}")
    from collections import Counter
    print("verdicts examined:", Counter(r["verdict"] for r in examined))
    print("by subject emitted:", Counter(r["subject"] for r in records))
    print("by era emitted:", Counter(r["era"] for r in records))
    for r in examined:
        if r["verdict"] == "not-aligned":
            print("EXCLUDED", r["id"], r["verdict_reason"][:120])


if __name__ == "__main__":
    main()
