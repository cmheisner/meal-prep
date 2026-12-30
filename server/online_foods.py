"""
Brand-name foods the catalog doesn't have, looked up online when the person asks (Log food -> Search online).

USDA FoodData Central's branded foods (manufacturer label data) first, Open Food Facts when that fails or
finds nothing. FDC_API_KEY in .env (free from api.data.gov) raises USDA's limit to 1,000 searches an hour;
without it the shared DEMO_KEY allows only about 10. Nothing is saved here: the app saves a food once it's logged (POST /api/foods/label).
Results have the catalog's shape (per serving, plus per100 and portions) so the app treats them alike.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from functools import lru_cache

from server.deadline import Deadline, opener

UA = "MealPrepHomeApp/1.0 (personal recipe app; food lookup)"
FDC_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
OFF_SEARCH_URL = "https://search.openfoodfacts.org/search"
MAX_ANSWER = 10_000_000  # bytes: a longer one is cut, so it isn't JSON any more
OFF_FIELDS = "product_name,brands,serving_size,serving_quantity,nutriments"
# our column: (FoodData Central nutrient number, Open Food Facts nutriment, factor from OFF's unit)
NUTRIENTS = {
    "kcal": ("208", "energy-kcal", 1), "protein_g": ("203", "proteins", 1), "carbs_g": ("205", "carbohydrates", 1),
    "fat_g": ("204", "fat", 1), "fiber_g": ("291", "fiber", 1), "sugar_g": ("269", "sugars", 1),
    "added_sugar_g": ("539", "added-sugars", 1),
    "sat_fat_g": ("606", "saturated-fat", 1), "sodium_mg": ("307", "sodium", 1000),
    "cholesterol_mg": ("601", "cholesterol", 1000), "potassium_mg": ("306", "potassium", 1000),
}


def _get_json(url: str, params: dict) -> dict:
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}", headers={"User-Agent": UA})
    with Deadline(20) as d, opener(d).open(req, timeout=12) as r:
        return json.loads(r.read(MAX_ANSWER))


def _num(v):
    try:
        x = float(v)
        return x if x >= 0 else None
    except (TypeError, ValueError):
        return None


def _tidy(text: str) -> str:
    """'THOMAS', MINI BAGELS' -> 'Thomas', mini bagels'; mixed case is left as written."""
    t = " ".join(str(text or "").split()).strip(" ,")
    return t.title().replace("'S ", "'s ") if t.isupper() else t


def _food(name, brand, serving, g, per100: dict, source: str, need_kcal: bool = True) -> dict | None:
    name, brand = _tidy(name), _tidy(str(brand or "").split(",")[0])
    if not name or need_kcal and per100.get("kcal") is None:
        return None
    # 'Everything Bagels, Everything': a flavor already in the name isn't repeated
    head, _, tail = name.rpartition(", ")
    if head and set(tail.lower().split()) <= set(re.findall(r"[^\s,]+", head.lower())):
        name = head
    # search only looks at the name, so the brand has to be in it
    plain = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    if brand and plain(brand) not in plain(name):
        name = f"{brand} {name}"
    g = g or 100
    # '1 bagel (85 g)' -> '1 bagel': the weight is added back when it's shown and saved
    serving = re.sub(r"\s*\([^)]*\)\s*$", "", " ".join(str(serving or "").split())).lower()
    serving = re.sub(r"\bonz\b", "oz", serving)
    if re.fullmatch(r"[\d.]+\s*(g|grm|ml|mlt)?", serving):
        serving = ""
    label = serving or f"{g:g} g"
    return {
        "name": name[:120], "brand": brand[:60], "source": source, "food_group": brand,
        "serving": f"{serving} ({g:g} g)" if serving else label, "serving_label": serving, "serving_g": g,
        **{k: None if v is None else round(v * g / 100, 2) for k, v in per100.items()},
        "per100": json.dumps({k: v for k, v in per100.items() if v is not None}),
        "portions": json.dumps([{"label": label, "g": g}] + ([{"label": "100 g", "g": 100}] if g != 100 else [])),
    }


def _fdc(q: str) -> list:
    data = _get_json(FDC_URL, {"api_key": os.environ.get("FDC_API_KEY") or "DEMO_KEY", "query": q,
                               "dataType": "Branded", "pageSize": 100})
    out = []
    for f in data.get("foods", []):
        # search results give nutrients per 100 g (or 100 ml)
        by_no = {str(n.get("nutrientNumber")): _num(n.get("value")) for n in f.get("foodNutrients", [])}
        unit = str(f.get("servingSizeUnit") or "").lower()
        g = _num(f.get("servingSize")) if unit in ("g", "grm", "ml", "mlt") else None
        out.append(_food(f.get("description"), f.get("brandName") or f.get("brandOwner"),
                         f.get("householdServingFullText") if g else "", g,
                         {k: by_no.get(no) for k, (no, _, _) in NUTRIENTS.items()}, "fdc"))
    return out


def _off_foods(products: list) -> list:
    out = []
    for p in products:
        n = p.get("nutriments") or {}
        per100 = {}
        for k, (_, key, factor) in NUTRIENTS.items():
            v = _num(n.get(f"{key}_100g"))
            per100[k] = None if v is None else round(v * factor, 3)
        g = _num(p.get("serving_quantity"))
        g = g if g and g >= 5 else None  # volunteers sometimes enter '1 g' for one piece
        brand = p.get("brands")
        if isinstance(brand, list):  # the search service: ['xx:thomas']
            brand = str(brand[0] if brand else "").split(":")[-1].replace("-", " ").title()
        out.append(_food(p.get("product_name"), brand, p.get("serving_size") if g else "", g, per100, "off"))
    return out


def _off(q: str) -> list:
    """Its search wants every word, and volunteers name things loosely: when that finds nothing, any of the
    words will do and _rank puts the closest first."""
    ask = lambda query: _get_json(OFF_SEARCH_URL, {"q": query, "page_size": 50, "fields": OFF_FIELDS}).get("hits", [])
    words = re.findall(r"[\w']+", q.lower())
    return _off_foods(ask(" ".join(words)) or (ask(" OR ".join(words)) if len(words) > 1 else []))


def _rank(q: str):
    """Foods that ARE what was typed first: for 'everything bagel', bagels before bagel-seasoned cashews
    (the last word typed is what the thing is, and it ends the name up to the first comma), then the ones with
    more of the typed words. The site's own order breaks ties."""
    words = [w.rstrip("s") for w in re.findall(r"[a-z0-9]+", q.lower().replace("'", ""))]

    def key(f):
        name = f["name"].lower().replace("'", "")
        head = re.findall(r"[a-z0-9]+", name.split(",")[0])
        is_it = bool(words and head) and head[-1].rstrip("s") == words[-1]
        return (not is_it, -sum(w in name for w in words))
    return key


@lru_cache(maxsize=100)
def search(q: str) -> list:
    """Up to 20 foods, one per name + serving. Raises when no site answers (which isn't cached)."""
    error, found = None, []
    for site in (_fdc, _off):
        try:
            found = [f for f in site(q) if f]
        except (OSError, ValueError) as e:  # offline, rate limited, or not JSON
            error = e
            continue
        if found:
            break
    if not found and error:
        raise error
    found.sort(key=_rank(q))
    seen, out = set(), []
    for f in found:
        key = (f["name"].lower(), f["serving"])
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out[:20]
