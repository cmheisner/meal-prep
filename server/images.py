"""
Finds a food photo for a recipe on Wikimedia Commons (free licences, no API key), and a picture of a single
food from the pre-made AI library (data/itempics).

Only the recipe title goes out. The image is downloaded once and stored with the other photos
on the PC (kind 'professional'), so it is backed up and never served from Commons afterwards.
The caption keeps the author and licence, which the CC licences ask for.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

UA = "MealPrepHomeApp/1.0 (personal recipe app; image lookup)"
API = "https://commons.wikimedia.org/w/api.php"
# Commons licences a paid app may use (with the credit shown). Non-commercial, no-derivatives, fair use
# and unknown licences are skipped.
OK_LICENCE = re.compile(r"^(cc0|public domain|pd\b|no restrictions|attribution$|cc by(-sa)? \d)", re.I)
FILLER = {"easy", "best", "the", "a", "an", "my", "homemade", "simple", "quick", "with", "and", "or", "of", "in",
          "on", "for", "style", "healthy", "perfect", "ultimate", "favorite", "favourite", "classic", "recipe"}
BAD = re.compile(r"mise|ingredient|uncooked|logo|map|festival|event|shop|store|market|book|archive|scan|page|\((1[6-8]\d\d|19[0-6]\d)\)|diagram|chart|label|packag|menu|sign|poster|icon|drawing|illustration|\.svg|\.pdf|\.tif",
                 re.I)
CATEGORY_HINT = {"Smoothies": "smoothie", "Desserts": "cake", "Baking": "baked", "Breakfast": "breakfast",
                 "Cocktails": "cocktail", "Drinks": "drink", "Snacks": "snack"}


class RateLimited(Exception):
    """The image site asked us to slow down (HTTP 429)."""


def _get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise RateLimited() from e
        raise


def _stems(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in FILLER}


def _queries(title: str, category: str) -> list[tuple[str, int]]:
    """(search text, how many of its words a result's file name must contain)."""
    words = [w for w in re.sub(r"[^A-Za-z ]+", " ", title.replace("'s", "")).split() if w.lower() not in FILLER]
    hint = CATEGORY_HINT.get(category, "")
    if not words:
        return [(hint, 1)] if hint else []
    qs = []
    if hint and hint not in title.lower():
        qs.append((" ".join(words + [hint]), min(2, len(words) + 1)))
    qs.append((" ".join(words), min(2, len(words))))
    if len(words) > 2:
        qs.append((" ".join(words[-2:] + ([hint] if hint else [])), 2))
    if hint and len(words) > 1:
        qs.append((f"{words[-1]} {hint}", 2))
    return list(dict.fromkeys(qs))


DRINK_WORDS = {"juice", "smoot", "drink", "cockt", "glass", "shake"}


def _commons(q: str, need: int, must: set[str] = frozenset()) -> list[dict]:
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": "6",
        "gsrsearch": f"{q} filetype:bitmap", "gsrlimit": "20", "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata", "iiurlwidth": "1200",
    }
    data = json.loads(_get(API + "?" + urllib.parse.urlencode(params)))
    pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    want = _stems(q)
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        name = p.get("title", "")
        if ii.get("mime") not in ("image/jpeg", "image/png") or BAD.search(name):
            continue
        got = _stems(name)
        if len(want & got) < need:  # the file name has to be about this food
            continue
        if must and not (must & got):  # a juice photo has to say juice/smoothie/drink
            continue
        w, h = ii.get("width", 0), ii.get("height", 0)
        if w < 500 or h < 350 or w / max(h, 1) > 2.2 or h / max(w, 1) > 1.6:
            continue
        meta = ii.get("extmetadata") or {}
        val = lambda k: re.sub(r"<[^>]+>", "", (meta.get(k) or {}).get("value", "")).strip()
        if not OK_LICENCE.match(val("LicenseShortName")):  # see OK_LICENCE
            continue
        out.append({
            "url": ii.get("thumburl") or ii.get("url"), "page": ii.get("descriptionurl", ""),
            "credit": ", ".join(x for x in (val("Artist")[:80] or "Wikimedia Commons", val("LicenseShortName")[:40]) if x),
        })
    return out


def find_photo(title: str, category: str = "", exclude: set[str] = frozenset()) -> dict | None:
    """Best match not in `exclude` (pages already used): {'bytes','content_type','page','credit'}."""
    must = DRINK_WORDS if category in ("Smoothies", "Drinks", "Cocktails") else set()
    for q, need in _queries(title, category):
        for source in (_commons,):
            try:
                hits = source(q, need, must)
            except RateLimited:
                raise
            except Exception:
                continue
            for h in hits:
                if h["page"] in exclude:
                    continue
                try:
                    blob = _get(h["url"], timeout=30)
                except RateLimited:
                    raise
                except Exception:
                    continue
                ctype = "image/png" if blob[:4] == b"\x89PNG" else "image/jpeg"
                return {"bytes": blob, "content_type": ctype, "page": h["page"], "credit": "Photo: " + h["credit"]}
    return None


# ---------------------------------------------------------------- single foods ("rice", "milk")
# Pictures of ~1000 single foods were made ahead on the owner's PC (FLUX.1 schnell, tools/imagegen) and
# live in ITEM_DIR (data/itempics: index.json maps a food name to its .jpg). Nothing is looked up online.
# An item is matched to a name by its words (see _item_match). app.py sets ITEM_DIR.
ITEM_DIR: Path | None = None
AI_CAPTION = "AI-generated image"


def _ingredient_names() -> dict[str, str]:
    """{food name: file name}, re-read when index.json changes."""
    f = ITEM_DIR / "index.json" if ITEM_DIR else None
    if not f or not f.exists():
        return {}
    return json.loads(f.read_text(encoding="utf-8"))


def _item_match(words: tuple, names: list[str], words_of, loose: bool = False) -> list[str]:
    """Ingredient names that fit `words` (the item's words, singular, no descriptors), best first.
    Exact match; else a name whose words are all in the item and end with the same word
    ('white rice' -> 'Rice', never 'Rice Vinegar'); else the item ends with the name run together
    ('canned sweet corn' -> 'Sweetcorn'). `loose` (Find another) then adds any name ending with
    the same word ('white rice' -> 'Jasmine Rice')."""
    if not words:
        return []
    joined = "".join(words)
    exact, sub, glued, near = [], [], [], []
    for n in names:
        w = words_of(n)
        if not w:
            continue
        if w == words:
            exact.append((len(n.split()), n))  # 'Tomatoes' before 'Chopped Tomatoes'
        elif w[-1] == words[-1] and set(w) <= set(words):
            sub.append((len(w), n))
        elif len("".join(w)) >= 4 and joined.endswith("".join(w)):
            glued.append((len("".join(w)), n))
        elif loose and w[-1] == words[-1]:
            near.append((len(w), n))
    return [n for _, n in sorted(exact)] + [n for _, n in sorted(sub, reverse=True)] + [n for _, n in sorted(glued, reverse=True)] + [n for _, n in sorted(near)]


def find_item(words: tuple, words_of, exclude: set[str] = frozenset(), loose: bool = False) -> dict | None:
    """A pre-made picture of a single food: {'bytes','content_type','page','credit'} or None.
    `page` is 'ai:<name>' (never a link), so "Find another" can go round the matches."""
    index = _ingredient_names()
    for n in _item_match(words, list(index), words_of, loose):
        page = "ai:" + n
        f = ITEM_DIR / index[n]
        if page in exclude or not f.is_file():
            continue
        return {"bytes": f.read_bytes(), "content_type": "image/jpeg", "page": page, "credit": AI_CAPTION}
    return None
