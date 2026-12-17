#!/usr/bin/env python3
"""Upload newly extracted eco-bm-psych and economics exhibit PNGs to R2
(bucket ibqb-images), skipping any object already live on
https://ib-questionbook.pages.dev/img/<key> with matching Content-Length.
"""
from __future__ import annotations

import concurrent.futures as cf
import glob
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE_DATA = ROOT / "site/data"
BUCKET = "ibqb-images"
HOST = "https://ib-questionbook.pages.dev"
WORKERS = 3


def token_account():
    tok = os.environ.get("CLOUDFLARE_API_TOKEN") or os.environ.get("CF_API_TOKEN")
    acct = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not acct:
        try:
            out = subprocess.run(
                ["wrangler", "whoami"], capture_output=True, text=True, timeout=60
            ).stdout
            m = re.search(r"\b([0-9a-f]{32})\b", out)
            acct = m.group(1) if m else None
        except Exception:
            acct = None
    if not tok:
        for cfg in [
            Path.home() / "Library/Preferences/.wrangler/config/default.toml",
            Path.home() / ".wrangler/config/default.toml",
            Path.home() / ".config/.wrangler/config/default.toml",
        ]:
            if cfg.is_file():
                m = re.search(r'oauth_token\s*=\s*"([^"]+)"', cfg.read_text())
                if m:
                    tok = m.group(1)
                    break
    return tok, acct


def collect_targets():
    files = {}
    for p in sorted(SITE_DATA.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        if "questions" not in d:
            continue
        for q in d["questions"]:
            for a in q.get("assets") or []:
                u = str(a.get("url") or "")
                ref = str(a.get("ref") or "")
                lane = str(a.get("key") or "").split(":")[0] or q.get("canonicalLane")
                if u.startswith("../assets/") and lane in ("eco-bm-psych", "economics") and ref:
                    fp = ROOT / ref
                    if fp.is_file():
                        files[f"{lane}/{fp.name}"] = fp
    return files


def head_live(key):
    url = f"{HOST}/img/{urllib.parse.quote(key, safe='/')}"
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "ibqb-upload/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            cl = r.headers.get("Content-Length")
            return r.status == 200, int(cl) if cl and cl.isdigit() else None
    except urllib.error.HTTPError as e:
        return False, e.code
    except Exception:
        return False, None


def put_r2(acct, tok, key, fp: Path):
    import time
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{acct}"
        f"/r2/buckets/{BUCKET}/objects/{urllib.parse.quote(key, safe='/')}"
    )
    data = fp.read_bytes()
    for attempt in range(4):
        req = urllib.request.Request(
            url,
            data=data,
            method="PUT",
            headers={
                "Authorization": f"Bearer {tok}",
                "Content-Type": "image/png",
                "Content-Length": str(len(data)),
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(1.5 * (attempt + 1))
                continue
            if e.code in (401, 403):
                r = subprocess.run(
                    ["wrangler", "r2", "object", "put", f"{BUCKET}/{key}",
                     "--file", str(fp), "--content-type", "image/png", "--remote"],
                    capture_output=True, text=True, timeout=60,
                )
                if r.returncode == 0:
                    return 200
            raise


def main():
    targets = collect_targets()
    print(f"Targets: {len(targets)} unique keys")
    tok, acct = token_account()
    if not tok or not acct:
        print("Missing Cloudflare token or account ID", file=sys.stderr)
        return 2

    to_upload = []
    skipped = 0
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(head_live, k): (k, fp) for k, fp in targets.items()}
        for fut in cf.as_completed(futs):
            k, fp = futs[fut]
            ok, cl = fut.result()
            if ok and cl == fp.stat().st_size:
                skipped += 1
            else:
                to_upload.append((k, fp))

    print(f"Already live (matching size): {skipped} | Need upload: {len(to_upload)}")
    uploaded = 0
    failed = []
    if to_upload:
        with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = {ex.submit(put_r2, acct, tok, k, fp): k for k, fp in to_upload}
            for fut in cf.as_completed(futs):
                k = futs[fut]
                try:
                    st = fut.result()
                    if st in (200, 201):
                        uploaded += 1
                    else:
                        failed.append((k, st))
                except Exception as e:
                    failed.append((k, str(e)))
    print(f"Uploaded: {uploaded} | Failed: {len(failed)}")
    if failed:
        for item in failed[:10]:
            print("  FAIL:", item)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
