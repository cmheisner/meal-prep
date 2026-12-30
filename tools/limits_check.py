"""What one request may do to everybody else: how long it may keep the server busy, and what it may leave behind.

    venv\\Scripts\\python.exe tools\\limits_check.py <empty scratch folder> [port, default 8776]

Other sites that answer slowly or point home, pages and texts made to be slow to read, numbers and days that aren't any, an
Undo with made-up numbers, a meal that repeats since long ago, many wrong tries at once. It starts its own server
(tools/scratch_server.py) and plays the other sites itself; nothing goes out. (A slow Google: tools/plus_check.py.)
"""
import json
import multiprocessing
import socket
import sys
import threading
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scratch_server import OWNER, PASSWORD, Scratch, report  # noqa: E402

problems: list[str] = []
TODAY = date.today().isoformat()


def same(what, got, want):
    if got != want:
        problems.append(f"{what}: {got!r}, not {want!r}")


def true(what, ok, more=""):
    if not ok:
        problems.append(f"{what} {more}")


# ---------------------------------------------------------------- other sites

def site(first: bytes, drop: bytes = b"", every: float = .1) -> int:
    """A site on this PC that sends `first`, then one more drop now and then for as long as somebody listens. Its port."""
    srv = socket.create_server(("127.0.0.1", 0))

    def one(c):
        try:
            c.recv(4000)
            c.sendall(first)
            while drop:
                time.sleep(every)
                c.sendall(drop)
        except OSError:
            pass
        finally:
            c.close()

    def serve():
        while True:
            threading.Thread(target=one, args=(srv.accept()[0],), daemon=True).start()
    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1]


def other_sites():
    print("A recipe link: slow sites, and sites that are really this PC", flush=True)
    from server import images, online_foods, recipe_import as ri

    def ask(f, *a, **k):
        t = time.monotonic()
        try:
            r = f(*a, **k)
        except Exception as e:  # noqa: BLE001
            r = e
        return r, time.monotonic() - t

    head = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"
    real, names = socket.getaddrinfo, {}
    asked: list[str] = []

    def look_up(host, *a, **k):
        if host not in names:
            return real(host, *a, **k)
        asked.append(host)
        return real(names[host][min(asked.count(host), len(names[host])) - 1], *a, **k)
    was = ri._addresses
    socket.getaddrinfo = look_up
    try:
        ri._addresses = lambda host, port: ["127.0.0.1"]  # these are allowed here, to be able to ask them
        same("a page", ask(ri.fetch, f"http://127.0.0.1:{site(head + b'Content-Length: 5' + bytes([13, 10, 13, 10]) + b'hello')}/")[0], (b"hello", "text/html", ""))
        for what, first, drop in (("a page that never ends", head + b"\r\n", b"a"), ("headers that never end", head + b"X: ", b"a")):
            r, t = ask(ri.fetch, f"http://127.0.0.1:{site(first, drop)}/", seconds=1)
            true(f"{what}: given up in time, and not taken for a page", isinstance(r, ri.ImportError_) and t < 3, f"{t:.1f} s, {r!r:.80}")
        ri._addresses = was
        port = site(head + b"\r\nSECRET")
        names.update({"home.test": ["127.0.0.1"], "turns.test": ["93.184.215.14", "127.0.0.1"], "router.test": ["192.168.1.1"], "six.test": ["::1"]})
        for host in ("home.test", "router.test", "six.test", "127.0.0.1", "[::1]"):
            r, t = ask(ri.fetch, f"http://{host}:{port}/", timeout=1, seconds=2)
            true(f"{host} is refused", isinstance(r, ri.ImportError_) and "home network" in str(r), repr(r)[:90])
        # a name that is a public address when it is checked, and this PC when it is asked again
        connect, went = socket.create_connection, []
        socket.create_connection = lambda a, *x, **k: went.append(a[0]) or (_ for _ in ()).throw(OSError("not in a check"))
        try:
            ask(ri.fetch, f"http://turns.test:{port}/", timeout=1, seconds=2)
        finally:
            socket.create_connection = connect
        same("it connects to the address that was checked, and looks it up once", (went, asked.count("turns.test")), (["93.184.215.14"], 1))
        hop = site(f"HTTP/1.1 302 Found\r\nLocation: http://home.test:{port}/\r\nContent-Length: 0\r\n\r\n".encode())
        ri._addresses = lambda host, p: ["127.0.0.1"] if p == hop else was(host, p)
        r, t = ask(ri.fetch, f"http://start.test:{hop}/", timeout=2, seconds=4)
        true("a redirect to this PC is refused", isinstance(r, ri.ImportError_) and "home network" in str(r), repr(r)[:90])
        for url in ("file:///etc/passwd", "ftp://example.com/x", "http://", "http://[", "http://example.com:99999/"):
            true(f"{url} is refused", isinstance(ask(ri.fetch, url)[0], ri.ImportError_))
    finally:
        socket.getaddrinfo, ri._addresses = real, was
    drip = f"http://127.0.0.1:{site(head + bytes([13, 10]), b'a')}/"
    limit = images.Deadline, online_foods.Deadline
    try:
        images.Deadline = online_foods.Deadline = lambda seconds: limit[0](1)
        for what, f, a in (("a food search", online_foods._get_json, (drip, {})), ("a picture search", images._get, (drip,))):
            r, t = ask(f, *a)
            true(f"{what} is over in time", isinstance(r, TimeoutError) and t < 3, f"{t:.1f} s, {r!r:.80}")
    finally:
        images.Deadline, online_foods.Deadline = limit


# ---------------------------------------------------------------- pages and texts made to be slow

LD = '<script type="application/ld+json">'
SLOW = {"tags that never end": "'<script ' * 100000", "scripts that never end": f"'{LD}' * 50000", "meta tags": "'<meta ' * 150000", "names": "'<meta name=\"description\"' * 40000",
        "itemprops": "'<p itemprop=\"recipeIngredient\">' * 40000", "many tags": "'<p ' * 300000", "brackets in a name": f"'{LD}' + json.dumps({{'@type': 'Recipe', 'name': '<' * 300000, 'recipeIngredient': ['a']}}) + '</script>'",
        "deep": f"'{LD}' + '[' * 200000 + '</script>'"}
ROWS = ["sugar", "butter", "eggs", "white rice", "chicken breast", "heavy cream", "spaghetti", "bread", "bacon", "tortillas", "mayonnaise", "cheddar", "milk"]


def read_page(text: str):
    from server import recipe_import as ri
    try:
        ri.parse(eval(text), "https://example.com/")  # noqa: S307: from SLOW above
    except (ri.ImportError_, RecursionError):
        pass


def look_at_steps(text: str):
    from server import swaps
    swaps.offers({"title": "Soup", "ingredients": [{"item": i, "qty": "1 cup"} for i in ROWS], "steps": [{"text": text}]})


def in_time(what: str, f, arg: str, seconds: float = 12):
    """In a process of its own: a pattern that is busy can't be stopped any other way."""
    p = multiprocessing.get_context("spawn").Process(target=f, args=(arg,), daemon=True)
    p.start()
    return what, p, time.monotonic() + seconds


def slow_texts():
    print("Pages and steps made to be slow to read", flush=True)
    todo = [in_time(k, read_page, v) for k, v in SLOW.items()] + \
           [in_time(f"steps: {w}", look_at_steps, w * 15000) for w in ("beat sugar ", "rice ", "whip cream ", "cut chicken ", "bake pasta ")]
    for what, p, end in todo:
        p.join(max(0, end - time.monotonic()))
        true(f"{what}: read in a moment", p.exitcode == 0, "(still busy, or failed)")
        if p.is_alive():
            p.kill()

    from server import recipe_import as ri
    page = f"""<html><head><meta property="og:title" content="Tea > coffee"><meta content='https://x.example/a.jpg' property='og:image'>
      <script>if (a < b) c()</script></head><body>1 < 2 <ul><li class="x" itemprop="recipeIngredient"> <b>1 cup</b> tea </li>
      <li itemprop='recipeIngredient'>2 cups water</li></ul><div itemprop="recipeInstructions">Boil.<br>Pour.</div></body></html>"""
    r = ri.parse(page, "https://www.example.com/tea")
    same("an older page is still read", (r["title"], r["image"], r["ingredients"], [s["text"] for s in r["steps"]]),
         ("Tea > coffee", "https://x.example/a.jpg", ["1 cup tea", "2 cups water"], ["Boil.\nPour."]))
    r = ri.parse(f"<SCRIPT class='y' TYPE='application/ld+json'>{json.dumps({'@graph': [{'@type': 'Recipe', 'name': 'Tea <i>hot</i>', 'recipeIngredient': ['1 cup tea']}]})}</SCRIPT>", "https://x.example/")
    same("and a newer one", (r["title"], r["ingredients"]), ("Tea hot", ["1 cup tea"]))


# ---------------------------------------------------------------- the server

def many(n: int, f) -> dict:
    """f(0) ... f(n-1) at the same time: how often each status."""
    out, start = [None] * n, threading.Barrier(n)

    def go(i):
        start.wait()
        out[i] = f(i)[0]
    ts = [threading.Thread(target=go, args=(i,)) for i in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return {k: out.count(k) for k in set(out)}


def odd_values(s, a, mate, kid):
    print("Numbers, days and texts that aren't any", flush=True)
    rid = s.ok("POST", "/api/recipes", {"title": "Oats", "servings": 1, "ingredients": [{"item": "oats", "qty": "1", "unit": "cup"}]}, a)["id"]
    me = s.ok("GET", "/api/auth/me", tok=a)["profile"]["id"]
    plan = s.ok("POST", "/api/plan", {"recipe_id": rid, "date": TODAY, "servings": 1}, a)["id"]
    pages = ["/api/profiles", f"/api/diary?profile_id={me}&start={TODAY}", f"/api/plan?start={TODAY}&end={TODAY}", "/api/fridge", "/api/grocery", "/api/recipes", f"/api/recipes/{rid}",
             "/api/foods?q=oats", "/api/prices", "/api/notes", "/api/export", "/api/ideas?limit=-1"]
    day = f'"date":"{TODAY}","slot":"Lunch","text":"x"'
    tries = [("POST", "/api/diary", f'{{{day},"kcal":{x}}}') for x in ("1e999", '"1e999"', "NaN", '"abc"')] + \
            [("PUT", f"/api/plan/{plan}", f'{{"{k}":{v}}}') for k, v in (("servings", "1e999"), ("servings", '"abc"'), ("date", '"<b>x"'), ("date", '"2026-13-45"'))] + \
            [("PUT", f"/api/recipes/{rid}", f'{{"{k}":{v}}}') for k, v in (("kcal_per_serving", "1e999"), ("servings", '"1e999"'), ("servings", '"abc"'), ("prep_min", '"<b>"'))] + \
            [("POST", "/api/foods/label", '{"name":"oats bar","serving_g":30,"kcal":1e999}'),
             ("POST", "/api/diary", f'{{"date":"{TODAY}<b>","slot":"Lunch","text":"x","kcal":5}}'), ("POST", "/api/diary", f'{{{day},"recipe_id":{2 ** 70}}}'),
             ("POST", "/api/fridge", '{"name":"rice","location":"pantry","expires_at":"<b>"}'),
             ("POST", "/api/fridge/batch", '{"action":"restore","rows":[{"name":"rice","location":"freezer","frozen_at":"<b>"}]}')]
    for m, p, text in tries:
        got = s.call(m, p, tok=a, data=text.encode())
        broken = [g for g in pages if s.call("GET", g, tok=a)[0] != 200]
        true(f"{m} {p} {text}: refused, and every page still opens", got[0] == 400 and not broken, f"{got[0]} {broken}")
    mods = {"add": [{"item": "tea", "food_id": "9" * 30}], "swap": {"oats": {"item": "rye", "fridge_id": "\u00b2"}}}
    same("changes that point at a food with an impossible number", s.call("PUT", f"/api/plan/{plan}", {"mods": mods}, a)[0], 200)
    for text in ('{"store":"Zz","items":[{"name":"oats","paid":"1e999","qty":1}]}', '{"store":"Zz","items":[{"name":"oats","paid":2,"qty":"1e999"}]}'):
        s.call("POST", "/api/prices/receipt", tok=a, data=text.encode())
    for i in range(2):  # the second one is added to the first
        for name, qty in (("flour", "1/0 cup"), ("beans", "9" * 400 + " cups")):
            same(f"{qty[:12]} of {name} on the list", s.call("POST", "/api/grocery", {"name": name, "qty": qty}, a)[0], 200)
    same("every page after that", [g for g in pages if s.call("GET", g, tok=a)[0] != 200], [])
    with s.db() as con:  # as it could be stored before
        con.execute("UPDATE plan SET servings=9e999 WHERE id=?", (plan,))
        con.execute("UPDATE profiles SET height_in=0, weight_lb=150, target_mode='own' WHERE id=?", (kid,))
    con.close()
    same("one that is there already goes out as none", [p["servings"] for p in s.ok("GET", pages[2], tok=a) if p["id"] == plan], [None])
    same("somebody of no height doesn't close the people's page", [s.call("GET", "/api/profiles", tok=t)[0] for t in (a, mate)], [200, 200])

    long = "(" * 100_000
    for m, p, b in (("POST", "/api/grocery", {"name": "x", "qty": long}), ("POST", "/api/fridge", {"name": long, "location": "fridge"}), ("PUT", f"/api/recipes/{rid}", {"ingredients": [{"item": "x", "prep": long}]}),
                    ("PUT", f"/api/recipes/{rid}/usual", {"mods": {"swap": {long: {"item": "x"}}}}), ("PUT", f"/api/recipes/{rid}/usual", {"mods": {"skip": [long[:9000]]}}),
                    ("POST", "/api/recipes/import", {"url": long[:40000]}), ("POST", "/api/items/lookup", {"names": [long[:9000]]}), ("GET", "/api/foods?q=" + long[:50000], None)):
        t = time.monotonic()
        got = s.call(m, p, b, a)[0]
        true(f"{m} {p[:30]} with a text of {len(long):,} characters: refused at once", got == 400 and time.monotonic() - t < 3, f"{got}, {time.monotonic() - t:.1f} s")
    for kind in ("application/JSON", "Application/x+Json", "text/plain", ""):
        t = time.monotonic()
        got = s.call("POST", "/api/grocery", tok=a, data=json.dumps({"name": "x", "qty": long}).encode(), ctype=kind)[0]
        true(f"the same sent as {kind or 'nothing in particular'}: refused at once", got in (400, 422) and time.monotonic() - t < 3, f"{got}, {time.monotonic() - t:.1f} s")
    for field, value in (("item", long), ("item", "1 (" * 20000), ("caption", long)):
        t, got = time.monotonic(), 200
        try:
            s.upload(a, kind="food", **{"item": "zz", field: value})
        except AssertionError as e:
            got = str(e)
        except OSError as e:
            got = type(e).__name__
        true(f"a picture whose {field} is a text of {len(value):,} characters: refused at once", "-> 400" in str(got) and time.monotonic() - t < 3, f"{str(got)[:80]}, {time.monotonic() - t:.1f} s")
    half = '"\\ud800"'
    for m, p, text, tok in (("POST", "/api/grocery", f'{{"name":{half}}}', a), ("PUT", f"/api/plan/{plan}", f'{{"mods":{{"add":[{{"item":{half}}}]}}}}', a), ("POST", "/api/auth/login", f'{{"email":{half},"password":"x"}}', None),
                            ("POST", "/api/auth/forgot", f'{{"email":{half}}}', None), ("POST", "/api/auth/verify", f'{{"code":{half}}}', a)):
        same(f"{m} {p[:20]} with half a character", s.call(m, p, tok=tok, data=text.encode())[0], 400)
    s.call("PUT", f"/api/plan/{plan}", {"mods": f'{{"add":[{{"item":{half},"qty":"1"}}]}}'}, a)  # inside a text, where it looks harmless
    s.call("PUT", f"/api/recipes/{rid}/usual", {"mods": f'{{"add":[{{"item":{half},"qty":"1"}}]}}'}, a)
    same("pages that don't open after half a character", [g for g in pages if s.call("GET", g, tok=a)[0] != 200], [])
    t = time.monotonic()
    s.ok("PUT", f"/api/recipes/{rid}/usual", {"mods": json.dumps({"skip": ["1 (" * 15000]})}, a)
    true("changes sent as one text are looked at in a moment", time.monotonic() - t < 3, f"{time.monotonic() - t:.1f} s")
    body = "Long and fine. " * 2000
    nid = s.ok("POST", "/api/notes", {"title": "n", "body": body}, a)["id"]
    same("a long note is kept whole", next(n["body"] for n in s.ok("GET", "/api/notes", tok=a) if n["id"] == nid), body)
    s.ok("PUT", f"/api/recipes/{rid}", {"reheat": body, "notes": body, "steps": [{"text": body}]}, a)
    r = s.ok("GET", f"/api/recipes/{rid}", tok=a)
    true("so are a long step, tip and way to reheat", all(len(x) >= len(body.strip()) for x in (r["reheat"], r["notes"], r["steps"][0]["text"])), str([len(x or "") for x in (r["reheat"], r["notes"], r["steps"][0]["text"])]))


def undo_and_repeat(s, a, other):
    print("Undo with made-up numbers, and a meal that repeats since long ago", flush=True)
    top = lambda: (lambda c: ([c.execute(f"SELECT COALESCE(MAX(id), 0) FROM {t}").fetchone()[0] for t in ("fridge", "plan_use")], c.close())[0])(s.db())
    milk = s.ok("POST", "/api/fridge", {"name": "zz milk", "location": "fridge"}, a)["id"]
    gone = s.ok("POST", "/api/fridge/batch", {"action": "delete", "ids": [milk]}, a)["before"]
    s.ok("POST", "/api/fridge/batch", {"action": "restore", "rows": gone}, a)
    same("a real Undo gives the row its number back", [f["id"] for f in s.ok("GET", "/api/fridge", tok=a) if f["name"] == "zz milk"], [milk])
    rid = s.ok("POST", "/api/recipes", {"title": "Porridge", "servings": 1, "ingredients": [{"item": "oats", "qty": "1", "unit": "cup"}]}, a)["id"]
    pid = s.ok("POST", "/api/plan", {"recipe_id": rid, "date": TODAY, "servings": 1}, a)["id"]
    for n in (2 ** 63 - 1, 2 ** 53, -5, "x"):
        s.call("POST", "/api/fridge/batch", {"action": "restore", "rows": [{"id": n, "name": "zz odd", "location": "fridge"}], "uses": [{"id": n, "plan_id": pid, "fridge_id": milk, "qty": "1"}]}, a)
        s.call("POST", "/api/made/undo", {"undo": {"fridge": [{"id": n, "name": "zz odd", "location": "fridge"}]}}, a)
    theirs = s.ok("POST", "/api/fridge", {"name": "zz tea", "location": "pantry"}, other)["id"]
    true("the next number in another household's kitchen is an ordinary one", theirs < 100_000 and max(top()) < 100_000, f"{theirs} {top()}")

    rows = lambda: (lambda c: (c.execute("SELECT COUNT(*) FROM plan").fetchone()[0], c.close())[0])(s.db())
    before = rows()
    for start in ("0001-01-01", (date.today() - timedelta(days=9000)).isoformat(), "9999-12-31", "soon"):
        same(f"every day since {start}", s.call("POST", "/api/plan", {"recipe_id": rid, "date": start, "servings": 1, "repeat": "daily"}, a)[0], 400)
    same("nothing was planned", rows(), before)
    same("every day from today", s.call("POST", "/api/plan", {"recipe_id": rid, "date": TODAY, "servings": 1, "repeat": "daily"}, a)[0], 200)


def tries(s, a):
    print("Many wrong tries at once", flush=True)
    s.owner()
    clear = lambda: (lambda c: (c.execute("DELETE FROM rate_limits"), c.commit(), c.close()))(s.db())
    clear()
    login = lambda pw, **h: s.call("POST", "/api/auth/login", {"email": "ann@example.com", "password": pw}, headers=h)
    same("passwords", many(20, lambda i: login(f"wrong {i}")), {401: 5, 429: 15})
    clear()
    same("PINs", many(20, lambda i: s.call("POST", "/api/scan/devices", {"pin": f"9{i}"}, a)), {401: 5, 429: 15})
    clear()
    same("the right one isn't counted", [login(PASSWORD)[0] for _ in range(8)], [200] * 8)
    same("... also not for the address", (lambda c: (c.execute("SELECT COUNT(*) FROM rate_limits WHERE key LIKE 'login-%'").fetchone()[0], c.close())[0])(s.db()), 0)
    for what, addresses, keys in (("one IPv6 connection counts as one", ["2001:db8:1:2::1", "2001:db8:1:2:ffff::2"], ["login-ip:2001:db8:1:2::/64"]),
                                  ("another one apart", ["2001:db8:1:3::1"], ["login-ip:2001:db8:1:3::/64"]),
                                  ("IPv4", ["203.0.113.9", "::ffff:203.0.113.9"], ["login-ip:203.0.113.9"])):
        clear()
        for x in addresses:
            login("wrong", **{"CF-Connecting-IP": x, "X-Forwarded-For": f"198.51.100.1, {x}"})
        c = s.db()
        same(what, [r[0] for r in c.execute("SELECT DISTINCT key FROM rate_limits WHERE key LIKE 'login-ip:%'")], keys)
        c.close()
    clear()


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__)).resolve()
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Give an empty scratch folder.")
    other_sites()
    slow_texts()
    with Scratch(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 8776) as s:
        ann, bob = s.household("ann@example.com", "Ann"), s.household("bob@example.com", "Bob")
        mate = s.join(ann, "amy@example.com", "Amy")
        kid = s.ok("POST", "/api/profiles", {"name": "Kid"}, ann)["id"]
        odd_values(s, ann, mate, kid)
        undo_and_repeat(s, ann, bob)
        tries(s, ann)
    return report(problems, "All good: no request keeps the others waiting, and none leaves something behind that breaks a page.")


if __name__ == "__main__":
    sys.exit(main())
