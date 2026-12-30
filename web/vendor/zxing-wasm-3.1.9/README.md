# zxing-wasm 3.1.9 (the reader only)

Reads barcodes in the browser where it has no `BarcodeDetector` (iPhone, most desktops). Loaded by `web/barcode.js` when
scanning starts, never before. Nothing in it is changed; only `zxing-reader.js` has another name.

- From: https://registry.npmjs.org/zxing-wasm/-/zxing-wasm-3.1.9.tgz (npm's sha512: `JcAPYEebzxAg739eg3d3x9CQEFFDL/kjeFExjAT976w2ULqdOz5spxSZhi+QC/Ge8vF6Q8jGHhNsjGtoNSeu/Q==`, checked)
- `zxing-reader.js` = `dist/iife/reader/index.js`, sha256 `456a27a109cfc6019695f19de634e8aac9e92b0b984757036de467a3c4f31057`
- `zxing_reader.wasm` = `dist/reader/zxing_reader.wasm`, sha256 `98354cd653ca45dd875673c34ab4b0e995672f3eda758d6ab79a1ed8b77811f1`
- Licences: zxing-wasm is MIT (https://github.com/Sec-ant/zxing-wasm, `LICENSE-zxing-wasm.txt`); ZXing-C++ inside it is
  Apache 2.0 (https://github.com/zxing-cpp/zxing-cpp, `LICENSE-zxing-cpp.txt`).

A new version goes in a new folder, with the path in `web/barcode.js`; the two files must be of the same version.
