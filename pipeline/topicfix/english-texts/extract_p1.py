"""Extract full English P1 passage bodies from IB released PDFs.

Read-only w.r.t. corpus: runs pdftotext -layout to stdout, parses
Text 1 / Text 2 blocks (source intro, body, guiding question),
flags bodies the released PDF itself redacts ("Removed for copyright
reasons"). Writes a human-review dump; corrections assembly lives in
build_corrections.py.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CORPUS = ROOT / "data" / "corpus" / "languages" / "english-ll"
OUT_DUMP = Path(__file__).parent / "corpus" / "extracted_dump.txt"

RE_HDR = re.compile(r"^\s*([12])\.\s{2,}(\S.*)$")
RE_HDR_ALONE = re.compile(r"^\s*([12])\.\s*$")
RE_GUIDING = re.compile(
    r"^\s*[–—-]\s{1,}(How|Why|What|To what|In what|Consider|Explore|Discuss)\b")
RE_FOOTER = re.compile(
    r"(^\s*–\s*\d+\s*–.*$|^\s*\d{3,4}\s*–\s*\d+\s*$|"
    r"^\s*Turn over.*$|^\s*Write a guided analysis of.*$|"
    r"^\s*© International Baccalaureate.*$)")
RE_INTRO_START = re.compile(r"^\s*(This|The following|The)\b")


def pdftotext_pages(pdf: Path) -> list[list[str]]:
    out = subprocess.run(
        ["pdftotext", "-layout", str(pdf), "-"],
        capture_output=True, text=True, check=True).stdout
    return [p.splitlines() for p in out.split("\f")]


def clean_join(lines: list[str]) -> str:
    return re.sub(r"\s+", " ", " ".join(l.strip() for l in lines)).strip()


def parse_pdf(pdf: Path) -> list[dict]:
    pages = pdftotext_pages(pdf)
    texts: list[dict] = []
    cur = None
    # state: "intro" (collecting intro lines until blank) -> "body" -> "guiding"
    state = None

    def finish():
        nonlocal cur
        if cur:
            cur["suppressed"] = any(
                "Removed for copyright" in l for l in cur["raw_body_lines"])
            body_lines = [l for l in cur["raw_body_lines"]
                          if "Removed for copyright" not in l]
            cur["body"] = clean_join(body_lines)
            cur["intro"] = clean_join(cur["intro_lines"])
            cur["guiding"] = clean_join(cur["guiding_lines"])
            texts.append(cur)
            cur = None

    for pi, lines in enumerate(pages, start=1):
        for line in lines:
            if line.strip().startswith("Disclaimer"):
                finish()
                state = None
                cur = None
                break  # rest of this page is disclaimer/references
            m = RE_HDR.match(line)
            m_alone = RE_HDR_ALONE.match(line)
            if m or m_alone:
                finish()
                cur = {"n": int((m or m_alone).group(1)),
                       "pdf": str(pdf.relative_to(ROOT)),
                       "start_pdf_page": pi,
                       "end_pdf_page": pi,
                       "intro_lines": [], "raw_body_lines": [],
                       "guiding_lines": []}
                state = "intro"
                if m:
                    cur["intro_lines"].append(m.group(2).strip())
                continue
            if cur is None:
                continue
            cur["end_pdf_page"] = pi
            if RE_FOOTER.match(line):
                continue
            if state == "intro":
                if not line.strip():
                    if cur["intro_lines"]:
                        state = "body"
                    continue
                # intro continues until first blank line; but if the line
                # looks like a guiding question, switch
                if RE_GUIDING.match(line):
                    state = "guiding"
                    cur["guiding_lines"].append(line.strip())
                    continue
                if cur["intro_lines"] and RE_INTRO_START.match(line) \
                        and state == "body":
                    pass
                cur["intro_lines"].append(line.strip())
                continue
            if state == "body":
                if RE_GUIDING.match(line):
                    state = "guiding"
                    cur["guiding_lines"].append(line.strip())
                    continue
                cur["raw_body_lines"].append(line)
                continue
            if state == "guiding":
                # wrapped guiding line: accept continuation lines that are
                # not blank/footers/headers (headers handled above)
                if line.strip():
                    cur["guiding_lines"].append(line.strip())
                continue
    finish()
    # keep only real P1 text blocks (n in 1,2 with intro or suppressed)
    return [t for t in texts if t["n"] in (1, 2)]


def main() -> int:
    pdfs = sorted(CORPUS.rglob("*paper_1_TZ*.pdf"))
    pdfs = [p for p in pdfs if "markscheme" not in p.name]
    all_texts = []
    for pdf in pdfs:
        for t in parse_pdf(pdf):
            all_texts.append(t)
    OUT_DUMP.parent.mkdir(parents=True, exist_ok=True)
    with OUT_DUMP.open("w", encoding="utf-8") as f:
        for t in all_texts:
            f.write(f"===== {t['pdf']} text{t['n']} "
                    f"pdfpp{t['start_pdf_page']}-{t['end_pdf_page']} "
                    f"suppressed={t['suppressed']} "
                    f"intro_len={len(t['intro'])} body_len={len(t['body'])} "
                    f"guiding_len={len(t['guiding'])} =====\n")
            f.write(f"INTRO: {t['intro']}\n")
            f.write(f"BODY_HEAD: {t['body'][:400]}\n")
            f.write(f"BODY_TAIL: {t['body'][-300:]}\n")
            f.write(f"GUIDING: {t['guiding']}\n\n")
    print(f"pdfs={len(pdfs)} blocks={len(all_texts)} -> {OUT_DUMP}")
    for t in all_texts:
        print(f"{Path(t['pdf']).name} t{t['n']} supp={t['suppressed']} "
              f"intro={len(t['intro'])} body={len(t['body'])} "
              f"guid={len(t['guiding'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
