"""Demo: watch the agent read a request word by word.

    python demo_trace.py dev-0082                 # a request from dev.jsonl
    python demo_trace.py "black running shoes size nine under four thousand please"
    python demo_trace.py dev-0137 --slow          # pause between words (good for recording)
"""
import json, sys, time
from pathlib import Path
from evaluate import Tools
from agent import Agent

HERE = Path(__file__).parent
args = [a for a in sys.argv[1:] if not a.startswith("--")]
slow = "--slow" in sys.argv
if not args:
    sys.exit(__doc__)

gold = None
if args[0].startswith("dev-"):
    for line in open(HERE / "dev.jsonl"):
        q = json.loads(line)
        if q["id"] == args[0]:
            gold, words = q, q["words"]
    if gold is None:
        sys.exit("no such id")
else:
    words = args[0].split()

B, G, Y, R, D, X = "\033[1m", "\033[92m", "\033[93m", "\033[91m", "\033[2m", "\033[0m"
tools = Tools()
agent = Agent(tools)
agent.start("demo")
print(f"\n{B}Request arrives one word at a time{X}\n")
heard, committed_at = [], None
for i, w in enumerate(words, 1):
    out = agent.observe(w) or {}
    heard.append(w)
    n = agent.trace[-1][1]
    size = "searching" if n is None else f"{n} product{'s' if n != 1 else ''} fit"
    f = {k: v for k, v in (out.get("filters") or {}).items() if v}
    line = f"{i:>2}. {B}{w:<14}{X} {size:<16} conf {out.get('confidence', 0):.2f}  {D}{f}{X}"
    if out.get("commit"):
        committed_at = i
        line += f"\n    {G}{B}>>> COMMIT {out['commit']}  ({len(words) - i} words still to come){X}"
    print(line)
    if slow:
        time.sleep(0.9)
final = agent.finish()
print(f"\n{B}Request finished -> final answer {final}{X}  (searches used: {tools.searches})")
if gold:
    ok = final == gold["target"]
    print(f"{G if ok else R}target {gold['target']}: {'CORRECT' if ok else 'WRONG'}{X}")
if committed_at:
    print(f"{G}Committed {len(words) - committed_at} words before the end.{X}")
