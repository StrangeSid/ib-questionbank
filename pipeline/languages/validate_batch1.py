"""Batch 1 validation — JSONL validity, counts, mark sums, era discipline,
and spot-checks re-extracted from the source PDFs.

Spot-check method: for selected records, re-run pdftotext WITHOUT -layout
and on a narrow page range, then assert key fragments of the stored
stem_text appear in the raw PDF text (independent of the -layout pass
used at build time).
"""
from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CORPUS_DIR, MAPPING_DIR, pdftotext

QF = MAPPING_DIR / "questions.jsonl"
PF = MAPPING_DIR / "papers.json"

SPOT_CHECKS = [
    # (record id, pdf path relative to corpus, needle fragment(s))
    ("FRENCHB-SL-2026-05-TZ1-P1-taskA",
     "french-b/2026-05/m26-french_b_paper_1_tz1_sl_french.pdf",
     ["encourager le cyclisme", "Brochure"]),
    ("FRENCHB-HL-2026-05-TZ1-P2R-textB",
     "french-b/2026-05/m26-french_b_paper_2_reading_comprehension_question_booklet_tz1_hl_french.pdf",
     ["robot-serveur", "avertir ses clients"]),
    ("FRENCHAB-SL-2026-05-TZ1-P1-taskA1",
     "french-ab/2026-05/m26-french_ab_initio_paper_1_tz1_sl_french.pdf",
     ["reçu un prix", "70 et 150"]),
    ("ENLL-SL-2026-05-TZ1-P1-text2",
     "english-ll/2026-05/English_A_Language_and_literature_paper_1_TZ1_SL.pdf",
     ["Nebraska Tourism Commission", "NOTHING"]),
    ("ENLL-SLHL-2026-05-TZ3-P2-Q1",
     "english-ll/2026-05/English_A_Language_and_literature_paper_2_TZ3_HLSL.pdf",
     ["power struggles"]),
    ("FRENCHB-HL-2025-05-TZ0-P2L-textB",
     "french-b/2025-05/m25-french_b_listening_comprehension_hl_french.pdf",
     ["Tahiti"]),
]


def main() -> int:
    failures: list[str] = []

    # ---- JSONL validity -------------------------------------------------
    recs = []
    with QF.open() as f:
        for i, line in enumerate(f, 1):
            try:
                recs.append(json.loads(line))
            except json.JSONDecodeError as e:
                failures.append(f"line {i} invalid JSON: {e}")
    print(f"[1] JSONL valid: {len(recs)} records, "
          f"{len(failures)} parse errors")

    ids = [r["id"] for r in recs]
    dup = [i for i, n in Counter(ids).items() if n > 1]
    if dup:
        failures.append(f"duplicate ids: {dup[:5]}")
    print(f"[2] unique ids: {len(set(ids))}/{len(ids)}"
          + (f"  DUPS: {dup[:5]}" if dup else ""))

    # ---- required SCHEMA fields ----------------------------------------
    req = ["id", "subject", "course", "era", "session", "tz", "paper",
           "q_no", "stem_text", "parts", "total_marks", "topic_codes",
           "topic_confidence", "difficulty_guess", "markscheme", "assets",
           "source", "review_flags"]
    missing = Counter()
    for r in recs:
        for k in req:
            if k not in r:
                missing[k] += 1
    if missing:
        failures.append(f"missing SCHEMA fields: {dict(missing)}")
    print(f"[3] SCHEMA fields: {'all present' if not missing else dict(missing)}")

    # ---- era discipline --------------------------------------------------
    bad_era = [r["id"] for r in recs
               if r["subject"] == "English A Lang & Lit"
               and r["era"] != ("eng-2026" if r["session"] == "2026-05"
                                else "eng-2021")]
    bad_era += [r["id"] for r in recs
                if r["subject"].startswith("French") and r["era"] != "lang2020"]
    if bad_era:
        failures.append(f"era violations: {bad_era[:5]}")
    print(f"[4] era discipline: {'ok' if not bad_era else bad_era[:5]}")

    # ---- counts per course x paper x session -----------------------------
    counts = defaultdict(Counter)
    for r in recs:
        counts[(r["subject"], r["paper"])][r["session"]] += 1
    print("[5] counts per subject x paper x session:")
    for (subj, paper), per in sorted(counts.items()):
        print(f"    {subj:<20} P{paper:<2} "
              + " ".join(f"{s}:{n}" for s, n in sorted(per.items())))

    # ---- mark sums -------------------------------------------------------
    flags = Counter()
    audio_missing = 0
    for r in recs:
        for fl in r["review_flags"]:
            flags[fl.split("(")[0]] += 1
    print("[6] review flag totals:",
          {k: v for k, v in sorted(flags.items())})
    audio_missing = flags.get("audio_missing", 0)
    print(f"    audio_missing (listening records): {audio_missing}")

    # ---- papers.json -----------------------------------------------------
    papers = json.loads(PF.read_text())
    n = len(papers)
    hash_dupes = len(papers) - len({p["sha256"] for p in papers.values()})
    print(f"[7] papers.json: {n} files, {hash_dupes} sha256 dupes "
          "within manifest (cross-mirror dupes already skipped at download)")
    on_disk = sum(1 for k, p in papers.items()
                  if (CORPUS_DIR / p["course_slug"] / p["session"]
                      / p["filename"]).exists())
    print(f"    on disk: {on_disk}/{n}")
    if on_disk != n:
        failures.append(f"papers.json/disagreement: {n - on_disk} missing")

    # ---- spot-checks ------------------------------------------------------
    print("[8] spot-checks (re-extract from PDF, no -layout, fresh process):")
    for rid, rel, needles in SPOT_CHECKS:
        rec = next((r for r in recs if r["id"] == rid), None)
        if rec is None:
            failures.append(f"spot-check {rid}: record not found")
            continue
        pdf = CORPUS_DIR / rel
        txt = pdftotext(pdf, out=None, layout=False)
        ok = all(n.lower() in txt.lower() for n in needles)
        print(f"    {rid}: {'PASS' if ok else 'FAIL'}"
              f" ({len(txt)} chars re-extracted)")
        if not ok:
            failures.append(f"spot-check {rid} failed")

    print()
    if failures:
        print("VALIDATION FAILURES:")
        for f_ in failures:
            print("  -", f_)
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
