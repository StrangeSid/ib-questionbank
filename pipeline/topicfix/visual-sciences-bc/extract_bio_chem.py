#!/usr/bin/env python3
"""Bio+Chem diagram asset extraction (phase 1: files + corrections, NO master edit).

Scope (from pipeline/topicfix/visual-audit/REPORT.md §4 + audit_visuals.py
categorize()): Biology + Chemistry records in data/master/questions.jsonl that are
diagram-flagged (review_flags stem_includes_diagram* / requires_figure /
given_data_diagram) and have no usable asset:
  - embedded_sha-only assets with a local QB6 source HTML
    (embedded-only:source-HTML-local; Bio 457 / Chem 364 in audit snapshot)
  - no assets with a local source PDF
    (no-asset:source-PDF-local; Bio 356 / Chem 140)
This superset includes the §B textual-ref subset (Bio 624 / Chem 122 gap).

QB6_HTML: join via source.qb_ref_code == HTML <h1> "Question <code>" (exact).
  Extract data:image (and remote http) <img> payloads from question/resource
  blocks only (t_qn_q_resource -> stem; t_qn_question_content label -> part),
  excluding markscheme blocks and answer-space images. Master sha256 does NOT
  join to payload sha (audit-verified), so ref-code is the join.
PDF_RENDER: source.paper_file (fallback: corpus PDF basename index, then
  data/mapping/sciences/papers.json), page from stem_includes_diagram:pN flag.
  Render 250 DPI; crop to Figure-caption band or large raster-image bbox when
  locatable, else full page.

Outputs:
  data/corpus/visual-fix-bio-chem/<record-id>-<n>.<ext>
  data/topicfix/visual-bio-chem_assets.jsonl   (corrections, MCQ first)
  pipeline/topicfix/visual-sciences-bc/unmatched.json
  pipeline/topicfix/visual-sciences-bc/extract_summary.json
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
OUT_DIR = ROOT / "data/corpus/visual-fix-bio-chem"
CORRECTIONS = ROOT / "data/topicfix/visual-bio-chem_assets.jsonl"
UNMATCHED = HERE / "unmatched.json"
SUMMARY = HERE / "extract_summary.json"
PAPERS_JSON = ROOT / "data/mapping/sciences/papers.json"
DPI = 250
SUBJECTS = ("Biology", "Chemistry")
LANE = {"Biology": "biology", "Chemistry": "chemistry"}
EXT_BY_MIME = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif",
               "image/webp": "webp", "image/svg+xml": "svg", "image/bmp": "bmp"}
TEXTUAL_REF = re.compile(
    r"\b(figure|fig\.|diagram|graph|chart|table|photograph|photo|image|"
    r"cartoon|map|illustration|picture|schéma|graphique|carte)\b", re.I)


def load_master():
    return [json.loads(l) for l in MASTER.read_text(encoding="utf-8").splitlines() if l.strip()]


def is_diag(r):
    return any(f.startswith("stem_includes_diagram") or f in ("requires_figure", "given_data_diagram")
               for f in (r.get("review_flags") or []))


def page_hint(r):
    for f in r.get("review_flags") or []:
        m = re.match(r"stem_includes_diagram:p(\d+)$", f)
        if m:
            return int(m.group(1))
    return None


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
    """audit_visuals.categorize() restricted to Bio/Chem targets; None if out of scope."""
    if r.get("subject") not in SUBJECTS or not is_diag(r):
        return None
    ass = r.get("assets") or []
    if not ass:
        return "no-asset:source-PDF-local"  # existence verified later
    if all(a.get("kind") == "figure_ref" for a in ass):
        return None
    if {asset_class(a) for a in ass} == {"embedded_sha"}:
        qf = (r.get("source") or {}).get("qb_file")
        if qf and (ROOT / qf).exists():
            return "embedded-only:source-HTML-local"
        return None
    return None


def is_textual(r):
    txt = (r.get("stem_text") or "") + " " + " ".join(
        p.get("text", "") if isinstance(p, dict) else str(p) for p in (r.get("parts") or []))
    return bool(TEXTUAL_REF.search(txt))


def is_mcq(r):
    return str(r.get("paper") or "") in ("1A", "1B", "1") or r.get("type") == "mcq"


def b64decode_padded(s):
    b = re.sub(r"\s+", "", s)
    b += "=" * (-len(b) % 4)
    return base64.b64decode(b)


def pil_ok(raw):
    """(size, fmt) if the image fully loads; (header_size, fmt) if only the
    header parses (corrupt/truncated payload); (None, '') otherwise."""
    try:
        im = Image.open(io.BytesIO(raw))
        size, fmt = im.size, (im.format or "").lower()
    except Exception:
        return None, ""
    try:
        im.load()
        return size, fmt
    except Exception:
        return size, fmt + ":corrupt"


def salvage_image(raw):
    """Re-encode a truncated-but-mostly-intact image; None if unrecoverable."""
    from PIL import ImageFile
    old = ImageFile.LOAD_TRUNCATED_IMAGES
    ImageFile.LOAD_TRUNCATED_IMAGES = True
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
        im = im.convert("RGB") if im.mode not in ("RGB", "RGBA", "L", "P") else im
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None
    finally:
        ImageFile.LOAD_TRUNCATED_IMAGES = old


# ---------------------------------------------------------------- QB6 index
_qb6_index = {}


def qb6_index_for(qb_file_rel):
    """ref_code -> relpath for the subject dir containing qb_file_rel (built lazily)."""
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


def parent_ref_candidates(ref):
    """Ancestor ref codes for a part node, most specific first.
    e.g. 19M.2.HL.TZ1.3a.i -> [19M.2.HL.TZ1.3a, 19M.2.HL.TZ1.3];
         19M.2.HL.TZ1.2d.i -> [19M.2.HL.TZ1.2d, 19M.2.HL.TZ1.2]"""
    m = re.match(r"^(.*\.)(\d+)(.*)$", ref or "")
    if not m:
        return []
    prefix, qno, rest = m.group(1), m.group(2), m.group(3)
    cands = []
    if rest:
        segs = rest.lstrip(".").split(".")
        # drop trailing dotted segments one by one (3a.i -> 3a -> 3)
        for k in range(len(segs) - 1, 0, -1):
            cands.append(prefix + qno + ".".join(segs[:k]))
        # compact suffix forms: 2di -> 2d ; 5dii -> 5d (whole is qno alone)
        letters = re.match(r"^([a-z]+)", segs[0]) if segs else None
        if letters and len(letters.group(1)) > 1:
            cands.append(prefix + qno + letters.group(1)[:1])
    cands.append(prefix + qno)
    # Paper-letter variants: P1B part nodes sometimes hang off the plain
    # paper-1 whole node (19M.1B.SL.TZ1.2d.i -> 19M.1.SL.TZ1.2).
    toks = ref.split(".")
    if len(toks) >= 5 and re.match(r"^\d+[AB]$", toks[1]):
        toks[1] = toks[1].rstrip("AB")
        variant = ".".join(toks)
        for v in parent_ref_candidates(variant):
            cands.append(v)
    out = []
    for c in cands:
        if c != ref and c not in out:
            out.append(c)
    return out


def collect_images(container, r, stats, label_prefixes=None):
    """Images from resource + question-content blocks (excl. markscheme/answer-space).
    label_prefixes=None: all labelled blocks included (own node).
    Otherwise only content blocks whose cleaned label is a prefix of one of the
    given norms (parent node: shared resource + this part's block)."""
    blocks = container.find_all(
        lambda t: t.name == "div" and ({"t_qn_q_resource", "t_qn_question_content"} & set(t.get("class") or [])))
    found, seen = [], set()
    for block in blocks:
        classes = set(block.get("class") or [])
        if "t_qn_q_resource" in classes:
            location, for_part = "stem", None
        else:
            lab_node = block.select_one("div.qn_code_number")
            lab = lab_node.get_text(" ", strip=True) if lab_node else ""
            cleaned = norm_label(lab)
            if cleaned:
                if label_prefixes is not None and not any(
                        p.startswith(cleaned) or cleaned.startswith(p) for p in label_prefixes):
                    # Parent mode: sibling-part block carrying the shared
                    # stimulus (e.g. table in (a.ii) for record part (b)).
                    location, for_part = "stem", None
                else:
                    location, for_part = "part", master_part_label(r, cleaned)
            else:
                # Unlabelled block = stem (own node) or parent whole-question
                # stem block (parent mode): shared stimulus, include as stem.
                location, for_part = "stem", None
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
            if fmt.endswith(":corrupt"):
                salv = salvage_image(raw)
                if salv:
                    raw, ext = salv, "png"
                    stats["salvaged_imgs"] = stats.get("salvaged_imgs", 0) + 1
                else:
                    stats["corrupt_imgs"] = stats.get("corrupt_imgs", 0) + 1
                    continue
            if not ext:
                ext = {"png": "png", "jpeg": "jpg", "gif": "gif", "webp": "webp",
                       "bmp": "bmp"}.get(fmt.split(":")[0], "png")
            digest = hashlib.sha256(raw).hexdigest()
            if digest in seen:
                stats["dup_bytes_skipped"] += 1
                continue
            seen.add(digest)
            found.append((raw, ext, location, for_part))
    return found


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
    container = soup.select_one("div.t_qnt_container_full") or soup
    for ms in container.select("div.qc_markscheme"):
        stats["ms_images_excluded"] += sum(
            1 for i in ms.select("img") if (i.get("src") or "").startswith("data:image"))
    found = collect_images(container, r, stats)
    confidence, basis_extra = "high", ""
    if not found:
        # Bare part nodes often carry no resource themselves: the shared
        # stimulus lives on the parent whole-question node. Derive ancestor
        # ref codes from this record's own exact ref and take its resource
        # images (stem) + this part's labelled-block images.
        part_norms = [norm_label(str(p.get("label"))) for p in (r.get("parts") or [])
                      if isinstance(p, dict) and p.get("label")]
        if not part_norms:
            m = re.match(r"^.*\.\d+(.*)$", ref)
            if m and m.group(1):
                part_norms = [norm_label(m.group(1))]
        idx = qb6_index_for(qb_rel)
        for cand in parent_ref_candidates(ref):
            hit = idx.get(cand)
            if not hit:
                continue
            psoup = BeautifulSoup((ROOT / hit).read_text(encoding="utf-8", errors="ignore"), "html.parser")
            pcont = psoup.select_one("div.t_qnt_container_full") or psoup
            pfound = collect_images(pcont, r, stats, label_prefixes=part_norms or None)
            if pfound:
                found = pfound
                confidence = "medium"
                basis_extra = (f"; own node has no question images, shared stem from parent "
                               f"whole-question node {cand} ({hit}) resource/part blocks")
                qb_rel = hit
                break
    if not found:
        reason = "ref_code_exact_but_no_question_images"
        if stats.get("corrupt_imgs"):
            reason = "ref_code_exact_but_payloads_corrupt_unrecoverable"
        return [], None, None, reason, stats
    assets = []
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for n, (raw, ext, location, for_part) in enumerate(found, start=1):
        name = f"{r['id']}-{n}.{ext}"
        dest = OUT_DIR / name
        dest.write_bytes(raw)
        a = {"file": f"data/corpus/visual-fix-bio-chem/{name}", "kind": "diagram",
             "location": location, "r2_key": f"{LANE[r['subject']]}/{name}"}
        if for_part:
            a["for_part"] = for_part
        assets.append(a)
    basis = (f"qb_ref_code exact {ref} == HTML h1 ({basis_how}: {qb_rel}){basis_extra}; "
             f"question/resource block images only, excl. markscheme x{stats['ms_images_excluded']}"
             f"/answer-space; data={stats['data_imgs']} remote={stats['remote_imgs']}"
             f" corrupt={stats.get('corrupt_imgs', 0)} salvaged={stats.get('salvaged_imgs', 0)}")
    return assets, confidence, basis, None, stats


# ---------------------------------------------------------------- PDF render
def pdf_index():
    idx = {}
    for p in (ROOT / "data/corpus").rglob("*.pdf"):
        idx.setdefault(p.name, str(p.relative_to(ROOT)))
    return idx


_PAPERS = None


def papers_lookup(r):
    global _PAPERS
    if _PAPERS is None:
        try:
            _PAPERS = json.loads(PAPERS_JSON.read_text(encoding="utf-8"))
        except Exception:
            _PAPERS = []
    for e in _PAPERS:
        if e.get("role") == "paper" and e.get("subject") == r.get("subject") \
                and e.get("level") == r.get("course") and str(e.get("paper")) == str(r.get("paper")) \
                and e.get("session") == r.get("session") and e.get("tz") == r.get("tz"):
            return e.get("filename")
    return None


def resolve_pdf(r, idx):
    src = r.get("source") or {}
    cands = []
    for k in ("paper_file", "qb_file", "ms_file"):
        v = src.get(k)
        if v and str(v).endswith(".pdf"):
            cands.append(str(v))
    for c in cands:
        if (ROOT / c).is_file():
            return c, "source.paper_file"
        hit = idx.get(Path(c).name)
        if hit:
            return hit, "corpus basename index for source.paper_file"
    hit = papers_lookup(r)
    if hit and (ROOT / hit).is_file():
        return hit, "papers.json (subject/level/paper/session/tz, role=paper)"
    return None, None


def question_vertical_crop(page, qno):
    """Crop strictly to question `qno` vertical y-bounds (`qno.` to before `next_qno.`)."""
    if qno is None:
        return None
    pw, ph = page.rect.width, page.rect.height
    words = page.get_text("words")
    lines = {}
    for w in words:
        lines.setdefault((w[5], w[6]), []).append(w)
    line_list = []
    for ws in lines.values():
        ws.sort(key=lambda x: x[0])
        txt = " ".join(x[4] for x in ws)
        line_list.append((min(x[1] for x in ws), min(x[0] for x in ws),
                          max(x[3] for x in ws), max(x[2] for x in ws), txt))
    line_list.sort()
    q_y0 = next_y0 = None
    for y0, x0, y1, x1, txt in line_list:
        if y0 < 40 or y0 > ph - 35:
            continue
        m = re.match(r"^(\d{1,2})\.(?:\s|$)", txt.strip())
        if m and x0 < 115:
            num = int(m.group(1))
            if num == qno and q_y0 is None:
                q_y0 = y0
            elif q_y0 is not None and num > qno and y0 > q_y0 + 12:
                next_y0 = y0
                break
            elif q_y0 is None and num > qno:
                next_y0 = y0
                break
    if q_y0 is None and next_y0 is None:
        return None
    top = max(38.0, (q_y0 - 8.0) if q_y0 is not None else 42.0)
    bot = min(ph - 38.0, (next_y0 - 10.0) if next_y0 is not None else ph - 42.0)
    if bot - top < 40:
        return None
    content_y1 = top + 40
    for y0, x0, y1, x1, txt in line_list:
        if y0 >= top and y1 <= bot:
            if re.match(r"^(?:Turn over|–\s*\d+\s*–|\d{4}\s*[–-]\s*\d{4})", txt.strip(), re.I):
                continue
            content_y1 = max(content_y1, y1)
    for d in page.get_drawings():
        rc = d["rect"]
        if rc.width > 0.98 * pw and rc.height > 0.98 * ph:
            continue
        if rc.y0 >= top - 4 and rc.y1 <= bot + 4 and rc.height > 2:
            content_y1 = max(content_y1, min(bot, rc.y1))
    for img in page.get_images(full=True):
        try:
            for rc in page.get_image_bbox(img):
                if rc.y0 >= top - 4 and rc.y1 <= bot + 4:
                    content_y1 = max(content_y1, min(bot, rc.y1))
        except Exception:
            pass
    bot = min(bot, content_y1 + 14.0)
    return pymupdf.Rect(18.0, top, pw - 18.0, bot)


def render_pdf(r, idx):
    """-> (assets, confidence, match_basis, reason_if_none)"""
    pdf_rel, how = resolve_pdf(r, idx)
    if not pdf_rel:
        return [], None, None, "no_local_source_pdf"
    pno = page_hint(r)
    page_basis = f"flag stem_includes_diagram:p{pno}"
    doc = pymupdf.open(ROOT / pdf_rel)
    if pno is None:
        # fallback: locate by stem probe text on each page
        probe = re.sub(r"\s+", " ", (r.get("stem_text") or "")).strip().lower()[:40]
        pno = None
        for i, page in enumerate(doc, start=1):
            if probe and probe[:32] in re.sub(r"\s+", " ", page.get_text()).lower():
                pno = i
                break
        page_basis = "stem-text page search (no @pN flag)"
        if pno is None:
            return [], None, None, "no_page_hint_and_stem_not_found_in_pdf"
    if pno > doc.page_count:
        return [], None, None, f"page_hint_p{pno}_beyond_pdf_pages_{doc.page_count}"
    page = doc[pno - 1]
    clip, mode = None, "full-page"
    qno_raw = str(r.get("q_no") or "").strip()
    qno_int = int(qno_raw) if qno_raw.isdigit() else None
    q_clip = question_vertical_crop(page, qno_int)
    # (a) Figure caption band
    caps = page.search_for("Figure")
    cap_rects = []
    if caps:
        blocks = page.get_text("blocks")
        for rect in caps:
            for b in blocks:
                if abs(b[1] - rect.y0) < 6 and re.search(r"\bFigure\b", b[4]):
                    rc = pymupdf.Rect(b[0], b[1], b[2], b[3])
                    if q_clip is None or (rc.y0 >= q_clip.y0 - 10 and rc.y1 <= q_clip.y1 + 10):
                        cap_rects.append(rc)
                    break
    if cap_rects:
        y0 = max(page.rect.y0 + 12, min(c.y0 for c in cap_rects) - 340)
        y1 = min(page.rect.y1 - 12, max(c.y1 for c in cap_rects) + 16)
        if q_clip is not None:
            y0 = max(y0, q_clip.y0)
            y1 = min(y1, q_clip.y1)
        clip = pymupdf.Rect(page.rect.x0 + 18, y0, page.rect.x1 - 18, y1)
        mode = "figure-caption-crop"
    else:
        # (b) large raster image bbox (exclude header logos; restrict to question band if known)
        page_area = page.rect.width * page.rect.height
        cands = []
        for info in page.get_image_info(xrefs=True):
            bbox = pymupdf.Rect(info["bbox"])
            area = bbox.width * bbox.height
            if area >= 0.06 * page_area and bbox.height >= 50 and not (bbox.y0 < 70 and bbox.height < 45):
                if q_clip is None or (bbox.y0 >= q_clip.y0 - 10 and bbox.y1 <= q_clip.y1 + 10):
                    cands.append(bbox)
        if cands:
            clip = pymupdf.Rect(min(c.x0 for c in cands), min(c.y0 for c in cands),
                                max(c.x1 for c in cands), max(c.y1 for c in cands))
            clip.x0 = max(page.rect.x0, clip.x0 - 12); clip.y0 = max(page.rect.y0, clip.y0 - 12)
            clip.x1 = min(page.rect.x1, clip.x1 + 12); clip.y1 = min(page.rect.y1, clip.y1 + 12)
            mode = "image-bbox-crop"
        elif q_clip is not None:
            clip = q_clip
            mode = "question-vertical-crop"
    zoom = pymupdf.Matrix(DPI / 72, DPI / 72)
    pix = page.get_pixmap(matrix=zoom, clip=clip)
    name = f"{r['id']}-1.png"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUT_DIR / name
    pix.save(dest)
    if dest.stat().st_size == 0:
        return [], None, None, "render_produced_empty_file"
    parts = r.get("parts") or []
    if len(parts) == 1 and isinstance(parts[0], dict) and parts[0].get("label") \
            and norm_label(str(parts[0]["label"])) != "whole":
        location, for_part = "part", str(parts[0]["label"])
    else:
        location, for_part = "stem", None
    a = {"file": f"data/corpus/visual-fix-bio-chem/{name}", "kind": "diagram",
         "location": location, "page": pno, "r2_key": f"{LANE[r['subject']]}/{name}"}
    if for_part:
        a["for_part"] = for_part
    confidence = "high" if mode != "full-page" else "medium"
    basis = (f"source PDF {pdf_rel} ({how}); page {pno} via {page_basis}; "
             f"250 DPI render, crop={mode} ({pix.width}x{pix.height})")
    return [a], confidence, basis, None


def main():
    rows = load_master()
    idx = pdf_index()
    scope = [(r, scope_category(r)) for r in rows]
    scope = [(r, c) for r, c in scope if c]
    print(f"master records={len(rows)} scope Bio+Chem diag-flagged no-usable={len(scope)} "
          f"by subject: {collections.Counter(r['subject'] for r, _ in scope)} "
          f"by cat: {collections.Counter(c for _, c in scope)}", flush=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    corrections, unmatched = [], []
    stats = collections.Counter()
    qb_stats_agg = collections.Counter()
    for r, cat in scope:
        if cat.startswith("embedded"):
            assets, conf, basis, reason, st = extract_qb6(r)
            qb_stats_agg.update(st)
            src_kind = "qb6-html"
        else:
            assets, conf, basis, reason = render_pdf(r, idx)
            src_kind = "pdf-render"
            if assets and "crop=image-bbox-crop" in (basis or ""):
                stats["crop_image_bbox"] += 1
            elif assets and "crop=figure-caption-crop" in (basis or ""):
                stats["crop_figure_caption"] += 1
            elif assets:
                stats["crop_full_page"] += 1
        if not assets:
            unmatched.append({"id": r["id"], "subject": r["subject"], "category": cat,
                              "source_kind": src_kind, "reason": reason,
                              "textual_ref": is_textual(r), "mcq": is_mcq(r)})
            stats[f"unmatched_{r['subject']}_{src_kind}"] += 1
            continue
        corrections.append({
            "id": r["id"], "subject": r["subject"],
            "assets": assets, "source": src_kind, "confidence": conf,
            "match_basis": basis,
            "_sort": (0 if is_mcq(r) else 1, r["subject"], r["id"]),
            "_textual": is_textual(r), "_cat": cat, "_mcq": is_mcq(r),
        })
        stats[f"ok_{r['subject']}_{src_kind}"] += 1
        stats[f"assets_{r['subject']}_{src_kind}"] += len(assets)
    corrections.sort(key=lambda c: c["_sort"])
    n_textual_ok = sum(1 for c in corrections if c.pop("_textual"))
    n_textual_scope = sum(1 for r, _ in scope if is_textual(r))
    for c in corrections:
        c.pop("_sort", None); c.pop("_cat", None); c.pop("_mcq", None)
    with CORRECTIONS.open("w", encoding="utf-8") as f:
        for c in corrections:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    UNMATCHED.write_text(json.dumps(unmatched, ensure_ascii=False, indent=1), encoding="utf-8")
    files = sorted(OUT_DIR.glob("*"))
    summary = {
        "scope_records": len(scope),
        "scope_by_subject": dict(collections.Counter(r["subject"] for r, _ in scope)),
        "scope_by_category": dict(collections.Counter(c for _, c in scope)),
        "scope_textual_ref_records": n_textual_scope,
        "corrections_records": len(corrections),
        "corrections_textual_ref_records": n_textual_ok,
        "unmatched_records": len(unmatched),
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
