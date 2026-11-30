"""Vocabulary for the request parser.

Brands, categories and colours come from catalogue.csv (read once, offline, to build the
vocabulary, as the README allows). Synonyms, number words and Hindi forms are hand-written.
A value can be a single catalogue value or a frozenset of values when a word is ambiguous
("shoes" could be running shoes or sneakers).
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _catalogue_values():
    with open(HERE / "catalogue.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    vals = {f: sorted({r[f] for r in rows if r[f]}) for f in ("brand", "category", "colour", "size")}
    sized = {r["category"] for r in rows if r["size"]}
    return vals, sized


CATALOGUE_VALUES, SIZED_CATEGORIES = _catalogue_values()
SHOES = frozenset({"running shoes", "sneakers"})

CATEGORY_SYNONYMS = {
    "running shoes": ["running shoes", "running shoe", "runners", "runner", "jogging shoes",
                      "jogging shoe", "running sneakers", "running sneaker", "sports shoes",
                      "sport shoes", "sports shoe", "jogging sneakers", "running trainers",
                      "marathon shoes", "road running shoes", "jogger shoes", "joggers shoes",
                      "gym shoes", "training shoes"],
    "sneakers": ["sneakers", "sneaker", "casual shoes", "casual shoe", "casual sneakers",
                 "casual sneaker", "lifestyle shoes", "lifestyle sneakers", "everyday shoes",
                 "canvas shoes", "kicks", "street shoes", "daily wear shoes"],
    "sandals": ["sandals", "sandal", "slides", "sliders", "floaters", "floater", "flip flops",
                "flip-flops", "flipflops", "flip flop", "chappals", "chappal", "slippers", "slipper"],
    "t-shirts": ["t-shirts", "t-shirt", "t shirts", "t shirt", "tshirts", "tshirt", "tees", "tee",
                 "tee shirt", "tee shirts", "teeshirt", "round neck"],
    "shirts": ["shirts", "shirt", "casual shirt", "casual shirts", "formal shirt", "formal shirts",
               "button down", "button-down"],
    "hoodies": ["hoodies", "hoodie", "hooded sweatshirt", "hooded sweatshirts", "sweatshirt",
                "sweatshirts", "hoody", "hooded top"],
    "track pants": ["track pants", "trackpants", "track pant", "trackpant", "joggers", "jogger",
                    "jogger pants", "joggers pants", "sweatpants", "sweat pants", "track bottoms",
                    "track bottom", "lowers", "trackies"],
    "jeans": ["jeans", "jean", "denims", "denim", "pair of jeans", "denim jeans", "denim pants"],
    "jackets": ["jackets", "jacket", "bomber", "bomber jacket", "windcheater", "denim jacket",
                "puffer", "puffer jacket"],
    "dresses": ["dresses", "dress", "frock", "frocks", "one piece", "one-piece", "gown"],
    "kurtas": ["kurtas", "kurta", "kurtis", "kurti"],
    "backpacks": ["backpacks", "backpack", "back pack", "rucksacks", "rucksack", "bag pack",
                  "bagpack", "bag packs", "school bag", "laptop bag", "college bag", "bag", "bags",
                  "daypack"],
    "caps": ["caps", "cap", "baseball cap", "baseball caps", "topi", "hat"],
    "headphones": ["headphones", "headphone", "headsets", "headset", "earphones", "earphone",
                   "earbuds", "over ear headphones", "over-ear headphones", "wireless headphones"],
    "watches": ["watches", "watch", "wrist watch", "wrist watches", "wristwatch", "wristwatches",
                "ghadi", "analog watch", "smart watch", "smartwatch"],
    "wallets": ["wallets", "wallet", "purse", "batua", "card holder", "money clip"],
}
AMBIGUOUS_CATEGORY = {"shoes": SHOES, "shoe": SHOES, "trainers": SHOES, "trainer": SHOES,
                      "footwear": SHOES | {"sandals"}, "joota": SHOES, "joote": SHOES}

COLOUR_SYNONYMS = {
    "black": ["black", "kaala", "kala", "kaali", "kali", "jet black"],
    "white": ["white", "safed", "safaid", "off white", "off-white"],
    "navy": ["navy", "navy blue", "navy-blue", "dark blue"],
    "blue": ["blue", "neela", "nila", "neeli", "sky blue", "light blue", "royal blue"],
    "grey": ["grey", "gray", "ash", "charcoal", "slate", "light grey", "dark grey",
             "light gray", "dark gray", "grey colour", "gray color"],
    "olive": ["olive", "olive green", "olive-green", "khaki green"],
    "red": ["red", "laal", "lal", "bright red"],
    "maroon": ["maroon", "mehroon", "maroon red", "burgundy", "wine", "wine red"],
    "green": ["green", "hara", "hari", "bottle green", "dark green"],
    "beige": ["beige", "cream", "off-beige", "sand"],
    "brown": ["brown", "bhura", "bhoora", "bhuri", "chocolate", "coffee"],
    "yellow": ["yellow", "peela", "pila", "peeli", "mustard"],
    "pink": ["pink", "gulabi", "baby pink", "light pink"],
    "tan": ["tan", "camel"],
    "gold": ["gold", "golden", "sunehra", "sunehri"],
    "silver": ["silver", "chandi", "silver colour", "silver color"],
}
# "dark blue" is listed under navy; the shopper may also mean plain blue, so keep it soft.
SOFT_COLOURS = {"dark blue": frozenset({"navy", "blue"}), "khaki": frozenset({"olive", "beige"}),
                "off white": frozenset({"white", "beige"}), "off-white": frozenset({"white", "beige"})}

LETTER_SIZES = {
    "xs": "XS", "xsmall": "XS", "x-small": "XS", "extra small": "XS", "extra-small": "XS",
    "small": "S", "medium": "M", "large": "L", "med": "M",
    "xl": "XL", "x-large": "XL", "x large": "XL", "extra large": "XL", "extra-large": "XL",
    "xxl": "XXL", "2xl": "XXL", "xx-large": "XXL", "xx large": "XXL", "double xl": "XXL",
    "double extra large": "XXL", "2 xl": "XXL", "double x l": "XXL",
}
BARE_LETTERS = {"s": "S", "m": "M", "l": "L"}   # only with a nearby "size"

# Number words
EN_UNITS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
            "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
            "nineteen": 19}
EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60,
           "seventy": 70, "eighty": 80, "ninety": 90}
EN_SCALES = {"hundred": 100, "thousand": 1000, "grand": 1000, "k": 1000}
HI_NUMS = {"ek": 1, "do": 2, "teen": 3, "tin": 3, "chaar": 4, "char": 4, "paanch": 5, "panch": 5,
           "chhe": 6, "chhah": 6, "chah": 6, "che": 6, "saat": 7, "sat": 7, "aath": 8, "ath": 8,
           "nau": 9, "das": 10, "dus": 10, "gyarah": 11, "gyaarah": 11, "barah": 12, "baarah": 12,
           "terah": 13, "chaudah": 14, "pandrah": 15, "pandra": 15, "solah": 16, "satrah": 17,
           "satra": 17, "atharah": 18, "athaarah": 18, "unnees": 19, "unnis": 19, "bees": 20,
           "bis": 20, "pachees": 25, "pachchees": 25, "pachis": 25, "tees": 30, "tis": 30,
           "paintees": 35, "chalees": 40, "chaalees": 40, "chalis": 40, "pachaas": 50, "pachas": 50,
           "saath": 60, "sattar": 70, "assi": 80, "nabbe": 90}
HI_FRACTION = {"dedh": 1.5, "derh": 1.5, "dhai": 2.5, "dhaai": 2.5, "adhai": 2.5}
HI_MODIFIER = {"saadhe": 0.5, "sadhe": 0.5, "saade": 0.5, "sawa": 0.25, "savva": 0.25,
               "paune": -0.25, "pone": -0.25}
HI_SCALES = {"sau": 100, "so": 100, "hazaar": 1000, "hazar": 1000, "hajar": 1000, "hazaar,": 1000}

PRICE_CUES_BEFORE = [
    "under", "below", "within", "max", "maximum", "upto", "up to", "less than", "not more than",
    "no more than", "not above", "not over", "budget", "budget of", "budget is", "my budget is",
    "cheaper than", "lower than", "at most", "atmost", "till", "around", "about", "approx",
    "approximately", "max of", "price", "priced", "costing", "for", "for under", "for below",
    "under rs", "inside", "capped at", "limit", "upper limit", "range", "not exceeding",
    "less then", "lesser than", "below rs", "price under", "price below", "price limit",
]
STRONG_PRICE_CUES = {c for c in PRICE_CUES_BEFORE if c not in ("for", "around", "about", "till",
                                                                "price", "priced", "costing",
                                                                "range", "limit")}
PRICE_CUES_AFTER = ["tak", "se kam", "ke andar", "ke neeche", "ke niche", "rupees", "rupee", "rs",
                    "inr", "bucks", "ka budget", "budget", "max", "or less", "and below", "or below",
                    "or under", "tak ka", "tak ki", "se neeche", "only"]
CURRENCY = {"rs", "rs.", "₹", "inr", "rupees", "rupee", "rupaye", "rupay"}

SIZE_CUES_BEFORE = {"size", "uk", "waist", "eu", "us", "india", "ind", "sz", "number", "no",
                    "no.", "numbered"}
SIZE_CUES_AFTER = {"uk", "waist", "size", "number", "no", "no.", "inch", "inches", "eu", "us"}

CORRECTION_MARKERS = [
    "no wait", "wait", "sorry", "oops", "actually", "i mean", "i meant", "make that", "make it",
    "change that to", "change it to", "change to", "or rather", "rather", "no no", "nahi",
    "nahin", "nah", "matlab", "scratch that", "correction", "instead", "not that", "my bad",
    "let me correct", "on second thought", "hmm no", "na na", "nope", "galti se", "i said wrong",
    "oh wait", "hold on", "hang on", "my mistake", "err", "no sorry", "sorry no", "nahi nahi",
    "not this", "update", "change of plan", "on second thoughts", "wrong",
]
NEGATIONS = {"not", "except", "without", "non", "no", "avoid", "but"}

END_SIGNALS = [
    "for my", "for a wedding", "for office", "for the gym", "for gym", "for the office",
    "as a gift", "thank you", "thanks", "please", "if you have it", "if available",
    "need it this week", "nothing too flashy", "hai kya", "milega", "chahiye", "dikhao na",
    "for a party", "for college", "for work", "asap", "urgently", "for my dad", "for my mom",
]


def _brand_forms():
    forms = {}
    for b in CATALOGUE_VALUES["brand"]:
        low = b.lower()
        forms[low] = b
        forms[low.replace(" ", "")] = b
        forms[low + "'s"] = b
    return forms


BRANDS = _brand_forms()


def build_phrase_table():
    """phrase (tuple of tokens) -> (slot, value)."""
    table = {}

    def add(phrase, slot, value):
        table[tuple(phrase.lower().split())] = (slot, value)

    for cat, syns in CATEGORY_SYNONYMS.items():
        for s in syns:
            add(s, "category", cat)
    for s, v in AMBIGUOUS_CATEGORY.items():
        add(s, "category", v)
    for col, syns in COLOUR_SYNONYMS.items():
        for s in syns:
            add(s, "colour", col)
    for s, v in SOFT_COLOURS.items():
        add(s, "colour", v)
    for s, b in BRANDS.items():
        add(s, "brand", b)
    for s, v in LETTER_SIZES.items():
        add(s, "size", v)
    return table


PHRASES = build_phrase_table()
MAX_PHRASE = max(len(p) for p in PHRASES)
