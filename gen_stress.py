"""Generate a stress set with wording that is NOT in dev.jsonl, to test generalisation.

    python gen_stress.py 300 7 > stress.jsonl      # n requests, random seed
    python evaluate.py --agent agent.py --data stress.jsonl

Gold filters and target come from the catalogue: a product is drawn, then enough of its
attributes are mentioned to make it the only match. Wording is drawn from phrasings a real
shopper might use (new openers, fillers, price and size forms, Hindi, typos, repair phrases).
"""
import csv, json, random, sys

N = int(sys.argv[1]) if len(sys.argv) > 1 else 300
random.seed(int(sys.argv[2]) if len(sys.argv) > 2 else 7)
CAT = list(csv.DictReader(open("catalogue.csv", encoding="utf-8")))
for p in CAT:
    p["price"] = int(p["price"])

OPENERS = ["", "", "hello,", "pls show", "I am searching for", "could you show me", "want to buy",
           "looking to buy", "find me", "need", "any", "kuch dikhao", "mujhe chahiye", "yo, got any",
           "I'd love some", "show some", "do u have", "searching for"]
FILLERS = ["", "", "", "for my sister", "for diwali", "for a trip", "pls", "asap", "if in stock",
           "thx", "for college", "for my wife", "ok?", "for daily use", "jaldi"]
CATS = {
    "running shoes": ["running shoes", "runners", "jogging shoes", "running sneakers", "sports shoes"],
    "sneakers": ["sneakers", "casual shoes", "casual sneakers", "lifestyle sneakers"],
    "sandals": ["sandals", "slides", "floaters", "flip flops", "sliders"],
    "t-shirts": ["t-shirt", "tee", "tshirt", "t shirt", "tees"],
    "shirts": ["shirt", "casual shirt", "formal shirt"],
    "hoodies": ["hoodie", "hooded sweatshirt", "sweatshirt"],
    "track pants": ["track pants", "joggers", "trackpants", "sweatpants", "lowers"],
    "jeans": ["jeans", "denims", "pair of jeans", "denim"],
    "jackets": ["jacket", "bomber jacket", "windcheater"],
    "dresses": ["dress", "frock", "one piece"],
    "kurtas": ["kurta", "kurti"],
    "backpacks": ["backpack", "rucksack", "bag pack", "laptop bag", "school bag"],
    "caps": ["cap", "baseball cap"],
    "headphones": ["headphones", "headset", "earphones", "wireless headphones"],
    "watches": ["watch", "wrist watch", "wristwatch"],
    "wallets": ["wallet", "purse"],
}
COLS = {"black": ["black", "kaala"], "white": ["white", "safed"], "navy": ["navy", "navy blue"],
        "blue": ["blue", "neela", "sky blue"], "grey": ["grey", "gray", "charcoal"],
        "olive": ["olive", "olive green"], "red": ["red", "laal"], "maroon": ["maroon", "burgundy"],
        "green": ["green", "hara"], "beige": ["beige", "cream"], "brown": ["brown", "coffee"],
        "yellow": ["yellow", "mustard"], "pink": ["pink", "gulabi"], "tan": ["tan", "camel"],
        "gold": ["gold", "golden"], "silver": ["silver"]}
NUMW = {6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven"}
HIN = {6: "chhe", 7: "saat", 8: "aath", 9: "nau", 10: "das", 11: "gyarah"}
LETTER = {"XS": ["XS", "extra small"], "S": ["S size", "size S", "small"], "M": ["M size", "medium", "size M"],
          "L": ["L size", "large", "size L"], "XL": ["XL", "extra large", "size XL"],
          "XXL": ["XXL", "2XL", "double XL"]}
PRICE_WORDS = {500: "five hundred", 700: "seven hundred", 800: "eight hundred", 900: "nine hundred",
               1000: "one thousand", 1200: "twelve hundred", 1500: "fifteen hundred", 2000: "two thousand",
               2500: "twenty five hundred", 3000: "three thousand", 3500: "thirty five hundred",
               4000: "four thousand", 5000: "five thousand", 6000: "six thousand", 7000: "seven thousand",
               8000: "eight thousand", 10000: "ten thousand"}
HIN_PRICE = {500: "paanch sau", 1000: "ek hazaar", 1500: "dedh hazaar", 2000: "do hazaar",
             2500: "dhai hazaar", 3000: "teen hazaar", 3500: "saadhe teen hazaar", 5000: "paanch hazaar"}
REPAIRS = ["no wait,", "sorry,", "actually,", "I mean", "oh wait,", "scratch that,", "my bad,",
           "hold on,", "nahi nahi,", "matlab", "err I mean", "no sorry,", "correction,"]
LATE = ["oh and", "also,", "one more thing,", "btw", "and make sure it's", "aur haan,", "plus"]


def brand_phrase(b):
    form = b
    if random.random() < 0.08 and len(b) > 5:           # one-letter typo
        k = random.randrange(1, len(b) - 1)
        form = b[:k] + b[k + 1:]
    return random.choice([f"{form}", f"by {form}", f"from {form}", f"{form} brand", f"only {form}",
                          f"{form} ka", f"brand {form}", f"made by {form}"])


def size_phrase(p):
    s = p["size"]
    if s in LETTER:
        return random.choice(LETTER[s])
    v = int(s)
    if p["category"] == "jeans":
        return random.choice([f"{v} waist", f"waist {v}", f"waist size {v}", f"size {v}"])
    return random.choice([f"size {v}", f"UK {v}", f"size {NUMW[v]}", f"{v} UK", f"{HIN[v]} number",
                          f"size {v} UK", f"uk size {v}"])


def price_phrase(cap):
    opts = [f"under {cap}", f"below ₹{cap:,}", f"max {cap // 1000}k" if cap % 1000 == 0 else f"max {cap}",
            f"at most {cap}", f"no more than Rs {cap}", f"upto {cap}", f"budget of {cap}",
            f"{cap} tak", f"less than {cap} rupees", f"within ₹{cap}", f"not above {cap}",
            f"cheaper than {cap}", f"{cap}/- max"]
    if cap in PRICE_WORDS:
        opts += [f"under {PRICE_WORDS[cap]}", f"within {PRICE_WORDS[cap]} rupees"]
    if cap in HIN_PRICE:
        opts += [f"{HIN_PRICE[cap]} tak", f"{HIN_PRICE[cap]} se kam"]
    return random.choice(opts)


def matches(p, f):
    for k in ("category", "colour", "size", "brand"):
        if f.get(k) is not None and p[k].lower() != str(f[k]).lower():
            return False
    return f.get("max_price") is None or p["price"] <= f["max_price"]


def make(i):
    while True:
        p = random.choice(CAT)
        f = {"category": p["category"], "colour": p["colour"], "size": p["size"] or None,
             "brand": None, "max_price": None}
        caps = sorted(c for c in set(PRICE_WORDS) | set(HIN_PRICE) | {600, 1100, 1800, 2200, 4500}
                      if c >= p["price"])
        if random.random() < 0.7:
            f["brand"] = p["brand"]
        if caps and random.random() < 0.7:
            f["max_price"] = random.choice(caps[:3])
        if sum(matches(q, f) for q in CAT) == 1:
            break
    parts = [("category", random.choice(CATS[f["category"]])), ("colour", random.choice(COLS[f["colour"]]))]
    if f["brand"]:
        parts.append(("brand", brand_phrase(f["brand"])))
    if f["size"]:
        parts.append(("size", size_phrase(p)))
    if f["max_price"]:
        parts.append(("max_price", price_phrase(f["max_price"])))
    random.shuffle(parts)
    # keep category near the colour most of the time ("black running shoes")
    tags = []
    kind = random.random()
    if kind < 0.18 and len(parts) >= 2:                 # correction
        tags.append("correction")
        k = random.randrange(len(parts))
        slot, real = parts[k]
        if slot == "colour":
            wrong = random.choice([c for c in COLS if c != f["colour"]])
            fake = random.choice(COLS[wrong])
        elif slot == "brand":
            fake = random.choice(["Pacevo", "Urbanyx", "Loomsy", "Strydo", "Tanaro"])
            fake = fake if fake != f["brand"] else "Kudova"
        elif slot == "size" and f["size"] in LETTER:
            fake = random.choice([s for s in LETTER if s != f["size"]]) + " size"
        elif slot == "size":
            fake = f"size {int(f['size']) + random.choice([-1, 1])}"
        elif slot == "max_price":
            fake = f"under {f['max_price'] // 2}"
        else:
            fake = random.choice([c for c in CATS if c != f["category"]])
            fake = CATS[fake][0]
        if random.random() < 0.5:
            parts[k] = (slot, f"{fake} {random.choice(REPAIRS)} {real}")
            text_parts = [x for _, x in parts]
            tail = ""
        else:
            parts[k] = (slot, fake)
            text_parts = [x for _, x in parts]
            tail = f". {random.choice(REPAIRS)} {real}"
    elif kind < 0.33 and len(parts) >= 3:               # late constraint
        tags.append("late_constraint")
        k = random.randrange(len(parts))
        late = parts.pop(k)
        text_parts = [x for _, x in parts]
        tail = f". {random.choice(LATE)} {late[1]}"
    else:
        text_parts = [x for _, x in parts]
        tail = ""
    sep = random.choice([" ", ", "])
    body = sep.join(text_parts) + tail
    text = " ".join(x for x in (random.choice(OPENERS), body, random.choice(FILLERS)) if x)
    words = text.split()
    target = next(q["product_id"] for q in CAT if matches(q, f))
    if any(x in text for x in ("kaala", "safed", "laal", "hara", "neela", "gulabi", "tak", "se kam",
                                "number", "hazaar", "kuch", "mujhe", "ka ", "jaldi", "aur", "nahi", "matlab")):
        tags.append("code_mixed")
    return {"id": f"stress-{i:04d}", "text": text, "words": words, "filters": f, "target": target,
            "tags": tags}


for i in range(1, N + 1):
    print(json.dumps(make(i), ensure_ascii=False))
