#!/usr/bin/env python3
"""Apply case-study text, part, markscheme, and visual-asset fixes from
regenerated lanes to data/master/questions.jsonl.

Follows the guarded, idempotent pattern of pipeline/format-fix/apply_text_reflow.py:
- Reads pre-change lane baselines from data/backup-prefixed/pre-case-study-fix/<lane>/
- Compares master fields against (old_lane, new_lane), preserving downstream
  texify spans (merge_tex_into) and never silently clobbering unrelated edits.
- For `assets`: drops any `.pdf` / `kind == "statement"` entries, and merges any
  newly extracted non-statement / non-figure_ref assets from the regenerated
  lane without disturbing existing visual-fix / english-visuals assets.
"""
import argparse
import collections
import hashlib
import json
import os
import re
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MASTER = os.path.join(ROOT, "data", "master", "questions.jsonl")
BACKUP_DIR = os.path.join(ROOT, "data", "backup-prefixed", "pre-case-study-fix")
BACKUP_MASTER = os.path.join(
    ROOT, "data", "backup-prefixed", "pre-case-study-fix-master", "questions.jsonl"
)
LANES = [
    "eco-bm-psych",
    "economics",
    "economics-old",
    "qb6",
    "languages",
    "predicted-economics",
    "predicted-humlang",
    "maths",
    "revisionhub",
]
TEXT_FIELDS = ["stem_text", "parts", "markscheme"]
TEX_SPAN_RE = re.compile(r"\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rec_key(r):
    return (
        str(r.get("id")),
        str(r.get("subject")),
        str(r.get("course")),
        str(r.get("session")),
        str(r.get("tz")),
        str(r.get("paper")),
        str(r.get("q_no")),
    )


def source_key(s):
    return (
        str(s.get("id")),
        str(s.get("subject")),
        str(s.get("course")),
        str(s.get("session")),
        str(s.get("tz")),
        str(s.get("paper")),
        str(s.get("q_no")),
    )


def load_lane(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            out[rec_key(r)] = r
    return out


def merge_tex_into(new_text, master_text):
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
        if not bare or any(ch in bare for ch in "\\{}"):
            return None
        tokens = bare.split()
        if not tokens:
            continue
        pat = r"\s+".join(
            "".join("[-–—−]" if ch == "-" else re.escape(ch) for ch in tok)
            for tok in tokens
        )
        m = re.search(pat, out)
        if not m:
            return None
        out = out[: m.start()] + span + out[m.end() :]
        applied += 1
    return out if applied > 0 else None


def is_pdf_statement(a):
    if not isinstance(a, dict):
        return False
    if a.get("kind") == "statement":
        return True
    for k in ("file", "url", "ref"):
        v = str(a.get(k) or "").lower().split("?")[0]
        if v.endswith(".pdf"):
            return True
    return False


def asset_sig(a):
    f = str(a.get("file") or "").strip()
    u = str(a.get("url") or "").strip()
    r = str(a.get("ref") or "").strip()
    for val in (u, f, r):
        if val and not val.startswith("[embedded"):
            return ("ref", os.path.basename(val) if "/" in val else val)
    return ("raw", json.dumps(a, sort_keys=True, ensure_ascii=False))


def merge_assets(cur_assets, old_assets, new_assets):
    """Drop PDF/statement assets; preserve existing visual layers; add new usable assets."""
    cur_list = list(cur_assets or [])
    new_list = list(new_assets or [])
    old_sigs = {asset_sig(a) for a in (old_assets or [])}
    out = []
    seen = set()
    changed = False

    for a in cur_list:
        if is_pdf_statement(a):
            changed = True
            continue
        sig = asset_sig(a)
        if sig not in seen:
            seen.add(sig)
            out.append(a)

    for a in new_list:
        if is_pdf_statement(a):
            continue
        if a.get("kind") == "figure_ref":
            continue
        sig = asset_sig(a)
        if sig in seen:
            continue
        # Add if newly extracted (not in old lane) or if cur had no equivalent
        if sig not in old_sigs or not out:
            seen.add(sig)
            out.append(a)
            changed = True

    if out != cur_list:
        changed = True
    return out, changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--lanes", nargs="*", default=LANES)
    args = ap.parse_args()

    lanes = [l for l in args.lanes if l in LANES]
    old, new = {}, {}
    for lane in lanes:
        op = os.path.join(BACKUP_DIR, lane, "questions.jsonl")
        np = os.path.join(ROOT, "data", "mapping", lane, "questions.jsonl")
        if not os.path.exists(op) or not os.path.exists(np):
            print(f"SKIP {lane}: missing old or new file")
            continue
        old[lane] = load_lane(op)
        new[lane] = load_lane(np)

    stats = {lane: collections.Counter() for lane in old}
    skip_samples = {lane: [] for lane in old}
    out_lines = []
    total = 0
    changed_records = 0

    with open(MASTER, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            total += 1
            rec = json.loads(line)
            cs = rec.get("canonical_source") or {}
            lane = cs.get("lane")
            if lane not in old:
                out_lines.append(line.rstrip("\n"))
                continue
            st = stats[lane]
            st["master_records"] += 1
            key = source_key(cs)
            o = old[lane].get(key)
            n = new[lane].get(key)
            if o is None or n is None:
                st["unmatched_source"] += 1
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
                if nv == ov:
                    st[f"{field}_lane_unchanged"] += 1
                    continue
                if cur == ov:
                    if nv is None:
                        rec.pop(field, None)
                    else:
                        rec[field] = nv
                    rec_changed = True
                    st[f"{field}_updated"] += 1
                    continue
                # Downstream modified field (e.g. texify or english-texts):
                merged = merge_tex_into(nv, cur) if field == "stem_text" else None
                if merged is not None:
                    rec[field] = merged
                    rec_changed = True
                    st[f"{field}_texmerge"] += 1
                elif field == "stem_text" and isinstance(cur, str) and isinstance(ov, str) and isinstance(nv, str) and ov and nv.startswith(ov) and len(nv) > len(ov):
                    rec[field] = cur + nv[len(ov):]
                    rec_changed = True
                    st["stem_text_extended"] += 1
                elif field == "parts" and isinstance(cur, list) and isinstance(ov, list) and isinstance(nv, list) and len(nv) > len(ov) and len(cur) == len(ov):
                    rec["parts"] = cur + nv[len(ov):]
                    rec_changed = True
                    st["parts_extended"] += 1
                elif field == "markscheme" and isinstance(cur, dict) and isinstance(nv, dict):
                    c_parts = dict(cur.get("parts") or {})
                    n_parts = nv.get("parts") or {}
                    added = False
                    for pk, pv in n_parts.items():
                        if pk not in c_parts and pv:
                            c_parts[pk] = pv
                            added = True
                    if added:
                        rec["markscheme"] = {**cur, "parts": c_parts}
                        rec_changed = True
                        st["markscheme_extended"] += 1
                    else:
                        st[f"{field}_skipped_modified"] += 1
                        if len(skip_samples[lane]) < 8:
                            skip_samples[lane].append((field, rec.get("id")))
                else:
                    st[f"{field}_skipped_modified"] += 1
                    if len(skip_samples[lane]) < 8:
                        skip_samples[lane].append((field, rec.get("id")))

            # Update total_marks if parts changed and lane updated total_marks
            if n.get("total_marks") != o.get("total_marks") and rec.get("total_marks") == o.get("total_marks"):
                rec["total_marks"] = n.get("total_marks")
                rec_changed = True
                st["total_marks_updated"] += 1

            # Assets: drop .pdf/statement, merge new usable assets when lane changed
            cur_assets = rec.get("assets") or []
            if (n.get("assets") or []) != (o.get("assets") or []) or any(is_pdf_statement(a) for a in cur_assets):
                new_assets, assets_changed = merge_assets(
                    cur_assets, o.get("assets"), n.get("assets")
                )
                if assets_changed:
                    rec["assets"] = new_assets
                    rec_changed = True
                    st["assets_updated"] += 1

            if rec_changed:
                st["records_changed"] += 1
                changed_records += 1
                out_lines.append(json.dumps(rec, ensure_ascii=False))
            else:
                out_lines.append(line.rstrip("\n"))

    print(f"Total master records: {total} | changed: {changed_records} | dry_run={args.dry_run}")
    for lane in lanes:
        if lane not in stats:
            continue
        s = dict(stats[lane])
        print(f"  {lane:20s}: {s}")
        if skip_samples[lane]:
            print(f"    skipped_samples: {skip_samples[lane]}")

    if not args.dry_run:
        tmp = MASTER + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for l in out_lines:
                f.write(l + "\n")
        os.replace(tmp, MASTER)
        print("Wrote", MASTER, "sha256=", sha256_file(MASTER))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
