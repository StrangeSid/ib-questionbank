#!/usr/bin/env python3
"""Upload downloaded RevisionHub assets to R2 bucket `ibqb-images`
at key `revisionhub/<sha256(url)>.<ext>` (the on-disk filename).

Source: data/corpus/revisionhub/assets_manifest.jsonl rows with status
ok / data_uri_decoded whose file exists under data/corpus/revisionhub/assets/.
Transport: wrangler CLI (`r2 object put`, remote) — proven reliable here;
REST PUT hits token rate limits (HTTP 429 code 10429) much sooner.
Parallelism: 6 workers (--workers). Retries: 6 with backoff (wrangler CLI
handles its own OAuth refresh; concurrent first-use refreshes can contend,
so a fresh `wrangler whoami` before a long run is recommended).
Resume-safe: re-running re-PUTs identical bytes (idempotent). Optional
--head-check GETs https://<host>/img/<key> (Range bytes=0-0) and skips
keys that already return 200; off by default because the check costs a
request per object and RH keys were not previously uploaded.

Usage:
  python3 pipeline/assets/upload_rh.py [--workers 6] [--head-check]
                                        [--head-host HOST] [--dry-run] [--limit N]
Writes upload_rh-summary.json next to this script.
"""
import argparse
import concurrent.futures as cf
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent   # ib-questionbank/
MANIFEST = ROOT / "data" / "corpus" / "revisionhub" / "assets_manifest.jsonl"
ASSETS = ROOT / "data" / "corpus" / "revisionhub" / "assets"
BUCKET = "ibqb-images"
OK_STATUSES = {"ok", "data_uri_decoded"}


def enumerate_files():
    """(key -> local path), stats dict."""
    by_key = {}
    stats = {"rows": 0, "ok_rows": 0, "missing_files": 0, "bytes": 0}
    for line in open(MANIFEST, encoding="utf-8"):
        if not line.strip():
            continue
        stats["rows"] += 1
        row = json.loads(line)
        if row.get("status") not in OK_STATUSES:
            continue
        stats["ok_rows"] += 1
        local = ASSETS / (row.get("file") or "")
        if not local.is_file():
            stats["missing_files"] += 1
            continue
        key = "revisionhub/" + local.name
        by_key.setdefault(key, local)
    stats["bytes"] = sum(p.stat().st_size for p in by_key.values())
    return by_key, stats


def head_exists(host, key):
    url = "https://%s/img/%s" % (host, key)
    req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            r.read(1)
            return r.status == 200
    except Exception:
        return False


def wrangler_put(key, local):
    r = subprocess.run(
        ["wrangler", "r2", "object", "put", "%s/%s" % (BUCKET, key),
         "--file=%s" % local, "--remote"],
        capture_output=True, text=True, timeout=300, cwd=str(ROOT))
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout)[-500:])
    return 200


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--head-check", action="store_true")
    ap.add_argument("--head-host", default="ib-questionbook.pages.dev")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-head-check", action="store_true", help="alias: skip head-check (default)")
    args = ap.parse_args()

    files, stats = enumerate_files()
    items = sorted(files.items())
    if args.limit:
        items = items[:args.limit]
    print("manifest rows=%d ok_rows=%d unique files=%d missing=%d bytes=%d (%.1f MB)"
          % (stats["rows"], stats["ok_rows"], len(files), stats["missing_files"],
             stats["bytes"], stats["bytes"] / 1e6), flush=True)
    if args.dry_run:
        print("dry-run: would upload %d objects to r2://%s/revisionhub/" % (len(items), BUCKET))
        return 0

    out_stats = {"uploaded": 0, "skipped_existing": 0, "failed": 0,
                 "bytes_uploaded": 0, "failures": []}
    done = {"n": 0}

    def work(item):
        key, local = item
        try:
            if args.head_check and not args.no_head_check and head_exists(args.head_host, key):
                return ("skipped", key, local.stat().st_size)
            last = None
            backoff = 5
            for attempt in range(6):
                try:
                    wrangler_put(key, local)
                    return ("uploaded", key, local.stat().st_size)
                except Exception as e:
                    last = e
                    time.sleep(min(backoff, 60))
                    backoff = min(backoff * 2, 60)
            return ("failed", key, str(last)[:300])
        except Exception as e:
            return ("failed", key, str(e)[:300])

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for fut in cf.as_completed([ex.submit(work, it) for it in items]):
            status, key, info = fut.result()
            if status == "uploaded":
                out_stats["uploaded"] += 1
                out_stats["bytes_uploaded"] += info
            elif status == "skipped":
                out_stats["skipped_existing"] += 1
            else:
                out_stats["failed"] += 1
                if out_stats["failed"] <= 10:
                    print("FAILED %s: %s" % (key, info), flush=True)
                if len(out_stats["failures"]) < 50:
                    out_stats["failures"].append({"key": key, "error": info})
            done["n"] += 1
            if done["n"] % 500 == 0:
                print("progress %d/%d uploaded=%d skipped=%d failed=%d elapsed=%.0fs"
                      % (done["n"], len(items), out_stats["uploaded"],
                         out_stats["skipped_existing"], out_stats["failed"],
                         time.time() - t0), flush=True)

    out_stats.update({
        "unique_local_files": len(files),
        "manifest_rows": stats["rows"],
        "ok_rows": stats["ok_rows"],
        "missing_files": stats["missing_files"],
        "total_bytes_considered": stats["bytes"],
        "seconds": round(time.time() - t0, 1),
        "bucket": BUCKET,
        "workers": args.workers,
    })
    out = Path(__file__).with_name("upload_rh-summary.json")
    out.write_text(json.dumps(out_stats, indent=1, ensure_ascii=False))
    print(json.dumps({k: out_stats[k] for k in
                      ("uploaded", "skipped_existing", "failed", "bytes_uploaded", "seconds")}, indent=1))
    print("summary ->", out)
    return 1 if out_stats["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
