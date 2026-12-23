"""The nightly backup: check that deleted photos and old copies leave the remote, and that a lost folder or database
doesn't take the remote copy with it.

    venv\\Scripts\\python.exe tools\\backup_check.py <empty scratch folder>

It runs server/backup.py with rclone against folders inside the scratch folder ("the remote" is one of them), with
an rclone settings file of its own, so the real remote can't even be named.
"""
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from scratch_server import QUIET, ROOT, report, scratch_env

problems: list[str] = []


def same(what, got, want):
    print(("  ok  " if got == want else "  !!  ") + what, flush=True)
    if got != want:
        problems.append(f"{what}: {str(got)[:400]} instead of {str(want)[:400]}")


class Place:
    """One made-up PC with its remote."""

    def __init__(self, folder: Path):
        self.f, self.data, self.remote, self.local = folder, folder / "data", folder / "remote", folder / "local"
        for d in (self.data / "photos", self.remote):
            d.mkdir(parents=True)
        self.env = scratch_env(self.data, RCLONE_REMOTE=self.remote.as_posix(), BACKUP_DIR=self.local, KEEP_BACKUPS="30",
                               RCLONE_CONFIG=folder / "rclone.conf")
        for k in ("RCLONE_REMOTE", "BACKUP_DIR", "MEALPREP_DATA_DIR", "RCLONE_CONFIG"):
            if folder.resolve() not in Path(self.env[k]).resolve().parents:
                sys.exit(f"{k} is not in the scratch folder: stopped.")
        subprocess.run([sys.executable, "-c", "import server.app"], cwd=ROOT, env=self.env, check=True, capture_output=True, **QUIET)

    def run(self, *args) -> tuple[int, str]:
        r = subprocess.run([sys.executable, str(ROOT / "server" / "backup.py"), *args], cwd=ROOT, env=self.env, capture_output=True, text=True, **QUIET)
        if r.stderr.strip():
            problems.append(f"backup.py printed an error: {r.stderr[-600:]}")
        return r.returncode, r.stdout

    def sql(self, q, *a):
        con = sqlite3.connect(self.data / "mealprep.db")
        with con:
            out = con.execute(q, a).fetchall()
        con.close()
        return out

    def add(self, n, start=0):
        for i in range(start, start + n):
            (self.data / "photos" / f"p{i}.jpg").write_bytes(b"picture %d" % i)
            self.sql("INSERT INTO photos(filename) VALUES(?)", f"p{i}.jpg")

    def there(self, sub="photos"):
        d = self.remote / sub
        return sorted(p.name for p in d.iterdir()) if d.is_dir() else []


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__)).resolve()
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Use an empty folder.")
    today = str(date.today())
    day = lambda n: date.today() - timedelta(days=n)
    p = Place(folder / "a")

    print("Copying")
    p.add(60)
    code, out = p.run()
    if "rclone not found" in out:
        sys.exit("rclone isn't installed here: nothing checked.")
    same("first night: exit code", code, 0)
    same("first night: all photos are on the remote", len(p.there()), 60)
    names = p.there("db")
    same("first night: the database too, as one file", (len(names), [f.name for f in (p.local / "db").iterdir()]), (1, names))
    con = sqlite3.connect(p.remote / "db" / names[0])
    same("the copy can be read", con.execute("SELECT COUNT(*) FROM photos").fetchone()[0], 60)
    con.close()

    print("Old database copies")
    stamp = lambda n: f"mealprep_{day(n)}_0315.db"
    for n in (5, 29, 32, 90):
        for d in (p.local / "db", p.remote / "db"):
            shutil.copy(p.remote / "db" / names[0], d / stamp(n))  # all with today's file time: only the name tells the age
    (p.local / "db" / (stamp(90) + "-wal")).write_text("x")
    for d in (p.local / "db", p.remote / "db"):
        (d / "mealprep_before-something.db").write_text("made by hand")
    # the first run after missed nights: everything past its time goes at once
    code, out = p.run()
    want = sorted({*names, *p.there("db")} & {n for n in p.there("db") if n.startswith(f"mealprep_{today}")} | {
        stamp(5), stamp(29), "mealprep_before-something.db"})
    same("only copies under 30 days are left, on the remote", (code, p.there("db")), (0, want))
    same("and here", sorted(f.name for f in (p.local / "db").iterdir()), want)

    print("Deleted photos")
    for i in (1, 2, 3):  # as the server does: row, then file
        p.sql("DELETE FROM photos WHERE filename=?", f"p{i}.jpg")
        (p.data / "photos" / f"p{i}.jpg").unlink()
    p.sql("UPDATE photos SET filename='new4.jpg' WHERE filename='p4.jpg'")  # a picture replaced by another (imagegen/swap.py)
    (p.data / "photos" / "p4.jpg").rename(p.data / "photos" / "new4.jpg")
    before = p.there()
    code, out = p.run("--check")
    same("--check changes nothing and counts them", (code, p.there(), "deleted here: 4," in out), (0, before, True))
    code, out = p.run()
    same("they leave the photos folder", (code, len(p.there()), {"p1.jpg", "p2.jpg", "p3.jpg", "p4.jpg"} & set(p.there())), (0, 57, set()))
    same("and can still be fetched back", p.there(f"photos-removed/{today}"), ["p1.jpg", "p2.jpg", "p3.jpg", "p4.jpg"])
    rem = p.remote / "photos-removed"
    (rem / today).rename(rem / str(day(29)))
    (rem / str(day(45))).mkdir()
    (rem / str(day(45)) / "x.jpg").write_text("x")
    (rem / "keep-these").mkdir()
    (rem / "keep-these" / "y.jpg").write_text("y")
    same("29 days later they are still there, older ones are gone", (p.run()[0], p.there("photos-removed")), (0, sorted([str(day(29)), "keep-these"])))
    (rem / str(day(29))).rename(rem / str(day(31)))
    same("after 30 days they are gone for good", (p.run()[0], p.there("photos-removed")), (0, ["keep-these"]))
    same("nothing else left the photos", len(p.there()), 57)

    print("A tester with many photos leaves")
    p.add(700, 1000)
    p.run()
    p.sql("DELETE FROM photos WHERE filename LIKE 'p1___.jpg'")
    for i in range(1000, 1700):
        (p.data / "photos" / f"p{i}.jpg").unlink()
    left = []
    for _ in range(3):
        left.append((p.run()[0], len(p.there())))
    same("recorded photos go in three nights, never more than half (or 200) at once", left, [(0, 379), (0, 179), (0, 57)])

    print("Things that must not empty the remote")
    for i in (10, 11):  # files gone, rows still there
        (p.data / "photos" / f"p{i}.jpg").unlink()
    code, out = p.run()
    same("two lost files: reported, still on the remote", (code, "2 photos are in the database but not in" in out, {"p10.jpg", "p11.jpg"} <= set(p.there())),
         (2, True, True))
    hold = folder / "hold"
    (p.data / "photos").rename(hold)
    code, out = p.run()
    same("the photo folder is gone", (code, len(p.there())), (2, 57))
    (p.data / "photos").mkdir()
    same("the photo folder is empty", (p.run()[0], len(p.there())), (2, 57))
    p.sql("DROP TRIGGER photos_gone")
    p.sql("DELETE FROM photos")  # both lost: the database started over, and half the folder came back
    for f in sorted(hold.iterdir())[:30]:
        shutil.copy(f, p.data / "photos")
    code, out = p.run()
    same("half a folder and an empty database", (code, len(p.there()), "nobody recorded why (more than 20)" in out), (2, 57, True))
    same("--check says how many", "unknown reason: 27 (at most 20" in p.run("--check")[1], True)
    code, out = p.run("--remove-anyway")
    same("--remove-anyway moves them, and they can be fetched back", (code, len(p.there()), len(p.there(f"photos-removed/{today}"))), (0, 30, 700 + 27))

    print("Database trouble")
    q = Place(folder / "b")
    q.add(3)
    q.sql("CREATE TABLE filler(x)")
    q.sql("INSERT INTO filler WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<3000) SELECT randomblob(1000) FROM n")
    q.run()
    for d in (q.local / "db", q.remote / "db"):
        only = next(d.glob("*.db"))
        only.rename(d / stamp(40))  # the PC was off for weeks, and came back with a new, almost empty database
    q.sql("DROP TABLE filler")
    q.sql("VACUUM")
    code, out = q.run()
    same("a much smaller database: the old copies stay", (code, stamp(40) in q.there("db"), (q.local / "db" / stamp(40)).exists()), (2, True, True))
    code, out = q.run()
    same("the night after: they still stay", (code, stamp(40) in q.there("db"), (q.local / "db" / stamp(40)).exists()), (2, True, True))
    kept = (q.local / "db" / stamp(40)).read_bytes()
    for f in (q.local / "db").iterdir():  # a new disk: nothing here to compare with, only the remote
        f.unlink()
    code, out = q.run()
    same("the local copies are lost too: the one on the remote stays", (code, stamp(40) in q.there("db")), (2, True))
    code, out = q.run("--remove-anyway")
    same("the smaller size is right, says the owner: the old one goes", (code, stamp(40) in q.there("db")), (0, False))
    for d in (q.local / "db", q.remote / "db"):
        (d / stamp(10)).write_bytes(kept)
    code, out = q.run()
    same("and isn't asked again for the copies from before that", code, 0)
    for d in (q.local / "db", q.remote / "db"):
        (d / stamp(10)).rename(d / stamp(40))
    (q.data / "mealprep.db").write_bytes(b"not a database at all" * 500)
    for x in ("-wal", "-shm"):
        (q.data / f"mealprep.db{x}").unlink(missing_ok=True)
    have = q.there("db")
    code, out = q.run()
    same("a damaged database: nothing uploaded, nothing removed", (code, q.there("db"), (q.local / "db" / stamp(40)).exists()), (2, have, True))
    q.env["RCLONE_REMOTE"] = "no-such-remote:"
    code, out = q.run()
    same("the damaged database and no remote", code, 2)
    p.env["RCLONE_REMOTE"] = "no-such-remote:"
    code, out = p.run()
    same("the remote can't be reached: exit code, local copy made", (code, "failed" in out), (2, True))

    print("Other old files")
    log = p.data / "mail.log"
    old = (datetime.now() - timedelta(days=8)).isoformat(timespec="seconds")
    log.write_text(f"[{old}] TO old@example.com | code | 111111\n\nIt works for 15 minutes.\n[{datetime.now().isoformat(timespec='seconds')}] "
                   "TO new@example.com | code | 222222\n", encoding="utf-8")
    f = p.data / "mealprep.pre-test.db"
    f.write_text("x")
    os.utime(f, (0, 0))
    code, out = p.run()
    same("old codes leave mail.log", ("old@" in log.read_text(), "15 minutes" in log.read_text(), "new@" in log.read_text()), (False, False, True))
    same("copies made by hand are mentioned, not removed", ("1 copies made by hand" in out, f.exists()), (True, True))
    sys.exit(report(problems, "The backup does what it promises."))


if __name__ == "__main__":
    main()
