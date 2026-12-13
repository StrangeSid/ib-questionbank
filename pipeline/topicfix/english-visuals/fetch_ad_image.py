"""Fetch + convert the m25 TZ1 Text 1 apartment-advertisement images.

The IB released PDF redacts this passage (verified: PDF pp.3-4 of
TZ1 SL/HL contain no images, only "Removed for copyright reasons"), so
the ad's own visuals are embeds from the identified original listing
(Bourkes, Unit 114/154 Mill Point Road, South Perth; Wayback capture
2024-02-24 saved next to this script). Images chosen to match the
markscheme's description (skyline/river photographs, interior,
floorplan, coloured Bourkes logo):

  ad1  main gallery photo (living interior)
       https://bourkes.com.au/wp-content/uploads/2024/01/1P9435-South-Perth.jpg
  ad2  balcony photo (Perth skyline + Swan River view)
       https://bourkes.com.au/wp-content/uploads/2024/01/1P9435-South-Perth-1.jpg
  ad3  floorplan + site plan sheet (AgentBox CDN, linked from listing)
       https://agentboxcdn.com.au/clients-data/747/public_html/media/lt/1/1P9435/fp/170435469147075982-rsz.jpg

Outputs PNG (max width 1600, <2MB asserted) to
data/corpus/english-visuals/ENLL-2025-05-TZ1-P1-text1-ad{1,2,3}.png
(shared by the HL and SL master records).
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "data" / "corpus" / "english-visuals"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}

SOURCES = [
    ("ENLL-2025-05-TZ1-P1-text1-ad1.png",
     "https://bourkes.com.au/wp-content/uploads/2024/01/1P9435-South-Perth.jpg",
     "listing main photo: living interior with balcony/city view"),
    ("ENLL-2025-05-TZ1-P1-text1-ad2.png",
     "https://bourkes.com.au/wp-content/uploads/2024/01/1P9435-South-Perth-1.jpg",
     "listing gallery photo 1: balcony, Perth skyline and Swan River"),
    ("ENLL-2025-05-TZ1-P1-text1-ad3.png",
     "https://agentboxcdn.com.au/clients-data/747/public_html/media/lt/1/1P9435/fp/170435469147075982-rsz.jpg",
     "listing floorplan + site plan sheet (Bourkes branded)"),
]
MAX_W = 1600
MAX_BYTES = 2 * 1024 * 1024


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def to_png(data: bytes, max_w: int) -> bytes:
    im = Image.open(io.BytesIO(data)).convert("RGB")
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = []
    for name, url, desc in SOURCES:
        raw = fetch(url)
        png = to_png(raw, MAX_W)
        w = MAX_W
        while len(png) > MAX_BYTES and w > 800:  # shrink until under cap
            w = int(w * 0.8)
            png = to_png(raw, w)
        assert len(png) <= MAX_BYTES, f"{name} still {len(png)} bytes at width {w}"
        dest = OUT_DIR / name
        dest.write_bytes(png)
        im = Image.open(io.BytesIO(png))
        row = {"file": name, "source_url": url, "description": desc,
               "width": im.width, "height": im.height, "bytes": len(png),
               "sha256": hashlib.sha256(png).hexdigest()}
        report.append(row)
        print(f"{name} {im.size} {len(png)} bytes sha256={row['sha256'][:12]}")
        print(f"  src: {url}")
    out = Path(__file__).parent / "ad_image_sources.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"-> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
