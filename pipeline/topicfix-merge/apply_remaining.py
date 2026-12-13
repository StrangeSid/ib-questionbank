#!/usr/bin/env python3
"""Apply remaining-review corrections (round 2) to master.

Input: data/topicfix/remaining-review_corrections.jsonl (1839 rows:
1826 assignments + 13 AUDIT-REVISED rows appended last; file order is
precedence, ids are unique in the file).

Matching: master lines by id + subject, disambiguated by stem_sig using
the per-lane recipes (replicated in apply_topicfix.py; subject picks
the primary recipe, other recipes are tried as fallback and counted).
Rows without stem_sig match on id+subject alone (single candidate
only).  No/ambiguous match -> skip + report.

Application: assignment rows fill EMPTY topic_codes only; AUDIT-REVISED
rows (basis starts with "AUDIT-REVISED", the last 13) REPLACE codes.
topic_history appends the previous codes on change; reruns idempotent.

OPT-SPORT phase: still-empty Psychology records with q_no 13/14/15 and
"sport" in the stem (pre-2019 Paper 3 sport option) are assigned
["OPT-SPORT"] (title added to site/tools/topic_titles.json by
consolidate_titles.py OVERLAY).  Their ids are listed in the SUMMARY.

Writes MERGE_LOG.md (appended section) and SUMMARY-remaining.md in
pipeline/topicfix-merge/.  --dry-run reports without writing.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "apply_topicfix", ROOT / "pipeline" / "topicfix-merge" / "apply_topicfix.py")
at = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(at)

MASTER = ROOT / "data" / "master" / "questions.jsonl"
BACKUP = ROOT / "data" / "backup-prefixed" / "pre-remaining-review" / "questions.jsonl"
RR_PATH = ROOT / "data" / "topicfix" / "remaining-review_corrections.jsonl"
MERGE_DIR = ROOT / "pipeline" / "topicfix-merge"

SUBJECT_RECIPE = {
    "Biology": at._sig_sciences, "Chemistry": at._sig_sciences,
    "Physics": at._sig_sciences,
    "Environmental Systems and Societies": at._sig_sha1_lower,
    "Geography": at._sig_sha1_lower,
    "Business Management": at._sig_bm, "Psychology": at._sig_bm,
    "History": at._sig_history,
    "Computer Science": at._sig_sha1, "Mathematics AA": at._sig_sha1,
    "Mathematics AI": at._sig_sha1, "Economics": at._sig_sha1,
    "Design Technology": at._sig_dt, "Digital Society": at._sig_dt,
    "Sports Exercise Health Science": at._sig_dt,
}
ALL_RECIPES = [at._sig_sciences, at._sig_sha1_lower, at._sig_sha1,
               at._sig_history, at._sig_bm, at._sig_dt]
RECIPE_NAMES = {id(at._sig_sciences): "sciences", id(at._sig_sha1_lower): "sha1_lower",
                id(at._sig_sha1): "sha1", id(at._sig_history): "history",
                id(at._sig_bm): "bm", id(at._sig_dt): "dt"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--master", default=str(MASTER))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    master_path = Path(args.master)
    raw_before = master_path.read_bytes()
    sha_before = hashlib.sha256(raw_before).hexdigest()
    records = [json.loads(l) for l in raw_before.decode("utf-8").splitlines() if l.strip()]
    backup_records = None
    if BACKUP.exists():
        brows = [json.loads(l) for l in
                 BACKUP.read_text(encoding="utf-8").splitlines() if l.strip()]
        if len(brows) == len(records):
            backup_records = brows
    work = copy.deepcopy(records) if args.dry_run else records

    def empty_counts(recs):
        tot, emp = Counter(), Counter()
        for r in recs:
            tot[r.get("subject")] += 1
            if at._is_empty(r.get("topic_codes")):
                emp[r.get("subject")] += 1
        return tot, emp

    tot_all, _ = empty_counts(work)
    _, empty_before = empty_counts(backup_records) if backup_records else empty_counts(work)
    by_id = defaultdict(list)
    for idx, rec in enumerate(work):
        by_id[rec.get("id")].append(idx)

    def vs_backup(idx, new_codes):
        if backup_records is None:
            return True
        return at._codes_of(backup_records[idx]) != list(new_codes)

    rows = [json.loads(l) for l in RR_PATH.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    counts = Counter()
    per_subject = defaultdict(Counter)
    skips = defaultdict(list)
    recipe_used = Counter()
    opt_ids = []

    for row in rows:
        counts["lines"] += 1
        is_audit = str(row.get("basis") or "").startswith("AUDIT-REVISED")
        kind = "audit" if is_audit else "assignment"
        counts[kind + "_lines"] += 1
        rid, subj = row.get("id"), row.get("subject")
        cand = by_id.get(rid, [])
        if not cand:
            skips["unmatched"].append(rid)
            counts["unmatched"] += 1
            continue
        cand = [i for i in cand
                if (work[i].get("subject") or "").strip() == subj]
        if not cand:
            skips["subject_mismatch"].append(rid)
            counts["subject_mismatch"] += 1
            continue
        sig = row.get("stem_sig")
        chosen = None
        if sig:
            primary = SUBJECT_RECIPE.get(subj)
            m = [i for i in cand if primary and primary(work[i]) == sig]
            how = "primary"
            if not m:
                others = [fn for fn in ALL_RECIPES if fn is not primary]
                m = [i for i in cand if any(fn(work[i]) == sig for fn in others)]
                how = "fallback_recipe"
                if m:
                    for fn in others:
                        if fn(work[m[0]]) == sig:
                            how = "fallback:" + RECIPE_NAMES.get(id(fn), "?")
            if len(m) > 1:
                skips["ambiguous"].append(rid)
                counts["ambiguous"] += 1
                continue
            if not m:
                skips["sig_mismatch"].append(rid)
                counts["sig_mismatch"] += 1
                continue
            chosen = m[0]
            recipe_used[how] += 1
        else:
            if len(cand) > 1:
                skips["ambiguous"].append(rid)
                counts["ambiguous"] += 1
                continue
            chosen = cand[0]
            recipe_used["none_single_candidate"] += 1
        new_codes = row.get("topic_codes") or []
        res = at._apply_codes(work[chosen], new_codes, row.get("confidence"),
                              allow_nonempty=is_audit)
        if vs_backup(chosen, new_codes):
            counts["applied_vs_backup"] += 1
            counts[kind + "_vs_backup"] += 1
            per_subject[subj]["applied_vs_backup"] += 1
        if res == "applied":
            counts[kind + "_applied"] += 1
            per_subject[subj][kind + "_applied"] += 1
        elif res == "already":
            counts[kind + "_already"] += 1
        else:
            skips["skip_nonempty"].append(rid)
            counts["skip_nonempty"] += 1

    # OPT-SPORT phase: still-empty Psych Paper 3 sport-option records
    for i, rec in enumerate(work):
        if rec.get("subject") != "Psychology":
            continue
        if not at._is_empty(rec.get("topic_codes")) \
                and at._codes_of(rec) != ["OPT-SPORT"]:
            continue
        if str(rec.get("q_no")) not in ("13", "14", "15"):
            continue
        _stem = (rec.get("stem_text") or "").lower()
        if not any(k in _stem for k in ("sport", "athlete", "team cohesion")):
            continue
        res = at._apply_codes(rec, ["OPT-SPORT"], "high")
        if res == "applied":
            counts["opt_sport_applied"] += 1
            per_subject["Psychology"]["opt_sport_applied"] += 1
        if at._codes_of(rec) == ["OPT-SPORT"] and vs_backup(i, ["OPT-SPORT"]):
            counts["applied_vs_backup"] += 1
            counts["opt_vs_backup"] += 1
            per_subject["Psychology"]["applied_vs_backup"] += 1

    opt_ids = [r.get("id") for r in work
               if r.get("subject") == "Psychology"
               and at._codes_of(r) == ["OPT-SPORT"]]

    _, empty_after = empty_counts(work)
    out_bytes = b"".join(
        (json.dumps(r, ensure_ascii=False) + "\n").encode("utf-8") for r in work)
    sha_after = hashlib.sha256(out_bytes).hexdigest()

    print(json.dumps({
        "dry_run": args.dry_run, "master_lines": len(records),
        "sha256_before": sha_before, "sha256_after_write": sha_after,
        "counts": dict(counts), "recipe_used": dict(recipe_used),
        "opt_sport_ids": opt_ids,
        "empty_before_total": sum(empty_before.values()),
        "empty_after_total": sum(empty_after.values()),
        "per_subject": {s: dict(c) for s, c in sorted(per_subject.items())},
    }, indent=2))
    for k, v in skips.items():
        if v:
            print(f"SKIP {k}: {v[:30]}{'...' if len(v) > 30 else ''} (n={len(v)})")
    if args.dry_run:
        return 0

    tmp = master_path.with_suffix(".jsonl.tmp")
    tmp.write_bytes(out_bytes)
    tmp.replace(master_path)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    subjects_sorted = sorted(tot_all.keys())
    log = [
        f"\n## Remaining-review run {stamp}",
        f"- sha256 before: `{sha_before}`",
        f"- sha256 after: `{sha_after}`",
        f"- counts: {dict(counts)}",
        f"- recipe_used: {dict(recipe_used)}",
        f"- OPT-SPORT ids ({len(opt_ids)}): {opt_ids}",
        "",
        "| subject | records | empty before | empty after |",
        "|---|---|---|---|",
    ]
    for s in subjects_sorted:
        log.append(f"| {s} | {tot_all[s]} | {empty_before.get(s, 0)} | {empty_after.get(s, 0)} |")
    for k, v in skips.items():
        if v:
            log.append(f"- SKIP {k}: {v}")
    MERGE_DIR.mkdir(parents=True, exist_ok=True)
    with open(MERGE_DIR / "MERGE_LOG.md", "a", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")

    summary = [
        "# Remaining-review merge (round 2) — summary",
        "",
        f"Master sha256 after: `{sha_after}` (lines: {len(records)}).",
        f"Backup (pre-remaining-review): sha256 "
        f"`{(hashlib.sha256(BACKUP.read_bytes()).hexdigest() if BACKUP.exists() else sha_before)}`"
        " (data/backup-prefixed/pre-remaining-review/questions.jsonl);",
        "empty-before counts below are from that backup.",
        "",
        f"Rows: {counts.get('lines', 0)} "
        f"(assignments {counts.get('assignment_lines', 0)}, "
        f"audit-revised {counts.get('audit_lines', 0)}); "
        f"applied_vs_backup={counts.get('applied_vs_backup', 0)} "
        f"(assignments {counts.get('assignment_vs_backup', 0)}, "
        f"audit {counts.get('audit_vs_backup', 0)}, "
        f"OPT-SPORT {counts.get('opt_vs_backup', 0)}); "
        f"unmatched={counts.get('unmatched', 0)} "
        f"subject_mismatch={counts.get('subject_mismatch', 0)} "
        f"sig_mismatch={counts.get('sig_mismatch', 0)} "
        f"ambiguous={counts.get('ambiguous', 0)} "
        f"skip_nonempty={counts.get('skip_nonempty', 0)}.",
        "",
        "## OPT-SPORT records (15 expected)",
        "",
        *[f"- `{i}`" for i in opt_ids],
        "",
        "## Unmapped (empty topic_codes) per subject",
        "",
        "| subject | records | before | after |",
        "|---|---|---|---|",
    ]
    for s in subjects_sorted:
        summary.append(f"| {s} | {tot_all[s]} | {empty_before.get(s, 0)} | {empty_after.get(s, 0)} |")
    summary += [
        "",
        f"Total empty: {sum(empty_before.values())} -> {sum(empty_after.values())}.",
        "",
        "Notes: 46 SL-labelled P3 records intentionally carry HL-only codes",
        "(lane-documented accept). Skip lists are in MERGE_LOG.md.",
        "Regenerate with: `python3 pipeline/topicfix-merge/apply_remaining.py`",
        "(see `--dry-run`).",
        "",
    ]
    (MERGE_DIR / "SUMMARY-remaining.md").write_text("\n".join(summary), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
