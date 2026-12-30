"""Barcodes: the number, the household's own foods first, Open Food Facts (a stand-in here, never the real one), and what is
saved.

    venv\\Scripts\\python.exe tools\\barcode_check.py <empty scratch folder> [port, default 8779]
    venv\\Scripts\\python.exe tools\\barcode_check.py --serve <port>      only the stand-in, for trying the app by hand (OFF_BASE)

It starts its own server (tools/scratch_server.py) on made-up data: the owner's household (Olive), one that shares recipes
with it (Ann, with Ben), and another (Zoe).
"""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scratch_server import OWNER, Scratch, report  # noqa: E402

problems: list[str] = []


def same(what, got, want):
    if got != want:
        problems.append(f"{what}: {str(got)[:500]} instead of {str(want)[:500]}")


def product(**more):
    n = {"energy-kcal_100g": 450, "proteins_100g": 9, "carbohydrates_100g": 60, "sugars_100g": 5, "fat_100g": 19,
         "saturated-fat_100g": 2, "sodium_100g": 0.6}
    n.update({k: v for k, v in more.pop("n", {}).items()})
    return {"product_name": "Zz crackers", "brands": "Zzbrand, Other", "quantity": "250 g", "serving_size": "5 crackers (30 g)",
            "serving_quantity": "30", "serving_quantity_unit": "g", "nutriments": {k: v for k, v in n.items() if v is not None}, **more}


HTML = '<img src=x onerror="window.pwned=1">'
PRODUCTS = {
    "4006381333931": product(),
    "0049000006346": product(product_name="Zz cola", brands="Zz", quantity="355 ml", serving_size="355 ml", serving_quantity=355, serving_quantity_unit="ml",
                             n={"energy-kcal_100g": 42, "proteins_100g": 0, "carbohydrates_100g": 10.6, "sugars_100g": 10.6, "added-sugars_100g": 10.9,
                                "fat_100g": 0, "saturated-fat_100g": 0, "sodium_100g": 12.676}),
    "96385074": product(product_name="Zz mints", serving_size="", serving_quantity=None),
    "4000000000006": product(product_name="Zz bare", nutriments={}),
    "4000000000013": product(product_name="Zz list", nutriments=[], brands=None, serving_size=7, quantity=None),
    "4000000000020": product(product_name="Zz wrong", n={"energy-kcal_100g": 1880, "proteins_100g": 140, "sugars_100g": 90, "saturated-fat_100g": 40, "fat_100g": -3}),
    "4000000000037": product(product_name="Zz kj", n={"energy-kcal_100g": None, "energy_100g": 1883}),
    "4000000000044": product(product_name="Zz kj as kcal", n={"energy-kcal_100g": 850, "proteins_100g": 5, "carbohydrates_100g": 40, "fat_100g": 1, "saturated-fat_100g": 0.2}),
    "4000000000051": product(product_name="Zz zero", n={"energy-kcal_100g": 0}),
    "4000000000068": product(product_name=HTML, brands=HTML, serving_size=HTML, quantity=HTML),
    "4000000000075": product(product_name="", brands=""),
    "4000000000082": product(product_name="Zz huge", n={"energy-kcal_100g": float("inf"), "proteins_100g": float("nan")}),
    "4000000000099": product(product_name="Zz rum", serving_quantity=1, serving_size="1", n={"energy-kcal_100g": 231, "proteins_100g": 0, "carbohydrates_100g": 0,
                             "sugars_100g": 0, "fat_100g": 0, "saturated-fat_100g": 0, "sodium_100g": 0}),
}


class Off:
    """Stands in for Open Food Facts. mode: how it goes wrong ('' = it doesn't)."""

    def __init__(self, port=0):
        self.asked, self.agents, self.mode = [], [], ""
        me = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                code = self.path.split("?")[0].rsplit("/", 1)[-1]
                me.asked.append(code)
                me.agents.append({k.lower(): v for k, v in self.headers.items()})
                if me.mode == "slow":
                    self.send_response(200)
                    self.end_headers()
                    try:
                        for _ in range(60):
                            self.wfile.write(b" ")
                            time.sleep(0.5)
                    except OSError:
                        pass
                    return
                p = PRODUCTS.get(code)
                if me.mode in ("junk", "list", "big"):
                    p = {}  # an answer that says it is fine
                status, body = (200, {"status": 1, "code": code, "product": p}) if p is not None else (404, {"status": 0, "status_verbose": "product not found"})
                raw = json.dumps(body).encode()
                if me.mode == "busy":
                    status, raw = 429, b"slow down"
                elif me.mode == "junk":
                    raw = b"<html>maintenance</html>"
                elif me.mode == "list":
                    raw = b"[1]"
                elif me.mode == "big":
                    raw = b'{"status": 1, "product": {"product_name": "' + b"x" * 3_000_000 + b'"}}'
                elif me.mode == "away":
                    status = 302
                self.send_response(status)
                if me.mode == "away":
                    self.send_header("Location", f"http://127.0.0.1:{me.port}/elsewhere/4006381333931")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                try:
                    self.wfile.write(raw)
                except OSError:
                    pass

        self.http = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.port, self.base = self.http.server_address[1], f"http://127.0.0.1:{self.http.server_address[1]}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


def numbers():
    print("The number")
    from server import barcodes
    for code, kind, want in (
            ("4006381333931", "", "4006381333931"), ("4006381333932", "", None), ("0 49000 00634-6", "", "0049000006346"),
            ("049000006346", "upc_a", "0049000006346"), ("0049000006346", "ean_13", "0049000006346"),
            ("04963406", "upc_e", "0049000006346"), ("04963406", "", "0049000006346"), ("04963407", "", None),
            ("96385074", "ean_8", "0000096385074"), ("96385074", "", "0000096385074"), ("0000096385074", "", "0000096385074"),
            ("96385074", "upc_e", None), ("00000000", "", None), ("0" * 13, "", None), ("", "", None), (None, "", None),
            ("400638133393", "", None), ("40063813339311", "", None), ("٤٠٠٦٣٨١٣٣٣٩٣١", "", None), ("4006381333931' OR 1", "", None)):
        same(f"number({code!r}, {kind!r})", barcodes.number(code, kind), want)


def run(s, off):
    ann = s.household("ann@example.com", "Ann")
    ben = s.join(ann, "ben@example.com", "Ben")
    zoe = s.household("zoe@example.com", "Zoe")
    with s.db() as con:  # Ann's shares recipes with the owner's
        con.execute("UPDATE households SET share_recipes=1 WHERE id=(SELECT household_id FROM profiles WHERE name='Ann')")
    con.close()
    look = lambda code, tok, kind="": s.ok("GET", f"/api/foods/barcode?code={code}&kind={kind}", tok=tok)
    foods = lambda: s.db().execute("SELECT COUNT(*) FROM foods").fetchone()[0]

    print("Found online")
    before = foods()
    r = look("4006381333931", ann)
    f = r["food"]
    same("where from", (r["from"], r["down"], r["code"]), ("off", False, "4006381333931"))
    same("name, brand and serving", (f["name"], f["brand"], f["serving_label"], f["serving_g"], f["package"]), ("Zzbrand Zz crackers", "Zzbrand", "5 crackers", 30, "250 g"))
    same("per serving", [f[k] for k in ("kcal", "protein_g", "carbs_g", "fat_g", "sodium_mg", "fiber_g", "potassium_mg")], [135, 2.7, 18, 5.7, 180, None, None])
    same("nothing is saved by looking", foods(), before)
    look("4006381333931", zoe)
    same("asked once, then remembered", off.asked, ["4006381333931"])
    a = off.agents[0]
    same("who asks", (a["user-agent"], sorted(set(a) - {"accept-encoding", "host", "connection", "user-agent"})), ("MealPrepHomeApp/1.0 (personal recipe app; food lookup)", []))
    same("nobody signed in", s.call("GET", "/api/foods/barcode?code=4006381333931")[0], 401)

    print("Every way of writing one number")
    off.asked.clear()
    got = [look(c, ann, k)["code"] for c, k in (("049000006346", ""), ("0049000006346", "ean_13"), ("04963406", "upc_e"), ("04963406", ""))]
    same("one product, asked once", (set(got), len(off.asked)), ({"0049000006346"}, 1))
    f = look("049000006346", ann)["food"]
    same("a drink says ml", (f["serving_label"], json.loads(f["portions"])[0]), ("355 ml", {"label": "355 ml", "g": 355}))
    same("sodium typed in the wrong unit is left out", (f["sodium_mg"], f["odd"]), (None, ["sodium_mg"]))
    same("rounded added sugars are no more than the sugars", f["added_sugar_g"], f["sugar_g"])
    same("a short EAN-8 is asked as 8 digits", (look("96385074", ann)["food"]["name"], off.asked[-1]), ("Zzbrand Zz mints", "96385074"))
    for bad in ("4006381333932", "123", "", "abc", "40063813339311"):
        same(f"not a barcode: {bad!r}", s.call("GET", f"/api/foods/barcode?code={bad}", tok=ann)[0], 400)

    print("Missing or impossible numbers")
    s.db_run("DELETE FROM rate_limits")
    main4 = ("kcal", "protein_g", "carbs_g", "fat_g")
    for code, want, odd in (("4000000000006", [None] * 4, []), ("4000000000013", [None] * 4, []),
                            ("4000000000020", [None, None, 18, None], {"kcal", "protein_g", "sugar_g"}), ("4000000000037", [135, 2.7, 18, 5.7], []),
                            ("4000000000044", [None, 1.5, 12, .3], ["kcal"]), ("4000000000051", [None, 2.7, 18, 5.7], ["kcal"]),
                            ("4000000000082", [None, None, 18, 5.7], ["kcal"]), ("4000000000099", [231, 0, 0, 0], [])):
        f = look(code, ann)["food"]
        same(f"{code}: the numbers", [f[k] for k in main4], want)
        same(f"{code}: what is said to be wrong", set(f["odd"]), set(odd))
    same("a product without a name isn't one", look("4000000000075", ann)["from"], "")
    f = look("4000000000068", ann)["food"]
    same("text from outside is only text, and short", (HTML in f["name"], len(f["name"]) <= 120, len(f["brand"]) <= 60), (True, True, True))

    print("Saving")
    s.db_run("DELETE FROM rate_limits")
    crackers = look("4006381333931", ann)["food"]
    body = lambda f, code, **more: {**{k: f[k] for k in ("name", "brand", "serving_g", *main4, "sodium_mg")}, "serving": f["serving_label"], "barcode": code, "online": True, "origin": "off", **more}
    r = s.ok("POST", "/api/foods/label", body(crackers, "4006381333931", kcal=140), ann)
    off.asked.clear()
    for who, tok in (("the one who saved it", ann), ("someone in the same household", ben)):
        x = look("4006381333931", tok)
        same(f"{who} finds it as corrected", (x["from"], x["food"]["id"], x["food"]["kcal"], x["food"]["serving_label"], x["food"]["brand"]), ("yours", r["id"], 140, "5 crackers", "Zzbrand"))
    same("without asking anyone", off.asked, [])
    for who, tok in (("another household", zoe), ("the owner, who shares recipes with them", OWNER)):
        x = look("4006381333931", tok)
        same(f"{who} gets the online one", (x["from"], x["food"]["kcal"], x["food"].get("id")), ("off", 135, None))
        same(f"{who} doesn't find it in the food search", [y["name"] for y in s.ok("GET", "/api/foods?q=zz+crackers", tok=tok)], [])
    n = foods()
    again = s.ok("POST", "/api/foods/label", body(crackers, "4006381333931", kcal=141, name="Zz thin crackers"), ben)
    same("saved again: the same row, with its new name", (again["id"], again["updated"], again["food"]["name"], again["food"]["kcal"], foods()), (r["id"], True, "Zz thin crackers", 141, n))
    same("a wrong number isn't saved", (s.call("POST", "/api/foods/label", body(crackers, "4006381333932"), ann)[0], foods()), (400, n))

    print("By hand, with the number kept")
    same("nobody has it", [look("4012345678901", t)["from"] for t in (ann, zoe)], ["", ""])
    r = s.ok("POST", "/api/foods/label", {"name": "Zz jam", "barcode": "4012345678901", "typed": True, "kcal": None}, ann)
    x = look("4012345678901", ann)
    same("the next scan finds it, and what isn't known isn't 0", (x["from"], x["food"]["id"], [x["food"][k] for k in main4], x["food"]["per100"]), ("yours", r["id"], [None] * 4, ""))
    same("not for another household", look("4012345678901", zoe)["from"], "")
    two = [s.ok("POST", "/api/foods/label", {"name": "Zz jam", "barcode": c, "typed": True, "kcal": k}, ann)["id"] for c, k in (("4012345678901", 50), ("049000006346", 60))]
    same("two products of one name are two foods", (two[0] == r["id"], two[0] != two[1], look("4012345678901", ann)["food"]["kcal"], look("04963406", ann, "upc_e")["food"]["kcal"]), (True, True, 50, 60))
    r = s.ok("POST", "/api/foods/label", {"name": "Zz jam", "typed": True, "kcal": 70}, ann)
    same("one typed without a number leaves it alone", (r["updated"], look("4012345678901", ann)["food"]["kcal"]), (False, 50))
    r = s.ok("POST", "/api/foods/label", {"name": "Zz owner's", "barcode": "4000000000105", "typed": True, "kcal": 5, "shared": True}, OWNER)
    same("the owner's is their household's too, never everyone's", (s.one("SELECT household_id FROM foods WHERE id=?", r["id"]), look("4000000000105", zoe)["from"]), (1, ""))
    same("no recipe is ever weighed with one", [y["name"] for y in s.ok("GET", "/api/foods/match?item=Zz+jam", tok=ann)["foods"] if y["name"].startswith("Zz")], [])
    s.ok("PUT", f"/api/foods/{two[0]}", {"name": "Zz plum jam", "serving": "1 tbsp", "serving_g": 20, "kcal": 48}, ann)
    x = look("4012345678901", ann)["food"]
    same("changed with Edit food, it still has its number", (x["name"], x["kcal"], x["serving_label"]), ("Zz plum jam", 48, "1 tbsp"))
    same("deleted: not found again", (s.db_run("DELETE FROM foods WHERE id=?", two[0]), look("4012345678901", ann)["from"])[1], "")

    print("Open Food Facts not answering")
    new = iter(["4000000000112", "4000000000129", "4000000000136", "4000000000143", "4000000000150"])
    for off.mode in ("busy", "junk", "list", "big", "away"):
        code, t = next(new), time.time()
        r = look(code, zoe)
        same(f"{off.mode}: said so", (r["from"], r["food"], r["down"]), ("", None, True))
        n = len(off.asked)
        look(code, zoe)
        same(f"{off.mode}: not remembered as an answer", len(off.asked), n + 1)
    s.db_run("DELETE FROM rate_limits")
    off.mode, t = "slow", time.time()
    same("slow: given up", (look("4000000000167", zoe)["down"], time.time() - t < 15), (True, True))
    off.mode = ""
    same("back again: a plain not found", (look("4000000000167", zoe)["down"], look("4000000000167", zoe)["from"]), (False, ""))

    print("Limits")
    s.db_run("DELETE FROM rate_limits")
    off.asked.clear()
    from server import barcodes
    codes = [d + barcodes._check_digit(d) for d in (f"50000000{i:04d}" for i in range(17))]
    got = [look(c, OWNER)["down"] for c in codes]
    same("at most 14 a minute go out, for everyone together", (len(off.asked), got), (14, [False] * 14 + [True] * 3))
    same("what is known is still answered", look(codes[0], zoe)["down"], False)
    s.db_run("INSERT INTO rate_limits(key, at) SELECT 'barcode-hh:' || (SELECT household_id FROM profiles WHERE name='Zoe'), ? FROM foods LIMIT 100", time.time())
    have = s.one("SELECT COUNT(*) FROM rate_limits WHERE key LIKE 'barcode-hh:%'")
    for _ in range(max(0, 101 - have)):
        s.call("GET", f"/api/foods/barcode?code={codes[0]}", tok=zoe)
    same("a household has its own limit", (s.call("GET", f"/api/foods/barcode?code={codes[0]}", tok=zoe)[0], s.call("GET", f"/api/foods/barcode?code={codes[0]}", tok=ann)[0]), (429, 200))


class S(Scratch):
    def db_run(self, sql, *args):
        con = self.db()
        with con:
            con.execute(sql, args)
        con.close()

    def one(self, sql, *args):
        con = self.db()
        try:
            return con.execute(sql, args).fetchone()[0]
        finally:
            con.close()


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if sys.argv[1] == "--serve":
        print("a stand-in for Open Food Facts:", Off(int(sys.argv[2])).base, flush=True)
        while True:
            time.sleep(60)
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        sys.exit("Give an empty folder.")
    numbers()
    off = Off()
    with S(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 8779, OFF_BASE=off.base) as s:
        run(s, off)
        log = (s.folder / "server.out").read_text(encoding="utf-8", errors="replace")
    same("the server's own errors", [x.strip().splitlines()[-1] for x in log.split("Traceback")[1:]], [])
    return report(problems, "Barcodes are read, asked, saved and kept apart as they should be.")


if __name__ == "__main__":
    sys.exit(main())
