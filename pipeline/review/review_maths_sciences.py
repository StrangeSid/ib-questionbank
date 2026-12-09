#!/usr/bin/env python3
"""Review lane: audit Maths + Sciences mapped questions (read-only on sources).

Deterministic stratified sample (seed 20261209):
  Maths 36 = 12 per topic_confidence tier (high oversampled: only 78/1281),
    round-robin within tier over (subject, course, paper) cells.
  Sciences 36 = 12 per subject (Bio/Chem/Phys) x 4 per confidence tier,
    round-robin within cell over (course, paper).
Global automated checks run over ALL records + maths PDFs text-layer scan.
Per-sample evidence (re-extracted PDF page window via PyMuPDF) -> evidence md.

Usage:
  python3 pipeline/review/review_maths_sciences.py > /tmp/review-stats.txt
  (evidence written to data/review/_evidence.md)
"""
import collections, hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261209
sys.path.insert(0, str(ROOT / "pipeline" / "sciences"))
try:
    from topics import HL_ONLY as SCI_HL_ONLY, MAPS as SCI_MAPS
except Exception:
    SCI_HL_ONLY, SCI_MAPS = {}, {}

import random
import pymupdf

def load(p):
    return [json.loads(l) for l in open(ROOT / p) if l.strip()]

def toks(s):
    return re.findall(r"[a-z0-9]+", (s or "").lower())

def norm_toks(s):
    return [t for t in toks(s) if len(t) >= 3]

def pct(a, b):
    return round(100.0 * a / b, 1) if b else None

# ---------------------------------------------------------------- global stats
def part_sum(r):
    ms = [p.get("marks") for p in r.get("parts") or []]
    nn = [m for m in ms if m is not None]
    return sum(nn), len(ms) - len(nn), (len(ms) - len(nn) > 0)

def maths_diff_recompute(r, legacy):
    total, nparts = r.get("total_marks") or 0, len(r.get("parts") or [])
    text = " ".join(p.get("text", "") for p in r.get("parts") or []).lower()
    prove = any(w in text for w in ("prove", "justify", "show that", "show,"))
    if legacy:
        if total >= 9 or nparts >= 4 or (prove and total >= 5): return "hard"
        if total <= 3 and nparts <= 1: return "easy"
        return "medium"
    if total >= 9 or nparts >= 4 or (prove and total >= 5): return "enrichment"
    if total <= 5 and nparts <= 2: return "core"
    return "hard"

def dup_groups(rows, keyfn):
    g = collections.defaultdict(list)
    for r in rows:
        k = keyfn(r)
        if k: g[k].append(r["id"])
    return {k: v for k, v in g.items() if len(v) > 1}

def global_stats(name, rows):
    out = []
    out.append(f"== {name}: {len(rows)} records ==")
    for f in ("subject", "course", "topic_confidence", "difficulty_guess"):
        out.append(f" {f}: {dict(collections.Counter(r.get(f) for r in rows).most_common())}")
    # part marks vs total
    mism = sum(1 for r in rows if part_sum(r)[0] != (r.get("total_marks") or 0))
    mism_nonull = sum(1 for r in rows if part_sum(r)[0] != (r.get("total_marks") or 0) and not part_sum(r)[2])
    over = sum(1 for r in rows if part_sum(r)[0] > (r.get("total_marks") or 0))
    nullany = sum(1 for r in rows if part_sum(r)[2])
    # for sciences MCQ parts=[] total=1 is expected; count separately
    mcq_like = sum(1 for r in rows if not r.get("parts"))
    out.append(f" part-marks-sum != total: {mism} ({pct(mism,len(rows))}%), of which no-null-parts: {mism_nonull}, sum>total: {over}, any-null-part-marks: {nullany}, parts==[]: {mcq_like}")
    out.append(f" empty topic_codes: {sum(1 for r in rows if not r.get('topic_codes'))} ({pct(sum(1 for r in rows if not r.get('topic_codes')),len(rows))}%)")
    out.append(f" empty stem: {sum(1 for r in rows if not (r.get('stem_text') or '').strip())}")
    out.append(f" ms parts empty: {sum(1 for r in rows if not r.get('markscheme',{}).get('parts'))}")
    # MS key coverage (structured only, parts present)
    cov_bad = cov_n = 0
    for r in rows:
        labs = [p.get("label") for p in r.get("parts") or []]
        keys = list((r.get("markscheme") or {}).get("parts") or {})
        if labs and keys:
            cov_n += 1
            if set(labs) != set(keys): cov_bad += 1
    out.append(f" MS-key-set != part-labels (both present): {cov_bad}/{cov_n} ({pct(cov_bad,cov_n)}%)")
    # duplicates
    def fullkey(r):
        t = " ".join(toks((r.get("stem_text") or "") + " " + " ".join(p.get("text","") for p in r.get("parts") or [])))
        return hashlib.sha1(t.encode()).hexdigest()[:12] if len(t) > 40 else ""
    def stemkey(r):
        t = " ".join(toks(r.get("stem_text") or ""))
        return hashlib.sha1(t.encode()).hexdigest()[:12] if len(t) > 40 else ""
    fg, sg = dup_groups(rows, fullkey), dup_groups(rows, stemkey)
    out.append(f" exact full-text duplicate groups: {len(fg)} covering {sum(len(v) for v in fg.values())} records; examples: {list(fg.values())[:4]}")
    out.append(f" stem-only duplicate groups: {len(sg)} covering {sum(len(v) for v in sg.values())} records; examples: {list(sg.values())[:6]}")
    return out, fg, sg

def maths_extra(rows):
    out = []
    # difficulty recompute agreement
    legacy_sess = {"2026-05", "2025-11"}
    agree = dis = 0; examples = []
    for r in rows:
        legacy = r["session"] in legacy_sess
        rc = maths_diff_recompute(r, legacy)
        if rc == r.get("difficulty_guess"): agree += 1
        else:
            dis += 1
            if len(examples) < 5: examples.append((r["id"], r.get("difficulty_guess"), rc))
    out.append(f" maths difficulty heuristic recompute agree {agree} disagree {dis} ex {examples}")
    bypaper = collections.defaultdict(collections.Counter)
    for r in rows:
        bypaper[(r["subject"], r["course"], r["paper"])][r.get("difficulty_guess")] += 1
    for k in sorted(bypaper): out.append(f"  diff {k}: {dict(bypaper[k])}")
    # AHL codes on SL papers; topic-level-only codes; AI code table for suspect codes
    ahl_on_sl = [r for r in rows if r.get("course") == "SL" and any(str(c).startswith("AHL") for c in r.get("topic_codes") or [])]
    out.append(f" AHL code on SL paper: {len(ahl_on_sl)} ex {[r['id'] for r in ahl_on_sl[:8]]}")
    coarse = sum(1 for r in rows if any(re.fullmatch(r"(SL|AHL) \d+", str(c)) for c in r.get("topic_codes") or []))
    out.append(f" topic-level-only code (e.g. 'SL 2'): {coarse} ({pct(coarse,len(rows))}%)")
    for subj in ("Mathematics AA", "Mathematics AI"):
        c = collections.Counter(code for r in rows if r["subject"] == subj for code in (r.get("topic_codes") or []))
        out.append(f" {subj} codes: {dict(c.most_common())}")
    # total_marks distribution by paper (sanity: P3 totals)
    return out

def sci_extra(rows):
    out = []
    hl_on_sl = [r for r in rows if r.get("course") == "SL" and any(c in SCI_HL_ONLY.get(r["subject"], set()) for c in r.get("topic_codes") or [])]
    out.append(f" HL-only code on SL: {len(hl_on_sl)} ex {[(r['id'], r.get('topic_codes')) for r in hl_on_sl[:10]]}")
    invalid = [r for r in rows if any(c not in SCI_MAPS.get(r["subject"], {}) for c in r.get("topic_codes") or [])]
    out.append(f" topic code not in sci-2025 tree maps: {len(invalid)} ex {[(r['id'], r.get('topic_codes'), r.get('era')) for r in invalid[:10]]}")
    # MCQ answer validity
    mcq = [r for r in rows if r.get("paper") == "1A"]
    badans = [r["id"] for r in mcq if str((r.get("markscheme") or {}).get("parts", {}).get("answer", "")).strip().upper() not in "ABCDE" or len(str((r.get("markscheme") or {}).get("parts", {}).get("answer", "")).strip()) != 1]
    out.append(f" 1A MCQ n={len(mcq)} missing/invalid answer: {len(badans)} {badans[:8]}")
    diag = [r for r in rows if any(str(f).startswith("stem_includes_diagram") for f in r.get("review_flags") or [])]
    withasset = [r for r in diag if r.get("assets")]
    out.append(f" stem_includes_diagram flagged: {len(diag)} ({pct(len(diag),len(rows))}%), of those WITH extracted asset: {len(withasset)}")
    out.append(f" assets nonempty overall: {sum(1 for r in rows if r.get('assets'))}")
    for subj in ("Biology", "Chemistry", "Physics"):
        sub = [r for r in rows if r["subject"] == subj]
        out.append(f" {subj}: empty_topic {sum(1 for r in sub if not r.get('topic_codes'))}/{len(sub)} ({pct(sum(1 for r in sub if not r.get('topic_codes')),len(sub))}%), conf {dict(collections.Counter(r.get('topic_confidence') for r in sub))}")
    return out

def maths_pdf_scan():
    papers = json.load(open(ROOT / "data/mapping/maths/papers.json"))
    entries = papers if isinstance(papers, list) else papers.get("papers", papers)
    if isinstance(entries, dict): entries = list(entries.values())
    scanned, total = [], 0
    for e in entries:
        f = e.get("file") or e.get("path") or ""
        p = ROOT / f if not str(f).startswith("data/") else ROOT / f
        if not p.exists():
            # try corpus-relative variants recorded in questions source
            continue
        total += 1
        try:
            doc = pymupdf.open(p)
            chars = sum(len((pg.get_text() or "").strip()) for pg in doc)
            if chars < 500: scanned.append((str(p.relative_to(ROOT)), len(doc), chars))
            doc.close()
        except Exception as ex:
            scanned.append((str(p.relative_to(ROOT)), -1, f"ERR {ex}"))
    return total, scanned

# ---------------------------------------------------------------- sampling
def round_robin_pick(groups, quota, rng):
    """groups: dict key->[records shuffled]; cycle keys sorted, take 1 each per round."""
    keys = sorted(groups)
    idx = {k: 0 for k in keys}
    picked = []
    while len(picked) < quota:
        progressed = False
        for k in keys:
            if idx[k] < len(groups[k]) and len(picked) < quota:
                picked.append(groups[k][idx[k]]); idx[k] += 1; progressed = True
        if not progressed: break
    return picked

def sample_maths(rows, rng):
    picked = []
    for conf in ("high", "med", "low"):
        pool = [r for r in rows if r.get("topic_confidence") == conf]
        bycell = collections.defaultdict(list)
        for r in pool: bycell[(r["subject"], r["course"], r["paper"])].append(r)
        for k in bycell:
            bycell[k].sort(key=lambda r: r["id"]); rng.shuffle(bycell[k])
        picked += round_robin_pick(bycell, 12, rng)
    return picked

def sample_sci(rows, rng):
    picked = []
    for subj in ("Biology", "Chemistry", "Physics"):
        for conf in ("high", "med", "low"):
            pool = [r for r in rows if r["subject"] == subj and r.get("topic_confidence") == conf]
            bycell = collections.defaultdict(list)
            for r in pool: bycell[(r["course"], r["paper"])].append(r)
            for k in bycell:
                bycell[k].sort(key=lambda r: r["id"]); rng.shuffle(bycell[k])
            picked += round_robin_pick(bycell, 4, rng)
    return picked

# ---------------------------------------------------------------- per-sample evidence
def pdf_norm_pages(path):
    doc = pymupdf.open(path)
    pages = [(i + 1, pg.get_text() or "") for i, pg in enumerate(doc)]
    doc.close()
    return pages

def locate(pages, record):
    """Return (page_no, window_tokens_str, fidelity_set, page_token_offsets)."""
    page_toks = []
    for pn, txt in pages:
        page_toks.append((pn, toks(txt)))
    allt = []
    offsets = []  # (start_idx, page_no)
    for pn, ts in page_toks:
        offsets.append((len(allt), pn)); allt += ts
    stem_ts = [t for t in toks(record.get("stem_text") or "") if len(t) >= 3]
    if not stem_ts:
        part_ts = toks(" ".join(p.get("text", "") for p in record.get("parts") or []))
        stem_ts = [t for t in part_ts if len(t) >= 3]
    anchor = -1; probe_len = 0
    if stem_ts:
        for n in (10, 8, 6, 5, 4):
            probe = stem_ts[:n]
            hay = " " + " ".join(allt) + " "
            # tokens in pdf may include 1-2 char tokens interspersed; search subsequence-ish via joined string of >=? fallback: first-token positions
            pos = hay.find(" ".join(probe))
            if pos >= 0:
                anchor = len(hay[:pos].split()); probe_len = n; break
        if anchor < 0:
            # subsequence search: find first stem token, then check how many of next 12 stem tokens appear within next 40 pdf tokens
            best, bestscore = -1, -1
            first_positions = [i for i, t in enumerate(allt) if t == stem_ts[0]][:60]
            for fp in first_positions:
                window = allt[fp:fp + 40]
                score = sum(1 for t in stem_ts[1:13] if t in window)
                if score > bestscore: bestscore, best = score, fp
            anchor = best
    page_no = None
    if anchor >= 0:
        for st, pn in offsets:
            if st <= anchor: page_no = pn
    window = ""
    if anchor >= 0:
        lo = max(0, anchor - 25); hi = min(len(allt), anchor + 240)
        window = " ".join(allt[lo:hi])
    return page_no, window, set(allt), anchor

def fidelity(record, pdfset):
    def cov(text):
        ts = [t for t in toks(text) if len(t) >= 3]
        if not ts: return None, []
        miss = [t for t in ts if t not in pdfset]
        return round(100.0 * (len(ts) - len(miss)) / len(ts), 1), sorted(set(miss))[:12]
    sc, sm = cov(record.get("stem_text") or "")
    pc, pm = cov(" ".join(p.get("text", "") for p in record.get("parts") or []))
    return sc, sm, pc, pm

def ms_checks(r):
    parts = r.get("markscheme") or {}
    blobs = parts.get("parts") or {}
    joined = " ".join(str(v) for v in blobs.values())
    m = re.findall(r"total\D{0,8}?(\d+)\s*marks", joined.lower())
    m2 = re.findall(r"\[total[:\s]*(\d+)\s*marks?\]", joined.lower())
    total_ms = (m2 or m or [None])[-1]
    labs = [p.get("label") for p in r.get("parts") or []]
    keys = list(blobs)
    if str(r.get("paper")) == "1A" and not labs:
        cov = f"MCQ answer={blobs.get('answer')!r}"
    elif labs and keys:
        cov = f"labs={labs} keys={keys} match={set(labs)==set(keys)}"
    elif labs:
        cov = f"labs={labs} keys=[] (MS empty)"
    else:
        cov = f"keys={keys}"
    return total_ms, cov

def trunc(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n] + " …[trunc]"

def evidence_for(idx, r, domain):
    src = r.get("source") or {}
    paper_file = src.get("paper_file") or ""
    ppath = ROOT / paper_file
    pages = pdf_norm_pages(ppath) if ppath.exists() else []
    page_no, window, pdfset, anchor = locate(pages, r) if pages else (None, "", set(), -1)
    sc, sm, pc, pm = fidelity(r, pdfset) if pages else (None, [], None, [])
    # maxmark near anchor (token window original-ish): search window string
    mm = re.search(r"maximum marks?\s*:?\s*(\d+)", window.lower()) if window else None
    maxmark = mm.group(1) if mm else None
    ssum, nnull, _ = part_sum(r)
    mstotal, mscov = ms_checks(r)
    lines = []
    lines.append(f"### {domain}{idx:02d} {r['id']}")
    lines.append(f"META subj={r.get('subject')} course={r.get('course')} paper={r.get('paper')} sess={r.get('session')} tz={r.get('tz')} conf={r.get('topic_confidence')} topic={r.get('topic_codes')} diff={r.get('difficulty_guess')} total={r.get('total_marks')} flags={r.get('review_flags')}")
    lines.append(f"STEM: {trunc(r.get('stem_text'), 420)}")
    if r.get("parts"):
        lines.append("PARTS: " + " | ".join(f"{p.get('label')}[{p.get('marks')}] {trunc(p.get('text'),200)}" for p in r["parts"]))
    else:
        lines.append("PARTS: [] (MCQ-in-stem)")
    lines.append(f"AUTO pdf_page={page_no} anchor_found={anchor>=0} stem_tok_cov%={sc} miss={sm} part_tok_cov%={pc} pmiss={pm} maxmark_window={maxmark} part_marks_sum={ssum} n_null_marks={nnull} ms_total={mstotal} ms_cov: {mscov}")
    lines.append(f"SRCWIN(p{page_no}): {trunc(window, 1100)}")
    ms = r.get("markscheme") or {}
    lines.append(f"MSFILE: {ms.get('source_file')} parts: " + " ; ".join(f"{k}={trunc(str(v),150)}" for k, v in list((ms.get('parts') or {}).items())[:8]))
    lines.append("")
    return "\n".join(lines), page_no

def supplementary(maths, sci):
    out = []
    # batch-1 medium records that would be 'core' under batch-2 widened rule (<=5 marks, <=2 parts)
    b1med = [r for r in maths if r.get("difficulty_guess") == "medium"]
    core_elig = [r for r in b1med if (r.get("total_marks") or 99) <= 5 and len(r.get("parts") or []) <= 2]
    out.append(f" SUPP batch1 medium n={len(b1med)}, of which batch2-core-eligible (<=5mk,<=2parts): {len(core_elig)} ex {[r['id'] for r in core_elig[:5]]}")
    # maths marks mismatch by paper
    mm = [r for r in maths if sum(p["marks"] or 0 for p in r.get("parts") or [] if p.get("marks") is not None) != (r.get("total_marks") or 0) and all(p.get("marks") is not None for p in r.get("parts") or [])]
    out.append(f" SUPP maths marks-mismatch(no nulls) by paper: {dict(collections.Counter(r.get('paper') for r in mm))} by q_no: {dict(collections.Counter(r.get('q_no') for r in mm).most_common(6))}")
    # duplicate group examples: cross-subject + diff-TZ (full text)
    def fullkey(r):
        t = " ".join(toks((r.get("stem_text") or "") + " " + " ".join(p.get("text","") for p in r.get("parts") or [])))
        return hashlib.sha1(t.encode()).hexdigest()[:12] if len(t) > 40 else ""
    for name, rows in (("MATHS", maths), ("SCI", sci)):
        g = collections.defaultdict(list)
        for r in rows:
            k = fullkey(r)
            if k: g[k].append(r)
        cross_subj = [[r["id"] for r in v] for v in g.values() if len(v) > 1 and len(set(r["subject"] for r in v)) > 1]
        diff_tz = [[r["id"] for r in v] for v in g.values() if len(v) > 1 and len(set(r["subject"] for r in v)) == 1 and len(set(r["course"] for r in v)) == 1 and len(set(r["session"] for r in v)) == 1 and len(set(r["tz"] for r in v)) > 1]
        out.append(f" SUPP {name} cross-subject dup groups: {len(cross_subj)} ex {cross_subj[:3]}")
        out.append(f" SUPP {name} same-session diff-TZ dup groups: {len(diff_tz)} ex {diff_tz[:3]}")
    # sciences German-variant records (paper_url token) breakdown
    ger = [r for r in sci if "german" in ((r.get("source") or {}).get("paper_url") or "").lower()]
    out.append(f" SUPP SCI German-variant records (paper_url~German): {len(ger)} by subject {dict(collections.Counter(r['subject'] for r in ger))} by tz {dict(collections.Counter(r['tz'] for r in ger))} by conf {dict(collections.Counter(r.get('topic_confidence') for r in ger))} empty_topic {sum(1 for r in ger if not r.get('topic_codes'))}")
    # sciences structured-only marks check (MCQ parts==[] excluded)
    st = [r for r in sci if r.get("parts")]
    mism = [r["id"] for r in st if sum(p["marks"] or 0 for p in r["parts"] if p.get("marks") is not None) != (r.get("total_marks") or 0)]
    out.append(f" SUPP SCI structured n={len(st)} part-sum!=total: {len(mism)} ex {mism[:5]}")
    return out

def main():
    rng = random.Random(SEED)
    maths = load("data/mapping/maths/questions.jsonl")
    sci = load("data/mapping/sciences/questions.jsonl")
    out = []
    for name, rows in (("MATHS", maths), ("SCIENCES", sci)):
        lines, fg, sg = global_stats(name, rows)
        out += lines
    out += maths_extra(maths)
    out += sci_extra(sci)
    tot, scanned = maths_pdf_scan()
    out.append(f" maths papers.json PDFs text-scan: checked {tot} files, near-zero-text (scanned): {len(scanned)} {scanned}")
    msamp = sample_maths(maths, rng)
    ssamp = sample_sci(sci, rng)
    out.append(f" SAMPLE maths n={len(msamp)} conf={dict(collections.Counter(r.get('topic_confidence') for r in msamp))} subj={dict(collections.Counter(r.get('subject') for r in msamp))} paper={dict(collections.Counter(r.get('paper') for r in msamp))} sess={dict(collections.Counter(r.get('session') for r in msamp))}")
    out.append(f" SAMPLE sci n={len(ssamp)} conf={dict(collections.Counter(r.get('topic_confidence') for r in ssamp))} subj={dict(collections.Counter(r.get('subject') for r in ssamp))} paper={dict(collections.Counter(r.get('paper') for r in ssamp))} sess={dict(collections.Counter(r.get('session') for r in ssamp))}")
    print("\n".join(out))
    ev = [f"# Evidence packet — seed {SEED}\n"]
    for i, r in enumerate(msamp, 1):
        ev.append(evidence_for(i, r, "M")[0])
    for i, r in enumerate(ssamp, 1):
        ev.append(evidence_for(i, r, "S")[0])
    epath = ROOT / "data/review/_evidence.md"
    epath.parent.mkdir(parents=True, exist_ok=True)
    epath.write_text("\n".join(ev))
    print(f"\nEvidence -> {epath}  (M n={len(msamp)}, S n={len(ssamp)})")
    print("MATHS_IDS " + ",".join(r["id"] for r in msamp))
    print("SCI_IDS " + ",".join(r["id"] for r in ssamp))
    print("\n".join(supplementary(maths, sci)))

if __name__ == "__main__":
    main()
