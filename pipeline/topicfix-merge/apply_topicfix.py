#!/usr/bin/env python3
"""Apply topicfix lane corrections (data/topicfix/*_corrections.jsonl)
to data/master/questions.jsonl.

Matching per correction row: master lines by id + subject (row subject
if present, else the lane group's subjects), disambiguated by the
lane's stem_sig recipe (replicated from the lane scripts):
  ess-geo       sha1(ws-normalised lower stem)[:12]
  maths-cs-eco  sha1(ws-normalised stem)[:12]
  history       sha256(ws-normalised lower/full stem+parts)[:12]
  bm-psych      first 80 chars of normalised stem (text)
  dt-ds-sports  slug of first 8 normalised words (text)
  sciences      first 200 chars of whitespace-normalised stem (text)
  languages     no sig; old_codes -> new_codes renumbering (special)
No candidate / sig mismatch / multiple sig matches -> skip + report.
General rows only overwrite EMPTY topic_codes ([]/missing/blank);
languages rows replace only when current codes == old_codes exactly.
On apply: topic_codes := correction codes, topic_confidence :=
correction confidence, and the previous codes are appended to
topic_history (list-of-code-lists, the existing master convention).
Re-runs are idempotent (already-correct codes count as already-applied,
no duplicate history entries).

If data/topicfix/remaining-review_corrections.jsonl exists at run
time it is included: its rows supersede lane rows per id and may
overwrite non-empty codes (appending history).  Its presence/absence
is recorded prominently in the log and SUMMARY.

Writes pipeline/topicfix-merge/MERGE_LOG.md (appended run sections,
sha256 before/after + skips) and SUMMARY.md (per-subject
before/after empty-topic counts + per-group applied/skipped).
--dry-run matches and reports without writing master or logs.
"""
import argparse
import copy
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MASTER = ROOT / "data" / "master" / "questions.jsonl"
BACKUP = ROOT / "data" / "backup-prefixed" / "pre-topicfix" / "questions.jsonl"
TOPICFIX = ROOT / "data" / "topicfix"
MERGE_DIR = ROOT / "pipeline" / "topicfix-merge"
RR_PATH = TOPICFIX / "remaining-review_corrections.jsonl"

GROUPS = [
    ("languages", "languages_corrections.jsonl", "languages",
     {"English A Lang & Lit", "English A: Language & Literature",
      "English A: Literature", "French B", "French ab initio"}),
    ("bm-psych", "bm-psych_corrections.jsonl", "bm_text",
     {"Business Management", "Psychology"}),
    ("history", "history_corrections.jsonl", "history_hash", {"History"}),
    ("sciences", "sciences_corrections.jsonl", "sciences_text",
     {"Biology", "Chemistry", "Physics"}),
    ("maths-cs-eco", "maths-cs-eco_corrections.jsonl", "sha1",
     {"Mathematics AA", "Mathematics AI", "Computer Science", "Economics"}),
    ("ess-geo", "ess-geo_corrections.jsonl", "sha1_lower",
     {"Environmental Systems and Societies", "Geography"}),
    ("dt-ds-sports", "dt-ds-sports_corrections.jsonl", "dt_slug",
     {"Design Technology", "Digital Society",
      "Sports Exercise Health Science"}),
]


def _ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _sig_sha1_lower(rec):
    return hashlib.sha1(_ws(rec.get("stem_text")).lower().encode()).hexdigest()[:12]


def _sig_sha1(rec):
    return hashlib.sha1(_ws(rec.get("stem_text")).encode("utf-8")).hexdigest()[:12]


def _hist_norm(s):
    s = (s or "").lower()
    for a, b in [("\u2019", "'"), ("\u2018", "'"), ("`", "'"),
                 ("\u2013", "-"), ("\u2014", "-"), ("\u2015", "-")]:
        s = s.replace(a, b)
    return s


def _sig_history(rec):
    parts = " ".join((p.get("text") or "") for p in (rec.get("parts") or [])
                     if isinstance(p, dict))
    full = _hist_norm((rec.get("stem_text") or "") + " " + parts)
    return hashlib.sha256(_ws(full).encode()).hexdigest()[:12]


def _bm_norm(text):
    t = re.sub(r"!\[\[[^\]]*\]\]", " ", text or "")
    t = re.sub(r"[^a-z0-9 ]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def _sig_bm(rec):
    return _bm_norm(rec.get("stem_text"))[:80]


def _dt_norm(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = s.replace("\u2019", "'").replace("\u2018", "'") \
         .replace("\u201c", '"').replace("\u201d", '"')
    return s.replace("\u2013", "-").replace("\u2014", "-")


def _sig_dt(rec):
    words = re.findall(r"[a-z0-9]+", _dt_norm(rec.get("stem_text")))
    return "_".join(words[:8])[:72]


def _sig_sciences(rec):
    s = _ws(rec.get("stem_text"))
    return s if len(s) <= 200 else s[:200].rstrip() + "\u2026"


SIG_FUNCS = {
    "bm_text": _sig_bm,
    "history_hash": _sig_history,
    "sciences_text": _sig_sciences,
    "sha1": _sig_sha1,
    "sha1_lower": _sig_sha1_lower,
    "dt_slug": _sig_dt,
}


def _codes_of(rec):
    codes = rec.get("topic_codes")
    if not isinstance(codes, list):
        return []
    return [c for c in codes if isinstance(c, str) and c.strip()]


def _is_empty(codes):
    return not _codes_of({"topic_codes": codes})


def _apply_codes(rec, new_codes, confidence, allow_nonempty=False):
    """Returns 'applied' | 'already' | 'skip_nonempty'."""
    old = _codes_of(rec)
    if old == list(new_codes):
        return "already"
    if old and not allow_nonempty:
        return "skip_nonempty"
    hist = rec.get("topic_history")
    hist = list(hist) if isinstance(hist, list) else []
    hist.append(list(old))
    rec["topic_history"] = hist
    rec["topic_codes"] = list(new_codes)
    if confidence in ("high", "med", "low"):
        rec["topic_confidence"] = confidence
    return "applied"


def _rr_codes(row):
    for k in ("topic_codes", "new_codes", "codes"):
        if isinstance(row.get(k), list) and row[k]:
            return list(row[k])
    return None


def _rr_sig_match(row, rec):
    sig = row.get("stem_sig") or row.get("stem") or row.get("stem_prefix")
    if not sig:
        return True
    if re.fullmatch(r"[0-9a-f]{12}", str(sig)):
        return sig in (_sig_sha1_lower(rec), _sig_sha1(rec), _sig_history(rec))
    return str(sig) in (_sig_bm(rec), _sig_dt(rec), _sig_sciences(rec))


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--master", default=str(MASTER))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    master_path = Path(args.master)
    raw_before = master_path.read_bytes()
    sha_before = sha256_bytes(raw_before)
    records = [json.loads(l) for l in raw_before.decode("utf-8").splitlines() if l.strip()]
    backup_records = None
    if BACKUP.exists():
        brows = [json.loads(l) for l in
                 BACKUP.read_text(encoding="utf-8").splitlines() if l.strip()]
        if len(brows) == len(records):
            backup_records = brows
    work = copy.deepcopy(records) if args.dry_run else records

    def empty_counts(recs):
        c = Counter()
        tot = Counter()
        for r in recs:
            s = r.get("subject")
            tot[s] += 1
            if _is_empty(r.get("topic_codes")):
                c[s] += 1
        return tot, c

    tot_before, empty_before = empty_counts(work)
    by_id = defaultdict(list)
    for idx, rec in enumerate(work):
        by_id[rec.get("id")].append(idx)

    rr_included = RR_PATH.exists()
    rr_rows = []
    rr_by_id = {}
    if rr_included:
        for line in RR_PATH.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                rr_rows.append(row)
                if row.get("id"):
                    rr_by_id[row["id"]] = row  # last wins

    report = []
    totals = Counter()

    def _vs_backup(idx, new_codes):
        if backup_records is None:
            return True
        return _codes_of(backup_records[idx]) != list(new_codes)

    def new_group(name, fname):
        g = {"group": name, "file": fname, "lines": 0, "applied_new": 0,
             "applied_vs_backup": 0,
             "already": 0, "superseded_by_rr": 0, "unmatched": [],
             "subject_mismatch": [], "sig_mismatch": [],
             "ambiguous": [], "skip_nonempty": [], "code_mismatch": []}
        report.append(g)
        return g

    def match(row, group_subjects, sig_kind):
        """Return (idx|None, reason)."""
        cand = by_id.get(row.get("id"), [])
        if not cand:
            return None, "unmatched"
        subj = row.get("subject") or None
        cand = [i for i in cand
                if (work[i].get("subject") or "").strip() in group_subjects
                and (subj is None or (work[i].get("subject") or "").strip() == subj)]
        if not cand:
            return None, "subject_mismatch"
        sig = row.get("stem_sig")
        if sig_kind and sig:
            fn = SIG_FUNCS[sig_kind]
            m = [i for i in cand if fn(work[i]) == sig]
            if len(m) == 1:
                return m[0], None
            return None, ("ambiguous" if len(m) > 1 else "sig_mismatch")
        if len(cand) == 1:
            return cand[0], None
        return None, "ambiguous"

    def record_skip(g, reason, row, extra=None):
        g[reason].append({"id": row.get("id"),
                          **(extra or {})}) if isinstance(g.get(reason), list) \
            else g["unmatched"].append({"id": row.get("id")})
        totals[reason] += 1

    for group, fname, sig_kind, subjects in GROUPS:
        g = new_group(group, fname)
        path = TOPICFIX / fname
        if not path.exists():
            g["missing_file"] = True
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            g["lines"] += 1
            totals["lines"] += 1
            if rr_included and row.get("id") in rr_by_id:
                g["superseded_by_rr"] += 1
                totals["superseded_by_rr"] += 1
                continue
            if sig_kind == "languages":
                # renumber: match id+subject, require current == old_codes
                cand = [i for i in by_id.get(row.get("id"), [])
                        if (work[i].get("subject") or "").strip() == row.get("subject")]
                if not cand:
                    record_skip(g, "unmatched", row)
                    continue
                old_codes = list(row.get("old_codes") or [])
                new_codes = list(row.get("new_codes") or [])
                exact = [i for i in cand if _codes_of(work[i]) == old_codes]
                if len(exact) != 1:
                    done = [i for i in cand if _codes_of(work[i]) == new_codes]
                    if len(done) == 1 and not exact:
                        g["already"] += 1
                        totals["already"] += 1
                        if _vs_backup(done[0], new_codes):
                            g["applied_vs_backup"] += 1
                            totals["applied_vs_backup"] += 1
                    elif exact:
                        record_skip(g, "ambiguous", row)
                    else:
                        record_skip(g, "code_mismatch", row,
                                    {"candidates": len(cand)})
                    continue
                res = _apply_codes(work[exact[0]], new_codes,
                                   row.get("confidence"), allow_nonempty=True)
                if _vs_backup(exact[0], new_codes):
                    g["applied_vs_backup"] += 1
                    totals["applied_vs_backup"] += 1
                if res == "applied":
                    g["applied_new"] += 1
                    totals["applied_new"] += 1
                else:
                    g["already"] += 1
                    totals["already"] += 1
                continue
            idx, reason = match(row, subjects, sig_kind)
            if idx is None:
                record_skip(g, reason, row)
                continue
            new_codes = row.get("topic_codes") or []
            res = _apply_codes(work[idx], new_codes, row.get("confidence"))
            if _vs_backup(idx, new_codes):
                g["applied_vs_backup"] += 1
                totals["applied_vs_backup"] += 1
            if res == "applied":
                g["applied_new"] += 1
                totals["applied_new"] += 1
            elif res == "already":
                g["already"] += 1
                totals["already"] += 1
            else:
                record_skip(g, "skip_nonempty", row)

    # remaining-review phase (superseding rows; may overwrite non-empty)
    if rr_included:
        g = new_group("remaining-review", RR_PATH.name)
        seen_ids = set()
        for row in rr_rows:
            g["lines"] += 1
            totals["lines"] += 1
            rid = row.get("id")
            if rid in seen_ids:
                continue
            seen_ids.add(rid)
            cand = [i for i in by_id.get(rid, [])
                    if row.get("subject") is None
                    or (work[i].get("subject") or "").strip() == row.get("subject")]
            if not cand:
                record_skip(g, "unmatched", row)
                continue
            m = [i for i in cand if _rr_sig_match(row, work[i])]
            if len(m) != 1:
                record_skip(g, "ambiguous" if len(m) > 1 else "sig_mismatch", row)
                continue
            new_codes = _rr_codes(row) or []
            # Round-2 semantics (apply_remaining.py): only AUDIT-REVISED
            # rows may replace non-empty codes; assignments fill empty only.
            is_audit = str(row.get("basis") or "").startswith("AUDIT-REVISED")
            res = _apply_codes(work[m[0]], new_codes, row.get("confidence"),
                               allow_nonempty=is_audit)
            if _vs_backup(m[0], new_codes):
                g["applied_vs_backup"] += 1
                totals["applied_vs_backup"] += 1
            if res == "applied":
                g["applied_new"] += 1
                totals["applied_new"] += 1
            else:
                g["already"] += 1
                totals["already"] += 1

    _, empty_after = empty_counts(work)
    # per-group codes-changed-vs-backup (rerun-invariant applied count)
    backup_empty = None
    if backup_records is not None:
        _, backup_empty = empty_counts(backup_records)

    out_bytes = b"".join(
        (json.dumps(r, ensure_ascii=False) + "\n").encode("utf-8") for r in work)
    sha_after = sha256_bytes(out_bytes)

    def skip_counts(g):
        return {k: len(g[k]) for k in
                ("unmatched", "subject_mismatch", "sig_mismatch",
                 "ambiguous", "skip_nonempty", "code_mismatch")}

    print(json.dumps({
        "dry_run": args.dry_run, "master_lines": len(records),
        "sha256_before": sha_before, "sha256_after_write": sha_after,
        "remaining_review_included": rr_included,
        "totals": dict(totals),
        "empty_before": dict(empty_before), "empty_after": dict(empty_after),
        "groups": [{k: v for k, v in g.items()
                    if k not in ("unmatched", "subject_mismatch", "sig_mismatch",
                                 "ambiguous", "skip_nonempty", "code_mismatch")}
                   for g in report],
    }, indent=2))
    if args.dry_run:
        for g in report:
            for k in ("unmatched", "subject_mismatch", "sig_mismatch",
                      "ambiguous", "skip_nonempty", "code_mismatch"):
                if g[k]:
                    print(f"SKIP {g['group']} {k}: {g[k][:20]}")
        return 0

    tmp = master_path.with_suffix(".jsonl.tmp")
    tmp.write_bytes(out_bytes)
    tmp.replace(master_path)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    subjects_sorted = sorted(tot_before.keys())
    lines = [
        f"\n## Run {stamp}",
        f"- remaining-review included: {rr_included} ({RR_PATH.name})",
        f"- sha256 before: `{sha_before}`",
        f"- sha256 after: `{sha_after}`",
        f"- totals: {dict(totals)}",
        "",
        "| group | lines | applied_new | already | superseded_by_rr | unmatched | subject_mismatch | sig_mismatch | ambiguous | skip_nonempty | code_mismatch |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for g in report:
        sc = skip_counts(g)
        lines.append(
            f"| {g['group']} | {g['lines']} | {g['applied_new']} | {g['already']} | "
            f"{g['superseded_by_rr']} | {sc['unmatched']} | {sc['subject_mismatch']} | "
            f"{sc['sig_mismatch']} | {sc['ambiguous']} | {sc['skip_nonempty']} | {sc['code_mismatch']} |")
    lines += ["", "| subject | records | empty before | empty after |",
              "|---|---|---|---|"]
    for s in subjects_sorted:
        lines.append(f"| {s} | {tot_before[s]} | {empty_before.get(s, 0)} | {empty_after.get(s, 0)} |")
    for g in report:
        for k in ("unmatched", "subject_mismatch", "sig_mismatch", "ambiguous",
                  "skip_nonempty", "code_mismatch"):
            if g[k]:
                lines.append(f"- SKIP {g['group']} {k}: {g[k]}")
    MERGE_DIR.mkdir(parents=True, exist_ok=True)
    with open(MERGE_DIR / "MERGE_LOG.md", "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    summary = [
        "# Topicfix merge — combined summary",
        "",
        f"remaining-review included: **{rr_included}**"
        + ("" if rr_included else
           " — `data/topicfix/remaining-review_corrections.jsonl` was ABSENT "
           "at apply time; remaining-review rows are EXCLUDED from this merge."),
        "",
        f"Master sha256 after merge: `{sha_after}` (lines: {len(records)}).",
        "Applied = correction matched (id+subject+stem_sig) and codes set",
        "vs the pre-topicfix backup (empty-topic overwrite; languages",
        "renumber; remaining-review superseding). History entries appended",
        "on change; reruns idempotent (per-run counters in MERGE_LOG.md).",
        "",
        "| group | lines | applied (vs backup) | superseded_by_rr | unmatched | subject mismatch | sig mismatch | ambiguous | skip_nonempty | code mismatch |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for g in report:
        sc = skip_counts(g)
        summary.append(
            f"| {g['group']} | {g['lines']} | {g['applied_vs_backup']} | "
            f"{g['superseded_by_rr']} | {sc['unmatched']} | {sc['subject_mismatch']} | "
            f"{sc['sig_mismatch']} | {sc['ambiguous']} | {sc['skip_nonempty']} | {sc['code_mismatch']} |")
    summary += ["", "## Unmapped (empty topic_codes) per subject",
                "", "| subject | records | before | after |", "|---|---|---|---|"]
    summary_before = backup_empty if backup_empty is not None else empty_before
    for s in subjects_sorted:
        summary.append(f"| {s} | {tot_before[s]} | {summary_before.get(s, 0)} | {empty_after.get(s, 0)} |")
    summary += ["",
                f"Totals: lines={totals.get('lines', 0)} "
                f"applied_vs_backup={totals.get('applied_vs_backup', 0)} "
                f"superseded_by_rr={totals.get('superseded_by_rr', 0)} "
                f"unmatched={totals.get('unmatched', 0)} "
                f"subject_mismatch={totals.get('subject_mismatch', 0)} "
                f"sig_mismatch={totals.get('sig_mismatch', 0)} "
                f"ambiguous={totals.get('ambiguous', 0)} "
                f"skip_nonempty={totals.get('skip_nonempty', 0)} "
                f"code_mismatch={totals.get('code_mismatch', 0)}", "",
                "Skip lists are in `MERGE_LOG.md`. Regenerate with:",
                "`python3 pipeline/topicfix-merge/apply_topicfix.py` (see `--dry-run`).", ""]
    (MERGE_DIR / "SUMMARY.md").write_text("\n".join(summary), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
