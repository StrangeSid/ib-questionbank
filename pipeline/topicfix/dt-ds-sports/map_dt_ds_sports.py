#!/usr/bin/env python3
"""Map all unmapped Design Technology / Digital Society / Sports questions.

Read-only input : data/master/questions.jsonl
Writes (only)   : data/topicfix/dt-ds-sports_titles.json
                  data/topicfix/dt-ds-sports_corrections.jsonl

Era finding (verified against IBO guides, see dt-ds-sports_SUMMARY.md):
every master row for these subjects predates the current guide, so rows are
tagged with the guide that was live for their session, NOT the current tree:
  DT   sessions 2017-11..2022-05 -> dt-2016 guide (topics 1-6 core, 7-10 HL)
  DS   sessions 2017-11..2022-05 -> ITGS 2012 guide (strands 1/2/3); the
       subject was renamed "Digital Society" only in the 2024 guide.
  SEHS sessions 2016-05..2022-05 -> sehs-2018 guide (core 1-6; HL options
       A-D on Paper 3). Master labels SEHS Paper 3 rows "SL", but their
       content is the HL Paper 3 options paper (see SUMMARY).
Current-guide trees (dt-2027 / ds-2024 / sehs-2026) are included in the
titles file for future ingest and are labelled as such in every title.
DS-2024 codes carry a `DS24-` prefix because bare 2024 numbers (3.1 Data)
collide with ITGS numbers (3.1 Hardware) under the same subject string.

Tagging: deterministic keyword scoring over stem_text + parts[].text.
Field rules (guide assessment structure, applied before keywords):
  DT   SL rows may only take core topics 1-6 (7-10 are HL-only).
  DS   SL rows may only take 1.x/2.x/core-3.x (3.10-3.12 are HL-only);
       HL Paper 3 (pre-release case study, boilerplate stem) -> 3.12.
  SEHS Paper 3 rows may only take option codes A-D; Papers 1-2 core 1-6.
Confidence: high = top score >=3 and margin >=2 over runner-up;
  med = top >=3 with smaller margin, or a single strong (weight>=3) hit;
  low = weak/tied/no hit. Rows with no hit keep topic_codes=[] (honest
  unmapped) rather than a forced guess.
stem_sig: slug of the first 8 normalised words of stem_text (audit aid).
"""
import hashlib, json, re, sys, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data/master/questions.jsonl"
OUT_TITLES = ROOT / "data/topicfix/dt-ds-sports_titles.json"
OUT_CORR = ROOT / "data/topicfix/dt-ds-sports_corrections.jsonl"
SUBJECTS = ["Design Technology", "Digital Society", "Sports Exercise Health Science"]

# ---------------------------------------------------------------- titles ---
# subject -> {code: title}; era is in the title (and code prefix for DS24).
TITLES = {
 "Design Technology": {
  # dt-2016 (first assessment 2016; live for every master row, 2017-2022)
  "1": "Human factors and ergonomics",
  "2": "Resource management and sustainable production",
  "3": "Modelling",
  "4": "Raw material to final product",
  "5": "Innovation and design",
  "6": "Classic design",
  "7": "User-centred design (HL only)",
  "8": "Sustainability (HL only)",
  "9": "Innovation and markets (HL only)",
  "10": "Commercial production (HL only)",
  # dt-2027 (first assessment 2027; no master rows yet)
  "A1.1": "Design in theory (2027) · People · Ergonomics",
  "A2.1": "Design in theory (2027) · Process · User-centred research methods",
  "A2.2": "Design in theory (2027) · Process · Prototyping techniques",
  "A3.1": "Design in theory (2027) · Product · Material classification and properties",
  "A3.2": "Design in theory (2027) · Product · Introduction to structural systems (HL only)",
  "A3.3": "Design in theory (2027) · Product · Introduction to mechanical systems (HL only)",
  "A3.4": "Design in theory (2027) · Product · Introduction to electronic systems (HL only)",
  "A4.1": "Design in theory (2027) · Production · Manufacturing techniques (HL only)",
  "B1.1": "Design in practice (2027) · People · User-centred design",
  "B2.1": "Design in practice (2027) · Process · The design process",
  "B2.2": "Design in practice (2027) · Process · Modelling and prototyping",
  "B3.1": "Design in practice (2027) · Product · Material selection",
  "B3.2": "Design in practice (2027) · Product · Structural systems application and selection (HL only)",
  "B3.3": "Design in practice (2027) · Product · Mechanical systems application and selection (HL only)",
  "B3.4": "Design in practice (2027) · Product · Electronic systems application and selection (HL only)",
  "B4.1": "Design in practice (2027) · Production · Production systems (HL only)",
  "C1.1": "Design in context (2027) · People · Responsibility of the designer",
  "C1.2": "Design in context (2027) · People · Inclusive design",
  "C1.3": "Design in context (2027) · People · Beyond usability (HL only)",
  "C2.1": "Design in context (2027) · Process · Design for sustainability",
  "C2.2": "Design in context (2027) · Process · Design for a circular economy",
  "C3.1": "Design in context (2027) · Product · Product analysis and evaluation",
  "C3.2": "Design in context (2027) · Product · Life-cycle analysis (HL only)",
  "C4.1": "Design in context (2027) · Production · Design for manufacture strategies (HL only)",
 },
 "Digital Society": {
  # itgs-2012 (first examinations 2012; live for every master row, 2017-2022)
  "1.1": "ITGS (2012) · Social & ethical · Reliability and integrity",
  "1.2": "ITGS (2012) · Social & ethical · Security",
  "1.3": "ITGS (2012) · Social & ethical · Privacy and anonymity",
  "1.4": "ITGS (2012) · Social & ethical · Intellectual property",
  "1.5": "ITGS (2012) · Social & ethical · Authenticity",
  "1.6": "ITGS (2012) · Social & ethical · The digital divide and equality of access",
  "1.7": "ITGS (2012) · Social & ethical · Surveillance",
  "1.8": "ITGS (2012) · Social & ethical · Globalization and cultural diversity",
  "1.9": "ITGS (2012) · Social & ethical · Policies",
  "1.10": "ITGS (2012) · Social & ethical · Standards and protocols",
  "1.11": "ITGS (2012) · Social & ethical · People and machines",
  "1.12": "ITGS (2012) · Social & ethical · Digital citizenship",
  "2.1": "ITGS (2012) · Application · Business and employment",
  "2.2": "ITGS (2012) · Application · Education and training",
  "2.3": "ITGS (2012) · Application · Environment",
  "2.4": "ITGS (2012) · Application · Health",
  "2.5": "ITGS (2012) · Application · Home and leisure",
  "2.6": "ITGS (2012) · Application · Politics and government",
  "3.1": "ITGS (2012) · IT systems · Hardware",
  "3.2": "ITGS (2012) · IT systems · Software",
  "3.3": "ITGS (2012) · IT systems · Networks",
  "3.4": "ITGS (2012) · IT systems · Internet",
  "3.5": "ITGS (2012) · IT systems · Personal and public communications",
  "3.6": "ITGS (2012) · IT systems · Multimedia / digital media",
  "3.7": "ITGS (2012) · IT systems · Databases",
  "3.8": "ITGS (2012) · IT systems · Spreadsheets, modelling and simulations",
  "3.9": "ITGS (2012) · IT systems · Introduction to project management",
  "3.10": "ITGS (2012) · IT systems · IT systems in organizations (HL only)",
  "3.11": "ITGS (2012) · IT systems · Robotics, artificial intelligence and expert systems (HL only)",
  "3.12": "ITGS (2012) · IT systems · Information systems specific to the annually issued case study (HL only)",
  # ds-2024 (first assessment 2024; no master rows yet)
  "DS24-1.1": "Digital Society (2024) · Introduction · What is digital society?",
  "DS24-2.1": "Digital Society (2024) · Concept · Change",
  "DS24-2.2": "Digital Society (2024) · Concept · Expression",
  "DS24-2.3": "Digital Society (2024) · Concept · Identity",
  "DS24-2.4": "Digital Society (2024) · Concept · Power",
  "DS24-2.5": "Digital Society (2024) · Concept · Space",
  "DS24-2.6": "Digital Society (2024) · Concept · Systems",
  "DS24-2.7": "Digital Society (2024) · Concept · Values and ethics",
  "DS24-3.1": "Digital Society (2024) · Content · Data",
  "DS24-3.2": "Digital Society (2024) · Content · Algorithms",
  "DS24-3.3": "Digital Society (2024) · Content · Computers",
  "DS24-3.4": "Digital Society (2024) · Content · Networks and the internet",
  "DS24-3.5": "Digital Society (2024) · Content · Media",
  "DS24-3.6": "Digital Society (2024) · Content · Artificial intelligence",
  "DS24-3.7": "Digital Society (2024) · Content · Robots and autonomous technologies",
  "DS24-4.1": "Digital Society (2024) · Context · Cultural",
  "DS24-4.2": "Digital Society (2024) · Context · Economic",
  "DS24-4.3": "Digital Society (2024) · Context · Environmental",
  "DS24-4.4": "Digital Society (2024) · Context · Health",
  "DS24-4.5": "Digital Society (2024) · Context · Human knowledge",
  "DS24-4.6": "Digital Society (2024) · Context · Political",
  "DS24-4.7": "Digital Society (2024) · Context · Social",
  "DS24-5.1": "Digital Society (2024) · HL extension · Global well-being (HL only)",
  "DS24-5.2": "Digital Society (2024) · HL extension · Governance and human rights (HL only)",
  "DS24-5.3": "Digital Society (2024) · HL extension · Sustainable development (HL only)",
 },
 "Sports Exercise Health Science": {
  # sehs-2018 core (first assessment 2018 guide; SL core live from 2014/2016)
  "1.1": "Anatomy · The skeletal system",
  "1.2": "Anatomy · The muscular system",
  "2.1": "Exercise physiology · Structure and function of the ventilatory system",
  "2.2": "Exercise physiology · Structure and function of the cardiovascular system",
  "3.1": "Energy systems · Nutrition",
  "3.2": "Energy systems · Carbohydrate and fat metabolism",
  "3.3": "Energy systems · Nutrition and energy systems",
  "4.1": "Movement analysis · Neuromuscular function",
  "4.2": "Movement analysis · Joint and movement type",
  "4.3": "Movement analysis · Fundamentals of biomechanics",
  "5.1": "Skill in sport · The characteristics and classification of skill",
  "5.2": "Skill in sport · Information processing",
  "5.3": "Skill in sport · Principles of skill learning",
  "6.1": "Measurement & evaluation · Statistical analysis",
  "6.2": "Measurement & evaluation · Study design",
  "6.3": "Measurement & evaluation · Components of fitness",
  "6.4": "Measurement & evaluation · Principles of training programme design",
  # sehs-2018 HL options (Paper 3)
  "A.1": "Option A · Optimizing physiological performance · Training",
  "A.2": "Option A · Optimizing physiological performance · Environmental factors and physical performance",
  "A.3": "Option A · Optimizing physiological performance · Non-nutritional ergogenic aids",
  "A.4": "Option A · Optimizing physiological performance · Recovery from sports and exercise (HL only)",
  "A.5": "Option A · Optimizing physiological performance · Training and performance at altitude (HL only)",
  "B.1": "Option B · Psychology of sports · Individual differences",
  "B.2": "Option B · Psychology of sports · Motivation",
  "B.3": "Option B · Psychology of sports · Mental preparation for sport",
  "B.4": "Option B · Psychology of sports · Psychological skills training",
  "B.5": "Option B · Psychology of sports · Talent identification and development (HL only)",
  "B.6": "Option B · Psychology of sports · Self-determination theory and self-regulated learning (HL only)",
  "C.1": "Option C · Physical activity and health · Hypokinetic disease",
  "C.2": "Option C · Physical activity and health · Cardiovascular disease",
  "C.3": "Option C · Physical activity and health · Physical activity and obesity",
  "C.4": "Option C · Physical activity and health · Physical activity and type 2 diabetes",
  "C.5": "Option C · Physical activity and health · Physical activity and bone health",
  "C.6": "Option C · Physical activity and health · Prescription of exercise for health",
  "C.7": "Option C · Physical activity and health · Exercise and psychological well-being",
  "C.8": "Option C · Physical activity and health · Public health (HL only)",
  "C.9": "Option C · Physical activity and health · Injury and hazards (HL only)",
  "D.1": "Option D · Nutrition for sports, exercise and health · Digestion and absorption",
  "D.2": "Option D · Nutrition for sports, exercise and health · Water and electrolyte balance",
  "D.3": "Option D · Nutrition for sports, exercise and health · Energy balance and body composition",
  "D.4": "Option D · Nutrition for sports, exercise and health · Nutritional strategies",
  "D.5": "Option D · Nutrition for sports, exercise and health · Glucose uptake (HL only)",
  "D.6": "Option D · Nutrition for sports, exercise and health · Effects of alcohol on performance and health (HL only)",
  "D.7": "Option D · Nutrition for sports, exercise and health · Antioxidants (HL only)",
  # sehs-2026 (first assessment 2026, guide Feb 2024; no master rows yet)
  "A.1.1": "SEHS (2026) · Exercise physiology & nutrition · Communication · Inter-system communication",
  "A.1.2": "SEHS (2026) · Exercise physiology & nutrition · Communication · Maintaining homeostasis",
  "A.1.3": "SEHS (2026) · Exercise physiology & nutrition · Communication · Transport",
  "A.2.1": "SEHS (2026) · Exercise physiology & nutrition · Hydration & nutrition · Water and electrolyte balance",
  "A.2.2": "SEHS (2026) · Exercise physiology & nutrition · Hydration & nutrition · Fuelling for health and performance",
  "A.2.3": "SEHS (2026) · Exercise physiology & nutrition · Hydration & nutrition · Energy systems",
  "A.3.1": "SEHS (2026) · Exercise physiology & nutrition · Response · Qualities of training",
  "A.3.2": "SEHS (2026) · Exercise physiology & nutrition · Response · Benefits to health of being active",
  "A.3.3": "SEHS (2026) · Exercise physiology & nutrition · Response · Fatigue and recovery (HL only)",
  "B.1.1": "SEHS (2026) · Biomechanics · Generating movement · Anatomical position, planes and movement",
  "B.1.2": "SEHS (2026) · Biomechanics · Generating movement · Structure and function of connective tissues and joints",
  "B.1.3": "SEHS (2026) · Biomechanics · Generating movement · Muscular function",
  "B.1.4": "SEHS (2026) · Biomechanics · Generating movement · Levers in movement and sport",
  "B.2.1": "SEHS (2026) · Biomechanics · Forces, motion and movement · Newton's laws of motion",
  "B.2.2": "SEHS (2026) · Biomechanics · Forces, motion and movement · Fluid mechanics",
  "B.2.3": "SEHS (2026) · Biomechanics · Forces, motion and movement · Movement analysis and its applications",
  "B.3.1": "SEHS (2026) · Biomechanics · Injury · Causes of injury",
  "B.3.2": "SEHS (2026) · Biomechanics · Injury · Interventions related to injury",
  "C.1.1": "SEHS (2026) · Sports psychology & motor learning · Individual differences · Personality",
  "C.1.2": "SEHS (2026) · Sports psychology & motor learning · Individual differences · Mental toughness",
  "C.2.1": "SEHS (2026) · Sports psychology & motor learning · Motor learning · Motor learning processes",
  "C.2.2": "SEHS (2026) · Sports psychology & motor learning · Motor learning · Attentional control",
  "C.3.1": "SEHS (2026) · Sports psychology & motor learning · Motivation · Achievement motivation",
  "C.3.2": "SEHS (2026) · Sports psychology & motor learning · Motivation · Self-determination",
  "C.3.3": "SEHS (2026) · Sports psychology & motor learning · Motivation · Motivational climate",
  "C.4.1": "SEHS (2026) · Sports psychology & motor learning · Stress & coping · Arousal and anxiety",
  "C.4.2": "SEHS (2026) · Sports psychology & motor learning · Stress & coping · Coping",
  "C.5.1": "SEHS (2026) · Sports psychology & motor learning · Psychological skills · Goal setting",
  "C.5.2": "SEHS (2026) · Sports psychology & motor learning · Psychological skills · Imagery",
 },
}

# ------------------------------------------------------------- keywords ---
# Entries are (phrase, weight). Matching is normalised substring for phrases
# containing a space, word-boundary regex otherwise. Score adds weight once
# per distinct entry matched.
DT_KW = {
 "1": [("anthropometric",3),("ergonomic",3),("percentile",3),("physiological factors",3),
   ("psychological factors",3),("human factors",3),("static data",2),("dynamic data",2),
   ("alertness",2),("perception",1),("biomechanics",1),("fatigue",1),("comfort",1),
   ("clearance",1),("reach",1),("range of sizes",2),("adjustability",2),("information processing",2),
   ("work envelope",2),("human information processing",3),("anthropometry",3),
   ("data collection",2),("mechanical advantage",1),("physiological",2),("ordinal",2),
   ("torque",1),("muscle strength",1),("how people really use",2)],
 "2": [("renewable",3),("non-renewable",3),("non renewable",3),("resources and reserves",3),
   ("waste mitigation",3),("landfill",2),("recycle",1),("recycling",2),("re-use",1),("reuse",1),
   ("dematerialization",3),("dematerialisation",3),("circular economy",3),("clean technology",3),
   ("green design",3),("eco-design",3),("eco design",3),("eco-labelling",3),("eco-label",2),
   ("life cycle analysis",2),("life-cycle analysis",2),("cradle to grave",3),("cradle to cradle",3),
   ("take back legislation",3),("take-back",2),("combined heat and power",3),("sustainable energy",2),
   ("constant supply",2),("decommissioning",2),("energy utilization",2),("energy storage",1),
   ("recondition",2),("re-engineer",2),("tide",1),("solar",2),("tidal",2),("nuclear",1),
   ("pollution",1),("reserves",1),("pre-production",1),("end of life",1),("closed loop",2),
   ("embodied energy",3),("cleaning up manufacturing",3),("drivers for clean",2),("incremental solution",2),("end-of-pipe",3),("clean energy",2),("batteries",1),("battery",1),
   ("hazardous chemicals",2),("energy storage",2),("finite resources",2)],
 "3": [("modelling",2),("modeling",2),("conceptual modelling",3),("graphical modelling",3),
   ("physical modelling",3),("computer-aided design",3),("cad",2),("rapid prototyping",3),
   ("prototyp",2),("orthographic",2),("isometric",1),("mock-up",2),("mock up",2),("scale model",2),
   ("sketch",1),("virtual reality",1),("3d print",1),("conceptual model",3),("graphical model",3),
   ("photorealistic model",2),("perspective style",2),("two-point perspective",2),("linear perspective",2),
   ("computer-aided manufacturing",2)],
 "4": [("properties of materials",3),("tensile strength",2),("compressive strength",2),("ductility",2),
   ("malleability",2),("young's modulus",2),("youngs modulus",2),("thermoplastic",2),("thermosetting",2),
   ("thermoset",2),("polymer",1),("metals and metallic alloys",3),("seasoning of timber",3),
   ("scales of production",3),("manufacturing process",2),("production system",2),("craft production",2),
   ("mass production",2),("mass customi",2),("blow mould",3),("blow mold",3),("injection mould",3),
   ("injection mold",3),("extrusion",1),("alloy",1),("timber",1),("hardwood",1),("softwood",1),
   ("textile",1),("fibre",1),("fiber",1),("cotton",1),("wool",1),("plastic",1),("steel",1),
   ("aluminium",1),("aluminum",1),("work hardening",2),("annealing",2),("tempering",1),
   ("economies of scale",2),("design for manufacture",2),("robots in automated",3),("cnc",1),
   ("computer numerical control",2),("composite",1),("glass",1),("casting",1),("forging",1),
   ("robot",2),("grain size",2),("grain structure",2),("plywood",2),("chipboard",2),("mdf",2),
   ("man-made timber",2),("joining technique",2),("knock-down fitting",2),("shear",1),("torsion",1),
   ("compression",1),("tension",1),("thermal expansion",2),("photochromic",3),("smart material",2),
   ("lead acid",2),("kevlar",2),("brittle",3),("blast furnace",3),("coke and limestone",2),("extract iron",2),("iron from its ore",2),("sunglasses",1),("sandpaper",1),("glasspaper",1),("kiln",2),
   ("seasoning",1),("timber finishing",3),("finishing and treatment",2),("tempering",2),("heat treating",2),("joining",1),("adhesive",1),("extraction of",1)],
 "5": [("product life cycle",2),("rogers",3),("early adopter",2),("late majority",2),("laggard",2),
   ("adopter categor",3),("characteristics of innovation",3),("diffusion of innovation",3),
   ("invention",2),("innovation",1),("strategies for innovation",3),("stakeholder",1),
   ("technology push",2),("market pull",2),("radical innovation",2),("incremental innovation",2),
   ("disruptive",1),("obsolescence",1),("marketing specification",2),("lone inventor",3),
   ("become innovations",2),("most present to enable inventions",1),("marketability",2),
   ("copyright",2),("intellectual property",2),("first to market",1),("multidisciplinary approach",2),
   ("product champion",2),("complexity",1),("dominant design",3),("patent",1),("protect",1)],
 "6": [("classic design",3),("retro styling",3),("retro design",3),("transcends obsolescence",3),
   ("transcend obsolescence",3),("classic car",2),("timeless",1),("iconic",1),("classic design of",3),
   ("practical function",3),("psychological function",3),("form follows function",2),("retro-styling",2),("functional design",2),("utility furniture",3)],
 "7": [("user-centred design",3),("user-centered design",3),("user centred design",3),
   ("beyond usability",3),("usability",2),("designing for pleasure",3),("strategies for user research",3),
   ("user-centred",2),("user-centered",2),("affordance",3),("van gorp",3),("emotional responses",1),("emotional response",1),("user product interface",3),
   ("inclusive design",2),("user interface",1)],
 "8": [("sustainable development",3),("sustainable consumption",3),("sustainable innovation",3),
   ("sustainable design",2),("triple bottom line",3),("decoupling",3),("eco-warrior",3),("greenpeace",2),("pressure group",2),
   ("eco-champion",2),("eco-phobe",2),("environmental pressure group",2),("sustainability",1)],
 "9": [("corporate strateg",3),("market segment",3),("market sector",3),("marketing mix",3),
   ("market research",2),("branding",2),("segmentation",1),("target market",1),
   ("corporate social responsibility",3),("cost-plus pricing",3),("psychological pricing",3),
   ("product line pricing",2),("demand pricing",2),("pricing strateg",2),("trademark",2),
   ("reputable brand",2),("product versioning",3),("brand",1),("diversification",1),("free samples",2),("promotional strateg",3),("literature search",2)],
 "10": [("just in time",3),("just-in-time",3),("jit",2),("just in case",3),("lean production",3),
   ("computer-integrated manufacturing",3),("computer integrated manufacturing",2),("quality management",2),
   ("total quality",2),("economic viability",2),("cim",1),("quality control",3),("kaizen",3),
   ("statistical process control",3),("continuous improvement",2),("seven wastes",3),
   ("overproduction",2),("break-even",3),("break even",2),("fixed costs",2),("target costs",2),
   ("lead time",1),("value stream mapping",2),("inappropriate processing",3),("waste produced by",1)],
}
SEHS_CORE_KW = {
 "1.1": [("axial skeleton",3),("appendicular skeleton",3),("synovial",2),("hinge joint",2),
   ("ball and socket",2),("saddle joint",2),("pivot joint",2),("gliding joint",2),
   ("condyloid",2),("long bone",2),("epiphysis",2),("diaphysis",2),("periosteum",2),
   ("connective tissue",1),("articular cartilage",2),("meniscus",2),("bursae",2),
   ("types of bone",2),("skull",1),("fibula",1),("sternum",1),("coccyx",1),("clavicle",1),
   ("scapulae",1),("tarsals",2),("anatomical terminology",2),("joint is",1),("type of joint",2),("scapula",2),("hip joint",2),("proximal head of the femur",3),("which joint",1)],
 "1.2": [("muscle tissue",2),("contractility",2),("extensibility",2),("smooth muscle",2),
   ("cardiac muscle",2),("skeletal muscle",1),("epimysium",3),("perimysium",3),("endomysium",3),
   ("myofibril",2),("origin and insertion",3),("origin of a muscle",3),("stationary bone",2),("insertion of",1),("deltoid",2),("pectoralis",2),
   ("iliopsoas",2),("sartorius",2),("quadriceps",2),("hamstring",2),("gastrocnemius",2),("rectus femoris",2),("vastus",2),
   ("erector spinae",1),("trapezius",1),("latissimus",1),("tibialis anterior",1)],
 "2.1": [("ventilatory",3),("alveoli",2),("gaseous exchange",2),("pulmonary ventilation",3),
   ("tidal volume",2),("vital capacity",2),("residual volume",2),("trachea",1),("bronchi",1),
   ("bronchioles",2),("mechanics of ventilation",3),("inhalation",2),("exhalation",1),
   ("diaphragm",1),("haemoglobin",2),("hemoglobin",2),("oxyhemoglobin",2),("conducting airways",3),
   ("lunge",1),("lung capacity",2),("ventilation",1),("spirometer",1),("chemoreceptor",2),("hering-breuer",3),("proprioreceptor",2),("moisten the air",2),("filter the air",2),("blood acidity",2),("ventilation to increase",2),("nose during inspiration",2),("passive diffusion",2),("inspiration",1)],
 "2.2": [("cardiovascular",2),("cardiac output",3),("stroke volume",3),("heart rate",2),
   ("sinoatrial",3),("atrioventricular node",2),("systolic",2),("diastolic",2),
   ("blood pressure",2),("pulmonary circulation",2),("systemic circulation",2),
   ("erythrocytes",2),("leucocytes",2),("platelets",1),("cardiovascular drift",3),
   ("maximal oxygen consumption",2),("vo2",2),("vo₂",2),("redistribution of blood",3),
   ("blood flow",1),("coronary",1),("aorta",1),("vena cava",1),("chambers of the heart",2),
   ("heart diagram",2),("capillarization",2),("arteriovenous oxygen",3),("bundle of his",3),("sa node",2),("av node",2),("bicuspid",2),("tricuspid",2),("aortic valve",2),("pulmonary valve",2),("redistribut",2),("blood vessels",1),("electrical impulse",2),("pulmonary and systemic",2),("blood distribution",2),("diagram shows the heart",2),("maximal oxygen uptake",3),("arm ergometer",3)],
 "3.1": [("macronutrient",3),("micronutrient",3),("triacylglycerol",3),("triglyceride",2),
   ("disaccharide",2),("polysaccharide",2),("monosaccharide",2),("saturated fatty",2),
   ("unsaturated fatty",2),("amino acid",2),("balanced diet",2),("glucose molecule",2),
   ("chemical composition",1),("energy content per 100",2),("lipid",1),("vitamins and minerals",1),
   ("glycaemic",1),("unsaturated fat",3),("saturated fat",2),("olive oil",2),("palm oil",2),("coconut oil",1),("function of protein",3),("micronutrients",3),("macronutrients",2),("energy gel",2),("energy per serving",2),("source of carbohydrate",2),("diet",1)],
 "3.2": [("glycogen",2),("lipolysis",3),("glycogenolysis",3),("glycogenesis",3),("insulin",2),
   ("glucagon",2),("adrenaline",1),("triglyceride storage",3),("body fat",1),("glucose uptake",2),
   ("anabolism",2),("anabolic",2),("catabolism",2),("metabolism",1)],
 "3.3": [("cell respiration",3),("adenosine triphosphate",2),("atp",2),("phosphagen",3),
   ("atp-cp",3),("creatine phosphate",2),("lactic acid system",3),("anaerobic glycolysis",3),
   ("aerobic system",2),("krebs",2),("electron transport",2),("oxygen debt",3),
   ("oxygen deficit",3),("epoc",2),("excess post",2),("energy continuum",3),
   ("mitochondrion",2),("mitochondria",1),("ultrastructure",2),("pyruvate",1),("beta oxidation",2)],
 "4.1": [("motor unit",3),("neurotransmitter",2),("acetylcholine",3),("cholinesterase",2),
   ("sliding filament",3),("sarcomere",2),("actin",1),("myosin",1),("slow twitch",3),
   ("fast twitch",3),("type i",1),("type ii",1),("neuromuscular",2),("myofilament",2),
   ("tropomyosin",2),("troponin",2),("axon",2),("dendrite",2),("cell body",1),("motor end plate",2)],
 "4.2": [("flexion",2),("extension",1),("abduction",2),("adduction",2),("pronation",2),
   ("supination",2),("circumduction",2),("plantarflexion",2),("dorsiflexion",2),
   ("muscle contraction",2),("isometric",2),("isotonic",2),("isokinetic",2),("concentric",2),
   ("eccentric",2),("reciprocal inhibition",3),("agonist",2),("antagonist",2),("doms",3),
   ("delayed onset muscle soreness",3),("joint action",2),("sagittal",1),("frontal axis",2)],
 "4.3": [("centre of mass",3),("center of mass",3),("centre of gravity",2),("center of gravity",2),
   ("lever",2),("first class lever",2),("second class lever",2),("third class lever",2),
   ("newton's laws",3),("newtons laws",3),("law of inertia",2),("angular momentum",3),
   ("moment of inertia",3),("angular velocity",2),("projectile",2),("bernoulli",3),
   ("magnus",2),("velocity-time",2),("displacement",1),("momentum",1),("impulse",1),
   ("fulcrum",2),("effort arm",2),("lift force",1),("drag force",1),("vector quantities",3),("scalar",1),("second law of motion",2),("equation for force",3),("momentum",2),("displacement",2),("acceleration",1),("angle of release",3),("backspin",3),("golf ball",1),("lift",1)],
 "5.1": [("classification of skill",3),("characteristics of skill",3),("define the term skill",2),
   ("gross-fine",2),("gross–fine",2),("open skill",1),("closed skill",2),("externally-paced",2),("closed skill",1),("discrete",1),
   ("serial skill",2),("continuous skill",2),("fleishman",3),("perceptual motor",2),
   ("ability",1),("technique",1),("skilled",1),("novice performer",1),("cognitive skill",2),("motor skill classifications",3),("classification of motor skills",3),("correct classification",1),("perceptual skill",3),("externally paced",2),("internally paced",2),("coactive",2),("interactive",1),("gross",1)],
 "5.2": [("welford",3),("information processing",3),("exteroceptor",3),("proprioceptor",3),
   ("interoceptors",2),("signal-detection",3),("signal detection",2),("short-term sensory",3),
   ("short-term memory",1),("long-term memory",1),("selective attention",3),("chunking",2),
   ("response time",2),("reaction time",2),("hick",2),("psychological refractory",3),
   ("motor programme",3),("motor program",2),("open loop",2),("closed loop",2),("memory trace",2),
   ("perceptual trace",2),("knowledge of results",2),("knowledge of performance",2),
   ("extrinsic feedback",1),("sensory input",2),("decision-making",1),("short term memory",2),("long term memory",2),("intrinsic feedback",3),("roles of feedback",3),("feedback",1),("capacity",1),("rehearsal",3),("signal intensity",3),("sense organs",2),("efficiency of the sense organs",2)],
 "5.3": [("learning curve",3),("phases of learning",2),("cognitive phase",1),("associative phase",2),
   ("autonomous phase",2),("transfer",2),("positive transfer",2),("negative transfer",2),
   ("distributed practice",3),("massed practice",3),("mental practice",2),("fixed practice",2),
   ("variable practice",2),("whole-part",3),("progressive part",3),("whole–part",3),
   ("teaching styles",2),("command style",2),("reciprocal style",2),("problem solving style",2),
   ("learning and performance",2),("concurrent feedback",1),("learning phases",3),("associative stage",3),("autonomous stage",2),("cognitive stage",2),("teaching style",2)],
 "6.1": [("standard deviation",3),("error bars",3),("coefficient of variation",3),("t-test",3),
   ("t test",2),("normal distribution",2),("correlation",1),("causal relationship",2),
   ("mean of",2),("mean",1),("68%",1),("95%",1)],
 "6.2": [("par-q",3),("readiness questionnaire",2),("study design",3),("control group",2),
   ("randomi",2),("placebo",1),("blinding",2),("double-blind",2),("reliability and validity",2),
   ("validity",1),("reliability",1),("specificity",1),("accuracy",1),("causality",1),
   ("field test",1),("laboratory test",1),("sub-maximal",1),("maximal test",1)],
 "6.3": [("components of fitness",3),("health-related fitness",3),("health related fitness",3),
   ("performance-related fitness",2),("skill-related fitness",2),("cooper",3),("bleep test",3),
   ("multistage fitness",3),("multi-stage fitness",3),("harvard step",3),("sit and reach",3),
   ("illinois agility",3),("hand grip dynamometer",3),("40-metre sprint",2),("40 metre sprint",2),
   ("stork stand",3),("hand ball toss",3),("vertical jump",2),("standing broad jump",2),
   ("drop test",2),("body mass index",1),("fitness test",2),("aerobic capacity",1),
   ("muscular endurance",1),("agility",1),("coordination",1),("flexibility",1),("underwater weighing",3),("anthropometry",2),("performance-related",2),("tests for body composition",3),("muscular strength",1)],
 "6.4": [("training programme design",3),("training program design",3),("general training programme",3),
   ("warm-up and stretching",2),("cool down",1),("cool-down",1),("progression",1),("overload",1),
   ("specificity",1),("reversibility",2),("variety",1),("monitor exercise intensity",3),
   ("target heart rate",2),("karvonen",3),("borg",2),("perceived exertion",2),
   ("principles of training",2),("periodization",1)],
}
SEHS_OPT_KW = {
 "A.1": [("overtraining",3),("overreaching",3),("plyometric",2),("interval training",1),
   ("circuit training",2),("fartlek",3),("cross-training",2),("periodization",2),
   ("periodisation",2),("macrocycle",3),("mesocycle",3),("microcycle",3),
   ("training methods",1),("resting heart rate",1),("over-training",3),("overtraining",3)],
 "A.2": [("thermoregulat",3),("core body temperature",2),("heat stroke",3),("heat exhaustion",3),
   ("heat cram",2),("sweat",2),("acclimat",3),("hypothermia",3),("frostbite",3),
   ("wind chill",3),("cold water",2),("shivering",2),("humidity",2),("heat loss",2),
   ("surface area to body mass",3),("conduction",1),("evaporation",1),("core temperature",2),("heat-related disorder",3),("heat related disorder",3),("acclimatization",2)],
 "A.3": [("ergogenic aid",3),("anabolic steroid",3),("beta blocker",2),("diuretic",2),
   ("erythropoietin",2),("epo",1),("banned",1),("wada",2),("placebo effect",2),
   ("non-nutritional",3),("non nutritional",3),("hormones and related substances",2)],
 "A.4": [("active recovery",3),("cryotherapy",3),("cold water immersion",3),("cwi",2),
   ("compression garment",3),("contrast water therapy",3),("fitness-fatigue",3)],
 "A.5": [("altitude training",3),("live high train low",3),("live high, train low",3),("lhth",2),
   ("lhtl",2),("llth",2),("high-altitude illness",3),("high altitude illness",3),
   ("acetazolamide",3),("altitude",2)],
 "B.1": [("personality",3),("interactionist",2),("social learning theory",2),("bandura",2),
   ("credulous",2),("skeptical",1),("skeptics",1)],
 "B.2": [("motivation",2),("intrinsic motivation",3),("extrinsic motivation",3),
   ("atkinson",3),("achievement motivation",3),("goal orientation",3),("attribution theory",3),
   ("weiner",3),("locus of",2),("self-serving bias",3),("learned helplessness",3),
   ("task orientation",2),("ego orientation",2),("extrinsic reward",2),("ego motivation",3),("task motivation",2)],
 "B.3": [("arousal",3),("inverted-u",3),("inverted u",3),("catastrophe theory",3),
   ("drive reduction",3),("anxiety",2),("cognitive anxiety",3),("somatic anxiety",3),
   ("trait anxiety",2),("state anxiety",2),("scat",2),("csai",2),("stress process",3),
   ("mood",1),("emotions",1)],
 "B.4": [("psychological skills training",3),("mental skills",2),("goal setting",2),
   ("goal-setting",2),("smarter",2),("mental imagery",3),("imagery",2),("visualisation",1),
   ("visualization",1),("relaxation technique",2),("progressive muscular relaxation",3),
   ("pmr",2),("biofeedback",2),("self-talk",3),("thought stopping",3)],
 "B.5": [("talent identification",3),("talent development",3),("talent",1)],
 "B.6": [("self-determination theory",3),("self-regulated learning",3),("srl",1),
   ("forethought",2),("self-determination",2)],
 "C.1": [("hypokinetic",3),("societal changes",1),("westernized",2),("motor vehicle",1),("fast food",1)],
 "C.2": [("cardiovascular disease",3),("atherosclerosis",3),("coronary heart disease",2),
   ("coronary circulation",3),("plaque",2),("cholesterol",1),("ldl",2),("hdl",1),
   ("risk factors for cardiovascular",3),("cvd",1),("chd",1)],
 "C.3": [("obesity",2),("body mass index",1),("bmi",1),("waist girth",3),("appetite",2),
   ("leptin",3),("satiety",2),("hunger",1),("energy balance",2)],
 "C.4": [("type 2 diabetes",3),("type ii diabetes",3),("type 1 and type 2",2),("insulin resistance",2),
   ("pima",2)],
 "C.5": [("osteoporosis",3),("bone density",3),("bone health",2),("calcium",2),
   ("amenorrhea",2),("amenorrhoea",2),("menopause",1),("estrogen",1),("oestrogen",1),
   ("weight-bearing",1),("peak bone",2),("female athlete triad",3)],
 "C.6": [("physical activity guidelines",3),("prescription of exercise",3),("aims of exercise",1),
   ("barriers to physical activity",2),("who recommendations",1),("exercise for individuals with",2),
   ("guidelines for the promotion",2),("world health organization",3),("aerobic physical activity",2),("recommended levels of",1)],
 "C.7": [("mood",2),("psychological well-being",3),("psychological well being",3),
   ("exercise adherence",3),("adherence to exercise",3),("social support",1),
   ("depression",2),("anxiety",1),("self-esteem",1),("barriers to physical activity",1),
   ("enhancing adherence",3)],
 "C.8": [("population attributable risk",3),("par",1),("public health",2),
   ("prioritizing public health",3),("prioritising public health",3)],
 "C.9": [("injury",1),("hazard",2),("sudden cardiac death",2),("running-related injuries",3),
   ("causes of injury",2)],
 "D.1": [("digestion",3),("digestive system",3),("small intestine",2),("villi",2),
   ("amylase",2),("lipase",2),("pepsin",2),("bile",2),("peristalsis",3),("macronutrient digestion",2),
   ("absorption of glucose",2),("enzymes in the context of macronutrient",3),("ph values",1),("absorption of amino acids",3),("intestinal lumen",2),("absorption of",1)],
 "D.2": [("water and electrolyte",3),("electrolyte balance",3),("extracellular fluid",3),
   ("cannot live without water",3),("urine colour",2),("urine osmolarity",3),
   ("hydration status",2),("adh",2),("loop of henl",2),("collecting duct",2),("water intake",1),
   ("negative feedback",1),("homeostasis",1)],
 "D.3": [("basal metabolic rate",3),("bmr",2),("thermic effect",3),("daily energy expenditure",2),
   ("energy expenditure and intake",3),("body composition",2),("fat-free mass",2),
   ("fat free mass",1),("diet pills",2),("fad diet",2),("crash diet",2),("energy balance",1)],
 "D.4": [("glycemic index",3),("glycaemic index",3),("glycemic",2),("carbohydrate loading",3),
   ("tapering",2),("sports drinks",1),("caffeine",1),("creatine",2),("bicarbonate",2),
   ("protein intake",2),("recommended intake of protein",3),("vegetarian",1),
   ("excessive protein",2),("nutritional ergogenic",3),("sodium and carbohydrate",2),("muscle glycogen",2),("carbohydrate gel",3),("gel product",1),("caffeine drink",3),("caffeine",2)],
 "D.5": [("blood glucose",2),("hypoglycemia",3),("hypoglycaemia",3),("hyperglycemia",3),
   ("hyperglycaemia",3),("glut4",3),("glut1",3),("glucose uptake",2),("glucose transport",2)],
 "D.6": [("alcohol",3)],
 "D.7": [("antioxidant",3),("free radical",3),("oxidative stress",3)],
}
DS_KW = {
 "1.1": [("reliability",3),("integrity",2),("reliable",1)],
 "1.2": [("security",2),("encryption",1),("unauthorised access",2),("unauthorized access",2)],
 "1.3": [("privacy",3),("anonymity",3),("anonymous",2),("personal data",2),("data protection",2)],
 "1.4": [("intellectual property",3),("copyright",3),("plagiarism",2),("pirated",2),("licence",1),("license",1),("file sharing",1)],
 "1.5": [("authenticity",3),("authentic",1),("fake",1),("verification of identity",2)],
 "1.6": [("digital divide",3),("equality of access",3),("access to the internet",1),("expensive for most",1),("limited communication infrastructure",1),("developing countr",1),("equal access",2)],
 "1.7": [("surveillance",3),("monitoring of",1),("monitored",1),("tracking users",2),("cctv",1),("spyware",2),("monitor online",2),("monitor their online",2)],
 "1.8": [("globalization",3),("globalisation",3),("cultural diversity",3),("cultural dominance",2)],
 "1.9": [("policies",1),("policy",1),("acceptable use",2),("legislation",1),("regulation",1)],
 "1.10": [("standards and protocols",3),("protocol",1),("standards",1)],
 "1.11": [("people and machines",3),("replace humans",1),("human workers",1),("automation and",1)],
 "1.12": [("digital citizenship",3),("responsible use",1),("online behaviour",1),("netiquette",2),("rights and responsibilities",1)],
 "2.1": [("bank",2),("business",2),("e-commerce",1),("employment",1),("teleworking",2),("airline",1),("worker",1),("taxi",1),("restaurant",1),
   ("reservation system",2),("supermarket",1),("hotel",1),("workplace",1),("employees",1),("customer",1)],
 "2.2": [("education",2),("student",1),("school",1),("classroom",2),("teacher",1),("learning",1),("counselling",2),("counseling",2),
   ("university",1),("e-learning",2),("distance learning",2),("virtual learning",2)],
 "2.3": [("environment",2),("e-waste",3),("recycling",1),("pollution",1),("green computing",3),("sustainab",1),("data centre",1),("data center",1),("seabed",1),("under the sea",1),
   ("energy consumption",1),("climate",1),("weather forecast",1),("farmers",2),("farming",1),("agriculture",1)],
 "2.4": [("health",2),("medical",2),("patient",2),("doctor",1),("hospital",2),("nhs",2),
   ("diagnos",2),("vital signs",2),("smartwatch",1),("medical image",2),("health app",2)],
 "2.5": [("entertainment",2),("film",1),("television",1),("watch",1),("streaming",1),("gaming",1),("cruise",2),("passenger",1),("avatar",1),("restaurant",1),
   ("leisure",2),("travel",1),("tourism",1),("music",1),("abroad",1),("home",1)],
 "2.6": [("government",2),("election",2),("voting",2),("parliament",1),("campaign",1),("police",2),("dashcam",1),("footage",1),
   ("political",2),("censorship",1),("state",1),("citizens",1)],
 "3.1": [("hardware",3),("cpu",1),("memory",1),("input device",2),("output device",2),("exoskeleton",2),("data centre",2),("data center",2),("touch screen",1),("touchscreen",1),("smartphone",1),
   ("biometric",2),("sensor",1),("printer",1),("processor",1)],
 "3.2": [("software",3),("operating system",2),("upgrade",1),("patch",1)],
 "3.3": [("network",2),("topology",3),("lan",1),("wan",1),("bandwidth",2),("router",1),("switch",1),("protocol",1)],
 "3.4": [("internet",2),("internet service provider",3),("isp",2),("world wide web",2),("web browser",2),
   ("browser",1),("url",1),("http",1),("website",1),("online",1),("geo-block",2),("geoblock",2),("vpn",2)],
 "3.5": [("email",2),("texting",2),("messaging",2),("voip",3),("video conferencing",3),
   ("communication",1),("chat",1),("skype",2),("social network",1)],
 "3.6": [("multimedia",3),("digital media",2),("image",1),("sound",1),("video",1),("presentation",1),
   ("animation",1),("streaming media",2),("gaming",1)],
 "3.7": [("database",3),("data stored",1),("records stored",1),("relational",2),("sql",2),("query",1)],
 "3.8": [("spreadsheet",3),("modelling",1),("simulation",3),("model",1),("data validation",2),("verification",1)],
 "3.9": [("project management",3),("product development life cycle",3),("pdlc",2),
   ("feasibility study",2),("requirements specification",2),("system development",1),("documentation",1),("end-user training",1)],
 "3.10": [("prince2",3),("ssadm",3),("pmbok",3),("cmmi",3),("gantt",3),("pert chart",3),
   ("entity relationship",3),("data flow diagram",3),("legacy system",2),("incident management",2)],
 "3.11": [("robot",3),("artificial intelligence",3),("expert system",3),("neural network",2),
   ("machine learning",3),("pattern-recognition",2),("pattern recognition",2),
   ("deepmind",2),("autonomous vehicle",2),("turing test",3),("captcha",3),
   ("fuzzy logic",3),("speech recognition",2),("facial recognition",2),("segway",1)],
 "3.12": [],
}

# -------------------------------------------------------------- matching ---
def norm(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-")
    return s

_word_re = {}
def hit(text, phrase):
    p = norm(phrase)
    if " " in p or "-" in p:
        return p in text
    if p not in _word_re:
        _word_re[p] = re.compile(r"\b" + re.escape(p))
    return bool(_word_re[p].search(text))

def score_codes(text, kwmap, allowed):
    scores, hits = {}, {}
    for code in allowed:
        tot, got = 0, []
        for phrase, w in kwmap.get(code, []):
            if hit(text, phrase):
                tot += w; got.append(phrase)
        if tot:
            scores[code] = tot; hits[code] = got
    return scores, hits

def rank(scores):
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))

def codes_dt(row, text):
    allowed = [str(i) for i in range(1, 11)] if row.get("course") == "HL" else [str(i) for i in range(1, 7)]
    scores, hits = score_codes(text, DT_KW, allowed)
    if not scores:
        return [], "low", "dt-2016: no keyword hit"
    r = rank(scores)
    codes = [r[0][0]]
    basis = f"dt-2016 kw {r[0][0]}({r[0][1]}): {','.join(hits[r[0][0]][:4])}"
    if len(r) > 1 and r[1][1] >= 3 and r[1][1] >= r[0][1] - 1:
        codes.append(r[1][0]); basis += f"; +{r[1][0]}({r[1][1]}): {','.join(hits[r[1][0]][:3])}"
    conf = "high" if r[0][1] >= 3 and (len(r) == 1 or r[0][1] - r[1][1] >= 2) else ("med" if r[0][1] >= 2 else "low")
    return codes, conf, basis

def codes_sehs(row, text):
    paper = str(row.get("paper") or "")
    if paper == "3":
        scores, hits = score_codes(text, SEHS_OPT_KW, list(SEHS_OPT_KW))
        era = "sehs-2018 option (HL Paper 3 content; course field says SL)"
    else:
        scores, hits = score_codes(text, SEHS_CORE_KW, list(SEHS_CORE_KW))
        era = "sehs-2018 core"
    if not scores:
        return [], "low", f"{era}: no keyword hit"
    r = rank(scores)
    # Papers 2-3 are multi-part with unrelated sub-questions: keep every
    # code scoring at least half the top score (cap 3).
    if paper in ("2", "3"):
        codes = [c for c, s in r if s >= max(1, r[0][1] * 0.5)][:3]
    else:
        codes = [r[0][0]]
    basis = f"{era} kw " + "; ".join(f"{c}({s}): {','.join(hits[c][:3])}" for c, s in r[:len(codes)])
    second = r[1][1] if len(r) > 1 else 0
    conf = "high" if r[0][1] >= 3 and r[0][1] - second >= 2 else ("med" if r[0][1] >= 2 else "low")
    return codes, conf, basis

def codes_ds(row, text):
    paper = str(row.get("paper") or "")
    # HL Paper 3 rows carry only pre-release boilerplate in the stem.
    if paper == "3" and ("pre-release" in text or "prerelease" in text or "pre-released" in text):
        return ["3.12"], "low", "itgs-2012 field rule: HL Paper 3 pre-release boilerplate, content stem absent -> 3.12 case study"
    allowed = [f"1.{i}" for i in range(1, 13)] + [f"2.{i}" for i in range(1, 7)] + [f"3.{i}" for i in range(1, 10)]
    if row.get("course") == "HL":
        allowed += ["3.10", "3.11"]
    scores, hits = score_codes(text, DS_KW, allowed)
    if not scores:
        return [], "low", "itgs-2012: no keyword hit"
    codes, parts = [], []
    # One code per strand (ITGS P1 integrates scenario + system + issue).
    for strand in ("2.", "3.", "1."):
        cand = [(c, s) for c, s in rank(scores) if c.startswith(strand)]
        if not cand:
            continue
        c, s = cand[0]
        thresh = 1 if strand == "2." else 2
        if s >= thresh:
            codes.append(c); parts.append(f"{c}({s}): {','.join(hits[c][:3])}")
    if not codes:
        c, s = rank(scores)[0]; codes = [c]; parts = [f"{c}({s}): {','.join(hits[c][:3])}"]
    codes = codes[:3]
    top = max(scores.values())
    conf = "med" if top >= 3 else "low"
    return codes, conf, "itgs-2012 kw " + "; ".join(parts)

def stem_sig(stem):
    words = re.findall(r"[a-z0-9]+", norm(stem))
    return "_".join(words[:8])[:72]

def row_text(row):
    t = row.get("stem_text") or ""
    extra = []
    for p in row.get("parts") or []:
        tx = p.get("text") if isinstance(p, dict) else None
        if tx and tx not in t:
            extra.append(tx)
    return norm(t + " " + " ".join(extra))

def main():
    rows = [json.loads(l) for l in open(MASTER)]
    mine = [r for r in rows if r.get("subject") in SUBJECTS]
    out = []
    stats = defaultdict(Counter)
    for r in mine:
        text = row_text(r)
        if r["subject"] == "Design Technology":
            codes, conf, basis = codes_dt(r, text)
        elif r["subject"] == "Digital Society":
            codes, conf, basis = codes_ds(r, text)
        else:
            codes, conf, basis = codes_sehs(r, text)
        out.append({"id": r["id"], "subject": r["subject"], "topic_codes": codes,
                    "confidence": conf, "basis": basis, "stem_sig": stem_sig(r.get("stem_text") or "")})
        stats[r["subject"]]["n"] += 1
        stats[r["subject"]]["mapped" if codes else "unmapped"] += 1
        stats[r["subject"]][f"conf_{conf}"] += 1
        for c in codes:
            stats[r["subject"]][f"code_{c}"] += 1
    OUT_TITLES.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_TITLES, "w") as f:
        json.dump(TITLES, f, indent=2, ensure_ascii=False, sort_keys=False)
        f.write("\n")
    with open(OUT_CORR, "w") as f:
        for o in out:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    # validation: 100% of used codes present in titles, exact id coverage
    used = defaultdict(set)
    for o in out:
        for c in o["topic_codes"]:
            used[o["subject"]].add(c)
    missing = {s: sorted(cs - set(TITLES[s])) for s, cs in used.items()}
    assert not any(missing.values()), missing
    assert [o["id"] for o in out] == [r["id"] for r in mine] and len(out) == len(mine)
    print(f"rows {len(out)}  ids_match_master_subset=True  titles_cover_used=100%")
    for s in SUBJECTS:
        st = stats[s]
        print(f"\n{s}: n={st['n']} mapped={st['mapped']} unmapped={st['unmapped']} "
              f"conf high={st['conf_high']} med={st['conf_med']} low={st['conf_low']}")
        codes = sorted((k[5:], v) for k, v in st.items() if k.startswith("code_"))
        print("  codes:", ", ".join(f"{c}={n}" for c, n in codes))
    print("\nUNMAPPED / LOW sample:")
    for o in out:
        if not o["topic_codes"] or o["confidence"] == "low":
            print(" ", o["subject"][:4], o["id"], o["topic_codes"], o["confidence"], "|", o["stem_sig"][:60])

if __name__ == "__main__":
    main()
