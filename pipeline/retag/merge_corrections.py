#!/usr/bin/env python3
"""Merge per-batch LLM decisions into data/mapping/maths/topic_corrections.jsonl.

Inputs:  pipeline/retag/questions_snapshot.jsonl (old codes, keyed by id)
         pipeline/retag/batches/decisions_*.jsonl (LLM decisions, ALL records)
Output:  data/mapping/maths/topic_corrections.jsonl
         ONLY records where new != old OR old empty (changes + fills).
         Undecidable (new_codes=null): emitted only if old empty
         (new_codes=null, confidence=low residue); if old non-empty,
         kept unchanged (old codes retained) and listed in stats.
Validates every code against the AA / AI 2021 tree below and SL gating
(SL paper -> SL codes only). Fails loudly on invalid codes / duplicates /
missing decisions. Does NOT touch questions.jsonl.

Usage: python3 pipeline/retag/merge_corrections.py [--stats]
"""
import collections, json, sys
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
SNAP = HERE / "questions_snapshot.jsonl"
OUT = ROOT / "data/mapping/maths/topic_corrections.jsonl"

def rng(topic, a, b):
    return [f"{topic}.{i}" for i in range(a, b + 1)]

# Valid subtopic codes per course tree (IB AA/AI 2021 guides; syllabus-map S3).
# Topic-level codes ("SL 4", "AHL 3") are also valid for every topic 1-5.
AA_SL = {"1": rng(1,1,9), "2": rng(2,1,11), "3": rng(3,1,8), "4": rng(4,1,12), "5": rng(5,1,11)}
AA_AHL = {"1": rng(1,10,16), "2": rng(2,12,16), "3": rng(3,9,18), "4": rng(4,13,14), "5": rng(5,12,19)}
AI_SL = {"1": rng(1,1,8), "2": rng(2,1,6), "3": rng(3,1,6), "4": rng(4,1,11), "5": rng(5,1,8)}
AI_AHL = {"1": rng(1,9,15), "2": rng(2,7,10), "3": rng(3,7,16), "4": rng(4,12,19), "5": rng(5,9,18)}
TREES = {"AA": (AA_SL, AA_AHL), "AI": (AI_SL, AI_AHL)}
# AA SL 2.5 / 2.8 exist in official numbering but were not confirmed in the
# fetched breakdown; treat as invalid here so the LLM uses SL 2 instead.
TREES["AA"][0]["2"].remove("2.5"); TREES["AA"][0]["2"].remove("2.8")

def valid_codes(subj, course):
    sl, ahl = TREES[subj]
    ok = set()
    for t in "12345":
        ok.add(f"SL {t}"); ok.add(f"AHL {t}")
        ok |= {f"SL {s}" for s in sl[t]}
        ok |= {f"AHL {s}" for s in ahl[t]}
    return ok

def main():
    args = sys.argv[1:]
    snap = {}
    for l in SNAP.read_text().splitlines():
        if l.strip():
            r = json.loads(l); snap[r["id"]] = r
    dec = {}
    files = sorted((HERE / "batches").glob("decisions_*.jsonl"))
    errs = []
    for f in files:
        for ln, l in enumerate(f.read_text().splitlines(), 1):
            if not l.strip():
                continue
            d = json.loads(l)
            if d["id"] in dec:
                errs.append(f"dup decision {d['id']} in {f.name}:{ln}")
            dec[d["id"]] = d
    missing = sorted(set(snap) - set(dec))
    extra = sorted(set(dec) - set(snap))
    if missing:
        errs.append(f"missing decisions for {len(missing)} records: {missing[:10]}")
    if extra:
        errs.append(f"decisions for unknown ids: {extra[:10]}")
    out_rows, stats = [], collections.Counter()
    low_residue = []
    for rid, r in sorted(snap.items()):
        d = dec.get(rid)
        if d is None:
            continue
        subj = "AA" if r["subject"].endswith("AA") else "AI"
        course_field = f"{subj} {r['course']}"
        old = list(r.get("topic_codes") or [])
        new = d.get("new_codes")  # None = undecidable
        conf = d.get("confidence", "low")
        rat = (d.get("rationale") or "")[:200]
        if conf not in ("high", "med", "low"):
            errs.append(f"{rid}: bad confidence {conf!r}")
        if new is None:
            stats["undecidable"] += 1
            low_residue.append({"id": rid, "course": course_field, "old_codes": old,
                                "rationale": rat})
            if not old:
                out_rows.append({"id": rid, "course": course_field, "old_codes": old,
                                 "new_codes": None, "confidence": "low", "rationale": rat})
            continue
        ok = valid_codes(subj, r["course"])
        for c in new:
            if c not in ok:
                errs.append(f"{rid}: code {c!r} not in {subj} tree")
            if r["course"] == "SL" and str(c).startswith("AHL"):
                errs.append(f"{rid}: AHL code {c!r} on SL paper")
        if new != old or not old:
            stats["changed_or_filled"] += 1
            if not old:
                stats["filled_empty"] += 1
            out_rows.append({"id": rid, "course": course_field, "old_codes": old,
                             "new_codes": new, "confidence": conf, "rationale": rat})
        else:
            stats["unchanged"] += 1
    if errs:
        print("\n".join(errs[:50]))
        sys.exit(f"{len(errs)} errors (showing first 50)")
    OUT.write_text("".join(json.dumps(x) + "\n" for x in out_rows))
    print(f"examined={len(snap)} decisions={len(dec)} emitted={len(out_rows)} "
          f"unchanged={stats['unchanged']} filled_empty={stats['filled_empty']} "
          f"undecidable={stats['undecidable']} (of which old-empty emitted={sum(1 for x in out_rows if x['new_codes'] is None)})")
    if "--stats" in args:
        by = collections.Counter()
        for rid, r in snap.items():
            subj = "AA" if r["subject"].endswith("AA") else "AI"
            for c in (r.get("topic_codes") or []):
                by[(f"{subj} {r['course']}", "old", c)] += 1
        for x in out_rows:
            for c in (x["new_codes"] or []):
                by[(x["course"], "new", c)] += 1
        for k in sorted(by):
            print(k, by[k])
        print("low_residue_count", len(low_residue))
        for x in low_residue:
            print("LOW", x)
    return 0

if __name__ == "__main__":
    sys.exit(main())
