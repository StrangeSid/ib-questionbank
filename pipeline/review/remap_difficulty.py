#!/usr/bin/env python3
"""Dry-run difficulty remap listing for Maths batch-1 records.

Reads data/mapping/maths/questions.jsonl and lists every record whose
difficulty_guess uses the legacy easy|medium|hard|stretch vocabulary.
Per pipeline/SCHEMA.md the remap is:

    easy    -> core
    medium  -> hard
    hard    -> enrichment
    stretch -> enrichment

Scope guard: only Maths batch-1 sessions (2025-11, 2026-05) are remapped.
Maths batch-2 `hard` already means the new-vocabulary `hard` and must not
be touched; Economics `hard` is likewise new-vocabulary.

This script is dry-run only by design: it has no write path for source
files and never modifies questions.jsonl. Without --dry-run it refuses
to run.

Usage:
    python3 pipeline/review/remap_difficulty.py --dry-run
    python3 pipeline/review/remap_difficulty.py --dry-run > data/review/difficulty_remap_dryrun.txt
"""

import argparse
import collections
import json
import os
import re
import sys

REMAP = {
    "easy": "core",
    "medium": "hard",
    "hard": "enrichment",
    "stretch": "enrichment",
}

# Batch-1 sessions per data/mapping/maths/SUMMARY.md (406 records).
BATCH1_SESSIONS = {"2025-11", "2026-05"}


def default_root():
    # pipeline/review/remap_difficulty.py -> repo root
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def natural_key(value):
    value = "" if value is None else str(value)
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", value)]


def main():
    parser = argparse.ArgumentParser(
        description="List Maths batch-1 records affected by the difficulty remap (dry-run only).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Required. List affected IDs; never write source files.")
    parser.add_argument("--root", default=default_root(),
                        help="Repository root (default: inferred from script path).")
    parser.add_argument("--lane-file", default=None,
                        help="Questions file (default: data/mapping/maths/questions.jsonl).")
    args = parser.parse_args()

    if not args.dry_run:
        print("error: --dry-run is required; this script never modifies source files",
              file=sys.stderr)
        return 2

    root = os.path.abspath(args.root)
    rel = args.lane_file or "data/mapping/maths/questions.jsonl"
    path = rel if os.path.isabs(rel) else os.path.join(root, rel)

    affected = []
    counts = collections.Counter()
    seen_ids = set()
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            session = str(rec.get("session") or "")
            if session not in BATCH1_SESSIONS:
                continue
            old = rec.get("difficulty_guess")
            if old not in REMAP:
                continue
            rid = rec.get("id")
            if not isinstance(rid, str) or not rid.strip():
                continue
            affected.append((rid, session, old, REMAP[old]))
            counts[(old, REMAP[old])] += 1
            seen_ids.add(rid)

    affected.sort(key=lambda row: (natural_key(row[0]), row[1], row[2]))

    out = []
    out.append("# Maths batch-1 difficulty remap (dry-run; no source file modified)")
    out.append("# Source: {}".format(rel.replace(os.sep, "/")))
    out.append("# Selection: sessions {} with legacy difficulty_guess".format(
        ", ".join(sorted(BATCH1_SESSIONS))))
    for (old, new), count in sorted(counts.items(), key=lambda kv: natural_key(kv[0][0])):
        out.append("# {} -> {}: {}".format(old, new, count))
    out.append("# Affected records: {}".format(len(affected)))
    out.append("# Affected unique IDs: {}".format(len(seen_ids)))
    out.append("# id\tsession\told\tnew")
    for rid, session, old, new in affected:
        out.append("{}\t{}\t{}\t{}".format(rid, session, old, new))

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
