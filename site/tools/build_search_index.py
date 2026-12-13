#!/usr/bin/env python3
"""Build prebuilt per-subject search indexes from the generated site/data chunks.

Output: site/data/search-index__<subject>.json (compact, deterministic):
  {
    "subject": "<site subject id>",
    "count": <records in subject>,
    "tokens": {"<stem>": [localRecordIdx, ...], ...},   // sorted keys, postings ascending
    "meta": [[id, topic, level, prov, total, difficulty, type, typeLabel,
              partsCount, preview, session, qNo], ...]  // one entry per local record idx
  }
Local indices follow the manifest chunk order per subject (same concatenation
the runtime loader uses), so postings align with chunk records by position.
Tokenisation/stemming mirrors site/index.html stemWord exactly (keep in sync).
No question text beyond a short preview (<=110 chars) is stored in meta.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA = ROOT / "site" / "data"
MAX_BYTES = 15 * 1024 * 1024


def stem_word(w):
    s = w
    if len(s) <= 3:
        return s
    s = re.sub(r"ies$", "i", s)
    s = re.sub(r"iciti$", "ic", s)
    s = re.sub(r"ation$", "", s)
    s = re.sub(r"iate$", "i", s)
    s = re.sub(r"ative$", "", s)
    if len(s) > 5:
        s = re.sub(r"ity$", "", s)
    if len(s) > 6:
        s = re.sub(r"al$", "", s)
    if len(s) > 4 and s.endswith("e") and not s.endswith("ee"):
        s = s[:-1]
    if len(s) > 4:
        s = re.sub(r"(ing|edly|ed|es|s)$", "", s)
    return s


def strip_tex(text):
    """Remove TeX delimiters/commands/braces, keeping the letters and
    digits inside braces as plain tokens (e.g. \\frac{40-55}{55} -> 40 55,
    \\(x \\in \\mathbb{R}\\) -> x in R).  Applied before tokenising so
    texified notation indexes by content, not by command names."""
    t = text or ""
    t = t.replace("\\(", " ").replace("\\)", " ")
    t = t.replace("\\[", " ").replace("\\]", " ")
    t = re.sub(r"\\[A-Za-z]+", " ", t)
    t = t.replace("{", " ").replace("}", " ").replace("\\", " ")
    return t


def preview_of(q):
    text = ""
    if q.get("parts"):
        text = q["parts"][0][1] if len(q["parts"][0]) > 1 else ""
    if not text:
        text = q.get("stem") or ""
    return re.sub(r"\s+", " ", strip_tex(text)).strip()[:110]


def main():
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    total_bytes = 0
    for entry in manifest["subjects"]:
        sid = entry["id"]
        questions = []
        topic_titles = {t["code"]: t.get("title", "") for t in entry.get("topics", [])}
        for chunk in entry.get("chunks", []):
            path = DATA / Path(chunk["file"]).name
            data = json.loads(path.read_text(encoding="utf-8"))
            questions.extend(data.get("questions", []))
        tokens = {}
        meta = []
        for idx, q in enumerate(questions):
            text = strip_tex(" ".join([
                q.get("prov") or "",
                q.get("stem") or "",
                " ".join(p[1] for p in q.get("parts", []) if len(p) > 1),
                q.get("topic") or "",
                topic_titles.get(q.get("topic") or "", ""),
                entry.get("name", ""),
                q.get("typeLabel") or "",
                " ".join(q.get("ao") or []),
            ])).lower()
            stems = set()
            for tok in re.sub(r"[^a-z0-9]+", " ", text).split():
                if len(tok) >= 2:
                    stems.add(stem_word(tok))
            for st in stems:
                tokens.setdefault(st, []).append(idx)
            meta.append([
                q.get("id", ""), q.get("topic", ""), q.get("level", ""),
                q.get("prov", ""), q.get("total") if isinstance(q.get("total"), int) else 0,
                q.get("difficulty", ""), q.get("type", ""), q.get("typeLabel", ""),
                len(q.get("parts", [])), preview_of(q),
                q.get("session", "") or "", str(q.get("qNo") or ""),
            ])
        out = {"subject": sid, "count": len(questions),
               "tokens": {k: tokens[k] for k in sorted(tokens)}, "meta": meta}
        text = json.dumps(out, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        nbytes = len(text.encode("utf-8"))
        assert nbytes <= MAX_BYTES, (sid, nbytes)
        (DATA / ("search-index__%s.json" % sid)).write_text(text, encoding="utf-8")
        total_bytes += nbytes
        print("%s records=%d tokens=%d bytes=%d" % (sid, len(questions), len(tokens), nbytes))
    print("TOTAL index bytes=%d (%.1f MiB)" % (total_bytes, total_bytes / 1048576))
    return 0


if __name__ == "__main__":
    sys.exit(main())
