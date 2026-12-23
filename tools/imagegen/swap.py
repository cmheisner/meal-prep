"""Swap the approved AI pictures into the live data. Keeps a backup first.

  python swap.py              # dry run: says what would change
  python swap.py --apply      # backs up, then swaps every picture marked "keep" in the review page

What --apply does (only for pictures marked keep in data/aigen/decisions.json):
  * backs up data/mealprep.db (SQLite backup) and the old picture files to data/backups/pre-aigen-<stamp>/
  * for each cover / item picture row that still holds a TheMealDB picture (source_url): writes the new .jpg into
    data/photos/, points the row at it, caption "AI-generated image", source_url "ai:flux1-schnell" (no link); the row
    id, votes and covers stay. Rows that have something else by now are left alone, so it is safe to run again.
  * copies every kept food picture to data/itempics/ + index.json, the pre-made library images.find_item reads
  * forgets "no picture found" for foods the library has a picture of now, so the server's background finder fills
    them. Not for a picture removed on purpose, nor for rows from before the server recorded which it was.
Safe to run while the API is up (short writes in WAL mode). Restart the server on the current code first.
MEALPREP_DATA_DIR points it at another data folder (database, photos/, aigen/), for tests.
"""
import argparse, json, os, secrets, shutil, sqlite3, sys, time, urllib.parse
from pathlib import Path

import gen
from jsonfile import jload, locked, write_json

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT))
from server import images  # noqa: E402: the server's own matching, without starting the server
from server.foodwords import item_words  # noqa: E402

DATA = Path(os.environ.get("MEALPREP_DATA_DIR") or ROOT / "data")
OUT = DATA / "aigen"
CAPTION, SOURCE = "AI-generated image", "ai:flux1-schnell"
OLD = "source_url LIKE '%themealdb%'"  # the only rows there are to replace


def put(src: Path, dest: Path) -> None:
    """Copy a file into place in one step: the server may be reading the library."""
    if dest.is_file() and dest.read_bytes() == src.read_bytes():
        return
    tmp = dest.with_name(dest.name + ".tmp")
    shutil.copyfile(src, tmp)
    os.replace(tmp, dest)


def fits(j: dict, url: str) -> bool:
    """Is the picture in this row the kind this one was made to replace? (Ids of rows deleted before the server kept
    track could be given out again.)"""
    if "/images/ingredients/" not in url:
        return j["kind"] == "cover"
    name = urllib.parse.unquote(url.rsplit("/", 1)[-1]).replace("-Small.png", "").strip()
    return j["kind"] == "item" and gen.slug(name) == j["id"][5:]


def swap_rows(con, todo: dict[int, Path], bak: Path) -> int:
    """todo: photo id -> new picture. A row never points at a file that isn't there, and old files go only after the
    change is committed."""
    (bak / "photos").mkdir(parents=True)
    dst = sqlite3.connect(bak / "mealprep.db")
    con.backup(dst)
    dst.close()
    old, new = {}, {}
    for pid in todo:
        r = con.execute("SELECT filename FROM photos WHERE id=?", (pid,)).fetchone()
        if r:
            old[pid] = DATA / "photos" / Path(r[0]).name
            if old[pid].is_file():
                shutil.copy2(old[pid], bak / "photos" / old[pid].name)
    done = []
    try:
        for pid in old:
            new[pid] = DATA / "photos" / f"{int(time.time())}_{secrets.token_hex(4)}.jpg"
            shutil.copyfile(todo[pid], new[pid])
        for pid, f in new.items():
            cur = con.execute(f"UPDATE photos SET filename=?, content_type='image/jpeg', caption=?, source_url=?, bytes=? "
                              f"WHERE id=? AND {OLD}", (f.name, CAPTION, SOURCE, f.stat().st_size, pid))
            if cur.rowcount:
                done.append(pid)
        con.commit()
    except BaseException:
        con.rollback()
        for f in new.values():
            f.unlink(missing_ok=True)
        raise
    for pid, f in new.items():
        if pid not in done:  # changed in the app meanwhile
            f.unlink(missing_ok=True)
    for pid in done:
        if con.execute("SELECT 1 FROM photos WHERE filename=?", (old[pid].name,)).fetchone():
            continue
        try:
            old[pid].unlink(missing_ok=True)
        except OSError:  # being read right now: the server removes it at its next start (table gone_files)
            pass
    return len(done)


def fill_library(lib: list[dict]) -> int:
    pics = DATA / "itempics"
    pics.mkdir(exist_ok=True)
    with locked(pics / "index.json"):
        was = jload(pics / "index.json", {})
        idx = dict(was)
        for j in lib:
            f = f"{j['id'][5:]}.jpg"
            put(OUT / "img" / f"{j['id']}.jpg", pics / f)
            for name in [*(j.get("src_names") or []), j["name"]]:
                idx[name] = f
        if idx != was:
            write_json(pics / "index.json", idx, ensure_ascii=False)
    return len(idx)


def forget_misses(con) -> None:
    """item_tried rows the library can answer now. removed: 0 = nothing was found, 1 = removed on purpose, NULL = from
    before the server recorded it (either, so left alone)."""
    if "removed" not in [r[1] for r in con.execute("PRAGMA table_info(item_tried)")]:
        print("No food is tried again: the database is from before the server recorded why a food has no picture. "
              "Restart MealPrepAPI on the current code and run this again.")
        return
    images.ITEM_DIR = DATA / "itempics"
    again, unsure = [], []
    for key, removed in con.execute("SELECT item_key, removed FROM item_tried WHERE found=0").fetchall():
        if removed != 1 and images.find_item(tuple(key.split()), item_words):
            (again if removed == 0 else unsure).append(key)
    con.executemany("DELETE FROM item_tried WHERE item_key=? AND found=0 AND removed=0", [(k,) for k in again])
    con.commit()
    print(f"{len(again)} foods without a picture are tried again (the server does that when a list is next opened)")
    if unsure:
        print(f"{len(unsure)} left as they are: no record whether their picture was removed on purpose. Use 'Find one online' on "
              f"the food if you want one: {', '.join(sorted(unsure))}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--decisions", default=str(OUT / "decisions.json"), help="keep/redo file (tests use a scratch one)")
    a = ap.parse_args()
    man = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    dec = json.loads(Path(a.decisions).read_text(encoding="utf-8"))
    keep = {k: j for k, j in man.items() if dec.get(k) == "keep" and (OUT / "img" / f"{k}.jpg").exists()}
    lib = [j for j in keep.values() if j["kind"] == "item"]
    # build_jobs adds the rows that got one of these pictures after it was made
    rows_of = {j["id"]: j["photo_ids"] for j in gen.build_jobs(man)}
    wanted = {pid: k for k in keep for pid in rows_of.get(k, [])}
    con = sqlite3.connect(DATA / "mealprep.db", timeout=30)
    old_rows = dict(con.execute(f"SELECT id, source_url FROM photos WHERE {OLD}").fetchall())
    todo = {pid: OUT / "img" / f"{k}.jpg" for pid, k in wanted.items() if pid in old_rows and fits(keep[k], old_rows[pid])}
    print(f"{len(keep)} kept pictures -> {len(todo)} photo rows to swap, {len(lib)} food pictures for the library")
    print(f"{len(wanted) - len(todo)} rows skipped: swapped already, removed, or with another picture by now")
    print(f"{len(old_rows) - len(todo)} rows will still hold a TheMealDB picture: none is kept for them yet")
    print(f"{sum(1 for v in dec.values() if v == 'redo')} marked redo, {len(man) - len(keep)} not kept (left as they are)")
    if not a.apply:
        con.close()
        print("dry run: add --apply to do it")
        return
    if todo and not con.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='photos_swapped'").fetchone():
        con.close()
        sys.exit("Nothing done: this database doesn't record replaced photo files yet, and server\\backup.py would then "
                 "keep them all on Google Drive and report it. Restart MealPrepAPI on the current code first.")
    bak = DATA / "backups" / f"pre-aigen-{time.strftime('%Y%m%d-%H%M%S')}"
    n = swap_rows(con, todo, bak) if todo else 0
    names = fill_library(lib)
    forget_misses(con)
    con.close()
    print(f"swapped {n} rows; library has {names} names" + (f"; backup in {bak}" if todo else ""))
    if n:
        print("To undo: stop MealPrepAPI, copy the backup mealprep.db over data/mealprep.db and the backup photos/ back.")
        print("server\\backup.py takes the replaced files off the Drive copy over the next night or two (at most half of "
              "the copy, or 200, a night); no --remove-anyway is needed.")


if __name__ == "__main__":
    main()
