"""Outgoing email for account codes (password reset, email check).

With SMTP_HOST set in .env it sends by SMTP. Without it, nothing leaves the PC: the message is appended to
<data dir>/mail.log, so the operator can read a code there and pass it on by hand until a real email
service exists (backlog item 4). Sending never raises: a failure is logged and the caller carries on, so the
answer to "forgot password" is the same whether or not the address has an account.
"""

from __future__ import annotations

import os
import smtplib
import threading
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path


def _log(path: Path, text: str) -> None:
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().isoformat(timespec='seconds')}] {text}\n")
    except OSError:
        pass


def _send(to: str, subject: str, body: str, data_dir: Path) -> None:
    log = Path(data_dir) / "mail.log"
    host = os.environ.get("SMTP_HOST", "").strip()
    if not host:
        _log(log, f"TO {to} | {subject} | {body}")
        return
    try:
        msg = EmailMessage()
        msg["From"] = os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER") or "noreply@localhost"
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        port = int(os.environ.get("SMTP_PORT", "587"))
        if os.environ.get("SMTP_TLS", "starttls").lower() == "ssl":
            smtp = smtplib.SMTP_SSL(host, port, timeout=20)
        else:
            smtp = smtplib.SMTP(host, port, timeout=20)
        with smtp:
            if os.environ.get("SMTP_TLS", "starttls").lower() == "starttls":
                smtp.starttls()
            user = os.environ.get("SMTP_USER", "")
            if user:
                smtp.login(user, os.environ.get("SMTP_PASSWORD", ""))
            smtp.send_message(msg)
    except Exception as e:  # noqa: BLE001: never let mail break a request
        _log(log, f"SEND FAILED to {to}: {type(e).__name__}")


def send(to: str, subject: str, body: str, data_dir: Path) -> None:
    """Queue a message in the background (so a slow mail server doesn't show in the response time)."""
    threading.Thread(target=_send, args=(to, subject, body, data_dir), daemon=True).start()
