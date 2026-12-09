#!/usr/bin/env python3
"""Fix C: Sciences membership by STEM language (corrects Fix-A collateral).

Fix-A (fix_maths_sciences.py F1) purged 267 records by paper_url /german/i.
The retag lanes showed that URL marker is unreliable both ways:
  - Biology: 58 English-medium records were purged (27 bio corrections
    orphaned); 57 German-medium records remain live unmarked.
  - Chemistry: 50 English-medium records were purged; 56 German-medium
    records remain live unmarked. True German Chem = 195/692.
  - Physics: 0 German (retag-phys; re-checked here).

This script builds a definitive stem-language classification for every
record in (pre-fix-A backup UNION live file) and rewrites
data/mapping/sciences/questions.jsonl as: all English-medium records,
zero German-medium records.

Classification precedence (per record, first hit wins):
  1. Explicit Biology authority: pipeline/retag-bio/excluded_german_ids.txt
     (77 German) / Bio decisions ids + marker_mismatch actual_german=False
     (683 English). Asserted disjoint and covering all 760 backup Bio.
  2. Explicit Chemistry authority: pipeline/retag-chem/judged.jsonl
     (447 English, the English Chem present in live at retag time).
  3. Reconstructed Chemistry paper authority: the Chem lane's own
     per-paper_url stem classifier (pipeline/retag-chem/batch_stems.py
     _paper_is_german / load_english_chem) applied to the pre-fix-A
     backup. Reproduces RETAG_SUMMARY_CHEM exactly (497 EN / 195 DE;
     50 English-but-URL-marked, 56 German-but-unmarked). This covers
     the 50 purged English Chem records that judged.jsonl lacks.
  4. Deterministic stopword score for anything left (all Physics):
     German/English function-word token sets (union of the Bio and Chem
     lane sets, see GER_TOKENS/ENG_TOKENS) + 3 points per äöüß char,
     counted over stem_text + parts[].text. Applied at paper level
     (grouped by source.paper_file): German iff ger>eng and ger>=20
     (the lanes' threshold). Paper level is used because short MCQ
     stems alone are noisy; per-record score (ger>eng) is computed for
     every record as audit and disagreements are reported.
  Cross-checks asserted before any write: Bio lane german_paper_files()
  on backup == excluded list (77 ids); expanded paper-level score by
  paper_file reproduces the final classification for all subjects;
  no paper_file mixes German and English records (else papers.json
  removal by paper would be ambiguous); final counts Bio 683 EN /
  Chem 497 EN / Phys 688 EN = 1868, German Bio 77 + Chem 195 = 272.

Borderline spot-check (10 manually read, gate for a real run):
  5 German-classified with smallest (ger-eng) margin + 5 English-
  classified closest to German. MANUAL_SPOTCHECKS below was filled by
  reading those stems as printed by --dry-run (full stem_text+parts).
  A real run refuses to write if any selected borderline id lacks a
  manual verdict or if a verdict disagrees with the classification.

Membership / field rules:
  - Restored records (English, in backup, not in live): taken from the
    pre-fix-A backup verbatim EXCEPT difficulty_guess, recomputed with
    sci_difficulty imported from fix_maths_sciences.py (the Fix-A rule).
    topic_codes untouched (retag corrections re-attach by id later).
  - Kept records (English, in live): live raw line verbatim (already
    Fix-A difficulty-recomputed). Final order = backup order filtered
    to English (live is a subsequence of backup, asserted).
  - German records in live: dropped -> german_stem_purged_ids.txt.
  - Restored ids -> restored_ids.txt. Both lists sorted, written only
    when non-empty or absent (idempotent re-run never erases them).

papers.json: rebuilt from the pre-fix-A backup papers list, removing
the paper+markscheme entries of every German-medium paper_file
(17 papers: Bio 7 + Chem 10 = 34 entries; 302 -> 268). This restores
the 8 wrongly-removed English-marked papers (16 entries) and removes
the 7 unmarked German papers (14 entries) still live. Entries not
tied to any question (booklets, PHYS 2024-11 P3) are kept.

Backup: a real run copies live questions.jsonl+papers.json to
data/backup-prefixed/pre-fix-C/sciences/ first if that dir has no
questions.jsonl yet (never overwrites an existing pre-fix-C copy).

Outputs (real run): data/mapping/sciences/questions.jsonl,
data/mapping/sciences/papers.json, pipeline/fixes/FIX_LOG_C.md
(appended run section), pipeline/fixes/{restored_ids,
german_stem_purged_ids}.txt.

Usage: python3 pipeline/fixes/fix_sciences_stem_language.py [--dry-run]
"""
import collections
import copy
import datetime
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXDIR = ROOT / "pipeline/fixes"
LIVE_Q = ROOT / "data/mapping/sciences/questions.jsonl"
LIVE_PAPERS = ROOT / "data/mapping/sciences/papers.json"
BAK_Q = ROOT / "data/backup-prefixed/pre-fix-A/sciences/questions.jsonl"
BAK_PAPERS = ROOT / "data/backup-prefixed/pre-fix-A/sciences/papers.json"
PREC_DIR = ROOT / "data/backup-prefixed/pre-fix-C/sciences"

GER_TOKENS = {"der", "die", "das", "und", "ist", "mit", "ein", "eine",
              "einer", "einem", "einen", "eines", "welche", "welcher",
              "welches", "welchem", "wie", "viele", "wird", "werden",
              "sind", "bei", "nach", "vom", "zur", "zum", "im", "als",
              "auch", "nicht", "sich", "zwischen", "durch", "ohne",
              "über", "unter", "für", "können", "von", "wurde", "wurden"}
ENG_TOKENS = {"the", "which", "what", "and", "are", "with", "from",
              "through", "is", "of", "following", "given", "used",
              "this", "that", "when", "for", "each", "was", "were"}
TOKEN_RE = re.compile(r"[a-zäöüß]+")

# Filled by manually reading the full stem+parts of the 10 borderline
# records selected below (5 German smallest margin, 5 English closest
# to German). Verdicts: German stems are plainly German; English stems
# plainly English. CHEM-HL-2025-05-TZ1-P1A-Q22 ger=6 is an artefact:
# two "Ö" chars in "∆HÖ" notation x3 umlaut points, eng=6, text English.
MANUAL_SPOTCHECKS = {
    "CHEM-SL-2025-05-TZ2-P1A-Q10": ("german", "Welches Monomer produziert dieses Additionspolymer?"),
    "CHEM-SL-2025-05-TZ2-P1A-Q13": ("german", "Was ist die Oxidationsstufe des Stickstoffes in N2O4?"),
    "CHEM-SL-2025-05-TZ2-P1A-Q11": ("german", "Welcher Buchstabe zeigt die d-Block-Elemente des Periodensystems?"),
    "CHEM-SL-2025-05-TZ2-P1A-Q27": ("german", "In welcher Verbindung hat Schwefel die Oxidationsstufe +4?"),
    "CHEM-HL-2025-11-TZ3-P1A-Q39": ("german", "Was ist die Oxidationsstufe von Pt in [Pt(NH3)5Cl] Cl3?"),
    "CHEM-HL-2025-05-TZ1-P1A-Q22": ("english", "Which equation correctly shows both enthalpy of formation... (ger=6 is 2x Ö in ∆HÖ x3 umlaut bonus; eng=6)"),
    "BIO-HL-2025-05-TZ1-P1A-Q16": ("english", "Which term describes very early-stage embryonic stem cells in a mouse?"),
    "BIO-HL-2025-05-TZ2-P1A-Q39": ("english", "Which action will decrease carbon sequestration?"),
    "BIO-HL-2025-11-TZ1-P1A-Q03": ("english", "Which molecular diagram shows a phospholipid molecule?"),
    "BIO-HL-2025-11-TZ1-P1A-Q22": ("english", "Which encircled area shows a clade?"),
}


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_jsonl(path):
    recs, raw = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            recs.append(json.loads(line))
            raw.append(line)
    return recs, raw


def dump(rec):
    return json.dumps(rec, ensure_ascii=False)


def record_text(rec):
    return (rec.get("stem_text") or "") + " " + " ".join(
        p.get("text") or "" for p in (rec.get("parts") or []))


def score_text(text):
    t = (text or "").lower()
    toks = TOKEN_RE.findall(t)
    ger = sum(1 for x in toks if x in GER_TOKENS) + 3 * sum(t.count(c) for c in "äöüß")
    eng = sum(1 for x in toks if x in ENG_TOKENS)
    return ger, eng


def write_id_list(path, ids):
    if ids or not path.exists():
        path.write_text("".join(f"{i}\n" for i in sorted(ids)), encoding="utf-8")
        return True
    return False


def main():
    dry = "--dry-run" in sys.argv[1:]
    errors = []

    fix_a = load_module("fix_maths_sciences", FIXDIR / "fix_maths_sciences.py")
    bio_lane = load_module("retag_bio_batch", ROOT / "pipeline/retag-bio/batch_stems.py")
    chem_lane = load_module("retag_chem_batch", ROOT / "pipeline/retag-chem/batch_stems.py")

    bak, _bak_raw = load_jsonl(BAK_Q)
    live, live_raw = load_jsonl(LIVE_Q)
    live_raw_by_id = {r["id"]: raw for r, raw in zip(live, live_raw)}
    live_by_id = {r["id"]: r for r in live}
    bak_by_id = {r["id"]: r for r in bak}
    bak_papers = json.loads(BAK_PAPERS.read_text(encoding="utf-8"))
    live_papers = json.loads(LIVE_PAPERS.read_text(encoding="utf-8"))

    if len(bak_by_id) != len(bak):
        errors.append("duplicate ids in pre-fix-A backup")
    if [r["id"] for r in bak if r["id"] in live_by_id] != [r["id"] for r in live]:
        errors.append("live ids are not a subsequence of backup order / live-only ids exist")
    if not {p["filename"] for p in live_papers} <= {p["filename"] for p in bak_papers}:
        errors.append("live papers.json has entries not in backup papers.json")

    # ---- authorities -------------------------------------------------
    bio_german_auth = set((ROOT / "pipeline/retag-bio/excluded_german_ids.txt")
                          .read_text(encoding="utf-8").split())
    bio_english_auth = set()
    for f in sorted((ROOT / "pipeline/retag-bio/decisions").glob("batch-*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                bio_english_auth.add(json.loads(line)["id"])
    for line in (ROOT / "pipeline/retag-bio/marker_mismatch.txt").read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[2] == "actual_german=False":
            bio_english_auth.add(parts[0])
    if bio_german_auth & bio_english_auth:
        errors.append(f"Bio authorities overlap: {sorted(bio_german_auth & bio_english_auth)[:5]}")
    bio_backup_ids = {r["id"] for r in bak if r.get("subject") == "Biology"}
    if bio_german_auth | bio_english_auth != bio_backup_ids:
        errors.append(f"Bio authority cover != backup Bio (auth={len(bio_german_auth | bio_english_auth)} bak={len(bio_backup_ids)} missing={sorted(bio_backup_ids - (bio_german_auth | bio_english_auth))[:5]} extra={sorted((bio_german_auth | bio_english_auth) - bio_backup_ids)[:5]})")

    # Bio lane paper-file classifier must reproduce its excluded list.
    lane_bio_german = {r["id"] for _, r in bio_lane.english_bio(bak)[1]}
    if lane_bio_german != bio_german_auth:
        errors.append("Bio lane german_paper_files() on backup != excluded_german_ids.txt")

    chem_judged_ids = {json.loads(l)["id"] for l in
                       (ROOT / "pipeline/retag-chem/judged.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    chem_eng_lane, chem_ger_lane = chem_lane.load_english_chem(str(BAK_Q))
    chem_german_recon = {r["id"] for r in chem_ger_lane}
    chem_english_recon = {r["id"] for r in chem_eng_lane}
    if not chem_judged_ids <= chem_english_recon:
        errors.append("Chem judged ids not subset of reconstructed English Chem")
    if chem_judged_ids & chem_german_recon:
        errors.append("Chem judged ids overlap reconstructed German Chem")
    chem_backup_ids = {r["id"] for r in bak if r.get("subject") == "Chemistry"}
    if chem_english_recon | chem_german_recon != chem_backup_ids:
        errors.append("Chem reconstruction does not cover backup Chem")

    # ---- tiers 1-3 + tier-4 paper score ------------------------------
    by_paper_file = collections.defaultdict(list)
    for r in bak:
        by_paper_file[(r.get("source") or {}).get("paper_file", "")].append(r)
    paper_score_german = {}
    paper_scores = {}
    for pf, recs in by_paper_file.items():
        ger = eng = 0
        for r in recs:
            g, e = score_text(record_text(r))
            ger += g
            eng += e
        paper_scores[pf] = (ger, eng)
        paper_score_german[pf] = (ger > eng and ger >= 20)

    classification = {}   # id -> "german"|"english"
    tier = {}
    for r in bak:
        rid = r["id"]
        if rid in bio_german_auth:
            classification[rid], tier[rid] = "german", "bio-excluded-list"
        elif rid in bio_english_auth:
            classification[rid], tier[rid] = "english", "bio-decisions/mismatch"
        elif rid in chem_judged_ids:
            classification[rid], tier[rid] = "english", "chem-judged"
        elif r.get("subject") == "Chemistry":
            classification[rid] = "german" if rid in chem_german_recon else "english"
            tier[rid] = "chem-paper-reconstruction"
        else:
            classification[rid] = "german" if paper_score_german[(r.get("source") or {}).get("paper_file", "")] else "english"
            tier[rid] = "paper-score"

    # Live-only records (none expected): classify by tier-4 paper score.
    for r in live:
        if r["id"] not in classification:
            classification[r["id"]] = "german" if paper_score_german.get((r.get("source") or {}).get("paper_file", ""), False) else "english"
            tier[r["id"]] = "paper-score(live-only)"
            bak_by_id.setdefault(r["id"], r)

    # Per-record score audit.
    per_record_german = {}
    score_by_id = {}
    for r in bak:
        g, e = score_text(record_text(r))
        score_by_id[r["id"]] = (g, e)
        per_record_german[r["id"]] = g > e
    disagreements = [rid for rid in bak_by_id if rid in score_by_id
                     and per_record_german[rid] != (classification[rid] == "german")]

    # Expanded paper-level score must reproduce final classification,
    # and no paper_file may mix languages.
    mixed = []
    for pf, recs in by_paper_file.items():
        langs = {classification[r["id"]] for r in recs}
        if len(langs) > 1:
            mixed.append(pf)
        if paper_score_german[pf] != (langs == {"german"}):
            errors.append(f"paper-score mismatch for {pf}: paper_german={paper_score_german[pf]} langs={langs}")
    if mixed:
        errors.append(f"paper_files mixing German/English records: {mixed[:5]}")

    # Borderline 10: 5 German smallest margin, 5 English closest to German.
    ger_rows = sorted((score_by_id[r["id"]][0] - score_by_id[r["id"]][1], score_by_id[r["id"]][0], r["id"])
                      for r in bak if classification[r["id"]] == "german")
    eng_rows = sorted((-(score_by_id[r["id"]][0] - score_by_id[r["id"]][1]), -score_by_id[r["id"]][0], r["id"])
                      for r in bak if classification[r["id"]] == "english")
    borderline = []
    for _m, _g, rid in ger_rows[:5]:
        borderline.append((rid, "german"))
    for _m, _g, rid in eng_rows[:5]:
        borderline.append((rid, "english"))
    for rid, expected in borderline:
        verdict = MANUAL_SPOTCHECKS.get(rid)
        if verdict is None:
            errors.append(f"borderline {rid} has no manual spot-check verdict (read it, fill MANUAL_SPOTCHECKS)")
        elif verdict[0] != expected:
            errors.append(f"borderline {rid}: manual verdict {verdict[0]!r} != classification {expected!r}")

    # ---- counts / expected gates --------------------------------------
    def subj_count(ids, subj):
        return sum(1 for i in ids if bak_by_id[i].get("subject") == subj)

    all_ids = list(bak_by_id)
    german_ids = [i for i in all_ids if classification[i] == "german"]
    english_ids = [i for i in all_ids if classification[i] == "english"]
    restored_ids = [i for i in english_ids if i in bak_by_id and i not in live_by_id]
    purged_now_ids = [i for i in german_ids if i in live_by_id]
    expected = {"english bio/chem/phys": (683, 497, 688)}
    got = (subj_count(english_ids, "Biology"), subj_count(english_ids, "Chemistry"),
           subj_count(english_ids, "Physics"))
    if got != expected["english bio/chem/phys"]:
        errors.append(f"final English counts {got} != expected (683, 497, 688)")
    if (subj_count(german_ids, "Biology"), subj_count(german_ids, "Chemistry"),
            subj_count(german_ids, "Physics")) != (77, 195, 0):
        errors.append("final German counts != Bio 77 / Chem 195 / Phys 0")
    if len(restored_ids) != 108 or len(purged_now_ids) != 113:
        # On an idempotent re-run these are 0 (already corrected); only
        # gate the first-run expectations when live still looks pre-fix.
        if len(live) == 1873:
            errors.append(f"first-run restored={len(restored_ids)} (exp 108) purged_now={len(purged_now_ids)} (exp 113)")

    # papers.json target.
    german_paper_files = {(bak_by_id[i].get("source") or {}).get("paper_file") for i in german_ids}
    german_paper_files.discard(None)
    remove_filenames = set(german_paper_files)
    for p in bak_papers:
        if p.get("filename") in german_paper_files and p.get("paired_with"):
            remove_filenames.add(p["paired_with"])
    target_papers = [p for p in bak_papers if p.get("filename") not in remove_filenames]
    # paired entries of removed papers must also go (markscheme side).
    removed_paired = {p["paired_with"] for p in bak_papers
                      if p.get("filename") in german_paper_files and p.get("paired_with")}
    target_papers = [p for p in target_papers if p.get("filename") not in removed_paired]
    papers_restored = sorted({p["filename"] for p in target_papers} - {p["filename"] for p in live_papers})
    papers_newly_removed = sorted({p["filename"] for p in live_papers} - {p["filename"] for p in target_papers})

    # Restored difficulty transitions (computed, not yet applied in dry-run beyond preview).
    transitions = collections.Counter()
    restored_records = {}
    for rid in restored_ids:
        rec = copy.deepcopy(bak_by_id[rid])
        old = rec.get("difficulty_guess")
        new = fix_a.sci_difficulty(rec)
        rec["difficulty_guess"] = new
        restored_records[rid] = rec
        transitions[f"{old}->{new}"] += 1

    summary = {
        "dry_run": dry,
        "backup_records": len(bak),
        "live_records_before": len(live),
        "classification": {
            "english": dict(collections.Counter(bak_by_id[i].get("subject") for i in english_ids)),
            "german": dict(collections.Counter(bak_by_id[i].get("subject") for i in german_ids)),
            "tiers": dict(collections.Counter(tier[i] for i in english_ids + german_ids)),
        },
        "restored": {"n": len(restored_ids),
                     "by_subject": dict(collections.Counter(bak_by_id[i].get("subject") for i in restored_ids)),
                     "difficulty_transitions": dict(sorted(transitions.items()))},
        "german_stem_purged_from_live": {"n": len(purged_now_ids),
                     "by_subject": dict(collections.Counter(bak_by_id[i].get("subject") for i in purged_now_ids))},
        "final_records": sum(1 for i in bak_by_id if classification[i] == "english") + sum(1 for i in live_by_id if i not in bak_by_id and classification[i] == "english"),
        "per_record_score_disagreements_with_final": len(disagreements),
        "papers": {"backup_entries": len(bak_papers), "live_entries_before": len(live_papers),
                   "target_entries": len(target_papers),
                   "german_paper_files": sorted(german_paper_files),
                   "restored_entries": papers_restored,
                   "newly_removed_entries": papers_newly_removed},
        "borderline_spotchecks": [
            {"id": rid, "classification": exp, "ger": score_by_id[rid][0], "eng": score_by_id[rid][1],
             "manual_verdict": MANUAL_SPOTCHECKS.get(rid, [None, None])[0],
             "manual_evidence": MANUAL_SPOTCHECKS.get(rid, [None, None])[1]}
            for rid, exp in borderline],
        "errors": errors,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if errors:
        print("ABORT: errors above; nothing written", file=sys.stderr)
        return 2
    if dry:
        print("DRY-RUN: no files written")
        return 0

    # ---- backup first (never overwrite an existing pre-fix-C copy) ----
    PREC_DIR.mkdir(parents=True, exist_ok=True)
    if not (PREC_DIR / "questions.jsonl").exists():
        (PREC_DIR / "questions.jsonl").write_bytes(LIVE_Q.read_bytes())
        (PREC_DIR / "papers.json").write_bytes(LIVE_PAPERS.read_bytes())
        print(f"backup written -> {PREC_DIR}/ (live pre-fix-C state)")
    else:
        print(f"backup exists, kept -> {PREC_DIR}/")

    # ---- write questions.jsonl in backup order -----------------------
    out_lines = []
    for r in bak:
        rid = r["id"]
        if classification[rid] != "english":
            continue
        if rid in live_by_id:
            out_lines.append(live_raw_by_id[rid])
        else:
            out_lines.append(dump(restored_records[rid]))
    for rid in live_by_id:
        if rid not in bak_by_id and classification[rid] == "english":
            out_lines.append(live_raw_by_id[rid])
    LIVE_Q.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    # ---- write papers.json --------------------------------------------
    papers_text = json.dumps(target_papers, indent=2, ensure_ascii=False)
    if BAK_PAPERS.read_text(encoding="utf-8").endswith("\n"):
        papers_text += "\n"
    LIVE_PAPERS.write_text(papers_text, encoding="utf-8")

    write_id_list(FIXDIR / "restored_ids.txt", restored_ids)
    write_id_list(FIXDIR / "german_stem_purged_ids.txt", purged_now_ids)

    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    log_path = FIXDIR / "FIX_LOG_C.md"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(f"\n## Run {stamp} (fix_sciences_stem_language.py)\n\n")
        f.write("```json\n" + json.dumps(summary, indent=2, ensure_ascii=False) + "\n```\n")
        f.write(f"Restored ids (n={len(restored_ids)}): {sorted(restored_ids)}\n\n")
        f.write(f"German-stem purged from live (n={len(purged_now_ids)}): {sorted(purged_now_ids)}\n")
    print(f"WROTE {LIVE_Q} ({len(out_lines)} lines) papers={len(target_papers)} log={log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
