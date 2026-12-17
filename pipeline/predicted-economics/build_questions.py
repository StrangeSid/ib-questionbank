#!/usr/bin/env python3
"""Build predicted-Economics question records from downloaded corpus texts.

Inputs : data/corpus/predicted-economics/text/*.txt (pdftotext -layout)
Outputs: data/mapping/predicted-economics/{questions.jsonl,papers.json}
         + data/corpus/predicted-economics/extract_report.json (not-emitted log)
Rules follow pipeline/SCHEMA.md + caller spec: per-question relevance verdict
(aligned|partial; not-aligned counted in report/SUMMARY only), source
provenance type="predicted" with verbatim publisher header, topic codes from
eco-2022 tree (incl. HL-only 2.4/2.10/2.11/2.12), AO/difficulty guesses
flagged, stem-hash dedup vs within-set and vs data/mapping/economics/.
"""
import hashlib, json, os, re, sys
from collections import Counter

REPO = "/Users/sid/Documents/proj/ib-questionbank"
sys.path.insert(0, os.path.join(REPO, "pipeline"))
import structured_text as st

CORPUS = os.path.join(REPO, "data/corpus/predicted-economics")
TEXTDIR = os.path.join(CORPUS, "text")
OUTDIR = os.path.join(REPO, "data/mapping/predicted-economics")
PAST = os.path.join(REPO, "data/mapping/economics/questions.jsonl")
HOST = "https://repo.pirateib.sh"
ZW = "\u200b\u2060\ufeff\u00ad"

def clean(s):
    s = s.replace("\f", "\n")
    for ch in ZW: s = s.replace(ch, "")
    s = s.replace("​", "")
    return s

def norm(s):
    return re.sub(r"\s+", " ", clean(s)).strip()

def read_txt(name):
    return clean(open(os.path.join(TEXTDIR, name), encoding="utf-8", errors="replace").read())

def s_clean(s):
    return st.clean_structured(s)

def s_join(lines):
    # Some corpus PDFs use one space after raw extract paragraph numbers. Give
    # the shared classifier its two-space cue; output whitespace is normalised.
    lines = [re.sub(r"^(\s*\d{1,2}) (?=\S)", r"\1  ", line) for line in lines]
    return st.join_structured_lines(lines)

def header_label(text):
    lines = [norm(l) for l in text.splitlines() if norm(l)]
    return lines[0] if lines else ""

def strip_boiler(s):
    s = re.sub(r"(?im)^\s*(revisiondojo\.com|www\.revisiondojo\.com)\s*$", "", s)
    s = re.sub(r"(?im)^\s*–\s*\d{1,3}\s*–\s*$", "", s)
    s = re.sub(r"(?is)\n\s*All content on this website has been developed independently.*$", "", s)
    return s_join(s.splitlines())

# ------------------------------------------------------------------ labelling
LABEL_RE = re.compile(
    r"(?m)^[ \t]*(?:"
    r"\(([a-g])\)[ \t]*\((i{1,3}|iv|v|vi{1,3}|ix|x)\)"          # (a) (i)
    r"|([a-g])\)[ \t]*\((i{1,3}|iv|v|vi{1,3}|ix|x)\)"           # a) (i)  (2025 style)
    r"|\(([a-g])\)"                                 # (c)
    r"|([a-g])\)"                                   # c)    (2025 style)
    r"|\((i{1,3}|iv|v|vi{1,3}|ix|x)\)"                           # (ii) alone
    r")(?:[ \t]+|(?=[A-Z]))")
MARKS_RE = re.compile(r"\[(\d+)\s*(?:marks?)?\]")

def scan_parts(block, style="dojo"):
    """Return (stem, [(label, text, marks)], interstitials)."""
    hits = list(LABEL_RE.finditer(block))
    if not hits: return strip_boiler(block), [], []
    stem = strip_boiler(block[:hits[0].start()])
    parts, inter = [], []
    last_sub = {}   # letter -> sub index counter for bare (ii)/(iii)
    order = []
    for i, h in enumerate(hits):
        g = h.groups()
        letter = g[0] or g[2] or g[4] or g[5]
        sub = g[1] or g[3] or g[6]
        if letter is None:  # bare roman: belongs to last letter
            letter = order[-1] if order else "a"
        if sub:
            last_sub[letter] = sub
            label = f"{letter}({sub})"
        elif letter in "cdefg":
            label = letter
        else:  # a/b without sub in RV/dojo shouldn't happen; track
            label = letter
        if letter not in "": order.append(letter)
        end = hits[i+1].start() if i+1 < len(hits) else len(block)
        chunk = block[h.end():end]
        m = MARKS_RE.search(chunk)
        if m:
            marks = int(m.group(1))
            before = chunk[:m.start()]
            after = chunk[m.end():]
            # wrapped continuation (marks printed mid-sentence) vs interstitial
            # stimulus paragraph: continuation = first segment if it starts
            # lowercase or is short; otherwise it is interstitial stem text.
            segs = re.split(r"\n\s*\n", after)
            first = strip_boiler(segs[0]) if segs else ""
            rest_segs = segs[1:] if len(segs) > 1 else []
            if first and (first[0].islower() or len(first) < 90):
                ptext = before + " " + first
                rest = "\n\n".join(strip_boiler(x) for x in rest_segs if x.strip())
            else:
                ptext = before
                rest = strip_boiler(after)
            ptext = strip_boiler(ptext)
        else:
            ptext, marks, rest = strip_boiler(chunk), None, ""
        if rest and len(rest) > 3 and not re.fullmatch(r"[\s\-–—|/\\]+", rest):
            inter.append(rest)
        parts.append({"label": label, "text": strip_boiler(ptext), "marks": marks})
    return stem, parts, inter

def split_blocks(text, paper):
    """Split paper text into question blocks. Returns [(q_no, block_text)]."""
    if paper == "2" and "Read the" in text and re.search(r"(?m)^\s*[12]\.\s*Read", text):
        idx = [m.start() for m in re.finditer(r"(?m)^\s*([12])\.\s*Read", text)]
        blocks = []
        for qi, s in enumerate(idx):
            e = idx[qi+1] if qi+1 < len(idx) else len(text)
            blocks.append((str(qi+1), text[s:e]))
        return blocks
    if paper == "3" and "Question 2" in text:
        qi = [m.start() for m in re.finditer(r"(?m)^[ \t]*Question [12][ \t]*$", text)]
        if len(qi) >= 2:
            return [("1", text[qi[0]:qi[1]]), ("2", text[qi[1]:])]
    if paper == "3":
        idx = [m.start() for m in re.finditer(r"(?m)^\s*1\.\s", text)]
        two = [m.start() for m in re.finditer(r"(?m)^[ \t]*2\.\s", text)]
        # Q2 start = first '2.' occurring after Q1's (b) part
        bpos = text.find("(b) ")
        q2 = [s for s in two if s > (bpos if bpos >= 0 else 0)]
        if idx and q2:
            return [("1", text[idx[0]:q2[0]]), ("2", text[q2[0]:])]
        if idx: return [("1", text[idx[0]:])]
    return [("1", text)]

def parse_p1(text):
    """P1: numbered questions, parts (a)[10] (b)[15]; marks may sit
    mid-sentence in layout, so remove bracket and keep whole chunk."""
    starts = [(m.group(1), m.start()) for m in re.finditer(r"(?m)^[ \t]*([123])\.\s*\(a\)", text)]
    out = []
    for qi, (q_no, s0) in enumerate(starts):
        e0 = starts[qi+1][1] if qi+1 < len(starts) else len(text)
        block = text[s0:e0]
        am = re.search(r"\(a\)", block); bm = re.search(r"(?m)^[ \t]*\(b\)", block)
        parts = []
        for lab, sm, em in (("a", am, bm), ("b", bm, None)):
            if not sm: continue
            chunk = block[sm.end():(em.start() if em else len(block))]
            mm = MARKS_RE.search(chunk)
            marks = int(mm.group(1)) if mm else None
            if mm: chunk = chunk[:mm.start()] + " " + chunk[mm.end():]
            parts.append({"label": lab, "text": strip_boiler(chunk), "marks": marks})
        out.append((q_no, "", parts, []))
    return out

def parse_rv_p2(text):
    """RV P2: paper pages = extracts only; questions+solutions in coded
    sections (1ai, 1aii, 2biii...) at line starts. Returns parsed list plus
    per-question markscheme map via global RV_MS_MAP keyed (q_no,label)."""
    global RV_MS_MAP
    RV_MS_MAP = {}
    marker = "May 2025 Prediction Exam - Paper 2"
    segs = text.split(marker)
    paper_part = segs[1] if len(segs) > 1 else ""
    sol = marker.join(segs[2:]) if len(segs) > 2 else ""
    # stems per question from paper part
    qh = [m.start() for m in re.finditer(r"(?m)^[ \t]*Question [12][ \t]*$", paper_part)]
    def _clean_rv_stem(raw):
        raw = re.split(r"(?im)^\s*References\s*$", raw, maxsplit=1)[0]
        raw = re.sub(r"(?im)^\s*Answer both questions below\.?\s*$", "", raw)
        raw = re.sub(r"(?im)^\s*Extracts:\s*Question\s*[12]\s*$", "", raw)
        return strip_boiler(raw)
    stems = {}
    if len(qh) >= 2:
        stems["1"] = _clean_rv_stem(paper_part[:qh[1]])
        stems["2"] = _clean_rv_stem(paper_part[qh[1]:])
    else:
        stems["1"] = stems["2"] = _clean_rv_stem(paper_part)
    out = []
    sq = [m.start() for m in re.finditer(r"(?m)^[ \t]*Question [12][ \t]*$", sol)]
    code_re = re.compile(r"(?m)^[ \t]*([12])(a(i{1,3})|b(i{1,3})|[c-g])\b")
    for qi in range(len(sq)):
        q_no = str(qi + 1)
        s0 = sq[qi]; e0 = sq[qi+1] if qi+1 < len(sq) else len(sol)
        block = sol[s0:e0]
        hits = [m for m in code_re.finditer(block) if m.group(1) == q_no]
        parts = []
        for hi, h in enumerate(hits):
            # de-dup repeated code headers (keep first per label)
            lab = h.group(2)
            label = f"{lab[0]}({lab[1:]})" if lab[0] in "ab" and len(lab) > 1 else lab
            if any(pp["label"] == label for pp in parts): continue
            e1 = hits[hi+1].start() if hi+1 < len(hits) else len(block)
            chunk = block[h.end():e1]
            qseg = chunk.split("Mark Scheme & Solution")[0]
            m = MARKS_RE.search(qseg)
            marks = int(m.group(1)) if m else None
            dm = re.match(r"\s*(Easy|Medium|Hard)\b", qseg)
            rv_diff = dm.group(1) if dm else None
            qtext = strip_boiler(qseg[:m.start()] if m else qseg)
            qtext = re.sub(r"^(Easy|Medium|Hard)\s+", "", qtext).strip()
            parts.append({"label": label, "text": qtext, "marks": marks, "rv_difficulty": rv_diff})
            # markscheme excerpt from Sample answer:
            sm = re.search(r"Sample answer:(.*?)(?=\n[ \t]*[12](?:a(i{1,3})|b(i{1,3})|[c-g])\b|\Z)", chunk, flags=re.S)
            if sm:
                RV_MS_MAP[(q_no, label)] = strip_boiler(sm.group(1))[:700]
        out.append((q_no, stems.get(q_no, ""), parts, ["rv_labels_from_solutions_codes"]))
    return out

# ------------------------------------------------------------------ tagging
RULES = [
    (r"price discrimination|monopol\w+|oligopol\w+|monopolistic|perfect competition|market power|price[- ]maker|natural monopoly|barriers to entry|profit maxim|marginal revenue|marginal cost|average cost|dominant firm|market share|profit per|average revenue|average total cost|total profit", ["2.11"], True),
    (r"asymmetric information|information failure|adverse selection|moral hazard", ["2.10"], True),
    (r"tradable permits?|negative externalit|positive externalit|externalit\w*|market failure|common pool|common access|social cost|private cost|merit good|demerit good", ["2.8"], False),
    (r"public goods?|free rider", ["2.9"], False),
    (r"indirect tax|carbon tax|subsid\w+|tax revenue|price control|maximum price|minimum price|price floor|price ceiling|buffer stock|government intervention|legislation and regulation", ["2.7"], True),
    (r"behavioural|behavioral|nudge|bounded rationality|rational choice|maximi[sz]ing behaviour", ["2.4"], True),
    (r"income inequal|wealth inequal|inequality.*(market|free)|free markets may cause inequal", ["2.12", "3.4"], True),
    (r"price elasticity of demand|\bPED\b", ["2.5"], False),
    (r"income elasticity|\bYED\b", ["2.5"], False),
    (r"price elasticity of supply|\bPES\b", ["2.6"], False),
    (r"elasticity", ["2.5"], False),
    (r"consumer surplus|producer surplus|community surplus|welfare loss|allocative inefficien|allocative efficien|deadweight|market equilibrium|equilibrium price|equilibrium quantity|shifts? (of )?(demand|supply)|price mechanism|determinants of (demand|supply)|labour (diagram|market)|supply and demand diagram|demand and supply diagram", ["2.3"], False),
    (r"law of demand|demand curve", ["2.1"], True),
    (r"law of supply|supply curve|determinants of supply", ["2.2"], True),
    (r"production possibilities|\bPPC\b|consumer expenditure|secular stagnation|potential output", ["1.1"], False),
    (r"opportunity cost|scarcity|choice|what to produce|basic economic problem", ["1.1"], False),
    (r"economic methodology|positive and normative|normative statement|economic models?", ["1.2"], False),
    (r"monetary policy|interest rate|money supply|money creation|demand and supply of money|real interest rate|nominal interest rate|central bank", ["3.5"], True),
    (r"fiscal polic\w+|\bfiscal\b|government spending|expansionary fiscal|contractionary fiscal|budget deficit|budget balance|budget surplus|national debt|sustainable.*debt|crowding out", ["3.6"], False),
    (r"keynesian multiplier|multiplier", ["3.6"], True),
    (r"supply[- ]side polic\w+|interventionist|market[- ]based.*polic", ["3.7"], False),
    (r"aggregate demand|aggregate supply|\bAD/AS\b|\bAD-AS\b|recessionary gap|inflationary gap|output gap|long-run aggregate supply|LRAS|SRAS", ["3.2"], False),
    (r"business cycle|economic cycle|recession", ["3.1"], False),
    (r"gdp|gni|national income|national output|real gdp|nominal gdp|gdp per capita|gdp deflator|ppp|purchasing power|economic well-?being|wellbeing", ["3.1"], False),
    (r"inflation|cost-push|demand-pull|consumer price index|\bCPI\b|phillips", ["3.3"], False),
    (r"unemployment|employment rate|labour force|structural unemployment|frictional", ["3.3"], False),
    (r"macroeconomic objectives?|conflict between.*objectives|trade[- ]?off.*(unemployment|inflation)", ["3.3"], False),
    (r"economic growth|rate of growth|growth rate", ["3.3"], False),
    (r"microfinance|loan repayment|average loan|gini|lorenz|income distribution|quintile|poverty|absolute poverty|relative poverty|minimum wage|cash transfer|share of (national )?income|lowest 20 ?%|income received by|taxation.*(poverty|inequal)|redistribut", ["3.4"], False),
    (r"trade deficit|trade surplus|trade balance|current account|balance of payments|balance of trade|exports of goods|imports of goods|capital account|financial account|capital (inflows?|outflows?)", ["4.6"], False),
    (r"marshall[- ]lerner|j-curve|elasticities.*depreciat|depreciation.*current account", ["4.6"], True),
    (r"exchange rate|foreign exchange market|foreign currency reserves|floating|fixed exchange|managed float|currency depreciat|depreciat\w+ of the|percentage depreciation|currency appreciat|devaluation|revaluation", ["4.5"], True),
    (r"tariff|quota|export subsid|trade protection|protectionis\w+|import quota", ["4.2"], True),
    (r"arguments.*(for|against).*trade|free trade|case for.*protection|misallocation of resources", ["4.3"], False),
    (r"economic integration|customs union|common market|single market|trading bloc|preferential trade|monetary union|trade creation|trade diversion|common external tariff", ["4.4"], True),
    (r"benefits of.*trade|gains from trade|absolute advantage|comparative advantage|opportunity cost.*trade|export diversification|export-led|primary commodity depend", ["4.1"], True),
    (r"sustainable development|sustainability|environmental.*development|intergenerational|climate change|co2|carbon tax|emissions", ["4.7"], False),
    (r"human development index|\bHDI\b|measuring development|development indicators|literacy rate|enrolment|subsistence agriculture|life expectancy.*development|gross national income per capita.*development", ["4.8"], False),
    (r"barriers to.*(growth|development)|poverty cycle|demographic trap|dependence.*primary|resource curse|external debt.*barrier|low.*human capital.*barrier", ["4.9"], False),
    (r"development strateg\w+|growth strateg\w+|import substitution|export promotion|foreign direct investment|\bFDI\b|aid|development polic\w+", ["4.10"], False),
    (r"economic development", ["4.10"], False),
    (r"\btax\b|the tax on", ["2.7"], True),
    (r"monthly revenue|monthly profit|total revenue", ["2.11"], True),
]
HL_ONLY = {"2.4", "2.10", "2.11", "2.12", "2.1", "2.2"}

def tag_text(t, course, paper):
    low = " " + norm(t).lower() + " "
    codes, hl = [], False
    for pat, cs, is_hl in RULES:
        if re.search(pat, low, flags=re.I):
            for c in cs:
                if c not in codes: codes.append(c)
            if is_hl: hl = True
            if len(codes) >= 3: break
    conf = "high" if codes else "low"
    if codes and codes[0] in ("2.3", "3.3") and len(codes) == 0: conf = "med"
    is_hl_ext = hl and course in ("HL", "HLSL")
    if any(c in HL_ONLY for c in codes) and course in ("HL", "HLSL"): is_hl_ext = True
    if paper == "3" and re.search(r"\bcalculate\b", low): is_hl_ext = True
    return codes[:3], conf, is_hl_ext

VERBS = ["Define", "List", "State", "Outline", "Identify", "Calculate", "Draw", "Sketch", "Construct", "Describe", "Explain", "Discuss", "Evaluate", "Recommend", "Analyse", "Analyze", "Compare", "Distinguish", "Suggest", "Comment"]
def command_term(t):
    best, bestpos = None, 10**9
    for v in VERBS:
        m = re.search(r"\b" + v + r"\b", t, flags=re.I)
        if m and m.start() < bestpos: best, bestpos = v[0].upper()+v[1:].lower() if v not in ("Analyse","Analyze") else v, m.start()
    return best

def ao_of(cmd, marks):
    if cmd in ("Define", "List", "State", "Identify", "Outline"): return "AO1"
    if cmd in ("Discuss", "Evaluate", "Recommend", "Analyse", "Analyze", "Compare", "Distinguish"): return "AO3"
    return "AO2"

def difficulty(cmd, marks, ncodes):
    if cmd in ("Define", "List", "State", "Identify") and (marks or 0) <= 2: return "core"
    if (marks or 0) >= 15 and ncodes >= 2: return "enrichment"
    return "hard"

def diagram_of(t):
    low = t.lower()
    if re.search(r"(using|draw|sketch|construct).{0,60}diagram|diagram, explain", low): return "student_drawn"
    if re.search(r"figure|table \d|information (in|from|provided)", low): return "given_data"
    return "none"

# ------------------------------------------------------------------ markscheme
def _norm_with_map(s):
    """Return norm(s)-style text plus each character's source offset."""
    chars, source_pos = [], []
    for i, ch in enumerate(s):
        if ch.isspace():
            if chars and chars[-1] != " ":
                chars.append(" ")
                source_pos.append(i)
        else:
            chars.append(ch)
            source_pos.append(i)
    if chars and chars[-1] == " ":
        chars.pop()
        source_pos.pop()
    return "".join(chars), source_pos

def ms_excerpt(ms_text, q_no, label, part_text):
    if not ms_text: return ""
    structured_ms = clean(s_join(ms_text.splitlines()))
    flat_ms, source_pos = _norm_with_map(structured_ms)
    flat_part = norm(part_text)
    probe = flat_part[:48]
    i = flat_ms.lower().find(probe.lower()[:40]) if len(probe) >= 20 else -1
    if i >= 0:
        start_flat = i
    else:
        # locate "Question N" then label token "(a)" / "Part (a)"
        qm = re.search(r"Question\s+" + re.escape(q_no) + r"\b", flat_ms)
        if not qm: return ""
        seg = flat_ms[qm.start():]
        esc = re.escape(label)
        mm = re.search(r"(?:Part\s*)?\(?\s*" + esc + r"\s*\)?", seg)
        if not mm: return ""
        start_flat = qm.start() + mm.start()
    start = source_pos[start_flat]
    end_flat = start_flat + 750
    end = source_pos[end_flat] if end_flat < len(source_pos) else len(structured_ms)
    ex = structured_ms[start:end]
    ex = re.sub(r"\b(om|\.c|do|jo|on|si|vi|re)\b\s*$", "", ex)
    ex = re.sub(r"revisiondojo\.com", "", ex, flags=re.I)
    return s_clean(ex).strip()[:750]

# ------------------------------------------------------------------ sets meta
SETS = [
    # (set_id, targeted_session, files filter)
]
def classify_file(name):
    low = name.lower()
    if low.startswith("m26-"): return ("M26", "2026-05")
    if low.startswith("mock-"):
        m = re.search(r"set-(\d)", low); return (f"MOCK{m.group(1)}", "2026-05")
    if low.startswith("ib-economics-prediction") or low.startswith("mark-scheme-ib-economics-prediction"):
        return ("M25PRED", "2025-05")
    if name.startswith("Economics"): return ("RVM25", "2025-05")
    return ("?", "?")

def paper_meta(name):
    low = name.lower()
    if "paper-1-sl" in low or "paper-1-hl" in low or "prediction-paper-1" in low:
        return ("1", "SL" if "paper-1-sl" in low or "-1-sl" in low else "HL")
    if "paper-2" in low or "- P2" in name or "p2" in low and "paper" not in low: pass
    if "paper-3" in low: return ("3", "HL")
    if "paper-2" in low: return ("2", "HLSL")
    if "Paper 1" in name: return ("1", "HL" if "HL" in name else "SL")
    if "P3" in name: return ("3", "HL")
    if "P2" in name: return ("2", "HLSL")
    return (None, None)

MS_PAIR = {
    "m26-economics-predicted-paper-1-hl.pdf": "m26-economics-predicted-paper-1-hl-markscheme.pdf",
    "m26-economics-predicted-paper-1-sl.pdf": "m26-economics-predicted-paper-1-sl-markscheme.pdf",
    "m26-economics-predicted-paper-2-sl-hl.pdf": "m26-economics-predicted-paper-2-sl-hl-markscheme.pdf",
    "m26-economics-predicted-paper-3-hl.pdf": "m26-economics-predicted-paper-3-hl-markscheme.pdf",
    "ib-economics-prediction-paper-1-hl.pdf": "mark-scheme-ib-economics-prediction-paper-paper-1-hl.pdf",
    "ib-economics-prediction-paper-1-sl.pdf": "mark-scheme-ib-economics-prediction-paper-paper-1-sl.pdf",
    "ib-economics-prediction-paper-2-sl-and-hl.pdf": "mark-scheme-ib-economics-prediction-paper-2.pdf",
    "ib-economics-prediction-paper-3-hl.pdf": "mark-scheme-ib-economics-prediction-paper-3.pdf",
}

def main():
    fetch = json.load(open(os.path.join(CORPUS, "fetch_log.json")))
    by_name = {e["name"]: e for e in fetch}
    past_hashes = {}
    if os.path.exists(PAST):
        for line in open(PAST):
            r = json.loads(line)
            txt = norm((r.get("stem_text") or "") + " " + " ".join(p.get("text", "") for p in r.get("parts") or []))
            h = hashlib.sha256(txt.lower().encode()).hexdigest()[:16]
            past_hashes[h] = r["id"]
    records, papers_out, not_emitted, seen_hashes = [], [], [], {}
    globals()["RV_MS_MAP"] = {}
    for e in fetch:
        name = e["name"]
        role = e["role"]
        paper, course = paper_meta(name)
        if role == "markscheme": continue
        text = read_txt(name[:-4] + ".txt")
        set_id, sess = classify_file(name)
        is_rv = set_id == "RVM25"
        # RV P3 paper part only
        work = text
        if is_rv and paper == "3":
            marker = "May 2025 Prediction Exam - Paper 3"
            segs = text.split(marker)
            work = segs[1] if len(segs) > 1 else text
        label = header_label(text)
        publisher = label + " · " + ("Revision Village (printed from account)" if is_rv else "revisiondojo.com")
        if "revisiondojo" in text.lower() and not is_rv and "revisiondojo.com" not in publisher:
            publisher += " · revisiondojo.com"
        ms_name = MS_PAIR.get(name)
        if not ms_name and not is_rv:
            # mock pairing by pattern
            ms_name = name.replace(".pdf", "-markscheme.pdf") if "set-" in name and "markscheme" not in name else None
            if ms_name and "paper-1" in name:
                ms_name = name.replace("-set-", "-markscheme-set-")
            if ms_name and ("paper-2" in name or "paper-3" in name):
                ms_name = name.replace("-set-", "-markscheme-set-")
        ms_text = ""
        if ms_name and os.path.exists(os.path.join(TEXTDIR, ms_name[:-4] + ".txt")):
            ms_text = read_txt(ms_name[:-4] + ".txt")
        elif is_rv:
            ms_text = text  # solutions embedded in same PDF
            ms_name = name
        # parse
        if paper == "1":
            parsed = parse_p1(work)
        elif is_rv and paper == "2":
            parsed = parse_rv_p2(text)
        elif paper in ("2", "3"):
            blocks = split_blocks(work, paper)
            parsed = []
            for q_no, block in blocks:
                stem, parts, inter = scan_parts(block)
                parsed.append((q_no, stem, parts, inter))
        else:
            parsed = []
        qcount = len(parsed)
        paper_rec = {
            "filename": name, "subject": "Economics", "course": course, "era": "eco-2022",
            "session_targeted": sess, "tz": None, "paper": paper,
            "url": e.get("fetch_url") or e["url"], "bytes": e.get("bytes"), "sha256": e.get("sha256"),
            "role": "paper", "paired_with": ms_name, "pages": e.get("pages"),
            "header_verbatim": label, "predicted_set": set_id,
            "publisher": publisher, "questions_parsed": qcount,
            "parent": e["parent"],
        }
        papers_out.append(paper_rec)
        for q_no, stem, parts, inter in parsed:
            flags = ["predicted_not_past_paper", "ao_guess_unverified", "difficulty_guess_unverified", "topic_guess_keyword"]
            if set_id == "MOCK1" and paper == "1": pass
            if is_rv: flags.append("rv_printed_from_account")
            if any("rv_labels" in str(x) for x in inter): flags.append("labels_inferred_from_solutions_sequence")
            if inter and not is_rv:
                continuation = "\n\n".join(x for x in inter if x.strip())
                stem = (stem + "\n\n[stimulus continuation: " + continuation + "]").strip()
            # verdict
            total = sum(p["marks"] or 0 for p in parts)
            verdict, reason = "aligned", "fits eco-2022 tree and paper format"
            stated = {"1": 25, "2": 40, "3": 30}.get(paper)
            if set_id == "M25PRED" and paper == "3":
                verdict, reason = "partial", "content fits 2022 topics but source is pre-2022 P3 format (30 marks, single question, 1h15) not 2022 P3 (60 marks, 2 compulsory questions)"
            elif set_id == "M25PRED" and paper == "1" and course == "SL" and q_no == "3":
                verdict, reason = "partial", "content fits 2022 but part (b) printed [10 marks] instead of [15]; question totals 20 not stated 25"
            elif is_rv and paper == "2":
                verdict, reason = "partial", "content and mark pattern fit 2022 P2 (40m a-g) but questions carry no printed subpart labels in paper pages (recoverable only from embedded solutions) and source instructs 'answer both' unlike IB P2"
            elif stated and total != stated:
                verdict, reason = "partial", f"content fits 2022 but parts sum to {total} not stated paper total {stated}"
            elif set_id == "M25PRED" and paper == "2":
                reason = "fits eco-2022 P2 format (40m, a(i,ii)=4 b=5 c-f=4ea g=15); source paper contains a single candidate question"
            # topic tagging per part
            rec_codes = []
            out_parts = []
            for p in parts:
                codes, conf, hl = tag_text(p["text"], course, paper)

                for c in codes:
                    if c not in rec_codes: rec_codes.append(c)
                cmd = command_term(p["text"])
                if not cmd and "to what extent" in p["text"].lower(): cmd = "Discuss"
                out_parts.append({
                    "label": p["label"], "text": p["text"], "marks": p["marks"],
                    "command_term": cmd, "topic_codes": codes, "topic_confidence": conf,
                    "ao_guess": ao_of(cmd, p["marks"]), "ao_is_guess": True,
                    "difficulty_guess": ({"easy": "core", "medium": "hard", "hard": "enrichment"}.get((p.get("rv_difficulty") or "").lower(), difficulty(cmd, p["marks"], len(codes)))),
                    "hl_extension_guess": bool(hl), "diagram": diagram_of(p["text"]),
                })
            if not rec_codes:
                verdict, reason = "not-aligned", "no eco-2022 (1.1-4.12) topic match by keyword rules; excluded from questions.jsonl"
                not_emitted.append({"paper_file": name, "q_no": q_no, "reason": reason, "parts_sample": [p["text"][:120] for p in parts]})
                continue
            # dedup hash
            htxt = norm(stem + " " + " ".join(p["text"] for p in parts)).lower()
            h = hashlib.sha256(htxt.encode()).hexdigest()[:16]
            dup_flags = []
            if h in seen_hashes: dup_flags.append(f"duplicate_within_predicted:{seen_hashes[h]}")
            else: seen_hashes[h] = f"{name} Q{q_no}"
            if h in past_hashes: dup_flags.append(f"duplicate_vs_pastpaper:{past_hashes[h]}")
            # markscheme excerpts
            ms_parts = {}
            for p in out_parts:
                ex = ms_excerpt(ms_text, q_no, p["label"], p["text"]) if ms_text else ""
                if ex: ms_parts[p["label"]] = ex
            if is_rv and paper == "2":
                for lab_, ex_ in RV_MS_MAP.items():
                    if lab_[0] == q_no and ex_: ms_parts[lab_[1]] = ex_
            if ms_text and len(ms_parts) < len(out_parts):
                flags.append("markscheme_excerpt_partial")
            if not ms_text: flags.append("missing_markscheme")
            if "markscheme" not in " ".join(flags) and not ms_text: flags.append("missing_markscheme")
            rid = f"PRED-ECON-{set_id}-{course}-P{paper}-Q{q_no}"
            rec = {
                "id": rid, "subject": "Economics", "course": course, "era": "eco-2022",
                "session": sess, "tz": None, "paper": paper, "q_no": q_no,
                "stem_text": strip_boiler(stem),
                "parts": out_parts, "total_marks": total,
                "topic_codes": rec_codes,
                "topic_confidence": "high" if all(p["topic_confidence"] == "high" for p in out_parts) else ("med" if any(p["topic_confidence"] == "med" for p in out_parts) else "low"),
                "difficulty_guess": "enrichment" if any(p["difficulty_guess"] == "enrichment" for p in out_parts) else ("hard" if any(p["difficulty_guess"] == "hard" for p in out_parts) else "core"),
                "verdict": verdict, "verdict_reason": reason,
                "predicted_set": set_id,
                "markscheme": {"source_file": ms_name, "parts": ms_parts},
                "assets": [],
                "source": {"type": "predicted", "publisher": publisher, "label": label,
                           "paper_file": f"data/corpus/predicted-economics/papers/{name}",
                           "paper_url": e.get("fetch_url") or e["url"],
                           "ms_file": (f"data/corpus/predicted-economics/{'papers' if ms_name == name else 'markschemes'}/{ms_name}" if ms_name else None),
                           "ms_url": (by_name[ms_name]["url"] if ms_name in by_name else None)},
                "stem_hash": h,
                "review_flags": flags + dup_flags,
            }
            records.append(rec)
    # papers.json also lists markscheme files
    for e in fetch:
        if e["role"] == "markscheme":
            pp, cc = paper_meta(e["name"])
            papers_out.append({"filename": e["name"], "subject": "Economics", "course": cc, "era": "eco-2022",
                               "session_targeted": classify_file(e["name"])[1], "tz": None, "paper": pp,
                               "url": e.get("fetch_url") or e["url"], "bytes": e.get("bytes"), "sha256": e.get("sha256"),
                               "role": "markscheme", "paired_with": None, "pages": e.get("pages"),
                               "header_verbatim": header_label(read_txt(e["name"][:-4] + ".txt")),
                               "predicted_set": classify_file(e["name"])[0],
                               "publisher": header_label(read_txt(e["name"][:-4] + ".txt")) + " · revisiondojo.com",
                               "parent": e["parent"]})
    os.makedirs(OUTDIR, exist_ok=True)
    with open(os.path.join(OUTDIR, "questions.jsonl"), "w") as f:
        for r in records: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(OUTDIR, "papers.json"), "w") as f:
        json.dump({"papers": papers_out, "count": len(papers_out)}, f, indent=1, ensure_ascii=False)
    with open(os.path.join(CORPUS, "extract_report.json"), "w") as f:
        json.dump({"records": len(records), "not_emitted": not_emitted}, f, indent=1, ensure_ascii=False)
    print(f"records={len(records)} papers={len(papers_out)} not_emitted={len(not_emitted)}")
    print("verdicts", Counter(r["verdict"] for r in records))
    print("by set/paper", Counter((r["predicted_set"], r["paper"]) for r in records))
    print("topics", Counter(c for r in records for c in r["topic_codes"]))

if __name__ == "__main__":
    main()
