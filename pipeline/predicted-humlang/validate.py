#!/usr/bin/env python3
"""Validate predicted-humlang mapping outputs (no broadening: assigned checks only).

Checks: JSONL parses; required SCHEMA keys; provenance.type == "predicted" with
verbatim header; verdict/difficulty/era enums; topic_codes present; stem-hash
uniqueness within lane; papers.json sha256/size match corpus files; spot-checks
>=3 (BM, Psych, English) re-reading emitted stem/part text against corpus
pdftotext extracts (normalised substring). Writes validation_report.json.
"""
import hashlib, json, os, re, sys

REPO = "/Users/sid/Documents/proj/ib-questionbank"
OUT = os.path.join(REPO, "data/mapping/predicted-humlang")
CORPUS = os.path.join(REPO, "data/corpus/predicted-humlang")
REQUIRED = ["id", "subject", "course", "era", "session", "tz", "paper", "q_no",
            "stem_text", "parts", "total_marks", "topic_codes", "topic_confidence",
            "difficulty_guess", "markscheme", "assets", "source", "provenance",
            "verdict", "verdict_reason", "review_flags"]
ERAS = {"bm-2024", "psy-2019", "psy-2027", "eng-2026", "eng-2021", "lang2020"}
DIFF = {"core", "hard", "enrichment"}
VERD = {"aligned", "partial"}


def norm(s):
    s = re.sub(r"[\u200b\u200e\u200f\ufeff]", "", s or "")
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def main():
    errors, warnings = [], []
    recs = []
    for i, line in enumerate(open(os.path.join(OUT, "questions.jsonl"), encoding="utf-8"), 1):
        try:
            recs.append(json.loads(line))
        except Exception as e:
            errors.append(f"line {i}: JSON parse: {e}")
    ids, hashes = set(), {}
    for r in recs:
        for k in REQUIRED:
            if k not in r:
                errors.append(f"{r.get('id','?')}: missing key {k}")
        if r.get("id") in ids:
            errors.append(f"dup id {r.get('id')}")
        ids.add(r.get("id"))
        if (r.get("provenance") or {}).get("type") != "predicted":
            errors.append(f"{r.get('id')}: provenance.type != predicted")
        if not (r.get("provenance") or {}).get("publisher_verbatim"):
            errors.append(f"{r.get('id')}: empty publisher_verbatim")
        if r.get("verdict") not in VERD:
            errors.append(f"{r.get('id')}: verdict {r.get('verdict')} not in emitted set")
        if r.get("difficulty_guess") not in DIFF:
            errors.append(f"{r.get('id')}: difficulty {r.get('difficulty_guess')}")
        if r.get("era") not in ERAS:
            errors.append(f"{r.get('id')}: era {r.get('era')}")
        if not r.get("topic_codes"):
            warnings.append(f"{r.get('id')}: empty topic_codes")
        h = hashlib.sha256((norm(r.get("stem_text", "")) + " " +
                            norm(" ".join(p.get("text", "") for p in r.get("parts", [])))).encode()).hexdigest()
        if h in hashes:
            errors.append(f"stem-hash dup {r.get('id')} == {hashes[h]}")
        hashes[h] = r.get("id")
    # papers.json integrity
    papers = json.load(open(os.path.join(OUT, "papers.json")))["files"]
    if len(papers) != 42:
        warnings.append(f"papers.json n={len(papers)} (expected 42)")
    for p in papers:
        fp = os.path.join(REPO, p["file"]) if p.get("file") else ""
        if not fp or not os.path.exists(fp):
            errors.append(f"papers.json missing file {p.get('filename')}")
            continue
        if sha256(fp) != p.get("sha256"):
            errors.append(f"sha mismatch {p['filename']}")
        if os.path.getsize(fp) != p.get("bytes"):
            errors.append(f"size mismatch {p['filename']}")
    # spot-checks: BM, Psych, English stems vs corpus text
    def text_of(canon):
        return norm(open(os.path.join(CORPUS, "text", canon[:-4] + ".txt"), encoding="utf-8", errors="replace").read())

    def find(subj_sub, paper, qno_sub):
        for r in recs:
            if subj_sub in r["subject"] and r["paper"] == paper and qno_sub in str(r["q_no"]):
                return r
        return None

    spot_targets = [
        ("BM", find("Business", "2", "1")),
        ("Psych", find("Psychology", "1", "1")),
        ("English", find("Literature", "2", "1")),
        ("BM-P3", find("Business", "3", "3")),
        ("Psych-P3", [r for r in recs if "PSY" in r["id"] and r["paper"] == "3"][0]),
    ]
    spot = []
    for label, r in spot_targets:
        if r is None:
            errors.append(f"spot-check {label}: record not found")
            continue
        canon = os.path.basename(r["source"]["paper_file"])
        txt = text_of(canon)
        needle = norm(r["stem_text"])[:80]
        part_needle = norm(r["parts"][0]["text"])[:60] if r["parts"] else ""
        ok = (needle[:50] in txt) or (part_needle and part_needle[:40] in txt)
        spot.append({"check": label, "id": r["id"], "paper_file": canon,
                     "stem_found_in_pdftext": bool(ok),
                     "matched_on": "stem" if needle[:50] in txt else ("part0" if part_needle and part_needle[:40] in txt else None)})
        if not ok:
            errors.append(f"spot-check {label} {r['id']}: stem not found in {canon}")
    report = {"n_records": len(recs), "errors": errors, "warnings": warnings,
              "spot_checks": spot, "n_spot_checks": len(spot)}
    with open(os.path.join(OUT, "validation_report.json"), "w") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    print(json.dumps(report, indent=1, ensure_ascii=False)[:3000])
    print(f"\nrecords={len(recs)} errors={len(errors)} warnings={len(warnings)} spot={len(spot)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
