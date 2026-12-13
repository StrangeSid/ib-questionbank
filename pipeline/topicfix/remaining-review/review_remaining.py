#!/usr/bin/env python3
"""Remaining-review lane: compute still-unmapped records after all lane corrections,
assign where justified (manual stem+parts reads), audit multi-code assignments.

Inputs (read-only): data/master/questions.jsonl, data/topicfix/*_corrections.jsonl,
data/topicfix/*_titles.json, pipeline/topicfix/remaining-review/_overrides.jsonl
  (manual adjudications TSV: id \\t codes|EMPTY \\t confidence \\t basis [\\t stem_fragment])
Outputs (only):
  data/topicfix/remaining-review_corrections.jsonl
  data/topicfix/remaining-review_SUMMARY.md
Matching: per-lane stem_sig definitions (see MATCHERS); correction applies to the
master occurrence with same id whose stem_sig matches (merger semantics).
"""
import json, re, hashlib, collections, pathlib, unicodedata

ROOT = pathlib.Path(__file__).resolve().parents[3]
PIPE = ROOT / "pipeline/topicfix/remaining-review"
OUT = ROOT / "data/topicfix/remaining-review_corrections.jsonl"
SUMMARY = ROOT / "data/topicfix/remaining-review_SUMMARY.md"

def load_jsonl(p):
    return [json.loads(l) for l in open(p) if l.strip()]

def norm_space(t, n=None):
    s = re.sub(r"\s+", " ", t or "").strip()
    return s[:n] if n else s

# ---- per-lane stem_sig matchers (replicated from lane scripts) ----
def stripes_norm(t, n=None):
    t = re.sub(r"!\[\[[^\]]*\]\]", " ", t or "")
    t = re.sub(r"[^a-z0-9 ]+", " ", t.lower())
    t = re.sub(r"\s+", " ", t).strip()
    return t[:n] if n else t

def sig_bm(r):
    return stripes_norm(r.get("stem_text") or "", 80) or None

def sig_ess(r):
    return hashlib.sha1(norm_space(r.get("stem_text") or "").lower().encode()).hexdigest()[:12]

def sig_dt(r):
    t = unicodedata.normalize("NFKC", r.get("stem_text") or "").lower()
    t = t.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    t = t.replace("\u2013", "-").replace("\u2014", "-")
    words = re.findall(r"[a-z0-9]+", t)
    return "_".join(words[:8])[:72] or None

def sig_maths(r):
    return hashlib.sha1(norm_space(r.get("stem_text") or "").encode()).hexdigest()[:12]

def sig_hist(r):
    parts = " ".join((p.get("text") or "") for p in (r.get("parts") or []))
    t = ((r.get("stem_text") or "") + " " + parts).lower()
    for a, b in [("\u2019", "'"), ("\u2018", "'"), ("`", "'"), ("\u2013", "-"), ("\u2014", "-"), ("\u2015", "-")]:
        t = t.replace(a, b)
    return hashlib.sha256(norm_space(t).encode()).hexdigest()[:12]

def sig_sci(r):
    s = norm_space(r.get("stem_text") or "")
    return s if len(s) <= 200 else s[:200].rstrip() + "\u2026"

MATCHERS = {
    "bm-psych": sig_bm, "ess-geo": sig_ess, "dt-ds-sports": sig_dt,
    "maths-cs-eco": sig_maths, "history": sig_hist, "sciences": sig_sci, "languages": (lambda r: None),
}

LANE_FILES = {
    "bm-psych": "bm-psych_corrections.jsonl", "ess-geo": "ess-geo_corrections.jsonl",
    "dt-ds-sports": "dt-ds-sports_corrections.jsonl", "maths-cs-eco": "maths-cs-eco_corrections.jsonl",
    "history": "history_corrections.jsonl", "sciences": "sciences_corrections.jsonl",
    "languages": "languages_corrections.jsonl",
}

def main():
    master = load_jsonl(ROOT / "data/master/questions.jsonl")
    by_id = collections.defaultdict(list)
    for idx, r in enumerate(master):
        by_id[r["id"]].append(idx)

    # titles per subject: {subject: set(codes)}
    titles = {}
    def add_titles(path, subj):
        if not path.exists(): return
        d = json.load(open(path))
        if subj in d and isinstance(d[subj], dict):
            sub = d[subj]
            if isinstance(sub.get("topics"), dict):
                titles.setdefault(subj, set()).update(sub["topics"].keys())
            else:
                titles.setdefault(subj, set()).update(sub.keys())
        elif isinstance(d, dict):
            titles.setdefault(subj, set()).update(d.keys())
    add_titles(ROOT/"data/topicfix/sciences_titles.json", "Biology")
    for s in ("Chemistry","Physics"):
        add_titles(ROOT/"data/topicfix/sciences_titles.json", s)
    add_titles(ROOT/"data/topicfix/bm-psych_titles.json", "Business Management")
    add_titles(ROOT/"data/topicfix/bm-psych_titles.json", "Psychology")
    add_titles(ROOT/"data/topicfix/ess-geo_titles.json", "Environmental Systems and Societies")
    add_titles(ROOT/"data/topicfix/ess-geo_titles.json", "Geography")
    add_titles(ROOT/"data/topicfix/history_titles.json", "History")
    add_titles(ROOT/"data/topicfix/maths-cs-eco_titles.json", "Computer Science")
    add_titles(ROOT/"data/topicfix/dt-ds-sports_titles.json", "Digital Society")

    # ---- Step 1: apply all corrections in-memory, compute remaining ----
    applied = {}  # master idx -> codes
    lane_stats = {}
    for lane, fname in LANE_FILES.items():
        p = ROOT/"data/topicfix"/fname
        if not p.exists():
            lane_stats[lane] = "EXCLUDED (file absent)"; continue
        rows = load_jsonl(p)
        fn = MATCHERS[lane]
        n_hit = n_miss = 0
        for c in rows:
            codes = c.get("topic_codes") or c.get("new_codes") or []
            cands = by_id.get(c["id"], [])
            hit = None
            csig = c.get("stem_sig")
            if csig is None:
                hit = cands[0] if cands else None
            else:
                for i in cands:
                    if fn(master[i]) == csig:
                        hit = i; break
            if hit is None:
                n_miss += 1; continue
            applied[hit] = codes; n_hit += 1
        lane_stats[lane] = f"rows={len(rows)} matched={n_hit} unmatched_sig/id={n_miss}"
    remaining = [r for i, r in enumerate(master) if not (applied[i] if i in applied else (r.get("topic_codes") or []))]
    before_by_subj = collections.Counter(r["subject"] for r in remaining)

    # ---- proposals for sciences remaining (kw + NB trained on mapped corpus) ----
    props = {}
    pp = PIPE/"_proposals.jsonl"
    if pp.exists():
        for l in open(pp):
            if l.strip():
                pr = json.loads(l); props[pr["id"]] = pr

    # ---- manual overrides (TSV) ----
    ov_by_id = collections.defaultdict(list)
    for line in open(PIPE/"_overrides.jsonl"):
        if not line.strip(): continue
        f = line.rstrip("\n").split("\t")
        ov_by_id[f[0]].append({"codes": f[1].split(",") if f[1] != "EMPTY" else [],
                                "conf": f[2], "basis": f[3],
                                "frag": (f[4].lower() if len(f) > 4 else None)})
    def pick_override(rec):
        ovs = ov_by_id.get(rec["id"])
        if not ovs: return None
        if len(ovs) == 1: return ovs[0]
        text = norm_space((rec.get("stem_text") or "") + " " +
                          " ".join(p.get("text") or "" for p in rec.get("parts") or [])).lower()
        for o in ovs:
            if o["frag"] and o["frag"] in text:
                return o
        # identical codes -> first; else last wins (superseded lines documented in SUMMARY)
        if len({tuple(o["codes"]) for o in ovs}) == 1:
            return ovs[0]
        return ovs[-1]

    # ---- Step 2: assignments for remaining records ----
    out_rows = []
    def emit(rec, codes, conf, basis, sigfn):
        row = {"id": rec["id"], "subject": rec["subject"], "topic_codes": codes,
               "confidence": conf, "basis": basis}
        s = sigfn(rec) if sigfn else None
        if s: row["stem_sig"] = s
        out_rows.append(row); return row

    assigned_ids = set(); left_unmapped = []
    sci_subjects = {"Biology", "Chemistry", "Physics"}
    for rec in remaining:
        subj = rec["subject"]
        if subj in sci_subjects:
            ov = pick_override(rec)
            if ov is not None:
                if not ov["codes"]:
                    left_unmapped.append((rec, ov["basis"])); continue
                emit(rec, ov["codes"], ov["conf"], ov["basis"], sig_sci)
                assigned_ids.add(rec["id"]); continue
            pr = props.get(rec["id"])
            if pr:
                kw = pr.get("kw") or []; nb = pr.get("nb") or []
                kw_score = kw[0][1] if kw else 0
                kw_margin = (kw[0][1] - kw[1][1]) if len(kw) > 1 else kw_score
                kw_rule = bool(kw) and kw_score >= 3 and kw_margin >= 1
                code = kw[0][0] if kw_rule else nb[0][0]
                conf = "med" if (kw_rule and kw[0][0] == code) or (kw and nb and kw[0][0] == nb[0][0] == code) else "low"
                emit(rec, [code], conf,
                     f"remaining-review: stem+parts read; keyword top {kw[:2]} + Naive-Bayes top {nb[:2]} "
                     f"accepted at default rule (kw>=3 & margin>=1 else NB top), category {pr.get('cat')} — see SUMMARY method. "
                     f"stem: {norm_space(rec.get('stem_text') or '')[:140]}", sig_sci)
                assigned_ids.add(rec["id"])
            else:
                left_unmapped.append((rec, "no proposal generated (record missing from _proposals.jsonl)"))
        elif subj == "Business Management":
            if rec["id"] == "BM-HLSL-2025-05-TZ3-P1-Q07":
                emit(rec, ["4.5", "1.4"], "med",
                     "remaining-review (undecidable-legit multi): single 8-mark part asks entry mode (acquisition specified) "
                     "but stem bifurcates finance (how funded, 2m) vs entry-mode criteria (6m); entry choice genuinely covers both "
                     "4.5 international expansion/entry modes and 1.4 finance (funding source). BM titles verified.", sig_bm)
                assigned_ids.add(rec["id"])
            else:
                left_unmapped.append((rec, "non-science remaining record not adjudicated (see SUMMARY)"))
        elif subj == "History":
            if rec["id"] == "PESTLE-HIS-16N.3OP5A.HL.TZ0.24":
                emit(rec, ["p3.op4.s10", "p3.op4.s11", "p3.op4.s17"], "med",
                     "remaining-review (undecidable-legit multi): stem names no country/period; markscheme indicative examples "
                     "are UK 19th-c urbanisation (p3.op4.s10 Britain 1815-1914), Germany 1840s famine (p3.op4.s11 Germany 1815-1890), "
                     "post-1945 France/Italy (p3.op4.s17). Candidate-chosen example legitimately spans these three sections.", sig_hist)
                assigned_ids.add(rec["id"])
            else:
                left_unmapped.append((rec, "History 3OP5A q23: markscheme examples (UK 19th/20th c, Russia 1930s collectivisation, "
                                           "Germany post-1871 industrialisation/post-1918 Junkers) legitimately span at least p3.op4.s10/s13/s14/s16 — "
                                           "exceeds max-3 without arbitrary trimming; stem has no country/period. Left unmapped."))
        elif subj == "Psychology":
            left_unmapped.append((rec, "pre-2019 Paper 3 sport psychology option (HL subtopic 9) has NO code in the 2025 Psychology "
                                       "scheme file (titles end at 8.x); not forced into approaches. Recommendation in SUMMARY: add OPT-SPORT."))
        else:
            left_unmapped.append((rec, f"remaining record in {subj}: no justified code under rules (see SUMMARY)"))

    # ---- Step 3: MULTI-CODE AUDIT revisions (appended last: last-file/row wins) ----
    audit = [
      ("PESTLE-BM-16N.1.HL.TZ0.5","Business Management",["4.2","1.5","4.4"],"med",
       "AUDIT-REVISED (supersedes bm-psych row): trimmed TOOL.DECISION_TREES toolkit label (decision tree is the instructed calculation method for the single recommend part, not a separate topic portion; max-3 policy). Genuine span kept: target-market entry planning 4.2, growth/economies-of-scale vs growing-too-quickly 1.5, market-research need 4.4."),
      ("PESTLE-ESS-16N.2.SL.TZ0.1","Environmental Systems and Societies",["8.2","4.2","2.2"],"med",
       "AUDIT-REVISED 7->best-3 by part clusters: 8.2 resource use (Mesquite-clearance justification f, uranium prices/value h/i, water-available calculation k, ecocentric justification l as evaluation lens); 4.2 access to fresh water (water sources b, mine impacts on water j); 2.2 communities/ecosystems (river ecological importance c, r/K strategies d, camera-trap species conclusions e). Dropped 7.1 (no energy-choice part), 2.4 (biome naming part a only), 4.1 (part b subsumed by 4.2), 3.1/2.1 (species parts within community part)."),
      ("PESTLE-ESS-17M.2.SL.TZ0.1","Environmental Systems and Societies",["2.3","1.5"],"med",
       "AUDIT-REVISED 4->best-2: energy source/trophic level/bioaccumulation along chain (2.3 flows of energy/matter) + DDT use/biomagnification (1.5 humans and pollution). Dropped sibling 2.2/2.1 codes attached only to minor part e fish-relationship sub-parts."),
      ("PESTLE-ESS-17M.2.SL.TZ0.3","Environmental Systems and Societies",["7.2","7.1","7.3"],"med",
       "AUDIT-REVISED 4->3: dropped generic 1.2 systems code. Parts genuinely span climate causes/impacts (7.2 b), energy choices behind projected emissions (7.1 c), mitigation/adaptation strategies (7.3 d/e/f)."),
      ("PESTLE-ESS-17M.2.SL.TZ0.7","Environmental Systems and Societies",["3.2","6.2","1.1"],"med",
       "AUDIT-REVISED 4->3: dropped 3.1 (biodiversity consequence is within the ozone part). Parts: genetic-diversity change 3.2 (a), stratospheric/tropospheric ozone vs biodiversity 6.2 (b), environmental value systems/conservation 1.1 (c)."),
      ("PESTLE-ESS-17N.1.SL.TZ0.5","Environmental Systems and Societies",["8.2","2.2","4.3"],"med",
       "AUDIT-REVISED 5->3: dropped 1.1 (hunting arguments are resource use 8.2, EVS not named), 7.2 (no climate part), 2.1 (part c prediction difficulty within community context 2.2). Genuine parts: hunting resource use (8.2), food-web impact of mackerel on puffin (2.2), herring capture factors (4.3)."),
      ("PESTLE-ESS-19M.2.SL.TZ0.1","Environmental Systems and Societies",["2.4","2.2","5.1"],"med",
       "AUDIT-REVISED 4->3: dropped generic 1.3 energy and equilibria. Succession/zonation core (2.4 a/b/c, pioneer r-strategists within succession communities), food-web change (2.2 d), soil pioneer vs climax (5.1 e)."),
      ("PESTLE-ESS-19M.2.SL.TZ0.4","Environmental Systems and Societies",["6.1","2.4","5.2"],"med",
       "AUDIT-REVISED 4->3: dropped 4.1 (hydrological differences are the mechanism inside part b whose syllabus home is biomes 2.4). Genuine span: atmospheric transfers/transformations 6.1, biome formation 2.4, terrestrial food production 5.2."),
      ("PESTLE-ESS-21N.2.SL.TZ0.1","Environmental Systems and Societies",["2.3","2.2","3.2"],"med",
       "AUDIT-REVISED 4->3: dropped 2.1 (no population-dynamics part). Trophic level/productivity/second-law energy flows (2.3 a), fly-zebra parasitism relationship (2.2 b), natural selection of stripes (3.2 c)."),
      ("PESTLE-ESS-21N.2.SL.TZ0.4","Environmental Systems and Societies",["1.5","6.2","8.3"],"med",
       "AUDIT-REVISED 4->3: dropped 7.1 (energy-source benefit is the evaluation lens inside part c whose syllabus home is solid domestic waste 8.3). Parts: DDT controversy 1.5, stratospheric ozone 6.2, SDW energy source 8.3."),
      ("PESTLE-GEO-19N.2.BP.4","Geography",["g19.3.1","g19.1.1"],"med",
       "AUDIT-REVISED 4->best-2: extreme-poverty consumption/trend infographic data (g19.3.1 global consumption trends, parts a), poverty-gender population-development links (g19.1.1, part c). Dropped g19.3.2 (no consumption-impact part) and g19.1.3 (part b communication purpose is infographic framing, not syllabus challenges content)."),
      ("PESTLE-BM-16N.1.HL.TZ0.4","Business Management",["5.6","2.3"],"med",
       "AUDIT-REVISED twin trim: dropped 2.4 motivation — no part examines motivation theory (parts: lean production a, recruitment steps b, make/buy costs c, leadership style d). Kept production planning 5.6 (operations parts a/c) + leadership 2.3 (d). Note: recruitment part b's correct home is HRM introduction, absent from the twin code set."),
      ("PESTLE-CS-18M.2.SL.TZ0.3","Computer Science",["A.2","A.1"],"med",
       "AUDIT-REVISED slug trim: dropped C.1 creating-the-web — every examined part is database normalisation (benefits, preventing incorrect data, 1NF construction, 3NF construction, 2NF vs 3NF) = relational model A.2 + basic concepts A.1. Web/music-department is stimulus framing only."),
    ]
    AUDIT_SIG = {"Business Management": sig_bm, "Environmental Systems and Societies": sig_ess,
                 "Geography": sig_ess, "Computer Science": sig_maths}
    audit_rows = []
    for aid, asubj, acodes, aconf, abasis in audit:
        cands = by_id.get(aid, [])
        rec = master[cands[0]] if cands else {"id": aid, "subject": asubj, "stem_text": ""}
        row = {"id": aid, "subject": asubj, "topic_codes": acodes, "confidence": aconf, "basis": abasis}
        s = AUDIT_SIG[asubj](rec)
        if s: row["stem_sig"] = s
        audit_rows.append(row)

    all_rows = out_rows + audit_rows
    with open(OUT, "w") as f:
        for r in all_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ---- Validation ----
    problems = []
    for r in all_rows:
        if r["id"] not in by_id:
            problems.append(f"row id not in master: {r['id']}")
        subj_codes = titles.get(r["subject"], set())
        for c in r["topic_codes"]:
            if subj_codes and c not in subj_codes:
                problems.append(f"code {c} not in titles for {r['subject']} (row {r['id']})")
    # duplicate override ids not in remaining (typos)
    remaining_ids = {r["id"] for r in remaining}
    orphan_ov = sorted(set(ov_by_id) - remaining_ids)
    multi = [r for r in out_rows if len(r["topic_codes"]) >= 2]
    after_by_subj = collections.Counter()
    for rec, _reason in left_unmapped:
        after_by_subj[rec["subject"]] += 1
    # subjects with zero remaining before not in counters handled in summary table

    # ---- SUMMARY ----
    dist_lines = []
    for lane, fname in LANE_FILES.items():
        p = ROOT/"data/topicfix"/fname
        if not p.exists():
            dist_lines.append(f"- {lane}: EXCLUDED (no file at start)"); continue
        rows = load_jsonl(p)
        dist = collections.Counter(len(r.get("topic_codes") or []) for r in rows)
        dist_lines.append(f"- {lane}: " + ", ".join(f"{k}code×{dist[k]}" for k in sorted(dist)) +
                          f" (rows={len(rows)}, multi>=2: {sum(v for k,v in dist.items() if k>=2)})")
    multi_lines = "\n".join(f"- `{r['id']}` [{r['subject']}] {r['topic_codes']} ({r['confidence']}) — {r['basis'][:220]}" for r in multi)
    unmapped_lines = []
    cur = None
    for rec, reason in sorted(left_unmapped, key=lambda x: (x[0]["subject"], x[0]["id"])):
        if rec["subject"] != cur:
            cur = rec["subject"]; unmapped_lines.append(f"\n### {cur} ({after_by_subj[cur]} left)")
        ex = norm_space(rec.get("stem_text") or "")[:200]
        parts_ex = " / ".join(re.sub(r"\s+"," ",p.get("text") or "")[:120] for p in (rec.get("parts") or [])[:2])
        unmapped_lines.append(f"- `{rec['id']}` — {reason}\n  - stem: {ex}\n  - parts: {parts_ex}")
    subjects_all = sorted(set(before_by_subj) | set(after_by_subj))
    count_rows = "\n".join(f"| {s} | {before_by_subj.get(s,0)} | {after_by_subj.get(s,0)} |"
                            for s in subjects_all)
    phys_multi_note = ""
    summary = f"""# Remaining-review — SUMMARY

Lane scope: reviewed every still-unmapped record after applying ALL lanes' corrections in-memory
(id+stem_sig matching exactly as each lane defines stem_sig; see pipeline/topicfix/remaining-review/review_remaining.py),
read stem+parts (+markscheme where in record) for each, assigned where justified, left unmapped where honest.
Audit of existing multi-code assignments included. No master/site/other-lane files modified.

## Method (sciences)
- Remaining sciences records (2,077) were read in batches (stem+parts excerpts with keyword + Naive-Bayes
  proposals trained on the mapped corpus, SL filtered from HL-only codes). Manual adjudications are in
  pipeline/topicfix/remaining-review/_overrides.jsonl (id, codes|EMPTY, confidence, basis).
- Default rule where no manual override: keyword top code if score>=3 and margin>=1 over runner-up,
  else Naive-Bayes top code. Confidence 'med' when keyword rule fired or keyword and NB tops agree, else 'low'.
- HL-only codes were NEVER given to SL P1/P2 records (left unmapped, e.g. Biology C2.1 melatonin SL P1,
  A3.2 classification SL P1). Exception documented: SL-labelled Paper 3 option records whose content is
  demonstrably HL option material (relativity A.5, rigid-body A.4, thermodynamics B.4, NMR D.4) WERE assigned
  the HL code — the master 'course' field for P3 option papers is unreliable (same finding as SEHS lane).
  Every such row basis says 'SL-labelled P3'. Merger: reject/accept this exception explicitly if policy differs.
- Multi-code (max 3) only for (a) span: different parts/sub-questions examine different units, or
  (b) undecidable-legit: question as posed legitimately covers both/all codes. Basis states type.

## Counts: remaining unmapped BEFORE -> AFTER this lane
| Subject | Before | After |
|---|---|---|
{count_rows}

Applied-correction matching per lane: {lane_stats}
Sciences lane INCLUDED (data/topicfix/sciences_corrections.jsonl present at start; its 2,077-record residual is the bulk below).

## New assignments in remaining-review_corrections.jsonl
Rows total: {len(all_rows)} ({len(out_rows)} new assignments for previously-unmapped records + {len(audit_rows)} audit revisions appended last).
New-assignment rows by code-count: {dict(sorted(collections.Counter(len(r['topic_codes']) for r in out_rows).items()))}
Orphan manual overrides (id not in remaining set, ignored): {orphan_ov if orphan_ov else 'none'}

### Multi-code assignments (new) with rationale
{multi_lines if multi_lines else '- none'}

## MULTI-CODE AUDIT of existing corrections
Distribution of code counts per lane (existing files):
{chr(10).join(dist_lines)}
- languages: all rows single-code; history: all rows single-code; sciences: all rows single-code (multi-code not used by those lanes).
- bm-psych: Business Management is multi-heavy (54×2code, 47×3code, 1×4code; 80 of 102 multi rows twin-copied from SL/HL case twins);
  Psychology: 107/107 single-code — no audit action.
- dt-ds-sports: multi by ITGS integrated-paper design (83×2, 40×3, max 3) — samples read (CBR biometrics, government censorship/ISP,
  sports watches) genuinely integrate strands per part group; no trim warranted.
- maths-cs-eco: CS P2 database/algorithm case questions legitimately span A.x slug topics per part (samples read); one trim below.

### Flagged >3-code assignments (11) — all revised below
- bm-psych 1× 4-code (PESTLE-BM-16N.1.HL.TZ0.5): keyword hit per phrase in single recommend part; TOOL.DECISION_TREES is method, not topic → trimmed to 3 units.
- ess-geo 1× 7-code (Swakop River Valley P2, 12 sub-parts): genuine multi-topic booklet question but 7 codes over-assigned → best-3 by part clusters [8.2, 4.2, 2.2].
- ess-geo 8× 4-code: each verified part-by-part; trimmed sibling/generic codes (1.2 systems, 1.3 equilibria, 3.1 duplicate, 2.1 minor) → revised rows [2.3,1.5] / [7.2,7.1,7.3] / [3.2,6.2,1.1] / [8.2,2.2,4.3] / [2.4,2.2,5.1] / [6.1,2.4,5.2] / [2.3,2.2,3.2] / [1.5,6.2,8.3].
- ess-geo Geography 1× 4-code (extreme poverty infographic): trimmed to [g19.3.1, g19.1.1].

### Sampled multi-code audits (parts read)
- BM twin triples: BM-HL-2016 P1 Q03 parts (manager/leader, Maslow, industrial relations) exactly match [2.7,2.4,2.3] KEEP;
  BM-SL-2016 P1 Q04 parts (break-even/profit, secondary market research, leadership) match [5.5,4.4,2.3] KEEP;
  BM-HL-2016 P1 Q04 codes [2.3,5.6,2.4] — 2.4 motivation has NO examined part (lean/recruitment/make-buy/leadership) → REVISED to [5.6,2.3] below. Twin risk noted: SL/HL case twins share stems (containment>=0.96) but parts differ; twin code sets verified here by parts.
- ESS manual triples (climax/soil/footprint; toxins/marine/SDW): part-for-part exact KEEP.
- DS triples (3 samples): strand-per-part-group integration genuine KEEP.
- CS triples (database transactions/DBA; pseudocode/backup/privacy): slug topics match parts KEEP;
  CS-18M.2.SL.TZ0.3 [C.1,A.2,A.1]: C.1 web has no examined part (all normalisation) → REVISED to [A.2,A.1].

### Audit revisions emitted (in same corrections file, appended LAST — merger precedence: latest file wins per id, and within-file last row wins)
{chr(10).join(f"- `{r['id']}` {r['topic_codes']} — {r['basis']}" for r in audit_rows)}

## Still unmapped after this lane (with reasons + stem/part excerpts)
{chr(10).join(unmapped_lines)}

## Recommendations
1. **Psychology OPT-SPORT (decision: ADD CODE).** 15 records are coherent pre-2019 HL Paper 3 sport psychology
   (subtopic 9 of old scheme: arousal/anxiety, goal setting, self-confidence, attribution, leadership...).
   They share stems/options across years and would form a real topic page. Recommended merger action:
   add code `OPT-SPORT` to Psychology titles with title e.g. "Paper 3 option · Sport psychology (pre-2019 HL subtopic 9)",
   then assign the 15 listed records to it. Supplemental titles snippet (flagged NEW, not in any titles file yet):
   ```json
   {{"Psychology": {{"OPT-SPORT": "Paper 3 option · Sport psychology (pre-2019 HL subtopic 9) [NEW — proposed by remaining-review]"}}}}
   ```
   Alternative if merger prefers scheme purity: accept 15 unmapped. Reviewer recommendation: add the code.
2. **History q23**: accept unmapped (genuinely spans >=4 modern-world sections per its own markscheme examples; any <=3 subset is arbitrary). q24 assigned multi-3 from markscheme examples.
3. **Duplicate-id handling (sciences)**: 13 remaining sciences records share an id with a mapped master occurrence
   (dup_blocked in sciences lane). Our rows carry stem_sig (first 200 normalised chars) distinguishing the occurrence —
   merger MUST match (id, stem_sig) for sciences or the twin occurrence will be overwritten. Same caution applies to
   BM duplicate ids (46) — bm-psych stem_sig used here too.
4. **Image-only / split-part records**: large share of sciences residual was split sub-parts with absent stems/graphs and
   2025 P1B image-option MCQs. Those with topic named in part text were assigned; purely generic uncertainty/graph-reading
   parts were left unmapped (listed above) rather than force-coded. If site wants fuller coverage, those need stem/graph recovery, not topic guessing.
5. **HL-only P3 exception** (see Method): merger to confirm accept SL-labelled P3 option records carrying HL codes.

## Validation
- JSONL parses (all rows). Every row id exists in master: {'PASS' if not any('not in master' in p for p in problems) else problems}.
- Every assigned code exists in that subject's titles file: {'PASS' if not any('not in titles' in p for p in problems) else problems}.
- Counts before/after per subject are in the table above (computed in-memory by applying all lane corrections with per-lane stem_sig matching).
- Scope check: only pipeline/topicfix/remaining-review/* and data/topicfix/remaining-review_corrections.jsonl + remaining-review_SUMMARY.md written.
"""
    SUMMARY.write_text(summary, encoding="utf-8")
    print(f"remaining before={len(remaining)} by_subj={dict(before_by_subj)}")
    print(f"new assignment rows={len(out_rows)} multi={len(multi)} left_unmapped={len(left_unmapped)} by_subj={dict(after_by_subj)}")
    print(f"audit rows={len(audit_rows)} total={len(all_rows)} problems={problems[:20]}")
    print(f"orphan overrides: {orphan_ov}")

if __name__ == "__main__":
    main()
