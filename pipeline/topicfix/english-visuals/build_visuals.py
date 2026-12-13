"""English visuals phase, census + render + SL expansions (pre-apply).

Reads master + batch1 + previous lane corrections (read-only), renders
250-DPI page PNGs for visual-type English P1 passages into
data/corpus/english-visuals/, writes:
  data/topicfix/english-visuals_expansions.jsonl  (12 SL twin records)
  pipeline/topicfix/english-visuals/census.json
  pipeline/topicfix/english-visuals/render_manifest.json
Apply step is apply_visuals.py (separate, after backup verification).
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
MASTER = ROOT / "data" / "master" / "questions.jsonl"
BATCH1 = ROOT / "data" / "mapping" / "languages" / "questions.jsonl"
CORRECTIONS = ROOT / "data" / "topicfix" / "english-texts_corrections.jsonl"
OUT_DIR = ROOT / "data" / "corpus" / "english-visuals"
EXPANSIONS = ROOT / "data" / "topicfix" / "english-visuals_expansions.jsonl"
DPI = 250

# predicted visual records: id -> (pdf relpath, mode)
# mode "pages": intro..guiding pages (or intro page if no guiding in stem)
PRED_VISUAL = {
    "PRED-RDA-ENGLL-HL-M26-P1-T2": "data/corpus/predicted-humlang/papers/RDA-ENGLL-HL-M26-P1.pdf",
    "PRED-RDA-ENGLL-HLSL-UNK-P1-T1": "data/corpus/predicted-humlang/papers/RDA-ENGLL-HLSL-UNK-P1.pdf",
    "PRED-RDA-ENGLL-HLSL-UNK-P1-T2": "data/corpus/predicted-humlang/papers/RDA-ENGLL-HLSL-UNK-P1.pdf",
    "PRED-RV-ENGLL-HLSL-M25-P1-T1": "data/corpus/predicted-humlang/papers/RV-ENGLL-HLSL-M25-P1.pdf",
}
REDACTED_COMBOS = {"2025-05/TZ1/text1", "2025-05/TZ3/text1", "2025-11/TZ1/text1"}


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def find_pages(pdf: Path, stem: str) -> tuple[int, int]:
    """(intro_pdf_page, guiding_pdf_page) 1-based; guiding falls back to intro+1."""
    doc = pymupdf.open(pdf)
    intro = stem.split("\n\n")[0]
    probe = re.sub(r"^(text \d:\s*)?(\d\.\s*)?", "", norm(intro))[:48]
    guide_probe = ""
    if "Guiding question:" in stem:
        guide_probe = norm(stem.split("Guiding question:")[-1])[:48]
    ip = gp = None
    for i, page in enumerate(doc, start=1):
        t = norm(page.get_text())
        if ip is None and probe and probe[:40] in t:
            ip = i
        if guide_probe and gp is None and guide_probe[:40] in t:
            gp = i
    if ip is None:
        ip = 3  # structural fallback for real papers (text1 starts PDF p3)
    if gp is None or gp < ip:
        gp = ip + 1
    ip = min(max(ip, 1), doc.page_count)
    gp = min(max(gp, ip), doc.page_count)
    return ip, gp


def render_pages(record_id: str, pdf_rel: str, stem: str, crop_brochure: bool = False) -> list[dict]:
    pdf = ROOT / pdf_rel
    doc = pymupdf.open(pdf)
    ip, gp = find_pages(pdf, stem)
    if crop_brochure:
        gp = ip
    zoom = pymupdf.Matrix(DPI / 72, DPI / 72)
    out = []
    for pno in range(ip, gp + 1):
        page = doc[pno - 1]
        clip = None
        if crop_brochure:
            # RV webpage-print: crop intro line -> Text 2 heading (brochure
            # images stacked between). Tall raster page: render at ~2000px
            # wide instead of literal 250 DPI (would exceed PNG limits).
            iys = page.search_for("following is a digital brochure")
            tys = page.search_for("following is a review")
            if iys and tys:
                clip = pymupdf.Rect(page.rect.x0, max(page.rect.y0, iys[0].y0 - 34),
                                    page.rect.x1, min(page.rect.y1, tys[0].y0 - 12))
                zoom = pymupdf.Matrix(2000 / page.rect.width, 2000 / page.rect.width)
        pix = page.get_pixmap(matrix=zoom, clip=clip)
        name = f"{record_id}-p{pno}.png"
        dest = OUT_DIR / name
        pix.save(dest)
        out.append({"file": f"data/corpus/english-visuals/{name}",
                    "kind": "visual_stimulus", "location": "stem",
                    "page": pno, "bytes": dest.stat().st_size,
                    "width": pix.width, "height": pix.height})
    return out


def is_visual(rec: dict) -> bool:
    return "visual_stimulus" in (rec.get("review_flags") or [])


def main() -> int:
    master = load_jsonl(MASTER)
    batch = load_jsonl(BATCH1)
    corrections = load_jsonl(CORRECTIONS)
    corr_by_prov = {c["prov"]: c for c in corrections}
    master_eng = [r for r in master if "english" in (r.get("subject") or "").lower()]
    batch_eng = [r for r in batch if "english" in (r.get("subject") or "").lower()]
    master_by_id = {r["id"]: r for r in master}
    batch_by_id = {r["id"]: r for r in batch}

    # ---------- census
    def counts(rows):
        return Counter((r["subject"], r["course"], r["paper"]) for r in rows)

    census = {
        "master_counts": {str(k): v for k, v in sorted(counts(master_eng).items())},
        "batch1_counts": {str(k): v for k, v in sorted(counts(batch_eng).items())},
    }
    collapsed = []
    for r in master_eng:
        if r.get("dup_group_size", 0) and r["dup_group_size"] > 1:
            sl_ids = [s["id"] for s in r.get("sources", []) if s.get("course") == "SL"]
            collapsed.append({"master_id": r["id"], "course": r["course"],
                              "dup_group_size": r["dup_group_size"],
                              "sl_twins_in_sources": sl_ids,
                              "flags": r.get("review_flags")})
    census["collapsed_dup_records"] = collapsed
    census["visual_inventory_master_p1"] = [
        {"id": r["id"], "course": r["course"], "text_type": (r.get("facets") or {}).get("text_type"),
         "visual_flag": is_visual(r)}
        for r in master_eng if r.get("paper") == "1"]

    # ---------- renders for existing master visual records (HL + predicted)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, list[dict]] = {}
    for r in master_eng:
        if r.get("paper") != "1":
            continue
        combo = f"{r.get('session')}/{r.get('tz')}/{r.get('q_no')}"
        if r["id"] in PRED_VISUAL:
            entries = render_pages(r["id"], PRED_VISUAL[r["id"]], r.get("stem_text") or "",
                                   crop_brochure=r["id"].startswith("PRED-RV"))
            manifest[r["id"]] = entries
        elif is_visual(r) and combo not in REDACTED_COMBOS:
            pdf_rel = f"data/corpus/languages/english-ll/{r['session']}/" + \
                (r.get("source") or {}).get("paper_file", "")
            if (ROOT / pdf_rel).is_file():
                manifest[r["id"]] = render_pages(r["id"], pdf_rel, r.get("stem_text") or "")
            else:
                print(f"WARN no pdf for {r['id']}: {pdf_rel}")

    # ---------- SL twins for collapsed HL records
    twins = []
    for rec in collapsed:
        hl = master_by_id[rec["master_id"]]
        if hl["course"] != "HL" or hl.get("paper") != "1":
            continue
        for sl_id in rec["sl_twins_in_sources"]:
            if sl_id in master_by_id:
                continue  # already expanded (split lane)
            bsl = batch_by_id[sl_id]
            twin = json.loads(json.dumps(hl))  # deep clone HL master shape
            twin["id"] = sl_id
            twin["course"] = "SL"
            twin["topic_codes"] = bsl.get("topic_codes") or hl.get("topic_codes")
            twin["topic_confidence"] = bsl.get("topic_confidence", twin.get("topic_confidence"))
            corr = corr_by_prov.get(sl_id)
            if corr:
                twin["stem_text"] = corr["stem_text_full"]
            twin["source"] = dict(bsl.get("source") or {})
            if "english_texts_restore" in (hl.get("source") or {}):
                twin["source"]["english_texts_restore"] = hl["source"]["english_texts_restore"]
            twin["facets"] = bsl.get("facets") or hl.get("facets")
            sl_src = [s for s in hl.get("sources", []) if s.get("course") == "SL"]
            twin["sources"] = sl_src
            twin["canonical_source"] = sl_src[0] if sl_src else twin["canonical_source"]
            twin["dup_group_size"] = 1
            flags = list(twin.get("review_flags") or [])
            if "english_visuals_sl_expansion" not in flags:
                flags.append("english_visuals_sl_expansion")
            twin["review_flags"] = flags
            twins.append(twin)

    # renders for twins (from their SL PDFs)
    for twin in twins:
        if "visual_stimulus" in (twin.get("review_flags") or []):
            pdf_rel = f"data/corpus/languages/english-ll/{twin['session']}/" + \
                (twin.get("source") or {}).get("paper_file", "")
            if (ROOT / pdf_rel).is_file():
                manifest[twin["id"]] = render_pages(twin["id"], pdf_rel,
                                                    twin.get("stem_text") or "")
            else:
                print(f"WARN no pdf for twin {twin['id']}: {pdf_rel}")
        # attach assets
        entries = manifest.get(twin["id"], [])
        twin["assets"] = [{k: e[k] for k in ("file", "kind", "location", "page")}
                          for e in entries]

    census["sl_twins_created"] = [t["id"] for t in twins]
    census["render_manifest_records"] = sorted(manifest.keys())
    census["render_file_count"] = sum(len(v) for v in manifest.values())

    with EXPANSIONS.open("w", encoding="utf-8") as f:
        for t in twins:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    (HERE / "census.json").write_text(json.dumps(census, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    (HERE / "render_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"twins={len(twins)} {[t['id'] for t in twins]}")
    print(f"rendered records={len(manifest)} files={census['render_file_count']}")
    for rid, entries in sorted(manifest.items()):
        print(f"  {rid}: {[(e['file'].split('/')[-1], e['width'], e['height'], e['bytes']) for e in entries]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
