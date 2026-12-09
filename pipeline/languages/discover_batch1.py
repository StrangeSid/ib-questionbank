"""Batch 1 discovery — LOCAL index only, never Vercel/API.

Selects download targets (recent -> older):
  - French B HL/SL + French ab initio SL: May 2026, Nov 2025, May 2025
    (P1 writing paper + P2 reading text/question booklets + listening
    booklets [audio=missing] + all markschemes)  [brilliantlearning]
  - English A Language & Literature: May 2026 (era eng-2026) +
    Nov 2025 / May 2025 (era eng-2021)  [xtremepape.rs]

German B/ab + Hindi B/A-Lit are INVENTORY-ONLY here (no downloads):
candidates + gaps are written to inventory_german_hindi.json.

Explicit exclusions (syllabus-map/languages.md traps): MYP
*-la-emergent/capable/proficient markschemes, medium-language papers,
English B / ab initio, other-language A courses, prediction exams.

Output: data/mapping/languages/batch1_targets.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import (ERA_ENG2021, ERA_ENG2026, ERA_LANG2020, MAPPING_DIR,
                    SESSIONS, SESSION_ORDER, classify_french,
                    find_by_name, q, xtreme_english_ll_rows)

SESSION_ERA_EN = {"m26": ERA_ENG2026, "n25": ERA_ENG2021, "m25": ERA_ENG2021}


def french_targets() -> list[dict]:
    out = []
    for sess in SESSION_ORDER:
        for course_slug, pat in (("french-b", "%french_b%"),
                                 ("french-ab", "%french_ab_initio%")):
            rows = q(
                "SELECT url, source, name, size FROM remote_files "
                "WHERE source='brilliantlearning' AND name LIKE ? AND "
                "name LIKE ? ORDER BY name",
                (f"{sess}-%", pat.replace("%", "", 1) if False else f"{sess}-%{pat.strip('%')}%"))
            for r in rows:
                c = classify_french(r["name"])
                if not c:
                    continue
                # exclusion guard (MYP emergent/capable/proficient traps)
                if re.search(r"emergent|capable|proficient", r["name"], re.I):
                    continue
                out.append({
                    "url": r["url"], "name": r["name"], "size": r["size"],
                    "source": "brilliantlearning",
                    "course_slug": c["course_slug"], "course": c["course"],
                    "level": c["level"], "paper": c["paper"], "tz": c["tz"],
                    "session": c["session"], "era": ERA_LANG2020,
                    "role": c["role"], "part": c["part"],
                })
    return out


def english_targets() -> list[dict]:
    out = []
    dirs = {"m26": "May 2026", "n25": "November 2025", "m25": "May 2025"}
    for sess in SESSION_ORDER:
        seen = set()  # per-session: same filenames recur in every session dir
        rows = xtreme_english_ll_rows(dirs[sess])
        for r in rows:
            n = r["name"]
            if n in seen:
                continue
            seen.add(n)
            m_tz = re.search(r"_(TZ[123])_", n)
            tz = m_tz.group(1) if m_tz else ""
            m_p = re.search(r"paper_(\d)", n)
            if not m_p:
                continue
            paper = m_p.group(1)
            is_ms = "markscheme" in n.lower()
            if "_HLSL" in n:
                level = "HL/SL"
            else:
                m_lvl = re.search(r"_(HL|SL)\.pdf$", n)
                level = m_lvl.group(1) if m_lvl else "HL/SL"
            out.append({
                "url": r["url"], "name": n, "size": r["size"] or "",
                "source": "xtreme",
                "course_slug": "english-ll", "course": "English A Lang & Lit",
                "level": level, "paper": paper, "tz": tz,
                "session": SESSIONS[sess], "era": SESSION_ERA_EN[sess],
                "role": "markscheme" if is_ms else "paper",
                "part": "paper",
            })
    return out


def german_hindi_inventory() -> dict:
    """Inventory-only: list candidates + gaps, download nothing."""
    inv: dict = {"note": "inventory only — no downloads in batch 1",
                 "german": {"m26": [], "n25": [], "m25": [],
                            "gaps": ["German ab initio: Nov sessions missing "
                                     "after Nov 2020 (syllabus-map gap) — "
                                     "confirmed absent in local index for "
                                     "Nov 2025; no May 2026 ab P1/P2 rows "
                                     "either, listening only"],
                            "source": "xtremepape.rs (BL has no German)"},
                 "hindi": {"m26": [], "m25": [],
                           "gaps": ["Hindi B: May-only sessions (no Nov "
                                    "anywhere) — matches map",
                                    "Hindi ab initio does not exist (map)"],
                           "source": "brilliantlearning"}}
    for sess, d in (("m26", "May 2026"), ("n25", "November 2025"),
                    ("m25", "May 2025")):
        rows = q(
            "SELECT name, size, url FROM remote_files WHERE source='xtreme' "
            "AND parent LIKE ? AND name LIKE '%erman%' AND "
            "(name LIKE '%paper%' OR name LIKE '%listening%' OR "
            "name LIKE '%comprehension%') ORDER BY name",
            (f"%{d} Examination Session/Language acquisition%",))
        for r in rows:
            if re.search(r"emergent|capable|proficient", r["name"], re.I):
                continue
            inv["german"][sess].append(
                {"name": r["name"], "size": r["size"], "url": r["url"]})
    for sess in ("m26", "m25"):
        rows = q(
            "SELECT name, size, url FROM remote_files WHERE "
            "source='brilliantlearning' AND name LIKE ? AND "
            "(name LIKE '%hindi_b%' OR name LIKE '%hindi_a%') "
            "AND name NOT LIKE '%emergent%' ORDER BY name",
            (f"{sess}-%",))
        for r in rows:
            inv["hindi"][sess].append(
                {"name": r["name"], "size": r["size"], "url": r["url"]})
    # hindi n25 check (expected absent)
    n25 = q("SELECT name FROM remote_files WHERE source='brilliantlearning' "
            "AND name LIKE 'n25-%hindi%'")
    inv["hindi"]["gaps"].append(
        f"Nov 2025 Hindi rows in index: {len(n25)}"
        + (" (none — May-only confirmed)" if not n25 else ""))
    return inv


def main() -> None:
    MAPPING_DIR.mkdir(parents=True, exist_ok=True)
    fr = french_targets()
    en = english_targets()
    inv = german_hindi_inventory()
    targets = fr + en
    out = {"batch": "languages-batch-1",
           "order": "recent -> older (May 2026, Nov 2025, May 2025)",
           "targets": targets}
    (MAPPING_DIR / "batch1_targets.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False))
    (MAPPING_DIR / "inventory_german_hindi.json").write_text(
        json.dumps(inv, indent=1, ensure_ascii=False))

    # per course x session counts
    counts: dict[tuple[str, str], int] = {}
    for t in targets:
        counts[(t["course_slug"], t["session"])] = \
            counts.get((t["course_slug"], t["session"]), 0) + 1
    print(f"targets: {len(targets)} files "
          f"(french {len(fr)}, english {len(en)})")
    for k in sorted(counts):
        print(f"  {k[0]:<10} {k[1]}: {counts[k]}")
    for course in ("german", "hindi"):
        per = {s: len(inv[course].get(s, [])) for s in ("m26", "n25", "m25")
               if s in inv[course]}
        print(f"inventory-only {course}: {per}")


if __name__ == "__main__":
    main()
