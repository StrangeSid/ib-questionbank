#!/usr/bin/env python3
"""Extract layout text for every downloaded paper/markscheme.

Writes data/corpus/eco-bm-psych/text/<paper-stem>.txt alongside a small
index (text/index.json) with page counts. Idempotent: re-extracts if the
PDF is newer than the text file, or when --force is passed.
"""
import argparse
import json
import os
import re
import subprocess
import sys

try:
    import pymupdf
except ImportError:  # pragma: no cover
    pymupdf = None


def bad_text(t):
    if not t:
        return True
    stripped = "\n".join(l.rstrip() for l in t.splitlines())
    if not stripped.strip():
        return True
    if sum(ch.isalpha() for ch in stripped) / max(1, len(stripped)) < 0.12:
        return True
    long_space = sum(1 for l in stripped.splitlines() if len(l) > 250 and l.count(" ") > 200)
    return long_space > 10


def _classify_page(txt, page_idx, role):
    """Return ('keep', None) | ('marker', marker_text) | ('skip', reason)."""
    t = (txt or "").strip()
    if not t:
        return ("skip", "blank")
    no_wm = re.sub(r"www\.brilliantlearning\.in", "", t, flags=re.I)
    no_wm_code = re.sub(r"[\s–\-\u2009\d]+", "", no_wm)
    if not no_wm_code:
        return ("skip", "watermark_only")
    if "International Baccalaureate Organization" in t and "All rights reserved" in t:
        return ("skip", "copyright")
    if "Please do not write on this page" in t and "Answers written on this page" in t:
        return ("skip", "blank_answer_filler")
    if "Blank page" in t and len([l for l in no_wm.splitlines() if l.strip()]) <= 6:
        return ("skip", "blank_label")
    if role == "specimen":
        if page_idx == 0 and "Specimen papers" in t and "For first examinations" in t:
            return ("skip", "specimen_cover")
        first_line = t.splitlines()[0].strip() if t.splitlines() else ""
        if re.match(r"^CONTENTS$", first_line) and "Specimen" in t:
            return ("skip", "specimen_contents")
        if ("Instructions to candidates" in t or "Instructions to students" in t
                or "Do not open this" in t or "Do not turn over this" in t):
            if "Paper 3 – resource booklet" in t or "Paper 3 - resource booklet" in t:
                return ("marker", "Paper 3 – resource booklet")
            m = re.search(r"^(Paper\s+[123])\s*$", t, re.M)
            if m:
                return ("marker", m.group(1))
        return ("keep", None)
    if ("Instructions to candidates" in t or "Instructions to students" in t
            or "Do not open this examination paper" in t
            or "Do not open this paper" in t):
        if not re.search(r"^\s*1\.\s+(?!hour)\S", t, re.M):
            return ("skip", "instructions_cover")
    if role == "markscheme" and page_idx == 0:
        if re.search(r"^\s*Markscheme\s*$", t, re.M) and not re.search(r"^\s*1\.\s+\S", t, re.M):
            return ("skip", "ms_cover")
    return ("keep", None)


def _page_words_layout(page):
    """Reconstruct layout lines from PyMuPDF words (fallback for broken pdftotext)."""
    words = page.get_text("words")
    if not words:
        return page.get_text("text")
    words = [w for w in words if "\ufffd" not in w[4]]
    if not words:
        return ""
    words.sort(key=lambda w: (w[1], w[0]))
    rows = []
    for w in words:
        if not rows or abs(w[1] - rows[-1][0][1]) > 4.0:
            rows.append([w])
        else:
            rows[-1].append(w)
    out = []
    prev_y1 = None
    for r in rows:
        r.sort(key=lambda w: w[0])
        y0 = min(w[1] for w in r)
        y1 = max(w[3] for w in r)
        if prev_y1 is not None and (y0 - prev_y1) > 8.0:
            out.append("")
        parts = []
        prev_x1 = None
        for w in r:
            if prev_x1 is not None:
                gap = w[0] - prev_x1
                parts.append("   " if gap > 8.0 else " ")
            parts.append(w[4])
            prev_x1 = w[2]
        line = "".join(parts).strip()
        if line:
            out.append(line)
        prev_y1 = y1
    return "\n".join(out)


def _page_actions(pdf, role):
    """Return list of (action, payload) per page in the PDF."""
    if pymupdf is None:
        return None
    doc = pymupdf.open(pdf)
    actions = [_classify_page(page.get_text("text"), i, role) for i, page in enumerate(doc)]
    return doc, actions


def extract_pdf(pdf, role):
    """Extract clean text skipping cover/copyright/instructions/blank/watermark pages."""
    info = _page_actions(pdf, role)
    r = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True)
    raw = r.stdout.decode("utf-8", errors="replace")
    raw_pages = raw.split("\f")
    if raw_pages and raw_pages[-1] == "":
        raw_pages = raw_pages[:-1]

    if info is not None:
        doc, actions = info
        if len(raw_pages) == len(actions):
            kept = []
            for pg, (act, payload) in zip(raw_pages, actions):
                if act == "skip":
                    continue
                if act == "marker":
                    kept.append(payload)
                else:
                    kept.append(pg.strip("\n"))
            joined = "\n\n".join(p for p in kept if p.strip())
            if not bad_text(joined):
                return joined
        # fallback to PyMuPDF word-row layout on kept pages
        kept = []
        for page, (act, payload) in zip(doc, actions):
            if act == "skip":
                continue
            if act == "marker":
                kept.append(payload)
            else:
                txt = _page_words_layout(page)
                if txt.strip():
                    kept.append(txt.strip("\n"))
        alt = "\n\n".join(kept)
        if alt and not bad_text(alt):
            return alt
    return raw


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST = os.path.join(ROOT, "data", "mapping", "eco-bm-psych", "papers.json")
TEXTDIR = os.path.join(ROOT, "data", "corpus", "eco-bm-psych", "text")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="Re-extract all texts")
    args = ap.parse_args()

    os.makedirs(TEXTDIR, exist_ok=True)
    files = json.load(open(MANIFEST))["files"]
    index = []
    for f in files:
        pdf = os.path.join(ROOT, f["file"])
        stem = os.path.splitext(os.path.basename(pdf))[0]
        txt = os.path.join(TEXTDIR, stem + ".txt")
        need = args.force or (not os.path.exists(txt)) or os.path.getmtime(pdf) > os.path.getmtime(txt)
        if not need:
            try:
                t0 = open(txt, encoding="utf-8", errors="replace").read()
                need = bad_text(t0)
            except OSError:
                need = True
        if need:
            extracted = extract_pdf(pdf, f.get("role"))
            with open(txt, "w", encoding="utf-8") as fh:
                fh.write(extracted)
        pages = 0
        r = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            if line.startswith("Pages:"):
                pages = int(line.split()[1])
        index.append({"text": os.path.relpath(txt, ROOT), "pdf": f["file"],
                      "pages": pages, "bytes": os.path.getsize(txt) if os.path.exists(txt) else 0})
    with open(os.path.join(TEXTDIR, "index.json"), "w") as fh:
        json.dump({"texts": index, "n": len(index)}, fh, indent=1)
    print(f"extracted {len(index)} texts -> {TEXTDIR}")


if __name__ == "__main__":
    sys.exit(main())
