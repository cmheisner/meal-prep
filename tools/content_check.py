"""What a new user sees of the content: recipes switched out of the starter library, no TheMealDB lookups, food pictures.

    venv\\Scripts\\python.exe tools\\content_check.py <empty scratch folder> [port, default 8773]

It starts its own server (tools/scratch_server.py) on made-up data and checks: a recipe with only "In the starter
library" turned off keeps everything and is the owner's household's alone, also after a restart, but a household that has
it on its plan (every day, too) can still read and make it; recipe pictures are looked up on Wikimedia Commons only and food pictures nowhere; a food shows a picture only when somebody uploaded one.
The icons for everything else are checked by tools/foodicons_check.js.
"""
import io
import sys
from types import SimpleNamespace
from datetime import date, timedelta
from pathlib import Path

from scratch_server import OWNER, PNG, QUIET, ROOT, Scratch, report

MEALDB = "https://www.themealdb.com/images/"
problems: list[str] = []


def same(what, got, want):
    if got != want:
        problems.append(f"{what}: {str(got)[:300]} instead of {str(want)[:300]}")
        print("  !!", problems[-1], flush=True)


def query(s, sql, *args) -> list[dict]:
    con = s.db()
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def change(s, sql, *args) -> int:
    con = s.db()
    try:
        with con:
            return con.execute(sql, args).lastrowid
    finally:
        con.close()


def library(s):
    print("A recipe taken out of the starter library")
    other = s.household("two@example.com", "Two")
    rid = s.ok("POST", "/api/recipes", {
        "title": "Zz plum pudding", "category": "Desserts", "servings": 4, "prep_time": "10 min", "cook_time": "1 hr",
        "notes": "made up", "source": "made up", "serving_size": "1 cup",
        "ingredients": [{"item": "plum", "qty": "4", "unit": ""}, {"item": "sugar", "qty": "1", "unit": "cup"}],
        "steps": [{"text": "Stone the plums."}, {"text": "Bake."}]}, OWNER)["id"]
    s.ok("PUT", f"/api/recipes/{rid}", {"library": 1}, OWNER)
    cover = s.upload(OWNER, recipe_id=rid)
    step = s.upload(OWNER, kind="step")
    steps = [{"text": "Stone the plums.", "photo_id": step}, {"text": "Bake."}]
    s.ok("PUT", f"/api/recipes/{rid}", {"steps": steps, "cover_photo_id": cover}, OWNER)
    change(s, "UPDATE photos SET household_id=NULL, shared=0, kind='professional', "  # as if found online, like most covers
              "source_url='https://commons.wikimedia.org/wiki/File:Zz.png' WHERE id=?", cover)

    def seen(tok):
        listed = rid in [r["id"] for r in s.ok("GET", "/api/recipes", tok=tok)]
        return (listed, s.call("GET", f"/api/recipes/{rid}", tok=tok)[0],
                *[s.call("GET", f"/api/photos/{p}/file", tok=tok)[0] == 200 for p in (cover, step)])

    full = lambda: {k: v for k, v in s.ok("GET", f"/api/recipes/{rid}", tok=OWNER).items() if k != "library"}
    same("the second household sees it while it is in the library", seen(other), (True, 200, True, True))
    before = full()
    s.ok("PUT", f"/api/recipes/{rid}", {"library": 0}, OWNER)
    same("turning the switch off changes nothing else", full(), before)
    same("the switch is off", s.ok("GET", f"/api/recipes/{rid}", tok=OWNER)["library"], 0)
    for when in ("after switching it off", "after a restart"):
        same(f"the second household, {when}", seen(other), (False, 404, False, False))
        same(f"the owner's household, {when}", seen(OWNER), (True, 200, True, True))
        if when != "after a restart":
            s.restart()
    same("still everything there after the restart", full(), before)
    return rid


def on_a_plan(s):
    print("A recipe taken out of the starter library while another household has it on its plan")
    today = date.today().isoformat()
    three, four, five = (s.household(f"{n}@example.com", n.title()) for n in ("kit", "lou", "max"))
    ids = {}
    for name, unit in (("every day", "cup"), ("one day", "cup"), ("nobody", "cup")):
        ids[name] = s.ok("POST", "/api/recipes", {"title": f"Zz oats {name}", "servings": 1, "ingredients": [
            {"item": "zzoats", "qty": "1", "unit": unit}], "steps": [{"text": "Stir."}]}, OWNER)["id"]
        s.ok("PUT", f"/api/recipes/{ids[name]}", {"library": 1}, OWNER)
    cover = s.upload(OWNER, recipe_id=ids["every day"])
    s.ok("PUT", f"/api/recipes/{ids['every day']}", {"cover_photo_id": cover}, OWNER)
    s.ok("POST", "/api/fridge", {"name": "zzoats", "qty": "3 cup"}, three)
    daily = s.ok("POST", "/api/plan", {"date": today, "slot": "Breakfast", "recipe_id": ids["every day"], "servings": 1, "repeat": "daily"}, three)["id"]
    once = s.ok("POST", "/api/plan", {"date": today, "slot": "Lunch", "recipe_id": ids["one day"], "servings": 1}, four)["id"]
    for i in ids.values():
        s.ok("PUT", f"/api/recipes/{i}", {"library": 0}, OWNER)
    change(s, "UPDATE plan_repeat SET filled_to=? WHERE recipe_id=?", today, ids["every day"])  # days go by: more to fill in, and one to tick off
    change(s, "UPDATE plan SET date=? WHERE id=?", (date.today() - timedelta(days=1)).isoformat(), daily)
    weeks = f"/api/plan?start=2020-01-01&end=2040-01-01"
    for when in ("after the switch", "after a restart"):
        got = {p: s.call("GET", p, tok=three) for p in (weeks, "/api/fridge", "/api/grocery", "/api/ideas?limit=-1", f"/api/recipes/{ids['every day']}")}
        same(f"their pages, {when}", {p: st for p, (st, _) in got.items()}, dict.fromkeys(got, 200))
        plan = got[weeks][1]
        same(f"every day still has its meal, {when}", ({p["recipe_title"] for p in plan}, len(plan) >= 14, sum(bool(p["made_at"]) for p in plan)), ({"Zz oats every day"}, True, 1))
        same(f"what it took out of the kitchen, {when}", [f["qty"] for f in got["/api/fridge"][1]], ["2 cups"])
        same(f"its cover, {when}", s.call("GET", f"/api/photos/{cover}/file", tok=three)[0], 200)
        same(f"they can't change it, {when}", s.call("PUT", f"/api/recipes/{ids['every day']}", {"title": "x"}, three)[0], 409)
        same(f"nobody else sees it, {when}", [s.call("GET", f"/api/recipes/{i}", tok=t)[0] for t in (four, five) for i in (ids["every day"], ids["nobody"])], [404] * 4)
        if when == "after the switch":
            s.restart()
    same("planned for one day: made", (s.call("POST", f"/api/plan/{once}/made", {}, four)[0], s.call("GET", f"/api/recipes/{ids['one day']}", tok=four)[0]), (200, 200))
    same("the owner can't delete it while it's planned", [s.call("DELETE", f"/api/recipes/{ids[n]}", tok=OWNER)[0] for n in ("every day", "one day", "nobody")], [409, 409, 200])
    s.ok("DELETE", f"/api/plan/{once}", tok=four)
    same("off the plan: only the owner's household has it", (s.call("GET", f"/api/recipes/{ids['one day']}", tok=four)[0], s.call("DELETE", f"/api/recipes/{ids['one day']}", tok=OWNER)[0]), (404, 200))
    # the same when a household stops sharing its recipes with the owner's
    hid = s.ok("GET", "/api/household", tok=five)["id"]
    share = lambda on: s.ok("POST", f"/api/households/{hid}/sharing", {"pin": "1234", "share": {"recipes": on}}, OWNER)
    share(True)
    own = s.ok("POST", "/api/recipes", {"title": "Zz private", "servings": 1, "ingredients": [{"item": "zzoats", "qty": "1", "unit": "cup"}]}, OWNER)["id"]
    s.ok("POST", "/api/plan", {"date": today, "slot": "Snack", "recipe_id": own, "servings": 1, "repeat": "daily"}, five)
    share(False)
    same("a household that stopped sharing recipes", [s.call("GET", p, tok=five)[0] for p in (weeks, "/api/fridge", f"/api/recipes/{own}")], [200] * 3)


def no_lookups(s):
    print("No TheMealDB lookups")
    sys.path.insert(0, str(ROOT))
    from server import images

    asked = []

    def net(req, *a, **kw):
        asked.append(req.full_url)
        return io.BytesIO(b'{"query": {"pages": {}}}')

    real, images.opener = images.opener, lambda *_, **__: SimpleNamespace(open=net)
    try:
        same("no cover found", images.find_photo("Zz banana bread", "Baking"), None)
        same("covers are looked up on Commons only", sorted({u.split("/")[2] for u in asked}), ["commons.wikimedia.org"])
    finally:
        images.opener = real


def food_pictures(s):
    print("Pictures of single foods")
    other = s.household("three@example.com", "Three")
    pic = lambda tok: s.ok("POST", "/api/items/lookup", {"names": ["Fresh kumquats"]}, tok)[0]["photo_id"]
    same("none until one is uploaded", (pic(OWNER), pic(other)), (None, None))
    own = s.upload(other, item="Kumquat")
    same("a household's own is only its own", (pic(OWNER), pic(other)), (None, own))
    shared = s.upload(OWNER, item="Kumquat")
    same("the owner's is everyone's, after their own", (pic(OWNER), pic(other)), (shared, own))
    s.ok("DELETE", f"/api/photos/{own}", tok=other)
    s.ok("DELETE", f"/api/photos/{shared}", tok=OWNER)
    same("removed: none again", (pic(OWNER), pic(other)), (None, None))
    same("there is no finder any more", s.call("POST", "/api/items/photo", {"name": "Kumquat"}, OWNER)[0] in (404, 405), True)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    folder = Path(sys.argv[1]).resolve()
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Give an empty scratch folder.")
    with Scratch(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 8773) as s:
        library(s)
        on_a_plan(s)
        no_lookups(s)
        food_pictures(s)
    sys.exit(report(problems, "Recipes and food pictures are shown to the right people, and nothing is looked up on TheMealDB."))


if __name__ == "__main__":
    main()
