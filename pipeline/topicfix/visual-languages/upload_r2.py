"""Upload manifest keys to R2 ibqb-images via Cloudflare REST API.

Manifest: upload_manifest.json {r2_key: local_relpath}. Resume-safe:
REST GET byte-length check skips already-correct objects (HEAD is 405
on the objects endpoint). After upload, HEADs every key on
https://ib-questionbook.pages.dev/img/<key> via curl (the exact URLs
the site requests) and reports counts. Writes upload_summary.json.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
BUCKET = "ibqb-images"
HOST = "https://ib-questionbook.pages.dev"


def token_account():
    tok = None
    for cfg in [Path.home() / "Library/Preferences/.wrangler/config/default.toml",
                Path.home() / ".wrangler/config/default.toml",
                Path.home() / ".config/.wrangler/config/default.toml"]:
        if cfg.is_file():
            m = re.search(r'oauth_token\s*=\s*"([^"]+)"', cfg.read_text())
            if m:
                tok = m.group(1)
                break
    acct = None
    out = subprocess.run(["wrangler", "whoami"], capture_output=True, text=True, timeout=60).stdout
    m = re.search(r"\b([0-9a-f]{32})\b", out)
    if m:
        acct = m.group(1)
    return tok, acct


def api(acct, key):
    return ("https://api.cloudflare.com/client/v4/accounts/%s/r2/buckets/%s/objects/%s"
            % (acct, BUCKET, urllib.parse.quote(key, safe="/")))


def get_len(token, acct, key):
    req = urllib.request.Request(api(acct, key),
                                 headers={"Authorization": "Bearer %s" % token})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return len(r.read())
    except urllib.error.HTTPError as e:
        return -1 if e.code == 404 else -int(e.code)
    except Exception:
        return 0


def put(token, acct, key, data):
    req = urllib.request.Request(api(acct, key), data=data, method="PUT", headers={
        "Authorization": "Bearer %s" % token, "Content-Type": "image/png"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return r.status


def pages_head(key):
    r = subprocess.run(["curl", "-sI", "-o", "/dev/null", "-w", "%{http_code}",
                        "--max-time", "30", f"{HOST}/img/{key}"],
                       capture_output=True, text=True)
    return r.stdout.strip()


def main() -> int:
    manifest = json.loads((HERE / "upload_manifest.json").read_text(encoding="utf-8"))
    token, acct = token_account()
    assert token and acct, "REST token/account unavailable"
    print(f"keys={len(manifest)} acct={acct[:8]}…", flush=True)

    def work(item):
        key, rel = item
        local = ROOT / rel
        size = local.stat().st_size
        for attempt in range(3):
            ln = get_len(token, acct, key)
            if ln == size:
                return (key, "skipped_existing" if attempt == 0 else "uploaded", size, ln)
            try:
                put(token, acct, key, local.read_bytes())
            except Exception as e:
                if attempt == 2:
                    return (key, f"put_failed: {e}", size, 0)
                continue
        ln = get_len(token, acct, key)
        return (key, "uploaded" if ln == size else f"verify_len={ln}", size, ln)

    results = []
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for fut in cf.as_completed([ex.submit(work, it) for it in sorted(manifest.items())]):
            results.append(fut.result())
    results.sort()
    bad = [r for r in results if not str(r[1]).startswith(("uploaded", "skipped"))]
    for key, status, size, ln in results:
        if not str(status).startswith("skipped"):
            print(f"{status} {key} bytes={size} get_len={ln}", flush=True)

    head_ok = head_bad = 0
    head_detail = {}
    for key, *_ in results:
        code = pages_head(key)
        head_detail[key] = code
        if code == "200":
            head_ok += 1
        else:
            head_bad += 1
            print(f"HEAD {code} {key}", flush=True)
    summary = {"bucket": BUCKET, "host": HOST, "count": len(results),
               "rest_failures": [list(r) for r in bad],
               "pages_head_ok": head_ok, "pages_head_bad": head_bad,
               "pages_head": head_detail,
               "keys": [r[0] for r in results]}
    (HERE / "upload_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"REST done failures={len(bad)}; pages.dev HEAD 200={head_ok} other={head_bad}")
    return 1 if bad or head_bad else 0


if __name__ == "__main__":
    sys.exit(main())
