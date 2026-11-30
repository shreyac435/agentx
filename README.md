# AgentX Challenge 1: Anticipatory Commerce

**Commit when the product is pinned down in every possible future, not when a guess looks likely.**

Python 3.9+, standard library only. Drop-in for the starter kit's `evaluate.py`.

```
python evaluate.py --agent agent.py                       # dev set
python evaluate.py --agent agent.py --data stress.jsonl   # unseen-wording stress set
python check_parser.py                                    # parser vs gold filters
python calibrate.py export 0.01                            # refit the gate, calibrate on dev
python calibrate.py                                       # full calibration table

```

## Results

| | Baseline | dev (300) | stress (300, unseen wording) | syn/test (4,000, unseen wording) |
|---|---|---|---|---|
| Score | 20.0 | **45.3** | **45.7** | **45.1** |
| Accuracy | 0.527 | **1.000** | **1.000** | **1.000** |
| Wrong commits | 0 | **0** | 1 | 17 (4.3 per 1,000) |
| Earliness | 0% | 8.9% (best possible 16.3%) | 10.2% | 9.3% |
| Searches / request | 1.53 | 1.02 | 1.05 | 1.05 |

Latency 0.25 ms/word, zero LLM calls. The parser reads all 12,600 requests (dev, stress,
syn/fit, syn/cal, syn/test) with zero filter errors. The score ceiling on dev is about 49.8
(40 for accuracy + 60 x 16.3% best-possible earliness).

## How it works

```
word ──► parser ──► reading: slots said, slots still open, repair markers, closing chatter
                       │
                       ├─► one counted search (category/brand) ──► candidate set, cached
                       │
                       ▼
            safe set = candidates consistent with every *settled* slot
                       │      (open slots dropped: "under four…", "extra…", right after "no wait")
                       ▼
       |safe set| = 1 ?  ──►  commit gate: P(correction still coming) ≤ 1 − threshold ?  ──► commit
```

1. **Parser (`parser.py`, `lexicon.py`).** Catalogue-derived vocabulary plus synonyms
   (runners, floaters, joggers, lowers, one piece…), number words in English and Hindi
   (forty five hundred, 0.8k, saadhe teen hazaar, pandrah sau, das number), Hindi colours
   (kaala, gulabi, bhura), and typo-tolerant brands. **Last mention wins** per slot, so
   "black, no wait, white", "Horavo, matlab Tikkra" and "make that XL" need no special case.
   The parser also says which slots are still *open*: a number that could still grow, a
   phrase that could still change meaning ("denim…" → jacket?), a repair marker with
   nothing after it yet.
2. **Safe set, not a guess.** A constraint is used only once it can no longer change. If
   the safe set is a single product, every future of the request leads to that product,
   unless the shopper corrects something. Late constraints can't break it: the target
   satisfies every filter, so a filter added later can only confirm it (0 wrong commits on
   late-constraint requests).
3. **Commit gate (`gate.py`): a pause model of corrections, conformally calibrated.**
   People repair after a pause: "…size 8 UK. sorry, I meant 9". The gate's state is:
   punctuation since the last value (none / comma / full stop), words since then, whether
   the next slot is being announced ("only…", "up to…"), whether closing chatter has started,
   whether a correction has already happened, how many words the single product has held,
   and whether the last value was a number. Coarse risk from dev:

   | state | correction risk |
   |---|---|
   | full stop after last value | 13–44% |
   | comma, no new slot yet | 7–25% |
   | value just spoken | 4% |
   | quiet words after value | 1–2% |
   | closing chatter / correction already made | <1% |

   **Calibration (`calibrate.py`).** The hazard model's *shape* is fitted on 8,000 synthetic
   requests (`syn/fit`, `syn/cal`, from `gen_stress.py`), which contain 12x more corrections
   than dev. The commit *threshold* is set by split-conformal risk control on the 300 dev
   requests, with request-level loss (1 if the request ever commits wrong). Prefixes of one
   request are correlated, so the loss is per request, not per prefix. Under exchangeability
   with dev, **P(a request gets a wrong commit) <= 1%**. Observed: 0/300 on dev (also 0 with
   each request held out from calibration), 4.3 per 1,000 on syn/test.

   Why calibrate on dev and not on the synthetic sets: a threshold calibrated on synthetic
   data guarantees risk on *our generator's* distribution. Its aggressive settings score 49.0
   on syn/test but fall to 42.6 on dev with 21 wrong commits. Dev is the data exchangeable
   with the hidden set.

4. **Cheap by design.** One search per request (the category's or brand's products, filtered
   locally as words arrive). A new search runs only when a correction changes a slot that
   search used. Zero LLM calls; about 0.3 ms per word on a laptop CPU.

## The earliness dial

`python calibrate.py export <alpha>` rewrites `gate_conformal.json` for a different risk level;
`AGENTX_THRESHOLD` overrides the threshold directly. `python calibrate.py` prints the full
table (coarse vs fine model, alpha from 5% to 0.1%, scores on syn/test, dev and stress).
Reaching 15%+ earliness costs about 1.7–2.5% of requests getting a wrong commit, which scores
higher on synthetic data and lower on dev.

## Rezolve Labs

`rezolve.py` uploads `catalogue.csv` to a managed knowledge base and implements Rezolve
semantic product search as a drop-in search backend (`AGENTX_BACKEND=rezolve`), with every
call counted through `tools.record_search()`. The code path is tested with a mock backend;
**run `python rezolve.py setup` with the team key to verify it against the live API.**

## Files

| file | role |
|---|---|
| `agent.py` | the `Agent` class (harness API) |
| `parser.py`, `lexicon.py` | incremental request parser and vocabulary |
| `gate.py`, `gate_conformal.json` | commit gate (conformal, default) and its fitted model |
| `calibrate.py`, `diagnose.py` | model fitting + conformal calibration; wrong-commit diagnosis |
| `syn/` | 3 x 4,000 synthetic requests (gen_stress.py seeds 101, 202, 303) |
| `fit_gate.py`, `gate_table.json`, `sim.py` | first gate version (coarse table, 5-fold CV) and simulator |
| `gen_stress.py`, `stress.jsonl` | stress-set generator with wording not in dev |
| `rezolve.py` | Rezolve Labs knowledge base + semantic search backend |
| `results/` | `--log` outputs and summaries on dev and stress |
| `evaluate.py`, `search.py`, `catalogue.csv`, `dev.jsonl`, `KIT_README.md` | starter kit, unchanged |

## Known limits

- The 1% guarantee holds only as far as the hidden set is exchangeable with dev. With n = 300,
  1/301 is the smallest risk level that can be certified; anything tighter means never committing.
- Rare patterns (two corrections in one request) are unseen in dev and in the synthetic sets.
- Words the parser has never seen don't cause wrong commits on their own (an unknown word
  only leaves the safe set larger), but an unseen *value* word inside a correction would be
  missed. That is the case for a semantic-search fallback at `finish()`.
