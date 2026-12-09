#!/usr/bin/env python3
"""STEP 1: apply LLM topic corrections to maths + sciences lanes.

Backs up target questions.jsonl files to data/backup-prefixed/pre-build/
(never overwrites an existing pre-build backup), then per correction:
  topic_codes     := correction.new_codes
  topic_confidence:= correction.confidence
  review_flags    += "retagged_llm"  (+ "low_conf_topic" when confidence=low
                                       and codes non-empty, per SCHEMA.md)
  topic_history   : list of prior-code lists appended with the codes in force
                    immediately before this application (preserves priors).
Corrections whose id is absent from the target are skipped and reported as
orphans. Idempotent: a record already carrying retagged_llm + topic_history
with topic_codes == new_codes is counted already_applied and left untouched.

Writes pipeline/master/corrections_report.json. Exit 0 iff every target file
re-parses as valid JSONL after writing.
"""
import hashlib, json, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKUP_ROOT = ROOT / "data" / "backup-prefixed" / "pre-build"

TARGETS = [
    ("maths", ROOT / "data/mapping/maths/questions.jsonl",
     [ROOT / "data/mapping/maths/topic_corrections.jsonl"]),
    ("sciences", ROOT / "data/mapping/sciences/questions.jsonl",
     [ROOT / "data/mapping/sciences/bio_topic_corrections.jsonl",
      ROOT / "data/mapping/sciences/chem_topic_corrections.jsonl",
      ROOT / "data/mapping/sciences/phys_topic_corrections.jsonl"]),
]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def backup(target, lane):
    dest = BACKUP_ROOT / lane / "questions.jsonl"
    dest.parent.mkdir(parents=True, exist_ok=True)
    pre_existing = dest.exists()
    src_sha = sha256(target)
    if not pre_existing:
        shutil.copyfile(target, dest)
    bak_sha = sha256(dest)
    assert bak_sha == src_sha or pre_existing, f"backup sha mismatch for {lane}"
    return {"path": str(dest.relative_to(ROOT)), "sha256_before": src_sha,
            "sha256_backup": bak_sha, "bytes": dest.stat().st_size,
            "pre_existing_preserved": pre_existing}


def load_jsonl(path):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def apply_one(target_path, correction_paths):
    rows = load_jsonl(target_path)
    index = {}
    for i, r in enumerate(rows):
        index.setdefault(r.get("id"), []).append(i)
    corrections = []
    for cp in correction_paths:
        for c in load_jsonl(cp):
            c["_source_file"] = cp.name
            corrections.append(c)
    stats = {"target_records": len(rows), "corrections_total": len(corrections),
             "applied": 0, "already_applied": 0, "orphans": [],
             "old_codes_mismatch": 0, "duplicate_correction_ids": 0,
             "low_conf_flag_added": 0}
    seen_corr = set()
    for c in corrections:
        cid = c.get("id")
        if cid in seen_corr:
            stats["duplicate_correction_ids"] += 1
        seen_corr.add(cid)
        hits = index.get(cid, [])
        if not hits:
            stats["orphans"].append({"id": cid, "from": c["_source_file"]})
            continue
        r = rows[hits[0]]
        new_codes = list(c.get("new_codes") or [])
        flags = r.setdefault("review_flags", [])
        if ("retagged_llm" in flags and "topic_history" in r
                and list(r.get("topic_codes") or []) == new_codes):
            stats["already_applied"] += 1
            continue
        if list(c.get("old_codes") or []) != list(r.get("topic_codes") or []):
            stats["old_codes_mismatch"] += 1
        prior = list(r.get("topic_codes") or [])
        hist = r.get("topic_history")
        if not isinstance(hist, list):
            hist = []
        hist.append(prior)
        r["topic_history"] = hist
        r["topic_codes"] = new_codes
        r["topic_confidence"] = c.get("confidence")
        if "retagged_llm" not in flags:
            flags.append("retagged_llm")
        if c.get("confidence") == "low" and new_codes and "low_conf_topic" not in flags:
            flags.append("low_conf_topic")
            stats["low_conf_flag_added"] += 1
        stats["applied"] += 1
    # write back, same record order
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    target_path.write_text(text, encoding="utf-8")
    # validate re-parse
    again = load_jsonl(target_path)
    assert len(again) == len(rows), "row count changed on write"
    stats["orphan_count"] = len(stats["orphans"])
    return stats


def main():
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    report = {"backups": {}, "lanes": {}}
    ok = True
    for lane, target, corr_paths in TARGETS:
        report["backups"][lane] = backup(target, lane)
        st = apply_one(target, corr_paths)
        report["lanes"][lane] = st
        print(f"{lane}: applied={st['applied']} already={st['already_applied']} "
              f"orphans={st['orphan_count']} old_mismatch={st['old_codes_mismatch']} "
              f"dup_corr_ids={st['duplicate_correction_ids']} "
              f"backup_sha256={report['backups'][lane]['sha256_before']}")
        if st["orphans"]:
            print(f"  orphan ids: {[o['id'] for o in st['orphans'][:20]]}")
    out = Path(__file__).resolve().parent / "corrections_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"report -> {out.relative_to(ROOT)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
