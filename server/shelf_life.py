"""
Rough shelf lives for the Fridge tab, so nobody has to type a date.

Numbers follow the usual home-storage guidance (USDA FoodKeeper style), rounded to keep it simple:
raw poultry and ground meat 1-2 days in the fridge, months in the freezer, and so on. They are
estimates for planning, shown as "use by" hints, not food-safety guarantees.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

# (keywords, kind, where it goes when bought, days in pantry, days in fridge, days in freezer)
# Checked in order, first match wins, so the specific phrases come before the general ones.
# A keyword with '_' is a phrase ('ground_beef' -> 'ground beef'). None = not stored there.
RULES: list[tuple[str, str, str, int | None, int | None, int | None]] = [
    # These would otherwise hit a meat or vegetable rule ('chicken broth', 'black pepper', 'frozen berries').
    ("frozen ice_cream", "Frozen food", "freezer", None, 2, 240),
    # Sweets before the milk and berry rules: 'milk chocolate covered cherries' is candy, not milk.
    # Chocolate-dipped strawberries are fresh fruit, though.
    ("chocolate_covered_strawberr chocolate_dipped_strawberr", "Berries", "fridge", None, 2, None),
    ("milk_chocolate dark_chocolate white_chocolate chocolate_covered chocolate_coated candy candies candy_bar "
     "fudge toffee gummy gummies licorice", "Candy", "pantry", 270, None, None),
    ("broth stock bouillon canned can coconut_milk peanut_butter almond_butter egg_noodle cream_of",
     "Pantry", "pantry", 365, None, None),
    ("black_pepper ground_pepper red_pepper_flakes peppercorn garlic_powder onion_powder chili_powder cayenne",
     "Spices", "pantry", 730, None, None),
    ("leftover leftovers cooked meal_prep", "Leftovers", "fridge", None, 4, 90),
    ("ground_beef ground_turkey ground_pork ground_chicken ground_meat mince burger", "Ground meat", "fridge", None, 2, 120),
    ("chicken turkey poultry duck", "Raw poultry", "fridge", None, 2, 270),
    ("salmon tuna_steak cod tilapia halibut trout fish shrimp prawn scallop crab lobster mussel clam",
     "Fish & seafood", "fridge", None, 2, 180),
    ("bacon", "Bacon", "fridge", None, 7, 30),
    ("sausage chorizo bratwurst", "Sausage", "fridge", None, 2, 60),
    ("deli lunch_meat ham salami pepperoni prosciutto hot_dog", "Deli meat", "fridge", None, 5, 60),
    ("steak beef pork lamb veal roast chop ribs", "Raw meat", "fridge", None, 4, 180),
    ("tofu tempeh", "Tofu", "fridge", None, 5, 150),
    ("egg eggs", "Eggs", "fridge", None, 35, None),
    ("cream_cheese ricotta cottage feta goat_cheese fresh_mozzarella burrata mascarpone", "Soft cheese",
     "fridge", None, 10, 60),
    ("parmesan romano cheddar gouda swiss gruyere pecorino cheese", "Cheese", "fridge", None, 28, 180),
    ("heavy_cream whipping_cream half_and_half sour_cream creamer", "Cream", "fridge", None, 10, 90),
    ("yogurt yoghurt kefir", "Yogurt", "fridge", None, 14, 60),
    ("butter", "Butter", "fridge", None, 60, 270),
    ("almond_milk oat_milk soy_milk milk", "Milk", "fridge", None, 7, 90),
    ("orange_juice apple_juice juice", "Juice", "fridge", None, 10, 240),
    ("raspberr blackberr strawberr blueberr berries berry cherries cherry", "Berries", "fridge", None, 5, 300),
    ("banana", "Bananas", "pantry", 5, None, 90),
    ("avocado", "Avocado", "pantry", 4, 7, 120),
    ("tomato", "Tomatoes", "pantry", 5, 7, 60),
    ("potato sweet_potato yam onion shallot", "Potatoes & onions", "pantry", 30, None, None),
    ("garlic", "Garlic", "pantry", 60, None, None),
    ("lettuce romaine spinach arugula kale mixed_greens salad greens", "Leafy greens", "fridge", None, 5, None),
    ("parsley cilantro basil dill mint chives herb", "Fresh herbs", "fridge", None, 7, 120),
    ("mushroom", "Mushrooms", "fridge", None, 6, 240),
    ("broccoli cauliflower asparagus green_bean zucchini squash corn", "Vegetables", "fridge", None, 5, 240),
    ("pepper jalapeno cucumber celery", "Vegetables", "fridge", None, 7, 240),
    ("carrot beet cabbage radish", "Root vegetables", "fridge", None, 21, 240),
    ("apple pear", "Apples & pears", "fridge", None, 30, 240),
    ("lemon lime orange grapefruit clementine", "Citrus", "fridge", None, 21, 120),
    ("grape kiwi mango pineapple melon peach plum nectarine pomegranate", "Fruit", "fridge", None, 5, 240),
    ("ginger turmeric", "Ginger", "fridge", None, 21, 180),
    ("tortilla pita wrap", "Tortillas", "pantry", 14, 30, 180),
    ("bread bagel bun roll baguette english_muffin croissant", "Bread", "pantry", 5, None, 90),
    ("mayo mayonnaise ketchup mustard soy_sauce hot_sauce salsa pesto dressing jam jelly", "Condiments",
     "fridge", None, 180, None),
    ("salt pepper paprika cumin oregano cinnamon spice seasoning powder dried", "Spices", "pantry", 730, None, None),
    ("flour sugar baking yeast cocoa chocolate vanilla syrup honey", "Baking", "pantry", 365, None, None),
    ("rice pasta noodle oat quinoa lentil bean cereal cracker chips nut seed", "Dry goods", "pantry", 365, None, None),
    ("oil vinegar sauce marinara", "Pantry", "pantry", 365, None, None),
]

# Used when nothing matched, by grocery aisle.
AISLE_DEFAULTS = {
    "Produce": ("Produce", "fridge", None, 7, 240),
    "Meat & Seafood": ("Raw meat", "fridge", None, 2, 180),
    "Dairy & Eggs": ("Dairy", "fridge", None, 10, 90),
    "Bakery & Bread": ("Bread", "pantry", 5, None, 90),
    "Baking": ("Baking", "pantry", 365, None, None),
    "Pantry & Spices": ("Pantry", "pantry", 365, None, None),
    "Frozen": ("Frozen food", "freezer", None, 2, 240),
    "Drinks": ("Drinks", "fridge", None, 30, None),
}
DEFAULT = ("Food", "fridge", None, 7, 180)

# Not food: these leave the grocery list without going to the fridge.
NON_FOOD_AISLES = {"Household"}


def _words(name: str) -> str:
    return " " + re.sub(r"[^a-z]+", " ", name.lower()).strip() + " "


def classify(name: str, aisle: str = "") -> dict:
    """What kind of food this is and how long it keeps in each place."""
    n = _words(name)
    for words, kind, loc, pantry, fridge, freezer in RULES:
        for w in words.split():
            w = w.replace("_", " ")
            # whole word, plural allowed ('egg' matches 'eggs', not 'eggplant'); 'strawberr' style stems match anywhere
            if re.search(r"\s" + re.escape(w) + r"(s|es)?\s", n) or (w.endswith("rr") and w in n):
                return {"kind": kind, "location": loc, "pantry": pantry, "fridge": fridge, "freezer": freezer}
    kind, loc, pantry, fridge, freezer = AISLE_DEFAULTS.get(aisle, DEFAULT)
    return {"kind": kind, "location": loc, "pantry": pantry, "fridge": fridge, "freezer": freezer}


def meal() -> dict:
    """A cooked meal (a batch of chili in containers): 3-4 days in the fridge, ~3 months frozen."""
    return {"kind": "Cooked meal", "location": "fridge", "pantry": None, "fridge": 4, "freezer": 90}


def days_for(info: dict, location: str) -> int:
    d = info.get(location)
    if d is None:  # e.g. eggs in the freezer: fall back to something sensible instead of no date
        d = {"freezer": 180, "fridge": 5, "pantry": 7}[location]
    return d


def expiry(info: dict, location: str, start: date | None = None) -> str:
    return ((start or date.today()) + timedelta(days=days_for(info, location))).isoformat()


def thawed_expiry(info: dict, start: date | None = None) -> str:
    """Thawed in the fridge: raw meat and fish 1-2 days, everything else a few days at most."""
    perishable = info["kind"] in {"Ground meat", "Raw poultry", "Fish & seafood", "Raw meat", "Sausage"}
    fridge = info.get("fridge") or info.get("pantry") or 3
    return ((start or date.today()) + timedelta(days=2 if perishable else min(fridge, 4))).isoformat()


# How it was bought changes how long it keeps: frozen spinach lasts months, a bag of it days.
# key -> (label, where it goes, days in pantry, days in fridge, days in freezer); None = keep the food's own number.
# Fridge days for a can or jar are for once it's opened.
PACKAGES: dict[str, tuple[str, str | None, int | None, int | None, int | None]] = {
    "fresh": ("Fresh / loose", None, None, None, None),
    "bag": ("Bag", None, None, None, None),
    "frozen": ("Frozen pack", "freezer", None, 3, 240),
    "can": ("Can", "pantry", 730, 4, 60),
    "jar": ("Jar / bottle", "pantry", 365, 30, None),
    "box": ("Box / dry", "pantry", 365, None, None),
}


# Days it keeps once opened (in the fridge; a pantry jar of condiment too), by kind. Kinds not listed
# don't change when opened (raw meat, produce, bread, spices...). A can or jar uses its package's fridge
# days, which are for once it's opened. Opening only ever brings the use-by date closer.
OPENED_DAYS = {
    "Yogurt": 7, "Milk": 7, "Cream": 7, "Juice": 7, "Soft cheese": 7, "Dairy": 7, "Cheese": 21,
    "Deli meat": 5, "Bacon": 7, "Tofu": 4, "Condiments": 60, "Drinks": 5,
}
# By name first, for foods inside a broad kind ('Pantry' is broth but also oil): (keywords, days).
OPENED_WORDS = [
    ("broth stock bouillon coconut_milk cream_of", 4),
    ("marinara pasta_sauce tomato_sauce salsa pesto hummus alfredo", 7),
]


def opened_days(info: dict, package: str = "", name: str = "") -> int | None:
    """How long it keeps once opened; None = opening doesn't change it."""
    n = _words(name)
    for words, days in OPENED_WORDS:
        if any(re.search(r"\s" + re.escape(w.replace("_", " ")) + r"(s|es)?\s", n) for w in words.split()):
            return days
    if package in ("can", "jar"):
        return PACKAGES[package][3]
    return OPENED_DAYS.get(info.get("kind", ""))


def capped(exp: str | None, info: dict, package: str, location: str, opened: str | None, name: str = "") -> str | None:
    """exp, brought forward to opened + the opened days (never later; the freezer doesn't count)."""
    days = opened_days(info, package, name) if opened and location != "freezer" else None
    if days is None:
        return exp
    cap = (date.fromisoformat(opened[:10]) + timedelta(days=days)).isoformat()
    return min(exp, cap) if exp else cap


def guess_package(name: str) -> str:
    """'Frozen peas' -> frozen, 'canned tuna' -> can; '' when the name doesn't say."""
    n = _words(name)
    if re.search(r"\sfrozen\s", n):
        return "frozen"
    if re.search(r"\s(canned|can|cans|tinned)\s", n):
        return "can"
    if re.search(r"\s(jar|jarred|bottle|bottled)\s", n):
        return "jar"
    if re.search(r"\s(bag|bagged)\s", n):
        return "bag"
    return ""


def with_package(info: dict, package: str) -> dict:
    """The food's shelf life adjusted for its packaging (unchanged for '' / fresh / bag)."""
    p = PACKAGES.get(package or "")
    if not p or p[1] is None and p[2:] == (None, None, None):
        return info
    _, loc, pantry, fridge, freezer = p
    out = dict(info)
    if loc:
        out["location"] = loc
    for k, v in (("pantry", pantry), ("fridge", fridge), ("freezer", freezer)):
        if v is not None:
            out[k] = v
    return out
