"""Assemble English-texts corrections (census + restored stems).

Inputs (read-only): data/master/questions.jsonl,
data/mapping/languages/{questions.jsonl,papers.json},
corpus PDFs under data/corpus/. Recovered texts for the three
combinations the IB released PDFs redact outright live in
recovered_texts.json (identified originals, markscheme-quote checked).

Outputs (this directory + data/topicfix/):
  data/topicfix/english-texts_corrections.jsonl
  pipeline/topicfix/english-texts/census.json
Prints validation results (suppression markers, 6 spot-checks vs fresh
pdftotext, SL-vs-HL equality, recovered-quote checks, counts).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from extract_p1 import parse_pdf as parse_real_pdf  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
MASTER = ROOT / "data" / "master" / "questions.jsonl"
BATCH1 = ROOT / "data" / "mapping" / "languages" / "questions.jsonl"
PAPERS = ROOT / "data" / "mapping" / "languages" / "papers.json"
RECOVERED = HERE / "recovered_texts.json"
OUT_JSONL = ROOT / "data" / "topicfix" / "english-texts_corrections.jsonl"
OUT_CENSUS = HERE / "census.json"
REAL_CORPUS = ROOT / "data" / "corpus" / "languages" / "english-ll"
PRED_CORPUS = ROOT / "data" / "corpus" / "predicted-humlang" / "papers"

CTRL = re.compile(r"[\x00-\x1f\x7f]")
CODE = re.compile(r"\b\d{4}\s*–\s*\d{4}\b")
FOLIO = re.compile(r"–\s*\d+\s*–")


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def clean_body(s: str) -> str:
    s = CTRL.sub(" ", s)
    s = CODE.sub(" ", s)
    s = FOLIO.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def clean_guiding(s: str) -> str:
    s = CTRL.sub(" ", s)
    s = re.sub(r"\s*–\s*\d+\s*–\s*$", "", s.strip())
    return re.sub(r"\s+", " ", s).strip()


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", clean_body(s)).strip()


def make_stem(intro: str, body: str, guiding: str) -> str:
    stem = clean_body(intro)
    if body.strip():
        stem = (stem + "\n\n" if stem else "") + body.strip()
    if guiding.strip():
        stem += "\n\nGuiding question: " + clean_guiding(guiding)
    return stem


# ---------------------------------------------------------------- census
def classify_master(r: dict) -> str:
    stem = r.get("stem_text") or ""
    snip = (r.get("facets") or {}).get("passage_snippet") or ""
    flags = r.get("review_flags") or []
    if "text_missing_copyright" in flags or stem.startswith("Removed for copyright"):
        return "suppressed_full"
    if "removed for copyright" in (stem + snip).lower():
        return "suppressed_partial"
    if r.get("paper") == "1":
        return "full_in_stem" if len(stem) >= 1000 else "snippet_only"
    return "question_only_p2"


def census(master_eng: list[dict], batch_eng: list[dict]) -> dict:
    tbl = Counter()
    for r in master_eng:
        tbl[(r["subject"], r["course"], r["paper"], classify_master(r))] += 1
    rows = []
    keys = sorted({(s, c, p) for (s, c, p, _) in tbl})
    for s, c, p in keys:
        row = {"subject": s, "level_course": c, "paper": p}
        for cls in ("suppressed_full", "suppressed_partial", "snippet_only",
                    "full_in_stem", "question_only_p2"):
            row[cls] = tbl.get((s, c, p, cls), 0)
        row["total"] = sum(row[k] for k in
                           ("suppressed_full", "suppressed_partial",
                            "snippet_only", "full_in_stem", "question_only_p2"))
        rows.append(row)
    btbl = Counter()
    for r in batch_eng:
        btbl[(r["subject"], r["course"], r["paper"], r["session"],
              classify_master(r))] += 1
    brows = []
    for (s, c, p, sess, cls), v in sorted(btbl.items()):
        brows.append({"subject": s, "level_course": c, "paper": p,
                      "session": sess, "class": cls, "n": v})
    return {"master_by_subject_level_paper": rows,
            "batch1_by_level_paper_session": brows,
            "master_total": len(master_eng), "batch1_total": len(batch_eng)}


# ------------------------------------------------------------- predicted
RE_PRED_HDR = re.compile(r"^\s*([12])\.\s*​?\s+(The following|This extract|The following text)\b")
RE_PRED_GUIDE = re.compile(
    r"^\s*[–—-]\s+(How|Why|What|To what|In what|Consider|Explore|Discuss)\b")


def parse_predicted(pdf: Path) -> list[dict]:
    raw = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    pages = raw.split("\f")
    texts, cur, state = [], None, None

    def finish():
        nonlocal cur
        if cur:
            cur["intro"] = clean_body(" ".join(cur["intro_lines"]))
            cur["body"] = clean_body(" ".join(cur["body_lines"]))
            cur["guiding"] = clean_guiding(" ".join(cur["guiding_lines"]))
            texts.append(cur)
            cur = None

    for pi, page in enumerate(pages, start=1):
        for line in page.splitlines():
            s = line.strip().replace("​", "")
            if s == "revisiondojo.com" or s.startswith("Write a guided analysis of"):
                continue
            if RE_PRED_HDR.match(s):
                finish()
                cur = {"n": int(s[0]), "start_pdf_page": pi,
                       "intro_lines": [s[2:].strip()], "body_lines": [],
                       "guiding_lines": []}
                state = "intro"
                continue
            if cur is None or not s:
                continue
            if re.match(r"^–\s*\d+\s*–$", s):
                continue
            if state == "intro":
                # intro wraps at most 2 lines in these PDFs; a line that
                # starts a body paragraph (blank line seen in layout) ends it.
                # Heuristic: intro lines are short wrapped continuations;
                # body starts after first blank line in the raw layout.
                cur["intro_lines"].append(s)
                state = "maybe_body"
                continue
            if state == "maybe_body":
                if RE_PRED_GUIDE.match(s):
                    state = "guiding"
                    cur["guiding_lines"].append(s)
                else:
                    state = "body"
                    cur["body_lines"].append(s)
                continue
            if RE_PRED_GUIDE.match(s):
                state = "guiding"
            if state == "guiding":
                cur["guiding_lines"].append(s)
            else:
                cur["body_lines"].append(s)
    finish()
    return texts


def split_intro_first_line_block(t: dict, pdf: Path) -> dict:
    """parse_predicted intro heuristic can swallow the first body line when
    the intro is a single line. Fix by re-deriving from raw pages: intro =
    header line + wrapped continuation lines until the first blank line."""
    raw = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    lines = raw.splitlines()
    for i, line in enumerate(lines):
        s = line.strip().replace("​", "")
        if RE_PRED_HDR.match(s) and int(s[0]) == t["n"]:
            intro_lines = [s[2:].strip()]
            j = i + 1
            while j < len(lines) and lines[j].strip() \
                    and not RE_PRED_GUIDE.match(lines[j].strip()) \
                    and lines[j].strip() != "revisiondojo.com":
                # stop if there is a blank line within next 15 lines and
                # this line is beyond the blank ->handled by blank check
                intro_lines.append(lines[j].strip())
                j += 1
                if j < len(lines) and not lines[j].strip():
                    break
            t["intro"] = clean_body(" ".join(intro_lines))
            # remove intro lines from body head if present
            body = t["body"]
            intro_joined = t["intro"]
            # body starts with the line after intro in most cases; if the
            # heuristic kept it, strip the duplicated tail of intro
            tail = intro_lines[-1]
            if len(intro_lines) > 1 and body.startswith(tail + " "):
                t["body"] = body[len(tail) + 1:]
            break
    return t


# ------------------------------------------------------------------ main
def main() -> int:
    master = load_jsonl(MASTER)
    batch = load_jsonl(BATCH1)
    master_eng = [r for r in master if "english" in (r.get("subject") or "").lower()]
    batch_eng = [r for r in batch if "english" in (r.get("subject") or "").lower()]
    recovered = json.loads(RECOVERED.read_text(encoding="utf-8"))
    cens = census(master_eng, batch_eng)

    # --- real P1 extraction, per combo x level
    combos: dict[str, dict[str, dict]] = {}
    for pdf in sorted(REAL_CORPUS.rglob("*paper_1_TZ*.pdf")):
        if "markscheme" in pdf.name:
            continue
        m = re.search(r"paper_1_(TZ\d)_(HL|SL)\.pdf$", pdf.name)
        sess = pdf.parent.name
        for t in parse_real_pdf(pdf):
            key = f"{sess}/{m.group(1)}/text{t['n']}"
            combos.setdefault(key, {})[m.group(2)] = t

    def combo_stem(key: str, level: str) -> dict:
        t = combos[key][level]
        return {"intro": clean_body(t["intro"]), "body": clean_body(t["body"]),
                "guiding": clean_guiding(t["guiding"]), "blk": t}

    # SL vs HL equality (PDF combos only)
    slhl_report = []
    for key, lv in sorted(combos.items()):
        if "HL" in lv and "SL" in lv and not lv["HL"]["suppressed"]:
            a = combo_stem(key, "HL")
            b = combo_stem(key, "SL")
            eq = norm(a["intro"] + a["body"] + a["guiding"]) == \
                norm(b["intro"] + b["body"] + b["guiding"])
            slhl_report.append({"combo": key, "sl_equals_hl": eq,
                                "hl_body_len": len(a["body"]),
                                "sl_body_len": len(b["body"])})
        else:
            slhl_report.append({"combo": key, "sl_equals_hl": None,
                                "hl_body_len": len(lv.get("HL", {}).get("body", "")) if "HL" in lv else None,
                                "suppressed": True})

    slhl_map = {x["combo"]: x["sl_equals_hl"] for x in slhl_report}
    master_by_id = {r["id"]: r for r in master_eng}
    corrections: list[dict] = []
    split_needed: list[dict] = []

    # batch1 P1 lookup by id
    batch_p1 = {r["id"]: r for r in batch_eng if r.get("paper") == "1"}

    real_p1_master = [r for r in master_eng
                      if r.get("paper") == "1" and not r["id"].startswith("PRED-")]
    for r in sorted(real_p1_master, key=lambda x: x["id"]):
        src_ids = [s["id"] for s in r.get("sources", [])] or [r["id"]]
        # group sources by combo (session/tz/textn)
        by_combo: dict[str, list[str]] = {}
        for sid in src_ids:
            br = batch_p1.get(sid)
            if br:
                by_combo.setdefault(
                    f"{br['session']}/{br['tz']}/text{br['q_no'][4:]}",
                    []).append(sid)
        if len(by_combo) > 1:
            split_needed.append({
                "master_id": r["id"],
                "combos": {k: v for k, v in by_combo.items()},
                "reason": "master dedupe merged distinct sessions/texts "
                          "sharing the identical redacted stem; texts differ "
                          "(markscheme text types + recovered originals differ)"})
        for combo_key, sids in sorted(by_combo.items()):
            sess, tz, txt = combo_key.split("/")
            if combo_key in recovered:
                rec = recovered[combo_key]
                stem = make_stem(rec["intro"], rec["body"], rec["guiding"])
                status = "restored_recovered_original"
                basis = {
                    "redacted_pdf": combos[combo_key]["HL"]["pdf"],
                    "redacted_pdf_start_page": combos[combo_key]["HL"]["start_pdf_page"],
                    "markscheme_pdf": rec["markscheme_pdf"],
                    "identified_source": rec["identify"],
                    "source_url": rec["source_url"],
                    "snapshot": "pipeline/topicfix/english-texts/corpus/ (saved HTML/txt)",
                    "method": "IB released PDF redacts this text ('Removed for copyright reasons'); body recovered from identified original, verified phrase-by-phrase against markscheme quotes",
                    "quote_checks": rec["quote_checks"],
                    "guiding_recovered": bool(rec["guiding"]),
                }
            else:
                cs = combo_stem(combo_key, "HL")
                stem = make_stem(cs["intro"], cs["body"], cs["guiding"])
                status = "restored_pdf"
                basis = {
                    "pdf": cs["blk"]["pdf"],
                    "start_pdf_page": cs["blk"]["start_pdf_page"],
                    "also_pdf_sl": combos[combo_key]["SL"]["pdf"],
                    "also_pdf_sl_start_page": combos[combo_key]["SL"]["start_pdf_page"],
                    "sl_hl_texts_identical": slhl_map.get(combo_key),
                    "method": "pdftotext -layout on released paper PDF; HL/SL pair compared after footer-code stripping (identical except 2025-05/TZ1 infographic, where column extraction order differs between SL/HL files — stem uses HL extraction for both rows)",
                }
            for sid in sids:
                br = batch_p1[sid]
                corrections.append({
                    "id": r["id"],
                    "subject": r["subject"],
                    "level": br["course"],
                    "prov": sid,
                    "session": sess, "tz": tz, "paper": "1",
                    "q_no": br["q_no"],
                    "stem_text_full": stem,
                    "parts": r.get("parts", []),
                    "status": status,
                    "master_levels_present": sorted({batch_p1[s]["course"] for s in sids}),
                    "split_needed": len(by_combo) > 1,
                    "basis": basis,
                })

    # --- predicted clean PDFs (3 files x 2 texts, master ids)
    pred_specs = [
        ("PRED-RDA-ENGLL-HL-M26-P1-T1", "RDA-ENGLL-HL-M26-P1.pdf", 1,
         PRED_CORPUS / "RDA-ENGLL-SL-M26-P1.pdf"),
        ("PRED-RDA-ENGLL-HL-M26-P1-T2", "RDA-ENGLL-HL-M26-P1.pdf", 2,
         PRED_CORPUS / "RDA-ENGLL-SL-M26-P1.pdf"),
        ("PRED-RDA-ENLIT-HL-M26-P1-T1", "RDA-ENLIT-HL-M26-P1.pdf", 1,
         PRED_CORPUS / "RDA-ENLIT-SL-M26-P1.pdf"),
        ("PRED-RDA-ENLIT-HL-M26-P1-T2", "RDA-ENLIT-HL-M26-P1.pdf", 2,
         PRED_CORPUS / "RDA-ENLIT-SL-M26-P1.pdf"),
        ("PRED-RDA-ENLIT-HLSL-UNK-P1-T1", "RDA-ENLIT-HLSL-UNK-P1.pdf", 1, None),
        ("PRED-RDA-ENLIT-HLSL-UNK-P1-T2", "RDA-ENLIT-HLSL-UNK-P1.pdf", 2, None),
    ]
    pred_cache: dict[str, list[dict]] = {}
    for mid, fname, n, sl_pdf in pred_specs:
        r = master_by_id[mid]
        if fname not in pred_cache:
            pdf = PRED_CORPUS / fname
            pred_cache[fname] = [split_intro_first_line_block(t, pdf)
                                 for t in parse_predicted(pdf)]
        t = [x for x in pred_cache[fname] if x["n"] == n][0]
        stem = make_stem(t["intro"], t["body"], t["guiding"])
        basis = {
            "pdf": str((PRED_CORPUS / fname).relative_to(ROOT)),
            "start_pdf_page": t["start_pdf_page"],
            "method": "pdftotext -layout on predicted paper PDF",
        }
        if sl_pdf is not None:
            key = sl_pdf.name
            if key not in pred_cache:
                pred_cache[key] = [split_intro_first_line_block(x, sl_pdf)
                                   for x in parse_predicted(sl_pdf)]
            st = [x for x in pred_cache[key] if x["n"] == n][0]
            basis["also_pdf_sl"] = str(sl_pdf.relative_to(ROOT))
            basis["sl_hl_texts_identical"] = \
                norm(t["intro"] + t["body"]) == norm(st["intro"] + st["body"])
        corrections.append({
            "id": mid, "subject": r["subject"], "level": r["course"],
            "prov": mid, "session": r.get("session"), "tz": r.get("tz"),
            "paper": "1", "q_no": r.get("q_no"),
            "stem_text_full": stem, "parts": r.get("parts", []),
            "status": "restored_pdf_predicted",
            "master_levels_present": [r["course"]],
            "split_needed": False, "basis": basis,
        })

    # --- validation
    problems = []
    for c in corrections:
        if "Removed for copyright" in c["stem_text_full"] \
                or "text_missing_copyright" in c["stem_text_full"]:
            problems.append(f"suppression marker remains: {c['id']} {c['prov']}")
    # spot-check 6 PDF-sourced real combos: fresh pdftotext vs stem body frags
    spot = [("2025-05/TZ2/text1",), ("2025-05/TZ2/text2",),
            ("2025-11/TZ1/text2",), ("2025-11/TZ3/text2",),
            ("2026-05/TZ1/text1",), ("2026-05/TZ3/text2",)]
    spot_results = []
    seen = set()
    for (combo_key,) in spot:
        cs = combo_stem(combo_key, "HL")
        pdf = ROOT / cs["blk"]["pdf"]
        fresh = clean_body(subprocess.run(
            ["pdftotext", "-layout", str(pdf), "-"], capture_output=True,
            text=True, check=True).stdout)
        body = cs["body"]
        head, tail = body[:60], body[-60:]
        ok = head in fresh and tail in fresh
        spot_results.append({"combo": combo_key, "pdf": cs["blk"]["pdf"],
                             "head_ok": head in fresh, "tail_ok": tail in fresh,
                             "pass": ok})
        if not ok:
            problems.append(f"spot-check FAIL {combo_key}")
    # recovered quote checks
    quote_results = []
    for key, rec in recovered.items():
        body_n = norm(rec["body"])
        checks = {q: (norm(q).lower() in body_n.lower()) for q in rec["quote_checks"]}
        quote_results.append({"combo": key, "checks": checks,
                              "pass": all(checks.values())})
        if not all(checks.values()):
            problems.append(f"recovered quote check FAIL {key}: "
                            f"{[q for q, v in checks.items() if not v]}")
    counts = Counter((c["level"], c["paper"], c["status"]) for c in corrections)
    cens["sl_hl_equality"] = slhl_report
    cens["split_needed_master"] = split_needed
    cens["spot_checks_6"] = spot_results
    cens["recovered_quote_checks"] = quote_results
    cens["corrections_rows"] = len(corrections)
    cens["corrections_counts_level_paper_status"] = {
        "/".join(k): v for k, v in sorted(counts.items())}
    cens["validation_problems"] = problems

    OUT_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with OUT_JSONL.open("w", encoding="utf-8") as f:
        for c in corrections:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    OUT_CENSUS.write_text(json.dumps(cens, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    print(f"corrections: {len(corrections)} rows -> {OUT_JSONL}")
    for k, v in sorted(counts.items()):
        print(" ", k, v)
    print("SL/HL equality (non-suppressed combos):",
          [(x["combo"], x["sl_equals_hl"]) for x in slhl_report])
    print("spot-checks:", [(x["combo"], x["pass"]) for x in spot_results])
    print("quote checks:", [(x["combo"], x["pass"]) for x in quote_results])
    print("split-needed:", [x["master_id"] for x in split_needed])
    print("problems:", problems if problems else "NONE")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
