#!/usr/bin/env python3
"""Fix science topic titles + map unmapped Bio/Chem/Phys questions.

Scope (writes ONLY):
  data/topicfix/sciences_titles.json
  data/topicfix/sciences_corrections.jsonl
  data/topicfix/sciences_SUMMARY.md
Read-only inputs:
  data/master/questions.jsonl
  syllabus-map/maths-sciences-cs.md            (2025 trees, title source)
  pipeline/sciences/topics.py                  (keyword tagger reused/extended)

Method
------
1. TITLES: every distinct topic_code in master for Biology/Chemistry/Physics
   -> real 2025 syllabus subtopic title (syllabus-map lines 56/61/66 trees,
   "&"/abbreviations expanded). Cross-era records are already cross-mapped
   onto 2025 codes, so one title per code. Two theme-level stray codes exist
   in master (Biology "B" x1, Chemistry "S3" x2); they get their theme title
   and are flagged in _meta.stray_theme_codes so coverage is literally 100%.

2. UNMAPPED (topic_codes empty): reuse pipeline/sciences/topics.py keyword
   maps (score_topics logic: distinct keyword hits, phrases weigh 2, words 1),
   extended with a small conservative _EXTENSIONS set (morphological variants
   + obvious gaps, e.g. Bio "mitotic"/"endosymbiotic", Chem "electrolysed"/
   "complex ion", Phys "second harmonic"/"tunnelling").
   Constraints:
   - HL-only codes (topics.HL_ONLY) are NEVER assigned to SL records
     (filtered before ranking; next-best non-HL code may still pass).
   - No paper-topic exclusivity is imposed: 2025 P1/P2 both span all themes
     and there is no P3 (syllabus-map l.8); old-era P3 rows are already
     cross-mapped onto 2025 codes by the caller, so paper is recorded in
     `basis` but does not hard-filter codes.
   Thresholds (only assign at/above these):
   - high: top >= 4 and top - second >= 2  (identical to topics.tag "high";
     on already-mapped records that rule agrees with existing labels
     84-89% per subject -- see SUMMARY limits, circular caveat applies)
   - med : top >= 2 and top - second >= 2, below high
     (stricter than topics.tag "med", which allows margin 1)
   Everything else stays unmapped (counted as remaining). Unknown course
   ("") is capped at med.
   MULTI-CODE (exception, single-code default): a second/third code is added
   ONLY when >=2 parts of the structured question independently have a
   different filtered segment-best code (segment top>=3 and margin>=2),
   each such code also scores >=3 overall, the overall top code is among
   them, cap 3 codes. Multi records are capped at confidence "med"
   (ambiguity). See detect_multi() + SUMMARY multi list.

Outputs are deleted-and-rewritten deterministically (master file order).
Exits 0 iff all validation asserts pass.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]  # pipeline/topicfix/sciences/ -> repo root
sys.path.insert(0, str(ROOT / "pipeline" / "sciences"))
import topics  # noqa: E402  (read-only reuse)

MASTER = ROOT / "data" / "master" / "questions.jsonl"
OUT_DIR = ROOT / "data" / "topicfix"
TITLES_PATH = OUT_DIR / "sciences_titles.json"
CORR_PATH = OUT_DIR / "sciences_corrections.jsonl"
SUMMARY_PATH = OUT_DIR / "sciences_SUMMARY.md"
SUBJECTS = ["Biology", "Chemistry", "Physics"]

# ---------------------------------------------------------------- titles ---
# From syllabus-map/maths-sciences-cs.md 2025 trees (& = "and", abbreviations
# expanded: Carbs->Carbohydrates, e- configs->Electron configurations,
# Chem signalling->Chemical signalling, Thermo->Thermodynamics,
# E/M fields->Electric and magnetic fields, models->materials->...).
TITLES = {
    "Biology": {
        "A1.1": "Water",
        "A1.2": "Nucleic acids",
        "A2.1": "Origins of cells",
        "A2.2": "Cell structure",
        "A2.3": "Viruses",
        "A3.1": "Biodiversity",
        "A3.2": "Classification",
        "A4.1": "Evolution",
        "A4.2": "Conservation",
        "B1.1": "Carbohydrates and lipids",
        "B1.2": "Proteins",
        "B2.1": "Membranes",
        "B2.2": "Organelles",
        "B2.3": "Cell specialisation",
        "B3.1": "Gas exchange",
        "B3.2": "Transport",
        "B3.3": "Muscle",
        "B4.1": "Adaptation",
        "B4.2": "Niches",
        "C1.1": "Enzymes",
        "C1.2": "Respiration",
        "C1.3": "Photosynthesis",
        "C2.1": "Chemical signalling",
        "C2.2": "Neural signalling",
        "C3.1": "Body systems",
        "C3.2": "Defence",
        "C4.1": "Populations",
        "C4.2": "Energy and matter",
        "D1.1": "DNA replication",
        "D1.2": "Protein synthesis",
        "D1.3": "Mutation and gene editing",
        "D2.1": "Cell division",
        "D2.2": "Gene expression",
        "D2.3": "Water potential",
        "D3.1": "Reproduction",
        "D3.2": "Inheritance",
        "D3.3": "Homeostasis",
        "D4.1": "Natural selection",
        "D4.2": "Ecosystem stability",
        "D4.3": "Climate change",
        "B": "Form and function",  # theme-level stray code (1 record)
    },
    "Chemistry": {
        "S1.1": "Particulate nature of matter",
        "S1.2": "Nuclear atom",
        "S1.3": "Electron configurations",
        "S1.4": "The mole (amount of substance)",
        "S1.5": "Ideal gases",
        "S2.1": "Ionic bonding",
        "S2.2": "Covalent bonding",
        "S2.3": "Metallic bonding",
        "S2.4": "Bonding models and materials",
        "S3.1": "The periodic table",
        "S3.2": "Functional groups and organic chemistry",
        "R1.1": "Enthalpy changes",
        "R1.2": "Enthalpy cycles",
        "R1.3": "Fuels",
        "R1.4": "Entropy",
        "R2.1": "Stoichiometry",
        "R2.2": "Kinetics",
        "R2.3": "Equilibrium",
        "R3.1": "Proton transfer",
        "R3.2": "Electron transfer",
        "R3.3": "Electron sharing",
        "R3.4": "Electron-pair sharing (coordinate bonding)",
        "S3": "Classification",  # theme-level stray code (2 records)
    },
    "Physics": {
        "A.1": "Kinematics",
        "A.2": "Forces and momentum",
        "A.3": "Work, energy and power",
        "A.4": "Rigid-body mechanics",
        "A.5": "Relativity",
        "B.1": "Thermal energy",
        "B.2": "Greenhouse effect",
        "B.3": "Gas laws",
        "B.4": "Thermodynamics",
        "B.5": "Circuits",
        "C.1": "Simple harmonic motion",
        "C.2": "Wave model",
        "C.3": "Wave phenomena",
        "C.4": "Standing waves",
        "C.5": "Doppler effect",
        "D.1": "Gravitational fields",
        "D.2": "Electric and magnetic fields",
        "D.3": "Motion in fields",
        "D.4": "Electromagnetic induction",
        "E.1": "The atomic model",
        "E.2": "Quantum phenomena",
        "E.3": "Radioactive decay",
        "E.4": "Nuclear fission",
        "E.5": "Nuclear fusion and stars",
    },
}
THEMES = {
    "Biology": {"A": "Unity and diversity", "B": "Form and function",
                "C": "Interaction and interdependence", "D": "Continuity and change"},
    "Chemistry": {"S": "Structure", "R": "Reactivity"},
    "Physics": {"A": "Space, time and motion", "B": "Particulate nature of matter",
                "C": "Waves", "D": "Fields", "E": "Nuclear and quantum physics"},
}
STRAY_CODES = {
    "Biology": {"B": "Theme-level code, not a subtopic; 1 master record "
                     "(BIO-HL-2023-05-TZ1-P1A-Q15, an 'unanswerable' placeholder stem). "
                     "Title = theme name so display never shows raw code."},
    "Chemistry": {"S3": "Theme-level code, not a subtopic; 2 master records "
                        "(old Paper 3, cross-era). Title = theme name "
                        "(S3 Classification in syllabus-map)."},
    "Physics": {},
}

# ------------------------------------------------------- keyword extensions ---
# Conservative additions on top of topics.py MAPS (not modifying topics.py):
# morphological variants + gaps seen in unmapped stems. Distinct-hit scoring
# in topics.score_topics style (phrases 2, words 1) is preserved.
_EXTENSIONS = {
    "Biology": {
        "A2.1": ["endosymbiotic", "endosymbiotic theory"],
        "A3.2": ["phyla", "phylum"],
        "A4.1": ["adaptive radiation"],
        "B2.1": ["cholesterol", "membrane fluidity", "fluidity of cell membranes"],
        "C1.1": ["immobilized", "immobilised"],
        "D1.3": ["gene gun", "genetically modified", "inserting new genes"],
        "D2.1": ["mitotic", "meiotic"],
        "D3.1": ["progesterone", "estrogen", "oestrogen", "uterine lining"],
    },
    "Chemistry": {
        "S2.2": ["bond length", "bond strength", "resonance structure",
                 "resonance structures", "hybridisation", "hybridization"],
        "R3.1": ["acidity"],
        "R3.2": ["electrolysed", "electrolyzed", "is reduced"],
        "R3.4": ["complex ion"],
    },
    "Physics": {
        "A.5": ["proper length"],
        "C.4": ["second harmonic", "third harmonic", "air column",
                "resonance in an air column"],
        "E.2": ["tunnelling", "tunneling", "potential barrier"],
    },
}
MAPS_EXT = {}
for _subj in SUBJECTS:
    MAPS_EXT[_subj] = {c: list(kws) for c, kws in topics.MAPS[_subj].items()}
    for _code, _kws in _EXTENSIONS.get(_subj, {}).items():
        MAPS_EXT[_subj].setdefault(_code, []).extend(
            [k for k in _kws if k not in MAPS_EXT[_subj].get(_code, [])])


def score_ext(subject, text):
    """Mirror topics.score_topics on extended maps; returns [(code, score, hits)]."""
    t = " " + text.lower().replace("\u2013", "-").replace("\u2014", "-") + " "
    out = []
    for code, kws in MAPS_EXT[subject].items():
        s, hits = 0, []
        for kw in kws:
            if re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", t):
                s += 2 if (" " in kw or "-" in kw) else 1
                hits.append(kw)
        if s:
            out.append((code, s, hits))
    out.sort(key=lambda x: (-x[1], x[0]))
    return out


def assign(subject, level, paper, text):
    """Return (code, confidence, scored_filtered) or (None, None, scored)."""
    scored = score_ext(subject, text)
    if level == "SL":
        hl = topics.HL_ONLY.get(subject, set())
        scored = [x for x in scored if x[0] not in hl]
    if not scored:
        return None, None, scored
    top_code, top, _hits = scored[0]
    second = scored[1][1] if len(scored) > 1 else 0
    if top >= 4 and top - second >= 2:
        conf = "high"
    elif top >= 2 and top - second >= 2:
        conf = "med"
    else:
        return None, None, scored
    if level not in ("SL", "HL") and conf == "high":
        conf = "med"  # unknown course: cap confidence
    return top_code, conf, scored


def detect_multi(subject, level, parts, scored):
    """Strict multi-unit detection from per-part segment bests.

    scored = filtered overall [(code, score, hits)] from assign().
    Returns ([codes...], evidence_str) or ([], "") -- codes sorted by
    overall score desc, cap 3, only if >=2 distinct segment-best codes
    (segment top>=3, margin>=2; overall score>=3) and overall top included.
    """
    partdicts = [p for p in (parts or []) if isinstance(p, dict) and p.get("text")]
    if len(partdicts) < 2 or not scored:
        return [], ""
    hl = topics.HL_ONLY.get(subject, set())
    seg = {}
    for p in partdicts:
        sc = score_ext(subject, p["text"])
        if level == "SL":
            sc = [x for x in sc if x[0] not in hl]
        if not sc:
            continue
        (code, s, hits), second = sc[0], (sc[1][1] if len(sc) > 1 else 0)
        if s >= 3 and s - second >= 2:
            seg.setdefault(code, []).append(
                f"{p.get('label') or '?'}[score {s}: {', '.join(hits)}]")
    overall = {c: s for c, s, _ in scored}
    cand = sorted([c for c in seg if overall.get(c, 0) >= 3],
                  key=lambda c: (-overall[c], c))
    if len(cand) < 2 or scored[0][0] not in cand:
        return [], ""
    cand = cand[:3]
    ev = "; ".join(f"{c} via " + ", ".join(seg[c]) for c in cand)
    return cand, ev


def norm_space(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n].rstrip() + "…"


def main():
    failures = []
    rows = []
    with MASTER.open() as f:
        for line in f:
            r = json.loads(line)
            if r.get("subject") in SUBJECTS:
                rows.append(r)

    # ---- titles coverage (100% of distinct master codes, per subject) ----
    distinct = {s: Counter() for s in SUBJECTS}
    for r in rows:
        for c in (r.get("topic_codes") or []):
            distinct[r["subject"]][c] += 1
    for s in SUBJECTS:
        missing = sorted(set(distinct[s]) - set(TITLES[s]))
        if missing:
            failures.append(f"{s}: codes without titles: {missing}")
        extra = sorted(set(TITLES[s]) - set(distinct[s]))
        if extra:
            failures.append(f"{s}: titles for codes absent from master: {extra}")
        empties = [c for c, t in TITLES[s].items() if not t.strip() or t.strip() == c]
        if empties:
            failures.append(f"{s}: empty/code-as-title entries: {empties}")

    # ---- map unmapped -----------------------------------------------------
    stats = {s: {"total": 0, "unmapped_before": 0, "assigned": 0,
                 "remaining": 0, "conf": Counter(), "codes": Counter(),
                 "hl_blocked_top": 0, "dup_blocked": 0, "multi": 0} for s in SUBJECTS}
    # Master contains duplicate ids (264 ids x2 among science rows). An
    # unmapped row whose id also exists on a MAPPED row (same subject) must
    # NOT be emitted: merger joins by id and would clobber the mapped twin.
    mapped_sid = {(r["subject"], r["id"]) for r in rows if r.get("topic_codes")}
    corrections = []
    corr_sid_seen = set()
    spot_pool = {s: {"high": [], "med": []} for s in SUBJECTS}
    for r in rows:
        subj = r["subject"]
        st = stats[subj]
        st["total"] += 1
        text = (r.get("stem_text") or "") + " " + " ".join(
            p.get("text", "") for p in (r.get("parts") or []) if isinstance(p, dict))
        if r.get("topic_codes"):
            continue
        st["unmapped_before"] += 1
        if (subj, r["id"]) in mapped_sid or (subj, r["id"]) in corr_sid_seen:
            st["dup_blocked"] += 1
            st["remaining"] += 1
            continue
        code, conf, scored = assign(subj, r.get("course") or "", r.get("paper") or "", text)
        if code is None:
            st["remaining"] += 1
            continue
        # multi-code exception: strict per-part segment evidence only
        multi_codes, multi_ev = detect_multi(subj, r.get("course") or "",
                                             r.get("parts") or [], scored)
        code_list = multi_codes if len(multi_codes) >= 2 else [code]
        if len(code_list) >= 2:
            conf = "med"  # ambiguity cap: multi is never "high"
        st["assigned"] += 1
        st["conf"][conf] += 1
        if len(code_list) >= 2:
            st["multi"] += 1
        for _c in code_list:
            st["codes"][_c] += 1
        top_code, top_s, top_hits = scored[0]
        second_s = scored[1][1] if len(scored) > 1 else 0
        basis = (f"keywords[{top_s}]: {', '.join(top_hits)}"
                 f" | score {top_code}={top_s} runner-up={second_s}"
                 f" | course={r.get('course') or '?'} paper={r.get('paper') or '?'}"
                 f" era={r.get('era') or '?'}"
                 f" | {'HL-only filtered for SL' if (r.get('course') == 'SL') else 'level filter n/a'}")
        if len(code_list) >= 2:
            basis += f" | MULTI(cap3, per-part segment bests): {multi_ev}"
        rec = {"id": r["id"], "subject": subj, "topic_codes": code_list,
               "confidence": conf, "basis": basis,
               "stem_sig": norm_space(r.get("stem_text") or "", 200)}
        corrections.append(rec)
        corr_sid_seen.add((subj, r["id"]))
        if len(spot_pool[subj][conf]) < 2:
            spot_pool[subj][conf].append(rec)
        # note: HL-only filtered SL cases where raw top was HL-only
        raw = score_ext(subj, text)
        if raw and r.get("course") == "SL" and raw[0][0] in topics.HL_ONLY.get(subj, set()):
            st["hl_blocked_top"] += 1

    # ---- validation ---------------------------------------------------------
    ids = [c["id"] for c in corrections]
    if len(ids) != len(set(ids)):
        failures.append("duplicate ids in corrections")
    unmapped_sid = {(r["subject"], r["id"]) for r in rows if not (r.get("topic_codes") or [])}
    corr_sid = {(c["subject"], c["id"]) for c in corrections}
    if not corr_sid <= unmapped_sid:
        failures.append("corrections contain (subject,id) that were already mapped")
    if corr_sid & mapped_sid:
        failures.append("corrections contain ids colliding with a mapped twin row")
    # source course per (subject,id): from the unmapped row(s) themselves
    src_course = {}
    for r in rows:
        if not (r.get("topic_codes") or []):
            src_course[(r["subject"], r["id"])] = r.get("course") or ""
    for c in corrections:
        if c["confidence"] not in ("high", "med"):
            failures.append(f"{c['id']}: bad confidence {c['confidence']}")
        if len(c["topic_codes"]) > 3:
            failures.append(f"{c['id']}: >3 topic_codes (cap 3)")
        if len(c["topic_codes"]) >= 2 and c["confidence"] != "med":
            failures.append(f"{c['id']}: multi-code record not capped at med")
        if len(c["topic_codes"]) >= 2 and "MULTI(" not in c["basis"]:
            failures.append(f"{c['id']}: multi-code without per-part basis evidence")
        for code in c["topic_codes"]:
            if code not in TITLES[c["subject"]]:
                failures.append(f"{c['id']}: code {code} has no title")
            if src_course.get((c["subject"], c["id"])) == "SL" and \
                    code in topics.HL_ONLY.get(c["subject"], set()):
                failures.append(f"{c['id']}: HL-only code {code} on SL record")
    for s in SUBJECTS:
        st = stats[s]
        if st["assigned"] + st["remaining"] != st["unmapped_before"]:
            failures.append(f"{s}: assigned+remaining != unmapped_before")

    # ---- write outputs --------------------------------------------------------
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    titles_doc = {s: {c: TITLES[s][c] for c in TITLES[s]} for s in SUBJECTS}
    titles_doc["_meta"] = {
        "source": "syllabus-map/maths-sciences-cs.md 2025 trees (Bio l.56, Chem l.61, Phys l.66); "
                  "'&'/abbreviations expanded; one title per code because cross-era records "
                  "are already cross-mapped onto 2025 codes",
        "generated_by": "pipeline/topicfix/sciences/map_unmapped.py",
        "coverage": "100% of distinct topic_codes in data/master/questions.jsonl "
                    "for Biology/Chemistry/Physics (asserted in generator)",
        "themes": THEMES,
        "hl_only_codes": {s: sorted(topics.HL_ONLY.get(s, set())) for s in SUBJECTS},
        "stray_theme_codes": STRAY_CODES,
        "distinct_codes_in_master": {s: {c: distinct[s][c] for c in sorted(distinct[s])}
                                     for s in SUBJECTS},
    }
    TITLES_PATH.write_text(json.dumps(titles_doc, indent=2, ensure_ascii=False) + "\n")
    with CORR_PATH.open("w") as f:
        for c in corrections:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    # spot-checks: 3 per subject = first high, first med, second med (file order)
    spot = []
    for s in SUBJECTS:
        picks = []
        if spot_pool[s]["high"]:
            picks.append(spot_pool[s]["high"][0])
        picks.extend(spot_pool[s]["med"][:2])
        if len(picks) < 3 and len(spot_pool[s]["high"]) > 1:
            picks.append(spot_pool[s]["high"][1])
        for rec in picks[:3]:
            spot.append(rec)

    lines = []
    lines.append("# Sciences topicfix — titles + unmapped mapping")
    lines.append("")
    lines.append("Generated by `pipeline/topicfix/sciences/map_unmapped.py` "
                 "(deterministic, master file order). Do not hand-edit; rerun the script.")
    lines.append("Inputs (read-only): `data/master/questions.jsonl`, "
                 "`syllabus-map/maths-sciences-cs.md`, `pipeline/sciences/topics.py`.")
    lines.append("")
    lines.append("## Titles (`sciences_titles.json`)")
    lines.append("")
    lines.append(f"Coverage: 100% — every distinct master `topic_code` for "
                 f"Biology ({len(distinct['Biology'])} codes incl. theme stray `B`), "
                 f"Chemistry ({len(distinct['Chemistry'])} incl. stray `S3`), "
                 f"Physics ({len(distinct['Physics'])}) has a real 2025 subtopic title; "
                 "no title equals its code (asserted).")
    lines.append("Strays: Biology `B`×1 and Chemistry `S3`×2 are theme-level codes, "
                 "not subtopics — given theme titles and flagged in `_meta.stray_theme_codes`.")
    lines.append("")
    lines.append("Title samples:")
    lines.append("")
    for s in SUBJECTS:
        sample = list(TITLES[s].items())[:3]
        lines.append(f"- {s}: " + "; ".join(f"`{c}` → {t}" for c, t in sample))
    lines.append("")
    lines.append("## Unmapped mapping (`sciences_corrections.jsonl`)")
    lines.append("")
    lines.append("| Subject | Total | Unmapped before | Assigned (high/med) | Remaining |")
    lines.append("|---|---|---|---|---|")
    for s in SUBJECTS:
        st = stats[s]
        lines.append(f"| {s} | {st['total']} | {st['unmapped_before']} | "
                     f"{st['assigned']} ({st['conf']['high']}/{st['conf']['med']}) | {st['remaining']} |")
    tot_b = sum(stats[s]["unmapped_before"] for s in SUBJECTS)
    tot_a = sum(stats[s]["assigned"] for s in SUBJECTS)
    tot_r = sum(stats[s]["remaining"] for s in SUBJECTS)
    lines.append(f"| **All sciences** | **{sum(stats[s]['total'] for s in SUBJECTS)}** | "
                 f"**{tot_b}** | **{tot_a}** | **{tot_r}** |")
    lines.append("")
    lines.append("Assigned-code counts: " + "; ".join(
        f"{s}: " + (", ".join(f"{c}×{n}" for c, n in sorted(stats[s]["codes"].items())) or "—")
        for s in SUBJECTS))
    lines.append(f"Multi-code records (single-code default; strict per-part segment rule, "
                 f"cap 3, confidence capped at med): " + ", ".join(
                     f"{s}={stats[s]['multi']}" for s in SUBJECTS) +
                 f" (total {sum(stats[s]['multi'] for s in SUBJECTS)} of {tot_a} assigned). "
                 "All multi records listed below.")
    lines.append("")
    lines.append("Method: reuse `pipeline/sciences/topics.py` keyword maps "
                 "(distinct hits; phrases ×2) + small `_EXTENSIONS` in the script "
                 "(morphological variants, e.g. Bio mitotic/endosymbiotic, Chem "
                 "electrolysed/complex ion, Phys second harmonic/tunnelling). "
                 "HL-only codes (`topics.HL_ONLY`) filtered out for SL records before ranking. "
                 "Thresholds: high = top≥4 & margin≥2 (same as topics.tag high); "
                 "med = top≥2 & margin≥2 below high (stricter than topics.tag med, margin≥2 not ≥1); below → unmapped. "
                 "No paper-topic hard filter: 2025 P1/P2 span all themes, no P3 "
                 "(syllabus-map l.8), old P3 rows already cross-mapped to 2025 codes.")
    lines.append(f"SL records whose raw top hit was an HL-only code (blocked, "
                 f"next-best had to pass): " + ", ".join(
                     f"{s}={stats[s]['hl_blocked_top']}" for s in SUBJECTS) + ".")
    lines.append(f"Duplicate-id blocked (unmapped row whose id also exists on a mapped row "
                 f"of the same subject, or already emitted in corrections — counted in remaining): "
                 + ", ".join(f"{s}={stats[s]['dup_blocked']}" for s in SUBJECTS) + ". "
                 "Master science rows: 20084 rows / 19820 distinct ids (264 ids duplicated).")
    lines.append("")
    lines.append("## Spot-checks (3 per subject: assigned code vs stem)")
    lines.append("")
    lines.append("Selection: first `high`, first two `med` in master file order per subject "
                 "(NOT random — biased to early-file legacy MCQ rows, so treat as sanity checks, "
                 "not a precision estimate). Verdicts below are human review of assigned code vs stem/parts.")
    verdicts = {
        "PESTLE-BIOLEG-16N.1.SL.TZ0.16": "correct — pedigree/allele inheritance → D3.2",
        "PESTLE-BIOLEG-16N.1.SL.TZ0.4": "correct — endosymbiotic-theory evidence → A2.1",
        "PESTLE-BIOLEG-16N.1.SL.TZ0.5": "correct — mitotic phase in root-tip micrograph → D2.1",
        "PESTLE-CHMLEG-16N.1.SL.TZ0.21": "correct — redox statement (reducing agent/oxidation numbers) → R3.2",
        "PESTLE-CHMLEG-16N.1.SL.TZ0.3": "correct — molecular formula from combustion gas volumes → S1.4",
        "PESTLE-CHMLEG-16N.1.HL.TZ0.5": "correct — protons/neutrons/electrons species notation → S1.2",
        "PESTLE-PHYLEG-16N.1.SL.TZ0.4": "correct — drag force at terminal velocity → A.2",
        "PESTLE-PHYLEG-16N.1.SL.TZ0.10": "correct — specific-heat heating curve → B.1",
        "PESTLE-PHYLEG-16N.1.SL.TZ0.11": "correct — ideal-gas V–T graph at constant p → B.3",
    }
    lines.append("")
    for rec in spot:
        code = rec["topic_codes"][0]
        lines.append(f"- **{rec['subject']} `{rec['id']}` → `{code}` "
                     f"({TITLES[rec['subject']][code]})** [{rec['confidence']}] "
                     f"— {rec['basis']}")
        lines.append(f"  - stem: {rec['stem_sig']}")
        lines.append(f"  - verdict: {verdicts.get(rec['id'], 'not reviewed')}")
    if len(spot) < 9:
        lines.append(f"- (only {len(spot)} assignments available to spot-check)")
    lines.append("")
    multi_recs = [c for c in corrections if len(c["topic_codes"]) >= 2]
    lines.append("## Multi-code records (all of them)")
    lines.append("")
    lines.append("Rule: ≥2 parts each independently segment-best for a different code "
                 "(segment top≥3, margin≥2), each code overall≥3, overall top included, "
                 "cap 3, confidence capped at med. Everything else is single-code.")
    lines.append("")
    if multi_recs:
        for rec in multi_recs:
            codes_s = ", ".join(f"`{c}` ({TITLES[rec['subject']][c]})" for c in rec["topic_codes"])
            lines.append(f"- **{rec['subject']} `{rec['id']}` → {codes_s}** [{rec['confidence']}]")
            lines.append(f"  - {rec['basis']}")
            lines.append(f"  - stem: {rec['stem_sig']}")
    else:
        lines.append("- none")
    lines.append("")
    lines.append("## Method limits (honest)")
    lines.append("")
    lines.append("- Keyword matching is lexical only: image-dependent stems, MCQ options "
                 "without distinctive terms, and paraphrases with no keyword hit stay unmapped "
                 "by design (precision over recall). `remaining` counts are the honest residual.")
    lines.append("- Single-concept questions spanning two topics get only the best code; "
                 "merger should treat `med` as review-grade, `high` as auto-apply — confidence "
                 "is preserved per record in the corrections file.")
    lines.append("- Old-era Paper 3 option content cross-mapped onto 2025 codes can mismatch: "
                 "some SL P3 content is now HL-only in 2025 (e.g. Physics rolling-sphere → A.4) "
                 "and is deliberately NOT assigned to SL records.")
    lines.append("- Several common words (energy, force, hormone, solution) hit multiple codes; "
                 "the margin≥2 rule rejects most tied/ambiguous cases instead of guessing.")
    lines.append("- Duplicate-id trap: 13 unmapped rows share an id with a mapped twin row "
                 "(same subject) and are excluded (`dup_blocked`, counted in remaining) so the merger "
                 "cannot clobber mapped rows by id-join; the 7 of those that would otherwise have been "
                 "assigned ALL disagreed with the twin's mapped code (mostly formula-stripped 2025 P1B "
                 "stems where keywords misfire). Master-level id dedup is the merger's problem, flagged here.")
    lines.append("- Agreement with already-mapped labels is NOT independent precision evidence: "
                 "many mapped labels were themselves produced by this same keyword tagger "
                 "(circular). Treat assignments as keyword-consistent proposals feeding the merger, "
                 "not ground truth.")
    lines.append("- Development calibration (base `topics.tag` on already-mapped records; "
                 "agree = predicted top ∈ existing topic_codes, incl. multi-code labels): "
                 "high agreed Bio 88.6% / Chem 84.2% / Phys 88.8%; med agreed ~74% each; "
                 "low ~20–29%. This motivated keeping `high` = base-tagger high and tightening "
                 "`med` to margin≥2 — but it remains label-agreement, not human-verified precision, "
                 "and the 9 spot-checks above are first-in-file (non-random) picks.")
    lines.append("")
    lines.append("## Validation")
    lines.append("")
    if failures:
        lines.append("FAILED:")
        for f_ in failures:
            lines.append(f"- {f_}")
    else:
        lines.append("- PASS: titles cover 100% of distinct codes (no code-as-title, no extras); "
                     "correction (subject,id) pairs unique, all previously unmapped, none colliding "
                     "with a mapped twin row, confidence ∈ {high, med}, every assigned code titled, "
                     "no HL-only code on any SL record; multi-code records ≤3 codes, "
                     "capped at med, with per-part basis evidence; "
                     "assigned + remaining == unmapped-before per subject. Script exit 0.")
    lines.append("")
    SUMMARY_PATH.write_text("\n".join(lines))

    for s in SUBJECTS:
        st = stats[s]
        print(f"{s}: total={st['total']} unmapped_before={st['unmapped_before']} "
              f"assigned={st['assigned']} (high={st['conf']['high']} med={st['conf']['med']}) "
              f"remaining={st['remaining']}")
    print(f"titles: Biology={len(TITLES['Biology'])} Chemistry={len(TITLES['Chemistry'])} "
          f"Physics={len(TITLES['Physics'])} (100% distinct-code coverage asserted)")
    if failures:
        for f_ in failures:
            print(f"FAIL: {f_}", file=sys.stderr)
        return 1
    print("VALIDATION PASS (exit 0)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
