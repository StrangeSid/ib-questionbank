#!/usr/bin/env python3
"""Download raw QB6 static-mirror HTML for one subject directory.

Usage:
  python download.py 48-dp-economics
  python download.py 57-dp-biology-first-assessment-2025 --workers 4
  python download.py --all-2025          # bio+chem+phys first-assessment-2025

Raw files land in data/corpus/qb6/<subject>/<kind>/<id>.html.
Resumable: existing non-empty files are skipped.  A per-subject manifest
(_manifest.json) records size + sha256 for every file.
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fetch_lib as F  # noqa: E402

PROJ = "/Users/sid/Documents/proj/ib-questionbank"
CORPUS = os.path.join(PROJ, "data", "corpus", "qb6")
TREE = os.path.join(PROJ, "data", "mapping", "qb6", "tree_raw.json")

SUBJECTS_2025 = [
    "57-dp-biology-first-assessment-2025",
    "58-dp-chemistry-first-assessment-2025",
    "59-dp-physics-first-assessment-2025",
]

_lock = threading.Lock()


def load_tree():
    return json.load(open(TREE))


def files_for(tree, subject):
    """{kind: [filename,...]} for one subject dir, from the crawl tree."""
    out = {"question_node_trees": [], "syllabus_sections": []}
    needle = f"/{subject}/"
    for r in tree:
        if r["is_dir"] or needle not in r["direct"]:
            continue
        for kind in out:
            if f"/{kind}/" in r["direct"]:
                out[kind].append(r["direct"].rsplit("/", 1)[-1])
    for kind in out:
        out[kind].sort()
    return out


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("subject", nargs="?")
    ap.add_argument("--all-2025", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--pause", type=float, default=0.3)
    args = ap.parse_args()

    subjects = SUBJECTS_2025 if args.all_2025 else [args.subject]
    if not subjects or subjects == [None]:
        ap.error("give a subject dir or --all-2025")

    session = F.make_session()
    tree = load_tree()
    for subject in subjects:
        files = files_for(tree, subject)
        total = sum(len(v) for v in files.values())
        print(f"[{subject}] {len(files['question_node_trees'])} questions, "
              f"{len(files['syllabus_sections'])} syllabus files -> {total}")
        manifest = {}
        base_out = os.path.join(CORPUS, subject)
        for kind, names in files.items():
            outdir = os.path.join(base_out, kind)
            os.makedirs(outdir, exist_ok=True)
            directory = F.qb_dir(subject, kind)
            todo = [n for n in names
                    if not (os.path.exists(os.path.join(outdir, n))
                            and os.path.getsize(os.path.join(outdir, n)) > 0)]
            print(f"  {kind}: {len(names)-len(todo)} cached, {len(todo)} to fetch")
            counter = {"ok": 0, "err": 0}

            def work(fn):
                try:
                    text = F.fetch_view(session, directory, fn,
                                        pause=args.pause)
                    with _lock:
                        with open(os.path.join(outdir, fn), "w") as fh:
                            fh.write(text)
                        manifest[f"{kind}/{fn}"] = {
                            "bytes": len(text.encode()), "sha256": sha(text)}
                        counter["ok"] += 1
                        if counter["ok"] % 100 == 0:
                            print(f"    {counter['ok']}/{len(todo)} ok")
                except Exception as e:  # noqa: BLE001
                    with _lock:
                        counter["err"] += 1
                        print(f"    ERR {kind}/{fn}: {str(e)[:100]}")

            with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
                list(ex.map(work, todo))
            print(f"  {kind} done: ok={counter['ok']} err={counter['err']}")

        with open(os.path.join(base_out, "_manifest.json"), "w") as fh:
            json.dump(manifest, fh, indent=1)
        print(f"[{subject}] manifest entries: {len(manifest)}")


if __name__ == "__main__":
    main()
