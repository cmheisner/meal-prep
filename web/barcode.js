// Product barcodes (EAN-13, EAN-8, UPC-A, UPC-E), read on this device: the picture never leaves it. The browser's own
// BarcodeDetector where it knows all four; elsewhere (iPhone, most desktops) zxing-wasm from vendor/, loaded the first time.
//   Barcode.valid(digits, kind)       is it a whole number with the right check digit
//   Barcode.read(file)                -> { code, kind } from a photo; throws a plain message when there is none
//   Barcode.camera(video, { onCode, onState }) -> { start(), stop(), light(on) }; see below
// kind = 'upc_e' | 'ean_8' | 'ean_13' | 'upc_a' | '' (typed: unknown). The server makes them one number (server/barcodes.py).
(function (root) {
  const LIB = 'vendor/zxing-wasm-3.1.9/';
  const KINDS = ['ean_13', 'ean_8', 'upc_a', 'upc_e'];

  const checked = (d) => { let s = 0; for (let i = 2; i <= d.length; i++) s += d[d.length - i] * (i % 2 ? 1 : 3); return (10 - s % 10) % 10 === Number(d[d.length - 1]); };
  const upcE = (d) => { const x = d.slice(1, 6), n = d[6]; return d[0] + (n < '3' ? x.slice(0, 2) + n + '0000' + x.slice(2) : n === '3' ? x.slice(0, 3) + '00000' + x.slice(3) : n === '4' ? x.slice(0, 4) + '00000' + x[4] : x + '0000' + n) + d[7]; };
  function valid(code, kind = '') {
    if (!/^(\d{8}|\d{12,13})$/.test(code) || !Number(code)) return false;
    if (code.length > 8) return checked(code);
    return (kind !== 'upc_e' && checked(code)) || (kind !== 'ean_8' && code[0] < '2' && checked(upcE(code)));
  }

  // ---- the two readers: canvas -> { code, kind } or null
  let native; // undefined = not asked yet
  async function ownReader() {
    if (native !== undefined) return native;
    try {
      const can = await root.BarcodeDetector.getSupportedFormats();
      native = KINDS.every((k) => can.includes(k)) ? new root.BarcodeDetector({ formats: KINDS }) : null;
    } catch { native = null; }
    return native;
  }
  let lib = null; // a promise while it loads; a failed load is tried again the next time
  const loadLib = () => (lib = lib || (async () => {
    if (!root.ZXingWASM) {
      await new Promise((ok, no) => {
        const x = document.createElement('script');
        x.src = LIB + 'zxing-reader.js'; x.onload = ok; x.onerror = no;
        document.head.append(x);
      });
    }
    const wasm = await (await fetch(LIB + 'zxing_reader.wasm')).arrayBuffer();
    // offline, a file that isn't kept here is answered with the app's page
    if (!root.ZXingWASM || new Uint8Array(wasm)[0] !== 0 || new Uint8Array(wasm)[1] !== 0x61) throw new Error('not the reader');
    await root.ZXingWASM.prepareZXingModule({ overrides: { wasmBinary: wasm }, fireImmediately: true });
  })().catch((e) => { lib = null; console.warn(e); throw new Error('The barcode reader couldn’t be loaded. Check your connection, or type the number.'); }));
  const found = (code, kind) => (valid(code, kind) ? { code, kind } : null);
  async function look(canvas) {
    const own = await ownReader();
    if (own) {
      try {
        for (const r of await own.detect(canvas)) { const x = found(r.rawValue, r.format); if (x) return x; }
        return null;
      } catch (e) { console.warn(e); native = null; } // it says it can, and then can't: the library from now on
    }
    await loadLib();
    const img = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
    for (const r of await root.ZXingWASM.readBarcodes(img, { formats: ['EAN13', 'EAN8', 'UPCA', 'UPCE'], tryHarder: true })) {
      const x = r.isValid === false ? null : found(r.text, { EAN13: 'ean_13', EAN8: 'ean_8', UPCA: 'upc_a', UPCE: 'upc_e' }[r.format] || '');
      if (x) return x;
    }
    return null;
  }
  // Part of a picture (sx, sy, sw, sh), drawn w wide and turned.
  function cut(src, [sx, sy, sw, sh], w, turn = 0, to = document.createElement('canvas')) {
    const h = Math.round(sh * w / sw), side = turn ? Math.ceil(Math.hypot(w, h)) : 0;
    to.width = side || w; to.height = side || h;
    const g = to.getContext('2d', { willReadFrequently: true });
    g.translate(to.width / 2, to.height / 2); g.rotate(turn * Math.PI / 180);
    g.drawImage(src, sx, sy, sw, sh, -w / 2, -h / 2, w, h);
    return to;
  }

  const NONE = 'No barcode found in that photo. Try closer and straight, or type the number under it.';
  async function viaImage(file) {
    const x = new Image(), url = URL.createObjectURL(file);
    try {
      x.src = url; await x.decode();
      const cv = document.createElement('canvas'); cv.width = x.naturalWidth; cv.height = x.naturalHeight;
      cv.getContext('2d').drawImage(x, 0, 0);
      return cv;
    } catch { throw new Error('That photo can’t be opened here.'); } finally { URL.revokeObjectURL(url); }
  }
  async function read(file) {
    let img;
    try { img = await createImageBitmap(file, { imageOrientation: 'from-image' }); } catch { img = await viaImage(file); } // an older Safari
    try {
      const all = [0, 0, img.width, img.height], big = Math.max(img.width, img.height);
      const width = (max) => Math.max(1, Math.round(img.width * Math.min(1, max / big)));
      const mid = [img.width / 4, img.height / 4, img.width / 2, img.height / 2];
      const tries = [[all, width(1600), 0], [all, width(2600), 0], [all, width(900), 0], [mid, width(1600), 0],
        ...[25, -25, 45, -45].map((t) => [all, width(1600), t]), [all, width(500), 0]];
      for (const [part, w, turn] of tries) { const x = await look(cut(img, part, w, turn)); if (x) return x; }
    } finally { img.close?.(); }
    throw new Error(NONE);
  }

  // The live camera. onCode({ code, kind }) once, with the camera stopped, after two readings that agree. onState(name):
  // 'start', 'on', 'off', 'dark', 'light' (bright enough again), 'slow' (nothing after a while), or why there is no camera:
  // 'refused', 'none', 'busy', 'insecure', 'reader' (the library didn't load).
  // Whoever opens it stops it; it also stops when the page is put away, and starts again when the page is back.
  function camera(video, { onCode, onState }) {
    let stream = null, run = 0, back = false;
    const end = (s) => s && s.getTracks().forEach((t) => t.stop());
    function stop() { run++; back = false; end(stream); stream = null; video.srcObject = null; }
    function away() { if (stream || back) { stop(); back = true; onState('off'); } }
    const seen = () => { if (document.hidden) away(); else if (back) start(); };
    document.addEventListener('visibilitychange', seen);
    root.addEventListener('pagehide', away);
    async function start() {
      stop();
      if (!video.isConnected) return; // its sheet is gone
      onState('start');
      const my = run, mine = () => my === run && video.isConnected;
      if (!root.isSecureContext || !navigator.mediaDevices?.getUserMedia) return onState('insecure');
      back = true; // hidden while the question is up: asked again when the page is back
      let got;
      try {
        got = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } } });
      } catch (e) {
        if (!mine()) return;
        back = false;
        return onState({ NotAllowedError: 'refused', SecurityError: 'refused', NotFoundError: 'none', OverconstrainedError: 'none' }[e.name] || 'busy');
      }
      if (!mine()) return end(got); // closed, or put away, before the answer
      stream = got; back = false; video.srcObject = got;
      const track = got.getVideoTracks()[0];
      track.onended = () => { if (mine()) { stop(); onState('off'); } }; // the phone took it away
      track.applyConstraints?.({ advanced: [{ focusMode: 'continuous' }] }).catch(() => {});
      try { await video.play(); } catch { /* a newer start, or the page is going */ }
      if (!mine()) return;
      onState('on', !!track.getCapabilities?.().torch);
      const cv = document.createElement('canvas'), tiny = document.createElement('canvas');
      let last = '', n = 0, dark = false;
      const began = Date.now(); let slow = false;
      while (mine()) {
        const w = video.videoWidth, h = video.videoHeight;
        if (w && h) {
          // What's inside the frame on screen (the middle), then all of it, then turned: a tilted code
          const mid = [w * .1, h * .2, w * .8, h * .6], [part, turn] = [[mid, 0], [[0, 0, w, h], 0], [mid, 25], [mid, 0], [mid, -25]][n % 5];
          let x;
          try { x = await look(cut(video, part, Math.min(1280, Math.round(part[2])), turn, cv)); }
          catch { if (mine()) { stop(); onState('reader'); } return; }
          if (!mine()) return;
          if (x && x.code === last) { stop(); return onCode(x); }
          if (x) last = x.code;
          if (n++ % 6 === 0) {
            const p = cut(video, [0, 0, w, h], 32, 0, tiny).getContext('2d').getImageData(0, 0, tiny.width, tiny.height).data;
            let sum = 0; for (let i = 0; i < p.length; i += 4) sum += (p[i] + p[i + 1] + p[i + 2]) / 3;
            const now = sum / (p.length / 4) < 45;
            if (now !== dark) { dark = now; onState(dark ? 'dark' : 'light'); }
          }
          if (!slow && Date.now() - began > 12000) { slow = true; if (!dark) onState('slow'); }
        }
        await new Promise((ok) => setTimeout(ok, 90));
      }
      // The sheet is gone, however that went
      if (my === run) stop();
    }
    return {
      start, stop,
      close() { stop(); document.removeEventListener('visibilitychange', seen); root.removeEventListener('pagehide', away); },
      light: (on) => stream?.getVideoTracks()[0].applyConstraints({ advanced: [{ torch: on }] }),
    };
  }
  const api = { valid, read, camera };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Barcode = api;
})(typeof window === 'undefined' ? globalThis : window);
