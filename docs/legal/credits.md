# Credits (DRAFT: becomes Settings → About → Credits)

[APP NAME] uses photos and data from these sources. Thank you to everyone who shares their work.

## Photos

- **Wikimedia Commons**: many recipe photos. Each photo shows its author and licence (CC0, public domain,
  CC BY or CC BY-SA) under the picture, with a link to the original. CC BY-SA photos are shown unchanged.
  Licences: https://creativecommons.org/licenses/
- **Fluent Emoji** (https://github.com/microsoft/fluentui-emoji) by Microsoft: the food and dish icons, some recoloured.
  MIT License, Copyright (c) Microsoft Corporation.

## Nutrition and food data

- **USDA FoodData Central**: most nutrition numbers. U.S. Department of Agriculture, Agricultural Research Service. FoodData Central.
  https://fdc.nal.usda.gov. Public domain (CC0 1.0).
- **Open Food Facts**: some packaged foods found with **Search online** or **Scan barcode**. Contains information from
  Open Food Facts (https://openfoodfacts.org), which is made available here under the Open Database License (ODbL)
  (https://opendatacommons.org/licenses/odbl/1-0/); individual contents under the Database Contents License
  (https://opendatacommons.org/licenses/dbcl/1-0/). We use the name, brand, serving and nutrition, and no pictures. The app
  shortens names and works the numbers out per serving; how is in https://github.com/cmheisner/meal-prep (`server/online_foods.py`). Such a food says
  "Open Food Facts" in the food list and when you log it.
  [LAWYER: a food found there is saved in the household's own food list, next to foods from other sources, marked with where it came
  from. Is that list a "derivative database" that must be offered under ODbL (4.4, 4.6), a collective database (4.5), or too small a part to
  matter (6.2)? The mark makes it possible to hand out just that part.]
- Added-sugar limits: American Heart Association.

## Software

- **Tesseract.js**: on-phone text reading for receipts and labels (Apache 2.0).
- Barcode reading, where the browser can't do it itself: zxing-wasm 3.1.9 (MIT, Ze-Zheng Wu) with ZXing-C++ (Apache 2.0).
- [List the other open-source libraries and their licences before release.]

## AI

Photo scanning uses Claude by Anthropic.
