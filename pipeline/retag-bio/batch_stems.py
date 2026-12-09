#!/usr/bin/env python3
"""LLM re-tag lane (Biology): snapshot, batch stems, build corrections.

Modes:
  snapshot   copy data/mapping/sciences/questions.jsonl -> snapshot_questions.jsonl
             (no overwrite unless --force; fixes-lane purges must not affect judged set)
  emit       filter English-medium Biology from snapshot, write batches/*.txt + manifest.json
             German exclusion: actual paper language detected per paper_file from stem+parts
             text (German function words/umlauts vs English). NOTE: the '[German]' paper_url
             marker alone is unreliable in this snapshot (58 marker-but-English records,
             57 German-medium records without the marker); see excluded_german_ids.txt
             and marker_mismatch.txt. Counts printed by emit are actual-language counts.
  pending    list batches not fully covered by decisions/batch-*.jsonl
  build      validate decisions/*.jsonl vs snapshot, write
             data/mapping/sciences/bio_topic_corrections.jsonl
             rows = {id, old_codes, new_codes, confidence, rationale} only for changes/fills,
             plus explicit diagram-dependent undecidables (new_codes=[], rationale 'diagram-dependent...')

Decisions (written by the judging LLM, one file per batch, resumable):
  pipeline/retag-bio/decisions/batch-NNN.jsonl, one JSON object per record in batch:
  {"id": ..., "new_codes": [...], "confidence": "high|med|low", "rationale": "<=15 words, '' if unchanged-ok"}
Rules enforced in build:
  - P1A MCQ: 0 or 1 code. P1B/P2: <=4 codes (extended P2 may span 4 part-topics).
  - HL-only codes {A2.3,A3.2,B3.3,C2.1,D2.2} never on SL records.
  - codes subset of the Biology tree; confidence in {high,med,low}; rationale <=15 words.
"""
import argparse, hashlib, json, pathlib, shutil, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "data/mapping/sciences/questions.jsonl"
OUT_CORRECTIONS = ROOT / "data/mapping/sciences/bio_topic_corrections.jsonl"
HERE = pathlib.Path(__file__).resolve().parent
SNAP = HERE / "snapshot_questions.jsonl"
BATCHDIR = HERE / "batches"
DECDIR = HERE / "decisions"
HL_ONLY = {"A2.3", "A3.2", "B3.3", "C2.1", "D2.2"}
TREE = {
 "A1.1":"Water (properties of water, hydrogen bonding in water, solvent, latent/specific heat)",
 "A1.2":"Nucleic acids (DNA/RNA structure, nucleotides, base pairing)",
 "A2.1":"Origins of cells/life (first cells, endosymbiosis origin, Miller-Urey)",
 "A2.2":"Cell structure (ultrastructure, prokaryote/eukaryote structure, electron micrographs)",
 "A2.3":"Viruses†HL (structure, lytic/lysogenic, retrovirus)",
 "A3.1":"Diversity (biodiversity measurement, species richness, sampling)",
 "A3.2":"Classification†HL (taxonomy, binomial, cladograms, phylogeny)",
 "A4.1":"Evolution (speciation, fossil record, common ancestry)",
 "A4.2":"Conservation (endangered species, habitat protection, reintroduction)",
 "B1.1":"Carbohydrates & lipids (structure, saturated/unsaturated, polysaccharides)",
 "B1.2":"Proteins (amino acids, levels of structure, fibres/globular, collagen)",
 "B2.1":"Membranes (fluid mosaic, transport across membrane, permeability)",
 "B2.2":"Organelles (functions of organelles/lysosome/Golgi etc)",
 "B2.3":"Cell specialisation (specialised cells and their adaptations)",
 "B3.1":"Gas exchange (lungs/alveoli/ventilation; leaf gas exchange surfaces)",
 "B3.2":"Transport (heart/blood vessels; xylem/phloem/transpiration stream)",
 "B3.3":"Muscle†HL (sarcomere, sliding filament, skeletal muscle contraction)",
 "B4.1":"Adaptations (organism adaptations to environment/habitat)",
 "B4.2":"Niches (niche, fundamental/realised niche)",
 "C1.1":"Enzymes (active site, inhibition, factors affecting enzyme action)",
 "C1.2":"Cellular respiration (glycolysis, Krebs, oxidative phosphorylation, anaerobic)",
 "C1.3":"Photosynthesis (light reactions, Calvin cycle, limiting factors)",
 "C2.1":"Cell signalling†HL (hormone signalling, receptors, second messengers, G proteins)",
 "C2.2":"Neural signalling (neurons, action potential, synapse)",
 "C3.1":"Body systems (digestive system, absorption in gut)",
 "C3.2":"Defence (immune system, pathogens, antibodies/phagocytes)",
 "C4.1":"Populations (population growth, carrying capacity, limiting factors)",
 "C4.2":"Energy & matter (trophic levels, food chains/webs, C/N cycles, eutrophication)",
 "D1.1":"DNA replication (fork, polymerases, semiconservative)",
 "D1.2":"Protein synthesis (transcription, translation, genetic code)",
 "D1.3":"Mutation & gene editing (point/frameshift mutation, CRISPR)",
 "D2.1":"Cell division (mitosis, meiosis, cell cycle)",
 "D2.2":"Gene expression†HL (regulation, operons, epigenetics, transcription factors)",
 "D2.3":"Water potential (psi, plasmolysis, turgor in plant cells)",
 "D3.1":"Reproduction (gametes, fertilisation, menstrual cycle, pollination)",
 "D3.2":"Inheritance (crosses, Punnett, genotype/phenotype ratios, codominance)",
 "D3.3":"Homeostasis (thermoregulation, blood glucose, osmoregulation, negative feedback)",
 "D4.1":"Natural selection (selection pressure, fitness, antibiotic resistance)",
 "D4.2":"Stability (succession, climax, ecosystem stability)",
 "D4.3":"Climate change (impacts of climate change on ecosystems/species)",
}
PAPER_ORDER = {"1A": 0, "1B": 1, "2": 2}
BATCH_SIZES = {"1A": 40, "1B": 8, "2": 8}

def load_snapshot():
    rows = [json.loads(l) for l in SNAP.open() if l.strip()]
    return rows

def url_marker_german(r):
    s = r.get("source") or {}
    return "[German]" in str(s.get("paper_url", "")) or "[German]" in str(s.get("paper_file", ""))

_GER_WORDS = [" und ", " der ", " die ", " das ", " ist ", " sind ", " welche", " mit ", " von ",
              " einem ", " einer ", " durch ", " werden ", " können ", " nicht ", " für ", " über "]
_ENG_WORDS = [" the ", " which ", " what ", " and ", " are ", " with ", " from ", " through "]

def _lang_scores(text):
    t = " " + (text or "").lower() + " "
    ger = sum(t.count(w) for w in _GER_WORDS) + 3 * sum(t.count(c) for c in "äöüß")
    eng = sum(t.count(w) for w in _ENG_WORDS)
    return ger, eng

def german_paper_files(rows):
    """paper_files whose stem+parts text is German-medium (decisive margins in snapshot)."""
    groups = {}
    for r in rows:
        if r.get("subject") == "Biology":
            groups.setdefault((r.get("source") or {}).get("paper_file", ""), []).append(r)
    out = set()
    for pf, rs in groups.items():
        ger = eng = 0
        for r in rs:
            txt = (r.get("stem_text") or "") + " " + " ".join(p.get("text") or "" for p in (r.get("parts") or []))
            g, e = _lang_scores(txt); ger += g; eng += e
        if ger > eng and ger >= 20:
            out.add(pf)
    return out

def english_bio(rows):
    ger_files = german_paper_files(rows)
    bio = [(i, r) for i, r in enumerate(rows) if r.get("subject") == "Biology"]
    def is_german(r): return (r.get("source") or {}).get("paper_file", "") in ger_files
    eng = [(i, r) for i, r in bio if not is_german(r)]
    ger = [(i, r) for i, r in bio if is_german(r)]
    eng.sort(key=lambda t: (PAPER_ORDER.get(t[1].get("paper"), 9), t[0]))
    return eng, ger

def render_tree():
    return "\n".join(f"  {k} {v}" for k, v in TREE.items())

def render_record(n, r):
    lines = [f"### {n} {r['id']}  course={r.get('course')} paper={r.get('paper')} marks={r.get('total_marks')} old={r.get('topic_codes')} conf={r.get('topic_confidence')} flags={r.get('review_flags')} assets={len(r.get('assets') or [])}"]
    stem = (r.get("stem_text") or "").strip()
    lines.append("STEM: " + (stem if stem else "(empty stem)"))
    parts = r.get("parts") or []
    if parts:
        lines.append("PARTS:")
        for p in parts:
            lines.append(f"  ({p.get('label')}) [{p.get('marks')} mk] {(p.get('text') or '').strip()}")
    ms = r.get("markscheme") or {}
    msp = ms.get("parts") or {}
    if r.get("paper") == "1A" and msp.get("answer"):
        lines.append(f"CORRECT_OPTION: {msp.get('answer')}")
    return "\n".join(lines)

def cmd_snapshot(args):
    if SNAP.exists() and not args.force:
        print(f"snapshot exists, kept: {SNAP} ({SNAP.stat().st_size} bytes)"); return
    HERE.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SRC, SNAP)
    h = hashlib.md5(SNAP.read_bytes()).hexdigest()
    print(f"snapshot written {SNAP} md5={h} bytes={SNAP.stat().st_size}")

def cmd_emit(args):
    rows = load_snapshot()
    eng, ger = english_bio(rows)
    BATCHDIR.mkdir(parents=True, exist_ok=True)
    for f in BATCHDIR.glob("batch-*.txt"): f.unlink()
    (HERE / "excluded_german_ids.txt").write_text("\n".join(r["id"] for _, r in ger) + "\n")
    mism = [f"{r['id']}\tmarker={url_marker_german(r)}\tactual_german=True" for _, r in ger if not url_marker_german(r)]
    mism += [f"{r['id']}\tmarker=True\tactual_german=False" for _, r in eng if url_marker_german(r)]
    (HERE / "marker_mismatch.txt").write_text("\n".join(mism) + "\n")
    print(f"marker_mismatch: german-unmarked={sum(1 for _, r in ger if not url_marker_german(r))} english-marked={sum(1 for _, r in eng if url_marker_german(r))} url-marker-total={sum(1 for _, r in eng+ger if url_marker_german(r))}")
    batches, cur, cur_paper = [], [], None
    def flush():
        if cur: batches.append(list(cur))
    for idx, r in eng:
        p = r.get("paper")
        if cur and (p != cur_paper or len(cur) >= BATCH_SIZES.get(p, 40)):
            flush(); cur.clear()
        cur_paper = p; cur.append(r)
    flush()
    manifest = {"n_english_bio": len(eng), "n_german_excluded": len(ger), "batches": []}
    for bi, b in enumerate(batches, 1):
        fn = BATCHDIR / f"batch-{bi:03d}.txt"
        head = (f"BATCH {bi} paper={b[0].get('paper')} n={len(b)}  ids={[r['id'] for r in b]}\n"
                f"TREE (judge from stem/parts/options only; HL-only † invalid on SL):\n{render_tree()}\n"
                f"DISTINCTIONS: A4.1 speciation/fossils/common-ancestry vs D4.1 selection-pressure/fitness data; "
                f"B4.1 organism adaptation vs D4.1 selection acting; B3.1 alveoli/lungs vs B4.1; "
                f"A1.2 nucleic-acid structure vs D1.1 replication vs D1.2 transcription/translation vs D1.3 mutation; "
                f"A2.2 ultrastructure vs B2.2 organelle function vs B2.3 specialised cells; "
                f"B2.1 membrane transport vs D2.3 water potential/plasmolysis/turgor; "
                f"C2.1 hormone signalling pathway (HL) vs D3.3 homeostatic regulation loop; "
                f"C2.2 neuron/synapse vs B3.3 muscle contraction. "
                f"Diagram-only undecidable -> new_codes=[] confidence=low rationale='diagram-dependent'.\n---\n")
        fn.write_text(head + "\n\n".join(render_record(i + 1, r) for i, r in enumerate(b)) + "\n")
        manifest["batches"].append({"batch": bi, "file": f"batches/batch-{bi:03d}.txt", "paper": b[0].get("paper"), "n": len(b), "ids": [r["id"] for r in b]})
    (HERE / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(f"english_bio={len(eng)} german_excluded={len(ger)} batches={len(batches)}")
    for b in manifest["batches"]: print(f"  batch-{b['batch']:03d} paper={b['paper']} n={b['n']} {b['ids'][0]} .. {b['ids'][-1]}")

def read_decisions():
    dec = {}
    if DECDIR.exists():
        for f in sorted(DECDIR.glob("batch-*.jsonl")):
            for line in f.open():
                if line.strip():
                    d = json.loads(line); dec[d["id"]] = d
    return dec

def cmd_pending(args):
    manifest = json.loads((HERE / "manifest.json").read_text())
    dec = read_decisions()
    eng_ids = {i for b in manifest["batches"] for i in b["ids"]}
    done_dec = sum(1 for i in eng_ids if i in dec)
    print(f"decisions {done_dec}/{len(eng_ids)}")
    for b in manifest["batches"]:
        miss = [i for i in b["ids"] if i not in dec]
        if miss: print(f"batch-{b['batch']:03d} paper={b['paper']} missing={len(miss)}/{b['n']} first={miss[0]}")

def cmd_build(args):
    rows = load_snapshot()
    eng, ger = english_bio(rows)
    by_id = {r["id"]: r for _, r in eng}
    dec = read_decisions()
    errors, missing = [], []
    for rid, r in by_id.items():
        if rid not in dec: missing.append(rid); continue
        d = dec[rid]; nc = d.get("new_codes") or []
        if d.get("confidence") not in ("high", "med", "low"): errors.append(f"{rid} bad confidence {d.get('confidence')}")
        if any(c not in TREE for c in nc): errors.append(f"{rid} code not in tree {nc}")
        if r.get("paper") == "1A" and len(nc) > 1: errors.append(f"{rid} MCQ multi-code {nc}")
        if len(nc) > 4: errors.append(f"{rid} >4 codes {nc}")
        if r.get("course") == "SL" and set(nc) & HL_ONLY: errors.append(f"{rid} HL-only on SL {nc}")
        if len((d.get("rationale") or "").split()) > 15: errors.append(f"{rid} rationale >15w")
        # MCQ must not be [] unless diagram-dependent or HL-only-on-SL with no SL equivalent
        rat = d.get("rationale") or ""
        if r.get("paper") == "1A" and not nc and not (rat.startswith("diagram-dependent") or rat.startswith("HL-only")):
            errors.append(f"{rid} MCQ empty new_codes without diagram-dependent/HL-only rationale")
    unknown = [i for i in dec if i not in by_id]
    if unknown: errors.append(f"decisions for non-english-bio ids: {unknown[:5]}... n={len(unknown)}")
    if missing and not args.allow_partial:
        errors.append(f"missing decisions n={len(missing)} e.g. {missing[:5]}")
    corr = []
    for _, r in eng:
        d = dec.get(r["id"])
        if not d: continue
        old = r.get("topic_codes") or []; new = d.get("new_codes") or []
        diag = (d.get("rationale") or "").startswith("diagram-dependent")
        if new != old or diag:
            corr.append({"id": r["id"], "old_codes": old, "new_codes": new,
                         "confidence": d.get("confidence"), "rationale": d.get("rationale") or ""})
    if errors:
        print("BUILD ERRORS:"); [print(" -", e) for e in errors]; sys.exit(1)
    OUT_CORRECTIONS.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CORRECTIONS.open("w") as f:
        for c in corr: f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"built {OUT_CORRECTIONS} corrections={len(corr)} decisions={len(dec)} missing={len(missing)}")

def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("snapshot"); p.add_argument("--force", action="store_true"); p.set_defaults(f=cmd_snapshot)
    p = sub.add_parser("emit"); p.set_defaults(f=cmd_emit)
    p = sub.add_parser("pending"); p.set_defaults(f=cmd_pending)
    p = sub.add_parser("build"); p.add_argument("--allow-partial", action="store_true"); p.set_defaults(f=cmd_build)
    a = ap.parse_args(); a.f(a)

if __name__ == "__main__": main()
