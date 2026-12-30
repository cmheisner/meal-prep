"""A new password for an account, set on this PC: the way back in when "Forgot your password?" in the app can't help, because
no email arrives. Whoever can run this on the PC can read the database anyway, so it asks for nothing else.

    venv\\Scripts\\python.exe tools\\set_password.py you@example.com

It asks for the new password twice, without showing it; it is never printed or written down, only its hash is kept. Every
device of that account is signed out, this PC's tools too (tools\\sign_in.py signs them in again). The server can keep running.
"""
import getpass
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import passwords  # noqa: E402
from sign_in import setting  # noqa: E402


def database() -> Path:
    return Path(setting("MEALPREP_DATA_DIR") or ROOT / "data") / "mealprep.db"


def open_db(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=rw", uri=True, timeout=20)  # rw: never makes a new, empty one
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA secure_delete=ON")  # as the server does
    return con


def set_password(con: sqlite3.Connection, email: str, password: str) -> None:
    """The new password for this account: its devices are signed out, codes sent to it stop working, and wrong tries before
    this don't count any more. ValueError says why not."""
    if why := passwords.problem(password):
        raise ValueError(why)
    email, stored = email.strip().lower(), passwords.make(password)
    with con:  # all of it, or nothing
        a = con.execute("SELECT id FROM accounts WHERE email=?", (email,)).fetchone()
        if not a:
            raise ValueError("There's no account with that email here.")
        con.execute("UPDATE accounts SET pass_hash=? WHERE id=?", (stored, a[0]))
        con.execute("DELETE FROM auth_sessions WHERE account_id=?", (a[0],))
        con.execute("DELETE FROM auth_codes WHERE account_id=?", (a[0],))
        con.execute("DELETE FROM rate_limits WHERE key IN (?, ?)", (f"login-email:{email}", f"pw-account:{a[0]}"))


def main() -> int:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        print(__doc__)
        return 2
    if not database().exists():
        print(f"There's no database at {database()}.")
        return 1
    con = open_db(database())
    try:
        if not con.execute("SELECT 1 FROM accounts WHERE email=?", (sys.argv[1].strip().lower(),)).fetchone():
            print("There's no account with that email here.")
            return 1
        new = getpass.getpass("New password (not shown): ")
        if getpass.getpass("Once more: ") != new:
            print("Those two aren't the same. Nothing changed.")
            return 1
        set_password(con, sys.argv[1], new)
    except ValueError as e:
        print(f"{e} Nothing changed.")
        return 1
    finally:
        con.close()
    print("The new password is set. Sign in with it in the app; every device was signed out, and this PC's tools too.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
