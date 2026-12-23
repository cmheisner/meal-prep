"""Outgoing email for account codes (password reset, email check).

With SMTP_HOST set in .env it sends by SMTP: any ordinary mail account, e.g. Gmail with an app password (docs/setup.md).
Without it, nothing leaves the PC: the message is appended to <data dir>/mail.log, so the operator can read a code
there and pass it on by hand. Sending never raises: a failure is logged and the caller carries on, so the answer to
"forgot password" is the same whether or not the address has an account. Once SMTP_HOST is set, mail.log only gets a
line when sending fails: the reason and a shortened address, never a code. Lines are kept for LOG_DAYS.

Try it on the PC. It says in plain words whether it worked, and why not:

    venv\\Scripts\\python.exe server\\mailer.py you@example.com
"""

from __future__ import annotations

import os
import re
import smtplib
import socket
import ssl
import sys
import threading
import time
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime, formataddr, make_msgid, parseaddr
from pathlib import Path

LOG_DAYS = 7
TIMEOUT = 20
RETRY_WAIT = 20  # seconds before the one second try, when the first went wrong in a way that passes

_log_lock = threading.Lock()


class MailProblem(Exception):
    """Why a message wasn't sent, for the operator. again = worth one more try."""

    def __init__(self, text: str, again: bool = False):
        super().__init__(text)
        self.again = again


# ---------------------------------------------------------------- mail.log

def _lines(log: Path) -> list[str]:
    """The log's entries. Each starts with [date time]; a line without one belongs to the entry before it."""
    out: list[str] = []
    for x in log.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True):
        if re.match(r"\[\d{4}-\d\d-\d\dT", x) or not out:
            out.append(x)
        else:
            out[-1] += x
    return out


def _filter(data_dir: Path, keep) -> None:
    log = Path(data_dir) / "mail.log"
    with _log_lock:
        try:
            have = _lines(log)
            left = [x for x in have if keep(x)]
            if len(left) != len(have):
                log.write_text("".join(left), encoding="utf-8")
        except OSError:
            pass


def prune(data_dir: Path) -> None:
    """Old entries hold addresses and codes nobody needs any more."""
    since = (datetime.now() - timedelta(days=LOG_DAYS)).isoformat(timespec="seconds")
    _filter(data_dir, lambda x: x[1:20] >= since)


def forget(address: str, data_dir: Path) -> None:
    """Take a deleted account's messages out."""
    _filter(data_dir, lambda x: address.lower() not in x.lower())


def _log(data_dir: Path, text: str) -> None:
    prune(data_dir)
    try:
        with _log_lock, open(Path(data_dir) / "mail.log", "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().isoformat(timespec='seconds')}] {' '.join(text.split())}\n")
    except OSError:
        pass


def _short(address: str) -> str:
    """j...@example.com: enough to know which message it was."""
    name, _, domain = address.rpartition("@")
    return f"{name[:1]}...@{domain}"


# ---------------------------------------------------------------- sending

def _settings() -> dict:
    env = lambda k, d="": (os.environ.get(k) or "").strip() or d
    host, user, password = env("SMTP_HOST"), env("SMTP_USER"), env("SMTP_PASSWORD")
    tls = env("SMTP_TLS", "starttls").lower()
    if tls not in ("starttls", "ssl", "none"):
        raise MailProblem("SMTP_TLS in .env must be starttls, ssl or none.")
    try:
        port = int(env("SMTP_PORT", "465" if tls == "ssl" else "587"))
    except ValueError:
        raise MailProblem("SMTP_PORT in .env must be a number (587 for starttls, 465 for ssl).")
    if re.fullmatch(r"[a-z]{4}(\s+[a-z]{4}){3}", password, re.I):  # as Google shows an app password
        password = re.sub(r"\s", "", password)
    if tls == "none" and user and host not in ("localhost", "127.0.0.1", "::1"):
        raise MailProblem("SMTP_TLS=none would send the password unprotected. Use starttls or ssl.")
    name, sender = parseaddr(env("SMTP_FROM") or user or "noreply@localhost")
    if "@" not in sender:
        raise MailProblem("SMTP_FROM in .env must be an email address (it is needed when SMTP_USER isn't one).")
    return {"host": host, "port": port, "tls": tls, "user": user, "password": password, "from": sender,
            "from_name": name or "Meal Prep"}


def _message(s: dict, to: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((s["from_name"], s["from"]))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = format_datetime(datetime.now().astimezone())
    msg["Message-ID"] = make_msgid(domain=s["from"].rpartition("@")[2])  # not this PC's name
    msg["Auto-Submitted"] = "auto-generated"  # no out-of-office replies to a code
    msg.set_content(body)
    return msg


def _deliver(to: str, subject: str, body: str) -> None:
    """Send one message, or raise MailProblem with the reason in plain words (never the password or the code)."""
    s = _settings()
    msg, where = _message(s, to, subject, body), f"{s['host']} port {s['port']}"
    ctx = ssl.create_default_context()  # checks the server's certificate and name
    step = "connect"
    try:
        kw = {"timeout": TIMEOUT, "local_hostname": "[127.0.0.1]"}  # the greeting would tell the PC's name
        if s["tls"] == "ssl":
            smtp = smtplib.SMTP_SSL(s["host"], s["port"], context=ctx, **kw)
        else:
            smtp = smtplib.SMTP(s["host"], s["port"], **kw)
        try:
            if s["tls"] == "starttls":
                step = "tls"
                smtp.starttls(context=ctx)
            if s["user"]:
                step = "login"
                smtp.login(s["user"], s["password"])
            step = "send"
            smtp.send_message(msg)
        finally:
            try:
                smtp.quit()
            except (smtplib.SMTPException, OSError):
                smtp.close()
    except ssl.SSLCertVerificationError as e:
        raise MailProblem(f"{where}: its security certificate isn't valid for that name ({e.verify_message}). "
                          "Check SMTP_HOST; antivirus that scans email can cause this too.")
    except ssl.SSLError:
        raise MailProblem(f"{where}: no secure connection. SMTP_TLS=ssl goes with port 465, starttls with port 587.")
    except smtplib.SMTPNotSupportedError:
        if step == "tls":
            raise MailProblem(f"{where} offers no encryption (STARTTLS), so nothing was sent. Check SMTP_HOST and SMTP_PORT.")
        raise MailProblem(f"{where} doesn't take a sign-in here. Check SMTP_PORT and SMTP_TLS.")
    except smtplib.SMTPAuthenticationError as e:
        if e.smtp_code // 100 == 4:
            raise MailProblem(f"{where} can't check the sign-in right now ({e.smtp_code}).", again=True)
        if e.smtp_code == 534:
            raise MailProblem(f"{where} wants an app password (534), not the account's own password. See docs/setup.md.")
        raise MailProblem(f"{where} refused the user name or password ({e.smtp_code}). Check SMTP_USER and SMTP_PASSWORD. "
                          "Gmail needs an app password, not the account's own password; see docs/setup.md.")
    except smtplib.SMTPRecipientsRefused as e:
        code = next(iter(e.recipients.values()))[0]
        raise MailProblem(f"{where} refused the address {_short(to)} ({code}).", again=code // 100 == 4)
    except smtplib.SMTPSenderRefused as e:
        raise MailProblem(f"{where} refused the sender ({e.smtp_code}). SMTP_FROM should be the address of SMTP_USER.",
                          again=e.smtp_code // 100 == 4)
    except smtplib.SMTPResponseException as e:
        what = {"connect": "turned the connection away", "tls": "refused encryption (STARTTLS), so nothing was sent"}.get(
            step, "refused the message (blocked, or over its limit for today)")
        raise MailProblem(f"{where} {what} ({e.smtp_code}).", again=e.smtp_code // 100 == 4)
    except socket.gaierror:
        raise MailProblem(f"Can't find {s['host']}. Check SMTP_HOST and the internet connection.", again=True)
    except TimeoutError:
        raise MailProblem(f"{where} doesn't answer. Check SMTP_PORT; a firewall or the internet provider may block it.", again=True)
    except ConnectionRefusedError:
        raise MailProblem(f"{where} refuses connections. Check SMTP_HOST and SMTP_PORT.", again=True)
    except (smtplib.SMTPException, OSError) as e:
        raise MailProblem(f"{where}: the connection broke off, or the server stopped answering ({type(e).__name__}).", again=True)


def _send(to: str, subject: str, body: str, data_dir: Path) -> None:
    if not (os.environ.get("SMTP_HOST") or "").strip():
        _log(data_dir, f"TO {to} | {subject} | {body}")
        return
    for last in (False, True):
        try:
            return _deliver(to, subject, body)
        except MailProblem as e:
            if last or not e.again:
                return _log(data_dir, f"NOT SENT to {_short(to)}: {e}")
        except Exception as e:  # noqa: BLE001: never let mail break a request
            return _log(data_dir, f"NOT SENT to {_short(to)}: {type(e).__name__}")
        time.sleep(RETRY_WAIT)


def send(to: str, subject: str, body: str, data_dir: Path) -> None:
    """Queue a message in the background (so a slow mail server doesn't show in the response time)."""
    threading.Thread(target=_send, args=(to, subject, body, data_dir), daemon=True).start()


# ---------------------------------------------------------------- python server/mailer.py <address>

def main(args: list[str]) -> int:
    if len(args) != 1 or "@" not in args[0]:
        print("Sends a test message:  venv\\Scripts\\python.exe server\\mailer.py you@example.com")
        return 1
    if not (os.environ.get("SMTP_HOST") or "").strip():
        print("SMTP_HOST isn't set in .env, so no email is sent: codes go to data\\mail.log. See docs/setup.md, Email.")
        return 1
    try:
        s = _settings()
        print(f"Sending a test message from {s['from']} through {s['host']} port {s['port']} ({s['tls']})...")
        _deliver(args[0], "Meal Prep test message", "This is a test from your Meal Prep server. Codes for a forgotten "
                 "password or a new email address will arrive like this one.")
    except MailProblem as e:
        print(f"NOT SENT. {e}")
        return 1
    print("SENT. The mail server took the message. If it doesn't arrive in a few minutes, look in the spam folder.")
    return 0


if __name__ == "__main__":
    try:
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass
    sys.exit(main(sys.argv[1:]))
