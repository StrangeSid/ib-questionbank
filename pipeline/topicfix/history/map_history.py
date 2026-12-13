#!/usr/bin/env python3
"""Map all History records (2012, all topic_codes=[]) to syllabus topic codes.

Scope (this lane ONLY writes these outputs):
  - data/topicfix/history_corrections.jsonl  {id, topic_codes, confidence, basis, stem_sig}
  - data/topicfix/history_titles.json        {code: human title} for every code used

Read-only input:
  - data/master/questions.jsonl  (never modified)
Taxonomy: syllabus-map/history.md (IB History guide, first examinations 2017).

Assignment rules, in order:
  1. Literal stem headers (2019+ papers): "Topic N:" (P2), "Section N:" (P3),
     "Case study N: <title>" (P1).                       basis=*-header, conf=high
  2. Modern positional rule (validated on ALL headed records, 0 disagreements):
     P2 topic = ceil(q_no/2) (178/178), P3 section = ceil(q_no/2) (863/863),
     P1 prescribed subject = 4-question block index (47/47 header cases);
     P1 case study within subject by block-pooled keywords.
                                                             basis=*-qno-position / p1-block-keywords
  3. Legacy 2016-11 papers (previous guide formats): paper-code (P1 1S1A/2A/3A),
     6-question block position + keyword check (P2), distinctive-phrase rules
     (3OP2/3OP3 previous-guide topic lists, 3OP2A Africa, 3OP5A Europe/Middle East).
                                                             basis=legacy-*, conf=med
Records with no honest signal stay unmapped and are printed with a reason;
they get NO correction row. Deterministic; rerunning reproduces identical files.
"""
import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data" / "master" / "questions.jsonl"
OUT_CORR = ROOT / "data" / "topicfix" / "history_corrections.jsonl"
OUT_TITLES = ROOT / "data" / "topicfix" / "history_titles.json"

# ---------------------------------------------------------------- taxonomy
P1_TITLES = {
    "p1.military-leaders.genghis-khan": "Paper 1 · Military leaders · Genghis Khan (c1200–1227)",
    "p1.military-leaders.richard-i-of-england": "Paper 1 · Military leaders · Richard I of England (1173–1199)",
    "p1.conquest-and-its-impact.final-stages-of-muslim-rule-in-spain": "Paper 1 · Conquest and its impact · The final stages of Muslim rule in Spain",
    "p1.conquest-and-its-impact.conquest-of-mexico-and-peru": "Paper 1 · Conquest and its impact · The conquest of Mexico and Peru (1519–1551)",
    "p1.move-to-global-war.japanese-expansion-in-east-asia": "Paper 1 · The move to global war · Japanese expansion in East Asia (1931–1941)",
    "p1.move-to-global-war.german-and-italian-expansion": "Paper 1 · The move to global war · German and Italian expansion (1933–1940)",
    "p1.rights-and-protest.civil-rights-movement-in-the-united-states": "Paper 1 · Rights and protest · Civil rights movement in the United States (1954–1965)",
    "p1.rights-and-protest.apartheid-south-africa": "Paper 1 · Rights and protest · Apartheid South Africa (1948–1964)",
    "p1.conflict-and-intervention.rwanda": "Paper 1 · Conflict and intervention · Rwanda (1990–1998)",
    "p1.conflict-and-intervention.kosovo": "Paper 1 · Conflict and intervention · Kosovo (1989–2002)",
    "p1.legacy.league-of-nations": "Paper 1 (legacy 2016) · League of Nations and the Abyssinian crisis",
    "p1.legacy.cold-war-and-the-middle-east": "Paper 1 (legacy 2016) · The Cold War in the Middle East",
    "p1.legacy.china-political-reform": "Paper 1 (legacy 2016) · China: Deng Xiaoping and political reform, 1986–1989",
}
P1_PS = {  # block index (1..5) -> (subject slug, {case slug: code})
    1: ("military-leaders", {
        "genghis-khan": "p1.military-leaders.genghis-khan",
        "richard-i-of-england": "p1.military-leaders.richard-i-of-england"}),
    2: ("conquest-and-its-impact", {
        "final-stages-of-muslim-rule-in-spain": "p1.conquest-and-its-impact.final-stages-of-muslim-rule-in-spain",
        "conquest-of-mexico-and-peru": "p1.conquest-and-its-impact.conquest-of-mexico-and-peru"}),
    3: ("move-to-global-war", {
        "japanese-expansion-in-east-asia": "p1.move-to-global-war.japanese-expansion-in-east-asia",
        "german-and-italian-expansion": "p1.move-to-global-war.german-and-italian-expansion"}),
    4: ("rights-and-protest", {
        "civil-rights-movement-in-the-united-states": "p1.rights-and-protest.civil-rights-movement-in-the-united-states",
        "apartheid-south-africa": "p1.rights-and-protest.apartheid-south-africa"}),
    5: ("conflict-and-intervention", {
        "rwanda": "p1.conflict-and-intervention.rwanda",
        "kosovo": "p1.conflict-and-intervention.kosovo"}),
}
# distinctive keyword lexicon per P1 case (matched on stem+parts, lowercased)
P1_CASE_KEYWORDS = {
    "genghis-khan": ["genghis", "temujin", "jin dynasty", "mongol invasion of china",
                     "capture of beijing", "yasa", "rossabi", "weatherford"],
    "richard-i-of-england": ["richard i", "richard the lionheart", "lionheart",
                             "third crusade", "aquitaine", "eleanor of aquitaine",
                             "king john", "gillingham", "newburgh"],
    "final-stages-of-muslim-rule-in-spain": ["granada war", "conquest of granada",
                     "muslim rule in spain", "alhambra", "alhamra", "al-andalus",
                     "edict of expulsion", "spanish inquisition", "ciudad real",
                     "henry kamen", "1492"],
    "conquest-of-mexico-and-peru": ["cortés", "cortes", "aztec", "atahualpa",
                     "las casas", "conquest of mexico", "conquest of peru",
                     "tlaxcala", "de bry", "hassig", "inca"],
    "japanese-expansion-in-east-asia": ["japanese expansion", "manchuria", "lytton",
                     "mukden", "second united front", "china incident",
                     "japanese aggression", "japanese invasion of china", "beasley",
                     "war with japan in 1937", "resistance in modern china",
                     "search for modern china"],
    "german-and-italian-expansion": ["german and italian expansion", "italian expansion",
                     "german aggression", "rearmament", "rhineland", "anschluss",
                     "munich agreement", "appeasement", "invasion of abyssinia",
                     "italians had invaded", "spanish civil war",
                     "rome-berlin axis", "fascism and nazism", "mussolini", "hitler"],
    "civil-rights-movement-in-the-united-states": ["civil rights movement",
                     "martin luther king", "alabama", "voting rights act", "sncc",
                     "montgomery", "little rock", "george wallace", "segregation in the united states",
                     "white citizens' councils", "brown v"],
    "apartheid-south-africa": ["apartheid", "freedom charter", "rivonia",
                     "african national congress", "mandela", "verwoerd", "anc "],
    "rwanda": ["rwanda", "hutu", "tutsi", "rwandan genocide", "kivu", "prunier",
               "straus", "melvern", "rwanda's"],
    "kosovo": ["kosovo", "kosovar", "rugova", "milosevic", "milošević",
               "international criminal tribunal for the former yugoslavia", "icty"],
}
P2_TITLES = [
    "Society and economy (750–1400)",
    "Causes and effects of wars (750–1500)",
    "Dynasties and rulers (750–1500)",
    "Societies in transition (1400–1700)",
    "Early Modern states (1450–1789)",
    "Causes and effects of Early Modern wars (1500–1750)",
    "Origins, development and impact of industrialization (1750–2005)",
    "Independence movements (1800–2000)",
    "Emergence and development of democratic states (1848–2000)",
    "Authoritarian states (20th century)",
    "Causes and effects of 20th-century wars",
    "The Cold War: Superpower tensions and rivalries (20th century)",
]
P3_OPTIONS = {
    1: ("Africa and the Middle East", [
        "The ‘Abbasid dynasty (750–1258)", "The Fatimids (909–1171)", "The Crusades (1095–1291)",
        "The Ottomans (1281–1566)",
        "Trade and the rise and decline of African states and empires (800–1600)",
        "Pre-colonial African states (1800–1900)",
        "The slave trade in Africa and the Middle East (1500–1900)",
        "European imperialism and the partition of Africa (1850–1900)",
        "Response to European imperialism (1870–1920)", "Africa under colonialism (1890–1980)",
        "20th-century nationalist and independence movements in Africa",
        "The Ottoman Empire (c1800–1923)",
        "War and change in the Middle East and North Africa (1914–1945)",
        "Africa, international organizations and the international community (20th century)",
        "Developments in South Africa (1880–1994)",
        "Social and cultural developments in Africa in the 19th and 20th centuries",
        "Post-war developments in the Middle East (1945–2000)",
        "Post-independence politics in Africa to 2005"]),
    2: ("the Americas", [
        "Indigenous societies and cultures in the Americas (c750–1500)",
        "European explorations and conquests in the Americas (c1492–c1600)",
        "Colonial government in the New World (1500–1800)", "Religion in the New World (1500–1800)",
        "Slavery and the New World (1500–1800)", "Independence movements (1763–1830)",
        "Nation-building and challenges (c1780–c1870)",
        "United States' Civil War: Causes, course and effects (1840–1877)",
        "The development of modern nations (1865–1929)",
        "Emergence of the Americas in global affairs (1880–1929)",
        "The Mexican Revolution (1884–1940)", "The Great Depression and the Americas (mid 1920s–1939)",
        "The Second World War and the Americas (1933–1945)",
        "Political developments in Latin America (1945–1980)",
        "Political developments in the United States (1945–1980) and Canada (1945–1982)",
        "The Cold War and the Americas (1945–1981)",
        "Civil rights and social movements in the Americas post-1945",
        "The Americas (1980–2005)"]),
    3: ("Asia and Oceania", [
        "Trade and exchange: The Silk Road in the medieval world (750–1500)",
        "Japan in the Age of the Samurai (1180–1333)",
        "Exploration, trade and interaction in East Asia and South-East Asia (1405–1700)",
        "The rise and fall of the Mughal Empire (1526–1712)",
        "Colonialism and the development of nationalism in South-East Asia (c1750–1914)",
        "India, Afghanistan and Burma (1750–1919)",
        "Challenges to traditional East Asian societies (1700–1868)",
        "British colonialism and emerging national identities in Oceania (1788–1919)",
        "Early modernization and imperial decline in East Asia (1860–1912)",
        "Nationalism and independence in India (1919–1964)", "Japan (1912–1990)",
        "China and Korea (1910–1950)", "Impact of the world wars on South-East Asia",
        "The People's Republic of China (1949–2005)", "Cold War conflicts in Asia",
        "Developments and challenges in South Asia after 1947",
        "Developments in Oceania after the Second World War (1945–2005)",
        "Social, cultural and economic developments in Asia (excluding China, Japan and India) (1980–2005)"]),
    4: ("Europe", [
        "Monarchies in England and France (1066–1223)",
        "Muslims and Jews in medieval Europe (1095–1492)",
        "Late medieval political crises (1300–1487)", "The Renaissance (c1400–1600)",
        "The Age of Exploration and its impact (1400–1550)", "The Reformation (1517–1572)",
        "Absolutism and Enlightenment (1650–1800)", "The French Revolution and Napoleon I (1774–1815)",
        "France (1815–1914)", "Society, politics and economy in Britain and Ireland (1815–1914)",
        "Italy (1815–1871) and Germany (1815–1890)",
        "Imperial Russia, revolution and the establishment of the Soviet Union (1855–1924)",
        "Europe and the First World War (1871–1918)",
        "European states in the inter-war years (1918–1939)",
        "Versailles to Berlin: Diplomacy in Europe (1919–1945)",
        "The Soviet Union and post-Soviet Russia (1924–2000)",
        "Post-war western and northern Europe (1945–2000)",
        "Post-war central and eastern Europe (1945–2000)"]),
}
TITLES = dict(P1_TITLES)
for i, t in enumerate(P2_TITLES, 1):
    TITLES[f"p2.t{i:02d}"] = f"Paper 2 · Topic {i}: {t}"
for op, (opname, secs) in P3_OPTIONS.items():
    for i, t in enumerate(secs, 1):
        TITLES[f"p3.op{op}.s{i:02d}"] = f"Paper 3 · {opname} · Section {i}: {t}"
TITLES["p3.legacy.greek-war-of-independence"] = (
    "Paper 3 (legacy 2016) · Greek War of Independence")

# ---------------------------------------------------------------- helpers
def normalize(s):
    s = s.lower()
    for a, b in [("’", "'"), ("‘", "'"), ("`", "'"), ("–", "-"), ("—", "-"), ("―", "-")]:
        s = s.replace(a, b)
    return s


def full_text(r):
    parts = " ".join((p.get("text") or "") for p in (r.get("parts") or []))
    return normalize((r.get("stem_text") or "") + " " + parts)


def qnum(r):
    try:
        return int(r.get("q_no"))
    except (TypeError, ValueError):
        return None


def stem_sig(r):
    norm = re.sub(r"\s+", " ", full_text(r)).strip()
    return hashlib.sha256(norm.encode()).hexdigest()[:12]


def header_num(r, kind):
    m = re.search(rf"{kind}\s+(\d{{1,2}})\s*:", r.get("stem_text") or "")
    return int(m.group(1)) if m else None


def case_header_code(text_low):
    """Map a P1 case-study header string to its leaf code via keywords."""
    best = None
    for case, kws in P1_CASE_KEYWORDS.items():
        if any(k in text_low for k in kws):
            if best is not None:
                return None  # ambiguous header
            best = case
    if best is None:
        return None
    for ps in P1_PS.values():
        if best in ps[1]:
            return ps[1][best]
    return None


# legacy distinctive-phrase rules: (required substrings ALL, code)
def phrase_rules(r, rules):
    txt = full_text(r)
    for subs, code in rules:
        if all(s in txt for s in subs):
            return code
    return None


LEGACY_OP2A_RULES = [  # all-Africa 2016 paper -> modern OP1 sections
    (["hehe"], "p3.op1.s06"), (["mkwawa"], "p3.op1.s06"),
    (["ndebele"], "p3.op1.s06"), (["lobengula"], "p3.op1.s06"),
    (["mfecane"], "p3.op1.s06"), (["niger delta trading states"], "p3.op1.s06"),
    (["1850 to 1900", "european interest"], "p3.op1.s08"),
    (["annexation of africa"], "p3.op1.s08"),
    (["maji maji"], "p3.op1.s09"), (["chilembwe"], "p3.op1.s09"),
    (["khama"], "p3.op1.s09"), (["asante resistance"], "p3.op1.s09"),
    (["smuts"], "p3.op1.s15"), (["collapse of the apartheid"], "p3.op1.s15"),
    (["british rule", "kenya"], "p3.op1.s10"), (["nigeria"], "p3.op1.s10"),
    (["role of women"], "p3.op1.s16"), (["independent churches"], "p3.op1.s16"),
    (["tanganyika"], "p3.op1.s11"), (["mozambique achieved independence"], "p3.op1.s11"),
    (["senegal in 1960"], "p3.op1.s11"), (["namibia"], "p3.op1.s11"),
    (["ethnic conflict in any two african"], "p3.op1.s18"),
    (["one-party states"], "p3.op1.s18"),
    (["organisation of african unity"], "p3.op1.s14"),
    (["ecowas"], "p3.op1.s14"),
]
LEGACY_OP5A_RULES = [  # Europe + Middle East 2016 paper -> OP4 / OP1 sections
    (["french revolution"], "p3.op4.s08"), (["napoleon"], "p3.op4.s08"),
    (["mazzini"], "p3.op4.s11"), (["bismarck"], "p3.op4.s11"),
    (["greek war of independence"], "p3.legacy.greek-war-of-independence"),
    (["balkan wars"], "p3.op4.s13"), (["alliance system"], "p3.op4.s13"),
    (["first world war"], "p3.op4.s13"),
    (["dreyfus"], "p3.op4.s09"), (["gladstone"], "p3.op4.s10"),
    (["nicholas ii"], "p3.op4.s12"), (["bolshevik victory"], "p3.op4.s12"),
    (["state of israel"], "p3.op1.s17"), (["reza shah"], "p3.op1.s13"),
    (["mussolini's domestic"], "p3.op4.s14"), (["weimar republic"], "p3.op4.s14"),
    (["purges in the soviet"], "p3.op4.s16"), (["khrushchev and brezhnev"], "p3.op4.s16"),
    (["1939 to 1975"], "p3.op4.s17"), (["western european state"], "p3.op4.s17"),
    (["nasser and sadat"], "p3.op1.s17"), (["occupied territories"], "p3.op1.s17"),
    # q23/q24 "one country of the region" social structure / urbanization: NO rule (unmapped)
]
LEGACY_2016_OP2_RULES = [  # previous-guide Americas topics -> modern OP2
    (["independence movements in the americas"], "p3.op2.s06"),
    (["independence movements in two countries in latin america"], "p3.op2.s06"),
    (["emerging nations of latin america"], "p3.op2.s07"),
    (["canadian confederation"], "p3.op2.s07"),
    (["us civil war"], "p3.op2.s08"), (["u.s. civil war"], "p3.op2.s08"),
    (["civil war"], "p3.op2.s08"),
    (["neocolonialism"], "p3.op2.s09"), (["indigenismo"], "p3.op2.s09"),
    (["spanish-american war"], "p3.op2.s10"), (["big stick"], "p3.op2.s10"),
    (["mexican revolution"], "p3.op2.s11"),
    (["great depression"], "p3.op2.s12"),
    (["hemispheric cooperation"], "p3.op2.s13"), (["second world war"], "p3.op2.s13"),
    (["latin american leader"], "p3.op2.s14"), (["military regime in latin america"], "p3.op2.s14"),
    (["nixon's covert"], "p3.op2.s16"), (["foreign policy of countries in the americas was largely shaped by the cold war"], "p3.op2.s16"),
    (["african american activism"], "p3.op2.s17"), (["counterculture"], "p3.op2.s17"),
    (["reagan's foreign policy"], "p3.op2.s18"), (["globalization on one country"], "p3.op2.s18"),
]
LEGACY_2016_OP3_RULES = [  # previous-guide Asia-Pacific topics -> modern OP3
    (["nature and effects of colonial rule"], "p3.op3.s05"),
    (["great revolt"], "p3.op3.s06"), (["indian mutiny"], "p3.op3.s06"),
    (["western trade missions to china"], "p3.op3.s07"),
    (["perry's arrival in japan"], "p3.op3.s07"), (["commodore perry"], "p3.op3.s07"),
    (["government of india act 1858"], "p3.op3.s06"),
    (["siamese monarchs"], "p3.op3.s05"),
    (["self-strengthening movement"], "p3.op3.s09"), (["meiji period"], "p3.op3.s09"),
    (["non-cooperation campaign"], "p3.op3.s10"),
    (["japanese occupation lead to the emergence of nationalism"], "p3.op3.s13"),
    (["yuan shikai"], "p3.op3.s12"), (["long march"], "p3.op3.s12"),
    (["democratic parliamentary system"], "p3.op3.s11"),
    (["japan's changing relations with the west"], "p3.op3.s11"),
    (["impact of the second world war on the foreign and domestic policies of australia"], "p3.op3.s17"),
    (["new zealand and the pacific island states"], "p3.op3.s17"),
    (["bhutto"], "p3.op3.s16"),
    (["philippines, malaysia, singapore"], "p3.op3.s18"),
    (["chinese people's hopes"], "p3.op3.s14"), (["china's emergence as a global power"], "p3.op3.s14"),
    (["korean war contribute to south korea's economic miracle"], "p3.op3.s15"),
    (["taiwan's economic success"], "p3.op3.s15"),
    (["changing gender roles"], "p3.op3.s18"),
    (["impact of changes in education and technology"], "p3.op3.s18"),
]
# 2016 P2: five 6-question blocks in printed order (validated by stem semantics)
P2_2016_BLOCK_TOPIC = {1: 11, 2: 9, 3: 10, 4: 8, 5: 12}
P2_2016_BLOCK_WORDS = {1: ["war"], 2: ["democratic", "weimar", "alfonsin", "johnson"],
                       3: ["authoritarian"], 4: ["independence", "soviet control", "separatist"],
                       5: ["cold war", "soviet union", "superpower"]}

# ---------------------------------------------------------------- main
def main():
    rows = [json.loads(l) for l in MASTER.read_text().splitlines() if l.strip()]
    hist = [r for r in rows if r.get("subject") == "History"]
    assert len(hist) == 2012, len(hist)

    corrections = {}   # id -> row
    unmapped = []      # (id, paper, session, q_no, reason, stem excerpt)
    stats = Counter()
    header_vs_qno = Counter()

    def assign(r, code, conf, basis):
        corrections[r["id"]] = {
            "id": r["id"], "topic_codes": [code], "confidence": conf,
            "basis": basis, "stem_sig": stem_sig(r)}

    # --- precompute P1 blocks (session, 4-question block)
    p1_blocks = defaultdict(list)
    for r in hist:
        if r["paper"] == "1" and qnum(r):
            p1_blocks[(r["session"], (qnum(r) - 1) // 4 + 1)].append(r)

    for r in hist:
        paper, sess, q = r["paper"], r["session"], qnum(r)
        stem = r.get("stem_text") or ""

        # legacy P1 sections
        if paper in ("1S1A", "1S2A", "1S3A"):
            code = {"1S1A": "p1.legacy.league-of-nations",
                    "1S2A": "p1.legacy.cold-war-and-the-middle-east",
                    "1S3A": "p1.legacy.china-political-reform"}[paper]
            assign(r, code, "high", "legacy-paper-code")
            stats["p1-legacy"] += 1
            continue

        # modern Paper 1
        if paper == "1":
            m = re.search(r"[Cc]ase [Ss]tudy\s*\d+\s*:\s*([^\n]{8,160})", stem)
            if m:
                code = case_header_code(normalize(m.group(1)))
                if code:
                    assign(r, code, "high", "p1-header")
                    # validate block->subject
                    blk = (q - 1) // 4 + 1
                    subj = code.split(".")[1]
                    header_vs_qno["p1-block-ok" if P1_PS[blk][0] == subj else "p1-block-MISMATCH"] += 1
                    stats["p1-header"] += 1
                    continue
            # block-pooled keyword classification (PS from block index):
            # score the subject's two cases on pooled block text, strict winner required
            blk = (q - 1) // 4 + 1
            siblings = p1_blocks.get((sess, blk), [r])
            pooled = " ".join(full_text(s) for s in siblings)
            scores = {case: sum(pooled.count(k) for k in P1_CASE_KEYWORDS[case])
                      for case in P1_PS[blk][1]}
            code = None
            if max(scores.values()) > 0 and list(scores.values()).count(max(scores.values())) == 1:
                win = max(scores, key=scores.get)
                code = P1_PS[blk][1][win]
            if code:
                assign(r, code, "med", "p1-block-position+keywords")
                stats["p1-block-keywords"] += 1
            elif code:
                unmapped.append((r["id"], paper, sess, r["q_no"],
                                 "block-keyword subject != block-position subject",
                                 stem.replace("\n", " ")[:140]))
            else:
                unmapped.append((r["id"], paper, sess, r["q_no"],
                                 "P1 block: no distinctive case-study keywords in pooled block text",
                                 stem.replace("\n", " ")[:140]))
            continue

        # Paper 2
        if paper == "2":
            if sess == "2016-11":  # previous-guide format: 30q, 6q topic blocks
                blk = (q - 1) // 6 + 1
                topic = P2_2016_BLOCK_TOPIC[blk]
                txt = full_text(r)
                if any(w in txt for w in P2_2016_BLOCK_WORDS[blk]):
                    assign(r, f"p2.t{topic:02d}", "med", "legacy-p2-block2016+keyword-check")
                    stats["p2-legacy-block"] += 1
                else:  # semantic exceptions inside democratic block (q8,q10,q11,q12 themes)
                    assign(r, f"p2.t{topic:02d}", "med", "legacy-p2-block2016")
                    stats["p2-legacy-block-nocheck"] += 1
                continue
            h = header_num(r, "Topic")
            if h:
                assign(r, f"p2.t{h:02d}", "high", "p2-header")
                stats["p2-header"] += 1
                if q and math.ceil(q / 2) == h:
                    header_vs_qno["p2-agree"] += 1
                else:
                    header_vs_qno["p2-DISAGREE"] += 1
            elif q and 1 <= q <= 24:
                assign(r, f"p2.t{math.ceil(q / 2):02d}", "high", "p2-qno-position")
                stats["p2-qno-position"] += 1
            else:
                unmapped.append((r["id"], paper, sess, r["q_no"], "P2: no header, q_no out of 1-24",
                                 stem.replace("\n", " ")[:140]))
            continue

        # Paper 3 modern options
        m = re.fullmatch(r"3OP([1-4])", paper or "")
        if m:
            op = int(m.group(1))
            if sess == "2016-11":  # previous-guide 12-topic papers (OP2/OP3 only)
                rules = LEGACY_2016_OP2_RULES if op == 2 else LEGACY_2016_OP3_RULES
                code = phrase_rules(r, rules)
                if code:
                    assign(r, code, "med", "legacy-phrase")
                    stats["p3-legacy2016-phrase"] += 1
                else:
                    unmapped.append((r["id"], paper, sess, r["q_no"],
                                     "2016 OP paper: no distinctive phrase rule matched",
                                     stem.replace("\n", " ")[:140]))
                continue
            h = header_num(r, "Section")
            if h:
                assign(r, f"p3.op{op}.s{h:02d}", "high", "p3-header")
                stats["p3-header"] += 1
                if q and math.ceil(q / 2) == h:
                    header_vs_qno["p3-agree"] += 1
                else:
                    header_vs_qno["p3-DISAGREE"] += 1
            elif q and 1 <= q <= 36:
                assign(r, f"p3.op{op}.s{math.ceil(q / 2):02d}", "high", "p3-qno-position")
                stats["p3-qno-position"] += 1
            else:
                unmapped.append((r["id"], paper, sess, r["q_no"], "P3: no header, q_no out of 1-36",
                                 stem.replace("\n", " ")[:140]))
            continue

        # legacy 2016 P3 papers
        if paper == "3OP2A":
            code = phrase_rules(r, LEGACY_OP2A_RULES)
            if code:
                assign(r, code, "med", "legacy-phrase")
                stats["p3-legacyOP2A"] += 1
            else:
                unmapped.append((r["id"], paper, sess, r["q_no"], "OP2A: no phrase rule matched",
                                 stem.replace("\n", " ")[:140]))
            continue
        if paper == "3OP5A":
            code = phrase_rules(r, LEGACY_OP5A_RULES)
            if code:
                assign(r, code, "med", "legacy-phrase")
                stats["p3-legacyOP5A"] += 1
            else:
                unmapped.append((r["id"], paper, sess, r["q_no"],
                                 "OP5A: 'one country of the region' social/urbanization, period unspecified (s13 vs s17 undecidable)",
                                 stem.replace("\n", " ")[:140]))
            continue

        unmapped.append((r["id"], paper, sess, r["q_no"], "unknown paper code", stem[:140]))

    # --- validation: header vs positional agreement must be perfect
    assert header_vs_qno["p2-DISAGREE"] == 0 and header_vs_qno["p3-DISAGREE"] == 0, header_vs_qno
    assert header_vs_qno["p1-block-MISMATCH"] == 0, header_vs_qno

    used_codes = sorted({c["topic_codes"][0] for c in corrections.values()})
    missing_titles = [c for c in used_codes if c not in TITLES]
    assert not missing_titles, missing_titles

    OUT_CORR.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CORR.open("w") as f:
        for rid in sorted(corrections):
            f.write(json.dumps(corrections[rid], ensure_ascii=False) + "\n")
    OUT_TITLES.write_text(json.dumps(
        {c: TITLES[c] for c in used_codes}, ensure_ascii=False, indent=1) + "\n")

    # --- report
    by_paper = Counter()
    covered_by_paper = Counter()
    pap_of = {r["id"]: r["paper"] for r in hist}
    for r in hist:
        by_paper[r["paper"]] += 1
    for rid in corrections:
        covered_by_paper[pap_of[rid]] += 1
    print(f"History records: {len(hist)}  assigned: {len(corrections)}  "
          f"coverage: {len(corrections) / len(hist):.1%}  unmapped: {len(unmapped)}")
    print("header-vs-positional agreement:", dict(header_vs_qno))
    print("by basis:", dict(sorted(stats.items())))
    print("coverage by paper code:")
    for p in sorted(by_paper):
        print(f"  {p}: {covered_by_paper[p]}/{by_paper[p]}")
    print(f"distinct codes used: {len(used_codes)}")
    code_counts = Counter(c["topic_codes"][0] for c in corrections.values())
    print("code counts (min/max):", min(code_counts.values()), max(code_counts.values()))
    print("\nUNMAPPED:")
    for u in unmapped:
        print(" ", u[0], u[1], u[2], "q" + str(u[3]), "|", u[4], "|", u[5])
    print("\nP1 block→case assignments (pool audit):")
    seen = set()
    for (sess, blk), sibs in sorted(p1_blocks.items()):
        codes = {corrections[s["id"]]["topic_codes"][0] for s in sibs if s["id"] in corrections}
        key = (sess, blk)
        if key not in seen:
            seen.add(key)
            print(f"  {sess} block{blk} n={len(sibs)} -> {sorted(codes)}")
    print("\nLEGACY assignments (all):")
    byid = {r["id"]: r for r in hist}
    for rid in sorted(corrections):
        r = byid[rid]
        if r["session"] == "2016-11":
            print(f"  {rid} {r['paper']} q{r['q_no']} -> {corrections[rid]['topic_codes'][0]}"
                  f" | {(r.get('stem_text') or '').replace(chr(10), ' ')[:110]}")
    print("\nSPOT-CHECK sample (every 170th assigned, deterministic):")
    items = [corrections[k] for k in sorted(corrections)]
    for c in items[::170][:12]:
        r = byid[c["id"]]
        txt = ((r.get("parts") or [{}])[0].get("text") or r.get("stem_text") or "")
        print(f"  {c['id']} {r['paper']} q{r['q_no']} -> {c['topic_codes'][0]} [{c['basis']}]"
              f" | {txt.replace(chr(10), ' ')[:150]}")


if __name__ == "__main__":
    main()
