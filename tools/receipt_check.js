// Reading receipts (web/receipt.js), from the text on: one reading, several readings voted into one, and the check
// against the printed total:  node tools/receipt_check.js   Every receipt here is made up. The photo side (finding,
// turning and flattening the paper) needs a browser and isn't covered.
const path = require('path');
const R = require(path.join(__dirname, '..', 'web', 'receipt.js'));
let bad = 0, n = 0;
const same = (what, got, want) => { n++; if (JSON.stringify(got) !== JSON.stringify(want)) { bad++; console.log(`!! ${what}:\n   ${JSON.stringify(got)}\n   instead of\n   ${JSON.stringify(want)}`); } };
const short = (r) => r.items.map((i) => [i.name, i.qty, i.price ?? null]);

// ---- code first, squashed names that wrap
const COOP = `Corner Co-op
12 Mill Rd.
12/02/26 5:10 PM Receipt #: 1-1
036000291452 FarmMilkWhole59oz 9.98 E
2 @ 4.99
012345678905 HillsideButterSticksS 4.49 E
ltd8oz
Reg. Price:5.49 You Saved:1.00
01041 Bulk Org Dk Choc 11.07 E
: Espresso Beans
0.41 Ib @ $26.99/1b
20% OFF 2.21
0G Bananas Yel low 1.06 E
C.47 lb @ $2.25/lb
94385 0G Oranges Navel 1.50 E
Non-Profit Round Up 0.11
SUBTOTAL 26.00
TOTAL 26.00
Credit 26.00`;
const coop = R.parseReceipt(COOP);
same('co-op lines', short(coop), [['farm milk whole', '2 × 59 oz each', 9.98], ['hillside butter sticks salted', '1 × 8 oz each', 4.49],
  ['organic dark chocolate espresso beans', '0.41 lb', 8.86], ['organic bananas yellow', '0.47 lb', 1.06], ['organic oranges navel', '1 each', 1.5]]);
same('its date, store and total', [coop.date, coop.store, coop.total, coop.adds], ['2026-12-02', 'Corner Co-op', 26, true]);
same('a regular price', coop.items[1].regular, 5.49);

// ---- shorthand, department headers, savings under the item
const SHOP = `TOWN MARKET
12/03/26 05:24pm
BAKE SHOP
4 @ 1.19
DONUT 4.76 F
CHEESE SHOP
VC GOAT TRUFFLE 5.99 F
N BONUS BUY SAVINGS 1.00-F
PRICE YOU PAY 4.99
GROCERY
FRSK PATE 11LB 9.75 T
CRPLLI EVOO16.9Z 12.99 F
BONUS BUY SAVINGS 2.10~F
PRICE YOU PAY 10.89
SCTBRT SPONGE 6C 6.7971
SCTBRT SPONGE 6C 6.79 T
SAN GR SPG 16Z 1.69 F
TAX 1.00
**** BALANCE 46.66
Payment Amt: $46.66
VISA 46.66`;
const shop = R.parseReceipt(SHOP);
same('shop lines', short(shop), [['donut', '4 each', 4.76], ['goat truffle', '1 each', 4.99], ['friskies cat food pate', '1 × 11 lb each', 9.75], // 9.75 = the sum so far, yet no total
  ['carapelli extra virgin olive oil', '1 × 16.9 oz each', 10.89], ['scotch brite sponge', '12 each', 13.58], ['san giorgio spaghetti', '1 × 16 oz each', 1.69]]);
same('tax counts, savings too', [shop.total, shop.adds], [46.66, true]);

// ---- several readings
const swap = (t, ...pairs) => pairs.reduce((s, [a, b]) => { if (!s.includes(a)) throw new Error(a); return s.replace(a, b); }, t);
const one = swap(COOP, ['036000291452', '036000291462'], ['1.50 E', '1.60 E'], ['Butter', 'Bvttcr']);
const two = swap(COOP, ['036000291452', '036080291452'], ['9.98 E', ''], ['Oranges', 'Orangcs']);
const three = swap(COOP, ['012345678905 HillsideButterSticksS 4.49 E\nltd8oz\n', ''], ['12/02/26', '12/02/28']);
const voted = R.readTexts([one, two, three]);
same('each reading wrong somewhere else', short(voted), short(coop));
same('still adds up', [voted.adds, voted.date], [true, '2026-12-02']);
same('a code that passes its check digit wins', R.readTexts([one, one, COOP]).items[0].code, '036000291452');
same('the total picks between two readings of a price', R.readTexts([one, one, COOP]).items[4].price, 1.5);

// ---- never says it adds up when it can't know
const misread = R.parseReceipt(swap(COOP, ['1.50 E', '1.60 E']));
same('a misread price', [misread.items[4].price, misread.adds], [1.6, false]);
const gone = R.parseReceipt(swap(COOP, ['1.50 E', '']));
same('an unread price stays empty', [gone.items[4].price ?? null, gone.adds], [null, false]);
same('a weight does not land on a packaged item above', R.parseReceipt(swap(COOP, ['0G Bananas Yel low 1.06 E\n', ''], ['01041 Bulk Org Dk Choc 11.07 E\n: Espresso Beans\n0.41 Ib @ $26.99/1b\n20% OFF 2.21\n', ''])).items[1].qty, '1 × 8 oz each');
same('nothing read', R.readTexts(['', '']).items, []);

// ---- sizes, with the digits or the "oz" misread
const sized = (...lines) => R.parseReceipt(swap(COOP, ['012345678905 HillsideButterSticksS 4.49 E\nltd8oz', lines.join('\n')])).items[1].qty;
same('8 read as B8', sized('012345678905 HillsideYogurtVanillaB8o 4.49 E', 'z'), '1 × 8 oz each');
same('a stray mark after the size', sized('012345678905 HillsideSourdoughSand 4.49 E', 'wichBread240z k'), '1 × 24 oz each');
same('oz read as 02', sized('012345678905 HillsideMilkWhole5902 4.49 E'), '1 × 59 oz each');
same('a mark inside the size', sized('012345678905 HillsideMilkWhole59%0z 4.49 E'), '1 × 59 oz each');
const sauce = (end) => swap(COOP, ['ltd8oz', end]);
same('a clear digit beats two unclear ones', R.readTexts([sauce('ltdboz'), sauce('ltdboz'), sauce('ltd6oz')]).items[1].qty, '1 × 6 oz each');

// ---- package sizes: [as printed, the name, how much one is, how much two are]
const SIZES = [
  // squashed co-op names
  ['HillsideApplesGala3lb', 'hillside apples gala', '1 × 3 lb each', '2 × 3 lb each'], ['HillsideHotDogBun6pk', 'hillside hot dog bun', '6 each', '12 each'],
  ['HillsideEggsLarge12ct', 'hillside eggs large', '12 each', '24 each'], ['HillsideAppleCiderHalfGallonHC', 'hillside apple cider', '0.5 gallon', '1 gallon'],
  ['HillsideMilkWholeGal', 'hillside milk whole', '1 gallon', '2 gallon'], ['HillsideOliveOil750ml', 'hillside olive oil', '1 × 750 ml each', '2 × 750 ml each'],
  ['HillsideCreamHeavy1pt', 'hillside cream heavy', '1 pint', '2 pint'], ['HillsideYogurtPlain32oz', 'hillside yogurt plain', '1 × 32 oz each', '2 × 32 oz each'],
  ['HillsideSparklingWater12floz', 'hillside sparkling water', '1 × 12 fl oz each', '2 × 12 fl oz each'], ['HillsideBasil.75oz', 'hillside basil', '1 × 0.75 oz each', '2 × 0.75 oz each'],
  ['HillsideRiceBrown2.5lbs', 'hillside rice brown', '1 × 2.5 lb each', '2 × 2.5 lb each'], ['HillsideButterSticks', 'hillside butter sticks', '1 each', '2 each'],
  // shorthand in capitals
  ['CARROTS 2LB', 'carrots', '1 × 2 lb each', '2 × 2 lb each'], ['5LB RUSSET POTATOES', 'russet potatoes', '1 × 5 lb each', '2 × 5 lb each'],
  ['LG EGGS 18CT', 'large eggs', '18 each', '36 each'], ['EGGS LARGE DZ', 'eggs large', '12 each', '24 each'], ['ENG MUFFINS 6PK', 'english muffins', '6 each', '12 each'],
  ['MILK WHL GAL', 'milk whole', '1 gallon', '2 gallon'], ['MILK 2% HALF GAL', 'milk 2%', '0.5 gallon', '1 gallon'], ['MILK 1/2 GAL', 'milk', '0.5 gallon', '1 gallon'],
  ['CHICKEN BROTH QT', 'chicken broth', '1 quart', '2 quart'], ['SODA 2L', 'soda', '1 × 2 l each', '2 × 2 l each'], ['BUTTER 1 LB', 'butter', '1 × 1 lb each', '2 × 1 lb each'],
  ['SPARKLING WATER 12PK 12OZ', 'sparkling water', '12 × 12 oz each', '24 × 12 oz each'], ['ENGLISH MUFFINS 13OZ 6CT', 'english muffins', '1 × 13 oz each', '2 × 13 oz each'],
  ['YOGURT PLAIN 32OZ', 'yogurt plain', '1 × 32 oz each', '2 × 32 oz each'], ['YOGURT PLAIN 320Z', 'yogurt plain', '1 × 32 oz each', '2 × 32 oz each'],
  ['CRACKERS 8 OZ', 'crackers', '1 × 8 oz each', '2 × 8 oz each'], ['SALSA 80Z', 'salsa', '1 × 8 oz each', '2 × 8 oz each'],
  // no size, though it may look like one
  ['VITAMIN C', null, '1 each', '2 each'], ['2% MILK', 'milk', '1 each', '2 each'], ['A2 MILK', 'a2 milk', '1 each', '2 each'], ['GRND BEEF 90/10', 'ground beef', '1 each', '2 each'],
  ['HALF & HALF', null, '1 each', '2 each'], ['GALA APPLES', null, '1 each', '2 each'], ['PROTEIN BAR 12G', null, '1 each', '2 each'], ['HillsideGalaApples', null, '1 each', '2 each'],
  ['HillsidePizza', null, '1 each', '2 each'], ['HillsideKaleBunch', null, '1 each', '2 each'], ['HillsideAlmondExtract', null, '1 each', '2 each'],
];
for (const [printed, name, one, two] of SIZES) {
  const z = R.sizeParts(printed);
  same(`size of ${printed}`, [R.amountOf(1, z.size), R.amountOf(2, z.size)], [one, two]);
  if (name && !/2% MILK/.test(printed)) same(`name of ${printed}`, R.cleanName(printed), name);
}
const till = (...items) => R.parseReceipt(['TOWN MARKET', '12/03/26 05:24pm', ...items, 'TOTAL 99.99', 'VISA 99.99'].join('\n')).items.map((i) => i.qty);
same('a store that writes ounces as Z', till('CANOLA OIL 40Z 5.79 F', 'PIZZA 18.9Z 3.99 F', 'SALSA 8Z 2.50 F'), ['1 × 40 oz each', '1 × 18.9 oz each', '1 × 8 oz each']);
same('its Z read as 2', till('CANOLA OIL 402 5.79 F', 'PIZZA 18.92 3.99 F', 'SPAGHETTI 162 1.69 F'), ['1 × 40 oz each', '1 × 18.9 oz each', '1 × 16 oz each']);
same('a price each is no size', till('LEMONS 1.22 2.44 F', 'BREAD 3.52 3.52 F', 'LIMES 0.52 1.04 F'), ['1 each', '1 each', '1 each']);
same('a produce number is no size', till('BANANAS 4012 1.36 F', 'LEMONS 4052 1.10 F', 'SOUP 1.10 F'), ['1 each', '1 each', '1 each']);
same('two sizes of one thing stay apart', till('YOGURT PLAIN 32OZ 5.00 F', 'YOGURT PLAIN 6OZ 1.00 F', 'YOGURT PLAIN 6OZ 1.00 F'), ['1 × 32 oz each', '2 × 6 oz each']);
same('pounds misread', ['3\\b', '3ib', '31b', '3/b'].map((x) => sized(`012345678905 HillsideApplesGala ${x} 4.49 E`)), Array(4).fill('1 × 3 lb each'));
same('a pack on the wrapped line, its 6 read as b', sized('012345678905 HillsideBriocheHotD 4.49 E', 'ogBunbpk'), '6 each');

// ---- a discount whose amount can't be read: the readings that could read it win
{
  const slip = (off) => ['TOWN MARKET', '12/03/26 05:24pm', '012345678905 HillsideRiceBrown 4.49 E', '01041 Bulk Org Dk Choc 10.00 E', '0.50 lb @ $20.00/lb', `20% OFF ${off}`, '012345678912 HillsideButter 5.99 E', '012345678929 HillsideSalsa 2.99 E'].join('\n');
  same('smudged discount', R.readTexts([slip('-2.0%'), slip('~2 0)'), slip('-2.00'), slip('-2.00')]).items.map((i) => i.price), [4.49, 8, 5.99, 2.99]);
}

// ---- digits compared with the receipt's own proven ones, on made-up print (a 5 x 7 dot font)
{
  const FONT = { 0: '0e11131519110e', 1: '040c040404040e', 2: '0e11010204081f', 3: '1f02040201110e', 4: '02060a121f0202', 5: '1f101e0101110e', 6: '0608101e11110e', 7: '1f010204080808', 8: '0e11110e11110e', 9: '0e11110f01020c', '.': '00000000000c0c' };
  // rows = [[what is printed, what was read, where it starts]...] per line -> one reading of it
  const print = (rows) => {
    const S = 4, CW = 6 * S, LH = 14 * S, W = 60 * CW, H = rows.length * LH + LH, px = new Uint8ClampedArray(W * H * 4).fill(200);
    const lines = rows.map((words, r) => {
      const y0 = r * LH + LH / 2, y1 = y0 + 7 * S;
      const ws = words.map(([real, read, col]) => {
        [...real].forEach((c, i) => { const f = FONT[c]; if (f) for (let y = 0; y < 7 * S; y++) for (let x = 0; x < 5 * S; x++) if (parseInt(f.substr(Math.floor(y / S) * 2, 2), 16) >> (4 - Math.floor(x / S)) & 1) px.fill(40, ((y0 + y) * W + (col + i) * CW + x) * 4, ((y0 + y) * W + (col + i) * CW + x) * 4 + 3); });
        const at = (i) => ({ x0: (col + i) * CW, x1: (col + i) * CW + 5 * S, y0, y1 });
        return { text: read, bbox: { ...at(0), x1: at(real.length - 1).x1 }, symbols: [...read].map((c, i) => ({ text: c, bbox: at(Math.min(i, real.length - 1)) })) };
      });
      return { words: ws, bbox: { x0: 0, x1: W, y0, y1 } };
    });
    return { lines, pic: { px, w: W, h: H } };
  };
  const row = (code, name, real, read = real) => [[code, code, 0], [name, name, 14], [real, read, 52 - real.length]];
  const good = [row('012345678905', 'RICE', '4.49'), row('036000291452', 'SOUP', '12.99'), row('049000006346', 'BREAD', '3.50'), row('078000082401', 'SALSA', '6.25'), row('012345678905', 'BEANS', '7.18')];
  const says = (...rows) => R.sharpen([print([...good, ...rows])])[0].split('\n').slice(good.length);
  same('a 5 read as 8', says(row('012345678905', 'SAUCE', '2.59', '2.89')), ['012345678905 SAUCE 2.59']);
  same('a right one stays', says(row('012345678905', 'SAUCE', '2.89'), row('012345678905', 'TEA', '3.60')), ['012345678905 SAUCE 2.89', '012345678905 TEA 3.60']);
  same('a letter for a digit', says(row('012345678905', 'OIL', '5.79', 'B.79')), ['012345678905 OIL 5.79']);
  same('a price in pieces', says(row('012345678905', 'APPLES', '7.99', '1.9')), ['012345678905 APPLES 7.99']);
  same('all of the price or none of it', says(row('012345678905', 'ROAST', '1234567.99', 'TE')), ['012345678905 ROAST TE']);
  same('no price printed, none made up', says([['012345678905', '012345678905', 0], ['APPLES', 'APPLES', 14]]), ['012345678905 APPLES']);
  // nothing proven on the receipt: nothing to go by, nothing changed
  same('no proof, no change', R.sharpen([print([[['RICE', 'RICE', 14], ['2.59', '2.89', 48]], [['SOUP', 'SOUP', 14], ['4.49', '4.49', 48]]])])[0], 'RICE 2.89\nSOUP 4.49');
}

// ---- ordinary groceries aren't "corrected" into other words
for (const w of ['Mint', 'Tacos', 'Mayo', 'Masa', 'Plate', 'Bakery Bread', 'Glue', 'Donuts', 'Bin Bags']) same(`list: ${w}`, R.parseList(w), [w]);
for (const w of ['MINT', 'TACOS', 'DATES', 'PLATES', 'CURRY']) same(`receipt: ${w}`, R.cleanName(w), w.toLowerCase());

console.log(bad ? `${bad} of ${n} wrong` : `All ${n} right`);
process.exit(bad ? 1 : 0);
