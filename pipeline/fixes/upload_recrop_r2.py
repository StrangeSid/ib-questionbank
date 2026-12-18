#!/usr/bin/env python3
"""Upload re-cropped Bio/Chem & Phys/Maths PNGs from data/topicfix/recrop_manifest.json
to R2 bucket ibqb-images, overwriting stale full-page objects where Content-Length differs."""
import concurrent.futures as cf
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "data" / "topicfix" / "recrop_manifest.json"
sys.path.insert(0, str(ROOT / "pipeline" / "case-study-fix"))
import upload_r2 as ur2  # noqa: E402


def main():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    items = {}
    for it in data.get("all") or []:
        key = it.get("r2_key")
        fp = ROOT / it["file"]
        if key and fp.is_file():
            items[key] = fp
    print(f"Targets in recrop_manifest: {len(items)}")

    tok, acct = ur2.token_account()
    if not tok or not acct:
        print("Missing wrangler/Cloudflare credentials; skipping R2 upload.")
        return 1

    to_upload = []
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(ur2.head_live, k): (k, fp) for k, fp in sorted(items.items())}
        for fut in cf.as_completed(futs):
            k, fp = futs[fut]
            try:
                ok, cl = fut.result()
            except Exception:
                ok, cl = False, None
            if not (ok and cl == fp.stat().st_size):
                to_upload.append((k, fp))
    print(f"Need upload (new or size changed): {len(to_upload)}/{len(items)}", flush=True)
    if not to_upload:
        return 0

    done = 0
    errors = []
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(ur2.put_r2, acct, tok, k, fp): k for k, fp in to_upload}
        for fut in cf.as_completed(futs):
            k = futs[fut]
            try:
                fut.result()
                done += 1
                if done % 50 == 0:
                    print(f"  uploaded {done}/{len(to_upload)}...", flush=True)
            except Exception as e:
                errors.append((k, str(e)[:120]))
    print(f"Uploaded: {done}/{len(to_upload)}, errors: {len(errors)}", flush=True)
    if errors:
        print("Errors sample:", errors[:5])
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
