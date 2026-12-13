#!/usr/bin/env python3
"""Apply lane texify outputs (data/texify/*.jsonl) to data/master/questions.jsonl.

Matching (per texify record, in file order, each master line consumed at
most once across all groups):

* candidates = unconsumed master lines with the same id AND an expected
  subject for the texify file's group;
* label compatibility: texify part labels == master part labels (in
  order) and texify markscheme part labels == master markscheme labels;
* stem-signature compatibility: normalised compact fingerprints of
  the texify stem and the master stem_text (scored in keep/strip
  command modes) must share a long common prefix (>= 40 chars, or
  >= 80% of the shorter), or a >= 0.55 similarity ratio on the stem
  or on the full stem+parts+markscheme text — TeX insertions early
  in a stem (e.g. overrightarrow/mathrm commands) break prefixes.
  Best-scoring candidate wins; ties are ambiguous unless the tied
  copies' normalised full texts are identical (interchangeable ->
  earliest unconsumed line).  No candidate / below threshold /
  tie / label or subject mismatch -> skip and report (never guess).

Application: stem_text, each part's "text" (and non-empty "options"),
and markscheme parts values are replaced from the texify record; all
other master fields are preserved.

Idempotent: a second run matches the same lines (fingerprints are
TeX-insensitive) and writes byte-identical output (values already
applied).  Writes pipeline/texify-merge/MERGE_LOG.md (appended run
sections with sha256 before/after) and SUMMARY.md (per-group counts,
regenerated each run from matched counts).  Use --dry-run to preview
without writing master or logs.
"""
import argparse
import difflib
import hashlib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MASTER = ROOT / "data" / "master" / "questions.jsonl"
BACKUP = ROOT / "data" / "backup-prefixed" / "pre-texify-merge" / "questions.jsonl"
TEXIFY_DIR = ROOT / "data" / "texify"
MERGE_DIR = ROOT / "pipeline" / "texify-merge"

# (group label, texify filename, expected master subjects)
GROUPS = [
    ("maths", "maths.jsonl", {"Mathematics AA", "Mathematics AI"}),
    ("physics", "physics.jsonl", {"Physics"}),
    ("chemistry", "chemistry.jsonl", {"Chemistry"}),
    ("economics", "economics.jsonl", {"Economics"}),
    ("bm", "bm.jsonl", {"Business Management"}),
    ("psychology", "psychology.jsonl", {"Psychology"}),
    ("biology", "biology.jsonl", {"Biology"}),
    ("cs", "cs.jsonl", {"Computer Science"}),
    ("ess", "ess.jsonl", {"Environmental Systems and Societies"}),
    ("geography", "geography.jsonl", {"Geography"}),
    ("dt", "dt.jsonl", {"Design Technology"}),
    ("sports", "sports.jsonl", {"Sports Exercise Health Science"}),
    ("languages", "languages.jsonl",
     {"French B", "French ab initio", "English A Lang & Lit",
      "English A: Language & Literature", "English A: Literature"}),
    ("history", "history.jsonl", {"History"}),
    ("digital-society", "digital-society.jsonl", {"Digital Society"}),
]

_SYMBOL_NAMES = {
    "\u222b": "int", "\u221a": "sqrt", "\u2211": "sum", "\u220f": "prod",
    "\u03c0": "pi", "\u03b8": "theta", "\u03d1": "theta",
    "\u03bb": "lambda", "\u03bc": "mu", "\u03c3": "sigma",
    "\u03c2": "sigma", "\u03c6": "phi", "\u03d5": "phi",
    "\u03c9": "omega", "\u03b1": "alpha", "\u03b2": "beta",
    "\u03b3": "gamma", "\u03b4": "delta", "\u03b5": "epsilon",
    "\u03f5": "epsilon", "\u03b6": "zeta", "\u03b7": "eta",
    "\u03b9": "iota", "\u03ba": "kappa", "\u03bd": "nu",
    "\u03be": "xi", "\u03bf": "omicron", "\u03c1": "rho",
    "\u03c4": "tau", "\u03c5": "upsilon", "\u03c7": "chi",
    "\u03c8": "psi", "\u0393": "Gamma", "\u0394": "Delta",
    "\u2206": "Delta", "\u0398": "Theta", "\u039b": "Lambda",
    "\u039e": "Xi", "\u03a0": "Pi", "\u03a3": "Sigma",
    "\u03a5": "Upsilon", "\u03a6": "Phi", "\u03a8": "Psi",
    "\u03a9": "Omega", "\u2264": "le", "\u2a7d": "le",
    "\u2265": "ge", "\u2a7e": "ge", "\u2260": "ne",
    "\u2248": "approx", "\u2261": "equiv", "\u00b1": "pm",
    "\u221e": "infty", "\u00b0": "circ", "\u2192": "to",
    "\u21d2": "Rightarrow", "\u27f9": "Rightarrow",
    "\u27fa": "Leftrightarrow", "\u00d7": "times", "\u00f7": "div",
    "\u2208": "in", "\u2209": "notin", "\u222a": "cup",
    "\u2229": "cap", "\u2282": "subset", "\u2286": "subseteq",
    "\u2283": "supset", "\u2287": "supseteq", "\u2205": "emptyset",
    "\u2218": "circ", "\u2113": "ell", "\u211d": "mathbbR",
    "\u2124": "mathbbZ", "\u211a": "mathbbQ", "\u2102": "mathbbC",
    "\u2115": "mathbbN", "\u2234": "therefore", "\u2235": "because",
    "\u2227": "wedge", "\u2225": "parallel", "\u221d": "propto",
    "\u2200": "forall", "\u2203": "exists",
}
_TRANSLATE = {ord(k): v for k, v in _SYMBOL_NAMES.items()}
_TRANSLATE_STRIP = {ord(k): "" for k in _SYMBOL_NAMES}
_CMD_KEEP = re.compile(r"\\([A-Za-z]+)")
_CMD_STRIP = re.compile(r"\\[A-Za-z]+")
_NONALNUM = re.compile(r"[^a-z0-9]")


def _compact(text, keep_cmds):
    # keep-mode: unicode symbols -> TeX names, \cmd -> cmd
    # strip-mode: unicode symbols and \cmd both removed (matches
    # e.g. master "θ" against texify "\theta", master "sin" stays)
    t = (text or "").translate(_TRANSLATE if keep_cmds else _TRANSLATE_STRIP)
    t = unicodedata.normalize("NFKC", t)
    t = _CMD_KEEP.sub(r"\1", t) if keep_cmds else _CMD_STRIP.sub("", t)
    t = t.replace("\\", " ")
    return _NONALNUM.sub("", t.lower())


def _fingerprints(text):
    return (_compact(text, True), _compact(text, False))


def _common_prefix(a, b):
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return i


def _score(tex_fps, master_fps):
    """Best common-prefix score across keep/strip modes + pass flag."""
    best = 0
    passes = False
    for (ta, tb) in zip(tex_fps, master_fps):
        s = _common_prefix(ta, tb)
        best = max(best, s)
        if not ta and not tb:
            passes = True
        elif s >= 40 or (min(len(ta), len(tb)) > 0 and s >= 0.8 * min(len(ta), len(tb))):
            passes = True
    return best, passes


def _ratio(a, b, limit=500):
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a[:limit], b[:limit]).ratio()


def _full_text(rec, is_texify):
    if is_texify:
        parts = [p.get("text") or "" for p in (rec.get("parts") or [])
                 if isinstance(p, dict)]
        ms = _ms_parts(rec) or {}
        return "\n".join([rec.get("stem") or ""] + parts + list(ms.values()))
    parts = [p.get("text") or "" for p in (rec.get("parts") or [])
             if isinstance(p, dict)]
    ms = _ms_parts(rec) or {}
    return "\n".join([rec.get("stem_text") or ""] + parts + list(ms.values()))


def _signature(tex_rec, master_rec):
    """Return (prefix, stem_ratio, full_ratio, passes, full_keep_compact)."""
    tex_fps = _fingerprints(tex_rec.get("stem"))
    m_fps = _fingerprints(master_rec.get("stem_text"))
    prefix, prefix_passes = _score(tex_fps, m_fps)
    stem_ratio = max(_ratio(a, b) for a, b in zip(tex_fps, m_fps))
    tex_full = _compact(_full_text(tex_rec, True), True)
    m_full = _compact(_full_text(master_rec, False), True)
    full_ratio = _ratio(tex_full, m_full, limit=900)
    passes = bool(prefix_passes or stem_ratio >= 0.55 or full_ratio >= 0.55)
    return prefix, stem_ratio, full_ratio, passes, tex_full == m_full


def _part_labels(parts):
    return [p.get("label") if isinstance(p, dict) else None for p in (parts or [])]


def _ms_parts(rec):
    ms = rec.get("markscheme")
    if isinstance(ms, dict) and isinstance(ms.get("parts"), dict):
        return ms["parts"]
    return None


def _label_compat(tex_rec, master_rec):
    if _part_labels(tex_rec.get("parts")) != _part_labels(master_rec.get("parts")):
        return False
    tp, mp = _ms_parts(tex_rec), _ms_parts(master_rec)
    if tp is None or mp is None:
        return tp is None and mp is None
    return set(tp.keys()) == set(mp.keys())


def _apply(master_rec, tex_rec):
    """Replace text-bearing fields; return True if any value changed."""
    changed = False
    new_stem = tex_rec.get("stem") or ""
    if master_rec.get("stem_text") != new_stem:
        master_rec["stem_text"] = new_stem
        changed = True
    for mp, tp in zip(master_rec.get("parts") or [], tex_rec.get("parts") or []):
        if isinstance(mp, dict) and isinstance(tp, dict):
            if mp.get("text") != (tp.get("text") or ""):
                mp["text"] = tp.get("text") or ""
                changed = True
            if tp.get("options") and mp.get("options") != tp["options"]:
                mp["options"] = tp["options"]
                changed = True
    tp_ms, mp_ms = _ms_parts(tex_rec), _ms_parts(master_rec)
    if tp_ms and mp_ms is not None:
        for k, v in tp_ms.items():
            if mp_ms.get(k) != v:
                mp_ms[k] = v
                changed = True
    return changed


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--master", default=str(MASTER))
    ap.add_argument("--dry-run", action="store_true",
                    help="match and report only; do not write master/logs")
    args = ap.parse_args(argv)

    master_path = Path(args.master)
    raw_before = master_path.read_bytes()
    sha_before = hashlib.sha256(raw_before).hexdigest()
    records = [json.loads(l) for l in raw_before.decode("utf-8").splitlines() if l.strip()]
    by_id = defaultdict(list)
    for idx, rec in enumerate(records):
        by_id[rec.get("id")].append(idx)

    # Backup snapshot (same line order) so "values changed" is measured
    # against the pre-texify originals and stays invariant on re-runs.
    backup_records = None
    if BACKUP.exists():
        try:
            brows = [json.loads(l) for l in
                     BACKUP.read_text(encoding="utf-8").splitlines() if l.strip()]
            if len(brows) == len(records):
                backup_records = brows
        except Exception:
            backup_records = None

    def _changed_vs_backup(tex_rec, idx):
        if backup_records is None:
            return None
        b = backup_records[idx]
        if (b.get("stem_text") or "") != (tex_rec.get("stem") or ""):
            return True
        for bp, tp in zip(b.get("parts") or [], tex_rec.get("parts") or []):
            if isinstance(bp, dict) and isinstance(tp, dict) \
                    and bp.get("text") != (tp.get("text") or ""):
                return True
        bmp, tmp = _ms_parts(b) or {}, _ms_parts(tex_rec) or {}
        return any(bmp.get(k) != v for k, v in tmp.items())

    consumed = set()
    report = []  # per-group dicts
    totals = {"texify_lines": 0, "applied": 0, "values_changed": 0,
              "unmatched": 0, "subject_mismatch": 0, "signature_mismatch": 0,
              "ambiguous": 0, "label_mismatch": 0}

    for group, fname, subjects in GROUPS:
        path = TEXIFY_DIR / fname
        g = {"group": group, "file": fname, "lines": 0, "applied": 0,
             "values_changed": 0, "unmatched": [], "subject_mismatch": [],
             "signature_mismatch": [], "ambiguous": [], "label_mismatch": []}
        report.append(g)
        if not path.exists():
            g["missing_file"] = True
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            tex = json.loads(line)
            g["lines"] += 1
            totals["texify_lines"] += 1
            rid = tex.get("id")
            cand_idx = [i for i in by_id.get(rid, []) if i not in consumed]
            if not cand_idx:
                g["unmatched"].append(rid)
                totals["unmatched"] += 1
                continue
            subj_ok = [i for i in cand_idx
                       if (records[i].get("subject") or "").strip() in subjects]
            if not subj_ok:
                g["subject_mismatch"].append(rid)
                totals["subject_mismatch"] += 1
                continue
            label_ok = [i for i in subj_ok if _label_compat(tex, records[i])]
            if not label_ok:
                g["label_mismatch"].append(rid)
                totals["label_mismatch"] += 1
                continue
            scored = []
            for i in label_ok:
                prefix, stem_ratio, full_ratio, passes, identical = \
                    _signature(tex, records[i])
                scored.append({"prefix": prefix, "stem_ratio": stem_ratio,
                               "full_ratio": full_ratio, "passes": passes,
                               "identical": identical, "idx": i})
            passing = [s for s in scored if s["passes"]]
            if not passing:
                best = max(scored, key=lambda s: (s["prefix"], s["full_ratio"]))
                g["signature_mismatch"].append(
                    {"id": rid, "best_prefix": best["prefix"],
                     "stem_ratio": round(best["stem_ratio"], 3),
                     "full_ratio": round(best["full_ratio"], 3),
                     "candidates": len(scored)})
                totals["signature_mismatch"] += 1
                continue
            passing.sort(key=lambda s: (s["prefix"], s["full_ratio"],
                                        s["stem_ratio"]), reverse=True)
            if len(passing) > 1 \
                    and passing[0]["prefix"] == passing[1]["prefix"] \
                    and passing[0]["full_ratio"] == passing[1]["full_ratio"] \
                    and passing[0]["stem_ratio"] == passing[1]["stem_ratio"]:
                tied = [s for s in passing
                        if s["prefix"] == passing[0]["prefix"]
                        and s["full_ratio"] == passing[0]["full_ratio"]
                        and s["stem_ratio"] == passing[0]["stem_ratio"]]
                if all(s["identical"] for s in tied):
                    # interchangeable copies (identical normalised full
                    # text): take the earliest unconsumed line
                    chosen = min(s["idx"] for s in tied)
                else:
                    g["ambiguous"].append(
                        {"id": rid, "candidates": [
                            (records[s["idx"]].get("id"), s["prefix"],
                             round(s["full_ratio"], 3)) for s in passing]})
                    totals["ambiguous"] += 1
                    continue
            else:
                chosen = passing[0]["idx"]
            consumed.add(chosen)
            changed_now = _apply(records[chosen], tex)
            changed_vs_backup = _changed_vs_backup(tex, chosen)
            if (changed_now if changed_vs_backup is None else changed_vs_backup):
                g["values_changed"] += 1
                totals["values_changed"] += 1
            g["applied"] += 1
            totals["applied"] += 1

    out_bytes = b"".join(
        (json.dumps(r, ensure_ascii=False) + "\n").encode("utf-8") for r in records)
    sha_after = hashlib.sha256(out_bytes).hexdigest()
    backup_sha = sha256_file(BACKUP) if BACKUP.exists() else None

    print(json.dumps({"dry_run": args.dry_run, "master_lines": len(records),
                      "sha256_before": sha_before, "sha256_after_write": sha_after,
                      "backup_sha256": backup_sha, **totals,
                      "groups": [{k: v for k, v in g.items()
                                  if k not in ("unmatched", "subject_mismatch",
                                               "signature_mismatch", "ambiguous",
                                               "label_mismatch")}
                                 for g in report]}, indent=2))

    if args.dry_run:
        for g in report:
            for key in ("unmatched", "subject_mismatch", "signature_mismatch",
                        "ambiguous", "label_mismatch"):
                if g[key]:
                    print(f"SKIP {g['group']} {key}: {g[key]}")
        return 0

    tmp = master_path.with_suffix(".jsonl.tmp")
    tmp.write_bytes(out_bytes)
    tmp.replace(master_path)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log_lines = [
        f"\n## Run {stamp} (dry_run={args.dry_run})",
        f"- master lines: {len(records)}",
        f"- sha256 before: `{sha_before}`",
        f"- sha256 after: `{sha_after}`",
        f"- backup (data/backup-prefixed/pre-texify-merge/questions.jsonl) sha256: "
        f"`{backup_sha}`" if backup_sha else "- backup: NOT FOUND",
        f"- totals: {totals}",
        "",
        "| group | texify lines | applied | values changed | unmatched | subject mismatch | signature mismatch | ambiguous | label mismatch |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for g in report:
        log_lines.append(
            f"| {g['group']} | {g['lines']} | {g['applied']} | {g['values_changed']} | "
            f"{len(g['unmatched'])} | {len(g['subject_mismatch'])} | "
            f"{len(g['signature_mismatch'])} | {len(g['ambiguous'])} | {len(g['label_mismatch'])} |")
    for g in report:
        for key in ("unmatched", "subject_mismatch", "signature_mismatch",
                    "ambiguous", "label_mismatch"):
            if g[key]:
                log_lines.append(f"- SKIP {g['group']} {key}: {g[key]}")
    MERGE_DIR.mkdir(parents=True, exist_ok=True)
    with open(MERGE_DIR / "MERGE_LOG.md", "a", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")

    summary = [
        "# Texify merge — combined summary",
        "",
        "Per-group counts from `pipeline/texify-merge/apply_texify.py`",
        f"(master sha256 after merge: `{sha_after}`; lines: {len(records)}).",
        "Applied = texify record matched (id + subject + labels + stem",
        "signature) and fields replaced. Values-changed counts records",
        "whose texified text differs from the pre-texify backup",
        "(data/backup-prefixed/pre-texify-merge/questions.jsonl); this",
        "is invariant on idempotent re-runs (see MERGE_LOG.md).",
        "",
        "| group | texify lines | applied | values changed | unmatched | subject mismatch | signature mismatch | ambiguous | label mismatch |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for g in report:
        summary.append(
            f"| {g['group']} | {g['lines']} | {g['applied']} | {g['values_changed']} | "
            f"{len(g['unmatched'])} | {len(g['subject_mismatch'])} | "
            f"{len(g['signature_mismatch'])} | {len(g['ambiguous'])} | {len(g['label_mismatch'])} |")
    summary += [
        "",
        f"Totals: {totals}",
        "",
        "Skip lists (unmatched / mismatched / ambiguous record ids) are in",
        "`MERGE_LOG.md`. Regenerate with:",
        "`python3 pipeline/texify-merge/apply_texify.py` (see `--dry-run`).",
        "",
    ]
    (MERGE_DIR / "SUMMARY.md").write_text("\n".join(summary), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
