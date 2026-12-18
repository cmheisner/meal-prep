// Grocery receipt -> item list, with no AI: Tesseract.js reads the text on the device
// (readReceipt), then plain rules pick out the bought lines (parseReceipt). Tuned on Giant receipts:
// "GNT LG WHITE EGGS 2.79 B", weight lines "2.31 lb @ 0.59 /lb", "2 @ 3.99" multiples, savings lines
// ending in "-". Also loads in Node (module.exports) so the parser can be tested on its own.
(function (root) {
  const OCR_URL = 'https://cdn.jsdelivr.net/npm/tesseract.js@7.0.0/dist/tesseract.min.js';

  // Lines that are never a product.
  const SKIP = /\b(SUB ?TOTAL|TOTAL|BALANCE|TAX|CHANGE|CASH|VISA|MASTER ?CARD|AMEX|DISCOVER|DEBIT|CREDIT|TEND|PAYMENT|APPROV|AUTH|ACCOUNT|ACCT|CARD|SAVINGS?|SAVED|YOU SAVE|BONUS|COUPON|DISCOUNT|PROMO|REWARD|POINTS|GAS ?PTS|FUEL|BAG FEE|BAGS?\b.*FEE|DEPOSIT|BOTTLE DEP|CRV|REFUND|VOID|RETURN|ITEMS? (SOLD|PURCHASED)|NUMBER OF ITEMS|STORE|CASHIER|REGISTER|TRANS|THANK|WWW|HTTP|\.COM|PHONE|MANAGER|PHARMACY|RX\b|SURVEY|RECEIPT|CUSTOMER|MEMBER|PRICE YOU PAY|REGULAR PRICE|ORIGINAL PRICE|SPECIAL|SALE PRICE|MFR|E-?CPN|DIGITAL|CHOICE CARD|FLEX ?REWARDS)\b/;
  // Department headers Giant prints above groups of items.
  const DEPTS = new Set(['GROCERY', 'PRODUCE', 'DAIRY', 'MEAT', 'MEATS', 'SEAFOOD', 'DELI', 'BAKERY', 'FROZEN',
    'FROZEN FOOD', 'FROZEN FOODS', 'GENERAL MERCHANDISE', 'HBC', 'HEALTH & BEAUTY', 'BEER & WINE', 'FLORAL',
    'NATURAL/ORGANIC', 'NATURAL FOODS', 'PREPARED FOODS', 'SPECIALTY CHEESE', 'BULK', 'SNACKS', 'BEVERAGES',
    'HOUSEHOLD', 'PET', 'BABY', 'MISC', 'MISCELLANEOUS', 'DAIRY/FROZEN', 'MEAT/SEAFOOD']);

  // Receipt shorthand -> plain words. Brand prefixes (GNT = Giant brand) map to ''.
  const ABBR = {
    GNT: '', GIANT: '', NP: 'organic', 'NAT PROM': 'organic', NATPROM: 'organic', NTR: '', TASTE: '', FRESH: 'fresh',
    ORG: 'organic', ORGN: 'organic', ORGANC: 'organic', BNLS: 'boneless', BNLESS: 'boneless', SKNLS: 'skinless',
    SKLS: 'skinless', 'B/S': 'boneless skinless', BS: 'boneless skinless', CHKN: 'chicken', CHK: 'chicken', CKN: 'chicken', CHIX: 'chicken',
    BRST: 'breast', BRS: 'breast', BRSTS: 'breasts', THGH: 'thigh', THGHS: 'thighs', THG: 'thigh', DRMSTK: 'drumsticks',
    GRND: 'ground', GRD: 'ground', GR: 'ground', BF: 'beef', BEF: 'beef', TKY: 'turkey', TRKY: 'turkey', TURK: 'turkey',
    PRK: 'pork', PK: 'pork', CHP: 'chops', CHPS: 'chops', SAUS: 'sausage', SSG: 'sausage', SLMN: 'salmon', SHRMP: 'shrimp',
    LG: 'large', LRG: 'large', MED: 'medium', SM: 'small', SML: 'small', XL: 'extra large', JUMBO: 'jumbo',
    WHT: 'white', WH: 'white', BRN: 'brown', GRN: 'green', RD: 'red', YLW: 'yellow', YEL: 'yellow',
    EGG: 'eggs', EGGS: 'eggs', MLK: 'milk', BTR: 'butter', BTTR: 'butter', CHS: 'cheese', CHSE: 'cheese', CHEES: 'cheese',
    SHRD: 'shredded', SHRED: 'shredded', SHR: 'shredded', SLCD: 'sliced', SLC: 'sliced', SL: 'sliced', CHDR: 'cheddar', CHED: 'cheddar',
    MOZZ: 'mozzarella', MOZ: 'mozzarella', PARM: 'parmesan', AMER: 'american', SWS: 'swiss', CRM: 'cream', CRMR: 'creamer',
    SR: 'sour', SOUR: 'sour', YGRT: 'yogurt', YOG: 'yogurt', YGT: 'yogurt', GRK: 'greek', HVY: 'heavy', WHPG: 'whipping',
    '2%': '2%', SKM: 'skim', WHL: 'whole', 'RF': 'reduced fat', LF: 'low fat', FF: 'fat free', NF: 'nonfat',
    VEG: 'vegetable', VEGS: 'vegetables', VGTBL: 'vegetable', FRZ: 'frozen', FRZN: 'frozen', FZ: 'frozen',
    BNS: 'beans', BN: 'beans', BLK: 'black', KDNY: 'kidney', PNTO: 'pinto', GRBNZ: 'garbanzo', CHKPEA: 'chickpeas',
    TOM: 'tomatoes', TOMS: 'tomatoes', TMT: 'tomato', TMTO: 'tomato', TOMATO: 'tomatoes', DCD: 'diced', DICED: 'diced', CRSHD: 'crushed',
    SCE: 'sauce', SAU: 'sauce', SAUC: 'sauce', PST: 'paste', PSTA: 'pasta', SPAG: 'spaghetti', SPGH: 'spaghetti', PNNE: 'penne',
    NDL: 'noodles', NDLS: 'noodles', RCE: 'rice', RICE: 'rice', BRWN: 'brown', JSMN: 'jasmine', BSMTI: 'basmati',
    BRD: 'bread', BRED: 'bread', WW: 'whole wheat', WHT_: 'wheat', TORT: 'tortillas', TORTL: 'tortillas', TRTLA: 'tortillas', BGL: 'bagels', BUNS: 'buns',
    PB: 'peanut butter', PNUT: 'peanut', PNT: 'peanut', JLY: 'jelly', OLV: 'olive', OIL: 'oil', VIN: 'vinegar', VNGR: 'vinegar',
    SPNCH: 'spinach', SPIN: 'spinach', BROC: 'broccoli', BRCLI: 'broccoli', BRCL: 'broccoli', CAUL: 'cauliflower', CRRT: 'carrots', CRT: 'carrots', CARR: 'carrots',
    CEL: 'celery', CLRY: 'celery', ONN: 'onion', ONIO: 'onion', ONS: 'onions', GRLC: 'garlic', GRL: 'garlic', PEPP: 'peppers', PPR: 'pepper', PPRS: 'peppers',
    POT: 'potatoes', POTS: 'potatoes', POTA: 'potatoes', PTTO: 'potato', SWT: 'sweet', LTTC: 'lettuce', LETT: 'lettuce', ROM: 'romaine', ROMN: 'romaine',
    CUC: 'cucumber', CUKE: 'cucumber', AVO: 'avocado', AVOC: 'avocados', BAN: 'bananas', BANS: 'bananas', BNNA: 'bananas', APPL: 'apples', APL: 'apples',
    STRAWB: 'strawberries', STRWB: 'strawberries', STRBRY: 'strawberries', BLUEB: 'blueberries', BLBRY: 'blueberries', RASPB: 'raspberries',
    LMN: 'lemon', LIM: 'lime', ORNG: 'orange', OJ: 'orange juice', JC: 'juice', JCE: 'juice', JUC: 'juice', GRP: 'grapes', GRPS: 'grapes',
    MUSH: 'mushrooms', MSHRM: 'mushrooms', MSHRMS: 'mushrooms', CRN: 'corn', PEAS: 'peas', GRNBN: 'green beans',
    CRL: 'cereal', CER: 'cereal', OATS: 'oats', OATML: 'oatmeal', GRAN: 'granola', CRKR: 'crackers', CRKRS: 'crackers', CHPS_: 'chips',
    SNK: 'snack', BAR: 'bars', BARS: 'bars', CKY: 'cookies', CKIE: 'cookies', COOK: 'cookies', CHOC: 'chocolate', CHOCO: 'chocolate',
    SGR: 'sugar', SUG: 'sugar', FLR: 'flour', FLOR: 'flour', AP: 'all-purpose', BKG: 'baking', SDA: 'soda', PWD: 'powder', PWDR: 'powder',
    SLT: 'salt', SPC: 'spice', CINN: 'cinnamon', VAN: 'vanilla', VNLA: 'vanilla', HNY: 'honey', SYR: 'syrup', SYRP: 'syrup',
    KETCH: 'ketchup', KTCHP: 'ketchup', MUST: 'mustard', MSTRD: 'mustard', MAYO: 'mayonnaise', DRSG: 'dressing', DRS: 'dressing', RNCH: 'ranch',
    SLSA: 'salsa', HUMM: 'hummus', HMMS: 'hummus', BRTH: 'broth', BRT: 'broth', STK: 'stock', SOUP: 'soup', CND: 'canned',
    WTR: 'water', SPRKLG: 'sparkling', SPRK: 'sparkling', CFE: 'coffee', COF: 'coffee', COFF: 'coffee', GRND_: 'ground',
    BCN: 'bacon', HM: 'ham', TKYBRST: 'turkey breast', DLI: 'deli', HOTDG: 'hot dogs', FRNKS: 'franks', MEATBL: 'meatballs',
    PIZ: 'pizza', PIZZ: 'pizza', ICE: 'ice', ICECRM: 'ice cream', 'ICE CRM': 'ice cream', WFL: 'waffles', WAFF: 'waffles',
    W: 'with', 'W/': 'with', '&': 'and', PKG: '', PK_: '', CT: '', EA: '', OZ: '', LB: '', BTL: '', CN: '', BX: '', BG: '', BAG: '', JAR: '', CAN: '',
  };
  // Size/count tokens to drop from names: 16OZ, 12CT, 1GAL, 2LB, 6PK, 32 FL.
  const SIZE = /^\d+(\.\d+)?(OZ|FZ|FL|CT|PK|LB|LBS|GAL|QT|PT|L|ML|G|KG|Z|EA|DZ|PC)?$/;

  // Grocery words for fixing misread letters ("HUNEY" -> honey, "FANN" -> flank) and finishing names the
  // receipt cut short ("TUR" -> turkey, "CHEE" -> cheese). Order matters for ties: earlier wins.
  const VOCAB = ('steak flank chuck ground beef chicken boneless skinless breast breasts tenders thigh thighs wings drumsticks '
    + 'turkey honey maple pork chops loin tenderloin bacon ham sausage kielbasa bratwurst hot dogs franks salami pepperoni '
    + 'prosciutto jerky ribs brisket roast sirloin ribeye strip porterhouse filet mignon veal lamb meatballs burgers patties '
    + 'salmon shrimp tilapia cod tuna crab scallops fish fillet deli cooper sharp american swiss cheddar provolone mozzarella '
    + 'parmesan muenster pepperjack colby havarti gouda brie feta ricotta cottage cheese cream sour butter milk eggs yogurt '
    + 'greek creamer heavy whipping half louisiana cajun smoked hickory mesquite garlic pepper peppered black italian sweet '
    + 'mild spicy buffalo barbecue teriyaki lemon herb roasted rotisserie oven baked glazed honeycrisp apples bananas oranges '
    + 'lemons limes grapes strawberries blueberries raspberries blackberries pineapple watermelon cantaloupe peaches pears '
    + 'avocado avocados tomato tomatoes potatoes onions onion carrots celery broccoli cauliflower spinach lettuce romaine '
    + 'kale cabbage cucumber cucumbers peppers mushrooms zucchini squash corn peas beans green asparagus ginger cilantro '
    + 'parsley basil bread rolls buns bagels tortillas english muffins rice pasta spaghetti penne macaroni noodles flour '
    + 'sugar salt oil olive vinegar sauce salsa ketchup mustard mayonnaise dressing ranch soup broth stock kidney pinto '
    + 'chickpeas peanut almond jelly jam syrup cereal oats oatmeal granola crackers chips pretzels popcorn cookies '
    + 'chocolate coffee tea juice water soda sparkling seltzer frozen pizza ice waffles fries vegetables large white brown '
    + 'wheat whole grain organic fresh sliced shredded diced crushed chopped boneless thick thin cut lean extra natural '
    + 'unsalted salted plain vanilla strawberry original classic family pack value').split(' ');
  const VSET = new Set(VOCAB);
  function dist(a, b) { // edit distance
    const d = Array.from({ length: a.length + 1 }, (_, i) => [i]);
    for (let j = 1; j <= b.length; j++) d[0][j] = j;
    for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++)
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    return d[a.length][b.length];
  }
  function fixWord(w, last) {
    if (VSET.has(w) || w.length < 2) return w;
    if (last) { const f = VOCAB.find((v) => v.startsWith(w) && v.length > w.length); if (f) return f; } // cut short
    if (w.length < 4) return w;
    // One letter off, or two when the first letter agrees (OCR rarely gets every letter of a word wrong).
    let best = null, bd = 3;
    for (const v of VOCAB) {
      if (Math.abs(v.length - w.length) > 2) continue;
      const x = dist(w, v);
      if (x < bd && (x <= 1 || (v[0] === w[0] && w.length >= 4))) { bd = x; best = v; }
    }
    // Lost its first letters ("CKEN"), maybe with one misread in their place ("JCKEN").
    const tail = VOCAB.find((v) => v.endsWith(w) && v.length - w.length <= 3)
      || (w.length >= 5 && VOCAB.find((v) => v.endsWith(w.slice(1)) && v.length - w.length <= 3));
    if (tail) return tail;
    if (best) return best;
    if (last && w.length >= 4) { const f = VOCAB.find((v) => v.startsWith(w.slice(0, -1)) && v.length > w.length); if (f) return f; }
    return w;
  }

  const money = (s) => Number(String(s).replace(',', '.'));
  // The name part of an item line: before the item code / price, without leading codes and stray marks.
  function nameOf(line) {
    const t = line.split(' ');
    const cut = t.findIndex((x, i) => i > 0 && (/^\d{4,}$/.test(x) || /^\$?\d+[.,]\d{2}$/.test(x)));
    let n = (cut > 0 ? t.slice(0, cut) : t);
    while (n.length && /^[^A-Za-z]*$/.test(n[0])) n.shift();             // leading item code or OCR crumbs
    while (n.length > 1 && (/^[^A-Za-z]*$/.test(n[n.length - 1]) || /^[A-Za-z]$/.test(n[n.length - 1]))) n.pop(); // price, tax flag
    return n.join(' ');
  }
  function cleanName(raw) {
    let s = ' ' + raw.toUpperCase().replace(/[^A-Z0-9%&/'. -]/g, ' ').replace(/\s+/g, ' ') + ' ';
    // two-word shorthands first
    for (const k of Object.keys(ABBR)) if (k.includes(' ')) s = s.replace(new RegExp(' ' + k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ' ', 'g'), ' ' + ABBR[k] + ' ');
    const toks = s.trim().split(' ').filter(Boolean);
    const words = toks.flatMap((w, i) => {
      if (SIZE.test(w) || /^\d+\/\d+$/.test(w) || /^[.'/-]+$/.test(w)) return [];
      const key = w.replace(/[.']+$/, '').replace(/^[.'/-]+/, '');
      if (Object.prototype.hasOwnProperty.call(ABBR, key)) return ABBR[key] ? [ABBR[key]] : [];
      if (/^\d/.test(w) && !/%$/.test(w)) return []; // stray numbers / item codes
      const lw = key.toLowerCase().replace(/[^a-z%&'-]/g, '').replace(/^[^a-z0-9]+/, '');
      const last = i === toks.length - 1;
      if (lw.length < 2 || (lw.length < 3 && !last && !VSET.has(lw))) return []; // OCR crumbs ("&NN")
      return [fixWord(lw, last)];
    });
    const out = [];
    for (const w of words) if (!out.includes(w)) out.push(w);
    return out.join(' ').replace(/\s+/g, ' ').trim();
  }

  function parseDate(text) {
    const m = text.match(/\b(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d{2})\b/);
    if (!m) return '';
    let [, mo, d, y] = m.map(Number);
    if (y < 100) y += 2000;
    if (mo < 1 || mo > 12 || d < 1 || d > 31 || y < 2000) return '';
    return `${y}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
  }

  const TOTALS = /\b(SUB ?TOTAL|SUB ?\/ ?T|SUBTTL|S\/?TTL|TTL|TOTAL|TOTA|BALANCE|BAL DUE|AMOUNT DUE)/;
  function parseReceipt(text) {
    const lines = text.split(/\r?\n/).map((l) => l.replace(/[|_~`“”‘’"«»¢©®{}\[\]]/g, ' ').replace(/\s+/g, ' ').trim()).filter(Boolean);
    // Items sit between the header (store, address, date/time line) and the totals.
    let start = lines.findIndex((l, i) => i < lines.length * 0.6 && (/\d{1,2}[/-]\d{1,2}[/-]\d{2}/.test(l) || /\d{1,2}[:.]\d{2} ?[AP]M/i.test(l)));
    start = start < 0 ? 0 : start + 1;
    while (start < lines.length && !/[A-Za-z]{3}/.test(lines[start])) start++;
    // Without a date line, the first line that looks like an item (name + price or code) starts them.
    if (start === 0) { const f = lines.findIndex((l) => /[A-Za-z]{3}.*\s(\d{4,}|\$?\d+[.,]\d{2})\b/.test(l)); if (f > 0) start = f; }
    const items = [];
    let pending = null; // a name line with no price yet (weighed produce: price comes on the next line)
    let mult = '';      // "2 @ 3.99" seen before its item line
    const add = (name, qty, raw) => {
      const n = cleanName(nameOf(name));
      if (n && /[a-z]{3}/.test(n)) items.push({ name: n, qty, raw });
      return n;
    };
    for (const line of lines.slice(start)) {
      const U = line.toUpperCase();
      if (TOTALS.test(U) && !/[A-Z]{3,}.*\s\d{4,}\s/.test(U)) { if (items.length) break; else continue; } // items are above the totals
      const weight = U.match(/(\d+[.,]\d+)\s*(LB|LBS|KG)\b\s*@/);
      if (weight) {
        const q = `${money(weight[1])} ${weight[2].toLowerCase().replace('lbs', 'lb')}`;
        const before = line.slice(0, weight.index).trim();
        if (/[A-Za-z]{3}/.test(before)) add(before, q, line);
        else if (pending) add(pending, q, pending + ' / ' + line);
        else if (items.length && !items[items.length - 1].qty) items[items.length - 1].qty = q;
        pending = null; continue;
      }
      const multi = U.match(/^(\d+)\s*@\s*\$?\d/) || U.match(/\b(\d+)\s*@\s*\$?\d+[.,]\d{2}/);
      if (multi && !/[A-Z]{3}/.test(U.slice(0, multi.index))) {
        // "2 @ 3.99   7.98": the line total is on it, so it belongs to the name above; a bare
        // "2 @ 3.99" comes before its item.
        const n = Number(multi[1]), total = /\d[.,]\d{2}.*\s\$?\d+[.,]\d{2}\s*[A-Z*]{0,2}$/.test(U);
        if (pending) { add(pending, String(n), pending + ' / ' + line); pending = null; }
        else if (total && items.length && !items[items.length - 1].qty && items[items.length - 1].multiOk) items[items.length - 1].qty = String(n);
        else mult = String(n);
        continue;
      }
      if (/\d-\s*[A-Z]{0,2}$/.test(U) || /^-/.test(U)) { pending = null; continue; } // savings / refunds
      if (SKIP.test(U) || !/[A-Z]{3}/.test(U)) { pending = null; continue; }
      if (DEPTS.has(U.replace(/[^A-Z/& ]/g, '').trim())) { pending = null; continue; }
      const priced = /\s\$?\d{1,4}[.,]\d{2}\s*[A-Z*#]{0,3}$/.test(U), coded = /[A-Z]{2,}.*\s\d{4,}(\s|$)/.test(U);
      if (priced || coded || start > 0) {
        if (add(line, mult, line) && items.length) items[items.length - 1].multiOk = !mult;
        mult = ''; pending = null; continue;
      }
      // A product name on its own line (price on the next). Ignore short junk and header text.
      pending = /^[A-Z0-9 %&/'.-]{4,}$/.test(U) && !/\d{3,}/.test(U) ? line : null;
    }
    // Same product twice on a receipt (scanned two at a time): one row with the count added up.
    const merged = [];
    for (const it of items) {
      delete it.multiOk;
      const same = merged.find((m) => m.name === it.name);
      if (same && /^\d*$/.test(same.qty) && /^\d*$/.test(it.qty)) same.qty = String((Number(same.qty) || 1) + (Number(it.qty) || 1));
      else merged.push(it);
    }
    return { date: parseDate(text), items: merged };
  }

  // Browser: load Tesseract.js once (from the CDN, ~3 MB the first time, then cached) and read the image.
  let loading = null;
  function loadOcr() {
    if (root.Tesseract) return Promise.resolve(root.Tesseract);
    loading = loading || new Promise((res, rej) => {
      const s = document.createElement('script');
      s.src = OCR_URL; s.onload = () => res(root.Tesseract);
      s.onerror = () => { loading = null; rej(new Error('Couldn\'t load the text reader. Check the internet connection.')); };
      document.head.appendChild(s);
    });
    return loading;
  }
  // Black text on white, in place on RGBA pixels. Each pixel is compared with the average of the
  // area around it (adaptive threshold), so a shadow across the paper or a dark table behind it
  // turns white instead of into black blobs that the reader takes for letters.
  function binarize(px, w, h, k = 0.15) {
    const gray = new Float64Array(w * h);
    let total = 0;
    for (let i = 0; i < w * h; i++) total += gray[i] = 0.299 * px[i * 4] + 0.587 * px[i * 4 + 1] + 0.114 * px[i * 4 + 2];
    if (total / (w * h) < 110) for (let i = 0; i < w * h; i++) gray[i] = 255 - gray[i]; // dark mode: light text on dark
    const sum = new Float64Array((w + 1) * (h + 1)); // integral image
    for (let y = 0; y < h; y++) {
      let row = 0;
      for (let x = 0; x < w; x++) { row += gray[y * w + x]; sum[(y + 1) * (w + 1) + x + 1] = sum[y * (w + 1) + x + 1] + row; }
    }
    const r = Math.max(8, Math.round(Math.min(w, h) / 40));
    for (let y = 0; y < h; y++) {
      const y0 = Math.max(0, y - r), y1 = Math.min(h, y + r + 1);
      for (let x = 0; x < w; x++) {
        const x0 = Math.max(0, x - r), x1 = Math.min(w, x + r + 1);
        const mean = (sum[y1 * (w + 1) + x1] - sum[y0 * (w + 1) + x1] - sum[y1 * (w + 1) + x0] + sum[y0 * (w + 1) + x0]) / ((x1 - x0) * (y1 - y0));
        const v = gray[y * w + x] < mean * (1 - k) ? 0 : 255, i = (y * w + x) * 4;
        px[i] = px[i + 1] = px[i + 2] = v; px[i + 3] = 255;
      }
    }
  }
  // Scaled so letters are ~30 px tall (Tesseract's sweet spot), then black and white.
  async function prepImage(file) {
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' });
    const k = Math.min(2, bmp.width < 1400 ? 1400 / bmp.width : bmp.width > 2400 ? 2400 / bmp.width : 1);
    const c = document.createElement('canvas');
    c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    const g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(bmp, 0, 0, c.width, c.height);
    const d = g.getImageData(0, 0, c.width, c.height);
    binarize(d.data, c.width, c.height);
    g.putImageData(d, 0, 0);
    return c;
  }
  // A written list (Google Keep, a spreadsheet, notes app) -> one item per line, in the grocery
  // Paste format ("Chicken breasts, 2 lb"). Checkboxes, bullets, numbering, spreadsheet row numbers
  // and app buttons are dropped; Keep's ticked-off section ("3 checked items") ends the list.
  // A misread grocery word one letter off ("Mik" -> milk, "oll" -> oil); anything else is left as written.
  function near(w) {
    if (VSET.has(w) || w.length < 3) return null;
    const hits = VOCAB.filter((v) => Math.abs(v.length - w.length) <= 1 && v[0] === w[0] && dist(w, v) === 1);
    return hits.length === 1 ? hits[0] : null;
  }
  function parseList(text) {
    const UI = /^(\+?\s*(list )?item|add item|checked items?|\d+ checked items?|edited\b.*|reminder|labels?|share|untitled|title|note|search|done|undo|redo|more|keep|google keep|items?|qty|quantity|amount|name|groceries|grocery list|shopping list|to buy|item\s+(qty|quantity|amount)|[A-Z](\s+[A-Z])+)$/i;
    let lines = text.split(/\r?\n/).map((l) => l.replace(/[|_~`“”"«»©®{}\[\]☐☑☒□■●•◦▪▫✓✔✗✘⬜◯○◻]/g, '  ').replace(/\t/g, '  ').trimEnd()).filter((l) => l.trim());
    const end = lines.findIndex((l) => /\bchecked items?\b|^completed\b/i.test(l.trim()));
    if (end >= 0) lines = lines.slice(0, end);
    // Spreadsheet row numbers: most lines start with a run of increasing numbers.
    const nums = lines.map((l) => (l.trim().match(/^(\d{1,3})\s+[A-Za-z]/) || [])[1]).filter(Boolean).map(Number);
    const rowNums = nums.length >= 3 && nums.length >= lines.length * 0.6 && nums.every((n, i) => i === 0 || n > nums[i - 1]);
    const out = [];
    for (let l of lines) {
      l = l.trim();
      if (/^\d{1,2}[:.]\d{2}\b/.test(l) || (/\d+%$/.test(l) && !/[A-Za-z]{3}/.test(l.replace(/\b(LTE|VoLTE|Wi-?Fi)\b/gi, '')))) continue; // phone status bar
      if (rowNums) l = l.replace(/^\d{1,3}\s+/, '');
      l = l.replace(/^([-*+>~=]+|\d{1,3}[.)]|[oO0@®©JIlLUD]\]?\s+(?=\S{2}))\s*/, ''); // bullet, "1.", a checkbox read as "O" / "[J]"
      l = l.replace(/\b(\d+(?:[.,]\d+)?)\s*[Il1|]b(s?)\b/g, '$1 lb$2').replace(/\b[Il]b(s?)\b/g, 'lb$1')  // "2 Ib", "21b"
        .replace(/[A-Za-z]{3,}/g, (w) => { const f = near(w.toLowerCase()); return f ? (w[0] === w[0].toUpperCase() ? f[0].toUpperCase() + f.slice(1) : f) : w; });
      if (!/[A-Za-z]{2}/.test(l) || UI.test(l.trim())) continue;
      // Spreadsheet columns or tabs: "Eggs      12" -> "Eggs, 12" (2nd cell kept only if it's an amount).
      const cells = l.split(/\s{2,}/).map((c) => c.trim()).filter(Boolean);
      let line = cells[0].replace(/\s+/g, ' ');
      const q = cells.slice(1).find((c) => /^(\d|a |an |one |two |few |half |dozen)/i.test(c) && c.length <= 20);
      if (q && !line.includes(',')) line += ', ' + q;
      line = line.replace(/[.;:]+$/, '').trim();
      if (line.length >= 2 && !out.some((o) => o.toLowerCase() === line.toLowerCase())) out.push(line);
    }
    return out;
  }

  async function readText(file, onProgress) {
    const T = await loadOcr();
    const img = await prepImage(file).catch(() => file);
    const worker = await T.createWorker('eng', 1, {
      logger: (m) => { if (onProgress && m.status === 'recognizing text') onProgress(m.progress); },
    });
    try {
      await worker.setParameters({ preserve_interword_spaces: '1', tessedit_pageseg_mode: '4' });
      return (await worker.recognize(img)).data.text;
    } finally { worker.terminate(); }
  }
  // Hard photos (a panel on curved glass, light print on a dark label) come out differently with each setting, so
  // the caller reads the whole photo several ways and merges what each one found. passes = [{ invert, psm, width }].
  // Each pass has its own width: the reader is touchy about size (calories read at one width and vanished at 10% less).
  // Returns the texts.
  async function readPasses(file, onProgress, passes) {
    const T = await loadOcr();
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' });
    const worker = await T.createWorker('eng', 1);
    const texts = [];
    try {
      for (let i = 0; i < passes.length; i++) {
        const { invert, psm, width } = passes[i], k = width / bmp.width;
        const c = document.createElement('canvas');
        c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
        const g = c.getContext('2d', { willReadFrequently: true });
        g.drawImage(bmp, 0, 0, c.width, c.height);
        if (invert) {
          const d = g.getImageData(0, 0, c.width, c.height);
          for (let j = 0; j < d.data.length; j += 4) { d.data[j] = 255 - d.data[j]; d.data[j + 1] = 255 - d.data[j + 1]; d.data[j + 2] = 255 - d.data[j + 2]; }
          g.putImageData(d, 0, 0);
        }
        await worker.setParameters({ preserve_interword_spaces: '1', tessedit_pageseg_mode: String(psm) });
        texts.push((await worker.recognize(c)).data.text);
        if (onProgress) onProgress((i + 1) / passes.length);
      }
    } finally { worker.terminate(); }
    return texts;
  }
  async function readList(file, onProgress) { return parseList(await readText(file, onProgress)); }

  async function readReceipt(file, onProgress) {
    const text = await readText(file, onProgress);
    return { text, ...parseReceipt(text) };
  }
  const api = { parseReceipt, parseList, cleanName, parseDate, readReceipt, readText, readPasses, readList, binarize };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Receipt = api;
})(typeof window !== 'undefined' ? window : globalThis);
