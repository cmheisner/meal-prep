"""Is it safe yet to turn off the old sign-in (household key + name) with LEGACY_AUTH=0 in .env?

    venv\\Scripts\\python.exe tools\\legacy_check.py [--without-app N]

Only reads: the database, and the settings in .env. Safe on the live PC while the server runs. Prints counts and yes or no,
never names, emails or keys. --without-app N: that many people in your household don't use the app at all (a child, say),
so they need no account. Exit code 0 = yes, 1 = not yet. The steps around it are in docs/setup.md, "Turning off the old key".
"""
import argparse
import sqlite3
import sys
from pathlib import Path

from sign_in import NotSignedIn, headers, setting

ROOT = Path(__file__).resolve().parent.parent


def many(n: int, one: str, more: str = "") -> str:
    return f"{n} {one if n == 1 else more or one + 's'}"


def main() -> int:
    ap = argparse.ArgumentParser(description="Is it safe yet to turn off the old sign-in?")
    ap.add_argument("--without-app", type=int, default=0, metavar="N", help="people in your household who don't use the app")
    a = ap.parse_args()
    db = Path(setting("MEALPREP_DATA_DIR") or ROOT / "data") / "mealprep.db"
    if not db.exists():
        print(f"There's no database at {db}.")
        return 1
    con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True, timeout=20)
    con.execute("PRAGMA query_only=ON")
    n = lambda sql, *args: con.execute(sql, args).fetchone()[0]
    bad, look = [], []

    def line(ok: bool, text: str, why_not: str = "") -> None:
        print(f"  [{'ok' if ok else 'NO'}]   {text}")
        if not ok:
            bad.append(why_not or text)

    def note(ok: bool, text: str) -> None:
        print(f"  [{'ok' if ok else 'look'}] {text}" if not ok else f"  [ok]   {text}")
        if not ok:
            look.append(text)

    # someone who signs in the old way: no account, but a password of their own or a device signed in
    old_way = "p.account_id IS NULL AND (p.pass_hash<>'' OR EXISTS (SELECT 1 FROM sessions s WHERE s.profile_id=p.id))"
    try:
        total, linked = n("SELECT COUNT(*) FROM profiles WHERE household_id=1"), n(
            "SELECT COUNT(*) FROM profiles WHERE household_id=1 AND account_id IS NOT NULL")
        still = n(f"SELECT COUNT(*) FROM profiles p WHERE p.household_id=1 AND {old_way}")
        others = n(f"SELECT COUNT(*) FROM profiles p WHERE p.household_id<>1 AND {old_way}")
        key_only = n("SELECT COUNT(*) FROM households h WHERE h.id<>1 AND h.key_hash<>'' AND NOT EXISTS "
                     "(SELECT 1 FROM profiles p WHERE p.household_id=h.id AND p.account_id IS NOT NULL)")
        emails = [e.strip().lower() for e in setting("OPERATOR_EMAILS").split(",") if e.strip()]
        marks = ",".join("?" * len(emails))
        op = n(f"SELECT COUNT(*) FROM accounts WHERE email IN ({marks})", *emails)
        op_ok = n(f"SELECT COUNT(*) FROM accounts a JOIN profiles p ON p.account_id=a.id WHERE a.email IN ({marks}) "
                  "AND a.email_verified_at IS NOT NULL", *emails)
        accounts, confirmed = n("SELECT COUNT(*) FROM accounts"), n("SELECT COUNT(*) FROM accounts WHERE email_verified_at IS NOT NULL")
    except sqlite3.OperationalError as e:
        print("The database couldn't be read, or is from before accounts: update, restart MealPrepAPI and try again."
              f" ({e})")
        return 1
    finally:
        con.close()

    off = setting("LEGACY_AUTH", "1") == "0"
    print("The old sign-in is set to off already (LEGACY_AUTH=0).\n" if off else "The old sign-in is on.\n")
    never = total - linked - still
    print("Your household")
    line(still == 0, f"{linked} of {many(total, 'person', 'people')} sign in with an email",
         f"{many(still, 'person', 'people')} in your household still sign{'s' if still == 1 else ''} in the old way: Settings > You > Use an email sign-in")
    if never:
        line(never <= a.without_app, f"{many(never, 'person has', 'people have')} never signed in and {'has' if never == 1 else 'have'} no account",
             f"{many(never, 'person', 'people')} in your household never signed in. If they will use the app, they sign in once and move over first; "
             f"if they never will, run this again with --without-app {never}")
    print("Other households")
    line(others == 0 and key_only == 0, "nobody depends on an old key" if not (others or key_only) else "someone still depends on an old key",
         f"{many(others, 'person', 'people')} in other households sign{'s' if others == 1 else ''} in the old way, and "
         f"{many(key_only, 'household')} {'has' if key_only == 1 else 'have'} only an old key: they move over first (Settings > You), or you remove the household")
    print("You, the owner")
    line(bool(emails), "OPERATOR_EMAILS is set in .env", "OPERATOR_EMAILS isn't set in .env, so nobody could manage the shared foods, recipes and households")
    if emails:
        line(op > 0, "that email has an account", "No account has the email in OPERATOR_EMAILS: move over with it, or correct it and restart MealPrepAPI")
    if op:
        line(op_ok > 0, "its email is confirmed", "The owner's email isn't confirmed: Settings > You > Confirm my email")
    note(bool(setting("ADMIN_PIN")), "ADMIN_PIN is set" if setting("ADMIN_PIN") else "ADMIN_PIN isn't set: households and scanning devices can't be managed")
    print("After that")
    note(bool(setting("SMTP_HOST")), "email is set up, so a forgotten password can be reset" if setting("SMTP_HOST")
         else "email isn't set up: the code for a forgotten password only lands in data\\mail.log on this PC")
    if accounts:
        note(confirmed == accounts, f"{confirmed} of {many(accounts, 'email')} confirmed" + (
            "" if confirmed == accounts else ": a typing mistake in the others would show only when they forget their password"))
    try:
        tools = "Authorization" in headers()
    except NotSignedIn:
        tools = False
    note(tools, "this PC's tools are signed in" if tools else "this PC's tools (nutrition audit, importer) still use the old key: run tools\\sign_in.py once")

    if bad:
        print(f"\nNOT {'GOOD: it is off already, but' if off else 'YET.'} First:")
        for b in bad:
            print(f"  - {b}")
        if off:
            print("  Set LEGACY_AUTH=1 and restart MealPrepAPI until that is done.")
        return 1
    print("\nYES. " + ("Everyone can sign in without the old key." if off else "You can set LEGACY_AUTH=0 in .env and restart MealPrepAPI.")
          + (" The lines marked [look] don't stop you." if look else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
