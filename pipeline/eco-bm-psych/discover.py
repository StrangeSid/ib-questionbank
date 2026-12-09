#!/usr/bin/env python3
"""Discover Eco/BM/Psych papers in the LOCAL index only (never network).

Reads ~/ib-resource-scraping/store/index.sqlite remote_files, selects
current-batch sessions (May 2026, Nov 2025) + Psych 2027 specimen,
English variants only, classifies role/paper/tz/level, emits inventory.json.

Two mirrors are used:
  * brilliantlearning  -> clean names (m26-economics_paper_1_tz1_hl.pdf)
  * xtreme             -> IB-style names (Economics_paper_1_TZ1_HL.pdf)
Clean brilliantlearning rows win on the same dedup key; xtreme URL is kept
as fallback_url.
"""
import json
import os
import re
import sqlite3
import sys

INDEX = os.path.expanduser("~/ib-resource-scraping/store/index.sqlite")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inventory.json")

SESSIONS = {
    "2026 Examination Session/May 2026 Examination Session": "2026-05",
    "2025 Examination Session/November 2025 Examination Session": "2025-11",
    "2025 Examination Session/May 2025 Examination Session": "2025-05",
    "2024 Examination Session/November 2024 Examination Session": "2024-11",
    "2024 Examination Session/May 2024 Examination Session": "2024-05",
}

SUBJ_TOKENS = [
    (re.compile(r"economics", re.I), "Economics"),
    (re.compile(r"business[_ -]?management", re.I), "Business Management"),
    (re.compile(r"psychology", re.I), "Psychology"),
]
LANGS = ("french", "spanish", "german", "japanese", "chinese")


def classify(name):
    low = name.lower()
    if any(l in low for l in LANGS):
        return None
    m = re.search(r"paper[_ -]?([123])", low) or re.search(r"(?:^|[-_])p([123])(?:[-_.]|$)", low)
    if not m:
        if "specimen" in low:
            return None, None, None, "specimen"
        return None
    paper = m.group(1)
    tz = None
    mt = re.search(r"tz(\d)", low)
    if mt:
        tz = "TZ" + mt.group(1)
    level = None
    if "hlsl" in low:
        level = "HLSL"
    elif re.search(r"(^|[_ -])sl([_. -]|$)", low):
        level = "SL"
    elif re.search(r"(^|[_ -])hl([_. -]|$)", low):
        level = "HL"
    role = "paper"
    if "markscheme" in low or re.search(r"(?:^|[-_])ms(?:[-_.]|$)", low):
        role = "markscheme"
    elif "pre-released" in low or "pre_released" in low:
        role = "statement"
    elif "case-study" in low or "case_study" in low:
        role = "statement"
    elif "specimen" in low:
        role = "specimen"
    return paper, tz, level, role


def parse_row(name, url, source):
    low = name.lower()
    session = None
    if source == "brilliantlearning":
        m = re.match(r"(m26|n25|m25|n24|m24)[-_]", low)
        if m:
            session = {"m26": "2026-05", "n25": "2025-11", "m25": "2025-05",
                       "n24": "2024-11", "m24": "2024-05"}[m.group(1)]
        elif "specimen" in low:
            session = "2027-specimen"
    else:
        for frag, sess in SESSIONS.items():
            if frag in url:
                session = sess
                break
        if session is None and "specimen" in low:
            session = "2027-specimen"
    if session is None:
        return None
    subj = None
    for rx, s in SUBJ_TOKENS:
        if rx.search(name):
            subj = s
            break
    if subj is None:
        return None
    c = classify(name)
    if not c:
        return None
    paper, tz, level, role = c
    if session in ("2025-05", "2024-11", "2024-05") and subj != "Business Management":
        return None
    if session == "2027-specimen":
        if subj != "Psychology":
            return None
        role = "specimen"
        paper = None
    return dict(session=session, subject=subj, paper=paper, tz=tz, level=level,
                role=role, name=name, url=url, source=source)


def main():
    con = sqlite3.connect(INDEX)
    rows = con.execute("SELECT name, url, source FROM remote_files").fetchall()
    items = []
    for name, url, source in rows:
        if source not in ("brilliantlearning", "xtreme"):
            continue
        if not (name.lower().endswith(".pdf") or url.lower().endswith(".pdf")):
            continue
        p = parse_row(name, url, source)
        if p:
            items.append(p)

    # dedupe: prefer brilliantlearning, then non "-2" suffix
    best = {}
    for it in items:
        key = (it["session"], it["subject"], it["paper"], it["tz"], it["level"], it["role"])
        score = (it["source"] == "brilliantlearning", "-2" not in it["name"].lower())
        cur = best.get(key)
        if cur is None or score > cur[0]:
            if cur:
                it["fallback_url"] = cur[1]["url"]
            best[key] = (score, it)
        else:
            cur[1].setdefault("alt_urls", []).append(it["url"])
    out = [v[1] for v in best.values()]
    out.sort(key=lambda x: (x["session"], x["subject"], x["paper"] or "", x["level"] or "", x["tz"] or "", x["role"]))
    with open(OUT, "w") as f:
        json.dump({"items": out, "n": len(out)}, f, indent=1)
    print(f"wrote {OUT}: {len(out)} files")
    from collections import Counter
    for k, v in sorted(Counter((i["session"], i["subject"]) for i in out).items()):
        print(k, v)
    for it in out:
        print(f'{it["session"]:12s} {it["subject"]:20s} P{it["paper"] or "-"} {it["level"] or "-":5s} '
              f'{it["tz"] or "-":4s} {it["role"]:10s} {it["source"]:16s} {it["name"]}')


if __name__ == "__main__":
    sys.exit(main())
