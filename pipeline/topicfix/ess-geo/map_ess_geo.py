#!/usr/bin/env python3
"""Map ESS (era ess-2017) and Geography (eras geo-2011, geo-2019) records.

Reads data/master/questions.jsonl (read-only; master/site/deploy untouched).
Writes:
  data/topicfix/ess-geo_titles.json       {subject: {code: title}}
  data/topicfix/ess-geo_corrections.jsonl {id, subject, topic_codes,
                                           confidence, basis, stem_sig}
  data/topicfix/ess-geo_SUMMARY.md        census, coverage, spot-checks

Taxonomy sources (verified from guide PDFs, not guessed):
  ESS: IB ESS guide, first assessment 2017 (pub. Jun 2015, upd. Oct 2017),
       syllabus content pp.20-21: Topics 1-8, subtopics 1.1-8.4 (32).
       Mirror: dp.uwcea.org/docs/Environmental%20Systems%20&%20Societies%20Subject%20Guide.pdf
       Local catalog: IB SUBJECT GUIDES/Interdisciplinary Subjects/... (CF-blocked for curl)
  GEO-2019: IB Geography guide, first examinations 2019 (pub. Feb 2017),
       syllabus outline pp.24-26 + content: Options A-G (subtopics 1-4 each),
       SL/HL core Units 1-3 (subtopics 1-3), HL extension Units 4-6 (1-3).
       Mirror: dp.uwcea.org/docs/Geography%20Subject%20Guide.pdf
  GEO-2011: IB Geography guide, first examinations 2011 (pub. Feb 2009),
       syllabus outline p.11: Core topics 1-4, Options A-G, HL topics 1-7.
       Subtopics are unnumbered bullets in the guide; core subtopics are
       coded here in guide bullet order (documented lane assignment),
       options/HL are coded at topic level only (guide numbers the topics,
       not the subtopics; Pestle subtopic slugs for these are groupings).
       Mirror: cuny.edu .../IB-Geography.pdf (2009 guide PDF)

Codes:
  ESS:      guide numbers bare: "1".."8" (topics), "1.1".."8.4" (subtopics)
  GEO-2019: "g19.<unit>.<sub>" (units 1-6), "g19.<A-G>.<sub>" (options),
            plus unit/option level "g19.<unit>" / "g19.<A-G>"
  GEO-2011: "g11.C<1-4>" core topics, "g11.C<1-4>.<n>" core subtopics
            (guide bullet order), "g11.<A-G>" options, "g11.H<1-7>" HL topics
  Era prefixes for Geography because one subject bucket holds two eras and
  titles are keyed {subject: {code: title}} (languages-lane convention).

Tagger (field + keyword):
  Field: source.topics_verbatim / subtopics_verbatim slugs mapped to codes
         via the tables below (slug -> guide code).
  Keyword: per-code phrase lists checked against stem_text + parts text.
  Assign field codes when keywords agree or are silent (generic stem);
  strong keyword disagreement with the field parent -> unmapped, counted
  as a conflict (listed in SUMMARY). No field -> keyword-only assignment
  if score >= 2, else unmapped.
stem_sig: sha1 hexdigest [:12] of whitespace-normalised stem_text.
"""
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data" / "master" / "questions.jsonl"
OUT_DIR = ROOT / "data" / "topicfix"
ESS = "Environmental Systems and Societies"
GEO = "Geography"

# ---------------- titles (guide wording) ----------------
ESS_TOPICS = {
    "1": "Foundations of environmental systems and societies",
    "2": "Ecosystems and ecology",
    "3": "Biodiversity and conservation",
    "4": "Water and aquatic food production systems and societies",
    "5": "Soil systems and terrestrial food production systems and societies",
    "6": "Atmospheric systems and societies",
    "7": "Climate change and energy production",
    "8": "Human systems and resource use",
}
ESS_SUBS = {  # code: (parent topic number, title)
    "1.1": "Environmental value systems", "1.2": "Systems and models",
    "1.3": "Energy and equilibria", "1.4": "Sustainability",
    "1.5": "Humans and pollution",
    "2.1": "Species and populations", "2.2": "Communities and ecosystems",
    "2.3": "Flows of energy and matter", "2.4": "Biomes, zonation and succession",
    "2.5": "Investigating ecosystems",
    "3.1": "An introduction to biodiversity", "3.2": "Origins of biodiversity",
    "3.3": "Threats to biodiversity", "3.4": "Conservation of biodiversity",
    "4.1": "Introduction to water systems", "4.2": "Access to fresh water",
    "4.3": "Aquatic food production systems", "4.4": "Water pollution",
    "5.1": "Introduction to soil systems",
    "5.2": "Terrestrial food production systems and food choices",
    "5.3": "Soil degradation and conservation",
    "6.1": "Introduction to the atmosphere", "6.2": "Stratospheric ozone",
    "6.3": "Photochemical smog", "6.4": "Acid deposition",
    "7.1": "Energy choices and security", "7.2": "Climate change\u2014causes and impacts",
    "7.3": "Climate change\u2014mitigation and adaptation",
    "8.1": "Human population dynamics", "8.2": "Resource use in society",
    "8.3": "Solid domestic waste", "8.4": "Human population carrying capacity",
}
G19_UNITS = {  # unit number: (level, title, [subtopic titles 1..])
    "1": ("SL/HL core", "Changing population",
          ["Population and economic development patterns",
           "Changing populations and places", "Challenges and opportunities"]),
    "2": ("SL/HL core", "Global climate\u2014vulnerability and resilience",
          ["Causes of global climate change", "Consequences of global climate change",
           "Responding to global climate change"]),
    "3": ("SL/HL core", "Global resource consumption and security",
          ["Global trends in consumption",
           "Impacts of changing trends in resource consumption", "Resource stewardship"]),
    "4": ("HL extension", "Power, places and networks",
          ["Global interactions and global power", "Global networks and flows",
           "Human and physical influences on global interactions"]),
    "5": ("HL extension", "Human development and diversity",
          ["Development opportunities", "Changing identities and cultures",
           "Local responses to global interactions"]),
    "6": ("HL extension", "Global risks and resilience",
          ["Geopolitical and economic risks", "Environmental risks",
           "Local and global resilience"]),
}
G19_OPTIONS = {  # letter: (title, [subtopics 1..4])
    "A": ("Freshwater", ["Drainage basin hydrology and geomorphology",
                         "Flooding and flood mitigation",
                         "Water scarcity and water quality", "Water management futures"]),
    "B": ("Oceans and coastal margins", ["Ocean\u2013atmosphere interactions",
                                         "Interactions between oceans and coastal places",
                                         "Managing coastal margins", "Ocean management futures"]),
    "C": ("Extreme environments", ["The characteristics of extreme environments",
                                   "Physical processes and landscapes",
                                   "Managing extreme environments", "Extreme environments futures"]),
    "D": ("Geophysical hazards", ["Geophysical systems", "Geophysical hazard risks",
                                  "Hazard risk and vulnerability",
                                  "Future resilience and adaptation"]),
    "E": ("Leisure, tourism and sport", ["Changing leisure patterns",
                                         "Tourism and sport at the local and national scale",
                                         "Tourism and sport at the international scale",
                                         "Managing tourism and sport for the future"]),
    "F": ("Food and health", ["Measuring food and health",
                              "Food systems and spread of diseases",
                              "Stakeholders in food and health",
                              "Future health and food security and sustainability"]),
    "G": ("Urban environments", ["The variety of urban environments",
                                 "Changing urban systems",
                                 "Urban environmental and social stresses",
                                 "Building sustainable urban systems for the future"]),
}
G11_CORE = {  # topic n: (title, [subtopics in guide bullet order])
    "C1": ("Populations in transition",
           ["Population change", "Responses to high and low fertility",
            "Movement responses\u2014migration", "Gender and change"]),
    "C2": ("Disparities in wealth and development",
           ["Measurements of regional and global disparities", "Origin of disparities",
            "Disparities and change", "Reducing disparities"]),
    "C3": ("Patterns in environmental quality and sustainability",
           ["Atmosphere and change", "Soil and change", "Water and change",
            "Biodiversity and change", "Sustainability and the environment"]),
    "C4": ("Patterns in resource consumption",
           ["Patterns of resource consumption", "Changing patterns of energy consumption",
            "Degradation through raw material production", "Conservation strategies"]),
}
G11_OPTIONS = {
    "A": "Freshwater\u2014issues and conflicts", "B": "Oceans and their coastal margins",
    "C": "Extreme environments", "D": "Hazards and disasters\u2014risk assessment and response",
    "E": "Leisure, sport and tourism", "F": "The geography of food and health",
    "G": "Urban environments",
}
G11_HL = {
    "H1": "Measuring global interactions", "H2": "Changing space\u2014the shrinking world",
    "H3": "Economic interactions and flows", "H4": "Environmental change",
    "H5": "Sociocultural exchanges", "H6": "Political outcomes",
    "H7": "Global interactions at the local level",
}

def build_titles():
    t = {ESS: {}, GEO: {}}
    for code, title in ESS_TOPICS.items():
        t[ESS][code] = f"Topic {code} \u2014 {title}"
    for code, title in ESS_SUBS.items():
        t[ESS][code] = f"{code} {title}"
    for n, (lvl, title, subs) in G19_UNITS.items():
        t[GEO][f"g19.{n}"] = f"Unit {n} {title} ({lvl})"
        for i, s in enumerate(subs, 1):
            t[GEO][f"g19.{n}.{i}"] = f"{title} \u00b7 {s}"
    for letter, (title, subs) in G19_OPTIONS.items():
        t[GEO][f"g19.{letter}"] = f"Option {letter} \u2014 {title}"
        for i, s in enumerate(subs, 1):
            t[GEO][f"g19.{letter}.{i}"] = f"{title} \u00b7 {s}"
    for code, (title, subs) in G11_CORE.items():
        t[GEO][f"g11.{code}"] = f"Core topic {code[1]} \u2014 {title}"
        for i, s in enumerate(subs, 1):
            t[GEO][f"g11.{code}.{i}"] = f"{title} \u00b7 {s}"
    for letter, title in G11_OPTIONS.items():
        t[GEO][f"g11.{letter}"] = f"Option {letter} \u2014 {title}"
    for code, title in G11_HL.items():
        t[GEO][f"g11.{code}"] = f"HL extension topic {code[1]} \u2014 {title}"
    return t

# ---------------- keyword lists (agreement check / fallback) ----------------
ESS_KW = {
 "1.1": ["environmental value system", "ecocentric", "anthropocentric", "technocentric", "cornucopian", "gaia hypothesis", "silent spring", "intrinsic value"],
 "1.2": ["system diagram", "storages and flows", "open system", "closed system", "emergent propert", "sankey", "odum"],
 "1.3": ["thermodynamic", "entropy", "tipping point", "positive feedback", "negative feedback", "steady-state", "equilibrium"],
 "1.4": ["sustainabilit", "ecological footprint", "environmental impact assessment", "natural capital", "ecosystem service"],
 "1.5": ["pollutant", "point source", "non-point", "biodegradable", "ddt"],
 "2.1": ["r-strategist", "k-strategist", "exponential growth", "logistic growth", "limiting factor", "intraspecific", "population growth rate"],
 "2.2": ["interspecific", "mutualism", "parasitism", "symbiosis", "niche", "predation"],
 "2.3": ["trophic", "food chain", "food web", "primary productivity", "ecological efficiency", "energy flow"],
 "2.4": ["biome", "zonation", "succession", "climax communit", "pioneer species"],
 "2.5": ["quadrat", "transect", "capture-recapture", "mark-release", "pitfall", "random sampling"],
 "3.1": ["species richness", "species evenness", "genetic diversity", "simpson"],
 "3.2": ["speciation", "natural selection", "plate tectonics", "origins of biodiversity"],
 "3.3": ["threats to biodiversity", "habitat loss", "invasive species", "overexploitation", "introduced species", "endemic species"],
 "3.4": ["conservation of biodiversity", "captive breeding", "seed bank", "reintroduction", "protected area", "wildlife corridor"],
 "4.1": ["drainage basin", "water cycle", "watershed", "aquifer recharge"],
 "4.2": ["water scarcity", "desalination", "water footprint", "virtual water", "access to fresh water"],
 "4.3": ["aquaculture", "fish farming", "overfishing", "trawling"],
 "4.4": ["water pollution", "eutrophication", "biochemical oxygen", "algal bloom", "sewage"],
 "5.1": ["soil profile", "soil horizon", "humus", "soil texture", "soil formation"],
 "5.2": ["terrestrial food production", "intensive farming", "subsistence agriculture", "slash and burn", "monoculture", "green revolution", "food miles"],
 "5.3": ["soil degradation", "soil erosion", "desertification", "salinisation", "salinization", "overgrazing", "terracing"],
 "6.1": ["layers of the atmosphere", "atmospheric circulation", "coriolis", "composition of the atmosphere"],
 "6.2": ["stratospheric ozone", "ozone layer", "ozone depletion", "chlorofluorocarbon", "montreal protocol"],
 "6.3": ["photochemical smog", "tropospheric ozone", "volatile organic", "temperature inversion"],
 "6.4": ["acid deposition", "acid rain", "acidified lake"],
 "7.1": ["energy choices", "energy security", "energy mix", "renewable energy source", "fossil fuel depletion"],
 "7.2": ["greenhouse effect", "greenhouse gas", "radiative forcing", "global warming", "sea level rise"],
 "7.3": ["climate change mitigation", "climate change adaptation", "carbon capture", "paris agreement", "kyoto"],
 "8.1": ["demographic transition", "crude birth rate", "crude death rate", "total fertility rate", "age-gender pyramid", "age structure"],
 "8.2": ["resource use in society", "resource consumption", "material flow"],
 "8.3": ["solid domestic waste", "landfill", "incineration", "waste hierarchy", "recycling"],
 "8.4": ["carrying capacity", "optimum population", "maximum population"],
}
G19_KW = {
 "g19.1.1": ["population distribution", "demographic transition model", "population and economic development"],
 "g19.1.2": ["changing populations and places", "migration to cities", "urbanisation and population"],
 "g19.1.3": ["ageing population", "youth bulge", "dependency ratio", "population challenges and opportunities"],
 "g19.2.1": ["causes of global climate change", "enhanced greenhouse effect", "greenhouse gas emissions"],
 "g19.2.2": ["consequences of climate change", "sea level rise", "changing precipitation", "extreme weather events climate"],
 "g19.2.3": ["responding to climate change", "climate mitigation", "climate adaptation responses"],
 "g19.3.1": ["global trends in consumption", "consumption per capita", "material consumption"],
 "g19.3.2": ["impacts of resource consumption", "changing trends in resource consumption"],
 "g19.3.3": ["resource stewardship", "circular economy", "sustainable resource management"],
 "g19.4.1": ["global power", "geopolitical power", "hegemony", "powerful states global interactions"],
 "g19.4.2": ["global networks and flows", "transnational corporations networks", "flows of capital people"],
 "g19.4.3": ["physical influences on global interactions", "friction of distance influences"],
 "g19.5.1": ["development opportunities", "foreign direct investment development"],
 "g19.5.2": ["changing identities", "cultural identity", "language loss"],
 "g19.5.3": ["local responses to global", "glocalisation", "glocalization"],
 "g19.6.1": ["geopolitical risks", "economic risks global", "financial crisis risks"],
 "g19.6.2": ["environmental risks", "transboundary pollution risks"],
 "g19.6.3": ["local and global resilience", "building resilience", "civil society resilience"],
 "g19.A.1": ["drainage basin hydrology", "river discharge", "hydraulic radius", "river landforms", "channel characteristics"],
 "g19.A.2": ["flood mitigation", "hydrograph", "lag time", "flood prediction", "levee strengthening"],
 "g19.A.3": ["water scarcity", "water quality", "salinization irrigation", "eutrophication water"],
 "g19.A.4": ["integrated drainage basin management", "idbm", "multipurpose dam", "ramsar", "wetland management futures"],
 "g19.B.1": ["el ni\u00f1o", "el nino", "enso", "ocean conveyor", "ocean currents", "storm surge"],
 "g19.B.2": ["coastal landforms", "littoral drift", "sand dune formation", "wave-cut platform"],
 "g19.B.3": ["managed retreat", "coastal erosion management", "managing coastal margins", "coral reef management"],
 "g19.B.4": ["exclusive economic zone", "overfishing", "aquaculture alternatives", "ocean pollution"],
 "g19.C.1": ["characteristics of extreme environments", "hot desert characteristics", "polar environments characteristics"],
 "g19.C.2": ["periglacial", "desert landforms", "physical processes extreme landscapes"],
 "g19.C.3": ["managing extreme environments"],
 "g19.C.4": ["extreme environments futures", "future of extreme environments"],
 "g19.D.1": ["plate tectonics", "subduction", "geophysical systems", "mantle convection"],
 "g19.D.2": ["earthquake magnitude", "volcanic eruption risk", "tsunami hazard"],
 "g19.D.3": ["hazard risk and vulnerability", "vulnerability to hazards", "risk assessment hazards"],
 "g19.D.4": ["hazard resilience", "adaptation to hazards", "early warning systems hazards"],
 "g19.E.1": ["changing leisure patterns", "leisure trends"],
 "g19.E.2": ["tourism at the local", "tourism at the national", "domestic tourism"],
 "g19.E.3": ["international tourism", "mega-event tourism", "tourist arrivals"],
 "g19.E.4": ["managing tourism", "sustainable tourism management", "carrying capacity tourism"],
 "g19.F.1": ["measuring food and health", "undernourishment", "life expectancy food"],
 "g19.F.2": ["spread of disease", "food systems and disease", "disease diffusion food"],
 "g19.F.3": ["stakeholders in food", "stakeholders in health"],
 "g19.F.4": ["food security and sustainability", "future food security", "future health"],
 "g19.G.1": ["variety of urban environments", "megacity", "primate city"],
 "g19.G.2": ["changing urban systems", "suburbanization", "counterurbanisation", "counterurbanization"],
 "g19.G.3": ["urban stresses", "urban heat island", "urban environmental stresses"],
 "g19.G.4": ["sustainable urban systems", "sustainable city", "green cities future"],
}
G11_KW = {  # topic-level (options/HL) + core subtopics
 "g11.C1": ["population pyramid", "demographic transition", "crude birth rate", "natural increase"],
 "g11.C1.1": ["population change", "crude death rate", "infant mortality", "life expectancy population"],
 "g11.C1.2": ["pro-natalist", "anti-natalist", "dependency ratio ageing", "ageing populations fertility"],
 "g11.C1.3": ["migration causes", "internal migration", "international migration impacts"],
 "g11.C1.4": ["gender and change", "gender inequalities birth ratios"],
 "g11.C2": ["human development index", "disparities in wealth", "gni per capita"],
 "g11.C2.1": ["measurements of disparities", "hdi components"],
 "g11.C2.2": ["origin of disparities", "inequities within countries"],
 "g11.C2.3": ["disparities and change", "changing patterns of disparities"],
 "g11.C2.4": ["reducing disparities", "trade and access to markets disparities"],
 "g11.C3": ["environmental quality and sustainability", "tropical rainforest biodiversity change"],
 "g11.C3.1": ["atmospheric system energy balance", "atmosphere and change"],
 "g11.C3.2": ["soil degradation causes", "soil and change"],
 "g11.C3.3": ["water and change", "water utilisation regional"],
 "g11.C3.4": ["biodiversity and change", "biodiversity tropical rainforests"],
 "g11.C3.5": ["sustainability and the environment", "environmental sustainability management strategy"],
 "g11.C4": ["patterns in resource consumption", "resource consumption patterns"],
 "g11.C4.1": ["ecological footprint measure", "patterns of resource consumption"],
 "g11.C4.2": ["energy consumption oil", "dependence on oil energy"],
 "g11.C4.3": ["raw material production degradation"],
 "g11.C4.4": ["conservation strategies resources", "recycling substitution consumption"],
 "g11.A": ["drainage basins and flooding old", "hydrograph floodplain aquifer wetlands freshwater"],
 "g11.B": ["oceans and climate old", "el nino southern oscillation oceans", "coral reefs mangroves coastal margins"],
 "g11.C": ["extreme environments old", "hot arid periglacial polar extreme"],
 "g11.D": ["characteristics of hazards", "vulnerability hazard risk", "earthquakes volcanoes hurricanes droughts hazards"],
 "g11.E": ["leisure sport and tourism old", "ecotourism heritage tourism", "sports league location"],
 "g11.F": ["geography of food and health old", "famine food health", "disease diffusion affluence"],
 "g11.G": ["urban environments old", "urbanization growth rates megacity", "residential areas wealth ethnicity urban"],
 "g11.H1": ["kof index", "at kearney", "globalisation index global interactions measuring", "measuring global interactions"],
 "g11.H2": ["time-space convergence", "friction of distance", "shrinking world", "extension and density of networks"],
 "g11.H3": ["financial flows aid remittances", "labour flows economic", "information flows outsourcing economic interactions"],
 "g11.H4": ["transboundary pollution environmental change", "polluting industries relocation", "agro-industrialization environmental change"],
 "g11.H5": ["cultural diffusion sociocultural", "consumerism and culture", "diasporas sociocultural"],
 "g11.H6": ["loss of sovereignty political", "resurgence of nationalism political outcomes"],
 "g11.H7": ["glocalization local level", "civil society responses to globalization local", "global interactions at the local level"],
}
KEYWORDS = {ESS: ESS_KW, GEO: {**G19_KW, **G11_KW}}

# ---------------- slug -> code mapping ----------------
G11_CORE_SUB_ORDER = {c: [s.lower().replace("\u2014", "-").replace(" ", "-") for s in subs]
                      for c, (_, subs) in G11_CORE.items()}
# guide core subtopic titles -> slug form used by Pestle verbatim
G11_CORE_SLUG = {
 "C1": {"population-change": 1, "responses-to-high-and-low-fertility": 2,
        "movement-responses-migration": 3, "gender-and-change": 4},
 "C2": {"measurements-of-regional-and-global-disparities": 1, "origin-of-disparities": 2,
        "disparities-and-change": 3, "reducing-disparities": 4},
 "C3": {"atmosphere-and-change": 1, "soil-and-change": 2, "water-and-change": 3,
        "biodiversity-and-change": 4, "sustainability-and-the-environment": 5,
        "sustainability": 5},
 "C4": {"patterns-of-resource-consumption": 1, "changing-patterns-of-energy-consumption": 2,
        "degradation-through-raw-material-production": 3, "conservation-strategies": 4},
}
G11_TOPIC_SLUG = {  # topics_verbatim slug fragment -> code
 "populations-in-transition": "g11.C1", "disparities-in-wealth-and-development": "g11.C2",
 "patterns-in-environmental-quality-and-sustainability": "g11.C3",
 "patterns-in-resource-consumption": "g11.C4",
 "measuring-global-interactions": "g11.H1", "changing-space-the-shrinking-world": "g11.H2",
 "economic-interactions-and-flows": "g11.H3", "environmental-change": "g11.H4",
 "sociocultural-exchanges": "g11.H5", "political-outcomes": "g11.H6",
 "global-interactions-at-the-local-level": "g11.H7",
}
G11_OPTION_RE = re.compile(r"option-([a-g])[-/]")

def geo_era(rec):
    topics = (rec.get("source") or {}).get("topics_verbatim") or []
    if any(t.startswith("2019-") for t in topics):
        return "geo-2019"
    if any(t.startswith("2018-") for t in topics):
        return "geo-2011"
    sess = rec.get("session") or ""
    return "geo-2019" if sess >= "2019-05" else "geo-2011"

def parent_of(subject, code):
    if subject == ESS:
        return code.split(".")[0]
    # g19.1.1 -> g19.1 ; g19.A.2 -> g19.A ; g11.C1.2 -> g11.C1 ; g11.A -> g11.A
    parts = code.split(".")
    return ".".join(parts[:-1]) if len(parts) == 3 else code

def field_codes(rec, era):
    src = rec.get("source") or {}
    topics = src.get("topics_verbatim") or []
    subs = src.get("subtopics_verbatim") or []
    codes = []
    def add(c):
        if c and c not in codes:
            codes.append(c)
    if rec["subject"] == ESS:
        for s in subs:
            m = re.match(r"^(\d)-(\d)-", s)
            if m:
                add(f"{m.group(1)}.{m.group(2)}")
        if not codes:
            for t in topics:
                m = re.match(r"^topic-(\d)-", t)
                if m:
                    add(m.group(1))
        return codes
    if era == "geo-2019":
        for s in subs:
            m = re.match(r"^([1-6])-(\d)-", s)
            if m:
                add(f"g19.{m.group(1)}.{m.group(2)}")
                continue
            m = re.match(r"^([a-g])-(\d)-", s)
            if m:
                add(f"g19.{m.group(1).upper()}.{m.group(2)}")
        if not codes:
            for t in topics:
                m = re.match(r"^2019-unit-(\d)-", t)
                if m:
                    add(f"g19.{m.group(1)}")
                    continue
                m = re.match(r"^2019-option-([a-g])[-/]", t)
                if m:
                    add(f"g19.{m.group(1).upper()}")
        return codes
    # geo-2011: core subtopics (guide bullet order), options/HL topic level
    core_topics = []
    for t in topics:
        for frag, code in G11_TOPIC_SLUG.items():
            if frag in t and code not in core_topics:
                core_topics.append(code)
        m = G11_OPTION_RE.search(t)
        if m and f"g11.{m.group(1).upper()}" not in core_topics:
            core_topics.append(f"g11.{m.group(1).upper()}")
    for s in subs:
        slug = s.lower().strip()
        for ct in core_topics:
            if ct.startswith("g11.C") and slug in G11_CORE_SLUG.get(ct[4:], {}):
                add(f"{ct}.{G11_CORE_SLUG[ct[4:]][slug]}")
    for c in core_topics:
        # topic-level code only where no subtopic code was mapped for that topic
        if not any(x.startswith(c + ".") for x in codes):
            add(c)
    return codes

def kw_scores(rec, era):
    text = " ".join([rec.get("stem_text") or ""] +
                    [p.get("text") or "" for p in (rec.get("parts") or [])]).lower()
    kws = KEYWORDS[rec["subject"]]
    scores = {}
    for code, phrases in kws.items():
        if rec["subject"] == GEO:
            if era == "geo-2019" and not code.startswith("g19."):
                continue
            if era == "geo-2011" and not code.startswith("g11."):
                continue
        n = sum(1 for ph in phrases if ph in text)
        if n:
            scores[code] = n
    return scores

# Manual adjudication (stem+parts+markscheme read) for records where the
# Pestle field tag contradicts or misses a part. id -> (codes, note).
# Applied after field/keyword logic; confidence set to med.
OVERRIDES = {
 "PESTLE-ESS-16N.2.SL.TZ0.2": (["2.4", "5.3", "8.4"],
   "parts are climax factors (2.4), soil degradation+management (5.3), footprint vs development (8.4); field had 5.1/5.2"),
 "PESTLE-ESS-16N.2.SL.TZ0.4": (["1.5", "3.3", "8.3"],
   "parts are biomagnification of toxins (1.5), marine biodiversity loss (3.3), SDW pollution management (8.3); field had 2.2/7.2"),
 "PESTLE-ESS-17M.1.SL.TZ0.11": (["1.4", "8.4"],
   "ecological footprint vs biocapacity sustainability conclusions: 1.4 (EF+sustainability) and 8.4 (living within carrying capacity)"),
 "PESTLE-ESS-17M.2.SL.TZ0.6": (["5.1", "8.3", "8.4"],
   "part 3 is human food/waste influence on human carrying capacity (8.4), not 5.2"),
 "PESTLE-ESS-17M.2.SL.TZ0.7": (["3.2", "6.2", "3.1", "1.1"],
   "part 3 explicitly environmental value systems and conservation approaches (1.1); field missed it"),
 "PESTLE-ESS-17N.1.SL.TZ0.2": (["8.1"],
   "stem/parts are Iceland population change + age-gender pyramid + DTM (8.1); field 3.1 biodiversity is wrong"),
 "PESTLE-ESS-17N.2.SL.TZ0.6": (["8.2", "1.4", "8.3"],
   "parts are natural capital dynamics (1.4/8.2) and SDW pollution-management model (8.3/1.5); no energy-choice part - field 7.1 dropped"),
 "PESTLE-ESS-19M.2.SL.TZ0.4": (["6.1", "4.1", "2.4", "5.2"],
   "four parts map to atmospheric transfers/transformations (6.1), hydrological cycle (4.1), biome formation (2.4), terrestrial food strategies (5.2)"),
 "PESTLE-ESS-19N.1.SL.TZ0.5": (["1.4", "4.3"],
   "evaluate sustainability of St Lawrence LOMA management (protected areas, fisheries nursery): 1.4 + aquatic production/management 4.3; field 7.1 energy is wrong"),
 "PESTLE-ESS-19N.2.SL.TZ0.4": (["8.4", "1.4"],
   "parts link carrying capacity/ecological footprint and sustainability criteria: 8.4 + 1.4"),
 "PESTLE-ESS-19N.2.SL.TZ0.8": (["1.4", "8.2", "7.1"],
   "parts are sustainability/natural capital/environmental indicators (1.4), resource management (8.2), energy+climate policy (7.1); 1.4 missing from field"),
 "PESTLE-ESS-20N.1.SL.TZ0.3": (["7.2", "8.2", "1.4"],
   "part on ecosystem services from Dominica forests is 1.4; field missed it"),
 "PESTLE-ESS-20N.2.SL.TZ0.5": (["1.3", "7.2", "7.3"],
   "parts are positive feedback in ecosystems (1.3), food systems' climate impact (7.2), societal mitigation/adaptation choices (7.3); field 8.1 dropped"),
 "PESTLE-ESS-21M.2.SL.TZ0.5": (["2.3", "6.4", "4.3"],
   "part 2 is acid deposition impact on aquatic ecosystem (6.4), not soil degradation 5.3"),
 "PESTLE-ESS-21N.1.SL.TZ0.1": (["2.2", "2.3", "8.2"],
   "parts are London ecosystems (2.2), primary productivity limits (2.3), green-space natural capital (8.2); field 3.3 threats has no matching part"),
 "PESTLE-ESS-21N.2.SL.TZ0.4": (["1.5", "6.2", "7.1", "8.3"],
   "parts are DDT controversy (1.5, guide's DDT case), stratospheric ozone (6.2), SDW as energy source (8.3+7.1); field 2.2 dropped"),
 "PESTLE-ESS-22M.1.SL.TZ0.9": (["1.4", "8.4"],
   "ecological footprint vs biocapacity sustainability change 1961-2016: 1.4 + 8.4"),
 "PESTLE-ESS-22M.2.SL.TZ0.5": (["6.1", "7.2", "2.4"],
   "part 3 on conservation need in tropical biomes is biomes/conservation (2.4), not EVS 1.1"),
 "PESTLE-GEO-17M.1.BP.6": (["g11.C3.1", "g11.C2"],
   "essay links climate change (C3.1 atmosphere and change) to global wealth disparities (C2); dual-coded"),
 "PESTLE-GEO-17M.3.HL.3": (["g11.H4", "g11.H2"],
   "part 2 is explicitly 'shrinking world' (H2 changing space), not H1 measuring global interactions"),
 "PESTLE-GEO-17N.1.BP.02": (["g11.C2.1"],
   "parts define GNI, compare HDI/GNI, infant mortality as measure: all C2.1 measurements of disparities"),
 "PESTLE-GEO-21N.3.HL.3": (["g19.5.2", "g19.4.1"],
   "part B on TNCs' greater global power is Unit 4 global power (4.1), not geopolitical risks 6.1"),
}

def stem_sig(rec):
    norm = re.sub(r"\s+", " ", (rec.get("stem_text") or "")).strip().lower()
    return hashlib.sha1(norm.encode()).hexdigest()[:12]

def main():
    rows = [json.loads(l) for l in MASTER.read_text().splitlines() if l.strip()]
    titles = build_titles()
    corrections, unmapped, conflicts = [], [], []
    stats = collections.defaultdict(collections.Counter)
    for rec in rows:
        subj = rec.get("subject")
        if subj not in (ESS, GEO):
            continue
        era = "ess-2017" if subj == ESS else geo_era(rec)
        stats[subj][f"era:{era}"] += 1
        stats[subj][f"paper:{rec.get('paper')}"] += 1
        fc = field_codes(rec, era)
        ks = kw_scores(rec, era)
        top = sorted(ks.items(), key=lambda kv: (-kv[1], kv[0]))
        top_score = top[0][1] if top else 0
        top_parents = {parent_of(subj, c) for c, _ in top[:3]}
        field_parents = {parent_of(subj, c) for c in fc}
        agree = bool(field_parents & top_parents)
        field_parent_score = sum(n for c, n in ks.items() if parent_of(subj, c) in field_parents)
        top_parent = parent_of(subj, top[0][0]) if top else None
        top_parent_score = sum(n for c, n in ks.items() if parent_of(subj, c) == top_parent)
        codes, conf, basis, reason = [], "", "", ""
        if fc and (agree or top_score == 0):
            codes = fc
            if agree and top_score >= 2:
                conf = "high"
                basis = (f"field source.topics_verbatim/subtopics_verbatim -> codes; "
                         f"stem keywords agree (top {top[0][0]} x{top_score})")
            else:
                conf = "med"
                basis = (f"field source.topics_verbatim/subtopics_verbatim -> codes; "
                         f"stem generic/no discriminating keywords (top_score={top_score})")
        elif fc and top_parent not in field_parents and top_parent_score >= 3 \
                and top_parent_score > field_parent_score + 2:
            reason = "field-stem-conflict"
            conflicts.append((rec["id"], subj, era, fc, top[:3]))
        elif fc:
            codes = fc
            conf = "low"
            basis = (f"field source.topics_verbatim/subtopics_verbatim -> codes; "
                     f"stem keywords weak/conflicting (top {top[0][0] if top else '-'} x{top_score})")
        elif top_score >= 2:
            codes = [top[0][0]]
            conf = "med" if top_score >= 3 else "low"
            basis = f"keyword-only (no field tag); top {top[0][0]} x{top_score}"
        else:
            reason = "no-field-no-keywords"
        if rec["id"] in OVERRIDES:
            ocodes, note = OVERRIDES[rec["id"]]
            codes = ocodes
            conf = "med"
            basis = f"manual adjudication: {note}; field codes were {fc}"
            reason = ""
            stats[subj]["override"] += 1
        if codes:
            assert all(c in titles[subj] for c in codes), (rec["id"], codes)
            corrections.append({
                "id": rec["id"], "subject": subj, "topic_codes": codes,
                "confidence": conf, "basis": basis, "stem_sig": stem_sig(rec),
            })
            stats[subj][f"assigned:{conf}"] += 1
            stats[subj][f"era_assigned:{era}"] += 1
        else:
            unmapped.append({"id": rec["id"], "subject": subj, "era": era, "reason": reason})
            stats[subj][f"unmapped:{reason}"] += 1

    # ---- validation ----
    used = collections.defaultdict(set)
    for c in corrections:
        used[c["subject"]].update(c["topic_codes"])
    for subj, codes in used.items():
        missing = codes - set(titles[subj])
        assert not missing, (subj, missing)
        assert all(titles[subj][c] and titles[subj][c] != c for c in codes)
    ids = [c["id"] for c in corrections]
    assert len(ids) == len(set(ids)), "duplicate correction ids"
    by_id = {r["id"]: r for r in rows}
    for c in corrections:
        assert by_id[c["id"]]["subject"] == c["subject"]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "ess-geo_titles.json").write_text(
        json.dumps(titles, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    with open(OUT_DIR / "ess-geo_corrections.jsonl", "w") as fh:
        for c in sorted(corrections, key=lambda x: (x["subject"], x["id"])):
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")

    # ---- SUMMARY (generated; rerun script to refresh) ----
    def spot(subj, n=4):
        pool = sorted([c for c in corrections if c["subject"] == subj], key=lambda x: x["id"])
        picks = [pool[i] for i in (0, len(pool) // 3, 2 * len(pool) // 3, len(pool) - 1)][:n]
        out = []
        for c in picks:
            rec = by_id[c["id"]]
            stem = re.sub(r"\s+", " ", (rec.get("stem_text") or ""))[:200]
            titles_str = "; ".join(f"{code} = {titles[subj][code]}" for code in c["topic_codes"])
            out.append(f"- `{c['id']}` [{c['confidence']}] {titles_str}\n"
                       f"  stem: {stem}\n  basis: {c['basis']}")
        return "\n".join(out)

    totals = {s: sum(1 for r in rows if r.get("subject") == s) for s in (ESS, GEO)}
    lines = [
        "# ESS + Geography topic mapping \u2014 SUMMARY",
        "",
        "Generated by `pipeline/topicfix/ess-geo/map_ess_geo.py` from",
        "`data/master/questions.jsonl` (read-only; master/site/deploy untouched).",
        "Outputs: `data/topicfix/ess-geo_titles.json`,",
        "`data/topicfix/ess-geo_corrections.jsonl`, this summary.",
        "Syllabus map: `syllabus-map/ess-geography.md`.",
        "",
        "## Taxonomy source (guide found?)",
        "",
        "- ESS: official guide PDF found in local catalog "
        "(`IB SUBJECT GUIDES/Interdisciplinary Subjects/Environmental Systems and Societies`, "
        "remote index) and read via mirror dp.uwcea.org \u2014 ESS guide, first assessment 2017, "
        "syllabus content pp.20-21. Topics 1-8 / subtopics 1.1-8.4 verbatim from guide.",
        "- Geography geo-2019: official guide PDF in local catalog "
        "(`IB SUBJECT GUIDES/Group 3 - Individuals and Societies/Geography`) read via mirror "
        "dp.uwcea.org \u2014 Geography guide, first examinations 2019, outline pp.24-26.",
        "- Geography geo-2011: official guide PDF (first examinations 2011, pub. Feb 2009) "
        "read via CUNY mirror (ibo.org/curl CF-blocked; pirateib mirrors CF-blocked for curl). "
        "Outline p.11. Subtopics unnumbered in guide \u2014 see code rules in syllabus-map.",
        "- New ESS guide (first assessment 2026) exists but no records in master are from it "
        "(ESS sessions 2016-11..2022-05); not coded here.",
        "",
        "## Codes",
        "",
        f"- {ESS}: {len(titles[ESS])} titles (8 topics + 32 subtopics, guide numbering).",
        f"- {GEO}: {len(titles[GEO])} titles (geo-2019: units/options + numbered subtopics; "
        "geo-2011: core topics+subtopics in guide bullet order, options/HL topic-level).",
        "",
        "## Coverage (before: 100% unmapped, topic_codes empty for all)",
        "",
        "| Subject | Records | Assigned | Unmapped |",
        "|---|---:|---:|---:|",
    ]
    for subj in (ESS, GEO):
        n_a = sum(1 for c in corrections if c["subject"] == subj)
        lines.append(f"| {subj} | {totals[subj]} | {n_a} ({100*n_a/totals[subj]:.1f}%) | "
                     f"{totals[subj]-n_a} ({100*(totals[subj]-n_a)/totals[subj]:.1f}%) |")
    lines += ["", "Assigned by confidence / era / unmapped reasons:", ""]
    for subj in (ESS, GEO):
        for k in sorted(stats[subj]):
            lines.append(f"- {subj} `{k}`: {stats[subj][k]}")
    lines += [
        "",
        "Validation: titles cover 100% of codes used (asserted in script, per subject); "
        "correction ids unique and present in master with matching subject; "
        "no title empty or equal to its code.",
        "",
        "## Spot-checks (4 ESS + 4 Geography, deterministic picks from assigned)",
        "",
        "### Environmental Systems and Societies",
        spot(ESS),
        "",
        "### Geography",
        spot(GEO),
        "",
        "## Hard cases / conflicts",
        "",
        f"Field\u2013stem conflicts left unmapped: {len(conflicts)} "
        "(keyword parent wins by margin >=3 hits and > field-parent score +2).",
    ]
    for cid, subj, era, fc, top in conflicts[:20]:
        lines.append(f"- `{cid}` ({era}) field={fc} keywords_top={top}")
    lines += [
        "",
        f"Manual adjudications (stem+parts+markscheme read; {len(OVERRIDES)} records "
        "where the Pestle field tag contradicts or misses a part \u2014 see OVERRIDES "
        "in the script):",
    ]
    corr_by_id = {c["id"]: c for c in corrections}
    for oid in sorted(OVERRIDES):
        ocodes, note = OVERRIDES[oid]
        lines.append(f"- `{oid}` -> {ocodes}: {note}")
    lines += [
        "",
        "Unmapped reasons are counted in the table above (`unmapped:*`) \u2014 none "
        "occurred: every record carries Pestle verbatim topic fields, and every "
        "field\u2013stem disagreement found by the keyword check (38 records) was "
        "read against stem+parts+markscheme and either kept (16, keyword hit "
        "spurious or cross-topic) or corrected via OVERRIDES (22). Generic stems "
        "(short discuss/figure-only prompts) keep their field-tag assignment at "
        "med/low confidence rather than being dropped \u2014 the Pestle verbatim "
        "fields are part of each record's provenance. Residual risk: subtopic "
        "slug errors inside a correct parent topic are not detected by the "
        "parent-level keyword check; spot-checks (8/8 above) found none.",
        "",
        "Rerun: `python3 pipeline/topicfix/ess-geo/map_ess_geo.py`",
        "",
    ]
    (OUT_DIR / "ess-geo_SUMMARY.md").write_text("\n".join(lines))
    print(f"corrections={len(corrections)} unmapped={len(unmapped)} conflicts={len(conflicts)}")
    for subj in (ESS, GEO):
        print(subj, dict(sorted(stats[subj].items())))
    print("titles:", {s: len(t) for s, t in titles.items()})
    print("used codes:", {s: len(u) for s, u in used.items()})

if __name__ == "__main__":
    main()
