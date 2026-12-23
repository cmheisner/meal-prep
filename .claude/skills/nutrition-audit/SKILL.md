---
name: nutrition-audit
description: Check the Meal Prep database for recipes and foods with missing or wrong nutrition (no calories, ingredients the estimate can't weigh, no serving size, missing macros) and fill them in through the live API. Use when asked to audit or fix nutrition, after new household members add their own recipes, or to add catalog foods or restaurant dishes.
---

# Nutrition audit

The recipe library and food catalog live in the SQLite DB on this PC. The repo is public, so **nothing found or
written here goes into git**: no recipe text, dish lists, names or keys. Keep working files in the session's
scratchpad.

## 1. Find what's missing

```
venv\Scripts\python.exe tools\nutrition_audit.py
```

Read-only (GET only, on the port from `.env`). It lists recipes with no calories, recipes whose estimate leaves
ingredients out (`calc.missed`), no serving size, calories typed but macros empty, recipes owned by another
household, and catalog foods by source. If it says the API can't be reached, the `MealPrepAPI` task is down: say
so and stop.

It uses this PC's own sign-in, or `API_KEY` from `.env` while the old household key still works (`LEGACY_AUTH`). If it
says the PC isn't signed in or the sign-in was refused, ask the owner to run `venv\Scripts\python.exe tools\sign_in.py`
in their own terminal, with the operator's account, and stop until then. Never ask for the password in the chat.

## 2. Before changing anything

- Back up: Python `sqlite3` backup API from `data\mealprep.db` (or `MEALPREP_DATA_DIR`) to
  `data\backups\pre-nutrition-<timestamp>.db` (`data/` is gitignored). Delete it once the result is checked: copies like
  this don't expire by themselves, and people who delete their account are told every copy is gone after about 30 days.
- Snapshot every recipe's `est_kcal` / `kcal_per_serving` from `GET /api/recipes`, to compare afterwards.
- Do HTTP from Python (urllib, UTF-8 JSON), not curl in Git Bash, which mangles non-ASCII text (·, é).
- Only write through the API (port 8770), with the headers from
  `sys.path.insert(0, r"<repo>\tools"); from sign_in import headers, base_url`. Never SQL on the live DB. Never restart the
  server or touch the scheduled tasks for data work. For a big batch, try it first against a scratch copy of the DB
  on port 8771 (see CLAUDE.md "Local test").

## 3. Fixing recipes (`PUT /api/recipes/{id}`)

- `GET /api/recipes/{id}` gives ingredients, steps, typed nutrition and `calc` (estimate, `used`, `missed`).
- Sending `ingredients` **replaces the whole list**: send every row back with every field the GET returned.
  Re-read the recipe just before the PUT and skip it if it changed.
- 409 = another household owns it. Don't work around it; report what it's missing.
- No ingredients and no calories: add a typical ingredient list and steps sized to `servings`, plus the notes
  line "Ingredients and steps filled in as a typical recipe; edit them to match yours." Type calories only when an
  estimate can't work.
- A missed or mis-weighed row: fix the typo, unit or amount. If the catalog has no fitting food, add one with
  `POST /api/foods/label` (no `restaurant` flag) with full per-serving nutrition.
- Garnishes, strained-out or steeped things: set the row's `eaten` to `'0'` rather than deleting it.
- Leave titles, categories, photos, favourites and typed calories alone unless they're clearly wrong.

Weighing gotchas found so far:
- `fl oz` and cups are only weighed through a food's cup/tbsp/tsp measure. Drink foods need a "1 cup" serving
  (USDA spirits and sodas only have "1 fl oz").
- A bare count of a packaged food ("1 bag ravioli", "2 cans") needs the size in the unit ("2 × 12 oz cans") or a
  catalog food with a `package`.
- Plain names match the USDA default: "ground beef" = 93% lean unless an 80/20 food exists; "ginger" = the ground
  spice; "lemonade" = the powder. Check `calc.used` when an estimate looks off.
- `serving_size` only keeps the server's own unit words (`server/units.py`): "1 sandwich" or "1 glass" gets cut
  down. Use "1 piece", "1 plate", "1 bowl", "12 fl oz", "8 pieces".
- USDA heavy cream's first cup measure is whipped (120 g), so liquid cups read low. Known, left as is.

## 4. Catalog foods and restaurant dishes

`POST /api/foods/label` with `{name, brand, serving, serving_g, kcal, protein_g, carbs_g, fat_g, fiber_g,
sugar_g, sat_fat_g, sodium_mg, cholesterol_mg, potassium_mg}`. The same name + brand updates instead of
duplicating, so re-running is safe.
- A food belongs to the household that adds it. For the shared list (restaurant dishes, anything a starter-library
  recipe of another household needs) add `"shared": true`; only the owner's household can.
- Restaurant dish: add `"restaurant": true` and brand `"Restaurant · <Cuisine>"`. Those show in the diary's Food
  list and are never matched to a recipe ingredient. Plain dish names, no chain names, realistic restaurant
  portions with grams.
- Check every food: 4·protein + 4·carbs + 9·fat within ±12% of kcal (drop alcoholic items, which can't pass), and
  40–600 kcal per 100 g.

## 5. Verify and report

- Re-run the snapshot comparison: no recipe you didn't mean to touch may change its estimate.
- Check `GET /api/foods/match?item=chicken` never returns a `restaurant` food.
- Re-run `tools\nutrition_audit.py`.
- Report the backup path, what changed per recipe (kcal per serving before → after), what you couldn't change
  and why, and any guesses the user should check (amounts you invented).
