"""Batch 1 downloader — index URLs only, rate-limited, dedup by sha256.

Files land in data/corpus/languages/<course_slug>/<session>/<slug>.pdf.
Manifest: data/mapping/languages/papers.json (SCHEMA fields + pairing).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CORPUS_DIR, MAPPING_DIR, download, sha256

RATE = 0.6  # seconds between requests


def referer_for(source: str) -> str:
    return ("https://brilliantlearning.in/"
            if source == "brilliantlearning"
            else "https://papers.xtremepape.rs/")


def pair_manifest(manifest: dict) -> dict:
    """SCHEMA paired_with: link papers <-> markschemes <-> booklets."""
    # refresh role/part from current targets (manifest entries may predate a
    # classify fix)
    targets = json.loads((MAPPING_DIR / "batch1_targets.json").read_text())["targets"]
    fresh = {(t["course_slug"], t["session"], t["name"]
              if t["name"].endswith(".pdf") else t["name"] + ".pdf"): t
             for t in targets}
    for m in manifest.values():
        t = fresh.get((m["course_slug"], m["session"], m["filename"]))
        if t:
            m["role"], m["part"] = t["role"], t["part"]
    by_key: dict[tuple, dict] = {}
    for m in manifest.values():
        by_key[(m["course_slug"], m["session"], m["level"], m["tz"],
                m["paper"])] = m
    for m in manifest.values():
        k = (m["course_slug"], m["session"], m["level"], m["tz"], m["paper"])
        partners = []
        if m["course_slug"].startswith("french"):
            if m["part"] == "paper" and m["role"] == "markscheme":
                partners = [x for x in manifest.values()
                            if x is not m and x["course_slug"] == m["course_slug"]
                            and x["session"] == m["session"]
                            and x["level"] == m["level"] and x["tz"] == m["tz"]
                            and x["paper"] == m["paper"]
                            and x["part"] == "paper" and x["role"] == "paper"]
            elif m["part"] == "paper":
                partners = [x for x in manifest.values()
                            if x is not m and x["course_slug"] == m["course_slug"]
                            and x["session"] == m["session"]
                            and x["level"] == m["level"] and x["tz"] == m["tz"]
                            and x["paper"] == m["paper"]
                            and x["role"] == "markscheme"]
            elif m["part"] in ("reading_question_booklet",
                               "reading_text_booklet"):
                partners = [x for x in manifest.values()
                            if x is not m and x["course_slug"] == m["course_slug"]
                            and x["session"] == m["session"]
                            and x["level"] == m["level"] and x["tz"] == m["tz"]
                            and x["paper"] == m["paper"]
                            and x["part"] in ("reading_question_booklet",
                                              "reading_text_booklet",
                                              "reading_markscheme")]
            elif m["part"] == "listening_booklet":
                partners = [x for x in manifest.values()
                            if x is not m and x["course_slug"] == m["course_slug"]
                            and x["session"] == m["session"]
                            and x["level"] == m["level"]
                            and x["part"] in ("listening_ms", "listening_booklet")]
            elif m["part"] == "listening_ms":
                partners = [x for x in manifest.values()
                            if x is not m and x["course_slug"] == m["course_slug"]
                            and x["session"] == m["session"]
                            and x["level"] == m["level"]
                            and x["part"] == "listening_booklet"]
            elif m["part"] == "reading_markscheme":
                partners = [x for x in manifest.values()
                            if x is not m and x["course_slug"] == m["course_slug"]
                            and x["session"] == m["session"]
                            and x["level"] == m["level"] and x["tz"] == m["tz"]
                            and x["paper"] == m["paper"]
                            and x["part"] in ("reading_question_booklet",
                                              "reading_text_booklet")]
        else:  # english-ll
            if m["role"] == "paper":
                partners = [x for x in manifest.values()
                            if x is not m and x["course_slug"] == m["course_slug"]
                            and x["session"] == m["session"] and x["tz"] == m["tz"]
                            and x["paper"] == m["paper"]
                            and x["role"] == "markscheme"]
            else:
                partners = [x for x in manifest.values()
                            if x is not m and x["course_slug"] == m["course_slug"]
                            and x["session"] == m["session"] and x["tz"] == m["tz"]
                            and x["paper"] == m["paper"]
                            and x["role"] == "paper"]
        m["paired_with"] = [x["filename"] for x in partners]
    return manifest


def main() -> int:
    targets = json.loads((MAPPING_DIR / "batch1_targets.json").read_text())["targets"]
    manifest: dict[str, dict] = {}
    mpath = MAPPING_DIR / "papers.json"
    if mpath.exists():
        manifest = json.loads(mpath.read_text())

    ok = fail = skip = 0
    failures: list[dict] = []
    for i, t in enumerate(targets, 1):
        dest_dir = CORPUS_DIR / t["course_slug"] / t["session"]
        dest_dir.mkdir(parents=True, exist_ok=True)
        fname = t["name"] if t["name"].lower().endswith(".pdf") else f"{t['name']}.pdf"
        dest = dest_dir / fname
        key = f"{t['course_slug']}|{t['session']}|{fname}"
        if key in manifest and dest.exists() and dest.stat().st_size > 0:
            skip += 1
            continue
        ok_dl, err = download(t["url"], dest, referer_for(t["source"]))
        if not ok_dl or dest.stat().st_size == 0:
            fail += 1
            failures.append({"name": t["name"], "url": t["url"], "err": err})
            dest.unlink(missing_ok=True)
            print(f"[{i}/{len(targets)}] FAIL {t['name']}: {err}")
        else:
            data = dest.read_bytes()
            digest = sha256(data)
            if digest in {m.get("sha256") for m in manifest.values()
                          if m.get("sha256")}:
                skip += 1
                print(f"[{i}/{len(targets)}] dup-hash {t['name']}")
                dest.unlink(missing_ok=True)
                continue
            manifest[key] = {
                "filename": fname,
                "course_slug": t["course_slug"], "subject": t["course"],
                "level": t["level"], "paper": t["paper"], "tz": t["tz"],
                "session": t["session"], "era": t["era"], "role": t["role"],
                "part": t["part"], "source": t["source"], "url": t["url"],
                "bytes": len(data), "sha256": digest,
            }
            ok_dl and print(f"[{i}/{len(targets)}] ok {t['name']} "
                            f"({len(data)//1024}KB)")
            ok += 1
        time.sleep(RATE)

    mpath.write_text(json.dumps(pair_manifest(manifest), indent=1,
                                 ensure_ascii=False))
    print(f"\ndone: ok={ok} skip={skip} fail={fail}")
    if failures:
        (MAPPING_DIR / "download_failures.json").write_text(
            json.dumps(failures, indent=1))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
