import json, sys
from parser import parse, reading_filters, SLOTS
reqs=[json.loads(l) for l in open(sys.argv[1] if len(sys.argv)>1 else 'dev.jsonl')]
bad=0
for r in reqs:
    p=parse(r['words'],final=True)
    got=reading_filters(p); gold=r['filters']
    diff={k:(got.get(k),gold.get(k)) for k in SLOTS if str(got.get(k)).lower()!=str(gold.get(k)).lower()}
    if diff:
        bad+=1; print(r['id'],r['tags'],r['text'],diff)
print('requests with filter errors:',bad,'/',len(reqs))
