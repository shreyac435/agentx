"""Incremental parser: words so far -> what the shopper has asked for, and what is still open.

The parser re-reads the whole prefix on every word (requests are short, so this is
microseconds) and returns a Reading:

- slots      last value said for each of category, colour, size, brand, max_price
               (last mention wins, which is what makes "black, no wait, white" work)
- exclude    values the shopper ruled out ("not black")
- open       slots whose value may still change because the prefix ends mid-phrase
               ("under four..." -> price open; "extra..." -> size open; "running..." -> category open)
- hold       True when the prefix ends on a correction marker ("no wait", "I mean", "nahi"):
               the next value will overwrite something, we don't know what yet
- markers    word positions of correction markers seen so far
- end_seen   word position where closing chatter began ("for my dad", "thanks"), or None
"""
import re
from dataclasses import dataclass, field

from lexicon import (BARE_LETTERS, CATALOGUE_VALUES, CORRECTION_MARKERS, CURRENCY, END_SIGNALS,
                     EN_SCALES, EN_TENS, EN_UNITS, HI_FRACTION, HI_MODIFIER, HI_NUMS, HI_SCALES,
                     MAX_PHRASE, PHRASES, PRICE_CUES_AFTER, PRICE_CUES_BEFORE, SIZE_CUES_AFTER,
                     SIZE_CUES_BEFORE, BRANDS)

SLOTS = ("category", "colour", "size", "brand", "max_price")
NUM_SIZES = {s for s in CATALOGUE_VALUES["size"] if s.isdigit()}
EU_TO_UK = {"39": "6", "40": "6", "41": "7", "42": "8", "43": "9", "44": "10", "45": "11"}

_DIGIT = re.compile(r"^(?:₹|rs\.?|inr)?(\d+(?:,\d{2,3})*(?:\.\d+)?)(k)?(?:/-)?$")


def _phrases(lst):
    return sorted((tuple(p.split()) for p in lst), key=len, reverse=True)


MARKERS = _phrases(CORRECTION_MARKERS)
PRICE_BEFORE = _phrases(PRICE_CUES_BEFORE)
PRICE_AFTER = _phrases(PRICE_CUES_AFTER)
END = _phrases(END_SIGNALS)
STRONG_BEFORE = {tuple(p.split()) for p in PRICE_CUES_BEFORE} - {("for",), ("around",), ("about",),
                                                                  ("till",), ("price",), ("range",)}

# token prefixes of multi-word phrases whose meaning differs from the prefix alone
def _open_prefixes():
    out = {}
    for ph, (slot, val) in PHRASES.items():
        for k in range(1, len(ph)):
            pre = ph[:k]
            alone = PHRASES.get(pre)
            if alone is None or alone[1] != val:
                out.setdefault(pre, set()).add(slot)
    return out


OPEN_PREFIXES = _open_prefixes()
MARKER_PREFIXES = {m[:k] for m in MARKERS for k in range(1, len(m))}


@dataclass
class Token:
    raw: str
    w: str          # normalised
    stop: bool      # raw word ended with punctuation


@dataclass
class Reading:
    slots: dict = field(default_factory=dict)
    exclude: dict = field(default_factory=dict)
    open: set = field(default_factory=set)
    hold: bool = False
    markers: list = field(default_factory=list)
    end_seen: int = None
    events: list = field(default_factory=list)
    unknown: list = field(default_factory=list)
    last_value_end: int = -1   # token index where the last value phrase ended
    provisional: dict = field(default_factory=dict)   # best guess for slots still open


def tokenise(words):
    toks = []
    for raw in words:
        w = raw.lower().strip("\"'()[]")
        stop = bool(re.search(r"[,.!?;:]$", w)) and not re.fullmatch(r"rs\.|no\.", w)
        w = re.sub(r"[,!?;:]+$", "", w)
        if not _DIGIT.match(w):
            w = w.rstrip(".")
        toks.append(Token(raw, w if w not in ("rs.",) else "rs", stop))
    return toks


def _match(toks, i, phrases):
    for ph in phrases:
        if tuple(t.w for t in toks[i:i + len(ph)]) == ph:
            return len(ph)
    return 0


def _digit_value(w):
    m = _DIGIT.match(w)
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    return v * 1000 if m.group(2) else v


def read_number(toks, i, final=False):
    """Return (value, end_index, kind, could_continue) for a number starting at i, or None."""
    n = len(toks)
    w = toks[i].w
    # Hindi: [modifier] base scale | fraction scale | base "number"
    if w in HI_MODIFIER or w in HI_FRACTION or w in HI_NUMS:
        j, mod, base = i, 0.0, None
        if toks[j].w in HI_MODIFIER:
            mod = HI_MODIFIER[toks[j].w]
            j += 1
        if j < n and toks[j].w in HI_FRACTION:
            base, j = HI_FRACTION[toks[j].w], j + 1
        elif j < n and (toks[j].w in HI_NUMS or _digit_value(toks[j].w) is not None):
            base = HI_NUMS.get(toks[j].w) or _digit_value(toks[j].w)
            j += 1
        if base is not None:
            if j < n and toks[j].w in HI_SCALES:
                return (base + mod) * HI_SCALES[toks[j].w], j + 1, "hi", False
            if j < n and toks[j].w in ("number", "no", "no.", "nambar") and not mod:
                return base, j, "hi-size", False
            if j >= n and not final:       # prefix ends inside a possible Hindi number
                return None if w in HI_NUMS and w in ("do", "so", "sat", "che", "tin", "bis", "tis") \
                    else (None, j, "hi", True)
        if w not in EN_UNITS:
            return None
    # digits, possibly followed by a scale word ("2 thousand", "15 hundred")
    dv = _digit_value(w)
    if dv is not None:
        j = i + 1
        if j < n and toks[j].w in EN_SCALES and not toks[i].stop and toks[j].w != "k":
            dv, j = dv * EN_SCALES[toks[j].w], j + 1
        elif j < n and toks[j].w in HI_SCALES and not toks[i].stop:
            dv, j = dv * HI_SCALES[toks[j].w], j + 1
        cont = j >= n and not toks[j - 1].stop
        return dv, j, "digit", cont
    # English number words
    if w in EN_UNITS or w in EN_TENS or (w in ("hundred", "thousand") ):
        total, cur, j = 0, 0, i
        while j < n:
            t = toks[j].w
            if j > i and (_longest_phrase(toks, j) or (0,))[0] > 1:
                break                   # "one thousand | one piece": the phrase owns the word
            if t in EN_UNITS:
                cur += EN_UNITS[t]
            elif t in EN_TENS:
                cur += EN_TENS[t]
            elif t == "hundred":
                cur = (cur or 1) * 100
            elif t in ("thousand", "grand"):
                total += (cur or 1) * 1000
                cur = 0
            elif t == "and" and j + 1 < n and toks[j + 1].w in EN_UNITS | EN_TENS.keys() and total:
                pass
            else:
                break
            j += 1
            if toks[j - 1].stop:
                break
        cont = j >= n and not toks[j - 1].stop
        return total + cur, j, "en", cont
    return None


def _prev_words(toks, i, skip=CURRENCY):
    j = i - 1
    while j >= 0 and toks[j].w in skip:
        j -= 1
    return j


def _price_cue_before(toks, i):
    """A price cue ends right before i (currency words in between are allowed)."""
    j = _prev_words(toks, i)
    for ph in PRICE_BEFORE:
        s = j - len(ph) + 1
        if s >= 0 and tuple(t.w for t in toks[s:j + 1]) == ph:
            return ph
    return None


def parse(words, final=False):
    toks = tokenise(words)
    n = len(toks)
    r = Reading()
    i = 0
    last_numeric = None       # "size" or "max_price": what the last bare number meant
    after_marker = False
    while i < n:
        t = toks[i]
        # correction markers ("no" only when it is clearly a repair: "no,", "no no", "no wait")
        k = _match(toks, i, MARKERS)
        if t.w == "no" and not (t.stop or (i + 1 < n and toks[i + 1].w in ("no", "wait", "change"))):
            k = 0 if (i + 1 < n or final) else k
        if k:
            r.markers.append(i)
            after_marker = True
            i += k
            continue
        # closing chatter
        if r.end_seen is None and _match(toks, i, END):
            ph = toks[i].w
            nxt = toks[i + 1].w if i + 1 < n else None
            if not (ph == "for" and (nxt in ("under", "below") or (nxt and read_number(toks, i + 1)))):
                r.end_seen = i
        # negation: "not black", "no Pacevo", "except white"
        if t.w in ("not", "except", "without", "avoid", "non") and i + 1 < n:
            k = _longest_phrase(toks, i + 1)
            if k and PHRASES[k[1]][0] in ("colour", "brand"):
                slot, val = PHRASES[k[1]]
                r.exclude.setdefault(slot, set()).update(val if isinstance(val, frozenset) else {val})
                i += 1 + k[0]
                continue
        # numbers (a vocabulary phrase wins: "one piece" is a dress, "tees" are t-shirts)
        num = read_number(toks, i, final)
        hit = _longest_phrase(toks, i)
        if num is not None and hit and (hit[0] > 1 or num[2] in ("hi", "hi-size") and num[0] is None
                                        or toks[i].w in HI_NUMS and num[2] != "hi"):
            num = None
        if num is not None:
            val, j, kind, cont = num
            if val is None:            # prefix ends inside a Hindi number
                r.open.add("max_price")
                r.open.add("size")
                i = j
                continue
            slot = _classify(toks, i, j, val, kind, last_numeric, after_marker)
            if cont and kind == "digit" and (slot == "size" or val >= 100 or toks[i].w.endswith("k")):
                cont = False            # "size 7", "1700", "2k" cannot grow into another number
            if cont and not final:
                # the number may still grow ("one thousand" -> "one thousand five hundred")
                if slot in ("max_price", "size"):
                    r.provisional[slot] = int(round(val)) if slot == "max_price" else str(int(val))
                r.open.add(slot or "max_price")
                if slot == "size":
                    r.open.add("size")
                i = j
                continue
            slot = _classify(toks, i, j, val, kind, last_numeric, after_marker)
            if slot in ("max_price", "size"):
                r.last_value_end = max(r.last_value_end, j - 1)
            if slot == "max_price":
                r.events.append((i, "max_price", int(round(val))))
                last_numeric = "max_price"
            elif slot == "size":
                sv = str(int(val))
                prev = toks[i - 1].w if i else ""
                if prev == "eu" or (j < n and toks[j].w == "eu"):
                    sv = EU_TO_UK.get(sv, sv)
                r.events.append((i, "size", sv))
                last_numeric = "size"
            elif slot is None:
                r.unknown.append(i)
            after_marker = False
            i = j
            continue
        # bare S / M / L next to "size"
        if t.w in BARE_LETTERS:
            prev = toks[i - 1].w if i else ""
            nxt = toks[i + 1].w if i + 1 < n else None
            if prev in ("size", "sz") or nxt == "size" or (after_marker and last_numeric == "size"):
                r.events.append((i, "size", BARE_LETTERS[t.w]))
                r.last_value_end = i
                last_numeric = "size"
                after_marker = False
                i += 1
                continue
            if nxt is None and not final:
                r.open.add("size")
        # vocabulary phrases (longest match)
        hit = _longest_phrase(toks, i)
        if hit:
            k, ph = hit
            slot, val = PHRASES[ph]
            if slot == "size" and val in ("S", "M", "L") and i + k < n and toks[i + k].w in ("bag", "backpack"):
                pass
            r.events.append((i, slot, val))
            r.last_value_end = i + k - 1
            if slot == "size":
                last_numeric = "size"
            after_marker = False
            i += k
            continue
        # fuzzy match for two-word brands with a typo ("Kesar Lom", "Kesr Loom")
        if i + 1 < n and (i + 2 < n or final) and not t.stop:
            b = _fuzzy_brand2(t.w + toks[i + 1].w)
            if b:
                r.events.append((i, "brand", b))
                r.last_value_end = i + 1
                after_marker = False
                i += 2
                continue
        # fuzzy brand match (typos), only on complete words
        if (i + 1 < n or final) and len(t.w) >= 5:
            b = _fuzzy_brand(t.w)
            if b:
                r.events.append((i, "brand", b))
                r.last_value_end = i
                after_marker = False
                i += 1
                continue
        i += 1

    for pos, slot, val in sorted(r.events, key=lambda e: e[0]):
        r.slots[slot] = val

    if not final and n:
        last = toks[-1]
        if not last.stop:
            for k in (2, 1):
                suffix = tuple(x.w for x in toks[-k:])
                if len(suffix) == k and suffix in OPEN_PREFIXES:
                    r.open |= OPEN_PREFIXES[suffix]
                if len(suffix) == k and suffix in MARKER_PREFIXES:
                    r.hold = True
            just_sized = any(p == n - 2 and sl == "size" for p, sl, _ in r.events)
            if last.w in ("size", "sz", "uk", "waist", "eu", "us", "number") and not just_sized:
                r.open.add("size")
            if _match(toks, n - 1, PRICE_BEFORE) or last.w in CURRENCY or last.w in (
                    "less", "not", "more", "up", "no", "budget", "max", "under", "below", "within"):
                r.open.add("max_price")
            if last.w in BARE_LETTERS:
                r.open.add("size")
        # a marker right at the end (nothing said after it yet): the next value overwrites a slot
        if r.markers and not any(p > r.markers[-1] for p, _, _ in r.events):
            r.hold = True
    return r


def _longest_phrase(toks, i):
    for k in range(min(MAX_PHRASE, len(toks) - i), 0, -1):
        ph = tuple(t.w for t in toks[i:i + k])
        if ph in PHRASES:
            return k, ph
    return None


def _classify(toks, i, j, val, kind, last_numeric, after_marker):
    n = len(toks)
    # cues do not reach across punctuation: "nau number. one more thing", "rupees, 11 UK"
    prev = toks[i - 1].w if i and not toks[i - 1].stop else ""
    nxt = toks[j].w if j < n and not toks[j - 1].stop else ""
    nxt2 = " ".join(t.w for t in toks[j:j + 2])
    w = toks[i].w
    currency = prev in CURRENCY or w.startswith(("₹", "rs")) or nxt in CURRENCY
    cue_after = bool(nxt) and any(tuple(x.w for x in toks[j:j + len(p)]) == p for p in PRICE_AFTER)
    cue_before = _price_cue_before(toks, i) if prev or (i and toks[i - 1].w in CURRENCY) else None
    if i and toks[i - 1].stop and toks[i - 1].w not in CURRENCY:
        cue_before = None
    size_before = prev in SIZE_CUES_BEFORE or (i >= 2 and prev and not toks[i - 2].stop
                                                and toks[i - 2].w == "size" and prev in ("uk", "eu", "us"))
    size_after = nxt in SIZE_CUES_AFTER
    if kind == "hi-size":
        return "size"
    if size_before or size_after:
        if val <= 50 and not (w.startswith(("₹", "rs")) or kind == "hi" or w.endswith("k")):
            return "size"
    if currency or cue_after or kind == "hi" or w.endswith("k"):
        return "max_price" if val >= 50 else None
    if cue_before:
        if cue_before == ("for",) and val < 100:
            return None
        return "max_price" if val >= 50 else None
    if val >= 100:
        return "max_price"
    if after_marker and last_numeric:
        return last_numeric
    if str(int(val)) in NUM_SIZES and val == int(val):
        return "size"
    return None


def _edit1(a, b):
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diffs = [k for k in range(len(a)) if a[k] != b[k]]
        if len(diffs) == 1:
            return True
        return len(diffs) == 2 and diffs[1] == diffs[0] + 1 and a[diffs[0]] == b[diffs[1]] and a[diffs[1]] == b[diffs[0]]
    if len(a) > len(b):
        a, b = b, a
    for k in range(len(b)):
        if b[:k] + b[k + 1:] == a:
            return True
    return False


_COMMON = {"please", "thanks", "looking", "rather", "change", "size", "brand", "under", "below",
           "within", "budget", "colour", "color", "medium", "large", "small", "should", "would"}


def _fuzzy_brand(w):
    if w in _COMMON:
        return None
    hits = {b for form, b in BRANDS.items() if " " not in form and len(form) >= 5 and _edit1(w, form)}
    return hits.pop() if len(hits) == 1 else None


def _fuzzy_brand2(joined):
    hits = {b for form, b in BRANDS.items() if " " in b and form == b.lower().replace(" ", "")
            and _edit1(joined, form)}
    return hits.pop() if len(hits) == 1 else None


def reading_filters(r):
    """The slots as a flat dict for reporting (ambiguous sets shown as None)."""
    out = {}
    for s in SLOTS:
        v = r.slots.get(s, r.provisional.get(s)) if s not in r.provisional else r.provisional[s]
        out[s] = None if isinstance(v, frozenset) else v
    return out
