#!/usr/bin/env python3
"""Economics OLD-era (eco-2013, sessions <= 2021-11) cross-era mapping lane.

Bounded batch (recent -> older, per user request): 2021-11, 2021-05, 2020-11,
2019-11. May 2020 legitimately absent (COVID exam cancellation) - verified
against the inventory and recorded, not silently skipped.

Old (2013 guide) paper structure differs from the 2022 era:
  P1 (SL 1h30/40%, HL 1h30/30%): FOUR sections (1 Micro, 2 Macro, 3 Intl,
      4 Development), 2 essay questions each (numbered 1-8), parts (a) 10 marks
      + (b) 15 marks; candidates answer 2 questions from different sections.
  P2 (SL 1h45/40%, HL 1h45/30%): data response, 2 questions, extract+data stem,
      structured parts; candidates answer 1.
  P3 (HL only, 1h/20%): data response, 2 compulsory questions on all four
      sections incl. HL extension material - handled separately, HL-extension
      cross-era mapping only.

Mapping honesty rules (per SCHEMA + lane brief):
  - topic_codes = 2022 tree codes ONLY on clean content fit (cross_era_map
    flag on every coded record: era is eco-2013, codes are live-tree).
  - content dropped/moved in the 2022 guide -> topic_codes=[] +
    review_flags += dropped_or_moved_content + note naming the closest 2022
    subtopic and why excluded. NEVER force-fit.
  - Final topic/confidence/note per question come from a manual review pass:
    digest phase -> data/mapping/economics-old/digest.txt, human review ->
    overrides.json, build phase merges (auto keyword tags are hints only).

Topic codes only from syllabus-map/eco-bm-psych.md Economics tree via
pipeline/eco-bm-psych/taxonomy.py (read-only import; no invented codes).

Phases: download | text | digest | build
"""
import hashlib, json, os, re, shutil, subprocess, sys, time
from collections import Counter

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "pipeline", "eco-bm-psych"))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import taxonomy, ms_parse  # noqa: E402  (read-only reuse)
import structured_text as st  # noqa: E402

INV = os.path.join(ROOT, "data", "inventory", "papers.jsonl")
CORPUS = os.path.join(ROOT, "data", "corpus", "economics-old")
PAPERS_DIR = os.path.join(CORPUS, "papers"); TEXTDIR = os.path.join(CORPUS, "text"); ASSETDIR = os.path.join(CORPUS, "assets")
OUTDIR = os.path.join(ROOT, "data", "mapping", "economics-old")
BATCH = ["2021-11", "2021-05", "2020-11", "2019-11"]  # recent -> older; May2020 absent
UA = "Mozilla/5.0 (Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
ROMAN = r"(i{1,3}|iv|v|vi{1,3}|ix|x)"

# 2022-tree codes that are HL-extension heavy (per syllabus-map HL notes)
HL_CODES = {"2.11", "2.12", "3.4", "3.5", "3.6", "4.1", "4.2", "4.4", "4.5", "4.6"}

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()

def inventory_rows():
    rows = [json.loads(l) for l in open(INV)]
    econ = [r for r in rows if r.get("subject") == "Economics"]
    batch = [r for r in econ if r.get("era") == "eco-2013" and r.get("session") in BATCH]
    batch.sort(key=lambda r: (r["session"], str(r.get("paper")), r.get("level") or ""), reverse=True)
    may20 = [r for r in econ if r.get("session") == "2020-05"]
    return batch, may20, econ

def canon_name(row, role):
    lvl = (row.get("level") or "na").lower(); tz = (row.get("tz") or "NA").lower()
    return f"{row['session']}_eco_p{row.get('paper') or '0'}_{lvl}_{tz}_{role}.pdf"

# ---------------------------------------------------------------- download
def fetch(url, dest):
    tmp = dest + ".tmp"
    r = subprocess.run(["curl", "-sSL", "--fail", "-A", UA, "--max-time", "90", "-o", tmp, url],
                       capture_output=True, text=True)
    if r.returncode != 0: return (r.stderr.strip()[:200] or f"curl rc={r.returncode}")
    try:
        with open(tmp, "rb") as f: magic = f.read(5)
        if magic != b"%PDF-" or os.path.getsize(tmp) < 5000:
            os.unlink(tmp); return f"not-pdf-or-tiny magic={magic!r}"
    except FileNotFoundError: return "no-file"
    shutil.move(tmp, dest); return None

def do_download():
    os.makedirs(PAPERS_DIR, exist_ok=True)
    rows, may20, _ = inventory_rows()
    by_hash = {}; files = []; failures = []
    for fn in sorted(os.listdir(PAPERS_DIR)):
        if fn.endswith(".pdf"):
            p = os.path.join(PAPERS_DIR, fn); by_hash.setdefault(sha256(p), p)
    for row in rows:
        for role, urls in (("paper", row.get("urls") or []), ("markscheme", row.get("markscheme_urls") or [])):
            if not urls:
                if role == "markscheme":
                    failures.append({"session": row["session"], "level": row.get("level"), "tz": row.get("tz"),
                                     "paper": row.get("paper"), "role": role, "reason": "no markscheme URL in inventory"})
                continue
            dest = os.path.join(PAPERS_DIR, canon_name(row, role)); got_url = None; err = ""
            if os.path.exists(dest) and os.path.getsize(dest) > 5000:
                got_url = urls[0] + " (pre-existing)"
            else:
                for u in urls:
                    err = fetch(u, dest)
                    if err is None: got_url = u; break
                    time.sleep(0.4)
                time.sleep(0.3)
            if not got_url:
                failures.append({"session": row["session"], "level": row.get("level"), "tz": row.get("tz"),
                                 "paper": row.get("paper"), "role": role, "reason": err, "urls_tried": urls})
                continue
            h = sha256(dest)
            alias_row = {"session": row["session"], "level": row.get("level"), "tz": row.get("tz"),
                         "paper": row.get("paper"), "role": role, "url": got_url}
            if h in by_hash and os.path.abspath(by_hash[h]) != os.path.abspath(dest):
                os.unlink(dest)
                for e in files:
                    if e["sha256"] == h: e["aliases"].append(alias_row)
                continue
            by_hash[h] = dest
            files.append({"file": os.path.relpath(dest, ROOT), "filename": os.path.basename(dest),
                          "subject": "Economics", "level": row.get("level"), "course": row.get("level"),
                          "paper": str(row.get("paper")), "session": row["session"], "tz": row.get("tz") or "",
                          "role": role, "url": got_url, "urls_tried": urls, "bytes": os.path.getsize(dest),
                          "sha256": h, "aliases": [], "paired_with": None})
            print(f"OK {files[-1]['bytes']:>8d} {h[:10]} {files[-1]['filename']}")
    # pairing paper <-> markscheme by (session, paper, tz, level)
    for e in files:
        if e["role"] != "paper": continue
        best, bs = None, -1
        for m in files:
            if m["role"] != "markscheme" or m["session"] != e["session"] or m["paper"] != e["paper"]: continue
            s = 0
            if e["tz"] and m["tz"] == e["tz"]: s += 4
            elif not e["tz"]: s += 1
            if e["level"] == m["level"]: s += 3
            if s > bs: bs, best = s, m
        if best: e["paired_with"] = best["file"]; best["paired_with"] = e["file"]
    os.makedirs(OUTDIR, exist_ok=True)
    meta = {"batch": BATCH, "era": "eco-2013",
            "may_2020_inventory_rows_all_eras": len(may20),
            "may_2020_note": ("absent from local index (IB May 2020 exams cancelled, COVID)" if not may20
                              else f"present: {[(r['era'], r.get('paper')) for r in may20]}")}
    with open(os.path.join(OUTDIR, "papers.json"), "w") as f:
        json.dump({"files": files, "failures": failures, "n": len(files),
                   "inventory_rows_in_batch": len(rows), "meta": meta}, f, indent=1, ensure_ascii=False)
    print(f"\n{len(files)} unique files, {len(failures)} failures; May2020 rows in inventory: {len(may20)}")

# ---------------------------------------------------------------- text
def pdf_pages_lines(path):
    txtp = os.path.join(TEXTDIR, os.path.splitext(os.path.basename(path))[0] + ".txt")
    if os.path.exists(txtp) and os.path.getmtime(txtp) >= os.path.getmtime(path) and os.path.getsize(txtp) > 200:
        raw = open(txtp, encoding="utf-8", errors="replace").read()
    else:
        os.makedirs(TEXTDIR, exist_ok=True)
        r = subprocess.run(["pdftotext", "-layout", path, txtp], capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(txtp):
            raw = open(txtp, encoding="utf-8", errors="replace").read()
        else:
            import fitz
            doc = fitz.open(path); raw = "\f".join(p.get_text("text") for p in doc)
            open(txtp, "w").write(raw)
    return [(i + 1, pg.splitlines()) for i, pg in enumerate(raw.split("\f"))]

NOISE = [re.compile(r"^\s*[–-]\s*\d+\s*[–-](?:\s+[MN]\d{2}/.*)?\s*$"),
         re.compile(r"^\s*[MN]\d{2}/\d+/.*$"),
         re.compile(r"^\s*\d{4}\s*[–-]\s*\d{4}[A-Z]?\s*$"),
         re.compile(r"^\s*Turn over\s*$"),
         re.compile(r"^\s*(?:©|Copyright\s*©|All rights reserved\b).*$", re.I),
         re.compile(r"^\s*\(This question continues"), re.compile(r"^\s*\(Question \d+ continued"),
         re.compile(r"^\s*\d+ pages\s+©"), re.compile(r"^\s*20\w{2}-\d{4}\s*$"),
         re.compile(r"^\s*Blank page\s*$", re.I),
         re.compile(r"^\s*Please do not write on this page\.?\s*$", re.I),
         re.compile(r"^\s*Answers written on this page(?:\s+will not be marked\.?)?\s*$", re.I),
         re.compile(r"^\s*will not be marked\.?\s*$", re.I),
         re.compile(r"^\s*\d{2}[A-Z]{2}\d{2}\s*$"),
         re.compile(r"^\s*www\.brilliantlearning\.in\s*$", re.I)]
FOOTER = re.compile(r"^\s*(Disclaimer:|References:|All other texts, graphics|Content used in IB assessments)")

def clean(s):
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x07]", " ", s.replace("\u00a0", " "))
    return st.clean_structured(s)
def join(lines): return st.join_structured_lines(lines)

def flatten(pages):
    out = []; stop = False
    for pg, lines in pages:
        for l in lines:
            if FOOTER.match(l): stop = True
            if stop: continue
            if any(p.match(l) for p in NOISE): continue
            out.append((pg, l.rstrip()))
    return out

def find_mark(t):
    m = re.search(r"\[(\d{1,2})[ \t]*(?:marks?)?\][ \t]*(?:\(\d+\))?[ \t]*$", t.strip())
    return int(m.group(1)) if m else None
def strip_mark(t): return re.sub(r"[ \t]*\[\d{1,2}[ \t]*(?:marks?)?\][ \t]*(?:\(\d+\))?[ \t]*$", "", t.strip())

CMD = ["To what extent","Compare and contrast","Distinguish between","Calculate","Comment","Define","Describe",
       "Discuss","Draw","Evaluate","Examine","Explain","Identify","Justify","Label","Outline","Recommend",
       "Sketch","State","Suggest","Analyse","Analyze","Apply","Construct"]
def command_term(t):
    for ct in CMD:
        if t.lower().startswith(ct.lower()): return ct
    m = re.search(r"\b(" + "|".join(CMD) + r")\b", t[:200], re.I)
    return m.group(1) if m else None

def join_part(lines):
    """Keep aligned trailing marks out of table detection; retain all other layout lines."""
    if isinstance(lines, str): lines = lines.split("\n")
    lines = [st.clean_structured(l) if re.search(r"\[\d{1,2}[ \t]*(?:marks?)?\][ \t]*(?:\(\d+\))?[ \t]*$", l)
             else l for l in lines]
    return join(lines)

def mkpart(label, text, page=None):
    text = join_part(text)
    m0 = re.search(r"\[\d{1,2}\]", text)
    if m0: text = text[:m0.end()]
    marks = find_mark(text); text = strip_mark(text)
    text = st.clean_structured(text).strip()
    return {"label": label, "text": text, "marks": marks, "command_term": command_term(text), "page": page}

def spans(flat, marker_re):
    hits = [(m, i) for i, (pg, l) in enumerate(flat) if (m := marker_re.match(l))]
    return [(m, i, hits[k+1][1] if k+1 < len(hits) else len(flat)) for k, (m, i) in enumerate(hits)]

def sub_split(label, lines_pg):
    idx = []
    for j, (pg, l) in enumerate(lines_pg):
        m = re.match(r"^\s*\(" + ROMAN + r"\)\s*(.*)$", l)
        if m: idx.append((m, j))
    if not idx: return None
    out = []
    pre = lines_pg[:idx[0][1]]
    if join([l for _, l in pre]).strip(" ."):
        out.append(mkpart(label, [l for _, l in pre], pre[0][0] if pre else None))
    for k, (m, j) in enumerate(idx):
        end = idx[k+1][1] if k+1 < len(idx) else len(lines_pg)
        out.append(mkpart(f"{label}({m.group(1)})", [m.group(2)] + [l for _, l in lines_pg[j+1:end]], lines_pg[j][0]))
    return out

def split_parts(block, letters="abcdefgh"):
    idx = []
    for j, (pg, l) in enumerate(block):
        m = re.match(r"^\s*\(([" + letters + r"])\)\s*(?:\((" + ROMAN + r")\))?\s*(.*)$", l)
        if m: idx.append((m, j))
    parts = []
    for k, (m, j) in enumerate(idx):
        end = idx[k+1][1] if k+1 < len(idx) else len(block)
        seg = block[j:end]; letter = m.group(1); sub = m.group(2); rest = m.group(4)
        first = [(seg[0][0], rest or "")] + seg[1:]
        if sub:
            subs = sub_split(letter, [(seg[0][0], f"({sub}) " + (rest or ""))] + seg[1:]) or []
            parts.extend(subs)
        else:
            subs = sub_split(letter, first)
            parts.extend(subs if subs else [mkpart(letter, [l for _, l in first], seg[0][0])])
    return parts, idx

SECTION_BARE = re.compile(r"^\s*Section\s+([A-D])\s*$", re.I)
P1_SECTION_NAMES = {"A": "Microeconomics (old Section 1)", "B": "Macroeconomics (old Section 2)"}
P2_SECTION_NAMES = {"A": "International economics (old Section 3)", "B": "Development economics (old Section 4)"}

def fitz_lines(path):
    """PyMuPDF blocks in reading order, retaining paragraph gaps. -> [(page, line)]"""
    import fitz
    doc = fitz.open(path)
    out = []
    for i, page in enumerate(doc):
        blocks = sorted((b for b in page.get_text("blocks") if len(b) < 7 or b[6] == 0),
                        key=lambda b: (b[1], b[0]))
        heights = []
        for b in blocks:
            n = sum(bool(l.strip()) for l in b[4].splitlines())
            if n: heights.append(max(1.0, (b[3] - b[1]) / n))
        heights.sort()
        n = len(heights)
        median_height = ((heights[(n - 1) // 2] + heights[n // 2]) / 2) if n else 12.0
        previous = None  # (block bottom, last emitted text)
        stop = False
        for b in blocks:
            kept = []
            for l in b[4].splitlines():
                l = re.sub(r"[\ufffd\u2500-\u257F]+", "", l).rstrip()
                s = l.strip()
                if not s: continue
                if FOOTER.match(s):
                    stop = True
                    break
                if re.match(r"^(?:[–-]\s*\d+\s*[–-](?:\s+[MN]\d{2}/.*)?$|Turn over|\(This question continues|"
                           r"\(Question \d+ continued|www\.brilliant|\d{4}\s*[–-]\s*\d{4}|\d{2}EP\d+|"
                           r"[MN]\d{2}/|Please do not write|Answers written on this page|"
                           r"will not be marked\.?$|Blank page\s*$|©|All rights reserved\b)", s, re.I):
                    continue
                kept.append(l)
            if stop: break
            if not kept: continue
            if previous is not None:
                gap = b[1] - previous[0]
                ends_paragraph = bool(re.search(r"[.!?:][)\]}\"'’”]*$", previous[1].strip()))
                if gap > 0.45 * median_height or ends_paragraph:
                    out.append((i + 1, ""))
            out.extend((i + 1, l) for l in kept)
            previous = (b[3], kept[-1])
    return out

def last_section(flat, i, names):
    letter = None
    for pg, l in flat[:i]:
        m = SECTION_BARE.match(l)
        if m: letter = m.group(1).upper()
    if letter and letter in names: return f"Section {letter}: {names[letter]}"
    return None

def seg_p1_old(flat):
    """Old P1: Section A Micro (Q1-2) + Section B Macro (Q3-4), essays (a) [10] (b) [15]."""
    qs = []
    for m, i, end in spans(flat, re.compile(r"^\s*(\d)\.\s+\(a\)\s*(.*)$")):
        qn = int(m.group(1)); letter = "A" if qn <= 2 else "B"
        sec = last_section(flat, i, P1_SECTION_NAMES) or f"Section {letter}: {P1_SECTION_NAMES[letter]}"
        block = flat[i:end]
        # reconstruct a pure "(a) ..." first line (the Q marker consumes "N.   (a)   text")
        block = [(block[0][0], f"(a) {m.group(2)}")] + block[1:]
        parts, _ = split_parts(block)
        qs.append({"q_no": m.group(1), "section": sec, "stem_text": "", "parts": parts,
                   "pages": sorted({p for p, _ in block})})
    return qs

def seg_p2_old(flat):
    """Old P2 data response: 'N. Study the following extract...' (4 Qs: A intl, B dev; answer 1; 20 marks each)."""
    qs = []
    for m, i, end in spans(flat, re.compile(r"^\s*(\d)\.\s+(?:Read|Study|Examine)\s+(?:the\s+)?(?:following\s+)?extract")):
        block = flat[i:end]
        qn = int(m.group(1)); letter = "A" if qn <= 2 else "B"
        sec = last_section(flat, i, P2_SECTION_NAMES) or f"Section {letter}: {P2_SECTION_NAMES[letter]}"
        aidx = next((j for j, (pg, l) in enumerate(block) if re.match(r"^\s*\(a\)\s*", l)), len(block))
        stem = join([l for _, l in block[:aidx]])
        stem = re.sub(r"^\d\.[ \t]+(?:Read|Study|Examine)[ \t]+(?:the[ \t]+)?(?:following[ \t]+)?extract[s]?[ \t]+and[ \t]+"
                      r"(?:the[ \t]+)?data[ \t]+(?:below[,.]?)?[ \t]*and[ \t]+answer[ \t]+the[ \t]+questions[ \t]+that[ \t]+follow\.?[ \t]*", "", stem).strip()
        parts, _ = split_parts(block[aidx:])
        qs.append({"q_no": m.group(1), "section": sec, "stem_text": stem[:7000], "parts": parts,
                   "pages": sorted({p for p, _ in block}), "stem_pages": sorted({p for p, _ in block[:aidx]})})
    return qs

P3_LETTERS = "abcdefghijklm"
P3_QMARK = re.compile(r"^\s*([1-9])\.\s*(.*)$")
P3_PARTLINE = re.compile(r"^\(([a-m])\)\s*(.*)$")
ROMAN_SEQ = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"]

def _clean_line(l):
    l = re.sub(r"[\ufffd\u2500-\u257F]+", " ", l)
    return l.strip()

def _strip_marks(text):
    return re.sub(r"[ \t]*\[\d{1,2}[ \t]*(?:marks?)?\][ \t]*(?:\(\d+\))?[ \t]*$", "", text).strip()

def _part_marks(text):
    mm = re.search(r"\[(\d{1,2})\s*(?:marks?)?\]", text)
    return (int(mm.group(1)), _strip_marks(text)) if mm else (None, text.strip())

def _p3_subparts(text):
    """Split part text on sequential inline/bare roman markers '(i) ', '(ii) '...
    Preamble before the first marker joins the first subpart (old P3 style)."""
    chunks = [text]
    for r in ROMAN_SEQ:
        m = re.search(r"\(\s*" + r + r"\s*\)\s*", chunks[-1])
        if not m: break
        pre = chunks[-1][:m.start()]
        post = chunks[-1][m.end():]
        chunks[-1] = pre
        chunks.append(post)
    if len(chunks) > 1:
        pre = chunks[0].strip(" .,")
        if pre:
            chunks[1] = (pre + "\n\n" + chunks[1]).strip()
        chunks = chunks[1:]
    return chunks

def _clean_tail_old(txt):
    """Clean interstitial context after a P3 subpart's [marks] token; drop answer dots and blank axes."""
    txt = re.sub(r"[\ufffd.…_·•]{3,}", " ", txt)
    txt = st.clean_structured(txt).strip()
    lines = [l for l in txt.splitlines() if re.sub(r"[\s….\-–—]+", "", l)]
    txt = "\n".join(lines).strip()
    if txt and re.fullmatch(r"[\d\s.,%-]+", txt):
        return ""
    return txt

def seg_p3_old(path):
    """Old HL P3 (write-on): fitz reading order. THREE numbered data-response
    scenarios ('1.'/'2.'/'3.', answer TWO, 25 marks each). Part letters run
    (a)..(m) tracked by sequence; roman '(i)/(ii)' markers inside a part are
    subparts (verified against N21 markscheme: '(i)' after '(h)' is a part)."""
    flat = fitz_lines(path)
    qidx = []
    for i, (pg, l) in enumerate(flat):
        s = _clean_line(l)
        m = P3_QMARK.match(s)
        if m and (m.group(2) == "" or m.group(2)[:1].isupper()):
            if 1 <= int(m.group(1)) <= 9:
                qidx.append((i, m.group(1), m.group(2)))
    qs = []
    for k, (qi, qno, qrest) in enumerate(qidx):
        qend = qidx[k + 1][0] if k + 1 < len(qidx) else len(flat)
        expected = "a"
        part_lines = []  # (idx, letter, inline_rest, body_so_far_marks_present)
        for idx in range(qi + 1, qend):
            s = _clean_line(flat[idx][1])
            pm = P3_PARTLINE.match(s)
            if pm and pm.group(1) == expected:
                # '(i)' directly after a part with no marks yet = subpart of that part
                # (N19 Q2 h / M21 Q3 h pattern), not a new part (N21 Q1 i pattern has
                # marks in (h) already). Verified against N21+M21 markschemes.
                if pm.group(1) == "i" and part_lines:
                    prior = " ".join([part_lines[-1][2]] +
                                     [_clean_line(l) for _, l in flat[part_lines[-1][0] + 1:idx]])
                    if not re.search(r"\[\d", prior):
                        part_lines[-1][2] = (part_lines[-1][2] + " " + s).strip()
                        continue  # subpart consumed; expected stays 'i' (a real part (i) may follow, cf. N19 P3 Q2)
                part_lines.append([idx, pm.group(1), pm.group(2)])
                expected = P3_LETTERS[P3_LETTERS.index(expected) + 1]
        if not part_lines: continue
        intro = _strip_marks(join_part([qrest] + [_clean_line(l) for _, l in flat[qi + 1:part_lines[0][0]]]))
        stem_chunks = [intro] if intro else []
        parts = []
        for j, (pi, letter, rest) in enumerate(part_lines):
            pend = part_lines[j + 1][0] if j + 1 < len(part_lines) else qend
            body = join_part([rest] + [_clean_line(l) for _, l in flat[pi + 1:pend]])
            chunks = _p3_subparts(body)
            for r_i, ch in enumerate(chunks):
                m0 = re.search(r"\[\d{1,2}\s*(?:marks?)?\]", ch)
                if m0:
                    prompt = ch[:m0.end()]
                    tail = _clean_tail_old(ch[m0.end():])
                    if tail: stem_chunks.append(tail)
                else:
                    prompt = ch
                marks, text = _part_marks(prompt)
                lbl = letter if len(chunks) == 1 else f"{letter}({ROMAN_SEQ[r_i]})"
                parts.append({"label": lbl, "text": text, "marks": marks,
                              "command_term": command_term(text), "page": flat[pi][0]})
        stem = st.clean_structured("\n\n".join(c for c in stem_chunks if c)).strip()
        total = sum(p["marks"] or 0 for p in parts)
        if total != 25:
            parts.append({"label": "_warn", "text": f"sum of extracted marks = {total} (expected 25; "
                            "subpart marks may be embedded in diagram boxes)", "marks": None,
                          "command_term": None, "page": None})
        qs.append({"q_no": qno, "section": "data-response (HL extension, old syllabus)",
                   "stem_text": stem, "parts": parts,
                   "pages": sorted({p for p, l in flat[qi:qend] if l.strip()}),
                   "stem_pages": sorted({p for p, l in flat[qi + 1:part_lines[0][0]] if l.strip()})})
    return qs

# ---------------------------------------------------------------- tag helpers
CALC = re.compile(r"\b(calculate|compute|determine the (?:value|amount)|find the (?:value|amount))\b", re.I)

def ao_guess(part):
    ct = (part.get("command_term") or "").lower(); t = part.get("text", "")
    if ct in ("evaluate", "justify", "recommend") or "to what extent" in t.lower(): return "AO3"
    if (part.get("marks") or 0) >= 10 and ct in ("discuss", "examine", "analyse", "analyze"): return "AO3"
    if ct in ("calculate", "comment", "analyse", "analyze", "apply", "compare and contrast", "construct"): return "AO2"
    if re.search(r"\b(figure|table|data|extract|in this (?:context|country))", t, re.I): return "AO2"
    if ct in ("define", "state", "identify", "outline", "distinguish between", "describe"): return "AO1"
    return "AO2" if (part.get("marks") or 0) >= 4 else "AO1"

def difficulty_part(part):
    if (part.get("marks") or 0) >= 10: return "enrichment"
    if CALC.search(part.get("text", "")) or (part.get("marks") or 0) >= 5: return "hard"
    return "core"

def difficulty_q(parts, total):
    if any((p.get("marks") or 0) >= 10 for p in parts): return "enrichment"
    if any(CALC.search(p.get("text", "")) for p in parts) or (total or 0) >= 20: return "hard"
    return "core"

def auto_codes(q):
    """Keyword hints via taxonomy over stem+parts. HINT ONLY - human overrides decide."""
    blob = q.get("stem_text", "") + " " + " ".join(p.get("text", "") for p in q.get("parts", []))
    return taxonomy.tag_eco(blob)

ms_parse.PAGE = re.compile(r"^\s*(?:[–-]\s*\d+\s*[–-](?:\s+[MN]\d{2}/.*)?|\d{4}\s*[–-]\s*\d{4}[A-Z]?\s*$|[MN]\d{2}/\d+/.*$|\d{2}[A-Z]{2}\d{2}\s*$|Turn over\s*$)")
ms_parse.NOISE = re.compile(
    r"^\s*(?:©|Copyright\s*©|All rights reserved\b|Disclaimer:|References:|All other texts|"
    r"This markscheme is the property|candidate may be penalized|"
    r"OFR|own-figure rule|question-specific markscheme|Blank page\s*$|"
    r"Please do not write on this page|Answers written on this page|"
    r"will not be marked|www\.brilliantlearning\.in|[–-]\s*\d+\s*[–-]|[MN]\d{2}/\d+/)",
    re.I,
)

def strict_ms(parsed, q_no, label):
    m = re.match(r"^([a-m])(?:\(([ivx]+)\))?$", label or "")
    if m:
        for key in [(str(q_no), m.group(1), m.group(2)), (str(q_no), m.group(1), None)]:
            if parsed.get(key, "").strip(): return ms_parse._strip_echo(parsed[key])
        return ""
    v = parsed.get((str(q_no), None, None), "")
    return ms_parse._strip_echo(v) if v.strip() else ""

def rid_for(course, session, tz, paper, q_no):
    return f"ECON-{course}-{session}-{tz or 'TZ0'}-P{paper}-Q{str(q_no).zfill(2)}"

# ---------------------------------------------------------------- digest
def load_papers():
    man = json.load(open(os.path.join(OUTDIR, "papers.json")))
    files = [f for f in man["files"] if f["role"] == "paper"]
    files.sort(key=lambda f: (f["session"], f["paper"], f["level"]), reverse=True)
    return man, files

def segment_all(files):
    out = []
    for paper in files:
        pdf = os.path.join(ROOT, paper["file"])
        if paper["paper"] == "3":
            qs = seg_p3_old(pdf)
        elif paper["paper"] == "1":
            qs = seg_p1_old(flatten(pdf_pages_lines(pdf)))
        elif paper["paper"] == "2":
            qs = seg_p2_old(flatten(pdf_pages_lines(pdf)))
        else:
            qs = []
        out.append((paper, qs))
        print(f"{paper['session']} P{paper['paper']} {paper['level']} {paper['tz'] or '-'}: {len(qs)} questions")
    return out

def do_digest():
    man, files = load_papers()
    lines = []
    for paper, qs in segment_all(files):
        lines.append(f"\n##### {paper['session']} P{paper['paper']} {paper['level']} {paper['tz'] or 'NA'} ({paper['file']})")
        for q in qs:
            codes, conf = auto_codes(q)
            total = sum(p["marks"] or 0 for p in q["parts"])
            lines.append(f"\n=== {rid_for(paper['level'], paper['session'], paper['tz'], paper['paper'], q['q_no'])}"
                         f" [{q.get('section','')}] parts={len(q['parts'])} total_marks={total} auto={codes}/{conf}")
            if q.get("stem_text"):
                lines.append(f"  STEM: {q['stem_text'][:240]}")
            for p in q["parts"]:
                lines.append(f"  {p['label']}({p['marks']}) [{p['command_term']}] {p['text'][:200]}")
    os.makedirs(OUTDIR, exist_ok=True)
    open(os.path.join(OUTDIR, "digest.txt"), "w").write("\n".join(lines) + "\n")
    print(f"digest -> {os.path.join(OUTDIR, 'digest.txt')} ({len(lines)} lines)")

# ---------------------------------------------------------------- build
def do_build():
    man, files = load_papers()
    overrides = {}
    ov_path = os.path.join(OUTDIR, "overrides.json")
    if os.path.exists(ov_path):
        overrides = json.load(open(ov_path))
    records, failures = [], list(man.get("failures", []))
    ms_cache = {}
    for paper, qs in segment_all(files):
        ms = next((f for f in man["files"] if f["role"] == "markscheme" and f.get("paired_with") == paper["file"]), None)
        if not ms:
            ms = next((f for f in man["files"] if f["role"] == "markscheme" and f["session"] == paper["session"]
                       and f["paper"] == paper["paper"] and f["level"] == paper["level"]
                       and (f["tz"] == paper["tz"] or not f["tz"])), None)
        parsed = None
        if ms:
            if ms["file"] not in ms_cache:
                ms_cache[ms["file"]] = ms_parse.parse("\n".join(l for _, l in flatten(pdf_pages_lines(os.path.join(ROOT, ms["file"])))))
            parsed = ms_cache[ms["file"]]
        else:
            failures.append({"file": paper["file"], "reason": "no markscheme paired"})
        for q in qs:
            rid = rid_for(paper["level"], paper["session"], paper["tz"], paper["paper"], q["q_no"])
            ov = overrides.get(rid, {})
            auto, _ = auto_codes(q)
            codes = ov.get("topic_codes", auto)
            conf = ov.get("topic_confidence", "med" if auto else "low")
            cross = ov.get("cross_era", "clean" if codes else "dropped_or_moved")
            note = ov.get("note", "")
            parts_out = []
            for p in q["parts"]:
                if p.get("label", "").startswith("_warn"):
                    note = (note + " | " if note else "") + p.get("text", "")
                    continue
                pcodes, pconf = taxonomy.tag_eco(p["text"])
                p2 = dict(p); p2["topic_codes"] = pcodes; p2["topic_confidence"] = pconf
                p2["ao_guess"] = ao_guess(p); p2["difficulty_guess"] = difficulty_part(p)
                parts_out.append(p2)
            total = sum(p["marks"] or 0 for p in parts_out) or None
            flags = ["cross_era_map"] if codes else []
            if not codes: flags.append("dropped_or_moved_content")
            flags += ov.get("extra_flags", [])
            if total is None or any(p["marks"] is None for p in parts_out): flags.append("missing_marks")
            if not ms: flags.append("missing_markscheme")
            if re.search(r"\b(Figure|Table|Text\s*[A-Z0-9])\s*\d", q.get("stem_text", "")): flags.append("given_data_diagram")
            if paper["paper"] == "3": flags.append("hl_extension_paper_old")
            if conf == "low" and codes: flags.append("low_conf_topic")
            ms_parts, partial = {}, False
            if parsed:
                for p in parts_out:
                    ans = strict_ms(parsed, q["q_no"], p["label"])
                    if ans: ms_parts[p["label"]] = ans[:2000]
                    else: partial = True
                if partial: flags.append("ms_partial")
            records.append({
                "id": rid, "subject": "Economics", "course": paper["level"], "era": "eco-2013",
                "session": paper["session"], "tz": paper["tz"] or None, "paper": paper["paper"], "q_no": str(q["q_no"]),
                "old_section": q.get("section"), "stem_text": q.get("stem_text", ""), "parts": parts_out,
                "total_marks": total, "topic_codes": codes, "topic_confidence": conf,
                "difficulty_guess": ov.get("difficulty_guess", difficulty_q(parts_out, total)),
                "ao_guess": sorted({p["ao_guess"] for p in parts_out}) or ["AO1"],
                "cross_era": cross, "note": note,
                "markscheme": {"source_file": ms["file"] if ms else None, "parts": ms_parts},
                "assets": [], "source": {"paper_file": paper["file"], "paper_url": paper["url"],
                                         "ms_file": ms["file"] if ms else None, "ms_url": ms["url"] if ms else None},
                "review_flags": sorted(set(flags)), "source_pages": q.get("pages"),
            })
        print(f"{paper['session']} P{paper['paper']} {paper['level']} {paper['tz'] or '-'} q={len(qs)} ms={'Y' if ms else 'N'}")
    records.sort(key=lambda r: (r["session"], r["paper"], r["course"], r["tz"] or "", int(r["q_no"])), reverse=True)
    with open(os.path.join(OUTDIR, "questions.jsonl"), "w") as f:
        for r in records: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(records)} records -> questions.jsonl")

if __name__ == "__main__":
    phase = sys.argv[1] if len(sys.argv) > 1 else "build"
    {"download": do_download, "text": lambda: [pdf_pages_lines(os.path.join(ROOT, f["file"])) for f in json.load(open(os.path.join(OUTDIR, "papers.json")))["files"]],
     "digest": do_digest, "build": do_build}[phase]()
    sys.exit(0)
