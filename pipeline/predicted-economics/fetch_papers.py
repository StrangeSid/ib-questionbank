#!/usr/bin/env python3
"""Download all predicted-Economics Eco files from LOCAL index only.

Sources (~/ib-resource-scraping/store/index.sqlite remote_files, tfm mirror):
 - Revision Dojo Archive/predictedpapers: 48 Eco PDFs (M26 predicted 8,
   2025 prediction 8 incl. mark-scheme-*, mocks sets1-4 32)
 - RV - Other Materials/Prediction Exams: 2 Eco PDFs (M25 P2, P3; no MS)
Access mirrors pipeline/economics-alt/sample_check.py: SeleniumBase UC
harvest -> curl_cffi Chrome session, fully-encoded path. Polite sequential,
0.5s between files. Idempotent: skips files whose size already matches index.
Outputs: data/corpus/predicted-economics/{papers,markschemes}/ + text/*.txt
via pdftotext -layout, and fetch_log.json. Order: M26 -> mocks -> 2025 -> RV.
"""
import hashlib, json, os, sqlite3, subprocess, sys, tempfile, time, urllib.parse

REPO = "/Users/sid/Documents/proj/ib-questionbank"
CORPUS = os.path.join(REPO, "data/corpus/predicted-economics")
HOST = "https://repo.pirateib.sh"
CACHE = os.path.join(tempfile.gettempdir(), "ib_alt_cf_session.json")
INDEX = os.path.expanduser("~/ib-resource-scraping/store/index.sqlite")

def inventory():
    c = sqlite3.connect(f"file://{INDEX}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    rows = c.execute(
        "SELECT name,parent,size,url FROM remote_files "
        "WHERE source LIKE 'tfm:%' AND name LIKE '%.pdf' AND "
        "((parent='Revision Dojo Archive/predictedpapers' AND lower(name) LIKE '%econom%') "
        " OR (parent='RV - Other Materials/Prediction Exams' AND lower(name) LIKE '%economics%'))"
    ).fetchall()
    out = [dict(r) for r in rows]
    def rank(r):
        n = r["name"].lower()
        if n.startswith("m26-"): return (0, n)
        if n.startswith("mock-"): return (1, n)
        if "rv -" in (r["parent"].lower()) or "prediction exams" in r["parent"].lower() and "economics" in n and "rv" in r["parent"].lower(): return (3, n)
        return (2, n)
    # RV parent check explicit
    for r in out:
        if r["parent"].startswith("RV "): r["_rank"] = 3
        elif r["name"].lower().startswith("m26-"): r["_rank"] = 0
        elif r["name"].lower().startswith("mock-"): r["_rank"] = 1
        else: r["_rank"] = 2
    out.sort(key=lambda r: (r["_rank"], r["name"].lower()))
    return out

def harvest():
    if os.path.exists(CACHE):
        try:
            cached = json.load(open(CACHE))
            if time.time() - cached.get("ts", 0) < 20 * 60:
                return cached
        except Exception: pass
    sys.path.insert(0, os.path.expanduser("~/ib-resource-scraping"))
    from ib_scrape.connectors import uc_harvest
    h = uc_harvest.harvest(HOST, wait=25)
    h["ts"] = time.time()
    with open(CACHE, "w") as f: json.dump(h, f)
    os.chmod(CACHE, 0o600)
    return h

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
    return h.hexdigest()

def main():
    inv = inventory()
    print(f"inventory: {len(inv)} files")
    for r in inv: print(" ", r["parent"] + "/" + r["name"], r["size"])
    if "--list-only" in sys.argv: return 0
    from curl_cffi import requests as cr
    harv = harvest()
    sess = cr.Session(impersonate="chrome")
    sess.headers.update({"User-Agent": harv["ua"]}); sess.cookies.update(harv["cookies"])
    log = []
    for sub in ("papers", "markschemes", "text"):
        os.makedirs(os.path.join(CORPUS, sub), exist_ok=True)
    for r in inv:
        name = r["name"]; low = name.lower()
        is_ms = ("markscheme" in low or "mark-scheme" in low)
        destdir = os.path.join(CORPUS, "markschemes" if is_ms else "papers")
        dest = os.path.join(destdir, name)
        rel = r["parent"] + "/" + name
        expected = int(r["size"]) if str(r["size"]).isdigit() else None
        entry = {"name": name, "parent": r["parent"], "url": r["url"],
                 "expected_bytes": expected, "role": "markscheme" if is_ms else "paper"}
        if os.path.exists(dest) and expected and os.path.getsize(dest) == expected:
            entry["status"] = "cached"; entry["bytes"] = expected
            print("CACHED", name)
        else:
            url = HOST + "/" + urllib.parse.quote(rel, safe="")
            try:
                resp = sess.get(url, timeout=120)
                if resp.status_code != 200 or len(resp.content) < 500:
                    raise RuntimeError(f"HTTP {resp.status_code} {len(resp.content)}B")
                with open(dest, "wb") as f: f.write(resp.content)
                entry["status"] = "downloaded"; entry["bytes"] = len(resp.content); entry["fetch_url"] = url
                print("OK", entry["bytes"], name)
            except Exception as e:
                entry["status"] = f"FAILED: {e}"; print("FAIL", name, e)
                log.append(entry); time.sleep(0.5); continue
        if os.path.exists(dest):
            entry["sha256"] = sha256(dest)
            txt = os.path.join(CORPUS, "text", name[:-4] + ".txt")
            if not os.path.exists(txt):
                subprocess.run(["pdftotext", "-layout", dest, txt], timeout=120)
            try:
                pi = subprocess.run(["pdfinfo", dest], capture_output=True, text=True, timeout=60)
                entry["pages"] = int([l.split(":")[1] for l in pi.stdout.splitlines() if l.startswith("Pages:")][0])
            except Exception: entry["pages"] = None
        log.append(entry); time.sleep(0.5)
    with open(os.path.join(CORPUS, "fetch_log.json"), "w") as f:
        json.dump(log, f, indent=1)
    ok = sum(1 for e in log if e["status"] in ("downloaded", "cached"))
    print(f"{ok}/{len(log)} ok")
    return 0 if ok == len(log) else 1

if __name__ == "__main__":
    sys.exit(main())
