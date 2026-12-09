#!/usr/bin/env python3
"""Extract React-fiber question state from RevisionHub QB page in Safari.
Reads (never clicks Ans/progress): walks from 'Question 1' heading up to page
component, takes first hook state that is an array of question objects.
Usage:
  python3 extract_state.py meta            # topicsConfig/facets/hooks summary -> stdout json
  python3 extract_state.py slice A B       # questions[A:B] as JSON array -> stdout
  python3 extract_state.py dump OUTFILE    # all questions -> jsonl; meta -> OUTFILE.meta.json
Env: RH_WINDOW (1) RH_TAB (2)
"""
import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from safari_js import run_js, run_js_find

WIN = int(os.environ.get("RH_WINDOW", "1"))
TAB = int(os.environ.get("RH_TAB", "2"))

FIND_PAGE = """
  function fk(el){ return el ? Object.keys(el).find(k=>k.startsWith('__reactFiber')) : null; }
  const h = [...document.querySelectorAll('h1,h2')].find(e=>/^Question 1$/.test((e.innerText||'').trim()))
    || [...document.querySelectorAll('h1,h2')].find(e=>/^Question \\d+$/.test((e.innerText||'').trim()));
  if(!h) return 'NOHEADING:'+location.href;
  let f = h[fk(h)]; let hops=0; let page=null;
  while(f && hops<60){
    if(f.memoizedProps && f.memoizedProps.topicsConfig && f.memoizedState){
      let hook=f.memoizedState; let arr=null; const hookVals=[];
      let hn=0;
      while(hook && hn<20){ const ms=hook.memoizedState;
        if(Array.isArray(ms)&&ms.length&&ms[0]&&typeof ms[0]==='object'&&('questionText' in ms[0])&&!arr) arr=ms;
        hookVals.push(ms); hook=hook.next; hn++; }
      page={props:f.memoizedProps, arr, hookVals}; break;
    }
    f=f.return; hops++;
  }
  if(!page) return 'NOPAGE';
"""

SER = """
  function ser(v){ const anc=[];
    return JSON.stringify(v,function(k,val){
      while(anc.length && anc[anc.length-1]!==this) anc.pop();
      if(val&&typeof val==='object'){
        if(val instanceof Date) return {_date:val.toISOString()};
        if(val instanceof Map) return {_map:Object.fromEntries(val)};
        if(val instanceof Set) return {_set:[...val]};
        if(anc.includes(val)) return {_circular:true};
        anc.push(val);
      }
      if(typeof val==='function') return {_fn:true};
      if(typeof val==='undefined') return null;
      return val; }); }
"""

def js_meta():
    return "(() => {" + FIND_PAGE + """
      const p=page.props;
      const hooks = page.hookVals.map(v=> Array.isArray(v)?{arr_len:v.length}:(v&&typeof v==='object'?Object.keys(v).slice(0,10):v));
      return JSON.stringify({href:location.href, title:document.title, group:p.group, subject:p.subject,
        defaultLevel:p.defaultLevel, availableFormats:p.availableFormats, availableAos:p.availableAos,
        availableSections:p.availableSections, availableSkillGroups:p.availableSkillGroups,
        examFacets:p.examFacets, syllabusFacet:p.syllabusFacet, topicsConfig:p.topicsConfig,
        state_len: page.arr?page.arr.length:null, hooks});
    })()"""

def js_slice(a, b):
    return "(() => {" + FIND_PAGE + SER + """
      if(!page.arr) return 'NOARR';
      return ser(page.arr.slice(%d,%d));
    })()""" % (a, b)

def js_len():
    return "(() => {" + FIND_PAGE + """
      return JSON.stringify({len: page.arr?page.arr.length:null,
        total: page.hookVals.filter(v=>typeof v==='number'),
        href: location.href});
    })()"""

def run(js):
    if os.environ.get("RH_FIND", "1") == "1":
        out = run_js_find(js, timeout=180)
        if out == "NOTFOUND":
            raise RuntimeError("RevisionHub tab not found in any Safari window")
        return out
    return run_js(js, WIN, TAB, timeout=180)

def get_len():
    out = run(js_len())
    if out.startswith(("NOHEADING", "NOPAGE")):
        raise RuntimeError(out)
    return json.loads(out)

def dump(outfile):
    meta = json.loads(run(js_meta()))
    n = meta["state_len"]
    print(f"state_len={n} total-hooks={meta['hooks']} href={meta['href']}", file=sys.stderr)
    ids = []
    with open(outfile, "w") as f:
        a = 0
        while a < n:
            step = int(os.environ.get('RH_SLICE','10'))
            b = min(a + step, n)
            raw = run(js_slice(a, b))
            if raw.startswith(("NOHEADING", "NOPAGE", "NOARR")):
                raise RuntimeError(raw)
            arr = json.loads(raw)
            for q in arr:
                f.write(json.dumps(q, ensure_ascii=False) + "\n")
                ids.append(q.get("id"))
            print(f"  {b}/{n}", file=sys.stderr)
            a = b
    with open(outfile + ".meta.json", "w") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(f"wrote {len(ids)} questions to {outfile}; unique ids={len(set(ids))}", file=sys.stderr)
    return meta, ids

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "meta":
        print(run(js_meta()))
    elif cmd == "len":
        print(run(js_len()))
    elif cmd == "slice":
        print(run(js_slice(int(sys.argv[2]), int(sys.argv[3]))))
    elif cmd == "dump":
        dump(sys.argv[2])
    else:
        raise SystemExit(f"unknown cmd {cmd}")
