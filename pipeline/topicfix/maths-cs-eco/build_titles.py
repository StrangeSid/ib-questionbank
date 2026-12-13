#!/usr/bin/env python3
"""Build data/topicfix/maths-cs-eco_titles.json (read-only on master + maps).

Title sources, in priority order:
  1. Pestle `source.subtopics_verbatim` slugs in master records. Each slug
     encodes its own code + title (e.g. `sl-2-5-composite-functions-...`),
     and the majority slug per (subject, code) is unanimous in master.
     Titles are the cleaned slug words; `source` says so per code.
  2. Manual overrides below for codes with no slug (title from syllabus-map
     shorthand and/or inspection of the stems actually coded with that code;
     `source` says `map` / `stem_inferred`).
  3. Economics: existing site titles (site/tools/convert_slice.py ECO_TITLES,
     which use the syllabus-map tree) + filled gaps 2.6 / 2.9 / 2.10, verified
     against pipeline/eco-bm-psych/taxonomy.py ECO keyword patterns and the
     stems coded with those codes in master.
  4. Unit-only codes in master (`SL 1`, `AHL 2`, ...) get unit titles.

CS code-scheme decision (see SUMMARY): records are era `cs-2012` and carry
old-syllabus codes verbatim in `subtopics_verbatim` (254/283 records), so the
primary codes are the OLD 2012 codes (1.1-7.1 core, A.1-D.4 options), per the
map era rule "never bulk-ingest old-era rows into live trees". A `cs2027`
crosswalk field gives the approximate 2027-tree home (A1..B4) per code for
browsing only.

Output: data/topicfix/maths-cs-eco_titles.json
Stdout: coverage report (every master code + every correction code titled,
zero `Topic X` fallbacks).
"""
import json
import re
import collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data/master/questions.jsonl"
OUT = ROOT / "data/topicfix/maths-cs-eco_titles.json"

UNITS_MATHS = {"1": "Number & algebra", "2": "Functions",
               "3": "Geometry & trigonometry", "4": "Statistics & probability",
               "5": "Calculus"}

# Codes with no Pestle slug in master: title + basis (map shorthand / stems).
MATHS_OVERRIDES = {
    # caller/map: SL 1.1 operations with numbers (standard form); slug agrees.
    ("Mathematics AA", "SL 1.1"): ("Operations with numbers in standard form", "map+slug"),
    ("Mathematics AI", "SL 1.1"): ("Operations with numbers in standard form", "map+slug"),
    ("Mathematics AA", "SL 1.5"): ("Introduction to logarithms", "slug"),
    ("Mathematics AI", "SL 1.5"): ("Introduction to logarithms", "slug"),
    # AA AHL 3.15 (n=6, no slug): stems are line-line intersection / distance.
    ("Mathematics AA", "AHL 3.15"): ("Lines in 3D: intersection and shortest distance", "stem_inferred"),
    # AA AHL 4.13: syllabus-map says "AHL 4.13 Bayes"; stems are test/defectives.
    ("Mathematics AA", "AHL 4.13"): ("Bayes' theorem", "map"),
    # AA SL 4.10 (n=9, no slug): always co-coded SL 4.4; stems are bivariate
    # regression-model prediction questions.
    ("Mathematics AA", "SL 4.10"): ("Bivariate data: regression model and prediction", "stem_inferred"),
    # AI AHL 1.9 (n=3, no slug): stems are ln-law manipulation / ln modelling.
    ("Mathematics AI", "AHL 1.9"): ("Natural logarithms: laws and modelling", "stem_inferred"),
    # AI AHL 1.10 (n=1, no slug): stem is complex powers in r*e^(i theta) form.
    ("Mathematics AI", "AHL 1.10"): ("Complex numbers in polar/Euler form: powers", "stem_inferred"),
    # AI SL 5.11 (n=2, no slug): both stems are definite integral + area.
    ("Mathematics AI", "SL 5.11"): ("Definite integrals and area under a curve", "stem_inferred"),
}

CLEAN = [
    (r"\bn e z\b", "n in Z"), (r"\bn e q\b", "n in Q"),
    (r"\blhopitals\b", "L'Hopital's"), (r"\bdes\b", "DEs"),
    (r"\bargand diag\b", "Argand diagram"), (r"\bcf\b", "cumulative frequency"),
    (r"\beqn\b", "equation"), (r"\bapps\b", "applications"),
    (r"\bint\b", "interest"), (r"\bhl\b", "HL"),
    (r"\bgeom\b", "geometric"), (r"\bdiag\b", "diagram"),
    (r"\b1st\b", "first"), (r"\b2nd\b", "second"),
    (r"\bde\b", "DE"),
]

def clean_title(slug_tail):
    t = slug_tail.replace("-", " ")
    t = t.replace("(", "( ").replace(" )", ")").replace("  ", " ")
    for pat, rep in CLEAN:
        t = re.sub(pat, rep, t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[0].upper() + t[1:] if t else t

SLUG_RE = re.compile(r"^(sl|ahl)-(\d)-(\d+)-(.+)$")

def harvest_maths(recs, subject):
    """code -> Counter of slug tails"""
    cnt = collections.defaultdict(collections.Counter)
    for r in recs:
        if r["subject"] != subject:
            continue
        for s in (r.get("source") or {}).get("subtopics_verbatim") or []:
            m = SLUG_RE.match(s)
            if m:
                cnt[f"{m.group(1).upper()} {m.group(2)}.{m.group(3)}"][m.group(4)] += 1
    return cnt

# --- Economics (site titles from convert_slice ECO_TITLES = map tree; gaps filled)
ECO_TITLES = {
    "1.1": ("What is economics", "site/map"),
    "1.2": ("How economists approach the world", "site/map"),
    "2.1": ("Demand", "site/map"),
    "2.2": ("Supply", "site/map"),
    "2.3": ("Competitive equilibrium", "site/map"),
    "2.4": ("Critique of maximising", "site/map"),
    "2.5": ("Elasticity", "site/map"),
    # filled: taxonomy.py ECO 2.6 patterns + coded stems ("price elasticity of supply")
    "2.6": ("Price elasticity of supply", "taxonomy+stem_verified"),
    "2.7": ("Price controls, taxes & subsidies", "site/map"),
    "2.8": ("Welfare loss", "site/map"),
    # filled: taxonomy.py ECO 2.9 patterns (public goods/free rider);
    # 14/14 master stems coded 2.9 contain "public good".
    "2.9": ("Public goods", "taxonomy+stem_verified"),
    # filled: taxonomy.py ECO 2.10 patterns (asymmetric information);
    # 10/10 master stems coded 2.10 contain "asymmetric". Guide heading is
    # the market-failure series 2.8-2.10; short form kept to match site style.
    "2.10": ("Asymmetric information", "taxonomy+stem_verified"),
    "2.11": ("Profit, marginal & average revenue/cost", "site/map"),
    "2.12": ("The market's inability to achieve equity", "site/map"),
    "3.1": ("Measuring economic activity", "site/map"),
    "3.2": ("AD/AS variations", "site/map"),
    "3.3": ("Macroeconomic objectives", "site/map"),
    "3.4": ("Inequality & poverty", "site/map"),
    "3.5": ("Monetary policy", "site/map"),
    "3.6": ("Fiscal policy", "site/map"),
    "3.7": ("Supply-side policies", "site/map"),
    "4.1": ("Benefits of trade", "site/map"),
    "4.2": ("Trade protection", "site/map"),
    "4.3": ("Arguments re trade control", "site/map"),
    "4.4": ("Economic integration", "site/map"),
    "4.5": ("Exchange rates", "site/map"),
    "4.6": ("Balance of payments", "site/map"),
    "4.7": ("Sustainable development", "site/map"),
    "4.8": ("Measuring development", "site/map"),
    "4.9": ("Barriers to growth & development", "site/map"),
    "4.10": ("Growth & development strategies", "site/map"),
}
ECO_HL_ONLY = {"2.4", "2.10", "2.11", "2.12"}  # syllabus-map errata line

CS_UNITS = {
    "1": "System fundamentals", "2": "Computer organization", "3": "Networks",
    "4": "Computational thinking, problem solving and programming",
    "5": "Abstract data structures", "6": "Resource management", "7": "Control",
    "A": "Option A: Databases", "B": "Option B: Modelling and simulation",
    "C": "Option C: Web science", "D": "Option D: Object-oriented programming",
}
# Approximate 2027-tree home per old code (browsing crosswalk only, NOT the
# primary code; see module docstring). None = no sensible 2027 home.
CS2027 = {
    "1.1": "A1", "1.2": "A1/B1", "2.1": "A1", "3.1": "A2", "4.1": "B1",
    "4.2": "B1/B2", "4.3": "B2", "5.1": "B4", "6.1": "A1", "7.1": "B2",
    "A.1": "A3", "A.2": "A3", "A.3": "A3", "A.4": "A3",
    "B.1": "B2", "B.2": "B2", "B.3": None, "B.4": "B2",
    "C.1": "A2", "C.2": "A4", "C.3": "A2", "C.4": "A4", "C.5": "A4", "C.6": "A4",
    "D.1": "B3", "D.2": "B3", "D.3": "B3", "D.4": "B3",
}

def cs_code_of_slug(s):
    if s.startswith("topic-"):
        m = re.match(r"topic-(\d)-(\d+)-", s)
        return f"{m.group(1)}.{m.group(2)}" if m else None
    m = re.match(r"^(\d)-(\d+)-", s)
    if m:
        return f"{m.group(1)}.{m.group(2)}"
    m = re.match(r"^([a-d])-(\d+)-", s)
    if m:
        return f"{m.group(1).upper()}.{m.group(2)}"
    return None

def cs_tail(s):
    return re.sub(r"^topic-\d-\d+-|^\d-\d+-|^[a-d]-\d+-", "", s)

def main():
    recs = [json.loads(l) for l in MASTER.read_text().splitlines() if l.strip()]
    code_counts = collections.defaultdict(collections.Counter)
    for r in recs:
        for c in r.get("topic_codes") or []:
            code_counts[r["subject"]][c] += 1

    out = {"_meta": {
        "generated_by": "pipeline/topicfix/maths-cs-eco/build_titles.py",
        "master": "data/master/questions.jsonl (read-only)",
        "cs_scheme_decision": (
            "Primary CS codes are the OLD cs-2012 codes (core 1.1-7.1, options "
            "A.1-D.4) because 254/283 records carry them verbatim in "
            "source.subtopics_verbatim and syllabus-map forbids bulk-ingesting "
            "old-era rows into live trees. `cs2027` per code is an approximate "
            "crosswalk to the 2027 tree (A1..B4) for browsing only."),
        "eco_note": ("2.6/2.9/2.10 filled (were site fallback 'Topic X'): "
                     "taxonomy.py ECO patterns + coded-stem verification. "
                     "2.10 = asymmetric information (10/10 coded stems)."),
        "maths_note": ("Titles are cleaned Pestle slug titles (dataset "
                       "semantics: what master codes mean), cross-checked "
                       "against syllabus-map shorthand; overrides flagged."),
    }}

    for subject in ("Mathematics AA", "Mathematics AI"):
        cnt = harvest_maths(recs, subject)
        topics = {}
        for code, n in code_counts[subject].items():
            if "." not in code:
                unit = code.replace("AHL ", "").replace("SL ", "")
                topics[code] = {"title": UNITS_MATHS[unit], "unit": unit,
                                "level": code.split()[0], "hl_only": code.startswith("AHL"),
                                "source": "unit_code", "n_records": n}
        for code, tails in cnt.items():
            tail, maj = tails.most_common(1)[0]
            ov = MATHS_OVERRIDES.get((subject, code))
            if ov:
                title, source = ov
            else:
                title, source = clean_title(tail), "pestle_slug"
            topics[code] = {"title": title, "unit": code.split()[1].split(".")[0],
                            "level": code.split()[0], "hl_only": code.startswith("AHL"),
                            "source": source, "n_records": code_counts[subject].get(code, 0),
                            "slug_support": f"{maj}/{sum(tails.values())}"}
        # override codes with no slug at all (e.g. AHL 3.15, SL 4.10)
        for (subj, code), (title, source) in MATHS_OVERRIDES.items():
            if subj == subject and code not in topics:
                topics[code] = {"title": title, "unit": code.split()[1].split(".")[0],
                                "level": code.split()[0], "hl_only": code.startswith("AHL"),
                                "source": source, "n_records": code_counts[subject].get(code, 0)}
        out[subject] = {"era": "maths-2021", "units": UNITS_MATHS, "topics": topics}

    # Computer Science (old 2012 scheme from slugs)
    cs_cnt = collections.defaultdict(collections.Counter)
    for r in recs:
        if r["subject"] != "Computer Science":
            continue
        for s in (r.get("source") or {}).get("subtopics_verbatim") or []:
            code = cs_code_of_slug(s)
            if code:
                cs_cnt[code][cs_tail(s)] += 1
    cs_topics = {}
    for code, tails in cs_cnt.items():
        tail, maj = tails.most_common(1)[0]
        unit = code.split(".")[0]
        cs_topics[code] = {"title": clean_title(tail), "unit": unit,
                           "source": "pestle_slug", "slug_support": f"{maj}/{sum(tails.values())}",
                           "cs2027": CS2027.get(code)}
    out["Computer Science"] = {"era": "cs-2012", "scheme": "old-2012 (see _meta)",
                               "units": CS_UNITS, "topics": cs_topics}

    # Economics
    eco_topics = {}
    for code, (title, source) in ECO_TITLES.items():
        eco_topics[code] = {"title": title, "unit": code.split(".")[0],
                            "hl_only": code in ECO_HL_ONLY, "source": source,
                            "n_records": code_counts["Economics"].get(code, 0)}
    out["Economics"] = {"era": "eco-2022 codes (also used for eco-2013 slices in master)",
                        "topics": eco_topics}

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")

    # coverage report
    print(f"wrote {OUT}")
    for subject in ("Mathematics AA", "Mathematics AI", "Computer Science", "Economics"):
        titled = set(out[subject]["topics"])
        used = set(code_counts[subject])
        print(f"{subject}: titled={len(titled)} master_codes={len(used)} "
              f"untitled_master={sorted(used - titled)}")
    fallbacks = [c for c, t in ECO_TITLES.items() if re.match(r"Topic [\d.]+$", t[0])]
    print("eco Topic-X fallbacks remaining:", fallbacks)

if __name__ == "__main__":
    main()
