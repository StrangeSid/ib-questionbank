#!/usr/bin/env python3
"""Download Maths AA/AI candidate PDFs from the LOCAL index only.

Discovery: ~/ib-resource-scraping/store/index.sqlite `fts` table (+ no Vercel/API).
Mirrors are deduped by (session, subject AA/AI, level, paper, tz, role);
after download, sha256 collisions across distinct keys are reported.

Source preference: xtreme (papers.xtremepape.rs, direct, no Cloudflare
challenge per ib_scrape/connectors/xtreme.py) > brilliantlearning (wp_rest
style direct PDF, same exam files - byte sizes match xtreme for spot-checked
papers) > tfm > dufs.  The tfm/dufs helpers in ib_scrape need Cloudflare
clearance cookies / a solved browser session; they are only used here as
fallback URL sources with plain `requests` + browser headers (copied
minimally from ib_scrape/config.py BROWSER), so a 403 on those hosts is
recorded as a failure for that mirror, not a hard crash.

Index quirks handled: brilliantlearning rows carry subject='2026' (year,
not the xtreme path), and Nov-2025 titles look like
`n25-maths-aa-sl-tz1-p1` / `-p1-ms` (no `paper_N`, no TZ for AI HL).
Parsing below falls back to those patterns; nothing is invented.

English only: titles containing _French/_Spanish/[German]/_German are skipped.

Examples:
  python3 download_candidates.py --dry-run --sessions 2026-05 2025-11
  python3 download_candidates.py --sessions 2026-05
Usage note: prints are flushed (background runs otherwise look silent).

Outputs:
  data/corpus/maths/<session>/MATHS-<AA|AI>-<SL|HL>-<TZ>-P<n>[-MS].pdf
    (TZ segment omitted when the index carries no tz, e.g. Nov 2025 AI HL)
  data/mapping/maths/papers.json  (merged with any existing manifest)
"""
import argparse, hashlib, json, re, sqlite3, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INDEX = Path.home() / "ib-resource-scraping" / "store" / "index.sqlite"
CORPUS = ROOT / "data" / "corpus" / "maths"
MANIFEST = ROOT / "data" / "mapping" / "maths" / "papers.json"

BROWSER = {  # copied from ~/ib-resource-scraping/ib_scrape/config.py
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/126.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://papers.xtremepape.rs/",
}
SOURCE_RANK = {"xtreme": 0, "brilliantlearning": 1, "wp_rest": 1}

SESSION_NAME = {
    "2026-05": "May 2026", "2025-11": "November 2025", "2025-05": "May 2025",
    "2024-11": "November 2024", "2024-05": "May 2024", "2023-11": "November 2023",
    "2023-05": "May 2023", "2022-11": "November 2022", "2022-05": "May 2022",
    "2021-11": "November 2021", "2021-05": "May 2021",
}
NON_ENGLISH = re.compile(r"(_French|_Spanish|_German|\[German\]|_Chinese|_Hindi)", re.I)


def source_rank(source: str) -> int:
    if source in SOURCE_RANK:
        return SOURCE_RANK[source]
    if source.startswith("tfm"):
        return 2
    if source.startswith("dufs"):
        return 3
    return 4


def parse_title(title, level, tz):
    """Return (course AA|AI, paper 'P<n>', level, tz) or None."""
    t = title.lower()
    if "analysis_and_approaches" in t or re.search(r"maths[-_]aa\b", t):
        course = "AA"
    elif "applications_and_interpretation" in t or re.search(r"maths[-_]ai\b", t):
        course = "AI"
    else:
        return None
    m = re.search(r"paper[_-]?(\d)", t) or re.search(r"-p(\d)(?:-ms)?(?:-x1)?\.?$|-p(\d)(?:-ms)?$", t)
    if not m:
        m2 = re.search(r"-p(\d)", t)
        if not m2:
            return None
        paper = "P" + m2.group(1)
    else:
        paper = "P" + (m.group(1) or m.group(2))
    lvl = level if level in ("SL", "HL") else None
    if not lvl:
        mm = re.search(r"-(sl|hl)(?:[-_]|$)", t)
        lvl = mm.group(1).upper() if mm else None
    if not lvl:
        return None
    tz_out = tz or ""
    if not tz_out:
        mm = re.search(r"tz(\d)", t)
        tz_out = ("TZ" + mm.group(1)) if mm else ""
    return course, paper, lvl, tz_out


def candidates(conn, sess_name):
    rows = conn.execute(
        "SELECT title,url,source,rtype,level,tz FROM fts "
        "WHERE sess=? AND rtype IN ('paper','markscheme') AND "
        "(subject LIKE '%/Mathematics/%' OR subject LIKE '%Mathematics%' "
        " OR title LIKE '%Mathematics_%' OR title LIKE '%maths-%' "
        " OR title LIKE '%Maths-%' OR title LIKE '%math%-%')",
        (sess_name,)).fetchall()
    groups, skipped = {}, []
    for title, url, source, rtype, level, tz in rows:
        if NON_ENGLISH.search(title):
            skipped.append((title, "non-english"))
            continue
        parsed = parse_title(title, level, tz)
        if not parsed:
            skipped.append((title, "unparsed"))
            continue
        course, paper, lvl, tz_out = parsed
        role = "markscheme" if (rtype == "markscheme" or "_markscheme" in title.lower()
                                or title.lower().endswith("-ms") or "-ms-x1" in title.lower()) else "paper"
        key = (course, lvl, paper, tz_out, role)
        groups.setdefault(key, []).append({"url": url, "source": source, "title": title})
    for key in groups:
        groups[key].sort(key=lambda c: source_rank(c["source"]))
    return groups, skipped


def local_name(session_code, course, level, tz, paper, role):
    stem = f"MATHS-{course}-{level}" + (f"-{tz}" if tz else "") + f"-{paper}"
    if role == "markscheme":
        stem += "-MS"
    return f"{session_code}/{stem}.pdf"


def has_text_layer(data: bytes) -> bool:
    """True if PyMuPDF extracts >=1000 chars. Some index mirrors are
    scanned-image PDFs (zero text, e.g. Nov2024 AA no-TZ xtreme files
    produced via LightPDF) while another mirror of the same exam has a
    text layer (brilliantlearning) — prefer the text mirror."""
    try:
        import pymupdf
        doc = pymupdf.open(stream=data, filetype="pdf")
        return sum(len(p.get_text()) for p in doc) >= 1000
    except Exception:
        return True  # cannot tell; accept the file


def fetch_one(args_tuple):
    session_code, key, cands, delay = args_tuple
    course, level, paper, tz, role = key
    subj = "Mathematics AA" if course == "AA" else "Mathematics AI"
    rel = local_name(session_code, course, level, tz, paper, role)
    dest = CORPUS / rel
    cached_scanned = None
    if dest.exists() and dest.stat().st_size > 0 and dest.read_bytes()[:4] == b"%PDF":
        if has_text_layer(dest.read_bytes()):
            # Bytes already on disk (e.g. first xtreme run, which only had xtreme
            # candidates). Attribute to the xtreme mirror when one exists.
            used = next((c for c in cands if c["source"] == "xtreme"), cands[0])
            used = {"url": used["url"], "source": "local-cache"}
            data_len = dest.stat().st_size
            sha = hashlib.sha256(dest.read_bytes()).hexdigest()
            entry = {
                "filename": dest.name, "path": f"data/corpus/maths/{rel}",
                "subject": subj, "level": level, "paper": paper, "session": session_code,
                "tz": tz, "url": used["url"], "source": used["source"],
                "bytes": dest.stat().st_size, "sha256": sha, "role": role,
                "paired_with": None, "mirrors_available": len(cands),
            }
            print(f"OK {rel} bytes={data_len} sha256={sha[:12]} via {used['source']}", flush=True)
            return entry, None
        cached_scanned = dest.read_bytes()  # image-only; try mirrors for text
    import requests
    s = requests.Session()
    s.headers.update(BROWSER)
    data = err = None
    used = None
    scanned_fallback = None
    for cand in cands:
        try:
            time.sleep(delay)
            url = quote(cand["url"], safe=":/%")
            r = s.get(url, timeout=120)
            r.raise_for_status()
            if not r.content.startswith(b"%PDF"):
                raise ValueError(f"not PDF ({r.headers.get_content_type()})")
            if has_text_layer(r.content):
                data, used = r.content, cand
                break
            if scanned_fallback is None:
                scanned_fallback = (r.content, cand)
        except Exception as e:
            err = f"{cand['source']}: {e}"
    if data is None and scanned_fallback is not None:
        data, used = scanned_fallback  # only scanned mirrors exist; keep best available
        print(f"WARN {rel}: only scanned-image mirrors available", flush=True)
    if data is None and cached_scanned is not None:
        data = cached_scanned
        used = {"url": cands[0]["url"], "source": "local-cache"}
        print(f"WARN {rel}: keeping cached scanned file, no mirror succeeded", flush=True)
    if data is None:
        return None, {"session": session_code, "subject": subj, "level": level,
                      "tz": tz, "paper": paper, "role": role, "error": err}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    data_len = len(data)
    sha = hashlib.sha256(dest.read_bytes()).hexdigest()
    entry = {
        "filename": dest.name, "path": f"data/corpus/maths/{rel}",
        "subject": subj, "level": level, "paper": paper, "session": session_code,
        "tz": tz, "url": used["url"], "source": used["source"],
        "bytes": dest.stat().st_size, "sha256": sha, "role": role,
        "paired_with": None, "mirrors_available": len(cands),
    }
    print(f"OK {rel} bytes={data_len} sha256={sha[:12]} via {used['source']}", flush=True)
    return entry, None


def download(session, groups, dry_run, delay, limit, workers):
    keys = sorted(groups)
    if limit:
        keys = keys[:limit]
    if dry_run:
        for key in keys:
            course, level, paper, tz, role = key
            subj = "Mathematics AA" if course == "AA" else "Mathematics AI"
            c = groups[key][0]
            print(f"DRY {session} {subj} {level} {tz or 'TZ?'} {paper} {role} "
                  f"mirrors={len(groups[key])} first={c['source']} {c['url']}", flush=True)
        return [], []
    entries, failures = [], []
    tasks = [(session, k, groups[k], delay) for k in keys]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futs = {ex.submit(fetch_one, t): t[1] for t in tasks}
        for fut in as_completed(futs):
            entry, failure = fut.result()
            if entry:
                entries.append(entry)
            elif failure:
                failures.append(failure)
                print(f"FAIL {failure}", flush=True)
    return entries, failures


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", nargs="+", required=True,
                    help="canonical codes e.g. 2026-05 2025-11 (recent first)")
    ap.add_argument("--index", default=str(DEFAULT_INDEX))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--delay", type=float, default=0.5)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    conn = sqlite3.connect(f"file:{args.index}?mode=ro", uri=True)
    all_entries, all_failures, all_skipped = [], [], []
    for code in args.sessions:
        if code not in SESSION_NAME:
            sys.exit(f"unknown session code {code}; known: {sorted(SESSION_NAME)}")
        groups, skipped = candidates(conn, SESSION_NAME[code])
        all_skipped += [(code, t, why) for t, why in skipped]
        print(f"== {code} ({SESSION_NAME[code]}): {len(groups)} deduped docs, "
              f"{len(skipped)} skipped rows", flush=True)
        entries, failures = download(code, groups, args.dry_run, args.delay, args.limit, args.workers)
        all_entries += entries
        all_failures += failures
    if args.dry_run:
        print(f"dry-run only; skipped={len(all_skipped)}", flush=True)
        return

    by_key = {}
    for e in all_entries:
        by_key.setdefault((e["session"], e["subject"], e["level"], e["tz"], e["paper"]), {})[e["role"]] = e["filename"]
    for e in all_entries:
        pair = by_key.get((e["session"], e["subject"], e["level"], e["tz"], e["paper"]), {})
        other = "markscheme" if e["role"] == "paper" else "paper"
        e["paired_with"] = pair.get(other)

    seen_sha = {}
    for e in all_entries:
        if e["sha256"] in seen_sha and seen_sha[e["sha256"]] != e["filename"]:
            print(f"WARN sha256 collision: {e['filename']} == {seen_sha[e['sha256']]}", flush=True)
            e["duplicate_sha256_of"] = seen_sha[e["sha256"]]
        seen_sha[e["sha256"]] = e["filename"]

    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    existing = []
    if MANIFEST.exists():
        try:
            existing = json.loads(MANIFEST.read_text())
        except Exception:
            existing = []
    merged = {e["path"]: e for e in existing}
    for e in all_entries:
        merged[e["path"]] = e
    out = sorted(merged.values(), key=lambda e: (e["session"], e["subject"], e["level"], e["tz"], e["paper"], e["role"]))
    MANIFEST.write_text(json.dumps(out, indent=2) + "\n")
    total_bytes = sum(e["bytes"] for e in all_entries)
    print(f"WROTE {MANIFEST} entries={len(out)} batch={len(all_entries)} "
          f"bytes={total_bytes} failures={len(all_failures)} skipped_rows={len(all_skipped)}", flush=True)
    for f in all_failures:
        print("FAILURE", f, flush=True)
    if all_failures:
        sys.exit(2)


if __name__ == "__main__":
    main()
