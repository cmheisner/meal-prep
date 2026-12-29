// Ready swaps (oat milk for milk, a banana for the eggs): the server says which choices an ingredient has (r.choices), and
// this says how their calories read, which ones show first, and which steps of the recipe their notes go next to. A saved
// step is never changed: the note is added under it.
// To test in Node: require('./web/swaps.js').stepNotes(recipe, mods)   (tools/swaps_check.js)
(function (root) {
  // What a step calls the ingredient. The names in NOT hold one of these words but are something else.
  const WORDS = {
    milk: /\bmilk\b/, egg: /\beggs?\b/, sugar: /\b(?:sugar|honey|syrup)\b/, butter: /\b(?:butter|ghee)\b/, cream: /\b(?:cream|half-and-half)\b/,
    sour_cream: /\bsour cream\b/, mayo: /\bmayo(?:nnaise)?\b/, rice: /\brice\b/, bacon: /\bbacon\b/, tortilla: /\btortillas?\b/,
    bread: /\b(?:bread|buns?|rolls?|slices|toast)\b/, cheddar: /\bche(?:ddar|ese)\b/, mozzarella: /\b(?:mozzarella|cheese)\b/,
    chicken: /\b(?:chicken|breasts?|thighs?|cutlets?|tenders?|skewers?)\b/,
    ground_beef: /\b(?:beef|turkey|chicken|meat|meatballs?|patt(?:y|ies)|burgers?|(?:meat)?loaf|kebabs?|kabobs?|kofta)\b/,
    pasta: /\b(?:pasta|noodles|spaghetti|penne|rigatoni|ziti|linguine|fettuccine|fusilli|rotini|bucatini|tagliatelle|farfalle|macaroni|orzo|shells|cavatappi)\b/,
  };
  const NOT = new RegExp('\\b(?:(?:chicken|beef|turkey) (?:broth|stock|bouillon|base|fat)|egg (?:wash|noodles?|rolls?)|egg[- ]roll wrappers?|(?:coconut|condensed|evaporated|powdered) milk|'
    + 'rice (?:vinegar|wine|noodles?|paper|flour|cooker)|(?:peanut|almond|apple) butter|ice cream|cream cheese|whipped cream|cream of \\w+|bacon (?:fat|grease|drippings)|corn syrup|bread ?crumbs?|cooking spray)\\b', 'g');
  const MEAT = /\b(?:chicken|beef|pork|sausage|lamb|steak|turkey|fish|salmon|shrimp|duck|veal|ribs|roast|ham)\b/;
  const COOK = /\b(?:cook|bake|fry|saut[eé]|simmer|boil|roast|grill|broil|brown|sear|heat|steam|poach|toast|stir[- ]fry|air[- ]fry|render|crisp)(?:e?s|e?d|ing)?\b|\b(?:fried|skillet|oven|hot pan|until (?:golden|tender|done|browned|cooked|crisp\w*|al dente))\b/;
  const plain = (t) => String(t || '').toLowerCase().replace(NOT, ' ');
  // Sentences that only get the oven hot aren't the baking step.
  const baking = (t) => plain(t).split(/(?<=[.;!])\s+/).filter((x) => !/\b(?:pre-?heat|(?:heat|turn on|set) (?:the|your|an?) oven)\b/.test(x)).join(' ');
  // '165°F', '160 degrees': a temperature meat is done at (an oven is hotter).
  const doneAt = (t) => [...plain(t).matchAll(/\b(1[3-9]\d)\s*(?:°|º|degrees?\b)/g)].map((m) => Number(m[1])).filter((n) => n <= 195);

  const LATER = /\b(?:reheat|leftovers?|store|refrigerate|freeze)\b/;

  // The steps each kind of note belongs to: use = where the ingredient goes in, bake = where it bakes (or the pancakes cook)
  // and gets done, cook = where it's first cooked, temp = every step that says what temperature the meat is done at.
  function stepsFor(steps, group) {
    const word = WORDS[group], text = steps.map((s) => plain(s.text));
    const has = (i) => !!word && word.test(text[i]), all = text.map((_, i) => i).filter((i) => !LATER.test(text[i]));
    const use = all.filter(has).slice(0, 1), from = all.filter((i) => i >= (use[0] ?? 0));
    let bake = from.filter((i) => /\bbak(?:e|es|ed|ing)\b/.test(baking(steps[i].text).replace(/\bbaking (?:sheet|dish|pan|tray|powder|soda)\b/g, ' ')));
    if (!bake.length) bake = from.filter((i) => /\b(?:cook|fry|flip)\b/.test(text[i]) && /\b(?:until|min(?:ute)?s?|bubbles)\b/.test(text[i]));
    bake = [bake.find((i) => /\b(?:until|toothpick|clean|set)\b/.test(text[i])) ?? bake.pop()].filter((i) => i != null);
    const cook = all.filter((i) => has(i) && COOK.test(text[i]) && !(group === 'sour_cream' && !/\b(?:stir|whisk|add|fold|mix)\b/.test(text[i]))).slice(0, 1);
    const temp = group === 'chicken' || group === 'ground_beef' ? all.filter((i) => doneAt(steps[i].text).length && (has(i) || !MEAT.test(text[i]))) : [];
    return { use, bake, cook, temp };
  }

  // The notes for each step, in order: [[{ item, text }]]. mods = this time's changes.
  function stepNotes(r, mods) {
    const steps = r.steps || [], out = steps.map(() => []);
    for (const [k, sw] of Object.entries((mods && mods.swap) || {})) {
      const g = r.choices && r.choices[k], c = g && sw.pick && g.choices.find((x) => x.pick === sw.pick);
      if (!c) continue;
      const at = stepsFor(steps, g.group);
      // Milk that can split is told where it gets hot, and in a drink where it goes in cold. The right temperature goes where the step names one; what cooks in
      // no time (shrimp, tofu) is also told where it starts to cook.
      if (g.group === 'milk' || g.group === 'cream') at.use = at.use.filter((i) => /\bwarm/.test(plain(steps[i].text)) || COOK.test(plain(steps[i].text)) ? g.place !== 'drink' : g.place !== 'savoury');
      if (at.temp.length) at.cook = [...new Set([...(c.temp < 160 ? at.cook : []), ...at.temp])];
      for (const kind of ['use', 'cook', 'bake']) if (c.steps && c.steps[kind]) for (const i of at[kind]) if (!out[i].some((x) => x.text === c.steps[kind])) out[i].push({ item: c.item, text: c.steps[kind] });
    }
    return out;
  }

  // The difference a choice makes to a serving: '+45', '−30', '0'.
  const diff = (kcal) => { const n = Math.round(Number(kcal) || 0); return n ? `${n > 0 ? '+' : '−'}${Math.abs(n)}` : '0'; };

  // The ones people ask for most come first; the rest is behind More, under its headings. keep = picks that always show.
  const TOP = { milk: ['whole', 'm2', 'skim', 'oat', 'almond', 'soy', 'lf_whole'] };
  function shown(g, keep = []) {
    const top = TOP[g.group];
    if (!top || g.choices.length <= top.length + 1) return g.choices;
    return g.choices.filter((c) => top.includes(c.key) || keep.includes(c.pick));
  }
  const kinds = (g) => { const by = new Map(); for (const c of g.choices) by.set(c.kind || '', [...(by.get(c.kind || '') || []), c]); return [...by]; };

  root.Swaps = { stepNotes, stepsFor, doneAt, diff, shown, kinds };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.Swaps;
})(typeof window !== 'undefined' ? window : globalThis);
