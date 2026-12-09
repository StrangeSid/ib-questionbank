"""Extract text sidecars (.txt) next to each downloaded PDF (pdftotext -layout)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CORPUS_DIR, pdftotext


def main() -> int:
    pdfs = sorted(CORPUS_DIR.rglob("*.pdf"))
    ok = fail = 0
    for p in pdfs:
        out = p.with_suffix(".txt")
        try:
            pdftotext(p, out)
            ok += 1
        except subprocess.CalledProcessError as e:
            fail += 1
            print(f"FAIL {p.name}: {e}")
    print(f"extracted: {ok}, failed: {fail}, total pdfs: {len(pdfs)}")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
