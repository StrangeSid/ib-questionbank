#!/usr/bin/env python3
"""Site click-path smoke (STEP 3 validation), no browser available:
replicates site/index.html data logic —
 applyData: questions pushed per manifest chunk; subject.topics replaced by chunk topics (total recomputed)
 questionsForTopic(subject, topic): q.subject==sid and q.topic==topic.code
 renderPractice(qid): findQuestion(id); topicOf(subject,q.topic); needs q.parts entries [label,text,marks,scheme]
Checks economics (first subject) subject->topic->practice on a REAL master record,
plus every manifest chunk's questions resolve to a topic in their chunk and a master record.
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SD = ROOT / "site/data"
master = {json.loads(l)["id"] + "|" + json.loads(l).get("canonical_lane", ""): json.loads(l)
          for l in (ROOT / "data/master/questions.jsonl").read_text().splitlines() if l.strip()}
manifest = json.loads((SD / "manifest.json").read_text())
all_q, errors = [], []
for e in manifest["subjects"]:
    ch = json.loads((SD / e["chunk"].replace("data/", "")).read_text())
    topics = {t["code"] for t in ch["topics"]}
    for q in ch["questions"]:
        # applyData topic total recompute + questionsForTopic reachability
        if q["subject"] != e["id"] or q["topic"] not in topics:
            errors.append(f"{e['id']}:{q['id']} topic {q['topic']!r} not in chunk topics")
        if len(q["parts"]) < 2 or not any(p[3] for p in q["parts"]):
            errors.append(f"{e['id']}:{q['id']} practice needs >=2 parts with a scheme")
        key = q["id"] + "|" + q.get("canonicalLane", "")
        if key not in master:
            errors.append(f"{e['id']}:{q['id']} not a master record ({key})")
        if q.get("canonicalLane", "").startswith("predicted") and not q["prov"].startswith("Predicted"):
            errors.append(f"{e['id']}:{q['id']} predicted record missing Predicted prov label")
        all_q.append(q)
print(f"manifest subjects={len(manifest['subjects'])} chunk questions={len(all_q)} errors={len(errors)}")
for x in errors[:15]:
    print(" ERROR:", x)

eco = json.loads((SD / "economics.json").read_text())
q0 = eco["questions"][0]
m = master[q0["id"] + "|" + q0["canonicalLane"]]
print("\nCLICK-PATH economics -> topic -> practice (first chunk question):")
print(f" subject=economics topic={q0['topic']} title={[t['title'] for t in eco['topics'] if t['code']==q0['topic']]}")
print(f" question id={q0['id']} prov={q0['prov']!r} total={q0['total']} parts={len(q0['parts'])} "
      f"scheme_parts={sum(1 for p in q0['parts'] if p[3])}")
print(f" master record: lane={m['canonical_lane']} era={m.get('era')} topics={m.get('topic_codes')} "
      f"sources={len(m['sources'])} stem[:80]={repr((m.get('stem_text') or '')[:80])}")
print(f" part0: {q0['parts'][0][0]} {q0['parts'][0][1][:80]!r} marks={q0['parts'][0][2]} scheme[0]={q0['parts'][0][3][:1]}")
assert not errors
print("SMOKE OK")
return_code = 0
sys.exit(return_code)
