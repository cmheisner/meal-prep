"""What the + button's sheets need from the server: water, trying a planned meal out before it is saved, what is free in the
kitchen, and stores on Google Maps.

    venv\\Scripts\\python.exe tools\\plus_check.py <empty scratch folder> [port, default 8777]

It starts its own server (tools/scratch_server.py) on made-up data. Google is a stand-in: nothing here goes on the
network. The database first loses everything this added, to see an older one grow it back with nothing lost.
"""
import json
import random
import re
import socket
import sqlite3
import sys
import threading
import time
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scratch_server import KEY, OPERATOR, PASSWORD, Scratch, report  # noqa: E402

from server import places  # noqa: E402  (no database in it)

OWNER = "key:" + KEY
MAPS_KEY = "AIza-made-up-key-for-the-check"
FTID, FTID_ID = "0x6b12ae37b47f5b37:0x8eaddfcd1b32ca52", "ChIJN1t_tDeuEmsRUsoyG83frY4"  # from Google's own examples
OTHER_ID = "ChIJgUbEo8cfqokR5lP9_Wh_DaM"
TODAY = date.today()
problems: list[str] = []

# Stands in for server/places.py's one way out: answers from google.json, and writes down who was asked what.
STUB = '''
import json
from pathlib import Path
from server import places
HERE = Path(__file__).parent

def fake(host, method, path, headers, body=None, seconds=0, limit=0):
    with open(HERE / "asked.txt", "a", encoding="utf-8") as f:
        f.write(json.dumps([host, method, path, headers, (body or b"").decode()]) + "\\n")
    r = json.loads((HERE / "google.json").read_text(encoding="utf-8")).get(host + path)
    if r is None or r == "down":
        raise places.Unreachable("no connection")
    return r[0], r[1], json.dumps(r[2]).encode()

places._https = fake
from server.app import app
'''


def same(what, got, want):
    if got != want:
        problems.append(f"{what}: {str(got)[:500]} instead of {str(want)[:500]}")
        print("  !!", problems[-1], flush=True)


def true(what, ok, more=""):
    if not ok:
        problems.append(f"{what} {str(more)[:500]}")
        print("  !!", problems[-1], flush=True)


def day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def query(s, sql, *args) -> list[dict]:
    con = s.db()
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def change(s, sql, *args) -> None:
    con = s.db()
    try:
        with con:
            con.execute(sql, args)
    finally:
        con.close()


def snapshot(s) -> dict:
    """Every row of every table, but the change counter and what is only counted."""
    con = s.db()
    try:
        out = {}
        for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            if t not in ("rate_limits", "auth_sessions", "sessions"):
                out[t] = sorted((json.dumps(dict(r), sort_keys=True) for r in con.execute(f"SELECT * FROM {t}")))
        out["meta"] = [r for r in out["meta"] if '"version"' not in r]
        return out
    finally:
        con.close()


def differ(a: dict, b: dict) -> str:
    return "; ".join(f"{t}: -{[x for x in a[t] if x not in b[t]]} +{[x for x in b[t] if x not in a[t]]}" for t in a if a[t] != b[t])


def version(s, tok) -> int:
    return s.ok("GET", "/api/version", tok=tok)["version"]


def refused(s, what, status, method, path, body=None, tok=None):
    code, r = s.call(method, path, body, tok)
    same(f"{what}: refused", code, status)
    text = r.get("detail") if isinstance(r, dict) else ""
    true(f"{what}: says why in words", isinstance(text, str) and len(text) > 5, r)
    true(f"{what}: doesn't show the key", MAPS_KEY not in str(r), r)
    return text


# ---- an older database

NEW = {"plan": ("mods", "skip"), "plan_repeat": ("mods",), "profiles": ("water_on", "water_goal_oz"),
       "stores": ("place_id", "maps_url", "address", "shared")}


def older_database(s, tok):
    print("A database from before", flush=True)
    rid = recipe(s, tok, "Zz oats", [("oats", "1", "cup")])
    s.ok("POST", "/api/plan", {"date": day(1), "recipe_id": rid, "servings": 1}, tok)
    s.ok("POST", "/api/prices/stores", {"name": "Old Store"}, tok)
    s.stop()
    before = snapshot(s)
    con = s.db()
    with con:
        con.execute("DROP TABLE water_log")
        con.execute("DROP INDEX ix_stores_shared")
        for t, cols in NEW.items():
            for c in cols:
                con.execute(f"ALTER TABLE {t} DROP COLUMN {c}")
    con.close()
    s.start()
    same("the same rows, with the new columns empty", differ(before, snapshot(s)), "")
    s.restart()
    same("and again after another start", differ(before, snapshot(s)), "")
    same("its plan still reads", len(s.ok("GET", f"/api/plan?start={day(1)}&end={day(1)}", tok=tok)), 1)
    clear(s, tok)


# ---- water

def water(s, ann, mate, ben):
    print("Water", flush=True)
    me = lambda tok: s.ok("GET", "/api/auth/me", tok=tok)["profile"]["id"]
    a, m, b = me(ann), me(mate), me(ben)
    get = lambda tok, d=day(0), p="": s.ok("GET", f"/api/water?date={d}{p}", tok=tok)
    same("off, nothing drunk, 64 oz without a weight", get(ann, p=f"&profile_id={a}"), {"on": False, "oz": 0, "goal_oz": 64})
    s.ok("PUT", f"/api/profiles/{a}", {"water_on": True, "weight_lb": 150, "height_in": 65, "share_diary": 1, "share_weight": 1, "share_profile": 1}, ann)
    same("by weight", get(ann), {"on": True, "oz": 0, "goal_oz": 75})
    s.ok("PUT", f"/api/profiles/{a}", {"target_mode": "standard"}, ann)
    same("the standard day doesn't use the weight", get(ann)["goal_oz"], 64)
    s.ok("PUT", f"/api/profiles/{a}", {"target_mode": "own", "water_goal_oz": 80}, ann)
    one = s.ok("POST", "/api/water", {"profile_id": a, "date": day(0), "oz": 8}, ann)
    two = s.ok("POST", "/api/water", {"date": day(0), "oz": 12.5}, ann)
    s.ok("POST", "/api/water", {"profile_id": a, "date": day(-1), "oz": 30}, ann)
    same("the day's total", ((one["oz"], one["goal_oz"]), (two["oz"], two["goal_oz"])), ((8, 80), (20.5, 80)))
    same("each day by itself", (get(ann)["oz"], get(ann, day(-1))["oz"], get(ann, day(1))["oz"]), (20.5, 30, 0))
    same("Undo", s.ok("DELETE", f"/api/water/{two['id']}", tok=ann), {"ok": True, "oz": 8, "goal_oz": 80})
    refused(s, "Undo twice", 404, "DELETE", f"/api/water/{two['id']}", tok=ann)
    s.ok("PUT", f"/api/profiles/{a}", {"water_goal_oz": None}, ann)
    same("back to by weight", get(ann)["goal_oz"], 75)
    s.ok("PUT", f"/api/profiles/{a}", {"name": "Ann"}, ann)
    same("an older app's save leaves it on", get(ann)["on"], True)

    for v in (0, -8, 201, 1e9, "a lot", None, True, "nan", "inf", [8]):
        refused(s, f"{v!r} oz", 400, "POST", "/api/water", {"date": day(0), "oz": v}, ann)
    for v in (7, 301, -1, "nan", "a lot", True):
        refused(s, f"a goal of {v!r}", 400, "PUT", f"/api/profiles/{a}", {"water_goal_oz": v}, ann)
    refused(s, "a day that isn't one", 400, "POST", "/api/water", {"date": "2026-02-31", "oz": 8}, ann)
    same("none of that counted", get(ann)["oz"], 8)

    # everything of hers is shared with the household, and still nobody sees this
    for who, tok, code in (("a housemate", mate, 409), ("another household", ben, 409)):
        refused(s, f"{who} reads it", code, "GET", f"/api/water?profile_id={a}&date={day(0)}", tok=tok)
        refused(s, f"{who} adds to it", code, "POST", "/api/water", {"profile_id": a, "date": day(0), "oz": 8}, tok)
        refused(s, f"{who} takes some back", 404, "DELETE", f"/api/water/{one['id']}", tok=tok)
    same("not signed in", [s.call("GET", "/api/water")[0], s.call("GET", "/api/water", tok=OWNER)[0]], [401, 428])
    seen = {p["id"]: p for p in s.ok("GET", "/api/profiles", tok=mate)}
    same("a housemate sees her shared weight, not her water", (seen[a].get("weight_lb"), [k for k in seen[a] if "water" in k]), (150, []))
    same("she sees her own", [{p["id"]: p for p in s.ok("GET", "/api/profiles", tok=ann)}[a][k] for k in ("water_on", "water_goal_oz")], [1, None])
    same("her own export has it", len(s.ok("GET", "/api/export", tok=ann)["water_log"]), 2)
    ex = s.ok("GET", "/api/export", tok=mate)
    same("a housemate's doesn't", (ex["water_log"], [k for p in ex["profiles"] if p["id"] == a for k in p if "water" in k]), ([], []))
    same("the old key's doesn't either", s.ok("GET", "/api/export", tok=OWNER)["water_log"], [])
    pid = s.ok("POST", "/api/profiles", {"name": "Wat", "password": "oldpass", "water_on": 1, "water_goal_oz": 90}, OWNER)
    old = f"{OWNER}:{pid['token']}"
    same("someone on the old sign-in", get(old), {"on": True, "oz": 0, "goal_oz": 90})
    s.ok("POST", "/api/water", {"date": day(0), "oz": 8}, old)
    s.ok("DELETE", f"/api/profiles/{pid['id']}", tok=old)
    same("goes with the person", query(s, "SELECT * FROM water_log WHERE profile_id=?", pid["id"]), [])


# ---- planning

def recipe(s, tok, title, ings, servings=1) -> int:
    return s.ok("POST", "/api/recipes", {"title": title, "servings": servings, "ingredients": [
        {"item": i[0], "qty": i[1], "unit": i[2], **(i[3] if len(i) > 3 else {})} for i in ings]}, tok)["id"]


def clear(s, tok):
    """An empty plan, kitchen and grocery list for this household."""
    hid = s.ok("GET", "/api/household", tok=tok)["id"]
    con = s.db()
    with con:
        for t in ("plan", "plan_repeat", "fridge", "grocery", "item_use", "stores", "prices", "price_pref"):
            con.execute(f"DELETE FROM {t} WHERE household_id=?", (hid,))
    con.close()


def stock(s, tok, **food):
    return {n: s.ok("POST", "/api/fridge", {"name": n.replace("_", " "), "qty": q}, tok)["id"] for n, q in food.items()}


def groceries(s, tok) -> dict:
    return {g["name"]: g["qty"] for g in s.ok("GET", "/api/grocery", tok=tok)}


def undo(s, tok, res, stop=False):
    """As the app does it."""
    s.ok("DELETE", f"/api/plan/{res['id']}{'?stop=true' if stop else ''}", tok=tok)
    s.ok("POST", "/api/grocery/undo", {"added": res["shop"]["added"], "merged": res["shop"]["merged"]}, tok)


def try_plan(s, tok, what, body) -> tuple[dict, dict]:
    """Preview, then plan: the preview changes nothing at all and says what planning then does. Returns both answers."""
    before, v = snapshot(s), version(s, tok)
    pre = s.ok("POST", "/api/plan/preview", body, tok)
    same(f"{what}: a preview changes nothing", differ(before, snapshot(s)), "")
    same(f"{what}: and no other device hears of it", version(s, tok), v)
    for side in ("have", "buy"):
        keys = [x["key"] for x in pre[side]]
        same(f"{what}: each ingredient once in {side}", len(set(keys)), len(keys))
    res = s.ok("POST", "/api/plan", body, tok)
    same(f"{what}: from the kitchen", {x["item"] for x in pre["have"]}, set(res["shop"]["from_fridge"]))
    held = {r["name"] for r in query(s, "SELECT f.name FROM plan_use u JOIN fridge f ON f.id=u.fridge_id WHERE u.plan_id=?", res["id"])}
    same(f"{what}: something is set aside just when it says so", bool(held), bool(pre["have"]))
    links: dict = {}
    for r in query(s, "SELECT g.name, l.qty FROM grocery_plan l JOIN grocery g ON g.id=l.grocery_id WHERE l.plan_id=? ORDER BY l.id", res["id"]):
        links.setdefault(r["name"].lower(), []).append(r["qty"])
    said: dict = {}
    for x in pre["buy"]:
        said.setdefault(x["item"].lower(), []).append(x["list_qty"])
    same(f"{what}: on the list", sorted(links), sorted(said))
    if all(len(v) == 1 for v in (*links.values(), *said.values())):
        same(f"{what}: how much goes on the list", links, said)
    return pre, res


def planning(s, tok):
    print("Trying a planned meal out, and leaving parts of it out", flush=True)
    clear(s, tok)
    rice = recipe(s, tok, "Egg fried rice", [("eggs", "2", ""), ("salt", "", "")])
    tacos = recipe(s, tok, "Breakfast tacos", [("tortillas", "4", ""), ("cheddar cheese", "2", "oz"), ("eggs", "2", ""), ("avocado", "1", ""),
                                               ("salt", "", "")])
    kitchen = stock(s, tok, eggs="2", tortillas="10", cheddar_cheese="8 oz", salt="")
    d = date.fromisoformat(day(3))
    s.ok("POST", "/api/plan", {"date": d.isoformat(), "recipe_id": rice, "servings": 1}, tok)
    before = snapshot(s)
    pre, res = try_plan(s, tok, "tacos", {"recipe_id": tacos, "servings": 1, "date": day(5)})
    pick = lambda side, k: next(({n: x.get(n) for n in ("item", "qty", "why")} for x in pre[side] if x["key"] == k), None)
    same("have", [(x["key"], x["item"], x["qty"]) for x in pre["have"]],
         [("tortilla", "tortillas", "4"), ("cheddar cheese", "cheddar cheese", "2 oz"), ("salt", "salt", "")])
    same("the eggs are somebody else's", pick("buy", "egg"), {"item": "eggs", "qty": "2", "why": f"Your 2 are saved for {d:%a} Egg fried rice"})
    same("the avocado just isn't there", pick("buy", "avocado"), {"item": "avocado", "qty": "1", "why": ""})
    fr = {f["name"]: f for f in s.ok("GET", "/api/fridge", tok=tok)}
    free = lambda n: tuple(fr[n][k] for k in ("held_qty", "free_qty", "free_pct"))
    same("free: eggs, tortillas, cheddar, salt", [free(n) for n in ("eggs", "tortillas", "cheddar cheese", "salt")],
         [("2", "0", 0), ("4", "6", 60), ("2 oz", "6 oz", 75), ("", "", None)])
    undo(s, tok, res)
    same("Undo", differ(before, snapshot(s)), "")

    keys = lambda n, sv, dd: {x["key"] for side in ("have", "buy") for x in s.ok("POST", "/api/plan/preview", {"recipe_id": n, "servings": sv, "date": dd}, tok)[side]}
    same("keys stay when the servings or the day change", keys(tacos, 1, day(5)), keys(tacos, 7, day(9)))

    # skip: one the kitchen has, one to buy, and one that isn't an ingredient
    res = s.ok("POST", "/api/plan", {"date": day(5), "recipe_id": tacos, "servings": 1, "skip": ["tortilla", "avocado", "zz", 5, None]}, tok)
    used = {r["fridge_id"] for r in query(s, "SELECT fridge_id FROM plan_use WHERE plan_id=?", res["id"])}
    same("skip: not set aside, not listed", (kitchen["tortillas"] in used, kitchen["cheddar_cheese"] in used, sorted(groceries(s, tok))), (False, True, ["eggs"]))
    same("skip: the rest of the answer", (res["shop"]["from_fridge"], len(res["shop"]["ids"])), (["cheddar cheese", "salt"], 1))
    plan = next(p for p in s.ok("GET", f"/api/plan?start={day(5)}&end={day(5)}", tok=tok) if p["id"] == res["id"])
    same("skip: the week's shopping doesn't bring them back", (plan["shopped"], s.ok("POST", "/api/plan/shop", {"start": day(0), "end": day(9)}, tok)["ids"]), (1, []))
    mid = snapshot(s)
    made = s.ok("POST", f"/api/plan/{res['id']}/made", {}, tok)
    fr = {f["name"]: f["qty"] for f in s.ok("GET", "/api/fridge", tok=tok)}
    same("skip: Made it leaves the tortillas", (fr["tortillas"], fr["cheddar cheese"], "tortillas" in made["used"]), ("10", "6 oz", False))
    s.ok("POST", "/api/made/undo", {"undo": made["undo"]}, tok)
    same("skip: Undo of Made it", differ(strip_ids(mid, "plan_use"), strip_ids(snapshot(s), "plan_use")), "")
    undo(s, tok, res)
    same("skip: Undo", differ(before, snapshot(s)), "")
    for junk in ("tortilla", {"a": 1}, 5, [], None):
        res = s.ok("POST", "/api/plan", {"date": day(5), "recipe_id": tacos, "servings": 1, "skip": junk}, tok)
        same(f"skip {junk!r} is no skip", len(res["shop"]["from_fridge"]), 3)
        undo(s, tok, res)
    same("all skipped", [s.ok("POST", "/api/plan", {"date": day(5), "recipe_id": tacos, "servings": 1, "skip": sorted(keys(tacos, 1, day(5)))}, tok)["shop"][k]
                         for k in ("ids", "from_fridge")], [[], []])

    # the kitchen has a part of it
    clear(s, tok)
    stock(s, tok, eggs="4")
    s.ok("POST", "/api/plan", {"date": day(1), "recipe_id": rice, "servings": 1}, tok)
    omelet = recipe(s, tok, "Omelet", [("large eggs", "3", "")])
    pre, res = try_plan(s, tok, "a part", {"recipe_id": omelet, "servings": 1, "date": day(2)})
    d = date.fromisoformat(day(1))
    same("a part: both, with one key", ([(x["key"], x["qty"]) for x in pre["have"]], [(x["key"], x["qty"], x["why"]) for x in pre["buy"]]),
         ([("egg", "2")], [("egg", "1", f"2 of your 4 are saved for {d:%a} Egg fried rice")]))
    undo(s, tok, res)
    before = snapshot(s)
    for skip, want in (("egg", (0, 0)), ("have:egg", (0, 1)), ("buy:egg", (1, 0))):
        res = s.ok("POST", "/api/plan", {"date": day(2), "recipe_id": omelet, "servings": 1, "skip": [skip]}, tok)
        same(f"a part: skip {skip}", (len(res["shop"]["from_fridge"]), len(res["shop"]["ids"])), want)
        undo(s, tok, res)
        same(f"a part: Undo of skip {skip}", differ(before, snapshot(s)), "")
    s.ok("POST", "/api/plan", {"date": day(2), "recipe_id": omelet, "servings": 1}, tok)
    pre = s.ok("POST", "/api/plan/preview", {"recipe_id": omelet, "servings": 1, "date": day(20)}, tok)
    same("two meals hold it", pre["buy"][0]["why"], f"Your 4 are saved for {d:%a} Egg fried rice and {date.fromisoformat(day(2)):%a} Omelet")

    # this time's changes
    clear(s, tok)
    stock(s, tok, tortillas="10", bacon="8 oz")
    mods = {"skip": ["avocado"], "swap": {"eggs": {"item": "tofu", "qty": "4", "unit": "oz"}}, "add": [{"item": "bacon", "qty": "2", "unit": "oz"}]}
    pre, res = try_plan(s, tok, "changes", {"recipe_id": tacos, "servings": 1, "date": day(1), "mods": mods})
    same("changes: what it takes", ({x["key"] for x in pre["have"]}, {x["key"] for x in pre["buy"]}), ({"tortilla", "bacon"}, {"cheddar cheese", "tofu", "salt"}))
    # as the Plan page sends it, and as the recipe page and cook mode do when nothing was changed there
    kept = lambda: {f["name"]: f["qty"] for f in s.ok("GET", "/api/fridge", tok=tok)}
    for body, want in ((None, ("6", "6 oz")), ({}, ("6", "6 oz")), ({"mods": {}}, ("6", "6 oz")), ({"mods": {"skip": [], "swap": {}, "add": []}}, ("6", "6 oz")),
                       ({"mods": None}, ("6", "6 oz")), ({"mods": {"skip": ["tortillas"]}}, ("10", "8 oz"))):  # the last one: changed again while cooking
        made = s.ok("POST", f"/api/plan/{res['id']}/made", body, tok)
        same(f"changes: Made it with {body}", kept(), {"tortillas": want[0], "bacon": want[1]})
        s.ok("POST", "/api/made/undo", {"undo": made["undo"]}, tok)
    same("changes: and all put back", kept(), {"tortillas": "10", "bacon": "8 oz"})

    refused(s, "a preview of no recipe", 400, "POST", "/api/plan/preview", {"servings": 1}, tok)
    refused(s, "a preview of a recipe that isn't there", 404, "POST", "/api/plan/preview", {"recipe_id": 999999, "servings": 1}, tok)
    for k, junk in (("recipe_id", "x"), ("recipe_id", []), ("servings", "x"), ("servings", -1), ("servings", "nan"), ("date", 5), ("slot", [])):
        for path in ("/api/plan/preview", "/api/plan"):
            refused(s, f"{path} with {k} {junk!r}", 400, "POST", path, {"recipe_id": tacos, "servings": 1, "date": day(1), k: junk}, tok)
    before, v = snapshot(s), version(s, tok)
    s.ok("POST", "/api/plan/preview", {"recipe_id": tacos}, tok)
    same("only a recipe is enough", (differ(before, snapshot(s)), version(s, tok)), ("", v))


def strip_ids(snap: dict, table: str) -> dict:
    return {**snap, table: sorted(json.dumps({k: v for k, v in json.loads(r).items() if k != "id"}) for r in snap[table])}


def joining_rows(s, tok):
    print("Rows that are on the list already", flush=True)
    clear(s, tok)
    s.ok("POST", "/api/grocery", {"items": [{"name": "white rice", "qty": ""}, {"name": "eggs", "qty": "6", "note": "brown ones"},
                                            {"name": "avocado", "qty": "2"}, {"name": "milk", "qty": "1 gallon"}]}, tok)
    a = recipe(s, tok, "Rice bowl", [("white rice", "1", "cup"), ("eggs", "2", "", {"prep": "beaten"}), ("avocado", "1", ""), ("butter", "2", "tbsp"),
                                     ("butter", "1", "tbsp", {"section": "Sauce"}), ("bagels", "3", "")])
    b = recipe(s, tok, "Rice pudding", [("white rice", "2", "cup"), ("milk", "4", "cup"), ("bagels", "4", "")])
    snaps, done = [snapshot(s)], []
    for n, (rid, d) in enumerate(((a, 1), (b, 2), (a, 3))):
        done.append(try_plan(s, tok, f"meal {n + 1}", {"recipe_id": rid, "servings": 1, "date": day(d)})[1])
        snaps.append(snapshot(s))
    true("the butter is one line", [x["qty"] for x in s.ok("POST", "/api/plan/preview", {"recipe_id": a, "servings": 1, "date": day(1)}, tok)["buy"]
                                    if x["key"] == "butter"] == ["3 tbsp"])
    for n in (2, 1, 0):
        undo(s, tok, done[n])
        same(f"Undo of meal {n + 1} puts every row back, notes too", differ(snaps[n], snapshot(s)), "")


def every_day(s, tok):
    print("Every-day meals", flush=True)
    clear(s, tok)
    latte = recipe(s, tok, "Latte", [("coffee beans", "1", "oz"), ("milk", "1", "cup")])
    stock(s, tok, coffee_beans="4 oz", milk="1 gallon")
    before = snapshot(s)
    body = {"recipe_id": latte, "servings": 1, "date": day(0), "slot": "Breakfast", "repeat": "daily"}
    pre, res = try_plan(s, tok, "every day", body)
    same("it says what runs out soon", [x["item"] for x in pre["low"]], ["coffee beans"])
    same("and that goes on the list", sorted(groceries(s, tok)), ["coffee beans"])
    same("14 days ahead", len(s.ok("GET", f"/api/plan?start={day(0)}&end={day(20)}", tok=tok)), 14)
    fr = {f["name"]: f for f in s.ok("GET", "/api/fridge", tok=tok)}
    same("only the first day holds food", (fr["coffee beans"]["held_qty"], fr["coffee beans"]["free_pct"], fr["coffee beans"]["daily"]["days"]), ("1 oz", 75, 4))
    undo(s, tok, res, stop=True)
    same("Undo", differ(before, snapshot(s)), "")
    res = s.ok("POST", "/api/plan", {**body, "skip": ["coffee bean"]}, tok)
    s.ok("GET", f"/api/plan?start={day(0)}&end={day(20)}", tok=tok)
    s.ok("GET", "/api/fridge", tok=tok)
    same("skipped: not listed for running low either", groceries(s, tok), {})
    undo(s, tok, res, stop=True)
    same("Undo with a skip", differ(before, snapshot(s)), "")
    s.ok("POST", "/api/plan", {**body, "mods": {"skip": ["milk"]}}, tok)
    change(s, "UPDATE plan SET date=? WHERE date=? AND repeat_id IS NOT NULL", day(-1), day(3))
    s.ok("GET", f"/api/plan?start={day(0)}&end={day(20)}", tok=tok)
    same("without milk, every day", {f["name"]: f["qty"] for f in s.ok("GET", "/api/fridge", tok=tok)}, {"coffee beans": "3 oz", "milk": "1 gallon"})


def free_is_free(s, tok, what, d) -> int:
    """What a kitchen row says is free is what another meal can have: that much comes from the kitchen, twice that doesn't.
    Returns how many rows could be tried."""
    n = 0
    for f in s.ok("GET", "/api/fridge", tok=tok):
        pct, m = f["free_pct"], re.fullmatch(r"((?:\d+ )?\d+/\d+|\d*\.?\d+)(?: ([a-z]+(?: [a-z]+)?))?", f["free_qty"])
        true(f"{what}: {f['name']}: a share of what is there", pct is None or 0 <= pct <= 100, f)
        if pct is None or not m:
            continue
        amt = sum(float(Fraction(x)) for x in m[1].split())

        def to_buy(q: str) -> list:
            rid = recipe(s, tok, "Just this", [(f["name"], q, m[2] or "")])
            pre = s.ok("POST", "/api/plan/preview", {"date": d, "recipe_id": rid, "servings": 1}, tok)
            s.ok("DELETE", f"/api/recipes/{rid}", tok=tok)
            return [x["item"] for x in pre["buy"]]
        said = f"{what}: {f['free_qty']} of {f['name']} ({f['qty']}, held {f['held_qty'] or 'none'})"
        if amt:
            same(f"{said} is free", to_buy(m[1]), [])
        true(f"{said}, and more than that isn't", to_buy(f"{amt * 2 or 1:g}"))
        n += 1
    return n


def shuffled(s, tok, n=40):
    """Made-up kitchens, lists and recipes: preview = plan, and Undo always leads back."""
    print("Any mix of amounts", flush=True)
    r = random.Random(7)
    foods = {"eggs": ["2", "6", "12", ""], "milk": ["1 cup", "1 gallon", "8 fl oz", "250 ml"], "flour": ["2 cup", "1 lb", "3 tbsp", "2 lb bag"],
             "butter": ["2 tbsp", "4 oz", "1 stick"], "black beans": ["1 can", "2 × 15 oz can", "8 oz", "1 cup"], "salt": ["", "1 tsp"],
             "rice": ["1 cup", "2 lb", ""], "cheddar cheese": ["8 oz", "1 cup", "2 slice"], "onion": ["1", "2 medium", "1/2 cup"]}
    clear(s, tok)
    tried = 0
    for i in range(n):
        if i % 8 == 0:
            clear(s, tok)
            for f in r.sample(sorted(foods), 5):
                s.ok("POST", "/api/fridge", {"name": f, "qty": r.choice(foods[f])}, tok)
            for f in r.sample(sorted(foods), 3):
                s.ok("POST", "/api/grocery", {"name": f, "qty": r.choice(foods[f]), "note": r.choice(["", "the good one"])}, tok)
        ings = []
        for f in r.sample(sorted(foods), r.randint(2, 6)):
            q, u = (r.choice(foods[f]).split(" ", 1) + [""])[:2]
            ings.append((f, q, u if "×" not in u else "can"))
        rid = recipe(s, tok, f"Mix {i}", ings, servings=r.randint(1, 4))
        body = {"recipe_id": rid, "servings": r.randint(1, 6), "date": day(r.randint(0, 9))}
        before = snapshot(s)
        pre, res = try_plan(s, tok, f"mix {i}", body)
        tried += free_is_free(s, tok, f"mix {i}", body["date"])
        undo(s, tok, res)
        same(f"mix {i}: Undo {ings}", differ(before, snapshot(s)), "")
        if r.random() < .6:
            skip = r.sample([x["key"] for side in ("have", "buy") for x in pre[side]], k=min(2, len(pre["have"]) + len(pre["buy"])))
            res = s.ok("POST", "/api/plan", {**body, "skip": skip}, tok)
            got = {x["key"] for side in ("have", "buy") for x in pre[side]} - set(skip)
            true(f"mix {i}: skipped {skip}", len(res["shop"]["from_fridge"]) + len(res["shop"]["ids"]) >= len(got), res)
            if r.random() < .5:  # (else it stays, and the next ones plan around it)
                undo(s, tok, res)
                same(f"mix {i}: Undo with a skip", differ(before, snapshot(s)), "")
    true("enough amounts tried against what is free", tried > n, tried)


def kitchen(s, tok):
    print("What is free in the kitchen", flush=True)
    clear(s, tok)
    kit = stock(s, tok, flour="1 lb", beans="2 × 15 oz can", soup="4 servings", eggs="3", oil="", cocoa="1 cup", honey="2 cup + 1 lb",
                milk="8 fl oz", beef="2 kg", vanilla="1 cup")
    change(s, "UPDATE fridge SET meal=1 WHERE id=?", kit["soup"])
    pid = s.ok("POST", "/api/plan", {"date": day(1), "slot": "Dinner", "note": "x"}, tok)["id"]
    made = s.ok("POST", "/api/plan", {"date": day(-1), "slot": "Dinner", "note": "y"}, tok)["id"]
    change(s, "UPDATE plan SET made_at='2026-01-01' WHERE id=?", made)
    con = s.db()
    with con:
        for p, f, q in ((pid, "flour", "8 oz"), (pid, "beans", "15 oz"), (pid, "eggs", "2"), (pid, "eggs", "2"), (made, "cocoa", "1 cup"),
                        (pid, "oil", ""), (pid, "honey", "1 cup"), (pid, "milk", "16 tsp"), (pid, "beef", "1 lb"), (pid, "vanilla", "1 tsp")):
            con.execute("INSERT INTO plan_use(plan_id, fridge_id, qty) VALUES(?,?,?)", (p, kit[f], q))
    con.close()
    s.ok("POST", "/api/plan", {"date": day(2), "leftover_id": kit["soup"], "servings": 1}, tok)
    got = {f["name"]: tuple(f[k] for k in ("qty", "held_qty", "free_qty", "free_pct")) for f in s.ok("GET", "/api/fridge", tok=tok)}
    same("half a pound", got["flour"], ("1 lb", "1/2 lb", "1/2 lb", 50))
    same("one can of two", got["beans"], ("2 × 15 oz can", "1 × 15 oz can", "1 × 15 oz can", 50))
    same("leftovers planned", got["soup"], ("4 servings", "1 serving", "3 servings", 75))
    same("more held than there is", got["eggs"], ("3", "3", "0", 0))
    same("no amount", got["oil"], ("", "", "", None))
    same("a meal already made holds nothing", got["cocoa"], ("1 cup", "", "1 cup", 100))
    same("the row's own unit", (got["milk"], got["beef"]), (("8 fl oz", "2.67 fl oz", "5.33 fl oz", 67), ("2 kg", "0.45 kg", "1.55 kg", 77)))
    same("too little to say in cups", got["vanilla"], ("1 cup", "1 tsp", "0.98 cup", 98))
    same("two units in one row", got["honey"], ("2 cups + 1 lb", "1 cup", "1 cup + 1 lb", None))
    change(s, "UPDATE plan_use SET qty='1 cup' WHERE fridge_id=?", kit["flour"])
    f = next(f for f in s.ok("GET", "/api/fridge", tok=tok) if f["name"] == "flour")
    same("cups of a row in pounds", (f["held_qty"], f["free_qty"], f["free_pct"]), ("1 cup", "", None))
    same("the kitchen still says for which meals", [set(u) for u in f["planned"]], [{"qty", "date", "slot", "leftover", "title"}])


def shared_lists(s, tok, op):
    """A household that shares its kitchen and grocery list with the owner's."""
    print("A shared kitchen and grocery list", flush=True)
    hid = s.ok("GET", "/api/household", tok=tok)["id"]
    s.ok("POST", "/api/prices/stores", {"name": "Corner", "maps_url": link("Corner Shop, 1 High St"), "shared": 1}, tok)
    s.ok("POST", "/api/prices/stores", {"name": "Corner"}, op)
    s.ok("POST", "/api/prices/stores", {"name": "Barn", "place_id": OTHER_ID, "shared": 1}, tok)
    s.ok("POST", f"/api/households/{hid}/sharing", {"pin": "1234", "share": {"kitchen": True, "grocery": True}}, OWNER)
    rows = {r["name"]: r for r in query(s, "SELECT * FROM stores WHERE household_id=1")}
    same("its stores join the owner's, with their places, shared with nobody", [(rows[n]["place_id"], rows[n]["address"], rows[n]["shared"]) for n in ("Corner", "Barn")],
         [(FTID_ID, "1 High St", 0), (OTHER_ID, "", 0)])
    s.ok("POST", "/api/fridge", {"name": "zzeggs", "qty": "4"}, op)
    private = recipe(s, op, "Private pie", [("zzeggs", "3", "")])
    same("(a recipe of its own, not the starter library's)", query(s, "SELECT library FROM recipes WHERE id=?", private), [{"library": 0}])
    mine = recipe(s, tok, "Zz omelet", [("zzeggs", "3", "")])
    s.ok("POST", "/api/plan", {"date": day(1), "recipe_id": private, "servings": 1}, op)
    before = snapshot(s)
    pre, res = try_plan(s, tok, "shared kitchen", {"recipe_id": mine, "servings": 1, "date": day(2)})
    same("held by the other household's meal, whose title stays theirs", pre["buy"][0]["why"], f"3 of your 4 are saved for a meal on {date.fromisoformat(day(1)):%a}")
    undo(s, tok, res)
    same("Undo on shared lists", differ(before, snapshot(s)), "")
    s.ok("POST", "/api/prices/stores", {"name": "Barn", "shared": 1}, op)
    s.ok("POST", f"/api/households/{hid}/sharing", {"pin": "1234", "share": {"kitchen": False, "grocery": False}}, OWNER)
    rows = {r["name"]: r for r in query(s, "SELECT * FROM stores WHERE household_id=?", hid)}
    same("on its own again: copies, shared with nobody", [(rows[n]["place_id"], rows[n]["shared"]) for n in ("Corner", "Barn")], [(FTID_ID, 0), (OTHER_ID, 0)])
    for n in ("Corner", "Barn"):
        for t in (tok, op):
            s.ok("POST", "/api/prices/stores", {"name": n, "remove": True}, t)


# ---- stores

def link(text: str, ftid: str = FTID) -> str:
    return "https://maps.google.com/?q=" + text.replace(" ", "+") + "&ftid=" + ftid


def google(s, **answers):
    (s.folder / "google.json").write_text(json.dumps({k.replace("__", "/"): v for k, v in answers.items()}), encoding="utf-8")
    (s.folder / "asked.txt").write_text("", encoding="utf-8")


def asked(s) -> list:
    return [json.loads(x) for x in (s.folder / "asked.txt").read_text(encoding="utf-8").splitlines()]


def forget_limits(s):
    change(s, "DELETE FROM rate_limits WHERE key LIKE 'places%' OR key LIKE 'stores-%'")


def stores(s, ann, mate, ben):
    print("Stores", flush=True)
    clear(s, ann)
    clear(s, ben)
    get = lambda tok, n: next((x for x in s.ok("GET", "/api/prices", tok=tok)["stores"] if x["name"] == n), None)
    put = lambda tok, **b: s.ok("POST", "/api/prices/stores", b, tok)
    where = lambda x: x and tuple(x[k] for k in ("place_id", "maps_url", "address", "shared"))
    put(ann, name="Plain")
    same("only a name, as an older app adds it", where(get(ann, "Plain")), ("", "", "", 0))
    s.ok("POST", "/api/prices/receipt", {"store": "Till", "date": day(0), "items": [{"name": "zzbread", "paid": 3}]}, ann)
    same("one from a receipt", where(get(ann, "Till")), ("", "", "", 0))

    put(ann, name="Rosa's Market", place_id=FTID_ID, maps_url=link("Rosa's Market, 12 Oak St, Springfield"), address="somewhere else")
    url = f"https://www.google.com/maps/search/?api=1&query=Rosa%27s+Market%2C+12+Oak+St%2C+Springfield&query_place_id={FTID_ID}"
    same("from a pasted link: the link is built here, the address is the link's", where(get(ann, "Rosa's Market")), (FTID_ID, url, "12 Oak St, Springfield", 0))
    put(ann, name="Barn", place_id=OTHER_ID, address="1 Google Way", shared=0)
    same("from a search: no address is kept", where(get(ann, "Barn")), (OTHER_ID, f"https://www.google.com/maps/search/?api=1&query=Barn&query_place_id={OTHER_ID}", "", 0))
    put(ann, name="Rosa's Market", place_id=FTID_ID)
    same("the same place again keeps its address", get(ann, "Rosa's Market")["address"], "12 Oak St, Springfield")
    put(ann, name="Rosa's Market")
    put(ann, old="Rosa's Market", name="Rosa's")
    same("an older app's rename keeps it all", (where(get(ann, "Rosa's")), get(ann, "Rosa's Market")), ((FTID_ID, url, "12 Oak St, Springfield", 0), None))
    same("the list of names is as before", s.ok("GET", "/api/prices/stores", tok=ann), ["Barn", "Plain", "Rosa's", "Till"])

    find = lambda tok, q="": s.ok("GET", f"/api/stores/shared?q={q}", tok=tok)
    same("nobody finds it before it is shared", find(ben), [])
    put(ann, name="Rosa's", shared=1)
    want = [{"name": "Rosa's", "address": "12 Oak St, Springfield", "maps_url": url, "place_id": FTID_ID}]
    same("shared: name, address, link and place, and nothing else", find(ben), want)
    same("found by name, by street, by both", [find(ben, q) for q in ("rosa", "oak%20st", "ROSA%20spring", "zz", "%25", "_", "%5C")], [want] * 3 + [[]] * 4)
    same("not in her own list", (find(ann), find(mate)), ([], []))
    put(ann, old="Rosa's", name="Rosa's Market")
    same("renamed: still shared, by its new name", [x["name"] for x in find(ben)], ["Rosa's Market"])
    put(ben, **{k: want[0][k] for k in ("name", "maps_url", "place_id", "address")})
    same("another household takes it over whole", where(get(ben, "Rosa's")), (FTID_ID, url, "12 Oak St, Springfield", 0))
    same("and isn't offered it again", find(ben), [])
    s.ok("POST", "/api/prices/stores", {"name": "Rosa's", "remove": True}, ben)
    put(ann, name="Rosa's Market", shared=False)
    same("turned off: gone at once", find(ben), [])
    put(ann, name="Rosa's Market", shared=True)
    put(ann, name="Rosa's Market", place_id="", maps_url="")
    same("taken off the map: not shared either", (where(get(ann, "Rosa's Market")), find(ben)), (("", "", "", 0), []))
    put(ann, name="Barn", shared=1)
    put(ann, old="Barn", name="Rosa's Market")
    same("two stores made one keep the place", (where(get(ann, "Rosa's Market"))[0], [x["place_id"] for x in find(ben)]), (OTHER_ID, [OTHER_ID]))
    s.ok("POST", "/api/prices/stores", {"name": "Rosa's Market", "remove": True}, ann)
    same("removed: gone at once", (get(ann, "Rosa's Market"), find(ben)), (None, []))

    before = snapshot(s)
    for what, b in (("sharing a store without a place", {"name": "Plain", "shared": 1}),
                    ("a link to another site", {"name": "Plain", "maps_url": "https://example.com/maps/place/x"}),
                    ("a script for a link", {"name": "Plain", "maps_url": "javascript:alert(1)//https://www.google.com/maps/place/x"}),
                    ("a site that looks like Google", {"name": "Plain", "maps_url": "https://www.google.com.evil.example/maps/place/x"}),
                    ("directions home", {"name": "Plain", "maps_url": "https://www.google.com/maps/dir/Home/Rosa"}),
                    ("a place ID that isn't one", {"name": "Plain", "place_id": "x' OR 1=1 --"})):
        refused(s, what, 400, "POST", "/api/prices/stores", b, ann)
    same("and nothing of it was saved", differ(before, snapshot(s)), "")
    for i in range(50):
        put(ben, name=f"Many {i}", place_id=f"{OTHER_ID}{i}", shared=1)
    refused(s, "the 51st shared store", 409, "POST", "/api/prices/stores", {"name": "Many 50", "place_id": OTHER_ID, "shared": 1}, ben)
    same("a long list is cut", len(find(ann)), 30)
    clear(s, ben)
    ex = s.ok("GET", "/api/export", tok=ann)["stores"]
    same("in the export", sorted(x["name"] for x in ex), ["Plain", "Till"])
    same("not without signing in", [s.call("GET", p)[0] for p in ("/api/stores/shared", "/api/places?q=rosa", "/api/prices")] +
         [s.call("GET", p, tok=OWNER)[0] for p in ("/api/stores/shared", "/api/places?q=rosa")] +
         [s.call("POST", "/api/places/link", {"url": "x"})[0], s.call("POST", "/api/places/link", {"url": "x"}, OWNER)[0]], [401] * 3 + [428] * 2 + [401, 428])


def maps_search(s, ann, ben):
    print("Finding a store on Google Maps (a stand-in for Google)", flush=True)
    find = "places.googleapis.com/v1/places:autocomplete"
    good = {"suggestions": [
        {"placePrediction": {"placeId": FTID_ID, "text": {"text": "Rosa's Market, Oak St"}, "structuredFormat": {"mainText": {"text": "Rosa's Market"}, "secondaryText": {"text": "Oak St"}}}},
        {"placePrediction": {"placeId": OTHER_ID, "text": {"text": "Barn"}}}, {"queryPrediction": {"text": {"text": "markets"}}}, {"placePrediction": {"placeId": "bad id"}}]}
    google(s, **{find: [200, "", good]})
    same("without a key there is no search", (s.ok("GET", "/api/places?q=rosa", tok=ann), asked(s)), ({"on": False, "results": []}, []))
    s.restart(GOOGLE_MAPS_KEY=MAPS_KEY)
    same("too short to ask", (s.ok("GET", "/api/places?q=ro", tok=ann), s.ok("GET", "/api/places", tok=ann), asked(s)), ({"on": True, "results": []},) * 2 + ([],))
    r = s.ok("GET", "/api/places?q=%20rosa%20%20market%20", tok=ann)
    same("what it finds", r, {"on": True, "results": [{"place_id": FTID_ID, "name": "Rosa's Market", "address": "Oak St"}, {"place_id": OTHER_ID, "name": "Barn", "address": ""}]})
    host, method, path, headers, body = asked(s)[0]
    same("asked once, tidily", (len(asked(s)), method, json.loads(body)["input"], headers["X-Goog-Api-Key"]), (1, "POST", "rosa market", MAPS_KEY))
    true("asks Google for the ID, name and address only", headers["X-Goog-FieldMask"].count("suggestions.placePrediction.") == 3 and "*" not in headers["X-Goog-FieldMask"])
    true("and the key isn't in the address", MAPS_KEY not in path)
    for what, a in (("Google is down", "down"), ("Google says no", [403, "", {"error": {"message": f"API key {MAPS_KEY} not valid"}}]),
                    ("Google limits us", [429, "", {}]), ("Google answers nonsense", [200, "", ["x"]])):
        google(s, **{find: a})
        refused(s, what, 424, "GET", "/api/places?q=rosa", tok=ann)
    google(s, **{find: [200, "", {}]})
    same("nothing found", s.ok("GET", "/api/places?q=rosa", tok=ann), {"on": True, "results": []})
    forget_limits(s)
    codes = [s.call("GET", "/api/places?q=rosa", tok=ann)[0] for _ in range(42)]
    same("40 a minute for one person", (codes.count(200), codes[-2:]), (40, [429, 429]))
    same("somebody else still can", s.call("GET", "/api/places?q=rosa", tok=ben)[0], 200)
    con = s.db()
    with con:
        con.executemany("INSERT INTO rate_limits VALUES('places-all', ?)", [(time.time() - 3600,)] * 300)
    con.close()
    google(s, **{find: [200, "", {}]})
    refused(s, "300 a day for everyone, so it stays free", 429, "GET", "/api/places?q=rosa", tok=ben)
    same("Google isn't asked then", asked(s), [])
    forget_limits(s)
    true("the key isn't in the log", MAPS_KEY not in (s.folder / "server.out").read_text(encoding="utf-8", errors="replace"))
    true("the log says Google said no", "Google Maps search failed: HTTP 403" in (s.folder / "server.out").read_text(encoding="utf-8", errors="replace"))
    con = s.db()
    true("the key isn't in the database", not any(MAPS_KEY in str(tuple(r)) for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                                                  for r in con.execute(f"SELECT * FROM {t}")))
    con.close()


def maps_link(s, ann):
    print("Reading a pasted Maps link", flush=True)
    full = f"https://www.google.com/maps/place/Rosa's+Market/@40.71,-74.01,17z/data=!3m1!4b1!4m6!3m5!1s{FTID}!8m2!3d40.71!4d-74.01?entry=ttu"
    read = lambda url: s.ok("POST", "/api/places/link", {"url": url}, ann)
    google(s, **{"maps.app.goo.gl/abc": [302, full, ""], "goo.gl/maps/xyz": [301, "https://maps.app.goo.gl/abc", ""], "maps.app.goo.gl/gone": [404, "", ""],
                 "maps.app.goo.gl/evil": [302, "https://evil.example/maps/place/x", ""], "maps.app.goo.gl/home": [302, "http://192.168.1.1/maps/place/x", ""],
                 "maps.app.goo.gl/loop": [302, "/loop", ""], "maps.app.goo.gl/busy": [503, "", ""],
                 "maps.app.goo.gl/eu": [302, "https://consent.google.com/m?continue=" + full.replace("&", "%26").replace("?", "%3F") + "&gl=DE", ""]})
    want = {"name": "Rosa's Market", "address": "", "place_id": FTID_ID, "maps_url": f"https://www.google.com/maps/search/?api=1&query=Rosa%27s+Market&query_place_id={FTID_ID}"}
    same("a short link", (read("https://maps.app.goo.gl/abc"), [a[0] for a in asked(s)]), (want, ["maps.app.goo.gl"]))
    same("shared from a phone, with words around it", read("Rosa's Market\nhttps://maps.app.goo.gl/abc\n"), want)
    same("an old short link", read("goo.gl/maps/xyz"), want)
    same("by way of Google's consent page", read("https://maps.app.goo.gl/eu"), want)
    google_calls = len(asked(s))
    same("a full link needs nobody", (read(full), len(asked(s))), (want, google_calls))
    for what, url in (("a dead link", "https://maps.app.goo.gl/gone"), ("one that leaves Google", "https://maps.app.goo.gl/evil"),
                      ("one into the home network", "https://maps.app.goo.gl/home"), ("one that goes round in circles", "https://maps.app.goo.gl/loop"),
                      ("another site", "https://example.com/"), ("this PC", "http://127.0.0.1:8770/api/version"), ("not a link", "rosa's market"), ("nothing", ""),
                      ("a list", ["https://maps.app.goo.gl/abc"]), ("no link at all", None), ("other short links", "https://goo.gl/abc")):
        forget_limits(s)
        refused(s, what, 400, "POST", "/api/places/link", {"url": url}, ann)
    hosts = {a[0] for a in asked(s)}
    same("only the two short-link hosts were ever asked", hosts, {"maps.app.goo.gl", "goo.gl"})
    true("a loop stops", sum(a[2] == "/loop" for a in asked(s)) <= 4)
    for what, url in (("Google doesn't answer", "https://maps.app.goo.gl/none"), ("Google is busy", "https://maps.app.goo.gl/busy")):
        refused(s, what, 424, "POST", "/api/places/link", {"url": url}, ann)
    forget_limits(s)
    codes = [s.call("POST", "/api/places/link", {"url": full}, ann)[0] for _ in range(12)]
    same("10 a minute", codes, [200] * 10 + [429] * 2)
    forget_limits(s)


def link_shapes():
    """server/places.py by itself: the shapes links come in, and what it won't connect to."""
    print("Shapes of links, and where they may lead", flush=True)
    pid, addr = FTID_ID, "12 Oak St, Springfield, IL 62701"
    data = f"data=!4m2!3m1!1s{FTID}"
    ok = [
        (f"https://www.google.com/maps/place/Rosa's+Market,+12+Oak+St,+Springfield,+IL+62701/{data}?utm_source=mstt_1", ("Rosa's Market", addr, pid)),
        (f"https://maps.google.com?q=Rosa's%20Market,%2012%20Oak%20St,%20Springfield,%20IL%2062701&ftid={FTID}&entry=gps&g_st=ic", ("Rosa's Market", addr, pid)),
        (f"https://www.google.com/maps/preview/place/Rosa's+Market,+12+Oak+St,+Springfield,+IL+62701/@40.7,-74.0,17z/{data}", ("Rosa's Market", addr, pid)),
        (f"https://www.google.com/maps/u/1/place/Rosa's+Market/@40.7,-74.0,17z/{data}", ("Rosa's Market", "", pid)),
        (f"https://www.google.de/maps/place/Caf%C3%A9+Rosa/{data}", ("Café Rosa", "", pid)),
        (f"http://maps.google.co.uk/maps?q=Rosa's+Market&ftid={FTID}", ("Rosa's Market", "", pid)),
        ("https://www.google.com/maps/search/?api=1&query=Rosa%27s+Market&query_place_id=" + OTHER_ID, ("Rosa's Market", "", OTHER_ID)),
        (f"https://www.google.com/maps/place/Rosa's+Market/data=!4m6!3m5!1s{FTID}!8m2!3d1.5!4d2.5!16s%2Fg%2F1tg!19s{OTHER_ID}", ("Rosa's Market", "", OTHER_ID)),
        ("https://maps.google.com/?q=Rosa's+Market,+12+Oak+St,+Springfield,+IL+62701", ("Rosa's Market", addr, "")),
        ("https://www.google.com/maps/place/Rosa's+Market/@40.71,-74.01,17z", ("Rosa's Market", "", "")),
        ("https://www.google.com/maps/place/Rosa+%26+Sons,+Inc.,+12+Oak+St", ("Rosa & Sons, Inc.", "12 Oak St", "")),
        ("https://www.google.com/maps/place/Fish%2FChips/@1.5,2.5,17z", ("Fish/Chips", "", "")),
        (f"https://maps.app.goo.gl/?link=https://www.google.com/maps/place/Rosa's%2BMarket/{data}&apn=com.google", ("Rosa's Market", "", pid)),
    ]
    for url, want in ok:
        try:
            r = places.read(url)
        except places.NotAPlace as e:
            r = {"name": f"refused: {e}"}
        same(url[:90], (r["name"], r.get("address"), r.get("place_id")), want)
        if "maps_url" in r:
            true("the link it builds is Google's", r["maps_url"].startswith("https://www.google.com/maps/"), r)
            same("and reads the same again", places.read(r["maps_url"]), r)
    no = ["https://www.google.com/maps/dir/Home/Rosa's+Market", "https://maps.google.com/?saddr=1+Home+St&daddr=Rosa", "https://www.google.com/maps/@40.7,-74.0,15z",
          "https://www.google.com/maps/search/pizza/@40.7,-74.0,15z", "https://www.google.com/maps/search/?api=1&query=pizza", "https://maps.google.com/?q=pizza",
          "https://maps.google.com/?q=40.7,-74.0", "https://www.google.com/maps/place/40%C2%B042'46.0%22N+74%C2%B000'21.6%22W/@40.7,-74.0,17z",
          "https://www.google.com/maps/place/87G8P2X9%2B4F", "https://maps.google.com/?cid=10281119596374313554", f"https://www.google.com/maps/place/?q=place_id:{pid}",
          "https://www.google.com/maps", "https://www.google.com/maps/d/viewer?mid=1", "https://www.google.com/search?q=rosa", "https://www.google.com/url?q=https://evil.example",
          "https://google.com.evil.example/maps/place/Rosa", "https://evilgoogle.com/maps/place/Rosa", "https://www.google.com@evil.example/maps/place/Rosa",
          "https://evil@www.google.com/maps/place/Rosa", "https://www.google.com:8443/maps/place/Rosa", "file:///c:/x", "javascript:alert(1)", "https://[::1]/maps/place/x",
          "https://consent.google.com/m?continue=https://evil.example/maps/place/x", "https://consent.google.com/m", "http://[bad", ""]
    for url in no:
        try:
            same(f"refused: {url[:80]}", places.read(url), "a plain no")
        except places.NotAPlace as e:
            true(f"says what to do: {url[:60]}", "Share" in str(e), e)

    # the connection itself: nothing that isn't a public address, also when the name is allowed
    real = socket.getaddrinfo, socket.create_connection, places._tls
    opened: list = []
    try:
        socket.create_connection = lambda a, **k: opened.append(a) or (_ for _ in ()).throw(OSError("stopped here"))
        answer = lambda *ips: lambda *a, **k: [(2, 1, 6, "", (ip, 443)) for ip in ips]
        for ips in (["127.0.0.1"], ["192.168.1.1"], ["10.0.0.5"], ["169.254.169.254"], ["::1"], ["fe80::1%3"], ["fd00::1"], ["::ffff:192.168.1.1"], ["100.64.0.1"],
                    ["0.0.0.0"], ["224.0.0.1"], ["142.250.80.46", "127.0.0.1"], []):
            socket.getaddrinfo = answer(*ips)
            try:
                places.resolve("https://maps.app.goo.gl/abc")
                true(f"{ips} is refused", False)
            except places.Unreachable:
                pass
        same("never connected to a private address", opened, [])
        socket.getaddrinfo = answer("142.250.80.46")
        for u in ("https://maps.app.goo.gl/abc", "https://example.com/x", "https://maps.app.goo.gl.evil.example/abc", "https://goo.gl/abc", "https://maps.app.goo.gl:22/abc"):
            try:
                places.resolve(u)
            except (places.Unreachable, places.NotAPlace):
                pass
        same("connects to the address it checked, and only for a short link", opened, [("142.250.80.46", 443)])

        # an answer that never ends, a drop at a time; and one that is too big. From here on this PC plays Google.
        socket.getaddrinfo = real[0]
        srv = socket.create_server(("127.0.0.1", 0))

        def serve(what: str, first: bytes, more: bytes, every: float):
            c, _ = srv.accept()
            served.append(what)
            try:
                c.recv(4000)
                c.sendall(first)
                time.sleep(0 if first else 2)
                while more:
                    c.sendall(more)
                    time.sleep(every)
            except OSError:
                pass
            finally:
                c.close()

        class Plain:
            def wrap_socket(self, sock, server_hostname):
                names.append(server_hostname)
                return sock
        names, served = [], []
        places._tls, port, addresses = Plain(), srv.getsockname()[1], places._addresses
        socket.create_connection = lambda a, **k: real[1](("127.0.0.1", port), **k)
        places._addresses = lambda host: ["142.250.80.46"]
        big = b"HTTP/1.1 200 OK\r\n\r\n" + b"x" * 5000
        for what, first, more, every, limit in (("drop by drop", b"HTTP/1.1 302 Found\r\nX: ", b"a", .1, 0), ("silence", b"", b"", 0, 0), ("too much", big, b"", 0, 1000)):
            hold = threading.Thread(target=serve, args=(what, first, more, every), daemon=True)
            hold.start()
            t = time.monotonic()
            try:
                places._https("maps.app.goo.gl", "GET", "/abc", {}, seconds=1.0, limit=limit)
                true(f"{what}: given up", False)
            except places.Unreachable as e:
                true(f"{what}: in time", time.monotonic() - t < 1.8, f"{time.monotonic() - t:.1f}s")
            hold.join(5)
        same("each of them was really asked", served, ["drop by drop", "silence", "too much"])
        same("the certificate has to be the host's", set(names), {"maps.app.goo.gl"})
        places._addresses = addresses
        srv.close()
    finally:
        socket.getaddrinfo, socket.create_connection, places._tls = real
    true("certificates are checked", places._tls.check_hostname and places._tls.verify_mode.name == "CERT_REQUIRED")
    bad = "key\nwith a line break"  # http.client would put this in its error's text
    socket_was = socket.getaddrinfo
    try:
        socket.getaddrinfo = lambda *a, **k: (_ for _ in ()).throw(OSError(bad))
        places._https("x", "GET", "/", {"X-Goog-Api-Key": bad})
    except places.Unreachable as e:
        true("an error never holds the key", bad not in str(e) and e.__cause__ is None, e)
    finally:
        socket.getaddrinfo = socket_was


def goes_away(s, ann, mate, ben):
    print("Deleting", flush=True)
    a = s.ok("GET", "/api/auth/me", tok=ann)["profile"]["id"]
    s.ok("POST", "/api/water", {"date": day(0), "oz": 8}, ann)
    s.ok("GET", "/api/stores/shared", tok=ann)
    s.ok("POST", "/api/prices/stores", {"name": "Barn", "place_id": OTHER_ID, "shared": 1}, ann)
    s.ok("POST", "/api/auth/delete", {"password": PASSWORD}, ann)
    same("her water is gone, the household's store stays", (query(s, "SELECT * FROM water_log WHERE profile_id=?", a), [x["name"] for x in s.ok("GET", "/api/stores/shared", tok=ben)]),
         ([], ["Barn"]))
    same("and what was counted for her", query(s, "SELECT * FROM rate_limits WHERE key LIKE ?", f"%-me:{a}"), [])
    s.ok("POST", "/api/auth/delete", {"password": PASSWORD, "erase_household": True}, mate)
    same("the household goes: nobody finds its store", s.ok("GET", "/api/stores/shared", tok=ben), [])
    # the owner takes a household off (the old way), and moves a person
    r = s.ok("POST", "/api/households", {"pin": "1234", "name": "Keyed"}, OWNER)
    key = "key:" + r["key"]
    kay = s.ok("POST", "/api/profiles", {"name": "Kay", "password": "oldpass"}, key)
    k = f"{key}:{kay['token']}"
    s.ok("POST", "/api/water", {"date": day(0), "oz": 8}, k)
    s.ok("POST", "/api/prices/stores", {"name": "Barn", "place_id": OTHER_ID, "shared": 1}, k)
    same("shared by them", len(s.ok("GET", "/api/stores/shared", tok=ben)), 1)
    joe = s.ok("POST", "/api/profiles", {"name": "Joe", "password": "oldpass"}, OWNER)
    s.ok("POST", "/api/water", {"date": day(0), "oz": 24}, f"{OWNER}:{joe['token']}")
    s.ok("POST", f"/api/profiles/{joe['id']}/move", {"pin": "1234", "household_id": r["id"]}, OWNER)
    t = s.ok("POST", "/api/login", {"name": "Joe", "password": "oldpass"}, key)["token"]
    same("water moves with the person", s.ok("GET", "/api/water", tok=f"{key}:{t}")["oz"], 24)
    s.ok("POST", f"/api/households/{r['id']}/delete", {"pin": "1234"}, OWNER)
    same("a household taken off", (query(s, "SELECT * FROM water_log WHERE profile_id IN (?,?)", kay["id"], joe["id"]),
                                   query(s, "SELECT * FROM stores WHERE household_id=?", r["id"]), s.ok("GET", "/api/stores/shared", tok=ben)), ([], [], []))


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__))
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Use an empty folder.")
    link_shapes()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "places_stub.py").write_text(STUB, encoding="utf-8")
    (folder / "google.json").write_text("{}", encoding="utf-8")
    with Scratch(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 8777, app="places_stub:app", PYTHONPATH=folder.resolve()) as s:
        t = s.ok("POST", "/api/login", {"name": "Olive", "password": "oldpass"}, OWNER)["token"]
        op = s.ok("POST", "/api/auth/link", {"email": OPERATOR, "password": PASSWORD}, f"{OWNER}:{t}")["token"]
        ann = s.household("ann@example.com", "Ann")
        mate, ben = s.join(ann, "mate@example.com", "Mate"), s.household("ben@example.com", "Ben")
        older_database(s, ann)
        water(s, ann, mate, ben)
        planning(s, ann)
        joining_rows(s, ann)
        every_day(s, ann)
        kitchen(s, ann)
        shuffled(s, ann)
        stores(s, ann, mate, ben)
        shared_lists(s, ben, op)
        maps_search(s, ann, ben)
        maps_link(s, ann)
        goes_away(s, ann, mate, ben)
        log = (folder / "server.out").read_text(encoding="utf-8", errors="replace")
        for what in ("Exception in ASGI application", "Exception in thread"):  # (not a dropped connection: Windows logs those too)
            true("no errors in the server's log", what not in log, log[log.find(what):][:1500])
    if date.today() != TODAY:
        problems.append("Midnight passed while this ran, and its days are counted from yesterday: run it again.")
    sys.exit(report(problems, "Water, planning, the kitchen and stores do what they should."))


if __name__ == "__main__":
    main()
