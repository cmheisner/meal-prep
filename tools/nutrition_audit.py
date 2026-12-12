"""Nutrition audit: what the recipe library and food catalog are still missing.

Run on the PC:  venv\\Scripts\\python.exe tools\\nutrition_audit.py

Reads API_KEY and PORT from .env and only calls GET endpoints on the local API. (Opening a recipe
lets the server refresh its cached estimate, the same as opening it in the app.) Prints:
- recipes with no calories (none typed, no estimate)
- recipes whose estimate leaves ingredients out (with the items)
- recipes missing a serving size, or with calories typed but protein/carbs/fat empty
- recipes another household owns (they answer 409 to changes; for information)
- catalog foods by source (usda, label, restaurant, own)
Always exits 0.
"""
import json
import sys
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_env() -> dict:
    env = {}
    try:
        for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


class Offline(Exception):
    pass


def make_get(base: str, key: str):
    def get(path: str):
        req = urllib.request.Request(base + path, headers={"X-API-Key": key})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise Offline(f"The API refused the key from .env (HTTP {e.code}).")
            raise Offline(f"The API answered HTTP {e.code} for {path}.")
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
            raise Offline(f"Can't reach the Meal Prep API at {base} ({getattr(e, 'reason', e)}). "
                          "Is the PC on and the MealPrepAPI task running?")
    return get


def main() -> None:
    env = read_env()
    key = env.get("API_KEY", "")
    port = env.get("PORT", "8770") or "8770"
    if not key:
        print("No API_KEY in .env, so the API can't be asked. Nothing to audit.")
        return
    base = f"http://localhost:{port}"
    get = make_get(base, key)
    try:
        recipes = get("/api/recipes")
        with ThreadPoolExecutor(max_workers=6) as pool:
            details = list(pool.map(lambda r: get(f"/api/recipes/{r['id']}"), recipes))
        foods = get("/api/foods?limit=0")
    except Offline as e:
        print(f"Nutrition audit skipped: {e}")
        return

    no_kcal, missed, no_size, no_macros, others = [], [], [], [], []
    for d in sorted(details, key=lambda d: (d.get("title") or "").lower()):
        title = f"#{d['id']} {d.get('title')}"
        calc = d.get("calc") or {}
        typed = d.get("kcal_per_serving")
        if typed is None and calc.get("kcal") is None:
            no_kcal.append(f"{title} ({len(d.get('ingredients') or [])} ingredients)")
        if calc.get("missed"):
            missed.append(f"{title}: {', '.join(calc['missed'])}")
        if not (d.get("serving_size") or "").strip():
            no_size.append(title)
        if typed is not None and any(d.get(k) is None for k in ("protein_g", "carbs_g", "fat_g")):
            gone = [k[:-2] for k in ("protein_g", "carbs_g", "fat_g") if d.get(k) is None]
            no_macros.append(f"{title} ({typed:g} kcal typed; no {', '.join(gone)})")
        if not d.get("mine"):
            others.append(title)

    def section(name, items):
        print(f"\n{name}: {len(items)}")
        for i in items:
            print(f"  - {i}")

    print(f"Nutrition audit, {base}: {len(details)} recipes, {len(foods)} catalog foods")
    section("Recipes with no calories", no_kcal)
    section("Recipes whose estimate leaves ingredients out", missed)
    section("Recipes with no serving size", no_size)
    section("Recipes with calories typed but macros missing", no_macros)
    section("Recipes another household owns (changes answer 409)", others)
    by_source = Counter((f.get("source") or "own") for f in foods)
    print("\nCatalog foods by source:")
    for src, n in by_source.most_common():
        print(f"  {src}: {n}")
    rest = Counter((f.get("food_group") or "") for f in foods if f.get("source") == "restaurant")
    if rest:
        print("Restaurant dishes by cuisine: " + ", ".join(f"{k.split('·')[-1].strip()} {n}" for k, n in rest.most_common()))
    print("\nSummary: " + "; ".join([f"{len(no_kcal)} with no calories", f"{len(missed)} with missed ingredients",
                                     f"{len(no_size)} without serving size", f"{len(no_macros)} missing macros",
                                     f"{len(others)} owned by another household",
                                     f"{by_source.get('restaurant', 0)} restaurant dishes"]))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # an audit never fails the caller
        print(f"Nutrition audit stopped: {e}")
    sys.exit(0)
