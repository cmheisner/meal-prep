// Keeps the app shell available offline. Network first so new deploys show up
// right away (no-cache skips the browser's 10-minute copy); API calls (other origin) are never touched.
const CACHE = 'mealprep-shell-v178';
const SHELL = ['./', 'index.html', 'app.css', 'app.js', 'shared.js', 'receipt.js', 'label.js', 'barcode.js', 'varieties.js', 'swaps.js', 'recipeparse.js', 'reheat.js', 'foodicons.js', 'manifest.json', 'icons/icon.svg', 'fonts/nunito.woff2', 'fonts/fredoka.woff2'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname.includes('/api/')) return;
  e.respondWith(
    fetch(e.request.url, { cache: 'no-cache' }).then((res) => {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put(e.request, copy));
      return res;
    }).catch(() => caches.match(e.request).then((r) => r || caches.match('index.html')))
  );
});
