#!/usr/bin/env python3
"""Manual-verification spot-checks for the master dedupe (STEP 2 validation).
Prints member texts for five chosen groups/pairs; verdicts recorded in BUILD_LOG.md.
Deterministic: fixed ids below, chosen 2026-12-09 from the built master bank.
"""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MASTER = [json.loads(l) for l in (ROOT / "data/master/questions.jsonl").read_text().splitlines() if l.strip()]
LANE_CACHE = {}


def lane_rec(lane, rid):
    if lane not in LANE_CACHE:
        LANE_CACHE[lane] = {json.loads(l)["id"]: json.loads(l)
                            for l in (ROOT / f"data/mapping/{lane}/questions.jsonl").read_text().splitlines() if l.strip()}
    return LANE_CACHE[lane].get(rid)


def show_master(tag, pred):
    for r in MASTER:
        if pred(r):
            print(f"\n=== {tag} ===")
            print(f"canonical: {r['canonical_lane']}:{r['id']} size={r['dup_group_size']} "
                  f"type={r.get('type')} era={r.get('era')} topics={r.get('topic_codes')}")
            for s in r["sources"]:
                m = lane_rec(s["lane"], s["id"]) or {}
                print(f"- {s['lane']}:{s['id']} sess={s.get('session')} tz={s.get('tz')} "
                      f"paper={s.get('paper')} q={s.get('q_no')} course={s.get('course')}")
                print(f"    stem: {repr((m.get('stem_text') or '')[:170])}")
                print(f"    parts: {[(p.get('label'), (p.get('text') or '')[:80]) for p in (m.get('parts') or [])][:3]}")
            return r
    print(f"\n=== {tag}: NOT FOUND ===")


def norm_tokens(text):
    text = re.sub(r"[\uf000-\uf8ff]", " ", str(text or ""))
    text = re.sub(r"[^\w]+", " ", text.lower(), flags=re.UNICODE)
    return text.split()


def tokset(r):
    t = set(norm_tokens(r.get("stem_text")))
    for p in (r.get("parts") or []):
        if isinstance(p, dict):
            t.update(norm_tokens(p.get("text")))
    return t


def main():
    show_master("1 Eco past-vs-QB6 (economics+qb6+pestle, canonical=past paper)",
                lambda r: r["id"] == "ECON-HL-2022-05-TZ0-P1-Q01")
    show_master("2 RH-vs-past (revisionhub+sciences)",
                lambda r: r["id"] == "BIO-HL-2025-05-TZ3-P1A-Q01")
    show_master("4 Pestle (pestle+qb6+revisionhub)",
                lambda r: r["id"] == "BIO-SL-2019-05-TZ1-P1A-Q1")
    show_master("5 predicted-only (all sources predicted, type=predicted)",
                lambda r: r["id"] == "PRED-RDA-BIO-HL-SET3-1A-Q06")

    print("\n=== 3 predicted-vs-past NEAR pair (not merged) ===")
    a = lane_rec("predicted-stem", "PRED-RDA-MATHSAI-HL-SET1-P2-Q05")
    b = lane_rec("maths", "MATHS-AI-HL-2024-05-TZ1-P2-Q05")
    ta, tb = tokset(a), tokset(b)
    print(f"token Jaccard = {len(ta & tb) / len(ta | tb):.3f}")
    for name, r in [("predicted-stem", a), ("maths past paper", b)]:
        print(f"- {name}:{r['id']} stem={repr((r.get('stem_text') or '')[:160])}")
        print(f"    parts: {[(p.get('label'), (p.get('text') or '')[:90]) for p in (r.get('parts') or [])]}")
    in_same = any(any(s["lane"] == "predicted-stem" and s["id"] == a["id"] for s in r["sources"]) and
                  any(s["lane"] == "maths" and s["id"] == b["id"] for s in r["sources"]) for r in MASTER)
    print(f"grouped together in master: {in_same} (expected False — near-dups counted, not merged)")


if __name__ == "__main__":
    main()
