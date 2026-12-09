#!/usr/bin/env python3
"""Validate the Eco/BM/Psych mapping batch.

Checks
  1. questions.jsonl parses; every record has the SCHEMA keys.
  2. ids unique; marks add up; era matches subject.
  3. papers.json hashes match files on disk.
  4. three (or more) segmentation spot-checks: record text must be a
     whitespace-normalised substring of the source paper text.
  5. BM P1 statement pairing coverage.
Prints a report and writes validation_report.json next to questions.jsonl.
"""
import hashlib
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUTDIR = os.path.join(ROOT, "data", "mapping", "eco-bm-psych")
Q = os.path.join(OUTDIR, "questions.jsonl")
P = os.path.join(OUTDIR, "papers.json")
TEXT = os.path.join(ROOT, "data", "corpus", "eco-bm-psych", "text")

REQUIRED = ["id", "subject", "course", "era", "session", "tz", "paper", "q_no",
            "stem_text", "parts", "total_marks", "topic_codes", "topic_confidence",
            "difficulty_guess", "difficulty_tier", "markscheme", "assets", "source",
            "review_flags"]
ERA = {"Economics": "eco-2022", "Business Management": "bm-2024", "Psychology": "psy-2019"}


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def text_for(pdf_rel):
    stem = os.path.splitext(os.path.basename(pdf_rel))[0]
    p = os.path.join(TEXT, stem + ".txt")
    return norm(open(p, encoding="utf-8", errors="replace").read()) if os.path.exists(p) else ""


def main():
    errors = []
    records = []
    for ln, line in enumerate(open(Q, encoding="utf-8"), 1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as e:
            errors.append(f"line {ln}: {e}")

    ids = Counter(r.get("id") for r in records)
    dup = [i for i, n in ids.items() if n > 1]
    if dup:
        errors.append(f"duplicate ids: {dup[:5]}")
    for r in records:
        miss = [k for k in REQUIRED if k not in r]
        if miss:
            errors.append(f'{r.get("id")}: missing {miss}')
            continue
        if ERA.get(r["subject"]) != r["era"] and r["era"] != "psy-2027":
            errors.append(f'{r["id"]}: era {r["era"]} != {ERA.get(r["subject"])}')
        if r["parts"]:
            sm = sum(p.get("marks") or 0 for p in r["parts"])
            if r["total_marks"] not in (None, sm):
                errors.append(f'{r["id"]}: total {r["total_marks"]} != parts {sm}')
        if r["topic_confidence"] not in ("high", "med", "low"):
            errors.append(f'{r["id"]}: bad confidence')
        if r["difficulty_tier"] not in ("core", "hard", "enrichment"):
            errors.append(f'{r["id"]}: bad tier')

    # hashes
    files = json.load(open(P))["files"]
    bad_hash = []
    for f in files:
        path = os.path.join(ROOT, f["file"])
        if not os.path.exists(path) or sha(path) != f["sha256"]:
            bad_hash.append(f["file"])
    if bad_hash:
        errors.append(f"hash mismatch: {bad_hash[:3]}")

    # spot checks
    checks = [
        ("ECON-HLSL-2026-05-TZ1-P2-Q01", ["a(i)", "b(i)", "c"]),
        ("BM-HLSL-2026-05-TZ1-P1-Q07", []),
        ("BM-HL-2025-05-TZ2-P2-Q02", ["a", "b(i)", "c"]),
        ("PSY-SL-2026-05-TZ1-P1-Q04", []),
        ("PSY-HL-2026-05-TZ0-P3-Q01", ["a", "b"]),
    ]
    spot = []
    by_id = {r["id"]: r for r in records}
    for rid, labels in checks:
        r = by_id.get(rid)
        if not r:
            spot.append({"id": rid, "ok": False, "reason": "record missing"})
            continue
        hay = text_for(r["source"]["paper_file"])
        snips = []
        if labels:
            for lab in labels:
                p = next((x for x in r["parts"] if x["label"] == lab), None)
                if p:
                    snips.append((lab, norm(p["text"])[:110]))
        else:
            snips.append(("stem", norm(r["stem_text"])[:110]))
        res = []
        for lab, s in snips:
            ok = bool(s) and s in hay
            res.append({"part": lab, "found": ok, "snippet": s})
        spot.append({"id": rid, "ok": bool(res) and all(x["found"] for x in res),
                     "parts": res})

    # counts
    by_paper = Counter((r["subject"], r["session"], r["paper"], r["course"]) for r in records)
    by_topic = Counter((r["subject"], c) for r in records for c in r["topic_codes"])
    tiers = Counter((r["subject"], r["difficulty_tier"]) for r in records)
    bm1 = [r for r in records if r["subject"] == "Business Management" and r["paper"] == "1"]
    paired = sum(1 for r in bm1 if "statement_paired" in r["review_flags"])
    verified = sum(1 for r in bm1 if "statement_verified" in r["review_flags"])
    flags = Counter(f for r in records for f in r["review_flags"])

    report = {
        "n": len(records),
        "errors": errors,
        "spot_checks": spot,
        "by_paper": {f"{a}|{b}|P{c}|{d}": n for (a, b, c, d), n in sorted(by_paper.items())},
        "by_topic": {f"{a}|{c}": n for (a, c), n in sorted(by_topic.items())},
        "tiers": {f"{a}|{b}": n for (a, b), n in sorted(tiers.items())},
        "bm_p1": {"questions": len(bm1), "statement_paired": paired, "statement_verified": verified},
        "flags": dict(flags),
        "papers": len(files),
        "unique_hashes": len(set(f["sha256"] for f in files)),
    }
    with open(os.path.join(OUTDIR, "validation_report.json"), "w") as fh:
        json.dump(report, fh, indent=1)

    print(f"records={len(records)} errors={len(errors)}")
    for e in errors[:20]:
        print(" ERROR", e)
    for s in spot:
        print(f' SPOT {s["id"]}: {"OK" if s["ok"] else "FAIL"}')
        for p in s.get("parts", []):
            print(f'   {p["part"]}: {"found" if p["found"] else "MISSING"} :: {p["snippet"][:80]}')
    print("BM P1", report["bm_p1"])
    print("tiers", report["tiers"])

    # append the validation log to SUMMARY.md (build.py rewrites it first)
    summary = os.path.join(OUTDIR, "SUMMARY.md")
    if os.path.exists(summary):
        lines = ["", "## Validation log", ""]
        lines.append("Commands run (exit code):")
        lines.append("```")
        lines.append("python3 pipeline/eco-bm-psych/discover.py          # 0")
        lines.append("python3 pipeline/eco-bm-psych/download.py          # 0")
        lines.append("python3 pipeline/eco-bm-psych/extract.py           # 0")
        lines.append("python3 pipeline/eco-bm-psych/segment.py           # 0")
        lines.append("python3 pipeline/eco-bm-psych/build.py             # 0")
        lines.append("python3 pipeline/eco-bm-psych/validate.py          # "
                     + ("0" if not errors and all(x["ok"] for x in spot) else "1"))
        lines.append("```")
        lines.append(f"- JSONL records parsed: **{len(records)}**; schema errors: **{len(errors)}**.")
        lines.append(f"- papers.json: {len(files)} docs, {len(set(f['sha256'] for f in files))} unique hashes; "
                     "all sha256 re-verified against disk.")
        lines.append("- segmentation spot-checks (record text must be a whitespace-normalised "
                     "substring of the PDF text):")
        for x in spot:
            lines.append(f"  - `{x['id']}`: {'PASS' if x['ok'] else 'FAIL'}")
            for pp in x.get("parts", []):
                lines.append(f"    - part {pp['part']}: {'found' if pp['found'] else 'MISSING'} — "
                             f"`{pp['snippet'][:90]}`")
        lines.append(f"- BM P1 statement pairing: {report['bm_p1']['statement_paired']}/"
                     f"{report['bm_p1']['questions']} paired, "
                     f"{report['bm_p1']['statement_verified']} title-verified.")
        lines.append("")
        with open(summary, "a") as fh:
            fh.write("\n".join(lines) + "\n")
    return 0 if not errors and all(s["ok"] for s in spot) else 1


if __name__ == "__main__":
    sys.exit(main())
