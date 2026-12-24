// The food and dish icons (web/foodicons.js):  node tools/foodicons_check.js [names, one per line, to see their icons]
const fs = require('fs'), path = require('path');
const F = require(path.join(__dirname, '..', 'web', 'foodicons.js'));
if (process.argv[2]) {
  fs.readFileSync(process.argv[2], 'utf8').split(/\r?\n/).filter(Boolean).forEach((n) => console.log(`${n}: ${F.foodKey(n) || '(letter)'}`));
  process.exit();
}
let bad = 0;
const same = (what, got, want) => { if (got !== want) { bad++; console.log(`!! ${what}: ${got} instead of ${want}`); } };
const food = { 'Boneless skinless chicken breasts': 'poultry-leg', 'Green bell pepper': 'bell-pepper', 'Black pepper': 'salt', 'Dried ancho chile peppers': 'hot-pepper',
  'Bananas': 'banana', 'Tomatoes, diced (canned)': 'tomato', 'Peaches': 'peach', 'Bay leaves': 'herb', 'Vanilla ice cream': 'soft-ice-cream', 'Vanilla extract': 'bottle', 'Baking soda': 'jar',
  'Club soda': 'cup-with-straw', 'Light tuna in oil': 'can', 'Olive oil': 'bottle', 'Eggs': 'egg', 'Eggplant': 'eggplant', 'Egg noodles': 'steaming-bowl', 'Peanut butter': 'jar', 'Butter': 'butter',
  'Butter lettuce': 'leafy-green', 'Ginger': 'ginger-root', 'Gin': 'tumbler-glass', 'Ginger beer': 'beer-mug', 'Atlantic salmon': 'fish', 'Coconut milk': 'coconut', 'Buttermilk': 'glass-of-milk',
  'Extra-firm tofu': 'tofu', 'Red onion': 'onion', 'Green onions': 'herb', 'Sweet potatoes': 'roasted-sweet-potato', 'Jalapeños': 'hot-pepper', 'Zzyzx': 'fork-and-knife-with-plate', 'Paper towels': '', '': '' };
for (const [n, k] of Object.entries(food)) same(n, F.foodKey(n).split('|')[0], k);
same('strict', F.foodKey('Zzyzx', true), '');
const dish = { 'Pad Thai': 'steaming-bowl', 'Red Curry with Chicken': 'curry-rice', 'Steamed Lobster Tails with Butter': 'lobster', 'Chicken Noodle Soup': 'steaming-bowl', 'Sloppy Joes': 'hamburger',
  'Taco Salad with Ground Beef': 'green-salad', 'New York Cheesecake': 'pie', 'Crème Brûlée': 'custard', 'Zzyzx': 'fork-and-knife-with-plate' };
for (const [n, k] of Object.entries(dish)) same(n, F.dishKey(n, 'Mains'), k);
same('a cocktail', F.dishKey('Paper Plane', 'Cocktails'), 'cocktail-glass');
const specs = new Set([...F.RULES.foods, ...F.RULES.dishes].map(([, k]) => k));
for (const k of specs) if (!/^<svg [^>]+>(<g|<defs|<path|<svg|<circle).*<\/svg>$/s.test(F.svg(k)) || F.svg(k).includes('undefined')) { bad++; console.log('!! no drawing for', k); }
console.log(bad ? `${bad} wrong` : `Every name gets the right icon, and all ${specs.size} icons have a drawing.`);
process.exit(bad ? 1 : 0);
