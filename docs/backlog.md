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

## 3. A description on every item

> Add description to all items (meals/recipes, drinks, ingredients, etc).

- Covers recipes and meals, drinks, ingredients, catalog foods and other items in the app.
- Starting point: no item table in `server/app.py` has a description field. Recipes have `notes` (a recipe
  import puts the page's description there), and kitchen and grocery rows have `note`. Catalog foods have neither.
- To decide: which items count, whether the description is separate from those notes, who writes it (typed,
  imported or filled in for existing items) and where it shows.
