# Architecture

## Why this shape

- **Data stays on the home PC.** SQLite file plus a photos folder, nightly copies in Google Drive.
- **The site is static on GitHub Pages**, so it costs nothing and needs no server of its own. The
  repo is public (free Pages), so it must never contain data, keys, or `.env`
  (see `.gitignore`).
- **Same remote-access pattern as SmartCamper:** FastAPI + cloudflared quick tunnel
  + tunnel URL published to a Gist. Tailscale was considered, but a page on github.io (HTTPS)
  can't call a plain `http://100.x` Tailscale address (browsers block mixed content), and every
  phone would need the Tailscale app.
- **Phone app = installable web app (PWA)** rather than a Kotlin APK. One codebase for phone and
  PC, updates on `git push`. A native Android app could reuse the same API later.

## Server (`server/app.py`)

FastAPI, stdlib `sqlite3`, WAL mode. Every write bumps `meta.version`; clients poll
`GET /api/version` every 5 s and re-render when it changes (skipped while an editor or dialog is
open). The same response carries the nav badge counts (`grocery_open`, `fridge_alerts`, and `fridge_expired`, the part of the alerts already past their date), so the
badges stay right even when only the date moved. CORS allows `ALLOWED_ORIGINS` only.
New columns on existing tables go through `_add_column` (`CREATE TABLE IF NOT EXISTS` doesn't
alter a live table).
What comes in is checked in two places, so a route doesn't have to: `_check_request` (part of `require_auth`, `require_account` and
`anyone`, for the routes that need no account; JSON and the texts in a form) refuses numbers that aren't one
or don't fit the database, and texts that are too long: `SHORT_TEXT` for names, amounts, units (`SHORT_KEYS`), `LONG_TEXT` for what people write at
length (`LONG_KEYS`: add a new long field there), `ANY_TEXT` for the rest, because patterns run over them while everybody else waits; `_check_values` (in `_insert` and `_update`) wants a number in a number column and a
day in a day column (`DAY_COLS`). Both answer 400. `Answer` is the last net: a stored number that isn't one goes out as null. An Undo gets a
removed row's number back only when it can have been one (`_old_id`), and a meal that repeats starts within a year from today.

Households: `households` (id 1 = the owner's). `require_auth` (async, so the values reach the endpoint's worker thread; see
Accounts) turns the sign-in into a household and sets the `_HH` context var; `hh()` reads it and fails closed. `profiles`, `grocery`, `fridge`, `plan`, `notes`
and `recipes` carry `household_id` (`HH_TABLES`): `_insert` always stamps the request's household, `_update`
only touches its rows, `_own()` returns 404 for another household's row. Diary and weights belong through the
profile; `plan_use` through plan + fridge; `item_pref` and `recipe_fav` are keyed by household. Recipes are
private to their household and its recipe-sharing group (`rgroup()`), except the starter library (`recipes.library`
= 1), which everyone reads, the ones of a removed household that this one uses (below), and what is on its own `plan` or `plan_repeat` (planned while it could be seen; taken out of the library or no longer
shared since: the plan and the kitchen still read it, and nobody else does): `_rvis()` is the SQL for "may see", `_seen_recipe()` 404s any other (list, ideas,
categories, opening, copy, plan, shop, made, diary, photos, scan matching). The owner's recipes became the library
once (meta `recipe_library`); after that the owner (`_library_keeper()`: the operator's account) ticks "In the starter library" on a recipe. `_own_recipe()` (409) guards
changes, `/copy` makes an editable copy. Photos: `household_id` NULL = found online, `shared` = 1 = its household shares
it (`profile_id` = who). `_pvis()` is the SQL for "may see", used by every route that lists, serves or takes a photo id
(`_seen_photo`): its household's own; food pictures that are found online or shared; and what belongs to a recipe the
request may see: its cover, its steps' pictures, its found-online or shared photos. So a private recipe's pictures are as
private as the recipe, and `steps[].photo_id` / `cover_photo_id` only take a photo the household sees itself (a cover never a diary's picture:
`_check_cover`; whose diary it is can share it, which makes it an ordinary one). The gallery (`GET /api/photos`)
lists every picture the household added (recipe, food and step pictures, no clips) and those found online for recipes it may
see. `kind='meal'` = a diary photo (private: seen only by the person it belongs to and by who may read the diary that has it, by its id too; deleted with the
entry). In a diary it belongs to that diary's person, whoever took it (`_photo_owner`). `?kind=personal` includes meal and step pictures. On meal, step and food pictures only the caption can be changed,
and deleting one clears the diary row or step that showed it.
Every picture is for something: `POST /api/photos` wants a visible recipe or an item (meal and step pictures are linked when
saved), `PUT` moves one between recipes but never to none, and `_sweep_unlinked` (at start, then daily) deletes what
nothing links to after a day, except household 1's and ones found online. See Item pictures and Photo votes. Household admin
endpoints need the operator's account plus `ADMIN_PIN` (`_owner`); the first person of an added household gets an invite code
(`household_add`, and `/api/households/{id}/invite` for a new one while nobody there has an account; only the newest code works).
Sharing with the owner: `households.share_kitchen/share_grocery/share_recipes`. `require_auth` also sets `_SCOPE`
(`_scope_for`): `kh()` / `gh()` are 1 when the household shares its kitchen / grocery list, else `hh()`, and every
fridge / grocery / `item_pref` query uses them (`_insert`/`_update`/`_own` pick the scope by table). So shared rows
are stored as household 1's; plan, notes, people and diaries stay per household, and a shared kitchen shows every
household's `plan_use` set-asides. Recipes: `rgroup()` = the owner plus households sharing recipes (else just this
one) may change each other's (`_own_recipe`, `mine`); `rh()` keys `recipe_fav`. `_set_sharing` moves a household's
rows into household 1's list when turned on (grocery through `_grocery_add`, so duplicates merge) and, when turned
off, leaves the list with the owner and copies usual kinds / favourites back; unsharing the kitchen drops that
household's `plan_use`. The startup migration (meta `households`) gave everything to
household 1. The shared part of the food catalog, food pictures found online or uploaded by the owner, scan devices
and `autophoto` are global.
Limits per household (`HH_LIMITS`, `_hh_hit`; the owner's household has none): uploads 200 an hour, scans 60 a day, recipe links 60 an
hour, pictures from links 200 an hour, online food searches 60 an hour (429). Google Maps searches and links have limits per person and for
everyone together (`PLACE_LIMITS`, `_place_hit`), the owner's household too: 300 searches a day in all stays under Google's free
10,000 a month. `photos.bytes` adds up to a household's
photo space (`_photo_room`, `PHOTO_CAP_MB`, 413). `BodyLimit` (ASGI middleware) refuses a body that is too big by its Content-Length,
else while it comes in, before anything is stored; for `/api/photos` and `/api/scan` it also checks the sign-in first,
because FastAPI reads a form to the end before the route's own check runs. Everything but an upload is limited to 4 MB.
`/docs`, `/redoc` and `/openapi.json` are off unless `API_DOCS=1`; `/tunnel-url` answers only this PC and the home network
(cloudflared also connects from this PC, so a request with its headers counts as remote).
`GET /api/diary` rows carry the recipe's `recipe_servings` and `serving_size`, so the app can say what "1 serving" is.
What another person in the household may see follows their own switches (`profiles.share_diary`, `share_weight`,
`share_profile`, all 0 until they turn one on in Settings → Privacy) and on whether they have the app (next part): `_open_people` is the SQL for "may read", `_need_visible` answers 409 for another's
diary, `last-slots`, usual changes and weights; `_public(p, me)` leaves out another's details (`PRIVATE_COLS`) and
targets unless they share them; `/api/export` keeps to `_visible`. The app's name picker lists only those
(`lookable()`).
Water (`water_log`, one row per tap; `profiles.water_on`, off by default; `water_goal_oz`, NULL = by weight, `stats.water_oz`, else
64) is nobody else's, whatever the switches say: `GET`/`POST /api/water` and `DELETE /api/water/{id}` only take the signed-in
person (409 / 404), `_public` drops `WATER_COLS` for anyone else (a goal by weight would give the weight away), and the export has only your own.
`_require_me(request, pid)` = only that person (409 = someone else's): what they always use, water, votes. Reading another person's diary in
the household is allowed (view only) when they share it. In the app, `mp.profileId` + `mp.authToken` are the device's person;
`profileId()` is null (→ `#/join`) without a sign-in or if that person is gone. The name dropdown sets `viewPid` (memory
only): `viewedId()` is shown; for whom something is logged, see below.

People without the app: a profile with `account_id` NULL. Nobody signs in as them, so everyone signed in in the same household keeps
their diary, weights, details and usual changes. `_act_for(con, request, pid)` says whose this request may write: your own, or theirs
(404 = not in your household, 409 = they have an account). It is asked inside the `db(True)` that writes, never before it: a claim may land in
between. Used by adding, changing and deleting diary entries (also moving one to another person), `PUT /api/profiles/{pid}`, weights, usual changes,
`DELETE /api/profiles/{pid}` and `/details`, and a photo scan (`profile_id`: with their usual changes). Not theirs to have: water and what one always uses.
- `POST /api/profiles {name}` adds one (`MAX_NO_APP`, nothing but the name is needed), `DELETE /api/profiles/{pid}` removes one with all of theirs (`_erase_person`; your own
  profile goes with your account), `DELETE /api/profiles/{pid}/details` clears height, weights, goal, birthday and sex and leaves the diary.
  A profile id is never used again (meta `last_gone_person`): a page still open would log in a stranger's diary.
- An invite with `profile_id` hands the person over (`_claim_or_add_person`): `account_id` set, every share switch off, the pictures in the
  diary theirs, their other open invites gone. Reads ask in the same `db_snap()` as they read in, writes in their own transaction, so nothing under way gets by.
  `POST /api/invites/look` says which household and person a code is for, before joining. The code is spent only by joining: an account that has a person already
  gets 409 and the invite stays good. `GET /api/household/invites` lists the open ones, never the codes; `DELETE …/{id}` cancels one.
- An ordinary invite with the name of a person without the app: 409 for the same name, 412 for the same first name; both say to ask for that
  person's own invite. `new: true` after a 412 = somebody else.
- In the app `pid` = whose diary (0 or none: your own). It is settled when a sheet, a picture (`newShot({ pid })`) or a background read starts, and kept: `sheet(…, { pid })`,
  passed on to the sheets it opens (`pidOf(from, shot)`), with "Sam's diary" on top of each (`whoseLine`). `pid: 0` = a sheet that isn't about a diary. `writeFor(pid)` before anything
  is saved. Food and Snap in the + are for the person whose page is open (`diaryOf()`). When someone gets an account or is removed, `forgetPerson` drops this device's copies and its jobs for them.

Accounts, the only way in: `accounts` (email lowercased + PBKDF2 hash, 600,000 rounds, `server/passwords.py`; older hashes are
redone at the next sign-in), `auth_sessions` (SHA-256 of a
random token sent as `Authorization: Bearer`, 180 days, slides once an hour), `auth_codes` (6-digit reset / email
codes: 15 minutes, 5 tries, one per purpose), `rate_limits` (key + time: sign-up, sign-in, forgot, join, PIN and the
limits per household; a table so several servers could share it) and `invites`. A try at a password or the PIN is counted before it is
looked at (`_rate_take`) and taken back when it was right, so tries that come in together can't pass on the same count. `_ip` is the address
cloudflared names (believed only from this PC); an IPv6 one counts by its /64. `profiles.account_id` (unique) says which account signs in as a
person; NULL = a person without the app (above). `require_auth` (every data route, `auth`) resolves Bearer → account
→ person → household into `_ACCT`/`_ME`/`_HH` (and `_OPERATOR`); 401 = sign in, 412 `no_household` / `verify_email` = signed in but not
ready (`require_account`, `auth_account`, is enough for the account and household-setup routes). `/api/auth/*`: `signup`, `login`,
`logout`, `me`, `forgot` + `reset` (the code proves the mailbox, ends every session), `password`, `email`, `verify`,
`sessions`, `logout-all`, `delete`. Households: `POST /api/household` (start one),
`PUT` (rename), `/api/household/invites` (single-use 7-day codes, only the hash stored; with `profile_id` the joiner
claims that person without the app, see above), `POST /api/invites/look` and `/join`. Sign-up needs an invite (`SIGNUP=invite`, the default; `open` =
anyone): `POST /api/auth/signup` takes the same `code`. The code then belongs to that account (`invites.account_id`), so one code makes one account, and is
used up when they join that household or start their own; someone who stops in between signs in again and goes on
(7 more days). A bad, used or expired code is always the same 404, counted per address. `/health` says `signup`, so
the app knows whether to ask. Operators: accounts in `OPERATOR_EMAILS` **with a verified email** plus `ADMIN_PIN` (`_owner`);
the household list gives them no names, only counts and what is shared. Changing the email ends every code sent to the old
address (it proves nothing about the new one, which could be an operator's). Never call `_rate_*` or `db_quiet()` inside `db(True)`: both take `_lock`,
which isn't reentrant.

A new server: while there are no accounts, an address in `OPERATOR_EMAILS` signs up without a code (`_first_account`). While nobody in
household 1 has an account, that person's "Start my own" is household 1, once the email is confirmed (412 `verify_email`; the app
then asks for the code and comes back): a person already there with that name is claimed, with their diary.

The way back in without mail: `tools/set_password.py <email>`, only on the PC (it opens the database itself). It ends that account's
sign-ins and codes and never shows or logs the password.

The sign-in from before accounts (a key per household in `X-API-Key`, a name with a password, `X-Person-Token`) was taken out on
2026-12-29. What is left of it:
- A request without a Bearer that still sends one of those headers gets 428 "The old sign-in is turned off. Sign in with your
  email.", on every path that needs a sign-in (also ones that are gone), whatever the key. An app from before, still
  open or cached, answers that by signing out and showing its email sign-in page. CORS still lets the two headers through for this.
- `_forget_old_sign_in` runs at every start: it empties `profiles.pass_hash` and `households.key_hash`, drops the `sessions` table and
  checkpoints the WAL, so no unused secret stays in the file, also after an old backup is put back. The two empty columns stay
  in databases that had them; new ones don't get them.
- `API_KEY`, `LEGACY_AUTH` and `DEFAULT_PROFILES` in an old `.env` are not read.

The PC's own tools use `tools/sign_in.py`: a normal account sign-in kept in `data/tool-sign-in.json` per server
address, with `headers()` for scripts.

Mail (`server/mailer.py`): SMTP if `SMTP_HOST`, sent from a thread so a slow or broken mail server never holds up or fails
a request; else the message goes to `data/mail.log`, where lines are dropped after 7 days. TLS is always checked against the
server's name (`ssl.create_default_context()`), and a password is never sent without it. One more try after a passing
problem; what still fails is logged with the reason and a shortened address, never the code. `python server/mailer.py
you@example.com` sends a test and says in plain words what is wrong.

Deleting an account ("deleting an account" in `app.py`): `GET /api/auth/delete` says what would go (`_leaving`),
`POST /api/auth/delete {password, erase_household}` does it, all rows in one transaction and the files after it commits.
`erase_household` is what the person was shown; if that isn't true any more the answer is 409 and nothing happens.
- *Someone else in the household can still sign in* (has an account): the person goes (`_erase_person`: profile,
  diary, weights, usual changes and what they always use, votes, meal photos and loose photos, unused invites they made), the household keeps its
  kitchen, lists, plan, notes, foods and recipes. Their recipe, step and food photos stay with `profile_id` cleared; ones shared
  with everyone are unshared and leave the covers of library recipes and other households' copies.
- *Nobody else can*: the household goes too (`_erase_household`), with its people without the app, recipes and photos, also shared and library ones.
  Nothing moves to household 1. Rows it kept on the owner's shared kitchen or grocery list are household 1's and stay, except what
  its unmade planned meals had put on the list. Other households keep their rows: a planned meal or diary entry keeps the
  recipe's name as text, copies stay without its photos, photos they had put on its recipes go back to their own gallery (and `_sweep_unlinked` then takes them).
  Recipes of households removed before (next part) that only this one still used go too.
- Never (409): household 1's last person who can sign in, and an email in `OPERATOR_EMAILS`.
- Tables are found by column (`profile_id`, `household_id`, `account_id`: `_tables_with`), so a new one is covered by
  itself. A new column that points at a person, photo, recipe or food under another name must be handled there and added to
  `tools/delete_check.py`, which fails until it is.
- A request that was under way when its account went is refused (`_still_here`, in `db(True)`). `secure_delete` is on, so
  deleted rows don't stay readable in the file. The server log gets one line with ids only ("account 7 deleted: person 9,
  household 4 erased"), to delete them again after restoring an older backup (`_delete_account(7)`, docs/setup.md).
- *Without the app*: `web/delete-account.html` + `delete-account.js`, for the store page and the privacy policy. It uses the same routes and, through
  `web/shared.js` (`Shared.leaving`), the same words as the app. Its sign-in is its own: `brief: true` on `/api/auth/login` and `/reset` (`BRIEF_MINUTES`,
  never prolonged), token and password in memory only, ended on Cancel, on leaving the page and by the deletion; the app's sign-in on the device
  isn't touched unless it is the deleted account's. Where the server is: its own origin under `/app/`, else `<meta name="mealprep-server">` (empty until
  release), else what the app saved on the device, else an invite link the person pastes. Never from the page's own address: whoever made such a link
  would get the password. `mealprep-contact` is who to write to. An open app in another tab notices (`storage` event on `mp.authToken`) and shows its sign-in page.
- `gone_files` (filled by triggers on `photos`) lists photo files deleted on purpose in the last 90 days, for the backup;
  a new photo never gets the id of a deleted one, because browsers keep a photo for a day.

Removing a household (`POST /api/households/{id}/delete`, the owner, Settings → Manage households): `_remove_household`, with the same
`_erase_household` and the same guarantees (one transaction, files after it commits, `gone_files`, a log line with ids), but:
- Recipes that another household has planned (`plan`, `plan_repeat`) or copied stay (`_keep_used_recipes`): `recipes.household_id` NULL, out of the
  starter library, without the removed household's pictures; ones found online and other households' own stay on them. `recipe_use`
  (recipe, household) says who can read such a recipe; copying another household's recipe adds a row there, planning is looked up at the
  removal. Only the operator can change or delete one (`_may_change`), and sees them all. Copies made before 2026-12-29 weren't noted.
- A household that only logged one is treated as when an account is deleted: the diary keeps the name and loses the link.
- When the last household that uses one goes, the recipe goes (unless the owner put it in the starter library).
- The people's accounts stay. Their devices get 412 `no_household`, drop their copies, and can join or start a household.
- Never household 1 (404), nor the one an `OPERATOR_EMAILS` account is in (409).

Tables: `profiles`, `weight_log`, `water_log`, `recipes`, `ingredients` (qty text, unit, item, prep, section,
`is_alt` for "OR" substitutes), `steps`, `recipe_use` (who can read a removed household's recipe), `photos`, `grocery`, `diary`, `plan`, `foods` (calorie
reference table), `notes`, `fridge` (bought food: location fridge/freezer/pantry, purchased_at,
expires_at, expires_manual, frozen_at, kind, `meal` = homemade meal vs bought item, `package` = how it was bought: '' fresh, bag, frozen, can, jar, box), `autophoto` (which recipes the photo finder tried),
`item_pref` (usual kind per item group, see Item kinds), `swap_always` (what a person always uses per swap group, see Ready swaps).

Cart mode (per device, `S` key `gTick` = 'cart'): a tick only sets `grocery.checked` ("In the cart"). The receipt review (`scanGrocerySheet`, `opts.cart`) pre-ticks cart rows whose words match a receipt line (`sameFoodName`) and sends them as `cart` to `POST /api/fridge/bulk`, which deletes those checked rows in the same transaction and returns them as `cleared`; `POST /api/grocery/restore` puts them back for Undo.
Fridge: `POST /api/grocery/{id}/to-fridge` moves a ticked item in one transaction. The use-by date
comes from `server/shelf_life.py` (keyword rules, then the grocery aisle); `POST /api/fridge/{id}/move`
recalculates it when frozen, thawed or moved to the pantry. `package` adjusts the food's days (`shelf_life.with_package`: frozen pack 240 d freezer, can 730 d pantry, jar/box 365 d); `_stock` guesses it from the name or the Frozen aisle, and changing it to frozen in `_fridge_edit` moves the item to the freezer. Household items aren't stocked. A `meal` row
(cooked food, optionally with `recipe_id`) gets `shelf_life.meal()` dates and is skipped by `_stock_for`.
`opened_at` (NULL = sealed): once opened the use-by is capped at opened + `shelf_life.opened_days` (by name for
broth/sauces, then can/jar package fridge days, then `OPENED_DAYS` by kind; None = opening doesn't matter) via
`shelf_life.capped`, which never pushes a date later and ignores the freezer. `_fridge_edit` (opened_at, and every
re-worked date), `_fridge_move` and `_deduct` (`_open_on_use`: a recipe used some) apply it; a qty edit that goes down
(`_less`) opens it too. Clearing opened_at re-works the sealed date unless hand-set. GET fridge adds `opened_days` so the
edit sheet shows Sealed / Opened only for foods it affects; `made/undo` restores opened_at and expires_at.
`POST /api/fridge/batch` applies one action to many items in one transaction (`set` dates/note,
`move`, `grocery`, `delete` [+ `grocery`]) and returns the old rows plus their `plan_use` rows;
`action=restore` puts them back (the app's Undo). The Fridge tab's select mode (`fsel`) uses it.
Diary rows: tapping the picture (`.dpic`, a button when it shows one) opens `photoViewer` (full screen, a layer like the sheets, see Web; pinch, double tap, swipe down); the rest of the row opens the edit sheet. On an own entry the viewer saves a new or turned (`turnImage`) picture as a new `kind='meal'` photo and PUTs it as the entry's `photo_id`; `photo_id: null` removes it. `update_diary` deletes the old meal photo when it is replaced or removed.
Food rows (kitchen, grocery) share `itemGestures` in `web/app.js`: swipe left = remove, swipe right =
move along (`rightKeep` when the row stays), tap = `actionSheet`, double tap = edit; per-row buttons are gone.
Plan page meals (`.pitem.swipe`) use it too: right = Made it / Ate it, no double tap.

Meals and the fridge: planning a meal (`_shop`) matches each ingredient to fridge items by name
(`same_food`: same words after singularising, differences only in descriptors like "boneless",
so "butter" never matches "peanut butter"), sets stock aside in `plan_use`, and adds the shortfall
to the grocery list. Amounts are compared only when units agree (tsp/tbsp/cup and oz/lb/g convert);
otherwise having the item counts as enough. "Made it" (`_consume`) subtracts or deletes the stock
(pantry items with no amount stay), clears the meal's set-asides and sets `plan.made_at`; it
returns the old rows for undo. The kitchen is used once, by Made it, whoever ate.
Who ate it: Made it on a meal that is cooked (not on a leftover, a drink, an every-day meal or a plain note: those keep `POST /api/plan/{id}/made` and `/api/recipes/{id}/made`, one tap) goes through
`GET /api/made/who` (who is here, what each starts at: the cook 1, others what they had last time, or what is in their diary that day already) and `POST /api/made`, one transaction: `_consume` for the whole
recipe; a diary entry for the cook (this time's changes) and for each person without the app (their usual changes, else this time's skips and swaps); a `made_offer` for people with the app, who log it
themselves; one kitchen meal row with the leftovers, or none. Guests are only counted in the app, nothing is stored about them. What Keep some put in the kitchen that day before Made it (`kept`, `_kept_already`) isn't left over again. `servings` with a `plan_id` = made another number than was planned. Who has the app is looked up then, not taken from the request.
- `key` comes from the app, one per Made it: the same key again gives the first answer (`again`) and does nothing. A plan row that is made already answers `already`.
- Day: the plan's, but never a later one than today; the app's today otherwise.
- `made.did` = the rows it wrote with a hash of each. `POST /api/made/undo {undo: {made: id}}`, only for the one who tapped it and for `MADE_DAYS`: takes back what is still as it was; what somebody changed since stays, and
  `kept` names it. The diary of someone who has got the app since stays theirs, and so does what somebody logged from an offer.
- Offers: `GET /api/made/offers` (gone when it's logged in any way, dismissed, undone, or at `OFFER_ENDS` = 4 o'clock the next morning, so a late dinner can be logged after midnight), `POST …/{id}/log`
  (their usual changes, else the cook's skips and swaps), `DELETE …/{id}`. In the app: `madeOffers`, on top of the Food sheet.
- App: `whoAte(q, { slot, more, from })`. Leftovers = made − eaten − guests until they are changed by hand. Alone with one serving there is no sheet. `madeSaid(answer)` = the message with Undo.
Trying a meal out: `POST /api/plan/preview` (same body as `POST /api/plan`) runs the very same code (`_plan_meal`, with `lines` to
collect what it does per ingredient) inside `db_dry()`, which always rolls back and never bumps the version, so what it says is what
planning does. `have` = taken from the kitchen; `buy` = short of (`qty`), with `list_qty` = what goes on the list for it and `why` =
the meals that hold what the kitchen has (`_held_why`; another household's private recipe is "a meal on Thu"); `low` = what an every-day
meal would list for running out soon. `key` = `_need_key`, the ingredient whatever the amount; an ingredient the kitchen has a part of is on both
sides with one key. `skip` on `POST /api/plan` takes those keys (`have:<key>` / `buy:<key>` = one side only): not set aside, not listed.
`plan.skip` remembers what the kitchen wasn't to save, so Made it leaves it alone, and `plan.mods` (and `plan_repeat.mods`) this
time's changes, which Made it and the week's shopping follow; another recipe on the row clears both. Changes sent with Made it win, but the
recipe page always sends some, `{}` when nothing was changed there, so empty ones mean "as planned". On an every-day meal the
changes go for every day, `skip` only for the first one.
Undo = `DELETE /api/plan/{id}` + `POST /api/grocery/undo` with the answer's `added` and `merged` passed back as they are: `merged` has the old amount,
need and note, and `low` for a food an every-day meal listed (its `item_use.listed` mark goes again).
What is free: each `GET /api/fridge` row has `held_qty`, `free_qty` and `free_pct` (`_free`): what meals still to be made hold, and the
rest, in the row's own unit and counted as `_take` does. `free_pct` is of what is there now (not of `full`); it is null and `free_qty` ''
when a hold can't be compared with the row (cups of a row in lb, "some of it").
Pack sizes are weights in `_term`: "2 × 15 oz can" = key wt, `f` = one can, `inner` = the oz; `_deduct` writes
what's left with `_fmt_left` (a plain fraction, else a smaller unit that reads exactly, else 2 decimals) so small uses
add up. `fridge.qty` is what's left and `fridge.full` a full container (`_full_of` on stocking; `_level` = qty/full for
the bar); "buy again" paths use `full`. `item_use` (kitchen scope `kh()`, key `item_key(name)`, so it survives rebuys;
moved/copied by `_set_sharing` like `item_pref`): `same_a`/`same_b` ("2 tbsp" = "1 oz") → `g_per_tsp`, which `_take`
uses (`_convert`) when the recipe's unit and the row's differ (volume vs weight); `left`/`missing` stay in the recipe's
unit, the pick's term is the row's. `size` = one container, so stocking "2 jars" becomes 2 × that.
Leftovers: `plan.leftover` = 1 is a meal eaten from a kitchen meal row (`meal=1`), linked through its one `plan_use`
row (qty = the servings in the row's own word, `_plan_leftover`); it is `shopped=1` and `/api/plan/shop` skips it, so
nothing goes on the grocery list. `plan_made` on it runs `_eat_leftover`: `_deduct` when the units agree and some is
left, else the row goes; same undo shape as `_consume`. GET plan adds `source` (the kitchen row, gone once eaten) and
`recipes.reheat`. `fridge.stored` (vacuum/container/bag/wrap, `STORED`) says how a meal was put away. The app: plan
sheet Cook it / Leftovers, the Leftovers row of Who ate it, `reheatSheet` with steps from
`web/reheat.js` (`Reheat.guide`: keyword kinds × freezer × stored; `Reheat.sides`: starches often cooked fresh; Node
test `require('./web/reheat.js').guide({name, location, stored})`). `madeRecipe` skips leftover plan rows.
Ready-made meals (delivery boxes, food from family) are kitchen meal rows with `kind` = `READY_KIND` ('Ready-made
meal'): `POST /api/fridge` with `meal` + `ready` sets it, and with `expires_at` sets a hand-set use-by; `_fridge_edit`
keeps the kind while the row stays a meal. GET plan's `source` carries `kind`. App: `readySheet` (several at once; kcal
typed in → `POST /api/foods/label` typed, brand = the company), `scheduleSheet` (one line per sitting, min(left,
people) each; soonest use-by first onto free dinners, else a free lunch on or before the use-by), the Plan page's
Ready to eat card (meal rows with some not planned). Plan's tap menu has Log it (`logPlanned`; a plan row with no
recipe opens `logSheet({ food })` for a food-list entry with that exact name, else the typed-in step pre-filled), and
the current week shows a thaw reminder for tomorrow's frozen leftovers.
Every-day meals: `plan_repeat` (AUTOINCREMENT so a stopped one's id is never reused by `plan.repeat_id`).
`_repeats_tick` (in GET plan and GET fridge; writes only when due) adds plan rows to `REPEAT_DAYS` ahead from
`filled_to` (a removed day stays removed; these rows aren't shopped) and runs `_consume` on past unmade ones.
`DELETE /api/plan/{id}?stop=true` deletes the repeat and its later unmade rows. `_forecast` gives each kitchen row an
every-day meal uses `daily = {runout, days, uses}`: stock (converted through `g_per_tsp`) ÷ the repeats' daily need,
today's unmade ones first. Running low (`_low_items`: `days <= LOW_DAYS`, checked in `_repeats_due` so the tick runs)
or used up (`_consume` → `_list_used_up`, when no row of it is left) → `_list_low` adds one container to the grocery
list unless it's already there, and sets `item_use.listed`; `_stock` clears it, so it's listed once per purchase.
`grocery_plan` (grocery_id, plan_id, qty, added, need) records what each planned meal put on the list (`added` = it
created the row rather than merging into one). `DELETE /api/plan/{id}` on a meal not yet made calls `_unshop`:
for each unticked row it takes back that meal's amount (`unmerge_qty`), deletes the row only if the meal created
it and nothing else added to it since, and passes `added` to the next meal on the row. `plan_use` cascades, so
set-aside stock is freed. `GET /api/plan` gives `grocery_n` (unticked rows linked) for the app's confirm.
Rows re-added by `_set_sharing` lose their links (they're then plain rows).
Store packages (`_Packer`, `_grocery_add`): `_shop` passes each shortfall as `need` with its ingredient row, and
the row is listed as whole packages when a size is known: `item_use.size` (what the household bought), an edited
catalog food's `package`, `packages.typical(name)`, then the matched food's `package` (`_pack_option` reads
'2 lb bag', '~1-2.5 oz jar', '10 count'). The need is compared in the package's unit, through grams
(`item_use.g_per_tsp`, else the matched food's portions via `_grams`) when the units differ. Options are ranked by
variant words ('frozen', '(dry)', 'of florets') against the ingredient, then fewest packages, then the smallest
total; a guessed size ('~', a range) only stands for one package. Count packs are 'N packages' with 'N count' in the
note. No size, no comparison, or an amount already in cans/jars: the exact amount, as before. `grocery.need` and
`grocery_plan.need` hold the meals' amounts, so a second meal recomputes the packages for the total (a cup of rice
shares the 2 lb bag) and `_unshop` recomputes them for what's left; a row whose qty was changed by hand (no longer
the packages for its need) only has packages added and taken back (`merge_qty` / `unmerge_qty` add '1 × 2 lb bag'
terms). `_buy_name` adds frozen / canned / fresh to the grocery name when the recipe says so only in a note or the
prep ('broccoli florets (frozen)'), so the right product (and its package sizes) is listed.

Descriptions: `description` on `recipes` and `foods` ('' = none), one line of at most `recipe_import.MAX_DESCRIPTION` (200)
characters: what it is and why you'd pick it. A recipe's `notes` stay for cooking notes. Every route that saves one goes through
`_describe`: left alone when the body doesn't send it, else `short_text` cuts it after the last sentence that fits, or after a
word with "…" (`shortText` in `web/recipeparse.js` is the same for pasted text; keep the two in step). It follows its item's
rules: only a recipe's own group changes it, a copy takes it along, and a household's change to a shared food is saved on its own version.
`PUT /api/recipes/{id}` with only `{"description": "..."}` changes nothing else of the recipe. `PUT /api/foods/{id}` is not like that: it
takes the whole food, and nutrients that aren't sent are emptied. The USDA importer doesn't write the column. The recipe
search doesn't look in it (the app sorts what is found by date, so those hits would bury the titles), nor does the food search (it also
matches ingredients). In the app `descLine(text, cut)` draws it: whole, in two lines (recipe cards) or in one (Log food); nothing when empty. Kitchen, grocery and plan rows have none:
`GET /api/fridge` (`meal` rows only: on any other row `recipe_id` is what it was bought for) and `GET /api/plan` send their recipe's as
`recipe_description` (null when the household may not see the recipe), and `rowDesc` looks up that of the food any other row surely is
(`surelyFood`: the same name, or `catalogFits`). Their `note` is something
else, though its field is also labelled Description.

Food catalog (`foods`): the recipe sheet's 66 foods plus ~6,900 generic foods from USDA
FoodData Central SR Legacy (public domain), loaded by `importer/import_usda.py`. The importer
downloads the zip into `data/usda/` (never the repo), skips baby/fast/restaurant food, and upserts
on (`source`='usda', `source_id`=fdc_id), so re-running updates instead of duplicating and
hand-entered rows are never touched. Whose food it is: `foods.household_id` NULL = shared by everyone (USDA, the
sheet's foods, the seeded restaurant dishes and snacks), else the household that added it (typed in, from a label, picked
online), and only that household sees it. Changing a shared food saves the household's own copy (`copy_of` = the original's
id), which takes the original's place for that household (`_save_food`; the old id finds it too, `_food_by_id`); only
the owner (`_library_keeper`) changes the shared row, and adds shared ones with `shared: true`. **Every query on
`foods` selects from `_foods_of(scope)`**, never from the table; scope = `_food_scope()` (this household, and its
recipe group's household: one that shares recipes with the owner also gets the owner's label foods, so shared recipes
weigh the same). Unique: (source, source_id) among the shared rows and within each household. A migration (meta
`foods_household`) gave the typed and online foods from before to household 1 (older label foods stay shared). `kcal`/macros/`fiber_g`/`sugar_g`/`sat_fat_g`/`sodium_mg`/
`cholesterol_mg`/`potassium_mg` are for `serving` (USDA's first household measure; "1 medium" for
fruit and vegetables); `per100` (JSON per 100 g) and `portions` (JSON `[{label, g}]`) let the app
work out any measure. `package` is typical US shelf sizes from `server/packages.py` (keyword
rules, first match wins, labelled "typical", not product data). A rule only looks at what the food is: words after
"with"/"prepared with"/"made with"/"in" are ingredients and are ignored, at least one rule word must be in the
name's first part (or the first three after a category or brand: "Fish, salmon", "OSCAR MAYER, Salami"), and
'!word' excludes ("oyster+!sauce"); sales forms (canned, frozen, deli, pickled...) count anywhere, else USDA's own can/container
measures. `GET /api/foods` ANDs the query words, ranks own foods first, then whole-word hits
(double weight before the first comma, so "Milk, reduced fat, 2%" is milk and "Eggplant" isn't
eggs), raw/fresh, shorter names; `limit=0` returns all. When no food has every word (a typo like "spagettit"), each word that matches nothing is
shortened letter by letter, down to 4, and the search runs again. The diary's Food list opens a portion
chooser (measure × how many) with the full nutrition table. `source='restaurant'` rows (restaurant meals, and
everyday snacks: `food_group` "Restaurant · <Cuisine>" / "Snack · <Kind>") never match an ingredient; the Food
list's picker browses them by group (`GET /api/foods/groups`, `GET /api/foods?group=`).
Log food (`logSheet`) is one search (`step` 'search') over recipes (title, in the browser) and `/api/foods` (both also match with spaces and punctuation ignored: `titleHas`, the squashed-name pass in `foods()`), with
rows for Search online, typing it in (`custom`) and a new recipe; the Filters button holds Show (Everything /
Recipes / Foods) and the restaurant / snack groups. A typed-in entry with calories is also posted to
`POST /api/foods/label` with `typed: true` (`source='typed'`, one '1 serving', never an ingredient's match) unless
its Save to the food list box is unticked. Meal and date (`#l-when`) show only once something is picked.
Eating from the kitchen: Log food's search also lists My kitchen rows (`kitList`, non-meal rows, by `titleHas`) under
"In your kitchen". Picking one opens the `kitchen` step, fed by `GET /api/fridge/{id}/eat`: `options` are the amounts
it can be eaten in (the row's own unit and the ones that convert: oz/g/lb, cup/tbsp/tsp/fl oz/ml, weight and volume
both when `item_use.g_per_tsp` is known, a sized package's '12 oz bag', or the count word), each with `have` (in the
kitchen) and `g` (grams in one); `have_g`; and `food`, the food list's best hit having every word of the name
(`_eat_food`), whose own portions ('10 twists') the app adds. Nutrition is per100 × grams, else typed in, and kept as
a typed food (serving = what was eaten) so the next time works it out. ¼ / ½ / All of it fill the amount. Log it
posts the diary entry with `fridge: {id, qty}` (an amount in the row's unit, or grams) or `{id, gone: true}` (a row
with no amount); `_eat_from_kitchen` takes it off with `_deduct` in the same transaction, never more than is there,
and notes `diary.fridge_id` / `fridge_qty` (exact) / `fridge_row` (the row, when it was used up). Deleting the entry
(`_put_back`, also the toast's Undo) adds the amount back or restores the row. A measure that can't be compared
with the row ('10 twists' of '1 bag') logs without taking anything. A food diary picture that the scan reads as
groceries (`opts.diary`) goes to the kitchen as before, then `eatOffer` asks "Eating some now?" and opens that step
(with one item, the picture goes with it as the food's picture).

Online lookup (`server/online_foods.py`, `GET /api/foods/online?q=`): only when the person taps **Search online**
(in Log food). USDA FoodData Central's Branded foods (`FDC_API_KEY`, else `DEMO_KEY`, ~10 searches an
hour), else Open Food Facts' search service (every word, then any word). `_rank` puts foods whose name ends in the
last word typed first. Results have the catalog's shape and nothing is saved until one is logged: the app then
posts it to `POST /api/foods/label` with `online: true` (`source='online'`: found by search, never an
ingredient's match, so it can't change recipe estimates). `foods.origin` says where it was found ('fdc', 'off'; '' = saved before 2026-12-29), and the app credits
it: `foodOrigin` in rows, `foodCredit` under results and where it is logged (Open Food Facts' licence, ODbL 4.3, asks for that). `GET /api/foods` also unjumbles a word found
nowhere ('begal' → bagel). Upstream failures are 424. Answers are cached in
memory.
Barcodes (`web/barcode.js`, `server/barcodes.py`, `barcodeSheet` and `productSheet` in `web/app.js`): Scan barcode in the +, or Barcode under "What is it?" for a
picture. Read on the device: the browser's `BarcodeDetector` when it knows EAN-13, EAN-8, UPC-A and UPC-E, else zxing-wasm from `web/vendor/`
(pinned; its README has source, hashes and licences), loaded when scanning starts and not in the shell cache. The camera wants two readings that agree. It goes off
before any next sheet, on Back and Cancel, and when the page is hidden (`visibilitychange`, `pagehide`); a permission given after that is ended at once. Back from the
product leaves it off, or it would read the same barcode again.
`GET /api/foods/barcode?code=&kind=`: only the number is sent. `barcodes.number` checks the check digit and makes every form 13 digits (UPC-A one 0 in front, UPC-E written
out, EAN-8 five 0s; `kind` settles 8 digits when a scanner read them). Then this household's own food with it (`_own_barcode`, strictly `hh()`, also when recipes are shared),
else Open Food Facts' product by number: 10 seconds, 1 MB, no redirects, found kept 6 hours in memory and not found 10 minutes, 100 an hour for a household and 14 a minute for
everyone together (theirs is 15 for one address). `down: true` = nobody knows, never "not found". Values that can't be true come back as None and named in `food.odd`; missing ones are None, never 0.
`productSheet` has it to check, then Log it / Kitchen / Groceries, each of which first saves it: `POST /api/foods/label` with `barcode`, `source` 'online' or 'typed' as below (so never an
ingredient's match) and `source_id` `gtin:<13 digits>` in place of name|brand. There is no column for it. `OFF_BASE` is only for the checks: `scratch_server.py` points it at nothing.

The add fields (My kitchen, recipe ingredients) use `foodSuggest` in `web/app.js`: a dropdown
of catalog matches under the field. Picking one in Grocery/My kitchen opens `foodQtySheet` (name made
plain by `shortFood`, size from the package/measures, how many, and where for the kitchen);
in the recipe editor's rows it only fills the name. The editor's quick-add box searches only the food part
(`query` option: "2 cups bla" searches "bla") and a pick adds a row keeping the typed amount and prep.
Enter with nothing highlighted adds the text as typed.
Edit food (`foodSheet`, opened from `ingSheet` on a recipe page): `GET /api/foods/match` lists the catalog foods an
ingredient row is weighed against; `PUT /api/foods/{id}` saves name, description, package, serving, serving_g and per-serving
nutrients (`per100` updated for changed nutrients, all of them if the serving weight changed; `portions` gets the
serving first). It sets `foods.edited`, which the USDA importer's upsert respects (`WHERE edited = 0`). No match =
`POST /api/foods/label`. The owner's edit of a shared food applies to all; anyone else's makes their own copy (see Food
catalog), and the sheet says which.
Nutrition labels (`web/label.js`, recipe editor → Scan a label): no AI. The receipt reader (`Receipt.readText`)
reads the photo on the device, `parseLabel` takes serving size/grams, servings, net weight and each nutrient
(OCR fixes: "Og" → 0g, a g read as 9 resolved against the %DV, sugar/fiber > carbs dropped). The person checks it
in a sheet; `POST /api/foods/label` stores a `source='label'` food (`source_id` = name|brand, so a rescan updates
it) with `per100` and `portions` from the serving grams, so `_grams`/the estimate weigh it like a USDA food and
search ranks it first. With `restaurant: true` it is a restaurant dish instead (`source='restaurant'`, brand = cuisine):
ranked with USDA foods and skipped by `_match_foods`, so it is never an ingredient's match. Hard photos (found < 5 key numbers): `readLabel` re-reads at ten widths through `Receipt.readPasses` and `mergeLabels` combines them. A sideways photo (few label words read) is tried in the other three directions (`upright`) and `onTurn` gets it turned. With 3+ key numbers read, the line-by-line passes go first and the rest are skipped when they fill the gaps. Node test: `require('./web/label.js').parseLabel(text)` / `mergeLabels([texts])`.

Nutrition on a grocery item (`nutriField` + `nutriWire` in `groceryEdit`, hidden in the Household aisle): the same reader (`READS.label`) or typed in, saved
with the sheet as a `typed` food under the item's name (so `_eat_food` and Log food find it, and it's never an ingredient's match). Only the household's own
food of exactly that name is filled in or changed; a renamed item saves its numbers under the new name.

Ready-made meals (`readySheet`): from the + menu, Plan, and `whatSheet` (`shot`: the picture becomes the first meal's, `uploadEntryPhoto` with
`item`). Each row's Read the label uses `READS.label`.

Photo scanning (`server/vision.py`): `POST /api/scan` sends the photo (shrunk to 1568 px JPEG in the
browser) plus the recipe titles and today's plan to Claude Haiku 5.5 with a JSON-schema output
format. The answer is `groceries` (items with qty and where they're stored) or `meal` (description,
matched `recipe_id` + servings, or estimated kcal/macros). The server drops non-food items,
fills location and use-by previews from `shelf_life`, and for a matched recipe recomputes the
nutrition from the recipe × servings. It saves nothing: the app shows a review sheet, then calls
`POST /api/fridge/bulk` (groceries) or uploads the photo and logs a diary row with `photo_id`
(meal, plus an optional "Leftovers: ..." fridge item). Errors use 4xx codes (412 no key, 424
upstream) because the app treats 502/503 as "PC offline".
Scanning is opt-in per device: `scan_devices` holds a label, the SHA-256 of a random token and the person who uses it
(`profile_id`, filled in when the device next asks for its status), so it goes when they delete their account.
`POST /api/scan/devices` (needs `ADMIN_PIN` from `.env`) makes one; the app keeps it in
`mp.scanToken` and sends it as `X-Scan-Token`. `/api/scan` returns 401 without a known token, and the app then forgets the token and hides the buttons.
An invite link can carry a `scan` token. PIN guesses: 1 s delay, lockout after 5 wrong in 10 min. `SCAN_MODEL` in `.env` overrides the model.

Receipt import (`web/receipt.js`, + → Receipt): no AI. Tesseract.js (loaded from jsDelivr on
first use, pinned 7.0.0) reads a photo or screenshot on the device after `binarize` (adaptive threshold,
so shadows and the table behind the paper turn white; dark mode is told by stroke polarity, not average
brightness, since paper on a dark table is dark on average). Labels and lists use `readText` (page mode 4; a read that comes
back thin tries the other turns). A receipt photo has its own way, `readReceipt`: `paperBox` finds the paper (largest patch bright in its
darkest colour), a small look each way round picks the turn (`textScore` over words Tesseract is sure of only: upside-down print
reads as long gibberish) and trims glare at the sides, `cutOut` enlarges, `flatten` straightens curled rows (upright strips slid until
their text rows meet), then `READINGS` (three widths/modes, a fourth when the prices don't come to the total). After each, `digitsAgain` cuts a size's digit that came out as a letter (`VAGUE`: "Sauceboz") out of the picture and reads it alone, digits only; one that stays unclear counts less in the vote.
From the third reading on, `sharpen` goes over all readings: digits in `provenWords` (a barcode's check digit, price less savings = "you pay", reg. price less saved, weight x rate, a total
printed three times) give an average shape per digit (`learnDigits`, 12 x 18 grey), and every other digit is compared with those; it changes only with a good match and a lead of 0.15 on what was read
(tried on 32 altered copies of four receipts: 557 of 568 prices right, `adds` never true with a wrong one). An 11+ digit code changes only if it then passes its check digit. `priceCells` does the same for an item line without a proper price: ink in the price
column, at the spacing of the prices around it, touching digits split at the least ink; all digits must pass, and anything right before them means none is taken. No proof on the receipt = nothing changes. `readTexts` parses
each text (`parseLines`), pairs their lines up in order and votes per field (`combine`); prices that agree with another printed fact
(`sure`, `cost` = weight x rate, `pay` = "price you pay") and codes that pass their check digit weigh more. `settle` may take one other
reading of one price when that makes the total. `adds` (shown in the review sheet) = prices + tax/round-up = the printed total; it never
fills a price in from the total, as that would hide other misreads. `parseReceipt` takes the lines
between the date/time line and the totals, skips payment/savings/tax lines, cuts the item code and
price off each name, expands shorthand (`ABBR`: GNT, BNLS, CHKN...) and repairs words against `VOCAB` (short words close to other groceries go in `ASIS`: known, but nothing is corrected to them; the list reader shares both)
(one or two letters off, lost first letters, or cut short at the receipt's name width: "TUR" → turkey).
Weight lines (`2.31 lb @`, also read as `Ib`/`1b`) and multiples (`2 @ 3.99`) become the qty; a multiple
after its item (or with the @ read as 0/8: `204.99`) is taken when count × unit = that item's line price.
Code-first receipts (co-op style: `813267020007  A2MilkWhole59oz  9.98 E`, 3+ such lines) join a following
line with no code and no price onto the name (no space when the name filled the column), and squashed
mixed-case names are split (`splitSquashed`) with their size dropped; mixed-case words get only one-letter
repairs, so brand words stay. `Reg. Price`/`You Saved`, `20% OFF -2.21`, `2/$5` are skipped; the items end
at `Non-Profit Round Up` or at a line costing about the sum so far whose amount comes again below (a misread TOTAL). Each item carries
`price` (what was paid for the line: less a following `-2.21` / `1.00-` deduction), `regular` (from
`Reg. Price:` or the line before a deduction), `code` (leading item code or an 11–13 digit one) and the parse
returns `store` (first header line that reads like a name). Only the read items go to the PC, never the photo:
`POST /api/fridge/preview` drops non-food and fills location/use-by previews (from the receipt date),
then the same review sheet as Snap calls `POST /api/fridge/bulk` with `date` (bought on; `_stock`
dates purchase, freezing and use-by from it). Works on every device, not only scan-enabled ones.
Parser and voting check: `node tools/receipt_check.js` (made-up receipts; never commit real ones). One text in Node: `require('./web/receipt.js').parseReceipt(text)`.
Prices (`#/prices`, `viewPrices`): the receipt review sheet has a Store field (matched to saved stores by
`storeMatch`, typos and cut-off names allowed) and "Save the prices" (on), which sends every priced line, food
or not, to `POST /api/prices/receipt` (the same store + day + line + price is skipped, so a re-read adds
nothing). Tables `prices`, `stores`, `price_alias`, `price_pref`, all per grocery household (`gh()`: a shared
grocery list shares prices; turning sharing on moves them to household 1). `pkey` = `price_code` (UPC-A that
passes its check digit, 11 digits get one, EAN-13 with a leading 0, produce PLUs; organic 9xxxx kept apart)
else `n:` + the name's sorted words; "Same item as" (`/api/prices/merge`) joins two and records an alias for
later receipts. Where to buy (`_price_mode`): the item's pick, else its aisle's (`aisle:<Aisle>`), else
cheapest for anything with a barcode or outside `NO_COMPARE` (Produce, Meat & Seafood, Bakery & Bread), else
just show prices; a pick is `store:<name>`. `_suggest` takes the lowest price per unit in the most common unit
among each store's latest price. `GET /api/prices/grocery` matches each open grocery row to a priced item whose
words contain the row's (fewest extra words; fresh food only within its aisle) and the grocery list shows
`priceHint` under each row, plus a By store view (`mp.gByStore`). A store picked on the grocery list (tap an item →
Set my store, or in Edit item) is kept per food as `food:<item_key>` (`food_pref_key`; `PUT /api/prices/pref` with
`food: <name>`), so it follows the food onto later lists and wins over the product's and the aisle's picks; rows
without prices get a `suggest` from it too, and each row returns `food_key` / `own`. Store names are only in the DB,
never in code.
Where a store is (`server/places.py`): `stores.place_id`, `maps_url`, `address`, `shared`, set through `POST /api/prices/stores` (a body
without them leaves them alone; renaming keeps them; both '' = off the map). Two ways to find it. `GET /api/places?q=` asks Google
(Places API (New), Autocomplete) when `GOOGLE_MAPS_KEY` is set, else answers `on: false`; the key only travels in a header to
Google and is in no answer, log line or error. `POST /api/places/link {url}` reads a pasted Maps link (also with words around it, as phones share
it) and needs no key: a full link is only parsed, never opened; only `maps.app.goo.gl/…` and `goo.gl/maps/…` are asked, over https, for where they
lead, up to 4 steps, each checked again; the address is resolved here, refused unless it is public, and connected to as checked; bodies aren't read. The place ID comes out of
the link's `0x…:0x…` pair (`_id_of`: Google doesn't document this; if it ever stopped working the stored link still finds the store by its name). A link that isn't
one place (directions, a search, coordinates) is a 400 that says what to do.
What may be kept, by Google's terms: place IDs for good; not the names and addresses its search answers with. So a store has the
name the person confirmed, `maps_url` is always built here (`places.link`, Google's documented Maps URL form; nobody can hand others some
other address), and `address` is only filled from the text of a pasted link. Search results have to say "Google Maps" next to them.
`shared` = 1 lets other households find the store (off by default; needs a `place_id`; at most 50 a household): `GET /api/stores/shared?q=` gives
name, address, link and place ID, never whose it is, one row per place, without the places you have. Nothing is copied, so turning it off, removing the store
or deleting the household takes it away at once. A store that joins or leaves a shared grocery list keeps its place but not `shared`.
Remembered names (`receipt_names`): a name fixed in the review sheet (`fixed: true` on that price line) or a
Prices rename is stored under the line's code key and `raw:` + its letters (`_rkeys`); `readReceipt` asks
`POST /api/prices/names` right after reading and uses them before the preview. Amounts: `parseReceipt` reads
the size out of the name (`sizeParts`: squashed or capitals, any unit in `UNIT_OF`; misread digits S→5 B→8 b/h→5, or 6 for packs; a bare Z ounce
unit is settled per receipt, `zOnly`, and one read as 2 by `caseZ`) and `amountOf` gives `qty` as the kitchen keeps
it ("2 × 59 oz each", "1 × 3 lb each", "12 each" for two 6-packs, "0.5 gallon", "0.41 lb", "1 each") with `count` = how many packages; squashed words with one misread letter
are split against `VOCAB` (`segment`: "milkihole" → milk whole).
Log food (meal-card Add, + > Food) opens `logSheet({ date, slot })`, the Food sheet: `usualFoods` (from their own diary, one tap = `again(e)`: the amount, numbers and
changes of last time, without its note, picture or kitchen row), the search, camera → `foodPhoto` (the scan on scan-enabled
devices, else `typePhoto` = `logSheet` with the photo attached, which has "Its label" → `labelQuick`; Edit food has "Read its label"; the label image isn't stored). `logSheet` ties its attached picture on save (`#l-tie-c` ticked): recipe → `kind='personal'` + `recipe_id` (household-only), food/typed → `kind='personal'` + `item=<name>` (the food's picture: this household's own, or everyone's from the owner), else `kind='meal'`; only `kind='meal'` photos are deleted with the entry; "Make it now" (today) → the
recipe step switches Already made / Cooking it: cooking runs `startCooking` (no diary row or deduction; a plan row
with `shop: false, have: true` (`have` sets `shopped`, so `/api/plan/shop` skips it), or the existing unmade one, then cook mode, where Made it / Log it are as usual); Upload (READS.shot, `uploadShow`) → `Label.readShot` (same reader, `parseShot`:
panels go to `parseLabel`, app/menu text in either word order) pre-filling the Custom tab, falling back to
the scan only when no numbers are read and it's enabled; Type it in → the Custom step.
List screenshots (Grocery → Add → From a screenshot) use the same reader (`readText`; `binarize` inverts
dark-mode pictures first) and `parseList`: drops checkboxes/bullets/numbering, phone status bar, Keep's
buttons, spreadsheet column letters, row numbers and header row; stops at Keep's "N checked items"; a
second cell that's an amount becomes ", qty"; "Ib" → lb; a word one letter off a `VOCAB` word is fixed
("Mik" → milk). The lines go into the Add a list box for editing; nothing is sent until Add.

Background readers (`bgRead` in `web/app.js`): every photo reader (`labelRead`/`labelFood`, and all of Snap through `readPhoto`)
is a job `{ kind, title, run(progress), review(result), onFail,
entryId, light, front }` on one serial queue (a text read is heavy, so one at a time; `light` ones, the AI scan, only wait for the PC and run at once). `front` = a sheet is waiting for it: it goes first and the tray stays out of it. `#bgtray` (fixed above the tab bar) shows the running job
and a "Check it" chip per finished one, so a later toast can't lose a result; the toast is only the first nudge, and a review
never opens by itself (only one with a `front` does). Jobs live in page memory (a reload drops them; hash routing keeps them). Log food's label photo logs a
placeholder diary entry first (`labelQuick`: name + meal, front picture tied by `uploadEntryPhoto`, no kcal); `labelCheck` later
PUTs the numbers on that entry. `mp.pendingReads` (localStorage, `pendSet/pendDel/pendText`) marks such entries: a live job reads
"Reading the label…", none "Label not read" (Edit food then offers Read the label again). Receipts and grocery scans have no placeholder.

Photos: `server/images.py` looks a recipe title up on Wikimedia Commons (the file
name must contain the title's words; drinks must say juice/smoothie/drink). Found images are
stored like uploads (`kind='professional'`, `source_url`, credit in the caption). A background
thread fills recipes with no photo, one every ~20 s, and waits 10 min on HTTP 429.
Licences (for a public, paid app): Commons results are kept only if `OK_LICENCE` matches (CC0, public
domain, CC BY / BY-SA); non-commercial, no-derivatives and unknown are skipped. The credit must stay visible (cover
figcaption; `docs/legal/credits.md`). Nothing is looked up on TheMealDB (its pictures aren't licensed for a paid app):
covers come from Commons only, single foods aren't looked up at all.
Icons (`web/foodicons.js`, Fluent Emoji flat, MIT, in the app shell so they work offline): every food without an uploaded
picture and every recipe without a photo gets one. `foodIcon(name)` and `dishIcon(title, category)` return inline SVG.
`FOODS` and `DISHES` are ordered word lists, first match wins, names made singular first (`words()`); a dish tries `DISHES`
first and the title before " with " first. `jar|#hex`, `salt|#hex`, `bottle|#hex`, `can|...`, `bell-pepper|...` colour the
contents. No match = a plate; not food (`NOT_FOOD`: paper towels) = '' and the app shows the first letter. To give a food
another icon, add its words above the line that catches it, then run `node tools/foodicons_check.js`.

Item pictures (a single food: rice, milk): a photo with `item_key` set, the item's words singular
with `DESCRIPTORS` removed (`item_key()`), so "White rice" rows share one picture and "fresh basil"
= "basil". GET grocery, fridge and recipe add `photo_id` to each row; `/api/photos` lists the
household's own. Without one the app shows the food's icon (above). An uploaded food picture is
its household's own (`shared` 0): only it sees it, and before any other. The owner's uploads are shared. The pictures
everyone sees are the owner's (`_library_keeper`) to edit or delete, and only the
owner starts `POST /api/photos/autofill`; others get 409, and the app hides those buttons (`isOwner()`,
`can_change` on each picture).

Photo votes: `photo_votes` (profile_id, subject, photo_id), primary key (profile_id, subject), subject `r:<recipe_id>`
or `i:<item_key>`, so each person has one favourite per recipe or food and voting again moves it. Needs a signed-in
person (`_require_me`); only photos everyone sees can be voted for (`_votable`: shared or found online). A recipe's winner is written into `cover_photo_id` by `_recompute_cover` (after a vote, unvote, unshare,
delete, a person or household removed): most votes; a tie keeps the current cover; no votes leaves the cover as it is.
The owner setting a cover marks it shared and, once anyone has voted, counts as the owner's vote (`_cover_picked`), so
the owner's pick wins ties but not more votes. Food pictures: `_with_item_photos` takes the household's own, then most votes, then newest;
uploads add a candidate (no longer replace).
`POST/DELETE /api/photos/{id}/vote`, `POST /api/photos/{id}/share` (own household's; a diary meal photo needs
`recipe_id` and becomes a `personal` photo of the recipe, so it outlives the entry; unsharing drops its votes and its
cover spot), `GET /api/items/photos?name=`. GET one recipe adds `votes`, `my_vote`, `votable`, `own`, `by` to each
photo. App: `recipeVotes`/`wireVotes` (the "Photos from everyone" strip under the hero), `photoVoteSheet`,
`itemPics` (Item picture and ingredient sheets), `castVote`. A removed household's shared photos stay (as household 1's).
The recipe's owner (its `rgroup`) can take another household's photo off it: `POST /api/recipes/{rid}/photos/{pid}/remove`
detaches it (recipe_id NULL, shared 0, its votes and cover spot gone), so it is back in the sharer's own gallery (where `_sweep_unlinked` takes it) and
never deleted by someone else; own and found-online photos still go through `DELETE` (`removeRecipePhoto` in the app).

Note bullets (Ideas & notes): `noteItems` in `web/app.js` turns a bullet into food names (the part
before ":" split on "/" and "or"; a comma list right after the ":" replaces the head when it has 3+
foods). `POST /api/items/lookup` returns each name's `photo_id`, kitchen rows and open grocery rows
(`_like_food`: `same_food` = exact, or one name's item-key words inside the other's = similar) and
queues the names for `_autofill_items`. The owner's sheet asks `/api/items/photo` at once for names never tried.

Recipe import (`server/recipe_import.py`): `POST /api/recipes/import {url}` fetches the page on the PC (the
browser can't, CORS) and reads the schema.org Recipe JSON-LD (`@graph`, `@type` lists, HowToSection steps,
ISO durations, yields, nutrition strings), else microdata + og: tags. The page's description goes in `description`. It saves nothing and returns raw
ingredient lines; the app parses them with `web/recipeparse.js` (`parseIngLine`: unicode fractions, ranges,
"(15 oz) can" → unit "15 oz can", unit words → tbsp/tsp/oz/lb..., ", prep"; `parseRecipeText` for pasted
pages; Node-testable). `cleanIng` first takes out pointers ("see notes", "(note 1)", "see recipe below"), footnote `*` and
what they leave empty; what else such a bracket said becomes the prep, unless it holds a number (it stays where it was).
Pasted text has a description when it is labelled ("Description: ...", or on the line below that word), or when one paragraph stands
above headings for both the ingredients and the steps.
Long steps: `splitStep` (same file) cuts a step over `MAX_WORDS` (25, the style guide's limit) at sentence ends, one sentence a
step; a short one (8 words) or one that leans on the one before ("Do not...", "It...", a bracket) stays with it when there is
room. Abbreviations, decimals, brackets and a unit's dot ("350 F.") are no sentence end. One sentence over the limit is cut
only at "; stir...", ", then stir..." (not after if/when/once) or "350 F. Bake", else it stays whole. Words and numbers are never dropped
or moved, only a full stop and a capital added at a cut. `splitDraft` does an import's steps (in `draftRecipe`), `parseRecipeText`
and `splitSteps` pasted ones. After Save, `POST /api/recipes/{id}/photo-url` downloads the page's picture, sets
`cover_photo_id` and marks `autophoto` so the finder leaves it. Fetches go only to public http(s) hosts
(every redirect hop is checked and connected to as checked, so a link can't reach the home network), no gzip, 4 MB page cap, 40 seconds in all.
A page is read with plain searches (`_tags`), never with one pattern over all of it: Python's `re` holds up every other request while it runs. Sites
that block bots (403) get a message pointing to "Paste the recipe text". The manifest's `share_target`
opens `./?url=` (or a link inside `text`), which boot turns into `#/recipe/new` with the import running.
Units (`server/units.py`, mirrored by `fixIng`/`canonUnit`/`unitFor` in `web/app.js`; keep the two in step): `UNITS` is the one list, stored singular or plural by amount (`unit_for`). `norm_ing(qty, unit)` returns qty, a known unit (or a size like "15 oz can" / "4 oz each", which `_grams` weighs) and the extra words, which callers put in prep/note (`note_with`); `norm_text` does a grocery/kitchen amount, term by term on " + ". Applied in `_recipe_children`, `_grocery_add`, `update_grocery`, `_stock`, `_fridge_edit`; `_fmt_term`/`merge_qty` write canonical words; `_units_migrate` cleaned the saved data once (meta `units_v1`). In the app `amtField` (number + unit dropdown, sends the saved text back untouched if not changed) is used wherever an amount is typed; there are no free-typed units.
Recipe editor: ingredient rows collapse to one line; section headings are rows, and on save each
ingredient takes the heading above it (an empty heading = no section, so any order round-trips).
A step over the limit gets `.long` (`markLong`, on every change to its text): a line, and Split it (`splitRow`) when `splitStep`
can cut it. It never blocks Save.
`sortable()` reorders rows with pointer events on a handle (touch-action:none), `pickOrType()` is a
dropdown whose Other… becomes a text box and always offers the current value.

Sugar: `sugar_g` = all of it, `added_sugar_g` = the added part (natural = the rest). On `foods` (and in `per100`),
`diary`, recipes' typed columns and `est_sugar_g`/`est_added_sugar_g`; they're in `_NUTRI`, `TYPED_COLS`/`EST_COLS`,
`LABEL_KEYS`, so estimates, `mods_delta` and logging carry them. Foods that give only the total (USDA SR Legacy, old labels,
typed-in) get the added part from `server/sugar.py` (`added_share(name, group)`: keyword and food-group rules, 0 / 0.5 / 1;
`fill()` sets the column and `per100`): `_sugar_foods` at every start (so a USDA re-import is covered), and on
`/api/foods/label`, `POST/PUT /api/foods`, `/api/foods/online`. Online: FDC nutrient 539, OFF `added-sugars`. The label
reader keeps "Includes Xg Added Sugars". `_backfill_estimates` re-estimated every recipe once. The limit is
`stats.added_sugar_g` (AHA: 25 g women, 36 g men; set even when the profile is incomplete); the diary card's `sbar`.
`_diary_sugar` (add/update diary): a new recipe entry sent with its own calories (photo scan) takes sugar from the recipe;
a sugar total with no added part gets `added_share(text)`.

Recipe nutrition estimate (`estimate_nutrition`): `GET /api/recipes/{id}` adds `calc` (per-serving
kcal/macros, `used` matches with grams, `missed` items). Each ingredient is matched with `_match_foods`
(cut/shape words like filet/crown dropped, a few aliases (`_ALIAS`) such as flour → all-purpose and Monterey Jack →
"Cheese, monterey", ketchup → catsup, mint → spearmint, bean sprouts → mung bean sprouts, red pepper flakes → red/cayenne
pepper, red/green bell pepper → sweet pepper, strip steak → top loin lean and fat, then fewer words; light/reduced/nonfat/
fat free/spread versions, and "pulled pork in barbecue sauce", lose to the regular one unless asked for. A food first has to
be the thing itself: `_names_it` (the words are in what the food is, not further back: "half" isn't "Pork, leg, rump half"),
and `_asks_more` leaves out special versions the ingredient doesn't name (`_SPECIAL`: gluten-free, breaded, a nut's butter; and
the app's own generic foods when only half named, so "cashews" aren't cashew milk). One word left over from a longer name counts
only when it's the food (`_HOW` words like "instant" or "green" never do). Only when that finds nothing, the rest. Ground meat goes to the food nearest to how lean it says it is (`_lean_asked`; ground beef that
doesn't say is 80%). A cup of heavy
cream is never weighed by USDA's "1 cup, whipped" measure unless the row says whipped;
USDA group prefixes like "Fish," skipped; plain/raw beats prepared) and weighed by `_grams`: weights
directly, cups/tbsp/tsp and counts (large, cloves, stalks) through the food's `portions`, a size in the
unit ("24oz Can") or the food's typical `package` for a bare can. Nothing is guessed when no measure fits;
items with no amount, water, and what's taken out again (`_STEEPED`: a cinnamon stick, bay leaves) are skipped. The food names
are kept in memory per household (`_food_names`) until a food changes: triggers on `foods` count meta `foods_version` up.
After a change to the matching, raise the meta key in `_backfill_estimates` (now `estimates_v2`): all recipes are worked out
again once, in the background. `tools/swap_check.py` has the matches that must hold. A recipe is weighed with the shared foods plus its own household's
(`_recipe_foods`), whoever opens it and in background work, so nobody else's food can change its stored `est_*`; what a person
swaps in or adds (`mods`) is weighed with theirs. The app prefers typed-in values and scales by the stepper.
Amounts are as eaten (`_as_eaten`, also in `mods_delta`): `ingredients.eaten` ('3 tbsp'; '0' = none) replaces the
written amount, which stays what's cooked with and shopped for. With none set, frying oil (`_fry_oil`: an "oil" row whose
prep says fry, or a cup+ while a step fries) counts `FRY_OIL_TBSP` (1 tbsp) a serving, no more than the written amount.
`calc.used` rows carry `eaten` and `fry` for the recipe page's note. The editor shows "Amount eaten" on oil rows.
The estimate is saved in `recipes.est_*` (`save_estimate`: on create, on update of ingredients/servings,
when opened if it changed, and a start-up backfill thread). `with_estimate()` fills missing typed
values from it for the recipe list (`kcal_est`=1 marks it) and diary logging/scans; plan, ideas and
the scan's recipe list use `COALESCE(kcal_per_serving, est_kcal)`. GET one recipe returns the raw
columns so the editor never mistakes an estimate for a typed-in value.

Meal changes: `mods` JSON `{skip: [key], swap: {key: {item, qty, unit, food_id, fridge_id}}, add: [{item, qty,
unit, food_id}]}`, key = the ingredient's `clean_item` lowercased (`ingKey` in the app), so reordering a recipe
keeps them. Stored on `diary.mods` and per person per recipe in `recipe_usual` ("my usual"). Calories are a
delta on the recipe's own numbers (`_recipe_nutrition` = typed or estimated per serving × servings +
`mods_delta`): skips and swaps change the batch (÷ recipe servings × servings eaten), extras are on the plate
(absolute). A swap with no amount keeps the original's; one that can't be weighed counts as no change
(`missed`). `_apply_mods` feeds `_needs`, so Made it leaves skipped items, uses a swap's `fridge_id` row first,
and the grocery list follows. **No `mods` in a request means the person's own changes** (`_start_mods`: their usual for the
recipe, then what they always use, see Ready swaps); an empty `mods` means as written. That goes for `POST /api/diary`,
`/api/recipes/{id}/shop` and `/made`, `/api/plan`, `/api/plan/preview` and a planned meal that gets another recipe. A planned
meal keeps the changes it was planned with (every-day ones too), whoever makes it; one planned as written is made with what the
maker's own recipe page shows. A meal photo the scan takes for a recipe comes back with the person's changes and their calories
(`meal.mods`), which the app logs. An entry sent with its own `kcal` never gets changes added. `exact: true` on `/api/plan/{id}/made` says
the changes sent are the ones, also when there are none. No total goes below zero.
App: `modsEditor` (shared by Edit meal, Log food and `changeSheet`), `state.cookMods[rid]` (seeded from the usual)
for the recipe page and cook mode.

Ready swaps (`server/swaps.py`: only rules and numbers, no database): `GROUPS` has 16 groups with their choices. Each choice has a
food (by `source` and `source_id`, never an id), its amount against the group's usual one (`vol`, `wt`, or `each` for a piece), a
note, and notes for steps (`use`, `bake`, `cook`) with the temperature it's safe at. `find` says which group an ingredient is in:
the whole name has to match, so buttermilk or peanut butter aren't. `offers(r)` applies the group's rule to the recipe's title,
category, ingredients and steps; every row with that name has to pass, and when in doubt nothing is offered. Add a made-up recipe to
`tools/swap_rules_check.py` with each rule you change.
`GET /api/recipes/{id}` adds `choices`: `{key: {group, label, ask, place, own, own_label, choices: [{item, qty, unit, food_id, pick, key,
label, kind, temp, note, prep, kcal, steps}]}}` (`_row_choices`). A choice goes into `mods.swap` as it is, `pick` = "milk/oat"; `kcal` is the
difference for one serving, worked out like `mods_delta`, so it's what gets logged. Amounts go by volume, weight or pieces as the row
is written (`_choice_amount`), rounded to what a cook can measure. A row that can't be weighed gets no choices. `r.choices` never says
what someone always uses.
What a person always uses: `swap_always` (profile, group, choice), `GET`/`PUT /api/swaps/always`, own only. `_always_for` gives the swaps
it makes in a recipe: only where that choice is offered and isn't the recipe's own. The order is this time > the recipe's usual > always >
the recipe. Two marks travel with `mods` between the server and the app and are never stored with a meal: `swap[key].always` (comes from
always; saving the usual leaves it out) and `own: [key]` (the recipe's own, no always here; kept only in `recipe_usual`). For someone
else `GET /api/recipes/{id}/usual` has neither.
The kitchen (`_is_need`): with a `pick`, a row counts when it is that choice, also under a shorter name (`swaps.same`: "Almond milk" is the
unsweetened one). "Milk" can be any plain dairy milk (`swaps.fits`), never oat or lactose-free; "Whole milk" isn't the 2% someone
picked. Ingredients without a pick match as before (`same_food`).
Foods the USDA list lacks come from `server/seed_foods.py` (sources in its docstring), once each at a start (meta `seeded_foods`); a changed
or deleted one stays that way. Search and matching rank them behind USDA's unless their whole name is asked for.
App: `web/swaps.js` (also runs in Node) places the notes on the steps (`stepNotes`) and shortens long lists (`shown`). `choiceChips` draws the
choices for `modsEditor` and `swapSheet` (the recipe page's button). Settings → What I always use lists and removes them. An older server
sends no `choices`: no buttons then.

Step phases: `steps.phase` is `prep`/`cook`/`finish` or '' (guess). `guessPhase` in `web/app.js` reads the
first verb, then any cooking/prep/serving word; a step with no clue keeps the previous step's phase, and
draining after cooking (pasta, not a can of beans) stays Cook. Cook mode tags each step Prep / Cook /
Serve & store (the recipe page doesn't list steps); the editor's per-step picker
shows the guessed phase name as its first option (no "Auto:" prefix) and saves a fixed phase only when one is chosen.

Item kinds (`web/varieties.js`): browser-only groups (apple, pasta sauce, ground beef...), each with
`match` phrases the name must END with (so "Apple juice" and "Pineapple" aren't apples), `not` phrases
("sweet potato", "peanut butter", "crushed red pepper") and `kinds`. `find(name)` returns the group and the
kind the name already spells out ("Green pepper" = Green). `grocery.variety` / `ingredients.variety` hold a
picked kind ('' = none); `item_pref` (vkey = group key) holds the household's usual kind, so a row shows
its own kind, else the implied one, else the usual (`kindInfo` in `web/app.js`). The server never matches
groups: it stores what the app sends. `_grocery_add` merges a row with a kind only into a row of the same
kind; a row without one merges into any row of that name. `_shop` carries the ingredient's kind;
`to-fridge` takes the shown kind (body `variety`) and puts it in the fridge note.
Node test: `require('./web/varieties.js').find('Granny smith apples')`.

Meals vs categories: `SLOTS` (diary and plan: Breakfast, Lunch, Dinner, Snack, Drinks) is when; `recipes.category`
is what it is; `recipes.good_for` (comma list of Breakfast/Lunch/Dinner/Snack, cleaned by `_good_for`) is which meals
it suits, used by the recipe list's filter and `/api/ideas?good_for=` (Dinner also takes unmarked Mains / Meal Prep).
The offered meal (`usualSlot`): a tapped card wins, else `GET /api/diary/last-slots` (the slot of that person's newest
diary row per recipe, so nothing extra is stored), else Drinks for Drinks / Cocktails, else the time of day. Drinks
has no `per_meal` budget. `_kinds_migrate` moved the old time-named categories once (meta `kinds_v1`).

Diary rows (`diaryRow`): picture = the entry's photo, else the recipe's cover (from `GET /api/recipes`), else the food's
item picture (`POST /api/items/lookup`). Tap opens `editMealSheet` (recipe) or `entrySheet` (both add or change the entry's `kind='meal'` photo, uploaded on Save; `PUT /api/diary/{id}` deletes the replaced one); `dragRow` moves a row to
another meal card (touch: 350 ms hold first; the live refresh waits while `state.dragging`).
`entrySheet` has Log food's Measure / How many (`entryAmount`): the amount isn't stored, `readAmount` takes it from
the text ("Name (2 × 1 cup)", or a count: "Name (3)"), and the measures come from the food of that exact name.

Recipe ideas: `GET /api/ideas` ranks every recipe on each call. It loads the kitchen once (`_stock_for(con, None)`)
and runs `_take` without a plan per ingredient, so names, amounts and set-asides count exactly as in `_shop`
(`_counted` drops water, ice, salt, pepper; "optional" rows are dropped too). `tier` 1 = nothing missing, 2 = at
least half had in any amount (also through `_have_some`, looser names for ranking only), 3 = had before (`times`: diary days plus made plans), 4 = never had. Sort: tier 4 last, then mains/meal
prep, recent (eaten or planned within 7 days), tier, `missing_n`, `times`; ties shuffle once a day, so the order
is stable across refreshes. `limit=-1` returns all. In the app `ideaDeck` pages through that order (one timer
advances it, on the diary and Ideas & notes); tier 4 is hidden unless `state.tryNew` (the **Try something new**
chip, memory only), which shows only `times` 0, mains first. The Plan a meal list (`pickRecipe`) shows everything, or only `times` 0; typing a search ignores the chip.
The Plan page's **Suggested meals** card (`viewPlan`) is the same ranking, mains only, without what's already in
the shown week. **Fill empty dinners** follows `state.tryNew` and asks again for each day and takes the first main below tier 4.

Pages that filter share one button and sheet (`filterButton`, `filterBadge`, `filterSheet`): Recipes, Kitchen (Where, `mp.fridgeLoc`), Grocery (By store `mp.gByStore`, and what a tick does `mp.gTick`, which the badge doesn't count) and Photos (Type, `mp.photoKind`, filtered in the browser; "personal" repeats the server's rule). The food search's Filters button only opens its inline panel.

Recipe list sorting/filters are in the browser (`RSORTS`, `RFILTERS`, `filterRecipes`, saved in `mp.recipeSort`/`mp.recipeGood`/`mp.recipeFilt`). Sort, category, Good for and the quick filters are all set in the Filters & sort sheet (the Filters button is the only control above the cards; its badge counts what's on), which edits a copy and saves it only on Show. Pick for me (`#rpick`) picks from what's shown. A search that finds nothing offers to add it (`addRecipeSheet`, name filled in). A card's
star (`[data-fav]`) is handled by one document-level capture listener so it never opens the card. Cook mode
(`cookMode`) is a sheet, so the 5 s refresh doesn't reset it; `state.cookStep` and `state.ingGot` (ticked
ingredients) live in memory per recipe. `stepIngredients` matches a step's words to ingredient names, and
the sheet holds a Wake Lock while open. `stepTimes` finds every time a step names (with what it is for), and the
timers (`timers`, one interval) are module-level, so several run at once and outlive the sheet. A finished one
stays in cook mode's list until OK; a toast is only used when cook mode isn't the top sheet. A page reload drops them.

Step media: `steps.photo_id` (a picture or an uploaded clip, `photos.kind='step'` with no `recipe_id`, so it is
never a cover or a list thumbnail) and `steps.video_url` (YouTube/Vimeo become an embed with the
link's start/end; any other link is a `<video>`, and `#t=20,35` plays and loops that part). `recipes.video_url` is
the whole recipe's video, offered in cook mode on steps with none of their own. GET one recipe joins the step's
`media_type`. Steps are deleted and reinserted on every save, so the editor's step rows carry `data-pid`/`data-vurl`
and send them back. Uploads: images as usual, clips (mp4/webm/mov) only with `kind=step`, 60 MB cap (the quick tunnel
refuses over 100 MB); a picked file uploads at once and joins the step on Save, Cancel deletes it. `_sweep_step_media`
(on recipe save/delete) removes step media no step points at, after a day's grace. The importer reads HowToStep
`image`/`video` and the recipe's `video`; after Save the app calls `POST /api/recipes/{id}/step-photos` (by step
position, never touches the cover or `autophoto`) without waiting. The page's picture address sits on the editor row
(`data-img`), and `pos` is the row's place when Save was tapped (empty rows counted, as the server does), so it follows its step when
rows are moved, removed or split (the first part is the old row and keeps its media), and the live refresh shows them. Clips sit in the
photos folder, so the nightly rclone copies them too.

Recipe equipment (`recipeEquipment` in `web/app.js`): browser-only keyword rules (`EQUIPMENT`) over the
title, steps and ingredient prep notes; specialty entries carry `alt` cooking methods. Nothing is stored.

Daily targets follow `profiles.target_mode` (backlog item 8; `target_mode()`: '' = `own` once height and weight
are set, else `standard`): `standard` = FDA Daily Values (2,000 kcal, 50 g protein, 275 g carbs, 78 g fat, 50 g added
sugar), `general` = `_own_stats` on CDC's typical US adult height and weight for the sex (both averaged when `sex` is
'', not given) at the `age_band`'s age (`AGE_BANDS`), moderate activity, maintenance; `own` = the person's details.
`stats.mode` says which. New people get `sex` '' (the column's default is 'female'); `_own_stats` uses halfway
figures for it. The Health page's Daily targets card switches it (`targetsCard`, `bindTargets`).
Health stats (`_own_stats`): Mifflin-St Jeor BMR × activity factor = maintenance; ± 500 kcal
per lb/week of goal pace; floor 1200 (female) / 1500 (male). Protein 0.8 g per lb of goal weight,
fat 30 %, carbs the rest. Per-meal split 25/30/35/10 %. Suggested portion = meal budget ÷ recipe
kcal per serving, rounded down to ¼ so it stays within the budget.
The Health form's recommended pace (`recommendPace` in `web/app.js`) repeats this math in the
browser to pick the fastest of 0.5/1/1.5/2 lb/wk that stays within the safety limits.
The details form is a sheet (`detailsSheet`). The Health timeline (`timeline` in `web/app.js`) is browser-only:
one `GET /api/diary` for the range plus the weights, drawn as three SVG panels on one day axis (no dual
axes), sized to the card's width. Targets come from the current `stats`, not from what they were on each day.

## Backup (`server/backup.py`)

Nightly task. SQLite online backup to `BACKUP_DIR\db` (checked before it gets its name), then rclone uploads it to
`RCLONE_REMOTE` (`gdrive-mealprep:` = `gdrive:Meal Prep Backups`) and copies new photos. Same method as the emusync repo:
rclone with the user's own OAuth client, an alias remote for one folder, config in `%APPDATA%\rclone\rclone.conf` (never in
the repo). Drive for desktop is not used. Log in `data\backup.log`; exit 2 when something failed or was held back.

The app promises that deleted things leave the backups after about 30 days, so nothing outlives `KEEP_BACKUPS` days:
- Database copies expire by the date in their name, here and on the remote, also after missed nights. They stay while
  the database is under half the size of the largest copy, until `--remove-anyway` says that is right.
- Photos: one the database still lists is never removed from the remote, even if its file is missing here (it says so). One in `gone_files` was
  deleted on purpose and moves on the remote to `photos-removed/<date>/`. Any other that isn't here moves only while there are
  few (20, or 10% if that is more); above that all of them stay and the run exits with 2. In one night at most 200, or half
  the remote's photos if that is more, move at all.
  Dated folders are deleted `KEEP_BACKUPS` days later, past Google Drive's bin.
- `--check` counts what is where and what would go, changing nothing. `--remove-anyway` is one run past the limits.
- Hand-made copies directly in `data` named `mealprep.pre-<what>.db` go too (`one_offs`), with their own `-wal`/`-shm`, by the time they were last written to
  (a copy that is written to later lives longer), and stay while the copies above stay. Others (`data\backups\pre-*`) don't expire; the log warns about old ones.

## Server log (`server/serve.py`)

`run_api.ps1` starts `python -m server.serve uvicorn server.app:app ...`: it puts a `Log` in place of stdout and stderr before uvicorn takes them, so prints,
access lines and tracebacks all go to `data\logs\server-<date>.log` (UTF-8, a time on every line, a new file each day). Files are deleted by the date in their
name after `KEEP_BACKUPS` days, never under 30: at the start, with each new day and by the nightly backup. The part of an address after `?` isn't written: it holds
searches. A log that can't be written or tidied never stops the server: lines wait in memory. A `data\server.log` from before is moved there whole at the first
start (its lines have no dates) and goes 30 days after its last line. `logs\start.txt` is the raw output of the last start, for when Python itself fails.
`cloudflared.log` names pages asked for while the tunnel had trouble: the nightly backup blanks its old lines in place, since the running tunnel holds the file. `tunnel.log`
and `backup.log` hold nothing about people. The rest of `uvicorn`'s own arguments stay in the command line: `run_api.ps1` finds its older run by them.

## Web (`web/`)

Single `app.js` (plus `shared.js`, which `delete-account.html` uses too, `receipt.js`, `varieties.js`, `recipeparse.js`, `reheat.js`), hash routes (`#/diary` = home: the Food diary, which took over the old Today page; `#/diary/2026-12-10` for another day; the 30-day calorie chart is on Health (`last30`); old `#/today` links redirect; `#/recipes`, `#/recipe/12`, `#/recipe/12/edit`,
`#/grocery`, `#/plan`, `#/health`, `#/photos`, `#/notes`, `#/settings`).
Settings in `localStorage` (`mp.*`). Invite links (`#setup=<base64url {gist,base,code}>`, `inviteURL`, made in
Settings → Invite someone) store the connection and open `#/join`; `code` is a new single-use code from `POST /api/household/invites`.
`takeInvite` reads one at the start and on `hashchange` (a link opened in an open page), and takes it out of the address.
A link without a code only connects a device (docs/setup.md); on a device that is signed in it does nothing.
Sign-in: `mp.authToken` is the account's token, sent by `rawFetch` as `Authorization: Bearer`. `signedIn()` = there is one; the
router sends a device without it to `#/join`. `viewJoin` asks `GET /api/auth/me` (`whoAmI`): signed in with a
person → in; signed in with none → `joinHousehold` (invite code, or start one; `joinAs` when the invite was made for someone without the app); else `joinAccount` (Sign in / New
account, Forgot password by emailed code). A 401 "Sign in…" signs the device
out (`noSignOut` skips that); a 412 sends it to `#/join` (no household, or `verify_email` → `joinVerify`, where a mistyped
email can be changed). Signing out also drops the cached answers (`dropCopies`). `deleteAccountSheet` (Settings → You, the join pages) shows the server's
preview, then `forgetDevice` clears everything but the connection and the theme and reloads on `#/join`; the person's
other devices sign out at their next request. Settings → You: the account's email (confirm), password,
email change and Devices (`/api/auth/sessions`). Opening an invite link stores `mp.inviteCode`, which fills in the New account form's Invite code
(`joinAccount`; shown when the server asks for one) and `joinHousehold`, where the person
picks Join or Start my own.
From before accounts: `forgetOldSignIn` runs at the start and removes a saved household key and person token. A device that had no
account signs out with it, and `mp.oldSignIn` ('device', or 'link' for an old invite link with a key) makes the sign-in page say
why, until someone signs in there or opens a link with a code. GET responses are cached in `localStorage` so the last copy
shows when the PC is off. On a network failure the app re-reads the Gist (GitHub API, not the CDN
raw URL, which caches for minutes) and retries once. Photos are fetched with the sign-in and shown as
blob URLs. Ingredient quantities scale by parsing numbers/fractions in the qty text.

Bottom bar (`TABS`: Diary, Recipes, Plan, the round +, Grocery, Kitchen, More) under 900 px, sidebar above with Add on top (each page has its own colour, `.nav-<route>` sets `--nc`). The + and Add open `addMenu()`, the one place for Snap, Receipt and Ready-made meal (My kitchen has no buttons of its own for them); `addBadge(n)` puts a count on them.
The + stands `--plus-up` above the bar, so what floats at the bottom (toast, `.selbar`, `.savebar`, `.pickfab`, `.bgtray`) keeps clear of it with that and `--float-up`.
Sheets: `sheet(html, { from, sticky, wide, cls, onClose })` returns `s`. `sheetBar` makes its bottom bar out of the last button row in the html (`.foot`, or a `.row` with a `[data-close]` in it): `[data-close]` right, the last
direct `.btn.primary` in the middle, Back left when there is something to go back to, the rest in a row above. The bar's size and place depend only on the screen (`--sheet-gap`, `.sheet-bar`). `from: s2` = the next step after `s2`,
which stays in the DOM, hidden (`.scrim.under`), so ids in sheets are looked up with `$('#id', s.el)`. Page and nav code runs under open sheets too: don't look up a `data-` name on the whole document that a sheet also uses. `s.close()` = Cancel or finished: the whole chain goes. `s.leave()` = only this one goes and the one before is back (for a side trip that saved something); its
`s.onBack()` runs then. `s.setBack(fn, deep)` = a step inside the sheet (`logSheet`, `photoViewer`): Back runs `fn` first. Without `from` a sheet opened over another is a question: that one stays in sight and untouched. A promise is resolved in `onClose`, which runs however it closes.
`actionSheet` items with `next: true` keep the menu under what they open (`run(s)` passes `s` on as `from`). `sticky: true` = only its own buttons close it (work that would be lost).
All of it is `openLayer` (the `layers` stack; only `topLayer()` reacts to Escape, a tap outside and the phone's Back) and `syncHistory`: one history entry per open step, evened out just after something opens or closes, because
`history.back()` answers late and a sheet often closes on the way to another page. Nothing else may push or pop history entries for a sheet.
What the + opens: rows are `qrow` (PLUS = one tap does it, GO = the next step), the search box `searchBox`. Whatever saves with one tap runs in `once(kind, run)` (a second tap within 0.6 s
does nothing; don't nest one kind), says so in a `toast` with `undoBtn(run)` and, as its 4th argument, the page it went to (`'#/grocery'`, `diaryPage(day)`, or a function; `goPage` closes the sheets, except one with unsaved work), and draws the page with `refresh()` (never over a form being filled in).
A camera button calls `pickPhoto(true)` directly in the tap, before any await, or the browser refuses.
- Water: `waterSheet({ date, from })`, `waterCard(w)` in `viewDiary` (own diary, `water_on`), a row in Settings. `hasWater()` = the PC sends `water_on` at all.
- Recipe: `addRecipeSheet({ title, from })` → `linkSheet` (reads the page in the sheet, so a failure keeps the link), `recipeFromPhoto(file, { title, date, from })` (the scan where it's on for the
  device, else the name is typed) → `pickRecipe` as "Which one?", or Write it. All end in `newRecipe({ title, url, draft, file, paste, plan })`, which hands that to the editor once (`state.newRecipe`);
  `plan: { date }` goes on to Plan it after saving. `recipeMatches(name, recipes, strict)` ranks the recipes a name could mean.
- Plan a meal: `planSheet({ date, recipe, leftoverId, mods, from })` → `pickRecipe`, `planRecipe` or `planReady` (kitchen meals). `planRecipe` asks `POST /api/plan/preview` after every change with the same
  body `POST /api/plan` gets; only the newest answer counts and Plan it waits for it. Unticked rows go as `skip`. Without the preview on the PC (404/405) it plans without the lists.
- Groceries and Kitchen: `quickSheet({ title, top, foot, cam, none, from, suggest, add, food, more })`. `buyAgain` = kitchen food that runs out within a week, is at a quarter or less, or expired, then the
  most bought (`/api/prices`), minus what's on the list. `stockItem(id, variety)` = bought, `listed(res, text)` = the toast with Undo for `POST /api/grocery`. `scanGrocerySheet` with `to: 'buy'` starts on To buy.
- Snap: `snapNow` (the tile, or Photos beside it) → `whatSheet(p)` "What is it?". `p = newShot(file)` is one picture on its way: what was read off it (`p.got[choice]`), what is still being read (`p.jobs`), whether it's
  logged (`p.logged`) or kept for later (`p.late`). Sheets carry it (`sheet(..., { shot })`, passed on to the ones they open), and whatever saves calls `shotUsed(p)` (Undo: `shotUsed(p, false)`), which takes it off Later.
  `readPhoto(p, kind, from, show, failed)` reads one of `READS` (auto, meal, groceries = `/api/scan`; receipt, label, list, shot = on the device): from `p.got` when it's there, joining the job when it's still running, else
  with a sheet that opens `show(result, from)` when done; Keep going drops `job.front`, so the tray has it. A scan answer also counts for `auto` and for what it turned out to be: nothing is paid for twice. Failures aren't kept.
  `mealResult` also has New recipe (`newRecipe` with `kitchen`: the toast after saving offers `mealSheet`), Recipe photo (`recipePhoto`: upload, then the cover when the recipe is `mine`; Undo restores cover and vote)
  and To kitchen (`mealSheet` with `saved`, which returns to the result). Done ones are kept on `p` (`logged`, `recipePic`, `kitchen`); `shotUnused(p)` gives the picture back to Later only when none is left.
  Its Nutrition label button takes a second picture, `newShot(file, { of: p })` (`of`: no Keep going, and Cancel is about `p`), read with `READS.label`; `labelCheck` with `use` saves the food and hands back the
  numbers × servings (`labelOf`, also on Details), which replace the scan's on `m` (`m.label`, `m.amt` = the amount added to the diary text).
  `scanShow` → `mealResult` (Log it = `logMeal`; Details = `scanMealSheet`), `scanGrocerySheet` or back to the question; `receiptShow`, `labelShow`, `listShow`, `uploadShow`; `photoOfSheet` = My photo. The picture buttons of the
  other sheets (`foodPhoto`, `foodsPhoto`, `recipeFromPhoto`, `receiptImport`) skip the question; `elseBtn`/`elseWire` = their "Something else". The scan runs only from those and from Identify it / Groceries.
- Later: `later.list`, in IndexedDB `mealprep` / `later` (`{ who, at, type, data, got, pid }`, 2600 px so text can still be read; `who` = profile id @ server). `lateLoad` runs from `drawNav` when the person changes and deletes anyone else's;
  `dropCopies` and `forgetDevice` clear it. Cancel on any sheet about a waiting picture removes it (`lateCancel`, with Undo); Back keeps it. The count is `addBadge(n)`.
- Stores: `storesSheet(d, from)` (Prices → Stores & picks) and `addStoreSheet({ store, from })` (Stores on the grocery page too; with `store` it says where that one is). `GET /api/places?q=` with no text tells if the search is on;
  404/405 = an older PC, names only. A search result is saved by `place_id`, a pasted or shared one by the `maps_url` the PC gave. Links open only through `mapsLink()` (https, Google Maps hosts).
- My kitchen rows: `freeBar`, `freeText`, `heldLines` from `free_pct`, `free_qty`, `held_qty`, `planned`. Grocery rows name the first coming meal of their recipe (`/api/plan`).
Fonts: Nunito (`--font`) and Fredoka (`--serif`, the display face) are self-hosted in `web/fonts`. Theme follows the system unless Settings → Look sets
`mp.theme` (light/dark → `html[data-theme]`). Category colours come from `catClass()` + `--c-*` vars.

Every request to another site (recipe pages and pictures, Google Maps, USDA, Open Food Facts, Commons) runs inside a `Deadline`
(`server/deadline.py`): a socket's own timeout only measures silence, this ends the whole request in time however slowly the answer comes.

## Tests

No test suite; scripts in `tools/`, each on its own scratch server (`scratch_server.py`: never the live port or data, nothing sent out).
Run them with an empty scratch folder after a change in their area; each prints what it checked and exits 1 on a problem:
- `delete_check.py`: deleting accounts, and the owner removing a household. Fills every table, then compares everything left, row by row and file by file.
  Also the short sign-in of the web page.
- `log_check.py`: the server's log: a day's file, what isn't written in it, 30 days, an old log, files that can't be written or deleted; on Windows also `run_api.ps1` (a copy, with its own port).
- `mail_check.py`: the mailer against a made-up mail server that fails in every way, and every flow with a code.
- `backup_check.py`: `backup.py` with rclone on local folders, with lost, empty and half-empty photo folders, and copies made by hand (which go, which must not).
- `content_check.py`: a recipe taken out of the starter library, no TheMealDB lookups, `swap.py` and `gen.py --redo-marked`
  on made-up pictures (nothing is generated).
- `plus_check.py`: water, planning previews against what planning then does (also with made-up mixes of amounts), Undo row by row, what is free in the
  kitchen, stores and the Maps link reader. Google is a stand-in, nothing goes on the network.
- `describe_check.py`: descriptions of recipes and foods (saving, length, copies, who sees them), a USDA re-import, a database without the
  column, and what a recipe page gives: its description and its steps without their numbers.
- `swap_check.py`: ready swaps on a server: the calories each choice shows against what gets logged, what a person always uses in every place it
  counts, which milk in the kitchen is used, and which food an ingredient is matched to. `usda_sample.json` has the USDA foods it needs.
- `swap_rules_check.py` (no server) and `swaps_check.js` (Node): made-up recipes for where swaps are offered, amounts, and the notes on steps.
- `recipeparse_check.js` (Node, no server): splitting long steps without losing a word or number, cleaning ingredient lines, and a pasted description.
- `sign_in_check.py`: a new server and its first account, claiming a person without the app, what requests with the old
  headers get, the PC's tools, a database from before (cleared once, twice, and after an old backup is put back; nothing else
  changes), `set_password.py`, and the operator's rights.
- `isolation_check.py`: one household can't read or change another's private rows, foods, food pictures and private recipes'
  pictures, its foods don't change a library recipe's calories, and sign-up needs an unused invite. Nor can somebody in the same household read or
  change what a person with an account keeps private: every GET route of the app is asked, so a new one is covered by itself.
- `barcode_check.py`: every form of a number, missing and impossible values, saving and finding it again in one household only, Open Food Facts failing in every
  way (a stand-in, `--serve <port>` runs it alone), and the limits.
- `limits_check.py`: what one request may do to everybody else: sites that answer slowly or are really this PC, pages and texts made to be slow
  to read, numbers and days that aren't any, an Undo with made-up numbers, a meal that repeats since long ago, many wrong tries at once.
- `people_check.py`: people without the app (who may write, before and after a claim, also with requests under way), their invites, and Made it with
  Who ate it: sent twice, two people at once, Undo after somebody changed something, and the kitchen, plan and grocery list back as they were.

To try something by hand: `tools/scratch_server.py <scratch folder>` runs such a server and says how to sign in. What was run at the start: every endpoint with `curl`, the sheet import twice (second run
adds nothing), `backup.py` restore check, and a jsdom run of every route plus scale → grocery,
log-a-recipe and week → grocery flows with zero console errors.
