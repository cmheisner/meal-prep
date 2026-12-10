"""
Photo scanning: what's in a picture of groceries or of a plate of food.

One Claude call per photo (Claude Haiku 5.5, the cheapest model: about a tenth of a cent a photo).
The key is ANTHROPIC_API_KEY in the PC's .env. Nothing here writes to the database; app.py shows
the result for review first.
"""

from __future__ import annotations

import base64
import json
import os

MODEL = os.environ.get("SCAN_MODEL", "claude-haiku-5-5")


class ScanError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


_client = None


def _get_client():
    global _client
    if _client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise ScanError(412, "Photo scanning needs ANTHROPIC_API_KEY in the PC's .env (then restart MealPrepAPI).")
        try:
            import anthropic
        except ImportError:
            raise ScanError(412, "Photo scanning needs the anthropic package on the PC: "
                                 "venv\\Scripts\\pip install -r server\\requirements.txt")
        # A key made outside a workspace needs the workspace named on each request.
        ws = os.environ.get("ANTHROPIC_WORKSPACE_ID", "").strip()
        _client = anthropic.Anthropic(default_headers={"anthropic-workspace-id": ws} if ws else None)
    return _client


NUM = {"anyOf": [{"type": "number"}, {"type": "null"}]}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["kind", "items", "meal"],
    "properties": {
        "kind": {"type": "string", "enum": ["groceries", "meal", "nothing"]},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "qty", "where"],
                "properties": {
                    "name": {"type": "string"},
                    "qty": {"type": "string"},
                    "where": {"type": "string", "enum": ["fridge", "freezer", "pantry", "unsure"]},
                },
            },
        },
        "meal": {
            "anyOf": [{"type": "null"}, {
                "type": "object",
                "additionalProperties": False,
                "required": ["description", "recipe_id", "servings", "kcal", "protein_g", "carbs_g", "fat_g",
                             "portion_note"],
                "properties": {
                    "description": {"type": "string"},
                    "recipe_id": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
                    "servings": NUM, "kcal": NUM, "protein_g": NUM, "carbs_g": NUM, "fat_g": NUM,
                    "portion_note": {"type": "string"},
                },
            }],
        },
    },
}

PROMPT = """You help a household keep track of their food from phone photos.

Decide what the photo shows:
- "groceries": food products or ingredients to put away (cans, boxes, jars, bags, produce, meat, a fridge shelf).
  List every distinct food item in "items". Use plain grocery-list names that a recipe would use
  ("black beans", "diced tomatoes", "chicken breasts", "broccoli"), not brand names or marketing text;
  keep a useful variety word ("low sodium chicken broth" is fine). "qty" is what you can count or read
  ("2 cans", "1 bunch", "1 lb", "6"), or "" if unsure. "where": where it is normally stored once home
  (canned/dry goods pantry, fresh meat/dairy fridge, frozen products freezer); "unsure" if unclear.
  Skip non-food items. "meal" is null.
- "meal": a cooked dish or a plate/bowl of food someone is about to eat. "items" is empty. In "meal":
  "description" names the dish in a few words. If it clearly looks like one of the household's recipes
  below, set "recipe_id" to its id and "servings" to how many of that recipe's servings this portion is
  (to the nearest 0.25), otherwise recipe_id is null and servings 1. Always estimate the kcal,
  protein_g, carbs_g and fat_g of the whole portion shown. Estimate conservatively from visible plate size and food volume.
  "portion_note" is one short sentence on the portion (e.g. "about 1.5 cups of rice, one chicken thigh").
- "nothing": no food. items empty, meal null.
{hint}
Household recipes (id: title, kcal per serving):
{recipes}

Planned for today:
{planned}"""

HINTS = {
    "groceries": "The user says this photo is groceries to put away.",
    "meal": "The user says this photo is a meal they are eating.",
}


def scan(image: bytes, media_type: str, mode: str = "auto", recipes: list[dict] | None = None,
         planned: list[dict] | None = None) -> dict:
    client = _get_client()
    import anthropic

    rec = "\n".join(f"{r['id']}: {r['title']}" + (f", {round(r['kcal_per_serving'])} kcal" if r.get("kcal_per_serving") else "")
                    for r in (recipes or [])) or "(none)"
    plan = "\n".join(f"{p['slot']}: {p['title']} (recipe {p['recipe_id']})" for p in (planned or [])) or "(nothing)"
    text = PROMPT.format(hint=HINTS.get(mode, ""), recipes=rec, planned=plan)
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                     "data": base64.standard_b64encode(image).decode("ascii")}},
        {"type": "text", "text": text},
    ]
    try:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=4000,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": content}],
        )
    except anthropic.AuthenticationError:
        raise ScanError(412, "The ANTHROPIC_API_KEY in the PC's .env was refused. Check it in the Claude Console.")
    except anthropic.RateLimitError:
        raise ScanError(429, "Too many photos at once. Try again in a minute.")
    except anthropic.BadRequestError as e:
        raise ScanError(400, f"The photo couldn't be read: {getattr(e, 'message', e)}")
    except anthropic.APIStatusError as e:
        raise ScanError(424, f"The photo service had an error ({e.status_code}). Try again.")
    except anthropic.APIConnectionError:
        raise ScanError(424, "The PC couldn't reach the photo service. Check its internet connection.")

    if resp.stop_reason == "refusal":
        raise ScanError(422, "The photo couldn't be read. Try another picture.")
    if resp.stop_reason == "max_tokens":
        raise ScanError(422, "Too much in one photo. Try fewer items per picture.")
    raw = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        out = json.loads(raw)
    except ValueError:
        raise ScanError(424, "The photo service sent back something unexpected. Try again.")
    u = resp.usage
    print(f"scan: {out.get('kind')} {len(out.get('items') or [])} items, "
          f"{u.input_tokens} in / {u.output_tokens} out tokens", flush=True)
    return out
