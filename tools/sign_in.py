"""Sign this PC's tools (nutrition_audit.py, import_sheet.py, the nutrition-audit skill) in to Meal Prep, as any device does.

    venv\\Scripts\\python.exe tools\\sign_in.py          asks for your email and password (the password isn't kept)
    venv\\Scripts\\python.exe tools\\sign_in.py --out    signs the tools out

Needed once, when the old household key (API_KEY) is turned off with LEGACY_AUTH=0; until then the tools use that key.
Use the operator's account: only that one may change shared foods and the starter library. The sign-in shows as
"PC tools" in Settings > You > Devices, where it can be ended too, and lasts 180 days after its last use. It is kept in
data\\tool-sign-in.json, which is not in git or in the backup. --base http://localhost:8771 is for a test server.

In a script:  sys.path.insert(0, r"<the repo>\\tools"); from sign_in import headers, base_url
"""
import argparse
import getpass
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class NotSignedIn(Exception):
    pass


def setting(name: str, default: str = "") -> str:
    """From the environment, else from .env, as the server reads it."""
    if name in os.environ:
        return os.environ[name].strip() or default
    try:
        for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k.strip() == name:
                return v.strip().strip('"').strip("'") or default
    except OSError:
        pass
    return default


def base_url() -> str:
    return f"http://localhost:{setting('PORT', '8770')}"


def _file() -> Path:
    return Path(setting("MEALPREP_DATA_DIR") or ROOT / "data") / "tool-sign-in.json"


def _kept() -> dict:
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _keep(base: str, token: str | None) -> None:
    kept = {k: v for k, v in _kept().items() if k != base}
    if token:
        kept[base] = token
    if kept:
        _file().write_text(json.dumps(kept), encoding="utf-8")
    else:
        _file().unlink(missing_ok=True)


def headers(base: str = "") -> dict:
    """What to send with each request to the server at `base` (the live one unless given): this PC's sign-in for that very
    server, else the old household key while it works."""
    token = _kept().get((base or base_url()).rstrip("/"))
    if token:
        return {"Authorization": "Bearer " + token}
    if setting("API_KEY") and setting("LEGACY_AUTH", "1") != "0":
        return {"X-API-Key": setting("API_KEY")}
    raise NotSignedIn("the tools on this PC aren't signed in. Run  venv\\Scripts\\python.exe tools\\sign_in.py  once.")


def _post(base: str, path: str, body: dict, head: dict) -> dict:
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **head})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _sign_out(base: str) -> None:
    token = _kept().get(base)
    if token:
        try:
            _post(base, "/api/auth/logout", {}, {"Authorization": "Bearer " + token})
        except OSError:  # ended already, or the server is off: then it ends by itself
            pass
    _keep(base, None)


def main() -> int:
    ap = argparse.ArgumentParser(description="Sign this PC's tools in to Meal Prep.")
    ap.add_argument("--out", action="store_true", help="sign the tools out")
    ap.add_argument("--base", default=base_url(), help="another server, for tests")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    if a.out:
        _sign_out(base)
        print("The tools on this PC are signed out.")
        return 0
    email = input("Email: ").strip()
    password = getpass.getpass("Password (not shown): ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\r\n")
    try:
        me = _post(base, "/api/auth/login", {"email": email, "password": password, "label": "PC tools"}, {})
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read())["detail"]
        except (ValueError, KeyError):
            why = f"the server answered {e.code}"
        print(f"Not signed in: {why}")
        return 1
    except OSError as e:
        print(f"Not signed in: can't reach the server at {base} ({getattr(e, 'reason', e)}). Is MealPrepAPI running?")
        return 1
    _sign_out(base)  # the sign-in kept before, if any
    _keep(base, me["token"])
    print("Signed in. The tools on this PC use this account now.")
    if not me["household"]:
        print("But this account isn't in a household yet, so they can't do anything. Finish signing up in the app.")
    elif not me["account"]["operator"]:
        print("This isn't the operator's account (OPERATOR_EMAILS, with the email confirmed), so the tools can't change shared "
              "foods or the starter library.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
