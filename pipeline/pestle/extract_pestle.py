#!/usr/bin/env python3
"""Pestle (Mortar & Pestle community IB QuestionBank) ingestion lane.

Source: git clone --depth 1 https://git.pirateib.sh/pirateIB/pestle.git
        HEAD 291ad9067633ef2d08ccea1f4dd48c254ed84a0d (2026-03-07)
        data/corpus/pestle/repo/assets/jsonqb/*.json (21 QB files + README.txt)

Per JSON record: {Question, Markscheme, Examiners report, question_id, topics, subtopics}.
question_id like "18M.3.HL.TZ0.1" (QB-style provenance claim), "SPM.1B.SL.TZ0.2"
(new-spec specimen), "EXM/EXN/EXE.*" (QB-internal sample sets), ".1.BP.1"
(Geo, no year tag per README.txt), "16N.1.SL.TZ0.S_1" (maths QB-internal
numbering, NOT session-attributable: AA/AI course began May 2021).

Rules (honesty-first):
  era  keyed by session from question_id per syllabus-map boundaries:
       eco >=2022-05 / SPM(2022-unit) -> eco-2022, else eco-2013
       bm  all records <=22M -> bm-2016 (no bm-2024 records exist in this QB)
       psy >=2019-05 -> psy-2019, else "psy-pre2019" (era value outside map,
           flagged; syllabus-map defines no code for the last-exams-2018 syllabus)
       cs  all -> cs-2012
       maths -> maths-2021 (taxonomy = 2021 AA/AI; sessions NOT attributable)
       sci 2025 files: specimen/sample (SP*/EX*) -> sci-2025; sessions 19M..23M
           are OLD-spec exams retagged by the source onto the 2025 taxonomy ->
           era sci-2016 + cross_era_map (per-question judgment, never silently
           inside the live tree). No >=2025-05 exam sessions exist in these QBs.
       legacy sci QBs -> sci-2016.
       off-map subjects (ESS/Geo/Hist/SEHS/DT/DigitalSoc) -> era null + flag.
  topic codes translated ONLY from source slugs onto syllabus-map trees
       (eco 2022-unit -> N.M; bm 2024-unit -> N.M + cross_era_map; psych
       2019-* -> CORE-*/OPT-*/RESEARCH per eco-bm-psych lane convention; sci25
       slugs -> A2.2 / S1.4 / A.1; maths sl-/ahl- -> "SL 5.3"/"AHL 1.14").
       Old taxonomies (eco 2021-section, bm 2023-unit, cs topic/option,
       legacy sci topics 1-11, psych 2018-*) have NO tree in syllabus-map ->
       codes [] + old_taxonomy_no_map flag (slugs kept verbatim in source).
  difficulty core|hard|enrichment = heuristic guess (difficulty_guess field).
  dedup vs data/mapping/*/questions.jsonl: normalized stem hash (alnum-only,
       min length 60) + (subject, session, paper, q_no) match. Flags
       duplicate_of_pastpaper / session_paper_q_match_text_differs. No merging.
  assets: base64 images -> data/corpus/pestle/assets/<KEY>/<sha12>.<png|jpg>,
       referenced from record assets[] with location stem|markscheme.

Outputs: data/mapping/pestle/questions.jsonl, papers.json (QB-file manifest),
stats printed as JSON to stdout for SUMMARY.md authoring.
"""
import base64, collections, hashlib, html as htmllib, json, os, re, sys

from bs4 import BeautifulSoup, NavigableString

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import structured_text as st

ROOT = "/Users/sid/Documents/proj/ib-questionbank"
REPO = os.path.join(ROOT, "data", "corpus", "pestle", "repo")
QB = os.path.join(REPO, "assets", "jsonqb")
ASSETS = os.path.join(ROOT, "data", "corpus", "pestle", "assets")
OUT = os.path.join(ROOT, "data", "mapping", "pestle")
REPO_SHA = "291ad9067633ef2d08ccea1f4dd48c254ed84a0d"

FILES = [  # (filename, key, subject, kind) — ingestion order = caller priority
    ("Economics QB.json",             "ECO",    "Economics", "eco"),
    ("Business Management QB.json",   "BM",     "Business Management", "bm"),
    ("Computer Science QB.json",      "CS",     "Computer Science", "cs"),
    ("Psychology QB.json",            "PSY",    "Psychology", "psy"),
    ("Math AA QB.json",               "MAA",    "Mathematics AA", "maths-aa"),
    ("Math AI QB.json",               "MAI",    "Mathematics AI", "maths-ai"),
    ("Biology 2025 QB merged.json",   "BIO25M", "Biology", "sci25m"),
    ("Biology 2025 QB split.json",    "BIO25S", "Biology", "sci25s"),
    ("Chemistry 2025 QB merged.json", "CHM25M", "Chemistry", "sci25m"),
    ("Chemistry 2025 QB split.json", "CHM25S", "Chemistry", "sci25s"),
    ("Physics 2025 QB merged.json",  "PHY25M", "Physics", "sci25m"),
    ("Physics 2025 QB split.json",   "PHY25S", "Physics", "sci25s"),
    ("Biology QB.json",               "BIOLEG", "Biology", "scileg"),
    ("Chemistry QB.json",             "CHMLEG", "Chemistry", "scileg"),
    ("Physics QB.json",               "PHYLEG", "Physics", "scileg"),
    ("ESS QB.json",                   "ESS",    "Environmental Systems and Societies", "offmap"),
    ("Geography QB.json",             "GEO",    "Geography", "offmap"),
    ("History QB.json",               "HIS",    "History", "offmap"),
    ("SEHS QB.json",                  "SEHS",   "Sports Exercise Health Science", "offmap"),
    ("Design Technology QB.json",     "DT",     "Design Technology", "offmap"),
    ("Digital Society QB.json",       "DS",     "Digital Society", "offmap"),
]
MERGED_OF = {"BIO25S": "BIO25M", "CHM25S": "CHM25M", "PHY25S": "PHY25M"}  # split -> merged counterpart

COMMAND_TERMS = ["to what extent", "compare and contrast", "distinguish", "comment on",
    "define", "state", "describe", "explain", "outline", "calculate", "determine",
    "discuss", "evaluate", "analyse", "compare", "contrast", "suggest", "draw",
    "label", "annotate", "show that", "find", "justify", "examine", "identify",
    "list", "name", "plot", "construct", "derive", "hence", "write down", "write"]

ID_RE = re.compile(r'^(?P<kind>[0-9]{2}[MN]|SP[A-Z]*|EX[A-Z]*|)(?P<rest>\..*)?$')
B64_RE = re.compile(r'data:image/(png|jpeg|jpg);base64,([A-Za-z0-9+/=]+)')

def norm_text(t):
    if not t: return ""
    t = re.sub(r'<img[^>]*data:image[^>]*>', '\n[image]\n', t)
    t = re.sub(r'<img[^>]*>', ' [img] ', t)
    t = B64_RE.sub('[image]', t)
    t = htmllib.unescape(t)
    t = t.replace('\xa0', ' ').replace('«', '"').replace('»', '"')

    # Plain examiner excerpts already have meaningful line breaks; do not parse
    # or reflow them as HTML.
    if not re.search(r'<[^>]+>', t):
        return st.clean_structured(htmllib.unescape(t)).strip()

    soup = BeautifulSoup(t, "html.parser")
    paragraph_tags = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}

    def render_children(node):
        return "".join(render(child) for child in node.children)

    def render_list(node):
        items = []
        for li in node.find_all("li", recursive=False):
            item = st.clean_structured(render_children(li)).strip()
            if item:
                items.append(("- " if node.name == "ul" else "") + item)
        separator = "\n" if node.name == "ul" else "\n\n"
        return "\n\n" + separator.join(items) + "\n\n"

    def render_table(node):
        caption = node.find("caption", recursive=False)
        caption_text = st.clean_structured(render_children(caption)).strip() if caption else ""
        rendered_rows = []
        first_row_has_header = False
        for row_index, row in enumerate(node.find_all("tr")):
            cells = row.find_all(["th", "td"], recursive=False)
            if not cells:
                cells = row.find_all(["th", "td"])
            if row_index == 0:
                first_row_has_header = any(cell.name == "th" for cell in cells)
            values = []
            for cell in cells:
                value = st.clean_structured(render_children(cell)).strip()
                value = re.sub(r"\s*\n\s*", " ", value)
                values.append(value.replace("|", r"\|"))
            rendered_rows.append(values)

        bits = []
        if caption_text:
            bits.append(caption_text)
        if rendered_rows:
            width = len(rendered_rows[0])
            lines = ["| " + " | ".join(rendered_rows[0]) + " |"]
            if first_row_has_header or len(rendered_rows) >= 2:
                lines.append("| " + " | ".join(["---"] * width) + " |")
            lines.extend("| " + " | ".join(row) + " |" for row in rendered_rows[1:])
            bits.append("\n".join(lines))
        return "\n\n" + "\n\n".join(bits) + "\n\n"

    def render(node):
        if isinstance(node, NavigableString):
            return re.sub(r'[ \t\r\f\v\n]+', ' ', str(node))
        name = (node.name or "").lower()
        if name == "img":
            return '\n[image]\n' if "data:image" in str(node) else ' [img] '
        if name == "br": return "\n"
        if name == "hr": return "\n\n"
        if name in ("ul", "ol"): return render_list(node)
        if name == "table": return render_table(node)
        if name in paragraph_tags:
            return "\n\n" + render_children(node) + "\n\n"
        return render_children(node)

    t = htmllib.unescape(render(soup))
    return st.clean_structured(t).strip()

def stem_key(t):
    s = (t or '').lower().replace('[image]', '').replace('[img]', '')
    return re.sub(r'[^a-z0-9]', '', s)

def parse_id(qid):
    parts = qid.split('.')
    kind = parts[0] if parts and parts[0] else ""
    if kind == "" and len(parts) >= 4:  # Geo ".1.BP.1" (no year tag, per README.txt)
        return "", parts[1], parts[2], "", parts[3]
    if len(parts) >= 4:
        paper, level, tz, qno = parts[1], parts[2], parts[3], ".".join(parts[4:]) or ""
    else:
        paper = parts[1] if len(parts) > 1 else ""
        level = qno = ""; tz = ""
        if len(parts) > 2: level, tz = parts[2], ""
        if len(parts) > 3: tz, qno = parts[3], ""
    return kind, paper, level, tz, qno

def session_of(kind, maths=False):
    if re.match(r'^[0-9]{2}M$', kind or ""): sess = "20" + kind[:2] + "-05"
    elif re.match(r'^[0-9]{2}N$', kind or ""): sess = "20" + kind[:2] + "-11"
    elif kind.startswith("SP"): sess = "specimen"
    elif kind.startswith("EX"): sess = "sample"
    else: sess = None
    if maths and sess and re.match(r'^20[0-9]{2}-', sess) and not kind.startswith(("SP", "EX")):
        sess = None  # AA/AI QB session-like IDs are internal, not exam sessions
    return sess

def save_asset(key, b64, mime):
    h = hashlib.sha1(b64.encode()).hexdigest()[:12]
    ext = "jpg" if mime in ("jpeg", "jpg") else "png"
    d = os.path.join(ASSETS, key)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, h + "." + ext)
    if not os.path.exists(p):
        try:
            with open(p, "wb") as f: f.write(base64.b64decode(b64))
        except Exception:
            return None
    return os.path.relpath(p, ROOT)

def extract_images(html, key):
    out = []
    for m in B64_RE.finditer(html or ""):
        ref = save_asset(key, m.group(2), m.group(1))
        if ref: out.append(ref)
    return out

def part_label_text(lbl):
    return (lbl or "").strip().rstrip(".")

PSY2019 = [
    ("2019-core-biological", "CORE-BIO"), ("2019-core-cognitive", "CORE-COG"),
    ("2019-core-sociocultural", "CORE-SOCIO"), ("2019-core-approaches-to-researching", "RESEARCH"),
    ("2019-options-abnormal", "OPT-ABNORMAL"), ("2019-options-developmental", "OPT-DEVELOPMENTAL"),
    ("2019-options-health", "OPT-HEALTH"), ("2019-options-psychology-of-human-relationships", "OPT-HR"),
]

def translate_topics(rec, kind):
    """-> (codes, confidence, flags, taxonomy)"""
    tops = rec.get("topics") or []
    subs = rec.get("subtopics") or []
    flags, codes = [], []
    taxonomy = tops[0] if tops else ("(none)")
    def add(c):
        if c and c not in codes: codes.append(c)
    if kind in ("eco",):
        if any(t.startswith("2022-unit-") for t in tops):
            m = re.match(r'2022-unit-(\d+)-', tops[0])
            if m: unit = m.group(1)
            for s in subs:
                mm = re.match(r'(\d+)-(\d+)-', s)
                if mm: add(f"{mm.group(1)}.{mm.group(2)}")
            if not codes and m: add(unit)
            conf = "high" if subs else "med"
        else:
            flags.append("old_taxonomy_no_map"); conf = "low"
    elif kind == "bm":
        if any(t.startswith("2024-unit-") for t in tops):
            for s in subs:
                mm = re.match(r'(\d+)-(\d+)-', s)
                if mm: add(f"{mm.group(1)}.{mm.group(2)}")
            if any(t == "2024-business-management-toolkit" for t in tops):
                flags.append("toolkit_tag")
            if not codes:
                m = re.match(r'2024-unit-(\d+)-', tops[0] or "")
                if m: add(m.group(1))
            conf = "med"
        else:
            flags.append("old_taxonomy_no_map"); conf = "low"
    elif kind == "psy":
        hit = None
        for pref, code in PSY2019:
            if any(t.startswith(pref) for t in tops): hit = code; break
        if hit:
            add(hit); conf = "med"
            for pref, code in PSY2019[1:]:
                pass
            for t in tops[1:]:
                for pref, code in PSY2019:
                    if t.startswith(pref): add(code)
        elif any(t.startswith("2018-") for t in tops):
            flags.append("old_taxonomy_no_map"); conf = "low"
        else:
            flags.append("no_topic_tag"); conf = "low"
    elif kind in ("maths-aa", "maths-ai"):
        for s in subs:
            mm = re.match(r'(sl|ahl)-(\d+)-(\d+)-', s)
            if mm: add(f"{mm.group(1).upper()} {mm.group(2)}.{mm.group(3)}")
        if not codes:
            for t in tops:
                m = re.match(r'topic-(\d+)-', t)
                if m: add(m.group(1))
        conf = "high" if subs else "med"
    elif kind in ("sci25m", "sci25s"):
        for s in subs:
            m = re.match(r'^([a-d])-?(\d+)-(\d+)', s)
            if m: add(f"{m.group(1).upper()}{m.group(2)}.{m.group(3)}"); continue
            m = re.match(r'^structure-(\d+)-(\d+)', s)
            if m: add(f"S{m.group(1)}.{m.group(2)}"); continue
            m = re.match(r'^reactivity-(\d+)-(\d+)', s)
            if m: add(f"R{m.group(1)}.{m.group(2)}"); continue
            m = re.match(r'^([a-e])-(\d+)-', s)
            if m: add(f"{m.group(1).upper()}.{m.group(2)}"); continue
        if not codes:
            for t in tops:
                m = re.match(r'^([a-d])-', t)
                if m and t not in ("inquiry", "tools", "nature-of-science"):
                    add(m.group(1).upper())
                m = re.match(r'^(structure|reactivity)-(\d+)-', t)
                if m: add(("S" if m.group(1) == "structure" else "R") + m.group(2))
        if any(t in ("inquiry", "tools", "nature-of-science", "empty-topic") for t in tops):
            flags.append("skills_tag_no_code")
        conf = "high" if subs else ("low" if not codes else "med")
    else:  # cs, scileg, offmap
        flags.append("old_taxonomy_no_map" if kind in ("cs", "scileg") else "no_syllabus_map")
        conf = "low"
    return codes, conf, flags, taxonomy

def era_of(kind, sess, tops):
    flags = []
    if kind == "eco":
        if sess in ("specimen", "sample") or (sess and sess >= "2022-05"):
            era = "eco-2022"
            if sess == "sample": flags.append("internal_sample")
        else: era = "eco-2013"
        if era == "eco-2013" and any(t.startswith("2022-unit-") for t in tops):
            flags.append("cross_era_map")
    elif kind == "bm":
        era = "bm-2016"
        if any(t.startswith("2024-unit-") for t in tops): flags.append("cross_era_map")
    elif kind == "psy":
        if sess and sess >= "2019-05": era = "psy-2019"
        else: era = "psy-pre2019"; flags.append("era_not_in_map")
        if era == "psy-2019" and any((t or "").startswith("2018-") for t in tops):
            flags.append("taxonomy_edition_older_than_session")
    elif kind == "cs": era = "cs-2012"
    elif kind in ("maths-aa", "maths-ai"): era = "maths-2021"
    elif kind in ("sci25m", "sci25s"):
        if sess in ("specimen", "sample"): era = "sci-2025"
        elif sess and sess >= "2025-05": era = "sci-2025"
        elif sess: era = "sci-2016"; flags.append("cross_era_map")
        else: era = "sci-2025"; flags.append("id_unparsed")
    elif kind == "scileg": era = "sci-2016"
    else: era = None; flags.append("no_era_code_offmap_subject")
    return era, flags

# ---------- HTML question parsing ----------
SPEC_RE = re.compile(r'<div class="specification">(.*?)</div>\s*(?=<div class=|$)', re.S)
QDIV_RE = re.compile(r'<div class="question"[^>]*>(.*?)(?=<div class="question"|<div class="specification"|$)', re.S)
LABEL_RE = re.compile(r'<div class="question_part_label">\s*([^<]+?)\s*</div>')
MARKS_RE = re.compile(r'<div class="marks">\s*\[(\d+)\s*\]?\s*</div>')
SPLIT_NUM_RE = re.compile(r'<div class="qn_code_number">\s*\(?\s*([a-z0-9]+)\s*\)?\s*</div>', re.I)
SPLIT_MARKS_RE = re.compile(r'<div class="qc_marks_available">\s*<p>\s*\[(\d+)\s*\]?\s*</p>', re.I)
SPLIT_BODY_RE = re.compile(r'<div class="qc_body[^"]*">(.*?)</div>\s*(?=<div class="qc_marks|$)', re.S)

def parse_merged_question(html):
    """returns (stem_text, parts list of dicts)"""
    stem_bits, parts = [], []
    pos = 0
    # walk through specification divs then question divs in order
    tokens = []
    for m in SPEC_RE.finditer(html):
        tokens.append(("spec", m.start(), m.end(), m.group(1)))
    for m in QDIV_RE.finditer(html):
        tokens.append(("q", m.start(), m.end(), m.group(1)))
    tokens.sort(key=lambda t: t[1])
    used = [0] * len(html)
    for typ, s, e, _ in tokens:
        for i in range(s, e): used[i] = 1
    leftover = norm_text(re.sub(r'<div class="question_part_label">.*?</div>', '', html[:tokens[0][1]])) if tokens else norm_text(html)
    for typ, s, e, body in tokens:
        if typ == "spec":
            stem_bits.append(norm_text(body))
        else:
            lbl_m = list(LABEL_RE.finditer(body))
            mk_m = MARKS_RE.search(body)
            txt = norm_text(re.sub(r'<div class="question_part_label">.*?</div>|<div class="marks">.*?</div>', '', body))
            marks = int(mk_m.group(1)) if mk_m else None
            label = part_label_text(lbl_m[-1].group(1)) if lbl_m else None
            parts.append({"label": label, "text": txt, "marks": marks,
                          "command_term": command_of(txt)})
    stem = "\n\n".join(b for b in stem_bits if b)
    return (stem or leftover), parts

def parse_split_question(html):
    """split-file card: qn_code_number (b) + qc_body + marks"""
    num_m = SPLIT_NUM_RE.search(html)
    body_m = SPLIT_BODY_RE.search(html)
    mk_m = SPLIT_MARKS_RE.search(html)
    label = part_label_text(num_m.group(1)) if num_m else None
    # specification-style intro may precede the card
    intro = html[:num_m.start()] if num_m else html
    intro_t = norm_text(intro)
    txt = norm_text(body_m.group(1)) if body_m else ""
    marks = int(mk_m.group(1)) if mk_m else None
    stem = intro_t if (intro_t and not txt) else ""
    part = {"label": label, "text": txt, "marks": marks, "command_term": command_of(txt)}
    return stem, ([part] if (txt or label) else [])

def command_of(txt):
    low = (txt or "").strip().lower()
    for c in COMMAND_TERMS:
        if low.startswith(c + " ") or low == c:
            return c.title() if c[0].isalpha() else c
    m = re.match(r'\((?:[ivx]+)\)?\s*([A-Za-z ]+?)(?:\s+the|\s+a\b|\s+an\b)', low)
    return None

def infer_marks_from_ms(ms_parts):
    """Extract explicit mark allocation from markscheme text when the question HTML omitted [marks]."""
    txt = "\n".join(str(v) for v in (ms_parts or {}).values() if v).strip()
    if not txt:
        return None
    m = re.search(r"\[(\d{1,2})\s*max\.?\]", txt, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"Award\s+up\s+to\s*\[(\d{1,2})\]", txt, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"Mark\s+as\s+((?:\[\d{1,2}\]\s*(?:and|\+|,)\s*)+\[\d{1,2}\])", txt, re.I)
    if m:
        return sum(int(x) for x in re.findall(r"\[(\d{1,2})\]", m.group(1)))
    m = re.search(r"Award\s*\[(\d{1,2})\]\s+for\s+completely\s+correct", txt, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"(?:^|\n|\.)\s*(Award\s+\[1\]\s+for\b[^.\n]+)", txt, re.I)
    if m:
        ones = re.findall(r"\[1\]", m.group(1))
        if ones:
            return len(ones)
    m = re.search(r"^\s*([^\n]+?)\s+Award\s+\[1\]\s+per\s+output", txt, re.I)
    if m:
        items = [x.strip() for x in m.group(1).split(",") if x.strip()]
        if items:
            return len(items)
    m = re.search(r"^\s*(?:Award|Allow)\s*\[(\d{1,2})\](?!\s*for\b)", txt, re.I)
    if m:
        return int(m.group(1))
    return None


def parse_merged_ms(html):
    out = {}
    blocks = re.split(r'(?=<div class="question")', html or "")
    for b in blocks:
        lbl_m = list(LABEL_RE.finditer(b))
        txt = norm_text(re.sub(r'<div class="question_part_label">.*?</div>', '', b))
        if not txt: continue
        if lbl_m:
            lbl = part_label_text(lbl_m[-1].group(1))
            out[lbl if lbl else "whole"] = txt
        else:
            out["whole"] = (out.get("whole", "") + "\n\n" + txt).strip()
    if not out and (html or "").strip():
        t = norm_text(html)
        if t: out["whole"] = t
    return out

MCQ_RE = re.compile(r'\n\s*[A-D][\.\)]\s+\S')

def difficulty_guess(type_, total, parts):
    if type_ == "mcq": return "core"
    if total is None: return "hard" if (parts and len(parts) > 1) else "core"
    if total >= 10: return "enrichment"
    if total <= 2: return "core"
    ct = " ".join((p.get("command_term") or "").lower() for p in parts)
    if total <= 4 and any(k in ct for k in ("define", "state", "identify", "list", "name", "write down", "label")):
        return "core"
    if any(k in ct for k in ("discuss", "evaluate", "examine", "to what extent", "justify", "compare")):
        return "enrichment" if total >= 8 else "hard"
    return "hard"

def q_type(paper, stem, parts, total):
    if paper and paper.upper().endswith("1A") and len(parts) <= 1: return "mcq"
    if MCQ_RE.search("\n" + stem) and len(parts) <= 1 and (total or 1) <= 1: return "mcq"
    if total is not None and total >= 10 and len(parts) <= 2: return "essay"
    if len(stem) > 400 or "[image]" in stem or re.search(r'\[Source:', stem): return "data_response"
    if len(parts) > 1: return "structured"
    return "short"

# ---------- dedup index ----------
def load_existing():
    stems, spq = set(), {}
    lanes = ["economics", "maths", "sciences", "eco-bm-psych", "languages"]
    for lane in lanes:
        p = os.path.join(ROOT, "data", "mapping", lane, "questions.jsonl")
        if not os.path.exists(p): continue
        for l in open(p):
            try: r = json.loads(l)
            except Exception: continue
            k = stem_key(r.get("stem_text", ""))
            if len(k) >= 60: stems.add(k)
            sess = r.get("session"); pap = str(r.get("paper") or "").replace("P", "")
            if sess and pap:
                spq.setdefault((r.get("subject"), sess, pap, str(r.get("q_no"))), r["id"])
    return stems, spq

def main():
    os.makedirs(OUT, exist_ok=True)
    estems, espq = load_existing()
    merged_cover = {}  # subject -> set of (sess,paper,level,tz,rootq) from merged file
    for fn, key, subj, kind in FILES:
        if kind != "sci25m": continue
        d = json.load(open(os.path.join(QB, fn)))
        s = set()
        for r in d:
            kk, pap, lev, tz, qno = parse_id(r["question_id"])
            root = re.match(r'([0-9]+)', qno)
            s.add((session_of(kk), pap, lev, tz, root.group(1) if root else qno))
        merged_cover[key[:-1] + "S"] = (subj, s)

    out_f = open(os.path.join(OUT, "questions.jsonl"), "w")
    manifest, stats = [], collections.OrderedDict()
    seen_ids = collections.Counter()
    n_dup_stem = n_dup_spq = 0
    for fn, key, subj, kind in FILES:
        path = os.path.join(QB, fn)
        data = json.load(open(path))
        ing = skip = 0
        per_era = collections.Counter(); per_flags = collections.Counter()
        for rec in data:
            qid = rec.get("question_id", "")
            kk, pap, lev, tz, qno = parse_id(qid)
            maths = kind in ("maths-aa", "maths-ai")
            sess = session_of(kk, maths=maths)
            qno_root = re.match(r'([0-9]+)', qno)
            root = qno_root.group(1) if qno_root else (qno or "")
            # split-file coverage rule
            if kind == "sci25s":
                msubj, cov = merged_cover.get(key, (None, set()))
                if pap.upper() != "1A" and (sess, pap, lev, tz, root) in cov and not kk.startswith("EX"):
                    skip += 1; continue
            sid = qid if qid else "noid"
            seen_ids[(key, sid)] += 1
            suffix = "" if seen_ids[(key, sid)] == 1 else f"-{seen_ids[(key, sid)]}"
            rid = f"PESTLE-{key}-{re.sub(r'[^A-Za-z0-9._-]', '-', sid)}{suffix}"
            flags = []
            html_q = rec.get("Question") or ""
            html_ms = rec.get("Markscheme") or ""
            if kk.startswith("EX"): flags.append("internal_sample")
            if maths and not kk.startswith(("SP", "EX")): flags.append("qb_internal_id")
            if kk == "" and kind != "offmap": flags.append("id_unparsed")
            if kind == "sci25s" and (root != (qno or "")): flags.append("subpart_record")
            if kind == "sci25s" and root == (qno or "") and pap.upper() != "1A" and kk and re.match(r'^[0-9]{2}[MN]$', kk):
                pass
            # course
            course = lev
            if lev == "AHL": course = "HL"
            elif lev == "BP": course = "HLSL"; flags.append("source_level_BP_shared_paper")
            # parse question html
            if kind == "sci25s":
                stem, parts = parse_split_question(html_q)
                if not parts and not stem:
                    stem, parts = parse_merged_question(html_q)
            else:
                stem, parts = parse_merged_question(html_q)
            parts_text = "\n".join((p.get("text") or "") for p in parts if p.get("text")).strip()
            stem_synthesized = False
            if not stem and parts:
                stem = parts_text; stem_synthesized = True
            if not parts and stem and re.search(r'\([a-z0-9.]+\)', stem): flags.append("inline_parts_unparsed")
            ms_parts = parse_merged_ms(html_ms) if kind != "sci25s" else \
                       {"whole": norm_text(html_ms)} if norm_text(html_ms) else {}
            if kind == "sci25s" and ms_parts.get("whole") and len(ms_parts) == 1:
                m = re.search(r'<div class="qn_code_number">\s*\(?\s*([a-z0-9]+)', html_q)
                if m: ms_parts = {part_label_text(m.group(1)): ms_parts["whole"]}
            total = None
            if parts:
                mk = [p["marks"] for p in parts if p.get("marks")]
                total = sum(mk) if mk else None
            if total is None and (not parts or len(parts) == 1):
                inferred = infer_marks_from_ms(ms_parts)
                if inferred:
                    total = inferred
                    if len(parts) == 1 and parts[0].get("marks") is None:
                        parts[0]["marks"] = inferred
            t_ = q_type(pap, stem, parts, total)
            if t_ == "mcq": total = total or 1
            # era + topics
            era, era_flags = era_of(kind, sess, rec.get("topics") or [])
            codes, conf, tflags, taxonomy = translate_topics(rec, kind)
            flags += era_flags + tflags
            # assets
            assets = []
            for ref in extract_images(html_q, key):
                assets.append({"file": ref, "kind": "figure", "for_part": None, "location": "stem"})
            for ref in extract_images(html_ms, key):
                assets.append({"file": ref, "kind": "figure", "for_part": None, "location": "markscheme"})
            # examiners report
            er = norm_text(rec.get("Examiners report") or "")
            er = None if (not er or er == "[N/A]") else er[:280]
            # difficulty
            dg = difficulty_guess(t_, total, parts)
            # dedup
            dup_flag = None
            k = stem_key(parts_text if stem_synthesized else (stem + " " + parts_text))
            if len(k) >= 60 and k in estems:
                dup_flag = "duplicate_of_pastpaper"; n_dup_stem += 1
            spq_key = (subj, sess, str(pap).replace("P", ""), str(root))
            if sess and spq_key in espq:
                if dup_flag: pass
                elif len(k) >= 60:
                    n_dup_spq += 1; dup_flag = "session_paper_q_match_text_differs"
                else:
                    n_dup_spq += 1; dup_flag = "session_paper_q_match_text_differs"
            if dup_flag:
                flags.append(dup_flag)
            per_era[era] += 1
            for f in flags: per_flags[f] += 1
            rec_out = collections.OrderedDict()
            rec_out["id"] = rid
            rec_out["subject"] = subj
            rec_out["course"] = course or ""
            rec_out["era"] = era
            rec_out["session"] = sess
            rec_out["tz"] = tz.replace("TZ", "TZ") if tz and tz.startswith("TZ") else (tz or "")
            rec_out["paper"] = pap or ""
            rec_out["q_no"] = qno or root or ""
            rec_out["type"] = t_
            rec_out["stem_text"] = stem
            rec_out["parts"] = parts
            rec_out["total_marks"] = total
            rec_out["topic_codes"] = codes
            rec_out["topic_confidence"] = conf
            rec_out["difficulty_guess"] = dg
            rec_out["difficulty_tier"] = dg
            rec_out["markscheme"] = {"source": "inside_record", "parts": ms_parts}
            rec_out["assets"] = assets
            rec_out["source"] = {
                "source": "Mortar & Pestle QB",
                "file": f"assets/jsonqb/{fn}",
                "record_id": qid,
                "provenance_inside_record": qid,
                "repo_url": "https://git.pirateib.sh/pirateIB/pestle.git",
                "repo_sha": REPO_SHA,
                "session_claim": sess, "level_claim": lev, "paper_claim": pap, "tz_claim": tz,
                "topics_verbatim": rec.get("topics") or [],
                "subtopics_verbatim": rec.get("subtopics") or [],
                "taxonomy_edition": taxonomy,
                "examiners_report_excerpt": er,
            }
            rec_out["review_flags"] = flags
            out_f.write(json.dumps(rec_out, ensure_ascii=False) + "\n")
            ing += 1
        # manifest entry
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
        manifest.append({
            "file": f"assets/jsonqb/{fn}", "key": key, "subject": subj,
            "bytes": os.path.getsize(path), "sha256": h.hexdigest(),
            "records_in_file": len(data), "ingested": ing, "skipped_dup_of_merged": skip,
            "era_counts": dict(per_era), "flag_counts": dict(per_flags),
        })
        stats[fn] = dict(key=key, subject=subj, n=len(data), ingested=ing, skipped=skip,
                         eras=dict(per_era), flags=dict(per_flags))
        print(f"{fn}: {len(data)} recs -> ingested {ing}, skipped(split-covered) {skip}, eras {dict(per_era)}", file=sys.stderr)
    out_f.close()
    json.dump(manifest, open(os.path.join(OUT, "papers.json"), "w"), indent=1)
    summary = {"files": stats, "dup_stem_hits": n_dup_stem, "spq_text_differs": n_dup_spq,
               "existing_stems_indexed": len(estems), "existing_spq_indexed": len(espq)}
    json.dump(summary, open(os.path.join(OUT, "extract_stats.json"), "w"), indent=1)
    print(json.dumps({"dup_stem_hits": n_dup_stem, "spq_text_differs": n_dup_spq}))

if __name__ == "__main__":
    main()
