#!/usr/bin/env python3
"""STEP 2: dedupe ALL mapping lanes into one canonical master bank.

Inputs : data/mapping/{economics,economics-old,eco-bm-psych,maths,sciences,
         languages,qb6,revisionhub,pestle,predicted-economics,predicted-stem,
         predicted-humlang}/questions.jsonl
Drops  : eco-bm-psych records carrying `superseded_by` (44 Economics records
         superseded by the economics lane) — listed in the log/summary.
Outputs: data/master/questions.jsonl  (canonical record = a SCHEMA record from
         the winning source, plus `sources` for EVERY grouped record,
         `canonical_source`, `canonical_lane`, `dup_group_size`, `eras_seen`,
         and `type="predicted"` when the canonical source is predicted)
         data/master/SUMMARY.md, data/master/build_stats.json,
         data/master/dropped_eco_bm_psych_superseded.jsonl

Canonical priority (tier, lower wins):
  1 IB past paper, current-era guide        4 RevisionHub
  2 official QB6                            5 Pestle
  3 IB past paper, old-era guide            6 predicted (never canonical over
                                              a tier 1-5 record; predicted-only
                                              groups stay type=predicted)
Current-era set = latest guide per subject (syllabus-map/): maths-2021,
sci-2025, eco-2022, bm-2024, psy-2027, eng-2026, lang2020. Everything else
past-paper is old-era tier 3. Within a tier: completeness wins
(parts with markscheme text, then parts, then assets, then stem length);
ties break by (lane, id) ascending — fully deterministic on rerun.

Dedup keys (union-find):
  (a) stem-hash: sha256(normalized stem + first part labels), normalized =
      lowercase, punctuation->space, whitespace collapsed, numbers KEPT.
      Subject-group is part of the key (guard vs cross-subject generic stems).
      Applied only when the normalized stem has >=5 tokens.
  (a2) combined token-set hash (adaptation, needed because the economics,
      QB6 and predicted-economics lanes put the question text in `parts`
      with an empty stem, and RevisionHub embeds part text in the stem):
      sha256 of the sorted token SET of stem+parts texts (>=20 tokens;
      below that, degraded/diagram-only extractions tokenize to generic
      sets that collide across different questions).
  (b) provenance key (subject-group, session, tz, paper, q_no), only when
      session matches YYYY-MM and paper/q_no are present. Missing tz stays
      "" (NOT assumed TZ0) so a record with unknown tz cannot falsely merge
      with a TZ record on session/paper/q_no alone. Paper/q_no normalized
      (P1->1, 01->1). Predicted sessions (predicted-M26 etc.) never key.
      DEVIATION (verified by spot-check): the normalized COURSE is also in
      the key. Without it, SL and HL papers of the same session/tz/paper
      chain-merge different questions that merely share a q_no (e.g. maths
      2023-11 TZ2 P1 Q2 is a functions question on SL and a probability
      question on HL). Same-course cross-lane matches (the intended use)
      are unaffected; shared-paper HLSL records still merge via (a)/(a2).
      GUARD (verified by spot-check): a provenance union is only made when
      the two records' combined token sets are content-compatible
      (Jaccard >=0.5, or either side has <5 tokens to contradict). Without
      it, mislabeled lane-internal variants chain-merge different questions
      (e.g. a QB6 Kc-equilibrium record carrying an SL-Q22 id bridged the
      HL-Q18 Kc cluster to the genuine SL-Q22 redox cluster). Under-merging
      a degraded cross-lane pair is the accepted cost; keys (a)/(a2) may
      still catch it.
  (a) short-stem guard: stems under 20 tokens (e.g. Pestle History topic
      headers shared by many distinct essay questions) also hash the first
      part's TEXT, so questions sharing a header but not a task stay apart.
Near-duplicates (token Jaccard >=0.8) are NOT merged; they are counted under
a rare-token blocking scheme (see SUMMARY) for reporting only.
All stats tables order Economics first, then subjects/lanes alphabetically.
"""
import hashlib, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAPPING = ROOT / "data" / "mapping"
OUT = ROOT / "data" / "master"

PAST_LANES = ["economics", "economics-old", "eco-bm-psych", "maths", "sciences", "languages"]
LANES = PAST_LANES + ["qb6", "revisionhub", "pestle",
                      "predicted-economics", "predicted-stem", "predicted-humlang"]
PREDICTED = {"predicted-economics", "predicted-stem", "predicted-humlang"}
PROV_TYPE = {**{l: "IB past paper" for l in PAST_LANES},
             "qb6": "official IB Questionbank (QB6)", "revisionhub": "RevisionHub",
             "pestle": "Pestle", **{l: "predicted" for l in PREDICTED}}
CURRENT_ERAS = {"maths-2021", "sci-2025", "eco-2022", "bm-2024", "psy-2027", "eng-2026", "lang2020"}
# output/stat ordering: economics-related lanes first, then spec order, then alpha
LANE_ORDER = ["economics", "economics-old", "eco-bm-psych", "predicted-economics",
              "maths", "sciences", "languages", "qb6", "revisionhub", "pestle",
              "predicted-stem", "predicted-humlang"]
SUBJECT_ALIAS = {  # subject_key -> display group (merges lane naming variants)
    "english a lang lit": "English A: Language & Literature",
    "english a language literature": "English A: Language & Literature",
    "english a lang and lit": "English A: Language & Literature",
    "english a language and literature": "English A: Language & Literature",
    "english a literature": "English A: Literature",
    "english a lit": "English A: Literature",
}


def subject_key(subject):
    s = re.sub(r"[^\w]+", " ", str(subject or "").lower()).strip()
    s = re.sub(r"\s+", " ", s)
    return s


def subject_group(subject):
    k = subject_key(subject)
    if k in SUBJECT_ALIAS:
        return SUBJECT_ALIAS[k]
    return str(subject or "").strip()


def tier_of(lane, era):
    if lane in PREDICTED:
        return 6
    if lane == "qb6":
        return 2
    if lane == "revisionhub":
        return 4
    if lane == "pestle":
        return 5
    return 1 if era in CURRENT_ERAS else 3


def norm_tokens(text):
    text = re.sub(r"[\uf000-\uf8ff]", " ", str(text or ""))
    text = re.sub(r"[^\w]+", " ", text.lower(), flags=re.UNICODE)
    return text.split()


def completeness(r):
    ms = r.get("markscheme") or {}
    ms_parts = ms.get("parts") if isinstance(ms, dict) else {}
    ms_n = sum(1 for v in (ms_parts or {}).values() if v and str(v).strip())
    parts = r.get("parts") or []
    parts_n = sum(1 for p in parts if isinstance(p, dict) and str(p.get("text") or "").strip())
    assets_n = len(r.get("assets") or [])
    return 1000 * ms_n + 10 * assets_n + parts_n + min(len(str(r.get("stem_text") or "")), 5000) / 10000.0


def paper_norm(p):
    p = re.sub(r"\s+", "", str(p or "")).upper()
    return p[1:] if re.match(r"^P\d", p) else p


def qno_norm(q):
    q = re.sub(r"\s+", "", str(q or "")).upper()
    q = q[1:] if q.startswith("Q") and len(q) > 1 else q
    return str(int(q)) if q.isdigit() else q


def course_norm(course):
    s = str(course or "").upper()
    if "HL" in s and "SL" in s:
        return "HLSL"
    if "HL" in s:
        return "HL"
    if "SL" in s:
        return "SL"
    if "AB INITIO" in s:
        return "ABINITIO"
    return re.sub(r"[^\w]+", "", s)


def tz_norm(tz):
    t = re.sub(r"\s+", "", str(tz or "")).upper()
    if t.isdigit():
        return "TZ" + t
    return t


def source_entry(w):
    r = w["rec"]
    return {"lane": w["lane"], "id": r.get("id"), "provenance_type": PROV_TYPE[w["lane"]],
            "era": r.get("era"), "subject": r.get("subject"), "course": r.get("course"),
            "session": r.get("session"), "tz": r.get("tz"), "paper": r.get("paper"),
            "q_no": r.get("q_no")}


class DSU:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def sort_subjects(subjects):
    return ["Economics"] + sorted(s for s in subjects if s != "Economics") if "Economics" in subjects else sorted(subjects)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    wrapped, dropped, input_counts = [], [], Counter()
    for lane in LANES:
        path = MAPPING / lane / "questions.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            input_counts[lane] += 1
            if lane == "eco-bm-psych" and r.get("superseded_by"):
                dropped.append({"id": r.get("id"), "lane": lane,
                                "superseded_by": r.get("superseded_by"),
                                "subject": r.get("subject"), "era": r.get("era")})
                continue
            wrapped.append({"lane": lane, "rec": r,
                            "tier": tier_of(lane, r.get("era")),
                            "score": completeness(r),
                            "skey": subject_key(r.get("subject"))})
    n = len(wrapped)
    dsu = DSU(n)
    key_first = {}
    prov_groups = {}

    def union_by(key, i):
        if key in key_first:
            dsu.union(key_first[key], i)
        else:
            key_first[key] = i

    toksets = []
    for i, w in enumerate(wrapped):
        r = w["rec"]
        stem_toks = norm_tokens(r.get("stem_text"))
        parts = [p for p in (r.get("parts") or []) if isinstance(p, dict)]
        if len(stem_toks) >= 5:
            labels = ",".join(re.sub(r"[^\w]+", "", str(p.get("label") or "").lower())
                              for p in parts[:2])
            extra = ""
            if len(stem_toks) < 20 and parts:
                extra = "|" + " ".join(norm_tokens(parts[0].get("text"))[:20])
            h = hashlib.sha256((" ".join(stem_toks) + "|" + labels + extra).encode()).hexdigest()
            union_by(("stem", w["skey"], h), i)
        all_toks = set(stem_toks)
        for p in parts:
            all_toks.update(norm_tokens(p.get("text")))
        toksets.append(all_toks)
        if len(all_toks) >= 20:
            h = hashlib.sha256(" ".join(sorted(all_toks)).encode()).hexdigest()
            union_by(("tokset", w["skey"], h), i)
        sess = str(r.get("session") or "").strip()
        if re.fullmatch(r"\d{4}-\d{2}", sess) and str(r.get("paper") or "").strip() \
                and str(r.get("q_no") or "").strip():
            pkey = ("prov", w["skey"], sess, tz_norm(r.get("tz")),
                    paper_norm(r.get("paper")), qno_norm(r.get("q_no")),
                    course_norm(r.get("course")))
            for prev_i in prov_groups.get(pkey, []):
                a, b = all_toks, toksets[prev_i]
                jac = (len(a & b) / len(a | b)) if (a and b) else 0.0
                if jac >= 0.5 or min(len(a), len(b)) < 5:
                    dsu.union(prev_i, i)
                    break
            prov_groups.setdefault(pkey, []).append(i)

    # near-duplicate Jaccard count (report only, rare-token blocking)
    df = Counter()
    for ts in toksets:
        df.update(ts)
    index = defaultdict(list)
    for i, ts in enumerate(tokset_sets(toksets)):
        for t in ts:
            if 2 <= df[t] <= 30:
                index[t].append(i)
    near_pairs, checked = 0, 0
    seen_pairs = set()
    for i in range(n):
        cand = set()
        for t in toksets[i]:
            if 2 <= df[t] <= 30:
                cand.update(index[t])
        cand.discard(i)
        for j in sorted(cand):
            if j <= i or (i, j) in seen_pairs:
                continue
            seen_pairs.add((i, j))
            if w_skey(wrapped, i) != w_skey(wrapped, j):
                continue
            checked += 1
            a, b = toksets[i], toksets[j]
            if not a or not b:
                continue
            jac = len(a & b) / len(a | b)
            if 0.8 <= jac < 1.0 and dsu.find(i) != dsu.find(j):
                near_pairs += 1

    groups = defaultdict(list)
    for i in range(n):
        groups[dsu.find(i)].append(i)

    masters = []
    for root_idx, members in groups.items():
        canon_i = min(members, key=lambda i: (wrapped[i]["tier"], -wrapped[i]["score"],
                                              wrapped[i]["lane"], str(wrapped[i]["rec"].get("id"))))
        canon = wrapped[canon_i]
        rec = json.loads(json.dumps(canon["rec"], ensure_ascii=False))  # deep copy via json
        ordered = sorted(members, key=lambda i: (wrapped[i]["tier"], wrapped[i]["lane"],
                                                 str(wrapped[i]["rec"].get("id"))))
        rec["sources"] = [source_entry(wrapped[i]) for i in ordered]
        rec["canonical_source"] = source_entry(canon)
        rec["canonical_lane"] = canon["lane"]
        rec["dup_group_size"] = len(members)
        rec["eras_seen"] = sorted({str(wrapped[i]["rec"].get("era")) for i in members
                                   if wrapped[i]["rec"].get("era")})
        if canon["lane"] in PREDICTED:
            rec["type"] = "predicted"
        masters.append((canon, rec, members))

    def master_sort_key(item):
        canon = item[0]
        r = item[1]
        grp = subject_group(r.get("subject"))
        q = qno_norm(r.get("q_no"))
        qk = (0, int(q), "") if q.isdigit() else (1, 0, q)
        return (0 if grp == "Economics" else 1, grp, str(r.get("session") or ""),
                paper_norm(r.get("paper")), qk, canon["lane"], str(r.get("id")))

    masters.sort(key=master_sort_key)
    out_path = OUT / "questions.jsonl"
    with open(out_path, "w", encoding="utf-8") as fh:
        for _, rec, _ in masters:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # ---- stats ----
    canon_lane_c = Counter(c["lane"] for c, _, _ in masters)
    subj_src_era = Counter()
    for canon, rec, _ in masters:
        subj_src_era[(subject_group(rec.get("subject")), canon["lane"], str(rec.get("era")))] += 1
    lane_pair = Counter()
    multi = 0
    for _, _, members in masters:
        if len(members) > 1:
            multi += 1
            lanes_in = sorted({wrapped[i]["lane"] for i in members})
            for a_i in range(len(lanes_in)):
                for b_i in range(a_i, len(lanes_in)):
                    lane_pair[(lanes_in[a_i], lanes_in[b_i])] += 1
    pred_only = sum(1 for c, _, m in masters if all(wrapped[i]["lane"] in PREDICTED for i in m))
    pred_canon = sum(1 for c, _, _ in masters if c["lane"] in PREDICTED)
    unmapped = [r for _, r, _ in masters if not (r.get("topic_codes") or [])]
    null_era = [r for _, r, _ in masters if not r.get("era")]
    asset_recs = [r for _, r, _ in masters if r.get("assets")]
    asset_total = sum(len(r.get("assets") or []) for _, r, _ in masters)
    missing_assets = set()
    for _, r, _ in masters:
        for a in (r.get("assets") or []):
            if isinstance(a, dict) and a.get("file"):
                if not (ROOT / a["file"]).exists():
                    missing_assets.add(a["file"])
    size_dist = Counter(len(m) for _, _, m in masters)
    largest = sorted(masters, key=lambda x: -len(x[2]))[:10]

    stats = {"input_records_total": sum(input_counts.values()), "inputs_by_lane": dict(input_counts),
             "dropped_superseded_eco_bm_psych": len(dropped),
             "records_after_drop": n, "unique_master": len(masters),
             "multi_record_groups": multi, "group_size_distribution": dict(sorted(size_dist.items())),
             "canonical_by_lane": dict(canon_lane_c), "predicted_only_groups": pred_only,
             "predicted_canonical": pred_canon, "unmapped_topic_master": len(unmapped),
             "null_era_master": len(null_era),
             "null_era_by_canonical_lane": dict(Counter(r["canonical_lane"] for r in null_era)),
             "master_records_with_assets": len(asset_recs), "asset_entries_total": asset_total,
             "missing_asset_files_unique": len(missing_assets),
             "near_dup_pairs_jaccard_0.8_to_lt1_unmerged": near_pairs,
             "near_dup_candidate_pairs_checked": checked,
             "lane_pair_groups": {f"{a}|{b}": v for (a, b), v in sorted(lane_pair.items())}}
    (OUT / "build_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    (OUT / "dropped_eco_bm_psych_superseded.jsonl").write_text(
        "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in sorted(dropped, key=lambda d: str(d["id"]))), encoding="utf-8")

    lines = []
    lines.append("# Master bank — build summary\n")
    lines.append("Canonical dedupe of ALL mapping lanes into `data/master/questions.jsonl` "
                 "(builder: `pipeline/master/build_master.py`, deterministic on rerun). "
                 "Economics first in every table.\n")
    lines.append("## Inputs\n")
    lines.append("| Lane | Records in | Canonical wins |")
    lines.append("|---|---|---|")
    for lane in LANE_ORDER:
        lines.append(f"| {lane} | {input_counts[lane]} | {canon_lane_c[lane]} |")
    lines.append(f"| **total** | **{sum(input_counts.values())}** | **{len(masters)} unique** |")
    lines.append(f"\nDropped before dedupe: **{len(dropped)}** superseded eco-bm-psych Economics records "
                 "(`superseded_by` set; list in `dropped_eco_bm_psych_superseded.jsonl`). "
                 f"Records entering dedupe: **{n}**.\n")
    lines.append("## Unique count\n")
    lines.append(f"- Master records (unique questions): **{len(masters)}**")
    lines.append(f"- Multi-record dup groups: **{multi}**; group-size distribution: "
                 + ", ".join(f"size {k}: {v}" for k, v in sorted(size_dist.items())) )
    lines.append(f"- Predicted-only groups (canonical type=predicted): **{pred_only}** "
                 f"(predicted canonical total: {pred_canon})")
    lines.append(f"- Near-duplicate pairs (token Jaccard >=0.8, <1.0, NOT merged, "
                 f"rare-token blocking df 2..30, {checked:,} candidate pairs checked): **{near_pairs}**\n")
    lines.append("## Per subject x canonical lane x era\n")
    subjects = sort_subjects({subject_group(r.get("subject")) for _, r, _ in masters})
    lines.append("| Subject | Canonical lane | Era | Master records |")
    lines.append("|---|---|---|---|")
    for subj in subjects:
        for lane in LANE_ORDER:
            for era in sorted({e for (s, l, e) in subj_src_era if s == subj and l == lane}):
                lines.append(f"| {subj} | {lane} | {era} | {subj_src_era[(subj, lane, era)]} |")
    lines.append("\n## Dup groups by lane pair\n")
    lines.append("Groups of size >1; one count per group per unordered lane pair present in the group.\n")
    lines.append("| Lane pair | Groups |")
    lines.append("|---|---|")
    for (a, b), v in sorted(lane_pair.items(), key=lambda kv: (LANE_ORDER.index(kv[0][0]), LANE_ORDER.index(kv[0][1]))):
        lines.append(f"| {a} x {b} | {v} |")
    lines.append("\n## Topic / era / asset health (master records)\n")
    lines.append(f"- Unmapped topic (`topic_codes` empty): **{len(unmapped)}** "
                 f"({dict(Counter(subject_group(r.get('subject')) for r in unmapped))})")
    lines.append(f"- Null era: **{len(null_era)}** by canonical lane "
                 f"{dict(Counter(r['canonical_lane'] for r in null_era))} "
                 "(Pestle-sourced where era was never assigned)")
    lines.append(f"- Records with assets: **{len(asset_recs)}**; asset entries: **{asset_total}**; "
                 f"asset files missing on disk (unique): **{len(missing_assets)}**")
    lines.append(f"- Topic-correction orphans (step 1): 0 (see pipeline/master/BUILD_LOG.md)")
    lines.append("\n## Largest dup groups (transparency check)\n")
    for canon, rec, members in largest:
        ids = ", ".join(f"{wrapped[i]['lane']}:{wrapped[i]['rec'].get('id')}" for i in
                        sorted(members, key=lambda i: (wrapped[i]['lane'], str(wrapped[i]['rec'].get('id'))))[:12])
        lines.append(f"- size {len(members)} canonical {canon['lane']}:{rec.get('id')} — {ids}")
    lines.append("\n## Method\n")
    lines.append("- Canonical tiers: IB past paper current-era > QB6 > IB past paper old-era > "
                 "RevisionHub > Pestle > predicted. Current-era set: maths-2021, sci-2025, eco-2022, "
                 "bm-2024, psy-2027, eng-2026, lang2020 (latest guide per subject, syllabus-map/).")
    lines.append("- Within tier: completeness (markscheme parts with text, assets, parts, stem length), "
                 "then (lane, id) ascending.")
    lines.append("- Keys: (a) normalized stem-hash (+first part labels, numbers kept), "
                 "(a2) combined stem+parts token-set hash, >=20 tokens (adaptation for empty-stem lanes: "
                 "economics/QB6/predicted-economics carry text in parts; RevisionHub embeds parts in stem), "
                 "(b) provenance (subject-group, session, tz, paper, q_no, course) with valid YYYY-MM session only; "
                 "missing tz stays empty (never assumed TZ0); course added to the spec key after spot-checks "
                 "showed SL/HL same-q_no chain-merges of different questions; provenance unions require "
                 "content-compatible token sets (Jaccard >=0.5 or <5 tokens on a side) to stop mislabeled "
                 "lane-internal variants bridging different questions; stems <20 tokens also hash first-part "
                 "text (shared topic headers must not merge distinct tasks). See BUILD_LOG.")
    lines.append("- Subject grouping merges lane naming variants (e.g. 'English A Lang & Lit' = "
                 "'English A: Language & Literature') for keys/stats; canonical `subject` values are preserved.")
    (OUT / "SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"inputs={sum(input_counts.values())} dropped={len(dropped)} dedupe_in={n} "
          f"unique={len(masters)} multi_groups={multi} predicted_only={pred_only} "
          f"unmapped={len(unmapped)} null_era={len(null_era)} near_pairs={near_pairs} checked={checked}")
    print("canonical_by_lane:", dict(canon_lane_c.most_common()))
    print(f"master -> {out_path.relative_to(ROOT)}")
    return 0


def tokset_sets(toksets):
    return toksets


def w_skey(wrapped, i):
    return wrapped[i]["skey"]


if __name__ == "__main__":
    sys.exit(main())
