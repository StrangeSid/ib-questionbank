#!/usr/bin/env python3
"""Apply upstream data-quality fixes from regenerated languages, revisionhub,
and pestle lanes plus global text sanitization onto data/master/questions.jsonl.

Preserves topic_codes, era, course, id, case-study-fix stems, visual-fix
assets, and CS code formatting while fixing:
1. French B / French ab initio `\ufffd` answer lines, `Notes/Notas:`, and
   missing P2L markscheme answers; English A `Bake Off` glyph drops.
2. RevisionHub stripped-math stems (7,251 records), `i(ii))` / `i(iii))`
   malformed subpart labels, nested `$\\(...\\)$`, Mathpix URL leaks,
   concatenated multi-question markschemes (e.g. MATHS-AA-HL-2021-05-TZ1-P1-Q01),
   and missing `location` ("stem" / "part" / "markscheme") on assets.
3. Pestle CS missing `[marks]` metadata inferred from markschemes.
4. Residual `\ufffd` runs across sciences/other lanes.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MASTER = os.path.join(ROOT, "data", "master", "questions.jsonl")
LANG_PATH = os.path.join(ROOT, "data", "mapping", "languages", "questions.jsonl")
RH_PATH = os.path.join(ROOT, "data", "mapping", "revisionhub", "questions.jsonl")
PESTLE_PATH = os.path.join(ROOT, "data", "mapping", "pestle", "questions.jsonl")

sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import structured_text as st  # noqa: E402

WEIRD_LABEL_RE = re.compile(r"^i\((i{1,3}|iv|v)\)\)$")
NESTED_TEX_RE = re.compile(r"\$(\\\([^$\n]+?\\\))\$")
MATHPIX_MARKED_RE = re.compile(
    r"(?:\\\(|\\)?\[(\d+)\]\s*!\[\](?:\\\)|\\)?\((https://cdn\.mathpix\.com/[^\n)]+(?:\([^\n)]*\)[^\n)]*)*)\)"
)
MATHPIX_IMG_RE = re.compile(
    r"(?:\\\(|\\)?\[[^\]]*\]\s*!\[\](?:\\\)|\\)?\((https://cdn\.mathpix\.com/[^\n)]+(?:\([^\n)]*\)[^\n)]*)*)\)"
    r"|!\[[^\]]*\]\((https://cdn\.mathpix\.com/[^\n)]+(?:\([^\n)]*\)[^\n)]*)*)\)"
)
STRIPPED_MATH_RE = re.compile(
    r"\b(?:of|for|given|let|where|when|if|that|is|are|equals|value of)\s+[.,;]|\(\s*i\s*\)\s*;"
)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sanitize_text(text, is_cs=False):
    if not isinstance(text, str) or not text:
        return text
    s = text.replace("Bake \ufffdff", "Bake Off").replace("\ufffdn the Junior Bake", "On the Junior Bake")
    s = re.sub(r"[ \t]*\ufffd{2,}[ \t]*", " ", s)
    s = s.replace("\ufffd", "")
    s = NESTED_TEX_RE.sub(r"\1", s)
    s = MATHPIX_MARKED_RE.sub(r"[\1]", s)
    s = MATHPIX_IMG_RE.sub("", s)
    s = re.sub(r"\n*\bNotes\s*/\s*Notas\s*:?\s*$", "", s, flags=re.I)
    if is_cs:
        return st.clean_structured(s, preserve_indent=True)
    return st.clean_structured(s)


def sanitize_record_strings(rec):
    changed = False
    is_cs = (rec.get("subject") == "Computer Science")
    st_val = rec.get("stem_text")
    if isinstance(st_val, str):
        cleaned = sanitize_text(st_val, is_cs=is_cs)
        if cleaned != st_val:
            rec["stem_text"] = cleaned
            changed = True
    for p in rec.get("parts") or []:
        if not isinstance(p, dict):
            continue
        lbl = p.get("label")
        if isinstance(lbl, str) and WEIRD_LABEL_RE.match(lbl):
            pass  # RH lane replacement fixes parent-resolved labels; leave fallback untouched
        t = p.get("text")
        if isinstance(t, str):
            cleaned = sanitize_text(t, is_cs=is_cs)
            if cleaned != t:
                p["text"] = cleaned
                changed = True
    ms = rec.get("markscheme")
    if isinstance(ms, dict) and isinstance(ms.get("parts"), dict):
        for k, v in list(ms["parts"].items()):
            if isinstance(v, str):
                cleaned = sanitize_text(v, is_cs=is_cs)
                if cleaned != v:
                    ms["parts"][k] = cleaned
                    changed = True
    return changed


def load_languages():
    by_key = {}
    with open(LANG_PATH, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            by_key[(r["id"], r["subject"], r["course"])] = r
    return by_key


def load_revisionhub():
    by_id = {}
    by_rhid = {}
    with open(RH_PATH, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            by_id[(r["id"], r["subject"], r["course"])] = r
            rh_id = ((r.get("source") or {}).get("provenance") or {}).get("rh_id")
            if rh_id is not None:
                by_rhid[(rh_id, r["course"])] = r
    return by_id, by_rhid


def load_pestle():
    by_id = {}
    with open(PESTLE_PATH, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            by_id[(r["id"], r["subject"])] = r
    return by_id


def has_tex(obj):
    s = json.dumps(obj, ensure_ascii=False)
    return "$" in s or "\\(" in s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    lang_map = load_languages()
    rh_by_id, rh_by_rhid = load_revisionhub()
    pestle_map = load_pestle()

    stats = collections.Counter()
    out_lines = []
    total = 0
    changed_records = 0

    with open(MASTER, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            total += 1
            rec = json.loads(line)
            lane = rec.get("canonical_lane") or ""
            cs = rec.get("canonical_source") or {}
            rec_changed = False

            if lane == "languages" and rec.get("subject") in ("French B", "French ab initio"):
                key = (cs.get("id") or rec["id"], rec["subject"], rec.get("course"))
                nr = lang_map.get(key)
                if nr:
                    if nr.get("stem_text") != rec.get("stem_text") and nr.get("stem_text"):
                        rec["stem_text"] = nr["stem_text"]
                        rec_changed = True
                        stats["lang_stem"] += 1
                    if nr.get("parts") != rec.get("parts") and nr.get("parts"):
                        rec["parts"] = nr["parts"]
                        rec_changed = True
                        stats["lang_parts"] += 1
                    n_ms = nr.get("markscheme") or {}
                    c_ms = rec.get("markscheme") or {}
                    if n_ms.get("parts") and n_ms.get("parts") != c_ms.get("parts"):
                        # Keep any non-empty existing values if new has empty, otherwise take new
                        merged_ms = dict(c_ms.get("parts") or {})
                        for pk, pv in n_ms["parts"].items():
                            if pv:
                                merged_ms[pk] = pv
                        if merged_ms != c_ms.get("parts"):
                            rec["markscheme"] = {**c_ms, "parts": merged_ms}
                            rec_changed = True
                            stats["lang_ms"] += 1

            elif lane == "revisionhub":
                rh_id = ((rec.get("source") or {}).get("provenance") or {}).get("rh_id")
                nr = rh_by_id.get((cs.get("id") or rec["id"], rec["subject"], rec.get("course"))) or rh_by_rhid.get((rh_id, rec.get("course")))
                if nr:
                    cur_stem = rec.get("stem_text") or ""
                    new_stem = nr.get("stem_text") or ""
                    # Preserve longer BM case-study stems recovered by case-study-fix
                    bm_case_preserved = (rec.get("subject") == "Business Management" and len(cur_stem) > len(new_stem) + 80)
                    needs_stem = (
                        not bm_case_preserved
                        and bool(new_stem)
                        and new_stem != cur_stem
                        and (
                            rec.get("subject") != "Business Management"
                            or ("$" in new_stem and "$" not in cur_stem and "\\(" not in cur_stem)
                            or bool(STRIPPED_MATH_RE.search(cur_stem))
                            or "cdn.mathpix.com" in cur_stem
                            or "$\\(" in cur_stem
                        )
                    )
                    if needs_stem:
                        rec["stem_text"] = new_stem
                        rec_changed = True
                        stats["rh_stem"] += 1

                    cur_parts = rec.get("parts") or []
                    new_parts = nr.get("parts") or []
                    cur_parts_s = json.dumps(cur_parts, ensure_ascii=False)
                    needs_parts = bool(new_parts) and new_parts != cur_parts and (
                        any(WEIRD_LABEL_RE.match(str(p.get("label") or "")) for p in cur_parts if isinstance(p, dict))
                        or "cdn.mathpix.com" in cur_parts_s
                        or "$\\(" in cur_parts_s
                        or (has_tex(new_parts) and not has_tex(cur_parts))
                        or len(new_parts) != len(cur_parts)
                    )
                    if needs_parts:
                        rec["parts"] = new_parts
                        rec_changed = True
                        stats["rh_parts"] += 1

                    cur_ms = rec.get("markscheme") or {}
                    new_ms = nr.get("markscheme") or {}
                    cur_ms_s = json.dumps(cur_ms, ensure_ascii=False)
                    new_ms_s = json.dumps(new_ms, ensure_ascii=False)
                    needs_ms = bool(new_ms.get("parts")) and new_ms != cur_ms and (
                        any(WEIRD_LABEL_RE.match(str(k)) for k in (cur_ms.get("parts") or {}))
                        or "cdn.mathpix.com" in cur_ms_s
                        or "$\\(" in cur_ms_s
                        or len(cur_ms_s) > len(new_ms_s) + 400
                        or (has_tex(new_ms) and not has_tex(cur_ms))
                    )
                    if needs_ms:
                        rec["markscheme"] = new_ms
                        rec_changed = True
                        stats["rh_ms"] += 1

                    # Tag asset locations ("stem" / "part" / "markscheme") by URL
                    loc_by_url = {}
                    for na in nr.get("assets") or []:
                        if isinstance(na, dict) and na.get("url") and na.get("location"):
                            # Prefer markscheme tag if an asset only appeared in markscheme, or preserve exact match
                            loc_by_url.setdefault(na["url"], na["location"])
                    for ca in rec.get("assets") or []:
                        if not isinstance(ca, dict) or ca.get("location"):
                            continue
                        loc = loc_by_url.get(ca.get("url"))
                        if not loc and ca.get("kind") == "image" and not ca.get("for_part"):
                            loc = "markscheme"
                        if loc:
                            ca["location"] = loc
                            rec_changed = True
                            stats["rh_asset_loc"] += 1

            elif lane == "pestle":
                nr = pestle_map.get((cs.get("id") or rec["id"], rec["subject"]))
                if nr and not rec.get("total_marks") and nr.get("total_marks"):
                    rec["total_marks"] = nr["total_marks"]
                    rec_changed = True
                    stats["pestle_total_marks"] += 1
                    c_parts = rec.get("parts") or []
                    n_parts = nr.get("parts") or []
                    if len(c_parts) == 1 and len(n_parts) == 1 and c_parts[0].get("marks") is None and n_parts[0].get("marks"):
                        c_parts[0]["marks"] = n_parts[0]["marks"]
                        stats["pestle_part_marks"] += 1

            if sanitize_record_strings(rec):
                rec_changed = True
                stats["sanitized"] += 1

            if rec_changed:
                changed_records += 1
                out_lines.append(json.dumps(rec, ensure_ascii=False))
            else:
                out_lines.append(line.rstrip("\n"))

    print(f"Total: {total} | changed: {changed_records} | dry_run={args.dry_run}")
    print("Stats:", dict(sorted(stats.items())))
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
