#!/usr/bin/env python3
"""Apply the FA2027 CS realignment to master (CS records only).

Reads data/topicfix/cs2027_audit.tsv (from audit_align.py).
  - Backup first: data/master/questions.jsonl ->
    data/backup-prefixed/pre-cs2027/questions.jsonl (sha256 printed).
  - ALIGN records: topic_codes := 2027 codes, topic_confidence := audit
    confidence, topic_history appends
    {"from": <old codes>, "to": <2027 codes>, "source": "cs2027-realign"}.
  - PARTIAL/PRUNE records: removed from master; full original records
    archived to data/topicfix/cs2027_pruned.jsonl.
  - Non-CS lines are rewritten byte-identical.
Guard: aborts if any CS record already carries 2027-style codes
(^[AB][0-9]\\.), so a rerun cannot double-apply.
Era field is left as cs-2012 (spec changes codes/history only).
"""
import json
import re
import hashlib
import collections
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data/master/questions.jsonl"
BACKUP = ROOT / "data/backup-prefixed/pre-cs2027/questions.jsonl"
AUDIT = ROOT / "data/topicfix/cs2027_audit.tsv"
PRUNED = ROOT / "data/topicfix/cs2027_pruned.jsonl"

C27 = re.compile(r"^[AB]\d(\.|$)")

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    audit = {}
    for line in AUDIT.read_text().splitlines()[1:]:
        f = line.split("\t")
        audit[f[0]] = {"old": f[1], "verdict": f[2], "new": f[3], "conf": f[4]}

    raw_lines = MASTER.read_text().splitlines()
    recs = [json.loads(l) for l in raw_lines if l.strip()]
    # guard + sanity
    cs = [r for r in recs if r["subject"] == "Computer Science"]
    assert all(r["id"] in audit for r in cs), "audit missing CS ids"
    assert set(audit) == {r["id"] for r in cs}, "audit ids != master CS ids"
    bad = [r["id"] for r in cs if any(C27.match(c) for c in r.get("topic_codes") or [])]
    if bad:
        raise SystemExit(f"ABORT: {len(bad)} CS records already carry 2027 codes (rerun?): {bad[:5]}")

    BACKUP.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(MASTER, BACKUP)
    print(f"backup: {BACKUP} sha256={sha(BACKUP)}")

    out_lines, pruned = [], []
    kept_per_old = collections.Counter()
    pruned_per_old = collections.Counter()
    newdist = collections.Counter()
    for line, r in zip(raw_lines, recs):
        if r["subject"] != "Computer Science":
            out_lines.append(line)
            continue
        a = audit[r["id"]]
        old = list(r.get("topic_codes") or [])
        if a["verdict"] == "ALIGN":
            codes = [c for c in a["new"].split(",") if c]
            assert 1 <= len(codes) <= 2, (r["id"], codes)
            r["topic_codes"] = codes
            r["topic_confidence"] = a["conf"]
            hist = r.get("topic_history") or []
            hist = list(hist) + [{"from": old, "to": codes, "source": "cs2027-realign"}]
            r["topic_history"] = hist
            out_lines.append(json.dumps(r, ensure_ascii=False))
            for oc in old:
                kept_per_old[oc] += 1
            for c in codes:
                newdist[c] += 1
        else:
            pruned.append((line, a["verdict"]))
            for oc in old:
                pruned_per_old[oc] += 1
    MASTER.write_text("\n".join(out_lines) + "\n")
    PRUNED.parent.mkdir(parents=True, exist_ok=True)
    with PRUNED.open("w") as f:
        for line, verdict in pruned:
            r = json.loads(line)
            r["_cs2027_verdict"] = verdict
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"master lines: {len(raw_lines)} -> {len(out_lines)}; pruned archived: {len(pruned)}")
    print("kept per old code:", dict(sorted(kept_per_old.items())))
    print("pruned per old code:", dict(sorted(pruned_per_old.items())))
    print("new 2027 code distribution:", dict(sorted(newdist.items())))
    print(f"master sha256 after: {sha(MASTER)}")

if __name__ == "__main__":
    main()
