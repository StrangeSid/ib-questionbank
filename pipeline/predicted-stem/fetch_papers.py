#!/usr/bin/env python3
"""Download predicted Maths+Sciences papers from LOCAL index only.

Sources (~/ib-resource-scraping/store/index.sqlite remote_files):
 - RDA tfm `Revision Dojo Archive/predictedpapers`: STEM files
   (Bio/Chem/Phys/MathAA/MathAI) - m26, set-1/2/3, physics-* unprefixed.
 - RV tfm `RV - Other Materials/Prediction Exams`: Chem HL N25 P1B/P2
   (tfm host row only; dufs/arrib are mirror dupes).
 - brilliantlearning (open WP): Math AA MOCK-2026/Set-A/Set-B + Math AI
   Predicted papers. Teacher-made - secondary priority, honest label.
Access: tfm host via SeleniumBase UC harvest -> curl_cffi Chrome session
(mirrors pipeline/predicted-economics/fetch_papers.py); brilliantlearning
via plain curl. Run with ~/ib-resource-scraping/.venv/bin/python.
Outputs: data/corpus/predicted-stem/{papers,markschemes}/ + text/*.txt
(pdftotext -layout) + fetch_log.json. Idempotent on exact byte size.
Canonical names: <SRC>-<SUBJ>-<LEV>-<COLL>-<PAPER>[MS].pdf
 e.g. RDA-BIO-HL-M26-P1A.pdf, RDA-MATHSAA-HL-M26-P3MS.pdf,
      BL-MATHSAA-SL-SETA-P1.pdf, RV-CHEM-HL-N25-P1B.pdf
Order: RDA m26 -> BL/RV -> set-1 -> set-2 -> set-3/unprefixed.
"""
import hashlib, json, os, re, sqlite3, subprocess, sys, tempfile, time, urllib.parse

REPO = "/Users/sid/Documents/proj/ib-questionbank"
CORPUS = os.path.join(REPO, "data/corpus/predicted-stem")
HOST = "https://repo.pirateib.sh"
CACHE = os.path.join(tempfile.gettempdir(), "ib_alt_cf_session.json")
INDEX = os.path.expanduser("~/ib-resource-scraping/store/index.sqlite")
UA_PLAIN = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

SUBJS = [("biology", "BIO", "Biology"), ("chemistry", "CHEM", "Chemistry"),
         ("physics", "PHYS", "Physics"), ("math-aa", "MATHSAA", "Mathematics AA"),
         ("math-ai", "MATHSAI", "Mathematics AI")]


def parse_rda(name):
    low = name.lower()
    subj = next((a for key, a, s in SUBJS if key in low), None)
    if not subj or ".pdf" not in low:
        return None
    sab = subj
    mlev = re.search(r"-(hl|sl)(?=[-._]|$)", low)
    if not mlev:
        return None
    lev = mlev.group(1).upper()
    if low.startswith("m26-"):
        coll = "M26"
    elif low.startswith("set-1-"):
        coll = "SET1"
    elif low.startswith("set-2-"):
        coll = "SET2"
    elif low.startswith("set-3-"):
        coll = "SET3"
    else:
        coll = "SETUNK"  # physics-hl/sl-predicted-* unprefixed files
    is_ms = "markscheme" in low
    m = (re.search(r"paper[-\s]*(1a|1b)(?![a-z0-9])", low)
         or re.search(r"predicted[-\s]*p([1-3])(?![a-z0-9])", low)
         or re.search(r"paper[-\s]*p?([1-3])(?![a-z0-9])", low)
         or re.search(r"-(p1|p2|p3)(?=[-._]|$)", low))
    if not m:
        return None
    paper = m.group(1).upper()
    if sab.startswith("MATHS") and paper in ("1", "2", "3"):
        paper = "P" + paper
    if sab.startswith("MATHS"):
        paper = paper.replace("P", "")  # P1 -> 1 (record paper field adds P back)
        paper = "P" + paper
    return {"src": "RDA", "subj_abbr": sab, "level": lev, "coll": coll,
            "paper": paper, "is_ms": is_ms}


def parse_bl(name, url):
    low = (name + " " + url).lower()
    if "math-aa" in low or "math aa" in low:
        sab, lev = "MATHSAA", ("HL" if "aa-hl" in low or "aa hl" in low else "SL")
    elif "math-ai" in low or "math ai" in low:
        sab, lev = "MATHSAI", ("HL" if "ai-hl" in low or "ai hl" in low else "SL")
    else:
        return None
    if low.startswith("mock-set-a") or "mock-set-a" in low:
        coll = "SETA"
    elif "mock-set-b" in low:
        coll = "SETB"
    elif "mock-2026" in low:
        coll = "MOCK26"
    elif "predicted" in low:
        coll = "PRED"
    else:
        return None
    m = re.search(r"(?:paper|p)[-\s]?([123])(?![0-9])", low)
    if not m:
        return None
    return {"src": "BL", "subj_abbr": sab, "level": lev, "coll": coll,
            "paper": "P" + m.group(1), "is_ms": ("markscheme" in low or "solutions" in low)}


def parse_rv(name):
    low = name.lower()
    if "chemistry" not in low:
        return None
    m = re.search(r"paper[-\s]*(1a|1b|2)|(?<![a-z0-9])p(1a|1b|2)(?![a-z0-9])", low)
    if not m:
        return None
    return {"src": "RV", "subj_abbr": "CHEM", "level": "HL", "coll": "N25",
            "paper": (m.group(1) or m.group(2)).upper(), "is_ms": "markscheme" in low}


def inventory():
    c = sqlite3.connect(f"file://{INDEX}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    out = []
    for r in c.execute("SELECT name,parent,size,url,source FROM remote_files "
                       "WHERE source LIKE 'tfm:%' AND parent='Revision Dojo Archive/predictedpapers' "
                       "AND name LIKE '%.pdf'"):
        p = parse_rda(r["name"])
        if p:
            out.append({**p, "name": r["name"], "parent": r["parent"], "size": r["size"], "url": r["url"]})
    for r in c.execute("SELECT name,parent,size,url,source FROM remote_files "
                       "WHERE source LIKE 'tfm:%' AND parent='RV - Other Materials/Prediction Exams' "
                       "AND name LIKE '%.pdf'"):
        p = parse_rv(r["name"])
        if p:
            out.append({**p, "name": r["name"], "parent": r["parent"], "size": r["size"], "url": r["url"]})
    for r in c.execute("SELECT name,parent,size,url,source FROM remote_files "
                       "WHERE source='brilliantlearning' AND (lower(url) LIKE '%.pdf')"):
        p = parse_bl(r["name"], r["url"])
        if p:
            out.append({**p, "name": r["name"], "parent": r["parent"] or "", "size": r["size"], "url": r["url"]})
    def rank(r):
        if r["src"] == "RDA" and r["coll"] == "M26":
            return 0
        if r["src"] in ("BL", "RV"):
            return 1
        return {"SET1": 2, "SET2": 3, "SET3": 4, "SETUNK": 4}.get(r["coll"], 5)
    for r in out:
        r["_rank"] = rank(r)
        r["canon"] = f'{r["src"]}-{r["subj_abbr"]}-{r["level"]}-{r["coll"]}-{r["paper"]}{"MS" if r["is_ms"] else ""}.pdf'
    out.sort(key=lambda r: (r["_rank"], r["canon"]))
    return out


def harvest():
    if os.path.exists(CACHE):
        try:
            cached = json.load(open(CACHE))
            if time.time() - cached.get("ts", 0) < 20 * 60:
                return cached
        except Exception:
            pass
    sys.path.insert(0, os.path.expanduser("~/ib-resource-scraping"))
    from ib_scrape.connectors import uc_harvest
    h = uc_harvest.harvest(HOST, wait=25)
    h["ts"] = time.time()
    with open(CACHE, "w") as f:
        json.dump(h, f)
    os.chmod(CACHE, 0o600)
    return h


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def main():
    inv = inventory()
    print(f"inventory: {len(inv)} files")
    sets = sorted({(r['src'], r['subj_abbr'], r['level'], r['coll']) for r in inv})
    print(f"sets (src/subj/lev/coll): {len(sets)}")
    for s in sets:
        print(" SET", s, sum(1 for r in inv if (r['src'], r['subj_abbr'], r['level'], r['coll']) == s), "files")
    only = [a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--only=")]
    if only:
        inv = [r for r in inv if any(o in r["canon"] or o in r["name"] for o in only)]
        print(f"--only filter: {len(inv)} files")
    for r in inv:
        print(" ", r["canon"], "<-", r["name"], r["size"])
    if "--list-only" in sys.argv:
        return 0
    from curl_cffi import requests as cr
    harv = harvest()
    sess = cr.Session(impersonate="chrome")
    sess.headers.update({"User-Agent": harv["ua"]}); sess.cookies.update(harv["cookies"])
    log = []
    for sub in ("papers", "markschemes", "text"):
        os.makedirs(os.path.join(CORPUS, sub), exist_ok=True)
    for r in inv:
        destdir = os.path.join(CORPUS, "markschemes" if r["is_ms"] else "papers")
        dest = os.path.join(destdir, r["canon"])
        expected = int(r["size"]) if str(r["size"]).isdigit() else None
        entry = {"canon": r["canon"], "orig_name": r["name"], "parent": r["parent"],
                 "url": r["url"], "expected_bytes": expected,
                 "role": "markscheme" if r["is_ms"] else "paper",
                 "src": r["src"], "subj_abbr": r["subj_abbr"], "level": r["level"],
                 "coll": r["coll"], "paper": r["paper"]}
        if os.path.exists(dest) and expected and os.path.getsize(dest) == expected:
            entry["status"] = "cached"; entry["bytes"] = expected
            print("CACHED", r["canon"])
        else:
            if r["src"] == "BL":
                url = r["url"]
            else:
                rel = r["parent"] + "/" + r["name"]
                url = HOST + "/" + urllib.parse.quote(rel, safe="")
            ok = False
            for attempt in range(3):
                try:
                    if r["src"] == "BL":
                        # plain curl works (site open); UC-session cookies 403 here
                        _r = subprocess.run(["curl", "-sL", "--max-time", "120", "-A", UA_PLAIN,
                                             "-o", dest + ".part", url], capture_output=True, timeout=180)
                        _p = dest + ".part"
                        if _r.returncode == 0 and os.path.exists(_p) and open(_p, "rb").read(4) == b"%PDF":
                            os.replace(_p, dest)
                            entry["status"] = "downloaded"; entry["bytes"] = os.path.getsize(dest)
                            entry["fetch_url"] = url; ok = True
                            print("OK", entry["bytes"], r["canon"])
                            break
                        print("BADBL", _r.returncode, r["canon"])
                        time.sleep(2 * (attempt + 1)); continue
                    resp = sess.get(url, timeout=120)
                    if resp.status_code == 200 and resp.content.startswith(b"%PDF") and len(resp.content) > 2000:
                        with open(dest, "wb") as f:
                            f.write(resp.content)
                        entry["status"] = "downloaded"; entry["bytes"] = len(resp.content)
                        entry["fetch_url"] = url; ok = True
                        print("OK", entry["bytes"], r["canon"])
                        break
                    print("BAD", resp.status_code, len(resp.content), r["canon"])
                except Exception as e:
                    print("ERR", r["canon"], e)
                time.sleep(2 * (attempt + 1))
            if not ok:
                entry["status"] = "FAILED"
                log.append(entry); time.sleep(0.5); continue
        if os.path.exists(dest):
            entry["sha256"] = sha256(dest)
            txt = os.path.join(CORPUS, "text", r["canon"][:-4] + ".txt")
            if not os.path.exists(txt):
                subprocess.run(["pdftotext", "-layout", dest, txt], timeout=120)
            try:
                pi = subprocess.run(["pdfinfo", dest], capture_output=True, text=True, timeout=60)
                entry["pages"] = int([l.split(":")[1] for l in pi.stdout.splitlines() if l.startswith("Pages:")][0])
            except Exception:
                entry["pages"] = None
        log.append(entry); time.sleep(0.5)
    with open(os.path.join(CORPUS, "fetch_log.json"), "w") as f:
        json.dump(log, f, indent=1)
    ok = sum(1 for e in log if e["status"] in ("downloaded", "cached"))
    print(f"{ok}/{len(log)} ok")
    return 0 if ok == len(log) else 1


if __name__ == "__main__":
    sys.exit(main())
