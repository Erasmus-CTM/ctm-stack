"""Compare a measurement (requests.jsonl + dyn-*.jsonl in MEASURE_DIR) with an inventory.

usage: compare.py INVENTORY.json[.gz] MEASURE_DIR [BASELINE_DYN.jsonl ...]

Per question: build (a compile request exists), run (the question opened and seeded without a build/open error;
a failing own test or an over-marking answer still counts as run) and pass (its own XML tests and the teacher full-mark check pass at seed 1, and no wrong
answer (0 or 1) scores full marks because an answer test returned true for it, without an XML test that expects it: otherwise the state is fail-overmark-answertest, an
engine over-mark that is possible). A trivial answer that scores full marks without any such test is a question over-mark: the question gives those marks as it is
written, the state stays pass, and the question is counted in pass_question_overmark (the rows say which answers and why). Pass is also reported by evidence kind
(what the question's XML tests are evidence of: xml-mixed, xml-full-only, self-check-only).
An optional file MEASURE_DIR/oracle.jsonl (scripts/measure/oracle.py: one row {key, class, status} per fail-overmark-answertest question and per question over-mark (`overmarkAsAuthored`), status stack-agrees,
engine-only or unconfirmed) says what stock STACK does with those answers; without it every one is unconfirmed.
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
    if r.get('reason') in ('overmark-answertest','overmark'):return 'fail-overmark-answertest'   # 'overmark' is the reason of the first version of the gate (every full-marks probe)
    return 'fail-test' if r.get('failedTests') else 'fail-run'
c=collections.Counter(state(k) for k in req)
built=sum(v for s,v in c.items() if s!='no-build');ran=c['pass']+c['fail-test']+c['fail-overmark-answertest']
oracle={}
if os.path.exists(os.path.join(mdir,'oracle.jsonl')):
    for l in open(os.path.join(mdir,'oracle.jsonl')):
        if l.strip():r=json.loads(l);oracle[tuple(r['key'])]=r['status']
question_overmarks=[k for k in req if state(k)=='pass' and dyn[k].get('overmarkAsAuthored')]
def oracle_status(k):return oracle.get(k,'unconfirmed') if state(k)=='fail-overmark-answertest' or k in question_overmarks else ''
oracles=collections.Counter(oracle_status(k) for k in req if state(k)=='fail-overmark-answertest')
question_oracles=collections.Counter(oracle_status(k) for k in question_overmarks)
reasons=collections.Counter(o['reason'] for k in question_overmarks for o in dyn[k]['overmarkAsAuthored'])
evidence=collections.Counter((dyn[k].get('evidence') or 'unknown') for k in req if state(k)=='pass')
print('questions',len(req),'build',built,'run (seeded, own-test failure or over-marking)',ran,'pass own tests',c['pass'],dict(c))
print('question over-marks (the engine showed that no answer test took part in the full marks of a trivial answer; still pass):',len(question_overmarks),'questions, by reason',dict(reasons),'by stock STACK',dict(question_oracles),
      '| engine over-marks possible (an answer test returned true for a trivial answer; stop):',c['fail-overmark-answertest'],'by stock STACK',dict(oracles))
print('pass by evidence (xml-mixed: some test expects less than full marks; xml-full-only: every test expects full marks; self-check-only: no test; unknown: a row of an earlier measurement):',dict(evidence))
gaps=collections.Counter()
for k in req:
    if state(k)=='pass' and questions[k]['status']=='blocked':gaps[questions[k].get('first_gap','?')]+=1
print('newly passing, by first gap of the old inventory:')
for g,n in gaps.most_common():print(' ',n,g)
table=collections.defaultdict(lambda:[0,0,0,0])
for k in req:
    if questions[k]['status']!='blocked':continue
    g=questions[k].get('first_gap','?');st=state(k);t=table[g];t[0]+=1
    if st!='no-build':t[1]+=1
    if st in('pass','fail-test','fail-overmark-answertest'):t[2]+=1
    if st=='pass':t[3]+=1
print('blocked at the first measurement, by first gap: blocked, built, ran, passed own tests')
for g,t in sorted(table.items(),key=lambda x:-x[1][0]):
    if t[1]:print(' ',*t,g)
anyg=collections.defaultdict(lambda:[0,0,0,0])
for k in req:
    if questions[k]['status']!='blocked':continue
    st=state(k)
    for g in set(questions[k].get('gaps',[])):
        t=anyg[g];t[0]+=1;t[1]+=st!='no-build';t[2]+=st in('pass','fail-test','fail-overmark-answertest');t[3]+=st=='pass'
print('by any recorded gap (a question counts under each of its gaps): blocked, built, ran, passed')
for g,t in sorted(anyg.items(),key=lambda x:-x[1][0])[:25]:print(' ',*t,g)
summary={'method':'runtime-v3 seed=1 (QuestionCompiler.seed), scripts/measure; build = a compile request exists; run = seeded or only an own test failed; pass = own XML tests and teacher check pass and no wrong answer (0 or 1) scores full marks without an XML test that expects it (state fail-overmark); pass_by_evidence says what the XML tests of the passing questions are evidence of',
  'counts':{'questions':len(req),'build':built,'run':ran,'pass':c['pass'],'fail_test':c['fail-test'],'fail_run':c['fail-run'],'fail_overmark_answertest':c['fail-overmark-answertest'],'pass_question_overmark':len(question_overmarks)},
  'pass_by_evidence':dict(evidence),
  'question_overmark_reasons':dict(reasons),'engine_overmark_by_oracle':dict(oracles),'question_overmark_by_oracle':dict(question_oracles),
  'unblocked_by_any_gap':{g:dict(zip(('blocked','built','ran','passed'),t)) for g,t in anyg.items() if t[1]},
  'unblocked_by_first_gap':{g:{'blocked':t[0],'built':t[1],'ran':t[2],'passed':t[3]} for g,t in table.items() if t[1]}}
if os.environ.get('AFTER_JSON'):json.dump(summary,open(os.environ['AFTER_JSON'],'w'),indent=1)
if os.environ.get('AFTER_QUESTIONS'):
    # One row per question, so that "no question that passed before is lost" can be checked from committed data:
    # [file, question, build, run, pass, first error of a failing question, evidence kind of a question that ran (the 7th field is new: readers of the first six are unchanged), the over-mark class ('question': as authored, 'engine-possible': stop; empty: none) and the stock-STACK status].
    rows=[]
    for k in sorted(req):
        st=state(k);r=dyn.get(k,{})
        err=(req[k].get('compile_error') if st=='no-build' else (r.get('error') or ''))
        rows.append([k[0],k[1],st!='no-build',st in('pass','fail-test','fail-overmark-answertest'),st=='pass',(err or '')[:160],r.get('evidence') or '',
            'engine-possible' if st=='fail-overmark-answertest' else 'question' if r.get('overmarkAsAuthored') else '',oracle_status(k)])
    json.dump(rows,open(os.environ['AFTER_QUESTIONS'],'w'),ensure_ascii=False)
base=set()
for f in sys.argv[3:]:
    for l in open(f):
        r=json.loads(l)
        if r.get('ok'):base.add(tuple(r['key']))
lost=[k for k in base if state(k)!='pass']
print('passed in baseline, not now:',len(lost))
for k in lost:print(' ',k,(dyn.get(k,{}).get('error') or req.get(k,{}).get('compile_error') or '')[:300])
