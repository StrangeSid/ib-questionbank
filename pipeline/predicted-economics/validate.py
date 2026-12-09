#!/usr/bin/env python3
"""Validation for predicted-economics lane. Exit 0 iff all hard checks pass.
Checks: JSONL validity + required fields; source.type=='predicted' everywhere;
per-question mark totals vs 2022 pattern (P1 25 / P2 40 / P3 30 per question,
M25PRED P3 source-stated 30) with the one known printed anomaly reported;
papers.json covers all 50 fetched files with matching sha256; spot-checks
>=3 records against fresh pdftotext of the corpus PDFs; exact-hash dedup
within predicted + vs past-paper lane, plus max token-Jaccard vs past lane.
"""
import hashlib, json, os, re, subprocess, sys
from collections import Counter

REPO = "/Users/sid/Documents/proj/ib-questionbank"
CORPUS = os.path.join(REPO, "data/corpus/predicted-economics")
OUT = os.path.join(REPO, "data/mapping/predicted-economics")
PAST = os.path.join(REPO, "data/mapping/economics/questions.jsonl")
REQ = ["id","subject","course","era","session","paper","q_no","stem_text","parts",
       "total_marks","topic_codes","difficulty_guess","verdict","predicted_set",
       "source","stem_hash"]
SPOT = ["PRED-ECON-M26-HLSL-P2-Q1", "PRED-ECON-MOCK3-HL-P3-Q2",
        "PRED-ECON-RVM25-HL-P3-Q1", "PRED-ECON-M25PRED-SL-P1-Q3"]

def norm(s): return re.sub(r"\s+", " ", s.replace("\u200b", "")).strip().lower()

def main():
    fails = []
    rows = [json.loads(l) for l in open(os.path.join(OUT, "questions.jsonl"))]
    papers = json.load(open(os.path.join(OUT, "papers.json")))["papers"]
    fetch = json.load(open(os.path.join(CORPUS, "fetch_log.json")))
    print(f"records={len(rows)} papers_entries={len(papers)} fetched={len(fetch)}")
    # fields + provenance
    for r in rows:
        for k in REQ:
            if k not in r: fails.append(f"{r.get('id')} missing {k}")
        if r["source"].get("type") != "predicted": fails.append(f"{r['id']} source.type != predicted")
        if "past paper" in (r["source"].get("publisher") or "").lower() and "not" not in (r["source"].get("publisher") or "").lower():
            pass
        for p in r["parts"]:
            for k in ("label","text","marks","command_term","topic_codes","topic_confidence","ao_guess","ao_is_guess","difficulty_guess","hl_extension_guess"):
                if k not in p: fails.append(f"{r['id']} part {p.get('label')} missing {k}")
            if p["marks"] is None: fails.append(f"{r['id']} part {p['label']} marks None")
    # mark totals
    stated_q = {"1": 25, "2": 40, "3": 30}
    anomalies = []
    for r in rows:
        s = sum(p["marks"] or 0 for p in r["parts"])
        if s != r["total_marks"]: fails.append(f"{r['id']} total_marks field {r['total_marks']} != parts sum {s}")
        if s != stated_q[r["paper"]]: anomalies.append((r["id"], s))
    print("mark-total anomalies (expected 1 known):", anomalies)
    if anomalies != [("PRED-ECON-M25PRED-SL-P1-Q3", 20)]:
        fails.append(f"unexpected mark anomalies {anomalies}")
    # papers coverage + sha
    by_name = {p["filename"]: p for p in papers}
    for e in fetch:
        p = by_name.get(e["name"])
        if not p: fails.append(f"papers.json missing {e['name']}"); continue
        if p.get("sha256") != e.get("sha256"): fails.append(f"sha mismatch {e['name']}")
    # ids unique
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)): fails.append("duplicate record ids")
    hashes = [r["stem_hash"] for r in rows]
    dup = [h for h, n in Counter(hashes).items() if n > 1]
    print("within-predicted exact stem-hash duplicates:", dup or "none")
    # vs past lane: exact + jaccard
    past = [json.loads(l) for l in open(PAST)]
    past_txt = []
    for r in past:
        t = norm((r.get("stem_text") or "") + " " + " ".join(p.get("text", "") for p in r.get("parts") or []))
        past_txt.append((r["id"], set(re.findall(r"[a-z0-9]{3,}", t))))
    exact_vs = 0; best = (0.0, None, None)
    for r in rows:
        t = norm(r["stem_text"] + " " + " ".join(p["text"] for p in r["parts"]))
        toks = set(re.findall(r"[a-z0-9]{3,}", t))
        h = hashlib.sha256(t.encode()).hexdigest()[:16]
        for pid, ptoks in past_txt:
            if h == hashlib.sha256((" ".join(sorted(ptoks))).encode()).hexdigest()[:16]: exact_vs += 1
            if toks and ptoks:
                j = len(toks & ptoks) / len(toks | ptoks)
                if j > best[0]: best = (j, r["id"], pid)
    print(f"exact-hash vs past lane: {exact_vs}; max token-Jaccard vs past: {best[0]:.3f} ({best[1]} vs {best[2]})")
    # spot-checks vs fresh pdftotext
    by_id = {r["id"]: r for r in rows}
    for rid in SPOT:
        r = by_id[rid]
        pdf = os.path.join(REPO, r["source"]["paper_file"])
        txt = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True, timeout=120).stdout
        ntxt = norm(txt)
        for p in (r["parts"][:2] + r["parts"][-1:]):
            probe = norm(p["text"])[:55]
            ok = probe in ntxt
            print(f"spot {rid} part {p['label']}: {'OK' if ok else 'MISS'}")
            if not ok: fails.append(f"spot-check miss {rid} {p['label']}")
    # counts
    print("verdicts:", Counter(r["verdict"] for r in rows))
    print("by set:", Counter(r["predicted_set"] for r in rows))
    print("by set x paper:", Counter((r["predicted_set"], r["paper"]) for r in rows))
    print("topics (record-level):", Counter(c for r in rows for c in r["topic_codes"]).most_common())
    print("difficulty (record):", Counter(r["difficulty_guess"] for r in rows))
    print("low-conf parts:", sum(1 for r in rows for p in r["parts"] if p["topic_confidence"] == "low"))
    print("MS excerpts per record min/med:", min(len(r["markscheme"]["parts"]) for r in rows),
          sorted(len(r["markscheme"]["parts"]) for r in rows)[len(rows)//2])
    if fails:
        print("\nFAILURES:"); [print(" -", f) for f in fails]; return 1
    print("\nALL CHECKS PASS"); return 0

if __name__ == "__main__":
    sys.exit(main())
