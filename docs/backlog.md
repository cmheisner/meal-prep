# Backlog

Saved ideas, not started. Read `architecture.md` and plan with the user before building any of them.

## 1. Cooking for more than yourself (family and guests)

> Some people cook for more than just themselves when they have a spouse or family. Need a way to deduct the meals
> from the kitchen but not assign all the food as being eaten by just the user. Maybe set up a family household
> thing. Also needs to handle when I cook/share with guests.

- Cooking takes the full amount out of the kitchen; each diary gets only what that person ate.
- Family members: log their servings to them (or to nobody, if they don't track).
- Guests: servings that leave the kitchen and go in no diary.
- Starting point: households and people already exist (`architecture.md`, "Households"). Check what they and
  the cooking / Log food flow already do before adding anything.
- Decided (2026-12-17): family members don't need an account. If someone already tracks what they eat, it should
  be easy for them to turn into an app user later. Leftovers: Claude's recommendation below.

What already works: **Made it** takes the whole recipe out of the kitchen, each person logs their own diary, and
`leftoversSheet` offers to save the servings made minus one per person in the household as a kitchen meal.
What's missing: logging for people who don't use the app, guests, and an accurate leftover count.

Proposed design:

- **People without the app**: a profile with just a name (no password), added under Settings → People, with
  optional height, weight and goals for a calorie target. It lives in the household only. Anyone signed in to the
  household may write to the diary of a person with no password (`_require_me` exception). Diaries of people with a
  password stay theirs alone.
- **Easy upgrade**: that person later picks their name in Join and sets a password. The first sign-in already sets
  one (`/api/login`), and the diary they already have stays theirs. Settings → People gets an **Invite** button on
  each person without the app that shares a join link with their name filled in. Once they have a password, others
  can no longer log for them.
- **Who ate it** (replaces the guess in `leftoversSheet` after Made it): one row per household person, with
  servings (0, ½, 1, 1½...). The cook starts at 1 and the others start at what they had last time. A **Guests**
  row shows a count only. The **Leftovers** line works itself out: made − eaten − guests, and you can change it.
  - The cook's servings go in their diary, as Log food does with the person's usual mods.
  - People without the app: their servings go in their diary.
  - People with the app: no diary entry. Their next Log food puts "*Cook* made *recipe* today" at the top, so they
    log it in one tap. Nobody writes another app user's diary.
  - Guests: nothing is logged; the servings just leave the kitchen.
- **Leftovers (recommendation)**: they stay one shared kitchen meal row and belong to nobody, as now. Whoever
  eats them logs it at that time, through Ate it or Log food, which already deducts the kitchen row. Splitting
  leftovers up front guesses who eats what later and goes wrong once someone else takes a portion.
- **Order (decided 2026-12-17)**: item 2 (real accounts) gets overhauled first; build this after. Re-check the
  design above against the new account model then, especially "people without the app", the upgrade/Invite step
  and the `_require_me` exception.

## 2. Real user accounts

> Need to make the user account a legit app user account, with security and stuff.

- Starting point: today's access is household keys and per-person tokens (`architecture.md`, "Households").
- To decide: sign-in method (email + password, passkeys, Google), account recovery, how existing households and
  data move over, and whether the app will be open to the public (that changes hosting and privacy needs).
- Do this as its own project with a security review. It comes before item 1 (decided 2026-12-17), since both
  change how people and households are modeled.
- Item 1 needs from it: a person in a household with no sign-in (name only, others can log for them) who can later
  claim that profile and keep its diary.

Step 3 ("household 1 made ordinary + isolation fixes"), checked 2026-12-20 by Claude:

- **Isolation**: `tools/isolation_check.py` makes two households and has the second read every GET route and try
  to change the first's rows by id. Nothing household-private reached the other household (grocery, kitchen,
  plan, notes, diary, weights, profile, prices, stores, invites). Only the shared-by-design parts showed: every
  recipe is readable by everyone, and any household can edit a catalog food.
- **Fixed**: Settings showed the "Other households" admin card to household 1, but on an account the admin is the
  operator (`OPERATOR_EMAILS`), wherever they live. `GET /api/household`'s `owner` now follows that.
- **Still special about household 1, to decide before building:**
  1. Recipes: decided 2026-12-21, private to each household plus a starter library everyone reads. Built:
     `recipes.library`; the owner's existing recipes are the library, and the owner adds others with "In the
     starter library" on the recipe page. Per-recipe sharing with other households is still to come.
  2. Sharing a kitchen, grocery list or recipes works only with household 1 (your family's setup). Suggested:
     keep it for your own households until launch, then make it a link between any two households that both
     accept, or drop it.
  3. Catalog foods: done 2026-12-22. A household's foods are its own, its edit of a shared one makes its own copy, and
     only the owner changes the shared catalog. Food pictures work the same way.
  4. A removed household's recipes and photos go to household 1. Suggested: delete them, except recipes other
     households have planned or copied, which become library-owned (no household).
     When people delete their own account (2026-12-22) nothing goes to household 1: everything is erased, and other
     households keep the recipe's name in their plan and diary. The owner's own **Remove** still works the old way.

Steps 5 and 6, 2026-12-22: deleting your account, email that really sends (a Gmail app password is enough for now), and
everything needed to turn the old household key off are built. Still to do: set up the mail account, move the three people of household 1
over, set `LEGACY_AUTH=0` (docs/setup.md, "Turning off the old key"), and after a few quiet weeks take the old sign-in
out of the code.

## 3. A description on every item

> Add description to all items (meals/recipes, drinks, ingredients, etc).

- Covers recipes and meals, drinks, ingredients, catalog foods and other items in the app.
- Starting point: no item table in `server/app.py` has a description field. Recipes have `notes` (a recipe
  import puts the page's description there), and kitchen and grocery rows have `note`. Catalog foods have neither.
- To decide: which items count, whether the description is separate from those notes, who writes it (typed,
  imported or filled in for existing items) and where it shows.

Proposed plan (2026-12-20, Claude; not decided yet):

- **What gets one**: recipes (meals and drinks are recipes) and catalog foods (`foods`: ingredients, drinks and
  single foods). Kitchen, grocery and plan rows are copies of a recipe or a food, so they show its description
  instead of keeping their own; their `note` stays for "on the top shelf"-type notes.
- **Separate from notes**: a new `description` column (one or two plain sentences, about 200 characters: what it
  is and why you'd pick it). Recipe `notes` stay for cooking notes. From now on a recipe import puts the page's
  description in `description`, not `notes`.
- **Where it shows**: under the title on the recipe page, one line on recipe cards and in Log food results, and in
  the food and item sheets. Edited in the recipe editor and Edit food.
- **Shared library**: the catalog is global and recipes are read by everyone, so the description follows the same
  rule as the rest of the item (only the recipe's owner group, or anyone for catalog foods, can change it).
- **Existing items**: left empty unless filled. The recipes and foods live only in the PC's database, so filling
  ~700 recipes and the catalog has to run on the PC (a script that writes them in the app's own style, which also
  serves item 5's "own words" rule for the public library).

Questions for Curtis:
1. Recipes and catalog foods only, with kitchen and grocery rows showing the food's description: is that the
   right list, or should anything else get its own?
2. Keep it separate from recipe notes (and move import descriptions there from now on)?
3. Fill in the existing recipes and foods: leave them empty, or run a fill on the PC (written in the app's style,
   checked by you before it's saved)?

## 4. Pre-release: paid setup (do in the pre-release phase)

> For now, put the "cost items" in the backlog such as server hosting, dev account, own domain. We'll do those
> when we're in the pre-release phase.

Decided (2026-12-17): the app goes on the Play Store as a free app with no ads, plus paid features. It stays a PWA,
wrapped for the store as a Trusted Web Activity (Bubblewrap or PWABuilder). Data moves from the home PC to a hosted
server (not kept only on each phone), because households share data and photo scanning needs a server-held API key.

| Item | Cost (rough) | Notes |
|---|---|---|
| LLC | State filing fee, ~$50–500, plus yearly fee | Do this first: the Play account, domain, policies and billing go in its name. Keeps the owner's home address off the store page. |
| Google Play developer account | $25 once | Organization account (needs a free D-U-N-S number for the LLC). New accounts need a closed test with 12+ testers for 14 days before going public, so start finding testers early. |
| Own domain | ~$12/year | Needed for the store wrapper (`/.well-known/assetlinks.json` must be at the domain root, which `cmheisner.github.io/meal-prep` can't do). Point it at GitHub Pages or the server. Also gives a business email for the policies. |
| Hosting | ~$5–10/month | Small VPS (Hetzner or similar) running the same FastAPI + SQLite. Litestream for continuous backup to object storage. |
| Photo storage | ~$0–2/month at first | Cloudflare R2 (no download fees). |
| TheMealDB supporter key | Not needed | Decided to replace their pictures with our own AI-generated ones (item 5). |
| Anthropic API | ~$0.001 per scan | Set a monthly spend cap in the Anthropic console before launch. |
| Error reporting | $0 (Sentry free tier) | |
| Policy review | $0–few hundred | Lawyer or policy-generator check of `docs/legal/`. |

Order: real accounts (item 2) first, then LLC → domain → hosting → Play account → closed test → billing (item 6).

## 5. Release: legal cleanup of the starter library and app

> Start recipe library should be mine (we'll need to clean it up so we avoid legal issues). Take care of the legal
> issues.

Decided (2026-12-17): the public starter library is the owner's library, cleaned up. Users' own recipes stay private
unless shared with their household, so there's no public user content to moderate at launch.
Drafts of the privacy policy, terms and credits are in `docs/legal/` (see its README).

What was checked (2026-12-17), and what's left:

- **Recipe text**: 682 of 694 recipes are written in the app's own style ("Classic recipe", "Home version of a
  restaurant dish"), not copied, and no title uses a restaurant brand. Left to do:
  - Rewrite in our own words, or drop, the recipes that came from other people: ids 1–14 (Google Sheet), 15
    (YouTube video), 19 (copied from a recipe site) and 16–18, 20, 176–183 (no source). The owner checks each.
  - Ids 14 and 20 have a person's name in the title: rename for the public library.
  - Those to be reviewed (28 recipes: ids 1–20 and 176–183) are now out of the starter library, seen by the owner's
    household only, until rewritten.
  - Recipe id 19's cover photo came from that recipe site: remove it.
  - The starter library ships with "source" set to the app, not to the original sites.
- **Photos**: 550 Wikimedia Commons covers all have licences that allow commercial use, credited under the
  picture. Done in code: the photo finder now skips non-commercial / no-derivative / unknown licences. Left to do:
  595 TheMealDB pictures (62 covers, 533 single-food pictures).
  **Decided (2026-12-17): replace them with AI-generated pictures made free on the PC.**
  **Status (2026-12-21): all 1,051 made (62 covers, 989 foods). Review in progress at http://127.0.0.1:8772/
  (`tools/imagegen/review.py`, one at a time, starts on the undecided): 91 keep, 65 redo, 895 still to review.
  Nothing swapped yet; `swap.py --apply` puts in only the kept ones.**
  **2026-12-23:** the code looks nothing up on TheMealDB any more. Only the undecided pictures the app uses need
  review, 250 of them (the review page shows them first); the rest are library extras. The prompts for the redos
  below are fixed in `gen.py`; the 65 redos
  are being remade on the shared GPU box, then need a review too. The 91 kept ones are swapped in (140 photo rows, 70 foods
  in the library); 456 rows still hold a TheMealDB picture. Still to do: review, then `swap.py --apply` again.
  - **Redos so far (2026-12-21)**, remade with `gen.py --redo-marked` (new seed; `--remote USER@HOST` makes them on
    the shared GPU box with schnell):
    - 41 covers (of 62; 21 kept): Meatball Recipe, Black Beans, Taco Salad with Ground Beef, Fried Rice, Orange
      Chicken, Kung Pao Chicken, Egg Foo Young, Beef Stew, Sloppy Joes, Cheese Omelette, Drunken Noodles, Green
      Curry, Red Curry with Chicken, Pad Thai, Tom Kha Gai, Banh Xeo, Com Tam with Grilled Pork Chops, Beef Pho,
      Black Bean Soup, Buffalo Chicken Salad, Southwest Chicken Salad, Poutine, Mashed Potatoes, Southern Green
      Beans, Fettuccine Alfredo, Chicken Fettuccine Alfredo, Lasagna, Osso Buco, Tandoori Chicken, Lamb Biryani,
      Lamb Rogan Josh, Roti, Falafel, Chicken Shawarma, Shakshuka, Greek Salad, Lamb Chops, Moussaka, Duck Confit,
      French Onion Soup, Ratatouille.
    - 24 single foods (of the 94 reviewed; 70 kept): Anchovy Fillet, Apple Cider Vinegar, Beef Brisket, Black Pepper,
      Blueberries, Brandy, Cabbage, Cacao, Capers, Caramel, Cardamom, Celery, Chicken, Chicken Legs, Chicken Thighs,
      Chicken Wings, Chinese Broccoli, Chocolate Chips, Chuck Roast, Cider Vinegar, Clams, Cloves, Condensed Milk,
      Cucumber.
    - Fix the prompts before redoing, or a new seed gives the same mistake: 19 of the 24 foods were asked for as
      "a single <plural>" ("a single blueberries", "a single chicken wings"); plurals and loose foods need "a small
      heap of" or "a few" (`item_prompt` in `gen.py`, or `data/aigen/overrides.json` per picture). The covers' prompt
      lists the 4 first ingredients, which are often spices or sauces, not what the dish looks like (Beef Pho: star
      anise, cinnamon, cloves, coriander), so describe the plated dish instead.
  - Model: FLUX.1 [schnell] (Apache 2.0 licence, so the pictures can be used commercially), run locally on the
    PC's RTX 3070 Ti (8 GB) with a quantized model via ComfyUI or `diffusers`. Roughly 10–30 s a picture, so a
    few hours for all of them, run overnight. No online image service.
  - Look: realistic, not glossy or odd. Covers: the plated dish, natural light, overhead or 45°, plain table.
    Single foods: one food on a plain light background, matching the style of the current item pictures.
  - The owner reviews every picture before it replaces the old one (a contact-sheet page with keep / redo).
  - Credit caption "AI-generated image", so users know (transparency, item 8).
  - The online hosted server will have no graphics card, so before leaving the PC, pre-make pictures for the
    whole single-food list (about 1,000 names), and stop the TheMealDB lookups. New foods outside the list get
    a Commons picture or none.
- **In the app**: Settings → About with Privacy policy, Terms and Credits; a "not medical advice" line at sign-up
  and on Health → Daily targets; "estimate, check it" on scan results; account deletion in the app and on the web
  (Play requirement).
  Built 2026-12-21: Settings → About (the line and the three links, to the drafts on GitHub until the app has its
  own domain) and the line at sign-up with Privacy and Terms. Already there: "A guide, not medical advice" on Daily
  targets and "Amounts are estimates from the photo" on scan results. Built 2026-12-22: account deletion in the app
  (Settings → You → Delete my account). Still to do: a way to ask for it on the web, which Play also wants, and the
  privacy policy's words for it (its place in the app, 30 days in the backups).
- **Play Console**: Data Safety form (health and fitness data, photos, purchase history, no ads, no selling), the
  Health apps declaration, content rating, and the privacy policy URL.
- **Food data**: check whether Open Food Facts data is saved into our own food catalog. If it is, its share-alike
  licence (ODbL) applies to that part.

## 6. Paid features: photo scanning

> I would like the app to be free without ads but also want premium options (such as taking pictures and it auto
> filling out recipes/what it is, etc. since that has an actual cost to run).

- **Free**: everything that runs on the phone or costs nothing: receipts, nutrition labels, barcode scanning
  (new: on-phone scanner + Open Food Facts), recipes, diary, lists.
- **Paid**: AI photo scanning (meal and grocery photos), later recipe-from-photo / recipe-from-link import.
- Every user gets a few free scans a month (5–10) so they find out the feature exists. Counts and limits live on
  the server, per account, never on the phone.
- Billing must be Google Play Billing (Digital Goods API inside the store wrapper). The server checks purchases
  with Google's Play Developer API before allowing scans.
- **Decided (2026-12-17): subscription only.** Packs maybe later if people ask. Background: a subscription (~$1.99/month, renews until cancelled, includes e.g. 150
  scans/month) is one yes/no check on the server and gives steady income. Packs (e.g. 50 scans for $0.99, used up
  when spent) need a scan balance per account plus handling for refunds and chargebacks, but suit people who scan
  rarely.
- AI photo estimates are shown as estimates, and the person checks them before saving (already the case).

## 7. Growth plan: when users pass what we expected

> We should also have a plan for when our amount of users expands past expected (be prepared for upgrading our
> db server, whatever else we need).

Expected at launch: ~20 users in the first days, growth unknown. Build so that each upgrade is a setting or a
resize, not a rewrite:

**At launch (cheap now, saves pain later)**
- Photos in object storage (R2), not on the server's disk, so the server can be resized or replaced freely.
- Litestream continuous backup of SQLite; practise a restore once before launch.
- A health dashboard: server CPU / memory / disk, request time, error rate, scans per day, AI spend. Alerts by email.
- Anthropic monthly spend cap plus per-account scan limits (the one cost that can run away overnight).
- Rate limits on sign-up, sign-in and scanning.
- Keep the 5-second `/api/version` polling cheap (it's the busiest endpoint); be ready to slow it to 15–30 s.

**Triggers and what to do**

| Sign | Rough point | Action |
|---|---|---|
| Server CPU over 70% most of the day, or pages slow | ~1,000+ active users | Resize the VPS (minutes, one click) |
| Database writes waiting ("database is locked"), or more than one server needed | ~5,000–10,000 active users | Move SQLite → managed Postgres (Neon, Supabase or similar). Keep SQL plain now so this is a port, not a rewrite. |
| `/api/version` polling dominates traffic | ~2,000+ users online at once | Slow polling down, or switch to server-sent events |
| Photo storage or bandwidth bill grows | 50+ GB | Already on R2; add thumbnails and image compression |
| AI spend near the cap | Any time | Check for abuse, lower free scans, adjust price |
| Support email more than you can answer | — | FAQ page, in-app feedback form |

Each step up roughly doubles monthly cost (from ~$10 toward ~$50–100/month at several thousand active users).
Paid subscribers should cover it well before then; review costs against income each month after launch.

## 8. Privacy by default: everything personal is opt-in

> When it comes to users, I want to be completely transparent with them. Anything in the app that touches or uses
> PHI and any personal info should default to off, and the user has the choice to enable, and should easily be
> able to turn things back off. For example if they decide to share their info (name, weight, age, height) give
> them the option to choose a generic person option instead of providing exact numbers. If they share personal
> pictures and recipes with the public they can always remove it after. Always make it easy for them to change
> their minds.

Decided (2026-12-17): this is a rule for every feature, not a one-off. Build it with item 2 (real accounts).

- **Off by default, one place to change it**: Settings → Privacy lists every switch in plain words, each with
  what it shares and with whom. Turning one off takes effect at once and needs no confirmation hoops.
- **No personal numbers needed**: sign-up asks for nothing beyond the sign-in itself. For targets, the person picks:
  - **Standard day**: 2,000 kcal, the FDA Daily Values used on food labels. No information at all.
  - **General profile**: sex (or "prefer not to say", which averages the two) and an age band (18–34, 35–54,
    55+) with the typical US height and weight for that group (CDC averages) and moderate activity.
  - **My own numbers**: exact sex, birth date, height, weight and goals, as today.
  - They can move between the three any time. The weight log is optional and works on its own.
  - Built 2026-12-20 (accounts step 4, first part): the three choices on Health → Daily targets. Not yet: the
    privacy switches below.
- **Household sharing becomes opt-in**: today any household member can view another's diary. Change it to off
  by default, with separate switches for diary, weight and profile. Built 2026-12-20 (accounts step 4): Settings → Privacy.
- **Public sharing**: recipes and photos are private by default. Sharing with the household or with everyone
  is a choice for each item, and **Unshare** / **Delete** always works and removes it from others' view. To
  decide: what happens to copies other people already made with "Copy" (suggest: their copies stay, without the
  original photos or the sharer's name).
- **Photo scanning**: off until turned on, with a one-screen explanation of where the photo goes before the first
  scan. Built 2026-12-21: the notice before a device's first scan, and Settings → Photo scanning → What a
  scan sends. (Scanning was already off until the owner turns it on for a device.)
- **Error reports and analytics**: off by default, or collect nothing personal.
- **Anything new** that uses personal or health data follows the same pattern. Note it in the privacy policy
  (`docs/legal/privacy-policy.md`).
- Legal background: HIPAA doesn't cover a consumer app like this, but the FTC Health Breach Notification Rule
  does (breach notices), and laws like Washington's My Health My Data Act require opt-in consent for health
  data. Opt-in by default meets both.
