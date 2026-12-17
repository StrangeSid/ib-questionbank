#!/usr/bin/env python3
"""Apply structure-preserving text reflows from regenerated lanes to the master.

Downstream lane (see docs/WORKING_RULES.md: master fixes are layered as a
separate lane with backups + idempotent apply script + run log).

Context: the lane extractors/mappers (`eco-bm-psych`, `economics`,
`economics-old`, `predicted-economics`, `revisionhub`, `qb6`, `pestle`) were
fixed to preserve paragraph/heading/list/table structure.  Their mapping
files were regenerated; the master was originally built by copying the
canonical lane record verbatim, after which other layers (texify, topicfix,
english texts, visual assets, cs2027) edited specific master fields in place.
Re-running `build_master.py` would discard those layers, so this script
refreshes ONLY the text fields (stem_text / parts / markscheme) of master
records whose canonical source is one of the regenerated lanes.

Guards / idempotency:
  * per field, the master value must equal either the OLD lane value (from
    `data/backup-prefixed/pre-format-fix/<lane>/questions.jsonl`) -> replace
    with the NEW lane value, or the NEW lane value already -> no-op
    (`already_applied`);
  * if the master value matches neither (a downstream layer changed that
    field, e.g. texify/text restore/visual assets), the field is left
    untouched and counted as `skipped_modified` (never silently clobbered);
  * reruns find fields already equal to the new value and write byte-identical
    master (unless some other field changed again).

Backups:
  * before first write the master is copied (never overwritten) to
    `data/backup-prefixed/pre-format-fix-master/questions.jsonl`.
  * lane backups live in `data/backup-prefixed/pre-format-fix/<lane>/`.

Outputs: `pipeline/format-fix/APPLY_LOG.md` (appended run section) and
`pipeline/format-fix/SUMMARY.md` (regenerated).
"""
import argparse
import collections
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MASTER = os.path.join(ROOT, "data", "master", "questions.jsonl")
BACKUP_DIR = os.path.join(ROOT, "data", "backup-prefixed", "pre-format-fix")
BACKUP_MASTER = os.path.join(ROOT, "data", "backup-prefixed",
                             "pre-format-fix-master", "questions.jsonl")
LANES = ["eco-bm-psych", "economics", "economics-old", "predicted-economics",
         "revisionhub", "qb6", "pestle"]
TEXT_FIELDS = ["stem_text", "parts", "markscheme"]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rec_key(r):
    return (str(r.get("id")), str(r.get("subject")), str(r.get("course")),
            str(r.get("session")), str(r.get("tz")), str(r.get("paper")),
            str(r.get("q_no")))


def source_key(s):
    return (str(s.get("id")), str(s.get("subject")), str(s.get("course")),
            str(s.get("session")), str(s.get("tz")), str(s.get("paper")),
            str(s.get("q_no")))


def load_lane(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            out[rec_key(r)] = r
    return out


TEX_SPAN_RE = re.compile(r"\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)


def merge_tex_into(new_text, master_text):
    """Re-apply simple texify TeX spans (\\mathrm{...}) from a downstream-
    modified master field onto a freshly structured lane text.  Returns the
    merged string, or None when a span cannot be located safely."""
    if not isinstance(new_text, str) or not isinstance(master_text, str):
        return None
    spans = [m.group(0) for m in TEX_SPAN_RE.finditer(master_text)]
    if not spans:
        return None
    out = new_text
    applied = 0
    for span in spans:
        inner_m = re.fullmatch(r"\\\((.+)\\\)", span, re.S)
        if not inner_m:
            continue
        inner = inner_m.group(1).strip()
        bare = re.sub(r"\\mathrm\{([^{}]*)\}", r"\1", inner).strip()
        # only merge spans whose bare text can be located in the new lane
        # text (no unresolved TeX commands/markup)
        if not bare or any(ch in bare for ch in "\\{}"):
            return None
        tokens = bare.split()
        if not tokens:
            continue
        pat = r"\s+".join(
            "".join("[-–—−]" if ch == "-" else re.escape(ch) for ch in tok)
            for tok in tokens)
        m = re.search(pat, out)
        if not m:
            return None
        out = out[:m.start()] + span + out[m.end():]
        applied += 1
    if applied == 0:
        return None
    return out


def alnum_words(v):
    """Alnum/low length sequence for sanity comparison of before/after text."""
    if v is None:
        return ""
    if isinstance(v, str):
        s = v
    elif isinstance(v, list):
        parts = []
        for p in v:
            if isinstance(p, dict):
                parts.append(str(p.get("label") or ""))
                parts.append(str(p.get("text") or ""))
            else:
                parts.append(str(p))
        s = " ".join(parts)
    elif isinstance(v, dict):
        s = " ".join(alnum_words(x) for x in (v.get("parts") or {}).values())
    else:
        s = str(v)
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="report only; do not write master or logs")
    ap.add_argument("--samples", type=int, default=6)
    args = ap.parse_args()

    old = {}
    new = {}
    for lane in LANES:
        op = os.path.join(BACKUP_DIR, lane, "questions.jsonl")
        np = os.path.join(ROOT, "data", "mapping", lane, "questions.jsonl")
        if not os.path.exists(op):
            print("missing old lane backup", op)
            return 2
        if not os.path.exists(np):
            print("missing regenerated lane", np)
            return 2
        o = load_lane(op)
        n = load_lane(np)
        if set(o) != set(n):
            print(f"WARN {lane}: key sets differ old={len(o)} new={len(n)} "
                  f"only_old={len(set(o)-set(n))} only_new={len(set(n)-set(o))}")
        old[lane], new[lane] = o, n

    if os.path.exists(MASTER):
        master_sha_before = sha256_file(MASTER)
    else:
        print("missing master", MASTER)
        return 2

    stats = {lane: collections.Counter() for lane in LANES}
    field_samples = {lane: {f: [] for f in TEXT_FIELDS} for lane in LANES}
    skip_samples = {lane: [] for lane in LANES}
    word_diff_samples = {lane: [] for lane in LANES}
    untouched_lanes = collections.Counter()
    total_records = 0
    out_lines = []
    changed_records = 0

    with open(MASTER, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            total_records += 1
            rec = json.loads(line)
            cs = rec.get("canonical_source") or {}
            lane = cs.get("lane")
            if lane not in LANES:
                untouched_lanes[lane] = untouched_lanes[lane] + 1
                out_lines.append(line.rstrip("\n"))
                continue
            st = stats[lane]
            st["master_records"] += 1
            key = source_key(cs)
            o = old[lane].get(key)
            n = new[lane].get(key)
            if o is None or n is None:
                st["unmatched_source"] += 1
                if len(skip_samples[lane]) < args.samples:
                    skip_samples[lane].append(("unmatched_source", rec.get("id")))
                out_lines.append(line.rstrip("\n"))
                continue
            rec_changed = False
            for field in TEXT_FIELDS:
                cur = rec.get(field)
                ov = o.get(field)
                nv = n.get(field)
                if cur == nv:
                    st[f"{field}_already"] += 1
                    continue
                if cur != ov:
                    merged = None
                    if field == "stem_text":
                        merged = merge_tex_into(nv, cur)
                    if merged is None:
                        st[f"{field}_skipped_modified"] += 1
                        if len(skip_samples[lane]) < args.samples:
                            skip_samples[lane].append((f"skipped_modified:{field}", rec.get("id")))
                        continue
                    nv = merged
                    st[f"{field}_texmerge"] += 1
                    if len(field_samples[lane][field]) < args.samples:
                        field_samples[lane][field].append((rec.get("id"), ov, nv))
                    rec[field] = nv
                    rec_changed = True
                    st[f"{field}_updated"] += 1
                    continue
                # old -> new
                if nv is None:
                    rec.pop(field, None)
                else:
                    rec[field] = nv
                st[f"{field}_updated"] += 1
                st[f"{field}_changed_chars"] += (len(json.dumps(nv, ensure_ascii=False))
                                               - len(json.dumps(ov, ensure_ascii=False)))
                rec_changed = True
                if len(field_samples[lane][field]) < args.samples:
                    field_samples[lane][field].append(
                        (rec.get("id"), ov, nv))
                # sanity: word/alnum sequence comparison (reported, not fatal)
                if alnum_words(ov) != alnum_words(nv):
                    st[f"{field}_alnum_diff"] += 1
                    if len(word_diff_samples[lane]) < args.samples:
                        word_diff_samples[lane].append((rec.get("id"), field))
            if rec_changed:
                st["records_changed"] += 1
                changed_records += 1
                out_lines.append(json.dumps(rec, ensure_ascii=False))
            else:
                out_lines.append(line.rstrip("\n"))

    if not args.dry_run:
        os.makedirs(os.path.dirname(BACKUP_MASTER), exist_ok=True)
        if not os.path.exists(BACKUP_MASTER):
            shutil.copyfile(MASTER, BACKUP_MASTER)
            backup_note = f"created ({sha256_file(BACKUP_MASTER)})"
        else:
            backup_note = f"pre-existing ({sha256_file(BACKUP_MASTER)})"
        tmp = MASTER + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(out_lines) + "\n")
        os.replace(tmp, MASTER)
        master_sha_after = sha256_file(MASTER)
    else:
        backup_note = "(dry-run)"
        master_sha_after = master_sha_before

    # ---------------- summary / log
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    summary = ["# Format-fix text reflow — apply summary", "",
               f"Generated: {now}", "",
               f"- Master records: **{total_records}**; records changed this run: **{changed_records}**",
               f"- Master sha256 before: `{master_sha_before}`",
               f"- Master sha256 after:  `{master_sha_after}`",
               f"- Master backup: `{os.path.relpath(BACKUP_MASTER, ROOT)}` {backup_note}",
               "", "## Per-lane application", "",
               "| lane | master recs | records changed | stem updated | parts updated | markscheme updated | stem tex-merged | skipped modified (stem/parts/ms) | unmatched | alnum diffs (stem/parts/ms) |",
               "|---|---|---|---|---|---|---|---|---|---|"]
    for lane in LANES:
        s = stats[lane]
        summary.append("| %s | %d | %d | %d | %d | %d | %d | %d/%d/%d | %d | %d/%d/%d |" % (
            lane, s["master_records"], s["records_changed"],
            s["stem_text_updated"], s["parts_updated"], s["markscheme_updated"],
            s["stem_text_texmerge"],
            s["stem_text_skipped_modified"], s["parts_skipped_modified"],
            s["markscheme_skipped_modified"], s["unmatched_source"],
            s["stem_text_alnum_diff"], s["parts_alnum_diff"],
            s["markscheme_alnum_diff"]))
    summary += ["", "## Samples (old -> new)", ""]
    for lane in LANES:
        for field in TEXT_FIELDS:
            for rid, ov, nv in field_samples[lane][field]:
                os_s = json.dumps(ov, ensure_ascii=False) if not isinstance(ov, str) else ov
                ns_s = json.dumps(nv, ensure_ascii=False) if not isinstance(nv, str) else nv
                summary += [f"### {lane} · {field} · {rid}", "",
                            "OLD:", "```", str(os_s)[:500], "```",
                            "NEW:", "```", str(ns_s)[:900], "```", ""]
        if skip_samples[lane]:
            summary += [f"### {lane} · skipped", ""]
            summary += [f"- {why}: `{rid}`" for why, rid in skip_samples[lane]]
            summary.append("")
        if word_diff_samples[lane]:
            summary += [f"### {lane} · alnum-sequence diffs (informational)", ""]
            summary += [f"- `{rid}` ({field})" for rid, field in word_diff_samples[lane]]
            summary.append("")
    summary += ["## Untouched canonical lanes", ""]
    for lane, n in untouched_lanes.most_common():
        summary.append(f"- {lane}: {n}")
    summary.append("")
    os.makedirs(HERE, exist_ok=True)
    with open(os.path.join(HERE, "SUMMARY.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(summary) + "\n")
    with open(os.path.join(HERE, "APPLY_LOG.md"), "a", encoding="utf-8") as f:
        f.write(f"\n## Run {now}\n\n- dry_run: {args.dry_run}\n"
                f"- master sha256 before: `{master_sha_before}`\n"
                f"- master sha256 after: `{master_sha_after}`\n"
                f"- records changed: {changed_records}\n"
                f"- per-lane: " + "; ".join(
                    f"{lane} changed={stats[lane]['records_changed']} "
                    f"skip={stats[lane]['stem_text_skipped_modified'] + stats[lane]['parts_skipped_modified'] + stats[lane]['markscheme_skipped_modified']}"
                    for lane in LANES) + "\n")
    print(f"dry_run={args.dry_run} records={total_records} changed={changed_records}")
    for lane in LANES:
        s = stats[lane]
        print(f"  {lane:22s} recs={s['master_records']:5d} changed={s['records_changed']:5d} "
              f"stem={s['stem_text_updated']:4d} parts={s['parts_updated']:4d} ms={s['markscheme_updated']:4d} "
              f"skip={s['stem_text_skipped_modified']}/{s['parts_skipped_modified']}/{s['markscheme_skipped_modified']} "
              f"unmatched={s['unmatched_source']} alnum_diff={s['stem_text_alnum_diff']}/{s['parts_alnum_diff']}/{s['markscheme_alnum_diff']}")
    print("master sha256:", master_sha_before, "->", master_sha_after)
    return 0


if __name__ == "__main__":
    sys.exit(main())
