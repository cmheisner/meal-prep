"""
Meal Prep API: recipes, grocery list, food diary, meal plan, photos, health stats.

FastAPI on the home PC, exposed to the internet through a cloudflared quick tunnel whose URL is
published to a GitHub Gist (see scripts/windows/). People sign in with an account (email + password).

Run from the repo root:
    python -m uvicorn server.app:app --host 0.0.0.0 --port 8770
"""

from __future__ import annotations

import contextvars
import os
import re
import hashlib
import http.client
import ipaddress
import json
import secrets
import sqlite3
import threading
import time
import urllib.parse
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from server import barcodes, images, mailer, online_foods, packages, passwords, places, recipe_import, seed_foods, shelf_life, sugar, swaps, units, vision
from server.foodwords import DESCRIPTORS, clean_item, item_key
from server.foodwords import words as _words

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:  # optional
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("MEALPREP_DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "mealprep.db"
PHOTO_DIR = DATA_DIR / "photos"
ADMIN_PIN = os.environ.get("ADMIN_PIN", "").strip()  # approves devices for photo scanning
OPERATOR_EMAILS = {e.strip().lower() for e in os.environ.get("OPERATOR_EMAILS", "").split(",") if e.strip()}
REQUIRE_EMAIL_VERIFY = os.environ.get("REQUIRE_EMAIL_VERIFY", "0").strip() == "1"
# Who may make a new account: 'invite' = with an invite code, 'open' = anyone. The very first one is the operator's (_signup_invite).
SIGNUP = "open" if os.environ.get("SIGNUP", "").strip().lower() == "open" else "invite"
API_DOCS = os.environ.get("API_DOCS", "").strip() == "1"  # /docs, /redoc and /openapi.json: off unless asked for


def _env_mb(name: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(name, "").strip() or default)) * 1024 * 1024
    except ValueError:
        return default * 1024 * 1024


PHOTO_CAP = _env_mb("PHOTO_CAP_MB", 2048)  # a household's photo space in bytes (0 = no limit; the owner's has none)
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "ALLOWED_ORIGINS",
        "https://cmheisner.github.io,http://localhost:8770,http://127.0.0.1:8770,http://localhost:8000",
    ).split(",")
    if o.strip()
]

try:
    BACKUP_DAYS = max(1, int(os.environ.get("KEEP_BACKUPS", "").strip() or 30))  # how long server/backup.py keeps copies
except ValueError:
    BACKUP_DAYS = 30
GONE_DAYS = 90  # how long gone_files remembers a photo file that was taken off

DATA_DIR.mkdir(parents=True, exist_ok=True)
PHOTO_DIR.mkdir(parents=True, exist_ok=True)

_lock = threading.Lock()
# The account and the person (profile) making this request, set by the auth dependencies. None in background work.
_ACCT: contextvars.ContextVar[Optional[int]] = contextvars.ContextVar("account", default=None)
_ME: contextvars.ContextVar[Optional[int]] = contextvars.ContextVar("me", default=None)
# Is it an operator's account: one in OPERATOR_EMAILS with its email confirmed (a squatter can't confirm it)?
_OPERATOR: contextvars.ContextVar[bool] = contextvars.ContextVar("operator", default=False)
PROFILE_COLS = {"name", "sex", "birthdate", "height_in", "weight_lb", "goal_weight_lb",
                "goal_rate_lb_week", "activity", "color", "target_mode", "age_band",
                "share_diary", "share_weight", "share_profile", "water_on", "water_goal_oz"}
WATER_COLS = {"water_on", "water_goal_oz"}  # only the person sees these, also when they share their details
# What a person lets the others in their household see (backlog item 8: all off by default). Without
# share_profile, the others see only their name and colour.
SHARE_COLS = ("share_diary", "share_weight", "share_profile")
PRIVATE_COLS = {"sex", "birthdate", "height_in", "weight_lb", "goal_weight_lb", "goal_rate_lb_week", "activity",
                "target_mode", "age_band"}
# What the others in the household may change of a person without the app (_act_for). Sharing and water are for whoever
# signs in as that person.
NO_APP_COLS = PRIVATE_COLS | {"name", "color"}

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS households (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at TEXT
);
CREATE TABLE IF NOT EXISTS profiles (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, sex TEXT DEFAULT 'female',
  birthdate TEXT, height_in REAL, weight_lb REAL, goal_weight_lb REAL,
  goal_rate_lb_week REAL DEFAULT 1.0, activity TEXT DEFAULT 'light',
  color TEXT DEFAULT '#b8695e'
);
CREATE TABLE IF NOT EXISTS weight_log (
  id INTEGER PRIMARY KEY, profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  date TEXT NOT NULL, weight_lb REAL NOT NULL
);
-- Water a person drank, one row per tap (profiles.water_on, water_goal_oz). Theirs alone.
CREATE TABLE IF NOT EXISTS water_log (
  id INTEGER PRIMARY KEY, profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  date TEXT NOT NULL, oz REAL NOT NULL, created_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_water_profile_date ON water_log(profile_id, date);
CREATE TABLE IF NOT EXISTS recipes (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, category TEXT DEFAULT 'Mains',
  servings REAL DEFAULT 4, kcal_per_serving REAL, protein_g REAL, carbs_g REAL, fat_g REAL,
  prep_min INTEGER, cook_min INTEGER, notes TEXT DEFAULT '', source TEXT DEFAULT '',
  tags TEXT DEFAULT '', favorite INTEGER DEFAULT 0, meal_prep INTEGER DEFAULT 0,
  cover_photo_id INTEGER, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS ingredients (
  id INTEGER PRIMARY KEY, recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
  pos INTEGER, section TEXT DEFAULT '', qty TEXT DEFAULT '', unit TEXT DEFAULT '',
  item TEXT NOT NULL, prep TEXT DEFAULT '', is_alt INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS steps (
  id INTEGER PRIMARY KEY, recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
  pos INTEGER, text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS photos (
  id INTEGER PRIMARY KEY, recipe_id INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
  kind TEXT DEFAULT 'personal', caption TEXT DEFAULT '', filename TEXT NOT NULL,
  content_type TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS grocery (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, qty TEXT DEFAULT '', aisle TEXT DEFAULT 'Other',
  checked INTEGER DEFAULT 0, recipe_id INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
  note TEXT DEFAULT '', created_at TEXT
);
CREATE TABLE IF NOT EXISTS diary (
  id INTEGER PRIMARY KEY, profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  date TEXT NOT NULL, slot TEXT DEFAULT 'Lunch', recipe_id INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
  text TEXT DEFAULT '', servings REAL DEFAULT 1, kcal REAL, protein_g REAL, carbs_g REAL, fat_g REAL,
  note TEXT DEFAULT '', created_at TEXT
);
CREATE TABLE IF NOT EXISTS plan (
  id INTEGER PRIMARY KEY, date TEXT NOT NULL, slot TEXT DEFAULT 'Dinner',
  recipe_id INTEGER REFERENCES recipes(id) ON DELETE CASCADE, servings REAL DEFAULT 2,
  note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS foods (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, food_group TEXT DEFAULT '', serving TEXT DEFAULT '',
  kcal REAL, carbs_g REAL, protein_g REAL, fat_g REAL
);
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT DEFAULT '', kind TEXT DEFAULT 'idea',
  created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS fridge (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, qty TEXT DEFAULT '', kind TEXT DEFAULT '',
  location TEXT DEFAULT 'fridge', purchased_at TEXT, expires_at TEXT, expires_manual INTEGER DEFAULT 0,
  frozen_at TEXT, aisle TEXT DEFAULT '', note TEXT DEFAULT '',
  recipe_id INTEGER REFERENCES recipes(id) ON DELETE SET NULL
);
-- How a household uses one food (key = item_key of the kitchen row's name), kept across rebuys:
-- same_a = same_b says how much a volume of it weighs ('2 tbsp' = '1 oz' -> g_per_tsp), size = a full container.
CREATE TABLE IF NOT EXISTS item_use (
  household_id INTEGER NOT NULL, ikey TEXT NOT NULL, name TEXT DEFAULT '', same_a TEXT DEFAULT '',
  same_b TEXT DEFAULT '', g_per_tsp REAL, size TEXT DEFAULT '', PRIMARY KEY (household_id, ikey)
);
-- A meal on the plan every day (the morning coffee): _run_repeats keeps REPEAT_DAYS of plan rows ahead
-- (filled_to = the last day added, so a day taken off stays off) and marks past days made.
CREATE TABLE IF NOT EXISTS plan_repeat (
  id INTEGER PRIMARY KEY AUTOINCREMENT, household_id INTEGER NOT NULL,  -- never reused: plan.repeat_id outlives a stopped one
  recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE, slot TEXT DEFAULT 'Breakfast',
  servings REAL DEFAULT 1, start TEXT NOT NULL, filled_to TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS plan_use (
  id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL REFERENCES plan(id) ON DELETE CASCADE,
  fridge_id INTEGER NOT NULL REFERENCES fridge(id) ON DELETE CASCADE, qty TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS grocery_plan (
  id INTEGER PRIMARY KEY, grocery_id INTEGER NOT NULL REFERENCES grocery(id) ON DELETE CASCADE,
  plan_id INTEGER NOT NULL REFERENCES plan(id) ON DELETE CASCADE, qty TEXT DEFAULT '', added INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS scan_devices (
  id INTEGER PRIMARY KEY, label TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, created_at TEXT,
  last_used TEXT, uses INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS autophoto (
  recipe_id INTEGER PRIMARY KEY REFERENCES recipes(id) ON DELETE CASCADE, tried_at TEXT, found INTEGER
);
-- Photo files taken off on purpose (filled by the triggers in init_db): _sweep_gone_files removes a file that was in
-- use at the time, server/backup.py takes them off the remote copy, and photo ids aren't given out again.
CREATE TABLE IF NOT EXISTS gone_files (filename TEXT PRIMARY KEY, photo_id INTEGER, at TEXT NOT NULL);
-- Accounts: the credential (email + password). A profile (a person in a household) points at one through
-- profiles.account_id; NULL = a person without the app. See "accounts" below.
CREATE TABLE IF NOT EXISTS accounts (
  id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, pass_hash TEXT NOT NULL, email_verified_at TEXT,
  scan_allowed INTEGER DEFAULT 0, created_at TEXT, last_login TEXT
);
CREATE TABLE IF NOT EXISTS auth_sessions (
  token_hash TEXT PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  created_at TEXT, last_used TEXT, expires_at TEXT NOT NULL, label TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_auth_sessions_account ON auth_sessions(account_id);
CREATE TABLE IF NOT EXISTS auth_codes (
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  purpose TEXT NOT NULL, code_hash TEXT NOT NULL, expires_at TEXT NOT NULL, tries INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS rate_limits (key TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_rate_limits_key ON rate_limits(key, at);
CREATE TABLE IF NOT EXISTS invites (
  id INTEGER PRIMARY KEY, household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  code_hash TEXT NOT NULL UNIQUE, made_by INTEGER, profile_id INTEGER REFERENCES profiles(id) ON DELETE CASCADE,
  expires_at TEXT NOT NULL, used_at TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS recipe_fav (
  household_id INTEGER NOT NULL, recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
  PRIMARY KEY (household_id, recipe_id)
);
-- A household uses a recipe that isn't its own: it copied it, or the household that added it was removed while this one had it
-- planned. A recipe whose household is gone (recipes.household_id NULL) can be read by the households listed here (_rvis).
CREATE TABLE IF NOT EXISTS recipe_use (
  recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE, PRIMARY KEY (recipe_id, household_id)
);
-- A person's usual changes to a recipe (no bacon, light mayo): JSON like diary.mods (see _parse_mods).
CREATE TABLE IF NOT EXISTS recipe_usual (
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
  mods TEXT DEFAULT '', PRIMARY KEY (profile_id, recipe_id)
);
-- A person's own choice for a group of ready swaps (always oat milk): server/swaps.py's group and choice. Private to them.
CREATE TABLE IF NOT EXISTS swap_always (
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  grp TEXT NOT NULL, choice TEXT NOT NULL, created_at TEXT, PRIMARY KEY (profile_id, grp)
);
-- Each person's favourite picture of a recipe or a food: one per subject ('r:12' or 'i:rice'), so
-- voting for another picture of it moves the vote. The most-voted picture is the default.
CREATE TABLE IF NOT EXISTS photo_votes (
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  subject TEXT NOT NULL,
  photo_id INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
  created_at TEXT, PRIMARY KEY (profile_id, subject)
);
CREATE INDEX IF NOT EXISTS ix_photo_votes_photo ON photo_votes(photo_id);
-- Prices read from receipts (the grocery list's household: shared lists share prices). pkey says which
-- product: 'upc:<12 digits>' / 'plu:<code>' when the receipt printed a code that checks out, else
-- 'n:<the name's words, sorted>'. price_alias remembers "same item as" merges for later receipts.
CREATE TABLE IF NOT EXISTS prices (
  id INTEGER PRIMARY KEY, household_id INTEGER NOT NULL, store TEXT NOT NULL, pkey TEXT NOT NULL,
  code TEXT DEFAULT '', name TEXT NOT NULL, raw TEXT DEFAULT '', paid REAL NOT NULL, regular REAL,
  qty REAL DEFAULT 1, unit TEXT DEFAULT 'ea', unit_price REAL, bought TEXT, created_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_prices_hh ON prices(household_id, pkey);
CREATE TABLE IF NOT EXISTS price_alias (
  household_id INTEGER NOT NULL, from_key TEXT NOT NULL, to_key TEXT NOT NULL, PRIMARY KEY (household_id, from_key)
);
CREATE TABLE IF NOT EXISTS stores (
  household_id INTEGER NOT NULL, name TEXT NOT NULL, created_at TEXT, PRIMARY KEY (household_id, name)
);
-- Names the household gave a receipt line (fixed in the review sheet or renamed on Prices), so the next
-- receipt reads it the same way: rkey = the product's code key, or 'raw:' + the line's letters.
CREATE TABLE IF NOT EXISTS receipt_names (
  household_id INTEGER NOT NULL, rkey TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY (household_id, rkey)
);
-- Where to buy: key 'aisle:<aisle>', a product's pkey, or 'food:<item_key>' (picked on the grocery list); value 'cheapest' | 'none' | 'store:<name>'.
CREATE TABLE IF NOT EXISTS price_pref (
  household_id INTEGER NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (household_id, key)
);
-- One tap on Made it (POST /api/made): the same key again does nothing twice, and `did` (JSON) is what Undo needs to take back
-- what it did and nothing else. profile_id = who cooked; ids are never reused. Cleared after MADE_DAYS.
CREATE TABLE IF NOT EXISTS made (
  id INTEGER PRIMARY KEY AUTOINCREMENT, household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  key TEXT NOT NULL, profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE, plan_id INTEGER REFERENCES plan(id) ON DELETE SET NULL,
  date TEXT NOT NULL, slot TEXT DEFAULT '', mods TEXT DEFAULT '', did TEXT DEFAULT '', created_at TEXT, undone_at TEXT,
  UNIQUE (household_id, key)
);
-- "Ann made chili today": what a person who has the app is offered to log themselves, until they do, dismiss it (gone_at)
-- or the day is over.
CREATE TABLE IF NOT EXISTS made_offer (
  made_id INTEGER NOT NULL REFERENCES made(id) ON DELETE CASCADE,
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  servings REAL NOT NULL, gone_at TEXT, PRIMARY KEY (made_id, profile_id)
);
CREATE INDEX IF NOT EXISTS ix_made_offer_profile ON made_offer(profile_id);
CREATE INDEX IF NOT EXISTS ix_diary_profile_date ON diary(profile_id, date);
CREATE INDEX IF NOT EXISTS ix_plan_date ON plan(date);
"""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA secure_delete=ON")  # overwrite what is deleted: the nightly backup copies free pages too
    return con


@contextmanager
def db(write: bool = False):
    con = connect()
    try:
        if write:
            with _lock:
                _still_here(con)
                yield con
                con.execute(
                    "INSERT INTO meta(key,value) VALUES('version','1') "
                    "ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1"
                )
                con.commit()
        else:
            yield con
    finally:
        con.close()


@contextmanager
def db_snap():
    """Reads that belong together, such as "may they see this?" and the thing itself: all of the same moment."""
    with db() as con:
        con.execute("BEGIN")
        yield con


def _still_here(con) -> None:
    """A write that was under way while the account was deleted, or its person moved to another household, must not
    leave rows behind."""
    aid, me = _ACCT.get(), _ME.get()
    if aid is not None and not con.execute(
            "SELECT 1 FROM accounts a WHERE a.id=?1 AND (?2 IS NULL OR EXISTS "
            "(SELECT 1 FROM profiles p WHERE p.id=?2 AND p.account_id=a.id AND p.household_id IS ?3))",
            (aid, me, _HH.get())).fetchone():
        raise HTTPException(401, "Sign in again.")


@contextmanager
def db_quiet():
    """A write that is not a data change (sessions, rate limits, codes): no version bump, so no client refreshes."""
    con = connect()
    try:
        with _lock:
            yield con
            con.commit()
    finally:
        con.close()


@contextmanager
def db_dry():
    """A write that is only tried out: everything is taken back at the end, and no client hears of it."""
    con = connect()
    try:
        with _lock:
            con.execute("BEGIN IMMEDIATE")
            try:
                yield con
            finally:
                con.rollback()
    finally:
        con.close()


def _add_column(con, table: str, col: str, decl: str) -> None:
    if col not in {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


# sugar_g is all sugar, added_sugar_g the part of it that was added (natural = the rest; see server/sugar.py)
EST_COLS = {"kcal": "est_kcal", "protein_g": "est_protein_g", "carbs_g": "est_carbs_g", "fat_g": "est_fat_g",
            "sugar_g": "est_sugar_g", "added_sugar_g": "est_added_sugar_g"}
TYPED_COLS = {"kcal": "kcal_per_serving", "protein_g": "protein_g", "carbs_g": "carbs_g", "fat_g": "fat_g",
              "sugar_g": "sugar_g", "added_sugar_g": "added_sugar_g"}


def with_estimate(r: dict) -> dict:
    """Fill missing kcal/macros from the saved estimate; kcal_est=1 marks calories that are estimated."""
    r["kcal_est"] = int(r.get("kcal_per_serving") is None and r.get("est_kcal") is not None)
    for k, col in TYPED_COLS.items():
        if r.get(col) is None and r.get(EST_COLS[k]) is not None:
            r[col] = r[EST_COLS[k]]
    return r


FOOD_COLUMNS = {
    "source": "TEXT DEFAULT ''", "source_id": "TEXT DEFAULT ''", "serving_g": "REAL",
    "fiber_g": "REAL", "sugar_g": "REAL", "added_sugar_g": "REAL", "sat_fat_g": "REAL", "sodium_mg": "REAL",
    "cholesterol_mg": "REAL", "potassium_mg": "REAL",
    "per100": "TEXT DEFAULT ''", "portions": "TEXT DEFAULT ''", "package": "TEXT DEFAULT ''",
    "edited": "INTEGER DEFAULT 0",  # changed by hand (Edit food): the USDA importer leaves it alone
    "description": "TEXT DEFAULT ''",  # what it is and why you'd pick it (recipe_import.short_text)
    # Where a food found online is from: 'fdc' (USDA FoodData Central) or 'off' (Open Food Facts, under the ODbL: it has to be
    # credited, and this tells those rows apart). '' for any other food, and for online ones saved before 2026-12-30.
    "origin": "TEXT DEFAULT ''",
}
ORIGINS = ("fdc", "off")


# Catalog foods that never stand in for a recipe's ingredient: whole restaurant dishes, and foods someone only
# logged (found online or typed in).
NOT_INGREDIENTS = ("restaurant", "online", "typed")


def _foods_migrate(con) -> None:
    """foods.household_id: whose food it is. NULL = the shared catalog (USDA, the recipe sheet's foods, the seeded
    restaurant dishes and snacks); else a household added it and only that household sees it. copy_of = this is the
    household's own version of that food, shown to it in the original's place (_foods_of)."""
    _add_column(con, "foods", "household_id", "INTEGER")
    _add_column(con, "foods", "copy_of", "INTEGER")
    # (source, source_id) is unique among the shared foods, and in each household (importer/import_usda.py upserts on
    # the shared one)
    con.execute("DROP INDEX IF EXISTS foods_source")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_foods_shared ON foods(source, source_id) "
                "WHERE source <> '' AND household_id IS NULL")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_foods_hh ON foods(household_id, source, source_id) "
                "WHERE source <> '' AND household_id IS NOT NULL")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_foods_copy ON foods(household_id, copy_of) WHERE copy_of IS NOT NULL")
    if not con.execute("SELECT 1 FROM meta WHERE key='foods_household'").fetchone():
        # What people logged so far (typed in, picked online) is the owner's household's. The label foods from before are
        # plain staples the starter library is weighed with (spirits, curry pastes...), so they stay shared.
        con.execute("UPDATE foods SET household_id=1 WHERE household_id IS NULL AND source IN ('typed', 'online')")
        con.execute("INSERT INTO meta(key, value) VALUES('foods_household', '1')")


# Each household has its own people, diaries, kitchen, grocery list, plan, notes, photos, recipes, usual
# kinds and favourites. Household 1 is the owner's.
HH_TABLES = ("profiles", "grocery", "fridge", "plan", "notes", "recipes")


def _households_migrate(con) -> None:
    con.execute("INSERT OR IGNORE INTO households(id, name, created_at) VALUES(1, 'Home', ?)", (now(),))
    for t in (*HH_TABLES, "photos"):
        _add_column(con, t, "household_id", "INTEGER")
    old_pref = "household_id" not in {r["name"] for r in con.execute("PRAGMA table_info(item_pref)")}
    has_pref = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='item_pref'").fetchone()
    if has_pref and old_pref:
        con.execute("ALTER TABLE item_pref RENAME TO item_pref_old")
    con.execute("CREATE TABLE IF NOT EXISTS item_pref (household_id INTEGER NOT NULL, vkey TEXT NOT NULL, "
                "variety TEXT NOT NULL, PRIMARY KEY (household_id, vkey))")
    if has_pref and old_pref:
        con.execute("INSERT INTO item_pref(household_id, vkey, variety) SELECT 1, vkey, variety FROM item_pref_old")
        con.execute("DROP TABLE item_pref_old")
    if not con.execute("SELECT 1 FROM meta WHERE key='households'").fetchone():
        # Everything that exists now is the owner's. Photos found online (source_url) stay shared (NULL).
        for t in HH_TABLES:
            con.execute(f"UPDATE {t} SET household_id=1 WHERE household_id IS NULL")
        con.execute("UPDATE photos SET household_id=1 WHERE household_id IS NULL AND COALESCE(source_url,'')=''")
        # Meal photos from the diary are private: their own kind, out of the gallery.
        con.execute("UPDATE photos SET kind='meal' WHERE kind='personal' AND COALESCE(item_key,'')='' "
                    "AND id IN (SELECT photo_id FROM diary WHERE photo_id IS NOT NULL)")
        con.execute("INSERT OR IGNORE INTO recipe_fav(household_id, recipe_id) SELECT 1, id FROM recipes WHERE favorite=1")
        con.execute("INSERT INTO meta(key, value) VALUES('households', '1')")
    for t in ("profiles", "grocery", "fridge", "plan", "notes"):
        con.execute(f"CREATE INDEX IF NOT EXISTS ix_{t}_hh ON {t}(household_id)")
    # Lists a household shares with the owner's (household 1): one kitchen / grocery list for both,
    # and recipes either can change plus shared favourites. See _scope_for.
    for col in ("share_kitchen", "share_grocery", "share_recipes"):
        _add_column(con, "households", col, "INTEGER DEFAULT 0")


GOOD_FOR = ("Breakfast", "Lunch", "Dinner", "Snack")
_DRINK_TITLE = re.compile(r"\b(latte|coffee|cappuccino|espresso|cold brew|lemonade)\b(?!.*\bcake\b)", re.I)


def _good_for(v) -> str:
    """'lunch, breakfast' or a list -> 'Breakfast,Lunch' (known meals only, in day order)."""
    have = {str(x).strip().lower() for x in (v if isinstance(v, list) else str(v or "").split(","))}
    return ",".join(m for m in GOOD_FOR if m.lower() in have)


def _sugar_foods(con) -> None:
    """Catalog foods that know their sugar but not how much was added (USDA, older labels): work it out
    (sugar.fill), in the column and in per100. Runs at every start, so a USDA re-import is covered too."""
    todo = con.execute("SELECT id, name, food_group, sugar_g, added_sugar_g, per100 FROM foods WHERE sugar_g IS NOT NULL "
                       "AND (added_sugar_g IS NULL OR (per100 LIKE '%\"sugar_g\"%' AND per100 NOT LIKE '%added_sugar_g%'))")
    for r in todo.fetchall():
        f = dict(r)
        if sugar.fill(f):
            con.execute("UPDATE foods SET added_sugar_g=?, per100=? WHERE id=?", (f["added_sugar_g"], f["per100"], f["id"]))


def _kinds_migrate(con) -> None:
    """Once: categories say what a recipe is, not when it's eaten. Breakfast / Lunch / Dinner become
    Mains (drinks and smoothies by title) and the meal moves to good_for; 'Juices & Smoothies' splits
    into Smoothies and Drinks."""
    if con.execute("SELECT 1 FROM meta WHERE key='kinds_v1'").fetchone():
        return
    for r in con.execute("SELECT id, title, category, good_for FROM recipes").fetchall():
        old, title = r["category"] or "", r["title"] or ""
        smoothie = "smoothie" in title.lower()
        meal = old if old in ("Breakfast", "Lunch", "Dinner") else "Snack" if old == "Snacks" else ""
        if old == "Juices & Smoothies":
            new = "Smoothies" if smoothie else "Drinks"
        elif old in ("Breakfast", "Lunch", "Dinner", "Meals"):
            new = "Smoothies" if smoothie else "Drinks" if _DRINK_TITLE.search(title) else "Mains"
        else:
            new = old
        con.execute("UPDATE recipes SET category=?, good_for=? WHERE id=?",
                    (new, _good_for([meal, r["good_for"] or ""]), r["id"]))
    con.execute("INSERT INTO meta(key, value) VALUES('kinds_v1', '1')")


def _units_migrate(con) -> None:
    """Once: every saved amount in the app's units (server/units.py). Words that weren't a unit ('12 ounce
    cup', 'half a bag') move to the prep / note. grocery_plan and plan_use change with the grocery and
    kitchen rows so taking a meal off the plan still finds its amounts."""
    if con.execute("SELECT 1 FROM meta WHERE key='units_v1'").fetchone():
        return
    for r in con.execute("SELECT id, qty, unit, prep FROM ingredients").fetchall():
        q, u, ex = units.norm_ing(r["qty"], r["unit"])
        p = units.note_with(r["prep"], ex)
        if (q, u, p) != (r["qty"] or "", r["unit"] or "", r["prep"] or ""):
            con.execute("UPDATE ingredients SET qty=?, unit=?, prep=? WHERE id=?", (q, u, p, r["id"]))
    for t in ("grocery", "fridge"):
        for r in con.execute(f"SELECT id, qty, note FROM {t}").fetchall():
            q, ex = units.norm_text(r["qty"])
            n = units.note_with(r["note"], ex)
            if (q, n) != (r["qty"] or "", r["note"] or ""):
                con.execute(f"UPDATE {t} SET qty=?, note=? WHERE id=?", (q, n, r["id"]))
    for t in ("grocery_plan", "plan_use"):
        for r in con.execute(f"SELECT id, qty FROM {t}").fetchall():
            q = units.norm_text(r["qty"])[0]
            if q != (r["qty"] or ""):
                con.execute(f"UPDATE {t} SET qty=? WHERE id=?", (q, r["id"]))
    con.execute("INSERT INTO meta(key, value) VALUES('units_v1', '1')")


def _forget_old_sign_in(con) -> bool:
    """Before accounts there was a key per household, and a name, password and token per person. Nothing reads those any
    more, so what is stored of them goes; the two empty columns stay (an older version of this server needs them). At every
    start, because an older backup that is put back has them again. True when there was something."""
    cleared = 0
    for table, col in (("profiles", "pass_hash"), ("households", "key_hash")):
        if col in {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}:
            cleared += con.execute(f"UPDATE {table} SET {col}='' WHERE COALESCE({col}, '')<>''").rowcount
    cleared += con.execute("DELETE FROM rate_limits WHERE key LIKE 'legacy-login:%'").rowcount
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'").fetchone():
        con.execute("DROP TABLE sessions")
        cleared += 1
    return cleared > 0


def init_db() -> None:
    con = connect()
    con.executescript(SCHEMA)
    _add_column(con, "photos", "source_url", "TEXT DEFAULT ''")
    _add_column(con, "photos", "item_key", "TEXT DEFAULT ''")  # a picture of one food ('rice'), not a recipe
    # Shared with everyone (every household sees it and can vote on it), and who shared it.
    if "shared" not in {r["name"] for r in con.execute("PRAGMA table_info(photos)")}:
        _add_column(con, "photos", "shared", "INTEGER DEFAULT 0")
        # covers and food pictures were already shown to everyone
        con.execute("UPDATE photos SET shared=1 WHERE COALESCE(item_key,'')<>'' "
                    "OR id IN (SELECT cover_photo_id FROM recipes WHERE cover_photo_id IS NOT NULL)")
    _add_column(con, "photos", "profile_id", "INTEGER")
    con.execute("DROP TABLE IF EXISTS item_tried")  # food pictures are no longer looked up (web/foodicons.js)
    _add_column(con, "plan", "made_at", "TEXT")
    _add_column(con, "plan", "shopped", "INTEGER DEFAULT 0")
    _add_column(con, "plan", "repeat_id", "INTEGER")  # made by a plan_repeat (every day)
    # This time's changes to the recipe (JSON like diary.mods), and the ingredients (JSON list of _need_key) the kitchen
    # wasn't to save for it: Made it follows both.
    _add_column(con, "plan", "mods", "TEXT DEFAULT ''")
    _add_column(con, "plan", "skip", "TEXT DEFAULT ''")
    _add_column(con, "plan_repeat", "mods", "TEXT DEFAULT ''")
    _add_column(con, "diary", "photo_id", "INTEGER")
    _add_column(con, "diary", "mods", "TEXT DEFAULT ''")  # skipped / swapped / extra ingredients (JSON)
    # Eaten from the kitchen (Log food → In your kitchen): which row, how much came off it (in the row's unit),
    # and the row as it was when it was used up (JSON), so deleting the entry puts it back.
    _add_column(con, "diary", "fridge_id", "INTEGER")
    _add_column(con, "diary", "fridge_qty", "TEXT DEFAULT ''")
    _add_column(con, "diary", "fridge_row", "TEXT DEFAULT ''")
    # Sugar (all of it, and the part that was added): diary rows and typed-in recipe values; NULL = not known
    for t in ("diary", "recipes"):
        _add_column(con, t, "sugar_g", "REAL")
        _add_column(con, t, "added_sugar_g", "REAL")
    _add_column(con, "recipes", "description", "TEXT DEFAULT ''")  # what it is and why you'd pick it; notes = cooking notes
    _add_column(con, "recipes", "serving_size", "TEXT DEFAULT ''")  # what one serving is, e.g. "1 cup"
    _add_column(con, "steps", "phase", "TEXT DEFAULT ''")  # prep / cook / finish; '' = the app guesses
    # A step's picture or uploaded clip (photos row, kind 'step', no recipe_id so it never becomes a
    # cover or shows in the gallery) and/or a video link (mp4 with #t=start,end, YouTube, Vimeo).
    _add_column(con, "steps", "photo_id", "INTEGER")
    _add_column(con, "steps", "video_url", "TEXT DEFAULT ''")
    _add_column(con, "recipes", "video_url", "TEXT DEFAULT ''")  # the whole recipe's how-to video
    # Kind of an item (apples: 'Honeycrisp'); groups and kinds are in web/varieties.js. '' = no pick
    # (the grocery row then shows the household's usual kind from item_pref, or none).
    _add_column(con, "grocery", "variety", "TEXT DEFAULT ''")
    # What planned meals need of a row bought in store packages ('1 cup' of rice for '1 × 2 lb bag'), so the
    # next meal can share the bag; the same per meal in grocery_plan.need. '' = a row in plain amounts.
    _add_column(con, "grocery", "need", "TEXT DEFAULT ''")
    _add_column(con, "grocery_plan", "need", "TEXT DEFAULT ''")
    _add_column(con, "ingredients", "variety", "TEXT DEFAULT ''")  # the recipe's recommended kind
    # How much of it ends up in the food ('3 tbsp' of a quart of frying oil); '' = all of it (or the fry default).
    _add_column(con, "ingredients", "eaten", "TEXT DEFAULT ''")
    if "meal" not in {r["name"] for r in con.execute("PRAGMA table_info(fridge)")}:
        # A cooked meal (chili in containers) rather than something bought; leftovers already were one.
        _add_column(con, "fridge", "meal", "INTEGER DEFAULT 0")
        con.execute("UPDATE fridge SET meal=1 WHERE kind='Leftovers'")
    # How it was bought (shelf_life.PACKAGES: bag, frozen, can...); '' = fresh / not said.
    _add_column(con, "fridge", "package", "TEXT DEFAULT ''")
    # A full container of it ('4 oz'); qty is what's left, so qty / full is how full it is.
    _add_column(con, "fridge", "full", "TEXT DEFAULT ''")
    # The day it was opened (NULL = still sealed): the use-by is then capped at shelf_life.opened_days.
    _add_column(con, "fridge", "opened_at", "TEXT")
    # How a cooked meal was put away (vacuum / container / bag / wrap), for its thaw and reheat steps.
    _add_column(con, "fridge", "stored", "TEXT DEFAULT ''")
    # A planned meal eaten from leftovers: no shopping, its plan_use is the kitchen meal row it comes out of.
    _add_column(con, "plan", "leftover", "INTEGER DEFAULT 0")
    # How to reheat and serve the recipe's leftovers ('cook fresh spaghetti'), shown with the reheat steps.
    _add_column(con, "recipes", "reheat", "TEXT DEFAULT ''")
    # The day an every-day meal's food was put on the grocery list for running low ('' = not yet / restocked).
    _add_column(con, "item_use", "listed", "TEXT DEFAULT ''")
    # Food catalog (importer/import_usda.py): nutrition per `serving`, plus per-100 g values and
    # household measures as JSON so the app can work out any portion, and typical package sizes.
    for col, decl in FOOD_COLUMNS.items():
        _add_column(con, "foods", col, decl)
    # Nutrition estimated from the ingredients (estimate_nutrition), per serving; typed-in values win
    for col in EST_COLS.values():
        _add_column(con, "recipes", col, "REAL")
    _add_column(con, "recipes", "good_for", "TEXT DEFAULT ''")  # meals it suits: 'Breakfast,Lunch'
    _households_migrate(con)
    # A diary picture is the person's whose diary it is in (_photo_owner), also one from before that was written down.
    con.execute("UPDATE photos SET profile_id=(SELECT MIN(d.profile_id) FROM diary d WHERE d.photo_id=photos.id) "
                "WHERE kind='meal' AND profile_id IS NULL AND (SELECT COUNT(DISTINCT d.profile_id) FROM diary d "
                "WHERE d.photo_id=photos.id)=1")
    _foods_migrate(con)
    _add_column(con, "photos", "bytes", "INTEGER")  # the file's size, for a household's photo space (NULL = from before)
    _add_column(con, "invites", "account_id", "INTEGER")  # the account made with this code: nobody else can use it
    _add_column(con, "profiles", "account_id", "INTEGER")  # the account that signs in as this person
    _add_column(con, "scan_devices", "profile_id", "INTEGER")  # who was signed in on it last (its label can hold a name)
    for name, event, when in (("photos_gone", "DELETE", ""),
                              ("photos_swapped", "UPDATE OF filename", "WHEN OLD.filename<>NEW.filename ")):
        con.execute(f"CREATE TRIGGER IF NOT EXISTS {name} AFTER {event} ON photos {when}BEGIN "
                    "INSERT OR REPLACE INTO gone_files(filename, photo_id, at) "
                    "VALUES(OLD.filename, OLD.id, strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')); END")
    con.execute("DELETE FROM gone_files WHERE at<?", ((datetime.now() - timedelta(days=GONE_DAYS)).isoformat(),))
    # How daily targets are worked out (backlog item 8): 'standard' (food-label values, no details), 'general'
    # (sex + age band with typical US numbers) or 'own' (exact details). '' = own when height and weight are set.
    # Recipes are private to their household (and those sharing recipes with it, rgroup()); library=1 is the starter
    # library every household reads (backlog item 2, decided 2026-12-21). The owner's recipes start as the library.
    _add_column(con, "recipes", "library", "INTEGER DEFAULT 0")
    if not con.execute("SELECT 1 FROM meta WHERE key='recipe_library'").fetchone():
        con.execute("UPDATE recipes SET library=1 WHERE household_id=1")
        con.execute("INSERT INTO meta(key, value) VALUES('recipe_library', '1')")
    _add_column(con, "profiles", "target_mode", "TEXT DEFAULT ''")
    _add_column(con, "profiles", "age_band", "TEXT DEFAULT ''")
    for c in ("share_diary", "share_weight", "share_profile"):  # see SHARE_COLS: off until the person turns it on
        _add_column(con, "profiles", c, "INTEGER DEFAULT 0")
    _add_column(con, "profiles", "water_on", "INTEGER DEFAULT 0")
    _add_column(con, "profiles", "water_goal_oz", "REAL")  # NULL = by weight (_water_goal)
    # Where a store is on Google Maps (server/places.py), and whether other households may find it.
    for col, decl in (("place_id", "TEXT DEFAULT ''"), ("maps_url", "TEXT DEFAULT ''"), ("address", "TEXT DEFAULT ''"),
                      ("shared", "INTEGER DEFAULT 0")):
        _add_column(con, "stores", col, decl)
    con.execute("CREATE INDEX IF NOT EXISTS ix_stores_shared ON stores(shared) WHERE shared=1")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_profiles_account ON profiles(account_id) "
                "WHERE account_id IS NOT NULL")
    _units_migrate(con)
    _kinds_migrate(con)
    for event in ("INSERT", "UPDATE", "DELETE"):  # so _food_names knows when to read them again
        con.execute(f"CREATE TRIGGER IF NOT EXISTS foods_{event.lower()} AFTER {event} ON foods BEGIN INSERT INTO meta(key, value) "
                    "VALUES('foods_version', '1') ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1; END")
    con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('last_gone_person', '0')")  # see _new_person
    seed_foods.seed(con)
    _sugar_foods(con)
    forgot = _forget_old_sign_in(con)
    con.commit()
    if forgot:  # not in the write-ahead log either
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        print("What was stored for the old sign-in (household keys, names with passwords) is cleared.", flush=True)
    con.close()


init_db()

# ---------------------------------------------------------------- auth / app

# The household making this request. Set by require_auth (async, so the value reaches the endpoint,
# which runs in a worker thread with a copy of this context). hh() fails closed when it isn't set.
_HH: contextvars.ContextVar[Optional[int]] = contextvars.ContextVar("household", default=None)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# Which household's rows a request uses for each shared list (see _scope_for).
_SCOPE: contextvars.ContextVar[Optional[dict]] = contextvars.ContextVar("scope", default=None)


def _scope_for(hid: int) -> dict:
    """A household that shares its kitchen / grocery list with the owner's uses household 1's rows
    (shared rows are stored as household 1's). Recipes stay a library everyone reads: households
    sharing recipes (and the owner) may change each other's and keep one set of favourites."""
    con = connect()
    try:
        hs = {r["id"]: dict(r) for r in con.execute(
            "SELECT id, share_kitchen, share_grocery, share_recipes FROM households")}
    finally:
        con.close()
    me = hs.get(hid) or {}
    in_circle = hid == 1 or bool(me.get("share_recipes"))
    circle = (1, *sorted(i for i, h in hs.items() if i != 1 and h["share_recipes"]))
    return {"kitchen": 1 if me.get("share_kitchen") else hid, "grocery": 1 if me.get("share_grocery") else hid,
            "recipes": 1 if in_circle else hid, "rgroup": circle if in_circle else (hid,)}


SESSION_DAYS, BRIEF_MINUTES = 180, 30


def _session_account(token: str) -> Optional[dict]:
    """The account, its person and household for a Bearer token, or None (unknown or expired)."""
    th = _token_hash(token)
    with db() as con:
        r = one(con.execute(
            "SELECT s.token_hash, s.last_used, a.id AS account_id, a.email, a.email_verified_at, p.id AS profile_id, "
            "p.household_id FROM auth_sessions s JOIN accounts a ON a.id=s.account_id "
            "LEFT JOIN profiles p ON p.account_id=a.id WHERE s.token_hash=? AND s.expires_at>?", (th, now())))
    if r and (r["last_used"] or "") < (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds"):
        with db_quiet() as con:  # slide the expiry, at most once an hour
            con.execute("UPDATE auth_sessions SET last_used=?, expires_at=? WHERE token_hash=?",
                        (now(), (datetime.now() + timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds"), th))
    return r


def _authenticate(request: Request, need_household: bool) -> None:
    """Sets the request's account / person / household. 401 = sign in; 412 'no_household' / 'verify_email' = signed in but
    not ready (only account routes allow that); 428 = this device still sends the sign-in from before accounts, a household
    key or a person's token (right or wrong, same answer: the app goes to its sign-in page and says so)."""
    h = request.headers.get("authorization") or ""
    if h[:7].lower() != "bearer ":
        if request.headers.get("x-api-key") or request.headers.get("x-person-token"):
            raise HTTPException(428, "The old sign-in is turned off. Sign in with your email.")
        raise HTTPException(401, "Sign in.")
    r = _session_account(h[7:].strip())
    if not r:
        raise HTTPException(401, "Sign in again.")
    _ACCT.set(r["account_id"])
    _ME.set(r["profile_id"])
    _OPERATOR.set(r["email"] in OPERATOR_EMAILS and bool(r["email_verified_at"]))
    _HH.set(r["household_id"])
    if need_household:
        if REQUIRE_EMAIL_VERIFY and not r["email_verified_at"]:
            raise HTTPException(412, "verify_email")
        if r["household_id"] is None:
            raise HTTPException(412, "no_household")
        _SCOPE.set(_scope_for(r["household_id"]))


# The longest text a request may send: names and amounts, what people write at length, and anything else. Most of it is looked
# through with patterns that take far longer the longer it is, while everybody else waits.
SHORT_TEXT, ANY_TEXT, LONG_TEXT = 500, 2_000, 50_000
SHORT_KEYS = {"title", "item", "name", "names", "qty", "unit", "prep", "section", "variety", "aisle", "brand", "serving", "size", "package"}
LONG_KEYS = {"body", "notes", "note", "text", "description", "reheat", "tags", "mods", "per100", "portions"}

_HALF = re.compile("[\ud800-\udfff]")  # half a character: no database or answer takes it


async def _check_request(request: Request) -> None:
    """400 for a text that is far too long or can't be written, or a number that isn't one (NaN, 1e999) or doesn't fit the
    database. For JSON however its type is spelled, and for the texts in a form."""
    if len(request.url.query) > 4000:
        raise HTTPException(400, "That's too much text to search for.")
    kind = (request.headers.get("content-type") or "").lower()
    if request._form is not None:  # the route takes a form: FastAPI has read it by now
        todo: list = [(k, v) for k, v in request._form.multi_items() if isinstance(v, str)]
    elif ("json" in kind or not kind) and await request.body():
        try:
            todo = [("", await request.json())]  # (kept by the request: it isn't read twice)
        except (ValueError, RecursionError):
            raise HTTPException(400, "That isn't JSON.")
    else:
        return
    while todo:
        k, v = todo.pop()
        if isinstance(v, dict):
            for x in v:
                if len(x) > SHORT_TEXT or _HALF.search(x):
                    raise HTTPException(400, "One of the names in that is too long, or can't be read.")
            todo += v.items()
        elif isinstance(v, list):
            todo += [(k, x) for x in v]
        elif isinstance(v, str):
            if _HALF.search(v):
                raise HTTPException(400, "Part of that text can't be read.")
            if len(v) > (SHORT_TEXT if k in SHORT_KEYS else LONG_TEXT if k in LONG_KEYS else ANY_TEXT):
                raise HTTPException(400, f"That's too long: {v[:40]}...")
        elif isinstance(v, (int, float)) and not abs(v) < 2 ** 63:  # (NaN isn't either)
            raise HTTPException(400, "One of the numbers can't be right.")


async def require_auth(request: Request):
    """Every data route: a signed-in account that belongs to a household."""
    _authenticate(request, True)
    await _check_request(request)


async def require_account(request: Request):
    """Account routes: a signed-in account is enough (it may not be in a household yet)."""
    _authenticate(request, False)
    await _check_request(request)


def hh() -> int:
    v = _HH.get()
    if v is None:  # a route that needs a household was given an account without one
        raise RuntimeError("no household for this request")
    return v


def _sc(k: str):
    v = _SCOPE.get()
    if v is None:
        raise RuntimeError("no household for this request")
    return v[k]


def kh() -> int:
    """Whose kitchen (fridge rows) this request uses."""
    return _sc("kitchen")


def gh() -> int:
    """Whose grocery list (and usual kinds) this request uses."""
    return _sc("grocery")


def rh() -> int:
    """Whose recipe favourites this request uses."""
    return _sc("recipes")


def rgroup() -> tuple:
    """Households whose recipes this one may change."""
    return _sc("rgroup")


def _in(ids) -> str:
    return ",".join("?" * len(ids))


def _scope_of(table: str) -> int:
    return kh() if table == "fridge" else gh() if table == "grocery" else hh()


MAX_BODY = 4 * 1024 * 1024  # any request that isn't an upload
MAX_SCAN = 5 * 1024 * 1024
FORM_EXTRA = 256 * 1024  # room for an upload form's other fields


class BodyLimit:
    """Stops a body that is too big before it is stored anywhere: by its Content-Length, else while it comes in. FastAPI
    reads a form to the end before it runs the sign-in check, so for the two uploads that check is made here first."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        up = {"/api/photos": (MAX_CLIP, "That file is too large."),
              "/api/scan": (MAX_SCAN, "photo too large to scan (5 MB max)")}.get(scope["path"]) if scope["method"] == "POST" else None
        limit, msg = (up[0] + FORM_EXTRA, up[1]) if up else (MAX_BODY, "That's too much at once.")
        req = Request(scope)
        try:
            if up:
                await run_in_threadpool(_authenticate, req, True)
            size = req.headers.get("content-length") or "0"
            if not size.isdigit() or int(size) > limit:
                raise HTTPException(413, msg)
        except HTTPException as e:
            return await JSONResponse({"detail": e.detail}, e.status_code)(scope, receive, send)
        got = 0

        async def counted():
            nonlocal got
            m = await receive()
            got += len(m.get("body") or b"")
            if got > limit:
                raise HTTPException(413, msg)
            return m

        await self.app(scope, counted, send)


def _finite(x):
    if isinstance(x, float):
        return x if abs(x) < float("inf") else None
    return {k: _finite(v) for k, v in x.items()} if isinstance(x, dict) else [_finite(v) for v in x] if isinstance(x, (list, tuple)) else x


class Answer(JSONResponse):
    """One stored number that isn't one (JSON has no infinity) must not keep a whole page from opening: it goes out as none."""

    def render(self, content) -> bytes:
        try:
            return super().render(content)
        except ValueError:
            return super().render(_finite(content))


app = FastAPI(title="Meal Prep API", version="1.0", default_response_class=Answer, docs_url="/docs" if API_DOCS else None,
              redoc_url="/redoc" if API_DOCS else None, openapi_url="/openapi.json" if API_DOCS else None)
app.add_middleware(BodyLimit)
app.add_middleware(  # added last, so it is outermost: the app can read a refusal too
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    # the second and the last one are the old sign-in's: a page from before still sends them, and has to be able to read the 428
    allow_headers=["Authorization", "X-API-Key", "X-Scan-Token", "Content-Type", "X-Person-Token"],
)
auth = [Depends(require_auth)]
auth_account = [Depends(require_account)]
anyone = [Depends(_check_request)]  # no account needed


def rows(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


def one(cur) -> Optional[dict]:
    r = cur.fetchone()
    return dict(r) if r else None


def _clean(body: dict, allowed: set[str]) -> dict:
    return {k: v for k, v in body.items() if k in allowed}


_number_cols: dict[str, set] = {}
DAY_COLS = {"date", "start", "expires_at", "purchased_at", "frozen_at", "opened_at", "birthdate"}
_DAY = re.compile(r"\d{4}-\d\d-\d\d(?:[T ][\d:.]{1,15}(?:Z|[+-][\d:]{2,5})?)?")


def _check_values(con, table: str, data: dict) -> None:
    """400 when a number column gets something else, or a day column something that isn't a day: the pages that read it
    later count on it. None and '' are none."""
    if table not in _number_cols:
        _number_cols[table] = {r[1] for r in con.execute(f"PRAGMA table_info({table})") if r[2].upper() in ("REAL", "INTEGER")}
    for k, v in data.items():
        if v is None or v == "":
            continue
        if k in DAY_COLS:
            try:
                ok = _DAY.fullmatch(v) and datetime.fromisoformat(v)
            except (TypeError, ValueError):
                ok = False
            if not ok:
                raise HTTPException(400, "That isn't a day.")
        if k in _number_cols[table]:
            try:
                ok = abs(float(v)) < 2 ** 63
            except (TypeError, ValueError, OverflowError):
                ok = False
            if not ok:
                raise HTTPException(400, f"That isn't a number: {str(v)[:40]}")
        elif isinstance(v, (dict, list)):
            raise HTTPException(400, f"{k} has to be text.")


def _insert(con, table: str, data: dict) -> int:
    if not data:
        raise HTTPException(400, "empty body")
    _check_values(con, table, data)
    if table in HH_TABLES:  # always this request's household, whatever the body said
        data = {**data, "household_id": _scope_of(table)}
    if table == "photos":  # never the id of a deleted one: browsers keep a photo for a day (photo_file)
        data = {**data, "id": con.execute("SELECT MAX(COALESCE((SELECT MAX(id) FROM photos), 0), "
                                          "COALESCE((SELECT MAX(photo_id) FROM gone_files), 0)) + 1").fetchone()[0]}
    cols = ",".join(data)
    qs = ",".join("?" for _ in data)
    return con.execute(f"INSERT INTO {table}({cols}) VALUES({qs})", list(data.values())).lastrowid


def _update(con, table: str, id_: int, data: dict) -> None:
    if not data:
        return
    data = {k: v for k, v in data.items() if k != "household_id"}
    _check_values(con, table, data)
    sets = ",".join(f"{k}=?" for k in data)
    if table == "recipes":
        g = rgroup()
        cur = con.execute(f"UPDATE {table} SET {sets} WHERE id=? AND (household_id IN ({_in(g)}) OR household_id IS NULL AND ?)",
                          [*data.values(), id_, *g, int(_library_keeper())])
    elif table in HH_TABLES:
        cur = con.execute(f"UPDATE {table} SET {sets} WHERE id=? AND household_id=?",
                          [*data.values(), id_, _scope_of(table)])
    else:
        cur = con.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*data.values(), id_])
    if cur.rowcount == 0:
        raise HTTPException(404, f"{table} {id_} not found")


def _own(con, table: str, id_, what: str = "item") -> dict:
    """A row of this household, or 404 (another household's row looks the same as a missing one)."""
    r = one(con.execute(f"SELECT * FROM {table} WHERE id=? AND household_id=?", (id_, _scope_of(table))))
    if not r:
        raise HTTPException(404, f"{what} not found")
    return r


def _rvis(alias: str = "r") -> tuple[str, tuple]:
    """SQL (and its arguments) for the recipes this request may see: the starter library, its own group's, of those whose
    household was removed (household_id NULL) the ones its household uses (the operator: all of them), and what is on its
    household's plan. A recipe can only be planned while it can be seen, so that last one is for what came out of the
    library, or isn't shared any more, after it was planned: the plan and the kitchen still have to read it."""
    g = rgroup()
    return (f"({alias}.library=1 OR {alias}.household_id IN ({_in(g)}) OR ({alias}.household_id IS NULL AND "
            f"(? OR {alias}.id IN (SELECT recipe_id FROM recipe_use WHERE household_id=?))) "
            f"OR {alias}.id IN (SELECT recipe_id FROM plan WHERE household_id=? AND recipe_id IS NOT NULL) "
            f"OR {alias}.id IN (SELECT recipe_id FROM plan_repeat WHERE household_id=?))",
            (*g, int(_library_keeper()), hh(), hh(), hh()))


def _may_change(owner: Optional[int]) -> bool:
    """May this request change the recipes of household `owner`? Its own group's; those of a removed one (None) only the operator."""
    return _library_keeper() if owner is None else owner in rgroup()


def _library_keeper() -> bool:
    """Who keeps what everyone sees (the starter library, shared foods and their pictures): the operator."""
    return _OPERATOR.get()


def _seen_recipe(con, rid) -> dict:
    """A recipe this request may see, or 404 (a private recipe of another household looks missing)."""
    where, a = _rvis()
    r = one(con.execute(f"SELECT r.* FROM recipes r WHERE r.id=? AND {where}", (int(rid), *a)))
    if not r:
        raise HTTPException(404, "recipe not found")
    return r


def _own_recipe(con, rid: int) -> dict:
    """A recipe this household may change, or 409."""
    r = _seen_recipe(con, rid)
    if not r:
        raise HTTPException(404, "recipe not found")
    if not _may_change(r["household_id"]):
        raise HTTPException(409, "This recipe belongs to another household. Use Copy to make your own version."
                            if r["household_id"] else "The household that added this recipe is gone. Use Copy to make your own version.")
    return r


def _uses(con, r: dict) -> None:
    """This household uses recipe r of another one: it can still read it when that household is removed (household_delete)."""
    if r["household_id"] not in (1, hh()):  # (household 1 never is)
        con.execute("INSERT OR IGNORE INTO recipe_use(recipe_id, household_id) VALUES(?,?)", (r["id"], hh()))


def _open_people(what: str, alias: str = "p") -> tuple[str, tuple]:
    """SQL (and its arguments) for the people of this household whose `what` (diary, weight, profile) this request may
    read: the person asking, who shares it (SHARE_COLS), and who doesn't have the app (_act_for)."""
    return (f"({alias}.household_id=? AND ({alias}.id=? OR {alias}.share_{what}=1 OR {alias}.account_id IS NULL))",
            (hh(), _ME.get() or -1))


# Photos: household_id NULL = found online, shared=1 = its household shares it with everyone.
def _pvis() -> tuple[str, tuple]:
    """SQL (and its arguments) for the photos p this request may see: its household's own, a diary picture only when it is
    theirs or in a diary they may read; food pictures that are found online or shared; and what belongs to a recipe it may
    see (_rvis): its cover, its steps' pictures, and its photos that are found online or shared. A private recipe's
    pictures are as private as the recipe."""
    rv, a = _rvis("v")
    op, oa = _open_people("diary", "q")
    return ("((p.household_id=? AND (p.kind<>'meal' OR p.profile_id=? OR p.id IN (SELECT d.photo_id FROM diary d "
            f"JOIN profiles q ON q.id=d.profile_id WHERE d.photo_id IS NOT NULL AND {op}))) "
            "OR (COALESCE(p.item_key,'')<>'' AND (p.household_id IS NULL OR p.shared=1)) "
            f"OR p.id IN (SELECT v.cover_photo_id FROM recipes v WHERE v.cover_photo_id IS NOT NULL AND {rv}) "
            "OR (p.kind='step' AND p.id IN (SELECT s.photo_id FROM steps s JOIN recipes v ON v.id=s.recipe_id "
            f"WHERE s.photo_id IS NOT NULL AND {rv})) "
            "OR (COALESCE(p.item_key,'')='' AND p.kind NOT IN ('step','meal') AND (p.household_id IS NULL OR p.shared=1) "
            f"AND p.recipe_id IN (SELECT v.id FROM recipes v WHERE {rv})))", (hh(), _ME.get() or -1, *oa, *a, *a, *a))


# The same for a photo p of a recipe r the query has already checked with _rvis (takes the household).
RECIPE_PHOTO = "(p.household_id IS NULL OR p.household_id=? OR p.shared=1)"


def _seen_photo(con, pid) -> Optional[dict]:
    """A photo this request may see, or None."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    where, a = _pvis()
    return one(con.execute(f"SELECT p.* FROM photos p WHERE p.id=? AND {where}", (pid, *a)))


def _check_cover(con, data: dict, old: Optional[dict] = None) -> None:
    """A cover is seen by everyone who sees the recipe, so it must be a photo this household can see itself."""
    pid = data.get("cover_photo_id")
    if pid and pid != (old or {}).get("cover_photo_id"):
        p = _seen_photo(con, pid)
        if not p or p["kind"] == "meal":  # a diary's picture: whoever keeps the diary shares it (photo_share), nobody else
            raise HTTPException(404, "photo not found")


# ---------------------------------------------------------------- health / sync

@app.get("/health")
def health():
    with db() as con:  # signup: does the New account form need an invite code?
        return {"ok": True, "time": now(), "signup": "open" if _first_account(con) else SIGNUP}


@app.get("/api/version", dependencies=auth, summary="Change counter plus nav badge counts; clients poll this")
def version():
    soon = (date.today() + timedelta(days=2)).isoformat()
    with db() as con:
        r = con.execute("SELECT value FROM meta WHERE key='version'").fetchone()
        g = con.execute("SELECT COUNT(*) FROM grocery WHERE checked=0 AND household_id=?", (gh(),)).fetchone()[0]
        f = con.execute("SELECT COUNT(*) FROM fridge WHERE household_id=? AND (location<>'freezer' AND expires_at<=? "
                        "OR location='freezer' AND expires_at<=?)",
                        (kh(), soon, (date.today() + timedelta(days=14)).isoformat())).fetchone()[0]
        x = con.execute("SELECT COUNT(*) FROM fridge WHERE household_id=? AND expires_at<?",
                        (kh(), date.today().isoformat())).fetchone()[0]
        return {"version": int(r["value"]) if r else 0, "grocery_open": g, "fridge_alerts": f, "fridge_expired": x}


def _is_local(request: Request) -> bool:
    """Really from this PC or the home network. cloudflared connects from this PC too, but adds its own headers."""
    if any(h in request.headers for h in ("cf-connecting-ip", "cf-ray", "x-forwarded-for")):
        return False
    try:
        ip = ipaddress.ip_address(request.client.host if request.client else "")
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_loopback or ip.is_private


@app.get("/tunnel-url", summary="Current cloudflared quick-tunnel URL (no auth; only from this PC or the home network)")
def tunnel_url(request: Request):
    if not _is_local(request):
        raise HTTPException(404)
    port = os.environ.get("CLOUDFLARED_METRICS_PORT", "20243")
    try:
        import json
        import urllib.request

        with urllib.request.urlopen(f"http://localhost:{port}/quicktunnel", timeout=2) as r:
            host = json.loads(r.read()).get("hostname", "")
            return {"url": f"https://{host}" if host else None}
    except Exception:
        return {"url": None, "error": "cloudflared not running"}


# ---------------------------------------------------------------- profiles + health stats

ACTIVITY = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725, "very_active": 1.9}


TARGET_MODES = ("standard", "general", "own")
AGE_BANDS = {"18-34": 26, "35-54": 45, "55+": 65}  # the age the general profile uses for each band
# Typical US adult (20+) height and weight, CDC FastStats "Body Measurements" (NHANES Aug 2021-Aug 2023).
TYPICAL = {"male": (68.9, 199.0), "female": (63.5, 171.8)}
MEAL_SPLIT = {"Breakfast": 0.25, "Lunch": 0.30, "Dinner": 0.35, "Snack": 0.10}


def target_mode(p: dict) -> str:
    m = p.get("target_mode") or ""
    if m in TARGET_MODES:
        return m
    return "own" if p.get("height_in") and p.get("weight_lb") else "standard"


def compute_stats(p: dict) -> dict:
    """Daily targets by the person's choice (target_mode): a standard day, a general profile, or their own numbers."""
    mode = target_mode(p)
    if mode == "standard":
        # FDA Daily Values used on US food labels (a 2,000 kcal day). Needs nothing about the person.
        return {"complete": True, "mode": mode, "target_kcal": 2000, "protein_g": 50, "carbs_g": 275, "fat_g": 78,
                "added_sugar_g": 50, "direction": 0, "per_meal": {k: round(2000 * v) for k, v in MEAL_SPLIT.items()}}
    if mode == "general":
        # Sex (or neither: the two averaged) and an age band, with the typical US height and weight for that sex,
        # moderate activity, keeping weight steady. Nothing exact about the person.
        age = AGE_BANDS.get(p.get("age_band") or "", 45)
        sexes = [s for s in ("male", "female") if (p.get("sex") or "") == s] or ["male", "female"]
        each = [_own_stats({"sex": s, "height_in": TYPICAL[s][0], "weight_lb": TYPICAL[s][1], "activity": "moderate",
                            "birthdate": (date.today() - timedelta(days=round(age * 365.25 + 180))).isoformat()})
                for s in sexes]
        avg = lambda k: round(sum(e[k] for e in each) / len(each))  # noqa: E731
        target = avg("target_kcal")
        return {"complete": True, "mode": mode, "age_band": p.get("age_band") or "35-54",
                "sex": sexes[0] if len(sexes) == 1 else "", "target_kcal": target, "tdee": avg("tdee"),
                "bmr": avg("bmr"), "protein_g": avg("protein_g"), "carbs_g": avg("carbs_g"), "fat_g": avg("fat_g"),
                "added_sugar_g": avg("added_sugar_g"), "water_oz": avg("water_oz"), "direction": 0,
                "per_meal": {k: round(target * v) for k, v in MEAL_SPLIT.items()}}
    return {**_own_stats(p), "mode": mode}


def _own_stats(p: dict) -> dict:
    """Mifflin-St Jeor BMR x activity factor, adjusted for the goal rate."""
    # Added sugar limit, American Heart Association: 36 g a day for men, 25 g for women. It needs only the sex.
    sex = (p.get("sex") or "").lower()
    # Sex not given ('' = prefer not to say): halfway between the men's and women's figures.
    pick = (lambda m, f: m) if sex.startswith("m") else (lambda m, f: f) if sex.startswith("f") else (lambda m, f: (m + f) / 2)
    out: dict[str, Any] = {"complete": False, "added_sugar_g": round(pick(36, 25))}
    try:
        h_cm = float(p["height_in"]) * 2.54
        w_kg = float(p["weight_lb"]) * 0.453592
    except (TypeError, ValueError, KeyError):
        return out
    if h_cm <= 0 or w_kg <= 0:
        return out
    # Birthday is optional: without it assume age 30 (each year moves BMR by only 5 kcal).
    age_assumed = False
    try:
        bd = date.fromisoformat(p.get("birthdate") or "")
        today = date.today()
        age = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
    except ValueError:
        age, age_assumed = 30, True
    bmr = 10 * w_kg + 6.25 * h_cm - 5 * age + pick(5, -161)
    tdee = bmr * ACTIVITY.get(p.get("activity") or "light", 1.375)
    goal = p.get("goal_weight_lb")
    rate = abs(float(p.get("goal_rate_lb_week") or 0))
    direction = 0
    if goal:
        diff = float(goal) - float(p["weight_lb"])
        direction = 0 if abs(diff) < 1 else (1 if diff > 0 else -1)
    target = tdee + direction * rate * 500  # ~3500 kcal per lb
    floor = pick(1500, 1200)
    clamped = target < floor
    target = max(target, floor)
    bmi = w_kg / ((h_cm / 100) ** 2)
    weeks = None
    if direction and rate:
        weeks = round(abs(float(goal) - float(p["weight_lb"])) / rate, 1)
    # Macro split: protein ~0.8 g per lb of goal (or current) weight, fat 30%, rest carbs.
    ref_w = float(goal or p["weight_lb"])
    protein_g = round(0.8 * ref_w)
    fat_g = round(target * 0.30 / 9)
    carbs_g = max(0, round((target - protein_g * 4 - fat_g * 9) / 4))
    meal_split = MEAL_SPLIT
    out.update(
        complete=True, age=age, age_assumed=age_assumed, bmr=round(bmr), tdee=round(tdee), target_kcal=round(target),
        floor_applied=clamped, direction=direction, weeks_to_goal=weeks, bmi=round(bmi, 1),
        protein_g=protein_g, fat_g=fat_g, carbs_g=carbs_g,
        per_meal={k: round(target * v) for k, v in meal_split.items()},
        water_oz=round(float(p["weight_lb"]) * 0.5),
    )
    return out


# ---------------------------------------------------------------- people

def _me(request: Request) -> Optional[int]:
    """The person making this request: the account's."""
    return _ME.get()


def _act_for(con, request: Request, pid=None) -> int:
    """Whose diary, weights and details this request may write: the asking person's own, and those of someone in the
    household without the app (profiles.account_id NULL: nobody can sign in as them, so the others keep it for them).
    From the moment an account has claimed that person (_claim_or_add_person) only that account may. Always asked inside
    the db(True) that does the write: a claim can land between the request and its write."""
    me = _require_me(request)
    if pid in (None, "", me, str(me)):
        return me
    try:
        p = one(con.execute("SELECT id, name, account_id FROM profiles WHERE id=? AND household_id=?", (int(pid), hh())))
    except (TypeError, ValueError, OverflowError):
        p = None
    if not p:
        raise HTTPException(404, "That person isn't in your household any more.")
    if p["account_id"] is not None:
        raise HTTPException(409, f"{p['name']} has their own account, so only they can change that.")
    return p["id"]


def _require_me(request: Request, pid=None) -> int:
    """The person making this request; with pid, it must be them (for what nobody does for someone else: see _act_for)."""
    me = _me(request)
    if me is None:
        raise HTTPException(401, "Sign in again.")
    if pid is not None and int(pid) != me:
        raise HTTPException(409, "You can only change your own diary and details.")
    return me


def _public(p: dict, me: Optional[int]) -> dict:
    """A person as the device's person (me) may see them: all of it for yourself, when they share their details, or
    when they don't have the app; otherwise only the name, colour and what they share."""
    if p["id"] != me and not p.get("share_profile") and p.get("account_id") is not None:
        p = {k: v for k, v in p.items() if k not in PRIVATE_COLS}
        p["stats"] = {}
    else:
        p = dict(p)
        p["stats"] = compute_stats(p)
    if p["id"] != me:
        p = {k: v for k, v in p.items() if k not in WATER_COLS}
    # pass_hash: an empty column in databases from before accounts
    return {k: v for k, v in p.items() if k not in ("pass_hash", "account_id")} | {"has_account": bool(p.get("account_id"))}


def _visible(con, what: str) -> list[int]:
    """The people in this household whose `what` (diary, weight) this request may read (_open_people)."""
    where, a = _open_people(what)
    return [r[0] for r in con.execute(f"SELECT p.id FROM profiles p WHERE {where}", a)]


def _need_visible(con, pid: int, what: str, label: str) -> None:
    """404 for someone not in this household; 409 when they keep it to themselves. Asked in the same db_snap() as what
    is then read: somebody may be claiming that person right now."""
    p = _own(con, "profiles", pid, "person")
    if pid not in _visible(con, what):
        raise HTTPException(409, f"{p['name']} keeps their {label} private.")


@app.get("/api/profiles", dependencies=auth)
def list_profiles(request: Request):
    me = _me(request)
    with db() as con:
        ps = rows(con.execute("SELECT * FROM profiles WHERE household_id=? ORDER BY id", (hh(),)))
    return [_public(p, me) for p in ps]


# People without the app: a name in the household, added by anyone in it, whose diary, weights and details the others keep
# (_act_for). An invite with their profile_id hands all of it to an account (_claim_or_add_person); from then on it is as
# private as anybody's.
MAX_NO_APP = 20  # in one household
DETAIL_NUMBERS = {"height_in": 120, "weight_lb": 1500, "goal_weight_lb": 1500, "goal_rate_lb_week": 10}  # at most


def _person_fields(data: dict) -> dict:
    """The name and details in a profile's data, checked. An empty number is none."""
    if "name" in data:
        data["name"] = str(data["name"] or "").strip()[:60]
        if not data["name"]:
            raise HTTPException(400, "A name is needed.")
    for k, most in DETAIL_NUMBERS.items():
        if k in data and data[k] in (None, ""):
            data[k] = None
        elif k in data:
            try:
                data[k] = float(data[k])
            except (TypeError, ValueError):
                data[k] = -1.0
            if not (0 <= data[k] <= most):  # (not a number is neither)
                raise HTTPException(400, "Check the height, weight and goal: they are plain numbers.")
    if "target_mode" in data and data["target_mode"] not in ("", *TARGET_MODES):
        raise HTTPException(400, "target_mode is standard, general or own")
    if "age_band" in data and data["age_band"] not in ("", *AGE_BANDS):
        raise HTTPException(400, "age_band is 18-34, 35-54 or 55+")
    return data


def _free_name(con, name: str, but: int = 0) -> None:
    if one(con.execute("SELECT id FROM profiles WHERE household_id=? AND id<>? AND lower(trim(name))=lower(?)",
                       (hh(), but, name))):
        raise HTTPException(409, f"Someone here is already called {name}.")


def _new_person(con, hid: int, name: str, aid: Optional[int] = None) -> int:
    """A person in a household. Never the id of one who was removed: an app that still has that person open must not write
    in the diary of the next one."""
    top = con.execute("SELECT MAX(COALESCE((SELECT MAX(id) FROM profiles), 0), COALESCE((SELECT CAST(value AS INTEGER) "
                      "FROM meta WHERE key='last_gone_person'), 0)) + 1").fetchone()[0]
    # sex '' = not given (the table's default is 'female'): the general profile then averages the two
    con.execute("INSERT INTO profiles(id, name, sex, household_id, account_id) VALUES(?,?,'',?,?)", (top, name, hid, aid))
    return top


@app.post("/api/profiles", dependencies=auth,
          summary="Add a person without the app: a name; height_in, weight_lb and goal_weight_lb only if you want targets for them")
def add_person(body: dict, request: Request):
    _require_me(request)
    data = _person_fields({"name": body.get("name"), **_clean(body, PRIVATE_COLS)})
    with db(True) as con:
        _free_name(con, data["name"])
        if con.execute("SELECT COUNT(*) FROM profiles WHERE household_id=? AND account_id IS NULL",
                       (hh(),)).fetchone()[0] >= MAX_NO_APP:
            raise HTTPException(409, f"Up to {MAX_NO_APP} people without the app fit in a household.")
        pid = _new_person(con, hh(), data["name"])
        _update(con, "profiles", pid, data)
        if data.get("weight_lb"):
            con.execute("INSERT INTO weight_log(profile_id,date,weight_lb) VALUES(?,?,?)",
                        (pid, date.today().isoformat(), data["weight_lb"]))
    return {"id": pid}


@app.delete("/api/profiles/{pid}", dependencies=auth,
            summary="Remove a person without the app: their diary, weights, details, meal pictures and open invites")
def remove_person(pid: int, request: Request):
    if pid == _require_me(request):
        raise HTTPException(409, "To remove yourself, delete your account.")
    with db(True) as con:
        files, recount = _erase_person(con, _act_for(con, request, pid))
        for rid in recount:
            _recompute_cover(con, rid)
    _erased(files)
    return {"ok": True}


@app.delete("/api/profiles/{pid}/details", dependencies=auth,
            summary="Forget what is known about a person: height, weights, goal, birthday, sex. The diary stays")
def clear_details(pid: int, request: Request):
    with db(True) as con:
        pid = _act_for(con, request, pid)
        con.execute("DELETE FROM weight_log WHERE profile_id=?", (pid,))
        _update(con, "profiles", pid, {**dict.fromkeys(DETAIL_NUMBERS), "birthdate": None, "sex": "", "activity": "light",
                                       "goal_rate_lb_week": 1.0, "target_mode": "", "age_band": ""})
    return {"ok": True}


# ---------------------------------------------------------------- accounts
# An account is an email + password. It signs in (POST /api/auth/login) and gets a random token, sent as
# `Authorization: Bearer`; only its hash is stored (auth_sessions, 180 days sliding). A person (profile) belongs
# to one household and points at its account through profiles.account_id; NULL = a person without the app.
# An account with no person yet can reach only the account routes (require_account) until it starts or joins a
# household. Passwords: server/passwords.py. Forgotten password: a 6-digit code by email (server/mailer.py:
# mail.log until an SMTP service is set). Failed tries are counted in `rate_limits` (a table, so more than one
# server could share it).

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
CODE_MINUTES, CODE_TRIES, INVITE_DAYS, MAX_OPEN_INVITES = 15, 5, 7, 20
_dummy_hash: list[str] = []


def _ip(request: Request) -> str:
    """The caller's address. Behind cloudflared on this PC the socket is loopback and the real address is in
    CF-Connecting-IP; that header is believed only from loopback."""
    host = request.client.host if request.client else ""
    if host in ("127.0.0.1", "::1"):
        host = (request.headers.get("cf-connecting-ip") or "").strip()[:64] or host
    try:
        ip = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return host or "?"
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    # one connection has 2^64 IPv6 addresses to try from: they count as one
    return str(ip) if ip.version == 4 else str(ipaddress.ip_network((ip, 64), strict=False))


def _rate_check(key: str, limit: int, window: int, msg: str = "Too many tries. Wait a while and try again.") -> None:
    t = time.time()
    with db_quiet() as con:
        con.execute("DELETE FROM rate_limits WHERE at<?", (t - 86400,))
        n = con.execute("SELECT COUNT(*) FROM rate_limits WHERE key=? AND at>?", (key, t - window)).fetchone()[0]
    if n >= limit:
        raise HTTPException(429, msg)


def _rate_add(key: str) -> None:
    with db_quiet() as con:
        con.execute("INSERT INTO rate_limits(key, at) VALUES(?,?)", (key, time.time()))


def _rate_take(*limits: tuple) -> list[int]:
    """Count one try for each (key, limit, seconds, message), or refuse and count none. Counted before anything is looked at,
    in one go, so tries that come in together can't all get in on the same count. For _rate_back()."""
    t = time.time()
    with db_quiet() as con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM rate_limits WHERE at<?", (t - 86400,))
        for key, limit, window, msg in limits:
            if con.execute("SELECT COUNT(*) FROM rate_limits WHERE key=? AND at>?", (key, t - window)).fetchone()[0] >= limit:
                raise HTTPException(429, msg)
        return [con.execute("INSERT INTO rate_limits(key, at) VALUES(?,?)", (x[0], t)).lastrowid for x in limits]


def _rate_back(taken: list[int]) -> None:
    """It wasn't a wrong try: take the count back."""
    with db_quiet() as con:
        con.execute(f"DELETE FROM rate_limits WHERE rowid IN ({_in(taken)})", taken)


def _rate_hit(key: str, limit: int, window: int, msg: str = "Too many tries. Wait a while and try again.") -> None:
    """Count this try, and refuse once there have been `limit` in `window` seconds."""
    _rate_take((key, limit, window, msg))


def _rate_clear(key: str) -> None:
    with db_quiet() as con:
        con.execute("DELETE FROM rate_limits WHERE key=?", (key,))


# What one household may do of the things that fill the disk, cost money or use up a lookup everyone shares:
# (times, in so many seconds, what it is told). The owner's household has no limit.
HH_LIMITS = {
    "upload": (200, 3600, "That's a lot of photos at once. Try again in an hour."),
    "scan": (60, 86400, "That's a lot of photo scans for one day. Try again tomorrow."),
    "import": (60, 3600, "That's a lot of recipe links at once. Try again in an hour."),
    "photo-link": (200, 3600, "That's a lot of pictures at once. Try again in an hour."),
    "online": (60, 3600, "That's a lot of online searches at once. Try again in an hour."),
    "barcode": (100, 3600, "That's a lot of barcodes at once. Try again in an hour."),
}


# Google Maps (stores), for every household alike: a search costs the owner money past Google's free monthly 10,000
# (Autocomplete Requests), so all of them together stay under that. (times, seconds) for one person, then for everyone.
PLACE_LIMITS = {
    "places": (((40, 60), (150, 86400)), (300, 86400)),
    "places-link": (((10, 60), (60, 86400)), (600, 86400)),
    "stores-shared": (((60, 60),), None),
}


def _place_hit(what: str, me: int) -> None:
    """Count one of these for this person; 429 when they, or everyone together, have had too many."""
    mine, everyone = PLACE_LIMITS[what]
    msg = "That's a lot of store searches. Wait a while, or type the store's name."
    for limit, window in mine:
        _rate_check(f"{what}-me:{me}", limit, window, msg)
    if everyone:
        _rate_hit(f"{what}-all", *everyone, msg)
    _rate_add(f"{what}-me:{me}")


def _owner_household() -> bool:
    return hh() == 1 or _library_keeper()


def _hh_hit(what: str) -> None:
    """Count one of these for this household; 429 when it has had too many. Not inside db(True) (see _rate_check)."""
    if not _owner_household():
        limit, window, msg = HH_LIMITS[what]
        _rate_hit(f"{what}-hh:{hh()}", limit, window, msg)


def _photo_room(con, size: int) -> None:
    """413 when a file of this size doesn't fit in the household's photo space any more. Pictures found online for its
    recipes count too."""
    if not PHOTO_CAP or _owner_household():
        return
    used = con.execute(
        "SELECT COALESCE(SUM(bytes), 0) FROM photos WHERE household_id=?1 OR (household_id IS NULL AND ("
        "recipe_id IN (SELECT id FROM recipes WHERE household_id=?1) OR id IN "
        "(SELECT s.photo_id FROM steps s JOIN recipes r ON r.id=s.recipe_id WHERE r.household_id=?1)))", (hh(),)).fetchone()[0]
    if used + size > PHOTO_CAP:
        raise HTTPException(413, f"Your household's photo space ({PHOTO_CAP // (1024 * 1024)} MB) is full. Delete some photos first.")


def _norm_email(v) -> str:
    e = str(v or "").strip().lower()
    if len(e) > 254 or not EMAIL_RE.match(e):
        raise HTTPException(400, "That doesn't look like an email address.")
    return e


def _check_password(pw) -> str:
    pw = str(pw or "")
    if why := passwords.problem(pw):
        raise HTTPException(400, why)
    return pw


def _new_auth_session(con, aid: int, label: str = "", brief: bool = False) -> str:
    """brief: for a page that needs the sign-in for one thing (web/delete-account.html). It ends by itself after half an hour:
    _session_account only makes one last longer when it is more than an hour old."""
    token = secrets.token_urlsafe(32)
    ends = datetime.now() + (timedelta(minutes=BRIEF_MINUTES) if brief else timedelta(days=SESSION_DAYS))
    con.execute("INSERT INTO auth_sessions(token_hash, account_id, created_at, last_used, expires_at, label) "
                "VALUES(?,?,?,?,?,?)",
                (_token_hash(token), aid, now(), now(), ends.isoformat(timespec="seconds"), label[:80]))
    return token


def _label(request: Request, body: dict) -> str:
    return str((body or {}).get("label") or request.headers.get("user-agent") or "")[:80]


def _current_token_hash(request: Request) -> str:
    h = request.headers.get("authorization") or ""
    return _token_hash(h[7:].strip()) if h[:7].lower() == "bearer " else ""


def _make_code(con, aid: int, purpose: str) -> str:
    code = f"{secrets.randbelow(10 ** 6):06d}"
    con.execute("DELETE FROM auth_codes WHERE account_id=? AND purpose=?", (aid, purpose))
    con.execute("INSERT INTO auth_codes(account_id, purpose, code_hash, expires_at) VALUES(?,?,?,?)",
                (aid, purpose, _token_hash(f"{aid}:{purpose}:{code}"),
                 (datetime.now() + timedelta(minutes=CODE_MINUTES)).isoformat(timespec="seconds")))
    return code


def _use_code(con, aid: int, purpose: str, code) -> bool:
    """True once for the right, unexpired code; a wrong one counts a try, and CODE_TRIES wrong ones kill it."""
    r = one(con.execute("SELECT id, code_hash, expires_at, tries FROM auth_codes WHERE account_id=? AND purpose=?",
                        (aid, purpose)))
    if not r or r["expires_at"] <= now():
        return False
    if r["tries"] >= CODE_TRIES:
        con.execute("DELETE FROM auth_codes WHERE id=?", (r["id"],))
        return False
    if not secrets.compare_digest(r["code_hash"], _token_hash(f"{aid}:{purpose}:{str(code or '').strip()}")):
        con.execute("UPDATE auth_codes SET tries=tries+1 WHERE id=?", (r["id"],))
        return False
    con.execute("DELETE FROM auth_codes WHERE id=?", (r["id"],))
    return True


def _mail_code(email: str, purpose: str, code: str) -> None:
    what = "reset your password" if purpose == "reset" else "confirm your email address"
    mailer.send(email, "Your Meal Prep code", f"Use this code to {what}: {code}\n\nIt works for {CODE_MINUTES} "
                f"minutes. If you didn't ask for it, ignore this message.", DATA_DIR)


def _account_json(con, aid: int) -> dict:
    a = one(con.execute("SELECT id, email, email_verified_at, scan_allowed FROM accounts WHERE id=?", (aid,)))
    p = one(con.execute("SELECT p.id, p.name, p.household_id, h.name AS household_name FROM profiles p "
                        "JOIN households h ON h.id=p.household_id WHERE p.account_id=?", (aid,)))
    return {"account": {"id": a["id"], "email": a["email"], "email_verified": bool(a["email_verified_at"]),
                        "scan_allowed": bool(a["scan_allowed"]),
                        "operator": a["email"] in OPERATOR_EMAILS and bool(a["email_verified_at"])},
            "profile": {"id": p["id"], "name": p["name"]} if p else None,
            "household": {"id": p["household_id"], "name": p["household_name"]} if p else None}


def _signed_in(con, aid: int, request: Request, body: dict) -> dict:
    return {"token": _new_auth_session(con, aid, _label(request, body), body.get("brief") is True), **_account_json(con, aid)}


BAD_INVITE = "That invite doesn't work. Ask for a new one."
EMAIL_TAKEN = "That email already has an account. Sign in, or reset the password."


def _open_invite(con, code: str, aid: int = 0) -> Optional[dict]:
    """The invite this code opens, while it can be used: not used up, not expired, and not the one another account
    signed up with (aid = the account asking)."""
    return one(con.execute("SELECT * FROM invites WHERE code_hash=? AND used_at IS NULL AND expires_at>? "
                           "AND (account_id IS NULL OR account_id=?)", (_token_hash(code), now(), aid)))


def _first_account(con) -> bool:
    """A new server, where nobody can invite anybody yet."""
    return not con.execute("SELECT 1 FROM accounts LIMIT 1").fetchone()


def _signup_invite(request: Request, email: str, code: str) -> Optional[int]:
    """The invite a new account signs up with, or None when it needs none: SIGNUP=open, or the operator's on a new server
    (someone else who takes that address first can't confirm it, so gets nothing: see household_create). A bad, used or
    expired code gets the same answer as in POST /api/invites/join."""
    if not code:
        with db() as con:
            first = _first_account(con)
        if SIGNUP == "open" or first and email in OPERATOR_EMAILS:
            return None
        raise HTTPException(400, "This server is new: its first account is the owner's, with an email that is in OPERATOR_EMAILS "
                                 "in the PC's .env." if first else
                                 "A new account needs an invite code. Ask someone who uses Meal Prep to invite you.")
    ik = f"join-fail:{_ip(request)}"
    _rate_check(ik, 20, 3600, "Too many wrong invite codes. Try again in an hour.")
    with db() as con:
        inv = _open_invite(con, code)
        # the same person again after an answer that got lost: their account is there already
        again = not inv and con.execute("SELECT 1 FROM invites i JOIN accounts a ON a.id=i.account_id "
                                        "WHERE i.code_hash=? AND a.email=?", (_token_hash(code), email)).fetchone()
    if again:
        raise HTTPException(409, EMAIL_TAKEN)
    if not inv:
        _rate_add(ik)
        raise HTTPException(404, BAD_INVITE)
    return inv["id"]


def _invites_done(con, aid: int) -> None:
    """The account has its household: the code it signed up with is used up, whichever household that was."""
    con.execute("UPDATE invites SET used_at=? WHERE account_id=? AND used_at IS NULL", (now(), aid))


@app.post("/api/auth/signup", dependencies=anyone, summary="Create an account (email + password, and an invite `code`: see _signup_invite); signs this device in")
def auth_signup(request: Request, body: dict):
    """The invite becomes this account's (invites.account_id), so one code makes one account. It is used up when they
    join its household or start their own; if they stop before that, they sign in again and go on (7 more days)."""
    email = _norm_email(body.get("email"))
    pw = _check_password(body.get("password"))
    inv = _signup_invite(request, email, str(body.get("code") or "").strip())
    _rate_hit(f"signup-ip:{_ip(request)}", 10, 3600, "Too many sign-ups from here. Try again in an hour.")
    _rate_hit(f"signup-email:{email}", 5, 3600)
    ph = passwords.make(pw)  # slow: before taking the write lock
    code = None
    with db_quiet() as con:
        try:
            aid = con.execute("INSERT INTO accounts(email, pass_hash, created_at, last_login) VALUES(?,?,?,?)",
                              (email, ph, now(), now())).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(409, EMAIL_TAKEN)
        if inv is not None and con.execute(
                "UPDATE invites SET account_id=?, expires_at=? WHERE id=? AND account_id IS NULL AND used_at IS NULL",
                (aid, (datetime.now() + timedelta(days=INVITE_DAYS)).isoformat(timespec="seconds"), inv)).rowcount != 1:
            raise HTTPException(404, BAD_INVITE)  # someone else just took it (nothing is saved)
        out = _signed_in(con, aid, request, body)
        if REQUIRE_EMAIL_VERIFY:
            code = _make_code(con, aid, "verify")
    if code:
        _mail_code(email, "verify", code)
    return out


@app.post("/api/auth/login", dependencies=anyone, summary="Sign in with email + password")
def auth_login(request: Request, body: dict):
    email = str(body.get("email") or "").strip().lower()[:254]
    pw = str(body.get("password") or "")[:256]
    ek, ik = f"login-email:{email}", f"login-ip:{_ip(request)}"
    taken = _rate_take((ek, 5, 600, "Too many wrong passwords. Wait 10 minutes."),
                       (ik, 30, 600, "Too many wrong passwords from here. Wait 10 minutes."))
    with db() as con:
        a = one(con.execute("SELECT id, pass_hash FROM accounts WHERE email=?", (email,)))
    if a:
        ok = passwords.fits(pw, a["pass_hash"])
    else:  # same work for an unknown email, so timing doesn't say which emails exist
        if not _dummy_hash:
            _dummy_hash.append(passwords.make("not a real password"))
        passwords.fits(pw, _dummy_hash[0])
        ok = False
    if not ok:
        raise HTTPException(401, "That email and password don't match.")
    _rate_back(taken)
    _rate_clear(ek)
    newh = passwords.make(pw) if passwords.stale(a["pass_hash"]) else None
    with db_quiet() as con:
        if newh:
            con.execute("UPDATE accounts SET pass_hash=? WHERE id=?", (newh, a["id"]))
        con.execute("UPDATE accounts SET last_login=? WHERE id=?", (now(), a["id"]))
        return _signed_in(con, a["id"], request, body)


@app.post("/api/auth/logout", dependencies=auth_account, summary="Sign this device out")
def auth_logout(request: Request):
    with db_quiet() as con:
        con.execute("DELETE FROM auth_sessions WHERE token_hash=?", (_current_token_hash(request),))
    return {"ok": True}


def _need_account() -> int:
    aid = _ACCT.get()
    if aid is None:
        raise HTTPException(401, "Sign in with your account.")
    return aid


@app.get("/api/auth/me", dependencies=auth_account, summary="The signed-in account, its person and household")
def auth_me():
    aid = _need_account()
    with db() as con:
        return _account_json(con, aid)


@app.post("/api/auth/forgot", dependencies=anyone, summary="Email a 6-digit code to reset the password (same answer for any address)")
def auth_forgot(request: Request, body: dict):
    email = _norm_email(body.get("email"))
    _rate_hit(f"forgot-ip:{_ip(request)}", 10, 3600)
    _rate_hit(f"forgot-email:{email}", 3, 3600)
    code = None
    with db_quiet() as con:
        a = one(con.execute("SELECT id FROM accounts WHERE email=?", (email,)))
        if a:
            code = _make_code(con, a["id"], "reset")
    if code:
        _mail_code(email, "reset", code)
    return {"ok": True}


@app.post("/api/auth/reset", dependencies=anyone, summary="Set a new password with the emailed code; signs out every other device")
def auth_reset(request: Request, body: dict):
    email = _norm_email(body.get("email"))
    pw = _check_password(body.get("password"))
    _rate_hit(f"reset-email:{email}", 10, 3600)
    _rate_hit(f"reset-ip:{_ip(request)}", 30, 3600)
    ph = passwords.make(pw)
    with db_quiet() as con:
        a = one(con.execute("SELECT id FROM accounts WHERE email=?", (email,)))
        ok = bool(a) and _use_code(con, a["id"], "reset", body.get("code"))
        if not ok:
            out = None
        else:  # the code proves the mailbox is theirs
            con.execute("UPDATE accounts SET pass_hash=?, email_verified_at=COALESCE(email_verified_at, ?) WHERE id=?",
                        (ph, now(), a["id"]))
            con.execute("DELETE FROM auth_sessions WHERE account_id=?", (a["id"],))
            out = _signed_in(con, a["id"], request, body)
    if out is None:
        raise HTTPException(400, "That code didn't work. Ask for a new one.")
    return out


@app.post("/api/auth/password", dependencies=auth_account, summary="Change the password (other devices are signed out)")
def auth_password(request: Request, body: dict):
    aid = _need_account()
    new = _check_password(body.get("new"))
    _rate_hit(f"pw-account:{aid}", 10, 3600)
    with db() as con:
        a = one(con.execute("SELECT pass_hash FROM accounts WHERE id=?", (aid,)))
    if not passwords.fits(str(body.get("old") or "")[:256], a["pass_hash"]):
        raise HTTPException(401, "Your current password is wrong.")
    ph = passwords.make(new)
    with db_quiet() as con:
        con.execute("UPDATE accounts SET pass_hash=? WHERE id=?", (ph, aid))
        con.execute("DELETE FROM auth_sessions WHERE account_id=? AND token_hash<>?", (aid, _current_token_hash(request)))
    return {"ok": True}


@app.post("/api/auth/email", dependencies=auth_account, summary="Change the email address (needs the password)")
def auth_email(body: dict):
    aid = _need_account()
    email = _norm_email(body.get("email"))
    _rate_hit(f"email-account:{aid}", 10, 3600)
    with db() as con:
        a = one(con.execute("SELECT pass_hash FROM accounts WHERE id=?", (aid,)))
    if not passwords.fits(str(body.get("password") or "")[:256], a["pass_hash"]):
        raise HTTPException(401, "Your password is wrong.")
    code = None
    with db_quiet() as con:
        try:
            con.execute("UPDATE accounts SET email=?, email_verified_at=NULL WHERE id=?", (email, aid))
            con.execute("DELETE FROM auth_codes WHERE account_id=?", (aid,))  # sent to the old address: they prove nothing about this one
        except sqlite3.IntegrityError:
            raise HTTPException(409, "That email already has an account.")
        if REQUIRE_EMAIL_VERIFY:
            code = _make_code(con, aid, "verify")
    if code:
        _mail_code(email, "verify", code)
    return {"ok": True}


@app.post("/api/auth/verify/send", dependencies=auth_account, summary="Email a code to confirm the address")
def auth_verify_send():
    aid = _need_account()
    _rate_hit(f"verify-send:{aid}", 5, 3600)
    with db_quiet() as con:
        a = one(con.execute("SELECT email, email_verified_at FROM accounts WHERE id=?", (aid,)))
        code = None if a["email_verified_at"] else _make_code(con, aid, "verify")
    if code:
        _mail_code(a["email"], "verify", code)
    return {"ok": True}


@app.post("/api/auth/verify", dependencies=auth_account, summary="Confirm the address with the emailed code")
def auth_verify(body: dict):
    aid = _need_account()
    _rate_hit(f"verify-try:{aid}", 20, 3600)
    with db_quiet() as con:
        ok = _use_code(con, aid, "verify", body.get("code"))
        if ok:
            con.execute("UPDATE accounts SET email_verified_at=? WHERE id=?", (now(), aid))
    if not ok:
        raise HTTPException(400, "That code didn't work. Ask for a new one.")
    return {"ok": True}


@app.get("/api/auth/sessions", dependencies=auth_account, summary="Devices signed in to this account")
def auth_sessions(request: Request):
    aid = _need_account()
    cur = _current_token_hash(request)
    with db() as con:
        rs = rows(con.execute("SELECT token_hash, label, created_at, last_used FROM auth_sessions WHERE account_id=? "
                              "AND expires_at>? ORDER BY last_used DESC", (aid, now())))
    return [{"id": r["token_hash"][:16], "label": r["label"], "created_at": r["created_at"],
             "last_used": r["last_used"], "current": r["token_hash"] == cur} for r in rs]


@app.delete("/api/auth/sessions/{sid}", dependencies=auth_account, summary="Sign one device out")
def auth_session_end(sid: str):
    aid = _need_account()
    if not re.fullmatch(r"[0-9a-f]{16}", sid):
        raise HTTPException(404, "device not found")
    with db_quiet() as con:
        n = con.execute("DELETE FROM auth_sessions WHERE account_id=? AND substr(token_hash,1,16)=?", (aid, sid)).rowcount
    if not n:
        raise HTTPException(404, "device not found")
    return {"ok": True}


@app.post("/api/auth/logout-all", dependencies=auth_account, summary="Sign out every device (keep_current: not this one)")
def auth_logout_all(request: Request, body: dict):
    aid = _need_account()
    keep = _current_token_hash(request) if body.get("keep_current") else ""
    with db_quiet() as con:
        con.execute("DELETE FROM auth_sessions WHERE account_id=? AND token_hash<>?", (aid, keep))
    return {"ok": True}


# ---- households and invites

def _claim_or_add_person(con, aid: int, hid: int, name: str, claim: Optional[int], new: bool = False, inv: int = 0) -> int:
    """The account's person: `claim`, someone already in the household without the app, or a new one. new = they said they
    aren't the person without the app whose name looks like theirs. inv = the invite that brought them."""
    if claim:
        # From here on what was kept for them is theirs alone: nothing is shared until they share it themselves, the
        # pictures in their diary aren't whoever took them's any more, and no other invite opens their profile.
        cur = con.execute("UPDATE profiles SET account_id=?, share_diary=0, share_weight=0, share_profile=0 "
                          "WHERE id=? AND household_id=? AND account_id IS NULL", (aid, claim, hid))
        if cur.rowcount != 1:
            raise HTTPException(409, "That person has already been claimed.")
        con.execute("UPDATE photos SET profile_id=?1 WHERE kind='meal' AND id IN (SELECT photo_id FROM diary WHERE profile_id=?1) "
                    "AND id NOT IN (SELECT photo_id FROM diary WHERE profile_id<>?1 AND photo_id IS NOT NULL)", (claim,))
        con.execute("DELETE FROM invites WHERE profile_id=? AND used_at IS NULL AND id<>?", (claim, inv))
        return claim
    first = lambda s: (s.split() or [""])[0].lower()  # noqa: E731
    for p in rows(con.execute("SELECT name, account_id FROM profiles WHERE household_id=? ORDER BY id", (hid,))):
        same = p["name"].strip().lower() == name.lower()
        if p["account_id"] is None and (same or not new and first(p["name"]) == first(name)):
            who = (f"{p['name']} is already in this household, without the app. If that's you, ask for the invite made for "
                   f"{p['name']}: it brings the diary kept for you.")
            # 412: go on by saying you're someone else (new); 409: only with another name
            raise HTTPException(409, f"{who} If not, add a last initial.") if same else HTTPException(412, who)
        if same:
            raise HTTPException(409, f"There's already a {name} in this household. Add a last initial.")
    return _new_person(con, hid, name, aid)


def _default_household(name: str) -> str:
    return f"{name[:48]}'s household"


def _person_name(body: dict) -> str:
    name = str(body.get("name") or "").strip()[:60]
    if not name:
        raise HTTPException(400, "Your name is needed.")
    return name


@app.post("/api/household", dependencies=auth_account, summary="Start a household (you are its first person). The operator's first one is household 1")
def household_create(request: Request, body: dict):
    aid = _need_account()
    name = _person_name(body)
    _rate_hit(f"hh-start-ip:{_ip(request)}", 5, 86400, "Too many households started from here today.")
    with db(True) as con:
        if one(con.execute("SELECT id FROM profiles WHERE account_id=?", (aid,))):
            raise HTTPException(409, "You're already in a household.")
        email = con.execute("SELECT email FROM accounts WHERE id=?", (aid,)).fetchone()["email"]
        hname = str(body.get("household_name") or "").strip()[:60] or _default_household(name)
        claim = None
        if email in OPERATOR_EMAILS and not con.execute(
                "SELECT 1 FROM profiles WHERE household_id=1 AND account_id IS NOT NULL").fetchone():
            # Household 1 is the owner's and nobody can sign in to it: a new server, or people from before accounts.
            if not _OPERATOR.get():
                raise HTTPException(412, "verify_email")
            hid = 1
            con.execute("UPDATE households SET name=?1 WHERE id=1 AND (name='Home' OR ?2)", (hname, bool(body.get("household_name"))))
            claim = con.execute("SELECT id FROM profiles WHERE household_id=1 AND lower(trim(name))=lower(?)", (name,)).fetchone()
        else:
            hid = _new_household(con, hname)
        _claim_or_add_person(con, aid, hid, name, claim and claim["id"], True)
        _invites_done(con, aid)
        return _account_json(con, aid)


@app.put("/api/household", dependencies=auth, summary="Rename your household")
def household_rename_mine(request: Request, body: dict):
    _require_me(request)
    name = str(body.get("name") or "").strip()[:60]
    if not name:
        raise HTTPException(400, "name required")
    with db(True) as con:
        con.execute("UPDATE households SET name=? WHERE id=?", (name, hh()))
    return {"ok": True}


@app.post("/api/household/invites", dependencies=auth,
          summary="Make a single-use invite code (7 days); with profile_id it lets a person without the app claim that profile")
def invite_make(request: Request, body: dict):
    me = _require_me(request)
    pid = body.get("profile_id")
    with db(True) as con:
        if pid is not None:
            if not one(con.execute("SELECT id FROM profiles WHERE id=? AND household_id=? AND account_id IS NULL",
                                   (pid, hh()))):
                raise HTTPException(404, "That person isn't here, or already has an account.")
        if con.execute("SELECT COUNT(*) FROM invites WHERE household_id=? AND used_at IS NULL AND expires_at>?",
                       (hh(), now())).fetchone()[0] >= MAX_OPEN_INVITES:
            raise HTTPException(429, "Too many open invites. Cancel some first.")
        return _new_invite(con, hh(), me, pid)


def _new_invite(con, hid: int, made_by: Optional[int], pid: Optional[int] = None) -> dict:
    code = secrets.token_urlsafe(16)
    exp = (datetime.now() + timedelta(days=INVITE_DAYS)).isoformat(timespec="seconds")
    iid = con.execute("INSERT INTO invites(household_id, code_hash, made_by, profile_id, expires_at, created_at) "
                      "VALUES(?,?,?,?,?,?)", (hid, _token_hash(code), made_by, pid, exp, now())).lastrowid
    return {"id": iid, "code": code, "expires_at": exp, "profile_id": pid}


@app.get("/api/household/invites", dependencies=auth, summary="Open invites of your household (never the codes)")
def invite_list():
    with db() as con:
        return rows(con.execute(
            "SELECT i.id, i.profile_id, p.name AS person, i.expires_at, i.created_at FROM invites i "
            "LEFT JOIN profiles p ON p.id=i.profile_id WHERE i.household_id=? AND i.used_at IS NULL AND i.expires_at>? "
            "ORDER BY i.id DESC", (hh(), now())))


@app.delete("/api/household/invites/{iid}", dependencies=auth, summary="Cancel an invite")
def invite_cancel(iid: int):
    with db(True) as con:
        n = con.execute("DELETE FROM invites WHERE id=? AND household_id=?", (iid, hh())).rowcount
    if not n:
        raise HTTPException(404, "invite not found")
    return {"ok": True}


@app.post("/api/invites/look", dependencies=auth_account,
          summary="What an invite code opens, before joining: the household's name, and the person it was made for")
def invite_look(request: Request, body: dict):
    aid = _need_account()
    ik = f"join-fail:{_ip(request)}"
    _rate_check(ik, 20, 3600, "Too many wrong invite codes. Try again in an hour.")
    with db() as con:
        inv = _open_invite(con, str(body.get("code") or "").strip(), aid)
        got = inv and one(con.execute("SELECT h.name AS household, p.name AS person FROM households h LEFT JOIN profiles p "
                                      "ON p.id=? WHERE h.id=?", (inv["profile_id"], inv["household_id"])))
    if not got:
        _rate_add(ik)
        raise HTTPException(404, BAD_INVITE)
    return got


@app.post("/api/invites/join", dependencies=auth_account,
          summary="Join a household with an invite code. A name is needed unless the invite names a person; new=true: not the "
                  "person without the app with that first name")
def invite_join(request: Request, body: dict):
    aid = _need_account()
    ik = f"join-fail:{_ip(request)}"
    _rate_check(ik, 20, 3600, "Too many wrong invite codes. Try again in an hour.")
    code = str(body.get("code") or "").strip()
    with db() as con:  # a wrong guess changes nothing (no version bump for everyone's app)
        known = _open_invite(con, code, aid)
    if not known:
        _rate_add(ik)
        raise HTTPException(404, BAD_INVITE)
    with db(True) as con:
        inv = _open_invite(con, code, aid)
        if not inv:
            raise HTTPException(409, "That invite was just used.")
        if one(con.execute("SELECT id FROM profiles WHERE account_id=?", (aid,))):
            raise HTTPException(409, "You're already in a household.")
        name = "" if inv["profile_id"] else _person_name(body)
        _claim_or_add_person(con, aid, inv["household_id"], name, inv["profile_id"], bool(body.get("new")), inv["id"])
        if con.execute("UPDATE invites SET used_at=? WHERE id=? AND used_at IS NULL", (now(), inv["id"])).rowcount != 1:
            raise HTTPException(409, "That invite was just used.")
        _invites_done(con, aid)
        return _account_json(con, aid)


# ---- deleting an account
# Someone deletes their own account in the app, confirmed with the password. Their person goes with it: diary, weights,
# usual changes, votes, meal photos, and their name on what they added. The household's shared things stay while someone
# else in it can still sign in; when nobody can, the household goes as well, with its people without the app, its recipes
# and its photos, and (unlike the owner's household_delete) nothing is handed to household 1. Rows of other households
# that pointed at any of it stay and lose only the pointer.
# Rows are found by column name in the schema (_tables_with), so a new table with a person, account or household column
# is covered by itself; tools/delete_check.py checks that, and complains about columns it doesn't know.
# Everything here takes plain ids. kh() / gh() / rh() would mean household 1 for a household that shares its lists.

def _tables_with(con, col: str) -> list[str]:
    names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return [t for t in names if col in {r["name"] for r in con.execute(f"PRAGMA table_info({t})")}]


def _ids(con, sql: str, args=()) -> list:
    return [r[0] for r in con.execute(sql, args)]


IN_LIST = "IN (SELECT value FROM json_each(?))"  # a list of any length as one argument: json.dumps(ids)


def _leaving(con, aid: int) -> dict:
    """What deleting this account takes with it. The app shows it first; the delete works it out again itself."""
    a = one(con.execute("SELECT email FROM accounts WHERE id=?", (aid,)))
    p = one(con.execute("SELECT id, name, household_id FROM profiles WHERE account_id=?", (aid,)))
    out: dict = {"blocked": "", "erases_household": False, "household": None, "person": None, "stays_for": [],
                 "without_app": [], "shared_lists": [], "counts": {}, "backup_days": BACKUP_DAYS}
    if p:
        pid, hid = p["id"], p["household_id"]
        h = one(con.execute("SELECT * FROM households WHERE id=?", (hid,)))
        others = rows(con.execute("SELECT id, name, account_id FROM profiles WHERE household_id=? AND id<>? ORDER BY id",
                                  (hid, pid)))
        stays = [o["name"] for o in others if o["account_id"]]
        n = {"diary": con.execute("SELECT COUNT(*) FROM diary WHERE profile_id=?", (pid,)).fetchone()[0],
             "weights": con.execute("SELECT COUNT(*) FROM weight_log WHERE profile_id=?", (pid,)).fetchone()[0]}
        if not stays:
            n["recipes"] = con.execute("SELECT COUNT(*) FROM recipes WHERE household_id=?", (hid,)).fetchone()[0]
            n["photos"] = con.execute("SELECT COUNT(*) FROM photos WHERE household_id=?", (hid,)).fetchone()[0]
        out.update(person={"id": pid, "name": p["name"]}, household={"id": hid, "name": h["name"]}, stays_for=stays,
                   erases_household=not stays, without_app=[] if stays else [o["name"] for o in others], counts=n,
                   # kitchen / grocery rows on the owner's lists are the owner's household's (_set_sharing): they stay there
                   shared_lists=[k for k in ("kitchen", "grocery") if hid != 1 and h[f"share_{k}"]])
        if hid == 1 and not stays:
            out["blocked"] = ("Nobody else in your household can sign in yet, and this server's own household can't be "
                              "emptied. Someone else in it needs an account first.")
    if a["email"] in OPERATOR_EMAILS:  # confirmed or not. An operator is also who keeps the library (_library_keeper)
        out["blocked"] = "This account runs this Meal Prep server, so it can't be deleted."
    return out


def _erase_photos(con, ids: list) -> tuple[list[str], set]:
    """Delete these photos and every pointer at them, in any household (their votes go by the foreign key).
    Returns the files to remove and the recipes whose votes changed."""
    a = (json.dumps(ids),)
    found = rows(con.execute(f"SELECT filename, recipe_id FROM photos WHERE id {IN_LIST}", a))
    con.execute(f"UPDATE recipes SET cover_photo_id=NULL WHERE cover_photo_id {IN_LIST}", a)
    con.execute(f"UPDATE steps SET photo_id=NULL WHERE photo_id {IN_LIST}", a)
    con.execute(f"UPDATE diary SET photo_id=NULL WHERE photo_id {IN_LIST}", a)
    con.execute(f"DELETE FROM photos WHERE id {IN_LIST}", a)
    return [p["filename"] for p in found], {p["recipe_id"] for p in found}


def _erase_person(con, pid: int) -> tuple[list[str], set]:
    """One person and everything that is theirs, in whichever household it is. Returns the files to remove and the
    recipes whose cover votes have to be counted again."""
    recount = set(_ids(con, "SELECT DISTINCT p.recipe_id FROM photo_votes v JOIN photos p ON p.id=v.photo_id "
                            "WHERE v.profile_id=?", (pid,)))
    # What they shared with everyone stops being shared, and comes off the covers of starter library recipes and of
    # other households' copies. On their own household's recipes it can stay the cover.
    con.execute("UPDATE recipes SET cover_photo_id=NULL WHERE EXISTS (SELECT 1 FROM photos p WHERE "
                "p.id=recipes.cover_photo_id AND p.profile_id=? AND (recipes.library=1 OR recipes.household_id IS NOT p.household_id))",
                (pid,))
    shared = rows(con.execute("SELECT id, recipe_id, item_key FROM photos WHERE profile_id=? AND shared=1", (pid,)))
    a = (json.dumps([p["id"] for p in shared]),)
    con.execute(f"DELETE FROM photo_votes WHERE photo_id {IN_LIST}", a)
    con.execute(f"UPDATE photos SET shared=0 WHERE id {IN_LIST}", a)
    recount |= {p["recipe_id"] for p in shared}
    # Their private pictures: meal photos they took or only their diary shows, and photos they added that belong to no
    # recipe, step or food. A picture of a recipe or a food is the household's, and stays without their name.
    files, more = _erase_photos(con, _ids(
        con, "SELECT id FROM photos WHERE (kind='meal' AND (profile_id=?1 OR (id IN (SELECT photo_id FROM diary WHERE "
             "profile_id=?1) AND id NOT IN (SELECT photo_id FROM diary WHERE profile_id<>?1 AND photo_id IS NOT NULL)))) "
             "OR (kind<>'meal' AND profile_id=?1 AND recipe_id IS NULL AND COALESCE(item_key,'')='' "
             "AND id NOT IN (SELECT cover_photo_id FROM recipes WHERE cover_photo_id IS NOT NULL) "
             "AND id NOT IN (SELECT photo_id FROM steps WHERE photo_id IS NOT NULL))", (pid,)))
    con.execute("UPDATE photos SET profile_id=NULL WHERE profile_id=?", (pid,))
    # Invites they made that nobody has used are cancelled; the others only lose who made them.
    con.execute("DELETE FROM invites WHERE made_by=? AND used_at IS NULL AND account_id IS NULL", (pid,))
    con.execute("UPDATE invites SET made_by=NULL WHERE made_by=?", (pid,))
    for t in _tables_with(con, "profile_id"):
        if t != "photos":
            con.execute(f"DELETE FROM {t} WHERE profile_id=?", (pid,))
    con.execute("DELETE FROM profiles WHERE id=?", (pid,))
    con.execute("UPDATE meta SET value=MAX(CAST(value AS INTEGER), ?) WHERE key='last_gone_person'", (pid,))  # see _new_person
    return files, recount | more


RECIPE_USERS = ("(SELECT recipe_id, household_id FROM recipe_use UNION SELECT recipe_id, household_id FROM plan WHERE recipe_id "
                "IS NOT NULL UNION SELECT recipe_id, household_id FROM plan_repeat)")


def _online_of(con, recipes: str) -> list:
    """The photos found online for these recipes (json ids), which are deleted next: the ones to delete with them. One that
    another recipe (a copy) also has as its cover stays, with that recipe."""
    online = json.dumps(_ids(con, f"SELECT id FROM photos WHERE household_id IS NULL AND recipe_id {IN_LIST}", (recipes,)))
    con.execute(f"DELETE FROM photo_votes WHERE photo_id {IN_LIST}", (online,))
    con.execute("UPDATE photos SET recipe_id=(SELECT MIN(r.id) FROM recipes r WHERE r.cover_photo_id=photos.id "
                f"AND r.id NOT {IN_LIST}) WHERE id {IN_LIST}", (recipes, online))
    return _ids(con, f"SELECT id FROM photos WHERE id {IN_LIST} AND recipe_id IS NULL", (online,))


def _keep_used_recipes(con, hid: int) -> list:
    """Recipes of a household that is being removed which another household has planned or copied: they stay, belong to nobody
    (household_id NULL), and those households can still read them (recipe_use, _rvis). Returns their ids."""
    kept = _ids(con, f"SELECT id FROM recipes WHERE household_id=?1 AND id IN "
                     f"(SELECT recipe_id FROM {RECIPE_USERS} WHERE household_id<>?1)", (hid,))
    a = json.dumps(kept)
    con.execute(f"INSERT OR IGNORE INTO recipe_use(recipe_id, household_id) SELECT recipe_id, household_id FROM {RECIPE_USERS} "
                f"WHERE household_id<>? AND recipe_id {IN_LIST}", (hid, a))
    con.execute(f"UPDATE recipes SET household_id=NULL, library=0 WHERE id {IN_LIST}", (a,))
    # A household that only logged one can't open it any more: its diary keeps the name, as with the ones that go.
    con.execute("UPDATE diary SET text=CASE WHEN COALESCE(text,'')='' THEN (SELECT r.title FROM recipes r WHERE "
                f"r.id=diary.recipe_id) ELSE text END, recipe_id=NULL WHERE recipe_id {IN_LIST} AND NOT EXISTS "
                "(SELECT 1 FROM recipe_use u JOIN profiles p ON p.household_id=u.household_id "
                "WHERE u.recipe_id=diary.recipe_id AND p.id=diary.profile_id)", (a,))
    return kept


def _erase_household(con, hid: int) -> tuple[list[str], set]:
    """A household and all that is its: people, kitchen, lists, plan, notes, foods, recipes and photos."""
    if hid == 1:
        raise RuntimeError("household 1 is never erased")
    h = one(con.execute("SELECT share_grocery FROM households WHERE id=?", (hid,)))
    if h["share_grocery"]:  # its planned meals are off: what they put on the owner's list comes off it (as delete_plan)
        was = _SCOPE.set(_scope_for(hid))  # for _unshop: the grocery list its meals went on
        for i in _ids(con, "SELECT id FROM plan WHERE household_id=? AND made_at IS NULL", (hid,)):
            _unshop(con, i)
        _SCOPE.reset(was)
    people = "(SELECT id FROM profiles WHERE household_id=?)"
    # Its recipes, and those of households removed before that only this one still used.
    mine = json.dumps(_ids(con, "SELECT id FROM recipes WHERE household_id=?1 OR (household_id IS NULL AND library=0 AND id NOT IN "
                                f"(SELECT recipe_id FROM {RECIPE_USERS} WHERE household_id<>?1))", (hid,)))
    # Other households' rows about its recipes stay as plain text. repeat_id too, or _repeats_due would wait for these for ever.
    con.execute("UPDATE plan SET note=(SELECT r.title FROM recipes r WHERE r.id=plan.recipe_id) || "
                "CASE WHEN COALESCE(note,'')='' THEN '' ELSE ': ' || note END, recipe_id=NULL, repeat_id=NULL "
                f"WHERE household_id IS NOT ? AND recipe_id {IN_LIST}", (hid, mine))
    con.execute("UPDATE diary SET text=(SELECT r.title FROM recipes r WHERE r.id=diary.recipe_id) "
                f"WHERE COALESCE(text,'')='' AND profile_id NOT IN {people} AND recipe_id {IN_LIST}", (hid, mine))
    # Food that came out of its kitchen can't go back there (someone who moved to another household since).
    con.execute("UPDATE diary SET fridge_id=NULL, fridge_qty='', fridge_row='' WHERE fridge_id IS NOT NULL "
                f"AND profile_id NOT IN {people} AND (fridge_id IN (SELECT id FROM fridge WHERE household_id=?) "
                "OR CASE WHEN json_valid(fridge_row) THEN json_extract(fridge_row, '$.household_id') END=?)", (hid, hid, hid))
    con.execute("UPDATE foods SET copy_of=NULL WHERE household_id IS NOT ?1 AND copy_of IN "
                "(SELECT id FROM foods WHERE household_id=?1)", (hid,))
    # Pictures other households put on its recipes go back to their own photos (as remove_recipe_photo).
    theirs = (json.dumps(_ids(con, f"SELECT id FROM photos WHERE household_id<>? AND recipe_id {IN_LIST}", (hid, mine))),)
    con.execute(f"UPDATE photos SET recipe_id=NULL, shared=0 WHERE id {IN_LIST}", theirs)
    con.execute(f"DELETE FROM photo_votes WHERE photo_id {IN_LIST}", theirs)
    con.execute(f"UPDATE recipes SET cover_photo_id=NULL WHERE cover_photo_id {IN_LIST} AND household_id IS NOT "
                "(SELECT p.household_id FROM photos p WHERE p.id=recipes.cover_photo_id)", theirs)
    files, recount = [], set()
    for pid in _ids(con, "SELECT id FROM profiles WHERE household_id=?", (hid,)):
        f, r = _erase_person(con, pid)
        files, recount = files + f, recount | r
    # Its own photos, and those found online for its recipes and their steps, unless another recipe shows them too.
    steps = "SELECT photo_id FROM steps WHERE photo_id IS NOT NULL AND recipe_id"
    f, r = _erase_photos(con, [
        *_ids(con, "SELECT id FROM photos WHERE household_id=?", (hid,)), *_online_of(con, mine),
        *_ids(con, f"SELECT id FROM photos WHERE household_id IS NULL AND kind='step' AND id IN ({steps} {IN_LIST}) "
                   f"AND id NOT IN ({steps} NOT {IN_LIST})", (mine, mine))])
    con.execute(f"DELETE FROM recipes WHERE id {IN_LIST}", (mine,))
    for t in _tables_with(con, "household_id"):
        con.execute(f"DELETE FROM {t} WHERE household_id=?", (hid,))
    con.execute("DELETE FROM households WHERE id=?", (hid,))
    return files + f, recount | r


def _erased(files: list[str]) -> None:
    """After the commit: the photo files, and nothing of it left readable in the write-ahead log."""
    _unlink_photos(files)
    try:
        con = connect()
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.close()
    except sqlite3.Error:
        pass


def _remove_household(hid: int) -> int:
    """The owner removes a household (Settings, or again after an older backup was put back, docs/setup.md): all of it goes,
    except recipes other households use. Its people's accounts stay: they can join or start another. Returns how many recipes stay."""
    with db(True) as con:
        _other_household(con, hid)
        people = [str(i) for i in _ids(con, "SELECT id FROM profiles WHERE household_id=?", (hid,))]
        if one(con.execute("SELECT a.id FROM accounts a JOIN profiles p ON p.account_id=a.id WHERE p.household_id=? AND "
                           f"a.email {IN_LIST}", (hid, json.dumps(sorted(OPERATOR_EMAILS))))):
            raise HTTPException(409, "The account that runs this Meal Prep server is in that household, so it can't be removed.")
        kept = _keep_used_recipes(con, hid)
        files, recount = _erase_household(con, hid)  # with its own pictures of the kept ones
        for rid in recount | set(kept):
            _recompute_cover(con, rid)
        for (k,) in con.execute("SELECT DISTINCT key FROM rate_limits").fetchall():
            kind, _, who = k.partition(":")
            if kind.endswith("-hh") and who == str(hid) or kind.endswith("-me") and who in people:
                con.execute("DELETE FROM rate_limits WHERE key=?", (k,))
    _erased(files)
    print(f"[{now()}] household {hid} removed: people {', '.join(people) or '-'}, recipes kept for others {len(kept)}", flush=True)
    for rid in kept:  # worked out without the foods that were only its own
        try:
            save_estimate(rid)
        except Exception as e:  # only the number in the lists: opening the recipe works it out too
            print(f"estimate for recipe {rid}: {e}", flush=True)
    return len(kept)


@app.get("/api/auth/delete", dependencies=auth_account, summary="What deleting your account would take with it")
def auth_delete_preview():
    aid = _need_account()
    with db() as con:
        return _leaving(con, aid)


@app.post("/api/auth/delete", dependencies=auth_account,
          summary="Delete your account and your data for good (needs the password; erase_household as the preview says)")
def auth_delete(request: Request, body: dict):
    aid = _need_account()
    _rate_hit(f"pw-account:{aid}", 10, 3600)  # one count with the password change: both guess the password
    with db() as con:
        a = one(con.execute("SELECT pass_hash FROM accounts WHERE id=?", (aid,)))
    if not a or not passwords.fits(str(body.get("password") or "")[:256], a["pass_hash"]):
        raise HTTPException(401, "Your password is wrong.")
    erased = _delete_account(aid, a["pass_hash"], bool(body.get("erase_household")), request.headers.get("X-Scan-Token"))
    return {"ok": True, "household_erased": erased}


def _delete_account(aid: int, pass_hash: Optional[str] = None, erase_household: Optional[bool] = None,
                    scan: Optional[str] = None) -> bool:
    """Delete an account and its data; True when its household went with it. pass_hash and erase_household are what the
    person confirmed. Without them it is the owner, deleting it again after an older backup was put back (docs/setup.md)."""
    files: list[str] = []
    with db(True) as con:
        a = one(con.execute("SELECT email, pass_hash FROM accounts WHERE id=?", (aid,)))
        if not a:
            raise HTTPException(404, "no such account")
        if pass_hash is not None and a["pass_hash"] != pass_hash:
            raise HTTPException(401, "Your password is wrong.")  # changed on another device a moment ago
        w = _leaving(con, aid)
        if w["blocked"]:
            raise HTTPException(409, w["blocked"])
        if erase_household is not None and w["erases_household"] != erase_household:  # someone joined or left since the app showed it
            raise HTTPException(409, "Your household changed just now. Look again at what will be deleted.")
        pid, hid = (w["person"] or {}).get("id"), (w["household"] or {}).get("id")
        if pid:
            files, recount = _erase_household(con, hid) if w["erases_household"] else _erase_person(con, pid)
            for rid in recount:
                _recompute_cover(con, rid)
            if not w["erases_household"] and w["household"]["name"] == _default_household(w["person"]["name"]):
                con.execute("UPDATE households SET name=? WHERE id=?", (_default_household(w["stays_for"][0]), hid))
        if scan:  # this device's scanning permission
            con.execute("DELETE FROM scan_devices WHERE token_hash=?", (_token_hash(scan),))
        for t in _tables_with(con, "account_id"):
            con.execute(f"DELETE FROM {t} WHERE account_id=?", (aid,))
        con.execute("DELETE FROM accounts WHERE id=?", (aid,))
        for (k,) in con.execute("SELECT DISTINCT key FROM rate_limits").fetchall():
            kind, _, who = k.partition(":")
            if (kind in ("pw-account", "email-account", "verify-send", "verify-try") and who == str(aid)
                    or kind.endswith("-email") and who == a["email"] or pid and kind.endswith("-me") and who == str(pid)
                    or w["erases_household"] and kind.endswith("-hh") and who == str(hid)):
                con.execute("DELETE FROM rate_limits WHERE key=?", (k,))
    mailer.forget(a["email"], DATA_DIR)
    _erased(files)
    # Numbers only: whoever puts back an older backup finds here which accounts to delete again (docs/setup.md).
    print(f"[{now()}] account {aid} deleted: person {pid or '-'}, household {hid or '-'}"
          f"{' erased' if w['erases_household'] else ''}", flush=True)
    return w["erases_household"]


# ---- operator (an account in OPERATOR_EMAILS with a verified email, plus ADMIN_PIN; sees no household's data)

@app.post("/api/operator/accounts/scan", dependencies=auth_account,
          summary="Operator (with ADMIN_PIN): allow or stop photo scanning for an account")
def operator_scan(body: dict):
    _owner(body)
    email = _norm_email(body.get("email"))
    with db_quiet() as con:
        n = con.execute("UPDATE accounts SET scan_allowed=? WHERE email=?", (int(bool(body.get("allowed", True))), email)).rowcount
    if not n:
        raise HTTPException(404, "no account with that email")
    return {"ok": True}


@app.post("/api/operator/accounts/reset-code", dependencies=auth_account,
          summary="Operator (with ADMIN_PIN): a one-time password reset code for an account, to pass on by hand")
def operator_reset_code(body: dict):
    _owner(body)
    email = _norm_email(body.get("email"))
    with db_quiet() as con:
        a = one(con.execute("SELECT id FROM accounts WHERE email=?", (email,)))
        if not a:
            raise HTTPException(404, "no account with that email")
        code = _make_code(con, a["id"], "reset")
    return {"code": code, "minutes": CODE_MINUTES}



@app.put("/api/profiles/{pid}", dependencies=auth)
def update_profile(pid: int, body: dict, request: Request):
    """Your own, or the name and details of someone without the app."""
    data = _water_fields(_person_fields(_clean(body, PROFILE_COLS if pid == _require_me(request) else NO_APP_COLS)))
    for c in SHARE_COLS:
        if c in data:
            data[c] = 1 if data[c] else 0
    with db(True) as con:
        _act_for(con, request, pid)
        old = _own(con, "profiles", pid, "person")
        if "name" in data:
            _free_name(con, data["name"], pid)
        _update(con, "profiles", pid, data)
        if old and data.get("weight_lb") and float(data["weight_lb"]) != (old["weight_lb"] or 0):
            con.execute("INSERT INTO weight_log(profile_id,date,weight_lb) VALUES(?,?,?)",
                        (pid, date.today().isoformat(), float(data["weight_lb"])))
    return {"ok": True}


def _meal_photo_mine(con, p: dict) -> bool:
    """May this request change diary picture p? One in a diary is that person's, whoever took it: only when every diary
    that shows it is one this request may write (_act_for). One in no diary yet is whoever's who took it."""
    who = rows(con.execute("SELECT q.id, q.household_id, q.account_id FROM diary d JOIN profiles q ON q.id=d.profile_id "
                           "WHERE d.photo_id=?", (p["id"],)))
    if not who:
        return p["profile_id"] is not None and p["profile_id"] == _ME.get()
    return all(q["household_id"] == hh() and (q["id"] == _ME.get() or q["account_id"] is None) for q in who)


def _diary_photos(con, sql: str, args: tuple) -> list[str]:
    """Delete the meal photos of the diary rows the query picks (call before deleting the rows)."""
    out = []
    for r in rows(con.execute(f"SELECT id, filename FROM photos WHERE kind='meal' AND id IN ({sql})", args)):
        con.execute("DELETE FROM photos WHERE id=?", (r["id"],))
        out.append(r["filename"])
    return out


@app.get("/api/profiles/{pid}/weights", dependencies=auth)
def weights(pid: int, request: Request):
    with db_snap() as con:
        _need_visible(con, pid, "weight", "weight log")
        return rows(con.execute("SELECT * FROM weight_log WHERE profile_id=? ORDER BY date", (pid,)))


@app.post("/api/profiles/{pid}/weights", dependencies=auth)
def add_weight(pid: int, body: dict, request: Request):
    d = _iso_day(body.get("date"))
    w = _person_fields({"weight_lb": body.get("weight_lb")})["weight_lb"]
    if not w:
        raise HTTPException(400, "How much?")
    with db(True) as con:
        _act_for(con, request, pid)
        con.execute("INSERT INTO weight_log(profile_id,date,weight_lb) VALUES(?,?,?)", (pid, d, w))
        con.execute("UPDATE profiles SET weight_lb=? WHERE id=?", (w, pid))
    return {"ok": True}


# ---------------------------------------------------------------- water
# Off until a person turns it on (profiles.water_on). Only they can see any of it, also when they share their diary and
# details: a goal by weight would give their weight away.

WATER_GOAL_OZ = 64  # when there is no goal of their own and no weight to work one out from
WATER_GOALS = (8, 300)
WATER_MAX_OZ = 200  # in one go


def _ounces(v, low: float, high: float, msg: str) -> float:
    try:
        n = float(v) if not isinstance(v, bool) else 0.0
    except (TypeError, ValueError):
        n = 0.0
    if not low <= n <= high:  # (not a number is neither)
        raise HTTPException(400, msg)
    return round(n, 1)


def _water_fields(data: dict) -> dict:
    """The water settings in a profile's data, checked. No goal (null or '') = by weight."""
    if "water_on" in data:
        data["water_on"] = 1 if data["water_on"] else 0
    if "water_goal_oz" in data:
        g = data["water_goal_oz"]
        data["water_goal_oz"] = None if g in (None, "") else _ounces(
            g, *WATER_GOALS, f"Pick a daily goal from {WATER_GOALS[0]} to {WATER_GOALS[1]} oz.")
    return data


def _water_day(con, pid: int, day: str) -> dict:
    p = _own(con, "profiles", pid, "person")
    oz = con.execute("SELECT COALESCE(SUM(oz), 0) FROM water_log WHERE profile_id=? AND date=?", (pid, day)).fetchone()[0]
    return {"on": bool(p["water_on"]), "oz": round(oz, 1), "goal_oz": p["water_goal_oz"] or compute_stats(p).get("water_oz") or WATER_GOAL_OZ}


def _iso_day(v) -> str:
    try:
        return date.fromisoformat(str(v)[:10]).isoformat() if v else date.today().isoformat()
    except ValueError:
        raise HTTPException(400, "bad date")


def _my_water(request: Request, pid) -> int:
    """The signed-in person; asking for anyone else's water is refused."""
    me = _require_me(request)
    if pid not in (None, "", me, str(me)):
        raise HTTPException(409, "Only they can see their water.")
    return me


@app.get("/api/water", dependencies=auth, summary="Your own water on a day: on (turned on?), oz so far, goal_oz")
def water_day(request: Request, profile_id: Optional[int] = None, date: str = ""):
    me = _my_water(request, profile_id)
    with db() as con:
        return _water_day(con, me, _iso_day(date))


@app.post("/api/water", dependencies=auth, summary="Drank some: {profile_id, date, oz}; returns its id (for Undo) and the day's total")
def water_add(body: dict, request: Request):
    me, day = _my_water(request, body.get("profile_id")), _iso_day(body.get("date"))
    oz = _ounces(body.get("oz"), 0.1, WATER_MAX_OZ, f"Pick an amount up to {WATER_MAX_OZ} oz.")
    with db(True) as con:
        wid = _insert(con, "water_log", {"profile_id": me, "date": day, "oz": oz, "created_at": now()})
        d = _water_day(con, me, day)
    return {"id": wid, "oz": d["oz"], "goal_oz": d["goal_oz"]}


@app.delete("/api/water/{wid}", dependencies=auth, summary="Undo: take one of your own water entries back")
def water_delete(wid: int, request: Request):
    me = _require_me(request)
    with db(True) as con:
        w = one(con.execute("SELECT date FROM water_log WHERE id=? AND profile_id=?", (min(wid, 2 ** 63 - 1), me)))
        if not w:
            raise HTTPException(404, "that water isn't there")
        con.execute("DELETE FROM water_log WHERE id=?", (wid,))
        d = _water_day(con, me, w["date"])
    return {"ok": True, "oz": d["oz"], "goal_oz": d["goal_oz"]}


# ---------------------------------------------------------------- recipes

RECIPE_COLS = {"title", "category", "servings", "serving_size", "kcal_per_serving", "protein_g", "carbs_g", "fat_g",
               "sugar_g", "added_sugar_g",
               "prep_min", "cook_min", "description", "notes", "source", "tags", "favorite", "meal_prep", "good_for",
               "cover_photo_id", "video_url", "reheat"}


STEP_PHASES = {"", "prep", "cook", "finish"}


def _describe(row: dict, body: dict) -> None:
    """A recipe's or food's description, in one line of at most recipe_import.MAX_DESCRIPTION characters. Left alone
    when the body doesn't send one."""
    if "description" in body:
        row["description"] = recipe_import.short_text(body["description"])


def _video_link(v) -> str:
    v = str(v or "").strip()
    return v if re.match(r"^https?://", v, re.I) and len(v) < 2000 else ""


def _sweep_step_media(con) -> list[str]:
    """Step pictures/clips no step uses any more (step removed or picture replaced). A day's grace,
    since a new recipe's pictures are uploaded before it is saved. Returns files to delete."""
    old = rows(con.execute(
        "SELECT id, filename FROM photos WHERE kind='step' AND created_at < ? "
        "AND id NOT IN (SELECT photo_id FROM steps WHERE photo_id IS NOT NULL)",
        ((datetime.now() - timedelta(days=1)).isoformat(timespec="seconds"),)))
    for o in old:
        con.execute("DELETE FROM photos WHERE id=?", (o["id"],))
    return [o["filename"] for o in old]


def _unlink_photos(names: list[str]) -> None:
    """Remove photo files whose rows are gone (after the commit). One that is being read right now can't go on Windows:
    gone_files still has it, so it is tried again shortly, and at the next start."""
    busy = 0
    for n in names:
        try:
            (PHOTO_DIR / Path(n).name).unlink(missing_ok=True)
        except OSError:
            busy += 1
    if busy:
        print(f"{busy} photo file(s) in use, removed later", flush=True)
        t = threading.Timer(60, _sweep_gone_files)
        t.daemon = True
        t.start()


def _sweep_gone_files() -> None:
    with db() as con:
        names = [r[0] for r in con.execute("SELECT filename FROM gone_files WHERE filename NOT IN (SELECT filename FROM photos)")]
    for n in names:
        try:
            (PHOTO_DIR / Path(n).name).unlink(missing_ok=True)
        except OSError:
            pass


_sweep_gone_files()
mailer.prune(DATA_DIR)


MADE_DAYS = 2  # how long a Made it can be taken back, and is known by its key (made_it)


def _old_made(con) -> None:
    con.execute("DELETE FROM made WHERE created_at<?", ((datetime.now() - timedelta(days=MADE_DAYS)).isoformat(timespec="seconds"),))


def _sweep_unlinked() -> None:
    """Storage is for pictures of something: delete those no recipe, food, step or diary entry uses, a day after they
    were added. Not the owner's household's (1), and not ones found online."""
    with db(True) as con:
        ids = [r[0] for r in con.execute(
            "SELECT id FROM photos WHERE household_id<>1 AND created_at < ? AND COALESCE(item_key,'')='' "
            "AND NOT EXISTS (SELECT 1 FROM recipes r WHERE r.id=photos.recipe_id OR r.cover_photo_id=photos.id) "
            "AND NOT EXISTS (SELECT 1 FROM steps s WHERE s.photo_id=photos.id) "
            "AND NOT EXISTS (SELECT 1 FROM diary d WHERE d.photo_id=photos.id)",
            ((datetime.now() - timedelta(days=1)).isoformat(timespec="seconds"),))]
        files = _erase_photos(con, ids)[0] if ids else []
    _unlink_photos(files)


def _daily_tidy() -> None:
    while True:
        try:
            _sweep_unlinked()
            with db_quiet() as con:
                _old_made(con)
                con.execute("DELETE FROM auth_sessions WHERE expires_at<?", (now(),))
                con.execute("DELETE FROM rate_limits WHERE at<?", (time.time() - 86400,))  # emails and IP addresses: also when nobody signs in
        except Exception as e:  # tried again tomorrow
            print(f"photo tidy failed: {e}", flush=True)
        time.sleep(86400)


threading.Thread(target=_daily_tidy, daemon=True).start()


@contextmanager
def _new_file(name: str):
    """Around saving the row of a photo file just written: without the row (its recipe or account was deleted
    meanwhile) the file goes too."""
    try:
        yield
    except BaseException:
        _unlink_photos([name])
        raise


def _recipe_children(con, rid: int, body: dict) -> None:
    if "ingredients" in body:
        con.execute("DELETE FROM ingredients WHERE recipe_id=?", (rid,))
        for i, ing in enumerate(body["ingredients"] or []):
            if not (ing.get("item") or "").strip():
                continue
            qty, unit, extra = units.norm_ing(ing.get("qty"), ing.get("unit"))  # words that aren't a unit -> prep
            con.execute(
                "INSERT INTO ingredients(recipe_id,pos,section,qty,unit,item,prep,is_alt,variety,eaten) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (rid, i, ing.get("section", ""), qty, unit,
                 ing["item"].strip(), units.note_with(ing.get("prep", ""), extra), 1 if ing.get("is_alt") else 0,
                 (ing.get("variety") or "").strip(), str(ing.get("eaten") or "").strip()),
            )
    if "steps" in body:
        # a step shows its picture to everyone who sees the recipe: only pictures this household sees itself
        # (asked before the old steps go, which is what makes the recipe's own ones visible)
        ids = {str((s if isinstance(s, dict) else {}).get("photo_id") or "") for s in body["steps"] or []}
        ok = {p["id"] for p in (_seen_photo(con, i) for i in ids) if p and p["kind"] == "step"}
        con.execute("DELETE FROM steps WHERE recipe_id=?", (rid,))
        for i, s in enumerate(body["steps"] or []):
            d = s if isinstance(s, dict) else {"text": s}
            text, phase = d.get("text"), d.get("phase") or ""
            if phase not in STEP_PHASES:
                phase = ""
            try:
                pid = int(d.get("photo_id") or 0) or None
            except (TypeError, ValueError):
                pid = None
            pid = pid if pid in ok else None
            if text and text.strip():
                con.execute("INSERT INTO steps(recipe_id,pos,text,phase,photo_id,video_url) VALUES(?,?,?,?,?,?)",
                            (rid, i, text.strip(), phase, pid, _video_link(d.get("video_url"))))


def _full_recipe(con, rid: int) -> dict:
    if _HH.get() is not None:  # a request: only a recipe it may see (background estimates read any)
        r = _seen_recipe(con, rid)
    else:
        r = one(con.execute("SELECT * FROM recipes WHERE id=?", (rid,)))
    if not r:
        raise HTTPException(404, "recipe not found")
    r["ingredients"] = _with_item_photos(con, rows(con.execute(
        "SELECT * FROM ingredients WHERE recipe_id=? ORDER BY pos", (rid,))), "item")
    r["steps"] = rows(con.execute(  # media_type: image/... or video/... for the step's own picture or clip
        "SELECT s.*, p.content_type AS media_type FROM steps s LEFT JOIN photos p ON p.id=s.photo_id "
        "WHERE s.recipe_id=? ORDER BY s.pos", (rid,)))
    if _HH.get() is not None:  # a request (background estimates only need the ingredients)
        pv, pa = _pvis()
        r["photos"] = rows(con.execute(f"SELECT * FROM photos p WHERE recipe_id=? AND {pv} ORDER BY id", (rid, *pa)))
        r["mine"] = _may_change(r["household_id"])
        r["favorite"] = int(bool(con.execute("SELECT 1 FROM recipe_fav WHERE household_id=? AND recipe_id=?",
                                             (rh(), rid)).fetchone()))
    return r


def _favs(con) -> set[int]:
    return {r[0] for r in con.execute("SELECT recipe_id FROM recipe_fav WHERE household_id=?", (rh(),))}


def _set_fav(con, rid: int, on) -> None:
    if on:
        con.execute("INSERT OR IGNORE INTO recipe_fav(household_id, recipe_id) VALUES(?,?)", (rh(), rid))
    else:
        con.execute("DELETE FROM recipe_fav WHERE household_id=? AND recipe_id=?", (rh(), rid))


@app.get("/api/recipes", dependencies=auth)
def list_recipes(q: str = "", category: str = ""):
    sql = ("SELECT r.*, (SELECT COUNT(*) FROM ingredients i WHERE i.recipe_id=r.id) AS n_ing, "
           f"(SELECT id FROM photos p WHERE p.recipe_id=r.id AND {RECIPE_PHOTO} ORDER BY p.id LIMIT 1) AS first_photo_id "
           "FROM recipes r WHERE " + _rvis()[0])
    args: list = [hh(), *_rvis()[1]]
    if category:
        sql += " AND r.category=?"
        args.append(category)
    if q:
        sql += (" AND (r.title LIKE ? OR r.tags LIKE ? OR EXISTS (SELECT 1 FROM ingredients i "
                "WHERE i.recipe_id=r.id AND i.item LIKE ?))")
        args += [f"%{q}%"] * 3
    sql += " ORDER BY r.title COLLATE NOCASE"
    with db() as con:
        out, favs = rows(con.execute(sql, args)), _favs(con)
    for r in out:
        r["favorite"], r["mine"] = int(r["id"] in favs), _may_change(r["household_id"])
        with_estimate(r)
    out.sort(key=lambda r: -r["favorite"])  # stable: favourites first, then by title
    return out


@app.get("/api/recipes/{rid}", dependencies=auth)
def get_recipe(rid: int, request: Request):
    me = _me(request)
    with db() as con:
        r = _full_recipe(con, rid)
        _with_votes(con, r["photos"], me)
    r["can_library"] = _library_keeper()  # the app shows the starter library switch
    r["calc"] = estimate_nutrition(r)
    if any(r.get(c) != r["calc"].get(k) for k, c in EST_COLS.items()):
        save_estimate(rid, r["calc"])
    r["choices"] = _row_choices(r)
    return r


@app.post("/api/recipes", dependencies=auth)
def create_recipe(body: dict):
    data = _clean(body, RECIPE_COLS - {"favorite"})
    _describe(data, body)
    if "serving_size" in data:  # '1 cup', '1 bowl': the app's units only
        data["serving_size"] = units.norm_text(data["serving_size"])[0]
    data["created_at"] = data["updated_at"] = now()
    data["category"] = data.get("category") or "Mains"
    if "good_for" in data:
        data["good_for"] = _good_for(data["good_for"])
    with db(True) as con:
        _check_cover(con, data)
        rid = _insert(con, "recipes", data)
        _recipe_children(con, rid, body)
        if body.get("favorite"):
            _set_fav(con, rid, True)
    save_estimate(rid)
    return {"id": rid}


@app.put("/api/recipes/{rid}", dependencies=auth)
def update_recipe(rid: int, body: dict, request: Request):
    """Anyone can favourite a recipe (per household); only its own household can change it."""
    data = _clean(body, RECIPE_COLS - {"favorite"})
    _describe(data, body)
    if "good_for" in data:
        data["good_for"] = _good_for(data["good_for"])
    if "serving_size" in data:  # '1 cup', '1 bowl': the app's units only
        data["serving_size"] = units.norm_text(data["serving_size"])[0]
    me = _me(request) if data.get("cover_photo_id") else None
    with db(True) as con:
        if "favorite" in body:
            _seen_recipe(con, rid)
            _set_fav(con, rid, body["favorite"])
        if "library" in body:  # the starter library: only the owner (operator / owner's household) puts recipes in it
            if not _library_keeper():
                raise HTTPException(409, "Only the owner can change the starter library.")
            _own_recipe(con, rid)
            con.execute("UPDATE recipes SET library=? WHERE id=?", (1 if body["library"] else 0, rid))
        if data or "ingredients" in body or "steps" in body:
            _check_cover(con, data, _own_recipe(con, rid))
            data["updated_at"] = now()
            _update(con, "recipes", rid, data)
            _recipe_children(con, rid, body)
        cover = data.get("cover_photo_id")
        if cover:
            _cover_picked(con, rid, int(cover), me)
            cover = one(con.execute("SELECT cover_photo_id FROM recipes WHERE id=?", (rid,)))["cover_photo_id"]
        gone = _sweep_step_media(con) if "steps" in body else []
    _unlink_photos(gone)
    if "ingredients" in body or "servings" in data:
        save_estimate(rid)
    return {"ok": True, "cover_photo_id": cover} if "cover_photo_id" in data else {"ok": True}


@app.post("/api/recipes/{rid}/copy", dependencies=auth, summary="Make this household's own editable copy of a recipe")
def copy_recipe(rid: int):
    with db(True) as con:
        r = _full_recipe(con, rid)
        data = {k: r.get(k) for k in RECIPE_COLS - {"favorite"}}
        if not r["mine"]:
            data["title"] = f"{r['title']} (my version)"
        data["created_at"] = data["updated_at"] = now()
        new = _insert(con, "recipes", data)
        _uses(con, r)
        _recipe_children(con, new, {"ingredients": r["ingredients"], "steps": r["steps"]})
        for k in EST_COLS.values():
            con.execute(f"UPDATE recipes SET {k}=? WHERE id=?", (r.get(k), new))
    return {"id": new}


@app.delete("/api/recipes/{rid}", dependencies=auth)
def delete_recipe(rid: int):
    with db(True) as con:
        r = _own_recipe(con, rid)
        if one(con.execute("SELECT 1 AS n FROM plan WHERE recipe_id=?1 AND household_id<>?2 UNION "
                           "SELECT 1 FROM plan_repeat WHERE recipe_id=?1 AND household_id<>?2", (rid, hh()))):
            raise HTTPException(409, "Another household has this recipe in their meal plan, so it can't be deleted.")
        files: list[str] = []
        if r["household_id"] is None:  # its household is gone: nobody's gallery would show its found-online photos
            files, _ = _erase_photos(con, _online_of(con, json.dumps([rid])))
        else:  # they stay, in that household's own gallery
            con.execute("UPDATE photos SET household_id=? WHERE recipe_id=? AND household_id IS NULL", (r["household_id"], rid))
        con.execute("DELETE FROM recipes WHERE id=?", (rid,))
        gone = _sweep_step_media(con)
    _unlink_photos(files + gone)
    return {"ok": True}


@app.get("/api/categories", dependencies=auth)
def categories():
    with db() as con:
        where, a = _rvis()
        return rows(con.execute(f"SELECT category, COUNT(*) AS n FROM recipes r WHERE {where} GROUP BY category "
                                "ORDER BY category", a))


# ---------------------------------------------------------------- grocery

AISLES = [
    # Checked in order; '_' joins a phrase so 'black_pepper' wins before Produce's 'pepper'.
    ("Household", "paper_towel towels toilet_paper tissue napkin foil plastic_wrap parchment trash_bag zip sandwich_bag "
                  "detergent dish_soap soap sponge bleach cleaner shampoo conditioner toothpaste deodorant batteries "
                  "light_bulb dryer_sheet cat_food dog_food pet_food cat_litter"),
    ("Pantry & Spices", "black_pepper ground_pepper peppercorn cayenne paprika chili_powder garlic_powder onion_powder "
                        "ground_ginger dried_ginger ground_cinnamon maple_syrup sweet_corn canned_corn pretzel "
                        "cereal granola pancake flapjack cracker freeze-dried freeze_dried"),
    ("Produce", "apple banana berry berries lemon lime orange pear grape kiwi mango pineapple melon cantaloupe "
                "spinach kale lettuce romaine cabbage celery carrot cucumber tomato pepper jalapeno onion garlic "
                "ginger parsley cilantro chives basil herb potato avocado broccoli zucchini squash beet mushroom "
                "clementine grapefruit pomegranate turmeric scallion strawberr blueberr raspberr asparagus"),
    ("Meat & Seafood", "chicken beef pork veal turkey salmon fish shrimp bacon sausage ground steak tuna"),
    ("Dairy & Eggs", "milk cheese butter yogurt cream egg mozzarella parmesan romano cheddar sour cream hummus"),
    ("Bakery & Bread", "bread bagel bun tortilla pita roll crumbs panko"),
    ("Baking", "flour sugar yeast baking powder baking soda vanilla cinnamon cocoa chocolate chip corn syrup "
               "brown_sugar condensed evaporated pecan walnut almond corn_syrup"),
    ("Pantry & Spices", "salt pepper paprika chipotle oregano spice seasoning oil vinegar mustard soy sauce honey "
                        "maple syrup marinara sauce rice pasta noodle oat oatmeal bean lentil broth stock "
                        "peanut butter marmalade jam chia flax hemp seed nut"),
    ("Frozen", "frozen ice"),
    ("Drinks", "juice coffee tea water soda"),
]


EXACT_AISLE = {"pepper": "Pantry & Spices", "salt": "Pantry & Spices", "salt and pepper": "Pantry & Spices",
               "orange juice": "Drinks", "apple juice": "Drinks", "orange marmalade": "Pantry & Spices"}


def guess_aisle(name: str) -> str:
    n = name.lower().strip()
    if n in EXACT_AISLE:
        return EXACT_AISLE[n]
    for aisle, words in AISLES:
        if any(w.replace("_", " ") in n for w in words.split()):
            return aisle
    return "Other"


# Every spelling of a unit -> the one the app stores (server/units.py has the list).
UNIT_ALIASES = {**units.ALIAS, "": "", "tsp.": "tsp", "tbsp.": "tbsp", "oz.": "oz", "lb.": "lb", "lbs.": "lb"}
_NUM = re.compile(r"^\s*(\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)\s*(.*)$")


def _num(t: str) -> float:
    t = t.strip()
    if " " in t:
        w, f = t.split(None, 1)
        return float(w) + _num(f)
    if "/" in t:
        a, b = t.split("/")
        return min(float(a), 1e12) / (float(b) or 1)  # ('1/0 cup' can be typed, and so can 400 digits)
    return min(float(t), 1e12)


def _fmt(x: float) -> str:
    whole = int(x)
    frac = x - whole
    best = min(((abs(frac - v), s) for v, s in ((0, ""), (.125, "1/8"), (.25, "1/4"), (1 / 3, "1/3"), (.375, "3/8"),
                (.5, "1/2"), (.625, "5/8"), (2 / 3, "2/3"), (.75, "3/4"), (.875, "7/8"), (1, "+1"))))[1]
    if best == "+1":
        whole, best = whole + 1, ""
    return " ".join(p for p in (str(whole) if whole else "", best) if p) or "0"


_PACKS = re.compile(r"^\s*(\d+)\s*×\s*(.+?)\s*$")  # '2 × 15 oz can': two of the same package


def merge_qty(old: str, new: str) -> str:
    """'1/8 teaspoon' + '1/2 tsp' -> '5/8 tsp'; '1 × 2 lb bag' + '1 × 2 lb bag' -> '2 × 2 lb bag'.
    Terms with different units stay as 'a + b'."""
    terms = [t for t in (old or "").split(" + ") if t]
    if not new:
        return " + ".join(terms)
    pm = _PACKS.match(new)
    for i, t in enumerate(terms if pm else []):
        tm = _PACKS.match(t)
        if tm and tm.group(2).lower() == pm.group(2).lower():
            terms[i] = f"{int(tm.group(1)) + int(pm.group(1))} × {tm.group(2)}"
            return " + ".join(terms)
    m = _NUM.match(new)
    if m and m.group(2).lower() in UNIT_ALIASES:
        unit = UNIT_ALIASES[m.group(2).lower()]
        for i, t in enumerate(terms):
            mt = _NUM.match(t)
            if mt and UNIT_ALIASES.get(mt.group(2).lower(), None) == unit:
                total = _fmt(_num(mt.group(1)) + _num(m.group(1)))
                terms[i] = units.join(total, units.unit_for(unit, total) if unit in units.UNITS else mt.group(2))
                return " + ".join(terms)
    terms.append(new)
    return " + ".join(terms)


def unmerge_qty(total: str, part: str) -> tuple[str, bool]:
    """Take back what merge_qty added: '5/8 tsp' - '1/2 teaspoon' -> ('1/8 tsp', True).
    False = 'part' isn't in there (then the quantity is returned unchanged)."""
    terms = [t.strip() for t in (total or "").split(" + ") if t.strip()]
    part = (part or "").strip()
    if not part:
        return " + ".join(terms), False
    pm = _PACKS.match(part)
    for i, t in enumerate(terms if pm else []):
        tm = _PACKS.match(t)
        if tm and tm.group(2).lower() == pm.group(2).lower():
            left = int(tm.group(1)) - int(pm.group(1))
            if left > 0:
                terms[i] = f"{left} × {tm.group(2)}"
            else:
                del terms[i]
            return " + ".join(terms), True
    m = _NUM.match(part)
    unit = UNIT_ALIASES.get(m.group(2).lower()) if m else None
    if unit is not None:
        for i, t in enumerate(terms):
            mt = _NUM.match(t)
            if mt and UNIT_ALIASES.get(mt.group(2).lower(), None) == unit:
                left = _num(mt.group(1)) - _num(m.group(1))
                if left > 0.06:
                    q = _fmt(left)
                    terms[i] = units.join(q, units.unit_for(unit, q) if unit in units.UNITS else mt.group(2))
                else:
                    del terms[i]
                return " + ".join(terms), True
    for i, t in enumerate(terms):
        if t.lower() == part.lower():
            del terms[i]
            return " + ".join(terms), True
    return " + ".join(terms), False


@app.get("/api/grocery", dependencies=auth)
def grocery_list():
    with db() as con:
        rv, ra = _rvis()  # (a recipe that went private since: the row stays, without its title)
        out = _with_item_photos(con, rows(con.execute(
            f"SELECT g.*, r.title AS recipe_title FROM grocery g LEFT JOIN recipes r ON r.id=g.recipe_id AND {rv} "
            "WHERE g.household_id=? ORDER BY g.checked, g.aisle, g.name COLLATE NOCASE", (*ra, gh()))))
    return out


def _count_note(note: str, words: str) -> str:
    """The note with a count package's size ('10 count') as it is now, in place of the old one."""
    note = re.sub(r"(,\s*)?\b\d+ count\b(,\s*)?", lambda m: ", " if m.group(1) and m.group(2) else "", note or "").strip(", ")
    return units.note_with(note, [words]) if words else note


def _pack_qty(packer: "_Packer", need: str) -> tuple[str, str]:
    """(qty, words for the note) of the packages for this need; ('', '') when it can't be rounded."""
    try:
        q = packer.qty(need)
    except Exception:  # an odd size or amount: list the exact amount rather than fail the plan
        q = None
    if not q:
        return "", ""
    qty, extra = units.norm_text(q)
    return qty, ", ".join(extra)


def _grocery_add(con, items: list[dict]) -> dict:
    """Add rows (or more to an unticked row of the same item). An item with `need` (a meal's shortfall in the
    recipe's amounts, with `row` = its ingredient row) is bought in store packages when its size is known:
    `it["link_qty"]` / `it["link_need"]` then say what it added, for _shop's grocery_plan link."""
    ids, added, merged = [], [], []
    for it in items:
        name, src = (it.get("name") or "").strip(), it
        if not name:
            continue
        need = (it.get("need") or "").strip()
        try:
            packer = _Packer(con, name, it.get("row")) if need else None
        except Exception:
            packer = None
        pq, pnote = _pack_qty(packer, need) if packer else ("", "")
        qty, extra = units.norm_text(pq or it.get("qty"))
        src["link_qty"], src["link_need"] = qty, need if pq else ""
        if pnote:
            extra = [pnote, *extra]
        if extra:
            it = {**it, "note": units.note_with(it.get("note"), extra)}
        variety = (it.get("variety") or "").strip()
        # Same item already on the list and not bought yet: combine quantities instead of a duplicate row.
        # A picked kind only joins a row of that same kind (Granny Smith for a pie doesn't turn the
        # snacking apples into Granny Smith); no kind joins any row of the item, a no-kind row first.
        q = "SELECT id, qty, note, need FROM grocery WHERE household_id=? AND checked=0 AND lower(name)=lower(?)"
        dup = one(con.execute(q + " AND lower(COALESCE(variety,''))=lower(?)", (gh(), name, variety))) if variety else \
            one(con.execute(q + " ORDER BY COALESCE(variety,'')<>'', id", (gh(), name)))
        if dup:
            old_need, old_note = dup["need"] or "", dup["note"] or ""
            # Bought in packages by meals and not changed by hand: the packages for everything they need,
            # so a second cup of rice shares the bag (an edited row only gets more added to it).
            # A row with no amount (rice typed in) takes the packages and is worked out like a meal's from now on.
            total = merge_qty(old_need, need) if pq and (old_need or not dup["qty"]) else ""
            tq, tnote = _pack_qty(packer, total) if total and (not dup["qty"] or _pack_qty(packer, old_need)[0] == dup["qty"]) else ("", "")
            if tq:
                merged_qty, new_need = tq, total
                if re.search(r"\d+ count\b", dup["note"] or "") or tnote:
                    con.execute("UPDATE grocery SET note=? WHERE id=?", (_count_note(dup["note"], tnote), dup["id"]))
                    dup = {**dup, "note": _count_note(dup["note"], tnote)}
            else:
                merged_qty, new_need = merge_qty(dup["qty"], qty), old_need
                src["link_need"] = ""
            note = (it.get("note") or "").strip()
            if note and not dup["note"]:  # keep a description added with the second copy
                con.execute("UPDATE grocery SET note=? WHERE id=?", (note, dup["id"]))
            con.execute("UPDATE grocery SET qty=?, need=? WHERE id=?", (merged_qty, new_need, dup["id"]))
            ids.append(dup["id"])
            merged.append({"id": dup["id"], "qty": dup["qty"], "need": old_need, "note": old_note})
            continue
        new_id = _insert(con, "grocery", {
            "name": name, "qty": qty, "aisle": it.get("aisle") or guess_aisle(name),
            "recipe_id": it.get("recipe_id"), "note": it.get("note", ""), "variety": variety, "created_at": now(),
            "need": need if pq else "",
        })
        ids.append(new_id)
        added.append(new_id)
    # 'added' and 'merged' (old quantities and notes) let the app undo an add from a recipe by mistake.
    return {"ids": ids, "added": added, "merged": merged}


@app.post("/api/grocery", dependencies=auth)
def add_grocery(body: dict):
    with db(True) as con:
        return _grocery_add(con, body.get("items") or [body])


@app.post("/api/grocery/undo", dependencies=auth, summary="Undo an add: delete 'added' ids, restore 'merged' qty")
def undo_grocery(body: dict):
    with db(True) as con:
        for gid in body.get("added") or []:
            con.execute("DELETE FROM grocery WHERE id=? AND household_id=?", (int(gid), gh()))
        for m in reversed(body.get("merged") or []):  # oldest quantity wins
            con.execute("UPDATE grocery SET qty=? WHERE id=? AND household_id=?", (m.get("qty") or "", int(m["id"]), gh()))
            for c in ("need", "note"):
                if c in m:
                    con.execute(f"UPDATE grocery SET {c}=? WHERE id=? AND household_id=?", (m.get(c) or "", int(m["id"]), gh()))
            if m.get("low"):  # listed for running low (_list_low): not listed for it any more
                con.execute("UPDATE item_use SET listed='' WHERE household_id=? AND ikey=?", (kh(), str(m["low"])))
                con.execute("DELETE FROM item_use WHERE household_id=? AND ikey=? AND same_a='' AND same_b='' "
                            "AND g_per_tsp IS NULL AND size='' AND listed=''", (kh(), str(m["low"])))
    return {"ok": True}


@app.post("/api/grocery/{gid}/to-fridge", dependencies=auth,
          summary="Bought it / already have it: leaves the list and goes to the fridge with a guessed use-by date")
def grocery_to_fridge(gid: int, body: dict | None = None):
    # body.variety: the kind the app showed (the row's own, or the usual one); kept in the fridge note.
    with db(True) as con:
        g = _own(con, "grocery", gid, "grocery item")
        con.execute("DELETE FROM grocery WHERE id=?", (gid,))
        if g["aisle"] in shelf_life.NON_FOOD_AISLES or guess_aisle(g["name"]) in shelf_life.NON_FOOD_AISLES:
            return {"fridge_id": None, "grocery": g}
        kind = ((body or {}).get("variety") or g.get("variety") or "").strip()
        note = " · ".join(x for x in (kind, g.get("note") or "") if x)
        fid = _stock(con, g["name"], g["qty"], g["aisle"], g.get("recipe_id"), note)
    return {"fridge_id": fid, "grocery": g}


@app.post("/api/grocery/restore", dependencies=auth,
          summary="Undo: put grocery rows back as they were (ticked into the cart or not), e.g. after a receipt cleared them")
def grocery_restore(body: dict):
    with db(True) as con:
        for g in body.get("rows") or []:
            name = (g.get("name") or "").strip()
            if not name:
                continue
            _insert(con, "grocery", {"name": name, "qty": g.get("qty") or "", "aisle": g.get("aisle") or guess_aisle(name),
                                     "checked": 1 if g.get("checked") else 0, "recipe_id": g.get("recipe_id"),
                                     "note": g.get("note") or "", "variety": g.get("variety") or "",
                                     "need": g.get("need") or "", "created_at": g.get("created_at") or now()})
    return {"ok": True}


@app.put("/api/grocery/{gid}", dependencies=auth)
def update_grocery(gid: int, body: dict):
    with db(True) as con:
        data = _clean(body, {"name", "qty", "aisle", "checked", "note", "variety"})
        if "qty" in data:
            data["qty"], extra = units.norm_text(data["qty"])
            if extra:
                g = _own(con, "grocery", gid, "grocery item")
                data["note"] = units.note_with(data.get("note", g["note"]), extra)
        _update(con, "grocery", gid, data)
    return {"ok": True}


@app.get("/api/varieties/prefs", dependencies=auth, summary="The household's usual kind per item group")
def variety_prefs():
    with db() as con:
        return {r["vkey"]: r["variety"] for r in con.execute("SELECT vkey, variety FROM item_pref WHERE household_id=?", (gh(),))}


@app.put("/api/varieties/prefs", dependencies=auth, summary="Set (or with an empty variety, clear) the usual kind")
def set_variety_pref(body: dict):
    key, variety = (body.get("key") or "").strip().lower(), (body.get("variety") or "").strip()
    if not key:
        raise HTTPException(400, "key needed")
    with db(True) as con:
        if variety:
            con.execute("INSERT INTO item_pref(household_id, vkey, variety) VALUES(?, ?, ?) "
                        "ON CONFLICT(household_id, vkey) DO UPDATE SET variety=excluded.variety", (gh(), key, variety))
        else:
            con.execute("DELETE FROM item_pref WHERE household_id=? AND vkey=?", (gh(), key))
    return {"ok": True}


@app.delete("/api/grocery/{gid}", dependencies=auth)
def delete_grocery(gid: int):
    with db(True) as con:
        con.execute("DELETE FROM grocery WHERE id=? AND household_id=?", (gid, gh()))
    return {"ok": True}


@app.post("/api/grocery/clear", dependencies=auth, summary="Remove checked items (or all with all=true)")
def clear_grocery(body: dict | None = None):
    with db(True) as con:
        if body and body.get("all"):
            con.execute("DELETE FROM grocery WHERE household_id=?", (gh(),))
        else:
            con.execute("DELETE FROM grocery WHERE checked=1 AND household_id=?", (gh(),))
    return {"ok": True}


# ---------------------------------------------------------------- fridge

FRIDGE_COLS = {"name", "qty", "location", "expires_at", "note", "purchased_at", "frozen_at", "meal", "package", "full",
               "opened_at", "stored"}
STORED = ("", "vacuum", "container", "bag", "wrap")  # how a cooked meal was put away
LOCATIONS = ("fridge", "freezer", "pantry")
READY_KIND = "Ready-made meal"  # fridge.kind of a meal nobody here cooked (delivery box, food from family)


def _info(name: str, aisle: str = "", meal=0, package: str = "") -> dict:
    """Shelf life: a cooked meal keeps like leftovers whatever it's called; anything else by its name
    and how it was bought (a frozen pack of spinach keeps for months)."""
    return shelf_life.meal() if meal else shelf_life.with_package(shelf_life.classify(name, aisle), package)


def _stock(con, name: str, qty: str = "", aisle: str = "", recipe_id=None, note: str = "",
           location: str = "", meal: bool = False, bought: date | None = None, package: str = "",
           stored: str = "") -> int:
    if meal:
        package = ""
    elif package not in shelf_life.PACKAGES:  # not said: from the name ('frozen peas'), else the Frozen aisle
        package = shelf_life.guess_package(name) or ("frozen" if aisle == "Frozen" else "")
    qty, extra = units.norm_text(qty)
    note = units.note_with(note, extra)
    qty, full = _full_of(con, name, qty) if not meal else (qty, "")
    if not meal:  # restocked: it can go on the list again when it next runs low
        con.execute("UPDATE item_use SET listed='' WHERE household_id=? AND ikey=?", (kh(), item_key(name)))
    info = _info(name, aisle or guess_aisle(name), meal, package)
    loc = location if location in LOCATIONS else info["location"]
    when = f"{bought.isoformat()}T12:00:00" if bought and bought != date.today() else now()
    return _insert(con, "fridge", {
        "name": name, "qty": qty or "", "kind": info["kind"], "location": loc, "purchased_at": when,
        "expires_at": shelf_life.expiry(info, loc, bought), "frozen_at": when if loc == "freezer" else None,
        "aisle": "" if meal else aisle or guess_aisle(name), "recipe_id": recipe_id, "note": note,
        "meal": 1 if meal else 0, "package": package, "full": full,
        "stored": stored if meal and stored in STORED else "",
    })


_COUNT = re.compile(rf"^\s*(\d+)?\s*(?:(?:{'|'.join(units.CONTAINERS)}|each|piece)(?:e?s)?)?\s*$", re.I)


def _full_of(con, name: str, qty: str) -> tuple[str, str]:
    """A newly stocked item: (qty, full). A known container size turns '2 jars' (or nothing) into '2 × 4 oz';
    a measured amount ('16 oz', '1 × 15 oz can') is a full container as it is."""
    u = _use_of(con, name)
    m = _COUNT.match(qty or "")
    st = _term(u["size"]) if u and u["size"] else None
    if st and m:
        n = int(m.group(1) or 1)
        q = _fmt_term(st, st["amt"] * n)
        return q, q
    t = _terms(qty)
    if len(t) == 1 and " + " not in qty and t[0]["key"] in ("vol", "wt"):
        if t[0].get("inner"):  # '2 × 4 oz jar': remember one jar for next time
            _set_use(con, name, size=_one(qty))
        return qty, qty
    return qty, ""


def _one(amount: str) -> str:
    """'2 × 4 oz jar' -> '1 × 4 oz jar' (one container); anything else as it is."""
    t = _term(amount)
    return _fmt_term(t, t["f"]) if t and t.get("inner") else amount


ITEM_USE_COLS = "ikey, name, same_a, same_b, g_per_tsp, size, listed"


def _use_of(con, name: str) -> Optional[dict]:
    return one(con.execute("SELECT * FROM item_use WHERE household_id=? AND ikey=?", (kh(), item_key(name))))


def _set_use(con, name: str, **cols) -> None:
    """Remember how this food is used (item_use), for every later kitchen row of it."""
    key = item_key(name)
    if not key:
        return
    con.execute("INSERT OR IGNORE INTO item_use(household_id, ikey, name) VALUES(?, ?, ?)", (kh(), key, name))
    sets = ", ".join(f"{c}=?" for c in cols)
    con.execute(f"UPDATE item_use SET name=?, {sets} WHERE household_id=? AND ikey=?",
                (name, *cols.values(), kh(), key))


def _key_factor(frm: str, to: str, gpt) -> Optional[float]:
    """Multiply an amount in key `frm` by this to get key `to` (tsp <-> g through g_per_tsp)."""
    if frm == to:
        return 1.0
    if gpt and {frm, to} == {"vol", "wt"}:
        return gpt if frm == "vol" else 1 / gpt
    return None


def _forecast(con, items: list[dict]) -> None:
    """Every-day meals (plan_repeat) -> on each kitchen row they use: daily = {runout, days, uses}.
    runout = the first day the kitchen's stock of it isn't enough (today's still to come counts first)."""
    reps = rows(con.execute("SELECT pr.*, r.title FROM plan_repeat pr JOIN recipes r ON r.id=pr.recipe_id "
                            "WHERE pr.household_id=?", (hh(),)))
    if not reps:
        return
    today = date.today()
    todo = {x[0] for x in con.execute("SELECT repeat_id FROM plan WHERE household_id=? AND date=? AND made_at IS NULL "
                                      "AND repeat_id IS NOT NULL", (hh(), today.isoformat()))}  # still to have today
    stock = [it for it in items if not it["meal"]]
    groups: dict = {}
    for rp in reps:
        r = _full_recipe(con, rp["recipe_id"])
        factor = float(rp["servings"] or 1) / float(r["servings"] or 1)
        for need in _needs(r, factor, rp["mods"]):
            match = [it for it in stock if _is_need(it["name"], need)]
            if not need["term"] or not match:
                continue
            g = groups.setdefault(item_key(match[0]["name"]), {"rows": match, "needs": [], "uses": []})
            g["needs"].append((need["term"], rp["id"] not in todo))
            if rp["title"] not in g["uses"]:
                g["uses"].append(rp["title"])
    for g in groups.values():
        base = g["needs"][0][0]["key"]
        gpt = next((u["g_per_tsp"] for it in g["rows"] if (u := _use_of(con, it["name"])) and u["g_per_tsp"]), None)
        per_day = pending = 0.0
        for t, made in g["needs"]:
            k = _key_factor(t["key"], base, gpt)
            if k is not None:
                per_day += t["amt"] * k
                pending += 0 if made else t["amt"] * k
        total, known = 0.0, False
        for it in g["rows"]:
            for x in _terms(it["qty"]):
                k = _key_factor(x["key"], base, gpt)
                if k is not None:
                    total, known = total + x["amt"] * k, True
        if not known or per_day <= 0:
            continue
        if total + 1e-9 < pending:
            out = today
        else:
            out = today + timedelta(days=1 + int((total - pending) / per_day + 1e-9))
        for it in g["rows"]:
            it["daily"] = {"runout": out.isoformat(), "days": (out - today).days, "uses": g["uses"]}


LOW_DAYS = 7  # an every-day meal's food goes on the grocery list this many days before it runs out


def _low_items(con) -> list[dict]:
    """Kitchen rows every-day meals use that run out within LOW_DAYS and aren't listed for it yet (one per food)."""
    items = rows(con.execute("SELECT * FROM fridge WHERE household_id=? AND meal=0", (kh(),)))
    _forecast(con, items)
    out, seen = [], set()
    for it in items:
        k = item_key(it["name"])
        if it.get("daily") and it["daily"]["days"] <= LOW_DAYS and k not in seen:
            seen.add(k)
            u = _use_of(con, it["name"])
            if not (u and u["listed"]):
                out.append(it)
    return out


def _list_low(con, items: list[dict], list_it: bool = True) -> dict:
    """Running low (or used up) by an every-day meal: one full container on the grocery list, unless it's
    already there. item_use.listed stops it coming back if someone takes it off; restocking clears it.
    Returns what it did, for /api/grocery/undo. list_it=False only sets that mark: the person said not to buy it."""
    out: dict = {"ids": [], "added": [], "merged": []}
    for it in items:
        u = _use_of(con, it["name"])
        if u and u["listed"]:
            continue
        if list_it and not one(con.execute("SELECT id FROM grocery WHERE household_id=? AND checked=0 AND lower(name)=lower(?)",
                                           (gh(), it["name"]))):
            qty = _one(it.get("full") or (u["size"] if u else "") or "")
            res = _grocery_add(con, [{"name": it["name"], "qty": qty, "aisle": it.get("aisle") or "", "note": "running low"}])
            for k in out:
                out[k] += res[k]
        _set_use(con, it["name"], listed=date.today().isoformat())
        out["merged"].append({"id": 0, "low": item_key(it["name"])})
    return out


def _list_used_up(con, gone: list[dict]) -> dict:
    """Kitchen rows a meal just used up: list the ones an every-day meal needs, when none of it is left. Returns what that
    did, for _undo_low."""
    if not gone or not one(con.execute("SELECT 1 FROM plan_repeat WHERE household_id=?", (hh(),))):
        return {}
    daily = [clean_item(i["item"]) for rp in con.execute("SELECT recipe_id, mods FROM plan_repeat WHERE household_id=?", (hh(),))
             for i in _apply_mods(_full_recipe(con, rp[0]), rp[1])["ingredients"] if not i.get("is_alt")]
    left = rows(con.execute("SELECT name FROM fridge WHERE household_id=? AND meal=0", (kh(),)))
    res = _list_low(con, [g for g in gone if any(same_food(g["name"], n) for n in daily)
                          and not any(same_food(g["name"], x["name"]) for x in left)])
    if not res["merged"]:
        return {}
    return {k: [{**x, "now": _hash(con, "grocery", x["id"])} for x in v]
            for k, v in (("added", [{"id": i} for i in res["added"]]), ("merged", res["merged"]))}


def _hash(con, table: str, rid) -> str:
    """What a row looks like now, to tell later whether anybody changed it. '' = it isn't there."""
    x = one(con.execute(f"SELECT * FROM {table} WHERE id=?", (rid,)))
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()[:16] if x else ""


def _undo_low(con, low: dict) -> None:
    """Take back what _list_used_up put on the grocery list, unless somebody changed that row since (ticked it, say)."""
    for x in low.get("added") or []:
        if x.get("now") and _hash(con, "grocery", x.get("id")) == x["now"]:
            con.execute("DELETE FROM grocery WHERE id=? AND household_id=?", (x["id"], gh()))
    for x in reversed(low.get("merged") or []):
        if x.get("low"):  # not listed for running low any more
            con.execute("UPDATE item_use SET listed='' WHERE household_id=? AND ikey=?", (kh(), str(x["low"])))
            con.execute("DELETE FROM item_use WHERE household_id=? AND ikey=? AND same_a='' AND same_b='' "
                        "AND g_per_tsp IS NULL AND size='' AND listed=''", (kh(), str(x["low"])))
        elif x.get("now") and _hash(con, "grocery", x.get("id")) == x["now"]:
            con.execute("UPDATE grocery SET qty=?, need=?, note=? WHERE id=? AND household_id=?",
                        (x.get("qty") or "", x.get("need") or "", x.get("note") or "", x["id"], gh()))


def _fmt_own(t: dict, amt: float) -> str:
    """An amount of a row in the row's own unit ('5.33 fl oz'); one too small to read in it as _fmt_left says it ('2 tsp')."""
    u = t.get("inner") or t
    if _near8(amt / t["f"]) or amt / u["f"] < 0.1:
        return _fmt_left(t, amt)
    q = f"{amt / u['f']:.2f}".rstrip("0").rstrip(".")
    return units.join(q, units.unit_for(u["word"], q))


def _free(it: dict, holds: list[str]) -> dict:
    """How much of a kitchen row is set aside for meals still to be made (`holds`: their plan_use amounts) and how much is
    free, in the row's own unit, counted as _take does. held_qty + free_qty = qty. free_pct = the free part of what is
    there now, 0-100. An amount that can't be compared (a hold of 'some of it', cups of a row in lb, a row without an
    amount) gives free_pct None and no free_qty."""
    have, held = _terms(it["qty"]), [_term(p) for q in holds for p in (q or "").split(" + ")]
    if not holds:
        return {"held_qty": "", "free_qty": it["qty"] or "", "free_pct": 100 if have else None}
    if not have or None in held or {t["key"] for t in held} - {t["key"] for t in have}:
        said = ""
        for q in holds:
            said = merge_qty(said, q or "")
        return {"held_qty": said, "free_qty": "", "free_pct": None}
    left = {}
    for t in held:
        left[t["key"]] = left.get(t["key"], 0.0) + t["amt"]
    used, free, total, rest = [], [], 0.0, 0.0
    for t in have:
        n = min(t["amt"], left.get(t["key"], 0.0))
        left[t["key"]] = left.get(t["key"], 0.0) - n
        f = 0.0 if _tiny(t, t["amt"] - n) else t["amt"] - n
        used += [_fmt_own(t, t["amt"] - f)] if n > 0 else []
        free += [_fmt_own(t, f)] if f else []
        total, rest = total + t["amt"], rest + f
    same = len({t["key"] for t in have}) == 1 and total > 0
    return {"held_qty": " + ".join(used), "free_qty": " + ".join(free) or _fmt_term(have[0].get("inner") or have[0], 0.0),
            "free_pct": round(100 * rest / total) if same else None}


def _level(it: dict) -> Optional[float]:
    """How full it is (0-1) when the full size is known and in a unit the amount left can be compared to."""
    ft = _term(it.get("full") or "")
    if not ft or ft["amt"] <= 0:
        return None
    have = [x for x in _terms(it["qty"]) if x["key"] == ft["key"]]
    return round(min(1.0, sum(x["amt"] for x in have) / ft["amt"]), 3) if have else None


@app.get("/api/fridge", dependencies=auth)
def fridge_list():
    _repeats_tick()
    rv, ra = _rvis()
    with db() as con:
        items = _with_item_photos(con, rows(con.execute(  # a cooked meal comes with its recipe's description
            "SELECT f.*, r.description AS recipe_description "
            f"FROM fridge f LEFT JOIN recipes r ON f.meal=1 AND r.id=f.recipe_id AND {rv} "
            "WHERE f.household_id=? ORDER BY f.expires_at IS NULL, f.expires_at, f.name COLLATE NOCASE",
            (*ra, kh()))))
        uses = rows(con.execute(  # a shared kitchen shows every household's set-asides
            "SELECT u.fridge_id, u.qty, p.date, p.slot, p.leftover, p.made_at, r.title FROM plan_use u JOIN plan p ON p.id=u.plan_id "
            "LEFT JOIN recipes r ON r.id=p.recipe_id WHERE u.fridge_id IN (SELECT id FROM fridge WHERE household_id=?) "
            "ORDER BY p.date", (kh(),)))
        use = {r["ikey"]: r for r in rows(con.execute("SELECT * FROM item_use WHERE household_id=?", (kh(),)))}
        _forecast(con, items)
    by, holds = {}, {}
    for u in uses:
        fid = u.pop("fridge_id")
        if not u.pop("made_at"):  # a meal already made holds nothing
            holds.setdefault(fid, []).append(u["qty"])
        by.setdefault(fid, []).append(u)
    for it in items:
        it["planned"] = by.get(it["id"], [])  # meals this is set aside for
        it.update(_free(it, holds.get(it["id"], [])))
        # days it keeps once opened (None = opening doesn't change it), for the app's Opened control
        it["opened_days"] = None if it["meal"] else shelf_life.opened_days(
            _info(it["name"], it["aisle"], 0, it["package"] or ""), it["package"] or "", it["name"])
        it["level"] = _level(it)
        u = use.get(item_key(it["name"])) or {}
        it["same_as"] = [u["same_a"], u["same_b"]] if u.get("g_per_tsp") else []
    return items


@app.post("/api/fridge", dependencies=auth,
          summary="Add something (a gift, or meal=true for a cooked meal, optionally with its recipe_id); "
                  "the use-by date is guessed")
def fridge_add(body: dict):
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "name required")
    rid = body.get("recipe_id")
    with db(True) as con:
        if rid and not one(con.execute(f"SELECT id FROM recipes r WHERE id=? AND {_rvis()[0]}", (int(rid), *_rvis()[1]))):
            rid = None
        fid = _stock(con, name, body.get("qty") or "", body.get("aisle") or "", int(rid) if rid else None,
                     body.get("note") or "", body.get("location") or "", bool(body.get("meal")),
                     package=body.get("package") or "", stored=body.get("stored") or "")
        # A ready-made meal (delivery box, food from family): nothing to cook, planned like leftovers.
        if body.get("meal") and body.get("ready"):
            con.execute("UPDATE fridge SET kind=? WHERE id=?", (READY_KIND, fid))
        if body.get("expires_at"):  # the date printed on the package: set by hand
            try:
                exp = date.fromisoformat(str(body["expires_at"])[:10]).isoformat()
            except ValueError:
                raise HTTPException(400, "bad expires_at")
            con.execute("UPDATE fridge SET expires_at=?, expires_manual=1 WHERE id=?", (exp, fid))
    return {"id": fid}


@app.post("/api/fridge/bulk", dependencies=auth, summary="Add several items at once (photo scan or receipt; optional date = bought on)")
def fridge_bulk(body: dict):
    """`cart`: ids of grocery rows ticked into the cart that this receipt covers. They leave the list in the same
    transaction (the receipt's own lines are what go in the kitchen), and come back as `cleared` for Undo."""
    items = [i for i in (body.get("items") or []) if (i.get("name") or "").strip()]
    cart = [int(g) for g in (body.get("cart") or []) if str(g).isdigit()]
    if not items and not cart:
        raise HTTPException(400, "items required")
    with db(True) as con:
        ids = [_stock(con, i["name"].strip(), (i.get("qty") or "").strip(), "", None, "", i.get("location") or "",
                      bought=_day(body.get("date")), package=i.get("package") or "")
               for i in items]
        cleared = []
        if cart:
            marks = ",".join("?" * len(cart))
            cleared = rows(con.execute(f"SELECT * FROM grocery WHERE household_id=? AND checked=1 AND id IN ({marks})",
                                       (gh(), *cart)))
            con.execute(f"DELETE FROM grocery WHERE household_id=? AND checked=1 AND id IN ({marks})", (gh(), *cart))
    return {"ids": ids, "cleared": cleared}


FRIDGE_RESTORE_COLS = ("id", "name", "qty", "kind", "location", "purchased_at", "expires_at", "expires_manual",
                       "frozen_at", "aisle", "note", "recipe_id", "meal", "package", "full", "opened_at")


@app.post("/api/fridge/batch", dependencies=auth,
          summary="Act on several items at once: set (dates/note), move, grocery, delete, restore (undo)")
def fridge_batch(body: dict):
    """All or nothing, in one transaction. Returns 'before' (the old rows) so the app can undo
    with action=restore, which puts deleted rows back and edited ones as they were."""
    action = body.get("action")
    ids = [int(i) for i in body.get("ids") or []]
    if action == "restore":
        with db(True) as con:
            for r in body.get("rows") or []:
                _restore_fridge_row(con, {k: r.get(k) for k in FRIDGE_RESTORE_COLS if k in r})
            for u in body.get("uses") or []:  # meal set-asides that went with a delete
                if (uid := _old_id(con, "plan_use", u["id"])) and not one(con.execute("SELECT id FROM plan_use WHERE id=?", (uid,))) \
                        and one(con.execute("SELECT id FROM plan WHERE id=? AND household_id=?", (int(u["plan_id"]), hh()))) \
                        and one(con.execute("SELECT id FROM fridge WHERE id=? AND household_id=?", (int(u["fridge_id"]), kh()))):
                    _insert(con, "plan_use", {k: u.get(k) for k in ("id", "plan_id", "fridge_id", "qty")})
        return {"ok": True}
    if not ids:
        raise HTTPException(400, "ids required")
    with db(True) as con:
        before = rows(con.execute(f"SELECT * FROM fridge WHERE household_id=? AND id IN ({','.join('?' * len(ids))})",
                                  [kh(), *ids]))
        if len(before) != len(set(ids)):
            raise HTTPException(404, "some items are gone (refresh and try again)")
        uses = rows(con.execute(f"SELECT * FROM plan_use WHERE fridge_id IN ({','.join('?' * len(ids))})", ids))
        res: dict = {"before": before, "uses": uses}
        if action == "set":
            data = _clean(body.get("set") or {}, {"purchased_at", "frozen_at", "expires_at", "note", "opened_at"})
            if not data:
                raise HTTPException(400, "nothing to set")
            for it in before:
                d = dict(data)
                if "frozen_at" in d and it["location"] != "freezer":
                    d.pop("frozen_at")  # only freezer items have a frozen date
                if d.get("opened_at") and (it["meal"] or it["opened_at"]):
                    d.pop("opened_at")  # meals aren't opened; one opened earlier keeps its day
                if d:
                    _fridge_edit(con, it["id"], d)
        elif action == "move":
            to = body.get("location")
            if to not in LOCATIONS:
                raise HTTPException(400, "bad location")
            for it in before:
                if it["location"] != to:
                    _fridge_move(con, it["id"], to)
        elif action == "grocery":  # running low: on the list, still in the fridge
            res.update(_grocery_add(con, [{"name": it["name"], "qty": it["full"] or it["qty"], "aisle": it["aisle"]} for it in before]))
            res.pop("before"); res.pop("uses")
        elif action == "delete":  # tossed / used up; with grocery=true it also goes on the list
            con.execute(f"DELETE FROM fridge WHERE household_id=? AND id IN ({','.join('?' * len(ids))})", [kh(), *ids])
            if body.get("grocery"):
                res.update(_grocery_add(con, [{"name": it["name"], "qty": it["full"] or it["qty"], "aisle": it["aisle"]} for it in before]))
        else:
            raise HTTPException(400, "bad action")
    return res


@app.put("/api/fridge/{fid}", dependencies=auth, summary="Edit; a hand-set expires_at sticks until the item moves")
def fridge_update(fid: int, body: dict):
    data = _clean(body, FRIDGE_COLS)
    if "location" in data and data["location"] not in LOCATIONS:
        raise HTTPException(400, "bad location")
    if "package" in data and data["package"] not in ("", *shelf_life.PACKAGES):
        raise HTTPException(400, "bad package")
    if "stored" in data and data["stored"] not in STORED:
        raise HTTPException(400, "bad stored")
    same = body.get("same_as")
    gpt = None
    if same:  # ['2 tbsp', '1 oz']: what a spoonful of it weighs, so a recipe's tbsp come off a jar's oz
        a, b = (units.norm_text(x)[0] for x in (list(same) + ["", ""])[:2])
        ta, tb = _term(a), _term(b)
        if not ta or not tb or {ta["key"], tb["key"]} != {"vol", "wt"} or ta["amt"] <= 0 or tb["amt"] <= 0:
            raise HTTPException(400, "Give one amount as a volume (tsp, tbsp, cup) and the other as a weight (oz, g)")
        vol, wt = (ta, tb) if ta["key"] == "vol" else (tb, ta)
        same, gpt = [a, b], wt["amt"] / vol["amt"]
    with db(True) as con:
        it = _own(con, "fridge", fid, "kitchen item")
        if "full" in data:
            data["full"] = units.norm_text(data["full"])[0]
        _fridge_edit(con, fid, data)
        name = data.get("name") or it["name"]
        if "full" in data and data["full"]:
            _set_use(con, name, size=_one(data["full"]))
        if same is not None:
            _set_use(con, name, same_a=same[0] if gpt else "", same_b=same[1] if gpt else "", g_per_tsp=gpt)
    return {"ok": True}


def _old_id(con, table: str, id_) -> int:
    """The number a removed row had, for an Undo that puts it back; 0 when it can't be one. The database numbers new rows
    from the highest there is, for every household: a made-up high one would leave it only numbers the app can't use."""
    try:
        n = int(id_ or 0)
    except (TypeError, ValueError, OverflowError):
        return 0
    return n if 0 < n <= con.execute(f"SELECT COALESCE(MAX(id), 0) FROM {table}").fetchone()[0] + 1000 else 0


def _restore_fridge_row(con, data: dict) -> None:
    """Undo: put a fridge row back as it was. A row id another household now uses gets a new id."""
    fid = _old_id(con, "fridge", data.get("id"))
    rest = {k: v for k, v in data.items() if k != "id"}
    if fid and one(con.execute("SELECT id FROM fridge WHERE id=? AND household_id=?", (fid, kh()))):
        _update(con, "fridge", fid, rest)
    elif fid and not one(con.execute("SELECT id FROM fridge WHERE id=?", (fid,))):
        _insert(con, "fridge", data)
    else:
        _insert(con, "fridge", rest)


def _fridge_edit(con, fid: int, data: dict) -> None:
    it = _own(con, "fridge", fid, "kitchen item")
    if "qty" in data:
        data["qty"], extra = units.norm_text(data["qty"])
        if extra:
            data["note"] = units.note_with(data.get("note", it["note"]), extra)
    typed = "expires_at" in data  # set by hand: opening doesn't change it
    if typed:
        data["expires_manual"] = 1
    if "opened_at" in data:  # a day, True (today) or ''/None (sealed after all)
        o = data["opened_at"]
        try:
            data["opened_at"] = (date.today() if o is True else date.fromisoformat(str(o)[:10])).isoformat() if o else None
        except ValueError:
            raise HTTPException(400, "bad opened_at")
    if "meal" in data:
        data["meal"] = 1 if data["meal"] else 0
    meal = data.get("meal", it["meal"])
    pkg = data.get("package", it["package"] or "")
    # Now a frozen pack: it lives in the freezer, frozen since it was bought.
    if pkg == "frozen" and pkg != (it["package"] or "") and it["location"] != "freezer" and not meal:
        data["location"] = "freezer"
        data.setdefault("frozen_at", data.get("purchased_at") or it["purchased_at"] or now())
        if "expires_at" not in data:  # like a move: a hand-set date no longer applies
            data["expires_manual"] = 0
            it = {**it, "expires_manual": 0}
        it = {**it, "location": "freezer", "frozen_at": None}
    # Bought/frozen date changed: keep the old time of day, and re-work the use-by date unless set by hand.
    for col in ("purchased_at", "frozen_at"):
        if col in data:
            try:
                d = date.fromisoformat(str(data[col])[:10])
            except ValueError:
                raise HTTPException(400, f"bad {col}")
            old = it[col] or ""
            data[col] = d.isoformat() + (old[10:] if len(old) > 10 else "T12:00:00")
    start_col = "frozen_at" if it["location"] == "freezer" else "purchased_at"
    if start_col in data and data[start_col] != it[start_col] and not it["expires_manual"] \
            and "expires_at" not in data:
        info = _info(data.get("name") or it["name"], it["aisle"], meal, pkg)
        data["expires_at"] = shelf_life.expiry(info, it["location"], date.fromisoformat(data[start_col][:10]))
    # renamed, repacked, or switched between item and meal: re-guess the kind, and the date unless set by hand
    if data.get("name", it["name"]) != it["name"] or meal != it["meal"] or pkg != (it["package"] or ""):
        info = _info(data.get("name") or it["name"], it["aisle"], meal, pkg)
        data["kind"] = READY_KIND if meal and it["meal"] and it["kind"] == READY_KIND else info["kind"]
        if not it["expires_manual"] and "expires_at" not in data:
            start = date.fromisoformat((data.get(start_col) or it[start_col] or now())[:10])
            data["expires_at"] = shelf_life.expiry(info, it["location"], start)
    # Used some of a sealed one ('how much is left' below full, or less than before): it's open now.
    if "qty" in data and "opened_at" not in data and not it["opened_at"] and not meal \
            and _less(data["qty"], it["qty"], data.get("full", it["full"])):
        data["opened_at"] = date.today().isoformat()
    opened = data.get("opened_at", it["opened_at"])
    if "opened_at" in data and not opened and it["opened_at"] and not it["expires_manual"] and not typed:
        start = date.fromisoformat((data.get(start_col) or it[start_col] or now())[:10])  # sealed after all
        data["expires_at"] = shelf_life.expiry(_info(data.get("name") or it["name"], it["aisle"], meal, pkg),
                                               it["location"], start)
    if opened and not typed and not meal:  # opened, or re-worked while open: keep the opened cap
        name = data.get("name") or it["name"]
        exp = shelf_life.capped(data.get("expires_at", it["expires_at"]), _info(name, it["aisle"], meal, pkg),
                                pkg, data.get("location", it["location"]), opened, name)
        if exp != it["expires_at"] or "expires_at" in data:
            data["expires_at"] = exp
    _update(con, "fridge", fid, data)


def _less(new: str, old: str, full: str = "") -> bool:
    """The amount went down (vs. before, or below a full container) in a unit both say."""
    nt, ot, ft = _terms(new or ""), _terms(old or ""), _term(full or "")
    tot = lambda ts, k: sum(x["amt"] for x in ts if x["key"] == k)
    keys = {x["key"] for x in nt}
    if any(k in {x["key"] for x in ot} and tot(nt, k) < tot(ot, k) - 1e-9 for k in keys):
        return True
    return bool(ft and ft["key"] in keys and tot(nt, ft["key"]) < ft["amt"] - 1e-9)


def _open_on_use(con, cur: dict) -> None:
    """Some of a sealed kitchen row went into a meal: it's open now, so its use-by may come closer."""
    if cur.get("opened_at") or cur.get("meal"):
        return
    today = date.today().isoformat()
    pkg = cur.get("package") or ""
    exp = shelf_life.capped(cur["expires_at"], _info(cur["name"], cur["aisle"], 0, pkg), pkg, cur["location"], today,
                            cur["name"])
    con.execute("UPDATE fridge SET opened_at=?, expires_at=? WHERE id=?", (today, exp, cur["id"]))


@app.post("/api/fridge/{fid}/move", dependencies=auth,
          summary="Freeze, thaw or move to the pantry; the use-by date is recalculated")
def fridge_move(fid: int, body: dict):
    to = body.get("location")
    if to not in LOCATIONS:
        raise HTTPException(400, "bad location")
    with db(True) as con:
        exp = _fridge_move(con, fid, to)
    return {"ok": True, "expires_at": exp}


def _fridge_move(con, fid: int, to: str):
    it = _own(con, "fridge", fid, "kitchen item")
    info = _info(it["name"], it["aisle"], it["meal"], it["package"] or "")
    if to == "freezer":
        exp, frozen = shelf_life.expiry(info, "freezer"), now()
    elif it["location"] == "freezer":  # thawing
        exp, frozen = (shelf_life.thawed_expiry(info) if to == "fridge" else shelf_life.expiry(info, to)), None
    else:
        exp, frozen = shelf_life.expiry(info, to), None
    exp = shelf_life.capped(exp, info, it["package"] or "", to, it["opened_at"], it["name"])
    con.execute("UPDATE fridge SET location=?, expires_at=?, expires_manual=0, frozen_at=? WHERE id=?",
                (to, exp, frozen, fid))
    return exp


@app.post("/api/fridge/{fid}/rebuy", dependencies=auth, summary="Used up: remove it and put it back on the grocery list")
def fridge_rebuy(fid: int):
    with db(True) as con:
        it = _own(con, "fridge", fid, "kitchen item")
        con.execute("DELETE FROM fridge WHERE id=?", (fid,))
        if not one(con.execute("SELECT id FROM grocery WHERE household_id=? AND checked=0 AND lower(name)=lower(?)",
                               (gh(), it["name"]))):
            _insert(con, "grocery", {"name": it["name"], "qty": it["full"] or it["qty"], "aisle": it["aisle"] or guess_aisle(it["name"]),
                                     "note": "", "created_at": now()})
    return {"ok": True}


@app.post("/api/fridge/{fid}/unstock", dependencies=auth, summary="Undo a check-off: back to the grocery list")
def fridge_unstock(fid: int, body: dict | None = None):
    with db(True) as con:
        it = one(con.execute("SELECT * FROM fridge WHERE id=? AND household_id=?", (fid, kh())))
        if it:
            con.execute("DELETE FROM fridge WHERE id=?", (fid,))
        g = (body or {}).get("grocery") or it
        if g:
            _insert(con, "grocery", {"name": g["name"], "qty": g.get("qty") or "",
                                     "aisle": g.get("aisle") or guess_aisle(g["name"]),
                                     "recipe_id": g.get("recipe_id"), "note": g.get("note") or "",
                                     "variety": g.get("variety") or "", "created_at": now()})
    return {"ok": True}


@app.delete("/api/fridge/{fid}", dependencies=auth)
def fridge_delete(fid: int):
    with db(True) as con:
        con.execute("DELETE FROM fridge WHERE id=? AND household_id=?", (fid, kh()))
    return {"ok": True}


EAT_UNITS = {"wt": ("oz", "g", "lb"), "vol": ("cup", "tbsp", "tsp", "fl oz", "ml")}


def _eat_food(name: str) -> Optional[dict]:
    """The food list's entry to count a kitchen item's nutrition by: its best search hit that has every word of the
    item's name (a typed-in, label or online food of that name comes first). None when nothing fits that well."""
    want = set(_words(name)) - DESCRIPTORS
    if not want:
        return None
    for f in _search_foods(clean_item(name) or name, 10):
        have = {w for part in f["name"].split(",") for w in _words(part)}
        if want <= have and f.get("kcal") is not None:
            return f
    return None


@app.get("/api/fridge/{fid}/eat", dependencies=auth,
         summary="Log some of a kitchen item: the amounts it can be eaten in, and a food to count its nutrition by")
def fridge_eat(fid: int):
    """options: {text, have, g, unit}. unit=true: '<n> <text>' is an amount POST /api/diary's `fridge` takes off the
    row; have = how much of it is in the kitchen in that unit; g = grams in one (None = not known). have_g = what's
    there in grams (None = not known), for the app's food portions ('1 piece')."""
    with db() as con:
        it = _own(con, "fridge", fid, "kitchen item")
        use = _use_of(con, it["name"]) or {}
    gpt = use.get("g_per_tsp") or None
    ts = _terms(it["qty"])
    key = ts[0]["key"] if ts else None
    have = sum(x["amt"] for x in ts if x["key"] == key) if key else None  # in the key's base (g, tsp, or count)
    have_g = have if key == "wt" else have * gpt if key == "vol" and gpt else None
    opts: list[dict] = []
    if ts and ts[0].get("inner"):  # '1 × 12 oz bag': eat part of a bag
        opts.append({"text": ts[0]["word"], "have": round(have / ts[0]["f"], 3), "g": ts[0]["f"] if key == "wt" else
                     ts[0]["f"] * gpt if gpt else None, "unit": False, "portion": True})
    if key in EAT_UNITS:
        other = "vol" if key == "wt" else "wt"
        for k in (key, other) if gpt else (key,):  # weight and volume both, when a spoonful's weight is known
            for u in EAT_UNITS[k]:
                f = CONVERT[u][1]
                g = f if k == "wt" else f * gpt if gpt else None
                opts.append({"text": u, "have": round(have_g / g, 3) if have_g and g else round(have / f, 3) if k == key else None,
                             "g": g, "unit": True})
    elif key:  # '8 each', '1 bag'
        opts.append({"text": ts[0]["word"], "have": round(have, 3), "g": None, "unit": True})
    return {"item": it, "options": opts, "have_g": round(have_g, 2) if have_g else None, "food": _eat_food(it["name"])}


# ---------------------------------------------------------------- recipe <-> fridge
# Planning a meal sets fridge stock aside for it (plan_use) and puts the rest on the grocery list.
# "Made it" takes what the meal used out of the fridge. Quantities are only compared when the units
# agree (tsp/tbsp/cup and oz/lb/g convert); otherwise having the item at all counts as enough.

CONVERT = {"tsp": ("vol", 1.0), "tbsp": ("vol", 3.0), "cup": ("vol", 48.0), "fl oz": ("vol", 6.0),
           "pint": ("vol", 96.0), "quart": ("vol", 192.0), "gallon": ("vol", 768.0), "ml": ("vol", 0.2029),
           "l": ("vol", 202.9), "oz": ("wt", 28.35), "lb": ("wt", 453.6), "g": ("wt", 1.0), "kg": ("wt", 1000.0)}
_RANGE = re.compile(r"^(?:to|-)\s*(\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)\s*(.*)$")


def same_food(a: str, b: str) -> bool:
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    return wa == wb or (set(wa) ^ set(wb)) <= DESCRIPTORS and bool(set(wa) - DESCRIPTORS)


def _term(text: str) -> Optional[dict]:
    """'1 1/2 cups' -> {key: 'vol', amt: 72 (tsp), f: 48, word: 'cups'}; None if there's no number."""
    m = _NUM.match(text or "")
    if not m:
        return None
    try:
        n, rest = _num(m.group(1)), re.sub(r"^×\s*", "", m.group(2).strip())  # '2 × 15 oz can'
        r = _RANGE.match(rest)  # '3 1/2 to 4 cups': plan for the most
        if r:
            n, rest = _num(r.group(1)), r.group(2).strip()
    except (ValueError, ZeroDivisionError):
        return None
    sz = units.sized(rest, bare=False)  # '2 × 15 oz can' is 30 oz, so it compares with a recipe's ounces
    sm = re.match(r"^(\S+) (fl oz|\S+) ", sz) if sz else None
    if sm and sm.group(2) in CONVERT:
        key, f0 = CONVERT[sm.group(2)]
        size = _num(sm.group(1)) * f0
        if size > 0:
            return {"key": key, "amt": n * size, "f": size, "word": sz, "inner": {"f": f0, "word": sm.group(2)}}
    canon = UNIT_ALIASES.get(rest.lower(), rest.lower())
    key, f = CONVERT.get(canon, (canon, 1.0))
    return {"key": key, "amt": n * f, "f": f, "word": units.canon(rest) or units.sized(rest) or rest}


def _terms(text: str) -> list[dict]:
    return [t for t in (_term(p) for p in (text or "").split(" + ")) if t]


def _fmt_term(t: dict, amt: float) -> str:
    q = _fmt(amt / t["f"])
    return units.join(q, units.unit_for(t["word"], q))


def _near8(v: float) -> bool:
    return abs(v * 8 - round(v * 8)) < 0.04


def _fmt_left(t: dict, amt: float) -> str:
    """What's left after using some: a plain fraction when it is one ('3/4 × 4 oz jar'), else exact in the
    inner unit ('15.83 oz'), so a teaspoon a day out of a big jar isn't rounded away."""
    if _near8(amt / t["f"]):
        return _fmt_term(t, amt)
    u = t.get("inner") or t
    for word, f in _LADDER.get(t["key"], ()):  # 0.8125 gallon reads 3 1/4 quarts
        if f <= u["f"] and 1 <= amt / f <= 32 and _near8(amt / f):
            q = _fmt(amt / f)
            return units.join(q, units.unit_for(word, q))
    v = amt / u["f"]
    q = f"{v:.2f}".rstrip("0").rstrip(".")
    return units.join(q, units.unit_for(u["word"], q))


_LADDER = {"vol": [(w, CONVERT[w][1]) for w in ("gallon", "quart", "cup", "tbsp", "tsp")],
           "wt": [(w, CONVERT[w][1]) for w in ("lb", "oz")]}


def _tiny(t: dict, amt: float) -> bool:
    return amt / (t.get("inner") or t)["f"] < 0.06


def _needs(r: dict, factor: float, mods=None) -> list[dict]:
    """What the meal takes, with this time's changes (_apply_mods); extras are one plate's, not scaled.
    'prefer' = the kitchen row a swap or extra was picked from, used first."""
    out = []
    for i in _apply_mods(r, mods)["ingredients"]:
        if i.get("is_alt"):
            continue
        name = clean_item(i["item"])
        if not name:
            continue
        t = _term(" ".join(x for x in (str(i["qty"] or ""), i["unit"] or "") if x))
        if t and not i.get("extra"):
            t["amt"] *= factor
        out.append({"name": name, "term": t, "variety": (i.get("variety") or "").strip(), "prefer": i.get("fridge_id"),
                    "row": i, "factor": 1.0 if i.get("extra") else factor, "pick": i.get("pick")})
    return out


def _is_need(name: str, need: dict) -> bool:
    """Is this food in the kitchen the ingredient? With a ready choice (2% milk) it has to be that one, not the whole milk."""
    pick = need.get("pick")
    return swaps.same(pick, need["name"], name) or same_food(name, need["name"]) and swaps.fits(pick, name)


def _stock_for(con, need: Optional[dict], other_plans_only: Optional[int] = None) -> list[dict]:
    """Matching fridge items (soonest use-by first; need None = all) with what other planned meals have set aside."""
    items = [it for it in rows(con.execute(
        "SELECT * FROM fridge WHERE household_id=? AND meal=0 ORDER BY expires_at IS NULL, expires_at, id",
        (kh(),)))  # a cooked meal isn't an ingredient
        if need is None or _is_need(it["name"], need)]
    for it in items:
        q = "SELECT u.qty FROM plan_use u JOIN plan p ON p.id=u.plan_id WHERE u.fridge_id=? AND p.made_at IS NULL"
        args: list = [it["id"]]
        if other_plans_only:
            q += " AND u.plan_id<>?"
            args.append(other_plans_only)
        it["held"] = [t for u in con.execute(q, args).fetchall() for t in _terms(u["qty"])]
    return items


def _take(con, need: dict, plan_id: Optional[int] = None, kitchen: Optional[list] = None) -> tuple[list[tuple[dict, Optional[dict], float]], float]:
    """Pick fridge stock for one ingredient. Returns ([(item, term, amount)], amount still missing).
    term None = 'have some, amount unknown'. Stock set aside for plan_id counts as free (it's ours)."""
    t = need["term"]
    stock = (_stock_for(con, need, plan_id) if kitchen is None  # kitchen: every row, already loaded
             else [it for it in kitchen if _is_need(it["name"], need)])
    if need.get("prefer"):  # the kitchen row picked for a swap goes first
        stock.sort(key=lambda it: it["id"] != need["prefer"])
    if not stock:
        return [], (t["amt"] if t else 1.0)
    if not t:  # recipe says no amount ('salt and pepper'): having it is enough
        return [(stock[0], None, 0.0)], 0.0
    left, picks = t["amt"], []  # left stays in the recipe's unit; tt / k are this row's unit
    for it in stock:
        tt, k = t, 1.0
        have = [x for x in _terms(it["qty"]) if x["key"] == t["key"]]
        if not have:  # tbsp in the recipe, oz in the jar: convert if we know what a spoonful weighs
            k2, tt2 = _convert(con, it, t)
            if k2:
                tt, k = tt2, k2
                have = [x for x in _terms(it["qty"]) if x["key"] == tt["key"]]
        if not have:  # amount unknown or a different unit: assume there's enough
            picks.append((it, None, 0.0))
            return picks, 0.0
        avail = sum(x["amt"] for x in have) - sum(x["amt"] for x in it["held"] if x["key"] == tt["key"])
        use = min(avail, left * k)
        if use > 0 and not _tiny(tt, use):
            picks.append((it, tt, use))
            left -= use / k
        if _tiny(t, left):
            return picks, 0.0
    return picks, left


def _convert(con, it: dict, t: dict) -> tuple[Optional[float], Optional[dict]]:
    """A recipe amount t (volume or weight) in the unit of kitchen row `it`, through item_use.g_per_tsp.
    Returns (factor, term in the row's unit) or (None, None)."""
    if t["key"] not in ("vol", "wt"):
        return None, None
    to = next((x for x in _terms(it["qty"]) if x["key"] in ("vol", "wt") and x["key"] != t["key"]), None)
    u = _use_of(con, it["name"]) if to else None
    if not u or not u["g_per_tsp"]:
        return None, None
    k = u["g_per_tsp"] if t["key"] == "vol" else 1 / u["g_per_tsp"]
    return k, {**to, "amt": t["amt"] * k}


# Store packages. The grocery list says what to buy: rice comes in a bag, so a meal short of a cup of rice lists
# '1 × 2 lb bag', and the next meal that needs a cup shares that bag. Sizes come from what the household bought
# before (item_use.size), an edited catalog food, else the typical sizes in server/packages.py. A size that is a
# guess ('~1-2.5 oz jar') only ever stands for one package. Nothing fits (eggs, '1 head', 'sold by weight'), or the
# amount can't be compared with the package ('2 cups' of a food with no cup weight): the exact amount, as before.
_PACK_CONT = {"bag": "bag", "jar": "jar", "bottle": "bottle", "can": "can", "box": "box", "tub": "tub",
              "carton": "carton", "pouch": "pouch", "container": "container", "package": "package",
              "packet": "packet", "pack": "package", "block": "package", "tray": "package", "clamshell": "package",
              "wedge": "package", "roll": "package", "loaf": "package", "canister": "container", "cup": "container",
              "jug": "bottle", "tin": "can", "envelope": "packet"}
_PACK_UNIT = {"fl oz": "fl oz", "oz": "oz", "lb": "lb", "lbs": "lb", "g": "g", "kg": "kg", "ml": "ml", "l": "l",
              "gal": "gallon", "qt": "quart", "pt": "pint"}
_PACK_SIZE = re.compile(r"^(~)?\s*(\d+ \d+/\d+|\d+/\d+|\d+(?:\.\d+)?)(\s*-\s*\d+(?:\.\d+)?)?\s*-?\s*"
                        r"(fl oz|oz|lbs?|kg|g|ml|l|gal|qt|pt)\b\.?\s*(.*)$", re.I)
_PACK_COUNT = re.compile(r"^(~)?\s*(\d+)\s*-?\s*(?:count|ct)\b\s*(.*)$", re.I)
# A variant word in an option ('(dry)', 'frozen bag') that the ingredient doesn't say: not that one.
_PACK_FORMS = {"frozen", "canned", "fresh", "dry", "dried", "instant", "mix", "shredded", "grated", "minced",
               "sliced", "refrigerated", "warehouse", "concentrate", "powder"}
_COUNTISH = {"", "each", "whole", "large", "medium", "small", "piece", "count"}
# The recipe's form of a food goes on the list: 'broccoli florets, frozen' is bought as frozen broccoli florets.
_BUY_FORM = re.compile(r"(?<!\bif )(?<!\bor )\b(frozen|canned|fresh)\b(?! or\b)", re.I)


def _buy_name(need: dict) -> str:
    """The grocery name: the ingredient, with frozen / canned / fresh when the recipe says so only in a note
    ('broccoli florets (frozen)', prep 'frozen, thawed'). A can in the unit already says canned."""
    name, i = need["name"], need.get("row") or {}
    said = [m.group(1).lower() for m in _BUY_FORM.finditer(f"{i.get('item') or ''}, {i.get('prep') or ''}")]
    have = set(re.findall(r"[a-z]+", name.lower()))
    add = [w for w in dict.fromkeys(said) if w not in have and not (w == "canned" and _container(i.get("unit")) == "can")]
    if "frozen" in add and "fresh" in add:  # 'fresh or frozen' either way: say neither
        add = [w for w in add if w not in ("frozen", "fresh")]
    return " ".join([*add, name])


def _pack_option(text: str, pos: int) -> Optional[dict]:
    """One package option ('2 lb bag', '~1-2.5 oz jar', '10 count (~17 oz)') -> its size; None if it isn't one."""
    text = re.sub(r"(\d)\s*½", r"\1 1/2", (text or "").replace("½", "1/2")).strip()
    quals: set = set()
    for par in re.findall(r"\(([^)]*)\)", text):  # '(dry)' is a variant, '(~17 oz)' only a size note
        if not re.search(r"\d", par):
            quals |= set(_words(par))
    bare = re.sub(r"\s*\([^)]*\)", "", text).strip()
    m = _PACK_SIZE.match(bare)
    if m:
        rest = _words(m.group(5))
        cont = next((_PACK_CONT[w] for w in rest if w in _PACK_CONT), "")
        unit = _PACK_UNIT.get(m.group(4).lower())
        if not cont or not unit:
            return None
        t = _term(f"1 × {m.group(2)} {unit} {cont}")
        if not t or not t.get("inner"):
            return None
        return {"key": t["key"], "amt": t["f"], "term": t, "cont": cont, "approx": bool(m.group(1) or m.group(3)),
                "words": set(rest) - set(_PACK_CONT) | quals, "quals": quals, "pos": pos}
    m = _PACK_COUNT.match(bare)
    if m and int(m.group(2)) > 1:
        rest = _words(m.group(3))
        return {"key": "n", "amt": float(m.group(2)), "term": None, "cont": "package", "approx": bool(m.group(1)),
                "words": set(rest) - set(_PACK_CONT) | quals, "quals": quals, "pos": pos}
    return None


def _pack_options(con, name: str, food: Optional[dict]) -> list[dict]:
    texts = []
    u = _use_of(con, name)
    if u and u["size"]:  # what this household bought before: '1 × 4 oz jar'
        texts.append(re.sub(r"^\s*1\s*×\s*", "", u["size"]))
    if food and food.get("edited") and food.get("package"):
        texts += re.split(r"\s*[·•\u00b7]\s*", food["package"])
    texts += re.split(r"\s*·\s*", packages.typical(name))
    if food and not food.get("edited") and food.get("package"):
        texts += re.split(r"\s*[·•\u00b7]\s*", food["package"])
    out, seen = [], set()
    for i, x in enumerate(texts):
        o = _pack_option(x, i)
        if o and (o["key"], round(o["amt"], 2), o["cont"]) not in seen:
            seen.add((o["key"], round(o["amt"], 2), o["cont"]))
            o["own"] = bool(u and u["size"]) and i == 0
            out.append(o)
    return out


class _Packer:
    """Rounds what a food's meals need ('1 cup', '1 cup + 8 oz') up to store packages, for one grocery name."""

    def __init__(self, con, name: str, row: Optional[dict] = None):
        self.name = name
        self.foods = _match_foods(name, (row or {}).get("prep", ""), (row or {}).get("unit", ""))
        self.opts = _pack_options(con, name, self.foods[0] if self.foods else None)
        u = _use_of(con, name)
        self.g_tsp = u["g_per_tsp"] if u and u["g_per_tsp"] else None
        self.words = set(_words(name)) | set(_words((row or {}).get("prep", ""))) | set(_words((row or {}).get("variety", "")))

    def _grams(self, t: dict, text: str) -> Optional[float]:
        if t["key"] == "wt":
            return t["amt"]
        if t["key"] == "vol" and self.g_tsp:
            return t["amt"] * self.g_tsp
        m = _NUM.match(text)
        for f in self.foods:
            g = _grams(m.group(1), m.group(2), f) if m else None
            if g:
                return g
        return None

    def _in(self, o: dict, need: str) -> Optional[float]:
        """The need in the option's unit (grams, teaspoons, pieces); None if a part can't be compared."""
        total = 0.0
        for part in (need or "").split(" + "):
            part = part.strip()
            t = _term(part)
            if not t or t.get("inner") or t["key"] in _CONTAINERS or _container(t["word"]):
                return None  # no amount, or already a can / jar: nothing to round
            if t["key"] == o["key"]:
                total += t["amt"]
                continue
            count = t["key"] in _COUNTISH or set(_words(t["key"])) <= self.words
            if o["key"] == "n" and count:
                total += t["amt"]
                continue
            g = self._grams(t, part)
            if g is None:
                return None
            if o["key"] == "wt":
                total += g
            elif o["key"] == "vol" and self.g_tsp:
                total += g / self.g_tsp
            elif o["key"] == "n" and self.foods:  # grams -> pieces through a piece's weight
                one_g = next((x for f in self.foods if (x := _grams("1", "", f))), None)
                if not one_g:
                    return None
                total += g / one_g
            else:
                return None
        return total or None

    def qty(self, need: str) -> Optional[str]:
        """'1 cup' of rice -> '1 × 2 lb bag'; None = list the exact amount."""
        best = None
        for o in self.opts:
            amt = self._in(o, need)
            if not amt:
                continue
            n = max(1, -int(-(amt / o["amt"] - 1e-6) // 1))
            if o["approx"] and n > 1:
                continue
            hit = len(o["words"] & self.words)
            miss = len({w for w in o["words"] if w in _PACK_FORMS} - self.words) + len(o["quals"] - self.words - _PACK_FORMS)
            key = (miss - 2 * hit - o.get("own", False), n, o["approx"], n * o["amt"], o["pos"])
            if best is None or key < best[0]:
                best = (key, o, n)
        if not best:
            return None
        _, o, n = best
        if o["key"] == "n":  # the count goes to the note: '1 package', '10 count'
            return f"{n} pack{'s' if n > 1 else ''} ({int(o['amt'])} count)"
        if o["approx"]:
            return f"1 {o['cont']}"
        return _fmt_term(o["term"], o["term"]["f"] * n)


def _need_key(need: dict) -> str:
    """The ingredient itself, whatever the amount: what the Plan it sheet's ticks go by (`skip`)."""
    return item_key(need["name"]) or need["name"].lower()


def _skips(skip) -> set:
    """POST /api/plan's `skip`: ingredient keys; 'have:<key>' or 'buy:<key>' is only that side of one the kitchen has a
    part of. Any other shape is no skip."""
    return {x.strip().lower() for x in skip if isinstance(x, str)} if isinstance(skip, (list, tuple, set)) else set()


def _held_why(con, need: dict, plan_id: Optional[int]) -> str:
    """'Your 2 are saved for Thu Egg fried rice': why something the kitchen has still has to be bought. '' when that isn't
    because of other meals."""
    total, held, unit, meals = {}, {}, {}, {}
    rv, ra = _rvis()
    for it in _stock_for(con, need, plan_id):
        for t in _terms(it["qty"]):
            total[t["key"]] = total.get(t["key"], 0.0) + t["amt"]
            unit.setdefault(t["key"], t)
        for t in it["held"]:
            held[t["key"]] = held.get(t["key"], 0.0) + t["amt"]
        for m in rows(con.execute(
                f"SELECT p.id, p.date, r.title FROM plan_use u JOIN plan p ON p.id=u.plan_id LEFT JOIN recipes r ON r.id=p.recipe_id AND {rv} "
                "WHERE u.fridge_id=? AND p.made_at IS NULL AND u.plan_id<>? AND u.qty<>'' ORDER BY p.date, p.id", (*ra, it["id"], plan_id or 0))):
            meals[m["id"]] = m
    key = next((k for k in unit if held.get(k)), None)
    if key is None or not meals:
        return ""
    names = []
    for m in sorted(meals.values(), key=lambda m: (m["date"], m["id"])):
        try:
            d = date.fromisoformat(m["date"][:10])
            day = f"{d:%a}" if 0 <= (d - date.today()).days < 7 else f"{d:%b} {d.day}"
        except ValueError:
            day = ""
        names.append(f"{day} {m['title']}".strip() if m["title"] else f"a meal on {day}" if day else "another meal")
    who = " and ".join(names) if len(names) < 3 else f"{names[0]} and {len(names) - 1} other meals"
    has, n = _fmt_left(unit[key], total[key]), min(held[key], total[key])
    said = has if _tiny(unit[key], total[key] - n) else f"{_fmt_left(unit[key], n)} of your {has}"
    m = _NUM.match(said)
    return f"{'Your ' if said == has else ''}{said} {'are' if m and _num(m.group(1)) > 1 else 'is'} saved for {who}"


def _shop(con, rid: int, servings: Optional[float], plan_id: Optional[int] = None, mods=None, skip=(),
          lines: Optional[dict] = None) -> dict:
    """Choose a meal: set aside what the fridge has (for a planned meal) and list the rest to buy, except what the person
    unticked (`skip`, see _skips). lines = {'have': {}, 'buy': {}} is filled in with what it did per ingredient."""
    r = _full_recipe(con, rid)
    factor = float(servings or r["servings"] or 1) / float(r["servings"] or 1)
    buy, from_fridge, skip, left = [], [], _skips(skip), []
    for need in _needs(r, factor, mods):
        key, t = _need_key(need), need["term"]
        picks, missing = _take(con, need)  # counts this meal's own set-asides too (same item twice)
        if picks and lines is not None:
            line = lines["have"].setdefault(key, {"key": key, "item": need["name"], "qty": ""})
            line["qty"] = merge_qty(line["qty"], _fmt_term(t, t["amt"] - missing) if t else "")
        if picks and skip & {key, f"have:{key}"}:
            picks = []
            if missing <= 0 or skip & {key, f"buy:{key}"}:  # (else the part that is bought gets used)
                left.append(key)
        if picks:
            from_fridge.append(need["name"])
        if plan_id:
            for it, pt, amt in picks:
                _insert(con, "plan_use", {"plan_id": plan_id, "fridge_id": it["id"], "qty": _fmt_term(pt, amt) if pt else ""})
        if missing > 0 and not skip & {key, f"buy:{key}"}:
            exact = _fmt_term(t, missing) if t else ""
            # bought in store packages where the size is known ('1 × 2 lb bag'), else this exact amount
            buy.append({"name": _buy_name(need), "recipe_id": rid, "variety": need["variety"], "qty": exact,
                        "need": exact, "row": need["row"]})
            if lines is not None:
                line = lines["buy"].setdefault(key, {"key": key, "item": buy[-1]["name"], "qty": "", "list_qty": "",
                                                     "why": _held_why(con, need, plan_id)})
                line["qty"] = merge_qty(line["qty"], exact)
                buy[-1]["line"] = line
    res = _grocery_add(con, buy)
    for it in buy if lines is not None else ():
        it["line"]["list_qty"] = merge_qty(it["line"]["list_qty"], it["link_qty"])
    if plan_id:
        con.execute("UPDATE plan SET shopped=1, skip=? WHERE id=?", (json.dumps(sorted(set(left))) if left else "", plan_id))
        # Remember what this meal put on the list, so taking it off the plan can take it back (_unshop).
        added = set(res["added"])
        for it, gid in zip(buy, res["ids"]):  # one id per item, in order (every name here is non-empty)
            con.execute("INSERT INTO grocery_plan(grocery_id, plan_id, qty, added, need) VALUES(?, ?, ?, ?, ?)",
                        (gid, plan_id, it["link_qty"], int(gid in added), it["link_need"]))
    return {**res, "from_fridge": from_fridge}


def _unshop(con, plan_id: int) -> dict:
    """A planned meal is off: take what it put on the grocery list back off. Ticked rows (bought) stay.
    A row other meals or a manual add also wanted only loses this meal's amount."""
    removed, reduced = [], []
    links = rows(con.execute(
        "SELECT l.* FROM grocery_plan l JOIN grocery g ON g.id=l.grocery_id "
        "WHERE l.plan_id=? AND g.checked=0 AND g.household_id=? ORDER BY l.id", (plan_id, gh())))
    for link in links:
        g = one(con.execute("SELECT * FROM grocery WHERE id=?", (link["grocery_id"],)))
        if not g:  # an earlier link of this meal already removed it
            continue
        others = con.execute("SELECT COUNT(*) FROM grocery_plan WHERE grocery_id=? AND plan_id<>?",
                             (g["id"], plan_id)).fetchone()[0]
        packer = None
        if link.get("need") and g.get("need"):  # bought in packages: the packages for what the rest still need
            try:
                packer = _Packer(con, g["name"])
            except Exception:
                packer = None
        if packer:
            if _pack_qty(packer, g["need"])[0] == (g["qty"] or ""):
                left = unmerge_qty(g["need"], link["need"])[0]
                if not left and not others and link["added"]:
                    con.execute("DELETE FROM grocery WHERE id=?", (g["id"],))
                    removed.append(g["name"])
                else:
                    q, qnote = _pack_qty(packer, left) if left else ("", "")
                    con.execute("UPDATE grocery SET qty=?, need=? WHERE id=?", (q or g["qty"], left, g["id"]))
                    if q and re.search(r"\d+ count\b", g["note"] or ""):
                        con.execute("UPDATE grocery SET note=? WHERE id=?", (_count_note(g["note"], qnote), g["id"]))
                    if q != g["qty"]:
                        reduced.append(g["name"])
                    if link["added"] and others:
                        con.execute("UPDATE grocery_plan SET added=1 WHERE id=(SELECT MIN(id) FROM grocery_plan "
                                    "WHERE grocery_id=? AND plan_id<>?)", (g["id"], plan_id))
                con.execute("DELETE FROM grocery_plan WHERE id=?", (link["id"],))
                continue
        qty, hit = unmerge_qty(g["qty"], link["qty"])
        # Delete only a row this meal created and nothing else has added to since.
        if not others and link["added"] and (not qty if hit else (g["qty"] or "") == (link["qty"] or "")):
            con.execute("DELETE FROM grocery WHERE id=?", (g["id"],))
            removed.append(g["name"])
        else:
            if hit:
                con.execute("UPDATE grocery SET qty=? WHERE id=?", (qty, g["id"]))
                reduced.append(g["name"])
            if link.get("need") and g.get("need"):
                con.execute("UPDATE grocery SET need=? WHERE id=?", (unmerge_qty(g["need"], link["need"])[0], g["id"]))
            if link["added"] and others:  # the row is now the next meal's to remove
                con.execute("UPDATE grocery_plan SET added=1 WHERE id=(SELECT MIN(id) FROM grocery_plan "
                            "WHERE grocery_id=? AND plan_id<>?)", (g["id"], plan_id))
        con.execute("DELETE FROM grocery_plan WHERE id=?", (link["id"],))
    return {"removed": removed, "reduced": sorted(set(reduced) - set(removed))}


def _deduct(con, cur: dict, t: dict, amt: float) -> bool:
    """Take amt (in t's unit) off kitchen row cur; the row goes when nothing is left (returns True)."""
    rest, left = [], amt
    for part in (cur["qty"] or "").split(" + "):
        x = _term(part)
        if x and x["key"] == t["key"] and left > 0:
            d = min(x["amt"], left)
            left -= d
            if not _tiny(x, x["amt"] - d):
                rest.append(_fmt_left(x, x["amt"] - d))
        elif part.strip():
            rest.append(part.strip())
    if rest:
        con.execute("UPDATE fridge SET qty=? WHERE id=?", (" + ".join(rest), cur["id"]))
        _open_on_use(con, cur)
        return False
    con.execute("DELETE FROM fridge WHERE id=?", (cur["id"],))
    return True


def _consume(con, rid: int, servings: Optional[float], plan_id: Optional[int] = None, mods=None, exact: bool = False) -> dict:
    """Made it: take what the meal used out of the fridge (skipped items stay, swapped ones are used instead).
    A planned meal follows the changes it was planned with unless others are given (the recipe page sends {} when nothing was
    changed there; exact = these are the changes, also when there are none), and leaves alone what it was told not to save
    from the kitchen (plan.skip). Returns the old rows so it can be undone."""
    r = _full_recipe(con, rid)
    factor = float(servings or r["servings"] or 1) / float(r["servings"] or 1)
    p = one(con.execute("SELECT mods, skip FROM plan WHERE id=?", (plan_id,))) if plan_id else None
    mods, skip = (p["mods"] if p and not exact and not _parse_mods(mods) else mods), _skips(parseJSON(p["skip"])) if p and p["skip"] else set()
    before: dict[int, dict] = {}
    used, gone = [], []  # gone = rows it used up
    for need in _needs(r, factor, mods):
        if _need_key(need) in skip:
            continue
        picks, _ = _take(con, need, plan_id)
        for it, t, amt in picks:
            cur = one(con.execute("SELECT * FROM fridge WHERE id=? AND household_id=?", (it["id"], kh())))
            if not cur:
                continue
            before.setdefault(cur["id"], dict(cur))
            if t is None:  # amount unknown: fridge/freezer food is gone, pantry staples stay
                if cur["location"] != "pantry":
                    con.execute("DELETE FROM fridge WHERE id=?", (cur["id"],))
                    used.append(cur["name"])
                    gone.append(cur)
                continue
            if _deduct(con, cur, t, amt):
                gone.append(cur)
            used.append(cur["name"])
    uses = rows(con.execute("SELECT * FROM plan_use WHERE plan_id=?", (plan_id,))) if plan_id else []
    if plan_id:
        con.execute("DELETE FROM plan_use WHERE plan_id=?", (plan_id,))
        con.execute("UPDATE plan SET made_at=? WHERE id=?", (now(), plan_id))
    low = _list_used_up(con, gone)
    return {"used": sorted(set(used)), "undo": {"plan_id": plan_id, "fridge": list(before.values()), "uses": uses,
                                                **({"low": low} if low else {})}}


@app.post("/api/recipes/{rid}/shop", dependencies=auth,
          summary="Add what a recipe needs to the grocery list, skipping what the fridge has")
def recipe_shop(rid: int, request: Request, body: dict | None = None):
    body = body or {}
    with db(True) as con:
        _seen_recipe(con, rid)
        return _shop(con, rid, body.get("servings"), mods=body["mods"] if "mods" in body else _start_mods(con, _me(request), rid))


@app.post("/api/recipes/{rid}/made", dependencies=auth, summary="Made it (not planned): take the ingredients out of the fridge")
def recipe_made(rid: int, request: Request, body: dict | None = None):
    body = body or {}
    with db(True) as con:
        _seen_recipe(con, rid)
        return _consume(con, rid, body.get("servings"), mods=body["mods"] if "mods" in body else _start_mods(con, _me(request), rid))


@app.post("/api/recipes/{rid}/mods/preview", dependencies=auth,
          summary="Calories and macros of servings of a recipe with skips, swaps and extras")
def mods_preview(rid: int, body: dict | None = None):
    body = body or {}
    sv = float(body.get("servings") or 1)
    with db() as con:
        _full_recipe(con, rid)  # 404 if gone
        base = _recipe_nutrition(con, rid, sv)
        total = _recipe_nutrition(con, rid, sv, body.get("mods"))
        missed = mods_delta(_full_recipe(con, rid), body.get("mods"), sv)["missed"] if _parse_mods(body.get("mods")) else []
    return {"base": base, "total": total, "missed": missed, "mods": _parse_mods(body.get("mods"))}


SWAP_ALIAS = {"mayo": "mayonnaise", "parm": "parmesan", "catsup": "ketchup", "scallion": "green onion"}


def _swap_words(name: str) -> set:
    return set(" ".join(SWAP_ALIAS.get(w, w) for w in item_key(name).split()).split())


@app.get("/api/recipes/{rid}/swaps", dependencies=auth,
         summary="Per ingredient: kitchen items that could stand in for it (light mayo for mayonnaise)")
def recipe_swaps(rid: int):
    with db() as con:
        r = _full_recipe(con, rid)
        fridge = rows(con.execute("SELECT id, name, qty, location, expires_at FROM fridge WHERE household_id=? AND meal=0 "
                                  "ORDER BY expires_at IS NULL, expires_at, id", (kh(),)))
    out = []
    for i in r["ingredients"]:
        if i.get("is_alt") or not clean_item(i["item"]):
            continue
        a = _swap_words(i["item"])
        like = [f for f in fridge if not same_food(f["name"], i["item"])
                and (b := _swap_words(f["name"])) and a and (a <= b or b <= a)]
        out.append({"key": _ing_key(i["item"]), "item": i["item"], "kitchen": like})
    return out


@app.get("/api/recipes/{rid}/usual", dependencies=auth, summary="A person's usual changes to this recipe")
def get_usual(rid: int, profile_id: int, request: Request):
    with db_snap() as con:
        _need_visible(con, profile_id, "diary", "food diary")
        row = one(con.execute("SELECT mods FROM recipe_usual WHERE profile_id=? AND recipe_id=?", (profile_id, rid)))
        usual = _parse_mods(row and row["mods"])
        if _me(request) != profile_id:  # someone else's: what they always use is theirs alone
            usual.pop("own", None)
            return {"mods": usual}
        return {"mods": _start_mods(con, profile_id, rid), "usual": usual}


@app.put("/api/recipes/{rid}/usual", dependencies=auth, summary="Save (or clear, with no changes) my usual changes, or those of someone without the app")
def put_usual(rid: int, body: dict, request: Request):
    m = _parse_mods(body.get("mods"))
    with db(True) as con:
        pid = _act_for(con, request, body.get("profile_id"))
        r = _full_recipe(con, rid)
        # What only comes from an always choice isn't this recipe's usual, and "the recipe's own" says something only
        # where one would be used
        m["swap"] = {k: s for k, s in m.get("swap", {}).items() if not s.get("always")}
        m["own"] = [k for k in m.get("own", []) if k in _always_for(con, pid, r)] if m.get("own") else []
        m = {k: v for k, v in m.items() if v}
        m = json.dumps(m) if m else ""
        if m:
            con.execute("INSERT OR REPLACE INTO recipe_usual(profile_id, recipe_id, mods) VALUES(?,?,?)", (pid, rid, m))
        else:
            con.execute("DELETE FROM recipe_usual WHERE profile_id=? AND recipe_id=?", (pid, rid))
    return {"ok": True}


def _always_list(con, pid: int) -> list[dict]:
    """What a person always uses, in the groups' order; a choice the app no longer has is left out."""
    mine = {x["grp"]: x["choice"] for x in con.execute("SELECT grp, choice FROM swap_always WHERE profile_id=?", (pid,))}
    return [{"group": g, "group_label": v["label"], "choice": mine[g], "label": swaps.CHOICES[f"{g}/{mine[g]}"]["label"]}
            for g, v in swaps.GROUPS.items() if f"{g}/{mine.get(g)}" in swaps.CHOICES]


@app.get("/api/swaps/always", dependencies=auth, summary="What I always use (oat milk for milk), for every recipe that offers it")
def get_always(request: Request):
    pid = _require_me(request)
    with db() as con:
        return {"always": _always_list(con, pid)}


@app.put("/api/swaps/always", dependencies=auth, summary="Always use a choice for its group; an empty choice stops it")
def put_always(body: dict, request: Request):
    pid = _require_me(request, body.get("profile_id") or None)
    g, c = str(body.get("group") or ""), str(body.get("choice") or "")
    if g not in swaps.GROUPS or c and f"{g}/{c}" not in swaps.CHOICES or g == "egg":
        raise HTTPException(400, "That isn't one of the choices.")
    with db(True) as con:
        if c:
            con.execute("INSERT OR REPLACE INTO swap_always(profile_id, grp, choice, created_at) VALUES(?,?,?,?)", (pid, g, c, now()))
        else:
            con.execute("DELETE FROM swap_always WHERE profile_id=? AND grp=?", (pid, g))
        return {"always": _always_list(con, pid)}


@app.post("/api/made/undo", dependencies=auth,
          summary="Undo 'made it': put the fridge rows and set-asides back; {made: id} takes back all that POST /api/made did")
def made_undo(body: dict, request: Request):
    u = body.get("undo") or body
    with db(True) as con:
        if u.get("made"):
            return _undo_made(con, _require_me(request), u["made"])
        for f in u.get("fridge") or []:
            f = _clean(f, FRIDGE_COLS | {"id", "kind", "purchased_at", "expires_manual", "frozen_at", "aisle", "recipe_id"})
            if one(con.execute("SELECT id FROM fridge WHERE id=? AND household_id=?", (f["id"], kh()))):
                if "opened_at" in f:  # using some had opened it: sealed again, with its old date
                    con.execute("UPDATE fridge SET qty=?, opened_at=?, expires_at=? WHERE id=?",
                                (f.get("qty") or "", f["opened_at"], f.get("expires_at"), f["id"]))
                else:
                    con.execute("UPDATE fridge SET qty=? WHERE id=?", (f.get("qty") or "", f["id"]))
            else:
                _restore_fridge_row(con, f)
        pid = u.get("plan_id")
        if pid and one(con.execute("SELECT id FROM plan WHERE id=? AND household_id=?", (pid, hh()))):
            con.execute("UPDATE plan SET made_at=NULL WHERE id=?", (pid,))
            for x in u.get("uses") or []:
                if one(con.execute("SELECT id FROM fridge WHERE id=? AND household_id=?", (x["fridge_id"], kh()))):
                    _insert(con, "plan_use", {"plan_id": pid, "fridge_id": x["fridge_id"], "qty": x.get("qty") or ""})
        if isinstance(u.get("low"), dict):
            _undo_low(con, u["low"])
    return {"ok": True}


# ---------------------------------------------------------------- made it: who ate it
# Made it on a meal that is cooked asks who ate it (GET /api/made/who fills the sheet in) and does everything in one
# transaction (POST /api/made): the kitchen loses the whole recipe once; the cook's servings and those of people without the
# app go in their diaries; people with the app only get an offer to log it themselves (made_offer: nobody writes their
# diary); guests' servings go nowhere; what is left becomes one kitchen meal. Whether somebody has the app is looked up
# here, not taken from the request: they may have got it while the sheet was open.

OFFER_ENDS = 4  # o'clock the next morning: a late dinner can still be logged after midnight
SLOTS = ("Breakfast", "Lunch", "Dinner", "Snack", "Drinks")


def _amount(v, most: float = 200) -> float:
    """A number of servings from a request."""
    try:
        n = float(v) if not isinstance(v, bool) else -1.0
    except (TypeError, ValueError):
        n = -1.0
    if not 0 <= n <= most:  # (not a number is neither)
        raise HTTPException(400, "Check the servings.")
    return round(n, 2)


def _cooked(con, plan_id, recipe_id, servings) -> tuple[Optional[dict], dict, float]:
    """(the planned meal or None, the recipe, how many servings were made: the plan's, unless another number is given)"""
    p = _own(con, "plan", plan_id, "plan") if plan_id else None
    if p and (p["leftover"] or not p["recipe_id"]) or not p and not recipe_id:
        raise HTTPException(400, "Which recipe?")
    try:
        r = _seen_recipe(con, p["recipe_id"] if p else recipe_id)
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(400, "Which recipe?")
    return p, r, _amount(servings or p and p["servings"] or r["servings"] or 1)


def _kept_already(con, rid: int) -> float:
    """Servings of this recipe put in the kitchen today as a meal ("Keep some") that no Made it has counted yet: they are
    part of what was made just now. A container counts as one."""
    since, own = min(date.today().isoformat(), (datetime.now() - timedelta(hours=6)).isoformat(timespec="seconds")), set()
    for m in rows(con.execute("SELECT created_at, did FROM made WHERE household_id=? AND recipe_id=? AND undone_at IS NULL", (hh(), rid))):
        since = max(since, m["created_at"])
        own.add(((parseJSON(m["did"]) or {}).get("left") or {}).get("id"))
    n = 0.0
    for f in rows(con.execute("SELECT id, qty FROM fridge WHERE household_id=? AND meal=1 AND recipe_id=? AND purchased_at>?",
                              (kh(), rid, since))):
        t = _term(f["qty"]) if f["id"] not in own else None
        n += t["amt"] / t["f"] if t and t["key"] not in ("wt", "vol") else 0
    return round(n, 2)


@app.get("/api/made/who", dependencies=auth,
         summary="For the Who ate it sheet: the household, the asking person first, with the servings each starts at")
def made_who(request: Request, plan_id: Optional[int] = None, recipe_id: Optional[int] = None,
             servings: Optional[float] = None, day: str = ""):
    """The cook starts at 1; the others at what they had last time, 1 when that isn't known or they keep their diary to
    themselves; nobody at more than what is left of it. logged = the servings of it in their diary that day already: they start
    at those, and the app sends only what comes on top. kept = what is in the kitchen already (_kept_already): not left again."""
    me, out = _require_me(request), []
    with db_snap() as con:
        p, r, made = _cooked(con, plan_id, recipe_id, servings)
        if p and p["made_at"]:
            return {"already": True}
        day = min(_iso_day(day), p["date"][:10]) if p else _iso_day(day)
        kept = _kept_already(con, r["id"])
        seen, left = set(_visible(con, "diary")), max(0, round(made - kept, 2))
        for q in rows(con.execute("SELECT id, name, account_id FROM profiles WHERE household_id=? ORDER BY id<>?, id", (hh(), me))):
            last, logged = None, 0
            if q["id"] in seen:
                last = one(con.execute("SELECT servings FROM diary WHERE profile_id=? AND recipe_id=? ORDER BY date DESC, id DESC "
                                       "LIMIT 1", (q["id"], r["id"])))
                logged = round(con.execute("SELECT COALESCE(SUM(servings), 0) FROM diary WHERE profile_id=? AND recipe_id=? AND date=?",
                                           (q["id"], r["id"], day)).fetchone()[0], 2)
            n = logged or (1.0 if q["id"] == me or not last else max(0.5, round(float(last["servings"] or 1) * 2) / 2))
            n = min(n, left)
            left = round(left - n, 2)
            out.append({"id": q["id"], "name": q["name"], "me": q["id"] == me, "app": q["account_id"] is not None,
                        "servings": n, "logged": logged})
    return {"title": r["title"], "servings": made, "date": day, "kept": kept, "people": out}


def _log_made(con, pid: int, day: str, slot: str, r: dict, n: float, mods) -> int:
    """n servings of recipe r in a diary, as Log food puts them there."""
    m = _mods_json(mods)
    data = {"profile_id": pid, "date": day, "slot": slot, "recipe_id": r["id"], "servings": n, "mods": m, "text": r["title"],
            "created_at": now(), **_recipe_nutrition(con, r["id"], n, m)}
    _diary_sugar(con, data)
    return _insert(con, "diary", data)


def _made_answer(con, m: dict) -> dict:
    """What a Made it did, in numbers and names the app can say."""
    did = parseJSON(m["did"]) or {}
    names = {q["id"]: q["name"] for q in rows(con.execute("SELECT id, name FROM profiles WHERE household_id=?", (hh(),)))}
    return {"id": m["id"], "undone": bool(m["undone_at"]), "date": m["date"], "used": did.get("used", 0),
            "logged": [{"id": x["p"], "name": names.get(x["p"], ""), "me": x["p"] == m["profile_id"], "servings": x["n"]}
                       for x in did.get("logged", [])],
            "offered": [names[o["profile_id"]] for o in rows(con.execute(
                "SELECT profile_id FROM made_offer WHERE made_id=? ORDER BY profile_id", (m["id"],))) if o["profile_id"] in names],
            "left": did.get("left")}


@app.post("/api/made", dependencies=auth,
          summary="Made it, and who ate it: {key, plan_id or recipe_id + servings, mods, exact, date, slot, who: [{id, servings}], "
                  "guests, leftovers: {servings, location, stored, note}}. The same key again does nothing twice")
def made_it(body: dict, request: Request):
    me, key = _require_me(request), str(body.get("key") or "")
    if not 8 <= len(key) <= 64:
        raise HTTPException(400, "key needed")
    lo = body.get("leftovers") if isinstance(body.get("leftovers"), dict) else {}
    left = _amount(lo.get("servings") or 0)
    _amount(body.get("guests") or 0)  # only asked to work out what is left: nothing about guests is kept
    who: dict[int, float] = {}
    for w in body.get("who") or []:
        try:
            pid = int(w["id"])
        except (TypeError, ValueError, KeyError):
            raise HTTPException(400, "Who?")
        if pid in who:
            raise HTTPException(400, "Somebody is in that list twice.")
        who[pid] = _amount(w.get("servings"))
    today = _iso_day(body.get("date"))
    if today > (date.today() + timedelta(days=1)).isoformat():
        raise HTTPException(400, "That day isn't here yet.")
    with db(True) as con:
        _old_made(con)
        old = one(con.execute("SELECT * FROM made WHERE household_id=? AND key=?", (hh(), key)))
        if old:
            if old["profile_id"] != me:
                raise HTTPException(409, "Try that again.")
            return {**_made_answer(con, old), "again": True}
        p, r, made = _cooked(con, body.get("plan_id"), body.get("recipe_id"), body.get("servings"))
        if p and p["made_at"]:
            return {"already": True}
        people = {q["id"]: q for q in rows(con.execute("SELECT id, account_id FROM profiles WHERE household_id=?", (hh(),)))}
        if set(who) - set(people):
            raise HTTPException(409, "Somebody in that list isn't in your household any more. Try again.")
        given = _parse_mods(body.get("mods"))
        if p:
            mods = body.get("mods") if given or body.get("exact") else p["mods"]
        else:
            mods = body.get("mods") if "mods" in body else _start_mods(con, me, r["id"])
        mine = mods if not p or body.get("exact") or _parse_mods(mods) else _start_mods(con, me, r["id"])
        pot = {k: v for k, v in _parse_mods(mods).items() if k in ("skip", "swap")}  # an extra is on the cook's own plate
        res = _consume(con, r["id"], made, p and p["id"], mods, True)
        u = res["undo"]
        did: dict = {"used": len(res["used"]), "kitchen": kh(), "uses": u["uses"], "low": u.get("low") or {},
                     "fridge": [{"was": f, "now": _hash(con, "fridge", f["id"])} for f in u["fridge"]],  # (before a new row can get a used-up one's id)
                     "made_at": one(con.execute("SELECT made_at FROM plan WHERE id=?", (p["id"],)))["made_at"] if p else None,
                     "logged": [], "left": None}
        day = min(p["date"][:10], today) if p else today
        slot = next((s for s in (p and p["slot"], body.get("slot")) if s in SLOTS), "Dinner")
        mid = _insert(con, "made", {"household_id": hh(), "key": key, "profile_id": me, "recipe_id": r["id"], "plan_id": p and p["id"],
                                    "date": day, "slot": slot, "mods": _mods_json(pot), "created_at": now()})
        for pid, n in who.items():
            if not n:
                continue
            if pid != me and people[pid]["account_id"] is not None:
                con.execute("INSERT INTO made_offer(made_id, profile_id, servings) VALUES(?,?,?)", (mid, pid, n))
                continue
            did_ = _log_made(con, pid, day, slot, r, n, mine if pid == me else _start_mods(con, pid, r["id"]) or pot)
            did["logged"].append({"d": did_, "p": pid, "n": n, "now": _hash(con, "diary", did_)})
        if left:
            fid = _stock(con, r["title"], f"{_fmt(left)} serving{'' if left <= 1 else 's'}", "", r["id"], str(lo.get("note") or "").strip()[:200],
                         lo.get("location") if lo.get("location") in ("fridge", "freezer") else "fridge", True,
                         stored=str(lo.get("stored") or ""))
            f = one(con.execute("SELECT qty, location FROM fridge WHERE id=?", (fid,)))
            did["left"] = {"id": fid, **f, "now": _hash(con, "fridge", fid)}
        con.execute("UPDATE made SET did=? WHERE id=?", (json.dumps(did), mid))
        return _made_answer(con, one(con.execute("SELECT * FROM made WHERE id=?", (mid,))))


def _undo_made(con, me: int, mid) -> dict:
    """Take back what a Made it of this person did: diary entries, offers, leftovers, kitchen, plan and grocery list. What
    somebody changed since stays as it is now (`kept` says what, in words). Somebody with the app who logged it from the
    offer keeps their entry, and nobody is told. Doing it twice does nothing more."""
    m = one(con.execute("SELECT * FROM made WHERE id=? AND household_id=? AND profile_id=?", (mid, hh(), me)))
    if not m:
        raise HTTPException(404, "That can't be taken back any more.")
    if m["undone_at"]:
        return {"ok": True, "kept": []}
    did, kept = parseJSON(m["did"]) or {}, []
    for x in did.get("logged", []):
        q = one(con.execute("SELECT name, account_id FROM profiles WHERE id=? AND household_id=?", (x["p"], hh())))
        d = q and one(con.execute("SELECT profile_id, recipe_id FROM diary WHERE id=?", (x["d"],)))
        if q and x["p"] != me and q["account_id"] is not None:
            kept.append(f"{q['name']}'s diary")  # they have the app now: said without looking what is in it
        elif not d or (d["profile_id"], d["recipe_id"]) != (x["p"], m["recipe_id"]):
            pass  # taken out already
        elif _hash(con, "diary", x["d"]) != x["now"]:
            kept.append("your diary" if x["p"] == me else f"{q['name']}'s diary")
        else:
            con.execute("DELETE FROM diary WHERE id=?", (x["d"],))
    con.execute("DELETE FROM made_offer WHERE made_id=?", (mid,))
    same_kitchen, ids = did.get("kitchen") == kh(), {}
    left = did.get("left")
    if left and same_kitchen and (now_ := _hash(con, "fridge", left["id"])):
        if now_ == left["now"] and not one(con.execute("SELECT id FROM plan_use WHERE fridge_id=?", (left["id"],))):
            con.execute("DELETE FROM fridge WHERE id=? AND household_id=?", (left["id"], kh()))
        elif one(con.execute("SELECT id FROM fridge WHERE id=? AND household_id=? AND meal=1 AND recipe_id=?",
                             (left["id"], kh(), m["recipe_id"]))):
            kept.append("the leftovers")
    for f in did.get("fridge", []) if same_kitchen else []:
        was, now_ = f["was"], _hash(con, "fridge", f["was"]["id"])
        if was["recipe_id"] and not one(con.execute("SELECT id FROM recipes WHERE id=?", (was["recipe_id"],))):
            was["recipe_id"] = None
        if not f["now"]:  # it was used up: back, with a new id when another row has that one now
            ids[was["id"]] = _insert(con, "fridge", was if not now_ else {k: v for k, v in was.items() if k != "id"})
        elif now_ == f["now"]:
            _update(con, "fridge", was["id"], {k: v for k, v in was.items() if k != "id"})
        elif now_:
            kept.append(was["name"])
    p = one(con.execute("SELECT made_at FROM plan WHERE id=? AND household_id=?", (m["plan_id"], hh())))
    if p and p["made_at"] and p["made_at"] == did.get("made_at"):
        con.execute("UPDATE plan SET made_at=NULL WHERE id=?", (m["plan_id"],))
        for x in did.get("uses", []):
            fid = ids.get(x["fridge_id"], x["fridge_id"])
            if one(con.execute("SELECT id FROM fridge WHERE id=? AND household_id=?", (fid, kh()))):
                _insert(con, "plan_use", {"plan_id": m["plan_id"], "fridge_id": fid, "qty": x["qty"] or ""})
    if same_kitchen:
        _undo_low(con, did.get("low") or {})
    con.execute("UPDATE made SET undone_at=?, did='' WHERE id=?", (now(), mid))
    return {"ok": True, "kept": kept}


def _offers(con, me: int, mid: Optional[int] = None) -> list[dict]:
    """What others in the household made today that this person can log in one tap: not logged since, dismissed or taken
    back, and only until the morning after (OFFER_ENDS)."""
    rv, ra = _rvis()
    out = []
    for o in rows(con.execute(
            "SELECT m.id, m.recipe_id, m.date, m.slot, m.mods, m.created_at, o.servings, c.name AS cook, r.title "
            "FROM made_offer o JOIN made m ON m.id=o.made_id JOIN profiles c ON c.id=m.profile_id "
            f"JOIN recipes r ON r.id=m.recipe_id AND {rv} WHERE o.profile_id=? AND o.gone_at IS NULL AND m.undone_at IS NULL "
            "AND m.household_id=? AND (? IS NULL OR m.id=?) AND NOT EXISTS (SELECT 1 FROM diary d WHERE d.profile_id=o.profile_id "
            "AND d.recipe_id=m.recipe_id AND d.date=m.date AND d.created_at>=m.created_at) ORDER BY m.id DESC",
            (*ra, me, hh(), mid, mid))):
        ends = date.fromisoformat(max(o["date"], o["created_at"][:10])) + timedelta(days=1)
        if datetime.now() < datetime(ends.year, ends.month, ends.day, OFFER_ENDS):
            out.append(o)
    return out


@app.get("/api/made/offers", dependencies=auth, summary="What somebody else here made today, for you to log in one tap")
def offers(request: Request):
    me = _require_me(request)
    with db_snap() as con:
        return [{k: o[k] for k in ("id", "recipe_id", "title", "cook", "servings", "date", "slot")} for o in _offers(con, me)]


@app.post("/api/made/offers/{mid}/log", dependencies=auth, summary="Log what was offered in your own diary, with your usual changes")
def offer_log(mid: int, request: Request):
    me = _require_me(request)
    with db(True) as con:
        o = next(iter(_offers(con, me, mid)), None)
        if not o:
            d = one(con.execute("SELECT d.id FROM diary d JOIN made m ON m.id=? AND m.household_id=? AND d.recipe_id=m.recipe_id "
                                "AND d.date=m.date AND d.created_at>=m.created_at JOIN made_offer o ON o.made_id=m.id AND "
                                "o.profile_id=d.profile_id WHERE d.profile_id=? ORDER BY d.id LIMIT 1", (mid, hh(), me)))
            if d:  # the same tap again
                return {"id": d["id"], "already": True}
            raise HTTPException(404, "That isn't there any more. You can still log it from the recipe.")
        r = _seen_recipe(con, o["recipe_id"])
        return {"id": _log_made(con, me, o["date"], o["slot"], r, o["servings"], _start_mods(con, me, r["id"]) or o["mods"])}


@app.delete("/api/made/offers/{mid}", dependencies=auth, summary="Didn't have it: stop offering that")
def offer_dismiss(mid: int, request: Request):
    me = _require_me(request)
    with db(True) as con:
        con.execute("UPDATE made_offer SET gone_at=? WHERE made_id=? AND profile_id=? AND gone_at IS NULL", (now(), mid, me))
    return {"ok": True}


# ---------------------------------------------------------------- diary

DIARY_COLS = {"profile_id", "date", "slot", "recipe_id", "text", "servings", "kcal", "protein_g",
              "carbs_g", "fat_g", "sugar_g", "added_sugar_g", "note", "photo_id", "mods"}


@app.get("/api/diary", dependencies=auth)
def diary(profile_id: int, start: str, request: Request, end: str = ""):
    end = end or start
    rv, ra = _rvis()
    with db_snap() as con:
        _need_visible(con, profile_id, "diary", "food diary")
        return rows(con.execute(
            "SELECT d.*, r.title AS recipe_title, r.servings AS recipe_servings, r.serving_size "
            f"FROM diary d LEFT JOIN recipes r ON r.id=d.recipe_id AND {rv} "
            "WHERE d.profile_id=? AND d.date BETWEEN ? AND ? ORDER BY d.date, "
            "CASE d.slot WHEN 'Breakfast' THEN 0 WHEN 'Lunch' THEN 1 WHEN 'Dinner' THEN 2 WHEN 'Drinks' THEN 4 ELSE 3 END, d.id",
            (*ra, profile_id, start, end)))


@app.get("/api/diary/last-slots", dependencies=auth, summary="The meal this person last logged each recipe under")
def last_slots(profile_id: int, request: Request):
    with db_snap() as con:
        _need_visible(con, profile_id, "diary", "food diary")
        return {r["recipe_id"]: r["slot"] for r in con.execute(  # oldest first, so the newest entry wins
            "SELECT recipe_id, slot FROM diary WHERE profile_id=? AND recipe_id IS NOT NULL ORDER BY id", (profile_id,))}


def _diary_checks(con, data: dict, old: Optional[dict] = None) -> None:
    """The person must be in this household; a photo must be this household's, and not in somebody else's diary; a recipe
    one it may see."""
    if "profile_id" in data:
        _own(con, "profiles", data["profile_id"], "person")
    if data.get("recipe_id") and data["recipe_id"] != (old or {}).get("recipe_id"):
        _seen_recipe(con, data["recipe_id"])
    if data.get("photo_id") and data["photo_id"] != (old or {}).get("photo_id"):
        p = one(con.execute("SELECT * FROM photos WHERE id=? AND household_id=?", (data["photo_id"], hh())))
        if not p or p["kind"] == "meal" and not _meal_photo_mine(con, p):
            data["photo_id"] = (old or {}).get("photo_id")


def _photo_owner(con, did: int) -> None:
    """The meal photo of a diary entry is the person's whose diary it is in, not whoever's who took it (_pvis): when they
    get an account, the one who logged it for them can't open it any more."""
    con.execute("UPDATE photos SET profile_id=(SELECT profile_id FROM diary WHERE id=?1) WHERE kind='meal' "
                "AND id=(SELECT photo_id FROM diary WHERE id=?1) AND NOT EXISTS (SELECT 1 FROM diary d WHERE d.photo_id=photos.id "
                "AND d.profile_id<>(SELECT profile_id FROM diary WHERE id=?1))", (did,))


def _own_diary(con, did: int) -> dict:
    d = one(con.execute("SELECT d.* FROM diary d JOIN profiles p ON p.id=d.profile_id "
                        "WHERE d.id=? AND p.household_id=?", (did, hh())))
    if not d:
        raise HTTPException(404, "diary entry not found")
    return d


def _diary_sugar(con, data: dict, old: Optional[dict] = None) -> None:
    """Sugar the client didn't send: a recipe entry logged with its own calories (a photo scan) takes it from the
    recipe; a total with no added part (typed in) gets it from what the food is, as catalog foods do."""
    cur = {**(old or {}), **data}
    if old is None and cur.get("recipe_id") and data.get("sugar_g") is None:
        n = _recipe_nutrition(con, cur["recipe_id"], float(cur.get("servings") or 1), cur.get("mods"))
        data.update({k: n[k] for k in ("sugar_g", "added_sugar_g") if n.get(k) is not None})
        cur.update(data)
    if cur.get("sugar_g") is not None and cur.get("added_sugar_g") is None and ("sugar_g" in data or "added_sugar_g" in data):
        data["added_sugar_g"] = round(float(cur["sugar_g"]) * sugar.added_share(cur.get("text") or ""), 1)


def _eat_from_kitchen(con, did: int, take: dict) -> Optional[dict]:
    """Logged from the kitchen (Log food → In your kitchen): take what was eaten off that row and note it on the
    entry, so deleting the entry puts it back. take = {id, qty} ('3 oz', '2 each', '85 g'; converted to the row's
    unit, through item_use.g_per_tsp between weight and volume) or {id, gone: true} (a row with no amount: that was
    the last of it). Never takes more than is there; taking all of it removes the row. None = nothing came off."""
    try:
        fid = int(take.get("id"))
    except (TypeError, ValueError):
        return None
    cur = one(con.execute("SELECT * FROM fridge WHERE id=? AND household_id=?", (fid, kh())))
    if not cur:
        return None
    if take.get("gone"):
        con.execute("DELETE FROM fridge WHERE id=?", (fid,))
        con.execute("UPDATE diary SET fridge_id=?, fridge_qty='', fridge_row=? WHERE id=?", (fid, json.dumps(cur), did))
        _list_used_up(con, [cur])
        return {"name": cur["name"], "left": "", "gone": True, "taken": ""}
    t = _term(str(take.get("qty") or ""))
    if not t or t["amt"] <= 0:
        return None
    have = [x for x in _terms(cur["qty"]) if x["key"] == t["key"]]
    if not have:  # grams eaten, the bag in cups (or the other way round): only if we know what a spoonful weighs
        _, tt = _convert(con, cur, t)
        if not tt:
            return None
        t, have = tt, [x for x in _terms(cur["qty"]) if x["key"] == tt["key"]]
    amt = min(t["amt"], sum(x["amt"] for x in have))
    if amt <= 0:
        return None
    gone = _deduct(con, cur, t, amt)
    u = have[0].get("inner") or have[0]  # kept exact (not '0.2 lb' for 90 g), so putting it back adds up
    exact = f"{amt / u['f']:.4f}".rstrip("0").rstrip(".")
    con.execute("UPDATE diary SET fridge_id=?, fridge_qty=?, fridge_row=? WHERE id=?",
                (fid, units.join(exact, units.unit_for(u["word"], exact)), json.dumps(cur) if gone else "", did))
    taken = _fmt_left(have[0], amt)
    if gone:
        _list_used_up(con, [cur])
    left = one(con.execute("SELECT qty FROM fridge WHERE id=?", (fid,)))
    return {"name": cur["name"], "left": left["qty"] if left else "", "gone": gone, "taken": taken}


def _put_back(con, d: dict) -> Optional[str]:
    """A diary entry that came out of the kitchen is deleted: the amount goes back on its row, or the row comes
    back as it was when that entry used it up. Returns the kitchen item's name."""
    if not d.get("fridge_id"):
        return None
    cur = one(con.execute("SELECT * FROM fridge WHERE id=? AND household_id=?", (d["fridge_id"], kh())))
    if cur is None:
        if not d.get("fridge_row"):
            return None  # used up since by something else: nothing to put it on
        old = json.loads(d["fridge_row"])
        _restore_fridge_row(con, {k: old.get(k) for k in FRIDGE_RESTORE_COLS if k in old})
        return old.get("name")
    t = _term(d.get("fridge_qty") or "")
    if not t:
        return None
    parts, added = [], False
    for part in (cur["qty"] or "").split(" + "):
        x = _term(part)
        if x and not added and x["key"] == t["key"]:
            parts.append(_fmt_left(x, x["amt"] + t["amt"]))
            added = True
        elif part.strip():
            parts.append(part.strip())
    if not added:
        parts.append(d["fridge_qty"])
    con.execute("UPDATE fridge SET qty=? WHERE id=?", (" + ".join(parts), cur["id"]))
    return cur["name"]


@app.post("/api/diary", dependencies=auth)
def add_diary(body: dict, request: Request):
    take = body.get("fridge") if isinstance(body.get("fridge"), dict) else None
    data = _clean(body, DIARY_COLS)
    _require_me(request)
    if "mods" in data:
        data["mods"] = _mods_json(data["mods"])
    if data.get("recipe_id") and data.get("kcal") in (None, ""):
        with db_snap() as con:
            data["profile_id"] = _act_for(con, request, data.get("profile_id"))
            r = one(con.execute(f"SELECT title FROM recipes r WHERE id=? AND {_rvis()[0]}", (data["recipe_id"], *_rvis()[1])))
            if not r:
                raise HTTPException(404, "recipe not found")
            if r and "mods" not in data:  # a quick log (planned meal): the person's usual changes
                data["mods"] = _mods_json(_start_mods(con, data["profile_id"], data["recipe_id"]))
            if r:
                data.update(_recipe_nutrition(con, data["recipe_id"], float(data.get("servings") or 1), data.get("mods")))
                data.setdefault("text", r["title"])
    data["created_at"] = now()
    with db(True) as con:
        data["profile_id"] = _act_for(con, request, data.get("profile_id"))
        _diary_checks(con, data)
        _diary_sugar(con, data)
        did = _insert(con, "diary", data)
        _photo_owner(con, did)
        kitchen = _eat_from_kitchen(con, did, take) if take else None
        return {"id": did, **({"kitchen": kitchen} if kitchen else {})}


@app.put("/api/diary/{did}", dependencies=auth)
def update_diary(did: int, body: dict, request: Request):
    data = _clean(body, DIARY_COLS)
    if "mods" in data:
        data["mods"] = _mods_json(data["mods"])
    with db(True) as con:
        old = _own_diary(con, did)
        _act_for(con, request, old["profile_id"])
        if "profile_id" in data:
            data["profile_id"] = _act_for(con, request, data["profile_id"])
        _diary_checks(con, data, old)
        # new changes or servings on a recipe entry: work the calories out again from the recipe
        if old["recipe_id"] and ("mods" in data or "servings" in data) and "kcal" not in data:
            data.update(_recipe_nutrition(con, old["recipe_id"], float(data.get("servings", old["servings"]) or 1),
                                          data.get("mods", old.get("mods"))))
        _diary_sugar(con, data, old)
        _update(con, "diary", did, data)
        _photo_owner(con, did)
        gone = []  # a replaced or removed meal photo goes, unless another entry uses it (a shared one isn't 'meal' any more)
        if "photo_id" in data and old.get("photo_id") not in (None, data["photo_id"]):
            gone = _diary_photos(con, "SELECT ?1 WHERE NOT EXISTS (SELECT 1 FROM diary WHERE photo_id=?1)",
                                 (old["photo_id"],))
    _unlink_photos(gone)
    return {"ok": True}


@app.delete("/api/diary/{did}", dependencies=auth)
def delete_diary(did: int, request: Request):
    with db(True) as con:
        d = _own_diary(con, did)
        _act_for(con, request, d["profile_id"])
        back = _put_back(con, d)  # eaten from the kitchen: it goes back
        gone = _diary_photos(con, "SELECT photo_id FROM diary WHERE id=?1 AND photo_id NOT IN "
                                  "(SELECT photo_id FROM diary WHERE id<>?1 AND photo_id IS NOT NULL)", (did,))
        con.execute("DELETE FROM diary WHERE id=?", (did,))
    _unlink_photos(gone)
    return {"ok": True, **({"kitchen": back} if back else {})}


# ---------------------------------------------------------------- meal plan + ideas

REPEAT_DAYS = 14


def _repeats_due(con) -> bool:
    horizon = (date.today() + timedelta(days=REPEAT_DAYS - 1)).isoformat()
    return bool(con.execute(
        "SELECT 1 FROM plan_repeat WHERE household_id=? AND COALESCE(filled_to,'')<? "
        "UNION ALL SELECT 1 FROM plan WHERE household_id=? AND repeat_id IS NOT NULL AND made_at IS NULL AND date<? LIMIT 1",
        (hh(), horizon, hh(), date.today().isoformat())).fetchone()) or bool(_low_items(con))


def _run_repeats(con) -> dict:
    """Every-day meals: add plan rows up to REPEAT_DAYS ahead (not shopped: the week's 'Add to grocery list'
    and the kitchen's run-out date cover that), and mark past days made, taking what they used out of the
    kitchen. A day someone took off the plan isn't added back. Returns what went on the grocery list (_list_low)."""
    today = date.today()
    horizon = today + timedelta(days=REPEAT_DAYS - 1)
    for rp in rows(con.execute("SELECT * FROM plan_repeat WHERE household_id=?", (hh(),))):
        d = max(date.fromisoformat(rp["start"]), date.fromisoformat(rp["filled_to"]) + timedelta(days=1)
                if rp["filled_to"] else today)
        while d <= horizon:
            _insert(con, "plan", {"date": d.isoformat(), "slot": rp["slot"], "recipe_id": rp["recipe_id"],
                                  "servings": rp["servings"], "repeat_id": rp["id"], "mods": rp["mods"] or ""})
            d += timedelta(days=1)
        if d > horizon:  # never move back (a start more than REPEAT_DAYS away would add its first day twice)
            con.execute("UPDATE plan_repeat SET filled_to=? WHERE id=?", ((d - timedelta(days=1)).isoformat(), rp["id"]))
    for p in rows(con.execute("SELECT * FROM plan WHERE household_id=? AND repeat_id IS NOT NULL AND made_at IS NULL "
                              "AND date<? AND recipe_id IS NOT NULL ORDER BY date, id", (hh(), today.isoformat()))):
        _consume(con, p["recipe_id"], p["servings"], p["id"])
    return _list_low(con, _low_items(con))


def _repeats_tick() -> None:
    """Called by the plan and kitchen GETs; writes (and bumps the version) only when there's something to do."""
    with db() as con:
        due = _repeats_due(con)
    if due:
        with db(True) as con:
            _run_repeats(con)


@app.get("/api/plan", dependencies=auth)
def get_plan(start: str, end: str):
    _repeats_tick()
    rv, ra = _rvis()
    with db() as con:
        out = rows(con.execute(
            "SELECT p.*, r.title AS recipe_title, COALESCE(r.kcal_per_serving, r.est_kcal) AS kcal_per_serving, "
            "r.category, r.reheat, r.description AS recipe_description, (SELECT COUNT(DISTINCT l.grocery_id) FROM grocery_plan l JOIN grocery g ON g.id=l.grocery_id "
            "WHERE l.plan_id=p.id AND g.checked=0 AND g.household_id=?) AS grocery_n FROM plan p "
            f"LEFT JOIN recipes r ON r.id=p.recipe_id AND {rv} WHERE p.household_id=? AND p.date BETWEEN ? AND ? "
            "ORDER BY p.date, p.id", (gh(), *ra, hh(), start, end)))
        for p in out:  # leftovers: the kitchen meal row they come out of (gone once eaten)
            p["source"] = one(con.execute(
                "SELECT f.id, f.name, f.qty, f.kind, f.location, f.stored, f.frozen_at, f.expires_at, u.qty AS take "
                "FROM plan_use u JOIN fridge f ON f.id=u.fridge_id WHERE u.plan_id=? LIMIT 1",
                (p["id"],))) if p["leftover"] else None
        return out


@app.post("/api/plan", dependencies=auth,
          summary="Plan a meal; unless shop=false, set fridge stock aside and list the rest (skip: ingredients to leave out of both)")
def add_plan(body: dict, request: Request):
    with db(True) as con:
        return _plan_meal(con, body, me=_me(request))


@app.post("/api/plan/preview", dependencies=auth,
          summary="What POST /api/plan would set aside from the kitchen (have) and put on the grocery list (buy). Saves nothing")
def plan_preview(body: dict, request: Request):
    """have: {key, item, qty}, qty = what the meal takes from the kitchen, in the recipe's unit. buy: {key, item, qty, why,
    list_qty}, qty = what the meal is short of, list_qty = what goes on the list for it ('1 × 2 lb bag'), why = the meals
    that hold what the kitchen has. An ingredient the kitchen has a part of is in both, with one key. low = food an
    every-day meal (repeat: 'daily') would put on the list for running out soon. mods = the changes it is planned with."""
    if not body.get("recipe_id"):
        raise HTTPException(400, "Which recipe?")
    lines: dict = {"have": {}, "buy": {}}
    with db_dry() as con:
        body = {**body, "date": body.get("date") or date.today().isoformat(), "shop": True, "leftover_id": None, "skip": None}
        res = _plan_meal(con, body, lines, _me(request))
        low = [one(con.execute("SELECT name AS item, qty FROM grocery WHERE id=?", (i,))) for i in res.get("low", [])]
    return {"have": list(lines["have"].values()), "buy": list(lines["buy"].values()), "low": low, "mods": res.get("mods") or {}}


def _plan_data(body: dict) -> dict:
    """The plan row in a POST /api/plan body; 400 when a value can't be one."""
    data = _clean(body, {"date", "slot", "recipe_id", "servings", "note"})
    try:
        rid, n = data.get("recipe_id"), data.get("servings")
        ok = (rid is None or 0 < int(rid) < 2 ** 63) and (n is None or n == "" or 0 <= float(n) < 1e6)
    except (TypeError, ValueError, OverflowError):
        ok = False
    if not ok or not isinstance(data.get("date"), str) or any(not isinstance(data.get(k), (str, type(None))) for k in ("slot", "note")):
        raise HTTPException(400, "That meal can't be planned: check the day, the recipe and the servings.")
    return data


def _plan_meal(con, body: dict, lines: Optional[dict] = None, me: Optional[int] = None) -> dict:
    """me = who plans it: without `mods` in the body the meal starts with their changes (_start_mods), which it then keeps."""
    data = _plan_data(body)
    if data.get("recipe_id"):
        r = _seen_recipe(con, data["recipe_id"])
        if r["household_id"] is None:  # the operator's household plans one that only the operator saw: now it uses it too
            _uses(con, r)
    if body.get("leftover_id"):
        return _plan_leftover(con, data, int(body["leftover_id"]))
    if data.get("recipe_id"):
        data["mods"] = _mods_json(body["mods"] if "mods" in body else _start_mods(con, me, data["recipe_id"]))
    if body.get("repeat") == "daily":  # every day from this date; only the first day is shopped for
        if not data.get("recipe_id") or not data.get("date"):
            raise HTTPException(400, "a repeating meal needs a recipe and a date")
        try:
            ok = abs((date.fromisoformat(data["date"]) - date.today()).days) <= 366
        except ValueError:
            ok = False
        if not ok:  # every day since then would be put on the plan and taken out of the kitchen
            raise HTTPException(400, "A meal that repeats has to start within a year from today.")
        if _repeats_due(con):  # what the other ones have waiting isn't this meal's (or its Undo's)
            _run_repeats(con)
        data["repeat_id"] = _insert(con, "plan_repeat", {
            "recipe_id": int(data["recipe_id"]), "slot": data.get("slot") or "Breakfast",
            "servings": data.get("servings") or 1, "start": data["date"], "filled_to": data["date"],
            "created_at": now(), "household_id": hh(), "mods": data["mods"]})
    if body.get("have"):  # being cooked from what's in: the week's shopping must not list it later
        data["shopped"] = 1
    pid = _insert(con, "plan", data)
    res = {"id": pid, "repeat_id": data.get("repeat_id"), "mods": _parse_mods(data.get("mods"))}
    if data.get("recipe_id") and body.get("shop", True):
        res["shop"] = _shop(con, int(data["recipe_id"]), data.get("servings"), pid, data["mods"], body.get("skip"), lines)
    if data.get("repeat_id"):
        done = []
        if "shop" in res and _skips(body.get("skip")):  # left out by the person: not listed for running low either
            out = {x.partition(":")[2] if x.startswith(("have:", "buy:")) else x for x in _skips(body.get("skip"))}
            done.append(_list_low(con, [it for it in _low_items(con) if any(same_food(it["name"], k) for k in out)], False))
        done.append(_run_repeats(con))
        if "shop" in res:  # with the shopping, so its Undo takes these off too
            for low in done:
                for k in ("ids", "added", "merged"):
                    res["shop"][k] += low[k]
            if lines is not None:
                res["low"] = done[-1]["added"]
    return res


def _plan_leftover(con, data: dict, fid: int) -> dict:
    """Eat leftovers on a day: nothing to buy; the servings are set aside from the kitchen's meal row."""
    it = _own(con, "fridge", fid, "kitchen item")
    if not it["meal"]:
        raise HTTPException(400, "only a cooked meal can be planned as leftovers")
    n = float(data.get("servings") or 1)
    t = _term(it["qty"])
    where, a = _rvis()
    rid = it["recipe_id"] if con.execute(f"SELECT 1 FROM recipes r WHERE r.id=? AND {where}", (it["recipe_id"], *a)).fetchone() else None
    pid = _insert(con, "plan", {**data, "recipe_id": rid, "note": "" if rid else it["name"],
                                "servings": n, "leftover": 1, "shopped": 1})
    take = _fmt_term(t, n * t["f"]) if t else ""
    _insert(con, "plan_use", {"plan_id": pid, "fridge_id": fid, "qty": take})
    return {"id": pid, "leftover": True, "take": take}


def _eat_leftover(con, pid: int) -> dict:
    """Ate planned leftovers: take the servings set aside out of the kitchen meal row (all of it if it has no count)."""
    uses = rows(con.execute("SELECT * FROM plan_use WHERE plan_id=?", (pid,)))
    before, used, left = [], [], ""
    for u in uses:
        cur = one(con.execute("SELECT * FROM fridge WHERE id=? AND household_id=?", (u["fridge_id"], kh())))
        if not cur:
            continue
        before.append(dict(cur))
        used.append(cur["name"])
        t, have = _term(u["qty"]), _term(cur["qty"])
        if t and have and t["key"] == have["key"] and have["amt"] - t["amt"] > 1e-9:
            _deduct(con, cur, t, t["amt"])
            left = one(con.execute("SELECT qty FROM fridge WHERE id=?", (cur["id"],)))["qty"]
        else:
            con.execute("DELETE FROM fridge WHERE id=?", (cur["id"],))
    con.execute("DELETE FROM plan_use WHERE plan_id=?", (pid,))
    con.execute("UPDATE plan SET made_at=? WHERE id=?", (now(), pid))
    return {"used": used, "left": left, "leftover": True,
            "undo": {"plan_id": pid, "fridge": before, "uses": uses}}


@app.post("/api/plan/shop", dependencies=auth, summary="Shop for planned meals in a date range that haven't been yet")
def shop_plan(body: dict):
    out = {"ids": [], "added": [], "merged": [], "from_fridge": [], "meals": 0}
    with db(True) as con:
        for p in rows(con.execute("SELECT * FROM plan WHERE household_id=? AND date BETWEEN ? AND ? AND shopped=0 "
                                  "AND leftover=0 AND made_at IS NULL AND recipe_id IS NOT NULL ORDER BY date, id",
                                  (hh(), body["start"], body["end"]))):
            res = _shop(con, p["recipe_id"], p["servings"], p["id"], p["mods"])
            for k in ("ids", "added", "merged", "from_fridge"):
                out[k] += res[k]
            out["meals"] += 1
    return out


@app.post("/api/plan/{pid}/made", dependencies=auth, summary="Made it: take what it used out of the fridge")
def plan_made(pid: int, body: dict | None = None):
    with db(True) as con:
        p = _own(con, "plan", pid, "plan")
        if p["made_at"]:
            return {"used": [], "undo": None, "already": True}
        if p["leftover"]:
            return _eat_leftover(con, pid)
        if not p["recipe_id"]:
            con.execute("UPDATE plan SET made_at=? WHERE id=?", (now(), pid))
            return {"used": [], "undo": {"plan_id": pid, "fridge": [], "uses": []}}
        return _consume(con, p["recipe_id"], p["servings"], pid, (body or {}).get("mods"), bool((body or {}).get("exact")))


@app.put("/api/plan/{pid}", dependencies=auth)
def update_plan(pid: int, body: dict, request: Request):
    with db(True) as con:
        data = _clean(body, {"date", "slot", "recipe_id", "servings", "note"})
        if body.get("recipe_id"):
            _seen_recipe(con, body["recipe_id"])
            if _own(con, "plan", pid, "plan")["recipe_id"] != int(body["recipe_id"]):  # the changes were to the other recipe
                data.update(mods=_mods_json(_start_mods(con, _me(request), body["recipe_id"])), skip="")
        if "mods" in body:  # made with other changes than planned
            data["mods"] = _mods_json(body["mods"])
        _update(con, "plan", pid, data)
        if body.get("have"):
            _update(con, "plan", pid, {"shopped": 1})
    return {"ok": True}


@app.delete("/api/plan/{pid}", dependencies=auth,
            summary="Take a meal off the plan; if it wasn't made, what it put on the grocery list comes off too")
def delete_plan(pid: int, stop: bool = False):
    """stop=true on an every-day meal: stop repeating it, taking this day and the later ones off."""
    with db(True) as con:
        p = one(con.execute("SELECT * FROM plan WHERE id=? AND household_id=?", (pid, hh())))
        if not p:
            return {"ok": True, "removed": [], "reduced": []}
        gone = [p]
        if stop and p["repeat_id"]:
            gone += rows(con.execute("SELECT * FROM plan WHERE household_id=? AND repeat_id=? AND date>? AND made_at IS NULL",
                                     (hh(), p["repeat_id"], p["date"])))
            con.execute("DELETE FROM plan_repeat WHERE id=? AND household_id=?", (p["repeat_id"], hh()))
        res: dict = {"removed": [], "reduced": []}
        for x in gone:
            if not x["made_at"]:
                r = _unshop(con, x["id"])
                res["removed"] += r["removed"]
                res["reduced"] += r["reduced"]
            con.execute("DELETE FROM plan WHERE id=?", (x["id"],))  # its plan_use set-asides go with it
    return {"ok": True, **res}


# Taken as always in the house, so they don't count for or against a recipe.
_STAPLES = {"water", "ice", "salt", "pepper"}
_STAPLE_WORDS = _STAPLES | {"and", "black", "kosher", "sea", "table", "ground", "freshly", "cracked", "cold", "hot",
                            "warm", "boiling", "cube"}


def _counted(need: dict) -> bool:
    words = set(_words(need["name"]))
    return not (words & _STAPLES and words <= _STAPLE_WORDS)


_CHEESES = {"mozzarella", "cheddar", "parmesan", "provolone", "feta", "ricotta", "jack"}


def _close_words(name: str) -> tuple:
    w = tuple(x for x in _words(name) if x not in DESCRIPTORS)
    if len(w) > 1 and w[-1] == "cheese" and w[-2] in _CHEESES:
        w = w[:-1]
    return ("rice",) if set(w) - {"long", "grain"} == {"white", "rice"} else w


def _have_some(kitchen: list, name: str) -> bool:
    """Looser than same_food, only for ranking (never for shopping): 'Mozzarella cheese' is the shredded
    mozzarella, and 'Truffle marinara sauce' is a marinara sauce. A one-word name must match exactly, so
    'peanut butter' isn't butter."""
    a = _close_words(name)
    for it in kitchen:
        b = _close_words(it["name"])
        short, long = sorted((a, b), key=len)
        if short and (short == long or len(short) > 1 and long[-len(short):] == short):
            return True
    return False


@app.get("/api/ideas", dependencies=auth, summary="Recipes ranked by what's in the kitchen, then the usual ones")
def ideas(limit: int = 6, category: str = "", good_for: str = ""):
    """tier 1 = everything is in the kitchen (in full), 2 = at least half is (any amount), 3 = had before, 4 = never had (the app offers
    those as 'Try something new', and they come last). Mains and meal prep come before sides, desserts and
    drinks; among each, what was eaten or planned in the last week goes behind the rest, longest ago first. Water, ice,
    salt, pepper and optional ingredients aren't counted. Eaten = in a diary this person may read: what someone keeps to
    themselves doesn't show here either."""
    op, oa = _open_people("diary", "pr")
    sql = ("SELECT r.id, r.title, r.category, COALESCE(r.kcal_per_serving, r.est_kcal) AS kcal_per_serving, "
           "EXISTS (SELECT 1 FROM recipe_fav f WHERE f.recipe_id=r.id AND f.household_id=?) AS favorite, "
           "r.meal_prep, r.good_for, r.description, r.cover_photo_id, "
           f"(SELECT id FROM photos p WHERE p.recipe_id=r.id AND {RECIPE_PHOTO} ORDER BY p.id LIMIT 1) AS first_photo_id, "
           "(SELECT MAX(d.date) FROM diary d JOIN profiles pr ON pr.id=d.profile_id "
           f" WHERE d.recipe_id=r.id AND {op}) AS last_eaten, "
           "(SELECT MAX(date) FROM plan p WHERE p.recipe_id=r.id AND p.household_id=?) AS last_planned "
           "FROM recipes r WHERE r.category NOT IN ('Reference') AND " + _rvis()[0])
    args: list = [rh(), hh(), *oa, hh(), *_rvis()[1]]
    if category:
        sql += " AND r.category=?"
        args.append(category)
    if good_for in GOOD_FOR:  # marked for that meal; for dinner also the mains nobody has marked
        sql += " AND r.category NOT IN ('Drinks', 'Cocktails') AND (instr(COALESCE(r.good_for,''), ?) > 0"
        args.append(good_for)
        if good_for == "Dinner":
            sql += " OR (COALESCE(r.good_for,'')='' AND r.category IN ('Mains', 'Meal Prep'))"
        sql += ")"
    with db() as con:
        found = rows(con.execute(sql, args))
        kitchen = _stock_for(con, None)
        ingredients: dict = {}
        for i in rows(con.execute("SELECT * FROM ingredients ORDER BY recipe_id, pos, id")):
            if not re.search(r"\boptional\b", f"{i['item']} {i['prep'] or ''}", re.I):
                ingredients.setdefault(i["recipe_id"], []).append(i)
        had: dict = {}  # recipe -> days this household ate it (in the diaries they may read) or made it
        for x in con.execute("SELECT d.recipe_id, d.date FROM diary d JOIN profiles pr ON pr.id=d.profile_id "
                             f"WHERE {op} AND d.recipe_id IS NOT NULL UNION "
                             "SELECT recipe_id, date FROM plan WHERE household_id=? AND made_at IS NOT NULL "
                             "AND recipe_id IS NOT NULL", (*oa, hh())):
            had[x["recipe_id"]] = had.get(x["recipe_id"], 0) + 1
        for r in found:
            needs = [n for n in _needs({"ingredients": ingredients.get(r["id"], [])}, 1.0) if _counted(n)]
            missing, got = [], 0
            for n in needs:
                picks, short = _take(con, n, kitchen=kitchen)
                if short > 0:
                    missing.append(n["name"])
                got += bool(picks) or short <= 0 or _have_some(kitchen, n["name"])
            r["times"] = had.get(r["id"], 0)
            r["need_n"], r["missing_n"], r["missing"] = len(needs), len(missing), missing[:3]
            r["tier"] = (1 if needs and not missing else 2 if got and got * 2 >= len(needs)
                         else 3 if r["times"] else 4)
    since = (date.today() - timedelta(days=7)).isoformat()
    today = date.today().isoformat()

    def rank(r):
        last = max(r["last_eaten"] or "", r["last_planned"] or "")
        meal = r["category"] in ("Mains", "Meal Prep")
        mix = hashlib.md5(f"{today}:{r['id']}".encode()).digest()  # ties shuffle daily, not on every refresh
        recent = last >= since
        return (r["tier"] == 4, not meal, recent, last if recent else "", r["tier"], r["missing_n"], -r["times"],
                f"{1 - r['favorite']}{last}", mix)

    found.sort(key=rank)
    return found[:limit] if limit >= 0 else found


# ---------------------------------------------------------------- foods reference + notes

# Whose foods a search, a match or an estimate uses: (the household, the household it shares recipes with, or itself).
# Each household sees the shared catalog and what it added itself. One that shares recipes with the owner's also sees
# the owner's foods its recipes can be weighed against, but never what the owner's people only logged (NOT_INGREDIENTS).

def _food_scope(hid: Optional[int] = None) -> tuple[int, int]:
    """This request's household, or household `hid`."""
    return (hh(), rh()) if hid is None else (hid, _scope_for(hid)["recipes"])


def _recipe_foods(r: dict) -> tuple[int, int]:
    """The foods a recipe is estimated with: its own household's, whoever opens it (so nobody else's food changes the
    saved numbers), and the same in background work."""
    return _food_scope(r["household_id"]) if r.get("household_id") else (0, 0)  # 0 = nobody: the shared ones


def _foods_of(scope: tuple[int, int]) -> str:
    """The foods this household sees, to select FROM. Its own version of a food (copy_of) hides the original."""
    h, g = int(scope[0]), int(scope[1])
    mine = f"SELECT copy_of FROM foods WHERE household_id={h} AND copy_of IS NOT NULL"
    if g == h:
        return f"(SELECT * FROM foods WHERE household_id={h} OR (household_id IS NULL AND id NOT IN ({mine})))"
    theirs = f"household_id={g} AND source NOT IN ({','.join(repr(s) for s in NOT_INGREDIENTS)})"
    return (f"(SELECT * FROM foods WHERE household_id={h} OR (({theirs} OR household_id IS NULL AND id NOT IN "
            f"(SELECT copy_of FROM foods WHERE {theirs} AND copy_of IS NOT NULL)) "
            f"AND id NOT IN ({mine}) AND COALESCE(copy_of, 0) NOT IN ({mine})))")


def _food_by_id(con, fid, scope: tuple[int, int]) -> Optional[dict]:
    """A food this household sees; its own version when it has one. None for anyone else's."""
    return one(con.execute(f"SELECT * FROM {_foods_of(scope)} WHERE id=? OR copy_of=? ORDER BY id<>?, household_id<>? LIMIT 1",
                           (fid, fid, fid, scope[0])))


@app.get("/api/foods", dependencies=auth, summary="Search the food catalog; every word must match")
def foods(q: str = "", limit: int = 100, group: str = ""):
    return _search_foods(q, limit, group)


def _search_foods(q: str = "", limit: int = 100, group: str = "", scope: Optional[tuple[int, int]] = None) -> list[dict]:
    """'black beans' finds USDA's 'Beans, black, mature seeds, canned'. Ranking: your own foods
    (the recipe sheet, added by hand) first, then names where the words are whole words, most of
    all in the part before the first comma (USDA's 'Milk, reduced fat, 2%' is milk; 'Eggplant' is
    not eggs), then shorter (plainer) names. limit=0 returns everything (the sheet importer's
    duplicate check). group= keeps one food_group (see /api/foods/groups). scope: whose foods (_foods_of; every
    query here must select from it), this request's household by default."""
    F = _foods_of(scope or _food_scope())
    stems = _stems(q)
    where = " AND ".join("lower(name) LIKE ?" for _ in stems) or "1"
    with db() as con:
        found = rows(con.execute(f"SELECT * FROM {F} WHERE {where} ORDER BY id", [f"%{s}%" for s in stems]))
        if len(found) < 5 and stems:
            # Spacing: 'cheesesteak eggrolls' finds 'Cheese steak egg rolls' (and 'egg roll' finds 'eggrolls'):
            # compare with the spaces and punctuation taken out of both sides
            squash = "lower(name)"
            for ch in " ,-'()/.&%":
                squash = f"replace({squash},char({ord(ch)}),'')"
            keys = [re.sub(r"[^a-z0-9]", "", s) for s in stems]
            keys = [k for k in keys if k]
            tries = [keys, ["".join(keys)]] if len(keys) > 1 else [keys]
            have = {f["id"] for f in found}
            for ks in tries:
                if not ks:
                    continue
                more = rows(con.execute(f"SELECT * FROM {F} WHERE " + " AND ".join(f"{squash} LIKE ?" for _ in ks) +
                                        " ORDER BY id", [f"%{k}%" for k in ks]))
                found += [f for f in more if f["id"] not in have]
                have |= {f["id"] for f in more}
        if not found and stems:
            # Jumbled letters ('begal'): a word found nowhere becomes a catalog word with the same first
            # letter and the same letters
            seen_words = None
            for i, s in enumerate(stems):
                if len(s) < 4 or con.execute(f"SELECT 1 FROM {F} WHERE lower(name) LIKE ? LIMIT 1", (f"%{s}%",)).fetchone():
                    continue
                if seen_words is None:
                    seen_words = sorted({w for (n,) in con.execute(f"SELECT name FROM {F}")
                                         for w in re.findall(r"[a-z]+", n.lower())}, key=len)
                stems[i] = next((w for w in seen_words if w[0] == s[0] and sorted(w) == sorted(s)), s)
            found = rows(con.execute(f"SELECT * FROM {F} WHERE {where} ORDER BY id", [f"%{s}%" for s in stems]))
        if not found and stems:
            # A typo ('spagettit sauce'): shorten each word that matches nothing, down to 4 letters
            has = lambda s: con.execute(f"SELECT 1 FROM {F} WHERE lower(name) LIKE ? LIMIT 1", (f"%{s}%",)).fetchone()
            for i, s in enumerate(stems):
                while len(s) > 4 and not has(s):
                    s = s[:-1]
                stems[i] = s
            found = rows(con.execute(f"SELECT * FROM {F} WHERE {where} ORDER BY id", [f"%{s}%" for s in stems]))
    if group:
        found = [f for f in found if f.get("food_group") == group]
    found.sort(key=_food_rank(q, stems))
    return found[:min(limit, 500)] if limit > 0 else found


def _stems(q: str) -> list[str]:
    """'beans' should also find 'bean' and the other way round."""
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[\w%']+", q.lower())][:8]


def _food_rank(q: str, stems: list[str]):
    pats = [re.compile(rf"(?<![\w%]){re.escape(s)}(e?s)?(?![\w%])") for s in stems]
    asked = set(_words(q))

    def rank(f):
        name = f["name"].lower()
        head = name.split(",")[0]
        score = sum(2 * bool(p.search(head)) + bool(p.search(name)) for p in pats)
        if not score:  # found by the spacing-blind match: still better than nothing
            sq = re.sub(r"[^a-z0-9]", "", name)
            score = 0.5 * sum(re.sub(r"[^a-z0-9]", "", s) in sq for s in stems)
        score += bool(re.search(r"\b(raw|fresh)\b", name))  # plain eggs before dried egg powder
        # restaurant dishes rank with USDA, by match: 'chicken' finds chicken first, 'pad thai' the dish. Our own generic
        # foods come later unless all of their name is asked for: 'milk' is cow's milk, 'oats' aren't oat milk
        score -= 2 * _half_named(f, asked)
        return (f.get("source") in ("usda", "restaurant", seed_foods.SOURCE), -score, _seeded(f), len(name), name)
    return rank


_NAMES: dict[tuple, tuple] = {}  # scope -> (foods_version, [(lower-case name, food)]), the last few households


def _food_names(scope: tuple[int, int]) -> list[tuple[str, dict]]:
    """The foods an ingredient can be matched to, id and name only: kept in memory until a food changes (triggers on
    foods count meta foods_version up). A recipe takes dozens of lookups, and each used to read the whole table."""
    with db() as con:
        v = con.execute("SELECT value FROM meta WHERE key='foods_version'").fetchone()
        v, have = v and v[0], _NAMES.get(scope)
        if have and have[0] == v:
            return have[1]
        # restaurant dishes are whole plates, never an ingredient ('chicken' isn't Chicken parmesan), and foods picked
        # from the online search (volunteer numbers, odd brands) stay out of recipe estimates
        got = [(f["name"].lower(), {k: f[k] for k in ("id", "name", "source", "source_id")}) for f in map(dict, con.execute(
            f"SELECT id, name, source, source_id, kcal, serving_g, per100, {', '.join(k for k in _NUTRI if k != 'kcal')} "
            f"FROM {_foods_of(scope)} ORDER BY id")) if f["source"] not in NOT_INGREDIENTS and _food_nutrition(f)]
    if len(_NAMES) > 7:
        _NAMES.clear()
    _NAMES[scope] = (v, got)
    return got


@app.get("/api/foods/online", dependencies=auth, summary="Look up brand-name foods online (nothing is saved)")
def foods_online(q: str = ""):
    q = " ".join(q.split())[:80]
    if len(q) < 2:
        return []
    _hh_hit("online")
    try:
        found = online_foods.search(q)
    except (OSError, ValueError):
        # not 502/503: the app reads those as "the PC is offline"
        raise HTTPException(424, "The online food search isn't answering. Try again in a minute, or use Custom.")
    found = [dict(f) for f in found]  # search() is cached: don't change its copies
    for f in found:
        sugar.fill(f)
    return found


# Open Food Facts lets one address (this server, for every household) look up 15 products a minute.
BARCODES_A_MINUTE = 14


def _barcode(body: dict, name: str = "code") -> str:
    code = barcodes.number(body.get(name), str(body.get("kind") or ""))
    if not code:
        raise HTTPException(400, "That isn't a product's barcode number. Check the digits.")
    return code


def _own_barcode(con, code: str) -> Optional[dict]:
    """The food this household saved with that number. Never another's, also not of a household it shares recipes with."""
    return one(con.execute("SELECT * FROM foods WHERE household_id=? AND source IN ('online', 'typed') AND source_id=? "
                           "ORDER BY id DESC LIMIT 1", (hh(), f"gtin:{code}")))


def _barcode_food(f: dict) -> dict:
    """A saved one in the shape of a product found online."""
    portions = parseJSON(f["portions"]) or []
    serving = next((p["label"] for p in portions if p["label"] != "100 g"), "" if f["serving_g"] else f["serving"])
    brand = "" if f["food_group"] in ("Added by hand", "From a label") else f["food_group"]
    return {k: f.get(k) for k in ("id", "name", "description", "source", "origin", "food_group", "serving", "serving_g",
                                  "per100", "portions", "package", *LABEL_KEYS)} | {"serving_label": serving, "brand": brand}


@app.get("/api/foods/barcode", dependencies=auth, summary="The product with this barcode number: this household's own, else Open Food Facts'")
def food_barcode(code: str = "", kind: str = ""):
    """from: 'yours' (saved here before), 'off', or '' = not found; down: Open Food Facts didn't answer, so nobody knows.
    kind: 'upc_e' or 'ean_8', when a scanner read it. Nothing is saved. food.odd = numbers left out as impossible."""
    code = _barcode({"code": code, "kind": kind})
    with db() as con:
        own = _own_barcode(con, code)
    if own:
        return {"code": code, "from": "yours", "food": _barcode_food(own), "down": False}
    _hh_hit("barcode")
    food, down = None, False
    try:
        if not barcodes.known(code):
            _rate_hit("barcode-all", BARCODES_A_MINUTE, 60)
        food = barcodes.product(code)
    except (OSError, ValueError, http.client.HTTPException, HTTPException):  # no answer, or everyone's turns are used up
        down = True
    if food:
        food = {**food, "package": _label_package(food["package"])}
    return {"code": code, "from": "off" if food else "", "food": food, "down": down}


@app.get("/api/foods/groups", dependencies=auth, summary="The groups of restaurant meals and snacks, to browse")
def food_groups():
    with db() as con:
        return rows(con.execute(f"SELECT food_group AS name, COUNT(*) AS n FROM {_foods_of(_food_scope())} "
                                "WHERE source='restaurant' GROUP BY food_group ORDER BY food_group"))


def _food_owner(body: dict) -> Optional[int]:
    """Whose food a new one is: this household's, or everyone's (NULL) when the owner says `shared: true` (the recipe
    sheet importer, dishes for the shared list)."""
    if not body.get("shared"):
        return hh()
    if not _library_keeper():
        raise HTTPException(409, "Only the owner can add foods for everyone.")
    return None


def _save_food(con, f: dict, row: dict) -> dict:
    """Save changes to a food this household sees: in place when the food is its own, or shared and the owner is
    asking; else as the household's own copy, which it then sees in the original's place. Returns the saved food."""
    if f["household_id"] != hh() and not (f["household_id"] is None and _library_keeper()):
        copy = {**f, **row, "household_id": hh(), "copy_of": f["copy_of"] or f["id"]}
        del copy["id"]
        same = one(con.execute("SELECT id FROM foods WHERE household_id=? AND source<>'' AND source=? AND source_id=?",
                               (hh(), copy["source"], copy["source_id"])))
        if not same:
            return {**copy, "id": _insert(con, "foods", copy)}
        f, row = {**f, "id": same["id"]}, copy  # it had its own food by that name already: that one takes the place
    con.execute(f"UPDATE foods SET {', '.join(f'{k}=?' for k in row)} WHERE id=?", (*row.values(), f["id"]))
    return {**f, **row}


@app.post("/api/foods", dependencies=auth)
def add_food(body: dict):
    data = _clean(body, {"name", "food_group", "serving", "kcal", "carbs_g", "protein_g", "fat_g", *FOOD_COLUMNS})
    _describe(data, body)
    if data.get("origin") not in ORIGINS:
        data.pop("origin", None)
    sugar.fill(data)
    data["household_id"] = _food_owner(body)
    try:
        with db(True) as con:
            return {"id": _insert(con, "foods", data)}
    except sqlite3.IntegrityError:  # (source, source_id) is unique
        raise HTTPException(409, "That food is already in the list.")


# Recipe nutrition estimate: when a recipe has no kcal/macros typed in, each ingredient is matched to
# the food catalog and its amount turned into grams with the food's measures (per100 × g / 100).
# Words that make a catalog food a prepared or partial version of the plain one (not counted when the
# ingredient itself says them: 'egg yolks', 'canned' for a can)
_PROCESSED = re.compile(r"\b(gravy|frozen|breaded|prepared|salisbury|roll|fat-free|yolk|dried|powder|"
                        r"canned|baby|fast|sandwich|soup|mix|dehydrated|imitation|nuggets|deli|rotisserie|"
                        r"prepackaged|sliced|peel|juice|leaves|tops|greens|substitute|dietetic|low-sodium|yogurt|"
                        r"buttermilk|roasted|cooked|stewed|buns?|topping|light|reduced|nonfat|lowfat|free|spread|pulled)\b")
# The usual form of a food: 'Egg, whole, raw', 'Wheat flour, white, all-purpose', 'Sugars, granulated'
_PLAIN = re.compile(r"\b(raw|fresh|whole(?![- ](?:wheat|grain))|granulated|all-purpose|ripe|plain)\b")
# Fine in a name, but a plainer one goes first
_LESS_PLAIN = re.compile(r"\b(toasted|crushed|ready[- ]to[- ]drink|sodium|lemon|extra creme|decaffeinated)\b")
# Another food made from it, or a version for a diet: only for an ingredient that says so. ('onion' isn't sauteed onions,
# 'bread' isn't gluten-free, 'cashews' aren't cashew butter, 'coffee beans' aren't the chocolate-coated ones)
_SPECIAL = re.compile(r"\b(sauteed|fried|breaded|battered|coated|covered|gluten|butter|industrial|babyfood|baby|diet|chips?|"
                      r"concentrate|non-alcoholic|clarified|self-rising)\b")
_WHOLE_GRAIN = re.compile(r"\b(whole[- ]wheat|white wheat|whole[- ]grain|multi-?grain)\b")
_WITH = re.compile(r"\bwith (?!added|salt|skin|vitamin|calcium|enriched|or without)")  # 'canned, with green chilies'
_BRAND = re.compile(r"\b(?!USDA)[A-Z][A-Z'&-]{3,}\b|^[A-Z][a-z]+'s\b|"  # 'SWANSON', "Udi's"
                    r"^(Oscar Mayer|Archway|Pepperidge|Pillsbury|Kraft|Hormel|Martha White|Lean Pockets|Mission Foods)\b")
# How a food is, not which one: never what's left of a longer name ('instant dashi' isn't instant coffee)
_HOW = set("fresh dried dry raw cooked canned frozen ground hot cold sweet sour red green white yellow black brown "
           "blue plain whole light low large small medium thin thick fine coarse smoked roasted toasted soft hard strong "
           "homemade store bought good quality other more half instant granule powder".split())
_MEATS = {"beef", "pork", "lamb", "veal", "chicken", "turkey"}  # USDA puts the cut far back: 'Pork, cured, ham, steak'
# Words for the shape or cut, not the food: 'salmon filets' is salmon, 'broccoli crown' is broccoli
_FORM_WORDS = set("filet fillet crown floret head bunch stalk stick sprig piece chunk cube can bag package jar "
                  "box and or of".split())
# The same, but part of some foods' names ('grape leaves', 'bay leaf'): tried with them first, and never on their own
_CUT_WORDS = set("leaf leave heart half halve wedge strip slice ring hearty style".split())
_CONTAINERS = {"can": "can", "jar": "jar", "bag": "bag", "pkg": "pkg", "package": "pkg", "box": "box",
               "bottle": "bottle", "packet": "pkg"}
_WEIGHT = re.compile(r"(\d+(?:\.\d+)?|\d+/\d+)\s*-?\s*(oz|ounces?|lbs?|pounds?|g|grams?)\b", re.I)
_NUTRI = ("kcal", "protein_g", "carbs_g", "fat_g", "sugar_g", "added_sugar_g")
# USDA group names put first: 'Fish, salmon, raw' is salmon
_CATEGORIES = {"fish", "spices", "nuts", "seeds", "beverages", "leavening agents", "game meat", "crustaceans",
               "mollusks", "sweeteners", "candies", "cereals", "snacks", "alcoholic beverage", "fast foods"}
# Bare names that mean the everyday kind
_ALIAS = {"flour": "all purpose flour", "mayo": "mayonnaise regular", "mayonnaise": "mayonnaise regular",
          "light mayo": "light mayonnaise", "bacon": "pork cured bacon", "smoked bacon": "pork cured bacon", "milk": "whole milk", "bread": "white bread", "steak": "beef steak",
          "butter": "butter salted", "unsalted butter": "butter without salt", "pasta": "pasta dry",
          # USDA names these cheeses differently: 'Cheese, monterey'; Oaxaca is a stretched cheese like mozzarella
          "monterey jack cheese": "cheese monterey", "monterey jack": "cheese monterey", "jack cheese": "cheese monterey",
          "pepper jack cheese": "cheese monterey", "pepper jack": "cheese monterey", "colby jack cheese": "cheese monterey",
          "oaxaca cheese": "cheese mozzarella whole milk", "oaxaca": "cheese mozzarella whole milk",
          "sour cream": "cream sour cultured", "soy sauce": "soy sauce wheat",
          "rice": "rice white long grain regular raw", "white rice": "rice white long grain regular raw",
          "jasmine rice": "rice white long grain regular raw", "basmati rice": "rice white long grain regular raw",
          "arborio rice": "rice white medium grain raw",
          "vegetable oil": "oil soybean salad cooking", "butter lettuce": "lettuce butterhead raw",
          "rice wine": "alcoholic beverage rice", "shaoxing wine": "alcoholic beverage rice", "sake": "alcoholic beverage rice",
          "dashi granule": "soup bouillon cube granule", "dashi powder": "soup bouillon cube granule",
          # Everyday names for foods USDA files under another word (keys are _words: plurals made singular)
          "ketchup": "catsup", "tomato ketchup": "catsup",
          "mint": "spearmint fresh", "mint leave": "spearmint fresh", "fresh mint": "spearmint fresh",
          "fresh mint leave": "spearmint fresh",
          "bean sprout": "mung bean sprouted raw", "mung bean sprout": "mung bean sprouted raw",
          "red pepper flake": "spice pepper red cayenne", "crushed red pepper": "spice pepper red cayenne",
          "crushed red pepper flake": "spice pepper red cayenne", "chili flake": "spice pepper red cayenne",
          "red chili flake": "spice pepper red cayenne", "chile flake": "spice pepper red cayenne",
          "red bell pepper": "pepper sweet red raw", "green bell pepper": "pepper sweet green raw",
          "yellow bell pepper": "pepper sweet yellow raw", "orange bell pepper": "pepper sweet yellow raw",
          "potato": "potato flesh skin raw",
          "half half": "cream fluid half and half", "half half cream": "cream fluid half and half",
          "pepper": "spice pepper black", "peppercorn": "spice pepper black", "cracked pepper": "spice pepper black",
          "romaine": "lettuce co romaine raw", "romaine lettuce": "lettuce co romaine raw",
          "bell pepper": "pepper sweet raw", "poblano pepper": "pepper sweet green raw", "poblano": "pepper sweet green raw",
          "pepperoncini pepper": "pepper banana raw", "pepperoncini": "pepper banana raw",
          "french fry": "potato french fried", "fry": "potato french fried", "steak fry": "potato french fried steak",
          "sandwich bread": "white bread", "white sandwich bread": "white bread", "white bread": "bread white",
          "wheat sandwich bread": "bread whole wheat", "whole wheat sandwich bread": "bread whole wheat",
          "sourdough": "sourdough bread", "challah": "bread egg", "challah bread": "bread egg", "brioche": "bread egg",
          "bun": "roll hamburger plain", "hamburger bun": "roll hamburger plain", "burger bun": "roll hamburger plain",
          "hamburger roll": "roll hamburger plain", "hot dog bun": "roll hamburger plain", "hot dog roll": "roll hamburger plain",
          "green chily": "pepper hot chili green", "green chile": "pepper hot chili green",
          "green chile pepper": "pepper hot chili green", "ground pork": "pork fresh ground raw", "ham hock": "pork pickled hock", "chipotle pepper in adobo": "pepper hot chili red canned",
          "chipotle in adobo": "pepper hot chili red canned",
          "instant coffee": "beverage coffee instant regular powder", "instant espresso": "beverage coffee instant regular powder",
          "instant espresso powder": "beverage coffee instant regular powder", "instant coffee powder": "beverage coffee instant regular powder",
          "espresso powder": "beverage coffee instant regular powder",
          "ground coffee": "coffee brewed", "coffee ground": "coffee brewed", "coffee bean": "coffee brewed",  # only the water is drunk
          "espresso bean": "coffee brewed", "ground espresso": "coffee brewed",
          "piloncillo": "sugar brown", "panela": "sugar brown", "jaggery": "sugar brown", "muscovado": "sugar brown",
          "muscovado sugar": "sugar brown", "demerara sugar": "sugar turbinado", "raw sugar": "sugar turbinado",
          "erythritol": "sweetener zero calorie", "monk fruit sweetener": "sweetener zero calorie", "monk fruit": "sweetener zero calorie",
          "skim milk": "milk nonfat fluid", "fat free milk": "milk nonfat fluid", "nonfat milk": "milk nonfat fluid",
          "lowfat milk": "milk lowfat fluid", "low fat milk": "milk lowfat fluid", "reduced fat milk": "milk reduced fat fluid",
          "soy milk": "soymilk original vanilla", "unsweetened soy milk": "soymilk original vanilla unsweetened",
          "carton coconut milk": "beverage coconut milk sweetened", "coconut milk drink": "beverage coconut milk sweetened",
          "evaporated milk": "milk canned evaporated", "frozen pea": "pea green frozen", "pea": "pea green",
          "lemon zest": "lemon peel raw", "lime zest": "lemon peel raw", "orange zest": "orange peel raw",
          "dry mustard": "spice mustard seed ground", "mustard powder": "spice mustard seed ground",
          "desiccated coconut": "coconut meat dried not sweetened", "unsweetened coconut": "coconut meat dried not sweetened",
          "bbq sauce": "sauce barbecue", "barbecue sauce": "sauce barbecue",
          "greek yogurt": "yogurt greek plain whole milk", "plain greek yogurt": "yogurt greek plain whole milk",
          "strip steak": "beef short loin top loin steak lean and fat all grade raw",
          "ny strip steak": "beef short loin top loin steak lean and fat all grade raw",
          "new york strip steak": "beef short loin top loin steak lean and fat all grade raw",
          "beef top loin steak": "beef short loin top loin steak lean and fat all grade raw",
          "top loin steak": "beef short loin top loin steak lean and fat all grade raw",
          "crawfish": "crayfish farmed raw", "crawfish tail": "crayfish farmed raw", "crayfish tail": "crayfish farmed raw",
          "snow crab": "crab queen raw", "snow crab leg": "crab queen raw", "snow crab cluster": "crab queen raw",
          "daikon": "radish oriental raw", "daikon radish": "radish oriental raw",
          **{f"{how} {kind}rice": "rice white long grain regular enriched cooked"  # three times as heavy as it was dry
             for how in ("cooked", "steamed", "leftover") for kind in ("", "white ", "jasmine ", "basmati ")}}


def parseJSON(s):
    try:
        return json.loads(s) if s else None
    except (ValueError, TypeError):
        return None


def _food_nutrition(f: dict) -> Optional[dict]:
    """per100 for a catalog food: USDA rows have it; own foods only if their serving weight is known."""
    p = parseJSON(f.get("per100"))
    if isinstance(p, dict) and p.get("kcal") is not None:
        return p
    g = f.get("serving_g")
    if g and f.get("kcal") is not None:
        return {k: (f.get(k) or 0) * 100 / g for k in _NUTRI}
    return None


def _all_words(name: str) -> set:
    """_words of every comma part: 'Beef, strip steaks, raw' -> {beef, strip, steak, raw}."""
    return set().union(*(_words(part) for part in name.split(",")))


def _match_foods(item: str, prep: str = "", unit: str = "", scope: Optional[tuple[int, int]] = None) -> list[dict]:
    """Catalog foods for an ingredient, best first: all its words (then fewer: 'truffle marinara sauce' ->
    'marinara sauce'), the food named first ('Sugars', not 'Sugar-apples'), plain and raw before prepared
    foods, and the prep words and 'canned' for a can as tie-breaks. scope: whose foods (_foods_of).
    First only foods that are the thing itself: the words name it (not 'Pork, leg, rump half' for half-and-half) and it
    isn't a special version nobody asked for (_SPECIAL). Only when that finds nothing, the rest."""
    scope = scope or _food_scope()
    if "milk" in item.lower():  # _words drops the numbers
        item = re.sub(r"\b2\s*%", "reduced fat", re.sub(r"\b1\s*%", "lowfat", item))
    said = list(_words(item))
    words = [w for w in said if w not in _FORM_WORDS] or said
    words = _ALIAS.get(" ".join(words), " ".join(words)).split() if words else []
    if not words:
        return []
    can = _container(unit) == "can"
    extra = set(_words(prep)) | ({"canned"} if can else set()) | {"skinless"} & set(said)  # a cut word, but it's half the calories
    tries = [[w for w in words if w != "with"]]
    if "with" in words:  # 'green tea with honey' is tea: what comes first is tried before the rest
        first = words[:words.index("with")]
        words = [w for w in words if w != "with"]
        tries += [words[i:] for i in range(1, len(first))] + [first[i:] for i in range(len(first))]
    bare = [w for w in words if w not in _CUT_WORDS]
    if bare and bare != words:
        words = bare
        tries.append(words)
    n = len(words)
    tries += [words[i:] for i in range(1, n)] + [words[:j] for j in range(n - 1, 0, -1)] + [[w] for w in reversed(words)]
    seen, later = {}, []
    asked, lean = set(said) | set(words) | extra, _lean_asked(said, f"{item} {prep}")
    names = _food_names(scope)

    def whole_rows(best):
        with db() as con:
            full = {f["id"]: f for f in rows(con.execute(f"SELECT * FROM {_foods_of(scope)} WHERE id IN "
                                                         f"({','.join('?' * len(best))})", [f["id"] for f in best]))}
        return [full[f["id"]] for f in best if f["id"] in full]
    for ws in tries:
        whole = ws is tries[0] or ws == words
        if not ws or (not whole and len(ws) == 1 and ws[0] in _HOW):
            continue
        if whole or ws != ["pepper"]:  # 'poblano peppers' without the poblano aren't black pepper
            ws = _ALIAS.get(" ".join(ws), " ".join(ws)).split()  # 'applewood smoked bacon' -> ... 'bacon' -> pork bacon
        # LIKE-friendly: 'strawberry' -> 'strawberr' so 'Strawberries' is found too
        q = " ".join(w[:-1] if len(w) > 4 and w.endswith("y") else w for w in ws)
        if q in seen or len(q) < 3:
            continue
        qs = set(ws)
        stems = _stems(q)
        found = seen[q] = sorted((f for n, f in names if all(s in n for s in stems) and qs <= _all_words(f["name"])),
                                 key=_food_rank(q, stems))
        if not found:
            continue
        score = _match_score(qs, extra, can, lean)
        good = [f for f in found if _names_it(f["name"], qs, whole) and not _asks_more(f, asked | qs)]
        if good:
            return whole_rows(sorted(good, key=score)[:5])
        later.append(sorted(found, key=score)[:5])
    return whole_rows(later[0]) if later else []


def _name_parts(name: str) -> tuple[set, set]:
    """The words of what the food is and of the part after it: 'Fish, salmon, raw' -> salmon, raw ('fish' is only a group)."""
    parts = name.lower().split(",")
    if parts[0].strip() in _CATEGORIES and len(parts) > 1:  # 'Fish, salmon', 'Spices, pepper'
        parts = parts[1:]
    return set(_words(parts[0])), set(_words(parts[1])) if len(parts) > 1 else set()  # near: 'Oil, olive'


def _names_it(name: str, qs: set, whole: bool) -> bool:
    """Do these words say what the food is? One word left over from a longer name has to be the food itself."""
    head, near = _name_parts(name)
    if whole or len(qs) > 1:
        return bool(qs & (head | near)) or (len(qs) > 1 and bool(head & _MEATS))
    return bool(qs & head) or near == qs


def _seeded(f: dict) -> bool:
    """One of the generic foods the app adds itself (server/seed_foods.py): oat milk, sourdough bread..."""
    return (f.get("source"), f.get("source_id")) in seed_foods.KEYS


def _half_named(f: dict, asked: set) -> bool:
    """One of our own generic foods with only part of its name asked for: 'cashews' or 'milk' for cashew milk."""
    return _seeded(f) and not _all_words(f["name"]) - {"unsweetened", "fat", "style", "dry", "shredded", "bread", "measure", "like", "sugar"} <= asked


def _asks_more(f: dict, asked: set) -> bool:
    """A special version of the food that the ingredient doesn't ask for, or _half_named."""
    return _half_named(f, asked) or any(not set(_words(w)) <= asked for w in _SPECIAL.findall(f["name"].lower()))


_LEAN = re.compile(r"\b([6-9]\d)\s*(?:%|/\s*\d)")  # '85% lean', '80/20'


def _lean_asked(said: list[str], text: str) -> Optional[int]:
    """How lean the ground meat is that an ingredient names; ground beef that doesn't say is the ordinary 80%."""
    if "ground" not in said:
        return None
    if m := _LEAN.search(text):
        return int(m.group(1))
    return (90 if "lean" in _words(text) else 80) if "beef" in said else None


def _match_score(qs: set, extra: set, can: bool = False, lean: Optional[int] = None):
    def score(f):
        n = f["name"].lower()
        head, near = _name_parts(n)
        plain = re.sub(r"commercially prepared|prepared with (tap|distilled) water|packed in tomato juice", "", n)  # the ordinary shop loaf
        bad = len(set(_PROCESSED.findall(plain)) - extra - qs) + bool(_WITH.search(n) and not {"with"} & qs)
        bad += bool(_WHOLE_GRAIN.search(n)) and not {"wheat", "grain"} & (qs | extra)
        bad += "meat and skin" in n and "skinless" in qs | extra
        return (-(2 * len(qs & head) + 4 * (head == qs) + len(qs & near) + bool(near and near <= qs)
                  + len(set(_PLAIN.findall(n))) + 2 * len(extra & _all_words(n)) + 3 * (can and "canned" in n) - 3 * bad - 3 * bool(_BRAND.search(f["name"]))
                  - (abs(lean - int(m.group(1))) * .6 if lean and (m := _LEAN.search(n)) else 0)
                  - len({w for w in _LESS_PLAIN.findall(n) if not set(_words(w)) & (qs | extra)})), len(n))
    return score


def _container(unit: str) -> str:
    for w in re.findall(r"[a-z]+", (unit or "").lower()):
        w = w[:-1] if w.endswith("s") and w[:-1] in _CONTAINERS else w
        if w in _CONTAINERS:
            return _CONTAINERS[w]
    return ""


def _lead(label: str):
    """'1 cup chopped' -> (1.0, {cup, chopped}); no number -> 1."""
    m = _NUM.match(label or "")
    try:
        n, rest = (_num(m.group(1)), m.group(2)) if m else (1.0, label or "")
    except (ValueError, ZeroDivisionError):
        return None
    return (n, _all_words(rest), rest.lower()) if n else None


# A measure by volume: '1 cup, sliced', '½ cup', '1 serving 1/2 cup', '1 can 12 fl oz'
_VOL_LABEL = re.compile(rf"^(?:1 (?:serving|can|bottle)\b\W*)?({units.NUM})\s*(cup|tbsp|tablespoon|tsp|teaspoon|fl oz)s?\b(.*)$", re.I)
_VOL_TSP = {"cup": 48.0, "tbsp": 3.0, "tablespoon": 3.0, "tsp": 1.0, "teaspoon": 1.0, "fl oz": 6.0}


def _vol_grams(tsp: float, f: dict, said: set) -> Optional[float]:
    """Teaspoons → grams. said = the ingredient's words: 'shredded' cheese takes the '1 cup, shredded' measure, ground
    flaxseed the ground one."""
    best = None
    for n, p in enumerate(parseJSON(f.get("portions")) or []):
        m = _VOL_LABEL.match(units._fix_fracs(str(p.get("label") or "")).strip()) if p.get("g") else None
        if not m or not _num(m.group(1)):
            continue
        rest, u = _all_words(m.group(3)), m.group(2).lower()
        # '1 cup, whipped' heavy cream weighs half a cup of the liquid: only for a 'whipped' amount
        if "whipped" in rest and "whipped" not in said:
            continue
        num = _num(m.group(1))
        rank = (-len(rest & said), num < 1, -_VOL_TSP[u] if u != "fl oz" else 0, n)
        if best is None or rank < best[0]:
            best = (rank, p["g"] / (num * _VOL_TSP[u]))
    return best and tsp * best[1]


def _grams(qty: str, unit: str, f: dict, prep: str = "", item: str = "") -> Optional[float]:
    """Amount → grams using the food's measures. None if it can't be worked out (nothing is guessed
    for a can or bag with no size)."""
    unit = unit or ""
    try:
        m = _NUM.match(str(qty or ""))
        n = _num(m.group(1)) if m else None
    except (ValueError, ZeroDivisionError):
        n = None
    # a weight in the unit: '24oz Can', '(1/4-ounce) package', '4-ounce' each; 'cups (6 ounces)' in all
    w = _WEIGHT.search(unit)
    if w and n:
        g = _num(w.group(1)) * CONVERT[UNIT_ALIASES.get(w.group(2).lower(), w.group(2).lower().rstrip("s"))][1]
        return g if re.search(r"\w", unit[:w.start()].replace("(", "")) else n * g
    # '2 cups' with '6 ounces' in the prep note (units.norm_ing moves it there): the weight of it all
    pw = _WEIGHT.search(prep or "") if unit and n and UNIT_ALIASES.get(unit.lower()) not in ("oz", "lb", "g", "kg") else \
        re.search(_WEIGHT.pattern + r"\s+(?:in )?(?:total|all)\b", prep or "", re.I) if n else None  # '8 leaves (6 oz total)'
    if pw:
        return _num(pw.group(1)) * CONVERT[UNIT_ALIASES.get(pw.group(2).lower(), pw.group(2).lower().rstrip("s"))][1]
    t = _term(" ".join(x for x in (str(qty or ""), unit) if x))
    if not t:
        return None
    if t["key"] == "wt":
        return t["amt"]
    portions = [(p, l) for p in (parseJSON(f.get("portions")) or [])
                if p.get("g") and p.get("label") != "100 g" and (l := _lead(p["label"]))]
    portions.sort(key=lambda x: "yield from" in x[0]["label"])  # what a pound of chicken gives isn't a piece of it
    said = _all_words(f"{item}, {prep or ''}")
    if t["key"] == "vol":
        return _vol_grams(t["amt"], f, said)
    c = _container(unit)
    if c:  # 'Can': the food's typical shelf size ('15 oz can')
        for opt in re.split(r"\s*[·•\u00b7\ufffd]\s*", f.get("package") or ""):
            pw = _WEIGHT.search(opt)
            if pw and _container(opt) == c:
                return t["amt"] * _num(pw.group(1)) * CONVERT[UNIT_ALIASES.get(pw.group(2).lower(), "oz")][1]
        return None
    uw = {"leaf" if w == "leave" else w for w in _words(unit)} or said & {"leave"} and {"leaf"}  # '8 romaine leaves'
    if uw:  # '3 cloves', '6 large stalks'
        for p, l in portions:
            if uw <= l[1]:
                return t["amt"] * p["g"] / l[0]
        if uw - {"large", "medium", "small"}:
            return None
    pieces = [(p, l) for p, l in portions if not re.match(r"(cups?|tbsp|tsp|oz|lb|fl)\b", l[2])]
    for size in (*(uw or ()), "medium", "large", "small"):
        for p, l in pieces:
            if l[2].startswith(size):
                return t["amt"] * p["g"] / l[0]
    name = set(_words(item))
    named = [(p, l) for p, l in pieces if name & l[1]]  # '1 tortilla', not '1 enchilada'
    inches = re.search(r"\b(\d+)(?:-|\s*)(?:in|inch)\b", prep or "")
    for p, l in named if inches else []:  # '10 in' tortillas: '1 tortilla (approx 10" dia)'
        d = re.search(r'\b(\d+)(?:\s*-\s*(\d+)(?!/))?(?:[- ]\d/\d)?\s*"', p["label"])
        if d and int(d.group(1)) <= int(inches.group(1)) <= int(d.group(2) or d.group(1)):
            return t["amt"] * p["g"] / l[0]
    for p, l in sorted(named, key=lambda x: (not x[1][1] <= name, "medium" not in x[1][1])) or [
            x for size in ("nlea serving", "serving", "") for x in pieces if x[1][2].startswith(size)]:
        return t["amt"] * p["g"] / l[0]
    return f.get("serving_g") and t["amt"] * f["serving_g"]


_STEEPED = ({"cinnamon", "stick"}, {"star", "anise"}, {"bay", "leaf"}, {"bay", "leave"})  # taken out before eating


def _ing_counts(i: dict) -> bool:
    """An ingredient with an amount that has calories ('salt to taste', water and a cinnamon stick don't)."""
    if i.get("is_alt") or not (i.get("item") or "").strip() or not _NUM.match(str(i.get("qty") or "")):
        return False
    w = set(_words(i["item"]))
    if any(s <= w for s in _STEEPED):
        return False
    return not w - _all_words("lukewarm warm cold hot boiling") <= {"water", "ice"}


def _ing_nutrition(i: dict, scope: tuple[int, int]) -> Optional[tuple[dict, dict]]:
    """kcal/macros of one ingredient row as written, and what it was matched to; None when no catalog food
    can be weighed for its amount. A row with food_id (a swap or extra picked from the catalog) uses that food.
    scope: whose foods it is weighed against (_foods_of)."""
    foods = []
    if i.get("food_id"):
        with db() as con:
            f = _food_by_id(con, i["food_id"], scope)
        foods = [f] if f and _food_nutrition(f) else []
    if not (foods and _grams(i.get("qty"), i.get("unit", ""), foods[0], i.get("prep", ""), i["item"])):
        foods += _match_foods(i["item"], i.get("prep", ""), i.get("unit", ""), scope)
    # the best match the amount can be weighed for ('1 crown' needs a count measure)
    f, g = next(((f, g) for f in foods if (g := _grams(i.get("qty"), i.get("unit", ""), f, i.get("prep", ""), i["item"]))), (None, None))
    if not g:
        return None
    p = _food_nutrition(f) or {}
    # a library recipe is weighed with its own household's foods; others see the numbers, not that food's name
    known = f["household_id"] is None or _HH.get() is None or f["household_id"] in _food_scope()
    return ({k: (p.get(k) or 0) * g / 100 for k in _NUTRI},
            {"item": i["item"], "food": f["name"] if known else i["item"], "g": round(g)})


FRY_OIL_TBSP = 1.0  # deep-frying oil counted as eaten, tbsp per serving (breaded food soaks up ~10% of its weight)
_FRY = re.compile(r"deep[- ]?fr|\bfr(?:y|ies|ied|ying)\b", re.I)


def _fry_oil(i: dict, r: dict) -> bool:
    """An oil row that's for frying in: its prep says fry ('enough to deep fry the chicken'), or it's a cup or
    more and a step fries. Most of it stays in the pan."""
    w = _words(i.get("item") or "")
    if not w or w[-1] != "oil":
        return False
    if _FRY.search(i.get("prep") or ""):
        return True
    t = _term(f"{i.get('qty') or ''} {i.get('unit') or ''}")
    return bool(t and t["key"] == "vol" and t["amt"] >= 48
                and any(_FRY.search(s.get("text") or "") for s in r.get("steps") or []))


def _as_eaten(i: dict, r: dict) -> dict:
    """The row as it's eaten, for nutrition: its `eaten` amount when set ('0' = none of it), else for frying oil
    FRY_OIL_TBSP a serving (no more than the recipe uses), else as written. `eaten` on the result = the
    amount counted, `fry` = it's the frying default."""
    e = str(i.get("eaten") or "").strip()
    if e:
        m = _NUM.match(e)
        try:
            n = _num(m.group(1)) if m else 0
        except (ValueError, ZeroDivisionError):
            n = 0
        return {**i, "qty": m.group(1) if n else "", "unit": m.group(2).strip() if n else "", "eaten": e}
    if not _fry_oil(i, r):
        return i
    tbsp = FRY_OIL_TBSP * (float(r.get("servings") or 1) or 1)
    t = _term(f"{i.get('qty') or ''} {i.get('unit') or ''}")
    if t and t["key"] == "vol":
        tbsp = min(tbsp, t["amt"] / 3)
    n = f"{round(tbsp * 2) / 2:g}" if tbsp >= 1 else f"{round(tbsp * 3, 2):g}"
    unit = "tbsp" if tbsp >= 1 else "tsp"
    return {**i, "qty": n, "unit": unit, "eaten": f"{n} {unit}", "fry": 1}


def estimate_nutrition(r: dict) -> dict:
    """Per-serving kcal/macros from the ingredients; 'used' and 'missed' say what was counted.
    Ingredients with no amount ('salt to taste') are left out without counting as missed.
    Amounts are as eaten (`_as_eaten`: frying oil mostly stays in the pan)."""
    tot = dict.fromkeys(_NUTRI, 0.0)
    used, missed = [], []
    scope = _recipe_foods(r)
    for i in r.get("ingredients") or []:
        i = _as_eaten(i, r)
        if not _ing_counts(i):
            continue
        res = _ing_nutrition(i, scope)
        if not res:
            missed.append(i["item"])
            continue
        for k in _NUTRI:
            tot[k] += res[0][k]
        used.append({**res[1], **({"eaten": i["eaten"], "fry": i.get("fry", 0)} if i.get("eaten") else {})})
    if not used:
        return {"used": [], "missed": missed}
    n = float(r.get("servings") or 1) or 1
    return {**{k: round(v / n, 1) for k, v in tot.items()}, "used": used, "missed": missed}


# Meal changes: what one person did differently this time (no bacon, light mayo, a slice of cheese on top).
# mods = {"skip": [key], "swap": {key: {item, qty, unit, food_id, fridge_id, pick}}, "add": [{item, qty, unit,
# food_id, fridge_id}]}; key = the ingredient's clean_item, lowercased, so reordering the recipe keeps them.
# Skips and swaps change the batch (shared by its servings); extras are on that person's plate.
# pick = the ready choice a swap is ('milk/oat', server/swaps.py). Two marks only live on the way to the app and back:
# a swap with "always": 1 comes from the person's always choices, and "own": [key] keeps the recipe's own ingredient
# although they always use something else. Only recipe_usual keeps "own"; nothing keeps "always".

def _ing_key(item: str) -> str:
    return clean_item((item or "")[:SHORT_TEXT]).lower()


def _parse_mods(m) -> dict:
    if isinstance(m, str):
        m = parseJSON(m)
    if not isinstance(m, dict):
        return {}

    def part(x, swap=False):
        p = {k: str(x.get(k) or "").strip()[:SHORT_TEXT] for k in ("item", "qty", "unit")} | \
            {k: int(x[k]) for k in ("food_id", "fridge_id") if re.fullmatch(r"[0-9]{1,15}", str(x.get(k) or ""))}
        if swap and (pick := swaps.valid_pick(x.get("pick"), p["item"])):
            p |= {"pick": pick, **({"always": 1} if x.get("always") else {})}
        return p
    skip = sorted({_ing_key(str(x)) for x in m.get("skip") or [] if _ing_key(str(x))})
    swap = {_ing_key(str(k)): part(v, True) for k, v in (m.get("swap") or {}).items()
            if isinstance(v, dict) and str(v.get("item") or "").strip() and _ing_key(str(k)) not in skip}
    add = [part(a) for a in m.get("add") or [] if isinstance(a, dict) and str(a.get("item") or "").strip()]
    own = sorted({k for x in m.get("own") or [] if (k := _ing_key(str(x))) and k not in skip and k not in swap})
    return {k: v for k, v in (("skip", skip), ("swap", swap), ("add", add), ("own", own)) if v}


def _mods_json(m) -> str:
    """What is saved with a meal: the changes, without the marks (see above)."""
    m = _parse_mods(m)
    m.pop("own", None)
    for s in m.get("swap", {}).values():
        s.pop("always", None)
    return json.dumps(m) if m else ""


def _swapped(i: dict, s: dict) -> dict:
    """The ingredient row with the swap in place; the original amount when the swap gives none. A swap to the
    same ingredient is just a new amount, so the row keeps its variety, prep and food."""
    if _ing_key(s["item"]) == _ing_key(i["item"]) and not s.get("food_id"):
        return {**i, "qty": s["qty"] or i.get("qty"), "unit": s["unit"] if s["qty"] else i.get("unit", ""),
                "fridge_id": s.get("fridge_id") or i.get("fridge_id")}
    return {**i, "item": s["item"], "qty": s["qty"] or i.get("qty"), "unit": s["unit"] if s["qty"] else i.get("unit", ""),
            "prep": swaps.kept_prep(s.get("pick"), i.get("prep")), "variety": "", "food_id": s.get("food_id"), "fridge_id": s.get("fridge_id"),
            "pick": s.get("pick"), **_swap_eaten(i, s)}


def _swap_eaten(i: dict, s: dict) -> dict:
    """A row that's only partly eaten (sugar in a brine) keeps the same part of a ready choice's own amount. Bacon's part is
    the fat that cooks out, which turkey and plant-based bacon don't have."""
    e = str(i.get("eaten") or "").strip()
    if not e or not s.get("pick"):
        return {}
    if s["pick"].startswith("bacon/"):
        return {"eaten": ""}
    was, part, new = _term(f"{i.get('qty') or ''} {i.get('unit') or ''}"), _term(e), _term(f"{s['qty']} {s['unit']}")
    if not (was and part and new and was["amt"] and part["key"] == was["key"]):
        return {}
    return {"eaten": f"{new['amt'] / new['f'] * part['amt'] / was['amt']:.3f} {s['unit']}"}


def _extra_row(a: dict) -> dict:
    return {"item": a["item"], "qty": a["qty"] or "1", "unit": a["unit"], "prep": "", "variety": "",
            "food_id": a.get("food_id"), "fridge_id": a.get("fridge_id")}


def mods_delta(r: dict, mods, servings: float = 1) -> dict:
    """How much the changes add (negative = take away) to `servings` of the recipe; 'missed' = changes that
    couldn't be weighed (then that swap counts as no change). What the recipe says is weighed with the recipe's
    foods, as in its estimate; what the person put in instead or added, with their own household's."""
    m = _parse_mods(mods)
    theirs, ours = _recipe_foods(r), _food_scope()
    d, missed = dict.fromkeys(_NUTRI, 0.0), []
    share = float(servings or 1) / (float(r.get("servings") or 1) or 1)
    skip, swap = set(m.get("skip", [])), m.get("swap", {})

    def val(i, scope):
        v = _row_value(i, r, scope)
        if v is None:
            missed.append(i["item"])
        return v
    for i in r.get("ingredients") or []:
        if i.get("is_alt"):
            continue
        k = _ing_key(i["item"])
        if k in skip:
            old, new = val(i, theirs), dict.fromkeys(_NUTRI, 0.0)
        elif k in swap:
            s = swap[k]
            same = _ing_key(s["item"]) == k and not s.get("food_id")  # only another amount of it
            old, new = val(i, theirs), val(_swapped(i, s), theirs if same else ours)
        else:
            continue
        if old is not None and new is not None:
            for n in _NUTRI:
                d[n] += (new[n] - old[n]) * share
    for a in m.get("add", []):
        v = val(_extra_row(a), ours)
        for n in _NUTRI:
            d[n] += (v or {}).get(n, 0)
    return {**{k: round(v, 1) for k, v in d.items()}, "missed": missed}


# ---- ready choices (server/swaps.py): which ones each ingredient has, as swaps that can go straight into mods

_CHOICE_FOODS: dict[tuple, tuple] = {}  # scope -> (foods_version, {(source, source_id): food}), like _NAMES


def _choice_foods(scope: tuple[int, int]) -> dict[tuple[str, str], dict]:
    """The foods the choices use, in this household's own version when it has one."""
    with db() as con:
        v = con.execute("SELECT value FROM meta WHERE key='foods_version'").fetchone()
        v, have = v and v[0], _CHOICE_FOODS.get(scope)
        if have and have[0] == v:
            return have[1]
        ids = {f for c in swaps.CHOICES.values() for f in (c["food"].values() if isinstance(c["food"], dict) else [c["food"]])}
        got = {(f["source"], f["source_id"]): f for f in rows(con.execute(
            f"SELECT * FROM {_foods_of(scope)} WHERE source IN ('{swaps.USDA}', '{swaps.AVERAGE}') AND source_id IN "
            f"({','.join('?' * len(ids))}) ORDER BY household_id IS NOT NULL", [i for _, i in ids])) if _food_nutrition(f)}
    if len(_CHOICE_FOODS) > 7:
        _CHOICE_FOODS.clear()
    _CHOICE_FOODS[scope] = (v, got)
    return got


def _choice_amount(row: dict, c: dict, variant: str, food: dict, own_g: float) -> Optional[tuple[str, str]]:
    """How much of a choice does the job of what the row says: ('', '') = the same amount, None = can't be said.
    own_g = what the row weighs as written."""
    t = _term(f"{row.get('qty') or ''} {row.get('unit') or ''}")
    if not t:
        return None
    vol, wt, each = (swaps.by(c[k], variant) if c[k] is not None else None for k in ("vol", "wt", "each"))
    counted = t["key"] not in ("vol", "wt") and "inner" not in t
    if each:  # so many for each egg, slice, bun, tortilla
        n = t["amt"] if counted and units.canon(t["key"]) in ("", "each", "piece", "slice", "strip", "large", "medium", "small") else \
            swaps.count_of(row, variant, own_g)
        if not n:
            return None
        if c["unit"] in CONVERT:
            return swaps.volume(n * each * CONVERT[c["unit"]][1])
        q = swaps.pieces(n * each)
        return q, units.unit_for(c["unit"], q)
    if t["key"] == "stick":  # butter
        t = {"key": "vol", "amt": t["amt"] * 24}
    elif (vol if t["key"] == "vol" else wt if t["key"] == "wt" else vol == wt and c["pieces"]) == 1 and \
            _grams(row.get("qty"), row.get("unit") or "", food, swaps.kept_prep(c["pick"], row.get("prep")), swaps.by(c["item"], variant)):
        return "", ""
    if t["key"] == "vol":
        q, u = swaps.volume(t["amt"] * vol)
        if _grams(q, u, food):
            return q, u
    return swaps.weight(own_g * wt, metric=(UNIT_ALIASES.get((row.get("unit") or "").lower()) in ("g", "kg")))


def _row_value(i: dict, r: dict, scope: tuple[int, int]) -> Optional[dict]:
    """The calories and macros a row adds to the batch; None when it can't be weighed."""
    i = _as_eaten(i, r)
    if not _ing_counts(i):
        return dict.fromkeys(_NUTRI, 0.0)
    res = _ing_nutrition(i, scope)
    return res and res[0]


def _row_choices(r: dict, only: Optional[dict] = None) -> dict:
    """{ingredient key: {group, label, ask, place, own (the choice the recipe has, if it is one), own_label, choices}} for the rows
    with ready choices. A choice is the swap to put in mods ({item, qty, unit, food_id, pick}) with its label, kind, prep,
    kcal = the difference a serving, and its notes. Only for a row with an amount that can be weighed, and a food that can.
    only = {group: choice}: just those (_always_for)."""
    theirs, ours = _recipe_foods(r), _food_scope()
    foods, share, out = _choice_foods(ours), 1 / (float(r.get("servings") or 1) or 1), {}
    for key, o in swaps.offers(r).items():
        g, v = o["group"], o["variant"]
        want = o["choices"] if only is None else [c for c in o["choices"] if c == only.get(g)]
        if not want or any(not _ing_counts(i) for i in o["rows"]):
            continue
        own = [_ing_nutrition(_as_eaten(i, r), theirs) for i in o["rows"]]
        if any(not x or not x[1]["g"] for x in own):
            continue
        whole = [_ing_nutrition(i, theirs) if i.get("eaten") else x for i, x in zip(o["rows"], own)]  # bacon: what's bought, not what's left of it
        if any(not x or not x[1]["g"] for x in whole):
            continue
        before, got = sum(x[0]["kcal"] for x in own), []
        for k in want:
            c = swaps.CHOICES[f"{g}/{k}"]
            f = foods.get(swaps.by(c["food"], v))
            amounts = f and {_choice_amount(i, c, v, f, x[1]["g"]) for i, x in zip(o["rows"], whole)}
            if not amounts or None in amounts or len(amounts) > 1:
                continue  # a swap says one amount for every row of that name
            (q, u), = amounts
            s = {"item": swaps.by(c["item"], v), "qty": q, "unit": u, "food_id": f["id"], "pick": f"{g}/{k}"}
            new = [_ing_nutrition(_as_eaten(_swapped(i, s), r), ours) for i in o["rows"]]
            if any(not x or not x[1]["g"] or x[1]["food"] != f["name"] for x in new):
                continue
            got.append({**s, "key": k, "label": c["label"], "kind": c["kind"], "temp": c["temp"], "note": swaps.by(c["note"], v) or "",
                        "prep": swaps.kept_prep(s["pick"], o["rows"][0].get("prep")),
                        "kcal": round((sum(x[0]["kcal"] for x in new) - before) * share, 1),
                        "steps": {k2: t for k2 in ("use", "bake", "cook") if (t := swaps.step_text(c, k2, o["place"], v))}})
        if got:
            mine = swaps.CHOICES.get(f"{g}/{o['own']}")
            out[key] = {"group": g, "label": swaps.GROUPS[g]["label"], "ask": swaps.GROUPS[g].get("ask", ""), "place": o["place"], "own": o["own"] if mine else "",
                        "own_label": swaps.own_label(g, o["own"], o["rows"][0]), "choices": got}
    return out


def _always_for(con, pid: Optional[int], r: dict) -> dict:
    """{ingredient key: swap} from what this person always uses, where this recipe offers it."""
    want = {x["grp"]: x["choice"] for x in con.execute("SELECT grp, choice FROM swap_always WHERE profile_id=?", (pid or -1,))}
    return {k: {f: c[f] for f in ("item", "qty", "unit", "food_id", "pick")} | {"always": 1}
            for k, v in (_row_choices(r, want) if want else {}).items() for c in v["choices"]}


def _start_mods(con, pid: Optional[int], rid) -> dict:
    """The changes a recipe starts with for a person who hasn't said otherwise this time: their usual for it, then what
    they always use for the ingredients the usual says nothing about. {} without a person."""
    if not pid or not rid:
        return {}
    u = one(con.execute("SELECT mods FROM recipe_usual WHERE profile_id=? AND recipe_id=?", (pid, rid)))
    m = _parse_mods(u and u["mods"])
    said = {*m.get("skip", []), *m.get("swap", {}), *m.get("own", [])}
    more = {k: s for k, s in _always_for(con, pid, _full_recipe(con, rid)).items() if k not in said} \
        if con.execute("SELECT 1 FROM swap_always WHERE profile_id=?", (pid,)).fetchone() else {}
    return {**m, "swap": {**more, **m.get("swap", {})}} if more else m


def _apply_mods(r: dict, mods) -> dict:
    """The recipe as made this time: skipped rows gone, swaps in place, extras at the end (extra=1)."""
    m = _parse_mods(mods)
    if not m:
        return r
    skip, swap, out = set(m.get("skip", [])), m.get("swap", {}), []
    for i in r.get("ingredients") or []:
        k = _ing_key(i["item"])
        if i.get("is_alt") or k not in skip:
            out.append(_swapped(i, swap[k]) if not i.get("is_alt") and k in swap else i)
    out += [_extra_row(a) | {"extra": 1} for a in m.get("add", [])]
    return {**r, "ingredients": out}


def _recipe_nutrition(con, rid: int, servings: float, mods=None) -> dict:
    """kcal/macros for `servings` of a recipe (typed-in values, else the estimate) with the changes applied."""
    r = one(con.execute("SELECT * FROM recipes WHERE id=?", (rid,)))
    if not r:
        return {}
    r = with_estimate(r)
    out = {k: round(r[TYPED_COLS[k]] * servings, 1) for k in _NUTRI if r.get(TYPED_COLS[k]) is not None}
    if _parse_mods(mods):
        d = mods_delta(_full_recipe(con, rid), mods, servings)
        out = {k: round(max(0.0, v + d[k]), 1) for k, v in out.items()}
    return out


def save_estimate(rid: int, calc: Optional[dict] = None) -> None:
    """Store the estimate on the recipe so lists, the plan and logging have calories too."""
    if calc is None:
        with db() as con:
            calc = estimate_nutrition(_full_recipe(con, rid))
    with db(True) as con:
        con.execute(f"UPDATE recipes SET {', '.join(f'{c}=?' for c in EST_COLS.values())} WHERE id=?",
                    [calc.get(k) for k in EST_COLS] + [rid])


ESTIMATES = "estimates_v2"  # a new name works every saved estimate out again, once, at the next start


def _backfill_estimates() -> None:
    """At start: estimate every recipe that has none saved yet, and once (meta ESTIMATES) every recipe: the way foods are
    matched changed. Kept only when it got through them all, so a restart in the middle starts over."""
    try:
        with db() as con:
            again = not con.execute("SELECT 1 FROM meta WHERE key=?", (ESTIMATES,)).fetchone()
            ids = [r[0] for r in con.execute(f"SELECT id FROM recipes WHERE {'1' if again else 'est_kcal IS NULL'} AND EXISTS "
                                             "(SELECT 1 FROM ingredients i WHERE i.recipe_id=recipes.id)")]
        for rid in ids:
            save_estimate(rid)
        if again:
            with db(True) as con:
                con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES(?, '1')", (ESTIMATES,))
    except Exception as e:  # never take the server down over an estimate
        print(f"estimate backfill: {e}", flush=True)


threading.Thread(target=_backfill_estimates, daemon=True).start()


@app.get("/api/notes", dependencies=auth)
def list_notes():
    with db() as con:
        return rows(con.execute("SELECT * FROM notes WHERE household_id=? ORDER BY updated_at DESC", (hh(),)))


@app.post("/api/notes", dependencies=auth)
def add_note(body: dict):
    data = _clean(body, {"title", "body", "kind"})
    data["created_at"] = data["updated_at"] = now()
    with db(True) as con:
        return {"id": _insert(con, "notes", data)}


@app.put("/api/notes/{nid}", dependencies=auth)
def update_note(nid: int, body: dict):
    data = _clean(body, {"title", "body", "kind"})
    data["updated_at"] = now()
    with db(True) as con:
        _update(con, "notes", nid, data)
    return {"ok": True}


@app.delete("/api/notes/{nid}", dependencies=auth)
def delete_note(nid: int):
    with db(True) as con:
        con.execute("DELETE FROM notes WHERE id=? AND household_id=?", (nid, hh()))
    return {"ok": True}


# ---------------------------------------------------------------- photos

ALLOWED_IMG = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif",
               "image/heic": ".heic"}
MAX_PHOTO = 15 * 1024 * 1024
# Short step clips (cook mode). The quick tunnel refuses bodies over 100 MB.
ALLOWED_VID = {"video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov"}
MAX_CLIP = 60 * 1024 * 1024


@app.get("/api/photos", dependencies=auth)
def list_photos(request: Request, kind: str = "", recipe_id: Optional[int] = None):
    # Every picture this household added: recipes, foods and steps (not clips). Diary pictures are only listed for
    # the signed-in person who took them or whose diary has them. Found online: only a recipe's, not others' covers.
    rv, ra = _rvis()
    me = _me(request) or -1
    sql = (f"SELECT p.*, r.title AS recipe_title FROM photos p LEFT JOIN recipes r ON r.id=p.recipe_id AND {rv} "
           "WHERE ("
           "(p.household_id=? AND (p.kind<>'meal' OR p.profile_id=? "
           "OR p.id IN (SELECT photo_id FROM diary WHERE profile_id=? AND photo_id IS NOT NULL)) "
           "AND (p.kind<>'step' OR (p.content_type LIKE 'image/%' AND COALESCE(p.source_url,'')=''))) "
           "OR (p.household_id IS NULL AND r.id IS NOT NULL AND p.kind NOT IN ('step','meal') "
           "AND COALESCE(p.item_key,'')=''))")
    args: list = [*ra, hh(), me, me]
    if kind == "personal":  # diary and step pictures are the household's own too
        sql += " AND p.kind IN ('personal','meal','step')"
    elif kind:
        sql += " AND p.kind=?"
        args.append(kind)
    if recipe_id:
        sql += " AND p.recipe_id=?"
        args.append(recipe_id)
    with db() as con:
        return rows(con.execute(sql + " ORDER BY p.id DESC", args))


@app.post("/api/photos", dependencies=auth, summary="Upload a photo or clip. A food's picture (item) is this household's own; the owner's is everyone's")
async def upload_photo(request: Request, file: UploadFile = File(...), kind: str = Form("personal"),
                       caption: str = Form(""), recipe_id: Optional[int] = Form(None), item: str = Form(""),
                       shared: bool = Form(False)):
    ext = ALLOWED_IMG.get(file.content_type or "")
    clip = kind == "step" and (file.content_type or "") in ALLOWED_VID
    if clip:
        ext = ALLOWED_VID[file.content_type]
    if not ext:
        raise HTTPException(400, "unsupported video type (MP4, WebM or MOV)" if kind == "step"
                            and (file.content_type or "").startswith("video/") else "unsupported image type")
    size = file.size or 0  # the form is already in a temporary file (BodyLimit bounds that), so nothing is read to know it
    if size > (MAX_CLIP if clip else MAX_PHOTO):
        raise HTTPException(413, "clip too large (60 MB max: keep it under a minute)" if clip else "photo too large (15 MB max)")
    # Every picture is for something: a recipe, a food, a diary entry or a recipe step (those two are linked when the
    # entry or recipe is saved; _sweep_unlinked takes the ones that never are).
    key = item_key(item) if item.strip() and kind not in ("meal", "step") else ""
    if kind not in ("meal", "step") and not key:
        with db() as con:
            if not (recipe_id and one(con.execute(f"SELECT id FROM recipes r WHERE id=? AND {_rvis()[0]}",
                                                  (recipe_id, *_rvis()[1])))):
                raise HTTPException(400, "Say what the picture is of: a recipe or a food.")
    _hh_hit("upload")
    with db() as con:
        _photo_room(con, size)
    name = f"{int(time.time())}_{secrets.token_hex(4)}{ext}"
    with open(PHOTO_DIR / name, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            out.write(chunk)
    if kind == "meal":  # a diary meal photo: private to the household, never on a recipe
        recipe_id, shared = None, False
    # a food's picture is this household's own, except the owner's: those are everyone's
    shared = _library_keeper() if key else shared and kind not in ("step", "meal")
    me = _me(request)
    with _new_file(name), db(True) as con:
        if recipe_id and not one(con.execute(f"SELECT id FROM recipes r WHERE id=? AND {_rvis()[0]}",
                                             (recipe_id, *_rvis()[1]))):
            recipe_id = None
        pid = _insert(con, "photos", {"recipe_id": None if kind == "step" else recipe_id,
                                      "kind": kind if kind in PHOTO_KINDS else "personal", "caption": caption, "filename": name,
                                      "content_type": file.content_type, "created_at": now(), "item_key": key,
                                      "household_id": hh(), "shared": int(shared), "profile_id": me, "bytes": size})
    return {"id": pid, "shared": int(shared)}


PHOTO_KINDS = ("personal", "professional", "step", "meal")
KEEPER_PICTURE = "Everyone sees that food picture, so only the owner can change it. You can upload your own."


def _is_shared(p: dict) -> bool:
    """Found online, or shared with everyone by its household."""
    return p["household_id"] is None or bool(p["shared"])


def _changeable_photo(con, pid: int) -> Optional[dict]:
    """A photo this household may edit or remove: its own; or one found online for its own recipes (a step's picture:
    when no other household's recipe uses it). A food picture everyone sees is the library keeper's to change (409).
    A diary picture is only for who may write that diary. None if it's gone; 404 if it's someone else's."""
    p = one(con.execute("SELECT * FROM photos WHERE id=?", (pid,)))
    if not p:
        return None
    if p["item_key"] and _is_shared(p):
        if not _library_keeper():
            raise HTTPException(409, KEEPER_PICTURE)
        return p
    if p["household_id"] == hh() and (p["kind"] != "meal" or _meal_photo_mine(con, p)):
        return p
    if p["household_id"] is None:
        owners = {r[0] for r in con.execute(
            "SELECT household_id FROM recipes WHERE id=?1 OR (?1 IS NULL AND id IN (SELECT recipe_id FROM steps WHERE photo_id=?2))",
            (p["recipe_id"], pid))}
        if owners and all(_may_change(o) for o in owners):
            return p
    raise HTTPException(404, "photo not found")


@app.put("/api/photos/{pid}", dependencies=auth)
def update_photo(pid: int, body: dict):
    data = _clean(body, {"recipe_id", "kind", "caption"})
    if "kind" in data and data["kind"] not in ("personal", "professional"):
        data.pop("kind")
    with db(True) as con:
        p = _changeable_photo(con, pid)
        if not p:
            raise HTTPException(404, "photo not found")
        if p["kind"] in ("meal", "step") or p["item_key"]:  # what these are for doesn't change here: only the caption
            data.pop("kind", None)
            data.pop("recipe_id", None)
        # it can move to another recipe, never to none: no picture is left without something it is for
        if "recipe_id" in data and not (data["recipe_id"] and one(con.execute(
                f"SELECT id FROM recipes r WHERE id=? AND {_rvis()[0]}", (data["recipe_id"], *_rvis()[1])))):
            data.pop("recipe_id")
        old = p["recipe_id"]
        if p["household_id"] is None and "recipe_id" in data and data["recipe_id"] != old:
            # one found online belongs to its recipe: it only moves between our own recipes
            _own_recipe(con, data["recipe_id"])
        _update(con, "photos", pid, data)
        if "recipe_id" in data and data["recipe_id"] != old:  # votes were for a picture of the other recipe
            con.execute("DELETE FROM photo_votes WHERE photo_id=?", (pid,))
            _uncover(con, pid)
            _recompute_cover(con, old)
    return {"ok": True}


@app.get("/api/photos/{pid}/file", dependencies=auth)
def photo_file(pid: int):
    with db() as con:
        p = _seen_photo(con, pid)
    if not p:
        raise HTTPException(404)
    path = PHOTO_DIR / Path(p["filename"]).name
    if not path.exists():
        raise HTTPException(404)
    # Kept by the browser for a day, but not a picture from someone else's diary: they may stop sharing it, or get the app.
    theirs = p["kind"] == "meal" and p["profile_id"] != _ME.get()
    return FileResponse(path, media_type=p["content_type"], headers={
        "Cache-Control": "private, no-store" if theirs else "private, max-age=86400"})


@app.delete("/api/photos/{pid}", dependencies=auth)
def delete_photo(pid: int):
    with db(True) as con:
        p = _changeable_photo(con, pid)
        con.execute("DELETE FROM photos WHERE id=?", (pid,))
        _uncover(con, pid)
        con.execute("UPDATE diary SET photo_id=NULL WHERE photo_id=?", (pid,))
        con.execute("UPDATE steps SET photo_id=NULL WHERE photo_id=?", (pid,))
        if p:
            _recompute_cover(con, p["recipe_id"])
    if p:
        _unlink_photos([p["filename"]])
    return {"ok": True}


# ---------------------------------------------------------------- sharing and voting
# A household can share its recipe photos with everyone. Each person picks one favourite picture per
# recipe or food (photo_votes: voting for another moves the vote), and the most-voted one is the default:
# for a recipe it is written into cover_photo_id (_recompute_cover; a tie keeps the current cover, no
# votes leave the cover the owner picked); for a food _with_item_photos orders by votes, then newest.

def _subject(p: dict) -> Optional[str]:
    if p.get("item_key"):
        return "i:" + p["item_key"]
    if p.get("recipe_id") and p.get("kind") not in ("step", "meal"):
        return f"r:{p['recipe_id']}"
    return None


def _votable(p: dict) -> bool:
    return bool(_subject(p)) and _is_shared(p)


def _uncover(con, pid: int) -> None:
    con.execute("UPDATE recipes SET cover_photo_id=NULL WHERE cover_photo_id=?", (pid,))


def _recompute_cover(con, rid: Optional[int]) -> None:
    """The recipe's most-voted picture becomes its cover. No votes: the cover stays as it is."""
    if not rid:
        return
    tops = rows(con.execute(
        "SELECT p.id, COUNT(*) AS n FROM photo_votes v JOIN photos p ON p.id=v.photo_id "
        "WHERE v.subject=? AND p.recipe_id=? GROUP BY p.id ORDER BY n DESC, p.id", (f"r:{rid}", rid)))
    if not tops:
        return
    r = one(con.execute("SELECT cover_photo_id FROM recipes WHERE id=?", (rid,)))
    if not r:
        return
    best = [t["id"] for t in tops if t["n"] == tops[0]["n"]]
    if r["cover_photo_id"] not in best:
        con.execute("UPDATE recipes SET cover_photo_id=? WHERE id=?", (best[0], rid))


def _cover_picked(con, rid: int, pid: int, me: Optional[int]) -> None:
    """The owner set a cover: it is shown to everyone, so it is shared. Once people have voted, the
    owner's pick counts as their vote, and the votes decide."""
    p = one(con.execute("SELECT * FROM photos WHERE id=?", (pid,)))
    if not p:
        return
    if p["recipe_id"] == rid and p["kind"] not in ("step", "meal"):
        con.execute("UPDATE photos SET shared=1 WHERE id=?", (pid,))
    if me and con.execute("SELECT 1 FROM photo_votes WHERE subject=?", (f"r:{rid}",)).fetchone():
        con.execute("INSERT OR REPLACE INTO photo_votes(profile_id, subject, photo_id, created_at) VALUES(?,?,?,?)",
                    (me, f"r:{rid}", pid, now()))
        _recompute_cover(con, rid)


def _with_votes(con, photos: list[dict], me: Optional[int]) -> list[dict]:
    """Adds votes, my_vote, votable, own (this household's: it may stop sharing or delete it), by (first name of who
    shared it) and, for a food's picture, can_change (one everyone sees is the library keeper's to remove)."""
    ids = [p["id"] for p in photos]
    if not ids:
        return photos
    n = {r[0]: r[1] for r in con.execute(
        f"SELECT photo_id, COUNT(*) FROM photo_votes WHERE photo_id IN ({_in(ids)}) GROUP BY photo_id", ids)}
    mine = {r[0] for r in con.execute(
        f"SELECT photo_id FROM photo_votes WHERE profile_id=? AND photo_id IN ({_in(ids)})", (me or 0, *ids))}
    who = [p["profile_id"] for p in photos if p.get("profile_id")]
    names = {r[0]: (r[1] or "").split(" ")[0] for r in con.execute(
        f"SELECT id, name FROM profiles WHERE id IN ({_in(who)})", who)} if who else {}
    for p in photos:
        p.update(votes=n.get(p["id"], 0), my_vote=int(p["id"] in mine), votable=int(_votable(p)),
                 own=int(p["household_id"] == hh()), by=names.get(p.get("profile_id"), ""))
        if p.get("item_key"):
            p["can_change"] = int(_library_keeper() if _is_shared(p) else p["own"])
    return photos


@app.post("/api/photos/{pid}/vote", dependencies=auth, summary="Vote for this picture as your favourite of its recipe or food")
def vote_photo(pid: int, request: Request):
    me = _require_me(request)
    with db(True) as con:
        p = _seen_photo(con, pid)
        if not p or not _votable(p):
            raise HTTPException(404, "photo not found")
        con.execute("INSERT OR REPLACE INTO photo_votes(profile_id, subject, photo_id, created_at) VALUES(?,?,?,?)",
                    (me, _subject(p), pid, now()))
        if not p["item_key"]:
            _recompute_cover(con, p["recipe_id"])
    return {"ok": True}


@app.delete("/api/photos/{pid}/vote", dependencies=auth, summary="Take back your vote for this picture")
def unvote_photo(pid: int, request: Request):
    me = _require_me(request)
    with db(True) as con:
        p = one(con.execute("SELECT * FROM photos WHERE id=?", (pid,)))
        con.execute("DELETE FROM photo_votes WHERE profile_id=? AND photo_id=?", (me, pid))
        if p and not p["item_key"]:
            _recompute_cover(con, p["recipe_id"])
    return {"ok": True}


@app.post("/api/photos/{pid}/share", dependencies=auth,
          summary="Share one of this household's photos with everyone ({shared: false} stops); a diary meal photo needs recipe_id")
def share_photo(pid: int, body: dict, request: Request):
    on = bool(body.get("shared", True))
    with db(True) as con:
        p = one(con.execute("SELECT * FROM photos WHERE id=? AND household_id=?", (pid, hh())))
        # one from the diary only by who it is of: not even of someone without the app, whose name would go with it
        if not p or p["kind"] == "meal" and (not _meal_photo_mine(con, p) or p["profile_id"] not in (None, _me(request))):
            raise HTTPException(404, "photo not found")
        if p["kind"] == "step":
            raise HTTPException(400, "A step's picture is seen by everyone who sees its recipe.")
        if p["item_key"] and not _library_keeper():
            raise HTTPException(409, "Food pictures are only for your household. The owner picks the ones everyone sees.")
        data: dict = {"shared": int(on)}
        if on and p["kind"] == "meal":
            # a diary photo onto its recipe: no longer a private meal photo, so deleting the entry keeps it
            rid = body.get("recipe_id")
            if not rid or not one(con.execute(f"SELECT id FROM recipes r WHERE id=? AND {_rvis()[0]}", (rid, *_rvis()[1]))):
                raise HTTPException(400, "Which recipe is it a photo of?")
            data |= {"kind": "personal", "recipe_id": int(rid)}
        if on and not p["profile_id"]:
            data["profile_id"] = _me(request)
        _update(con, "photos", pid, data)
        if not on:  # others can't see it any more, so it can't keep their votes or stay the cover
            con.execute("DELETE FROM photo_votes WHERE photo_id=?", (pid,))
            _uncover(con, pid)
            _recompute_cover(con, p["recipe_id"])
    return {"ok": True}


@app.post("/api/recipes/{rid}/photos/{pid}/remove", dependencies=auth,
          summary="Recipe owner: take another household's shared photo off this recipe (it stays in their photos)")
def remove_recipe_photo(rid: int, pid: int):
    """Another household's photo isn't ours to delete, so it is only detached: no recipe, not shared (back in
    the sharer's own gallery), its votes and any cover spot gone. Own and found-online photos use DELETE."""
    with db(True) as con:
        _own_recipe(con, rid)
        p = _seen_photo(con, pid)
        if not p or p["recipe_id"] != rid:
            raise HTTPException(404, "photo not found")
        if p["household_id"] is None or p["household_id"] == hh():
            raise HTTPException(400, "That's your own photo: delete it instead.")
        con.execute("UPDATE photos SET recipe_id=NULL, shared=0 WHERE id=?", (pid,))
        con.execute("DELETE FROM photo_votes WHERE photo_id=?", (pid,))
        _uncover(con, pid)
        _recompute_cover(con, rid)
    return {"ok": True}


@app.get("/api/items/photos", dependencies=auth,
         summary="The pictures of one food ('White rice') everyone sees and this household's own, with votes; the default first")
def item_photos(name: str, request: Request):
    key = item_key(name)
    with db() as con:
        ps = rows(con.execute(f"SELECT * FROM photos p WHERE item_key=? AND {RECIPE_PHOTO} ORDER BY id DESC",
                              (key, hh()))) if key else []
        _with_votes(con, ps, _me(request))
    ps.sort(key=lambda p: (_is_shared(p), -p["votes"]))  # stable: our own, most votes, newest (as _with_item_photos)
    return ps


# ---------------------------------------------------------------- photo scanning
# Scanning costs money (Claude API), so it is off unless the owner approves a device. Approving
# needs ADMIN_PIN from the PC's .env and hands the device its own token (sent as X-Scan-Token);
# only a hash is stored.

def _check_pin(pin) -> None:
    if not ADMIN_PIN:
        raise HTTPException(412, "Set ADMIN_PIN in the PC's .env first (then restart MealPrepAPI).")
    taken = _rate_take(("pin", 5, 600, "Too many wrong PINs. Wait 10 minutes."))
    if not secrets.compare_digest(str(pin or "").strip().encode(), ADMIN_PIN.encode()):
        time.sleep(1)
        raise HTTPException(401, "Wrong PIN")
    _rate_back(taken)


def _scan_device(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    with db() as con:
        return one(con.execute("SELECT id, label, profile_id FROM scan_devices WHERE token_hash=?", (_token_hash(token),)))


@app.get("/api/scan/status", dependencies=auth, summary="Is photo scanning turned on for this device?")
def scan_status(request: Request):
    d = _scan_device(request.headers.get("X-Scan-Token"))
    me = _me(request)
    if d and me and d["profile_id"] != me:  # so it goes when they delete their account (its label can hold their name)
        with db_quiet() as con:
            con.execute("UPDATE scan_devices SET profile_id=? WHERE id=?", (me, d["id"]))
    return {"enabled": bool(d), "label": d["label"] if d else ""}


@app.post("/api/scan/devices", dependencies=auth, summary="Owner (with ADMIN_PIN): allow a device to scan; returns its token")
def scan_device_add(body: dict, request: Request):
    _check_pin(body.get("pin"))
    label = (body.get("label") or "").strip()[:60] or "A device"
    token, me = secrets.token_urlsafe(24), _me(request)
    with db(True) as con:
        did = _insert(con, "scan_devices", {"label": label, "token_hash": _token_hash(token), "created_at": now(),
                                              "profile_id": me})
    return {"id": did, "label": label, "token": token}


@app.post("/api/scan/devices/list", dependencies=auth, summary="Owner (with ADMIN_PIN): devices allowed to scan")
def scan_device_list(body: dict):
    _check_pin(body.get("pin"))
    with db() as con:
        return rows(con.execute("SELECT id, label, created_at, last_used, uses FROM scan_devices ORDER BY id"))


@app.post("/api/scan/devices/{did}/revoke", dependencies=auth, summary="Owner (with ADMIN_PIN): stop a device scanning")
def scan_device_revoke(did: int, body: dict):
    _check_pin(body.get("pin"))
    with db(True) as con:
        con.execute("DELETE FROM scan_devices WHERE id=?", (did,))
    return {"ok": True}


# ---------------------------------------------------------------- households
# Someone new starts their own (household_create), or the operator adds one (household_add) and passes its invite code on.

def _new_household(con, name: str) -> int:
    return con.execute("INSERT INTO households(name, created_at) VALUES(?,?)", (name[:60], now())).lastrowid


@app.get("/api/household", dependencies=auth, summary="Your household")
def my_household():
    with db() as con:
        h = one(con.execute("SELECT id, name, share_kitchen, share_grocery, share_recipes FROM households WHERE id=?",
                            (hh(),)))
        home = one(con.execute("SELECT name FROM households WHERE id=1")) or {"name": ""}
    h = h or {"id": hh(), "name": ""}
    shared = [k for k in SHARE_KEYS if h.pop(f"share_{k}", 0)] if hh() != 1 else []
    # owner: may manage households (with the PIN, as _owner checks): the operator, wherever they live
    return {**h, "owner": _OPERATOR.get(), "shared": shared, "shared_with": home["name"] if shared else ""}


# What a household can share with the owner's (household 1). Shared kitchen and grocery rows are
# stored as household 1's (see _scope_for); recipes stay with whoever added them.
SHARE_KEYS = ("kitchen", "grocery", "recipes")


def _set_sharing(con, hid: int, body: dict) -> None:
    """Turn sharing on or off. On: the household's own rows join the owner's list (grocery rows merge
    like any add). Off: the shared list stays with the owner and the household starts an empty one;
    its usual kinds and favourites are copied so it keeps them."""
    h = _other_household(con, hid)
    for k in SHARE_KEYS:
        if k not in body or bool(body[k]) == bool(h[f"share_{k}"]):
            continue
        on = bool(body[k])
        con.execute(f"UPDATE households SET share_{k}=? WHERE id=?", (int(on), hid))
        if k == "kitchen":
            if on:
                con.execute("UPDATE fridge SET household_id=1 WHERE household_id=?", (hid,))
                con.execute(f"INSERT OR IGNORE INTO item_use(household_id, {ITEM_USE_COLS}) SELECT 1, {ITEM_USE_COLS} "
                            "FROM item_use WHERE household_id=?", (hid,))
                con.execute("DELETE FROM item_use WHERE household_id=?", (hid,))
            else:  # its meals no longer hold food in the owner's kitchen
                con.execute("DELETE FROM plan_use WHERE plan_id IN (SELECT id FROM plan WHERE household_id=?)", (hid,))
                con.execute(f"INSERT OR IGNORE INTO item_use(household_id, {ITEM_USE_COLS}) SELECT ?, {ITEM_USE_COLS} "
                            "FROM item_use WHERE household_id=1", (hid,))
        elif k == "grocery":
            if on:
                open_ = rows(con.execute("SELECT * FROM grocery WHERE household_id=? AND checked=0 ORDER BY id", (hid,)))
                con.execute("DELETE FROM grocery WHERE household_id=? AND checked=0", (hid,))
                con.execute("UPDATE grocery SET household_id=1 WHERE household_id=?", (hid,))
                _grocery_add(con, open_)  # an owner's request, so these land on household 1's list
                con.execute("INSERT OR IGNORE INTO item_pref(household_id, vkey, variety) "
                            "SELECT 1, vkey, variety FROM item_pref WHERE household_id=?", (hid,))
                con.execute("DELETE FROM item_pref WHERE household_id=?", (hid,))
                _prices_move(con, hid, 1)
            else:
                con.execute("INSERT OR IGNORE INTO item_pref(household_id, vkey, variety) "
                            "SELECT ?, vkey, variety FROM item_pref WHERE household_id=1", (hid,))
                for t, cols in PRICE_KEYED.items():  # its own stores and choices; the prices stay with the shared list
                    con.execute(f"INSERT OR IGNORE INTO {t}(household_id, {cols}) SELECT ?, {cols} FROM {t} WHERE household_id=1", (hid,))
        else:
            if on:
                con.execute("INSERT OR IGNORE INTO recipe_fav(household_id, recipe_id) "
                            "SELECT 1, recipe_id FROM recipe_fav WHERE household_id=?", (hid,))
                con.execute("DELETE FROM recipe_fav WHERE household_id=?", (hid,))
            else:
                con.execute("INSERT OR IGNORE INTO recipe_fav(household_id, recipe_id) "
                            "SELECT ?, recipe_id FROM recipe_fav WHERE household_id=1", (hid,))


def _owner(body: dict) -> None:
    """Operator actions: an operator's account with the ADMIN_PIN. Being an operator opens no household's data."""
    if not _OPERATOR.get():
        raise HTTPException(409, "Only the operator can do that.")
    _check_pin((body or {}).get("pin"))


def _other_household(con, hid: int) -> dict:
    h = one(con.execute("SELECT * FROM households WHERE id=? AND id<>1", (hid,)))
    if not h:
        raise HTTPException(404, "household not found")
    return h


@app.post("/api/households/list", dependencies=auth_account, summary="Owner (with ADMIN_PIN): all households, without names")
def households_list(body: dict):
    _owner(body)
    with db() as con:
        return rows(con.execute("SELECT h.id, h.created_at, h.share_kitchen, h.share_grocery, h.share_recipes, "
                                "(SELECT COUNT(*) FROM profiles p WHERE p.household_id=h.id) AS people, "
                                "EXISTS(SELECT 1 FROM profiles p WHERE p.household_id=h.id AND p.account_id IS NOT NULL) AS has_account "
                                "FROM households h ORDER BY h.id"))


@app.post("/api/households", dependencies=auth,
          summary="Owner (with ADMIN_PIN): add a household; returns an invite code for its first person")
def household_add(body: dict):
    _owner(body)
    name = (body.get("name") or "").strip()[:60]
    if not name:
        raise HTTPException(400, "name required")
    with db(True) as con:
        hid = _new_household(con, name)
        _set_sharing(con, hid, _clean(body.get("share") or {}, set(SHARE_KEYS)))
        return {"id": hid, "name": name, "code": _new_invite(con, hid, None)["code"]}


@app.post("/api/households/{hid}/sharing", dependencies=auth,
          summary="Owner (with ADMIN_PIN): which lists (kitchen, grocery, recipes) a household shares with the owner's")
def household_sharing(hid: int, body: dict):
    _owner(body)
    with db(True) as con:
        _set_sharing(con, hid, _clean(body.get("share") or {}, set(SHARE_KEYS)))
    return {"ok": True}


@app.post("/api/households/{hid}/invite", dependencies=auth,
          summary="Owner (with ADMIN_PIN): a new invite code for a household nobody can sign in to yet")
def household_invite(hid: int, body: dict):
    _owner(body)
    with db(True) as con:
        _other_household(con, hid)
        if one(con.execute("SELECT id FROM profiles WHERE household_id=? AND account_id IS NOT NULL LIMIT 1", (hid,))):
            raise HTTPException(409, "Its people invite others themselves, from their own Settings.")
        # only the newest code works: once its first person is in, nobody else comes in with one the operator made
        con.execute("DELETE FROM invites WHERE household_id=? AND used_at IS NULL", (hid,))
        return {"id": hid, "code": _new_invite(con, hid, None)["code"]}


@app.post("/api/households/{hid}/rename", dependencies=auth, summary="Owner (with ADMIN_PIN): rename a household")
def household_rename(hid: int, body: dict):
    _owner(body)
    name = (body.get("name") or "").strip()[:60]
    if not name:
        raise HTTPException(400, "name required")
    with db(True) as con:
        con.execute("UPDATE households SET name=? WHERE id=?", (name, hid))
    return {"ok": True}


@app.post("/api/households/{hid}/delete", dependencies=auth,
          summary="Owner (with ADMIN_PIN): remove a household and its data (kept = its recipes that stay for households that use them)")
def household_delete(hid: int, body: dict):
    _owner(body)
    return {"ok": True, "kept": _remove_household(hid)}


@app.post("/api/profiles/{pid}/move", dependencies=auth,
          summary="Owner (with ADMIN_PIN): move one of your people (diary, weights) to another household")
def profile_move(pid: int, body: dict):
    _owner(body)
    to = int(body.get("household_id") or 0)
    with db(True) as con:
        p = _own(con, "profiles", pid, "person")
        _other_household(con, to)
        if one(con.execute("SELECT id FROM profiles WHERE household_id=? AND lower(trim(name))=lower(trim(?))",
                           (to, p["name"]))):
            raise HTTPException(409, f"That household already has a {p['name']}.")
        con.execute("DELETE FROM invites WHERE profile_id=? AND used_at IS NULL", (pid,))  # they open the old household
        con.execute("UPDATE profiles SET household_id=? WHERE id=?", (to, pid))
        con.execute("UPDATE photos SET household_id=? WHERE kind='meal' AND id IN "
                    "(SELECT photo_id FROM diary WHERE profile_id=?)", (to, pid))
    return {"ok": True}


def _preview_items(found: list[dict], start: date | None = None) -> list[dict]:
    """Scanned names -> review rows: non-food dropped, storage place and use-by dates filled in."""
    items = []
    for it in found:
        name = (it.get("name") or "").strip()
        if not name:
            continue
        aisle = guess_aisle(name)
        if aisle in shelf_life.NON_FOOD_AISLES:
            continue
        info = shelf_life.classify(name, aisle)
        loc = it.get("where") if it.get("where") in LOCATIONS else info["location"]
        items.append({**{k: v for k, v in it.items() if k in ("raw",)},
                      "name": name, "qty": (it.get("qty") or "").strip(), "location": loc, "kind": info["kind"],
                      "expires": {k: shelf_life.expiry(info, k, start) for k in LOCATIONS}})
    return items


def _day(s) -> date | None:
    try:
        d = date.fromisoformat(str(s or "")[:10])
    except ValueError:
        return None
    return d if d <= date.today() else None


@app.post("/api/fridge/preview", dependencies=auth,
          summary="Names read from a receipt -> where each goes and its use-by date (non-food dropped). Saves nothing")
def fridge_preview(body: dict):
    return {"items": _preview_items([i for i in (body.get("items") or []) if isinstance(i, dict)], _day(body.get("date")))}


# ------------------------------------------------------------------ store prices (from receipts)
# Prices are compared for packaged goods; fresh food (quality differs from store to store) only shows
# its prices unless the household picks otherwise. A household can pick a store per aisle or per item.
NO_COMPARE = {"Produce", "Meat & Seafood", "Bakery & Bread"}
# (stores.shared isn't here: a store that joins or leaves another household's list is offered to others only when somebody
# there turns that on again)
PRICE_KEYED = {"price_alias": "from_key, to_key", "stores": "name, created_at, place_id, maps_url, address", "price_pref": "key, value",
               "receipt_names": "rkey, name"}


def _prices_move(con, src: int, dst: int) -> None:
    con.execute("UPDATE prices SET household_id=? WHERE household_id=?", (dst, src))
    for t, cols in PRICE_KEYED.items():
        con.execute(f"INSERT OR IGNORE INTO {t}(household_id, {cols}) SELECT ?, {cols} FROM {t} WHERE household_id=?", (dst, src))
        if t == "stores":  # both had it, and only the other one knew where it is
            for s in rows(con.execute("SELECT * FROM stores WHERE household_id=?", (src,))):
                _keep_place(con, dst, s["name"], s)
        con.execute(f"DELETE FROM {t} WHERE household_id=?", (src,))


def _upc_check(d11: str) -> int:
    s = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(d11))
    return (10 - s % 10) % 10


def price_code(code: str) -> str:
    """A receipt's item code -> a key that means the same product at any store, or '' (store-only or misread).
    UPC-A must pass its check digit (OCR misreads one digit often); 11 digits = a UPC printed without it.
    Produce PLUs: 4 digits 3xxx/4xxx, 9 + that for organic (kept apart from conventional)."""
    c = re.sub(r"\D", "", code or "")
    if len(c) == 13 and c[0] == "0":
        c = c[1:]
    if len(c) == 11:
        c += str(_upc_check(c))
    if len(c) == 12 and _upc_check(c[:11]) == int(c[11]):
        return "upc:" + c
    if (len(c) == 4 and c[0] in "34") or (len(c) == 5 and c[0] == "9" and c[1] in "34"):
        return "plu:" + c
    return ""


def _rkeys(code, raw) -> list[str]:
    """Where a receipt line's own name is remembered: its product code (when it checks out), and its letters
    (the same store prints the same line the same way; a misread code still finds it)."""
    letters = re.sub(r"[^a-z]", "", str(raw or "").lower())
    return [k for k in (price_code(code), "raw:" + letters[:80] if len(letters) >= 4 else "") if k]


def _remember_name(con, keys: list[str], name: str) -> None:
    for k in keys:
        con.execute("INSERT INTO receipt_names(household_id, rkey, name) VALUES(?,?,?) "
                    "ON CONFLICT(household_id, rkey) DO UPDATE SET name=excluded.name", (gh(), k, name))


@app.post("/api/prices/names", dependencies=auth, summary="Names this household gave these receipt lines before ([{code, raw}] -> names or null)")
def prices_names(body: dict):
    with db() as con:
        known = {r["rkey"]: r["name"] for r in con.execute("SELECT rkey, name FROM receipt_names WHERE household_id=?", (gh(),))}
        alias = {r["from_key"]: r["to_key"] for r in con.execute("SELECT from_key, to_key FROM price_alias WHERE household_id=?", (gh(),))}
    out = []
    for it in body.get("items") or []:
        it = it if isinstance(it, dict) else {}
        keys = _rkeys(it.get("code"), it.get("raw"))
        out.append(next((known[k] for k in [alias.get(k, k) for k in keys] + keys if k in known), None))
    return {"names": out}


def name_pkey(name: str) -> str:
    w = sorted(set(_words(name)))
    return "n:" + " ".join(w) if w else ""


def _store_name(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()[:60]


def _price_groups(con, hid: int) -> tuple[list[dict], dict]:
    prefs = {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM price_pref WHERE household_id=?", (hid,))}
    groups: dict[str, dict] = {}
    for r in con.execute("SELECT * FROM prices WHERE household_id=? ORDER BY bought DESC, id DESC", (hid,)):
        g = groups.get(r["pkey"])
        if not g:
            g = groups[r["pkey"]] = {"key": r["pkey"], "name": r["name"], "code": r["code"], "aisle": guess_aisle(r["name"]),
                                     "n": 0, "latest": {}}
        g["n"] += 1
        if r["store"] not in g["latest"]:  # newest per store
            g["latest"][r["store"]] = {k: r[k] for k in ("id", "store", "paid", "regular", "qty", "unit", "unit_price", "bought", "raw")}
    for g in groups.values():
        g["mode"] = _price_mode(prefs, g["key"], g["aisle"])
        g["suggest"] = _suggest(g["mode"], g["latest"])
        g["latest"] = sorted(g["latest"].values(), key=lambda x: (x["unit_price"] is None, x["unit_price"] or 0))
    return sorted(groups.values(), key=lambda g: g["name"].lower()), prefs


def _price_mode(prefs: dict, key: str, aisle: str) -> str:
    """The item's own pick, else its aisle's, else: compare (packaged: it has a barcode), but only show
    prices for fresh food, whose quality differs between stores."""
    return prefs.get(key) or prefs.get("aisle:" + aisle) or (
        "cheapest" if key.startswith("upc:") or aisle not in NO_COMPARE else "none")


def _suggest(mode: str, latest: dict) -> Optional[dict]:
    """Where to buy it: the household's store for it, else the lowest price per unit (same unit only)."""
    if mode.startswith("store:"):
        st = mode[6:]
        return {"store": st, "why": "pick", **({k: latest[st][k] for k in ("paid", "unit_price", "unit")} if st in latest else {})}
    if mode != "cheapest" or not latest:
        return None
    units_ = [x["unit"] for x in latest.values() if x["unit_price"] is not None]
    if not units_:
        return None
    unit = max(set(units_), key=units_.count)
    best = min((x for x in latest.values() if x["unit"] == unit and x["unit_price"] is not None),
               key=lambda x: (x["unit_price"], -(x["id"])))
    return {"store": best["store"], "why": "cheapest" if len(latest) > 1 else "only",
            "paid": best["paid"], "unit_price": best["unit_price"], "unit": unit}


@app.post("/api/prices/receipt", dependencies=auth, summary="Save the prices read from a receipt (store + date + items)")
def prices_receipt(body: dict):
    store = _store_name(body.get("store"))
    if not store:
        raise HTTPException(400, "Which store is the receipt from?")
    day = _day(body.get("date")) or date.today()
    saved = skipped = 0
    with db(True) as con:
        alias = {r["from_key"]: r["to_key"] for r in con.execute("SELECT from_key, to_key FROM price_alias WHERE household_id=?", (gh(),))}
        con.execute("INSERT OR IGNORE INTO stores(household_id, name, created_at) VALUES(?,?,?)", (gh(), store, now()))
        for it in body.get("items") or []:
            if not isinstance(it, dict):
                continue
            name = re.sub(r"\s+", " ", str(it.get("name") or "")).strip()[:120]
            try:
                paid = round(float(it.get("paid")), 2)
                qty = float(it.get("qty") or 1) or 1
                regular = round(float(it["regular"]), 2) if it.get("regular") not in (None, "") else None
            except (TypeError, ValueError):
                continue
            key = price_code(it.get("code")) or name_pkey(name)
            if not name or paid <= 0 or not key:
                continue
            key = alias.get(key, key)
            raw = str(it.get("raw") or "")[:200]
            if one(con.execute("SELECT 1 FROM prices WHERE household_id=? AND store=? AND bought=? AND raw=? AND paid=?",
                               (gh(), store, day.isoformat(), raw, paid))):
                skipped += 1  # the same receipt read again
                continue
            if it.get("fixed"):  # the household fixed this line's name: read it that way next time
                _remember_name(con, _rkeys(it.get("code"), raw), name)
            unit = "lb" if str(it.get("unit") or "").lower() in ("lb", "lbs") else "kg" if str(it.get("unit") or "").lower() == "kg" else "ea"
            con.execute("INSERT INTO prices(household_id, store, pkey, code, name, raw, paid, regular, qty, unit, unit_price, bought, created_at) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (gh(), store, key, re.sub(r"\D", "", str(it.get("code") or ""))[:14], name, raw, paid, regular, qty, unit,
                         round(paid / qty, 2), day.isoformat(), now()))
            saved += 1
    return {"saved": saved, "skipped": skipped, "store": store}


@app.get("/api/prices", dependencies=auth, summary="Every item's latest price at each store, and where to buy it")
def prices_list():
    with db() as con:
        groups, prefs = _price_groups(con, gh())
        stores = rows(con.execute(
            "SELECT s.name, COUNT(p.id) AS n, MAX(p.bought) AS last, s.place_id, s.maps_url, s.address, s.shared "
            "FROM stores s LEFT JOIN prices p "
            "ON p.household_id=s.household_id AND p.store=s.name WHERE s.household_id=? GROUP BY s.name ORDER BY s.name COLLATE NOCASE", (gh(),)))
    return {"groups": groups, "stores": stores, "prefs": prefs, "aisles": [a for a in dict.fromkeys(a for a, _ in AISLES)],
            "no_compare": sorted(NO_COMPARE)}


@app.get("/api/prices/stores", dependencies=auth, summary="The household's stores (for the receipt sheet)")
def prices_stores_list():
    with db() as con:
        return [r["name"] for r in con.execute(
            "SELECT name FROM stores WHERE household_id=? UNION SELECT DISTINCT store FROM prices WHERE household_id=? "
            "ORDER BY 1 COLLATE NOCASE", (gh(), gh()))]


@app.get("/api/prices/item", dependencies=auth, summary="Every saved price of one item, newest first")
def prices_item(key: str):
    with db() as con:
        return rows(con.execute("SELECT * FROM prices WHERE household_id=? AND pkey=? ORDER BY bought DESC, id DESC", (gh(), key)))


@app.get("/api/prices/grocery", dependencies=auth, summary="For each open grocery row: its prices and where to buy it")
def prices_grocery():
    with db() as con:
        groups, prefs = _price_groups(con, gh())
        items = rows(con.execute("SELECT id, name, aisle FROM grocery WHERE household_id=? AND checked=0", (gh(),)))
    gw = [(g, set(_words(g["name"]))) for g in groups]
    out = {}
    for it in items:
        want = set(_words(item_key(it["name"]))) or set(_words(it["name"]))
        aisle = it["aisle"] or guess_aisle(it["name"])
        fkey = food_pref_key(it["name"])
        own = prefs.get(fkey, "")  # picked on the grocery list for this food ("eggs" -> Frederick's); wins over the rest
        # the item's words all in a priced name ("eggs" -> "large white eggs"): fewest extra words, then newest.
        # Fresh food only matches its own aisle (strawberries aren't the freeze-dried ones).
        hits = [(len(w - want), -max(x["id"] for x in g["latest"]), g) for g, w in gw
                if want and want <= w and (aisle not in NO_COMPARE or g["aisle"] == aisle)]
        g = min(hits, key=lambda h: h[:2])[2] if hits else None
        if g:
            mode = own or g["mode"]
            sg = _suggest(mode, {x["store"]: x for x in g["latest"]}) if own else g["suggest"]
            out[it["id"]] = {"key": g["key"], "name": g["name"], "mode": mode, "suggest": sg, "prices": g["latest"],
                             "food_key": fkey, "own": own}
        else:
            mode = own or _price_mode(prefs, "", aisle)
            if mode.startswith("store:"):
                out[it["id"]] = {"key": "", "mode": mode, "suggest": {"store": mode[6:], "why": "pick"}, "prices": [],
                                 "food_key": fkey, "own": own}
            elif own:  # Cheapest / Just show prices picked, but no prices saved for it yet
                out[it["id"]] = {"key": "", "mode": mode, "suggest": None, "prices": [], "food_key": fkey, "own": own}
    return out


def food_pref_key(name: str) -> str:
    """Where a store picked on the grocery list is kept: the food itself (its words without sizes or
    descriptors), so "Eggs", "eggs (dozen)" and next week's eggs all follow the same pick."""
    k = item_key(name)
    return "food:" + k if k else ""


@app.put("/api/prices/pref", dependencies=auth, summary="Where to buy an aisle, item or food (food: a grocery item's name): cheapest, none, store:<name>, or '' (default)")
def prices_pref(body: dict):
    key, value = str(body.get("key") or "").strip(), str(body.get("value") or "").strip()
    if body.get("food"):
        key = food_pref_key(str(body["food"]))
    if not key:
        raise HTTPException(400, "Which aisle, item or food is this store for?")
    if value and value not in ("cheapest", "none") and not (value.startswith("store:") and _store_name(value[6:])):
        raise HTTPException(400, "Pick a store, Cheapest or Just show prices.")
    with db(True) as con:
        if value:
            con.execute("INSERT INTO price_pref(household_id, key, value) VALUES(?,?,?) "
                        "ON CONFLICT(household_id, key) DO UPDATE SET value=excluded.value", (gh(), key, value))
            if value.startswith("store:"):
                con.execute("INSERT OR IGNORE INTO stores(household_id, name, created_at) VALUES(?,?,?)", (gh(), _store_name(value[6:]), now()))
        else:
            con.execute("DELETE FROM price_pref WHERE household_id=? AND key=?", (gh(), key))
    return {"ok": True}


@app.post("/api/prices/merge", dependencies=auth, summary="Two price rows are the same item: 'from' joins 'to' (and later receipts follow)")
def prices_merge(body: dict):
    src, dst = str(body.get("from") or ""), str(body.get("to") or "")
    if not src or not dst or src == dst:
        raise HTTPException(400, "from and to")
    with db(True) as con:
        con.execute("UPDATE prices SET pkey=? WHERE household_id=? AND pkey=?", (dst, gh(), src))
        con.execute("UPDATE price_alias SET to_key=? WHERE household_id=? AND to_key=?", (dst, gh(), src))
        con.execute("INSERT INTO price_alias(household_id, from_key, to_key) VALUES(?,?,?) "
                    "ON CONFLICT(household_id, from_key) DO UPDATE SET to_key=excluded.to_key", (gh(), src, dst))
        con.execute("UPDATE OR IGNORE price_pref SET key=? WHERE household_id=? AND key=?", (dst, gh(), src))
    return {"ok": True}


@app.put("/api/prices/rename", dependencies=auth, summary="Rename an item on the Prices page (all its rows)")
def prices_rename(body: dict):
    key, name = str(body.get("key") or ""), re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:120]
    if not key or not name:
        raise HTTPException(400, "key and name")
    with db(True) as con:
        con.execute("UPDATE prices SET name=? WHERE household_id=? AND pkey=?", (name, gh(), key))
        keys = [key] if key.startswith(("upc:", "plu:")) else []
        for r in con.execute("SELECT DISTINCT code, raw FROM prices WHERE household_id=? AND pkey=?", (gh(), key)):
            keys += _rkeys(r["code"], r["raw"])
        _remember_name(con, list(dict.fromkeys(keys)), name)
    return {"ok": True}


@app.delete("/api/prices/{pid}", dependencies=auth)
def prices_delete(pid: int):
    with db(True) as con:
        con.execute("DELETE FROM prices WHERE id=? AND household_id=?", (pid, gh()))
    return {"ok": True}


# ---- where a store is (Google Maps)
# A household can tie a store to its place on Google Maps, by a search (GET /api/places, needs the owner's GOOGLE_MAPS_KEY)
# or a pasted link (POST /api/places/link, needs nothing). What is kept: the place ID, the name the person confirmed, a link
# this server builds itself (places.link, so nobody can hand others some other address), and the street address only when
# it was in the pasted link: Google's terms don't let an app keep the ones its search answers with.
MAX_SHARED_STORES = 50  # per household


def _store_place(body: dict, name: str) -> Optional[dict]:
    """The place in a POST /api/prices/stores body: its columns, or None when the body doesn't say (an older app, or only
    another change). {} = taken off the map."""
    if "place_id" not in body and "maps_url" not in body:
        return None
    pid, url = str(body.get("place_id") or "").strip(), str(body.get("maps_url") or "").strip()
    if url:
        try:
            p = places.read(url)
        except places.NotAPlace as e:
            raise HTTPException(400, str(e))
        if p["place_id"] or not pid:
            return {k: p[k] for k in ("place_id", "maps_url", "address")}
    if not pid:
        return {}
    if not places.PLACE_ID.fullmatch(pid):
        raise HTTPException(400, "That isn't a place on Google Maps.")
    return {"place_id": pid, "maps_url": places.link(name, "", pid), "address": ""}


def _keep_place(con, hid: int, name: str, was: Optional[dict]) -> bool:
    """Two stores became one: it takes over where the other one (`was`) is, if it didn't know that itself."""
    return bool(was and was["maps_url"] and con.execute(
        "UPDATE stores SET place_id=?, maps_url=?, address=? WHERE household_id=? AND name=? AND maps_url=''",
        (was["place_id"], was["maps_url"], was["address"], hid, name)).rowcount)


@app.get("/api/places", dependencies=auth,
         summary="Find a store on Google Maps by name or street. on=false: no search here (no key), paste a link instead")
def places_search(request: Request, q: str = ""):
    me, q = _require_me(request), re.sub(r"\s+", " ", q).strip()[:120]
    if not places.key():
        return {"on": False, "results": []}
    if len(q) < 3:
        return {"on": True, "results": []}
    _place_hit("places", me)
    try:
        return {"on": True, "results": places.search(q)}
    except places.Unreachable as e:  # its text is a status or the kind of error, never the key or the answer
        print(f"[{now()}] Google Maps search failed: {e}", flush=True)
        raise HTTPException(424, "Google Maps search isn't working right now. Paste a Maps link, or type the store's name.")


@app.post("/api/places/link", dependencies=auth, summary="Read a pasted Google Maps link: {url} -> name, address, maps_url, place_id")
def places_link(body: dict, request: Request):
    me = _require_me(request)
    if not isinstance(body.get("url"), str) or not body["url"].strip():
        raise HTTPException(400, "Paste a Google Maps link.")
    _place_hit("places-link", me)
    try:
        return places.resolve(body["url"])
    except places.NotAPlace as e:
        raise HTTPException(400, str(e))
    except places.Unreachable:
        raise HTTPException(424, places.NO_ANSWER)


@app.get("/api/stores/shared", dependencies=auth,
         summary="Stores other households let others find (never whose they are), without the places you have")
def stores_shared(request: Request, q: str = ""):
    _place_hit("stores-shared", _require_me(request))
    words, sql, args = q.split()[:8], "", []
    for w in words:
        sql += " AND (s.name LIKE ? ESCAPE '\\' OR s.address LIKE ? ESCAPE '\\')"
        args += ["%" + re.sub(r"([\\%_])", r"\\\1", w[:60]) + "%"] * 2
    with db() as con:
        found = rows(con.execute(
            "SELECT s.name, s.address, s.maps_url, s.place_id FROM stores s WHERE s.shared=1 AND s.place_id<>'' AND s.household_id<>? "
            f"AND s.place_id NOT IN (SELECT place_id FROM stores WHERE household_id=?){sql} "
            "ORDER BY s.name COLLATE NOCASE, s.address='', s.place_id", (gh(), gh(), *args)))
    out: dict = {}
    for f in found:  # one place shared by several households shows once
        out.setdefault(f["place_id"], f)
    return list(out.values())[:30]


@app.post("/api/prices/stores", dependencies=auth,
          summary="Add a store, or rename one (old -> name), or remove one (remove: true, with its prices). place_id / maps_url: "
                  "where it is on Google Maps ('' = nowhere); shared: may other households find it")
def prices_stores(body: dict):
    name, old = _store_name(body.get("name")), _store_name(body.get("old"))
    place = None if body.get("remove") else _store_place(body, name)
    with db(True) as con:
        if body.get("remove"):
            con.execute("DELETE FROM stores WHERE household_id=? AND name=?", (gh(), name))
            con.execute("DELETE FROM prices WHERE household_id=? AND store=?", (gh(), name))
            con.execute("DELETE FROM price_pref WHERE household_id=? AND value=?", (gh(), "store:" + name))
            return {"ok": True}
        if not name:
            raise HTTPException(400, "name")
        if old and old != name:
            was = one(con.execute("SELECT * FROM stores WHERE household_id=? AND name=?", (gh(), old)))
            con.execute("UPDATE OR IGNORE stores SET name=? WHERE household_id=? AND name=?", (name, gh(), old))
            if _keep_place(con, gh(), name, was):
                con.execute("UPDATE stores SET shared=? WHERE household_id=? AND name=?", (was["shared"], gh(), name))
            con.execute("DELETE FROM stores WHERE household_id=? AND name=?", (gh(), old))
            con.execute("UPDATE prices SET store=? WHERE household_id=? AND store=?", (name, gh(), old))
            con.execute("UPDATE price_pref SET value=? WHERE household_id=? AND value=?", ("store:" + name, gh(), "store:" + old))
        con.execute("INSERT OR IGNORE INTO stores(household_id, name, created_at) VALUES(?,?,?)", (gh(), name, now()))
        cur = one(con.execute("SELECT * FROM stores WHERE household_id=? AND name=?", (gh(), name)))
        if place is not None:
            if place and place["place_id"] == cur["place_id"] and not place["address"] and cur["address"]:
                place = {k: cur[k] for k in place}  # the same place again, found by a search: keep the pasted link's address
            place = {"place_id": "", "maps_url": "", "address": "", **place}
            cur.update(place, shared=cur["shared"] if place["place_id"] else 0)
        if "shared" in body:
            cur["shared"] = 1 if body["shared"] else 0
            if cur["shared"] and not cur["place_id"]:
                raise HTTPException(400, "Find the store on Google Maps first, then others can find it too.")
            if cur["shared"] and con.execute("SELECT COUNT(*) FROM stores WHERE household_id=? AND shared=1 AND name<>?",
                                             (gh(), name)).fetchone()[0] >= MAX_SHARED_STORES:
                raise HTTPException(409, f"You can share up to {MAX_SHARED_STORES} stores.")
        con.execute("UPDATE stores SET place_id=?, maps_url=?, address=?, shared=? WHERE household_id=? AND name=?",
                    (cur["place_id"], cur["maps_url"], cur["address"], cur["shared"], gh(), name))
    return {"ok": True}


@app.post("/api/scan", dependencies=auth,
          summary="What's in this photo: groceries to stock, or a meal to log. Saves nothing; the app reviews first")
async def scan_photo(request: Request, file: UploadFile = File(...), mode: str = Form("auto"), day: str = Form(""),
                     profile_id: Optional[int] = Form(None)):
    """profile_id: whose meal it is, when it is for someone without the app: their usual changes count, not yours."""
    dev = _scan_device(request.headers.get("X-Scan-Token"))
    if not dev:
        raise HTTPException(401, "Photo scanning isn't turned on for this device. Ask the owner to turn it on.")
    media = file.content_type or ""
    if media not in ("image/jpeg", "image/png", "image/webp", "image/gif"):
        raise HTTPException(400, "unsupported image type (JPEG, PNG, WebP or GIF)")
    if (file.size or 0) > MAX_SCAN:
        raise HTTPException(413, "photo too large to scan (5 MB max)")
    with db() as con:
        _act_for(con, request, profile_id)
    _hh_hit("scan")
    blob = await file.read()
    day = day or date.today().isoformat()
    with db() as con:
        recipes = rows(con.execute("SELECT id, title, COALESCE(kcal_per_serving, est_kcal) AS kcal_per_serving FROM recipes r "
                                   f"WHERE {_rvis()[0]} ORDER BY title COLLATE NOCASE", _rvis()[1]))
        planned = rows(con.execute("SELECT p.slot, p.recipe_id, r.title FROM plan p JOIN recipes r ON r.id=p.recipe_id "
                                   "WHERE p.household_id=? AND p.date=?", (hh(), day)))
    try:
        out = await run_in_threadpool(vision.scan, blob, media, mode if mode in vision.HINTS else "auto",
                                      recipes, planned)
    except vision.ScanError as e:
        raise HTTPException(e.status, e.message)
    with db(True) as con:
        con.execute("UPDATE scan_devices SET last_used=?, uses=uses+1 WHERE id=?", (now(), dev["id"]))
    items = _preview_items(out.get("items") or [])
    meal = out.get("meal")
    if meal:
        ids = {r["id"]: r for r in recipes}
        r = ids.get(meal.get("recipe_id"))
        if not r:
            meal["recipe_id"] = None
        else:  # nutrition from the recipe, scaled by the estimated portion
            meal["recipe_title"] = r["title"]
            with db_snap() as con:  # with the changes this person makes to it; the app sends them back with the entry
                mods = _parse_mods(_mods_json(_start_mods(con, _act_for(con, request, profile_id), r["id"])))
                got = _recipe_nutrition(con, r["id"], meal.get("servings") or 1, mods)
            meal.update({k: got[k] for k in ("kcal", "protein_g", "carbs_g", "fat_g") if k in got})
            if mods:
                meal["mods"] = mods
    kind = out.get("kind")
    if kind == "groceries" and not items:
        kind = "nothing"
    return {"kind": kind, "items": items, "meal": meal}


# Nutrition read from a package label on the device (web/label.js), per serving
LABEL_KEYS = ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "sugar_g", "added_sugar_g", "sat_fat_g", "sodium_mg",
              "cholesterol_mg", "potassium_mg")


def _label_package(text) -> str:
    """A label's package as a size the estimate can read: '15-ounce can' -> '15 oz can', '16 oz' -> '16 oz'."""
    t = str(text or "").strip()
    s = units.sized(t, bare=False)
    if s:
        return s[:60]
    q, u, _ = units.norm_ing(t, "")
    return (units.join(q, u) if q and u in ("oz", "fl oz", "lb", "g", "kg", "ml", "l") else "")[:60]


def _label_serving(text) -> str:
    """A label's serving size: '2/3 Cups' -> '2/3 cup', and what is counted stays when it's no unit: '1/5 pizza'."""
    q, extra = units.norm_text(str(text or "").strip())
    return (f"{q} {extra[0]}" if extra and re.fullmatch(r"[\d\s./]+", q) else q)[:60]


def _num_or_none(v) -> Optional[float]:
    try:
        x = float(v)
        return x if x >= 0 else None
    except (TypeError, ValueError):
        return None


@app.post("/api/foods/label", dependencies=auth,
          summary="Save a food read from a label (per serving) to the catalog, so recipe estimates use it")
def add_label_food(body: dict):
    """Stored like a USDA food (per100 + portions) so `_grams`/`estimate_nutrition` can weigh it. A label
    food with the same name and brand is updated instead of added twice. `restaurant: true` stores a restaurant
    dish (source 'restaurant', brand = cuisine): found in the diary's Food list, never matched to an ingredient.
    `online: true` (picked from /api/foods/online; `origin` = the `source` it had there) is source 'online' and `typed: true` (entered by hand in Log
    food) is source 'typed': both searchable, never matched either. The food is this household's own; the owner can
    add one for everyone with `shared: true`.
    `barcode`: the number it was scanned with. That is then what it goes by (source_id 'gtin:...') in place of its name, so
    the next scan finds it (/api/foods/barcode), in this household only; the saved `food` is in the answer."""
    code = _barcode(body, "barcode") if body.get("barcode") else ""
    if code:
        body = {**body, "shared": False, "restaurant": False, "typed": not body.get("online")}
    src = next((k for k in NOT_INGREDIENTS if body.get(k)), "label")
    name = str(body.get("name") or "").strip()[:120]
    if not name:
        raise HTTPException(400, "The food needs a name.")
    brand = str(body.get("brand") or "").strip()[:60]
    serving = _label_serving(body.get("serving"))
    g = _num_or_none(body.get("serving_g")) or None
    nut = {k: _num_or_none(body.get(k)) for k in LABEL_KEYS}
    row = {
        # (source, source_id) is unique in a household: one label food per name + brand
        "name": name, "food_group": brand or ("Added by hand" if src == "typed" else "From a label"), "source": src, "source_id": f"{name.lower()}|{brand.lower()}",
        "serving": f"{serving} ({fmt_g(g)} g)" if serving and g else serving or (f"{fmt_g(g)} g" if g else ""),
        "serving_g": g, "package": _label_package(body.get("package")),
        "origin": body["origin"] if src == "online" and body.get("origin") in ORIGINS else "",
        "per100": json.dumps({k: round(v * 100 / g, 3) for k, v in nut.items() if v is not None}) if g else "",
        "portions": json.dumps(([{"label": serving, "g": g}] if serving and g else []) + ([{"label": "100 g", "g": 100}] if g else [])),
        **nut,
    }
    _describe(row, body)
    sugar.fill(row)  # a label from before 2020 has no added sugars line: worked out from the total
    owner = _food_owner(body)
    if code:
        row["source_id"] = f"gtin:{code}"
        with db(True) as con:
            old = _own_barcode(con, code)
            fid = _save_food(con, old, row)["id"] if old else _insert(con, "foods", {**row, "household_id": owner})
            return {"id": fid, "updated": bool(old), "food": _barcode_food(one(con.execute("SELECT * FROM foods WHERE id=?", (fid,))))}
    with db(True) as con:
        # its own food by that name and brand, else the shared one (then this is an edit of it: see _save_food)
        F = _foods_of(_food_scope()) if owner else "(SELECT * FROM foods WHERE household_id IS NULL)"
        old = one(con.execute(f"SELECT * FROM {F} WHERE source=? AND source_id=? ORDER BY household_id IS NOT ? LIMIT 1",
                              (src, row["source_id"], owner)))
        if old:
            return {"id": _save_food(con, old, row)["id"], "updated": True}
        return {"id": _insert(con, "foods", {**row, "household_id": owner}), "updated": False}


def fmt_g(g: float) -> str:
    return f"{g:g}"


@app.get("/api/foods/match", dependencies=auth, summary="The catalog foods an ingredient is weighed against, best first")
def food_match(item: str = "", prep: str = "", unit: str = ""):
    """What `estimate_nutrition` would use for this ingredient row (up to 5) in this household's own recipes, for the
    Edit food sheet. keeper: this person's edit of a shared food changes it for everyone."""
    return {"foods": [_food_public(f) for f in _match_foods(item, prep, unit)], "keeper": _library_keeper()}


def _food_public(f: dict) -> dict:
    return {k: f.get(k) for k in ("id", "name", "description", "food_group", "source", "origin", "serving", "serving_g", "package", "edited", *LABEL_KEYS)} | {
        "shared": f.get("household_id") is None}


def _same_num(a, b) -> bool:
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 0.0005)


@app.put("/api/foods/{fid}", dependencies=auth, summary="Edit a catalog food: name, description, package size, serving, nutrition")
def edit_food(fid: int, body: dict):
    """Per serving, like the label sheet. per100/portions follow: a nutrient that changed (or all of them when the
    serving weight changed) is turned into per-100 g with the serving weight, the rest keep USDA's own numbers.
    `edited`=1 so re-running the USDA import leaves the food alone. Only the owner's edit of a shared food changes it
    for everyone; anyone else's makes their household's own copy (_save_food), so the id returned can be a new one."""
    with db(True) as con:
        f = _food_by_id(con, fid, _food_scope())
        if not f:
            raise HTTPException(404, "No such food")
        name = str(body.get("name") or f["name"]).strip()[:120]
        if not name:
            raise HTTPException(400, "The food needs a name.")
        serving = _label_serving(body.get("serving"))
        g = _num_or_none(body.get("serving_g")) or None
        nut = {k: _num_or_none(body.get(k)) for k in LABEL_KEYS}
        per100 = parseJSON(f.get("per100"))
        per100 = per100 if isinstance(per100, dict) else {}
        regrade = bool(g) and not _same_num(g, f.get("serving_g"))
        if g:
            for k, v in nut.items():
                if v is None:
                    per100.pop(k, None)
                elif regrade or not _same_num(v, f.get(k)):
                    per100[k] = round(v * 100 / g, 3)
        portions = parseJSON(f.get("portions"))
        portions = [p for p in portions if isinstance(p, dict)] if isinstance(portions, list) else []
        if serving and g:
            portions = [{"label": serving, "g": g}] + [p for p in portions if p.get("label") != serving]
        if g and not any(p.get("label") == "100 g" for p in portions):
            portions.append({"label": "100 g", "g": 100})
        label = f"{serving} ({fmt_g(g)} g)" if serving and g else serving or (f"{fmt_g(g)} g" if g else "")
        sizes = [s.strip() for s in str(body.get("package") or "").split("·") if s.strip()]
        pkg = " · ".join(dict.fromkeys(_label_package(s) or s[:60] for s in sizes))
        row = {"name": name, "serving": label, "serving_g": g, "package": pkg, "per100": json.dumps(per100) if per100 else "",
               "portions": json.dumps(portions) if portions else "", "edited": 1, **nut}
        _describe(row, body)
        full = {**f, **row}
        if sugar.fill(full):  # added sugar left empty: worked out from the total
            row.update(added_sugar_g=full["added_sugar_g"], per100=full["per100"])
        return _food_public(_save_food(con, f, row))


# ---------------------------------------------------------------- automatic food photos

def _save_found_photo(rid: int, found: dict) -> int:
    name = f"{int(time.time())}_{secrets.token_hex(4)}{'.png' if found['content_type'] == 'image/png' else '.jpg'}"
    (PHOTO_DIR / name).write_bytes(found["bytes"])
    with _new_file(name), db(True) as con:
        return _insert(con, "photos", {"recipe_id": rid, "kind": "professional", "caption": found["credit"],
                                       "filename": name, "content_type": found["content_type"], "created_at": now(),
                                       "source_url": found["page"], "bytes": len(found["bytes"])})


def _used_sources(rid: int) -> set[str]:
    with db() as con:
        return {r["source_url"] for r in con.execute("SELECT source_url FROM photos WHERE recipe_id=? AND source_url<>''",
                                                     (rid,))}


@app.post("/api/recipes/import", dependencies=auth, summary="Read a recipe from a web page link (saves nothing)")
def import_recipe(body: dict):
    url = str((body or {}).get("url") or "").strip()
    if not url:
        raise HTTPException(400, "Paste a link to a recipe page.")
    _hh_hit("import")
    try:
        return recipe_import.import_url(url)
    except recipe_import.ImportError_ as e:
        raise HTTPException(422, str(e))


def _site(url: str) -> str:
    try:
        return re.sub(r"^www\.", "", urllib.parse.urlsplit(url).hostname or "")
    except ValueError:
        return ""


@app.post("/api/recipes/{rid}/photo-url", dependencies=auth,
          summary="Download a picture from a link and make it the recipe's cover (the importer's photo)")
def recipe_photo_from_url(rid: int, body: dict):
    url, page = str(body.get("url") or ""), str(body.get("page") or body.get("url") or "")
    host = _site(page)
    with db() as con:
        _own_recipe(con, rid)
    _hh_hit("photo-link")
    try:
        blob, ctype = recipe_import.fetch_image(url)
    except recipe_import.ImportError_ as e:
        raise HTTPException(422, str(e))
    with db() as con:
        _photo_room(con, len(blob))
    name = f"{int(time.time())}_{secrets.token_hex(4)}{recipe_import.IMAGE_TYPES[ctype]}"
    (PHOTO_DIR / name).write_bytes(blob)
    with _new_file(name), db(True) as con:
        pid = _insert(con, "photos", {"recipe_id": rid, "kind": "professional", "caption": f"Photo: {host}" if host else "",
                                      "filename": name, "content_type": ctype, "created_at": now(), "source_url": page,
                                      "bytes": len(blob)})
        # set the cover explicitly, and mark the recipe tried so the background finder leaves it alone
        con.execute("UPDATE recipes SET cover_photo_id=? WHERE id=?", (pid, rid))
        con.execute("INSERT OR REPLACE INTO autophoto(recipe_id, tried_at, found) VALUES(?,?,1)", (rid, now()))
    return {"id": pid}


@app.post("/api/recipes/{rid}/step-photos", dependencies=auth,
          summary="Download the imported page's step pictures onto the recipe's steps (by position)")
def recipe_step_photos(rid: int, body: dict):
    page = str(body.get("page") or "")
    host = _site(page)
    with db() as con:
        _own_recipe(con, rid)
    done = 0
    for it in (body.get("items") or [])[:60]:
        try:
            pos, url = int(it.get("pos")), str(it.get("url") or "")
        except (TypeError, ValueError, AttributeError):
            continue
        with db() as con:
            st = one(con.execute("SELECT id, photo_id FROM steps WHERE recipe_id=? AND pos=?", (rid, pos)))
        if not st or st["photo_id"] or not url:
            continue
        try:
            _hh_hit("photo-link")
            blob, ctype = recipe_import.fetch_image(url)
            with db() as con:
                _photo_room(con, len(blob))
        except recipe_import.ImportError_:
            continue
        except HTTPException:  # a limit: the ones already added stay
            if done:
                break
            raise
        name = f"{int(time.time())}_{secrets.token_hex(4)}{recipe_import.IMAGE_TYPES[ctype]}"
        (PHOTO_DIR / name).write_bytes(blob)
        with _new_file(name), db(True) as con:
            pid = _insert(con, "photos", {"kind": "step", "caption": f"Photo: {host}" if host else "", "filename": name,
                                          "content_type": ctype, "created_at": now(), "source_url": page,
                                          "bytes": len(blob)})
            con.execute("UPDATE steps SET photo_id=? WHERE id=? AND photo_id IS NULL", (pid, st["id"]))
        done += 1
    return {"added": done}


@app.post("/api/recipes/{rid}/find-photo", dependencies=auth,
          summary="Look up a food photo online for this recipe (a different one each time)")
def find_recipe_photo(rid: int, body: dict | None = None):
    with db() as con:
        r = _own_recipe(con, rid)
    _hh_hit("photo-link")
    try:
        found = images.find_photo(r["title"], r["category"] or "", _used_sources(rid))
    except images.RateLimited:
        raise HTTPException(503, "The photo site is busy. Try again in a few minutes.")
    if found:
        with db() as con:
            _photo_room(con, len(found["bytes"]))
    with db(True) as con:
        con.execute("INSERT OR REPLACE INTO autophoto(recipe_id, tried_at, found) VALUES(?,?,?)",
                    (rid, now(), 1 if found else 0))
    if not found:
        raise HTTPException(404, "No matching photo found online. You can upload your own.")
    pid = _save_found_photo(rid, found)
    if (body or {}).get("replace"):  # 'Try another photo': drop the previous automatic one
        with db(True) as con:
            old = rows(con.execute("SELECT id, filename FROM photos WHERE recipe_id=? AND source_url<>'' AND id<>?",
                                   (rid, pid)))
            for o in old:
                con.execute("DELETE FROM photos WHERE id=?", (o["id"],))
                _uncover(con, o["id"])
            _recompute_cover(con, rid)
        _unlink_photos([o["filename"] for o in old])
    return {"id": pid, "caption": found["credit"]}


_autofill = {"running": False, "done": 0, "left": 0}


def _autofill_photos() -> None:
    """Background: one lookup every ~20 s for recipes with no photo that were never tried.
    Wikimedia rate-limits bursts (HTTP 429), so it waits 10 minutes when that happens."""
    if _autofill["running"]:
        return
    _autofill["running"] = True
    try:
        while True:
            with db() as con:
                todo = rows(con.execute(
                    "SELECT id, title, category FROM recipes r WHERE r.category<>'Reference' "
                    "AND NOT EXISTS (SELECT 1 FROM photos p WHERE p.recipe_id=r.id) "
                    "AND NOT EXISTS (SELECT 1 FROM autophoto a WHERE a.recipe_id=r.id) ORDER BY id"))
            _autofill["left"] = len(todo)
            if not todo:
                return
            r = todo[0]
            try:
                found = images.find_photo(r["title"], r["category"] or "")
            except images.RateLimited:
                time.sleep(600)
                continue
            try:
                if found:
                    _save_found_photo(r["id"], found)
                    _autofill["done"] += 1
                with db(True) as con:
                    con.execute("INSERT OR REPLACE INTO autophoto(recipe_id, tried_at, found) VALUES(?,?,?)",
                                (r["id"], now(), 1 if found else 0))
            except sqlite3.IntegrityError:  # the recipe was deleted during the lookup
                continue
            time.sleep(20)
    except Exception as e:  # never take the API down over photos
        print("photo autofill stopped:", e, flush=True)
    finally:
        _autofill["running"] = False


@app.post("/api/photos/autofill", dependencies=auth, summary="Owner: find photos for every recipe without one (background)")
def start_autofill(body: dict | None = None):
    if not _library_keeper():
        raise HTTPException(409, "Only the owner can start this.")
    if (body or {}).get("retry"):  # also retry the ones that found nothing before
        with db(True) as con:
            con.execute("DELETE FROM autophoto WHERE found=0")
    threading.Thread(target=_autofill_photos, daemon=True).start()
    return {"ok": True, **_autofill}


@app.get("/api/photos/autofill", dependencies=auth)
def autofill_status():
    return _autofill


if os.environ.get("AUTO_PHOTOS", "1") != "0":
    threading.Thread(target=_autofill_photos, daemon=True).start()


# ---------------------------------------------------------------- pictures of single foods
# Grocery, fridge and ingredient rows show a small picture of the food ('White rice' -> rice).
# A picture belongs to an item key (its words, singular, without words like 'fresh'), so every
# 'white rice' row shares one. The app draws an icon for every food (web/foodicons.js); a picture here is one somebody
# uploaded instead. A household can upload its own, which only it sees and which it sees first; the ones everyone sees
# (uploaded by the owner) are the library keeper's to add or remove.

def _with_item_photos(con, items: list[dict], field: str = "name") -> list[dict]:
    """Adds photo_id to each row: this household's own picture of the food, else the most-voted of those everyone
    sees, else the newest, or None. (_HH, not hh(): the background estimates come here without a household.)"""
    have = {r["item_key"]: r["id"] for r in con.execute(  # ascending, so the last one per key wins
        "SELECT p.item_key, p.id FROM photos p LEFT JOIN (SELECT photo_id, COUNT(*) AS n FROM photo_votes "
        f"GROUP BY photo_id) v ON v.photo_id=p.id WHERE COALESCE(p.item_key,'')<>'' AND {RECIPE_PHOTO} "
        "ORDER BY p.household_id IS NOT NULL AND p.shared=0, COALESCE(v.n, 0), p.id", (_HH.get(),))}
    for it in items:
        it["photo_id"] = have.get(item_key(it.get(field) or ""))
    return items


def _like_food(a: str, b: str) -> str:
    """'exact' (same_food), 'similar' (one name's words all in the other: oats / rolled oats), or ''."""
    if same_food(a, b):
        return "exact"
    ka, kb = set(item_key(a).split()), set(item_key(b).split())
    if ka and kb and (ka <= kb or kb <= ka):
        return "similar"
    return ""


@app.post("/api/items/lookup", dependencies=auth,
          summary="For food names (from a note): picture, matching kitchen stock and open grocery rows")
def items_lookup(body: dict):
    names = [n.strip() for n in (body.get("names") or []) if isinstance(n, str) and n.strip()][:200]
    with db() as con:
        out = _with_item_photos(con, [{"name": n} for n in names])
        fridge = rows(con.execute("SELECT id, name, qty, location, expires_at, note, meal FROM fridge WHERE household_id=?",
                                  (kh(),)))
        grocery = rows(con.execute("SELECT id, name, qty, note FROM grocery WHERE checked=0 AND household_id=?", (gh(),)))
    for it in out:
        n = it["name"]
        it["key"] = item_key(n)
        it["kitchen"] = [dict(f, match=m) for f in fridge if (m := _like_food(n, f["name"]))]
        it["kitchen"].sort(key=lambda f: f["match"] != "exact")
        it["on_list"] = [dict(g, match=m) for g in grocery if (m := _like_food(n, g["name"]))]
    return out


# ---------------------------------------------------------------- export (for manual backup)

@app.get("/api/export", dependencies=auth)
def export_all(request: Request):
    """This household's data, plus the recipes it added (the whole library is the owner's backup's job).
    Other people's diaries, weights and details only as far as they share them or don't have the app (_open_people)."""
    h = hh()
    me = _me(request)
    mine_r = "SELECT id FROM recipes WHERE household_id=?"
    with db_snap() as con:
        people, wpeople = (",".join(str(int(i)) for i in _visible(con, w)) or "-1" for w in ("diary", "weight"))
        out = {t: rows(con.execute(q, a)) for t, (q, a) in _export_queries(h, me, mine_r, people, wpeople).items()}
    out["profiles"] = [_public(p, me) for p in out["profiles"]]
    for u in out["recipe_usual"]:  # what somebody always uses is theirs alone (get_usual)
        if u["profile_id"] != me:
            u["mods"] = _mods_json(u["mods"])
    return out


def _export_queries(h: int, me: Optional[int], mine_r: str, people: str, wpeople: str) -> dict:
    return {
        "profiles": ("SELECT * FROM profiles WHERE household_id=?", (h,)),
        "weight_log": (f"SELECT * FROM weight_log WHERE profile_id IN ({wpeople})", ()),
        "water_log": ("SELECT * FROM water_log WHERE profile_id=?", (me or -1,)),  # your own only, whoever shares what
        "recipes": ("SELECT * FROM recipes WHERE household_id=?", (h,)),
        "ingredients": (f"SELECT * FROM ingredients WHERE recipe_id IN ({mine_r})", (h,)),
        "steps": (f"SELECT * FROM steps WHERE recipe_id IN ({mine_r})", (h,)),
        "photos": (f"SELECT * FROM photos WHERE household_id=? AND (kind<>'meal' OR id IN "
                   f"(SELECT photo_id FROM diary WHERE profile_id IN ({people}) AND photo_id IS NOT NULL))", (h,)),
        "grocery": ("SELECT * FROM grocery WHERE household_id=?", (gh(),)),
        "diary": (f"SELECT * FROM diary WHERE profile_id IN ({people})", ()),
        "recipe_usual": (f"SELECT * FROM recipe_usual WHERE profile_id IN ({people})", ()),
        "swap_always": ("SELECT grp, choice, created_at FROM swap_always WHERE profile_id=?", (me or -1,)),  # like water: your own only
        "plan": ("SELECT * FROM plan WHERE household_id=?", (h,)),
        "notes": ("SELECT * FROM notes WHERE household_id=?", (h,)),
        "fridge": ("SELECT * FROM fridge WHERE household_id=?", (kh(),)),
        "plan_use": ("SELECT * FROM plan_use WHERE plan_id IN (SELECT id FROM plan WHERE household_id=?)", (h,)),
        "grocery_plan": ("SELECT * FROM grocery_plan WHERE plan_id IN (SELECT id FROM plan WHERE household_id=?)", (h,)),
        "stores": ("SELECT name, place_id, maps_url, address, shared, created_at FROM stores WHERE household_id=?", (gh(),)),
        "item_pref": ("SELECT vkey, variety FROM item_pref WHERE household_id=?", (gh(),)),
        "item_use": ("SELECT ikey, name, same_a, same_b, g_per_tsp, size FROM item_use WHERE household_id=?", (kh(),)),
        "favorites": ("SELECT recipe_id FROM recipe_fav WHERE household_id=?", (rh(),)),
        "foods": (f"SELECT * FROM {_foods_of(_food_scope())}", ()),
    }


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False, dependencies=auth_account)
def no_such_route(path: str):
    """Last, so for anything above that isn't there. Asks for the sign-in first: a page from before accounts that tries one
    of the routes that are gone (/api/login) is told to sign in with its email, like everywhere else."""
    raise HTTPException(404, "Not Found")


# The same web UI is also served locally, e.g. http://<pc>:8770/app/ on the home Wi-Fi.
_web = ROOT / "web"
if _web.exists():
    app.mount("/app", StaticFiles(directory=_web, html=True), name="web")

    @app.get("/")
    def _root(request: Request):
        return RedirectResponse("/app/")
