"""A throwaway server for the checks in this folder: its own data folder and port, never the live one.

    with Scratch(folder, 8771, KEEP_BACKUPS="7") as s:
        status, answer = s.call("GET", "/api/household", tok=OWNER)

Settings the real .env may hold are given empty, so it can't fill them in: no mail server, no remote, no paid API.

To try something out by hand:  venv\\Scripts\\python.exe tools\\scratch_server.py <scratch folder> [port, default 8771]
It says how to sign in, and runs until Ctrl+C.
"""
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPERATOR = "operator@example.com"
OWNER = "owner"  # as a `tok`: the operator's account, Olive in household 1 (Scratch.owner makes it when it is first needed)
OLD = "key:test-legacy"  # as a `tok`: what a device sends that still has the sign-in from before accounts
PASSWORD = "longpassword1"
# how the checks start other programs: no window, and out of the way of whatever the PC is being used for
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name == "nt" else {}
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000" "1f15c4890000000d49444154789c6360606060000000050001a5f64540"
                    "0000000049454e44ae426082")


def scratch_env(folder: Path, **more) -> dict:
    """The environment for a test process: everything the real .env could point at something real is overridden."""
    folder = Path(folder).resolve()
    if folder == ROOT or ROOT / "data" in (folder, *folder.parents):
        sys.exit("Give a scratch folder, not the real data folder.")
    env = {**os.environ, "MEALPREP_DATA_DIR": str(folder), "ADMIN_PIN": "1234", "OPERATOR_EMAILS": OPERATOR,
           "AUTO_PHOTOS": "0", "API_DOCS": "1", "BACKUP_DIR": str(folder / "backups"), "RCLONE_CONFIG": str(folder / "rclone.conf"),
           "PYTHONUNBUFFERED": "1", "OFF_BASE": "http://127.0.0.1:9"}  # nobody there: barcodes never ask the real Open Food Facts
    # API_KEY and LEGACY_AUTH: settings of the old sign-in that a real .env can still have
    for k in ("ANTHROPIC_API_KEY", "GITHUB_TOKEN", "GIST_ID", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM",
              "SMTP_PORT", "SMTP_TLS", "RCLONE_REMOTE", "API_KEY", "LEGACY_AUTH", "REQUIRE_EMAIL_VERIFY", "SIGNUP", "KEEP_BACKUPS",
              "ALLOWED_ORIGINS", "PHOTO_CAP_MB", "GOOGLE_MAPS_KEY", "FDC_API_KEY"):
        env[k] = ""
    del env["ALLOWED_ORIGINS"]
    return {**env, **{k: str(v) for k, v in more.items()}}


class Scratch:
    def __init__(self, folder, port: int = 8771, app: str = "server.app:app", **env):
        """app: what uvicorn runs, for a check that puts something in the place of a part of the server."""
        if int(port) == 8770:
            sys.exit("8770 is the live server's port.")
        self.folder, self.port, self.env = Path(folder).resolve(), int(port), scratch_env(Path(folder), **env)
        self.base, self.proc, self.app = f"http://127.0.0.1:{self.port}", None, app
        self.owner_email, self._owner = OPERATOR, None

    def start(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        try:
            urllib.request.urlopen(self.base + "/health", timeout=1)
            sys.exit(f"Something already answers on port {self.port}. Use another port.")
        except OSError:
            pass
        self.log = open(self.folder / "server.out", "a", encoding="utf-8")
        self.proc = subprocess.Popen([sys.executable, "-m", "uvicorn", self.app, "--port", str(self.port)], cwd=ROOT,
                                     env=self.env, stdout=self.log, stderr=subprocess.STDOUT, **QUIET)
        for _ in range(100):
            try:
                urllib.request.urlopen(self.base + "/health", timeout=1)
                return self
            except OSError:
                if self.proc.poll() is not None:
                    break
                time.sleep(0.2)
        self.stop()
        sys.exit(f"The test server didn't start; see {self.folder / 'server.out'}")

    def stop(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait(20)
            self.log.close()
            self.proc = None

    __enter__ = start

    def __exit__(self, *_):
        self.stop()

    def restart(self, **env):
        self.stop()
        self.env.update({k: str(v) for k, v in env.items()})
        return self.start()

    # ---- requests. tok: an account's token, OWNER, or 'key:<key>[:<person token>]' = what a device from before accounts sends
    def call(self, method, path, body=None, tok=None, data=None, ctype="application/json", headers=None):
        h = {"Content-Type": ctype, **(headers or {})}
        if tok == OWNER:
            tok = self.owner()
        if tok and tok.startswith("key:"):
            _, h["X-API-Key"], *person = tok.split(":")
            if person:
                h["X-Person-Token"] = person[0]
        elif tok:
            h["Authorization"] = "Bearer " + tok
        if body is not None:
            data = json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, raw

    def ok(self, method, path, body=None, tok=None, **kw):
        s, r = self.call(method, path, body, tok, **kw)
        if s != 200:
            raise AssertionError(f"{method} {path} -> {s} {str(r)[:300]}")
        return r

    def upload(self, tok, content: bytes = PNG, **fields) -> int:
        b = uuid.uuid4().hex
        parts = "".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items())
        head = f'{parts}--{b}\r\nContent-Disposition: form-data; name="file"; filename="x.png"\r\nContent-Type: image/png\r\n\r\n'
        return self.ok("POST", "/api/photos", tok=tok, data=head.encode() + content + f"\r\n--{b}--\r\n".encode(),
                       ctype=f"multipart/form-data; boundary={b}")["id"]

    # ---- people
    def owner(self, read_code=None) -> str:
        """The owner's token. The first time, a new server is set up as docs/setup.md says: the first account is the
        operator's, needs no invite, confirms its address with the code (read_code: how to get it, else from mail.log), and
        its household is number 1."""
        if self._owner:
            return self._owner
        tok = self.ok("POST", "/api/auth/signup", {"email": self.owner_email, "password": PASSWORD})["token"]
        self.ok("POST", "/api/auth/verify/send", {}, tok)
        self.ok("POST", "/api/auth/verify", {"code": (read_code or self.mailed_code)()}, tok)
        if self.ok("POST", "/api/household", {"name": "Olive"}, tok)["household"]["id"] != 1:
            raise AssertionError("the owner's household isn't household 1")
        self._owner = tok
        return tok

    def mailed_code(self) -> str:
        """The last code in mail.log. The server writes it in the background, so it can take a moment."""
        for _ in range(100):
            log = self.folder / "mail.log"
            codes = re.findall(r"\b(\d{6})\b", log.read_text(encoding="utf-8")) if log.exists() else []
            if codes:
                return codes[-1]
            time.sleep(0.1)
        raise AssertionError("no code in mail.log")

    def signup(self, email: str, **more) -> str:
        """A new account, with an invite from the owner's household unless `code` is given; its token."""
        code = more.pop("code", None) or self.ok("POST", "/api/household/invites", {}, OWNER)["code"]
        with self.db() as con:  # sign-ups are limited per address
            con.execute("DELETE FROM rate_limits WHERE key LIKE 'signup-%' OR key LIKE 'hh-start-%'")
        con.close()
        return self.ok("POST", "/api/auth/signup", {"email": email, "password": PASSWORD, "code": code, **more})["token"]

    def household(self, email: str, name: str, **more) -> str:
        tok = self.signup(email)
        self.ok("POST", "/api/household", {"name": name, **more}, tok)
        return tok

    def join(self, host: str, email: str, name: str) -> str:
        """A new account that joins `host`'s household with an invite from them."""
        return self.join_with(self.ok("POST", "/api/household/invites", {}, host)["code"], email, name)

    def join_with(self, code: str, email: str, name: str) -> str:
        tok = self.signup(email, code=code)
        self.ok("POST", "/api/invites/join", {"code": code, "name": name}, tok)
        return tok

    def db(self) -> sqlite3.Connection:
        """The scratch database itself. As a context manager it commits; close() it for reading."""
        con = sqlite3.connect(self.folder / "mealprep.db", timeout=20)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA secure_delete=ON")  # as the server does
        return con


def report(problems: list[str], done: str) -> int:
    for p in problems:
        print("PROBLEM:", p)
    print(f"{len(problems)} problem(s)." if problems else done)
    return 1 if problems else 0


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    with Scratch(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 8771) as s:
        status, _ = s.call("POST", "/api/auth/login", {"email": OPERATOR, "password": PASSWORD})
        if status != 200:  # a new folder
            s.owner()
        print(f"http://localhost:{s.port}/app/  Email {OPERATOR}, password {PASSWORD}. Codes: {s.folder / 'mail.log'}. Ctrl+C stops it.", flush=True)
        try:
            s.proc.wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
