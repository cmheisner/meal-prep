"""Rehearse turning off the old sign-in (LEGACY_AUTH=0): everyone in household 1 moves to an email sign-in, the owner
confirms theirs, the old key goes off, and each of them must still see exactly what they saw before.

    venv\\Scripts\\python.exe tools\\legacy_off_check.py <empty scratch folder> [port, default 8774] [--copy-of data\\mealprep.db]

With --copy-of it runs on a copy of a real database (read-only, copied into the scratch folder and deleted at the end; it
prints paths and field names only, never what is in them). Without it, on made-up people.
"""
import argparse
import json
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
from scratch_server import KEY, OPERATOR, PASSWORD, QUIET, Scratch, report  # noqa: E402

problems: list[str] = []
# may differ on purpose: the change counter, how someone signs in, and what only the owner's own account may do (checked
# by itself below)
EXPECTED = {"version", "has_account", "has_password", "owner", "can_library", "can_change", "keeper", "exported_at"}


def same(what, got, want):
    print(("  ok  " if got == want else "  !!  ") + what, flush=True)
    if got != want:
        problems.append(f"{what}: {str(got)[:200]} instead of {str(want)[:200]}")


def strip(x):
    if isinstance(x, dict):
        return {k: strip(v) for k, v in x.items() if k not in EXPECTED}
    return [strip(v) for v in x] if isinstance(x, list) else x


def where(a, b, path="") -> str:
    """Where two answers differ first: field names and positions only."""
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                return where(a.get(k), b.get(k), f"{path}.{k if k in ('detail',) or re.fullmatch('[a-z_0-9]+', str(k)) else '?'}")
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{path} has {len(b)} instead of {len(a)}"
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return where(x, y, f"{path}[{i}]")
    return path or "all of it"


def seed(s: Scratch):
    """Three made-up people in household 1, each with something of their own."""
    key = "key:" + KEY
    first = s.ok("POST", "/api/login", {"name": "Olive", "password": "oldpass"}, key)
    people = [first] + [s.ok("POST", "/api/profiles", {"name": n, "password": "oldpass"}, key) for n in ("Omar", "Oda")]
    rid = s.ok("POST", "/api/recipes", {"title": "Bean chili", "servings": 4, "ingredients": [{"item": "beans", "quantity": "2", "unit": "cans"}],
                                        "steps": [{"text": "Cook."}]}, key)["id"]
    s.ok("POST", "/api/foods", {"name": "Test beans", "kcal": 100, "protein_g": 7, "carbs_g": 18, "fat_g": 1, "shared": True}, key)
    s.ok("POST", "/api/grocery", {"item": "Rice", "quantity": "1 bag"}, key)
    s.ok("POST", "/api/fridge", {"name": "Milk", "location": "fridge"}, key)
    s.ok("POST", "/api/notes", {"title": "Freezer tips", "body": "Label it."}, key)
    s.ok("POST", "/api/plan", {"date": "2026-01-05", "slot": "Dinner", "recipe_id": rid}, key)
    for i, p in enumerate(people):
        tok = f"{key}:{p['token']}"
        s.ok("PUT", f"/api/profiles/{p['id']}", {"height_in": 64 + i, "goal_weight_lb": 140 + i}, tok)
        s.ok("POST", f"/api/profiles/{p['id']}/weights", {"weight_lb": 150 + i, "date": "2026-01-02"}, tok)
        s.ok("POST", "/api/diary", {"profile_id": p["id"], "date": "2026-01-03", "slot": "Lunch", "text": "Soup", "kcal": 200 + i}, tok)


def paths(s: Scratch, pid: int) -> list[str]:
    """Everything this person's app can read (not /api/foods/online, which asks other servers)."""
    with s.db() as con:
        ids = lambda q: [r[0] for r in con.execute(q)]
        recipes = ids("SELECT id FROM recipes WHERE household_id=1 ORDER BY id DESC LIMIT 25")
        people = ids("SELECT id FROM profiles WHERE household_id=1")
        kitchen = ids("SELECT id FROM fridge WHERE household_id=1 LIMIT 5")
    con.close()
    return ["/api/version", "/api/profiles", "/api/recipes", "/api/categories", "/api/grocery", "/api/varieties/prefs", "/api/fridge",
            "/api/plan?start=2020-01-01&end=2030-01-01", "/api/ideas", "/api/foods?limit=0", "/api/foods/groups", "/api/notes", "/api/photos",
            "/api/household", "/api/household/invites", "/api/prices", "/api/prices/stores", "/api/prices/grocery", "/api/foods/match?item=rice",
            "/api/scan/status", "/api/export", "/api/swaps/always", f"/api/diary/last-slots?profile_id={pid}",
            *(f"/api/profiles/{p}/weights" for p in people), *(f"/api/diary?profile_id={p}&start=2020-01-01&end=2030-01-01" for p in people),
            *(f"/api/recipes/{r}" for r in recipes), *(f"/api/recipes/{r}/usual?profile_id={pid}" for r in recipes[:5]),
            *(f"/api/recipes/{r}/swaps" for r in recipes[:5]), *(f"/api/fridge/{f}/eat" for f in kitchen)]


def tables(s: Scratch) -> dict:
    con = s.db()
    out = {t: sorted(map(repr, map(tuple, con.execute(f"SELECT * FROM {t}")))) for (t,) in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()}
    con.close()
    return out


def rehearse(s: Scratch, real: bool):
    key = "key:" + KEY

    def tool(name, *args, stdin=None):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / name), *args], input=stdin, capture_output=True, text=True, cwd=s.folder,
                           env={**s.env, "PORT": str(s.port), "PYTHONIOENCODING": "utf-8"}, encoding="utf-8", **QUIET)
        return r.returncode, r.stdout + r.stderr

    if not real:
        seed(s)
    con = s.db()
    people = [dict(r) for r in con.execute("SELECT id, name FROM profiles WHERE household_id=1 ORDER BY id")]
    con.close()
    print(f"Before: {len(people)} people sign in the old way", flush=True)
    scan = s.ok("POST", "/api/scan/devices", {"pin": "1234", "label": "Kitchen tablet"}, key)["token"]
    # signing in and out is over before the first look at the tables: each person signs in the old way, as now
    for p in people:
        s.ok("POST", f"/api/profiles/{p['id']}/reset-password", {"pin": "1234"}, key)
        p["old"] = f"{key}:{s.ok('POST', '/api/login', {'name': p['name'], 'password': 'oldpass'}, key)['token']}"
    look = lambda p, how: {x: s.call("GET", x, tok=p[how], headers={"X-Scan-Token": scan}) for x in paths(s, p["id"])}
    look(people[0], "old")  # opening a recipe makes the server save its estimate: that is not a difference
    code, out = tool("legacy_check.py")
    same("legacy_check: not yet", (code, "NOT YET" in out), (1, True))
    for p in people:
        p["before"] = look(p, "old")
    rows0 = tables(s)

    print("Moving over", flush=True)
    for i, p in enumerate(people):
        p["email"] = OPERATOR if i == 0 else f"person{i}@example.com"
        p["new"] = s.ok("POST", "/api/auth/link", {"email": p["email"], "password": PASSWORD}, p["old"])["token"]
        if i < len(people) - 1:
            same("legacy_check: not yet, while some have moved", tool("legacy_check.py")[0], 1)
    same("their old sign-in ends", {s.call("GET", "/api/me", tok=p["old"])[0] for p in people}, {428})
    code, out = tool("legacy_check.py")
    same("legacy_check: not yet, the owner's email isn't confirmed", (code, "isn't confirmed" in out), (1, True))
    s.ok("POST", "/api/auth/verify/send", {}, people[0]["new"])
    codes: list[str] = []
    for _ in range(100):  # the server sends in the background, so the code can take a moment
        log = s.folder / "mail.log"
        codes = re.findall(r"\b(\d{6})\b", log.read_text(encoding="utf-8")) if log.exists() else []
        if codes:
            break
        time.sleep(0.1)
    s.ok("POST", "/api/auth/verify", {"code": codes[-1]}, people[0]["new"])
    code, out = tool("legacy_check.py")
    same("legacy_check: yes", (code, "\nYES." in out), (0, True))
    same("legacy_check names nobody", [1 for p in people if re.search(rf"\b{re.escape(p['name'])}\b", out) or p["email"] in out], [])
    code, out = tool("sign_in.py", "--base", s.base.replace("127.0.0.1", "localhost"), stdin=f"{OPERATOR}\nwrong\n")
    same("sign_in.py: a wrong password", (code, "Not signed in" in out), (1, True))
    if not real:  # the audit opens every recipe: minutes of work on a real database
        same("tools still work with the old key", "Nutrition audit, http" in tool("nutrition_audit.py")[1], True)

    print("The old key is off", flush=True)
    s.restart(LEGACY_AUTH="0")
    for p in people:
        after = look(p, "new")
        bad = [f"{x.split('?')[0]}: {where(strip(p['before'][x][1]), strip(after[x][1]))}" if p["before"][x][0] == after[x][0]
               else f"{x.split('?')[0]}: HTTP {after[x][0]} instead of {p['before'][x][0]}"
               for x in after if (p["before"][x][0], strip(p["before"][x][1])) != (after[x][0], strip(after[x][1]))]
        same(f"person {p['id']} sees the same in {len(after)} places", bad, [])
        p["again"] = s.ok("POST", "/api/auth/login", {"email": p["email"], "password": PASSWORD})["token"]
        same(f"person {p['id']} signs in on another device", s.ok("GET", "/api/me", tok=p["again"])["id"], p["id"])
    rows1 = tables(s)
    changed = {t for t in rows1 if rows1[t] != rows0.get(t)}
    same("only sign-in rows changed", changed - {"accounts", "auth_sessions", "auth_codes", "sessions", "profiles", "rate_limits", "meta", "scan_devices"}, set())
    con = s.db()
    cols = [r["name"] for r in con.execute("PRAGMA table_info(profiles)")]
    con.close()
    keep = [i for i, c in enumerate(cols) if c not in ("account_id", "pass_hash")]
    pick = lambda rows: sorted(tuple(eval(r)[i] for i in keep) for r in rows)  # repr() of our own tuples
    same("people's details are untouched", pick(rows1["profiles"]) == pick(rows0["profiles"]), True)

    turned_off = (428, {"detail": "The old sign-in is turned off. Sign in with your email."})
    pt = people[0]["old"].split(":")[2]
    same("the old key, with and without a person", [s.call("GET", x, tok=t) for x in ("/api/version", "/api/auth/me") for t in (key, people[0]["old"])],
         [turned_off] * 4)
    same("a wrong key gets the same answer", s.call("GET", "/api/version", tok="key:nonsense"), turned_off)
    same("a person token without the key", s.call("GET", "/api/me", headers={"X-Person-Token": pt})[0], 401)
    same("old sign-in, new person, moving over, upload", [s.call("POST", x, b, key)[0] for x, b in (
        ("/api/login", {"name": people[0]["name"], "password": "oldpass"}), ("/api/profiles", {"name": "New", "password": "oldpass"}),
        ("/api/households/start", {"name": "New", "password": "oldpass"}), ("/api/auth/link", {"email": "x@example.com", "password": PASSWORD}),
        ("/api/photos", {}), ("/api/scan", {}))], [428] * 6)
    same("a new account needs an invite code, the key won't do",
         s.call("POST", "/api/auth/signup", {"email": "x@example.com", "password": PASSWORD}, key)[0], 400)

    print("The owner's rights", flush=True)
    own, other = people[0]["new"], people[-1]["new"]
    pin = {"pin": "1234"}
    con = s.db()
    food = con.execute("SELECT id FROM foods WHERE household_id IS NULL ORDER BY id DESC LIMIT 1").fetchone()
    rid = con.execute("SELECT id FROM recipes WHERE household_id=1 ORDER BY id LIMIT 1").fetchone()[0]
    con.close()
    same("owner in the app", (s.ok("GET", "/api/household", tok=own)["owner"], s.ok("GET", f"/api/recipes/{rid}", tok=own)["can_library"]), (True, True))
    lib = s.ok("GET", f"/api/recipes/{rid}", tok=own)["library"]
    same("put a recipe in the starter library and back", [s.call("PUT", f"/api/recipes/{rid}", {"library": v}, own)[0] for v in (1 - int(bool(lib)), lib)], [200, 200])
    same("change a food everyone uses", s.call("PUT", f"/api/foods/{food[0]}", {"notes": "x"}, own)[0], 200)
    same("scanning: the device still may, the owner sees the list", (s.ok("GET", "/api/scan/status", tok=own, headers={"X-Scan-Token": scan})["enabled"],
                                                                    "Kitchen tablet" in str(s.ok("POST", "/api/scan/devices/list", pin, own))), (True, True))
    same("the households list", [set(h) >= {"id", "people", "key", "share_kitchen"} for h in s.ok("POST", "/api/households/list", pin, own)][:1], [True])
    if len(people) > 1:
        same("not for the others", (s.call("POST", "/api/households/list", pin, other)[0], s.ok("GET", "/api/household", tok=other)["owner"]), (409, False))

    print("New households without keys", flush=True)
    h = s.ok("POST", "/api/households", {**pin, "name": "The Tests", "share": {"grocery": True}}, own)
    same("adding one gives an invite code, no key", ("code" in h, "key" in h), (True, False))
    again = s.ok("POST", f"/api/households/{h['id']}/key", pin, own)
    same("so does a new link while nobody is in it", ("code" in again, "key" in again), (True, False))
    tess = s.signup("tess@example.com", code=again["code"])
    same("its first person joins", s.ok("POST", "/api/invites/join", {"code": again["code"], "name": "Tess"}, tess)["household"]["id"], h["id"])
    same("then they invite the others themselves", s.call("POST", f"/api/households/{h['id']}/key", pin, own)[0], 409)
    row = next(x for x in s.ok("POST", "/api/households/list", pin, own) if x["id"] == h["id"])
    same("the list says what it shares, and no names", (row["share_grocery"], row["key"], "name" in row), (1, False, False))

    print("This PC's tools", flush=True)
    base = ("--base", s.base.replace("127.0.0.1", "localhost"))
    code, out = tool("nutrition_audit.py")
    same("not signed in: it says how", (code, "sign_in.py" in out), (0, True))
    code, out = tool("sign_in.py", *base, stdin=f"{OPERATOR}\n{PASSWORD}\n")
    same("sign in", (code, "Signed in" in out, "isn't the operator" in out, PASSWORD in out), (0, True, False, False))
    if not real:
        same("the audit works", "Nutrition audit, http" in tool("nutrition_audit.py")[1], True)
    same("it is on the device list", "PC tools" in [d["label"] for d in s.ok("GET", "/api/auth/sessions", tok=own)], True)
    sys.path.insert(0, str(ROOT / "importer"))
    import import_sheet

    import_sheet.print = lambda *_: None
    auth = {"Authorization": "Bearer " + json.loads((s.folder / "tool-sign-in.json").read_text())[base[1]]}
    import_sheet.load({"recipes": [{"title": "Imported soup"}], "foods": [{"name": "Imported beans", "kcal": 90}], "notes": []}, s.base, auth)
    con = s.db()
    same("the importer works, foods for everyone", tuple(con.execute("SELECT (SELECT COUNT(*) FROM recipes WHERE title='Imported soup'), "
         "(SELECT household_id IS NULL FROM foods WHERE name='Imported beans')").fetchone()), (1, 1))
    con.close()
    code, out = tool("sign_in.py", *base, "--out")
    same("signed out again, here and on the server", (code, (s.folder / "tool-sign-in.json").exists(),
         "PC tools" in [d["label"] for d in s.ok("GET", "/api/auth/sessions", tok=own)]), (0, False, False))

    s.restart(LEGACY_AUTH="1")  # a change of mind
    same("the old key can be turned on again", s.call("GET", "/api/version", tok=key)[0], 200)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("port", type=int, nargs="?", default=8774)
    ap.add_argument("--copy-of", type=Path)
    a = ap.parse_args()
    folder = a.folder.resolve()
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Use an empty folder.")
    folder.mkdir(parents=True, exist_ok=True)
    s = Scratch(folder, a.port)
    try:
        if a.copy_of:
            src, dst = sqlite3.connect(f"{a.copy_of.resolve().as_uri()}?mode=ro", uri=True), sqlite3.connect(folder / "mealprep.db")
            src.backup(dst)
            src.close(), dst.close()
        with s:
            rehearse(s, bool(a.copy_of))
    finally:
        if a.copy_of:
            s.stop()
            for f in folder.iterdir():
                if f.is_file():
                    f.unlink()
            print("The copy is deleted.")
    sys.exit(report(problems, "Turning off the old key loses nothing."))


if __name__ == "__main__":
    main()
