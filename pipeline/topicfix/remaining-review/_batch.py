import json,sys,re
subj=sys.argv[1]; start=int(sys.argv[2]); count=int(sys.argv[3])
rows=[json.loads(l) for l in open('pipeline/topicfix/remaining-review/_remaining_dump.jsonl')]
props=[json.loads(l) for l in open('pipeline/topicfix/remaining-review/_proposals.jsonl')]
sci=[r for r in rows if r['subject']==subj]
pmap={p['id']:p for p in props}
def clean(s): return re.sub(r'\s+',' ',s or '').strip()
for i,r in enumerate(sci[start:start+count],start):
    p=pmap[r['id']]
    stem=clean(r.get('stem_text'))
    parts=[clean(x.get('text')) for x in (r.get('parts') or [])]
    # drop parts that just duplicate stem
    ptxt=[x for x in parts if x and not stem.startswith(x[:80]) and x[:80] not in stem[:200]]
    body=stem[:240]
    if ptxt: body+=" || PARTS: "+" / ".join(ptxt)[:560]
    kw=",".join(f"{c}:{s}" for c,s in p['kw'][:2]) or "-"
    nb=",".join(f"{c}" for c,s in p['nb'][:2]) or "-"
    pm=" PM:"+",".join(p['part_multi']) if len(p.get('part_multi') or [])>=2 else ""
    print(f"{i} {r['id']} {r.get('course')} P{r.get('paper')}q{r.get('q_no')} KW[{kw}] NB[{nb}]{pm} :: {body}")
