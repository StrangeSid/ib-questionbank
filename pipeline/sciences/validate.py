#!/usr/bin/env python3
"""Validate sciences outputs: JSONL validity, schema keys, topic codes in trees, ids unique,
papers exist+sha match, counts. Exit 1 on hard failures."""
import collections, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from topics import MAPS, HL_ONLY

ROOT = Path(__file__).resolve().parents[2]
MAPDIR = ROOT / "data/mapping/sciences"
REQUIRED = ["id","subject","course","era","session","tz","paper","q_no","stem_text","parts","total_marks",
            "topic_codes","topic_confidence","difficulty_guess","markscheme","assets","source","review_flags"]

def main():
    hard = []
    qpath = MAPDIR / "questions.jsonl"; ppath = MAPDIR / "papers.json"
    recs = []
    for i, line in enumerate(qpath.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip(): continue
        try: recs.append(json.loads(line))
        except Exception as e: hard.append(f"questions.jsonl:{i} invalid JSON: {e}")
    ids = [r.get("id") for r in recs]
    dups = [k for k, v in collections.Counter(ids).items() if v > 1]
    if dups: hard.append(f"duplicate ids: {dups[:10]}")
    allowed = {s: set(m) for s, m in MAPS.items()}
    bad_topic = []; missing_key = []; hl_on_sl = 0; mcq_noans = 0; mcq_total = 0
    conf = collections.Counter(); flags_c = collections.Counter()
    for r in recs:
        for k in REQUIRED:
            if k not in r: missing_key.append((r.get("id"), k))
        for c in r.get("topic_codes") or []:
            if c not in allowed.get(r["subject"], set()): bad_topic.append((r["id"], c))
        if r["course"] == "SL" and r["topic_codes"] and r["topic_codes"][0] in HL_ONLY.get(r["subject"], set()):
            hl_on_sl += 1
        if r["paper"] in ("1A","1"):
            mcq_total += 1
            if not (r.get("markscheme") or {}).get("parts", {}).get("answer"): mcq_noans += 1
        conf[r["topic_confidence"]] += 1
        for f in r["review_flags"]: flags_c[f.split(":")[0]] += 1
    if missing_key: hard.append(f"missing keys e.g. {missing_key[:10]}")
    if bad_topic: hard.append(f"topic codes not in syllabus trees: {bad_topic[:10]}")
    papers = json.loads(ppath.read_text(encoding="utf-8"))
    paper_bad = []
    for p in papers:
        f = ROOT / p["filename"]
        if not f.exists(): paper_bad.append((p["filename"], "missing")); continue
        h = hashlib.sha256(f.read_bytes()).hexdigest()
        if h != p["sha256"]: paper_bad.append((p["filename"], "sha mismatch"))
        if f.stat().st_size != p["bytes"]: paper_bad.append((p["filename"], "bytes mismatch"))
    if paper_bad: hard.append(f"papers.json problems: {paper_bad[:10]}")
    cnt = collections.Counter((r["subject"], r["course"], r["paper"], r["session"]) for r in recs)
    print(f"questions={len(recs)} papers={len(papers)}")
    print("counts subject/level/paper/session:")
    for k in sorted(cnt): print(" ", k, cnt[k])
    print("topic_confidence:", dict(conf))
    print("review_flags:", dict(flags_c))
    print(f"HL-only code on SL: {hl_on_sl}; MCQ total={mcq_total} MCQ missing answer={mcq_noans}")
    if hard:
        print("VALIDATION FAILURES:"); [print(" -", h) for h in hard]; return 1
    print("VALIDATION OK (JSONL valid, keys present, topic codes in trees, ids unique, papers sha/bytes match)")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
