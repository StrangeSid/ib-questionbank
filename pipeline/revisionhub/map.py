#!/usr/bin/env python3
"""Map raw RevisionHub pulls (data/corpus/revisionhub/raw/*.jsonl) into
pipeline/SCHEMA.md records -> data/mapping/revisionhub/{questions.jsonl,papers.json}
plus stats -> data/mapping/revisionhub/map_stats.json (SUMMARY.md written from it).

Rules (see SUMMARY.md for rationale):
- Era from RH exam year / syllabus facet group (never faked).
- Topic codes translated from RH classifications per subject (documented in code).
- Difficulty remap easy->core, medium->hard, hard->enrichment (SCHEMA.md).
- Dedup vs data/mapping/{economics,eco-bm-psych,maths,sciences}/questions.jsonl:
  provenance key (subject,session,paper,q_no) + stem-overlap check; else stem hash.
- NEVER writes outside data/mapping/revisionhub/ and data/corpus/revisionhub/raw/.
"""
import json, re, collections, hashlib, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import structured_text as st

RAW = os.path.join(ROOT, "data/corpus/revisionhub/raw")
OUT = os.path.join(ROOT, "data/mapping/revisionhub")

GROUPS = [
    # key, output subject, id prefix, pull files, sort order
    ("econ",    "Economics",          "ECON",     ["econ_SL", "econ_HL"]),
    ("bm",      "Business Management","BM",       ["bm_SL", "bm_HL", "bm_SL_p2", "bm_SL_paper2"]),
    ("mathsaa", "Mathematics AA",     "MATHS-AA", ["mathsaa_SL", "mathsaa_HL"]),
    ("mathsai", "Mathematics AI",     "MATHS-AI", ["mathsai_SL", "mathsai_HL"]),
    ("bio",     "Biology",            "BIO",      ["bio_SL", "bio_HL"]),
    ("chem",    "Chemistry",          "CHEM",     ["chem_SL", "chem_HL"]),
    ("phys",    "Physics",            "PHYS",     ["phys_SL", "phys_HL"]),
]
CURRENT_ERA = {"Economics": "eco-2022", "Business Management": "bm-2024",
               "Mathematics AA": "maths-2021", "Mathematics AI": "maths-2021",
               "Biology": "sci-2025", "Chemistry": "sci-2025", "Physics": "sci-2025"}
TYPE_MAP = {"mcq": "mcq", "short_answer": "short", "structured": "structured",
            "extended_response": "extended", "data_response": "data_response",
            "policy": "extended", "calculation": "structured"}
DIFF_MAP = {"easy": "core", "medium": "hard", "hard": "enrichment"}
COMMAND_WORDS = ["Define", "State", "Outline", "Describe", "Explain", "Calculate", "Determine",
                 "Show that", "Show", "Find", "Evaluate", "Discuss", "Compare", "Contrast",
                 "Distinguish", "Suggest", "Comment", "Justify", "Analyse", "Analyze", "Sketch",
                 "Draw", "List", "Identify", "Deduce", "Predict", "Give", "Label", "Annotate",
                 "Quantify", "Measure", "Prove", "To what extent", "With reference to",
                 "Using examples", "Using real-world examples", "Suggest one", "State two"]

def load_raw():
    groups = {}
    for key, subject, prefix, files in GROUPS:
        uq, meta = {}, {}
        for f in files:
            mp = os.path.join(RAW, f + ".jsonl.meta.json")
            if os.path.exists(mp):
                meta = json.load(open(mp))
            for line in open(os.path.join(RAW, f + ".jsonl")):
                q = json.loads(line)
                if q["id"] in uq:
                    uq[q["id"]]["_pull_files"].append(f)
                else:
                    q["_pull_files"] = [f]
                    uq[q["id"]] = q
        groups[key] = {"subject": subject, "prefix": prefix, "questions": list(uq.values()), "meta": meta}
    return groups

# ---------- topic code translation ----------
def tool_code(name):
    return "TOOL." + re.sub(r"[^A-Z0-9]+", "_", name.strip().upper()).strip("_")

def translate_topics(subject, classifications, era):
    """returns (codes, confidence, unmapped_raw_codes)"""
    codes, unmapped = [], []
    for c in classifications or []:
        raw = c.get("code") or ""
        if subject == "Economics":
            body = re.sub(r"^(SL|HL|AHL)\s+", "", raw)
            parts = body.split(".")
            if len(parts) >= 2 and all(p.isdigit() for p in parts):
                codes.append(".".join(parts[:2]))
            else:
                unmapped.append(raw)
        elif subject == "Business Management":
            body = re.sub(r"^(SL|HL|AHL)\s+", "", raw)
            if re.fullmatch(r"\d+\.\d+", body):
                codes.append(body)
            elif re.fullmatch(r"\d+", body):
                unmapped.append(raw)  # unit-only code: not a topic code in our map
            else:
                codes.append(tool_code(body))
        elif subject in ("Mathematics AA", "Mathematics AI"):
            codes.append(raw)  # RH 'SL 5.6'/'AHL 1.10' already our style
        elif subject == "Biology":
            parts = raw.split(".")
            codes.append(".".join(parts[:2]) if len(parts) >= 2 else raw)
            if len(parts) < 2:
                unmapped.append(raw)
        elif subject == "Chemistry":
            m = re.match(r"^(Structure|Reactivity)\s*(.*)$", raw)
            if not m:
                unmapped.append(raw); continue
            letter = "S" if m.group(1) == "Structure" else "R"
            rest = m.group(2).strip()
            if not rest:
                unmapped.append(raw); continue
            parts = rest.split(".")
            if len(parts) >= 2:
                codes.append(f"{letter}{parts[0]}.{parts[1]}")
            else:
                codes.append(f"{letter}{parts[0]}"); unmapped.append(raw)
        elif subject == "Physics":
            body = re.sub(r"^(SL|HL|AHL)\s+", "", raw)
            if re.fullmatch(r"[A-E]\.\d+", body):
                codes.append(body)
            else:
                unmapped.append(raw)
    # dedup preserve order
    seen = set(); out = []
    for c in codes:
        if c not in seen:
            seen.add(c); out.append(c)
    current = (era == CURRENT_ERA[subject])
    if not out:
        conf = "low"
    elif not current:
        conf = "med"   # RH back-mapped old-era questions onto current tree
    elif unmapped:
        conf = "med"
    else:
        conf = "high"
    return out, conf, unmapped

def era_for(subject, year):
    if subject == "Economics":
        return "eco-2022", "current_only"
    if subject == "Business Management":
        return ("bm-2024", "current") if year >= 2024 else ("bm-2016", "2016")
    if subject.startswith("Mathematics"):
        return "maths-2021", "current_only"
    if year >= 2025:
        return "sci-2025", "current"
    if year >= 2016:
        return "sci-2016", "2016"
    if subject == "Biology":
        return "sci-2016", "2016"  # unreachable (bio years >=2016 in pull)
    if year >= 2009:
        return "sci-2009", "2009"
    if subject == "Chemistry" and year <= 2002:
        return "sci-1998", "1998"
    return "sci-2003", "2003"

# ---------- text helpers ----------
def norm_stem(s):
    s = (s or "").lower()
    s = re.sub(r"!\[\[shared-context:[^\]]+\]\]", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def stem_tokens(s):
    return set(norm_stem(s).split())

def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)

def containment(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))

IMG_RE = re.compile(r'!\[[^\]]*\]\(([^)\s]+)\)|<img[^>]+src="([^"]+)"')
MD_HTTP_IMG_RE = re.compile(r'!\[[^\]]*\]\(https?://[^)\s]+\)')
ROMAN_MULTI_RE = re.compile(r"^(?:ii|iii|iv|vi|vii|viii)$", re.I)
PART_RE = re.compile(
    r"(?:^|\n)\s*(?:[-*]\s*)?(?:\*\*)?\(([a-z])\)(?:\((i{1,3}|iv|v|vi{1,3})\)|\*\*)?"
    r"|(?:^|\n)\s*(?:[-*]\s*)?(?:\*\*)?\((i{1,3}|iv|v|vi{1,3})\)(?:\*\*)?(?=\s|$)")

def parse_parts(md):
    """Split markdown into (preamble, [(label, chunk), ...])."""
    if not md:
        return "", []
    raw_matches = []
    for m in PART_RE.finditer(md):
        if m.group(1):
            raw_matches.append((m.start(), m.end(), m.group(1), m.group(2)))
        else:
            raw_matches.append((m.start(), m.end(), None, m.group(3)))
    if not raw_matches:
        return md, []
    # Resolve roman-only labels onto preceding letter part, treating (i)/(v)
    # as roman subparts when a letter part is already open (except after h/u).
    parts, last_letter = [], None
    for idx, (s, e, letter, roman) in enumerate(raw_matches):
        end = raw_matches[idx + 1][0] if idx + 1 < len(raw_matches) else len(md)
        chunk = md[e:end].strip()
        if letter is not None:
            if roman:
                last_letter = letter
                label = f"{letter}({roman})"
            elif letter in ("i", "v") and last_letter and not (
                (letter == "i" and last_letter == "h") or (letter == "v" and last_letter == "u")
            ):
                label = f"{last_letter}({letter})"
            else:
                last_letter = letter
                label = letter
        else:
            label = f"{last_letter}({roman})" if last_letter else f"({roman})"
        parts.append([label, chunk])
    preamble = md[:raw_matches[0][0]].strip()
    return preamble, parts

def truncate_concatenated_ms(ans_md, qno_int):
    """Cut off leaked subsequent questions (e.g. '2 **METHOD 1**', '2. (a)') in RH markschemes."""
    if not ans_md or qno_int is None:
        return ans_md
    nxt = qno_int + 1
    m = re.search(
        rf"(?:^|\n)\s{{0,4}}{nxt}\.?\s+(?:\*\*)?(?:\([a-z]\)|METHOD\s+1|EITHER)",
        ans_md,
    )
    if m and m.start() > 20:
        tail = ans_md[m.start():m.start() + 60]
        if not re.search(r"^\s*\d+\.\s*Max\b", tail, re.I):
            return ans_md[:m.start()].rstrip()
    return ans_md

def part_marks(chunk):
    m = re.search(r"\[(\d+)\]\s*$", chunk.strip())
    return int(m.group(1)) if m else None

SHARED_PH_RE = re.compile(r"!\[\[shared-context:[^\]]+\]\]")

def clean_part_text(chunk):
    t = SHARED_PH_RE.sub(" ", chunk).strip()
    t = MD_HTTP_IMG_RE.sub("", t).strip()
    t = re.sub(r"\[(\d+)\]\s*$", "", t).strip()
    t = t.lstrip("-* ").strip()
    t = t.replace("**", "").strip()
    t = st.reflow_text(t)
    return t.strip()

def clean_ms_text(chunk):
    t = SHARED_PH_RE.sub(" ", chunk).strip()
    t = MD_HTTP_IMG_RE.sub("", t).strip()
    return st.clean_structured(t)

def command_term_for(text, terms):
    low = text.lower().lstrip()
    for t in terms:
        if low.startswith(t.lower()):
            return t
    return None

def guess_command_term(text):
    low = text.lstrip().lower()
    for w in sorted(COMMAND_WORDS, key=len, reverse=True):
        if low.startswith(w.lower()):
            return w
    return None

def normalize_mcq_answer(ans_md):
    a = (ans_md or "").strip()
    if a.upper() == "DELETED":
        return "DELETED"
    m = re.fullmatch(r"(?:\*\*)?\$?\\?underline\{\{\\mathrm\{?([A-Ea-e])\}?\}\}\$?(?:\*\*)?", a) or \
        re.fullmatch(r"(?:\*\*)?\$?([A-Ea-e])\$?(?:\*\*)?", a)
    if m:
        return m.group(1).upper()
    return a

# ---------- existing lanes for dedup ----------
def load_existing():
    by_key = collections.defaultdict(list)   # (subject,session,paper_norm,qno_int) -> [(id, tokens)]
    by_hash = {}                              # (subject, norm_stem) -> id
    by_sess = collections.defaultdict(list)   # (subject,session) -> [(id, tokens)]
    for lane in ["economics", "eco-bm-psych", "maths", "sciences"]:
        for line in open(os.path.join(ROOT, f"data/mapping/{lane}/questions.jsonl")):
            d = json.loads(line)
            subj = d.get("subject")
            sess = d.get("session")
            paper = re.sub(r"^P", "", str(d.get("paper") or "")).upper()
            try:
                qno = int(str(d.get("q_no")).strip())
            except Exception:
                continue
            if subj and sess and paper:
                by_key[(subj, sess, paper, qno)].append((d["id"], stem_tokens(d.get("stem_text") or "")))
            if subj and sess:
                by_sess[(subj, sess)].append((d["id"], stem_tokens(d.get("stem_text") or "")))
            h = norm_stem(d.get("stem_text") or "")
            if h:
                by_hash.setdefault((subj, h), d["id"])
    return by_key, by_hash, by_sess

def paper_norm(paper, subject):
    p = re.sub(r"^P", "", str(paper or "")).upper()
    return p

# ---------- per-question mapping ----------
def map_question(q, subject, prefix, meta, dedup):
    by_key, by_hash, by_sess = dedup
    flags = []
    exam = q.get("exam") or None
    year = exam["year"] if exam else None
    era, rh_group = era_for(subject, year)
    if era != CURRENT_ERA[subject]:
        flags.append("cross_era_map")
    # session / tz / paper / q_no
    if exam:
        session = f"{year}-05" if exam.get("session") == "May" else f"{year}-11"
        tz = exam.get("timeZone")
        paper = str(q.get("paper") or exam.get("paperNumber"))
    else:
        session = None; tz = None; paper = str(q.get("paper"))
    qno_raw = str(q.get("questionNumber"))
    # course
    levels = q.get("levels") or []
    if set(levels) == {"SL", "HL"}:
        course = "HLSL"
    else:
        course = q.get("level") or (levels[0] if levels else (exam or {}).get("level"))
    # id
    tz_id = tz if tz else "TZ0"
    try:
        qno_int = int(qno_raw); qno_id = f"Q{qno_int:02d}"
    except Exception:
        qno_int = None; qno_id = f"Q{qno_raw}"
    if exam:
        rid = f"{prefix}-{course}-{session}-{tz_id}-P{paper}-{qno_id}"
    else:
        rid = f"RH-{prefix}-{q['id']}-P{paper}-{qno_id}"
    # topic codes
    codes, conf, unmapped = translate_topics(subject, q.get("classifications"), era)
    if conf == "low":
        flags.append("low_conf_topic")
    if unmapped:
        flags.append("topic_code_unmapped")
    # stem (use questionMarkdownText so LaTeX is preserved; resolve BM shared context)
    shared = q.get("sharedContextMap") or {}
    def resolve_shared_context(md):
        if not md or not shared:
            return md or ""
        def repl(m):
            key = m.group(1)
            ctx = shared.get(key)
            if ctx:
                return f"[{ctx.get('title') or 'Shared context'}]\n\n{ctx.get('markdownContent') or ''}\n"
            return ""
        return re.sub(r"!\[\[shared-context:([^\]]+)\]\]", repl, md)
    if shared:
        flags.append("shared_context")
    qmd_raw = q.get("questionMarkdownText") or q.get("questionText") or ""
    qmd_resolved = resolve_shared_context(qmd_raw)
    # parts
    terms = [c.get("term") for c in (q.get("commandTerms") or []) if c.get("term")]
    ao_vals = sorted({c.get("ao") for c in (q.get("commandTerms") or []) if c.get("ao")})
    parts = []
    assets = []
    seen_urls = set()
    def collect_assets(text, for_part, location="stem"):
        is_ms = (location == "markscheme")
        for m in IMG_RE.finditer(text or ""):
            url = m.group(1) or m.group(2)
            if url and (url, is_ms) not in seen_urls:
                seen_urls.add((url, is_ms))
                ctx = (text[max(0, m.start() - 100):m.start()]).lower()
                kind = "diagram" if any(w in ctx for w in ("diagram", "figure", "graph", "shown", "shows")) else "image"
                assets.append({"file": None, "url": url, "kind": kind, "for_part": for_part, "location": location})
    for ctx in shared.values():
        if isinstance(ctx, dict):
            collect_assets(ctx.get("markdownContent") or "", None, location="stem")
    printed = q.get("printed") or []
    stem_raw = qmd_resolved
    if subject == "Economics" and printed:
        for p in printed:
            if p.get("kind") in ("part", "parent"):
                label_raw = p.get("label") or ""
                toks = re.findall(r"\(([^)]+)\)", label_raw)
                label = toks[0] + "".join(f"({t})" for t in toks[1:]) if toks else label_raw
                text = clean_part_text(p.get("markdown") or "")
                parts.append({"label": label, "text": text, "marks": p.get("marks"),
                              "command_term": guess_command_term(text)})
                collect_assets(p.get("markdown") or "", label, location="part")
            elif p.get("kind") == "content":
                collect_assets(p.get("markdown") or "", None, location="stem")
    else:
        qmd = SHARED_PH_RE.sub(" ", q.get("questionMarkdownText") or "")
        preamble, raw_parts = parse_parts(qmd)
        collect_assets(preamble, None, location="stem")
        if raw_parts:
            pre_resolved, _ = parse_parts(qmd_resolved)
            stem_raw = pre_resolved
        for label, chunk in raw_parts:
            text = clean_part_text(chunk)
            parts.append({"label": label, "text": text, "marks": part_marks(chunk),
                          "command_term": command_term_for(text, terms) or guess_command_term(text)})
            collect_assets(chunk, label, location="part")
        if q.get("questionType") in ("structured", "extended_response", "data_response") and not parts:
            whole = clean_part_text(qmd)
            parts = [{"label": "", "text": whole, "marks": q.get("marks"),
                      "command_term": (terms[0] if terms else guess_command_term(whole))}]
            flags.append("single_part_no_subparts")
    stem = MD_HTTP_IMG_RE.sub("", stem_raw).strip()
    stem = st.reflow_text(stem)
    stem = re.sub(r"\n{3,}", "\n\n", stem).strip()
    ans_md = truncate_concatenated_ms(q.get("answerMarkdownText") or "", qno_int)
    ans_resolved = resolve_shared_context(ans_md)
    collect_assets(ans_resolved, None, location="markscheme")
    # total marks
    ans_single = normalize_mcq_answer(ans_md)
    is_mcq = q.get("questionType") == "mcq" or (
        q.get("questionType") == "calculation" and len(ans_single) == 1 and ans_single.isalpha())
    total = q.get("marks")
    if total is None and is_mcq:
        total = 1
    if total is None and parts and all(p.get("marks") is not None for p in parts):
        total = sum(p["marks"] for p in parts)
    if total is None:
        flags.append("marks_missing")
    # markscheme
    if not (q.get("answerText") or "").strip() and not ans_md.strip():
        ms_parts = {}
        flags.append("missing_markscheme")
    elif is_mcq:
        a = ans_single or normalize_mcq_answer(q.get("answerText") or "")
        ms_parts = {"answer": a}
        if a == "DELETED":
            flags.append("rh_deleted_answer")
    else:
        ans_has_shared = bool(SHARED_PH_RE.search(ans_md))
        ans_clean = SHARED_PH_RE.sub(" ", ans_resolved)
        ans_pre, araw_parts = parse_parts(ans_clean)
        if araw_parts:
            ms_parts = {}
            if ans_has_shared and ans_pre.strip():
                ms_parts["markbands"] = clean_ms_text(ans_pre)
            for label, chunk in araw_parts:
                if label not in ms_parts:
                    ms_parts[label] = clean_ms_text(chunk)
        else:
            ms_parts = {"all": clean_ms_text(ans_clean)}
    if subject == "Chemistry" and year == 2025 and paper == "1B" and is_mcq:
        flags.append("rh_paper_label_suspect")
    if not ao_vals:
        flags.append("ao_missing")
    if assets:
        flags.append("asset_not_downloaded")
    if exam is None:
        flags.append("no_exam_provenance")
    # provenance fields actually present (non-null)
    prov_fields = []
    for f in ["paper", "paperSection", "questionNumber", "sourceId", "releaseId", "syllabusStatus", "status"]:
        if q.get(f) is not None:
            prov_fields.append(f)
    if exam:
        for f in ["year", "session", "timeZone", "paperNumber", "level", "id"]:
            if exam.get(f) is not None:
                prov_fields.append(f"exam.{f}")
    group_slug = (meta.get("group") or "").strip()
    subj_slug = (meta.get("subject") or "").strip()
    level_param = course if course in ("SL", "HL") else ""
    rh_url = f"https://revisionhub.study/ib/{group_slug}/{subj_slug}/questionbank" + (f"?level={level_param}" if level_param else "")
    provenance = {
        "source": "RevisionHub",
        "rh_id": q.get("id"),
        "rh_url": rh_url,
        "rh_pull_files": q.get("_pull_files"),
        "rh_provenance_fields_found": prov_fields,
        "rh_exam": ({k: exam.get(k) for k in ["id", "year", "session", "timeZone", "paperNumber", "level", "metadata"]} if exam else None),
        "rh_sourceId": q.get("sourceId"),
        "rh_releaseId": q.get("releaseId"),
        "rh_syllabus_group": rh_group,
        "rh_questionType": q.get("questionType"),
        "rh_difficulty_raw": q.get("difficulty"),
        "rh_classifications_raw": q.get("classifications"),
        "rh_topic_codes_unmapped": unmapped,
        "rh_commandTerms": q.get("commandTerms"),
        "duplicate_of": None,
    }
    # dedup: (1) provenance key + stem containment; (2) same-session pool stem
    # containment (handles section renumbering / RH paper-label shifts);
    # (3) global exact stem hash. Containment (not Jaccard) because existing
    # lane stems are often just the sub-question while RH stems carry the
    # full shared context.
    dup_id, collision = None, False
    toks = stem_tokens(stem)
    if exam and session and qno_int is not None:
        cands = by_key.get((subject, session, paper_norm(paper, subject), qno_int), [])
        best, best_score = None, 0.0
        for cid, ctoks in cands:
            s = containment(toks, ctoks)
            if s > best_score:
                best, best_score = cid, s
        if best and best_score >= 0.60:
            dup_id = best
        elif cands:
            collision = True
    if dup_id is None and session:
        best, best_score = None, 0.0
        for cid, ctoks in by_sess.get((subject, session), []):
            s = containment(toks, ctoks)
            if s > best_score:
                best, best_score = cid, s
        if best and best_score >= 0.70:
            dup_id = best
    if dup_id is None:
        h = norm_stem(stem)
        hit = by_hash.get((subject, h))
        if hit:
            dup_id = hit
    if dup_id:
        flags.append("duplicate_of_pastpaper")
        provenance["duplicate_of"] = dup_id
    elif collision:
        flags.append("provenance_key_collision")
    rec = {
        "id": rid,
        "subject": subject,
        "course": course,
        "era": era,
        "session": session,
        "tz": tz,
        "paper": paper,
        "q_no": qno_raw,
        "stem_text": stem,
        "parts": parts,
        "total_marks": total,
        "topic_codes": codes,
        "topic_confidence": conf,
        "difficulty_guess": DIFF_MAP.get(q.get("difficulty"), DIFF_MAP.get("medium")),
        "markscheme": {"source_file": None, "parts": ms_parts},
        "assets": assets,
        "source": {"paper_file": None, "paper_url": rh_url, "ms_file": None, "ms_url": None,
                   "provenance": provenance},
        "review_flags": flags,
        "type": "mcq" if is_mcq else TYPE_MAP.get(q.get("questionType"), "structured"),
        "ao": ao_vals,
    }
    if q.get("paperSection"):
        rec["section"] = q["paperSection"]
    return rec

def main():
    groups = load_raw()
    dedup = load_existing()
    all_recs = []
    stats = {"subjects": {}, "total_records": 0, "total_duplicates_of_pastpaper": 0}
    papers = []
    for gi, (key, subject, prefix, files) in enumerate(GROUPS):
        g = groups[key]
        recs = []
        for q in g["questions"]:
            recs.append(map_question(q, subject, prefix, g["meta"], dedup))
        # within-RH level-duplicate rows: same provenance key AND identical
        # normalized stem across different level courses (e.g. IB sciences
        # SL/HL shared MCQs, BM P1 identical SL/HL papers stored per level).
        byprov = collections.defaultdict(list)
        for r in recs:
            if r["session"]:
                byprov[(r["session"], r["tz"], r["paper"], r["q_no"], norm_stem(r["stem_text"]))].append(r)
        for k, rs in byprov.items():
            if len({x["course"] for x in rs}) > 1 and len(rs) > 1:
                for r in rs:
                    if "rh_level_duplicate" not in r["review_flags"]:
                        r["review_flags"].append("rh_level_duplicate")
        # ID disambiguation (e.g. RH Chem 2025 '1B' label collision)
        seen_ids = collections.Counter()
        for r in recs:
            seen_ids[r["id"]] += 1
        if any(v > 1 for v in seen_ids.values()):
            taken = set()
            for r in recs:
                if seen_ids[r["id"]] > 1:
                    base = r["id"]
                    if base in taken:
                        r["id"] = base + "-" + r["type"].upper()
                        r["review_flags"].append("id_collision_disambiguated")
                    taken.add(base)
        def sortkey(r):
            try:
                qn = int(r["q_no"])
            except Exception:
                qn = 999
            return (r["session"] or "9999", r["paper"], qn, r["id"])
        recs.sort(key=sortkey)
        all_recs.extend(recs)
        # papers manifest
        if subject == "Economics":
            byp = collections.defaultdict(list)
            for r in recs:
                byp[(r["paper"], r["course"])].append(r)
            for (paper, course), rs in sorted(byp.items()):
                papers.append({
                    "id": f"RH-ECON-P{paper}-{course}", "subject": subject, "course": course,
                    "era": "eco-2022", "session": None, "tz": None, "paper": paper,
                    "rh_exam_id": None, "rh_releaseId": rs[0]["source"]["provenance"]["rh_releaseId"],
                    "n_questions": len(rs),
                    "url": rs[0]["source"]["paper_url"], "source": "RevisionHub",
                })
        else:
            byex = collections.defaultdict(list)
            for r in recs:
                byex[r["source"]["provenance"]["rh_exam"]["id"]].append(r)
            for eid, rs in sorted(byex.items()):
                e = rs[0]["source"]["provenance"]["rh_exam"]
                papers.append({
                    "id": f"RH-EXAM-{eid}", "subject": subject, "course": e["level"],
                    "era": rs[0]["era"], "session": rs[0]["session"], "tz": rs[0]["tz"],
                    "paper": e["paperNumber"], "rh_exam_id": eid,
                    "metadata": e.get("metadata"), "n_questions": len(rs),
                    "url": rs[0]["source"]["paper_url"], "source": "RevisionHub",
                })
        stats["subjects"][subject] = {
            "records": len(recs),
            "duplicate_of_pastpaper": sum(1 for r in recs if "duplicate_of_pastpaper" in r["review_flags"]),
            "provenance_key_collision": sum(1 for r in recs if "provenance_key_collision" in r["review_flags"]),
            "rh_level_duplicate": sum(1 for r in recs if "rh_level_duplicate" in r["review_flags"]),
            "missing_markscheme": sum(1 for r in recs if "missing_markscheme" in r["review_flags"]),
            "single_part_no_subparts": sum(1 for r in recs if "single_part_no_subparts" in r["review_flags"]),
            "low_conf_topic": sum(1 for r in recs if r["topic_confidence"] == "low"),
            "eras": dict(collections.Counter(r["era"] for r in recs)),
            "records_with_assets": sum(1 for r in recs if r["assets"]),
            "asset_urls": sum(len(r["assets"]) for r in recs),
        }
        print(subject, len(recs))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "questions.jsonl"), "w") as f:
        for r in all_recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(OUT, "papers.json"), "w") as f:
        json.dump(papers, f, ensure_ascii=False, indent=1)
    stats["total_records"] = len(all_recs)
    stats["total_papers"] = len(papers)
    stats["total_duplicates_of_pastpaper"] = sum(s["duplicate_of_pastpaper"] for s in stats["subjects"].values())
    with open(os.path.join(OUT, "map_stats.json"), "w") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)
    print(json.dumps(stats, indent=1))

if __name__ == "__main__":
    main()
