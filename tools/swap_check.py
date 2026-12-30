"""Ready swaps on the server: the choices and their calories, "always use this" on every path that applies it, what the
kitchen counts as the same thing, and which food an ingredient is matched to.

    venv\\Scripts\\python.exe tools\\swap_check.py <empty scratch folder> [port, default 8778]

It starts its own server (tools/scratch_server.py) with made-up recipes and people. tools/usda_sample.json stands in for
the USDA list: the foods the choices use and, for every ingredient below, the foods it could be mistaken for. Where swaps
are offered is checked by tools/swap_rules_check.py, the app's side by tools/swaps_check.js.
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from scratch_server import OLD, OWNER, ROOT, Scratch, report

TODAY, TOMORROW = date.today().isoformat(), (date.today() + timedelta(days=1)).isoformat()
problems: list[str] = []


def bad(msg):
    problems.append(msg)
    print("  !!", msg, flush=True)


def same(what, got, want):
    if got != want:
        bad(f"{what}: {str(got)[:300]} instead of {str(want)[:300]}")


def near(what, got, want, by=.11):
    if got is None or want is None or abs(got - want) > by:
        bad(f"{what}: {got} instead of {want}")


def query(s, sql, *args) -> list[dict]:
    con = s.db()
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


PIN = "135790"
# The server with a photo scan that always sees 2 servings of the recipe named in a file (no AI, nothing sent)
STUB = """import os
from pathlib import Path
from server import vision
vision.scan = lambda *a, **k: {"kind": "meal", "items": [], "meal": {"description": "Zz", "servings": 2, "kcal": 1, "portion_note": "",
    "recipe_id": int((Path(os.environ["MEALPREP_DATA_DIR"]) / "scan_recipe").read_text())}}
from server.app import app
"""


def change(s, sql, *args) -> None:
    con = s.db()
    try:
        with con:
            con.execute(sql, args)
    finally:
        con.close()


def usda(s):
    con = s.db()
    with con:
        for f in json.loads((ROOT / "tools" / "usda_sample.json").read_text(encoding="utf-8")):
            p = next((x for x in f["portions"] if x["label"] != "100 g"), {"label": "100 g", "g": 100})
            one = {k: round(v * p["g"] / 100, 1) for k, v in f["per100"].items()}
            row = {"name": f["name"], "source": "usda", "source_id": f["id"], "serving": p["label"], "serving_g": p["g"],
                   "per100": json.dumps(f["per100"]), "portions": json.dumps(f["portions"]), **one}
            con.execute(f"INSERT INTO foods({', '.join(row)}) VALUES({', '.join('?' * len(row))})", list(row.values()))
    con.close()


def rows(*lines):
    """'1 cup|Whole milk|warmed' -> an ingredient."""
    out = []
    for x in lines:
        amt, item, prep = (x.split("|") + [""])[:3]
        n = 2 if amt[1:2] == " " and amt[2:3].isdigit() else 1  # '1 1/2 cups'
        w = amt.split(" ")
        out.append({"qty": " ".join(w[:n]), "unit": " ".join(w[n:]), "item": item, "prep": prep})
    return out


def recipe(s, title, category, ingredients, steps, servings=1, tok=None, **more):
    return s.ok("POST", "/api/recipes", {"title": title, "category": category, "servings": servings, "ingredients": rows(*ingredients),
                                         "steps": [{"text": t} for t in steps], **more}, tok or OWNER)["id"]


# ---------------------------------------------------------------- which food an ingredient is

# ingredient, the start of the food's name, grams (None = just the food)
MATCHES = [
    ("8|Romaine lettuce leaves", "Lettuce, cos or romaine", 48), ("4 cups|Romaine|chopped", "Lettuce, cos or romaine", None),
    ("2 slices|Sandwich bread", "Bread, white, commercially", None), ("2 slices|White bread", "Bread, white, commercially", None),
    ("1 tsp|Pepper", "Spices, pepper, black", None), ("1 tsp|Black pepper", "Spices, pepper, black", None), ("1|Bell pepper", "Peppers, sweet", None),
    ("1 tsp|Red pepper flakes", "Spices, pepper, red", None), ("1 lb|French fries", "Potatoes, french fried", 454),
    ("1/2 cup|Half-and-half", "Cream, fluid, half and half", 121), ("2 tsp|Instant coffee", "Beverages, coffee, instant, regular", None),
    ("2 tbsp|Ground coffee|fine powder", "Beverages, coffee, brewed", None), ("1 oz|Coffee beans", "Beverages, coffee, brewed", None),
    ("1/2 cup|Vanilla ice cream", "Ice creams, vanilla", 66), ("4 oz|Piloncillo", "Sugars, brown", 113), ("1 cup|Cashews", "Nuts, cashew nuts", None),
    ("1 cup|Oats", "Cereals, oats", None), ("1 cup|Milk", "Milk, whole", 244), ("1 cup|2% milk", "Milk, reduced fat, fluid, 2%", 244),
    ("1 cup|1% milk", "Milk, lowfat, fluid, 1%", 244), ("1 cup|Skim milk", "Milk, fluid, nonfat", None), ("1 cup|Soy milk", "Soymilk, original", None),
    ("1 cup|Oat milk", "Oat milk, unsweetened", 240), ("1 cup|Unsweetened almond milk", "Beverages, almond milk, unsweetened", None),
    ("1 cup|Coconut milk", "Nuts, coconut milk", None), ("1 cup|Carton coconut milk", "Beverages, coconut milk", None),
    ("1 cup|Rice milk", "Beverages, rice milk", 240), ("1|Yellow onion", "Onions, raw", None), ("4|Hamburger buns", "Rolls, hamburger", None),
    ("2|Flour tortillas|10 in", "Tortillas, ready-to-bake or -fry, flour", 144), ("1 lb|Boneless skinless chicken thighs", "Chicken, broilers or fryers, dark meat, thigh, meat only", 454),
    ("1 lb|Ground beef", "Beef, ground, 80%", 454), ("1 lb|Ground beef|85% lean", "Beef, ground, 85%", 454), ("1 lb|Lean ground beef", "Beef, ground, 90%", 454),
    ("2|Chicken breast", "Chicken, broilers or fryers, breast, meat and skin", 290), ("2 tbsp|Butter", "Butter, salted", None),
    ("2 cups|Cooked rice", "Rice, white, long-grain, regular, enriched, cooked", 316), ("2 cups|Cooked jasmine rice", "Rice, white, long-grain, regular, enriched, cooked", 316),
    ("12 oz|Dry pasta|penne", "Pasta, dry, enriched", None), ("2 tbsp|Soy sauce", "Soy sauce made from soy and wheat", None), ("1 tsp|Dry mustard", "Spices, mustard seed", None),
]
# what someone types in the food search: none of the added foods may come before the ones that were there
SEARCHES = ("milk", "cashew", "oats", "cheddar", "pasta", "tortilla", "bread", "sugar", "yogurt")


def matching(s):
    print("Ingredients are matched to the right food")
    seeded = {f["name"] for f in query(s, "SELECT name FROM foods WHERE household_id IS NULL AND (source='average' OR source_id='2257046')")}
    if len(seeded) < 14:
        bad(f"only {len(seeded)} generic foods were added at the first start")
    rid = recipe(s, "Zz matches", "Dinner", [m[0] for m in MATCHES] + ["1|Cinnamon stick"], ["Stir."])
    calc = s.ok("GET", f"/api/recipes/{rid}", tok=OWNER)["calc"]
    used = {u["item"] + str(n): u for n, u in enumerate(calc["used"])}
    same("not weighed", calc["missed"], [])
    same("counted rows (a cinnamon stick isn't one)", len(used), len(MATCHES))
    for (line, food, g), u in zip(MATCHES, calc["used"]):
        if not u["food"].startswith(food):
            bad(f"{line}: matched to {u['food']!r} instead of {food!r}")
        elif g:
            near(f"{line}: grams", u["g"], g, 2)
    for q in SEARCHES:
        got = [f["name"] for f in s.ok("GET", f"/api/foods?q={q}&limit=60", tok=OWNER)]
        first = next((n for n, f in enumerate(got) if f in seeded), len(got))
        if not got or first < min(3, len(got) - 1):
            bad(f"a search for {q!r} starts with {got[:4]}")
    same("a search for one of them by name", s.ok("GET", "/api/foods?q=oat%20milk&limit=1", tok=OWNER)[0]["name"], "Oat milk, unsweetened")
    for name in ("Oats", "Cashews", "Coconut"):  # eaten from the kitchen
        k = s.ok("POST", "/api/fridge", {"name": name, "qty": "2 cups", "location": "pantry"}, OWNER)["id"]
        f = s.ok("GET", f"/api/fridge/{k}/eat", tok=OWNER)["food"]
        if f and "milk" in f["name"].lower():
            bad(f"{name} from the kitchen is logged as {f['name']!r}")
        s.ok("DELETE", f"/api/fridge/{k}", tok=OWNER)


def seeds(s):
    print("The generic foods are added once, and nobody's changes are undone")
    before = query(s, "SELECT * FROM foods ORDER BY id")
    change(s, "UPDATE foods SET kcal=1, edited=1 WHERE source_id='sourdough bread|'")
    change(s, "DELETE FROM foods WHERE source_id='hemp milk, unsweetened|'")
    s.restart()
    after = query(s, "SELECT * FROM foods ORDER BY id")
    same("foods after another start", len(after), len(before) - 1)
    same("a changed food", [f["kcal"] for f in after if f["source_id"] == "sourdough bread|"], [1.0])
    con = s.db()
    with con:
        for f in before:
            if f["source_id"] in ("sourdough bread|", "hemp milk, unsweetened|"):
                con.execute(f"INSERT OR REPLACE INTO foods({', '.join(f)}) VALUES({', '.join('?' * len(f))})", list(f.values()))
    con.close()
    same("adding a food the list has", s.call("POST", "/api/foods", {"name": "Zz", "source": "average", "source_id": "pea milk, unsweetened|", "shared": True}, OWNER)[0], 409)


# ---------------------------------------------------------------- the choices

def choices(s, R):
    print("Every choice says what it does to the calories, and that is what's logged")
    n = 0
    for name, rid in R.items():
        r = s.ok("GET", f"/api/recipes/{rid}", tok=OWNER)
        for k, g in r["choices"].items():
            for c in g["choices"]:
                n += 1
                sw = {x: c[x] for x in ("item", "qty", "unit", "food_id", "pick")}
                p = s.ok("POST", f"/api/recipes/{rid}/mods/preview", {"mods": {"swap": {k: sw}}, "servings": 1}, OWNER)
                same(f"{name}, {c['pick']}: weighed", p["missed"], [])
                near(f"{name}, {c['pick']}", round(p["total"]["kcal"] - p["base"]["kcal"], 1), c["kcal"], .21)
    if n < 60:
        bad(f"only {n} choices in {len(R)} recipes")
    got = {name: {k: g["group"] for k, g in s.ok("GET", f"/api/recipes/{rid}", tok=OWNER)["choices"].items()} for name, rid in R.items()}
    same("swaps offered", got, {"latte": {"whole milk": "milk"}, "muffins": {"granulated sugar": "sugar", "eggs": "egg", "milk": "milk"},
                                "tacos": {"ground beef": "ground_beef", "corn tortillas": "tortilla", "sour cream": "sour_cream"}, "soup": {}, "brine": {"chicken breast": "chicken", "sugar": "sugar"}})
    beef = s.ok("GET", f"/api/recipes/{R['tacos']}", tok=OWNER)["choices"]["ground beef"]
    lean = {c["key"]: c["kcal"] for c in beef["choices"]}
    same("leaner beef has fewer calories than 80/20", (beef["own_label"], lean["b93"] < lean["b90"] < -50), ("80% lean", True))
    egg = {c["key"]: (c["qty"], c["unit"]) for c in s.ok("GET", f"/api/recipes/{R['muffins']}", tok=OWNER)["choices"]["eggs"]["choices"]}
    same("for 2 eggs", egg, {"banana": ("1/2", "cup"), "applesauce": ("1/2", "cup"), "flax": ("2", "tbsp"), "whites": ("4", "large")})
    # 3 tbsp of sugar of which 1 is eaten: the same third of the honey counts
    c = next(c for c in s.ok("GET", f"/api/recipes/{R['brine']}", tok=OWNER)["choices"]["sugar"]["choices"] if c["key"] == "honey")
    near("honey in a brine", c["kcal"], (2 * 21 * 3.04 - 3 * 12.6 * 3.87) / 3 / 2, 3)
    # typed calories that don't fit the ingredients: never below nothing
    low = recipe(s, "Zz low latte", "Drinks", ["1 cup|Whole milk", "2 oz|Coffee"], ["Steam the milk."], kcal_per_serving=20)
    k = s.ok("GET", f"/api/recipes/{low}", tok=OWNER)["choices"]["whole milk"]["choices"]
    sw = {x: next(c for c in k if c["key"] == "almond")[x] for x in ("item", "qty", "unit", "food_id", "pick")}
    p = s.ok("POST", f"/api/recipes/{low}/mods/preview", {"mods": {"swap": {"whole milk": sw}}}, OWNER)["total"]
    same("a total below zero", [k for k, v in p.items() if v < 0], [])


# ---------------------------------------------------------------- always

def pick_of(s, tok, rid, key, choice):
    c = next(c for c in s.ok("GET", f"/api/recipes/{rid}", tok=tok)["choices"][key]["choices"] if c["key"] == choice)
    return {x: c[x] for x in ("item", "qty", "unit", "food_id", "pick")}


def swapped(mods, key="whole milk"):
    m = json.loads(mods) if isinstance(mods, str) and mods else (mods or {})
    return ((m.get("swap") or {}).get(key) or {}).get("item", "")


def latte(s, tok):
    return recipe(s, "Zz latte", "Drinks", ["1 cup|Whole milk", "2 oz|Strong coffee"], ["Steam the milk.", "Pour it on the coffee."], tok=tok)


def muffins(s, tok):
    return recipe(s, "Zz oat muffins", "Baking", ["2 cups|All-purpose flour", "2 tsp|Baking powder", "3/4 cup|Granulated sugar", "2 large|Eggs", "1 cup|Milk"],
                  ["Whisk the eggs and milk.", "Bake 20 minutes until golden."], 12, tok=tok)


def soup(s, tok):
    return recipe(s, "Zz carrot soup", "Soup", ["1 lb|Carrots", "4 cups|Water"], ["Simmer the carrots."], 4, tok=tok)


def always(s):
    print("What a person always uses")
    a = s.household("a@example.com", "Aa")
    b = s.join(a, "b@example.com", "Bb")
    R = {"latte": latte(s, a), "soup": soup(s, a)}
    pa, pb = (s.ok("GET", "/api/auth/me", tok=t)["profile"]["id"] for t in (a, b))
    rid, usual = R["latte"], f"/api/recipes/{R['latte']}/usual?profile_id="

    def log(t, p, **more):
        i = s.ok("POST", "/api/diary", {"profile_id": p, "date": TODAY, "slot": "Drinks", "recipe_id": rid, "servings": 1, **more}, t)["id"]
        return query(s, "SELECT * FROM diary WHERE id=?", i)[0]
    same("nothing chosen", s.ok("GET", "/api/swaps/always", tok=a), {"always": []})
    same("nothing chosen, a recipe", s.ok("GET", usual + str(pa), tok=a)["mods"], {})
    whole = log(a, pa)
    same("logged with nothing chosen", whole["mods"] or "", "")

    for body, code in (({"group": "egg", "choice": "banana"}, 400), ({"group": "milk", "choice": "chocolate"}, 400), ({"group": "x", "choice": "oat"}, 400),
                       ({"group": "milk", "choice": "oat", "profile_id": pb}, 409)):
        same(f"PUT {body}", s.call("PUT", "/api/swaps/always", body, a)[0], code)
    same("always oat", s.ok("PUT", "/api/swaps/always", {"group": "milk", "choice": "oat"}, a)["always"],
         [{"group": "milk", "group_label": "Milk", "choice": "oat", "label": "Oat"}])

    # the recipe: for them, and for nobody else
    m = s.ok("GET", usual + str(pa), tok=a)["mods"]
    same("in use on the recipe", (swapped(m), m["swap"]["whole milk"]["always"], m["swap"]["whole milk"]["pick"]), ("Oat milk", 1, "milk/oat"))
    same("the other person's", s.ok("GET", usual + str(pb), tok=b)["mods"], {})
    same("the other person's list", s.ok("GET", "/api/swaps/always", tok=b), {"always": []})
    if '"always"' in json.dumps(s.ok("GET", f"/api/recipes/{rid}", tok=a)):
        bad("GET /api/recipes/{id} says what someone always uses")
    s.ok("PUT", f"/api/profiles/{pa}", {"share_diary": True}, a)
    same("seen by someone who may see the diary", s.ok("GET", usual + str(pa), tok=b), {"mods": {}})
    same("a recipe that doesn't offer it", s.ok("GET", f"/api/recipes/{R['soup']}/usual?profile_id={pa}", tok=a)["mods"], {})
    same("the old sign-in", s.call("GET", "/api/swaps/always", tok=OLD)[0], 428)

    # logging, without `mods` (one tap) and with
    e = log(a, pa)
    same("logged in one tap", (swapped(e["mods"]), "always" in e["mods"]), ("Oat milk", False))
    if not whole["kcal"] > e["kcal"] > 20:
        bad(f"oat milk logged as {e['kcal']} kcal, whole milk as {whole['kcal']}")
    same("an entry from before", query(s, "SELECT mods, kcal FROM diary WHERE id=?", whole["id"])[0], {"mods": whole["mods"], "kcal": whole["kcal"]})
    same("the other person logs it", (log(b, pb)["mods"] or "", log(b, pb)["kcal"]), ("", whole["kcal"]))
    e = log(a, pa, mods={"own": ["whole milk"]})
    same("the recipe's own this time", (e["mods"] or "", e["kcal"]), ("", whole["kcal"]))
    soy = pick_of(s, a, rid, "whole milk", "soy")
    same("another one this time", swapped(log(a, pa, mods={"swap": {"whole milk": soy}})["mods"]), "Unsweetened soy milk")

    # this time > the recipe's usual > always > the recipe
    almond = pick_of(s, a, rid, "whole milk", "almond")
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"mods": {"swap": {"whole milk": almond}}}, a)
    same("the recipe's usual goes first", (swapped(s.ok("GET", usual + str(pa), tok=a)["mods"]), swapped(log(a, pa)["mods"])), ("Unsweetened almond milk",) * 2)
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"mods": {"skip": ["whole milk"]}}, a)
    same("usually without", s.ok("GET", usual + str(pa), tok=a)["mods"], {"skip": ["whole milk"]})
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"mods": {"own": ["whole milk", "strong coffee"]}}, a)
    same("usually the recipe's own", s.ok("GET", usual + str(pa), tok=a)["mods"], {"own": ["whole milk"]})
    same("... logged", log(a, pa)["mods"] or "", "")
    same("... as others see it", s.ok("GET", usual + str(pa), tok=b), {"mods": {}})
    theirs = lambda t: [json.loads(u["mods"] or "{}") for u in s.ok("GET", "/api/export", tok=t)["recipe_usual"] if u["profile_id"] == pa]
    same("... and as they download it", (theirs(a), theirs(b)), ([{"own": ["whole milk"]}], [{}]))
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"mods": {"swap": {"whole milk": {**pick_of(s, a, rid, "whole milk", "oat"), "always": 1}}}}, a)
    same("what always gives isn't kept as the usual", query(s, "SELECT * FROM recipe_usual"), [])

    # planning follows who plans, and the meal keeps it
    oat, own = "Oat milk", "Whole milk"
    plan = lambda t, **more: s.ok("POST", "/api/plan", {"date": TOMORROW, "slot": "Drinks", "recipe_id": rid, "servings": 1, **more}, t)  # noqa: E731
    listed = lambda t: sorted(g["name"] for g in s.ok("GET", "/api/grocery", tok=t) if "ilk" in g["name"])  # noqa: E731
    row = lambda i: query(s, "SELECT * FROM plan WHERE id=?", i)[0]  # noqa: E731
    p = s.ok("POST", "/api/plan/preview", {"date": TOMORROW, "recipe_id": rid, "servings": 1}, a)
    same("the preview", (swapped(p["mods"]), "always" in json.dumps(p["mods"]), [x["item"] for x in p["buy"] if "ilk" in x["item"]]), (oat, False, [oat]))
    x = plan(a)
    same("planned", (swapped(row(x["id"])["mods"]), listed(a)), (oat, [oat]))
    y = plan(b)
    same("planned by the other person", (row(y["id"])["mods"] or "", listed(b)), ("", [oat, own]))
    same("planned as written", row(plan(a, mods={}, shop=False)["id"])["mods"] or "", "")
    w = s.ok("GET", f"/api/plan?start={TOMORROW}&end={TOMORROW}", tok=b)
    if '"always"' in json.dumps(w):
        bad("the plan says that a change is what someone always uses")
    s.ok("PUT", "/api/plan/" + str(plan(a, recipe_id=R["soup"], shop=False)["id"]), {"recipe_id": rid}, a)
    same("another recipe for a planned meal", swapped(query(s, "SELECT mods FROM plan ORDER BY id DESC LIMIT 1")[0]["mods"]), oat)
    for i in query(s, "SELECT id FROM plan"):
        s.ok("DELETE", f"/api/plan/{i['id']}", tok=a)
    d = plan(a, date=TODAY, repeat="daily")
    s.ok("PUT", "/api/swaps/always", {"group": "milk", "choice": "soy"}, a)
    s.ok("GET", f"/api/plan?start={TODAY}&end={TOMORROW}", tok=a)
    same("an every-day meal keeps what it was planned with", {swapped(q["mods"]) for q in query(s, "SELECT mods FROM plan WHERE repeat_id=?", d["repeat_id"])}, {oat})
    s.ok("DELETE", f"/api/plan/{d['id']}?stop=true", tok=a)
    for g in s.ok("GET", "/api/grocery", tok=a):
        s.ok("DELETE", f"/api/grocery/{g['id']}", tok=a)
    s.ok("PUT", "/api/swaps/always", {"group": "milk", "choice": "oat"}, a)

    # the grocery list and Made it, from the recipe
    s.ok("POST", f"/api/recipes/{rid}/shop", {"servings": 1}, a)
    s.ok("POST", f"/api/recipes/{rid}/shop", {"servings": 1}, b)
    same("on the list for each", listed(a), [oat, own])
    fridge = {n: s.ok("POST", "/api/fridge", {"name": n, "qty": "4 cups", "location": "fridge"}, a)["id"] for n in (oat, own)}
    left = lambda: {n: query(s, "SELECT qty FROM fridge WHERE id=?", i)[0]["qty"] for n, i in fridge.items()}  # noqa: E731
    s.ok("POST", f"/api/recipes/{rid}/made", {"servings": 1}, a)
    same("made it", left(), {oat: "3 cups", own: "4 cups"})
    s.ok("POST", f"/api/recipes/{rid}/made", {"servings": 1}, b)
    same("made by the other person", left(), {oat: "3 cups", own: "3 cups"})
    s.ok("POST", f"/api/recipes/{rid}/made", {"servings": 1, "mods": {}}, a)
    same("made as written", left(), {oat: "3 cups", own: "2 cups"})
    x = plan(a, date=TODAY, shop=False)
    s.ok("POST", f"/api/plan/{x['id']}/made", {"mods": {}}, b)
    same("a planned meal, made by the other person", left(), {oat: "2 cups", own: "2 cups"})
    x = plan(a, date=TODAY, shop=False)
    s.ok("POST", f"/api/plan/{x['id']}/made", {"mods": {}, "exact": True}, a)
    same("a planned meal, made as written after all", left(), {oat: "2 cups", own: "1 cup"})

    # an entry that comes with its own calories keeps them, and no change is added to it
    e = log(a, pa, kcal=77)
    same("logged with its own calories", (e["mods"] or "", e["kcal"]), ("", 77))
    # a photo the scan takes for the recipe: with what they always use, and the same entry
    (s.folder / "scan_recipe").write_text(str(rid))
    scan = {}
    for who, t in (("a", a), ("b", b)):
        dev = s.ok("POST", "/api/scan/devices", {"pin": PIN, "label": who}, t)["token"]
        body = b'--x\r\nContent-Disposition: form-data; name="file"; filename="x.png"\r\nContent-Type: image/png\r\n\r\nx\r\n--x--\r\n'
        scan[who] = s.ok("POST", "/api/scan", tok=t, data=body, ctype="multipart/form-data; boundary=x", headers={"X-Scan-Token": dev})["meal"]
    same("a photo of it", (swapped(scan["a"].get("mods")), "always" in json.dumps(scan["a"]), "mods" in scan["b"]), ("Oat milk", False, False))
    near("its calories, 2 servings", scan["a"]["kcal"], 2 * log(a, pa)["kcal"], .2)
    near("the other person's, 2 servings", scan["b"]["kcal"], 2 * whole["kcal"], .2)

    # removed: the recipe's own again; what's logged stays
    n = query(s, "SELECT COUNT(*) n FROM diary WHERE mods LIKE '%Oat milk%'")[0]["n"]
    same("removed", s.ok("PUT", "/api/swaps/always", {"group": "milk", "choice": ""}, a), {"always": []})
    same("after that", (s.ok("GET", usual + str(pa), tok=a)["mods"], log(a, pa)["mods"] or ""), ({}, ""))
    same("entries with oat milk", query(s, "SELECT COUNT(*) n FROM diary WHERE mods LIKE '%Oat milk%'")[0]["n"], n)

    # in my data, not in anyone else's
    s.ok("PUT", "/api/swaps/always", {"group": "rice", "choice": "brown"}, a)
    same("in my data", [x["choice"] for x in s.ok("GET", "/api/export", tok=a)["swap_always"]], ["brown"])
    same("in the other person's data", s.ok("GET", "/api/export", tok=b)["swap_always"], [])
    change(s, "UPDATE swap_always SET choice='gone'")
    same("a choice the app no longer has", (s.ok("GET", "/api/swaps/always", tok=a), s.ok("GET", usual + str(pa), tok=a)["mods"]), ({"always": []}, {}))
    return a, R["latte"]


def kitchen(s, a, rid):
    print("Which milk in the kitchen is the one that was picked")

    con = s.db()
    with con:
        con.execute("DELETE FROM fridge")
        con.execute("DELETE FROM grocery")
    con.close()
    two, skim = pick_of(s, a, rid, "whole milk", "m2"), pick_of(s, a, rid, "whole milk", "skim")
    buy = lambda m: sorted(x["item"] for x in s.ok("POST", "/api/plan/preview", {"date": TOMORROW, "recipe_id": rid, "servings": 1, "mods": m}, a)["buy"] if "ilk" in x["item"])  # noqa: E731
    whole = s.ok("POST", "/api/fridge", {"name": "Whole milk", "qty": "1 gallon", "location": "fridge"}, a)["id"]
    same("whole milk is there", (buy({}), buy({"swap": {"whole milk": two}})), ([], ["2% milk"]))
    s.ok("POST", f"/api/recipes/{rid}/made", {"servings": 1, "mods": {"swap": {"whole milk": two}}}, a)
    same("2% picked: the whole milk stays", query(s, "SELECT qty FROM fridge WHERE id=?", whole)[0]["qty"], "1 gallon")
    s.ok("PUT", f"/api/fridge/{whole}", {"name": "Milk"}, a)
    same("a kitchen that only says Milk", (buy({}), buy({"swap": {"whole milk": two}}), buy({"swap": {"whole milk": skim}})), ([], [], []))
    s.ok("PUT", f"/api/fridge/{whole}", {"name": "2% milk"}, a)
    same("2% milk is there", (buy({"swap": {"whole milk": two}}), buy({"swap": {"whole milk": skim}})), ([], ["Skim milk"]))
    # a plant milk: the dairy milk isn't it, and 'Almond milk' is the unsweetened one
    oat, almond = (pick_of(s, a, rid, "whole milk", k) for k in ("oat", "almond"))
    s.ok("PUT", f"/api/fridge/{whole}", {"name": "Milk"}, a)
    same("oat milk picked, only milk there", buy({"swap": {"whole milk": oat}}), ["Oat milk"])
    s.ok("PUT", f"/api/fridge/{whole}", {"name": "Almond milk"}, a)
    same("almond milk there", (buy({"swap": {"whole milk": almond}}), buy({"swap": {"whole milk": oat}})), ([], ["Oat milk"]))
    # a banana for the eggs: the bananas in the kitchen count, else bananas go on the list, and no eggs
    m = muffins(s, a)
    mods = {"swap": {"eggs": pick_of(s, a, m, "eggs", "banana")}}
    need = lambda: {x["item"] for x in s.ok("POST", "/api/plan/preview", {"date": TOMORROW, "recipe_id": m, "servings": 12, "mods": mods}, a)["buy"]} & {"Ripe bananas", "Eggs"}  # noqa: E731
    same("no bananas", need(), {"Ripe bananas"})
    s.ok("POST", "/api/fridge", {"name": "Bananas", "qty": "6", "location": "pantry"}, a)
    same("bananas in the kitchen", need(), set())
    # a pick only counts while the ingredient still is what the choice calls it
    m = s.ok("POST", f"/api/recipes/{rid}/mods/preview", {"mods": {"swap": {"whole milk": {**two, "item": "Goat milk"}}, "own": ["whole milk", "coffee"]}}, a)["mods"]
    same("a pick that isn't the ingredient", (m["swap"]["whole milk"].get("pick"), m["own"]), (None, ["coffee"]))


def main() -> int:
    folder, port = Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 8778
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "scan_stub.py").write_text(STUB, encoding="utf-8")
    with Scratch(folder, port, app="scan_stub:app", PYTHONPATH=folder.resolve(), ADMIN_PIN=PIN) as s:
        usda(s)
        s.restart()  # the extra measures go on the USDA foods at a start
        R = {
            "latte": latte(s, OWNER),
            "muffins": muffins(s, OWNER),
            "tacos": recipe(s, "Zz tacos", "Dinner", ["1 lb|Ground beef|80/20", "8|Corn tortillas|6 in", "1/2 cup|Sour cream"], ["Cook the beef to 160°F.", "Fill the tortillas."], 4),
            "soup": soup(s, OWNER),
            "brine": recipe(s, "Zz sweet chicken", "Dinner", ["1 lb|Chicken breast|boneless, skinless", "3 tbsp|Sugar", "1 tsp|Pepper"], ["Stir the sugar into the water.", "Bake to 165°F."], 2),
        }
        change(s, "UPDATE ingredients SET eaten='1 tbsp' WHERE recipe_id=? AND item='Sugar'", R["brine"])
        same("estimated again once", len(query(s, "SELECT 1 FROM meta WHERE key='estimates_v2'")), 1)
        matching(s)
        seeds(s)
        choices(s, R)
        kitchen(s, *always(s))
    return report(problems, "Swaps: the choices, what a person always uses, the kitchen and the food matches are right.")


if __name__ == "__main__":
    sys.exit(main())
