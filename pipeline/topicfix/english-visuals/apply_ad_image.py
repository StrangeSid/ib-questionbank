"""Attach apartment-ad images to ENLL-{SL,HL}-2025-05-TZ1-P1-text1.

Backup precondition: data/backup-prefixed/pre-english-ad-image/questions.jsonl
sha256 == master sha256 before apply (idempotent rerun = no-op).
Changes only `assets` + `review_flags` on the two records; `page:3`
denotes the passage's start PDF page (images themselves are the
original listing's photos/floorplan — see fetch_ad_image.py).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data" / "master" / "questions.jsonl"
BACKUP = ROOT / "data" / "backup-prefixed" / "pre-english-ad-image" / "questions.jsonl"
IDS = ["ENLL-SL-2025-05-TZ1-P1-text1", "ENLL-HL-2025-05-TZ1-P1-text1"]
FILES = ["ENLL-2025-05-TZ1-P1-text1-ad1.png",
         "ENLL-2025-05-TZ1-P1-text1-ad2.png",
         "ENLL-2025-05-TZ1-P1-text1-ad3.png"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    assert BACKUP.is_file(), BACKUP
    rows = [json.loads(l) for l in MASTER.read_text(encoding="utf-8").splitlines() if l.strip()]
    targets = [r for r in rows if r["id"] in IDS]
    assert len(targets) == 2, [r["id"] for r in targets]
    if all(r.get("assets") for r in targets):
        print("already applied — no-op")
        return 0
    assert sha(BACKUP) == sha(MASTER), "master drifted from pre-english-ad-image backup"
    assets = [{"file": f"data/corpus/english-visuals/{n}",
               "kind": "visual_stimulus", "location": "stem", "page": 3}
              for n in FILES]
    for a in assets:
        assert (ROOT / a["file"]).is_file(), a["file"]
    before_stems = [r.get("stem_text") for r in rows]
    for r in targets:
        r["assets"] = [dict(a) for a in assets]
        flags = list(r.get("review_flags") or [])
        for f in ("visual_stimulus", "english_visuals"):
            if f not in flags:
                flags.append(f)
        r["review_flags"] = flags
    assert [r.get("stem_text") for r in rows] == before_stems
    tmp = MASTER.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(MASTER)
    print(f"master sha256={sha(MASTER)} records={len(rows)}")
    for r in targets:
        print(r["id"], "assets=", len(r["assets"]), "flags=", r["review_flags"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
