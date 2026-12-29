"""
Generic foods the USDA list lacks, for the ready swap choices (server/swaps.py): carton milks, a sourdough slice,
chickpea pasta, low-carb tortillas... Shared by every household, no brand names. init_db calls `seed` at every start:
each food is added once (meta `seeded_foods` remembers it, so one that's taken away stays away) and a row that is
already there is never changed.

Where the numbers come from (read 2026-12-29):
- oat milk, unsweetened: USDA FoodData Central, Foundation food 2257046 (lab analysis); saturated fat from the survey
  food 2705412. It keeps its USDA id, so an import of that list finds it.
- cashew, macadamia, pea and hemp milk: the Vegetarian Resource Group's comparison tables of US carton labels
  (vrg.org/nutrition: nut-milks-2024-table.pdf, grain-and-pea-milks-2024-table.pdf) and the labels themselves; an
  average where there is more than one. Values no label gave are left out.
- barista oat milk and the two ultra-filtered milks: the average of two US labels each.
- sourdough: USDA 172675 (French or Vienna, includes sourdough), with a 45 g slice instead of its 139 g one.
- chickpea pasta, low-carb tortilla, plant-based ground meat, plant-based shredded cheese: the average of
  several US labels each.
- zero-calorie sweetener that measures like sugar: the label values of monk fruit and erythritol blends (4 g of carbs a
  teaspoon that aren't used for energy).
"""

from __future__ import annotations

import json

SOURCE = "average"  # source of all but the USDA one; app.py ranks it after USDA and never matches it by accident
_KEYS = ("kcal", "protein_g", "carbs_g", "fat_g", "sugar_g", "added_sugar_g", "sat_fat_g", "fiber_g", "sodium_mg",
         "cholesterol_mg", "potassium_mg")
_CARTON = "½ gal (64 fl oz) carton · 1 qt (32 fl oz) shelf-stable"
_CUP = (("1 cup", 240), ("1 fl oz", 30), ("1 tbsp", 15))


def _food(sid, name, about, group, serving, g, vals, portions, package="", source=SOURCE, per100=False):
    """vals: _KEYS in order, for one serving of g grams (per 100 g with per100); None = not known."""
    v = dict(zip(_KEYS, vals))
    p100 = {k: round(x if per100 else x * 100 / g, 3) for k, x in v.items() if x is not None}
    one = {k: round(x * g / 100 if per100 else x, 1) for k, x in v.items() if x is not None}
    return {"source": source, "source_id": sid, "name": name, "description": about, "food_group": group,
            "serving": serving, "serving_g": g, "package": package, "per100": json.dumps(p100),
            "portions": json.dumps([{"label": a, "g": b} for a, b in (*portions, ("100 g", 100))]), **one}


FOODS = [
    _food("2257046", "Oat milk, unsweetened", "Mild and a little sweet from the oats. Good on cereal and in coffee.",
          "Drinks", "1 cup", 240, (48.3, 0.797, 5.1, 2.75, 2.32, 0, 0.187, 0, 42, 0, 148), _CUP, _CARTON, "usda", True),
    _food("oat milk, barista style|", "Oat milk, barista style",
          "Richer oat milk made to foam and stay smooth in hot coffee.",
          "Drinks", "1 cup", 240, (145, 2.5, 17.5, 7.5, 5, 5, 0.8, 2, 100, 0, 395), _CUP, _CARTON),
    _food("cashew milk, unsweetened|", "Milk, cashew, unsweetened",
          "Thin and creamy, with a mild nut taste. Foams less than oat or dairy milk.",
          "Drinks", "1 cup", 240, (37, 0.7, 1.3, 3.2, 0, 0, None, 0, 112, 0, None), _CUP, _CARTON),
    _food("macadamia milk, unsweetened|", "Milk, macadamia, unsweetened",
          "Buttery and smooth, close to half milk and half water in body.",
          "Drinks", "1 cup", 240, (50, 1, 1, 4.5, 0, 0, 1, 0, 105, 0, None), _CUP, _CARTON),
    _food("pea milk, unsweetened|", "Milk, pea, unsweetened", "Made from yellow peas. Thick and creamy, and it foams well.",
          "Drinks", "1 cup", 240, (75, 8, 0.5, 4.3, 0, 0, 0.5, 0, 120, 0, 450), _CUP, _CARTON),
    _food("hemp milk, unsweetened|", "Milk, hemp, unsweetened", "Earthy and nutty, made from hemp seeds.",
          "Drinks", "1 cup", 240, (70, 2.5, 1, 6.5, 0, 0, 0.5, 0, 122, 0, 70), _CUP, _CARTON),
    _food("ultra-filtered milk, 3.25% fat|", "Ultra-filtered milk, 3.25% fat",
          "Dairy milk filtered to be thicker, with no lactose. Foams well.",
          "Dairy & eggs", "1 cup", 240, (160, 13.5, 8, 8.5, 6.5, 0, 5.5, 0, 100, 35, 330), _CUP, "52 fl oz bottle"),
    _food("ultra-filtered milk, 2% fat|", "Ultra-filtered milk, 2% fat",
          "Lighter dairy milk filtered to be thicker, with no lactose. Foams well.",
          "Dairy & eggs", "1 cup", 240, (125, 13.5, 6.5, 4.8, 6.5, 0, 3, 0, 100, 23, 330), _CUP, "52 fl oz bottle"),
    _food("sourdough bread|", "Sourdough bread", "Tangy, chewy bread with a crisp crust. Good toasted.",
          "Bakery", "1 slice", 45, (122, 4.8, 23.3, 1.1, 2.1, None, 0.2, 1, 271, 0, 53),
          (("1 slice", 45), ("1 oz", 28.4)), "24 oz loaf"),
    _food("chickpea pasta, dry|", "Chickpea pasta, dry", "Pasta made from chickpeas: more protein and fiber, no wheat.",
          "Grains & pasta", "2 oz", 56, (190, 11.5, 34, 3.3, 5, 0, None, 6, 20, 0, None),
          (("1 cup", 95), ("2 oz", 56)), "8 oz box"),
    _food("low-carb tortilla|", "Low-carb tortilla", "Wheat tortilla with a lot of fiber and few other carbs.",
          "Bakery", "1 tortilla", 43, (67, 4.7, 15.7, 2.5, 0, 0, 1, 12, 290, 0, None),
          (("1 tortilla", 43),), "12 oz package"),
    _food("plant-based cheese, shredded|", "Plant-based cheese, shredded",
          "Melting shreds made from oil and starch, with no milk. Very little protein.",
          "Dairy & eggs", "1/4 cup", 28, (87, 0.3, 7, 6.7, 0, 0, 5, 0, 240, 0, None),
          (("1 cup, shredded", 113), ("1/4 cup", 28), ("1 slice", 20), ("1 oz", 28.4)), "8 oz bag"),
    _food("plant-based ground meat|", "Plant-based ground meat", "Made from pea or soy protein. Browns and crumbles like ground beef.",
          "Beans & legumes", "4 oz", 113, (230, 20, 8, 13.5, 0.5, 0, 5.5, 3.5, 325, 0, None),
          (("4 oz", 113), ("1 patty", 113)), "12 oz package"),
    _food("sweetener, zero calorie, measures like sugar|", "Sweetener, zero calorie, measures like sugar",
          "Monk fruit or erythritol blend you measure like sugar.",
          "Sweets", "1 tsp", 4, (0, 0, 4, 0, 0, 0, 0, 0, 0, 0, None),
          (("1 cup", 192), ("1 tbsp", 12), ("1 tsp", 4)), "16 oz bag"),
]
KEYS = {(f["source"], f["source_id"]) for f in FOODS}

# Everyday measures USDA leaves out of these foods, by source_id. Added next to its own; never to a food someone edited.
MEASURES = {
    "171314": (("1 tbsp", 13), ("1 cup", 205)),       # ghee
    "171304": (("1 cup", 245), ("1 tbsp", 15)),       # Greek yogurt, whole milk
    "171292": (("1 cup, shredded", 113),),            # cheddar, reduced fat
    "171295": (("1 cup, shredded", 113),),            # cheddar, nonfat
    "170170": (("1 cup, shredded", 85),),             # coconut meat, dried, not sweetened
}


def seed(con) -> None:
    """Adds what isn't there yet. Changes no food that is."""
    row = con.execute("SELECT value FROM meta WHERE key='seeded_foods'").fetchone()
    done = set(json.loads(row[0])) if row else set()
    for f in FOODS:
        key = f"{f['source']}|{f['source_id']}"
        if key in done:
            continue
        done.add(key)
        if not con.execute("SELECT 1 FROM foods WHERE household_id IS NULL AND ((source=? AND source_id=?) OR lower(name)=?)",
                           (f["source"], f["source_id"], f["name"].lower())).fetchone():
            con.execute(f"INSERT INTO foods({', '.join(f)}) VALUES({', '.join('?' * len(f))})", list(f.values()))
    con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('seeded_foods', ?)", (json.dumps(sorted(done)),))
    for sid, extra in MEASURES.items():
        r = con.execute("SELECT id, portions FROM foods WHERE household_id IS NULL AND source='usda' AND source_id=? "
                        "AND COALESCE(edited, 0)=0", (sid,)).fetchone()
        have = json.loads(r[1] or "[]") if r else []
        new = [{"label": a, "g": g} for a, g in extra if all(p.get("label") != a for p in have)]
        if r and new:
            con.execute("UPDATE foods SET portions=? WHERE id=?", (json.dumps(have + new), r[0]))
