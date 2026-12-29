"""Where the ready swaps are offered, and what they do to an amount (server/swaps.py): made-up recipes for every rule, one
where the swap works and one where it would ruin the dish. No server, no database, no food list.

    python tools/swap_rules_check.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import swaps  # noqa: E402

problems: list[str] = []


def same(what, got, want):
    if got != want:
        problems.append(f"{what}: {got!r} instead of {want!r}")


def row(line: str) -> dict:
    """'1 cup|Whole milk|warmed|section' -> an ingredient ('1 1/2 cups' too)."""
    amt, item, prep, section = (line.split("|") + [""] * 3)[:4]
    w = amt.split(" ")
    n = 2 if len(w) > 1 and w[1][:1].isdigit() else 1
    return {"qty": " ".join(w[:n]), "unit": " ".join(w[n:]), "item": item, "prep": prep, "section": section}


def offers(title: str, category: str, items: str, steps: str) -> dict:
    return swaps.offers({"title": title, "category": category, "ingredients": [row(x) for x in items.split("; ")], "steps": [{"text": steps}]})


FLOUR, LIFT = "2 cups|All-purpose flour; ", "2 tsp|Baking powder; "
MUFFIN, TURN = "Whisk the eggs and milk into the flour. Bake 20 minutes until golden.", "Cook in a skillet until done."

# title, category, ingredients (the first is the one asked about), steps, what is offered:
# '' = nothing; 'a b' = these are among the choices and '-c' isn't
CASES = [
    # ---- milk: the cold and hot drinks, breakfast and batters; not what has to set
    ("Oat latte", "Drinks", "1 cup|Milk; 2 oz|Espresso", "Steam the milk.", "m2 skim oat almond_vanilla half_half coconut"),
    ("Banana pancakes", "Breakfast", "1 cup|Whole milk; " + FLOUR + LIFT + "1 large|Egg", "Flip when bubbles form.", "oat m2 almond -almond_vanilla -half_half"),
    ("Mashed potatoes", "Sides", "1/2 cup|Milk; 2 lb|Potatoes", "Mash the potatoes with the milk.", "oat m2 -almond_vanilla -soy_regular"),
    ("Warm oatmeal", "Breakfast", "1 cup|Milk; 1/2 cup|Oats", "Simmer the oats.", "almond_vanilla oat"),
    ("Vanilla custard", "Desserts", "2 cups|Milk; 4 large|Egg yolks", "Stir until thick.", ""),
    ("Rice pudding", "Desserts", "4 cups|Milk; 1 cup|White rice", "Simmer until thick.", ""),
    ("Coffee flan", "Desserts", "1 cup|Whole milk; 3 large|Eggs", "Bake in a water bath.", ""),
    ("Fresh cheese", "Snacks", "1 gallon|Whole milk; 1/4 tsp|Rennet", "Warm the milk.", ""),
    ("Berry trifle", "Desserts", "2 cups|Milk; 1 box|Pudding mix", "Whisk until thick.", ""),
    # ---- butter: for frying and stirring in; not in doughs, sauces that need it, or a dish named after it
    ("Skillet carrots", "Sides", "2 tbsp|Butter; 1 lb|Carrots", "Melt the butter and cook the carrots.", "olive_oil ghee plant"),
    ("Buttered peas", "Sides", "2 tbsp|Unsalted butter; 1 lb|Peas", "Toss the peas with the butter.", "olive_oil"),
    ("Peas with butter", "Sides", "2 tbsp|Unsalted butter; 1 lb|Peas", "Toss the peas.", "ghee plant -olive_oil"),
    ("Shortbread cookies", "Baking", "1 cup|Butter; " + FLOUR + "1/2 cup|Sugar", "Bake until golden.", ""),
    ("Hollandaise", "Sauces", "1/2 cup|Butter; 3 large|Egg yolks", "Whisk in the butter.", ""),
    ("Pan steak", "Dinner", "2 tbsp|Butter; 1 lb|Steak", "Swirl in the cold butter a piece at a time.", ""),
    ("Sage gnocchi", "Dinner", "4 tbsp|Butter; 1 lb|Gnocchi", "Cook until the butter is deeply browned and nutty.", ""),
    # ---- sugar: any in a drink or a sauce; only brown in baking; none in candy, jam or a yeast dough
    ("Iced tea", "Drinks", "1/4 cup|Sugar; 4 cups|Tea", "Stir until it dissolves.", "honey maple zero brown"),
    ("Peanut noodles", "Dinner", "1 tbsp|Brown sugar; 1/4 cup|Soy sauce", "Whisk the sauce.", "white honey maple zero"),
    ("Smoky ribs", "Dinner", "1/4 cup|Brown sugar|for the rub; 2 tbsp|Paprika; 3 lb|Pork ribs", "Rub the ribs.", "white zero -honey -maple"),
    ("Oat muffins", "Baking", "1/2 cup|Granulated sugar; " + FLOUR + LIFT + "1 cup|Milk", MUFFIN, "brown -honey -zero"),
    ("Milk bread", "Baking", "1/4 cup|Sugar; 3 cups|Bread flour; 2 tsp|Yeast", "Knead the dough and let it rise.", "brown -honey -zero"),
    ("Peanut brittle", "Desserts", "2 cups|Sugar; 1 cup|Peanuts", "Cook to hard crack.", ""),
    ("Strawberry jam", "Snacks", "2 cups|Sugar; 1 lb|Strawberries", "Boil until thick.", ""),
    ("Angel food cake", "Baking", "1 cup|Sugar; " + FLOUR + "12 large|Egg whites", "Beat to stiff peaks.", ""),
    ("Honey toast", "Breakfast", "1 tbsp|Honey; 2 slices|Bread", "Drizzle it on.", ""),
    # ---- rice: beside a dish, or cooked already; not a dish made of it
    ("Beef and broccoli", "Dinner", "1 cup|White rice; 1 lb|Flank steak", "Cook the rice. Serve the beef over the rice.", "brown jasmine basmati cauliflower quinoa"),
    ("Egg fried rice", "Dinner", "3 cups|Cooked white rice; 2 large|Eggs", "Fry the rice.", "brown cauliflower quinoa"),
    ("Chicken and rice soup", "Soup", "1/2 cup|White rice; 6 cups|Chicken broth", "Add the rice to the broth.", "jasmine basmati -brown -cauliflower -quinoa"),
    ("Rice pudding", "Desserts", "1 cup|White rice; 4 cups|Milk", "Simmer until thick.", ""),
    ("Mushroom risotto", "Dinner", "1 cup|Rice; 4 cups|Broth", "Add the broth slowly.", ""),
    ("Salmon sushi", "Dinner", "2 cups|Sushi rice; 8 oz|Salmon", "Cook the rice.", ""),
    # ---- bread and buns: around a filling; not when the bread is the dish
    ("Turkey sandwich", "Lunch", "2 slices|White bread; 3 oz|Turkey", "Stack it.", "whole_wheat sourdough gluten_free lettuce"),
    ("Backyard burgers", "Dinner", "4|Hamburger buns; 1 lb|Ground beef", "Grill the patties.", "whole_wheat gluten_free lettuce -sourdough"),
    ("Grilled cheese", "Lunch", "2 slices|White bread; 2 slices|Cheddar", "Toast the sandwich in butter.", "whole_wheat sourdough -lettuce"),
    ("French toast", "Breakfast", "4 slices|White bread; 2 large|Eggs", "Dip and fry.", ""),
    ("Bread pudding", "Desserts", "6 cups|Bread|cubed; 2 cups|Milk", "Bake until set.", ""),
    ("Garlic bread", "Sides", "1 loaf|Italian bread; 4 tbsp|Butter", "Broil.", ""),
    ("Baked meatballs", "Dinner", "2 slices|White bread|crumbled; 1 lb|Ground beef", "Soak the bread in milk.", ""),
    # ---- pasta: zucchini only where the pasta is boiled on its own and then sauced
    ("Spaghetti with tomato sauce", "Dinner", "12 oz|Spaghetti; 2 cups|Tomato sauce", "Boil the spaghetti until al dente. Toss with the sauce.", "whole_wheat chickpea gluten_free zucchini"),
    ("Baked ziti", "Dinner", "1 lb|Ziti; 2 cups|Ricotta", "Boil the ziti. Bake the pasta 25 minutes.", "whole_wheat chickpea -zucchini"),
    ("Lasagna", "Dinner", "9|Lasagna noodles; 2 cups|Ricotta", "Layer and bake.", ""),
    # ---- cream: in a sauce or soup, coffee; not whipped, not set
    ("Tomato cream soup", "Soup", "1/2 cup|Heavy cream; 2 lb|Tomatoes", "Stir in the cream.", "half_half evaporated coconut"),
    ("Morning coffee", "Drinks", "2 tbsp|Half-and-half; 1 cup|Coffee", "Pour.", "heavy -evaporated -coconut"),
    ("Chocolate mousse", "Desserts", "1 cup|Heavy cream; 4 oz|Chocolate", "Whip the cream.", ""),
    ("Waffle stack", "Dinner", "1 cup|Heavy cream; 4|Waffles", "Whip the cream to soft peaks.", ""),
    # ---- chicken: tofu and shrimp only for small pieces cooked fast; wings, whole birds and bone-in are the dish
    ("Chicken stir-fry", "Dinner", "1 lb|Chicken breast|cubed; 2 cups|Broccoli", "Cook the chicken to 165°F.", "thigh turkey tofu shrimp"),
    ("Baked chicken", "Dinner", "1 lb|Boneless skinless chicken breasts; 1 tbsp|Oil", "Bake to 165°F.", "thigh turkey -tofu -shrimp"),
    ("Chicken schnitzel", "Dinner", "1 lb|Chicken breast|sliced; 1 cup|Panko", "Fry until golden.", "-tofu -shrimp"),
    ("Slow cooker chicken", "Dinner", "2 lb|Chicken thighs|cubed; 1 cup|Salsa", "Shred the chicken.", "-tofu -shrimp"),
    ("Hot wings", "Dinner", "2 lb|Chicken wings; 1/2 cup|Hot sauce", "Bake to 165°F.", ""),
    ("Roast chicken thighs", "Dinner", "2 lb|Chicken thighs|bone-in, skin-on; 1 tsp|Salt", "Roast to 165°F.", ""),
    ("Stuffed chicken", "Dinner", "4|Chicken breasts; 1 cup|Spinach", "Fill and bake.", ""),
    # ---- sour cream, mayonnaise
    ("Baked potatoes", "Sides", "1/2 cup|Sour cream; 4|Potatoes", "Top the potatoes.", "light greek"),
    ("Sour cream cake", "Baking", "1 cup|Sour cream; " + FLOUR + LIFT + "1 cup|Sugar", "Bake until set.", ""),
    ("Tuna salad", "Lunch", "1/4 cup|Mayonnaise; 2 cans|Tuna", "Stir.", "light vegan olive_oil greek"),
    ("Hot crab dip", "Snacks", "1/2 cup|Mayonnaise; 1 lb|Crab", "Bake until bubbly.", "light -greek"),
    ("Garlic aioli", "Sauces", "1 cup|Mayonnaise; 2 cloves|Garlic", "Stir.", ""),
    # ---- tortillas: lettuce where nothing is folded and fried, corn where a small one does
    ("Fish tacos", "Dinner", "8|Flour tortillas|6 in; 1 lb|Cod", "Fill the tortillas.", "corn whole_wheat low_carb lettuce"),
    ("Bean burritos", "Dinner", "4|Flour tortillas|10 in; 1 can|Beans", "Roll the tortillas up.", "whole_wheat low_carb -corn -lettuce"),
    ("Tortilla chips", "Snacks", "8|Corn tortillas; 1 cup|Oil", "Fry the tortilla wedges.", ""),
    # ---- cheese: fat-free only where it needn't melt
    ("Chopped salad", "Lunch", "1/2 cup|Shredded cheddar cheese; 1 head|Lettuce", "Toss.", "reduced fat_free plant"),
    ("Stovetop macaroni and cheese", "Dinner", "2 cups|Cheddar; 8 oz|Macaroni", "Melt the cheese.", "reduced plant -fat_free"),
    ("Rigatoni bake", "Dinner", "2 cups|Shredded mozzarella; 1 lb|Rigatoni", "Bake until the cheese is bubbly.", "reduced plant -fat_free"),
    ("Pasta salad", "Lunch", "1 cup|Shredded mozzarella; 8 oz|Rotini", "Toss.", "reduced fat_free plant"),
    ("Fried mozzarella sticks", "Snacks", "12|Mozzarella|sticks; 1 cup|Panko", "Fry.", ""),
    ("Tomato salad", "Sides", "8 oz|Mozzarella|fresh, sliced; 3|Tomatoes", "Layer.", ""),
    # ---- ground beef, bacon
    ("Weeknight tacos", "Dinner", "1 lb|Ground beef|80/20; 8|Taco shells", "Cook the beef to 160°F.", "b90 b93 turkey chicken plant"),
    ("Smash patties", "Dinner", "1 lb|Ground beef; 1 tsp|Salt", "Press hard on the griddle.", "b90 b93 -turkey -plant"),
    ("Cobb salad", "Lunch", "4 slices|Bacon; 1 head|Lettuce", TURN, "turkey plant"),
    ("Bacon-wrapped dates", "Snacks", "12 slices|Bacon; 24|Dates", "Wrap each date in bacon.", ""),
    # ---- eggs: only where one or two just hold a batter together
    ("Blueberry muffins", "Baking", "2 large|Eggs; " + FLOUR + LIFT + "1 cup|Milk", MUFFIN, "banana applesauce flax whites"),
    ("Buttermilk pancakes", "Breakfast", "1|Egg; " + FLOUR + LIFT + "2 cups|Buttermilk", "Flip when bubbles form.", "banana applesauce flax whites"),
    ("Fudgy brownies", "Baking", "2|Eggs; 3/4 cup|Flour; 1 cup|Sugar", "Bake until set.", "banana flax"),
    ("Zucchini bread", "Baking", "2 large|Eggs; " + FLOUR + LIFT + "1 cup|Sugar", "Bake 50 minutes.", "banana flax"),
    ("Chocolate chip cookies", "Baking", "2 large|Eggs; " + FLOUR + "1 tsp|Baking soda", "Bake until golden.", "banana flax"),
    ("Big batch muffins", "Baking", "3 large|Eggs; 4 cups|Flour; " + LIFT + "2 cups|Milk", MUFFIN, ""),
    ("Baked custard cups", "Desserts", "2 large|Eggs; 2 cups|Milk", "Bake in a water bath.", ""),
    ("Plain cheesecake bars", "Baking", "2 large|Eggs; 1 cup|Flour; 16 oz|Cream cheese", "Bake until set.", ""),
    ("Lemon meringue bars", "Baking", "2 large|Eggs; 1 cup|Flour; 1 cup|Sugar", "Whip to stiff peaks.", ""),
    ("Sponge cake", "Baking", "2 large|Eggs; 1 cup|Flour; 1 cup|Sugar", "Beat the eggs until pale and thick.", ""),
    ("Soft dinner rolls", "Baking", "1 large|Egg; 3 cups|Flour; 2 tsp|Yeast", "Let it rise. Bake.", ""),
    ("Butter croissants", "Baking", "1 large|Egg|for the egg wash; 4 cups|Flour; 2 tsp|Yeast", "Brush with egg.", ""),
    ("Apple pie", "Baking", "1 large|Egg|beaten, to brush; 2 cups|Flour", "Bake until golden.", ""),
    ("Glazed cookies", "Baking", "1 large|Egg|egg wash; " + FLOUR + LIFT + "1 cup|Sugar", "Bake.", ""),
    ("Chicken cutlets", "Dinner", "2 large|Eggs; 1 cup|Flour; 1 lb|Chicken", "Dredge and fry.", ""),
    ("Cheese omelet", "Breakfast", "2 large|Eggs; 1 oz|Cheddar", "Cook until set.", ""),
    ("Scrambled eggs", "Breakfast", "2 large|Eggs; 1 tbsp|Butter", "Stir over low heat.", ""),
    ("Two-part muffins", "Baking", "2 large|Eggs; 1|Egg yolk; " + FLOUR + LIFT + "1 cup|Milk", MUFFIN, ""),
]

# names that hold a group's word but are another thing, and names that are it: (item, prep) -> group/own choice (+ variant)
NAMES = [
    ("Buttermilk", "", None), ("Condensed milk", "", None), ("Sweetened condensed milk", "", None), ("Evaporated milk", "", None), ("Coconut milk", "", None),
    ("Canned coconut milk", "", None), ("Milk powder", "", None), ("Milk", "powdered", None), ("Milk chocolate", "", None), ("Chocolate milk", "", None),
    ("Milk", "", "milk/whole"), ("Whole milk", "", "milk/whole"), ("2% milk", "", "milk/m2"), ("Low-fat milk", "", "milk/m1"), ("Fat-free milk", "", "milk/skim"),
    ("Oat milk", "", "milk/oat"), ("Soy milk", "", "milk/soy_regular"),
    ("Peanut butter", "", None), ("Butter lettuce", "", None), ("Butter beans", "", None), ("Butter", "softened", "butter/unsalted"), ("Salted butter", "", "butter/salted"),
    ("Powdered sugar", "", None), ("Sugar snap peas", "", None), ("Corn syrup", "", None), ("Light brown sugar", "packed", "sugar/brown"), ("Pure maple syrup", "", "sugar/maple"),
    ("Rice vinegar", "", None), ("Rice noodles", "", None), ("Rice", "sushi", None), ("Wild rice", "", None), ("Cooked jasmine rice", "", "rice/jasmine/cooked"),
    ("Rice", "long-grain, uncooked", "rice/white/raw"), ("Rice", "cooked", "rice/white/cooked"), ("Breadcrumbs", "", None), ("Bread flour", "", None),
    ("Brioche burger buns", "", "bread/white/bun"), ("Whole wheat bread", "", "bread/whole_wheat/slice"), ("Egg noodles", "", None), ("Lasagna noodles", "", None),
    ("Penne", "", "pasta/regular"), ("Cream cheese", "", None), ("Cream of tartar", "", None), ("Coconut cream", "", None), ("Heavy whipping cream", "", "cream/heavy"),
    ("Chicken broth", "", None), ("Chicken wings", "", None), ("Chicken sausage", "", None), ("Boneless skinless chicken thighs", "", "chicken/thigh"),
    ("Ground beef", "93% lean", "ground_beef/b93"), ("90% lean ground beef", "", "ground_beef/b90"), ("Ground pork", "", None), ("Bacon bits", "", None),
    ("Canadian bacon", "", None), ("Thick-cut bacon", "", "bacon/pork"), ("Egg yolks", "", None), ("Egg whites", "", None), ("Eggplant", "", None), ("Large eggs", "", "egg/whole"),
]

# teaspoons and grams -> what a cook can measure
VOLUMES = [(0.05, "1/8 tsp"), (.75, "3/4 tsp"), (2.25, "2 1/4 tsp"), (3, "1 tbsp"), (9, "3 tbsp"), (12, "1/4 cup"), (24, "1/2 cup"), (27, "1/2 cup"), (36, "3/4 cup"), (48, "1 cup"), (72, "1 1/2 cups")]
WEIGHTS = [(3, False, "1/4 oz"), (28.35, False, "1 oz"), (227, False, "8 oz"), (454, False, "1 lb"), (680, False, "1 1/2 lb"), (142, True, "140 g"), (453, True, "450 g")]

# the choice and the notes it must carry: (pick, where, place, words)
NOTES = [
    ("egg/banana", "note", "", "banana"), ("egg/banana", "note", "", "Mash"), ("egg/banana", "note", "", "denser and sweeter"), ("egg/banana", "use", "baking", "Add the mashed banana here"),
    ("egg/banana", "bake", "baking", "May need a few more minutes. Check that the middle is set."), ("ground_beef/turkey", "cook", "savoury", "165°F"),
    ("ground_beef/chicken", "cook", "savoury", "165°F"), ("ground_beef/b93", "cook", "savoury", "160°F"), ("chicken/thigh", "cook", "savoury", "165°F"),
    ("chicken/turkey", "cook", "savoury", "165°F"), ("chicken/tofu", "cook", "savoury", "no temperature"), ("chicken/shrimp", "cook", "savoury", "2 to 3 minutes a side"),
    ("pasta/zucchini", "cook", "savoury", "Don't boil"), ("rice/brown", "use", "savoury", "45 minutes"),
]


def main() -> int:
    seen: dict[str, set] = {}
    for title, category, items, steps, want in CASES:
        key = row(items.split("; ")[0])["item"].lower()
        got = offers(title, category, items, steps).get(key)
        have = got["choices"] if got else []
        if got:
            seen.setdefault(got["group"], set()).update(have)
        if not want:
            same(f"{title}: swaps for {key}", have, [])
        elif not have:
            problems.append(f"{title}: no swaps for {key}")
        for w in want.split():
            if w.startswith("-") and w[1:] in have or not w.startswith("-") and have and w not in have:
                problems.append(f"{title}: {key} {'offers' if w[0] == '-' else 'lacks'} {w.lstrip('-')} (has {' '.join(have)})")
    for g, v in swaps.GROUPS.items():  # every choice is offered in one of these recipes, or it's the group's usual one
        never = {c["key"] for c in v["choices"]} - seen.get(g, set())
        if len(never) > 1:
            problems.append(f"{g}: never offered here: {' '.join(sorted(never))}")
    for item, prep, want in NAMES:
        hit = swaps.find(item, prep)
        same(f"{item} ({prep})", "/".join(x for x in hit if x) if hit else None, want)
    # every row of a name has to be fine with it: the egg for the wash keeps both as they are
    r = offers("Berry muffins", "Baking", "1 large|Egg; " + FLOUR + LIFT + "1 large|Egg|for the egg wash", MUFFIN)
    same("an egg in the batter and one for the wash", "egg" in r, False)

    for t, want in VOLUMES:
        same(f"{t} tsp", " ".join(swaps.volume(t)), want)
    for g, metric, want in WEIGHTS:
        same(f"{g} g", " ".join(swaps.weight(g, metric)), want)
    same("pieces", [swaps.pieces(n) for n in (.1, 1, 1.4, 3.9)], ["1/2", "1", "1 1/2", "4"])
    for prep, want in (("(4 tortillas, 10 in)", 4), ("8 count", 8), ("6 thin slices", 6), ("cut in 1/2 in strips", None), ("2 in pieces", None)):
        same(f"counted: {prep}", swaps.count_of({"item": "Flour tortillas", "prep": prep}, "", 0), want)

    for pick, kind, place, words in NOTES:
        c = swaps.CHOICES[pick]
        text = c["note"] if kind == "note" else swaps.step_text(c, kind, place, "raw")
        if words not in (text or ""):
            problems.append(f"{pick}: {kind} says {text!r}, without {words!r}")
    for item, prep, want in (("Ground beef", "85% lean", "85% lean"), ("Ground beef", "80/20", "80% lean"), ("Ground beef", "", "80% lean"), ("Lean ground beef", "", "90% lean")):
        same(f"the recipe's own: {item} {prep}", swaps.own_label(*swaps.find(item, prep)[:2], {"item": item, "prep": prep}), want)
    # a temperature for every meat, poultry at 165, and none for tofu
    for g, v in swaps.GROUPS.items():
        same(f"{g}: safe temperatures", {c["temp"] for c in v["choices"]}, {"chicken": {165, 145, 0}, "ground_beef": {160, 165}}.get(g, {None}))
        for c in v["choices"]:
            same(f"{g}/{c['key']}: its own name is it", swaps.valid_pick(f"{g}/{c['key']}", next(iter(swaps.items_of(c)))), f"{g}/{c['key']}")

    # which food in the kitchen is the one that was picked
    for pick, name, want in (("milk/m2", "Milk", True), ("milk/m2", "Whole milk", False), ("milk/m2", "2% milk", True), ("milk/oat", "Oat milk", True),
                             ("ground_beef/b93", "Ground beef", True), ("butter/salted", "Butter", True), ("", "Whole milk", True),
                             ("milk/oat", "Milk", False), ("milk/lf_whole", "Milk", False), ("butter/plant", "Butter", False), ("ground_beef/turkey", "Ground beef", False)):
        same(f"{name} for {pick or 'no choice'}", swaps.fits(pick, name), want)
    # ... and which shorter names on the shelf are the same thing
    for pick, name, want in (("milk/almond", "Almond milk", True), ("milk/soy", "Soy milk", True), ("milk/pea", "Pea milk", True), ("milk/almond", "Vanilla almond milk", False), ("milk/m1", "2% milk", False), ("ground_beef/b90", "80% lean ground beef", False),
                             ("milk/oat", "Milk", False), ("milk/lf_whole", "Milk", False), ("milk/coconut", "Coconut milk", False), ("milk/oat_barista", "Oat milk", False),
                             ("milk/skim", "Milk", False), ("mozzarella/regular", "Mozzarella", True), ("mozzarella/fat_free", "Mozzarella", False), ("rice/white", "Rice", True),
                             ("rice/brown", "Rice", False), ("rice/cauliflower", "Rice", False), ("chicken/tofu", "Tofu", True), ("chicken/tofu", "Silken tofu", False),
                             ("egg/banana", "Bananas", True), ("egg/flax", "Flaxseed", True), ("egg/applesauce", "Applesauce", True), ("bread/white", "Whole wheat bread", False)):
        same(f"{name} is {pick}", any(swaps.same(pick, i, name) for i in swaps.items_of(swaps.CHOICES[pick])), want)

    for p in problems:
        print("PROBLEM:", p)
    print(f"{len(problems)} problem(s)." if problems else f"Swap rules: {len(CASES)} recipes, {len(NAMES)} names, the amounts and the notes are right.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
