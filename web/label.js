// Nutrition Facts label -> per-serving numbers, with no AI: the same Tesseract.js reader as receipts
// (Receipt.readText, on the device), then plain rules (parseLabel). Also loads in Node so the parser
// can be tested on its own: require('./web/label.js').parseLabel(text).
(function (root) {
  // [key, label words, daily value (for the %DV check), unit]. More specific rows first.
  const ROWS = [
    ['sat_fat_g', /\bsat(urated|\.)?\s*fat/, 20, 'g'],
    ['trans', /\btrans\s*fat/, null, 'g'],
    ['fat_g', /\b(total\s*)?fat\b/, 78, 'g'],
    ['cholesterol_mg', /\bcholest/, 300, 'mg'],
    ['sodium_mg', /\bsodium/, 2300, 'mg'],
    ['fiber_g', /\b(dietary\s*)?fib(er|re)/, 28, 'g'],
    ['added_sugar_g', /\badded\s*sugar|\bincl(udes|\.)/, 50, 'g'],
    ['sugar_g', /\b(total\s*)?sugars?\b/, null, 'g'],
    ['carbs_g', /\b(total\s*)?carb/, 275, 'g'],
    ['protein_g', /\bprotein/, 50, 'g'],
    ['potassium_mg', /\bpotas/, 4700, 'mg'],
  ];
  const num = (s) => Number(String(s).replace(',', '.'));
  const round1 = (x) => Math.round(x * 10) / 10;

  // OCR slips on labels: "Og" / "O mg" (letter O), "l" or "I" for 1, "8g" read as "89" (handled below).
  function tidy(line) {
    return line.toLowerCase()
      .replace(/\b[oO](?=\s*m?g\b)/g, '0')
      .replace(/\b[il|](?=\d|\s*m?g\b)/g, '1')
      .replace(/(\d)\s*[oO](?=\s*m?g\b)/g, '$10')
      .replace(/(\d)\s*mq\b/g, '$1mg').replace(/(\d)\s*q\b/g, '$1g');
  }

  // The amount after a nutrient's name: "8g 10%", "160mg 7%", "less than 1g", "89 10%" (8g misread).
  function amount(rest, dv) {
    const m = rest.match(/(less\s*than\s*|<\s*)?(\d+(?:[.,]\d+)?)\s*(mg|g|9)?(?![\d%])/);
    if (!m) return null;
    if (m[1]) return 0; // "less than 1g": counts as none
    let v = num(m[2]);
    const pct = (rest.slice(m.index + m[0].length).match(/(\d{1,3})\s*%/) || [])[1];
    // A "g" read as a 9: "89" is 8 g. Pick the reading that fits the %DV, else drop the 9.
    if (!m[3] && /9$/.test(m[2]) && m[2].length > 1) {
      const alt = num(m[2].slice(0, -1));
      if (pct != null && dv) v = Math.abs(alt - pct * dv / 100) <= Math.abs(v - pct * dv / 100) ? alt : v;
      else v = alt;
    }
    return v;
  }

  function parseLabel(text) {
    const lines = String(text || '').split(/\r?\n/).map((l) => tidy(l).trim()).filter(Boolean);
    const out = { serving: '', serving_g: null, servings: null, package: '', kcal: null };
    for (const [k] of ROWS) out[k] = null;
    lines.forEach((l, i) => {
      // Serving size 2/3 cup (55g)  |  Serv. size 1 tortilla (45g)
      let m = l.match(/\bserv(ing|\.)?\s*size[:.\s]*(.*)$/);
      if (m && !out.serving) {
        let s = m[2].trim() || (lines[i + 1] || '');
        const g = s.match(/\(?\s*(\d+(?:[.,]\d+)?)\s*(g|9|ml)\s*\)?/);
        if (g) { out.serving_g = num(g[1]); s = s.slice(0, g.index); }
        out.serving = s.replace(/[(\[]\s*$/, '').replace(/^[:.\s]+|[:.,\s]+$/g, '').replace(/\s+/g, ' ');
        return;
      }
      m = l.match(/(?:about\s*)?(\d+(?:[.,]\d+)?)\s*servings?\s*per\s*(container|package|pack)/) || l.match(/servings?\s*per\s*(?:container|package)[:\s]*(?:about\s*)?(\d+(?:[.,]\d+)?)/);
      if (m && out.servings == null) { out.servings = num(m[1]); return; }
      // Calories 230 (the number is big and sometimes lands on the next line)
      m = l.match(/\bcal(ories|ories:|\.)?\b(?!\s*from)[^\d\n]{0,80}?(\d{1,4})\b/); // the number is often far right
      if (/\bcal/.test(l) && !/^\s*calories\s*from|per\s*gram|a day|2,?000/.test(l) && out.kcal == null) {
        if (m) out.kcal = num(m[2]);
        else { const n = (lines[i + 1] || '').match(/^\D{0,3}(\d{1,4})\b/); if (n) out.kcal = num(n[1]); }
        return;
      }
      m = l.match(/\bnet\s*(w[t7]|wght|weight|contents|vol)\.?[:\s]*(\d+(?:[.,]\d+)?)\s*(fl\.?\s*oz|oz|lbs?|kg|g|ml|l)\b/);
      if (m && !out.package) { out.package = `${num(m[2])} ${m[3].replace(/\.\s*/, ' ').replace(/\s+/, ' ')}`; return; }
      if (/from\s*fat|poly|mono/.test(l)) return; // "Calories from fat", the fat breakdown
      for (const [k, re, dv] of ROWS) {
        const r = l.match(re);
        if (!r) continue;
        if (out[k] == null) { const v = amount(l.slice(r.index + r[0].length), dv); if (v != null) out[k] = v; }
        break;
      }
    });
    delete out.trans;
    for (const k of Object.keys(out)) if (typeof out[k] === 'number') out[k] = round1(out[k]);
    // Sanity: sugar and fiber can't be more than the carbs, saturated fat not more than the fat.
    if (out.carbs_g != null) { if (out.sugar_g > out.carbs_g) out.sugar_g = null; if (out.fiber_g > out.carbs_g) out.fiber_g = null; }
    if (out.added_sugar_g != null && !(out.added_sugar_g <= (out.sugar_g ?? Infinity))) out.added_sugar_g = null; // part of the sugars
    if (out.fat_g != null && out.sat_fat_g > out.fat_g) out.sat_fat_g = null;
    out.found = ['kcal', 'fat_g', 'carbs_g', 'protein_g', 'sodium_mg'].filter((k) => out[k] != null).length;
    return out;
  }

  // A screenshot of a food app or menu puts things in either order ("650 cal", "40g protein", or
  // "Protein 40 g"), often several on a line. A real Nutrition Facts panel goes to parseLabel.
  function parseShot(text) {
    const out = parseLabel(text);
    if (/nutrition\s*facts|serv(ing|\.)?\s*size/i.test(text)) return out;
    const t = String(text || '').toLowerCase().replace(/(\d),(?=\d{3}\b)/g, '$1')
      .split(/\r?\n/).filter((l) => !/goal|remaining|budget|\bleft\b|a day|per day/.test(l)).join('\n');
    const cal = t.match(/\b(\d{2,4})[ \t]*(?:k?cals?|calories)\b/) || t.match(/\b(?:calories|kcal)\b[^\d\n]{0,20}(\d{2,4})\b/);
    if (cal) out.kcal = num(cal[1]);
    // Which way round this screen writes it: whichever pattern shows up first ("40g protein 60g carbs" has both).
    const at = (re) => { const i = t.search(re); return i < 0 ? Infinity : i; };
    const numFirst = at(/\d[ \t]*g[ \t]+(of[ \t]+|total[ \t]+)?(protein|carb|fat)/) < at(/(protein|carb\w*|fat)\b[ \t:]*\d+(\.\d+)?[ \t]*g\b/);
    for (const [k, word] of [['protein_g', 'protein'], ['carbs_g', 'carb\\w*'], ['fat_g', 'fat']]) {
      const m = t.match(new RegExp(numFirst ? `\\b(\\d+(?:\\.\\d+)?)[ \\t]*g[ \\t]+(?:of[ \\t]+|total[ \\t]+)?${word}\\b`
        : `(?<!saturated |sat |trans )\\b${word}\\b[ \\t:]*(\\d+(?:\\.\\d+)?)[ \\t]*g\\b`));
      if (m) out[k] = num(m[1]);
    }
    out.found = ['kcal', 'fat_g', 'carbs_g', 'protein_g', 'sodium_mg'].filter((k) => out[k] != null).length;
    return out;
  }
  async function readShot(file, onProgress) { return parseShot(await root.Receipt.readText(file, onProgress)); }

  // Several readings of one hard photo -> one result: each field takes the value most readings agree on (a tie
  // goes to the earlier reading), so a number one pass missed or misread ("397") is filled or outvoted by the others.
  function mergeLabels(texts) {
    const parsed = texts.map(parseLabel);
    const out = { text: texts.join('\n-----\n') };
    for (const k of Object.keys(parsed[0])) {
      if (k === 'found') continue;
      const vals = parsed.map((p) => p[k]).filter((v) => v != null && v !== '');
      const count = (v) => vals.filter((x) => x === v).length;
      out[k] = vals.length ? vals.reduce((best, v) => (count(v) > count(best) ? v : best)) : parsed[0][k];
    }
    if (out.serving && (/[^\w\s\/.,()&'%½¼¾⅓⅔-]/.test(out.serving) || !(/\d/.test(out.serving) && /[a-z]{3,}/i.test(out.serving)))) out.serving = ''; // "1 te (5m)", "1/3 fatpy ra »": noise
    if (out.carbs_g != null) { if (out.sugar_g > out.carbs_g) out.sugar_g = null; if (out.fiber_g > out.carbs_g) out.fiber_g = null; }
    if (out.added_sugar_g != null && !(out.added_sugar_g <= (out.sugar_g ?? Infinity))) out.added_sugar_g = null;
    if (out.fat_g != null && out.sat_fat_g > out.fat_g) out.sat_fat_g = null;
    out.found = ['kcal', 'fat_g', 'carbs_g', 'protein_g', 'sodium_mg'].filter((k) => out[k] != null).length;
    return out;
  }
  // The reader is chaotic on curved, shiny or light-on-dark labels: a number may read at one photo width and not at
  // 10% more or less. So the photo is read at many widths (scattered-text mode is quick), inverted for light print
  // on dark, plus line-by-line passes; mergeLabels keeps whatever any of them found.
  const EXTRA_PASSES = [1000, 1150, 1300, 1450, 1600, 1750, 1900].map((width) => ({ invert: true, psm: 11, width }))
    .concat([{ invert: true, psm: 6, width: 1300 }, { invert: true, psm: 6, width: 1650 }, { invert: true, psm: 6, width: 2000 }]);

  // A phone held flat over a package often saves the label sideways, which reads as crumbs. The label's own words tell which
  // way is up: plenty of them upright, none the other ways.
  const labelWords = (text) => (String(text).match(/serving|calorie|total|sodium|protein|carbohyd|cholest|sugar|fiber|daily|value/gi) || []).length;
  async function turned(file, quarters) {
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }), c = document.createElement('canvas'), side = quarters % 2;
    c.width = side ? bmp.height : bmp.width; c.height = side ? bmp.width : bmp.height;
    const g = c.getContext('2d');
    g.translate(c.width / 2, c.height / 2); g.rotate(quarters * Math.PI / 2); g.drawImage(bmp, -bmp.width / 2, -bmp.height / 2);
    return new File([await new Promise((res) => c.toBlob(res, 'image/jpeg', 0.92))], 'label.jpg', { type: 'image/jpeg' });
  }
  async function upright(file) {
    for (const q of [1, 3, 2]) {
      const f = await turned(file, q), [text] = await root.Receipt.readPasses(f, null, [{ invert: false, psm: 6, width: 1000 }]);
      if (labelWords(text) >= 4) return f;
    }
    return null;
  }

  // onTurn(file): the photo was sideways, and this is it upright.
  async function readLabel(file, onProgress, onTurn) {
    let text = await root.Receipt.readText(file, (p) => onProgress && onProgress(p * 0.4));
    if (labelWords(text) < 4) {
      const up = await upright(file).catch(() => null);
      if (up) { file = up; if (onTurn) onTurn(up); text = await root.Receipt.readText(up, (p) => onProgress && onProgress(0.2 + p * 0.2)); }
    }
    const first = parseLabel(text);
    if (first.found >= 5) return { text, ...first }; // a clear label: one reading is enough
    // Mostly read already: the line-by-line passes often fill the gaps, and the others (most of the wait) aren't needed.
    const lines = EXTRA_PASSES.filter((x) => x.psm === 6), rest = EXTRA_PASSES.filter((x) => x.psm !== 6), near = first.found >= 3;
    const byLine = await root.Receipt.readPasses(file, (p) => onProgress && onProgress(0.4 + p * 0.3), lines);
    const soon = mergeLabels([text, ...byLine]);
    if (near && soon.found >= 5) return soon;
    return mergeLabels([text, ...await root.Receipt.readPasses(file, (p) => onProgress && onProgress(0.7 + p * 0.3), rest), ...byLine]);
  }

  const api = { parseLabel, mergeLabels, readLabel, parseShot, readShot };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Label = api;
})(typeof window !== 'undefined' ? window : globalThis);
