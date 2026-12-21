"""Household isolation check (accounts step 3; run it again in the step 7 security review).

Two new accounts each start a household. A makes a row in every household-private table, tagged with a
random marker; B then calls every GET route the server lists (from /openapi.json) and tries to change or delete
A's rows by id. It prints whatever of A's B could see or change, and exits 1 if anything private leaked.

Recipes are private to their household except the starter library (library=1), so A's recipe must not reach B.
The food catalog is shared on purpose today (any household can edit a catalog food), so it shows as "shared by
design", not as a leak.

Run it against a scratch server only (it makes accounts and households; sign-ups are rate limited, so use a
fresh data folder each time), never the live one on 8770:
    MEALPREP_DATA_DIR=<scratch> API_KEY=x python3 -m uvicorn server.app:app --port 8771
    python3 tools/isolation_check.py http://127.0.0.1:8771
"""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8771").rstrip("/")
SHARED = ("/api/foods", "/api/export")  # by design, see the docstring (export only through the catalog's foods)


def call(method, path, body=None, tok=None):
    h = {"Content-Type": "application/json"}
    if tok:
        h["Authorization"] = "Bearer " + tok
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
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


def account(tag, who):
    s, r = call("POST", "/api/auth/signup", {"email": f"{who}{tag}@example.com", "password": "longpassword1"})
    if s != 200:
        sys.exit(f"sign-up failed ({s}): {r}. Use a fresh data folder (sign-ups are rate limited).")
    tok = js(r)["token"]
    s, r = call("POST", "/api/household", {"name": who.title()}, tok=tok)
    if s != 200:
        sys.exit(f"starting a household failed ({s}): {r}. Use a fresh data folder.")
    return tok, js(r)["profile"]["id"]


def main():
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
    r = make("/api/diary", {"date": "2026-01-05", "slot": "Lunch", "name": M + " sandwich", "kcal": 400})
    ids["did"] = r and r.get("id")
    r = make("/api/plan", {"date": "2026-01-06", "slot": "Dinner", "recipe_id": ids["rid"], "servings": 2, "note": M})
    ids["pid"] = r and r.get("id")
    make(f"/api/profiles/{apid}/weights", {"date": "2026-01-05", "weight_lb": 123.4})
    call("PUT", f"/api/profiles/{apid}", {"goal_weight_lb": 111.1}, tok=A)
    make("/api/prices/stores", {"name": M + " Mart"})
    make("/api/prices/receipt", {"store": M + " Mart", "date": "2026-01-05", "items": [{"name": M + " bread", "price": 3.21}]})
    r = make("/api/household/invites", {})
    ids["iid"] = r and r.get("id")
    r = make("/api/foods", {"name": M + " food", "kcal": 1})
    ids["foodid"] = r and r.get("id")

    def a_snapshot():
        out = {}
        for p in ("/api/grocery", "/api/fridge", "/api/notes", "/api/plan?start=2026-01-01&end=2026-01-10",
                  f"/api/diary?date=2026-01-05&profile_id={apid}", f"/api/profiles/{apid}/weights", "/api/profiles",
                  "/api/prices/stores", "/api/household/invites", f"/api/recipes/{ids['rid']}"):
            out[p] = call("GET", p, tok=A)[1]
        return out

    before = a_snapshot()
    leaks, shared = [], []
    fill = {"rid": ids["rid"], "did": ids["did"], "fid": ids["fid"], "gid": ids["gid"], "nid": ids["nid"], "iid": ids["iid"]}
    query = {"/api/diary": f"?date=2026-01-05&profile_id={apid}", "/api/plan": "?start=2026-01-01&end=2026-01-10",
             "/api/prices/item": "?key=" + urllib.parse.quote(M.lower() + " bread"), "/api/foods": "?q=" + M}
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
        hit = M.lower() in low or ("123.4" in body and "weight" in p) or ("111.1" in body and "profile" in p)
        if hit:
            i = max(low.find(M.lower()), 0)
            line = f"GET {p} ({s}): ...{body[max(i - 50, 0):i + 50]}..."
            (shared if path.startswith(SHARED) else leaks).append(line)

    writes = [("PUT", f"/api/grocery/{ids['gid']}", {"name": "B"}), ("DELETE", f"/api/grocery/{ids['gid']}", None),
              ("POST", f"/api/grocery/{ids['gid']}/to-fridge", {}),
              ("PUT", f"/api/fridge/{ids['fid']}", {"name": "B"}), ("POST", f"/api/fridge/{ids['fid']}/move", {"location": "freezer"}),
              ("POST", "/api/fridge/batch", {"ids": [ids["fid"]], "action": "delete"}), ("DELETE", f"/api/fridge/{ids['fid']}", None),
              ("PUT", f"/api/notes/{ids['nid']}", {"title": "B"}), ("DELETE", f"/api/notes/{ids['nid']}", None),
              ("PUT", f"/api/diary/{ids['did']}", {"name": "B"}), ("DELETE", f"/api/diary/{ids['did']}", None),
              ("PUT", f"/api/plan/{ids['pid']}", {"note": "B"}), ("POST", f"/api/plan/{ids['pid']}/made", {}),
              ("DELETE", f"/api/plan/{ids['pid']}", None),
              ("PUT", f"/api/profiles/{apid}", {"name": "B"}), ("POST", f"/api/profiles/{apid}/weights", {"date": "2026-01-04", "weight_lb": 999}),
              ("DELETE", f"/api/profiles/{apid}", None), ("DELETE", f"/api/household/invites/{ids['iid']}", None),
              ("PUT", f"/api/recipes/{ids['rid']}", {"title": "B was here"}), ("DELETE", f"/api/recipes/{ids['rid']}", None),
              ("POST", "/api/prices/stores", {"name": M + " Mart", "remove": True})]
    for m, p, b in [("POST", f"/api/recipes/{ids['rid']}/copy", {}), ("POST", f"/api/recipes/{ids['rid']}/shop", {}),
                    ("POST", "/api/plan", {"date": "2026-01-07", "slot": "Lunch", "recipe_id": ids["rid"]}),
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
    s, r = call("PUT", f"/api/foods/{ids['foodid']}", {"name": M + " food (edited by B)"}, tok=B)
    if s == 200:
        shared.append("PUT /api/foods/{fid}: B edited a catalog food A added")

    print("Shared by design:" if shared else "Nothing shared.")
    for x in shared:
        print("  " + x)
    print("LEAKS:" if leaks else "No household-private data reached the other household.")
    for x in leaks:
        print("  " + x)
    sys.exit(1 if leaks else 0)


if __name__ == "__main__":
    main()
