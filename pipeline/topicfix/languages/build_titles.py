#!/usr/bin/env python3
"""Build human-readable topic titles for Languages from master topic codes.

Scope (this lane ONLY writes these outputs):
  - data/topicfix/languages_titles.json        {subject: {code: title}}
  - data/topicfix/languages_corrections.jsonl  proposed record-level code fixes
  - data/topicfix/languages_SUMMARY.md         counts, format, samples, odd codes

Read-only input:
  - data/master/questions.jsonl  (never modified)

Why: site/tools/convert_master.py `topic_entry()` falls back to
`{"code": code, "title": code}` for every non-Economics/Maths subject, so the
deployed site shows raw faceted codes (e.g. "en.all.hl.p1.tt-advertisement.02")
duplicated as both code and title. This script generates the title map that
the merge lane can consume in `topic_entry()`; it does not touch master/site.

Deterministic: fixed subject order, sorted codes, no timestamps/randomness.
Rerunning on the same master produces identical files.

Title format (ONE consistent format for every subject):

    <Level> · Paper <N> · <decoded facet> [— <tail>]

  Level    code segment hl->HL, sl->SL, hs->HL/SL (English `hs` = shared HL/SL)
  English P1 (Lang&Lit text type / Literature form):
      en[.ll].<level>.p1.tt-<text-type>.<seq>   (en.all.* spelling)
      en.ll.<level>.p1.<bare-text-type>.<seq>   (en.ll.* spelling, no `tt-`)
      en.alit.hs.p1.<form>.<seq>
        -> "HL · Paper 1 · Advertisement — Text 2"
           "HL/SL · Paper 1 · Blog entry / concert review — Text 2"
           "HL/SL · Paper 1 · Fiction — Text 1"
      Text-type decoding: strip `tt-`, "-/-" -> " / ", "-" -> " ",
      capitalise first letter; `nonfiction` -> `Non-fiction`.
      Trailing numeric seq -> "— Text <seq as int>" (never raw ".02").
      Placeholder segment `unknown` is resolved from the record facets
      (`facets.text_type`, majority vote across records carrying that code)
      -> e.g. en.all.hl.p1.unknown.01 becomes "... · Advertisement — Text 1".
  English P2:
      en...p2.q<N>
        -> "HL · Paper 2 · Comparative essay — question 2"
  French B P1 writing:
      fr.b.<level>.p1.wrt.<ThemeLetter>.task<X>
        -> "HL · Paper 1 · Writing · Theme A Identities — Task B"
  French ab initio P1 writing (prescribed topic <ThemeLetter><TopicNo>):
      fr.ab.sl.p1.wrt.<A1|B4|...>.task<Xn>
        -> "SL · Paper 1 · Writing · Theme B Experiences · Topic 4 — Task A3"
      (syllabus-map/languages.md gives the five theme labels but no names
      for the numbered prescribed topics, so the topic stays numeric.)
  French B / ab initio P2 receptive:
      fr.<b|ab>.<level>.p2.<read|lis>.<ThemeLetter>.<seq>
        -> "HL · Paper 2 · Reading · Theme C Human ingenuity — Text 2"
           "SL · Paper 2 · Listening · Theme E Sharing the planet — Text 3"
      Unknown theme letter (X) -> "Theme X (unclassified)".

Themes (syllabus-map/languages.md): A Identities, B Experiences,
C Human ingenuity, D Social organization, E Sharing the planet.

Corrections (languages_corrections.jsonl, schema aligned with the existing
data/mapping/*/*_topic_corrections.jsonl lanes:
{id, subject, course, old_codes, new_codes, confidence, rationale}).
Only record-level code defects detectable from facets/q_no are proposed —
nothing is applied here:
  1. `unknown` English P1 text-type segment -> tt-<facets.text_type slug>.
  2. P1 code sequence != q_no text position (en.all convention: seq is the
     paper text position) -> renumbered seq. Confidence "med": the ll/alit
     lanes may have used seq as a per-type counter instead.
Unresolved items with no facet evidence (French ab initio listening
Theme X) get NO correction row; they are listed in the SUMMARY instead.

Validation (asserted, printed): per-subject record/distinct-code counts,
empty topic_codes (unmapped) must be 0, titles cover 100% of distinct
master codes exactly (no missing, no extras), no title equals its code.
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # ib-questionbank/
MASTER = ROOT / "data" / "master" / "questions.jsonl"
OUT_DIR = ROOT / "data" / "topicfix"
TITLES_PATH = OUT_DIR / "languages_titles.json"
CORRECTIONS_PATH = OUT_DIR / "languages_corrections.jsonl"
SUMMARY_PATH = OUT_DIR / "languages_SUMMARY.md"

# Verbatim master subject spellings, fixed order.
SUBJECTS = [
    "English A Lang & Lit",
    "English A: Language & Literature",
    "English A: Literature",
    "French B",
    "French ab initio",
]

LEVELS = {"hl": "HL", "sl": "SL", "hs": "HL/SL"}
THEMES = {
    "A": "Identities",
    "B": "Experiences",
    "C": "Human ingenuity",
    "D": "Social organization",
    "E": "Sharing the planet",
}
SPECIAL_WORDS = {"nonfiction": "Non-fiction"}

# Representative before -> after samples for the SUMMARY (10 codes).
SAMPLE_CODES = [
    ("English A Lang & Lit", "en.all.hl.p1.tt-advertisement.02"),
    ("English A Lang & Lit", "en.all.hl.p1.tt-blog-entry-/-concert-review.02"),
    ("English A Lang & Lit", "en.all.hl.p1.unknown.01"),
    ("English A Lang & Lit", "en.all.hl.p2.q2"),
    ("English A: Literature", "en.alit.hs.p1.poetry.01"),
    ("French B", "fr.b.hl.p1.wrt.A.taskB"),
    ("French B", "fr.b.hl.p2.read.C.02"),
    ("French B", "fr.b.sl.p2.lis.E.03"),
    ("French ab initio", "fr.ab.sl.p1.wrt.B4.taskA3"),
    ("French ab initio", "fr.ab.sl.p2.read.B.03"),
]


def prettify(segment):
    """Code segment -> title words: 'blog-entry-/-concert-review' ->
    'Blog entry / concert review'; 'nonfiction' -> 'Non-fiction'."""
    if segment in SPECIAL_WORDS:
        return SPECIAL_WORDS[segment]
    words = segment.replace("-/-", " / ").replace("-", " ")
    return words[:1].upper() + words[1:] if words else words


def slugify_text_type(text_type):
    """Facet text_type -> code slug, inverse of prettify:
    'Blog entry / Concert review' -> 'blog-entry-/-concert-review'."""
    s = text_type.strip().lower().replace(" / ", "-/-").replace(" ", "-")
    return re.sub(r"-{2,}", "-", s)


def decode_title(code, facet_text_type=None):
    """Decode one faceted code into its human-readable title."""
    parts = code.split(".")
    if code.startswith("en."):
        level = LEVELS[parts[2]]
        paper = parts[3]
        if paper == "p2":
            m = re.fullmatch(r"q(\d+)", parts[4])
            if not m or len(parts) != 5:
                raise ValueError("unrecognised English P2 code: %s" % code)
            return "%s · Paper 2 · Comparative essay — question %s" % (
                level, int(m.group(1)))
        if paper == "p1":
            if not re.fullmatch(r"\d+", parts[-1]) or len(parts) != 6:
                raise ValueError("unrecognised English P1 code: %s" % code)
            segment = parts[4]
            if segment.startswith("tt-"):
                segment = segment[3:]
            if segment == "unknown":
                # Placeholder: resolve from record facets if available.
                label = prettify(slugify_text_type(facet_text_type)) \
                    if facet_text_type else "Unknown text type"
            else:
                label = prettify(segment)
            return "%s · Paper 1 · %s — Text %d" % (
                level, label, int(parts[-1]))
        raise ValueError("unrecognised English paper in code: %s" % code)

    if code.startswith("fr."):
        level = LEVELS[parts[2]]
        paper = parts[3]
        if paper == "p1" and parts[4] == "wrt":
            head, task = parts[5], parts[6]
            if len(parts) != 7 or not task.startswith("task"):
                raise ValueError("unrecognised French P1 code: %s" % code)
            task_label = "Task " + task[4:]
            if parts[1] == "b":
                if head not in THEMES:
                    raise ValueError("unknown French B theme in code: %s" % code)
                return "%s · Paper 1 · Writing · Theme %s %s — %s" % (
                    level, head, THEMES[head], task_label)
            if parts[1] == "ab":
                m = re.fullmatch(r"([A-E])(\d+)", head)
                if not m:
                    raise ValueError("bad ab initio prescribed topic: %s" % code)
                theme_letter, topic_no = m.group(1), int(m.group(2))
                return ("%s · Paper 1 · Writing · Theme %s %s · Topic %d — %s"
                        % (level, theme_letter, THEMES[theme_letter],
                           topic_no, task_label))
            raise ValueError("unrecognised French course in code: %s" % code)
        if paper == "p2" and parts[4] in ("read", "lis"):
            if len(parts) != 7 or not re.fullmatch(r"\d+", parts[6]):
                raise ValueError("unrecognised French P2 code: %s" % code)
            skill = "Reading" if parts[4] == "read" else "Listening"
            theme = parts[5]
            theme_str = ("Theme %s %s" % (theme, THEMES[theme])) \
                if theme in THEMES else "Theme %s (unclassified)" % theme
            return "%s · Paper 2 · %s · %s — Text %d" % (
                level, skill, theme_str, int(parts[6]))
        raise ValueError("unrecognised French code: %s" % code)

    raise ValueError("unrecognised languages topic code: %s" % code)


def main():
    rows = [json.loads(l) for l in MASTER.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    lang_rows = [r for r in rows if (r.get("subject") or "") in SUBJECTS]

    # Per-subject distinct codes, occurrences, empty-code (unmapped) scan,
    # and facet text_type votes for placeholder (`unknown`) codes.
    codes_by_subject = {s: Counter() for s in SUBJECTS}
    records_by_subject = Counter()
    empty_by_subject = Counter()
    facet_votes = defaultdict(Counter)          # (subject, code) -> Counter
    for r in lang_rows:
        subject = r["subject"]
        records_by_subject[subject] += 1
        topic_codes = r.get("topic_codes") or []
        if not topic_codes:
            empty_by_subject[subject] += 1
        for code in topic_codes:
            codes_by_subject[subject][code] += 1
            text_type = (r.get("facets") or {}).get("text_type")
            if text_type:
                facet_votes[(subject, code)][text_type] += 1

    unmapped = sum(empty_by_subject.values())
    print("records=%d unmapped_empty=%d" % (len(lang_rows), unmapped))
    for subject in SUBJECTS:
        print("  %-38s records=%3d distinct_codes=%2d occurrences=%3d empty=%d"
              % (subject, records_by_subject[subject],
                 len(codes_by_subject[subject]),
                 sum(codes_by_subject[subject].values()),
                 empty_by_subject[subject]))
    assert unmapped == 0, \
        "empty topic_codes present; assign via facets before building titles"

    # ---- titles ------------------------------------------------------
    titles = {}
    for subject in SUBJECTS:
        titles[subject] = {}
        for code in sorted(codes_by_subject[subject]):
            votes = facet_votes.get((subject, code))
            facet_text_type = None
            if votes:
                facet_text_type = sorted(
                    votes.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            title = decode_title(code, facet_text_type)
            assert title and title != code, (subject, code, title)
            titles[subject][code] = title

    # Coverage: exactly the distinct master codes, 100%.
    for subject in SUBJECTS:
        master_codes = set(codes_by_subject[subject])
        title_codes = set(titles[subject])
        assert master_codes == title_codes, (
            subject, "missing=%s extra=%s" % (
                sorted(master_codes - title_codes),
                sorted(title_codes - master_codes)))
    total_codes = sum(len(titles[s]) for s in SUBJECTS)
    print("coverage: %d/%d distinct codes titled (100%%)" % (total_codes, total_codes))

    # ---- corrections (proposed only; master untouched) ---------------
    corrections = []
    seq_mismatches = []                            # (subject, id, code, q_no)
    for r in lang_rows:
        subject = r["subject"]
        q_no = str(r.get("q_no") or "")
        text_m = re.fullmatch(r"text(\d+)", q_no, re.I)
        for code in r.get("topic_codes") or []:
            parts = code.split(".")
            if "unknown" in parts:
                text_type = (r.get("facets") or {}).get("text_type")
                if not text_type:
                    continue                       # no evidence; SUMMARY only
                new_code = code.replace(
                    ".unknown.", ".tt-%s." % slugify_text_type(text_type), 1)
                corrections.append({
                    "id": r["id"], "subject": subject,
                    "course": r.get("course") or "",
                    "old_codes": [code], "new_codes": [new_code],
                    "confidence": "high",
                    "rationale": (
                        "placeholder text-type segment 'unknown'; "
                        "facets.text_type=%r (q_no=%s, paper %s); "
                        "renumbered tt- code keeps seq .%s"
                        % (text_type, q_no, r.get("paper"), parts[-1])),
                })
                continue
            if text_m and re.fullmatch(r"\d+", parts[-1]):
                seq, q_seq = int(parts[-1]), int(text_m.group(1))
                if seq != q_seq:
                    new_code = code[: -len(parts[-1])] + "%02d" % q_seq
                    seq_mismatches.append((subject, r["id"], code, q_no))
                    corrections.append({
                        "id": r["id"], "subject": subject,
                        "course": r.get("course") or "",
                        "old_codes": [code], "new_codes": [new_code],
                        "confidence": "med",
                        "rationale": (
                            "code seq .%s != q_no %s; en.all convention is "
                            "seq = paper text position, so renumber to .%02d; "
                            "title follows the current code seq until the "
                            "merge lane applies this" % (parts[-1], q_no, q_seq)),
                    })
    corrections.sort(key=lambda c: (c["subject"], c["id"], c["old_codes"]))
    # Proposed new codes must not collide with existing distinct codes.
    for c in corrections:
        for new_code in c["new_codes"]:
            assert new_code not in codes_by_subject[c["subject"]], (
                "correction collides with existing code", c, new_code)

    # ---- write outputs -----------------------------------------------
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TITLES_PATH.write_text(
        json.dumps(titles, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    CORRECTIONS_PATH.write_text(
        "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in corrections),
        encoding="utf-8")

    # ---- summary -------------------------------------------------------
    samples = [(s, c) for s, c in SAMPLE_CODES if c in titles.get(s, {})]
    if len(samples) < 10:                          # master drift: top up sorted
        have = set(samples)
        for s in SUBJECTS:
            for c in sorted(titles[s]):
                if len(samples) >= 10:
                    break
                if (s, c) not in have:
                    samples.append((s, c)); have.add((s, c))
    samples = samples[:10]

    en_old = records_by_subject["English A Lang & Lit"]
    en_new = records_by_subject["English A: Language & Literature"]

    lines = []
    lines.append("# Languages topic titles — SUMMARY")
    lines.append("")
    lines.append("Generated by `pipeline/topicfix/languages/build_titles.py` from")
    lines.append("`data/master/questions.jsonl` (read-only; master/site/deploy untouched).")
    lines.append("Outputs: `data/topicfix/languages_titles.json`,")
    lines.append("`data/topicfix/languages_corrections.jsonl`, this summary.")
    lines.append("")
    lines.append("Problem: `site/tools/convert_master.py` `topic_entry()` returns")
    lines.append("`title == code` for Languages, so deployed rows show the raw faceted")
    lines.append("code duplicated as the title. The titles JSON is the lookup the merge")
    lines.append("lane should wire in (`titles[subject][code]`, fallback: code).")
    lines.append("")
    lines.append("## Title format (one consistent format)")
    lines.append("")
    lines.append("`<Level> · Paper <N> · <decoded facet>[ — <tail>]`, level from the")
    lines.append("code segment (`hl`→HL, `sl`→SL, `hs`→HL/SL shared). Rules:")
    lines.append("")
    lines.append("- English P1: text type / Literature form prettified (`tt-` stripped,")
    lines.append("  `-/-`→` / `, `-`→space, first letter capitalised, `nonfiction`→`Non-fiction`),")
    lines.append("  then `— Text <seq>` (raw `.02` never shown). Placeholder `unknown`")
    lines.append("  resolves from `facets.text_type`.")
    lines.append("- English P2: `Comparative essay — question <N>`.")
    lines.append("- French B P1: `Writing · Theme <L> <label> — Task <X>`; ab initio P1:")
    lines.append("  `Writing · Theme <L> <label> · Topic <n> — Task <Xn>` (prescribed-topic")
    lines.append("  names are not in syllabus-map/languages.md, so the topic number stays).")
    lines.append("- French P2: `Reading|Listening · Theme <L> <label> — Text <seq>`;")
    lines.append("  unknown theme letter → `Theme X (unclassified)`.")
    lines.append("- Themes: A Identities · B Experiences · C Human ingenuity ·")
    lines.append("  D Social organization · E Sharing the planet.")
    lines.append("")
    lines.append("## Counts and coverage")
    lines.append("")
    lines.append("| Subject (verbatim master spelling) | Records | Distinct codes | Code occurrences | Empty/unmapped |")
    lines.append("|---|---:|---:|---:|---:|")
    for subject in SUBJECTS:
        lines.append("| %s | %d | %d | %d | %d |" % (
            subject, records_by_subject[subject], len(codes_by_subject[subject]),
            sum(codes_by_subject[subject].values()), empty_by_subject[subject]))
    lines.append("| **Total** | **%d** | **%d** | **%d** | **%d** |" % (
        sum(records_by_subject.values()), total_codes,
        sum(sum(codes_by_subject[s].values()) for s in SUBJECTS), unmapped))
    lines.append("")
    lines.append("Code occurrences exceed records for `English A Lang & Lit` because its")
    lines.append("shared HL/SL Paper 2 records carry both `en.all.hl.p2.qN` and")
    lines.append("`en.all.sl.p2.qN` codes (%d such dual-coded records)." % (
        sum(1 for r in lang_rows if r["subject"] == "English A Lang & Lit"
            and len(r.get("topic_codes") or []) > 1)))
    lines.append("")
    lines.append("Coverage verified programmatically in the script (exact set equality")
    lines.append("per subject, no title empty or equal to its code): **%d/%d = 100%%**." % (
        total_codes, total_codes))
    lines.append("Empty/unmapped `topic_codes`: **0** (no facet-based assignment needed).")
    lines.append("")
    lines.append("## Samples (before → after)")
    lines.append("")
    lines.append("| Subject | Code (before: title == code) | Title (after) |")
    lines.append("|---|---|---|")
    for subject, code in samples:
        lines.append("| %s | `%s` | %s |" % (subject, code, titles[subject][code]))
    lines.append("")
    lines.append("## Remaining odd codes")
    lines.append("")
    lines.append("- `en.all.hl.p1.unknown.01` (English A Lang & Lit, 1 record): placeholder")
    lines.append("  text-type segment. Title resolves via `facets.text_type=Advertisement`")
    lines.append("  → `%s`; a code correction to `en.all.hl.p1.tt-advertisement.01` is" % (
        titles["English A Lang & Lit"]["en.all.hl.p1.unknown.01"]))
    lines.append("  proposed in the corrections file (not applied).")
    lines.append("- `fr.ab.sl.p2.lis.X.01` (French ab initio, 1 record): theme `X`,")
    lines.append("  `theme_label=None` — title is `%s`." % (
        titles["French ab initio"]["fr.ab.sl.p2.lis.X.01"]))
    lines.append("  No correction proposed: resolving the theme needs listening-content")
    lines.append("  inference (syllabus-map: store confidence), not facets.")
    lines.append("- P1 sequence ≠ `q_no` text position (%d records; title follows the" % (
        len(seq_mismatches)))
    lines.append("  code seq, corrections propose renumbering — see corrections file):")
    for subject, rid, code, q_no in sorted(seq_mismatches):
        lines.append("  - `%s` — %s (`q_no=%s`)" % (code, rid, q_no))
    bare = sorted(c for c in titles["English A: Language & Literature"]
                  if ".p1." in c and ".tt-" not in c)
    lines.append("- `en.ll.*` P1 codes use bare text-type segments (no `tt-` prefix),")
    lines.append("  unlike `en.all.*.tt-…`; titles decode both identically. Bare codes:")
    for code in bare:
        lines.append("  - `%s` → %s" % (code, titles["English A: Language & Literature"][code]))
    lines.append("  Cosmetic inconsistency only — no code correction proposed.")
    lines.append("- English course segment also splits (`en.all.*` in `English A Lang & Lit`")
    lines.append("  vs `en.ll.*` in `English A: Language & Literature`, incl. `hs` vs")
    lines.append("  `hl`/`sl` level segments for P2). Titles are keyed by verbatim master")
    lines.append("  subject + code, so both spellings are covered as-is.")
    lines.append("")
    lines.append("## Duplicate English subject-name split (merge-lane issue, not fixed here)")
    lines.append("")
    lines.append("Master carries the same course under two spellings: `English A Lang & Lit`")
    lines.append("(%d records, `en.all.*` codes) and `English A: Language & Literature`" % en_old)
    lines.append("(%d records, `en.ll.*` codes). `convert_master.py` already maps both to" % en_new)
    lines.append("site subject `english-a`, so the split is invisible on the deployed site")
    lines.append("except through these codes. Records are NOT renamed by this lane; the")
    lines.append("merge lane should unify the subject spelling and reconcile the")
    lines.append("`en.all`/`en.ll` code schemes, then rerun this script.")
    lines.append("")
    lines.append("## Corrections proposed (%d, not applied)" % len(corrections))
    lines.append("")
    lines.append("`data/topicfix/languages_corrections.jsonl` — schema")
    lines.append("`{id, subject, course, old_codes, new_codes, confidence, rationale}`")
    lines.append("(aligned with `data/mapping/*/*_topic_corrections.jsonl`):")
    lines.append("")
    for c in corrections:
        lines.append("- `%s` (%s): `%s` → `%s` [%s] — %s" % (
            c["id"], c["subject"], c["old_codes"][0], c["new_codes"][0],
            c["confidence"], c["rationale"]))
    lines.append("")
    lines.append("No proposed `new_code` collides with an existing distinct code")
    lines.append("(asserted in the script). Apply in the merge lane, then rerun:")
    lines.append("")
    lines.append("```sh")
    lines.append("python3 pipeline/topicfix/languages/build_titles.py")
    lines.append("```")
    lines.append("")
    SUMMARY_PATH.write_text("\n".join(lines), encoding="utf-8")

    print("wrote %s (%d subjects, %d titles)" % (TITLES_PATH, len(titles), total_codes))
    print("wrote %s (%d corrections, %d seq mismatches)"
          % (CORRECTIONS_PATH, len(corrections), len(seq_mismatches)))
    print("wrote %s" % SUMMARY_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
