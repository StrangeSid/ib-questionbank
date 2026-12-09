#!/usr/bin/env python3
"""Physics LLM re-tag lane (sci-2025 tree A.1-E.5).

Scope: Physics records only, German-medium excluded (counted, noted).
Snapshot at start is pipeline/retag-phys/questions_snapshot_at_start.jsonl
(made by caller command before this script; md5 must match source then).

Commands:
  python3 pipeline/retag-phys/batch_stems.py --make-batches [--batch-size 30]
  python3 pipeline/retag-phys/batch_stems.py --status
  python3 pipeline/retag-phys/batch_stems.py --build-corrections
  python3 pipeline/retag-phys/batch_stems.py --self-check-sample

Judging workflow (resumable):
  1. --make-batches writes batches/batch_###.txt (compact stems) + batches/manifest.json
  2. Judge each batch by hand (LLM reading), write one JSON line per record to
     pipeline/retag-phys/judgments.jsonl :
       {"id": ..., "old_codes": [...], "new_codes": [...], "confidence": "high|med|low", "rationale": "<=15 words"}
     Diagram/derived-graph dependent undecidable -> new_codes=[], confidence="low".
     old_codes must copy the record's topic_codes exactly (checked at build).
  3. --status lists judged/missing counts + missing ids (resume point).
  4. --build-corrections validates ALL in-scope records judged exactly once,
     writes data/mapping/sciences/phys_topic_corrections.jsonl (corrections only:
     new != old), plus pipeline/retag-phys/residue.jsonl (low+[] undecidable).
  5. --self-check-sample prints a deterministic ~10% sample (every 10th judged id)
     for a second-pass re-read; fix judgments.jsonl if sample disagrees, rebuild.
Never modifies questions.jsonl.
"""
import argparse, hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data/mapping/sciences/questions.jsonl"
SNAP = ROOT / "pipeline/retag-phys/questions_snapshot_at_start.jsonl"
DIR = ROOT / "pipeline/retag-phys"
BATCHES = DIR / "batches"
MANIFEST = BATCHES / "manifest.json"
JUDG = DIR / "judgments.jsonl"
RESIDUE = DIR / "residue.jsonl"
OUT = ROOT / "data/mapping/sciences/phys_topic_corrections.jsonl"

ALLOWED = ["A.1","A.2","A.3","A.4","A.5","B.1","B.2","B.3","B.4","B.5",
           "C.1","C.2","C.3","C.4","C.5","D.1","D.2","D.3","D.4",
           "E.1","E.2","E.3","E.4","E.5"]
HL_ONLY = {"A.4","A.5","B.4","D.4","E.2"}
GERMAN_STRONG = ["geschwindigkeit","beschleunigung","magnetfeld","stromstärke",
                 "widerstand","teilchen","wärmekapazität","spannung fällt",
                 "elektrische feldstärke","magnetische feldstärke","ruft hervor"]

def load_phys(path):
    rows = [json.loads(l) for l in open(path) if l.strip()]
    return [r for r in rows if r.get("subject") == "Physics"]

def is_german(r):
    url = ((r.get("source") or {}).get("paper_url") or "") + " " + \
          ((r.get("source") or {}).get("paper_file") or "")
    if "German" in url or "_de." in url.lower() or "/de/" in url.lower():
        return True
    txt = full_text(r).lower()
    if re.search(r"[äöüß]", txt) and sum(txt.count(w) for w in GERMAN_STRONG) >= 1:
        return True
    return sum(txt.count(w) for w in GERMAN_STRONG) >= 2

def full_text(r):
    parts = []
    for p in (r.get("parts") or []):
        parts.append(p.get("text","") if isinstance(p, dict) else str(p))
    return (r.get("stem_text") or "") + "\n" + "\n".join(parts)

def collapse(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n].rstrip() + " [...]"

def compact(r):
    diag = [f for f in (r.get("review_flags") or []) if "diagram" in f]
    head = (f"### {r['id']} | {r['course']} {r['paper']} era={r['era']} "
            f"old={r.get('topic_codes') or []} conf={r.get('topic_confidence')} "
            f"marks={r.get('total_marks')}" + (f" | {' '.join(diag)}" if diag else ""))
    lines = [head, "STEM: " + collapse(r.get("stem_text") or "", 650)]
    budget = 950
    for p in (r.get("parts") or []):
        if isinstance(p, dict):
            t = collapse(p.get("text") or "", 240)
            lab = p.get("label") or "?"
        else:
            t, lab = collapse(str(p), 240), "?"
        if budget <= 0:
            lines.append(f"({lab}) [...]")
            continue
        lines.append(f"({lab}) {t}")
        budget -= len(t)
    return "\n".join(lines)

def in_scope():
    phys = load_phys(SNAP if SNAP.exists() else SRC)
    de, en = [], []
    for r in phys:
        (de if is_german(r) else en).append(r)
    return en, de

def make_batches(batch_size):
    en, de = in_scope()
    BATCHES.mkdir(parents=True, exist_ok=True)
    manifest = {"n_phys": len(en) + len(de), "n_german_excluded": len(de),
                "german_ids": [r["id"] for r in de], "n_in_scope": len(en),
                "batch_size": batch_size, "batches": []}
    for i in range(0, len(en), batch_size):
        chunk = en[i:i + batch_size]
        n = i // batch_size + 1
        name = f"batch_{n:03d}.txt"
        body = f"# Physics retag batch {n} records {i+1}-{i+len(chunk)} of {len(en)}\n\n"
        body += "\n\n".join(compact(r) for r in chunk) + "\n"
        (BATCHES / name).write_text(body)
        manifest["batches"].append({"file": name, "start": i, "ids": [r["id"] for r in chunk]})
    MANIFEST.write_text(json.dumps(manifest, indent=1))
    print(f"phys={manifest['n_phys']} german_excluded={len(de)} in_scope={len(en)} batches={len(manifest['batches'])}")

def load_judgments():
    if not JUDG.exists():
        return []
    return [json.loads(l) for l in open(JUDG) if l.strip()]

def status():
    en, de = in_scope()
    judg = load_judgments()
    judged = {j["id"] for j in judg}
    missing = [r["id"] for r in en if r["id"] not in judged]
    extra = sorted(judged - {r["id"] for r in en})
    print(f"in_scope={len(en)} german_excluded={len(de)} judged={len(judged)} missing={len(missing)} extra={len(extra)}")
    if extra:
        print("EXTRA:", extra[:20])
    if missing:
        done_batches = set()
        if MANIFEST.exists():
            m = json.loads(MANIFEST.read_text())
            for b in m["batches"]:
                if any(x in missing for x in b["ids"]) and not all(x in missing for x in b["ids"]):
                    done_batches.add(b["file"])
        print("first_missing:", missing[:5])
        print("partial_batches:", sorted(done_batches)[:10])
    return missing

def build_corrections():
    en, de = in_scope()
    by_id = {r["id"]: r for r in en}
    judg = load_judgments()
    errs = []
    seen = {}
    for j in judg:
        i = j.get("id")
        if i in seen: errs.append(f"dup judgment {i}")
        seen[i] = j
        if i not in by_id:
            errs.append(f"judgment for out-of-scope id {i}")
            continue
        if j.get("old_codes", None) != (by_id[i].get("topic_codes") or []):
            errs.append(f"old_codes mismatch {i}: judgment={j.get('old_codes')} record={by_id[i].get('topic_codes')}")
        for c in (j.get("new_codes") or []):
            if c not in ALLOWED: errs.append(f"bad code {c} in {i}")
        if j.get("confidence") not in ("high", "med", "low"):
            errs.append(f"bad confidence {i}")
        if len((j.get("rationale") or "").split()) > 15:
            errs.append(f"rationale >15w {i}: {j.get('rationale')!r}")
        if by_id[i]["course"] == "SL" and set(j.get("new_codes") or []) & HL_ONLY:
            errs.append(f"HL-only code on SL {i}: {j['new_codes']}")
    missing = [r["id"] for r in en if r["id"] not in seen]
    if missing: errs.append(f"missing {len(missing)} judgments, first: {missing[:5]}")
    if errs:
        print("BUILD FAILED:")
        for e in errs[:40]: print(" -", e)
        return 1
    corrections, residue = [], []
    for r in en:
        j = seen[r["id"]]
        if (j.get("new_codes") or []) == [] and j.get("confidence") == "low":
            residue.append({**j, "course": r["course"], "paper": r["paper"],
                            "review_flags": r.get("review_flags") or []})
        if (j.get("new_codes") or []) != (r.get("topic_codes") or []):
            corrections.append({"id": j["id"], "old_codes": j["old_codes"],
                                "new_codes": j["new_codes"], "confidence": j["confidence"],
                                "rationale": j["rationale"]})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w") as f:
        for c in corrections:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    with open(RESIDUE, "w") as f:
        for c in residue:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    gated_old = [r["id"] for r in en if r["course"] == "SL" and set(r.get("topic_codes") or []) & HL_ONLY]
    print(f"OK judged={len(seen)} corrections={len(corrections)} residue_low_empty={len(residue)}")
    print(f"conf: " + str({k: sum(1 for j in judg if j['confidence']==k) for k in ('high','med','low')}))
    print(f"old SL HL-only-code records changed by retag: {[c['id'] for c in corrections if c['id'] in gated_old]} (old gated total={len(gated_old)})")
    print(f"wrote {OUT} and {RESIDUE}")
    return 0

def make_blind_sample():
    """Write every-10th in-scope record stems WITHOUT old/new codes for blind re-judging."""
    en, _ = in_scope()
    sample = en[::10]
    for part, chunk in enumerate([sample[:35], sample[35:]], 1):
        body = "\n\n".join(
            f"### {r['id']} | {r['course']} {r['paper']}\nSTEM: {collapse(r.get('stem_text') or '', 650)}" +
            "".join(f"\n({p.get('label') if isinstance(p, dict) else '?'}) {collapse(p.get('text') if isinstance(p, dict) else str(p), 240)}"
                    for p in (r.get("parts") or []))
            for r in chunk) + "\n"
        (DIR / f"selfcheck_blind_{part}.txt").write_text(body)
    print(f"blind sample n={len(sample)} of {len(en)} judged ({len(sample)/max(len(en),1):.1%}) -> selfcheck_blind_1.txt, selfcheck_blind_2.txt")

def self_check_sample():
    en, _ = in_scope()
    by_id = {r["id"]: r for r in en}
    judg = {j["id"]: j for j in load_judgments()}
    ids = [r["id"] for r in en if r["id"] in judg]
    sample = ids[::10]
    print(f"self-check sample n={len(sample)} of {len(ids)} judged ({len(sample)/max(len(ids),1):.0%})")
    for i in sample:
        print("\n=====", i, "NEW:", judg[i]["new_codes"], judg[i]["confidence"], "|", judg[i]["rationale"])
        print(compact(by_id[i]))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--make-batches", action="store_true")
    ap.add_argument("--batch-size", type=int, default=30)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--build-corrections", action="store_true")
    ap.add_argument("--self-check-sample", action="store_true")
    ap.add_argument("--blind-sample", action="store_true", help="write blind every-10th sample files")
    a = ap.parse_args()
    if a.make_batches: make_batches(a.batch_size)
    elif a.status: status()
    elif a.build_corrections: sys.exit(build_corrections())
    elif a.blind_sample: make_blind_sample()
    elif a.self_check_sample: self_check_sample()
    else: ap.print_help()
