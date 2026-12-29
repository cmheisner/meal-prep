// Grocery receipt -> item list, with no AI: Tesseract.js reads the text on the device
// (readReceipt), then plain rules pick out the bought lines (parseReceipt). Tuned on Giant receipts:
// "GNT LG WHITE EGGS 2.79 B", weight lines "2.31 lb @ 0.59 /lb", "2 @ 3.99" multiples, savings lines
// ending in "-". Also co-op style receipts with the code first and squashed names that wrap:
// "813267020007  A2MilkWhole59oz  9.98 E" / "2 @ 4.99" (after its item) / "Reg. Price:6.99 You Saved:3.00".
// Also loads in Node (module.exports) so the parser can be tested on its own.
(function (root) {
  const OCR_URL = 'https://cdn.jsdelivr.net/npm/tesseract.js@7.0.0/dist/tesseract.min.js';

  // Lines that are never a product.
  const SKIP = /\b(SUB ?TOTAL|TOTAL|BALANCE|TAX|CHANGE|CASH|VISA|MASTER ?CARD|AMEX|DISCOVER|DEBIT|CREDIT|TEND|PAYMENT|APPROV|AUTH|ACCOUNT|ACCT|CARD|SAVINGS?|SAVED|YOU SAVE|BONUS|COUPON|DISCOUNT|PROMO|REWARD|POINTS|GAS ?PTS|FUEL|BAG FEE|BAGS?\b.*FEE|DEPOSIT|BOTTLE DEP|CRV|REFUND|VOID|RETURN|ITEMS? (SOLD|PURCHASED)|NUMBER OF ITEMS|STORE|CASHIER|REGISTER|TRANS|THANK|WWW|HTTP|\.COM|PHONE|MANAGER|PHARMACY|RX\b|SURVEY|RECEIPT|CUSTOMER|MEMBER|PRICE YOU PAY|REGULAR PRICE|ORIGINAL PRICE|SPECIAL|SALE PRICE|MFR|E-?CPN|DIGITAL|CHOICE CARD|FLEX ?REWARDS)\b/;
  // Department headers Giant prints above groups of items.
  const DEPTS = new Set(['GROCERY', 'PRODUCE', 'DAIRY', 'MEAT', 'MEATS', 'SEAFOOD', 'DELI', 'BAKERY', 'FROZEN',
    'FROZEN FOOD', 'FROZEN FOODS', 'GENERAL MERCHANDISE', 'HBC', 'HEALTH & BEAUTY', 'BEER & WINE', 'FLORAL',
    'NATURAL/ORGANIC', 'NATURAL FOODS', 'PREPARED FOODS', 'SPECIALTY CHEESE', 'BULK', 'SNACKS', 'BEVERAGES',
    'HOUSEHOLD', 'PET', 'BABY', 'MISC', 'MISCELLANEOUS', 'DAIRY/FROZEN', 'MEAT/SEAFOOD', 'BAKE SHOP', 'CHEESE SHOP',
    'DELI SHOP', 'MEAT SHOP', 'COFFEE SHOP']);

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
    CRL: 'cereal', CER: 'cereal', CERL: 'cereal', OATS: 'oats', OATML: 'oatmeal', GRAN: 'granola', CRKR: 'crackers', CRKRS: 'crackers', CHPS_: 'chips',
    SNK: 'snack', BAR: 'bars', BARS: 'bars', CKY: 'cookies', CKIE: 'cookies', COOK: 'cookies', CHOC: 'chocolate', CHOCO: 'chocolate',
    SGR: 'sugar', SUG: 'sugar', FLR: 'flour', FLOR: 'flour', AP: 'all-purpose', BKG: 'baking', SDA: 'soda', PWD: 'powder', PWDR: 'powder',
    SLT: 'salt', SPC: 'spice', CINN: 'cinnamon', VAN: 'vanilla', VNLA: 'vanilla', HNY: 'honey', SYR: 'syrup', SYRP: 'syrup',
    KETCH: 'ketchup', KTCHP: 'ketchup', MUST: 'mustard', MSTRD: 'mustard', MAYO: 'mayonnaise', DRSG: 'dressing', DRS: 'dressing', RNCH: 'ranch',
    SLSA: 'salsa', HUMM: 'hummus', HMMS: 'hummus', BRTH: 'broth', BRT: 'broth', STK: 'stock', SOUP: 'soup', CND: 'canned',
    WTR: 'water', SPRKLG: 'sparkling', SPRK: 'sparkling', CFE: 'coffee', COF: 'coffee', COFF: 'coffee', GRND_: 'ground',
    BCN: 'bacon', HM: 'ham', TKYBRST: 'turkey breast', DLI: 'deli', HOTDG: 'hot dogs', FRNKS: 'franks', MEATBL: 'meatballs',
    PIZ: 'pizza', PIZZ: 'pizza', ICE: 'ice', ICECRM: 'ice cream', 'ICE CRM': 'ice cream', WFL: 'waffles', WAFF: 'waffles',
    OG: 'organic', DK: 'dark', MXD: 'mixed', BRY: 'berry', BRRY: 'berry', BTTRMLK: 'buttermilk', BTRMLK: 'buttermilk',
    SHPHRD: 'shepherd', SLTD: 'salted', UNSLTD: 'unsalted', FD: 'freeze-dried', HIM: 'himalayan', BULK: '',
    SMKD: 'smoked', CLSC: 'classic', STRSS: 'stress', LAV: 'lavender', RSTD: 'roasted', FRSTED: 'frosted', STRWBRY: 'strawberry',
    SRDOUGH: 'sourdough', SSLT: 'sea salt', 'POT CHIPS': 'potato chips', SYGRT: 'yogurt', PLT: 'planet', DAR: 'dark', GARBANZ: 'garbanzo',
    BACN: 'bacon', CHRY: 'cherry', SMKHS: 'smokehouse', CNLA: 'canola', EVOO: 'extra virgin olive oil', SPGSCE: 'spaghetti sauce', HTSC: 'hot sauce',
    'BLDY MRY': 'bloody mary', PZZ: 'pizza', SPBF: 'spicy beef', JASMT: 'jasmati rice', JASM: 'jasmine', 'RC SLCT': 'riceselect', 'SAN GR': 'san giorgio', SPG: 'spaghetti',
    A2: 'a2', MRY: 'mary', BLDY: 'bloody', PZ2: 'pizza', P2Z: 'pizza', ENG: 'english', P22: 'pizza', PZ2Z: 'pizza', 'N PATH': "nature's path", 'BACK TO NAT': 'back to nature', HC: '', MERC: 'mercury',
    HLMNS: 'hellmanns', PRGO: 'prego', CRPLLI: 'carapelli', NSCF: 'nescafe', 'GL ES': 'gold espresso', NSN: 'nissin', SMYNG: 'samyang', 'TACO RAM': 'taco ramen',
    FRSK: 'friskies cat food', SCTBRT: 'scotch brite', ELLO: 'ellios', CNTNA: 'cantina', STYL: 'style', SALAME: 'salami', 'SS CHIP': 'sea salt chips',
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
    + 'unsalted salted plain vanilla strawberry original classic family pack value espresso berry mixed flapjack '
    + 'pancake mix flavor extract navel sticks buttermilk dried dark flat flatbread multigrain pink himalayan nature back sockeye '
    + 'sourdough jalapeno garbanzo brioche venison skipjack').split(' ');
  // Known as they are, but never what another word is corrected to: too short or too close to other groceries
  // ("Mint" is not a misread "mini", nor "Mayo" "maya").
  const ASIS = ('smoked potato chocolate covered cherries cherry bears gummy tart tarts berries mini medley melon melons yellow red gala hass '
    + 'stick maple cider half gallon fire veggies san fran donut donuts truffle truffles goat salami sponge blue maya hive baker street '
    + 'bun cream cookie tomato honey tea path wild siete taco tacos pate bell dog apple low chana circle mint hash five date dates '
    + 'curry gum lime plate plates paste mild').split(' ');
  const VSET = new Set([...VOCAB, ...ASIS]);
  const KNOWN = new Set(Object.values(ABBR).join(' ').split(' ')); // what shorthand turns into
  // Misread shorthand one letter off ("CHAC" -> CHOC): same length and first letter, one key only.
  const AKEYS = Object.keys(ABBR).filter((k) => /^[A-Z]{4,}$/.test(k));
  function abbrNear(w) {
    const hits = AKEYS.filter((k) => k.length === w.length && k[0] === w[0] && dist(w, k) === 1);
    return hits.length === 1 ? ABBR[hits[0]] : null;
  }
  // ---- the package size in a name, in either style: "A2MilkWhole59oz", "HotDogBun6pk", "Apples Gala 3lb", "HalfGallon",
  // "EVOO16.9Z", "SPONGE 6C", "EGGS LG 18CT", "2LB CARROTS". -> { rest: the name without it, size: "59 oz" / "6 ct" / "0.5 gallon"
  // / "12x12 oz" (a 12-pack of 12 oz) or '', vague: a digit of it was read as a letter }.
  const UNIT_OF = { OZ: 'oz', Z: 'oz', FZ: 'fl oz', FL: 'fl oz', FLOZ: 'fl oz', LB: 'lb', LBS: 'lb', KG: 'kg', G: 'g', ML: 'ml', L: 'l',
    CT: 'ct', CNT: 'ct', C: 'ct', PC: 'ct', PK: 'pk', DZ: 'dozen', DOZ: 'dozen', DOZEN: 'dozen', GAL: 'gallon', GALLON: 'gallon',
    QT: 'quart', QUART: 'quart', PT: 'pint', PINT: 'pint' };
  const MOST = { oz: 300, 'fl oz': 300, lb: 50, kg: 25, g: 5000, ml: 5000, l: 20, ct: 300, pk: 60, dozen: 10, gallon: 5, quart: 20, pint: 20 };
  // Mixed case: at the end of the name. A digit there may be read as a letter ("S90z" = 59 oz, "Boz" = 8 oz, "latboz", "Bunbpk").
  const END_SOFT = /[\s,]*((?:[\dSBbh.]*\d[\dSBbh.]*|[SBbh]))\s?([oO0][zZ]|pk|ct)\.?$/;
  const END_FIRM = /[\s,]*(\d{0,4}[.,]\d{1,2}|\d{1,4})\s?(fl ?oz|FL ?OZ|lbs?|LBS?|pc|kg|KG|g|ml|ML|L|qt|QT|pt|PT|dz|OZ|PK|CT)\.?(?:\s[A-Z]{1,2})?$/;
  const GALLON = /(Half|HALF|HLF|HF|1\/2|\d(?:\.\d{1,2})?)?\s?(?:Gallon|Gal|GALLON|GAL)(?=[A-Z][A-Za-z]|[\d\s]|$)/;
  // All caps: a word of its own anywhere, or stuck to the end of the last one. C, G, L and a bare Z only at the end.
  const CAPS_WORD = /(^|\s)(\d{0,4}[.,]\d{1,2}|\d{1,4})? ?(FL ?OZ|OZ|Z|LBS?|CT|CNT|PK|PC|KG|ML|QT|QUART|PT|PINT|DZ|DOZ|DOZEN)(?=\s|$)/;
  const CAPS_END = /(\d{1,3}[.,]\d{1,2}|[.,]\d{1,2}|\d{1,3})(FL ?OZ|OZ|FZ|FL|Z|LBS?|CT|CNT|C|PK|PC|KG|G|ML|L|QT|PT|DZ)$/;
  const digits = (t, unit) => t.replace(/S/g, '5').replace(/B/g, '8').replace(/[bh]/g, unit === 'oz' ? '5' : '6');
  // zOnly: this receipt writes ounces as a bare Z ("16.9Z"), so "40Z" is 40 oz. Elsewhere that is "4OZ" with the O read as 0.
  function sizeParts(name, zOnly = false) {
    let rest = String(name || '').trim(), vague = false;
    const got = [], squashed = /[a-z]{2}/.test(rest);
    const take = (num, unit) => {
      let u = UNIT_OF[unit.toUpperCase().replace(/ /g, '').replace(/^0Z$/, 'OZ')], n = num === undefined ? 1 : Number(num.replace(',', '.').replace(/\.$/, ''));
      if (unit === 'Z' && /^\d+0$/.test(num || '') && (n >= 100 || !zOnly)) n /= 10;
      if (!u || !(n > 0) || n > MOST[u] || (u === 'g' && n < 20)) return false;
      const isPack = (x) => x === 'ct' || x === 'pk' || x === 'dozen';
      if (got.some(([, x]) => isPack(x) === isPack(u))) return false; // one weight and one count at most
      if (u === 'dozen') { u = 'ct'; n *= 12; }
      got.unshift([n, u]);
      return true;
    };
    const g = rest.match(GALLON);
    if (g && take(/^(H|1\/2)/.test(g[1] || '') ? '0.5' : g[1], 'GAL')) rest = `${rest.slice(0, g.index)} ${rest.slice(g.index + g[0].length)}`.trim();
    for (let turn = 0; turn < 3; turn++) { // "12PK 12OZ" has two
      let m = squashed && rest.match(END_SOFT);
      if (m) {
        const unit = /z$/i.test(m[2]) ? 'oz' : m[2];
        if (take(digits(m[1], unit), unit)) { vague = vague || /[SBbh]/.test(m[1]); rest = rest.slice(0, m.index); continue; }
      }
      m = squashed && rest.match(END_FIRM);
      if (m && take(m[1], m[2])) { rest = rest.slice(0, m.index); continue; }
      if (squashed) break;
      m = rest.match(CAPS_END);
      if (m && m.index && take(m[1].replace(/^0+(?=\d)/, ''), m[2])) { rest = rest.slice(0, m.index).replace(/([A-Z])0+$/, (x) => x.replace(/0/g, 'O')).trim(); continue; }
      m = rest.match(CAPS_WORD);
      if (m && (m[2] || /^(QT|QUART|PINT|DZ|DOZ|DOZEN)$/.test(m[3])) && take(m[2], m[3])) { rest = `${rest.slice(0, m.index)} ${rest.slice(m.index + m[0].length)}`.trim(); continue; }
      break;
    }
    // A pack and a weight: "12PK 12OZ" is twelve of 12 oz; "14OZ 6CT" is 14 oz in all.
    const pack = got.find(([n, u]) => (u === 'ct' || u === 'pk') && n > 1), much = got.find(([, u]) => u !== 'ct' && u !== 'pk');
    const size = !much ? (pack ? `${pack[0]} ct` : '') : pack && pack[1] === 'pk' && got.indexOf(pack) < got.indexOf(much) && /oz|ml|^l$/.test(much[1]) ? `${pack[0]}x${much[0]} ${much[1]}` : `${much[0]} ${much[1]}`;
    return { rest: rest.replace(/[\s,]+$/, ''), size, vague };
  }
  // How much that is when n were bought, as the kitchen keeps it: "2 × 59 oz each", "12 each" (2 six-packs), "0.5 gallon".
  function amountOf(n, size) {
    const m = String(size || '').match(/^(?:(\d+)x)?([\d.]+) (.+)$/);
    if (!m) return `${n} each`;
    if (m[3] === 'ct') return `${n * Number(m[2])} each`;
    if (/gallon|quart|pint/.test(m[3])) return `${Math.round(n * Number(m[2]) * 100) / 100} ${m[3]}`;
    return `${n * Number(m[1] || 1)} × ${m[2]} ${m[3]} each`;
  }
  // A small receipt font's Z reads as 2: "18.92  3.99" is an 18.9Z pizza at 3.99, "402" is 40Z. Only between a name and a price
  // that isn't a multiple of it (then it is a price each).
  function caseZ(line) {
    if (/@|PRICE|SAV|REG\b|SALE/i.test(line)) return line;
    return line.replace(/^(.*[A-Z]{2}.*?)(\d{1,2}[.,]\d|\s\d{2})2(?=\s+\$?(\S{1,3}[.,:]\d{2})\b)/, (all, a, n, p) => {
      const each = Number((n + '2').trim().replace(',', '.')), times = money(p) / each;
      return times > 0.99 && Math.abs(times - Math.round(times)) < 0.001 ? all : `${a}${n}Z`;
    });
  }
  // The rest of a wrapped name when it is only its size, with "oz" read as digits: "8.2502" = 8.25oz, "15,202" = 15.2oz,
  // "11202" = l12oz (the l ends the word before it).
  function tailFix(t) {
    t = t.replace(/^(\d+[.,]) (?=\d)/, '$1').replace(/([\dSBbh]\.) (?=\d+[oO0][zZ]$)/, '$1');
    if (/^[coO0][zZ2]$/.test(t)) return 'oz';
    const m = t.match(/^([.,]?\d[\d.,]*)\s?[0oOcC][2zZ]\.?$/) || t.match(/^([.,]?\d[\d.,]*)c2$/);
    if (!m) return t;
    const n = m[1].replace(',', '.');
    return (/^1\d\d$/.test(n) && n !== '128' ? 'l' + n.slice(1) : n) + 'oz';
  }
  // A squashed word with at most one misread letter -> two grocery words ("milkihole" -> "milk whole").
  function segment(w) {
    if (w.length < 7 || VSET.has(w)) return null;
    const word = (p) => (VSET.has(p) ? [p, 0] : p.length >= 4 ? ((v) => (v ? [v, 1] : null))(VOCAB.find((v) => v.length === p.length && dist(p, v) === 1)) : null);
    let best = null;
    for (let i = 3; i <= w.length - 3; i++) {
      const a = word(w.slice(0, i)), b = word(w.slice(i));
      if (a && b && a[1] + b[1] <= 1 && (!best || a[1] + b[1] < best[2])) best = [a[0], b[0], a[1] + b[1]];
    }
    return best ? [best[0], best[1]] : null;
  }
  function splitSquashed(s) {
    if (!/[a-z]/.test(s)) return s;
    return s.replace(/([A-Za-z])\.(?=[A-Za-z\d])/g, '$1 .').replace(/([a-z])([A-Z])/g, '$1 $2')
      .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2').replace(/(\d)([A-Z][a-z])/g, '$1 $2').replace(/([A-Za-z]{2,})(\d)/g, '$1 $2');
  }
  function dist(a, b) { // edit distance
    const d = Array.from({ length: a.length + 1 }, (_, i) => [i]);
    for (let j = 1; j <= b.length; j++) d[0][j] = j;
    for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++)
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    return d[a.length][b.length];
  }
  // strict: the name was printed in mixed case (not shorthand), so brand words ("Back", "Valley") stay as they
  // are: only one-letter misreads are fixed.
  function fixWord(w, last, strict) {
    if (VSET.has(w) || KNOWN.has(w) || w.length < 2) return w;
    if (last && w.length > 2) { const f = VOCAB.find((v) => v.startsWith(w) && v.length > w.length); if (f) return f; } // cut short
    if (w.length < 4) return w;
    if (strict) return VOCAB.find((v) => Math.abs(v.length - w.length) <= (w.length >= 5 ? 1 : 0) && dist(w, v) === 1) || w;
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

  const money = (s) => Number(String(s).replace(/[,:]/, '.'));
  // The name part of an item line: before the item code / price, without leading codes and stray marks.
  function nameOf(line) {
    const t = line.split(' ');
    const cut = t.findIndex((x, i) => i > 0 && (/^\d{4,}$/.test(x) || /^\$?[\dgq]+[.,:]\d{2}$/.test(x)));
    let n = (cut > 0 ? t.slice(0, cut) : t);
    while (n.length && /^[^A-Za-z]*$/.test(n[0])) n.shift();             // leading item code or OCR crumbs
    while (n.length > 1 && (/^[^A-Za-z]*$/.test(n[n.length - 1]) || /^[A-Za-z]$/.test(n[n.length - 1]))) n.pop(); // price, tax flag
    return n.join(' ');
  }
  function cleanName(raw) {
    const strict = /[a-z]{2}/.test(raw);
    let s = ' ' + splitSquashed(sizeParts(raw).rest || raw.trim()).toUpperCase().replace(/[^A-Z0-9%&/'. -]/g, ' ').replace(/\s+/g, ' ') + ' ';
    // two-word shorthands first
    for (const k of Object.keys(ABBR)) if (k.includes(' ')) s = s.replace(new RegExp(' ' + k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ' ', 'g'), ' ' + ABBR[k] + ' ');
    const toks = s.trim().split(' ').filter(Boolean).map((w) => w.replace(/^([A-Z]{4,})\d[\d.]*[A-Z]{0,2}$/, '$1')); // "EVOO16.9Z"
    const words = toks.flatMap((w, i) => {
      if (/^[a-z]/.test(w)) return [w]; // spelled out already, just above
      if (SIZE.test(w) || /^\d+\/\d+$/.test(w) || /^[.'/-]+$/.test(w)) return [];
      const key = w.replace(/[.']+$/, '').replace(/^[.'/-]+/, '');
      if (Object.prototype.hasOwnProperty.call(ABBR, key)) return ABBR[key] ? [ABBR[key]] : [];
      if (/^\d/.test(w) && !/%$/.test(w)) return []; // stray numbers / item codes
      if (/\d/.test(key) && /Z$/.test(key)) return []; // a misread size ("B50Z")
      const lk = key.toLowerCase();
      const ak = /^[A-Z]{4,}$/.test(key) && !VSET.has(lk) && !VOCAB.some((v) => Math.abs(v.length - lk.length) <= 1 && dist(lk, v) <= 1) ? abbrNear(key) : null;
      if (ak !== null) return ak ? [ak] : [];
      const lw = key.toLowerCase().replace(/[^a-z%&'-]/g, '').replace(/^[^a-z0-9]+/, '');
      const last = i === toks.length - 1;
      if (lw.length < 2 || (lw.length < 3 && !last && !VSET.has(lw))) return []; // OCR crumbs ("&NN")
      const seg = strict && !VSET.has(lw) && segment(lw);
      if (seg) return seg;
      return [fixWord(lw, last, strict)];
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

  // The store's name: the first header line that reads like a name (not the address, phone or web site).
  function storeOf(head) {
    for (const l of head) {
      const t = l.replace(/[^A-Za-z0-9&' .-]/g, ' ').replace(/\s+/g, ' ').trim();
      if (!/[A-Za-z]{4}/.test(t) || /WWW|\.COM|\b(RD|ST|AVE|HWY|PIKE|BLVD|SUITE|PA|NJ|NY)\b|\d{3}-\d{3,4}|^\d/i.test(t)) continue;
      if (t.replace(/[^A-Za-z]/g, '').length < t.length * 0.6) continue;
      return t.replace(/[ .-]+$/, '');
    }
    return '';
  }
  const TOTALS = /\b(SUB ?TOTAL|SUB ?\/ ?T|SUBTTL|S\/?TTL|TTL|TOTAL|TOTA|BALANCE|BAL DUE|AMOUNT DUE|ROUND ?UP|NON-?PRO)/;
  const PRICE_END = /\s\$?(\d{1,4}[.,:]\d{2})(?!\d)(?:\s?\.?[A-Z*#£€§¢]{0,3})(?:\s+[^\w\s]+|\s+\S)?$/;
  const CODE_FIRST = /^\W{0,3}\d{4,}\s+\S*[A-Za-z]/; // "813267020007  A2MilkWhole59oz  9.98 E"
  // "0.41 lb @ $26.99/lb", with the @ or the first 0 maybe misread ("C.47 lb 8 $14.99/lb") -> the weight and the rate.
  const WEIGHT = /([\dCOG]*\d?[.,]\d+)\s*(LBS?|KG)\b(?:\s*@(?:\s*[$§S]?\s?(\d+[.,]\d{2})(?!\d))?|\s*\S?\s*[$§]\s?(\d+[.,]\d{2})(?!\d))/;
  const weightOf = (s) => money(s.replace(/^[COG€]+(?=[.,])/, '0').replace(/^(?=[.,])/, '0'));
  // A code that can't be a misread: a UPC that passes its check digit, or a produce sticker number.
  function goodCode(c) {
    if (/^9?[34]\d{3}$/.test(c || '')) return true;
    if (!/^\d{12}$/.test(c || '')) return false;
    return [...c].reduce((t, d, i) => t + Number(d) * (i % 2 ? 1 : 3), 0) % 10 === 0;
  }
  const cents = (n) => Math.round(n * 100) / 100;
  // Squashed names have no space before a small letter, so one there is the reader's ("Val leyShphrd"). A size stuck to
  // its word: "stickloz" = 1 oz, "Chanal0oz" = 10 oz, "almondoz" = 4 oz.
  function joined(n) {
    if (!/[a-z]{2}/.test(n)) return n;
    return n.replace(/([a-z]) ?I(?=k)/g, '$1l').replace(/([A-Za-z]) (?=[a-z])/g, '$1').replace(/^AZ(?=Mi)/, 'A2').replace(/[lI]0oz$/, '10oz').replace(/([a-z]{2})[lI]oz$/, '$11oz').replace(/([a-z]{3})doz$/, '$14oz')
      .replace(/([a-z])B8(?=[oO0][zZ]?$)/, '$18') // one 8 read as two
      .replace(/(\d)[^\w\s.](?=[oO0][zZ2]$)/, '$1').replace(/([a-z]\d{1,2})[oO0][2zZ]$/, '$1oz'); // "Whole59%0z", "Whole5902"
  }
  // One reading of a receipt -> its lines as items, not yet added up (finish does that). sure: the price agrees with
  // something else printed (weight x rate, count x price, regular less saved, line less savings = "price you pay").
  function parseLines(text) {
    const lines = text.split(/\r?\n/).map((l) => l
      .replace(/([A-Za-z])\|(?=\d)/g, '$11').replace(/([A-Za-z]) ?\| ?(?=[a-z])/g, '$1l').replace(/^\| ?(?=[a-z])/, 'l') // "Mi |kWhole" -> "MilkWhole"
      .replace(/(\d[.,]\d{2})[~¬—–]\s?(?=[A-Z]?\W*$)/, '$1-')                         // "0.80~F" is "0.80-F"
      .replace(/(\s\d{1,3}\.\d{2})[17]{1,2}$/, '$1')                                // "6.7971": the T after a taxed price
      .replace(/(\d)\s*[Il1|i!\\]b\b/g, '$1 lb').replace(/(^|[^.,\d])(\d{1,2}(?:[.,]\d)?)\/b\b/g, '$1$2 lb') // "0.41 Ib @", "0.42 1b @", "3\b", "1.5/b"
      .replace(/[|_~`“”‘’"«»¢©®{}\[\]]/g, ' ').replace(/\s+/g, ' ').trim()
      .replace(/^\S{1,2}\s+(?=\d{5,}\s+\S*[A-Za-z(])/, '')                             // a speck before the item code
      .replace(/(\d[.,:]) (?=\d{2}\b)/g, '$1').replace(/(\d) (?=[.,]\d{2}\b)/g, '$1') // "1, 00", "5 .99"
      .replace(/^(\d{4,}\s+)?[0OCGc(][G6C]\s+(?=[A-Z][a-z]{2})/, '$1OG ').replace(/^(\d{4,}\s+)?06\s+(?=[A-Z][a-z]{2})/, '$1OG ') // "0G Apples", "(G Apples"
      .replace(/^(?!\d{5})\S{1,8}( \S{1,8})?\s+[0OCGc(]G\s+(?=[A-Z][a-z]{2})/, 'OG ')                 // its code unreadable
      ).filter(Boolean);
    // Items sit between the header (store, address, date/time line) and the totals.
    let start = lines.findIndex((l, i) => i < lines.length * 0.6 && (/\d{1,2}[/-]\d{1,2}[/-]\d{2}/.test(l) || /\d{1,2}[:.]\d{2} ?[AP]M/i.test(l)));
    start = start < 0 ? 0 : start + 1;
    while (start < lines.length && !/[A-Za-z]{3}/.test(lines[start])) start++;
    // Without a date line, the first line that looks like an item (name + price or code) starts them.
    if (start === 0) { const f = lines.findIndex((l) => /[A-Za-z]{3}.*\s(\d{4,}|\$?\d+[.,]\d{2})\b/.test(l)); if (f > 0) start = f; }
    const body = lines.slice(start);
    // Code-first receipts wrap long names onto the next line, which has no code and no price.
    const codeFirst = body.filter((l) => CODE_FIRST.test(l)).length >= 3;
    const sized = (l) => (codeFirst ? l : caseZ(l)), zOnly = !codeFirst && body.some((l) => /\d?[1-9]Z\b/.test(sized(l)));
    const items = [];
    let pending = null; // a name line with no price yet (weighed produce: price comes on the next line)
    let mult = '';      // "2 @ 3.99" seen before its item line
    let after = false;  // the line before was an item line (or its wrapped rest)
    let blk = false;    // still in the last item's lines (its weight, count, savings, regular price)
    let sum = 0;        // the line prices so far
    const add = (name, qty, raw) => {
      const base = joined(nameOf(sized(name))), n = cleanName(base), p = (raw.toUpperCase().match(PRICE_END) || [])[1];
      if (n && /[a-z]{3}/.test(n)) {
        const it = { name: n, qty, raw, base };
        if (p) { it.price = money(p); sum += it.price; }
        // The item's code: UPC first on co-op receipts, or a long code after the name.
        const c = raw.match(/^\W{0,3}(\d{4,14})\s/) || raw.match(/\s(\d{11,13})(?=\s|$)/);
        if (c) it.code = c[1];
        if (/^9[34]\d{3}$/.test(it.code || '') && !/\borganic\b/.test(it.name)) it.name = 'organic ' + it.name;
        items.push(it);
      }
      return n;
    };
    const last = () => items[items.length - 1];
    const near = (a, b) => Math.abs(a - b) < 0.015;
    // The totals print the same amount over and over, so a misread TOTAL line is one whose amount comes again below.
    const again = (i, amt) => body.slice(i + 1, i + 7).some((l) => near(money((l.toUpperCase().match(PRICE_END) || [])[1] || 0), amt));
    // "2 @ 4.99" after an item whose line price is 9.98 belongs to that item.
    const fitsLast = (n, unit) => items.length && !last().qty && last().price && unit && Math.abs(n * unit - last().price) < 0.015;
    for (let i = 0; i < body.length; i++) {
      const line = body[i], U = line.toUpperCase(), was = after;
      after = false;
      if (TOTALS.test(U) && !/[A-Z]{3,}.*\s\d{4,}\s/.test(U)) { if (items.length) break; else continue; } // items are above the totals
      const weight = U.match(WEIGHT);
      if (weight) {
        const q = `${weightOf(weight[1])} ${weight[2].toLowerCase().replace('lbs', 'lb')}`;
        const before = line.slice(0, weight.index).trim(), rate = weight[3] || weight[4] || '0';
        // "$3.99" read as "33.99" or "93.99"
        const cost = weightOf(weight[1]) * money(!/[$§]/.test(weight[0]) && /^[3589]\d[.,]/.test(rate) ? rate.slice(1) : rate);
        if (/[A-Za-z]{3}/.test(before)) add(before, q, line);
        else if (pending) add(pending, q, pending + ' / ' + line);
        // (a weight after a packaged item, or that would cost something else entirely, belongs to a line that wasn't read)
        else if (items.length && !last().qty && !(codeFirst && /^[013-9]\d{10,}$/.test(last().code || '')) && !(cost && last().price != null && Math.abs(cost - last().price) > last().price * 0.4)) {
          last().qty = q;
          const p = U.match(PRICE_END); // Giant: the weighed item's price is on its weight line
          if (p && last().price == null) { last().price = money(p[1]); sum += last().price; }
        }
        if (items.length && last().qty === q && last().price != null && cost && near(cost, last().price)) last().sure = true;
        if (items.length && last().qty === q && cost) last().cost = cents(cost);
        pending = null; continue;
      }
      const multi = U.match(/^(\d+)\s*@\s*\$?\d/) || U.match(/\b(\d+)\s*@\s*\$?\d+[.,]\d{2}/);
      if (multi && !/[A-Z]{3}/.test(U.slice(0, multi.index))) {
        // "2 @ 3.99   7.98": the line total is on it, so it belongs to the name above; a bare
        // "2 @ 3.99" comes before its item, unless the item above costs exactly that much.
        const n = Number(multi[1]), total = /\d[.,]\d{2}.*\s\$?\d+[.,]\d{2}\s*[A-Z*]{0,2}$/.test(U);
        const unit = money((U.match(/@\s*\$?(\d+[.,]\d{2})/) || [])[1] || 0);
        if (pending) { add(pending, String(n), pending + ' / ' + line); pending = null; }
        else if (fitsLast(n, unit)) { last().qty = String(n); last().sure = true; }
        else if (total && items.length && !last().qty && last().multiOk) last().qty = String(n);
        else if (codeFirst && items.length && !last().qty && last().price == null && unit) { last().qty = String(n); last().price = cents(n * unit); sum += last().price; }
        else if (!codeFirst) mult = String(n); // there it always comes after its item
        continue;
      }
      // "2 @ 4.99" with the @ read as a digit or two: "204.99", "28250", "2682.50". Only taken when the sum fits the
      // item above, or the one below.
      const digits = U.replace(/\D/g, ''), mis = /^\d{4,6}$/.test(digits) && !/[A-Z]{2}/.test(U) && misMulti(digits);
      if (mis) {
        const m = mis.find(([n, u]) => fitsLast(n, u));
        if (m) { last().qty = String(m[0]); last().sure = true; continue; }
        const below = money(((body[i + 1] || '').toUpperCase().match(PRICE_END) || [])[1] || 0), b = below && mis.find(([n, u]) => near(n * u, below));
        if (b) { mult = String(b[0]); continue; }
      }
      if (/\d-\s*[A-Z]{0,2}$/.test(U) || /^-/.test(U) || /\s-\$?\d+[.,]\d{2}\b/.test(U) || /\d\s*%\s*OFF\b/.test(U)) { // savings / refunds
        // Taken off the item above ("20% OFF -2.21", "BONUS SAVINGS 1.00-"): what was paid is less, the line price was the regular one.
        const m = U.match(/(\d+[.,:]\d{2})-\s*[A-Z]{0,2}$/) || U.match(/-\s?\$?(\d+[.,]\d{2})\b/) || U.match(/%\s*OFF\s+\$?(\d+[.,]\d{2})$/);
        if (m && blk && last().price > money(m[1])) {
          if (last().regular == null) last().regular = last().price;
          if (last().cost) last().cost = near(last().cost, last().price) ? cents(last().cost - money(m[1])) : undefined;
          last().sure = false; last().price = cents(last().price - money(m[1]));
        } else if (!m && blk && /OFF\b/.test(U)) { // something came off, but how much can't be read: the line price isn't what was paid
          last().sure = false; last().cost = undefined; last().less = true;
        }
        pending = null; continue;
      }
      if (/PRICE/.test(U) || /\b\d+\s*\/\s*[$%S]\d/.test(U)) { // "Reg. Price:6.99 You Saved:3.00", "2/$5"
        const m = U.match(/REG\.?\s*PRICE\s*:?\s*\$?(\d+[.,]\d{2})/);
        if (m && blk && last().price && money(m[1]) > last().price) {
          last().regular = money(m[1]);
          const saved = U.match(/SAVED\s*:?\s*\$?(\d+[.,]\d{2})/);
          if (saved && near(last().regular - money(saved[1]), last().price)) last().sure = true;
        }
        const pay = U.match(/YOU P[AR]Y\b.*?(\d+[.,]\d{2})/); // Giant prints what is left after the savings
        if (pay && blk && last().price == null) { last().price = money(pay[1]); sum += last().price; }
        else if (pay && blk && near(money(pay[1]), last().price)) last().sure = true;
        else if (pay && blk && money(pay[1]) < (last().regular ?? last().price)) last().pay = money(pay[1]);
        pending = null; continue;
      }
      if (SKIP.test(U)) { pending = null; blk = false; continue; }
      // The rest of a wrapped name: "CascadianNSMxdBryCerea" + "l12oz", "Bulk Org Dk Choc" + "Espresso Beans".
      // Not when a priced weight line follows (Giant prints a weighed item's name, then "2.31 lb @ 0.59 /lb 1.36").
      const rest = tailFix(line.replace(/^[^A-Za-z0-9.]+|[^A-Za-z0-9.)]+$/g, '').replace(/^\S\s+(?=[A-Za-z0-9]{2})/, '')
        .replace(/^([a-z]{1,2}) (?=[a-z])/, '$1').replace(/([oO0][zZ2]) \S{1,3}$/, '$1'));
      if (codeFirst && was && !/(^|\s)[O0CG(]G\s[A-Z]/.test(line) && !CODE_FIRST.test(line) && !PRICE_END.test(U) && /[A-Za-z]/.test(rest) && /^[A-Za-z0-9.,'\/() -]+$/.test(rest)
        && !(body[i + 1] && /\bLBS?\b\s*@/i.test(body[i + 1]) && PRICE_END.test(body[i + 1].toUpperCase()))) {
        const it = last(), tail = it.base.split(' ').pop();
        it.base = joined(it.base + (tail.length >= 12 ? '' : ' ') + rest);
        it.raw += ' / ' + line;
        const n = cleanName(it.base);
        if (n) it.name = /^9[34]\d{3}$/.test(it.code || '') && !/\borganic\b/.test(n) ? 'organic ' + n : n;
        after = true; continue;
      }
      if (!/[A-Z]{3}/.test(U)) { pending = null; continue; }
      if (DEPTS.has(U.replace(/[^A-Z/& ]/g, '').trim())) { pending = null; blk = false; continue; }
      const price = U.match(PRICE_END), coded = /[A-Z]{2,}.*\s\d{4,}(\s|$)/.test(U) || CODE_FIRST.test(line) || (codeFirst && /^OG [A-Z][a-z]/.test(line));
      // The totals, even when the word itself is misread: a line costing about as much as everything above.
      if (price && !coded && items.length >= 3 && Math.abs(money(price[1]) - sum) <= Math.max(1.5, sum * 0.12) && again(i, money(price[1]))) break;
      if (codeFirst && !price && !coded) { pending = null; continue; } // every item there has a code or a price
      if (price || coded || start > 0) {
        const n = add(line, mult, line);
        if (n && items.length && last().raw === line) { last().multiOk = !mult; after = blk = true; }
        mult = ''; pending = null; continue;
      }
      // A product name on its own line (price on the next). Ignore short junk and header text.
      pending = /^[A-Z0-9 %&/'.-]{4,}$/.test(U) && !/\d{3,}/.test(U) ? line : null;
      blk = false;
    }
    for (const it of items) { const z = sizeParts(it.base, zOnly); it.size = z.size; it.vague = z.vague; delete it.multiOk; delete it.base; }
    return { date: parseDate(text), store: storeOf(lines.slice(0, Math.max(0, start - 1)).slice(0, 6)), items, ...sums(lines) };
  }
  // What the receipt says it all came to: the amount on most of its total and payment lines, and the part of it that
  // isn't items (tax, a round-up gift).
  function sums(lines) {
    const seen = {};
    let extra = 0;
    for (const l of lines) {
      const U = l.toUpperCase(), m = U.match(PRICE_END) || U.match(/\s\$(\d+[.,]\d{2})$/);
      if (!m) continue;
      const v = money(m[1]);
      if (/^\W*(SALES )?TAX\b|ROUND ?UP/.test(U)) { extra += v; continue; }
      if (/TOTAL|BALANCE|CREDIT|DISCOVER|VISA|MASTER ?CARD|AMEX|DEBIT|PAYMENT|TENDER|AMOUNT/.test(U) && !/SAV|ITEMS/.test(U) && v > 0) seen[v] = (seen[v] || 0) + 1;
    }
    const best = Object.entries(seen).sort((a, b) => b[1] - a[1] || b[0] - a[0])[0];
    return { total: best && best[1] > 1 ? Number(best[0]) : null, extra: cents(extra) };
  }
  // "282.79", "2682.50" -> the ways it can be "2 @ 2.79", "2 @ 2.50": [[2, 2.79], [2, 82.79]]
  function misMulti(d) {
    const out = [];
    for (let k = 3; k <= 4 && k < d.length; k++) if (d[0] > 0) out.push([Number(d[0]), Number(d.slice(-k)) / 100]);
    return out;
  }
  const addsUp = (items, r) => r.total != null && items.length > 0 && items.every((i) => i.price != null)
    && Math.abs(items.reduce((t, i) => t + i.price, 0) + r.extra - r.total) < 0.005;
  // Same product twice: one row. Amounts as the kitchen keeps them.
  function finish(items) {
    // Same product twice on a receipt (scanned two at a time): one row with the count added up.
    const merged = [];
    for (const it of items) {
      delete it.sure; delete it.vague; delete it.cost; delete it.pay; delete it.less;
      const same = merged.find((m) => m.name === it.name && (!m.size || !it.size || m.size === it.size)); // not an 8 oz and a 16 oz
      if (same && /^\d*$/.test(same.qty) && /^\d*$/.test(it.qty)) {
        same.size = same.size || it.size;
        same.qty = String((Number(same.qty) || 1) + (Number(it.qty) || 1));
        if (same.price != null && it.price != null) same.price = Math.round((same.price + it.price) * 100) / 100;
        if (same.regular != null || it.regular != null) same.regular = Math.round(((same.regular ?? same.price) + (it.regular ?? it.price ?? 0)) * 100) / 100;
      } else merged.push(it);
    }
    // The amount as the kitchen keeps it: "0.41 lb", "2 × 59 oz each", "1 each". count = how many were bought.
    for (const it of merged) {
      if (/\b(lb|kg)$/.test(it.qty)) { it.count = 1; continue; }
      it.count = Number(it.qty) || 1;
      it.qty = amountOf(it.count, it.size);
    }
    return merged;
  }
  // Several readings of the same receipt (each gets other letters wrong) -> one. Lines are paired up in order, then each
  // part of a line is what most readings say; a price or code that checks out counts for more. The printed total settles the rest.
  const letters = (s) => String(s).toUpperCase().replace(/[^A-Z0-9]/g, '');
  function alike(a, b) { // 0..1, by pairs of letters
    const P = (s) => { const m = new Map(); for (let i = 0; i < s.length - 1; i++) m.set(s.slice(i, i + 2), (m.get(s.slice(i, i + 2)) || 0) + 1); return m; };
    const A = P(letters(a)), B = P(letters(b));
    let same = 0, all = 0;
    for (const [k, n] of A) { same += Math.min(n, B.get(k) || 0); all += n; }
    for (const n of B.values()) all += n;
    return all ? (2 * same) / all : 0;
  }
  function pairScore(slot, it) {
    return Math.max(...slot.map((o) => alike(o.raw, it.raw) * 3 + (o.price != null && o.price === it.price ? 1 : 0) + (o.code && o.code === it.code ? 1 : 0))) - 1.5;
  }
  function vote(list) { // [[value, weight]] -> values, best first
    const m = new Map();
    for (const [v, w] of list) if (v !== undefined && v !== null && v !== '') m.set(v, (m.get(v) || 0) + w);
    return [...m].sort((a, b) => b[1] - a[1]);
  }
  const wordy = (name) => { const w = name.split(' '); return w.filter((x) => VSET.has(x) || KNOWN.has(x)).length / w.length; };
  function combine(reads) {
    reads = reads.filter((r) => r.items.length);
    if (!reads.length) return null;
    let slots = [];
    for (const r of reads) {
      const n = slots.length, m = r.items.length, S = Array.from({ length: n + 1 }, () => new Float64Array(m + 1)), P = [];
      for (let i = 1; i <= n; i++) { P[i] = []; for (let j = 1; j <= m; j++) { P[i][j] = pairScore(slots[i - 1], r.items[j - 1]); S[i][j] = Math.max(S[i - 1][j], S[i][j - 1], S[i - 1][j - 1] + P[i][j]); } }
      const out = [];
      let i = n, j = m;
      while (i || j) {
        if (i && j && P[i][j] > 0 && S[i][j] === S[i - 1][j - 1] + P[i][j]) out.push([...slots[--i], r.items[--j]]);
        else if (j && (!i || S[i][j] === S[i][j - 1])) out.push([r.items[--j]]);
        else out.push(slots[--i]);
      }
      slots = out.reverse();
    }
    const one = reads.length === 1;
    const rows = slots.map((v) => {
      const code = (vote(v.map((x) => [x.code, goodCode(x.code) ? 4 : 1]))[0] || [])[0];
      // weight x rate, or "price you pay", also speaks for a price nobody read right
      const prices = vote(v.flatMap((x) => [[x.price, x.sure ? 3 : x.less ? 0.4 : 1], [x.cost, v.filter((y) => y.cost === x.cost).length > 1 ? 1.5 : 0.9], [x.pay, 0.9]]));
      const held = v.some((x) => x.sure && x.price === prices[0][0]) || v.filter((x) => x.cost === (prices[0] || [])[0]).length > 1; // not the total's to change
      const names = vote(v.map((x) => [x.name, 1 + 2 * wordy(x.name) + 0.4 * x.name.split(' ').length * wordy(x.name)])), best = v.find((x) => x.name === names[0][0]);
      const it = { name: best.name, raw: best.raw, qty: (vote(v.map((x) => [x.qty || '1', x.sure ? 3 : /lb|kg/.test(x.qty) ? 2 : 1]))[0] || [''])[0], size: (vote(v.map((x) => [x.size, x.vague ? 0.4 : 1]))[0] || [''])[0] };
      if (prices.length) it.price = prices[0][0];
      if (code) it.code = code;
      const reg = vote(v.map((x) => [x.regular > it.price ? x.regular : null, x.sure ? 3 : 1]))[0];
      if (reg) it.regular = reg[0];
      return { it, prices, held, real: one || v.length > 1 || (goodCode(code) && it.price != null) || v[0].sure };
    });
    const total = (vote(reads.map((r) => [r.total, 1]))[0] || [null])[0];
    const extras = vote(reads.map((r) => [r.extra, r.extra ? 1 : 0.5])), extra = extras.length ? extras[0][0] : 0;
    // A tax or round-up nobody read twice the same way can't vouch for the prices.
    const loose = reads.length > 1 && extras.some(([v]) => v) && !(extra && extras[0][1] >= 2);
    const keep = rows.filter((r) => r.real), res = { total, extra };
    // The same line twice, one of the prices unreadable: it's the other one's.
    keep.forEach(({ it }, i) => {
      const twin = it.price == null && [keep[i - 1], keep[i + 1]].find((r) => r && r.it.price != null && r.it.name === it.name && r.it.qty === it.qty && !/lb|kg/.test(it.qty));
      if (twin) it.price = twin.it.price;
    });
    // A store name only one of several readings came up with is a guess at a logo.
    const stores = reads.map((r) => r.store).filter(Boolean), names = stores.filter((a) => reads.length < 3 || stores.filter((b) => alike(a, b) > 0.6).length > 1);
    if (total != null && !addsUp(keep.map((r) => r.it), res)) settle(keep, res);
    return { ...res, loose, date: (vote(reads.map((r) => [r.date, 1]))[0] || [''])[0], store: (vote(names.map((n) => [n, 1]))[0] || [''])[0], items: keep.map((r) => r.it) };
  }
  // The prices don't add up: take another reading of one line when that makes them. Only one line, and only when a single
  // line can do it: with more to choose from some wrong set always fits. A price nobody read stays empty.
  function settle(rows, res) {
    if (rows.some((r) => r.it.price == null)) return;
    const off = cents(res.total - res.extra - rows.reduce((t, r) => t + r.it.price, 0));
    const fits = rows.filter((r) => !r.held).flatMap((r) => r.prices.slice(1).filter(([p, w]) => w >= r.prices[0][1] / 2 && cents(p - r.it.price) === off).map(([p]) => [r, p]));
    if (fits.length === 1) fits[0][0].it.price = fits[0][1];
  }
  // Texts of the same receipt -> { date, store, items, total, adds }. adds: the prices come to the printed total.
  function readTexts(texts) {
    const r = combine(texts.map(parseLines)) || { date: '', store: '', items: [], total: null, extra: 0 };
    const adds = !r.loose && addsUp(r.items, r);
    return { date: r.date || parseDate(texts[0] || ''), store: r.store, total: r.total, adds, items: finish(r.items) };
  }
  const parseReceipt = (text) => readTexts([text]);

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
    for (let i = 0; i < w * h; i++) gray[i] = 0.299 * px[i * 4] + 0.587 * px[i * 4 + 1] + 0.114 * px[i * 4 + 2];
    const sum = new Float64Array((w + 1) * (h + 1)); // integral image
    for (let y = 0; y < h; y++) {
      let row = 0;
      for (let x = 0; x < w; x++) { row += gray[y * w + x]; sum[(y + 1) * (w + 1) + x + 1] = sum[y * (w + 1) + x + 1] + row; }
    }
    const r = Math.max(8, Math.round(Math.min(w, h) / 40));
    const meanAt = (x, y) => {
      const x0 = Math.max(0, x - r), x1 = Math.min(w, x + r + 1), y0 = Math.max(0, y - r), y1 = Math.min(h, y + r + 1);
      return (sum[y1 * (w + 1) + x1] - sum[y0 * (w + 1) + x1] - sum[y1 * (w + 1) + x0] + sum[y0 * (w + 1) + x0]) / ((x1 - x0) * (y1 - y0));
    };
    // Dark mode (light text on dark) when strokes brighter than their surroundings outnumber darker ones.
    // Not by overall brightness: a photo of white paper on a dark table is dark on average too.
    let lighter = 0, darker = 0;
    for (let y = 0; y < h; y += 3) for (let x = 0; x < w; x += 3) {
      const d = gray[y * w + x] - meanAt(x, y);
      if (d > 40) lighter++; else if (d < -40) darker++;
    }
    const inv = lighter > darker * 1.5;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const g = inv ? 255 - gray[y * w + x] : gray[y * w + x], mean = inv ? 255 - meanAt(x, y) : meanAt(x, y);
      const v = g < mean * (1 - k) ? 0 : 255, i = (y * w + x) * 4;
      px[i] = px[i + 1] = px[i + 2] = v; px[i + 3] = 255;
    }
  }
  // Quarter turns clockwise of RGBA pixels -> { px, w, h }.
  function turnPixels(px, w, h, q) {
    q = ((q % 4) + 4) % 4;
    if (!q) return { px, w, h };
    const W = q % 2 ? h : w, H = q % 2 ? w : h, out = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const nx = q === 1 ? h - 1 - y : q === 2 ? w - 1 - x : y, ny = q === 1 ? x : q === 2 ? h - 1 - y : w - 1 - x;
      const s = (y * w + x) * 4, d = (ny * W + nx) * 4;
      out[d] = px[s]; out[d + 1] = px[s + 1]; out[d + 2] = px[s + 2]; out[d + 3] = px[s + 3];
    }
    return { px: out, w: W, h: H };
  }
  // How much real text came back: words of 3+ letters, more for grocery words. A photo read sideways
  // gives nothing or a few crumbs ("ods", "Fo").
  function textScore(text) {
    return (String(text).match(/[A-Za-z]{3,}/g) || []).reduce((n, w) => n + (VSET.has(w.toLowerCase()) || ABBR[w.toUpperCase()] ? 3 : 1), 0);
  }
  // Turned q quarter turns, scaled so letters are ~30 px tall (Tesseract's sweet spot; shrink < 1 for a
  // quick look), then black and white.
  function prepImage(bmp, q = 0, shrink = 1) {
    const side = q % 2 ? bmp.height : bmp.width; // the width once turned
    const k = Math.min(2, side < 1400 ? 1400 / side : side > 2400 ? 2400 / side : 1) * shrink;
    const w = Math.round(bmp.width * k), h = Math.round(bmp.height * k);
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(bmp, 0, 0, w, h);
    const t = turnPixels(g.getImageData(0, 0, w, h).data, w, h, q);
    binarize(t.px, t.w, t.h);
    const o = document.createElement('canvas');
    o.width = t.w; o.height = t.h;
    o.getContext('2d').putImageData(new ImageData(t.px, t.w, t.h), 0, 0);
    return o;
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

  // A photo taken sideways (or upside down) reads as nothing, so when a read comes back thin, the other ways
  // round are looked at small and the best is read again. (Receipts have their own way: readReceipt.)
  async function readText(file, onProgress) {
    const T = await loadOcr();
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }).catch(() => null);
    let base = 0, span = 1; // which part of the progress bar the current read fills
    const worker = await T.createWorker('eng', 1, {
      logger: (m) => { if (onProgress && m.status === 'recognizing text') onProgress(base + m.progress * span); },
    });
    try {
      await worker.setParameters({ preserve_interword_spaces: '1', tessedit_pageseg_mode: '4' });
      const read = async (img, b, s) => { base = b; span = s; return (await worker.recognize(img)).data.text; };
      if (!bmp) return await read(file, 0, 1);
      const text = await read(prepImage(bmp), 0, 1), score = textScore(text);
      if (score >= 12) return text;
      let other = { q: 0, score: -1 };
      for (const q of [1, 2, 3]) {
        const n = textScore(await read(prepImage(bmp, q, 0.6), 0.5 + (q - 1) / 12, 1 / 12));
        if (n > other.score) other = { q, score: n };
      }
      if (other.score <= score) return text;
      return await read(prepImage(bmp, other.q), 0.75, 0.25);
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

  // ---- a photo of a receipt: find the paper, turn it upright, enlarge it, flatten its curl, read it a few ways.
  // The paper: the biggest patch that is bright in its darkest colour (wood and skin are not, paper is) -> its box in
  // the photo, or the whole photo when there is no such patch (a screenshot).
  function paperBox(bmp) {
    const k = 400 / Math.max(bmp.width, bmp.height), w = Math.max(1, Math.round(bmp.width * k)), h = Math.max(1, Math.round(bmp.height * k));
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(bmp, 0, 0, w, h);
    const px = g.getImageData(0, 0, w, h).data, v = new Uint8Array(w * h), hist = new Array(256).fill(0);
    for (let i = 0; i < v.length; i++) { v[i] = Math.min(px[i * 4], px[i * 4 + 1], px[i * 4 + 2]); hist[v[i]]++; }
    // Otsu's threshold: the split of dark and bright that keeps each side most alike.
    let all = 0, below = 0, n = 0, best = 0, cut = 0;
    hist.forEach((m, i) => { all += m * i; });
    for (let i = 0; i < 256; i++) {
      n += hist[i]; below += i * hist[i];
      if (!n || n === v.length) continue;
      const d = below / n - (all - below) / (v.length - n), x = n * (v.length - n) * d * d;
      if (x > best) { best = x; cut = i; }
    }
    const seen = new Uint8Array(v.length);
    let patch = [];
    for (let i = 0; i < v.length; i++) {
      if (seen[i] || v[i] <= cut) continue;
      const todo = [i], got = [];
      seen[i] = 1;
      while (todo.length) {
        const j = todo.pop(), x = j % w;
        got.push(j);
        for (const m of [x ? j - 1 : -1, x < w - 1 ? j + 1 : -1, j - w, j + w]) if (m >= 0 && m < v.length && !seen[m] && v[m] > cut) { seen[m] = 1; todo.push(m); }
      }
      if (got.length > patch.length) patch = got;
    }
    const whole = { x: 0, y: 0, w: bmp.width, h: bmp.height };
    if (patch.length < v.length * 0.08) return whole;
    const mid = (list, f) => list[Math.floor((list.length - 1) * f)];
    const xs = patch.map((j) => j % w).sort((a, b) => a - b), ys = patch.map((j) => Math.floor(j / w)).sort((a, b) => a - b);
    return grow({ x: mid(xs, 0.005) / k, y: mid(ys, 0.005) / k, w: (mid(xs, 0.995) - mid(xs, 0.005)) / k, h: (mid(ys, 0.995) - mid(ys, 0.005)) / k }, 0.01, whole);
  }
  // A box a bit bigger all round (f of its size), kept inside another.
  function grow(b, f, lim) {
    const x = Math.max(lim.x, b.x - b.w * f), y = Math.max(lim.y, b.y - b.h * f);
    return { x, y, w: Math.min(lim.x + lim.w, b.x + b.w * (1 + f)) - x, h: Math.min(lim.y + lim.h, b.y + b.h * (1 + f)) - y };
  }
  // That part of the photo, turned q quarter turns, width px wide -> { px, w, h }.
  function cutOut(bmp, box, q, width) {
    const k = Math.min(3, width / (q % 2 ? box.h : box.w), 7000 / (q % 2 ? box.w : box.h));
    const w = Math.max(1, Math.round(box.w * k)), h = Math.max(1, Math.round(box.h * k)), c = document.createElement('canvas');
    c.width = w; c.height = h;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.imageSmoothingQuality = 'high';
    g.drawImage(bmp, box.x, box.y, box.w, box.h, 0, 0, w, h);
    return turnPixels(g.getImageData(0, 0, w, h).data, w, h, q);
  }
  function asCanvas({ px, w, h }) {
    const o = document.createElement('canvas');
    o.width = w; o.height = h;
    o.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(px), w, h), 0, 0);
    return o;
  }
  // Curled or tilted paper: a line's price can sit a whole line lower than its name. The picture is cut into upright
  // strips; going out from the one with the most ink, each strip is slid up or down (a different amount at each height)
  // until its rows of text meet the rows of the strips before it. Then every column moves by that. Returns grey pixels.
  function flatten({ px, w, h }) {
    const N = 24, sw = w / N, STEP = 24, WIN = 96, nb = Math.ceil(h / STEP) + 1;
    const gray = new Uint8ClampedArray(w * h), bw = new Uint8ClampedArray(px);
    for (let i = 0; i < gray.length; i++) gray[i] = 0.299 * px[i * 4] + 0.587 * px[i * 4 + 1] + 0.114 * px[i * 4 + 2];
    binarize(bw, w, h);
    // How much ink each strip has at each height, smoothed, less the average around it (so gaps between lines count too).
    const ink = Array.from({ length: N }, (_, s) => {
      const a = new Float32Array(h), b = new Float32Array(h), c = new Float32Array(h), x0 = Math.round(s * sw), x1 = Math.round((s + 1) * sw), R = 22;
      for (let y = 0; y < h; y++) { let n = 0; for (let x = x0; x < x1; x++) if (!bw[(y * w + x) * 4]) n++; a[y] = Math.min(n, sw / 2); }
      for (let y = 0; y < h; y++) { let t = 0; for (let k = -3; k <= 3; k++) t += (a[y + k] || 0) * (4 - Math.abs(k)); b[y] = t / 16; }
      for (let y = -R, run = 0; y < h; y++) { run += (b[y + R] || 0) - (b[y - R - 1] || 0); if (y >= 0) c[y] = b[y] - run / (2 * R + 1); }
      return c;
    });
    const much = ink.map((p) => p.reduce((t, v) => t + v * v, 0));
    let mid = 5;
    for (let s = 5; s < N - 5; s++) if (much[s] > much[mid]) mid = s;
    const D = Array.from({ length: N }, () => new Float32Array(nb)); // how far each strip is off, at each height
    const at = (s, y) => { const f = Math.max(0, Math.min(nb - 1.001, y / STEP)), i = Math.floor(f); return D[s][i] + (D[s][i + 1] - D[s][i]) * (f - i); };
    for (const dir of [1, -1]) {
      const ref = Float32Array.from(ink[mid]), slope = new Float32Array(nb);
      for (let s = mid + dir; s >= 0 && s < N; s += dir) {
        const prev = D[s - dir], P = ink[s], off = new Float32Array(nb), sure = new Float32Array(nb);
        for (let b = 0; b < nb; b++) {
          const y0 = Math.max(0, b * STEP - WIN), y1 = Math.min(h, b * STEP + WIN), guess = prev[b] + slope[b];
          let er = 0, ep = 0, best = -1e9;
          for (let y = y0; y < y1; y++) { const v = P[Math.round(y + guess)] || 0; er += ref[y] * ref[y]; ep += v * v; }
          if (er > WIN * 0.8 && ep > WIN * 0.8) for (let d = -7; d <= 7; d++) {
            let c = 0;
            for (let y = y0; y < y1; y++) c += ref[y] * (P[Math.round(y + guess + d)] || 0);
            c = c / Math.sqrt(er * ep) - 0.004 * d * d;
            if (c > best) { best = c; off[b] = d; }
          }
          sure[b] = Math.max(0.02, best > 0 ? best : 0);
        }
        for (let b = 0; b < nb; b++) { // neighbours in height move together
          let t = 0, n = 0;
          for (let j = Math.max(0, b - 4); j <= Math.min(nb - 1, b + 4); j++) { const m = sure[j] * (5 - Math.abs(j - b)); t += off[j] * m; n += m; }
          D[s][b] = prev[b] + slope[b] + t / n;
        }
        for (let b = 0; b < nb; b++) slope[b] = Math.max(-6, Math.min(6, slope[b] * 0.6 + (D[s][b] - prev[b]) * 0.4));
        for (let y = 0; y < h; y++) ref[y] = ref[y] * 0.75 + (P[Math.round(y + at(s, y))] || 0);
      }
    }
    const out = new Uint8ClampedArray(w * h * 4);
    for (let x = 0; x < w; x++) {
      const f = Math.max(0, Math.min(N - 1.001, x / sw - 0.5)), i = Math.floor(f), t = f - i;
      for (let y = 0; y < h; y++) {
        const yy = Math.max(0, Math.min(h - 1.001, y + at(i, y) * (1 - t) + at(i + 1, y) * t)), j = Math.floor(yy), d = (y * w + x) * 4;
        out[d] = out[d + 1] = out[d + 2] = gray[j * w + x] * (1 - yy + j) + gray[(j + 1) * w + x] * (yy - j);
        out[d + 3] = 255;
      }
    }
    return { px: out, w, h };
  }
  // A size with a digit read as a letter ("Sauceboz", "latboz", "Bunbpk"): that b is a 6 on one receipt and a 5 on another. Each
  // such character is cut out and read again on its own with only digits allowed, at a few sizes. Changes the words.
  const VAGUE = /[\dSBbh.]*[SBbh][\dSBbh.]*(?:[oO0][zZ2]|pk|ct)$/;
  async function digitsAgain(worker, pic, lines) {
    let set = false;
    for (const w of lines.flatMap((l) => l.words)) {
      const m = w.text.match(VAGUE);
      if (!m || w.text.length < 4 || w.symbols.length !== w.text.length || /[a-z]B8[oO0][zZ2]$/.test(w.text)) continue;
      for (let i = m.index; i < w.text.length - 2; i++) {
        if (!/[SBbh]/.test(w.text[i])) continue;
        if (!set) { await worker.setParameters({ tessedit_pageseg_mode: '10', tessedit_char_whitelist: '0123456789' }); set = true; }
        const b = w.symbols[i].bbox, votes = [];
        for (const room of [2, 4]) for (const k of [1, 1.6]) {
          const cw = b.x1 - b.x0 + 2 * room, ch = b.y1 - b.y0 + 2 * room, c = document.createElement('canvas');
          c.width = Math.round(cw * k) + 48; c.height = Math.round(ch * k) + 48;
          const g = c.getContext('2d');
          g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
          g.drawImage(pic, b.x0 - room, b.y0 - room, cw, ch, 24, 24, cw * k, ch * k);
          const r = (await worker.recognize(c)).data, t = r.text.trim();
          if (/^\d$/.test(t)) votes.push([t, r.confidence]);
        }
        const best = vote(votes)[0];
        if (best && best[1] >= 35) w.text = w.text.slice(0, i) + best[0] + w.text.slice(i + 1);
      }
    }
    if (set) await worker.setParameters({ tessedit_char_whitelist: '' });
  }

  // ---- the receipt's own digits. Some digits on it are proven: a barcode that passes its check digit, "5.99 less 1.00 is
  // 4.99", weight x rate. They show what a 5 or a 6 looks like in this very print, so every other digit is compared with
  // them; one that was read as an 8 but looks like the proven 5s is a 5. No proof on the receipt: nothing changes.
  // reads = [{ lines: [{ words: [{ text, bbox, symbols: [{ text, bbox }] }] }], pic: { px, w, h } (grey) }]
  const GW = 12, GH = 18;
  const PRICE_WORD = /^\$?\d{1,4}[.,:]\d{2}$/;
  const valueOf = (t) => money((t.match(/(\d+[.,:]\d{2})(?!.*\d[.,:]\d{2})/) || [])[1] || 'x');
  // What is inside a box, trimmed to its ink and made one size, light and contrast evened out.
  function shapeOf({ px, w: W, h: H }, b, room = 1) {
    const x0 = Math.max(0, Math.floor(b.x0) - room), y0 = Math.max(0, Math.floor(b.y0) - room), w = Math.min(W, Math.ceil(b.x1) + room) - x0, h = Math.min(H, Math.ceil(b.y1) + room) - y0;
    if (w < 4 || h < 6) return null;
    const v = new Float32Array(w * h);
    let lo = 255, hi = 0;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const g = 255 - px[((y0 + y) * W + x0 + x) * 4]; v[y * w + x] = g; if (g < lo) lo = g; if (g > hi) hi = g; }
    const cut = (lo + hi) / 2;
    let l = w, r = -1, t = h, d = -1;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (v[y * w + x] > cut) { if (x < l) l = x; if (x > r) r = x; if (y < t) t = y; if (y > d) d = y; }
    if (d - t < 6 || r - l < 1) return null;
    const out = new Float32Array(GW * GH), cw = (r - l + 1) / GW, ch = (d - t + 1) / GH;
    for (let j = 0; j < GH; j++) for (let i = 0; i < GW; i++) {
      const xa = Math.floor(l + i * cw), xb = Math.max(xa + 1, Math.ceil(l + (i + 1) * cw)), ya = Math.floor(t + j * ch), yb = Math.max(ya + 1, Math.ceil(t + (j + 1) * ch));
      let sum = 0, n = 0;
      for (let y = ya; y < yb && y < h; y++) for (let x = xa; x < xb && x < w; x++) { sum += v[y * w + x]; n++; }
      out[j * GW + i] = n ? sum / n : 0;
    }
    return even(out);
  }
  function even(a) {
    const m = a.reduce((t, x) => t + x, 0) / a.length, sd = Math.sqrt(a.reduce((t, x) => t + (x - m) ** 2, 0) / a.length) || 1;
    return a.map((x) => (x - m) / sd);
  }
  const match = (a, b) => a.reduce((t, x, i) => t + x * b[i], 0) / a.length; // 1 = the same shape
  // The words whose digits are proven by something else on the receipt.
  function provenWords(lines) {
    const L = [...lines].sort((a, b) => a.bbox.y0 - b.bbox.y0), text = L.map((l) => l.words.map((w) => w.text).join(' ')), out = new Set();
    const price = (l) => l && [...l.words].reverse().find((w) => PRICE_WORD.test(w.text));
    const near = (a, b) => Math.abs(a - b) < 0.0051;
    const totals = {};
    L.forEach((l, i) => {
      for (const w of l.words) if (/^\d{12}$/.test(w.text) && goodCode(w.text)) out.add(w);
      const U = text[i].toUpperCase(), sums = l.words.filter((w) => /\d[.,:]\d{2}/.test(w.text));
      if (/YOU P[AR]Y/.test(U) && L[i - 2]) { // 5.99, less 1.00, you pay 4.99
        const a = price(L[i - 2]), b = L[i - 1].words.find((w) => /^-?\d+[.,:]\d{2}-?/.test(w.text)), c = price(l);
        if (a && b && c && near(valueOf(a.text) - valueOf(b.text), valueOf(c.text))) [a, b, c].forEach((w) => out.add(w));
      }
      if (/REG\.? ?PRICE/.test(U) && /SAVED/.test(U) && sums.length === 2) {
        const p = [i - 1, i - 2, i - 3].map((k) => price(L[k])).find(Boolean);
        if (p && near(valueOf(sums[0].text) - valueOf(sums[1].text), valueOf(p.text))) [p, ...sums].forEach((w) => out.add(w));
      }
      if (/\bL?[I1|]?B\b.*@/.test(U) && sums.length >= 2) {
        const p = [i, i - 1, i - 2].map((k) => (k === i && sums.length < 3 ? null : price(L[k]))).find(Boolean);
        if (p && near(Math.round(valueOf(sums[0].text) * valueOf(sums[1].text) * 100) / 100, valueOf(p.text))) [p, sums[0], sums[1]].forEach((w) => out.add(w));
      }
      const p = price(l);
      if (p && /TOTAL|BALANCE|CREDIT|DISCOVER|VISA|MASTER|AMEX|DEBIT|TENDER|AMT/.test(U)) (totals[valueOf(p.text)] = totals[valueOf(p.text)] || []).push(p);
    });
    for (const same of Object.values(totals)) if (same.length > 2) same.forEach((w) => out.add(w));
    return out;
  }
  // -> how alike a shape is to each proven digit, best first: [['5', 0.87], ['6', 0.55]...]
  const rank = (shape, known) => Object.entries(known).map(([d, k]) => [d, match(shape, k)]).sort((a, b) => b[1] - a[1]);
  function learnDigits(reads) {
    const seen = {};
    for (const r of reads) for (const w of r.proven = provenWords(r.lines)) if (w.symbols.length === w.text.length) {
      for (let i = 0; i < w.text.length; i++) if (/\d/.test(w.text[i])) { const v = shapeOf(r.pic, w.symbols[i].bbox); if (v) (seen[w.text[i]] = seen[w.text[i]] || []).push(v); }
    }
    const mean = (list) => even(list[0].map((_, i) => list.reduce((t, v) => t + v[i], 0) / list.length));
    return Object.fromEntries(Object.entries(seen).map(([d, list]) => { // without the odd ones out
      const m = mean(list), like = list.filter((v) => match(v, m) > 0.6);
      return [d, like.length ? mean(like) : m];
    }));
  }
  function sharpen(reads) {
    const known = learnDigits(reads);
    return reads.map((r) => {
      const words = new Map(); // word -> its text put right
      for (const w of r.lines.flatMap((l) => l.words)) {
        if (r.proven.has(w) || w.symbols.length !== w.text.length || !/\d/.test(w.text)) continue;
        const priced = /^\$?[\dSBbIlO§]{1,3}[.,:][\dSBbIlO§]{2}$/.test(w.text), at = priced ? /[\dSBbIlO§]/ : /\d/;
        const text = [...w.text].map((c, i) => {
          const v = at.test(c) && shapeOf(r.pic, w.symbols[i].bbox);
          if (!v) return c;
          const best = rank(v, known);
          if (!best.length || best[0][0] === c) return c;
          const own = best.find(([d]) => d === c), rival = own ? own[1] : best[1] ? best[1][1] : 0;
          return best[0][1] >= (own || !/\d/.test(c) ? 0.72 : 0.85) && best[0][1] - rival >= 0.15 ? best[0][0] : c;
        }).join('');
        if (text !== w.text && (!/^\d{11,}$/.test(w.text) || goodCode(text))) words.set(w, text); // a barcode only when it then checks out
      }
      const cells = priceCells(r, known);
      return r.lines.map((l) => {
        const c = cells.get(l);
        const said = l.words.filter((w) => !c || !c.over.includes(w)).map((w) => [w.bbox.x0, words.get(w) || w.text]);
        if (c) said.push([c.x, c.text]);
        return said.sort((a, b) => a[0] - b[0]).map((x) => x[1]).join(' ');
      }).join('\n');
    });
  }
  // A price the reader made a mess of ("1.9" for 7.99, as two of its digits touch): its characters are found by their ink where
  // the prices next to it are printed, and each is compared with the proven digits.
  function priceCells(r, known) {
    const out = new Map();
    const good = r.lines.flatMap((l) => l.words.filter((w) => PRICE_WORD.test(w.text) && w.symbols.length === w.text.length && !/^\$/.test(w.text)).slice(-1).map((w) => ({ w, y: (w.bbox.y0 + w.bbox.y1) / 2 })));
    if (good.length < 4 || Object.keys(known).length < 4) return out;
    const med = (list) => list.sort((a, b) => a - b)[Math.floor(list.length / 2)], mid = (b) => (b.x0 + b.x1) / 2;
    const { px, w: W, h: H } = r.pic;
    for (const l of r.lines) {
      const text = l.words.map((w) => w.text).join(' ');
      if (!/[A-Za-z]{3}/.test(text) || /PRICE|SAVED|@|%.*[A-Z]{2}|YOU P|SAVINGS|\d:\d\d ?[ap]m|\d\/\d+\/\d/i.test(text)) continue;
      const y = (l.bbox.y0 + l.bbox.y1) / 2, by = [...good].sort((a, b) => Math.abs(a.y - y) - Math.abs(b.y - y)).slice(0, 5).map((g) => g.w);
      const pitch = med(by.map((w) => (mid(w.symbols[w.symbols.length - 1].bbox) - mid(w.symbols[0].bbox)) / (w.symbols.length - 1)));
      const end = med(by.map((w) => w.bbox.x1)), tall = med(by.map((w) => w.bbox.y1 - w.bbox.y0));
      const left = end - 5.2 * pitch, right = end + 0.45 * pitch;
      const over = l.words.filter((w) => mid(w.bbox) > left && mid(w.bbox) < right && w.bbox.x0 > left - pitch);
      if (l.words.some((w) => PRICE_WORD.test(w.text) && mid(w.bbox) > left - 2 * pitch)) continue;
      // the line's own height, at its last word before the prices
      const before = l.words.filter((w) => w.bbox.x1 < left + pitch && /[A-Za-z0-9]{2}/.test(w.text)).pop();
      if (!before || pitch < 4) continue;
      const cy = (over.length ? (over[0].bbox.y0 + over[0].bbox.y1) / 2 : (before.bbox.y0 + before.bbox.y1) / 2);
      const x0 = Math.max(0, Math.floor(left - 1.5 * pitch)), x1 = Math.min(W, Math.ceil(right + pitch)), y0 = Math.max(0, Math.floor(cy - 1.3 * tall)), y1 = Math.min(H, Math.ceil(cy + 1.3 * tall)), w = x1 - x0, h = y1 - y0;
      if (w < 10 || h < 10) continue;
      const cut = new Uint8ClampedArray(w * h * 4);
      for (let yy = 0; yy < h; yy++) cut.set(px.subarray(((y0 + yy) * W + x0) * 4, ((y0 + yy) * W + x1) * 4), yy * w * 4);
      const ink = inkOf(cut, w, h), seen = new Uint8Array(w * h);
      const found = [];
      for (let i = 0; i < seen.length; i++) {
        if (seen[i] || !ink[i]) continue;
        const todo = [i], b = { x0: w, x1: 0, y0: h, y1: 0 };
        seen[i] = 1;
        while (todo.length) {
          const j = todo.pop(), x = j % w, yy = (j - x) / w;
          b.x0 = Math.min(b.x0, x); b.x1 = Math.max(b.x1, x + 1); b.y0 = Math.min(b.y0, yy); b.y1 = Math.max(b.y1, yy + 1);
          for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
            const m = (yy + dy) * w + x + dx;
            if (x + dx >= 0 && x + dx < w && m >= 0 && m < seen.length && !seen[m] && ink[m]) { seen[m] = 1; todo.push(m); }
          }
        }
        if (Math.abs((b.y0 + b.y1) / 2 - (cy - y0)) < 0.55 * tall && b.y1 - b.y0 > 0.7 * tall && b.y1 - b.y0 < 1.4 * tall) found.push(b);
      }
      const all = found.sort((a, b) => a.x0 - b.x0).flatMap((b) => { // touching digits apart
        const n = Math.max(1, Math.round((b.x1 - b.x0 + 0.2 * pitch) / pitch)), step = (b.x1 - b.x0) / n, at = [b.x0];
        for (let i = 1; i < n; i++) { // where there is the least ink, near where one should end
          let best = null;
          for (let x = Math.round(b.x0 + i * step - pitch / 4); x <= b.x0 + i * step + pitch / 4; x++) {
            let sum = Math.abs(x - b.x0 - i * step) / pitch;
            for (let yy = b.y0; yy < b.y1; yy++) sum += ink[yy * w + x];
            if (!best || sum < best[0]) best = [sum, x];
          }
          at.push(best[1]);
        }
        return at.map((x, i) => ({ ...b, x0: x, x1: i < n - 1 ? at[i + 1] : b.x1 }));
      });
      // In line with the prices next to it; failing that a little further right, as the paper may lean.
      for (const edge of [right, right + 0.8 * pitch]) {
        const c = priceOf(all.filter((b) => mid(b) + x0 < edge));
        if (c) { out.set(l, { over, ...c }); break; }
      }
      function priceOf(bits) {
        if (bits.length < 3) return null;
        const last = mid(bits[bits.length - 1]), spot = bits.map((b) => Math.round((mid(b) - last) / pitch)); // ... -3 [point] -1 0
        let n = 0;
        while (n < 5 && n < bits.length && spot[bits.length - 1 - n] === [0, -1, -3, -4, -5][n]) n++;
        if (n < 3 || spot[bits.length - 1 - n] >= [0, 0, 0, -4, -5, -6][n]) return null; // something right before it: not all of the price
        bits = bits.slice(-n);
        const read = bits.map((b) => { const v = shapeOf({ px: cut, w, h }, b, 0), k = v && rank(v, known); return k && k[0][1] >= 0.5 && k[0][1] - k[1][1] >= 0.15 ? k[0][0] : null; });
        if (read.includes(null)) return null;
        if (Math.abs(last + x0 + pitch * 0.4 - end) > pitch) return null;
        return { x: x0 + bits[0].x0, text: `${read.slice(0, -2).join('')}.${read.slice(-2).join('')}` };
      }
    }
    return out;
  }
  // Where the ink is: 1 for a pixel well darker than the paper around it.
  function inkOf(px, w, h) {
    const v = new Uint8Array(w * h), tone = [];
    for (let i = 0; i < v.length; i++) tone.push(px[i * 4]);
    const sorted = [...tone].sort((a, b) => a - b), paper = sorted[Math.floor(sorted.length * 0.6)], dark = sorted[Math.floor(sorted.length * 0.02)];
    if (paper - dark < 25) return v;
    const cut = paper - (paper - dark) * 0.45;
    tone.forEach((t, i) => { v[i] = t < cut ? 1 : 0; });
    return v;
  }
  // The ways a receipt is read, best first: [width, black and white, page mode]. Three always; the
  // fourth when the prices don't come to the printed total.
  const READINGS = [[1300, true, '4'], [1300, false, '6'], [900, true, '4'], [1100, true, '4']];
  async function readReceipt(file, onProgress) {
    const T = await loadOcr();
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }).catch(() => null);
    if (!bmp) { const text = await readText(file, onProgress); return { text, ...parseReceipt(text) }; }
    let base = 0, span = 0;
    const worker = await T.createWorker('eng', 1, {
      logger: (m) => { if (onProgress && m.status === 'recognizing text') onProgress(base + m.progress * span); },
    });
    const read = async (img, mode, b, s, out) => {
      base = b; span = s;
      await worker.setParameters({ preserve_interword_spaces: '1', tessedit_pageseg_mode: mode });
      return (await worker.recognize(img, {}, out)).data;
    };
    try {
      // Which way up, and where the text is: a small look each way. Upside-down print reads as long gibberish, but the
      // reader isn't sure of it, so only words it is sure of count.
      const whole = paperBox(bmp), tall = whole.h / whole.w, turns = tall < 0.87 ? [1, 3, 0, 2] : tall > 1.15 ? [0, 2, 1, 3] : [0, 1, 2, 3];
      let up = null;
      for (let i = 0; i < 4; i++) {
        if (i === 2 && up.score >= 12 && (tall < 0.87 || tall > 1.15)) break;
        const pic = cutOut(bmp, whole, turns[i], 1000);
        binarize(pic.px, pic.w, pic.h);
        const d = await read(asCanvas(pic), '4', i * 0.05, 0.05, { text: true, blocks: true });
        const lines = (d.blocks || []).flatMap((b) => b.paragraphs.flatMap((p) => p.lines));
        const good = (x) => x.confidence > 65 && /[A-Za-z0-9]{3}|\d[.,]\d{2}/.test(x.text), words = lines.flatMap((l) => l.words.filter(good));
        const score = textScore(words.map((x) => x.text).join(' '));
        if (!up || score > up.score) up = { q: turns[i], score, w: pic.w, lines: lines.filter((l) => l.words.some(good)),
          ends: lines.flatMap((l) => l.words.filter((x) => /\d[.,]\d{2}$/.test(x.text) && x.confidence > 30).map((x) => x.bbox.x1)) };
        if (score >= 60) break;
      }
      // Glare next to the paper can pass for paper: a side with a wide empty strip is cut to the text. Only then, and
      // with room to spare, as the small look can miss the prices at the edge.
      let box = whole;
      if (up.lines.length >= 8) {
        const mid = (list, f) => list.sort((a, b) => a - b)[Math.floor((list.length - 1) * f)];
        let x0 = mid(up.lines.map((l) => l.bbox.x0), 0.1) / up.w - 0.08, x1 = mid(up.lines.map((l) => l.bbox.x1), 0.95) / up.w + 0.08;
        x1 = up.ends.length >= Math.max(4, up.lines.length / 4) ? Math.max(x1, mid(up.ends, 0.9) / up.w + 0.08) : 1; // no prices seen: they may be out there
        if (x0 < 0.17) x0 = 0;
        if (x1 > 0.75) x1 = 1;
        if (x1 - x0 > 0.3) {
          const { x, y, w, h } = whole; // back to the photo as it was taken
          box = [{ x: x + x0 * w, y, w: (x1 - x0) * w, h }, { x, y: y + (1 - x1) * h, w, h: (x1 - x0) * h },
            { x: x + (1 - x1) * w, y, w: (x1 - x0) * w, h }, { x, y: y + x0 * h, w, h: (x1 - x0) * h }][up.q];
        }
      }
      const reads = [];
      let texts = [];
      let r = null, flat = null, was = 0;
      for (let i = 0; i < READINGS.length; i++) {
        const [width, bw, mode] = READINGS[i];
        if (was !== width) { flat = flatten(cutOut(bmp, box, up.q, width)); was = width; }
        const pic = { ...flat, px: new Uint8ClampedArray(flat.px) };
        if (bw) binarize(pic.px, pic.w, pic.h);
        const shot = asCanvas(pic), d = await read(shot, mode, 0.2 + i * 0.2, 0.2, { text: true, blocks: true });
        span = 0;
        const lines = (d.blocks || []).flatMap((b) => b.paragraphs.flatMap((p) => p.lines)).map((l) => ({ bbox: l.bbox,
          words: l.words.map((w) => ({ text: w.text, bbox: w.bbox, symbols: w.symbols.map((y) => ({ text: y.text, bbox: y.bbox })) })) }));
        await digitsAgain(worker, shot, lines);
        reads.push({ lines, pic: flat });
        if (i < 2) continue;
        texts = sharpen(reads);
        r = readTexts(texts);
        if (r.adds) break;
      }
      return { text: texts.join('\n\n'), texts, ...r };
    } finally { worker.terminate(); if (bmp.close) bmp.close(); }
  }
  const api = { sizeParts, amountOf, parseReceipt, readTexts, parseList, cleanName, parseDate, readReceipt, readText, readPasses, readList, binarize, turnPixels, textScore, sharpen };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Receipt = api;
})(typeof window !== 'undefined' ? window : globalThis);
