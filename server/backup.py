"""
Nightly backup of the Meal Prep database and photos, uploaded to Google Drive with rclone
(the same method as the emusync repo: your own OAuth client, an alias remote for one folder).

1. A consistent copy of the database (SQLite online backup API, safe while the server is
   writing) goes to BACKUP_DIR\\db (default data\\backups). The newest KEEP_BACKUPS stay.
2. If RCLONE_REMOTE is set (e.g. gdrive-mealprep:), that copy is uploaded to <remote>db/ and
   photos are copied to <remote>photos/ (additive: nothing on Drive is replaced or deleted).
   Database copies on Drive older than KEEP_BACKUPS days are removed.

Remotes are made once by scripts/windows/setup_drive.ps1. Output goes to data\\backup.log;
the exit code is non-zero when anything failed (Task Scheduler shows it as Last Run Result).

    python server/backup.py
"""

from __future__ import annotations

import glob
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("MEALPREP_DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "mealprep.db"
LOG = DATA_DIR / "backup.log"


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%dT%H:%M:%S}  {msg}"
    print(line)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def find_rclone() -> str | None:
    """RCLONE_EXE, then PATH, then winget's install folders (a scheduled task's PATH can lag)."""
    exe = os.environ.get("RCLONE_EXE")
    if exe and Path(exe).exists():
        return exe
    exe = shutil.which("rclone")
    if exe:
        return exe
    local = os.environ.get("LOCALAPPDATA", "")
    for pattern in (
        rf"{local}\Microsoft\WinGet\Links\rclone.exe",
        r"C:\Program Files\WinGet\Packages\Rclone.Rclone_*\rclone-*\rclone.exe",
        rf"{local}\Microsoft\WinGet\Packages\Rclone.Rclone_*\rclone-*\rclone.exe",
    ):
        hits = sorted(glob.glob(pattern))
        if hits:
            return hits[-1]
    return None


def rclone(exe: str, *args: str) -> bool:
    r = subprocess.run([exe, *args, "--retries", "3", "--log-level", "ERROR"],
                       capture_output=True, text=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        log(f"rclone {args[0]} failed ({r.returncode}): {r.stderr.strip()[-400:]}")
    return r.returncode == 0


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not DB_PATH.exists():
        log(f"no database at {DB_PATH}")
        return 1
    dest_dir = Path(os.environ.get("BACKUP_DIR") or DATA_DIR / "backups")
    (dest_dir / "db").mkdir(parents=True, exist_ok=True)
    keep = int(os.environ.get("KEEP_BACKUPS", "30"))

    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    target = dest_dir / "db" / f"mealprep_{stamp}.db"
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(target)
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
    log(f"database -> {target}")
    old = sorted((dest_dir / "db").glob("mealprep_*.db"))[:-keep]
    for f in old:
        f.unlink()
    if old:
        log(f"removed {len(old)} old local copies")

    remote = os.environ.get("RCLONE_REMOTE", "").strip()
    if not remote:
        log("RCLONE_REMOTE not set: local copy only")
        return 0
    if not remote.endswith((":", "/")):
        remote += "/"
    exe = find_rclone()
    if not exe:
        log("rclone not found (set RCLONE_EXE in .env or run install.ps1)")
        return 1

    ok = rclone(exe, "copyto", str(target), f"{remote}db/{target.name}")
    if ok:
        log(f"uploaded {target.name} to {remote}db/")
    photos = DATA_DIR / "photos"
    if photos.is_dir() and any(photos.iterdir()):
        if rclone(exe, "copy", str(photos), f"{remote}photos", "--ignore-existing"):
            log(f"photos copied to {remote}photos/")
        else:
            ok = False
    if ok:
        rclone(exe, "delete", f"{remote}db", "--min-age", f"{keep}d", "--include", "mealprep_*.db")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
