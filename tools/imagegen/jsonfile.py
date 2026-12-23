"""The JSON files gen.py, review.py and swap.py share (decisions, manifest, the picture library's index). Several of
them can be at work at once, so: read just before changing, hold the lock over read and write, and replace the file
in one step so nobody reads half of it."""
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path


def _patiently(fn):
    """Windows refuses to replace or open a file for the moment another program is doing the other."""
    for i in range(100):
        try:
            return fn()
        except PermissionError:
            if i == 99:
                raise
            time.sleep(0.05)


def jload(p: Path, default):
    """The file's content; `default` only when there is no file. A file that can't be read raises: taking it for
    empty and writing it back would lose every decision in it."""
    try:
        return json.loads(_patiently(lambda: p.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return default


def write_json(p: Path, data, **more) -> None:
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=1, **more), encoding="utf-8")
    _patiently(lambda: os.replace(tmp, p))


@contextmanager
def locked(p: Path):
    """One program or thread at a time for reading and rewriting `p`. A lock left by a stopped program expires."""
    lock = p.with_name(p.name + ".lock")
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            break
        except (FileExistsError, PermissionError):
            try:
                if time.time() - lock.stat().st_mtime > 60:
                    lock.unlink()
            except OSError:
                pass
            time.sleep(0.05)
    try:
        yield
    finally:
        _patiently(lambda: lock.unlink(missing_ok=True))
