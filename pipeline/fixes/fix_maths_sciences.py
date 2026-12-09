#!/usr/bin/env python3
"""Deterministic fixes for Maths + Sciences mapped data (step 1 of the
recommended-fix sequence). Implements, from data/review/maths-sciences-REVIEW.md
and data/review/CONSISTENCY.md:

F1  German purge (sciences): drop records whose source.paper_url contains
    "German" (the xtremepape [German] paper mirror). Detector is paper_url
    ONLY (canonical paper_file names carry no language marker; ms_url is the
    English markscheme and must not trigger). Also drops the paired
    paper+markscheme entries for those papers from sciences papers.json.
    Purged ids -> pipeline/fixes/german_purged_ids.txt.
F2  Difficulty recompute to core|hard|enrichment:
    - Maths batch-1 (sessions 2025-11 / 2026-05, legacy easy|medium|hard):
      recompute with the exact batch-2 heuristic from
      pipeline/maths/extract_segment.py::difficulty_guess (enrichment if
      total>=9 or >=4 parts or prove/justify/show command with total>=5;
      core if total<=5 and <=2 parts and no prove/justify/show command;
      else hard). A literal string remap is WRONG (39/169 batch-1 "medium"
      meet the widened core rule). Batch-2 records are not touched.
    - Sciences (legacy easy|medium|hard): pipeline/sciences/build.py has a
      legacy-vocab heuristic, so the caller-specified rule is implemented
      and documented here: enrichment if total_marks>=12 or paper=="3" or
      >=4 parts or any part command in {Evaluate, Discuss, Justify};
      else core if total<=5 and <=2 parts and every non-empty part
      command_term is a recall command {State, Name, Identify, List, Give,
      Define, Label, Annotate} (empty command_term is neutral; MCQ records
      have parts=[] and total=1, so they are core); else hard.
F3  Maths merged-final-part re-segmentation + ''-label single parts:
    For records whose non-null part marks sum != total_marks, scan each part
    text for inline sequential part labels (next top-level letter after the
    part's own letter, skipping "i" per IB convention h,j,k): a label counts
    only if a [N] marks bracket precedes it within the current segment and
    it is not a "part (x)" cross-reference. Split there; each segment's marks
    = sum of its [N] brackets. Accept the split ONLY if the new part marks
    then sum exactly to total_marks (otherwise revert and flag the record
    `p3_merged_final_part`, do not guess). Markscheme blobs for a split part
    are split at the same sequential "(x)" markers where present in the blob;
    new labels with no blob marker get "" and the record is flagged
    `markscheme_part_unmatched`. ''-label single-part records: relabel from
    the markscheme only if exactly one non-empty MS key != "" exists
    (observed: none -- MS keys are {} or {""}); otherwise flag
    `empty_part_label`.
F4  Records with no markscheme parts (empty dict, or every value blank) must
    carry review_flag `missing_markscheme` (added if absent).

NOT touched: topic_codes (LLM re-tag lanes own those), other lanes' files,
maths papers.json, corpus files.

Idempotent: a second run makes no data changes (German already gone, P3
records already reconcile or already flagged, difficulty values already
recomputed by the same deterministic rules, flags already present).
`--dry-run` prints every count and writes nothing.

Usage:
  python3 pipeline/fixes/fix_maths_sciences.py [--dry-run]
Outputs (real run only): data/mapping/{maths,sciences}/questions.jsonl,
data/mapping/sciences/papers.json (German paper/MS entries only),
pipeline/fixes/{german_purged_ids,p3_fixed_ids,p3_flagged_ids,
empty_label_flagged_ids}.txt (written only when non-empty or absent, so a
re-run never erases an earlier list), and an appended run section in
pipeline/fixes/FIX_LOG.md. Unchanged records keep their original raw lines.
"""
import argparse
import collections
import copy
import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MATHS_Q = ROOT / "data/mapping/maths/questions.jsonl"
SCI_Q = ROOT / "data/mapping/sciences/questions.jsonl"
SCI_PAPERS = ROOT / "data/mapping/sciences/papers.json"
FIXDIR = ROOT / "pipeline/fixes"

GERMAN_RE = re.compile(r"german", re.I)
BRACKET_RE = re.compile(r"\[\s*(\d{1,2})\s*(?:marks?)?\s*\]")
LABEL_RE = re.compile(r"\(([a-k])\)")
SEQ = [c for c in "abcdefghjklmnop" if c != "i"]  # IB skips (i): ... g, h, j, k
NEXT_LETTER = {SEQ[i]: SEQ[i + 1] for i in range(len(SEQ) - 1)}

MATHS_BATCH1_SESSIONS = {"2025-11", "2026-05"}
# Copied from pipeline/maths/extract_segment.py COMMANDS (order matters).
MATHS_COMMANDS = ["Show that", "Prove that", "Hence find", "Hence", "Find",
                  "Calculate", "Determine", "Evaluate", "Solve", "Prove",
                  "Justify", "Show", "Sketch", "Draw", "Plot", "State",
                  "Write", "Expand", "Factorise", "Factorize", "Simplify",
                  "Differentiate", "Integrate", "Estimate", "Predict",
                  "Comment", "Explain", "Describe", "Identify", "List",
                  "Give", "Use", "Verify", "Consider", "Let", "Deduce",
                  "Obtain", "Express", "Convert"]

SCI_RECALL = {"State", "Name", "Identify", "List", "Give", "Define",
              "Label", "Annotate"}
SCI_EXT_EVAL = {"Evaluate", "Discuss", "Justify"}


# ---------------------------------------------------------------- utilities
def load_jsonl(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    records, raw = [], []
    for line in lines:
        if line.strip():
            records.append(json.loads(line))
            raw.append(line)
    return records, raw


def dump(rec):
    return json.dumps(rec, ensure_ascii=False)


def add_flag(rec, flag):
    flags = rec.setdefault("review_flags", [])
    if flag not in flags:
        flags.append(flag)
        return True
    return False


def has_no_ms(rec):
    parts = (rec.get("markscheme") or {}).get("parts") or {}
    return (not parts) or all(not str(v or "").strip() for v in parts.values())


def maths_command_term(text):
    t = (text or "").strip()
    for c in MATHS_COMMANDS:
        if re.match(re.escape(c) + r"\b", t, re.I):
            return c
    return None


def maths_difficulty(total, parts):
    """Exact copy of extract_segment.difficulty_guess logic."""
    if total is None:
        total = sum(p.get("marks") or 0 for p in parts)
    hard_cmd = any(c and c.lower().startswith(("prove", "justify", "show"))
                   for c in (p.get("command_term") for p in parts))
    if total >= 9 or len(parts) >= 4 or (hard_cmd and total >= 5):
        return "enrichment"
    if total <= 5 and len(parts) <= 2 and not hard_cmd:
        return "core"
    return "hard"


def sci_difficulty(rec):
    """Caller-specified sciences rule (see module docstring F2)."""
    parts = rec.get("parts") or []
    total = rec.get("total_marks") or 0
    cmds = [p.get("command_term") for p in parts]
    if (total >= 12 or rec.get("paper") == "3" or len(parts) >= 4
            or any(c in SCI_EXT_EVAL for c in cmds)):
        return "enrichment"
    if total <= 5 and len(parts) <= 2 and all(
            (not c) or c in SCI_RECALL for c in cmds):
        return "core"
    return "hard"


def write_id_list(path, ids):
    """Write ids (sorted, one per line) only if non-empty or file absent,
    so an idempotent re-run never erases a previously written list."""
    if ids or not path.exists():
        path.write_text("".join(f"{i}\n" for i in sorted(ids)), encoding="utf-8")
        return True
    return False


# ---------------------------------------------------------------- F3 helpers
def find_sequential_hits(text, label):
    """Inline (x) hits in `text` that are the next top-level letter after
    `label`'s letter (then the next after that, etc.), with a [N] bracket
    before the hit inside the current segment and not a 'part (x)' ref."""
    m = re.match(r"([a-z])", label or "")
    if not m or m.group(1) not in NEXT_LETTER:
        return []
    expected = NEXT_LETTER[m.group(1)]
    chosen = []
    for h in LABEL_RE.finditer(text):
        if h.group(1) != expected:
            continue
        seg_start = chosen[-1].end() if chosen else 0
        if not BRACKET_RE.search(text[seg_start:h.start()]):
            continue
        pre = text[max(0, h.start() - 14):h.start()]
        if re.search(r"\bparts?\s*$", pre):
            continue
        chosen.append(h)
        expected = NEXT_LETTER.get(expected)
        if expected is None:
            break
    return chosen


def split_ms_blob(blob, orig_label, new_labels):
    """Split a markscheme blob at sequential '(x)' markers for new_labels.
    Returns {label: text} incl. orig_label. Markers not found -> ""."""
    out = {}
    bounds = [(0, orig_label)]
    pos = 0
    for lab in new_labels:
        found = None
        for h in re.finditer(r"\(" + re.escape(lab) + r"\)", blob[pos:]):
            start = pos + h.start()
            pre = blob[max(0, start - 14):start]
            if re.search(r"\bparts?\s*$", pre):
                continue
            if start > 0 and not blob[start - 1].isspace():
                continue
            found = start
            break
        if found is None:
            break
        bounds.append((found, lab))
        pos = found + 1
    for i, (start, lab) in enumerate(bounds):
        end = bounds[i + 1][0] if i + 1 < len(bounds) else len(blob)
        seg = blob[start:end].strip()
        if lab != orig_label:
            seg = re.sub(r"^\([a-k]\)\s*", "", seg)
        out[lab] = seg
    for lab in new_labels:
        out.setdefault(lab, "")
    return out


def try_p3_fix(rec):
    """Attempt deterministic re-segmentation. Returns (fixed, split_info)
    where split_info = [(orig_label, [new_labels])]. Mutates rec only on
    exact total reconciliation."""
    parts = rec.get("parts") or []
    total = rec.get("total_marks")
    new_parts, split_info = [], []
    for p in parts:
        hits = find_sequential_hits(p.get("text") or "", p.get("label") or "")
        if not hits:
            new_parts.append(dict(p))
            continue
        bounds = [0] + [h.start() for h in hits]
        labels = [p["label"]] + [h.group(1) for h in hits]
        segs = []
        for si, lab in enumerate(labels):
            end = bounds[si + 1] if si + 1 < len(bounds) else len(p["text"])
            seg = (p["text"][bounds[si]:end] or "").strip()
            if si > 0:
                seg = re.sub(r"^\([a-k]\)\s*", "", seg)
            marks_list = [int(x) for x in BRACKET_RE.findall(seg)]
            if not marks_list:
                return False, []
            segs.append({"label": lab, "text": seg, "marks": sum(marks_list),
                         "command_term": maths_command_term(seg)})
        new_parts.extend(segs)
        split_info.append((p["label"], labels[1:], len(segs)))
    if not split_info or not isinstance(total, int):
        return False, []
    if any(p.get("marks") is None for p in new_parts):
        return False, []
    if sum(p["marks"] for p in new_parts) != total:
        return False, []
    # Accept: replace parts, then try to re-segment markscheme blobs.
    label_counts = collections.Counter(p.get("label") for p in parts)
    rec["parts"] = new_parts
    ms = rec.get("markscheme") or {}
    ms_parts = ms.get("parts") or {}
    if ms_parts:
        new_ms_parts = dict(ms_parts)
        ms_created_empty = False
        for orig_label, new_labels, n_segs in split_info:
            if label_counts.get(orig_label, 0) != 1:
                continue  # duplicate label: MS blob is ambiguous, leave it
            blob = ms_parts.get(orig_label)
            if blob is None:
                for lab in new_labels:
                    new_ms_parts[lab] = ""
                    ms_created_empty = True
                continue
            pieces = split_ms_blob(blob, orig_label, new_labels)
            for lab, txt in pieces.items():
                new_ms_parts[lab] = txt
            if any(not (pieces.get(lab) or "") for lab in new_labels):
                ms_created_empty = True
        # Rebuild in (new) part order where possible for readability.
        ordered = {}
        for p in new_parts:
            if p["label"] in new_ms_parts and p["label"] not in ordered:
                ordered[p["label"]] = new_ms_parts[p["label"]]
        for k, v in new_ms_parts.items():
            ordered.setdefault(k, v)
        ms["parts"] = ordered
        rec["markscheme"] = ms
        if ms_created_empty:
            add_flag(rec, "markscheme_part_unmatched")
    return True, split_info


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="report all counts, write nothing")
    args = ap.parse_args()
    dry = args.dry_run
    counts = collections.Counter()
    transitions = collections.Counter()

    maths, maths_raw = load_jsonl(MATHS_Q)
    sci, sci_raw = load_jsonl(SCI_Q)
    sci_papers_text = SCI_PAPERS.read_text(encoding="utf-8")
    sci_papers = json.loads(sci_papers_text)
    maths_before = {r["id"]: dump(r) for r in maths}
    sci_before = {r["id"]: dump(r) for r in sci}

    # ---- F1 German purge (sciences, paper_url only)
    def is_german(r):
        return bool(GERMAN_RE.search((r.get("source") or {}).get("paper_url") or ""))

    german = [r for r in sci if is_german(r)]
    german_ids = [r["id"] for r in german]
    counts["F1_german_purged"] = len(german)
    german_by_subject = dict(collections.Counter(r.get("subject") for r in german))
    german_by_session = dict(collections.Counter(r.get("session") for r in german))
    sci_kept, sci_kept_raw = [], []
    for r, raw in zip(sci, sci_raw):
        if not is_german(r):
            sci_kept.append(r)
            sci_kept_raw.append(raw)
    german_paper_files = {(r.get("source") or {}).get("paper_file") for r in german}
    german_paper_entries = [p for p in sci_papers
                            if p.get("role") == "paper"
                            and GERMAN_RE.search(p.get("url") or "")]
    remove_filenames = {p["filename"] for p in german_paper_entries}
    for p in german_paper_entries:
        if p.get("paired_with"):
            remove_filenames.add(p["paired_with"])
    remove_filenames |= {p["filename"] for p in sci_papers
                         if p.get("paired_with") in remove_filenames}
    papers_kept = [p for p in sci_papers if p.get("filename") not in remove_filenames]
    counts["F1_sci_papers_entries_removed"] = len(sci_papers) - len(papers_kept)
    sci = sci_kept

    # ---- F3 Maths P3 re-segmentation + ''-label handling
    p3_fixed_ids, p3_flagged_ids = [], []
    empty_flagged_ids, empty_relabelled_ids = [], []
    for r in maths:
        parts = r.get("parts") or []
        # ''-label single-part records
        if len(parts) == 1 and parts[0].get("label") == "":
            ms_parts = (r.get("markscheme") or {}).get("parts") or {}
            nonempty = [k for k, v in ms_parts.items()
                        if k != "" and str(v or "").strip()]
            if len(nonempty) == 1:
                new_label = nonempty[0]
                parts[0]["label"] = new_label
                if "" in ms_parts:
                    ms_parts[new_label] = ms_parts.pop("")
                counts["F3_empty_label_relabelled"] += 1
                empty_relabelled_ids.append(r["id"])
            else:
                if add_flag(r, "empty_part_label"):
                    counts["F3_empty_label_flagged_new"] += 1
                counts["F3_empty_label_flagged_total"] += 1
                empty_flagged_ids.append(r["id"])
            continue
        # merged-final-part candidates: no null marks, sum != total
        if (parts and all(p.get("marks") is not None for p in parts)
                and isinstance(r.get("total_marks"), int)
                and sum(p["marks"] for p in parts) != r["total_marks"]):
            snapshot = copy.deepcopy(r)
            fixed, _info = try_p3_fix(r)
            if fixed:
                counts["F3_p3_fixed"] += 1
                p3_fixed_ids.append(r["id"])
            else:
                r.clear()
                r.update(snapshot)
                if add_flag(r, "p3_merged_final_part"):
                    counts["F3_p3_flagged_new"] += 1
                counts["F3_p3_flagged_total"] += 1
                p3_flagged_ids.append(r["id"])

    # ---- F2 difficulty recompute
    maths_diff_before_batch1 = collections.Counter(
        r.get("difficulty_guess") for r in maths
        if r.get("session") in MATHS_BATCH1_SESSIONS)
    for r in maths:
        if r.get("session") in MATHS_BATCH1_SESSIONS:
            new = maths_difficulty(r.get("total_marks"), r.get("parts") or [])
            old = r.get("difficulty_guess")
            if new != old:
                r["difficulty_guess"] = new
                counts["F2_maths_batch1_changed"] += 1
                transitions[f"maths_batch1:{old}->{new}"] += 1
    maths_diff_after_batch1 = collections.Counter(
        r.get("difficulty_guess") for r in maths
        if r.get("session") in MATHS_BATCH1_SESSIONS)

    sci_diff_before = collections.Counter(r.get("difficulty_guess") for r in sci)
    for r in sci:
        new = sci_difficulty(r)
        old = r.get("difficulty_guess")
        if new != old:
            r["difficulty_guess"] = new
            counts["F2_sci_changed"] += 1
            transitions[f"sci:{old}->{new}"] += 1
    sci_diff_after = collections.Counter(r.get("difficulty_guess") for r in sci)

    # ---- F4 missing_markscheme flags
    for lane, records in (("maths", maths), ("sciences", sci)):
        n = 0
        for r in records:
            if has_no_ms(r) and add_flag(r, "missing_markscheme"):
                n += 1
        counts[f"F4_missing_ms_flag_added_{lane}"] = n

    summary = {
        "dry_run": dry,
        "counts": dict(sorted(counts.items())),
        "transitions": dict(sorted(transitions.items())),
        "german_by_subject": german_by_subject,
        "german_by_session": german_by_session,
        "german_sample_ids": german_ids[:5],
        "maths_batch1_difficulty_before": dict(maths_diff_before_batch1),
        "maths_batch1_difficulty_after": dict(maths_diff_after_batch1),
        "sci_difficulty_before_kept": dict(sci_diff_before),
        "sci_difficulty_after": dict(sci_diff_after),
        "maths_records": len(maths),
        "sci_records_before": len(sci) + len(german),
        "sci_records_after": len(sci),
        "p3_fixed_ids": sorted(p3_fixed_ids),
        "p3_flagged_ids": sorted(p3_flagged_ids),
        "empty_label_flagged_count": len(empty_flagged_ids),
        "empty_label_relabelled_ids": sorted(empty_relabelled_ids),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if dry:
        print("DRY-RUN: no files written")
        return 0

    # ---- writes (unchanged records keep their original raw line)
    def write_jsonl(path, records, raw_lines, before_map):
        out = []
        for rec, raw in zip(records, raw_lines):
            out.append(raw if dump(rec) == before_map.get(rec["id"]) else dump(rec))
        path.write_text("\n".join(out) + "\n", encoding="utf-8")

    write_jsonl(MATHS_Q, maths, maths_raw, maths_before)
    write_jsonl(SCI_Q, sci, sci_kept_raw, sci_before)
    if len(papers_kept) != len(sci_papers):
        text = json.dumps(papers_kept, indent=2, ensure_ascii=False)
        if sci_papers_text.endswith("\n"):
            text += "\n"
        SCI_PAPERS.write_text(text, encoding="utf-8")
    write_id_list(FIXDIR / "german_purged_ids.txt", german_ids)
    write_id_list(FIXDIR / "p3_fixed_ids.txt", p3_fixed_ids)
    write_id_list(FIXDIR / "p3_flagged_ids.txt", p3_flagged_ids)
    write_id_list(FIXDIR / "empty_label_flagged_ids.txt", empty_flagged_ids)
    if empty_relabelled_ids:
        write_id_list(FIXDIR / "empty_label_relabelled_ids.txt",
                      empty_relabelled_ids)

    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    log_path = FIXDIR / "FIX_LOG.md"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(f"\n## Run {stamp} (fix_maths_sciences.py)\n\n")
        f.write("```json\n" + json.dumps(summary, indent=2, ensure_ascii=False) + "\n```\n")
        f.write(f"German papers.json entries removed: {sorted(remove_filenames)}\n")
    print(f"WROTE maths={MATHS_Q} sciences={SCI_Q} papers_entries_removed="
          f"{counts['F1_sci_papers_entries_removed']} log={log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
