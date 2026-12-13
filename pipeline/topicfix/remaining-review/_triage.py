import json,re,collections,math,sys,importlib.util
sys.path.insert(0,'pipeline/sciences'); import topics
spec=importlib.util.spec_from_file_location("scimap","pipeline/topicfix/sciences/map_unmapped.py")
scimap=importlib.util.module_from_spec(spec); spec.loader.exec_module(m := scimap) if False else spec.loader.exec_module(scimap)
STOP=set("the and for are with which what when where this that from have has were was will would can could should into between during about after before than then there these those they them their its it is as at on by of to in a an be or not no if".split())
def toks(text): return [t for t in re.findall(r"[a-z][a-z0-9]{2,}",(text or '').lower()) if t not in STOP]
def fulltext(r): return (r.get('stem_text') or '')+" "+" ".join(p.get('text') or '' for p in (r.get('parts') or []))
master=[json.loads(l) for l in open('data/master/questions.jsonl')]
models={}
for subj in ('Biology','Chemistry','Physics'):
    cnt=collections.defaultdict(collections.Counter); tot=collections.Counter(); vocab=set(); ncls=collections.Counter()
    for r in master:
        if r['subject']==subj and len(r.get('topic_codes') or [])==1:
            c=r['topic_codes'][0]; ncls[c]+=1; ts=toks(fulltext(r)); tot[c]+=len(ts)
            for t in ts: cnt[c][t]+=1; vocab.add(t)
    N=sum(ncls.values()); priors={c:ncls[c]/N for c in cnt}
    models[subj]=(cnt,tot,vocab,priors)
def nb_scores(subj,text,course):
    cnt,tot,vocab,priors=models[subj]; ts=toks(text); out=[]
    hl=topics.HL_ONLY.get(subj,set()) if course=='SL' else set()
    for c in cnt:
        if c in hl: continue
        denom=tot[c]+len(vocab); cc=cnt[c]; s=math.log(priors[c])
        for t in ts:
            if t in vocab: s+=math.log((cc.get(t,0)+1)/denom)
        out.append((c,s))
    out.sort(key=lambda x:-x[1]); return out
def kw_scores(subj,text,course):
    sc=scimap.score_ext(subj,text)
    if course=='SL':
        hl=topics.HL_ONLY.get(subj,set()); sc=[x for x in sc if x[0] not in hl]
    return [(c,s) for c,s,h in sc]
rows=[json.loads(l) for l in open('pipeline/topicfix/remaining-review/_remaining_dump.jsonl')]
sci=[r for r in rows if r['subject'] in ('Biology','Chemistry','Physics')]
out=open('pipeline/topicfix/remaining-review/_proposals.jsonl','w')
cats=collections.Counter()
for r in sci:
    text=fulltext(r); kw=kw_scores(r['subject'],text,r.get('course')); nb=nb_scores(r['subject'],text,r.get('course'))
    kwtop=kw[0] if kw else (None,0); nbtop=nb[0] if nb else (None,0.0)
    nbmarg=(nb[0][1]-nb[1][1]) if len(nb)>1 else 99
    agree = kwtop[0] is not None and kwtop[0]==nbtop[0]
    if agree and kwtop[1]>=3: cat='agree_kw3'
    elif agree: cat='agree_kw<3'
    elif kwtop[1]>=3: cat='disagree_kw3'
    elif kw: cat='disagree_kw12'
    else: cat='kw_none'
    cats[(r['subject'],cat)]+=1
    # per-part candidates
    parts=r.get('parts') or []
    parttops=[]
    if len(parts)>=3:
        for p in parts:
            pt=(p.get('text') or '')
            if len(pt.strip())<15: continue
            pk=kw_scores(r['subject'],pt,r.get('course')); pn=nb_scores(r['subject'],pt,r.get('course'))
            if pk and pn and pk[0][0]==pn[0][0] and pk[0][1]>=3: parttops.append(pk[0][0])
            elif pk and pk[0][1]>=4 and (len(pk)<2 or pk[0][1]-pk[1][1]>=2): parttops.append(pk[0][0])
    multi=sorted(set(parttops))
    out.write(json.dumps({'id':r['id'],'subject':r['subject'],'course':r.get('course'),'paper':r.get('paper'),'q_no':r.get('q_no'),'kw':kw[:3],'nb':[(c,round(s,2)) for c,s in nb[:3]],'nbmarg':round(nbmarg,2),'cat':cat,'part_multi':multi},ensure_ascii=False)+"\n")
out.close()
for k in sorted(cats): print(k,cats[k])
print("total",sum(cats.values()))
