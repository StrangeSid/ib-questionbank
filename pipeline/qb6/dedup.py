#!/usr/bin/env python3
"""Deduplicate parsed QB6 records and flag overlap with other lanes.

- internal dedup: identical (stem + parts) text; the export ships whole-question
  nodes and bare part nodes for the same content, so prefer the record with an
  explicit question number, more parts and a markscheme.
- cross-lane dedup: match against every other data/mapping/*/questions.jsonl by
  content hash and (session, paper, q_no); flag but never modify other lanes.

Outputs in data/mapping/qb6/:
  questions.jsonl        primary deduped records (SCHEMA + qb* extras)
  duplicates.jsonl       dropped variant + why + kept id
  dedup_report.json      counts
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = "/Users/sid/Documents/proj/ib-questionbank"
MAPPING = os.path.join(PROJ, "data", "mapping")


def content_text(rec):
    chunks = [rec.get("stem_text") or ""]
    for p in rec.get("parts") or []:
        if not isinstance(p, dict):
            chunks.append(str(p)); continue
        chunks.append(p.get("text") or "")
        for o in p.get("options") or []:
            if isinstance(o, dict):
                chunks.append(o.get("text") or str(o))
            else:
                chunks.append(str(o))
    return "\n".join(str(c) for c in chunks)


def content_hash(rec):
    import hashlib
    t = content_text(rec).lower()
    t = re.sub(r"\[[0-9]+\]", "", t)
    t = re.sub(r"[^a-z0-9]+", "", t)
    if len(t) < 20:
        # too little text: fall back to ref code + page so empty stubs do not merge
        t = (rec.get("source", {}).get("qb_ref_code") or "") + \
            (rec.get("source", {}).get("qb_page") or "")
    return hashlib.sha256(t.encode()).hexdigest()[:16]


def quality(rec):
    score = 0
    if "partial_node_no_qno" not in rec.get("review_flags", []):
        score += 4
    score += min(len(rec.get("parts") or []), 4)
    if (rec.get("markscheme") or {}).get("parts"):
        score += 3
    if rec.get("topic_codes"):
        score += 1
    if rec.get("total_marks"):
        score += 1
    return score


def key_of(rec):
    return (rec.get("session"), rec.get("paper"), rec.get("q_no"),
            rec.get("course"), rec.get("tz"))


def main():
    qb6dir = os.path.join(MAPPING, "qb6")
    parsed_files = [f for f in os.listdir(qb6dir)
                    if f.startswith("parsed_") and f.endswith(".jsonl")]
    recs = []
    for f in sorted(parsed_files):
        for line in open(os.path.join(qb6dir, f)):
            r = json.loads(line)
            r["_parsed_from"] = f
            recs.append(r)
    print(f"parsed records: {len(recs)} from {parsed_files}")

    # ---- cross-lane indexes
    lane_hash = {}
    lane_key = {}
    for lane in os.listdir(MAPPING):
        p = os.path.join(MAPPING, lane, "questions.jsonl")
        if lane == "qb6" or not os.path.isfile(p):
            continue
        for line in open(p):
            try:
                q = json.loads(line)
            except json.JSONDecodeError:
                continue
            h = content_hash(q)
            lane_hash.setdefault(h, (lane, q.get("id")))
            k = (q.get("session"), q.get("paper"), q.get("q_no"),
                 q.get("course"), q.get("tz"))
            lane_key.setdefault(k, (lane, q.get("id")))
    print(f"cross-lane indexes: {len(lane_hash)} stems, {len(lane_key)} keys")

    # ---- internal dedup
    groups = {}
    for r in recs:
        r["_hash"] = content_hash(r)
        groups.setdefault(r["_hash"], []).append(r)

    primary, dupes = [], []
    dup_stats = {"internal_groups": 0, "internal_dropped": 0,
                 "cross_lane_flagged": 0}
    for h, group in groups.items():
        group.sort(key=quality, reverse=True)
        keep = group[0]
        if len(group) > 1:
            dup_stats["internal_groups"] += 1
            keep.setdefault("review_flags", []).append("duplicate_within_qb6")
            keep["internal_duplicates"] = len(group) - 1
            for g in group[1:]:
                dup_stats["internal_dropped"] += 1
                dupes.append({"kept_ref": keep, "dropped_page": g["source"]["qb_page"],
                              "dropped_ref": g["source"]["qb_ref_code"],
                              "reason": "identical content"})
        # cross-lane match
        match = lane_hash.get(h)
        if match:
            keep.setdefault("review_flags", []).append("duplicate_existing_lane")
            keep["duplicate_matches"] = [{"type": "content",
                                          "lane": match[0], "id": match[1]}]
            dup_stats["cross_lane_flagged"] += 1
        else:
            kmatch = lane_key.get(key_of(keep))
            if kmatch:
                keep.setdefault("review_flags", []).append("same_key_as_existing_lane")
                keep["duplicate_matches"] = [{"type": "key", "lane": kmatch[0],
                                              "id": kmatch[1]}]
                dup_stats["cross_lane_flagged"] += 1
        keep.pop("_hash", None)
        primary.append(keep)

    primary.sort(key=lambda r: (r.get("subject") or "", r.get("session") or "",
                                r.get("paper") or "", r.get("q_no") or ""))
    # uniquify ids: export reuses ref codes for different questions
    seen_ids = {}
    for r in primary:
        base = r["id"]
        if base in seen_ids:
            suffix = (r.get("source") or {}).get("qb_page", "").replace(".html", "")
            r["id"] = f"{base}-{suffix}"
            r.setdefault("review_flags", []).append("id_collision_ref_code_reuse")
        seen_ids[r["id"]] = r
    out = os.path.join(MAPPING, "qb6", "questions.jsonl")
    with open(out, "w") as fh:
        for r in primary:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    dpath = os.path.join(MAPPING, "qb6", "duplicates.jsonl")
    with open(dpath, "w") as fh:
        for d in dupes:
            d = dict(d)
            d["kept"] = d.pop("kept_ref")["id"]
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")

    stats = {"input_records": len(recs), "output_records": len(primary),
             **dup_stats}
    stats["by_subject"] = {}
    for r in primary:
        s = r.get("subject")
        b = stats["by_subject"].setdefault(
            s, {"records": 0, "current_era": 0, "old_era": 0,
                "with_ms": 0, "topic_high": 0, "topic_med": 0,
                "topic_none": 0, "dupes_existing": 0})
        b["records"] += 1
        era = r.get("era") or ""
        if era in ("eco-2022", "sci-2025"):
            b["current_era"] += 1
        else:
            b["old_era"] += 1
        if (r.get("markscheme") or {}).get("parts"):
            b["with_ms"] += 1
        c = r.get("topic_confidence")
        b["topic_high" if c == "high" else
          "topic_med" if c == "med" else "topic_none"] += 1
        if "duplicate_existing_lane" in r.get("review_flags", []):
            b["dupes_existing"] += 1
    with open(os.path.join(MAPPING, "qb6", "dedup_report.json"), "w") as fh:
        json.dump(stats, fh, indent=1)
    print(json.dumps(stats, indent=1))
    print("wrote", out)


if __name__ == "__main__":
    main()
