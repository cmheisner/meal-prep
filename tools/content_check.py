"""What a new user sees of the content: recipes switched out of the starter library, no TheMealDB lookups, food pictures.

    venv\\Scripts\\python.exe tools\\content_check.py <empty scratch folder> [port, default 8773]

It starts its own server (tools/scratch_server.py) on made-up data and checks: a recipe with only "In the starter
library" turned off keeps everything and is the owner's household's alone, also after a restart; recipe pictures are
looked up on Wikimedia Commons only and food pictures nowhere; a food shows a picture only when somebody uploaded one.
The icons for everything else are checked by tools/foodicons_check.js.
"""
import io
import sys
import urllib.request
from pathlib import Path

from scratch_server import KEY, PNG, QUIET, ROOT, Scratch, report

OWNER = "key:" + KEY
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


def no_lookups(s):
    print("No TheMealDB lookups")
    sys.path.insert(0, str(ROOT))
    from server import images

    asked = []

    def net(req, *a, **kw):
        asked.append(req.full_url)
        return io.BytesIO(b'{"query": {"pages": {}}}')

    real, urllib.request.urlopen = urllib.request.urlopen, net
    try:
        same("no cover found", images.find_photo("Zz banana bread", "Baking"), None)
        same("covers are looked up on Commons only", sorted({u.split("/")[2] for u in asked}), ["commons.wikimedia.org"])
    finally:
        urllib.request.urlopen = real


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
        no_lookups(s)
        food_pictures(s)
    sys.exit(report(problems, "Recipes and food pictures are shown to the right people, and nothing is looked up on TheMealDB."))


if __name__ == "__main__":
    main()
