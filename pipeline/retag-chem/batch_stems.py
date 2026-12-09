#!/usr/bin/env python3
"""LLM re-tag lane (Chemistry): chunked stem batches + resumable judgment appends.

Workflow (see RETAG_SUMMARY_CHEM.md):
  1. Print next unjudged batch of English-medium Chemistry stems:
       python3 pipeline/retag-chem/batch_stems.py batch --size 25
     (records already in judged.jsonl are skipped -> resumable)
  2. Read stems, judge correct S/R code(s) from stem/parts, write a chunk
     JSONL of {id, new_codes, confidence, rationale} (rationale <=15 words),
     one object per line, then append (duplicates skipped):
       python3 pipeline/retag-chem/batch_stems.py append --file chunk.jsonl
  3. Blind self-check on a deterministic 10% sample (hides first-pass verdicts):
       python3 pipeline/retag-chem/batch_stems.py selfcheck
       ... judge again, append to selfcheck_judged.jsonl ...
       python3 pipeline/retag-chem/batch_stems.py selfcheck-compare
  4. Export corrections-only file (new_codes != old_codes):
       python3 pipeline/retag-chem/batch_stems.py export
Chain does NOT modify questions.jsonl. German-medium records are excluded
throughout. NOTE: the "[German]" tag in paper_url is unreliable in this corpus
(both ways), so medium is classified per paper (grouped by paper_url) from
stem language: German stopword tokens vs English stopword tokens. See
RETAG_SUMMARY_CHEM.md for the mismatch audit (189 URL-tagged vs 195 by stem).
"""
import argparse
import collections
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_QUESTIONS = ROOT / "data/mapping/sciences/questions.jsonl"
HERE = Path(__file__).resolve().parent
DEFAULT_JUDGED = HERE / "judged.jsonl"
DEFAULT_SELFCHECK = HERE / "selfcheck_judged.jsonl"
DEFAULT_EXPORT = ROOT / "data/mapping/sciences/chem_topic_corrections.jsonl"

CHEM_CODES = [
    "S1.1", "S1.2", "S1.3", "S1.4", "S1.5",
    "S2.1", "S2.2", "S2.3", "S2.4",
    "S3.1", "S3.2",
    "R1.1", "R1.2", "R1.3", "R1.4",
    "R2.1", "R2.2", "R2.3",
    "R3.1", "R3.2", "R3.3", "R3.4",
]
HL_ONLY = {"R1.4"}  # R1.4 entropy is HL-only topic (syllabus-map SS5)
CONFIDENCE = {"high", "med", "low"}
SEED = 20261209  # same seed as data/review/maths-sciences-REVIEW.md


import re as _re

_GER_TOKENS = {"der", "die", "das", "und", "ist", "mit", "ein", "eine", "einer", "einem",
               "einen", "welche", "welcher", "welches", "wie", "viele", "wird", "werden",
               "sind", "bei", "nach", "vom", "zur", "zum", "im", "als", "auch", "nicht",
               "sich", "zwischen", "durch", "ohne", "über", "unter"}
_ENG_TOKENS = {"the", "which", "what", "is", "are", "of", "following", "given", "used",
               "with", "from", "this", "that", "when", "for", "each"}


def _paper_is_german(records):
    """Classify one paper (records sharing a paper_url) by stem language."""
    text = " ".join(
        (r.get("stem_text") or "") + " " + " ".join(p.get("text") or "" for p in r.get("parts") or [])
        for r in records).lower()
    toks = _re.findall(r"[a-zäöüß]+", text)
    ger = sum(1 for t in toks if t in _GER_TOKENS)
    eng = sum(1 for t in toks if t in _ENG_TOKENS)
    return ger > eng and ger >= 20


def load_english_chem(path):
    rows = [json.loads(l) for l in open(path) if l.strip()]
    chem = [r for r in rows if r.get("subject") == "Chemistry"]
    by_paper = collections.defaultdict(list)
    for r in chem:
        by_paper[(r.get("source") or {}).get("paper_url") or (r.get("source") or {}).get("paper_file")].append(r)
    german_papers = {url for url, recs in by_paper.items() if _paper_is_german(recs)}
    german = [r for r in chem
              if ((r.get("source") or {}).get("paper_url") or (r.get("source") or {}).get("paper_file")) in german_papers]
    german_ids = {r["id"] for r in german}
    english = sorted((r for r in chem if r["id"] not in german_ids), key=lambda r: r["id"])
    return english, german


def load_judged(path):
    if not Path(path).exists():
        return [], {}
    rows = [json.loads(l) for l in open(path) if l.strip()]
    return rows, {r["id"]: r for r in rows}


def fmt_record(rec, verdict=None):
    lines = [f"### {rec['id']}  [{rec.get('course')} {rec.get('paper')} q{rec.get('q_no')} "
             f"marks={rec.get('total_marks')}] old={rec.get('topic_codes')} ({rec.get('topic_confidence')})"]
    flags = rec.get("review_flags") or []
    if flags:
        lines.append(f"flags: {flags}")
    if rec.get("assets"):
        lines.append(f"assets: {[a.get('file') for a in rec['assets']]}")
    if verdict is not None:
        lines.append(f"FIRST-PASS: new={verdict['new_codes']} conf={verdict['confidence']} rationale={verdict['rationale']!r}")
    lines.append("STEM: " + (rec.get("stem_text") or "").strip())
    for p in rec.get("parts") or []:
        lines.append(f"[{p.get('label') or ''} {p.get('marks')}] " + (p.get("text") or "").strip())
    return "\n".join(lines)


def cmd_batch(args):
    english, _ = load_english_chem(args.questions)
    _, judged = load_judged(args.judged)
    todo = [r for r in english if r["id"] not in judged]
    batch = todo[: args.size]
    print(f"# batch: {len(batch)} records (unjudged {len(todo)} of {len(english)} English Chem); "
          f"judged so far: {len(judged)}")
    for rec in batch:
        print(fmt_record(rec))
        print()
    return 0


def validate_row(row, by_id):
    errs = []
    rid = row.get("id")
    if rid not in by_id:
        return [f"{rid}: unknown / non-English-Chem id"]
    rec = by_id[rid]
    codes = row.get("new_codes")
    if not isinstance(codes, list) or len(codes) > 3 or len(set(codes)) != len(codes):
        errs.append(f"{rid}: new_codes must be a list of <=3 distinct codes")
    else:
        bad = [c for c in codes if c not in CHEM_CODES]
        if bad:
            errs.append(f"{rid}: codes not in Chem tree: {bad}")
        if rec.get("course") == "SL" and HL_ONLY & set(codes):
            errs.append(f"{rid}: HL-only code(s) {sorted(HL_ONLY & set(codes))} on SL record")
    if row.get("confidence") not in CONFIDENCE:
        errs.append(f"{rid}: confidence must be high|med|low")
    rat = row.get("rationale") or ""
    if len(rat.split()) > 15:
        errs.append(f"{rid}: rationale >15 words ({len(rat.split())})")
    return errs


def cmd_append(args):
    english, _ = load_english_chem(args.questions)
    by_id = {r["id"]: r for r in english}
    _, existing = load_judged(args.out)
    rows = [json.loads(l) for l in open(args.file) if l.strip()]
    errs = []
    for row in rows:
        errs += validate_row(row, by_id)
    if errs:
        print("REJECTED (no appends):", file=sys.stderr)
        for e in errs:
            print("  " + e, file=sys.stderr)
        return 1
    added = skipped = 0
    with open(args.out, "a") as fh:
        for row in rows:
            if row["id"] in existing:
                skipped += 1
                continue
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            existing[row["id"]] = row
            added += 1
    print(f"appended {added}, skipped-duplicate {skipped} -> {args.out}")
    return 0


def cmd_status(args):
    english, german = load_english_chem(args.questions)
    judged_rows, judged = load_judged(args.judged)
    todo = [r for r in english if r["id"] not in judged]
    print(f"English Chem: {len(english)}  German excluded: {len(german)}  "
          f"judged: {len(judged)}  remaining: {len(todo)}")
    if todo:
        print("next unjudged:", [r["id"] for r in todo[:5]])
    return 0


def cmd_export(args):
    english, _ = load_english_chem(args.questions)
    by_id = {r["id"]: r for r in english}
    judged_rows, judged = load_judged(args.judged)
    missing = [r["id"] for r in english if r["id"] not in judged]
    if missing:
        print(f"WARNING: {len(missing)} English Chem records unjudged, e.g. {missing[:5]}", file=sys.stderr)
    out_rows = []
    for rid in sorted(judged):
        rec = by_id[rid]
        old = rec.get("topic_codes") or []
        new = judged[rid]["new_codes"]
        if set(old) != set(new):
            out_rows.append({
                "id": rid,
                "old_codes": old,
                "new_codes": new,
                "confidence": judged[rid]["confidence"],
                "rationale": judged[rid]["rationale"],
            })
    with open(args.out, "w") as fh:
        for row in out_rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(out_rows)} corrections (of {len(judged)} judged) -> {args.out}")
    return 0


def sample_ids(judged, frac=0.10, seed=SEED):
    ids = sorted(judged)
    rng = random.Random(seed)
    picked = ids[:]
    rng.shuffle(picked)
    return sorted(picked[: round(len(ids) * frac)])


def cmd_selfcheck(args):
    english, _ = load_english_chem(args.questions)
    by_id = {r["id"]: r for r in english}
    _, judged = load_judged(args.judged)
    picked = sample_ids(judged, args.frac)
    print(f"# self-check sample: {len(picked)} of {len(judged)} judged (seed {SEED}, {args.frac:.0%}); "
          f"first-pass verdicts hidden")
    for rid in picked:
        print(fmt_record(by_id[rid]))
        print()
    return 0


def cmd_selfcheck_compare(args):
    _, judged = load_judged(args.judged)
    second_rows, second = load_judged(args.second)
    missing = [i for i in sample_ids(judged, 0.10) if i not in second]
    both = [i for i in second if i in judged]
    agree = [i for i in both if set(second[i]["new_codes"]) == set(judged[i]["new_codes"])]
    print(f"second-pass rows: {len(second)}; compared: {len(both)}; exact-set agreement: "
          f"{len(agree)}/{len(both)}" if both else "no comparable rows")
    if missing:
        print(f"sample ids missing second judgment ({len(missing)}): {missing[:10]}")
    for rid in both:
        if rid not in agree:
            print(f"DISAGREE {rid}: first={judged[rid]['new_codes']} second={second[rid]['new_codes']} "
                  f"second-rationale={second[rid]['rationale']!r}")
    return 0


def cmd_stats(args):
    english, german = load_english_chem(args.questions)
    by_id = {r["id"]: r for r in english}
    judged_rows, judged = load_judged(args.judged)
    stats = {
        "german_excluded": len(german),
        "german_by_url_tag_only": sum(
            1 for r in english + german if "German" in ((r.get("source") or {}).get("paper_url") or "")),
        "english_total": len(english),
        "judged": len(judged),
        "unjudged": len(english) - len(judged),
        "undecidable_low_empty": [r["id"] for r in judged_rows
                                  if r["confidence"] == "low" and r["new_codes"] == []],
        "hl_only_on_sl_new": [rid for rid, r in judged.items()
                              if by_id[rid].get("course") == "SL" and HL_ONLY & set(r["new_codes"])],
        "hl_only_on_sl_old": [r["id"] for r in english
                              if r.get("course") == "SL" and HL_ONLY & set(r.get("topic_codes") or [])],
        "old_code_counts": dict(collections.Counter(
            c for r in english for c in (r.get("topic_codes") or []))),
        "new_code_counts": dict(collections.Counter(
            c for r in judged_rows for c in r["new_codes"])),
        "empty_old": sum(1 for r in english if not r.get("topic_codes")),
        "empty_new_judged": sum(1 for r in judged_rows if not r["new_codes"]),
        "shift_old_to_new": dict(collections.Counter(
            f"{(by_id[r['id']].get('topic_codes') or ['(none)'])}->{r['new_codes']}"
            for r in judged_rows if set(by_id[r["id"]].get("topic_codes") or []) != set(r["new_codes"]))),
        "confidence_counts": dict(collections.Counter(r["confidence"] for r in judged_rows)),
        "by_course_paper_judged": dict(collections.Counter(
            f"{by_id[r['id']].get('course')}-{by_id[r['id']].get('paper')}" for r in judged_rows)),
        "corrections": sum(1 for r in judged_rows
                           if set(by_id[r["id"]].get("topic_codes") or []) != set(r["new_codes"])),
    }
    print(json.dumps(stats, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--questions", default=str(DEFAULT_QUESTIONS))
    ap.add_argument("--judged", default=str(DEFAULT_JUDGED))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("batch"); p.add_argument("--size", type=int, default=25); p.set_defaults(fn=cmd_batch)
    p = sub.add_parser("append"); p.add_argument("--file", required=True); p.add_argument("--out", default=None)
    p.set_defaults(fn=lambda a: cmd_append(argparse.Namespace(questions=a.questions, judged=a.judged,
                                                              file=a.file, out=a.out or a.judged)))
    sub.add_parser("status").set_defaults(fn=cmd_status)
    p = sub.add_parser("export"); p.add_argument("--out", default=str(DEFAULT_EXPORT)); p.set_defaults(fn=cmd_export)
    p = sub.add_parser("selfcheck"); p.add_argument("--frac", type=float, default=0.10); p.set_defaults(fn=cmd_selfcheck)
    p = sub.add_parser("selfcheck-compare"); p.add_argument("--second", default=str(DEFAULT_SELFCHECK))
    p.set_defaults(fn=cmd_selfcheck_compare)
    sub.add_parser("stats").set_defaults(fn=cmd_stats)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
