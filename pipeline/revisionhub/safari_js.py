#!/usr/bin/env python3
"""Run JS in user's Safari tab (read-only by construction of snippets).
Usage: python3 safari_js.py <js_file> [window] [tab]
Prints JS return value to stdout. JS file read via AppleScript `read POSIX file`.
"""
import subprocess, sys, tempfile, os

def _run_osascript(script, timeout):
    import time
    last = None
    for attempt in range(4):
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"osascript timeout after {timeout}s") from e
        if r.returncode == 0:
            return r.stdout.strip()
        last = f"rc={r.returncode}: {r.stderr.strip()} {r.stdout.strip()[:300]}"
        if "-1728" in last or "-1719" in last:  # transient: tab/window mid-rearrange
            time.sleep(2)
            continue
        break
    raise RuntimeError(f"osascript failed {last}")

def run_js(js: str, window=1, tab=2, timeout=120):
    # write JS to temp file in approved temp dir
    fd, path = tempfile.mkstemp(prefix="rh_js_", suffix=".js", dir="/private/var/folders/sj/q8f3r2m51yb0h7jv44c3t6900000gn/T/opencode")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(js)
        script = f'tell application "Safari" to do JavaScript (read POSIX file "{path}") in tab {tab} of window {window}'
        return _run_osascript(script, timeout)
    finally:
        try: os.unlink(path)
        except OSError: pass

def run_js_find(js: str, needle="revisionhub.study/ib/", timeout=120):
    """Run JS in whichever Safari tab's URL contains needle (window-order proof)."""
    fd, path = tempfile.mkstemp(prefix="rh_js_", suffix=".js", dir="/private/var/folders/sj/q8f3r2m51yb0h7jv44c3t6900000gn/T/opencode")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(js)
        script = (
            'tell application "Safari"\n'
            'set foundTab to missing value\n'
            'repeat with w in windows\n'
            'repeat with t in tabs of w\n'
            f'if (URL of t) contains "{needle}" then set foundTab to t\n'
            'end repeat\n'
            'end repeat\n'
            'if foundTab is missing value then return "NOTFOUND"\n'
            f'return do JavaScript (read POSIX file "{path}") in foundTab\n'
            'end tell'
        )
        return _run_osascript(script, timeout)
    finally:
        try: os.unlink(path)
        except OSError: pass

if __name__ == "__main__":
    jsfile = sys.argv[1]
    window = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    tab = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    with open(jsfile) as f:
        js = f.read()
    sys.stdout.write(run_js(js, window, tab))
