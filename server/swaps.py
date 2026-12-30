"""
Ready swaps: the ingredients a person can change in one tap (milk, butter, sugar, rice ...), what each choice does to
the amount and to the instructions, and where a swap is offered at all.

Only rules and numbers, no database: server/app.py finds the foods, works out the calories and stores a choice as a normal
swap in `mods` (with `pick`: "milk/oat"). tools/swap_rules_check.py has made-up recipes for every rule, both ways.
When in doubt a swap isn't offered: searching for another ingredient by hand always works.
"""
from __future__ import annotations

import re
from typing import Optional

from server import units
from server.foodwords import clean_item, words

USDA, AVERAGE = "usda", "average"


def _c(key, label, item, food, *, vol=1.0, wt=None, each=None, unit="", note="", tags="", kind="", **steps) -> dict:
    """One choice. label: on the button; item: what the ingredient is then called; food: (source, source_id), or a dict by
    variant ('raw' / 'cooked', 'slice' / 'bun'). Amounts for the same job, against the group's usual one: vol by volume,
    wt by weight (vol when left out), each: pieces for one piece, counted in `unit`.
    note: shown with the ingredient. steps: use (the step it goes in), bake (the baking step), cook (the step that cooks
    it), each a text or a dict by place ('baking', 'drink', 'cold' (a cold drink), 'dessert', 'savoury'). temp: °F it is safe at (0 = none)."""
    return {"key": key, "label": label, "item": item, "food": food, "vol": vol, "wt": vol if wt is None else wt, "each": each,
            "unit": unit, "note": note, "tags": set(tags.split()), "kind": kind, "temp": steps.pop("temp", None), "steps": steps}


SPLITS = {"savoury": "Can split if it boils. Keep the heat low."}
CURDLES = {"drink": "Can curdle in a very hot drink. Warm it first."}
MELT = "Stir the honey into something warm so it melts."
OIL = "Lean: a tablespoon of oil keeps it moist."
WATERY = "Has more water in it. Not for frying."
NO_FAT = "Leaves little fat in the pan. Add a tablespoon of oil if a step cooks in the bacon fat."

PIECE_G = {"bacon": 28, "bun": 57}  # a raw slice of ordinary bacon, a hamburger roll

GROUPS: dict[str, dict] = {
    "milk": {"label": "Milk", "ask": "Choose milk", "choices": [
        _c("whole", "Whole", "Whole milk", (USDA, "171265"), kind="Dairy"),
        _c("m2", "2%", "2% milk", (USDA, "171267"), kind="Dairy"),
        _c("m1", "1%", "1% milk", (USDA, "170872"), kind="Dairy"),
        _c("skim", "Skim", "Skim milk", (USDA, "171269"), kind="Dairy", note="Less creamy."),
        _c("half_half", "Half-and-half", "Half-and-half", (USDA, "171255"), kind="Dairy", tags="rich", note="Much richer."),
        _c("goat", "Goat", "Goat milk", (USDA, "171278"), kind="Dairy", note="A little tangy."),
        _c("a2", "A2 whole", "A2 whole milk", (USDA, "171265"), kind="Dairy"),
        _c("lf_whole", "Lactose-free whole", "Lactose-free whole milk", (USDA, "171265"), kind="Lactose-free", note="Tastes a little sweeter."),
        _c("lf_2", "Lactose-free 2%", "Lactose-free 2% milk", (USDA, "171267"), kind="Lactose-free", note="Tastes a little sweeter."),
        _c("lf_1", "Lactose-free 1%", "Lactose-free 1% milk", (USDA, "170872"), kind="Lactose-free", note="Tastes a little sweeter."),
        _c("lf_skim", "Lactose-free skim", "Lactose-free skim milk", (USDA, "171269"), kind="Lactose-free", note="Tastes a little sweeter."),
        _c("ultra_whole", "Ultra-filtered whole", "Ultra-filtered whole milk", (AVERAGE, "ultra-filtered milk, 3.25% fat|"), kind="Lactose-free", note="Thicker, with more protein."),
        _c("ultra_2", "Ultra-filtered 2%", "Ultra-filtered 2% milk", (AVERAGE, "ultra-filtered milk, 2% fat|"), kind="Lactose-free", note="Thicker, with more protein."),
        _c("oat", "Oat", "Oat milk", (USDA, "2257046"), kind="Plant"),
        _c("oat_barista", "Oat, barista", "Barista oat milk", (AVERAGE, "oat milk, barista style|"), kind="Plant", tags="sweet", note="Foams well."),
        _c("almond", "Almond, unsweetened", "Unsweetened almond milk", (USDA, "174832"), kind="Plant", note="Thinner, with a light nut taste.", use={**SPLITS, **CURDLES}),
        _c("almond_vanilla", "Almond, vanilla (sweetened)", "Vanilla almond milk", (USDA, "168751"), kind="Plant", tags="sweet", note="Sweet, with vanilla in it.", use=CURDLES),
        _c("soy", "Soy, unsweetened", "Unsweetened soy milk", (USDA, "175215"), kind="Plant", note="Closest to dairy milk in protein.", use={**SPLITS, **CURDLES}),
        _c("soy_regular", "Soy, regular", "Soy milk", (USDA, "172456"), kind="Plant", tags="sweet", note="A little sweet.", use=CURDLES),
        _c("coconut", "Coconut (carton, sweetened)", "Carton coconut milk", (USDA, "174116"), kind="Plant", tags="sweet", note="The drink from a carton, not the thick kind in a can."),
        _c("cashew", "Cashew", "Unsweetened cashew milk", (AVERAGE, "cashew milk, unsweetened|"), kind="Plant", use=SPLITS),
        _c("macadamia", "Macadamia", "Unsweetened macadamia milk", (AVERAGE, "macadamia milk, unsweetened|"), kind="Plant", use=SPLITS),
        _c("pea", "Pea", "Unsweetened pea milk", (AVERAGE, "pea milk, unsweetened|"), kind="Plant", note="Thick, and high in protein."),
        _c("rice", "Rice", "Rice milk", (USDA, "171942"), kind="Plant", tags="sweet", note="Thin and a little sweet."),
        _c("hemp", "Hemp", "Unsweetened hemp milk", (AVERAGE, "hemp milk, unsweetened|"), kind="Plant", note="Tastes earthy.", use=SPLITS),
    ]},
    "butter": {"label": "Butter", "choices": [
        _c("salted", "Salted", "Salted butter", (USDA, "173410"), note="Use a little less salt."),
        _c("unsalted", "Unsalted", "Unsalted butter", (USDA, "173430"), note="Taste for salt at the end."),
        _c("light", "Light", "Light butter", (USDA, "173581"), note=WATERY),
        _c("plant", "Plant-based", "Plant-based butter", (USDA, "172346")),
        _c("ghee", "Ghee", "Ghee", (USDA, "171314"), note="No milk solids: it can take more heat."),
        _c("olive_oil", "Olive oil", "Olive oil", (USDA, "171413"), vol=0.75, wt=0.71, note="About 3/4 as much oil as butter."),
    ]},
    "sugar": {"label": "Sugar", "choices": [
        _c("white", "White sugar", "Granulated sugar", (USDA, "169655")),
        _c("brown", "Brown sugar", "Brown sugar", (USDA, "168833"), wt=1.1, tags="baking", note="Pack it into the cup. Tastes a little of caramel.",
           bake={"baking": "Comes out darker and softer, so don't go by color alone."}),
        _c("honey", "Honey", "Honey", (USDA, "169640"), vol=0.75, wt=1.27, note="Sweeter than sugar, so about 3/4 as much.",
           use={"drink": MELT, "cold": MELT, "savoury": "Honey browns fast. Turn the heat down if it gets dark."}),
        _c("maple", "Maple syrup", "Maple syrup", (USDA, "169661"), vol=0.75, wt=1.18, note="Thinner, with a maple taste. About 3/4 as much."),
        _c("zero", "Zero-calorie sweetener", "Zero-calorie sweetener", (AVERAGE, "sweetener, zero calorie, measures like sugar|"), wt=0.96,
           note="The granulated kind that measures like sugar. It doesn't brown or thicken."),
    ]},
    "rice": {"label": "Rice", "choices": [
        _c("white", "White", {"raw": "Long-grain white rice", "cooked": "Cooked white rice"}, {"raw": (USDA, "168877"), "cooked": (USDA, "168878")}),
        _c("brown", "Brown", {"raw": "Brown rice", "cooked": "Cooked brown rice"}, {"raw": (USDA, "169703"), "cooked": (USDA, "169704")}, tags="time",
           note={"raw": "Takes about 45 minutes, with 2 cups of water a cup."}, use={"raw": "Brown rice takes about 45 minutes, with 2 cups of water a cup."}),
        _c("jasmine", "Jasmine", {"raw": "Jasmine rice", "cooked": "Cooked jasmine rice"}, {"raw": (USDA, "168877"), "cooked": (USDA, "168878")}, note="Softer, and a little sticky."),
        _c("basmati", "Basmati", {"raw": "Basmati rice", "cooked": "Cooked basmati rice"}, {"raw": (USDA, "168877"), "cooked": (USDA, "168878")}, note="Long, separate grains. Rinse it first."),
        _c("cauliflower", "Cauliflower rice", "Cauliflower rice", (USDA, "169986"), vol={"raw": 3.0, "cooked": 1.0}, wt={"raw": 1.75, "cooked": 0.7}, tags="plain",
           note={"raw": "Doesn't swell up like rice, so it takes 3 times as much."},
           use="Cook cauliflower rice in a pan for 5 to 7 minutes, with no water."),
        _c("quinoa", "Quinoa", {"raw": "Quinoa", "cooked": "Cooked quinoa"}, {"raw": (USDA, "168874"), "cooked": (USDA, "168917")}, tags="time",
           note={"raw": "Rinse it first."}, use={"raw": "Quinoa takes about 15 minutes, with 2 cups of water a cup."}),
    ]},
    "bread": {"label": "Bread", "choices": [
        _c("white", "White", {"slice": "White bread", "bun": "White buns"}, {"slice": (USDA, "174924"), "bun": (USDA, "172796")}),
        _c("whole_wheat", "Whole wheat", {"slice": "Whole wheat bread", "bun": "Whole wheat buns"}, {"slice": (USDA, "172688"), "bun": (USDA, "174090")}),
        _c("sourdough", "Sourdough", "Sourdough bread", {"slice": (AVERAGE, "sourdough bread|")}),
        _c("gluten_free", "Gluten-free", {"slice": "Gluten-free bread", "bun": "Gluten-free buns"}, {"slice": (USDA, "174101"), "bun": (USDA, "168008")},
           note="Dries out fast. Toast it, and check the package if it must be gluten-free."),
        _c("lettuce", "Lettuce wrap", "Butter lettuce leaves", (USDA, "168429"), each={"slice": 1, "bun": 2}, unit="large", tags="cold", note="Two leaves in place of each bun or two slices."),
    ]},
    "pasta": {"label": "Pasta", "choices": [
        _c("regular", "Regular", "Dry pasta", (USDA, "169736")),
        _c("whole_wheat", "Whole wheat", "Whole wheat pasta", (USDA, "169738"), cook="Whole wheat pasta can take a minute or two longer. Go by its package."),
        _c("chickpea", "Chickpea", "Chickpea pasta", (AVERAGE, "chickpea pasta, dry|"), note="More protein and fiber.", cook="Chickpea pasta foams and goes soft fast. Taste it early, then rinse it."),
        _c("gluten_free", "Gluten-free", "Gluten-free pasta", (USDA, "168899"), cook="Stir gluten-free pasta often, and taste it early: it goes soft fast."),
        _c("zucchini", "Zucchini noodles", "Zucchini noodles", (USDA, "169291"), vol=3.0, wt=3.5, tags="boiled", note="They shrink a lot, so it takes more.",
           cook="Don't boil zucchini noodles. Cook them in a pan for 2 to 3 minutes, and add them last."),
    ]},
    "cream": {"label": "Cream", "choices": [
        _c("heavy", "Heavy", "Heavy cream", (USDA, "170859")),
        _c("half_half", "Half-and-half", "Half-and-half", (USDA, "171255"), note="Thinner and lighter.", use={"savoury": "Add it off the boil: half-and-half can split."}),
        _c("evaporated", "Evaporated milk", "Evaporated milk", (USDA, "171276"), tags="cooked", note="Lighter. The unsweetened kind in a can."),
        _c("coconut", "Coconut cream", "Coconut cream", (USDA, "170580"), tags="cooked", note="Tastes of coconut. The unsweetened kind."),
    ]},
    "chicken": {"label": "Chicken", "choices": [
        _c("breast", "Breast", "Boneless skinless chicken breast", (USDA, "171077"), note="Leaner, and dries out sooner.", cook="Take chicken breast off as soon as it reaches 165°F.", temp=165),
        _c("thigh", "Thigh", "Boneless skinless chicken thighs", (USDA, "173627"), note="Juicier.", cook="Thighs can take a few minutes longer. Cook to 165°F.", temp=165),
        _c("turkey", "Turkey", "Turkey breast", (USDA, "174515"), note="Cut it the same size as the chicken.", cook="Cook turkey to 165°F.", temp=165),
        _c("tofu", "Tofu", "Extra-firm tofu", (USDA, "174290"), tags="small", note="Press it dry first.", cook="Cook tofu until golden, about 10 minutes. It has no temperature to reach.", temp=0),
        _c("shrimp", "Shrimp", "Peeled shrimp", (USDA, "175179"), tags="small", note="Cooks much faster.", cook="Shrimp need only 2 to 3 minutes a side, until pink and firm (145°F).", temp=145),
    ]},
    "sour_cream": {"label": "Sour cream", "choices": [
        _c("regular", "Regular", "Sour cream", (USDA, "171257")),
        _c("light", "Light", "Light sour cream", (USDA, "173443")),
        _c("greek", "Greek yogurt", "Plain Greek yogurt", (USDA, "171304"), note="Tangier, with more protein.", cook="Stir the yogurt in off the heat, or it curdles."),
    ]},
    "mayo": {"label": "Mayonnaise", "choices": [
        _c("regular", "Regular", "Mayonnaise", (USDA, "171009")),
        _c("light", "Light", "Light mayonnaise", (USDA, "173594")),
        _c("olive_oil", "Olive oil", "Olive oil mayonnaise", (USDA, "171443"), note="The reduced-fat kind."),
        _c("vegan", "Vegan", "Vegan mayonnaise", (USDA, "167736")),
        _c("greek", "Greek yogurt", "Plain Greek yogurt", (USDA, "171304"), tags="cold", note="Tangier and thinner."),
    ]},
    "tortilla": {"label": "Tortillas", "choices": [
        _c("flour", "Flour", "Flour tortillas", (USDA, "175037")),
        _c("corn", "Corn", "Corn tortillas", (USDA, "175036"), tags="small", note="Smaller, and they crack when cold. Warm them first."),
        _c("whole_wheat", "Whole wheat", "Whole wheat tortillas", (USDA, "174081")),
        _c("low_carb", "Low-carb", "Low-carb tortillas", (AVERAGE, "low-carb tortilla|"), note="High in fiber."),
        _c("lettuce", "Lettuce wrap", "Butter lettuce leaves", (USDA, "168429"), each=1, unit="large", tags="cold", note="Fill them at the last minute."),
    ]},
    "cheddar": {"label": "Cheddar", "choices": [
        _c("regular", "Regular", "Cheddar cheese", (USDA, "173414")),
        _c("reduced", "Reduced fat", "Reduced-fat cheddar cheese", (USDA, "171292"), note="Melts a little less smoothly."),
        _c("fat_free", "Fat-free", "Fat-free cheddar cheese", (USDA, "171295"), tags="unmelted", note="Doesn't melt well."),
        _c("plant", "Plant-based", "Plant-based cheddar", (AVERAGE, "plant-based cheese, shredded|"), note="Melts more slowly."),
    ]},
    "mozzarella": {"label": "Mozzarella", "choices": [
        _c("regular", "Regular", "Whole-milk mozzarella", (USDA, "170845")),
        _c("reduced", "Reduced fat", "Part-skim mozzarella", (USDA, "171244"), note="Melts a little less smoothly."),
        _c("fat_free", "Fat-free", "Fat-free mozzarella", (USDA, "169051"), tags="unmelted", note="Doesn't melt well."),
        _c("plant", "Plant-based", "Plant-based mozzarella", (AVERAGE, "plant-based cheese, shredded|"), note="Melts more slowly."),
    ]},
    "ground_beef": {"label": "Ground beef", "choices": [
        _c("b80", "80% lean", "80% lean ground beef", (USDA, "174036"), note="Juicy, with more fat to drain.", cook="Cook ground beef to 160°F.", temp=160),
        _c("b90", "90% lean", "90% lean ground beef", (USDA, "174030"), note="Little fat to drain.", cook="Cook ground beef to 160°F. Lean meat dries out if it goes much longer.", temp=160),
        _c("b93", "93% lean", "93% lean ground beef", (USDA, "173110"), note=OIL, cook="Cook ground beef to 160°F. Lean meat dries out if it goes much longer.", temp=160),
        _c("turkey", "Ground turkey", "Ground turkey", (USDA, "171505"), note="Milder. " + OIL, cook="Cook ground turkey to 165°F.", temp=165),
        _c("chicken", "Ground chicken", "Ground chicken", (USDA, "171116"), note="Milder. " + OIL, cook="Cook ground chicken to 165°F.", temp=165),
        _c("plant", "Plant-based", "Plant-based ground meat", (AVERAGE, "plant-based ground meat|"), note="Browns fast.", cook="Cook it the way its package says, usually to 165°F.", temp=165),
    ]},
    "bacon": {"label": "Bacon", "choices": [
        _c("pork", "Pork", "Bacon", (USDA, "168277"), cook="Cook until the fat is out and it is crisp."),
        _c("turkey", "Turkey", "Turkey bacon", (USDA, "174592"), each=1, unit="slice", note=NO_FAT, cook="Turkey bacon stays flatter and crisps less."),
        _c("plant", "Plant-based", "Plant-based bacon", (USDA, "172439"), each=1, unit="strip", note=NO_FAT, cook="Plant-based bacon crisps in a few minutes. Watch it."),
    ]},
    "egg": {"label": "Eggs", "choices": [
        _c("whole", "Eggs", "Eggs", (USDA, "171287")),
        _c("banana", "Mashed banana", "Ripe bananas", (USDA, "173944"), each=0.25, unit="cup",
           note="Mash them first. Tastes a little of banana, and comes out denser and sweeter.",
           use="Add the mashed banana here, where the eggs go in.", bake="May need a few more minutes. Check that the middle is set."),
        _c("applesauce", "Applesauce", "Unsweetened applesauce", (USDA, "171695"), each=0.25, unit="cup", note="Comes out moist and a little denser.",
           use="Add the applesauce here, where the eggs go in.", bake="May need a few more minutes. Check that the middle is set."),
        _c("flax", "Ground flaxseed", "Ground flaxseed", (USDA, "169414"), each=1, unit="tbsp",
           note="Stir each tablespoon into 3 tablespoons of water and let it sit for 5 minutes. A little nutty.",
           use="Add the soaked flaxseed here, where the eggs go in.", bake="May need a few more minutes. Check that the middle is set."),
        _c("whites", "Egg whites", "Egg whites", (USDA, "172183"), each=2, unit="large", note="Two whites for each egg. A little drier.",
           use="Add the egg whites here, where the eggs go in.", bake="Can dry out. Check it a few minutes early."),
    ]},
}
CHOICES = {f"{g}/{c['key']}": c for g, v in GROUPS.items() for c in v["choices"]}
for _pick, _ch in CHOICES.items():
    _ch["pick"], _ch["pieces"] = _pick, not _pick.startswith("chicken/")  # a thigh isn't a breast's size: those go by weight


def by(value, variant: str):
    """The value for this variant: a plain one is the same for all."""
    return value.get(variant) if isinstance(value, dict) else value


def items_of(choice: dict) -> set:
    v = choice["item"]
    return set(v.values()) if isinstance(v, dict) else {v}


def valid_pick(pick, item: str) -> str:
    """'milk/oat' when that is a choice and the ingredient still is what the choice calls it, else ''."""
    c = CHOICES.get(str(pick or ""))
    return str(pick) if c and str(item or "").strip() in items_of(c) else ""


_PREP = {"egg/banana": "mashed"}  # what a choice itself needs
_ANOTHER = {"butter/olive_oil", "rice/cauliflower", "rice/quinoa", "bread/lettuce", "tortilla/lettuce", "pasta/zucchini", "chicken/shrimp"}
_ABOUT_IT = re.compile(r"\b(or|lean|fat|whole|skim|low|reduced|unsalted|salted|boneless|bone|skin\w*|oz|lbs?|ounces?|pounds?|cups?|about|such as|like|preferably|plus)\b|\d\s*%|\d+/\d\d", re.I)


def kept_prep(pick, prep) -> str:
    """What the recipe says to do with the ingredient, as far as it goes for the choice too: 'warmed' milk is warmed oat milk,
    but '80% lean' and 'or half-and-half' were about the old one, and honey can't be packed."""
    group = str(pick or "").partition("/")[0]
    if pick in _PREP:
        return _PREP[pick]
    if pick not in CHOICES or pick in _ANOTHER or group in ("sugar", "egg"):
        return ""
    return ", ".join(p.strip() for p in re.split(r"[,;]", re.sub(r"\([^)]*\)", "", prep or "")) if p.strip() and not _ABOUT_IT.search(p)
                     and not (group == "bacon" and re.search(r"\bslices\b|\b(?:thick|thin|regular)(?: |-)cut\b", p)))


def same(pick, item: str, name: str) -> bool:
    """Is this food in the kitchen the choice under a shorter name? 'Almond milk' is unsweetened almond milk, 'Mozzarella' the
    whole-milk one, 'Bananas' the ripe ones to mash. item = what the choice is called."""
    c = CHOICES.get(str(pick or ""))
    if not c:
        return False
    a = find(item)
    if a and f"{a[0]}/{a[1]}" == pick and a == find(name):
        return True
    return _plain(name) == _plain(item) or clean_item(name).lower() in _ALSO.get(item, ())


def _plain(name: str) -> set:
    """Its words without the ones a shelf label may leave out, and with the numbers (2% milk isn't 1% milk)."""
    return {*words(name), *re.findall(r"\d+", name)} - _LEFT_OUT


_LEFT_OUT = set("unsweetened plain extra firm leaf leave peeled ripe".split())  # words people leave out on a shelf label
_ALSO = {"White buns": ("buns", "hamburger buns", "burger buns", "hamburger rolls"), "Ground flaxseed": ("flaxseed", "flax seed", "flaxseed meal", "flax meal", "ground flax")}


def fits(pick, name: str) -> bool:
    """Can this food in the kitchen be used for a choice? 'Milk' can be any plain dairy milk, but 'Whole milk' isn't the 2%
    someone picked. For anything that isn't a choice, and foods outside its group: yes (same_food has already said so)."""
    c = CHOICES.get(str(pick or ""))
    if not c:
        return True
    g, _, key = pick.partition("/")
    n = re.sub(r"\s+", " ", clean_item(name).lower()).strip()
    said = next((x["key"] for x in GROUPS[g]["choices"] if n in {i.lower() for i in items_of(x)}), None)
    if not said:
        hit = find(name)
        said = hit[1] if hit and hit[0] == g else None
    return said in (None, key) or n in _BARE.get(g, ((), ""))[0] and key in _BARE[g][1].split()


# Names that don't say which one it is, and the choices they can be: never the plant-based or lactose-free ones
_BARE = {"milk": (("milk", "dairy milk"), "whole m2 m1 skim a2"), "butter": (("butter",), "salted unsalted"),
         "ground_beef": (("ground beef", "lean ground beef"), "b80 b90 b93")}


# ---------------------------------------------------------------- which group an ingredient belongs to

_FAT = r"(?:unsalted|salted|sweet cream|softened|melted|cold|chilled|room temperature|cultured)"
_FIND: list[tuple[str, str, str, str]] = [  # group, own choice, variant, the whole name (lower case, no brackets)
    ("milk", "m2", "", r"(?:2%|reduced[- ]fat)(?: dairy)? milk"),
    ("milk", "m1", "", r"(?:1%|low[- ]?fat)(?: dairy)? milk"),
    ("milk", "skim", "", r"(?:skim|skimmed|non-?fat|fat[- ]free) milk"),
    ("milk", "oat", "", r"(?:unsweetened )?oat ?milk"),
    ("milk", "oat_barista", "", r"barista oat milk"),
    ("milk", "almond", "", r"(?:unsweetened )?almond milk"),
    ("milk", "almond_vanilla", "", r"(?:sweetened |unsweetened )?vanilla almond milk"),
    ("milk", "soy", "", r"unsweetened soy ?milk"),
    ("milk", "soy_regular", "", r"soy ?milk"),
    ("milk", "cashew", "", r"(?:unsweetened )?cashew milk"),
    ("milk", "lf_whole", "", r"lactose[- ]free(?: whole)? milk"),
    ("milk", "whole", "", r"(?:cold |warm |hot |steamed |fresh )?(?:whole )?(?:dairy )?milk(?: of (?:your )?choice)?"),
    ("butter", "ghee", "", r"ghee|clarified butter"),
    ("butter", "light", "", r"light butter"),
    ("butter", "plant", "", r"(?:vegan|plant[- ]based) butter"),
    ("butter", "salted", "", r"(?:salted )butter"),
    ("butter", "unsalted", "", rf"(?:{_FAT} )*butter"),
    ("sugar", "brown", "", r"(?:packed )?(?:light |dark )?brown sugar"),
    ("sugar", "white", "", r"(?:granulated |white |cane |granulated white |superfine |caster )?sugar"),
    ("sugar", "honey", "", r"honey"),
    ("sugar", "maple", "", r"(?:pure )?maple syrup"),
    ("rice", "brown", "cooked", r"cooked (?:long[- ]grain )?brown rice"),
    ("rice", "white", "cooked", r"(?:cooked|steamed|leftover|day-old) (?:long[- ]grain )?(?:white )?rice"),
    ("rice", "jasmine", "cooked", r"(?:cooked|steamed) jasmine rice"),
    ("rice", "basmati", "cooked", r"(?:cooked|steamed) basmati rice"),
    ("rice", "brown", "raw", r"(?:uncooked )?(?:long[- ]grain )?brown rice"),
    ("rice", "jasmine", "raw", r"(?:uncooked )?(?:white )?jasmine(?: white)? rice"),
    ("rice", "basmati", "raw", r"(?:uncooked )?(?:white )?basmati(?: white)? rice"),
    ("rice", "white", "raw", r"(?:uncooked )?(?:long[- ]grain )?(?:white )?(?:long[- ]grain )?rice"),
    ("bread", "whole_wheat", "bun", r"whole[- ]wheat (?:hamburger |burger |sandwich |hot dog )?(?:buns?|rolls?)"),
    ("bread", "white", "bun", r"(?:brioche |potato |sesame |soft |toasted |white )*(?:hamburger|burger|hot ?dog|sandwich) (?:buns?|rolls?)"),
    ("bread", "whole_wheat", "slice", r"whole[- ](?:wheat|grain) (?:sandwich )?bread"),
    ("bread", "sourdough", "slice", r"sourdough(?: bread)?"),
    ("bread", "white", "slice", r"(?:hearty |thick[- ]cut |sliced |country )*(?:white |italian )?(?:sandwich )?bread"),
    ("bread", "rye", "slice", r"(?:marbled? |dark |light )?rye(?: bread)?"),
    ("pasta", "whole_wheat", "", r"whole[- ]wheat (?:pasta|spaghetti|penne|linguine|fettuccine|rotini)"),
    ("pasta", "regular", "", r"(?:dry |dried )?(?:pasta|spaghetti|penne|rigatoni|ziti|linguine|fettuccine|fusilli|rotini|bucatini|tagliatelle|farfalle"
                             r"|angel hair|cavatappi|orecchiette|gemelli|pappardelle)(?: rigate| pasta| noodles)?"),
    ("pasta", "regular", "small", r"(?:dry |dried )?(?:elbow )?macaroni(?: pasta)?|(?:pasta )?shells|ditalini|orzo"),
    ("cream", "heavy", "", r"(?:heavy|whipping|heavy whipping|double) cream"),
    ("cream", "half_half", "", r"half[- ]and[- ]half(?: cream)?"),
    ("chicken", "breast", "", r"(?:boneless,? )?(?:skinless,? )?(?:boneless )?chicken breasts?(?: halves| meat| fillets?| cutlets?| tenders?)?"),
    ("chicken", "thigh", "", r"(?:boneless,? )?(?:skinless,? )?(?:boneless )?chicken thighs?(?: meat| fillets?)?"),
    ("sour_cream", "light", "", r"(?:light|reduced[- ]fat|low[- ]fat) sour cream"),
    ("sour_cream", "regular", "", r"(?:full[- ]fat )?sour cream"),
    ("mayo", "light", "", r"(?:light|reduced[- ]fat|low[- ]fat) mayo(?:nnaise)?"),
    ("mayo", "vegan", "", r"vegan mayo(?:nnaise)?"),
    ("mayo", "regular", "", r"(?:full[- ]fat )?mayo(?:nnaise)?"),
    ("tortilla", "corn", "", r"(?:small |yellow |white |street |taco[- ]size )*corn tortillas?"),
    ("tortilla", "whole_wheat", "", r"whole[- ]wheat (?:flour )?tortillas?"),
    ("tortilla", "flour", "", r"(?:small |medium |large |soft |burrito[- ]size |taco[- ]size )*(?:flour )?tortillas?"),
    ("cheddar", "reduced", "", r"(?:reduced[- ]fat|light|low[- ]fat) (?:sharp |mild )?cheddar(?: cheese)?"),
    ("cheddar", "regular", "", r"(?:shredded |grated )?(?:extra[- ]sharp |sharp |mild |medium |white |yellow |aged )*cheddar(?: cheese)?"),
    ("mozzarella", "reduced", "", r"(?:low[- ]moisture )?part[- ]skim (?:low[- ]moisture )?mozzarella(?: cheese)?"),
    ("mozzarella", "regular", "", r"(?:shredded |grated )?(?:low[- ]moisture |whole[- ]milk )*mozzarella(?: cheese)?"),
    ("ground_beef", "b93", "", r"(?:extra[- ]lean|9[3-6](?:%|/\d+)(?: lean)?) ground beef"),
    ("ground_beef", "b90", "", r"(?:lean|90(?:%|/10)(?: lean)?) ground beef"),
    ("ground_beef", "turkey", "", r"(?:lean |9[0-9](?:%|/\d+)(?: lean)? )?ground turkey"),
    ("ground_beef", "chicken", "", r"ground chicken"),
    ("ground_beef", "b80", "", r"(?:8[05](?:%|/\d+)(?: lean)? )?ground (?:beef|chuck)(?: 8[05](?:%|/\d+)(?: lean)?)?"),
    ("bacon", "turkey", "", r"turkey bacon"),
    ("bacon", "pork", "", r"(?:thick[- ]cut |center[- ]cut |applewood[- ]smoked |smoked |hickory[- ]smoked |streaky )*bacon"),
    ("egg", "whole", "", r"(?:large |medium |whole |fresh )*eggs?"),
]
_FIND_RE = [(g, own, v, re.compile(p)) for g, own, v, p in _FIND]


def find(item: str, prep: str = "", kind: str = "") -> Optional[tuple[str, str, str]]:
    """(group, the recipe's own choice, variant) of an ingredient, or None. The whole name has to be it: buttermilk,
    peanut butter, powdered sugar, egg yolks and a can of coconut milk are other things. kind = the kind picked for it ('2%')."""
    if kind and (hit := find(f"{kind} {item}", prep)):
        return hit
    name = re.sub(r"\s+", " ", clean_item(item).lower()).strip()
    for g, own, v, p in _FIND_RE:
        if p.fullmatch(name):
            note = f"{item} {prep}".lower()
            if g == "rice" and v == "raw":
                if re.search(r"\b(sushi|short[- ]grain|arborio|glutinous|sticky|wild)\b", note):
                    return None
                own = next((k for k in ("jasmine", "basmati", "brown") if k in note), own)
                if re.search(r"\b(cooked|leftover|steamed|day[- ]old)\b", note) and "uncooked" not in note:
                    v = "cooked"
            if g == "pasta" and re.search(r"\b(lasagn[ae]|manicotti|cannelloni|jumbo)\b", note):
                return None
            if g == "tortilla" and "corn" in prep.lower() and own == "flour":
                own = "corn"
            if g == "milk" and re.search(r"\b(powder|powdered|dry|canned|condensed|evaporated)\b", note):
                return None
            if g == "ground_beef" and own == "b80" and (m := re.search(r"\b(9\d)\s*(?:%|/)", note)):
                own = "b93" if int(m.group(1)) >= 92 else "b90"
            return g, own, v
    return None


# ---------------------------------------------------------------- what sort of recipe it is

_BAKED_TITLE = re.compile(
    r"\b(cupcakes?|muffins?|cookies?|brownies?|blondies?|pancakes?|flapjacks|waffles?|biscuits?|scones?|crepes?|dou?gh?nuts?|croissants?|"
    r"pastry|pastries|cobbler|shortcakes?|shortbread|popovers?|churros?|babka|brioche|bagels?|pretzels?|focaccia|naan|flatbread|dough|"
    r"macarons?|macaroons?|biscotti|eclairs?|profiteroles?|strudel|pie|pies|tarts?|galette|gingerbread|corn ?bread|beignets?|fritters?|"
    r"(?<!crab )(?<!rice )(?<!fish )(?<!salmon )(?<!potato )(?<!shrimp )cakes?|(?<!garlic )(?<!meat )(?<!on )(?<!with )(?<!and )breads?|(?<!meat )loaf|bars|pizza)\b")
_BINDS_TITLE = re.compile(r"\b(muffins?|quick breads?|(?:banana|zucchini|pumpkin|carrot|apple|date|nut|lemon) (?:\w+ )?(?:bread|loaf)|corn ?bread|"
                          r"pancakes?|brownies?|blondies?|bars|cookies?)\b")
_NOT_BINDS_TITLE = re.compile(r"\b(souffl[eé]|japanese|fluffy|dutch baby|german|crepes?|macarons?|meringues?|sugar cookies?|cut-?out|roll-?out|biscotti|angel|chiffon|sponge|"
                              r"cheesecake|custard|lemon bars|ice cream|pudding|granola|scallion|potato|kimchi|savou?ry|korean|egg|pie|cake|sandwich|cookie dough|rolls?|yeast|flourless)\b")
_SET_MILK = re.compile(r"\b(custards?|flan|cr[eè]me (?:br[uû]l[eé]e|caramel|anglaise|p[aâ]tissi[eè]re)|panna cotta|puddings?|cheesecakes?|quiches?|mousse|ice cream|gelato|"
                       r"pastry cream|eggnog|ricotta|paneer|queso fresco|yogurt|dulce de leche|tres leches|fudge|caramels?|souffl[eé]s?|kheer|atole|clafoutis|"
                       r"cream pie|homemade cheese|fried milk|dalgona milk)\b")
_DRINK = re.compile(r"\b(latte|cappuccino|coffee|espresso|cortado|macchiato|mocha|smoothie|shake|milkshake|tea|chai|cocoa|hot chocolate|lemonade|frappe|cocktail)\b")
_COLD = re.compile(r"\b(iced|cold|frozen|frappe|smoothie|shake|milkshake|dalgona|lemonade|limeade|agua fresca|soda|cooler)\b")
_ABOUT_BREAD = re.compile(r"\b(garlic bread|french toast|bread pudding|stuffing|dressing|bruschetta|crostini|croutons?|panzanella|strata|toast points|bread ?crumbs?|"
                          r"(?:cheesy|pull[- ]apart|monkey|texas) (?:bread|toast)|pizza)\b")
_ABOUT_RICE = re.compile(r"\b(rice pudding|risotto|sushi|maki|nigiri|onigiri|musubi|horchata|paella|arancini|congee|jook|juk|porridge|rice cakes?|mochi|bibimbap|kimbap|gimbap|"
                         r"arroz con leche|biryani|pilaf|jambalaya|dirty rice|tahdig|rice balls?|rice krispies?)\b")
_ON_BREAD = re.compile(r"\b(sandwich(?:es)?|open[- ]faced|clubs?|blts?|melts?|panini|grilled cheese|croque|monte cristo|reubens?|toasts?|po'? ?boys?|subs?|hoagies?|heros?|"
                       r"grinders?|burgers?|cheesesteaks?|torta|chipped beef|french dip|philly|cubano?|toasties?|smorrebrod)\b")
_HOT_BREAD = re.compile(r"\b(grilled cheese|reubens?|panini|melts?|croque|monte cristo|cubano?|cheesesteaks?|toasties?|toasts?|pressed|sloppy joes?|french dip|chipped beef|hot open[- ]faced|gravy)\b")
_BIG_TORTILLA = re.compile(r"\b(burritos?|wraps?|chimichangas?|crunchwraps?|roll-?ups|pinwheels)\b")
_COOKED_TORTILLA = re.compile(r"\b(quesadillas?|enchiladas?|chimichangas?|burritos?|flautas?|taquitos?|tostadas?|chips|nachos|tortilla soup|casserole|chilaquiles|migas|pizza|"
                              r"crunchwraps?|baked|fried|dorados|birria|lasagna|quesabirria|roll-?ups|pinwheels|huevos rancheros|bowls?|salad)\b")
_FRIED_TORTILLA = re.compile(r"\b(chips|nachos|tortilla soup|chilaquiles|tostadas?|migas|taquitos?|flautas?|chimichangas?|dorados|churros?|shells)\b")
_CANDY = re.compile(r"\b(caramels?|candy|candied|brittle|toffee|fudge|praline|marshmallows?|meringues?|macarons?|jam|jelly|jell[- ]?o|preserves?|syrup|no-?bake|frosting|icing|"
                    r"glaz(?:e|ed)|ganache|lollipops?|cotton candy|dulce de leche|flan|brul[eé]e|br[uû]l[eé]e|curd|sorbet|ice cream|gelato|granita|pickle[sd]?|kimchi$|kombucha|simple syrup|gastrique|honeycomb)\b")
_CANDY_STEP = re.compile(r"\b(amber|candy thermometer|soft[- ]ball|hard[- ]crack|caramelize the sugar|sugar (?:has )?(?:melts?|melted|caramelize[sd]?)|melt the sugar|until golden brown and melted)\b")
_EMULSION = re.compile(r"\b(hollandaise|b[eé]arnaise|beurre|brown(?:ed)? butter|compound butter|garlic butter|herb butter|honey butter|cookie butter|butter ?cream|butter board|"
                       r"buttered popcorn|butter cookies|kiev|scampi butter|caramel|toffee|popcorn|clarified|lobster rolls?)\b")
_EMULSION_STEP = re.compile(r"\b(brown(?:ed|ing)? (?:the )?butter|butter (?:is |has |turns |until )?(?:deeply |lightly )?brown(?:s|ed)|butter (?:foams and )?(?:smells )?nutty|"
                            r"(?:cube|knob|tablespoon|piece|bit)s? (?:of (?:cold )?butter )?at a time|cold butter|mount(?:ed)? (?:with|the)|emulsif|cut in the butter|cream (?:together )?the butter)\b")
_WHIPPED = re.compile(r"\b(whipp?ed|whip|peaks|float|dollop|topping|spoon the cream over|back of a spoon)\b")
_BREADED = re.compile(r"\b(parm(?:esan|igiana)?|schnitzel|katsu|cordon bleu|kiev|nuggets?|tenders?|fingers|fried chicken|milanese|cutlets?|popcorn chicken|breaded|crispy|karaage|"
                      r"stuffed|roulade|saltimbocca|francese|piccata|marsala|wellington|rolled|jerky|chicken salad|noodle soup|stock|broth|sausage|dumplings?|pot ?pie|sandwich(?:es)?|burgers?)\b")
_LONG_COOK = re.compile(r"\b(slow cooker|crock ?-?pot|braise[ds]?|braising|pressure cook(?:er)?|instant pot|smoker|shred(?:ded)?|poach(?:ed)?|pulled)\b")
_SMALL_PIECES = re.compile(r"\b(cubed?|cubes|strips?|bite[- ]size(?:d)?|chunks?|pieces|diced?|thin(?:ly)?[- ]slic(?:ed|es)|sliced|skewers?|kebabs?|stir[- ]?fr(?:y|ied))\b")
_ASIDE = re.compile(r"\b(egg ?wash|wash|brush(?:ing)?|breading|dredg(?:e|ing)|coating|sealing|seal|glaz(?:e|ing)|sprinkl(?:e|ing)|dusting|rolling|garnish|topping|frosting|icing|streusel|crumble|"
                    r"greas(?:e|ing)|for the pan|crust|cinnamon sugar|pastry cream|filling|meringue|custard|syrup|separated|yolks?|whites?|beaten for)\b")
_YEAST = re.compile(r"\byeast\b")
_LEAVEN = re.compile(r"\b(baking (?:powder|soda)|yeast|self[- ]rising flour)\b")
_CUPS = {"cup": 1.0, "cups": 1.0, "tbsp": 1 / 16, "tsp": 1 / 48}


def _amount_cups(i: dict) -> float:
    """About how many cups of flour a row is (120 g a cup)."""
    n = units._last_num(re.sub(r"[^\d./ -]", "", str(i.get("qty") or "")).strip()) or 0
    u = units.canon(i.get("unit") or "") or ""
    return n * {"cup": 1, "tbsp": 1 / 16, "tsp": 1 / 48, "g": 1 / 120, "oz": 28.35 / 120, "lb": 453.6 / 120, "kg": 1000 / 120}.get(u, 0)


MAX_STEPS, MAX_SENTENCE = 15_000, 400  # characters


def about(r: dict) -> dict:
    """What the rules need to know about a recipe, from its title, category, ingredients and steps."""
    title = re.sub(r"[^\w%&'’ -]+", " ", (r.get("title") or "").lower())
    cat = (r.get("category") or "").lower()
    rows = [i for i in r.get("ingredients") or [] if not i.get("is_alt")]
    names = [clean_item(i.get("item") or "").lower() for i in rows]
    all_names = " | ".join(names)
    steps = " ".join((s.get("text") if isinstance(s, dict) else str(s)) or "" for s in r.get("steps") or []).lower()[:MAX_STEPS]
    # The rules look for words that stand in one sentence. Without a full stop in it a long text would keep them busy for
    # minutes, and the whole server with them.
    steps = ".".join(s[n:n + MAX_SENTENCE] for s in steps.split(".") for n in range(0, len(s) or 1, MAX_SENTENCE))
    flour = sum(_amount_cups(i) for i, n in zip(rows, names) if re.search(r"\b(flour|cornmeal|bisquick|pancake mix|cake mix)\b", n) and "tortilla" not in n)
    leaven, yeast = bool(_LEAVEN.search(all_names)), bool(_YEAST.search(all_names)) and "nutritional" not in all_names
    drink = cat in ("drinks", "cocktails", "smoothies") or (not flour and bool(_DRINK.search(title)))
    bakery = not drink and (cat == "baking" or bool(_BAKED_TITLE.search(title)) and (flour >= .25 or cat == "desserts"))
    baked = bakery or not drink and flour >= .75 and (leaven or yeast or cat == "desserts")  # a batter or a dough in it
    return {"title": title, "cat": cat, "rows": rows, "names": names, "all": all_names, "steps": steps, "flour": flour, "leaven": leaven, "yeast": yeast,
            "drink": drink, "bakery": bakery, "baking": baked, "dessert": cat == "desserts" and not baked,
            "place": "drink" if drink else "baking" if baked else "dessert" if cat == "desserts" else "savoury"}


# ---------------------------------------------------------------- where each group is offered

def _all(group: str, *drop: str) -> list[str]:
    """The group's choices without those tags (or keys)."""
    return [c["key"] for c in GROUPS[group]["choices"] if not c["tags"] & set(drop) and c["key"] not in drop]


def _row_text(i: dict) -> str:
    return f"{i.get('section') or ''} {i.get('prep') or ''} {i.get('item') or ''}".lower()


def _milk(a, rows, own, variant):
    if _SET_MILK.search(a["title"]) or re.search(r"\b(pudding mix|gelatin|rennet|condensed milk)\b", a["all"]) or \
            any(re.search(r"\b(custard|pastry cream|pudding|coating)\b", _row_text(i)) for i in rows) or \
            "french toast" not in a["title"] and re.search(r"\b(pastry cream|custard|pudding)\b", a["steps"]):
        return []
    if a["place"] in ("drink", "dessert") or re.search(r"\b(oatmeal|oats|porridge|cereal|chia|granola|a[cç]a[ií])\b", a["title"]):
        return _all("milk")
    return _all("milk", "sweet", "rich") if a["baking"] else _all("milk", "sweet")


def _butter(a, rows, own, variant):
    if a["baking"] or a["dessert"] or a["drink"] or _EMULSION.search(a["title"]) or _EMULSION_STEP.search(a["steps"]) or \
            any(re.search(r"\b(hollandaise|b[eé]arnaise|beurre blanc|candied|caramel)\b", _row_text(i)) for i in rows):
        return []
    # a dish named after its butter keeps something like butter ('butter chicken' is only a name)
    return _all("butter", *(["olive_oil"] if re.search(r"\bbutter\b(?! chicken)", a["title"]) else []))


def _sugar(a, rows, own, variant):
    text = " ".join(_row_text(i) for i in rows)
    if _CANDY.search(a["title"]) or not a["drink"] and _CANDY_STEP.search(a["steps"]) or re.search(r"\b(amber|caramelize the sugar)\b", a["steps"]) or \
            re.search(r"\b(candied|caramel|syrup|rim|cinnamon sugar)\b", text) or \
            re.search(r"\b(whip|whisk|beat)[^.]*\bsugar\b[^.]*\b(foam\w*|thick|pale|fluffy|peaks|stiff|light)\b|\bsugar foam\b|\bpeaks\b", a["steps"]) and not a["baking"]:
        return []
    if a["baking"]:
        plain = own == "white" and not re.search(r"\b(angel|sponge|chiffon|meringue|macaron|white cake|vanilla cake)\b", a["title"]) and \
            not re.search(r"\b(egg whites|peaks)\b", a["all"] + a["steps"]) and not any(_ASIDE.search(_row_text(i)) for i in rows)
        return ["brown"] if plain else []
    if a["dessert"] or a["yeast"] or re.search(r"\b(cur(?:e|ed|ing)|brine[ds]?|eggnog)\b", a["title"]):
        return []
    if own in ("honey", "maple"):  # a syrup for a syrup: spoonfuls of dry sugar aren't the same thing
        return [] if re.search(r"\b(honey|maple)\b", a["title"]) else ["honey", "maple"]
    if own == "brown" and "brown sugar" in a["title"]:
        return []
    drop = {"zero"} if "caramel" in a["steps"] else set()
    if re.search(r"\b(rub|spice mix|seasoning mix|dry)\b", text) or re.search(r"\b(spice|dry) (?:mix|rub)\b|\brub (?:the|it|all)\b[^.]*\brub\b", a["steps"]):
        drop |= {"honey", "maple"}  # a dry rub has to stay dry
    return _all("sugar", *drop)


def _rice(a, rows, own, variant):
    if _ABOUT_RICE.search(a["title"]) or a["baking"] or a["dessert"] or a["drink"] or any(re.search(r"\b(batter|soaked|ground)\b", _row_text(i)) for i in rows) or \
            re.search(r"\b(?!steamed|white|fried|plain|perfect|cooked|and|with|over)\w+ rice$", a["title"]) and "fried rice" not in a["title"]:
        return []
    if variant == "cooked":
        return _all("rice")
    s = a["steps"]
    alone = re.search(r"\bcook (?:the )?(?:\w+ ){0,2}rice\b|rice (?:cooker|according)|serve[^.]*\b(?:rice)\b|over (?:the )?(?:\w+ )?rice\b|rice[^.]*package", s) or \
        any(re.search(r"\b(serv(?:e|ing)|side|rice)\b", (i.get("section") or "").lower() + " " + (i.get("prep") or "").lower()) for i in rows)
    in_pot = re.search(r"\brice\b[^.]*\b(broth|stock|coconut milk|tomato|sofrito|soup|seasoning)|\b(broth|stock|coconut milk|sofrito|soup)\b[^.]*\brice\b|\b(stir in|toast|add)[^.]{0,40}\brice\b", s) or \
        re.search(r"\b(soup|casserole|stuffed|one[- ]pot|skillet|yellow rice|spanish rice|mexican rice|fried rice|rice and beans|red rice)\b", a["title"])
    return _all("rice") if alone and not in_pot else _all("rice", "time", "plain")


def _bread(a, rows, own, variant):
    if a["bakery"] or a["dessert"] or _ABOUT_BREAD.search(a["title"]) or variant == "slice" and not _ON_BREAD.search(a["title"]):
        return []
    if any(re.search(r"\b(crumbs?|cubed?|cubes|torn|soak(?:ed)?|crusts? removed|processed|ground|blended|stale|for dipping|croutons?)\b", _row_text(i)) for i in rows) or \
            re.search(r"\b(soak the bread|bread (?:cubes|crumbs)|tear the bread|crumble the bread)\b", a["steps"]) or \
            re.search(r"\b(meatballs?|meat ?loaf|soup|crab cakes?)\b", a["title"]):
        return []
    hot = _HOT_BREAD.search(a["title"]) or variant == "slice" and re.search(r"\b(toast|grill|griddle|butter)[^.]*\b(bread|sandwich|slices)\b", a["steps"])
    return _all("bread", *(["cold"] if hot else []))


def _pasta(a, rows, own, variant):
    if a["dessert"] or a["baking"]:
        return []
    # zucchini noodles only where the pasta is boiled on its own and tossed in a sauce, not baked, in a soup or cooked in the sauce
    wet = variant == "small" or re.search(r"\b(bake[ds]?|casserole|soup|salad|mac(?:aroni)?|one[- ]pot|lasagna|stuffed|skillet|carbonara|instant pot|goulash|ziti|chili|pastitsio|pilaf|fagioli)\b", a["title"]) or \
        re.search(r"\b(?:bake|oven)\b[^.]*\b(?:pasta|casserole|baking dish)\b|\b(?:pasta|casserole)\b[^.]*\b(?:bake|oven)\b", a["steps"]) or any(re.search(r"\b(ditalini|orzo|elbows?|small shells|acini)\b", _row_text(i)) for i in rows) or \
        not re.search(r"\b(boil|cook)\b[^.]*\b(water|al dente|package|pasta|spaghetti|penne|linguine|fettuccine|noodles)\b|\bal dente\b", a["steps"])
    return _all("pasta", *(["boiled"] if wet else []))


def _cream(a, rows, own, variant):
    if a["baking"] or a["dessert"] or re.search(r"\b(custard|flan|panna cotta|mousse|eggnog|ice cream|whipped|(?:whipped|homemade) butter|ganache|truffles?|caramel|quiches?|frittata|vienna|irish coffee)\b", a["title"]) or \
            any(_WHIPPED.search(_row_text(i)) for i in rows) or re.search(r"\b(whip|whipped|whisk|peaks)\b[^.]*\bcream\b[^.]*\b(thick\w*|soft|stiff|until)|\b(whip|whipped)\b[^.]*\bcream\b|\bcream\b[^.]*\b(peaks|whipp?ed|whip|thickens? slightly|float)", a["steps"]):
        return []
    return ["heavy", "half_half"] if a["drink"] else _all("cream")


def _chicken(a, rows, own, variant):
    text = a["title"] + " " + " ".join(_row_text(i) for i in rows)
    if re.search(r"\b(bone[- ]in|skin[- ]on|cooked|rotisserie|shredded cooked|ground|canned)\b", " ".join(_row_text(i) for i in rows)) or \
            re.search(r"\b(stuffed|cordon bleu|kiev|roulade|wings?|whole|roll-?ups|jerky|turkey)\b", a["title"]) or a["baking"] and "pie" in a["title"]:
        return []
    small = _SMALL_PIECES.search(text) or re.search(r"\b(cut|slice|dice|cube)[^.]*\b(chicken|breasts?|thighs?|meat)\b[^.]*\b(strips|cubes|pieces|chunks|slices|bite)", a["steps"])
    quick = small and not _BREADED.search(a["title"]) and not _LONG_COOK.search(a["title"] + " " + a["steps"]) and \
        not re.search(r"\b(breadcrumbs?|panko|buttermilk|sausage)\b", a["all"]) and not re.search(r"\b(soup|stew|chili|gumbo|casserole|bake|pot pie|salad|biryani|crepes?|pizza)\b", a["title"])
    return _all("chicken") if quick else ["breast", "thigh", "turkey"]


def _sour_cream(a, rows, own, variant):
    return [] if a["bakery"] or a["dessert"] or a["drink"] or re.search(r"\b(sour cream|cheesecake)\b", a["title"]) else _all("sour_cream")


def _mayo(a, rows, own, variant):
    if a["bakery"] or a["dessert"] or re.search(r"\b(mayo(?:nnaise)?|aioli)\b", a["title"]):
        return []
    hot = re.search(r"\bmayo(?:nnaise)?\b[^.]*\b(outsides?|griddle|broil|bake)\b|\b(outsides?)\b[^.]*\bmayo(?:nnaise)?\b", a["steps"]) or \
        re.search(r"\b(dip|baked?|broiled|volcano|grilled cheese|casserole)\b", a["title"])
    return _all("mayo", *(["cold"] if hot else []))


def _tortilla(a, rows, own, variant):
    if _FRIED_TORTILLA.search(a["title"]) or re.search(r"\b(fry|deep[- ]fry|cut)[^.]*\btortillas?\b[^.]*\b(crisp|strips|triangles|wedges|golden)", a["steps"]) or a["bakery"] or a["dessert"]:
        return []
    drop = (["cold"] if _COOKED_TORTILLA.search(a["title"]) or re.search(r"\b(roll|fold|sear|bake)[^.]*\btortillas?\b", a["steps"]) else []) + \
        (["small"] if _BIG_TORTILLA.search(a["title"]) or any(re.search(r"\b(large|burrito|1[0-4][- ]?(?:inch|in\b|\"))", _row_text(i)) for i in rows) else [])
    return _all("tortilla", *drop)


def _cheese(group):
    def rule(a, rows, own, variant):
        if a["bakery"] and "pizza" not in a["title"] or a["dessert"] or re.search(r"\b(sticks?|fried cheese|cheese (?:ball|crisps?|curds?)|caprese|beer cheese|fondue|pimento cheese|poppers?)\b", a["title"]) or \
                any(re.search(r"\b(fresh|pearls?|ball|sticks?|smoked|burrata|curds?|cubed?)\b", _row_text(i)) for i in rows):
            return []
        melts = re.search(r"\b(mac|macaroni|queso|sauce|grilled cheese|quesadillas?|melts?|pizza|dip|panini|cheesesteaks?|calzones?|stromboli|lasagna|parm(?:esan|igiana)?|soup|casserole|baked?|enchiladas?|nachos)\b", a["title"]) or \
            re.search(r"\b(melt(?:s|ed|ing)?|bubbly|broil)\b", a["steps"])
        return _all(group, *(["unmelted"] if melts else []))
    return rule


def _ground_beef(a, rows, own, variant):
    if re.search(r"\b(tartare|jerky|sausage|dumplings?|potstickers?|wontons?|smash)\b", a["title"]):
        return ["b80", "b90", "b93"] if own.startswith("b") else []
    return _all("ground_beef")


def _bacon(a, rows, own, variant):
    if a["bakery"] and "pizza" not in a["title"] or a["dessert"] or re.search(r"\b(bacon (?:jam|dressing|fat|grease)|candied|bacon[- ]wrapped|wrapped)\b", a["title"]) or re.search(r"\bwrap[^.]*\bbacon\b", a["steps"]):
        return []
    return _all("bacon")


def _egg(a, rows, own, variant):
    """Only where the eggs just hold it together: a quick bread, muffin, pancake, brownie, bar or cookie with flour in it and
    one or two whole eggs, all of them in the batter."""
    if not a["baking"] or a["yeast"] or a["flour"] < .4 or not _BINDS_TITLE.search(a["title"]) or _NOT_BINDS_TITLE.search(a["title"]):
        return []
    if any(re.search(r"\b(egg|yolk|white)s?\b", n) and not find(n) for n in a["names"]) or any(_ASIDE.search(_row_text(i)) for i in rows):
        return []
    if re.search(r"\b(peaks|separate the eggs|egg whites|egg wash|yolks?|eggs[^.]*\b(?:pale|tripled|doubled|thick)|ribbons?|custard|cream cheese filling)\b", a["steps"]):
        return []
    if re.search(r"\b(cream cheese|pudding mix|gelatin)\b", a["all"]):
        return []
    n = sum(units._last_num(str(i.get("qty") or "")) or 9 for i in rows)
    return _all("egg") if 0 < n <= 2 else []


RULES = {"milk": _milk, "butter": _butter, "sugar": _sugar, "rice": _rice, "bread": _bread, "pasta": _pasta, "cream": _cream, "chicken": _chicken,
         "sour_cream": _sour_cream, "mayo": _mayo, "tortilla": _tortilla, "cheddar": _cheese("cheddar"), "mozzarella": _cheese("mozzarella"),
         "ground_beef": _ground_beef, "bacon": _bacon, "egg": _egg}


def offers(r: dict) -> dict[str, dict]:
    """The rows of a recipe with ready swaps: {ingredient key: {group, own, variant, place, choices: [key], rows: [row]}}.
    A swap changes every row with that name, so all of them have to be fine with it."""
    a, by_key = about(r), {}
    for i in a["rows"]:
        k = clean_item(i.get("item") or "").lower()
        if k:
            by_key.setdefault(k, []).append(i)
    out = {}
    for k, rows in by_key.items():
        hits = {find(i.get("item") or "", i.get("prep") or "", i.get("variety") or "") for i in rows}
        if len(hits) != 1 or None in hits:
            continue
        g, own, variant = hits.pop()
        choices = [c for c in RULES[g](a, rows, own, variant) if c != own and by(CHOICES[f"{g}/{c}"]["food"], variant or "raw")]
        if choices:
            out[k] = {"group": g, "own": own, "variant": variant, "place": "cold" if a["drink"] and _COLD.search(a["title"]) else a["place"], "choices": choices, "rows": rows}
    return out


# ---------------------------------------------------------------- amounts a cook can measure

_FRACS = [(0, ""), (.25, "1/4"), (1 / 3, "1/3"), (.5, "1/2"), (2 / 3, "2/3"), (.75, "3/4")]
_HALVES = [(0, ""), (.25, "1/4"), (.5, "1/2"), (.75, "3/4")]


def _near(n: float, fracs) -> tuple[float, str]:
    """The nearest amount with one of those fractions, and how it's written: 1.3 -> (1.333, '1 1/3')."""
    v, w, f = min(((w + f, w, t) for w in (int(n), int(n) + 1) for f, t in fracs), key=lambda x: (abs(x[0] - n), x[0]))
    return v, " ".join(x for x in (str(w) if w else "", f) if x)


def volume(tsp: float) -> tuple[str, str]:
    """Teaspoons -> a measure with ordinary cups and spoons: 18 -> ('6', 'tbsp'), 36 -> ('3/4', 'cup'). Never nothing."""
    if tsp < .19:
        return "1/8", "tsp"
    found = []
    for unit, size, fracs, least, most in (("cup", 48, _FRACS, 12, 1e9), ("tbsp", 3, [(0, ""), (.5, "1/2")], 3, 24), ("tsp", 1, _HALVES, 0, 6)):
        if least <= tsp * 1.02 and tsp <= most:
            v, text = _near(tsp / size, fracs)
            if v:
                found.append((round(abs(v * size - tsp) / tsp, 2), len(found), text, unit))
    if not found:
        v, text = _near(tsp / 3, [(0, ""), (.5, "1/2")])
        return text, "tbsp"
    _, _, text, unit = min(found)
    return text, units.unit_for(unit, text)


def weight(g: float, metric: bool = False) -> tuple[str, str]:
    """Grams -> what a shop or a kitchen scale says: 226 -> ('8', 'oz'), 680 -> ('1 1/2', 'lb'); metric stays grams."""
    if metric:
        step = 5 if g < 200 else 10
        return str(max(int(round(g / step) * step), 1)), "g"
    oz = g / 28.35
    v, text = _near(oz / 16, _HALVES) if oz >= 15.5 else _near(oz, _HALVES if oz < 4 else [(0, ""), (.5, "1/2")])
    return (text or "1/4"), "lb" if oz >= 15.5 else "oz"


def pieces(n: float) -> str:
    v, text = _near(n, [(0, ""), (.5, "1/2")])
    return text or "1/2"


_COUNT = re.compile(r"(?<![\d/.])(\d+)(?: count\b| (?:(?!in |inch |x )[\w-]+ ){0,2}(?:slices|rolls|buns|tortillas|strips|leaves)\b)", re.I)


def count_of(row: dict, variant: str, g: float) -> Optional[float]:
    """How many pieces a row given by weight is: '10 oz' tortillas '(4 tortillas, 10 in)', else by what one weighs."""
    m = _COUNT.search(row.get("prep") or "")
    if m:
        return float(m.group(1))
    hit = find(row.get("item") or "", row.get("prep") or "")
    one = PIECE_G.get("bun" if variant == "bun" else hit[0] if hit else "")
    return max(round(g / one), 1) if one and g else None


def own_label(group: str, own: str, row: dict) -> str:
    """What the recipe's own ingredient is called on the button: 'Whole', or '85% lean' when it says so itself."""
    if group == "ground_beef" and own.startswith("b") and (m := re.search(r"\b([6-9]\d)\s*(?:%|/)", f"{row.get('item')} {row.get('prep')}")):
        return f"{m.group(1)}% lean"
    c = CHOICES.get(f"{group}/{own}")
    return c["label"] if c else row.get("item") or ""


def step_text(choice: dict, kind: str, place: str, variant: str) -> str:
    v = choice["steps"].get(kind)
    if isinstance(v, dict):
        v = v.get(place) or v.get(variant)
    return v or ""
