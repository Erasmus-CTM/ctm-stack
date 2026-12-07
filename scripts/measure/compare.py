"""Compare a measurement (requests.jsonl + dyn-*.jsonl in MEASURE_DIR) with an inventory.

usage: compare.py INVENTORY.json[.gz] MEASURE_DIR [BASELINE_DYN.jsonl ...]

Per question: build (a compile request exists), run (the question opened and seeded without a build/open error;
a failing own test still counts as run) and pass (its own XML tests and the teacher full-mark check pass at seed 1).
Prints the counts, newly built/passing questions grouped by the first gap the inventory recorded for them, and every
question that passed in a baseline file and does not pass now.
"""
import sys,json,gzip,collections,os
inv,mdir=sys.argv[1],sys.argv[2]
opener=gzip.open if inv.endswith('.gz') else open
questions={(r['file'],r['question']):r for r in json.load(opener(inv))['questions']}
req={}
for l in open(os.path.join(mdir,'requests.jsonl')):
    r=json.loads(l);req[tuple(r['key'])]=r
dyn={}
for f in sorted(os.listdir(mdir)):
    if f.startswith('dyn-') and f.endswith('.jsonl'):
        for l in open(os.path.join(mdir,f)):
            r=json.loads(l);dyn[tuple(r['key'])]=r
def state(k):
    if 'request' not in req.get(k,{}):return 'no-build'
    r=dyn.get(k)
    if r is None:return 'build-unmeasured'
    if r.get('ok'):return 'pass'
    e=r.get('error','')
    return 'fail-test' if r.get('failedTests') else 'fail-run'
c=collections.Counter(state(k) for k in req)
built=sum(v for s,v in c.items() if s!='no-build');ran=c['pass']+c['fail-test']
print('questions',len(req),'build',built,'run (seeded or own-test failure)',ran,'pass own tests',c['pass'],dict(c))
gaps=collections.Counter()
for k in req:
    if state(k)=='pass' and questions[k]['status']=='blocked':gaps[questions[k].get('first_gap','?')]+=1
print('newly passing, by first gap of the old inventory:')
for g,n in gaps.most_common():print(' ',n,g)
base=set()
for f in sys.argv[3:]:
    for l in open(f):
        r=json.loads(l)
        if r.get('ok'):base.add(tuple(r['key']))
lost=[k for k in base if state(k)!='pass']
print('passed in baseline, not now:',len(lost))
for k in lost:print(' ',k,(dyn.get(k,{}).get('error') or req.get(k,{}).get('compile_error') or '')[:300])
