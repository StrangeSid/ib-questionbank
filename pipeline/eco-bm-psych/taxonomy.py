#!/usr/bin/env python3
"""Eco / BM / Psych topic tagging.

Rules are keyword -> code tables derived ONLY from:
  * syllabus-map/eco-bm-psych.md (trees, HL flags)
  * the local copy of the official guides (pipeline download of
    brilliantlearning "*-Syllabus-Guide.pdf"; unit lists + toolkit Fig.5)
Codes therefore stay inside the published trees.  Nothing here invents a
subtopic name.

Public API:
    tag_eco(text)            -> (codes, confidence)
    tag_bm(text)             -> (codes, confidence, tools)
    tag_psy_old(text, area)  -> (codes, confidence)
"""
import re

WORD = re.compile(r"[a-z0-9][a-z0-9'’\- ]*")


def _mk(table):
    out = []
    for code, pats, w in table:
        out.append((code, [(p, re.compile(r"\b" + p + r"\b", re.I), w) for p in pats]))
    return out


# ------------------------------------------------------------------ Economics
ECO = _mk([
    ("1.1", [r"opportunity cost", r"scarcity", r"scarce resources", r"factors of production",
             r"production possibilit(?:y|ies)", r"PPC", r"free good", r"economic good",
             r"land, labour", r"capital and entrepreneurship", r"wants"], 2),
    ("1.2", [r"positive statement", r"normative statement", r"ceteris paribus",
             r"microeconomics", r"macroeconomics", r"fallacy of composition",
             r"economic model", r"economic assumption"], 2),
    ("2.1", [r"demand curve", r"law of demand", r"quantity demanded", r"determinants of demand",
             r"substitute good", r"complementary good", r"substitutes", r"complements",
             r"income effect", r"substitution effect", r"marginal utility", r"utility",
             r"Giffen", r"Veblen", r"demand"], 1),
    ("2.2", [r"supply curve", r"law of supply", r"quantity supplied", r"determinants of supply",
             r"marginal costs?", r"supply"], 1),
    ("2.3", [r"market equilibrium", r"equilibrium price", r"equilibrium quantity",
             r"price mechanism", r"allocative efficiency", r"consumer surplus",
             r"producer surplus", r"social surplus", r"market clearing"], 2),
    ("2.4", [r"bounded rationality", r"rational consumer", r"rational producer", r"altruism",
             r"behavioural economics", r"behavioral economics", r"nudge", r"anchoring",
             r"framing", r"loss aversion", r"fairness", r"reciprocity", r"rational"], 1),
    ("2.5", [r"price elasticity of demand", r"PED", r"income elasticity", r"YED",
             r"cross (?:price )?elasticity", r"XED", r"elastic", r"inelastic",
             r"unit elastic", r"tax incidence", r"elasticity"], 2),
    ("2.6", [r"price elasticity of supply", r"PES", r"elasticity of supply"], 2),
    ("2.7", [r"price ceiling", r"price floor", r"maximum price", r"minimum price",
             r"indirect tax", r"subsid(?:y|ies)", r"tax incidence", r"buffer stock"], 2),
    ("2.8", [r"externalit(?:y|ies)", r"externalities", r"negative externalit(?:y|ies)", r"positive externalit(?:y|ies)",
             r"merit good", r"demerit good", r"common pool", r"common access",
             r"welfare loss", r"deadweight loss", r"social cost", r"social benefit",
             r"MSC", r"MSB", r"MPC", r"MPB", r"market failure"], 2),
    ("2.9", [r"public good", r"public goods", r"non-excludable", r"non-rivalrous",
             r"free rider"], 2),
    ("2.10", [r"asymmetric information", r"adverse selection", r"moral hazard",
              r"information asymmetry"], 2),
    ("2.11", [r"monopoly", r"monopolistic competition", r"oligopoly", r"perfect competition",
              r"market power", r"abnormal profit", r"supernormal profit", r"profit maximi[sz]ation",
              r"marginal revenue", r"price discrimination", r"collusion", r"cartel",
              r"natural monopoly", r"contestable market", r"barriers to entry",
              r"econom(?:y|ies) of scale", r"diseconom(?:y|ies) of scale"], 2),
    ("2.12", [r"equity", r"equality", r"income distribution", r"distribution of income",
              r"fairness"], 1),
    ("3.1", [r"GDP", r"gross domestic product", r"GNP", r"gross national product",
             r"real GDP", r"nominal GDP", r"per capita", r"business cycle", r"recession",
             r"boom", r"trough", r"purchasing power parity", r"PPP", r"green GDP",
             r"national income"], 2),
    ("3.2", [r"aggregate demand", r"aggregate supply", r"AD/AS", r"AD and AS",
             r"Keynesian", r"short-run aggregate supply", r"long-run aggregate supply",
             r"deflationary gap", r"inflationary gap", r"output gap"], 2),
    ("3.3", [r"economic growth", r"inflation", r"deflation", r"disinflation",
             r"unemployment", r"full employment", r"CPI", r"consumer price index",
             r"weighted CPI", r"sustainable debt", r"Phillips curve", r"natural rate",
             r"macroeconomic objective"], 2),
    ("3.4", [r"inequality", r"poverty", r"Lorenz curve", r"Gini", r"progressive tax",
             r"regressive tax", r"proportional tax", r"poverty cycle", r"absolute poverty",
             r"relative poverty", r"transfer payments", r"redistribution"], 2),
    ("3.5", [r"monetary policy", r"interest rates?", r"central bank", r"money supply",
             r"money creation", r"reserve requirement", r"open market operations",
             r"quantitative easing", r"money demand", r"lender of last resort"], 2),
    ("3.6", [r"fiscal policy", r"government spending", r"government revenue", r"taxation",
             r"budget deficit", r"budget surplus", r"automatic stabiliser",
             r"automatic stabilizer", r"multiplier", r"crowding out", r"national debt",
             r"debt brake"], 2),
    ("3.7", [r"supply-side policy", r"supply-side policies", r"deregulation",
             r"privatisation", r"privatization", r"labour market reform",
             r"education and training", r"infrastructure", r"industrial policy",
             r"market-based polic"], 2),
    ("4.1", [r"international trade", r"comparative advantage", r"absolute advantage",
             r"gains from trade", r"speciali[sz]ation", r"terms of trade",
             r"trade flow", r"exports and imports"], 2),
    ("4.2", [r"tariffs?", r"quotas?", r"trade protection", r"protectionism", r"embargo",
             r"administrative barrier", r"voluntary export restraint", r"VER",
             r"import licen[cs]e"], 2),
    ("4.3", [r"infant industry", r"dumping", r"national security", r"retaliation",
             r"arguments? (?:for|against) (?:trade )?(?:protection|control)",
             r"trade control"], 2),
    ("4.4", [r"economic integration", r"free trade area", r"customs union", r"common market",
             r"monetary union", r"trade creation", r"trade diversion", r"\bEU\b",
             r"USMCA", r"trading bloc", r"single market"], 2),
    ("4.5", [r"exchange rate", r"appreciation", r"depreciation", r"devaluation",
             r"revaluation", r"fixed exchange rate", r"floating exchange rate",
             r"managed float", r"currency"], 2),
    ("4.6", [r"balance of payments", r"current account", r"capital account",
             r"financial account", r"balance of trade", r"Marshall[- ]Lerner",
             r"J[- ]curve", r"net exports", r"trade deficit", r"trade surplus"], 2),
    ("4.7", [r"sustainable development", r"sustainability", r"climate change",
             r"greenhouse gas", r"renewable", r"carbon tax", r"emissions trading",
             r"Paris Agreement", r"SDG", r"Sustainable Development Goal"], 2),
    ("4.8", [r"measuring development", r"human development index", r"\bHDI\b",
             r"GNI per capita", r"multidimensional poverty index",
             r"OECD Better Life", r"Happy Planet", r"Happiness Index"], 2),
    ("4.9", [r"barriers? to (?:economic )?(?:growth|development)", r"poverty trap",
             r"debt burden", r"corruption", r"institutional", r"colonial", r"geography",
             r"conflict", r"brain drain"], 2),
    ("4.10", [r"development strateg", r"foreign aid", r"\bFDI\b", r"foreign direct investment",
              r"microfinance", r"import substitution", r"export promotion",
              r"structural adjustment", r"fair trade", r"debt relief",
              r"market-based polic", r"aid"], 1),
])

# ------------------------------------------------------------ Business Mgmt
BM = _mk([
    ("1.1", [r"primary sector", r"secondary sector", r"tertiary sector", r"quaternary sector",
             r"business function", r"entrepreneur", r"inputs", r"outputs", r"value added",
             r"transformation process", r"business activity", r"circular business models?"], 2),
    ("1.2", [r"sole trader", r"partnership", r"private limited", r"public limited",
             r"publicly held", r"privately held", r"cooperative", r"co-operative",
             r"non-governmental organisation", r"non-governmental organization", r"\bNGO\b",
             r"social enterprise", r"business entity", r"company", r"purchase .{0,20}shares"], 1),
    ("1.3", [r"mission statement", r"vision statement", r"business objective", r"\bSMART\b",
             r"corporate social responsibility", r"\bCSR\b", r"protect the environment", r"environmental", r"triple bottom line",
             r"profit maximi[sz]ation", r"growth objective", r"aims? and objectives", r"community"], 2),
    ("1.4", [r"stakeholders?", r"shareholders?", r"pressure group", r"conflict of interest",
             r"stakeholder conflict"], 2),
    ("1.5", [r"merger", r"acquisition", r"takeover", r"take over", r"joint venture", r"strategic alliance",
             r"franchise", r"organic growth", r"external growth", r"demerger",
             r"econom(?:y|ies) of scale", r"diseconom(?:y|ies) of scale", r"grow(?:th|ing)?", r"expand", r"diversif\w*", r"theme parks?"], 1),
    ("1.6", [r"multinational compan", r"\bMNC\b", r"multinational", r"foreign direct investment",
             r"globalisation", r"globalization", r"glocalisation", r"globali[sz]ation"], 2),
    ("2.1", [r"human resource management", r"\bHRM\b", r"workforce planning", r"recruitment",
             r"selection", r"induction", r"training", r"appraisal", r"dismissal",
             r"redundancy", r"labour turnover", r"labor turnover", r"absenteeism", r"gig economy"], 2),
    ("2.2", [r"organi[sz]ational structure", r"organisation chart", r"organization chart",
             r"hierarchy", r"span of control", r"chain of command", r"delayering", r"approval",
             r"centrali[sz]ation", r"decentrali[sz]ation", r"matrix structure",
             r"flat structure", r"tall structure"], 2),
    ("2.3", [r"leadership", r"management style", r"autocratic", r"democratic", r"laissez-faire",
             r"paternalistic", r"situational leadership", r"transactional",
             r"transformational"], 2),
    ("2.4", [r"motivation", r"demotivation", r"Maslow", r"Herzberg", r"Taylor",
             r"scientific management", r"financial rewards?", r"non-financial rewards?",
             r"job rotation", r"job enrichment", r"job enlargement", r"empowerment",
             r"piece rate", r"employee share ownership", r"non-financial rewards?", r"fringe payments?", r"flexi-time"], 2),
    ("2.5", [r"organi[sz]ational culture", r"corporate culture", r"Hofstede",
             r"cultural dimensions?", r"culture"], 1),
    ("2.6", [r"communication", r"barrier to communication", r"channel of communication",
             r"feedback", r"formal communication", r"informal communication", r"grapevine"], 2),
    ("2.7", [r"employee relations", r"industrial relations", r"trade union", r"collective bargaining",
             r"industrial action", r"strike", r"works council", r"ACAS", r"arbitration",
             r"conciliation"], 2),
    ("3.1", [r"role of finance", r"finance function", r"capital expenditure",
             r"revenue expenditure", r"financial planning"], 2),
    ("3.2", [r"interest rates?", r"source of finance", r"sources of finance", r"loan capital", r"share capital",
             r"overdraft", r"trade credit", r"leasing", r"retained profit", r"debt factoring",
             r"venture capital", r"crowdfunding", r"microfinance", r"short-term finance",
             r"long-term finance"], 2),
    ("3.3", [r"fixed costs?", r"variable costs?", r"total costs?", r"average costs?", r"marginal costs?",
             r"direct costs?", r"indirect costs?", r"overhead", r"gross profit", r"net profit",
             r"costs? and revenues?", r"revenue"], 1),
    ("3.4", [r"final accounts", r"income statement", r"statement of financial position",
             r"balance sheet", r"profit and loss", r"depreciation", r"intangible asset",
             r"current asset", r"current liabilit", r"non-current liabilit",
             r"retained earnings", r"equity"], 2),
    ("3.5", [r"profitability ratio", r"liquidity ratio", r"liquidity", r"gross profit margin",
             r"net profit margin", r"\bROCE\b", r"current ratio", r"acid test",
             r"return on capital employed"], 2),
    ("3.6", [r"efficiency ratio", r"stock turnover", r"debtor days", r"creditor days",
             r"gearing ratio", r"capacity utili[sz]ation"], 2),
    ("3.7", [r"cash[- ]flow", r"cash[- ]flow forecast", r"cash inflow", r"cash outflow",
             r"net cash flow", r"closing balance", r"liquidity crisis"], 2),
    ("3.8", [r"investment appraisal", r"payback period", r"average rate of return",
             r"\bARR\b", r"net present value", r"\bNPV\b", r"discounted cash flow"], 2),
    ("3.9", [r"budget", r"budgeting", r"variance", r"adverse variance",
             r"favourable variance", r"zero budgeting", r"incremental budgeting"], 2),
    ("4.1", [r"market orientation", r"product orientation", r"market shares?", r"market size",
             r"market growth", r"niche market", r"mass market", r"unique selling point",
             r"\bUSP\b", r"branding", r"brand(?:s| identity| loyalty)?", r"differentiat\w*", r"competitive advantage", r"marketing"], 1),
    ("4.2", [r"marketing plan", r"marketing mix", r"segmentation", r"targeting",
             r"positioning", r"marketing strategy", r"4Ps", r"7Ps", r"all-inclusive"], 2),
    ("4.3", [r"sales forecast", r"sales forecasting", r"moving average", r"extrapolation",
             r"time series", r"correlation"], 2),
    ("4.4", [r"market research", r"primary research", r"secondary research", r"qualitative",
             r"quantitative", r"sampling", r"questionnaire", r"interview", r"focus group",
             r"observation", r"survey", r"quota sampling", r"random sampling",
             r"stratified", r"convenience sampling"], 2),
    ("4.5", [r"product life cycle", r"pricing strateg", r"penetration pricing",
             r"price skimming", r"cost-plus", r"promotional mix", r"distribution channel", r"advertis\w*", r"influencers?", r"pricing methods?",
             r"e-commerce", r"sponsorship", r"marketing mix", r"price", r"promotion",
             r"product", r"place"], 1),
    ("4.6", [r"international marketing", r"global marketing", r"international market",
             r"market entry", r"export", r"cultural differences"], 2),
    ("5.1", [r"operations management", r"operations function", r"productivity",
             r"efficiency", r"production process", r"value added"], 1),
    ("5.2", [r"job production", r"batch production", r"mass production", r"flow production",
             r"process production", r"customi[sz]ation", r"automation", r"\bCAD\b", r"\bCAM\b",
             r"robotics", r"machinery", r"production method", r"operations methods?", r"cradle-to-cradle"], 2),
    ("5.3", [r"lean production", r"kaizen", r"just-in-time", r"\bJIT\b", r"kanban",
             r"quality control", r"quality assurance", r"\bTQM\b", r"Six Sigma",
             r"benchmarking", r"zero defect"], 2),
    ("5.4", [r"location", r"proximity to market", r"proximity to raw material", r"cluster",
             r"footloose", r"outsourcing", r"offshoring", r"reshoring", r"distribution facilit(?:y|ies)"], 2),
    ("5.5", [r"break-even", r"break even", r"margin of safety", r"contribution",
             r"target profit"], 2),
    ("5.6", [r"production planning", r"production schedule", r"capacity planning",
             r"lead time", r"Gantt", r"critical path"], 2),
    ("5.7", [r"crisis management", r"contingency planning", r"risk management", r"crisis",
             r"contingency"], 2),
    ("5.8", [r"research and development", r"\bR&D\b", r"innovation", r"product innovation",
             r"process innovation", r"disruptive innovation", r"launch"], 2),
    ("5.9", [r"management information system", r"\bMIS\b", r"data analytics", r"big data",
             r"database", r"information system", r"cybersecurity"], 2),
])

BM_TOOLS = [
    ("TOOL.SWOT", re.compile(r"\bSWOT\b", re.I)),
    ("TOOL.STEEPLE", re.compile(r"\bSTEEPLE\b", re.I)),
    ("TOOL.ANSOFF", re.compile(r"\bAnsoff\b", re.I)),
    ("TOOL.BCG", re.compile(r"\bBCG\b|Boston Consulting Group", re.I)),
    ("TOOL.BUSINESS_PLAN", re.compile(r"business plan", re.I)),
    ("TOOL.DECISION_TREE", re.compile(r"decision tree", re.I)),
    ("TOOL.STATS", re.compile(r"standard deviation|descriptive statistics|quartile|mean, mode|median", re.I)),
    ("TOOL.CIRCULAR", re.compile(r"circular business model|circular supply|resource recovery|product life extension|sharing model|product service system", re.I)),
    ("TOOL.FORCE_FIELD", re.compile(r"force field", re.I)),
    ("TOOL.GANTT", re.compile(r"Gantt", re.I)),
    ("TOOL.HOFSTEDE", re.compile(r"Hofstede", re.I)),
    ("TOOL.PORTER", re.compile(r"Porter(?:'s)? generic|generic strateg", re.I)),
    ("TOOL.CONTRIBUTION", re.compile(r"contribution costing|absorption costing|make or buy", re.I)),
    ("TOOL.CRITICAL_PATH", re.compile(r"critical path", re.I)),
    ("TOOL.REGRESSION", re.compile(r"scatter diagram|line of best fit|simple linear regression", re.I)),
]

# ------------------------------------------------------------- Psychology old
PSY_OLD = _mk([
    ("CORE-BIO", [r"brain", r"neurotransmitter", r"neuron", r"hormones?", r"genetics?",
                  r"twin", r"evolution(?:ary)?", r"locali[sz]ation", r"lateralization", r"plasticity",
                  r"pheromones?", r"chemical messenger", r"biological"], 2),
    ("CORE-COG", [r"memory", r"schema", r"multi-store", r"cognitive", r"attention",
                  r"decision-making", r"thinking", r"model", r"bias", r"emotion",
                  r"perception", r"language"], 1),
    ("CORE-SOCIO", [r"culture", r"cultural dimensions?", r"social identity", r"conformity",
                    r"obedience", r"group", r"acculturation", r"sociocultural", r"social", r"globali[sz]ation"],
     1),
    ("RESEARCH", [r"research method", r"research methodology", r"study", r"ethical",
                  r"sampling", r"validity", r"reliability", r"credibility", r"triangulation",
                  r"experiment", r"observation", r"interview", r"case study",
                  r"qualitative", r"quantitative", r"consent", r"debrief"], 1),
    ("OPT-ABNORMAL", [r"abnormal", r"abnormality", r"disorder", r"depression", r"anxiety",
                      r"schizophrenia", r"prevalence", r"diagnosis", r"treatment", r"stigma", r"stereotyp\w*",
                      r"mental health", r"biopsychosocial"], 2),
    ("OPT-DEVELOPMENTAL", [r"development", r"attachment", r"empathy", r"theory of mind",
                           r"brain development", r"childhood", r"adolescence", r"prosocial",
                           r"cognitive development", r"social development"], 2),
    ("OPT-HEALTH", [r"health", r"well-being", r"wellbeing", r"stress", r"addiction",
                    r"health promotion", r"biopsychosocial", r"health problem"], 2),
    ("OPT-HR", [r"relationship", r"attraction", r"communication", r"co-operation",
                r"cooperation", r"competition", r"social responsibility", r"bystander",
                r"prosocial", r"groups"], 1),
])

# Psych 2027 specimen seeds: hand-tagged because there are 15 questions and
# the matrix is a proposal (see syllabus-map). Key = (paper, q_no, part).
PSY27 = {
    ("1", "1", ""): ["PSY27.CONTENT.BIO", "PSY27.CONCEPT.MEASUREMENT"],
    ("1", "2", ""): ["PSY27.CONTENT.COG", "PSY27.CONCEPT.BIAS"],
    ("1", "3", ""): ["PSY27.CONTENT.COG", "PSY27.CONTEXT.LEARNING", "PSY27.CONCEPT.MEASUREMENT"],
    ("1", "4", ""): ["PSY27.CONTENT.SOCIO", "PSY27.CONTEXT.DEVELOPMENT"],
    ("1", "5", ""): ["PSY27.CONTENT.COG", "PSY27.CONTEXT.DEVELOPMENT", "PSY27.CONCEPT.MEASUREMENT"],
    ("1", "6", ""): ["PSY27.CONTENT.BIO", "PSY27.CONTEXT.HEALTH", "PSY27.CONCEPT.PERSPECTIVE"],
    ("2", "1", ""): ["PSY27.CONTENT.RM", "PSY27.CONCEPT.MEASUREMENT"],
    ("2", "2", ""): ["PSY27.CONTENT.RM", "PSY27.CONCEPT.BIAS"],
    ("2", "3", ""): ["PSY27.CONTENT.RM", "PSY27.CONCEPT.MEASUREMENT", "PSY27.CONCEPT.PERSPECTIVE"],
    ("2", "4", ""): ["PSY27.CONTENT.RM", "PSY27.CONCEPT.MEASUREMENT"],
    ("2", "5", ""): ["PSY27.CONCEPT.BIAS", "PSY27.CONCEPT.CAUSALITY",
                     "PSY27.CONCEPT.MEASUREMENT", "PSY27.CONCEPT.RESPONSIBILITY"],
    ("3", "1", ""): ["PSY27.CONTENT.RM", "PSY27.HL.DATA", "PSY27.CONCEPT.MEASUREMENT"],
    ("3", "2", ""): ["PSY27.CONTENT.RM", "PSY27.HL.DATA", "PSY27.CONCEPT.CAUSALITY"],
    ("3", "3", ""): ["PSY27.CONTENT.RM", "PSY27.CONCEPT.MEASUREMENT"],
    ("3", "4", ""): ["PSY27.CONTENT.RM", "PSY27.HL.TECHNOLOGY", "PSY27.CONTEXT.HEALTH",
                     "PSY27.CONCEPT.RESPONSIBILITY"],
}


def _score(rules, text):
    scores = {}
    hits = {}
    for code, pats in rules:
        s = 0
        h = []
        for pat, rx, w in pats:
            if rx.search(text):
                s += w
                h.append(pat)
        if s:
            scores[code] = s
            hits[code] = h
    return scores, hits


def _pick(scores, max_n=3, min_score=2):
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    kept = [c for c, s in ranked[:max_n] if s >= min_score]
    if not kept:
        return [], "low"
    top = ranked[0][1]
    if top >= 4:
        conf = "high"
    elif top >= 2:
        conf = "med"
    else:
        conf = "low"
    return kept, conf


def tag_eco(text):
    scores, hits = _score(ECO, text)
    codes, conf = _pick(scores, max_n=3, min_score=2)
    # elastic/inelastic alone is unit 2.5 at best
    if not codes and scores:
        codes = [max(scores.items(), key=lambda kv: kv[1])[0]]
        conf = "low"
    return codes, conf


def tag_bm(text):
    scores, _ = _score(BM, text)
    codes, conf = _pick(scores, max_n=3, min_score=2)
    tools = [name for name, rx in BM_TOOLS if rx.search(text)]
    if not codes and scores:
        codes = [max(scores.items(), key=lambda kv: kv[1])[0]]
        conf = "low"
    elif not codes:
        conf = "low"
    return codes, conf, tools


def tag_psy_old(text, area=None):
    scores, _ = _score(PSY_OLD, text)
    codes, conf = _pick(scores, max_n=3, min_score=2)
    if not codes and scores:
        codes = [max(scores.items(), key=lambda kv: kv[1])[0]]
        conf = "low"
    if area:
        codes = [area] + [c for c in codes if c != area]
        conf = "high" if area in ("CORE-BIO", "CORE-COG", "CORE-SOCIO", "OPT-ABNORMAL",
                                  "OPT-DEVELOPMENTAL", "OPT-HEALTH", "OPT-HR") else conf
        codes = codes[:3]
    if not codes:
        return ["RESEARCH"] if re.search(r"research|study|method", text, re.I) else [], "low"
    return codes, conf


def tag_psy27(paper, q_no, part=""):
    codes = PSY27.get((str(paper), str(q_no), part or ""))
    if codes:
        return list(codes), "high"
    return [], "low"
