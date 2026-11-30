"""Anticipatory shopping agent for Rezolve x Techfest AgentX, Challenge 1.

Idea: commit when the product is pinned down in every possible future, not when a guess
looks likely.

Each word:
  1. parse the prefix (parser.py): slots said so far, slots still open, repair markers
  2. keep a candidate set fetched with one counted search, filtered locally as words arrive
  3. the *safe set* = candidates consistent with everything already settled, ignoring any
     slot that is still open (mid-number, mid-phrase, right after "no wait")
  4. if the safe set is one product and the commit gate agrees, commit it

A singleton safe set can only turn out wrong if the shopper later corrects something
already said, so the gate is a model of correction risk (see gate.py).
"""
import os

from parser import SLOTS, parse, reading_filters
from gate import default_gate

QUERY_SLOTS = ("category", "brand")     # slots sent to the store; the rest are filtered locally
K = 200                                 # enough to hold any category or brand in one search


def _matches(p, slot, val):
    if val is None:
        return True
    if slot == "max_price":
        return p["price"] <= val
    if slot == "size" and not p["size"]:
        return True                     # caps, bags, watches... have no size
    pv = p[slot].lower()
    if isinstance(val, frozenset):
        return pv in {v.lower() for v in val}
    return pv == str(val).lower()


def filter_products(products, slots, exclude=None):
    out = [p for p in products if all(_matches(p, s, v) for s, v in slots.items())]
    for slot, vals in (exclude or {}).items():
        low = {v.lower() for v in vals}
        out = [p for p in out if p[slot].lower() not in low]
    return out


class Agent:
    def __init__(self, tools, gate=None, backend=None):
        self.tools = tools
        self.gate = gate or default_gate()
        self.backend = backend          # optional Rezolve Labs search (rezolve.py); None = local
        if backend is None and os.environ.get("AGENTX_BACKEND") == "rezolve":
            from rezolve import RezolveSearch
            self.backend = RezolveSearch()

    # --- harness API -------------------------------------------------------------------
    def start(self, request_id):
        self.words = []
        self.cands = None               # products from the last search
        self.query = None               # filters that search used
        self.truncated = False
        self.committed = None
        self.trace = []
        self.run_pid, self.run = None, 0   # how many words the single product has held

    def observe(self, word):
        self.words.append(word)
        r = parse(self.words)
        settled = self._settled(r)
        self._maybe_search(settled)
        out = {"filters": reading_filters(r)}
        safe = self._safe_set(settled, r)
        conf = 0.0
        single = safe[0]["product_id"] if safe is not None and len(safe) == 1 and not r.hold else None
        self.run = self.run + 1 if single and single == self.run_pid else (1 if single else 0)
        self.run_pid = single
        if safe is not None and len(safe) == 1:
            pid = safe[0]["product_id"]
            conf = self.gate.confidence(r, self.words, run=self.run)
            if pid != self.committed and not r.hold and conf >= self.gate.threshold:
                self.committed = pid
                out["commit"] = pid
        out["confidence"] = round(conf, 3)
        self.trace.append((word, len(safe) if safe is not None else None, conf, out.get("commit")))
        return out

    def finish(self):
        r = parse(self.words, final=True)
        slots = {s: v for s, v in r.slots.items() if v is not None}
        self._maybe_search(slots, final=True)
        if not self.cands:
            return self.committed
        hits = filter_products(self.cands, slots, r.exclude)
        if len(hits) == 1:
            return hits[0]["product_id"]
        if not hits:                    # something misread: relax the least reliable slots first
            for drop in ("max_price", "size", "colour", "brand"):
                slots.pop(drop, None)
                hits = filter_products(self.cands, slots, r.exclude)
                if hits:
                    break
        if not hits:
            return self.committed
        return self._rank(hits)[0]["product_id"]

    # --- internals ---------------------------------------------------------------------
    @staticmethod
    def _settled(r):
        """Slots whose value can no longer change unless the shopper corrects themselves."""
        if r.hold:
            return {}
        return {s: v for s, v in r.slots.items() if s not in r.open and v is not None}

    def _query_for(self, slots):
        q = {s: slots[s] for s in QUERY_SLOTS if isinstance(slots.get(s), str)}
        if "category" not in q and not ("brand" in q and isinstance(slots.get("colour"), str)):
            return None                 # not enough to make a useful first search yet
        return q

    def _maybe_search(self, slots, final=False):
        q = self._query_for(slots)
        if q is None:
            if final and self.cands is None:
                q = {s: slots[s] for s in QUERY_SLOTS if isinstance(slots.get(s), str)}
            else:
                return
        if self.cands is not None:
            stale = any(slots.get(s) != v for s, v in self.query.items() if s in slots) or \
                    any(isinstance(slots.get(s), str) and slots[s] != v for s, v in self.query.items())
            narrower = self.truncated and len(q) > len(self.query)
            if not stale and not narrower:
                return
        self.query = q
        self.cands = self._search(q)
        self.truncated = len(self.cands) >= K or getattr(self.backend, "has_more", False)

    def _search(self, q):
        if self.backend is not None:
            res = self.backend.search(q, k=K)     # Rezolve Labs semantic product search
            self.tools.record_search()
            return res
        return self.tools.search("", q, k=K)

    def _safe_set(self, settled, r):
        if self.cands is None or self.truncated:
            return None
        if any(isinstance(settled.get(s), str) and settled[s] != v for s, v in self.query.items()):
            return None                 # candidates are for an older reading
        return filter_products(self.cands, settled, r.exclude)

    def _rank(self, hits):
        import re
        q = set(re.findall(r"[a-z0-9]+", " ".join(self.words).lower()))
        def score(p):
            words = set(re.findall(r"[a-z0-9]+", " ".join(str(p[k]) for k in
                        ("title", "brand", "category", "colour", "size", "description")).lower()))
            return (-len(q & words), p["price"])
        return sorted(hits, key=score)
