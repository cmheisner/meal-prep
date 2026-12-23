"""Content cleanup: recipes switched out of the starter library, no TheMealDB lookups, and the AI picture tools.

    venv\\Scripts\\python.exe tools\\content_check.py <empty scratch folder> [port, default 8773]

It starts its own server (tools/scratch_server.py) on made-up data, runs tools/imagegen/swap.py and gen.py on that
data folder (picture making is stubbed: nothing is generated and no other machine is contacted) and checks:
a recipe with only "In the starter library" turned off keeps everything and is the owner's household's alone, also
after a restart; food and recipe pictures are never looked up on TheMealDB; swap.py replaces only what it should,
forgets only the plain "no picture found" rows and does nothing the second time; gen.py keeps the review page's clicks
made while it was working.
"""
import io
import json
import os
import subprocess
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
    from server.foodwords import item_words

    asked = []

    def net(req, *a, **kw):
        asked.append(req.full_url)
        return io.BytesIO(b'{"query": {"pages": {}}}')

    real, urllib.request.urlopen = urllib.request.urlopen, net
    try:
        images.ITEM_DIR = s.folder / "nothing"
        same("a food the library doesn't have", images.find_item(item_words("banana"), item_words, loose=True), None)
        same("and nothing was asked online", asked, [])
        same("no cover found", images.find_photo("Zz banana bread", "Baking"), None)
        same("covers are looked up on Commons only", sorted({u.split("/")[2] for u in asked}), ["commons.wikimedia.org"])
    finally:
        urllib.request.urlopen = real


def removed_on_purpose(s):
    """item_tried says why a food has no picture. Returns nothing; leaves rows for swap() to meet."""
    print("Why a food has no picture")
    why = lambda k: [(r["found"], r["removed"]) for r in query(s, "SELECT found, removed FROM item_tried WHERE item_key=?", k)]
    pics = s.folder / "itempics"
    pics.mkdir(exist_ok=True)
    (pics / "rice.jpg").write_bytes(b"made-up rice")
    (pics / "index.json").write_text(json.dumps({"Rice": "rice.jpg"}), encoding="utf-8")
    pid = s.ok("POST", "/api/items/photo", {"name": "Rice"}, OWNER)["id"]
    s.ok("DELETE", f"/api/photos/{pid}", tok=OWNER)
    same("a picture removed on purpose", why("rice"), [(0, 1)])
    (pics / "index.json").unlink()
    same("nothing found when looking again", s.call("POST", "/api/items/photo", {"name": "Rice"}, OWNER)[0], 404)
    same("it stays marked as removed", why("rice"), [(0, 1)])
    for name in ("kumquat", "durian"):
        same(f"no picture of {name}", s.call("POST", "/api/items/photo", {"name": name}, OWNER)[0], 404)
    same("a plain miss", why("kumquat"), [(0, 0)])
    change(s, "INSERT INTO item_tried(item_key, tried_at, found) VALUES('quince', '2026-01-01T00:00:00', 0)")  # from before


def photo_row(s, name, url, recipe=None, item=""):
    (s.folder / "photos" / name).write_bytes(PNG + name.encode())
    return change(s, "INSERT INTO photos(kind, caption, filename, content_type, created_at, source_url, bytes, item_key, recipe_id) "
                     "VALUES('professional', 'old', ?, 'image/png', '2026-01-01', ?, 1, ?, ?)", name, url, item, recipe)


def swap(s, rid):
    """Returns the ids the gen.py checks use."""
    print("swap.py")
    aigen = s.folder / "aigen"
    (aigen / "img").mkdir(parents=True)
    ids = {"cover": photo_row(s, "c1.png", "https://www.themealdb.com/meal/1", rid),
           "undecided": photo_row(s, "c2.png", "https://www.themealdb.com/meal/2", rid),
           "changed": photo_row(s, "c3.png", "https://commons.wikimedia.org/wiki/File:Mine.png", rid),
           "milk": photo_row(s, "m.png", MEALDB + "ingredients/Milk-Small.png", item="milk"),
           "milk later": photo_row(s, "m2.png", MEALDB + "ingredients/Milk-Small.png", item="whole milk"),  # not in the manifest
           "id reused": photo_row(s, "e.png", MEALDB + "ingredients/Egg-Small.png", item="egg")}
    change(s, "UPDATE recipes SET cover_photo_id=? WHERE id=?", ids["cover"], rid)
    man = {}

    def job(jid, kind, title, photo_ids, **more):
        man[jid] = {"id": jid, "kind": kind, "title": title, "photo_ids": photo_ids, "old": "", "w": 8, "h": 8,
                    "prompt": "made up", "seed": 1, "attempt": 0, **more}
        (aigen / "img" / f"{jid}.jpg").write_bytes(f"new picture {jid}".encode())

    for k in ("cover", "undecided", "changed"):
        job(f"cover-{ids[k]}", "cover", "Zz plum pudding", [ids[k]])
    for name, rows in (("Milk", [ids["milk"], ids["id reused"]]), ("Rice", []), ("Kumquat", []), ("Quince", [])):
        job(f"item-{name.lower()}", "item", name, rows, name=name, src_names=[name])
    (aigen / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    dec = {k: "keep" for k in man if k != f"cover-{ids['undecided']}"}
    (aigen / "decisions.json").write_text(json.dumps(dec), encoding="utf-8")
    (aigen / "ingredients_raw.json").write_text(json.dumps({"meals": [{"strIngredient": n} for n in
                                                ("Milk", "Rice", "Kumquat", "Quince")]}), encoding="utf-8")

    def run(*args):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "imagegen" / "swap.py"), *args], env=s.env, cwd=s.folder,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, **QUIET)
        if r.returncode:
            problems.append(f"swap.py {args} failed: {(r.stdout + r.stderr)[-600:]}")
        return r.stdout

    def state():
        return (query(s, "SELECT * FROM photos ORDER BY id"), query(s, "SELECT * FROM item_tried ORDER BY item_key"),
                {f.relative_to(s.folder).as_posix(): f.read_bytes() for d in ("photos", "itempics", "backups")
                 for f in (s.folder / d).rglob("*") if f.is_file()})

    row = lambda k: query(s, "SELECT * FROM photos WHERE id=?", ids[k])[0]
    was = {k: row(k) for k in ids}
    start = state()
    run()
    same("the dry run changes nothing", state(), start)
    out = run("--apply")
    for k, jid in (("cover", f"cover-{ids['cover']}"), ("milk", "item-milk"), ("milk later", "item-milk")):
        r, new = row(k), (aigen / "img" / f"{jid}.jpg").read_bytes()
        same(f"{k}: the row holds the new picture", (r["filename"] != was[k]["filename"], (s.folder / "photos" / r["filename"]).read_bytes(),
             r["bytes"], r["caption"], r["source_url"], r["content_type"]),
             (True, new, len(new), "AI-generated image", "ai:flux1-schnell", "image/jpeg"))
        same(f"{k}: the old file is gone, and in the backup",
             ((s.folder / "photos" / was[k]["filename"]).exists(), len(list(s.folder.glob(f"backups/pre-aigen-*/photos/{was[k]['filename']}")))),
             (False, 1))
    for k in ("undecided", "changed", "id reused"):
        same(f"{k}: untouched", (row(k), (s.folder / "photos" / was[k]["filename"]).exists()), (was[k], True))
    same("the recipe keeps its cover", query(s, "SELECT cover_photo_id FROM recipes WHERE id=?", rid)[0]["cover_photo_id"], ids["cover"])
    same("says what it skipped and what is left", ("2 rows skipped" in out, "2 rows will still hold" in out), (True, True))
    same("the library", sorted(json.loads((s.folder / "itempics" / "index.json").read_text(encoding="utf-8"))),
         ["Kumquat", "Milk", "Quince", "Rice"])
    same("forgotten: the plain miss the library has now. Kept: removed on purpose, from before, still not in the library",
         [r["item_key"] for r in query(s, "SELECT item_key FROM item_tried WHERE found=0 ORDER BY item_key")], ["durian", "quince", "rice"])
    after = state()
    out = run("--apply")
    same("a second run changes nothing", state(), after)
    same("and says so", "swapped 0 rows" in out, True)
    return ids


class Picture:
    def __init__(self, prompt):
        self.prompt = prompt

    def convert(self, _):
        return self

    def save(self, path, **_):
        Path(path).write_bytes(b"remade: " + self.prompt.encode())


def redo(s, ids):
    print("gen.py --redo-marked, with the review page in use")
    os.environ["MEALPREP_DATA_DIR"] = str(s.folder)
    sys.path.insert(0, str(ROOT / "tools" / "imagegen"))
    import gen

    aigen = s.folder / "aigen"
    read = lambda name: json.loads((aigen / name).read_text(encoding="utf-8"))
    cover, milk = f"cover-{ids['cover']}", "item-milk"
    jobs = {j["id"]: j for j in gen.build_jobs(read("manifest.json"))}
    same("a swapped picture can still be remade, and keeps its rows",
         [jobs.get(k, {}).get("photo_ids") for k in (cover, milk)], [[ids["cover"]], [ids["milk"], ids["id reused"]]])

    def decide(k, v):  # what a click in the review page saves
        (aigen / "decisions.json").write_text(json.dumps({**read("decisions.json"), k: v}), encoding="utf-8")

    def run(click):
        class Box:
            def __init__(self, *_):
                pass

            def make(self, prompt, *_):
                decide(*click)
                return Picture(prompt)

            def close(self):
                pass

        gen.Remote = Box
        sys.argv = ["gen.py", "--redo-marked", "--remote", "nobody@nowhere"]
        gen.main()

    decide(cover, "redo")
    run(("item-rice", "redo-later"))
    dec = read("decisions.json")
    same("the click made meanwhile is still there, the redo mark is gone", (dec.get("item-rice"), cover in dec), ("redo-later", False))
    same("the picture was remade", (aigen / "img" / f"{cover}.jpg").read_bytes().startswith(b"remade: "), True)
    same("the manifest still knows its row", read("manifest.json")[cover]["photo_ids"], [ids["cover"]])
    decide(milk, "redo")
    old = (aigen / "img" / f"{milk}.jpg").read_bytes()
    run((milk, "keep"))
    same("kept after all while being remade: left alone",
         (read("decisions.json")[milk], (aigen / "img" / f"{milk}.jpg").read_bytes()), ("keep", old))
    same("no lock or temporary files left", [f.name for f in aigen.iterdir() if f.suffix in (".lock", ".tmp")], [])


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    folder = Path(sys.argv[1]).resolve()
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Give an empty scratch folder.")
    with Scratch(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 8773) as s:
        rid = library(s)
        no_lookups(s)
        removed_on_purpose(s)
        ids = swap(s, rid)
        redo(s, ids)
    sys.exit(report(problems, "The content cleanup does what it promises."))


if __name__ == "__main__":
    main()
