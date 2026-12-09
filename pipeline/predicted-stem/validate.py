#!/usr/bin/env python3
"""Validate data/mapping/predicted-stem outputs.
Checks: JSONL parses; SCHEMA keys + verdict + provenance present;
ids unique; verdict in {aligned,partial}; provenance.type == predicted;
topic codes are real syllabus codes (sci-2025 maps / maths SL|AHL pattern);
papers.json sha256+bytes match corpus files for downloaded entries.
Exit 0 = pass (warnings allowed, printed)."""
import hashlib, json, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAP = ROOT / "data/mapping/predicted-stem"
sys.path.insert(0, str(ROOT / "pipeline/sciences"))
from topics import MAPS  # noqa: E402

REQ = ["id", "subject", "course", "era", "session", "tz", "paper", "q_no",
       "stem_text", "parts", "total_marks", "topic_codes", "topic_confidence",
       "difficulty_guess", "markscheme", "assets", "source", "review_flags",
       "provenance", "verdict"]


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def main():
    errs, warns = [], []
    qpath = MAP / "questions.jsonl"
    recs = []
    for i, line in enumerate(open(qpath, encoding="utf-8"), 1):
        try:
            recs.append(json.loads(line))
        except Exception as e:
            errs.append(f"L{i}: JSON parse {e}")
    ids = [r.get("id") for r in recs]
    if len(ids) != len(set(ids)):
        dups = [k for k, v in Counter(ids).items() if v > 1]
        errs.append(f"duplicate ids: {dups[:5]}")
    sci_codes = {s: set(m) for s, m in MAPS.items()}
    for r in recs:
        for k in REQ:
            if k not in r:
                errs.append(f"{r.get('id')}: missing key {k}")
        if r.get("verdict") not in ("aligned", "partial"):
            errs.append(f"{r['id']}: bad verdict {r.get('verdict')}")
        if r.get("provenance", {}).get("type") != "predicted":
            errs.append(f"{r['id']}: provenance.type != predicted")
        if r.get("difficulty_guess") not in ("core", "hard", "enrichment"):
            errs.append(f"{r['id']}: bad difficulty {r.get('difficulty_guess')}")
        for c in r.get("topic_codes", []):
            if r["subject"] in sci_codes:
                if c not in sci_codes[r["subject"]]:
                    errs.append(f"{r['id']}: unknown sci topic code {c}")
            elif r["subject"] in ("Mathematics AA", "Mathematics AI"):
                if not re.fullmatch(r"(SL|AHL) \d(\.\d+)?", c):
                    errs.append(f"{r['id']}: bad maths topic code {c}")
            else:
                errs.append(f"{r['id']}: unknown subject {r['subject']}")
    n_papers_ok = n_papers_bad = 0
    for e in json.load(open(MAP / "papers.json", encoding="utf-8")):
        if not e.get("downloaded"):
            warns.append(f"manifest not-downloaded: {e['filename']}")
            continue
        p = ROOT / e["filename"]
        if not p.exists():
            errs.append(f"manifest file missing: {e['filename']}"); n_papers_bad += 1; continue
        if e.get("bytes") != p.stat().st_size or e.get("sha256") != sha(p):
            errs.append(f"manifest hash/size mismatch: {e['filename']}"); n_papers_bad += 1
        else:
            n_papers_ok += 1
    dup_past = [r["id"] for r in recs if any(f.startswith("dup_stem_pastpaper") for f in r["review_flags"])]
    dup_lane = [r["id"] for r in recs if any(f.startswith("dup_stem_predicted_lane") for f in r["review_flags"])]
    no_ms = sum(1 for r in recs if "missing_markscheme" in r["review_flags"])
    low_conf = sum(1 for r in recs if r["topic_confidence"] == "low")
    print(f"records={len(recs)} verdicts={Counter(r['verdict'] for r in recs)}")
    print(f"subjects={Counter(r['subject'] for r in recs)}")
    print(f"papers manifest ok={n_papers_ok} bad={n_papers_bad} warn={len(warns)}")
    print(f"missing_markscheme={no_ms} low_conf_topic={low_conf} dup_pastpaper={len(dup_past)} dup_lane={len(dup_lane)}")
    for w in warns[:10]:
        print(" WARN", w)
    for e in errs[:40]:
        print(" ERR", e)
    print(f"validate: {len(errs)} errors, {len(warns)} warnings -> {'FAIL' if errs else 'PASS'}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
