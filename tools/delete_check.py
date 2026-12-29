"""Delete my account: check that nothing of the person (or of a household nobody is left in) stays behind, and that
nobody else's data changes more than it has to.

    venv\\Scripts\\python.exe tools\\delete_check.py <empty scratch folder> [port, default 8772]

It starts its own server (tools/scratch_server.py), fills *every* table that has a person, account or household column
for each household, points other households' rows at the ones that will be deleted, deletes accounts through the API and
compares the whole database before and after. The tables and columns come from the schema, not from a list: a new table
is filled and checked by itself, and a new column that could name someone or point at something stops the check until
it is added to POINTS or KNOWN below.
"""
import json
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

from scratch_server import KEY, OPERATOR, PASSWORD, PNG, QUIET, ROOT, Scratch, report

OWNER = "key:" + KEY
# Columns that point at another table without a foreign key. (Foreign keys are read from the schema.)
POINTS = {("recipes", "cover_photo_id"): "photos", ("steps", "photo_id"): "photos", ("diary", "photo_id"): "photos",
          ("diary", "fridge_id"): "fridge", ("foods", "copy_of"): "foods", ("plan", "repeat_id"): "plan_repeat",
          ("photos", "profile_id"): "profiles", ("scan_devices", "profile_id"): "profiles", ("invites", "made_by"): "profiles",
          ("invites", "account_id"): "accounts", ("profiles", "account_id"): "accounts"}
# Columns that look like they name someone or point at something, but don't.
KNOWN = {("foods", "source_id"), ("gone_files", "photo_id"), ("accounts", "email"), ("accounts", "email_verified_at"),
         ("profiles", "share_profile"), ("stores", "place_id")}  # Google's ID
LOOSE = {("plan", "repeat_id"), ("diary", "fridge_id")}  # may outlive what they point at (a stopped repeat, food used up)
NO_MARK = {"item_key", "source_url", "filename", "content_type", "pass_hash", "target_mode", "age_band", "mods", "per100",
           "portions", "fridge_row", "fridge_qty", "photo_id", "sex", "phase", "good_for", "need", "serving_size", "eaten"}
problems: list[str] = []
_pointers: dict = {}


def bad(msg):
    problems.append(msg)
    print("  !!", msg, flush=True)


def same(what, got, want):
    if got != want:
        bad(f"{what}: {str(got)[:300]} instead of {str(want)[:300]}")


# ---- the schema

def tables(con):
    return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def cols(con, t):
    return [dict(r) for r in con.execute(f"PRAGMA table_info({t})")]


def pointers(con) -> dict:
    """(table, column) -> (table it points at, what a delete there does)."""
    if _pointers:
        return _pointers
    out = {k: (v, "") for k, v in POINTS.items()}
    for t in tables(con):
        for r in con.execute(f"PRAGMA foreign_key_list({t})"):
            out[(t, r["from"])] = (r["table"], r["on_delete"])
        for c in cols(con, t):
            if c["name"] == "household_id":
                out[(t, "household_id")] = ("households", out.get((t, "household_id"), ("", ""))[1])
            looks = re.search(r"_id$|_by$|person|people|user|owner|member|email|account|profile|household|label_of", c["name"])
            if looks and (t, c["name"]) not in out and (t, c["name"]) not in KNOWN:
                bad(f"{t}.{c['name']} is new: say in tools/delete_check.py what it points at, and check that _erase_person / "
                    "_erase_household in server/app.py cover it")
    _pointers.update(out)
    return out


def dump(con) -> dict:
    """Every row of every table: {table: {key: row}}."""
    out = {}
    for t in tables(con):
        pk = [c["name"] for c in sorted(cols(con, t), key=lambda c: c["pk"]) if c["pk"]]
        rs = [dict(r) for r in con.execute(f"SELECT * FROM {t}")]
        out[t] = {tuple(r[k] for k in pk) if pk else tuple(r.values()): r for r in rs}
    return out


# ---- filling the database

class World:
    """One household as the check fills it: ids of a row of its own in every table others can point at."""

    def __init__(self, s, tok, mark):
        me = s.ok("GET", "/api/auth/me", tok=tok)
        self.tok, self.mark, self.s = tok, mark, s
        self.email = me["account"]["email"]
        self.ids = {"accounts": me["account"]["id"], "profiles": me["profile"]["id"], "households": me["household"]["id"]}

    aid = property(lambda self: self.ids["accounts"])
    pid = property(lambda self: self.ids["profiles"])
    hid = property(lambda self: self.ids["households"])


def add_file(s, mark) -> str:
    name = f"{1700000000 + secrets.randbelow(10 ** 7)}_{secrets.token_hex(4)}.png"
    (s.folder / "photos" / name).write_bytes(PNG + mark.encode())
    return name


def make(con, s, t, w: World, mark=None, **over) -> int:
    """A row of table t for this household, every column filled from its type."""
    pts, data, mark = pointers(con), {}, mark or w.mark
    for c in cols(con, t):
        n = c["name"]
        if n in over:
            data[n] = over[n]
        elif (t, n) in pts:
            data[n] = w.ids.get(pts[(t, n)][0])
        elif c["pk"] and c["type"] == "INTEGER":
            continue
        elif n == "filename":
            data[n] = add_file(s, mark)
        elif n == "subject":
            data[n] = f"r:{w.ids['recipes']}"
        elif n in ("date", "start", "bought", "filled_to"):
            data[n] = date.today().isoformat()
        elif n == "expires_at" and t in ("invites", "auth_sessions", "auth_codes"):
            data[n] = (datetime.now() + timedelta(days=3)).isoformat(timespec="seconds")
        elif n.endswith("_at"):
            data[n] = None if n in ("made_at", "used_at", "opened_at", "frozen_at") else datetime.now().isoformat(timespec="seconds")
        elif n.endswith("_hash") and n != "pass_hash":
            data[n] = secrets.token_hex(16)
        elif n in NO_MARK or c["dflt_value"] not in (None, "''", '""'):
            continue
        elif c["type"] == "TEXT":
            data[n] = f"{mark} {n} {secrets.token_hex(3)}"
        elif c["notnull"]:
            data[n] = 1
    if t == "photos":
        data["content_type"] = "image/png"
    q = f"INSERT OR IGNORE INTO {t}({','.join(data)}) VALUES({','.join('?' * len(data))})"
    return con.execute(q, list(data.values())).lastrowid


def fill(con, s, w: World):
    """At least one row for this household and person in every table that has such a column."""
    for t in ("recipes", "photos", "fridge", "grocery", "plan_repeat", "plan", "foods"):  # the ones others point at first
        w.ids[t] = make(con, s, t, w, **({"copy_of": None} if t == "foods" else {}))
    for t in tables(con):
        have = [c["name"] for c in cols(con, t)]
        own = {"household_id": w.hid, "profile_id": w.pid, "account_id": w.aid}
        for c, v in own.items():
            if c in have and not con.execute(f"SELECT 1 FROM {t} WHERE {c}=?", (v,)).fetchone():
                make(con, s, t, w)
                if not con.execute(f"SELECT 1 FROM {t} WHERE {c}=?", (v,)).fetchone():
                    bad(f"setup: no row in {t} for {c}")
    for t in ("ingredients", "steps", "plan_use", "grocery_plan", "autophoto"):
        make(con, s, t, w)


def cross(con, s, w: World, victim: World):
    """Rows of household w that point at the victim's rows, through every column that can."""
    made = []
    for (t, c), (target, _) in pointers(con).items():
        if target in ("recipes", "photos", "fridge", "foods", "grocery", "plan") and (t, c) != ("plan", "repeat_id") \
                and t not in ("plan_use", "grocery_plan"):
            over = {c: victim.ids[target]}
            if t == "photo_votes":
                over["subject"] = f"i:{w.mark}{secrets.token_hex(3)}"
            if t == "diary" and c == "recipe_id":
                over["text"] = ""  # a planned meal logged without its own words
            if t == "diary" and c == "fridge_id":
                over["fridge_row"] = json.dumps({"id": victim.ids["fridge"], "name": victim.mark, "household_id": victim.hid})
            if t in ("autophoto", "ingredients"):  # belong to the recipe, not to w
                continue
            made.append((t, c, make(con, s, t, w, **over)))
    return made


# ---- comparing

def points_at(row, t, pts, gone, only=None):
    """Which columns of this row pointed at something that is gone."""
    return [c for (tt, c), (target, on) in pts.items() if tt == t and row.get(c) is not None
            and (row[c],) in gone.get(target, {}) and (only is None or on == only)]


def compare(what, before, after, pts, victim_ids, removed_ok, changed_ok):
    """Every difference has to be explained. victim_ids: {'households': {..}, 'profiles': {..}, 'accounts': {..}}."""
    gone = {t: {k: r for k, r in rs.items() if k not in after[t]} for t, rs in before.items()}
    counts = {}
    for t in before:
        if t in ("rate_limits", "gone_files"):
            continue
        for k, r in gone[t].items():
            mine = any((target := pts.get((t, c), ("",))[0]) in victim_ids and v in victim_ids[target] for c, v in r.items()) \
                or (t in victim_ids and k[0] in victim_ids[t])
            if not mine and not points_at(r, t, pts, gone, "CASCADE") and not removed_ok(t, r):
                bad(f"{what}: removed a row of {t} that wasn't the person's: {r}")
        for k, r in after[t].items():
            old = before[t].get(k)
            if old is None:
                bad(f"{what}: a new row in {t}: {r}")
            elif old != r:
                diff = {c for c in r if r[c] != old[c]}
                counts.setdefault(t, set()).update(diff)
                if t == "meta" and k in (("version",), ("foods_version",)):  # both only count changes
                    continue
                if any(old.get(c) in victim_ids[pts[(t, c)][0]] for c in old if pts.get((t, c), ("",))[0] in victim_ids
                       and c == "household_id" and t != "households"):
                    pass  # their own household's row: changed_ok says which columns
                extra = {c for c in diff if c not in changed_ok.get(t, ())}
                if extra:
                    bad(f"{what}: {t} {k} changed in {sorted(extra)}: {old} -> {r}")
    print(f"  {what}: rows gone from", ", ".join(f"{t} {len(g)}" for t, g in gone.items() if g and t != "rate_limits"),
          "| changed", ", ".join(f"{t}({','.join(sorted(c))})" for t, c in counts.items() if t != "meta") or "nothing", flush=True)
    return gone


def clean(what, s, victim: World, erased_household, marks):
    """Nothing of the victim anywhere: rows, dangling pointers, text, raw bytes of the file, photo files."""
    con = s.db()
    pts = pointers(con)
    for (t, c), (target, _) in pts.items():
        key = "id"
        for r in con.execute(f"SELECT * FROM {t} WHERE {c} IS NOT NULL AND {c} NOT IN (SELECT {key} FROM {target})"):
            if (t, c) not in LOOSE:
                bad(f"{what}: {t}.{c} points at a {target} row that doesn't exist: {dict(r)}")
    ids = {"profiles": victim.pid, "accounts": victim.aid, **({"households": victim.hid} if erased_household else {})}
    for (t, c), (target, _) in pts.items():
        if target in ids and con.execute(f"SELECT 1 FROM {t} WHERE {c}=?", (ids[target],)).fetchone():
            bad(f"{what}: {t}.{c} still names them")
    if con.execute("PRAGMA foreign_key_check").fetchall():
        bad(f"{what}: foreign_key_check finds broken rows")
    for t in tables(con):
        for r in con.execute(f"SELECT * FROM {t}"):
            for c, v in dict(r).items():
                for m in marks:
                    if isinstance(v, str) and m.lower() in v.lower():
                        bad(f"{what}: {t}.{c} still holds '{m}': {v[:120]}")
    names = {r[0] for r in con.execute("SELECT filename FROM photos")}
    copy = sqlite3.connect(s.folder / "copy.tmp")  # as the nightly backup copies it
    con.backup(copy)
    copy.close()
    con.close()
    blobs = {"the backup copy": (s.folder / "copy.tmp").read_bytes()}
    (s.folder / "copy.tmp").unlink()
    for f in ("mealprep.db", "mealprep.db-wal"):
        if (s.folder / f).exists():
            blobs[f] = read_outside(s.folder / f)
    for f, b in blobs.items():
        for m in marks:
            if m.encode() in b:
                bad(f"{what}: the bytes of {f} still hold '{m}'")
    files = {f.name for f in (s.folder / "photos").iterdir()}
    if files != names:
        bad(f"{what}: {len(files - names)} photo files without a row, {len(names - files)} rows without a file")
    for f in (s.folder / "photos").iterdir():
        b = f.read_bytes()
        for m in marks:
            if m.encode() in b:
                bad(f"{what}: a photo file with '{m}' is still there")
    log = (s.folder / "mail.log").read_text(encoding="utf-8") if (s.folder / "mail.log").exists() else ""
    if victim.email in log:
        bad(f"{what}: mail.log still has their address")
    limits = s.db().execute("SELECT key FROM rate_limits").fetchall()
    if any(victim.email in r[0] or r[0].endswith(f":{victim.aid}") and "account" in r[0] for r in limits):
        bad(f"{what}: rate_limits still has them")


def read_outside(path):
    """A live database file's bytes, read by another process: on Linux, opening and closing it here drops the locks
    this process's own SQLite connections hold on it, and they then fail with "disk I/O error"."""
    return subprocess.run([sys.executable, "-c", "import sys; sys.stdout.buffer.write(open(sys.argv[1], 'rb').read())", str(path)],
                          stdout=subprocess.PIPE, check=True, **QUIET).stdout


def snapshot(s):
    con = s.db()
    try:
        return dump(con), pointers(con)
    finally:
        con.close()


def delete(s, w, **body):
    return s.call("POST", "/api/auth/delete", {"password": PASSWORD, **body}, w.tok)


# ---- the scenarios

def member_leaves(s, s_other):
    """Someone deletes their account while another person in the household can still sign in."""
    print("A member leaves", flush=True)
    a = World(s, s.household("ann@example.com", "Annmarkx"), "MARKANN")
    mate_tok = s.join(a.tok, "mate@example.com", "Mate")
    mate = World(s, mate_tok, "HOUSEHOLDA")
    other = s_other
    s.call("POST", "/api/auth/forgot", {"email": a.email})  # a code in mail.log
    con = s.db()
    with con:
        fill(con, s, mate)      # the household's things: they stay
        a.ids = {**mate.ids, "accounts": a.aid, "profiles": a.pid}
        # what is only hers, one row in every table with a person or account column
        for t in tables(con):
            have = {c["name"] for c in cols(con, t)}
            if t not in ("photos", "profiles", "accounts") and have & {"profile_id", "account_id"}:
                make(con, s, t, a, **({"household_id": other.hid, "used_at": "2026-01-01T00:00:00"} if t == "invites" else {}))
        con.execute("UPDATE profiles SET sex='MARKANN' WHERE id=?", (a.pid,))
        ph = lambda mark, **o: make(con, s, "photos", a, mark=mark, **{"recipe_id": None, "caption": mark, **o})
        meal = ph("MARKANN-meal", kind="meal")
        ph("MARKANN-lost", kind="meal")  # no diary row shows it any more
        by_mate = ph("MARKANN-bymate", kind="meal", profile_id=mate.pid)  # in her diary only
        joint = ph("HOUSEHOLDA-joint", kind="meal", profile_id=mate.pid)  # in both diaries, the housemate's picture
        ph("MARKANN-loose")
        stay = {k: ph("KEPT-" + k, **o) for k, o in {
            "recipe": {"recipe_id": mate.ids["recipes"]}, "food": {"item_key": "zzpear"}, "step": {"kind": "step"},
            "shared": {"recipe_id": mate.ids["recipes"], "shared": 1}}.items()}
        lib = make(con, s, "recipes", mate, library=1, title="HOUSEHOLDA library", cover_photo_id=stay["shared"])
        own = make(con, s, "recipes", mate, title="HOUSEHOLDA own", cover_photo_id=stay["shared"])
        theirs = make(con, s, "recipes", other, title="copy", cover_photo_id=stay["shared"])
        make(con, s, "steps", mate, photo_id=stay["step"])
        for who, pic in ((a, meal), (a, by_mate), (a, joint), (mate, joint), (mate, meal)):
            make(con, s, "diary", who, photo_id=pic, fridge_id=None)
        make(con, s, "photo_votes", other, photo_id=stay["shared"], subject=f"r:{mate.ids['recipes']}")
        moved = make(con, s, "photos", a, mark="KEPT-moved", household_id=other.hid, recipe_id=other.ids["recipes"])  # from before she moved here
        make(con, s, "invites", a, account_id=None, profile_id=None)  # an open invite of hers
        used = make(con, s, "invites", a, account_id=None, profile_id=None, used_at="2026-01-01T00:00:00")
        con.execute("INSERT INTO rate_limits VALUES(?, 1e12)", (f"login-email:{a.email}",))
    con.close()
    for c in ("profile_id", "account_id"):
        con = s.db()
        for t in tables(con):
            if c in {x["name"] for x in cols(con, t)} and not con.execute(
                    f"SELECT 1 FROM {t} WHERE {c}=?", (a.pid if c == "profile_id" else a.aid,)).fetchone():
                bad(f"setup: she has no row in {t}")
        con.close()

    second = s.ok("POST", "/api/auth/login", {"email": a.email, "password": PASSWORD})["token"]
    look = s.ok("GET", "/api/auth/delete", tok=a.tok)
    same("preview: household stays", (look["erases_household"], look["stays_for"], look["blocked"]), (False, ["Mate"], ""))
    views = ["/api/fridge", "/api/grocery", "/api/recipes", "/api/notes", "/api/plan?start=2020-01-01&end=2040-01-01", "/api/prices",
             "/api/foods?q=HOUSEHOLDA"]
    seen = {v: s.call("GET", v, tok=mate.tok) for v in views}

    # refusals change nothing
    s0, _ = snapshot(s)
    same("wrong password", s.call("POST", "/api/auth/delete", {"password": "wrong"}, a.tok), (401, {"detail": "Your password is wrong."}))
    same("no password", s.call("POST", "/api/auth/delete", {}, a.tok)[0], 401)
    same("asked to erase a household that stays", delete(s, a, erase_household=True)[0], 409)
    con = s.db()
    with con:  # something goes wrong at the very end
        con.execute("CREATE TRIGGER boom BEFORE DELETE ON accounts BEGIN SELECT RAISE(ABORT, 'test'); END")
    same("a failure at the end", delete(s, a)[0], 500)
    with con:
        con.execute("DROP TRIGGER boom")
    con.close()
    s1, _ = snapshot(s)
    s0.pop("rate_limits"), s1.pop("rate_limits")
    if s0 != s1:
        bad("a refused or failed delete changed something")
    same("a failed delete keeps the files", {f.name for f in (s.folder / "photos").iterdir()}, {r["filename"] for r in s1["photos"].values()})

    # another device of hers keeps writing while the delete runs
    stop, codes = threading.Event(), []

    def busy():
        while not stop.is_set():
            codes.append(s.call("POST", "/api/diary", {"date": "2026-01-01", "text": "MARKANN late", "kcal": 1}, second)[0])
            try:
                s.upload(second, PNG + b"MARKANN-late", kind="meal")
            except AssertionError:
                pass
    before, pts = snapshot(s)
    th = [threading.Thread(target=busy) for _ in range(3)]
    [t.start() for t in th]
    r = delete(s, a)
    stop.set()
    [t.join() for t in th]
    same("the delete", r, (200, {"ok": True, "household_erased": False}))
    if 200 not in codes:
        print("  (no write got in before the delete this time)")
    after, _ = snapshot(s)
    before["diary"] = {k: r for k, r in before["diary"].items()}
    private = {k[0] for k, r in before["photos"].items() if "MARKANN" in (r["caption"] or "")}
    compare("member", before, after, pts, {"profiles": {a.pid}, "accounts": {a.aid}},
            lambda t, r: (t == "photos" and r["id"] in private) or (t == "photo_votes" and r["photo_id"] == stay["shared"]),
            {"photos": {"profile_id", "shared"}, "recipes": {"cover_photo_id"}, "diary": {"photo_id"}, "invites": {"made_by"},
             "households": {"name"}})
    clean("member", s, a, False, ["MARKANN", "Annmarkx", a.email])
    p = after["photos"]
    same("photos that stay, without her name", [(p[(i,)]["profile_id"], p[(i,)]["shared"]) for i in (*stay.values(), moved)], [(None, 0)] * 5)
    same("covers (library, own, another household's)", [after["recipes"][(i,)]["cover_photo_id"] for i in (lib, own, theirs)],
         [None, stay["shared"], None])
    same("the joint meal photo", (joint,) in p, True)
    same("her used invite", after["invites"][(used,)]["made_by"], None)
    same("the household's name", after["households"][(a.hid,)]["name"], "Mate's household")
    for v in views:
        if s.call("GET", v, tok=mate.tok) != seen[v]:
            now_, was = s.call("GET", v, tok=mate.tok), seen[v]
            if v != "/api/recipes":
                bad(f"the housemate's {v} changed: {str(was)[:200]} -> {str(now_)[:200]}")
    for t, who in ((a.tok, "her device"), (second, "her other device")):
        same(who, s.call("GET", "/api/profiles", tok=t), (401, {"detail": "Sign in again."}))
    same("signing in again", s.call("POST", "/api/auth/login", {"email": a.email, "password": PASSWORD})[0], 401)
    again = World(s, s.join(mate.tok, a.email, "Annie"), "X")
    if s.ok("GET", f"/api/diary?profile_id={again.pid}&start=2000-01-01&end=2040-01-01", tok=again.tok) or \
            s.ok("GET", f"/api/profiles/{again.pid}/weights", tok=again.tok):
        bad("signing up again with the same address brought something back")
    r = s.upload(mate.tok, kind="meal")
    if (r,) in before["photos"]:
        bad("a new photo got the id of a deleted one: browsers would show the old picture")
    s.ok("DELETE", f"/api/photos/{r}", tok=mate.tok)
    s.ok("POST", "/api/auth/delete", {"password": PASSWORD}, again.tok)
    return mate


def household_goes(s, other: World, sharing: bool):
    """The only person who can sign in deletes their account: the household goes, with a person without the app."""
    what = "sharing household" if sharing else "household"
    mark = "MARKBEN" if sharing else "MARKDEE"
    print(f"A {what} is erased", flush=True)
    b = World(s, s.household(f"{mark.lower()}@example.com", f"{mark}name", household_name=f"{mark} home"), mark)
    op = s.op
    if sharing:  # with the owner's household. What it had on its lists until then became the owner's household's
        s.ok("POST", f"/api/households/{b.hid}/sharing", {"pin": "1234", "share": {k: True for k in ("kitchen", "grocery", "recipes")}}, OWNER)
    con = s.db()
    with con:
        kid = con.execute("INSERT INTO profiles(name, household_id, pass_hash) VALUES(?, ?, '')", (f"{mark}kid", b.hid)).lastrowid
        con.execute("INSERT INTO weight_log(profile_id, date, weight_lb) VALUES(?, '2026-01-01', 50)", (kid,))
        fill(con, s, b)
        make(con, s, "photos", b, kind="meal", recipe_id=None, profile_id=kid)
    con.close()
    want = {}
    if sharing:
        s.ok("POST", "/api/grocery", {"name": "Zzflour", "qty": "2 cup"}, OWNER)
        s.ok("POST", "/api/fridge", {"name": "Zzkeepme", "qty": "3 count"}, b.tok)
        rid = s.ok("POST", "/api/recipes", {"title": f"{mark}TITLE pie", "servings": 1, "ingredients": [
            {"item": "zzflour", "qty": "1", "unit": "cup"}, {"item": "zzsugarcane", "qty": "2", "unit": "cup"}]}, b.tok)["id"]
        s.ok("POST", "/api/plan", {"date": (date.today() + timedelta(days=1)).isoformat(), "recipe_id": rid, "servings": 1}, b.tok)
        rows_ = {g["name"]: g["qty"] for g in s.ok("GET", "/api/grocery", tok=OWNER)}
        same("setup: the shared list", (rows_.get("Zzflour"), "zzsugarcane" in {k.lower() for k in rows_}), ("3 cups", True))
        s.ok("PUT", f"/api/recipes/{rid}", {"library": True}, op.tok)  # the owner put it in the starter library
        b.ids["recipes"] = rid
    con = s.db()
    with con:
        if sharing:
            b.ids["fridge"] = make(con, s, "fridge", b)  # not possible in the app: a row of its own that others point at
            con.execute("UPDATE recipes SET cover_photo_id=? WHERE id=?", (b.ids["photos"], b.ids["recipes"]))
            con.execute("UPDATE photos SET recipe_id=?, shared=1 WHERE id=?", (b.ids["recipes"], b.ids["photos"]))
            step = make(con, s, "photos", b, kind="step", recipe_id=None)
            con.execute("INSERT INTO steps(recipe_id, pos, text, photo_id) VALUES(?, 1, 'Bake it', ?)", (rid, step))
            # found online: one only this recipe shows, one that another household's copy has as its cover
            own_net = make(con, s, "photos", b, household_id=None, profile_id=None, recipe_id=rid, source_url="https://example.com/1", mark="NETGONE")
            kept_net = make(con, s, "photos", b, household_id=None, profile_id=None, recipe_id=rid, source_url="https://example.com/2",
                            mark="NETKEPT", caption="found")
        cross(con, s, other, b)
        make(con, s, "invites", other, account_id=None, profile_id=None, made_by=b.pid, used_at="2026-01-01T00:00:00")
        make(con, s, "photos", b, mark="KEPT-moved", caption="", household_id=other.hid, recipe_id=other.ids["recipes"])
        title = con.execute("SELECT title FROM recipes WHERE id=?", (b.ids["recipes"],)).fetchone()[0]
    con.close()
    if sharing:  # and what another household does with a library recipe through the app
        c = other
        want["copy"] = s.ok("POST", f"/api/recipes/{rid}/copy", tok=c.tok)["id"]
        con = s.db()
        with con:
            con.execute("UPDATE recipes SET cover_photo_id=? WHERE id=?", (kept_net, want["copy"]))
        con.close()
        want["day"] = (date.today() + timedelta(days=2)).isoformat()
        s.ok("POST", "/api/plan", {"date": want["day"], "recipe_id": rid, "servings": 1, "note": "with peas", "slot": "Lunch"}, c.tok)
        s.ok("POST", "/api/plan", {"date": date.today().isoformat(), "recipe_id": rid, "servings": 1, "repeat": "daily", "shop": False,
                                   "slot": "Snack"}, c.tok)
        want["diary"] = s.ok("POST", "/api/diary", {"date": "2026-02-02", "recipe_id": rid, "servings": 1, "kcal": 100, "profile_id": c.pid}, c.tok)["id"]
        s.ok("PUT", f"/api/recipes/{rid}", {"favorite": True}, c.tok)
        s.ok("POST", f"/api/photos/{b.ids['photos']}/vote", tok=c.tok)
        want["pic"] = s.upload(c.tok, kind="personal", recipe_id=rid, shared="true")
        s.ok("POST", f"/api/photos/{want['pic']}/vote", tok=b.tok)
        con = s.db()
        with con:  # an every-day meal of theirs from last week that hasn't been ticked off yet
            con.execute("UPDATE plan SET date='2026-01-05' WHERE id=(SELECT MIN(id) FROM plan WHERE household_id=? AND recipe_id=? "
                        "AND repeat_id IS NOT NULL)", (c.hid, rid))
        con.close()

    look = s.ok("GET", "/api/auth/delete", tok=b.tok)
    same(f"{what}: preview", (look["erases_household"], look["without_app"], look["stays_for"], look["shared_lists"]),
         (True, [f"{mark}kid"], [], ["kitchen", "grocery"] if sharing else []))
    same(f"{what}: must say it knows", delete(s, b)[0], 409)
    before, pts = snapshot(s)
    for c, v in (("household_id", b.hid), ("profile_id", b.pid), ("account_id", b.aid)):
        for t, rs in before.items():  # everything it could have, it has
            if any(c in r for r in rs.values()) and not any(r[c] == v for r in rs.values()) and not (
                    sharing and t == "photo_votes"):
                bad(f"setup: {what} has no row in {t} ({c})")
    held = None
    if sys.platform == "win32":  # one of its photos is being sent to a phone right now
        held = open(s.folder / "photos" / before["photos"][(b.ids["photos"],)]["filename"], "rb")
    r = delete(s, b, erase_household=True)
    same(f"{what}: the delete", r, (200, {"ok": True, "household_erased": True}))
    if held:
        same("a file in use stays for now", Path(held.name).exists(), True)
        held.close()
        s.restart()
    after, _ = snapshot(s)
    on_list = lambda t, r: sharing and (t == "grocery" and r["name"].lower() == "zzsugarcane" or t == "grocery_plan")
    net = lambda t, r: sharing and t == "photos" and r["id"] == own_net
    compare(what, before, after, pts, {"households": {b.hid}, "profiles": {b.pid, kid}, "accounts": {b.aid}},
            lambda t, r: on_list(t, r) or net(t, r) or (t == "photo_votes" and sharing and r["photo_id"] in (want["pic"], b.ids["photos"])),
            {"plan": {"recipe_id", "repeat_id", "note"}, "diary": {"recipe_id", "text", "photo_id", "fridge_id", "fridge_qty", "fridge_row"},
             "photos": {"recipe_id", "shared", "profile_id"}, "recipes": {"cover_photo_id"}, "steps": {"photo_id"},
             "invites": {"made_by"}, "grocery": {"recipe_id", *(("qty", "need") if sharing else ())}, "fridge": {"recipe_id"}, "foods": {"copy_of"}})
    # the title stays only as text: on what others planned and logged, and their own copies. Blank it to look for the rest
    con = s.db()
    kept = [(t, r[0]) for t, c in (("plan", "note"), ("diary", "text")) for r in con.execute(f"SELECT {c} FROM {t} WHERE {c} LIKE ?", (f"%{title}%",))]
    if not {"plan", "diary"} <= {t for t, _ in kept}:
        bad(f"{what}: another household's plan or diary lost the name of the meal: {kept}")
    if con.execute("SELECT 1 FROM plan WHERE household_id=? AND recipe_id IS NULL AND COALESCE(note,'')=''", (other.hid,)).fetchone() or \
            con.execute("SELECT 1 FROM diary WHERE profile_id=? AND recipe_id IS NULL AND COALESCE(text,'')=''", (other.pid,)).fetchone():
        bad(f"{what}: another household has a meal without a name")
    con.execute("PRAGMA secure_delete=ON")
    with con:
        con.execute("UPDATE plan SET note=replace(note, ?, 'gone')", (title,))
        con.execute("UPDATE diary SET text=replace(text, ?, 'gone')", (title,))
        con.execute("UPDATE recipes SET title=replace(title, ?, 'gone') WHERE household_id=?", (title, other.hid))
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    clean(what, s, b, True, [mark, b.email, "NETGONE"])
    same(f"{what}: its device", s.call("GET", "/api/profiles", tok=b.tok), (401, {"detail": "Sign in again."}))
    if not sharing:
        return

    c = other
    plan = s.ok("GET", f"/api/plan?start={want['day']}&end={want['day']}", tok=c.tok)
    same("their planned meal", sorted((p["slot"], p["note"], p["recipe_id"]) for p in plan if p["slot"] in ("Lunch", "Snack")),
         [("Lunch", "gone: with peas", None), ("Snack", "gone", None)])
    v = s.ok("GET", "/api/version", tok=c.tok)["version"]
    for _ in range(3):
        s.ok("GET", "/api/plan?start=2026-01-01&end=2026-12-31", tok=c.tok)
    same("opening the plan changes nothing", s.ok("GET", "/api/version", tok=c.tok)["version"], v)
    s.ok("POST", f"/api/plan/{plan[0]['id']}/made", {}, c.tok)
    copy = s.ok("GET", f"/api/recipes/{want['copy']}", tok=c.tok)
    same("their copy", (copy["cover_photo_id"], {x["photo_id"] for x in copy["steps"]}, "Bake it" in [x["text"] for x in copy["steps"]],
                        len(copy["ingredients"])), (kept_net, {None}, True, 2))
    same("the found picture it shows", s.call("GET", f"/api/photos/{kept_net}/file", tok=c.tok)[0], 200)
    same("their picture of it, now only theirs", (s.call("GET", f"/api/photos/{want['pic']}/file", tok=c.tok)[0],
                                                  s.call("GET", f"/api/photos/{want['pic']}/file", tok=op.tok)[0]), (200, 404))
    s.ok("PUT", f"/api/diary/{want['diary']}", {"servings": 2}, c.tok)
    s.ok("DELETE", f"/api/diary/{want['diary']}", tok=c.tok)
    same("the erased recipe", [s.call("GET", f"/api/recipes/{rid}", tok=t)[0] for t in (c.tok, op.tok, OWNER)], [404] * 3)
    rows_ = {g["name"]: g["qty"] for g in s.ok("GET", "/api/grocery", tok=OWNER)}
    same("the owner's grocery list", (rows_.get("Zzflour"), "zzsugarcane" in {k.lower() for k in rows_}), ("2 cups", False))
    same("food it put in the owner's kitchen stays there", any(f["name"] == "Zzkeepme" for f in s.ok("GET", "/api/fridge", tok=OWNER)), True)


def owners_household(s, other: World):
    """Household 1: the operator can't go, a member can, and it can't be emptied."""
    print("The owner's household", flush=True)
    m = World(s, s.join(s.op.tok, "max@example.com", "MARKMAX"), "MARKMAX")
    con = s.db()
    with con:
        pic = make(con, s, "photos", m, mark="KEPT-food", item_key="zzplum", shared=1, recipe_id=None, caption="")
    con.close()
    for body in ({}, {"erase_household": True}):
        same("an operator", delete(s, s.op, **body), (409, {"detail": "This account runs this Meal Prep server, so it can't be deleted in the app."}))
    same("an operator's preview", bool(s.ok("GET", "/api/auth/delete", tok=s.op.tok)["blocked"]), True)
    before, pts = snapshot(s)
    same("a member of household 1", delete(s, m)[0], 200)
    after, _ = snapshot(s)
    compare("household 1 member", before, after, pts, {"profiles": {m.pid}, "accounts": {m.aid}}, lambda t, r: False,
            {"photos": {"profile_id", "shared"}, "invites": {"made_by"}})
    clean("household 1 member", s, m, False, ["MARKMAX", m.email])
    same("their food picture", after["photos"][(pic,)]["shared"], 0)
    same("the old key deletes no account", [s.call(x, "/api/auth/delete", {"password": "x"}, OWNER)[0] for x in ("GET", "POST")], [401, 401])
    same("an account can't half-delete itself", s.call("DELETE", f"/api/profiles/{other.pid}", tok=other.tok)[0], 409)


def odd_cases(s):
    print("Other cases", flush=True)
    # an account that never got as far as a household
    tok = s.signup("nora@example.com")
    aid = s.ok("GET", "/api/auth/me", tok=tok)["account"]["id"]
    same("no household: preview", s.ok("GET", "/api/auth/delete", tok=tok)["household"], None)
    same("no household: delete", s.call("POST", "/api/auth/delete", {"password": PASSWORD}, tok), (200, {"ok": True, "household_erased": False}))
    con = s.db()
    same("no household: rows", [con.execute(f"SELECT COUNT(*) FROM {t} WHERE {c}=?", (aid,)).fetchone()[0] for t, c in
                                (("accounts", "id"), ("auth_sessions", "account_id"), ("auth_codes", "account_id"), ("invites", "account_id"))], [0] * 4)
    # tries are counted, together with the password change
    tok = s.signup("tess@example.com")
    got = [s.call("POST", "/api/auth/delete", {"password": "wrong"}, tok)[0] for _ in range(6)]
    got += [s.call("POST", "/api/auth/password", {"old": "wrong", "new": "somethinglong"}, tok)[0] for _ in range(4)]
    same("ten wrong passwords, then the right one", (got, s.call("POST", "/api/auth/delete", {"password": PASSWORD}, tok)[0]), ([401] * 10, 429))
    # a household with its own old key: someone in it without an account can still sign in, until the old sign-in is off
    r = s.ok("POST", "/api/households", {"pin": "1234", "name": "Keyed"}, OWNER)
    key = "key:" + r["key"]
    for n in ("Kay", "Kim"):
        t = s.ok("POST", "/api/profiles", {"name": n, "password": "oldpass"}, key)["token"]
    kim = s.ok("POST", "/api/auth/link", {"email": "kim@example.com", "password": PASSWORD}, f"{key}:{t}")["token"]
    look = s.ok("GET", "/api/auth/delete", tok=kim)
    same("old key: the household stays", (look["erases_household"], look["stays_for"]), (False, ["Kay"]))
    # an older backup was put back: the owner deletes the account again, as docs/setup.md says
    zoe = s.household("zoe@example.com", "Zoe")
    me = s.ok("GET", "/api/auth/me", tok=zoe)
    s.stop()
    r = subprocess.run([sys.executable, "-c", f"from server.app import _delete_account; _delete_account({me['account']['id']})"], cwd=ROOT,
                       env=s.env, capture_output=True, text=True, **QUIET)
    same("deleted again by the owner", (r.returncode, f"account {me['account']['id']} deleted" in r.stdout), (0, True))
    s.start()
    same("nothing left of it", [con.execute(f"SELECT COUNT(*) FROM {t} WHERE id=?", (i,)).fetchone()[0] for t, i in (
        ("accounts", me["account"]["id"]), ("profiles", me["profile"]["id"]), ("households", me["household"]["id"]))], [0, 0, 0])

    s.restart(LEGACY_AUTH="0", OPERATOR_EMAILS="nobody@example.com")
    look = s.ok("GET", "/api/auth/delete", tok=kim)
    same("old key off: it goes", (look["erases_household"], look["without_app"]), (True, ["Kay"]))
    look = s.ok("GET", "/api/auth/delete", tok=s.op.tok)
    same("the last account of household 1", (bool(look["blocked"]), delete(s, s.op, erase_household=True)[0]), (True, 409))
    same("kim", delete(s, World(s, kim, "x"), erase_household=True)[0], 200)
    same("household 1 still there", con.execute("SELECT COUNT(*) FROM households WHERE id=1").fetchone()[0], 1)
    con.close()


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__))
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Use an empty folder.")
    with Scratch(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 8772) as s:
        # the owner: the first person of household 1 moves from the old sign-in to an account, and confirms the address
        t = s.ok("POST", "/api/login", {"name": "Olive", "password": "oldpass"}, OWNER)["token"]
        op = s.ok("POST", "/api/auth/link", {"email": OPERATOR, "password": PASSWORD}, f"{OWNER}:{t}")["token"]
        con = s.db()
        with con:
            con.execute("UPDATE accounts SET email_verified_at='2026-01-01' WHERE email=?", (OPERATOR,))
        s.op = World(s, op, "OWNER")
        s.ok("POST", "/api/profiles", {"name": "Otto", "password": "oldpass"}, OWNER)  # someone still on the old sign-in
        other = World(s, s.household("cleo@example.com", "Cleo"), "OTHERS")
        with con:
            fill(con, s, s.op)
            fill(con, s, other)
        con.close()
        member_leaves(s, other)
        household_goes(s, other, sharing=False)
        household_goes(s, other, sharing=True)
        owners_household(s, other)
        odd_cases(s)
    sys.exit(report(problems, "Nothing of them is left, and nobody else's data changed more than it had to."))


if __name__ == "__main__":
    main()
