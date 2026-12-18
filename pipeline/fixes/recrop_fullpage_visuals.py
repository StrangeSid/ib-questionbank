#!/usr/bin/env python3
"""Re-crop full-page visual-fix Bio/Chem and Phys/Maths PNGs to question bounds
and extract single-question crops for the 9 zero-asset visual-option P1A MCQs.

Reuses question_vertical_crop() from visual-sciences-bc/extract_bio_chem.py
and visual-phys-maths/extract.py; writes updated PNGs in place and logs
re-cropped R2 keys to data/topicfix/recrop_manifest.json.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path
import pymupdf

ROOT = Path(__file__).resolve().parents[2]
MASTER = ROOT / "data" / "master" / "questions.jsonl"
BC_CORR = ROOT / "data" / "topicfix" / "visual-bio-chem_assets.jsonl"
PM_CORR = ROOT / "data" / "topicfix" / "visual-phys-maths_assets.jsonl"
OUT_MANIFEST = ROOT / "data" / "topicfix" / "recrop_manifest.json"

spec_bc = importlib.util.spec_from_file_location(
    "extract_bio_chem", ROOT / "pipeline/topicfix/visual-sciences-bc/extract_bio_chem.py"
)
ebc = importlib.util.module_from_spec(spec_bc)
spec_bc.loader.exec_module(ebc)

spec_pm = importlib.util.spec_from_file_location(
    "extract_phys_maths", ROOT / "pipeline/topicfix/visual-phys-maths/extract.py"
)
epm = importlib.util.module_from_spec(spec_pm)
spec_pm.loader.exec_module(epm)


def load_master_by_id():
    out = {}
    for line in MASTER.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["id"]] = r
    return out


def main():
    by_id = load_master_by_id()
    recropped = []  # {"id", "file", "r2_key", "kind", "location", "page"}
    bc_rows = [json.loads(l) for l in BC_CORR.read_text(encoding="utf-8").splitlines() if l.strip()]
    bc_updated = 0
    for row in bc_rows:
        if "crop=full-page" not in (row.get("match_basis") or ""):
            continue
        m = re.search(r"source PDF ([^;]+?)(?: \([^)]*\))?; page (\d+)", row["match_basis"])
        if not m:
            continue
        pdf_rel, pno = m.group(1), int(m.group(2))
        r = by_id.get(row["id"])
        if not r or not (ROOT / pdf_rel).is_file():
            continue
        qno_raw = str(r.get("q_no") or "").strip()
        qno_int = int(qno_raw) if qno_raw.isdigit() else None
        doc = pymupdf.open(ROOT / pdf_rel)
        if pno > doc.page_count:
            continue
        page = doc[pno - 1]
        clip = ebc.question_vertical_crop(page, qno_int)
        if clip is None:
            continue
        asset = row["assets"][0]
        dest = ROOT / asset["file"]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(250 / 72, 250 / 72), clip=clip)
        if pix.width < 100 or pix.height < 60:
            continue
        pix.save(str(dest))
        row["match_basis"] = re.sub(
            r"crop=full-page \(\d+x\d+\)",
            f"crop=question-vertical-crop ({pix.width}x{pix.height})",
            row["match_basis"],
        )
        row["confidence"] = "high"
        bc_updated += 1
        recropped.append({
            "id": row["id"],
            "file": asset["file"],
            "r2_key": asset["r2_key"],
            "kind": asset.get("kind", "diagram"),
            "location": asset.get("location", "stem"),
            "page": pno,
        })
    BC_CORR.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in bc_rows) + "\n", encoding="utf-8")

    # Visual Phys/Maths fullpage items
    pm_rows = [json.loads(l) for l in PM_CORR.read_text(encoding="utf-8").splitlines() if l.strip()]
    pm_updated = 0
    for row in pm_rows:
        if "fullpage" not in (row.get("match_basis") or ""):
            continue
        r = by_id.get(row["id"])
        if not r:
            continue
        pf = (r.get("source") or {}).get("paper_file")
        if not pf or not (ROOT / pf).is_file():
            continue
        qno_raw = str(r.get("q_no") or "").strip()
        qno_int = int(qno_raw) if qno_raw.isdigit() else None
        doc = pymupdf.open(ROOT / pf)
        for asset in row.get("assets") or []:
            pno = asset.get("page")
            if not pno or pno > doc.page_count:
                continue
            page = doc[pno - 1]
            clip = epm.question_vertical_crop(page, qno_int)
            if clip is None:
                continue
            dest = ROOT / asset["file"]
            pix = page.get_pixmap(dpi=250, clip=clip)
            if pix.width < 100 or pix.height < 60:
                continue
            pix.save(str(dest))
            pm_updated += 1
            recropped.append({
                "id": row["id"],
                "file": asset["file"],
                "r2_key": asset.get("r2_key"),
                "kind": asset.get("kind", "diagram"),
                "location": asset.get("location", "stem"),
                "page": pno,
            })

    # Also extract crops for zero-asset identical-option P1A MCQs
    extra_added = []
    for r in by_id.values():
        if r.get("assets"):
            continue
        t = r.get("stem_text") or ""
        m = re.search(r"(?:^|\n)\s*A\.\s*(.*?)\n\s*B\.\s*(.*?)\n\s*C\.\s*(.*?)\n\s*D\.\s*(.*?)$", t, re.S)
        if not m:
            continue
        opts = [re.sub(r"\s+", " ", m.group(i)).strip() for i in range(1, 5)]
        if len(set(opts)) > 1:
            continue
        pf = (r.get("source") or {}).get("paper_file")
        if not pf or not (ROOT / pf).is_file():
            continue
        qno_raw = str(r.get("q_no") or "").strip()
        qno_int = int(qno_raw) if qno_raw.isdigit() else None
        if qno_int is None:
            continue
        doc = pymupdf.open(ROOT / pf)
        # Find page containing "<qno>." and stem words
        probe = re.sub(r"[^a-z0-9]", "", t.split("\n")[0].lower())[:28]
        target_pg = None
        for idx_p, pg in enumerate(doc, start=1):
            ptxt = pg.get_text()
            if re.search(rf"^\s*{qno_int}\.\s", ptxt, re.M):
                if not probe or probe[:18] in re.sub(r"[^a-z0-9]", "", ptxt.lower()):
                    target_pg = idx_p
                    break
        if not target_pg:
            continue
        page = doc[target_pg - 1]
        clip = ebc.question_vertical_crop(page, qno_int)
        if clip is None:
            continue
        subj = r.get("subject")
        if subj in ("Biology", "Chemistry"):
            lane = subj.lower()
            out_dir = ROOT / "data" / "corpus" / "visual-fix-bio-chem"
            fname = f"{r['id']}-1.png"
        else:
            lane = "physics" if subj == "Physics" else "maths"
            out_dir = ROOT / "data" / "corpus" / "visual-fix-phys-maths"
            fname = f"{r['id']}-p{target_pg}.png"
        out_dir.mkdir(parents=True, exist_ok=True)
        dest = out_dir / fname
        pix = page.get_pixmap(dpi=250, clip=clip)
        pix.save(str(dest))
        rel = str(dest.relative_to(ROOT))
        item = {
            "id": r["id"],
            "file": rel,
            "r2_key": f"{lane}/{fname}",
            "url": f"/img/{lane}/{fname}",
            "kind": "diagram",
            "location": "stem",
            "page": target_pg,
        }
        extra_added.append(item)
        recropped.append(item)

    OUT_MANIFEST.write_text(
        json.dumps({"bc_updated": bc_updated, "pm_updated": pm_updated, "extra_added": extra_added, "all": recropped}, indent=1),
        encoding="utf-8",
    )
    print(f"Re-cropped: bio/chem={bc_updated}, phys/maths={pm_updated}, extra_zero_asset={len(extra_added)}")


if __name__ == "__main__":
    main()
