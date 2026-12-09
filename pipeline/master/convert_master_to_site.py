#!/usr/bin/env python3
"""STEP 3: convert data/master/questions.jsonl into site/data/ chunks.

Contract: site/tools/convert_slice.py (unchanged) — same per-question UI shape
via its clean()/convert()/usable() helpers, same manifest/fallback mechanism.
This successor script lives in pipeline/master/ per the build write scope.

Chunks: one per site subject-set that the Draft-C UI (site/index.html) can
actually open (in-SCOPE SUBJECTS ids only; `later` subjects render disabled
and subjects absent from SUBJECTS have no page, so their chunks would be
dead weight / unreachable). Subjects: economics, maths-aa, maths-ai,
biology, chemistry, physics, bm, psychology, english-a, french-b,
french-ab, cs. Master subjects with no in-scope site page (History,
Geography, ESS, SEHS, Design Technology, Digital Society, English A:
Literature) get no chunk — counted in the log output.

Selection (deterministic, documented): usable() records with a non-empty
topic_codes, ranked by (canonical tier asc, session desc, paper, q_no, id),
first CAPS[subject] converted questions with >=2 converted parts.
Caps are raised vs the original slice (eco 30 / AA 12 / AI 8).

Predicted canonical records keep honest provenance in the UI `prov` string
("Predicted · ...") — never labelled as past papers. Duplicate master ids
across lanes (349 in the bank) are disambiguated in chunk ids ("__dupN")
so findQuestion() in the UI cannot return the wrong record.

Outputs: site/data/<subject>.json, site/data/manifest.json (booklets {}
— master records carry no real booklet data), site/data/sample-fallback.js
(same payload as the chunks, so file:// works; size printed at end).
"""
import importlib.util, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE_DATA = ROOT / "site" / "data"
MASTER = ROOT / "data" / "master" / "questions.jsonl"

spec = importlib.util.spec_from_file_location("convert_slice", ROOT / "site/tools/convert_slice.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

TIER = {"IB past paper": 1, "official IB Questionbank (QB6)": 2}  # fallback ordering below by canonical tier field
CAPS = {"economics": 150, "maths-aa": 80, "maths-ai": 80, "biology": 60,
        "chemistry": 60, "physics": 60, "bm": 60, "psychology": 60,
        "english-a": 60, "french-b": 60, "french-ab": 60, "cs": 60}
MANIFEST_ORDER = ["economics", "maths-aa", "maths-ai", "biology", "chemistry",
                  "physics", "bm", "psychology", "english-a", "french-b",
                  "french-ab", "cs"]
SUBJECT_MAP = {  # master canonical subject -> (site id, site name, family)
    "Economics": ("economics", "Economics", "economics"),
    "Mathematics AA": ("maths-aa", "Mathematics AA", "maths"),
    "Mathematics AI": ("maths-ai", "Mathematics AI", "maths"),
    "Biology": ("biology", "Biology", "maths"),
    "Chemistry": ("chemistry", "Chemistry", "maths"),
    "Physics": ("physics", "Physics", "maths"),
    "Business Management": ("bm", "Business Management", "economics"),
    "Psychology": ("psychology", "Psychology", "economics"),
    "English A: Language & Literature": ("english-a", "English A", "maths"),
    "English A Lang & Lit": ("english-a", "English A", "maths"),
    "French B": ("french-b", "French B", "maths"),
    "French ab initio": ("french-ab", "French ab initio", "maths"),
    "Computer Science": ("cs", "Computer Science", "maths"),
}
TIER_BY_LANE = {"economics": 1, "maths": 1, "sciences": 1, "languages": 1,
                "eco-bm-psych": 1, "economics-old": 3, "qb6": 2,
                "revisionhub": 4, "pestle": 5}


def tier_of(rec):
    lane = rec.get("canonical_lane") or ""
    if lane.startswith("predicted"):
        return 6
    base = TIER_BY_LANE.get(lane, 4)
    if lane in ("economics", "maths", "sciences", "languages", "eco-bm-psych") \
            and rec.get("era") not in ("maths-2021", "sci-2025", "eco-2022", "bm-2024",
                                       "psy-2027", "eng-2026", "lang2020"):
        return 3
    return base


def topics_for(qs, sid, family):
    seen = {}
    for q in qs:
        code = q["topic"]
        if code in seen:
            continue
        if sid == "economics":
            seen[code] = {"code": code, "title": cs.ECO_TITLES.get(code, "Topic %s" % code),
                          "hl": code in cs.ECO_HL_ONLY}
        elif family == "maths":
            import re
            m = re.search(r"(?:SL|AHL)\s*([1-5])", code) or re.search(r"([1-5])", code)
            unit = m.group(1) if m else ""
            title = cs.MATHS_UNIT_TITLES.get(unit, code) if sid.startswith("maths") else code
            seen[code] = {"code": code, "title": title,
                          "hl": code.upper().startswith("AHL")}
        else:
            seen[code] = {"code": code, "title": code, "hl": False}
    return sorted(seen.values(), key=lambda t: (t["code"] == "—", t["code"]))


def main():
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(l) for l in MASTER.read_text(encoding="utf-8").splitlines() if l.strip()]
    by_sid = {}
    skipped_subjects = Counter()
    for r in rows:
        subj = (r.get("subject") or "").strip()
        # canonical subject may use predicted-lane English variants
        if subj.startswith("English A") and "Literature" in subj and "Language &" not in subj and "Lang &" not in subj:
            skipped_subjects[subj] += 1
            continue
        mapped = SUBJECT_MAP.get(subj)
        if not mapped:
            skipped_subjects[subj] += 1
            continue
        sid, name, family = mapped
        by_sid.setdefault(sid, []).append(r)

    chunks, seen_ids, dup_ids_fixed = {}, Counter(), 0
    report = {}
    for sid in MANIFEST_ORDER:
        if sid not in by_sid:
            continue
        _, name, family = SUBJECT_MAP[[k for k, v in SUBJECT_MAP.items() if v[0] == sid][0]]
        cands = by_sid[sid]
        usable_rows = [r for r in cands if cs.usable(r) and (r.get("topic_codes") or [])]
        # deterministic rank: tier asc, session desc (string desc within tier via reverse sort trick)
        usable_rows.sort(key=lambda r: (str(r.get("id"))))
        usable_rows.sort(key=lambda r: (str(r.get("session") or ""), str(r.get("paper") or ""),
                                        str(r.get("q_no") or "")), reverse=True)
        usable_rows.sort(key=lambda r: tier_of(r))
        qs = []
        for r in usable_rows:
            if len(qs) >= CAPS[sid]:
                break
            q = cs.convert(r, sid, family)
            if len(q["parts"]) < 2 or not any(p[3] for p in q["parts"]):
                continue
            if r.get("canonical_lane", "").startswith("predicted"):
                q["prov"] = "Predicted · " + q["prov"] if q["prov"] else "Predicted"
            # type labels the generic convert() cannot know: clear them so the
            # UI's own per-subject fallbacks label BM/French/Psych precisely.
            if sid == "bm":
                q["type"], q["typeLabel"] = "case", "Case study"
            elif sid in ("french-b", "french-ab", "psychology", "cs"):
                q["typeLabel"] = ""
            q["provenanceType"] = (r.get("canonical_source") or {}).get("provenance_type", "")
            q["canonicalLane"] = r.get("canonical_lane", "")
            seen_ids[q["id"]] += 1
            if seen_ids[q["id"]] > 1:
                q["id"] = "%s__dup%d" % (q["id"], seen_ids[q["id"]])
                dup_ids_fixed += 1
            qs.append(q)
        report[sid] = {"master_records": len(cands), "usable_mapped": len(usable_rows),
                       "chunk_questions": len(qs), "topics": len(topics_for(qs, sid, family))}
        if qs:
            chunks[sid] = {"subject": sid, "name": name,
                           "levels": ["SL", "HL"] if sid != "french-ab" else ["SL"],
                           "topics": topics_for(qs, sid, family), "questions": qs}

    manifest = {"version": 1, "generatedBy": "pipeline/master/convert_master_to_site.py",
                "subjects": [{"id": sid, "name": chunks[sid]["name"],
                              "chunk": "data/%s.json" % sid,
                              "questions": len(chunks[sid]["questions"])}
                             for sid in MANIFEST_ORDER if sid in chunks],
                "booklets": {}}
    for sid, chunk in chunks.items():
        (SITE_DATA / ("%s.json" % sid)).write_text(
            json.dumps(chunk, ensure_ascii=False, indent=1), encoding="utf-8")
    (SITE_DATA / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    fallback = {"manifest": manifest, "chunks": chunks, "booklets": {}}
    fb_path = SITE_DATA / "sample-fallback.js"
    fb_path.write_text("window.QB_DATA = " + json.dumps(fallback, ensure_ascii=False) + ";\n", encoding="utf-8")

    print("site chunks (subject: usable_mapped -> chunk_questions, topics):")
    for sid in MANIFEST_ORDER:
        if sid in report:
            rep = report[sid]
            print(f"  {sid}: master={rep['master_records']} usable={rep['usable_mapped']} "
                  f"chunk={rep['chunk_questions']} topics={rep['topics']}")
    print("subjects with no in-scope site chunk:", dict(skipped_subjects))
    print(f"duplicate chunk ids disambiguated: {dup_ids_fixed}")
    total_bytes = sum((SITE_DATA / ("%s.json" % s)).stat().st_size for s in chunks)
    print(f"chunks total bytes={total_bytes} fallback.js bytes={fb_path.stat().st_size}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
