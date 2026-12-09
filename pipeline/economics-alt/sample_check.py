#!/usr/bin/env python3
"""Bounded sample inspector for alternative Economics question sources.

Purpose
-------
Answer one question honestly, per source: *what is this file, actually?*
It downloads a small, fixed sample (never a bulk harvest) from the local
repo.pirateib.sh index, extracts first-page text, and writes `samples.json`
with byte sizes, sha256, page counts and content signals.

Sources (all resolved through ~/ib-resource-scraping/manifests/tfm_ROOT.json):
  dojo         Revision Dojo Archive — predictedpapers (Economics) + 1 exemplar
               + 1 cheatsheet, to see what the opaque UUID folders contain
  sme          SaveMyExams sme-assets-pdfs — 10 deterministic random PDFs
  rv           RV - Other Materials/Prediction Exams — the 2 Economics files
  bananaomics  Bananaomics 2022 — 2 teaching-note PDFs
  thinkib      ThinkIB/bm_econ/economics.html — snapshot page
  ibq          IB QUESTIONBANKS 6th ed. — official IB Questionbank Economics:
               current (First exams 2022) syllabus tree + two section pages
               + one old-syllabus question node

Access: repo.pirateib.sh is behind Cloudflare. A SeleniumBase UC headless
harvest supplies cf_clearance; curl_cffi replays it with Chrome TLS. The
harvested cookie is cached outside the repo (in $TMPDIR) for ~20 minutes.

Usage (downloads need SeleniumBase + curl_cffi; on this machine):
  ~/ib-resource-scraping/.venv/bin/python pipeline/economics-alt/sample_check.py --source all
  ~/ib-resource-scraping/.venv/bin/python pipeline/economics-alt/sample_check.py --source dojo --limit 7
  python3 pipeline/economics-alt/sample_check.py --source ibq --list-only   # manifest only

Outputs:
  data/mapping/economics-alt/samples/<source>/...
  data/mapping/economics-alt/samples.json
"""
import argparse
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse

HOST = "https://repo.pirateib.sh"
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(REPO, "data", "mapping", "economics-alt", "samples")
MANIFEST_JSON = os.path.join(OUT, "samples.json")
TFM_MANIFEST = os.path.expanduser("~/ib-resource-scraping/manifests/tfm_ROOT.json")
CACHE = os.path.join(tempfile.gettempdir(), "ib_alt_cf_session.json")
CACHE_TTL = 20 * 60


# ---------------------------------------------------------------- manifest

def load_manifest():
    with open(TFM_MANIFEST) as f:
        return json.load(f)


def rows(manifest, parent, suffix=None):
    out = [r for r in manifest if (r.get("parent") or "") == parent]
    if suffix:
        out = [r for r in out if r["name"].lower().endswith(suffix)]
    return sorted(out, key=lambda r: r["name"])


def plan(manifest, source, limit):
    """Return [(relative_path, name)] for one source. Deterministic."""
    p = "Revision Dojo Archive/predictedpapers"
    if source == "dojo":
        wanted = [
            "mock-economics-paper-1-hl-set-1.pdf",
            "m26-economics-predicted-paper-1-hl.pdf",
            "m26-economics-predicted-paper-2-sl-hl.pdf",
            "m26-economics-predicted-paper-3-hl.pdf",
            "ib-economics-prediction-paper-1-hl.pdf",
        ]
        files = [(p + "/" + n, n) for n in wanted]
        files.append(("Revision Dojo Archive/exemplars/" +
                      rows(manifest, "Revision Dojo Archive/exemplars", ".pdf")[0]["name"],
                      rows(manifest, "Revision Dojo Archive/exemplars", ".pdf")[0]["name"]))
        files.append(("Revision Dojo Archive/cheatsheets/" +
                      rows(manifest, "Revision Dojo Archive/cheatsheets", ".pdf")[0]["name"],
                      rows(manifest, "Revision Dojo Archive/cheatsheets", ".pdf")[0]["name"]))
        return files[:limit]
    if source == "sme":
        rs = rows(manifest, "SaveMyExams/sme-assets-pdfs", ".pdf")
        picked = random.Random(42).sample(rs, min(limit, len(rs)))
        return [(r["parent"] + "/" + r["name"], r["name"]) for r in sorted(picked, key=lambda x: x["name"])]
    if source == "rv":
        parent = "RV - Other Materials/Prediction Exams"
        rs = [r for r in rows(manifest, parent, ".pdf") if "economics" in r["name"].lower()]
        return [(r["parent"] + "/" + r["name"], r["name"]) for r in rs[:limit]]
    if source == "bananaomics":
        wanted = [
            "Bananaomics 2022/Unit 2 - Microeconomics/PDF/2.1 Demand.pdf",
            "Bananaomics 2022/Unit 4 - The Global Economy/PDF/4.1 - Benefits of International Trade.pdf",
        ]
        return [(w, os.path.basename(w)) for w in wanted[:limit]]
    if source == "thinkib":
        return [
            ("ThinkIB/bm_econ/economics.html", "economics.html"),
            ("ThinkIB/bm_econ/economics/page/4332/exam-style-questions.html",
             "exam-style-questions.html"),
        ][:limit]
    if source == "ibq":
        b = ("IB QUESTIONBANKS/6. Sixth Edition - 2025 Sciences/questionbank/en/"
             "teachers/pirateIB/questionbanks/48-dp-economics")
        wanted = [
            (b + "/syllabus_sections.html", "syllabus_sections.html"),
            (b + "/syllabus_sections/5329.html", "current_2.1_demand.html"),
            (b + "/syllabus_sections/5364.html", "current_2.1.1_law_of_demand.html"),
            (b + "/syllabus_sections/5343.html", "current_3.3_macro_objectives.html"),
            (b + "/question_node_trees/6623.html", "old_18M_P1_Q1.html"),
            (b + "/question_node_trees/29103.html", "current_22N_P2_Q1ai.html"),
        ]
        return wanted[:limit]
    raise SystemExit("unknown source " + source)


# ---------------------------------------------------------------- access

def harvest():
    """Return {cookies, ua}; reuse a short-lived cache."""
    if os.path.exists(CACHE):
        try:
            cached = json.load(open(CACHE))
            if time.time() - cached.get("ts", 0) < CACHE_TTL:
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


def session_from(harvested):
    from curl_cffi import requests as cr
    s = cr.Session(impersonate="chrome")
    s.headers.update({"User-Agent": harvested["ua"]})
    s.cookies.update(harvested["cookies"])
    return s


def fetch(session, relpath, dest):
    """Direct file fetch. Percent-encoding every slash passes the WAF."""
    url = HOST + "/" + urllib.parse.quote(relpath, safe="")
    r = session.get(url, timeout=120)
    if r.status_code != 200 or len(r.content) < 200:
        raise RuntimeError(f"HTTP {r.status_code}, {len(r.content)} bytes: {relpath}")
    with open(dest, "wb") as f:
        f.write(r.content)
    return url, len(r.content)


# ---------------------------------------------------------------- inspect

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pdf_info(path):
    try:
        r = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=60)
        meta = {}
        for line in r.stdout.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        pages = int(meta.get("Pages", "0") or 0)
    except Exception:
        meta, pages = {}, 0
    try:
        r = subprocess.run(["pdftotext", "-f", "1", "-l", "2", "-layout", path, "-"],
                           capture_output=True, text=True, timeout=90)
        text = r.stdout
    except Exception:
        text = ""
    return pages, meta, text


def html_info(path):
    t = open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r"<title>(.*?)</title>", t, re.S)
    body = re.sub(r"<(script|style).*?</\1>", " ", t, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", body)
    import html as h
    text = h.unescape(re.sub(r"\s+", " ", text))
    return 1, {"Title": (m.group(1).strip() if m else "")}, text


def classify(name, text, meta):
    low = (name + " " + text[:4000] + " " + json.dumps(meta)).lower()
    refs = sorted(set(re.findall(r"\b\d{2}[MN]\.\d\.[A-Z]{2}\.TZ\d\.[0-9]+[a-z.]*", text)))
    sig = {
        "ref_codes": refs[:6],
        "n_ref_codes": len(refs),
        "is_ib_questionbank": "ib questionbank" in low,
        "is_revision_dojo": "revisiondojo" in low,
        "is_save_my_exams": "save my exams" in low or "savemyexams" in low,
        "is_inthinking": "inthinking" in low,
        "says_mock_or_predicted": any(k in low for k in ("mock", "predicted", "prediction exam")),
        "says_markscheme": "markscheme" in low or "mark scheme" in low,
        "ib_copyright": "international baccalaureate" in low,
        "has_2022_syllabus_markers": any(k in low for k in (
            "first exams 2022", "unit 1: introduction to economics",
            "the global economy", "behavioural economics", "nine central concepts")),
        "old_syllabus_markers": any(k in low for k in (
            "last exams 2021", "competitive markets: demand and supply")),
        "paper_words": any(k in low for k in ("paper 1", "paper 2", "paper 3")),
    }
    if sig["is_ib_questionbank"] and sig["n_ref_codes"]:
        verdict = "real past-paper question(s) with reference codes (official IB QB)"
    elif sig["is_ib_questionbank"]:
        verdict = "IB Questionbank index/syllabus page (no question text)"
    elif sig["is_inthinking"]:
        verdict = "teacher-site page/navigation snapshot (no questions in sample)"
    elif sig["is_revision_dojo"] or (sig["says_mock_or_predicted"] and sig["says_markscheme"]):
        verdict = "commercial mock/predicted paper (not a real past paper)"
    elif sig["is_save_my_exams"]:
        verdict = "Save My Exams original topic material (not a past paper)"
    elif sig["says_mock_or_predicted"]:
        verdict = "mock/predicted material (not a real past paper)"
    elif sig["ib_copyright"]:
        verdict = "IB-authored document (could be past paper or official support material)"
    else:
        verdict = "notes / teaching material (not questions)"
    return verdict, sig


def snippet(text, n=700):
    return re.sub(r"\s+", " ", text).strip()[:n]


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="all",
                    choices=["dojo", "sme", "rv", "bananaomics", "thinkib", "ibq", "all"])
    ap.add_argument("--limit", type=int, default=10, help="max files for this source")
    ap.add_argument("--list-only", action="store_true")
    args = ap.parse_args()

    manifest = load_manifest()
    sources = ["dojo", "sme", "rv", "bananaomics", "thinkib", "ibq"] \
        if args.source == "all" else [args.source]

    entries = []
    if os.path.exists(MANIFEST_JSON):
        try:
            entries = json.load(open(MANIFEST_JSON)).get("samples", [])
        except Exception:
            entries = []
    # drop previous entries for the sources we are about to refresh
    entries = [e for e in entries if e["source"] not in sources]

    sess = None
    for src in sources:
        todo = plan(manifest, src, args.limit)
        if not todo:
            print(f"[{src}] no candidates"); continue
        if args.list_only:
            print(f"[{src}] {len(todo)} candidates (limit {args.limit})")
            for rel, name in todo:
                print("   ", rel)
            continue
        if sess is None:
            sess = session_from(harvest())
        sdir = os.path.join(OUT, src)
        os.makedirs(sdir, exist_ok=True)
        for rel, name in todo:
            dest = os.path.join(sdir, name.replace(" ", "_"))
            try:
                url, nbytes = fetch(sess, rel, dest)
            except Exception as e:
                print(f"[{src}] FAIL {rel}: {e}")
                continue
            if dest.endswith(".pdf"):
                pages, meta, text = pdf_info(dest)
            else:
                pages, meta, text = html_info(dest)
            verdict, sig = classify(name, text, meta)
            e = {
                "source": src,
                "url": url,
                "path": os.path.relpath(dest, REPO),
                "name": name,
                "parent": os.path.dirname(rel),
                "bytes": os.path.getsize(dest),
                "sha256": sha256(dest),
                "pages": pages,
                "title": meta.get("Title", ""),
                "verdict": verdict,
                "signals": sig,
                "first_page": snippet(text),
            }
            entries.append(e)
            print(f"[{src}] {e['bytes']:>8d}  p{e['pages']:<3d}  {verdict:<60s} {name}")

    if not args.list_only:
        os.makedirs(os.path.dirname(MANIFEST_JSON), exist_ok=True)
        summary = {}
        for e in entries:
            s = summary.setdefault(e["source"], {"files": 0, "bytes": 0})
            s["files"] += 1
            s["bytes"] += e["bytes"]
        with open(MANIFEST_JSON, "w") as f:
            json.dump({"samples": entries, "summary": summary}, f, indent=1)
        print(f"\n{len(entries)} samples, {sum(e['bytes'] for e in entries)} bytes "
              f"-> {os.path.relpath(MANIFEST_JSON, REPO)}")


if __name__ == "__main__":
    sys.exit(main())
