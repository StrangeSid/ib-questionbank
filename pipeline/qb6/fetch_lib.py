"""QB6 static-mirror fetch helpers.

The mirror is a TinyFileManager (TFM) front end.  Direct file URLs get a
Cloudflare challenge on this host; the index.php preview endpoint
(`?p=<dir>&view=<file>`) returns 200 and embeds the file text HTML-escaped
inside `<pre class="with-hljs"><code>`.  We fetch through that endpoint and
unescape.

Cookies come from a headed SeleniumBase UC harvest (see uc_harvest.py in
~/ib-resource-scraping); pass the JSON file produced there.
"""
import html
import json
import re
import time

BASE = "https://repo.pirateib.sh/index.php"
QBROOT = ("IB QUESTIONBANKS/6. Sixth Edition - 2025 Sciences/questionbank/en/"
          "teachers/pirateIB/questionbanks")
PRE_RE = re.compile(r'<pre class="with-hljs"><code[^>]*>(.*?)</code></pre>', re.S)


def make_session(cookie_file="/tmp/pb_cookies.json"):
    import sys
    sys.path.insert(0, "/Users/sid/ib-resource-scraping")
    from ib_scrape.connectors import uc_harvest
    h = json.load(open(cookie_file))
    return uc_harvest.cffi_session(h)


def fetch_view(s, directory, filename, retries=3, pause=0.35):
    """Fetch one file through the TFM preview endpoint; returns text."""
    last = None
    for attempt in range(retries):
        try:
            r = s.get(BASE, params={"p": directory, "view": filename}, timeout=90)
            if r.status_code == 200:
                m = PRE_RE.search(r.text)
                if m:
                    return html.unescape(m.group(1))
                if len(r.text) < 8000:
                    raise RuntimeError("preview wrapper short/no <pre> block")
            last = RuntimeError(f"HTTP {r.status_code} len={len(r.content)}")
        except Exception as e:  # noqa: BLE001 - network retry loop
            last = e
        time.sleep(pause * (attempt + 2))
    raise RuntimeError(f"fetch failed {directory}/{filename}: {last}")


def fetch_index(s, directory, filename, retries=3, pause=0.35):
    """Fetch a plain app page (index/dashboard) — content is not in <pre>."""
    for attempt in range(retries):
        r = s.get(BASE, params={"p": directory, "view": filename}, timeout=90)
        if r.status_code == 200 and len(r.text) > 8000:
            return r.text
        time.sleep(pause * (attempt + 2))
    raise RuntimeError(f"index fetch failed {directory}/{filename}")


def qb_dir(subject_dir, sub=""):
    p = f"{QBROOT}/{subject_dir}"
    return f"{p}/{sub}" if sub else p
