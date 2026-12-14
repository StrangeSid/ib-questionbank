#!/usr/bin/env python3
"""Upload extracted Bio+Chem diagram assets to R2 bucket ibqb-images at
biology/<basename> (Biology) and chemistry/<basename> (Chemistry), per the
phase-1 spec, and verify GET 200 on the public /img route.

Transport: Cloudflare REST API with wrangler OAuth token (same discovery as
pipeline/assets/upload_r2.py / pipeline/topicfix/english-visuals/upload_r2_english.py),
wrangler CLI fallback per file. Skips keys already live with matching length.
Writes upload_summary.json next to this script. Never edits master.
"""
from __future__ import annotations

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

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
CORRECTIONS = ROOT / "data/topicfix/visual-bio-chem_assets.jsonl"
SRC = ROOT / "data/corpus/visual-fix-bio-chem"
BUCKET = "ibqb-images"
HOST = "https://ib-questionbook.pages.dev"
OUT = HERE / "upload_summary.json"
WORKERS = 8


def token_account():
    tok = os.environ.get("CLOUDFLARE_API_TOKEN") or os.environ.get("CF_API_TOKEN")
    acct = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not tok:
        for cfg in [Path.home() / "Library/Preferences/.wrangler/config/default.toml",
                    Path.home() / ".wrangler/config/default.toml",
                    Path.home() / ".config/.wrangler/config/default.toml"]:
            if cfg.is_file():
                m = re.search(r'oauth_token\s*=\s*"([^"]+)"', cfg.read_text())
                if m:
                    tok = m.group(1)
                    break
    if not acct:
        try:
            out = subprocess.run(["wrangler", "whoami"], capture_output=True, text=True, timeout=60).stdout
            m = re.search(r"\b([0-9a-f]{32})\b", out)
            acct = m.group(1) if m else None
        except Exception:
            acct = None
    return tok, acct


def fresh_token(fallback):
    for cfg in [Path.home() / "Library/Preferences/.wrangler/config/default.toml",
                Path.home() / ".wrangler/config/default.toml"]:
        if cfg.is_file():
            m = re.search(r'oauth_token\s*=\s*"([^"]+)"', cfg.read_text())
            if m:
                return m.group(1)
    return fallback


def api_url(acct, key):
    return ("https://api.cloudflare.com/client/v4/accounts/%s/r2/buckets/%s/objects/%s"
            % (acct, BUCKET, urllib.parse.quote(key, safe="/")))


def public_head(key, timeout=30):
    """(status, content-length) via public /img route."""
    url = HOST + "/img/" + urllib.parse.quote(key, safe="/")
    # NB: Cloudflare 403s the default Python-urllib UA on pages.dev; curl/browser UA works.
    req = urllib.request.Request(url, method="HEAD", headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, int(r.headers.get("Content-Length") or -1)
    except urllib.error.HTTPError as e:
        return e.code, -1
    except Exception:
        return 0, -1


def rest_put(token, acct, key, data, ctype):
    req = urllib.request.Request(api_url(acct, key), data=data, method="PUT", headers={
        "Authorization": "Bearer %s" % token, "Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=180) as r:
        body = json.loads(r.read().decode("utf-8", "replace"))
        if not body.get("success"):
            raise RuntimeError("REST put rejected: %s" % body.get("errors"))
        return r.status


def wrangler_put(key, local):
    r = subprocess.run(["wrangler", "r2", "object", "put", "%s/%s" % (BUCKET, key),
                        "--file=%s" % local, "--remote"],
                       capture_output=True, text=True, timeout=300, cwd=str(ROOT))
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout)[-500:])
    return 200


def collect_items():
    items = []  # (r2_key, local Path, subject, record_id)
    seen = {}
    for line in CORRECTIONS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        c = json.loads(line)
        for a in c.get("assets") or []:
            key = a["r2_key"]
            local = SRC / Path(a["file"]).name
            if key in seen and seen[key] != local:
                raise SystemExit(f"r2_key collision with different files: {key}")
            seen[key] = local
            items.append((key, local, c["subject"], c["id"]))
    return items


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    verify_only = len(sys.argv) > 2 and sys.argv[2] == "--verify-only"
    items = collect_items()
    if limit:
        items = items[:limit]
    token, acct = token_account()
    print(f"items={len(items)} token={'yes' if token else 'no'} acct={(acct[:8] + '…') if acct else '?'} "
          f"verify_only={verify_only}", flush=True)
    use_rest = bool(token and acct) and not verify_only
    results = []

    def work(item):
        key, local, subject, rid = item
        size = local.stat().st_size
        if verify_only:
            status, ln = public_head(key)
            return (key, subject, rid, size, "live200" if status == 200 else f"live{status}", ln)
        status, ln = public_head(key)
        if status == 200 and ln == size:
            return (key, subject, rid, size, "skipped_existing", ln)
        ctype = mimetypes.guess_type(str(local))[0] or "application/octet-stream"
        last = None
        for attempt in range(6):
            try:
                if use_rest:
                    rest_put(fresh_token(token), acct, key, local.read_bytes(), ctype)
                else:
                    wrangler_put(key, local)
                break
            except urllib.error.HTTPError as e:
                last = e
                if e.code == 429:
                    time.sleep(min(20 * (2 ** attempt), 120))
                    continue
                time.sleep(2 * (attempt + 1))
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(min(10 * (attempt + 1), 60))
        else:
            return (key, subject, rid, size, f"put_failed: {str(last)[:200]}", 0)
        # immediate re-check (public route reflects R2; 404 responses are no-store)
        for _ in range(3):
            status, ln = public_head(key)
            if status == 200:
                break
            time.sleep(3)
        return (key, subject, rid, size, "uploaded_live200" if status == 200 else f"uploaded_live{status}", ln)

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for i, fut in enumerate(cf.as_completed([ex.submit(work, it) for it in items]), 1):
            results.append(fut.result())
            if i % 200 == 0:
                print(f"progress {i}/{len(items)} elapsed={time.time() - t0:.0f}s", flush=True)
    results.sort()
    import collections
    by_status = collections.Counter(r[4] for r in results)
    by_subject = {}
    for subj in ("Biology", "Chemistry"):
        sub = [r for r in results if r[1] == subj]
        by_subject[subj] = {"total": len(sub), "statuses": dict(collections.Counter(r[4] for r in sub))}
    failures = [list(r) for r in results if r[4] not in ("uploaded_live200", "skipped_existing", "live200")]
    summary = {"bucket": BUCKET, "host": HOST, "workers": WORKERS,
               "seconds": round(time.time() - t0, 1),
               "total": len(results), "by_status": dict(by_status),
               "by_subject": by_subject, "failures": failures[:200],
               "failure_count": len(failures)}
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1), flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
