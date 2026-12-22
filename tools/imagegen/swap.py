"""Swap the approved AI pictures into the live data. Keeps a backup first.

  python swap.py              # dry run: says what would change
  python swap.py --apply      # backs up, then swaps every picture marked "keep" in the review page

What --apply does (only for pictures marked keep in data/aigen/decisions.json):
  * backs up data/mealprep.db (SQLite backup) and the old picture files to data/backups/pre-aigen-<stamp>/
  * for each TheMealDB cover / item picture row: writes the new .jpg into data/photos/, points the row at it,
    caption "AI-generated image", source_url "ai:flux1-schnell" (no link); the row id, votes and covers stay
  * copies every kept food picture to data/itempics/ + index.json, the pre-made library images.find_item reads
Safe to run while the API is up (short writes in WAL mode). Use MEALPREP_DATA_DIR to point at a scratch copy.
"""
import argparse, json, os, secrets, shutil, sqlite3, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("MEALPREP_DATA_DIR", ROOT / "data"))
OUT = ROOT / "data" / "aigen"
CAPTION, SOURCE = "AI-generated image", "ai:flux1-schnell"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--decisions", default=str(OUT / "decisions.json"), help="keep/redo file (tests use a scratch one)")
    a = ap.parse_args()
    man = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    dec = json.loads(Path(a.decisions).read_text(encoding="utf-8"))
    keep = {k: j for k, j in man.items() if dec.get(k) == "keep" and (OUT / "img" / f"{k}.jpg").exists()}
    rows = sum(len(j["photo_ids"]) for j in keep.values())
    lib = [j for j in keep.values() if j["kind"] == "item"]
    print(f"{len(keep)} kept pictures -> {rows} photo rows to swap, {len(lib)} food pictures for the library")
    print(f"{sum(1 for v in dec.values() if v == 'redo')} marked redo, {len(man) - len(keep)} not kept (left as they are)")
    if not a.apply:
        print("dry run: add --apply to do it")
        return
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bak = DATA / "backups" / f"pre-aigen-{stamp}"
    (bak / "photos").mkdir(parents=True)
    src = sqlite3.connect(DATA / "mealprep.db")
    dst = sqlite3.connect(bak / "mealprep.db")
    src.backup(dst)
    dst.close()
    con = sqlite3.connect(DATA / "mealprep.db", timeout=30)
    old_files = []
    n = 0
    for k, j in keep.items():
        blob = (OUT / "img" / f"{k}.jpg").read_bytes()
        for pid in j["photo_ids"]:
            r = con.execute("SELECT filename FROM photos WHERE id=?", (pid,)).fetchone()
            if not r:
                continue
            new = f"{int(time.time())}_{secrets.token_hex(4)}.jpg"
            (DATA / "photos" / new).write_bytes(blob)
            con.execute("UPDATE photos SET filename=?, content_type='image/jpeg', caption=?, source_url=? WHERE id=?",
                        (new, CAPTION, SOURCE, pid))
            old = DATA / "photos" / Path(r[0]).name
            if old.exists():
                shutil.copy2(old, bak / "photos" / old.name)
                old_files.append(old)
            n += 1
    con.commit()
    con.close()
    for f in old_files:
        f.unlink(missing_ok=True)
    pics = DATA / "itempics"
    pics.mkdir(exist_ok=True)
    idx = json.loads((pics / "index.json").read_text(encoding="utf-8")) if (pics / "index.json").exists() else {}
    for j in lib:
        f = f"{j['id'][5:]}.jpg"
        shutil.copy2(OUT / "img" / f"{j['id']}.jpg", pics / f)
        for name in j.get("src_names") or [j["name"]]:
            idx[name] = f
        idx[j["name"]] = f
    (pics / "index.json").write_text(json.dumps(idx, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"swapped {n} rows; backup in {bak}; library has {len(idx)} names")
    print("To undo: stop MealPrepAPI, copy the backup mealprep.db over data/mealprep.db and the backup photos/ back.")


if __name__ == "__main__":
    main()
