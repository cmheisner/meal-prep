"""Local FLUX.1-schnell image generator (NF4, fits 8 GB). Run with tools/imagegen/.venv.

  python gen.py                 # everything not yet made (resumes where it stopped)
  python gen.py --limit 20      # at most 20 new pictures (a batch)
  python gen.py --redo-marked   # remake the pictures marked "redo" in the review page (new seed)
  python gen.py --only cover-2 item-turkey --redo   # remake specific pictures
  python gen.py --remote USER@HOST   # make them on a shared GPU box instead (its imagegen-mcp, model schnell)
--remote talks to `imagegen-mcp` over ssh (key: --key, default ~/.ssh/imagegen_key; USER@HOST can also come from
the IMAGEGEN_HOST environment variable). It always asks for model "schnell" (Apache 2.0) and stops if the box
answers with any other model. Text-to-image only: never touch shipped pictures with the box's edit_image.
Outputs go to data/aigen/ (git-ignored): img/<id>.jpg, manifest.json. data/aigen/overrides.json
({id: prompt}) replaces a prompt. Needs data/aigen/ingredients_raw.json (TheMealDB's name list, fetched once).
MEALPREP_DATA_DIR points it (database and aigen/) at another data folder, for tests.
"""
import argparse, io, json, os, re, sqlite3, subprocess, time, urllib.parse, zlib
from contextlib import closing
from pathlib import Path

from jsonfile import jload, locked, write_json

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("MEALPREP_DATA_DIR") or ROOT / "data")
OUT = DATA / "aigen"
IMG = OUT / "img"
MANIFEST = OUT / "manifest.json"
DECISIONS = OUT / "decisions.json"
OVERRIDES = OUT / "overrides.json"
MODEL = "unsloth/FLUX.1-schnell"  # ungated mirror of black-forest-labs/FLUX.1-schnell (Apache 2.0)

STAPLES = re.compile(r"\b(salt|pepper|water|oil|sugar|flour|butter|spray|seasoning|broth|stock|vinegar|cornstarch|baking|vanilla|optional)\b", re.I)
COVER_STYLE = ("{dish}, made at home, served on a plate on a plain wooden table, natural window light, "
               "slightly overhead angle, shallow depth of field, realistic amateur food photo, true-to-life colors")
ITEM_STYLE = ("{what}, centered, on a plain light grey background, soft even daylight, "
              "realistic product photo, true-to-life colors, no text, no writing, no logo, no props")

FIX = {"Gruy\ufffdre": "Gruyère", "Pre-fried Teque\ufffdos": "Pre-fried Tequeños", "Sirop De Li\ufffdge": "Sirop de Liège",
       "Smoky A\ufffdoli": "Smoky Aioli", "jam\ufffdn ib\ufffdrico": "jamón ibérico", "v\ufffdsterbottensost cheese": "Västerbottensost cheese"}
SKIP = {"Water", "Boiling Water", "Cold Water", "Warm Water", "Hail", "Ice Cubes"}
SPECIFIC = {  # names that FLUX draws as the wrong thing (a live turkey...) -> what to show
    "Turkey": "a few slices of roast turkey breast", "Turkey Ham": "a few slices of turkey ham",
    "Turkey Mince": "a heap of raw minced turkey meat", "Turkey Neck": "a raw turkey neck piece, skinned",
    "Smoked Turkey Neck": "a smoked turkey neck piece", "Chicken": "a raw whole chicken, plucked, as sold in a shop",
    "Duck": "a raw whole duck, plucked, as sold in a butcher shop", "Duck Legs": "two raw duck legs",
    "Lamb": "a raw lamb shoulder cut", "Goat Meat": "a pile of raw cubed goat meat", "Pork": "a raw pork loin cut",
    "Beef": "a raw beef steak cut", "Veal": "a raw veal cutlet", "Doner Meat": "sliced doner kebab meat",
    "Shredded Meat": "a heap of shredded cooked meat", "Egg": "a single brown egg", "Eggs": "three brown eggs",
    "Cheese": "a block of yellow cheese with a slice cut off", "Fries": "a heap of french fries",
    "Toast": "two slices of toast", "Rice": "a small heap of uncooked white rice", "Oil": "a bottle of cooking oil",
    "Salt": "a small heap of table salt", "Pepper": "a small heap of ground black pepper",
    "Seeds": "a small heap of mixed seeds", "Raw Vegetables": "a few mixed raw vegetables",
    "Vegetables": "a few mixed vegetables", "Seasoning": "a small heap of seasoning mix", "Water": "a clear glass of water", "Boiling Water": "a clear glass of water",
    "Cold Water": "a clear glass of water", "Warm Water": "a clear glass of water", "Ice Cubes": "a small heap of ice cubes", "Hail": "a small heap of ice cubes",
}

SPECIFIC.update({  # names the rules below would word badly
    # liquids and thick things that aren't a bottle
    "Condensed Milk": "a small plain white bowl of thick pale sweetened condensed milk, a spoon dripping it",
    "Sweetened Condensed Milk": "a small plain white bowl of thick pale sweetened condensed milk",
    "Brandy": "a plain glass bottle of amber brandy beside a small brandy glass, no label",
    "Vinegar": "a plain clear glass bottle of pale clear vinegar, no label",
    "Cider Vinegar": "a plain clear glass bottle of golden amber cider vinegar, no label",
    "Apple Cider Vinegar": "a plain clear glass bottle of cloudy amber vinegar with a fresh apple beside it, no label",
    "Caramel": "a few soft square caramel candies", "Ice Cream": "two scoops of vanilla ice cream in a small plain white bowl",
    "Soured cream and chive dip": "a small plain white bowl of sour cream dip with chopped chives",
    "Tomato Puree": "a small plain white bowl of thick red tomato puree",
    "Cream Cheese": "a small plain white bowl of cream cheese", "Cottage Cheese": "a small plain white bowl of cottage cheese",
    "Liquid Cheese": "a small plain white bowl of smooth yellow cheese sauce",
    "Hummus": "a small plain white bowl of hummus", "Mayonnaise": "a small plain white bowl of mayonnaise",
    "Creme Fraiche": "a small plain white bowl of creme fraiche", "Fromage Frais": "a small plain white bowl of fromage frais",
    "Mascarpone": "a small plain white bowl of mascarpone", "Ricotta": "a small plain white bowl of ricotta",
    "Sweet Quark": "a small plain white bowl of quark", "Malai": "a small plain white bowl of thick clotted cream",
    "Hotsauce": "a small plain white bowl of red hot sauce", "Mincemeat": "a small plain white bowl of fruit mincemeat for pies",
    "Creamed Corn": "a small plain white bowl of creamed corn", "Refried Beans": "a small plain white bowl of refried beans",
    "Baked Beans": "a small plain white bowl of baked beans in tomato sauce",
    "Can of chickpeas": "an opened plain metal can of chickpeas, no label",
    "Canned Beans": "an opened plain metal can of beans, no label",
    "Canned Tomatoes": "an opened plain metal can of peeled tomatoes, no label",
    "Tinned Tomatos": "an opened plain metal can of peeled tomatoes, no label",
    "Butter": "a block of butter on a small plate", "Unsalted Butter": "a block of butter on a small plate",
    "Salted Butter": "a block of butter with a little coarse salt", "Vegan Butter": "a block of vegan margarine on a small plate",
    "Chilled Butter": "a few cold cubes of butter", "Melted Butter": "a small plain white bowl of melted butter",
    "Peanut Butter": "a small plain white bowl of peanut butter", "Palm Butter": "a small plain white bowl of red palm fruit paste",
    "Ghee": "a small glass jar of golden ghee, no label", "Lard": "a block of white lard", "Shortening": "a block of white vegetable shortening",
    "Vegetable Shortening": "a block of white vegetable shortening", "Suet": "a small heap of shredded suet",
    "Goose Fat": "a small glass jar of white goose fat, no label", "Duck Fat": "a small glass jar of white duck fat, no label",
    "Lamb Fat": "a few pieces of raw lamb fat",
    # meat, fish and seafood
    "Beef Brisket": "a raw whole beef brisket, one large flat cut of red meat with a layer of fat",
    "Chuck Roast": "a raw beef chuck roast, one thick marbled cut of red meat",
    "Chicken Legs": "three raw chicken legs with skin", "Chicken Thighs": "a few raw chicken thighs with skin",
    "Chicken Wings": "a few raw chicken wings", "Chicken drumsticks": "a few raw chicken drumsticks",
    "Chicken Breast": "a raw boneless chicken breast", "Chicken Breasts": "two raw boneless chicken breasts",
    "Chicken Liver": "a few raw chicken livers", "Ground Chicken": "a small heap of raw minced chicken",
    "Ground Beef": "a small heap of raw minced beef", "Minced Beef": "a small heap of raw minced beef",
    "Lean Minced Beef": "a small heap of raw lean minced beef", "Lean Minced Steak": "a small heap of raw lean minced steak",
    "Ground Pork": "a small heap of raw minced pork", "Minced Pork": "a small heap of raw minced pork",
    "Lamb Mince": "a small heap of raw minced lamb", "Beef Cutlet": "a raw beef cutlet", "Beef Fillet": "a raw beef fillet",
    "Beef Flank Steak": "a raw beef flank steak", "Flank Steak": "a raw beef flank steak", "Fillet Of Steak": "a raw fillet steak",
    "Sirloin steak": "a raw sirloin steak", "Sirloin Steak tips": "a few raw cubes of sirloin steak",
    "Skirty Steak": "a raw beef skirt steak", "Beef Shin": "raw slices of beef shin with the bone",
    "Beef Shoulder": "a raw beef shoulder cut", "Beef Tenderloin": "a raw beef tenderloin", "Feather blade beef": "a raw beef feather blade cut",
    "Mixed Beef Cuts": "a few different raw cuts of beef", "Beef Kidney": "a raw beef kidney", "Lamb Kidney": "a few raw lamb kidneys",
    "Hind Shank": "a raw beef hind shank cut with the bone", "Oxtail": "a few raw pieces of oxtail",
    "Lamb Leg": "a raw leg of lamb", "Lamb Loin Chops": "a few raw lamb loin chops", "Lamb Shanks": "two raw lamb shanks",
    "Lamb Shoulder": "a raw lamb shoulder cut", "Pork Back Ribs": "a raw rack of pork back ribs",
    "Pork Cheeks": "a few raw pork cheeks", "Pork Chops": "two raw pork chops", "Pork Shoulder": "a raw pork shoulder cut",
    "Pork Shoulder Steaks": "two raw pork shoulder steaks", "Pork Tenderloin": "a raw pork tenderloin",
    "Pork belly slices": "a few raw slices of pork belly", "Pork knuckle": "a raw pork knuckle",
    "Pigs Trotters": "two raw pork trotters, as sold at a butcher", "Frogs Legs": "a few raw frog legs, as sold at a fishmonger",
    "Tripe": "a few pieces of raw honeycomb tripe", "Corned Beef": "a few slices of corned beef",
    "Bacon": "a few raw slices of bacon", "Streaky Bacon": "a few raw slices of streaky bacon", "Bacon lardon": "a small heap of raw bacon lardons",
    "Ham": "a few slices of cooked ham", "Deli Ham": "a few slices of deli ham", "Smoked Ham": "a few slices of smoked ham",
    "Parma Ham": "a few thin slices of parma ham", "Serrano Ham": "a few thin slices of serrano ham",
    "Prosciutto": "a few thin slices of prosciutto", "jam\u00f3n ib\u00e9rico": "a few thin slices of iberian cured ham",
    "Chorizo": "a chorizo sausage with a few slices cut off", "Kielbasa": "a ring of kielbasa sausage",
    "Morcilla": "a blood sausage with a few slices cut off", "Black Pudding": "a few slices of black pudding",
    "Polish Kabanos": "a few thin kabanos sausages", "Polish Sausage": "a Polish smoked sausage", "Sour Pork Sausage": "a few sour fermented pork sausages",
    "Fish fillet": "a raw white fish fillet", "White Fish": "a raw white fish fillet", "White Fish Fillets": "two raw white fish fillets",
    "Sea Bass Fillets": "two raw sea bass fillets", "Cod": "a raw cod fillet", "Haddock": "a raw haddock fillet", "Hake": "a raw hake fillet",
    "Monkfish": "a raw monkfish tail", "Tuna": "a raw tuna steak", "Salmon": "a raw salmon fillet", "Smoked Haddock": "a smoked haddock fillet",
    "Smoked Salmon": "a few slices of smoked salmon", "Hot Smoked Flaked Salmon": "a small heap of flaked hot smoked salmon",
    "Salt Cod": "a piece of dried salted cod", "Codfish Bulljaw": "a piece of dried salted codfish",
    "Anchovy Fillet": "a few cured anchovy fillets from a tin", "Sardines": "a few whole raw sardines", "Pilchards": "a few pilchards from a tin",
    "Crab Meay": "a small heap of white crab meat", "Baby Squid": "a few raw baby squid", "Squid": "a raw whole squid",
    "Conchs": "a few conch shells with their meat", "Dried Shrimp": "a small heap of small dried shrimp",
    "Lamb Stock": "a small plain white bowl of lamb stock",
    # vegetables and fruit that come as heads, stalks, bunches or pieces
    "Cabbage": "a whole head of green cabbage", "Red Cabbage": "a whole head of red cabbage", "White Cabbage": "a whole head of white cabbage",
    "Savoy Cabbage": "a whole head of savoy cabbage with crinkled leaves", "Chinese Cabbage": "a whole head of Chinese napa cabbage",
    "Napa Cabbage": "a whole head of napa cabbage", "Hispi (sweetheart) Cabbage": "a whole pointed sweetheart cabbage",
    "Cabbage Leaves": "a few cabbage leaves", "Chinese Leaf": "a whole head of Chinese leaf cabbage",
    "Chinese Broccoli": "a small bunch of Chinese broccoli (gai lan), thick green stems with flat leaves",
    "Broccoli": "a head of broccoli", "Purple Sprouting Broccoli": "a few stems of purple sprouting broccoli",
    "Celery": "a few stalks of fresh celery with leaves", "Rhubarb": "a few stalks of rhubarb",
    "Lemongrass": "a few stalks of lemongrass", "Asparagus": "a small bunch of green asparagus spears",
    "White Asparagus": "a small bunch of white asparagus spears", "Cucumber": "a whole cucumber with a few slices cut off",
    "Persian Cucumber": "two small persian cucumbers", "Spinach": "a small heap of fresh spinach leaves",
    "Kale": "a small bunch of curly kale", "Lettuce": "a whole head of lettuce", "Iceberg Lettuce": "a whole head of iceberg lettuce",
    "Little Gem Lettuce": "two little gem lettuces", "Rocket": "a small heap of fresh rocket (arugula) leaves",
    "Callaloo": "a bunch of fresh callaloo leaves", "Mulukhiyah": "a bunch of fresh jute mallow leaves",
    "Morning Glory": "a bunch of water spinach", "Baby Pak Koi": "a few baby pak choi", "Bok Choi": "two heads of bok choy",
    "Pak Choi": "two heads of pak choi", "Sauerkraut": "a small plain white bowl of sauerkraut",
    "White Sauerkraut": "a small plain white bowl of sauerkraut", "Stir-fry Vegetables": "a small heap of chopped stir-fry vegetables",
    "Roasted Vegetables": "a small heap of roasted vegetables", "Ginger": "a piece of fresh ginger root", "Galangal": "a piece of fresh galangal root",
    "Turmeric": "a few fresh turmeric roots", "Horseradish": "a fresh horseradish root", "Garlic": "a whole head of garlic",
    "Garlic Bulb": "a whole head of garlic", "Garlic Clove": "a few garlic cloves", "Minced Garlic": "a small plain white bowl of minced garlic",
    "Chopped Onion": "a small heap of chopped onion", "Chopped Chive": "a small heap of chopped chives",
    "Chopped Parsley": "a small heap of chopped parsley", "Freshly Chopped Parsley": "a small heap of chopped parsley",
    "Chopped Tomatoes": "a small heap of chopped tomatoes", "Diced Tomatoes": "a small heap of diced tomatoes",
    "Sun-Dried Tomatoes": "a small heap of sun-dried tomatoes", "Fried Ripe Bananas": "a few slices of fried ripe banana",
    "Pineapple Chunks": "a small heap of pineapple chunks", "Water Chestnut": "a few peeled water chestnuts",
    "Bamboo Shoot": "a few sliced bamboo shoots", "Palm Hearts": "a few hearts of palm",
    "Roasted pepper": "a few strips of roasted red pepper", "Sweetcorn": "a small heap of sweetcorn kernels",
    "Corn On The Cob": "a fresh ear of corn on the cob", "Frozen Seafood mix": "a small heap of mixed frozen seafood",
    "Fruit Mix": "a small heap of mixed dried fruit", "Dried Fruit": "a small heap of mixed dried fruit",
    "Candied Peel": "a small heap of chopped candied citrus peel", "Mixed Peel": "a small heap of chopped candied citrus peel",
    "Lemon Zest": "a small heap of grated lemon zest beside a lemon", "Orange Zest": "a small heap of grated orange zest beside an orange",
    "Cacao": "a split cocoa pod beside a small heap of cacao beans",
    # spices, herbs and other loose things
    "Black Pepper": "a small heap of whole black peppercorns beside a little ground black pepper",
    "Cloves": "a small heap of whole dried cloves (the spice)", "Cardamom": "a small heap of green cardamom pods",
    "Black Cardamom Pods": "a small heap of black cardamom pods", "Green Cardamom Pods": "a small heap of green cardamom pods",
    "Cinnamon": "a few cinnamon sticks", "Cinnamon Stick": "a few cinnamon sticks", "Nutmeg": "a few whole nutmegs",
    "Allspice": "a small heap of allspice berries", "Star Anise": "a few whole star anise", "Saffron": "a small pinch of saffron threads",
    "Sumac": "a small plain white bowl of ground sumac", "Paprika": "a small plain white bowl of paprika powder",
    "Smoked Paprika": "a small plain white bowl of smoked paprika powder", "Hot smoked paprika": "a small plain white bowl of smoked paprika powder",
    "sweet smoked paprika": "a small plain white bowl of smoked paprika powder", "Smoky Paprika": "a small plain white bowl of smoked paprika powder",
    "Fenugreek": "a small heap of fenugreek seeds", "Fennel": "a fresh fennel bulb with fronds", "Fennel Bulb": "a fresh fennel bulb with fronds",
    "Cumin": "a small heap of cumin seeds", "Coriander": "a small bunch of fresh coriander leaves",
    "Panch Poran": "a small heap of mixed whole spice seeds", "Pul Biber": "a small heap of red pepper flakes",
    "Cajun": "a small heap of red Cajun spice mix", "Jerk": "a small heap of jerk spice mix", "Sazon": "a small heap of orange seasoning powder",
    "Sazon Goya With Azafran": "a small heap of orange seasoning powder", "Ras el hanout": "a small heap of ras el hanout spice mix",
    "Mixed Spice": "a small heap of ground mixed spice", "Mixture Powder": "a small plain white bowl of spice powder",
    "Bouquet Garni": "a small tied bundle of fresh herbs", "Kampot Pepper": "a small heap of black peppercorns",
    "Bouillon Cubes": "a few stock cubes", "Beef Stock Cubes": "a few beef stock cubes", "Chicken Stock Cube": "a few chicken stock cubes",
    "Vegetable Stock Cube": "a few vegetable stock cubes", "Gelatine Leafs": "a few thin sheets of leaf gelatine",
    "Tamarind Ball": "a ball of pressed tamarind", "Papelon": "a cone of unrefined brown cane sugar", "Scotch Bonnet": "a few scotch bonnet peppers",
    "Jalapeno": "a few green jalapeno peppers", "Wood Ear Mushrooms": "a few wood ear mushrooms",
    # grains, pasta, bread and baked things
    "Couscous": "a small heap of dry couscous", "Quinoa": "a small heap of uncooked quinoa", "Freekeh": "a small heap of dry freekeh grain",
    "Buckwheat": "a small heap of buckwheat groats", "Bulgur Wheat": "a small heap of bulgur wheat", "Whole Wheat": "a small heap of whole wheat grains",
    "Mixed Grain": "a small heap of mixed grains", "Rye": "a small heap of rye grains", "Rye Grain": "a small heap of rye grains",
    "Tapioca": "a small heap of tapioca pearls", "Grape Nut Cereal": "a small plain white bowl of crunchy nugget cereal",
    "Rice Krispies": "a small plain white bowl of puffed rice cereal", "Oatmeal": "a small plain white bowl of oatmeal",
    "Farine": "a small heap of coarse toasted cassava meal", "White Masarepa": "a small plain white bowl of white precooked corn flour",
    "Yellow Masarepa": "a small plain white bowl of yellow precooked corn flour",
    "Bread": "a loaf of bread with a slice cut off", "White bread": "a few slices of white bread", "Stale bread": "a few slices of dry stale bread",
    "Crusty Bread": "a crusty bread loaf", "Cuban Bread": "a loaf of Cuban bread", "Rye Bread": "a loaf of rye bread with a slice cut off",
    "Wholegrain Bread": "a loaf of wholegrain bread with a slice cut off", "Naan Bread": "two naan breads",
    "Pita Bread": "two pita breads", "Casabe": "a few round cassava flatbreads", "Puff Pastry": "a sheet of raw puff pastry",
    "Shortcrust Pastry": "a sheet of raw shortcrust pastry", "Ready rolled shortcrust pastry": "a rolled sheet of raw shortcrust pastry",
    "Filo Pastry": "a few thin sheets of filo pastry", "Phyllo Dough": "a few thin sheets of phyllo dough",
    "Lasagne Sheets": "a few dry lasagne sheets", "Rice Paper Sheets": "a few round sheets of rice paper",
    "Egg Roll Wrappers": "a small stack of square egg roll wrappers", "Wonton Skin": "a small stack of square wonton wrappers",
    "Corn Tortillas": "a small stack of corn tortillas", "Tortillas": "a small stack of tortillas", "Flour Tortilla": "a flour tortilla",
    "Rice Flour Pancakes": "a small stack of thin rice flour pancakes", "Hard Taco Shells": "a few crisp taco shells",
    "Bread Rolls": "a few bread rolls", "Potatoe Buns": "a few potato buns", "Tempeh": "a block of tempeh with a slice cut off",
    "Tofu": "a block of fresh tofu", "Silken Tofu": "a block of soft silken tofu", "Marinated Tofu": "a few cubes of marinated tofu",
    "Paneer": "a block of paneer with a few cubes cut off", "Marzipan": "a block of marzipan",
    "Nougatine": "a few pieces of nutty nougat brittle", "Peanut Brittle": "a few pieces of peanut brittle",
    "Turkish Delight": "a few cubes of Turkish delight", "Dutch Stroop": "a small plain white bowl of dark syrup",
    "Toffee Popcorn": "a small heap of toffee popcorn", "Pretzels": "a few pretzels", "Mars Bar": "a chocolate caramel candy bar, no wrapper",
    "Dark Chocolate": "a few squares of dark chocolate", "Milk Chocolate": "a few squares of milk chocolate",
    "Plain Chocolate": "a few squares of dark chocolate", "White Chocolate": "a few squares of white chocolate",
    "Christmas Pudding": "a round dark steamed fruit pudding", "Knafeh": "a square of knafeh pastry",
    "Cheese Curds": "a small heap of fresh cheese curds", "Mozzarella": "a ball of fresh mozzarella",
    "Mozzarella Balls": "a few small mozzarella balls", "Feta": "a block of feta cheese", "Cubed Feta Cheese": "a small heap of cubed feta cheese",
    "Cheese Slices": "a few cheese slices", "Shredded Mexican Cheese": "a small heap of shredded cheese",
    "Shredded Monterey Jack Cheese": "a small heap of shredded white cheese", "Parmesan": "a wedge of parmesan cheese",
    "Parmesan Cheese": "a wedge of parmesan cheese", "Parmigiano-reggiano": "a wedge of parmigiano reggiano cheese",
    "Brie": "a wedge of brie", "Pecorino": "a wedge of pecorino cheese", "manchego": "a wedge of manchego cheese",
    "Sirop de Li\u00e8ge": "a small glass jar of thick dark fruit syrup, no label", "Egg Wash": "a small plain white bowl of beaten egg with a pastry brush",
    "Egg White": "a small glass bowl of raw egg white", "Egg Yolks": "a few raw egg yolks in a small plain white bowl",
    "Flax Eggs": "a small plain white bowl of ground flaxseed soaked in water",
    "Free-range Egg, Beaten": "a small plain white bowl of beaten egg", "Free-range Eggs, Beaten": "a small plain white bowl of beaten eggs",
    "Egg Rolls": "a few fried egg rolls", "Falafel": "a few falafel balls", "Pre-fried Teque\u00f1os": "a few golden cheese-filled dough sticks",
    "Corn Arepa Filled With Mozarella Cheese": "a corn arepa split open and filled with melted cheese",
    "Sushi Rice": "a small heap of uncooked short-grain rice", "Dessert Rice": "a small heap of uncooked short-grain rice",
    "Cayenne Pepper": "a small plain white bowl of red cayenne pepper powder", "Sichuan Pepper": "a small heap of red sichuan peppercorns",
    "Cranberry": "a small heap of fresh cranberries", "Cherry": "a few fresh red cherries", "Glace Cherry": "a few glossy candied cherries",
    "Cooked Chestnut": "a few peeled cooked chestnuts", "Roasted Peanut": "a small heap of roasted peanuts", "Radish": "a few fresh radishes",
    "Longan": "a few longan fruits", "Ackee": "a few opened ackee fruits", "Khus Khus": "a small heap of white poppy seeds",
    "Petit Pois": "a small heap of small green peas", "Pickled Garlics": "a small plain white bowl of pickled garlic cloves",
    "Egg Plants": "two aubergines", "Challots": "a few shallots", "Hazlenuts": "a small heap of hazelnuts",
    "Vegetable Millk": "a plain clear glass bottle of plant-based milk, no label", "Avacado Hass Pulp": "a small plain white bowl of mashed avocado",
    "Desiccated Coconut": "a small heap of desiccated coconut", "Shredded Coconut": "a small heap of shredded coconut",
    "Dried White Corn": "a small heap of dried white corn kernels", "Chinese Long Beans": "a small bundle of very long green beans",
    "Vanilla": "two vanilla bean pods", "vanilla pod": "a vanilla bean pod",
    "Cafe La Llave": "a small heap of finely ground dark coffee", "Salsa Lizano": "a small plain white bowl of thin brown table sauce",
    "Speculaas Spice Mix": "a small heap of brown baking spice mix", "White Bread Mix": "a small plain white bowl of bread flour mix",
    "Dulce de leche": "a small plain white bowl of thick dulce de leche", "Queso Fresco": "a round of fresh white cheese with a slice cut off",
    "Gruy\u00e8re": "a wedge of gruyere cheese", "Mature Cheddar": "a wedge of aged cheddar cheese",
    "Herring": "a whole raw herring", "Mackerel": "a whole raw mackerel", "Trout": "a whole raw trout", "Rainbow Trout": "a whole raw rainbow trout",
    "Sea Bass": "a whole raw sea bass", "Red Snapper": "a whole raw red snapper", "Snapper Fish": "a whole raw snapper",
    "Smoky A\u00efoli": "a small plain white bowl of smoked paprika garlic mayonnaise", "Smoky Aioli": "a small plain white bowl of smoked paprika garlic mayonnaise",
    "barramundi": "a whole raw barramundi fish", "Lobster": "a whole cooked red lobster",
})
_SPECIFIC = {k.lower(): v for k, v in SPECIFIC.items()}


BOWL = re.compile(r"(powder|spice|flour|sugar|seasoning|paste|sauce|extract|essence|stock|stock concentrate|gravy|jam|jelly|honey|syrup|"
                  r"mustard|molasses|treacle|dip|salsa|relish|curry|masala|dressing|brine|puree|pulp|custard|cream|yogurt|yoghurt|"
                  r"salt|spices|colouring|crumbs|cocoa|starch|semolina|cornmeal|grits|oats|yeast|gelatin|gelatine|tahini|nutella|"
                  r"ketchup|passata|soda|tartar|harissa|doubanjiang|gochujang|sriracha|prahok|ghee)$", re.I)
LIQUID = re.compile(r"(oil|juice|milk|vinegar|wine|beer|rum|cider|brandy|sherry|sake|mirin|stout|water|cordial|marnier|millk|buttermilk)$", re.I)
BUNCH = re.compile(r"\b(basil|thyme|parsley|cilantro|mint|dill|rosemary|sage|oregano|marjoram|chives|tarragon|savoury)( leaves)?$", re.I)
PASTA = re.compile(r"\b(pasta|spaghetti|macaroni|linguine|fettuccine|tagliatelle|rigatoni|farfalle|fideo|vermicelli|noodles?|sevaiiya|penne rigate)$", re.I)
CHEESE = re.compile(r"\bcheese$", re.I)
HEAP = re.compile(r"(beans?|peas|lentils|dal|nuts|cashews|almonds|peanuts|walnuts|pistachios?|chips|seeds?|capers|peppercorns|olives|"
                  r"raisins|sultanas|currants|berries|cherries|cranberries|flakes|sprouts|granules|clams|mussels|oysters|prawns|shrimp|rice|"
                  r"marshmallows|dates|apricots|prunes|chillies|sorrel|mushrooms|candied peel)$", re.I)
FEW = re.compile(r"(s|leaves)$", re.I)  # any other plural
ONE_THING = {"asparagus", "hummus", "molasses", "couscous", "swiss", "grits"}  # end in s without being plural


def db():
    return sqlite3.connect(f"{(DATA / 'mealprep.db').resolve().as_uri()}?mode=ro", uri=True)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "x"


# Dishes whose first ingredients (often spices and sauces) say little about how they look: the plate, described.
# These are the covers marked "redo" in the review; the other covers keep the wording above.
DISH_STYLE = ("{dish}, made at home, on a plain wooden table, natural window light, slightly overhead angle, "
              "shallow depth of field, realistic amateur food photo, true-to-life colors")
DISHES = {
    "Meatball Recipe": "a plate of browned round meatballs in tomato sauce with chopped parsley",
    "Black Beans": "a bowl of soft cooked black beans in their dark broth with chopped cilantro",
    "Taco Salad with Ground Beef": "a big salad bowl of chopped lettuce, seasoned browned ground beef, diced tomatoes, shredded cheese and tortilla chips",
    "Fried Rice": "a plate of golden fried rice with scrambled egg, peas, diced carrots and sliced green onion",
    "Orange Chicken": "a plate of crispy bite-size chicken pieces in a glossy orange glaze with sesame seeds, beside white rice",
    "Kung Pao Chicken": "a plate of diced chicken stir-fried with whole peanuts, dried red chillies, bell pepper and green onion in a dark glossy sauce",
    "Egg Foo Young": "a plate of two or three round golden Chinese egg omelettes with bean sprouts, covered in brown gravy",
    "Beef Stew": "a deep bowl of thick beef stew with chunks of beef, potatoes and carrots in brown gravy",
    "Sloppy Joes": "a soft hamburger bun filled with saucy seasoned ground beef in red tomato sauce, spilling out",
    "Cheese Omelette": "a folded golden omelette with melted cheese oozing from the side",
    "Drunken Noodles": "a plate of wide flat rice noodles stir-fried in a dark sauce with chicken, Thai basil leaves and red chilli",
    "Green Curry": "a bowl of pale green coconut curry with chicken, Thai eggplant and basil leaves, beside jasmine rice",
    "Red Curry with Chicken": "a bowl of red-orange coconut curry with chicken pieces, red bell pepper and basil leaves, beside jasmine rice",
    "Pad Thai": "a plate of thin flat rice noodles stir-fried with shrimp, egg and bean sprouts, topped with crushed peanuts and a lime wedge",
    "Tom Kha Gai": "a bowl of creamy white coconut soup with chicken, mushrooms, lemongrass slices and cilantro",
    "Banh Xeo": "a plate with a large crisp yellow Vietnamese crepe folded over shrimp, pork and bean sprouts, with lettuce and fresh herbs beside it",
    "Com Tam with Grilled Pork Chops": "a plate of broken rice with a charred grilled pork chop, a fried egg, sliced cucumber and tomato, and a small dish of dipping sauce",
    "Beef Pho": "a large bowl of clear beef broth with flat rice noodles, thin slices of rare beef, green onion and cilantro, with bean sprouts, basil and lime on the side",
    "Black Bean Soup": "a bowl of thick dark black bean soup topped with a spoon of sour cream and cilantro",
    "Buffalo Chicken Salad": "a salad bowl of lettuce topped with orange hot-sauce-coated chicken slices, celery, carrot and crumbled blue cheese",
    "Southwest Chicken Salad": "a salad bowl of lettuce topped with sliced grilled chicken, black beans, corn, tomatoes and avocado",
    "Poutine": "a plate of french fries covered with white cheese curds and brown gravy",
    "Mashed Potatoes": "a bowl of creamy white mashed potatoes with a pool of melted butter",
    "Southern Green Beans": "a bowl of soft slow-cooked green beans with small pieces of bacon",
    "Fettuccine Alfredo": "a plate of fettuccine coated in creamy white parmesan sauce with black pepper",
    "Chicken Fettuccine Alfredo": "a plate of fettuccine in creamy white sauce topped with sliced seared chicken breast and parsley",
    "Lasagna": "a square slice of baked lasagna showing layers of pasta, meat sauce and melted cheese",
    "Osso Buco": "a plate with a thick braised veal shank, the marrow bone in the middle, in tomato and vegetable sauce",
    "Tandoori Chicken": "a plate of reddish-orange charred roasted chicken legs with sliced onion and lemon wedges",
    "Lamb Biryani": "a plate of layered yellow and white basmati rice with chunks of lamb, fried onions and cilantro",
    "Lamb Rogan Josh": "a bowl of deep red lamb curry with tender chunks of meat and cilantro, beside rice",
    "Roti": "a stack of round soft flatbreads with brown toasted spots",
    "Falafel": "a plate of round deep-brown fried chickpea balls, one broken open to show the green inside, with tahini sauce",
    "Chicken Shawarma": "a plate of thin slices of spiced browned chicken with flatbread, sliced tomato, cucumber and white garlic sauce",
    "Shakshuka": "a skillet of chunky red tomato and pepper sauce with several eggs poached in it, sprinkled with parsley",
    "Greek Salad": "a bowl of chunky tomato, cucumber, red onion and black olives with a slab of white feta on top",
    "Lamb Chops": "a plate of seared lamb rib chops with the bones showing, with a sprig of rosemary",
    "Moussaka": "a square slice of baked moussaka with layers of eggplant and meat sauce under a golden white sauce top",
    "Duck Confit": "a plate with a whole duck leg with crisp golden-brown skin beside roasted potatoes",
    "French Onion Soup": "a crock of dark onion soup topped with a slice of bread and browned bubbling melted cheese",
    "Ratatouille": "a bowl of stewed diced eggplant, zucchini, bell peppers and tomatoes with basil",
}


def cover_prompt(title, ings):
    if title in DISHES:
        return DISH_STYLE.format(dish=DISHES[title])
    keep = []
    for i in ings:
        i = re.sub(r"\(.*?\)", "", i).strip().lower()
        if i and not STAPLES.search(i) and i not in keep:
            keep.append(i)
    main = ", ".join(keep[:4])
    return COVER_STYLE.format(dish=f"{title} ({main})" if main else title)


def item_prompt(name):
    name = FIX.get(name, name)
    low = name.lower()
    if low in _SPECIFIC:
        what = _SPECIFIC[low]
    elif LIQUID.search(name):
        what = f"a plain clear glass bottle of {low}, no label"
    elif BOWL.search(name):
        what = f"a small plain white bowl of {low}"
    elif low.startswith("dried ") and BUNCH.search(name):
        what = f"a small heap of {low}"
    elif low.startswith("ground ") and not HEAP.search(name):
        what = f"a small plain white bowl of {low} powder"
    elif BUNCH.search(name):
        what = f"a small bunch of fresh {low.removeprefix('fresh ')}"
    elif PASTA.search(name):
        what = f"a small heap of uncooked {low}"
    elif CHEESE.search(name):
        what = f"a wedge of {low}"
    elif HEAP.search(name):
        what = f"a small heap of {low}"
    elif FEW.search(name) and low.split()[-1] not in ONE_THING and not low.endswith("ss"):
        what = f"a few {low}"
    else:
        what = f"a single {low}"
    return ITEM_STYLE.format(what=what)


def ingredients(c, rid):
    return [r[0] for r in c.execute("select item from ingredients where recipe_id=? and coalesce(is_alt,0)=0", (rid,))]


def build_jobs(man=None):
    """What there is to make. `man` (the manifest) keeps what an earlier run knew: swap.py changes the rows that are
    looked for here, and a remake must not forget which rows its picture was for."""
    man = man or {}
    with closing(db()) as c:
        jobs = []
        for pid, rid, title, fn in c.execute(
                "select p.id,r.id,r.title,p.filename from photos p join recipes r on r.id=p.recipe_id "
                "where p.source_url like '%themealdb%' and coalesce(p.item_key,'')='' order by p.id").fetchall():
            jobs.append(dict(id=f"cover-{pid}", kind="cover", photo_ids=[pid], old=fn, w=1024, h=576, title=title,
                             prompt=cover_prompt(title, ingredients(c, rid))))
        rows = {}  # ingredient name -> photo rows using it
        for pid, url, fn in c.execute("select id,source_url,filename from photos where source_url like '%themealdb.com/images/ingredients%'"):
            n = urllib.parse.unquote(url.rsplit("/", 1)[-1]).replace("-Small.png", "").strip()
            rows.setdefault(n, []).append((pid, fn))
        names = [m["strIngredient"].strip() for m in json.load(open(OUT / "ingredients_raw.json", encoding="utf-8"))["meals"] if m.get("strIngredient")]
        by_slug = {}  # names that differ only by case/punctuation share one picture
        for n in sorted(set(names) | set(rows), key=lambda n: (n not in rows, n.lower())):  # foods in use first
            if n in rows or n not in SKIP:
                by_slug.setdefault(slug(n), []).append(n)
        for sl, group in by_slug.items():
            n = group[0]
            r = [x for g in group for x in rows.get(g, [])]
            jobs.append(dict(id=f"item-{sl}", kind="item", name=FIX.get(n, n), src_names=group, photo_ids=[p for p, _ in r],
                             old=r[0][1] if r else "", w=640, h=640, title=FIX.get(n, n), prompt=item_prompt(n)))
        for j in jobs:
            was = man.get(j["id"])
            if not was:
                continue
            j["photo_ids"] = sorted(set(j["photo_ids"]) | set(was.get("photo_ids") or []))
            j["old"] = j["old"] or was.get("old", "")
            if j["kind"] == "item":  # the name it was made for, and every name the library should know it by
                j["name"] = j["title"] = was.get("name") or j["name"]
                j["src_names"] = sorted(set(j["src_names"]) | set(was.get("src_names") or []))
                j["prompt"] = item_prompt(j["name"])
        have = {j["id"] for j in jobs}
        for jid, was in man.items():  # swapped already (or gone): still remade when marked
            if jid in have:
                continue
            j = {k: was[k] for k in ("id", "kind", "name", "src_names", "photo_ids", "old", "w", "h", "title", "prompt") if k in was}
            if j["kind"] == "item":
                j["prompt"] = item_prompt(j["name"])
            else:
                r = c.execute("select r.id,r.title from photos p join recipes r on r.id=p.recipe_id where p.id=?",
                              (j["photo_ids"][0],)).fetchone() if j.get("photo_ids") else None
                if r:
                    j["title"], j["prompt"] = r[1], cover_prompt(r[1], ingredients(c, r[0]))
                elif j["title"] in DISHES:
                    j["prompt"] = cover_prompt(j["title"], [])
            jobs.append(j)
    return jobs


def load_pipe():
    import torch
    from diffusers import FluxPipeline, FluxTransformer2DModel, BitsAndBytesConfig as DBnB
    from transformers import T5EncoderModel, BitsAndBytesConfig as TBnB
    q = dict(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16)
    tr = FluxTransformer2DModel.from_pretrained(MODEL, subfolder="transformer", quantization_config=DBnB(**q), torch_dtype=torch.bfloat16)
    t5 = T5EncoderModel.from_pretrained(MODEL, subfolder="text_encoder_2", quantization_config=TBnB(**q), torch_dtype=torch.bfloat16)
    pipe = FluxPipeline.from_pretrained(MODEL, transformer=tr, text_encoder_2=t5, torch_dtype=torch.bfloat16)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_tiling()
    return pipe


class Remote:
    """One imagegen-mcp session over ssh (stdio MCP), asked for one picture at a time."""
    def __init__(self, host, key):
        self.ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30", "-i", key, host, "imagegen-mcp"]
        self.p = subprocess.Popen(self.ssh, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.n = 0
        self.call("initialize", dict(protocolVersion="2025-06-18", capabilities={}, clientInfo=dict(name="meal-prep-gen", version="1")))
        self.p.stdin.write(json.dumps(dict(jsonrpc="2.0", method="notifications/initialized", params={})) + "\n"); self.p.stdin.flush()

    def call(self, method, params):
        self.n += 1
        self.p.stdin.write(json.dumps(dict(jsonrpc="2.0", id=self.n, method=method, params=params)) + "\n"); self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("the imagegen box closed the connection")
            m = json.loads(line) if line.strip() else {}
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(m["error"].get("message", m["error"]))
                return m["result"]

    def make(self, prompt, w, h, seed):
        r = self.call("tools/call", dict(name="generate_image", arguments=dict(
            prompt=prompt, model="schnell", width=w, height=h, seed=seed, count=1)))
        text = next((c["text"] for c in r.get("content", []) if c.get("type") == "text"), "")
        if r.get("isError"):
            raise RuntimeError(text[:300] or "generate_image failed")
        info = json.loads(text)
        if info["settings"]["model"] != "schnell":  # anything else isn't licensed for the paid app
            raise SystemExit(f"stopped: the box made it with {info['settings']['model']!r}, not schnell")
        iid = info["images"][0]["image_id"]
        png = subprocess.run(self.ssh + ["fetch", iid], capture_output=True, check=True).stdout  # full-size PNG
        from PIL import Image
        return Image.open(io.BytesIO(png))

    def close(self):
        self.p.kill()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--redo-marked", action="store_true")
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--redo", action="store_true", help="with --only: remake even if it exists")
    ap.add_argument("--remote", nargs="?", const=os.environ.get("IMAGEGEN_HOST", ""), default=None, metavar="USER@HOST",
                    help="make the pictures on a shared GPU box's imagegen-mcp (model schnell) instead of this PC")
    ap.add_argument("--key", default=str(Path.home() / ".ssh" / "imagegen_key"), help="ssh key for --remote")
    a = ap.parse_args()
    if a.remote == "":
        ap.error("--remote needs USER@HOST (or set IMAGEGEN_HOST)")
    IMG.mkdir(parents=True, exist_ok=True)
    man, dec, ovr = jload(MANIFEST, {}), jload(DECISIONS, {}), jload(OVERRIDES, {})  # dec: reread before every change
    redo = {k for k, v in dec.items() if v == "redo"} if a.redo_marked else (set(a.only) if a.redo else set())
    todo = []
    for j in build_jobs(man):
        if a.only and j["id"] not in a.only:
            continue
        if a.redo_marked and j["id"] not in redo:
            continue
        if j["id"] in redo or not (IMG / f"{j['id']}.jpg").exists():
            todo.append(j)
    if a.limit:
        todo = todo[:a.limit]
    print(len(todo), "to make", flush=True)
    if not todo:
        return
    if a.remote:
        box = Remote(a.remote, a.key)
    else:
        import torch
        pipe = load_pipe()
    for n, j in enumerate(todo, 1):
        if a.redo_marked and jload(DECISIONS, {}).get(j["id"]) != "redo":  # changed in the review page meanwhile
            print(f"[{n}/{len(todo)}] {j['id']} no longer marked redo: left as it is", flush=True)
            continue
        attempt = man.get(j["id"], {}).get("attempt", 0) + 1 if j["id"] in redo else 0
        seed = (zlib.crc32(j["id"].encode()) + attempt * 1000) % 2**31
        prompt = ovr.get(j["id"], j["prompt"])
        t = time.time()
        if a.remote:
            for tries in range(5):  # the box is shared: a full queue or a dropped link waits and tries again
                try:
                    img = box.make(prompt, j["w"], j["h"], seed); break
                except (RuntimeError, subprocess.CalledProcessError, OSError) as e:
                    if tries == 4:
                        raise
                    print(f"  {j['id']}: {e}; trying again in {30 * (tries + 1)} s", flush=True)
                    time.sleep(30 * (tries + 1))
                    try:
                        box.close(); box = Remote(a.remote, a.key)
                    except Exception:
                        pass
        else:
            img = pipe(prompt, width=j["w"], height=j["h"], num_inference_steps=4, guidance_scale=0.0, max_sequence_length=128,
                       generator=torch.Generator("cpu").manual_seed(seed)).images[0]
        with locked(DECISIONS):  # the review page may have saved a click since the last picture
            dec = jload(DECISIONS, {})
            if a.redo_marked and dec.get(j["id"]) != "redo":  # kept after all while this one was being made
                print(f"[{n}/{len(todo)}] {j['id']} no longer marked redo: left as it is", flush=True)
                continue
            img.convert("RGB").save(IMG / f"{j['id']}.jpg", quality=90)
            man[j["id"]] = dict(j, prompt=prompt, seed=seed, attempt=attempt, secs=round(time.time() - t, 1),
                                made_on="remote" if a.remote else "pc")
            write_json(MANIFEST, man)
            if j["id"] in redo and dec.get(j["id"]) == "redo":
                dec.pop(j["id"])
                write_json(DECISIONS, dec)
        print(f"[{n}/{len(todo)}] {j['id']} {man[j['id']]['secs']}s", flush=True)
    if a.remote:
        box.close()


if __name__ == "__main__":
    main()
