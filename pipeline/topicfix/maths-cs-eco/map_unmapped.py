#!/usr/bin/env python3
"""Map unmapped records for Maths AA/AI + CS + Economics.

Reads data/master/questions.jsonl (read-only). Writes
data/topicfix/maths-cs-eco_corrections.jsonl with rows:
  {id, subject, topic_codes, confidence, basis, stem_sig}
confidence in {high, med, low} (master vocabulary).

Method per subject:
  CS - 254/283 records carry old-syllabus codes verbatim in
       source.subtopics_verbatim -> those codes, high. Remaining 29
       (18 Paper-3 case-study stubs + 11 Paper-1) via keyword rules over
       stem+parts (parts carry the real P3 sub-questions).
  Maths - ordered keyword rules over stem+parts (patterns checked against
       how mapped records with the same phrases are coded); residual via a
       strict token-overlap nearest-neighbour fallback over mapped records
       of the same subject. Anything still unclear is left unassigned and
       reported (not guessed).
  Eco - pipeline/eco-bm-psych/taxonomy.py tag_eco() over stem+parts, plus a
       small supplement for firm-cost P3 quant stems the taxonomy misses,
       plus an old-2013-guide slug -> 2022-code crosswalk for Pestle records
       (their slugs use the pre-2022 numbering, so translation is by slug
       content, never numeric identity).

Stdout: before/after unmapped counts per subject, confidence distribution,
residual unassigned list, and every assignment for eyeballing during dev.
"""
import json
import re
import hashlib
import collections
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data/master/questions.jsonl"
OUT = ROOT / "data/topicfix/maths-cs-eco_corrections.jsonl"

_spec = importlib.util.spec_from_file_location(
    "eco_taxonomy", ROOT / "pipeline/eco-bm-psych/taxonomy.py")
taxonomy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(taxonomy)
tag_eco = taxonomy.tag_eco

def text_of(r):
    return (r.get("stem_text") or "") + " " + " ".join(
        p.get("text", "") for p in r.get("parts") or [])

def stem_sig(r):
    s = re.sub(r"\s+", " ", (r.get("stem_text") or "")).strip()
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]

def rx(pat):
    return re.compile(pat, re.I)

# ---------------------------------------------------------------- CS
CS_SLUG_RE = re.compile(r"^(?:topic-)?(\d)-(\d+)-|^([a-d])-(\d+)-")
def cs_codes_from_slugs(slugs):
    codes = []
    for s in slugs:
        m = CS_SLUG_RE.match(s)
        if not m:
            continue
        code = (f"{m.group(3).upper()}.{m.group(4)}" if m.group(3)
                else f"{m.group(1)}.{m.group(2)}")
        if code not in codes:
            codes.append(code)
    return codes[:3]

# (pattern, codes, confidence, basis-label) - first hit wins
CS_RULES = [
    (rx(r"genetic algorithm|heuristic|elitism|crossover|roulette wheel|mutation rate|premature convergence|offspring"),
     ["B.1"], "med", "kw:genetic/heuristic algorithms (Option B modelling)"),
    (rx(r"peer-2-peer|peer to peer|P2P|blockchain|entropy"),
     ["C.3"], "med", "kw:P2P/blockchain (Option C distributed web)"),
    (rx(r"bioinformatics|fuzzy logic|medical image|ultrasound|CT scan|health records|EHR|augmented reality|diagnosis|health centre|health carers|chronically sick|remote mountain|hospital"),
     ["B.1"], "low", "kw:P3 medicine case-study parts (no clean option home)"),
    (rx(r"off-the-shelf|bespoke|compatibility issues?"), ["1.2"], "low",
     "kw:system acquisition/prototyping (Topic 1.2)"),
    (rx(r"data tier|EMIS"), ["A.2"], "low", "kw:data tier (Option A databases)"),
    (rx(r"TCP/IP|socket"), ["C.3"], "med", "kw:socket/TCP-IP (Option C distributed)"),
    (rx(r"application programming interface|\bAPI\b|smartphone app|mobile app|Bangbai|\bapp\b"),
     ["C.1"], "low", "kw:app/API (Option C creating the web)"),
    (rx(r"usability"), ["1.1"], "med", "kw:usability (Topic 1.1 systems)"),
    (rx(r"primary (and secondary )?storage|secondary storage|binary number|compression of data|XOR|logic gate|truth table"),
     ["2.1"], "med", "kw:data representation/storage/logic (Topic 2.1)"),
    (rx(r"print jobs|shared printers|queue|network is set up|networked computer|non-sensitive|malware|virus"),
     ["3.1"], "med", "kw:network setup/security (Topic 3.1)"),
    (rx(r"selection sort|bubble sort|sorting|sorted"), ["4.2"], "med",
     "kw:sorting algorithms (Topic 4.2)"),
    (rx(r"trace table|loop while|end loop"), ["4.3"], "med",
     "kw:trace table/loop (Topic 4.3 programming)"),
    (rx(r"prototype"), ["1.2"], "med", "kw:prototyping (Topic 1.2 system design)"),
    (rx(r"database|\bSQL\b|primary key"), ["A.2"], "med", "kw:database (Option A)"),
    (rx(r"simulation|model(ling)?\b"), ["B.2"], "low", "kw:simulation/model (Option B)"),
    (rx(r"\bweb\b|website|search engine"), ["C.1"], "low", "kw:web (Option C)"),
    (rx(r"object|class|inheritance|polymorphism"), ["D.1"], "low", "kw:OOP (Option D)"),
    (rx(r"algorithm"), ["4.2"], "low", "kw:algorithm (Topic 4.2, fallback)"),
]

def map_cs(r):
    slugs = (r.get("source") or {}).get("subtopics_verbatim") or []
    codes = cs_codes_from_slugs(slugs)
    if codes:
        return codes, "high", "pestle_slug:" + ",".join(slugs)
    text = re.sub(r"\s+", " ", text_of(r))
    for pat, cc, conf, basis in CS_RULES:
        if pat.search(text):
            return cc, conf, basis
    return ["4.2"], "low", "fallback:no slug, no keyword hit (Topic 4.2)"

# ---------------------------------------------------------------- Maths
def hl(r):
    return str(r.get("course") or "").upper().startswith("H")

# (pattern, codes-or-fn, confidence, basis)
MATHS_AA_RULES = [
    (rx(r"distinct real roots|discriminant"), ["SL 2.7"], "high", "kw:discriminant/distinct roots"),
    (rx(r"cos ?2\\theta|sin\^\{?2\}?\\theta.*cos\\theta|2\\sin|solve.*(sin|cos)"), ["SL 3.8"], "high", "kw:solving trig equations"),
    (rx(r"P\(B\|A\)|P\(A \\cup B\)|independent"), ["SL 4.11"], "med", "kw:conditional probability + independence test"),
    (rx(r"altitude.*temperature|depth.*water temperature|scatter|line of best fit|Pearson|regression"),
     ["SL 4.4"], "high", "kw:Pearson/regression bivariate data"),
    (rx(r"bacteria.*modelled|P\(t\)\s*=\s*\d+e\^|population.*modelled by.*e\^|turtles.*modelled"),
     ["SL 2.9"], "med", "kw:exponential modelling function"),
    (rx(r"expansion of|coefficient of|binomial"), lambda r: (["AHL 1.10"] if hl(r) else ["SL 1.9"]), "high", "kw:binomial expansion/coefficient"),
    (rx(r"solid of revolution|rotated.*about"), ["AHL 5.17"], "high", "kw:volume of revolution"),
    (rx(r"arg\(z\)|\\barg\b.*complex|z\s*=\s*1 \+ cos"), ["AHL 1.13"], "med", "kw:complex modulus/argument (polar)"),
    (rx(r"open-?topped box|cardboard.*folded|volume.*optim"), ["SL 5.8"], "med", "kw:optimisation (max/min, SL 5.8 slug)"),
    (rx(r"password|characters.*used.*once|selects? \d+ (additional )?questions|randomly selects"),
     ["AHL 1.10"], "med", "kw:counting permutations/combinations"),
    (rx(r"g\(f\(x\)\)|composite"), ["SL 2.5"], "high", "kw:composite functions"),
    (rx(r"8\\sin|sin\\cos|double.when"), ["SL 3.6"], "med", "kw:sin2x double-angle + integral"),
    (rx(r"[\u222b\uf0f2]|\\int|\bdu\b"), ["SL 5.10"], "med", "kw:indefinite integration (integral sign)"),
    (rx(r"\\log|\blog\b|\\ln\(e\)|log.*equation|solve the equation.*log"), ["SL 1.7"], "high", "kw:log laws/equations"),
    (rx(r"box-and-whisker|box plot"), ["SL 4.2"], "high", "kw:box-and-whisker plots (SL 4.2 slug)"),
    (rx(r"64i|Cartesian form|complex.*roots|z\^\{?\d"), ["AHL 1.14"], "med", "kw:complex roots/cartesian"),
    (rx(r"exchange rate|commission|changed .* into|exchanges .* dollars"),
     ["SL 1.1"], "med", "kw:currency conversion (operations/percentages)"),
    (rx(r"perimeter.*garden|width.*shorter than its length|Business Class or Economy"),
     ["SL 2.10"], "med", "kw:setting up/solving linear equations"),
    (rx(r"substitution u\s*=|u = x|u = 2x|u = \\sqrt"), ["SL 5.10"], "med", "kw:indefinite integration (reverse chain/substitution)"),
    (rx(r"roots of the equation f\(u\)|f\(u\)\s*=.*expand|Write down the .* roots"),
     ["SL 2.4"], "low", "kw:function roots/key features"),
    (rx(r"\\int"), ["SL 5.10"], "med", "kw:indefinite integration"),
    (rx(r"\\alpha|\\beta|sine rule|cosine rule"), ["SL 3.2"], "med", "kw:2D trig sine/cosine rule"),
]

MATHS_AI_RULES = [
    (rx(r"number sets|belong to.*\bN\s*,\s*Z\s*,\s*Q\b"), ["SL 1.1"], "low", "kw:number sets (best-fit SL 1.1)"),
    (rx(r"exchange rate|commission|changed .* into|exchanges .* dollars"),
     ["SL 1.1"], "med", "kw:currency conversion (operations/percentages)"),
    (rx(r"box-and-whisker|box plot"), ["SL 4.2"], "high", "kw:box-and-whisker plots (SL 4.2 slug)"),
    (rx(r"subsequent row|each row has .* more seats|first row has"), ["SL 1.2"], "high", "kw:arithmetic sequence (rows)"),
    (rx(r"increases each day|walks a distance|arithmetic"), ["SL 1.2"], "med", "kw:arithmetic sequence"),
    (rx(r"nominal annual interest|compound(ed|ing) (monthly|quarterly|annually)"), ["SL 1.4"], "high", "kw:compound interest/financial apps"),
    (rx(r"h'\(t\)|h'\(x\)|ball thrown"), ["SL 5.6"], "med", "kw:derivative/stationary maximum (SL 5.6 slug)"),
    (rx(r"semicircular window|rectangular glass"), ["SL 3.2"], "med", "kw:2D trig in semicircle"),
    (rx(r"wiper blade|angle.*swept|sector"), ["SL 3.4"], "med", "kw:circle arc/sector area"),
    (rx(r"boats? .*displacement|displacement.*equation|kinematic"),
     ["AHL 5.13"], "med", "kw:kinematics problems (AHL 5.13 slug)"),
    (rx(r"directly proportional|cube of its height|modeled by|modelled by|can be model|given by the equation|is given by|population .*model|uses the model|model:"),
     ["SL 2.5"], "med", "kw:modelling functions (SL 2.5 slug)"),
    (rx(r"correct to one decimal|correct to the nearest|upper bound|lower bound|absolute error|percentage error|approximat"),
     ["SL 1.6"], "med", "kw:rounding/bounds/approximating (SL 1.6 slug)"),
    (rx(r"cylinder|rectangular boxes|packaged in"), ["SL 3.1"], "med", "kw:3D volume/surface (SL 3.1 slug)"),
    (rx(r"correlation|regression|Pearson|Spearman"), ["SL 4.4"], "med", "kw:Pearson/regression"),
    (rx(r"hypothesis|chi-squared|t-test|confidence interval"), ["SL 4.11"], "med", "kw:hypotheses/tests (SL 4.11 slug)"),
    (rx(r"Poisson|binomial distribution"), ["SL 4.8"], "med", "kw:probability distribution"),
]

STOP = set("the and for with from that this are was were will would can its it in of to a an on at by be as or not".split())
def tokens(text):
    return {t for t in re.findall(r"[a-z]{3,}", text.lower()) if t not in STOP}

def nn_fallback(r, mapped):
    """Strict NN: top-5 mapped neighbours (same subject) by token overlap;
    assign only if >=4 share the same first code and overlap is strong."""
    rt = tokens(text_of(r))
    if len(rt) < 5:
        return None
    scored = []
    for m in mapped:
        ov = len(rt & m["_tok"])
        if ov >= 6:
            scored.append((ov, m))
    scored.sort(key=lambda x: -x[0])
    top = scored[:5]
    if len(top) < 4:
        return None
    codes = [m["topic_codes"][0] for _, m in top]
    first, n = collections.Counter(codes).most_common(1)[0]
    if n >= 4 and top[0][0] >= 8:
        return [first], "med", f"nn_top5:{n}/5 overlap={top[0][0]}"
    return None

def map_maths(r, mapped):
    rules = MATHS_AA_RULES if r["subject"] == "Mathematics AA" else MATHS_AI_RULES
    text = re.sub(r"\s+", " ", text_of(r))
    for pat, codes, conf, basis in rules:
        if pat.search(text):
            cc = codes(r) if callable(codes) else list(codes)
            return cc, conf, basis
    return nn_fallback(r, mapped)

# ---------------------------------------------------------------- Eco
# Old (2013-guide) Pestle slug -> 2022 codes, coarse, by slug content.
ECO_SLUG_XWALK = {
    "1-1-competitive-markets-demand-and-supply": ["2.1", "2.2", "2.3"],
    "1-2-elasticity": ["2.5", "2.6"],
    "1-3-government-intervention": ["2.7", "2.8"],
    "1-4-market-failure": ["2.8", "2.9", "2.10"],
    "1-5-theory-of-the-firm-and-market-structures": ["2.11"],
    "2-1-the-level-of-overall-economic-activity": ["3.1"],
    "2-2-aggregate-demand-and-aggregate-supply": ["3.2"],
    "2-3-macroeconomic-objectives": ["3.3"],
    "2-4-fiscal-policy": ["3.6"],
    "2-5-monetary-policy": ["3.5"],
    "2-6-supply-side-policies": ["3.7"],
    "3-1-international-trade": ["4.1", "4.2"],
    "3-2-exchange-rates": ["4.5"],
    "3-3-the-balance-of-payments": ["4.6"],
    "3-4-economic-integration": ["4.4"],
    "3-5-terms-of-trade": ["4.1"],
    "4-1-economic-development": ["4.7", "4.8", "4.9", "4.10"],
    "4-3-the-role-of-domestic-factors": ["4.9", "4.10"],
    "4-4-the-role-of-international-trade": ["4.1", "4.10"],
    "4-5-the-role-of-foreign-direct-investment-(fdi)": ["4.10"],
    "4-6-the-roles-of-foreign-aid-and-multilateral-development-assistance": ["4.10"],
    "4-8-the-balance-between-markets-and-intervention": ["4.7", "4.10"],
}
ECO_SUPPLEMENT = [
    (rx(r"diminishing returns|marginal product|average product|total product \( TP \)|short-run cost curves|perfectly competitive market|monopolistic competition|oligopol"),
     ["2.11"], "med", "kw:theory of firm/product curves (taxonomy gap supplement)"),
    (rx(r"total cost|variable cost|fixed cost|average cost|sell at a loss|shut down|break-even|output level"),
     ["2.11"], "med", "kw:firm costs (taxonomy gap supplement)"),
    (rx(r"stadium|world cup|ticket price|capacity of.*stadium"),
     ["2.11"], "low", "kw:firm/market pricing supplement"),
]

def map_eco(r):
    text = re.sub(r"\s+", " ", text_of(r))
    slugs = (r.get("source") or {}).get("subtopics_verbatim") or []
    cw = []
    for s in slugs:
        cw += ECO_SLUG_XWALK.get(s, [])
    codes, conf = tag_eco(text)
    if cw and len(set(cw)) == 1 and (not codes or conf == "low"):
        return list(dict.fromkeys(cw)), "med", f"old_slug_crosswalk:{','.join(slugs)}->{cw[0]}"
    if codes:
        b = "taxonomy_tag_eco"
        if slugs:
            b += f";old_slug={','.join(slugs)}"
        return codes[:2], conf, b
    for pat, cc, sconf, basis in ECO_SUPPLEMENT:
        if pat.search(text):
            b = basis + (f";old_slug={','.join(slugs)}" if slugs else ";no_slug")
            return cc, sconf, b
    if cw:
        return list(dict.fromkeys(cw))[:2], "low", f"old_slug_crosswalk:{','.join(slugs)}"
    return ["3.3"], "low", "fallback:macro objectives (no keyword hit)"

# ---------------------------------------------------------------- main
def main():
    recs = [json.loads(l) for l in MASTER.read_text().splitlines() if l.strip()]
    subjects = ["Mathematics AA", "Mathematics AI", "Computer Science", "Economics"]
    before = {s: sum(1 for r in recs if r["subject"] == s) for s in subjects}
    unmapped_before = {s: sum(1 for r in recs if r["subject"] == s and not r.get("topic_codes"))
                       for s in subjects}
    mapped_maths = {}
    for s in ("Mathematics AA", "Mathematics AI"):
        mapped_maths[s] = []
        for r in recs:
            if r["subject"] == s and r.get("topic_codes"):
                m = dict(r); m["_tok"] = tokens(text_of(r)); mapped_maths[s].append(m)

    rows, residual = [], []
    for r in recs:
        if r["subject"] not in subjects or r.get("topic_codes"):
            continue
        if r["subject"] == "Computer Science":
            out = map_cs(r)
        elif r["subject"] == "Economics":
            out = map_eco(r)
        else:
            out = map_maths(r, mapped_maths[r["subject"]])
        if out is None:
            residual.append(r)
            continue
        codes, conf, basis = out
        rows.append({"id": r["id"], "subject": r["subject"],
                     "topic_codes": codes, "confidence": conf,
                     "basis": basis, "stem_sig": stem_sig(r)})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"wrote {OUT} rows={len(rows)}")
    for s in subjects:
        n = sum(1 for x in rows if x["subject"] == s)
        left = sum(1 for r in residual if r["subject"] == s)
        print(f"{s}: total={before[s]} unmapped_before={unmapped_before[s]} "
              f"corrected={n} residual_unmapped={left} unmapped_after={left}")
        cdist = collections.Counter(x["confidence"] for x in rows if x["subject"] == s)
        print(f"  confidence: {dict(cdist)}")
        bdist = collections.Counter(x["basis"].split(":")[0].split(";")[0] for x in rows if x["subject"] == s)
        print(f"  basis kinds: {dict(bdist)}")

    print("\n--- assignments (eyeball list) ---")
    for x in rows:
        print(f"{x['subject'][:4]} {x['id']} -> {x['topic_codes']} [{x['confidence']}] {x['basis']}")
    print("\n--- residual unassigned ---")
    for r in residual:
        print(f"{r['subject']} {r['id']} | {text_of(r)[:200].strip()[:200]}")

if __name__ == "__main__":
    main()
