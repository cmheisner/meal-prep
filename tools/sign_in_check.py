"""Signing in: a new server's first account, devices and databases from before accounts, the owner's way back in, the
operator's rights, and this PC's tools.

    venv\\Scripts\\python.exe tools\\sign_in_check.py <empty scratch folder> [port, default 8775]

It starts its own server (tools/scratch_server.py) on made-up people. Before accounts, a household had a key (sent as
X-API-Key) and a person a name, a password and a token (X-Person-Token). None of that opens anything now: a device that
still sends it is told to sign in with its email, and what a database holds of it is cleared at the next start.
"""
import io
import json
import os
import secrets
import subprocess
import sys
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

from scratch_server import OLD, OPERATOR, OWNER, PASSWORD, QUIET, ROOT, Scratch, report

PIN = {"pin": "1234"}
TURNED_OFF = (428, {"detail": "The old sign-in is turned off. Sign in with your email."})
PAGES = "https://cmheisner.github.io"  # where the app is served from, so a browser asks for permission first (CORS)
problems: list[str] = []


def same(what, got, want):
    print(("  ok  " if got == want else "  !!  ") + what, flush=True)
    if got != want:
        problems.append(f"{what}: {str(got)[:300]} instead of {str(want)[:300]}")


def query(s, sql, *args) -> list[dict]:
    con = s.db()
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def change(s, *sqls) -> None:
    con = s.db()
    with con:
        for sql in sqls:
            con.execute(*((sql,) if isinstance(sql, str) else sql))
    con.close()


def tables(s, *without) -> dict:
    """Every row, but the change counter (each start adds one)."""
    return {t["name"]: sorted(json.dumps(r, sort_keys=True) for r in query(s, f"SELECT * FROM {t['name']}") if r.get("key") != "version")
            for t in query(s, "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'") if t["name"] not in without}


def new_server(s):
    print("A new server", flush=True)
    signup = lambda email, **more: s.call("POST", "/api/auth/signup", {"email": email, "password": PASSWORD, **more})
    form = lambda: s.ok("GET", "/health")["signup"]
    same("the form asks for no invite code: there is nobody to give one", form(), "open")
    code, answer = signup("someone@example.com")
    same("not for just anyone", (code, "OPERATOR_EMAILS" in answer["detail"]), (400, True))
    code, answer = signup(OPERATOR)  # the owner, or someone who knows the address
    same("the operator's address may sign up", code, 200)
    same("and from then on everyone needs an invite", (form(), signup("someone@example.com")[0]), ("invite", 400))
    tok = answer["token"]
    same("but gets no household before the address is confirmed", s.call("POST", "/api/household", {"name": "Olive"}, tok), (412, {"detail": "verify_email"}))
    same("nothing was made", query(s, "SELECT (SELECT COUNT(*) FROM households) AS h, (SELECT COUNT(*) FROM profiles) AS p"), [{"h": 1, "p": 0}])
    same("a code by hand", s.call("POST", "/api/auth/verify", {"code": "000000"}, tok)[0], 400)
    # a server from before accounts: its people have no account yet
    change(s, "INSERT INTO profiles(id, name, household_id) VALUES(7, 'olive ', 1)", "INSERT INTO profiles(name, household_id) VALUES('Otto', 1)",
           "INSERT INTO diary(profile_id, date, text, kcal) VALUES(7, '2026-01-03', 'Soup', 200)")
    s.ok("POST", "/api/auth/verify/send", {}, tok)
    s.ok("POST", "/api/auth/verify", {"code": s.mailed_code()}, tok)
    me = s.ok("POST", "/api/household", {"name": "Olive"}, tok)
    same("household 1 is the operator's, as the person who was there already", (me["household"], me["profile"]["id"]), ({"id": 1, "name": "Olive's household"}, 7))
    same("with her diary", [d["text"] for d in s.ok("GET", "/api/diary?profile_id=7&start=2026-01-01&end=2026-01-31", tok=tok)], ["Soup"])
    s._owner = tok
    ben = s.ok("POST", "/api/household", {"name": "Ben"}, s.signup("ben@example.com"))
    same("the next one starts a household of their own", ben["household"]["id"] > 1, True)
    second = s.signup("second@example.com")
    change(s, "UPDATE accounts SET email_verified_at='2026-01-01' WHERE email='second@example.com'")
    s.restart(OPERATOR_EMAILS=f"{OPERATOR},second@example.com")
    same("so does another operator, once household 1 has somebody", s.ok("POST", "/api/household", {"name": "Sec"}, second)["household"]["id"] > 1, True)
    s.restart(OPERATOR_EMAILS=OPERATOR)

    print("Someone without the app gets one", flush=True)
    otto = query(s, "SELECT id FROM profiles WHERE name='Otto'")[0]["id"]
    people = {p["name"]: p["has_account"] for p in s.ok("GET", "/api/profiles", tok=tok)}
    same("who has an account", people, {"olive ": True, "Otto": False})
    change(s, ("INSERT INTO diary(profile_id, date, text, kcal) VALUES(?, '2026-01-04', 'Toast', 90)", (otto,)))
    codes = [s.ok("POST", "/api/household/invites", {"profile_id": otto}, tok)["code"] for _ in range(2)]
    o = s.join_with(codes[0], "otto@example.com", "")
    same("an invite made for them makes them that person", s.ok("GET", "/api/auth/me", tok=o)["profile"], {"id": otto, "name": "Otto"})
    same("with the diary they had", [d["text"] for d in s.ok("GET", f"/api/diary?profile_id={otto}&start=2026-01-01&end=2026-01-31", tok=o)], ["Toast"])
    same("nobody else can be them: the other invite made for them is gone", s.call("POST", "/api/auth/signup", {
        "email": "late@example.com", "password": PASSWORD, "code": codes[1]})[0], 404)
    same("nor can one more invite be made for them", s.call("POST", "/api/household/invites", {"profile_id": otto}, tok)[0], 404)


def old_devices(s, when):
    """What a device sends that signed in before accounts, or that has an old copy of the app open."""
    print(f"Devices with the old sign-in, {when}", flush=True)
    person = OLD + ":a-persons-token"
    same("the key, a wrong key, a key and a person", [s.call("GET", p, tok=t) for p in ("/api/version", "/api/auth/me") for t in (OLD, "key:nonsense", person)], [TURNED_OFF] * 6)
    same("only a person's token", s.call("GET", "/api/version", headers={"X-Person-Token": "x"}), TURNED_OFF)
    same("nothing, or an empty key", [s.call("GET", "/api/version", headers=h) for h in ({}, {"X-API-Key": ""})], [(401, {"detail": "Sign in."})] * 2)
    same("the routes that are gone, the uploads", [s.call(m, x, {}, person) for m, x in (
        ("POST", "/api/login"), ("POST", "/api/logout"), ("POST", "/api/password"), ("POST", "/api/profiles"), ("GET", "/api/me"),
        ("POST", "/api/households/start"), ("POST", "/api/auth/link"), ("POST", "/api/photos"), ("POST", "/api/scan"))], [TURNED_OFF] * 9)
    before = tables(s, "rate_limits", "auth_sessions")
    same("the key is no invite", s.call("POST", "/api/auth/signup", {"email": "x@example.com", "password": PASSWORD}, OLD)[0], 400)
    same("nothing changed", tables(s, "rate_limits", "auth_sessions"), before)
    code, me = s.call("POST", "/api/auth/login", {"email": OPERATOR, "password": PASSWORD}, person)  # its sign-in page still sends the key along
    same("signing in with the email works from there", (code, bool(me.get("token"))), (200, True))
    old = {"X-API-Key": "test-legacy", "X-Person-Token": "x"}
    same("an account's token counts, whatever else is sent", s.call("GET", "/api/version", tok=me["token"], headers=old)[0], 200)
    s.ok("POST", "/api/auth/logout", {}, me["token"])

    def web(method, headers):
        req = urllib.request.Request(s.base + "/api/version", method=method, headers={"Origin": PAGES, **headers})
        try:
            r = urllib.request.urlopen(req, timeout=20)
        except urllib.error.HTTPError as e:
            r = e
        with r:
            return r.status, r.headers.get("Access-Control-Allow-Origin"), (r.headers.get("Access-Control-Allow-Headers") or "").lower()
    code, origin, allowed = web("OPTIONS", {"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization,content-type,x-api-key,x-person-token"})
    same("a browser may still send the old headers", (code, origin, "x-api-key" in allowed, "x-person-token" in allowed), (200, PAGES, True, True))
    same("and read the answer", web("GET", old)[:2], (428, PAGES))
    same("a route that never was", [s.call("GET", "/api/nope", tok=t)[0] for t in (None, OWNER)], [401, 404])


def old_database(s):
    print("A database from before accounts", flush=True)
    secret = {k: f"{k}{secrets.token_hex(12)}" for k in ("personpass", "householdkey", "persontoken", "loginname")}
    s.stop()
    clean = tables(s)
    accounts = [clean[t] for t in ("accounts", "auth_sessions", "invites")]

    def as_before():
        have = lambda t: [c["name"] for c in query(s, f"PRAGMA table_info({t})")]
        change(s, *(sql for t, c, sql in (("profiles", "pass_hash", "ALTER TABLE profiles ADD COLUMN pass_hash TEXT DEFAULT ''"),
                                          ("households", "key_hash", "ALTER TABLE households ADD COLUMN key_hash TEXT DEFAULT ''")) if c not in have(t)),
               "CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE, "
               "created_at TEXT, last_used TEXT)",
               ("UPDATE profiles SET pass_hash=? || id", (secret["personpass"],)), ("UPDATE households SET key_hash=? || id", (secret["householdkey"],)),
               ("INSERT INTO sessions(token_hash, profile_id) SELECT ? || id, id FROM profiles", (secret["persontoken"],)),
               ("INSERT INTO rate_limits(key, at) VALUES(?, 1e12)", ("legacy-login:1:" + secret["loginname"],)))

    def look(what):
        s.stop()
        gone = [t for t in ("sessions",) if query(s, "SELECT 1 FROM sqlite_master WHERE name=?", t)]
        held = query(s, "SELECT (SELECT COUNT(*) FROM profiles WHERE pass_hash<>'') + (SELECT COUNT(*) FROM households WHERE key_hash<>'') AS n")
        same(f"{what}: no password, key, token or name of it is left", (gone, held), ([], [{"n": 0}]))
        raw = b"".join(f.read_bytes() for f in s.folder.glob("mealprep.db*"))
        same(f"{what}: not in the file either", [k for k, v in secret.items() if v.encode() in raw], [])
        now_ = {t: rs if t not in ("profiles", "households") else [json.dumps({k: v for k, v in json.loads(r).items() if k not in ("pass_hash", "key_hash")},
                                                                              sort_keys=True) for r in rs] for t, rs in tables(s).items()}
        same(f"{what}: everything else is as it was", {t: {*now_.get(t, ())} ^ {*clean.get(t, ())} for t in {*clean, *now_} if now_.get(t) != clean.get(t)}, {})
        same(f"{what}: accounts and who is signed in, to the letter", [tables(s)[t] for t in ("accounts", "auth_sessions", "invites")], accounts)

    said = lambda: (s.folder / "server.out").read_text(encoding="utf-8").count("is cleared.")
    n = said()
    as_before()
    s.start()
    look("the first start")
    s.start()
    look("the second start")
    same("which had nothing to do", said() - n, 1)
    as_before()  # an older backup is put back
    s.start()
    look("an older backup put back")
    s.start()
    same("the owner is still signed in, and people show no password", (s.ok("GET", "/api/household", tok=OWNER)["id"],
         [k for p in s.ok("GET", "/api/profiles", tok=OWNER) + s.ok("GET", "/api/export", tok=OWNER)["profiles"] for k in p if "pass" in k]), (1, []))


def passwords_from_before(s):
    """Made by the server as it was before server/passwords.py, for a made-up password: everyone's stored password looks like the first
    one. The second has fewer rounds, and is redone when its owner signs in."""
    print("Passwords stored by the older server", flush=True)
    pw, salt = "made-before-2026-12-29", "000102030405060708090a0b0c0d0e0f"
    s.signup("early@example.com")
    for rounds, digest, stays in ((600000, "b3d5a4be145aeab35c669d34c8db0a3d18b605c9341ee3ed3fbd468ab9ddd8f3", True),
                                  (1000, "0d84ab0b3e7a7c8eb455df95d62ce08084c942495eecd03f067d9c3b01802b3f", False)):
        stored = f"pbkdf2${rounds}${salt}${digest}"
        change(s, ("UPDATE accounts SET pass_hash=? WHERE email='early@example.com'", (stored,)))
        login = lambda p: s.call("POST", "/api/auth/login", {"email": "early@example.com", "password": p})[0]
        now_ = lambda: query(s, "SELECT pass_hash FROM accounts WHERE email='early@example.com'")[0]["pass_hash"]
        same(f"{rounds} rounds", (login("x" + pw), login(pw), now_() == stored, now_().split("$")[1], login(pw)), (401, 200, stays, "600000", 200))


def way_back_in(s):
    print("The owner forgot the password, and no mail comes", flush=True)
    os.environ["MEALPREP_DATA_DIR"] = str(s.folder)
    import set_password as tool

    login = lambda pw: s.call("POST", "/api/auth/login", {"email": OPERATOR, "password": pw})[0]
    change(s, "DELETE FROM rate_limits")
    same("too many wrong tries", [login(f"wrong{i}") for i in range(6)], [401] * 5 + [429])
    before = tables(s)
    said = io.StringIO()

    def run(email, *typed):
        typed = list(typed)
        tool.getpass.getpass = lambda *_: typed.pop(0)
        sys.argv = ["set_password.py", email]
        with redirect_stdout(said):
            return tool.main()

    same("typed differently, too short, an unknown address", [run(OPERATOR, "newpassword1", "newpassword2"), run(OPERATOR, "short", "short"),
                                                              run("nobody@example.com")], [1, 1, 1])
    same("change nothing", tables(s) == before, True)
    same("it works while the server runs", run(f" {OPERATOR.upper()}", "newpassword1", "newpassword1"), 0)
    same("the password is never shown", [w for w in ("newpassword", "short\n", "pbkdf2") if w in said.getvalue()], [])
    same("old password, new password", (login(PASSWORD), login("newpassword1")), (401, 200))
    same("every device was signed out", s.call("GET", "/api/version", tok=s._owner)[0], 401)
    rows = tables(s)
    same("only that account changed", {t for t in rows if rows[t] != before[t]} - {"auth_sessions", "auth_codes", "rate_limits"}, {"accounts"})
    run(OPERATOR, PASSWORD, PASSWORD)
    s._owner = s.ok("POST", "/api/auth/login", {"email": OPERATOR, "password": PASSWORD})["token"]
    gone = s.folder / "elsewhere" / "mealprep.db"
    gone.parent.mkdir()
    try:
        tool.open_db(gone).execute("SELECT 1 FROM accounts")
        same("a wrong folder", "opened", "refused")
    except Exception:
        same("a wrong folder makes no new database", gone.exists(), False)

    # or a code the operator's own sign-in gives out, for someone else
    s.signup("lost@example.com")
    code = s.ok("POST", "/api/operator/accounts/reset-code", {**PIN, "email": "lost@example.com"}, OWNER)["code"]
    same("a code from the operator", s.call("POST", "/api/auth/reset", {"email": "lost@example.com", "code": code, "password": "newpassword1"})[0], 200)


def operator(s):
    print("The operator, and nobody else", flush=True)
    mate = s.join(OWNER, "mate@example.com", "Mate")  # in household 1 too
    rid = s.ok("POST", "/api/recipes", {"title": "Bean chili", "ingredients": [{"item": "beans", "qty": "2", "unit": "cups"}]}, OWNER)["id"]
    fid = s.ok("POST", "/api/foods", {"name": "Zz beans", "kcal": 100, "shared": True}, OWNER)["id"]
    owner = lambda t: (s.ok("GET", "/api/household", tok=t)["owner"], s.ok("GET", f"/api/recipes/{rid}", tok=t)["can_library"])
    same("known as the owner", (owner(OWNER), owner(mate)), ((True, True), (False, False)))
    library = lambda t: s.call("PUT", f"/api/recipes/{rid}", {"library": 1}, t)[0]
    same("the starter library", (library(mate), library(OWNER)), (409, 200))
    s.ok("PUT", f"/api/foods/{fid}", {"name": "Zz beans", "kcal": 101}, OWNER)
    same("a food everyone uses", query(s, "SELECT household_id, kcal FROM foods WHERE name='Zz beans'"), [{"household_id": None, "kcal": 101}])
    routes = ("/api/households/list", "/api/households", "/api/households/2/invite", "/api/households/2/rename", "/api/households/2/sharing",
              "/api/households/2/delete", "/api/operator/accounts/scan", "/api/operator/accounts/reset-code")
    same("households and accounts: not a housemate, not without the PIN", [s.call("POST", x, b, t)[0] for x in routes for t, b in ((mate, PIN), (OWNER, {"pin": "9"}))][:8],
         [409, 401] * 4)
    change(s, "DELETE FROM rate_limits WHERE key='pin'")
    s.restart(OPERATOR_EMAILS="")
    same("no longer an operator", (owner(OWNER), s.call("POST", "/api/households/list", PIN, OWNER)[0]), ((False, False), 409))
    s.restart(OPERATOR_EMAILS=OPERATOR)

    print("Adding a household", flush=True)
    h = s.ok("POST", "/api/households", {**PIN, "name": "The Tests", "share": {"grocery": True}}, OWNER)
    same("gives an invite code, and no key", sorted(h), ["code", "id", "name"])
    again = s.ok("POST", f"/api/households/{h['id']}/invite", PIN, OWNER)
    same("so does a new link while nobody is in it", sorted(again), ["code", "id"])
    late = s.signup("late@example.com")
    same("the one before it opens nothing any more", s.call("POST", "/api/invites/join", {"code": h["code"], "name": "Late"}, late)[0], 404)
    tess = s.join_with(again["code"], "tess@example.com", "Tess")
    same("its first person joins it", s.ok("GET", "/api/household", tok=tess), {"id": h["id"], "name": "The Tests", "owner": False, "shared": ["grocery"],
                                                                                 "shared_with": "Olive's household"})
    same("then they invite the others themselves", s.call("POST", f"/api/households/{h['id']}/invite", PIN, OWNER)[0], 409)
    row = next(x for x in s.ok("POST", "/api/households/list", PIN, OWNER) if x["id"] == h["id"])
    same("the list says what it shares and how many they are, and no names", (sorted(row), row["people"], row["share_grocery"]),
         (["created_at", "has_account", "id", "people", "share_grocery", "share_kitchen", "share_recipes"], 1, 1))


def pc_tools(s):
    print("This PC's tools", flush=True)
    base = s.base.replace("127.0.0.1", "localhost")

    def tool(name, *args, stdin=None):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / name), *args], input=stdin, capture_output=True, text=True, cwd=s.folder,
                           env={**s.env, "PORT": str(s.port), "PYTHONIOENCODING": "utf-8"}, encoding="utf-8", **QUIET)
        return r.returncode, r.stdout + r.stderr

    code, out = tool("nutrition_audit.py")
    same("not signed in: it says how", (code, "sign_in.py" in out), (0, True))
    code, out = tool("sign_in.py", "--base", base, stdin=f"{OPERATOR}\nwrong\n")
    same("a wrong password", (code, "Not signed in" in out, (s.folder / "tool-sign-in.json").exists()), (1, True, False))
    code, out = tool("sign_in.py", "--base", base, stdin=f"{OPERATOR}\n{PASSWORD}\n")
    same("sign in", (code, "Signed in" in out, "isn't the operator" in out, PASSWORD in out), (0, True, False, False))
    devices = lambda: [d["label"] for d in s.ok("GET", "/api/auth/sessions", tok=OWNER)]
    same("it is on the device list", "PC tools" in devices(), True)
    same("the audit works", "Nutrition audit, http" in tool("nutrition_audit.py")[1], True)
    sys.path.insert(0, str(ROOT / "importer"))
    import import_sheet

    import_sheet.print = lambda *_: None
    auth = {"Authorization": "Bearer " + json.loads((s.folder / "tool-sign-in.json").read_text())[base]}
    import_sheet.load({"recipes": [{"title": "Imported soup"}], "foods": [{"name": "Imported beans", "kcal": 90}], "notes": []}, s.base, auth)
    same("the importer works, foods for everyone", query(s, "SELECT (SELECT COUNT(*) FROM recipes WHERE title='Imported soup') AS r, "
         "(SELECT household_id IS NULL FROM foods WHERE name='Imported beans') AS f"), [{"r": 1, "f": 1}])
    code, out = tool("sign_in.py", "--base", base, "--out")
    same("signed out again, here and on the server", (code, (s.folder / "tool-sign-in.json").exists(), "PC tools" in devices()), (0, False, False))


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__)).resolve()
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Use an empty folder.")
    with Scratch(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 8775) as s:
        new_server(s)
        old_devices(s, "now")
        s.restart(API_KEY="test-legacy", LEGACY_AUTH="1")  # lines left in .env, with the very key the device sends
        old_devices(s, "with the old settings left in .env")
        pc_tools(s)
        s.restart(API_KEY="", LEGACY_AUTH="")
        old_database(s)
        passwords_from_before(s)
        way_back_in(s)
        operator(s)
    sys.exit(report(problems, "Signing in works, and nothing from before accounts opens anything."))


if __name__ == "__main__":
    main()
