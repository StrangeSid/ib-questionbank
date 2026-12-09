#!/usr/bin/env python3
"""Independent validation of site/data/ against data/master/questions.jsonl.

Asserts: manifest counts == master counts per (mapped) subject; every chunk
file exists and is <= 20 MiB; chunk question ids unique and total == master
total; predicted records keep type=predicted + "Predicted ·" prov; no data:
URIs in chunk payloads; fallback slice <= 5 MiB with parseable QB_DATA.
Exit 0 = all pass. Run: python3 site/tools/validate_site.py
(does not run node --check or the browser click-paths — see README)."""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SITE = ROOT / "site"
DATA = SITE / "data"
MiB = 1024 * 1024

SID = {
    "Economics": "economics", "Mathematics AA": "maths-aa",
    "Mathematics AI": "maths-ai", "Biology": "biology",
    "Chemistry": "chemistry", "Physics": "physics",
    "Business Management": "bm", "Psychology": "psychology",
    "English A Lang & Lit": "english-a",
    "English A: Language & Literature": "english-a",
    "English A: Literature": "literature", "French B": "french-b",
    "French ab initio": "french-ab", "Computer Science": "cs",
    "History": "history", "Geography": "geography",
    "Environmental Systems and Societies": "ess",
    "Sports Exercise Health Science": "sports",
    "Design Technology": "dt", "Digital Society": "digital-society",
}


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    return bool(cond)


def main():
    ok = True
    rows = [json.loads(l) for l in (ROOT / "data/master/questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    master_counts = Counter(SID[(r.get("subject") or "").strip()] for r in rows)
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    ok &= check(manifest.get("booklets") == {}, "manifest booklets == {} (honest: no machine-readable booklet content)")

    seen_ids, total_q, predicted = set(), 0, 0
    data_uri_hits = 0
    for entry in manifest["subjects"]:
        sid = entry["id"]
        files = entry.get("chunks") or []
        ok &= check(len(files) >= 1, "%s has %d chunk file(s)" % (sid, len(files)))
        n = 0
        for c in files:
            p = SITE / c["file"]
            ok &= check(p.exists(), "%s exists" % c["file"])
            if not p.exists():
                continue
            size = p.stat().st_size
            ok &= check(size <= 20 * MiB, "%s %d bytes <= 20 MiB" % (c["file"], size))
            text = p.read_text(encoding="utf-8")
            data_uri_hits += len(re.findall(r"data:[A-Za-z0-9.+/-]+;base64,", text))
            chunk = json.loads(text)
            ok &= check(chunk["subject"] == sid, "%s subject field == %s" % (c["file"], sid))
            ok &= check(len(chunk["questions"]) == c["questions"],
                        "%s manifest chunk count %d == %d" % (c["file"], c["questions"], len(chunk["questions"])))
            for q in chunk["questions"]:
                n += 1
                seen_ids.add(q["id"])
                if q.get("type") == "predicted":
                    predicted += 1
                    if not str(q.get("prov", "")).startswith("Predicted"):
                        ok &= check(False, "%s predicted prov prefix" % q["id"])
        ok &= check(n == entry["questions"], "%s chunk total %d == manifest %d" % (sid, n, entry["questions"]))
        ok &= check(n == master_counts[sid], "%s chunk total %d == master %d" % (sid, n, master_counts[sid]))
        total_q += n
    ok &= check(total_q == len(rows), "total chunk questions %d == master %d" % (total_q, len(rows)))
    ok &= check(len(seen_ids) == total_q, "question ids unique (%d unique of %d)" % (len(seen_ids), total_q))
    master_pred = sum(1 for r in rows if r.get("type") == "predicted")
    ok &= check(predicted == master_pred, "predicted records %d == master %d" % (predicted, master_pred))
    ok &= check(data_uri_hits == 0, "no data: URIs in chunks (found %d)" % data_uri_hits)

    fb = DATA / "sample-fallback.js"
    fb_size = fb.stat().st_size
    ok &= check(fb_size <= 5 * MiB, "fallback.js %d bytes <= 5 MiB" % fb_size)
    r = subprocess.run(["node", "--check", str(fb)], capture_output=True, text=True)
    ok &= check(r.returncode == 0, "node --check sample-fallback.js" + ("" if r.returncode == 0 else ": " + r.stderr[:300]))
    probe = "global.window={};require(%r);const d=window.QB_DATA;console.log(d.manifest.subjects.length, Object.values(d.chunks).reduce((a,c)=>a+c.questions.length,0))" % str(fb)
    r = subprocess.run(["node", "-e", probe], capture_output=True, text=True)
    ok &= check(r.returncode == 0 and r.stdout.strip().split()[-1].isdigit(),
                "fallback QB_DATA loads under node: %s" % (r.stdout.strip() + r.stderr.strip())[:200])

    print("RESULT", "OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
