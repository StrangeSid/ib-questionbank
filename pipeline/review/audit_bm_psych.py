#!/usr/bin/env python3
"""REVIEW lane — BM + Psychology (data/mapping/eco-bm-psych) audit. READ-ONLY on source data.

Outputs findings to stdout. Deterministic deep sample seed = 20261209.
"""
import json, os, random, re, sys, collections, hashlib

ROOT = "/Users/sid/Documents/proj/ib-questionbank"
MAP = os.path.join(ROOT, "data/mapping/eco-bm-psych")
CORPUS = os.path.join(ROOT, "data/corpus/eco-bm-psych")
SEED = 20261209

def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()

def load(p):
    return [json.loads(l) for l in open(p) if l.strip()]

def txt_for(rel):
    b = os.path.basename(rel)
    return os.path.join(CORPUS, "text", b.replace(".pdf", ".txt"))

def main():
    recs = load(os.path.join(MAP, "questions.jsonl"))
    bm = [r for r in recs if r["id"].startswith("BM")]
    psy = [r for r in recs if r["id"].startswith("PSY")]
    R = {"checks": collections.OrderedDict()}
    def count(name):
        R["checks"].setdefault(name, {"n": 0, "fail": 0, "examples": []})
        return R["checks"][name]
    def ok(name):
        count(name)["n"] += 1
    def fail(name, ex):
        c = count(name); c["n"] += 1; c["fail"] += 1
        if len(c["examples"]) < 10: c["examples"].append(ex)

    txt_cache = {}
    def txt_of(r, key="paper_file"):
        f = (r.get("source") or {}).get(key) or ((r.get("markscheme") or {}).get("source_file") if key == "ms_file" else None)
        if not f: return ""
        if f not in txt_cache:
            p = txt_for(f)
            txt_cache[f] = open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""
        return txt_cache[f]

    # ================= BM =================
    # B1 P1 statement pairing + title verification + stem fidelity
    for r in bm:
        if r["paper"] != "1": continue
        stmt_asset = next((a for a in (r.get("assets") or []) if a.get("kind") == "statement"), None)
        c = count("B1_statement_asset")
        c["n"] += 1
        if not stmt_asset or not os.path.exists(os.path.join(ROOT, stmt_asset["file"])):
            c["fail"] += 1; c["examples"].append(f'{r["id"]} missing statement asset')
            continue
        sp = txt_for(stmt_asset["file"])
        if not os.path.exists(sp):
            # statement sidecars are named with level suffix, e.g. 2024-05_bm_p1_hlsl_na_statement.txt
            import glob as _g
            sess = r["session"]
            cands = _g.glob(os.path.join(CORPUS, "text", f"{sess}_bm_p1_*statement.txt"))
            sp = cands[0] if cands else sp
        stxt = norm(open(sp, encoding="utf-8", errors="replace").read()) if os.path.exists(sp) else ""
        ptxt = norm(txt_of(r))
        # title in statement
        c = count("B1_case_title_in_statement")
        c["n"] += 1
        if norm(r.get("case_title") or "") and norm(r["case_title"]) in stxt: pass
        else:
            c["fail"] += 1; c["examples"].append(f'{r["id"]} title "{r.get("case_title")}" not in statement txt')
        # title in paper (case study)
        c = count("B1_case_title_in_paper")
        c["n"] += 1
        if norm(r.get("case_title") or "") and norm(r["case_title"]) in ptxt: pass
        else:
            c["fail"] += 1; c["examples"].append(f'{r["id"]} title not in paper txt')
        # stem in paper; quoted term before "(line N)" must exist in paper
        c = count("B1_stem_in_paper")
        c["n"] += 1
        if norm(r["stem_text"]) in ptxt: pass
        else:
            c["fail"] += 1; c["examples"].append(f'{r["id"]}: {norm(r["stem_text"])[:70]}')
        m = re.search(r"(?:term|concept)\s+([A-Za-z][A-Za-z \-]{2,40}?)\s*\(line", r["stem_text"], re.I)
        if m:
            c = count("B1_quoted_term_in_paper")
            c["n"] += 1
            term = norm(m.group(1))
            if term and term in ptxt: pass
            else:
                c["fail"] += 1; c["examples"].append(f'{r["id"]} quoted term "{term}" not in paper txt')
        # MS block
        c = count("B5_ms_block")
        c["n"] += 1
        if not ((r.get("markscheme") or {}).get("parts") or {}).get("whole", "").strip():
            c["fail"] += 1; c["examples"].append(f'{r["id"]} no MS block')
        # MS echo-bleed: block must not contain the next question's stem start
        blk = norm(((r.get("markscheme") or {}).get("parts") or {}).get("whole", ""))
        nxt = next((norm(o["stem_text"])[:40] for o in bm if o["paper"] == r["paper"] and o["session"] == r["session"] and o["tz"] == r["tz"] and o["q_no"] == str(int(r["q_no"]) + 1) and o["course"] == r["course"]), "")
        if nxt:
            c = count("B5_ms_bleed_next_question")
            c["n"] += 1
            if nxt in blk:
                c["fail"] += 1; c["examples"].append(f'{r["id"]} MS block contains next question echo')

    # B2 P1 section structure per paper
    per_paper = collections.defaultdict(list)
    for r in bm:
        if r["paper"] == "1":
            per_paper[(r["session"], r["tz"], r["course"])].append(r)
    for k, g in per_paper.items():
        sa = [r for r in g if r.get("section") == "A"]
        sb = [r for r in g if r.get("section") == "B"]
        c = count("B2_p1_sections")
        c["n"] += 1
        sum_a = sum(r["total_marks"] for r in sa)
        if sum_a == 20 and len(sb) == 2 and all(r["total_marks"] == 10 for r in sb):
            pass
        else:
            c["fail"] += 1
            c["examples"].append(f'{k}: SecA n={len(sa)} sum={sum_a} SecB n={len(sb)} marks={[r["total_marks"] for r in sb]}')
        # SecB stems 1-of-2 essay style
        for r in sb:
            c = count("B2_p1_secB_stem")
            c["n"] += 1
            if not re.search(r"\b(discuss|evaluate|recommend|examine|justify|to what extent)\b", r["stem_text"], re.I):
                c["fail"] += 1; c["examples"].append(f'{r["id"]}: {norm(r["stem_text"])[:60]}')

    # B3 P2: stem separation + fidelity + SL!=HL papers
    for r in bm:
        if r["paper"] != "2": continue
        ptxt = norm(txt_of(r))
        c = count("B3_p2_stem_in_paper")
        c["n"] += 1
        # P2 stems are short ("Floral Studio (FS)") + parts carry text
        found_any = norm(r["stem_text"]) in ptxt or any(norm(p["text"]) in ptxt for p in r.get("parts", []))
        if not found_any:
            c["fail"] += 1; c["examples"].append(f'{r["id"]} neither stem nor any part text in own paper txt')
        # section field + marks
        c = count("B3_p2_sections")
        c["n"] += 1
        if not r.get("section") in ("A", "B"):
            c["fail"] += 1; c["examples"].append(f'{r["id"]} section={r.get("section")}')
        # MS parts keys cover part labels
        keys = set(((r.get("markscheme") or {}).get("parts") or {}).keys())
        labels = set(p["label"] for p in r.get("parts", []))
        c = count("B5_ms_parts_keys")
        c["n"] += 1
        if labels and not labels <= keys:
            c["fail"] += 1; c["examples"].append(f'{r["id"]} parts {labels - keys} lack MS block')
    # P2 per-paper totals vs cover [N marks]
    per_p2 = collections.defaultdict(list)
    for r in bm:
        if r["paper"] == "2":
            per_p2[(r["session"], r["tz"], r["course"])].append(r)
    for k, g in sorted(per_p2.items()):
        ptxt = txt_of(g[0])
        m = re.search(r"maximum mark[^\[]*\[(\d+)\s*marks?\]", norm(ptxt), re.I)
        cover = int(m.group(1)) if m else None
        # a student answers: SecA all + 1 of SecB? compute both views
        sa = sum(r["total_marks"] for r in g if r.get("section") == "A")
        sb = [r["total_marks"] for r in g if r.get("section") == "B"]
        c = count("B3_p2_paper_total_vs_cover")
        c["n"] += 1
        sat_total = sa + (max(sb) if sb else 0)
        if cover is not None and sat_total != cover:
            c["fail"] += 1
            c["examples"].append(f'{k}: SecA={sa} SecB={sb} sat_total={sat_total} cover={cover}')
    # SL vs HL P2 papers distinct bytes
    for sess in sorted(set(r["session"] for r in bm if r["paper"] == "2")):
        sl = [r for r in bm if r["paper"] == "2" and r["session"] == sess and r["course"] == "SL"]
        hl = [r for r in bm if r["paper"] == "2" and r["session"] == sess and r["course"] == "HL"]
        for tz in sorted(set(r["tz"] for r in sl + hl)):
            f_sl = next((r["source"]["paper_file"] for r in sl if r["tz"] == tz), None)
            f_hl = next((r["source"]["paper_file"] for r in hl if r["tz"] == tz), None)
            if f_sl and f_hl:
                hsl = hashlib.sha256(open(os.path.join(ROOT, f_sl), "rb").read()).hexdigest()
                hhl = hashlib.sha256(open(os.path.join(ROOT, f_hl), "rb").read()).hexdigest()
                c = count("B3_p2_sl_hl_distinct")
                c["n"] += 1
                if hsl == hhl:
                    c["fail"] += 1; c["examples"].append(f'{sess} {tz}: SL and HL P2 byte-identical')

    # B4 P3 structure + criteria
    for r in bm:
        if r["paper"] != "3": continue
        c = count("B4_p3_parts")
        c["n"] += 1
        marks = [p["marks"] for p in r.get("parts", [])]
        if marks != [2, 6, 17] or r["total_marks"] != 25:
            c["fail"] += 1; c["examples"].append(f'{r["id"]} parts={marks} total={r["total_marks"]}')
        # stimulus stem (social enterprise name) in paper
        ptxt = norm(txt_of(r))
        c = count("B4_p3_stem_in_paper")
        c["n"] += 1
        if norm(r["stem_text"]) and norm(r["stem_text"]) not in ptxt:
            c["fail"] += 1; c["examples"].append(f'{r["id"]} stem not in paper')

    # ================= PSY =================
    # P1 structure per paper: SecA 3 SAQ 9mk, SecB 3 essays 22mk
    per_p1 = collections.defaultdict(list)
    for r in psy:
        if r["paper"] == "1" and r["era"] == "psy-2019":
            per_p1[(r["session"], r["tz"], r["course"])].append(r)
    for k, g in per_p1.items():
        sa = [r for r in g if r.get("section") == "A"]
        sb = [r for r in g if r.get("section") == "B"]
        c = count("P1_psy_structure")
        c["n"] += 1
        if len(sa) == 3 and all(r["total_marks"] == 9 for r in sa) and len(sb) == 3 and all(r["total_marks"] == 22 for r in sb):
            pass
        else:
            c["fail"] += 1
            c["examples"].append(f'{k}: SecA n={len(sa)} marks={[r["total_marks"] for r in sa]} SecB n={len(sb)} marks={[r["total_marks"] for r in sb]}')
    # P2: 12 questions x 22 marks (4 options x 3)
    per_p2 = collections.defaultdict(list)
    for r in psy:
        if r["paper"] == "2" and r["era"] == "psy-2019":
            per_p2[(r["session"], r["tz"], r["course"])].append(r)
    for k, g in per_p2.items():
        c = count("P2_psy_structure")
        c["n"] += 1
        if len(g) != 12 or not all(r["total_marks"] == 22 for r in g):
            c["fail"] += 1; c["examples"].append(f'{k}: n={len(g)} marks={sorted(set(r["total_marks"] for r in g))}')
        opts = collections.Counter(tuple(sorted(set(r["topic_codes"]) & {"OPT-ABNORMAL", "OPT-HEALTH", "OPT-DEVELOPMENTAL", "OPT-HR"})) for r in g)
        if set(opts) != {("OPT-ABNORMAL",), ("OPT-HEALTH",), ("OPT-DEVELOPMENTAL",), ("OPT-HR",)} or not all(v == 3 for v in opts.values()):
            c["fail"] += 1
            c["examples"].append(f'{k}: option split={dict(opts)}')
    # P3: 3 records, marks sum 24
    per_p3 = collections.defaultdict(list)
    for r in psy:
        if r["paper"] == "3" and r["era"] == "psy-2019":
            per_p3[(r["session"], r["tz"], r["course"])].append(r)
    for k, g in per_p3.items():
        c = count("P3_psy_structure")
        c["n"] += 1
        if len(g) != 3 or sum(r["total_marks"] for r in g) != 24:
            c["fail"] += 1; c["examples"].append(f'{k}: n={len(g)} marks={[r["total_marks"] for r in g]}')
    # stems + MS blocks + bleed for all psy-2019
    for r in psy:
        if r["era"] != "psy-2019": continue
        ptxt = norm(txt_of(r))
        c = count("PSY_stem_in_paper")
        c["n"] += 1
        if not norm(r["stem_text"]) or norm(r["stem_text"]) not in ptxt:
            c["fail"] += 1; c["examples"].append(f'{r["id"]}: {norm(r["stem_text"])[:60]}')
        c = count("B5_ms_block_psy")
        c["n"] += 1
        if not ((r.get("markscheme") or {}).get("parts") or {}).get("whole", "").strip():
            c["fail"] += 1; c["examples"].append(f'{r["id"]} no MS block')
        # echo bleed: block contains the NEXT question's stem (start of it)
        blk = norm(((r.get("markscheme") or {}).get("parts") or {}).get("whole", ""))
        nxt = next((norm(o["stem_text"]) for o in psy if o["era"] == r["era"] and o["session"] == r["session"] and o["tz"] == r["tz"] and o["course"] == r["course"] and o["paper"] == r["paper"] and o["q_no"] == str(int(r["q_no"]) + 1)), "")
        if nxt:
            c = count("PSY_ms_bleed_next_q")
            c["n"] += 1
            if nxt[:60] in blk:
                c["fail"] += 1; c["examples"].append(f'{r["id"]} bleed: {nxt[:50]}')
    # psy-2027 specimen vs specimen PDF
    spec = [r for r in psy if r["era"] == "psy-2027" or r["session"] == "2027-spec"]
    spec_txts = [txt_of(r) for r in spec]
    for r in spec:
        ptxt = norm(txt_of(r))
        c = count("SPEC_stem_in_pdf")
        c["n"] += 1
        if not norm(r["stem_text"]) or norm(r["stem_text"]) not in ptxt:
            c["fail"] += 1; c["examples"].append(f'{r["id"]}: {norm(r["stem_text"])[:70]}')
    # marks structure vs syllabus map expectations
    exp = {"1": [(4, 2), (6, 2), (15, 2)], "2": [(4, 2), (6, 2), (15, 1)], "3": [(3, 1), (6, 2), (15, 1)]}
    for pap, e in exp.items():
        got = collections.Counter(r["total_marks"] for r in spec if r["paper"] == pap)
        c = count("SPEC_marks_structure")
        c["n"] += 1
        if got != collections.Counter({m: n for m, n in e}):
            c["fail"] += 1; c["examples"].append(f'P{pap}: got {dict(got)} expected {e}')

    # ---------- deep samples ----------
    rng = random.Random(SEED)
    def sample(rs, n):
        ids = sorted(r["id"] for r in rs)
        rng.shuffle(ids)
        return ids[:n]
    bm_ids = sample([r for r in bm if r["paper"] in ("1", "2", "3")], 18)
    psy_ids = sample([r for r in psy if r["era"] == "psy-2019"], 15) + [r["id"] for r in spec]
    by_id = {r["id"]: r for r in recs}
    print("\nBM DEEP SAMPLE (seed=%d): %s" % (SEED, ", ".join(bm_ids)))
    for sid in bm_ids:
        r = by_id[sid]
        print(f'\n==== {sid} paper={r["paper"]} sec={r.get("section")} total={r["total_marks"]} flags={r["review_flags"]}')
        print(f'  stem: {norm(r["stem_text"])[:160]}')
        print(f'  codes={r["topic_codes"]} conf={r["topic_confidence"]} diff={r.get("difficulty_tier")}')
        for p in r.get("parts", []):
            print(f'  part {p.get("label")}: {str(p.get("marks"))}mk :: {norm(p.get("text",""))[:110]}')
        blk = norm(((r.get("markscheme") or {}).get("parts") or {}).get("whole", ""))
        print(f'  MS: {blk[:150]}')
    print("\nPSY DEEP SAMPLE: %s" % ", ".join(psy_ids))
    for sid in psy_ids:
        r = by_id[sid]
        print(f'\n==== {sid} paper={r["paper"]} sec={r.get("section")} area={r.get("area")} total={r["total_marks"]} flags={r["review_flags"]}')
        print(f'  stem: {norm(r["stem_text"])[:180]}')
        print(f'  codes={r["topic_codes"]} conf={r["topic_confidence"]}')
        blk = norm(((r.get("markscheme") or {}).get("parts") or {}).get("whole", ""))
        print(f'  MS: {blk[:200]}')

    print("\n" + "=" * 80 + "\nMECHANICAL CHECK RESULTS:")
    for k, v in R["checks"].items():
        print(f'{k}: {v["fail"]}/{v["n"]} fail')
        for e in v["examples"][:10]:
            print(f"   ! {e}")
    json.dump(R, open(os.path.join(ROOT, "data/review/_bmpsy_mech.json"), "w"), indent=1, default=str)

if __name__ == "__main__":
    main()
