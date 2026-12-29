// The notes of a ready swap next to the right steps, and how its calories read (web/swaps.js):  node tools/swaps_check.js
// The recipes are made up; the notes themselves are server/swaps.py's (tools/swap_rules_check.py).
const path = require('path');
const S = require(path.join(__dirname, '..', 'web', 'swaps.js'));
let bad = 0, n = 0;
const same = (what, got, want) => { n++; if (JSON.stringify(got) !== JSON.stringify(want)) { bad++; console.log(`!! ${what}:\n   ${JSON.stringify(got)}\n   instead of\n   ${JSON.stringify(want)}`); } };

// A recipe with one row that has choices, and which notes land on which step: ['', 'use', '', 'bake'].
function at(group, place, steps, notes = ['use', 'cook', 'bake'], temp = null) {
  const c = { key: 'x', pick: `${group}/x`, item: 'New', temp, steps: Object.fromEntries(notes.map((k) => [k, k])) };
  const r = { steps: steps.map((text) => ({ text })), choices: { row: { group, place, choices: [c] } } };
  return S.stepNotes(r, { swap: { row: { item: 'New', pick: c.pick } } }).map((x) => x.map((y) => y.text).join(' '));
}
const EGG = ['use', 'bake'];

// ---- eggs: where they go in, and where it bakes
same('muffins', at('egg', 'baking', ['Heat the oven to 375°F and line a tin.', 'Whisk the flour and baking powder.', 'Beat the eggs with the milk and stir them in.', 'Bake 20 minutes, until a toothpick comes out clean.', 'Cool on a rack.'], EGG), ['', '', 'use', 'bake', '']);
same('one long step for the oven and the mixing', at('egg', 'baking', ['Preheat the oven to 350°F. Mix the eggs, sugar and flour.', 'Bake for 30 minutes.'], EGG), ['use', 'bake']);
same('pancakes cook in a pan', at('egg', 'baking', ['Whisk the egg and buttermilk into the flour.', 'Cook until bubbles form, then flip.'], EGG), ['use', 'bake']);
same('the baking sheet is no baking step', at('egg', 'baking', ['Mix in the egg.', 'Drop spoonfuls on a baking sheet.', 'Bake until golden.'], EGG), ['use', '', 'bake']);
same('all in one step', at('egg', 'baking', ['Mix the eggs and flour, then bake until set.'], EGG), ['use bake']);
same('egg noodles are no egg', at('egg', 'baking', ['Boil the egg noodles.', 'Beat the egg.', 'Bake until set.'], EGG), ['', 'use', 'bake']);

// ---- a temperature: at the step that names one, the first cooking step when no step does
same('ground turkey', at('ground_beef', 'savoury', ['Chop the onion.', 'Brown the beef.', 'Cook to 160°F.', 'Fill the tortillas.'], ['cook'], 165), ['', '', 'cook', '']);
same('no temperature in the recipe', at('ground_beef', 'savoury', ['Chop the onion.', 'Brown the beef, 8 minutes.', 'Fill the tortillas.'], ['cook'], 165), ['', 'cook', '']);
same('an oven is no doneness', at('ground_beef', 'savoury', ['Heat the oven to 400°F.', 'Shape the meatballs and bake them until they reach 160 degrees.'], ['cook'], 165), ['', 'cook']);
same('reheating is later', at('ground_beef', 'savoury', ['Fry the beef.', 'Reheat leftovers to 165°F.'], ['cook'], 165), ['cook', '']);
same('another meat\'s temperature', at('chicken', 'savoury', ['Cook the chicken to 165°F.', 'Cook the pork to 145°F.'], ['cook'], 165), ['cook', '']);
same('shrimp: where it starts to cook too', at('chicken', 'savoury', ['Sear the chicken, 6 minutes.', 'Simmer until it reaches 165°F.'], ['cook'], 145), ['cook', 'cook']);
same('chicken broth is no chicken', at('chicken', 'savoury', ['Boil the chicken broth.', 'Fry the chicken.'], ['cook'], 165), ['', 'cook']);
same('doneAt', [S.doneAt('Bake at 350°F to 165°F'), S.doneAt('160 degrees inside'), S.doneAt('Bake 145 minutes')], [[165], [160], []]);

// ---- milk and cream: can split where it gets hot in a dish, can curdle where it goes in cold in a hot drink
same('milk in a sauce', at('milk', 'savoury', ['Melt the butter.', 'Pour in the milk and simmer.'], ['use']), ['', 'use']);
same('milk in mashed potatoes', at('milk', 'savoury', ['Boil the potatoes.', 'Mash with the milk.'], ['use']), ['', '']);
same('milk steamed for a latte', at('milk', 'drink', ['Pull the shot.', 'Steam the milk and pour it in.'], ['use']), ['', '']);
same('milk poured in cold', at('milk', 'drink', ['Brew the coffee.', 'Pour in the milk.'], ['use']), ['', 'use']);
same('coconut milk is no milk', at('milk', 'savoury', ['Simmer the coconut milk.'], ['use']), ['']);

// ---- the rest
same('pasta', at('pasta', 'savoury', ['Chop the garlic.', 'Boil the spaghetti until al dente.', 'Toss it with the sauce.'], ['cook']), ['', 'cook', '']);
same('rice vinegar is no rice', at('rice', 'savoury', ['Stir in the rice vinegar.', 'Cook the rice.'], ['use', 'cook']), ['', 'use cook']);
same('a step that never names it', at('bacon', 'savoury', ['Toss the salad.'], ['cook']), ['']);
same('sour cream only where it is stirred in', at('sour_cream', 'savoury', ['Cook the onions.', 'Serve with sour cream.'], ['cook']), ['', '']);

// ---- nothing to add: no choices from an older server, a swap that isn't one of them, no changes
const steps = [{ text: 'Mix the eggs.' }];
same('an older server', S.stepNotes({ steps }, { swap: { eggs: { item: 'Tofu', pick: 'egg/banana' } } }), [[]]);
same('a swap by hand', S.stepNotes({ steps, choices: { eggs: { group: 'egg', choices: [{ key: 'banana', pick: 'egg/banana', steps: { use: 'x' } }] } } }, { swap: { eggs: { item: 'Tofu' } } }), [[]]);
same('no changes', [S.stepNotes({ steps }, null), S.stepNotes({}, { swap: {} })], [[[]], []]);
const two = { key: 'a', pick: 'milk/a', item: 'A', steps: { use: 'Same.' } };
same('the same note once a step', S.stepNotes({ steps: [{ text: 'Simmer the milk.' }], choices: { milk: { group: 'milk', place: 'savoury', choices: [two] }, 'whole milk': { group: 'milk', place: 'savoury', choices: [two] } } },
  { swap: { milk: { pick: 'milk/a' }, 'whole milk': { pick: 'milk/a' } } }), [[{ item: 'A', text: 'Same.' }]]);

// ---- calories and the short list
same('differences', [45.4, -30.2, 0.3, -0.4, null].map(S.diff), ['+45', '−30', '0', '0', '0']);
const milk = { group: 'milk', choices: ['whole', 'm2', 'm1', 'skim', 'goat', 'oat', 'almond', 'soy', 'lf_whole', 'hemp'].map((key) => ({ key, pick: `milk/${key}`, kind: key === 'hemp' ? 'Plant' : 'Dairy' })) };
same('the short list', S.shown(milk).map((c) => c.key), ['whole', 'm2', 'skim', 'oat', 'almond', 'soy', 'lf_whole']);
same('the one in use always shows', S.shown(milk, ['milk/hemp']).map((c) => c.key).pop(), 'hemp');
same('a small group shows everything', S.shown({ group: 'egg', choices: [{ key: 'banana' }, { key: 'flax' }] }).length, 2);
same('headings', S.kinds(milk).map(([k, v]) => [k, v.length]), [['Dairy', 9], ['Plant', 1]]);

console.log(bad ? `${bad} of ${n} wrong` : `Swap notes: ${n} checks are right.`);
process.exit(bad ? 1 : 0);
