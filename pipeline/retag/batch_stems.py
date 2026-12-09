#!/usr/bin/env python3
"""Emit chunked readable batches of maths records for LLM re-tagging.

Reads the SNAPSHOT (pipeline/retag/questions_snapshot.jsonl), never the live
data/mapping/maths/questions.jsonl (a concurrent lane may recompute difficulty).

Usage:
  python3 pipeline/retag/batch_stems.py --list
  python3 pipeline/retag/batch_stems.py --batch 1 [--size 60]
  python3 pipeline/retag/batch_stems.py --check          # 10% sample of corrections

Records are sorted by (subject, course, text-hash) so SL/HL text twins
(identical stem+parts) cluster together; every record is still emitted
and must be judged individually (course gating differs SL vs HL).

Decisions are written by the LLM one file per batch:
  pipeline/retag/batches/decisions_NNN.jsonl  (one JSON object per line:
  {"id": ..., "new_codes": ["SL 1.2"] | null, "confidence": "high|med|low",
   "rationale": "<=15 words"})
Use new_codes=null for "undecidable from text" (keep-null / keep-old).
Use new_codes omitted-equivalent ["OLD"] is NOT used; to keep old codes,
copy old_codes explicitly (merge script drops unchanged from output).
"""
import argparse, hashlib, json, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAP = Path(__file__).parent / "questions_snapshot.jsonl"
CORR = ROOT / "data/mapping/maths/topic_corrections.jsonl"
BATCH_DIR = Path(__file__).parent / "batches"

STEM_MAX, PART_MAX, MS_MAX = 1200, 280, 260

def clean(t):
    return " ".join((t or "").split())

def textkey(r):
    txt = clean(r.get("stem_text")) + "|" + "|".join(
        clean(p.get("text")) for p in r.get("parts") or [])
    return hashlib.sha256(txt.encode()).hexdigest()[:12]

def load_sorted():
    rows = [json.loads(l) for l in SNAP.read_text().splitlines() if l.strip()]
    rows.sort(key=lambda r: (r.get("subject", ""), r.get("course", ""), textkey(r), r["id"]))
    return rows

def fmt(r, reveal_new=None):
    subj = "AA" if (r.get("subject") or "").endswith("AA") else "AI"
    lines = []
    lines.append(f"ID {r['id']} | {subj} {r.get('course')} | {r.get('paper')} {r.get('session')} {r.get('tz')} | total={r.get('total_marks')} | OLD={r.get('topic_codes') or []} conf={r.get('topic_confidence')}")
    if reveal_new is not None:
        lines.append(f"  MY-CORRECTION: {reveal_new}")
    lines.append(f"  STEM: {clean(r.get('stem_text'))[:STEM_MAX]}")
    for p in r.get("parts") or []:
        lines.append(f"  ({p.get('label')})[{p.get('marks')}] {clean(p.get('text'))[:PART_MAX]}")
    ms = r.get("markscheme") or {}
    ms_parts = ms.get("parts") or {}
    if ms_parts:
        snip = " | ".join(f"{k}:{clean(v)[:90]}" for k, v in list(ms_parts.items())[:4])
        lines.append(f"  MS: {snip[:MS_MAX]}")
    flags = r.get("review_flags") or []
    if flags:
        lines.append(f"  FLAGS: {','.join(flags)}")
    return "\n".join(lines)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int)
    ap.add_argument("--size", type=int, default=60)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--check", action="store_true", help="emit 10%% deterministic sample of current corrections for second-pass self-check")
    args = ap.parse_args()

    if args.check:
        corr = [json.loads(l) for l in CORR.read_text().splitlines() if l.strip()]
        by_id = {r["id"]: r for r in load_sorted()}
        rng = random.Random(20261209)
        sample = rng.sample(corr, k=max(1, round(len(corr) * 0.10)))
        sample.sort(key=lambda c: c["id"])
        out = Path(__file__).parent / "check" / "check_batch.txt"
        out.parent.mkdir(exist_ok=True)
        txt = [f"SECOND-PASS SELF-CHECK sample: {len(sample)} of {len(corr)} corrections (seed 20261209). "
               f"Re-judge each from stem+parts; compare with MY-CORRECTION line.",
               f"Write verdicts to pipeline/retag/check/check_verdicts.jsonl: "
               f"{{\"id\":..., \"agree\": true|false, \"final_codes\":[...]}} (only disagreements need final_codes).",
               ""]
        for c in sample:
            r = by_id[c["id"]]
            txt.append(fmt(r, reveal_new=f"{c['new_codes']} conf={c['confidence']} why={c.get('rationale','')}"))
            txt.append("")
        out.write_text("\n".join(txt))
        print(f"check sample {len(sample)}/{len(corr)} -> {out}")
        return

    rows = load_sorted()
    n_batches = (len(rows) + args.size - 1) // args.size
    if args.list or args.batch is None:
        print(f"records={len(rows)} size={args.size} batches={n_batches}")
        for i in range(n_batches):
            chunk = rows[i*args.size:(i+1)*args.size]
            print(f"batch {i+1:02d}: {chunk[0]['id']} .. {chunk[-1]['id']}  ({chunk[0].get('subject')}/{chunk[0].get('course')} .. {chunk[-1].get('subject')}/{chunk[-1].get('course')})")
        if args.batch is None:
            return
    if not (1 <= args.batch <= n_batches):
        sys.exit(f"batch out of range 1..{n_batches}")
    chunk = rows[(args.batch-1)*args.size: args.batch*args.size]
    print(f"BATCH {args.batch:02d}/{n_batches}  records {len(chunk)}  ({chunk[0]['id']} .. {chunk[-1]['id']})")
    print("Judge each record against its OWN course tree (AA != AI numbering). "
          "SL papers: SL codes only. Write decisions_NNN.jsonl with one JSON per record.")
    print("")
    for r in chunk:
        print(fmt(r))
        print("")

if __name__ == "__main__":
    main()
