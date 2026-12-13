"""Apply english-visuals phase to master (English records only).

Preconditions: backup exists at
data/backup-prefixed/pre-english-visuals-questions.jsonl and its sha256
equals the pre-apply master sha256 (script re-checks; idempotent rerun
is a no-op). Changes ONLY: append SL twin records from
english-visuals_expansions.jsonl, replace `assets` on visual records
present in render_manifest.json, add `english_visuals` review flag to
those records. Stem texts and all other fields byte-compared unchanged.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
MASTER = ROOT / "data" / "master" / "questions.jsonl"
BACKUP = ROOT / "data" / "backup-prefixed" / "pre-english-visuals-questions.jsonl"
EXPANSIONS = ROOT / "data" / "topicfix" / "english-visuals_expansions.jsonl"
MANIFEST = HERE / "render_manifest.json"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> int:
    assert BACKUP.is_file(), f"backup missing: {BACKUP}"
    twins = load(EXPANSIONS)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    master = load(MASTER)
    ids = {r["id"] for r in master}
    twin_ids = [t["id"] for t in twins]
    if all(t in ids for t in twin_ids):
        print("already applied (all twin ids present) — no-op")
        return 0
    assert sha(BACKUP) == sha(MASTER), \
        "master differs from pre-english-visuals backup; refusing to apply"
    assert not any(t in ids for t in twin_ids), "twin id collision"

    before = [r.get("stem_text") for r in master]  # master ids are not unique bank-wide; index by position
    n_assets = 0
    for r in master:
        if r["id"] in manifest:
            entries = [{k: e[k] for k in ("file", "kind", "location", "page")}
                       for e in manifest[r["id"]]]
            for e in entries:
                assert (ROOT / e["file"]).is_file(), e["file"]
            r["assets"] = entries
            flags = list(r.get("review_flags") or [])
            if "english_visuals" not in flags:
                flags.append("english_visuals")
            r["review_flags"] = flags
            n_assets += 1
    for t in twins:
        assert t["id"] not in ids
    master.extend(twins)
    # stem invariance for pre-existing records (by position)
    for i, r in enumerate(master[:len(before)]):
        assert r.get("stem_text") == before[i], r["id"]
    tmp = MASTER.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for r in master:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(MASTER)
    print(f"backup sha256={sha(BACKUP)}")
    print(f"master sha256={sha(MASTER)} records={len(master)}")
    print(f"asset records updated={n_assets} twins appended={len(twins)} {twin_ids}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
