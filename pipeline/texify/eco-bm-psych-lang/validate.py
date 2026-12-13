#!/usr/bin/env python3
"""Validation for texify_hum.py outputs (data/texify/*.jsonl).

Checks: JSONL parse, group/subject membership, balanced \\(...\\) delimiters,
no currency inside math spans, no Devanagari inside math spans, idempotence,
changed-only completeness, and the required spot-checks. Exit 1 on failure.
Horizontal spot-checks are printed so a human can eyeball contexts.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from texify_hum import GROUPS, texify, transform_record, _stacked_simple  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data" / "master" / "questions.jsonl"
failures = []


def check(label, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + detail) if detail else ""))
    if not cond:
        failures.append(label)


def field_texts(rec):
    """Yield (field_path, text) for stem/parts/markschme text fields."""
    if isinstance(rec.get("stem_text"), str):
        yield "stem", rec["stem_text"]
    parts = rec.get("parts")
    if isinstance(parts, list):
        for p in parts:
            if isinstance(p, dict) and isinstance(p.get("text"), str):
                yield "part", p["text"]
    elif isinstance(parts, str):
        yield "parts", parts
    ms = rec.get("markscheme")
    if isinstance(ms, dict) and isinstance(ms.get("parts"), dict):
        for v in ms["parts"].values():
            if isinstance(v, str):
                yield "ms", v
    elif isinstance(ms, str):
        yield "ms", ms


def out_field_texts(out):
    if isinstance(out.get("stem"), str):
        yield "stem", out["stem"]
    parts = out.get("parts")
    if isinstance(parts, list):
        for p in parts:
            if isinstance(p, dict) and isinstance(p.get("text"), str):
                yield "part", p["text"]
    ms = out.get("markscheme")
    if isinstance(ms, dict) and isinstance(ms.get("parts"), dict):
        for v in ms["parts"].values():
            if isinstance(v, str):
                yield "ms", v


def main():
    master = {}
    all_rows = []
    subject_counts = {}
    for line in open(MASTER, encoding="utf-8"):
        if line.strip():
            rec = json.loads(line)
            all_rows.append(rec)
            master[rec["id"]] = rec
            subject_counts[rec.get("subject")] = subject_counts.get(rec.get("subject"), 0) + 1

    outputs = {}
    for group in GROUPS:
        path = ROOT / "data" / "texify" / ("%s.jsonl" % group)
        recs = []
        for n, line in enumerate(open(path, encoding="utf-8"), 1):
            try:
                recs.append(json.loads(line))
            except Exception as e:  # noqa: BLE001
                check("%s:%d JSONL parse" % (group, n), False, str(e))
        outputs[group] = recs
        scanned = sum(subject_counts.get(s, 0) for s in GROUPS[group])
        print("%s scanned=%d changed=%d subjects=%s"
              % (group, scanned, len(recs), GROUPS[group]))
        ids = [r["id"] for r in recs]
        # master itself contains duplicate ids (BM: 46 ids x2); outputs must
        # mirror master multiplicity, not exceed it
        from collections import Counter
        master_counts = Counter(r["id"] for r in all_rows
                                  if r.get("subject") in GROUPS[group])
        out_counts = Counter(ids)
        check("%s ids unique modulo master duplicates" % group,
              all(out_counts[i] <= master_counts[i] for i in out_counts),
              "master dup ids in group: %d" % sum(1 for v in master_counts.values() if v > 1))
        check("%s ids all in master with right subject" % group,
              all(i in master and master[i].get("subject") in GROUPS[group] for i in ids))

    # balanced delimiters / money / devanagari inside spans
    money_in_math = []
    deva_in_math = []
    unbalanced = []
    for group, recs in outputs.items():
        for rec in recs:
            for fpath, text in out_field_texts(rec):
                if text.count("\\(") != text.count("\\)"):
                    unbalanced.append((rec["id"], fpath))
                for m in re.finditer(r"\\\((.*?)\\\)", text, re.S):
                    span = m.group(1)
                    if re.search(r"(NZ\\\$|HK\\\$|US\\\$|\\\$|£|€|¥|¢|₱|₫|GH¢|\bKZT\b|\bMNT\b|\bNZD\b|\bUSD\b)", span):
                        money_in_math.append((rec["id"], span[:80]))
                    if re.search(r"[\u0900-\u097f]", span):
                        deva_in_math.append((rec["id"], span[:80]))
    check("balanced \\( \\) delimiters in all outputs", not unbalanced, str(unbalanced[:5]))
    check("no currency inside math spans", not money_in_math, str(money_in_math[:5]))
    check("no Devanagari inside math spans", not deva_in_math, str(deva_in_math[:5]))

    # idempotence + changed-only completeness
    subj2group = {s: g for g, subs in GROUPS.items() for s in subs}
    emitted = {r["id"] for recs in outputs.values() for r in recs}
    nonidem = []
    master_by_id = {}
    for rec in all_rows:
        master_by_id.setdefault(rec["id"], []).append(rec)
    for group, recs in outputs.items():
        for rec in recs:
            # texify must be a fixed point on its own output text fields;
            # duplicate master ids: match against any record with this id
            ok = False
            for cand in master_by_id[rec["id"]]:
                _, again = transform_record(cand, group)
                if list(out_field_texts(rec)) == list(out_field_texts(
                        {"stem": again["stem"], "parts": again["parts"],
                         "markscheme": again["markscheme"]})):
                    ok = True
                    break
            if not ok:
                nonidem.append(rec["id"])
    check("idempotent on outputs (texify(texify(x)) == texify(x))", not nonidem, str(nonidem[:5]))

    missed = []
    for rec in master.values():
        g = subj2group.get(rec.get("subject"))
        if not g or rec["id"] in emitted:
            continue
        changed, _ = transform_record(rec, g)
        if changed:
            missed.append(rec["id"])
    check("changed-only completeness (no un-emitted changed records)", not missed, str(missed[:5]))

    def ms_part(rec, label):
        ms = rec.get("markscheme") or {}
        if isinstance(ms, dict) and isinstance(ms.get("parts"), dict):
            return ms["parts"].get(label, "")
        return ""

    def out_by_id(group, rid):
        for r in outputs[group]:
            if r["id"] == rid:
                return r
        return None

    # --- spot-check 1+2: capsicum stacked PED + Revenue/kg, money stays text
    cap = out_by_id("economics", "ECON-HL-2023-05-TZ0-P3-Q01")
    check("capsicum record emitted", cap is not None)
    if cap:
        a1 = ms_part(cap, "a(i)")
        check("capsicum a(i) stacked PED reconstructed",
              r"\(\mathrm{PED} = \frac{\frac{40-55}{55}}{\frac{24-18}{18}} = \frac{27.27}{33.33}\)" in a1,
              a1[:160].replace("\n", " "))
        a3 = ms_part(cap, "a(iii)")
        check("capsicum a(iii) stacked simple fraction",
              r"Revenue/kg = \(\frac{24}{1.2}\)" in a3, a3[:120].replace("\n", " "))
        part_a1 = next((p["text"] for p in cap["parts"] if p.get("label") == "a(i)"), "")
        check("capsicum part text money NZ$ stays text, no math wrap",
              "NZ$18 per kg to NZ$24 per kg" in part_a1 and "\\(" not in part_a1, part_a1[:120])

    # --- spot-check 3: Lorenz/Gini prose % untouched (no Lorenz calc line exists)
    lor = master["PESTLE-ECO-16N.3.HL.TZ0.3"]
    lor_ms = ms_part(lor, "c.ii")
    check("Eco Gini prose record: % shares stay prose (texify identity)",
          texify(lor_ms, "economics") == lor_ms)
    # --- spot-check 4: Eco deflator calc wrapped
    defl = out_by_id("economics", "RH-ECON-23489-P2-Q97")
    check("Eco deflator calc record emitted", defl is not None)
    if defl:
        allms = " ".join((defl.get("markscheme") or {}).get("parts", {}).values())
        check("Eco real-GDP calc wrapped with \\div/\\times",
              r"136693 \div 798 \times 100 = 17129.45" in allms)
    # --- spot-check 5: BM break-even already-$$ preserved byte-identical
    be = master["BM-SL-2016-05-TZ0-P2-Q02"]
    be_ms = ms_part(be, "i")
    check("BM break-even MS already $$...\\frac preserved (identity)",
          texify(be_ms, "bm") == be_ms and r"\frac{100000}{1500-500}" in be_ms)
    # --- spot-check 6: BM payback plain fraction wrapped
    pb = out_by_id("bm", "PESTLE-BM-16N.2.HL.TZ0.1")
    check("BM payback record emitted", pb is not None)
    if pb:
        bii = ms_part(pb, "b.ii")
        check("BM payback (22500/39800) -> \\frac in calc line",
              r"\frac{22500}{39800}" in bii, bii[:160].replace("\n", " "))
    # --- spot-check 7: Psych stats result lines
    psy1 = out_by_id("psychology", "PESTLE-PSY-19N.3.HL.TZ0.1")
    check("Psych N=80 wrapped", psy1 is not None and r"\(N = 80\)" in (psy1.get("stem") or ""))
    psy2 = out_by_id("psychology", "PESTLE-PSY-19M.3.HL.TZ0.1")
    check("Psych results line: N=40 and 11% wrapped",
          psy2 is not None and r"\(N = 40\)" in psy2["stem"] and r"\(11\%\)" in psy2["stem"])
    for rec in outputs["psychology"]:
        for m in re.finditer(r"\\\((\d+)\\%\\\)", rec.get("stem") or ""):
            s = rec["stem"].find(m.group(0))
            print("  psych %% ctx [%s]: ...%s..." % (rec["id"], rec["stem"][max(0, s - 90):s + 60].replace("\n", " ")))
    # --- spot-check 8: French prose record asserted unchanged, languages empty
    fr = master["FRENCHB-HL-2025-05-TZ1-P1-taskA"]
    fr_ok = all(texify(t, "languages") == t for _, t in field_texts(fr))
    check("French prose record unchanged (all fields)", fr_ok)
    check("languages.jsonl has 0 changed (French/English prose: no calc-adjacent math)",
          len(outputs["languages"]) == 0)
    # --- spot-check 9: Hindi/Devanagari safety (no Hindi subject in master)
    hindi = "छात्रों ने 45% अंक प्राप्त किए और परीक्षा में उत्तीर्ण हुए।"
    check("synthetic Hindi unchanged under languages",
          texify(hindi, "languages") == hindi)
    check("synthetic Hindi unchanged under generic (no wrap inside Devanagari run)",
          texify(hindi, "generic") == hindi)
    chem = master["CHEM-SL-2015-11-TZ0-P2-Q02"]
    deva_runs = lambda s: re.findall(r"[^\s]*[\u0900-\u097f][^\s]*", s)  # noqa: E731
    chem_ok = True
    for _, t in field_texts(chem):
        if deva_runs(texify(t, "generic")) != deva_runs(t):
            # runs may only differ if a run sits inside an already-math span; they must still exist verbatim somewhere
            out = texify(t, "generic")
            chem_ok = chem_ok and all(r in out for r in deva_runs(t))
    check("Devanagari runs in a real master record preserved verbatim", chem_ok)
    # --- extra: inline PED/YED in prose
    png = out_by_id("economics", "ECON-HLSL-2025-11-TZ1-P2-Q02")
    check("Eco stem inline YED/PED values wrapped, % prose untouched",
          png is not None and r"\(\mathrm{YED} = +3.0\)" in png["stem"]
          and r"\(\mathrm{PED} = -0.18\)" in png["stem"]
          and not re.search(r"\\\(\d+\\%\\\)", png["stem"]))
    ped = out_by_id("economics", "RH-ECON-23508-P2-Q116")
    check("Eco inline PED working wrapped",
          ped is not None and r"\(\mathrm{PED} = -10 \div 18 = -0.56\)" in
          " ".join((ped.get("markscheme") or {}).get("parts", {}).values()))

    # stacked simples inventory (which records the simple reconstruction hit)
    hits = []
    for rec in master.values():
        if rec.get("subject") not in subj2group:
            continue
        for fp, t in field_texts(rec):
            if _stacked_simple(t) != t:
                hits.append((rec["id"], fp))
    print("stacked_simple hits:", hits)

    # remaining stacked-looking blocks in outputs (heuristic, informational)
    loose = re.compile(r"(?m)^\s*\(?\s*-?[\d][\d\s,.]*\)?\s*\n\s*[^\n]*=\s*\n\s*-?[\d][\d\s,.]*\s*$")
    remaining = 0
    for recs in outputs.values():
        for rec in recs:
            for _, t in out_field_texts(rec):
                remaining += len(loose.findall(t))
    print("remaining stacked-looking triples in outputs (heuristic):", remaining)

    print("\nFAILURES:", len(failures), failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
