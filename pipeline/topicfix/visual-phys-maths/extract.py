#!/usr/bin/env python3
"""Visual-asset extraction for Physics + Mathematics (phase 1: files only).

Cohort (from pipeline/topicfix/visual-audit/REPORT.md §4, recomputed from
data/master/questions.jsonl): diagram-flagged records with no usable asset
- Physics 475 embedded-only QB6 (source.qb_file HTML, data:image payloads)
- Physics 252 no-asset source-PDF-local (stem_includes_diagram:pN hint)
- Maths AA+AI 621 no-asset source-PDF-local (no @pN hint; page by stem probe)
  with P2/P3 purely-symbolic stems skipped (see maths_should_render).

Writes extracted/rendered PNGs to data/corpus/visual-fix-phys-maths/ and
correction rows to data/topicfix/visual-phys-maths_assets.jsonl.
NO master/site edit. R2 upload is upload_r2.py (separate step).

QB6 join: record.source.qb_file + source.qb_ref_code. Master asset sha256
equals sha256(full data-URI string)[:16] (pipeline/qb6/parse.py) — verified
per record (sequence equality with master assets); NOT sha of decoded bytes.

PDF crop: caption search ("Figure N" in stem) -> drawing/image cluster crop
-> full page @250dpi. Blank/tiny crops fall back to full page.
"""
from __future__ import annotations

import base64
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

import pymupdf
from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data/master/questions.jsonl"
OUT_CORPUS = ROOT / "data/corpus/visual-fix-phys-maths"
OUT_CORRECTIONS = ROOT / "data/topicfix/visual-phys-maths_assets.jsonl"
OUT_STATS = ROOT / "pipeline/topicfix/visual-phys-maths/extract_stats.json"
DPI = 250

VISDATA_STEM = re.compile(
    r"\b(graph|diagram|figure|table|histogram|scatter|box\s*plot|sketch|shown|"
    r"grid|axes|axis|triangle|sector|polygon|argand|cumulative|frequency\s+distribution)\b", re.I)


def flagged(r):
    return any(f.startswith("stem_includes_diagram") or f in ("requires_figure", "given_data_diagram")
               for f in (r.get("review_flags") or []))


def page_hint(r):
    for f in r.get("review_flags") or []:
        m = re.match(r"stem_includes_diagram:p(\d+)$", f)
        if m:
            return int(m.group(1))
    return None


def sanitize(s):
    return re.sub(r"[^A-Za-z0-9._-]", "_", s)


def record_text(r):
    parts = []
    for p in r.get("parts") or []:
        parts.append(p.get("text", "") if isinstance(p, dict) else str(p))
    return (r.get("stem_text") or "") + "\n" + "\n".join(parts)


def alnum(s, keep_cmd=False):
    s = (s or "").lower()
    if keep_cmd:
        s = re.sub(r"\\([a-z]+)", r"\1", s)
    else:
        s = re.sub(r"\\[a-z]+", " ", s)
    return re.sub(r"[^a-z0-9]+", "", s)


def clean_words(s):
    s = (s or "").lower()
    s = re.sub(r"\\([a-z]+)", r"\1", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return [w for w in s.split() if len(w) > 2]


# ---------------- QB6 ----------------

def qb6_images(r):
    """[(data_uri, mime)] in parse.py order (container imgs, no answer-space)."""
    p = ROOT / r["source"]["qb_file"]
    soup = BeautifulSoup(p.read_text(encoding="utf-8", errors="ignore"), "html.parser")
    container = soup.select_one("div.t_qnt_container_full") or soup
    out, seen = [], set()
    for img in container.select("img"):
        if "answer-space" in " ".join(img.get("class") or []):
            continue
        src = img.get("src", "") or ""
        if not src or "answer_space" in src or not src.startswith("data:"):
            continue
        if src in seen:
            continue
        seen.add(src)
        m = re.match(r"data:(image/[\w.+-]+);base64,(.*)$", src, re.S)
        if m:
            out.append((src, m.group(1), m.group(2)))
    return out


EXT = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif",
       "image/svg+xml": "svg", "image/webp": "webp"}


def do_qb6(r, stats, problems):
    imgs = qb6_images(r)
    master_shas = [a.get("sha256") for a in (r.get("assets") or [])]
    got_shas = [hashlib.sha256(src.encode()).hexdigest()[:16] for src, _, _ in imgs]
    if got_shas != master_shas:
        problems.append({"id": r["id"], "kind": "qb6_sha_mismatch",
                         "master": master_shas, "html": got_shas,
                         "qb_file": r["source"].get("qb_file")})
        stats["qb6_mismatch"] += 1
        return None
    exts = []
    assets = []
    for i, (src, mime, b64) in enumerate(imgs, start=1):
        ext = EXT.get(mime, "bin")
        exts.append(ext)
        base = f"{sanitize(r['id'])}-img{i}.{ext}"
        dest = OUT_CORPUS / base
        payload = base64.b64decode(b64)
        dest.write_bytes(payload)
        if ext == "png":
            try:
                with Image.open(dest) as im:
                    if im.width < 8 or im.height < 8:
                        problems.append({"id": r["id"], "kind": "qb6_tiny_image",
                                         "file": base, "size": [im.width, im.height]})
            except Exception as e:
                problems.append({"id": r["id"], "kind": "qb6_unreadable", "file": base, "err": str(e)[:100]})
        assets.append(base)
    stats["qb6_records"] += 1
    stats["qb6_files"] += len(assets)
    return {
        "id": r["id"], "subject": r["subject"],
        "assets": [make_asset(r, b, page=None) for b in assets],
        "source": r["source"].get("qb_file"),
        "confidence": "high",
        "match_basis": (f"qb_ref_code={r['source'].get('qb_ref_code')}; sha256(dataURI)[:16] "
                        f"sequence == master assets ({len(assets)}/{len(assets)}); extraction order preserved"),
    }


def primary_lane(r):
    return "physics" if r["subject"] == "Physics" else "maths"


def make_asset(r, basename, page):
    lane = primary_lane(r)
    asset = {"file": f"data/corpus/visual-fix-phys-maths/{basename}",
             "kind": "diagram", "location": "stem", "page": page,
             "r2_key": f"{lane}/{basename}"}
    canon = r.get("canonical_lane") or ""
    if canon and canon != lane:
        asset["r2_key_alias"] = f"{canon}/{basename}"
    return asset


# ---------------- PDF page finding ----------------

_doc_cache = {}


def get_doc(path):
    if path not in _doc_cache:
        _doc_cache[path] = pymupdf.open(ROOT / path)
    return _doc_cache[path]


def page_alnums(path):
    doc = get_doc(path)
    return [alnum(p.get_text()) for p in doc]


def find_page_maths(r):
    """Return (page_no, method, confidence) or (None, reason, None).

    Heading-primary: pages with a '^<qno>.\\s' heading are scored by stem-probe
    hits (two alnum variants: latex commands kept-as-letters vs removed) plus
    word overlap. This fixes generic-prefix probe collisions (e.g. several
    'The function f is defined by...' questions in one paper).
    """
    pf = (r.get("source") or {}).get("paper_file")
    if not pf or not (ROOT / pf).exists():
        return None, "paper_file_missing", None
    doc = get_doc(pf)
    stem = r.get("stem_text") or ""
    if not stem.strip():
        stem = record_text(r)
    probes = [alnum(stem, True), alnum(stem, False)]
    words = set(clean_words(stem)[:20])
    alnums_keep = page_alnums(pf)
    alnums_drop = [alnum(p.get_text(), False) for p in doc]

    def probe_hit(pg):
        """Longest probe length hitting page pg (either variant), else 0."""
        best = 0
        for pr, pts in ((probes[0], alnums_keep), (probes[1], alnums_drop)):
            if len(pr) < 24:
                continue
            for L in (80, 64, 48, 40, 32, 24):
                if len(pr) >= L and pr[:L] in pts[pg - 1]:
                    best = max(best, L)
                    break
        return best

    def word_score(pg):
        t = alnums_keep[pg - 1]
        return sum(1 for w in words if w in t)

    qno = str(r.get("q_no") or "").strip()
    cand = []
    if qno.isdigit():
        pat = re.compile(rf"^\s*{int(qno)}\.\s", re.M)
        cand = [i + 1 for i, p in enumerate(doc) if pat.search(p.get_text())]
    if cand:
        scored = [(probe_hit(pg) + 3 * word_score(pg), probe_hit(pg), pg) for pg in cand]
        scored.sort(reverse=True)
        top_score, top_probe, top_pg = scored[0]
        conf = "high" if top_probe >= 40 else "med"
        return top_pg, f"heading_probe{top_probe}_score{top_score}", conf
    # no heading: longest-probe search over all pages (best word overlap tie-break)
    for L in (80, 64, 48, 40, 32, 24):
        hits = [i + 1 for i in range(doc.page_count) if probe_hit(i + 1) >= L]
        if hits:
            pg = max(hits, key=lambda p: word_score(p))
            return pg, f"probe{L}", ("high" if L >= 48 else "med")
    if words:
        best = max(((word_score(i + 1), i + 1) for i in range(doc.page_count)), default=(0, None))
        if best[1] and best[0] >= max(3, len(words) // 2):
            return best[1], f"words{best[0]}/{len(words)}", "med"
    return None, "page_not_found", None


def has_next_heading(page_text, r):
    qno = str(r.get("q_no") or "").strip()
    if not qno.isdigit():
        return False
    return bool(re.search(rf"^\s*{int(qno) + 1}\.\s", page_text, re.M))


def continued_same_question(doc, pg, r):
    """True if page pg (1-based) is a continuation of r's question."""
    qno = str(r.get("q_no") or "").strip()
    if not qno.isdigit():
        return False
    txt = doc[pg - 1].get_text()
    if re.search(rf"\(Question\s*{int(qno)}\s+continued\)", txt):
        return True
    prev = doc[pg - 2].get_text() if pg >= 2 else ""
    if "continues on the following page" in prev and not has_next_heading(txt, r):
        return True
    return False


def probe_on_page(r, pf, page_no):
    """True/False/None: stem probe present on hint page."""
    stem = (r.get("stem_text") or "").strip() or record_text(r).strip()
    probe = alnum(stem)
    if len(probe) < 24:
        return None
    doc = get_doc(pf)
    if page_no < 1 or page_no > doc.page_count:
        return False
    return probe[:24] in alnum(doc[page_no - 1].get_text())


# ---------------- PDF crop/render ----------------

def substantive_clusters(page):
    """Clusters of drawing/image rects. Returns list of (rect, ink_area)."""
    pw, ph = page.rect.width, page.rect.height
    rects = []
    for d in page.get_drawings():
        rc = d["rect"]
        if rc.width <= 0 or rc.height <= 0:
            continue
        if rc.width > 0.98 * pw and rc.height > 0.98 * ph:
            continue  # page border
        if rc.height <= 2 and rc.width > 0.8 * pw:
            continue  # separator rule
        rects.append(pymupdf.Rect(rc))
    for img in page.get_images(full=True):
        try:
            for rc in page.get_image_bbox(img):
                rects.append(pymupdf.Rect(rc))
        except Exception:
            pass
    # iterative merge (expand 18pt)
    clusters = []
    for rc in rects:
        cur = pymupdf.Rect(rc)
        merged = True
        rest = []
        for c in clusters:
            if pymupdf.Rect(c.x0 - 18, c.y0 - 18, c.x1 + 18, c.y1 + 18).intersects(cur):
                cur = cur | c
                merged = True
            else:
                rest.append(c)
        rest.append(cur)
        clusters = rest
    out = []
    for c in clusters:
        if c.width >= 60 and c.height >= 40:
            ink = sum(rc.width * rc.height for rc in rects
                      if pymupdf.Rect(c.x0 - 18, c.y0 - 18, c.x1 + 18, c.y1 + 18).intersects(rc))
            out.append((c, ink))
    out.sort(key=lambda x: -x[1])
    return out


def expand_with_text(page, rect, pad=44):
    r = pymupdf.Rect(rect)
    blocks = [pymupdf.Rect(b[:4]) for b in page.get_text("blocks")]
    for _ in range(3):  # flood: grow to include whole intersecting text blocks
        grown = pymupdf.Rect(r.x0 - pad, r.y0 - pad, r.x1 + pad, r.y1 + pad) & page.rect
        new = grown
        for br in blocks:
            if br.intersects(grown):
                new = new | br
        if new == r:
            r = new
            break
        r = new
    r = pymupdf.Rect(r.x0 - 18, r.y0 - 18, r.x1 + 18, r.y1 + 18) & page.rect
    return r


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


def crop_for_page(r, page):
    """Return (rect_or_None, method). None rect = full page."""
    pw, ph = page.rect.width, page.rect.height
    qno_raw = str(r.get("q_no") or "").strip()
    qno_int = int(qno_raw) if qno_raw.isdigit() else None
    q_clip = question_vertical_crop(page, qno_int)
    clusters = substantive_clusters(page)
    if not clusters:
        if q_clip is not None:
            return q_clip, "question_vertical_crop"
        return None, "fullpage_nodrawings"
    # caption search: "Figure N" / "Fig. N" from stem+parts
    txt = record_text(r)
    captions = []
    for m in re.finditer(r"\b(?:Figure|Fig\.?)\s*([A-Za-z0-9]+)", txt):
        captions.append(m.group(0))
    for cap in dict.fromkeys(captions):
        try:
            hits = page.search_for(cap)
        except Exception:
            hits = []
        if hits:
            crect = hits[0]
            above = [c for c, _ in clusters
                     if c.y1 <= crect.y0 + 10 and not (c.x1 < crect.x0 or c.x0 > crect.x1)]
            if above:
                u = above[0]
                for c in above[1:]:
                    u = u | c
                u = u | crect
                return expand_with_text(page, u, pad=22), f"caption_crop[{cap}]"
    if len(clusters) == 1:
        rc = expand_with_text(page, clusters[0][0])
        if q_clip is not None and rc.height > q_clip.height + 40:
            return q_clip, "question_vertical_crop"
        return rc, "cluster_crop"
    # multiple clusters: union of all substantive (e.g. MCQ option graphs)
    u = clusters[0][0]
    for c, _ in clusters[1:]:
        u = u | c
    if u.height > 0.78 * ph or u.width > 0.95 * pw:
        if q_clip is not None:
            return q_clip, "question_vertical_crop"
        return None, "fullpage_multicluster"
    rc = expand_with_text(page, u)
    if q_clip is not None and rc.height > q_clip.height + 40:
        return q_clip, "question_vertical_crop"
    return rc, "multicluster_crop"


def render(path, page_no, rect, dest):
    doc = get_doc(path)
    page = doc[page_no - 1]
    pix = page.get_pixmap(dpi=DPI, clip=rect) if rect is not None else page.get_pixmap(dpi=DPI)
    pix.save(str(dest))
    return pix


def nonwhite_fraction(dest):
    with Image.open(dest) as im:
        g = im.convert("L").resize((max(1, im.width // 4), max(1, im.height // 4)))
        px = list(g.getdata())
    return sum(1 for v in px if v < 240) / max(1, len(px))


def render_pdf_asset(r, page_no, stats):
    """Render one page (crop w/ fallback). Returns (basename, method)."""
    pf = r["source"]["paper_file"]
    doc = get_doc(pf)
    page = doc[page_no - 1]
    rect, method = crop_for_page(r, page)
    base = f"{sanitize(r['id'])}-p{page_no}.png"
    dest = OUT_CORPUS / base
    if rect is not None:
        render(pf, page_no, rect, dest)
        with Image.open(dest) as im:
            ok = im.width >= 200 and im.height >= 150
        if not ok or nonwhite_fraction(dest) < 0.001:
            render(pf, page_no, None, dest)
            method += "->fullpage_tinycrop"
            rect = None
    else:
        render(pf, page_no, None, dest)
    return base, method


# ---------------- cohorts ----------------

def maths_should_render(r):
    paper = str(r.get("paper") or "")
    if paper == "P1":
        return True, "P1_short"
    if VISDATA_STEM.search(r.get("stem_text") or ""):
        return True, "extended_visual_stem"
    return False, "extended_purely_symbolic_skip"


def main():
    rows = [json.loads(l) for l in MASTER.read_text(encoding="utf-8").splitlines() if l.strip()]
    OUT_CORPUS.mkdir(parents=True, exist_ok=True)
    for stale in OUT_CORPUS.glob("*"):  # scoped dir: this lane's outputs only
        if stale.is_file():
            stale.unlink()
    stats = collections.Counter()
    problems = []
    corrections = []
    skipped = []

    phys = [r for r in rows if r.get("subject") == "Physics" and flagged(r)]
    maths = [r for r in rows if r.get("subject") in ("Mathematics AA", "Mathematics AI") and flagged(r)]

    # ---- Physics QB6 embedded ----
    for r in phys:
        ass = r.get("assets") or []
        if ass and ass[0].get("sha256"):
            stats["phys_qb6_cohort"] += 1
            corr = do_qb6(r, stats, problems)
            if corr:
                corrections.append(corr)
            else:
                skipped.append({"id": r["id"], "subject": r["subject"],
                                "reason": "qb6_sha_mismatch_see_problems"})
        elif ass:
            stats["phys_has_local_file_skip"] += 1
            skipped.append({"id": r["id"], "subject": r["subject"],
                            "reason": "already_has_local_file_skip"})

    # ---- Physics PDF ----
    for r in phys:
        if r.get("assets"):
            continue
        stats["phys_pdf_cohort"] += 1
        hint = page_hint(r)
        pf = (r.get("source") or {}).get("paper_file")
        if hint is None or not pf or not (ROOT / pf).exists():
            skipped.append({"id": r["id"], "subject": r["subject"],
                            "reason": f"no_hint_or_pdf hint={hint} pf={pf}"})
            stats["phys_pdf_skipped"] += 1
            continue
        doc = get_doc(pf)
        if hint > doc.page_count:
            skipped.append({"id": r["id"], "subject": r["subject"],
                            "reason": f"hint_page_{hint}_beyond_{doc.page_count}"})
            stats["phys_pdf_skipped"] += 1
            continue
        base, method = render_pdf_asset(r, hint, stats)
        stats[f"phys_pdf_{method.split('[')[0]}"] += 1
        hit = probe_on_page(r, pf, hint)
        conf = "high" if hit else "med"
        basis = f"stem_includes_diagram:p{hint} hint; probe_on_hint_page={hit}; crop={method}"
        assets = [make_asset(r, base, page=hint)]
        # multi-page P2/P3: figure may sit on a continuation page when the hint
        # (question-start) page itself has no substantive drawing cluster.
        if method.startswith("fullpage_nodrawings"):
            for delta in (1, 2):
                pn = hint + delta
                if pn > doc.page_count or not continued_same_question(doc, pn, r):
                    break
                if substantive_clusters(doc[pn - 1]):
                    base2, method2 = render_pdf_asset(r, pn, stats)
                    assets.append(make_asset(r, base2, page=pn))
                    basis += f"; continuation p{pn} crop={method2}"
                    stats["phys_pdf_continuation_page"] += 1
        corrections.append({
            "id": r["id"], "subject": r["subject"],
            "assets": assets,
            "source": pf, "confidence": conf, "match_basis": basis})
        stats["phys_pdf_rendered"] += 1

    # ---- Maths PDF ----
    for r in maths:
        stats["maths_cohort"] += 1
        want, why = maths_should_render(r)
        if not want:
            skipped.append({"id": r["id"], "subject": r["subject"], "reason": why,
                            "paper": r.get("paper")})
            stats["maths_skipped_symbolic"] += 1
            continue
        pg, method, conf = find_page_maths(r)
        if pg is None:
            skipped.append({"id": r["id"], "subject": r["subject"],
                            "reason": f"page_not_found:{method}", "paper": r.get("paper")})
            stats["maths_page_not_found"] += 1
            continue
        stats[f"maths_find_{method}"] += 1
        pf = r["source"]["paper_file"]
        base, cmethod = render_pdf_asset(r, pg, stats)
        stats[f"maths_{cmethod.split('[')[0]}"] += 1
        assets = [make_asset(r, base, page=pg)]
        basis = f"PDF stem probe [{method}] -> p{pg} in {pf}; priority={why}; crop={cmethod}"
        # following-page diagram (grid/graph on next page(s), question continues)
        doc = get_doc(pf)
        txt = record_text(r)
        follows = bool(re.search(r"following (page|grid)|next page|opposite page|on the grid|grid (below|overleaf)", txt, re.I))
        prev_has_cluster = bool(substantive_clusters(doc[pg - 1]))
        for delta in (1, 2):
            pn = pg + delta
            if pn > doc.page_count:
                break
            page_txt = doc[pn - 1].get_text()
            if has_next_heading(page_txt, r):
                break
            if not substantive_clusters(doc[pn - 1]):
                continue
            if prev_has_cluster and not follows and not continued_same_question(doc, pn, r):
                break
            base2, cmethod2 = render_pdf_asset(r, pn, stats)
            assets.append(make_asset(r, base2, page=pn))
            basis += f"; following-page p{pn} crop={cmethod2}"
            stats["maths_following_page"] += 1
            prev_has_cluster = True
        corrections.append({"id": r["id"], "subject": r["subject"], "assets": assets,
                            "source": pf, "confidence": conf, "match_basis": basis})
        stats["maths_rendered"] += 1

    # validation: maths first-asset page must be non-decreasing per paper by q_no
    by_paper = collections.defaultdict(list)
    src_by_id = {r["id"]: r for r in maths}
    for c in corrections:
        r0 = src_by_id.get(c["id"])
        if r0 and str(r0.get("q_no") or "").isdigit():
            by_paper[c["source"]].append((int(r0["q_no"]), c["assets"][0].get("page"), c["id"]))
    inversions = []
    for pf, items in by_paper.items():
        items.sort()
        for (q1, p1, i1), (q2, p2, i2) in zip(items, items[1:]):
            if p1 is not None and p2 is not None and p2 < p1:
                inversions.append({"paper": pf, "from": i1, "to": i2, "pages": [p1, p2]})
    stats["maths_page_inversions"] = len(inversions)
    if inversions:
        problems.append({"kind": "maths_page_inversions", "items": inversions[:20]})

    corrections.sort(key=lambda c: (c["subject"], c["id"]))
    with open(OUT_CORRECTIONS, "w", encoding="utf-8") as fh:
        for c in corrections:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    stats["corrections_records"] = len(corrections)
    stats["corrections_assets"] = sum(len(c["assets"]) for c in corrections)
    out = {"stats": dict(stats), "problems": problems, "skipped": skipped}
    OUT_STATS.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(dict(stats), indent=1))
    print(f"problems={len(problems)} skipped={len(skipped)}")
    print(f"wrote {OUT_CORRECTIONS} + {OUT_STATS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
