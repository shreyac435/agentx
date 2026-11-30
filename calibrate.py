"""Step 1-3: large synthetic sets, finer hazard model, request-level (conformal) commit threshold.

    python calibrate.py                 # fit on syn/fit, calibrate on syn/cal, test on syn/test + dev + stress

A commit is wrong iff the singleton safe set is not the target. A request has a wrong commit
at threshold th iff some step has pid != target and confidence >= th. So per request
m_i = max confidence over its wrong-pid steps, and loss(th) = 1[m_i >= th] is monotone in th.
Choosing th just above the ceil((n+1)(1-alpha))-th smallest m_i bounds P(request has a wrong
commit) <= alpha for any exchangeable new request (split-conformal / risk control).
"""
import json
import math
import sys
from collections import defaultdict

from evaluate import Tools, W_CORRECT, W_EARLY, P_WRONG
from parser import parse
import agent as A
from gate import features, state

PRIOR_COARSE = (1.0, 9.0)
M_BACKOFF = 8.0


class Rec:
    threshold = 2.0

    def confidence(self, r, words, run=1):
        return 0.0


def load(path):
    with open(path, encoding="utf-8-sig") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def fine_key(f):
    return (state(f), f["persist"], f["last"])


def record(reqs):
    tools = Tools()
    ag = A.Agent(tools, gate=Rec())
    rows = []
    for q in reqs:
        ag.start(q["id"])
        steps, run_pid, run = [], None, 0
        for t, w in enumerate(q["words"], 1):
            ag.observe(w)
            r = parse(ag.words)
            safe = ag._safe_set(ag._settled(r), r)
            pid = safe[0]["product_id"] if safe is not None and len(safe) == 1 and not r.hold else None
            if pid and pid == run_pid:
                run += 1
            elif pid:
                run_pid, run = pid, 1
            else:
                run_pid, run = None, 0
            f = features(r, ag.words)
            ev = max(r.events, key=lambda e: e[0]) if r.events else None
            last = "num" if ev and ev[1] in ("size", "max_price") else ("word" if ev else "none")
            f.update(persist=min(run - 1, 2) if pid else 0, last=last)
            steps.append((t, pid, f))
        rows.append(dict(id=q["id"], tags=q.get("tags", []), n=len(q["words"]), target=q["target"],
                         final=ag.finish(), steps=steps))
    return rows


class Model:
    """p(wrong | state). Fine states back off to the coarse (existing gate) state."""

    def __init__(self, rows, fine=True):
        self.fine = fine
        self.c = defaultdict(lambda: [0, 0])
        self.k = defaultdict(lambda: [0, 0])
        for x in rows:
            for t, pid, f in x["steps"]:
                if pid:
                    bad = pid != x["target"]
                    for tab, key in ((self.c, state(f)), (self.k, fine_key(f))):
                        tab[key][0] += 1
                        tab[key][1] += bad

    def p_wrong(self, f):
        s, b = self.c.get(state(f), (0, 0))
        a0, b0 = PRIOR_COARSE
        p = (b + a0) / (s + a0 + b0)
        if not self.fine:
            return p
        s2, b2 = self.k.get(fine_key(f), (0, 0))
        return (b2 + M_BACKOFF * p) / (s2 + M_BACKOFF)

    def conf(self, f):
        return 1.0 - self.p_wrong(f)


def ceilings(rows, model):
    """m_i per request: max confidence over its wrong-pid steps (-1 if none)."""
    out = []
    for x in rows:
        m = -1.0
        for t, pid, f in x["steps"]:
            if pid and pid != x["target"]:
                m = max(m, model.conf(f))
        out.append(m)
    return out


def conformal_threshold(ms, alpha):
    n = len(ms)
    k = math.ceil((n + 1) * (1 - alpha))
    if k > n:
        return 1.0 + 1e-9            # not enough calibration data: never commit
    return sorted(ms)[k - 1]         # commit iff conf > this


def score(rows, model, q):
    tot = wrong = early = reqs_wrong = 0
    for x in rows:
        commits, cur = [], None
        for t, pid, f in x["steps"]:
            if pid and pid != cur and model.conf(f) > q:
                cur = pid
                commits.append((t, pid))
        correct = x["final"] == x["target"]
        w = sum(c != x["target"] for _, c in commits)
        fr = next((t for t, c in commits if c == x["target"]), None)
        e = x["n"] - fr if correct and not w and fr else 0
        tot += (W_CORRECT + W_EARLY * e / x["n"] if correct else 0) - P_WRONG * w
        wrong += w
        reqs_wrong += bool(w)
        early += e / x["n"]
    n = len(rows)
    return dict(score=100 * tot / n, wrong=wrong, req_wrong=reqs_wrong, early=early / n, n=n)


def cp_upper(k, n, conf=0.95):
    """Clopper-Pearson upper bound on a binomial rate (bisection, no scipy)."""
    if k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    a = 1 - conf
    def cdf(p):
        return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))
    for _ in range(60):
        mid = (lo + hi) / 2
        if cdf(mid) > a:
            lo = mid
        else:
            hi = mid
    return hi


def main():
    sets = {"fit": "syn/fit.jsonl", "cal": "syn/cal.jsonl", "test": "syn/test.jsonl",
            "dev": "dev.jsonl", "stress": "stress.jsonl"}
    rec = {}
    for k, p in sets.items():
        rec[k] = record(load(p))
        print(f"recorded {k}: {len(rec[k])} requests", file=sys.stderr)

    # ungated ceiling: commit the first correct singleton, whatever the risk
    for k in ("test", "dev"):
        e = sum(max((x["n"] - next((t for t, p, f in x["steps"] if p == x["target"]), x["n"])) / x["n"], 0)
                for x in rec[k]) / len(rec[k])
        print(f"{k}: ungated first-correct-singleton earliness {e:.1%}")

    alphas = [0.05, 0.02, 0.01, 0.005, 0.002, 0.001]
    for fine in (False, True):
        model = Model(rec["fit"], fine=fine)
        ms = ceilings(rec["cal"], model)
        print(f"\n=== {'fine' if fine else 'coarse'} hazard model  (cal n={len(ms)})")
        print("alpha   q        | test: score  wrong-req  CP95-upper  earliness | dev: score wrong earl | stress: score wrong earl")
        for a in alphas:
            q = conformal_threshold(ms, a)
            t = score(rec["test"], model, q)
            d = score(rec["dev"], model, q)
            s = score(rec["stress"], model, q)
            ub = cp_upper(t["req_wrong"], t["n"])
            print(f"{a:<7} {q:.5f}  | {t['score']:5.1f}  {t['req_wrong']:4}/{t['n']}   {ub:.4f}      {t['early']:6.1%}"
                  f"  | {d['score']:5.1f} {d['req_wrong']:3} {d['early']:6.1%}"
                  f" | {s['score']:5.1f} {s['req_wrong']:3} {s['early']:6.1%}")




def export(alpha=0.01, path="gate_conformal.json"):
    """Fit the fine hazard model on syn/fit + syn/cal, calibrate the threshold on dev, write the gate.

    Synthetic data gives the model its shape (12x more corrections to learn from); the threshold is
    calibrated on dev because dev, not our generator, is exchangeable with the hidden set.
    """
    fit = record(load("syn/fit.jsonl")) + record(load("syn/cal.jsonl"))
    dev = record(load("dev.jsonl"))
    model = Model(fit, fine=True)
    q = conformal_threshold(ceilings(dev, model), alpha)
    out = {"alpha": alpha, "q": q, "calibrated_on": "dev.jsonl (n=%d)" % len(dev),
           "coarse": {k: v for k, v in model.c.items()},
           "fine": {"|".join(map(str, k)): v for k, v in model.k.items()}}
    with open(path, "w") as fh:
        json.dump(out, fh, indent=1)
    s = score(dev, model, q)
    print(f"wrote {path}: alpha {alpha}, q {q:.4f}; dev score {s['score']:.1f}, "
          f"wrong {s['req_wrong']}, earliness {s['early']:.1%}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "export":
        export(float(sys.argv[2]) if len(sys.argv) > 2 else 0.01)
    else:
        main()
