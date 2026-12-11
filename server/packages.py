"""
Typical US grocery package sizes for the food catalog ("15.5 oz can", "1 gal jug").

USDA's generic foods say what a cup or a slice weighs, not what the store sells, so these are
common shelf sizes from general knowledge, shown as "typical", not product data. A store's own
sizes vary by brand.

Each rule is (words, sizes). `words` is a space-separated list of alternatives; an alternative
with '+' needs every part ('bean+canned'). Names are matched as lower-case words with a trailing
's' dropped, so 'beans' = 'bean'. First match wins: specific rules come before general ones.
"""

from __future__ import annotations

import re

RULES: list[tuple[str, str]] = [
    # Snacks and juices first, so "oatmeal cookies" and "apple juice" don't land on oats or apples.
    ("candies", "1.5 oz bar · 10 oz bag"),
    ("chip+potato potato+chip", "8 oz bag · 1 oz bags ×10"),
    ("chip+tortilla tortilla+chip", "11 oz bag"),
    ("popcorn", "3-pack microwave bags (3.2 oz each) · 30 oz jar (kernels)"),
    ("pretzel", "16 oz bag"),
    ("cookie", "13 oz pack · 14 oz pack"),
    ("rice+cake cake+rice", "4.5 oz pack (14 cakes)"),
    ("cake cheesecake cupcake", "whole cake (~1.5-3 lb) · single slices"),
    ("cracker", "13.7 oz box · 8 oz box"),
    ("granola+bar cereal+bar snack+bar bar+granola", "6-pack of 1.5 oz bars"),
    ("nectar", "11.5 fl oz can · 64 fl oz bottle"),
    ("frozen+concentrate concentrate+juice", "12 fl oz can (frozen)"),
    ("juice+orange orange+juice", "52 fl oz bottle · 89 fl oz · ½ gal carton"),
    ("juice+apple apple+juice", "64 fl oz bottle · 6-pack of 6.75 fl oz boxes"),
    ("juice drink", "64 fl oz bottle"),
    # Canned and boxed first, so 'beans, canned' doesn't fall through to dry beans.
    ("broth stock bouillon+liquid", "32 fl oz carton · 14.5 oz can"),
    ("bouillon", "3.75 oz jar of cubes · 8 oz jar of paste"),
    ("soup+condensed", "10.5 oz can"),
    ("soup+canned soup+ready-to-serve chowder", "18.6 oz can · 15 oz can"),
    ("soup+dry soup+dehydrated", "2 oz envelope · 3 oz cup of noodles"),
    ("coconut+milk+canned coconut+cream", "13.5 fl oz can"),
    ("evaporated", "12 fl oz can"),
    ("sweetened+condensed", "14 oz can"),
    ("tomato+paste", "6 oz can"),
    ("tomato+sauce marinara spaghetti+sauce pasta+sauce", "24 oz jar · 15 oz can · 8 oz can"),
    ("tomato+canned tomato+stewed tomato+crushed tomato+diced", "14.5 oz can · 28 oz can"),
    ("salsa", "16 oz jar"),
    ("ketchup catsup", "20 oz bottle · 32 oz bottle"),
    ("mustard+prepared", "8 oz bottle · 14 oz bottle"),
    ("bean+refried", "16 oz can"),
    ("bean+baked", "16 oz can · 28 oz can"),
    ("bean+canned chickpea+canned garbanzo+canned lentil+canned pea+canned+mature",
     "15.5 oz can · 29 oz can"),
    ("tuna+canned tuna+light tuna+white", "5 oz can · 12 oz can · 2.6 oz pouch"),
    ("salmon+canned", "14.75 oz can · 5 oz can"),
    ("sardine", "3.75 oz can"),
    ("anchov", "2 oz tin"),
    ("clam+canned crab+canned", "6.5 oz can"),
    ("chicken+canned", "12.5 oz can · 5 oz can"),
    ("corn+canned corn+cream", "15.25 oz can"),
    ("olive+ripe olive+canned olive+pickled", "6 oz can (drained) · 5.75 oz jar"),
    ("pickle", "24 fl oz jar · 16 fl oz jar"),
    ("canned", "15 oz can"),
    # Dairy and eggs (nut butters first: "peanut butter, without salt" is not butter)
    ("peanut+butter almond+butter nut+butter", "16 oz jar · 28 oz jar · 40 oz jar"),
    ("cream+half", "1 pt (16 fl oz) · 1 qt (32 fl oz)"),
    ("cream+whipping cream+heavy cream+light cream+fluid", "1 pt (16 fl oz) · ½ pt (8 fl oz)"),
    ("cream+sour sour+cream", "16 oz tub · 8 oz tub"),
    ("topping+whipped dessert+topping", "8 oz tub · 13 oz can (aerosol)"),
    ("creamer", "32 fl oz bottle · 16 fl oz bottle"),
    ("yogurt+greek", "32 oz tub · 5.3 oz cup"),
    ("yogurt kefir", "32 oz tub · 6 oz cup"),
    ("cheese+cottage", "16 oz tub · 24 oz tub"),
    ("cheese+cream cream+cheese", "8 oz block · 8 oz tub"),
    ("cheese+ricotta", "15 oz tub · 32 oz tub"),
    ("cheese+parmesan+grated cheese+parmesan", "8 oz tub (grated) · 5 oz wedge"),
    ("cheese+shredded", "8 oz bag · 16 oz bag"),
    ("cheese+mozzarella", "8 oz bag (shredded) · 16 oz block · 8 oz fresh ball"),
    ("cheese+feta cheese+goat cheese+blue", "4 oz crumbles · 6 oz block"),
    ("cheese+american cheese+pasteurized cheese+process", "12 oz pack (16 slices)"),
    ("cheese", "8 oz block · 8 oz bag (shredded) · 16 oz block"),
    ("milk+buttermilk buttermilk", "1 qt (32 fl oz) · ½ gal (64 fl oz)"),
    ("milk+chocolate", "½ gal (64 fl oz) · 1 qt (32 fl oz) · 14 fl oz bottle"),
    ("milk+soy soymilk soy+beverage almond+beverage almond+milk oat+milk rice+milk",
     "½ gal (64 fl oz) carton · 1 qt (32 fl oz) shelf-stable"),
    ("milk+dry milk+powder", "9.6 oz box (makes 3 qt) · 25.6 oz box"),
    ("milk+fluid milk+whole milk+reduced milk+lowfat milk+nonfat milk+skim milk+fat-free",
     "1 gal (128 fl oz) · ½ gal (64 fl oz) · 1 qt (32 fl oz)"),
    ("butter+whipped", "8 oz tub"),
    ("butter+salted butter+without butter+unsalted butter+light", "1 lb (4 sticks) · 8 oz (2 sticks)"),
    ("margarine spread+vegetable+oil", "15 oz tub · 1 lb (4 sticks)"),
    ("egg+substitute egg+white+liquid", "16 oz carton · 32 oz carton"),
    ("egg+whole egg+white egg+yolk egg+raw egg+hard-boiled egg+fried egg+scrambled egg+poached",
     "1 dozen · 18 count · 2½ dozen"),
    ("ice+cream frozen+yogurt sherbet", "1.5 qt (48 fl oz) carton · 1 pt"),
    ("pudding+ready-to-eat", "4-pack of 3.25 oz cups"),
    ("pudding", "3.4 oz box (instant)"),
    # Fats, oils, dressings
    ("mayonnaise mayo", "30 fl oz jar · 15 fl oz jar"),
    ("salad+dressing dressing", "16 fl oz bottle"),
    ("oil+olive", "16.9 fl oz (500 ml) bottle · 25.5 fl oz (750 ml) bottle"),
    ("oil+cooking oil+spray spray", "6 oz can (spray)"),
    ("oil+coconut", "14 fl oz jar"),
    ("oil+sesame", "5 fl oz bottle"),
    ("oil+canola oil+vegetable oil+corn oil+soybean oil+sunflower oil+safflower oil+peanut",
     "48 fl oz bottle · 1 gal jug"),
    ("shortening lard", "16 oz can · 48 oz can"),
    # Breads, grains, pasta, cereal, baking
    ("bread+pita pita", "6 count (12 oz)"),
    ("tortilla", "10 count (~17 oz) · 8 count"),
    ("bagel", "6 count (~20 oz)"),
    ("english+muffin muffin+english", "6 count (12 oz)"),
    ("roll+hamburger roll+hotdog bun", "8 count (~12-16 oz)"),
    ("roll+dinner roll+sweet roll+cinnamon roll+wheat roll+white roll+french roll+hard roll+kaiser", "12 count bag (~12-16 oz)"),
    ("bread+crumb crumb", "15 oz canister"),
    ("bread", "20 oz loaf · 24 oz loaf"),
    ("rice+white rice+brown rice+wild rice+raw rice", "2 lb bag · 5 lb bag · 32 lb bag"),
    ("quinoa", "12 oz bag · 2 lb bag"),
    ("couscous", "10 oz box"),
    # Before pasta: "Squash, winter, spaghetti" is a vegetable, and noodle soup is a can.
    ("squash+winter squash+spaghetti squash+butternut squash+acorn squash+hubbard", "sold each (~2-3 lb)"),
    ("soup+restaurant soup+restaurant-prepared", ""),  # not sold packaged
    ("soup", "18.6 oz can · 15 oz can"),
    ("pasta spaghetti macaroni noodle", "16 oz box · 12 oz bag (egg noodles)"),
    ("oat+rolled oatmeal oat+quick oat", "18 oz canister · 42 oz canister · 1.5 oz packets ×10"),
    ("cereal ready-to-eat granola", "12-18 oz box · 12 oz bag (granola)"),
    ("flour", "5 lb bag · 2 lb bag"),
    ("cornmeal corn+grits grits", "2 lb bag · 24 oz canister"),
    ("cornstarch corn+starch", "16 oz box"),
    ("baking+soda leavening+soda", "1 lb box"),
    ("baking+powder leavening+powder", "8.1 oz can"),
    ("yeast", "3-pack of 0.25 oz packets · 4 oz jar"),
    ("cocoa", "8 oz canister"),
    ("chocolate+chip baking+chocolate", "12 oz bag · 4 oz bar"),
    ("sugar+brown", "2 lb bag"),
    ("sugar+powdered sugar+confectioner", "2 lb bag"),
    ("sugar+granulated", "4 lb bag · 10 lb bag"),
    ("honey", "12 oz bottle · 24 oz bottle"),
    ("syrup+maple", "12.5 fl oz bottle · 32 fl oz jug"),
    ("syrup+pancake syrup+table syrup", "24 fl oz bottle"),
    ("jam jelly preserve marmalade", "18 oz jar · 12 oz jar"),
    ("hummus", "10 oz tub · 17 oz tub"),
    ("tofu", "14 oz block"),
    ("tempeh", "8 oz pack"),
    # Snacks and sweets
    ("chocolate", "1.5 oz bar · 10 oz bag"),
    ("raisin", "12 oz canister · 6 × 1 oz boxes"),
    ("dried+fruit fruit+dried date dates+medjool prune apricot+dried cranberr+dried",
     "6 oz bag · 12 oz bag"),
    # Nuts and seeds
    ("almond cashew pecan walnut pistachio peanut+roasted peanut+dry mixed+nut nut+mixed nut",
     "8 oz bag · 16 oz bag · 1.5 lb canister"),
    ("seed+chia seed+flax flaxseed seed+sunflower seed+pumpkin pumpkin+seed sunflower+seed",
     "12 oz bag · 16 oz bag"),
    # Frozen
    ("vegetable+frozen frozen+vegetable mixed+vegetable bean+frozen pea+frozen corn+frozen "
     "spinach+frozen broccoli+frozen cauliflower+frozen carrot+frozen okra+frozen", "12 oz steam bag · 16 oz bag"),
    ("frozen+fruit fruit+frozen strawberr+frozen blueberr+frozen frozen+unsweetened", "16 oz bag · 48 oz bag"),
    ("pizza+frozen pizza", "~20-30 oz frozen pizza"),
    ("waffle+frozen waffle", "10 count (12.3 oz)"),
    # Meat, poultry, seafood (sold by weight)
    ("bacon", "12 oz pack · 16 oz pack"),
    ("frankfurter hot+dog", "8 count (12-16 oz)"),
    ("sausage+smoked sausage+polish kielbasa bratwurst", "13-14 oz rope · 5 count (19 oz)"),
    ("sausage", "16 oz roll · 12 oz pack of links"),
    ("ham+sliced luncheon bologna salami turkey+sliced deli pepperoni",
     "9 oz pack · 16 oz pack · 6 oz pack (pepperoni)"),
    ("ham", "½ ham (~7-9 lb) · 16 oz steak"),
    ("beef+ground ground+beef turkey+ground ground+turkey pork+ground chicken+ground",
     "1 lb pack · 2 lb pack · 3 lb pack"),
    ("chicken+breast broiler+breast", "~1.5-3 lb pack · 3 lb frozen bag"),
    ("chicken+thigh broiler+thigh", "~1.5-2.5 lb pack"),
    ("chicken+drumstick broiler+drumstick chicken+wing broiler+wing", "~2-3 lb pack"),
    ("chicken+whole broiler+whole chicken+roasting", "~4-5 lb whole bird"),
    ("turkey+whole turkey+whole+bird", "~12-16 lb whole bird"),
    ("chicken broiler turkey duck", "~1-3 lb pack (sold by weight)"),
    ("shrimp", "12 oz bag · 2 lb frozen bag"),
    ("salmon tilapia cod pollock catfish haddock trout halibut fish",
     "~1 lb fresh fillets · 2 lb frozen bag"),
    ("crab lobster scallop clam mussel oyster", "sold by weight (~1 lb)"),
    ("beef pork lamb veal", "~1-2 lb pack (sold by weight)"),
    # Produce
    ("banana", "sold by the bunch (~3 per lb)"),
    ("apple+raw apple", "3 lb bag · sold each (~½ lb)"),
    ("orange+raw orange", "4 lb bag · sold each"),
    ("lemon lime", "sold each · 2 lb bag"),
    ("grapefruit", "sold each · 5 lb bag"),
    ("grape+raw grape", "~2 lb bag"),
    ("strawberr", "1 lb clamshell · 2 lb clamshell"),
    ("blueberr raspberr blackberr", "6 oz clamshell · 1 pt (~11 oz) · 18 oz"),
    ("avocado", "sold each · 4-count bag"),
    ("pineapple+raw", "1 whole (~3-4 lb)"),
    ("melon watermelon cantaloupe honeydew", "1 whole (cantaloupe ~3 lb, watermelon ~15-20 lb)"),
    ("french+fried potato+frozen hash+brown", "28-32 oz frozen bag"),
    ("potato+sweet sweet+potato yam", "sold by weight (~½ lb each) · 3 lb bag"),
    ("potato", "5 lb bag · 10 lb bag"),
    ("onion+green scallion", "1 bunch (~6 stalks)"),
    ("onion", "3 lb bag · sold each (~½ lb)"),
    ("garlic", "1 head · 3-pack of heads · 4.5 oz jar (minced)"),
    ("carrot+baby", "1 lb bag · 2 lb bag"),
    ("carrot", "1 lb bag · 2 lb bag · 2 lb bunch"),
    ("celery", "1 bunch (~1.5 lb)"),
    ("lettuce romaine", "1 head · 3-pack hearts (~22 oz)"),
    ("spinach+raw spinach arugula kale+raw mixed+green", "5 oz clamshell · 10 oz bag · 16 oz tub"),
    ("kale collard chard", "1 bunch (~½ lb)"),
    ("broccoli cauliflower", "1 head/crown (~1-1.5 lb) · 12 oz bag of florets"),
    ("mushroom", "8 oz pack · 16 oz pack"),
    ("tomato+cherry tomato+grape", "10 oz pint · 1 pt"),
    ("tomato", "sold by weight (~6 oz each)"),
    ("pepper+sweet pepper+bell", "sold each (~6 oz) · 3-pack"),
    ("pepper+jalapeno jalapeno pepper+hot", "sold by weight (a few per ¼ lb)"),
    ("cucumber zucchini squash", "sold each (~½ lb)"),
    ("cabbage", "1 head (~2 lb) · 14 oz bag of coleslaw mix"),
    ("asparagus", "1 bunch (~1 lb)"),
    ("bean+snap bean+green", "12 oz bag · 1 lb loose"),
    ("corn+sweet", "sold by the ear · 4-pack"),
    ("ginger", "sold by weight (~3 oz knob)"),
    ("cilantro parsley dill basil mint herb", "1 bunch · 0.75 oz clamshell"),
    # Pantry staples, drinks
    ("bean lentil pea+split chickpea garbanzo pea+mature", "1 lb bag (dry) · 2 lb bag"),
    ("salt+table", "26 oz canister"),
    ("vinegar", "16 fl oz bottle · 32 fl oz bottle"),
    ("soy+sauce sauce+soy", "10 fl oz bottle · 15 fl oz bottle"),
    ("sauce+barbecue barbecue+sauce", "18 oz bottle"),
    ("sauce+hot hot+sauce", "5 fl oz bottle · 12 fl oz bottle"),
    ("spice pepper+black cinnamon cumin paprika oregano thyme chili+powder curry",
     "~1-2.5 oz jar · 4-8 oz jar (warehouse)"),
    ("coffee+brewed coffee+ground coffee+roasted coffee", "12 oz bag · 30 oz canister"),
    ("coffee+instant", "8 oz jar"),
    ("tea", "20-count box of tea bags · 1 gal jug (ready-to-drink)"),
    ("soda carbonated cola", "12 fl oz can (12-pack) · 2 L bottle · 20 fl oz bottle"),
    ("water+bottled water+tap water+municipal", "16.9 fl oz bottle (24-pack) · 1 gal jug"),
    ("beer", "12 fl oz can/bottle (6- or 12-pack)"),
    ("wine", "750 ml bottle"),
    ("liquor whiskey vodka rum gin distilled", "750 ml bottle · 1.75 L"),
    ("applesauce", "24 oz jar · 6-pack of 4 oz cups"),
]

_WORD = re.compile(r"[a-z][a-z\-]*")


def _words(name: str) -> set[str]:
    out = set()
    for w in _WORD.findall(name.lower()):
        out.add(w)
        if len(w) > 3 and w.endswith("s"):
            out.add(w[:-1])
    return out


def _hit(part: str, words: set[str]) -> bool:
    # 'strawberr' etc. end without a full word: treat any word starting with it as a match.
    return part in words or any(w.startswith(part) for w in words if len(part) >= 6)


def _compiled():
    return [([alt.split("+") for alt in keys.split()], sizes) for keys, sizes in RULES]


_RULES = _compiled()


def typical(name: str) -> str:
    """Typical package sizes for a food name, or '' when nothing fits."""
    words = _words(name)
    for alts, sizes in _RULES:
        if any(all(_hit(p, words) for p in alt) for alt in alts):
            return sizes
    return ""
