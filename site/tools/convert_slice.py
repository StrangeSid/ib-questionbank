#!/usr/bin/env python3
"""Convert a bounded slice of REAL mapped records (data/mapping/*/questions.jsonl,
schema: pipeline/SCHEMA.md) into the site's UI data chunks.

Outputs (in ../data/):
  economics.json, maths-aa.json, maths-ai.json   per-subject chunks
  manifest.json                                  chunk index for fetch()
  sample-fallback.js                             same payload as window.QB_DATA,
                                                 so file:// preview works offline

Selection (documented, deterministic): file order (most recent first per SCHEMA),
records with a usable stem, >=2 labelled parts, and a markscheme covering >=1 part.
Economics: first 30 usable. Maths AA: first 12 usable. Maths AI: first 8 usable
(20 maths total). No invented questions are generated.

When the dedupe/master build lands, point this script (or its successor) at the
master records and raise the caps / emit one chunk per subject-set; the UI shape
below is the contract.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # site/
MAPPING = ROOT.parent / "data" / "mapping"              # ib-questionbank/data/mapping
OUT = ROOT / "data"

# shared paragraph-aware cleaner (pipeline/structured_text.py; build-time only)
_PIPELINE = Path(__file__).resolve().parent.parent.parent / "pipeline"
if str(_PIPELINE) not in sys.path:
    sys.path.insert(0, str(_PIPELINE))
import structured_text as st  # noqa: E402

MONTHS = {1: "January", 2: "February", 3: "March", 4: "April", 5: "May", 6: "June",
          7: "July", 8: "August", 9: "September", 10: "October", 11: "November", 12: "December"}

TYPE_LABEL = {
    "mcq": "MCQ", "short": "Short answer", "structured": "Structured",
    "extended": "Extended response", "data_response": "Data response",
    "essay": "Essay", "case": "Case study", "reading": "Reading comprehension",
    "unseen": "Unseen text analysis",
}

AO_NAMES = {
    "economics": {"AO1": "AO1 Knowledge & understanding", "AO2": "AO2 Application",
                  "AO3": "AO3 Analysis", "AO4": "AO4 Evaluation"},
    "maths": {"AO1": "AO1 Knowledge", "AO2": "AO2 Application",
              "AO3": "AO3 Analysis & evaluation"},
}

ECO_TITLES = {
    "1.1": "What is economics", "1.2": "How economists approach the world",
    "2.1": "Demand", "2.2": "Supply", "2.3": "Competitive equilibrium",
    "2.4": "Critique of maximising", "2.5": "Elasticity",
    "2.7": "Price controls, taxes & subsidies", "2.8": "Welfare loss",
    "2.11": "Profit, marginal & average revenue/cost",
    "2.12": "The market's inability to achieve equity",
    "3.1": "Measuring economic activity", "3.2": "AD/AS variations",
    "3.3": "Macroeconomic objectives", "3.4": "Inequality & poverty",
    "3.5": "Monetary policy", "3.6": "Fiscal policy", "3.7": "Supply-side policies",
    "4.1": "Benefits of trade", "4.2": "Trade protection",
    "4.3": "Arguments re trade control", "4.4": "Economic integration",
    "4.5": "Exchange rates", "4.6": "Balance of payments",
    "4.7": "Sustainable development", "4.8": "Measuring development",
    "4.9": "Barriers to growth & development", "4.10": "Growth & development strategies",
}
ECO_HL_ONLY = {"2.4", "2.10", "2.11", "2.12"}

MATHS_UNIT_TITLES = {
    "1": "Number & algebra", "2": "Functions", "3": "Geometry & trigonometry",
    "4": "Statistics & probability", "5": "Calculus",
}


def clean(text):
    if not text:
        return ""
    text = re.sub(r"[\uf000-\uf8ff]", "", str(text))          # private-use glyphs from PDF extraction
    text = re.sub(r"(\.\s*){4,}", "… ", text)                  # dotted leaders in stems
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_preserve(text):
    """CS: keep line breaks and leading indentation (code/pseudocode in master
    is already structured; clean() flattened it to one-line prose)."""
    return st.clean_structured(text, preserve_indent=True) if text else ""


def clean_structured(text):
    """Prose/case-study cleaner: collapse horizontal whitespace per line but
    keep paragraph breaks (\\n\\n), headings, lists, tables and single line
    breaks; still strips PDF PUA glyphs, control chars and dotted leaders."""
    return st.clean_structured(text) if text else ""


def remap_diff(v, total_marks):
    v = (v or "").strip().lower()
    table = {"easy": "core", "core": "core", "medium": "hard", "hard": "hard",
             "stretch": "enrichment", "enrichment": "enrichment"}
    if v in table:
        return table[v]
    return "core" if (total_marks or 0) <= 3 else "hard"


def norm_label(raw, idx):
    raw = (raw or "").strip()
    if not raw:
        return "(%s)" % "abcdefghij"[idx]
    m = re.match(r"^([a-z])(\([ivx]+\))?$", raw)
    if m:
        return "(%s)%s" % (m.group(1), m.group(2) or "")
    return raw if raw.startswith("(") else "(%s)" % raw


def paper_parts(rec):
    """(paper_digit, paper_label, prov) from a record's session/tz/paper/q_no."""
    raw = str(rec.get("paper") or "")
    digit = re.sub(r"\D", "", raw)
    m = re.match(r"P?(\d)([AB])?", raw.strip(), re.I)
    suffix = (m.group(2) or "") if m else ""
    label = "P%s%s" % (digit, suffix) if digit else ""
    sess = rec.get("session") or ""
    bits = []
    mm = re.match(r"(\d{4})-(\d{2})", sess)
    if mm:
        bits.append("%s %s" % (MONTHS.get(int(mm.group(2)), mm.group(2)), mm.group(1)))
    elif sess:
        bits.append(sess)
    if rec.get("tz"):
        bits.append(str(rec["tz"]))
    if digit:
        bits.append("Paper %s%s" % (digit, suffix))
    if rec.get("q_no"):
        bits.append("Q%s" % rec["q_no"])
    return digit, label, " · ".join(bits)


def convert(rec, subject_id, family):
    digit, plabel, prov = paper_parts(rec)
    ms_parts = {}
    ms = rec.get("markscheme") or {}
    if isinstance(ms, dict):
        ms_parts = ms.get("parts") or {}
    ms_by_norm = {}
    for k, v in ms_parts.items():
        ms_by_norm[str(k).strip().lower()] = v

    is_cs = (subject_id == "cs")
    txt_clean = clean_preserve if is_cs else clean_structured
    parts = []
    ao_codes = []
    for i, p in enumerate(rec.get("parts") or []):
        text = txt_clean(p.get("text"))
        if not text:
            continue
        label = norm_label(p.get("label"), i)
        raw_label = str(p.get("label") or "").strip()
        scheme_raw = ms_by_norm.get(raw_label.lower())
        if scheme_raw is None and raw_label:
            # try without parentheses, e.g. ms key "a(i)" vs part "a(i)" already matched;
            # fall back to positional markscheme entry
            keys = list(ms_parts.keys())
            scheme_raw = ms.get("parts", {}).get(keys[i]) if i < len(keys) and len(keys) == len(rec.get("parts") or []) else None
        elif scheme_raw is None and len(rec.get("parts") or []) == 1 and len(ms_parts) == 1:
            scheme_raw = next(iter(ms_parts.values()))
        scheme = []
        if scheme_raw:
            for line in str(scheme_raw).split("\n"):
                line = clean(line)
                if line:
                    scheme.append(line)
            scheme = scheme[:12]
        marks = p.get("marks")
        parts.append([label, text, marks if isinstance(marks, int) else None, scheme])
        ag = p.get("ao_guess")
        if ag and str(ag) not in ao_codes:
            ao_codes.append(str(ag))

    if family == "economics":
        qtype = {"1": "essay", "2": "data_response", "3": "extended"}.get(digit, "structured")
    else:
        qtype = "extended" if digit == "3" else "structured"

    topics = [str(t) for t in (rec.get("topic_codes") or []) if str(t).strip()]
    primary = topics[0] if topics else "—"
    ao_names = AO_NAMES.get(family, AO_NAMES["maths"])
    ao = [ao_names[c] for c in sorted(ao_codes) if c in ao_names]

    total = rec.get("total_marks")
    if not isinstance(total, int):
        known = [pt[2] for pt in parts if isinstance(pt[2], int)]
        total = sum(known) if known else None

    return {
        "id": rec.get("id"),
        "subject": subject_id,
        "topic": primary,
        "topicCodes": topics,
        "level": rec.get("course") or "",
        "era": rec.get("era") or "",
        "prov": prov,
        "session": rec.get("session") or "",
        "tz": rec.get("tz") or "",
        "paper": digit,
        "paperLabel": plabel,
        "qNo": str(rec.get("q_no") or ""),
        "type": qtype,
        "typeLabel": TYPE_LABEL[qtype],
        "ao": ao,
        "difficulty": remap_diff(rec.get("difficulty_guess"), total),
        "total": total,
        "stem": txt_clean(rec.get("stem_text")),
        "parts": parts,
        "assets": [{"kind": a.get("kind", "")} for a in (rec.get("assets") or []) if isinstance(a, dict)],
        "flags": rec.get("review_flags") or [],
    }


def usable(rec):
    stem = clean(rec.get("stem_text"))
    if len(stem) < 40:
        return False
    labelled = [p for p in (rec.get("parts") or []) if str(p.get("label") or "").strip() and clean(p.get("text"))]
    if len(labelled) < 2:
        return False
    ms = rec.get("markscheme") or {}
    return bool(isinstance(ms, dict) and ms.get("parts"))


def load_lane(group):
    path = MAPPING / group / "questions.jsonl"
    return [json.loads(l) for l in open(path) if l.strip()]


def slice_records(recs, subject_pred, cap):
    out = []
    for r in recs:
        if not subject_pred(r):
            continue
        if usable(r):
            out.append(r)
        if len(out) >= cap:
            break
    return out


def topics_for(questions, family):
    seen = {}
    for q in questions:
        code = q["topic"]
        if code in seen:
            continue
        if family == "economics":
            seen[code] = {"code": code,
                          "title": ECO_TITLES.get(code, "Topic %s" % code),
                          "hl": code in ECO_HL_ONLY}
        else:
            m = re.search(r"(?:SL|AHL)\s*([1-5])", code) or re.search(r"([1-5])", code)
            unit = m.group(1) if m else ""
            seen[code] = {"code": code,
                          "title": MATHS_UNIT_TITLES.get(unit, "Unmapped"),
                          "hl": code.upper().startswith("AHL")}
    return sorted(seen.values(), key=lambda t: (t["code"] == "—", t["code"]))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    chunks = {}

    eco = slice_records(load_lane("economics"), lambda r: True, 30)
    eq = [convert(r, "economics", "economics") for r in eco]
    chunks["economics"] = {
        "subject": "economics", "name": "Economics", "levels": ["SL", "HL"],
        "topics": topics_for(eq, "economics"), "questions": eq,
    }

    maths = load_lane("maths")
    for sid, subj_name, cap in [("maths-aa", "Mathematics AA", 12), ("maths-ai", "Mathematics AI", 8)]:
        picked = slice_records(maths, lambda r, n=subj_name: r.get("subject") == n, cap)
        qs = [convert(r, sid, "maths") for r in picked]
        chunks[sid] = {
            "subject": sid, "name": subj_name, "levels": ["SL", "HL"],
            "topics": topics_for(qs, "maths"), "questions": qs,
        }

    manifest = {
        "version": 1,
        "generatedBy": "tools/convert_slice.py",
        "subjects": [
            {"id": sid, "name": chunks[sid]["name"],
             "chunk": "data/%s.json" % sid, "questions": len(chunks[sid]["questions"])}
            for sid in ["economics", "maths-aa", "maths-ai"]
        ],
        "booklets": {},
    }
    for sid, chunk in chunks.items():
        (OUT / ("%s.json" % sid)).write_text(
            json.dumps(chunk, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")

    fallback = {"manifest": manifest, "chunks": chunks, "booklets": {}}
    (OUT / "sample-fallback.js").write_text(
        "window.QB_DATA = " + json.dumps(fallback, ensure_ascii=False) + ";\n", encoding="utf-8")

    for sid, chunk in chunks.items():
        print(sid, len(chunk["questions"]), "questions,", len(chunk["topics"]), "topics")


if __name__ == "__main__":
    main()
