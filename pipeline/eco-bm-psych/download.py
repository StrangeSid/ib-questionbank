#!/usr/bin/env python3
"""Download current-batch Eco/BM/Psych PDFs from index URLs.

- reads inventory.json
- downloads to data/corpus/eco-bm-psych/papers/<subject>/
- sha256 + byte-size, dedupes identical content
- collapses level variants that are the same file (BM P1 HL/SL, Eco P2 N25)
- writes papers.json manifest (role, paired_with filled by pair.py later)
"""
import hashlib
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inventory.json")
CORPUS = os.path.join(ROOT, "data", "corpus", "eco-bm-psych", "papers")
MANIFEST = os.path.join(ROOT, "data", "mapping", "eco-bm-psych", "papers.json")
SUBJ_DIR = {"Economics": "eco", "Business Management": "bm", "Psychology": "psych"}
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fname(it):
    subj = SUBJ_DIR[it["subject"]]
    parts = [it["session"], subj, "p" + (it["paper"] or "0"), (it["level"] or "na").lower(),
             (it["tz"] or "na").lower(), it["role"]]
    return "_".join(parts) + ".pdf"


def enc(u):
    return u.replace(" ", "%20")


def main():
    inv = json.load(open(INV))["items"]
    os.makedirs(CORPUS, exist_ok=True)
    manifest = []
    seen_hashes = {}
    for it in inv:
        out = os.path.join(CORPUS, fname(it))
        if not os.path.exists(out) or os.path.getsize(out) < 1000:
            url = it["url"]
            r = subprocess.run(["curl", "-sSL", "--fail", "-A", UA, "-o", out, enc(url)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                print(f"FAIL {url}: {r.stderr.strip()[:150]}")
                if os.path.exists(out):
                    os.unlink(out)
                continue
            time.sleep(0.4)
        h = sha256(out)
        entry = dict(file=os.path.relpath(out, ROOT), bytes=os.path.getsize(out), sha256=h,
                     session=it["session"], subject=it["subject"], paper=it["paper"],
                     level=it["level"], tz=it["tz"], role=it["role"], url=it["url"],
                     source=it["source"])
        if h in seen_hashes:
            entry["duplicate_of"] = seen_hashes[h]
        else:
            seen_hashes[h] = entry["file"]
        manifest.append(entry)
        print(f'{entry["bytes"]:>8d}  {h[:12]}  {entry["file"]}')

    with open(MANIFEST, "w") as f:
        json.dump({"files": manifest, "n": len(manifest)}, f, indent=1)
    print(f"\n{len(manifest)} entries, {len(seen_hashes)} unique hashes -> {MANIFEST}")


if __name__ == "__main__":
    sys.exit(main())
