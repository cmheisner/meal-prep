"""
Import the "Meal Prep, Juicin'! Blendin' + Food Recipes" Google Sheet into the Meal Prep DB.

1. In Google Sheets: File > Download > Microsoft Excel (.xlsx)
2. Parse and preview (writes JSON, touches nothing):
       python importer/import_sheet.py "Meal Prep....xlsx" --out data/seed.json
3. Load into the running server:
       python importer/import_sheet.py "Meal Prep....xlsx" --api http://localhost:8770

The sheet is hand-made and every tab has its own layout, so this parser knows
each tab by name. The "my dimensions" tab is skipped on purpose.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.request
from pathlib import Path

import openpyxl

UNITS = ("cups cup tablespoons tablespoon tbsp. tbsp teaspoons teaspoon tsp. tsp ounces ounce oz lbs lb pounds "
         "pound cloves clove cans can packages package envelope pinch large medium small stalks leaves piece "
         "slices slice").split()
NUMWORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "half": "1/2"}


def cell_text(cell) -> str:
    """Cell value as the text the person typed. Undoes Sheets turning 1/2 into Jan 2 and 4 into 4.0."""
    v = cell.value
    if v is None:
        return ""
    if isinstance(v, (dt.datetime, dt.date)):
        return f"{v.month}/{v.day}"  # "1/2" was auto-formatted as a m/d date
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).replace("½", " 1/2").strip()


def split_qty(text: str) -> tuple[str, str]:
    """'1 1/2 cups (6 ounces)' -> ('1 1/2', 'cups (6 ounces)')."""
    text = re.sub(r"\s+", " ", text)
    num = r"(?:\d+ (?=\d+/\d))?\d+(?:[./]\d+)?"
    m = re.match(rf"^\s*({num}(?:\s*(?:to|-)\s*{num})?)(?![\d-])\s*(.*)$", text)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return "", text.strip()


def split_unit(rest: str) -> tuple[str, str]:
    words = rest.split()
    if words and words[0].lower().rstrip(".") in [u.rstrip(".") for u in UNITS]:
        return words[0], " ".join(words[1:])
    return "", rest


def parse_freeform(line: str) -> dict:
    """'- 2 cups of white sugar' -> qty 2, unit cups, item 'white sugar'."""
    s = re.sub(r"^[\s\-•*]+", "", line).strip()
    first = s.split(" ", 1)[0].lower()
    if first in NUMWORDS:
        s = NUMWORDS[first] + s[len(first):]
    qty, rest = split_qty(s)
    if qty and re.match(r"^(st|nd|rd|th)\b", rest):  # '8th or 1/4 cup of milk' is prose, not a quantity
        qty, rest = "", s
    unit, item = split_unit(rest) if qty else ("", rest)
    item = re.sub(r"^of\s+", "", item).strip()
    prep = ""
    m = re.match(r"^(.*?)\s*\((.*)\)\s*$", item)
    if m and m.group(1):
        item, prep = m.group(1), m.group(2)
    return {"qty": qty, "unit": unit, "item": item or s, "prep": prep}


def blank(row) -> bool:
    return all(cell_text(c) == "" for c in row)


# ------------------------------------------------------------------ Meal Plans / Juicing (A qty, B item, C prep, D step)

IDEA_WORDS = {"clementines", "salad", "sandwich", "oatmeal", "begal"}
JUNK = re.compile(r"capacitor|dominant_seventh|wikipedia", re.I)


def parse_columns_tab(ws, category: str, has_steps: bool) -> tuple[list[dict], list[str]]:
    """Columns: qty, item, prep, step. Some blocks sit further right (Chicken Parmesan
    starts in column C), so the column offset is re-detected at each block title."""
    recipes: list[dict] = []
    ideas: list[str] = []
    cur = None
    alt_next = False
    prev_blank = True
    off = 0
    all_rows = [[cell_text(c) for c in row[:8]] + [""] * (8 - len(row[:8])) for row in ws.iter_rows(min_row=2)]
    for idx, vals in enumerate(all_rows):
        if not any(vals):
            prev_blank = True
            continue
        if prev_blank:
            first = next(i for i, v in enumerate(vals) if v)
            if 1 <= first <= 3 and not vals[first - 1] and not vals[first + 1]:
                off = first - 1
        a, b, c = vals[off], vals[off + 1], vals[off + 2]
        d = vals[off + 3] if has_steps else ""
        if (a or b).lower().split(" ")[0] in IDEA_WORDS:
            ideas.append(" ".join(x for x in (a, b) if x))
            prev_blank = False
            continue
        if re.match(r"^(Red|Green|Orange|Yellow|Purple):\s", b):
            prev_blank = False  # juice colour guide lines, handled separately
            continue
        nxt = all_rows[idx + 1] if idx + 1 < len(all_rows) else [""] * 8
        next_is_ing = bool(nxt[off]) and bool(nxt[off + 1])
        if b and not a and not c and (prev_blank or cur is None or (next_is_ing and not has_steps)):
            cur = {"title": b.strip(), "category": category, "servings": 4, "ingredients": [], "steps": [],
                   "notes": "", "source": "Google Sheet: " + ws.title, "tags": ""}
            recipes.append(cur)
            if d:
                cur["steps"].append(d)
            prev_blank = False
            continue
        prev_blank = False
        if cur is None:
            continue
        if a.upper() == "OR" and not b:
            alt_next = True
        elif b:
            a = re.sub(r"(\d)/\s", r"\1 ", a)  # '1/ cup' typo -> '1 cup'
            qty, rest = split_qty(a)
            item = re.sub(r"\s+", " ", b).strip()
            unit = rest
            if not qty and rest:
                item, unit = f"{rest} {item}", ""
            if qty and not unit:
                u, leftover = split_unit(item)  # '1 1/2' + 'tablespoons parsley'
                if u and leftover:
                    unit, item = u, leftover
            cur["ingredients"].append({"qty": qty, "unit": unit, "item": item, "prep": c, "is_alt": alt_next})
            alt_next = False
        elif a and not c:
            cur["ingredients"].append({"qty": "", "unit": "", "item": a, "prep": "", "is_alt": False})
        if d:
            if d.startswith("http"):
                if not JUNK.search(d):
                    cur["source"] = d
            elif not JUNK.search(d):
                cur["steps"].append(re.sub(r"^\*\*\s*", "Tip: ", d))
    return recipes, ideas


# ------------------------------------------------------------------ Baking Desserts (mixed layouts)

def parse_desserts(ws) -> list[dict]:
    blocks: list[list] = []
    prev_blank = True
    for row in ws.iter_rows(min_row=1, max_col=5):
        vals = [cell_text(c) for c in row]
        while len(vals) < 5:
            vals.append("")
        _, b, c, d, e = vals
        if prev_blank and c and not b and not e and (not d or d.startswith("http")) and len(c) < 60:
            blocks.append([(c, d)])  # title row (+ optional link), always after a blank row
        elif blocks and any(vals):
            blocks[-1].append(vals)
        prev_blank = not any(vals)

    recipes = []
    for block in blocks:
        title, link = block[0]
        rows_ = block[1:]
        r = {"title": title, "category": "Desserts", "servings": 12, "ingredients": [], "steps": [],
             "notes": "", "source": link or "Google Sheet: Baking Desserts", "tags": "baking"}
        def qty_only(t):  # '1 Tbsp.' or '1 (1/4-ounce) package', not '1.5 cups flour'
            q, rest = split_qty(t)
            return bool(q) and (not split_unit(rest)[1] or rest.startswith("("))
        structured = sum(1 for v in rows_ if v[1] and v[2] and qty_only(v[1])) >= 4
        section = ""
        notes = []
        for _, b, c, d, e in rows_:
            for text, is_ing_col in ((b, True),):
                if not text:
                    continue
                if text.endswith(":") and len(text) < 30:
                    section = text.rstrip(":").strip()
                    continue
                if re.match(r"^(ingredients for|\d+ mixing bowls|\*\*creamed)", text, re.I):
                    notes.append(text.strip("* "))
                    continue
                if text.lower().startswith("caramel"):
                    section = text
                    if c.startswith("http"):
                        notes.append(f"Caramel recipe: {c}")
                        c = ""
                    continue
                if structured:
                    qty, rest = split_qty(text)
                    r["ingredients"].append({"section": section, "qty": qty, "unit": rest, "item": c,
                                             "prep": d, "is_alt": False})
                else:
                    ing = parse_freeform(text)
                    ing["section"] = section
                    if text.startswith("**"):
                        ing["prep"] = (ing["prep"] + " optional").strip()
                    r["ingredients"].append(ing)
            step_cells = [e] if structured else [c, e]
            for s in step_cells:
                if not s or s.lower().startswith("directions"):
                    continue
                if s.startswith("http"):
                    notes.append(s)
                    continue
                s_clean = re.sub(r"^[\s\-•]+", "", s).strip()
                s_clean = re.sub(r"^\d+\s+(?=[A-Z])", "", s_clean)  # '1 Make the dough' -> 'Make the dough'
                if s_clean.startswith("**"):
                    notes.append(s_clean.strip("* "))
                    continue
                cont = not re.match(r"^[\-•\d]", s.strip()) and not structured and r["steps"] and \
                    s.strip()[:1].islower()
                if cont:
                    r["steps"][-1] += " " + s_clean
                else:
                    r["steps"].append(s_clean)
        r["notes"] = "\n".join(notes)
        if "sticky" in title.lower():
            r["servings"] = 12
        recipes.append(r)
    return recipes


# ------------------------------------------------------------------ Food calories reference, guides

def parse_foods(ws) -> list[dict]:
    out, group = [], ""
    for row in ws.iter_rows(min_row=2, max_col=3):
        a, b, c = (cell_text(x) for x in row)
        if a and not b and not c:
            group = a.split("(")[0].strip()
            continue
        if a and b == a:
            group = a.split("(")[0].strip()
            continue
        if not a or not c:
            continue
        m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", a)  # last (...) group is the serving size
        name, serving = (m.group(1), m.group(2)) if m and m.group(1) else (a, "")
        try:
            out.append({"name": name.strip(), "food_group": group, "serving": serving.strip("() "),
                        "carbs_g": float(b), "kcal": float(c)})
        except ValueError:
            continue
    return out


def parse_text_tab(ws) -> str:
    lines = []
    for row in ws.iter_rows(max_col=1):
        t = cell_text(row[0])
        if t:
            lines.append(("\n## " + t.rstrip(":")) if t.endswith(":") else "- " + t)
    return "\n".join(lines).strip()


def parse_workbook(path: Path) -> dict:
    wb = openpyxl.load_workbook(path)
    out = {"recipes": [], "foods": [], "notes": []}
    names = {ws.title.replace("/", "").lower(): ws for ws in wb}

    def tab(prefix):
        return next((ws for k, ws in names.items() if k.startswith(prefix)), None)

    if ws := tab("meal plans"):
        recs, ideas = parse_columns_tab(ws, "Mains", has_steps=True)
        for r in recs:
            if "dough" in r["title"].lower():
                r["category"], r["tags"] = "Baking", "dough"
            if "meatball" in r["title"].lower():
                r["notes"] = "Everything x2 for a crowd: 4-8 meatballs per person, 7 lbs feeds 20."
        out["recipes"] += recs
        if ideas:
            out["notes"].append({"title": "Quick meal ideas (from sheet)", "kind": "idea",
                                 "body": "\n".join(f"- {i}" for i in ideas)})
    if ws := tab("juicing"):
        recs, _ = parse_columns_tab(ws, "Drinks", has_steps=False)
        guide = []
        for r in recs:
            r["servings"] = 1
            r["tags"] = "juice"
            r["steps"] = ["Wash and prep produce as listed.", "Run everything through the juicer.",
                          "Serve over ice."]
        # Colour guide lines at the bottom of the tab
        for row in ws.iter_rows(min_row=50, max_col=1):
            t = cell_text(row[0])
            if ":" in t:
                guide.append("- " + t)
        out["recipes"] += recs
        if guide:
            out["notes"].append({"title": "Juice colour guide", "kind": "guide", "body": "\n".join(guide)})
    if ws := tab("blending"):
        out["notes"].append({"title": "Smoothie builder guide", "kind": "guide", "body": parse_text_tab(ws)})
    if ws := tab("baking"):
        out["recipes"] += parse_desserts(ws)
    if ws := tab("food cal"):
        out["foods"] = parse_foods(ws)
    return out


# ------------------------------------------------------------------ loader

def post(api: str, auth: dict, path: str, body: dict):
    req = urllib.request.Request(api.rstrip("/") + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **auth})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def get(api: str, auth: dict, path: str):
    req = urllib.request.Request(api.rstrip("/") + path, headers=auth)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def load(data: dict, api: str, auth: dict) -> None:
    existing = {r["title"].lower() for r in get(api, auth, "/api/recipes")}
    n = 0
    for r in data["recipes"]:
        if r["title"].lower() in existing:
            print(f"  skip (exists): {r['title']}")
            continue
        post(api, auth, "/api/recipes", r)
        n += 1
    print(f"recipes added: {n}")
    have_foods = {f["name"].lower() for f in get(api, auth, "/api/foods?limit=0")}
    nf = 0
    for f in data["foods"]:
        if f["name"].lower() not in have_foods:
            post(api, auth, "/api/foods", {**f, "shared": True})  # everyone's, not just this household's
            nf += 1
    print(f"foods added: {nf}")
    have_notes = {x["title"].lower() for x in get(api, auth, "/api/notes")}
    for note in data["notes"]:
        if note["title"].lower() not in have_notes:
            post(api, auth, "/api/notes", note)
    print("notes done")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx", type=Path)
    ap.add_argument("--out", type=Path, help="write parsed JSON here")
    ap.add_argument("--api", help="server URL, e.g. http://localhost:8770")
    ap.add_argument("--key", default="", help="the old household key; without it, this PC's sign-in (tools/sign_in.py) or .env's API_KEY")
    a = ap.parse_args()
    data = parse_workbook(a.xlsx)
    print(f"parsed {len(data['recipes'])} recipes, {len(data['foods'])} foods, {len(data['notes'])} notes")
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        print(f"wrote {a.out}")
    if a.api:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
        from sign_in import NotSignedIn, headers

        try:
            load(data, a.api, {"X-API-Key": a.key} if a.key else headers(a.api))
        except NotSignedIn as e:
            print(f"Nothing imported: {e}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
