"""Upload english-visuals PNGs to R2 ibqb-images at english/<basename>.

REST transport with wrangler OAuth token (same discovery as
pipeline/assets/upload_r2.py), wrangler CLI fallback per file.
HEAD-verifies every key after upload (status + Content-Length == bytes).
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
SRC = ROOT / "data" / "corpus" / "english-visuals"
BUCKET = "ibqb-images"
OUT = Path(__file__).parent / "upload_english_summary.json"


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
    """REST GET full object (HEAD is 405 on this endpoint); returns byte len or -1."""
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


def main() -> int:
    files = sorted(SRC.glob("*.png"))
    token, acct = token_account()
    print(f"files={len(files)} token={'yes' if token else 'no'} acct={acct[:8] if acct else '?'}…", flush=True)
    results = []

    def work(f: Path):
        key = f"english/{f.name}"
        size = f.stat().st_size
        assert token and acct, "REST token/account unavailable"
        ln = get_len(token, acct, key)
        if ln == size:
            return (key, "skipped_existing", size, ln)
        try:
            put(token, acct, key, f.read_bytes())
        except Exception as e:
            return (key, f"put_failed: {e}", size, 0)
        ln = get_len(token, acct, key)
        return (key, "uploaded" if ln == size else f"verify_len={ln}", size, ln)

    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for fut in cf.as_completed([ex.submit(work, f) for f in files]):
            results.append(fut.result())
    results.sort()
    bad = [r for r in results if not str(r[1]).startswith(("uploaded", "skipped"))]
    for key, status, size, ln in results:
        print(f"{status:18} {key} bytes={size} head_len={ln}")
    summary = {"bucket": BUCKET, "count": len(results),
               "failures": [list(r) for r in bad],
               "keys": [r[0] for r in results]}
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"done failures={len(bad)} -> {OUT}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
