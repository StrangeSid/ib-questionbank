#!/usr/bin/env python3
"""Extract layout text for every downloaded paper/markscheme.

Writes data/corpus/eco-bm-psych/text/<paper-stem>.txt alongside a small
index (text/index.json) with page counts. Idempotent: re-extracts if the
PDF is newer than the text file.
"""
import json
import os
import subprocess
import sys
import statistics

try:
    import pymupdf
except ImportError:  # pragma: no cover
    pymupdf = None


def bad_text(t):
    if not t:
        return True
    if sum(ch.isalpha() for ch in t) / max(1, len(t)) < 0.12:
        return True
    long_space = sum(1 for l in t.splitlines() if len(l) > 250 and l.count(" ") > 200)
    return long_space > 10


def _heading_like(block, line_height):
    """Conservatively identify a short, standalone heading block."""
    x0, y0, x1, y1, lines = block
    if len(lines) != 1:
        return False
    text = lines[0].strip()
    if not text or len(text) > 120:
        return False
    if text.startswith("#") or (text.isupper() and any(c.isalpha() for c in text)):
        return True
    if text.lower().startswith(("section ", "paper ", "part ")):
        return True
    height = (y1 - y0) / max(1, len(lines))
    return height > 1.25 * line_height


def _block_page_text(page):
    """Extract one page while retaining vertical paragraph boundaries."""
    try:
        raw_blocks = page.get_text("blocks")
    except Exception:
        return page.get_text("text")

    blocks = []
    for item in raw_blocks or []:
        # PyMuPDF blocks: x0, y0, x1, y1, text, block number, block type.
        if len(item) < 7 or item[6] != 0 or not item[4]:
            continue
        x0, y0, x1, y1 = (float(v) for v in item[:4])
        lines = [line.rstrip() for line in str(item[4]).splitlines() if line.strip()]
        if lines:
            blocks.append((x0, y0, x1, y1, lines))
    if not blocks:
        return page.get_text("text")

    # Visual order is deterministic even for side-by-side blocks.  Overlapping
    # blocks in separate columns are kept as separate paragraphs below rather
    # than being mistaken for vertically adjacent soft wraps.
    blocks.sort(key=lambda b: (b[1], b[0]))
    heights = [(b[3] - b[1]) / max(1, len(b[4])) for b in blocks]
    heights = [h for h in heights if h > 0]
    line_height = statistics.median(heights) if heights else 1.0

    page_text = "\n".join(blocks[0][4])
    previous = blocks[0]
    for current in blocks[1:]:
        gap = current[1] - previous[3]
        separated = gap > 0.45 * line_height or gap < -0.5 * line_height
        heading = (_heading_like(previous, line_height)
                   or _heading_like(current, line_height))
        page_text += ("\n\n" if separated or heading else "\n") + "\n".join(current[4])
        previous = current
    return page_text


def pymupdf_text(pdf):
    if pymupdf is None:
        return ""
    doc = pymupdf.open(pdf)
    return "\n\n".join(text for text in (_block_page_text(page) for page in doc) if text)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST = os.path.join(ROOT, "data", "mapping", "eco-bm-psych", "papers.json")
TEXTDIR = os.path.join(ROOT, "data", "corpus", "eco-bm-psych", "text")


def main():
    os.makedirs(TEXTDIR, exist_ok=True)
    files = json.load(open(MANIFEST))["files"]
    index = []
    for f in files:
        pdf = os.path.join(ROOT, f["file"])
        stem = os.path.splitext(os.path.basename(pdf))[0]
        txt = os.path.join(TEXTDIR, stem + ".txt")
        need = (not os.path.exists(txt)) or os.path.getmtime(pdf) > os.path.getmtime(txt)
        if not need:
            try:
                t0 = open(txt, encoding="utf-8", errors="replace").read()
                need = bad_text(t0)
            except OSError:
                need = True
        if need:
            subprocess.run(["pdftotext", "-layout", pdf, txt], check=False,
                           stderr=subprocess.DEVNULL)
            # Some InDesign exports break -layout (huge whitespace runs, almost
            # no letters).  Fall back to -raw when the alpha ratio collapses.
            try:
                with open(txt, encoding="utf-8", errors="replace") as fh:
                    t = fh.read()
                if bad_text(t):
                    alt = pymupdf_text(pdf)
                    if alt and not bad_text(alt):
                        with open(txt, "w") as fh:
                            fh.write(alt)
            except OSError:
                pass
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
