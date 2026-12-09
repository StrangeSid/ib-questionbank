#!/usr/bin/env python3
"""Second-pass follow-ups for Pestle content pass (results in
data/mapping/pestle/content_pass2.json):
 1. Digital Society samples via xtreme ITGS_paper_* files (source retags ITGS).
 2. ESS not-found samples against all English ESS candidates incl. booklets.
 3. ECO 22M records not found locally, probed against ALL English xtreme
    May-2022 Economics papers (the folder holds a single TZ set, no TZ names).
 4. 30-char window probes (instead of first-90 probe) for image-MCQ /
    notation-heavy not-found records, English candidates only, claimed TZ first.
Downloads cached in data/corpus/pestle/verify/ (Safari UA + URL-encoded paths;
xtreme returns 000/403 otherwise).
"""
import hashlib, json, os, re, sqlite3, subprocess, urllib.parse

ROOT = "/Users/sid/Documents/proj/ib-questionbank"
VZ = os.path.join(ROOT, "data", "corpus", "pestle", "verify")
IDX = os.path.expanduser("~/ib-resource-scraping/store/index.sqlite")
UA = ("Mozilla/5.0 (Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")
MONTH = {"05": "May", "11": "November"}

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

CON = sqlite3.connect(f"file:{IDX}?mode=ro", uri=True)

def cands(sess, token, pnum=None, english_only=False, markscheme=False):
    y, mm = sess.split("-")
    rows = CON.execute(
        "SELECT url FROM remote_files WHERE source='xtreme' AND url LIKE ? AND name LIKE ?",
        (f"%{MONTH[mm]} {y} Examination Session%", f"%{token}%")).fetchall()
    urls = [r[0] for r in rows if r[0].lower().endswith(".pdf")]
    if not markscheme:
        urls = [u for u in urls if "markscheme" not in u.lower()]
    if english_only:
        urls = [u for u in urls if not any(b in u.lower() for b in ("french", "spanish", "german"))]
    if pnum:
        urls = [u for u in urls
                if f"paper_{pnum}" in u.lower().replace("-", "_")
                or f"paper{pnum}" in u.lower().replace("_", "")]
    return urls

def windows(rec, n=30, upto=600, step=29):
    a = alnum(rec["stem_text"])
    return [a[i:i+n] for i in range(0, min(len(a)-n, upto), step)]

def winprobe(rec, urls):
    w = windows(rec)
    best = []
    for u in urls:
        t = get_text(u)
        if t:
            best.append((sum(1 for x in w if x in t), len(w), u.split("/")[-1],
                         alnum(rec["stem_text"])[:90] in t))
    return sorted(best, reverse=True)

def main():
    recs = {json.loads(l)["id"]: json.loads(l)
            for l in open(os.path.join(ROOT, "data/mapping/pestle/questions.jsonl"))}
    out = {}
    # 1. DS via ITGS
    for rid in ["PESTLE-DS-17N.1.HL.TZ0.5", "PESTLE-DS-18M.1.SL.TZ0.4",
                "PESTLE-DS-18N.1.SL.TZ0.2", "PESTLE-DS-19M.2.SL.TZ0.3",
                "PESTLE-DS-20N.1.HL.TZ0.5", "PESTLE-DS-21N.1.HL.TZ0.5"]:
        rec = recs[rid]; p = alnum(rec["stem_text"])[:90]; found = None
        for tok in ("ITGS", "Digital_society"):
            for u in cands(rec["session"], tok, rec["paper"])[:3]:
                t = get_text(u)
                if t and p in t: found = u; break
            if found: break
        out[rid] = found or "NOTFOUND"
    # 2. ESS all English candidates (booklets included via winprobe path)
    for rid in ["PESTLE-ESS-17N.1.SL.TZ0.5", "PESTLE-ESS-18M.2.SL.TZ0.6"]:
        rec = recs[rid]
        out[rid + "_all"] = winprobe(rec, cands(rec["session"], "Environmental")[:8])
    # 3. ECO22M exhaustive May-2022 English set
    urls = cands("2022-05", "Economics", english_only=True)
    texts = {u: get_text(u) for u in urls}
    for rid in ["PESTLE-ECO-22M.2.SL.TZ0.2", "PESTLE-ECO-22M.2.HL.TZ0.1",
                "PESTLE-ECO-22M.2.HL.TZ0.2", "PESTLE-ECO-22M.1.SL.TZ0.3",
                "PESTLE-ECO-22M.1.HL.TZ0.1", "PESTLE-ECO-22M.2.SL.TZ0.1"]:
        rec = recs[rid]; w = windows(rec)
        res = sorted([(sum(1 for x in w if x in t), u.split("/")[-1])
                      for u, t in texts.items() if t], reverse=True)
        out[rid + "_eco22mwin"] = res[:2]
    # 4. Window probes, English-first, claimed TZ first
    for rid, tok in [("PESTLE-CHMLEG-21M.1.SL.TZ2.12", "Chemistry"),
                     ("PESTLE-BIOLEG-19M.1.SL.TZ1.30", "Biology"),
                     ("PESTLE-CS-18N.1.SL.TZ0.9", "Computer_science")]:
        rec = recs[rid]
        urls = [u for u in cands(rec["session"], tok, rec["paper"], english_only=True)]
        urls.sort(key=lambda u: (0 if rec["tz"].lower() in u.lower() else 1,
                                 0 if "_SL" in u else 1))
        out[rid + "_english"] = winprobe(rec, urls[:4])
    json.dump(out, open(os.path.join(ROOT, "data/mapping/pestle/content_pass2.json"),
                        "w"), indent=1, ensure_ascii=False)

if __name__ == "__main__":
    main()
