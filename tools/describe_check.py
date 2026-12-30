"""Descriptions of recipes and foods: saved, copied, cut to length, private when the recipe or food is, and filled in by an import.

    venv\\Scripts\\python.exe tools\\describe_check.py <empty scratch folder> [port, default 8774]

It starts its own server (tools/scratch_server.py) on made-up data. It also takes the column out of the scratch database, as
in one from before, and starts the server on that; loads a made-up USDA food again (nothing is downloaded); and reads
made-up recipe pages, with their steps' numbers. Pasted text is checked by tools/recipeparse_check.js.
"""
import json
import os
import sys
from pathlib import Path

from content_check import change, problems, query, same
from scratch_server import OWNER, ROOT, Scratch, report

SOUP = "A thick zz lentil soup with lemon. One pot, and it keeps for days."
LONG = ("A made-up stew that is long on purpose. It goes on about what is in it, where it came from and who likes it. "
        "This last sentence is the one that has to go, because with it the text is over the limit of two hundred.")
FOOD = {"serving": "1 cup", "serving_g": 100, "kcal": 90, "protein_g": 4, "carbs_g": 12, "fat_g": 2}


def recipes(s, other):
    print("Recipes")
    put = lambda rid, body, tok=OWNER: s.call("PUT", f"/api/recipes/{rid}", body, tok)[0]
    get = lambda rid, tok=OWNER: s.ok("GET", f"/api/recipes/{rid}", tok=tok)
    step = s.upload(OWNER, kind="step")
    rid = s.ok("POST", "/api/recipes", {
        "title": "Zz lentil soup", "description": f"  {SOUP.replace('. ', '.  ')}\n", "servings": 2, "notes": "made up",
        "ingredients": [{"item": "zz lentils", "qty": "1", "unit": "cup", "prep": "rinsed", "section": "Pot"},
                        {"item": "zz oil", "qty": "1", "unit": "cup", "eaten": "1 tbsp"}],
        "steps": [{"text": "Rinse the lentils.", "phase": "prep", "photo_id": step, "video_url": "https://example.com/a.mp4"},
                  {"text": "Boil."}]}, OWNER)["id"]
    bare = s.ok("POST", "/api/recipes", {"title": "Zz toast"}, OWNER)["id"]
    same("saved in one line, notes apart", [get(rid)[k] for k in ("description", "notes")], [SOUP, "made up"])
    same("empty when none is given", get(bare)["description"], "")
    listed = lambda path, tok=OWNER: {r["id"]: r["description"] for r in s.ok("GET", path, tok=tok)}
    same("in the list", [listed("/api/recipes")[i] for i in (rid, bare)], [SOUP, ""])
    same("in the ideas", listed("/api/ideas?limit=-1")[rid], SOUP)

    before = get(rid)
    put(rid, {"title": "Zz lentil soup"})
    put(rid, {"favorite": 0})
    same("an update without it leaves it alone", get(rid)["description"], SOUP)
    same("on its own", put(rid, {"description": "Soup."}), 200)
    after, skip = get(rid), ("description", "updated_at")
    same("it is changed", after["description"], "Soup.")
    same("and nothing else is", {k: v for k, v in after.items() if k not in skip}, {k: v for k, v in before.items() if k not in skip})
    same("the step kept its picture and video", [after["steps"][0][k] for k in ("photo_id", "video_url")], [step, "https://example.com/a.mp4"])

    put(rid, {"description": LONG})
    same("too long: whole sentences", get(rid)["description"], LONG[:LONG.index(" This last")])
    put(rid, {"description": "word " * 60})
    same("too long, no sentence: whole words", get(rid)["description"], "word " * 39 + "word…")
    put(rid, {"description": "x" * 200})
    same("200 is fine", get(rid)["description"], "x" * 200)
    for v in ("", None, ["a"], 7):
        put(rid, {"description": "Soup."})
        same(f"{v!r} is saved without an error", put(rid, {"description": v}), 200)
        same(f"{v!r} empties it", get(rid)["description"], "")
    put(rid, {"description": SOUP})
    same("a copy has it", get(s.ok("POST", f"/api/recipes/{rid}/copy", {}, OWNER)["id"])["description"], SOUP)

    # the first household's recipes are the starter library's only when it says so
    s.ok("PUT", f"/api/recipes/{rid}", {"library": 0}, OWNER)
    same("another household: not the recipe", s.call("GET", f"/api/recipes/{rid}", tok=other)[0], 404)
    same("nor a change of it", put(rid, {"description": "Mine."}, other), 404)
    seen = [s.ok("GET", p, tok=other) for p in ("/api/recipes", "/api/recipes?q=lentil", "/api/ideas?limit=-1", "/api/export",
                                                "/api/plan?start=2000-01-01&end=2100-01-01")]
    same("nor its description anywhere", SOUP in json.dumps(seen, ensure_ascii=False), False)
    s.ok("PUT", f"/api/recipes/{rid}", {"library": 1}, OWNER)
    same("a library recipe: everyone reads it", get(rid, other)["description"], SOUP)
    same("only its household changes it", (put(rid, {"description": "Mine."}, other), get(rid)["description"]), (409, SOUP))
    mine = s.ok("POST", f"/api/recipes/{rid}/copy", {}, other)["id"]
    put(mine, {"description": "Our own."}, other)
    same("their copy is theirs", [get(mine, other)["description"], get(rid)["description"]], ["Our own.", SOUP])
    s.ok("POST", "/api/plan", {"date": "2030-01-01", "slot": "Dinner", "recipe_id": rid, "servings": 1}, other)
    planned = lambda: s.ok("GET", "/api/plan?start=2030-01-01&end=2030-01-01", tok=other)[0]["recipe_description"]
    same("on a planned meal", planned(), SOUP)
    for body in ({"name": "zz cooked soup", "meal": True, "recipe_id": rid}, {"name": "zz lentils", "recipe_id": rid}, {"name": "zz salt"}):
        s.ok("POST", "/api/fridge", body, other)
    kitchen = lambda: {i["name"]: i["recipe_description"] for i in s.ok("GET", "/api/fridge", tok=other)}
    same("on a cooked meal in the kitchen, not on what was bought for one", kitchen(), {"zz cooked soup": SOUP, "zz lentils": None, "zz salt": None})
    s.ok("PUT", f"/api/recipes/{rid}", {"library": 0}, OWNER)
    same("still once the recipe is private again, as long as they have it on their plan", (planned(), kitchen()["zz cooked soup"]), (SOUP, SOUP))
    s.ok("DELETE", f"/api/plan/{s.ok('GET', '/api/plan?start=2030-01-01&end=2030-01-01', tok=other)[0]['id']}", tok=other)
    same("and then not", (set(kitchen().values()), s.call("GET", f"/api/recipes/{rid}", tok=other)[0]), ({None}, 404))
    same("in the export", {r["id"]: r["description"] for r in s.ok("GET", "/api/export", tok=other)["recipes"]}, {mine: "Our own."})
    return rid


def foods(s, other):
    print("Foods")
    text = "A soft zz root. Sweet when roasted."
    find = lambda q, tok: [(f["name"], f["description"]) for f in s.ok("GET", f"/api/foods?q={q}", tok=tok)]
    fid = s.ok("POST", "/api/foods", {"name": "zzturnip", "description": text + " ", "shared": True, **FOOD}, OWNER)["id"]
    same("in the search", find("zzturnip", other), [("zzturnip", text)])
    same("as an ingredient's food", s.ok("GET", "/api/foods/match?item=zzturnip", tok=other)["foods"][0]["description"], text)
    edit = lambda i, tok, **more: s.ok("PUT", f"/api/foods/{i}", {"name": "zzturnip", **FOOD, **more}, tok)
    same("an update without it leaves it alone", edit(fid, OWNER)["description"], text)
    copy = edit(fid, other, kcal=80)
    same("a household's own version keeps it", (copy["id"] != fid, copy["description"]), (True, text))
    edit(fid, other, description="Ours.")
    same("changed in their version only", [find("zzturnip", t) for t in (other, OWNER)], [[("zzturnip", "Ours.")], [("zzturnip", text)]])
    same("too long", edit(fid, OWNER, description=LONG)["description"], LONG[:LONG.index(" This last")])
    same("emptied", edit(fid, OWNER, description="")["description"], "")
    edit(fid, OWNER, description=text)

    label = {"name": "zzcracker", "brand": "Zz", **FOOD}
    s.ok("POST", "/api/foods/label", {**label, "description": "Thin and salty."}, other)
    s.ok("POST", "/api/foods/label", {**label, "kcal": 95}, other)
    same("a label read again leaves it alone", find("zzcracker", other), [("zzcracker", "Thin and salty.")])
    seen = [s.ok("GET", p, tok=OWNER) for p in ("/api/foods?limit=0", "/api/foods/match?item=zzcracker", "/api/export")]
    same("another household doesn't see it", [t in json.dumps(seen) for t in ("Thin and salty.", "Ours.")], [False, False])
    return fid


def usda(s):
    print("The USDA import, run again")
    os.environ["MEALPREP_DATA_DIR"] = str(s.folder)  # before it is imported: it takes its database from here
    sys.path.insert(0, str(ROOT))
    from importer import import_usda

    same("on the scratch database", import_usda.DB_PATH, s.folder / "mealprep.db")
    row = {"source": "usda", "source_id": "zz1", "name": "Zzbeans, raw", "food_group": "Beans", "serving": "1 cup", "serving_g": 100,
           "per100": '{"kcal":90}', "portions": "[]", "package": "", **{k: None for k in import_usda.NUTR_COLS}, "kcal": 90}
    import_usda.load([row])
    fid = query(s, "SELECT id FROM foods WHERE source_id='zz1'")[0]["id"]
    change(s, "UPDATE foods SET description='Small beans.' WHERE id=?", fid)
    import_usda.load([{**row, "name": "Zzbeans, dry", "kcal": 91}])
    same("the food is updated and keeps it", query(s, "SELECT name, kcal, edited, description FROM foods WHERE id=?", fid),
         [{"name": "Zzbeans, dry", "kcal": 91, "edited": 0, "description": "Small beans."}])


def old_database(s, rid, fid):
    print("A database from before")
    s.stop()
    rows = lambda: {t: [{k: v for k, v in r.items() if k != "description"} for r in query(s, f"SELECT * FROM {t} ORDER BY id")]
                    for t in ("recipes", "foods", "ingredients", "steps")}
    before = rows()
    for t in ("recipes", "foods"):
        change(s, f"ALTER TABLE {t} DROP COLUMN description")
    s.start()
    same("opens with everything in it", rows(), before)
    same("and the descriptions empty", [query(s, f"SELECT DISTINCT description AS d FROM {t}") for t in ("recipes", "foods")], [[{"d": ""}]] * 2)
    s.ok("PUT", f"/api/recipes/{rid}", {"description": SOUP}, OWNER)
    s.restart()
    same("a second start keeps them", s.ok("GET", f"/api/recipes/{rid}", tok=OWNER)["description"], SOUP)
    same("foods answer too", s.ok("PUT", f"/api/foods/{fid}", {"name": "zzturnip", **FOOD, "description": "Root."}, OWNER)["description"], "Root.")


def page(**recipe):
    from server import recipe_import

    ld = {"@context": "https://schema.org", "@type": "Recipe", "name": "Zz pie", "recipeIngredient": ["1 zz crust"], **recipe}
    return recipe_import.parse(f'<script type="application/ld+json">{json.dumps(ld)}</script>', "https://example.com/pie")


def imports():
    print("Recipe pages")
    r = page(description="<p>A zz pie &amp; its crust.</p>\n<p>Good cold.</p>")
    same("the page's description", (r["description"], r.get("notes") or ""), ("A zz pie & its crust. Good cold.", ""))
    same("none", page()["description"], "")
    same("a long one", page(description=LONG)["description"], LONG[:LONG.index(" This last")])
    dots = "Bake it at approx. " + "9 or so " * 30
    got = page(description=dots)["description"]
    same("not cut at an abbreviation", (got[-1], 190 < len(got) <= 200, dots.startswith(got[:-1])), ("…", True, True))
    steps = lambda text: [x["text"] for x in page(recipeInstructions=text)["steps"]]
    same("numbers of a list go", steps("1. Chop.\n2) Rinse.\n3: Dry.\nStep 4: Dress.\n5.Toss.\n12. Serve.\n6. 2 cups of zz go in."),
         ["Chop.", "Rinse.", "Dry.", "Dress.", "Toss.", "Serve.", "2 cups of zz go in."])
    keep = ["1.5 cups of zz go in.", "12.5 oz of zz is plenty.", "1:30 later, stir.", "10-12 minutes, then stir.", "2 cups of zz go in."]
    same("amounts and times stay", steps("\n".join(keep)), keep)
    same("both", steps("1. Chop. 2. 1.5 cups of zz go in. 3. Stir."), ["Chop.", "1.5 cups of zz go in.", "Stir."])


def origins(s, other):
    """Which online source a food came from: Open Food Facts has to be credited, and its rows told apart (ODbL)."""
    print("Where foods found online come from")
    get = lambda name, tok: next((f for f in s.ok("GET", f"/api/foods?q={name}", tok=tok) if f["name"] == name), {}).get("origin")
    add = lambda name, tok, **more: s.ok("POST", "/api/foods/label", {"name": name, **FOOD, **more}, tok)["id"]
    fid = add("zzbar", other, online=True, origin="off")
    add("zzbun", other, online=True, origin="fdc")
    add("zzold", other, online=True)
    add("zzodd", other, online=True, origin="<b>x</b>")
    add("zzpack", other, origin="off")  # read from a package: not from there, whatever it says
    add("zztyped", other, typed=True, origin="off")
    same("saved with the food", [get(n, other) for n in ("zzbar", "zzbun", "zzold", "zzodd", "zzpack", "zztyped")], ["off", "fdc", "", "", "", ""])
    s.ok("PUT", f"/api/foods/{fid}", {"name": "zzbar", "serving": "1 bar", "serving_g": 40, "kcal": 111}, other)
    same("still known after changing its numbers", get("zzbar", other), "off")
    add("zzbar", other, online=True, origin="fdc")
    same("found again in the other source", get("zzbar", other), "fdc")
    add("zzshared", OWNER, online=True, origin="off", shared=True)
    shared = next(f for f in s.ok("GET", "/api/foods?q=zzshared", tok=other) if f["name"] == "zzshared")
    mine = s.ok("PUT", f"/api/foods/{shared['id']}", {"name": "zzshared", "serving": "1 cup", "serving_g": 90, "kcal": 5}, other)["id"]
    same("a household's own version of one", (mine != shared["id"], get("zzshared", other)), (True, "off"))
    s.ok("POST", "/api/foods", {"name": "zzplain", "kcal": 5, "origin": "off'"}, other)
    same("anything else is left out", get("zzplain", other), "")
    same("in the download", {f["name"]: f["origin"] for f in s.ok("GET", "/api/export", tok=other)["foods"] if f["name"] in ("zzbar", "zzshared")},
         {"zzbar": "fdc", "zzshared": "off"})


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    folder = Path(sys.argv[1]).resolve()
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Give an empty scratch folder.")
    with Scratch(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 8774) as s:
        other = s.household("two@example.com", "Two")
        rid = recipes(s, other)
        fid = foods(s, other)
        usda(s)
        origins(s, other)
        old_database(s, rid, fid)
    imports()
    sys.exit(report(problems, "Descriptions are kept, cut to length, copied, private where they should be, and filled in from a page."))


if __name__ == "__main__":
    main()
