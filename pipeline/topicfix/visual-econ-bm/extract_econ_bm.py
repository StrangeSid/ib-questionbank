#!/usr/bin/env python3
"""Economics + Business Management diagram asset extraction (phase 1:
files + corrections + uploads, NO master edit).

Scope (pipeline/topicfix/visual-audit/REPORT.md §4-5, audit_visuals.py
categorize()): Economics + Business Management records in
data/master/questions.jsonl that are diagram-flagged (stem_includes_diagram* /
requires_figure / given_data_diagram) with no usable asset:
  - Economics embedded-only:source-HTML-local (666): QB6 sha assets hidden by
    the site renderer; re-extract from local QB6 HTML in data/corpus/qb6/.
  - Economics no-asset:source-PDF-local (21, economics-old lane): render the
    caption pages of the referenced Figure/Table exhibits from the paper PDF.
  - Business Management figure_ref-only:no-file (62): bare {kind: figure_ref,
    ref: 'Table 5'} assets dropped by convert_master; render the caption page
    of each referenced exhibit from the case-study paper PDF.
Economics records with local-file assets (56: the mapping lane's 191
given-data PNGs) are out of scope — never duplicated.

QB6_HTML: join via source.qb_ref_code == HTML <h1> "Question <code>" (exact;
source.qb_file verified, corpus ref-code index fallback). Extract data:image
(and remote http) <img> payloads from question/resource blocks only
(t_qn_q_resource -> stem/given_data; t_qn_question_content unlabelled ->
stem/diagram, labelled -> part+for_part/diagram), excluding markscheme blocks
and answer-space images (same rule as pipeline/topicfix/visual-sciences-bc).
Master sha256 is sha256(data-uri-string)[:16] (pipeline/qb6/parse.py) and
does NOT join to payload sha, so ref-code is the join. Records whose QB6 node
carries only markscheme-block images get no stem asset (model-answer diagrams;
stem/part text carries the data) and are reported in unmatched.json.

PDF_RENDER: Econ references from stem/parts text, BM references from the
figure_ref assets. Exhibit page = first page (BM: >= question-start page
found via stem-title probe) containing a strict caption for the ref
("Figure N:"/"Table N:" colon caption or standalone "Figure N" heading
line). Render full page @250 DPI (audit §8: full page acceptable interim;
existing economics lane renders full pages).

Outputs:
  data/corpus/visual-fix-econ-bm/<record-id>-<n>.png        (QB6 extracts)
  data/corpus/visual-fix-econ-bm/<record-id>-p<page>.png    (PDF renders)
  data/topicfix/visual-econ-bm_assets.jsonl                 (corrections)
  pipeline/topicfix/visual-econ-bm/unmatched.json
  pipeline/topicfix/visual-econ-bm/extract_summary.json
Never edits master.
"""
from __future__ import annotations

import base64
import collections
import hashlib
import io
import json
import re
import urllib.request
from pathlib import Path

import pymupdf
from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
MASTER = ROOT / "data/master/questions.jsonl"
OUT_DIR = ROOT / "data/corpus/visual-fix-econ-bm"
CORRECTIONS = ROOT / "data/topicfix/visual-econ-bm_assets.jsonl"
UNMATCHED = HERE / "unmatched.json"
SUMMARY = HERE / "extract_summary.json"
DPI = 250
SUBJECTS = ("Economics", "Business Management")
LANE = {"Economics": "economics", "Business Management": "bm"}
EXT_BY_MIME = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif",
               "image/webp": "webp", "image/svg+xml": "svg", "image/bmp": "bmp"}
TEXTUAL_REF = re.compile(
    r"\b(figure|fig\.|diagram|graph|chart|table|photograph|photo|image|"
    r"cartoon|map|illustration|picture|schéma|graphique|carte)\b", re.I)
REF_RE = re.compile(r"\b(Figure|Table)\s*(\d+)\b")


def load_master():
    return [json.loads(l) for l in MASTER.read_text(encoding="utf-8").splitlines() if l.strip()]


def is_diag(r):
    return any(f.startswith("stem_includes_diagram") or f in ("requires_figure", "given_data_diagram")
               for f in (r.get("review_flags") or []))


def asset_class(a):
    f, u = a.get("file") or "", a.get("url") or ""
    if a.get("sha256") or str(f).startswith("[embedded") or str(u).startswith("[embedded") \
            or (a.get("bytes_b64") is not None and not f):
        return "embedded_sha"
    if str(u).startswith("http"):
        return "remote_http"
    if f and not str(f).startswith("data:"):
        return "local_file"
    return "other"


def scope_category(r):
    """audit categorize() restricted to Econ/BM targets; None if out of scope."""
    if r.get("subject") not in SUBJECTS or not is_diag(r):
        return None
    ass = r.get("assets") or []
    if not ass:
        return "no-asset:source-PDF-local"
    if all(a.get("kind") == "figure_ref" for a in ass):
        return "figure_ref-only:no-file"
    if {asset_class(a) for a in ass} == {"embedded_sha"}:
        qf = (r.get("source") or {}).get("qb_file")
        if qf and (ROOT / qf).exists():
            return "embedded-only:source-HTML-local"
        return "embedded-only:no-source"
    return None  # has local file / remote http -> not a gap, never duplicate


def is_textual(r):
    txt = (r.get("stem_text") or "") + " " + " ".join(
        p.get("text", "") if isinstance(p, dict) else str(p) for p in (r.get("parts") or []))
    return bool(TEXTUAL_REF.search(txt))


def b64decode_padded(s):
    b = re.sub(r"\s+", "", s)
    b += "=" * (-len(b) % 4)
    return base64.b64decode(b)


def pil_ok(raw):
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
        return im.size, (im.format or "").lower()
    except Exception:
        return None, ""


# ---------------------------------------------------------------- QB6 index
_qb6_index = {}


def qb6_index_for(qb_file_rel):
    """ref_code -> relpath for the subject dir containing qb_file_rel (lazy)."""
    d = str(Path(qb_file_rel).parent)
    if d in _qb6_index:
        return _qb6_index[d]
    idx = {}
    for p in sorted((ROOT / d).glob("*.html")):
        try:
            h = p.read_text(encoding="utf-8", errors="ignore")[:20000]
        except Exception:
            continue
        m = re.search(r"<h1[^>]*>\s*Question\s+([^<]+?)\s*</h1>", h, re.I | re.S)
        if m:
            idx.setdefault(m.group(1).strip(), str(p.relative_to(ROOT)))
    _qb6_index[d] = idx
    return idx


def norm_label(label):
    return re.sub(r"[()\s]", "", label or "").lower()


def master_part_label(r, cleaned):
    for p in r.get("parts") or []:
        lab = p.get("label") if isinstance(p, dict) else None
        if lab and norm_label(str(lab)) == cleaned:
            return str(lab)
    return cleaned


def extract_qb6(r):
    """-> (assets list, confidence, match_basis, reason_if_none, stats dict)"""
    src = r.get("source") or {}
    ref = (src.get("qb_ref_code") or "").strip()
    qb_rel = src.get("qb_file") or ""
    stats = {"ms_images_excluded": 0, "remote_imgs": 0, "data_imgs": 0, "dup_bytes_skipped": 0}
    if not ref:
        return [], None, None, "no_qb_ref_code", stats
    html_path = ROOT / qb_rel if qb_rel else None
    basis_how = "source.qb_file"
    soup = None
    if html_path and html_path.is_file():
        soup = BeautifulSoup(html_path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
        h1 = soup.find("h1")
        code = ""
        if h1:
            m = re.match(r"\s*Question\s+(.+?)\s*$", h1.get_text(" ", strip=True))
            code = m.group(1).strip() if m else ""
        if code != ref:
            soup = None  # fall through to index lookup
    if soup is None:
        if not qb_rel:
            return [], None, None, "no_qb_file", stats
        idx = qb6_index_for(qb_rel)
        hit = idx.get(ref)
        if not hit:
            return [], None, None, f"ref_code_not_found_in_corpus:{ref}", stats
        soup = BeautifulSoup((ROOT / hit).read_text(encoding="utf-8", errors="ignore"), "html.parser")
        qb_rel = hit
        basis_how = "corpus ref-code index"
    stats["join_how"] = basis_how
    container = soup.select_one("div.t_qnt_container_full") or soup
    for ms in container.select("div.qc_markscheme"):
        stats["ms_images_excluded"] += sum(
            1 for i in ms.select("img") if (i.get("src") or "").startswith("data:image"))
    blocks = container.find_all(
        lambda t: t.name == "div" and ({"t_qn_q_resource", "t_qn_question_content"} & set(t.get("class") or [])))
    found = []  # (raw_bytes, ext, location, for_part, kind)
    seen = set()
    for block in blocks:
        classes = set(block.get("class") or [])
        if "t_qn_q_resource" in classes:
            location, for_part, kind = "stem", None, "given_data"
        else:
            lab_node = block.select_one("div.qn_code_number")
            lab = lab_node.get_text(" ", strip=True) if lab_node else ""
            cleaned = norm_label(lab)
            if cleaned:
                location, for_part = "part", master_part_label(r, cleaned)
            else:
                location, for_part = "stem", None
            kind = "diagram"
        for img in block.select("img"):
            if "answer-space" in (img.get("class") or []):
                continue
            s = (img.get("src") or "").strip()
            if not s:
                continue
            raw = ext = None
            if s.startswith("data:image"):
                stats["data_imgs"] += 1
                mime = s.split(";")[0].lower()
                ext = EXT_BY_MIME.get(mime)
                try:
                    raw = b64decode_padded(s.split(",", 1)[1])
                except Exception:
                    continue
            elif s.startswith("http"):
                stats["remote_imgs"] += 1
                try:
                    req = urllib.request.Request(s, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        raw = resp.read()
                except Exception:
                    continue
            else:
                continue
            if not raw:
                continue
            size, fmt = pil_ok(raw)
            if not size or size[0] < 8 or size[1] < 8:
                continue
            if not ext:
                ext = {"png": "png", "jpeg": "jpg", "gif": "gif", "webp": "webp",
                       "bmp": "bmp"}.get(fmt, "png")
            digest = hashlib.sha256(raw).hexdigest()
            if digest in seen:
                stats["dup_bytes_skipped"] += 1
                continue
            seen.add(digest)
            found.append((raw, ext, location, for_part, kind))
    if not found:
        return [], None, None, "ref_code_exact_but_no_question_images", stats
    assets = []
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    lane = LANE[r["subject"]]
    renderer_lane = r.get("canonical_lane") or lane
    for n, (raw, ext, location, for_part, kind) in enumerate(found, start=1):
        name = f"{r['id']}-{n}.{ext}"
        dest = OUT_DIR / name
        dest.write_bytes(raw)
        a = {"file": f"data/corpus/visual-fix-econ-bm/{name}", "kind": kind,
             "location": location, "r2_key": f"{lane}/{name}"}
        if for_part:
            a["for_part"] = for_part
        if renderer_lane != lane:
            a["r2_key_renderer"] = f"{renderer_lane}/{name}"
        assets.append(a)
    basis = (f"qb_ref_code exact {ref} == HTML h1 ({basis_how}: {qb_rel}); "
             f"question/resource block images only, excl. markscheme x{stats['ms_images_excluded']}"
             f"/answer-space; data={stats['data_imgs']} remote={stats['remote_imgs']}")
    return assets, "high", basis, None, stats


# ---------------------------------------------------------------- PDF render
def norm_text(s):
    return re.sub(r"\s+", " ", s or "").strip().lower()


_pdf_cache = {}


def open_pdf(rel):
    if rel not in _pdf_cache:
        _pdf_cache[rel] = pymupdf.open(ROOT / rel)
    return _pdf_cache[rel]


def caption_pages(doc, kind, num, min_page=1):
    """Pages with a strict caption: 'Figure N:' colon line or standalone heading."""
    caps, hits = [], []
    pat = re.compile(rf"\b{kind}\s*{num}\b")
    cap_pat = re.compile(rf"(?m)(^|\n)\s*{kind}\s*{num}\s*:")
    head_pat = re.compile(rf"(?m)^\s*{kind}\s*{num}\s*$")
    for i, page in enumerate(doc, start=1):
        if i < min_page:
            continue
        t = page.get_text()
        if pat.search(t):
            hits.append(i)
        if cap_pat.search(t) or head_pat.search(t):
            caps.append(i)
    return caps, hits


def find_qstart(doc, r):
    """First page containing the (normalized) stem-title probe."""
    probe = norm_text(r.get("stem_text"))[:30]
    if not probe:
        return 1
    for i, page in enumerate(doc, start=1):
        if probe[:25] in norm_text(page.get_text()):
            return i
    return 1


def render_pdf(r, refs, how_refs):
    """-> (assets, confidence, match_basis, reason_if_none, pages_by_ref)"""
    src = r.get("source") or {}
    pdf_rel = src.get("paper_file") or ""
    if not pdf_rel or not (ROOT / pdf_rel).is_file():
        return [], None, None, "no_local_source_pdf", {}
    doc = open_pdf(pdf_rel)
    min_page = find_qstart(doc, r) if r.get("subject") == "Business Management" else 1
    pages_by_ref = {}
    conf = "high"
    for kind, num in refs:
        caps, hits = caption_pages(doc, kind, num, min_page)
        chosen = caps[0] if caps else (hits[0] if hits else None)
        if chosen is None:
            return [], None, None, f"no_caption_or_hit_page_for_{kind} {num}_in_{pdf_rel}", pages_by_ref
        if not caps:
            conf = "medium"
        pages_by_ref[f"{kind} {num}"] = chosen
    pages = sorted(set(pages_by_ref.values()))
    assets = []
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    lane = LANE[r["subject"]]
    renderer_lane = r.get("canonical_lane") or lane
    kind_asset = "given_data" if r["subject"] == "Economics" else "diagram"
    refmap = "; ".join(f"{ref}=p{pg}" for ref, pg in sorted(pages_by_ref.items()))
    for pno in pages:
        pix = doc[pno - 1].get_pixmap(matrix=pymupdf.Matrix(DPI / 72, DPI / 72))
        name = f"{r['id']}-p{pno}.png"
        dest = OUT_DIR / name
        pix.save(dest)
        if dest.stat().st_size == 0:
            return [], None, None, "render_produced_empty_file", pages_by_ref
        a = {"file": f"data/corpus/visual-fix-econ-bm/{name}", "kind": kind_asset,
             "location": "stem", "page": pno, "r2_key": f"{lane}/{name}"}
        if renderer_lane != lane:
            a["r2_key_renderer"] = f"{renderer_lane}/{name}"
        assets.append(a)
    basis = (f"source PDF {pdf_rel}; refs ({how_refs}): {refmap}; "
             f"exhibit page = first strict caption page (BM bounded below by "
             f"stem-title qstart p{min_page}); {DPI} DPI full-page render")
    return assets, conf, basis, None, pages_by_ref


def econ_refs(r):
    txt = (r.get("stem_text") or "") + " " + " ".join(
        p.get("text", "") if isinstance(p, dict) else str(p) for p in (r.get("parts") or []))
    seen, out = set(), []
    for m in REF_RE.finditer(txt):
        key = (m.group(1), m.group(2))
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def bm_refs(r):
    out = []
    for a in r.get("assets") or []:
        m = re.match(r"\s*(Figure|Table)\s*(\d+)\s*$", str(a.get("ref") or ""))
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def main():
    rows = load_master()
    scope = [(r, scope_category(r)) for r in rows]
    scope = [(r, c) for r, c in scope if c]
    print(f"master records={len(rows)} scope Econ+BM diag-flagged no-usable={len(scope)} "
          f"by subject: {collections.Counter(r['subject'] for r, _ in scope)} "
          f"by cat: {collections.Counter(c for _, c in scope)}", flush=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    corrections, unmatched = [], []
    stats = collections.Counter()
    qb_stats_agg = collections.Counter()
    for r, cat in scope:
        if cat.startswith("embedded-only:source-HTML-local"):
            assets, conf, basis, reason, st = extract_qb6(r)
            qb_stats_agg.update({k: v for k, v in st.items() if isinstance(v, int)})
            if st.get("join_how"):
                stats[f"qb6_join_{st['join_how']}"] += 1
            src_kind = "qb6-html"
            web_kind = "given_data"
        elif cat == "no-asset:source-PDF-local":
            refs = econ_refs(r)
            if not refs:
                assets, conf, basis, reason = [], None, None, "no_figure_table_ref_in_stem_parts"
                pages_by_ref = {}
            else:
                assets, conf, basis, reason, pages_by_ref = render_pdf(r, refs, "stem+parts text")
            src_kind = "pdf-render"
        else:  # figure_ref-only:no-file (BM)
            refs = bm_refs(r)
            if not refs:
                assets, conf, basis, reason = [], None, None, "no_parseable_figure_ref_assets"
                pages_by_ref = {}
            else:
                assets, conf, basis, reason, pages_by_ref = render_pdf(r, refs, "figure_ref assets")
            src_kind = "pdf-render"
        if not assets:
            unmatched.append({"id": r["id"], "subject": r["subject"], "category": cat,
                              "source_kind": src_kind, "reason": reason,
                              "textual_ref": is_textual(r)})
            stats[f"unmatched_{r['subject']}_{src_kind}"] += 1
            continue
        ops = ["append"] if cat == "no-asset:source-PDF-local" else ["replace"]
        corrections.append({
            "id": r["id"], "subject": r["subject"],
            "assets": assets, "ops": ops, "source": src_kind, "confidence": conf,
            "match_basis": basis,
        })
        stats[f"ok_{r['subject']}_{src_kind}"] += 1
        stats[f"assets_{r['subject']}_{src_kind}"] += len(assets)
    corrections.sort(key=lambda c: (c["subject"], c["id"]))
    with CORRECTIONS.open("w", encoding="utf-8") as f:
        for c in corrections:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    UNMATCHED.write_text(json.dumps(unmatched, ensure_ascii=False, indent=1), encoding="utf-8")
    files = sorted(OUT_DIR.glob("*"))
    summary = {
        "scope_records": len(scope),
        "scope_by_subject": dict(collections.Counter(r["subject"] for r, _ in scope)),
        "scope_by_category": dict(collections.Counter(c for _, c in scope)),
        "scope_textual_ref_records": sum(1 for r, _ in scope if is_textual(r)),
        "corrections_records": len(corrections),
        "corrections_textual_ref_records": sum(1 for c in corrections
            if is_textual(next(r for r, _ in scope if r["id"] == c["id"]))),
        "unmatched_records": len(unmatched),
        "unmatched_by_reason": dict(collections.Counter(u["reason"] for u in unmatched)),
        "stats": dict(stats),
        "qb6_aggregate": dict(qb_stats_agg),
        "files_in_out_dir": len(files),
        "files_bytes": sum(p.stat().st_size for p in files),
        "master_sha256_16": hashlib.sha256(MASTER.read_bytes()).hexdigest()[:16],
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
