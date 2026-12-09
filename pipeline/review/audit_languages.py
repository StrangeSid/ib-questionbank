#!/usr/bin/env python3
"""REVIEW lane — Languages (data/mapping/languages) audit. READ-ONLY on source data."""
import json, os, re, random, collections, glob

ROOT = "/Users/sid/Documents/proj/ib-questionbank"
MAP = os.path.join(ROOT, "data/mapping/languages")
CORPUS = os.path.join(ROOT, "data/corpus/languages")
SEED = 20261209

def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()

def load(p):
    return [json.loads(l) for l in open(p) if l.strip()]

_txt_index = None
def txt_for(fname):
    global _txt_index
    if _txt_index is None:
        _txt_index = {}
        for p in glob.glob(os.path.join(CORPUS, "**", "*.txt"), recursive=True):
            _txt_index[os.path.basename(p)] = p
    if not fname: return ""
    key = os.path.basename(fname)
    p = _txt_index.get(key)
    if p is None:
        # try .pdf -> .txt stem variants
        p = _txt_index.get(key.replace(".pdf", ".txt"))
    return open(p, encoding="utf-8", errors="replace").read() if p else ""

def main():
    recs = load(os.path.join(MAP, "questions.jsonl"))
    R = {"checks": collections.OrderedDict()}
    def count(name):
        R["checks"].setdefault(name, {"n": 0, "fail": 0, "examples": []})
        return R["checks"][name]
    def ok(name): count(name)["n"] += 1
    def fail(name, ex):
        c = count(name); c["n"] += 1; c["fail"] += 1
        if len(c["examples"]) < 10: c["examples"].append(ex)

    cache = {}
    def src_txt(r):
        f = (r.get("source") or {}).get("paper_file")
        if f not in cache: cache[f] = norm(txt_for(f))
        return cache[f]

    for r in recs:
        t = src_txt(r)
        # L1 stem fidelity (skip copyright-removed placeholders)
        if "text_missing_copyright" not in r["review_flags"] and r["stem_text"].strip():
            c = count("L1_stem_in_paper")
            c["n"] += 1
            st = norm(r["stem_text"])
            # P1 stems / text titles may be short; use first 60 chars
            probe = st[:60]
            if probe and probe in t: pass
            else:
                c["fail"] += 1; c["examples"].append(f'{r["id"]}: {st[:70]}')
        # L2 parts fidelity + marks sum
        if r.get("parts"):
            s = sum(p.get("marks") or 0 for p in r["parts"])
            c = count("L2_parts_marks_sum")
            c["n"] += 1
            if s != r["total_marks"]:
                c["fail"] += 1; c["examples"].append(f'{r["id"]} parts_sum={s} total={r["total_marks"]} nparts={len(r["parts"])}')
            for p in r["parts"]:
                c = count("L2_part_in_paper")
                c["n"] += 1
                pt = norm(p.get("text", ""))
                probe = pt[:55]
                if probe and probe in t: pass
                else:
                    c["fail"] += 1; c["examples"].append(f'{r["id"]} part {p.get("label")}: {pt[:60]}')
            # MS keys cover parts?
            keys = set(((r.get("markscheme") or {}).get("parts") or {}).keys())
            labels = set(str(p["label"]) for p in r["parts"])
            c = count("L5_ms_keys_cover_parts")
            c["n"] += 1
            if labels - keys:
                c["fail"] += 1; c["examples"].append(f'{r["id"]} missing MS for parts {sorted(labels - keys)[:6]}')
            # empty MS blocks?
            ms = (r.get("markscheme") or {}).get("parts") or {}
            empt = [k for k, v in ms.items() if not norm(str(v))]
            c = count("L5_ms_block_empty")
            c["n"] += 1
            if empt:
                c["fail"] += 1; c["examples"].append(f'{r["id"]} empty MS blocks {empt[:6]}')
        # L3 code <-> facet theme consistency (FR B/ab P2)
        fac = r.get("facets") or {}
        theme = fac.get("theme")
        if theme and theme != "X":
            code = (r["topic_codes"] or [""])[0]
            m = re.search(r"\.(lis|read)\.([A-E])\.", code)
            if m:
                c = count("L3_theme_code_vs_facet")
                c["n"] += 1
                if m.group(2) != theme:
                    c["fail"] += 1; c["examples"].append(f'{r["id"]} facet theme={theme} code={code}')
        # L4 audio_missing on all listening
        if r["paper"].endswith("L") or fac.get("skill") == "listening":
            c = count("L4_audio_missing_flag")
            c["n"] += 1
            if "audio_missing" not in r["review_flags"]:
                c["fail"] += 1; c["examples"].append(f'{r["id"]} listening without audio_missing')
        # L6 copyright records: stem placeholder + theme conf low?
        if "text_missing_copyright" in r["review_flags"]:
            c = count("L6_copyright_stem")
            c["n"] += 1
            if not norm(r["stem_text"]):
                c["fail"] += 1; c["examples"].append(f'{r["id"]} empty stem')
        # L7 EN P1: facet text_type vs code suffix
        if r["subject"].startswith("English") and r["paper"] == "1":
            tt = fac.get("text_type")
            code = (r["topic_codes"] or [""])[0]
            c = count("L7_en_p1_texttype_present")
            c["n"] += 1
            if not tt:
                c["fail"] += 1; c["examples"].append(f'{r["id"]} no facet text_type code={code}')
            c2 = count("L7b_en_p1_code_unknown")
            c2["n"] += 1
            if ".unknown." in code:
                c2["examples"].append(f'{r["id"]} tt={tt} copyright={"text_missing_copyright" in r["review_flags"]}')

    # L8 per-paper totals
    per = collections.defaultdict(list)
    for r in recs:
        per[(r["subject"], r["session"], r["tz"], r["course"], r["paper"])].append(r)
    EXPECT = {("French B", "2R"): 40, ("French B", "2L"): 25, ("French ab initio", "2R"): 40, ("French ab initio", "2L"): 25}
    for k, g in sorted(per.items()):
        subj, sess, tz, course, pap = k
        if (subj, pap) in EXPECT:
            c = count("L8_paper_total")
            c["n"] += 1
            tot = sum(r["total_marks"] for r in g)
            if tot != EXPECT[(subj, pap)]:
                c["fail"] += 1; c["examples"].append(f'{k} sum={tot} n={len(g)} expect={EXPECT[(subj, pap)]}')
        if subj.startswith("English") and pap == "2":
            c = count("L8b_en_p2_marks_by_era")
            c["n"] += 1
            exp = 25 if g[0]["era"] == "eng-2026" else 30
            if any(r["total_marks"] != exp for r in g):
                c["fail"] += 1; c["examples"].append(f'{k} era={g[0]["era"]} marks={[r["total_marks"] for r in g]} exp={exp}')
    # EN P1 SL/HL same passages per TZ?
    enp1 = collections.defaultdict(dict)
    for r in recs:
        if r["subject"].startswith("English") and r["paper"] == "1":
            enp1[(r["session"], r["tz"])][r["course"]] = enp1[(r["session"], r["tz"])].get(r["course"], []) + [r]
    for k, lv in sorted(enp1.items()):
        if "SL" in lv and "HL" in lv:
            c = count("L9_en_p1_sl_hl_same_passages")
            c["n"] += 1
            sl_snip = sorted(norm((x.get("facets") or {}).get("passage_snippet", ""))[:40] for x in lv["SL"])
            hl_snip = sorted(norm((x.get("facets") or {}).get("passage_snippet", ""))[:40] for x in lv["HL"])
            if sl_snip != hl_snip:
                c["fail"] += 1; c["examples"].append(f'{k} SL={sl_snip} HL={hl_snip}')

    # deep sample
    rng = random.Random(SEED)
    strata = collections.defaultdict(list)
    for r in recs:
        strata[(r["subject"], r["paper"])].append(r["id"])
    quota = {("French B", "1"): 4, ("French B", "2R"): 4, ("French B", "2L"): 3,
             ("French ab initio", "1"): 3, ("French ab initio", "2R"): 3, ("French ab initio", "2L"): 2,
             ("English A Lang & Lit", "1"): 5, ("English A Lang & Lit", "2"): 3}
    sample = []
    for k in sorted(strata):
        ids = strata[k][:]; rng.shuffle(ids)
        sample += ids[:quota.get(k, 2)]
    by_id = {r["id"]: r for r in recs}
    print("LANG DEEP SAMPLE (seed=%d, n=%d): %s" % (SEED, len(sample), ", ".join(sample)))
    for sid in sample:
        r = by_id[sid]
        print(f'\n==== {sid} tot={r["total_marks"]} conf={r["topic_confidence"]} flags={r["review_flags"]}')
        print(f'  codes={r["topic_codes"]} facets={r.get("facets")}')
        print(f'  stem: {norm(r["stem_text"])[:200]}')
        for p in r.get("parts", [])[:10]:
            ms = norm(str(((r.get("markscheme") or {}).get("parts") or {}).get(str(p["label"]), "")))
            print(f'  part {p["label"]}: {p.get("marks")}mk :: {norm(p.get("text",""))[:100]}  || MS: {ms[:80]}')

    print("\n" + "=" * 80 + "\nMECHANICAL CHECK RESULTS:")
    for k, v in R["checks"].items():
        print(f'{k}: {v["fail"]}/{v["n"]} fail')
        for e in v["examples"][:10]:
            print(f"   ! {e}")
    json.dump(R, open(os.path.join(ROOT, "data/review/_lang_mech.json"), "w"), indent=1, default=str)

if __name__ == "__main__":
    main()
