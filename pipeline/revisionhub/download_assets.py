#!/usr/bin/env python3
"""Download all RevisionHub question images referenced by pulled records.

Enumerates UNIQUE asset URLs from:
  - data/mapping/revisionhub/questions.jsonl  (assets[].url)
  - data/master/questions.jsonl               (assets[].url, source lane RevisionHub)
  - data/corpus/revisionhub/raw/*.jsonl       (image URLs inside parsed JSON strings)

Stores files as  data/corpus/revisionhub/assets/<sha256-of-url>.<ext>
(ext from URL path, else content-type; data: URIs decoded locally, no fetch).
Manifest: data/corpus/revisionhub/assets_manifest.jsonl
  {url, file, bytes, sha256 (content), content_type, status,
   url_sha256, http_status, error, subjects}
Resume-capable: existing ok manifest entries / existing files are skipped.
Polite: <=4 workers, browser UA, retries with backoff on transient errors only.

Usage:
  python3 pipeline/revisionhub/download_assets.py --dry-run
  python3 pipeline/revisionhub/download_assets.py --waves 0,1
  python3 pipeline/revisionhub/download_assets.py            # all, wave order
Order: Economics, BM, Maths, Bio, Phys, Chem last.
"""
import argparse
import base64
import collections
import hashlib
import json
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.4 Safari/605.1.15")
IMG_EXTS = {"jpg": "jpg", "jpeg": "jpg", "png": "png", "svg": "svg",
            "gif": "gif", "webp": "webp"}
CT_EXTS = {"image/jpeg": "jpg", "image/png": "png", "image/svg+xml": "svg",
           "image/gif": "gif", "image/webp": "webp"}
URL_RE = re.compile(r"https?://[^\s\"'\)\]<>\\]+")
# subject -> wave (completeness order: Econ/BM few first, Chem last)
WAVE = {"Economics": 0, "BM": 1, "MathsAA": 2, "MathsAI": 2,
        "Bio": 3, "Phys": 4, "Chem": 5}


def subj_norm(s):
    s = (s or "").lower()
    if "econ" in s:
        return "Economics"
    if "business" in s or s.startswith("bm") or s.startswith("bm-"):
        return "BM"
    if "mathsaa" in s or "mathematics aa" in s or "maths aa" in s:
        return "MathsAA"
    if "mathsai" in s or "mathematics ai" in s or "maths ai" in s:
        return "MathsAI"
    if "bio" in s:
        return "Bio"
    if "chem" in s:
        return "Chem"
    if "phys" in s:
        return "Phys"
    return "?"


def collect_strings(obj, out):
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_strings(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect_strings(v, out)


def is_img_url(u):
    p = urllib.parse.urlparse(u)
    if p.netloc in ("cdn.mathpix.com", "cdn.revisionhub.study",
                    "upload.wikimedia.org"):
        return True
    return p.path.lower().endswith((".png", ".jpg", ".jpeg", ".svg",
                                     ".gif", ".webp"))


def clean_url(u):
    return u.rstrip(".,;:\\")


def ext_for_url(u):
    if u.startswith("data:"):
        mtype = u[5:].split(";", 1)[0].strip().lower()
        return CT_EXTS.get(mtype, "svg" if "svg" in mtype else "bin")
    path = urllib.parse.urlparse(u).path
    last = path.rsplit("/", 1)[-1]
    if "." in last:
        ext = last.rsplit(".", 1)[-1].lower()
        if ext in IMG_EXTS:
            return IMG_EXTS[ext]
    return None  # resolved from content-type after fetch


def enumerate_urls():
    """url -> {subjects:set, sources:set}"""
    urls = {}

    def add(u, subj, src):
        if not u or not isinstance(u, str):
            return
        # assets[] also holds 4 relative paths (assets/....png, Chem Q9
        # options) and one literal 'embedded-image' placeholder; keep them
        # so the manifest accounts for every referenced asset.
        if not (u.startswith("http://") or u.startswith("https://")
                or u.startswith("data:") or u.startswith("assets/")
                or u == "embedded-image"):
            return
        e = urls.setdefault(u, {"subjects": set(), "sources": set()})
        if subj and subj != "?":
            e["subjects"].add(subj)
        e["sources"].add(src)

    def assets_of(r):
        out = []
        for a in r.get("assets") or []:
            if isinstance(a, dict):
                out.append(a.get("url"))
            elif isinstance(a, str):
                out.append(a)
        return [x for x in out if x]

    # mapping lane (assets[] is authoritative, incl. data: URIs)
    p = os.path.join(ROOT, "data/mapping/revisionhub/questions.jsonl")
    with open(p) as f:
        for line in f:
            r = json.loads(line)
            subj = subj_norm(str(r.get("subject", "")))
            for u in assets_of(r):
                add(u, subj, "mapping")

    # master records, RevisionHub lane only
    p = os.path.join(ROOT, "data/master/questions.jsonl")
    with open(p) as f:
        for line in f:
            r = json.loads(line)
            if "revisionhub" not in str(r.get("source", {})).lower():
                continue
            subj = subj_norm(str(r.get("subject", "")))
            for u in assets_of(r):
                add(u, subj, "master")

    # raw pulls: image URLs inside parsed JSON strings (markdown etc.)
    raw_dir = os.path.join(ROOT, "data/corpus/revisionhub/raw")
    for name in sorted(os.listdir(raw_dir)):
        if not name.endswith(".jsonl"):
            continue
        subj = subj_norm(name.split("_")[0])
        with open(os.path.join(raw_dir, name)) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                strs = []
                collect_strings(r, strs)
                for t in strs:
                    for m in URL_RE.findall(t):
                        m = clean_url(m)
                        if is_img_url(m):
                            add(m, subj, "raw")
    return urls


def wave_of(entry):
    ws = [WAVE.get(s, 9) for s in entry["subjects"]]
    return min(ws) if ws else 9


def url_hash(u):
    return hashlib.sha256(u.encode("utf-8")).hexdigest()


def decode_data_uri(u):
    header, _, data = u.partition(",")
    if ";base64" in header:
        return base64.b64decode(data, validate=False), \
            header[5:].split(";")[0].strip().lower() or None
    return urllib.parse.unquote_to_bytes(data), \
        header[5:].split(";")[0].strip().lower() or None


_lock = threading.Lock()
_stats = collections.Counter()
_local = threading.local()


def _session():
    """Per-thread requests.Session (keep-alive to CDN hosts)."""
    s = getattr(_local, "session", None)
    if s is None:
        import requests
        s = requests.Session()
        s.headers.update({
            "User-Agent": UA,
            "Accept": "image/avif,image/webp,image/svg+xml,image/*,*/*;q=0.8",
            "Referer": "https://revisionhub.study/",
        })
        _local.session = s
    return s


def fetch_one(url, assets_dir, retries, timeout):
    """Returns manifest entry dict."""
    uh = url_hash(url)
    ext = ext_for_url(url)
    fname = f"{uh}.{ext}" if ext else f"{uh}.bin"
    fpath = os.path.join(assets_dir, fname)
    entry = {"url": url, "file": fname, "bytes": 0, "sha256": None,
             "content_type": None, "status": "failed",
             "url_sha256": uh, "http_status": None, "error": None}

    if url == "embedded-image" or not (
            url.startswith("http://") or url.startswith("https://")
            or url.startswith("data:")):
        if url == "embedded-image":
            entry["status"] = "unresolvable_placeholder"
            entry["error"] = "literal placeholder in source markdown"
            entry["file"] = f"{uh}.bin"
            return entry
        # relative assets/...png: resolve against RH origin (404 observed)
        url = urllib.parse.urljoin("https://revisionhub.study/", url)
        entry["url"] = entry["url"]  # manifest keeps original ref

    if url.startswith("data:"):
        try:
            body, mtype = decode_data_uri(url)
        except Exception as e:  # noqa: BLE001
            entry["status"] = "data_uri_error"
            entry["error"] = f"{type(e).__name__}: {e}"
            return entry
        if not body:
            entry["status"] = "data_uri_error"
            entry["error"] = "empty_body"
            return entry
        entry["content_type"] = mtype
        if ext is None and mtype in CT_EXTS:
            ext = CT_EXTS[mtype]
            fname = f"{uh}.{ext}"
            fpath = os.path.join(assets_dir, fname)
            entry["file"] = fname
        tmp = fpath + f".part{threading.get_ident()}"
        with open(tmp, "wb") as fh:
            fh.write(body)
        os.replace(tmp, fpath)
        entry["bytes"] = len(body)
        entry["sha256"] = hashlib.sha256(body).hexdigest()
        entry["status"] = "data_uri_decoded"
        return entry

    import requests
    last_err = None
    for attempt in range(retries + 1):
        try:
            resp = _session().get(url, timeout=timeout)
            status = resp.status_code
            body = resp.content if status < 400 else b""
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip() or None
            if status >= 400:
                entry["http_status"] = status
                entry["content_type"] = ctype
                retryable = status in (408, 429) or 500 <= status < 600
                if retryable and attempt < retries:
                    time.sleep(min(2 ** attempt, 8) + random.random())
                    continue
                if status == 404:
                    entry["status"] = "http_404"
                elif status == 403:
                    entry["status"] = "http_403"
                elif status == 429:
                    entry["status"] = "http_429"
                elif 500 <= status < 600:
                    entry["status"] = "http_5xx"
                else:
                    entry["status"] = f"http_{status}"
                hint = (resp.text or "").strip()[:160]
                entry["error"] = f"HTTP {status}" + (f": {hint}" if hint else "")
                return entry
            if not body:
                entry["status"] = "empty_body"
                entry["error"] = "empty_body"
                entry["http_status"] = status
                return entry
            entry["http_status"] = status
            entry["content_type"] = ctype
            if ext is None:
                ext = CT_EXTS.get(ctype, "bin")
                fname = f"{uh}.{ext}"
                fpath = os.path.join(assets_dir, fname)
                entry["file"] = fname
            tmp = fpath + f".part{threading.get_ident()}"
            with open(tmp, "wb") as fh:
                fh.write(body)
            os.replace(tmp, fpath)
            entry["bytes"] = len(body)
            entry["sha256"] = hashlib.sha256(body).hexdigest()
            entry["status"] = "ok"
            return entry
        except Exception as e:  # noqa: BLE001  (timeout, conn error, ssl, ...)
            last_err = e
            if attempt < retries:
                time.sleep(min(2 ** attempt, 8) + random.random())
                continue
            name = type(e).__name__
            if "Timeout" in name or "timeout" in str(e).lower():
                entry["status"] = "timeout"
            elif isinstance(e, requests.exceptions.ConnectionError):
                entry["status"] = "url_error"
            else:
                entry["status"] = f"error_{name.lower()}"
            entry["error"] = f"{name}: {e}"
            return entry
    entry["status"] = "failed"
    entry["error"] = str(last_err)
    return entry


def load_manifest(path):
    entries = {}
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                entries[e["url"]] = e
    return entries


def write_manifest(path, entries):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        for u in sorted(entries):
            f.write(json.dumps(entries[u], ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--timeout", type=float, default=30)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--waves", type=str, default=None,
                    help="comma list e.g. 0,1,2 (default all)")
    ap.add_argument("--assets-dir", default=None)
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--retry-failed", action="store_true",
                    help="also refetch entries with deterministic failures "
                         "(http_404/unresolvable_placeholder)")
    args = ap.parse_args()
    if args.workers > 4:
        print("workers capped at 4 (polite)", file=sys.stderr)
        args.workers = 4

    assets_dir = args.assets_dir or os.path.join(
        ROOT, "data/corpus/revisionhub/assets")
    manifest_path = args.manifest or os.path.join(
        ROOT, "data/corpus/revisionhub/assets_manifest.jsonl")

    urls = enumerate_urls()
    waves = None
    if args.waves:
        waves = {int(x) for x in args.waves.split(",") if x.strip() != ""}
    ordered = sorted(urls.items(),
                       key=lambda kv: (wave_of(kv[1]), kv[0]))
    if waves is not None:
        ordered = [(u, e) for u, e in ordered if wave_of(e) in waves]

    by_wave = collections.Counter(wave_of(e) for _, e in ordered)
    by_host = collections.Counter(
        urllib.parse.urlparse(u).netloc
        or ("data:" if u.startswith("data:") else "(relative)")
        for u, _ in ordered)
    print(f"unique URLs (selected): {len(ordered)}")
    print(f"by wave: {dict(sorted(by_wave.items()))}")
    print(f"by host: {dict(by_host.most_common())}")
    if args.dry_run:
        return 0
    if args.limit:
        ordered = ordered[:args.limit]
        print(f"limit applied: {len(ordered)}")

    os.makedirs(assets_dir, exist_ok=True)
    entries = load_manifest(manifest_path)

    todo = []
    skipped = 0
    for u, meta in ordered:
        prev = entries.get(u)
        if prev and prev.get("status") in ("ok", "data_uri_decoded") \
                and prev.get("file"):
            fp = os.path.join(assets_dir, prev["file"])
            if os.path.isfile(fp) and os.path.getsize(fp) > 0:
                skipped += 1
                continue
        if prev and not args.retry_failed and prev.get("status") in (
                "http_404", "unresolvable_placeholder"):
            skipped += 1
            continue
        # also skip if deterministic file already present (crash-resume)
        ext = ext_for_url(u)
        if ext:
            fp = os.path.join(assets_dir, f"{url_hash(u)}.{ext}")
            if os.path.isfile(fp) and os.path.getsize(fp) > 0 \
                    and not u.startswith("data:"):
                body_hash = hashlib.sha256(open(fp, "rb").read()).hexdigest()
                entries[u] = {"url": u, "file": os.path.basename(fp),
                              "bytes": os.path.getsize(fp),
                              "sha256": body_hash, "content_type": None,
                              "status": "skipped_existing",
                              "url_sha256": url_hash(u),
                              "http_status": None, "error": None,
                              "subjects": sorted(meta["subjects"])}
                skipped += 1
                continue
        todo.append((u, meta))
    print(f"skipped (done): {skipped}, to fetch: {len(todo)}")

    done = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(fetch_one, u, assets_dir, args.retries,
                          args.timeout): (u, meta) for u, meta in todo}
        for fut in as_completed(futs):
            u, meta = futs[fut]
            try:
                e = fut.result()
            except Exception as ex2:  # noqa: BLE001
                e = {"url": u, "file": f"{url_hash(u)}.bin", "bytes": 0,
                     "sha256": None, "content_type": None,
                     "status": "failed", "url_sha256": url_hash(u),
                     "http_status": None,
                     "error": f"{type(ex2).__name__}: {ex2}"}
            e["subjects"] = sorted(meta["subjects"])
            with _lock:
                entries[u] = e
                _stats[e["status"]] += 1
                done += 1
                if done % 500 == 0:
                    write_manifest(manifest_path, entries)
                    print(f"  {done}/{len(todo)} elapsed={time.time()-t0:.0f}s "
                          f"{dict(_stats)}", flush=True)
    write_manifest(manifest_path, entries)
    sel = {u for u, _ in ordered}
    sel_entries = [entries[u] for u in sel if u in entries]
    ok = [e for e in sel_entries
          if e["status"] in ("ok", "data_uri_decoded", "skipped_existing")]
    total_bytes = sum(e.get("bytes") or 0 for e in ok)
    print(f"DONE selected={len(sel)} ok={len(ok)} "
          f"bytes_ok={total_bytes} elapsed={time.time()-t0:.0f}s")
    print(f"statuses: {dict(_stats)}")
    print(f"manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
