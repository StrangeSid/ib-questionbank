#!/usr/bin/env python3
"""REVIEW lane — Economics (data/mapping/economics) audit. READ-ONLY on source data.

Outputs findings to stdout (captured into data/review/ report). No source edits.

Sampling: deterministic, random.Random(SEED) with stratified strata
(paper x course); seed stated so the sample is reproducible.
"""
import json, os, random, re, sys, collections

ROOT = "/Users/sid/Documents/proj/ib-questionbank"
MAP = os.path.join(ROOT, "data/mapping/economics")
CORPUS = os.path.join(ROOT, "data/corpus/economics")
SEED = 20261209

# Real IB Economics 2022 guide reference (used to audit the lane's tags):
REAL_HL_ONLY_CODES = {"2.4", "2.6", "2.10", "2.11"}  # 2.6 = linear demand/supply functions
REAL_HL_EXT_IN = {"2.3": ["surplus"], "2.7": ["tax", "subsidy", "price control", "price ceiling", "price floor"],
                  "2.8": ["welfare loss", "deadweight"], "3.3": ["weighted CPI", "sustainable debt"],
                  "3.4": ["tax"], "3.5": ["money creation", "money multiplier", "money demand", "money supply"],
                  "3.6": ["multiplier"], "4.1": ["comparative advantage"], "4.2": ["tariff", "quota", "subsidy"],
                  "4.4": ["trade creation", "trade diversion"], "4.5": ["fixed", "floating"],
                  "4.6": ["Marshall", "J-curve", "J curve"]}
REAL_VALID_CODES = set()
for u, n in [(1, 2), (2, 11), (3, 7), (4, 10)]:
    for i in range(1, n + 1):
        REAL_VALID_CODES.add(f"{u}.{i}")
PHANTOM = {"2.12"}  # guide has no 2.12; equity/income distribution = 3.4

def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()

def load_jsonl(p):
    return [json.loads(l) for l in open(p) if l.strip()]

def txt_for(pdf_rel):
    """corpus txt path for a paper pdf rel path (data/corpus/...)"""
    base = os.path.basename(pdf_rel)
    return os.path.join(CORPUS, "text", base.replace(".pdf", ".txt"))

def pages_of(txt_path):
    raw = open(txt_path, encoding="utf-8", errors="replace").read()
    return raw.split("\f")

def main():
    recs = load_jsonl(os.path.join(MAP, "questions.jsonl"))
    man = json.load(open(os.path.join(MAP, "papers.json")))
    R = {"seed": SEED, "n_records": len(recs), "checks": collections.OrderedDict()}
    def count(name):
        R["checks"].setdefault(name, {"n": 0, "fail": 0, "examples": []})
        return R["checks"][name]
    def fail(name, ex):
        c = count(name); c["n"] += 1; c["fail"] += 1
        if len(c["examples"]) < 8: c["examples"].append(ex)
    def ok(name):
        count(name)["n"] += 1

    # ---------- full-bank mechanical checks ----------
    txt_cache, pg_cache = {}, {}
    def paper_txt(r):
        f = r["source"]["paper_file"]
        if f not in txt_cache:
            p = txt_for(f)
            txt_cache[f] = open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""
            pg_cache[f] = txt_cache[f].split("\f")
        return txt_cache[f], pg_cache[f]

    for r in recs:
        full, pages = paper_txt(r)
        N = norm(full)
        # C1 stem fidelity
        if r["stem_text"].strip():
            if norm(r["stem_text"]) in N: ok("C1_stem_in_paper")
            else: fail("C1_stem_in_paper", r["id"])
        # C2 part-text fidelity
        for p in r["parts"]:
            if norm(p["text"]) in N: ok("C2_part_in_paper")
            else: fail("C2_part_in_paper", r["id"] + " " + p["label"])
        # C3 page consistency: part text on stated page (or adjacent)
        for p in r["parts"]:
            pg = p.get("page")
            if pg is None or not pages: continue
            t = norm(p["text"])
            hit_pages = [i + 1 for i, pgtxt in enumerate(pages) if t in norm(pgtxt)]
            c = count("C3_part_page")
            c["n"] += 1
            if hit_pages and min(abs(h - pg) for h in hit_pages) <= 1: pass
            else:
                c["fail"] += 1
                if len(c["examples"]) < 8:
                    c["examples"].append(f'{r["id"]} {p["label"]} stated p.{pg} found pp.{hit_pages[:3]}')
        # C4 marks sum vs total_marks and paper expectation
        s = sum(p["marks"] or 0 for p in r["parts"])
        expect = {"1": 25, "2": 40, "3": 30}[r["paper"]]
        c = count("C4_total_marks")
        c["n"] += 1
        if s == r["total_marks"] and s == expect: pass
        else:
            c["fail"] += 1
            c["examples"].append(f'{r["id"]} sum={s} total={r["total_marks"]} expect={expect}')
        # C1 stem fidelity (P2/P3 stems are reconstructed extracts: coverage-based)
        if r["stem_text"].strip():
            st = norm(r["stem_text"])
            win = 60
            wins = [st[i:i + win] for i in range(0, max(1, len(st) - win), 40)][:40]
            hits = sum(1 for w in wins if w in N)
            cov = hits / len(wins)
            c = count("C1b_stem_coverage")
            c["n"] += 1
            c.setdefault("covs", []).append(round(cov, 2))
            if cov < 0.7:
                c["fail"] += 1
                if len(c["examples"]) < 8: c["examples"].append(f'{r["id"]} coverage={cov:.2f}')
        # C5 MS blocks present per part
        ms_parts = (r.get("markscheme") or {}).get("parts") or {}
        ms_txt = ""
        msf = (r.get("markscheme") or {}).get("source_file")
        if msf and os.path.exists(txt_for(msf)):
            ms_txt = norm(open(txt_for(msf), encoding="utf-8", errors="replace").read())
        # sequential label scan: echo header = first [N] after label occurrence
        seg = None
        if ms_txt:
            mq = re.search(r"(?<![\d.])(?:%s)\.\s*\(\s*a\s*\)" % re.escape(str(r["q_no"])), ms_txt)
            if mq:
                nxt = re.search(r"(?<![\d.])[1-9]\.\s*\(\s*a\s*\)", ms_txt[mq.end():])
                seg = (mq.start(), mq.end() + (nxt.start() if nxt else len(ms_txt)))
        for p in r["parts"]:
            lab = p["label"]
            blk = ms_parts.get(p["label"], "")
            c = count("C5_ms_block")
            c["n"] += 1
            if not blk.strip():
                c["fail"] += 1; c["examples"].append(f'{r["id"]} {p["label"]} no MS block')
                # classify: does the label + [N] echo actually exist in MS txt?
                mm2 = re.match(r"^([a-h])(?:\(([ivx]+)\))?$", lab)
                if mm2 and seg:
                    # IB MS often writes "(a) (i)" once then bare "(ii)" — roman-only match
                    rx2 = (r"\(\s*%s\s*\)" % mm2.group(2)) if mm2.group(2) else (r"\(\s*%s\s*\)" % mm2.group(1))
                    cur = seg[0]; found = False
                    for _ in range(12):
                        m2 = re.compile(rx2).search(ms_txt, cur, seg[1])
                        if not m2: break
                        nb2 = re.compile(r"\[(\d+)\]").search(ms_txt, m2.end(), min(m2.end() + 900, len(ms_txt)))
                        if nb2: found = True; break
                        cur = m2.end()
                    cz = count("C5z_blockless_echo_in_ms")
                    cz["n"] += 1
                    if found:
                        cz["examples"].append(f'{r["id"]} {lab} echo PRESENT -> ms_parse miss')
                    else:
                        cz["fail"] += 1
                        cz["examples"].append(f'{r["id"]} {lab} echo ABSENT in MS')
                continue
            # C5b part marks vs MS echo bracket [N] (sequential label scan)
            mm = re.match(r"^([a-h])(?:\(([ivx]+)\))?$", lab)
            c3 = count("C5b_part_marks_vs_ms")
            if not mm or seg is None:
                continue
            c3["n"] += 1
            rx = r"\(\s*%s\s*\)" % mm.group(1) + (r"\s*\(\s*%s\s*\)" % mm.group(2) if mm.group(2) else "")
            cursor = seg[0]
            for _ in range(12):
                m = re.compile(rx).search(ms_txt, cursor, seg[1])
                if not m:
                    break
                nb = re.compile(r"\[(\d+)\]").search(ms_txt, m.end(), min(m.end() + 900, len(ms_txt)))
                if nb:
                    ms_n = int(nb.group(1))
                    if p["marks"] is not None and ms_n == p["marks"]:
                        pass
                    else:
                        c3["fail"] += 1
                        c3["examples"].append(f'{r["id"]} {lab} paper={p["marks"]} ms=[{ms_n}]')
                    cursor = nb.end()
                    break
                cursor = m.end()
            else:
                c3["fail"] += 1
                c3["examples"].append(f'{r["id"]} {lab} label not found in MS segment')
        # C2-context: dump near-miss context for the 3 failing parts
        for p in r["parts"]:
            t = norm(p["text"])
            if t and t not in N:
                i = N.find(t[:25])
                ctx = N[max(0, i - 30):i + len(t) + 60] if i >= 0 else "(first 25 chars not found at all)"
                R["checks"].setdefault("C2_context", {"examples": []})["examples"].append(
                    f'{r["id"]} {p["label"]}: {ctx[:200]}')
        # cross-TZ contamination: distinctive stem window must not appear in a
        # different-TZ paper of same session+paper (P2/HLSL only; deep-sample)
        if r["paper"] == "2" and r["stem_text"]:
            pass  # done post-loop (needs all texts)
        asset_files = {a["file"] for a in (r.get("assets") or []) if a.get("file")}
        for p in r["parts"]:
            t = p["text"]; d = p.get("diagram")
            if d == "student_drawn":
                c = count("C6a_student_drawn_kw")
                c["n"] += 1
                if not re.search(r"\b(draw|construct|diagram|annotate|curve|axis|label)", t, re.I):
                    c["fail"] += 1; c["examples"].append(f'{r["id"]} {p["label"]}: {t[:70]}')
            elif d == "none":
                if re.search(r"\b(Figure|Table)\s*\d", t):
                    c = count("C6b_none_but_refs_data")
                    c["n"] += 1; c["fail"] += 1
                    c["examples"].append(f'{r["id"]} {p["label"]}: {t[:80]}')
                else:
                    ok("C6b_none_but_refs_data")
            elif d == "given_data":
                ok("C6c_given_data_present")
        # given_data flag w/o assets -> page_ref fallback must exist
        if "given_data_diagram" in r["review_flags"] and not any(os.path.exists(os.path.join(ROOT, a["file"])) for a in (r.get("assets") or []) if a.get("file")):
            has_ref = any(a.get("kind") == "page_ref" for a in (r.get("assets") or []))
            c = count("C6d_given_data_assets")
            c["n"] += 1
            if not has_ref: c["fail"] += 1; c["examples"].append(r["id"])
            else: pass
        else:
            count("C6d_given_data_assets")["n"] += 1
        # C7 SL purity: SL papers must not carry HL-extension parts
        if r["course"] == "SL":
            for p in r["parts"]:
                c = count("C7_SL_purity")
                c["n"] += 1
                if p.get("hl_extension_guess"):
                    c["fail"] += 1; c["examples"].append(f'{r["id"]} {p["label"]}')
        # C8 phantom/out-of-tree codes
        for p in r["parts"] + [{"topic_codes": r.get("topic_codes") or [], "label": "Q"}]:
            for code in (p.get("topic_codes") or []):
                c = count("C8_code_in_tree")
                c["n"] += 1
                if code not in REAL_VALID_CODES:
                    c["fail"] += 1; c["examples"].append(f'{r["id"]} {p["label"]} code={code}')

    # ---------- cross-TZ contamination (P2 stems must match only their own TZ) ----------
    other_p2 = {}
    for f in sorted(set(r["source"]["paper_file"] for r in recs if r["paper"] == "2")):
        other_p2[f] = norm(open(txt_for(f), encoding="utf-8", errors="replace").read())
    # ---------- cross-TZ contamination: a question PART must not appear in a
    # different-TZ paper (data texts are legitimately shared across TZs, so
    # parts — not stems — are the right probe)
    for r in recs:
        if r["paper"] != "2": continue
        for f, txt in other_p2.items():
            if f == r["source"]["paper_file"]: continue
            if os.path.basename(f).split("_")[0] != r["session"]: continue
            for p in r["parts"]:
                t = norm(p["text"])
                if t and len(t) > 25 and t in txt:
                    c = count("C9_part_cross_tz")
                    c["n"] += 1; c["fail"] += 1
                    c["examples"].append(f'{r["id"]} {p["label"]} also verbatim in {os.path.basename(f)}')

    # ---------- HLSL-shared 2024+ claim: cover lines + pre/post-2024 file diff ----------
    R["hlsl_test"] = []
    for sess, fname in [("2024-05", "2024-05_eco_p2_hl_tz1_paper.txt"), ("2025-05", "2025-05_eco_p2_hl_tz1_paper.txt"),
                        ("2026-05", "2026-05_eco_p2_hlsl_tz1_paper.txt"), ("2024-11", "2024-11_eco_p2_hl_na_paper.txt")]:
        p = os.path.join(CORPUS, "text", fname)
        if os.path.exists(p):
            head = open(p, encoding="utf-8", errors="replace").read(4000)
            m = re.search(r"(?im)^(higher level and standard level|standard level|higher level)\s*$", head)
            R["hlsl_test"].append((sess, fname, m.group(1) if m else "level-line not found in first pages"))
    for a, b in [("2023-11_eco_p2_sl_na_paper.pdf", "2023-11_eco_p2_hl_na_paper.pdf"),
                 ("2023-05_eco_p2_sl_na_paper.pdf", "2023-05_eco_p2_hl_na_paper.pdf")]:
        import hashlib
        ha = hashlib.sha256(open(os.path.join(CORPUS, "papers", a), "rb").read()).hexdigest()
        hb = hashlib.sha256(open(os.path.join(CORPUS, "papers", b), "rb").read()).hexdigest()
        R["hlsl_test"].append((a.split("_")[0], f"{a} vs {b}", "byte-identical" if ha == hb else "different bytes (separate SL/HL papers)"))

    # ---------- AO / difficulty crosstabs (command term sanity) ----------
    ct_ao = collections.Counter()
    for r in recs:
        for p in r["parts"]:
            ct_ao[(p.get("command_term") or "?", p["ao_guess"])] += 1
    R["ct_ao"] = {"%s|%s" % k: v for k, v in sorted(ct_ao.items(), key=lambda kv: -kv[1])[:25]}
    diff_marks = collections.Counter()
    for r in recs:
        for p in r["parts"]:
            diff_marks[(p["difficulty_guess"], (p["marks"] or 0) >= 10, (p["marks"] or 0) >= 5)] += 1
    R["diff_marks"] = {"%s|ge10=%s|ge5=%s" % k: v for k, v in sorted(diff_marks.items())}

    # ---------- deterministic deep sample ----------
    rng = random.Random(SEED)
    strata = collections.defaultdict(list)
    for r in recs:
        strata[(r["paper"], r["course"])].append(r["id"])
    sample = []
    quota = {("1", "SL"): 4, ("1", "HL"): 4, ("2", "SL"): 3, ("2", "HL"): 3,
             ("2", "HLSL"): 4, ("3", "HL"): 5}
    by_id = {r["id"]: r for r in recs}
    for k, ids in sorted(strata.items()):
        rng.shuffle(ids)
        sample += ids[:quota.get(k, 3)]
    R["sample_ids"] = sorted(sample)
    print("DEEP SAMPLE (seed=%d, n=%d): %s" % (SEED, len(sample), ", ".join(R["sample_ids"])))
    for sid in R["sample_ids"]:
        r = by_id[sid]
        print("\n" + "=" * 90)
        print(f'{sid}  course={r["course"]} paper={r["paper"]} tz={r["tz"]} total={r["total_marks"]} flags={r["review_flags"]}')
        print(f'  ms_file={os.path.basename((r.get("markscheme") or {}).get("source_file") or "?")}')
        if r["stem_text"]:
            print("  STEM:", norm(r["stem_text"])[:300])
        for p in r["parts"]:
            hl = "HL" if p.get("hl_extension_guess") else "  "
            print(f'  [{hl}] {p["label"]:6s} {str(p["marks"]):>4s}mk pg{p.get("page")} {p.get("diagram",""):<13s} codes={p["topic_codes"]} conf={p["topic_confidence"]} AO={p["ao_guess"]} diff={p["difficulty_guess"]}')
            print(f"        {norm(p['text'])[:150]}")
            blk = norm(((r.get("markscheme") or {}).get("parts") or {}).get(p["label"], ""))
            print(f"        MS[{p['label']}]: {blk[:130]}")
    print("\n" + "=" * 90 + "\nMECHANICAL CHECK RESULTS (full bank, n=%d):" % len(recs))
    for k, v in R["checks"].items():
        extra = ""
        nf, nn = v.get("fail", 0), v.get("n", 0)
        if k == "C1b_stem_coverage" and v.get("covs"):
            cs = sorted(v["covs"]); extra = " cov median=%.2f min=%.2f" % (cs[len(cs)//2], cs[0])
        print(f'{k}: {nf}/{nn} fail{extra}')
        for e in (v.get("examples") or [])[:10]:
            print(f"   ! {e}")
    print("\nHLSL 2024+ test:")
    for t in R["hlsl_test"]: print("  ", t)
    print("\ncommand_term x AO_guess (top):")
    for k, v in list(R["ct_ao"].items())[:18]: print(f"   {k}: {v}")
    print("\ndifficulty_guess x marks:")
    for k, v in R["diff_marks"].items(): print(f"   {k}: {v}")
    json.dump(R, open(os.path.join(ROOT, "data/review/_eco_mech.json"), "w"), indent=1)
    print("\n[written data/review/_eco_mech.json]")

if __name__ == "__main__":
    main()
