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


def pymupdf_text(pdf):
    if pymupdf is None:
        return ""
    doc = pymupdf.open(pdf)
    return "\n".join(page.get_text("text") for page in doc)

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
