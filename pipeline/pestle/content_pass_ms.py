#!/usr/bin/env python3
"""Markscheme follow-up for the Pestle content pass.

For every stem-verified record in data/mapping/pestle/content_pass.json
(verdict stem_found_xtreme), probe the Pestle record's Markscheme text
(first 60 alnum chars of the first text part; fallback: >=2 hits among
30-char windows of any MS part) against the real markscheme PDF of the
claimed session/subject/paper from the local index xtreme mirror.
Downloads cached in data/corpus/pestle/verify/. Writes
data/mapping/pestle/content_pass_ms.json. (Run inline 2026-12-09; kept
for reproducibility — see SUMMARY.md Content pass section.)
"""
import hashlib, json, os, re, sqlite3, subprocess, time, urllib.parse

ROOT = "/Users/sid/Documents/proj/ib-questionbank"
VZ = os.path.join(ROOT, "data", "corpus", "pestle", "verify")
IDX = os.path.expanduser("~/ib-resource-scraping/store/index.sqlite")
UA = ("Mozilla/5.0 (Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")
MONTH = {"05": "May", "11": "November"}
TOK = {"Economics": "Economics", "Business Management": "Business_management",
       "Computer Science": "Computer_science", "Psychology": "Psychology",
       "Biology": "Biology", "Chemistry": "Chemistry", "Physics": "Physics",
       "Geography": "Geography", "History": "History",
       "Sports Exercise Health Science": "Sports",
       "Design Technology": "Design_technology",
       "Environmental Systems and Societies": "Environmental"}

def alnum(t): return re.sub(r"[^a-z0-9]", "", (t or "").lower())

def get_text(url):
    os.makedirs(VZ, exist_ok=True)
    h = hashlib.sha1(url.encode()).hexdigest()[:16]
    pdf = os.path.join(VZ, h + ".pdf"); txt = pdf + ".txt"
    if not os.path.exists(pdf):
        enc = urllib.parse.quote(url, safe=":/?&=+%")
        r = subprocess.run(["curl", "-sL", "--fail", "--max-time", "120",
                            "-A", UA, "-o", pdf, enc], capture_output=True)
        if r.returncode != 0: return None
    if not os.path.exists(txt):
        subprocess.run(["pdftotext", "-layout", pdf, txt], capture_output=True)
    return alnum(open(txt, errors="ignore").read()) if os.path.exists(txt) else None

def ms_probe(rec):
    for v in (rec.get("markscheme", {}).get("parts") or {}).values():
        a = alnum(v)
        if len(a) >= 40 and "image" not in a[:20]:
            return a[:60]
    return ""

def win_ms(rec, txt):
    for v in (rec.get("markscheme", {}).get("parts") or {}).values():
        a = alnum(v)
        if len(a) >= 40:
            w = [a[i:i+30] for i in range(0, min(len(a)-30, 400), 29)]
            hits = sum(1 for x in w if x in txt)
            if hits >= 2: return hits
    return 0

def main():
    d = json.load(open(os.path.join(ROOT, "data/mapping/pestle/content_pass.json")))
    recs = {json.loads(l)["id"]: json.loads(l)
            for l in open(os.path.join(ROOT, "data/mapping/pestle/questions.jsonl"))}
    found = [r for r in d["session_samples"] if r["verdict"] == "stem_found_xtreme"]
    con = sqlite3.connect(f"file:{IDX}?mode=ro", uri=True)
    out = {}
    for r in found:
        rec = recs[r["id"]]; mp = ms_probe(rec)
        if not mp:
            out[r["id"]] = "no_ms_probe"; continue
        y, mm = r["claimed_session"].split("-")
        rows = con.execute(
            "SELECT url FROM remote_files WHERE source='xtreme' AND url LIKE ? "
            "AND name LIKE '%markscheme%'",
            (f"%{MONTH[mm]} {y} Examination Session%",)).fetchall()
        tok = TOK.get(r["subject"], "~")
        urls = [u[0] for u in rows if tok in u[0] and u[0].lower().endswith(".pdf")
                and not any(b in u[0].lower() for b in ("french", "spanish", "german"))]
        pap = re.match(r"(\d)", str(r["claimed_paper"] or ""))
        if pap:
            urls = [u for u in urls
                    if f"paper_{pap.group(1)}" in u.lower().replace("-", "_")
                    or f"paper{pap.group(1)}" in u.lower().replace("_", "")]
        hit, tried, best = False, 0, 0
        for u in urls[:3]:
            tried += 1; t = get_text(u)
            if t:
                if mp in t: hit = u; break
                best = max(best, win_ms(rec, t))
        out[r["id"]] = (("MSFOUND " + hit.split("/")[-1]) if hit else
                        (f"MSWIN{best} tried={tried}" if best else f"NOTFOUND tried={tried}"))
        time.sleep(0.15)
    json.dump(out, open(os.path.join(ROOT, "data/mapping/pestle/content_pass_ms.json"), "w"), indent=1)

if __name__ == "__main__":
    main()
