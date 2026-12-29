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
same('shop lines', short(shop), [['donut', '4 each', 4.76], ['goat truffle', '1 each', 4.99], ['friskies cat food pate', '1 each', 9.75], // 9.75 = the sum so far, yet no total
  ['carapelli extra virgin olive oil', '1 each', 10.89], ['scotch brite sponge', '2 each', 13.58], ['san giorgio spaghetti', '1 each', 1.69]]);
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

// ---- ordinary groceries aren't "corrected" into other words
for (const w of ['Mint', 'Tacos', 'Mayo', 'Masa', 'Plate', 'Bakery Bread', 'Glue', 'Donuts', 'Bin Bags']) same(`list: ${w}`, R.parseList(w), [w]);
for (const w of ['MINT', 'TACOS', 'DATES', 'PLATES', 'CURRY']) same(`receipt: ${w}`, R.cleanName(w), w.toLowerCase());

console.log(bad ? `${bad} of ${n} wrong` : `All ${n} right`);
process.exit(bad ? 1 : 0);
