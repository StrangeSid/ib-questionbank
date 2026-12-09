#!/usr/bin/env python3
"""Download predicted BM/Psych/English papers from LOCAL index only.

Sources (~/ib-resource-scraping/store/index.sqlite remote_files):
 - RDA tfm `Revision Dojo Archive/predictedpapers`: BM m26 (P2 SL/HL, P3 HL;
   NO P1 in index), Psych m26 (P1/P2 SL+HL, P3 HL) + older unprefixed set,
   English Lang&Lit m26 P1 SL/HL, English Lit m26 (eng-lit P1 SL/HL, P2),
   older unprefixed English A sets.
 - RV tfm `RV - Other Materials/Prediction Exams`: English LL M25 P1/P2.
 - French/Spanish/German/Hindi B/ab predicted/mock: NONE in index
   (only textbooks / StudyIB teaching pages) -> recorded zero, no download.
Access: tfm host via SeleniumBase UC harvest -> curl_cffi Chrome session
(mirrors pipeline/predicted-stem/fetch_papers.py). Run with
~/ib-resource-scraping/.venv/bin/python.
Outputs: data/corpus/predicted-humlang/{papers,markschemes}/ + text/*.txt
(pdftotext -layout) + fetch_log.json. Idempotent on exact byte size.
Canonical names: <SRC>-<SUBJ>-<LEV>-<COLL>-<PAPER>[MS].pdf
Order: RDA m26 -> RDA unprefixed -> RV.
"""
import hashlib, json, os, sqlite3, subprocess, sys, tempfile, time

REPO = "/Users/sid/Documents/proj/ib-questionbank"
CORPUS = os.path.join(REPO, "data/corpus/predicted-humlang")
HOST = "https://repo.pirateib.sh"
CACHE = os.path.join(tempfile.gettempdir(), "ib_alt_cf_session.json")
INDEX = os.path.expanduser("~/ib-resource-scraping/store/index.sqlite")

# (orig_name, canon) -- bounded explicit set found in index
ITEMS = [
    # BM m26
    ("m26-business-management-predicted-paper-2-sl.pdf", "RDA-BM-SL-M26-P2.pdf"),
    ("m26-business-management-predicted-paper-2-sl-markscheme.pdf", "RDA-BM-SL-M26-P2MS.pdf"),
    ("m26-business-management-predicted-paper-2-hl.pdf", "RDA-BM-HL-M26-P2.pdf"),
    ("m26-business-management-predicted-paper-2-hl-markscheme.pdf", "RDA-BM-HL-M26-P2MS.pdf"),
    ("m26-business-management-predicted-paper-3.pdf", "RDA-BM-HL-M26-P3.pdf"),
    ("m26-business-management-predicted-paper-3-markscheme.pdf", "RDA-BM-HL-M26-P3MS.pdf"),
    # Psych m26
    ("m26-psychology-predicted-paper-1-sl.pdf", "RDA-PSY-SL-M26-P1.pdf"),
    ("m26-psychology-predicted-paper-1-sl-markscheme.pdf", "RDA-PSY-SL-M26-P1MS.pdf"),
    ("m26-psychology-predicted-paper-1-hl.pdf", "RDA-PSY-HL-M26-P1.pdf"),
    ("m26-psychology-predicted-paper-1-hl-markscheme.pdf", "RDA-PSY-HL-M26-P1MS.pdf"),
    ("m26-psychology-predicted-paper-2-sl.pdf", "RDA-PSY-SL-M26-P2.pdf"),
    ("m26-psychology-predicted-paper-2-sl-markscheme.pdf", "RDA-PSY-SL-M26-P2MS.pdf"),
    ("m26-psychology-predicted-paper-2-hl.pdf", "RDA-PSY-HL-M26-P2.pdf"),
    ("m26-psychology-predicted-paper-2-hl-markscheme.pdf", "RDA-PSY-HL-M26-P2MS.pdf"),
    ("m26-psychology-predicted-paper-3-hl.pdf", "RDA-PSY-HL-M26-P3.pdf"),
    ("m26-psychology-predicted-paper-3-hl-markscheme.pdf", "RDA-PSY-HL-M26-P3MS.pdf"),
    # Psych older unprefixed
    ("psychology-sl-and-hl-predicted-paper-1.pdf", "RDA-PSY-HLSL-UNK-P1.pdf"),
    ("psychology-sl-and-hl-predicted-paper-1-markscheme.pdf", "RDA-PSY-HLSL-UNK-P1MS.pdf"),
    ("psychology-sl-predicted-paper-2.pdf", "RDA-PSY-SL-UNK-P2.pdf"),
    ("psychology-sl-predicted-paper-2-markscheme.pdf", "RDA-PSY-SL-UNK-P2MS.pdf"),
    ("psychology-hl-predicted-paper-2.pdf", "RDA-PSY-HL-UNK-P2.pdf"),
    ("psychology-hl-predicted-paper-2-markscheme.pdf", "RDA-PSY-HL-UNK-P2MS.pdf"),
    ("psychology-hl-predicted-paper-3.pdf", "RDA-PSY-HL-UNK-P3.pdf"),
    ("psychology-hl-predicted-paper-3-markscheme.pdf", "RDA-PSY-HL-UNK-P3MS.pdf"),
    # English A Lang&Lit m26 P1
    ("m26-english-language-and-literature-predicted-paper-1-sl.pdf", "RDA-ENGLL-SL-M26-P1.pdf"),
    ("m26-english-language-and-literature-predicted-paper-1-sl-markscheme.pdf", "RDA-ENGLL-SL-M26-P1MS.pdf"),
    ("m26-english-language-and-literature-predicted-paper-1-hl.pdf", "RDA-ENGLL-HL-M26-P1.pdf"),
    ("m26-english-language-and-literature-predicted-paper-1-hl-markscheme.pdf", "RDA-ENGLL-HL-M26-P1MS.pdf"),
    # English A Literature m26 (eng-lit)
    ("m26-eng-lit-p1-sl.pdf", "RDA-ENLIT-SL-M26-P1.pdf"),
    ("m26-eng-lit-p1-sl-markscheme.pdf", "RDA-ENLIT-SL-M26-P1MS.pdf"),
    ("m26-eng-lit-p1-hl.pdf", "RDA-ENLIT-HL-M26-P1.pdf"),
    ("m26-eng-lit-p1-markscheme.pdf", "RDA-ENLIT-HLSL-M26-P1MS.pdf"),
    ("m26-eng-lit-p2.pdf", "RDA-ENLIT-HLSL-M26-P2.pdf"),
    ("m26-eng-lit-p2-markscheme.pdf", "RDA-ENLIT-HLSL-M26-P2MS.pdf"),
    # English older unprefixed
    ("english-a-language-and-literature-standard-and-higher-level-predicted-paper-1.pdf", "RDA-ENGLL-HLSL-UNK-P1.pdf"),
    ("english-a-language-and-literature-standard-and-higher-level-predicted-paper-1-model-answer.pdf", "RDA-ENGLL-HLSL-UNK-P1MS.pdf"),
    ("english-a-literature-language-and-literature-standard-and-higher-level-predicted-paper-2.pdf", "RDA-ENGLL-HLSL-UNK-P2.pdf"),
    ("english-a-literature-language-and-literature-standard-and-higher-level-predicted-paper-2-model.pdf", "RDA-ENGLL-HLSL-UNK-P2MS.pdf"),
    ("english-a-literature-standard-and-higher-level-predicted-paper-1.pdf", "RDA-ENLIT-HLSL-UNK-P1.pdf"),
    ("english-a-literature-standard-and-higher-level-predicted-paper-1-model-answers.pdf", "RDA-ENLIT-HLSL-UNK-P1MS.pdf"),
    # RV Prediction Exams M25 English LL
    ("English Language & Literature SL&HL Prediction Exam M25 - P1.pdf", "RV-ENGLL-HLSL-M25-P1.pdf"),
    ("English Language & Literature SL&HL Prediction Exam M25 - P2.pdf", "RV-ENGLL-HLSL-M25-P2.pdf"),
]


def inventory():
    c = sqlite3.connect(f"file://{INDEX}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    out = []
    want = {n: canon for n, canon in ITEMS}
    ph = ",".join("?" * len(want))
    for r in c.execute(f"SELECT name,parent,size,url,source FROM remote_files "
                       f"WHERE source LIKE 'tfm:%' AND name IN ({ph})",
                       list(want)):
        canon = want[r["name"]]
        is_ms = canon.endswith("MS.pdf")
        url = r["url"].replace("&amp;", "&").replace(" ", "%20")
        out.append({"canon": canon, "orig_name": r["name"], "parent": r["parent"],
                    "size": r["size"], "url": url, "src": canon.split("-")[0],
                    "is_ms": is_ms})
    missing = set(want) - {r["orig_name"] for r in out}
    for m in sorted(missing):
        print("MISSING IN INDEX:", m)
    out.sort(key=lambda r: r["canon"])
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
    print(f"inventory: {len(inv)} files (expected {len(ITEMS)})")
    for r in inv:
        print(" ", r["canon"], "<-", r["orig_name"], r["size"])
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
        entry = {"canon": r["canon"], "orig_name": r["orig_name"], "parent": r["parent"],
                 "url": r["url"], "expected_bytes": expected,
                 "role": "markscheme" if r["is_ms"] else "paper",
                 "src": r["src"]}
        if os.path.exists(dest) and expected and os.path.getsize(dest) == expected:
            entry["status"] = "cached"; entry["bytes"] = expected
        else:
            try:
                resp = sess.get(r["url"], timeout=60)
                if resp.status_code != 200 or not resp.content[:4] == b"%PDF":
                    entry["status"] = f"FAIL http={resp.status_code} head={resp.content[:20]!r}"
                    log.append(entry); print("FAIL", r["canon"], entry["status"]); continue
                with open(dest, "wb") as f:
                    f.write(resp.content)
                entry["status"] = "downloaded"; entry["bytes"] = len(resp.content)
                time.sleep(0.5)
            except Exception as e:
                entry["status"] = f"ERROR {e!r}"; log.append(entry); print("ERROR", r["canon"], e); continue
        entry["sha256"] = sha256(dest)
        entry["file"] = os.path.relpath(dest, REPO)
        if expected and entry["bytes"] != expected:
            entry["size_mismatch"] = True
        # text extract
        txt = os.path.join(CORPUS, "text", r["canon"][:-4] + ".txt")
        subprocess.run(["pdftotext", "-layout", dest, txt], capture_output=True)
        entry["text_file"] = os.path.relpath(txt, REPO) if os.path.exists(txt) else None
        entry["text_bytes"] = os.path.getsize(txt) if os.path.exists(txt) else 0
        log.append(entry)
        print(f'OK {entry["status"]} {entry["bytes"]} {entry["sha256"][:12]} {r["canon"]}')
    with open(os.path.join(CORPUS, "fetch_log.json"), "w") as f:
        json.dump({"files": log, "n": len(log)}, f, indent=1)
    ok = sum(1 for e in log if e.get("sha256"))
    print(f"\n{ok}/{len(log)} downloaded -> {CORPUS}/fetch_log.json")


if __name__ == "__main__":
    sys.exit(main())
