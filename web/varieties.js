// Kinds of an everyday item (apples: Gala, Honeycrisp...; pasta sauce: Marinara, Rao's...). The grocery
// list keeps one "Apples" row and a Kind picker instead of a row per variety. find(name) says which
// group a name belongs to and which kind the name already spells out ("Green pepper" = Green).
//
// A group matches when the name ENDS with one of its `match` phrases (the item is the last word in
// English: "Apple juice" is juice, "Pineapple" is another word) and holds none of its `not` phrases
// ("sweet potato" isn't a potato kind, "peanut butter" isn't butter).
// To test in Node: require('./web/varieties.js').find('Granny smith apples')
(function (root) {
  const G = (key, label, match, kinds, not = []) => ({ key, label, match, kinds, not });
  const GROUPS = [
    G('apple', 'Apples', ['apple'], ['Gala', 'Honeycrisp', 'Fuji', 'Granny Smith', 'Pink Lady', 'Red Delicious',
      'Golden Delicious', 'McIntosh', 'Braeburn', 'Envy', 'Cosmic Crisp', 'Jazz', 'Ambrosia'], ['crab apple', 'rose apple', 'sugar apple', 'custard apple', 'candy apple', 'caramel apple']),
    G('pear', 'Pears', ['pear'], ['Bartlett', 'Bosc', 'Anjou', 'Red Anjou', 'Asian'], ['prickly pear', 'avocado pear']),
    G('orange', 'Oranges', ['orange'], ['Navel', 'Cara Cara', 'Valencia', 'Blood']),
    G('grape', 'Grapes', ['grape'], ['Red seedless', 'Green seedless', 'Black seedless', 'Cotton Candy']),
    G('potato', 'Potatoes', ['potato'], ['Russet', 'Yukon Gold', 'Red', 'White', 'Fingerling', 'Baby'], ['sweet potato', 'mashed potato', 'potato chip']),
    G('sweet potato', 'Sweet potatoes', ['sweet potato', 'yam'], ['Garnet', 'Jewel', 'Japanese', 'Covington']),
    G('onion', 'Onions', ['onion'], ['Yellow', 'White', 'Red', 'Sweet'], ['green onion', 'spring onion', 'fried onion', 'pearl onion', 'cocktail onion']),
    G('bell pepper', 'Bell peppers', ['bell pepper', 'sweet pepper', 'green pepper', 'red pepper', 'yellow pepper', 'orange pepper'],
      ['Green', 'Red', 'Yellow', 'Orange'], ['crushed red pepper', 'roasted red pepper', 'red pepper flake', 'ground red pepper']),
    G('tomato', 'Tomatoes', ['tomato'], ['Roma', 'Cherry', 'Grape', 'Beefsteak', 'On the vine', 'Heirloom'],
      ['sun dried tomato', 'diced tomato', 'crushed tomato', 'stewed tomato', 'canned tomato', 'whole peeled tomato', 'green tomato', 'fire roasted', 'tomato sauce', 'tomato paste']),
    G('lettuce', 'Lettuce', ['lettuce', 'romaine', 'salad green', 'salad mix'], ['Romaine', 'Iceberg', 'Butter', 'Green leaf', 'Red leaf', 'Spring mix']),
    G('mushroom', 'Mushrooms', ['mushroom'], ['White button', 'Cremini', 'Portobello', 'Shiitake', 'Oyster'], ['cream of mushroom']),
    G('pasta sauce', 'Pasta sauce', ['pasta sauce', 'spaghetti sauce', 'marinara', 'marinara sauce'],
      ['Marinara', 'Traditional', 'Tomato basil', 'Three cheese', 'Garlic & herb', 'Roasted garlic', 'Mushroom', 'Meat',
        'Vodka', 'Arrabbiata', "Rao's Marinara", 'Prego Traditional', 'Prego Three cheese', 'Ragú Old World Style',
        'Classico Tomato & basil', 'Bertolli Tomato & basil', 'Barilla Marinara']),
    G('pasta', 'Pasta', ['pasta'], ['Spaghetti', 'Penne', 'Rigatoni', 'Rotini', 'Fusilli', 'Farfalle', 'Elbow', 'Linguine',
      'Fettuccine', 'Angel hair', 'Ziti', 'Shells', 'Orzo', 'Whole wheat', 'Gluten-free'], ['pasta sauce']),
    G('rice', 'Rice', ['rice'], ['White long grain', 'Jasmine', 'Basmati', 'Brown', 'Arborio', 'Calrose', 'Wild', 'Instant'],
      ['cauliflower rice', 'fried rice', 'rice vinegar', 'puffed rice', 'cream of rice', 'spanish rice']),
    G('bread', 'Bread', ['bread'], ['White', 'Whole wheat', 'Sourdough', 'Multigrain', 'Italian', 'French', 'Rye', 'Potato'],
      ['pita bread', 'naan bread', 'garlic bread', 'banana bread', 'flat bread', 'corn bread', 'zucchini bread', 'monkey bread']),
    G('bread crumbs', 'Bread crumbs', ['bread crumb', 'breadcrumb', 'panko'], ['Plain', 'Italian seasoned', 'Panko']),
    G('tortilla', 'Tortillas', ['tortilla'], ['Flour', 'Corn', 'Whole wheat', 'Low carb', 'Street taco']),
    G('milk', 'Milk', ['milk'], ['Whole', '2%', '1%', 'Skim', 'Lactose-free', 'Oat', 'Almond', 'Soy'],
      ['coconut milk', 'condensed milk', 'evaporated milk', 'powdered milk', 'dry milk', 'chocolate milk']),
    G('egg', 'Eggs', ['egg'], ['Large', 'Extra large', 'Jumbo', 'Brown', 'Cage-free', 'Pasture-raised'], ['hard boiled egg', 'deviled egg']),
    G('butter', 'Butter', ['butter'], ['Salted', 'Unsalted', 'European-style', 'Plant-based'],
      ['peanut butter', 'almond butter', 'apple butter', 'cocoa butter', 'cashew butter', 'sunflower butter', 'nut butter', 'fruit butter', 'seed butter', 'shea butter', 'cookie butter']),
    G('peanut butter', 'Peanut butter', ['peanut butter'], ['Creamy', 'Crunchy', 'Natural creamy', 'Natural crunchy']),
    G('yogurt', 'Yogurt', ['yogurt', 'yoghurt'], ['Greek plain', 'Greek vanilla', 'Greek nonfat', 'Plain', 'Vanilla', 'Strawberry'], ['frozen yogurt']),
    G('cheddar', 'Cheddar', ['cheddar', 'cheddar cheese'], ['Mild', 'Medium', 'Sharp', 'Extra sharp', 'White sharp']),
    G('mozzarella', 'Mozzarella', ['mozzarella', 'mozzarella cheese'], ['Shredded', 'Fresh', 'Pearls', 'Part-skim', 'Block']),
    G('ground beef', 'Ground beef', ['ground beef', 'hamburger meat'], ['80/20', '85/15', '90/10', '93/7', '96/4']),
    G('ground turkey', 'Ground turkey', ['ground turkey'], ['85/15', '93/7', '99/1']),
    G('chicken breast', 'Chicken breast', ['chicken breast'], ['Boneless skinless', 'Thin sliced', 'Tenderloins', 'Bone-in']),
    G('chicken thigh', 'Chicken thighs', ['chicken thigh'], ['Boneless skinless', 'Bone-in skin-on']),
    G('bacon', 'Bacon', ['bacon'], ['Regular', 'Thick cut', 'Center cut', 'Applewood smoked', 'Turkey', 'Low sodium'], ['bacon bit']),
    G('sausage', 'Sausage', ['sausage'], ['Italian mild', 'Italian hot', 'Breakfast', 'Andouille', 'Kielbasa', 'Chorizo', 'Chicken']),
    G('olive oil', 'Olive oil', ['olive oil'], ['Extra virgin', 'Light', 'Pure']),
    G('soy sauce', 'Soy sauce', ['soy sauce'], ['Regular', 'Low sodium', 'Tamari']),
    G('broth', 'Broth', ['broth', 'stock'], ['Chicken', 'Beef', 'Vegetable', 'Bone', 'Low sodium chicken'], ['stock pot', 'soup stock cube']),
    G('bean', 'Beans', ['bean'], ['Black', 'Pinto', 'Kidney', 'Cannellini', 'Great northern', 'Navy', 'Garbanzo', 'Refried'],
      ['green bean', 'string bean', 'coffee bean', 'vanilla bean', 'jelly bean', 'wax bean', 'snap bean', 'lima bean', 'baked bean', 'bean sprout', 'edamame bean']),
    G('salsa', 'Salsa', ['salsa'], ['Mild', 'Medium', 'Hot', 'Verde', 'Chunky']),
    G('coffee', 'Coffee', ['coffee'], ['Ground medium roast', 'Ground dark roast', 'Whole bean', 'Pods', 'Instant', 'Decaf'], ['coffee creamer', 'coffee filter']),
    G('chip', 'Chips', ['chip'], ['Potato', 'Barbecue', 'Sour cream and onion', 'Salt and vinegar', 'Kettle cooked', 'Baked',
      'Tortilla', 'Nacho cheese', 'Cool ranch', 'Corn', 'Pita', 'Bagel', 'Multigrain', 'Sweet potato', 'Plantain', 'Banana', 'Apple'],
      ['chocolate chip', 'butterscotch chip', 'peanut butter chip', 'baking chip', 'white chip', 'vanilla chip', 'cinnamon chip',
        'caramel chip', 'toffee chip', 'carob chip', 'yogurt chip', 'mint chip', 'sweet chip', 'wood chip', 'fish and chip']),
    G('ice cream', 'Ice cream', ['ice cream'], ['Vanilla', 'Chocolate', 'Strawberry', 'Neapolitan', 'Cookies and cream',
      'Mint chocolate chip', 'Cookie dough', 'Rocky road', 'Butter pecan', 'Moose tracks', 'Coffee', 'Salted caramel', 'Light'],
      ['fried ice cream', 'mochi ice cream']),
    G('popcorn', 'Popcorn', ['popcorn', 'popcorn kernel', 'kettle corn'], ['Butter', 'Light butter', 'Movie theater', 'Kettle corn',
      'Caramel', 'Cheddar', 'White cheddar', 'Skinny', 'Kernels']),
  ];

  // Lower case, no "(notes)" or ", extra words", plain words in singular ('potatoes' -> 'potato').
  const sing = (w) => (w.length < 4 || /ss$|us$|is$/.test(w) ? w : w.endsWith('ies') ? w.slice(0, -3) + 'y'
    : /(oes|ches|shes|xes)$/.test(w) ? w.slice(0, -2) : w.endsWith('s') ? w.slice(0, -1) : w);
  const words = (s) => String(s || '').toLowerCase().replace(/\(.*?\)/g, ' ').replace(/,.*$/, '').replace(/-/g, ' ')
    .replace(/[^a-z0-9%/&'ú ]+/g, ' ').split(/\s+/).filter(Boolean).map(sing);
  const has = (ws, phrase) => { const p = words(phrase); return ws.some((_, i) => p.every((x, j) => ws[i + j] === x)); };
  const endsWith = (ws, phrase) => { const p = words(phrase); return p.length <= ws.length && p.every((x, j) => ws[ws.length - p.length + j] === x); };

  // { group, implied } for a name, or null. implied = the kind the name already says, or ''.
  function find(name) {
    const all = words(name), ws = [...all];
    while (ws.length > 1 && /\d/.test(ws[ws.length - 1])) ws.pop(); // 'Ground beef 80/20'
    if (!ws.length) return null;
    // Longest phrase wins, so "sweet potato" beats "potato" and "peanut butter" beats "butter".
    let best = null, len = 0;
    for (const g of GROUPS) {
      if (g.not.some((n) => has(ws, n))) continue;
      for (const m of g.match) { const n = words(m).length; if (n > len && endsWith(ws, m)) { best = g; len = n; } }
    }
    if (!best) return null;
    const implied = best.kinds.filter((k) => words(k).every((w) => all.includes(w))).sort((a, b) => words(b).length - words(a).length)[0] || '';
    return { group: best, implied };
  }

  const api = { GROUPS, find, words };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Varieties = api;
})(typeof window !== 'undefined' ? window : globalThis);
