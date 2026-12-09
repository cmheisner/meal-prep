"""
Nightly backup of the Meal Prep database and photos into Google Drive.

Point BACKUP_DIR (in .env) at a folder inside Google Drive for desktop, e.g.
    BACKUP_DIR=G:\\My Drive\\Meal Prep Backups
Drive for desktop uploads it from there. Uses SQLite's online backup API, so it
is safe to run while the server is writing. Keeps the newest KEEP_BACKUPS copies
(default 30). Photos are mirrored (new files copied, nothing deleted).

    python server/backup.py
"""

from __future__ import annotations

import os
import shutil
import sqlite3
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


def main() -> int:
    dest = os.environ.get("BACKUP_DIR")
    if not dest:
        print("BACKUP_DIR is not set in .env", file=sys.stderr)
        return 1
    dest_dir = Path(dest)
    (dest_dir / "db").mkdir(parents=True, exist_ok=True)
    if not DB_PATH.exists():
        print(f"no database at {DB_PATH}", file=sys.stderr)
        return 1

    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    target = dest_dir / "db" / f"mealprep_{stamp}.db"
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(target)
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
    print(f"database -> {target}")

    keep = int(os.environ.get("KEEP_BACKUPS", "30"))
    old = sorted((dest_dir / "db").glob("mealprep_*.db"))[:-keep]
    for f in old:
        f.unlink()
    if old:
        print(f"removed {len(old)} old backups")

    photos_src = DATA_DIR / "photos"
    photos_dst = dest_dir / "photos"
    photos_dst.mkdir(exist_ok=True)
    n = 0
    for f in photos_src.glob("*"):
        t = photos_dst / f.name
        if f.is_file() and not t.exists():
            shutil.copy2(f, t)
            n += 1
    print(f"photos copied: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
