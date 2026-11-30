"""Which wrong singleton commits survive at high confidence? Groups them by cause."""
import sys
from collections import Counter

import calibrate as C

reqs = C.load(sys.argv[1] if len(sys.argv) > 1 else "syn/test.jsonl")
by_id = {q["id"]: q for q in reqs}
rows = C.record(reqs)
fit = C.record(C.load("syn/fit.jsonl"))
model = C.Model(fit, fine=True)

bad = []
for x in rows:
    worst = None
    for t, pid, f in x["steps"]:
        if pid and pid != x["target"]:
            c = model.conf(f)
            if worst is None or c > worst[0]:
                worst = (c, t, pid, f)
    if worst:
        bad.append((worst[0], x, worst))
bad.sort(key=lambda b: -b[0])

kinds = Counter()
for c, x, (conf, t, pid, f) in bad:
    q = by_id[x["id"]]
    words = q["words"]
    tags = tuple(q["tags"])
    kinds[(tags, C.state(f))] += 1
print("wrong-singleton requests:", len(bad), "of", len(rows))
print("\nby (tags, gate state):")
for k, v in kinds.most_common(12):
    print(f"  {v:4}  {k}")
print("\nhighest-confidence wrong commits:")
for c, x, (conf, t, pid, f) in bad[:int(sys.argv[2]) if len(sys.argv) > 2 else 25]:
    q = by_id[x["id"]]
    shown = " ".join(q["words"][:t]) + "  ||  " + " ".join(q["words"][t:])
    print(f"conf {conf:.4f} step {t}/{x['n']} tags {q['tags']}\n   {shown}")
