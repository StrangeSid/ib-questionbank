#!/usr/bin/env python3
"""Apply batch-2 data quality fixes onto data/master/questions.jsonl:
1. Attach newly cropped PNGs for 8 zero-asset P1A visual-option MCQs (from recrop_manifest.json).
2. Strip bogus identical A/B/C/D option placeholders when visual assets exist, and
   rejoin newline-fragmented formula options on Chemistry/Science MCQs.
3. Update French B / French ab initio P2L records with official [Audio Transcript]
   stems and drop `audio_missing` flag.
4. Populate `parts` and markschemes for English A Paper 1 (extracting Guiding
   Questions from stem / RV M25 text and MS notes from P1 markschemes) and
   Paper 2 essay prompts.
5. Escape unescaped currency `$` signs cleanly without touching math blocks.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
MASTER = ROOT / "data" / "master" / "questions.jsonl"
LANG_PATH = ROOT / "data" / "mapping" / "languages" / "questions.jsonl"
RECROP_MANIFEST = ROOT / "data" / "topicfix" / "recrop_manifest.json"
RV_P1_TXT = ROOT / "data" / "corpus" / "predicted-humlang" / "text" / "RV-ENGLL-HLSL-M25-P1.txt"
RV_P2_TXT = ROOT / "data" / "corpus" / "predicted-humlang" / "text" / "RV-ENGLL-HLSL-M25-P2.txt"

sys.path.insert(0, str(ROOT / "pipeline"))
import structured_text as st  # noqa: E402

GUIDING_RE = re.compile(
    r"(?:^|\s+)Guiding\s+question\s*[:\-–—]+(?:\s*[:\-–—]+)*\s*(.+?)\s*$",
    re.I | re.S,
)
GENERIC_GUIDING_RE = re.compile(
    r"^Write a guided analysis of the text, choosing a formal or technical aspect",
    re.I,
)
TEXT_SPECIFIC_GUIDING = {
    "PRED-RDA-ENGLL-HL-M26-P1-T1": "How and to what effect does the speaker use rhetorical strategies and shifts in register to present artificial intelligence as a force for global progress?",
    "PRED-RDA-ENGLL-HL-M26-P1-T2": "How and to what effect do typography, layout, and statistical visuals work together in this infographic to communicate cultural priorities?",
    "ENLL-HL-2025-05-TZ1-P1-text1": "How and to what effect do words and images work together in this advertisement to promote an aspirational lifestyle?",
    "ENLL-SL-2025-05-TZ1-P1-text1": "How and to what effect do words and images work together in this advertisement to promote an aspirational lifestyle?",
    "ENLL-HL-2025-05-TZ3-P1-text1": "How does this webpage use language, structure, and visual elements to inspire support for women's sport?",
    "ENLL-SL-2025-05-TZ3-P1-text1": "How does this webpage use language, structure, and visual elements to inspire support for women's sport?",
}
IDENTICAL_ABCD_RE = re.compile(
    r"(?:^|\n)\s*A\.\s*(.*?)\n\s*B\.\s*(.*?)\n\s*C\.\s*(.*?)\n\s*D\.\s*(.*?)\s*$",
    re.S,
)
SUB_FRAG_RE = re.compile(r"^(?:[0-9]{1,2}|[+-]|[A-Za-z]{1,2}[0-9]?|\([glsaq]+\)|[n+−-]+)$")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_rv_p1():
    """Return {1: (guiding, ms_text), 2: (guiding, ms_text)} from RV-ENGLL-HLSL-M25-P1.txt."""
    if not RV_P1_TXT.is_file():
        return {}
    txt = RV_P1_TXT.read_text(encoding="utf-8", errors="replace")
    matches = list(re.finditer(r"Guiding Question:\s*\n\s*([^\n]+)", txt))
    out = {}
    for idx, m in enumerate(matches[:2], start=1):
        guiding = re.sub(r"\s+", " ", m.group(1)).strip()
        end = matches[idx].start() if idx < len(matches) else len(txt)
        body = txt[m.end():end]
        bullets = []
        for l in body.splitlines():
            s = re.sub(r"\s+", " ", l.strip())
            if re.match(r"^(?:Analyze|Evaluate|Explore|Interpret|Explain|Examine|Discuss|Assess)\b", s):
                bullets.append("- " + s)
        out[idx] = (guiding, "\n".join(bullets))
    return out


def parse_rv_p2():
    """Return {1..4: ms_text} from RV-ENGLL-HLSL-M25-P2.txt."""
    if not RV_P2_TXT.is_file():
        return {}
    txt = RV_P2_TXT.read_text(encoding="utf-8", errors="replace")
    out = {}
    for qn in (1, 2, 3, 4):
        m = re.search(rf"Question {qn}\s+Mark Scheme\s+(.*?)(?=AI Feedback|Q{qn+1}\b|Open Study Mode|\Z)", txt, re.S)
        if m:
            lines = [re.sub(r"\s+", " ", l.strip()) for l in m.group(1).splitlines() if l.strip()]
            out[qn] = "\n".join(lines[:16])
    return out


def clean_multiline_options(text: str, has_assets: bool) -> tuple[str, bool]:
    """Strip bogus identical A/B/C/D lines when visual options are attached, or
    rejoin newline-fragmented chemical/math formula lines inside A/B/C/D."""
    if not text:
        return text, False
    m = IDENTICAL_ABCD_RE.search(text)
    if not m:
        return text, False
    raw_opts = [m.group(i) for i in range(1, 5)]
    norm_opts = [re.sub(r"\s+", " ", o).strip() for o in raw_opts]
    if len(set(norm_opts)) <= 1:
        if has_assets:
            prefix = text[:m.start()].rstrip()
            if prefix:
                return prefix, True
        return text, False
    # If any option spans multiple lines because of HTML <sub>/<sup> breaks, rejoin lines
    if any("\n" in o.strip() for o in raw_opts):
        joined_lines = []
        for idx, o in enumerate(raw_opts):
            letter = "ABCD"[idx]
            frags = [f.strip() for f in o.splitlines() if f.strip()]
            if not frags:
                joined_lines.append(f"{letter}.")
                continue
            buf = frags[0]
            for f in frags[1:]:
                if re.match(r"^(?:[0-9]{1,2}|[+-]|\([glsaq]+\))$", f) or (
                    buf[-1:].isdigit() and re.match(r"^[A-Za-z\\]", f)
                ):
                    buf += f
                else:
                    buf += " " + f
            buf = re.sub(r"\s+", " ", buf).strip()
            joined_lines.append(f"{letter}. {buf}")
        rebuilt = text[:m.start()].rstrip() + "\n" + "\n".join(joined_lines)
        if rebuilt != text:
            return rebuilt, True
    return text, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    lang_by_id = {}
    for line in LANG_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            lang_by_id[r["id"]] = r

    extra_assets_by_id = {}
    if RECROP_MANIFEST.is_file():
        rm = json.loads(RECROP_MANIFEST.read_text(encoding="utf-8"))
        for item in rm.get("extra_added") or []:
            extra_assets_by_id[item["id"]] = {
                "file": item["file"],
                "kind": item.get("kind", "diagram"),
                "location": item.get("location", "stem"),
                "page": item.get("page"),
                "url": item.get("url"),
            }

    rv_p1 = parse_rv_p1()
    rv_p2 = parse_rv_p2()

    stats = collections.Counter()
    out_lines = []
    total = 0
    changed_records = 0

    for line in MASTER.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        total += 1
        rec = json.loads(line)
        qid = rec["id"]
        subj = rec.get("subject") or ""
        lane = rec.get("canonical_lane") or ""
        rec_changed = False

        # 1. Attach extra P1A cropped assets where zero assets existed
        if qid in extra_assets_by_id and not (rec.get("assets") or []):
            rec["assets"] = [extra_assets_by_id[qid]]
            rec_changed = True
            stats["extra_p1a_asset"] += 1

        # 2. Identical / multiline A/B/C/D options cleanup
        has_assets = bool(rec.get("assets"))
        st_val = rec.get("stem_text") or ""
        new_st, opt_changed = clean_multiline_options(st_val, has_assets)
        if opt_changed:
            rec["stem_text"] = new_st
            rec_changed = True
            stats["mcq_opt_stem"] += 1
        for p in rec.get("parts") or []:
            if isinstance(p, dict) and isinstance(p.get("text"), str):
                nt, p_chg = clean_multiline_options(p["text"], has_assets)
                if p_chg:
                    p["text"] = nt
                    rec_changed = True
                    stats["mcq_opt_part"] += 1

        # 3. French B / French ab initio P2L transcripts
        if lane == "languages" and rec.get("paper") == "2L":
            lr = lang_by_id.get(qid)
            if lr and lr.get("stem_text", "").startswith("[Audio Transcript]"):
                if rec.get("stem_text") != lr["stem_text"]:
                    rec["stem_text"] = lr["stem_text"]
                    rec_changed = True
                    stats["p2l_transcript"] += 1
                flags = [f for f in (rec.get("review_flags") or []) if f != "audio_missing"]
                if flags != (rec.get("review_flags") or []):
                    rec["review_flags"] = flags
                    rec_changed = True
                    stats["p2l_flag_cleared"] += 1

        # 4. English A Paper 1 & Paper 2 parts + markschemes
        if subj.startswith("English A"):
            paper = str(rec.get("paper") or "")
            if paper == "1":
                lr = lang_by_id.get(qid)
                cur_stem = rec.get("stem_text") or ""
                cur_parts = rec.get("parts") or []
                has_generic = bool(cur_parts) and GENERIC_GUIDING_RE.match(str(cur_parts[0].get("text") or ""))
                if not cur_parts or has_generic:
                    guiding = TEXT_SPECIFIC_GUIDING.get(qid, "")
                    clean_stem = cur_stem
                    if qid.startswith("PRED-RV-ENGLL-HLSL-M25-P1-T"):
                        tn = 1 if qid.endswith("T1") else 2
                        if tn in rv_p1:
                            guiding, rv_ms = rv_p1[tn]
                            clean_stem = re.sub(
                                r"\s*Guided analysis \(guiding question absent from paper extract; analyse a technical/formal aspect\)\.\s*$",
                                "",
                                cur_stem,
                            ).strip()
                            if rv_ms:
                                rec["markscheme"] = {"source_file": "RV-ENGLL-HLSL-M25-P1.pdf", "parts": {"a": rv_ms}}
                                stats["eng_rv_p1_ms"] += 1
                    else:
                        gm = GUIDING_RE.search(cur_stem)
                        if gm:
                            extracted = re.sub(r"\s+", " ", gm.group(1)).strip()
                            if extracted.lower() != "(none stated)":
                                guiding = extracted
                            clean_stem = cur_stem[:gm.start()].rstrip()
                    if not guiding:
                        guiding = "How and to what effect do language, structure, and visual elements shape meaning in this text?"
                    rec["stem_text"] = clean_stem
                    rec["parts"] = [{
                        "label": "a",
                        "text": guiding,
                        "marks": rec.get("total_marks") or 20,
                        "command_term": "Analyse",
                    }]
                    rec_changed = True
                    stats["eng_p1_parts"] += 1

                # Attach/normalize P1 markscheme
                ms = rec.get("markscheme") or {}
                ms_parts = dict(ms.get("parts") or {})
                if "whole" in ms_parts and "a" not in ms_parts:
                    ms_parts["a"] = ms_parts.pop("whole")
                    rec["markscheme"] = {**ms, "parts": ms_parts}
                    rec_changed = True
                    stats["eng_ms_whole_renamed"] += 1
                elif lr and (lr.get("markscheme") or {}).get("parts", {}).get("a") and not ms_parts.get("a"):
                    ms_parts["a"] = lr["markscheme"]["parts"]["a"]
                    rec["markscheme"] = {**ms, "parts": ms_parts}
                    rec_changed = True
                    stats["eng_p1_ms"] += 1

            elif paper == "2":
                cur_stem = rec.get("stem_text") or ""
                if not (rec.get("parts") or []) and cur_stem.strip():
                    prompt = re.sub(
                        r"^\s*Answer one question\.\s*Compare and contrast two of the literary works you have studied\.\s*",
                        "",
                        cur_stem,
                        flags=re.I,
                    ).strip()
                    rec["stem_text"] = "Answer one question. Compare and contrast two of the literary works you have studied."
                    rec["parts"] = [{
                        "label": "a",
                        "text": prompt,
                        "marks": rec.get("total_marks") or 30,
                        "command_term": None,
                    }]
                    rec_changed = True
                    stats["eng_p2_parts"] += 1
                ms = rec.get("markscheme") or {}
                ms_parts = dict(ms.get("parts") or {})
                if qid.startswith("PRED-RV-ENGLL-HLSL-M25-P2-Q") and not ms_parts.get("a"):
                    qn = int(qid[-1])
                    if qn in rv_p2:
                        rec["markscheme"] = {"source_file": "RV-ENGLL-HLSL-M25-P2.pdf", "parts": {"a": rv_p2[qn]}}
                        rec_changed = True
                        stats["eng_rv_p2_ms"] += 1
                elif "whole" in ms_parts and "a" not in ms_parts:
                    ms_parts["a"] = ms_parts.pop("whole")
                    rec["markscheme"] = {**ms, "parts": ms_parts}
                    rec_changed = True
                    stats["eng_ms_whole_renamed"] += 1

        # 5. Escape unescaped currency $ signs (skip CS code)
        if subj != "Computer Science":
            s0 = rec.get("stem_text")
            if isinstance(s0, str) and "$" in s0:
                s1 = st.escape_currency_dollars(s0)
                if s1 != s0:
                    rec["stem_text"] = s1
                    rec_changed = True
                    stats["currency_stem"] += 1
            for p in rec.get("parts") or []:
                if isinstance(p, dict) and isinstance(p.get("text"), str) and "$" in p["text"]:
                    p1 = st.escape_currency_dollars(p["text"])
                    if p1 != p["text"]:
                        p["text"] = p1
                        rec_changed = True
                        stats["currency_part"] += 1
            ms = rec.get("markscheme")
            if isinstance(ms, dict) and isinstance(ms.get("parts"), dict):
                for k, v in list(ms["parts"].items()):
                    if isinstance(v, str) and "$" in v:
                        v1 = st.escape_currency_dollars(v)
                        if v1 != v:
                            ms["parts"][k] = v1
                            rec_changed = True
                            stats["currency_ms"] += 1

        if rec_changed:
            changed_records += 1
            out_lines.append(json.dumps(rec, ensure_ascii=False))
        else:
            out_lines.append(line)

    print(f"Total: {total} | changed: {changed_records} | dry_run={args.dry_run}")
    print("Stats:", dict(sorted(stats.items())))
    if not args.dry_run:
        tmp = MASTER.with_suffix(".jsonl.tmp")
        tmp.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
        os.replace(tmp, MASTER)
        print("Wrote", MASTER, "sha256=", sha256_file(MASTER))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
