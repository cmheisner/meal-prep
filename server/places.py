"""
Stores on Google Maps: search by name (`search`, needs GOOGLE_MAPS_KEY) and reading a pasted Maps link (`resolve`, no key).

Search is Google's Places API (New), autocomplete. Google's terms let an app keep a place's ID for good, but not the names
and addresses the API answers with, and not cached answers either: nothing here is remembered, and the app keeps only the ID
and the name the person confirms (_store_place in app.py).

A pasted link is read from its own text: the name, the address and the place are in it. Only Google's two short-link
hosts are ever contacted (SHORT_HOSTS), and only for where they point to: over https, to a public address that was checked
and is then the one connected to, a few hops, a few seconds, and never the page itself. So a link can't make this PC open
anything else. Errors never hold the key or what Google answered.
"""
from __future__ import annotations

import base64
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import struct
import threading
import time
import urllib.parse

API_HOST = "places.googleapis.com"
SHORT_HOSTS = ("maps.app.goo.gl", "goo.gl")
UA = "Mozilla/5.0 (compatible; MealPrepApp/1.0)"
MAX_HOPS, HOP_SECONDS, MAX_ANSWER = 4, 5, 200_000

NOT_MAPS = "That isn't a Google Maps link. In Google Maps open the store, tap Share and copy the link."
NOT_ONE = "That link doesn't open one store. In Google Maps tap the store itself, then Share, and copy that link."
NO_ANSWER = "Google Maps didn't answer. Try again in a moment, or just type the store's name."


class NotAPlace(Exception):
    """The link isn't one store on Google Maps: the text is for the person."""


class Unreachable(Exception):
    """Google didn't answer, or not usefully."""


# ---- reading a link's own text

_GOOGLE = re.compile(r"(?:(www|maps|consent)\.)?google\.(?:com|[a-z]{2}|com?\.[a-z]{2})")
_FTID = re.compile(r"0x([0-9a-f]{1,16}):0x([0-9a-f]{1,16})", re.I)
PLACE_ID = re.compile(r"[A-Za-z0-9_-]{16,400}")
_COORDS = re.compile(r"[-+]?\d{1,3}(?:\.\d+)?\s*,\s*[-+]?\d{1,3}(?:\.\d+)?")
_PLUS_CODE = re.compile(r"[23456789CFGHJMPQRVWX]{4,8}\+[23456789CFGHJMPQRVWX]{2,3}\b.*", re.I)
_FIRM = re.compile(r"(?:inc|llc|ltd|co|corp|gmbh|plc)\.?", re.I)


def _id_of(ftid: str) -> str:
    """The place ID that goes with the pair of numbers in a Maps link (0x...:0x...): a 'ChIJ...' ID is those two numbers in
    base64. Google doesn't document it; if it ever stops being right, the link built from it still finds the store by name."""
    m = _FTID.fullmatch(ftid or "")
    if not m or not int(m.group(2), 16):
        return ""
    raw = b"\x0a\x12\x09" + struct.pack("<Q", int(m.group(1), 16)) + b"\x11" + struct.pack("<Q", int(m.group(2), 16))
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _name_address(text: str) -> tuple[str, str]:
    """'Rosa's Market, 12 Oak St, Springfield' -> the name and the address."""
    parts = [p for p in (re.sub(r"\s+", " ", x).strip() for x in text.split(",")) if p]
    if not parts:
        return "", ""
    n = 2 if len(parts) > 1 and _FIRM.fullmatch(parts[1]) else 1
    return ", ".join(parts[:n])[:120], ", ".join(parts[n:])[:200]


def _split(url: str) -> urllib.parse.SplitResult:
    """The link's parts, for a plain web address on the usual port only."""
    try:
        p = urllib.parse.urlsplit(url)
        ok = p.scheme in ("http", "https") and p.hostname and p.username is None and p.password is None and p.port in (None, 80, 443)
    except ValueError:
        ok = False
    if not ok:
        raise NotAPlace(NOT_MAPS)
    return p


def _inside(p: urllib.parse.SplitResult) -> str:
    """The link a consent page or an app link was on its way to, or ''."""
    host, q = (p.hostname or "").lower(), urllib.parse.parse_qs(p.query)
    m = _GOOGLE.fullmatch(host)
    if m and m.group(1) == "consent":
        return (q.get("continue") or [""])[0]
    if host == "maps.app.goo.gl":
        return (q.get("link") or [""])[0]
    return ""


def link(name: str, address: str = "", place_id: str = "", at: str = "") -> str:
    """The address that opens this place in Google Maps, on a phone or a PC. The only kind that is ever stored."""
    if place_id:
        text = f"{name}, {address}" if address else name.replace(",", " ")  # (a comma would read as an address: read())
        return "https://www.google.com/maps/search/?" + urllib.parse.urlencode(
            {"api": 1, "query": re.sub(r"\s+", " ", text).strip(), "query_place_id": place_id})
    text = f"{name}, {address}" if address else name
    return "https://www.google.com/maps/place/" + urllib.parse.quote(text, safe="") + (f"/@{at},17z" if at else "")


def read(url: str) -> dict:
    """{name, address, maps_url, place_id} from a full Google Maps link, without contacting anyone."""
    for _ in range(3):
        p = _split(url)
        inner = _inside(p)
        if not inner:
            break
        url = inner
    m = _GOOGLE.fullmatch((p.hostname or "").lower())
    path = [urllib.parse.unquote_plus(x) for x in p.path.split("/") if x]
    if path[:1] == ["maps"]:
        path = path[1:]
    elif not m or m.group(1) != "maps":  # google.com/search, google.com/url...: not Maps
        m = None
    if not m or m.group(1) == "consent":
        raise NotAPlace(NOT_MAPS)
    if path[:1] == ["u"]:  # /maps/u/0/place/...: which of several Google accounts
        path = path[2:]
    if path[:1] == ["preview"]:
        path = path[1:]
    q = {k: v[0].strip() for k, v in urllib.parse.parse_qs(p.query).items()}
    if q.keys() & {"saddr", "daddr", "origin", "destination"}:
        raise NotAPlace(NOT_ONE)
    pid, at, text = "", "", ""
    if path[:1] == ["place"]:
        rest = path[1:]
        text = rest[0] if rest and not rest[0].startswith(("@", "data=")) else ""
        data = "/".join(rest)
        at = next((",".join(c.groups()) for c in [re.search(r"(?:^|/)@(-?\d+\.\d+),(-?\d+\.\d+)", data)] if c), "")
        f = re.search(r"!1s(0x[0-9a-f]+:0x[0-9a-f]+)", data, re.I)
        c = re.search(r"!(?:1|19)s(ChIJ[A-Za-z0-9_-]{16,})", data)
        pid = c.group(1) if c else _id_of(f.group(1)) if f else ""
        text = text or q.get("q", "")
    elif path[:1] == ["search"]:
        if len(path) == 1 and q.get("query_place_id"):
            text, pid = q.get("query", ""), q["query_place_id"]
        else:  # a search shows whatever it finds
            raise NotAPlace(NOT_ONE)
    elif not path:
        text = q.get("q") or q.get("query") or ""
    else:  # directions, a street view, someone's own map...
        raise NotAPlace(NOT_ONE)
    if text.startswith("place_id:"):
        text, pid = "", text[9:]
    pid = pid or q.get("query_place_id", "") or _id_of(q.get("ftid", ""))
    pid = pid if PLACE_ID.fullmatch(pid) else ""
    if not text or _COORDS.fullmatch(text) or "°" in text or _PLUS_CODE.fullmatch(text):
        raise NotAPlace(NOT_ONE)  # a spot on the map, or a link that doesn't say what the place is called
    name, address = _name_address(text)
    if not name or not path and not pid and not address:  # ?q=pizza is a search
        raise NotAPlace(NOT_ONE)
    return {"name": name, "address": address, "maps_url": link(name, address, pid, at), "place_id": pid}


# ---- contacting Google

def key() -> str:
    """The owner's key, or '' (then there is no search; pasted links still work)."""
    return os.environ.get("GOOGLE_MAPS_KEY", "").strip()


_tls = ssl.create_default_context()


def _addresses(host: str) -> list[str]:
    """Where the host is. Refused when any of it is a private, local or otherwise not public address."""
    try:
        found = list(dict.fromkeys(i[4][0].split("%")[0] for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        raise Unreachable("not found")
    for a in found:
        ip = ipaddress.ip_address(a)
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast:
            raise Unreachable("not a public address")
    return found


def _https(host: str, method: str, path: str, headers: dict, body: bytes | None = None, seconds: float = HOP_SECONDS,
           limit: int = 0) -> tuple[int, str, bytes]:
    """One request, straight to an address that was checked (the certificate still has to be the host's), never following a
    redirect: (status, Location, the first `limit` bytes). All of it within `seconds`."""
    con, stop = http.client.HTTPSConnection(host, context=_tls), None
    try:
        end, sock = time.monotonic() + seconds, None
        for a in _addresses(host):
            try:
                sock = socket.create_connection((a, 443), timeout=max(0.1, end - time.monotonic()))
                break
            except OSError:
                continue
        if sock is None:
            raise Unreachable("no connection")
        con.sock = sock

        def cut():  # an answer that comes in drop by drop keeps the socket's own timeout from ever running out
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        stop = threading.Timer(max(0.1, end - time.monotonic()), cut)
        stop.daemon = True
        stop.start()
        con.sock = _tls.wrap_socket(sock, server_hostname=host)
        con.request(method, path, body=body, headers={"User-Agent": UA, "Connection": "close", **headers})
        r = con.getresponse()
        data = r.read(limit + 1) if limit else b""
        if len(data) > limit:
            raise Unreachable("too much")
        return r.status, r.getheader("Location") or "", data
    except (OSError, http.client.HTTPException, ValueError) as e:  # (ValueError: its text can hold the header, so the key)
        raise Unreachable(type(e).__name__) from None
    finally:
        if stop:
            stop.cancel()
        con.close()


def _is_short(p: urllib.parse.SplitResult) -> bool:
    host = (p.hostname or "").lower()
    return host == "maps.app.goo.gl" and len(p.path) > 1 or host == "goo.gl" and p.path.startswith("/maps/") and len(p.path) > 6


def _location(p: urllib.parse.SplitResult) -> str:
    """Where a short link points to ('' = nowhere)."""
    status, to, _ = _https((p.hostname or "").lower(), "GET", p.path + (f"?{p.query}" if p.query else ""), {"Accept": "text/html"})
    if status >= 500 or status == 429:
        raise Unreachable(f"HTTP {status}")
    return to if 300 <= status < 400 else ""


def resolve(text: str) -> dict:
    """What a pasted link opens: {name, address, maps_url, place_id}. The phone's Share puts words around the link, so the
    link is looked for in the text."""
    text = str(text or "").strip()[:8000]
    m = re.search(r"https?://\S+", text, re.I)
    url = m.group(0) if m else "https://" + text if re.match(r"(?:maps\.app\.goo\.gl|goo\.gl|(?:www\.|maps\.)?google\.[a-z.]+)/\S+$", text, re.I) else ""
    url = re.sub(r"[^\x21-\x7e]", lambda c: urllib.parse.quote(c.group(0)), url.rstrip("\"'>.,"))
    for _ in range(MAX_HOPS):
        p = _split(url)
        if not _is_short(p):
            return read(url)
        to = _location(p)
        if not to:
            raise NotAPlace(NOT_ONE)
        url = urllib.parse.urljoin(url, re.sub(r"[^\x21-\x7e]", lambda c: urllib.parse.quote(c.group(0)), to))
    raise NotAPlace(NOT_ONE)


def search(q: str) -> list[dict]:
    """Up to five places by name or street: {place_id, name, address}. Google looks near where this server is."""
    body = json.dumps({"input": q, "languageCode": "en"}).encode()
    fields = "suggestions.placePrediction." + ",suggestions.placePrediction.".join(("placeId", "text.text", "structuredFormat"))
    status, _, data = _https(API_HOST, "POST", "/v1/places:autocomplete", {
        "Content-Type": "application/json", "X-Goog-Api-Key": key(), "X-Goog-FieldMask": fields}, body, limit=MAX_ANSWER)
    if status != 200:
        raise Unreachable(f"HTTP {status}")
    try:
        found = json.loads(data).get("suggestions") or []
        out = []
        for s in found:
            x = s.get("placePrediction") or {}
            f = x.get("structuredFormat") or {}
            name = (f.get("mainText") or {}).get("text") or (x.get("text") or {}).get("text") or ""
            if name and PLACE_ID.fullmatch(str(x.get("placeId") or "")):
                out.append({"place_id": x["placeId"], "name": name, "address": (f.get("secondaryText") or {}).get("text") or ""})
    except (ValueError, AttributeError, TypeError):
        raise Unreachable("not an answer") from None
    return out[:5]
