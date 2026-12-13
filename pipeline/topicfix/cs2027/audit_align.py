#!/usr/bin/env python3
"""Audit every CS record in master against the FA2027 tree.

2027 tree + lexicon built from the official CS guide (first assessment 2027,
downloaded from the local catalog mirror; syllabus formats pp.26-27 and the
understanding statements). Codes/titles:
  A1.1 Computer hardware and operation | A1.2 Data representation and computer logic
  A1.3 Operating systems and control systems | A1.4 Translation (HL only)
  A2.1 Network fundamentals | A2.2 Network architecture | A2.3 Data transmissions
  A2.4 Network security | A3.1 Database fundamentals | A3.2 Database design
  A3.3 Database programming | A3.4 Alternative databases and data warehouses (HL only)
  A4.1 Machine learning fundamentals | A4.2 Data preprocessing (HL only)
  A4.3 Machine learning approaches (HL only) | A4.4 Ethical considerations
  B1.1 Approaches to computational thinking | B2.1 Programming fundamentals
  B2.2 Data structures | B2.3 Programming constructs | B2.4 Programming algorithms
  B2.5 File processing | B3.1 Fundamentals of OOP for a single class
  B3.2 Fundamentals of OOP for multiple classes (HL only) | B4.1 Fundamentals of ADTs (HL only)

Verdict rules (deterministic; overrides dict at the end, filled after reading
marginal stem printouts):
  ALIGN   top lexicon code scores >=2, is in the old code's 2027 home set (or
          scores >=5 cross-area), is dominant (hits stem or >=half the parts),
          and is not an HL-only code on an SL record.
  PARTIAL some 2027 match but core is old-only: weak/cross-area hit, minority
          part only, or HL-only content on an SL record -> PRUNED (per spec:
          prune partial unless dominant part aligns; these by definition fail
          dominance/level tests above).
  PRUNE   no 2027 lexicon hit >=2.

Output: data/topicfix/cs2027_audit.tsv + stdout counts and marginal printouts.
Read-only on master.
"""
import json
import re
import collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MASTER = ROOT / "data/master/questions.jsonl"
OUT = ROOT / "data/topicfix/cs2027_audit.tsv"

TITLES_2027 = {
    "A1.1": "Computer hardware and operation",
    "A1.2": "Data representation and computer logic",
    "A1.3": "Operating systems and control systems",
    "A1.4": "Translation",
    "A2.1": "Network fundamentals",
    "A2.2": "Network architecture",
    "A2.3": "Data transmissions",
    "A2.4": "Network security",
    "A3.1": "Database fundamentals",
    "A3.2": "Database design",
    "A3.3": "Database programming",
    "A3.4": "Alternative databases and data warehouses",
    "A4.1": "Machine learning fundamentals",
    "A4.2": "Data preprocessing",
    "A4.3": "Machine learning approaches",
    "A4.4": "Ethical considerations",
    "B1.1": "Approaches to computational thinking",
    "B2.1": "Programming fundamentals",
    "B2.2": "Data structures",
    "B2.3": "Programming constructs",
    "B2.4": "Programming algorithms",
    "B2.5": "File processing",
    "B3.1": "Fundamentals of OOP for a single class",
    "B3.2": "Fundamentals of OOP for multiple classes",
    "B4.1": "Fundamentals of ADTs",
}
HL_ONLY = {"A1.4", "A3.4", "A4.2", "A4.3", "B3.2", "B4.1"}

def rx(p):
    return re.compile(p, re.I)

# phrase -> weight; distinctive guide-understanding phrasing weight 2, generic 1
LEX = {
 "A1.1": [(rx(r"\bcpu\b|\bgpu\b|fetch.{0,15}decode|pipelin|multi-core|primary memory|\bram\b|\brom\b|cache memory|secondary (memory|storage)|solid-state|\bssd\b|hard disk|lossy|lossless|\bcompression\b|cloud computing|\bsaas\b|\bpaas\b|\biaas\b|control unit|arithmetic logic|registers?\b|parallel processing|graphics processing|render.{0,20}graphics|single processor"), 2),
          (rx(r"\bmemory\b|processor|hardware|storage device|usb|optical storage|magnetic storage"), 1)],
 "A1.2": [(rx(r"logic gates?|truth tables?|binary|two'?s complement|hexadecimal|\bboolean\b|data representation|represent(ing|ed) (data|text|image|sound|numbers?)|different colou?rs can be represented|colou?r representation"), 2),
          (rx(r"\bbit\b|\bbyte\b|\bxor\b|\bnor\b|\bnand\b"), 2),
          (rx(r"pixel|sampling|logic (gate|circuit)"), 1)],
 "A1.3": [(rx(r"operating system|scheduling|round robin|polling|interrupt handling|multitasking|resource allocation|control system|feedback loop|kernel|virtual memory|paging|memory management"), 2),
          (rx(r"sensors?\b|actuators?\b"), 2),
          (rx(r"\bos\b|process scheduling|memory management"), 1)],
 "A1.4": [(rx(r"interpreter|compiler|translation process|translate.{0,20}(code|program|source)|machine code|bytecode"), 2)],
 "A2.1": [(rx(r"network (devices?|protocols?|infrastructure)|hubs?\b|switches\b|routers?\b|tcp/ip|transport (layer|protocol)|application (layer|protocol)|\blan\b|\bwan\b|bandwidth|latency|computer network|protocols? are used|personal area network|characteristics of (a|the)"), 2),
          (rx(r"\bnetwork\b|protocol"), 1)],
 "A2.2": [(rx(r"topolog|star topology|bus topology|ring topology|mesh topology|client[- ]server|peer[- ]to[- ]peer|peer-2-peer|\bp2p\b|network models?|segmentation|subnet|define the term (client|server)\b|functions performed by the server"), 2)],
 "A2.3": [(rx(r"ip address|ipv4|ipv6|packet switching|packet|\bpackets\b|routing|twisted pair|fibre|fiber|coaxial|transmission media|static routing|dynamic routing"), 2),
          (rx(r"transmission|data transfer|network traffic"), 1)],
 "A2.4": [(rx(r"firewall|encryption|decryption|digital certificate|public key|private key|cipher|virtual private network|\bvpn\b"), 2),
          (rx(r"network security|malware|phishing|vulnerabilit|authentication|unauthori[sz]ed access"), 1)],
 "A3.1": [(rx(r"relational database|flat[- ]file|file[- ]based|database management system|\bdbms\b|benefits and limitations of.*database|database.*(features|benefits)"), 2),
          (rx(r"\bdatabase\b"), 1)],
 "A3.2": [(rx(r"\bschema\b|\berd\b|entity[- ]relationship|primary key|foreign key|normal form|normali[sz]|3nf|denormali|entity\b|attributes?\b|update anomalies|anomalies|redundan|data dictionary|relationships? (within|between) (databases?|tables?)|database administrator"), 2)],
 "A3.3": [(rx(r"\bsql\b|structured query|select .{0,40}from|join|ddl\b|\bdml\b|aggregate functions?|database views?|transactions? (maintain|integrity|commit)|acid\b|database transaction|durability"), 2),
          (rx(r"\bquery\b|queries|update data|insert into"), 1)],
 "A3.4": [(rx(r"nosql|data warehouse|olap|data mining|distributed databases?|non-relational|object-oriented database"), 2)],
 "A4.1": [(rx(r"machine learning|supervi[sz]ed learning|unsupervi[sz]ed learning|reinforcement learning|artificial intelligence|\bai\b.*(learn|model|system)"), 2)],
 "A4.2": [(rx(r"data cleaning|data preprocessing|feature selection|dimensionality reduction|preprocessing"), 2)],
 "A4.3": [(rx(r"hyperparameter|clustering|association rule|genetic algorithm|convolutional|multi-layer|linear regression.{0,30}(predict|machine)|classification techniques?|reinforcement learning agent|model selection"), 2),
          (rx(r"neural networks?|artificial neural|pattern recognition"), 2)],
 "A4.4": [(rx(r"ethical (implications|considerations|aspects).{0,40}(machine learning|artificial intelligence|\bai\b)|bias in (ai|machine learning)|ethics.{0,30}data"), 2)],
 "B1.1": [(rx(r"computational thinking|decomposition|pattern recognition|problem specification|flowchart|trace.{0,20}algorithm"), 2),
          (rx(r"\babstraction\b"), 2),
          (rx(r"logical thinking|algorithm design|pseudocode"), 1)],
 "B2.1": [(rx(r"local variables?|global variables?|variable scope|substrings?|exception handling|exceptions?\b|debugging|debug\b|trace table|distinguish between a variable and a constant|variables? and constants?"), 2),
          (rx(r"\bvariables?\b|string manipulation"), 1)],
 "B2.2": [(rx(r"\barray|two-dimensional array|\blist\b|stack|lifo|queue|fifo|static data structures?|dynamic data structures?"), 2)],
 "B2.3": [(rx(r"selection structures?|looping structures?|iteration|while loop|for loop|conditional (statements?|structures?)|\bif\b.*\bthen\b|modular|sub[- ]?routines?|sub[- ]?procedures?|sub[- ]?programs?|functions? and procedures?"), 2),
          (rx(r"sequence of instructions|loop\b|repetitive|repeat until"), 1)],
 "B2.4": [(rx(r"big o|linear search|binary search|bubble sort|selection sort|recursi|algorithm efficiency|time complexity|sorting algorithms?|search algorithms?"), 2),
          (rx(r"sort(ing|ed)?\b|search(ing)?\b"), 1)],
 "B2.5": [(rx(r"file processing|read(ing)? (from|a|the) file|write(to)? (a|the|into).*file|file handling|open(ing)? (a|the) file|\bcsv\b.*file|file operations?"), 2)],
 "B3.1": [(rx(r"encapsulation|information hiding|data[- ]hiding|instantiat|constructor|class diagram|objects? (of|from) (a )?class|\bclass\b.*\b(object|method|attribute)|method signature|public class|private (string|int|bool|double)|\bstatic\b.{0,30}(variable|method|modifier|declaring)|keyword this\b|create an instance"), 2),
          (rx(r"\bclass(es)?\b|\bobjects?\b|\bmethod(s)?\b|static (and|vs) non-static"), 1)],
 "B3.2": [(rx(r"inheritance|polymorphism|method overriding|abstraction in oop|composition|aggregation|design patterns?|superclass|subclass"), 2)],
 "B4.1": [(rx(r"abstract data type|\badt\b|linked list|binary search tree|\bbst\b|singly linked|doubly linked|circular linked"), 2),
          (rx(r"binary tree|inorder|preorder|postorder|traversal"), 2),
          (rx(r"\bsets?\b.{0,20}(adt|data structure)"), 1)],
}

# old code -> plausible 2027 homes (prior; lexicon can override at high score)
HOMES = {
 "1.1": set(), "1.2": {"B1.1"},
 "2.1": {"A1.1", "A1.2", "A1.3"}, "3.1": {"A2.1", "A2.2", "A2.3", "A2.4", "A1.1"},
 "4.1": {"B1.1", "B2.3"}, "4.2": {"B1.1", "B2.3", "B2.4", "B2.1"}, "4.3": {"B2.1", "B2.3", "B2.2", "A1.2"},
 "5.1": {"B2.2", "B4.1", "B2.4", "B2.3"}, "6.1": {"A1.3", "A1.1"}, "7.1": {"A1.3"},
 "A.1": {"A3.1", "A3.2"}, "A.2": {"A3.1", "A3.2", "A3.3"}, "A.3": {"A3.3", "A3.1", "A3.2"}, "A.4": {"A3.4"},
 "B.1": {"A4.3"}, "B.2": set(), "B.3": set(), "B.4": {"A4.1", "A4.3"},
 "C.1": set(), "C.2": set(), "C.3": {"A2.2"}, "C.4": set(), "C.5": set(), "C.6": {"A4.1"},
 "D.1": {"B3.1"}, "D.2": {"B3.1", "B3.2"}, "D.3": {"B3.1", "B2.1", "B2.4"},
 "D.4": {"B3.2", "B3.1", "B4.1", "B2.2", "B2.4"},
}

# filled after reading marginal stem/part printouts (deterministic, documented):
# id -> (verdict, [codes], confidence, basis)
OVERRIDES = {
    # parts read individually (see audit run marginal printouts)
    "PESTLE-CS-21M.1.HL.TZ0.16": ("ALIGN", ["B2.2", "B4.1"], "med",
        "parts: queue-vs-stack choice dominant (B2.2), linked-list queue impl + stack recursion (B4.1/B2.4); old 3.1 was a keyword guess"),
    "PESTLE-CS-21N.1.SL.TZ0.11": ("ALIGN", ["B2.3"], "med",
        "parts: construct pseudocode sub-program with age-band selection + distance calc (B2.3 constructs)"),
    "PESTLE-CS-18N.1.HL.TZ0.10": ("ALIGN", ["A2.4", "A1.3"], "med",
        "parts: 3 security-measure parts (A2.4) + sensors/transducers/processor for pipeline control system (A1.3, HL)"),
    "PESTLE-CS-18M.2.HL.TZ0.9": ("ALIGN", ["A4.3"], "med",
        "parts: cluster analysis + genetic algorithms appropriateness (A4.3.4/A4.3.7)"),
    "PESTLE-CS-17N.2.HL.TZ0.4": ("ALIGN", ["A3.4", "A4.3"], "med",
        "parts: OO vs relational DB, spatial DB, segmentation, ETL (A3.4) + association/deviation/predictive mining techniques (A4.3)"),
    "PESTLE-CS-19N.2.HL.TZ0.4": ("ALIGN", ["A3.4", "A4.3"], "med",
        "parts: relational vs OO, warehouse characteristics/loading (A3.4) + link analysis/deviation detection/data mining (A4.3)"),
    "PESTLE-CS-18M.2.HL.TZ0.4": ("ALIGN", ["A3.4"], "med",
        "stem: A.4 data-analytics/segmentation for targeted marketing (A3.4 alternative DB/data mining); HL"),
    "PESTLE-CS-20N.1.SL.TZ0.2": ("ALIGN", ["A2.2"], "med",
        "parts: define client/server + server functions (A2.2 network architecture/models)"),
    "PESTLE-CS-20N.2.HL.TZ0.8": ("ALIGN", ["A4.3"], "med",
        "stem: genetic algorithms for NPC behaviour = A4.3.7 (lexicon tie had picked A4.1)"),
    "PESTLE-CS-20N.2.SL.TZ0.9": ("PARTIAL", [], "med",
        "parts read: surface/deep/dark web, anonymity, WWW founders = old C.4 web-science essay; P2P mention incidental in stem only"),
    "PESTLE-CS-20N.1.SL.TZ0.8": ("PARTIAL", [], "med",
        "parts read: usability factors, display difficulties, data-sharing ethics = old 1.1/1.2 core; only OS multi-user part touches 2027"),
}

def phrases_hit(code, text):
    hits = []
    for pat, w in LEX[code]:
        if pat.search(text):
            hits.append(w)
    return hits

def score_code(code, text):
    return sum(phrases_hit(code, text))

def audit(r):
    text = re.sub(r"\s+", " ", (r.get("stem_text") or "") + " " +
                  " ".join(p.get("text", "") for p in r.get("parts") or []))
    parts = [re.sub(r"\s+", " ", p.get("text", "")) for p in r.get("parts") or []]
    old = list(r.get("topic_codes") or [])
    homes = set().union(*[HOMES.get(c, set()) for c in old]) if old else set()
    scores = {c: score_code(c, text) for c in TITLES_2027}
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], 0 if kv[0] in homes else 1, kv[0]))
    top, top_s = ranked[0]
    second, sec_s = ranked[1]
    is_hl = str(r.get("course") or "").upper().startswith("H")
    def hits_any(code_list, t):
        return any(pat.search(t) for c in code_list for pat, w in LEX[c])
    def dominant(code):
        stem_hit = hits_any([code], re.sub(r"\s+", " ", r.get("stem_text") or ""))
        if stem_hit:
            return True
        if not parts:
            return False
        ph = sum(1 for p in parts if hits_any([code], p))
        if ph >= (len(parts) + 1) // 2:
            return True
        # record-level dominance: >=half the parts hit ANY home code
        if homes:
            ph_any = sum(1 for p in parts if hits_any(sorted(homes), p))
            return ph_any >= (len(parts) + 1) // 2
        return False
    if top_s < 2:
        return ("PRUNE", [], "high" if top_s == 0 else "med",
                f"no2027lexicon(top={top}:{top_s});old={','.join(old)}")
    if not is_hl and top in HL_ONLY:
        sl_ranked = [(c, s) for c, s in ranked if c not in HL_ONLY]
        bsl, bsl_s = sl_ranked[0]
        if bsl_s >= 3 and bsl in homes and dominant(bsl):
            return ("ALIGN", [bsl], "med",
                    f"SL record, SL-home dominant {bsl}:{bsl_s} over HL {top}:{top_s}")
        return ("PARTIAL", [], "med",
                f"HL-only2027 {top}:{top_s} on SL record;old={','.join(old)}")
    if top not in homes and top_s < 5:
        return ("PARTIAL", [], "med",
                f"cross-area weak hit {top}:{top_s} (homes={sorted(homes)});old={','.join(old)}")
    if old and "7.1" in old and not is_hl:
        return ("PARTIAL", [], "med", "control systems HL-only understandings on SL record;old=7.1")
    if not dominant(top):
        return ("PARTIAL", [], "med",
                f"minority-part hit {top}:{top_s};old={','.join(old)}")
    codes = [top]
    if sec_s >= 3 and sec_s >= 0.6 * top_s and (second in homes or sec_s >= 5):
        codes.append(second)
    conf = "high" if (top_s >= 6 and top_s - sec_s >= 3) else ("med" if top_s >= 3 else "low")
    return ("ALIGN", codes, conf,
            f"lexicon {top}:{top_s} (2nd {second}:{sec_s});homes={sorted(homes)}")

def main():
    recs = [json.loads(l) for l in MASTER.read_text().splitlines() if l.strip()]
    cs = [r for r in recs if r["subject"] == "Computer Science"]
    rows = []
    marginal = []
    for r in cs:
        verdict, codes, conf, basis = audit(r)
        if r["id"] in OVERRIDES:
            verdict, codes, conf, obasis = OVERRIDES[r["id"]]
            basis = f"OVERRIDE:{obasis}"
        rows.append((r, verdict, codes, conf, basis))
        scores_top = max((score_code(c, re.sub(r"\s+", " ", (r.get("stem_text") or "") + " " +
                         " ".join(p.get("text", "") for p in r.get("parts") or [])))
                          for c in TITLES_2027), default=0)
        if verdict == "PARTIAL" or (verdict == "ALIGN" and conf == "low") or \
           (verdict == "PRUNE" and scores_top >= 1):
            marginal.append((r, verdict, codes, conf, basis))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as f:
        f.write("id\told_code\tverdict\tnew_code2027\tconfidence\tbasis\n")
        for r, verdict, codes, conf, basis in rows:
            f.write("\t".join([r["id"], ",".join(r.get("topic_codes") or []), verdict,
                               ",".join(codes), conf, basis]) + "\n")
    vc = collections.Counter(v for _, v, _, _, _ in rows)
    print(f"verdicts: {dict(vc)}  total={len(rows)}")
    print("confidence by verdict:")
    for v in ("ALIGN", "PARTIAL", "PRUNE"):
        print(f"  {v}: {dict(collections.Counter(c for _, vv, _, c, _ in rows if vv == v))}")
    print("\nkept/pruned per old code (record counts, multi-code records counted per code):")
    per_old = collections.defaultdict(collections.Counter)
    for r, verdict, codes, conf, basis in rows:
        for oc in r.get("topic_codes") or []:
            per_old[oc][verdict] += 1
    for oc in sorted(per_old):
        print(f"  {oc}: {dict(per_old[oc])}")
    print("\nnew-code distribution (ALIGN):")
    nc = collections.Counter(c for _, v, codes, _, _ in rows if v == "ALIGN" for c in codes)
    for c, n in sorted(nc.items()):
        print(f"  {c} {TITLES_2027[c]}: {n}")
    print(f"\n--- marginal cases ({len(marginal)}) ---")
    for r, verdict, codes, conf, basis in marginal:
        txt = re.sub(r"\s+", " ", (r.get("stem_text") or "") + " || " +
                     " ".join(p.get("text", "") for p in r.get("parts") or []))
        print(f"{r['id']} [{r.get('course')} P{r.get('paper')}] old={r.get('topic_codes')} "
              f"-> {verdict} {codes} [{conf}] {basis}\n  {txt[:300]}")

if __name__ == "__main__":
    main()
