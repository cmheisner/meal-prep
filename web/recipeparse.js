'use strict';
/* Turns recipe text into fields. Browser-only, no network. Used by the recipe editor's quick-add
 * line, "Paste a list", "Paste the recipe text" and the link importer (the server sends raw lines).
 * Node test: require('./web/recipeparse.js').parseIngLine('1 (15 oz) can black beans, drained') */
(function (root) {
  const UFRAC = { '½': '1/2', '⅓': '1/3', '⅔': '2/3', '¼': '1/4', '¾': '3/4', '⅕': '1/5', '⅖': '2/5', '⅗': '3/5', '⅘': '4/5',
    '⅙': '1/6', '⅚': '5/6', '⅛': '1/8', '⅜': '3/8', '⅝': '5/8', '⅞': '7/8' };
  // '1½' -> '1 1/2', '½' -> '1/2', '1⁄2' (fraction slash) -> '1/2'
  function fixFractions(s) {
    return String(s || '').replace(/⁄/g, '/')
      .replace(/(\d)\s*([½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞])/g, (_, d, f) => `${d} ${UFRAC[f]}`)
      .replace(/[½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞]/g, (f) => UFRAC[f]);
  }
  // Long unit words -> the short forms the app and server use. Anything else is kept as written.
  const UNIT_MAP = [
    [/^T$/, 'tbsp'], [/^t$/, 'tsp'],
    [/^(tablespoons?|tbsps?\.?|tbs\.?|tbl\.?)$/i, 'tbsp'], [/^(teaspoons?|tsps?\.?)$/i, 'tsp'],
    [/^(cups?|c\.?)$/i, 'cup'], [/^(ounces?|oz\.?)$/i, 'oz'], [/^(fl\.?\s*oz\.?|fluid ounces?)$/i, 'fl oz'],
    [/^(pounds?|lbs?\.?)$/i, 'lb'], [/^(grams?|g|gr)$/i, 'g'], [/^(kilograms?|kgs?)$/i, 'kg'],
    [/^(milliliters?|millilitres?|ml)$/i, 'ml'], [/^(liters?|litres?|l)$/i, 'l'], [/^(quarts?|qts?\.?)$/i, 'quart'],
    [/^(pints?|pts?\.?)$/i, 'pint'], [/^(gallons?|gal\.?)$/i, 'gallon'], [/^(packages?|pkgs?\.?)$/i, 'package'],
  ];
  const UNIT_WORDS = /^(cans?|jars?|bottles?|packets?|bags?|box(es)?|bunch(es)?|heads?|cloves?|slices?|pieces?|sticks?|sprigs?|pinch(es)?|dash(es)?|handfuls?|stalks?|ears?|fillets?|containers?|envelopes?|scoops?|drops?|leaves|small|medium|large|whole|cubes?|strips?|links?|loaf|loaves|sheets?|rolls?|shots?|splash(es)?)$/i;
  const PLURAL_OK = /^(cup|can|jar|bottle|packet|bag|box|bunch|head|clove|slice|piece|stick|sprig|pinch|dash|handful|stalk|ear|fillet|container|envelope|scoop|drop|cube|strip|link|sheet|roll|shot|splash|quart|pint|gallon|package)$/;
  function normUnit(u, qty) {
    let x = u.trim();
    const hit = UNIT_MAP.find(([re]) => re.test(x));
    if (hit && !PLURAL_OK.test(hit[1])) return hit[1];
    x = hit ? hit[1] : x.toLowerCase().replace(/\.$/, '');
    // '2 cup' reads oddly; '1 cups' too. Keep the plural with the amount.
    const n = parseFloat(String(qty).replace(/^(\d+)\s+(\d+)\/(\d+).*/, (m, a, b, c) => +a + b / c).replace(/^(\d+)\/(\d+).*/, (m, a, b) => a / b));
    const sing = x.replace(/(es|s)$/, (m) => (PLURAL_OK.test(x.slice(0, -m.length)) ? '' : m));
    if (PLURAL_OK.test(sing) && !/^(oz|lb|g)$/.test(sing)) return n > 1 ? (/(ch|sh|x)$/.test(sing) ? sing + 'es' : sing + 's') : sing;
    return x;
  }
  const NUM = String.raw`(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)`;
  const QTY = new RegExp(String.raw`^(${NUM}(?:\s*(?:-|–|to)\s*${NUM})?)\s*`);

  // '2 cups flour, sifted' -> { qty:'2', unit:'cups', item:'Flour', prep:'sifted' }
  function parseIngLine(line) {
    let s = fixFractions(line).replace(/^[\s\-–•*·▢☐□✓✔◦‣○●]+/, '').replace(/\s+/g, ' ').trim();
    const out = { qty: '', unit: '', item: '', prep: '', is_alt: false };
    if (!s) return out;
    if (/^or\s+/i.test(s)) { out.is_alt = true; s = s.replace(/^or\s+/i, ''); }
    let m = s.match(QTY);
    if (m) { out.qty = m[1].replace(/\s*(–|to)\s*/, '-').replace(/\s*-\s*/, '-'); s = s.slice(m[0].length); }
    // '(15 oz) can' / '(15-ounce) can' -> unit '15 oz can'
    m = s.match(/^\(([^)]*)\)\s*/);
    let size = '';
    if (m && out.qty && /\d/.test(m[1])) { size = fixFractions(m[1]).replace(/-?\s*(ounces?|oz\.?)\b/i, ' oz').replace(/\s+/g, ' ').trim(); s = s.slice(m[0].length); }
    m = s.match(/^(fl\.?\s*oz\.?|fluid ounces?|[A-Za-z]+\.?)\s+/);
    if (m && out.qty) {
      const w = m[1];
      if (UNIT_MAP.some(([re]) => re.test(w)) || UNIT_WORDS.test(w)) { out.unit = normUnit(w, out.qty); s = s.slice(m[0].length); }
    }
    if (size) out.unit = [size, out.unit].filter(Boolean).join(' ');
    s = s.replace(/^of\s+/i, '');
    // 'salt, to taste' / 'pepper to taste'
    if (/,?\s*to taste\.?$/i.test(s) && !out.qty) { out.unit = 'to taste'; s = s.replace(/,?\s*to taste\.?$/i, ''); }
    const comma = s.indexOf(',');
    if (comma > 0) { out.prep = s.slice(comma + 1).trim(); s = s.slice(0, comma); }
    out.item = s.trim().replace(/^./, (c) => c.toUpperCase());
    return out;
  }

  const ING_HEAD = /^(ingredients?|what you('ll)? need|you will need)\b[\s:]*$/i;
  const STEP_HEAD = /^(directions?|instructions?|method|steps|preparation|how to make( it)?|procedure)\b[\s:]*$/i;
  const NOTE_HEAD = /^(notes?|tips?|recipe notes|cook'?s notes|nutrition( facts| information)?)\b[\s:]*$/i;
  const STEP_NUM = /^(step\s*)?\d{1,2}\s*[.):-]\s*|^step\s*\d{1,2}\s*/i;

  // Split pasted steps: one per line, '1. ...' numbering dropped; a single paragraph stays whole.
  function splitSteps(text) {
    return String(text || '').split(/\n+/).map((l) => l.replace(/^[\s\-–•*·▢☐□]+/, '').replace(STEP_NUM, '').trim()).filter(Boolean);
  }

  // A whole recipe pasted from a web page or a message: title, ingredients, steps, servings and times.
  function parseRecipeText(text) {
    const lines = fixFractions(text).split(/\r?\n/).map((l) => l.trim());
    const r = { title: '', servings: null, prep_min: null, cook_min: null, ingredients: [], steps: [], notes: '' };
    let mode = '', section = '';
    const notes = [];
    const mins = (t) => { let n = 0; const h = t.match(/(\d+)\s*(h|hr|hrs|hours?)\b/i), mm = t.match(/(\d+)\s*(m|min|mins|minutes?)\b/i); if (h) n += 60 * h[1]; if (mm) n += +mm[1]; return n || null; };
    for (const l of lines) {
      if (!l) continue;
      let m;
      if (ING_HEAD.test(l)) { mode = 'ing'; section = ''; continue; }
      if (STEP_HEAD.test(l)) { mode = 'step'; continue; }
      if (NOTE_HEAD.test(l)) { mode = 'note'; continue; }
      if ((m = l.match(/^(servings|serves|yield|makes)\b\s*:?\s*(\d+)/i))) { r.servings = +m[2]; continue; }
      if ((m = l.match(/^prep(aration)?( time)?\s*:?\s*(.+)$/i)) && mins(m[3])) { r.prep_min = mins(m[3]); continue; }
      if ((m = l.match(/^cook(ing)?( time)?\s*:?\s*(.+)$/i)) && mins(m[3])) { r.cook_min = mins(m[3]); continue; }
      if (/^total( time)?\s*:?\s*\d/i.test(l)) continue;
      if (!mode) {
        if (!r.title && l.length < 90 && !/^\d/.test(l)) { r.title = l.replace(/\s*recipe$/i, ''); continue; }
        // No headings: amounts make ingredients, sentences make steps.
        if (QTY.test(fixFractions(l)) && l.split(' ').length <= 10) { r.ingredients.push({ ...parseIngLine(l), section }); continue; }
        if (l.length > 30) { r.steps.push(l.replace(STEP_NUM, '')); continue; }
        continue;
      }
      if (mode === 'ing') {
        // 'For the sauce:' or 'SAUCE' on its own line starts a group
        if (/:$/.test(l) && !/\d/.test(l) || (/^for the\b/i.test(l) && l.length < 40)) { section = l.replace(/:$/, '').replace(/^for the\s+/i, '').replace(/^./, (c) => c.toUpperCase()); continue; }
        r.ingredients.push({ ...parseIngLine(l), section });
      } else if (mode === 'step') {
        if (/:$/.test(l) && l.length < 40) continue; // sub-heading inside the method
        const t = l.replace(/^[\s\-–•*·]+/, '').replace(STEP_NUM, '').trim();
        if (t) r.steps.push(t);
      } else notes.push(l);
    }
    r.notes = notes.join('\n');
    r.ingredients = r.ingredients.filter((i) => i.item);
    return r;
  }

  const api = { parseIngLine, parseRecipeText, splitSteps, fixFractions };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.RecipeParse = api;
})(typeof window !== 'undefined' ? window : globalThis);
