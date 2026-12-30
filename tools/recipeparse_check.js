// Reading pasted and imported recipes (web/recipeparse.js): long steps cut into short ones, and what is left out of
// ingredient lines:  node tools/recipeparse_check.js   All text here is made up.
const path = require('path');
const R = require(path.join(__dirname, '..', 'web', 'recipeparse.js'));
let bad = 0, n = 0;
const same = (what, got, want) => { n++; if (JSON.stringify(got) !== JSON.stringify(want)) { bad++; console.log(`!! ${what}:\n   ${JSON.stringify(got)}\n   instead of\n   ${JSON.stringify(want)}`); } };
// Every word and number, in order. Only a full stop, a comma or a capital at a cut may differ.
const words = (s) => s.toLowerCase().split(/\s+/).map((w) => w.replace(/^["'“(]+|[.,;:!?)"'”]+$/g, '')).filter(Boolean);

// ---- long steps: [what, step, the steps it becomes]
const LONG = [
  ['sentences', 'Warm the oil in a wide pot over medium heat until it shimmers. Add the leeks and a pinch of salt and cook, stirring often, until soft, 8 minutes. Pour in the stock and bring it to a boil.',
    ['Warm the oil in a wide pot over medium heat until it shimmers.', 'Add the leeks and a pinch of salt and cook, stirring often, until soft, 8 minutes.', 'Pour in the stock and bring it to a boil.']],
  ['a short sentence stays with the one before', 'Stir the garlic into the leeks and cook for 1 minute. Do not let it brown. Tip in the lentils, the tomatoes and 3 cups of water and scrape up the brown bits.',
    ['Stir the garlic into the leeks and cook for 1 minute. Do not let it brown.', 'Tip in the lentils, the tomatoes and 3 cups of water and scrape up the brown bits.']],
  ['a warning goes in front of its step', 'Heat 2 inches of oil in a deep pot until it reads 350 on a thermometer. Careful: the oil will spatter. Lower the dumplings in with a slotted spoon and fry until golden, 4 minutes.',
    ['Heat 2 inches of oil in a deep pot until it reads 350 on a thermometer.', 'Careful: the oil will spatter. Lower the dumplings in with a slotted spoon and fry until golden, 4 minutes.']],
  ['abbreviations and decimals', 'Whisk approx. 1.5 cups of milk with 8 oz. Swiss cheese, e.g. Gruyere, and 2 tsp. Dijon mustard until smooth. Pour the sauce over the potatoes and press them down with a spoon.',
    ['Whisk approx. 1.5 cups of milk with 8 oz. Swiss cheese, e.g. Gruyere, and 2 tsp. Dijon mustard until smooth.', 'Pour the sauce over the potatoes and press them down with a spoon.']],
  ['temperatures', 'Heat the oven to 350 F. with a rack in the middle and bake the loaf for approx. 45 min. or until it sounds hollow. Leave it on a rack until cold before slicing.',
    ['Heat the oven to 350 F. with a rack in the middle and bake the loaf for approx. 45 min. or until it sounds hollow.', 'Leave it on a rack until cold before slicing.']],
  ['"350 F." alone is no reason to cut', 'Heat the oven to 350 F. Grease a 9x13 pan. Mix the flour, 1/2 cup of sugar and the baking powder in a big bowl and make a well in the middle of it.',
    ['Heat the oven to 350 F. Grease a 9x13 pan.', 'Mix the flour, 1/2 cup of sugar and the baking powder in a big bowl and make a well in the middle of it.']],
  ['nor inside brackets', 'Fold in the berries (fresh ones are best. Frozen ones bleed. Pat them dry first) with a spatula. Spoon the batter into the tin and smooth the top with a wet knife.',
    ['Fold in the berries (fresh ones are best. Frozen ones bleed. Pat them dry first) with a spatula.', 'Spoon the batter into the tin and smooth the top with a wet knife.']],
  ['a sentence in brackets stays with its step', 'Knead the dough on a floured counter until it is smooth and springy, about 10 minutes. (A mixer takes 6.) Put it in an oiled bowl, cover it and leave it somewhere warm until doubled.',
    ['Knead the dough on a floured counter until it is smooth and springy, about 10 minutes. (A mixer takes 6.)', 'Put it in an oiled bowl, cover it and leave it somewhere warm until doubled.']],
  ['a bracket that is never closed', 'Rub the spices (all but the salt into the pork and leave it for 2 hours. Sear it on every side in a hot pan with a little oil, 3 minutes a side.',
    ['Rub the spices (all but the salt into the pork and leave it for 2 hours.', 'Sear it on every side in a hot pan with a little oil, 3 minutes a side.']],
  ['numbers in one paragraph', '1. Rinse the rice until the water runs clear. 2. Boil it in 2.5 cups of water for 12 minutes with the lid on. 3. Rest it off the heat for 10 minutes and fluff it with a fork.',
    ['Rinse the rice until the water runs clear.', 'Boil it in 2.5 cups of water for 12 minutes with the lid on.', 'Rest it off the heat for 10 minutes and fluff it with a fork.']],
  ['line breaks', 'Press the crumbs into the tin\nChill the base for 30 minutes\nBeat the filling until there are no lumps left and pour it over the base, then smooth the top with the back of a spoon',
    ['Press the crumbs into the tin', 'Chill the base for 30 minutes', 'Beat the filling until there are no lumps left and pour it over the base, then smooth the top with the back of a spoon']],
  ['a line that only wraps', 'Simmer the beans in\na covered pot over low heat for\n90 minutes, topping up the water. Mash a cupful of them against the side of the pot and stir them back in to thicken it.',
    ['Simmer the beans in a covered pot over low heat for 90 minutes, topping up the water.', 'Mash a cupful of them against the side of the pot and stir them back in to thicken it.']],
  ['no space after the full stop', 'Spread the squash on a tray and roast it until the edges are brown, 35 minutes.Scoop the flesh into a blender with the stock and blend until smooth.',
    ['Spread the squash on a tray and roast it until the edges are brown, 35 minutes.', 'Scoop the flesh into a blender with the stock and blend until smooth.']],
  ['one long sentence with "; "', 'Toast the seeds in a dry pan over medium heat until they start to pop, about 3 minutes, shaking the pan all the time; stir in the honey and 1/4 tsp of salt and spread them on paper to cool',
    ['Toast the seeds in a dry pan over medium heat until they start to pop, about 3 minutes, shaking the pan all the time.', 'Stir in the honey and 1/4 tsp of salt and spread them on paper to cool']],
  ['"; if" starts a new thought', 'Stir the custard over low heat without stopping, because it can go from silky to scrambled in a few seconds; if it starts to look grainy, pull it off the heat and whisk it hard',
    ['Stir the custard over low heat without stopping, because it can go from silky to scrambled in a few seconds.', 'If it starts to look grainy, pull it off the heat and whisk it hard']],
  ['one long sentence with ", then "', 'Lay the fish skin side down in the hot pan and press it flat with a spatula for the first 30 seconds, then turn the heat down to medium and cook it for 6 minutes without moving it.',
    ['Lay the fish skin side down in the hot pan and press it flat with a spatula for the first 30 seconds.', 'Then turn the heat down to medium and cook it for 6 minutes without moving it.']],
  ['one long "sentence" with a unit at the end of one', 'Roll the dough out on a floured counter with a floured pin to a rough circle about 12 in. Lift it into the tin, trim the edges, prick the base with a fork and chill for 20 min. before baking.',
    ['Roll the dough out on a floured counter with a floured pin to a rough circle about 12 in.', 'Lift it into the tin, trim the edges, prick the base with a fork and chill for 20 min. before baking.']],
  ['a short word before a full stop', 'Cook the onions in the oil over med. heat until they are soft and golden at the edges, about 10 minutes. Stir in the garlic and the tomato paste and cook for 1 minute more.',
    ['Cook the onions in the oil over med. heat until they are soft and golden at the edges, about 10 minutes.', 'Stir in the garlic and the tomato paste and cook for 1 minute more.']],
  ['a food that starts like a step', 'Beat the cream cheese with 1 c. powdered sugar and the vanilla until smooth and fluffy with no lumps, then gently fold in 8 oz. Cool Whip and spread it over the crust.',
    ['Beat the cream cheese with 1 c. powdered sugar and the vanilla until smooth and fluffy with no lumps.', 'Then gently fold in 8 oz. Cool Whip and spread it over the crust.']],
  ['and a step that starts like a food', 'Bake the squares on the middle rack of the hot oven with a tray on the rack below them to catch the drips for 35 min. Cool on a rack for an hour before cutting.',
    ['Bake the squares on the middle rack of the hot oven with a tray on the rack below them to catch the drips for 35 min.', 'Cool on a rack for an hour before cutting.']],
  ['no capitals', 'warm the oil in a pot over medium heat. add the leeks and cook until they are soft, about 8 minutes, stirring now and then. pour in 3 cups of stock and simmer for 20 minutes.',
    ['warm the oil in a pot over medium heat.', 'add the leeks and cook until they are soft, about 8 minutes, stirring now and then.', 'pour in 3 cups of stock and simmer for 20 minutes.']],
  ['an abbreviation nobody listed', 'Put the lid on and leave the pot on the back burner over the lowest poss. heat for 40 minutes without looking. Take it off and let it stand until you can hold your hand on it.',
    ['Put the lid on and leave the pot on the back burner over the lowest poss. heat for 40 minutes without looking.', 'Take it off and let it stand until you can hold your hand on it.']],
  ['a unit with no number', 'Whisk the vinegar with the remaining tsp. Dijon and the last tbsp. of honey in a small jar until it is thick. Pour it over the warm beans and leave them for 10 minutes to soak it up.',
    ['Whisk the vinegar with the remaining tsp. Dijon and the last tbsp. of honey in a small jar until it is thick.', 'Pour it over the warm beans and leave them for 10 minutes to soak it up.']],
];
for (const [what, t, want] of LONG) same(what, R.splitStep(t), want);
// ---- left whole: short enough, or no safe place
const WHOLE = [
  ['short', 'Chop the onion. Fry it. Add salt. '],
  ['25 words', 'Mix the wet and dry parts together. '.repeat(3) + 'Bake for 20 min.'],
  ['no safe place', 'Arrange the sliced potatoes and onions in overlapping rows in the buttered dish with the thyme and the bay leaves tucked in between them and half the cheese on top of everything'],
  ['if ..., then ...', 'If the sauce is still thin after 20 minutes of simmering and does not coat the back of a spoon when you lift it out of the pot, then add the starch mixed with 2 tbsp of cold water'],
  ['a list with ";"', 'Layer in this order in a deep glass dish: half of the sponge fingers, broken up; 1 1/2 cups of custard; the drained cherries; the rest of the sponge fingers; 1 cup of whipped cream; the grated chocolate'],
  [', then + a thing', 'Spread half of the ricotta over the noodles all the way to the edges of the pan, then the rest of the sauce and a good handful of basil leaves torn up small on top'],
];
for (const [what, t] of WHOLE) same(what, R.splitStep(t), [t]);

// ---- nothing is lost: a wall of text, every case above, and every pair of them
const WALL = 'Preheat the oven to 375 F. and line a 9x13 in. pan. In a large bowl, whisk 2 1/4 cups flour, 1.5 tsp. baking soda and 1/2 tsp. salt; set the bowl aside. Beat the butter with 3/4 cup of sugar for 3-4 min. until pale, then add 2 eggs, one at a time! Is it curdled? Do not worry, it comes back together. Add the flour in 3 parts, mixing on low (no more than 30 seconds each, i.e. until no dry flour shows). Spread it in the pan and bake for 22 to 25 minutes, until a toothpick comes out clean. Cool for 1 hr. before cutting into 24 squares.';
const ALL = [WALL, ...LONG.filter(([w]) => !/^numbers/.test(w)).map((x) => x[1]), ...WHOLE.map((x) => x[1])];
const pairs = ALL.flatMap((a) => ALL.map((b) => `${a.trim().replace(/([^.!?])$/, '$1.')} ${b}`));
for (const t of [...ALL, ...pairs]) {
  const parts = R.splitStep(t), spaced = t.replace(/([a-z])\.([A-Z][a-z])/g, '$1. $2');
  same('the words of: ' + t.slice(0, 60), words(parts.join(' ').replace(/([a-z])\.([A-Z][a-z])/g, '$1. $2')), words(spaced));
  same('the numbers of: ' + t.slice(0, 60), parts.join(' ').match(/\d+(?:[./]\d+)?/g), t.match(/\d+(?:[./]\d+)?/g));
  same('splitting again: ' + t.slice(0, 60), parts.flatMap(R.splitStep), parts);
}
same('no part of the wall is over the limit', R.splitStep(WALL).filter((p) => R.countWords(p) > R.MAX_WORDS), []);

// ---- pictures and videos stay on the first part, and on their own step
const [a, b] = [LONG[0], LONG[1]];
same('pictures', R.splitDraft([{ text: a[1], image: 'https://example.com/a.jpg', video: 'https://example.com/a.mp4' }, 'Wait.', { text: b[1], image: 'https://example.com/b.jpg' }])
  .map((s) => [s.text, s.image || '', s.video || '']),
[[a[2][0], 'https://example.com/a.jpg', 'https://example.com/a.mp4'], [a[2][1], '', ''], [a[2][2], '', ''], ['Wait.', '', ''], [b[2][0], 'https://example.com/b.jpg', ''], [b[2][1], '', '']]);

// ---- pasted steps: the step's number goes, an amount or a time stays
same('step numbers', R.splitSteps('1. Chop the kale.\n2) Rinse it.\nStep 3: Dry it.\n4 - Dress it.\n5-Toss it.\n\n• Serve.'), ['Chop the kale.', 'Rinse it.', 'Dry it.', 'Dress it.', 'Toss it.', 'Serve.']);
same('amounts', R.splitSteps('1.5 cups of stock go in first.\n10-12 minutes later, stir.\n2-inch pieces cook fastest.\n10 - 12 minutes is enough.\n3. 2 cups of rice go in.'),
  ['1.5 cups of stock go in first.', '10-12 minutes later, stir.', '2-inch pieces cook fastest.', '10 - 12 minutes is enough.', '2 cups of rice go in.']);

// ---- ingredients: [line, amount, unit, item, prep]
const ING = [
  ['8 slices ham (not thick cut, SEE NOTES)', '8', 'slices', 'Ham', 'not thick cut'],
  ['2 cups flour (see note 1)', '2', 'cups', 'Flour', ''], ['2 cups flour (Note 1), sifted', '2', 'cups', 'Flour', 'sifted'],
  ['1 cup pesto, store-bought or see recipe below', '1', 'cup', 'Pesto', 'store-bought'], ['1/2 cup butter*, softened', '1/2', 'cup', 'Butter', 'softened'],
  ['3 eggs**', '3', '', 'Eggs', ''], ['1 onion, diced, see notes, divided', '1', '', 'Onion', 'diced, divided'], ['1 (15 oz, see notes) can chickpeas, drained', '1', '15 oz can', 'Chickpeas', 'drained'],
  ['1 cup milk (see notes for swaps)', '1', 'cup', 'Milk', ''], ['1 cup milk. See notes.', '1', 'cup', 'Milk', ''], ['Salt* to taste', '', 'to taste', 'Salt', ''],
  ['2 lb chicken thighs (about 6, see note 2)', '2', 'lb', 'Chicken thighs (about 6)', ''], ['* see notes below', '', '', '', ''],
  // nothing to clean
  ['1 (15 oz) can black beans, drained and rinsed', '1', '15 oz can', 'Black beans', 'drained and rinsed'], ['1 lb ground beef (80/20)', '1', 'lb', 'Ground beef (80/20)', ''],
  ['1 cup cheese (sharp, grated)', '1', 'cup', 'Cheese', 'sharp, grated'], ['2 tbsp poppy seeds', '2', 'tbsp', 'Poppy seeds', ''], ['1 box noodles, see package directions', '1', 'box', 'Noodles', 'see package directions'],
  ['1-2 tbsp honey', '1-2', 'tbsp', 'Honey', ''], ['1 1/2 cups rice', '1 1/2', 'cups', 'Rice', ''],
];
for (const [l, qty, unit, item, prep] of ING) { const p = R.parseIngLine(l); same(l, [p.qty, p.unit, p.item, p.prep], [qty, unit, item, prep]); }
same('a times sign', R.parseIngLine('2 * 14 oz cans tomatoes').item.includes('* 14 oz'), true);

// ---- a whole pasted recipe
const r = R.parseRecipeText(`Lentil pot\nServes 4\n\nIngredients\n1 cup lentils (see notes)\n2 leeks*, sliced\n*See note 1\n\nInstructions\n1. ${a[1]}\n2. Serve.`);
same('a pasted recipe', [r.title, r.servings, r.ingredients.map((i) => [i.item, i.prep]), r.steps], ['Lentil pot', 4, [['Lentils', ''], ['Leeks', 'sliced']], [...a[2], 'Serve.']]);

// ---- a description: labelled, or one paragraph above both headings. Anything less sure stays what it was.
const about = 'A thick pot of lentils with leeks. Good for a cold day.', rest = '\n\nIngredients\n1 cup lentils\n\nInstructions\n1. Boil.';
const desc = (t) => { const x = R.parseRecipeText(t); return [x.title, x.description, x.steps]; };
same('a labelled description', desc(`Lentil pot\nDescription: ${about}\nServes 4${rest}`), ['Lentil pot', about, ['Boil.']]);
same('a description under its heading', desc(`Lentil pot\nDescription\n${about}${rest}`), ['Lentil pot', about, ['Boil.']]);
same('one paragraph above the headings', desc(`Lentil pot\n${about}${rest}`), ['Lentil pot', about, ['Boil.']]);
same('no description', desc(`Lentil pot\nServes 4${rest}`), ['Lentil pot', '', ['Boil.']]);
same('two paragraphs', desc(`Lentil pot\n${about}\nBy someone who cooks a lot of lentils.${rest}`)[1], '');
same('a byline', desc(`Lentil pot\nBy A. Cook, posted on the first of May${rest}`)[1], '');
same('no headings: a sentence is a step', desc(`Lentil pot\n1 cup lentils\nBoil the lentils until they are soft, 20 min.`), ['Lentil pot', '', ['Boil the lentils until they are soft, 20 min.']]);
same('short enough', R.shortText(`  ${about}\n`), about);
const wordy = 'Lentils and leeks, cooked slowly in one pot until they are soft and thick. ';
same('cut after a sentence', R.shortText(wordy.repeat(4)), wordy.repeat(2).trim());
same('cut after a word', R.shortText('word '.repeat(60)), 'word '.repeat(39) + 'word…');
same('not cut at an abbreviation', R.shortText('Boil it for approx. ' + '9 or so '.repeat(30)).length > 190, true);

// ---- how much is left of a kitchen meal (web/app.js, which can't be loaded here): any text may be typed there
const app = require('fs').readFileSync(path.join(__dirname, '..', 'web', 'app.js'), 'utf8').replace(/\r/g, '');
const countOf = new Function(['parseNum', 'countOf'].map((f) => app.match(new RegExp(`^function ${f}\\([^]*?^}`, 'm'))[0]).join('\n') + '\nreturn countOf;')();
for (const [q, want] of [['3 containers', { n: 3, rest: 'containers' }], ['2 1/2 servings', { n: 2.5, rest: 'servings' }], ['0', { n: 0, rest: '' }], ['', null], [null, null], ['some', null], ['half a pan', null]]) {
  let got; try { got = countOf(q); } catch (e) { got = e.message; }
  same(`left of "${q}"`, got, want);
}

console.log(bad ? `${bad} of ${n} wrong` : `Long steps are cut without losing a word, and ingredient lines come out clean (${n} comparisons).`);
process.exit(bad ? 1 : 0);
