# Backlog

Saved ideas, not started. Read `architecture.md` and plan with the user before building either one.

## 1. Cooking for more than yourself (family and guests)

> Some people cook for more than just themselves when they have a spouse or family. Need a way to deduct the meals
> from the kitchen but not assign all the food as being eaten by just the user. Maybe set up a family household
> thing. Also needs to handle when I cook/share with guests.

- Cooking takes the full amount out of the kitchen; each diary gets only what that person ate.
- Family members: log their servings to them (or to nobody, if they don't track).
- Guests: servings that leave the kitchen and go in no diary.
- Starting point: households and people already exist (`architecture.md`, "Households"). Check what they and
  the cooking / Log food flow already do before adding anything.
- To decide: do family members without the app need a profile? How are leftovers split?

## 2. Real user accounts

> Need to make the user account a legit app user account, with security and stuff.

- Starting point: today's access is household keys and per-person tokens (`architecture.md`, "Households").
- To decide: sign-in method (email + password, passkeys, Google), account recovery, how existing households and
  data move over, and whether the app will be open to the public (that changes hosting and privacy needs).
- Do this as its own project with a security review. It probably should be designed before item 1, since both
  change how people and households are modeled.

## 3. Track sugar (daily sugar allowance)

> Need to track sugar as well for daily sugar allowance. Natural and unnatural sugars make a difference in our health.

- Track a daily sugar total in the diary and against a daily allowance, alongside calories and macros.
- Split natural sugars (fruit, milk, and so on) from added sugars (sweets, syrups, and so on), since they affect
  health differently.
- Starting point: the nutrition fields that foods, recipes, and diary entries already carry (`architecture.md`).
  Check how calories and macros are stored and entered before adding a field.
- To decide: where the allowance number comes from (a fixed guideline or set per person), and whether natural and
  added sugar each get their own allowance or only added sugar does.
