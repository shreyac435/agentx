"""Commit gate: how likely is the shopper to correct something they have already said?

A single-product safe set can only be wrong if a correction is still coming. Corrections
follow a pause: "...size 8 UK. sorry, I meant 9". So the gate looks at the state of the
request since the last value the shopper gave:

    pause   none / comma / full stop after the last value
    since   words since the last value (0, 1, 2, 3+)
    end     closing chatter has started ("for my dad", "thanks", "chahiye")
    fixed   a correction has already been made (requests carry at most one)

fit_gate.py counts, on dev.jsonl, how often a correction marker followed each state, and
writes gate_table.json. Hazard = smoothed rate; confidence = 1 - hazard; commit when
confidence >= threshold (chosen by cross-validation in fit_gate.py).
"""
import json
import os
from pathlib import Path

from parser import tokenise

# words that announce another slot is coming ("only Pacevo", "up to 1500", "size 9", "in blue")
SLOT_CUES = {"in", "by", "from", "only", "up", "to", "size", "uk", "waist", "under", "below",
             "within", "budget", "max", "less", "not", "more", "than", "and", "also", "brand",
             "colour", "color", "for", "of", "rs", "rs.", "₹", "eu", "us", "number", "make", "it's",
             "sure", "oh", "aur", "upto", "around", "price", "the", "a", "an", "se", "ke", "ka"}

TABLE = Path(__file__).with_name("gate_table.json")
PRIOR = (1.0, 9.0)        # Beta prior on hazard: mean 10%, worth 10 observations


def features(r, words):
    toks = tokenise(words)
    n = len(toks)
    last_val = r.last_value_end
    pause = "none"
    if last_val >= 0:
        for t in toks[last_val:]:
            if t.raw.rstrip().endswith((".", "!", "?")) and not t.w.replace(".", "").isdigit():
                pause = "stop"
                break
            if t.stop and pause == "none":
                pause = "comma"
    fixed = any(any(p > m for p, _, _ in r.events) for m in r.markers)
    cue = n - 1 > last_val and toks[-1].w in SLOT_CUES
    return dict(pause=pause, since=min(n - 1 - last_val, 3), end=r.end_seen is not None,
                fixed=fixed, cue=cue, t=n)


def state(f):
    if f["fixed"]:
        return "fixed"
    if f["end"]:
        return "end"
    if f["cue"]:
        return f"{f['pause']}/cue"
    return f"{f['pause']}/{f['since']}"


class CommitGate:
    def __init__(self, table=None, threshold=None):
        if table is None and TABLE.exists():
            saved = json.loads(TABLE.read_text())
            table, threshold = saved["counts"], threshold if threshold is not None else saved["threshold"]
        self.counts = table or {}
        self.threshold = 0.97 if threshold is None else threshold
        if os.environ.get("AGENTX_THRESHOLD"):
            self.threshold = float(os.environ["AGENTX_THRESHOLD"])

    def hazard(self, f):
        seen, later = self.counts.get(state(f), (0, 0))
        a, b = PRIOR
        return (later + a) / (seen + a + b)

    def confidence(self, r, words, run=1):
        return 1.0 - self.hazard(features(r, words))


CONFORMAL = Path(__file__).with_name("gate_conformal.json")
M_BACKOFF = 8.0


class ConformalGate:
    """Fine hazard model (gate state + how long the single product has held + whether the last
    value was a number), shape fitted on 8,000 synthetic requests, threshold q calibrated
    conformally on dev.jsonl so that P(a request gets a wrong commit) <= alpha for requests
    exchangeable with dev. Written by `python calibrate.py export 0.01`."""

    def __init__(self, path=CONFORMAL):
        d = json.loads(Path(path).read_text())
        self.alpha, self.q = d["alpha"], d["q"]
        self.coarse, self.fine = d["coarse"], d["fine"]
        self.threshold = self.q + 1e-12          # agent commits when confidence >= threshold
        if os.environ.get("AGENTX_THRESHOLD"):
            self.threshold = float(os.environ["AGENTX_THRESHOLD"])

    def confidence(self, r, words, run=1):
        f = features(r, words)
        ev = max(r.events, key=lambda e: e[0]) if r.events else None
        last = "num" if ev and ev[1] in ("size", "max_price") else ("word" if ev else "none")
        s, b = self.coarse.get(state(f), (0, 0))
        a0, b0 = PRIOR
        p = (b + a0) / (s + a0 + b0)
        s2, b2 = self.fine.get(f"{state(f)}|{min(run - 1, 2)}|{last}", (0, 0))
        return 1.0 - (b2 + M_BACKOFF * p) / (s2 + M_BACKOFF)


def default_gate():
    return ConformalGate() if CONFORMAL.exists() else CommitGate()
