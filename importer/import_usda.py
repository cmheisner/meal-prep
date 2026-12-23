"""
Fill the food catalog (`foods` table) from USDA FoodData Central's SR Legacy data.

SR Legacy is public domain (US government data): ~7,800 generic foods ("Milk, reduced fat, 2%",
"Beans, black, canned") with full nutrition per 100 g and household measures (1 cup = 244 g,
1 container = 170 g). Baby food, fast food, restaurant dishes and lab reference items are left
out, which leaves ~6,800 foods. Each row also gets typical US package sizes from
server/packages.py ("15.5 oz can · 29 oz can").

The download and the database stay on this PC (data/ is gitignored). Rows are keyed by
(source='usda', source_id=fdc_id), so running it again updates them instead of adding copies,
and the foods from the recipe sheet are never touched.

Run from the repo root on the PC (the API can keep running; SQLite is in WAL mode):
    python -m importer.import_usda
    MEALPREP_DATA_DIR=<dir> python -m importer.import_usda      # another database
"""

from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server import packages  # noqa: E402

DATA_DIR = Path(os.environ.get("MEALPREP_DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "mealprep.db"
ZIP_URL = "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip"
ZIP_PATH = DATA_DIR / "usda" / "sr_legacy.zip"

# USDA food_category ids left out: baby foods, fast foods, Alaska Native foods, restaurant
# foods, the old branded set, lab quality-control samples.
SKIP_CATEGORIES = {"3", "21", "24", "25", "26", "27"}
SKIP_WORDS = ("infant formula", "babyfood", "alaska native", "apache", "hopi", "navajo", "shoshone")

# USDA nutrient id -> our column (amounts per 100 g)
NUTRIENTS = {
    "1008": "kcal", "1003": "protein_g", "1005": "carbs_g", "1004": "fat_g", "1079": "fiber_g",
    "2000": "sugar_g", "1258": "sat_fat_g", "1093": "sodium_mg", "1253": "cholesterol_mg",
    "1092": "potassium_mg",
}
NUTR_COLS = list(NUTRIENTS.values())

# Friendlier names for USDA's categories, closer to the sheet's ("Milk", "Beans").
GROUPS = {
    "Dairy and Egg Products": "Dairy & eggs", "Spices and Herbs": "Spices & herbs",
    "Fats and Oils": "Fats & oils", "Poultry Products": "Poultry",
    "Soups, Sauces, and Gravies": "Soups & sauces", "Sausages and Luncheon Meats": "Deli & sausage",
    "Breakfast Cereals": "Cereal", "Fruits and Fruit Juices": "Fruit", "Pork Products": "Pork",
    "Vegetables and Vegetable Products": "Vegetables", "Nut and Seed Products": "Nuts & seeds",
    "Beef Products": "Beef", "Beverages": "Drinks", "Finfish and Shellfish Products": "Seafood",
    "Legume and Legume Products": "Beans & legumes", "Legumes and Legume Products": "Beans & legumes",
    "Lamb, Veal, and Game Products": "Lamb, veal & game", "Baked Products": "Bakery",
    "Sweets": "Sweets", "Cereal Grains and Pasta": "Grains & pasta",
    "Meals, Entrees, and Side Dishes": "Meals & sides", "Snacks": "Snacks",
    "Alcoholic Beverages": "Drinks",
}

# Columns this importer needs. The server adds the same ones at startup (server/app.py init_db);
# they're repeated here so the import also works before the API has been restarted.
NEW_COLUMNS = {
    "source": "TEXT DEFAULT ''", "source_id": "TEXT DEFAULT ''", "serving_g": "REAL",
    "fiber_g": "REAL", "sugar_g": "REAL", "added_sugar_g": "REAL", "sat_fat_g": "REAL", "sodium_mg": "REAL",
    "cholesterol_mg": "REAL", "potassium_mg": "REAL",
    "per100": "TEXT DEFAULT ''", "portions": "TEXT DEFAULT ''", "package": "TEXT DEFAULT ''",
    "edited": "INTEGER DEFAULT 0", "household_id": "INTEGER", "copy_of": "INTEGER",
}

FRACTIONS = {0.25: "¼", 0.5: "½", 0.75: "¾", 0.33: "⅓", 0.333: "⅓", 0.67: "⅔", 0.667: "⅔"}


def fmt_amount(a: float) -> str:
    whole, frac = int(a), round(a - int(a), 3)
    if frac == 0:
        return str(whole)
    sym = FRACTIONS.get(frac) or FRACTIONS.get(round(frac, 2))
    if sym:
        return f"{whole}{sym}" if whole else sym
    return f"{a:g}"


def portion_label(p: dict) -> str:
    """'1 cup', '½ cup, chopped', '1 container (6 oz)'. SR Legacy keeps the unit in `modifier`."""
    amount = float(p["amount"] or 1)
    text = " ".join(x for x in (p["modifier"].strip(), p["portion_description"].strip()) if x)
    return f"{fmt_amount(amount)} {text}".strip()


def download() -> Path:
    if ZIP_PATH.exists():
        return ZIP_PATH
    ZIP_PATH.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {ZIP_URL}", flush=True)
    req = urllib.request.Request(ZIP_URL, headers={"User-Agent": "meal-prep-importer"})
    with urllib.request.urlopen(req, timeout=120) as r:
        tmp = ZIP_PATH.with_suffix(".part")
        tmp.write_bytes(r.read())
        tmp.replace(ZIP_PATH)
    return ZIP_PATH


def read_csv(z: zipfile.ZipFile, name: str):
    path = next(n for n in z.namelist() if n.endswith("/" + name) or n == name)
    with z.open(path) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8"))


def r1(x):
    return None if x is None else round(x, 1)


def build_rows(zip_path: Path) -> list[dict]:
    z = zipfile.ZipFile(zip_path)
    cats = {r["id"]: r["description"] for r in read_csv(z, "food_category.csv")}
    foods = {}
    for r in read_csv(z, "food.csv"):
        name = r["description"].strip()
        if r["food_category_id"] in SKIP_CATEGORIES or any(w in name.lower() for w in SKIP_WORDS):
            continue
        foods[r["fdc_id"]] = {"name": name, "group": GROUPS.get(cats.get(r["food_category_id"], ""), "Other")}
    per100: dict[str, dict] = {k: {} for k in foods}
    for r in read_csv(z, "food_nutrient.csv"):
        col = NUTRIENTS.get(r["nutrient_id"])
        if col and r["fdc_id"] in per100 and r["amount"] != "":
            per100[r["fdc_id"]][col] = float(r["amount"])
    portions: dict[str, list] = {k: [] for k in foods}
    for r in read_csv(z, "food_portion.csv"):
        if r["fdc_id"] in portions and r["gram_weight"]:
            g = float(r["gram_weight"])
            if g > 0:
                portions[r["fdc_id"]].append((int(r["seq_num"] or 0), {"label": portion_label(r), "g": round(g, 1)}))

    out = []
    for fid, f in foods.items():
        n = per100[fid]
        if n.get("kcal") is None:
            continue
        ps = [p for _, p in sorted(portions[fid], key=lambda t: t[0])]
        # USDA lists the everyday measure first (1 cup, 1 slice), but for a whole fruit or vegetable
        # '1 medium' beats '1 cup, mashed'. 100 g when there's no measure at all.
        medium = [p for p in ps if p["label"].startswith("1 medium")]
        if medium and f["group"] in ("Fruit", "Vegetables"):
            ps.remove(medium[0])
            ps.insert(0, medium[0])
        default = ps[0] if ps else {"label": "100 g", "g": 100.0}
        k = default["g"] / 100
        row = {"source": "usda", "source_id": fid, "name": f["name"], "food_group": f["group"],
               "serving": default["label"], "serving_g": default["g"],
               "per100": json.dumps(n, separators=(",", ":")),
               "portions": json.dumps(ps + [{"label": "100 g", "g": 100.0}], separators=(",", ":"), ensure_ascii=False),
               "package": packages.typical(f["name"]) or containers(ps)}
        for col in NUTR_COLS:
            row[col] = r1(n[col] * k) if col in n else None
        out.append(row)
    return out


def containers(ps: list[dict]) -> str:
    """USDA's own package measures ('1 container (6 oz)', '1 can') when no typical size fits."""
    words = ("container", "can ", "can,", "bottle", "package", "jar", "carton", "box", "bag", "pouch")
    hits = [p["label"] for p in ps if any(w in p["label"].lower() + " " for w in words)]
    return " · ".join(dict.fromkeys(hits))


def ensure_columns(con) -> None:
    have = {r[1] for r in con.execute("PRAGMA table_info(foods)")}
    for col, decl in NEW_COLUMNS.items():
        if col not in have:
            con.execute(f"ALTER TABLE foods ADD COLUMN {col} {decl}")
    # As server/app.py's _foods_migrate: these are the shared foods (household_id NULL); a household's own version of
    # one (copy_of) is a row of its own and is left alone.
    con.execute("DROP INDEX IF EXISTS foods_source")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_foods_shared ON foods(source, source_id) "
                "WHERE source <> '' AND household_id IS NULL")


def load(rows: list[dict]) -> tuple[int, int]:
    if not DB_PATH.exists():
        sys.exit(f"{DB_PATH} not found: start the API once so it creates the database")
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    ensure_columns(con)
    have = {r[0] for r in con.execute("SELECT source_id FROM foods WHERE source='usda' AND household_id IS NULL")}
    cols = list(rows[0])
    upd = [c for c in cols if c not in ("source", "source_id")]
    sql = (f"INSERT INTO foods({','.join(cols)}) VALUES({','.join('?' * len(cols))}) "
           f"ON CONFLICT(source, source_id) WHERE source <> '' AND household_id IS NULL DO UPDATE SET "
           + ",".join(f"{c}=excluded.{c}" for c in upd)
           + " WHERE COALESCE(foods.edited, 0) = 0")  # a food changed by hand (Edit food) keeps its changes
    with con:
        con.executemany(sql, [[r[c] for c in cols] for r in rows])
        con.execute("INSERT INTO meta(key,value) VALUES('version','1') "
                    "ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1")
    con.close()
    added = sum(1 for r in rows if r["source_id"] not in have)
    return added, len(rows) - added


def main() -> None:
    rows = build_rows(download())
    added, updated = load(rows)
    with_pkg = sum(1 for r in rows if r["package"])
    print(f"USDA foods: {added} added, {updated} updated ({with_pkg} with package sizes) in {DB_PATH}")


if __name__ == "__main__":
    main()
