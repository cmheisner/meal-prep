"""Natural vs added sugar for foods that only know their total sugar (USDA SR Legacy, most labels before 2020).

added_share(name, group) is the part of a food's sugar that counts as added: 1 for sweeteners, sweets, liqueurs,
sodas and other sweetened drinks and most processed foods (cereal, bakery, snacks); 0.5 for fruit packed in syrup,
flavored dairy and restaurant dishes that aren't desserts (sauces plus vegetables); 0 for fruit, vegetables, plain
dairy, grains, meat, nuts and 100% juice. Honey, syrups and juice concentrate count as added (FDA). It errs towards
"added", because the number is used against a daily limit.
"""
import json
import re
import unicodedata

# Says outright there's none added
_NONE = re.compile(r"\b(unsweetened|no sugar added|without (added )?sugar|sugar[- ]free|not sweetened)\b")
# The sugar in these is all added
_ADDED = re.compile(
    r"\b(sugars?|syrups?|honey|molasses|agave|sweetener|candy|candies|caramel|toffee|fudge|marshmallows?|jams?|"
    r"jelly|jellies|marmalade|preserves|frosting|icing|glaze|cookies?|cakes?|cheesecake|cupcakes?|shortcake|pies?|"
    r"cobbler|pastry|pastries|doughnuts?|donuts?|brownies?|muffins?|scones?|danish|sweet rolls?|cinnamon rolls?|"
    r"banana bread|beignets?|baklava|cannoli|macarons?|churros?|creme brulee|panna cotta|flan|gulab jamun|"
    r"mango sticky rice|pancakes?|waffles?|french toast|crepes?|nutella|hazelnut spread|marzipan|butterscotch|"
    r"gumm(y|ies)|graham|crisped rice|ice cream|gelato|frozen yogurt|sherbet|sorbet|popsicles?|pudding|custard|"
    r"gelatin dessert|parfait|milkshake|shakes?|frappuccino|mocha|pumpkin spice|chai|vanilla latte|lassi|"
    r"horchata|bubble tea|sweet tea|iced tea|vietnamese iced coffee|sweetened|soda|carbonated|cola|soft drinks?|"
    r"tonic|ginger ale|ginger beer|root beer|punch|lemonade|limeade|drink|cocktail|nectar|kombucha|liqueur|"
    r"amaretto|amaro|aperol|campari|creme de|drambuie|grand marnier|chartreuse|jagermeister|curacao|triple sec|"
    r"cointreau|kahlua|schnapps|galliano|frangelico|irish cream|baileys|limoncello|sambuca|st[- ]germain|"
    r"chambord|maraschino|benedictine|falernum|orgeat|grenadine|sour mix|vermouth|mirin|chocolate|cocoa mix|"
    r"ketchup|catsup|barbecue|bbq|teriyaki|hoisin|sweet and sour|granola|cereal bar|snack bar|protein bar|"
    r"concentrate|candied|glazed|frosted|covered|coated|dipped|condensed)\b")
# Not sugar the food is sweetened with: sugar snap peas, sugar-apple, sugar beets
_NOT = re.compile(r"\bsugar[- ](snap|apple|apples|beets?)\b")
_HALF = re.compile(r"\b(syrup pack|in syrup|heavy syrup|light syrup|extra light syrup|flavored|vanilla|fruit|"
                   r"strawberry|blueberry|peach|raspberry|chocolate milk)\b")
# Food groups whose sugar is mostly added (USDA's, as named by importer/import_usda.py, and the snack ones)
_ADDED_GROUPS = ("sweets", "bakery", "cereal", "snacks", "snack")


def _plain(s: str) -> str:
    """Lower case without accents: 'Crème de menthe' -> 'creme de menthe', 'Jägermeister' -> 'jagermeister'."""
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)).lower()


def added_share(name: str, group: str = "") -> float:
    n, g = _plain(name), _plain(group)
    if _NONE.search(n):
        return 0.0
    sweet = bool(_ADDED.search(n)) and not _NOT.search(n)
    if any(w in g for w in ("dairy", "fruit")) or re.search(r"\b(milk|yogurt|kefir|juice)\b", n.split(",")[0]) \
            or re.search(r"\b(latte|flat white|cappuccino)\b", n):
        # 100% juice is the fruit's own, a juice drink's is mostly added; fruit in syrup and vanilla yogurt are
        # about half from the fruit or milk
        if re.search(r"\b(drink|cocktail|punch|nectar|lemonade|limeade)\b", n):
            return 1.0
        if re.search(r"\bjuice\b", n) and not re.search(r"\b(concentrate|sweetened)\b", n):
            return 0.0
        return 0.5 if sweet or _HALF.search(n) else 0.0
    if sweet or "dessert" in g:
        return 1.0
    if g.startswith("restaurant"):
        return 0.5  # sauces, glazes and dressings next to the vegetables' own
    if re.search(r"\boats?\b|\boatmeal\b", n) and "flavored" not in n and "instant" not in n:
        return 0.0
    if any(g.startswith(x) for x in _ADDED_GROUPS):
        return 1.0
    return 0.0


def fill(f: dict) -> bool:
    """Set added_sugar_g (and per100's) from the total sugar when the food doesn't say. True if it changed."""
    changed = False
    share = None
    if f.get("added_sugar_g") is None and f.get("sugar_g") is not None:
        share = added_share(f.get("name"), f.get("food_group"))
        f["added_sugar_g"] = round(float(f["sugar_g"]) * share, 2)
        changed = True
    try:
        p = json.loads(f["per100"]) if f.get("per100") else None
    except (TypeError, ValueError):
        p = None
    if isinstance(p, dict) and p.get("added_sugar_g") is None and p.get("sugar_g") is not None:
        if share is None:  # the column was given (a label): per100 takes the same part of the total
            s, a = f.get("sugar_g"), f.get("added_sugar_g")
            share = float(a) / float(s) if s and a is not None else added_share(f.get("name"), f.get("food_group"))
        p["added_sugar_g"] = round(float(p["sugar_g"]) * min(1.0, share), 3)
        f["per100"] = json.dumps(p)
        changed = True
    return changed
