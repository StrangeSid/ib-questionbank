#!/usr/bin/env python3
"""BM + Psychology topic titles and unmapped-record mapping (topicfix lane).

Inputs (read-only):
  data/master/questions.jsonl
Outputs (write scope only):
  data/topicfix/bm-psych_titles.json        {subject: {code: title}}
  data/topicfix/bm-psych_corrections.jsonl  {id,subject,topic_codes,confidence,basis[,stem_sig]}
  data/topicfix/bm-psych_SUMMARY.md

Method, per unmapped record (empty topic_codes), in order:
  1. TWIN (BM mainly): the same question often exists in master twice
     (PESTLE lane unmapped + BM lane mapped). If >=90% of the unmapped
     record's normalized tokens (stem+parts) are contained in a mapped
     record of the same subject, copy that record's codes.
     Basis cites the twin id. Ambiguous near-ties fall through to keywords.
  2. HEADINGS/SLOTS (Psych): explicit level/option headings in the stem;
     Paper 1 slot (Q1/Q4=biological, Q2/Q5=cognitive, Q3/Q6=sociocultural)
     and Paper 2 option blocks (Q1-3 abnormal, Q4-6 developmental,
     Q7-9 health, Q10-12 human relationships, Q13-15 sport=pre2019 only)
     as corroborating evidence, never sole evidence.
  3. KEYWORDS: specific-phrase rules (2024 BM semantics for both BM eras,
     matching how master is already tagged; old-syllabus Psych codes).
     Assign only when evidence is decent (>=1 strong phrase); otherwise
     leave unmapped and count the reason.

Codes are only ever taken from the distinct codes already present in
master for that subject. BM corrections use 2024-tree codes
(1.1-5.9 + TOOL.*); legacy 4.7/4.8 are never assigned. Pre-2019 Psych
sport-option questions have no code in the master scheme and are left
unmapped (reason counted), never force-mapped to a nearest option.

stem_sig (BM rows): first 80 chars of stem_text after stripping
![[shared-context:...]] markers, lowercasing, punctuation->space and
whitespace collapsing. BM ids collide in master (46 dup ids), so the
merger should match on (id, stem_sig).
"""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data" / "master" / "questions.jsonl"
OUT_DIR = ROOT / "data" / "topicfix"
TITLES_PATH = OUT_DIR / "bm-psych_titles.json"
CORR_PATH = OUT_DIR / "bm-psych_corrections.jsonl"
SUMMARY_PATH = OUT_DIR / "bm-psych_SUMMARY.md"

# ---------------------------------------------------------------- titles
# BM: official subtopic titles, IB Business Management guide,
# first assessment 2024 (syllabus outline). Same code -> same title for
# both eras, because master BM tagging already uses 2024 semantics for
# bm-2016 records (verified on samples: 1.5=growth, 3.3=costs,
# 5.5=break-even, 4.6=international marketing). 4.7/4.8 exist only in
# the 2016 guide; kept as legacy titles so coverage stays 100%.
BM_TITLES = {
    "1.1": "What is a business?",
    "1.2": "Types of business entities",
    "1.3": "Business objectives",
    "1.4": "Stakeholders",
    "1.5": "Growth and evolution",
    "1.6": "Multinational companies (MNCs)",
    "2.1": "Introduction to human resource management",
    "2.2": "Organizational structure",
    "2.3": "Leadership and management",
    "2.4": "Motivation and demotivation",
    "2.5": "Organizational (corporate) culture",
    "2.6": "Communication",
    "2.7": "Industrial/employee relations",
    "3.1": "Introduction to finance",
    "3.2": "Sources of finance",
    "3.3": "Costs and revenues",
    "3.4": "Final accounts",
    "3.5": "Profitability and liquidity ratio analysis",
    "3.6": "Efficiency ratio analysis",
    "3.7": "Cash flow",
    "3.8": "Investment appraisal",
    "3.9": "Budgets",
    "4.1": "Introduction to marketing",
    "4.2": "Marketing planning",
    "4.3": "Sales forecasting",
    "4.4": "Market research",
    "4.5": "The seven Ps of the marketing mix",
    "4.6": "International marketing",
    "4.7": "International marketing (2016 guide, legacy code)",
    "4.8": "E-commerce (2016 guide, legacy code)",
    "5.1": "Introduction to operations management",
    "5.2": "Operations methods",
    "5.3": "Lean production and quality management",
    "5.4": "Location",
    "5.5": "Break-even analysis",
    "5.6": "Production planning",
    "5.7": "Crisis management and contingency planning",
    "5.8": "Research and development",
    "5.9": "Management information systems",
    "TOOL.ANSOFF": "Toolkit · Ansoff Matrix",
    "TOOL.BCG": "Toolkit · Boston Consulting Group (BCG) matrix",
    "TOOL.BUSINESS_PLAN": "Toolkit · Business plan",
    "TOOL.CIRCULAR": "Toolkit · Circular business models (alias code)",
    "TOOL.CIRCULAR_BUSINESS_MODELS": "Toolkit · Circular business models",
    "TOOL.CONTRIBUTION": "Toolkit · Contribution costing",
    "TOOL.CRITICAL_PATH_ANALYSIS": "Toolkit · Critical path analysis",
    "TOOL.DECISION_TREES": "Toolkit · Decision trees",
    "TOOL.DESCRIPTIVE_STATISTICS": "Toolkit · Descriptive statistics",
    "TOOL.FORCE_FIELD_ANALYSIS": "Toolkit · Force field analysis",
    "TOOL.GANTT_CHART": "Toolkit · Gantt chart",
    "TOOL.HOFSTEDE": "Toolkit · Hofstede's cultural dimensions",
    "TOOL.PORTER": "Toolkit · Porter's generic strategies",
    "TOOL.STEEPLE": "Toolkit · STEEPLE analysis",
}
# Psych: old codes per syllabus-map/eco-bm-psych.md ("Core Bio/Cog/Socio +
# Research + Options (Abnormal/Developmental/Health/Human relationships)");
# 2027 codes per the same map's new tree (Concepts x Content x Contexts,
# HL extensions Culture/Motivation/Technology + Data analysis). RM expands
# to "Research methodology" (map wording), not "Research methods".
PSY_TITLES = {
    "CORE-BIO": "Core · Biological approach",
    "CORE-COG": "Core · Cognitive approach",
    "CORE-SOCIO": "Core · Sociocultural approach",
    "RESEARCH": "Research methods",
    "OPT-ABNORMAL": "Option · Abnormal psychology",
    "OPT-DEVELOPMENTAL": "Option · Developmental psychology",
    "OPT-HEALTH": "Option · Health psychology",
    "OPT-HR": "Option · Human relationships",
    "PSY27.CONCEPT.BIAS": "2027 · Concept · Bias",
    "PSY27.CONCEPT.CAUSALITY": "2027 · Concept · Causality",
    "PSY27.CONCEPT.MEASUREMENT": "2027 · Concept · Measurement",
    "PSY27.CONCEPT.PERSPECTIVE": "2027 · Concept · Perspective",
    "PSY27.CONCEPT.RESPONSIBILITY": "2027 · Concept · Responsibility",
    "PSY27.CONTENT.BIO": "2027 · Content area · Biological",
    "PSY27.CONTENT.COG": "2027 · Content area · Cognitive",
    "PSY27.CONTENT.SOCIO": "2027 · Content area · Sociocultural",
    "PSY27.CONTENT.RM": "2027 · Content area · Research methodology",
    "PSY27.CONTEXT.DEVELOPMENT": "2027 · Context · Human development",
    "PSY27.CONTEXT.HEALTH": "2027 · Context · Health and well-being",
    "PSY27.CONTEXT.LEARNING": "2027 · Context · Learning and cognition",
    "PSY27.HL.DATA": "2027 · HL extension · Data analysis",
    "PSY27.HL.TECHNOLOGY": "2027 · HL extension · Technology",
}

# ---------------------------------------------------------------- helpers
def norm(text):
    t = re.sub(r"!\[\[[^\]]*\]\]", " ", text or "")
    t = re.sub(r"[^a-z0-9 ]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def stem_sig(record):
    return norm(record.get("stem_text") or "")[:80]


def combined_text(record):
    parts = " ".join(p.get("text") or "" for p in (record.get("parts") or []))
    return (record.get("stem_text") or "") + " " + parts


def phrases_hit(text_low, phrases):
    """phrases: list of (phrase, weight). Returns (score, [hit phrases])."""
    score, hits = 0, []
    for phrase, w in phrases:
        if re.search(r"\b" + re.escape(phrase) + r"s?\b", text_low):
            score += w
            hits.append(phrase)
    return score, hits


# ---------------------------------------------------------------- BM rules
# 2024 semantics. Weight 3 = strong specific phrase, 2 = medium.
BM_RULES = {
    "1.1": [("setting up a new business", 3), ("steps in setting up", 3),
            ("starting up a business", 3), ("starting the business", 2),
            ("primary sector", 3), ("secondary sector", 3),
            ("tertiary sector", 3), ("quaternary sector", 3),
            ("entrepreneur", 3), ("intrapreneur", 3),
            ("business activity", 2), ("value added", 2)],
    "1.2": [("sole trader", 3), ("partnership", 3),
            ("private limited company", 3), ("public limited company", 3),
            ("privately held", 3), ("publicly held", 3),
            ("cooperative", 3), ("co-operative", 3),
            ("non-governmental", 3), ("social enterprise", 3),
            ("legal status", 3), ("for-profit microfinance", 3),
            ("charity", 2), ("charities", 2)],
    "1.3": [("mission statement", 3), ("vision statement", 3),
            ("business objective", 3), ("ethical objective", 3),
            ("strategic objective", 3), ("tactical objective", 3),
            ("corporate social responsibility", 3), ("triple bottom line", 3),
            ("business ethics", 3), ("organizational ethics", 3),
            ("organisational ethics", 3), ("ethics", 2)],
    "1.4": [("stakeholder", 3), ("shareholders", 2)],
    "1.5": [("internal growth", 3), ("external growth", 3),
            ("merger", 3), ("acquisition", 3), ("takeover", 3),
            ("joint venture", 3), ("strategic alliance", 3),
            ("franchising", 3), ("take over", 3), ("takeover", 3),
            ("economies of scale", 3),
            ("economy of scale", 3), ("diseconomies of scale", 3),
            ("diseconomy of scale", 3), ("mergers", 3)],
    "1.6": [("multinational", 3), ("globalisation", 3),
            ("globalization", 3), ("glocalisation", 3),
            ("foreign direct investment", 3)],
    "2.1": [("human resource management", 3), ("human resources strategy", 3),
            ("human resource", 2), ("recruitment process", 3),
            ("steps in the process of recruitment", 3),
            ("process of recruitment", 3), ("recruiting", 2),
            ("dismissal", 3), ("redundancy", 3), ("redundancies", 3),
            ("off-the-job training", 3), ("on-the-job training", 3),
            ("on the job training", 3), ("induction", 2),
            ("organisational change", 2), ("organizational change", 2)],
    "2.2": [("organisational structure", 3), ("organizational structure", 3),
            ("span of control", 3), ("chain of command", 3),
            ("de-layering", 3), ("delayering", 3), ("centralisation", 3),
            ("centralization", 3), ("decentralisation", 3),
            ("decentralization", 3), ("matrix structure", 3),
            ("flat structure", 2), ("tall structure", 2),
            ("hierarchy", 2), ("delegation", 2)],
    "2.3": [("leadership style", 3), ("autocratic", 3),
            ("paternalistic", 3), ("laissez-faire", 3),
            ("manager and a leader", 3), ("manager vs leader", 3),
            ("difference between a manager and a leader", 3),
            ("leadership and management", 3),
            ("functions of management", 2), ("leadership", 2)],
    "2.4": [("maslow", 3), ("herzberg", 3), ("daniel pink", 3),
            ("motivation theory", 3), ("motivation theories", 3),
            ("scientific management", 3), ("appraisal", 3),
            ("piece rate", 3), ("piece-rate", 3), ("time rate", 3),
            ("salary", 2), ("wages", 2), ("commission", 2),
            ("performance-related pay", 3), ("profit-related pay", 3),
            ("employee share ownership", 3), ("fringe payments", 3),
            ("job enrichment", 3), ("job enlargement", 3),
            ("job rotation", 3), ("empowerment", 2),
            ("flexi-time", 2), ("flexitime", 2),
            ("demotivated", 3), ("demotivation", 3), ("motivation", 2)],
    "2.5": [("organizational culture", 3), ("organisational culture", 3),
            ("corporate culture", 3), ("elements of an organizational culture", 3),
            ("elements of an organisational culture", 3), ("culture", 2)],
    "2.6": [("barriers to communication", 3), ("channel of communication", 3),
            ("formal communication", 3), ("informal communication", 3),
            ("grapevine", 3), ("communication", 2)],
    "2.7": [("industrial/employee relations", 3), ("employee relations", 3),
            ("industrial relations", 3), ("trade union", 3),
            ("collective bargaining", 3), ("industrial action", 3),
            ("works council", 3), ("conciliation", 3), ("arbitration", 3),
            ("strike action", 3), ("strike", 2)],
    "3.1": [("capital expenditure", 3), ("revenue expenditure", 3),
            ("role of finance", 3)],
    "3.2": [("sources of finance", 3), ("source of finance", 3),
            ("external finance", 3), ("internal finance", 3),
            ("short-term finance", 3), ("long-term finance", 3),
            ("overdraft", 3), ("trade credit", 3), ("debt factoring", 3),
            ("leasing", 2), ("venture capital", 3), ("business angel", 3),
            ("crowdfunding", 3), ("share capital", 2), ("loan capital", 2)],
    "3.3": [("fixed cost", 3), ("fixed costs", 3), ("variable cost", 3),
            ("variable costs", 3), ("total costs", 2), ("direct costs", 2),
            ("indirect costs", 2), ("overhead", 2),
            ("revenue streams", 3), ("costs and revenues", 3)],
    "3.4": [("final accounts", 3), ("income statement", 3),
            ("profit and loss account", 3), ("balance sheet", 3),
            ("statement of financial position", 3), ("depreciation", 3),
            ("net book value", 3), ("intangible asset", 3),
            ("current asset", 3), ("current liabilities", 3),
            ("non-current liabilities", 3), ("retained earnings", 3)],
    "3.5": [("gross profit margin", 3), ("net profit margin", 3),
            ("profitability ratio", 3), ("liquidity ratio", 3),
            ("current ratio", 3), ("acid test", 3), ("roce", 3),
            ("return on capital employed", 3), ("profitability", 2),
            ("liquidity", 2)],
    "3.6": [("efficiency ratio", 3), ("stock turnover", 3),
            ("inventory turnover", 3), ("stock turnover in days", 3),
            ("debtor days", 3), ("creditor days", 3),
            ("gearing ratio", 3)],
    "3.7": [("cash flow", 3), ("cash-flow", 3), ("working capital cycle", 2),
            ("improve its cash flow", 3), ("improve cash flow", 3)],
    "3.8": [("investment appraisal", 3), ("payback period", 3),
            ("average rate of return", 3), ("net present value", 3),
            ("npv", 3), ("arr", 2), ("discount rate", 2)],
    "3.9": [("budget", 3), ("budgets", 3), ("variance analysis", 3),
            ("adverse variance", 3), ("favourable variance", 3),
            ("favorable variance", 3)],
    "4.1": [("market share", 3), ("market size", 3), ("market growth", 3),
            ("niche market", 3), ("mass market", 3),
            ("unique selling point", 3), ("usp", 3)],
    "4.2": [("marketing plan", 3), ("marketing planning", 3),
            ("segmentation", 3), ("targeting", 3), ("target market", 3),
            ("target markets", 3), ("positioning", 3),
            ("perception map", 3), ("position map", 3),
            ("marketing strategy", 2)],
    "4.3": [("sales forecasting", 3), ("sales forecast", 3),
            ("moving average", 3), ("extrapolation", 3),
            ("time series", 3), ("correlation", 2)],
    "4.4": [("market research", 3), ("primary market research", 3),
            ("secondary market research", 3), ("primary research", 3),
            ("secondary research", 3), ("sampling", 3),
            ("questionnaire", 3), ("focus group", 3), ("focus groups", 3),
            ("survey", 2), ("convenience sampling", 3),
            ("quota sampling", 3), ("random sampling", 3)],
    "4.5": [("product life cycle", 3), ("pricing strategy", 3),
            ("pricing strategies", 3), ("price skimming", 3),
            ("penetration pricing", 3), ("cost-plus", 3), ("cost plus", 3),
            ("predatory pricing", 3), ("loss leader", 3),
            ("price discrimination", 3), ("psychological pricing", 3),
            ("promotional mix", 3), ("promotional strategy", 3),
            ("distribution channel", 3), ("distribution strategy", 3),
            ("e-commerce", 3), ("extension strategy", 3),
            ("marketing mix", 3), ("extended marketing mix", 3),
            ("social media marketing", 3), ("promotion", 2),
            ("advertising", 2), ("packaging", 2), ("branding", 2),
            ("brand loyalty", 3)],
    "4.6": [("international marketing", 3), ("global marketing", 3),
            ("international market", 3), ("market entry", 3),
            ("export", 2)],
    "5.1": [("operations management", 3), ("operations strategy", 3),
            ("operations management strategy", 3)],
    "5.2": [("batch production", 3), ("job production", 3),
            ("mass production", 3), ("flow production", 3),
            ("cellular manufacturing", 3), ("mass customisation", 3),
            ("mass customization", 3), ("production method", 3),
            ("operations methods", 3)],
    "5.3": [("lean production", 3), ("kaizen", 3), ("just-in-time", 3),
            ("just in time", 3), ("jit production", 3), ("kanban", 3),
            ("quality assurance", 3), ("quality control", 3),
            ("total quality management", 3), ("tqm", 3),
            ("quality circle", 3), ("quality circles", 3),
            ("benchmarking", 3), ("six sigma", 3),
            ("cradle-to-cradle", 3), ("cradle to cradle", 3)],
    "5.4": [("outsourcing", 3), ("outsourced", 3), ("outsource", 3),
            ("offshoring", 3), ("reshoring", 3), ("insourcing", 3),
            ("subcontracting", 3), ("specific location for production", 3),
            ("location for production", 2), ("location", 2),
            ("production facility", 2)],
    "5.5": [("break-even", 3), ("break even", 3), ("margin of safety", 3),
            ("contribution per unit", 3), ("total contribution", 3)],
    "5.6": [("production planning", 3), ("production schedule", 3),
            ("stock control", 3), ("lead time", 3), ("buffer stock", 3),
            ("reorder level", 3), ("reorder quantity", 3),
            ("capacity utilization", 2), ("capacity utilisation", 2),
            ("cost to make", 3), ("cost to buy", 3)],
    "5.7": [("crisis management", 3), ("contingency plan", 3),
            ("contingency planning", 3)],
    "5.8": [("research and development", 3), ("r&d", 3),
            ("product innovation", 3), ("process innovation", 3),
            ("innovation", 3)],
    "5.9": [("management information system", 3), ("big data", 3),
            ("data analytics", 3)],
}
# explicit tool mentions -> codes actually present in master
# (TOOL.SWOT does not occur in master, so SWOT mentions add no code)
BM_TOOL_RULES = [
    ("ansoff", "TOOL.ANSOFF"),
    ("boston consulting group", "TOOL.BCG"),
    ("bcg matrix", "TOOL.BCG"),
    ("business plan", "TOOL.BUSINESS_PLAN"),
    ("circular business model", "TOOL.CIRCULAR_BUSINESS_MODELS"),
    ("circular business models", "TOOL.CIRCULAR_BUSINESS_MODELS"),
    ("contribution costing", "TOOL.CONTRIBUTION"),
    ("absorption costing", "TOOL.CONTRIBUTION"),
    ("make or buy", "TOOL.CONTRIBUTION"),
    ("critical path", "TOOL.CRITICAL_PATH_ANALYSIS"),
    ("decision tree", "TOOL.DECISION_TREES"),
    ("descriptive statistics", "TOOL.DESCRIPTIVE_STATISTICS"),
    ("force field", "TOOL.FORCE_FIELD_ANALYSIS"),
    ("gantt", "TOOL.GANTT_CHART"),
    ("hofstede", "TOOL.HOFSTEDE"),
    ("porter's generic", "TOOL.PORTER"),
    ("porter generic", "TOOL.PORTER"),
    ("generic strategies", "TOOL.PORTER"),
    ("steeple", "TOOL.STEEPLE"),
]

# ---------------------------------------------------------------- Psych rules
PSY_RULES = {
    "CORE-BIO": [("biological level of analysis", 4), ("biological approach", 4),
                 ("biological factor", 2), ("neurotransmitter", 4),
                 ("neurotransmission", 4), ("localization of function", 4),
                 ("localisation of function", 4), ("brain imaging", 4),
                 ("physiological process", 3), ("physiological processes", 3),
                 ("genetic inheritance", 4), ("evolutionary explanation", 4),
                 ("brain and behaviour", 3), ("brain and behavior", 3),
                 ("animal research", 3), ("hormone", 3), ("neurons", 3),
                 ("cognition and physiology", 3)],
    "CORE-COG": [("cognitive level of analysis", 4), ("cognitive approach", 4),
                 ("cognitive process", 3), ("cognitive processes", 3),
                 ("biological factor may affect one cognitive process", 5),
                 ("schema theory", 4), ("memory model", 3),
                 ("multi-store", 3), ("working memory", 3),
                 ("reconstructive memory", 3), ("decision-making", 2),
                 ("decision making", 2), ("emotion may affect one cognitive", 3),
                 ("emotion on one cognitive", 3),
                 ("reliability of one cognitive process", 3),
                 ("technology and cognitive", 3)],
    "CORE-SOCIO": [("sociocultural level of analysis", 4),
                   ("sociocultural approach", 4),
                   ("social identity theory", 4), ("cultural dimension", 4),
                   ("cultural dimensions", 4), ("conformity", 3),
                   ("obedience", 3), ("acculturation", 4),
                   ("enculturation", 4), ("social learning theory", 4),
                   ("situational and/or dispositional", 4),
                   ("investigating individuals and groups", 3),
                   ("compliance techniques", 4), ("error in attribution", 4),
                   ("formation of stereotypes", 4), ("etic", 3),
                   ("social and/or cultural factors affect one cognitive", 3),
                   ("sociocultural factors", 2)],
    "RESEARCH": [("research method", 2), ("research methodology", 3),
                 ("research methods", 2)],
    "OPT-ABNORMAL": [("abnormal psychology", 4), ("abnormality", 3),
                     ("abnormal behaviour", 3), ("abnormal behavior", 3),
                     ("psychological disorder", 4), ("disorder", 3),
                     ("diagnosis", 4), ("diagnostic", 3),
                     ("prevalence", 3), ("etiology", 3), ("aetiology", 3),
                     ("eclectic approach", 3), ("treatment of one disorder", 3),
                     ("approaches to treatment", 3), ("biomedical", 2),
                     ("individual approach", 2), ("normality and abnormality", 4)],
    "OPT-DEVELOPMENTAL": [("developmental psychology", 4),
                          ("cognitive development", 4),
                          ("human development", 3),
                          ("attachment in childhood", 4),
                          ("adolescence", 3), ("gender roles", 3),
                          ("resilience", 3), ("childhood trauma", 3),
                          ("deprivation", 2), ("physical change and development of identity", 4),
                          ("play in development", 3)],
    "OPT-HEALTH": [("health psychology", 4), ("health-related behaviour", 4),
                   ("health-related behavior", 4),
                   ("health promotion", 4), ("promoting health", 3),
                   ("coping with stress", 4), ("strategies for coping with stress", 4),
                   ("aspects of stress", 3), ("stress", 2),
                   ("substance abuse", 4), ("addictive behaviour", 4),
                   ("addictive behavior", 4), ("overeating", 3),
                   ("obesity", 3), ("health beliefs", 3),
                   ("health problems", 2)],
    "OPT-HR": [("human relationships", 4), ("personal relationships", 4),
               ("group dynamics", 4), ("attraction", 3),
               ("maintaining relationships", 4), ("bystander", 4),
               ("bystanderism", 4), ("violence", 3),
               ("conflict resolution", 4), ("origins of conflict", 4),
               ("altruism", 3), ("prosocial behaviour", 2),
               ("prosocial behavior", 2), ("relationships later in life", 2),
               ("relationships", 2),
               ("formation and maintenance of relationships", 4)],
}
PSY_HEADINGS = [  # (regex on stem start / heading line, code)
    (r"biological level of analysis", "CORE-BIO"),
    (r"cognitive level of analysis", "CORE-COG"),
    (r"sociocultural level of analysis", "CORE-SOCIO"),
    (r"developmental psychology", "OPT-DEVELOPMENTAL"),
    (r"health psychology", "OPT-HEALTH"),
    (r"psychology of human relationships", "OPT-HR"),
    (r"abnormal psychology", "OPT-ABNORMAL"),
]
PSY_SPORT_PHRASES = ["sport psychology", "in sport", "team cohesion",
                     "drugs in sport", "drug use in sport", "athlete",
                     "burnout in sport", "coaches influence", "skill development in sport",
                     "arousal and/or anxiety to performance", "extreme sports"]
P1_SLOT = {1: "CORE-BIO", 2: "CORE-COG", 3: "CORE-SOCIO",
           4: "CORE-BIO", 5: "CORE-COG", 6: "CORE-SOCIO"}
P2_BLOCK = [(1, 3, "OPT-ABNORMAL"), (4, 6, "OPT-DEVELOPMENTAL"),
            (7, 9, "OPT-HEALTH"), (10, 12, "OPT-HR"), (13, 15, "SPORT")]


def q_int(record):
    try:
        return int(str(record.get("q_no") or "").lstrip("0") or 0)
    except ValueError:
        return 0


# ---------------------------------------------------------------- twin index
def build_twin_index(mapped_by_subject):
    index = {}
    for subj, recs in mapped_by_subject.items():
        index[subj] = [(r, set(norm(combined_text(r)).split())) for r in recs]
    return index


def find_twin(record, twin_index):
    toks = set(norm(combined_text(record)).split())
    if len(toks) < 12:
        return None, 0.0, 0.0
    scored = []
    for m, mt in twin_index.get(record["subject"], []):
        if not mt or m["id"] == record["id"]:
            continue
        inter = len(toks & mt)
        contain = inter / len(toks)
        if contain >= 0.9:
            jac = inter / len(toks | mt)
            scored.append((contain, jac, m))
    if not scored:
        return None, 0.0, 0.0
    scored.sort(key=lambda x: (-x[0], -x[1]))
    contain, jac, best = scored[0]
    if len(scored) > 1:
        c2, j2, m2 = scored[1]
        if (contain - c2 < 0.005 and abs(jac - j2) < 0.05
                and set(m2.get("topic_codes") or []) != set(best.get("topic_codes") or [])):
            return None, contain, jac  # ambiguous -> keyword fallback
    return best, contain, jac


# ---------------------------------------------------------------- BM mapper
def map_bm(record, twin_index):
    twin, contain, jac = find_twin(record, twin_index)
    if twin is not None:
        return (list(twin.get("topic_codes") or []), "high",
                f"twin:{twin['id']} contain={contain:.2f} jac={jac:.2f}", None)
    parts = [p.get("text") or "" for p in (record.get("parts") or [])]
    texts = parts if parts else [record.get("stem_text") or ""]
    agg, hits_by_code = Counter(), defaultdict(list)
    for t in texts:
        low = t.lower()
        for code, phrases in BM_RULES.items():
            s, hits = phrases_hit(low, phrases)
            if s:
                agg[code] += s
                hits_by_code[code].extend(hits)
    full_low = " ".join(texts).lower()
    for phrase, tool in BM_TOOL_RULES:
        if phrase != "swot" and re.search(r"\b" + re.escape(phrase), full_low):
            agg[tool] += 3
            hits_by_code[tool].append(phrase)
    strong = [(c, s) for c, s in agg.items() if s >= 3]
    if not strong:
        return None, None, "", "insufficient_evidence_no_strong_bm_phrase"
    strong.sort(key=lambda kv: (-kv[1], kv[0]))
    codes = [c for c, _ in strong[:3]]
    tools = [c for c, _ in strong if c.startswith("TOOL.") and c not in codes]
    codes = codes[:3] + tools[:1]
    top = strong[0][1]
    conf = "high" if top >= 6 or len([1 for _, s in strong if s >= 3]) >= 2 else "med"
    basis = "keywords:" + ";".join(f"{c}<-{','.join(hits_by_code[c][:3])}"
                                    for c in codes)[:240]
    return codes, conf, basis, None


# ---------------------------------------------------------------- Psych mapper
def map_psy(record, twin_index):
    text = record.get("stem_text") or ""
    low = text.lower()
    paper = str(record.get("paper") or "")
    q = q_int(record)
    # sport option (pre-2019 P2 Q13-15 / headings): no code in master scheme
    sport_heading = "sport psychology" in low[:60]
    sport_block = paper == "2" and 13 <= q <= 15
    sport_kw = any(p in low for p in PSY_SPORT_PHRASES)
    if sport_heading or sport_block or (sport_kw and paper == "2" and q >= 13):
        return None, None, "", "sport_option_no_code_in_scheme"
    if paper == "3":
        return ["RESEARCH"], "med", "paper3_stimulus:research-article_precedent", None
    twin, contain, jac = find_twin(record, twin_index)
    if twin is not None:
        return (list(twin.get("topic_codes") or []), "high",
                f"twin:{twin['id']} contain={contain:.2f}", None)
    scores, hits_by_code = Counter(), defaultdict(list)
    for code, phrases in PSY_RULES.items():
        s, hits = phrases_hit(low, phrases)
        if s:
            scores[code] += s
            hits_by_code[code].extend(hits)
    basis_bits = []
    first_line = low[:80]
    for rx, code in PSY_HEADINGS:
        if re.search(rx, first_line):
            scores[code] += 4
            basis_bits.append(f"heading:{code}")
    if paper == "1" and q in P1_SLOT:
        code = P1_SLOT[q]
        scores[code] += 2
        basis_bits.append(f"P1slot:{code}")
    if paper == "2":
        for lo, hi, code in P2_BLOCK:
            if lo <= q <= hi and code != "SPORT":
                scores[code] += 2
                basis_bits.append(f"P2block:{code}")
    if not scores:
        return None, None, "", "insufficient_evidence_no_psy_phrase"
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_code, top_score = ranked[0]
    if top_score < 3:
        return None, None, "", "insufficient_evidence_weak_psy_phrase"
    codes = [top_code]
    if len(ranked) > 1 and ranked[1][1] >= 4 and ranked[1][1] >= top_score - 1 \
            and {top_code, ranked[1][0]} - {"RESEARCH"}:
        codes.append(ranked[1][0])
    agree = any(b.split(":")[-1] == top_code for b in basis_bits)
    conf = "high" if (agree and top_score >= 4) or top_score >= 7 else "med"
    basis = ";".join(basis_bits + [f"{c}<-{','.join(hits_by_code[c][:3])}" for c in codes])[:240]
    return codes, conf, basis, None


# ---------------------------------------------------------------- main
def main():
    records = [json.loads(l) for l in MASTER.open()]
    subjects = ["Business Management", "Psychology"]
    by_subject = {s: [r for r in records if r.get("subject") == s] for s in subjects}
    mapped_by_subject = {s: [r for r in by_subject[s] if r.get("topic_codes")]
                         for s in subjects}
    twin_index = build_twin_index(mapped_by_subject)

    # titles: exactly the distinct codes present in master, per subject
    titles = {}
    for subj, table in [("Business Management", BM_TITLES), ("Psychology", PSY_TITLES)]:
        present = sorted({c for r in by_subject[subj] for c in (r.get("topic_codes") or [])})
        missing = [c for c in present if c not in table]
        extra = [c for c in table if c not in present]
        assert not missing, f"{subj} codes without titles: {missing}"
        titles[subj] = {c: table[c] for c in present}
        if extra:
            print(f"note: {subj} title-table codes not in master (excluded): {extra}")

    corrections, unmapped_reasons = [], defaultdict(Counter)
    stats = {}
    for subj in subjects:
        arr = by_subject[subj]
        before = [r for r in arr if not r.get("topic_codes")]
        assigned = 0
        for r in before:
            if subj == "Business Management":
                codes, conf, basis, reason = map_bm(r, twin_index)
            else:
                codes, conf, basis, reason = map_psy(r, twin_index)
            if codes:
                assigned += 1
                row = {"id": r["id"], "subject": subj, "topic_codes": codes,
                       "confidence": conf, "basis": basis}
                if subj == "Business Management":
                    row["stem_sig"] = stem_sig(r)
                corrections.append(row)
            else:
                unmapped_reasons[subj][reason or "unknown"] += 1
                unmapped_reasons[subj + ":ids"][r["id"]] += 1  # placeholder, cleaned below
        stats[subj] = {"n": len(arr), "before": len(before), "assigned": assigned,
                       "remaining": len(before) - assigned}

    # clean placeholder keys into plain id lists
    remaining_ids = {}
    for subj in subjects:
        key = subj + ":ids"
        remaining_ids[subj] = sorted(unmapped_reasons.pop(key, {}).keys())

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TITLES_PATH.write_text(json.dumps(titles, indent=2, ensure_ascii=False) + "\n")
    with CORR_PATH.open("w") as f:
        for row in corrections:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # ---- validation (in-script, mirrored in SUMMARY) ----
    parsed_titles = json.loads(TITLES_PATH.read_text())
    assert set(parsed_titles) == set(subjects)
    for subj in subjects:
        present = {c for r in by_subject[subj] for c in (r.get("topic_codes") or [])}
        assert set(parsed_titles[subj]) == present, subj
        assert all(parsed_titles[subj][c] != c for c in present)
    by_id = {}
    for r in records:
        by_id.setdefault(r["id"], []).append(r)
    for row in corrections:
        assert row["id"] in by_id, row["id"]
        assert any(not x.get("topic_codes") for x in by_id[row["id"]]), row["id"]
        assert row["topic_codes"]
        assert all(c in parsed_titles[row["subject"]] for c in row["topic_codes"])
    # every correction code must be a code already used in master for that subject
    # (legacy 4.7/4.8 never assigned by BM rules; twin copies come from master)

    lines = [
        "# BM + Psychology topicfix — SUMMARY",
        "",
        "Generated by `pipeline/topicfix/bm-psych/map_unmapped.py` from "
        "`data/master/questions.jsonl` (read-only). Master/site/deploy untouched.",
        "",
        "## Titles coverage",
        "",
    ]
    for subj in subjects:
        lines.append(f"- {subj}: {len(parsed_titles[subj])}/{len(parsed_titles[subj])} "
                     f"distinct master codes titled (100%, title != code).")
    lines += [
        "- BM titles are the official subtopic titles from the IB Business Management "
        "guide (first assessment 2024). Master BM tagging already uses 2024 semantics "
        "for bm-2016 records (spot-verified: 1.5=growth, 3.3=costs, 5.5=break-even, "
        "4.6=international marketing), so one title per code serves both eras.",
        "- BM legacy codes 4.7/4.8 exist only in the 2016 guide (International "
        "marketing / E-commerce); titled as legacy, never assigned in corrections.",
        "- BM TOOL.CIRCULAR and TOOL.CIRCULAR_BUSINESS_MODELS are alias codes in "
        "master; both retained, CIRCULAR marked '(alias code)'.",
        "- Psych RM = 'Research methodology' per syllabus-map wording "
        "(map: Biological / Cognitive / Sociocultural / Research methodology).",
        "",
        "## Unmapped mapping (corrections-only)",
        "",
        "| subject | n | unmapped before | assigned | remaining |",
        "|---|---|---|---|---|",
    ]
    for subj in subjects:
        s = stats[subj]
        lines.append(f"| {subj} | {s['n']} | {s['before']} | {s['assigned']} | {s['remaining']} |")
    lines += ["", "Remaining-unmapped reasons:", ""]
    for subj in subjects:
        for reason, n in sorted(unmapped_reasons[subj].items()):
            lines.append(f"- {subj} `{reason}`: {n}")
    lines += ["", "## Hard cases (left unmapped, with reasons)", ""]
    for subj in subjects:
        lines.append(f"### {subj} remaining ({len(remaining_ids[subj])})")
        lines.append("")
        for i in remaining_ids[subj]:
            lines.append(f"- `{i}`")
        lines.append("")
    lines += [
        "## Method notes",
        "",
        "- Twin matching: unmapped PESTLE-lane records whose stem+parts tokens are "
        ">=90% contained in a mapped same-subject record copy that record's codes "
        "(basis cites twin id). Ambiguous near-ties fall back to keyword rules.",
        "- BM keyword rules use 2024-tree semantics for both eras; Psych rules use "
        "specific phrases plus stem headings, Paper-1 slot and Paper-2 option-block "
        "corroboration. Sport-option (pre-2019) questions are left unmapped: no "
        "sport code exists in the master Psych scheme.",
        "- BM correction rows carry `stem_sig` (first 80 chars of normalized stem) "
        "because 46 BM ids occur more than once in master; match on (id, stem_sig).",
        "",
        "## Validation",
        "",
        "- Titles JSON parses; keys = master subjects; per subject, title keys == "
        "distinct codes in master (100%); no title equals its code.",
        "- Corrections JSONL parses; every id exists in master and was unmapped "
        "there (checked per occurrence for duplicate BM ids); every assigned code "
        "exists in the titles table for that subject.",
        "- Spot-checks are recorded in the session report (3 BM, 5 Psych incl. "
        "1 PSY27 title check).",
        "",
    ]
    SUMMARY_PATH.write_text("\n".join(lines))
    print(json.dumps(stats, indent=1))
    print("reasons:", {s: dict(unmapped_reasons[s]) for s in subjects})
    print(f"wrote {TITLES_PATH}\n      {CORR_PATH}\n      {SUMMARY_PATH}")


if __name__ == "__main__":
    main()
