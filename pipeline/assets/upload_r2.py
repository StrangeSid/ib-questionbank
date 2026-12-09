#!/usr/bin/env python3
"""Upload every LOCAL figure file referenced by data/master/questions.jsonl
to the R2 bucket `ibqb-images` at key `<lane>/<basename>`, matching the
client-side resolver in site/index.html (asset.key prefix = lane).

- Enumerates assets[].file/ref from the master records (deduped by key).
- Resume: HEADs https://<host>/img/<key> first (the /img route is ungated
  since the Access-application-at-edge change); 200 => skip. Overwriting
  identical bytes is safe, but skipping saves the transfer.
- Transport: Cloudflare REST API (same endpoint wrangler uses) with the
  wrangler OAuth token from ~/.wrangler (or $CLOUDFLARE_API_TOKEN).
  Falls back to per-file `wrangler r2 object put` if no token is available.
- Parallelism: 8 workers (--workers). Retries: 2 with backoff.
- Writes upload-summary.json next to this script.

Usage:
  python3 pipeline/assets/upload_r2.py [--workers 8] [--host ib-questionbook.pages.dev]
                                       [--dry-run] [--limit N]
Requires: wrangler logged in (for token/account discovery) or CLOUDFLARE_API_TOKEN.
"""
import argparse
import concurrent.futures as cf
import json
import mimetypes
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent   # ib-questionbank/
MASTER = ROOT / "data" / "master" / "questions.jsonl"
BUCKET = "ibqb-images"


def lane_for(rec, ref):
    parts = ref.split("/")
    if len(parts) > 3 and parts[1] == "corpus":
        return parts[2]
    lane = rec.get("canonical_lane") or rec.get("canonicalLane") or ""
    return str(lane).strip() or "assets"


def enumerate_files():
    """key -> local path (deduped). Also returns stats."""
    by_key = {}
    collisions = 0
    referenced = 0
    for line in open(MASTER, encoding="utf-8"):
        if not line.strip():
            continue
        rec = json.loads(line)
        for a in rec.get("assets") or []:
            ref = a.get("file") or a.get("ref") or ""
            if not ref or "/" not in ref:
                continue
            referenced += 1
            local = Path(ref) if ref.startswith("/") else ROOT / ref
            if not local.is_file():
                continue
            key = "%s/%s" % (lane_for(rec, ref), local.name)
            if key in by_key and by_key[key] != local:
                collisions += 1
                continue
            by_key[key] = local
    return by_key, referenced, collisions


def find_token_and_account():
    tok = os.environ.get("CLOUDFLARE_API_TOKEN") or os.environ.get("CF_API_TOKEN")
    acct = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not tok:
        candidates = [
            Path.home() / "Library/Preferences/.wrangler/config/default.toml",
            Path.home() / ".wrangler/config/default.toml",
            Path.home() / ".config/.wrangler/config/default.toml",
        ]
        for cfg in candidates:
            if cfg.is_file():
                m = re.search(r'oauth_token\s*=\s*"([^"]+)"', cfg.read_text())
                if m:
                    tok = m.group(1)
                    break
    if not acct:
        try:
            out = subprocess.run(["wrangler", "whoami"], capture_output=True, text=True, timeout=60).stdout
            m = re.search(r"\b([0-9a-f]{32})\b", out)
            if m:
                acct = m.group(1)
        except Exception:
            pass
    return tok, acct


def head_exists(host, key, timeout=15):
    url = "https://%s/img/%s" % (host, urllib.parse.quote(key, safe="/"))
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def _api_url(acct, key):
    return "https://api.cloudflare.com/client/v4/accounts/%s/r2/buckets/%s/objects/%s" % (
        acct, BUCKET, urllib.parse.quote(key, safe="/"))


def rest_head_exists(token, acct, key):
    """True/False, or None when unknown (rate-limited after retries)."""
    backoff = 15
    for _ in range(6):
        req = urllib.request.Request(_api_url(acct, key), method="HEAD",
                                       headers={"Authorization": "Bearer %s" % token})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status == 200
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return False
            if e.code == 429:
                time.sleep(backoff); backoff *= 2; continue
            return False
        except Exception:
            return False
    return None


def read_token_fresh(fallback):
    """Re-read the wrangler OAuth token (it expires/refreshes independently)."""
    candidates = [
        Path.home() / "Library/Preferences/.wrangler/config/default.toml",
        Path.home() / ".wrangler/config/default.toml",
        Path.home() / ".config/.wrangler/config/default.toml",
    ]
    for cfg in candidates:
        if cfg.is_file():
            m = re.search(r'oauth_token\s*=\s*"([^"]+)"', cfg.read_text())
            if m:
                return m.group(1)
    return fallback or os.environ.get("CLOUDFLARE_API_TOKEN")


def rest_put(token, acct, key, data, ctype):
    req = urllib.request.Request(_api_url(acct, key), data=data, method="PUT", headers={
        "Authorization": "Bearer %s" % token,
        "Content-Type": ctype or "application/octet-stream",
    })
    with urllib.request.urlopen(req, timeout=15) as r:
        body = json.loads(r.read().decode("utf-8", "replace"))
        if not body.get("success"):
            raise RuntimeError("REST put rejected: %s" % body.get("errors"))
        return r.status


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
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--host", default="ib-questionbook.pages.dev")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-head-check", action="store_true", help="upload everything (overwrite)")
    args = ap.parse_args()

    files, referenced, collisions = enumerate_files()
    items = sorted(files.items())
    if args.limit:
        items = items[:args.limit]
    total_bytes = sum(p.stat().st_size for _, p in items)
    print("referenced asset entries=%d unique local files=%d collisions=%d bytes=%d (%.1f MB)"
          % (referenced, len(files), collisions, total_bytes, total_bytes / 1e6), flush=True)
    if args.dry_run:
        print("dry-run: would upload %d objects to r2://%s/" % (len(items), BUCKET))
        return

    token, acct = find_token_and_account()
    transport = os.environ.get("QB_UPLOAD_TRANSPORT") or ("rest" if (token and acct) else "wrangler")
    print("transport=%s account=%s workers=%d head-check=%s"
          % (transport, (acct[:8] + "…") if acct else "?", args.workers, not args.no_head_check), flush=True)

    stats = {"uploaded": 0, "skipped_existing": 0, "failed": 0, "bytes_uploaded": 0, "failures": []}
    lock_free_stats = {"n": 0}

    def work(item):
        key, local = item
        try:
            if not args.no_head_check:
                exists = rest_head_exists(token, acct, key) if transport == "rest" else head_exists(args.host, key)
                if exists:
                    return ("skipped", key, local.stat().st_size)
            data = local.read_bytes()
            ctype, _ = mimetypes.guess_type(str(local))
            last = None
            backoff = 20
            for attempt in range(6):
                try:
                    if transport == "rest":
                        rest_put(read_token_fresh(token), acct, key, data, ctype)
                    else:
                        wrangler_put(key, local)
                    return ("uploaded", key, len(data))
                except urllib.error.HTTPError as e:
                    last = e
                    try:
                        detail = e.read().decode("utf-8", "replace")[:200]
                    except Exception:
                        detail = ""
                    last = RuntimeError("HTTP %s %s" % (e.code, detail))
                    if e.code == 429:
                        time.sleep(min(backoff, 60)); backoff = min(backoff * 2, 60); continue
                    time.sleep(2 * (attempt + 1))
                except Exception as e:  # retry with backoff
                    last = e
                    time.sleep(min(backoff, 20 + 5 * attempt)); backoff = min(backoff * 2, 120)
            return ("failed", key, str(last)[:300])
        except Exception as e:
            return ("failed", key, str(e)[:300])

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for fut in cf.as_completed([ex.submit(work, it) for it in items]):
            status, key, info = fut.result()
            if status == "uploaded":
                stats["uploaded"] += 1
                stats["bytes_uploaded"] += info
            elif status == "skipped":
                stats["skipped_existing"] += 1
            else:
                stats["failed"] += 1
                if stats["failed"] <= 10:
                    print("FAILED %s: %s" % (key, info), flush=True)
                if len(stats["failures"]) < 50:
                    stats["failures"].append({"key": key, "error": info})
            lock_free_stats["n"] += 1
            if lock_free_stats["n"] % 500 == 0:
                print("progress %d/%d uploaded=%d skipped=%d failed=%d elapsed=%.0fs"
                      % (lock_free_stats["n"], len(items), stats["uploaded"],
                         stats["skipped_existing"], stats["failed"], time.time() - t0), flush=True)

    stats.update({
        "unique_local_files": len(files),
        "referenced_entries": referenced,
        "key_collisions": collisions,
        "total_bytes_considered": total_bytes,
        "seconds": round(time.time() - t0, 1),
        "bucket": BUCKET,
        "host": args.host,
        "transport": transport,
    })
    out = Path(__file__).with_name("upload-summary.json")
    out.write_text(json.dumps(stats, indent=1, ensure_ascii=False))
    print(json.dumps({k: stats[k] for k in
                      ("uploaded", "skipped_existing", "failed", "bytes_uploaded", "seconds")}, indent=1))
    print("summary ->", out)
    return 1 if stats["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
