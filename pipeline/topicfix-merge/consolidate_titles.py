#!/usr/bin/env python3
"""Consolidate lane title files (data/topicfix/*_titles.json) into
site/tools/topic_titles.json: {master_subject: {code: title}}.

Lane shapes handled:
- most files: {subject: {code: title}}
- history_titles.json: flat {code: title} -> subject "History"
- maths-cs-eco_titles.json: {_meta, subject: {era, units, topics:
  {code: {title, ...}}}} -> topics[code].title (CS cs2027 crosswalk
  and unit maps are dropped; titles only)
- sciences_titles.json: {subject: {code: title}, _meta} -> drop _meta
Deterministic: subjects and codes sorted in output.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "topicfix"
OUT = ROOT / "site" / "tools" / "topic_titles.json"

FLAT_SUBJECT = {"history_titles.json": "History"}

# Merger-added titles not present in any lane file (remaining-review
# recommendation): pre-2019 Psychology Paper 3 sport-option records.
OVERLAY = {
    "Psychology": {
        "OPT-SPORT": "Paper 3 option · Sport psychology (pre-2019 HL subtopic 9)",
    },
    # English split records (apply_english_texts.py): SL variants and the
    # n25 BBC "Online article" texts were not in the languages lane titles.
    "English A Lang & Lit": {
        "en.all.hl.p1.tt-advertisement.01": "Paper 1 · Advertisement — Text 1",
        "en.all.sl.p1.tt-advertisement.01": "Paper 1 · Advertisement — Text 1",
        "en.all.sl.p1.tt-advertorial.02": "Paper 1 · Advertorial — Text 2",
        "en.all.sl.p1.tt-article.01": "Paper 1 · Article — Text 1",
        "en.all.sl.p1.tt-blog-entry-/-concert-review.02": "Paper 1 · Blog entry / concert review — Text 2",
        "en.all.sl.p1.tt-cartoon-/-comic-strip.01": "Paper 1 · Cartoon / comic strip — Text 1",
        "en.all.sl.p1.tt-fact-sheet.02": "Paper 1 · Fact sheet — Text 2",
        "en.all.sl.p1.tt-infographic.02": "Paper 1 · Infographic — Text 2",
        "en.all.sl.p1.tt-interview.01": "Paper 1 · Interview — Text 1",
        "en.all.sl.p1.tt-manifesto.02": "Paper 1 · Manifesto — Text 2",
        "en.all.hl.p1.tt-online-article.01": "Paper 1 · Online article — Text 1",
        "en.all.sl.p1.tt-online-article.01": "Paper 1 · Online article — Text 1",
        "en.all.sl.p1.tt-opinion-piece.02": "Paper 1 · Opinion piece — Text 2",
        "en.all.sl.p1.tt-website.01": "Paper 1 · Website — Text 1",
    },
}


def subject_titles(value):
    """{code: title} from a per-subject value of unknown lane shape."""
    if not isinstance(value, dict):
        return {}
    topics = value.get("topics")
    if isinstance(topics, dict):
        out = {}
        for code, entry in topics.items():
            if isinstance(entry, dict) and entry.get("title"):
                out[str(code)] = str(entry["title"])
            elif isinstance(entry, str):
                out[str(code)] = entry
        return out
    return {str(k): str(v) for k, v in value.items()
            if isinstance(v, str) and k != "_meta"}


def main():
    merged = {}
    conflicts = []
    for path in sorted(SRC.glob("*_titles.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            print(f"SKIP non-dict {path.name}")
            continue
        if all(isinstance(v, str) for v in data.values()):
            subj = FLAT_SUBJECT.get(path.name)
            if not subj:
                print(f"SKIP flat file with unknown subject: {path.name}")
                continue
            items = [(subj, {str(k): v for k, v in data.items()})]
        else:
            items = [(subj, subject_titles(val))
                     for subj, val in data.items() if subj != "_meta"]
        for subj, titles in items:
            dest = merged.setdefault(subj, {})
            for code, title in titles.items():
                if code in dest and dest[code] != title:
                    conflicts.append((subj, code, dest[code], title, path.name))
                else:
                    dest[code] = title
    # Computer Science titles are now owned by the CS FA2027 lane
    # (commit 0aeb34d edited topic_titles.json directly; master CS codes
    # moved to the FA2027 scheme).  Preserve the existing CS section
    # instead of reverting to the cs-2012 lane titles.
    if OUT.exists():
        existing = json.loads(OUT.read_text(encoding="utf-8"))
        if isinstance(existing.get("Computer Science"), dict):
            merged["Computer Science"] = existing["Computer Science"]
    for subj, titles in OVERLAY.items():
        dest = merged.setdefault(subj, {})
        for code, title in titles.items():
            if code in dest and dest[code] != title:
                conflicts.append((subj, code, dest[code], title, "OVERLAY"))
            dest[code] = title
    total = 0
    for subj in sorted(merged):
        print(f"{subj}: {len(merged[subj])} titles")
        total += len(merged[subj])
    print(f"TOTAL {total} titles, subjects={len(merged)}, conflicts={len(conflicts)}")
    for c in conflicts:
        print("CONFLICT", c)
    if conflicts:
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(merged, ensure_ascii=False, indent=1,
                              sort_keys=True) + "\n", encoding="utf-8")
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
