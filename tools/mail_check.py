"""Email: check server/mailer.py and the whole code flow against a made-up mail server on this PC. Nothing goes outside.

    venv\\Scripts\\python.exe tools\\mail_check.py <empty scratch folder> [port, default 8773]

Needs openssl (Git for Windows has it) to make throwaway certificates.
"""
import base64
import email
import email.policy
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scratch_server import OPERATOR, PASSWORD, QUIET, Scratch, report  # noqa: E402

USER, APP_PASSWORD = "sender@example.com", "abcdefghijklmnop"
problems: list[str] = []


def same(what, got, want):
    print(("  ok  " if got == want else "  !!  ") + what, flush=True)
    if got != want:
        problems.append(f"{what}: {str(got)[:400]} instead of {str(want)[:400]}")


def certificates(folder: Path) -> None:
    """A made-up authority, and certificates signed by it for localhost and for another name."""
    exe = shutil.which("openssl") or next((p for p in (r"C:\Program Files\Git\usr\bin\openssl.exe",
                                                       r"C:\Program Files\Git\mingw64\bin\openssl.exe") if Path(p).exists()), None)
    if not exe:
        sys.exit("openssl not found: nothing checked.")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "o.cnf").write_text("[req]\ndistinguished_name=dn\n[dn]\n")

    def run(*a):
        subprocess.run([exe, *a], cwd=folder, check=True, capture_output=True, env={**os.environ, "OPENSSL_CONF": str(folder / "o.cnf")}, **QUIET)

    run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-keyout", "ca.key", "-out", "ca.pem", "-subj", "/CN=Test CA",
        "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign", "-addext", "subjectKeyIdentifier=hash")
    for n, host in (("good", "localhost"), ("other", "mail.example.org")):
        (folder / "x.cnf").write_text(f"basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
                                      f"extendedKeyUsage=serverAuth\nsubjectAltName=DNS:{host}\nsubjectKeyIdentifier=hash\n"
                                      "authorityKeyIdentifier=keyid\n")
        run("req", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{n}.key", "-out", "x.csr", "-subj", f"/CN={host}")
        run("x509", "-req", "-in", "x.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-days", "2", "-out", f"{n}.pem",
            "-extfile", "x.cnf")


class FakeSMTP:
    """A mail server that takes everything, or goes wrong in the way `mode` says."""

    def __init__(self, certs: Path, mode="ok", cert="good", direct_tls=False):
        self.mode, self.mails, self.heard, self.plain_login, self.tries = mode, [], [], False, 0
        self.direct = direct_tls
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(certs / f"{cert}.pem", certs / f"{cert}.key")
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(c,), daemon=True).start()

    def close(self):
        self.sock.close()

    def _one(self, c):
        try:
            self._talk(c)
        except (OSError, ssl.SSLError):
            pass
        finally:
            c.close()

    def _talk(self, c):
        self.tries += 1
        c.settimeout(10)
        if self.mode == "silent":
            time.sleep(6)
            return
        tls = self.direct
        if tls:
            c = self.ctx.wrap_socket(c, server_side=True)
        if self.mode == "busy" and self.tries == 1:
            return c.sendall(b"421 too busy, come back later\r\n")
        c.sendall(b"220 fake\r\n")
        f = c.makefile("rb")
        say = lambda t: c.sendall(t.encode() + b"\r\n")
        while line := f.readline().decode(errors="replace").strip():
            self.heard.append(line)
            cmd = line.split(" ")[0].upper()
            if cmd == "EHLO":
                ext = [] if tls or self.mode == "no-starttls" else ["STARTTLS"]
                say("\r\n".join(["250-fake", *(f"250-{e}" for e in ext), "250 AUTH PLAIN"]))
            elif cmd == "STARTTLS":
                if self.mode == "starttls-refused":
                    say("454 TLS not available")
                    continue
                say("220 go")
                c = self.ctx.wrap_socket(c, server_side=True)
                f, tls = c.makefile("rb"), True
            elif cmd == "AUTH":
                self.plain_login |= not tls
                got = base64.b64decode(line.split(" ")[2]).decode().split("\0")
                if self.mode == "app-password":
                    say("534 5.7.9 Application-specific password required")
                else:
                    say("235 ok" if got[1:] == [USER, APP_PASSWORD] else "535 5.7.8 Username and Password not accepted")
            elif cmd == "MAIL":
                say("250 ok")
            elif cmd == "RCPT":
                say("550 no such user" if self.mode == "bad-address" else "250 ok")
            elif cmd == "DATA":
                say("354 go")
                body = b""
                while (x := f.readline()) not in (b".\r\n", b""):
                    body += x
                if self.mode == "blocked":
                    say("550 5.7.1 blocked, looks like spam")
                    continue
                self.mails.append(email.message_from_bytes(body, policy=email.policy.default))
                say("250 taken")
            elif cmd == "QUIT":
                return say("221 bye")
            else:
                say("250 ok")

    def wait(self, n, seconds=8):
        """The n-th message (from 1), or None."""
        for _ in range(int(seconds * 20)):
            if len(self.mails) >= n:
                return self.mails[n - 1]
            time.sleep(0.05)
        return None


def mailer_alone(folder: Path, certs: Path):
    """Every way it can go: what the operator is told, and that no secret gets into the words or the log."""
    print("The mailer", flush=True)
    os.environ.update(SSL_CERT_FILE=str(certs / "ca.pem"), SMTP_HOST="localhost", SMTP_USER=USER, SMTP_PASSWORD="abcd efgh ijkl mnop",
                      SMTP_TLS="starttls", SMTP_FROM="")
    from server import mailer

    mailer.TIMEOUT, mailer.RETRY_WAIT = 2, 0.1
    log = folder / "mail.log"

    def attempt(mode="ok", want="", host="localhost", port=None, env=None, tries=1, **kw):
        fake = FakeSMTP(certs, mode, **kw)
        old = {k: os.environ.get(k, "") for k in (env or {})}
        os.environ.update(SMTP_HOST=host, SMTP_PORT=str(port or fake.port), **(env or {}))
        log.unlink(missing_ok=True)
        mailer._send("someone@example.com", "Your Meal Prep code", "Use this code to reset your password: 654321", folder)
        os.environ.update(old, SMTP_HOST="localhost")
        text = log.read_text(encoding="utf-8") if log.exists() else ""
        name = f"{mode} {kw or ''} {env or ''}".strip()
        same(f"{name}: told why", (want.lower() in text.lower()) if want else text == "", True)
        same(f"{name}: no code, password or whole address in the log",
             [x for x in ("654321", "someone@", "abcd", APP_PASSWORD, "s3cret") if x in text], [])
        same(f"{name}: sent", len(fake.mails), 0 if want else 1)
        same(f"{name}: password only over TLS, times tried", (fake.plain_login, fake.tries), (False, tries))
        fake.close()
        return fake, text

    fake, _ = attempt()
    m = fake.mails[0]
    same("From", m["From"], "Meal Prep <sender@example.com>")
    same("Date and Message-ID", (m["Date"].datetime.tzinfo is not None, bool(re.fullmatch(r"<\S+@example\.com>", m["Message-ID"]))), (True, True))
    pc = socket.gethostname().lower()
    same("this PC's name isn't in it", pc in (str(m) + " ".join(fake.heard)).lower(), False)
    same("the text", m.get_content().strip(), "Use this code to reset your password: 654321")
    attempt(direct_tls=True, env={"SMTP_TLS": "ssl"})
    fake, _ = attempt(env={"SMTP_FROM": "Kitchen <kitchen@example.com>"})
    same("a name of your own in SMTP_FROM", fake.mails[0]["From"], "Kitchen <kitchen@example.com>")
    attempt("busy", tries=2)
    attempt("no-starttls", "offers no encryption")
    attempt("starttls-refused", "refused encryption", tries=2)
    attempt(want="certificate isn't valid", cert="other")
    os.environ["SSL_CERT_FILE"] = str(certs / "other.pem")
    attempt(want="certificate isn't valid")  # signed by nobody this PC trusts
    os.environ["SSL_CERT_FILE"] = str(certs / "ca.pem")
    attempt(want="refused the user name or password", env={"SMTP_PASSWORD": "s3cret-wrong"})
    attempt("app-password", "wants an app password")
    attempt("bad-address", "refused the address s...@example.com")
    attempt("blocked", "refused the message")
    attempt("silent", "broke off, or the server stopped answering", tries=2)
    attempt(want="no secure connection", env={"SMTP_TLS": "ssl"})
    s = socket.create_server(("127.0.0.1", 0))
    dead = s.getsockname()[1]
    s.close()
    attempt(want="port", port=dead, tries=0)
    attempt(want="can't find", host="no-such-host.invalid", tries=0)
    attempt(want="starttls, ssl or none", env={"SMTP_TLS": "yes"}, tries=0)
    attempt(want="unprotected", host="mail.invalid", env={"SMTP_TLS": "none"}, tries=0)

    print("The test command", flush=True)
    fake = FakeSMTP(certs)

    def cli(*args, **env):
        r = subprocess.run([sys.executable, str(ROOT / "server" / "mailer.py"), *args], capture_output=True, text=True, cwd=folder,
                           env={**os.environ, "SMTP_PORT": str(fake.port), **env}, **QUIET)
        out = r.stdout + r.stderr
        same("  no password and no trace of the program", [x for x in ("abcd", APP_PASSWORD, "s3cret", "Traceback") if x in out], [])
        return r.returncode, out

    code, out = cli("me@example.com")
    same("it worked", (code, "SENT. The mail server took" in out, len(fake.mails)), (0, True, 1))
    code, out = cli("me@example.com", SMTP_PASSWORD="s3cret")
    same("wrong password", (code, "NOT SENT" in out, "app password" in out), (1, True, True))
    code, out = cli("me@example.com", SMTP_HOST="")
    same("not set up", (code, "SMTP_HOST isn't set" in out), (1, True))
    same("no address", cli()[0], 1)
    fake.close()

    os.environ.update(SMTP_HOST="", SMTP_PORT="")
    from datetime import datetime, timedelta
    old = (datetime.now() - timedelta(days=8)).isoformat(timespec="seconds")
    log.write_text(f"[{old}] TO old@example.com | Your Meal Prep code | Use 111111\n\nIt works for 15 minutes.\n", encoding="utf-8")
    mailer._send("someone@example.com", "Your Meal Prep code", "Use 654321\n\nIt works", folder)
    text = log.read_text(encoding="utf-8")
    same("without SMTP: the code is in mail.log, on one line, and old ones are gone",
         ("654321" in text, text.count("\n"), "111111" in text or "15 minutes" in text), (True, 1, False))


def code_in(m) -> str:
    return re.search(r"\b(\d{6})\b", m.get_content()).group(1) if m else "none"


def whole_flow(folder: Path, certs: Path, port: int):
    print("The code flow", flush=True)
    fake = FakeSMTP(certs)
    env = dict(SMTP_HOST="localhost", SMTP_PORT=fake.port, SMTP_USER=USER, SMTP_PASSWORD="abcd efgh ijkl mnop", SMTP_TLS="starttls",
               SSL_CERT_FILE=certs / "ca.pem", OPERATOR_EMAILS=f"first@example.com,{OPERATOR}")
    n = 0
    with Scratch(folder / "srv", port, **env) as s:
        s.owner_email = "first@example.com"  # sets the server up, with a code by mail. OPERATOR has no account until later
        s.owner(lambda: code_in(fake.wait(1)))
        same("the first account confirms its address", [m["To"] for m in fake.mails], ["first@example.com"])
        fake.mails.clear()
        ann = s.household("ann@example.com", "Ann")
        same("no confirmation asked: sign-up sends nothing", fake.wait(1, 1), None)
        login = lambda e, p: s.call("POST", "/api/auth/login", {"email": e, "password": p})[0]
        # forgotten password
        a, b = s.call("POST", "/api/auth/forgot", {"email": "ann@example.com"}), s.call("POST", "/api/auth/forgot", {"email": "nobody@example.com"})
        same("forgot: same answer for any address", a, b)
        m = fake.wait(1)
        same("one message, to her", (len(fake.mails), m and m["To"]), (1, "ann@example.com"))
        reset = lambda c, e="ann@example.com": s.call("POST", "/api/auth/reset", {"email": e, "code": c, "password": "newpassword1"})
        same("a wrong code", reset("000000" if code_in(m) != "000000" else "111111")[0], 400)
        same("the code", reset(code_in(m))[0], 200)
        same("the code again", reset(code_in(m))[0], 400)
        same("old password, new password, old device", (login("ann@example.com", PASSWORD), login("ann@example.com", "newpassword1"),
                                                        s.call("GET", "/api/auth/me", tok=ann)[0]), (401, 200, 401))
        same("the address counts as confirmed", s.ok("POST", "/api/auth/login", {"email": "ann@example.com", "password": "newpassword1"})["account"]["email_verified"], True)
        # confirming an address
        bob = s.household("bob@example.com", "Bob")
        s.ok("POST", "/api/auth/verify/send", {}, bob)
        m = fake.wait(2)
        same("verify: a wrong code, the code", (s.call("POST", "/api/auth/verify", {"code": "12"}, bob)[0], s.call("POST", "/api/auth/verify", {"code": code_in(m)}, bob)[0]), (400, 200))
        # a code sent to the old address must not confirm the new one (that is how a stranger could become the operator)
        eve = s.household("eve@example.com", "Eve")
        s.ok("POST", "/api/auth/verify/send", {}, eve)
        s.ok("POST", "/api/auth/forgot", {"email": "eve@example.com"})
        fake.wait(4)
        mine = {("verify" if "confirm" in x.get_content() else "reset"): code_in(x) for x in fake.mails[2:4]}
        s.ok("POST", "/api/auth/email", {"email": OPERATOR, "password": PASSWORD}, eve)
        same("change email: old codes are dead", (s.call("POST", "/api/auth/verify", {"code": mine["verify"]}, eve)[0], reset(mine["reset"], OPERATOR)[0]), (400, 400))
        me = s.ok("GET", "/api/auth/me", tok=eve)["account"]
        same("she is not the operator", (me["email_verified"], me["operator"]), (False, False))
        s.ok("POST", "/api/auth/verify/send", {}, eve)
        m = fake.wait(5)
        same("the new code goes to the new address", m and m["To"], OPERATOR)
        s.ok("POST", "/api/auth/email", {"email": "eve@example.com", "password": PASSWORD}, eve)
        same("a taken address", s.call("POST", "/api/auth/email", {"email": "bob@example.com", "password": PASSWORD}, eve)[0], 409)

        print("With REQUIRE_EMAIL_VERIFY=1", flush=True)
        invite = s.ok("POST", "/api/household/invites", {}, bob)["code"]
        s.restart(REQUIRE_EMAIL_VERIFY="1")
        n = len(fake.mails)
        cat = s.signup("cat@example.co", code=invite)  # a typing mistake in the address
        same("an invited sign-up gets a code", (fake.wait(n + 1) or {})["To"], "cat@example.co")
        s.ok("POST", "/api/invites/join", {"code": invite, "name": "Cat"}, cat)
        same("nothing opens before it is confirmed", [s.call("GET", x, tok=cat) for x in ("/api/diary", "/api/version")], [(412, {"detail": "verify_email"})] * 2)
        s.ok("POST", "/api/auth/email", {"email": "cat@example.com", "password": PASSWORD}, cat)
        m = fake.wait(n + 2)
        same("the corrected address gets one", m and m["To"], "cat@example.com")
        s.ok("POST", "/api/auth/verify", {"code": code_in(m)}, cat)
        same("then it opens", s.call("GET", "/api/version", tok=cat)[0], 200)
        olive = s.join(bob, OPERATOR, "Olive")
        m = fake.wait(n + 3)
        same("an operator's address has to be confirmed too", (m and m["To"], s.call("GET", "/api/version", tok=olive)[0]), (OPERATOR, 412))
        s.ok("POST", "/api/auth/verify", {"code": code_in(m)}, olive)
        same("and that makes the operator", s.ok("GET", "/api/auth/me", tok=olive)["account"]["operator"], True)
        same("the password never went over an open line", fake.plain_login, False)

        fake.close()  # the mail server is down: people notice nothing, the operator can read why
        t0 = time.time()
        same("mail server down: same answer, no wait", (s.call("POST", "/api/auth/forgot", {"email": "bob@example.com"}), time.time() - t0 < 5), ((200, {"ok": True}), True))
    log = folder / "srv" / "mail.log"
    text = (log.read_text(encoding="utf-8") if log.exists() else "") + (folder / "srv" / "server.out").read_text(encoding="utf-8")
    same("no codes and no addresses in the logs", [x for x in ("ann@example", "bob@example", "cat@example", *(code_in(m) for m in fake.mails)) if x in text], [])


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__)).resolve()
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Use an empty folder.")
    certificates(folder / "certs")
    mailer_alone(folder, folder / "certs")
    whole_flow(folder, folder / "certs", int(sys.argv[2]) if len(sys.argv) > 2 else 8773)
    sys.exit(report(problems, "Email works, and says why when it doesn't."))


if __name__ == "__main__":
    main()
