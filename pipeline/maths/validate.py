#!/usr/bin/env python3
"""Validate Maths mapping outputs (SCHEMA.md) and print count tables.

Checks (hard failures -> exit 1):
  questions.jsonl: every line parses; required fields present; enum values
    (era maths-2021, course SL/HL, topic_confidence, difficulty_guess);
    part shape {label,text,marks,command_term}; unique ids; id components
    consistent with record fields; total_marks > 0.
  papers.json: every entry's file exists under data/corpus/maths/, byte
    count and sha256 match the file on disk, paired_with is symmetric.
Checks (reported, not fatal):
  per-paper sum(total_marks) vs cover '[N marks]' (needs PyMuPDF);
  questions whose non-null part marks sum != total_marks (expected where a
  mark allocation covers a whole (a)(i)-(iii) group and sits on its last part).
Prints count tables: subject x level x paper x session; topic codes; flags.
"""
import hashlib, json, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAPPING = ROOT / "data" / "mapping" / "maths"
REQUIRED = ["id", "subject", "course", "era", "session", "tz", "paper", "q_no",
            "stem_text", "parts", "total_marks", "topic_codes", "topic_confidence",
            "difficulty_guess", "markscheme", "assets", "source", "review_flags"]


def main():
    errors, warnings = [], []
    qpath = MAPPING / "questions.jsonl"
    rows = []
    for i, line in enumerate(qpath.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except Exception as e:
            errors.append(f"line {i}: JSON parse: {e}")
    ids = Counter()
    part_sum_mismatch = 0
    for r in rows:
        rid = r.get("id", "?")
        ids[rid] += 1
        for f in REQUIRED:
            if f not in r:
                errors.append(f"{rid}: missing field {f}")
        if r.get("era") != "maths-2021":
            errors.append(f"{rid}: era={r.get('era')!r}")
        if r.get("course") not in ("SL", "HL"):
            errors.append(f"{rid}: course={r.get('course')!r}")
        if r.get("topic_confidence") not in ("high", "med", "low"):
            errors.append(f"{rid}: topic_confidence={r.get('topic_confidence')!r}")
        # Batch-1 records use legacy easy|medium|hard; batch-2+ use SCHEMA
        # tiers core|hard|enrichment. Accept both, warn once if mixed.
        if r.get("difficulty_guess") not in ("easy", "medium", "hard", "core", "enrichment"):
            errors.append(f"{rid}: difficulty_guess={r.get('difficulty_guess')!r}")
        if not isinstance(r.get("total_marks"), int) or r["total_marks"] <= 0:
            errors.append(f"{rid}: total_marks={r.get('total_marks')!r}")
        for p in r.get("parts", []):
            for f in ("label", "text", "marks", "command_term"):
                if f not in p:
                    errors.append(f"{rid}: part missing {f}")
            if p.get("marks") is not None and not isinstance(p["marks"], int):
                errors.append(f"{rid}: part {p.get('label')} marks={p.get('marks')!r}")
        expect_id = (f"MATHS-{'AA' if str(r.get('subject','')).endswith('AA') else 'AI'}-"
                     f"{r.get('course')}-{r.get('session')}-{r.get('tz') or 'TZNA'}-"
                     f"{r.get('paper')}-Q{int(r['q_no']):02d}" if str(r.get("q_no","")).isdigit() else None)
        if expect_id and rid != expect_id:
            errors.append(f"{rid}: id inconsistent, expected {expect_id}")
        known = [p["marks"] for p in r.get("parts", []) if p.get("marks") is not None]
        if known and sum(known) != r.get("total_marks"):
            part_sum_mismatch += 1
        for tc in r.get("topic_codes", []):
            if not re.fullmatch(r"(SL|AHL) \d(\.\d+)?", tc):
                errors.append(f"{rid}: topic_code format {tc!r}")
        if r.get("topic_codes") and r["topic_confidence"] == "low" and "low_conf_topic" not in r["review_flags"]:
            warnings.append(f"{rid}: low confidence without low_conf_topic flag")
    for rid, n in ids.items():
        if n > 1:
            errors.append(f"duplicate id {rid} x{n}")
    print(f"questions.jsonl: {len(rows)} records, {len(ids)} unique ids, "
          f"part-marks-sum mismatches (grouped subpart marks expected): {part_sum_mismatch}")

    papers = json.loads((MAPPING / "papers.json").read_text())
    by_name = {}
    for p in papers:
        fpath = ROOT / p["path"]
        by_name[p["filename"]] = p
        if not fpath.exists():
            errors.append(f"papers.json: missing file {p['path']}")
            continue
        data = fpath.read_bytes()
        if len(data) != p["bytes"]:
            errors.append(f"{p['filename']}: bytes {p['bytes']} != on-disk {len(data)}")
        if hashlib.sha256(data).hexdigest() != p["sha256"]:
            errors.append(f"{p['filename']}: sha256 mismatch")
        if not data.startswith(b"%PDF"):
            errors.append(f"{p['filename']}: not a PDF")
    for p in papers:
        if p.get("paired_with"):
            other = by_name.get(p["paired_with"])
            if not other or other.get("paired_with") != p["filename"]:
                errors.append(f"{p['filename']}: paired_with asymmetric -> {p['paired_with']}")
        elif p["role"] == "paper":
            warnings.append(f"{p['filename']}: paper without paired markscheme")
    print(f"papers.json: {len(papers)} entries "
          f"({sum(1 for p in papers if p['role']=='paper')} papers, "
          f"{sum(1 for p in papers if p['role']=='markscheme')} markschemes), "
          f"total bytes {sum(p['bytes'] for p in papers)}")

    # cover-total reconciliation (PyMuPDF if available)
    try:
        import pymupdf
        sums = Counter()
        for r in rows:
            sums[r["source"]["paper_file"]] += r["total_marks"]
        mism, unreconciled = [], []
        for p in papers:
            if p["role"] != "paper":
                continue
            doc = pymupdf.open(ROOT / p["path"])
            cover = "".join(pg.get_text() for pg in doc[:4])
            m = re.search(r"maximum mark for this examination paper is \[(\d+) marks?\]", cover, re.I)
            cm = int(m.group(1)) if m else None
            if cm is None:
                # e.g. scanned-image PDF with no text layer -> no questions extracted
                unreconciled.append((p["path"], sums[p["path"]]))
                warnings.append(f"cover total unreconciled (no cover maximum / no text?): {p['path']} extracted_marks={sums[p['path']]}")
            elif cm != sums[p["path"]]:
                mism.append((p["path"], cm, sums[p["path"]]))
        n_papers = sum(1 for p in papers if p['role'] == 'paper')
        print(f"cover-total reconciliation: {n_papers - len(mism) - len(unreconciled)}"
              f"/{n_papers} papers match cover maximum ({len(unreconciled)} unreconciled)")
        for x in mism:
            errors.append(f"cover total mismatch {x}")
    except ImportError:
        print("cover-total reconciliation: SKIPPED (no PyMuPDF)")

    print("\ncounts subject x level x paper x session:")
    for k, n in sorted(Counter((r["subject"], r["course"], r["paper"], r["session"]) for r in rows).items()):
        print(f"  {k}: {n}")
    print("\ncounts per subject x topic_code:")
    for k, n in sorted(Counter((r["subject"], tc) for r in rows for tc in r["topic_codes"] or ["(none)"]).items()):
        print(f"  {k}: {n}")
    print("\nreview_flags:", dict(Counter(f for r in rows for f in r["review_flags"])))
    print("topic_confidence:", dict(Counter(r["topic_confidence"] for r in rows)))
    print("difficulty_guess:", dict(Counter(r["difficulty_guess"] for r in rows)))
    vocab = {r["difficulty_guess"] for r in rows}
    if vocab & {"easy", "medium"} and vocab & {"core", "enrichment"}:
        warnings.append("mixed difficulty vocabularies: batch-1 easy/medium/hard "
                        "records need remapping to core/hard/enrichment")
    print("extract methods:", dict(Counter(r.get("_extract_method") for r in rows)))
    for w in warnings:
        print("WARN:", w)
    for e in errors:
        print("ERROR:", e)
    print(f"\nRESULT: {len(errors)} errors, {len(warnings)} warnings")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
