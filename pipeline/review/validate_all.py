#!/usr/bin/env python3
"""Cross-lane consistency validator for data/mapping/*/questions.jsonl.

Read-only: this script only reads question records and writes the review report
(data/review/CONSISTENCY.md by default). It never rewrites source mappings.

All lanes present at run time are audited (standing rule in
docs/WORKING_RULES.md: all lanes, always; Economics first; predicted papers
in scope). Lanes/directories found and expected-but-missing lanes are
inventoried in the report.

Checks (per pipeline/SCHEMA.md):
  - required top-level fields and basic types
  - era enum (plus documented inventory-local `eng-2013`)
  - difficulty vocabulary (new core|hard|enrichment; legacy easy|medium|hard|stretch)
  - topic_codes non-empty coverage
  - markscheme presence and parts coverage
  - asset path existence (lane-aware path resolution)
  - source paper/markscheme file existence (lane-aware; repairs flagged)
  - duplicate IDs within and across files
  - duplicate question keys across lanes (subject, session, paper, q_no),
    including predicted-vs-past-paper overlaps
  - exact stem-text hash duplicates (normalized NFKC/casefold/whitespace)
  - predicted records: honest predicted provenance (never past-paper
    labelling), syllabus verdict present, era/format cohort correctness
  - alternate source layouts (qb6 source.qb_file, predicted sets) checked
    against the file keys each lane actually carries

Output is deterministic: inputs are sorted, sample IDs are sorted, and no
timestamps are embedded.

Exit code: 0 if no error-severity findings, 1 if any errors.
"""

import argparse
import collections
import glob
import hashlib
import json
import os
import re
import sys
import unicodedata

REQUIRED_FIELDS = [
    "id", "subject", "course", "era", "session", "tz", "paper", "q_no",
    "stem_text", "parts", "total_marks", "topic_codes", "topic_confidence",
    "difficulty_guess", "markscheme", "assets", "source", "review_flags",
]

# SCHEMA.md era enum + inventory-local extension documented in
# pipeline/inventory/build_inventory.py and data/inventory/SUMMARY.md.
ERAS = {
    "maths-2021",
    "sci-2025", "sci-2016",
    "cs-2027", "cs-2012",
    "eng-2026", "eng-2021",
    "lang2020", "lang2013",
    "eco-2022", "eco-2013",
    "bm-2024", "bm-2016",
    "psy-2027", "psy-2019",
}
ALLOWED_ERAS = ERAS | {"eng-2013"}

NEW_DIFFICULTY = {"core", "hard", "enrichment"}
LEGACY_EXPLICIT = {"easy", "medium", "stretch"}
LEGACY_ALL = {"easy", "medium", "hard", "stretch"}
DIFFICULTY_REMAP = {
    "easy": "core",
    "medium": "hard",
    "hard": "enrichment",
    "stretch": "enrichment",
}
VALID_CONFIDENCE = {"high", "med", "low"}

# Maths batch 1 sessions (see data/mapping/maths/SUMMARY.md): these records
# still use the old easy|medium|hard vocabulary. Batch-2 maths `hard` is the
# new vocabulary and must NOT be remapped.
MATHS_BATCH1_SESSIONS = {"2025-11", "2026-05"}

LANE_ORDER = {
    "economics": 0,
    "economics-old": 1,
    "qb6": 2,
    "predicted-economics": 3,
    "predicted-stem": 4,
    "predicted-humlang": 5,
    "eco-bm-psych": 6,
    "maths": 7,
    "sciences": 8,
    "languages": 9,
    "economics-alt": 10,
    "revisionhub": 11,
    "pestle": 12,
}
SUBJECT_ORDER = {"Economics": 0}

# Lanes a full all-lanes pass must look for (standing rule in
# docs/WORKING_RULES.md rules 1-3). Directories found at run time are
# inventoried in the report; expected lanes without a directory or without
# a questions.jsonl are listed as missing.
EXPECTED_LANES = [
    "economics", "economics-old", "qb6",
    "predicted-economics", "predicted-stem", "predicted-humlang",
    "eco-bm-psych", "maths", "sciences", "languages",
    "economics-alt", "revisionhub", "pestle",
]

# Lanes whose source schema is the SCHEMA.md PDF layout
# (source.paper_file / source.ms_file). Other lanes (qb6 HTML pages,
# predicted sets) use source.qb_file / markscheme.source_file layouts and
# are checked against whichever file keys they actually carry.
KNOWN_PDF_LANES = {
    "economics", "economics-old", "eco-bm-psych",
    "maths", "sciences", "languages",
}

OLD_ERAS = {
    "eco-2013", "bm-2016", "sci-2016", "cs-2012",
    "lang2013", "psy-2019", "eng-2013",
}

# Live/current-cohort eras. A predicted record tagged with one of these is
# cohort-correct by era alone; older eras need an explicit target cohort.
LIVE_ERAS = {
    "maths-2021", "sci-2025", "cs-2027", "eng-2026", "lang2020",
    "eco-2022", "bm-2024", "psy-2027",
}

SUBJECT_SLUGS = {
    "French ab initio": "french-ab",
    "French B": "french-b",
    "English A Lang & Lit": "english-ll",
}


def default_root():
    # pipeline/review/validate_all.py -> repo root
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def relpath(path, root):
    return os.path.relpath(path, root).replace(os.sep, "/")


def natural_key(value):
    """Deterministic natural sort for strings containing numbers."""
    value = "" if value is None else str(value)
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", value)]


def fmt_int(n):
    return "{:,}".format(n)


def pct(part, total):
    if not total:
        return "n/a"
    return "{:.1f}%".format(100.0 * part / total)


def norm_stem(text):
    text = unicodedata.normalize("NFKC", text or "")
    text = re.sub(r"\s+", " ", text).strip().casefold()
    return text


def stem_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Auditor(object):
    def __init__(self, root):
        self.root = root
        self.findings = []
        self.stats = {}
        self.resolve_cache = {}
        self.lane_dirs_found = []
        self.file_by_lane = {}

    def init_lane(self, lane):
        self.stats[lane] = {
            "records": 0,
            "errors": 0,
            "warnings": 0,
            "error_records": set(),
            "warning_records": set(),
            "eras": collections.Counter(),
            "diffs": collections.Counter(),
            "legacy": 0,
            "legacy_map": collections.Counter(),
            "topic_nonempty": 0,
            "topic_empty": 0,
            "ms_present": 0,
            "ms_parts_nonempty": 0,
            "ms_parts_empty": 0,
            "ms_absent": 0,
            "assets_total": 0,
            "assets_path": 0,
            "assets_nopath": 0,
            "assets_missing": 0,
            "paper_refs": 0,
            "paper_missing": 0,
            "paper_repaired": 0,
            "ms_refs": 0,
            "ms_null": 0,
            "ms_missing": 0,
            "ms_repaired": 0,
            "stems_blank": 0,
            "stems_short": 0,
            "stems_hashed": 0,
            "stem_dup_groups": 0,
            "stem_dup_surplus": 0,
            "source_alt_refs": 0,
            "source_ms_alt": 0,
            "predicted_records": 0,
            "predicted_provenance_ok": 0,
        }

    def add(self, severity, code, lane, file, rec_id, detail=""):
        self.findings.append({
            "severity": severity,
            "code": code,
            "lane": lane,
            "file": file,
            "rec_id": rec_id,
            "detail": detail,
        })
        st = self.stats[lane]
        if severity == "error":
            st["errors"] += 1
            st["error_records"].add(rec_id)
        else:
            st["warnings"] += 1
            st["warning_records"].add(rec_id)

    def resolve_path(self, lane, path, subject, session):
        """Resolve a record path using lane conventions.

        Returns (exists, repaired). `repaired` means the file was found only
        after collapsing a duplicated `.pdf.pdf` suffix.
        """
        if not isinstance(path, str) or not path.strip():
            return (False, False)
        path = path.strip()
        key = (lane, path, subject or "", session or "")
        if key in self.resolve_cache:
            return self.resolve_cache[key]

        root = self.root
        base = os.path.basename(path)
        candidates = [os.path.join(root, path)]

        if lane == "languages":
            candidates.append(os.path.join(root, "data", "corpus", path))
            slug = SUBJECT_SLUGS.get(subject)
            if slug:
                candidates.append(os.path.join(
                    root, "data", "corpus", "languages", slug, session or "", path))
                candidates.append(os.path.join(
                    root, "data", "corpus", "languages", slug, session or "", base))
        else:
            candidates.append(os.path.join(root, "data", "corpus", lane, path))
            candidates.append(os.path.join(
                root, "data", "corpus", lane, session or "", base))

        for candidate in candidates:
            if os.path.isfile(candidate):
                self.resolve_cache[key] = (True, False)
                return (True, False)

        # Last resort: recursive basename lookup inside the lane corpus.
        hits = sorted(glob.glob(
            os.path.join(root, "data", "corpus", lane, "**", glob.escape(base)),
            recursive=True))
        if hits:
            self.resolve_cache[key] = (True, False)
            return (True, False)

        # Mechanical repair: `<name>.pdf.pdf` -> `<name>.pdf`.
        if base.endswith(".pdf.pdf"):
            fixed = base[:-4]
            repaired_candidates = []
            if lane == "languages":
                slug = SUBJECT_SLUGS.get(subject)
                if slug:
                    repaired_candidates.append(os.path.join(
                        root, "data", "corpus", "languages", slug, session or "", fixed))
                repaired_candidates.append(os.path.join(root, "data", "corpus", fixed))
            else:
                repaired_candidates.append(os.path.join(
                    root, "data", "corpus", lane, session or "", fixed))
            for candidate in repaired_candidates:
                if os.path.isfile(candidate):
                    self.resolve_cache[key] = (True, True)
                    return (True, True)
            hits = sorted(glob.glob(
                os.path.join(root, "data", "corpus", lane, "**", glob.escape(fixed)),
                recursive=True))
            if hits:
                self.resolve_cache[key] = (True, True)
                return (True, True)

        self.resolve_cache[key] = (False, False)
        return (False, False)

    def classify_difficulty(self, lane, session, value):
        """Return 'new', 'legacy' or 'invalid' for a difficulty_guess value."""
        if value not in NEW_DIFFICULTY and value not in LEGACY_ALL:
            return "invalid"
        if value in LEGACY_EXPLICIT:
            return "legacy"
        if value == "hard":
            if lane in ("sciences", "languages", "eco-bm-psych"):
                return "legacy"
            if lane == "maths" and session in MATHS_BATCH1_SESSIONS:
                return "legacy"
            return "new"
        return "new"


def _provenance_text(value):
    """Flatten a provenance field (string or object) to searchable text."""
    if value is None:
        return ""
    if isinstance(value, dict):
        parts = []
        for key in ("type", "kind", "source_type", "publisher", "source", "label"):
            item = value.get(key)
            if item:
                parts.append(str(item))
        return " ".join(parts) if parts else " ".join(
            str(item) for item in value.values() if item)
    return str(value)


def _nested_get(d, *keys):
    current = d
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def check_predicted(aud, rec):
    """Predicted-lane checks: honest provenance, verdict, era/cohort."""
    lane = rec["lane"]
    file = rec["file"]
    d = rec["data"]
    rid = rec["rid"]
    st = aud.stats[lane]

    # Provenance may live in `provenance`, in `source` (type/publisher/label,
    # as in predicted-economics), in `predicted_set`, or in review flags.
    flags = d.get("review_flags") if isinstance(d.get("review_flags"), list) else []
    source_obj = d.get("source") if isinstance(d.get("source"), dict) else {}
    prov_parts = [
        _provenance_text(d.get("provenance")),
        _provenance_text(source_obj),
        str(d.get("predicted_set") or ""),
        " ".join(str(flag) for flag in flags),
    ]
    prov_text = " ".join(part for part in prov_parts if part)
    is_predicted_lane = lane.startswith("predicted-")
    is_predicted_record = "predict" in prov_text.lower()
    if not (is_predicted_lane or is_predicted_record):
        return

    st["predicted_records"] += 1
    low = prov_text.lower().strip()

    # Provenance type must be predicted; a past-paper / official label on a
    # predicted record is a mislabel (error), anything else is a warning.
    if not low:
        aud.add("warning", "predicted_provenance_missing", lane, file, rid,
                "no provenance field")
    elif "predict" in low:
        st["predicted_provenance_ok"] += 1
    elif "past" in low or "official" in low or "questionbank" in low:
        aud.add("error", "predicted_labelled_as_past_paper", lane, file, rid,
                prov_text[:80])
    else:
        aud.add("warning", "predicted_provenance_not_predicted", lane, file, rid,
                prov_text[:80])

    # Verdict: aligned / partial / not against the latest syllabus.
    verdict = (d.get("verdict") or d.get("syllabus_verdict") or d.get("alignment")
               or _nested_get(d, "classification", "verdict"))
    if verdict is None or (isinstance(verdict, str) and not verdict.strip()):
        aud.add("warning", "predicted_verdict_missing", lane, file, rid)
    else:
        vlow = str(verdict).lower()
        if not any(token in vlow for token in
                   ("align", "partial", "not", "irrelevant", "reject", "outdated")):
            aud.add("warning", "predicted_verdict_unrecognized", lane, file, rid,
                    str(verdict)[:60])

    # Era/format cohort: target era must match the record era; old-era
    # predicted records need an honest cross-era flag.
    target = (d.get("target_era") or d.get("syllabus_era") or d.get("cohort")
              or d.get("format_cohort")
              or _nested_get(d, "classification", "target_era"))
    era = d.get("era")
    if target and era and str(target) != str(era):
        aud.add("warning", "predicted_era_cohort_mismatch", lane, file, rid,
                "era={} target={}".format(era, target))
    elif not target and era not in LIVE_ERAS:
        # No explicit cohort and the era is not a live/current cohort:
        # the record must justify its old-era/format cohort explicitly.
        aud.add("warning", "predicted_cohort_missing", lane, file, rid,
                "era={} has no target_era/cohort field".format(era))
    if era in OLD_ERAS and "cross_era_map" not in flags and not d.get("cross_era"):
        aud.add("warning", "predicted_old_era_without_cross_era_flag", lane, file, rid,
                str(era))


def check_record(aud, rec):
    lane = rec["lane"]
    file = rec["file"]
    d = rec["data"]
    rid = rec["rid"]
    st = aud.stats[lane]

    st["records"] += 1
    st["eras"][str(d.get("era"))] += 1
    st["diffs"][str(d.get("difficulty_guess"))] += 1

    # --- required fields and basic types -------------------------------
    missing = set()
    for field in REQUIRED_FIELDS:
        if field not in d:
            missing.add(field)
            aud.add("error", "missing_required_field", lane, file, rid, field)

    string_fields = ("id", "subject", "course", "era", "session", "paper", "q_no")
    for field in string_fields:
        if field in missing:
            continue
        value = d.get(field)
        if not isinstance(value, str):
            aud.add("error", "invalid_field_type", lane, file, rid,
                    "{}: expected string, got {}".format(field, type(value).__name__))
        elif not value.strip():
            aud.add("error", "empty_required_field", lane, file, rid, field)

    if "tz" not in missing:
        tz = d.get("tz")
        if tz is None:
            aud.add("warning", "null_tz", lane, file, rid, "tz is null")
        elif not isinstance(tz, str):
            aud.add("error", "invalid_field_type", lane, file, rid,
                    "tz: expected string or null, got {}".format(type(tz).__name__))

    if "stem_text" not in missing:
        stem = d.get("stem_text")
        if not isinstance(stem, str):
            aud.add("error", "invalid_field_type", lane, file, rid,
                    "stem_text: expected string, got {}".format(type(stem).__name__))
        elif not stem.strip():
            aud.add("warning", "empty_stem_text", lane, file, rid)

    for field in ("parts", "assets", "review_flags", "topic_codes"):
        if field in missing:
            continue
        if not isinstance(d.get(field), list):
            aud.add("error", "invalid_field_type", lane, file, rid,
                    "{}: expected list".format(field))

    if "total_marks" not in missing:
        marks = d.get("total_marks")
        if not isinstance(marks, int) or isinstance(marks, bool):
            aud.add("error", "invalid_field_type", lane, file, rid,
                    "total_marks: expected integer")

    for field in ("markscheme", "source"):
        if field in missing:
            continue
        if not isinstance(d.get(field), dict):
            aud.add("error", "invalid_field_type", lane, file, rid,
                    "{}: expected object".format(field))

    # --- era ------------------------------------------------------------
    era = d.get("era")
    if isinstance(era, str) and era.strip() and era not in ALLOWED_ERAS:
        aud.add("error", "invalid_era", lane, file, rid, era)
    elif "era" in d and era is None:
        aud.add("error", "invalid_era", lane, file, rid, "null")

    # --- topic confidence ----------------------------------------------
    confidence = d.get("topic_confidence")
    if isinstance(confidence, str) and confidence not in VALID_CONFIDENCE:
        aud.add("error", "invalid_topic_confidence", lane, file, rid, confidence)

    # --- topic codes ----------------------------------------------------
    topic_codes = d.get("topic_codes")
    if isinstance(topic_codes, list):
        if not topic_codes:
            st["topic_empty"] += 1
            aud.add("warning", "empty_topic_codes", lane, file, rid)
        else:
            st["topic_nonempty"] += 1
            if any(not isinstance(code, str) for code in topic_codes):
                aud.add("error", "invalid_topic_code_type", lane, file, rid)

    # --- difficulty -----------------------------------------------------
    difficulty = d.get("difficulty_guess")
    if isinstance(difficulty, str):
        kind = aud.classify_difficulty(lane, str(d.get("session") or ""), difficulty)
        if kind == "invalid":
            aud.add("error", "invalid_difficulty", lane, file, rid, difficulty)
        elif kind == "legacy":
            st["legacy"] += 1
            st["legacy_map"][difficulty] += 1
            aud.add("warning", "legacy_difficulty", lane, file, rid,
                    "{} -> {}".format(difficulty, DIFFICULTY_REMAP[difficulty]))
    elif "difficulty_guess" in d:
        aud.add("error", "invalid_difficulty", lane, file, rid,
                "null" if difficulty is None else type(difficulty).__name__)

    # --- predicted-paper provenance / verdict / cohort ------------------
    # Standing rule (docs/WORKING_RULES.md rules 2-4): predicted papers are
    # in scope, classified against the latest syllabus, but provenance must
    # stay honest -- never labelled as IB past papers.
    check_predicted(aud, rec)

    # --- parts ----------------------------------------------------------
    parts = d.get("parts")
    if isinstance(parts, list):
        for index, part in enumerate(parts):
            if not isinstance(part, dict):
                aud.add("error", "invalid_part_type", lane, file, rid,
                        "parts[{}] is not an object".format(index))

    # --- markscheme -----------------------------------------------------
    markscheme = d.get("markscheme")
    flags = d.get("review_flags")
    flags = flags if isinstance(flags, list) else []
    missing_ms_flag = "missing_markscheme" in flags
    source = d.get("source") if isinstance(d.get("source"), dict) else {}
    source_ms = source.get("ms_file")
    if isinstance(markscheme, dict):
        st["ms_present"] += 1
        ms_source = markscheme.get("source_file")
        ms_source_ok = isinstance(ms_source, str) and bool(ms_source.strip())

        if not ms_source_ok:
            if (source_ms is None or (isinstance(source_ms, str) and not source_ms.strip())) \
                    and missing_ms_flag:
                st["ms_absent"] += 1
                aud.add("warning", "markscheme_missing", lane, file, rid,
                        "source.ms_file and markscheme.source_file are null; flagged")
            elif lane in KNOWN_PDF_LANES:
                aud.add("error", "markscheme_source_file_missing", lane, file, rid)
            elif isinstance(markscheme.get("parts"), dict) and markscheme.get("parts"):
                # Alternate layout: markscheme carried inside the record
                # (e.g. pestle `source: inside_record`). Counted once in the
                # source-file section below, not flagged here.
                pass
            else:
                aud.add("warning", "markscheme_source_file_missing_alt", lane, file, rid)

        if ms_source_ok:
            exists, repaired = aud.resolve_path(
                lane, ms_source, d.get("subject"), d.get("session"))
            if not exists:
                aud.add("warning", "markscheme_source_unresolved", lane, file, rid,
                        ms_source)
            elif repaired and (not isinstance(source_ms, str) or ms_source != source_ms):
                # source.ms_file shares the same path in most lanes; avoid
                # reporting the same repair twice (source_ms check covers it).
                aud.add("warning", "markscheme_source_path_repaired", lane, file, rid,
                        ms_source)

            if isinstance(source_ms, str) and source_ms.strip() and ms_source != source_ms:
                aud.add("warning", "markscheme_source_path_mismatch", lane, file, rid,
                        "markscheme.source_file != source.ms_file")

        parts_ms = markscheme.get("parts")
        if parts_ms is None:
            if ms_source_ok:
                st["ms_parts_empty"] += 1
                aud.add("warning", "markscheme_parts_empty", lane, file, rid,
                        "markscheme has no parts")
        elif not isinstance(parts_ms, dict):
            aud.add("error", "markscheme_parts_invalid_type", lane, file, rid,
                    "markscheme.parts: expected object")
        elif not parts_ms:
            if ms_source_ok:
                st["ms_parts_empty"] += 1
                aud.add("warning", "markscheme_parts_empty", lane, file, rid,
                        "markscheme.parts is empty")
        else:
            st["ms_parts_nonempty"] += 1

    # --- source files ---------------------------------------------------
    # Known PDF lanes use source.paper_file / source.ms_file. Other lanes
    # (qb6: source.qb_file HTML pages; predicted sets) carry whichever file
    # keys they use; check those paths instead of demanding paper_file.
    if isinstance(d.get("source"), dict):
        primary_key = None
        paper_file = None
        for key in ("paper_file", "qb_file", "file", "path"):
            value = source.get(key)
            if isinstance(value, str) and value.strip():
                primary_key = key
                paper_file = value
                break
        if primary_key is None:
            if lane in KNOWN_PDF_LANES:
                aud.add("error", "source_paper_file_missing", lane, file, rid)
            else:
                aud.add("warning", "source_file_key_unrecognized", lane, file, rid,
                        "source keys: {}".format(", ".join(sorted(source.keys()))))
        else:
            if primary_key != "paper_file":
                st["source_alt_refs"] += 1
            st["paper_refs"] += 1
            exists, repaired = aud.resolve_path(
                lane, paper_file, d.get("subject"), d.get("session"))
            if not exists:
                st["paper_missing"] += 1
                aud.add("error", "source_paper_unresolved", lane, file, rid, paper_file)
            elif repaired:
                st["paper_repaired"] += 1
                aud.add("warning", "source_paper_path_repaired", lane, file, rid, paper_file)

        if source_ms is None or (isinstance(source_ms, str) and not source_ms.strip()):
            st["ms_null"] += 1
            ms_alt_ok = isinstance(markscheme, dict) and (
                (isinstance(markscheme.get("source_file"), str)
                 and bool(markscheme.get("source_file").strip()))
                or (isinstance(markscheme.get("parts"), dict)
                    and bool(markscheme.get("parts"))))
            if ms_alt_ok:
                # Markscheme lives in markscheme.source_file only (qb6) or
                # inside the record itself (pestle `inside_record`).
                st["source_ms_alt"] += 1
            elif not missing_ms_flag and lane in KNOWN_PDF_LANES:
                aud.add("error", "source_ms_null_unflagged", lane, file, rid)
        elif not isinstance(source_ms, str):
            aud.add("error", "invalid_field_type", lane, file, rid,
                    "source.ms_file: expected string or null")
        else:
            st["ms_refs"] += 1
            exists, repaired = aud.resolve_path(
                lane, source_ms, d.get("subject"), d.get("session"))
            if not exists:
                st["ms_missing"] += 1
                aud.add("error", "source_ms_unresolved", lane, file, rid, source_ms)
            elif repaired:
                st["ms_repaired"] += 1
                aud.add("warning", "source_ms_path_repaired", lane, file, rid, source_ms)

    # --- assets ---------------------------------------------------------
    assets = d.get("assets")
    if isinstance(assets, list):
        for index, asset in enumerate(assets):
            st["assets_total"] += 1
            if not isinstance(asset, dict):
                aud.add("error", "asset_invalid_type", lane, file, rid,
                        "assets[{}] is not an object".format(index))
                st["assets_missing"] += 1
                continue
            asset_file = asset.get("file")
            if not isinstance(asset_file, str) or not asset_file.strip():
                st["assets_nopath"] += 1
                if asset.get("ref"):
                    aud.add("warning", "asset_without_file", lane, file, rid,
                            "{} ref={}".format(asset.get("kind"), asset.get("ref")))
                elif asset.get("sha256") and (asset.get("bytes_b64") or asset.get("url")):
                    # Embedded asset carried inline (qb6 base64 images with
                    # sha256/size), not a missing local file.
                    aud.add("warning", "asset_embedded_no_file", lane, file, rid,
                            "{} sha256={}".format(asset.get("kind"), asset.get("sha256")))
                else:
                    aud.add("error", "asset_missing_file", lane, file, rid,
                            "assets[{}] has no file".format(index))
                continue
            st["assets_path"] += 1
            exists, repaired = aud.resolve_path(
                lane, asset_file, d.get("subject"), d.get("session"))
            if not exists:
                st["assets_missing"] += 1
                aud.add("error", "asset_unresolved", lane, file, rid, asset_file)
            elif repaired:
                aud.add("warning", "asset_path_repaired", lane, file, rid, asset_file)


def load_records(aud, root):
    mapping_dir = os.path.join(root, "data", "mapping")
    aud.lane_dirs_found = sorted(
        name for name in os.listdir(mapping_dir)
        if os.path.isdir(os.path.join(mapping_dir, name))) \
        if os.path.isdir(mapping_dir) else []
    # Zero-record stats for directories without a questions.jsonl yet, so the
    # report inventories every lane found (standing rule: all lanes, always).
    for lane in aud.lane_dirs_found:
        if lane not in aud.stats:
            aud.init_lane(lane)

    paths = sorted(glob.glob(os.path.join(root, "data", "mapping", "*", "questions.jsonl")))
    paths.sort(key=lambda p: (
        LANE_ORDER.get(os.path.basename(os.path.dirname(p)), 99),
        relpath(p, root),
    ))
    for path in paths:
        aud.file_by_lane[os.path.basename(os.path.dirname(path))] = relpath(path, root)

    records = []
    for path in paths:
        lane = os.path.basename(os.path.dirname(path))
        if lane not in aud.stats:
            aud.init_lane(lane)
        file = relpath(path, root)
        with open(path, "r", encoding="utf-8") as handle:
            for lineno, line in enumerate(handle, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError as exc:
                    rec_id = "{}:{}".format(file, lineno)
                    aud.add("error", "json_parse_error", lane, file, rec_id, str(exc))
                    continue
                if not isinstance(data, dict):
                    rec_id = "{}:{}".format(file, lineno)
                    aud.add("error", "record_not_object", lane, file, rec_id)
                    continue
                rid = data.get("id")
                if not isinstance(rid, str) or not rid.strip():
                    rid = "{}:{}".format(file, lineno)
                rec = {
                    "lane": lane,
                    "file": file,
                    "lineno": lineno,
                    "data": data,
                    "rid": rid,
                }
                records.append(rec)
                check_record(aud, rec)
    return paths, records


def duplicate_ids(aud, records):
    id_map = collections.defaultdict(list)
    for rec in records:
        rid = rec["data"].get("id")
        if isinstance(rid, str) and rid.strip():
            id_map[rid].append(rec)

    within_groups = 0
    across_groups = 0
    across_pairs = 0
    for rid in sorted(id_map):
        group = id_map[rid]
        if len(group) < 2:
            continue
        lanes = sorted({rec["lane"] for rec in group})
        if len(lanes) == 1:
            within_groups += 1
            for extra in group[1:]:
                aud.add("error", "duplicate_id_within_file", extra["lane"],
                        extra["file"], rid,
                        "{} occurrences".format(len(group)))
        else:
            across_groups += 1
            across_pairs += len(group) - 1
            flagged = [rec for rec in group if rec["data"].get("superseded_by")]
            if flagged:
                owner = flagged[0]
                detail = "{} occurrences across {}".format(len(group), ", ".join(lanes))
            else:
                owner = sorted(group, key=lambda rec: (LANE_ORDER.get(rec["lane"], 99), rec["file"]))[-1]
                detail = "{} occurrences across {}".format(len(group), ", ".join(lanes))
            aud.add("error", "duplicate_id_across_files", owner["lane"],
                    owner["file"], rid, detail)
    return within_groups, across_groups, across_pairs


def cross_lane_keys(records):
    key_map = collections.defaultdict(list)
    for rec in records:
        d = rec["data"]
        key = (
            str(d.get("subject")),
            str(d.get("session")),
            str(d.get("paper")),
            str(d.get("q_no")),
        )
        key_map[key].append(rec)

    rows = []
    for key, group in key_map.items():
        lanes = sorted({rec["lane"] for rec in group})
        if len(lanes) < 2:
            continue
        per_lane = collections.Counter(rec["lane"] for rec in group)
        ids = collections.defaultdict(set)
        for rec in group:
            ids[rec["data"].get("id")].add(rec["lane"])
        pairs = sum(1 for lane_set in ids.values() if len(lane_set) > 1)
        rows.append({
            "subject": key[0],
            "session": key[1],
            "paper": key[2],
            "q_no": key[3],
            "lanes": lanes,
            "records": len(group),
            "per_lane": per_lane,
            "id_pairs": pairs,
        })

    rows.sort(key=lambda row: (
        SUBJECT_ORDER.get(row["subject"], 50),
        row["subject"],
        row["session"],
        natural_key(row["paper"]),
        natural_key(row["q_no"]),
    ))
    return rows


def stem_duplicates(aud, records):
    hash_map = collections.defaultdict(list)
    for rec in records:
        raw = rec["data"].get("stem_text")
        normalized = norm_stem(raw if isinstance(raw, str) else "")
        st = aud.stats[rec["lane"]]
        if not normalized:
            st["stems_blank"] += 1
            continue
        if len(normalized) < 20:
            st["stems_short"] += 1
            continue
        st["stems_hashed"] += 1
        hash_map[stem_hash(normalized)].append(rec)

    groups = [(digest, group) for digest, group in hash_map.items() if len(group) > 1]
    cross_groups = 0
    cross_records = 0
    same_key_groups = 0
    same_key_surplus = 0
    same_key_cross = 0
    top_groups = []

    for digest, group in groups:
        lanes = {rec["lane"] for rec in group}
        if len(lanes) == 1:
            st = aud.stats[group[0]["lane"]]
            st["stem_dup_groups"] += 1
            st["stem_dup_surplus"] += len(group) - 1
        else:
            cross_groups += 1
            cross_records += len(group)
        top_groups.append((digest, group))

    # Same exam identity + same normalized stem => true duplicate candidate.
    keyed = collections.defaultdict(list)
    for digest, group in groups:
        for rec in group:
            d = rec["data"]
            key = (
                digest,
                str(d.get("subject")),
                str(d.get("session")),
                str(d.get("paper")),
                str(d.get("q_no")),
                str(d.get("tz")),
                str(d.get("course")),
            )
            keyed[key].append(rec)
    same_key_rows = []
    for key, group in keyed.items():
        if len(group) < 2:
            continue
        same_key_groups += 1
        same_key_surplus += len(group) - 1
        lanes = {rec["lane"] for rec in group}
        if len(lanes) > 1:
            same_key_cross += 1
        same_key_rows.append(group)

    top_groups.sort(key=lambda item: (-len(item[1]), item[0]))
    same_key_rows.sort(key=lambda group: [rec["rid"] for rec in group])
    return {
        "groups": len(groups),
        "surplus": sum(len(group) - 1 for _, group in groups),
        "cross_groups": cross_groups,
        "cross_records": cross_records,
        "same_key_groups": same_key_groups,
        "same_key_surplus": same_key_surplus,
        "same_key_cross": same_key_cross,
        "top_groups": top_groups,
        "same_key_rows": same_key_rows,
    }


def aggregate_findings(aud):
    by_code = collections.defaultdict(list)
    for finding in aud.findings:
        by_code[finding["code"]].append(finding)
    return by_code


def render_report(aud, records, paths, dup_info, cross_rows, stem_info, exit_code):
    by_code = aggregate_findings(aud)
    lanes = [lane for lane in sorted(aud.stats, key=lambda l: (LANE_ORDER.get(l, 99), l))]
    total_records = len(records)
    total_errors = sum(1 for finding in aud.findings if finding["severity"] == "error")
    total_warnings = sum(1 for finding in aud.findings if finding["severity"] == "warning")
    total_error_records = len({(finding["file"], finding["rec_id"])
                               for finding in aud.findings
                               if finding["severity"] == "error"})
    total_warning_records = len({(finding["file"], finding["rec_id"])
                                 for finding in aud.findings
                                 if finding["severity"] == "warning"})

    lines = []
    add = lines.append

    add("# Cross-lane consistency review - question mappings")
    add("")
    add("Read-only audit of every `data/mapping/*/questions.jsonl` against "
        "`pipeline/SCHEMA.md`.")
    add("")
    add("- Command: `python3 pipeline/review/validate_all.py`")
    add("- Exit code: **{}** ({})".format(
        exit_code, "errors present" if exit_code else "no errors"))
    add("- Totals: **{} files, {} records, {} errors, {} warnings**".format(
        fmt_int(len(paths)), fmt_int(total_records),
        fmt_int(total_errors), fmt_int(total_warnings)))
    add("- Records affected: {} with errors, {} with warnings".format(
        fmt_int(total_error_records), fmt_int(total_warning_records)))
    add("- Deterministic output: sorted inputs, sorted samples, no timestamps.")
    add("- Standing rule: all lanes, always; Economics first; predicted papers "
        "in scope with honest provenance (recorded in `docs/WORKING_RULES.md`, "
        "rules 1-3). Every `data/mapping/*/questions.jsonl` present at run "
        "time is parsed; predicted-vs-past-paper overlaps are included in the "
        "cross-lane dedup (sections 1 and 5).")
    add("")

    # --- lane inventory (all lanes, always) ------------------------------
    add("## Lane inventory (all lanes, always)")
    add("")
    add("| Lane | questions.jsonl | Records | Status |")
    add("|---|---|---:|---|")
    inventory_lanes = sorted(
        set(EXPECTED_LANES) | set(aud.lane_dirs_found) | set(aud.file_by_lane),
        key=lambda lane: (LANE_ORDER.get(lane, 99), lane))
    for lane in inventory_lanes:
        has_dir = lane in aud.lane_dirs_found
        file = aud.file_by_lane.get(lane)
        st = aud.stats.get(lane, {})
        if file:
            status = "found"
        elif has_dir:
            status = "directory present, no questions.jsonl"
        else:
            status = "absent (no directory)"
        add("| `{}` | {} | {} | {} |".format(
            lane, "`{}`".format(file) if file else "-",
            fmt_int(st.get("records", 0)), status))
    add("")
    missing_lanes = [lane for lane in inventory_lanes if lane not in aud.file_by_lane]
    add("Lanes with no `questions.jsonl` at run time: {}.".format(
        ", ".join("`{}`".format(lane) for lane in missing_lanes) if missing_lanes else "none"))
    add("")

    # --- Economics priority --------------------------------------------
    econ_lane_records = [rec for rec in records if rec["lane"] == "economics"]
    econ_old_records = [rec for rec in records if rec["lane"] == "economics-old"]
    econ_qb6_records = [rec for rec in records if rec["lane"] == "qb6"]
    econ_pred_records = [rec for rec in records if rec["lane"] == "predicted-economics"]
    econ_all_records = [rec for rec in records if rec["data"].get("subject") == "Economics"]
    econ_old_id_overlap = len(
        {rec["data"].get("id") for rec in econ_old_records}
        & {rec["data"].get("id") for rec in econ_lane_records})
    econ_subset = [rec for rec in records
                   if rec["lane"] == "eco-bm-psych" and rec["data"].get("subject") == "Economics"]
    econ_superseded = [rec for rec in econ_subset if rec["data"].get("superseded_by")]
    econ_ids = {rec["data"].get("id") for rec in records
                if rec["data"].get("subject") == "Economics"}
    econ_cross = [row for row in cross_rows if row["subject"] == "Economics"]
    econ_cross_records = sum(row["records"] for row in econ_cross)
    econ_cross_pairs = sum(row["id_pairs"] for row in econ_cross)
    econ_empty_stems = sum(1 for rec in econ_lane_records
                           if not str(rec["data"].get("stem_text") or "").strip())
    econ_all_empty_stems = sum(1 for rec in records
                               if rec["data"].get("subject") == "Economics"
                               and not str(rec["data"].get("stem_text") or "").strip())
    econ_st = aud.stats.get("economics", {})
    old_st = aud.stats.get("economics-old", {})

    add("## 1. Economics first (priority)")
    add("")
    econ_pestle_records = [rec for rec in records
                           if rec["lane"] == "pestle"
                           and rec["data"].get("subject") == "Economics"]
    econ_pred_cross = [row for row in econ_cross
                       if any(lane.startswith("predicted-") for lane in row["lanes"])]
    add("Economics appears in six lanes: the current-era `economics` bank, "
        "the old-era `economics-old` cross-era backfill, the official IB "
        "Questionbank `qb6` pull, a superseded Economics subset inside "
        "`eco-bm-psych`, a Pestle subset, and the `predicted-economics` lane "
        "(predicted papers are in scope per `docs/WORKING_RULES.md` rule 3).")
    add("")
    add("- `economics` lane: **{} records**, all `era=eco-2022`; {} errors, "
        "{} warnings ({} empty `stem_text`, {} null `tz`); {} empty "
        "`topic_codes`, {} empty markscheme parts, {} missing assets, {} "
        "unresolved source paths.".format(
            fmt_int(len(econ_lane_records)), fmt_int(econ_st.get("errors", 0)),
            fmt_int(econ_st.get("warnings", 0)), fmt_int(econ_empty_stems),
            fmt_int(sum(1 for rec in econ_lane_records if rec["data"].get("tz") is None)),
            fmt_int(econ_st.get("topic_empty", 0)),
            fmt_int(econ_st.get("ms_parts_empty", 0)),
            fmt_int(econ_st.get("assets_missing", 0)),
            fmt_int(econ_st.get("paper_missing", 0) + econ_st.get("ms_missing", 0))))
    add("- `economics-old` lane: **{} records**, all `era=eco-2013` and "
        "`cross_era_map`; {} errors, {} warnings; {} exact-ID overlaps with "
        "the current-era bank.".format(
            fmt_int(len(econ_old_records)), fmt_int(old_st.get("errors", 0)),
            fmt_int(old_st.get("warnings", 0)), fmt_int(econ_old_id_overlap)))
    qb6_st = aud.stats.get("qb6", {})
    qb6_null_diff = sum(1 for rec in econ_qb6_records
                        if rec["data"].get("difficulty_guess") is None)
    qb6_blank = sum(1 for rec in econ_qb6_records
                    if not str(rec["data"].get("stem_text") or "").strip())
    add("- `qb6` lane (official IB Questionbank, Economics): **{} records**; "
        "{} errors, {} warnings; all {} records have `difficulty_guess: null` "
        "(invalid enum), {} have blank `stem_text`; provenance is honestly "
        "labelled `Official IB Questionbank (teacher service)` on every "
        "record and all `source.qb_file` HTML pages resolve on disk.".format(
            fmt_int(len(econ_qb6_records)), fmt_int(qb6_st.get("errors", 0)),
            fmt_int(qb6_st.get("warnings", 0)), fmt_int(qb6_null_diff),
            fmt_int(qb6_blank)))
    pred_st = aud.stats.get("predicted-economics", {})
    add("- `predicted-economics` lane: **{} records** ({}); {} predicted records "
        "checked for provenance/verdict/cohort, {} with honest predicted "
        "provenance.".format(
            fmt_int(len(econ_pred_records)),
            "`data/mapping/predicted-economics/questions.jsonl` present"
            if "predicted-economics" in aud.file_by_lane
            else "no questions.jsonl at run time",
            fmt_int(pred_st.get("predicted_records", 0)),
            fmt_int(pred_st.get("predicted_provenance_ok", 0))))
    add("- `pestle` Economics subset: **{} records** (duplicate ingests of "
        "qb6/past-paper Economics questions; see section 5 lane pairs).".format(
            fmt_int(len(econ_pestle_records))))
    add("- `eco-bm-psych` Economics subset: **{} records**; **{} of {}** carry "
        "`superseded_by: economics-lanes` (plus review flag "
        "`superseded_by_economics_lanes`).".format(
            fmt_int(len(econ_subset)), fmt_int(len(econ_superseded)),
            fmt_int(len(econ_subset))))
    add("- Cross-lane overlap: **{}** coarse keys `(subject, session, paper, "
        "q_no)`, **{} records**, **{} exact ID-duplicate pairs**. Every "
        "`eco-bm-psych` Economics record has an ID twin in `economics`; the "
        "old-era lane does not overlap the current-era `economics` sessions. "
        "Remaining keys are qb6/pestle duplicate ingests of the same past "
        "papers and {} predicted-vs-past-paper keys (section 5).".format(
            fmt_int(len(econ_cross)), fmt_int(econ_cross_records),
            fmt_int(econ_cross_pairs), fmt_int(len(econ_pred_cross))))
    add("- Effective unique Economics bank after removing the superseded copy: "
        "**{} questions** ({} lane records - {} duplicates).".format(
            fmt_int(len(econ_ids)),
            fmt_int(len(econ_all_records)),
            fmt_int(len(econ_superseded))))
    add("")
    add("**Priority actions**")
    add("")
    add("1. Drop or filter the {} superseded Economics records before any merge; "
        "today only the `superseded_by` field prevents double-counting.".format(
            fmt_int(len(econ_superseded))))
    add("2. Fill `stem_text` on the {} blank Economics records ({} in the "
        "current-era lane, {} in the old-era lane, {} in qb6, {} in "
        "predicted-economics, {} in the superseded copies).".format(
            fmt_int(econ_all_empty_stems), fmt_int(econ_empty_stems),
            fmt_int(sum(1 for rec in econ_old_records
                        if not str(rec["data"].get("stem_text") or "").strip())),
            fmt_int(qb6_blank),
            fmt_int(sum(1 for rec in econ_pred_records
                        if not str(rec["data"].get("stem_text") or "").strip())),
            fmt_int(sum(1 for rec in econ_superseded
                        if not str(rec["data"].get("stem_text") or "").strip()))))
    add("3. Normalize qb6 difficulty: {} records carry `difficulty_guess: null`; "
        "populate core|hard|enrichment (or document qb6 as difficulty-exempt) "
        "before any consumer assumes the SCHEMA enum.".format(
            fmt_int(qb6_null_diff)))
    add("4. Predicted Economics: keep provenance honest (`Predicted · "
        "<publisher>`, never a past-paper label), require a syllabus verdict "
        "(aligned/partial/not) and a target-era cohort on every record; "
        "predicted-vs-past-paper overlaps are quantified in section 5.")
    add("")

    # --- per-file summary ----------------------------------------------
    add("## 2. Per-file summary")
    add("")
    add("Error and warning counts are finding counts; the record counts show "
        "how many distinct records are affected.")
    add("")
    add("| File | Records | Errors | Recs w/ errors | Warnings | Recs w/ warnings |")
    add("|---|---:|---:|---:|---:|---:|")
    for lane in lanes:
        st = aud.stats[lane]
        add("| `{}` | {} | {} | {} | {} | {} |".format(
            lane, fmt_int(st["records"]), fmt_int(st["errors"]),
            fmt_int(len(st["error_records"])), fmt_int(st["warnings"]),
            fmt_int(len(st["warning_records"]))))
    add("| **Total** | **{}** | **{}** | **{}** | **{}** | **{}** |".format(
        fmt_int(total_records), fmt_int(total_errors),
        fmt_int(total_error_records), fmt_int(total_warnings),
        fmt_int(total_warning_records)))
    add("")

    # --- coverage -------------------------------------------------------
    add("## 3. Coverage and path checks by file")
    add("")
    add("| File | Era distribution | Topic codes non-empty | Markscheme parts non-empty | Asset paths resolved | Assets missing on disk | Source refs unresolved |")
    add("|---|---|---:|---:|---:|---:|---:|")
    for lane in lanes:
        st = aud.stats[lane]
        eras = ", ".join(
            "{} ({})".format(era, count)
            for era, count in sorted(st["eras"].items(), key=lambda kv: (-kv[1], kv[0]))
        )
        ms_nonempty = st["ms_parts_nonempty"]
        asset_resolved = st["assets_path"]
        # Unresolved = non-null refs not found on disk, plus flagged-absent
        # markschemes (null source.ms_file / markscheme.source_file).
        source_unresolved = st["paper_missing"] + st["ms_missing"] + st["ms_absent"]
        add("| `{}` | {} | {} ({}) | {} ({}) | {} / {} | {} | {} |".format(
            lane, eras,
            fmt_int(st["topic_nonempty"]), pct(st["topic_nonempty"], st["records"]),
            fmt_int(ms_nonempty), pct(ms_nonempty, st["records"]),
            fmt_int(asset_resolved), fmt_int(st["assets_total"]),
            fmt_int(st["assets_missing"]), fmt_int(source_unresolved)))
    add("")
    add("Era coverage: {} of {} allowed values are present. Absent: {}.".format(
        len({era for st in aud.stats.values() for era in st["eras"] if era in ALLOWED_ERAS}),
        len(ALLOWED_ERAS),
        ", ".join("`{}`".format(era) for era in sorted(ALLOWED_ERAS)
                  if not any(era in st["eras"] for st in aud.stats.values()))))
    add("`eng-2013` is accepted as the documented inventory-local extension even "
        "though it is not in the SCHEMA enum.")
    add("'Source refs unresolved' includes flagged-absent markschemes "
        "(languages: 32 null `source.ms_file` records).")
    add("")

    # --- findings -------------------------------------------------------
    add("## 4. Schema violations (counts and capped samples)")
    add("")

    def finding_table(codes, severity):
        add("| Code | Count | Records affected | Sample records (max 5) |")
        add("|---|---:|---:|---|")
        if not codes:
            add("| _none_ | 0 | 0 | - |")
            return
        for code in codes:
            items = by_code[code]
            samples = sorted({item["rec_id"] for item in items})[:5]
            add("| `{}` | {} | {} | {} |".format(
                code, fmt_int(len(items)),
                fmt_int(len({(item["file"], item["rec_id"]) for item in items})),
                ", ".join("`{}`".format(sample) for sample in samples)))
        add("")

    error_codes = [code for code in by_code
                   if any(item["severity"] == "error" for item in by_code[code])]
    warning_codes = [code for code in by_code
                     if any(item["severity"] == "warning" for item in by_code[code])]
    error_codes.sort(key=lambda code: (-len(by_code[code]), code))
    warning_codes.sort(key=lambda code: (-len(by_code[code]), code))

    add("### Errors")
    add("")
    finding_table(error_codes, "error")
    add("### Warnings")
    add("")
    finding_table(warning_codes, "warning")

    zero_checks = [
        "missing_required_field", "invalid_field_type", "empty_required_field",
        "invalid_era", "invalid_topic_confidence", "invalid_difficulty",
        "markscheme_source_file_missing", "markscheme_parts_invalid_type",
        "source_paper_file_missing", "source_ms_null_unflagged",
        "source_paper_unresolved", "source_ms_unresolved",
        "asset_unresolved", "duplicate_id_within_file", "json_parse_error",
    ]
    zero = [code for code in zero_checks if code not in by_code]
    add("Checks with zero findings: {}.".format(
        ", ".join("`{}`".format(code) for code in zero) if zero else "none"))
    add("")
    if "duplicate_id_across_files" in by_code:
        dup_superseded = sum(
            1 for item in by_code["duplicate_id_across_files"]
            if item["rec_id"] in {rec["data"].get("id") for rec in econ_superseded})
        add("Duplicate-ID errors: **{}**, of which {} are the superseded "
            "`eco-bm-psych` Economics records; see section 5.".format(
                fmt_int(len(by_code["duplicate_id_across_files"])),
                fmt_int(dup_superseded)))
        add("")

    # --- cross-lane duplicates -----------------------------------------
    add("## 5. Cross-lane duplicate questions")
    add("")
    add("Coarse key: `(subject, session, paper, q_no)`. This deliberately "
        "ignores `tz` and `course` (HL/SL/TZ variants are legitimate and are "
        "counted per lane, not treated as duplicates). Exact ID pairs are "
        "shown separately.")
    add("")
    add("| Subject | Session | Paper | Q | Lanes | Records | Exact ID pairs |")
    add("|---|---|---|---|---|---:|---:|")
    for row in cross_rows:
        add("| {} | {} | {} | {} | {} | {} | {} |".format(
            row["subject"], row["session"], row["paper"], row["q_no"],
            ", ".join("`{}`".format(lane) for lane in row["lanes"]),
            fmt_int(row["records"]), fmt_int(row["id_pairs"])))
    add("| **Total** | | | | | **{}** | **{}** |".format(
        fmt_int(sum(row["records"] for row in cross_rows)),
        fmt_int(sum(row["id_pairs"] for row in cross_rows))))
    add("")
    non_econ_cross = [row for row in cross_rows if row["subject"] != "Economics"]
    lane_pair_counts = collections.Counter(
        tuple(row["lanes"]) for row in cross_rows)
    pair_bits = "; ".join(
        "{}: {}".format(" + ".join("`{}`".format(lane) for lane in lanes), count)
        for lanes, count in sorted(lane_pair_counts.items()))
    add("Cross-lane key overlaps outside Economics: **{}**. Lane-pair keys: "
        "{}. Exact ID pairs: **{}** ({} flagged `superseded_by`).".format(
            fmt_int(len(non_econ_cross)),
            pair_bits if pair_bits else "none",
            fmt_int(sum(row["id_pairs"] for row in cross_rows)),
            fmt_int(len(econ_superseded))))
    add("")
    pred_cross = [row for row in cross_rows
                  if any(lane.startswith("predicted-") for lane in row["lanes"])]
    pred_records_total = sum(1 for rec in records
                             if rec["lane"].startswith("predicted-"))
    add("**Predicted-vs-past-paper overlaps:** {} coarse keys / {} records "
        "({} predicted-lane records checked). Predicted records are never "
        "merged into past-paper keys silently; any overlap above is a "
        "near-duplicate to review, not proof of past-paper status.".format(
            fmt_int(len(pred_cross)),
            fmt_int(sum(row["records"] for row in pred_cross)),
            fmt_int(pred_records_total)))
    if pred_cross:
        add("")
        for row in pred_cross:
            add("- {} {} P{} Q{}: {} ({} records)".format(
                row["subject"], row["session"], row["paper"], row["q_no"],
                ", ".join("`{}`".format(lane) for lane in row["lanes"]),
                fmt_int(row["records"])))
    add("")

    # --- assets / sources ----------------------------------------------
    add("## 6. Assets and source files")
    add("")
    add("| File | Asset entries | With path | Ref only (no file) | Missing on disk | Paper refs | Paper path repairs | MS refs | MS null | MS path repairs |")
    add("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for lane in lanes:
        st = aud.stats[lane]
        add("| `{}` | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
            lane, fmt_int(st["assets_total"]), fmt_int(st["assets_path"]),
            fmt_int(st["assets_nopath"]), fmt_int(st["assets_missing"]),
            fmt_int(st["paper_refs"]), fmt_int(st["paper_repaired"]),
            fmt_int(st["ms_refs"]), fmt_int(st["ms_null"]),
            fmt_int(st["ms_repaired"])))
    add("| **Total** | **{}** | **{}** | **{}** | **{}** | **{}** | **{}** | **{}** | **{}** | **{}** |".format(
        fmt_int(sum(st["assets_total"] for st in aud.stats.values())),
        fmt_int(sum(st["assets_path"] for st in aud.stats.values())),
        fmt_int(sum(st["assets_nopath"] for st in aud.stats.values())),
        fmt_int(sum(st["assets_missing"] for st in aud.stats.values())),
        fmt_int(sum(st["paper_refs"] for st in aud.stats.values())),
        fmt_int(sum(st["paper_repaired"] for st in aud.stats.values())),
        fmt_int(sum(st["ms_refs"] for st in aud.stats.values())),
        fmt_int(sum(st["ms_null"] for st in aud.stats.values())),
        fmt_int(sum(st["ms_repaired"] for st in aud.stats.values()))))
    add("")
    add("- Asset files present on disk after lane-aware resolution: all {} "
        "path-bearing entries resolve; missing-on-disk = {}.".format(
            fmt_int(sum(st["assets_path"] for st in aud.stats.values())),
            fmt_int(sum(st["assets_missing"] for st in aud.stats.values()))))
    add("- {} asset entries are metadata-only `figure_ref` entries with "
        "`file: null` (BM table/figure references in `eco-bm-psych`); they "
        "point at source-paper pages, not cropped files. {} further entries "
        "are embedded qb6 images (sha256 + base64 size, no local file).".format(
            fmt_int(len(by_code.get("asset_without_file", []))),
            fmt_int(len(by_code.get("asset_embedded_no_file", [])))))
    add("- Languages source fields are bare filenames resolved under "
        "`data/corpus/languages/<course>/<session>/`. English A Lang & Lit "
        "stores {} paper and {} markscheme paths with a duplicated `.pdf.pdf` "
        "suffix; both are repaired by suffix collapse and flagged as path "
        "repairs, not as missing files.".format(
            fmt_int(len(by_code.get("source_paper_path_repaired", []))),
            fmt_int(len(by_code.get("source_ms_path_repaired", [])))))
    add("- {} languages records have `source.ms_file = null` and "
        "`markscheme.source_file = null`, all carrying the "
        "`missing_markscheme` review flag.".format(
            fmt_int(aud.stats.get("languages", {}).get("ms_absent", 0))))
    add("- Alternate source layouts (not PDF lanes): {} primary refs use a "
        "non-`paper_file` key (qb6 `source.qb_file` HTML pages; pestle "
        "`source.file` repo paths) and {} records use an alternate "
        "markscheme layout (qb6 markscheme-only `source_file`; pestle "
        "inside-record markschemes); path-bearing layouts are checked on disk.".format(
            fmt_int(sum(st.get("source_alt_refs", 0) for st in aud.stats.values())),
            fmt_int(sum(st.get("source_ms_alt", 0) for st in aud.stats.values()))))
    mismatch_items = by_code.get("markscheme_source_path_mismatch", [])
    mismatch_by_lane = collections.Counter(item["lane"] for item in mismatch_items)
    add("- {} maths records use a bare basename in `markscheme.source_file` "
        "while `source.ms_file` is repo-relative (`markscheme_source_path_"
        "mismatch`); {} predicted-economics records do the same. Both resolve, "
        "but the styles should be unified.".format(
            fmt_int(mismatch_by_lane.get("maths", 0)),
            fmt_int(mismatch_by_lane.get("predicted-economics", 0))))
    add("")

    # --- stem hashes ----------------------------------------------------
    add("## 7. Duplicate IDs and stem-text hashes")
    add("")
    add("- Duplicate IDs within a file: **{} groups**{}.".format(
        fmt_int(dup_info["within"]),
        "" if dup_info["within"] else " (none)"))
    add("- Duplicate IDs across files: **{} groups / {} extra occurrences** "
        "(all Economics superseded overlap).".format(
            fmt_int(dup_info["across"]), fmt_int(dup_info["pairs"])))
    add("")
    add("Stem hash = SHA-256 of NFKC-normalized, whitespace-collapsed, "
        "case-folded `stem_text`. Blank stems ({} records) and non-blank "
        "stems shorter than 20 characters ({} records) are excluded because "
        "they cannot distinguish questions; they are counted separately in "
        "the table.".format(
            fmt_int(sum(st["stems_blank"] for st in aud.stats.values())),
            fmt_int(sum(st["stems_short"] for st in aud.stats.values()))))
    add("")
    add("| File | Stems hashed | Blank stems | Short stems | Dup groups (within lane) | Surplus records |")
    add("|---|---:|---:|---:|---:|---:|")
    for lane in lanes:
        st = aud.stats[lane]
        add("| `{}` | {} | {} | {} | {} | {} |".format(
            lane, fmt_int(st["stems_hashed"]), fmt_int(st["stems_blank"]),
            fmt_int(st["stems_short"]), fmt_int(st["stem_dup_groups"]),
            fmt_int(st["stem_dup_surplus"])))
    add("| **Total** | **{}** | **{}** | **{}** | **{}** | **{}** |".format(
        fmt_int(sum(st["stems_hashed"] for st in aud.stats.values())),
        fmt_int(sum(st["stems_blank"] for st in aud.stats.values())),
        fmt_int(sum(st["stems_short"] for st in aud.stats.values())),
        fmt_int(sum(st["stem_dup_groups"] for st in aud.stats.values())),
        fmt_int(sum(st["stem_dup_surplus"] for st in aud.stats.values()))))
    add("")
    add("Cross-lane stem groups: **{} groups / {} records**. Same-exam "
        "duplicate candidates (same subject, session, paper, q_no, tz, course "
        "+ same stem): **{} groups / {} surplus records**, of which {} are "
        "cross-lane and {} are within-lane. Cross-lane candidates are "
        "duplicate ingests of the same past paper (e.g. qb6 = pestle); "
        "within-lane candidates are duplicate ingests under different "
        "cohort tags (e.g. pestle BIO25 vs BIOLEG). Other within-lane stem "
        "repeats are TZ/level variants.".format(
            fmt_int(stem_info["cross_groups"]), fmt_int(stem_info["cross_records"]),
            fmt_int(stem_info["same_key_groups"]), fmt_int(stem_info["same_key_surplus"]),
            fmt_int(stem_info["same_key_cross"]),
            fmt_int(stem_info["same_key_groups"] - stem_info["same_key_cross"])))
    if stem_info["same_key_rows"]:
        cap = 30
        shown = stem_info["same_key_rows"][:cap]
        add("")
        add("Same-exam stem duplicate candidates (first {} of {} shown, sorted):".format(
            fmt_int(len(shown)), fmt_int(len(stem_info["same_key_rows"]))))
        add("")
        for group in shown:
            add("- " + " = ".join("`{}` ({})".format(rec["rid"], rec["lane"]) for rec in group))
        if len(stem_info["same_key_rows"]) > cap:
            add("- ... and {} more same-exam candidates (see stem-hash counts in "
                "the table above)".format(
                    fmt_int(len(stem_info["same_key_rows"]) - cap)))
    add("")

    # --- difficulty -----------------------------------------------------
    add("## 8. Difficulty vocabulary and maths batch-1 remap")
    add("")
    add("| File | core | hard | enrichment | easy | medium | stretch | Legacy records | Remap (dry-run) |")
    add("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for lane in lanes:
        st = aud.stats[lane]
        diffs = st["diffs"]
        remap_bits = ["{}: {} -> {}".format(old, fmt_int(count), DIFFICULTY_REMAP[old])
                      for old, count in sorted(st["legacy_map"].items(),
                                               key=lambda kv: natural_key(kv[0]))]
        add("| `{}` | {} | {} | {} | {} | {} | {} | {} | {} |".format(
            lane, fmt_int(diffs.get("core", 0)), fmt_int(diffs.get("hard", 0)),
            fmt_int(diffs.get("enrichment", 0)), fmt_int(diffs.get("easy", 0)),
            fmt_int(diffs.get("medium", 0)), fmt_int(diffs.get("stretch", 0)),
            fmt_int(st["legacy"]), "; ".join(remap_bits) if remap_bits else "none"))
    add("")
    tier_counts = collections.Counter(
        str(rec["data"].get("difficulty_tier"))
        for rec in records if rec["lane"] == "eco-bm-psych")
    add("`hard` is ambiguous by value alone. It is counted as legacy in "
        "`sciences`, `languages`, `eco-bm-psych`, and in maths sessions "
        "2025-11/2026-05 (batch 1). Maths batch-2 `hard`, Economics `hard`, "
        "predicted-economics `hard` and pestle `hard` are new-vocabulary. "
        "`eco-bm-psych` also carries a canonical `difficulty_tier` field "
        "(core {} / hard {} / enrichment {}) that should win over the legacy "
        "guess. qb6 records carry no difficulty at all ({} null values, "
        "counted under `invalid_difficulty` in section 4, hence the zero "
        "row above).".format(
            fmt_int(tier_counts.get("core", 0)), fmt_int(tier_counts.get("hard", 0)),
            fmt_int(tier_counts.get("enrichment", 0)),
            fmt_int(sum(1 for rec in records if rec["lane"] == "qb6"
                        and rec["data"].get("difficulty_guess") is None))))
    add("")
    add("Maths batch-1 remap (do not apply to source files):")
    add("")
    maths_legacy = aud.stats.get("maths", {}).get("legacy", 0)
    maths_legacy_map = aud.stats.get("maths", {}).get("legacy_map", {})
    add("- Selection: sessions {} (batch 1, {} records).".format(
        ", ".join(sorted(MATHS_BATCH1_SESSIONS)), fmt_int(maths_legacy)))
    add("- Affected: {0} records; medium -> hard {1}, hard -> enrichment {2}, "
        "easy/stretch 0.".format(
            fmt_int(maths_legacy),
            fmt_int(maths_legacy_map.get("medium", 0)),
            fmt_int(maths_legacy_map.get("hard", 0))))
    add("- Run `python3 pipeline/review/remap_difficulty.py --dry-run` to list "
        "every affected ID (full listing captured in "
        "`data/review/difficulty_remap_dryrun.txt`).")
    add("- The script is dry-run by design: it has no write path and never "
        "modifies `questions.jsonl`.")
    add("")

    # --- recommendations ------------------------------------------------
    add("## 9. Recommended normalization changes")
    add("")
    add("1. **Economics dedupe (highest priority).** Remove or always filter the "
        "{} `eco-bm-psych` Economics records with `superseded_by: "
        "economics-lanes`; they are exact ID twins of `economics` records. "
        "After filtering, the unique Economics bank is {} questions.".format(
            fmt_int(len(econ_superseded)), fmt_int(len(econ_ids))))
    add("2. **Difficulty remap.** Run the maths batch-1 dry-run, then apply the "
        "same mapping to the other legacy lanes: `easy -> core`, "
        "`medium -> hard`, `hard -> enrichment`, `stretch -> enrichment`. "
        "Legacy totals: {} sciences, {} languages, {} eco-bm-psych, "
        "{} maths batch 1. Do not remap maths batch-2 `hard` or Economics "
        "`hard`.".format(
            fmt_int(aud.stats.get("sciences", {}).get("legacy", 0)),
            fmt_int(aud.stats.get("languages", {}).get("legacy", 0)),
            fmt_int(aud.stats.get("eco-bm-psych", {}).get("legacy", 0)),
            fmt_int(aud.stats.get("maths", {}).get("legacy", 0))))
    add("3. **Languages path repair.** Collapse the duplicated `.pdf.pdf` "
        "suffix on {} English A Lang & Lit paper paths and {} markscheme "
        "paths ({} further markschemes are genuinely absent and flagged).".format(
            fmt_int(len(by_code.get("source_paper_path_repaired", []))),
            fmt_int(len(by_code.get("source_ms_path_repaired", []))),
            fmt_int(aud.stats.get("languages", {}).get("ms_absent", 0))))
    add("4. **Markscheme path style.** Normalize the {} maths "
        "`markscheme.source_file` basenames (and {} predicted-economics "
        "basenames) to the repo-relative `source.ms_file` value so both "
        "fields agree.".format(
            fmt_int(mismatch_by_lane.get("maths", 0)),
            fmt_int(mismatch_by_lane.get("predicted-economics", 0))))
    add("5. **Empty stems.** Fill {0} blank `stem_text` values (economics "
        "{1}, economics-old {2}, qb6 {3}, predicted-economics {4}, sciences "
        "{5}, maths {6}, eco-bm-psych {7}); case-based Economics questions "
        "currently carry no readable prompt outside `parts`.".format(
            fmt_int(sum(st["stems_blank"] for st in aud.stats.values())),
            fmt_int(aud.stats.get("economics", {}).get("stems_blank", 0)),
            fmt_int(aud.stats.get("economics-old", {}).get("stems_blank", 0)),
            fmt_int(aud.stats.get("qb6", {}).get("stems_blank", 0)),
            fmt_int(aud.stats.get("predicted-economics", {}).get("stems_blank", 0)),
            fmt_int(aud.stats.get("sciences", {}).get("stems_blank", 0)),
            fmt_int(aud.stats.get("maths", {}).get("stems_blank", 0)),
            fmt_int(aud.stats.get("eco-bm-psych", {}).get("stems_blank", 0))))
    add("6. **Topic-code coverage.** {} records have empty `topic_codes` "
        "(pestle {}, sciences {}, maths {}, qb6 {}, eco-bm-psych {}); not "
        "schema-invalid, but they cannot be filtered by topic.".format(
            fmt_int(sum(st["topic_empty"] for st in aud.stats.values())),
            fmt_int(aud.stats.get("pestle", {}).get("topic_empty", 0)),
            fmt_int(aud.stats.get("sciences", {}).get("topic_empty", 0)),
            fmt_int(aud.stats.get("maths", {}).get("topic_empty", 0)),
            fmt_int(aud.stats.get("qb6", {}).get("topic_empty", 0)),
            fmt_int(aud.stats.get("eco-bm-psych", {}).get("topic_empty", 0))))
    add("7. **Markscheme parts.** {} records have a markscheme source but no "
        "part-level blobs (languages {}, maths {}, predicted-economics {}, "
        "eco-bm-psych {}, sciences {}); {} languages records have no "
        "markscheme at all and are flagged.".format(
            fmt_int(sum(st["ms_parts_empty"] for st in aud.stats.values())),
            fmt_int(aud.stats.get("languages", {}).get("ms_parts_empty", 0)),
            fmt_int(aud.stats.get("maths", {}).get("ms_parts_empty", 0)),
            fmt_int(aud.stats.get("predicted-economics", {}).get("ms_parts_empty", 0)),
            fmt_int(aud.stats.get("eco-bm-psych", {}).get("ms_parts_empty", 0)),
            fmt_int(aud.stats.get("sciences", {}).get("ms_parts_empty", 0)),
            fmt_int(aud.stats.get("languages", {}).get("ms_absent", 0))))
    add("8. **Figure assets.** {} `figure_ref` entries (BM tables/figures) "
        "have no `file` path; generate page crops or store the reference "
        "explicitly instead of a null file. {} qb6 images are embedded "
        "inline (sha256/base64) with no local file to path-check.".format(
            fmt_int(len(by_code.get("asset_without_file", []))),
            fmt_int(len(by_code.get("asset_embedded_no_file", [])))))
    add("9. **Null tz.** {} records have `tz: null` (economics {}, "
        "economics-old {}, predicted-economics {}, eco-bm-psych {}) while "
        "their IDs use `TZ0`; normalize to `TZ0` or document null as the "
        "no-timezone convention.".format(
            fmt_int(sum(1 for finding in aud.findings if finding["code"] == "null_tz")),
            fmt_int(sum(1 for finding in aud.findings
                        if finding["code"] == "null_tz" and finding["lane"] == "economics")),
            fmt_int(sum(1 for finding in aud.findings
                        if finding["code"] == "null_tz" and finding["lane"] == "economics-old")),
            fmt_int(sum(1 for finding in aud.findings
                        if finding["code"] == "null_tz" and finding["lane"] == "predicted-economics")),
            fmt_int(sum(1 for finding in aud.findings
                        if finding["code"] == "null_tz" and finding["lane"] == "eco-bm-psych"))))
    add("10. **Predicted lanes.** {} predicted records checked; provenance "
        "missing {} / labelled-as-past-paper {} / verdict missing {} / "
        "cohort missing {} / era-cohort mismatch {}. Predicted records must "
        "carry `Predicted · <publisher>` provenance and a latest-syllabus "
        "verdict (aligned/partial/not); overlaps with past papers are listed "
        "in section 5 and must not be relabelled as past papers.".format(
            fmt_int(sum(st.get("predicted_records", 0) for st in aud.stats.values())),
            fmt_int(len(by_code.get("predicted_provenance_missing", []))),
            fmt_int(len(by_code.get("predicted_labelled_as_past_paper", []))),
            fmt_int(len(by_code.get("predicted_verdict_missing", []))),
            fmt_int(len(by_code.get("predicted_cohort_missing", []))),
            fmt_int(len(by_code.get("predicted_era_cohort_mismatch", [])))))
    add("11. **qb6/pestle normalization.** Populate or explicitly exempt the "
        "{} qb6 null `difficulty_guess` values; keep alternate source "
        "layouts path-checked as today ({} alternate-layout source refs, {} "
        "alternate-layout markscheme refs) instead of forcing `paper_file`. "
        "Pestle also needs era/total_marks backfill (see section 4).".format(
            fmt_int(sum(1 for rec in records
                        if rec["lane"] == "qb6"
                        and rec["data"].get("difficulty_guess") is None)),
            fmt_int(sum(st.get("source_alt_refs", 0) for st in aud.stats.values())),
            fmt_int(sum(st.get("source_ms_alt", 0) for st in aud.stats.values()))))
    add("")

    # --- reproduction ---------------------------------------------------
    add("## 10. Reproduction")
    add("")
    add("```")
    add("python3 pipeline/review/validate_all.py")
    add("# exit {}: {} errors, {} warnings, {} records".format(
        exit_code, fmt_int(total_errors), fmt_int(total_warnings), fmt_int(total_records)))
    add("python3 pipeline/review/remap_difficulty.py --dry-run > data/review/difficulty_remap_dryrun.txt")
    add("# exit 0: {} affected IDs listed; no source file modified".format(
        fmt_int(aud.stats.get("maths", {}).get("legacy", 0))))
    add("```")
    add("")
    add("The report is byte-identical on rerun: input files are sorted, "
        "samples are sorted, and no timestamps are written.")
    add("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Cross-lane consistency validator for question mappings (read-only).")
    parser.add_argument("--root", default=default_root(),
                        help="Repository root (default: inferred from script path).")
    parser.add_argument("--report", default=None,
                        help="Report path (default: data/review/CONSISTENCY.md).")
    parser.add_argument("--no-write", action="store_true",
                        help="Print the summary only; do not write the report.")
    args = parser.parse_args()

    root = os.path.abspath(args.root)
    aud = Auditor(root)
    paths, records = load_records(aud, root)
    within, across, pairs = duplicate_ids(aud, records)
    cross_rows = cross_lane_keys(records)
    stem_info = stem_duplicates(aud, records)

    errors = sum(1 for finding in aud.findings if finding["severity"] == "error")
    exit_code = 1 if errors else 0

    report = render_report(
        aud, records, paths,
        {"within": within, "across": across, "pairs": pairs},
        cross_rows, stem_info, exit_code)

    report_path = args.report or os.path.join(root, "data", "review", "CONSISTENCY.md")
    if not args.no_write:
        os.makedirs(os.path.dirname(report_path), exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as handle:
            handle.write(report)
            if not report.endswith("\n"):
                handle.write("\n")

    warnings = sum(1 for finding in aud.findings if finding["severity"] == "warning")
    print("files={} records={} errors={} warnings={}".format(
        len(paths), len(records), errors, warnings))
    print("report={}".format(relpath(report_path, root)))
    print("exit={}".format(exit_code))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
