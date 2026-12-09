#!/usr/bin/env python3
"""Content pass for Pestle lane: sample-check Pestle records that claim a real
session (question_id session/paper/level) against (a) already-local past-paper
texts in data/corpus/*/text, (b) xtreme PDFs located via the local index
(~/ib-resource-scraping/store/index.sqlite remote_files, source='xtreme'),
downloaded into data/corpus/pestle/verify/, (c) specimen PDFs from
data/inventory/papers.jsonl for SPM.* records.

Probe = first 90 alnum chars of stem_text must appear in the normalized paper
text. Markscheme probe = first 60 alnum chars of first non-image MS part.
Verdicts per check recorded in data/mapping/pestle/content_pass.json.
"""
import collections, hashlib, json, os, re, sqlite3, subprocess, sys, time, urllib.parse

ROOT = "/Users/sid/Documents/proj/ib-questionbank"
VERIFY = os.path.join(ROOT, "data", "corpus", "pestle", "verify")
IDX = os.path.expanduser("~/ib-resource-scraping/store/index.sqlite")
MONTH = {"05": "May", "11": "November"}
SUBJ_TOKEN = {
    "Economics": "Economics", "Business Management": "Business_management",
    "Computer Science": "Computer_science", "Psychology": "Psychology",
    "Biology": "Biology", "Chemistry": "Chemistry", "Physics": "Physics",
    "Environmental Systems and Societies": "Environmental",
    "Geography": "Geography", "History": "History",
    "Sports Exercise Health Science": "Sports",
    "Design Technology": "Design_technology", "Digital Society": "Digital_society",
}
LOCAL_SUBJ = {"Economics": "eco", "Business Management": "bm", "Psychology": "psy",
              "Biology": "bio", "Chemistry": "chem", "Physics": "phys"}

def alnum(t): return re.sub(r"[^a-z0-9]", "", (t or "").lower())

def probe_of(rec):
    a = alnum(rec.get("stem_text"))
    return a[:90] if len(a) >= 40 else ""

def ms_probe_of(rec):
    for v in (rec.get("markscheme", {}).get("parts") or {}).values():
        a = alnum(v)
        if len(a) >= 40 and "image" not in a[:20]:
            return a[:60]
    return ""

def local_texts():
    """(token, session) -> list of (path, alnum text)"""
    out = collections.defaultdict(list)
    for lane in ("economics", "economics-old", "eco-bm-psych", "sciences"):
        d = os.path.join(ROOT, "data", "corpus", lane, "text")
        if not os.path.isdir(d): continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".txt"): continue
            m = re.search(r"(20\d{2}-(?:05|11))", fn)
            if not m: continue
            sess = m.group(1)
            low = fn.lower()
            token = None
            for t in ("eco", "bm", "psy", "bio", "chem", "phys"):
                if ("_" + t + "_") in low or low.startswith(t + "-") or ("-" + t + "-") in low or ("_" + t + ".") in low:
                    token = t; break
            if not token:
                # sciences lane: BIO-HL-2025-05-... / CHEM-... / PHYS-...
                up = fn.upper()
                for t, p in (("bio", "BIO-"), ("chem", "CHEM-"), ("phys", "PHYS-")):
                    if up.startswith(p + "-") or up.startswith(p): token = t; break
            if not token: continue
            try:
                txt = open(os.path.join(d, fn), encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            out[(token, sess)].append((os.path.join("data/corpus", lane, "text", fn), alnum(txt),
                                       "markscheme" in low))
    return out

def pdf_to_text(pdf):
    txtp = pdf + ".txt"
    if not os.path.exists(txtp):
        r = subprocess.run(["pdftotext", "-layout", pdf, txtp], capture_output=True, timeout=180)
        if r.returncode != 0 or not os.path.exists(txtp):
            return None
    return alnum(open(txtp, encoding="utf-8", errors="ignore").read())

def download(url):
    os.makedirs(VERIFY, exist_ok=True)
    h = hashlib.sha1(url.encode()).hexdigest()[:16]
    pdf = os.path.join(VERIFY, h + ".pdf")
    if not os.path.exists(pdf):
        enc = urllib.parse.quote(url, safe=":/?&=+%")
        r = subprocess.run(["curl", "-sL", "--fail", "--max-time", "120",
                            "-A", "Mozilla/5.0 (Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
                            "-o", pdf, enc],
                           capture_output=True, timeout=150)
        if r.returncode != 0:
            try: os.remove(pdf)
            except Exception: pass
            return None
    return pdf

def xtreme_candidates(con, subj, sess, paper, level):
    token = SUBJ_TOKEN.get(subj)
    if not token or not sess or "-" not in sess: return []
    y, mm = sess.split("-")
    month = MONTH.get(mm, "")
    pnum = re.match(r"(\d)", str(paper or ""))
    like_month = f"%{month} {y} Examination Session%"
    rows = con.execute(
        "SELECT url FROM remote_files WHERE source='xtreme' AND url LIKE ? AND name LIKE ? ORDER BY url",
        (like_month, f"%{token}%")).fetchall()
    urls = [r[0] for r in rows if r[0].lower().endswith(".pdf")]
    def score(u):
        lu = u.lower(); s = 0
        if "_french" in lu or "_spanish" in lu: s -= 50
        if "markscheme" in lu: s -= 30
        if pnum and f"paper_{pnum.group(1)}" in lu.replace("-", "_"): s += 10
        if f"paper{pnum.group(1) if pnum else ''}" in lu.replace("_", ""): s += 5
        if level and level.upper() in lu.upper(): s += 3
        if "tz1" in lu: s += 2
        return s
    return sorted(urls, key=score, reverse=True)

def check_record(rec, local, con, try_download=True):
    res = {"id": rec["id"], "subject": rec["subject"], "claimed_session": rec.get("session"),
           "claimed_paper": rec.get("paper"), "claimed_level": rec.get("source", {}).get("level_claim"),
           "tz_claim": rec.get("tz")}
    probe = probe_of(rec)
    if len(probe) < 40:
        res["verdict"] = "probe_too_short"; return res
    res["probe"] = probe[:60]
    token = LOCAL_SUBJ.get(rec["subject"])
    sess = rec.get("session")
    # (a) local texts
    if token and sess:
        for path, atxt, is_ms in local.get((token, sess), []):
            if probe in atxt:
                res["verdict"] = "stem_found_local"; res["evidence"] = path
                mp = ms_probe_of(rec)
                if mp:
                    res["ms_probe_found"] = mp in atxt
                return res
    # (b) xtreme download
    if try_download and sess and re.match(r"^20\d{2}-(05|11)$", sess or ""):
        cands = xtreme_candidates(con, rec["subject"], sess, rec.get("paper"), res["claimed_level"])
        tried = []
        for url in cands[:4]:
            tried.append(url)
            pdf = download(url)
            if not pdf: continue
            atxt = pdf_to_text(pdf)
            if atxt is None: continue
            if probe in atxt:
                res["verdict"] = "stem_found_xtreme"; res["evidence"] = url
                mp = ms_probe_of(rec)
                if mp: res["ms_probe_found"] = mp in atxt
                return res
        res["verdict"] = "stem_not_found"; res["tried"] = tried[:4]
        return res
    res["verdict"] = "no_local_or_downloadable_source"
    return res

def sample(records, n=6):
    cands = [r for r in records if r.get("session") and re.match(r"^20\d{2}-(05|11)$", r["session"])
             and len(alnum(r.get("stem_text"))) >= 100]
    cands.sort(key=lambda r: (r["session"], r["paper"] or "", r["id"]))
    if len(cands) <= n: return cands
    step = len(cands) / float(n)
    return [cands[int(i * step)] for i in range(n)]

def main():
    recs = [json.loads(l) for l in open(os.path.join(ROOT, "data/mapping/pestle/questions.jsonl"))]
    local = local_texts()
    con = sqlite3.connect(f"file:{IDX}?mode=ro", uri=True)
    results = []
    by_subj = collections.defaultdict(list)
    for r in recs: by_subj[r["subject"]].append(r)
    for subj in sorted(by_subj):
        samp = sample(by_subj[subj], 6)
        for rec in samp:
            res = check_record(rec, local, con)
            res["kind"] = "session_sample"; results.append(res)
            print(f"[{subj}] {res['id']} sess={res['claimed_session']} -> {res['verdict']} {res.get('evidence','')}", flush=True)
            time.sleep(0.2)
    # Eco 22M special: all records vs 2022-05 local texts (any TZ)
    eco22 = [r for r in by_subj["Economics"] if r.get("session") == "2022-05"]
    eco22_res = []
    for rec in eco22:
        p = probe_of(rec); found = None
        for tok_sess, lst in local.items():
            if tok_sess[0] != "eco": continue
            for path, atxt, is_ms in lst:
                if p and p in atxt: found = path; break
            if found: break
        eco22_res.append({"id": rec["id"], "found_in": found})
        print(f"[ECO22M] {rec['id']} -> {found}", flush=True)
    # Specimen (SPM) checks vs inventory specimen PDFs
    inv = [json.loads(l) for l in open(os.path.join(ROOT, "data/inventory/papers.jsonl"))]
    spec_urls = {}
    for r in inv:
        if r.get("session") == "specimen":
            spec_urls.setdefault(r["subject"], (r.get("urls") or [None])[0])
    # map pestle subject -> specimen inventory subject
    spec_map = {"Biology": "Biology", "Chemistry": "Chemistry", "Physics": "Physics",
                "Mathematics AA": "Maths", "Mathematics AI": "Maths", "Economics": "Economics"}
    spec_texts = {}
    for psubj, isubj in spec_map.items():
        url = spec_urls.get(isubj)
        # Maths AA/AI both 'Maths': disambiguate by URL text
        if isubj == "Maths":
            want = "Analysis" if psubj.endswith("AA") else "Applications"
            url = [json.loads(l) for l in open(os.path.join(ROOT, "data/inventory/papers.jsonl"))
                   if json.loads(l).get("session") == "specimen" and json.loads(l).get("subject") == "Maths"]
            url = [next((u for u in (x.get("urls") or []) if want in u), None) for x in url]
            url = next((u for u in url if u), None)
        if not url: continue
        pdf = download(url)
        if pdf:
            t = pdf_to_text(pdf)
            if t: spec_texts[psubj] = (url, t)
    spm_res = []
    for subj in spec_map:
        cands = [r for r in by_subj.get(subj, []) if r.get("session") == "specimen" and len(alnum(r.get("stem_text"))) >= 60]
        cands.sort(key=lambda r: r["id"])
        picks = cands[:6]
        for rec in picks:
            p = probe_of(rec)
            entry = {"id": rec["id"], "subject": subj}
            if subj in spec_texts and p:
                url, atxt = spec_texts[subj]
                entry["found_in_specimen_pdf"] = p in atxt; entry["specimen_url"] = url
            else:
                entry["found_in_specimen_pdf"] = None
            spm_res.append(entry)
            print(f"[SPM {subj}] {rec['id']} -> {entry['found_in_specimen_pdf']}", flush=True)
    out = {"session_samples": results, "eco_2022_05_all": eco22_res, "specimen_samples": spm_res,
           "local_text_index": {f"{k[0]}@{k[1]}": len(v) for k, v in sorted(local.items())}}
    json.dump(out, open(os.path.join(ROOT, "data/mapping/pestle/content_pass.json"), "w"), indent=1, ensure_ascii=False)
    vc = collections.Counter(r["verdict"] for r in results)
    print("VERDICTS:", dict(vc))
    print("ECO22M found:", sum(1 for x in eco22_res if x["found_in"]), "/", len(eco22_res))
    print("SPM found:", sum(1 for x in spm_res if x.get("found_in_specimen_pdf")), "/", len(spm_res),
          "checked:", sum(1 for x in spm_res if x.get("found_in_specimen_pdf") is not None))

if __name__ == "__main__":
    main()
