#!/usr/bin/env python3
"""Extract + segment IB Maths AA/AI papers (maths-2021 era) -> questions.jsonl.

Pipeline (per SCHEMA.md):
  paper PDF --PyMuPDF (preferred) or pdftotext (fallback)--> plain text
  text --question-number segmentation--> stem + (a)(i)/(ii) parts,
        [N] / [N marks] marks, [Maximum mark: N], IB command terms
  markscheme PDF --same text extraction--> per-question/per-part blobs
        aligned by question number -> parts
  keyword tagging --> topic_codes from syllabus-map/maths-sciences-cs.md S3
        ONLY. Subcodes (SL x.y / AHL x.y) are emitted only where the map
        names that subtopic (see NAMED rules below); otherwise a
        topic-level code (SL x / AHL x) + `subtopic_unspecified` flag is
        used instead of inventing a subnumber. AA and AI keyword trees
        differ (map S3, AI paragraph) - AI-specific terms (Voronoi,
        Spearman, trapezoidal, Markov, Poisson, graph theory, ODE/Euler)
        are routed by an AI-only rule set.
  difficulty_guess: heuristic on (total_marks, n_parts, command) - a GUESS.

Maths notation degrades in plain text (fractions, roots, integrals...).
Raw extracted text is kept faithfully; notation-heavy parts are flagged
`notation_heavy`, diagram/graph references flagged `stem_includes_diagram`;
no silent LaTeX conversion is attempted.

Usage:
  python3 extract_segment.py                 # all papers in papers.json
  python3 extract_segment.py --sessions 2026-05
  python3 extract_segment.py --papers data/corpus/maths/2026-05/MATHS-AA-SL-TZ1-P1.pdf
  python3 extract_segment.py --append        # merge into existing questions.jsonl by id
Output: data/mapping/maths/questions.jsonl (one JSON object per question)
        data/mapping/maths/papers.json is read (not modified) for pairing/URLs.
"""
import argparse, json, re, shutil, subprocess, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data" / "corpus" / "maths"
MAPPING = ROOT / "data" / "mapping" / "maths"
PAPERS_JSON = MAPPING / "papers.json"
QUESTIONS = MAPPING / "questions.jsonl"
ERA = "maths-2021"  # syllabus-map: AA/AI first assessment May 2021, live to Nov 2028

# ---------------------------------------------------------------- text extract
def extract_text(pdf: Path) -> tuple[str, str]:
    """Return (text, method). PyMuPDF first (present in system python3,
    PyMuPDF 1.28.2 checked 2026-12-09; the ~/ib-resource-scraping/.venv has
    neither fitz nor pymupdf), else pdftotext -layout, else fail."""
    try:
        import pymupdf  # PyMuPDF >=1.24 (fitz alias deprecated)
        doc = pymupdf.open(pdf)
        text = "\n".join(page.get_text() for page in doc)
        return text, f"PyMuPDF {pymupdf.__version__}"
    except ImportError:
        pass
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                             capture_output=True, text=True, timeout=180)
        if out.returncode == 0 and out.stdout.strip():
            ver = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True).stderr.strip().splitlines()[0]
            return out.stdout, f"pdftotext ({ver})"
    raise RuntimeError(f"no PyMuPDF and no usable pdftotext for {pdf}")


# ---------------------------------------------------------------- segmentation
# Question headers: a line beginning with "1." / "12." at start of line,
# not a decimal (digit-dot-digit) and not a part label.
QHEAD = re.compile(r"^(\d{1,2})\.\s+(?=\S)", re.M)
# Part labels sit at line starts in IB PDFs: (a)...(g) top-level, (i)...(viii) subparts.
# Line-start anchoring avoids splitting on inline maths/references like f(x) or
# "the value from part (c)(ii)" inside a part's text.
PART = re.compile(r"(?:^|\n)[ \t]*\(([a-g]|i{1,3}v?i{0,3}|iv|vi{0,3})\)[ \t]*(?=\s|$)")
ROMAN = {"i", "ii", "iii", "iv", "v", "vi", "vii", "viii"}
INLINE_SUB = re.compile(r"^\s*\((i{1,3}v?i{0,3}|iv|vi{0,3})\)[ \t]*")
MARKS_BRACKET = re.compile(r"\[\s*(\d{1,2})\s*(?:marks?)?\s*\]")
MAXMARK = re.compile(r"\[\s*Maximum\s+marks?\s*:\s*(\d{1,3})\s*\]", re.I)
# IB command verbs (maths papers)
COMMANDS = ["Show that", "Prove that", "Hence find", "Hence", "Find", "Calculate",
            "Determine", "Evaluate", "Solve", "Prove", "Justify", "Show", "Sketch",
            "Draw", "Plot", "State", "Write", "Expand", "Factorise", "Factorize",
            "Simplify", "Differentiate", "Integrate", "Estimate", "Predict",
            "Comment", "Explain", "Describe", "Identify", "List", "Give", "Use",
            "Verify", "Consider", "Let", "Deduce", "Obtain", "Express", "Convert"]


FURNITURE = [
    re.compile(r"^[\s–-]*\d{1,3}[\s–-]*$"),                       # page numbers
    re.compile(r"^\d{4}\s*[–—-]\s*\d{4}M?\s*$"),                  # session numbers
    re.compile(r"^\d{2}[A-Z]{2}\d{2,3}\s*$"),                     # page codes e.g. 12EP02
    re.compile(r"^Turn over\.?$", re.I),
    re.compile(r"^\(?Question \d+ continued\)?\.?$", re.I),
    re.compile(r"^Please do not write on this page\.?$", re.I),
    re.compile(r"^Answers written on this page.*$", re.I),
    re.compile(r"^will not be marked\.?$", re.I),
    re.compile(r"^Blank page\.?$", re.I),
]


def clean(s: str) -> str:
    s = s.replace("\u00ad", "")
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", s)  # C0 controls (font icons in PDFs)
    s = re.sub(r"\(This question continues[^)]*\)", "", s)
    s = re.sub(r"continued…", "", s)
    out = []
    for line in s.splitlines():
        stripped = line.strip()
        if any(p.match(stripped) for p in FURNITURE):
            continue
        non_space = [c for c in stripped if not c.isspace()]
        if non_space and sum(c in "�□■●○" for c in non_space) > 0.7 * len(non_space):
            continue  # dotted answer-box filler lines
        out.append(line)
    s = "\n".join(out)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def find_question_heads(text: str):
    """Best chain of consecutive Q1..Qn runs. Runs are stitched when a
    stray numbered line inside a question breaks consecutiveness (seen in
    Nov2025 TZ3 P1 papers: an in-question '1.' between Q9 and Q10 would
    otherwise drop Q10-Q11). Longest chain wins; tie -> last in document.
    Robust against short numbered runs in instructions/preambles."""
    heads = [m for m in QHEAD.finditer(text)]
    # IB maths questions carry '[Maximum mark: N]' right after the number.
    # Spurious in-question number lines (e.g. a fraction fragment '1.' at a
    # line start inside Q1 of 2023-05 AA HL TZ1 P3) lack it — prefer
    # annotated heads when at least two exist.
    annotated = [m for m in heads if MAXMARK.search(text[m.end():m.end() + 120])]
    if len(annotated) >= 2:
        heads = annotated
    runs, cur = [], []
    for m in heads:
        n = int(m.group(1))
        if cur and n == int(cur[-1].group(1)) + 1:
            cur.append(m)
        else:
            if cur:
                runs.append(cur)
            cur = [m]
    if cur:
        runs.append(cur)
    return _best_chain(runs, allow_gap=False)


def _best_chain(runs, allow_gap=False):
    """Stitch consecutive runs into chains; longest chain wins (tie -> last).
    allow_gap (markscheme heads, where a head in an unrecognised format may
    be missing): a run may also extend a chain it follows with a numbering
    gap. Stray preamble candidates form short chains and lose to the real
    question chain, which is long (or, for P3, equally long but later)."""
    if not runs:
        return []
    chains = []
    for run in runs:
        first = int(run[0].group(1))
        for chain in reversed(chains):
            last = int(chain[-1].group(1))
            if last + 1 == first or (allow_gap and first > last):
                chain.extend(run)
                break
        else:
            chains.append(list(run))
    best_len = max(len(c) for c in chains)
    return [c for c in chains if len(c) == best_len][-1]  # last on tie


# Markscheme heads differ from paper heads: '2.' or bare '2' on its own line,
# followed by '(a)' or 'METHOD 1' (single-part questions have no (a) label).
# The (a)/METHOD lookahead excludes preamble section numbers ('1\\nGeneral')
# and worked-example tables ('1.\\n8 2 ...').
MSHEAD = re.compile(r"(?:^|\n)[ \t]*Q?(\d{1,2})(?:\.|\))?[ \t]*\s*(?=\([a-g]\)|\((i{1,3}|iv|v)\)|METHOD \d|Note:|Function)")


def find_ms_heads(text: str):
    """MSHEAD candidates -> best chain (see _best_chain)."""
    cands = list(MSHEAD.finditer(text))
    runs, cur = [], []
    for m in cands:
        n = int(m.group(1))
        if cur and n == int(cur[-1].group(1)) + 1:
            cur.append(m)
        else:
            if cur:
                runs.append(cur)
            cur = [m]
    if cur:
        runs.append(cur)
    return _best_chain(runs, allow_gap=True)


def command_term(text: str):
    t = text.strip()
    for c in COMMANDS:
        if re.match(re.escape(c) + r"\b", t, re.I):
            return c
    return None


def part_marks(text: str):
    """Last [N] / [N marks] in the part text is its mark allocation."""
    ms = MARKS_BRACKET.findall(text)
    return int(ms[-1]) if ms else None


def split_parts(body: str):
    """Split question body -> (stem, [(label, text), ...]) with nested
    subparts combined as e.g. 'a(i)', 'b(ii)'. A letter part whose text
    begins with a roman label (paper layout '(a)(i) ...') or is followed
    by line-start roman labels becomes combined subparts; any lead text
    before the first roman (e.g. '(b) Write down the (i) ...') is prepended
    to the first subpart. Inline '(c)(ii)' references mid-line are not split."""
    hits = list(PART.finditer(body))
    if not hits:
        return body.strip(), []
    stem = body[:hits[0].start()].strip()
    raw = []  # (label, text)
    for i, h in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else len(body)
        raw.append((h.group(1), body[h.end():end].strip()))
    parts = []
    cur_letter = None
    for label, text in raw:
        if label in ROMAN:
            if cur_letter is None:
                parts.append((label, text))
                continue
            # convert a pending standalone letter part into subparts
            if parts and parts[-1][0] == cur_letter:
                lead = parts.pop()[1]
                text = (lead + " " + text).strip() if lead else text
            parts.append((f"{cur_letter}({label})", text))
        else:
            # letter part; may start with an inline roman sublabel "(a)(i) ..."
            m = INLINE_SUB.match(text)
            if m:
                cur_letter = label
                parts.append((f"{label}({m.group(1)})", text[m.end():].strip()))
            else:
                cur_letter = label
                parts.append((label, text))
    return stem, parts


def _strip_controls(text: str) -> str:
    # PyMuPDF emits C0 controls (e.g. \x07 font icons) before some part
    # labels/commands; strip before any parsing so line-start label and
    # command-term detection are not defeated. Raw maths glyphs are kept.
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)


def segment_questions(text: str):
    """Return list of (q_no str, stem, [(label, text, marks|None)], total|None, flags)."""
    text = _strip_controls(text)
    heads = find_question_heads(text)
    questions = []
    for idx, m in enumerate(heads):
        q_no = m.group(1)
        start = m.end()
        end = heads[idx + 1].start() if idx + 1 < len(heads) else len(text)
        body = text[start:end]
        # Cut trailing boilerplate on last question (end-of-paper notices)
        for boiler in ("\nEnd of paper", "\nEND OF PAPER"):
            pos = body.find(boiler)
            if pos > 0:
                body = body[:pos]
        pos = body.find("\nPlease do not write on this page")
        if pos > 0 and not PART.search(body[pos:]):
            body = body[:pos]
        maxm = MAXMARK.search(body)
        body = MAXMARK.sub("", body, count=1)  # keep total, drop annotation from stem/part text
        stem, raw_parts = split_parts(body)
        parts = []
        for label, ptext in raw_parts:
            marks = part_marks(ptext)
            ptext_clean = MARKS_BRACKET.sub(lambda mm: f"[{mm.group(1)}]", ptext) if marks else ptext
            parts.append({"label": label, "text": clean(ptext_clean),
                          "marks": marks, "command_term": command_term(ptext_clean)})
        if not raw_parts:
            marks = part_marks(body)
            parts = [{"label": "", "text": clean(body), "marks": marks,
                      "command_term": command_term(body)}]
            stem = clean(body)
        total = int(maxm.group(1)) if maxm else (
            sum(p["marks"] for p in parts if p["marks"] is not None) or None)
        questions.append({"q_no": q_no, "stem_text": clean(stem), "parts": parts,
                          "total_marks": total})
    return questions


# ---------------------------------------------------------------- markscheme
def segment_markscheme(text: str):
    """Return {q_no: {part_label: blob}} rough-split by question/part labels."""
    text = _strip_controls(text)
    seq = find_ms_heads(text)
    out = {}
    for idx, m in enumerate(seq):
        start = m.end()
        end = seq[idx + 1].start() if idx + 1 < len(seq) else len(text)
        body = text[start:end]
        _, raw_parts = split_parts(body)
        d = {}
        if raw_parts:
            for label, ptext in raw_parts:
                d[label] = clean(ptext)[:800]
        else:
            d[""] = clean(body)[:800]
        out[m.group(1)] = d
    return out


# ---------------------------------------------------------------- tagging
# Each rule: (regex, code_template, confidence) ; code_template: "SL 1.2" literal,
# or "{LV} 4" topic-level, or "{LV} 5" where LV = SL if course SL else AHL.
# Rules evaluated in order; first matches collected (max 3 codes).
AA_NAMED = [
    (r"standard form|scientific notation", "SL 1.1", "high"),
    (r"arithmetic (sequence|series|progression)", "SL 1.2", "high"),
    (r"geometric (sequence|series|progression)(?!.*(infinite|sum to infinity|indefinitely))", "SL 1.3", "high"),
    (r"(infinite|sum to infinity).{0,40}geometric|geometric.{0,40}(infinite|sum to infinity)", "SL 1.8", "high"),
    (r"(compound interest|depreciation|present value|financial|loan|amorti[sz])", "SL 1.4", "med"),
    (r"\blogarithms?\b|\blog\b|\bln\b.{0,20}(=|solve|equation)", "SL 1.7", "med"),
    (r"binomial (theorem|expansion|coefficient)", "SL 1.9", "high"),
    (r"partial fractions", "AHL 1.11", "high"),
    (r"complex number|imaginary|argand|modulus.{0,20}argument|argument.{0,20}complex", "AHL 1.12", "med"),
    (r"mathematical induction|prove by induction", "AHL 1.15", "high"),
    (r"(permutation|combination)s?\b.{0,30}(count|number of|ways)|counting principles|pigeonhole", "AHL 1.10", "med"),
    (r"straight line|gradient.{0,30}(line|parallel|perpendicular)|equation of (the )?line", "SL 2.1", "med"),
    (r"(transform|translat|reflect|stretch).{0,40}(function|graph|curve)", "SL 2.11", "med"),
    (r"polynomial|factor theorem|remainder theorem|cubic equation", "AHL 2.12", "med"),
    (r"modulus function|\|f\(|absolute value.{0,30}(graph|function|sketch)", "AHL 2.16", "med"),
    (r"solve.{0,30}trigonometric|trigonometric equation", "SL 3.8", "med"),
    (r"solve[^.]{0,40}\b(sin|cos|tan)\b", "SL 3.8", "med"),
    (r"(linear )?system of (linear )?equations|simultaneous equations", "AHL 1.16", "high"),
    (r"committee|chairperson|number of (ways|selections|committees|arrangements)", "AHL 1.10", "med"),
    (r"z[\s-]?scores?", "SL 4.12", "high"),
    (r"Bayes", "AHL 4.13", "high"),
    (r"\blimits?\b.{0,30}(find|evaluate|asympt)", "SL 5.1", "med"),
    (r"(definite integral|area under|area between).{0,40}(curve|integral)", "SL 5.11", "med"),
    (r"Maclaurin", "AHL 5.19", "high"),
    (r"continuity|continuous at", "AHL 5.12", "med"),
    (r"partial fractions", "AHL 1.11", "high"),
]
AI_ONLY = [  # AI tree differs (syllabus-map S3 AI paragraph); map-named AI content
    (r"Voronoi", "{LV} 3", "med"),
    (r"perpendicular bisector", "SL 3", "med"),
    (r"Spearman|rank correlation", "SL 4", "med"),
    (r"trapezoidal rule|trapezium rule|Simpson", "SL 5", "med"),
    (r"Markov|transition matrix", "AHL 4", "med"),
    (r"Poisson", "AHL 4", "med"),
    (r"(eigenvalue|eigenvector)", "AHL 1", "med"),
    (r"graph theory|Eulerian|Hamiltonian|adjacency matrix|vertex|vertices.{0,30}edge", "AHL 3", "med"),
    (r"slope field|Euler'?s method|phase portrait|differential equation.{0,40}model", "AHL 5", "med"),
    (r"amorti[sz]", "SL 1", "med"),
    (r"hypothesis|t-test|t test|significance level", "{LV} 4", "med"),
    (r"confidence interval|chi[\s-]?squared|significance test|p[\s-]?value", "{LV} 4", "low"),
    (r"regression", "{LV} 4", "low"),
]
# Topic-level fallback (map Topics 1-5 names), weighted scoring: specific
# signals (derivative, cumulative frequency, inverse function...) outweigh
# generic words (function, data) so e.g. a differentiation question whose
# stem says "consider the function f" tags Calculus, not Functions.
TOPIC_KEYWORDS = {
    "1": [(r"sequence|series", 2), (r"exponent|logarithm|binomial", 2),
          (r"standard form", 3), (r"financial|compound interest|depreciation", 2)],
    "2": [(r"function", 1), (r"graph of|sketch", 2), (r"domain|range of", 2),
          (r"inverse function|composite function", 3), (r"asymptote", 2),
          (r"vertex|axis of symmetry|parabola|quadratic", 2)],
    "3": [(r"triangle", 2), (r"sine rule|cosine rule|area of (a |the )?triangle", 3),
          (r"vector", 2), (r"bearing", 2), (r"midpoint|distance between", 1),
          (r"radians|arc length|sector|chord", 2), (r"inscribed|circumscribed", 2),
          (r"circle", 1), (r"\btrig", 1)],
    "4": [(r"probabilit", 2), (r"random variable", 3), (r"distribution", 2),
          (r"hypothesis|t-test|significance", 3),
          (r"mean|median", 1), (r"standard deviation", 2), (r"correlation", 2),
          (r"frequency table|cumulative frequency", 3)],
    "5": [(r"derivative|differentiat", 3), (r"integrat", 3), (r"differential equation", 3), (r"tangent", 2),
          (r"stationary|optimi[sz]", 2), (r"rate of change", 2), (r"\blimit", 2),
          (r"f\s*'\s*\(|f\s*′", 2)],
}


def tag_topics(text_low: str, subject: str, course: str):
    """Return (codes, confidence, extra_flags)."""
    is_ai = subject.endswith("AI")
    is_hl = course == "HL"
    lv = "AHL" if is_hl else "SL"
    codes, confs = [], []
    def add(code, conf):
        code = code.replace("{LV}", lv)
        # An AHL-only code on an SL paper cannot be right via that rule text
        # alone (e.g. "complex" in an SL stem) -> downgrade level prefix.
        if code.startswith("AHL") and not is_hl:
            code = "SL" + code[3:]
            conf = "low"
        if code not in codes:
            codes.append(code); confs.append(conf)
    rules = (AI_ONLY if is_ai else []) + AA_NAMED
    for pat, code, conf in rules:
        if re.search(pat, text_low):
            add(code, conf)
        if len(codes) >= 3:
            break
    if not codes:
        best_topic, best_score = None, 0
        for topic_no, pats in TOPIC_KEYWORDS.items():
            score = sum(w for pat, w in pats if re.search(pat, text_low))
            if score > best_score:
                best_topic, best_score = topic_no, score
        if best_topic:
            add("{LV} " + best_topic, "med")
    else:
        # supplement with topic-level for a second topic if clearly present
        pass
    flags = []
    if not codes:
        return [], "low", ["low_conf_topic", "no_topic_match"]
    conf = "high" if all(c == "high" for c in confs) else ("med" if "med" in confs and "high" not in confs else ("med" if len(codes) == 1 else "med"))
    if any("." not in c.split()[1] for c in codes):  # topic-level code e.g. "SL 2" (no dot)
        flags.append("subtopic_unspecified")
        if conf == "high":
            conf = "med"
    if conf == "low":
        flags.append("low_conf_topic")
    return codes[:3], conf, flags


def difficulty_guess(total, parts, commands):
    # SCHEMA difficulty tiers (batch 2+): core|hard|enrichment.
    # enrichment = old 'hard' rule; core = single-concept short question
    # (old 'easy' rule widened from <=3 marks to <=5, since IB short
    # questions are typically 4-5 marks); otherwise hard (= old 'medium').
    # Batch-1 records keep easy|medium|hard and need remapping (see SUMMARY).
    if total is None:
        total = sum(p["marks"] or 0 for p in parts)
    hard_cmd = any(c and c.lower().startswith(("prove", "justify", "show")) for c in commands)
    if total >= 9 or len(parts) >= 4 or (hard_cmd and total >= 5):
        return "enrichment"
    if total <= 5 and len(parts) <= 2 and not hard_cmd:
        return "core"
    return "hard"


NOTATION_RE = re.compile(r"[\^_]|\\frac|∫|√|π|≤|≥|∞|θ|Δ|f\(x\)|\(x\)|sin|cos|tan|log|e\^")
DIAGRAM_RE = re.compile(r"\b(diagram|figure|graph|sketch|shown (below|in)|table shows|following (graph|diagram|table))\b", re.I)


def build_records(paper_entry, ms_entry, paper_path: Path, ms_path, method):
    text, _ = extract_text(paper_path)
    questions = segment_questions(text)
    flags_paper = []
    ms_by_q = {}
    if ms_path:
        try:
            ms_text, _ = extract_text(ms_path)
            ms_by_q = segment_markscheme(ms_text)
        except Exception as e:
            flags_paper.append(f"markscheme_extract_failed:{e.__class__.__name__}")
    subj, course = paper_entry["subject"], paper_entry["level"]
    paper_no = paper_entry["paper"].lstrip("P")
    tz = paper_entry["tz"] or ""
    records = []
    for q in questions:
        q_no = q["q_no"]
        all_text = q["stem_text"] + " " + " ".join(p["text"] for p in q["parts"])
        codes, conf, tflags = tag_topics(all_text.lower(), subj, course)
        flags = list(tflags)
        # strip mark annotations from part labels texts for readability? keep raw faithfully.
        ms_parts = ms_by_q.get(q_no, {})
        if not ms_path:
            flags.append("missing_markscheme")
            ms_obj = {"source_file": None, "parts": {}}
        elif q_no not in ms_by_q:
            flags.append("missing_markscheme")
            ms_obj = {"source_file": ms_path.name, "parts": {}}
        else:
            ms_obj = {"source_file": ms_entry["path"] if ms_entry else ms_path.name,
                      "parts": {p["label"]: ms_parts.get(p["label"], ms_parts.get("", ""))[:600]
                                for p in q["parts"]}}
            if any(not v for v in ms_obj["parts"].values()):
                flags.append("markscheme_part_unmatched")
        if any(NOTATION_RE.search(p["text"]) or NOTATION_RE.search(q["stem_text"]) for p in q["parts"]):
            flags.append("notation_heavy")
        if DIAGRAM_RE.search(all_text):
            flags.append("stem_includes_diagram")
        if any(p["marks"] is None for p in q["parts"]):
            flags.append("missing_part_marks")
        if q["total_marks"] is None:
            flags.append("missing_total_marks")
        total = q["total_marks"]
        if total is None:
            s = sum(p["marks"] or 0 for p in q["parts"])
            total = s if s else 0
        rid = (f"MATHS-{'AA' if subj.endswith('AA') else 'AI'}-{course}-"
               f"{paper_entry['session']}-{tz or 'TZNA'}-P{paper_no}-Q{int(q_no):02d}")
        records.append({
            "id": rid, "subject": subj, "course": course, "era": ERA,
            "session": paper_entry["session"], "tz": tz, "paper": paper_entry["paper"],
            "q_no": q_no, "stem_text": q["stem_text"], "parts": q["parts"],
            "total_marks": total, "topic_codes": codes, "topic_confidence": conf,
            "difficulty_guess": difficulty_guess(total, q["parts"], [p["command_term"] for p in q["parts"]]),
            "markscheme": ms_obj, "assets": [],
            "source": {"paper_file": paper_entry["path"], "paper_url": paper_entry.get("url", ""),
                       "ms_file": ms_entry["path"] if ms_entry else None,
                       "ms_url": ms_entry.get("url", "") if ms_entry else ""},
            "review_flags": sorted(set(flags)),
            "_extract_method": method,
        })
    return records


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", nargs="*", default=None)
    ap.add_argument("--papers", nargs="*", default=None, help="explicit PDF paths (glob not expanded)")
    ap.add_argument("--append", action="store_true", help="merge with existing questions.jsonl by id")
    ap.add_argument("--out", default=str(QUESTIONS))
    args = ap.parse_args()

    papers = json.loads(PAPERS_JSON.read_text()) if PAPERS_JSON.exists() else []
    by_path = {p["path"]: p for p in papers}
    by_key = {}
    for p in papers:
        by_key.setdefault((p["session"], p["subject"], p["level"], p["tz"], p["paper"]), {})[p["role"]] = p

    targets = []
    if args.papers:
        for fp in args.papers:
            rel = str(Path(fp))
            # accept corpus-relative or absolute
            entry = by_path.get(rel)
            if entry is None:
                for k, v in by_path.items():
                    if Path(k).name == Path(fp).name:
                        entry = v; break
            if entry is None:
                sys.exit(f"paper not in papers.json: {fp} (run download_candidates.py first)")
            targets.append(entry)
    else:
        targets = [p for p in papers if p["role"] == "paper"
                   and (not args.sessions or p["session"] in args.sessions)]
    targets.sort(key=lambda p: (p["session"], p["subject"], p["level"], p["tz"], p["paper"]))

    all_records, failures = [], []
    methods = Counter()
    for entry in targets:
        if entry["role"] != "paper":
            continue
        paper_path = ROOT / entry["path"]
        pair = by_key.get((entry["session"], entry["subject"], entry["level"], entry["tz"], entry["paper"]), {})
        ms_entry = pair.get("markscheme")
        ms_path = (ROOT / ms_entry["path"]) if ms_entry else None
        try:
            _, method = extract_text(paper_path)
            records = build_records(entry, ms_entry, paper_path, ms_path, method)
            methods[method] += len(records)
            all_records += records
            print(f"OK {entry['path']} questions={len(records)} ms={'yes' if ms_entry else 'no'}")
        except Exception as e:
            failures.append({"paper": entry["path"], "error": f"{type(e).__name__}: {e}"})
            print(f"FAIL {entry['path']}: {e}", file=sys.stderr)

    out_path = Path(args.out)
    if args.append and out_path.exists():
        existing = {}
        for line in out_path.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                existing[r["id"]] = r
        for r in all_records:
            prev = existing.get(r["id"])
            if prev:
                if prev.get("parts") == r.get("parts") and prev.get("stem_text") == r.get("stem_text"):
                    r = prev
                elif "retagged_llm" in prev.get("review_flags", []):
                    r["topic_codes"] = prev["topic_codes"]
                    r["topic_confidence"] = prev.get("topic_confidence", r["topic_confidence"])
                    if "topic_history" in prev:
                        r["topic_history"] = prev["topic_history"]
                    if "retagged_llm" not in r["review_flags"]:
                        r["review_flags"] = sorted(set(r["review_flags"] + ["retagged_llm"]))
            existing[r["id"]] = r
        records = sorted(existing.values(), key=lambda r: r["id"])
    else:
        records = sorted(all_records, key=lambda r: r["id"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"WROTE {out_path} records={len(records)} failures={len(failures)} methods={dict(methods)}")
    for fl in failures:
        print("FAILURE", fl)
    if failures:
        sys.exit(2)


if __name__ == "__main__":
    main()
