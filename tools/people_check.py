"""People without the app, the invite that hands their profile to an account, and Made it: who ate it.

    venv\\Scripts\\python.exe tools\\people_check.py <empty scratch folder> [port, default 8778]

It starts its own server (tools/scratch_server.py) on made-up data: one household with two people who sign in (Ann, Ben)
and Sam, who doesn't have the app, and another household (Zoe). It checks who may read and write Sam's diary, weights,
details and pictures, before and after Sam has an account; every way an invite can go wrong; and that Made it does all it
says once, and that Undo takes back all of it but what somebody changed since. The photo scan is a stand-in: nothing is sent.
"""
import json
import sys
import threading
import time
import urllib.parse
from fractions import Fraction
from datetime import date, datetime, timedelta
from pathlib import Path

from scratch_server import OWNER, PNG, Scratch, report

PIN = "1234"
TODAY, MARK = date.today().isoformat(), "ZZSAM"
problems: list[str] = []
# The server with a photo scan that sees 1 serving of the recipe in a file, as soon as another file says 0
STUB = """import os, time
from pathlib import Path
from server import vision
D = Path(os.environ["MEALPREP_DATA_DIR"])
def scan(*a, **k):
    (D / "scanning").write_text("1")
    end = time.time() + 60
    while (D / "scan_wait").read_text() == "1" and time.time() < end:
        time.sleep(0.05)
    return {"kind": "meal", "items": [], "meal": {"description": "Zz", "servings": 1, "kcal": 1, "portion_note": "",
        "recipe_id": int((D / "scan_recipe").read_text())}}
vision.scan = scan
from server.app import app
"""


def same(what, got, want):
    if got != want:
        problems.append(f"{what}: {str(got)[:500]} instead of {str(want)[:500]}")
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


LIVE = ("profiles", "diary", "weight_log", "recipe_usual", "fridge", "plan", "plan_use", "grocery", "item_use", "invites", "photos")


def state(s, *tables) -> dict:
    """Every row of these tables, to compare before and after."""
    return {t: query(s, f"SELECT * FROM {t} ORDER BY rowid") for t in tables or LIVE}


def changed(a: dict, b: dict) -> list:
    return [(t, [r for r in a[t] if r not in b[t]], [r for r in b[t] if r not in a[t]]) for t in a if a[t] != b[t]]


def me(s, tok) -> int:
    return s.ok("GET", "/api/auth/me", tok=tok)["profile"]["id"]


def entries(s, tok, pid, day=TODAY) -> list:
    return s.ok("GET", f"/api/diary?profile_id={pid}&start={day}", tok=tok)


def scan(s, tok, dev, **fields):
    parts = "".join(f'--x\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items())
    body = f'{parts}--x\r\nContent-Disposition: form-data; name="file"; filename="x.png"\r\nContent-Type: image/png\r\n\r\n'.encode() + PNG + b"\r\n--x--\r\n"
    return s.call("POST", "/api/scan", tok=tok, data=body, ctype="multipart/form-data; boundary=x", headers={"X-Scan-Token": dev})


def writes(pid, did, wid_recipe, pic) -> list:
    """Every way to write something of person pid (did = an entry of theirs, pic = a picture in it)."""
    return [("POST", "/api/diary", {"profile_id": pid, "date": TODAY, "slot": "Lunch", "text": "not theirs", "kcal": 1}),
            ("POST", "/api/diary", {"profile_id": str(pid), "date": TODAY, "slot": "Lunch", "recipe_id": wid_recipe}),
            ("PUT", f"/api/diary/{did}", {"slot": "Snack"}), ("PUT", f"/api/diary/{did}", {"photo_id": None}),
            ("DELETE", f"/api/diary/{did}", None),
            ("POST", f"/api/profiles/{pid}/weights", {"date": TODAY, "weight_lb": 99}),
            ("PUT", f"/api/profiles/{pid}", {"name": "Nobody"}), ("PUT", f"/api/profiles/{pid}", {"height_in": 60}),
            ("PUT", f"/api/profiles/{pid}", {"share_diary": 1, "share_weight": 1, "share_profile": 1}),
            ("DELETE", f"/api/profiles/{pid}/details", None), ("DELETE", f"/api/profiles/{pid}", None),
            ("PUT", f"/api/recipes/{wid_recipe}/usual", {"profile_id": pid, "mods": {"skip": ["zzsalt"]}}),
            ("PUT", "/api/swaps/always", {"profile_id": pid, "group": "milk", "choice": "oat"}),
            ("POST", "/api/water", {"profile_id": pid, "date": TODAY, "oz": 8}),
            ("PUT", f"/api/photos/{pic}", {"caption": "x"}), ("POST", f"/api/photos/{pic}/share", {"recipe_id": wid_recipe}),
            ("DELETE", f"/api/photos/{pic}", None),
            ("POST", "/api/household/invites", {"profile_id": pid})]


def sweep(s, tok, pid, did, rid, marks) -> list:
    """Every GET route the server has, asked by tok for person pid: which answers hold one of the marks."""
    out = []
    ask = {"/api/diary": f"?profile_id={pid}&start=2020-01-01&end=2040-01-01", "/api/diary/last-slots": f"?profile_id={pid}",
           "/api/plan": "?start=2020-01-01&end=2040-01-01", "/api/water": f"?profile_id={pid}&date={TODAY}",
           f"/api/recipes/{rid}/usual": f"?profile_id={pid}", "/api/made/who": f"?recipe_id={rid}&day={TODAY}", "/api/ideas": "?limit=-1",
           "/api/foods": "?q=" + MARK, "/api/items/photos": "?name=" + MARK, "/api/prices/item": "?key=" + MARK,
           "/api/foods/match": "?item=" + MARK, "/api/stores/shared": "?q=" + MARK, "/api/places": "?q=" + MARK}
    for path, ops in sorted(s.ok("GET", "/openapi.json")["paths"].items()):
        if "get" not in ops or not path.startswith("/api/") or path.startswith("/api/auth/"):
            continue
        p = path.replace("{rid}", str(rid)).replace("{did}", str(did)).replace("{pid}", str(pid))
        if "{" in p or "/photos/" in p:
            continue
        status, body = s.call("GET", p + ask.get(p, ""), tok=tok)
        text = json.dumps(body) if not isinstance(body, bytes) else body.decode(errors="replace")
        out += [f"GET {p} ({status}) has {m}" for m in marks if m.lower() in text.lower()]
    return out


# ---- people without the app

def people(s, w):
    print("Adding, renaming and removing people without the app", flush=True)
    a, b, z = w["a"], w["b"], w["z"]
    sam = w["sam"] = s.ok("POST", "/api/profiles", {"name": "  Sam "}, a)["id"]
    find = lambda tok: next((p for p in s.ok("GET", "/api/profiles", tok=tok) if p["id"] == sam), None)
    p = find(b)
    same("only a name", (p["name"], p["has_account"], p["sex"], p["height_in"], p["weight_lb"], p["stats"]["mode"], p["stats"]["target_kcal"]),
         ("Sam", False, "", None, None, "standard", 2000))
    same("nothing shared or on", {k: v for k, v in p.items() if k.startswith("share_")}, dict.fromkeys(("share_diary", "share_weight", "share_profile"), 0))
    same("another household doesn't see them", find(z), None)
    for what, body, want in (("the same name", {"name": "sam"}, 409), ("a name of someone with the app", {"name": "Ben"}, 409), ("no name", {"name": " "}, 400),
                             ("a weight that isn't one", {"name": "Kim", "weight_lb": "heavy"}, 400), ("a height that isn't one", {"name": "Kim", "height_in": -4}, 400)):
        same(f"adding with {what}", s.call("POST", "/api/profiles", body, a)[0], want)
    kim = s.ok("POST", "/api/profiles", {"name": "Kim", "height_in": 64, "weight_lb": 150, "goal_weight_lb": 140, "share_diary": 1}, b)["id"]
    k = next(p for p in s.ok("GET", "/api/profiles", tok=a) if p["id"] == kim)
    same("with height, weight and goal", (k["stats"]["mode"], k["stats"]["complete"], k["stats"]["direction"], k["share_diary"]), ("own", True, -1, 0))
    same("the first weight", [x["weight_lb"] for x in s.ok("GET", f"/api/profiles/{kim}/weights", tok=a)], [150])
    s.ok("POST", "/api/diary", {"profile_id": kim, "date": TODAY, "slot": "Lunch", "text": "Zz toast", "kcal": 90}, a)
    s.ok("DELETE", f"/api/profiles/{kim}/details", tok=a)
    k = next(p for p in s.ok("GET", "/api/profiles", tok=b) if p["id"] == kim)
    same("details removed", (k["height_in"], k["weight_lb"], k["goal_weight_lb"], k["stats"]["mode"], s.ok("GET", f"/api/profiles/{kim}/weights", tok=b), len(entries(s, b, kim))),
         (None, None, None, "standard", [], 1))
    s.ok("PUT", f"/api/profiles/{kim}", {"name": "Kimmy"}, b)
    same("renamed", next(p["name"] for p in s.ok("GET", "/api/profiles", tok=a) if p["id"] == kim), "Kimmy")
    same("renamed to somebody else's name", s.call("PUT", f"/api/profiles/{kim}", {"name": "Sam"}, a)[0], 409)
    same("renamed to nothing", s.call("PUT", f"/api/profiles/{kim}", {"name": ""}, a)[0], 400)
    s.call("PUT", f"/api/profiles/{kim}", {"share_diary": 1, "water_on": 1}, a)
    same("sharing and water aren't for others to turn on", [(r["share_diary"], r["water_on"]) for r in query(s, "SELECT * FROM profiles WHERE id=?", kim)], [(0, 0)])

    pic = s.upload(a, PNG + b"ZZKIM", kind="meal")
    s.ok("POST", "/api/diary", {"profile_id": kim, "date": TODAY, "slot": "Dinner", "text": "Zz pie", "kcal": 300, "photo_id": pic}, a)
    s.ok("POST", "/api/household/invites", {"profile_id": kim}, a)
    before = state(s)
    same("somebody else's household removes them", s.call("DELETE", f"/api/profiles/{kim}", tok=z)[0], 404)
    same("removing yourself this way", s.call("DELETE", f"/api/profiles/{me(s, a)}", tok=a)[0], 409)
    same("removing someone with the app", s.call("DELETE", f"/api/profiles/{me(s, b)}", tok=a)[0], 409)
    same("nothing went", changed(before, state(s)), [])
    s.ok("DELETE", f"/api/profiles/{kim}", tok=b)
    after = state(s)
    same("what went with them", {t: len(x) for t, x, _ in changed(before, after)}, {"profiles": 1, "diary": 2, "invites": 1, "photos": 1})
    same("nothing else changed", [n for _, _, n in changed(before, after)], [[]] * 4)
    same("the picture's file", any(b"ZZKIM" in f.read_bytes() for f in (s.folder / "photos").iterdir()), False)
    same("removed twice", s.call("DELETE", f"/api/profiles/{kim}", tok=b)[0], 404)
    lee = s.ok("POST", "/api/profiles", {"name": "Lee"}, a)["id"]
    same("the next person doesn't get their id", lee > kim, True)
    same("a page that still has them open", s.call("POST", "/api/diary", {"profile_id": kim, "date": TODAY, "text": "x", "kcal": 1}, a)[0], 404)
    s.ok("DELETE", f"/api/profiles/{lee}", tok=a)
    full = [s.ok("POST", "/api/profiles", {"name": f"Guest {i}"}, z)["id"] for i in range(20)]
    same("no end of people", s.call("POST", "/api/profiles", {"name": "One more"}, z)[0], 409)
    for i in full:
        s.ok("DELETE", f"/api/profiles/{i}", tok=z)


def rights(s, w):
    print("Who may read and write whose", flush=True)
    a, b, z, sam, rid, usual = w["a"], w["b"], w["z"], w["sam"], w["stew"], {"skip": ["zzonion", "zzsamonly"]}
    ann, ben = me(s, a), me(s, b)
    # both can keep Sam's diary, weights, details and usual changes
    for tok, slot in ((a, "Breakfast"), (b, "Lunch")):
        pic = s.upload(tok, PNG + MARK.encode(), kind="meal")
        did = s.ok("POST", "/api/diary", {"profile_id": sam, "date": TODAY, "slot": slot, "text": f"{MARK} oats", "kcal": 200, "photo_id": pic}, tok)["id"]
        for who in (a, b):
            same("the entry and its picture", ([e["id"] for e in entries(s, who, sam) if e["slot"] == slot], s.call("GET", f"/api/photos/{pic}/file", tok=who)[0]), ([did], 200))
        same("whose picture it is", query(s, "SELECT profile_id FROM photos WHERE id=?", pic), [{"profile_id": sam}])
    s.ok("PUT", f"/api/diary/{did}", {"servings": 2, "kcal": 400}, a)
    s.ok("POST", f"/api/profiles/{sam}/weights", {"date": TODAY, "weight_lb": 77.7}, b)
    s.ok("PUT", f"/api/profiles/{sam}", {"height_in": 55.5, "goal_weight_lb": 71.5}, a)
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"profile_id": sam, "mods": usual}, b)
    same("their usual changes", s.ok("GET", f"/api/recipes/{rid}/usual?profile_id={sam}", tok=a)["mods"], usual)
    x = s.ok("POST", "/api/diary", {"profile_id": sam, "date": "2026-01-03", "slot": "Lunch", "recipe_id": rid}, a)["id"]
    same("logged with their usual changes, not the cook's", json.loads(query(s, "SELECT mods FROM diary WHERE id=?", x)[0]["mods"]), usual)
    s.ok("DELETE", f"/api/diary/{x}", tok=b)
    same("their water isn't for the others", s.call("GET", f"/api/water?profile_id={sam}&date={TODAY}", tok=a)[0], 409)
    same("no picture of theirs in the photo list", [p["id"] for p in s.ok("GET", "/api/photos", tok=a) if p["id"] == pic], [])
    w["did"], w["pic"] = did, pic

    # nobody else: another household for Sam, the others in the household for someone with the app
    pic2 = s.upload(b, PNG + b"ZZBEN", kind="meal")
    did2 = s.ok("POST", "/api/diary", {"date": TODAY, "slot": "Snack", "text": "ZZBEN secret", "kcal": 111, "recipe_id": w["soup"], "photo_id": pic2}, b)["id"]
    s.ok("POST", f"/api/profiles/{ben}/weights", {"date": TODAY, "weight_lb": 188.8}, b)
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"mods": {"skip": ["zzbenonly"]}}, b)
    before = state(s)
    for tok, who, pid, d, p in ((z, "another household", sam, did, pic), (a, "a housemate", ben, did2, pic2)):
        for m, path, body in writes(pid, d, rid, p):
            status, r = s.call(m, path, body, tok)
            if status not in (400, 404, 409):
                same(f"{who}: {m} {path} {body}", status, "refused")
        same(f"{who} changed", changed(before, state(s)), [])
        same(f"{who} opens the picture", s.call("GET", f"/api/photos/{p}/file", tok=tok)[0], 404)
    same("another household reads", sweep(s, z, sam, did, rid, [MARK, "77.7", "55.5", "zzsamonly", '"Sam"']), [])
    same("a housemate reads", sweep(s, a, ben, did2, rid, ["ZZBEN", "188.8", "zzbenonly"]), [])
    soup = next(r for r in s.ok("GET", "/api/ideas?limit=-1", tok=a) if r["id"] == w["soup"])
    same("ideas don't tell what they ate", (soup["last_eaten"], soup["times"]), (None, 0))
    same("their own ideas do", next(r["last_eaten"] for r in s.ok("GET", "/api/ideas?limit=-1", tok=b) if r["id"] == w["soup"]), TODAY)
    # their picture on an entry of Ann's, and Sam's entry handed to Ben
    e = s.ok("POST", "/api/diary", {"date": TODAY, "slot": "Snack", "text": "Zz mine", "kcal": 1, "photo_id": pic2}, a)["id"]
    same("a housemate's picture on your own entry", query(s, "SELECT photo_id FROM diary WHERE id=?", e), [{"photo_id": None}])
    same("an entry moved to someone with the app", s.call("PUT", f"/api/diary/{e}", {"profile_id": ben}, a)[0], 409)
    s.ok("DELETE", f"/api/diary/{e}", tok=a)
    s.ok("PUT", f"/api/profiles/{ben}", {"share_diary": 1}, b)
    same("a diary somebody shares can be read, and its picture", (len(entries(s, a, ben)), s.call("GET", f"/api/photos/{pic2}/file", tok=a)[0]), (1, 200))
    same("but not written", s.call("PUT", f"/api/diary/{did2}", {"slot": "Lunch"}, a)[0], 409)
    s.ok("PUT", f"/api/profiles/{ben}", {"share_diary": 0}, b)
    same("no longer shared", (s.call("GET", f"/api/diary?profile_id={ben}&start={TODAY}", tok=a)[0], s.call("GET", f"/api/photos/{pic2}/file", tok=a)[0]), (409, 404))
    s.ok("DELETE", f"/api/diary/{did2}", tok=b)
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"mods": {}}, b)
    # a photo scan for Sam counts Sam's usual changes
    (s.folder / "scan_recipe").write_text(str(rid))
    (s.folder / "scan_wait").write_text("0")
    dev = w["dev"] = s.ok("POST", "/api/scan/devices", {"pin": PIN, "label": "a"}, OWNER)["token"]
    same("a scan for Sam", scan(s, a, dev, profile_id=sam)[1]["meal"].get("mods"), usual)
    same("a scan for yourself", scan(s, a, dev)[1]["meal"].get("mods"), None)
    same("a scan for someone else", [scan(s, t, dev, profile_id=p)[0] for t, p in ((a, ben), (z, sam))], [409, 404])


# ---- the invite that hands Sam's profile to an account

def invites(s, w):
    print("Invites for a person without the app", flush=True)
    a, b, z, sam = w["a"], w["b"], w["z"], w["sam"]
    inv = lambda tok=a, **body: s.ok("POST", "/api/household/invites", body, tok)
    look = lambda code, tok: s.call("POST", "/api/invites/look", {"code": code}, tok)
    join = lambda code, tok, **more: s.call("POST", "/api/invites/join", {"code": code, **more}, tok)
    same("for someone with the app", s.call("POST", "/api/household/invites", {"profile_id": me(s, b)}, a)[0], 404)
    same("for someone of another household", s.call("POST", "/api/household/invites", {"profile_id": sam}, z)[0], 404)
    first, second, old, off = (inv(t, profile_id=sam) for t in (a, b, a, a))
    same("the open ones say who they're for", [i["person"] for i in s.ok("GET", "/api/household/invites", tok=b)], ["Sam"] * 4)
    s.ok("DELETE", f"/api/household/invites/{off['id']}", tok=b)
    change(s, "UPDATE invites SET expires_at='2026-01-01T00:00:00' WHERE id=?", old["id"])
    c = s.signup("casey@example.com")  # an account, in no household yet
    before = state(s)
    for what, code in (("cancelled", off["code"]), ("expired", old["code"]), ("made up", "nonsense")):
        same(f"{what} invite", (look(code, c), join(code, c)), ((404, {"detail": "That invite doesn't work. Ask for a new one."}),) * 2)
    same("look says whose it is", look(first["code"], c), (200, {"household": "Ann's household", "person": "Sam"}))
    same("someone who has a household already", (join(first["code"], z)[0], join(first["code"], b)[0], look(first["code"], z)[0]), (409, 409, 200))
    # an ordinary invite and a name that is there already
    plain = inv()
    status, r = join(plain["code"], c, name="sam")
    same("an ordinary invite with the same name", (status, "ask for the invite made for Sam" in r["detail"]), (409, True))
    status, r = join(plain["code"], c, name="Sam Smith")
    same("an ordinary invite with the same first name", (status, "ask for the invite made for Sam" in r["detail"]), (412, True))
    same("somebody with the app of that name", join(plain["code"], c, name="Ben"), (409, {"detail": "There's already a Ben in this household. Add a last initial."}))
    same("none of that changed anything", changed({k: v for k, v in before.items() if k != "invites"}, {k: v for k, v in state(s).items() if k != "invites"}), [])
    status, r = join(plain["code"], c, name="Sam Smith", new=True)
    same("someone else with that first name", (status, r["profile"]["id"] not in (sam,), len(entries(s, c, r["profile"]["id"]))), (200, True, 0))
    s.ok("POST", "/api/auth/delete", {"password": "longpassword1"}, c)
    # removed before it is used
    tmp = s.ok("POST", "/api/profiles", {"name": "Tam"}, a)["id"]
    gone = inv(profile_id=tmp)
    s.ok("DELETE", f"/api/profiles/{tmp}", tok=a)
    d = s.signup("dana@example.com")
    same("for someone who was removed", (look(gone["code"], d)[0], join(gone["code"], d)[0]), (404, 404))
    w["first"], w["second"], w["newcomer"] = first["code"], second["code"], d


def claim(s, w):
    print("Sam gets the app", flush=True)
    a, b, sam, rid, did, pic = (w[k] for k in ("a", "b", "sam", "stew", "did", "pic"))
    change(s, "UPDATE profiles SET share_diary=1, share_weight=1, share_profile=1 WHERE id=?", sam)  # not possible in the app
    change(s, "UPDATE photos SET profile_id=? WHERE id=?", me(s, a), pic)  # as if from before pictures were the diary's person's
    made = s.ok("POST", "/api/made", {"key": "before-the-claim", "recipe_id": w["soup"], "servings": 2, "date": TODAY,
                                      "who": [{"id": me(s, a), "servings": 1}, {"id": sam, "servings": 1}]}, a)
    kept = entries(s, a, sam)
    # writes, a scan and Made it that are under way when Sam's account claims the profile
    (s.folder / "scan_wait").write_text("1")
    (s.folder / "scanning").unlink(missing_ok=True)
    stop, tries, late = threading.Event(), [], {}

    def busy(tok, n):
        while not stop.is_set():
            r = s.call("POST", "/api/diary", {"profile_id": sam, "date": "2026-01-02", "slot": "Lunch", "text": f"late {n}", "kcal": 1}, tok)
            tries.append((time.time(), r[0]))

    th = [threading.Thread(target=busy, args=(t, i)) for i, t in enumerate((a, b, a))]
    th.append(threading.Thread(target=lambda: late.update(scan=scan(s, a, w["dev"], profile_id=sam))))
    [t.start() for t in th]
    while not (s.folder / "scanning").exists() or not tries:
        time.sleep(0.02)
    c = s.signup("samantha@example.com", code=w["first"])
    r = s.ok("POST", "/api/invites/join", {"code": w["first"]}, c)
    (s.folder / "scan_wait").write_text("0")
    done, n = time.time(), len(query(s, "SELECT id FROM diary WHERE profile_id=? AND date='2026-01-02'", sam))
    time.sleep(0.5)
    stop.set()
    [t.join() for t in th]
    same("the claim", (r["profile"], r["household"]["name"]), ({"id": sam, "name": "Sam"}, "Ann's household"))
    same("no write got in after it", (len(query(s, "SELECT id FROM diary WHERE profile_id=? AND date='2026-01-02'", sam)), {x for t, x in tries if t > done + 0.4}), (n, {409}))
    same("writes did get in before it", 200 in {x for _, x in tries}, True)
    same("a scan that was under way", (late["scan"][0], "zzsamonly" in str(late["scan"][1])), (409, False))
    same("the diary came with it", [e["id"] for e in entries(s, c, sam)], [e["id"] for e in kept])
    same("nothing is shared", [(p["share_diary"], p["share_weight"], p["share_profile"]) for p in query(s, "SELECT * FROM profiles WHERE id=?", sam)], [(0, 0, 0)])
    same("their pictures and weights", (s.call("GET", f"/api/photos/{pic}/file", tok=c)[0], [x["weight_lb"] for x in s.ok("GET", f"/api/profiles/{sam}/weights", tok=c)]), (200, [77.7]))
    same("the other invite", (s.call("POST", "/api/invites/look", {"code": w["second"]}, w["newcomer"])[0], s.call("POST", "/api/invites/join", {"code": w["second"]}, w["newcomer"])[0]), (404, 404))
    same("the same invite again", s.call("POST", "/api/invites/join", {"code": w["first"]}, w["newcomer"])[0], 404)

    before = state(s)
    for tok, who in ((a, "who kept the diary"), (b, "a housemate"), (w["z"], "another household")):
        same(f"{who} reads", sweep(s, tok, sam, did, rid, [MARK, "77.7", "55.5", "71.5", "zzsamonly"]), [])
        same(f"{who} opens a picture", s.call("GET", f"/api/photos/{pic}/file", tok=tok)[0], 404)
        same(f"{who} asks", [s.call("GET", p, tok=tok)[0] in (404, 409) for p in (
            f"/api/diary?profile_id={sam}&start={TODAY}", f"/api/profiles/{sam}/weights", f"/api/diary/last-slots?profile_id={sam}",
            f"/api/recipes/{rid}/usual?profile_id={sam}")], [True] * 4)
        for m, path, body in writes(sam, did, rid, pic):
            status, _ = s.call(m, path, body, tok)
            if status not in (400, 404, 409):
                same(f"{who} after the claim: {m} {path} {body}", status, "refused")
        same(f"{who} changed", changed(before, state(s)), [])
    p = next(p for p in s.ok("GET", "/api/profiles", tok=a) if p["id"] == sam)
    same("what the others still see", (p["name"], p["has_account"], p["stats"], "height_in" in p), ("Sam", True, {}, False))
    u = s.ok("POST", "/api/made/undo", {"undo": {"made": made["id"]}}, a)
    same("undoing a Made it from before", (u["kept"], [e["id"] for e in entries(s, c, sam)]), (["Sam's diary"], [e["id"] for e in kept]))
    s.ok("PUT", f"/api/diary/{did}", {"slot": "Dinner"}, c)  # and Sam goes on with it
    w["c"] = c


# ---- made it

ALL = ("diary", "fridge", "plan", "plan_use", "grocery", "item_use")


def who_ate(s, w):
    print("Made it: who ate it", flush=True)
    a, b, z = w["a"], w["b"], w["z"]
    ann, ben, rid = me(s, a), me(s, b), w["stew"]
    kid = w["kid"] = s.ok("POST", "/api/profiles", {"name": "Robin"}, a)["id"]
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"mods": {"skip": ["zzsalt"]}}, a)
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"profile_id": kid, "mods": {"skip": ["zzonion"]}}, a)
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"mods": {"skip": ["zzbeef"]}}, b)
    ask = lambda tok=a, **q: s.ok("GET", "/api/made/who?" + urllib.parse.urlencode({"recipe_id": rid, "day": TODAY, **q}), tok=tok)
    row = lambda r, pid: next((p["servings"], p["logged"]) for p in r["people"] if p["id"] == pid)
    r = ask(servings=6)
    same("the first time", (r["servings"], [(p["name"], p["me"], p["app"], p["servings"]) for p in r["people"]]),
         (6, [("Ann", True, True, 1), ("Ben", False, True, 1), ("Sam", False, True, 1), ("Robin", False, False, 1)]))
    same("nobody starts at more than there is", [p["servings"] for p in ask(servings=1.5)["people"]], [1, .5, 0, 0])
    s.ok("POST", "/api/diary", {"profile_id": kid, "date": "2026-01-04", "slot": "Dinner", "recipe_id": rid, "servings": 1.6}, a)
    s.ok("POST", "/api/diary", {"date": "2026-01-04", "slot": "Dinner", "recipe_id": rid, "servings": 3}, b)
    e = s.ok("POST", "/api/diary", {"date": TODAY, "slot": "Dinner", "recipe_id": rid, "servings": 3}, b)["id"]
    r = ask(servings=9)
    same("what they had last time, in halves; not of someone who keeps their diary to themselves", (row(r, kid), row(r, ben)), ((1.5, 0), (1, 0)))
    s.ok("PUT", f"/api/profiles/{ben}", {"share_diary": 1}, b)
    same("of someone who shares it, and has logged it today", row(ask(servings=9), ben), (3, 3))
    same("more than was made", row(ask(servings=2), ben), (1, 3))
    s.ok("DELETE", f"/api/diary/{e}", tok=b)
    same("of someone who shares it", row(ask(servings=9), ben), (3, 0))
    s.ok("PUT", f"/api/profiles/{ben}", {"share_diary": 0}, b)

    s.ok("POST", "/api/fridge", {"name": "zzbeef", "qty": "3 lb"}, a)
    s.ok("POST", "/api/fridge", {"name": "zzonion", "qty": "16 oz"}, a)
    s.ok("POST", "/api/fridge", {"name": "zzsalt", "qty": "10 tsp"}, a)
    kitchen = lambda: {f["name"]: f["qty"] for f in s.ok("GET", "/api/fridge", tok=a)}
    start = state(s, *ALL)
    body = {"key": "stew-number-one", "recipe_id": rid, "servings": 6, "date": TODAY, "slot": "Dinner", "guests": 1,
            "who": [{"id": ann, "servings": 1}, {"id": ben, "servings": 1}, {"id": kid, "servings": 1.5}],
            "leftovers": {"servings": 1.5, "location": "freezer", "stored": "vacuum", "note": "no salt"}}
    # what can't be right changes nothing
    for what, bad in (("a person of another household", {"who": [{"id": me(s, z), "servings": 1}]}), ("someone twice", {"who": [{"id": ann, "servings": 1}] * 2}),
                      ("less than nothing", {"who": [{"id": ann, "servings": -1}]}), ("not a number", {"who": [{"id": ann, "servings": "nan"}]}),
                      ("no key", {"key": ""}), ("a day to come", {"date": (date.today() + timedelta(days=3)).isoformat()}), ("no recipe", {"recipe_id": None}),
                      ("another household's recipe", {"recipe_id": w["zrecipe"]}), ("leftovers below zero", {"leftovers": {"servings": -2}}), ("guests below zero", {"guests": -1})):
        same(f"made it with {what}", s.call("POST", "/api/made", {**body, **bad}, a)[0] in (400, 404, 409), True)
    change(s, "CREATE TRIGGER boom BEFORE UPDATE ON made BEGIN SELECT RAISE(ABORT, 'test'); END")
    same("a failure at the very end", s.call("POST", "/api/made", body, a)[0], 500)
    change(s, "DROP TRIGGER boom")
    same("nothing half done", (changed(start, state(s, *ALL)), query(s, "SELECT * FROM made WHERE key=?", body["key"])), ([], []))

    r = s.ok("POST", "/api/made", body, a)
    same("the answer", ([(x["name"], x["servings"]) for x in r["logged"]], r["offered"], r["left"]["qty"], r["left"]["location"], r["used"]),
         ([("Ann", 1), ("Robin", 1.5)], ["Ben"], "1 1/2 servings", "freezer", 2))
    same("the kitchen, once and in full, without what the cook leaves out", (kitchen()["zzbeef"], kitchen()["zzonion"], kitchen()["zzsalt"], kitchen()["Zz stew"]), ("1 1/2 lb", "4 oz", "10 tsp", "1 1/2 servings"))
    left = next(f for f in s.ok("GET", "/api/fridge", tok=b) if f["name"] == "Zz stew")
    same("the leftovers", (left["meal"], left["recipe_id"], left["stored"], left["note"], left["location"]), (1, rid, "vacuum", "no salt", "freezer"))
    mine, theirs = (next(e for e in entries(s, a, p) if e["recipe_id"] == rid) for p in (ann, kid))
    whole = next(x for x in query(s, "SELECT * FROM recipes WHERE id=?", rid))
    same("the cook's entry, with the cook's changes", (mine["servings"], mine["mods"], mine["slot"], mine["kcal"] is not None), (1, '{"skip": ["zzsalt"]}', "Dinner", whole["est_kcal"] is not None))
    same("Robin's, with Robin's own", (theirs["servings"], theirs["mods"]), (1.5, '{"skip": ["zzonion"]}'))
    same("nothing in the diary of someone with the app", [e for e in entries(s, b, ben) if e["recipe_id"] == rid], [])
    done = state(s, *ALL)
    again = s.ok("POST", "/api/made", body, a)
    same("sent twice", (again.pop("again"), again, changed(done, state(s, *ALL))), (True, r, []))
    same("sent twice with other numbers", (s.ok("POST", "/api/made", {**body, "guests": 3, "leftovers": {"servings": 4}}, a)["left"]["qty"], changed(done, state(s, *ALL))), ("1 1/2 servings", []))
    same("the same key from someone else", s.call("POST", "/api/made", body, b)[0], 409)
    both = []
    th = [threading.Thread(target=lambda: both.append(s.call("POST", "/api/made", {**body, "key": "stew-at-once", "leftovers": {}, "who": [{"id": ann, "servings": 1}]}, a))) for _ in range(4)]
    [t.start() for t in th], [t.join() for t in th]
    same("four at the same moment", (sorted(bool(x[1].get("again")) for x in both), len([e for e in entries(s, a, ann) if e["recipe_id"] == rid])), ([False, True, True, True], 2))
    s.ok("POST", "/api/made/undo", {"undo": {"made": both[0][1]["id"]}}, a)
    same("and that taken back", changed(done, state(s, *ALL)), [])

    # Ben is offered it
    offer = s.ok("GET", "/api/made/offers", tok=b)
    same("the offer", [(o["cook"], o["title"], o["servings"], o["date"], o["slot"]) for o in offer], [("Ann", "Zz stew", 1, TODAY, "Dinner")])
    same("nobody else has it", [s.ok("GET", "/api/made/offers", tok=t) for t in (a, z, w["c"])], [[]] * 3)
    mid = offer[0]["id"]
    same("nobody else can log or dismiss it", (s.call("POST", f"/api/made/offers/{mid}/log", {}, a)[0], s.call("POST", f"/api/made/offers/{mid}/log", {}, z)[0],
                                               s.ok("DELETE", f"/api/made/offers/{mid}", tok=a) and len(s.ok("GET", "/api/made/offers", tok=b))), (404, 404, 1))
    x = s.ok("POST", f"/api/made/offers/{mid}/log", {}, b)["id"]
    e = next(e for e in entries(s, b, ben) if e["id"] == x)
    same("logged in one tap, with their own changes", (e["servings"], e["slot"], e["mods"], e["text"]), (1, "Dinner", '{"skip": ["zzbeef"]}', "Zz stew"))
    same("tapped twice", (s.ok("POST", f"/api/made/offers/{mid}/log", {}, b), len([e for e in entries(s, b, ben) if e["recipe_id"] == rid])), ({"id": x, "already": True}, 1))
    same("then it is gone", s.ok("GET", "/api/made/offers", tok=b), [])
    s.ok("DELETE", f"/api/diary/{x}", tok=b)
    same("back after their Undo", len(s.ok("GET", "/api/made/offers", tok=b)), 1)
    change(s, "UPDATE made SET date=?, created_at=? WHERE id=?", *[(datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")[:n] for n in (10, 19)], mid)
    same("the next day, only until 4 in the morning", len(s.ok("GET", "/api/made/offers", tok=b)), int(datetime.now().hour < 4))
    change(s, "UPDATE made SET date=?, created_at=? WHERE id=?", TODAY, datetime.now().isoformat(timespec="seconds"), mid)
    s.ok("DELETE", f"/api/made/offers/{mid}", tok=b)
    same("dismissed", (s.ok("GET", "/api/made/offers", tok=b), s.call("POST", f"/api/made/offers/{mid}/log", {}, b)[0]), ([], 404))

    # taken back
    same("somebody else's Undo", (s.call("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, b)[0], s.call("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, z)[0], changed(done, state(s, *ALL))), (404, 404, []))
    same("the cook's Undo", s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a), {"ok": True, "kept": []})
    same("everything is as it was", changed(start, state(s, *ALL)), [])
    s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    same("undone twice, and a late retry of the first tap", (s.ok("POST", "/api/made", body, a)["undone"], changed(start, state(s, *ALL))), (True, []))

    # more eaten than there was, and nothing left
    r = s.ok("POST", "/api/made", {**body, "key": "too-much-eaten", "servings": 2, "who": [{"id": ann, "servings": 2}, {"id": kid, "servings": 2}], "leftovers": {"servings": 0}}, a)
    same("more eaten than made: no leftovers", (r["left"], [x["servings"] for x in r["logged"]], "Zz stew" in kitchen()), (None, [2, 2], False))
    s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    r = s.ok("POST", "/api/made", {**body, "key": "half-a-serving", "who": [], "leftovers": {"servings": 0.5}}, a)
    same("half a serving left, for nobody yet", (r["left"]["qty"], r["left"]["location"], r["logged"]), ("1/2 serving", "fridge", []))
    s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    same("both taken back", changed(start, state(s, *ALL)), [])
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"profile_id": kid, "mods": {}}, a)
    r = s.ok("POST", "/api/made", {**body, "key": "robin-without-usual", "mods": {"swap": {"zzonion": {"item": "zzleek"}}, "add": [{"item": "zzcheese", "qty": "1", "unit": "oz"}]}, "leftovers": {}}, a)
    e = next(e for e in entries(s, a, kid) if e["recipe_id"] == rid)
    same("without a usual of their own: as it was cooked, without the extra on the cook's plate", (list(json.loads(e["mods"])), json.loads(e["mods"])["swap"]["zzonion"]["item"]), (["swap"], "zzleek"))
    s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"profile_id": kid, "mods": {"skip": ["zzonion"]}}, a)


def undo_spares(s, w):
    print("Undo leaves what somebody changed since", flush=True)
    a, b, kid, rid = w["a"], w["b"], w["kid"], w["stew"]
    ann, ben = me(s, a), me(s, b)
    beef = next(f for f in s.ok("GET", "/api/fridge", tok=a) if f["name"] == "zzbeef")
    s.ok("PUT", f"/api/fridge/{beef['id']}", {"qty": "1 1/2 lb"}, a)  # all of it goes in
    start = state(s, *ALL)
    body = {"recipe_id": rid, "servings": 6, "date": TODAY, "who": [{"id": ann, "servings": 1}, {"id": kid, "servings": 1}, {"id": ben, "servings": 1}],
            "leftovers": {"servings": 3}}
    r = s.ok("POST", "/api/made", {"key": "spares-one", **body}, a)
    own, robin = (next(e for e in entries(s, a, p) if e["recipe_id"] == rid) for p in (ann, kid))
    s.ok("PUT", f"/api/diary/{robin['id']}", {"servings": 2}, b)
    logged = s.ok("POST", f"/api/made/offers/{r['id']}/log", {}, b)["id"]
    s.ok("PUT", f"/api/fridge/{r['left']['id']}", {"qty": "2 servings"}, b)
    onion = next(f for f in s.ok("GET", "/api/fridge", tok=a) if f["name"] == "zzonion")
    s.ok("PUT", f"/api/fridge/{onion['id']}", {"qty": "5 oz"}, b)
    reused = change(s, "INSERT INTO fridge(id, name, qty, household_id) SELECT id, 'zzpear', '1 each', household_id FROM (SELECT ? AS id, household_id FROM fridge WHERE id=?)", beef["id"], onion["id"]) \
        if not query(s, "SELECT id FROM fridge WHERE id=?", beef["id"]) else None  # the used-up beef's id, now another row's
    u = s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    same("what stayed", u["kept"], ["Robin's diary", "the leftovers", "zzonion"])
    now = {f["name"]: f["qty"] for f in s.ok("GET", "/api/fridge", tok=a)}
    same("the kitchen", (now.get("zzbeef"), now["zzonion"], now["Zz stew"], now.get("zzpear")), ("1 1/2 lb", "5 oz", "2 servings", "1 each" if reused else None))
    same("the cook's entry went, the changed one and the one somebody logged themselves stay",
         [bool(query(s, "SELECT 1 FROM diary WHERE id=?", i)) for i in (own["id"], robin["id"], logged)], [False, True, True])
    for i in (robin["id"], logged):
        s.ok("DELETE", f"/api/diary/{i}", tok=b)
    s.ok("DELETE", f"/api/fridge/{r['left']['id']}", tok=a)
    if reused:
        s.ok("DELETE", f"/api/fridge/{reused}", tok=a)
    s.ok("PUT", f"/api/fridge/{onion['id']}", {"qty": next(x["qty"] for x in start["fridge"] if x["id"] == onion["id"])}, a)

    # leftovers that are on the plan already stay too
    r = s.ok("POST", "/api/made", {"key": "spares-two", **body}, a)
    p = s.ok("POST", "/api/plan", {"date": (date.today() + timedelta(days=1)).isoformat(), "slot": "Lunch", "leftover_id": r["left"]["id"], "servings": 1}, b)["id"]
    same("planned leftovers", s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)["kept"], ["the leftovers"])
    s.ok("DELETE", f"/api/plan/{p}", tok=a)
    # a serving at a time, down to the last half
    s.ok("PUT", f"/api/fridge/{r['left']['id']}", {"qty": "1 1/2 servings"}, a)
    s.ok("POST", "/api/diary", {"date": TODAY, "slot": "Snack", "text": "Zz stew", "kcal": 1, "fridge": {"id": r["left"]["id"], "qty": "1 serving"}}, a)
    row = lambda: [x["qty"] for x in query(s, "SELECT qty FROM fridge WHERE id=?", r["left"]["id"])]
    same("one of 1 1/2 servings eaten", row(), ["1/2 serving"])
    s.ok("POST", "/api/diary", {"date": TODAY, "slot": "Snack", "text": "Zz stew", "kcal": 1, "fridge": {"id": r["left"]["id"], "qty": "1/2 serving"}}, a)
    same("and the last half", row(), [])
    for e in entries(s, a, ann):
        if e["text"] == "Zz stew" and e["slot"] == "Snack":
            change(s, "DELETE FROM diary WHERE id=?", e["id"])


def kept_some(s, w):
    print("Put in the kitchen before Made it (Keep some)", flush=True)
    a, b, c, rid = w["a"], w["b"], w["c"], w["stew"]
    ann = me(s, a)
    ask = lambda n=6: (lambda r: (r["kept"], [p["servings"] for p in r["people"]][:1], sum(p["servings"] for p in r["people"])))(
        s.ok("GET", f"/api/made/who?recipe_id={rid}&servings={n}", tok=a))
    keep = lambda qty: s.ok("POST", "/api/fridge", {"name": "Zz stew", "qty": qty, "meal": True, "recipe_id": rid, "location": "freezer"}, a)["id"]
    qty = lambda: sorted(f["qty"] for f in s.ok("GET", "/api/fridge", tok=a) if f["name"] == "Zz stew")
    for e in entries(s, a, ann):
        if e["recipe_id"] == rid:
            s.ok("DELETE", f"/api/diary/{e['id']}", tok=a)
    old = keep("2 servings")
    change(s, "UPDATE fridge SET purchased_at='2026-01-02T12:00:00' WHERE id=?", old)
    same("leftovers of another day aren't of this one", ask()[:2], (0, [1]))
    keep("3 containers")
    same("three containers of it are", ask()[:2], (3, [1]))
    same("nobody starts at more than what is left", (ask(3.5)[2], ask(3)[2], ask(1)[2]), (0.5, 0, 0))
    r = s.ok("POST", "/api/made", {"key": "kept-some-1", "recipe_id": rid, "servings": 6, "date": TODAY, "who": [{"id": ann, "servings": 1}], "leftovers": {"servings": 2}}, a)
    same("the next time it is made they are counted already", (ask()[0], qty()), (0, ["2 servings", "2 servings", "3 containers"]))
    s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    same("Undo takes its own leftovers, not the others", (ask()[0], qty()), (3, ["2 servings", "3 containers"]))
    for f in s.ok("GET", "/api/fridge", tok=a):
        if f["name"] == "Zz stew":
            s.ok("DELETE", f"/api/fridge/{f['id']}", tok=a)


def planned(s, w):
    print("Made it on a planned meal", flush=True)
    a, b, c, rid = w["a"], w["b"], w["c"], w["stew"]
    ann, sam = me(s, a), w["sam"]
    s.ok("POST", "/api/fridge", {"name": "zzbeef", "qty": "9 lb"}, a)
    plan = lambda tok, **more: s.ok("POST", "/api/plan", {"date": TODAY, "slot": "Lunch", "recipe_id": rid, "servings": 4, **more}, tok)["id"]
    x = plan(b, mods={"skip": ["zzonion"]})
    start = state(s, *ALL)
    row = lambda i: query(s, "SELECT * FROM plan WHERE id=?", i)[0]
    r = s.ok("GET", f"/api/made/who?plan_id={x}&day={TODAY}", tok=a)
    same("the servings of the plan", (r["servings"], r["title"]), (4, "Zz stew"))
    same("or of the recipe page, when they were changed there", s.ok("GET", f"/api/made/who?plan_id={x}&servings=2.5", tok=a)["servings"], 2.5)
    two = []
    th = [threading.Thread(target=lambda t, k: two.append((k, s.ok("POST", "/api/made", {"key": f"planned-{k}", "plan_id": x, "date": TODAY, "who": [{"id": me(s, t), "servings": 1}], "leftovers": {"servings": 3}}, t))), args=(t, k))
          for t, k in ((a, "ann"), (b, "ben"))]
    [t.start() for t in th], [t.join() for t in th]
    same("two people tap it at once: done once", (sorted(bool(r.get("already")) for _, r in two), len(query(s, "SELECT id FROM fridge WHERE name='Zz stew' AND meal=1"))), ([False, True], 1))
    k, r = next(t for t in two if not t[1].get("already"))
    tok = a if k == "ann" else b
    e = next(e for e in entries(s, tok, me(s, tok)) if e["recipe_id"] == rid)
    same("in its slot, with the changes it was planned with", (e["slot"], e["mods"]), ("Lunch", '{"skip": ["zzonion"]}'))
    same("marked made", bool(row(x)["made_at"]), True)
    same("asked again", (s.ok("GET", f"/api/made/who?plan_id={x}", tok=a), s.ok("POST", "/api/made", {"key": "planned-later", "plan_id": x}, a)), ({"already": True},) * 2)
    s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, tok)
    same("taken back, with what the plan had set aside", changed(start, state(s, *ALL)), [])
    same("(it had some)", len(query(s, "SELECT id FROM plan_use WHERE plan_id=?", x)) > 0, True)
    beef = lambda: float(sum(Fraction(n) for f in s.ok("GET", "/api/fridge", tok=a) if f["name"] == "zzbeef" for n in f["qty"].split()[:-1]))
    had = beef()
    r = s.ok("POST", "/api/made", {"key": "planned-fewer", "plan_id": x, "servings": 2, "date": TODAY, "who": []}, a)
    fewer = beef(); s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    r = s.ok("POST", "/api/made", {"key": "planned-all", "plan_id": x, "date": TODAY, "who": []}, a)
    every = beef(); s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    same("half the servings made: half of it used, and Undo gives it back", (had > fewer, had - every, changed(start, state(s, *ALL))), (True, 2 * (had - fewer), []))
    # with the page's own changes, and for a day that has passed
    r = s.ok("POST", "/api/made", {"key": "planned-exact", "plan_id": x, "date": TODAY, "mods": {}, "exact": True, "who": [{"id": ann, "servings": 2}]}, a)
    same("made exactly as written", next(e["mods"] for e in entries(s, a, ann) if e["recipe_id"] == rid), "")
    s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    y = plan(a, date=yesterday, shop=False)
    s.ok("POST", "/api/made", {"key": "planned-yesterday", "plan_id": y, "date": TODAY, "who": [{"id": ann, "servings": 1}, {"id": sam, "servings": 1}]}, a)
    same("yesterday's meal goes in yesterday's diary, and is still offered today", ([e["recipe_id"] for e in entries(s, a, ann, yesterday)], [o["date"] for o in s.ok("GET", "/api/made/offers", tok=c)]), ([rid], [yesterday]))
    f = plan(a, date=(date.today() + timedelta(days=2)).isoformat(), shop=False)
    s.ok("POST", "/api/made", {"key": "planned-ahead", "plan_id": f, "date": TODAY, "who": [{"id": ann, "servings": 1}]}, a)
    same("one planned for later goes in today's", len([e for e in entries(s, a, ann) if e["recipe_id"] == rid]), 1)
    # Sam got the app while the sheet was open: an offer, not an entry
    same("somebody who has the app by now", [e for e in entries(s, c, sam, yesterday) if e["recipe_id"] == rid], [])


def running_low(s, w):
    print("Made it uses up what an every-day meal needs", flush=True)
    a = w["a"]
    coffee = s.ok("POST", "/api/recipes", {"title": "Zz porridge", "servings": 1, "ingredients": [{"item": "zzmilk", "qty": "1", "unit": "cup"}]}, a)["id"]
    s.ok("POST", "/api/fridge", {"name": "zzmilk", "qty": "20 cup"}, a)
    s.ok("POST", "/api/plan", {"date": TODAY, "slot": "Breakfast", "recipe_id": coffee, "servings": 1, "repeat": "daily", "shop": False}, a)
    big = s.ok("POST", "/api/recipes", {"title": "Zz pudding", "servings": 1, "ingredients": [{"item": "zzmilk", "qty": "20", "unit": "cup"}]}, a)["id"]
    s.ok("GET", "/api/fridge", tok=a)
    start = state(s, *ALL)
    on_list = lambda: [g["name"] for g in s.ok("GET", "/api/grocery", tok=a) if g["name"] == "zzmilk"]
    r = s.ok("POST", "/api/made", {"key": "uses-it-all", "recipe_id": big, "servings": 1, "date": TODAY, "who": [{"id": me(s, a), "servings": 1}]}, a)
    same("it goes on the grocery list", on_list(), ["zzmilk"])
    s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    same("and comes off with Undo", (changed(start, state(s, *ALL)), on_list()), ([], []))
    r = s.ok("POST", f"/api/recipes/{big}/made", {"servings": 1}, a)  # the plain Made it (drinks, every-day meals)
    same("the plain one", on_list(), ["zzmilk"])
    s.ok("POST", "/api/made/undo", {"undo": r["undo"]}, a)
    same("taken back too", on_list(), [])
    r = s.ok("POST", "/api/made", {"key": "uses-it-all-2", "recipe_id": big, "servings": 1, "date": TODAY, "who": []}, a)
    g = next(g for g in s.ok("GET", "/api/grocery", tok=a) if g["name"] == "zzmilk")
    s.ok("PUT", f"/api/grocery/{g['id']}", {"checked": 1}, a)
    s.ok("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, a)
    same("in the cart already: it stays", on_list(), ["zzmilk"])


def alone(s, w):
    print("Someone who lives alone", flush=True)
    z, zoe = w["z"], me(s, w["z"])
    r = s.ok("GET", f"/api/made/who?recipe_id={w['zrecipe']}&servings=1&day={TODAY}", tok=z)
    same("only themselves", [(p["me"], p["servings"]) for p in r["people"]], [(True, 1)])
    r = s.ok("POST", "/api/made", {"key": "all-by-myself", "recipe_id": w["zrecipe"], "servings": 1, "date": TODAY, "who": [{"id": zoe, "servings": 1}]}, z)
    same("one serving, one entry", (r["left"], r["offered"], len(entries(s, z, zoe))), (None, [], 1))
    change(s, "UPDATE made SET created_at='2026-01-01T00:00:00' WHERE id=?", r["id"])
    s.ok("POST", "/api/made", {"key": "all-by-myself-2", "recipe_id": w["zrecipe"], "servings": 1, "date": TODAY}, z)
    same("what is needed to take it back is forgotten after a while", (query(s, "SELECT id FROM made WHERE id=?", r["id"]), s.call("POST", "/api/made/undo", {"undo": {"made": r["id"]}}, z)[0]), ([], 404))


def run(s):
    s.owner()
    w = {"a": s.household("ann@example.com", "Ann"), "z": s.household("zoe@example.com", "Zoe")}
    w["b"] = s.join(w["a"], "ben@example.com", "Ben")
    w["stew"] = s.ok("POST", "/api/recipes", {"title": "Zz stew", "servings": 6, "ingredients": [
        {"item": "zzbeef", "qty": "1 1/2", "unit": "lb"}, {"item": "zzonion", "qty": "12", "unit": "oz"}, {"item": "zzsalt", "qty": "1", "unit": "tsp"}]}, w["a"])["id"]
    w["soup"] = s.ok("POST", "/api/recipes", {"title": "Zz soup", "servings": 2, "ingredients": [{"item": "zzleek", "qty": "1", "unit": ""}]}, w["a"])["id"]
    w["zrecipe"] = s.ok("POST", "/api/recipes", {"title": "Zz egg", "servings": 1, "ingredients": [{"item": "egg", "qty": "1", "unit": ""}]}, w["z"])["id"]
    for part in (people, rights, invites, claim, who_ate, undo_spares, kept_some, planned, running_low, alone):
        part(s, w)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        sys.exit("Give an empty folder.")
    (folder / "people_stub.py").write_text(STUB, encoding="utf-8")
    with Scratch(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 8778, app="people_stub:app", PYTHONPATH=folder.resolve()) as s:
        run(s)
        log = (s.folder / "server.out").read_text(encoding="utf-8", errors="replace")
    crashes = [x for x in log.split("Traceback")[1:] if "test" not in x.splitlines()[-1] and "IntegrityError: test" not in x]
    same("the server's own errors", [x.strip().splitlines()[-1] for x in crashes], [])
    return report(problems, "People without the app, claiming and Made it are right.")


if __name__ == "__main__":
    sys.exit(main())
