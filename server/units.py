"""Units of measure: one list for the whole app (web/app.js UNITS is the same list).

Every amount the server stores goes through here, so a recipe, the grocery list and the kitchen all say
"tsp", never "teaspoon" in one place and "tsp." in another. Anything that isn't a number and a known
unit ("12 ounce cup", "half a bag", ", chopped") is handed back as `extra` so the caller can keep it in
the note / prep field instead of the unit.
"""
from __future__ import annotations

import re

UNITS = ["tsp", "tbsp", "cup", "fl oz", "oz", "lb", "g", "kg", "ml", "l", "quart", "pint", "gallon",
         "can", "jar", "bottle", "package", "packet", "bag", "box", "container", "envelope",
         "bunch", "head", "clove", "slice", "piece", "stick", "sprig", "stalk", "ear", "fillet", "leaf", "loaf",
         "strip", "cube", "scoop", "serving", "bowl", "plate", "pinch", "dash", "handful", "small", "medium", "large", "whole", "each",
         "to taste"]
NO_PLURAL = {"tsp", "tbsp", "fl oz", "oz", "lb", "g", "kg", "ml", "l", "small", "medium", "large", "whole", "each",
             "to taste"}
IRREGULAR = {"leaf": "leaves", "loaf": "loaves", "box": "boxes", "bunch": "bunches", "pinch": "pinches",
             "dash": "dashes"}
CONTAINERS = ("can", "jar", "bottle", "package", "packet", "bag", "box", "container", "carton", "tub", "pouch")


def plural(u: str) -> str:
    return IRREGULAR.get(u, u + "s")


ALIAS: dict[str, str] = {}
for _u in UNITS:
    ALIAS[_u] = _u
    if _u not in NO_PLURAL:
        ALIAS[plural(_u)] = _u
for _u, _words in {
    "tsp": "teaspoon teaspoons tsps ts", "tbsp": "tablespoon tablespoons tbsps tbs tbl tbls tblsp",
    "cup": "c", "fl oz": "floz fluid_ounce fluid_ounces fl_ounce fl_ounces", "oz": "ounce ounces ozs",
    "lb": "lbs pound pounds", "g": "gram grams gr grs gm gms", "kg": "kgs kilo kilos kilogram kilograms",
    "ml": "mls milliliter milliliters millilitre millilitres", "l": "liter liters litre litres ltr",
    "quart": "qt qts", "pint": "pt pts", "gallon": "gal gals", "package": "pkg pkgs pk pack packs",
    "piece": "pc pcs", "each": "ea ct count", "small": "sm", "medium": "med md", "large": "lg lrg",
    "clove": "garlic_clove garlic_cloves", "to taste": "to_taste",
}.items():
    for _w in _words.split():
        ALIAS[_w.replace("_", " ")] = _u

_FRAC = {"½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅕": "1/5", "⅛": "1/8", "⅜": "3/8",
         "⅝": "5/8", "⅞": "7/8", "⅙": "1/6", "⅚": "5/6"}
NUM = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d*\.\d+|\d+)"
QTY = rf"{NUM}(?:\s*(?:-|–|to)\s*{NUM})?"
_QTY_RE = re.compile(rf"^({QTY})\s*(.*)$", re.I)
_WT = r"fl\.?\s*oz|oz|ounces?|lbs?|pounds?|g|grams?|kg|ml|l"
_SIZED_RE = re.compile(rf"^(\d+(?:\.\d+)?|\d+/\d+)\s*-?\s*({_WT})\.?(?:\s+({'|'.join(CONTAINERS)}|each)(?:e?s)?)?$", re.I)
_HAS_WT = re.compile(rf"\d\s*-?\s*(?:{_WT})\b", re.I)


_WORD_NUMS = [(r"a\s+dozen|dozen", "12"), (r"half\s+(?:of\s+)?an?", "1/2"), (r"half", "1/2"),
              (r"(?:a\s+)?quarter\s+(?:of\s+)?an?", "1/4"), (r"an?", "a"), (r"one", "1"), (r"two", "2"), (r"three", "3"), (r"four", "4"), (r"five", "5"), (r"six", "6"),
              (r"seven", "7"), (r"eight", "8"), (r"nine", "9"), (r"ten", "10")]


def _word_num(t: str) -> str:
    """'half a bag' -> '1/2 bag', 'two cans' -> '2 cans' (only at the start, followed by more words)."""
    for pat, n in _WORD_NUMS:
        m = re.match(rf"^(?:{pat})\s+(?=\S)", t, re.I)
        if m:
            rest = t[m.end():]
            if n == "a":  # 'a pinch' is 1 pinch; 'a few' stays words
                if not (canon(rest.split()[0]) or sized(rest.split()[0])):
                    return t
                n = "1"
            return n + " " + rest
    return t


def _fix_fracs(t: str) -> str:
    t = re.sub(r"(\d)\s*([½⅓⅔¼¾⅕⅛⅜⅝⅞⅙⅚])", lambda m: f"{m.group(1)} {_FRAC[m.group(2)]}", t)
    return re.sub(r"[½⅓⅔¼¾⅕⅛⅜⅝⅞⅙⅚]", lambda m: _FRAC[m.group(0)], t).replace("⁄", "/")


def canon(word: str) -> str:
    """'Tablespoons' -> 'tbsp', 'cans' -> 'can'; '' when it isn't a unit the app knows."""
    w = re.sub(r"\s+", " ", (word or "").lower().replace(".", "")).strip()
    return ALIAS.get(w, "")


def sized(text: str, bare: bool = True) -> str:
    """'15-ounce can' / '(15 oz) cans' -> '15 oz can', '4-ounce' -> '4 oz each' (a pack or piece size: kept as
    the unit, the estimate reads the weight in it); '' if it isn't one."""
    m = _SIZED_RE.match(re.sub(r"[()]", "", (text or "")).strip())
    if not m or (not bare and not m.group(3)):  # a whole amount '16 oz' is 16 oz, not a size
        return ""
    return f"{m.group(1)} {canon(m.group(2)) or m.group(2).lower()} {(m.group(3) or 'each').lower()}"


def _last_num(q: str) -> float | None:
    m = re.search(rf"({NUM})\s*$", q or "")
    if not m:
        return None
    t = m.group(1).strip()
    try:
        if " " in t:
            w, f = t.split(None, 1)
            a, b = f.split("/")
            return float(w) + float(a) / float(b)
        if "/" in t:
            a, b = t.split("/")
            return float(a) / float(b)
        return float(t)
    except (ValueError, ZeroDivisionError):
        return None


def unit_for(unit: str, qty: str) -> str:
    """The unit as written after this amount: '2 cups', '1 cup', '2 tsp'."""
    if not unit or unit in NO_PLURAL or unit not in UNITS:
        return unit
    n = _last_num(qty)
    return plural(unit) if n is not None and n > 1 else unit


def _clean_qty(q: str) -> str:
    return re.sub(r"\s*(?:–|to|-)\s*", "-", re.sub(r"\s+", " ", q.strip()), flags=re.I)


def _fmt(x: float) -> str:
    whole, frac = int(x), x - int(x)
    best = min(((abs(frac - v), s) for v, s in ((0, ""), (.125, "1/8"), (.25, "1/4"), (1 / 3, "1/3"), (.375, "3/8"),
                (.5, "1/2"), (.625, "5/8"), (2 / 3, "2/3"), (.75, "3/4"), (.875, "7/8"), (1, "+1"))))[1]
    if best == "+1":
        whole, best = whole + 1, ""
    return " ".join(p for p in (str(whole) if whole else "", best) if p) or "0"


def _unit_words(rest: str, extra: list[str]) -> str:
    """The unit at the start of `rest` (one or two words, or a pack size); the rest of the words go to extra."""
    rest = rest.strip()
    if not rest:
        return ""
    s = sized(rest)
    if s:
        return s
    c = canon(rest)
    if c:
        return c
    words = rest.split()
    for n in (2, 1):
        if len(words) > n:
            c = canon(" ".join(words[:n]))
            if c:
                extra.append(" ".join(words[n:]))
                return c
    # '1-inch piece': the unit is the last word. Not for '12 ounce cup' (a weight and a volume: unclear).
    if len(words) > 1 and canon(words[-1]) and not _HAS_WT.search(rest):
        extra.append(" ".join(words[:-1]))
        return canon(words[-1])
    extra.append(rest)
    return ""


def norm_ing(qty, unit) -> tuple[str, str, list[str]]:
    """An ingredient's (qty, unit) -> (qty, unit, extra words). '2 tsp' + '12 ounce cup' -> ('2', 'tsp', ['12 ounce cup'])."""
    extra: list[str] = []
    q = _word_num(_fix_fracs(str(qty or "")).strip())
    u = _fix_fracs(str(unit or "")).strip()
    # bits in brackets or after a comma are notes: '1 large (8 oz)', '1 cup, chopped'
    for part in (q, u):
        extra += [x.strip() for x in re.findall(r"\(([^)]*)\)", part) if x.strip() and not sized(part)]
    if not sized(q):
        q = re.sub(r"\([^)]*\)", " ", q)
    if not sized(u):
        u = re.sub(r"\([^)]*\)", " ", u)
    for name in ("q", "u"):
        v = q if name == "q" else u
        if "," in v:
            v, rest = v.split(",", 1)
            if rest.strip():
                extra.append(rest.strip())
            if name == "q":
                q = v
            else:
                u = v
    q, u = q.strip(), re.sub(r"\s+", " ", u).strip()
    u1 = ""
    if q and not u and sized(q, bare=False):
        u, q = q, ""
    m = _QTY_RE.match(q)
    if m:
        q, rest = _clean_qty(m.group(1)), m.group(2).strip()
        mx = re.match(rf"^[×x*]\s*({QTY})\s*(.*)$", rest)
        if mx and sized(re.sub(r"^[×x*]\s*", "", rest)):  # '3 × 15 oz can'
            rest = re.sub(r"^[×x*]\s*", "", rest)
        elif mx and not re.search(r"[-–]|to", q + mx.group(1)):  # '2 × 1 cup' -> 2 cups
            n1, n2 = _last_num(q), _last_num(mx.group(1))
            inner: list[str] = []
            u_in = _unit_words(mx.group(2), inner)
            if n1 is not None and n2 is not None and not sized(mx.group(2)):
                q, rest = _fmt(n1 * n2), ""
                u1 = u_in
                extra += inner
            else:
                rest = re.sub(r"^[×x*]\s*", "", rest)
        elif re.match(r"^[×x*]\s*\d", rest):
            rest = re.sub(r"^[×x*]\s*", "", rest)
        if rest:
            u1 = _unit_words(rest, extra)
    elif q:
        u1 = _unit_words(q, extra)
        q = ""
    u2 = _unit_words(u, extra) if u else ""
    if u1 and u2 and u1 != u2:
        extra.append(u1)
    out = u2 or u1
    seen: list[str] = []
    for x in extra:
        x = x.strip(" ,;")
        if x and x.lower() not in (s.lower() for s in seen):
            seen.append(x)
    return q, unit_for(out, q), seen


def join(qty: str, unit: str) -> str:
    """'2' + 'cups' -> '2 cups'; a pack size reads '2 × 15 oz can'."""
    if qty and unit and unit[0].isdigit():
        return f"{qty} × {unit}"
    return " ".join(x for x in (qty, unit) if x)


def norm_text(text) -> tuple[str, list[str]]:
    """A grocery / kitchen amount ('1/2 teaspoon + 2 Cups', '3 × 15 oz can', 'half a bag') ->
    ('1/2 tsp + 2 cups', extra words)."""
    terms, extra = [], []
    for t in str(text or "").split(" + "):
        if not t.strip():
            continue
        q, u, ex = norm_ing(t, "")
        if q or u:
            terms.append(join(q, u))
        extra += [x for x in ex if x not in extra]
    return " + ".join(terms), extra


def note_with(note: str, extra: list[str]) -> str:
    """Add the words taken out of an amount to a note, once."""
    note = (note or "").strip()
    add = [x for x in extra if x and x.lower() not in note.lower()]
    return ", ".join(x for x in (note, *add) if x)
