"""Starts the server with its log in data/logs, one file a day, each deleted once it is 30 days old.

    python -m server.serve uvicorn server.app:app --host 0.0.0.0 --port 8770      (scripts/windows/run_api.ps1)

What comes after the word uvicorn goes to uvicorn as it is. The word is there so that run_api.ps1 finds this process, and one
from before this file, by the same words.

- Everything the server prints goes to logs/server-<date>.log (UTF-8), each line with its time. A page asked for is logged
  without what comes after the ?, which can be a food or a store someone searched for.
- The files are deleted by the date in their name (`tidy`): at the start, when a new day begins, and by the nightly backup. They are
  kept as long as the backups if that is longer: after restoring one, the log says which accounts to delete again (docs/setup.md).
- server.log, from before 2026-12-30, has no times (and PowerShell's UTF-16). It is moved here once, whole, under the date it
  was last written to, and goes 30 days after that.
- Nothing about the log may stop the server: lines that can't be written wait in memory for the next try.
"""
from __future__ import annotations

import io
import os
import re
import sys
import threading
from collections import deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_DAYS = 30
NAME = re.compile(r"server-(?:before-)?(\d{4}-\d{2}-\d{2})(?:-\d+)?\.log")
QUERY = re.compile(r'(?<=[A-Z] )(\S*?)\?\S*(?= HTTP/)')  # in "GET /api/foods?q=... HTTP/1.1"


def keep_days() -> int:
    try:
        return max(LOG_DAYS, int(os.environ.get("KEEP_BACKUPS", "").strip() or 0))
    except ValueError:
        return LOG_DAYS


def tidy(data: Path) -> list[str]:
    """Take over the log from before, and delete the files past their time. Returns the names of those. Never raises."""
    logs, gone = Path(data) / "logs", []
    try:
        logs.mkdir(parents=True, exist_ok=True)
        old = Path(data) / "server.log"
        if old.is_file():
            day = min(date.fromtimestamp(old.stat().st_mtime), date.today())
            names = [f"server-before-{day}{n}.log" for n in ("", *(f"-{i}" for i in range(2, 50)))]
            old.rename(logs / next(n for n in names if not (logs / n).exists()))  # fails while an old server still has it open
    except (OSError, StopIteration, ValueError):
        pass
    since = date.today() - timedelta(days=keep_days())
    try:
        for f in logs.iterdir():
            m = NAME.fullmatch(f.name)
            try:
                if m and f.is_file() and date.fromisoformat(m.group(1)) < since:
                    f.unlink()
                    gone.append(f.name)
            except (OSError, ValueError):  # open in another program: next time
                pass
    except OSError:
        pass
    return gone


def blank_old(log: Path, days: int) -> int:
    """For a log another program holds open and that starts its lines with the time (cloudflared.log): write spaces over the lines
    older than that. The file keeps its size, so the other program goes on where it was. Returns how many bytes."""
    since = f"{datetime.now(timezone.utc) - timedelta(days=days):%Y-%m-%d}".encode()  # as cloudflared writes them
    with open(log, "r+b") as f:
        end, old = 0, False
        for line in f:
            if re.match(rb"\d{4}-\d{2}-\d{2}T", line):  # one without a time belongs to the one before it
                if line[:10] >= since:
                    break
                old = True
            end += len(line)
        f.seek(0)
        if not old or not f.read(end).strip():
            return 0
        f.seek(0)
        f.write(b" " * (end - 1) + b"\n")
    return end


class Log(io.TextIOBase):
    """Stands in for stdout and stderr."""
    encoding = "utf-8"

    def __init__(self, data: Path, other=None):
        self.data, self.other = Path(data), other
        self.lock, self.part = threading.RLock(), threading.local()
        self.day, self.file, self.told = None, None, False
        self.wait: deque[str] = deque(maxlen=20000)

    def writable(self):
        return True

    def isatty(self):
        return False

    def write(self, text: str) -> int:
        *lines, rest = (getattr(self.part, "text", "") + text).split("\n")
        self.part.text = rest  # print() writes the line and its end apart; other threads write in between
        if lines:
            t = f"{datetime.now():%Y-%m-%dT%H:%M:%S}  "
            with self.lock:
                self.wait.extend(t + QUERY.sub(r"\1", x.rstrip("\r")) + "\n" for x in lines)
                self._out()
        return len(text)

    def _out(self) -> None:
        try:
            today = date.today()
            if self.day != today or self.file is None:
                if self.file:
                    self.file.close()
                self.file = None
                tidy(self.data)
                self.file, self.day = open(self.data / "logs" / f"server-{today}.log", "a", encoding="utf-8", errors="replace"), today
            while self.wait:
                self.file.write(self.wait[0])
                self.wait.popleft()
            self.file.flush()
        except (OSError, ValueError) as e:
            self.file = None
            if not self.told and self.other:  # what went wrong, not the lines themselves: that place has no expiry
                self.told = True
                try:
                    print(f"The log can't be written ({type(e).__name__}): {self.data / 'logs'}", file=self.other, flush=True)
                except (OSError, ValueError):
                    pass

    def flush(self) -> None:
        pass  # every line is flushed when it is written


def main(args: list[str]) -> None:
    if not args or args[0] != "uvicorn":
        sys.exit(__doc__)
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    data = Path(os.environ.get("MEALPREP_DATA_DIR") or ROOT / "data")
    # Before uvicorn is loaded: it takes the streams as they are then
    sys.stdout = sys.stderr = Log(data, sys.stderr)
    from uvicorn.main import main as uvicorn_main

    uvicorn_main(args=args[1:], prog_name="uvicorn")


if __name__ == "__main__":
    main(sys.argv[1:])
