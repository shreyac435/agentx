"""Offline policy simulator: record, per word, whether the safe set is a single product and
the gate features, then score any commit policy exactly as evaluate.py would."""
import json, sys
from evaluate import Tools, W_CORRECT, W_EARLY, P_WRONG
from parser import parse
import agent as A
from gate import features

class Recorder:
    threshold = 2.0
    def confidence(self, r, words, run=1): return 0.0

def record(path='dev.jsonl'):
    reqs = [json.loads(l) for l in open(path) if l.strip()]
    tools = Tools(); ag = A.Agent(tools, gate=Recorder())
    rows = []
    for q in reqs:
        ag.start(q['id']); steps = []
        for t, w in enumerate(q['words'], 1):
            ag.observe(w)
            r = parse(ag.words)
            safe = ag._safe_set(ag._settled(r), r)
            pid = safe[0]['product_id'] if safe is not None and len(safe) == 1 and not r.hold else None
            steps.append((t, pid, features(r, ag.words)))
        final = ag.finish()
        rows.append(dict(id=q['id'], tags=q['tags'], n=len(q['words']), target=q['target'], final=final, steps=steps))
    return rows

def score(rows, policy):
    tot = 0; wrong = 0; early = 0
    for x in rows:
        commits = []; cur = None
        for t, pid, f in x['steps']:
            if pid and pid != cur and policy(f):
                cur = pid; commits.append((t, pid))
        correct = x['final'] == x['target']
        w = sum(c != x['target'] for _, c in commits)
        fr = next((t for t, c in commits if c == x['target']), None)
        e = x['n'] - fr if correct and not w and fr else 0
        tot += (W_CORRECT + W_EARLY * e / x['n'] if correct else 0) - P_WRONG * w
        wrong += w; early += e / x['n']
    n = len(rows)
    return 100 * tot / n, wrong, early / n
