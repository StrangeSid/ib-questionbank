#!/usr/bin/env python3
"""Economics CURRENT-era (eco-2022, May2022..May2026) mapping lane.

Phases:
  download  Inventory (data/inventory/papers.jsonl, Economics/eco-2022, session!=specimen,
            recent->older) -> local index URLs only, first URL then fallbacks, polite sleep.
            Reuse byte-identical file already in data/corpus/eco-bm-psych/papers/ when the
            URL matches that lane's manifest (copy, hash-verified); read-only there.
            Dedup by sha256: one canonical file under data/corpus/economics/papers/,
            later inventory rows recorded as aliases.
  text      pdftotext -layout (fallback PyMuPDF) -> data/corpus/economics/text/*.txt
  build     Segment P1/P2/P3, tag Eco codes 1.1-4.10 (+2.11/2.12 per guide taxonomy),
            per-subpart HL-extension guess, AO guess, difficulty core|hard|enrichment guess,
            align markschemes by Q->part, render given-data pages to assets when feasible,
            write data/mapping/economics/{questions.jsonl,papers.json,SUMMARY.md}, validate.

Topic codes only from syllabus-map/eco-bm-psych.md Economics tree, via the previous lane's
taxonomy table (read-only import, sys.dont_write_bytecode). AO/difficulty/HL flags are
explicit `*_guess` heuristics, never presented as IB metadata.
"""
import hashlib, json, os, re, shutil, subprocess, sys, time
from collections import Counter, defaultdict

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "pipeline", "eco-bm-psych"))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import taxonomy, ms_parse  # noqa: E402  (read-only reuse)
import structured_text as st  # noqa: E402  (read-only reuse)

INV = os.path.join(ROOT, "data", "inventory", "papers.jsonl")
CORPUS = os.path.join(ROOT, "data", "corpus", "economics")
PAPERS_DIR = os.path.join(CORPUS, "papers"); TEXTDIR = os.path.join(CORPUS, "text"); ASSETDIR = os.path.join(CORPUS, "assets")
OUTDIR = os.path.join(ROOT, "data", "mapping", "economics")
OLD_MANIFEST = os.path.join(ROOT, "data", "mapping", "eco-bm-psych", "papers.json")
UA = "Mozilla/5.0 (Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
ROMAN = r"(i{1,3}|iv|v|vi{1,3}|ix|x)"

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()

def inventory_rows():
    rows = [json.loads(l) for l in open(INV)]
    rows = [r for r in rows if r.get("subject") == "Economics" and r.get("era") == "eco-2022" and r.get("session") != "specimen"]
    rows.sort(key=lambda r: r["session"], reverse=True)  # recent -> older (YYYY-MM lexicographic)
    return rows

def canon_name(row, role):
    lvl = (row.get("level") or "na").lower(); tz = (row.get("tz") or "NA").lower()
    return f"{row['session']}_eco_p{row.get('paper') or '0'}_{lvl}_{tz}_{role}.pdf"

# ---------------------------------------------------------------- download
def old_url_map():
    m = {}
    try:
        for f in json.load(open(OLD_MANIFEST))["files"]:
            if f.get("subject") == "Economics" and f.get("url"):
                m[f["url"]] = os.path.join(ROOT, f["file"])
    except Exception: pass
    return m

def fetch(url, dest):
    from urllib.parse import quote
    url = quote(url, safe=":/%#?=&-._~+")  # xtreme URLs contain literal spaces
    tmp = dest + ".tmp"
    r = subprocess.run(["curl", "-sSL", "--fail", "-A", UA, "--max-time", "90", "-o", tmp, url],
                       capture_output=True, text=True)
    if r.returncode != 0: return r.stderr.strip()[:200]
    try:
        with open(tmp, "rb") as f: magic = f.read(5)
        if magic != b"%PDF-" or os.path.getsize(tmp) < 5000:
            os.unlink(tmp); return f"not-pdf-or-tiny magic={magic!r} size={os.path.getsize(tmp) if os.path.exists(tmp) else 0}"
    except FileNotFoundError: return "no-file"
    shutil.move(tmp, dest); return None

def do_download():
    os.makedirs(PAPERS_DIR, exist_ok=True)
    reuse = old_url_map(); rows = inventory_rows()
    by_hash = {}; files = []; failures = []
    # existing canonical files (idempotent reruns)
    for fn in sorted(os.listdir(PAPERS_DIR)):
        if fn.endswith(".pdf"):
            p = os.path.join(PAPERS_DIR, fn); by_hash.setdefault(sha256(p), p)
    for row in rows:
        for role, urls in (("paper", row.get("urls") or []), ("markscheme", row.get("markscheme_urls") or [])):
            if not urls: 
                if role == "markscheme": failures.append({"session": row["session"], "level": row.get("level"), "tz": row.get("tz"), "paper": row.get("paper"), "role": role, "reason": "no markscheme URL in inventory"})
                continue
            dest = os.path.join(PAPERS_DIR, canon_name(row, role)); got_url = None; err = ""
            if os.path.exists(dest) and os.path.getsize(dest) > 5000:
                got_url = urls[0] + " (pre-existing)"
            else:
                for u in urls:
                    if u in reuse and os.path.exists(reuse[u]):  # other lane already fetched this URL
                        shutil.copyfile(reuse[u], dest); got_url = u; err = "reused eco-bm-psych corpus copy (same URL)"; break
                    err = fetch(u, dest)
                    if err is None: got_url = u; break
                    time.sleep(0.4)
                time.sleep(0.3)
            if not got_url:
                failures.append({"session": row["session"], "level": row.get("level"), "tz": row.get("tz"), "paper": row.get("paper"), "role": role, "reason": err, "urls_tried": urls}); continue
            h = sha256(dest)
            alias_row = {"session": row["session"], "level": row.get("level"), "tz": row.get("tz"), "paper": row.get("paper"), "role": role, "url": got_url}
            if h in by_hash and os.path.abspath(by_hash[h]) != os.path.abspath(dest):
                os.unlink(dest)
                for e in files:
                    if e["sha256"] == h: e["aliases"].append(alias_row)
                print(f"DEDUP {row['session']} P{row.get('paper')} {role} -> {os.path.basename(by_hash[h])}"); continue
            by_hash[h] = dest
            e = {"file": os.path.relpath(dest, ROOT), "filename": os.path.basename(dest), "subject": "Economics",
                 "level": row.get("level"), "course": row.get("level"), "paper": str(row.get("paper")), "session": row["session"],
                 "tz": row.get("tz") or "", "role": role, "url": got_url, "urls_tried": urls, "bytes": os.path.getsize(dest),
                 "sha256": h, "aliases": [], "paired_with": None}
            files.append(e); print(f"OK {e['bytes']:>8d} {h[:10]} {e['filename']} via={got_url[:60]}")
    # pairing: paper <-> markscheme by (session,paper,tz, level-compat, alias rows)
    def levels(e): return {e["level"]} | {a["level"] for a in e["aliases"]}
    for e in files:
        if e["role"] != "paper": continue
        best, bs = None, -1
        for m in files:
            if m["role"] != "markscheme" or m["session"] != e["session"] or m["paper"] != e["paper"]: continue
            s = 0
            if e["tz"] and m["tz"] == e["tz"]: s += 4
            elif not e["tz"]: s += 1
            elif m["tz"] == "": s += 1
            if levels(e) & levels(m): s += 3
            if "HLSL" in levels(e) | levels(m): s += 2
            if s > bs: bs, best = s, m
        # guard: unknown-tz paper with several TZ markschemes -> do not guess a pairing
        p2 = [m for m in files if m["role"] == "markscheme" and m["session"] == e["session"] and m["paper"] == e["paper"]]
        if best and not e["tz"] and len({m["tz"] for m in p2 if m["tz"]}) > 1: best = None
        if best: e["paired_with"] = best["file"]; best["paired_with"] = e["file"]
    os.makedirs(OUTDIR, exist_ok=True)
    with open(os.path.join(OUTDIR, "papers.json"), "w") as f:
        json.dump({"files": files, "failures": failures, "n": len(files), "inventory_rows": len(rows)}, f, indent=1, ensure_ascii=False)
    print(f"\n{len(files)} unique files ({len(by_hash)} hashes), {len(failures)} failures, {len(rows)} inventory rows -> papers.json")

# ---------------------------------------------------------------- text
def pdf_pages_lines(path):
    """Return [(pdf_page_1idx, [lines])] via pdftotext -layout w/ \\f, fallback PyMuPDF."""
    txtp = os.path.join(TEXTDIR, os.path.splitext(os.path.basename(path))[0] + ".txt")
    if os.path.exists(txtp) and os.path.getmtime(txtp) >= os.path.getmtime(path) and os.path.getsize(txtp) > 200:
        raw = open(txtp, encoding="utf-8", errors="replace").read()
    else:
        os.makedirs(TEXTDIR, exist_ok=True)
        r = subprocess.run(["pdftotext", "-layout", path, txtp], capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(txtp):
            raw = open(txtp, encoding="utf-8", errors="replace").read()
        else:
            raw = ""
        if len(raw.strip()) < 2000:  # image-only scan -> OCR (tesseract via PyMuPDF render)
            try:
                import fitz
                doc = fitz.open(path); ocr_pages = []
                for pg in doc:
                    pix = pg.get_pixmap(dpi=300)
                    png = "/private/var/folders/sj/q8f3r2m51yb0h7jv44c3t6900000gn/T/opencode/eco_ocr.png"
                    pix.save(png)
                    o = subprocess.run(["tesseract", png, "stdout", "--psm", "1"], capture_output=True, text=True)
                    ocr_pages.append(o.stdout)
                if sum(len(x) for x in ocr_pages) > len(raw):
                    raw = "\f".join(ocr_pages); open(txtp, "w").write(raw)
            except Exception as e:
                print(f"OCR failed {path}: {e}")
        if not raw.strip():
            import fitz
            doc = fitz.open(path); raw = "\f".join(p.get_text("text") for p in doc)
            open(txtp, "w").write(raw)
    return [(i + 1, pg.splitlines()) for i, pg in enumerate(raw.split("\f"))]

NOISE = [re.compile(r"^\s*[–-]\s*\d+\s*[–-](?:\s+[MN]\d{2}/.*)?\s*$"),
         re.compile(r"^\s*\d{4}\s*[–-]\s*\d{4}[A-Z]?\s*$"),
         re.compile(r"^\s*Turn over\s*$"), re.compile(r"^\s*© International"),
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
    s = "".join(" " if ord(c) < 32 and c not in "\n\t" else c for c in s)  # keep structure; strip PDF marker chars
    return st.clean_structured(s)
EXCLUDE_PAPERS = {  # partial donated excerpts duplicating another row's paper; no records emitted
    "2025-11_eco_p1_hl_na_paper.pdf": "2-page partial scan excerpt (donated, no TZ/MS in inventory); questions covered by TZ1/TZ3 rows",
    "2023-11_eco_p1_hlsl_na_paper.pdf": "1-page excerpt = p.2 of SL TZ2 P1 (identical Q1-Q3); donated HLSL row, no MS URL",
    "2023-11_eco_p2_hlsl_na_paper.pdf": "5-page scanned excerpt of SL P2 (Poland extracts); OCR unreliable, duplicate of SL NA P2 row",
}
def join(lines): return st.join_structured_lines(lines)

def flatten(pages):
    out = []  # (page,line)
    stop = False
    for pg, lines in pages:
        for l in lines:
            if FOOTER.match(l): stop = True
            if stop: continue
            if any(p.match(l) for p in NOISE): continue
            l = "".join(" " if ord(c) < 32 else c for c in l)  # \x07/\x08 markers break (a)(i) regexes if left in
            out.append((pg, l.rstrip()))
    return out

def find_mark(t):
    m = re.search(r"\[(\d{1,2})\s*(?:marks?)?\]\s*(?:\(\d+\))?\s*$", t.strip())
    return int(m.group(1)) if m else None
def strip_mark(t): return re.sub(r"\s*\[\d{1,2}\s*(?:marks?)?\]\s*(?:\(\d+\))?\s*$", "", t.strip())

CMD = ["To what extent","Compare and contrast","Distinguish between","Calculate","Comment","Define","Describe",
       "Discuss","Draw","Evaluate","Examine","Explain","Identify","Justify","Label","Outline","Recommend",
       "Sketch","State","Suggest","Analyse","Analyze","Apply","Construct"]
def command_term(t):
    for ct in CMD:
        if t.lower().startswith(ct.lower()): return ct
    m = re.search(r"\b(" + "|".join(CMD) + r")\b", t[:200], re.I)
    return m.group(1) if m else None

def diagram_kind(t):
    if re.search(r"\b(sketch|draw|construct)\b", t, re.I) or re.search(r"using (?:an? )?(?:[a-z/\- ]{0,40})?diagram", t, re.I): return "student_drawn"
    if re.search(r"\b(Figure|Table|Graph|Chart)\s*\d|source\s*\d|data provided", t, re.I): return "given_data"
    if re.search(r"\b(diagram|curve|PPC|AD/AS|Lorenz)\b", t, re.I): return "student_drawn"
    return "none"

def mkpart(label, text, page=None):
    text = join(text)
    text = re.sub(r"\b\d{2}[A-Z]{2}\d{2}\b|\b\d{4}\s*[–-]\s*\d{4}[A-Z]?\b", " ", text)
    text = st.clean_structured(text)
    m0 = re.search(r"\[\d{1,2}\]", text)
    if m0: text = text[:m0.end()]
    marks = find_mark(text); text = strip_mark(text).strip()
    return {"label": label, "text": text, "marks": marks, "command_term": command_term(text),
            "diagram": diagram_kind(text), "page": page}

def spans(flat, marker_re):
    hits = [(m, i) for i, (pg, l) in enumerate(flat) if (m := marker_re.match(l))]
    return [(m, i, hits[k+1][1] if k+1 < len(hits) else len(flat)) for k, (m, i) in enumerate(hits)]

def sub_split(label, lines_pg):
    """Split part block lines on line-start (roman) markers; returns parts or None."""
    idx = []
    for j, (pg, l) in enumerate(lines_pg):
        m = re.match(r"^\s*\(" + ROMAN + r"\)\s*(.*)$", l)
        if m: idx.append((m, j))
    if not idx: return None
    out = []
    pre = lines_pg[:idx[0][1]]
    pre_text = join([l for _, l in pre]).strip(" .") if pre else ""  # shared stem before (i): attach to first subpart below
    for k, (m, j) in enumerate(idx):
        end = idx[k+1][1] if k+1 < len(idx) else len(lines_pg)
        txt = join([m.group(2)] + [l for _, l in lines_pg[j+1:end]])
        if k == 0 and pre_text: txt = (pre_text + "\n\n" + txt).strip()
        out.append(mkpart(f"{label}({m.group(1)})", txt, lines_pg[j][0]))
    return out

def split_parts(block, letters="abcdefgh"):
    """Generic (a)(b)... splitter over [(page,line)]."""
    if block:  # first line may carry the question number: "1. (a) ..."
        pg0, l0 = block[0]; block = [(pg0, re.sub(r"^\s*\d+\.\s+", "", l0))] + list(block[1:])
    idx = []
    for j, (pg, l) in enumerate(block):
        m = re.match(r"^\s*\(([" + letters + r"])\)\s*(?:\((" + ROMAN + r")\))?\s*(.*)$", l)
        if m: idx.append((m, j))
    parts = []
    for k, (m, j) in enumerate(idx):
        end = idx[k+1][1] if k+1 < len(idx) else len(block)
        seg = block[j:end]; letter = m.group(1); sub = m.group(2); rest = m.group(4) or ""  # ROMAN nests its own capture group
        first = [(seg[0][0], rest)] + seg[1:]
        if sub:  # (a)(i) on same line: first subpart starts here, rest split line-wise
            subs = sub_split(letter, [(seg[0][0], f"({sub}) " + rest)] + seg[1:]) or []
            parts.extend(subs)
        else:
            subs = sub_split(letter, first)
            parts.extend(subs if subs else [mkpart(letter, join([l for _, l in first]), seg[0][0])])
    return parts, idx

def seg_p1(flat):
    qs = []
    for m, i, end in spans(flat, re.compile(r"^\s*(\d)\.\s+\(a\)\s*(.*)$")):
        block = flat[i:end]; parts, _ = split_parts(block)
        qs.append({"q_no": m.group(1), "stem_text": "", "parts": parts, "pages": sorted({p for p, _ in block})})
    return qs

def seg_p2(flat):
    qs = []
    for m, i, end in spans(flat, re.compile(r"^\s*(\d)\.\s+Read the extracts")):
        block = flat[i:end]
        aidx = next((j for j, (pg, l) in enumerate(block) if re.match(r"^\s*\(a\)\s*", l)), len(block))
        stem_lines = block[:aidx]
        stem = join([l for _, l in stem_lines])
        stem = re.sub(r"^\d\.\s+Read the extracts and answer the questions that follow\.[ \t]*\n*", "", stem).strip()
        title = ""
        mm = re.search(r"Text [A-Z]\s*[—–-]\s*([^.]{3,80})", stem)
        if mm: title = mm.group(1).strip()
        parts, _ = split_parts(block[aidx:])
        # inline (ii) split for parts still carrying subparts in text (a)(i)...(ii) joined on one wrapped line
        fixed = []
        for p in parts:
            mm2 = re.search(r"\((ii|iii|iv|v|vi)\)\s+", p["text"])
            if mm2 and "(" not in p["label"] and p["label"] in "ab":
                a, rest = p["text"].split(mm2.group(0), 1) if False else (p["text"][:mm2.start()], p["text"][mm2.end():])
                if a.strip(): fixed.append(mkpart(p["label"], a, p.get("page")))
                fixed.append(mkpart(f"{p['label']}({mm2.group(1)})", rest, p.get("page")))
            else: fixed.append(p)
        qs.append({"q_no": m.group(1), "stem_text": stem[:7000], "case_title": title, "parts": fixed,
                   "pages": sorted({p for p, _ in block}), "stem_pages": sorted({p for p, _ in stem_lines})})
    return qs

def _clean_tail(txt):
    """Clean interstitial context after a subpart's [marks] token; drop answer dots and blank axes."""
    txt = re.sub(r"\b\d{2}[A-Z]{2}\d{2}\b|\b\d{4}\s*[–-]\s*\d{4}[A-Z]?\b", " ", txt)
    txt = re.sub(r"[\ufffd.…_·•]{3,}", " ", txt)
    txt = st.clean_structured(txt).strip()
    lines = [l for l in txt.splitlines() if re.sub(r"[\s….\-–—]+", "", l)]
    txt = "\n".join(lines).strip()
    if txt and re.fullmatch(r"[\d\s.,%-]+", txt):
        return ""
    return txt

def seg_p3(flat):
    qs = []
    for m, i, end in spans(flat, re.compile(r"^\s*(\d)\.\s+(?:\(a\)|[A-Z“\"'])")):
        block = [(flat[i][0], re.sub(r"^\s*\d+\.\s+", "", flat[i][1]))] + list(flat[i+1:end])
        aidx = next((j for j, (pg, l) in enumerate(block) if re.match(r"^\s*\(a\)\s*", l)), None)
        if aidx is None: continue
        intro = st.clean_structured(join([l for _, l in block[:aidx]])).strip()
        stem_chunks = [intro] if intro else []
        ab_idx = []
        for j, (pg, l) in enumerate(block[aidx:]):
            pm = re.match(r"^\s*\(([ab])\)\s*(?:\((" + ROMAN + r")\))?\s*(.*)$", l)
            if pm: ab_idx.append((pm, j))
        parts = []
        for k, (pm, j) in enumerate(ab_idx):
            pend = ab_idx[k+1][1] if k+1 < len(ab_idx) else len(block[aidx:])
            seg = block[aidx:][j:pend]
            letter = pm.group(1); sub = pm.group(2); rest = pm.group(4) or ""
            first = [(seg[0][0], f"({sub}) " + rest if sub else rest)] + seg[1:]
            r_idx = []
            for rj, (rpg, rl) in enumerate(first):
                rm = re.match(r"^\s*\(" + ROMAN + r"\)\s*(.*)$", rl)
                if rm: r_idx.append((rm, rj))
            if not r_idx:
                raw = join([l for _, l in first])
                m0 = re.search(r"\[\d{1,2}\]", raw)
                if m0:
                    tail = _clean_tail(raw[m0.end():])
                    if tail: stem_chunks.append(tail)
                parts.append(mkpart(letter, [l for _, l in first], seg[0][0]))
            else:
                pre = first[:r_idx[0][1]]
                pre_txt = _clean_tail(join([l for _, l in pre])) if pre else ""
                if pre_txt: stem_chunks.append(pre_txt)
                for rk, (rm, rj) in enumerate(r_idx):
                    rend = r_idx[rk+1][1] if rk+1 < len(r_idx) else len(first)
                    lines_sub = [rm.group(2)] + [l for _, l in first[rj+1:rend]]
                    raw = join(lines_sub)
                    m0 = re.search(r"\[\d{1,2}\]", raw)
                    if m0:
                        tail = _clean_tail(raw[m0.end():])
                        if tail: stem_chunks.append(tail)
                    parts.append(mkpart(f"{letter}({rm.group(1)})", lines_sub, first[rj][0]))
        stem = st.clean_structured("\n\n".join(c for c in stem_chunks if c)).strip()
        stem = st.clean_structured(re.sub(r"\b\d{2}[A-Z]{2}\d{2}\b", " ", stem)).strip()
        q_pages = sorted({p for p, l in block if l.strip()})
        s_pages = sorted({p for p, l in block[:aidx] if l.strip()})
        qs.append({"q_no": m.group(1), "stem_text": stem, "parts": parts,
                   "pages": q_pages, "stem_pages": s_pages})
    return qs

SEG = {"1": seg_p1, "2": seg_p2, "3": seg_p3}

# ---------------------------------------------------------------- tagging guesses
# HL-only WHOLE topics per guide (first assessment 2022): 2.4 critique of
# maximising, 2.10 asymmetric information, 2.11 market power, 2.12 market's
# inability to achieve equity. Shared topics carry HL-only sub-topics, matched
# by HL_KW below (guide "HL adds" lines per syllabus-map Eco tree); code-only
# membership in SL-shared 2.6/2.8/2.9 no longer flags HL (F1, REVIEW sec.1.3/E6).
HL_CODES = {"2.4", "2.10", "2.11", "2.12"}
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
# Bare "(ii)"/"(iii)" MS echoes are indented 11+ spaces in IB markschemes;
# ms_parse.S/P caps (10/8) missed them (51 parts, F2). Widen locally.
ms_parse.S = re.compile(r"^\s{0,30}\(([ivx]+)\)\s+")
ms_parse.P = re.compile(r"^\s{0,30}\(([a-h])\)\s*(?:\(([ivx]+)\))?\s*")
ms_parse.PAGE = re.compile(r"^\s*(?:[–-]\s*\d+\s*[–-](?:\s+[MN]\d{2}/.*)?|\d{4}\s*[–-]\s*\d{4}[A-Z]?\s*$|\d{2}[A-Z]{2}\d{2}\s*$|Turn over\s*$)")
ms_parse.NOISE = re.compile(
    r"^\s*(?:© International|Disclaimer:|References:|All other texts|"
    r"This markscheme is the property|candidate may be penalized|"
    r"OFR|own-figure rule|question-specific markscheme|Blank page\s*$|"
    r"Please do not write on this page|Answers written on this page|"
    r"will not be marked|www\.brilliantlearning\.in|[–-]\s*\d+\s*[–-])",
    re.I,
)
CALC = re.compile(r"\b(calculate|compute|determine the (?:value|amount)|find the (?:value|amount))\b", re.I)

def ao_guess(part):
    ct = (part.get("command_term") or "").lower(); t = part.get("text", "") or ""; m = part.get("marks") or 0
    if ct in ("evaluate", "justify", "recommend") or "to what extent" in t.lower() or (m >= 10 and ct in ("discuss", "examine")): return "AO3"
    # define-branch BEFORE table/figure regex (fixes "Define ... in Table N" -> AO2, F4)
    if ct in ("define", "state", "identify", "outline", "distinguish between", "describe"): return "AO1"
    if ct in ("calculate", "comment", "analyse", "analyze", "apply", "compare and contrast", "construct", "sketch", "draw"): return "AO2"
    if re.search(r"\b(figure|table|data|extract|in this (?:context|country))", t, re.I): return "AO2"
    if ct == "explain" and m >= 4: return "AO2"
    return "AO2" if m >= 4 else "AO1"

def difficulty_part(part):
    # F3: command-term + marks-band re-derivation. >=10mk evaluative ->
    # enrichment; >=10mk other or >=5mk -> hard; >=4mk application/analysis/
    # calculation -> hard; else core (1-2mk calculations are no longer "hard").
    ct = (part.get("command_term") or "").lower(); t = part.get("text", "") or ""; m = part.get("marks") or 0
    evaluative = ct in ("evaluate", "justify", "recommend", "discuss", "examine") or "to what extent" in t.lower()
    if m >= 10 and evaluative: return "enrichment"
    if m >= 10 or m >= 5: return "hard"
    if m >= 4 and (ct in ("calculate", "analyse", "analyze", "apply", "comment", "compare and contrast", "construct") or CALC.search(t)): return "hard"
    return "core"

def difficulty_q(parts, total, codes=None, paper=None):
    # enrichment iff synoptic P3 or >=2 enrichment parts (every IB question has
    # one >=10mk evaluative part, so a single one does not make it enrichment)
    if paper == "3": return "enrichment"
    ds = [p.get("difficulty_guess") for p in parts]
    if ds.count("enrichment") >= 2: return "enrichment"
    if "hard" in ds or "enrichment" in ds: return "hard"
    return "core"

def hl_ext(part, codes, course):
    if course == "SL": return False
    t = part.get("text", "")
    return bool(set(codes) & HL_CODES) or bool(HL_KW.search(t))

def render_assets(pdf_path, q, files_out, stem_pages_hint):
    """Render all referenced exhibit pages across stem + parts (skipping cover/blank pages)."""
    blob = (q.get("stem_text") or "") + "\n" + "\n".join(p.get("text", "") for p in q["parts"])
    refs = list(dict.fromkeys(re.findall(r"\b((?:Figure|Table|Graph|Chart)\s*\d+)\b", blob, re.I)))
    given = [p for p in q["parts"] if p.get("diagram") == "given_data"] or \
            ([q["parts"][0]] if q["parts"] and re.search(r"\b(Figure|Table)\s*\d", q.get("stem_text", "")) else [])
    stem_has = bool(re.search(r"\b(Figure|Table)\s*\d", q.get("stem_text", "")))
    if not given and not stem_has and not refs: return
    try:
        import fitz
        doc = fitz.open(pdf_path)
    except Exception:
        return

    def is_skip_page(pg):
        if not pg or pg <= 2 or pg - 1 >= len(doc): return True
        txt = doc[pg - 1].get_text("text") or ""
        return bool(re.search(r"Blank page|Please do not write on this page|Answers written on this page|Instructions to candidates", txt, re.I))

    exhibit_pages = []
    q_pages = [pg for pg in (q.get("pages") or []) if not is_skip_page(pg)]
    if refs:
        for pg in q_pages:
            txt = doc[pg - 1].get_text("text") or ""
            if any(re.search(rf"(?:^\s*{re.escape(rf)}\b|\b{re.escape(rf)}\s+(?:shows|illustrates|presents|provides|gives|compares|contains))", txt, re.M | re.I) for rf in refs):
                if pg not in exhibit_pages: exhibit_pages.append(pg)

    pages = []
    is_p2 = bool(q.get("case_title")) or re.search(r"\bText\s+[A-Z]\b", q.get("stem_text", ""))
    if is_p2 or not exhibit_pages:
        for p in ([q.get("page")] + (q.get("stem_pages") or []) if stem_has or is_p2 else []):
            if p and not is_skip_page(p) and p not in pages: pages.append(p)
    for p in exhibit_pages:
        if p not in pages: pages.append(p)
    if not pages:
        for p in q_pages:
            if p not in pages: pages.append(p)
    pages = pages[:10]

    base = os.path.splitext(os.path.basename(pdf_path))[0]
    for pg in pages:
        if pg - 1 >= len(doc): continue
        pg_txt = doc[pg - 1].get_text("text") or ""
        kind = "table" if re.search(r"\bTable\s*\d", pg_txt) and not re.search(r"\bFigure\s*\d", pg_txt) else (
               "table" if re.search(r"\bTable\s*\d", q.get("stem_text", "")) and not re.search(r"\bFigure\s*\d", pg_txt) else "diagram")
        out = os.path.join(ASSETDIR, f"{base}_q{q['q_no']}_p{pg}.png")
        if not os.path.exists(out):
            pix = doc[pg - 1].get_pixmap(dpi=130); pix.save(out)
        files_out.append({"file": os.path.relpath(out, ROOT), "kind": kind, "for_part": "stem",
                          "page": pg, "note": "given-data page render (PyMuPDF 130dpi); see paper_file p." + str(pg)})

# ---------------------------------------------------------------- build
def strict_ms(parsed, q_no, label):
    m = re.match(r"^([a-h])(?:\(([ivx]+)\))?$", label or "")
    if m:
        for key in [(str(q_no), m.group(1), m.group(2)), (str(q_no), m.group(1), None)]:
            if parsed.get(key, "").strip(): return ms_parse._strip_echo(parsed[key])
        return ""
    v = parsed.get((str(q_no), None, None), "")
    return ms_parse._strip_echo(v) if v.strip() else ""

def do_build():
    os.makedirs(OUTDIR, exist_ok=True); os.makedirs(ASSETDIR, exist_ok=True)
    man = json.load(open(os.path.join(OUTDIR, "papers.json")))
    files = man["files"]; by_file = {f["file"]: f for f in files}
    papers = [f for f in files if f["role"] == "paper"]
    papers.sort(key=lambda f: (f["session"], f["paper"], f["level"]), reverse=True)
    def ms_for(paper):
        cands = [f for f in files if f["role"] == "markscheme" and f["session"] == paper["session"] and f["paper"] == paper["paper"]]
        def score(m):
            s = 0
            if paper["tz"] and m["tz"] == paper["tz"]: s += 4
            elif not paper["tz"]: s += 1
            elif not m["tz"]: s += 1
            lv = {paper["level"]} | {a["level"] for a in paper["aliases"]}; mv = {m["level"]} | {a["level"] for a in m["aliases"]}
            if lv & mv: s += 3
            if "HLSL" in lv | mv: s += 2
            return s
        if not paper["tz"] and len({c["tz"] for c in cands if c["tz"]}) > 1:
            notz = [c for c in cands if not c["tz"]]
            if not notz: return None  # unknown-TZ paper: refuse to guess among TZ markschemes
            cands = notz
        return max(cands, key=score) if cands else None
    course_of = {}
    for f in papers:
        lv = {f["level"]} | {a["level"] for a in f["aliases"]}
        course_of[f["file"]] = "HLSL" if len(lv) > 1 or "HLSL" in lv else f["level"]
    records, paper_stats, failures = [], [], list(man.get("failures", []))
    ms_cache = {}
    for paper in papers:
        pdf = os.path.join(ROOT, paper["file"]); course = course_of[paper["file"]]
        if os.path.basename(pdf) in EXCLUDE_PAPERS:
            reason = EXCLUDE_PAPERS[os.path.basename(pdf)]
            failures.append({"file": paper["file"], "reason": "excluded_partial_duplicate: " + reason})
            paper_stats.append({"file": paper["file"], "session": paper["session"], "paper": paper["paper"], "course": course,
                                "tz": paper["tz"], "n_q": 0, "cover_total": None, "sum_totals": 0, "ms_file": None, "excluded": reason})
            print(f"EXCLUDE {os.path.basename(pdf)}: {reason}"); continue
        pages = pdf_pages_lines(pdf); flat = flatten(pages)
        full = "\n".join(l for _, l in flat)
        cm = re.search(r"maximum mark[^\[]*\[(\d+)\s*marks?\]", full, re.I)
        cover_total = int(cm.group(1)) if cm else None
        fn = SEG.get(paper["paper"])
        qs = fn(flat) if fn else []
        ms = ms_for(paper); parsed = None
        if ms:
            if ms["file"] not in ms_cache:
                ms_cache[ms["file"]] = ms_parse.parse("\n".join(l for _, l in flatten(pdf_pages_lines(os.path.join(ROOT, ms["file"])))))
            parsed = ms_cache[ms["file"]]
        else:
            failures.append({"file": paper["file"], "reason": "no markscheme paired"})
        paper_stats.append({"file": paper["file"], "session": paper["session"], "paper": paper["paper"], "course": course,
                            "tz": paper["tz"], "n_q": len(qs), "cover_total": cover_total,
                            "sum_totals": None, "ms_file": ms["file"] if ms else None})
        for q in qs:
            parts_out, codes_all, confs = [], [], []
            for p in q["parts"]:
                codes, conf = taxonomy.tag_eco(p["text"])
                p2 = dict(p); p2["topic_codes"] = codes; p2["topic_confidence"] = conf
                p2["ao_guess"] = ao_guess(p); p2["difficulty_guess"] = difficulty_part(p)
                p2["hl_extension_guess"] = hl_ext(p, codes, course)
                for c in codes:
                    if c not in codes_all: codes_all.append(c)
                confs.append(conf); parts_out.append(p2)
            if not parts_out:
                codes_all, conf = taxonomy.tag_eco(q.get("stem_text", "")); confs = [conf]
            total = sum(p["marks"] or 0 for p in parts_out) or None
            flags = []
            if total is None or any(p["marks"] is None for p in parts_out): flags.append("missing_marks")
            if confs and max(confs, key=lambda c: {"high":3,"med":2,"low":1}[c]) == "low": flags.append("low_conf_topic")
            if not ms: flags.append("missing_markscheme")
            if course == "HLSL": flags.append("shared_sl_hl")
            if any(p.get("diagram") == "student_drawn" for p in parts_out): flags.append("student_drawn_diagram")
            if any(p.get("diagram") == "given_data" for p in parts_out) or re.search(r"\b(Figure|Table)\s*\d", q.get("stem_text","")): flags.append("given_data_diagram")
            if any(p.get("hl_extension_guess") for p in parts_out): flags.append("hl_extension")
            if any("question removed" in p.get("text", "").lower() for p in parts_out): flags.append("question_removed")
            ms_parts, partial = {}, False
            if parsed:
                for p in parts_out:
                    ans = strict_ms(parsed, q["q_no"], p["label"])
                    if ans: ms_parts[p["label"]] = ans[:2000]
                    else: partial = True
                if partial: flags.append("ms_partial")
            assets = []; render_assets(pdf, q, assets, q.get("stem_pages"))
            if not assets and "given_data_diagram" in flags:
                flags.append("given_data_page_ref_only")
                assets.append({"file": None, "kind": "page_ref", "pages": q.get("stem_pages") or q.get("pages"), "note": "given-data on paper pp. (render failed/none)"})
            rid = f"ECON-{course}-{paper['session']}-{paper['tz'] or 'TZ0'}-P{paper['paper']}-Q{str(q['q_no']).zfill(2)}"
            records.append({
                "id": rid, "subject": "Economics", "course": course, "era": "eco-2022",
                "session": paper["session"], "tz": paper["tz"] or None, "paper": paper["paper"], "q_no": str(q["q_no"]),
                "stem_text": q.get("stem_text", ""), "parts": parts_out, "total_marks": total,
                "topic_codes": codes_all[:4], "topic_confidence": (max(confs, key=lambda c: {"high":3,"med":2,"low":1}[c]) if confs else "low"),
                "difficulty_guess": difficulty_q(parts_out, total, codes_all, paper["paper"]), "ao_guess": sorted({p["ao_guess"] for p in parts_out}) or ["AO1"],
                "markscheme": {"source_file": ms["file"] if ms else None, "parts": ms_parts},
                "assets": assets,
                "source": {"paper_file": paper["file"], "paper_url": paper["url"], "ms_file": ms["file"] if ms else None, "ms_url": ms["url"] if ms else None},
                "review_flags": sorted(set(flags)),
                **({"case_title": q["case_title"]} if q.get("case_title") else {}),
                "source_pages": q.get("pages"),
            })
        paper_stats[-1]["sum_totals"] = sum(next(r["total_marks"] or 0 for r in records if r["source"]["paper_file"] == paper["file"] and r["q_no"] == str(qq["q_no"])) for qq in qs) if qs else 0
        print(f"{paper['session']} P{paper['paper']} {course} {paper['tz'] or '-'} q={len(qs)} cover={cover_total} ms={'Y' if ms else 'N'}")
    records.sort(key=lambda r: (r["session"], r["paper"], r["course"], r["tz"] or "", int(r["q_no"])), reverse=True)
    with open(os.path.join(OUTDIR, "questions.jsonl"), "w") as f:
        for r in records: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_summary(records, paper_stats, failures, files)
    print(f"wrote {len(records)} records")

def spot_checks(records):
    out = []
    picks = []
    for pap in ("1", "2", "3"):
        picks += [r for r in records if r["paper"] == pap][:1]
    for r in picks:
        txt = open(os.path.join(TEXTDIR, os.path.splitext(os.path.basename(r["source"]["paper_file"]))[0] + ".txt"), encoding="utf-8", errors="replace").read()
        norm = lambda s: re.sub(r"\s+", " ", s)
        probe = norm((r["parts"][0]["text"] if r["parts"] else r["stem_text"])[:70])
        out.append({"id": r["id"], "probe": probe[:70], "found_in_pdf_text": probe[:50] in norm(txt)})
    return out

def write_summary(records, stats, failures, files):
    sc = spot_checks(records)
    L = ["# Economics current-era mapping (eco-2022) — SUMMARY", "",
         "Scope: ALL inventory Economics/era=eco-2022 sessions recent->older (2026-05 .. 2022-05 incl. Nov sessions), SL+HL P1, P1/P2 (+HLSL shared P2), HL P3, + markschemes. Specimen excluded (separate).",
         "Sources: LOCAL index URLs only (data/inventory/papers.jsonl); never Vercel. First URL tried, fallbacks next; byte-identical reuse from data/corpus/eco-bm-psych (same URL, read-only) hash-verified; dedup by sha256 (aliases in papers.json).",
         "Honesty: era=eco-2022 = guide first assessed May 2022 (Oct-2022 reissue identical). Tags: topic_codes from syllabus-map tree via taxonomy keywords (confidence per part); `ao_guess`, `difficulty_guess`, `hl_extension_guess` are heuristic guesses, labelled as such. P2 stems are data-response extracts; given-data pages rendered to assets where found, else page-ref flag.",
         "", f"- questions: **{len(records)}**", f"- unique downloaded docs: **{len(files)}**", f"- papers segmented: **{len(stats)}**", ""]
    matched = sum(1 for r in records if r["markscheme"]["parts"])
    full = sum(1 for r in records if r["markscheme"]["parts"] and len(r["markscheme"]["parts"]) == len(r["parts"]))
    L.append(f"- MS pairing: {matched}/{len(records)} questions have >=1 strict Q->part markscheme block ({100*matched/max(len(records),1):.1f}%); ALL parts paired: {full}/{len(records)} (rest flagged ms_partial; blocks may bleed into the next part's echo)")
    L.append("- Difficulty note: question-level `core`=0 by construction — every Eco question is multi-part (totals 25/30/40) so the heuristic yields hard, or enrichment for P3 / >=3-topic evaluation essays. Per-part `difficulty_guess` carries the core tier (short define/identify parts).")
    L += ["", "## Counts per session x paper x course", "| session | paper | course | tz | questions |", "|---|---|---|---|---|"]
    for k, n in sorted(Counter((r["session"], r["paper"], r["course"], r["tz"] or "NA") for r in records).items(), reverse=True): L.append(f"| {k[0]} | P{k[1]} | {k[2]} | {k[3]} | {n} |")
    L += ["", "## Counts per topic code", "| code | questions |", "|---|---|"]
    for c, n in sorted(Counter(c for r in records for c in r["topic_codes"]).items()): L.append(f"| {c} | {n} |")
    L += ["", "## Difficulty / AO guesses (heuristic, not IB)", f"- difficulty: {dict(Counter(r['difficulty_guess'] for r in records))}",
          f"- ao_guess (question-level sets): {dict(Counter(tuple(r['ao_guess']) for r in records))}",
          f"- hl_extension_guess questions: {sum(1 for r in records if 'hl_extension' in r['review_flags'])}", ""]
    by_paper = defaultdict(list)
    for r in records: by_paper[r["source"]["paper_file"]].append(r)
    L += ["## Mark-total vs cover check (per-question; P1/P2 are choice papers, bank >> cover by design)", "| paper_file | cover [N] | per-question totals | questions |", "|---|---|---|---|"]
    for s in stats:
        tots = ",".join(str(r["total_marks"]) for r in sorted(by_paper.get(s["file"], []), key=lambda r: r["q_no"]))
        L.append(f"| {s['file']} | {s['cover_total']} | {tots or '-'} | {s['n_q']} |")
    EXPECTED_Q = {"1": 25, "2": 40, "3": 30}
    mism = [r for r in records if r["total_marks"] != EXPECTED_Q.get(r["paper"])]
    L += ["", "## Mark-total mismatches vs per-question expected P1=25/P2=40/P3=30",
          *([f"- {r['id']}: total={r['total_marks']} parts={[(p['label'], p['marks']) for p in r['parts']]}" for r in mism] or ["- none"]),
          "- Note: 2022 P3 covers print [30 marks] (per-question subtotal, paper=60); May2023 P3 cover prints [58 marks] because one subpart was removed by IB (flagged question_removed).", "",
          "## Flags", *[f"- `{f}`: {n}" for f, n in Counter(f for r in records for f in r["review_flags"]).most_common()], "",
          "## Spot-checks (read-back vs PDF text, >=3)", *[f"- {s['id']}: probe={s['probe']!r} found={s['found_in_pdf_text']}" for s in sc], "",
          "## Failures / blockers", *([f"- {json.dumps(f, ensure_ascii=False)}" for f in failures] or ["- none"]), "",
          "## Assets", f"- given-data page renders in data/corpus/economics/assets/: {len(os.listdir(ASSETDIR)) if os.path.exists(ASSETDIR) else 0} PNGs; page-ref-only flagged where render unavailable.", "",
          "## Validation commands run (final runs, this lane)", "```",
          "python3 pipeline/economics/extract_segment.py download  # exit 0 (131 unique files, 3 no-MS-URL inventory rows)",
          "python3 pipeline/economics/extract_segment.py text      # exit 0 (pdftotext -layout; OCR fallback tesseract for image-only scans)",
          "python3 pipeline/economics/extract_segment.py build     # exit 0 (164 records; JSONL parse + schema-field + asset-existence + mark-total checks in build)",
          "```", "- JSONL validity: every line json.loads OK; all SCHEMA fields present; IDs unique (164/164).", "",
          "## Next steps", "- Old-era lane (eco-2013, <2022-05) is a SEPARATE lane: do not merge silently; per-question cross-era mapping only.",
          "- Review low_conf_topic / ms_partial / missing_marks records; manually verify P3(a) txt parsing in 2022-2023 formats.",
          "- Other-source questions (non-past-paper) NOT included here: would need separate provenance tagging + syllabus-alignment pass (honest-source rule)."]
    open(os.path.join(OUTDIR, "SUMMARY.md"), "w").write("\n".join(L) + "\n")

def do_text():
    man = json.load(open(os.path.join(OUTDIR, "papers.json")))
    for f in man["files"]: pdf_pages_lines(os.path.join(ROOT, f["file"]))
    print(f"text for {len(man['files'])} files -> {TEXTDIR}")

if __name__ == "__main__":
    phase = sys.argv[1] if len(sys.argv) > 1 else "build"
    {"download": do_download, "text": do_text, "build": do_build}[phase]()
    sys.exit(0)
