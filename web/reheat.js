// Thaw and reheat steps for leftovers: browser-only rules, nothing stored and no AI.
// guide({ name, location, stored }) -> { kind, thaw: [..], reheat: [..], safe: [..] }
// sides(ingredients) -> ingredient rows that are often cooked fresh rather than kept (pasta, rice...).
// Food-safety numbers follow USDA leftover guidance: reheat to 165°F, sauces and soups to a boil,
// thaw in the fridge, in cold water (sealed, water changed every 30 min) or in the microwave,
// never on the counter. Leftovers keep 3-4 days in the fridge, and it's fine to reheat them from frozen.
(function (root) {
  const STORED = [
    ['container', 'Container'],
    ['vacuum', 'Vacuum sealed'],
    ['bag', 'Freezer bag'],
    ['wrap', 'Foil or wrap'],
  ];
  const storedLabel = (k) => (STORED.find(([x]) => x === k) || [, ''])[1];

  // First match wins: what the food is decides how it reheats.
  const KINDS = [
    {
      key: 'breaded', words: /\b(parm(esan|igiana)?|breaded|cutlets?|schnitzel|nuggets?|tenders?|katsu|fried chicken|fritters?|milanese|crispy)\b/i,
      reheat: [
        'Oven (best, keeps the breading crisp): heat to 375°F. Put it in a baking dish with its sauce, cover with foil and bake 15–20 minutes (25–35 from frozen).',
        'Uncover, add a little fresh cheese if you like and bake 5–10 minutes more, until it is 165°F in the middle.',
        'Air fryer, without the sauce: 370°F for 6–10 minutes, turning once. Warm the sauce on the stove and spoon it over.',
        'The microwave works but makes the breading soft: cover it and heat 1–2 minutes at a time.',
      ],
    },
    {
      key: 'soup', words: /\b(soup|stew|chili|chilli|curry|gumbo|chowder|bisque|broth|stock|gravy|sauce|ragu|bolognese|dal|dahl|pozole|ramen|pho)\b/i,
      reheat: [
        'Stove: warm it in a pot over medium heat, stirring now and then, and bring it to a full boil.',
        'Add a splash of water or broth if it thickened in the fridge.',
        'Microwave: in a covered bowl, stirring every minute, until it bubbles all the way through.',
      ],
    },
    {
      key: 'baked', words: /\b(lasagna|lasagne|ziti|casserole|bake|baked|enchiladas?|mac(aroni)? (and|&|n) cheese|gratin|shepherd'?s pie|pot pie|moussaka|stuffed shells|manicotti|quiche|frittata)\b/i,
      reheat: [
        'Oven: heat to 350°F. Put it in a baking dish, add a spoonful of water or sauce, cover with foil and bake 20–30 minutes (45–60 from frozen).',
        'Uncover for the last 5–10 minutes so the top browns. It should be 165°F in the middle.',
        'One serving in the microwave: cover, heat 2–3 minutes, let it stand a minute, then check it is hot all the way through.',
      ],
    },
    {
      key: 'pasta', words: /\b(pasta|spaghetti|noodles?|linguine|fettuccine|penne|rigatoni|alfredo|carbonara|lo mein|pad thai|udon|orzo|gnocchi)\b/i,
      reheat: [
        'Stove: warm it in a pan over medium-low heat with a splash of water, broth or sauce, stirring, until steaming.',
        'Microwave: covered, with a spoonful of water, 1–2 minutes a serving, stirring halfway.',
        'Plain noodles kept on their own: dip them in boiling water for 30–60 seconds.',
      ],
    },
    {
      key: 'rice', words: /\b(rice|risotto|paella|biryani|pilaf|jambalaya|fried rice|burrito bowl|grain bowl|quinoa)\b/i,
      reheat: [
        'Microwave: add about 1 tablespoon of water per cup, cover and heat 1–2 minutes a serving, stirring halfway, until steaming.',
        'Or a skillet with a little oil or water over medium heat, stirring, until hot all through.',
      ],
    },
    {
      key: 'pizza', words: /\b(pizza|calzone|flatbread|quesadillas?)\b/i,
      reheat: [
        'Skillet: medium heat, covered, 4–6 minutes, so the bottom crisps and the top melts.',
        'Or the oven at 375°F for 8–12 minutes (air fryer 350°F, 3–5 minutes).',
      ],
    },
    {
      key: 'meat', words: /\b(roast|pulled pork|brisket|carnitas|ribs|steak|pork chops?|chicken breasts?|thighs|meatballs?|meatloaf|turkey|ham|sausages?|kebabs?|salmon|fish|shrimp)\b/i,
      reheat: [
        'Oven: 300°F, covered with foil with a couple of tablespoons of broth or sauce so it stays moist, about 15–25 minutes, until 165°F.',
        'Sliced or shredded meat: warm it in a covered pan with a little broth over medium-low heat.',
        'Fish and shrimp dry out fast: use low heat and stop as soon as it is hot.',
      ],
    },
  ];
  const GENERAL = [
    'Oven: 350°F, covered with foil, until it is 165°F in the middle (about 20–30 minutes, longer from frozen).',
    'Microwave: cover it, heat 1–2 minutes at a time and stir or turn it, then let it stand a minute.',
  ];

  function guide({ name = '', location = 'fridge', stored = '' } = {}) {
    const k = KINDS.find((x) => x.words.test(name)) || null;
    const frozen = location === 'freezer';
    const sealed = stored === 'vacuum' || stored === 'bag';
    const thaw = [];
    if (frozen) {
      thaw.push('Best: move it to the fridge the night before (about 24 hours for a meal-sized pack). Once thawed it keeps 3–4 days.');
      if (sealed) thaw.push(`Faster: keep it ${stored === 'vacuum' ? 'in the sealed bag' : 'in the bag, squeezed shut'} and put it in a bowl of cold tap water. Change the water every 30 minutes: a 1 lb pack takes about an hour. Reheat it right away.`);
      else thaw.push(`Faster: the microwave's defrost setting${stored === 'wrap' ? ' (take the foil off first)' : stored === 'container' ? ' (only if the container is microwave safe)' : ''}, then reheat it right away.`);
      thaw.push('Or skip thawing: reheating from frozen is safe, it just takes about half again as long.');
      thaw.push('Never thaw it on the counter.');
    }
    const reheat = [];
    if (stored === 'vacuum') {
      reheat.push(`${frozen ? 'From frozen or thawed' : 'Still sealed'}: you can warm it in the bag in a pot of water kept just below a simmer, ${frozen ? '30–40' : '15–20'} minutes, if your bags are rated for simmering (most vacuum-sealer bags are, check the box). Then open it${k && k.key === 'breaded' ? ' into a baking dish and finish in the oven at 400°F for 5–10 minutes to firm the outside.' : ' and serve.'}`);
      reheat.push('Or cut the bag open and use one of these:');
    }
    reheat.push(...(k ? k.reheat : GENERAL));
    const safe = ['Hot all the way through: 165°F in the thickest part (sauces and soups to a boil).'];
    if (!frozen) safe.push('Cooked food keeps 3–4 days in the fridge. Only reheat what you will eat.');
    return { kind: k ? k.key : 'general', thaw, reheat, safe };
  }

  // Starches and breads a cook often makes fresh rather than keeping in the leftovers.
  const SIDE = /\b(spaghetti|linguine|fettuccine|angel hair|penne|rigatoni|pasta|noodles?|rice|couscous|quinoa|tortillas?|buns?|rolls?|bread|naan|pita|baguette|polenta|mashed potato(es)?)\b/i;
  function sides(ings = []) {
    return ings.filter((i) => !i.is_alt && SIDE.test(i.item || '') && !/\b(flour|crumbs?|breadcrumbs?|panko|vinegar|wine|noodle soup)\b/i.test(i.item || ''));
  }

  const api = { guide, sides, STORED, storedLabel };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Reheat = api;
})(typeof window !== 'undefined' ? window : globalThis);
