#!/usr/bin/env python3
"""Sciences batch-1 builder: local-index discovery -> download -> PyMuPDF extract -> segment -> tag -> validate-ready outputs.

Discovery ONLY from ~/ib-resource-scraping/store/index.sqlite (fts). Never Vercel.
Downloads: index URLs, xtreme preferred then brilliantlearning then others; curl, polite delay, retry, PDF verified.
Extraction: PyMuPDF (fitz import pymupdf) text; OCR (tesseract) fallback only if a PDF has ~no text layer.
Outputs: data/mapping/sciences/{questions.jsonl,papers.json,SUMMARY.md}, PDFs+assets under data/corpus/sciences/.
"""
import argparse, collections, hashlib, json, re, sqlite3, subprocess, sys, time
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]          # ib-questionbank/
INDEX = Path.home() / "ib-resource-scraping/store/index.sqlite"
CORPUS = ROOT / "data/corpus/sciences"
MAPDIR = ROOT / "data/mapping/sciences"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
SUBJ_ABBR = {"Biology": "BIO", "Chemistry": "CHEM", "Physics": "PHYS"}
ABBR_SUBJ = {v: k for k, v in SUBJ_ABBR.items()}

sys.path.insert(0, str(Path(__file__).resolve().parent))
from topics import tag as topic_tag, HL_ONLY  # noqa: E402

SESS_LABEL = {"2026-05": "May 2026", "2025-11": "November 2025", "2025-05": "May 2025", "2024-11": "November 2024"}
DISPLAY2CODE = {v: k for k, v in SESS_LABEL.items()}


def parse_title(title, url, tzfield=""):
    s = (title + " " + url).lower()
    subj = ("Biology" if "biolog" in s else "Chemistry" if "chemist" in s else "Physics" if "physics" in s else None)
    if not subj or "predicted" in s:
        return None
    if re.search(r"_(french|spanish|german|portuguese)\b", s):
        return None
    m = re.search(r"(?<![a-z])(sl|hl)(?![a-z])", s)
    if not m:
        return None
    lev = m.group(1).upper()
    m = re.search(r"tz\s*([123])", s)
    tz = ("TZ" + m.group(1)) if m else ((tzfield or "").upper() if (tzfield or "").upper().startswith("TZ") else "TZ?")
    if re.search(r"paper[_\s\-]*1a|p1a(?![a-z])|_1a[_\-\.]|1a_tz", s):
        paper = "1A"
    elif re.search(r"paper[_\s\-]*1b|p1b(?![a-z])|_1b[_\-\.]|1b_tz", s):
        paper = "1B"
    elif re.search(r"paper[_\s\-]*2(?![0-9])|p2[_\-\.]|_2[_\-\.]", s):
        paper = "2"
    elif re.search(r"paper[_\s\-]*3(?![0-9])|p3[_\-\.]|_3[_\-\.]", s):
        paper = "3"
    elif re.search(r"paper[_\s\-]*1(?![0-9ab])|p1[_\-\.]|_1[_\-\.]", s):
        paper = "1"
    else:
        return None
    isms = ("markscheme" in s or "-ms" in s or "_ms_" in s or "_ms-x" in s or "mark_scheme" in s
            or bool(re.search(r"p\d[ab]?(?:-|_)ms", s)))
    return (subj, lev, paper, tz, "markscheme" if isms else "paper")


def host_rank(url):
    if "xtremepape" in url: return 0
    if "brilliantlearning" in url: return 1
    if "ibdocs" in url: return 2
    return 3


def discover(sessions, subjects, papers, cross_era_phys=False):
    con = sqlite3.connect(INDEX); con.row_factory = sqlite3.Row
    keys = collections.defaultdict(list)  # (subj,lev,paper,tz,role,session_code) -> urls
    for scode in sessions:
        label = SESS_LABEL[scode]
        for r in con.execute("SELECT title,url,tz FROM fts WHERE sess=? AND rtype IN ('paper','markscheme')", (label,)):
            p = parse_title(r["title"], r["url"], r["tz"])
            if not p: continue
            subj, lev, paper, tz, role = p
            if subj not in subjects: continue
            if scode != "2024-11" and tz not in ("TZ1", "TZ2", "TZ3"): continue
            if cross_era_phys and scode == "2024-11":
                if subj != "Physics": continue
            elif paper not in papers: continue
            if cross_era_phys and scode == "2024-11" and paper not in ("1", "2", "3"): continue
            keys[(subj, lev, paper, tz, role, scode)].append(r["url"])
    for k in keys:
        keys[k] = sorted(set(keys[k]), key=host_rank)
    return keys


def pdf_ok(path: Path):
    try:
        if not path.exists() or path.stat().st_size < 8000: return False
        data = path.read_bytes()
        if not data.startswith(b"%PDF"): return False
        if b"%%EOF" not in data[-4096:]: return False
        d = pymupdf.open(path)
        n = len(d); d.close()
        return n > 0
    except Exception:
        return False


def pdf_text_len(path: Path):
    try:
        d = pymupdf.open(path); n = sum(len(p.get_text()) for p in d); d.close(); return n
    except Exception:
        return 0


def download(urls, dest: Path):
    """Try candidate URLs in order via curl. Return (ok, used_url)."""
    if pdf_ok(dest):
        return True, None
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    import urllib.parse as _up
    for url in urls:
        url = _up.quote(url, safe=":/?&=#%+@!$'()*+,;~")
        for attempt in range(3):
            try:
                r = subprocess.run(["curl", "-sL", "--retry", "2", "--retry-delay", "2", "--connect-timeout", "20",
                                    "--max-time", "240", "-A", UA, "-o", str(tmp), url],
                                   capture_output=True, timeout=300)
                if r.returncode == 0 and tmp.exists() and pdf_ok(tmp):
                    tmp.replace(dest); time.sleep(0.35); return True, url
            except Exception:
                pass
            time.sleep(1.5 * (attempt + 1))
    try: tmp.unlink(missing_ok=True)
    except Exception: pass
    return False, None


def sha256_file(p: Path):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""): h.update(chunk)
    return h.hexdigest()


def extract_pages(path: Path):
    """List of (page_no_1based, raw_text). OCR fallback if essentially no text layer."""
    d = pymupdf.open(path)
    pages = [(i + 1, p.get_text()) for i, p in enumerate(d)]
    total = sum(len(t) for _, t in pages)
    n_img_pages = sum(1 for p in d if p.get_images())
    d.close()
    if total < 300 and n_img_pages:
        # OCR fallback (tesseract installed)
        ocr = []
        d = pymupdf.open(path)
        for i, p in enumerate(d):
            pix = p.get_pixmap(dpi=200)
            png = CORPUS / "text" / (path.stem + f".p{i+1}.png"); png.parent.mkdir(parents=True, exist_ok=True)
            pix.save(str(png))
            r = subprocess.run(["tesseract", str(png), "stdout", "--psm", "6"], capture_output=True, text=True, timeout=180)
            ocr.append((i + 1, r.stdout or ""))
            try: png.unlink(missing_ok=True)
            except Exception: pass
        d.close()
        if sum(len(t) for _, t in ocr) > total:
            return ocr, True
    return pages, False


def clean_lines(pages):
    """Flatten to [(page, line)] removing headers/footers/answer ruling."""
    out = []
    for pg, text in pages:
        for ln in text.splitlines():
            s = ln.replace("\x08", "").strip()
            if not s: continue
            if re.fullmatch(r"–\s*\d+\s*–", s): continue
            if re.fullmatch(r"\d{4}\s*[–-]\s*\d{3,4}[A-Z]?", s): continue
            if s in ("Turn over", "will not be marked.") or s.startswith("Please do not write") or "Answers written on this page" in s or s == "will not be marked": continue
            if re.fullmatch(r".*EP0\d{2}", s) or re.fullmatch(r"\d{2}EP\d{2}", s): continue
            if re.fullmatch(r"\(Question \d+ continued\)", s): continue
            if re.fullmatch(r"[\s�\._]{20,}", s): continue
            if re.fullmatch(r"[�\s]{8,}", s): continue
            if s.startswith("(This question continues"): continue
            out.append((pg, s))
    return out


def split_questions(lines, mcq=False):
    """Sequential top-level question segmentation. Returns list of dicts q_no, lines[(pg,line)], pages."""
    qs = []
    expected = 1
    cur = None
    qre = re.compile(r"^(\d{1,3})\.\s+(.*)$|^(\d{1,3})\.\s*$")
    for pg, ln in lines:
        m = qre.match(ln)
        hit = False
        if m:
            n = int(m.group(1) or m.group(3))
            if n == expected and expected <= 99:
                hit = True
        if hit:
            if cur: qs.append(cur)
            cur = {"q_no": str(expected), "lines": [], "pages": [pg]}
            expected += 1
            rest = (m.group(2) or "").strip()
            if rest: cur["lines"].append((pg, rest))
        elif cur is not None:
            cur["lines"].append((pg, ln))
            if pg not in cur["pages"]: cur["pages"].append(pg)
    if cur: qs.append(cur)
    return qs


def parse_parts(q_lines):
    """Split structured question lines into stem + parts[(label,text)] incl roman subparts in text."""
    stem = []
    parts = []  # [label, [lines]]
    expect_letter = "a"
    letter_re = re.compile(r"^\(?([a-h])\)\s*\.?\s*(.*)$|^([a-h])\)\s*(.*)$")
    roman_re = re.compile(r"^\(?(i{1,3}|iv|v)\)\s*\.?\s*(.*)$")
    for pg, ln in q_lines:
        mr = roman_re.match(ln)
        if mr and parts and (ln.strip().rstrip(")") in ("(i","(ii","(iii","(iv","(v") or re.match(r"^\(?(i{1,3}|iv|v)\)\s", ln)):
            parts[-1][1].append(ln); continue
        m = letter_re.match(ln)
        lab = (m.group(1) or m.group(3)) if m else None
        if lab and lab == expect_letter:
            rest = (m.group(2) or m.group(4) or "").strip()
            parts.append([lab, [rest] if rest else []])
            expect_letter = chr(ord(expect_letter) + 1)
            continue
        if parts: parts[-1][1].append(ln)
        else: stem.append(ln)
    return " ".join(stem).strip(), [(lab, " ".join(ls).strip()) for lab, ls in parts]


def marks_of(text):
    return sum(int(x) for x in re.findall(r"\[(\d+)\]", text))


def clean_marks(text):
    return re.sub(r"\s*\[\d+\]", "", text).strip()


def command_term(text):
    t = re.sub(r"^\([^)]*\)\s*", "", text.strip())
    m = re.match(r"([A-Za-z][a-z]+)", t)
    w = m.group(1) if m else ""
    return w.capitalize() if w and w.lower() in {c.lower() for c in
        ["State","Calculate","Explain","Describe","Determine","Draw","Outline","Deduce","Suggest","Identify","List","Name","Give","Show","Prove","Compare","Contrast","Predict","Discuss","Evaluate","Justify","Comment","Sketch","Annotate","Label","Define","Distinguish","Estimate","Measure","Plot","Graph","Devise","Design"]} else ""


def parse_mcq(q_lines):
    street = []
    opts = {}
    expect = "A"
    for pg, ln in q_lines:
        m = re.match(r"^([A-D])\.\s*(.*)$", ln)
        if m and m.group(1) == expect:
            opts[expect] = m.group(2).strip()
            expect = chr(ord(expect) + 1)
            continue
        if opts:
            last = sorted(opts)[-1]; opts[last] = (opts[last] + " " + ln).strip()
        else:
            street.append(ln)
    stem = " ".join(street).strip()
    opt_text = "\n".join(f"{k}. {opts[k]}" for k in sorted(opts))
    return stem, opt_text, opts


def parse_mcq_ms(pages_text):
    flat = re.sub(r"\s+", " ", pages_text)
    ans = {}
    for m in re.finditer(r"\b(\d{1,2})\.\s+([A-D])(?=\s|$)", flat):
        n = int(m.group(1))
        if n not in ans: ans[n] = m.group(2)
    return ans


def parse_structured_ms(pages):
    """New-format MS: tables Question|Answers|Notes|Total after rubric. Rows end with lone [n]."""
    lines = [ln for _, ln in clean_lines(pages)]
    start = None
    for i, ln in enumerate(lines):
        if ln == "Question" and "Answers" in lines[i:i + 4]:
            start = i; break
    if start is None:
        cleaned = clean_lines(pages)
        qs = split_questions(cleaned)
        out = {}
        for q in qs:
            _stem, parts = parse_parts(q["lines"])
            d = {lab: clean_marks(" ".join(txt.split()))[:1500] for lab, txt in parts}
            if not d:
                whole = clean_marks(" ".join(l for _, l in q["lines"]))[:2000]
                if whole: d["_full"] = whole
            out[q["q_no"]] = d
        return out
    rows = []
    cur = None; pending_q = None; last_q = None
    def close():
        nonlocal cur
        if cur: rows.append(cur); cur = None
    _lines = lines[start:]
    _bracket_format = any(re.fullmatch(r"\[\d+\].*", l) for l in _lines)
    for _idx, ln in enumerate(_lines):
        if ln in ("Question", "Answers", "Notes", "Total"): continue
        if re.match(r"^\[\d+\](\s+.*)?$", ln) and re.fullmatch(r"\[\d+\].*", ln):
            if cur is not None: cur["marks"] = ln; close()
            pending_q = None; continue
        # Bio-format terminator: bare total number line while a row is open (only when MS has no [n] totals)
        if not _bracket_format and cur is not None and cur["text"] and re.fullmatch(r"\d{1,2}(\s+max)?", ln):
            close(); pending_q = None; continue
        if ln == "max" and cur is None:
            continue
        m_head = re.match(r"^(\d+)\.\s*\(?([a-h])\)?\s*\(?(i{1,3}|iv|v)?\)?\s*$", ln)
        if m_head:
            close(); pending_q = int(m_head.group(1)); last_q = pending_q
            cur = {"q": pending_q, "lab": m_head.group(2), "roman": m_head.group(3) or "", "text": []}
            continue
        m_full = re.match(r"^(\d+)\.\s*\(?([a-h])\)?\s*\(?(i{1,3}|iv|v)?\)?\s+(.*)$", ln)
        _next = _lines[_idx + 1] if _idx + 1 < len(_lines) else ""
        _bare_q = re.fullmatch(r"(\d{1,2})", ln) if re.fullmatch(r"\(?[a-h]\)?\.?", _next) else None
        m_q = re.fullmatch(r"(\d+)\.", ln) or _bare_q
        m_labroman = re.match(r"^\(?([a-h])\)?\s*\(?(i{1,3}|iv|v)\)?\s*(.*)$", ln)
        m_lab = re.fullmatch(r"\(?([a-h])\)?\.?", ln)
        m_roman = re.fullmatch(r"\(?(i{1,3}|iv|v)\)?\.?", ln)
        if m_full:
            close(); pending_q = int(m_full.group(1)); last_q = pending_q
            cur = {"q": pending_q, "lab": m_full.group(2), "roman": m_full.group(3) or "", "text": [m_full.group(4)]}
            continue
        if m_q:
            close(); pending_q = int(m_q.group(1)); last_q = pending_q; continue
        if m_labroman and cur is None:
            cur = {"q": pending_q if pending_q is not None else last_q, "lab": m_labroman.group(1),
                   "roman": m_labroman.group(2) or "", "text": [m_labroman.group(3)] if m_labroman.group(3) else []}
            pending_q = None; continue
        if m_lab and cur is None:
            cur = {"q": pending_q if pending_q is not None else last_q, "lab": m_lab.group(1), "roman": "", "text": []}
            pending_q = None; continue
        if m_roman and cur is not None and not cur["text"]:
            cur["roman"] = m_roman.group(1); continue
        if cur is not None:
            cur["text"].append(ln)
    close()
    out = {}
    for r in rows:
        if r["q"] is None: continue
        txt = clean_marks(" ".join(" ".join(r["text"]).split()))
        piece = f"({r['roman']}) {txt}" if r["roman"] else txt
        d = out.setdefault(str(r["q"]), {})
        lab = r["lab"]
        d[lab] = (d[lab] + " " + piece).strip()[:2000] if lab in d else piece[:2000]
    return out


def ocr_mcq_answers(pdf_path, want):
    """OCR fallback for answer-grid letters missing from text layer (vector glyphs)."""
    found = {}
    try:
        d = pymupdf.open(pdf_path)
    except Exception:
        return found
    for i, p in enumerate(d):
        if not want - set(found): break
        pix = p.get_pixmap(dpi=250)
        png = CORPUS / "text" / f".ocr-{pdf_path.stem}-p{i+1}.png"
        try:
            pix.save(str(png))
            r = subprocess.run(["tesseract", str(png), "stdout", "--psm", "6"], capture_output=True, text=True, timeout=180)
            flat = re.sub(r"\s+", " ", r.stdout or "")
            for m in re.finditer(r"\b(\d{1,2})\.\s*_?\s*([A-D])(?=\s|$|[.,])", flat):
                n = int(m.group(1))
                if n in want and n not in found: found[n] = m.group(2)
        except Exception:
            pass
        finally:
            try: png.unlink(missing_ok=True)
            except Exception: pass
    d.close()
    return found


DIAGRAM_RE = re.compile(r"\b(diagram|graph|figure|image|chart|photograph|photograph|shows|shown|plot|curve|trace)\b", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", nargs="+", default=["2026-05", "2025-11"])
    ap.add_argument("--subjects", nargs="+", default=["Biology", "Chemistry", "Physics"])
    ap.add_argument("--papers", nargs="+", default=["1A", "1B", "2"])
    ap.add_argument("--cross-era-phys", action="store_true", help="also examine Nov2024 Physics P1/P2/P3, include only high-conf fits")
    ap.add_argument("--inventory-only", action="store_true")
    args = ap.parse_args()

    sessions = list(args.sessions)
    if args.cross_era_phys and "2024-11" not in sessions:
        sessions.append("2024-11")
    keys = discover(sessions, args.subjects, args.papers, cross_era_phys=args.cross_era_phys)
    print(f"dedup keys: {len(keys)}")
    # inventory gaps for current-era sessions
    expected_papers = args.papers
    gaps = []
    for scode in sessions:
        if scode == "2024-11": continue
        for subj in args.subjects:
            for lev in ("SL", "HL"):
                for paper in expected_papers:
                    for tz in ("TZ1", "TZ2", "TZ3"):
                        for role in ("paper", "markscheme"):
                            if (subj, lev, paper, tz, role, scode) not in keys:
                                gaps.append(f"{scode} {subj} {lev} P{paper} {tz} {role}")
    print(f"expected-grid gaps: {len(gaps)}"); [print(" GAP", g) for g in gaps]
    if args.inventory_only:
        for k in sorted(keys): print(k, keys[k][0])
        return 0

    (CORPUS / "papers").mkdir(parents=True, exist_ok=True)
    (CORPUS / "assets").mkdir(parents=True, exist_ok=True)
    (CORPUS / "text").mkdir(parents=True, exist_ok=True)
    MAPDIR.mkdir(parents=True, exist_ok=True)

    papers_manifest = []
    failures = []
    doc_info = {}  # (subj,lev,paper,tz,role,scode) -> dict(path,url,rel,text_pages)

    # sort most-recent session first (preserve caller order: sessions as listed = recent->older; ensure 2024-11 last)
    order = {s: i for i, s in enumerate(sessions)}
    items = sorted(keys.items(), key=lambda kv: (order.get(kv[0][5], 99), kv[0][0], kv[0][1], kv[0][2], kv[0][3], kv[0][4]))

    booklet_by_subject = {}  # filled below (Chem/Phys 2025)

    for (subj, lev, paper, tz, role, scode), urls in items:
        tag_p = f"P{paper}"
        ms_suffix = "MS" if role == "markscheme" else ""
        canon = f"{SUBJ_ABBR[subj]}-{lev}-{scode}-{tz}-{tag_p}{ms_suffix}.pdf"
        dest = CORPUS / "papers" / scode / canon
        ok, used = download(urls, dest)
        if not ok:
            failures.append(f"download failed {canon} urls={urls[:2]}")
            print("FAIL", canon); continue
        # text-quality source preference: if near-zero text, try other candidates for a text-layer copy
        if pdf_text_len(dest) < 300:
            for alt in urls:
                if alt == used: continue
                alt_dest = dest.with_suffix(".alt.part.pdf")
                alt_dest.parent.mkdir(parents=True, exist_ok=True)
                ok2, used2 = download([alt], alt_dest)
                if ok2 and pdf_text_len(alt_dest) > pdf_text_len(dest):
                    alt_dest.replace(dest); used = used2; break
                try: alt_dest.unlink(missing_ok=True)
                except Exception: pass
        rel = f"data/corpus/sciences/papers/{scode}/{canon}"
        entry = {"filename": rel, "subject": subj, "level": lev, "paper": paper, "session": scode, "tz": tz,
                 "url": used or urls[0], "bytes": dest.stat().st_size, "sha256": sha256_file(dest),
                 "role": role, "paired_with": None}
        papers_manifest.append(entry)
        doc_info[(subj, lev, paper, tz, role, scode)] = {"path": dest, "url": used or urls[0], "rel": rel, "entry": entry}
        print(f"OK {canon} {dest.stat().st_size}B text={pdf_text_len(dest)}")

    # pairing paper<->markscheme
    for e in papers_manifest:
        twin_role = "markscheme" if e["role"] == "paper" else "paper"
        twin_key = (e["subject"], e["level"], e["paper"], e["tz"], twin_role, e["session"])
        if twin_key in doc_info:
            e["paired_with"] = doc_info[twin_key]["rel"]

    # --- data booklets (2025) Chem/Phys from index titles ---
    con = sqlite3.connect(INDEX); con.row_factory = sqlite3.Row
    booklet_queries = [
        ("Physics", "SELECT title,url FROM fts WHERE (lower(title) LIKE '%data%booklet%2025%' AND (lower(title) LIKE '%phys%' OR lower(url) LIKE '%physics%')) OR lower(title) LIKE '%physics%formula%booklet%latest%' OR lower(title) LIKE '%physics%-data-booklet%'"),
        ("Chemistry", "SELECT title,url FROM fts WHERE (lower(title) LIKE '%chem%' AND lower(title) LIKE '%data%booklet%') OR lower(title) LIKE 'chemistry-data-booklet%'"),
    ]
    for bsubj, q in booklet_queries:
        cand = []
        for r in con.execute(q):
            if "predicted" in r["url"].lower(): continue
            cand.append((r["title"], r["url"]))
        cand.sort(key=lambda x: host_rank(x[1]))
        ab = SUBJ_ABBR[bsubj]
        dest = CORPUS / "papers" / f"booklet-{ab}-2025.pdf"
        # prefer non-annotated if available
        cand.sort(key=lambda x: (0 if "annotated" not in x[0].lower() else 1,
                                 0 if "2025" in x[0] else 1 if "latest" in x[0].lower() else 2,
                                 host_rank(x[1])))
        ok, used = download([u for _, u in cand], dest) if cand else (False, None)
        if ok:
            ver = ""
            try:
                d = pymupdf.open(dest); ver = " ".join(d[0].get_text().split())[:200]; d.close()
            except Exception: pass
            rel = f"data/corpus/sciences/papers/booklet-{ab}-2025.pdf"
            papers_manifest.append({"filename": rel, "subject": bsubj, "level": "", "paper": "booklet", "session": "2025",
                                    "tz": "", "url": used or (cand[0][1] if cand else ""), "bytes": dest.stat().st_size,
                                    "sha256": sha256_file(dest), "role": "booklet", "paired_with": None, "version_note": ver})
            booklet_by_subject[bsubj] = rel
            print(f"BOOKLET {bsubj} {rel} :: {ver[:120]}")
        else:
            failures.append(f"data booklet download failed for {bsubj} candidates={len(cand)}")
    for e in papers_manifest:
        if e["role"] == "paper" and e["subject"] in booklet_by_subject:
            e["data_booklet"] = booklet_by_subject[e["subject"]]

    # --- extraction + segmentation + tagging ---
    records = []
    cross_stats = collections.Counter()
    for (subj, lev, paper, tz, role, scode), info in list(doc_info.items()):
        if role != "paper": continue
        pages, ocr_used = extract_pages(info["path"])
        (CORPUS / "text" / (Path(info["path"]).stem + ".txt")).parent.mkdir(parents=True, exist_ok=True)
        (CORPUS / "text" / (Path(info["path"]).stem + ".txt")).write_text(
            "\n".join(f"===PAGE {pg}===\n{t}" for pg, t in pages), encoding="utf-8")
        ms_key = (subj, lev, paper, tz, "markscheme", scode)
        ms_info = doc_info.get(ms_key)
        era = "sci-2016" if scode == "2024-11" else "sci-2025"
        is_mcq = paper in ("1A", "1")  # old P1 is MCQ too
        lines = clean_lines(pages)
        qs = split_questions(lines, mcq=is_mcq)
        if not qs:
            failures.append(f"segmentation yielded 0 questions {info['path'].name}")
            print("SEGFAIL", info["path"].name); continue
        # markschemes
        mcq_ans = {}
        struct_ms = {}
        if ms_info:
            ms_pages, _ = extract_pages(ms_info["path"])
            ms_text = "\n".join(t for _, t in ms_pages)
            if is_mcq:
                mcq_ans = parse_mcq_ms(ms_text)
                want = {int(q["q_no"]) for q in qs} - set(mcq_ans)
                if want:
                    mcq_ans.update(ocr_mcq_answers(ms_info["path"], want))
            else:
                struct_ms = parse_structured_ms(ms_pages)

        doc = pymupdf.open(info["path"])
        for q in qs:
            qno = q["q_no"]
            qid = f"{SUBJ_ABBR[subj]}-{lev}-{scode}-{tz}-P{paper}-Q{int(qno):02d}"
            pages_spanned = q["pages"]
            flags = []
            ms_parts = {}
            if is_mcq:
                st, opt_text, _opts = parse_mcq(q["lines"])
                stem_text = (st + ("\n" + opt_text if opt_text else "")).strip()
                parts_list = []
                total = 1
                ans = mcq_ans.get(int(qno))
                if ms_info and ans: ms_parts = {"answer": ans}
                elif ms_info: flags.append("missing_markscheme")
                else: flags.append("missing_markscheme")
                tag_text = stem_text
                if not _opts: flags.append("segmentation_no_options")
            else:
                stem_text, parts_raw = parse_parts(q["lines"])
                parts_list = []
                total = 0
                for lab, txt in parts_raw:
                    mk = marks_of(txt)
                    total += mk
                    parts_list.append({"label": lab, "text": clean_marks(txt), "marks": mk,
                                       "command_term": command_term(clean_marks(txt))})
                if not parts_list:
                    # keep as single-part question with whole text as stem
                    flags.append("no_parts_parsed")
                if ms_info:
                    ms_parts = struct_ms.get(qno, {})
                    if not ms_parts: flags.append("missing_markscheme")
                else:
                    flags.append("missing_markscheme")
                tag_text = stem_text + " " + " ".join(p["text"] for p in parts_list)
            codes, conf, scored = topic_tag(subj, lev, tag_text)
            if conf == "low": flags.append("low_conf_topic")
            if lev == "SL" and codes and codes[0] in HL_ONLY.get(subj, set()):
                flags.append("low_conf_topic")
            # diagram flag + embedded-image assets
            assets = []
            full_text_for_diag = tag_text
            if DIAGRAM_RE.search(full_text_for_diag):
                flags.append(f"stem_includes_diagram:p{pages_spanned[0]}")
            seen_xref = set()
            try:
                for pno in pages_spanned:
                    page = doc[pno - 1]
                    for img in page.get_images(full=True):
                        xref = img[0]
                        if xref in seen_xref: continue
                        seen_xref.add(xref)
                        try:
                            pix = pymupdf.Pixmap(doc, xref)
                            if pix.colorspace not in (pymupdf.csRGB, pymupdf.csGRAY):
                                pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                            aname = f"{Path(info['path']).stem}-x{xref}.png"  # deduped per doc+xref, shared across questions on the page
                            apath = CORPUS / "assets" / aname
                            pix.save(str(apath))
                            if apath.stat().st_size > 0:
                                assets.append({"file": f"data/corpus/sciences/assets/{aname}", "kind": "diagram", "for_part": ""})
                        except Exception:
                            pass
            except Exception:
                pass
            # difficulty heuristic (disclosed in SUMMARY)
            if is_mcq:
                diff = "medium" if re.search(r"\b(calculate|determine|deduce)\b", tag_text, re.I) else "easy"
            else:
                if total >= 12: diff = "hard"
                elif total >= 7: diff = "medium"
                else: diff = "easy"
                if any(p["command_term"] in ("Evaluate", "Discuss", "Justify") for p in parts_list) and diff == "easy":
                    diff = "medium"
            rec = {
                "id": qid, "subject": subj, "course": lev, "era": era,
                "session": scode, "tz": tz, "paper": paper, "q_no": str(qno),
                "stem_text": stem_text if not is_mcq else stem_text,
                "parts": parts_list, "total_marks": total,
                "topic_codes": codes, "topic_confidence": conf,
                "difficulty_guess": diff,
                "markscheme": {"source_file": ms_info["rel"] if ms_info else "", "parts": ms_parts},
                "assets": assets,
                "source": {"paper_file": info["rel"], "paper_url": info["url"],
                           "ms_file": ms_info["rel"] if ms_info else "", "ms_url": ms_info["url"] if ms_info else ""},
                "review_flags": flags,
            }
            if era == "sci-2016":
                cross_stats["examined"] += 1
                if conf == "high" and codes and not (lev == "SL" and codes[0] in HL_ONLY.get(subj, set())):
                    rec["review_flags"] = sorted(set(flags + ["cross_era_map"]))
                    records.append(rec); cross_stats["included"] += 1
                else:
                    cross_stats["excluded"] += 1
                continue
            records.append(rec)
        doc.close()

    # sort: session recent->older (as listed), subject, level SL before HL, paper order, tz, q_no numeric
    sess_rank = {s: i for i, s in enumerate(sessions)}
    paper_rank = {"1A": 0, "1B": 1, "1": 0, "2": 2, "3": 3}
    records.sort(key=lambda r: (sess_rank.get(r["session"], 99), r["subject"], r["course"], paper_rank.get(r["paper"], 9), r["tz"], int(r["q_no"])))
    with open(MAPDIR / "questions.jsonl", "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(MAPDIR / "papers.json", "w", encoding="utf-8") as f:
        json.dump(papers_manifest, f, indent=2, ensure_ascii=False)

    # SUMMARY.md (counts; spot-check section appended manually after validation)
    cnt = collections.Counter((r["subject"], r["course"], r["paper"], r["session"]) for r in records)
    cnt_topic = collections.Counter()
    for r in records:
        for c in r["topic_codes"] or ["(none)"]:
            cnt_topic[(r["subject"], c, r["era"])] += 1
    lines = ["# Sciences mapping — batch 1 SUMMARY", "",
             "Extraction: PyMuPDF text (tesseract OCR fallback only if no text layer). MCQ: stem+options in stem_text, markscheme parts.answer = letter. "
             "Structured: stem = shared intro, parts split by (a)/(b) labels with [marks] summed; roman subparts kept inside parent part text.",
             "Topic tagging: keyword scoring vs sci-2025 trees (pipeline/sciences/topics.py); high=clean margin, else med/low + low_conf_topic flag. HL-only codes on SL flagged low. "
             "Diagram: embedded raster images extracted to corpus assets; otherwise stem_includes_diagram:p<page> flag (vector diagrams not rasterised).", "",
             "## Counts per subject × level × paper × session", "", "| subject | level | paper | session | questions |", "|---|---|---|---|---|"]
    for k in sorted(cnt): lines.append(f"| {k[0]} | {k[1]} | {k[2]} | {k[3]} | {cnt[k]} |")
    lines += ["", f"Total questions: {len(records)}", "",
              "## Counts per subject × topic × era", "", "| subject | topic | era | n |", "|---|---|---|---|"]
    for k in sorted(cnt_topic): lines.append(f"| {k[0]} | {k[1]} | {k[2]} | {cnt_topic[k]} |")
    lines += ["", "## Cross-era test (Nov 2024 Physics, sci-2016 → sci-2025 tree)", ""]
    if cross_stats:
        ex = cross_stats["examined"]; inc = cross_stats["included"]
        lines.append(f"Examined {ex} segmented questions (Physics SL+HL P1/P2/P3 Nov 2024); included {inc} with topic_confidence=high clean fits; "
                     f"hit-rate {inc}/{ex} = {inc/ex:.1%}." if ex else "No cross-era questions segmented.")
    else:
        lines.append("Not run in this invocation.")
    lines += ["", "## Failures / blockers", ""]
    if failures:
        for f_ in failures: lines.append(f"- {f_}")
    else:
        lines.append("- none recorded during build (see validation output in session report)")
    for g in gaps: lines.append(f"- index gap (expected grid, not in local index): {g}")
    lines += ["", "## Next-batch order", "",
              "1. May 2025 (sci-2025) if batch-1 clean, then remaining TZ gaps (e.g. Nov 2025 TZ2 if it appears in index).",
              "2. Cross-era backfill only after reviewing hit-rate in this batch; do not bulk-ingest sci-2016.",
              "3. Manual review of low_conf_topic + stem_includes_diagram queues before UI exposure.", "",
              "## Spot-check log", "", "(to be appended after validation: 2 MCQ + 1 P1B/P2 read back vs PDF text)", ""]
    (MAPDIR / "SUMMARY.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"WROTE {len(records)} questions, {len(papers_manifest)} papers. failures={len(failures)} gaps={len(gaps)} cross={dict(cross_stats)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
