'use strict';
/* Turns recipe text into fields. Browser-only, no network. Used by the recipe editor's quick-add
 * line, "Paste a list", "Paste the recipe text" and the link importer (the server sends raw lines), and for its
 * long-step mark. Test: node tools/recipeparse_check.js */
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

  // Words that only point somewhere else on the page: "see notes", "SEE NOTE 1", "see recipe below", "(note 2)".
  const POINTER = (() => {
    const place = String.raw`(?:(?:the|my|our|this)\s+)?(?:(?:recipe|cook'?s|chef'?s|blog)\s+)?(?:foot)?(?:notes?|tips?|recipes?|post|instructions?|directions?|below|above)`;
    const which = String.raw`(?:\s*#?\d+(?:\s*(?:,|&|and)\s*\d+)*(?![\d/.]))?`;
    const more = String.raw`(?:\s+(?:below|above|card|section|in\s+(?:the\s+)?(?:notes?|post|recipe)))*(?:\s+(?:for|on|about|if)\s+[^,;()\d]*)?`;
    const see = String.raw`\b(?:please\s+)?(?:see(?:\s+also)?|refer\s+to|check)\s+${place}\b${which}${more}`;
    const bare = String.raw`\b(?:recipe|foot)?\s*notes?\s*#?\d+(?:\s*(?:,|&|and)\s*\d+)*(?=\s*(?:[,;)]|$))|\brecipe\s+(?:below|above|follows)\b`;
    return new RegExp(String.raw`(?:\s*(?:[.,;–—-]|\b(?:or|and|but)\b))*\s*(?:${see}|${bare})\.?`, 'gi');
  })();
  const BRACKET = /\([^()]*\)/g;
  const tidy = (s) => s.replace(/\(\s*[,;:.–—-]*\s*\)/g, ' ').replace(/\(\s*[,;:–—-]+\s*/g, '(').replace(/\s*[,;:–—-]+\s*\)/g, ')')
    .replace(/\s+([,;)])/g, '$1').replace(/([,;])(?:\s*[,;])+/g, '$1').replace(/\s+/g, ' ').replace(/[\s,;:–—-]+$/, '').trim();
  // An ingredient line without those pointers, footnote marks and the empty brackets and commas they leave.
  // [line, what else a bracket said beside its pointer]: "Bacon (not thick cut, SEE NOTES)" -> ["Bacon", "not thick cut"]
  function cleanIng(line) {
    const raw = String(line || ''), said = [];
    // a * between numbers is a times sign ("2 * 14 oz"), any other one a footnote
    let s = raw.replace(/\*+/g, (m, k) => (/\d\s*$/.test(raw.slice(0, k)) && /^\s*\d/.test(raw.slice(k + m.length)) ? m : '')).replace(/[†‡]/g, '');
    s = s.replace(BRACKET, (b, k) => {
      const left = b.replace(POINTER, '');
      if (left === b) return b;
      const rest = tidy(left).replace(/^\(|\)$/g, '').replace(/^\W+(?=\w)/, '').trim();
      if (!rest || /\d/.test(rest) || !/[a-z]/i.test(s.slice(0, k))) return rest ? `(${rest})` : ' '; // "1 (15 oz, see notes) can"
      said.push(rest); return ' ';
    }).replace(POINTER, '');
    if (s !== raw || /\(\s*\)/.test(s)) s = tidy(s);
    return [s, said.join(', ')];
  }
  // The first comma outside brackets, or -1.
  const commaAt = (s) => s.replace(BRACKET, (b) => '_'.repeat(b.length)).indexOf(',');

  // '2 cups flour, sifted' -> { qty:'2', unit:'cups', item:'Flour', prep:'sifted' }
  function parseIngLine(line) {
    let [s, said] = cleanIng(fixFractions(line).replace(/^[\s\-–•*·▢☐□✓✔◦‣○●]+/, '').replace(/\s+/g, ' ').trim());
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
    const comma = commaAt(s);
    if (comma > 0) { out.prep = s.slice(comma + 1).trim(); s = s.slice(0, comma); }
    // a list in a bracket at the end is prep too: "Cheese (sharp, grated)"
    s = s.replace(/\s*\(([^()]*,[^()]*)\)\s*$/, (m, x, k) => { if (!k) return m; said = said ? `${x.trim()}, ${said}` : x.trim(); return ''; });
    out.prep = [said, out.prep].filter(Boolean).join(', ');
    out.item = s.trim().replace(/^./, (c) => c.toUpperCase());
    return out;
  }

  const ING_HEAD = /^(ingredients?|what you('ll)? need|you will need)\b[\s:]*$/i;
  const STEP_HEAD = /^(directions?|instructions?|method|steps|preparation|how to make( it)?|procedure)\b[\s:]*$/i;
  const NOTE_HEAD = /^(notes?|tips?|recipe notes|cook'?s notes|nutrition( facts| information)?)\b[\s:]*$/i;
  // '1. ', '2) ', 'Step 3: ', '4 - '. Not an amount or a time: '1.5 cups', '10-12 minutes', '2-inch'.
  const STEP_NUM = /^(step\s*)?\d{1,2}\s*(?:[.):](?:\s+|(?!\d))|[-–]\s+(?!\s*\d))|^step\s*\d{1,2}\s+/i;
  const stripNum = (l) => (STEP_NUM.test(l) ? l.replace(STEP_NUM, '') : l.replace(/^\d{1,2}\s*[-–](?=[A-Z][a-z])/, '')); // and '4-Dress it'

  // ---- long steps. By rules only: words are never dropped, moved or changed, just cut into steps.
  const MAX_WORDS = 25, SHORT = 8; // docs/recipe-style-guide.md: a step stays under about 25 words
  const countWords = (t) => String(t || '').split(/\s+/).filter((w) => /[\p{L}\p{N}]/u.test(w)).length;
  // A dot after these never ends a sentence.
  const ABBR = /^(approx|appx|e\.?g|i\.?e|vs|ca|dr|mr|mrs|ms|st|incl|opt|pkgs?|pkt|env|sm|med|lg|doz)$/i;
  // After a number these are units, and a dot after them only may end a sentence ("350 F. Bake", but "8 oz. Cheddar").
  const UNIT = /^(°?\s*[fc]|deg|degrees|tbsps?|tbs|tbl|tsps?|ozs?|fl|lbs?|gr?|kgs?|ml|l|c|t|qts?|pts?|gal|in|ft|cm|mm|mins?|m|hrs?|h|secs?|s|a\.?m|p\.?m)$/i;
  // These are never a word of their own, so no number is needed ("the remaining tsp. Dijon").
  const UNIT_ONLY = /^(tbsps?|tbs|tbl|tsps?|ozs?|lbs?|kgs?|ml|qts?|pts?)$/i;
  // Foods that start like a step: "8 oz. Cool Whip".
  const FOODISH = /^\W*(cool\s+whip|warm\s+(water|milk)|dry\s+(white|red|yeast|active|vermouth|sherry|mustard|milk|bread|pasta))\b/i;
  // What a new step starts with, for the places where a cut is only safe when one follows. Verbs that are also food
  // or shape words (cream, brown, roast, season) are only taken after "then" or ";", never after a unit.
  const words = (s) => new Set(s.split(' '));
  const VERBS = words('add adjust allow arrange assemble bake baste beat blend boil break bring broil build check chill chop combine continue cook cool cover crack crush cut deglaze dip discard divide dot drain dredge drizzle drop dry dust fill flip fold fry garnish gently grate grease heat increase keep knead ladle lay leave let lift line lower make marinate mash melt microwave mix move pat peel place poach pour preheat press pull put raise reduce refrigerate remove repeat rest return rinse roll rotate rub scatter scoop scrape sear serve set shake shape shred sift simmer skim slice slide soak spoon spray spread sprinkle squeeze stack start stir store strain stuff swirl take taste tear tent thread tilt toss transfer trim turn uncover use warm wash whisk wipe work wrap');
  const FOODY = words('braise brown brush char coat cream crumble dice freeze glaze grill mince pan-fry puree purée roast sauté saute scramble season steam steep sweat temper thaw thicken thin tie toast top whip zest');
  const OPENERS = words("the this it they you your once when while if after as meanwhile then next now do don't don’t for in on to with");
  const next = (s) => (s.match(/^[^\p{L}\p{N}]*([\p{L}'’-]+)/u) || ['', ''])[1];
  const isVerb = (w) => VERBS.has(w.toLowerCase()) || FOODY.has(w.toLowerCase());
  const verbNext = (s) => isVerb(next(s.replace(/^\s*[a-z]+ly\s+/i, ''))); // "gently stir" too, not "finely chopped"
  const starts = (w) => VERBS.has(w.toLowerCase()) || OPENERS.has(w.toLowerCase());
  // Says something about the step before it, so it stays with it when there is room.
  const LEANS = /^\W*(it|it['’]s|they|they['’]re|this|these|that|those|don['’]t|do not|be careful|be sure|make sure|you|the (mixture|sauce|dough|batter) (will|should)|if|until|repeat|otherwise|note|tip|optional)\b|^\(/i;
  const LEADS = /^\W*(careful|warning|caution)\b/i; // a warning goes in front of its step
  // Conditions: "If it looks dry, then add water" is one thought.
  const COND = /^\W*(?:(?:and|but|or)\s+)?(if|when|whenever|once|after|unless|while|as soon as|since|because|before|not only)\b/i;

  // Which characters are inside a pair of brackets (one that is never closed doesn't count).
  function inBrackets(t) {
    const inside = new Uint8Array(t.length), open = [];
    for (let k = 0; k < t.length; k++) {
      if ('(['.includes(t[k])) open.push(k);
      else if (')]'.includes(t[k]) && open.length) inside.fill(1, open.pop(), k);
    }
    return inside;
  }
  // The dot at k: 'end' of a sentence, 'maybe' (after a unit: only a step's first word tells), or '' (not an end).
  function dotKind(t, k, after) {
    const before = t.slice(0, k), w = (before.match(/[\p{L}.°]+$/u) || [''])[0], n = next(after), first = (after.match(/[\p{L}\p{N}]/u) || [''])[0];
    const lower = first && first === first.toLowerCase() && first !== first.toUpperCase();
    if (ABBR.test(w) || (/^(no|temp)$/i.test(w) && /\d/.test(first))) return '';
    if (/^\.*$/.test(w) && /\d$/.test(before) && /\d/.test(first)) return ''; // "1. 5"
    if (UNIT_ONLY.test(w) || (UNIT.test(w) && /(\d|[½⅓⅔¼¾⅛]|\b(?:an?|few|half))[\s-]*$/i.test(before.slice(0, before.length - w.length)))) return !lower && starts(n) && !FOODISH.test(after) ? 'maybe' : '';
    if (/^\p{L}$/u.test(w) && !/^i$/i.test(w)) return ''; // an initial
    // no capitals: only in a step written without them ("heat the oil. add the leeks."), else it is some abbreviation
    if (lower) return /^\P{L}*\p{Ll}/u.test(t) && w.length > 2 && VERBS.has(n.toLowerCase()) && !/^etc$/i.test(w) ? 'end' : '';
    return /^etc$/i.test(w) && !starts(n) ? '' : 'end';
  }
  // Where a step can be cut: [position after the cut, kind], kind 'hard' (a new line or number), 'end' or 'maybe'.
  function ends(t) {
    const inside = inBrackets(t), out = [];
    const re = /([.!?…]+)(["'”’)\]]*)(\s+|(?=\p{Lu}\p{Ll}))/gu;
    for (let m; (m = re.exec(t));) {
      const at = m.index + m[0].length, after = t.slice(at);
      if (!after.trim()) break;
      if (inside[at - 1] && inside[at]) continue;            // inside brackets
      if (!m[3] && !/[\p{Ll})]{3}$/u.test(t.slice(0, m.index))) continue; // "oven.Place", not "U.S"
      const c = next(after), kind = /^\.$/.test(m[1]) ? dotKind(t, m.index, after) : /^\p{Ll}/u.test(c) && !VERBS.has(c) ? '' : 'end';
      if (kind) out.push([at, kind]);
    }
    return out;
  }
  // "1. Chop. 2. Boil." and line breaks: the page's own steps.
  function ownSteps(text) {
    const lines = [];
    for (const l of text.split(/\r?\n+/)) {
      const l0 = lines[lines.length - 1];
      // a line that just wraps ("Heat the oil in" / "a pan") goes on
      if (l0 != null && (/[:,]\s*$/.test(l0) || (!/[.!?…]["'”’)\]]*\s*$/.test(l0) && !/^\W*(\p{Lu}|\d{1,2}[.)]\s)/u.test(l)))) lines[lines.length - 1] += ' ' + l.trim();
      else if (l.trim()) lines.push(l.trim());
    }
    if (lines.length > 1 && lines.every((l) => STEP_NUM.test(l))) return lines.map(stripNum);
    return lines.flatMap((l) => {
      const first = l.match(/^(?:step\s*)?(\d{1,2})[.):]\s+(?=\S)/i), cuts = [];
      let want = first && +first[1] === 1 ? 2 : 0;
      const re = /[.!?…)]\s+((?:step\s*)?(\d{1,2})[.):]\s+)(?=\S)/gi;
      for (let m; (m = re.exec(l));) {
        if (!want && +m[2] === 2) want = 2; // the first number may be gone already
        if (+m[2] !== want) { re.lastIndex = m.index + 1; continue; }
        const b = m.index + m[0].length; cuts.push([b - m[1].length, b]); want++; re.lastIndex = b - 1;
      }
      if (!cuts.length) return [l];
      const from = [first && +first[1] === 1 ? first[0].length : 0, ...cuts.map((c) => c[1])], to = [...cuts.map((c) => c[0]), l.length];
      return from.map((a, k) => l.slice(a, to[k]).trim()).filter(Boolean);
    });
  }
  const cap = (s) => s.replace(/^(\W*)(\p{Ll})/u, (m, a, b) => a + b.toUpperCase());
  // One sentence that is too long, cut at the safe places only: after "350 F." when a step starts there, "; stir..."
  // and ", then stir...". The part before gets a full stop, the part after a capital.
  function splitSentence(t) {
    const inside = inBrackets(t), cuts = ends(t).map(([at]) => [at, at, false]);
    const re = /(;)\s+|(,)\s+(?=(?:and\s+)?then\s)/gi;
    for (let m; (m = re.exec(t));) {
      if (inside[m.index]) continue;
      const at = m.index + m[0].length, after = t.slice(at), left = t.slice(0, m.index);
      if (countWords(left) < 3 || countWords(after) < 3) continue;
      if (!verbNext(after.replace(/^(and\s+)?then\s+/i, '')) && !(m[1] && /^\W*(do|don['’]t|it|this|they|you|(if|when|once) (?!using|desired|needed|you like))\b/i.test(after))) continue;
      const sentence = left.slice(Math.max(0, ...cuts.map((c) => c[1]).filter((x) => x <= m.index)));
      if (m[2] && (COND.test(sentence) || COND.test(sentence.slice(sentence.lastIndexOf(',') + 1)))) continue;
      cuts.push([m.index, at, true]);
    }
    cuts.sort((a, b) => a[1] - b[1]);
    const out = [];
    let a = 0, capNext = false;
    const put = (b, stop) => { let x = t.slice(a, b).trim(); if (capNext) x = cap(x); out.push(stop && !/[.!?]$/.test(x) ? x + '.' : x); };
    cuts.forEach(([b, from, stop], k) => {
      // go on to the next place while this part still fits
      const end = k + 1 < cuts.length ? cuts[k + 1][0] : t.length;
      if (countWords(t.slice(a, end)) <= MAX_WORDS) return;
      put(b, stop); a = from; capNext = stop;
    });
    put(t.length, false);
    return out;
  }
  // A step as steps of about 25 words or less: one sentence each, a short or leaning one with the one before.
  // [text] itself when it is short enough or there is no safe place to cut.
  function splitStep(text) {
    text = String(text || '');
    if (countWords(text) <= MAX_WORDS) return [text];
    const out = [];
    for (const own of ownSteps(text)) {
      const parts = [];
      let a = 0;
      const cuts = ends(own).filter(([, kind]) => kind === 'end').map(([at]) => at);
      for (const b of [...cuts, own.length]) {
        const s = own.slice(a, b).trim(); a = b;
        if (!s) continue;
        const n = countWords(s), last = parts.length - 1, prev = parts[last];
        const joins = prev && !LEADS.test(s) && (n <= SHORT || LEANS.test(s) || LEADS.test(prev) || countWords(prev) <= 3);
        if (joins && countWords(prev) + n <= MAX_WORDS) parts[last] = `${prev} ${s}`;
        else parts.push(...(n > MAX_WORDS ? splitSentence(s) : [s]));
      }
      out.push(...parts);
    }
    return out.length > 1 ? out : [text];
  }
  // The same for an imported page's steps ({ text, image, video } or text): a picture and video stay on the first part.
  function splitDraft(steps) {
    return (steps || []).flatMap((s) => {
      const d = typeof s === 'string' ? { text: s } : s;
      return splitStep(d.text).map((text, k) => ({ ...d, text, ...(k ? { image: '', video: '' } : {}) }));
    });
  }

  // Pasted steps: one per line, '1. ...' numbering dropped, long ones split.
  function splitSteps(text) {
    return String(text || '').split(/\n+/).map((l) => stripNum(l.replace(/^[\s\-–•*·▢☐□]+/, '')).trim()).filter(Boolean).flatMap(splitStep);
  }

  // A description in one line of at most MAX_DESC characters: up to the last sentence that fits, else the last word.
  // The same as short_text in server/recipe_import.py.
  const MAX_DESC = 200;
  const NOT_END = /(?:^|[\s(.])(?:[a-z]|approx|min|max|mins?|hrs?|oz|lbs?|tbsp|tsp|etc|vs|dr|mrs?|ms|st|no)\.$/i;
  function shortText(s) {
    const t = String(s || '').split(/\s+/).filter(Boolean).join(' ');
    if (t.length <= MAX_DESC) return t;
    let end = 0;
    for (const m of t.matchAll(/[.!?…]["'”’)\]]*(?=\s[^a-z])/g)) {
      const e = m.index + m[0].length;
      if (e <= MAX_DESC && !NOT_END.test(t.slice(0, m.index + 1))) end = e;
    }
    if (end >= MAX_DESC * 0.4) return t.slice(0, end);
    let cut = t.slice(0, MAX_DESC - 1);
    if (t[MAX_DESC - 1] !== ' ' && cut.includes(' ')) cut = cut.slice(0, cut.lastIndexOf(' '));
    return cut.replace(/[\s,;:–—(-]+$/, '') + '…';
  }

  // A whole recipe pasted from a web page or a message: title, description, ingredients, steps, servings and times.
  function parseRecipeText(text) {
    const lines = fixFractions(text).split(/\r?\n/).map((l) => l.trim());
    const r = { title: '', servings: null, prep_min: null, cook_min: null, ingredients: [], steps: [], description: '', notes: '' };
    let mode = '', section = '', heads = '', next = false;
    const intro = []; // sentences before any heading
    const notes = [];
    const mins = (t) => { let n = 0; const h = t.match(/(\d+)\s*(h|hr|hrs|hours?)\b/i), mm = t.match(/(\d+)\s*(m|min|mins|minutes?)\b/i); if (h) n += 60 * h[1]; if (mm) n += +mm[1]; return n || null; };
    for (const l of lines) {
      if (!l) continue;
      let m;
      if (ING_HEAD.test(l)) { mode = 'ing'; section = ''; heads += 'i'; continue; }
      if (STEP_HEAD.test(l)) { mode = 'step'; heads += 's'; continue; }
      if (NOTE_HEAD.test(l)) { mode = 'note'; continue; }
      if ((m = l.match(/^(servings|serves|yield|makes)\b\s*:?\s*(\d+)/i))) { r.servings = +m[2]; continue; }
      if ((m = l.match(/^prep(aration)?( time)?\s*:?\s*(.+)$/i)) && mins(m[3])) { r.prep_min = mins(m[3]); continue; }
      if ((m = l.match(/^cook(ing)?( time)?\s*:?\s*(.+)$/i)) && mins(m[3])) { r.cook_min = mins(m[3]); continue; }
      if (/^total( time)?\s*:?\s*\d/i.test(l)) continue;
      // "Description: ..." or "Description" with the text on the next line, before the ingredients
      if (!mode && !r.description && (next || (m = l.match(/^description\s*(?::\s*(.*))?$/i)))) { r.description = next ? l : m[1] || ''; next = !r.description; continue; }
      if (!mode) {
        if (!r.title && l.length < 90 && !/^\d/.test(l)) { r.title = l.replace(/\s*recipe$/i, ''); continue; }
        // No headings: amounts make ingredients, sentences make steps.
        if (QTY.test(fixFractions(l)) && l.split(' ').length <= 10) { r.ingredients.push({ ...parseIngLine(l), section }); continue; }
        if (l.length > 30) { r.steps.push(stripNum(l)); intro.push(l); continue; }
        continue;
      }
      if (mode === 'ing') {
        // 'For the sauce:' or 'SAUCE' on its own line starts a group
        if (/:$/.test(l) && !/\d/.test(l) || (/^for the\b/i.test(l) && l.length < 40)) { section = l.replace(/:$/, '').replace(/^for the\s+/i, '').replace(/^./, (c) => c.toUpperCase()); continue; }
        r.ingredients.push({ ...parseIngLine(l), section });
      } else if (mode === 'step') {
        if (/:$/.test(l) && l.length < 40) continue; // sub-heading inside the method
        const t = stripNum(l.replace(/^[\s\-–•*·]+/, '')).trim();
        if (t) r.steps.push(t);
      } else notes.push(l);
    }
    // With headings for both the ingredients and the steps, one sentence or paragraph above them is no step: it says what the recipe is.
    if (/i/.test(heads) && /s/.test(heads) && intro.length === 1 && !r.description && !STEP_NUM.test(intro[0]) && /[.!?…]["'”’)]*$/.test(intro[0])) { r.description = intro[0]; r.steps.shift(); }
    r.description = shortText(r.description);
    r.notes = notes.join('\n');
    r.steps = r.steps.flatMap(splitStep);
    r.ingredients = r.ingredients.filter((i) => i.item);
    return r;
  }

  const api = { parseIngLine, parseRecipeText, splitSteps, splitStep, splitDraft, countWords, MAX_WORDS, shortText, MAX_DESC, fixFractions };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.RecipeParse = api;
})(typeof window !== 'undefined' ? window : globalThis);
