"""P0 language visuals fix (phase 1): renders + corrections, NO master edit.

Outputs:
  data/corpus/visual-fix-languages/*.png
  data/topicfix/visual-languages_assets.jsonl (corrections for merge lane)
  pipeline/topicfix/visual-languages/upload_manifest.json (key -> local path)
  pipeline/topicfix/visual-languages/build_report.json

Tasks: 34 existing French uploads are handled by upload_r2.py (this
script only inventories them); 16 missing French P2R renders; SportNZ
+ BBC original-web visuals; RV T2 review crops; 7 guiding-only trailing
English asset drops (verified against stems).
"""
from __future__ import annotations

import io
import json
import re
import urllib.request
from pathlib import Path

import pymupdf
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
OUT = ROOT / "data" / "corpus" / "visual-fix-languages"
MASTER = ROOT / "data" / "master" / "questions.jsonl"
UPLOAD_MANIFEST = HERE / "upload_manifest.json"
REPORT = HERE / "build_report.json"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
DPI = 250

# record, pdf (rel to data/corpus/languages/), page, basename
FRENCH16 = [
    ("FRENCHB-HL-2025-05-TZ1-P2R-textA", "french-b/2025-05/m25-french_b_paper_2_reading_comprehension_text_booklet_tz1_hl_french.pdf", 3, "french-b-2025-05-TZ1-HL-P2R-textA-p3.png"),
    ("FRENCHB-HL-2025-05-TZ3-P2R-textA", "french-b/2025-05/m25-french_b_paper_2_reading_comprehension_text_booklet_tz3_hl_french.pdf", 3, "french-b-2025-05-TZ3-HL-P2R-textA-p3.png"),
    ("FRENCHB-HL-2025-05-TZ1-P2R-textC", "french-b/2025-05/m25-french_b_paper_2_reading_comprehension_text_booklet_tz1_hl_french.pdf", 6, "french-b-2025-05-TZ1-HL-P2R-textC-p6.png"),
    ("FRENCHB-HL-2025-05-TZ2-P2R-textC", "french-b/2025-05/m25-french_b_paper_2_reading_comprehension_text_booklet_tz2_hl_french.pdf", 6, "french-b-2025-05-TZ2-HL-P2R-textC-p6.png"),
    ("FRENCHB-HL-2025-05-TZ3-P2R-textC", "french-b/2025-05/m25-french_b_paper_2_reading_comprehension_text_booklet_tz3_hl_french.pdf", 6, "french-b-2025-05-TZ3-HL-P2R-textC-p6.png"),
    ("FRENCHB-SL-2025-05-TZ1-P2R-textC", "french-b/2025-05/m25-french_b_paper_2_reading_comprehension_text_booklet_tz1_sl_french.pdf", 5, "french-b-2025-05-TZ1-SL-P2R-textC-p5.png"),
    ("FRENCHB-SL-2025-05-TZ2-P2R-textC", "french-b/2025-05/m25-french_b_paper_2_reading_comprehension_text_booklet_tz2_sl_french.pdf", 5, "french-b-2025-05-TZ2-SL-P2R-textC-p5.png"),
    ("FRENCHB-SL-2025-05-TZ3-P2R-textC", "french-b/2025-05/m25-french_b_paper_2_reading_comprehension_text_booklet_tz3_sl_french.pdf", 5, "french-b-2025-05-TZ3-SL-P2R-textC-p5.png"),
    ("FRENCHB-HL-2026-05-TZ1-P2R-textC", "french-b/2026-05/m26-french_b_paper_2_reading_comprehension_text_booklet_tz1_hl_french.pdf", 7, "french-b-2026-05-TZ1-HL-P2R-textC-p7.png"),
    ("FRENCHB-HL-2026-05-TZ2-P2R-textC", "french-b/2026-05/m26-french_b_paper_2_reading_comprehension_text_booklet_tz2_hl_french.pdf", 7, "french-b-2026-05-TZ2-HL-P2R-textC-p7.png"),
    ("FRENCHB-HL-2026-05-TZ3-P2R-textC", "french-b/2026-05/m26-french_b_paper_2_reading_comprehension_text_booklet_tz3_hl_french.pdf", 7, "french-b-2026-05-TZ3-HL-P2R-textC-p7.png"),
    ("FRENCHAB-SL-2025-05-TZ1-P2R-textA", "french-ab/2025-05/m25-french_ab_initio_paper_2_reading_comprehension_text_booklet_tz1_sl_french.pdf", 3, "french-ab-2025-05-TZ1-SL-P2R-textA-p3.png"),
    ("FRENCHAB-SL-2025-05-TZ2-P2R-textA", "french-ab/2025-05/m25-french_ab_initio_paper_2_reading_comprehension_text_booklet_tz2_sl_french.pdf", 3, "french-ab-2025-05-TZ2-SL-P2R-textA-p3.png"),
    ("FRENCHAB-SL-2026-05-TZ1-P2R-textB", "french-ab/2026-05/m26-french_ab_initio_paper_2_reading_comprehension_text_booklet_tz1_sl_french.pdf", 4, "french-ab-2026-05-TZ1-SL-P2R-textB-p4.png"),
    ("FRENCHAB-SL-2026-05-TZ2-P2R-textB", "french-ab/2026-05/m26-french_ab_initio_paper_2_reading_comprehension_text_booklet_tz2_sl_french.pdf", 4, "french-ab-2026-05-TZ2-SL-P2R-textB-p4.png"),
    ("FRENCHAB-SL-2026-05-TZ3-P2R-textB", "french-ab/2026-05/m26-french_ab_initio_paper_2_reading_comprehension_text_booklet_tz3_sl_french.pdf", 4, "french-ab-2026-05-TZ3-SL-P2R-textB-p4.png"),
]
SUPPRESSED7 = [
    ("FRENCHB-HL-2026-05-TZ2-P2R-textA", "french-b/2026-05/m26-french_b_paper_2_reading_comprehension_text_booklet_tz2_hl_french.pdf"),
    ("FRENCHB-HL-2026-05-TZ3-P2R-textA", "french-b/2026-05/m26-french_b_paper_2_reading_comprehension_text_booklet_tz3_hl_french.pdf"),
    ("FRENCHAB-SL-2025-11-TZ1-P2R-textB", "french-ab/2025-11/n25-french_ab_initio_paper_2_reading_comprehension_text_booklet_tz1_sl_french.pdf"),
    ("FRENCHAB-SL-2025-11-TZ3-P2R-textB", "french-ab/2025-11/n25-french_ab_initio_paper_2_reading_comprehension_text_booklet_tz3_sl_french.pdf"),
    ("FRENCHAB-SL-2026-05-TZ1-P2R-textC", "french-ab/2026-05/m26-french_ab_initio_paper_2_reading_comprehension_text_booklet_tz1_sl_french.pdf"),
    ("FRENCHAB-SL-2026-05-TZ2-P2R-textC", "french-ab/2026-05/m26-french_ab_initio_paper_2_reading_comprehension_text_booklet_tz2_sl_french.pdf"),
    ("FRENCHAB-SL-2026-05-TZ3-P2R-textC", "french-ab/2026-05/m26-french_ab_initio_paper_2_reading_comprehension_text_booklet_tz3_sl_french.pdf"),
]
TRAILING_DROPS = [
    "ENLL-HL-2025-05-TZ3-P1-text2", "ENLL-SL-2025-05-TZ3-P1-text2",
    "ENLL-HL-2026-05-TZ1-P1-text2", "ENLL-SL-2026-05-TZ1-P1-text2",
    "ENLL-HL-2026-05-TZ3-P1-text2", "ENLL-SL-2026-05-TZ3-P1-text2",
    "PRED-RDA-ENGLL-HLSL-UNK-P1-T1",
]


def fetch(urls: list[str]) -> bytes:
    err = None
    for u in urls:
        try:
            req = urllib.request.Request(u, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            err = e
    raise RuntimeError(f"all fetches failed: {err}")


def save_png(im: Image.Image, name: str, max_w: int = 1600) -> Path:
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    dest = OUT / name
    im.convert("RGB").save(dest, format="PNG", optimize=True)
    return dest


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    master = [json.loads(l) for l in MASTER.read_text(encoding="utf-8").splitlines() if l.strip()]
    by_id: dict[str, list[dict]] = {}
    for r in master:
        by_id.setdefault(r["id"], []).append(r)
    report: dict = {"french16": [], "suppressed7_check": [], "trailing_checks": []}
    uploads: dict[str, str] = {}  # r2_key -> local rel path

    # ---- 34 existing French files (inventory only; upload script uploads)
    fr34 = []
    for r in master:
        if r.get("subject") in ("French B", "French ab initio") and "P2R" in r["id"]:
            for a in r.get("assets") or []:
                f = a.get("file") or ""
                if f.startswith("languages/assets/french"):
                    fr34.append((r["id"], f))
    report["french34_count"] = len(fr34)
    for rid, f in fr34:
        uploads[f"languages/{Path(f).name}"] = f"data/corpus/{f}"

    # ---- render 16 French P2R pages @250dpi full page
    zoom = pymupdf.Matrix(DPI / 72, DPI / 72)
    for rid, pdf_rel, page, base in FRENCH16:
        pdf = ROOT / "data" / "corpus" / "languages" / pdf_rel
        doc = pymupdf.open(pdf)
        pg = doc[page - 1]
        title = (by_id[rid][0].get("stem_text") or "").strip()
        found = norm(title)[:40] in norm(pg.get_text()) if title else False
        pix = pg.get_pixmap(matrix=zoom)
        dest = OUT / base
        pix.save(dest)
        uploads[f"languages/{base}"] = f"data/corpus/visual-fix-languages/{base}"
        report["french16"].append({"id": rid, "pdf": pdf_rel, "page": page,
                                   "title_on_page": found,
                                   "file": base, "bytes": dest.stat().st_size,
                                   "size": [pix.width, pix.height]})
        print(f"FR16 {rid} p{page} title_found={found} {pix.width}x{pix.height} {dest.stat().st_size}B")

    # ---- suppressed 7: verify redaction (title search + Supprimé scan)
    for rid, pdf_rel in SUPPRESSED7:
        pdf = ROOT / "data" / "corpus" / "languages" / pdf_rel
        doc = pymupdf.open(pdf)
        title = (by_id[rid][0].get("stem_text") or "").strip()
        hits = []
        for i, pg in enumerate(doc, start=1):
            t = pg.get_text()
            if norm(title)[:30] in norm(t) or "supprim" in t.lower() or "removed" in t.lower():
                hits.append({"page": i, "title_match": norm(title)[:30] in norm(t),
                             "supprime_match": "supprim" in t.lower()})
        report["suppressed7_check"].append({"id": rid, "pdf": pdf_rel, "hits": hits})
        print(f"SUPPR {rid} hits={hits}")

    # ---- SportNZ campaign visuals (banner GIF first frame + infographic)
    sport = [
        ("ENLL-2025-05-TZ3-P1-text1-web1.png",
         ["https://sportnz.org.nz/media/22fftgpd/itstime.gif?width=1024&height=250",
          "https://web.archive.org/web/20230406033013/https://sportnz.org.nz/media/22fftgpd/itstime.gif?width=1024&height=250"],
         "SportNZ It's Time campaign banner (hero graphic on archived page)"),
        ("ENLL-2025-05-TZ3-P1-text1-web2.png",
         ["https://sportnz.org.nz/media/subl2jx0/itstimeinfographic.jpg?anchor=center&mode=crop&width=530&height=530&rnd=133088296916930000",
          "https://web.archive.org/web/20230406033013/https://sportnz.org.nz/media/subl2jx0/itstimeinfographic.jpg?anchor=center&mode=crop&width=530&height=530&rnd=133088296916930000"],
         "SportNZ It's Time research infographic (linked from archived page)"),
    ]
    for name, urls, desc in sport:
        im = Image.open(io.BytesIO(fetch(urls)))
        if getattr(im, "n_frames", 1) > 1:
            im.seek(0)
        dest = save_png(im, name, max_w=1600)
        uploads[f"english/{name}"] = f"data/corpus/visual-fix-languages/{name}"
        print(f"SPORTNZ {name} {im.size} {dest.stat().st_size}B src={urls[0]}")

    # ---- BBC main photo (og:image from saved original-article HTML)
    bbc_html = (ROOT / "pipeline/topicfix/english-texts/corpus/bbc-sanyal-original.html").read_text(encoding="utf-8", errors="replace")
    m = re.search(r'property="og:image" content="([^"]+)"', bbc_html) or \
        re.search(r'"image":\s*"(https://[^"]+\.(?:jpg|png)[^"]*)"', bbc_html)
    bbc_url = m.group(1).replace("&amp;", "&") if m else ""
    print(f"BBC og:image: {bbc_url[:160]}")
    if bbc_url:
        im = Image.open(io.BytesIO(fetch([bbc_url])))
        dest = save_png(im, "ENLL-2025-11-TZ1-P1-text1-web.png", max_w=1600)
        uploads["english/ENLL-2025-11-TZ1-P1-text1-web.png"] = \
            "data/corpus/visual-fix-languages/ENLL-2025-11-TZ1-P1-text1-web.png"
        print(f"BBC {dest.name} {im.size} {dest.stat().st_size}B")
    report["bbc_og_image"] = bbc_url

    # ---- RV T2 review crops (RV webpage-print tall pages)
    rv_pdf = ROOT / "data/corpus/predicted-humlang/papers/RV-ENGLL-HLSL-M25-P1.pdf"
    doc = pymupdf.open(rv_pdf)
    rz = pymupdf.Matrix(1800 / doc[0].rect.width, 1800 / doc[0].rect.width)
    p1 = doc[0]
    hit = p1.search_for("following is a review")
    y0 = hit[0].y0 - 44 if hit else 600
    pix = p1.get_pixmap(matrix=rz, clip=pymupdf.Rect(p1.rect.x0, y0, p1.rect.x1, p1.rect.y1))
    d1 = OUT / "PRED-RV-ENGLL-HLSL-M25-P1-T2-p1.png"; pix.save(d1)
    uploads["english/PRED-RV-ENGLL-HLSL-M25-P1-T2-p1.png"] = \
        "data/corpus/visual-fix-languages/PRED-RV-ENGLL-HLSL-M25-P1-T2-p1.png"
    p2 = doc[1]
    hit2 = p2.search_for("harmful addiction")
    y1 = hit2[0].y1 + 36 if hit2 else p2.rect.height * 0.4
    pix2 = p2.get_pixmap(matrix=rz, clip=pymupdf.Rect(p2.rect.x0, 0, p2.rect.x1, y1))
    d2 = OUT / "PRED-RV-ENGLL-HLSL-M25-P1-T2-p2.png"; pix2.save(d2)
    uploads["english/PRED-RV-ENGLL-HLSL-M25-P1-T2-p2.png"] = \
        "data/corpus/visual-fix-languages/PRED-RV-ENGLL-HLSL-M25-P1-T2-p2.png"
    print(f"RV T2 p1 {pix.width}x{pix.height} {d1.stat().st_size}B; p2 {pix2.width}x{pix2.height} {d2.stat().st_size}B (hit2={bool(hit2)})")

    # ---- trailing-drop verification (glossary in stem?)
    for rid in TRAILING_DROPS:
        r = by_id[rid][0]
        stem = r.get("stem_text") or ""
        tc = {ph: (ph.lower() in stem.lower()) for ph in
              ("virtuosic: displaying exceptional", "G-force: gravitational",
               "How and to what effect is language used in the text to encourage change",
               "How do text and image work together to create a sense of interest")}
        report["trailing_checks"].append({"id": rid, "stem_phrases": tc,
                                          "assets": [a.get("file") for a in r.get("assets") or []]})
        print(f"TRAIL {rid} glossary_in_stem={tc.get('G-force: gravitational')}")

    UPLOAD_MANIFEST.write_text(json.dumps(uploads, ensure_ascii=False, indent=1), encoding="utf-8")
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"uploads manifest: {len(uploads)} keys")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
