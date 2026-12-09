#!/usr/bin/env python3
"""UI driver for RevisionHub QB in Safari (existing logged-in tab).
Only clicks: level All/HL/SL buttons, 'Load more questions', and navigates
the tab by URL. NEVER clicks Ans/Got it/Missed/progress controls.
Polls fiber state (len/total/loading) between actions.
"""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from safari_js import run_js, run_js_find
from extract_state import get_len, js_len, FIND_PAGE

WIN = int(os.environ.get("RH_WINDOW", "1"))
TAB = int(os.environ.get("RH_TAB", "2"))

def run(js, timeout=180):
    if os.environ.get("RH_FIND", "1") == "1":
        out = run_js_find(js, timeout=timeout)
        if out == "NOTFOUND":
            raise RuntimeError("RevisionHub tab not found in any Safari window")
        return out
    return run_js(js, WIN, TAB, timeout=timeout)

STATE_JS = "(() => {" + FIND_PAGE + """
  const btns=[...document.querySelectorAll('button')].map(b=>(b.innerText||'').trim());
  return JSON.stringify({len: page.arr?page.arr.length:null,
    nums: page.hookVals.filter(v=>typeof v==='number'),
    bools: page.hookVals.filter(v=>typeof v==='boolean'),
    loadmore: btns.includes('Load more questions'),
    loading: btns.includes('Loading...') || btns.some(b=>b.startsWith('Loading')),
    href: location.href, title: document.title});
})()"""

def state():
    out = run(STATE_JS)
    if out.startswith(("NOHEADING", "NOPAGE")):
        return {"error": out}
    return json.loads(out)

def click_exact(text):
    js = """(() => { const b=[...document.querySelectorAll('button')].find(x=>(x.innerText||'').trim()===%s);
      if(!b) return 'NOBTN'; b.click(); return 'CLICKED'; })()""" % json.dumps(text)
    return run(js)

def navigate(url, timeout_s=75):
    js = "(() => { if(location.href!==%s){ location.href=%s; return 'NAV'; } return 'SAME'; })()" % (json.dumps(url), json.dumps(url))
    print("navigate:", run(js), url, file=sys.stderr)
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        time.sleep(3)
        s = state()
        if "error" not in s and s.get("len"):
            # settle: two equal reads
            time.sleep(2)
            s2 = state()
            if s2.get("len") == s.get("len") and not s2.get("loading"):
                return s2
    raise TimeoutError(f"navigate settle timeout {url}: {state()}")

def wait_settled(prev_len=None, timeout_s=120):
    """Wait until not loading and (len changed from prev or stable twice)."""
    t0 = time.time(); last = None; stable = 0
    while time.time() - t0 < timeout_s:
        time.sleep(3)
        s = state()
        if "error" in s:
            continue
        if s.get("loading"):
            stable = 0; last = s; continue
        if last is not None and s.get("len") == last.get("len"):
            stable += 1
            if stable >= 2:
                return s
        else:
            stable = 0
        last = s
    return state()

def load_all(max_clicks=250, per_click_timeout=150):
    """Click Load more until button gone or len stops growing. Returns final state."""
    for i in range(max_clicks):
        s = state()
        print(f"  load_all[{i}] len={s.get('len')} nums={s.get('nums')} loadmore={s.get('loadmore')} loading={s.get('loading')}", file=sys.stderr)
        if not s.get("loadmore") and not s.get("loading"):
            return s
        if s.get("loading"):
            s = wait_settled(timeout_s=per_click_timeout)
            continue
        before = s.get("len")
        r = click_exact("Load more questions")
        print(f"    click -> {r}", file=sys.stderr)
        if r != "CLICKED":
            time.sleep(2); continue
        s = wait_settled(prev_len=before, timeout_s=per_click_timeout)
        print(f"    after: len={s.get('len')} nums={s.get('nums')}", file=sys.stderr)
        if s.get("len") == before and not s.get("loadmore"):
            return s
    return state()

def set_level(level):
    """Click All/HL/SL level button, wait for state replacement."""
    before = state()
    r = click_exact(level)
    print(f"set_level {level}: {r} (before len={before.get('len')})", file=sys.stderr)
    if r != "CLICKED":
        raise RuntimeError(f"level button {level} not found")
    return wait_settled(timeout_s=150)

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "state":
        print(json.dumps(state(), indent=1))
    elif cmd == "level":
        print(json.dumps(set_level(sys.argv[2]), indent=1))
    elif cmd == "loadall":
        print(json.dumps(load_all(), indent=1))
    elif cmd == "navigate":
        print(json.dumps(navigate(sys.argv[2]), indent=1))
    elif cmd == "click":
        print(click_exact(sys.argv[2]))
    elif cmd == "reload":
        print(run("(() => { location.reload(); return 'RELOADING'; })()"))
        time.sleep(3)
        print(json.dumps(wait_settled(timeout_s=90), indent=1))
