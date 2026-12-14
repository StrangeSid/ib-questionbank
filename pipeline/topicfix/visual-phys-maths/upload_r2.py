#!/usr/bin/env python3
"""Upload visual-fix-phys-maths PNGs to R2 bucket ibqb-images.

Keys: primary per corrections assets[].r2_key (physics/<base> | maths/<base>)
plus, where present, r2_key_alias (<canonical_lane>/<base>: qb6/sciences/
predicted-stem) so a plain master append + site regen (renderer lane =
canonical_lane) resolves without converter changes. Phase 2 may use either.

REST transport (wrangler OAuth token, same discovery as
pipeline/topicfix/english-visuals/upload_r2_english.py). Each key:
GET-length check (skip if equal) -> PUT -> GET verify byte-length == local.
Resumable: rerunning skips already-correct objects.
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
CORRECTIONS = ROOT / "data/topicfix/visual-phys-maths_assets.jsonl"
BUCKET = "ibqb-images"
OUT = Path(__file__).parent / "upload_summary.json"
WORKERS = 3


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
    req = urllib.request.Request(api(acct, key), headers={"Authorization": "Bearer %s" % token})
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


def collect_tasks():
    tasks = []  # (key, local_path, kind)
    seen = set()
    for line in CORRECTIONS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        c = json.loads(line)
        for a in c["assets"]:
            local = ROOT / a["file"]
            for key_field, kind in (("r2_key", "primary"), ("r2_key_alias", "alias")):
                key = a.get(key_field)
                if key and key not in seen:
                    seen.add(key)
                    tasks.append((key, local, kind))
    return tasks


def main() -> int:
    tasks = collect_tasks()
    token, acct = token_account()
    print(f"tasks={len(tasks)} token={'yes' if token else 'no'} acct={acct[:8] if acct else '?'}…", flush=True)
    assert token and acct, "REST token/account unavailable"
    results = []

    def work(task):
        import time
        key, local, kind = task
        size = local.stat().st_size
        last = "no_attempt"
        for attempt in range(4):
            ln = get_len(token, acct, key)
            if ln == size:
                return (key, kind, "skipped_existing" if attempt == 0 else "uploaded", size, ln)
            try:
                put(token, acct, key, local.read_bytes())
            except Exception as e:
                last = f"put_failed: {e}"
                time.sleep(2 + attempt * 3)
                continue
            ln = get_len(token, acct, key)
            if ln == size:
                return (key, kind, "uploaded", size, ln)
            last = f"verify_len={ln}"
            time.sleep(2 + attempt * 3)
        return (key, kind, last, size, 0)

    done = 0
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for fut in cf.as_completed([ex.submit(work, t) for t in tasks]):
            results.append(fut.result())
            done += 1
            if done % 200 == 0:
                print(f"...{done}/{len(tasks)}", flush=True)
    bad = [r for r in results if not str(r[2]).startswith(("uploaded", "skipped"))]
    summary = {
        "bucket": BUCKET,
        "primary_total": sum(1 for r in results if r[1] == "primary"),
        "primary_ok": sum(1 for r in results if r[1] == "primary" and str(r[2]).startswith(("uploaded", "skipped"))),
        "alias_total": sum(1 for r in results if r[1] == "alias"),
        "alias_ok": sum(1 for r in results if r[1] == "alias" and str(r[2]).startswith(("uploaded", "skipped"))),
        "failures": [list(r) for r in bad],
    }
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "failures"}, indent=1))
    print(f"failures={len(bad)} -> {OUT}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
