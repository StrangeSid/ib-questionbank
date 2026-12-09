#!/usr/bin/env python3
"""Self-check: deterministic 10% sample of corrections, fresh re-judgement packet.

  python3 pipeline/retag-bio/selfcheck.py packet   # writes selfcheck_sample.txt (stem/parts/OLD code only)
  # judge packet items afresh -> selfcheck_verdicts.jsonl {id, new_codes, confidence, rationale}
  python3 pipeline/retag-bio/selfcheck.py compare  # compares verdicts vs decisions/, prints disagreements
Sample: random.Random(20261209).sample(corrections, round(10%)) sorted by corrections-file order.
"""
import json, pathlib, random, sys
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CORR = ROOT / "data/mapping/sciences/bio_topic_corrections.jsonl"
SNAP = HERE / "snapshot_questions.jsonl"
PACKET = HERE / "selfcheck_sample.txt"
VERDICTS = HERE / "selfcheck_verdicts.jsonl"

def load_corr():
    return [json.loads(l) for l in CORR.open() if l.strip()]

def sample_corr(corr):
    k = round(len(corr) * 0.10)
    idx = sorted(random.Random(20261209).sample(range(len(corr)), k))
    return [corr[i] for i in idx]

def cmd_packet():
    corr = load_corr(); samp = sample_corr(corr)
    by_id = {r["id"]: r for r in (json.loads(l) for l in SNAP.open() if l.strip())}
    out = [f"SELF-CHECK SAMPLE n={len(samp)} of {len(corr)} corrections (seed 20261209). Judge each from stem/parts/options BEFORE comparing to decisions.\n"]
    for c in samp:
        r = by_id[c["id"]]
        out.append(f"### {c['id']} course={r.get('course')} paper={r.get('paper')} OLD={c['old_codes']}")
        out.append("STEM: " + (r.get("stem_text") or "(empty)").strip()[:2500])
        for p in (r.get("parts") or []):
            out.append(f"  ({p.get('label')}) [{p.get('marks')} mk] {(p.get('text') or '').strip()[:1200]}")
        ms = (r.get("markscheme") or {}).get("parts") or {}
        if ms.get("answer"): out.append(f"CORRECT_OPTION: {ms.get('answer')}")
        out.append("")
    PACKET.write_text("\n".join(out))
    (HERE / "selfcheck_sample_ids.json").write_text(json.dumps([c["id"] for c in samp], indent=1))
    print(f"packet {PACKET} n={len(samp)}")

def cmd_compare():
    corr = {c["id"]: c for c in load_corr()}
    ids_file = HERE / "selfcheck_sample_ids.json"
    samp_ids = json.loads(ids_file.read_text()) if ids_file.exists() else [c["id"] for c in sample_corr(load_corr())]
    dec = {}
    for f in sorted((HERE / "decisions").glob("batch-*.jsonl")):
        for l in f.open():
            if l.strip(): d = json.loads(l); dec[d["id"]] = d
    verd = {}
    if VERDICTS.exists():
        for l in VERDICTS.open():
            if l.strip(): d = json.loads(l); verd[d["id"]] = d
    agree = disagree = missing = 0
    for rid in samp_ids:
        if rid not in verd: missing += 1; print(f"MISSING verdict {rid}"); continue
        v, d = verd[rid], dec[rid]
        if (v.get("new_codes") or []) == (d.get("new_codes") or []):
            agree += 1
        else:
            disagree += 1
            print(f"DISAGREE {rid}: selfcheck={v.get('new_codes')} conf={v.get('confidence')} | decision={d.get('new_codes')} conf={d.get('confidence')} | old={corr[rid]['old_codes']} | verdict-rationale={v.get('rationale')}")
    print(f"agree={agree} disagree={disagree} missing={missing} sampled={len(samp_ids)}")

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "packet"
    {"packet": cmd_packet, "compare": cmd_compare}[cmd]()
