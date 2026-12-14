"""Assemble visual-languages corrections jsonl (merge-lane applies later).

Row schema: {id, subject, assets:[{file,kind,location,page,r2_key}],
ops:["append"|"replace"|"drop"], source, confidence}.
Reads build_report.json + upload_manifest.json from build_visuals.py
and master (read-only) for subjects/existing entries. No master edit.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
MASTER = ROOT / "data" / "master" / "questions.jsonl"
OUT = ROOT / "data" / "topicfix" / "visual-languages_assets.jsonl"

TRAILING = [
    "ENLL-HL-2025-05-TZ3-P1-text2", "ENLL-SL-2025-05-TZ3-P1-text2",
    "ENLL-HL-2026-05-TZ1-P1-text2", "ENLL-SL-2026-05-TZ1-P1-text2",
    "ENLL-HL-2026-05-TZ3-P1-text2", "ENLL-SL-2026-05-TZ3-P1-text2",
    "PRED-RDA-ENGLL-HLSL-UNK-P1-T1",
]


def main() -> int:
    master = [json.loads(l) for l in MASTER.read_text(encoding="utf-8").splitlines() if l.strip()]
    by_id = {}
    for r in master:
        by_id.setdefault(r["id"], r)
    report = json.loads((HERE / "build_report.json").read_text(encoding="utf-8"))
    rows: list[dict] = []

    def subj(rid: str) -> str:
        return by_id[rid].get("subject", "")

    # FR34: existing entries, upload-only (replace = idempotent restate)
    for r in master:
        if r.get("subject") in ("French B", "French ab initio") and "P2R" in r["id"]:
            for a in r.get("assets") or []:
                f = a.get("file") or ""
                if f.startswith("languages/assets/french"):
                    base = Path(f).name
                    rows.append({
                        "id": r["id"], "subject": subj(r["id"]),
                        "assets": [{"file": f, "kind": "visual_stimulus",
                                    "location": "stem", "page": a.get("page"),
                                    "r2_key": f"languages/{base}"}],
                        "ops": ["replace"],
                        "source": f"existing batch1 crop data/corpus/{f}; was never uploaded to R2 (404 live) — upload only, entry unchanged",
                        "confidence": "high",
                    })

    # FR16 renders
    for e in report["french16"]:
        base = e["file"]
        rows.append({
            "id": e["id"], "subject": subj(e["id"]),
            "assets": [{"file": f"data/corpus/visual-fix-languages/{base}",
                        "kind": "visual_stimulus", "location": "stem",
                        "page": e["page"], "r2_key": f"languages/{base}"}],
            "ops": ["append"],
            "source": f"text booklet PDF {e['pdf']} p.{e['page']} rendered 250dpi full page (title verified on page)",
            "confidence": "high" if e["title_on_page"] else "medium",
        })

    # SportNZ (shared files, both levels)
    sport_assets = [
        {"file": "data/corpus/visual-fix-languages/ENLL-2025-05-TZ3-P1-text1-web1.png",
         "kind": "visual_stimulus", "location": "stem", "page": 3,
         "r2_key": "english/ENLL-2025-05-TZ3-P1-text1-web1.png"},
        {"file": "data/corpus/visual-fix-languages/ENLL-2025-05-TZ3-P1-text1-web2.png",
         "kind": "visual_stimulus", "location": "stem", "page": 3,
         "r2_key": "english/ENLL-2025-05-TZ3-P1-text1-web2.png"},
    ]
    for rid in ("ENLL-HL-2025-05-TZ3-P1-text1", "ENLL-SL-2025-05-TZ3-P1-text1"):
        rows.append({
            "id": rid, "subject": subj(rid), "assets": sport_assets,
            "ops": ["append"],
            "source": "original SportNZ 'It's Time' campaign media (banner GIF first frame + research infographic) from Wayback 2023-04-06 capture of sportnz.org.nz/its-time; IB released PDF pp.3-4 are copyright-redacted (0 images) so PDF render not used",
            "confidence": "medium",
        })

    # BBC (shared files, both levels): author portrait + childhood family photo (IB-printed image)
    bbc_assets = [
        {"file": f"data/corpus/visual-fix-languages/ENLL-2025-11-TZ1-P1-text1-web{n}.png",
         "kind": "visual_stimulus", "location": "stem", "page": 3,
         "r2_key": f"english/ENLL-2025-11-TZ1-P1-text1-web{n}.png"}
        for n in ("", "2")]
    for rid in ("ENLL-HL-2025-11-TZ1-P1-text1", "ENLL-SL-2025-11-TZ1-P1-text1"):
        rows.append({
            "id": rid, "subject": subj(rid), "assets": bbc_assets,
            "ops": ["append"],
            "source": "original BBC Future article visuals: og:image author portrait + family photo (ychef p0ft12hl, captioned 'Mithu Sanyal as a child, with her parents' — the image printed in the IB paper per markscheme); IB released PDF is copyright-redacted",
            "confidence": "medium",
        })

    # RV T2 single cropped review page render
    rows.append({
        "id": "PRED-RV-ENGLL-HLSL-M25-P1-T2",
        "subject": subj("PRED-RV-ENGLL-HLSL-M25-P1-T2"),
        "assets": [{"file": "data/corpus/visual-fix-languages/PRED-RV-ENGLL-HLSL-M25-P1-T2-p1.png",
                    "kind": "visual_stimulus", "location": "stem", "page": 1,
                    "r2_key": "english/PRED-RV-ENGLL-HLSL-M25-P1-T2-p1.png"}],
        "ops": ["append"],
        "source": "RV-ENGLL-HLSL-M25-P1.pdf p.1 cropped intro→review credit line (webpage-print; includes hero motorcycle photo + full review text); p.2 is RV solutions UI, not part of the stimulus",
        "confidence": "medium",
    })

    # Trailing guiding-only drops (audit REPORT §6)
    for rid in TRAILING:
        r = by_id[rid]
        last = (r.get("assets") or [])[-1]
        f = last.get("file") or ""
        note = ("guiding-only trailing page (audit §6); stimulus page asset(s) retained "
                "and guiding question already in stem text")
        if "2026-05-TZ3" in rid and "text2" in rid:
            note += "; p6 glossary (virtuosic/G-force/…) verified already present in stem_text"
        rows.append({
            "id": rid, "subject": subj(rid),
            "assets": [{"file": f, "kind": "visual_stimulus", "location": "stem",
                        "page": last.get("page"), "r2_key": f"english/{Path(f).name}"}],
            "ops": ["drop"], "source": note, "confidence": "high",
        })

    with OUT.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    from collections import Counter
    print(f"rows={len(rows)} ops={Counter(tuple(r['ops']) for r in rows)}")
    print(f"-> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
