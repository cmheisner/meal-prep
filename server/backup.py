"""
Nightly backup of the Meal Prep database and photos, uploaded to Google Drive with rclone
(the same method as the emusync repo: your own OAuth client, an alias remote for one folder).

1. A consistent copy of the database (SQLite online backup API, safe while the server is
   writing) goes to BACKUP_DIR\\db (default data\\backups) and is checked.
2. If RCLONE_REMOTE is set (e.g. gdrive-mealprep:), that copy is uploaded to <remote>db/ and
   new photos are copied to <remote>photos/.
3. Nothing outlives KEEP_BACKUPS days (default 30), because the app promises people that what they
   delete is gone from the backups by then. Database copies older than that are deleted, here and on
   the remote, by the date in their name. The copies made by hand before a risky change (mealprep.pre-<what>.db, directly in
   the data folder) go too, by the time they were last written to. A photo that was deleted here moves on the remote to
   photos-removed/<date>/ the next night, where it can still be fetched back, and that folder is
   deleted after the same time.

A lost or half-empty photo folder must never empty the remote copy. So a photo that the database still
has is never touched, one the server recorded as deleted (the gone_files table) goes at once, and any other
that isn't here any more only while there are few of them (MAX_ODD); more than that and the script leaves
them all, says so and exits with 2. In the same way old database copies, also the ones made by hand, stay when tonight's is less than half
the size of the largest one kept.

It also deletes the server's logs that are past their time (serve.py does that too, while the server runs).

Remotes are made once by scripts/windows/setup_drive.ps1. Output goes to data\\backup.log;
the exit code is non-zero when anything failed (Task Scheduler shows it as Last Run Result).

    python server/backup.py                   the nightly run
    python server/backup.py --check           only count what is where and what would go; changes nothing
    python server/backup.py --remove-anyway   the nightly run, past the limits above (once, after --check)
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("MEALPREP_DATA_DIR") or ROOT / "data")
DB_PATH = DATA_DIR / "mealprep.db"
PHOTOS = DATA_DIR / "photos"
LOG = DATA_DIR / "backup.log"
NO_TRASH = "--drive-use-trash=false"  # Google Drive keeps its bin another 30 days; expired copies skip it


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


def _run(exe: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([exe, *args, "--retries", "3", "--log-level", "ERROR"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def rclone(exe: str, *args: str) -> bool:
    r = _run(exe, *args)
    if r.returncode != 0:
        log(f"rclone {args[0]} failed ({r.returncode}): {r.stderr.strip()[-400:]}")
    return r.returncode == 0


def names(exe: str, path: str, *args: str) -> list[str] | None:
    """What is in a remote folder; [] when there is no such folder, None when it can't be read."""
    r = _run(exe, "lsf", path, *args)
    if r.returncode == 3:  # directory not found
        return []
    if r.returncode != 0:
        log(f"rclone lsf failed ({r.returncode}): {r.stderr.strip()[-400:]}")
        return None
    return [n for n in r.stdout.splitlines() if n]


def rclone_list(exe: str, files: list[str], *args: str) -> bool:
    """One rclone command for exactly these files (--files-from-raw: no patterns, a name is a name)."""
    fd, tmp = tempfile.mkstemp(suffix=".txt", dir=DATA_DIR)
    try:
        with open(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(files) + "\n")
        return rclone(exe, *args, "--files-from-raw", tmp)
    finally:
        Path(tmp).unlink(missing_ok=True)


def keep_days() -> int:
    try:
        return max(1, int(os.environ.get("KEEP_BACKUPS", "").strip() or 30))
    except ValueError:
        return 30


def made_on(name: str) -> datetime | None:
    """The date in a database copy's name; None for any other file."""
    m = re.fullmatch(r"mealprep_(\d{4}-\d{2}-\d{2}_\d{4})\.db", name)
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%d_%H%M") if m else None
    except ValueError:
        return None


def expired(files, keep: int) -> list[str]:
    old = datetime.now() - timedelta(days=keep)
    return [n for n in files if (d := made_on(n)) and d < old]


def copy_database(dest: Path) -> Path | None:
    """Tonight's copy, checked, under its final name only when it is good."""
    part = dest / "copy.part"
    part.unlink(missing_ok=True)
    try:
        with closing(sqlite3.connect(DB_PATH)) as src, closing(sqlite3.connect(part)) as dst:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")  # one file: no -wal and -shm next to it when it is read
            good = dst.execute("PRAGMA quick_check").fetchone()[0]
    except sqlite3.Error as e:
        good = str(e)
    if good != "ok":
        log(f"the database copy is damaged ({str(good)[:200]}): nothing uploaded or removed. Look at the database itself.")
        part.unlink(missing_ok=True)
        return None
    target = dest / f"mealprep_{datetime.now():%Y-%m-%d_%H%M}.db"
    part.replace(target)
    log(f"database -> {target}")
    return target


def photo_names(db: Path) -> tuple[set[str], set[str]]:
    """The photo files the database has, and those it recorded as deleted."""
    with closing(sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)) as con:
        have = {Path(r[0]).name for r in con.execute("SELECT filename FROM photos")}
        try:
            gone = {Path(r[0]).name for r in con.execute("SELECT filename FROM gone_files")}
        except sqlite3.OperationalError:  # a database the new server hasn't opened yet
            gone = set()
    return have, gone - have


class Photos:
    """Which photos of the remote copy are not here any more, and why."""

    def __init__(self, there: list[str], db: Path):
        here = {f.name for f in PHOTOS.iterdir() if f.is_file()} if PHOTOS.is_dir() else set()
        have, gone = photo_names(db)
        absent = set(there) - here
        self.there, self.here = len(there), len(here)
        self.lost = sorted(absent & have)  # the database still has them: the file here got lost
        self.deleted = sorted((absent - have) & gone)  # deleted in the app
        self.odd = sorted(absent - have - gone)  # deleted before the server kept a record, or something is wrong
        self.empty = not here
        self.max_odd = max(20, len(there) // 10)
        # Recorded ones are certain, and can be fetched back; still never most of the copy in one night.
        self.max_deleted = max(200, len(there) // 2)

    def say(self) -> None:
        log(f"photos: {self.here} here, {self.there} on the remote; of those, deleted here: {len(self.deleted)}, "
            f"not here for an unknown reason: {len(self.odd)} (at most {self.max_odd} go by themselves), "
            f"missing here but still in the database: {len(self.lost)}")


def tidy_photos(exe: str, remote: str, db: Path, keep: int, anyway: bool) -> bool:
    """Move deleted photos out of <remote>photos, and drop what was moved `keep` days ago."""
    there = names(exe, f"{remote}photos", "--files-only")
    if there is None:
        return False
    p, ok = Photos(there, db), True
    if p.lost:
        log(f"{len(p.lost)} photos are in the database but not in {PHOTOS}. To put them back: "
            f"rclone copy \"{remote}photos\" \"{PHOTOS}\" --ignore-existing")
        ok = False
    if p.empty and there:
        log("no photos here at all: the remote copy is left as it is")
        return False
    move = p.deleted[: None if anyway else p.max_deleted]
    if len(p.odd) > p.max_odd and not anyway:
        log(f"{len(p.odd)} photos on the remote are not here any more and nobody recorded why (more than {p.max_odd}): they stay. "
            "If that is right, run once: python server\\backup.py --remove-anyway")
        ok = False
    else:
        move += p.odd
    if move:
        folder = f"{remote}photos-removed/{date.today()}"
        if rclone_list(exe, move, "move", f"{remote}photos", folder):
            log(f"{len(move)} deleted photos moved to {folder} (gone for good in {keep} days)")
        else:
            ok = False
    folders = names(exe, f"{remote}photos-removed", "--dirs-only")
    if folders is None:
        return False
    for d in folders:
        m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})/", d)  # only our own dated folders, whatever else is there
        try:
            old = m and date.fromisoformat(m.group(1)) < date.today() - timedelta(days=keep)
        except ValueError:
            old = False
        if old:
            if rclone(exe, "purge", f"{remote}photos-removed/{m.group(1)}", NO_TRASH):
                log(f"removed photos-removed/{m.group(1)} for good")
            else:
                ok = False
    return ok


def one_offs(keep: int) -> list[Path]:
    """The copies made by hand (mealprep.pre-<what>.db, directly in the data folder) that are past their time. Their name has no
    date, so the time they were last written to counts: copying a file or opening the database leaves that as it is. Not
    the time the file was made: a new copy under an old name keeps the old one's."""
    old = (datetime.now() - timedelta(days=keep)).timestamp()
    return sorted(f for f in DATA_DIR.iterdir() if re.fullmatch(r"mealprep\.pre-[^/\\]+\.db", f.name)
                  and f.is_file() and not f.is_symlink() and f.stat().st_mtime < old)


def drop_one_offs(keep: int) -> bool:
    ok = True
    for f in one_offs(keep):
        try:
            made = datetime.fromtimestamp(f.stat().st_mtime)
            f.unlink()
            for x in ("-wal", "-shm"):  # only its own, and only once it is gone itself
                f.with_name(f.name + x).unlink(missing_ok=True)
            log(f"removed {f.name}, a copy made by hand on {made:%Y-%m-%d} (older than {keep} days)")
        except OSError as e:
            log(f"{f.name} is older than {keep} days but can't be removed ({type(e).__name__}): tried again tomorrow")
            ok = False
    return ok


def tidy_logs() -> None:
    try:
        import serve

        if gone := serve.tidy(DATA_DIR):
            log(f"removed {len(gone)} server logs older than {serve.keep_days()} days")
        # cloudflared keeps its log open and can't be told to forget: its old lines (pages asked for) are blanked in place
        if (DATA_DIR / "cloudflared.log").is_file() and (n := serve.blank_old(DATA_DIR / "cloudflared.log", serve.keep_days())):
            log(f"blanked the first {n} bytes of cloudflared.log, older than {serve.keep_days()} days")
    except Exception as e:  # noqa: BLE001: the backup matters more
        log(f"logs not tidied: {type(e).__name__}")


def by_hand(keep: int, *folders: Path) -> None:
    """Other copies made by hand or by the tools (pre-*): this script doesn't know if they are still wanted, so it only says so."""
    old = (datetime.now() - timedelta(days=keep)).timestamp()
    n = len({f.resolve() for d in folders if d.is_dir() for pat in ("pre-*", "mealprep.pre-*") for f in d.glob(pat)
             if f.stat().st_mtime < old and not re.search(r"\.db-(wal|shm)$", f.name)} - {f.resolve() for f in one_offs(keep)})
    if n:
        log(f"{n} copies made by hand (pre-*) are older than {keep} days and still hold what people deleted since: "
            f"remove the ones you don't need from {DATA_DIR} and its backups folder")


def too_small(size: int, copies: dict[str, int], since: str) -> bool:
    """Is a database of this size suspicious next to these copies (name: size)? since: the copies from before that one
    don't count, because the owner said the smaller size is right (--remove-anyway)."""
    return size < max((n for name, n in copies.items() if made_on(name) and name >= since), default=0) / 2


def check(remote: str, exe: str | None, keep: int) -> int:
    """--check: how things stand, changing nothing."""
    log(f"check only: nothing is copied, moved or removed. Copies are kept {keep} days.")
    if old := one_offs(keep):
        log(f"copies made by hand that would go: {', '.join(f.name for f in old)}")
    if not (remote and exe):
        log("no remote set, or rclone not found")
        return 1
    there, dbs = names(exe, f"{remote}photos", "--files-only"), names(exe, f"{remote}db", "--files-only")
    dirs = names(exe, f"{remote}photos-removed", "--dirs-only")
    if None in (there, dbs, dirs):
        return 2
    Photos(there, DB_PATH).say()
    log(f"database copies on the remote: {len(dbs)}, {len(expired(dbs, keep))} of them past their time; "
        f"folders with removed photos: {len(dirs)}")
    return 0


def main(args: list[str]) -> int:
    if any(a not in ("--check", "--remove-anyway") for a in args):
        print(__doc__)
        return 1
    anyway = "--remove-anyway" in args
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not DB_PATH.exists():
        log(f"no database at {DB_PATH}")
        return 1
    keep = keep_days()
    remote = os.environ.get("RCLONE_REMOTE", "").strip()
    if remote and not remote.endswith((":", "/")):
        remote += "/"
    exe = find_rclone()
    if "--check" in args:
        return check(remote, exe, keep)

    base = Path(os.environ.get("BACKUP_DIR") or DATA_DIR / "backups")
    dest = base / "db"
    dest.mkdir(parents=True, exist_ok=True)
    before = sorted(f for f in dest.glob("mealprep_*.db") if made_on(f.name))
    target = copy_database(dest)
    if not target:
        return 2
    ok = True
    # A database that lost most of its size is a new or broken one: the old copies are then what you need, for as long
    # as it takes someone to notice. That is why it is held against the largest copy, not against last night's.
    size, accepted = target.stat().st_size, dest / "smaller-is-right.txt"
    if anyway:
        accepted.write_text(target.name, encoding="utf-8")
    since = accepted.read_text(encoding="utf-8").strip() if accepted.exists() else ""
    held = ("tonight's database is less than half the size of the largest copy {}: no old copy is removed. "
            "If that is right, run once: python server\\backup.py --remove-anyway")
    shrunk = too_small(size, {f.name: f.stat().st_size for f in before if f.exists()}, since)
    if shrunk:
        log(held.format("here"))
        ok = False
    else:
        old = expired([f.name for f in before], keep)
        for n in old:
            for f in (dest / n, dest / f"{n}-wal", dest / f"{n}-shm"):
                f.unlink(missing_ok=True)
        if old:
            log(f"removed {len(old)} local copies older than {keep} days")
        ok = drop_one_offs(keep)
    by_hand(keep, DATA_DIR, DATA_DIR / "backups", base)
    tidy_logs()
    try:
        import mailer

        mailer.prune(DATA_DIR)
    except Exception as e:  # noqa: BLE001: the backup matters more
        log(f"mail.log not tidied: {type(e).__name__}")

    if not remote:
        log("RCLONE_REMOTE not set: local copy only")
        return 0 if ok else 2
    if not exe:
        log("rclone not found (set RCLONE_EXE in .env or run install.ps1)")
        return 1

    if rclone(exe, "copyto", str(target), f"{remote}db/{target.name}"):
        log(f"uploaded {target.name} to {remote}db/")
        listed = [n.split(";", 1) for n in names(exe, f"{remote}db", "--files-only", "--format", "sp") or []]
        there = {name: int(n) for n, name in listed}
        if not shrunk and too_small(size, there, since):  # a new PC or disk: nothing here to compare with
            log(held.format("on the remote"))
            shrunk, ok = True, False
        old = [] if shrunk else expired(list(there), keep)
        if old:
            if rclone_list(exe, old, "delete", f"{remote}db", NO_TRASH):
                log(f"removed {len(old)} copies older than {keep} days from {remote}db/")
            else:
                ok = False
    else:
        ok = False
    if PHOTOS.is_dir() and any(PHOTOS.iterdir()):
        if rclone(exe, "copy", str(PHOTOS), f"{remote}photos", "--ignore-existing"):
            log(f"photos copied to {remote}photos/")
        else:
            ok = False
    if not tidy_photos(exe, remote, target, keep, anyway):
        ok = False
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
