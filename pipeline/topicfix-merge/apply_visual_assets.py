#!/usr/bin/env python3
"""Apply visual-asset corrections (phase 2) to master asset entries only.

Inputs: data/topicfix/visual-{languages,bio-chem,phys-maths,econ-bm}_assets.jsonl.

Matching: id + subject.  Duplicate master ids (bio-chem/phys-maths/
econ-bm QB6 twins) are disambiguated by cohort score: candidate with
no usable asset (embedded-sha / figure_ref only) preferred, then
embedded-sha presence, then source.qb_ref_code appearing in the row's
match_basis/source text.  Ties -> ambiguous skip + report.

Every new/changed entry gets an explicit url "/img/<r2_key>" (primary
R2 key from the correction row); site/tools/convert_master.py passes
/img/ urls through verbatim.  Ops:
  append  (default where row has no ops; languages/econ append rows):
          add correction entries whose file basename is not already
          present in the record's assets.
  replace (econ-bm): assets := transformed correction entries.
  replace (languages FR34): merge by basename onto the existing
          master entry (preserves its fields; only url is gained).
  drop    (languages trailing): remove entries whose file basename
          is listed in the row's assets.
No other master fields are touched.  Idempotent reruns.
Writes MERGE_LOG.md (appended section) + SUMMARY-visual-assets.md.
--dry-run reports without writing master or logs.
"""
import argparse
import copy
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MASTER = ROOT / "data" / "master" / "questions.jsonl"
TOPICFIX = ROOT / "data" / "topicfix"
MERGE_DIR = ROOT / "pipeline" / "topicfix-merge"

GROUPS = [
    ("visual-languages", "visual-languages_assets.jsonl", None),
    ("visual-bio-chem", "visual-bio-chem_assets.jsonl", "append"),
    ("visual-phys-maths", "visual-phys-maths_assets.jsonl", "append"),
    ("visual-econ-bm", "visual-econ-bm_assets.jsonl", None),
]
SUBJECT_LANE_PREFIX = {
    "Biology": "biology", "Chemistry": "chemistry", "Physics": "physics",
    "Mathematics AA": "maths", "Mathematics AI": "maths",
    "Economics": "economics", "Business Management": "bm",
    "French B": "languages", "French ab initio": "languages",
    "English A Lang & Lit": "english",
    "English A: Language & Literature": "english",
    "English A: Literature": "english",
}


def _basename(p):
    return str(p or "").replace("\\", "/").rstrip("/").split("/")[-1]


def _usable(a):
    u = a.get("url")
    if isinstance(u, str) and (u.startswith("http") or u.startswith("/img/")):
        return True
    f = a.get("file")
    return isinstance(f, str) and bool(f) and not f.startswith("data:")


def _embedded(a):
    u = a.get("url") or ""
    return isinstance(u, str) and u.startswith("[embedded")


def _cohort_score(rec, row):
    assets = rec.get("assets") or []
    score = 0
    if not any(_usable(a) for a in assets if isinstance(a, dict)):
        score += 2
    if any(_embedded(a) for a in assets if isinstance(a, dict)):
        score += 1
    hay = " ".join(str(row.get(k) or "") for k in ("match_basis", "source"))
    src = rec.get("source") if isinstance(rec.get("source"), dict) else {}
    ref = src.get("qb_ref_code")
    if ref and str(ref) in hay:
        score += 3
    if any(str(f).startswith("stem_includes_diagram")
           for f in (rec.get("review_flags") or [])):
        score += 2
    pdfs = re.findall(r"([\w./-]+\.pdf)", hay)
    pf = src.get("paper_file")
    if pf and any(_basename(p) == _basename(pf) for p in pdfs):
        score += 3
    figrefs = [a.get("ref") for a in assets
               if isinstance(a, dict) and a.get("kind") == "figure_ref" and a.get("ref")]
    if figrefs and any(str(x) in hay for x in figrefs):
        score += 3
    elif figrefs:
        score += 1
    return score


def _transform(asset, subject):
    entry = {k: copy.deepcopy(v) for k, v in asset.items()
             if k not in ("r2_key", "r2_key_renderer", "r2_key_alias")}
    r2 = asset.get("r2_key")
    if not r2:
        prefix = SUBJECT_LANE_PREFIX.get(subject, "assets")
        r2 = prefix + "/" + _basename(asset.get("file"))
    entry["url"] = "/img/" + str(r2).lstrip("/")
    return entry


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--master", default=str(MASTER))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    master_path = Path(args.master)
    raw_before = master_path.read_bytes()
    sha_before = hashlib.sha256(raw_before).hexdigest()
    records = [json.loads(l) for l in raw_before.decode("utf-8").splitlines() if l.strip()]
    work = copy.deepcopy(records) if args.dry_run else records
    by_id = defaultdict(list)
    for idx, rec in enumerate(work):
        by_id[rec.get("id")].append(idx)

    report = []
    totals = Counter()
    for group, fname, default_op in GROUPS:
        g = {"group": group, "file": fname, "rows": 0, "applied_new": 0,
             "already": 0, "assets_added": 0, "assets_replaced": 0,
             "assets_dropped": 0, "ops": Counter(),
             "unmatched": [], "subject_mismatch": [], "ambiguous": []}
        report.append(g)
        path = TOPICFIX / fname
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            g["rows"] += 1
            totals["rows"] += 1
            rid, subj = row.get("id"), row.get("subject")
            cand = by_id.get(rid, [])
            if not cand:
                g["unmatched"].append(rid)
                totals["unmatched"] += 1
                continue
            cand = [i for i in cand if (work[i].get("subject") or "") == subj]
            if not cand:
                g["subject_mismatch"].append(rid)
                totals["subject_mismatch"] += 1
                continue
            if len(cand) > 1:
                scored = sorted((_cohort_score(work[i], row), i) for i in cand)
                if scored[-1][0] == scored[-2][0]:
                    g["ambiguous"].append(rid)
                    totals["ambiguous"] += 1
                    continue
                idx = scored[-1][1]
            else:
                idx = cand[0]
            rec = work[idx]
            ops = row.get("ops") or ([default_op] if default_op else ["append"])
            op = ops[0]
            g["ops"][op] += 1
            corr_assets = row.get("assets") or []
            current = rec.get("assets") or []
            if op == "drop":
                drop_names = {_basename(a.get("file")) for a in corr_assets}
                kept = [a for a in current
                        if _basename(a.get("file")) not in drop_names
                        or not a.get("file")]
                dropped = len(current) - len(kept)
                if dropped:
                    rec["assets"] = kept
                    g["applied_new"] += 1
                    g["assets_dropped"] += dropped
                    totals["applied_new"] += 1
                else:
                    g["already"] += 1
                continue
            if op == "replace" and group == "visual-languages":
                result = []
                for ca in corr_assets:
                    ex = next((a for a in current
                               if _basename(a.get("file")) == _basename(ca.get("file"))),
                              None)
                    if ex is not None:
                        entry = copy.deepcopy(ex)
                        entry["url"] = "/img/" + str(ca.get("r2_key")).lstrip("/")
                    else:
                        entry = _transform(ca, subj)
                    result.append(entry)
                if result == current:
                    g["already"] += 1
                else:
                    rec["assets"] = result
                    g["applied_new"] += 1
                    g["assets_replaced"] += len(result)
                    totals["applied_new"] += 1
                continue
            if op == "replace":
                result = [_transform(a, subj) for a in corr_assets]
                if result == current:
                    g["already"] += 1
                else:
                    rec["assets"] = result
                    g["applied_new"] += 1
                    g["assets_replaced"] += len(result)
                    totals["applied_new"] += 1
                continue
            # append
            have = {_basename(a.get("file")) for a in current
                    if isinstance(a, dict) and a.get("file")}
            added = 0
            for ca in corr_assets:
                if _basename(ca.get("file")) in have:
                    continue
                current.append(_transform(ca, subj))
                have.add(_basename(ca.get("file")))
                added += 1
            if added:
                rec["assets"] = current
                g["applied_new"] += 1
                g["assets_added"] += added
                totals["applied_new"] += 1
            else:
                g["already"] += 1

    out_bytes = b"".join((json.dumps(r, ensure_ascii=False) + "\n").encode("utf-8")
                          for r in work)
    sha_after = hashlib.sha256(out_bytes).hexdigest()
    print(json.dumps({
        "dry_run": args.dry_run, "master_lines": len(records),
        "sha256_before": sha_before, "sha256_after_write": sha_after,
        "totals": dict(totals),
        "groups": [{**{k: v for k, v in g.items()
                       if k not in ("unmatched", "subject_mismatch", "ambiguous", "ops")},
                    "ops": dict(g["ops"])} for g in report],
    }, indent=2))
    for g in report:
        for k in ("unmatched", "subject_mismatch", "ambiguous"):
            if g[k]:
                print(f"SKIP {g['group']} {k}: {g[k][:25]}")

    if args.dry_run:
        return 0
    tmp = master_path.with_suffix(".jsonl.tmp")
    tmp.write_bytes(out_bytes)
    tmp.replace(master_path)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log = [
        f"\n## Visual-assets run {stamp}",
        f"- sha256 before: `{sha_before}`",
        f"- sha256 after: `{sha_after}`",
        f"- totals: {dict(totals)}",
        "",
        "| group | rows | applied_new | already | assets added | assets replaced | assets dropped | unmatched | subject mismatch | ambiguous | ops |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for g in report:
        log.append(
            f"| {g['group']} | {g['rows']} | {g['applied_new']} | {g['already']} | "
            f"{g['assets_added']} | {g['assets_replaced']} | {g['assets_dropped']} | "
            f"{len(g['unmatched'])} | {len(g['subject_mismatch'])} | {len(g['ambiguous'])} | "
            f"{dict(g['ops'])} |")
    for g in report:
        for k in ("unmatched", "subject_mismatch", "ambiguous"):
            if g[k]:
                log.append(f"- SKIP {g['group']} {k}: {g[k]}")
    MERGE_DIR.mkdir(parents=True, exist_ok=True)
    with open(MERGE_DIR / "MERGE_LOG.md", "a", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")

    summary = [
        "# Visual-assets merge (phase 2) — summary",
        "",
        f"Master sha256 after: `{sha_after}` (lines: {len(records)}).",
        "Every new/changed asset entry carries explicit `url=/img/<r2_key>`;",
        "convert_master.py passes `/img/` urls through verbatim.",
        "",
        "| group | rows | applied_new | already | assets added | assets replaced | assets dropped | unmatched | subject mismatch | ambiguous | ops |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for g in report:
        summary.append(
            f"| {g['group']} | {g['rows']} | {g['applied_new']} | {g['already']} | "
            f"{g['assets_added']} | {g['assets_replaced']} | {g['assets_dropped']} | "
            f"{len(g['unmatched'])} | {len(g['subject_mismatch'])} | {len(g['ambiguous'])} | "
            f"{dict(g['ops'])} |")
    summary += ["", f"Totals: {dict(totals)}", "",
                "Skip lists are in MERGE_LOG.md. Regenerate with:",
                "`python3 pipeline/topicfix-merge/apply_visual_assets.py` (see `--dry-run`).", ""]
    (MERGE_DIR / "SUMMARY-visual-assets.md").write_text("\n".join(summary), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
