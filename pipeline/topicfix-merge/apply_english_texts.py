#!/usr/bin/env python3
"""Apply English full-text corrections + the 4-way split to master.

Inputs: data/topicfix/english-texts_corrections.jsonl (34 rows),
data/mapping/languages/questions.jsonl (batch1, for split clones).
Instructions: data/topicfix/english-texts_SUMMARY.md §Merge instructions.

- Non-split rows (18 master ids: 12 real P1 + 6 predicted): set
  stem_text := stem_text_full (HL/SL rows of an id are identical;
  asserted), parts unchanged (asserted equal, else reported).
  Flags: drop text_missing_copyright everywhere; drop
  no_guiding_question except keep it on the SportNZ record
  (2025-05 TZ3 text1, guiding question not recovered); keep
  visual_stimulus / sl_hl_identical_texts /
  guiding_question_not_in_paper_text_layer as-is.
- Split: master ENLL-HL-2025-05-TZ1-P1-text1 (corrupt merge of
  m25+n25 x HL/SL) is replaced by 4 records cloned from batch1
  (non-stem fields from batch1; master enrichment keys filled from
  the merged record), ids ENLL-{HL,SL}-2025-05-TZ1-P1-text1 and
  ENLL-{HL,SL}-2025-11-TZ1-P1-text1 in that order at the merged
  record's position.  Codes: HL/SL tt-advertisement.01 (m25) and
  tt-online-article.01 (n25 BBC, per markscheme "Online article");
  titles for the new codes live in site/tools/topic_titles.json
  (consolidate_titles.py OVERLAY).  Flags: apartment pair keeps
  no_guiding_question; BBC pair drops both suppression flags.
- Every touched record gets review_flag "english_texts_restore" and
  source["english_texts_restore"] note.  topic_history appends the
  previous codes only where codes change (the split records).
- Pre-check: English-subject records must deep-equal the
  pre-remaining-review backup (no drift since CS merge); abort if not.
Idempotent: reruns find stems already restored / split already done.
Writes MERGE_LOG.md (appended section) + SUMMARY-english-texts.md.
--dry-run reports without writing master or logs.
"""
import argparse
import copy
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MASTER = ROOT / "data" / "master" / "questions.jsonl"
BACKUP = ROOT / "data" / "backup-prefixed" / "pre-remaining-review" / "questions.jsonl"
CORR = ROOT / "data" / "topicfix" / "english-texts_corrections.jsonl"
BATCH1 = ROOT / "data" / "mapping" / "languages" / "questions.jsonl"
MERGE_DIR = ROOT / "pipeline" / "topicfix-merge"
MERGED_ID = "ENLL-HL-2025-05-TZ1-P1-text1"
SPLIT_ORDER = [  # (new id, session, level, new topic code)
    ("ENLL-HL-2025-05-TZ1-P1-text1", "2025-05", "HL", "en.all.hl.p1.tt-advertisement.01"),
    ("ENLL-SL-2025-05-TZ1-P1-text1", "2025-05", "SL", "en.all.sl.p1.tt-advertisement.01"),
    ("ENLL-HL-2025-11-TZ1-P1-text1", "2025-11", "HL", "en.all.hl.p1.tt-online-article.01"),
    ("ENLL-SL-2025-11-TZ1-P1-text1", "2025-11", "SL", "en.all.sl.p1.tt-online-article.01"),
]
NOTE_BY_STATUS = {
    "restored_pdf": "full passage restored from english-texts lane (pdftotext)",
    "restored_recovered_original": "full passage restored from english-texts lane (recovered original)",
    "restored_pdf_predicted": "full passage restored from english-texts lane (predicted-paper pdftotext)",
}


def is_sportnz(rows):
    r = rows[0]
    return (r.get("session") == "2025-05" and r.get("tz") == "TZ3"
            and str(r.get("q_no")) == "text1")


def touch(rec, status, keep_no_guiding):
    flags = [f for f in (rec.get("review_flags") or [])
             if f != "text_missing_copyright"
             and not (f == "no_guiding_question" and not keep_no_guiding)]
    if "english_texts_restore" not in flags:
        flags.append("english_texts_restore")
    rec["review_flags"] = flags
    src = rec.get("source")
    if not isinstance(src, dict):
        src = {}
        rec["source"] = src
    src["english_texts_restore"] = NOTE_BY_STATUS.get(
        status, "full passage restored from english-texts lane")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--master", default=str(MASTER))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    master_path = Path(args.master)
    raw_before = master_path.read_bytes()
    sha_before = hashlib.sha256(raw_before).hexdigest()
    records = [json.loads(l) for l in raw_before.decode("utf-8").splitlines() if l.strip()]

    # --- pre-check: no English drift vs pre-remaining-review backup ---
    # (or the already-applied post-restore state, for idempotent reruns)
    corr_rows = [json.loads(l) for l in CORR.read_text(encoding="utf-8").splitlines()
                 if l.strip()]

    def _already_applied(recs):
        by_id = {}
        for r in recs:
            by_id.setdefault(r.get("id"), []).append(r)
        for row in corr_rows:
            target = row["prov"] if row.get("split_needed") else row["id"]
            hits = by_id.get(target, [])
            if len(hits) != 1:
                return False
            if (hits[0].get("stem_text") or "") != (row.get("stem_text_full") or ""):
                return False
        return True

    if BACKUP.exists():
        bak = [json.loads(l) for l in BACKUP.read_text(encoding="utf-8").splitlines()
               if l.strip()]
        eng = lambda rs: [r for r in rs if str(r.get("subject") or "").startswith("English")]
        if eng(records) != eng(bak) and not _already_applied(records):
            print("ABORT: English records drifted vs pre-remaining-review backup")
            return 2
    print(f"pre-check OK: English records unchanged vs backup (or already restored); master sha {sha_before[:12]}…")

    work = copy.deepcopy(records) if args.dry_run else records
    rows = [json.loads(l) for l in CORR.read_text(encoding="utf-8").splitlines() if l.strip()]
    by_id_rows = defaultdict(list)
    for r in rows:
        by_id_rows[r["id"]].append(r)
    batch = {}
    for line in BATCH1.read_text(encoding="utf-8").splitlines():
        if line.strip():
            b = json.loads(line)
            batch.setdefault(b.get("id"), []).append(b)

    counts = Counter()
    problems = []

    def find_master(rid):
        hits = [i for i, r in enumerate(work) if r.get("id") == rid]
        return hits

    # --- split handling first (needs merged record + batch clones) ---
    merged_idx = [i for i, r in enumerate(work) if r.get("id") == MERGED_ID]
    split_rows = [r for r in rows if r.get("split_needed")]
    split_stems = {r["prov"]: r for r in split_rows}
    # Pre-split state: the merged record still carries the Removed
    # placeholder stem (its id coincides with the HL-m25 split id).
    merged_still_merged = (len(merged_idx) == 1
                           and "Removed for copyright"
                           in (work[merged_idx[0]].get("stem_text") or ""))
    already_split = False
    if merged_still_merged:
        merged = work[merged_idx[0]]
        new_records = []
        for new_id, session, level, code in SPLIT_ORDER:
            if new_id not in split_stems:
                problems.append(f"split: no correction row prov={new_id}")
                continue
            brow = split_stems[new_id]
            clones = batch.get(new_id, [])
            if len(clones) != 1:
                problems.append(f"split: batch1 count {len(clones)} for {new_id}")
                continue
            rec = copy.deepcopy(clones[0])
            # fill master-enrichment keys absent in batch1 from merged record
            for k in ("canonical_lane", "canonical_source", "eras_seen"):
                if k not in rec and k in merged:
                    rec[k] = copy.deepcopy(merged[k])
            rec["dup_group_size"] = 1
            # sources: the merged entry for this prov, else synthesise shape
            src_entry = next((s for s in (merged.get("sources") or [])
                              if isinstance(s, dict) and s.get("id") == new_id), None)
            if src_entry is None:
                src_entry = {
                    "lane": "languages", "id": new_id,
                    "provenance_type": "IB past paper",
                    "era": rec.get("era"), "subject": rec.get("subject"),
                    "course": rec.get("course"), "session": rec.get("session"),
                    "tz": rec.get("tz"), "paper": rec.get("paper"),
                    "q_no": rec.get("q_no"),
                }
            rec["sources"] = [copy.deepcopy(src_entry)]
            rec["canonical_source"] = copy.deepcopy(src_entry)
            old_codes = list(rec.get("topic_codes") or [])
            rec["topic_history"] = [old_codes]
            rec["topic_codes"] = [code]
            rec["topic_confidence"] = "high"
            rec["stem_text"] = brow.get("stem_text_full") or ""
            is_apartment = session == "2025-05"
            touch(rec, brow.get("status"), keep_no_guiding=is_apartment)
            new_records.append(rec)
            counts["split_created"] += 1
        if len(new_records) == 4 and not problems:
            work[merged_idx[0]:merged_idx[0] + 1] = new_records
            counts["split_merged_deleted"] += 1
        else:
            problems.append("split aborted: merged record left in place")
    elif all(any(r.get("id") == nid for r in work) for nid, *_ in SPLIT_ORDER):
        already_split = True
        for new_id, *_ in SPLIT_ORDER:
            r = next(r for r in work if r.get("id") == new_id)
            if (r.get("stem_text") or "") != (split_stems[new_id].get("stem_text_full") or ""):
                problems.append(f"split already present but stem differs: {new_id}")
        counts["split_already_present"] += 4
    else:
        problems.append(f"split: unexpected master state for {MERGED_ID} "
                        f"(merged hits={len(merged_idx)})")

    # --- non-split rows grouped by master id ---
    for mid, mrows in by_id_rows.items():
        if any(r.get("split_needed") for r in mrows):
            continue
        stems = {r.get("stem_text_full") or "" for r in mrows}
        if len(stems) != 1:
            problems.append(f"{mid}: correction rows disagree on stem_text_full")
            continue
        full = stems.pop()
        hits = find_master(mid)
        if len(hits) != 1:
            problems.append(f"{mid}: master hits={len(hits)}")
            continue
        rec = work[hits[0]]
        if (rec.get("subject") or "") != (mrows[0].get("subject") or ""):
            problems.append(f"{mid}: subject mismatch {rec.get('subject')} vs {mrows[0].get('subject')}")
            continue
        if (rec.get("parts") or []) != (mrows[0].get("parts") or []):
            problems.append(f"{mid}: parts differ from correction copy (left unchanged)")
        status = mrows[0].get("status")
        if (rec.get("stem_text") or "") == full and "english_texts_restore" in (rec.get("review_flags") or []):
            counts["already"] += 1
            continue
        rec["stem_text"] = full
        touch(rec, status, keep_no_guiding=is_sportnz(mrows))
        counts["restored"] += 1

    # --- post-checks ---
    removed_left = [r.get("id") for r in work
                    if str(r.get("subject") or "").startswith("English")
                    and str(r.get("paper") or "") == "1"
                    and "Removed for copyright" in (r.get("stem_text") or "")]
    eng_total = sum(1 for r in work if str(r.get("subject") or "").startswith("English"))
    eng_by_course = Counter((r.get("subject"), r.get("course"))
                            for r in work if str(r.get("subject") or "").startswith("English"))
    out_bytes = b"".join((json.dumps(r, ensure_ascii=False) + "\n").encode("utf-8")
                          for r in work)
    sha_after = hashlib.sha256(out_bytes).hexdigest()

    print(json.dumps({"dry_run": args.dry_run, "sha256_before": sha_before,
                      "sha256_after_write": sha_after, "counts": dict(counts),
                      "problems": problems, "english_total_after": eng_total,
                      "english_by_subject_course": {str(k): v for k, v in sorted(eng_by_course.items(), key=lambda x: str(x[0]))},
                      "removed_marker_remaining_english_p1": removed_left}, indent=2))
    if problems:
        print("PROBLEMS: refusing to write" if not args.dry_run else "PROBLEMS (dry-run)")
        return 1
    if args.dry_run:
        return 0

    tmp = master_path.with_suffix(".jsonl.tmp")
    tmp.write_bytes(out_bytes)
    tmp.replace(master_path)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log = [
        f"\n## English-texts run {stamp}",
        f"- sha256 before: `{sha_before}`",
        f"- sha256 after: `{sha_after}`",
        f"- counts: {dict(counts)}",
        f"- english total after: {eng_total}",
        f"- removed-marker remaining in English P1 stems: {removed_left}",
    ]
    if problems:
        log.append(f"- problems: {problems}")
    MERGE_DIR.mkdir(parents=True, exist_ok=True)
    with open(MERGE_DIR / "MERGE_LOG.md", "a", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
    summary = [
        "# English full-text restore — summary",
        "",
        f"Master sha256 after: `{sha_after}` (lines: {len(work)}).",
        f"Counts: {dict(counts)}.",
        f"English records total after: {eng_total} (before: 67; split net +3).",
        "",
        "| subject | course | records |",
        "|---|---|---|",
    ]
    for (subj, course), n in sorted(eng_by_course.items(), key=lambda x: str(x[0])):
        summary.append(f"| {subj} | {course} | {n} |")
    summary += [
        "",
        f"English P1 stems still containing 'Removed for copyright': {removed_left}",
        "(blocked predicted records PRED-RV-*/PRED-RDA-ENGLL-UNK per lane SUMMARY).",
        "Split records: " + ", ".join(nid for nid, *_ in SPLIT_ORDER) + ".",
        "Regenerate with: `python3 pipeline/topicfix-merge/apply_english_texts.py` (see `--dry-run`).",
        "",
    ]
    (MERGE_DIR / "SUMMARY-english-texts.md").write_text("\n".join(summary), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
