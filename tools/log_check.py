"""The server's log: one file a day with a time on every line, gone after 30 days, nothing private in it, and never a reason for the
server not to start.

    venv\\Scripts\\python.exe tools\\log_check.py <empty scratch folder> [port, default 8779]

On Windows it also runs scripts/windows/run_api.ps1, from a copy of the code with its own .env, never the live one.
"""
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from scratch_server import PASSWORD, QUIET, ROOT, Scratch, report, scratch_env

sys.path.insert(0, str(ROOT / "server"))
import serve  # noqa: E402

problems: list[str] = []
TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}  ")


def same(what, got, want):
    print(("  ok  " if got == want else "  !!  ") + what, flush=True)
    if got != want:
        problems.append(f"{what}: {str(got)[:400]} instead of {str(want)[:400]}")


class Launched(Scratch):
    """A scratch server started the way run_api.ps1 does: through server/serve.py."""

    def start(self):
        real = subprocess.Popen

        def popen(cmd, **kw):
            i = cmd.index("uvicorn")
            return real([*cmd[:i], "server.serve", *cmd[i:]], **kw)

        subprocess.Popen = popen
        try:
            return super().start()
        finally:
            subprocess.Popen = real

    __enter__ = start

    def text(self) -> str:
        return "".join(f.read_text(encoding="utf-8-sig") for f in sorted((self.folder / "logs").glob("server-2*.log")))

    def out(self) -> str:
        return (self.folder / "server.out").read_text(encoding="utf-8", errors="replace")


def files(folder: Path):
    os.environ.pop("KEEP_BACKUPS", None)
    day = lambda n: str(date.today() - timedelta(days=n))
    logs = folder / "logs"
    logs.mkdir(parents=True)
    print("Which files go")
    keep = [f"server-{day(n)}.log" for n in (0, 1, 29, 30)] + [f"server-before-{day(30)}.log", "server-2020-13-45.log", "server-old.log",
            f"other-{day(90)}.log", f"server-{day(90)}.log.txt", "start.txt"]
    go = [f"server-{day(n)}.log" for n in (31, 32, 400)] + [f"server-before-{day(31)}.log", f"server-before-{day(31)}-2.log"]
    for n in keep + go:
        (logs / n).write_text("x")
    (logs / f"server-{day(77)}.log").mkdir()  # a folder by such a name isn't ours
    same("the files past their time", sorted(serve.tidy(folder)), sorted(go))
    same("the others stay", sorted(f.name for f in logs.iterdir()), sorted([*keep, f"server-{day(77)}.log"]))
    os.environ["KEEP_BACKUPS"] = "60"
    (logs / f"server-{day(45)}.log").write_text("x")
    same("kept as long as the backups", serve.tidy(folder), [])
    os.environ["KEEP_BACKUPS"] = "7"
    same("but 30 days at least", serve.tidy(folder), [f"server-{day(45)}.log"])
    os.environ["KEEP_BACKUPS"] = "abc"
    same("a setting that is no number", serve.keep_days(), 30)
    del os.environ["KEEP_BACKUPS"]

    print("The log from before (server.log)")
    old = folder / "server.log"
    mixed = b"\xff\xfe" + 'INFO: no time here "GET /x"\r\n'.encode("utf-16-le") + b"plain \xe9\r\n" + "\u2014\n".encode("utf-16-le")
    old.write_bytes(mixed)
    then = (datetime.now() - timedelta(days=3)).timestamp()
    os.utime(old, (then, then))
    same("moved whole, whatever is in it", (serve.tidy(folder), old.exists(), (logs / f"server-before-{day(3)}.log").read_bytes() == mixed), ([], False, True))
    old.write_bytes(b"again")
    os.utime(old, (then, then))
    serve.tidy(folder)
    same("a second one doesn't write over the first", ((logs / f"server-before-{day(3)}-2.log").read_bytes(), (logs / f"server-before-{day(3)}.log").read_bytes() == mixed), (b"again", True))
    serve.tidy(folder / "nothing" / "here")
    same("a folder that isn't there", (folder / "nothing" / "here" / "logs").is_dir(), True)

    print("A log another program holds open")
    cf = folder / "cloudflared.log"
    utc = datetime.now(serve.timezone.utc)
    line = lambda n, t: f"{utc - timedelta(days=n):%Y-%m-%dT%H:%M:%SZ} {t}\n"
    head, rest = "no time\n" + line(40, "dest=/api/foods?q=soup") + "more of it\n" + line(31, "b"), line(30, "c") + "more\n" + line(1, "d")
    with open(cf, "wb") as held:
        held.write((head + rest).encode())
        held.flush()
        n = serve.blank_old(cf, 30)
        got = cf.read_bytes()
        same("the old lines are blank, the rest is as it was", (n, got[:n].strip(), got[n:].decode()), (len(head), b"", rest))
        same("nothing more to do the next night", (serve.blank_old(cf, 30), cf.read_bytes() == got), (0, True))
        held.write(line(0, "e").encode())
    same("the other program writes on where it was", cf.read_bytes()[len(head):].decode(), rest + line(0, "e"))
    cf.write_text("")
    same("an empty one", serve.blank_old(cf, 30), 0)

    print("A new day")
    real = serve.date

    class Tomorrow(real):
        @classmethod
        def today(cls):
            return real.today() + timedelta(days=1)

    log = serve.Log(folder)
    print("one", file=log)
    serve.date = Tomorrow
    print("two\nthree", file=log)
    serve.date = real
    new = (logs / f"server-{day(-1)}.log").read_text(encoding="utf-8").splitlines()
    same("goes into a new file, a time on every line", ([bool(TIME.match(x)) for x in new], [x[21:] for x in new]), ([True, True], ["two", "three"]))
    same("and what was due that day is gone", [(logs / f"server-{day(30)}.log").exists(), (logs / f"server-{day(29)}.log").exists()], [False, True])
    log.file.close()


def running(folder: Path, port: int):
    print("The server")
    folder.mkdir()
    old = folder / "server.log"
    old.write_text("from before\n", encoding="utf-16")
    held = open(old, "a")  # an old server that hasn't stopped yet
    with Launched(folder, port) as s:
        same("it starts, also while the old log is still open", s.call("GET", "/health")[0], 200)
        if os.name == "nt":
            same("the old log waits", old.exists(), True)
        held.close()
        tok = s.owner()
        anna = s.signup("anna.private@example.com")
        s.call("POST", "/api/auth/login", {"email": "anna.private@example.com", "password": "wrong-secret-1"})
        before = s.mailed_code()
        s.ok("POST", "/api/auth/forgot", {"email": "anna.private@example.com"})
        while (code := s.mailed_code()) == before:  # it is written in the background
            time.sleep(0.1)
        anna2 = s.ok("POST", "/api/auth/reset", {"email": "anna.private@example.com", "code": code, "password": "new-secret-22"})["token"]
        s.ok("GET", "/api/foods?q=pickledherring&limit=5", tok=tok)
        s.call("GET", "/api/places?q=Oakstreet", tok=tok)
        s.call("GET", "/app/?url=https://example.com/myrecipe")
        s.call("GET", "/api/foods?q=a%20HTTP/1.1%20zzleft", tok=tok)
        s.ok("POST", "/api/auth/delete", {"password": "new-secret-22", "erase_household": False}, anna2)
        t = s.text()
        same("every line has its time", [x for x in t.splitlines() if not TIME.match(x)], [])
        same("the pages asked for are there, with who asked", bool(re.search(r'127\.0\.0\.1:\d+ - "GET /api/foods HTTP/1\.1" 200', t)), True)
        same("a deleted account, for after a restore", bool(re.search(r"account \d+ deleted: person", t)), True)
        priv = ["anna.private", "wrong-secret", "new-secret", PASSWORD, code, tok, anna, anna2, "pickledherring", "Oakstreet", "myrecipe", "zzleft"]
        same("no address, password, code, sign-in or search in it", [x for x in priv if x in t], [])
        same("nor in what is left of the plain output", [x for x in [*priv, "GET"] if x in s.out()], [])
    if not old.exists():
        shutil.copy(next((folder / "logs").glob("server-before-*.log")), old)
    with s:
        same("the next start takes the old log over", (old.exists(), any((folder / "logs").glob("server-before-*.log"))), (False, True))
    for i in range(50):  # Windows lets go of it a moment after the server stopped
        try:
            shutil.rmtree(folder / "logs")
            break
        except PermissionError:
            time.sleep(0.1)
    (folder / "logs").write_text("in the way")
    with s:
        same("it starts when the log can't be written", s.call("GET", "/health")[0], 200)
        same("and says so once, without the lines", (s.out().count("The log can't be written"), "GET" in s.out()), (1, False))
        (folder / "logs").unlink()
        s.call("GET", "/health")
        t = s.text()
        same("nothing is lost when it can be again", ("Started server process" in t, t.count("GET /health") >= 2), (True, True))
    r = subprocess.run([sys.executable, "-m", "server.serve", "uvicorn", "server.nothing:app", "--port", str(port)], cwd=ROOT, env=s.env,
                       capture_output=True, text=True, timeout=60, **QUIET)
    same("why it couldn't start is in the log", (r.returncode != 0, 'Could not import module "server.nothing"' in s.text()), (True, True))


def wrapper(folder: Path, port: int):
    """run_api.ps1 from a copy of the code: its .env says another port than the live server's, and it only stops what runs there."""
    print("run_api.ps1")
    copy = folder / "copy"
    for d in ("server", "web", "scripts"):
        shutil.copytree(ROOT / d, copy / d, ignore=shutil.ignore_patterns("__pycache__"))
    (copy / ".env").write_text(f"PORT={port}\nAUTO_PHOTOS=0\n")
    if port == 8770 or not re.search(rf"^PORT={port}$", (copy / ".env").read_text(), re.M):
        sys.exit("not that port")
    (copy / "data").mkdir()
    env = {k: v for k, v in scratch_env(copy / "data").items() if k != "PORT"}
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]  # it takes python from there: the copy has no venv
    old = copy / "data" / "server.log"
    old.write_text("from before\n", encoding="utf-16")

    def up():
        for _ in range(150):
            try:
                return urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1).status
            except OSError:
                time.sleep(0.2)
        return None

    def stop():  # only what runs from the copy or on its port
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='powershell.exe'\" | Where-Object { $_.ProcessId -ne $PID -and "
                        f"$_.CommandLine -like '*-File*{copy}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force }}; "
                        "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { "
                        f"$_.CommandLine -like '*uvicorn server.app:app*--port {port}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force "
                        "-ErrorAction SilentlyContinue }"], capture_output=True, **QUIET)

    run = lambda: subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(copy / "scripts" / "windows" / "run_api.ps1")],
                                   env=env, cwd=copy, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, **QUIET)
    log = copy / "data" / "logs" / f"server-{date.today()}.log"
    first = run()
    try:
        same("the server is up", up(), 200)
        same("the old log is moved", (old.exists(), len(list(log.parent.glob("server-before-*.log")))), (False, 1))
        t = log.read_text(encoding="utf-8-sig")
        same("the log, in UTF-8, a time on every line", ("Uvicorn running" in t, [x for x in t.splitlines() if not TIME.match(x)]), (True, []))
        same("nothing in start.txt", (log.parent / "start.txt").read_bytes().replace(b"\0", b"").strip(b"\xff\xfe\r\n "), b"")
        second = run()
        time.sleep(4)
        same("started again: the earlier one is stopped, the new one answers", (first.wait(20) is not None, up(), second.poll()), (True, 200, None))
        # the server dies: the line about it, and it comes back
        subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { "
                        f"$_.CommandLine -like '*uvicorn server.app:app*--port {port}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force "
                        "-ErrorAction SilentlyContinue }"], capture_output=True, **QUIET)
        time.sleep(3)
        t = log.read_text(encoding="utf-8-sig")
        same("a server that dies is in the log", bool(re.search(r"T\d\d:\d\d:\d\d  server exited \(-?\d+\); restarting", t)), True)
        time.sleep(8)
        same("and is started again", up(), 200)
        t = log.read_text(encoding="utf-8-sig")
        same("still a time on every line", [x for x in t.splitlines() if not TIME.match(x)], [])
    finally:
        stop()


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__)).resolve()
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8779
    if folder.exists() and any(folder.iterdir()):
        sys.exit("Use an empty folder.")
    scratch_env(folder)  # stops at the real data folder
    files(folder / "files")
    running(folder / "server", port)
    if os.name == "nt":
        wrapper(folder, port + 1)
    sys.exit(report(problems, "The log does what the privacy policy says."))


if __name__ == "__main__":
    main()
