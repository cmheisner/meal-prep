"""Household isolation check (accounts step 3; run it again in the step 7 security review).

Two new accounts each start a household. A makes a row in every household-private table, tagged with a
random marker; B then calls every GET route the server lists (from /openapi.json) and tries to change or delete
A's rows by id. It prints whatever of A's B could see or change, and exits 1 if anything private leaked.

A's household also has Sam, a person without the app, whose diary A keeps: B must not get at that either. And Cat, who
lives with A and has an account of their own: A does with Cat's ids everything B tries with A's, and must not see or change a
thing (a housemate only shares the kitchen, the lists and the plan).

Private to a household: its recipes (all but the starter library, library=1) with their step pictures and covers,
the foods it adds or changes, and the food pictures it uploads. Shared: the catalog's own foods, and the food
pictures the owner (household 1) uploads or that are found online; those only the owner can change. A new account
needs an invite, and one invite makes one account.

    venv\\Scripts\\python.exe tools\\isolation_check.py <empty scratch folder> [port, default 8771]

It starts its own server (tools/scratch_server.py), with /openapi.json on.
"""
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import date
from pathlib import Path

from scratch_server import OWNER, PNG, Scratch

S: Scratch  # the server (main)


def call(method, path, body=None, tok=None, data=None, ctype="application/json"):
    h = {"Content-Type": ctype}
    if tok:
        h["Authorization"] = "Bearer " + (S.owner() if tok == OWNER else tok)
    if body is not None:
        data = json.dumps(body).encode()
    req = urllib.request.Request(S.base + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")


def js(text):
    try:
        return json.loads(text)
    except ValueError:
        return None


def upload(tok, **fields):
    """POST /api/photos; returns the photo's id."""
    b = uuid.uuid4().hex
    parts = "".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items())
    head = f'{parts}--{b}\r\nContent-Disposition: form-data; name="file"; filename="x.png"\r\nContent-Type: image/png\r\n\r\n'
    s, r = call("POST", "/api/photos", tok=tok, data=head.encode() + PNG + f"\r\n--{b}--\r\n".encode(),
                ctype=f"multipart/form-data; boundary={b}")
    if s != 200:
        sys.exit(f"setup: photo upload {fields} failed ({s}): {r[:150]}")
    return js(r)["id"]


def signup(email, **more):
    return call("POST", "/api/auth/signup", {"email": email, "password": "longpassword1", **more})


def account(tag, who):
    tok = S.signup(f"{who}{tag}@example.com")
    s, r = call("POST", "/api/household", {"name": who.title()}, tok=tok)
    if s != 200:
        sys.exit(f"starting a household failed ({s}): {r}")
    return tok, js(r)["profile"]["id"]


def check_foods(tag, A, B, leaks):
    """What a household adds or changes in the food list stays its own, and never changes a library recipe's numbers."""
    food = {"serving": "1 cup (100 g)", "serving_g": 100, "kcal": 100, "protein_g": 1, "carbs_g": 1, "fat_g": 1}
    name = "zzroot" + "".join(chr(ord("a") + int(c, 16)) for c in tag)  # letters only: ingredient names drop digits
    s, r = call("POST", "/api/foods", {"name": name, "shared": True, **food}, tok=OWNER)
    fid = s == 200 and js(r)["id"]
    s, r = call("POST", "/api/recipes", {"title": f"Zz {tag} library soup", "servings": 1,
                                         "ingredients": [{"item": name, "qty": "200", "unit": "g"}]}, tok=OWNER)
    rid = s == 200 and js(r)["id"]
    if not fid or not rid:
        sys.exit(f"setup: the owner's shared food or recipe failed: {r[:150]}")
    call("PUT", f"/api/recipes/{rid}", {"library": True}, tok=OWNER)
    est = lambda: (js(call("GET", f"/api/recipes/{rid}", tok=OWNER)[1]) or {}).get("est_kcal")
    first = est()
    if first != 200:
        sys.exit(f"setup: the library recipe should come to 200 kcal, not {first}")
    seen = lambda tok, q=name: [(f["name"], f["kcal"]) for f in js(call("GET", f"/api/foods?q={q}", tok=tok)[1]) or []]

    s, r = call("PUT", f"/api/foods/{fid}", {"name": name, **food, "kcal": 900}, tok=B)
    if s != 200 or seen(B) != [(name, 900)]:
        leaks.append(f"B's own version of a shared food should take its place for B ({s}): {seen(B)}")
    for who, tok in (("A", A), ("the owner", OWNER)):
        if seen(tok) != [(name, 100)]:
            leaks.append(f"B's edit of a shared food reached {who}: {seen(tok)}")
    s, r = call("POST", "/api/foods/label", {"name": f"{name} jar", **food, "kcal": 700}, tok=B)
    if s != 200 or not seen(B, name + "%20jar"):
        leaks.append(f"setup: B's food from a label failed ({s}): {r[:100]}")
    if seen(A, name + "%20jar"):
        leaks.append("A finds a food B added from a label")
    if call("POST", "/api/foods", {"name": f"zzshared{tag}", "shared": True, **food}, tok=B)[0] == 200:
        leaks.append("B added a food for everyone")
    call("PUT", f"/api/recipes/{rid}", {"ingredients": [{"item": name, "qty": "200", "unit": "g"}]}, tok=OWNER)  # worked out again
    if est() != first:
        leaks.append(f"B's foods changed a library recipe's calories: {first} -> {est()}")
    b = (js(call("GET", f"/api/recipes/{rid}", tok=B)[1]) or {}).get("est_kcal")
    if b != first:
        leaks.append(f"a library recipe shows B other calories than everyone: {b}")


def check_pictures(tag, M, A, B, arid, leaks):
    """Food pictures, and the pictures of A's private recipe `arid`."""
    default = lambda tok, n: (js(call("POST", "/api/items/lookup", {"names": [n]}, tok=tok)[1]) or [{}])[0].get("photo_id")
    listed = lambda tok, n: [p["id"] for p in js(call("GET", "/api/items/photos?name=" + urllib.parse.quote(n), tok=tok)[1]) or []]
    file = lambda tok, pid: call("GET", f"/api/photos/{pid}/file", tok=tok)[0]

    mine = upload(A, item=f"{M} fig", caption=M)
    if default(A, f"{M} fig") != mine or file(A, mine) != 200:
        leaks.append("A doesn't see the food picture it uploaded")
    if default(B, f"{M} fig") or listed(B, f"{M} fig") or file(B, mine) == 200:
        leaks.append("B sees the food picture A uploaded")
    n = f"zzplum {tag}"
    shared = upload(OWNER, item=n)
    own = upload(B, item=n)
    if default(B, n) != own or listed(B, n) != [own, shared]:
        leaks.append("B's own food picture isn't the one B sees first")
    if default(A, n) != shared or listed(A, n) != [shared]:
        leaks.append("B's food picture changed what A sees")
    for m, p, b in [("DELETE", f"/api/photos/{shared}", None), ("PUT", f"/api/photos/{shared}", {"caption": "B"}),
                    ("POST", "/api/items/photo", {"name": n}), ("POST", "/api/photos/autofill", {}),
                    ("POST", f"/api/photos/{own}/share", {})]:
        s, _ = call(m, p, b, tok=B)
        if s < 400:
            leaks.append(f"B could {m} {p} (a food picture everyone sees is the owner's to change): {s}")
    if default(A, n) != shared:
        leaks.append("B replaced a shared food picture")

    step, loose, cover = upload(A, kind="step", caption=M), upload(A, kind="step", caption=M), upload(A, recipe_id=arid, caption=M)
    call("PUT", f"/api/recipes/{arid}", {"cover_photo_id": cover, "steps": [{"text": M, "photo_id": step}]}, tok=A)
    r = js(call("GET", f"/api/recipes/{arid}", tok=A)[1])
    if r["steps"][0].get("photo_id") != step or r.get("cover_photo_id") != cover or [file(A, i) for i in (step, loose, cover)] != [200] * 3:
        leaks.append("A doesn't see its own recipe's pictures")
    pics = {"step picture": step, "unused step picture": loose, "cover": cover}
    pics["photo found online"] = found = upload(A, recipe_id=arid, caption=M)
    con = S.db()
    with con:
        con.execute("UPDATE photos SET household_id=NULL, source_url='https://example.com/x' WHERE id=?", (found,))
    con.close()
    if file(A, found) != 200:
        leaks.append("A doesn't see the photo found online for its recipe")
    s, r = call("POST", "/api/recipes", {"title": "B's own"}, tok=B)
    brid = js(r)["id"]
    before = call("GET", f"/api/recipes/{arid}", tok=A)[1]
    for what, pid in pics.items():
        if file(B, pid) == 200:
            leaks.append(f"B opens the {what} of A's private recipe")
        call("PUT", f"/api/recipes/{brid}", {"cover_photo_id": pid}, tok=B)
        call("PUT", f"/api/recipes/{brid}", {"steps": [{"text": "x", "photo_id": pid}]}, tok=B)
        b = js(call("GET", f"/api/recipes/{brid}", tok=B)[1])
        if b.get("cover_photo_id") or b["steps"][0].get("photo_id") or file(B, pid) == 200:
            leaks.append(f"B put the {what} of A's private recipe on its own recipe")
        for m, p, body in [("POST", f"/api/photos/{pid}/vote", None), ("POST", f"/api/photos/{pid}/share", {}),
                           ("PUT", f"/api/photos/{pid}", {"caption": "B", "recipe_id": brid}), ("DELETE", f"/api/photos/{pid}", None)]:
            s, _ = call(m, p, body, tok=B)
            if s < 400:
                leaks.append(f"B could {m} {p} with the {what} of A's private recipe: {s}")
        s, r = call("POST", "/api/diary", {"date": "2026-01-05", "slot": "Lunch", "text": "x", "photo_id": pid}, tok=B)
        if s == 200 and (call("DELETE", f"/api/diary/{js(r)['id']}", tok=B)[0] != 200 or file(A, pid) != 200):
            leaks.append(f"B's diary took the {what} of A's private recipe")
    if call("GET", f"/api/recipes/{arid}", tok=A)[1] != before:
        leaks.append("B changed the pictures of A's private recipe")
    # A's private recipe by its id, in B's own rows: its title must not come back
    call("POST", "/api/grocery", {"name": "bread", "recipe_id": arid}, tok=B)
    call("POST", "/api/diary", {"date": "2026-01-05", "slot": "Lunch", "text": "x", "kcal": 1, "recipe_id": arid}, tok=B)


def check_signup(tag, A, leaks):
    """No code, a made-up code and a used code make no account; one code makes one."""
    tries = [("no invite", {}), ("a made-up invite", {"code": "nope" + tag})]
    code = js(call("POST", "/api/household/invites", {}, tok=A)[1])["code"]
    s, r = signup(f"carol{tag}@example.com", code=code)
    if s != 200:
        leaks.append(f"sign-up with a good invite failed ({s}): {r[:100]}")
        return
    C = js(r)["token"]
    tries.append(("an invite someone signed up with", {"code": code}))
    s, r = call("POST", "/api/household", {"name": "Carol"}, tok=C)
    if s != 200 or js(r)["household"]["id"] == js(call("GET", "/api/auth/me", tok=A)[1])["household"]["id"]:
        leaks.append(f"starting an own household after an invited sign-up failed ({s})")
    for i, (what, body) in enumerate(tries):
        s, _ = signup(f"dave{i}{tag}@example.com", **body)
        if s == 200:
            leaks.append(f"sign-up worked with {what}")
    if call("POST", "/api/invites/join", {"code": code, "name": "Eve"}, tok=C)[0] == 200:
        leaks.append("a used invite let someone in")


def check_housemate(tag, A, rid, leaks):
    """Cat has an account and lives with A: what is Cat's own, A neither sees nor changes, by any route."""
    C = S.join(A, f"cat{tag}@example.com", "Cat")
    cat = js(call("GET", "/api/auth/me", tok=C)[1])["profile"]["id"]
    K = "ZZC" + tag
    def ok(m, p, b=None):
        s, r = call(m, p, b, tok=C)
        return js(r) if s == 200 else sys.exit(f"setup: Cat's {m} {p} ({s}): {r[:150]}")

    pic = upload(C, kind="meal", caption=K)
    entry = ok("POST", "/api/diary", {"date": "2026-01-05", "slot": "Lunch", "text": K + " soup", "kcal": 345, "photo_id": pic})["id"]
    ok("POST", "/api/diary", {"date": "2026-01-05", "slot": "Dinner", "recipe_id": rid, "servings": 1})
    ok("POST", f"/api/profiles/{cat}/weights", {"date": "2026-01-05", "weight_lb": 187.63})
    ok("PUT", f"/api/profiles/{cat}", {"height_in": 61.37, "goal_weight_lb": 176.51, "sex": "f", "birthdate": "1991-02-03", "water_on": 1})
    ok("PUT", f"/api/recipes/{rid}/usual", {"mods": {"skip": [K.lower()]}})
    ok("PUT", "/api/swaps/always", {"group": "milk", "choice": "oat"})
    water = ok("POST", "/api/water", {"date": "2026-01-05", "oz": 47.3})["id"]
    offer = js(call("POST", "/api/made", {"key": "housemate-check", "recipe_id": rid, "servings": 1, "who": [{"id": cat, "servings": 1}]}, tok=A)[1])
    if offer.get("logged") or offer.get("offered") != ["Cat"]:
        leaks.append(f"A's Made it logged something for Cat: {offer}")
    oid = ok("GET", "/api/made/offers")[0]["id"]

    span = "start=2026-01-01&end=2030-01-10"
    pages = (f"/api/diary?{span}&profile_id={cat}", f"/api/profiles/{cat}/weights", "/api/profiles", f"/api/recipes/{rid}/usual?profile_id={cat}", "/api/swaps/always",
             f"/api/water?date=2026-01-05&profile_id={cat}", "/api/made/offers", f"/api/photos/{pic}/file")
    mine = lambda: {p: call("GET", p, tok=C) for p in pages}
    was = mine()
    fill = {"did": entry, "wid": water, "oid": oid, "rid": rid, "photo_id": pic}
    secret = (K.lower(), "187.63", "61.37", "176.51", "1991-02-03", "47.3")
    query = {"/api/diary": f"?{span}&profile_id={cat}", "/api/plan": f"?{span}", "/api/water": f"?profile_id={cat}&date=2026-01-05",
             f"/api/recipes/{rid}/usual": f"?profile_id={cat}", "/api/made/who": f"?recipe_id={rid}&servings=1", "/api/foods": "?q=" + K,
             "/api/ideas": "?limit=-1", "/api/swaps/always": f"?profile_id={cat}"}
    tried = 0
    for path, ops in sorted(js(call("GET", "/openapi.json")[1])["paths"].items()):
        if not path.startswith("/api/") or "get" not in ops:
            continue
        p = path.replace("/profiles/{pid}", f"/profiles/{cat}").replace("/photos/{pid}", f"/photos/{pic}")
        for k, v in fill.items():
            p = p.replace("{" + k + "}", str(v))
        if "{" in p:
            continue
        s, body = call("GET", p + query.get(p, ""), tok=A)
        tried += 1
        hit = next((m.group() for x in secret if (m := re.search(rf".{{0,60}}(?<!\d){re.escape(x)}(?!\d).{{0,20}}", body.lower()))), None)
        if hit or (p.endswith(f"/photos/{pic}/file") and s == 200):
            leaks.append(f"a housemate reads Cat's through GET {p} ({s}): {hit}")
    if [s for s, _ in was.values()] != [200] * len(pages) or not all(any(x in str(body).lower() for _, body in was.values()) for x in secret):
        leaks.append("setup: Cat can't see all of what Cat wrote")
    if tried < 40:
        leaks.append(f"setup: only {tried} pages were tried")
    for m, p, b in [("POST", "/api/diary", {"profile_id": cat, "date": "2026-01-05", "text": "A"}), ("PUT", f"/api/diary/{entry}", {"text": "A"}),
                    ("DELETE", f"/api/diary/{entry}", None), ("PUT", f"/api/profiles/{cat}", {"name": "A"}), ("PUT", f"/api/profiles/{cat}", {"share_diary": 1}),
                    ("DELETE", f"/api/profiles/{cat}", None), ("DELETE", f"/api/profiles/{cat}/details", None),
                    ("POST", f"/api/profiles/{cat}/weights", {"date": "2026-01-04", "weight_lb": 1}),
                    ("PUT", f"/api/recipes/{rid}/usual", {"profile_id": cat, "mods": {"skip": ["a"]}}),
                    ("PUT", "/api/swaps/always", {"profile_id": cat, "group": "milk", "choice": "soy"}),
                    ("POST", "/api/water", {"profile_id": cat, "date": "2026-01-05", "oz": 8}), ("DELETE", f"/api/water/{water}", None),
                    ("POST", f"/api/made/offers/{oid}/log", {}), ("DELETE", f"/api/made/offers/{oid}", None),
                    ("POST", "/api/household/invites", {"profile_id": cat}), ("PUT", f"/api/photos/{pic}", {"caption": "A"}),
                    ("DELETE", f"/api/photos/{pic}", None), ("POST", f"/api/photos/{pic}/share", {})]:
        s, body = call(m, p, b, tok=A)
        if s < 400 and (m, p) != ("DELETE", f"/api/made/offers/{oid}"):  # (answers ok for one that isn't there; Cat's must stay)
            leaks.append(f"a housemate could {m} {p}: {s} {body[:100]}")
    ok("PUT", f"/api/profiles/{cat}", {"share_diary": 1})  # while Cat shares the diary A sees its picture, but can't keep it
    seen = call("GET", f"/api/photos/{pic}/file", tok=A)[0]
    s, _ = call("PUT", f"/api/recipes/{rid}", {"cover_photo_id": pic}, tok=A)
    ok("PUT", f"/api/profiles/{cat}", {"share_diary": 0})
    if seen != 200 or s != 404 or call("GET", f"/api/photos/{pic}/file", tok=A)[0] == 200:
        leaks.append(f"a housemate could make Cat's meal photo a recipe's cover, and keep it that way (seen {seen}, cover {s})")
    now = mine()
    leaks.extend(f"a housemate changed Cat's {p}: {was[p]} -> {now[p]}" for p in pages if was[p] != now[p])


def check_planned(M, B, rid, leaks):
    """What is on a household's plan it may read, so B tries to get A's private recipe on theirs by every way there is."""
    box = {"name": "zzbox", "qty": "3 servings", "meal": True, "location": "fridge", "recipe_id": rid}
    s, r = call("POST", "/api/plan", {"date": "2026-01-08", "slot": "Lunch", "note": "zzown"}, tok=B)
    if s != 200:
        sys.exit(f"setup: B's own planned meal failed ({s}): {r[:150]}")
    day = {"date": "2026-01-08", "slot": "Dinner"}
    tries = [("PUT", f"/api/plan/{js(r)['id']}", {"recipe_id": rid}), ("POST", "/api/plan", {**day, "recipe_id": rid, "repeat": "daily"}),
             ("POST", "/api/made", {"key": "b-tries-to-cook-it", "recipe_id": rid, "leftovers": {"servings": 2}}),
             ("GET", f"/api/made/who?recipe_id={rid}", None), ("POST", "/api/diary", {**day, "recipe_id": rid})]
    for m, p, b in tries:
        s, r = call(m, p, b, tok=B)
        if s < 400 or s >= 500:
            leaks.append(f"{m} {p} with A's private recipe: {s}")
    # as leftovers in B's kitchen that say they are of A's recipe (added, or put back with either Undo), then planned
    call("POST", "/api/fridge", box, tok=B)
    call("POST", "/api/made/undo", {"undo": {"fridge": [{"id": 990001, **box}]}}, tok=B)
    call("POST", "/api/fridge/batch", {"action": "restore", "rows": [{"id": 990002, **box}]}, tok=B)
    boxes = [f for f in js(call("GET", "/api/fridge", tok=B)[1]) if f["name"] == "zzbox"]
    if len(boxes) != 3:
        leaks.append(f"setup: B should have three meals to plan, not {len(boxes)}")
    for f in boxes:
        for b in ({}, {"recipe_id": rid}):
            call("POST", "/api/plan", {**day, "leftover_id": f["id"], "servings": 1, **b}, tok=B)
    for p in ("/api/plan?start=2026-01-01&end=2026-01-31", "/api/fridge", "/api/recipes", f"/api/recipes/{rid}"):
        s, r = call("GET", p, tok=B)
        if M.lower() in r.lower() or p.endswith(f"/{rid}") and s != 404:
            leaks.append(f"GET {p} shows B A's private recipe once B has tried to plan it ({s})")


def check():
    tag = uuid.uuid4().hex[:6]
    M = "ZZA" + tag  # A's marker
    A, apid = account(tag, "alice")
    B, _ = account(tag, "bob")

    def make(path, body):
        s, r = call("POST", path, body, tok=A)
        if s != 200:
            print(f"setup: {path} failed ({s}): {r[:150]}")
        return js(r) if s == 200 else None

    ids = {}
    r = make("/api/recipes", {"title": M + " stew", "notes": M, "ingredients": [{"item": "beef", "qty": "1 lb"}],
                              "steps": [{"text": M}]})
    ids["rid"] = r and r.get("id")
    make("/api/grocery", {"name": M + " milk", "qty": "1"})
    g = js(call("GET", "/api/grocery", tok=A)[1]) or []
    g = g if isinstance(g, list) else g.get("items", [])
    ids["gid"] = next((x["id"] for x in g if M in x.get("name", "")), None)
    r = make("/api/fridge", {"name": M + " cheese", "qty": "1"})
    ids["fid"] = r and r.get("id")
    r = make("/api/notes", {"title": M, "body": M})
    ids["nid"] = r and r.get("id")
    r = make("/api/diary", {"date": "2026-01-05", "slot": "Lunch", "text": M + " sandwich", "kcal": 400})
    ids["did"] = r and r.get("id")
    r = make("/api/plan", {"date": "2026-01-06", "slot": "Dinner", "recipe_id": ids["rid"], "servings": 2, "note": M})
    ids["pid"] = r and r.get("id")
    make(f"/api/profiles/{apid}/weights", {"date": "2026-01-05", "weight_lb": 123.4})
    call("PUT", "/api/swaps/always", {"group": "milk", "choice": "hemp"}, tok=A)
    call("PUT", f"/api/profiles/{apid}", {"goal_weight_lb": 111.1}, tok=A)
    make("/api/prices/stores", {"name": M + " Mart", "maps_url": f"https://www.google.com/maps/place/{M}+Mart,+1+{M}+St"})  # not shared
    call("PUT", f"/api/profiles/{apid}", {"water_on": 1, "water_goal_oz": 122.2}, tok=A)
    r = make("/api/water", {"date": "2026-01-05", "oz": 33.3})
    ids["wid"] = r and r.get("id")
    make("/api/prices/receipt", {"store": M + " Mart", "date": "2026-01-05", "items": [{"name": M + " bread", "price": 3.21}]})
    r = make("/api/household/invites", {})
    ids["iid"] = r and r.get("id")
    r = make("/api/foods", {"name": M + " food", "kcal": 1})
    ids["foodid"] = r and r.get("id")

    def a_snapshot():
        out = {}  # (what only A sees; Sam's is in sams())
        for p in ("/api/grocery", "/api/fridge", "/api/notes", "/api/plan?start=2026-01-01&end=2026-01-10",
                  f"/api/diary?start=2026-01-05&end=2026-01-05&profile_id={apid}", f"/api/profiles/{apid}/weights", "/api/profiles",
                  "/api/prices/stores", "/api/prices", "/api/household/invites", "/api/swaps/always", f"/api/recipes/{ids['rid']}",
                  f"/api/water?profile_id={apid}&date=2026-01-05"):
            s, out[p] = call("GET", p, tok=A)
            if s != 200:
                sys.exit(f"setup: A can't read its own {p} ({s})")
        return out

    # Sam has no account; Cat has one
    sam = make("/api/profiles", {"name": M + " Sam", "goal_weight_lb": 144.4})["id"]
    make(f"/api/profiles/{sam}/weights", {"date": "2026-01-05", "weight_lb": 155.5})
    call("PUT", f"/api/recipes/{ids['rid']}/usual", {"profile_id": sam, "mods": {"skip": ["zzsamskips"]}}, tok=A)
    r = make("/api/diary", {"profile_id": sam, "date": "2026-01-05", "slot": "Lunch", "text": M + " Sam's soup", "kcal": 300,
                            "photo_id": upload(A, kind="meal", caption=M)})
    sdid = r and r["id"]
    siid = make("/api/household/invites", {"profile_id": sam})["id"]

    def sams():
        out = {}
        for p in (f"/api/diary?start=2026-01-01&end=2026-01-10&profile_id={sam}", f"/api/profiles/{sam}/weights", "/api/profiles",
                  "/api/household/invites", f"/api/recipes/{ids['rid']}/usual?profile_id={sam}"):
            s, out[p] = call("GET", p, tok=A)
            if s != 200:
                sys.exit(f"setup: A can't read Sam's {p} ({s})")
        return out

    leaks = []
    was = sams()
    if M not in was[f"/api/diary?start=2026-01-01&end=2026-01-10&profile_id={sam}"] or "155.5" not in was[f"/api/profiles/{sam}/weights"]:
        leaks.append("setup: A can't see what it wrote for Sam")
    today = str(date.today())
    for m, p, b in [("GET", f"/api/diary?start=2026-01-01&end=2026-01-10&profile_id={sam}", None), ("GET", f"/api/profiles/{sam}/weights", None),
                    ("POST", "/api/diary", {"profile_id": sam, "date": "2026-01-05", "text": "B"}), ("PUT", f"/api/diary/{sdid}", {"text": "B"}),
                    ("DELETE", f"/api/diary/{sdid}", None), ("PUT", f"/api/profiles/{sam}", {"name": "B"}), ("DELETE", f"/api/profiles/{sam}", None),
                    ("DELETE", f"/api/profiles/{sam}/details", None), ("POST", f"/api/profiles/{sam}/weights", {"date": "2026-01-04", "weight_lb": 1}),
                    ("GET", f"/api/recipes/{ids['rid']}/usual?profile_id={sam}", None),
                    ("PUT", f"/api/recipes/{ids['rid']}/usual", {"profile_id": sam, "mods": {"skip": ["b"]}}),
                    ("POST", "/api/household/invites", {"profile_id": sam}), ("DELETE", f"/api/household/invites/{siid}", None)]:
        s, body = call(m, p, b, tok=B)
        if M in body or "155.5" in body or "zzsamskips" in body:
            leaks.append(f"{m} {p}: B sees Sam's: {body[:120]}")
        if s < 400 and body.strip() not in ("[]", "{}", '{"mods":null}', "null"):
            leaks.append(f"{m} {p}: B gets an answer about Sam ({s}): {body[:120]}")
    s, r = call("POST", "/api/recipes", {"title": "B's pie", "servings": 2}, tok=B)
    s, _ = call("POST", "/api/made", {"key": "isolation-check", "recipe_id": js(r)["id"], "servings": 2, "date": today,
                                      "who": [{"id": sam, "servings": 1}]}, tok=B)
    if s < 400:
        leaks.append(f"B's Made it wrote to Sam's diary: {s}")
    if sams() != was:
        leaks.append("B changed something of Sam's")

    check_foods(tag, A, B, leaks)
    check_pictures(tag, M, A, B, ids["rid"], leaks)
    if js(call("GET", "/health")[1])["signup"] != "invite":
        leaks.append("anyone can sign up")
    check_signup(tag, A, leaks)
    before = a_snapshot()
    fill = {"rid": ids["rid"], "did": ids["did"], "fid": ids["fid"], "gid": ids["gid"], "nid": ids["nid"], "iid": ids["iid"]}
    query = {"/api/diary": f"?start=2026-01-05&end=2026-01-05&profile_id={apid}", "/api/plan": "?start=2026-01-01&end=2026-01-10",
             "/api/prices/item": "?key=" + urllib.parse.quote(M.lower() + " bread"), "/api/foods": "?q=" + M,
             "/api/foods/match": "?item=" + M, "/api/items/photos": "?name=" + M + "%20fig",
             "/api/water": f"?profile_id={apid}&date=2026-01-05", "/api/stores/shared": "?q=" + M, "/api/places": "?q=" + M}
    paths = js(call("GET", "/openapi.json")[1])["paths"]
    for path, ops in sorted(paths.items()):
        if "get" not in ops or not path.startswith("/api/") or path.startswith("/api/auth/"):
            continue
        p = path.replace("{pid}", str(apid if "/profiles/" in path else ids["pid"]))
        for k, v in fill.items():
            p = p.replace("{" + k + "}", str(v))
        if "{" in p:
            continue
        s, body = call("GET", p + query.get(p, ""), tok=B)
        low = body.lower()
        hit = M.lower() in low or ("123.4" in body and "weight" in p) or ("111.1" in body and "profile" in p) \
            or "122.2" in body or ("33.3" in body and "water" in p) or ("hemp" in low and p == "/api/swaps/always")
        if hit:
            i = max(low.find(M.lower()), 0)
            line = f"GET {p} ({s}): ...{body[max(i - 50, 0):i + 50]}..."
            leaks.append(line)

    writes = [("PUT", f"/api/grocery/{ids['gid']}", {"name": "B"}), ("DELETE", f"/api/grocery/{ids['gid']}", None),
              ("POST", f"/api/grocery/{ids['gid']}/to-fridge", {}),
              ("PUT", f"/api/fridge/{ids['fid']}", {"name": "B"}), ("POST", f"/api/fridge/{ids['fid']}/move", {"location": "freezer"}),
              ("POST", "/api/fridge/batch", {"ids": [ids["fid"]], "action": "delete"}), ("DELETE", f"/api/fridge/{ids['fid']}", None),
              ("PUT", f"/api/notes/{ids['nid']}", {"title": "B"}), ("DELETE", f"/api/notes/{ids['nid']}", None),
              ("PUT", f"/api/diary/{ids['did']}", {"text": "B"}), ("DELETE", f"/api/diary/{ids['did']}", None),
              ("PUT", f"/api/plan/{ids['pid']}", {"note": "B"}), ("POST", f"/api/plan/{ids['pid']}/made", {}),
              ("DELETE", f"/api/plan/{ids['pid']}", None),
              ("PUT", f"/api/profiles/{apid}", {"name": "B"}), ("POST", f"/api/profiles/{apid}/weights", {"date": "2026-01-04", "weight_lb": 999}),
              ("PUT", "/api/swaps/always", {"profile_id": apid, "group": "milk", "choice": "oat"}),
              ("DELETE", f"/api/household/invites/{ids['iid']}", None),
              ("PUT", f"/api/recipes/{ids['rid']}", {"title": "B was here"}), ("DELETE", f"/api/recipes/{ids['rid']}", None),
              ("POST", "/api/prices/stores", {"name": M + " Mart", "remove": True}),
              ("POST", "/api/prices/stores", {"old": M + " Mart", "name": M + " Mart", "shared": 1}),
              ("POST", "/api/water", {"profile_id": apid, "date": "2026-01-05", "oz": 8}), ("DELETE", f"/api/water/{ids['wid']}", None)]
    for m, p, b in [("POST", f"/api/recipes/{ids['rid']}/copy", {}), ("POST", f"/api/recipes/{ids['rid']}/shop", {}),
                    ("POST", "/api/plan", {"date": "2026-01-07", "slot": "Lunch", "recipe_id": ids["rid"]}),
                    ("POST", "/api/plan/preview", {"date": "2026-01-07", "slot": "Lunch", "recipe_id": ids["rid"]}),
                    ("GET", f"/api/recipes/{ids['rid']}/swaps", None)]:
        s, r = call(m, p, b, tok=B)
        if s < 400:
            leaks.append(f"{m} {p} on A's private recipe: {s}")
    for m, p, b in writes:
        call(m, p, b, tok=B)
    after = a_snapshot()
    for p in before:
        if before[p] != after[p]:
            leaks.append(f"B changed A's {p}")
    check_planned(M, B, ids["rid"], leaks)
    s, r = call("PUT", f"/api/foods/{ids['foodid']}", {"name": M + " food (edited by B)"}, tok=B)
    if s == 200:
        leaks.append("PUT /api/foods/{fid}: B edited a food A added")

    check_housemate(tag, A, ids["rid"], leaks)

    print("LEAKS:" if leaks else "No household-private data reached the other household.")
    for x in leaks:
        print("  " + x)
    return 1 if leaks else 0


def main():
    global S
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__))
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Use an empty folder.")
    with Scratch(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 8771) as S:
        code = check()
    sys.exit(code)


if __name__ == "__main__":
    main()
