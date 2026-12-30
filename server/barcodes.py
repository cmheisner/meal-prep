"""Product barcodes: the number itself, and what Open Food Facts knows about it (GET /api/foods/barcode).

The picture is read on the phone (web/barcode.js); only the number gets here, and only the number goes on to Open Food
Facts. Nothing is saved here. Its numbers are typed in by volunteers, so what can't be true is taken out and named (`odd`),
and what isn't there stays None: never a zero.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

from server import online_foods

# OFF_BASE: for tools/barcode_check.py, which puts a stand-in here
OFF_PRODUCT_URL = (os.environ.get("OFF_BASE") or "https://world.openfoodfacts.org") + "/api/v2/product/"
FIELDS = "code,product_name,brands,quantity,serving_size,serving_quantity,serving_quantity_unit,nutriments"
MAX_BYTES, SECONDS = 1_000_000, 10
FOUND_FOR, NOT_FOUND_FOR, KEEP = 6 * 3600, 600, 500
_seen: dict[str, tuple[float, dict | None]] = {}  # number -> (good until, product)


def _check_digit(d: str) -> str:
    """For the digits before it: 3, 1, 3... counted from the right."""
    return str(-sum(int(c) * (1 if i % 2 else 3) for i, c in enumerate(reversed(d))) % 10)


def _upc_e(d: str) -> str:
    """The 12 digits a short UPC-E (8 digits) stands for."""
    n, x, last, check = d[0], d[1:6], d[6], d[7]
    if last in "012":
        body = x[:2] + last + "0000" + x[2:]
    elif last == "3":
        body = x[:3] + "00000" + x[3:]
    elif last == "4":
        body = x[:4] + "00000" + x[4]
    else:
        body = x + "0000" + last
    return n + body + check


def number(code, kind: str = "") -> str | None:
    """A barcode as 13 digits, the same for every way of writing it (UPC-A gets a 0 in front, EAN-8 five of them, UPC-E is
    written out). None when it isn't one or its check digit is wrong. kind: 'upc_e' or 'ean_8' when the scanner knows;
    8 typed digits can be either (a real EAN-8 doesn't start with 0)."""
    d = re.sub(r"[\s-]", "", str(code or ""))
    if not re.fullmatch(r"[0-9]{8}|[0-9]{12,13}", d) or not int(d):
        return None
    good = lambda x: _check_digit(x[:-1]) == x[-1]
    if len(d) > 8:
        return d.zfill(13) if good(d) else None
    short = _upc_e(d) if d[0] in "01" and kind != "ean_8" else ""
    ways = [(good(short), short) if short else (False, ""), (good(d) and kind != "upc_e", d)]
    if d[0] == "1":
        ways.reverse()
    return next((x.zfill(13) for ok, x in ways if ok), None)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_open = urllib.request.build_opener(_NoRedirect).open


def _fetch(code: str) -> dict | None:
    """The product as Open Food Facts has it; None when it has none. OSError or ValueError when it doesn't answer properly."""
    short = code[5:] if code.startswith("00000") else code
    req = urllib.request.Request(f"{OFF_PRODUCT_URL}{short}?fields={FIELDS}", headers={"User-Agent": online_foods.UA})
    end, got = time.monotonic() + SECONDS, b""
    try:
        with _open(req, timeout=6) as r:
            while part := r.read1(65536):
                got += part
                if len(got) > MAX_BYTES or time.monotonic() > end:
                    raise ValueError("too big or too slow")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    data = json.loads(got)
    if not isinstance(data, dict):
        raise ValueError("not a product")
    p = data.get("product")
    return p if isinstance(p, dict) and data.get("status") != 0 else None


def _text(v, n: int) -> str:
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", v).split())[:n] if isinstance(v, str) else ""


def _numbers(n: dict, serving: float | None) -> tuple[dict, list]:
    """Per 100 g in our columns, without what can't be true, and which those were."""
    per100 = {}
    for k, (_, key, factor) in online_foods.NUTRIENTS.items():
        v = online_foods._num(n.get(f"{key}_100g"))
        per100[k] = None if v is None else round(v * factor, 3)
    if per100["kcal"] is None and (kj := online_foods._num(n.get("energy_100g"))) is not None:
        per100["kcal"] = round(kj / 4.184, 1)
    odd = []

    def drop(*keys):
        for k in keys:
            if per100[k] is not None:
                per100[k] = None
                odd.append(k)

    for k, v in list(per100.items()):
        if v is not None and v > (930 if k == "kcal" else 60000 if k.endswith("_mg") else 100.5):
            drop(k)
    if (per100["sodium_mg"] or 0) > 40000 or (per100["sodium_mg"] or 0) * (serving or 0) / 100 > 8000:  # mg typed as g
        drop("sodium_mg")
    main = ("protein_g", "carbs_g", "fat_g")
    if sum(per100[k] or 0 for k in main) > 106:
        drop(*main)
    # (not fiber: Europe counts it beside the carbs, not in them)
    for part, whole in (("sugar_g", "carbs_g"), ("sat_fat_g", "fat_g"), ("added_sugar_g", "sugar_g")):
        a, b = per100[part], per100[whole]
        if a is None or b is None or a <= b:
            continue
        if a <= b * 1.1 + 0.5:  # rounding on the label
            per100[part] = b
        else:
            drop(part)
    if per100["kcal"] is not None and all(per100[k] is not None for k in main):
        by_parts = 4 * per100["protein_g"] + 4 * per100["carbs_g"] + 9 * per100["fat_g"]
        # kJ typed as kcal is 4 times too much; alcohol has calories of its own, up to about 300. A 0 with food in it is a gap
        if per100["kcal"] > 300 + 2 * by_parts or (per100["kcal"] == 0 and by_parts > 20):
            drop("kcal")
    return per100, odd


def _product(p: dict) -> dict | None:
    n = p.get("nutriments")
    name, brand = _text(p.get("product_name"), 120), _text(p.get("brands"), 200).split(",")[0].strip()[:60]
    if not name:
        name, brand = brand, ""
    if not name:
        return None
    g = online_foods._num(p.get("serving_quantity"))
    g = round(g, 1) if g and 5 <= g <= 2000 else None  # volunteers sometimes enter '1 g' for one piece
    per100, odd = _numbers(n if isinstance(n, dict) else {}, g)
    first = re.sub(r"[^a-z0-9]", "", (re.split(r"[\s-]", brand)[0]).lower())
    known = bool(first) and first in re.sub(r"[^a-z0-9]", "", name.lower())  # 'Coca-Cola Services' and 'Coca-Cola Original'
    serving = _text(p.get("serving_size"), 60) if g else ""
    f = online_foods._food(name, "" if known else brand, serving, g, per100, "off", need_kcal=False)
    if not f:
        return None
    ml = g and (p.get("serving_quantity_unit") == "ml" or re.fullmatch(r"[\d.,\s]+ml", serving.lower()))
    if ml and not f["serving_label"]:
        f["serving"] = f["serving_label"] = f"{g:g} ml"
        f["portions"] = f["portions"].replace(f'"{g:g} g"', f'"{g:g} ml"', 1)
    f["brand"] = f["food_group"] = online_foods._tidy(brand)
    f["package"], f["odd"] = _text(p.get("quantity"), 40), odd
    return f


def known(code: str) -> bool:
    """Is the answer still here, so nobody has to be asked?"""
    return code in _seen and _seen[code][0] > time.time()


def product(code: str) -> dict | None:
    """The product with this number() as a food in the catalog's shape (as online_foods.search gives them), or None when Open
    Food Facts doesn't have it. Raises when it doesn't answer, and that isn't kept."""
    if known(code):
        return _seen[code][1]
    p = _fetch(code)
    f = _product(p) if p else None
    if len(_seen) >= KEEP:
        _seen.clear()
    _seen[code] = (time.time() + (FOUND_FOR if f else NOT_FOUND_FOR), f)
    return f
