"""Import a recipe from a web page link.

Most recipe sites (and the WordPress recipe plugins food blogs use) put the recipe in the page as
schema.org JSON-LD for search engines. We read that; pages without it fall back to microdata
(itemprop="recipeIngredient") and the og: tags. Nothing is saved here: the app shows the result in
the editor and saves it like a typed-in recipe. Ingredient lines go back as text; the app splits them
(web/recipeparse.js), so pasted and imported lines are read the same way.

`fetch()` only goes to public http(s) addresses, on every redirect too, so a link can't make the PC read its own router or
local services. It connects to the very address it checked: a name that is looked up twice can point somewhere else the
second time. The whole of it has a time limit (server/deadline.py), and the page is read with plain searches: one pattern
that runs over all of a page made for it can take hours, and holds up every other request meanwhile.
"""
from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
import urllib.error
import http.client
import urllib.parse
import urllib.request

from server.deadline import Deadline, opener

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")
MAX_PAGE = 4_000_000
MAX_IMAGE = 15_000_000
MAX_DESCRIPTION = 200  # characters; web/recipeparse.js cuts pasted text the same way (shortText)


NOT_FOUND = "Couldn't find a recipe on that page. Copy the recipe text and use “Paste the recipe text” instead."


class ImportError_(Exception):
    """A reason to show the person (bad link, blocked, no recipe found)."""


def _check_link(url: str) -> None:
    try:
        p = urllib.parse.urlsplit(url)
        ok = len(url) < 4000 and p.scheme in ("http", "https") and p.hostname and (p.port is None or p.port > 0)
    except ValueError:
        ok = False
    if not ok:
        raise ImportError_("That doesn't look like a web link (it should start with https://).")


def _addresses(host: str, port: int) -> list[str]:
    """Where a site is. All of its addresses have to be public ones."""
    try:
        found = list(dict.fromkeys(i[4][0].split("%")[0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        found = []
    if not found:
        raise ImportError_(f"Couldn't find the site {host}.")
    for a in found:
        ip = ipaddress.ip_address(a)
        if not ip.is_global or ip.is_multicast:
            raise ImportError_("That link points inside your home network, so it isn't fetched.")
    return found


def _connect(address: tuple, timeout=None, source_address=None) -> socket.socket:
    """socket.create_connection, to an address that was checked."""
    err: OSError = OSError("no connection")
    for a in _addresses(*address)[:3]:
        try:
            return socket.create_connection((a, address[1]), timeout)
        except OSError as e:
            err = e
    raise err


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_link(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, limit: int = MAX_PAGE, accept: str = "text/html,application/xhtml+xml,*/*;q=0.8",
          timeout: int = 20, seconds: float = 40) -> tuple[bytes, str, str]:
    """(body, content type, charset). No Accept-Encoding header, so the body is never gzipped. timeout = of silence,
    seconds = for all of it."""
    _check_link(url)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept, "Accept-Language": "en-US,en;q=0.9"})
        with Deadline(seconds) as d, opener(d, _SafeRedirect, connect=_connect).open(req, timeout=timeout) as r:
            body = r.read(limit + 1)
            if len(body) > limit:
                raise ImportError_("That page is too big to read.")
            return body, r.headers.get_content_type(), r.headers.get_content_charset() or ""
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429, 503):
            raise ImportError_("The site blocked the download. Copy the recipe text from the page and "
                               "use “Paste the recipe text” instead.")
        if e.code == 404:
            raise ImportError_("That page wasn't found (404).")
        raise ImportError_(f"The site answered with an error ({e.code}).")
    except (OSError, http.client.HTTPException, ValueError) as e:  # (URLError is an OSError)
        raise ImportError_(f"Couldn't open the page ({getattr(e, 'reason', e)}).")


def _text(v) -> str:
    """Strip tags and entities; collapse spaces."""
    if v is None:
        return ""
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return _text(v[0]) if v else ""
    if isinstance(v, dict):
        return _text(v.get("text") or v.get("name") or v.get("@value") or "")
    s = re.sub(r"<br\s*/?>|</p>|</li>", "\n", str(v), flags=re.I)
    s = html.unescape(re.sub(r"<[^<>]+>", " ", s))
    s = html.unescape(s)  # some sites escape twice (&amp;#39;)
    return "\n".join(re.sub(r"[ \t ]+", " ", ln).strip() for ln in s.splitlines()).strip()


# a dot after one of these, or after a single letter, doesn't end a sentence
_ABBR = re.compile(r"(?:^|[\s(.])(?:[a-z]|approx|min|max|mins?|hrs?|oz|lbs?|tbsp|tsp|etc|vs|dr|mrs?|ms|st|no)\.$", re.I)


def short_text(v, limit: int = MAX_DESCRIPTION) -> str:
    """One line of at most `limit` characters: up to the last sentence that fits, or with none (or only a very short
    one) up to the last word, with an ellipsis."""
    t = " ".join(v.split()) if isinstance(v, str) else ""
    if len(t) <= limit:
        return t
    ends = [m.end() for m in re.finditer(r"[.!?…][\"'”’)\]]*(?=\s[^a-z])", t)
            if m.end() <= limit and not _ABBR.search(t[:m.start() + 1])]
    if ends and ends[-1] >= limit * 0.4:
        return t[:ends[-1]]
    cut = t[:limit - 1]
    if t[limit - 1] != " " and " " in cut:
        cut = cut[:cut.rindex(" ")]
    return re.sub(r"[\s,;:–—(-]+$", "", cut) + "…"


def _minutes(v) -> int | None:
    """ISO 8601 duration 'PT1H30M' (or 'P0DT0H20M') -> 90."""
    s = _text(v).upper()
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?", s)
    if not s or not m or not any(m.groups()):
        n = re.search(r"\d+", s)
        return int(n.group()) if n and "MIN" in s else None
    d, h, mi = (float(x) if x else 0 for x in m.groups())
    total = round(d * 1440 + h * 60 + mi)
    return total or None


def _number(v) -> float | None:
    m = re.search(r"\d+(?:\.\d+)?", _text(v).replace(",", ""))
    return float(m.group()) if m else None


def _types(node: dict) -> set[str]:
    t = node.get("@type") or ""
    return {str(x).split("/")[-1].lower() for x in (t if isinstance(t, list) else [t])}


def _find_recipe(node):
    if isinstance(node, list):
        for x in node:
            r = _find_recipe(x)
            if r:
                return r
    elif isinstance(node, dict):
        if "recipe" in _types(node):
            return node
        for k in ("@graph", "mainEntity", "mainEntityOfPage", "itemListElement", "item"):
            if k in node:
                r = _find_recipe(node[k])
                if r:
                    return r
    return None


MAX_TAG = 5000  # characters of a tag that are looked at


def _tags(page: str, name: str):
    """Every <name ...> in a page: (where it starts, where it ends)."""
    start, pos = re.compile(rf"<{name}\b", re.I), 0
    while m := start.search(page, pos):
        pos = page.find(">", m.end()) + 1
        if not pos:
            return
        yield m.start(), pos


def _json_ld(page: str):
    close, after = re.compile("</script>", re.I), 0
    for start, end in _tags(page, "script"):
        if start < after or not re.search(r"\stype=[\"']application/ld\+json[\"']", page[start:min(end, start + MAX_TAG)], re.I):
            continue
        m = close.search(page, end)
        if not m:
            break
        after = m.end()
        raw = page[end:m.start()].strip()
        raw = re.sub(r"^<!--|-->$", "", raw).strip().rstrip(";")
        try:
            try:
                data = json.loads(raw)
            except ValueError:  # stray control characters inside strings
                data = json.loads(re.sub(r"[\x00-\x1f]+", " ", raw))
            r = _find_recipe(data)
        except (ValueError, RecursionError):
            continue
        if r:
            return r
    return None


def _steps(v) -> list[dict]:
    """recipeInstructions: text, a list of text, HowToStep, or HowToSection groups."""
    out: list[dict] = []

    def walk(x, section=""):
        if isinstance(x, str):
            # one block of text: a step per line, and "1. Chop. 2. Boil." split at the numbers
            lines = [p for ln in _text(x).split("\n")
                     for p in re.split(r"(?<=[.!?])\s+(?=(?:step\s*)?\d{1,2}[.)]\s)", ln, flags=re.I)]
            for ln in lines:
                # the list's number, not an amount or a time: "1.5 cups", "1:30"
                ln = re.sub(r"^\s*(step\s*)?\d{1,2}\s*[.):](?:\s+|(?!\d))", "", ln, flags=re.I).strip()
                if ln:
                    out.append({"text": ln, "section": section})
        elif isinstance(x, list):
            for y in x:
                walk(y, section)
        elif isinstance(x, dict):
            t = _types(x)
            if "howtosection" in t or ("itemlistelement" in {k.lower() for k in x} and not x.get("text")):
                walk(x.get("itemListElement") or [], _text(x.get("name")))
            else:
                txt = _text(x.get("text") or x.get("description") or x.get("name"))
                if txt:  # HowToStep can carry its own picture and video
                    out.append({"text": txt, "section": section, "image": _image(x.get("image")),
                                "video": _video(x.get("video"))})
    walk(v)
    return out


def _image(v) -> str:
    if isinstance(v, list):
        for x in v:  # several sizes: the first one that's a URL
            u = _image(x)
            if u:
                return u
        return ""
    if isinstance(v, dict):
        return _image(v.get("url") or v.get("contentUrl") or "")
    return v.strip() if isinstance(v, str) and v.strip().startswith("http") else ""


def _video(v) -> str:
    """VideoObject (or a list): a playable file (contentUrl) beats a player page (embedUrl)."""
    if isinstance(v, list):
        for x in v:
            u = _video(x)
            if u:
                return u
        return ""
    if isinstance(v, dict):
        for k in ("contentUrl", "embedUrl", "url"):
            u = v.get(k)
            if isinstance(u, str) and u.strip().startswith("http"):
                return u.strip()
        return ""
    return v.strip() if isinstance(v, str) and v.strip().startswith("http") else ""


# What a recipe is (first word that matches), and separately the meals it suits.
CATEGORY_WORDS = [("cocktail", "Cocktails"), ("smoothie", "Smoothies"), ("juice", "Drinks"), ("drink", "Drinks"),
                  ("beverage", "Drinks"), ("dessert", "Desserts"), ("cookie", "Desserts"), ("cake", "Desserts"),
                  ("bread", "Baking"), ("baking", "Baking"), ("side", "Sides"), ("snack", "Snacks"),
                  ("appetizer", "Snacks"), ("breakfast", "Mains"), ("brunch", "Mains"), ("lunch", "Mains"),
                  ("salad", "Mains"), ("sandwich", "Mains"), ("soup", "Mains"), ("dinner", "Mains"),
                  ("main", "Mains"), ("entree", "Mains"), ("entrée", "Mains")]
MEAL_WORDS = {"Breakfast": r"breakfast|brunch", "Lunch": r"lunch|salads?|sandwich(es)?",
              "Dinner": r"dinner|soups?|main (course|dish)|entr[ée]es?", "Snack": r"snacks?|appetizers?"}


def _category(*texts) -> str:
    t = " ".join(texts).lower()
    for w, c in CATEGORY_WORDS:
        if w in t:
            return c
    return ""


def _meals(*texts) -> str:
    t = " ".join(texts).lower()
    return ",".join(m for m, words in MEAL_WORDS.items() if re.search(rf"\b({words})\b", t))


def _list(v) -> list[str]:
    if isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip()]
    if isinstance(v, list):
        return [_text(x) for x in v if _text(x)]
    return []


def _meta(page: str, prop: str) -> str:
    for start, end in _tags(page, "meta"):
        tag = page[start:min(end, start + MAX_TAG)]
        if re.search(rf"\s(?:property|name)=[\"']{prop}[\"']", tag, re.I) and (m := re.search(r"\scontent=[\"']", tag, re.I)):
            at = start + m.end()  # what it says can hold a '>'
            return html.unescape(re.match(r"[^\"']*", page[at:at + MAX_TAG]).group()).strip()
    return ""


def _microdata(page: str, prop: str) -> list[str]:
    found, after = [], 0
    for t in re.finditer(r"<(\w+)\b[^<>]*>", page):
        if t.start() < after or not re.search(rf"\sitemprop=[\"']{prop}[\"']", t.group()[:MAX_TAG], re.I):
            continue
        m = re.compile(f"</{t.group(1)}>", re.I).search(page, t.end(), t.end() + 100_000)
        if m:
            after = m.end()
            found.append(_text(page[t.end():m.start()]))
        if len(found) >= 500:
            break
    return [t for t in found if t]


def parse(page: str, url: str) -> dict:
    """The recipe found in a page, in the app's field names. Raises ImportError_ when there is none."""
    r = _json_ld(page) or {}
    ings = [_text(x) for x in (r.get("recipeIngredient") or r.get("ingredients") or [])]
    ings = [x for x in ings if x]
    steps = _steps(r.get("recipeInstructions"))
    if not ings:  # older microdata markup
        ings = _microdata(page, "recipeIngredient") or _microdata(page, "ingredients")
        if not steps:
            steps = [{"text": t, "section": ""} for t in _microdata(page, "recipeInstructions")]
    title = _text(r.get("name")) or _meta(page, "og:title")
    if not ings:
        raise ImportError_(NOT_FOUND)
    nut = r.get("nutrition") if isinstance(r.get("nutrition"), dict) else {}
    yields = r.get("recipeYield")
    servings = None
    for y in (yields if isinstance(yields, list) else [yields]):
        servings = _number(y)
        if servings:
            break
    prep, cook, total = _minutes(r.get("prepTime")), _minutes(r.get("cookTime")), _minutes(r.get("totalTime"))
    if total and not prep and not cook:
        cook = total
    keywords = _list(r.get("keywords"))[:4] + _list(r.get("recipeCuisine"))[:1]
    cats = " ".join(_list(r.get("recipeCategory")))
    host = urllib.parse.urlsplit(url).hostname or ""
    size = _text(nut.get("servingSize")) if nut else ""
    return {
        "title": title,
        "category": _category(cats, title) if cats else _category(title),
        "good_for": _meals(cats, title),
        "servings": servings,
        "serving_size": "" if re.search(r"^(serves|makes)\b|\bservings?\b", size, re.I) else size,
        "prep_min": prep, "cook_min": cook,
        "kcal_per_serving": _number(nut.get("calories")) if nut else None,
        "protein_g": _number(nut.get("proteinContent")) if nut else None,
        "carbs_g": _number(nut.get("carbohydrateContent")) if nut else None,
        "fat_g": _number(nut.get("fatContent")) if nut else None,
        "sugar_g": _number(nut.get("sugarContent")) if nut else None,
        "tags": ", ".join(dict.fromkeys(k.lower() for k in keywords if len(k) < 30)),
        "description": short_text(_text(r.get("description"))),
        "source": url,
        "site": re.sub(r"^www\.", "", host),
        "image": _image(r.get("image")) or _meta(page, "og:image"),
        "video": _video(r.get("video")),
        "ingredients": ings,
        "steps": steps,
    }


def import_url(url: str) -> dict:
    url = url.strip()
    if "://" in url and not re.match(r"https?://", url, re.I):
        raise ImportError_("That doesn't look like a web link (it should start with https://).")
    if not re.match(r"https?://", url, re.I):
        url = "https://" + url
    body, ctype, charset = fetch(url)
    if "html" not in ctype and "xml" not in ctype:
        raise ImportError_("That link isn't a web page.")
    if not charset:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4000], re.I)
        charset = m.group(1).decode() if m else "utf-8"
    try:
        page = body.decode(charset, errors="replace")
    except LookupError:
        page = body.decode("utf-8", errors="replace")
    try:
        return parse(page, url)
    except (ValueError, OverflowError, RecursionError, AttributeError, TypeError):  # a page that says odd things about itself
        raise ImportError_(NOT_FOUND) from None


IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def fetch_image(url: str) -> tuple[bytes, str]:
    body, ctype, _ = fetch(url, limit=MAX_IMAGE, accept="image/avif,image/webp,image/png,image/jpeg,*/*;q=0.5")
    if ctype not in IMAGE_TYPES:
        raise ImportError_("The recipe's picture isn't a JPEG, PNG or WebP image.")
    return body, ctype
