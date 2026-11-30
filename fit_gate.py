"""Fit the correction-hazard table on dev.jsonl and pick the commit threshold.

    python fit_gate.py            # writes gate_table.json, prints cross-validated scores
"""
import json, random
from collections import defaultdict
import sim
from gate import CommitGate, state, features
from parser import parse

THRESHOLDS = [0.80, 0.85, 0.88, 0.90, 0.92, 0.94, 0.95, 0.96, 0.97, 0.98, 0.99]


def count(rows, words_by_id):
    """state -> [singleton steps seen, steps followed later by a correction marker]"""
    c = defaultdict(lambda: [0, 0])
    for x in rows:
        markers = parse(words_by_id[x["id"]], final=True).markers
        for t, pid, f in x["steps"]:
            if pid:
                s = state(f)
                c[s][0] += 1
                c[s][1] += any(m >= t for m in markers)
    return dict(c)


def policy(gate):
    return lambda f: 1 - gate.hazard(f) >= gate.threshold


SHIFT_PENALTY = 1.0   # tune as if each wrong commit cost double: the hidden set has new wording


def best_threshold(rows, counts):
    def objective(th):
        s, wrong, _ = sim.score(rows, policy(CommitGate(counts, th)))
        return s - 100 * SHIFT_PENALTY * wrong / len(rows)
    return max(reversed(THRESHOLDS), key=objective)   # ties go to the safer threshold


def main():
    reqs = [json.loads(l) for l in open("dev.jsonl")]
    words = {q["id"]: q["words"] for q in reqs}
    rows = sim.record()

    # 5-fold cross-validation: fit the table and threshold on 4/5, score the held-out 1/5
    random.seed(0)
    idx = list(range(len(rows))); random.shuffle(idx)
    folds = [idx[k::5] for k in range(5)]
    cv_score, cv_wrong, cv_early = 0, 0, 0
    for k in range(5):
        test = [rows[i] for i in folds[k]]
        train = [rows[i] for j in range(5) if j != k for i in folds[j]]
        c = count(train, words); th = best_threshold(train, c)
        s, w, e = sim.score(test, policy(CommitGate(c, th)))
        cv_score += s * len(test); cv_wrong += w; cv_early += e * len(test)
        print(f"fold {k}: threshold {th:.2f}  held-out score {s:5.1f}  wrong {w}")
    n = len(rows)
    print(f"cross-validated: score {cv_score / n:.1f}, wrong commits {cv_wrong}, earliness {cv_early / n:.1%}")

    c = count(rows, words); th = best_threshold(rows, c)
    s, w, e = sim.score(rows, policy(CommitGate(c, th)))
    print(f"full dev fit: threshold {th:.2f}, score {s:.1f}, wrong {w}, earliness {e:.1%}")
    print("hazard table:")
    g = CommitGate(c, th)
    for st, (seen, later) in sorted(c.items()):
        a, b = 1.0, 9.0
        print(f"  {st:10} seen {seen:4}  corrected later {later:3}  hazard {(later + a) / (seen + a + b):.3f}")
    json.dump({"counts": c, "threshold": th}, open("gate_table.json", "w"), indent=1)


if __name__ == "__main__":
    main()
