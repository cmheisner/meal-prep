'use strict';
/* Meal Prep web app. Vanilla JS, no build step.
 * Talks to the FastAPI server on the home PC (server/app.py) through the cloudflared
 * tunnel. The tunnel URL changes on restart, so it is re-read from a GitHub Gist
 * when a request fails (same pattern as the SmartCamper Android app). */

// ------------------------------------------------------------------ helpers
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const todayISO = () => isoDate(new Date());
function isoDate(d) { const z = new Date(d.getTime() - d.getTimezoneOffset() * 60000); return z.toISOString().slice(0, 10); }
function addDays(iso, n) { const d = new Date(iso + 'T12:00:00'); d.setDate(d.getDate() + n); return isoDate(d); }
function fmtDay(iso, opts = { weekday: 'short', month: 'short', day: 'numeric' }) { return new Date(iso + 'T12:00:00').toLocaleDateString(undefined, opts); }
const round = (n) => (n == null || n === '' || isNaN(n) ? '' : Math.round(Number(n)));
// A meal (slot) is when something was had; a recipe's category is what it is. `good_for` on a recipe
// lists the meals it suits, for browsing and filling the plan.
const SLOTS = ['Breakfast', 'Lunch', 'Dinner', 'Snack', 'Drinks'];
const GOOD_FOR = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];
const CATEGORIES = ['Mains', 'Sides', 'Snacks', 'Desserts', 'Baking', 'Smoothies', 'Drinks', 'Cocktails', 'Meal Prep'];
const isDrink = (r) => !!r && (r.category === 'Drinks' || r.category === 'Cocktails');
const goodFor = (r) => String((r && r.good_for) || '').split(',').filter((x) => GOOD_FOR.includes(x));
const timeSlot = () => { const h = new Date().getHours(); return h < 10.5 ? 'Breakfast' : h < 15 ? 'Lunch' : h < 21 ? 'Dinner' : 'Snack'; };
// The meal to offer when none was tapped: where this person last logged the recipe, else Drinks for a
// drink, else the time of day.
const usualSlot = (r, last) => (r && last && last[r.id]) || (isDrink(r) ? 'Drinks' : timeSlot());
async function lastSlots(pid) {
  if (!pid) return {};
  try { return await GET(`/api/diary/last-slots?profile_id=${pid}`); } catch { return {}; } // offline
}
// Each category gets its own colour ring and label on cards (app.css .cat-*). Unknown ones fall back to neutral.
function catClass(c) {
  const k = String(c || '').toLowerCase();
  const hit = [['cocktail', 'cocktail'], ['juice', 'juice'], ['smoothie', 'juice'], ['drink', 'drink'], ['breakfast', 'breakfast'], ['brunch', 'breakfast'],
    ['lunch', 'lunch'], ['dinner', 'dinner'], ['main', 'dinner'], ['snack', 'snack'], ['side', 'side'], ['dessert', 'dessert'], ['cake', 'dessert'],
    ['bak', 'baking'], ['bread', 'baking'], ['prep', 'prep']].find(([w]) => k.includes(w));
  return 'cat-' + (hit ? hit[1] : 'other');
}
const catPill = (c) => (c ? `<span class="catpill ${catClass(c)}">${esc(c)}</span>` : '');
function daysUntil(iso) { return Math.round((new Date(iso + 'T12:00:00') - new Date(todayISO() + 'T12:00:00')) / 864e5); }
const AISLES = ['Produce', 'Meat & Seafood', 'Dairy & Eggs', 'Bakery & Bread', 'Baking', 'Pantry & Spices', 'Frozen', 'Drinks', 'Household', 'Other'];

const P = 'M'; // svg path shorthand guard
const ICONS = {
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-6.5 8-6.5s8 2.5 8 6.5"/>',
  barcode: '<path d="M3 5v14M7 5v14M11 5v14M14 5v14M17.5 5v14M21 5v14"/>',
  tag: '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
  home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  book: '<path d="M4 4.5A2.5 2.5 0 0 1 6.5 2H20v17H6.5A2.5 2.5 0 0 0 4 21.5z"/><path d="M4 21.5A2.5 2.5 0 0 1 6.5 19H20v3H6.5"/>',
  cart: '<circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/><path d="M2 3h3l2.7 12.2a1 1 0 0 0 1 .8h9.6a1 1 0 0 0 1-.8L21 7H6"/>',
  cal: '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  more: '<circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/>',
  diary: '<path d="M8 3h11a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H8"/><path d="M4 3h4v18H4zM12 8h5M12 12h5"/>',
  heart: '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 1 0-7.8 7.8L12 21.2l8.8-8.8a5.5 5.5 0 0 0 0-7.8z"/>',
  photo: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/>',
  bulb: '<path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  swap: '<path d="M7 4 3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"/>',
  left: '<path d="m15 18-6-6 6-6"/>',
  right: '<path d="m9 18 6-6-6-6"/>',
  fork: '<path d="M7 2v20M4 2v6a3 3 0 0 0 6 0V2M17 2c-2 1-3 4-3 7v4h3M17 2v20"/>',
  rotate: '<path d="M20 12a8 8 0 1 1-2.3-5.7L20 8.5"/><path d="M20 3.5v5h-5"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 1 1 3 3L7 19l-4 1 1-4z"/>',
  star: '<path d="m12 2 3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z"/>',
  crown: '<path d="m3 8 4.5 4L12 5l4.5 7L21 8l-2 11H5z"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/>',
  up: '<path d="m18 15-6-6-6 6"/>', down: '<path d="m6 9 6 6 6-6"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12"/>',
  copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  spark: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M5.6 18.4l2.8-2.8M15.6 8.4l2.8-2.8"/>',
  fridge: '<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M5 10h14M8.5 5v2M8.5 13v3"/>',
  snow: '<path d="M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7M9 4l3 2 3-2M9 20l3-2 3 2"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  box: '<path d="M21 8 12 3 3 8v8l9 5 9-5zM3 8l9 5 9-5M12 13v8"/>',
  camera: '<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/>',
  image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  flame: '<path d="M12 22c4 0 7-2.7 7-7 0-3.5-2.2-6-4-8 0 2.5-1.3 4-3 4 .7-3.4-.8-6.5-3-9C9 6 5 9.2 5 15c0 4.3 3 7 7 7z"/>',
  bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  dice: '<rect x="3" y="3" width="18" height="18" rx="4"/><circle cx="8.5" cy="8.5" r="1.2" fill="currentColor"/><circle cx="15.5" cy="15.5" r="1.2" fill="currentColor"/><circle cx="15.5" cy="8.5" r="1.2" fill="currentColor"/><circle cx="8.5" cy="15.5" r="1.2" fill="currentColor"/><circle cx="12" cy="12" r="1.2" fill="currentColor"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  filter: '<path d="M3 5h18l-7 8v5l-4 2v-7z"/>',
  sliders: '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
  sort: '<path d="M3 6h18M6 12h12M10 18h4"/>',
  play: '<path d="M7 4.5v15l12-7.5z"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  drop: '<path d="M12 2.5s7 7.5 7 12.5a7 7 0 0 1-14 0c0-5 7-12.5 7-12.5z"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7L12 5"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7L12 19"/>',
  pin: '<path d="M12 21.5s7-6.6 7-11.8a7 7 0 0 0-14 0c0 5.2 7 11.8 7 11.8z"/><circle cx="12" cy="9.7" r="2.6"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="m3.5 6 1 1 2-2M3.5 12l1 1 2-2M3.5 18l1 1 2-2"/>',
  receipt: '<path d="M5 2h14v20l-3-2-2 2-2-2-2 2-2-2-3 2zM9 7h6M9 11h6"/>',
  chef: '<path d="M6 13.9A4 4 0 0 1 7.5 6a5 5 0 0 1 9 0A4 4 0 0 1 18 13.9V20H6z"/><path d="M6 17h12"/>',
};
const icon = (n) => `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n] || ''}</svg>`;
// What ends a row that can be tapped: it opens something (GO), opens a menu (DOTS) or adds it (PLUS).
const GO = `<span class="go" aria-hidden="true">${icon('right')}</span>`, DOTS = GO.replace(icon('right'), icon('more')), PLUS = GO.replace(icon('right'), icon('plus'));

// ------------------------------------------------------------------ settings
const S = {
  get(k, d = null) { try { const v = localStorage.getItem('mp.' + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { localStorage.setItem('mp.' + k, JSON.stringify(v)); },
};
// The legal pages (docs/legal, drafts until release; on the app's own domain at launch) and the health line shown at
// sign-up and in Settings → About (backlog item 5, "In the app").
const LEGAL = 'https://github.com/cmheisner/meal-prep/blob/main/docs/legal/';
const NOT_ADVICE = 'Calories and nutrition here are estimates and a guide, not medical advice.';
const legalLinks = (credits = false) => [['privacy-policy', 'Privacy policy'], ['terms-of-use', 'Terms of use'], ...(credits ? [['credits', 'Credits']] : [])]
  .map(([f, t]) => `<a href="${LEGAL}${f}.md" target="_blank" rel="noopener">${t}</a>`).join(' · ');
const SERVED_BY_API = location.pathname.startsWith('/app/');
const apiBase = () => (S.get('apiBase') || (SERVED_BY_API ? location.origin : '')).replace(/\/+$/, '');

const state = { version: null, offline: false, connected: null, profiles: [], editing: false, modal: false, recipeScale: {}, cookMods: {}, cookTouched: {}, cookStale: {}, modTotals: {}, always: null, cookSlot: {}, counts: S.get('counts', {}) };

// Theme: 'auto' follows the system, or pick light/dark in Settings.
function applyTheme() { const t = S.get('theme', 'auto'); if (t === 'auto') document.documentElement.removeAttribute('data-theme'); else document.documentElement.dataset.theme = t; }
applyTheme();

// ------------------------------------------------------------------ API
class ApiError extends Error { constructor(msg, status, network) { super(msg); this.status = status; this.network = network; } }

async function rawFetch(base, path, opts = {}) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), opts.timeout || 15000);
  const bearer = S.get('authToken');
  const headers = bearer ? { Authorization: 'Bearer ' + bearer } : {};
  if (S.get('scanToken')) headers['X-Scan-Token'] = S.get('scanToken');
  let body = opts.body;
  if (body && !(body instanceof FormData)) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(body); }
  let res;
  try {
    res = await fetch(base + path, { method: opts.method || 'GET', headers, body, signal: ctl.signal, cache: 'no-store' });
  } catch (e) {
    throw new ApiError('Cannot reach the server', 0, true);
  } finally { clearTimeout(t); }
  // cloudflared answers 502/530 when the tunnel is up but the PC side is not
  if ([502, 503, 504, 530].includes(res.status)) throw new ApiError('Server offline (' + res.status + ')', res.status, true);
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch { /* not json */ }
    // The account's sign-in ended (signed out from another device, password reset, account deleted, 180 days unused), and
    // no new one just happened here. Other 401s (a wrong owner PIN, a scan token turned off) are not about the sign-in.
    if (res.status === 401 && bearer && bearer === S.get('authToken') && /^sign in/i.test(msg) && !opts.noSignOut && !state.leaving) { signOut(); setTimeout(() => { location.hash = '#/join'; }, 0); msg = 'Signed out. Sign in again.'; }
    // Signed in, but not in a household yet (or the email isn't confirmed): the Join page finishes that.
    if (res.status === 412 && !opts.noSignOut) setTimeout(() => { location.hash = '#/join'; }, 0);
    // About someone who got their own account, was removed, or stopped sharing: the page still shows how it was.
    if ([404, 409].includes(res.status) && /has their own account|isn't in your household any more|keeps their .* private/.test(msg)) setTimeout(peopleChanged, 0);
    throw new ApiError(msg, res.status, false);
  }
  if (opts.blob) return res.blob();
  return res.json();
}

// The GitHub API allows 60 unauthenticated calls an hour, so lookups back off while the
// PC is off: 15 s after the first failure, then doubling up to 10 minutes.
let gistRefreshAt = 0, gistMisses = 0;
async function refreshFromGist({ force = false } = {}) {
  const g = (S.get('gistUrl') || '').trim();
  const wait = gistMisses ? Math.min(600000, 15000 * 2 ** (gistMisses - 1)) : 0;
  if (!g || (!force && Date.now() - gistRefreshAt < wait)) return false;
  gistRefreshAt = Date.now();
  try {
    const url = await Shared.gistAddress(g);
    if (url && url !== apiBase()) {
      S.set('apiBase', url);
      gistMisses = 0;
      return true;
    }
  } catch { /* gist unreachable */ }
  gistMisses++;
  return false;
}

async function api(path, opts = {}) {
  const method = opts.method || 'GET';
  const base = apiBase();
  try {
    if (!base) { if (await refreshFromGist()) return api(path, opts); throw new ApiError('Server not set up yet. Open Settings.', 0, true); }
    const data = await rawFetch(base, path, opts);
    setConnected(true);
    gistMisses = 0;
    if (method === 'GET' && !opts.blob && !opts.nocache && !state.leaving) { try { localStorage.setItem('mp.cache.' + path, JSON.stringify(data)); } catch { /* full */ } }
    if (method !== 'GET') setTimeout(refreshCounts, 150);
    return data;
  } catch (e) {
    if (e.network && !opts._retried && (await refreshFromGist())) return api(path, { ...opts, _retried: true });
    if (e.network) setConnected(false);
    if (e.network && method === 'GET' && !opts.blob && !opts.nocache) {
      const c = localStorage.getItem('mp.cache.' + path);
      if (c) return JSON.parse(c);
    }
    throw e;
  }
}
const GET = (p) => api(p);
const POST = (p, body) => api(p, { method: 'POST', body: body || {} });
const PUT = (p, body) => api(p, { method: 'PUT', body });
const DEL = (p) => api(p, { method: 'DELETE' });

function setConnected(ok) {
  if (state.connected === ok) return;
  state.connected = ok;
  state.offline = !ok;
  const s = $('#conn');
  if (s) s.innerHTML = connBadge();
  const b = $('#offline-banner');
  if (b) b.classList.toggle('hide', ok);
}
const connBadge = () => state.connected ? '<span class="dot ok" title="Connected to the home PC"></span><span class="sr">Connected</span>' : `<span class="dot ${state.connected === false ? 'bad' : ''}"></span>${state.connected === false ? 'Offline' : '...'}`;

// photos need the sign-in header, so they are fetched as blobs
const photoCache = new Map();
async function photoURL(id) {
  if (!id) return null;
  if (photoCache.has(id)) return photoCache.get(id);
  const p = api(`/api/photos/${id}/file`, { blob: true }).then((b) => URL.createObjectURL(b)).catch(() => null);
  photoCache.set(id, p);
  return p;
}
function hydratePhotos(root = document) {
  $$('img[data-photo]', root).forEach(async (img) => {
    const u = await photoURL(Number(img.dataset.photo));
    if (u) img.src = u; else img.remove();
  });
}

// Step media: a step's own picture or uploaded clip (photo_id + media_type), or a video link
// (video_url: YouTube, Vimeo or a video file; "#t=20,35" plays seconds 20-35 of a file, looped).
const isHttp = (u) => /^https?:\/\//i.test(u || '');
const isClip = (s) => /^video\//.test((s && s.media_type) || '');
function ytSecs(x) {
  if (!x) return 0;
  if (/^\d+$/.test(x)) return Number(x);
  const g = (re) => Number((re.exec(x) || [0, 0])[1]);
  return g(/(\d+)h/) * 3600 + g(/(\d+)m/) * 60 + g(/(\d+)s/);
}
function videoEmbed(u) {
  let m = u.match(/(?:youtube(?:-nocookie)?\.com\/(?:watch\?(?:.*&)?v=|embed\/|shorts\/|live\/)|youtu\.be\/)([\w-]{11})/i);
  if (m) {
    let q; try { q = new URL(u).searchParams; } catch { q = new URLSearchParams(); }
    const start = ytSecs(q.get('start') || q.get('t')), end = ytSecs(q.get('end'));
    return `https://www.youtube-nocookie.com/embed/${m[1]}?rel=0&playsinline=1${start ? '&start=' + start : ''}${end ? '&end=' + end : ''}`;
  }
  m = u.match(/vimeo\.com\/(?:video\/)?(\d+)/i);
  if (m) { const t = u.match(/#t=(\d+)/); return `https://player.vimeo.com/video/${m[1]}${t ? '#t=' + t[1] + 's' : ''}`; }
  return null;
}
// loop: a step clip plays muted on repeat like a GIF; the recipe's own video plays once with sound.
function mediaHTML(st, { loop = true } = {}) {
  const auto = loop ? 'muted autoplay loop' : 'autoplay';
  if (isHttp(st.video_url)) {
    const e = videoEmbed(st.video_url);
    return e ? `<iframe src="${esc(e)}" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen title="Video"></iframe>`
      : `<video src="${esc(st.video_url)}" data-clip controls playsinline ${auto} preload="metadata"></video>`;
  }
  if (!st.photo_id) return '';
  return isClip(st) ? `<video data-vid="${st.photo_id}" controls playsinline ${auto}></video>` : `<img data-photo="${st.photo_id}" alt="" draggable="false">`;
}
function hydrateMedia(root) {
  hydratePhotos(root);
  $$('video[data-vid]', root).forEach(async (v) => { const u = await photoURL(Number(v.dataset.vid)); if (u) v.src = u; else v.remove(); });
  $$('video[data-clip]', root).forEach((v) => {
    const m = (v.getAttribute('src') || '').match(/#t=([\d.]+)(?:,([\d.]+))?/);
    if (!m) return;
    v.loop = false; // the browser stops at the end time; send it back to the start
    if (m[2]) v.addEventListener('timeupdate', () => { if (v.currentTime >= Number(m[2]) - 0.05) { v.currentTime = Number(m[1]); v.play().catch(() => {}); } });
  });
}

// ------------------------------------------------------------------ quantities
const FRACS = [[0, ''], [1 / 8, '1/8'], [1 / 4, '1/4'], [1 / 3, '1/3'], [3 / 8, '3/8'], [1 / 2, '1/2'], [5 / 8, '5/8'], [2 / 3, '2/3'], [3 / 4, '3/4'], [7 / 8, '7/8'], [1, '']];
function fmtNum(n) {
  if (n >= 10) return String(Math.round(n * 2) / 2).replace(/\.0$/, '');
  let w = Math.floor(n); const f = n - w;
  let best = FRACS[0], d = 9;
  for (const fr of FRACS) { if (Math.abs(fr[0] - f) < d) { d = Math.abs(fr[0] - f); best = fr; } }
  if (best[0] === 1) { w += 1; best = FRACS[0]; }
  if (!w && !best[1]) return n > 0 ? '1/8' : '0';
  return [w || '', best[1]].filter(Boolean).join(' ');
}
function parseNum(t) {
  t = t.trim();
  let m = t.match(/^(\d+)\s+(\d+)\/(\d+)$/); if (m) return +m[1] + m[2] / m[3];
  m = t.match(/^(\d+)\/(\d+)$/); if (m) return m[1] / m[2];
  return parseFloat(t);
}
// fmtNum's fraction only when it says the same thing: 1.2 stays 1.2, not 1 1/4.
function numText(v) { const s = fmtNum(v); return Math.abs(parseNum(s) - v) < 0.005 ? s : String(Math.round(v * 100) / 100); }
// The number between a stepper's − and + can be typed too ("1.5" or "1 1/2").
const stepInp = (id, label) => `<input type="text" class="stp" id="${id}" inputmode="decimal" autocomplete="off" aria-label="${label}">`;
// Returns show(), which the − and + buttons call. on = 'change' waits until the typing is finished. zero: 0 is an answer too.
function typedStep(input, get, set, on = 'input', zero = false) {
  const show = () => { input.value = numText(get()); };
  input.onfocus = () => input.select();
  input.addEventListener(on, () => { const v = parseNum(input.value.replace(',', '.')); if ((v > 0 || (zero && v === 0)) && v < 1000) set(v); });
  input.addEventListener('blur', show);
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); input.blur(); } });
  show();
  return show;
}
function scaleQty(q, f) {
  if (!q || f === 1) return q || '';
  return String(q).replace(/\d+\s+\d+\/\d+|\d+\/\d+|\d+(?:\.\d+)?/g, (m) => fmtNum(parseNum(m) * f));
}

// ------------------------------------------------------------------ UI primitives
// action: { label, run }, or a list of them (View and Undo).
// to: the page it is about ('#/grocery', or a function that goes there): a tap on the message opens it. Not offered when
// that page is what you are looking at.
function toast(msg, ms = 2400, action = null, to = null) {
  $$('.toast').forEach((x) => x.remove());
  const t = document.createElement('div');
  t.className = 'toast'; t.setAttribute('role', 'status');
  if (to && (to !== location.hash || layers.length)) {
    t.innerHTML = `<button type="button" class="toast-go"><span>${esc(msg)}</span>${GO}</button>`;
    t.firstChild.onclick = () => { t.remove(); goPage(to); };
    ms = Math.max(ms, 6000);
  } else t.innerHTML = `<span>${esc(msg)}</span>`;
  for (const a of action ? [action].flat() : []) {
    const b = document.createElement('button');
    b.className = 'toast-act'; b.textContent = a.label;
    b.onclick = () => { t.remove(); a.run(); };
    t.appendChild(b);
    ms = Math.max(ms, 6000);
  }
  document.body.appendChild(t);
  setTimeout(() => t.remove(), ms);
}
// To a page from a message, out of whatever sheet is open. One holding unsaved work stays, and says so.
function goPage(to) {
  if (layers.some((l) => l.sticky)) return topLayer().away(true);
  const was = location.hash;
  if (to.startsWith?.('#/diary')) viewPid = null; // it was logged for this device's own person (else diaryPage gives a function)
  if (typeof to === 'function') to(); else location.hash = to;
  if (location.hash !== was) return; // the sheets close with the page they belong to
  [...layers].reverse().forEach((l) => l.close());
  render(); window.scrollTo(0, 0);
}
const diaryPage = (day, pid = 0) => {
  const to = !day || day === todayISO() ? '#/diary' : `#/diary/${day}`;
  if (isMe(pid)) return to;
  return viewedId() === pid && location.hash === to ? null : () => { viewPid = pid; location.hash = to; }; // null: it's on screen
};
function fail(e) { console.error(e); toast(e.message || String(e), 3500); }
// Undo for a toast: run() puts it back on the server, then the page shows it.
const undoBtn = (run) => ({ label: 'Undo', run: async () => { try { await run(); toast('Undone'); refresh(); } catch (e) { fail(e); } } });
// The page drawn again after something was saved from a sheet, but never over a form someone is filling in.
const refresh = () => { if (!state.editing) render(); };
// What saves with one tap must not save twice: until the first tap is done, and for a moment after it (a quick server
// answers before a double tap is over), another one of the same kind does nothing.
const tapped = new Set();
async function once(kind, run) {
  if (tapped.has(kind)) return;
  tapped.add(kind);
  const t = Date.now();
  try { await run(); } finally { setTimeout(() => tapped.delete(kind), Math.max(0, 600 - (Date.now() - t))); }
}

// Background readers. Reading a photo (a receipt, a label, a list, the AI scan) takes seconds, so it runs here while
// the person keeps using the app. One at a time (each text read is heavy on a phone). When one is done a toast says
// so, and a chip above the tab bar stays until it's opened: a later toast would otherwise wipe the only way back.
// A review is never opened by itself, only from the toast or the chip. Jobs live in memory, so a reload drops them
// (see the pending marks below). job = { kind, title, run(progress) -> result, review(result), onFail(e), entryId, light }.
// light: the PC does the work, so it doesn't wait for its turn. front = { tick(p), done(result), fail(e) }: a sheet is
// waiting for it (readPhoto); then it goes first and the tray says nothing. One taken out of bg.jobs ends quietly.
const bg = { jobs: [], running: false };
function bgRead(job, front = null) {
  Object.assign(job, { status: 'queued', pct: 0, front });
  bg.jobs.push(job);
  bgPaint(); bgNext();
  if (!front) bgSay(job);
  return job;
}
const bgSay = (job) => toast(`Reading the ${job.title.toLowerCase()} in the background. Keep going.`, 3500);
function bgNext() {
  const queued = bg.jobs.filter((j) => j.status === 'queued');
  queued.filter((j) => j.light).forEach(bgRun);
  if (bg.running) return;
  const heavy = queued.filter((j) => !j.light), job = heavy.find((j) => j.front) || heavy[0];
  if (!job) return;
  bg.running = true;
  bgRun(job).then(() => { bg.running = false; bgNext(); });
}
async function bgRun(job) {
  let err = null;
  job.status = 'running'; bgPaint();
  try {
    job.result = await job.run((p) => { job.pct = p; if (job.front) job.front.tick(p); else bgPaint(true); });
  } catch (e) { err = e; }
  job.status = 'ready';
  if (!bg.jobs.includes(job)) return;
  const front = job.front;
  if (err || front) bg.jobs = bg.jobs.filter((j) => j !== job);
  bgPaint();
  try {
    if (front) { if (err) front.fail(err); else front.done(job.result); }
    else if (err) { if (job.onFail) job.onFail(err); else fail(err); }
    else toast(`${job.title} is read`, 8000, { label: 'Check it', run: () => bgOpen(job) });
  } catch (e) { fail(e); }
}
function bgOpen(job) {
  if (!bg.jobs.includes(job)) return;
  bg.jobs = bg.jobs.filter((j) => j !== job);
  bgPaint();
  job.review(job.result);
}
function bgPaint(quick) {
  let tray = $('#bgtray');
  if (!tray) { tray = document.createElement('div'); tray.id = 'bgtray'; tray.className = 'bgtray'; tray.setAttribute('role', 'status'); document.body.appendChild(tray); }
  const mine = bg.jobs.filter((j) => !j.front), run = mine.filter((j) => j.status === 'running'), queued = mine.filter((j) => j.status === 'queued').length;
  const texts = run.map((j, i) => bgRunText(j, i ? 0 : queued));
  if (!run.length && queued) texts.push(`${queued} photo${queued === 1 ? '' : 's'} waiting to be read`);
  if (quick) { const ts = $$('.bgrun .bgt', tray); if (ts.length === texts.length) { ts.forEach((t, i) => { t.textContent = texts[i]; }); return; } }
  const ready = mine.filter((j) => j.status === 'ready');
  tray.innerHTML = texts.map((t) => `<div class="bgchip bgrun"><span class="spinner"></span><span class="bgt">${esc(t)}</span></div>`).join('')
    + ready.map((j, i) => `<div class="bgchip"><span class="bgt">${esc(j.title)} is read</span><button class="btn sm primary" data-bgopen="${i}">Check it</button><button class="btn sm ghost" data-bgdrop="${i}">Dismiss</button></div>`).join('');
  $$('[data-bgopen]', tray).forEach((b) => b.onclick = () => bgOpen(ready[Number(b.dataset.bgopen)]));
  $$('[data-bgdrop]', tray).forEach((b) => b.onclick = () => { bg.jobs = bg.jobs.filter((j) => j !== ready[Number(b.dataset.bgdrop)]); bgPaint(); pendRefresh(); });
  pendRefresh();
}
const bgRunText = (j, queued) => `Reading the ${j.title.toLowerCase()}…${j.pct ? ` ${Math.round(j.pct * 100)}%` : ''}${queued ? ` (+${queued} waiting)` : ''}`;
// A diary entry logged while its label is still being read has no calories yet. Which entries (on this device) are
// waiting is kept in localStorage: with a live job the row says "Reading the label…", with none (the app was closed
// or reloaded mid-read) "Label not read", and tapping it opens Edit food to type the numbers or read the label again.
const pendMap = () => S.get('pendingReads', {});
function pendSet(id, info) { const m = pendMap(); m[id] = info; S.set('pendingReads', m); }
function pendDel(id) { const m = pendMap(); if (id in m) { delete m[id]; S.set('pendingReads', m); } }
function pendText(id) {
  if (!(id in pendMap())) return '';
  const job = bg.jobs.find((j) => j.entryId === id);
  return !job ? 'Label not read. Tap to type the numbers or read it again' : job.status === 'ready' ? 'Label read: tap the Check it chip' : 'Reading the label…';
}
function pendRefresh() {
  $$('.drow[data-entry]').forEach((li) => {
    const t = pendText(Number(li.dataset.entry)), sub = $('.sub', li);
    if (t && sub) sub.textContent = t;
  });
}

// Puts the cursor in a text box so typing can start right away. Not on phones, where it would pop up
// the keyboard over the sheet.
function autofocus(el) { if (el && matchMedia('(min-width: 700px)').matches) el.focus(); }
const TEXT_FIELDS = 'input:not([type]), input[type=text], input[type=search], input[type=url], input[type=password], textarea';
// Everything open on top of the page, oldest first: the sheets, and a picture full screen (photoViewer). Only the last
// one reacts to Escape, a tap outside and the phone's Back. A sheet that another was opened from (from:) waits
// underneath, out of sight, exactly as it was left: what was typed, ticked and picked is still there on the way back.
const layers = [];
const topLayer = () => layers[layers.length - 1] || null;
function openLayer(scrim, { sticky = false, from = null, onClose = null, shot = from ? from.shot : null, pid = pidOf(from, shot) } = {}) {
  if (from && !from.open) from = null; // it was closed while this one was loading
  const drop = (x) => {
    x.open = false; layers.splice(layers.indexOf(x), 1); x.scrim.remove();
    if (x.from && x.from.child === x) x.from.child = null;
  };
  const lastOf = (x) => { while (x.child) x = x.child; return x; };
  const settle = () => { state.modal = layers.length > 0; syncHistory(); };
  const paintBack = () => { const b = scrim.querySelector('.sheet-bar > [data-back]'); if (b) b.hidden = !(l.step || l.from); };
  const l = {
    pid, scrim, el: scrim.firstElementChild, sticky, from, onClose, shot, child: null, step: null, deep: 0, open: true, hash: location.hash, onBack: null,
    // Cancel, or finished: this sheet goes, and so does every sheet it came from. close(true) skips its own onClose.
    close(quiet) {
      if (!l.open) return;
      const gone = [];
      for (let x = lastOf(l), up; x; x = up) { up = x.from; drop(x); gone.push(x); }
      settle();
      gone.forEach((x) => { if (x.onClose && !(x === l && quiet === true)) x.onClose(); });
    },
    // Only this sheet goes and the one it came from is back (its onBack() runs, to show what changed).
    leave() {
      if (!l.open) return;
      const p = l.from;
      if (!p) { l.close(); return; }
      const gone = [];
      for (let x = lastOf(l), up; x !== p; x = up) { up = x.from; drop(x); gone.push(x); }
      p.scrim.classList.remove('under');
      if (p.focus && p.focus.isConnected && !(TOUCH && p.focus.matches(TEXT_FIELDS))) p.focus.focus({ preventScroll: true });
      settle();
      gone.forEach((x) => { if (x.onClose) x.onClose(); });
      if (p.onBack) p.onBack();
    },
    // One step back: a step inside this sheet (setBack) first, then the sheet it came from.
    back() {
      if (!l.step) { l.leave(); return; }
      const step = l.step; l.setBack(null); step();
    },
    // For a sheet with steps of its own: what Back does now (deep: how many steps are behind it), or null when there's
    // nothing to go back to inside it.
    setBack(fn, deep = 1) {
      if (!l.open) return;
      l.step = fn || null; l.deep = fn ? deep : 0; paintBack(); syncHistory();
    },
    // Escape, a tap outside or the phone's Back.
    away(phone) {
      if (!l.sticky) l.back();
      else if (phone) toast(scrim.querySelector('[data-close]') ? 'Tap Cancel to close this first' : 'One moment');
    },
  };
  if (from) {
    if (from.child) for (let x = lastOf(from), up; x !== from; x = up) { up = x.from; drop(x); } // a double tap: one next step at a time
    from.child = l; from.focus = document.activeElement;
    from.scrim.classList.add('under');
  }
  document.body.appendChild(scrim); layers.push(l);
  paintBack(); settle();
  return l;
}
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !e.defaultPrevented && layers.length) topLayer().away(); });
window.addEventListener('beforeunload', (e) => { if (layers.some((l) => l.sticky)) { e.preventDefault(); e.returnValue = ''; } });

// The phone's Back does what the Back button does, so every step open on top of the page has its own history entry
// ({ sheet: 1 }, { sheet: 2 }...). syncHistory() evens the two out a moment after something opened or closed, never
// at once: history.back() takes a while, and many sheets close and then go to another page or open the next sheet.
// Entries left behind on the way to another page are skipped when Back gets to them.
const hist = { at: 0, hash: location.hash, moving: 0, timer: 0, again: '' };
const histLevel = () => (history.state && history.state.sheet) || 0;
function syncHistory() { clearTimeout(hist.timer); hist.timer = setTimeout(evenHistory, 0); }
function evenHistory() {
  if (hist.moving) return; // our own way back is still under way; popstate calls this again
  hist.at = histLevel(); hist.hash = location.hash;
  const want = layers.reduce((n, l) => n + 1 + l.deep, 0);
  while (hist.at < want) history.pushState({ sheet: ++hist.at }, '', location.href);
  if (hist.at > want) {
    // no answer (nothing to go back to): drop the mark instead of trying forever
    hist.moving = setTimeout(() => { hist.moving = 0; hist.again = ''; history.replaceState(null, ''); evenHistory(); }, 1000);
    history.go(want - hist.at);
  }
}
window.addEventListener('popstate', () => {
  const was = hist.at, page = location.hash !== hist.hash; // page: went to another page, not one step back here
  hist.at = histLevel(); hist.hash = location.hash;
  if (hist.moving && page && !hist.again) { hist.again = location.hash; return; } // a new page while our way back is under way: that one lands last
  if (hist.moving) {
    clearTimeout(hist.moving); hist.moving = 0;
    if (hist.again) { const to = hist.again; hist.again = ''; if (location.hash !== to) location.hash = to; } // so go there again
  } else if (!page) for (let n = was - hist.at; n > 0 && layers.length; n--) topLayer().away(true);
  syncHistory();
});
// Another page never opens under a sheet that belongs to the last one.
window.addEventListener('hashchange', () => layers.filter((l) => !l.sticky && l.hash !== location.hash).reverse().forEach((l) => l.close()));

// A sheet over the page. from: the sheet it was opened from as the next step; that one is hidden, and Back returns to
// it. Leave it out for a question on top of a sheet (Remove? PIN?), which stays in sight under it.
// sticky: only its own buttons close it (no tap outside, Escape or phone Back), for sheets holding work that would be
// lost, like a photo scan review. shot: the picture it is about (newShot), passed on to the sheets it opens. pid: the person
// without the app whose diary it is about; also passed on, and said on top of every one of those sheets (0: not about a
// diary). Returns { el, close, back, leave, setBack, onBack } (see openLayer).
function sheet(html, { wide = false, cls = '', onClose = null, sticky = false, from = null, shot, pid } = {}) {
  const scrim = document.createElement('div');
  scrim.className = 'scrim' + (sticky ? ' sticky' : '');
  scrim.innerHTML = `<div class="sheet ${wide ? 'wide' : ''} ${cls}" role="dialog" aria-modal="true"><div class="sheet-body">${html}</div></div>`;
  sheetBar(scrim.firstElementChild);
  const s = openLayer(scrim, { sticky, from, onClose, shot, pid });
  if (!isMe(s.pid)) $('.sheet-body', s.el).insertAdjacentHTML('afterbegin', whoseLine(s.pid));
  scrim.addEventListener('click', (e) => {
    if (e.target.closest('[data-back]')) s.back();
    else if (e.target.closest('[data-close]')) {
      const p = e.target.closest('[data-close]').textContent.trim() === 'Cancel' && s.shot;
      s.close(); if (p) lateCancel(p);
    } else if (e.target === scrim) s.away();
  });
  autofocus($$(TEXT_FIELDS, s.el).find((x) => x.getClientRects().length && !x.disabled && !x.readOnly));
  return s;
}
// The bar at the bottom, in the same spot on every sheet: Back left, the main action in the middle, Cancel right. It's
// made from the sheet's own last button row: [data-close] (Cancel, Close, Done) goes right, the last .primary in the
// middle, and the rest (Remove, Take it again, a total) in a row above the bar.
function sheetBar(el) {
  const foot = [...el.querySelectorAll('.foot, .row:has(> [data-close])')].pop();
  if (!foot) return;
  const box = document.createElement('div'); box.className = 'sheet-foot';
  box.innerHTML = `<div class="sheet-extra"></div><div class="sheet-bar"><button type="button" class="btn" data-back hidden>${icon('left')}Back</button></div>`;
  const [extra, bar] = box.children, shut = $$('[data-close]', foot).pop(), main = [...foot.children].filter((x) => x.matches('.btn.primary:not([data-close])')).pop();
  [...foot.children].forEach((x) => { if (x !== shut && x !== main && !x.matches('.spacer')) extra.appendChild(x); });
  if (main) { main.classList.add('sb-main'); main.classList.remove('sm'); bar.appendChild(main); }
  if (shut) { shut.classList.remove('primary', 'ghost', 'sm'); bar.appendChild(shut); }
  foot.remove(); el.appendChild(box);
}
function confirmSheet(msg, okLabel = 'Delete') {
  return new Promise((resolve) => {
    let yes = false; // however it closes, there's an answer
    const s = sheet(`<h2>${esc(msg)}</h2><div class="row end" style="margin-top:14px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">${esc(okLabel)}</button></div>`, { onClose: () => resolve(yes) });
    $('#ok', s.el).onclick = () => { yes = true; s.close(); };
  });
}
// Who uses this device (mp.profileId). Never a guess: if that person is gone, the router sends the
// device to #/join to pick again, so food is never logged into someone else's diary.
function profileId() {
  if (!signedIn()) return null; // not signed in on this device
  const id = S.get('profileId');
  return state.profiles.some((p) => p.id === id) ? id : null;
}
const currentProfile = () => state.profiles.find((p) => p.id === profileId()) || null;
// People without the app (Settings, People): a name nobody signs in as. Everyone in the household keeps the diary, weights
// and details for them, until an invite hands all of it to that person's own account. The server checks it on every write.
const personOf = (pid) => state.profiles.find((p) => p.id === pid) || null;
const noApp = (p) => !!p && p.has_account === false && p.id !== profileId();
// pid = whose diary something is about; none (or 0) is this device's own person.
const isMe = (pid) => !pid || pid === profileId();
const pidOf = (from, shot) => shot?.pid || from?.pid || 0;
const whose = (pid) => (isMe(pid) ? 'your' : `${personOf(pid)?.name || 'their'}'s`);
const forWho = (pid) => (isMe(pid) ? '' : ` for ${personOf(pid)?.name || 'them'}`);
const whoseLine = (pid) => `<p class="whose">${icon('user')}<b>${esc(personOf(pid)?.name || '')}'s diary</b></p>`;
// Whose diary a sheet writes in. Asked once, when it opens, and kept: never looked up again when it saves. Null, with a
// message, when it can't be written in.
function writeFor(pid) {
  const me = profileId();
  if (!me) { toast('Add a person in Health first'); return null; }
  if (isMe(pid)) return me;
  const p = personOf(pid);
  if (noApp(p)) return pid;
  toast(p ? `${p.name} has their own account now, so only they can log for themselves.` : 'That person isn\'t in your household any more.', 4000);
  return null;
}
// The name chips look at another person's diary and health (in memory). What is logged there goes in it only for people
// without the app; for the others the page is view only, and logging is always for this device's own person.
let viewPid = null;
// The people this device's person can look at: themselves, those without the app, and anyone who shares their diary, weight
// or details with the household (Settings → Privacy; all off by default).
const lookable = () => state.profiles.filter((p) => p.id === profileId() || noApp(p) || p.share_diary || p.share_weight || p.share_profile);
const viewedId = () => (lookable().some((p) => p.id === viewPid) && viewPid !== profileId() ? viewPid : profileId());
const viewedProfile = () => state.profiles.find((p) => p.id === viewedId()) || null;
const viewingOther = () => viewedId() !== profileId();
// The person without the app whose diary is on screen: what is added from there (also with the +) is theirs. 0: your own.
const diaryOf = () => (/^#\/(diary|health)\b|^#?\/?$/.test(location.hash) && noApp(viewedProfile()) ? viewedId() : 0);
function profileChips() {
  if (lookable().length < 2) return '';
  const pick = `<label class="whopick"><select class="chip on" data-who aria-label="Whose day to look at">${lookable().map((p) => `<option value="${p.id}" ${p.id === viewedId() ? 'selected' : ''}>${esc(p.name)}${p.id === profileId() ? ' (you)' : ''}</option>`).join('')}</select>${icon('down')}</label>`;
  return pick + viewingBanner();
}
function viewingBanner() {
  const v = viewingOther() && viewedProfile();
  if (noApp(v)) return `<p class="banner row" style="margin-top:10px;gap:8px;flex-wrap:nowrap"><span class="grow">This is <b>${esc(v.name)}</b>'s page. Food you log here goes in their diary.</span><button class="btn sm" data-viewme>Back to me</button></p>`;
  return v ?`<p class="banner row" style="margin-top:10px;gap:8px"><span class="grow">Viewing <b>${esc(v.name)}</b> (view only). Anything you log goes in your own diary.</span>
    <button class="btn sm" data-viewme>Back to me</button></p>` : '';
}
// The name in the diary's greeting, itself the dropdown: an unseen select over the text, so the
// heading stays only as wide as the name shown.
function nameInTitle() {
  const v = viewedProfile();
  if (!v) return '';
  const first = esc(v.name.split(' ')[0]);
  if (lookable().length < 2) return first;
  return `<span class="namepick">${first}${icon('down')}<select data-who aria-label="Whose day to look at">${lookable().map((p) => `<option value="${p.id}" ${p.id === v.id ? 'selected' : ''}>${esc(p.name)}${p.id === profileId() ? ' (you)' : ''}</option>`).join('')}</select></span>`;
}
function bindProfileChips(root) {
  $$('[data-who]', root).forEach((s) => s.onchange = () => { const id = Number(s.value); viewPid = id === profileId() ? null : id; render(); });
  $$('[data-viewme]', root).forEach((b) => b.onclick = () => { viewPid = null; render(); });
}
async function loadProfiles() {
  const was = state.profiles.length ? state.profiles : S.get('cache./api/profiles', []);
  state.profiles = await GET('/api/profiles');
  for (const p of was) if (p.has_account === false && personOf(p.id)?.has_account !== false) forgetPerson(p.id);
  return state.profiles;
}
// Someone without the app has their own account now, or was removed: this device keeps no copy of what it could see of them.
function forgetPerson(pid) {
  for (const k of Object.keys(localStorage)) if (k.startsWith('mp.cache.') && new RegExp(`profile_id=${pid}(?!\\d)|/profiles/${pid}/`).test(k)) localStorage.removeItem(k);
  if (viewPid === pid) viewPid = null;
  bg.jobs = bg.jobs.filter((j) => (j.pid || j.shot?.pid) !== pid); bgPaint();
  photoCache.clear();
}
let peopleAsked = 0;
async function peopleChanged() {
  if (Date.now() - peopleAsked < 3000) return; // never in a circle
  peopleAsked = Date.now();
  try { await loadProfiles(); refresh(); } catch { /* offline */ }
}
function md(text) {
  // tiny markdown: ## headings, - bullets, paragraphs, links
  const out = []; let list = false;
  for (const raw of String(text || '').split('\n')) {
    const line = esc(raw.trim()).replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
    if (/^[-*•]\s/.test(raw.trim())) { if (!list) { out.push('<ul>'); list = true; } out.push(`<li>${line.slice(2)}</li>`); continue; }
    if (list) { out.push('</ul>'); list = false; }
    if (/^#{1,4}\s/.test(raw.trim())) out.push(`<h4>${line.replace(/^#+\s/, '')}</h4>`);
    else if (line) out.push(`<p>${line}</p>`);
  }
  if (list) out.push('</ul>');
  return `<div class="prose">${out.join('')}</div>`;
}

// ------------------------------------------------------------------ shell / nav
const SLOT_EMOJI = { Breakfast: '🍳', Lunch: '🥪', Dinner: '🍝', Snack: '🍎', Drinks: '🥤' };
const NAV = [
  ['diary', 'Food diary', 'diary'], ['recipes', 'Recipes', 'book'], ['grocery', 'Grocery', 'cart'], ['fridge', 'My kitchen', 'fridge'], ['plan', 'Plan', 'cal'],
  ['prices', 'Prices', 'tag'],
  ['health', 'Health', 'heart'], ['photos', 'Photos', 'photo'], ['notes', 'Ideas & notes', 'bulb'],
  ['settings', 'Settings', 'gear'],
];
// The tab bar, with the round + in the middle (addMenu); short names, seven have to fit a phone.
const TABS = [['diary', 'Diary'], ['recipes', 'Recipes'], ['plan', 'Plan'], null, ['grocery', 'Grocery'], ['fridge', 'Kitchen'], ['more', 'More']];
// Nav counts: open grocery items, and kitchen food that has expired (red) or should be used soon (amber).
// The sidebar spells them out under the label ("2 expired · 2 use soon"); the tab bar shows one bubble.
function navCounts(k) {
  const c = state.counts || {};
  if (k === 'grocery' && c.grocery_open) return { n: c.grocery_open, cls: '', ic: 'cart', parts: [['', `${c.grocery_open} to buy`]] };
  if (k === 'fridge' && c.fridge_alerts) {
    const x = Math.min(c.fridge_expired || 0, c.fridge_alerts), soon = c.fridge_alerts - x;
    return { n: c.fridge_alerts, cls: x ? 'bad' : 'alert',
      parts: [...(x ? [['bad', `${x} expired`, x, 'x']] : []), ...(soon ? [['alert', `${soon} use soon`, soon, 'clock']] : [])] };
  }
  return null;
}
// Sidebar: one pill per kind, with an icon. Tab bar: one bubble with the total, red if anything has expired.
function badge(k, side) {
  const v = navCounts(k); if (!v) return '';
  const say = v.parts.map((p) => p[1]).join(', ');
  if (!side) return `<span class="nbadge ${v.cls}" title="${say}" aria-label="${say}">${v.n}</span>`;
  if (k === 'grocery') return `<span class="nbadge" title="${say}" aria-label="${say}">${icon('cart')}${v.n}</span>`;
  return `<span class="nbadge-set">${v.parts.map(([c, t, n, ic]) => `<span class="nbadge ${c}" title="${t}" aria-label="${t}">${icon(ic)}${n}</span>`).join('')}</span>`;
}
const navSub = (k) => { const v = navCounts(k); return v ? `<small class="nsub">${v.parts.map(([c, t]) => `<span class="${c}">${t}</span>`).join('')}</small>` : ''; };
function updateBadges(counts) {
  if (!counts) return;
  state.counts = { grocery_open: counts.grocery_open || 0, fridge_alerts: counts.fridge_alerts || 0, fridge_expired: counts.fridge_expired || 0 };
  S.set('counts', state.counts);
  $$('[data-nav]').forEach((a) => {
    $$('.nbadge-set, .nbadge, .nsub', a).forEach((el) => el.remove());
    const side = !!a.closest('#side');
    a.insertAdjacentHTML('beforeend', badge(a.dataset.nav, side));
    if (side) $('.lbl', a)?.insertAdjacentHTML('beforeend', navSub(a.dataset.nav));
  });
}
async function refreshCounts() {
  if (!apiBase()) return;
  try { const v = await api('/api/version', { nocache: true, timeout: 8000 }); updateBadges(v); } catch { /* offline */ }
}
function drawNav(route) {
  const top = route.split('/')[0];
  const sideOn = (k) => (k === top || (top === 'recipe' && k === 'recipes') ? 'on' : '');
  const add = (label) => (!signedIn() ? '<span></span>' : `<button type="button" class="addbtn" ${label ? '' : 'aria-label="Add"'}><span class="plus">${icon('plus')}</span>${label}<span class="addbadge" hidden></span></button>`);
  $('#side').innerHTML = `<div class="brand">Meal Prep</div>${add('<span>Add</span>')}` +
    NAV.map(([k, l, i]) => `${k === 'settings' ? '<div class="grow"></div>' : ''}<a href="#/${k}" data-nav="${k}" class="${sideOn(k)} nav-${k}"><span class="nic">${icon(i)}</span><span class="lbl">${l}${navSub(k)}</span>${badge(k, true)}</a>`).join('');
  const inMore = ['health', 'photos', 'notes', 'settings', 'more'].includes(top);
  $('#tabbar').innerHTML = TABS.map((t) => {
    if (!t) return add('');
    const [k, label] = t, ic = k === 'more' ? 'more' : NAV.find((x) => x[0] === k)[2];
    const on = k === 'more' ? inMore : sideOn(k);
    return `<a href="#/${k}" data-nav="${k}" class="${on ? 'on' : ''}">${icon(ic)}<span>${label}</span>${badge(k)}</a>`;
  }).join('');
  $$('.addbtn').forEach((b) => b.onclick = () => addMenu()); // by class: sheets have their own data-add
  addBadge();
  if (later.who !== lateMe()) lateLoad(); // the photos kept for later are one person's
}
// The small count on the + (things waiting for an answer). 0 hides it; without a number it's only drawn again.
function addBadge(n = state.addCount || 0) {
  state.addCount = n;
  $$('.addbadge').forEach((b) => { b.hidden = !n; b.textContent = n; });
  $$('.addbtn').forEach((b) => { if (n) b.title = `${n} waiting`; else b.removeAttribute('title'); });
}
// The + in the middle of the tab bar (Add in the sidebar): everything that can be added, from one place.
const tile = (id, label, ic, cls = '') => `<button type="button" class="tile ${cls}" id="${id}">${icon(ic)}${label}</button>`;
function addMenu() {
  const today = todayISO(), pid = diaryOf(), first = pid ? esc(personOf(pid).name.split(' ')[0]) : '';
  const s = sheet(`<h2 class="sr">Add</h2><div id="ad-wait"></div><div class="tiles"><div class="snaprow">${tile('ad-snap', 'Snap', 'camera', 'snap')}<button type="button" class="tile" id="ad-gal" aria-label="Choose from your photos">${icon('image')}Photos</button></div>${tile('ad-food', pid ? `Food for ${first}` : 'Food', 'fork', 'food')}${tile('ad-water', 'Water', 'drop', 'water')}${tile('ad-recipe', 'Recipe', 'book', 'recipe')}${tile('ad-plan', 'Plan a meal', 'cal', 'meal')}${tile('ad-groc', 'Groceries', 'cart')}${tile('ad-kit', 'Kitchen', 'fridge')}${tile('ad-rec', 'Receipt', 'receipt', 'recipe')}${tile('ad-bar', 'Scan barcode', 'barcode', 'meal')}${tile('ad-ready', 'Ready-made meal', 'box')}</div>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button></div>`);
  const on = (id, run) => { $('#ad-' + id, s.el).onclick = run; };
  on('snap', () => snapNow(s, true, pid));
  on('gal', () => snapNow(s, 'gallery', pid));
  s.onBack = () => lateRow(s); lateRow(s);
  on('food', () => logSheet({ date: today, pid, from: s }));
  on('water', () => waterSheet({ date: today, from: s }));
  on('recipe', () => addRecipeSheet({ from: s }));
  on('plan', () => planSheet({ date: today, from: s }));
  on('groc', () => groceriesSheet(s));
  on('kit', () => kitchenSheet(s));
  on('rec', () => receiptImport(s));
  on('bar', () => barcodeSheet(s, pid));
  on('ready', () => readySheet({ from: s }));
}
// The rows of the + sheets: a picture, a name, a line under it, and what a tap does: PLUS = done at once, GO = the
// next step. sub is HTML, name is not.
const qrow = (attr, pic, name, sub = '', end = PLUS) => `<button type="button" class="qrow" ${attr}>${pic}<span class="grow"><b>${esc(name)}</b>${sub ? `<span class="sub">${sub}</span>` : ''}</span>${end}</button>`;
const recipePic = (r) => { const p = r.cover_photo_id || r.first_photo_id; return `<span class="ithumb qpic ${p ? 'cover' : ''}" aria-hidden="true">${p ? `<img data-photo="${p}" alt="">` : FoodIcons.dishIcon(r.title, r.category)}</span>`; };
const itemPic = (name, pid) => ithumb(name, pid, false, 'qpic');
// Their search box. cam: with a camera button in it (data-cam).
const searchBox = (id, hint, value = '', cam = false) => `<div class="searchbox ${cam ? 'hascam' : ''}">${icon('search')}<input type="search" id="${id}" placeholder="${hint}" aria-label="${hint}" value="${esc(value)}" autocomplete="off">${cam ? `<button type="button" class="btn icon" data-cam aria-label="Use a picture" title="Use a picture">${icon('camera')}</button>` : ''}</div>`;
function topbar(title, right = '') {
  return `<div class="topbar"><h1>${title}</h1>${right}<span class="status" id="conn">${connBadge()}</span></div>
  <div class="banner ${state.offline ? '' : 'hide'}" id="offline-banner">Can't reach the home PC. Showing the last saved copy; changes won't save until it's back.</div>`;
}

// ------------------------------------------------------------------ router
let renderSeq = 0;
async function render() {
  let route = (location.hash.replace(/^#\/?/, '') || 'diary');
  // Today and the Food diary are one page now; old #/today links and bookmarks land on it.
  if (route.split('/')[0] === 'today') { route = 'diary'; history.replaceState(null, '', location.pathname + location.search + '#/diary'); }
  drawNav(route);
  const parts = route.split('/');
  const seq = ++renderSeq;
  const main = $('#main');
  main.onclick = null; // a view's delegated click handler must not outlive it
  main.onpointerdown = main.oncontextmenu = null;
  state.editing = false;
  try {
    if (!apiBase() && !S.get('gistUrl') && parts[0] !== 'settings') return viewWelcome(main);
    if (parts[0] === 'join') return viewJoin(main);
    if (!signedIn() && parts[0] !== 'settings') { location.hash = '#/join'; return; }
    if (!state.profiles.length && parts[0] !== 'settings') await loadProfiles().catch(() => {});
    if (seq !== renderSeq) return;
    // A device that hasn't said who uses it picks (or creates) a person once.
    // (also when the saved person was removed, so nothing is logged into someone else's diary)
    if (state.connected && state.profiles.length && profileId() == null && parts[0] !== 'settings') { location.hash = '#/join'; return; }
    const v = {
      recipes: viewRecipes, recipe: viewRecipe, grocery: viewGrocery, fridge: viewFridge, plan: viewPlan, diary: viewDiary,
      health: viewHealth, photos: viewPhotos, notes: viewNotes, settings: viewSettings, more: viewMore, prices: viewPrices,
    }[parts[0]] || viewDiary;
    if (parts[0] !== 'fridge') fsel = null; // leaving the Fridge ends select mode
    if (parts[0] !== 'recipes' && S.get('recipeQ', '')) S.set('recipeQ', ''); // leaving Recipes clears its search
    await v(main, parts.slice(1));
    hydratePhotos(main);
  } catch (e) {
    if (seq !== renderSeq) return;
    main.innerHTML = topbar('Hmm') + `<div class="card"><p>${esc(e.message)}</p><div class="row"><button class="btn" onclick="render()">Try again</button><a class="btn" href="#/settings">Settings</a></div></div>`;
  }
}
window.render = render;
window.addEventListener('hashchange', () => { takeInvite(); render(); window.scrollTo(0, 0); });

// live updates: poll the change counter, re-render when someone else edits
async function poll() {
  if (document.hidden || !apiBase() || state.leaving) return;
  try {
    const v = await api('/api/version', { nocache: true, timeout: 8000 });
    const { version } = v;
    if (state.leaving) return;
    updateBadges(v);
    if (state.version !== null && version !== state.version) {
      if (state.editing || state.modal || state.dragging || document.activeElement.matches('input,textarea,select')) return; // later, once that is done
      const y = window.scrollY; await loadProfiles().catch(() => {}); await render(); window.scrollTo(0, y);
    }
    state.version = version;
  } catch { /* offline: banner already shown */ }
}
setInterval(poll, 5000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });

// ------------------------------------------------------------------ welcome / settings
function viewWelcome(main) {
  main.innerHTML = `<div style="max-width:520px;margin:8vh auto 0" class="stack">
    <h1>Meal Prep</h1>
    <p class="muted">Recipes, grocery list, meal plans and a food diary, stored on the home PC and synced live to every phone and computer.</p>
    <div class="card stack"><h2>Got an invite link?</h2><p class="muted">Just open it on this device. If it opened somewhere else (inside a chat app, say), paste it here.</p>
      <div class="row" style="flex-wrap:nowrap"><input type="url" id="w-inv" placeholder="https://.../meal-prep/#setup=..." style="flex:1"><button class="btn primary" id="w-join">Join</button></div></div>
    <details class="card"><summary>Set up by hand</summary><div class="stack" style="margin-top:12px">${settingsForm()}</div></details></div>`;
  bindSettingsForm(main);
  $('#w-join', main).onclick = () => {
    if (applyInvite($('#w-inv', main).value)) { location.hash = '#/join'; render(); } else toast('That isn\'t an invite link');
  };
}

// ------------------------------------------------------------------ join (after an invite link)
// Signing in, with an account (email + password).
async function viewJoin(main) {
  main.innerHTML = `<div class="join stack"><h1>Meal Prep</h1><p class="muted">Connecting to the home PC...</p></div>`;
  let me;
  try {
    gistMisses = 0;
    if (!apiBase()) await refreshFromGist({ force: true });
    me = await whoAmI();
  } catch (e) {
    main.innerHTML = `<div class="join stack"><h1>Meal Prep</h1><div class="card stack"><h2>Can't reach the home PC</h2>
      <p class="muted">${esc(e.message)}. The PC may be off or restarting. Your invite is saved on this device, so just try again in a minute.</p>
      <div class="row"><button class="btn primary" id="j-retry">Try again</button><a class="btn" href="#/settings">Settings</a></div></div></div>`;
    $('#j-retry', main).onclick = () => render();
    return;
  }
  if (!me) return joinAccount(main);
  if (!me.profile) {
    if (S.get('profileId')) { S.set('profileId', null); dropCopies(); } // its household was removed: nothing of it stays here
    return joinHousehold(main, me);
  }
  signInAccount(me);
  if (await needsVerify()) return joinVerify(main, me);
  await loadProfiles().catch(() => {});
  location.hash = '#/diary';
}
// Who is signed in on this device, or null. Anything but a "not signed in" throws (can't reach the PC).
async function whoAmI() {
  try { return await api('/api/auth/me', { nocache: true, timeout: 20000, noSignOut: true }); }
  catch (e) {
    if (e.status !== 401) throw e;
    if (signedIn()) signOut(); // that sign-in ended
    return null;
  }
}
// After joining a household: a server that wants confirmed emails (REQUIRE_EMAIL_VERIFY) answers 412 verify_email.
async function needsVerify() {
  try { await api('/api/version', { nocache: true, noSignOut: true }); return false; } catch (e) { return e.status === 412 && e.message === 'verify_email'; }
}
const deviceLabel = () => {
  const ua = navigator.userAgent;
  const b = /Edg\//.test(ua) ? 'Edge' : /SamsungBrowser/.test(ua) ? 'Samsung Internet' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : 'Browser';
  const os = /Android/.test(ua) ? 'Android' : /iPhone|iPad/.test(ua) ? 'iPhone' : /Windows/.test(ua) ? 'Windows' : /Mac OS/.test(ua) ? 'Mac' : /Linux/.test(ua) ? 'Linux' : '';
  return os ? `${b} on ${os}` : b;
};
// Said on the sign-in page of a device, or after opening a link, from before accounts (mp.oldSignIn, see forgetOldSignIn).
const OLD_SIGN_IN = {
  device: 'Signing in with just your name has ended. Sign in with your email and password; everything of yours is still there. No email sign-in yet? Ask the person who runs your Meal Prep for an invite link.',
  link: 'That invite link is an old one, and doesn\'t work any more. Have an account? Sign in here. New? Ask for a new link.',
};
// Sign in, or make an account. A new account then picks or joins a household (joinHousehold).
function joinAccount(main) {
  let mode = S.get('inviteCode') ? 'new' : 'in';
  let askCode = true;
  main.innerHTML = `<div class="join stack"><h1>Welcome to Meal Prep</h1>
    <p class="${OLD_SIGN_IN[S.get('oldSignIn')] ? 'card' : 'muted'}" id="j-say">${OLD_SIGN_IN[S.get('oldSignIn')] || "You're connected. Sign in with your email and password, so your food diary and calorie targets are your own."}</p>
    <form class="card stack" id="j-form">
      <div class="seg" id="j-mode"><button type="button" data-mode="in">Sign in</button><button type="button" data-mode="new">New account</button></div>
      <label class="f"><span>Email</span><input type="email" name="email" autocomplete="username" inputmode="email" required></label>
      <label class="f"><span>Password</span><input type="password" name="password" required><small class="muted" id="j-hint"></small></label>
      <label class="f" id="j-codef" hidden><span>Invite code</span><input type="text" name="code" value="${esc(S.get('inviteCode') || '')}" autocomplete="off" autocapitalize="off" spellcheck="false"><small class="muted">From the person who invited you. Opening their invite link fills it in.</small></label>
      <button class="btn primary" id="j-go"></button>
      <button type="button" class="linkbtn" id="j-forgot">Forgot your password?</button>
      <small class="muted" id="j-legal" hidden>${NOT_ADVICE} ${legalLinks()}</small></form></div>`;
  const form = $('#j-form', main);
  const upd = () => {
    const isNew = mode === 'new';
    $$('#j-mode button', main).forEach((x) => x.classList.toggle('on', x.dataset.mode === mode));
    $('#j-go', main).textContent = isNew ? 'Make my account' : 'Sign in';
    form.password.autocomplete = isNew ? 'new-password' : 'current-password';
    $('#j-hint', main).textContent = isNew ? 'At least 8 characters.' : '';
    $('#j-forgot', main).hidden = isNew;
    $('#j-legal', main).hidden = !isNew;
    $('#j-codef', main).hidden = !(isNew && askCode);
  };
  $('#j-mode', main).onclick = (e) => { const b = e.target.closest('[data-mode]'); if (!b) return; mode = b.dataset.mode; upd(); form.email.focus(); };
  upd();
  // A server that lets anyone sign up (SIGNUP=open), or a new one that waits for its owner, doesn't ask for a code.
  api('/health', { nocache: true, noSignOut: true }).then((h) => { if (h.signup !== 'invite' && !S.get('inviteCode')) { askCode = false; upd(); } }).catch(() => {});
  $('#j-forgot', main).onclick = () => forgotPassword(form.email.value.trim());
  form.onsubmit = async (e) => {
    e.preventDefault();
    const email = form.email.value.trim(), password = form.password.value;
    if (!email || !password) return;
    const code = mode === 'new' && askCode ? form.code.value.trim() : '';
    $('#j-go', main).disabled = true; // a second tap would make a second account or count a second wrong try
    try {
      const r = await POST(mode === 'new' ? '/api/auth/signup' : '/api/auth/login', { email, password, label: deviceLabel(), ...(code ? { code } : {}) });
      if (code) S.set('inviteCode', code); // joinHousehold fills it in
      accountSignedIn(main, r, mode === 'new' ? 'Your account is made.' : '');
    } catch (err) {
      $('#j-go', main).disabled = false;
      if (err.status === 409 && mode === 'new') { mode = 'in'; upd(); }
      else if (mode === 'new' && [400, 404].includes(err.status) && /invite/i.test(err.message)) { askCode = true; upd(); form.code.focus(); }
      fail(err);
    }
  };
}
// A sign-in (or sign-up, reset) answered with { token, account, profile, household }.
async function accountSignedIn(main, r, msg) {
  signInAccount(r);
  if (!r.profile) return joinHousehold(main, r);
  if (S.get('inviteCode') && !msg) msg = `Welcome back, ${r.profile.name}! You're in a household already, so the invite wasn't used.`;
  S.set('inviteCode', null);
  if (await needsVerify()) return joinVerify(main, r);
  await loadProfiles().catch(() => {});
  toast(msg || `Welcome back, ${r.profile.name}!`, 3500);
  location.hash = '#/diary';
}
// A signed-in account with no person yet: join a household with an invite code, or start one. An invite made for someone
// without the app is asked about first (joinAs).
async function joinHousehold(main, me, name0 = '', ask = true) {
  const code = S.get('inviteCode') || '', post = (path, body) => api(path, { method: 'POST', body, noSignOut: true });
  let bad = '';
  const seq = renderSeq;
  if (code && ask) {
    main.innerHTML = '<div class="join stack"><p class="muted"><span class="spinner"></span></p></div>';
    try { const inv = await post('/api/invites/look', { code }); if (inv.person) return joinAs(main, me, inv, code); }
    catch (e) { if (e.status === 404) bad = e.message; }
    if (seq !== renderSeq) return; // gone to another page meanwhile
  }
  main.innerHTML = `<div class="join stack"><h1>Almost there</h1>
    <p class="muted">Signed in as <b>${esc(me.account.email)}</b>. Now pick your household: the people you share a kitchen, grocery list and meal plan with.</p>
    ${bad ? `<p class="banner" style="margin:0">${esc(bad)}</p>` : ''}
    <form class="card stack" id="h-form">
      <label class="f"><span>Your name</span><input type="text" name="name" autocomplete="given-name" maxlength="60" value="${esc(name0)}" required><small class="muted">What the others in your household see.</small></label>
      <label class="row" style="gap:8px;align-items:flex-start;flex-wrap:nowrap"><input type="radio" name="hh" value="join" required><span><b>Join a household</b><br><small class="muted">The one of the person who invited you: you share their kitchen, grocery list and meal plan.</small></span></label>
      <label class="f" id="h-codef"><span>Invite code</span><input type="text" name="code" value="${esc(code)}" autocomplete="off" autocapitalize="off" spellcheck="false"></label>
      <label class="row" style="gap:8px;align-items:flex-start;flex-wrap:nowrap"><input type="radio" name="hh" value="own"><span><b>Start my own</b><br><small class="muted">Your own kitchen, grocery list and meal plan. You can invite people from Settings.</small></span></label>
      <button class="btn primary" id="h-go"></button></form>
    <div class="row"><button class="linkbtn" id="h-out">Sign out</button><button class="linkbtn" id="h-del">Delete my account</button></div></div>`;
  const form = $('#h-form', main);
  if (!code) form.hh.value = 'own'; // with a code both are possible (a tester starts their own), so it is theirs to pick
  const upd = () => {
    const join = form.hh.value === 'join';
    $('#h-codef', main).hidden = !join;
    form.code.required = join;
    $('#h-go', main).textContent = join ? 'Join' : form.hh.value ? 'Start my household' : 'Continue';
  };
  form.onchange = upd; upd();
  $('#h-out', main).onclick = () => accountSignOut();
  $('#h-del', main).onclick = () => deleteAccountSheet();
  const go = async (other = false) => { // other: not the person without the app who has that name
    const name = form.name.value.trim();
    if (!name) return;
    const join = form.hh.value === 'join', typed = form.code.value.trim();
    $('#h-go', main).disabled = true; // a second tap would start a second household
    try {
      if (join && typed !== code) { // typed in: it may be one made for someone, too
        const inv = await post('/api/invites/look', { code: typed });
        if (inv.person) { S.set('inviteCode', typed); return joinAs(main, me, inv, typed); }
      }
      const r = join ? await post('/api/invites/join', { code: typed, name, ...(other ? { new: true } : {}) }) : await POST('/api/household', { name });
      S.set('inviteCode', null);
      await accountSignedIn(main, r, join ? `Welcome to ${r.household.name}, ${r.profile.name}!` : `Welcome, ${r.profile.name}! Fill in your details on Health for your calorie targets.`);
    } catch (err) {
      $('#h-go', main).disabled = false;
      const same = join && err.status === 412 && err.message !== 'verify_email';
      if (same || (join && err.status === 409 && /without the app/.test(err.message))) { // someone here has that name
        const s = sheet(`<h2>Is that you?</h2><p>${esc(err.message)}</p><div class="row end"><button class="btn" data-close>${same ? 'Cancel' : 'Close'}</button>${same ? '<button class="btn primary" id="sn-ok">Not me</button>' : ''}</div>`);
        if (same) $('#sn-ok', s.el).onclick = () => { s.close(); go(true); };
        return;
      }
      if (err.message !== 'verify_email') return fail(err);
      // The first household is the owner's, who proves the address first: a code, then back here.
      try { await POST('/api/auth/verify/send', {}); joinVerify(main, me, name); } catch (e2) { fail(e2); }
    }
  };
  form.onsubmit = (e) => { e.preventDefault(); go(); };
}
// An invite made for one person without the app: joining as them brings the diary that was kept for them.
function joinAs(main, me, inv, code) {
  const who = esc(inv.person);
  main.innerHTML = `<div class="join stack"><h1>Hi ${who}!</h1>
    <p class="muted">Signed in as <b>${esc(me.account.email)}</b>.</p>
    <div class="card stack"><p style="margin:0">This invite is for <b>${who}</b> in <b>${esc(inv.household || 'a household')}</b>. The food diary, weights and details kept for ${who} come with it.</p>
      <p style="margin:0">From now on only you can see or change them. You can share them in Settings.</p>
      <p class="muted" style="margin:0">You share the household's kitchen, grocery list and meal plan.</p>
      <button class="btn primary" id="ja-go">Join as ${who}</button><button class="btn" id="ja-no">I'm not ${who}</button></div>
    <div class="row"><button class="linkbtn" id="h-out">Sign out</button><button class="linkbtn" id="h-del">Delete my account</button></div></div>`;
  $('#h-out', main).onclick = () => accountSignOut();
  $('#h-del', main).onclick = () => deleteAccountSheet();
  $('#ja-no', main).onclick = () => { S.set('inviteCode', null); joinHousehold(main, me); toast(`Then that invite isn't for you. Ask for your own, or start your own household.`, 6000); };
  $('#ja-go', main).onclick = (e) => { e.target.disabled = true; once('join', async () => {
    try {
      const r = await api('/api/invites/join', { method: 'POST', body: { code }, noSignOut: true });
      S.set('inviteCode', null);
      await accountSignedIn(main, r, `Welcome to ${r.household.name}, ${r.profile.name}! Your diary is yours now.`);
    } catch (err) { e.target.disabled = false; fail(err); if ([404, 409].includes(err.status)) joinHousehold(main, me); }
  }); };
}
// When the PC asks for confirmed emails (REQUIRE_EMAIL_VERIFY=1), or this is its owner on a new server (owner: the name
// they typed): a 6-digit code by email.
function joinVerify(main, me, owner = '') {
  main.innerHTML = `<div class="join stack"><h1>Confirm your email</h1>
    <p class="muted">Type the 6-digit code we emailed to <b>${esc(me.account.email)}</b>. It works for 15 minutes; if it's older or never came, send a new one. Look in your spam folder too.${owner ? ' No mail set up on the PC yet? Then it is in data\\mail.log there.' : ''}</p>
    <form class="card stack" id="v-form">
      <label class="f"><span>Code</span><input type="text" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required></label>
      <div class="row"><button class="btn primary">Confirm</button><button type="button" class="btn" id="v-again">Send a new code</button></div></form>
    <div class="row"><button class="linkbtn" id="v-mail">Change my email</button><button class="linkbtn" id="v-out">Sign out</button><button class="linkbtn" id="v-del">Delete my account</button></div></div>`;
  const form = $('#v-form', main);
  $('#v-again', main).onclick = async () => { try { await POST('/api/auth/verify/send', {}); toast('A new code is on its way'); } catch (e) { fail(e); } };
  $('#v-out', main).onclick = () => accountSignOut();
  $('#v-mail', main).onclick = () => changeEmailSheet(() => render()); // a typing mistake would leave them stuck here
  $('#v-del', main).onclick = () => deleteAccountSheet();
  form.onsubmit = async (e) => {
    e.preventDefault();
    try { await POST('/api/auth/verify', { code: form.code.value.trim() }); if (owner) return joinHousehold(main, me, owner); await loadProfiles().catch(() => {}); toast('Email confirmed'); location.hash = '#/diary'; } catch (err) { fail(err); }
  };
}
// Forgotten password: a 6-digit code by email, then a new password. Every other device is signed out.
function forgotPassword(email0) {
  const s = sheet(`<h2>Reset your password</h2><div class="stack">
    <label class="f"><span>Email</span><input type="email" id="fp-e" autocomplete="username" value="${esc(email0 || '')}"></label>
    <div id="fp-2" class="stack" hidden><p class="muted" style="margin:0">If that email has an account, a 6-digit code is on its way. It works for 15 minutes.</p>
      <label class="f"><span>Code</span><input type="text" id="fp-c" inputmode="numeric" autocomplete="one-time-code" maxlength="6"></label>
      <label class="f"><span>New password</span><input type="password" id="fp-p" autocomplete="new-password"><small class="muted">At least 8 characters. Your other devices are signed out.</small></label></div>
    <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary" id="fp-go">Send me a code</button></div></div>`);
  let sent = false;
  $('#fp-go', s.el).onclick = async () => {
    const email = $('#fp-e', s.el).value.trim();
    try {
      if (!sent) {
        await POST('/api/auth/forgot', { email });
        sent = true; $('#fp-2', s.el).hidden = false; $('#fp-go', s.el).textContent = 'Save new password'; $('#fp-c', s.el).focus();
        return;
      }
      const r = await POST('/api/auth/reset', { email, code: $('#fp-c', s.el).value.trim(), password: $('#fp-p', s.el).value, label: deviceLabel() });
      s.close();
      accountSignedIn($('#main'), r, 'Password changed. You\'re signed in.');
    } catch (e) { fail(e); }
  };
}
// This device's sign-in: an account's token and its person. signOut forgets both (the router then asks again).
function signInAccount(r) {
  if (r.token) {
    if (r.token !== S.get('authToken')) for (const k of Object.keys(localStorage)) if (k.startsWith('mp.cache.')) localStorage.removeItem(k);
    S.set('authToken', r.token);
  }
  S.set('profileId', r.profile ? r.profile.id : null);
  S.set('account', r.account ? { email: r.account.email, verified: !!r.account.email_verified } : null);
  localStorage.removeItem('mp.oldSignIn');
  viewPid = null; forgetChanges();
}
// Signing out also drops this device's copies of what the person could see.
function signOut() {
  S.set('profileId', null); S.set('authToken', null); S.set('account', null); viewPid = null;
  dropCopies();
}
function dropCopies() {
  for (const k of Object.keys(localStorage)) if (k.startsWith('mp.cache.')) localStorage.removeItem(k);
  lateClear().catch(() => {}); later.who = ''; bg.jobs = []; bgPaint(); // pictures and what was read off them too
  photoCache.clear(); state.profiles = []; state.version = null; state.counts = {}; S.set('counts', {});
  forgetChanges();
}
// What was picked in recipes belongs to the person who was signed in
function forgetChanges() { Object.assign(state, { cookMods: {}, cookTouched: {}, cookStale: {}, modTotals: {}, always: null }); }
// The account is deleted: this device keeps only how to reach the PC and the look. The reload drops what is in memory
// (pictures, label reads, requests under way) and lands on the join page with the message.
function forgetDevice(msg) {
  Shared.forgetSaved();
  try { sessionStorage.setItem('mp.said', msg); } catch { /* private window */ }
  history.replaceState(null, '', location.pathname + '#/join');
  Promise.race([lateClear().catch(() => {}), new Promise((r) => setTimeout(r, 1500))]).then(() => location.reload());
}
const signedIn = () => !!S.get('authToken');
// Signed out in another tab, or the account deleted on the page for that (delete-account.html): this tab goes along.
window.addEventListener('storage', (e) => {
  if (e.key !== 'mp.authToken' || !e.oldValue || e.oldValue === 'null' || signedIn() || state.leaving) return;
  signOut();
  if (location.hash === '#/join') render(); else location.hash = '#/join';
});
// Is this the owner (GET /api/household)? Only the owner changes the food pictures and foods every household sees.
// Asked once per sign-in; offline counts as no.
let ownerIs = null;
async function isOwner() {
  const who = S.get('authToken') || '';
  if (!ownerIs || ownerIs.who !== who) {
    try { ownerIs = { who, yes: !!(await api('/api/household', { nocache: true })).owner }; } catch { return false; }
  }
  return ownerIs.yes;
}
// Sign this device out of its account (the server forgets the token), then back to the sign-in page.
async function accountSignOut() {
  try { await POST('/api/auth/logout', {}); } catch { /* offline: forget it here anyway */ }
  signOut(); state.profiles = [];
  toast('Signed out');
  if (location.hash === '#/join') render(); else location.hash = '#/join';
}
function settingsForm() {
  return `<label class="f"><span>Gist with the server address</span><input type="url" id="s-gist" placeholder="https://gist.github.com/you/abc123" value="${esc(S.get('gistUrl', ''))}">
    <small>The PC writes its current tunnel address here whenever it changes.</small></label>
    <label class="f"><span>Server address (optional, filled in from the Gist)</span><input type="url" id="s-base" placeholder="https://xxxx.trycloudflare.com" value="${esc(S.get('apiBase', ''))}"></label>
    <div class="row"><button class="btn primary" id="s-save">Save and connect</button><span id="s-msg" class="muted"></span></div>`;
}
function bindSettingsForm(root) {
  $('#s-save', root).onclick = async () => {
    S.set('gistUrl', $('#s-gist', root).value.trim());
    S.set('apiBase', $('#s-base', root).value.trim().replace(/\/+$/, ''));
    const msg = $('#s-msg', root); msg.textContent = 'Connecting...';
    gistMisses = 0;
    if (!S.get('apiBase')) await refreshFromGist({ force: true });
    try {
      await api('/api/version', { nocache: true });
      await loadProfiles();
      msg.textContent = 'Connected.';
      toast('Connected');
      if (['', '#/', '#/diary', '#/today'].includes(location.hash)) render(); else location.hash = '#/diary';
    } catch (e) {
      msg.textContent = e.message;
      if (e.status === 401) location.hash = '#/join'; // connected: what's left is signing in
    }
  };
}
function viewSettings(main) {
  main.innerHTML = topbar('Settings') + `<div class="stack" style="max-width:640px">
    <div class="card stack"><h2>Connection</h2>${settingsForm()}<small class="muted">Now using: <code>${esc(apiBase() || 'not set')}</code></small></div>
    ${currentProfile() ? `<div class="card stack"><h2>You</h2><p class="muted" style="margin:0">Signed in as <b>${esc(currentProfile().name)}</b> with <b id="ac-email">${esc((S.get('account') || {}).email || '')}</b>.</p>
      <p class="muted" style="margin:0" id="ac-unverified" hidden>Your email isn't confirmed yet. Confirming it makes sure a password reset code can reach you.</p>
      <div class="row"><button class="btn" id="ac-verify" hidden>Confirm my email</button><button class="btn" id="ac-pw">Change password</button><button class="btn" id="ac-email-ch">Change email</button><button class="btn" id="ac-dev">Devices</button><button class="btn" id="ac-out">Sign out</button></div>
      <div><button class="btn ghost danger" id="ac-del">Delete my account</button></div></div>`
    : ''}
    ${currentProfile() ? `<div class="card stack" id="privacy"><h2>Privacy</h2><p class="muted" style="margin:0">What the others in your household can see. Everything is off until you turn it on, and turning it off hides it straight away.</p>
      ${[['share_diary', 'My food diary', 'What I eat, day by day'], ['share_weight', 'My weight log', 'The weights I log and the chart'], ['share_profile', 'My details and targets', 'Height, weight, goal and calorie targets']].map(([k, l, d]) => `<label class="row" style="gap:8px;align-items:flex-start;flex-wrap:nowrap"><input type="checkbox" data-share="${k}" ${currentProfile()[k] ? 'checked' : ''}><span><b>${l}</b><br><small class="muted">${d}</small></span></label>`).join('')}</div>` : ''}
    ${hasWater() ? `<div class="card stack" id="wset"><h2>Water</h2><p class="muted" style="margin:0">${currentProfile().water_on ? `On: the goal is ${ozText(currentProfile().water_goal_oz || (currentProfile().stats || {}).water_oz || 64)} oz a day.` : 'Off.'} Only you see it.</p>
      <div><button class="btn" id="w-set">${currentProfile().water_on ? 'Change or turn off' : 'Turn on'}</button></div></div>` : ''}
    ${currentProfile() ? '<div class="card stack" id="always" hidden><h2>What I always use</h2><div id="al-l"></div></div>' : ''}
    ${currentProfile() ? '<div class="card stack" id="people"><h2>People</h2><ul class="list ppl" id="pp-l"></ul><div><button class="btn" id="pp-add"></button></div></div>' : ''}
    ${currentProfile() ? `<div class="card stack"><h2>Invite someone<span class="muted" id="hh-name" style="font-weight:400;font-size:.9rem"></span></h2><p class="muted">Send this link to one person. It holds a code that lets them join your household, to share your kitchen, grocery list and plan; it works once, for 7 days. They can start their own household instead. For your own other device, open the link there and sign in with your email.<span id="hh-names" hidden> For someone listed under People without the app, use the Invite button there: it brings their diary.</span></p>
      <p class="muted" id="hh-shared" style="margin:0" hidden></p>
      <label class="row" style="gap:8px"><input type="checkbox" id="inv-scan"> Let them use photo scanning (needs the owner PIN)</label>
      <div class="row"><button class="btn primary" id="share">${icon('upload')}Share invite link</button><button class="btn" id="copy-inv">${icon('copy')}Copy</button></div></div>` : ''}
    <div class="card stack" id="hh-card" hidden><h2>Other households</h2><p class="muted">A family that doesn't live with you gets its own household, with its own people, plan, notes, photos and diaries. You choose whether it shares your kitchen, grocery list and recipes, and you can invite its people or move yours there. New people can also start their own from any invite link. Everyone sees the starter library; other recipes are only their household's. Sharing recipes lets both households edit each other's and keep one set of stars. Needs the owner PIN.</p>
      <div class="row"><button class="btn primary" id="hh-add">${icon('plus')}Add a household</button><button class="btn" id="hh-man">Manage households</button></div></div>
    <div class="card stack"><h2>Photo scanning</h2><p class="muted">Snap (in the + menu) uses the owner's Claude account, so finding what's in a picture only works on devices the owner turns on.</p>
      <p style="margin:0" id="scan-st">${canScan() ? 'On for this device.' : 'Off for this device.'}</p>
      <div class="row">${canScan() ? '<button class="btn" id="scan-off">Turn off here</button>' : '<button class="btn primary" id="scan-on">Turn on for this device</button>'}<button class="btn" id="scan-what">What a scan sends</button><button class="btn" id="scan-man">Manage devices</button></div></div>
    <div class="card stack"><h2>Look</h2><div class="seg" id="theme">${[['auto', 'Match my device'], ['light', 'Light'], ['dark', 'Dark']].map(([k, l]) => `<button data-th="${k}" class="${S.get('theme', 'auto') === k ? 'on' : ''}">${l}</button>`).join('')}</div></div>
    <div class="card stack"><h2>Food photos</h2><p class="muted">Recipes without a photo get one found online automatically (free-licence photos from Wikimedia Commons, saved on the PC), or an icon when none fits. On a recipe you can swap a wrong match or upload your own. Single foods have an icon; tap it to use your own picture.</p>
      <div class="row" id="autoph-row" hidden><button class="btn" id="autoph">${icon('image')}Find photos now</button><span class="muted" id="autoph-msg"></span></div></div>
    <div class="card stack"><h2>Backup</h2><p class="muted">The PC backs the database and photos up to Google Drive every night. You can also download everything as a file.</p>
      <div><button class="btn" id="export">Download data (JSON)</button></div></div>
    <div class="card stack"><h2>Install on your phone</h2><p class="muted">In Chrome, open the menu and choose <b>Add to Home screen</b>. It opens full screen like an app.</p></div>
    <div class="card stack" id="about"><h2>About</h2><p class="muted" style="margin:0">${NOT_ADVICE}</p>
      <p style="margin:0">${legalLinks(true)} · <a href="delete-account.html" target="_blank" rel="noopener">Delete an account on the web</a></p>
      <small class="muted">These pages are drafts until the app's public release.</small></div>
  </div>`;
  bindSettingsForm(main);
  if ($('#privacy')) $('#privacy').onchange = async (e) => {
    const k = e.target.dataset.share;
    if (!k) return;
    try { await PUT(`/api/profiles/${profileId()}`, { [k]: e.target.checked }); await loadProfiles(); toast(e.target.checked ? 'Shared with your household' : 'Hidden from your household'); }
    catch (err) { e.target.checked = !e.target.checked; fail(err); }
  };
  if ($('#w-set')) $('#w-set').onclick = () => waterSheet();
  const drawAlways = () => {
    const box = $('#always'), list = Object.values(state.always || {}); if (!box || !state.always) return; // an older PC server has none
    box.hidden = false;
    $('#al-l').innerHTML = `<p class="muted" style="margin:0">${list.length ? 'Used in every recipe where it works. Only you see this.' : 'Nothing yet. Swap something in a recipe, then tap Always use this.'}</p>
      ${list.length ? `<ul class="list allist">${list.map((x) => `<li><span class="grow"><b>${esc(x.group_label)}:</b> ${esc(x.label)}</span><button type="button" class="btn sm" data-al="${esc(x.group)}">Remove</button></li>`).join('')}</ul>` : ''}`;
  };
  if ($('#always')) {
    state.always = null; loadAlways().then(drawAlways);
    $('#always').onclick = async (e) => {
      const b = e.target.closest('[data-al]'); if (!b) return;
      try { await putAlways(b.dataset.al, ''); drawAlways(); toast('Removed. Recipes use their own again.'); } catch (err) { fail(err); }
    };
  }
  $('#theme').onclick = (e) => { const b = e.target.closest('[data-th]'); if (!b) return; S.set('theme', b.dataset.th); applyTheme(); $$('#theme button').forEach((x) => x.classList.toggle('on', x === b)); };
  $('#autoph').onclick = async () => {
    try { const r = await POST('/api/photos/autofill', { retry: true }); $('#autoph-msg').textContent = `Looking for photos in the background (${r.left || 'checking'} recipes to go, about 20 s each). They appear as they're found.`; } catch (e) { fail(e); }
  };
  if ($('#scan-on')) $('#scan-on').onclick = async () => {
    const t = await newScanToken((currentProfile() ? currentProfile().name + "'s " : '') + 'phone');
    if (t) { S.set('scanToken', t); toast('Photo scanning is on for this device'); render(); }
  };
  if ($('#scan-off')) $('#scan-off').onclick = () => { S.set('scanToken', null); toast('Photo scanning is off here'); render(); };
  $('#scan-man').onclick = manageScanDevices;
  $('#scan-what').onclick = () => scanNotice(false);
  if (currentProfile()) { bindAccountCard(main); bindPeople(main); }
  api('/api/household', { nocache: true }).then((h) => {
    if ($('#hh-name')) $('#hh-name').textContent = h.name ? ` · ${h.name}` : '';
    if ((h.shared || []).length && $('#hh-shared')) {
      $('#hh-shared').hidden = false;
      $('#hh-shared').textContent = `${h.name || 'This household'} shares its ${shareText(Object.fromEntries(h.shared.map((k) => ['share_' + k, 1])))} with ${h.shared_with || 'the owner\'s household'}.`;
    }
    if (h.owner && $('#autoph-row')) $('#autoph-row').hidden = false;
    if (h.owner && $('#hh-card')) { $('#hh-card').hidden = false; $('#hh-add').onclick = addHousehold; $('#hh-man').onclick = manageHouseholds; }
  }).catch(() => {});
  api('/api/scan/status', { nocache: true }).then((r) => {
    if (canScan() && !r.enabled) { S.set('scanToken', null); $('#scan-st').textContent = 'Off for this device (the owner turned it off).'; }
    else if (r.enabled) $('#scan-st').textContent = `On for this device (${r.label}).`;
  }).catch(() => {});
  // Each link carries a new single-use invite code (POST /api/household/invites); copying and sharing the same link
  // twice reuses it. A ticked "photo scanning" box makes a fresh scan token for it (asks for the PIN once).
  let invScan = null, invCode = null;
  const inviteLink = async () => {
    try { invCode = invCode || (await POST('/api/household/invites', {})).code; } catch (e) { fail(e); throw e; }
    if ($('#inv-scan').checked) {
      invScan = invScan || await newScanToken('');
      if (!invScan) throw new Error('cancelled');
    }
    return inviteURL(invCode, $('#inv-scan').checked && invScan);
  };
  const copyInvite = async () => {
    let link; try { link = await inviteLink(); } catch { return; }
    try { await navigator.clipboard.writeText(link); toast('Invite link copied. Send it to one person; its code works once, for 7 days.', 3500); } catch { prompt('Copy this link', link); }
  };
  if ($('#share')) {
    $('#inv-scan').onchange = () => { invScan = null; };
    $('#copy-inv').onclick = copyInvite;
    $('#share').onclick = async () => {
      if (!navigator.share) return copyInvite();
      let url; try { url = await inviteLink(); } catch { return; }
      try { await navigator.share({ title: 'Meal Prep', text: 'Try Meal Prep: open this link and make your account.', url }); }
      catch (e) { if (e.name !== 'AbortError') copyInvite(); }
    };
  }
  $('#export').onclick = downloadData;
  // Opened straight on this page: who is signed in isn't loaded yet, and nobody waits for the PC to change its address
  if (signedIn() && !state.profiles.length) loadProfiles().then((l) => { if (l.length && location.hash === '#/settings' && !document.activeElement.matches('input')) render(); }).catch(() => {});
}
async function downloadData() {
  try {
    const data = await api('/api/export', { nocache: true, timeout: 60000 });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
    a.download = `meal-prep-${todayISO()}.json`; a.click();
  } catch (e) { fail(e); }
}
// Settings → You for a device signed in with an account: confirm the email, change the password or email,
// see the signed-in devices and sign them out.
function bindAccountCard(main) {
  const showMe = (me) => {
    S.set('account', { email: me.account.email, verified: me.account.email_verified });
    if ($('#ac-email', main)) $('#ac-email', main).textContent = me.account.email;
    if ($('#ac-unverified', main)) { $('#ac-unverified', main).hidden = me.account.email_verified; $('#ac-verify', main).hidden = me.account.email_verified; }
  };
  api('/api/auth/me', { nocache: true }).then(showMe).catch(() => {});
  $('#ac-out', main).onclick = () => accountSignOut();
  $('#ac-verify', main).onclick = async () => {
    try { await POST('/api/auth/verify/send', {}); } catch (e) { return fail(e); }
    const s = sheet(`<h2>Confirm your email</h2><div class="stack"><p class="muted" style="margin:0">We sent a 6-digit code to ${esc((S.get('account') || {}).email || 'your email')}. It works for 15 minutes.</p>
      <label class="f"><span>Code</span><input type="text" id="av-c" inputmode="numeric" autocomplete="one-time-code" maxlength="6"></label>
      <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary" id="av-ok">Confirm</button></div></div>`);
    $('#av-ok', s.el).onclick = async () => {
      try { await POST('/api/auth/verify', { code: $('#av-c', s.el).value.trim() }); s.close(); toast('Email confirmed'); api('/api/auth/me', { nocache: true }).then(showMe).catch(() => {}); } catch (e) { fail(e); }
    };
  };
  $('#ac-pw', main).onclick = () => {
    const s = sheet(`<h2>Change password</h2><div class="stack">
      <label class="f"><span>Current password</span><input type="password" id="ap-o" autocomplete="current-password"></label>
      <label class="f"><span>New password</span><input type="password" id="ap-n" autocomplete="new-password"><small class="muted">At least 8 characters. Your other devices will need to sign in again.</small></label>
      <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ap-ok">Save</button></div></div>`);
    $('#ap-ok', s.el).onclick = async () => {
      try { await POST('/api/auth/password', { old: $('#ap-o', s.el).value, new: $('#ap-n', s.el).value }); s.close(); toast('Password changed'); } catch (e) { fail(e); }
    };
  };
  $('#ac-email-ch', main).onclick = () => changeEmailSheet(() => api('/api/auth/me', { nocache: true }).then(showMe).catch(() => {}));
  $('#ac-dev', main).onclick = manageAccountDevices;
  $('#ac-del', main).onclick = () => deleteAccountSheet();
}
// Settings → People: who is in the household, and those without the app (a name, whose diary everyone here can keep).
function bindPeople(main) {
  const box = $('#pp-l', main);
  let open = {}; // person → their open invites
  $('#pp-add', main).innerHTML = `${icon('plus')}Add person`;
  $('#pp-add', main).onclick = () => personSheet();
  const draw = () => {
    if (!box.isConnected) return;
    box.innerHTML = state.profiles.map((p) => `<li data-p="${p.id}" ${noApp(p) ? `tabindex="0" role="button" aria-label="${esc(p.name)}, without the app"` : ''}><div class="grow"><b>${esc(p.name)}</b><div class="sub">${isMe(p.id) ? 'You' : noApp(p) ? `Without the app${open[p.id] ? ' · invited' : ''}` : 'Has the app'}</div></div>${
      noApp(p) ? `<button type="button" class="btn sm" data-inv>${icon('upload')}Invite</button>${DOTS}` : ''}</li>`).join('');
    $('#hh-names', main).hidden = !state.profiles.some(noApp);
  };
  draw();
  const asked = state.profiles.some(noApp) && api('/api/household/invites', { nocache: true }).then((l) => { open = {}; l.forEach((i) => { if (i.profile_id) (open[i.profile_id] ||= []).push(i.id); }); draw(); }).catch(() => {});
  box.onkeydown = (e) => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-p]')) { e.preventDefault(); e.target.click(); } };
  box.onclick = async (e) => {
    const p = personOf(Number(e.target.closest('[data-p]')?.dataset.p));
    if (!noApp(p)) return;
    if (e.target.closest('[data-inv]')) return personInvite(p);
    await Promise.race([asked, new Promise((ok) => setTimeout(ok, 1000))]); // is there an invite to cancel?
    const inv = open[p.id];
    actionSheet(p.name, 'Without the app. Everyone in your household can see and change this diary.', [
      { icon: 'diary', label: 'Food diary', run: () => { viewPid = p.id; location.hash = '#/diary'; } },
      { icon: 'heart', label: 'Weight and targets', run: () => { viewPid = p.id; location.hash = '#/health'; } },
      { icon: 'edit', label: 'Rename', next: true, run: (s) => renamePerson(p, s) },
      { icon: 'upload', label: 'Invite', next: true, run: (s) => personInvite(p, s) },
      inv && { icon: 'x', label: 'Cancel the invite', run: async () => {
        try { for (const id of inv) await DEL(`/api/household/invites/${id}`).catch((err) => { if (err.status !== 404) throw err; }); toast('That link doesn\'t work any more'); refresh(); } catch (err) { fail(err); }
      } },
      { icon: 'trash', label: 'Remove', danger: true, next: true, run: (s) => removePerson(p, s, !!inv) },
    ]);
  };
}
// Add person: a name is all it takes. Height, weight and goal are only for calorie targets, so they stay closed.
function personSheet() {
  const num = (name, hint, step) => `<input type="number" step="${step}" inputmode="decimal" min="0" name="${name}" placeholder="${hint}" aria-label="${hint}">`;
  const s = sheet(`<h2>Add person</h2><form class="stack" id="pn-f">
      <p class="muted" style="margin:0">Someone who doesn't use the app. Everyone in your household can see their diary and log for them.</p>
      <label class="f"><span>Name</span><input type="text" name="name" maxlength="60" autocomplete="off" required></label>
      <details class="mods"><summary><span class="grow"><b>Height, weight and goal</b> <span class="muted">(optional)</span></span>${icon('down')}</summary><p class="muted" style="margin:0 0 8px">Only for their own calorie target, which is worked out for adults. You can clear it any time.</p>
        <div class="grid2"><div class="f"><span>Height</span><div class="row" style="flex-wrap:nowrap">${num('ft', 'ft', 1)}${num('in', 'in', 0.5)}</div></div>
          <label class="f"><span>Weight (lb)</span>${num('weight_lb', 'lb', 0.1)}</label><label class="f"><span>Goal weight (lb)</span>${num('goal_weight_lb', 'lb', 0.1)}</label></div></details>
    </form><div class="row end"><button type="button" class="btn" data-close>Cancel</button><button class="btn primary" type="submit" form="pn-f">Add</button></div>`);
  const f = $('#pn-f', s.el);
  f.onsubmit = (e) => { e.preventDefault(); once('person', async () => {
    const v = (k) => (f[k].value === '' ? null : Number(f[k].value)), name = f.name.value.trim();
    if (!name) return;
    const feet = v('ft'), inch = v('in');
    const more = { height_in: feet == null && inch == null ? null : (feet || 0) * 12 + (inch || 0), weight_lb: v('weight_lb'), goal_weight_lb: v('goal_weight_lb') };
    try {
      const r = await POST('/api/profiles', { name, ...Object.fromEntries(Object.entries(more).filter(([, x]) => x)) });
      await loadProfiles(); s.close();
      toast(`${name} added`, 6000, null, diaryPage('', r.id)); refresh();
    } catch (err) { fail(err); }
  }); };
}
function renamePerson(p, from) {
  const s = sheet(`<h2>Rename ${esc(p.name)}</h2><form id="rn-f"><label class="f"><span>Name</span><input type="text" name="name" maxlength="60" autocomplete="off" value="${esc(p.name)}" required></label></form>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button class="btn primary" type="submit" form="rn-f">Save</button></div>`, { from });
  const f = $('#rn-f', s.el);
  f.onsubmit = async (e) => {
    e.preventDefault(); const name = f.name.value.trim(); if (!name) return;
    try { await PUT(`/api/profiles/${p.id}`, { name }); await loadProfiles(); s.close(); toast('Saved'); refresh(); } catch (err) { fail(err); }
  };
}
async function removePerson(p, from, invited) {
  const days = await api('/api/auth/delete', { nocache: true }).then((w) => w.backup_days, () => 0);
  const s = sheet(`<h2>Remove ${esc(p.name)}?</h2><div class="stack">
    <div><b>This is deleted for good:</b><ul style="margin:4px 0 0;padding-left:20px"><li>Their food diary and its pictures</li><li>Their weights, height and goal</li><li>Their usual changes to recipes</li>${invited ? '<li>Their invite: the link stops working</li>' : ''}</ul></div>
    <p style="margin:0"><b>It can't be undone.</b> <span class="muted">Copies stay in the nightly backups for up to about ${days || 30} days. Recipes, the plan and the kitchen stay as they are.</span></p>
    <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary danger" id="rp-ok">Remove</button></div></div>`, { from });
  $('#rp-ok', s.el).onclick = () => once('person', async () => {
    try { await DEL(`/api/profiles/${p.id}`); await loadProfiles(); s.close(); toast(`${p.name} removed`); refresh(); } catch (err) { fail(err); }
  });
}
// The invite that hands a person's diary to them. The code is made when the link is first shared or copied, one per sheet.
function personInvite(p, from = null) {
  const s = sheet(`<h2>Invite ${esc(p.name)}</h2><div class="stack">
    <p style="margin:0">Send this link to <b>${esc(p.name)} only</b>. Whoever opens it makes an account and gets this diary.</p>
    <p class="muted" style="margin:0">From then on it's theirs alone: nobody else here can see or change it, unless they share it. The link works once, for 7 days.</p>
    <div class="row end"><button class="btn" data-close>Close</button><button class="btn" id="pi-c">${icon('copy')}Copy the link</button>${navigator.share ? `<button class="btn primary" id="pi-s">${icon('upload')}Share the link</button>` : ''}</div></div>`, { from, onClose: () => { if (code) refresh(); } });
  let code = '';
  if (!navigator.share) $('#pi-c', s.el).classList.add('primary');
  const link = async () => { code = code || (await POST('/api/household/invites', { profile_id: p.id })).code; return inviteURL(code); };
  const copy = async () => {
    let url; try { url = await link(); } catch (e) { return fail(e); }
    try { await navigator.clipboard.writeText(url); toast(`Link copied. Send it to ${p.name} only.`, 3500); } catch { prompt('Copy this link', url); }
  };
  $('#pi-c', s.el).onclick = () => once('invite', copy);
  if ($('#pi-s', s.el)) $('#pi-s', s.el).onclick = () => once('invite', async () => {
    let url; try { url = await link(); } catch (e) { return fail(e); }
    try { await navigator.share({ title: 'Meal Prep', text: `${p.name}, open this link to make your Meal Prep account. Your food diary comes with it.`, url }); }
    catch (e) { if (e.name !== 'AbortError') await copy(); }
  });
}
// Delete my account: the PC says first what goes and what stays (GET /api/auth/delete), then the password does it.
async function deleteAccountSheet(from = null) {
  let w;
  try { w = await api('/api/auth/delete', { nocache: true }); } catch (e) { return fail(e); }
  if (w.blocked) return void sheet(`<h2>Delete my account</h2><p>${esc(w.blocked)}</p><div class="row end"><button class="btn" data-close>Close</button></div>`, { from });
  const all = w.erases_household, say = Shared.leaving(w, (S.get('account') || {}).email || '');
  const s = sheet(`<h2>Delete my account</h2><div class="stack">
    ${say.html}
    ${w.person ? '<div class="row"><button class="btn" id="ad-dl">Download my data first</button><small class="muted">Everything but the pictures.</small></div>' : ''}
    <label class="f"><span>Your password</span><input type="password" id="ad-p" autocomplete="current-password"></label>
    <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary danger" id="ad-ok">${say.button}</button></div></div>`, { from });
  if ($('#ad-dl', s.el)) $('#ad-dl', s.el).onclick = downloadData;
  $('#ad-ok', s.el).onclick = async () => {
    const pw = $('#ad-p', s.el), ok = $('#ad-ok', s.el);
    if (!pw.value) { toast('Type your password to delete your account'); pw.focus(); return; }
    ok.disabled = true;
    state.leaving = true; // no refresh may sign this device out, or save a copy, in the middle of it
    try {
      await rawFetch(apiBase(), '/api/auth/delete', { method: 'POST', body: { password: pw.value, erase_household: all }, timeout: 60000 });
      forgetDevice('Your account is deleted.');
    } catch (e) {
      state.leaving = false; ok.disabled = false;
      if (e.status === 401 && /password/i.test(e.message)) { pw.value = ''; pw.focus(); }
      else if (e.status !== 429) {
        s.close(); // what it says may not be true any more
        if (e.status === 401) { signOut(); if (location.hash === '#/join') render(); else location.hash = '#/join'; } // already deleted, from another device
      }
      fail(e);
    }
  };
}
function changeEmailSheet(done) {
  const s = sheet(`<h2>Change email</h2><div class="stack">
    <label class="f"><span>New email</span><input type="email" id="ae-e" autocomplete="email" inputmode="email"></label>
    <label class="f"><span>Your password</span><input type="password" id="ae-p" autocomplete="current-password"></label>
    <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ae-ok">Save</button></div></div>`);
  $('#ae-ok', s.el).onclick = async () => {
    try {
      await POST('/api/auth/email', { email: $('#ae-e', s.el).value.trim(), password: $('#ae-p', s.el).value });
      s.close(); toast('Email changed. Sign in with the new one from now on.', 3500);
      done();
    } catch (e) { fail(e); }
  };
}
async function manageAccountDevices() {
  let list;
  try { list = await api('/api/auth/sessions', { nocache: true }); } catch (e) { return fail(e); }
  const others = list.filter((d) => !d.current);
  const s = sheet(`<h2>Devices signed in</h2><ul class="list">${list.map((d) => `<li><div class="grow">${esc(d.label || 'A device')}${d.current ? ' (this one)' : ''}<div class="sub">Signed in ${fmtWhen(d.created_at)}${d.last_used ? ' · last used ' + fmtWhen(d.last_used) : ''}</div></div>${d.current ? '' : `<button class="btn sm danger" data-end="${esc(d.id)}">Sign out</button>`}</li>`).join('')}</ul>
    <div class="row end" style="margin-top:12px"><button class="btn" data-close>Close</button>${others.length > 1 ? '<button class="btn danger" id="ad-all">Sign out the others</button>' : ''}</div>`);
  s.el.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-end]');
    if (!b) return;
    try { await DEL(`/api/auth/sessions/${b.dataset.end}`); b.closest('li').remove(); toast('Signed out there'); } catch (err) { fail(err); }
  });
  if ($('#ad-all', s.el)) $('#ad-all', s.el).onclick = async () => {
    try { await POST('/api/auth/logout-all', { keep_current: true }); s.close(); toast('Your other devices are signed out'); } catch (e) { fail(e); }
  };
}
function viewMore(main) {
  main.innerHTML = topbar('More') + `<div class="card"><ul class="list">${NAV.filter(([k]) => !TABS.some((t) => t && t[0] === k)).map(([k, l, i]) =>
    `<li><a href="#/${k}" class="row" style="flex:1;text-decoration:none;color:inherit;gap:12px">${icon(i)}<span class="grow">${l}</span>${GO}</a></li>`).join('')}</ul></div>`;
}

// ------------------------------------------------------------------ WATER
// Off until the person turns it on, and only ever their own: nobody else sees it, sharing or not. The daily goal is a
// number they pick, or by weight (profile water_goal_oz empty). A PC server from before water has no /api/water and no
// water_on on a person: the sheet says so and nothing else shows.
const ozText = (n) => String(Math.round(n * 10) / 10);
const waterLeft = (w) => (w.goal_oz - w.oz >= 0.05 ? `${ozText(w.goal_oz - w.oz)} oz to go` : 'Goal met');
const waterSoFar = (w) => `${ozText(w.oz)} of ${ozText(w.goal_oz)} oz`;
const hasWater = () => 'water_on' in (currentProfile() || {});
const waterDrop = `<span class="wdrop" aria-hidden="true">${FoodIcons.foodIcon('water')}</span>`;
// One tap logs it, with Undo. s: the sheet to close once it's saved.
const drink = (date, oz, s) => once('water', async () => {
  try {
    const r = await POST('/api/water', { profile_id: profileId(), date, oz });
    if (s) s.close();
    toast(`${ozText(oz)} oz added`, 6000, undoBtn(() => DEL(`/api/water/${r.id}`)), diaryPage(date));
    refresh();
  } catch (e) { fail(e); }
});
// The food diary's card, on your own diary once water is on (w = GET /api/water).
const waterCard = (w) => `<div class="card water-card"><div class="row">${waterDrop}<div class="grow"><h3>${waterLeft(w)}</h3><div class="sub">${waterSoFar(w)}</div></div>
    <button type="button" class="btn wbtn" id="w-8">+8 oz</button><button type="button" class="btn icon" id="w-more" aria-label="Other amounts and the daily goal" title="Other amounts and the daily goal">${icon('more')}</button></div>
  <div class="wbar" role="img" aria-label="${waterSoFar(w)}"><i style="width:${Math.min(100, (w.oz / w.goal_oz) * 100)}%"></i></div></div>`;
// + > Water, the diary card's "..." and Settings: tap what you drank, and set the daily goal (which turns water on or off).
async function waterSheet({ date = todayISO(), from = null } = {}) {
  const pid = profileId();
  if (!pid) return toast('Add a person in Health first');
  const s = sheet(`<div id="w-body"><h2>Water</h2><p class="muted"><span class="spinner"></span></p></div><div class="row end"><button type="button" class="btn" data-close>Cancel</button></div>`, { from });
  const body = $('#w-body', s.el);
  const load = async () => {
    let w;
    try { w = await api(`/api/water?profile_id=${pid}&date=${date}`, { nocache: true }); if (!hasWater()) await loadProfiles(); } catch (e) {
      body.innerHTML = `<h2>Water</h2><p class="muted">${[404, 405].includes(e.status) ? 'The app on your home PC needs an update before it can count water.' : esc(e.message) + '. Try again in a moment.'}</p>`;
      return;
    }
    if (s.open) draw(w);
  };
  const setGoal = (on, oz) => once('goal', async () => {
    const p = currentProfile(), was = { water_on: p.water_on ? 1 : 0, water_goal_oz: p.water_goal_oz ?? null };
    const put = async (x) => { await PUT(`/api/profiles/${pid}`, x); await loadProfiles(); if (s.open) await load(); };
    try {
      await put(on ? { water_on: 1, water_goal_oz: oz } : { water_on: 0 });
      const g = currentProfile().water_goal_oz || (currentProfile().stats || {}).water_oz || 64;
      toast(on ? `Goal: ${ozText(g)} oz a day` : 'Water is off', 6000, undoBtn(() => put(was)));
      refresh();
    } catch (e) { fail(e); }
  });
  const draw = (w) => {
    const p = currentProfile(), own = p.water_goal_oz, is = !w.on ? 'off' : own == null ? 'weight' : own === 64 ? '64' : 'own';
    const goal = (k, l) => `<button type="button" class="chip gbtn ${is === k ? 'on' : ''}" data-goal="${k}" aria-pressed="${is === k}">${l}</button>`;
    body.innerHTML = `<div class="row whead">${waterDrop}<div class="grow"><h2>${w.on ? waterLeft(w) : 'Water'}</h2><div class="sub">${w.on ? waterSoFar(w) + (date === todayISO() ? '' : ` · ${fmtDay(date)}`) : 'Pick a daily goal to turn it on. Only you see it.'}</div></div></div>
      ${w.on ? `<div class="wamts">${[8, 12, 16, 24].map((n) => `<button type="button" class="wamt" data-oz="${n}">${n}<small>oz</small></button>`).join('')}</div>
        <form class="row wother" id="w-add"><input type="number" id="w-oz" min="0.1" max="200" step="any" inputmode="decimal" placeholder="Another amount" aria-label="Another amount, in ounces"><span class="muted">oz</span><button class="btn">Add</button></form>` : ''}
      <h3 class="flabel">Daily goal</h3><div class="gbtns">${goal('64', '64 oz')}${goal('weight', 'By weight')}${goal('own', is === 'own' ? `${ozText(own)} oz` : 'Other')}${goal('off', 'Off')}</div>
      <form class="row wother" id="w-own" hidden><input type="number" id="w-goal" min="8" max="300" step="any" inputmode="decimal" placeholder="Your goal" aria-label="Your own daily goal, in ounces" value="${is === 'own' ? own : ''}"><span class="muted">oz a day</span><button class="btn">Set</button></form>
      ${is === 'weight' && !(p.stats || {}).water_oz ? '<p class="muted" style="margin:10px 0 0">Add your weight in Health and the goal goes by it. Until then it is 64 oz.</p>' : ''}`;
    const num = (id, lo, hi) => { const v = Number($(id, body).value); if (v >= lo && v <= hi) return v; toast(`Type a number from ${lo} to ${hi}`); $(id, body).focus(); return 0; };
    if ($('#w-add', body)) $('#w-add', body).onsubmit = (e) => { e.preventDefault(); const n = num('#w-oz', 0.1, 200); if (n) drink(date, n, s); };
    $('#w-own', body).onsubmit = (e) => { e.preventDefault(); const n = num('#w-goal', 8, 300); if (n) setGoal(1, n); };
    body.onclick = (e) => {
      const a = e.target.closest('[data-oz]'), g = e.target.closest('[data-goal]');
      if (a) drink(date, Number(a.dataset.oz), s);
      else if (!g) return;
      else if (g.dataset.goal === 'own') { $('#w-own', body).hidden = false; $('#w-goal', body).focus(); }
      else if (g.dataset.goal !== is) setGoal(g.dataset.goal === 'off' ? 0 : 1, g.dataset.goal === '64' ? 64 : null);
    };
  };
  load();
}

// ------------------------------------------------------------------ diary pieces (the Food diary page is under DIARY)
function totals(entries) {
  return entries.reduce((t, e) => ({ kcal: t.kcal + (+e.kcal || 0), protein: t.protein + (+e.protein_g || 0), carbs: t.carbs + (+e.carbs_g || 0), fat: t.fat + (+e.fat_g || 0),
    sugar: t.sugar + (+e.sugar_g || 0), added: t.added + (+e.added_sugar_g || 0) }), { kcal: 0, protein: 0, carbs: 0, fat: 0, sugar: 0, added: 0 });
}
// The day's calories as a ring, with a friendly line and one coloured bar per macro.
// cheer: say something encouraging (today, your own diary).
function calorieCard(p, entries, { cheer = false } = {}) {
  const t = totals(entries);
  const st = p && p.stats;
  const n = (v) => Math.round(v).toLocaleString();
  if (!st || !st.complete) {
    return `<div class="card kcal-card row" style="gap:16px"><div class="ring"><div><span><b>${n(t.kcal)}</b><small>kcal</small></span></div></div>
      <div class="grow"><p>${p ? esc(p.name) + "'s" : 'Your'} daily goal shows up once height and weight are filled in.</p><a class="btn sm" href="#/health">${icon('heart')}Set up ${noApp(p) ? 'a' : 'my'} goal</a></div></div>`;
  }
  const pct = Math.min(100, (t.kcal / st.target_kcal) * 100);
  const left = st.target_kcal - t.kcal;
  const line = !cheer ? '' : !t.kcal ? 'A fresh start. Log your first bite!' : left < 0 ? 'A little over today, and that\'s okay.'
    : pct >= 85 ? 'Nearly there. Room for something light.' : pct >= 50 ? 'Halfway there. Nicely done!' : 'Plenty of room left. Enjoy!';
  // Added sugar is a limit, not a target: its bar turns red past it. Natural sugar (fruit, milk) has no limit, so it's only a number.
  const sbar = () => { const lim = st.added_sugar_g, over = t.added > lim;
    return `<div class="macro sugar ${over ? 'over' : ''}"><div class="row"><span class="grow">Added sugar</span><span class="muted">${round(t.added)} of ${lim} g max</span></div><div class="bar"><i style="width:${Math.min(100, (t.added / lim) * 100)}%"></i></div><div class="sub muted">Natural sugar: ${round(Math.max(0, t.sugar - t.added))} g</div></div>`; };
  const mbar = (cls, label, v, goal) => `<div class="macro ${cls}"><div class="row"><span class="grow">${label}</span><span class="muted">${round(v)} of ${goal} g</span></div><div class="bar"><i style="width:${Math.min(100, (v / goal) * 100)}%"></i></div></div>`;
  return `<div class="card kcal-card"><div class="row kcal-row">
      <div class="ring ${left < 0 ? 'over' : ''}" style="--p:${pct}"><div><span><b>${n(Math.abs(left))}</b><small>${left < 0 ? 'kcal over' : 'kcal to go'}</small></span></div></div>
      <div class="grow stack kcal-macros">
        ${line ? `<div class="cheer">${line}</div>` : ''}
        <div class="muted" style="font-size:.88rem">${n(t.kcal)} eaten · goal ${n(st.target_kcal)}</div>
        ${mbar('prot', 'Protein', t.protein, st.protein_g)}${mbar('carb', 'Carbs', t.carbs, st.carbs_g)}${mbar('fat', 'Fat', t.fat, st.fat_g)}${st.added_sugar_g ? sbar() : ''}
      </div></div></div>`;
}
// What one serving of a recipe is. The recipe's own serving size ("1 sandwich") if it has one, else
// the share of the batch, so "1 serving" of a recipe that makes 4 reads "1/4 of the recipe".
function batchShare(sv, makes) {
  const a = Math.round(sv * 8), b = Math.round(makes * 8);
  if (!a || !b) return '';
  if (a >= b) return a === b ? 'the whole recipe' : `${fmtNum(sv / makes)} × the recipe`;
  const gcd = (x, y) => (y ? gcd(y, x % y) : x), g = gcd(a, b);
  return `${a / g}/${b / g} of the recipe`;
}
function servingNote(sv, size, makes) {
  const n = Number(makes) || 0;
  if (size) return `1 serving = ${size}${n > 1 ? ` (the recipe makes ${fmtNum(n)})` : ''}`;
  if (n <= 1) return '';
  return `${fmtNum(sv)} serving${sv <= 1 ? '' : 's'} = ${batchShare(sv, n)}, which makes ${fmtNum(n)}`;
}
// One card per meal (Breakfast, Lunch, Dinner, Snack) plus Drinks (no calorie budget), always shown, each with its own Add button,
// so an empty meal reads as an invitation rather than a gap.
const MEAL_ASK = { Breakfast: "What's for breakfast?", Lunch: 'Anything for lunch?', Dinner: "What's for dinner?", Snack: 'A little something?', Drinks: 'Anything to drink?' };
function diaryDay(entries, p, isToday = true, canEdit = true, pics = {}) {
  const per = p && p.stats && p.stats.complete && p.stats.per_meal;
  state.diaryEntries = entries; // for the edit sheets
  return SLOTS.map((slot) => {
    const xs = entries.filter((e) => (e.slot || 'Snack') === slot);
    const sum = totals(xs).kcal, goal = per && per[slot];
    const sub = xs.length ? `${Math.round(sum).toLocaleString()} kcal${goal ? ` of about ${goal.toLocaleString()}` : ''}` : goal ? `about ${goal.toLocaleString()} kcal` : '';
    const empty = canEdit && isToday ? MEAL_ASK[slot] : `Nothing logged for ${slot.toLowerCase()}.`;
    return `<section class="card meal cat-${slot.toLowerCase()}" data-slot="${slot}">
      <div class="meal-h"><span class="memo" aria-hidden="true">${SLOT_EMOJI[slot]}</span><div class="grow"><h3>${slot}</h3>${sub ? `<div class="sub">${sub}</div>` : ''}</div>
        ${canEdit ? `<button class="btn sm addmeal" data-logslot="${slot}" aria-label="Add to ${slot}">${icon('plus')}Add</button>` : ''}</div>
      ${goal && xs.length ? `<div class="bar mealbar"><i style="width:${Math.min(100, (sum / goal) * 100)}%"></i></div>` : ''}
      ${xs.length ? `<ul class="list">${xs.map((e) => diaryRow(e, canEdit, pics)).join('')}</ul>`
        : `<p class="meal-empty">${empty}</p>`}
    </section>`;
  }).join('');
}
// The food's plain name, for its item picture: "Bananas, raw (1 medium)" -> "Bananas".
const entryFood = (e) => shortFood({ source: 'usda', name: (e.text || '').replace(/\s*\((?:[^()]|\([^()]*\))*\)\s*$/, '') });
// A diary row's picture is its own button: tapping it opens the picture full screen (photoViewer).
const picButton = (name) => `role="button" tabindex="0" aria-label="View the picture of ${esc(name)}"`;
// Picture, name, calories. Tap the name to edit, the picture to see it full screen; press and hold (or drag
// with a mouse) to move it to another meal.
function diaryRow(e, canEdit, pics) {
  const name = e.recipe_id ? e.recipe_title || e.text : e.text;
  const photo = e.photo_id || pics[e.recipe_id];
  const sv = Number(e.servings) || 1;
  const servings = e.recipe_id || sv !== 1 ? ` · ${fmtNum(sv)} serving${sv <= 1 ? '' : 's'}` : '';
  const tap = canEdit || e.recipe_id;
  return `<li class="drow" data-entry="${e.id}">
    <span class="ithumb dpic ${photo ? 'cover' : 'none'}" ${photo ? picButton(name) : 'aria-hidden="true"'} ${photo || e.recipe_id ? '' : `data-food="${esc(entryFood(e))}"`}>${photo ? `<img data-photo="${photo}" alt="" draggable="false">` : e.recipe_id ? FoodIcons.dishIcon(name) : foodPic(entryFood(e))}</span>
    <div class="grow" ${tap ? `role="button" tabindex="0" aria-label="${canEdit ? 'Edit' : 'Open'} ${esc(name)}"` : ''}><div class="dname">${esc(name)}</div>
      <div class="sub">${pendText(e.id) || (e.kcal != null ? round(e.kcal) + ' kcal' : 'no calories set') + servings}</div>${modsEmpty(e.mods) ? '' : `<div class="sub mods">${esc(modsSummary(e.mods))}</div>`}</div>
    ${tap ? GO : ''}${canEdit ? `<button class="btn sm icon ghost" title="Remove" aria-label="Remove ${esc(name)}" data-deldiary="${e.id}">${icon('x')}</button>` : ''}</li>`;
}
// A picture someone uploaded for the food replaces its icon, on foods logged without a photo.
async function diaryFoodPics(root) {
  const els = $$('[data-food]', root);
  if (!els.length) return;
  let found;
  try { found = await POST('/api/items/lookup', { names: [...new Set(els.map((x) => x.dataset.food))] }); } catch { return; }
  const pic = Object.fromEntries(found.map((f) => [f.name, f.photo_id]));
  els.forEach((el) => {
    const id = pic[el.dataset.food];
    if (!id || !el.isConnected) return;
    el.classList.remove('none'); el.innerHTML = `<img data-photo="${id}" alt="" draggable="false">`;
    el.removeAttribute('aria-hidden'); el.tabIndex = 0;
    el.setAttribute('role', 'button'); el.setAttribute('aria-label', 'View the picture of ' + el.dataset.food);
    hydratePhotos(el);
  });
}
// Drag a diary row onto another meal's card. A finger has to press and hold first, so swiping still scrolls.
function dragRow(li, onDrop) {
  let dragged = false, lifted = false;
  li.addEventListener('touchmove', (e) => { if (lifted) e.preventDefault(); }, { passive: false });
  li.addEventListener('contextmenu', (e) => e.preventDefault()); // a long press would open the menu
  li.addEventListener('click', (e) => { if (dragged) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
  li.addEventListener('pointerdown', (e) => {
    if (e.button || !e.isPrimary || e.target.closest('button')) return;
    const touch = e.pointerType !== 'mouse', id = e.pointerId, sx = e.clientX, sy = e.clientY;
    let x = sx, y = sy, dx = 0, dy = 0, ghost = null, over = null, raf = 0, timer = 0;
    dragged = false;
    const tick = () => {
      const edge = 90, bottom = innerHeight - (matchMedia('(min-width: 900px)').matches ? 70 : 150);
      if (y < edge) scrollBy(0, -Math.ceil((edge - y) / 6)); else if (y > bottom) scrollBy(0, Math.ceil((y - bottom) / 6));
      ghost.style.transform = `translate(${x - dx}px, ${y - dy}px)`;
      const card = document.elementFromPoint(x, y)?.closest('.meal[data-slot]') || null;
      if (card !== over) { over?.classList.remove('dropon'); card?.classList.add('dropon'); over = card; }
      raf = requestAnimationFrame(tick);
    };
    const lift = () => {
      if (!li.isConnected) return;
      const r = li.getBoundingClientRect(); dx = x - r.left; dy = y - r.top;
      ghost = document.createElement('div'); ghost.className = 'drow drag-ghost'; ghost.style.width = r.width + 'px'; ghost.innerHTML = li.innerHTML;
      document.body.appendChild(ghost); li.classList.add('lifted');
      lifted = dragged = state.dragging = true;
      navigator.vibrate?.(30);
      tick();
    };
    const move = (ev) => {
      if (ev.pointerId !== id) return;
      x = ev.clientX; y = ev.clientY;
      if (ghost) return ev.preventDefault();
      if (Math.hypot(x - sx, y - sy) < (touch ? 10 : 6)) return;
      if (touch) end(ev); else lift(); // a finger that moves first is scrolling
    };
    const end = (ev) => {
      if (ev.pointerId !== id) return;
      clearTimeout(timer); cancelAnimationFrame(raf);
      document.removeEventListener('pointermove', move); document.removeEventListener('pointerup', end); document.removeEventListener('pointercancel', end);
      if (!ghost) return;
      ghost.remove(); li.classList.remove('lifted'); over?.classList.remove('dropon');
      lifted = state.dragging = false;
      setTimeout(() => { dragged = false; }, 300); // swallow the click that follows the drop
      if (ev.type === 'pointerup' && over) onDrop(over.dataset.slot);
    };
    document.addEventListener('pointermove', move, { passive: false }); document.addEventListener('pointerup', end); document.addEventListener('pointercancel', end);
    if (touch) timer = setTimeout(lift, 350);
  });
}
// One set of gestures for every food row (My kitchen, Grocery), so they all work the same:
//   swipe left = remove, swipe right = move it along (grocery: got it; kitchen: add to the grocery list),
//   tap = the item's actions, double tap = edit, press and hold = select several (My kitchen).
// o = { left: fn, right: fn, rightKeep: bool (the row stays, e.g. "buy again"), tap: fn, dbl: fn, skip: () => bool }.
// Vertical moves are left to scrolling.
const DBL_MS = 260;
const GESTURE_HINT = (right) => `<p class="muted hint">Tap an item for options, double tap to edit. Swipe left to remove, right to ${right.toLowerCase()}.${right === 'Buy again' ? ' Press and hold to select several.' : ''}</p>`;
function swipeBg(right, rightLabel) {
  return `<span class="swipe-bg" aria-hidden="true"><span class="sb-go">${icon(right)}${rightLabel}</span><span class="sb-rm">Remove${icon('trash')}</span></span>`;
}
function itemGestures(li, o) {
  const face = li.querySelector('.swipe-in');
  let swallow = false, tapTimer = 0;
  li.addEventListener('click', (e) => {
    if (swallow) { e.preventDefault(); e.stopImmediatePropagation(); return; }
    if (e.target.closest('button,a,input,select,[data-ipic]') || li.classList.contains('gone') || o.skip?.()) return;
    if (!o.dbl) return o.tap?.();
    if (tapTimer) { clearTimeout(tapTimer); tapTimer = 0; return o.dbl(); }
    tapTimer = setTimeout(() => { tapTimer = 0; o.tap?.(); }, DBL_MS);
  }, true);
  li.addEventListener('keydown', (e) => { if ((e.key === 'Enter' || e.key === ' ') && e.target === li) { e.preventDefault(); o.tap?.(); } });
  if (!face) return;
  li.addEventListener('pointerdown', (e) => {
    if (e.button || !e.isPrimary || li.classList.contains('gone')) return;
    const id = e.pointerId, sx = e.clientX, sy = e.clientY;
    let dx = 0, on = false;
    swallow = false;
    const move = (ev) => {
      if (ev.pointerId !== id) return;
      const x = ev.clientX - sx, y = ev.clientY - sy;
      if (!on) {
        if (Math.hypot(x, y) < 10) return;
        if (Math.abs(x) < Math.abs(y)) return stop();
        on = state.dragging = true; // holds off the live refresh
        face.style.transition = '';
        li.classList.add('swiping');
      }
      if (x > 0 && !o.right) return; // nothing that way
      dx = x; face.style.transform = `translateX(${dx}px)`;
      li.classList.toggle('dir-r', dx > 0);
      li.classList.toggle('armed', Math.abs(dx) > li.offsetWidth * 0.35);
    };
    const stop = () => { document.removeEventListener('pointermove', move); document.removeEventListener('pointerup', end); document.removeEventListener('pointercancel', end); };
    const end = (ev) => {
      if (ev.pointerId !== id) return;
      stop();
      if (!on) return;
      state.dragging = false;
      swallow = true; setTimeout(() => { swallow = false; }, 350); // the click that follows a swipe isn't a tap
      const go = ev.type === 'pointerup' && Math.abs(dx) > li.offsetWidth * 0.35;
      const right = dx > 0, keep = go && right && o.rightKeep;
      face.style.transition = 'transform .18s';
      face.style.transform = go && !keep ? `translateX(${right ? 100 : -100}%)` : '';
      if (go) navigator.vibrate?.(15);
      if (go && !keep) li.classList.add('gone');
      setTimeout(() => li.classList.remove('swiping', 'armed', 'dir-r'), 180);
      if (go) (right ? o.right : o.left)?.();
    };
    document.addEventListener('pointermove', move); document.addEventListener('pointerup', end); document.addEventListener('pointercancel', end);
  });
}
// Share an item's name (and amount) through the phone's share sheet, or copy it.
async function shareItem(text) {
  if (navigator.share) { try { await navigator.share({ text }); } catch {} return; }
  try { await navigator.clipboard.writeText(text); toast('Copied'); } catch { toast('Copy not allowed here'); }
}
// The one menu behind a tap on any food row: big buttons, most used first, Remove last.
// next: the action opens a sheet of its own; the menu waits under it, for Back (run(s) passes it on as from).
function actionSheet(title, sub, acts) {
  const s = sheet(`<h2>${esc(title)}</h2>${sub ? `<p class="muted" style="margin-top:-6px">${sub}</p>` : ''}<div class="stack acts">
    ${acts.filter(Boolean).map((a, i) => `<button class="btn ${a.danger ? 'danger' : ''}" data-act="${i}">${icon(a.icon)}${esc(a.label)}</button>`).join('')}
    <div class="row"><span class="spacer"></span><button class="btn" data-close>Close</button></div></div>`);
  const list = acts.filter(Boolean);
  s.el.addEventListener('click', (e) => { const b = e.target.closest('[data-act]'); if (!b) return; const a = list[Number(b.dataset.act)]; if (!a.next) s.close(); a.run(s); });
  return s;
}
function bindDiary(root, canEdit) {
  hydratePhotos(root);
  diaryFoodPics(root);
  $$('[data-entry]', root).forEach((li) => {
    const e = (state.diaryEntries || []).find((x) => String(x.id) === li.dataset.entry);
    const open = () => {
      if (!canEdit) { if (e.recipe_id) location.hash = `#/recipe/${e.recipe_id}`; return; }
      if (e.recipe_id) editMealSheet(e); else entrySheet(e);
    };
    // The picture opens full screen; the rest of the row (the name, calories) opens the entry as before.
    // A picture still loading, or a letter in place of one, opens the entry too.
    const pic = (ev) => { const img = ev.target.closest('.dpic')?.querySelector('img[data-photo]'); return img && img.getAttribute('src') ? Number(img.dataset.photo) : 0; };
    const go = (ev) => { const id = pic(ev); if (id) photoViewer(e, id, canEdit); else open(); };
    li.onclick = (ev) => { if (!ev.target.closest('button')) go(ev); };
    li.onkeydown = (ev) => { if ((ev.key === 'Enter' || ev.key === ' ') && !ev.target.closest('button')) { ev.preventDefault(); go(ev); } };
    if (canEdit) dragRow(li, async (slot) => {
      if (slot === (e.slot || 'Snack')) return;
      try { await PUT(`/api/diary/${e.id}`, { slot }); toast('Moved to ' + slot); render(); } catch (err) { fail(err); }
    });
  });
  $$('[data-deldiary]', root).forEach((b) => b.onclick = async () => { try { await DEL(`/api/diary/${b.dataset.deldiary}`); pendDel(Number(b.dataset.deldiary)); bg.jobs = bg.jobs.filter((j) => j.entryId !== Number(b.dataset.deldiary)); bgPaint(); render(); } catch (e) { fail(e); } });
}
// A diary row's picture, full screen. Pinch or double tap to zoom, drag to look around once zoomed; swipe down,
// the phone's Back, Escape or Close to leave. On your own entry: your photo can be replaced (camera or photos),
// turned a quarter at a time or removed; a recipe or food picture can be swapped for a photo of your own (only
// this entry changes). A new or turned picture waits for Save: Back shows the old one again, Cancel leaves.
function photoViewer(e, photoId, canEdit) {
  const own = !!e.photo_id && Number(e.photo_id) === photoId;
  const name = (e.recipe_id ? e.recipe_title || e.text : e.text) || 'Food';
  const root = document.createElement('div');
  root.className = 'scrim pviewer';
  root.setAttribute('role', 'dialog'); root.setAttribute('aria-modal', 'true'); root.setAttribute('aria-label', 'Picture of ' + name);
  const pid = isMe(e.profile_id) || !canEdit ? 0 : e.profile_id;
  root.innerHTML = `<div class="pv-stage"><img class="pv-img" alt="${esc(name)}" draggable="false"></div>
    <div class="pv-bar"><div class="pv-cap"><b>${esc(name)}</b><span id="pv-what"></span></div><div id="pv-acts"></div></div>`;
  const onResize = () => { clamp(); paint(); };
  const l = openLayer(root, { onClose: () => { if (url) URL.revokeObjectURL(url); window.removeEventListener('resize', onResize); } });
  const close = () => l.close();
  const img = $('.pv-img', root), stage = $('.pv-stage', root), acts = $('#pv-acts', root);
  let file = null, url = null, turn = 0, busy = false; // waiting to be saved: a new picture and/or quarter turns
  let scale = 1, tx = 0, ty = 0, drop = 0;
  // A quarter turn shows the picture sideways, so it's made smaller to still fit the screen.
  const fit = () => {
    if (!(turn % 2) || !img.naturalWidth) return 1;
    const W = stage.clientWidth, H = stage.clientHeight, w = img.naturalWidth, h = img.naturalHeight;
    if (!W || !H) return 1;
    return Math.min(W / h, H / w) / Math.min(W / w, H / h);
  };
  const paint = (anim) => {
    img.style.transition = anim ? 'transform .18s' : 'none';
    img.style.transform = `translate(${tx}px, ${ty + drop}px) scale(${scale * fit()}) rotate(${turn * 90}deg)`;
    root.style.background = drop ? `rgba(0,0,0,${Math.max(0.3, 0.94 - drop / 400)})` : '';
  };
  const clamp = () => {
    if (scale <= 1) { scale = 1; tx = ty = 0; return; }
    const mx = stage.clientWidth * (scale - 1) / 2, my = stage.clientHeight * (scale - 1) / 2;
    tx = Math.max(-mx, Math.min(mx, tx)); ty = Math.max(-my, Math.min(my, ty));
  };
  const zoomAt = (s, cx, cy) => {
    const r = stage.getBoundingClientRect(), px = cx - r.left - r.width / 2, py = cy - r.top - r.height / 2;
    tx = px - (px - tx) * s / scale; ty = py - (py - ty) * s / scale; scale = s; clamp();
  };
  img.onload = () => paint();
  photoURL(photoId).then((u) => { if (u && !file) img.src = u; });

  const pending = () => !!file || turn % 4 !== 0;
  const btn = (id, label, ic, cls = '') => `<button type="button" class="btn ${cls}" id="${id}">${ic ? icon(ic) : ''}${label}</button>`;
  // The same bar as on the sheets (sheetBar), drawn again as what can be done changes.
  const bar = () => {
    const wait = pending();
    $('#pv-what', root).textContent = file ? 'New photo, not saved yet' : turn % 4 ? 'Turned, not saved yet' : own ? (pid ? '' : 'Your photo') : e.recipe_id ? 'Recipe picture' : 'Food picture';
    if (pid) $('#pv-what', root).textContent = [`${whose(pid)} diary`, $('#pv-what', root).textContent].filter(Boolean).join(' · ');
    const extra = wait ? btn('pv-turn', 'Turn', 'rotate') : !canEdit ? (e.recipe_id ? btn('pv-recipe', 'View recipe', 'book') : '')
      : own ? btn('pv-new', 'Replace', 'camera') + btn('pv-turn', 'Turn', 'rotate') + btn('pv-del', 'Remove', 'trash', 'danger') : btn('pv-new', 'Use my own photo', 'camera');
    acts.innerHTML = `<div class="sheet-extra">${extra}</div><div class="sheet-bar"><button type="button" class="btn" data-back hidden>${icon('left')}Back</button>${wait ? btn('pv-save', 'Save', 'check', 'primary sb-main') : ''}<button type="button" class="btn" data-close>${wait ? 'Cancel' : 'Close'}</button></div>`;
    l.setBack(wait ? undo : null);
  };
  const reset = () => { scale = 1; tx = ty = 0; drop = 0; };
  const undo = async () => {
    if (url) URL.revokeObjectURL(url);
    file = url = null; turn = 0; reset(); bar();
    const u = await photoURL(photoId); if (u) img.src = u;
  };
  bar();
  const pick = () => {
    const inp = document.createElement('input');
    inp.type = 'file'; inp.accept = 'image/*';
    inp.onchange = () => {
      const f = inp.files[0]; if (!f) return;
      if (url) URL.revokeObjectURL(url);
      file = f; url = URL.createObjectURL(f); turn = 0; reset();
      img.src = url; bar();
    };
    chooseImage(inp);
  };
  const save = async (b) => {
    if (busy) return;
    busy = true; b.disabled = true; b.lastChild.textContent = 'Saving...';
    try {
      let f = file || await (await fetch(img.src)).blob();
      if (turn % 4) f = await turnImage(f, turn % 4);
      const fd = new FormData();
      fd.append('file', await shrinkImage(f), 'meal.jpg'); fd.append('kind', 'meal'); fd.append('caption', name); // private: in Photos for this person only
      const id = (await api('/api/photos', { method: 'POST', body: fd, timeout: 60000 })).id;
      await PUT(`/api/diary/${e.id}`, { photo_id: id });
      if (own) photoCache.delete(photoId);
      close(); toast('Photo saved'); render();
    } catch (err) { busy = false; b.disabled = false; b.lastChild.textContent = 'Save'; fail(err); }
  };
  acts.onclick = async (ev) => {
    const b = ev.target.closest('button'); if (!b || busy) return;
    if (b.matches('[data-close]')) close();
    else if (b.matches('[data-back]')) l.back();
    else if (b.id === 'pv-recipe') { close(); location.hash = `#/recipe/${e.recipe_id}`; }
    else if (b.id === 'pv-new') pick();
    else if (b.id === 'pv-turn') { turn = (turn + 1) % 4; reset(); paint(true); bar(); }
    else if (b.id === 'pv-save') save(b);
    else if (b.id === 'pv-del') {
      if (!await confirmSheet(e.recipe_id ? 'Remove your photo? The recipe picture shows instead.' : 'Remove your photo from this entry?', 'Remove')) return;
      try { await PUT(`/api/diary/${e.id}`, { photo_id: null }); photoCache.delete(photoId); close(); toast('Photo removed'); render(); } catch (err) { fail(err); }
    }
  };

  // Gestures: one finger pans a zoomed picture or, at normal size, swipes down to close; two fingers pinch.
  const pts = new Map();
  let pinch = null, start = null, lastTap = 0;
  stage.addEventListener('pointerdown', (ev) => {
    stage.setPointerCapture(ev.pointerId);
    pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    if (pts.size === 2) {
      const [a, b] = [...pts.values()];
      pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, s: scale }; start = null; drop = 0;
    } else if (pts.size === 1) start = { x: ev.clientX, y: ev.clientY, tx, ty, moved: false };
  });
  stage.addEventListener('pointermove', (ev) => {
    if (!pts.has(ev.pointerId)) return;
    pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    if (pinch && pts.size === 2) {
      const [a, b] = [...pts.values()];
      zoomAt(Math.max(1, Math.min(5, pinch.s * Math.hypot(a.x - b.x, a.y - b.y) / pinch.d)), (a.x + b.x) / 2, (a.y + b.y) / 2);
      paint(); return;
    }
    if (!start) return;
    const dx = ev.clientX - start.x, dy = ev.clientY - start.y;
    if (Math.hypot(dx, dy) > 8) start.moved = true;
    if (scale > 1) { tx = start.tx + dx; ty = start.ty + dy; clamp(); }
    else drop = Math.max(0, dy);
    paint();
  });
  const up = (ev) => {
    if (!pts.delete(ev.pointerId)) return;
    if (pinch) { if (pts.size < 2) pinch = null; if (!pts.size) { clamp(); paint(true); } start = null; return; }
    const s = start; start = null;
    if (!s) return;
    if (drop > 110 && ev.type === 'pointerup') return close();
    if (drop) { drop = 0; paint(true); }
    if (!s.moved && ev.type === 'pointerup') { // double tap: zoom in where tapped, or back out
      const now = Date.now();
      if (now - lastTap < 300) { lastTap = 0; if (scale > 1) { scale = 1; clamp(); } else zoomAt(2.5, ev.clientX, ev.clientY); paint(true); }
      else lastTap = now;
    }
  };
  stage.addEventListener('pointerup', up);
  stage.addEventListener('pointercancel', up);
  addEventListener('resize', onResize);
}
// A picture turned clockwise by quarter turns, as a JPEG.
async function turnImage(blob, quarters) {
  const bmp = await createImageBitmap(blob);
  const side = quarters % 2, c = document.createElement('canvas');
  c.width = side ? bmp.height : bmp.width; c.height = side ? bmp.width : bmp.height;
  const g = c.getContext('2d');
  g.translate(c.width / 2, c.height / 2); g.rotate(quarters * Math.PI / 2); g.drawImage(bmp, -bmp.width / 2, -bmp.height / 2);
  const out = await new Promise((res) => c.toBlob(res, 'image/jpeg', 0.9));
  return new File([out], 'meal.jpg', { type: 'image/jpeg' });
}
// The Meal picker and the meal photo, shared by the two diary edit sheets.
const slotPick = (e) => `<label class="f"><span>Meal</span><select id="de-slot">${SLOTS.map((x) => `<option ${x === (e.slot || 'Snack') ? 'selected' : ''}>${x}</option>`).join('')}</select></label>`;
// The picture itself is what you tap to change it (no Change photo button); without one there is Add a photo.
const PIC_TAP = `<span class="go hchg" aria-hidden="true">${icon('camera')}</span>`;
const entryPhoto = (e) => `<div class="stack" id="de-pic"><label class="${e.photo_id ? 'epic' : 'btn sm'}" title="${e.photo_id ? 'Change photo' : 'Add a photo'}">${e.photo_id ? `<img class="bigphoto" data-photo="${e.photo_id}" alt="Change photo">${PIC_TAP}` : `${icon('camera')}<span>Add a photo</span>`}<input type="file" accept="image/*" hidden></label>${PASTE_HINT}</div>`;
// The picked (or pasted) picture is only previewed; save() uploads it, so Cancel leaves nothing behind.
function entryPhotoPick(s) {
  let file = null;
  const box = $('#de-pic', s.el);
  const pick = (f) => {
    file = f;
    const img = new Image(), url = URL.createObjectURL(f);
    img.className = 'bigphoto'; img.alt = 'Your picture'; img.onload = () => URL.revokeObjectURL(url); img.src = url;
    const tap = $('label', box), inp = $('input', tap);
    tap.className = 'epic'; tap.title = 'Change photo'; tap.innerHTML = PIC_TAP; tap.prepend(img); tap.append(inp);
    $('#em-share', s.el)?.remove(); // it would share the picture being replaced
  };
  $('input', box).onchange = (ev) => { const f = ev.target.files[0]; if (f) pick(f); ev.target.value = ''; };
  onPasteImage(s.el, pick);
  return {
    get picked() { return !!file; },
    async upload(caption) {
      const fd = new FormData();
      fd.append('file', await shrinkImage(file), 'meal.jpg'); fd.append('kind', 'meal'); fd.append('caption', caption); // private: in Photos for this person only
      return (await api('/api/photos', { method: 'POST', body: fd, timeout: 60000 })).id;
    },
  };
}
// A logged food that isn't a recipe keeps only its totals, so the amount is read back from the text
// foodPortion writes: "Name (0.67 cup)" or "Name (2 × 1 cup)". A bare number, "Bagel (3)", is a count (label '').
function readAmount(text) {
  if (!text.endsWith(')')) return null;
  let depth = 0, i = text.length - 1;
  for (; i >= 0; i--) { if (text[i] === ')') depth++; else if (text[i] === '(' && !--depth) break; }
  if (i < 1) return null;
  const inner = text.slice(i + 1, -1), m = /^([\d ./]+) × (.+)$/.exec(inner);
  const name = text.slice(0, i).trim();
  if (/^\d{1,2}([ ./]\d+)*$/.test(inner)) return { name, amt: parseNum(inner), label: '', counted: true };
  return { name, amt: m ? parseNum(m[1]) : 1, label: m ? m[2] : inner, counted: !!m };
}
const amountSuffix = (amt, label) => (label ? ` (${amt === 1 ? '' : numText(amt) + ' × '}${label})` : ` (${numText(amt)})`);
// Edit food's Measure and How many, as in Log food. Changing either rewrites the numbers and the amount in the name.
async function entryAmount(s, e) {
  const read = readAmount(e.text);
  const found = read?.label ? await api('/api/foods?q=' + encodeURIComponent(read.name) + '&limit=100', { nocache: true }).catch(() => []) : [];
  const food = found.find((f) => f.name === read.name);
  const per100 = food && parseJSON(food.per100, null);
  const portions = per100 ? parseJSON(food.portions, []) : [];
  // "(homemade)" is part of the name; "(0.67 cup)" or a catalog food's own serving is an amount.
  const isAmt = !!read && (read.counted || /^[\d½¼¾]/.test(read.label) || (!!food && (read.label === food.serving || portions.some((p) => p.label === read.label))));
  const label = isAmt ? read.label : '1 serving';
  let amt = isAmt && read.amt > 0 ? read.amt : 1, mi = 0, suffix = isAmt ? e.text.slice(read.name.length) : '';
  const keys = ENTRY_KEYS;
  const field = (k) => $('#de-' + k, s.el);
  // Each measure has its values for one of it; the logged one comes from the boxes, so corrections are kept.
  const own = { label, g: portions.find((p) => p.label === label)?.g, unit: {} };
  for (const k of keys) own.unit[k] = field(k).value === '' ? null : Number(field(k).value) / amt;
  const measures = [own, ...(isAmt ? portions : []).filter((p) => p.label !== label)
    .map((p) => ({ label: p.label, g: p.g, unit: Object.fromEntries(keys.map((k) => [k, per100[k] == null ? null : per100[k] * p.g / 100])) }))];
  const box = $('#de-amt', s.el);
  box.innerHTML = `${measures.length > 1 ? `<label class="f"><span>Measure</span><select id="de-m">${measures.map((m, i) => `<option value="${i}">${esc(m.label)}${!m.g || m.label === '100 g' ? '' : ` (${Math.round(m.g)} g)`}</option>`).join('')}</select></label>` : ''}
    <div class="modserv"><div class="grow"><b>How many</b><div class="sub muted" id="de-what"></div></div><div class="stepper"><button type="button" id="de-less" aria-label="Less">−</button>${stepInp('de-sv', 'How many')}<button type="button" id="de-more" aria-label="More">+</button></div></div>`;
  const what = () => { const l = measures[mi].label; $('#de-what', s.el).textContent = !l ? 'each' : isAmt || amt !== 1 ? `× ${l}` : 'as logged'; };
  const apply = () => {
    for (const k of keys) { const u = measures[mi].unit[k], r = k === 'kcal' ? 1 : 10; field(k).value = u == null ? '' : Math.round(u * amt * r) / r; }
    const cur = $('#de-text', s.el).value.trim(), name = suffix && cur.endsWith(suffix) ? cur.slice(0, -suffix.length) : cur;
    suffix = !isAmt && amt === 1 ? '' : amountSuffix(amt, measures[mi].label);
    if (name) $('#de-text', s.el).value = name + suffix;
    what();
  };
  for (const k of keys) field(k).addEventListener('input', () => { measures[mi].unit[k] = field(k).value === '' ? null : Number(field(k).value) / amt; });
  if ($('#de-m', s.el)) $('#de-m', s.el).onchange = (ev) => { mi = Number(ev.target.value); apply(); };
  const show = typedStep($('#de-sv', s.el), () => amt, (v) => { amt = v; apply(); });
  $('#de-less', s.el).onclick = () => { amt = Math.max(0.25, amt - 0.25); show(); apply(); };
  $('#de-more', s.el).onclick = () => { amt += 0.25; show(); apply(); };
  what();
}
const ENTRY_KEYS = ['kcal', 'protein_g', 'carbs_g', 'fat_g', 'sugar_g', 'added_sugar_g'];
// Diary: change a logged food that isn't a recipe (name, meal, amount, calories, note).
function entrySheet(e) {
  const num = (k, label) => `<label class="f"><span>${label}</span><input type="number" inputmode="decimal" id="de-${k}" value="${e[k] ?? ''}"></label>`;
  const s = sheet(`<h2>Edit food</h2><div class="stack">${entryPhoto(e)}
    <label class="f"><span>What did you eat?</span><input type="text" id="de-text" value="${esc(e.text)}"></label>
    ${slotPick(e)}
    <div class="stack" id="de-amt"></div>
    <div class="grid2">${num('kcal', 'Calories')}${num('protein_g', 'Protein (g)')}${num('carbs_g', 'Carbs (g)')}${num('fat_g', 'Fat (g)')}${num('sugar_g', 'Sugar (g)')}${num('added_sugar_g', 'Added sugar (g)')}</div>
    <label class="f"><span>Note</span><input type="text" id="de-note" value="${esc(e.note)}"></label>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn primary" id="de-save">Save</button></div></div>`, { pid: isMe(e.profile_id) ? 0 : e.profile_id });
  hydratePhotos(s.el);
  const pic = entryPhotoPick(s);
  entryAmount(s, e);
  // Left unread (the app was closed mid-read): read the label again from a new photo.
  // Any other one: its label can still be read, for the numbers.
  if (!bg.jobs.some((j) => j.entryId === e.id)) {
    $('#de-note', s.el).closest('label').insertAdjacentHTML('afterend', `<button type="button" class="btn sm" id="de-rl" style="align-self:flex-start">${icon('camera')}${pendText(e.id) ? 'Read the label again' : 'Read its label'}</button>`);
    $('#de-rl', s.el).onclick = async () => {
      const f = await pickPhoto(false); if (!f) return;
      s.close();
      labelRead({ labelFile: f, entryId: e.id, date: e.date, name: justFood(e.text), note: e.note, pid: s.pid });
    };
  }
  $('#de-save', s.el).onclick = async (ev) => {
    const btn = ev.currentTarget;
    const text = $('#de-text', s.el).value.trim(); if (!text) return toast('Type what you ate');
    const body = { text, slot: $('#de-slot', s.el).value, note: $('#de-note', s.el).value.trim() };
    for (const k of ENTRY_KEYS) { const v = $('#de-' + k, s.el).value; body[k] = v === '' ? null : Number(v); }
    btn.disabled = true;
    try {
      if (pic.picked) body.photo_id = await pic.upload(text);
      await PUT(`/api/diary/${e.id}`, body); s.close(); toast('Updated'); render();
    } catch (err) { btn.disabled = false; fail(err); }
  };
}

// Food catalog pick: choose a measure (1 cup, 1 container, 100 g) and how many, see the nutrition.
// USDA foods carry per-100 g values and gram weights; foods typed in by hand only have one serving.
// Where a food's numbers come from, said where the food is shown. Open Food Facts asks for this notice, with both links (ODbL 4.3).
// A food found online and saved since has its `origin`; one from before that has none, and could be from either.
const credLink = (url, t) => `<a href="${url}" target="_blank" rel="noopener">${t}</a>`;
const FDC_LINK = credLink('https://fdc.nal.usda.gov', 'USDA FoodData Central'), OFF_LINK = credLink('https://openfoodfacts.org', 'Open Food Facts');
const ODBL_LINK = credLink('https://opendatacommons.org/licenses/odbl/1-0/', 'Open Database License (ODbL)');
const FOOD_CREDIT = { usda: `Nutrition: ${FDC_LINK} (SR Legacy).`, fdc: `Nutrition: ${FDC_LINK} (from the maker’s label).`,
  off: `Contains information from ${OFF_LINK}, which is made available here under the ${ODBL_LINK}. Volunteers enter it: check it against your package.`,
  online: `Found online: ${FDC_LINK} or ${OFF_LINK} (${ODBL_LINK}).` };
const foodOrigin = (f) => (f ? f.origin || f.source : '');
const foodCredit = (f) => (FOOD_CREDIT[foodOrigin(f)] ? `<div class="sub muted">${FOOD_CREDIT[foodOrigin(f)]}</div>` : '');
function parseJSON(t, d) { try { return t ? JSON.parse(t) : d; } catch { return d; } }
const NUTR_ROWS = [['kcal', 'Calories', ''], ['protein_g', 'Protein', 'g'], ['carbs_g', 'Carbs', 'g'], ['fiber_g', 'Fiber', 'g'],
  ['sugar_g', 'Sugars', 'g'], ['added_sugar_g', 'Added sugars', 'g'], ['fat_g', 'Fat', 'g'], ['sat_fat_g', 'Saturated fat', 'g'], ['cholesterol_mg', 'Cholesterol', 'mg'],
  ['sodium_mg', 'Sodium', 'mg'], ['potassium_mg', 'Potassium', 'mg']];
function foodPortion(body, f, save, foot) {
  const per100 = parseJSON(f.per100, null);
  const portions = per100 ? parseJSON(f.portions, []) : [];
  let pi = 0, amt = 1;
  const nutr = () => {
    const out = {};
    for (const [k] of NUTR_ROWS) {
      if (per100 && portions.length) out[k] = per100[k] == null ? null : per100[k] * portions[pi].g / 100 * amt;
      else out[k] = f[k] == null ? null : f[k] * amt;
    }
    return out;
  };
  const label = () => portions.length ? portions[pi].label : (f.serving || '1 serving');
  body.innerHTML = `<div class="stack"><div><h3 style="margin:0">${esc(f.name)}</h3>${descLine(f.description)}
    ${f.package ? `<div class="sub muted">Typical package: ${esc(f.package)}</div>` : ''}</div>
    ${portions.length > 1 ? `<label class="f"><span>Measure</span><select id="fp-p">${portions.map((p, i) => `<option value="${i}">${esc(p.label)}${p.label === '100 g' ? '' : ` (${Math.round(p.g)} g)`}</option>`).join('')}</select></label>` : ''}
    <div class="modserv"><div class="grow"><b>How many</b><div class="sub muted" id="fp-l"></div></div><div class="stepper"><button id="m" aria-label="Less">−</button>${stepInp('sv', 'How many')}<button id="p" aria-label="More">+</button></div></div>
    <details class="mods"><summary><span class="grow"><b>Nutrition</b></span>${icon('down')}</summary><table id="fp-n" class="nutri"></table></details>
    ${foodCredit(f)}</div>`;
  const upd = () => {
    $('#fp-l', body).textContent = `× ${label()}`;
    const n = nutr();
    $('#fp-n', body).innerHTML = NUTR_ROWS.filter(([k]) => n[k] != null).map(([k, name, u]) =>
      `<tr class="${k === 'kcal' ? 'kc' : ''}"><td>${name}</td><td><b>${k === 'kcal' ? round(n[k]) : Math.round(n[k] * 10) / 10}</b> ${u || 'kcal'}</td></tr>`).join('');
    const kc = body.closest('.sheet')?.querySelector('#l-kc'); // Log food's footer
    if (kc) kc.innerHTML = n.kcal != null ? `<b>${round(n.kcal)} kcal</b>` : '';
  };
  upd();
  if ($('#fp-p', body)) $('#fp-p', body).onchange = (e) => { pi = Number(e.target.value); upd(); };
  const show = typedStep($('#sv', body), () => amt, (v) => { amt = v; upd(); });
  $('#m', body).onclick = () => { amt = Math.max(0.25, amt - 0.25); show(); upd(); };
  $('#p', body).onclick = () => { amt += 0.25; show(); upd(); };
  foot(() => {
    const n = nutr();
    const r = (x) => x == null ? null : Math.round(x * 10) / 10;
    save({ text: f.name + amountSuffix(amt, label()), kcal: r(n.kcal), carbs_g: r(n.carbs_g), protein_g: r(n.protein_g), fat_g: r(n.fat_g), sugar_g: r(n.sugar_g), added_sugar_g: r(n.added_sugar_g) });
  });
}

// What a recipe or food is and why you'd pick it (its `description`, which may be empty or, on an older PC, missing).
// cut: 'one' line (lists) or 'two' (recipe cards), with an ellipsis when it is longer. Nothing at all when there is none.
const descLine = (t, cut = '') => (t ? `<span class="desc ${cut}">${esc(t)}</span>` : '');
// Is food f surely this item? The same name, or what the notes go by (catalogFits).
const surelyFood = (name, f) => f.name.trim().toLowerCase() === name.trim().toLowerCase() || catalogFits(name, f);
// The description on the sheet of a kitchen, grocery or plan row, which has none of its own: that of the food it surely is.
// It comes in above the sheet's fields once it's open. foods: where to look, if not the food search. menu: a tap there does
// something at once, so its buttons stay where they are when the text comes in.
async function rowDesc(s, name, { foods = null, menu = false } = {}) {
  try {
    const x = (await (foods || api('/api/foods?q=' + encodeURIComponent(name) + '&limit=5', { nocache: true }))).find((f) => surelyFood(name, f));
    if (s.open) putDesc(s, x && x.description, menu);
  } catch { /* offline */ }
}
// still: a sheet stands on the bottom of the screen, so text above the buttons only moves them once it is as tall as it gets;
// scrolling by as much puts them back.
function putDesc(s, text, still = false) {
  const stack = $('.stack', s.el), top = () => stack.getBoundingClientRect().top, was = top();
  $('.rowdesc', s.el)?.remove();
  if (text) stack.insertAdjacentHTML('beforebegin', `<p class="rowdesc">${descLine(text)}</p>`);
  if (still) stack.closest('.sheet-body').scrollTop += top() - was;
}
// A cooked meal or planned meal that has a recipe comes with that recipe's description; anything else goes by its name.
// (recipe_id on any other kitchen or grocery row only says what it was bought for.)
const mealDesc = (s, x, name, opt) => (x.recipe_id ? putDesc(s, x.recipe_description) : rowDesc(s, name, opt));

// A catalog or online food as a row in a pick list
const foodRow = (f, attr) => `<li ${attr} style="cursor:pointer"><div class="grow">${esc(f.name)}<div class="sub">${esc(f.serving || '1 serving')} · ${f.kcal == null ? 'no calories yet' : `${round(f.kcal)} kcal`}${f.protein_g != null ? ' · ' + round(f.protein_g) + ' g protein' : ''}${f.food_group ? ' · ' + esc(f.food_group) : ''}${foodOrigin(f) === 'off' ? ' · Open Food Facts' : ''}</div>${f.package ? `<div class="sub muted">Package: ${esc(f.package)}</div>` : ''}${descLine(f.description, 'one')}</div>${GO}</li>`;

// A plain name for a catalog food: USDA's 'Sauce, pasta, spaghetti/marinara, ready-to-serve' ->
// 'Pasta sauce', 'Beans, black, mature seeds, canned' -> 'Black beans', 'Bananas, raw' -> 'Bananas'.
// Short names match recipe ingredients and the fridge better. The person can still edit it.
const FOOD_FILLER = /^(raw|fresh|ready-to-serve|ready-to-eat|prepared|unprepared|commercial|nfs|all varieties|with salt|without salt|mature seeds|grade a|regular|plain|enriched|unenriched)$/i;
function shortFood(f) {
  if (f.source !== 'usda') return f.name;
  const parts = f.name.replace(/\s*\(.*?\)/g, '').split(',').map((p) => p.trim()).filter((p) => p && !FOOD_FILLER.test(p));
  if (!parts.length) return f.name;
  let n = parts[0];
  if (parts[1] && parts[1].split(/\s+/).length <= 2) n = parts[1] + ' ' + n.toLowerCase();
  return n[0].toUpperCase() + n.slice(1);
}
// Sizes to offer for a food: typical packages ('24 oz jar'), then USDA's measures ('1 cup').
function foodSizes(f) {
  const pk = (f.package || '').split(/\s*·\s*/).filter((s) => /^[\d½¼¾]/.test(s));
  const po = parseJSON(f.portions, []).map((p) => p.label).filter((l) => l !== '100 g');
  return [...new Set([...pk, ...po])];
}

// Food suggestions under a text field: type to search the catalog, pick one with a tap or the
// arrow keys + Enter. Enter with nothing highlighted leaves the field as typed (the form submits).
// With onMeal (My kitchen), recipes whose title matches come first, and the last row adds the
// typed text as a homemade meal: onMeal({ name, recipe_id }).
// query(text) picks the part to search for (the recipe quick-add drops the amount: "2 cups flo" -> "flo").
function foodSuggest(input, onPick, { onMeal, query } = {}) {
  if (input.dataset.sugg) return;
  input.dataset.sugg = '1';
  input.setAttribute('autocomplete', 'off');
  const wrap = document.createElement('div');
  wrap.className = 'sugg-wrap';
  wrap.style.flex = input.style.flex; input.style.flex = ''; input.style.width = '100%';
  if (input.style.gridArea) { wrap.style.gridArea = input.style.gridArea; }
  const had = document.activeElement === input;
  input.replaceWith(wrap); wrap.appendChild(input);
  if (had) input.focus();
  const ul = document.createElement('ul');
  ul.className = 'sugg'; ul.setAttribute('role', 'listbox'); ul.hidden = true;
  wrap.appendChild(ul);
  let foods = [], hi = -1, seq = 0, t;
  const hide = () => { ul.hidden = true; hi = -1; };
  const mark = () => $$('li', ul).forEach((li, i) => li.classList.toggle('hi', i === hi));
  const search = async () => {
    const q = (query ? query(input.value) : input.value).trim(), my = ++seq;
    if (q.length < 2) return hide();
    const words = q.toLowerCase().split(/\s+/);
    let fs, rs = [];
    try {
      [fs, rs] = await Promise.all([api('/api/foods?q=' + encodeURIComponent(q) + '&limit=20', { nocache: true }),
        onMeal ? api('/api/recipes?q=' + encodeURIComponent(words[0]), { nocache: true }).catch(() => []) : []]);
    } catch { return; }
    if (my !== seq || document.activeElement !== input) return;
    rs = rs.filter((r) => words.every((w) => r.title.toLowerCase().includes(w))).slice(0, 3);
    // Variants that shorten to the same name ('Pasta sauce' and 'Pasta sauce, low sodium') show
    // once: the best-ranked one. The full USDA name is still shown on the picked food.
    const seen = new Set();
    fs = fs.filter((f) => { const k = shortFood(f).toLowerCase(); return !seen.has(k) && seen.add(k); }).slice(0, 8);
    foods = [...rs.map((r) => ({ recipe: r })), ...fs, ...(onMeal ? [{ meal: q }] : [])]; hi = -1;
    if (!foods.length) return hide();
    ul.innerHTML = foods.map((f, i) => f.recipe ? `<li role="option" data-i="${i}"><div class="row" style="gap:8px"><span class="grow">${esc(f.recipe.title)}</span><span class="ftype meal">Recipe</span></div><div class="sub">Homemade meal${f.recipe.category ? ' · ' + esc(f.recipe.category) : ''}</div></li>`
      : f.meal ? `<li role="option" data-i="${i}"><div>Add “${esc(f.meal)}” as a homemade meal</div><div class="sub">Something you cooked: chili, soup, a casserole...</div></li>`
      : `<li role="option" data-i="${i}"><div>${esc(shortFood(f))}</div><div class="sub">${esc(f.name !== shortFood(f) ? f.name : (f.food_group || ''))}${f.package ? ' · ' + esc(f.package) : ''}</div></li>`).join('');
    ul.hidden = false;
  };
  const pick = (i) => {
    const f = foods[i]; hide(); seq++;
    if (!f) return;
    if (f.recipe) onMeal({ name: f.recipe.title, recipe_id: f.recipe.id });
    else if (f.meal) onMeal({ name: f.meal.charAt(0).toUpperCase() + f.meal.slice(1) });
    else onPick(f);
  };
  input.addEventListener('input', () => { clearTimeout(t); t = setTimeout(search, 180); });
  input.addEventListener('keydown', (e) => {
    if (ul.hidden) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); hi = (hi + (e.key === 'ArrowDown' ? 1 : -1) + foods.length + 1) % (foods.length + 1); if (hi === foods.length) hi = -1; mark(); }
    else if (e.key === 'Enter' && hi >= 0) { e.preventDefault(); e.stopImmediatePropagation(); pick(hi); }
    else if (e.key === 'Escape') { e.stopPropagation(); hide(); }
  });
  input.addEventListener('blur', () => setTimeout(hide, 150));
  ul.addEventListener('mousedown', (e) => e.preventDefault()); // keep focus so the tap lands
  ul.addEventListener('click', (e) => { const li = e.target.closest('[data-i]'); if (li) pick(Number(li.dataset.i)); });
}

// After picking a food: confirm the name and choose how much. onAdd({ name, qty, location }).
function foodQtySheet(f, { title, verb = 'Add', withLoc = false, loc = '', from = null }, onAdd) {
  const sizes = foodSizes(f);
  let n = 1;
  const s = sheet(`<h2>${esc(title)}</h2><div class="stack">
    <label class="f"><span>Name</span><input type="text" id="fq-n" value="${esc(shortFood(f))}"></label>
    ${f.name !== shortFood(f) ? `<div class="sub muted" style="margin-top:-6px">${esc(f.name)}</div>` : ''}
    ${descLine(f.description)}
    <div class="grid2"><label class="f"><span>Size</span><select id="fq-s">${sizes.map((z) => `<option>${esc(z)}</option>`).join('')}<option value="each">Each (count)</option><option value="">Other amount…</option></select></label>
      <div class="f"><span>How many</span><div class="stepper wide"><button type="button" id="fq-m" aria-label="Fewer">−</button><input type="number" id="fq-c" inputmode="decimal" min="0" step="1" value="1" aria-label="How many"><button type="button" id="fq-p" aria-label="More">+</button></div></div></div>
    <div class="f" id="fq-ow" hidden><span>Amount</span>${amtField('', { id: 'fq-o' })}</div>
    <label class="f"><span>Description</span><input type="text" id="fq-d" placeholder="e.g. Prego three cheese"></label>
    ${withLoc ? `<div class="grid2"><label class="f"><span>Where</span><select id="fq-l"><option value="">Auto</option>${LOCS.map(([k, l]) => `<option value="${k}" ${k === loc ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
      <label class="f"><span>Packaging</span><select id="fq-k"><option value="">Auto</option>${PKGS.map(([k, l]) => `<option value="${k}">${l}</option>`).join('')}</select></label></div>` : ''}
    <div class="muted" id="fq-x"></div>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn primary" id="fq-go">${esc(verb)}</button></div></div>`, { from, pid: 0 });
  const el = s.el, size = $('#fq-s', el);
  const qty = () => {
    const z = size.value === '' ? amtValue(other) : size.value;
    if (z === 'each') return String(n);
    if (!z) return n === 1 ? '' : String(n);
    return n === 1 ? z : `${fmtNum(n)} × ${z}`;
  };
  // "Other…" turns the Size box into a text box; clearing it goes back to the list.
  const other = $('#fq-o', el);
  const cnt = $('#fq-c', el);
  const upd = (typing) => {
    if (typing !== true) cnt.value = String(n);
    const q = qty();
    $('#fq-x', el).textContent = q ? 'Quantity: ' + q : '';
  };
  size.onchange = () => {
    $('#fq-ow', el).hidden = size.value !== '';
    if (!size.value) $('.amt-n', other).focus();
    upd();
  };
  other.addEventListener('input', () => upd(true)); other.addEventListener('change', () => upd(true));
  $('#fq-m', el).onclick = () => { n = Math.max(1, n - 1); upd(); };
  $('#fq-p', el).onclick = () => { n += 1; upd(); };
  // The count can also be typed; a blank or zero box snaps back on blur.
  cnt.onfocus = () => cnt.select();
  cnt.oninput = () => { const v = Number(cnt.value); if (v > 0) { n = v; upd(true); } };
  cnt.onblur = () => upd();
  $('#fq-go', el).onclick = async () => {
    const name = $('#fq-n', el).value.trim(); if (!name) return toast('Give it a name');
    $('#fq-go', el).disabled = true;
    try { await onAdd({ name, qty: qty(), note: $('#fq-d', el).value.trim(), location: withLoc ? $('#fq-l', el).value : undefined, package: withLoc ? $('#fq-k', el).value || undefined : undefined }); s.close(true); }
    catch (err) { $('#fq-go', el).disabled = false; fail(err); }
  };
  el.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') { e.preventDefault(); $('#fq-go', el).click(); } });
  upd();
  return s;
}

// A homemade meal for My kitchen (a pot of chili frozen in containers). Each container is one
// count, so "Ate one" on the row can take them out one at a time.
// (What is left after cooking is asked in Who ate it: whoAte.)
// saved(row id, name, where): the sheet it came from stays (a picture that can be used for more); without it they all close.
function mealSheet({ name = '', recipe_id = null, n = 4, loc = '', unit = 'container', intro = '', from = null, saved = null }) {
  loc = loc === 'freezer' ? 'freezer' : 'fridge';
  let stored = '';
  const s = sheet(`<h2>Add a meal to my kitchen</h2><div class="stack">
    ${intro ? `<p class="muted" style="margin:0">${intro}</p>` : ''}
    <label class="f"><span>Meal</span><input type="text" id="ml-n" value="${esc(name)}" placeholder="e.g. Chili"></label>
    <div class="grid2"><div class="f"><span>${unit === 'serving' ? 'Servings' : 'Containers'}</span><div class="stepper"><button type="button" id="ml-m">−</button>${stepInp('ml-c', unit === 'serving' ? 'Servings' : 'Containers')}<button type="button" id="ml-p">+</button></div></div>
      <div class="f"><span>Where</span><div class="seg" id="ml-l">${LOCS.filter(([k]) => k !== 'pantry').map(([k, l]) => `<button type="button" data-l="${k}" class="${k === loc ? 'on' : ''}">${l}</button>`).join('')}</div></div></div>
    <div class="f"><span>How is it put away?</span><div class="seg wrap" id="ml-st">${Reheat.STORED.map(([k, l]) => `<button type="button" data-st="${k}">${l}</button>`).join('')}</div><small class="muted">Used for the thaw and reheat steps.</small></div>
    <label class="f"><span>Description</span><input type="text" id="ml-d" placeholder="e.g. 2 cups each, extra spicy"></label>
    <small class="muted">Use-by dates for cooked food: about 4 days in the fridge, 3 months frozen.</small>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn" id="ml-plan">${icon('cal')}Save &amp; plan a day</button><button type="button" class="btn primary" id="ml-go">Add</button></div></div>`, { from, pid: 0 });
  const el = s.el;
  $('#ml-st', el).onclick = (e) => { const b = e.target.closest('[data-st]'); if (!b) return; stored = stored === b.dataset.st ? '' : b.dataset.st; $$('[data-st]', el).forEach((x) => x.classList.toggle('on', x.dataset.st === stored)); };
  n = Math.max(1, Math.round(n) || 1);
  const upd = typedStep($('#ml-c', el), () => n, (v) => { n = Math.max(1, Math.round(v)); });
  $('#ml-m', el).onclick = () => { n = Math.max(1, n - 1); upd(); };
  $('#ml-p', el).onclick = () => { n += 1; upd(); };
  $('#ml-l', el).onclick = (e) => { const b = e.target.closest('[data-l]'); if (!b) return; loc = b.dataset.l; $$('[data-l]', el).forEach((x) => x.classList.toggle('on', x === b)); };
  const save = async (plan) => {
    const nm = $('#ml-n', el).value.trim(); if (!nm) return toast('Give it a name');
    $('#ml-go', el).disabled = $('#ml-plan', el).disabled = true;
    try {
      const r = await POST('/api/fridge', { name: nm, qty: `${n} ${unit}${n === 1 ? '' : 's'}`, note: $('#ml-d', el).value.trim(), location: loc, meal: true, recipe_id, stored });
      if (saved) { s.leave(); saved(r.id, nm, loc); } else { s.close(true); toast(`Saved ${nm}: ${n} ${unit}${n === 1 ? '' : 's'} in the ${loc}`, 2400, null, '#/fridge'); render(); }
      if (plan) planSheet({ date: addDays(todayISO(), 1), leftoverId: r.id, from: saved ? from : null });
    } catch (err) { $('#ml-go', el).disabled = $('#ml-plan', el).disabled = false; fail(err); }
  };
  $('#ml-go', el).onclick = () => save(false);
  $('#ml-plan', el).onclick = () => save(true);
  el.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') { e.preventDefault(); $('#ml-go', el).click(); } });
  return s;
}
// Ready-made meals: a delivery box (Factor, CookUnity...) or food from family. Nothing to cook or buy: each is a
// kitchen meal row (fridge.kind READY_KIND), planned like leftovers. Calories typed in go to the food list
// (typed, brand = the company), so Log it on the menu and next week's box find them. shot: a picture of the (first)
// meal, from Snap, which becomes its picture.
const READY_KIND = 'Ready-made meal';
const isReady = (it) => !!it && it.kind === READY_KIND;
const READY_COS = ['Factor', 'CookUnity', 'Trifecta', 'Snap Kitchen', 'Freshly', 'Home Chef', 'HelloFresh'];
function readySheet({ loc = 'fridge', date = '', from: parent = null, shot: p = null } = {}) {
  loc = loc === 'freezer' ? 'freezer' : 'fridge';
  let from = S.get('readyFrom', 'delivery');
  const nutIn = (k, l) => `<input type="number" inputmode="decimal" min="0" data-k="${k}" placeholder="${l}" aria-label="${l}">`;
  const rowHtml = () => `<div class="rdrow" data-row><div class="row" style="gap:6px;flex-wrap:nowrap"><input type="text" class="rd-n" placeholder="Meal, e.g. Chicken pesto pasta" aria-label="Meal" style="flex:1;min-width:0">
      <input type="number" class="rd-q" min="1" step="1" value="1" aria-label="How many" title="How many" style="width:58px;flex:none"><button type="button" class="btn icon ghost rd-del" aria-label="Remove this meal">${icon('x')}</button></div>
    <div class="rdnut">${nutIn('kcal', 'kcal')}${nutIn('protein_g', 'Protein g')}${nutIn('carbs_g', 'Carbs g')}${nutIn('fat_g', 'Fat g')}</div><button type="button" class="btn sm rd-lab" style="align-self:flex-start">${icon('camera')}Read the label</button></div>`;
  const s = sheet(`<h2>Add ready-made meals</h2><div class="stack">
    ${p ? `<img class="bigphoto" src="${shotUrl(p)}" alt="Your picture" style="max-height:150px;object-fit:cover">
      <label class="usualchk" style="margin:0"><input type="checkbox" id="rd-tie" checked><span id="rd-tiel">Use it as the meal’s picture</span></label>` : ''}
    <div class="f"><span>Meal <small class="muted">· how many · nutrition for one (optional)</small></span><div class="stack" id="rd-list" style="gap:10px">${rowHtml()}</div>
      <button type="button" class="btn sm" id="rd-more" style="align-self:flex-start">${icon('plus')}Another meal</button></div>
    <div class="f"><span>Where are they from?</span><div class="seg" id="rd-f"><button type="button" data-f="delivery">Meal delivery</button><button type="button" data-f="family">Family or friends</button></div></div>
    <label class="f" id="rd-cw"><span>Company</span><input type="text" id="rd-c" list="rd-cl" value="${esc(S.get('readyCo', ''))}" placeholder="e.g. Factor, CookUnity"><datalist id="rd-cl">${READY_COS.map((c) => `<option value="${c}">`).join('')}</datalist></label>
    <div class="grid2"><div class="f"><span>Where</span><div class="seg" id="rd-l">${LOCS.filter(([k]) => k !== 'pantry').map(([k, l]) => `<button type="button" data-l="${k}" class="${k === loc ? 'on' : ''}">${l}</button>`).join('')}</div></div>
      <label class="f"><span>Use by <small class="muted">(optional)</small></span><input type="date" id="rd-x"></label></div>
    <small class="muted" id="rd-hint"></small>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn" id="rd-plan">${icon('cal')}Add &amp; plan days</button><button type="button" class="btn primary" id="rd-go">Add</button></div></div>`, { from: parent, pid: 0 });
  const el = s.el;
  if (p) isOwner().then((o) => { $('#rd-tiel', el).textContent = `Use it as the meal’s picture (${o ? 'everyone sees it' : 'only your household sees it'})`; });
  const paintFrom = () => {
    $$('#rd-f [data-f]', el).forEach((b) => b.classList.toggle('on', b.dataset.f === from));
    $('#rd-cw', el).hidden = from !== 'delivery';
    $('#rd-hint', el).textContent = from === 'delivery'
      ? 'Use by: the date printed on the tray. Left empty, it counts like cooked food (about 4 days in the fridge, 3 months frozen).'
      : 'Left empty, the use-by counts like cooked food: about 4 days in the fridge, 3 months frozen.';
  };
  $('#rd-f', el).onclick = (e) => { const b = e.target.closest('[data-f]'); if (b) { from = b.dataset.f; paintFrom(); } };
  $('#rd-l', el).onclick = (e) => { const b = e.target.closest('[data-l]'); if (!b) return; loc = b.dataset.l; $$('#rd-l [data-l]', el).forEach((x) => x.classList.toggle('on', x === b)); };
  // A food picked from the list fills the name, and the numbers when they're for one meal (typed in, a label, a restaurant dish).
  const wire = (r) => {
    foodSuggest($('.rd-n', r), (f) => {
      $('.rd-n', r).value = ['typed', 'label', 'restaurant', 'online'].includes(f.source) ? f.name : shortFood(f);
      if (['typed', 'label', 'restaurant', 'online'].includes(f.source)) $$('[data-k]', r).forEach((i) => { i.value = f[i.dataset.k] ?? ''; });
    });
    $('.rd-lab', r).onclick = () => pickPhoto(false).then((file) => {
      if (!file || !s.open) return;
      readPhoto(newShot(file, { of: p || {} }), 'label', s, (x) => {
        if (!s.open) return;
        if (!x.found) return toast('Couldn’t read that label. Type the numbers in, or try a closer, straighter photo.', 5000);
        r.label = Object.fromEntries(ENTRY_KEYS.map((k) => [k, x[k] ?? null]));
        $$('[data-k]', r).forEach((i) => { i.value = x[i.dataset.k] ?? ''; });
        toast('Check the numbers against the label', 4000);
      }, () => {});
    });
    $('.rd-del', r).onclick = () => { r.label = null; if ($$('[data-row]', el).length > 1) r.remove(); else { $$('input', r).forEach((i) => { i.value = i.classList.contains('rd-q') ? 1 : ''; }); } };
  };
  const more = () => { $('#rd-list', el).insertAdjacentHTML('beforeend', rowHtml()); const r = $$('[data-row]', el).pop(); wire(r); $('.rd-n', r).focus(); };
  wire($('[data-row]', el));
  $('#rd-more', el).onclick = more;
  // Enter in a meal's name starts the next one (a box is several meals).
  el.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') { e.preventDefault(); if (e.target.classList.contains('rd-n') && e.target.value.trim()) more(); } });
  paintFrom();
  const save = async (plan) => {
    const num = (i) => (i.value === '' ? null : Number(i.value));
    const meals = $$('[data-row]', el).map((r) => ({ name: $('.rd-n', r).value.trim(), n: Math.max(1, Math.round(Number($('.rd-q', r).value) || 1)),
      nut: { ...r.label, ...Object.fromEntries($$('[data-k]', r).map((i) => [i.dataset.k, num(i)])) } })).filter((m) => m.name);
    if (!meals.length) return toast('Type the name of a meal');
    const co = from === 'delivery' ? $('#rd-c', el).value.trim() : '';
    const note = from === 'delivery' ? (co ? `From ${co}` : 'Meal delivery') : 'From family or friends';
    S.set('readyFrom', from); if (co) S.set('readyCo', co);
    $('#rd-go', el).disabled = $('#rd-plan', el).disabled = true;
    const ids = [];
    try {
      for (const m of meals) {
        if (m.nut.kcal != null) await POST('/api/foods/label', { ...m.nut, name: m.name, brand: co, serving: '1 serving', typed: true });
        const r = await POST('/api/fridge', { name: m.name, qty: `${m.n} container${m.n === 1 ? '' : 's'}`, note, location: loc, meal: true, ready: true, expires_at: $('#rd-x', el).value || undefined });
        ids.push(r.id);
      }
      let picErr = null;
      if (p) {
        if ($('#rd-tie', el).checked) await shotSmall(p).then((pic) => uploadEntryPhoto(pic, { item: meals[0].name, caption: meals[0].name })).catch((e) => { picErr = e; });
        if (!picErr) shotUsed(p);
      }
      s.close(true);
      toast(meals.length === 1 ? `Added ${meals[0].name} to the ${loc}` : `Added ${meals.length} meals to the ${loc}`, 2400, null, '#/fridge');
      if (picErr) toast(`Added, but the picture couldn’t be saved: ${picErr.message}`, 6000);
      render();
      if (plan) scheduleSheet({ ids, start: date });
    } catch (err) {
      $('#rd-go', el).disabled = $('#rd-plan', el).disabled = false;
      if (ids.length) { s.close(true); render(); toast(`Added ${ids.length} of ${meals.length}. Add the rest again.`); }
      fail(err);
    }
  };
  $('#rd-go', el).onclick = () => save(false);
  $('#rd-plan', el).onclick = () => save(true);
  setTimeout(() => $('.rd-n', el)?.focus(), 50);
  return s;
}

// Give meals waiting in My kitchen (ready-made or leftovers) a day each. Pre-filled: the soonest use-by first,
// each on the next day with no dinner planned, or the next free lunch when it won't keep until that dinner.
async function scheduleSheet({ ids = null, start = '' } = {}) {
  const today = todayISO();
  start = start && start >= today ? start : today;
  const days = [...Array(14)].map((_, i) => addDays(start, i));
  let all, plan;
  try { [all, plan] = await Promise.all([GET('/api/fridge'), GET(`/api/plan?start=${start}&end=${days[13]}`)]); } catch (e) { return fail(e); }
  const people = Math.max(1, (state.profiles || []).length);
  const free = (it) => { const c = mealLeft(it); return c ? c.free : (it.planned || []).length ? 0 : 1; };
  const meals = all.filter((it) => it.meal && (!ids || ids.includes(it.id)) && free(it) > 0)
    .sort((a, b) => (a.expires_at || '9').localeCompare(b.expires_at || '9'));
  if (!meals.length) return toast(ids ? 'Those meals are already planned' : 'Every meal in My kitchen already has a day');
  const taken = new Set(plan.map((p) => `${p.date}|${p.slot}`));
  const spot = (exp) => {
    const open = (sl) => days.find((d) => !taken.has(`${d}|${sl}`));
    let d = open('Dinner'), sl = 'Dinner';
    if (exp && d && d > exp.slice(0, 10)) { const l = open('Lunch'); if (l && l <= exp.slice(0, 10)) { d = l; sl = 'Lunch'; } }
    if (!d) return ['', 'Dinner'];
    taken.add(`${d}|${sl}`); return [d, sl];
  };
  // One line per sitting: everyone eats one each, until the row is used up (at most a week of them).
  const lines = [];
  for (const it of meals) {
    let left = free(it);
    for (let k = 0; left > 0 && k < 7; k++) { const n = Math.min(left, people); left -= n; const [d, sl] = spot(it.expires_at); lines.push({ it, n, d, sl }); }
  }
  const dayOpts = (v) => `<option value="">Not yet</option>${days.map((d) => `<option value="${d}" ${d === v ? 'selected' : ''}>${fmtDay(d)}</option>`).join('')}`;
  const s = sheet(`<h2>Plan days for your meals</h2><div class="stack">
    <p class="muted" style="margin:0">Each one is on a free dinner, or a lunch when it won't keep that long. Change any of them.</p>
    <ul class="list" id="sc-l">${lines.map((x, i) => { const e = expInfo(x.it); return `<li data-i="${i}" style="display:block">
      <div class="row" style="gap:8px"><b class="grow">${esc(x.it.name)}</b>${e.text ? `<span class="exp exp-${e.cls}">${e.text}</span>` : ''}</div>
      <div class="row" style="gap:6px;flex-wrap:nowrap;margin-top:6px"><select data-d aria-label="Day" style="flex:2;min-width:0">${dayOpts(x.d)}</select><select data-s aria-label="Meal" style="flex:1;min-width:0">${SLOTS.map((sl) => `<option ${sl === x.sl ? 'selected' : ''}>${sl}</option>`).join('')}</select>
        <input type="number" data-n min="0.5" step="0.5" max="${free(x.it)}" value="${x.n}" aria-label="How many" title="How many" style="width:58px;flex:none"></div></li>`; }).join('')}</ul>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn primary" id="sc-go">Plan them</button></div></div>`);
  $('#sc-go', s.el).onclick = async () => {
    const picks = $$('#sc-l [data-i]', s.el).map((li) => ({ ...lines[li.dataset.i], d: $('[data-d]', li).value, sl: $('[data-s]', li).value, n: Math.max(0.5, Number($('[data-n]', li).value) || 1) })).filter((x) => x.d);
    if (!picks.length) return toast('Pick a day for at least one meal');
    for (const it of meals) {
      const n = picks.filter((x) => x.it === it).reduce((t, x) => t + x.n, 0);
      if (n > free(it)) return toast(`Only ${free(it)} of ${it.name} left to plan`);
    }
    $('#sc-go', s.el).disabled = true;
    const made = [];
    try {
      for (const x of picks) made.push((await POST('/api/plan', { date: x.d, slot: x.sl, leftover_id: x.it.id, servings: x.n })).id);
      s.close(true);
      toast(`Planned ${made.length} meal${made.length === 1 ? '' : 's'}`, 6000, { label: 'Undo', run: async () => { try { for (const id of made) await DEL(`/api/plan/${id}`); render(); } catch (e) { fail(e); } } }, () => showPlan(picks[0].d));
      render();
    } catch (err) { $('#sc-go', s.el).disabled = false; if (made.length) { s.close(true); render(); } fail(err); }
  };
}

// "3 containers" -> 3 (and the words after it), so a meal can be eaten one container at a time. "2 1/2 servings" -> 2.5.
function countOf(qty) {
  const m = /^\s*(\d+\s+\d+\/\d+|\d+\/\d+|\d+(?:\.\d+)?)\s*(.*)$/.exec(qty || ''), n = m && parseNum(m[1]);
  return n >= 0 && n < 1e4 ? { n, rest: m[2] } : null;
}
function withCount(c, n) {
  let w = c.rest;
  if (n <= 1) w = w.replace(/^(\w+?)(e?s)\b/, (all, stem, suf) => (/(ch|sh|x|ss)$/.test(stem) && suf === 'es' ? stem : stem + (suf === 'es' ? 'e' : '')));
  else if (c.n <= 1 && w && !/s\b/.test(w.split(' ')[0])) w = w.replace(/^(\w+)/, '$1s');
  return `${numText(n)}${w ? ' ' + w : ''}`;
}

// Spacing-blind title match: 'cheesesteak eggrolls' finds 'Cheese Steak Egg Rolls'. Every typed word (or all of
// them run together) must appear in the title with spaces and punctuation ignored; a plain substring also counts.
const squash = (t) => String(t).toLowerCase().replace(/[^a-z0-9]/g, '');
function titleHas(title, typed) {
  const t = String(title).toLowerCase(), q = typed.trim().toLowerCase();
  if (!q || t.includes(q)) return true;
  const st = squash(t), ws = q.split(/\s+/).map((w) => squash(w.length > 3 ? w.replace(/s$/, '') : w)).filter(Boolean);
  return ws.length > 0 && (ws.every((w) => st.includes(w)) || st.includes(ws.join('')));
}

// What this person eats: their diary of the last 30 days, each food or recipe once (its newest entry), the ones they have
// often, lately and at this meal first. One tap in the Food sheet logs it again, the same amount.
async function usualFoods(pid, slot) {
  const today = todayISO(), xs = await GET(`/api/diary?profile_id=${pid}&start=${addDays(today, -29)}&end=${today}`), by = new Map();
  for (const e of xs) {
    const name = entryName(e); if (!name) continue;
    const k = e.recipe_id ? 'r' + e.recipe_id : name.trim().toLowerCase(), g = by.get(k) || { e, score: 0 };
    if (e.date > g.e.date || (e.date === g.e.date && e.id > g.e.id)) g.e = e;
    g.score += (e.slot === slot ? 2 : 1) / (1 + Math.max(0, -daysUntil(e.date)) / 7);
    by.set(k, g);
  }
  return [...by.values()].sort((a, b) => b.score - a.score).slice(0, 8).map((g) => g.e);
}
const entryName = (e) => (e.recipe_id ? e.recipe_title || e.text : e.text) || '';
// Upload the picture for a logged entry and tie it to what was logged (recipe: that recipe's own photos, only this
// household; food: the food's picture by name, also this household's own, or everyone's when the owner uploads it). tie=false or nothing to tie to: a private
// diary photo, deleted with the entry. Returns the photo id.
async function uploadEntryPhoto(file, { tie = true, recipe_id = null, item = '', caption = '' } = {}) {
  const fd = new FormData();
  fd.append('file', file, 'meal.jpg'); fd.append('caption', caption);
  if (tie && recipe_id) { fd.append('kind', 'personal'); fd.append('recipe_id', recipe_id); }
  else if (tie && item) { fd.append('kind', 'personal'); fd.append('item', item); }
  else fd.append('kind', 'meal');
  return (await api('/api/photos', { method: 'POST', body: fd, timeout: 60000 })).id;
}
// Front picture + label picture (Nutrition label, on a typed entry with a picture). Ask only what it is and when, log it at once with the front picture and no
// calories yet, and read the label in the background (bgRead): "Check it" then fills the calories in.
async function labelQuick(front, labelFile, { date, slot, from }) {
  const pid = writeFor(pidOf(from));
  if (!pid) return;
  // Names to pick from: ready-made meals in the kitchen (Factor, CookUnity...) and recipe titles. Best effort.
  const [fr, rc] = await Promise.all([GET('/api/fridge').catch(() => []), GET('/api/recipes').catch(() => [])]);
  const names = [...new Set([...fr.filter((x) => x.meal).map((x) => x.name), ...rc.map((x) => x.title)])].filter(Boolean).slice(0, 300);
  const shot = URL.createObjectURL(front), owner = await isOwner();
  const s = sheet(`<h2>What is it?</h2>
    <img class="bigphoto" src="${shot}" alt="Your picture" style="margin-bottom:8px;max-height:150px;object-fit:cover">
    <div class="stack"><label class="f"><span>Food</span><input type="text" id="lq-n" list="lq-nl" placeholder="e.g. Birch beer" autocomplete="off"><datalist id="lq-nl">${names.map((n) => `<option value="${esc(n)}">`).join('')}</datalist></label>
      <div class="grid2"><label class="f"><span>Meal</span><select id="lq-slot">${SLOTS.map((x) => `<option ${x === (slot || usualSlot(null, {})) ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
        <label class="f"><span>Date</span><input type="date" id="lq-date" value="${date}"></label></div>
      <label class="usualchk" style="margin:0"><input type="checkbox" id="lq-tie" checked><span>Use the picture as this food’s picture (${owner ? 'everyone sees it' : 'only your household sees it'})</span></label>
      <small class="muted">It goes in ${esc(whose(pid))} diary now. The label is read in the background, so keep using the app. When it’s done, tap Check it to fill in the calories.</small>
      <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn primary" id="lq-go">Log it</button></div></div>`,
  { from, onClose: () => URL.revokeObjectURL(shot) });
  const el = s.el;
  $('#lq-n', el).focus();
  $('#lq-go', el).onclick = async (ev) => {
    const name = $('#lq-n', el).value.trim();
    if (!name) { toast('Give the food a name'); $('#lq-n', el).focus(); return; }
    const btn = ev.currentTarget; btn.disabled = true;
    try {
      const pic = await scanImage(front);
      const photo_id = await uploadEntryPhoto(pic, { tie: $('#lq-tie', el).checked, item: name, caption: name });
      const day = $('#lq-date', el).value, meal = $('#lq-slot', el).value;
      const { id } = await POST('/api/diary', { profile_id: pid, date: day, slot: meal, text: name, photo_id });
      s.close(); shotUsed(s.shot);
      pendSet(id, { name });
      labelRead({ labelFile, entryId: id, date: day, name, pid });
      render();
    } catch (e) { btn.disabled = false; fail(e); }
  };
}
// Read a label photo for a logged entry in the background; Check it opens labelCheck.
function labelRead(ctx) {
  bgRead({ kind: 'label', title: `${ctx.name} label`, entryId: ctx.entryId, pid: ctx.pid, run: (p) => Label.readLabel(ctx.labelFile, p, (up) => { ctx.labelFile = up; }),
    review: (r) => labelCheck(r, ctx), onFail: (e) => fail(e) });
}
// The check sheet: what was read, fixable, with How many servings. Save puts the food on the food list and the
// numbers on the entry that was logged.
// From Snap (shot: the picture of the label itself) nothing is logged yet: Log it does that, Save food only keeps the food.
// With use (the label of something the scan found: p.of is that picture) nothing is logged either: the food goes on the food
// list and use(food, numbers for the servings, amount) gets the rest. more = { name, use, note }.
const labelShow = (p, more = {}) => (r, from) => labelCheck(r, { shot: p, from, ...more });
function labelCheck(r, { labelFile, entryId, date = '', name = '', shot: p = null, from = null, use = null, note = '', pid = pidOf(from, p && (p.of || p)) }) {
  if (pid && !writeFor(pid)) return;
  const shot = p ? shotUrl(p) : URL.createObjectURL(labelFile);
  const nf = ([k, l, u]) => `<label class="f"><span>${l}${u ? ' ' + u : ''}</span><input type="number" inputmode="decimal" step="any" min="0" data-k="${k}" value="${r[k] ?? ''}"></label>`;
  const s = sheet(`<h2>Food from a label</h2>
    <img class="bigphoto" src="${shot}" alt="The label" style="margin-bottom:8px;max-height:340px;object-fit:contain">
    <p class="muted" style="margin-top:0">${r.found >= 5 ? 'Check the numbers against the label: the reader can misread one.' : r.found ? 'Read some of it. Fill in the empty boxes from the label and check the rest: a curved or shiny label is hard to read. “Retake label” with a closer, straighter photo may get more.' : 'Couldn’t read a Nutrition Facts panel there. Type the numbers in from the label, or “Retake label” with a closer, straighter photo of just the panel.'}</p>
    <div class="stack">
      <div class="grid2"><label class="f"><span>Food</span><input type="text" id="lm-n" value="${esc(name)}"></label>
        <label class="f"><span>Brand (optional)</span><input type="text" id="lm-b"></label></div>
      <div class="grid2"><label class="f"><span>Serving size</span>${amtField(r.serving, { id: 'lm-s' })}</label>
        <label class="f"><span>Serving weight g</span><input type="number" inputmode="decimal" step="any" min="0" id="lm-g" placeholder="55" value="${r.serving_g ?? ''}"></label></div>
      <b>Per serving</b>
      <div class="grid2 g4">${LABEL_FIELDS.map(nf).join('')}</div>
      <label class="f"><span>Servings you had</span><input type="number" inputmode="decimal" step="0.25" min="0.25" id="lm-sv" value="1">${note ? `<small class="muted">In your picture: ${esc(note)}</small>` : ''}</label>
      ${p && !use ? `<div class="grid2"><label class="f"><span>Meal</span><select id="lm-slot">${SLOTS.map((x) => `<option ${x === (p.slot || timeSlot()) ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
        <label class="f"><span>Date</span><input type="date" id="lm-date" value="${p.date || todayISO()}"></label></div>` : ''}
      <small class="muted">Saved to the food list so you can find it again; ${use ? 'your meal' : 'the diary entry'} gets the numbers for the servings you had.</small>
      ${r.text ? `<details><summary class="muted">What the reader saw</summary><pre style="white-space:pre-wrap;font-size:12px">${esc(r.text)}</pre></details>` : ''}
      <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn" id="lm-again">${icon('camera')}Retake label</button>${p && !use ? `<button type="button" class="btn sm" id="lm-food">${icon('fork')}Save food</button>` : ''}<button type="button" class="btn primary" id="lm-go">${use ? 'Use these' : p ? 'Log it' : 'Save'}</button></div></div>`,
  { from, pid, shot: p && (p.of || p), onClose: () => p || URL.revokeObjectURL(shot) });
  const el = s.el, v = (id) => $('#' + id, el).value.trim();
  $('#lm-again', el).onclick = () => pickPhoto(false).then(async (f) => { if (f && p) { await shotSwap(p, f); s.leave(); readPhoto(p, 'label', from, labelShow(p, { name: v('lm-n') || name, use, note }), use && (() => {})); } else if (f) { s.close(); labelRead({ labelFile: f, entryId, date, name: v('lm-n') || name, note, pid }); } });
  const save = async (ev, log) => {
    const food = v('lm-n');
    if (!food) { toast('Give the food a name'); $('#lm-n', el).focus(); return; }
    const body = { name: food, brand: v('lm-b'), serving: amtValue($('#lm-s', el)), serving_g: v('lm-g') || null, typed: true };
    $$('[data-k]', el).forEach((i) => { body[i.dataset.k] = i.value === '' ? null : Number(i.value); });
    if (body.kcal == null) { toast('Type the calories'); return; }
    const amt = Math.max(0.25, Number(v('lm-sv')) || 1);
    const amount = amt === 1 ? '' : amountSuffix(amt, body.serving || '1 serving'), put = { text: food + amount };
    for (const k of ENTRY_KEYS) put[k] = body[k] == null ? null : Math.round(body[k] * amt * 10) / 10;
    const btn = ev.currentTarget; btn.disabled = true;
    try {
      await POST('/api/foods/label', body);
      if (use) { use(food, put, amount); return s.leave(); }
      if (p) {
        const day = $('#lm-date', el).value || todayISO();
        const e = log && await POST('/api/diary', { profile_id: pid || profileId(), date: day, slot: $('#lm-slot', el).value, ...put });
        s.close(); shotUsed(p);
        toast(e ? `${food} logged${forWho(pid)}` : `${food} is on the food list`, e ? 6000 : 3500, e ? undoBtn(async () => { await DEL(`/api/diary/${e.id}`); shotUsed(p, false); }) : null, e ? diaryPage(day, pid) : null);
        return refresh();
      }
      await PUT(`/api/diary/${entryId}`, put);
    } catch (e) { btn.disabled = false; return fail(e); }
    pendDel(entryId); s.close(); toast(`Added ${food} to ${whose(pid)} diary`, 2400, null, diaryPage(date, pid)); render();
  };
  $('#lm-go', el).onclick = (ev) => save(ev, true);
  if ($('#lm-food', el)) $('#lm-food', el).onclick = (ev) => save(ev, false);
}
// Cooking it now, not eating yet: nothing is logged or taken from the kitchen. The meal goes on today's plan
// (so Made it is waiting there) without shopping for it, and cook mode opens.
const todaysPlan = () => api(`/api/plan?start=${todayISO()}&end=${todayISO()}`, { nocache: true }).catch(() => []);
const toCook = (plan, rid) => plan.find((x) => x.recipe_id === rid && !x.made_at && !x.leftover);
const cookSlotOf = (rid) => (state.cookSlot[rid]?.day === todayISO() ? state.cookSlot[rid].slot : undefined);
async function startCooking(r, servings, mods, slot) {
  state.cookMods[r.id] = mods;
  delete state.cookTouched[r.id]; // the meal on the plan gets them
  state.recipeScale[r.id] = servings;
  state.cookSlot[r.id] = { day: todayISO(), slot };
  try {
    const p = toCook(await todaysPlan(), r.id);
    if (!p) await POST('/api/plan', { date: todayISO(), slot, recipe_id: r.id, servings, shop: false, have: true, mods });
    else await PUT(`/api/plan/${p.id}`, p.repeat_id ? { have: true, mods } : { slot, servings, have: true, mods });
  } catch (e) { fail(e); } // the recipe still opens
  state.startCook = r.id;
  if (location.hash === `#/recipe/${r.id}`) render(); else location.hash = `#/recipe/${r.id}`;
}
// With only a day (and a meal), it's the Food sheet: + > Food and a meal's Add. What the person often has comes
// first (one tap logs it), then the search, the camera, a picture from the gallery, typing it in, and Make it now.
// custom = { kcal, protein_g, carbs_g, fat_g, photo } from a picture: opens on Custom, filled in.
// photo = { file }: a picture to keep with whatever gets logged (custom.photo does the same, on Custom).
// cooking = opened by "Make it now": recipes only, with Cooking it picked.
// kitchen = a kitchen row's id: opens on how much of it is being eaten, which then comes off the kitchen.
// from = the sheet it was opened from, for Back.
// What somebody else in the household made today and said this person had (Who ate it): logged in one tap, on top of Log
// food, until it's logged, dismissed or the day is over.
function madeOffers(s) {
  const box = $('#l-offers', s.el);
  api('/api/made/offers', { nocache: true }).then((l) => {
    if (!s.open) return;
    box.innerHTML = l.map((o) => `<div class="offer" data-o="${o.id}"><div class="grow"><b>${esc(o.cook)} made ${esc(o.title)}${o.date === todayISO() ? ' today' : ''}</b><div class="sub">${esc(o.slot)} · ${numText(o.servings)} serving${o.servings <= 1 ? '' : 's'}</div></div>
      <div class="row"><button type="button" class="btn sm" data-no>Didn't have it</button><button type="button" class="btn sm primary" data-yes>${icon('check')}Log it</button></div></div>`).join('');
    box.onclick = (e) => { const b = e.target.closest('button'), o = b && l.find((x) => x.id === Number(b.closest('[data-o]').dataset.o)); if (!o) return;
      once('offer', async () => {
        try {
          if ('no' in b.dataset) { await DEL(`/api/made/offers/${o.id}`); b.closest('[data-o]').remove(); return; }
          const r = await POST(`/api/made/offers/${o.id}/log`);
          s.close(); toast(`${o.title} logged`, 6000, undoBtn(() => DEL(`/api/diary/${r.id}`)), diaryPage(o.date)); render();
        } catch (err) { fail(err); }
      }); };
  }).catch(() => {}); // offline, or nothing
}
// shot = the picture it came with (newShot), for "Something else".
// pid = whose diary: this device's own person, or somebody without the app.
async function logSheet({ date, slot, recipe, mods, custom, cooking, food: food0, photo, kitchen: kit0, from, shot: p, pid: pid0 = pidOf(from, p) }) {
  const pid = writeFor(pid0);
  if (!pid) return;
  const mine = isMe(pid), person = personOf(pid);
  // A tapped meal card (or a planned meal's slot) or one the person picks wins; otherwise usualSlot().
  let slotFixed = !!slot;
  const quick = !recipe && !custom && !cooking && !food0 && !photo && !kit0;
  const last = quick ? {} : await lastSlots(pid);
  if (quick) lastSlots(pid).then((x) => Object.assign(last, x)); // the sheet opens at once
  slot = slot || usualSlot(recipe, last);
  const pic = custom?.photo || photo?.file || null;
  const shot = pic ? URL.createObjectURL(pic) : '';
  const title = cooking ? 'What are you making?' : `Log food for ${person.name}`;
  const s = sheet(`<h2 id="l-title">${quick ? 'Food' : esc(title)}</h2>
    ${shot ? `<img class="bigphoto" src="${shot}" alt="Your picture" style="margin-bottom:8px;max-height:150px;object-fit:cover">
      <label class="usualchk" id="l-tie" style="margin:0 0 8px" hidden><input type="checkbox" id="l-tie-c" checked><span></span></label>` : ''}
    <div class="stack" id="l-when" style="margin:4px 0 10px" hidden><div class="chips filt wrap" id="l-slots" role="group" aria-label="Meal"><span class="muted chips-l">Put it under</span>${SLOTS.map((x) => `<button type="button" class="chip" data-s="${x}">${x}</button>`).join('')}</div>
      <select id="l-slot" hidden>${SLOTS.map((x) => `<option ${x === slot ? 'selected' : ''}>${x}</option>`).join('')}</select>
      <label class="f"><span>Date</span><input type="date" id="l-date" value="${date}"></label></div>
    ${quick && mine ? '<div id="l-offers" hidden></div>' : ''}<div id="l-body"></div>
    <div class="row"><span class="m-kc grow" id="l-kc"></span><button class="btn sm" id="l-other" hidden></button>${custom && pic ? `<button type="button" class="btn sm" id="l-lab" title="Take a picture of its Nutrition Facts, and the numbers fill in">${icon('camera')}Its label</button>` : ''}${elseBtn(p, from)}
      ${quick ? `<button type="button" class="btn sm qx" id="l-up">${icon('image')}Upload</button><button type="button" class="btn sm qx" id="l-type">${icon('edit')}Type it in</button>${mine && date === todayISO() ? `<button type="button" class="btn sm qx" id="l-make">${icon('chef')}Make it now</button>` : ''}` : ''}<button class="btn" data-close>Cancel</button><button class="btn primary" id="l-go" hidden>Log it</button></div>`, { from, shot: p, pid: mine ? 0 : pid, onClose: () => shot && URL.revokeObjectURL(shot) });
  elseWire(s, p);
  if ($('#l-lab', s.el)) $('#l-lab', s.el).onclick = () => pickPhoto(false).then((label) => { if (label) labelQuick(pic, label, { date: $('#l-date', s.el).value, slot: $('#l-slot', s.el).value, from: s }); });
  // One search over everything ('search'), then what was picked: 'recipe', 'food' or 'custom' (typed in).
  let step = custom ? 'custom' : recipe ? 'recipe' : food0 ? 'food' : kit0 ? 'kitchen' : 'search', chosen = recipe || null, food = food0 || null, resuggest = null, cook = !!cooking;
  let q = '', kind = 'all', group = '', filters = false, online = null, typedName = custom?.text || '', seq = 0;
  let all = null, menu = new Set(), groups = null, kitList = null, usual = null;
  // Eating from the kitchen: the row (kitId), what /api/fridge/{id}/eat said (kit), the food its nutrition comes
  // from (src: undefined = the server's guess, null = typed in), and nutri = picking that food in the search.
  let kitId = kit0 || null, kit = null, src, nutri = false, ko = 0, kn = 1, typedNut = {}, keepTyped = true;
  const body = $('#l-body', s.el), goBtn = $('#l-go', s.el), other = $('#l-other', s.el);
  // The steps before this one (the search, what was picked), kept as they were on screen for Back.
  const trail = [];
  let drawn = 0, ready = false, rest = null; // drawn: a step still loading when Back is tapped must not paint over it
  let main = null; // what the bar's button does now
  // Each step puts its own Log it in the bar (none while picking).
  const foot = (run, label = 'Log it') => {
    main = run || null;
    goBtn.hidden = !run; goBtn.onclick = run ? () => once('log', run) : null; goBtn.textContent = label;
    other.hidden = trail.length > 0 || step === 'search'; // opened on something already picked: another can be
    other.textContent = step === 'custom' ? 'Search instead' : 'Pick something else';
    s.setBack(trail.length ? goBack : null, trail.length);
    if ($('#l-offers', s.el)) $('#l-offers', s.el).hidden = step !== 'search' || nutri;
  };
  if (quick && mine) madeOffers(s);
  // The + Food sheet scrolls as a whole (the usual ones are above the list), the others keep the list in its own box.
  const scroller = () => (quick ? body.closest('.sheet-body') : $('#res', body));
  const keep = () => trail.push({ nodes: [...body.childNodes], top: scroller()?.scrollTop || 0, ready, rest, resuggest, run: main, label: goBtn.textContent, kc: $('#l-kc', s.el).innerHTML,
    onDate: $('#l-date', s.el).onchange, v: { step, chosen, food, mods, cook, q, kind, group, online, typedName, kitId, kit, src, nutri, ko, kn } });
  const goBack = () => {
    const t = trail.pop();
    drawn++; seq++;
    ({ step, chosen, food, mods, cook, q, kind, group, online, typedName, kitId, kit, src, nutri, ko, kn } = t.v);
    if (!t.ready) return draw();
    ({ ready, rest, resuggest } = t);
    body.replaceChildren(...t.nodes);
    frame();
    if (scroller()) scroller().scrollTop = t.top; foot(t.run, t.label);
    $('#l-kc', s.el).innerHTML = t.kc; $('#l-date', s.el).onchange = t.onDate;
    if (rest) rest(); // a search that was still loading
  };
  const fresh = () => { step = 'search'; chosen = food = null; mods = undefined; kitId = kit = null; src = undefined; nutri = false; draw(); };
  other.onclick = () => { keep(); fresh(); };
  const save = async (payload, name) => {
    try {
      if (pic) {
        // The picture goes with what was logged: a recipe's own photos (just this household's), or the food's
        // picture (found by name, so the kitchen, grocery list and ingredients show it too; every household sees
        // the owner's). Unticked, or nothing to tie to: a private diary photo, deleted with the entry.
        payload.photo_id = await uploadEntryPhoto(pic, { tie: $('#l-tie-c', s.el)?.checked !== false, recipe_id: payload.recipe_id,
          item: step === 'kitchen' && kit ? kit.item.name : food ? shortFood(food) : payload.text, caption: payload.text || '' });
      }
      const r = await POST('/api/diary', { profile_id: pid, date: $('#l-date', s.el).value, slot: $('#l-slot', s.el).value, ...payload });
      s.close(); shotUsed(s.shot);
      const k = r.kitchen; // eaten from the kitchen: Undo deletes the entry, which puts it back
      if (k) toast(`Logged${forWho(pid)}. ${k.gone ? `That was the last of the ${k.name}` : `${k.left} left in your kitchen`}`, 6000, { label: 'Undo', run: async () => {
        try { await DEL(`/api/diary/${r.id}`); shotUsed(s.shot, false); toast('Undone: back in your kitchen'); refresh(); } catch (e) { fail(e); }
      } }, diaryPage($('#l-date', s.el).value, pid));
      else toast(`${name || payload.text || (chosen && chosen.title) || 'Food'} logged${forWho(pid)}`, 6000, undoBtn(async () => { await DEL(`/api/diary/${r.id}`); shotUsed(s.shot, false); }), diaryPage($('#l-date', s.el).value, pid));
      refresh();
    } catch (e) { fail(e); }
  };
  // A usual one again: the same amount, numbers and changes as last time, but not its note, its picture or the kitchen
  // row it came from. No changes is sent as none, so the server doesn't put the usual ones in.
  const again = (e) => once('log', async () => {
    const recipe_id = e.recipe_title ? e.recipe_id : null;
    if (!slotFixed) $('#l-slot', s.el).value = recipe_id ? usualSlot({ id: recipe_id }, last) : e.slot === 'Drinks' ? 'Drinks' : timeSlot();
    await save({ recipe_id, text: e.text || (recipe_id ? '' : entryName(e)), servings: e.servings ?? 1, mods: parseJSON(e.mods, null) || '', ...Object.fromEntries(ENTRY_KEYS.map((k) => [k, e[k] ?? null])) }, entryName(e));
  });
  // An online food is added to our food list when it's logged, so next time the normal search finds it.
  const saveFood = async (payload, f = food) => {
    if (f && (f.source === 'fdc' || f.source === 'off')) {
      const { name, brand, serving_label: serving, serving_g } = f;
      const nut = Object.fromEntries(NUTR_ROWS.map(([k]) => [k, f[k]]));
      try { await POST('/api/foods/label', { ...nut, name, brand, serving, serving_g, online: true, origin: f.source }); } catch (e) { return fail(e); }
    }
    await save(payload);
  };
  const syncSlots = () => $$('#l-slots .chip', s.el).forEach((b) => { const on = b.dataset.s === $('#l-slot', s.el).value; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
  // What is around the step: when it was eaten, and what happens to the picture.
  const frame = () => {
    $('#l-when', s.el).hidden = step === 'search';
    if (quick) {
      const top = step === 'search' && !nutri;
      $('#l-title', s.el).textContent = top ? 'Food' : title;
      $$('.qx', s.el).forEach((b) => { b.hidden = !top; });
    }
    syncSlots();
    const tl = $('#l-tie', s.el); if (!tl) return;
    tl.hidden = step === 'search';
    const say = (t) => { $('span', tl).textContent = t; };
    if (step === 'recipe') say('Keep this picture with the recipe’s photos (only your household sees it)');
    else isOwner().then((mine) => { if (step !== 'recipe') say(`Use it as this food’s picture (${mine ? 'everyone sees it' : 'only your household sees it'})`); });
  };
  const draw = async () => {
    const my = ++drawn, stale = () => my !== drawn;
    ready = false; rest = null;
    frame(); foot(null);
    resuggest = null;
    $('#l-date', s.el).onchange = null;
    $('#l-kc', s.el).innerHTML = '';
    if (step === 'recipe') {
        const r = chosen; let sv = 1, total = null;
        const kcal = r.kcal_per_serving ?? r.est_kcal; // estimated from the ingredients when none is typed in
        // Changes: what this person usually does to the recipe, or what cook mode was told
        if (mods === undefined) { const m = await getUsual(r.id, pid); if (stale()) return; mods = m; }
        if (!r.ingredients) { try { Object.assign(r, await GET(`/api/recipes/${r.id}`)); } catch { /* offline: no editor */ } }
        const per = (person.stats || {}).per_meal;
        // Already made (the usual) logs what was eaten; Cooking it (today only) counts the batch being made.
        const planned = mine && toCook(await todaysPlan(), r.id);
        if (stale()) return;
        let batch = Number(planned?.servings || state.recipeScale[r.id] || r.servings) || 1;
        const isToday = () => mine && $('#l-date', s.el).value === todayISO(); // Cooking it is for whoever cooks
        const cooks = () => cook && isToday();
        const count = () => (cooks() ? batch : sv);
        body.innerHTML = `<div class="stack"><h3 style="margin:0">${esc(r.title)}</h3>
          <div class="seg" id="l-how"><button type="button" data-h="eat">Already made</button><button type="button" data-h="cook">Cooking it</button></div>
          <p class="muted" id="l-cooknote" style="margin:0">Goes on today’s plan<span id="l-opens"> and opens the steps</span>. When it’s ready, tap <b>Log it</b> to add it to your diary.</p>
          <div class="banner" id="l-sugg" style="margin:0" hidden></div>
          <div class="modserv"><div class="grow"><b id="l-svl"></b><div class="sub muted" id="l-what"></div></div><div class="stepper"><button id="m" aria-label="Less">−</button>${stepInp('sv', 'Servings eaten')}<button id="p" aria-label="More">+</button></div></div>
          ${r.ingredients && r.ingredients.length ? `<details class="mods" id="l-mods" ${modsEmpty(mods) ? '' : 'open'}><summary><span class="grow"><b>Change ingredients</b><span class="sub" id="l-msum">${esc(modsSummary(mods))}</span></span>${icon('down')}</summary><div id="l-mbox"></div>${usualBox(r, pid)}</details>` : ''}</div>`;
        // Only this banner depends on the Meal picker, so switching meals keeps the servings and changes.
        resuggest = () => {
          const bslot = $('#l-slot', s.el).value; // Drinks has no budget, so no suggestion there
          const budget = per ? per[bslot] : null;
          const sugg = budget && kcal ? Math.max(0.25, Math.floor((budget / kcal) * 4) / 4) : null;
          const el = $('#l-sugg', body);
          el.hidden = !sugg || cooks();
          el.innerHTML = sugg ? `<span>Suggested portion: <b>${fmtNum(sugg)} serving${sugg <= 1 ? '' : 's'}</b> (~${round(sugg * kcal)} kcal of a ${budget} kcal ${esc(bslot.toLowerCase())} budget)</span>` : '';
        };
        const upd = () => {
          $('#l-what', body).textContent = servingNote(count(), r.serving_size, r.servings);
          const t = r.kcal_per_serving == null ? '~' : '';
          $('#l-kc', s.el).innerHTML = cooks() ? '' : total && total.kcal != null ? `<b>${t}${round(total.kcal)} kcal</b> with your changes`
            : kcal ? `<b>${t}${round(sv * kcal)} kcal</b>` : 'No calories set for this recipe yet';
        };
        const ed = $('#l-mbox', body) ? modsEditor($('#l-mbox', body), r, mods, { pid, getServings: () => sv, kcalEl: document.createElement('span'), // the footer shows the total
          onChange: (m, t) => { total = modsEmpty(m) ? null : t; $('#l-msum', body).textContent = modsSummary(m); upd(); } }) : null;
        const set = (v) => { if (cooks()) batch = v; else sv = v; upd(); ed?.refresh(); };
        const show = typedStep($('#sv', body), count, set);
        // Eating steps by quarters; a batch by whole servings.
        $('#m', body).onclick = () => { set(cooks() ? (batch > 1 ? Math.max(1, Math.ceil(batch) - 1) : 0.5) : Math.max(0.25, sv - 0.25)); show(); };
        $('#p', body).onclick = () => { set(cooks() ? (batch < 1 ? 1 : Math.floor(batch) + 1) : sv + 0.25); show(); };
        foot(async () => {
          const m = ed ? ed.mods : modsOf(mods);
          if (ed && $('.m-usual', body).checked) await saveUsual(r.id, m, pid);
          if (!cooks()) return save({ recipe_id: r.id, servings: sv, mods: m });
          const meal = $('#l-slot', s.el).value;
          s.close(); startCooking(r, batch, m, meal);
        });
        const paint = () => {
          $('#l-how', body).hidden = !isToday();
          $$('#l-how button', body).forEach((b) => b.classList.toggle('on', (b.dataset.h === 'cook') === cook));
          $('#l-cooknote', body).hidden = !cooks();
          $('#l-opens', body).hidden = !r.steps?.length;
          $('#l-svl', body).textContent = cooks() ? 'Servings making' : 'Servings eaten';
          $('#sv', body).setAttribute('aria-label', $('#l-svl', body).textContent);
          $('#l-go', s.el).textContent = cooks() ? 'Start cooking' : 'Log it';
          resuggest(); upd(); show();
        };
        $('#l-how', body).onclick = (e) => { const b = e.target.closest('[data-h]'); if (b) { cook = b.dataset.h === 'cook'; paint(); } };
        $('#l-date', s.el).onchange = paint;
        paint();
    } else if (step === 'food') {
      foodPortion(body, food, saveFood, foot);
    } else if (step === 'kitchen') {
      await kitchenStep(stale);
    } else if (step === 'custom') {
      body.innerHTML = `<div class="stack"><label class="f"><span>What did you eat?</span><input type="text" id="c-t" placeholder="e.g. Greek yogurt with berries" value="${esc(typedName)}"></label>
        <div class="grid2"><label class="f"><span>Calories</span><input type="number" inputmode="decimal" id="c-k"></label><label class="f"><span>Protein (g)</span><input type="number" inputmode="decimal" id="c-p"></label>
        <label class="f"><span>Carbs (g)</span><input type="number" inputmode="decimal" id="c-c"></label><label class="f"><span>Fat (g)</span><input type="number" inputmode="decimal" id="c-f"></label>
        <label class="f"><span>Sugar (g)</span><input type="number" inputmode="decimal" id="c-s"></label><label class="f"><span>Added sugar (g)</span><input type="number" inputmode="decimal" id="c-a"></label></div>
        <label class="f"><span>Note</span><input type="text" id="c-n"></label>
        <label class="usualchk" style="margin:0"><input type="checkbox" id="c-keep" checked><span>Save to the food list, so it can be searched next time (only your household sees it)</span></label></div>`;
      // Filled from the screenshot; corrections are kept if the person searches and comes back.
      for (const [id, k] of [['#c-k', 'kcal'], ['#c-p', 'protein_g'], ['#c-c', 'carbs_g'], ['#c-f', 'fat_g'], ['#c-s', 'sugar_g'], ['#c-a', 'added_sugar_g']]) if (custom?.[k] != null) { $(id, body).value = custom[k]; $(id, body).oninput = (e) => { custom[k] = e.target.value; }; }
      if (custom?.kcal != null || custom?.found >= 2) body.insertAdjacentHTML('afterbegin', '<p class="muted" style="margin-top:0">Read from your screenshot: check the numbers. A label’s are for one serving.</p>');
      const num = (id) => { const v = $(id, body).value; return v === '' ? null : Number(v); };
      foot(async () => {
        const t = $('#c-t', body).value.trim(); if (!t) return toast('Type what you ate');
        const nut = { kcal: num('#c-k'), protein_g: num('#c-p'), carbs_g: num('#c-c'), fat_g: num('#c-f'), sugar_g: num('#c-s'), added_sugar_g: num('#c-a') };
        // Kept as one serving of what was eaten. The same name again updates its numbers. No calories, nothing to keep.
        if ($('#c-keep', body).checked && nut.kcal != null) {
          try { await POST('/api/foods/label', { ...nut, name: t, serving: '1 serving', typed: true }); } catch (e) { return fail(e); }
        }
        save({ text: t, ...nut, note: $('#c-n', body).value });
      });
      autofocus($('#c-t', body));
    } else await search();
    if (!stale()) ready = true;
  };
  // Eating something from the kitchen: how much (in the kitchen's unit, another that converts, or the food's own
  // portions), its nutrition (the food list's entry for it, or typed in), and that amount comes off the kitchen.
  const kitchenStep = async (stale) => {
    if (!kit) {
      body.innerHTML = '<p class="muted"><span class="spinner"></span> Looking in your kitchen...</p>';
      let got;
      try { got = await api(`/api/fridge/${kitId}/eat`, { nocache: true }); } catch (e) { if (stale()) return; fail(e); if (trail.length) goBack(); else fresh(); return; }
      if (stale()) return;
      kit = got; ko = 0; kn = 1;
    }
    if (src === undefined) src = kit.food || null;
    const it = kit.item, f = src, per100 = f ? parseJSON(f.per100, null) : null;
    const opts = kit.options.map((o) => ({ ...o }));
    const seen = new Set(opts.map((o) => o.text));
    if (f) { // the food's own measures ('1 piece', '1 cup'), counted against what's there when its weight is known
      const ports = per100 ? parseJSON(f.portions, []) : [];
      // '3 oz' when the kitchen already offers oz: the same thing twice
      const plain = (l) => (l.match(/^[\d.\/\s½¼¾]+\s*(fl oz|oz|g|lb|kg|cups?|tbsp|tsp|ml)\b\s*(\(.*\))?$/) || [])[1];
      for (const p of ports) if (p.label !== '100 g' && !seen.has(p.label) && !seen.has((plain(p.label) || '').replace(/^cups$/, 'cup'))) { seen.add(p.label); opts.push({ text: p.label, g: p.g, have: kit.have_g ? kit.have_g / p.g : null, portion: true }); }
      if (!ports.length) { const t = f.serving || '1 serving'; if (!seen.has(t)) opts.push({ text: t, g: f.serving_g || null, have: kit.have_g && f.serving_g ? kit.have_g / f.serving_g : null, portion: true, serving: true }); }
    }
    if (!opts.length) opts.push({ text: '1 serving', g: null, have: null, portion: true, serving: true });
    if (ko >= opts.length) { ko = 0; kn = 1; }
    const counted = kit.options.some((o) => o.unit); // the kitchen row has an amount
    const r3 = (v) => Math.round(v * 1000) / 1000;
    const stepOf = (o) => ({ g: 10, ml: 10, lb: 0.05, kg: 0.05 })[o.text] ?? (o.unit && !['oz', 'cup', 'tbsp', 'tsp', 'fl oz'].includes(o.text) ? 1 : 0.25);
    const amountText = (o) => (o.portion ? amountSuffix(kn, o.text) : ` (${numText(kn)} ${o.text})`);
    const nut = () => {
      const o = opts[ko];
      if (!f) return null;
      const out = {};
      for (const [k] of NUTR_ROWS) {
        out[k] = per100 && o.g ? (per100[k] == null ? null : per100[k] * o.g * kn / 100)
          : f[k] == null ? null
            : o.serving ? f[k] * kn
              : f.serving_g && o.g ? f[k] * o.g * kn / f.serving_g : null;
      }
      return out.kcal == null ? null : out;
    };
    const canTake = (o) => !!(o.unit || (o.g && kit.have_g != null));
    const name = it.name.charAt(0).toUpperCase() + it.name.slice(1);
    body.innerHTML = `<div class="stack"><div><h3 style="margin:0">${esc(name)}</h3>${f && surelyFood(it.name, f) ? descLine(f.description) : ''}
        <div class="sub muted">In your kitchen: ${it.qty ? `<b>${esc(it.qty)}</b>` : 'no amount set'}</div></div>
      <div class="modserv"><div class="grow"><b>How much you’re eating</b><div class="sub muted" id="k-of"></div></div><div class="stepper"><button id="m" aria-label="Less">−</button>${stepInp('sv', 'How much you’re eating')}<button id="p" aria-label="More">+</button></div></div>
      ${opts.length > 1 ? `<label class="f"><span>Measured in</span><select id="k-u">${opts.map((o, i) => `<option value="${i}" ${i === ko ? 'selected' : ''}>${esc(o.text)}${o.portion && o.g && !/\(\d/.test(o.text) ? ` (${Math.round(o.g)} g)` : ''}</option>`).join('')}</select></label>` : ''}
      <div class="chips filt wrap" id="k-part" hidden><span class="muted chips-l">Or</span><button type="button" class="chip" data-f="0.25">¼ of it</button><button type="button" class="chip" data-f="0.5">½ of it</button><button type="button" class="chip" data-f="1">All of it</button></div>
      <div id="k-nut"></div>
      <div class="row" style="gap:8px;align-items:center"><span class="sub muted grow" id="k-src"></span><button type="button" class="btn sm" id="k-find">${f ? 'Change' : 'Find its nutrition'}</button></div>
      <label class="usualchk" style="margin:0"><input type="checkbox" id="k-take" ${counted ? 'checked' : ''}><span id="k-takel"></span></label></div>`;
    const kc = $('#l-kc', s.el);
    const upd = () => {
      const o = opts[ko], n = nut();
      $('#k-of', body).textContent = `${o.portion ? '× ' : ''}${o.text}${o.have != null ? ` · ${numText(r3(o.have))} in the kitchen` : ''}`;
      $('#k-part', body).hidden = !(o.have > 0);
      $('#k-src', body).innerHTML = f ? `Nutrition: <b>${esc(f.name)}</b>${['off', 'online'].includes(foodOrigin(f)) ? foodCredit(f) : ''}` : 'No nutrition found for it yet';
      if (n) {
        $('#k-nut', body).innerHTML = `<details class="mods"><summary><span class="grow"><b>Nutrition</b></span>${icon('down')}</summary><table class="nutri">${NUTR_ROWS.filter(([k]) => n[k] != null).map(([k, l, u]) =>
          `<tr class="${k === 'kcal' ? 'kc' : ''}"><td>${l}</td><td><b>${k === 'kcal' ? round(n[k]) : Math.round(n[k] * 10) / 10}</b> ${u || 'kcal'}</td></tr>`).join('')}</table></details>`;
        kc.innerHTML = `<b>${round(n.kcal)} kcal</b>`;
      } else {
        if (!$('#k-k', body)) {
          const fld = (id, k, l) => `<label class="f"><span>${l}</span><input type="number" inputmode="decimal" id="${id}" data-k="${k}" value="${esc(typedNut[k] ?? '')}"></label>`;
          $('#k-nut', body).innerHTML = `<p class="muted" style="margin:0 0 6px" id="k-why"></p>
            <div class="grid2">${fld('k-k', 'kcal', 'Calories')}${fld('k-pr', 'protein_g', 'Protein (g)')}${fld('k-c', 'carbs_g', 'Carbs (g)')}${fld('k-ft', 'fat_g', 'Fat (g)')}</div>
            <label class="usualchk" style="margin:6px 0 0"><input type="checkbox" id="k-keep" ${keepTyped ? 'checked' : ''}><span>Save to the food list, so it’s worked out for you next time (only your household sees it)</span></label>`;
          $$('[data-k]', $('#k-nut', body)).forEach((i) => i.oninput = () => { typedNut[i.dataset.k] = i.value; upd(); });
          $('#k-keep', body).onchange = (e) => { keepTyped = e.target.checked; };
        }
        kc.innerHTML = typedNut.kcal ? `<b>${round(+typedNut.kcal)} kcal</b>` : '';
        $('#k-why', body).textContent = f ? `“${o.text}” doesn’t say how much it weighs, so pick another measure to count it, or type the numbers.`
          : 'Type the numbers for what you’re eating (from the label), or find its nutrition.';
      }
      const take = $('#k-take', body), tl = $('#k-takel', body);
      if (!counted) tl.textContent = 'That was the last of it: take it out of my kitchen';
      else if (!canTake(o)) {
        take.checked = false; take.disabled = true;
        tl.textContent = `Switch to ${kit.options.filter((x) => x.unit).map((x) => x.text).slice(0, 3).join(' or ')} to take it off the ${it.qty} in your kitchen`;
      } else {
        if (take.disabled) { take.disabled = false; take.checked = true; }
        tl.textContent = o.have != null && kn >= o.have - 1e-9 ? `Take it out of my kitchen (that’s all ${it.qty})` : `Take it off the ${it.qty} in my kitchen`;
      }
    };
    const show = typedStep($('#sv', body), () => kn, (v) => { kn = v; upd(); });
    const o0 = () => opts[ko];
    $('#m', body).onclick = () => { kn = Math.max(stepOf(o0()), r3(kn - stepOf(o0()))); show(); upd(); };
    $('#p', body).onclick = () => { kn = r3(kn + stepOf(o0())); show(); upd(); };
    if ($('#k-u', body)) $('#k-u', body).onchange = (e) => {
      const was = o0(), next = opts[Number(e.target.value)];
      // the same amount in the new measure when both weigh something, else 1 of it
      kn = was.g && next.g ? Math.max(0.01, Math.round(kn * was.g / next.g * 100) / 100) : 1;
      ko = Number(e.target.value); show(); upd();
    };
    $('#k-part', body).onclick = (e) => { const b = e.target.closest('[data-f]'); if (!b) return; kn = Math.max(0.01, Math.round(o0().have * Number(b.dataset.f) * 100) / 100); show(); upd(); };
    $('#k-find', body).onclick = () => { keep(); nutri = true; q = it.name; step = 'search'; online = null; draw(); };
    upd();
    foot(async () => {
      const o = o0(), n = nut();
      const r1 = (x) => (x == null || x === '' ? null : Math.round(Number(x) * 10) / 10);
      const vals = n ? Object.fromEntries(ENTRY_KEYS.map((k) => [k, r1(n[k])]))
        : { kcal: r1(typedNut.kcal), protein_g: r1(typedNut.protein_g), carbs_g: r1(typedNut.carbs_g), fat_g: r1(typedNut.fat_g) };
      const amt = amountText(o).replace(/^ \(|\)$/g, '');
      if (!n && vals.kcal != null && keepTyped) { // kept as one serving = what was eaten, weighed when the measure weighs something
        try { await POST('/api/foods/label', { name, serving: amt, serving_g: o.g ? r3(o.g * kn) : null, typed: true, ...vals }); } catch (e) { return fail(e); }
      }
      const fridge = !$('#k-take', body).checked ? null : !counted ? { id: it.id, gone: true }
        : { id: it.id, qty: o.unit ? `${r3(kn)} ${o.text}` : `${r3(kn * o.g)} g` };
      await saveFood({ text: name + amountText(o), ...vals, ...(fridge ? { fridge } : {}) }, f);
    });
  };
  const search = async () => {
    seq++;
    const when = quick && !nutri ? [slotFixed && slot, date !== todayISO() && fmtDay(date)].filter(Boolean).join(', ') : '';
    body.innerHTML = `${when ? `<p class="muted lwhen">For ${esc(slotFixed ? when.charAt(0).toLowerCase() + when.slice(1) : when)}</p>` : ''}<div class="row" style="gap:8px;flex-wrap:nowrap">${searchBox('q', cooking ? 'Search recipes' : 'Search or type', q, quick && !nutri)}</div>
      ${cooking ? '' : `<div style="margin-top:8px">${filterButton('l-filt')}</div>`}
      <div class="stack" id="l-filters" style="margin-top:8px" ${filters ? '' : 'hidden'}>
        <div class="chips filt" id="l-kind"><span class="muted chips-l">Show</span>${[['all', 'Everything'], ['recipes', 'Recipes'], ['foods', 'Foods']].map(([k, l]) => `<button type="button" class="chip" data-k="${k}">${l}</button>`).join('')}</div>
        <select id="fg" aria-label="Browse restaurant meals and snacks" hidden></select></div>
      <div class="qrows" id="l-usual" hidden></div>
      <ul class="list picklist" id="res" style="max-height:${quick ? 'none' : '56vh'}"></ul>`;
    autofocus($('#q', body));
    let foods = [], pending = false, loading = false, t;
    const mine = $('#l-usual', body);
    let late = false; // the lists came while another step was on screen
    // The lists behind it, once each; the box is there to type in meanwhile.
    const lists = async () => {
      if (all && (cooking || kitList) && (!quick || usual)) return;
      const [rs, plan, kits, diary] = await Promise.all([all || GET('/api/recipes').catch(() => []),
        cooking && !all ? todaysPlan() : [], // cooking: what's on today's plan and not made yet comes first
        cooking ? null : kitList || api('/api/fridge', { nocache: true }).then((xs) => xs.filter((x) => !x.meal)).catch(() => []), // what's in the kitchen can be logged too, and comes off it
        quick ? usual || usualFoods(pid, slot).catch(() => []) : null]);
      if (!all) { if (cooking) menu = new Set(plan.filter((x) => !x.made_at && !x.leftover).map((x) => x.recipe_id)); all = [...rs].sort((a, b) => menu.has(b.id) - menu.has(a.id)); }
      kitList = kits; usual = diary;
    };
    const view = () => (cooking ? 'recipes' : nutri || group ? 'foods' : kind);
    const row = (attr, title, sub) => `<li ${attr} style="cursor:pointer"><div class="grow"><b>${title}</b><div class="sub">${sub}</div></div>${GO}</li>`;
    const head = (x) => `<li class="muted"><b>${x}</b></li>`;
    const marks = () => {
      if (cooking) return;
      $$('#l-kind .chip', body).forEach((b) => { const on = b.dataset.k === view(); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
      filterBadge($('#l-filt', body), view() !== 'all' ? 1 : 0);
      $('#l-filt', body).setAttribute('aria-expanded', filters);
    };
    const paint = () => {
      const typed = q.trim(), v = view(), res = $('#res', body), often = $('#l-usual', body);
      const top = quick && !nutri && !typed && v === 'all';
      often.hidden = !top || !(usual && usual.length); res.hidden = !often.hidden && usual.length > 3;
      if (!all) { res.innerHTML = '<li class="muted"><span class="spinner"></span></li>'; return; }
      if (!often.hidden) {
        often.innerHTML = usual.map((e, i) => { const r = e.recipe_title && all.find((x) => x.id === e.recipe_id), sv = Number(e.servings) || 1;
          return qrow(`data-u="${i}"`, r ? recipePic(r) : e.recipe_title ? recipePic({ title: e.recipe_title }) : itemPic(entryFood(e)), entryName(e),
            [sv !== 1 && `${fmtNum(sv)} serving${sv <= 1 ? '' : 's'}`, e.kcal != null && `${round(e.kcal)} kcal`, !modsEmpty(e.mods) && esc(modsSummary(e.mods))].filter(Boolean).join(' · ')); }).join('');
        hydratePhotos(often);
        if (res.hidden) return;
      }
      const hits = v === 'foods' ? [] : all.filter((r) => titleHas(r.title, typed));
      // Searching everything: a few recipes, so the foods below aren't buried
      const few = hits.slice(0, v === 'all' && typed ? 6 : 40);
      const recipes = few.map((r) => `<li data-r="${r.id}" style="cursor:pointer"><div class="grow">${esc(r.title)}<div class="sub">${menu.has(r.id) ? 'On today’s plan · ' : ''}Recipe · ${esc(r.category)}${r.kcal_per_serving ? ' · ' + round(r.kcal_per_serving) + ' kcal/serving' : ''}</div>${descLine(r.description, 'one')}</div>${GO}</li>`).join('')
        + (v === 'all' && hits.length > few.length && typed ? row('data-show="recipes"', `All ${hits.length} recipes`, 'With this in the name') : '');
      const foodRows = foods.map((f) => foodRow(f, `data-f="${f.id}"`)).join('')
        + (v === 'all' && foods.length >= 15 ? row('data-show="foods"', 'More foods', 'Show the longer list') : '');
      let web = '';
      if (v !== 'recipes' && typed.length >= 2) {
        if (loading) web = '<li class="muted"><span class="spinner"></span> Searching online...</li>';
        else if (online?.q === typed) web = head('Found online') + (online.list.map((f, i) => foodRow(f, `data-o="${i}"`)).join('') || '<li class="muted">Nothing found online.</li>') + (online.list.length ? `<li class="muted"><div class="sub">${FOOD_CREDIT[online.list.some((f) => f.source === 'off') ? 'off' : 'fdc']}</div></li>` : '');
        else web = row('data-online', `Search online for “${esc(typed)}”`, 'Brand-name foods. Try the brand and the food.');
      }
      const own = cooking ? '' : row('data-own', typed ? `Add “${esc(typed)}” yourself` : 'Type it in yourself', 'Enter the calories by hand');
      const fresh = row('data-new', typed ? `Make “${esc(typed)}” a new recipe` : 'New recipe', 'Opens the recipe editor');
      const kits = nutri || cooking || v === 'recipes' || !typed ? [] : (kitList || []).filter((x) => titleHas(x.name, typed)).slice(0, 6);
      const kitRows = kits.map((x) => `<li data-k="${x.id}" style="cursor:pointer"><div class="grow">${esc(x.name)}<div class="sub">In your kitchen${x.qty ? ' · ' + esc(x.qty) : ''}</div></div>${GO}</li>`).join('');
      const none = !kitRows && !recipes && !foodRows && !pending ? `<li class="muted">No match${typed ? '. Try fewer words.' : ''}</li>` : '';
      const parts = [['In your kitchen', kitRows], ['Recipes', recipes], ['Foods', foodRows]].filter(([, h]) => h);
      const found = none + parts.map(([t, h]) => (parts.length > 1 ? head(t) : '') + h).join('') + web;
      if (nutri) { // picking the food a kitchen item's nutrition comes from
        $('#res', body).innerHTML = head(`Nutrition for ${esc(kit.item.name)}`) + found + row('data-typed', 'Type the numbers yourself', 'From the label');
        return;
      }
      if (top) { res.innerHTML = recipes || '<li class="muted">Type what you had. It shows here next time.</li>'; return; } // typing it in and the rest are in the buttons below
      // With nothing typed the two "add" rows are on top: below every recipe they'd never be seen
      $('#res', body).innerHTML = typed || group ? found + own + fresh : own + fresh + found;
    };
    const load = () => {
      const my = ++seq, typed = q.trim(), v = view();
      clearTimeout(t);
      foods = []; loading = false;
      pending = !(v === 'recipes' || (v === 'all' && typed.length < 2));
      marks(); paint();
      if (!pending) return;
      t = setTimeout(async () => {
        // nocache: one offline copy per search would fill localStorage
        const fs = await api('/api/foods?q=' + encodeURIComponent(typed) + (group ? '&limit=500&group=' + encodeURIComponent(group) : `&limit=${v === 'foods' ? 60 : 15}`), { nocache: true }).catch(() => []);
        if (my !== seq || step !== 'search') return;
        if (group && !typed) fs.sort((a, b) => a.name.localeCompare(b.name));
        foods = fs; pending = false; paint();
      }, 200);
    };
    const searchOnline = async () => {
      const my = seq, typed = q.trim();
      loading = true; paint();
      let list;
      try { list = await api('/api/foods/online?q=' + encodeURIComponent(typed), { nocache: true, timeout: 40000 }); }
      catch (e) { if (my === seq && step === 'search') { loading = false; paint(); } return fail(e); }
      if (my !== seq || step !== 'search') return;
      online = { q: typed, list }; loading = false; paint();
    };
    rest = () => { if (pending || loading || late || !all) { late = false; start(); } };
    const pick = (next, set) => {
      keep(); set();
      seq++; step = next;
      if (!slotFixed) $('#l-slot', s.el).value = usualSlot(chosen, last);
      draw();
    };
    $('#l-usual', body).onclick = (e) => { const b = e.target.closest('[data-u]'); if (b) again(usual[Number(b.dataset.u)]); };
    if (quick && !nutri) {
      // The sheet stays under the camera until there is a picture: a cancelled camera never answers.
      const shoot = (camera, run) => () => pickPhoto(camera).then((file) => { if (file) run(file); });
      const opts = { date, slot: slotFixed ? slot : undefined, pid: s.pid };
      $('[data-cam]', body).onclick = shoot(true, (file) => foodPhoto(newShot(file, { ...opts, diary: true }), s));
      $('#l-up', s.el).onclick = shoot('gallery', (file) => { const p = newShot(file, { ...opts, diary: true }); readPhoto(p, 'shot', s, uploadShow(p)); });
      $('#l-type', s.el).onclick = () => pick('custom', () => { typedName = capFirst(q.trim()); });
      if ($('#l-make', s.el)) $('#l-make', s.el).onclick = () => logSheet({ ...opts, cooking: true, from: s });
    }
    $('#q', body).oninput = (e) => { q = e.target.value; load(); };
    $('#res', body).onclick = (e) => {
      const li = e.target.closest('li'); if (!li) return;
      const d = li.dataset;
      const toKitchen = (f) => { ({ q, kind, group, online, ko, kn } = trail.pop().v); src = f; nutri = false; seq++; step = 'kitchen'; draw(); }; // back to the kitchen step, with this food
      if (nutri && (d.f || d.o || 'typed' in d)) return toKitchen(d.f ? foods.find((f) => f.id === Number(d.f)) : d.o ? online.list[Number(d.o)] : null);
      if (d.k) pick('kitchen', () => { kitId = Number(d.k); kit = null; src = undefined; });
      else if (d.r) pick('recipe', () => { chosen = all.find((r) => r.id === Number(d.r)); });
      else if (d.f) pick('food', () => { food = foods.find((f) => f.id === Number(d.f)); });
      else if (d.o) pick('food', () => { food = online.list[Number(d.o)]; });
      else if ('online' in d) searchOnline();
      else if (d.show) { kind = d.show; load(); }
      else if ('own' in d) pick('custom', () => { typedName = capFirst(q.trim()); });
      else if ('new' in d) { s.close(); newRecipe({ title: q.trim() }); }
    };
    if (!cooking) {
      $('#l-filt', body).onclick = () => { filters = !filters; $('#l-filters', body).hidden = !filters; marks(); };
      $('#l-kind', body).onclick = (e) => { const b = e.target.closest('[data-k]'); if (!b) return; kind = b.dataset.k; group = ''; $('#fg', body).value = ''; load(); };
      // Restaurant meals and snacks can also be browsed by group
      const fill = () => {
        const sel = $('#fg', body), kinds = {};
        if (!sel || !groups?.length) return;
        for (const g of groups) { const [type, sub] = g.name.split(' · '); (kinds[type] = kinds[type] || []).push([g.name, sub || type, g.n]); }
        sel.innerHTML = '<option value="">Browse restaurant meals and snacks...</option>' + Object.entries(kinds).map(([type, xs]) =>
          `<optgroup label="${esc(type === 'Restaurant' ? 'Restaurant meals' : type === 'Snack' ? 'Snacks' : type)}">${xs.map(([v, l, n]) => `<option value="${esc(v)}" ${v === group ? 'selected' : ''}>${esc(l)} (${n})</option>`).join('')}</optgroup>`).join('');
        sel.hidden = false;
        sel.onchange = () => { group = sel.value; load(); };
      };
      if (groups) fill();
      else GET('/api/foods/groups').then((gs) => { groups = gs; fill(); }).catch(() => {}); // an older server has no groups
    }
    const start = () => { load(); if (!all || (quick && !usual)) lists().then(() => { if (mine.isConnected) load(); else late = true; }); };
    start();
  };
  $('#l-slot', s.el).onchange = () => { slotFixed = true; syncSlots(); resuggest?.(); };
  $('#l-slots', s.el).onclick = (e) => { const b = e.target.closest('[data-s]'); if (!b) return; $('#l-slot', s.el).value = b.dataset.s; $('#l-slot', s.el).onchange(); };
  draw();
}

// ------------------------------------------------------------------ RECIPES
const totalMin = (r) => (Number(r.prep_min) || 0) + (Number(r.cook_min) || 0);
// /api/ideas says what a recipe still needs from the shop (other recipe lists don't).
const haveText = (r) => (!r.need_n ? '' : r.missing_n ? `need ${r.missing_n}` : 'have everything');
function recipeCard(r) {
  const photo = r.cover_photo_id || r.first_photo_id, t = totalMin(r);
  const meta = [r.kcal_per_serving ? `<span>${icon('flame')}${r.kcal_est ? '~' : ''}${round(r.kcal_per_serving)} kcal</span>` : '',
    r.protein_g ? `<span>${icon('bolt')}${round(r.protein_g)} g protein</span>` : '',
    r.meal_prep ? `<span>${icon('box')}prep</span>` : '', haveText(r) ? `<span class="have">${icon(r.missing_n ? 'cart' : 'check')}${haveText(r)}</span>` : ''].filter(Boolean).join('');
  return `<a class="rcard ${catClass(r.category)}" href="#/recipe/${r.id}" data-rid="${r.id}"><div class="ph">${photo ? `<img data-photo="${photo}" alt="" loading="lazy">` : `<span class="dicon">${FoodIcons.dishIcon(r.title, r.category)}</span>`}${catPill(r.category)}
    <button type="button" class="favbtn ${r.favorite ? 'on' : ''}" data-fav="${r.id}" aria-pressed="${!!r.favorite}" aria-label="Star" title="Star">${icon('star')}</button>
    ${t ? `<span class="tbadge">${icon('clock')}${minsLabel(t)}</span>` : ''}</div>
    <div class="body"><span class="t">${esc(r.title)}</span>${descLine(r.description, 'two')}${meta ? `<span class="m">${meta}</span>` : ''}</div></a>`;
}
// Recipe ideas (Food diary and Ideas & notes): a few cards that turn over every 20 s, with back and
// forward arrows. The order is the server's (what's in the kitchen first, then the usual ones; ties hold
// for the day), so a live refresh doesn't reshuffle them and back returns to what was just there.
// "Try something new" (state.tryNew) shows only what the household has never had.
const IDEA_MS = 20000, IDEA_HOLD = 60000; // HOLD: the wait after an arrow is pressed
const ideaDeck = { order: [], by: new Map(), start: 0, size: 4, due: 0, turn: 0 };
const isMain = (r) => r.category === 'Mains' || r.category === 'Meal Prep';
const mainsFirst = (xs) => [...xs].sort((a, b) => isMain(b) - isMain(a)); // else keeps the server's order
function loadIdeas(list, size) {
  ideaDeck.size = size;
  const pool = state.tryNew ? mainsFirst(list.filter((r) => !r.times)) : list.filter((r) => r.tier !== 4);
  list = pool.length || state.tryNew ? pool : list; // empty kitchen and nothing had yet: show something
  ideaDeck.by = new Map(list.map((r) => [r.id, r]));
  ideaDeck.order = list.map((r) => r.id);
  if (ideaDeck.start >= list.length) ideaDeck.start = 0;
}
function ideaCards() {
  const { order, by, start, size } = ideaDeck;
  return Array.from({ length: Math.min(size, order.length) }, (_, i) => recipeCard(by.get(order[(start + i) % order.length]))).join('');
}
const ideaArrows = () => ideaDeck.order.length <= ideaDeck.size ? '' : `<span class="ideanav"><button class="btn sm icon" data-turn="-1" aria-label="Previous ideas" title="Previous ideas">${icon('left')}</button><button class="btn sm icon" data-turn="1" aria-label="Next ideas" title="Next ideas">${icon('right')}</button></span>`;
const newChip = () => `<button type="button" class="chip sm ${state.tryNew ? 'on' : ''}" data-trynew aria-pressed="${!!state.tryNew}">Try something new</button>`;
const noIdeas = () => (ideaDeck.order.length ? '' : '<p class="muted">You\'ve had every recipe here. Add a new one to try.</p>');
async function turnIdeas(dir, wait = IDEA_MS) {
  const grid = $('#ideas'), n = ideaDeck.order.length;
  if (!grid || n <= ideaDeck.size) return;
  ideaDeck.start = (((ideaDeck.start + dir * ideaDeck.size) % n) + n) % n;
  ideaDeck.due = Date.now() + wait;
  const turn = ++ideaDeck.turn;
  // load the next pictures before fading, so they don't pop in one by one
  const next = document.createElement('div'); next.innerHTML = ideaCards();
  await Promise.all($$('img[data-photo]', next).map(async (img) => {
    const u = await photoURL(Number(img.dataset.photo));
    if (!u) return img.remove();
    img.removeAttribute('loading'); img.src = u;
    await img.decode().catch(() => {});
  }));
  if (turn !== ideaDeck.turn) return; // another arrow press took over
  grid.classList.add('turning');
  await new Promise((done) => setTimeout(done, 300));
  if (turn !== ideaDeck.turn) return;
  grid.style.minHeight = grid.offsetHeight + 'px'; // shorter titles mustn't pull the page up
  grid.replaceChildren(...next.children);
  grid.classList.remove('turning');
}
function bindIdeas() {
  if (ideaDeck.due < Date.now()) ideaDeck.due = Date.now() + IDEA_MS;
  $$('[data-turn]').forEach((b) => b.onclick = () => turnIdeas(Number(b.dataset.turn), IDEA_HOLD));
  $$('#ideabox [data-trynew]').forEach((b) => b.onclick = () => { state.tryNew = !state.tryNew; ideaDeck.start = 0; render(); });
}
window.addEventListener('resize', () => { const g = $('#ideas'); if (g) g.style.minHeight = ''; });
// Waits while someone is looking: mouse over the ideas, keyboard focus in them, or a sheet open.
setInterval(() => {
  const box = $('#ideabox');
  if (!box || Date.now() < ideaDeck.due) return;
  if (document.hidden || state.modal || (matchMedia('(hover: hover)').matches && box.matches(':hover')) || box.querySelector(':focus-visible')) { ideaDeck.due = Date.now() + 5000; return; }
  turnIdeas(1);
}, 1000);

// The star on a recipe card (Recipes, the diary's ideas) or page: toggles without opening the recipe.
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-fav]'); if (!b) return;
  e.preventDefault(); e.stopPropagation();
  const on = !b.classList.contains('on');
  b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); b.classList.add('pop'); setTimeout(() => b.classList.remove('pop'), 350);
  const idea = ideaDeck.by.get(Number(b.dataset.fav)); if (idea) idea.favorite = on ? 1 : 0;
  try { await PUT(`/api/recipes/${b.dataset.fav}`, { favorite: on ? 1 : 0 }); toast(on ? 'Starred' : 'Star removed'); } catch (err) { b.classList.toggle('on', !on); fail(err); }
}, true);

const RSORTS = [['new', 'Newest'], ['fav', 'Starred first'], ['az', 'A to Z'], ['quick', 'Quickest'], ['kcal', 'Fewest calories'], ['protein', 'Most protein']];
const RFILTERS = [['quick', 'clock', 'Under 30 min', (r) => totalMin(r) > 0 && totalMin(r) <= 30], ['prep', 'box', 'Meal prep', (r) => !!r.meal_prep],
  ['protein', 'bolt', 'High protein', (r) => Number(r.protein_g) >= 25], ['light', 'flame', 'Under 500 kcal', (r) => r.kcal_per_serving && Number(r.kcal_per_serving) < 500]];
function sortRecipes(xs, how) {
  const by = {
    az: (a, b) => a.title.localeCompare(b.title),
    new: (a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')) || b.id - a.id,
    quick: (a, b) => (totalMin(a) || 1e9) - (totalMin(b) || 1e9),
    kcal: (a, b) => (Number(a.kcal_per_serving) || 1e9) - (Number(b.kcal_per_serving) || 1e9),
    protein: (a, b) => (Number(b.protein_g) || -1) - (Number(a.protein_g) || -1),
    fav: (a, b) => (b.favorite || 0) - (a.favorite || 0) || a.title.localeCompare(b.title),
  }[how] || (() => 0);
  return [...xs].sort(by);
}
const capFirst = (s) => (s ? s[0].toUpperCase() + s.slice(1) : '');
function filterRecipes(xs, { cat, meal, fs }) {
  if (cat === '★') xs = xs.filter((r) => r.favorite); else if (cat) xs = xs.filter((r) => r.category === cat);
  if (meal) xs = xs.filter((r) => goodFor(r).includes(meal));
  for (const [k, , , test] of RFILTERS) if (fs.includes(k)) xs = xs.filter(test);
  return xs;
}
// The Filters button and its sheet, the same on every page that filters. The badge counts what is on.
const filterButton = (id = 'rfilt') => `<div class="chips rchips"><button type="button" class="chip fchip" id="${id}" aria-label="Filters and sort">${icon('sliders')}Filters<b class="fbadge" hidden></b></button></div>`;
function filterBadge(btn, n) {
  const b = $('.fbadge', btn);
  btn.classList.toggle('dark', n > 0); b.textContent = n || ''; b.hidden = !n;
}
const filterChip = (on, key, inner) => `<button type="button" class="chip ${on ? 'on' : ''}" data-f="${key}" aria-pressed="${on}">${inner}</button>`;
const filterOptions = (list, cur) => list.map(([k, l]) => `<option value="${esc(k)}" ${k === cur ? 'selected' : ''}>${esc(l)}</option>`).join('');
// Works on a copy of `now`, so Cancel (or tapping outside, or Escape) leaves everything as it was. Selects with
// data-k set that key, data-f chips toggle in d.fs, Reset goes back to `blank`, and draw() refreshes the fields
// and returns the main button's words.
function filterSheet({ fields, now, blank, draw, apply }) {
  const d = structuredClone(now);
  const s = sheet(`<div class="shead"><h2>Filters &amp; sort</h2><button type="button" class="linkbtn" id="freset">Reset</button></div>
    ${fields}
    <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary" id="fshow"></button></div>`, { cls: 'fsheet' });
  const mark = () => { $('#fshow', s.el).textContent = draw(d, s.el); };
  s.el.onclick = (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.f) d.fs = d.fs.includes(b.dataset.f) ? d.fs.filter((k) => k !== b.dataset.f) : [...d.fs, b.dataset.f];
    else if (b.id === 'freset') Object.assign(d, structuredClone(blank));
    else if (b.id === 'fshow') { s.close(); apply(d); return; }
    else return;
    mark();
  };
  s.el.onchange = (e) => { const k = e.target.dataset.k; if (k) { d[k] = e.target.value; mark(); } };
  mark();
}
const showCount = (n, word) => (n ? `Show ${n} ${word}${n === 1 ? '' : 's'}` : 'No matches');
// Recipes list: search, the Filters button and a floating Pick for me. Sort, category, Good for and the quick
// filters all live in the Filters & sort sheet.
async function viewRecipes(main) {
  const q = S.get('recipeQ', '');
  let cat = S.get('recipeCat', '');
  const [list, cats] = await Promise.all([GET('/api/recipes'), GET('/api/categories')]);
  if (cat && cat !== '★' && !cats.some((x) => x.category === cat)) S.set('recipeCat', cat = ''); // renamed or gone
  const catNames = [...new Set([...cats.map((c) => c.category), ...CATEGORIES.filter((c) => cats.some((x) => x.category === c))])];
  state.catNames = catNames;
  state.allTags = [...new Set(list.flatMap((r) => (r.tags || '').split(',').map((t) => t.trim().toLowerCase()).filter(Boolean)))];
  const opts = () => ({ cat: S.get('recipeCat', ''), meal: S.get('recipeGood', ''), fs: S.get('recipeFilt', []) || [], sort: S.get('recipeSort', 'new') });
  main.innerHTML = topbar('Recipes') + `
    <div class="rtools"><label class="searchbox">${icon('search')}<input type="search" id="rq" placeholder="Search recipes or ingredients" value="${esc(q)}"><button type="button" class="sclear" id="rqx" aria-label="Clear search" ${q ? '' : 'hidden'}>${icon('x')}</button></label></div>
    ${filterButton()}
    <div class="rgrid" id="grid"></div>
    <button type="button" class="pickfab" id="rpick" hidden>${icon('dice')}Pick for me</button>`;
  // base = the recipes the search found (all of them with no search); paint() filters and sorts it.
  let base = list, shown = [], seq = 0;
  const typed = () => $('#rq').value.trim();
  const paint = () => {
    const o = opts(), n = (o.cat ? 1 : 0) + (o.meal ? 1 : 0) + o.fs.length, qq = typed();
    filterBadge($('#rfilt'), n);
    shown = sortRecipes(filterRecipes(base, o), o.sort);
    $('#grid').innerHTML = shown.map(recipeCard).join('') || (!list.length
      ? `<div class="empty rempty">${icon('book')}<h2>Your cookbook is empty</h2><p>Paste a link to any recipe page and it fills itself in.</p><button type="button" class="btn primary" data-addq>${icon('plus')}Add recipe</button></div>`
      : qq && !base.length // the search found nothing at all: offer to add it
        ? `<div class="empty rempty">${icon('book')}<h2>No “${esc(qq)}” yet</h2><p>Add it now. The name is filled in from your search.</p><button type="button" class="btn primary" data-addq>${icon('plus')}Add “${esc(capFirst(qq))}”</button></div>`
        : `<div class="empty rempty"><h2>Nothing matches</h2><p>Try fewer filters.</p><button type="button" class="btn" data-clear>Clear all filters</button></div>`);
    $('#rpick').hidden = !shown.length;
    hydratePhotos($('#grid'));
  };
  const draw = async () => {
    const my = ++seq, qq = typed();
    const xs = qq ? await GET('/api/recipes?q=' + encodeURIComponent(qq)) : list;
    if (my !== seq) return;
    base = xs; paint();
  };
  const clearAll = () => { S.set('recipeGood', ''); S.set('recipeFilt', []); S.set('recipeCat', ''); paint(); };
  const addFromSearch = () => addRecipeSheet({ title: capFirst(typed()) });
  $('#rfilt').onclick = () => filtersSheet();
  $('#grid').onclick = (e) => {
    if (e.target.closest('[data-clear]')) clearAll();
    else if (e.target.closest('[data-addq]')) addFromSearch();
  };
  let t; $('#rq').oninput = (e) => { S.set('recipeQ', e.target.value); $('#rqx').hidden = !e.target.value; clearTimeout(t); t = setTimeout(draw, 250); };
  $('#rqx').onclick = () => { $('#rq').value = ''; S.set('recipeQ', ''); $('#rqx').hidden = true; $('#rq').focus(); clearTimeout(t); draw(); };

  const filtersSheet = () => filterSheet({
    fields: `<label class="f"><span>Sort by</span><select id="fsort" data-k="sort"></select></label>
      <label class="f"><span>Category</span><select id="fcat" data-k="cat"></select></label>
      <label class="f"><span>Good for</span><select id="fgood" data-k="meal"></select></label>
      <h3 class="flabel">Only show</h3><div class="fonly" id="fonly"></div>`,
    now: opts(), blank: { sort: 'new', cat: '', meal: '', fs: [] },
    draw: (d, el) => {
      $('#fsort', el).innerHTML = filterOptions(RSORTS, d.sort);
      $('#fcat', el).innerHTML = filterOptions([['', `All (${list.length})`], ['★', 'Starred'], ...catNames.map((c) => [c, `${c} (${(cats.find((x) => x.category === c) || {}).n || 0})`])], d.cat);
      $('#fgood', el).innerHTML = filterOptions([['', 'Any meal'], ...GOOD_FOR.map((m) => [m, m])], d.meal);
      $('#fonly', el).innerHTML = RFILTERS.map(([k, ic, l]) => filterChip(d.fs.includes(k), k, `${icon(ic)}${l}`)).join('');
      return showCount(filterRecipes(base, d).length, 'recipe');
    },
    apply: (d) => { S.set('recipeSort', d.sort); S.set('recipeCat', d.cat); S.set('recipeGood', d.meal); S.set('recipeFilt', d.fs); paint(); },
  });

  // Pick for me: a random recipe from what's shown. Another skips the one on screen.
  $('#rpick').onclick = () => {
    const pool = shown; if (!pool.length) return;
    let cur = null;
    const s = sheet(`<div class="shead"><h2>Picked for you</h2><span class="muted">${pool.length < list.length ? `from ${pool.length} matching` : `from all ${pool.length}`}</span></div>
      <div id="pcard"></div>
      <div class="row end"><button class="btn" data-close>Close</button>${pool.length > 1 ? `<button type="button" class="btn" id="pagain">${icon('dice')}Another</button>` : ''}<button type="button" class="btn primary" id="popen">Open recipe</button></div>`, { cls: 'picksheet' });
    const open = () => { s.close(); location.hash = `#/recipe/${cur.id}`; };
    const roll = () => {
      const others = pool.filter((r) => r !== cur); cur = others[Math.floor(Math.random() * others.length)] || pool[0];
      const photo = cur.cover_photo_id || cur.first_photo_id, m = totalMin(cur);
      const meta = [cur.category, m ? minsLabel(m) : '', cur.kcal_per_serving ? `${cur.kcal_est ? '~' : ''}${round(cur.kcal_per_serving)} kcal` : '', cur.protein_g ? `${round(cur.protein_g)} g protein` : ''].filter(Boolean).map(esc).join(' · ');
      $('#pcard', s.el).innerHTML = `<a class="rcard pickcard ${catClass(cur.category)}" href="#/recipe/${cur.id}"><div class="ph">${photo ? `<img data-photo="${photo}" alt="">` : `<span class="dicon">${FoodIcons.dishIcon(cur.title, cur.category)}</span>`}</div>
        <div class="body"><span class="t">${esc(cur.title)}</span>${descLine(cur.description, 'two')}${meta ? `<span class="m">${meta}</span>` : ''}</div></a>`;
      hydratePhotos(s.el);
    };
    s.el.onclick = (e) => {
      if (e.target.closest('#pagain')) roll();
      else if (e.target.closest('#popen, .pickcard')) { e.preventDefault(); open(); }
    };
    roll();
  };
  draw();
}

async function viewRecipe(main, [id, sub]) {
  if (id === 'new') { const known = state.newRecipe || {}; state.newRecipe = null; return recipeEditor(main, null, known); }
  const had = id in state.cookMods, edits = sub === 'edit' || (had && !state.cookStale[id]);
  const [r, mine] = await Promise.all([GET(`/api/recipes/${id}`), edits ? null : getUsual(id)]);
  // This cooking's changes (skip/swap/extras) start as the person's usual and what they always use
  if (mine) { state.cookMods[id] = had ? addAlways(state.cookMods[id], mine) : mine; delete state.cookStale[id]; }
  // Recipes are shared by every household; only the one that added a recipe can change it.
  if (sub === 'edit' && !r.mine) { toast('This recipe isn\'t your household\'s. Use Copy to edit to make your own version.', 3500); location.hash = `#/recipe/${r.id}`; return; }
  if (sub === 'edit') return recipeEditor(main, r);
  const base = Number(r.servings) || 1;
  const want = state.recipeScale[r.id] || base;
  const f = want / base;
  const p = currentProfile();
  const per = p && p.stats && p.stats.per_meal;
  const slot = usualSlot(r, await lastSlots(profileId()));
  // Typed-in numbers win; the server's estimate from the ingredients (r.calc) fills any that are missing.
  const calc = r.calc || {};
  const nut = {}; let est = false;
  for (const k of ['kcal', 'protein_g', 'carbs_g', 'fat_g', 'sugar_g', 'added_sugar_g']) {
    const v = r[k === 'kcal' ? 'kcal_per_serving' : k];
    if (v != null && v !== '') nut[k] = Number(v); else if (calc[k] != null) { nut[k] = calc[k]; est = true; }
  }
  // With changes: what the server says a serving is then (asked once for each set of changes; as written until it answers)
  const cm = modsOf(state.cookMods[r.id]);
  const changedKey = modsEmpty(cm) ? '' : `${r.id}|${nut.kcal}|${modsKey(cm)}`, changedNut = state.modTotals[changedKey];
  if (changedNut) Object.assign(nut, changedNut);
  else if (changedKey) modTotal(r.id, cm).then((t) => { if (t) { state.modTotals = { [changedKey]: t }; if (location.hash === `#/recipe/${r.id}` && !state.modal) render(); } });
  const nv = (k) => (nut[k] == null ? '–' : round(nut[k] * want));
  const kcalPer = nut.kcal || 0;
  const portion = per && per[slot] && kcalPer ? Math.max(0.25, Math.floor((per[slot] / kcalPer) * 4) / 4) : null;
  // a deleted cover photo leaves a stale cover_photo_id: fall back to the first photo
  const cover = (r.photos.find((x) => x.id === r.cover_photo_id) || r.photos[0] || {}).id;
  const coverPh = r.photos.find((x) => x.id === cover);
  // Ticked-off ingredients ("got it") and the cook-mode step survive the 5 s live refresh.
  state.ingGot = state.ingGot || {};
  const got = state.ingGot[r.id] || (state.ingGot[r.id] = new Set());
  let section = null;
  // The picture slot opens the ingredient sheet (picture + edit); the rest of the row ticks it off.
  const ingHTML = r.ingredients.map((i, k) => {
    let h = '';
    if ((i.section || '') !== (section || '')) { section = i.section; if (section) h += `<li class="sec">${esc(section)}</li>`; }
    const ik = ingKey(i.item), sw = !i.is_alt && cm.swap[ik], skip = !i.is_alt && cm.skip.includes(ik);
    const was = i, ch = choiceOf(r, ik, sw);
    if (sw) i = ingKey(sw.item) === ik && !ch ? { ...i, ...(sw.qty ? { qty: sw.qty, unit: sw.unit } : {}), resized: true } // just a new amount
      : { ...i, item: sw.item, prep: ch?.prep || '', variety: '', ...(sw.qty ? { qty: sw.qty, unit: sw.unit } : {}), swappedFrom: ik };
    const [pick, below] = was.is_alt || skip ? ['', ''] : swapLine(r, ik, sw);
    return h + `<li class="${i.is_alt ? 'alt' : ''} ${got.has(k) ? 'got' : ''} ${skip ? 'skipped' : ''} ${below ? 'wide' : ''}" data-k="${k}"><button type="button" class="tick" aria-pressed="${got.has(k)}" aria-label="Got ${esc(i.item)}">${icon('check')}</button><button type="button" class="ithumb sm ${i.photo_id ? '' : 'none'}" data-ing="${k}" aria-label="Picture and details of ${esc(i.item)}" title="${r.mine ? 'Edit ingredient or picture' : 'Change picture'}">${i.photo_id ? `<img data-photo="${i.photo_id}" alt="">` : foodPic(i.item)}</button><span class="q">${i.is_alt ? 'or ' : ''}${esc(scaleQty(i.qty, f))} ${esc(i.unit)}</span><span class="grow">${esc(i.item)}${i.prep ? `<span class="muted">, ${esc(i.prep)}</span>` : ''}${i.variety ? ` <span class="tag kind" title="Recommended kind">${esc(i.variety)}</span>` : ''}${i.swappedFrom ? ` <span class="tag warm" title="Swapped this time">for ${esc(i.swappedFrom)}</span>` : ''}${i.resized ? ' <span class="tag warm" title="A different amount this time">changed</span>' : ''}${skip ? ' <span class="tag">skipping</span>' : ''}${pick}</span>${GO}${below}</li>`;
  }).join('') + cm.add.map((a) => `<li class="extra"><span class="q">+ ${esc(amtText(a))}</span><span class="grow">${esc(a.item)} <span class="muted">extra</span></span></li>`).join('');
  const t = totalMin(r);
  const tags = (r.tags || '').split(',').map((x) => x.trim()).filter(Boolean);
  main.innerHTML = topbar(esc(r.title), r.mine ? `<a class="btn sm" href="#/recipe/${r.id}/edit">${icon('edit')}Edit</a>`
    : `<button class="btn sm" id="rcopy" title="Not your household's: make your own copy to change it">${icon('copy')}Copy to edit</button>`) + `
    ${r.description ? `<p class="rdesc">${descLine(r.description)}</p>` : ''}
    <div class="rhead">
      ${catPill(r.category)}${goodFor(r).map((m) => `<span class="tag">${m}</span>`).join('')}${r.meal_prep ? `<span class="tag warm">${icon('box')}meal-prep friendly</span>` : ''}
      ${tags.map((x) => `<span class="tag">${esc(x)}</span>`).join('')}
    </div>
    <div class="cols">
      <div class="stack">
        <div class="herowrap">
        ${cover ? `<figure class="hero ${catClass(r.category)}" ${r.mine || (coverPh && coverPh.votable) ? `id="hero" title="${r.mine ? 'Change photo' : 'Vote on photos'}"` : ''}><img data-photo="${cover}" alt="${esc(r.title)}">${r.mine || (coverPh && coverPh.votable) ? `<span class="go hchg" aria-hidden="true">${icon(r.mine ? 'camera' : 'heart')}</span>` : ''}${coverPh && coverPh.votes ? `<span class="hvotes" title="Most votes">${icon('heart')}Top pick · ${voteN(coverPh.votes)}</span>` : ''}${coverPh && coverPh.source_url ? `<figcaption>${/^https?:/.test(coverPh.source_url) ? `<a href="${esc(coverPh.source_url)}" target="_blank" rel="noopener">${esc(coverPh.caption || 'Photo source')}</a>` : esc(coverPh.caption || '')}</figcaption>` : ''}</figure>`
    : `<figure class="hero dish ${catClass(r.category)}" ${r.mine ? `id="hero" title="Add a photo">${FoodIcons.dishIcon(r.title, r.category)}<span class="hadd">${icon('image')}Add a photo</span>` : `>${FoodIcons.dishIcon(r.title, r.category)}`}</figure>`}
          <button type="button" class="favbtn big ${r.favorite ? 'on' : ''}" data-fav="${r.id}" aria-pressed="${!!r.favorite}" aria-label="Star" title="Star">${icon('star')}</button>
        </div>
        ${recipeVotes(r, cover)}
        <div class="statstrip">
          ${t ? `<div>${icon('clock')}<b>${minsLabel(t)}</b><span class="times">${r.prep_min && r.cook_min ? `<span>${minsLabel(r.prep_min)} prep</span><span>${minsLabel(r.cook_min)} cook</span>` : 'total'}</span></div>` : ''}
          <div>${icon('flame')}<b>${est && nut.kcal != null ? '~' : ''}${nv('kcal')}</b><span>kcal ${want === 1 ? 'a serving' : `· ${fmtNum(want)} serv.`}</span></div>
          <div>${icon('bolt')}<b>${nv('protein_g')} g</b><span>protein</span></div>
          <div class="sm2"><b>${nv('carbs_g')} g</b><span>carbs</span></div>
          <div class="sm2"><b>${nv('fat_g')} g</b><span>fat</span></div>
          ${nut.sugar_g != null ? `<div class="sm2"><b>${nv('sugar_g')} g</b><span>sugar${nut.added_sugar_g != null ? ` · ${nv('added_sugar_g')} added` : ''}</span></div>` : ''}
        </div>
        ${r.serving_size || portion || est || !kcalPer ? `<div class="card slim">
        ${r.serving_size ? `<p style="margin:0">One serving is <b>${esc(r.serving_size)}</b>. Makes ${fmtNum(base)}.</p>` : ''}
        ${portion ? `<p style="margin:8px 0 0">For <b>${esc(p.name)}</b>: about <b>${fmtNum(portion)} serving${portion === 1 ? '' : 's'}</b> (~${round(portion * kcalPer)} kcal) fits a ${per[slot]} kcal ${slot.toLowerCase()}.</p>` : (!kcalPer ? '<p class="muted" style="margin:8px 0 0">Add calories per serving (Edit) to get portion sizes.</p>' : '')}
        ${est ? `<p class="muted" style="margin:8px 0 0;font-size:.85rem" title="${esc((calc.used || []).map((u) => `${u.item}: ${u.g} g of ${u.food}`).join('\n'))}">Nutrition estimated from the ingredients${calc.missed && calc.missed.length ? `; not counted: ${esc(calc.missed.join(', '))}` : ''}.${(calc.used || []).filter((u) => u.eaten).map((u) => ` ${esc(ingKey(u.item).replace(/^./, (c) => c.toUpperCase()))}: ${esc(u.eaten)} counted for the whole batch${u.fry ? ' (what frying soaks up; most stays in the pan)' : ' (as eaten)'}.`).join('')}</p>` : ''}
        </div>` : ''}
        <div class="card"><div class="section-title" style="margin-top:0"><h2>Ingredients</h2>
          <div class="stepper" title="Servings"><button id="sm" aria-label="Fewer servings">−</button>${stepInp('sn', 'Servings')}<span class="stp-unit">serv.</span><button id="sp" aria-label="More servings">+</button></div></div>
          ${r.ingredients.length ? `<p class="muted hint">Tick the box as you gather each item; tap an item to change it.${got.size ? ` <button class="linkbtn" id="ungot">Clear ticks</button>` : ''}</p>
          <p class="hint modhint">${modsEmpty(cm) ? '' : `This time: <b>${esc(modsSummary(cm))}</b> `}<button class="linkbtn" id="chg">${modsEmpty(cm) ? 'Skip or swap something' : 'Change'}</button></p>` : ''}
          <ul class="ing">${ingHTML || '<li class="muted">No ingredients yet.</li>'}</ul>
          <div class="actions">
            <button class="btn primary" id="togroc">${icon('cart')}Add to grocery list</button><button class="btn" id="toplan">${icon('cal')}Plan it</button><button class="btn" id="made" title="Log who ate it, and take what it used out of the kitchen">${icon('check')}Made it</button><button class="btn" id="tolog">${icon('diary')}Log it</button><button class="btn" id="tokit" title="Made a batch: put the portions in my kitchen">${icon('snow')}Keep some</button></div>
        </div>
      </div>
      <div class="stack">
        ${r.steps.length ? `<button class="cookbtn" id="cook"><span class="cb-ic">${icon('chef')}</span><span><b>Start cooking</b><small>Big step-by-step view · screen stays on · timers</small></span>${icon('right')}</button>` : ''}
        ${r.steps.length ? '' : `<div class="card"><h2>Steps</h2>${r.mine ? `<p class="muted"><a href="#/recipe/${r.id}/edit">Add the steps</a> or import them from a link.</p>` : '<p class="muted">No steps yet.</p>'}</div>`}
        ${equipmentCard(r)}
        ${r.notes ? `<div class="card"><h2>Notes</h2>${md(r.notes)}</div>` : ''}
        ${r.can_library && r.mine ? `<div class="card stack"><label class="row" style="gap:8px;align-items:flex-start;flex-wrap:nowrap"><input type="checkbox" id="lib" ${r.library ? 'checked' : ''}><span><b>In the starter library</b><br><small class="muted">Every household can see it. Off: only ${r.household_id ? 'your household sees it, and the ones that have it on their plan' : 'the households that planned or copied it. The one that added it was removed'}.</small></span></label></div>` : ''}
        ${r.reheat ? `<div class="card"><h2>Leftovers</h2>${md(r.reheat)}</div>` : ''}
        ${r.source ? `<div class="card"><h2>Source</h2>${/^https?:/.test(r.source) ? `<a href="${esc(r.source)}" target="_blank" rel="noopener" class="srclink">${esc(r.source.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, ''))}</a>` : esc(r.source)}</div>` : ''}
      </div>
    </div>`;
  if ($('#lib', main)) $('#lib', main).onchange = async (e) => {
    try { await PUT(`/api/recipes/${r.id}`, { library: e.target.checked }); toast(e.target.checked ? 'In the starter library' : r.household_id ? 'Only your household sees it now, and the ones that have it on their plan' : 'Only the households that use it see it now'); }
    catch (err) { e.target.checked = !e.target.checked; fail(err); }
  };
  const setScale = (v) => { state.recipeScale[r.id] = Math.max(0.5, v); render(); };
  // whole servings (… 3, 2, 1), with 1/2 as the only step below one
  $('#sm').onclick = () => setScale(want > 1 ? Math.max(1, Math.ceil(want) - 1) : 0.5);
  $('#sp').onclick = () => setScale(want < 1 ? 1 : Math.floor(want) + 1);
  typedStep($('#sn'), () => want, setScale, 'change');
  $('.ing').onclick = (e) => {
    const ib = e.target.closest('[data-ing]');
    if (ib) { ingSheet(r, Number(ib.dataset.ing)); return; }
    if (ipicClick(e)) return;
    const sb = e.target.closest('[data-swk]');
    if (sb) {
      const k = sb.dataset.swk, m = modsOf(state.cookMods[r.id]), done = () => { state.cookMods[r.id] = m; state.cookTouched[r.id] = true; render(); };
      if (sb.dataset.do === 'own') { pickChoice(r, m, k, ''); return done(); }
      if (sb.dataset.do === 'always') return setAlways(r, m, k).then((ok) => ok && done());
      return swapSheet(r, k, f, (x) => { Object.assign(m, x); done(); });
    }
    const li = e.target.closest('li[data-k]'); if (!li) return;
    const k = Number(li.dataset.k), box = e.target.closest('.tick');
    if (!box) return ingSheet(r, k); // the box ticks it off; the rest of the row opens the item, like its picture
    got.has(k) ? got.delete(k) : got.add(k); li.classList.toggle('got', got.has(k)); box.setAttribute('aria-pressed', String(got.has(k)));
    if (got.size === r.ingredients.length) toast('Got everything. Time to cook!');
  };
  if ($('#ungot')) $('#ungot').onclick = () => { got.clear(); render(); };
  $('#togroc').onclick = () => addRecipeToGrocery(r, want, state.cookMods[r.id]);
  $('#made').onclick = () => once('made', () => madeRecipe(r, want, state.cookMods[r.id]));
  $('#tolog').onclick = () => logSheet({ date: todayISO(), slot: cookSlotOf(r.id), recipe: r, mods: state.cookMods[r.id] });
  if ($('#chg')) $('#chg').onclick = () => changeSheet(r, want, () => render());
  $('#toplan').onclick = () => planSheet({ date: todayISO(), recipe: r, mods: state.cookMods[r.id] });
  $('#tokit').onclick = () => mealSheet({ name: r.title, recipe_id: r.id, n: want, loc: 'freezer' });
  if ($('#cook')) $('#cook').onclick = () => cookMode(r, f, want);
  if (state.startCook === r.id) { state.startCook = null; $('#cook')?.click(); } // came from "Cooking it"
  if ($('#hero')) $('#hero').onclick = (e) => { if (!e.target.closest('a')) { if (r.mine) coverSheet(r, coverPh); else photoVoteSheet(coverPh, render, r); } };
  if ($('#rvotes')) wireVotes($('#rvotes'), r);
  if ($('#rcopy')) $('#rcopy').onclick = async () => {
    try { const { id: nid } = await POST(`/api/recipes/${r.id}/copy`, {}); toast('Copied. This one is yours to change.'); location.hash = `#/recipe/${nid}/edit`; } catch (e) { fail(e); }
  };
}

// ------------------------------------------------------------------ MEAL CHANGES
// What someone did differently this time: skip an ingredient (no bacon), swap one (light mayo for
// mayonnaise, kitchen items first) or add an extra on the plate (a slice of cheese).
// mods = { skip: [key], swap: { key: { item, qty, unit, food_id, fridge_id, pick } }, add: [{ item, qty, unit, food_id }] }
// key = ingKey(item), the same as the server's clean_item, lowercased. The server works out the calories.
// pick = a ready choice ('milk/oat', r.choices). Until it's saved: a swap with always: 1 came from what this person always
// uses, and own: [key] keeps the recipe's own ingredient although they always use something else.
function ingKey(item) { return String(item || '').replace(/\s*\(.*?\)\s*/g, ' ').replace(/\s*\(.*$|[,;].*$/, '').trim().toLowerCase(); }
function modsOf(m) { m = typeof m === 'string' ? parseJSON(m, {}) : (m || {}); return { skip: [...(m.skip || [])], swap: { ...(m.swap || {}) }, add: [...(m.add || [])], own: [...(m.own || [])] }; }
// The changes themselves, without the marks: to tell whether anything changed
function modsKey(m) { m = modsOf(m); return JSON.stringify([m.skip, Object.entries(m.swap).map(([k, s]) => [k, s.item, s.qty || '', s.unit || '', s.food_id || 0, s.fridge_id || 0]), m.add]); }
function modsEmpty(m) { m = modsOf(m); return !m.skip.length && !Object.keys(m.swap).length && !m.add.length; }
const amtText = (x) => [x.qty, x.unit].filter(Boolean).join(' ');
function modsSummary(m) {
  m = modsOf(m);
  return [...m.skip.map((k) => 'no ' + k), ...Object.entries(m.swap).map(([k, s]) => ingKey(s.item) === k ? `${amtText(s)} ${k}` : `${s.item} for ${k}`),
    ...m.add.map((a) => '+ ' + [amtText(a), a.item].filter(Boolean).join(' '))].join(' · ');
}
async function getUsual(rid, pid = profileId()) {
  if (!pid) return {};
  try { return (await Promise.all([api(`/api/recipes/${rid}/usual?profile_id=${pid}`, { nocache: true }), isMe(pid) && loadAlways()]))[0].mods || {}; } catch { return {}; }
}
// A serving of a recipe with these changes: the numbers it changes, or null
async function modTotal(rid, mods) {
  try {
    const { total } = await POST(`/api/recipes/${rid}/mods/preview`, { mods, servings: 1 });
    return total?.kcal == null ? null : Object.fromEntries(Object.entries(total).filter(([, v]) => v != null));
  } catch { return null; } // offline
}
async function saveUsual(rid, mods, pid = profileId()) {
  try { await PUT(`/api/recipes/${rid}/usual`, { profile_id: pid || profileId(), mods: modsOf(mods) }); toast(`Saved as ${whose(pid)} usual`); } catch (e) { fail(e); }
}
const usualBox = (r, pid = 0) => `<label class="usualchk"><input type="checkbox" class="m-usual"> Make these ${isMe(pid) ? 'my' : esc(whose(pid))} usual for ${esc(r.title)}</label>`;

// Ready choices (r.choices, from the server): one tap swaps the milk for oat milk. The same buttons on the recipe page and in
// the editor below. What a person always uses ({ group: { choice, label } }) is asked for once; a PC server from before has none.
async function loadAlways() {
  if (!state.always) {
    const got = await api('/api/swaps/always', { nocache: true }).then((x) => x.always, () => null);
    if (!got) return {};
    state.always = Object.fromEntries(got.map((x) => [x.group, x]));
  }
  return state.always;
}
async function putAlways(group, choice) {
  const { always } = await PUT('/api/swaps/always', { group, choice });
  state.always = Object.fromEntries(always.map((x) => [x.group, x]));
  // Recipes with nothing changed by hand are worked out again. In the others only what came from the old choice goes.
  for (const [id, m] of Object.entries(state.cookMods)) {
    if (!state.cookTouched[id]) { delete state.cookMods[id]; continue; }
    for (const [k, s] of Object.entries(m.swap || {})) if (s.always && s.pick?.startsWith(`${group}/`) && s.pick !== `${group}/${choice}`) delete m.swap[k];
    state.cookStale[id] = true;
  }
}
// This time's changes plus what they always use now, where this time says nothing about it
function addAlways(mods, mine) {
  const m = modsOf(mods);
  for (const [k, s] of Object.entries(mine.swap || {})) if (s.always && !m.swap[k] && !m.skip.includes(k) && !m.own.includes(k)) m.swap[k] = s;
  return m;
}
const choiceOf = (r, k, sw) => (sw?.pick && r.choices?.[k]?.choices.find((c) => c.pick === sw.pick)) || null;
const alwaysPick = (r, k) => { const g = r.choices?.[k], a = g && state.always?.[g.group]; return a && g.choices.some((c) => c.key === a.choice) ? `${g.group}/${a.choice}` : ''; };
// Changes m: this choice instead ('' = the recipe's own, also when they always use something else).
function pickChoice(r, m, k, pick, mine = true) {
  const c = pick && r.choices[k].choices.find((x) => x.pick === pick), al = (mine && alwaysPick(r, k)) || (m.swap[k]?.always ? m.swap[k].pick : '');
  delete m.swap[k]; m.own = m.own.filter((x) => x !== k); m.skip = m.skip.filter((x) => x !== k);
  if (c) m.swap[k] = { item: c.item, qty: c.qty, unit: c.unit, food_id: c.food_id, pick: c.pick, ...(al === c.pick ? { always: 1 } : {}) };
  else if (al) m.own.push(k);
}
async function setAlways(r, m, k) {
  const c = choiceOf(r, k, m.swap[k]);
  try { await putAlways(r.choices[k].group, c.key); } catch (e) { fail(e); return false; }
  m.swap[k] = { ...m.swap[k], always: 1 };
  toast(`${c.item} from now on, in recipes where it works. Settings has the list.`, 5000);
  return true;
}
const canAlways = (r, k) => !!profileId() && !!state.always && r.choices[k].group !== 'egg';
// The buttons: the recipe's own first, each with what it does to the calories. more = all of them, under their headings.
function choiceChips(r, k, sw, f = 1, more = false, mine = true) {
  const g = r.choices[k], cur = choiceOf(r, k, sw), list = Swaps.shown(g, [cur?.pick, mine ? alwaysPick(r, k) : '']);
  const chip = (pick, label, sub, on) => `<button type="button" class="chip pick ${on ? 'on' : ''}" data-pick="${esc(pick)}" aria-pressed="${on}"><span>${esc(label)}</span>${sub}</button>`;
  const one = (c) => chip(c.pick, c.label, `<small>${c.qty ? `${esc(scaleQty(c.qty, f))} ${esc(c.unit)} · ` : ''}${Swaps.diff(c.kcal)}</small>`, c === cur);
  const own = chip('', g.own_label, '<small>in the recipe</small>', !sw);
  return `<div class="picks">${more ? `<div class="chips wrap">${own}</div>${Swaps.kinds(g).map(([t, cs]) => `${t ? `<div class="modsec">${esc(t)}</div>` : ''}<div class="chips wrap">${cs.map(one).join('')}</div>`).join('')}`
    : `<div class="chips wrap">${own}${list.map(one).join('')}${list.length < g.choices.length ? `<button type="button" class="chip pick" data-more><span>More</span><small>${g.choices.length - list.length}</small></button>` : ''}</div>`}
    <p class="muted hint">+ and − are calories a serving.</p></div>`;
}
// An ingredient on the recipe page: [after its name, below the row]. The button to choose, or with a choice its note and the way back.
function swapLine(r, k, sw) {
  const g = r.choices?.[k]; if (!g) return ['', ''];
  const c = choiceOf(r, k, sw), b = (act, t) => `<button type="button" class="linkbtn" data-swk="${esc(k)}" data-do="${act}">${t}</button>`;
  if (!c) return [`<span class="swline">${b('pick', g.ask ? esc(g.ask) : 'Swap')}</span>`, ''];
  return [sw.always ? ' <span class="tag kind">Always</span>' : '', `<div class="swbelow">${c.note ? `<span class="swnote">${esc(c.note)}</span>` : ''}<span class="swline">${b('pick', 'Change')}${b('own', `Use ${esc(k)}`)}${!sw.always && canAlways(r, k) ? b('always', 'Always use this') : ''}</span></div>`];
}
// One ingredient's choices on their own, from the recipe page. A tap is the choice.
function swapSheet(r, k, f, onPick) {
  const g = r.choices[k], m = modsOf(state.cookMods[r.id]), i = r.ingredients.find((x) => !x.is_alt && ingKey(x.item) === k);
  const s = sheet(`<h2 style="margin-bottom:2px">${esc(g.ask || g.label)}</h2><p class="muted" style="margin-top:0">The recipe has ${esc([scaleQty(i.qty, f), i.unit, k].filter(Boolean).join(' '))}.</p><div id="sw-box"></div>
    <div class="row end"><button type="button" class="btn sm" id="sw-else">Something else</button><button class="btn" data-close>Cancel</button></div>`);
  const box = $('#sw-box', s.el), draw = (more) => { box.innerHTML = choiceChips(r, k, m.swap[k], f, more); };
  box.onclick = (e) => {
    if (e.target.closest('[data-more]')) return draw(true);
    const b = e.target.closest('[data-pick]'); if (!b) return;
    pickChoice(r, m, k, b.dataset.pick); s.close(true); onPick(m);
  };
  $('#sw-else', s.el).onclick = () => changeSheet(r, (Number(r.servings) || 1) * f, () => onPick(modsOf(state.cookMods[r.id])), { open: k, from: s });
  draw();
}

// The editor: each ingredient can be skipped or swapped, extras added at the bottom; a live calorie line.
// getServings() says how many servings the numbers are for; onChange(mods, total) after each change.
// kcalEl: where the calorie line goes (a sheet's footer keeps it in view); else it sits under the list.
// pid: whose changes. For somebody without the app what this device's person always uses plays no part.
const modName = (item) => { const p = String(item || '').match(/^(.*?)\s*(\(.*\))\s*$/); return p && p[1] ? `${esc(p[1])} <span class="mnote">${esc(p[2])}</span>` : esc(item); };
function modsEditor(box, r, mods, { getServings = () => 1, onChange = () => {}, kcalEl = null, opened = null, pid = 0 } = {}) {
  const m = modsOf(mods), mine = isMe(pid);
  const ings = r.ingredients.filter((i) => !i.is_alt && ingKey(i.item));
  let open = opened, amtOpen = null, swaps = null, more = false, t, seq = 0; // amtOpen: the key (or 'x3' for an extra) whose amount is being changed
  const sameAs = (k) => m.swap[k] && !m.swap[k].pick && ingKey(m.swap[k].item) === k; // a "swap" for itself = just a new amount
  // The amount pill: tap to change it. Edited in place with the same qty + unit fields as everywhere else.
  const amtPill = (id, amt, was) => amtOpen === id
    ? `<span class="mamtedit">${amtField(amt, { cls: 'm-amt' })}<button type="button" class="btn sm primary" data-mamtok>Set</button><button type="button" class="btn sm" data-mamtx>Cancel</button></span>`
    : `<button type="button" class="mamt mamtbtn ${was ? 'changed' : ''}" data-mamt="${esc(id)}" title="Change the amount">${esc(amt || 'amount?')}${was ? ` <s>${esc(was)}</s>` : ''}${icon('edit')}</button>`;
  state.swapCache = state.swapCache || {};
  const kitchen = (k) => ((swaps || []).find((x) => x.key === k) || {}).kitchen || [];
  const preview = () => {
    clearTimeout(t);
    t = setTimeout(async () => {
      const my = ++seq, line = kcalEl || $('.m-kc', box);
      try {
        const p = await POST(`/api/recipes/${r.id}/mods/preview`, { mods: m, servings: getServings() });
        if (my !== seq || !line) return;
        const b = p.base.kcal, a = p.total.kcal;
        line.innerHTML = b == null ? 'This recipe has no calories yet.' : modsEmpty(m) ? `${round(b)} kcal as written`
          : `${round(b)} → <b>${round(a)} kcal</b> with your changes${p.missed.length ? ` <span class="muted">(couldn't weigh ${esc(p.missed.join(', '))})</span>` : ''}`;
        onChange(m, p.total);
      } catch { /* offline: the server works it out on save */ }
    }, 250);
  };
  const draw = () => {
    const changed = m.skip.length + Object.keys(m.swap).length + m.add.length;
    box.innerHTML = `<div class="modsec"><span>Ingredients</span>${changed ? `<span class="modcount">${changed} change${changed === 1 ? '' : 's'}</span>` : ''}</div>
      <ul class="list modlist">${ings.map((i) => {
      const k = ingKey(i.item), sk = m.skip.includes(k), same = sameAs(k), sw = same ? null : m.swap[k], ch = choiceOf(r, k, sw);
      const amt = m.swap[k] ? amtText(m.swap[k]) || amtText(i) : amtText(i);
      return `<li data-mk="${esc(k)}" class="${sk ? 'skipped' : sw ? 'swapped' : same ? 'resized' : ''}"><div class="grow"><span class="mname">${sw ? `<s>${esc(k)}</s> → <b>${esc(sw.item)}</b>` : modName(i.item)}</span>${sk ? (amt ? `<span class="mamt">${esc(amt)}</span>` : '') + '<span class="mamt mout">left out</span>' : amtPill(k, amt, same && amt !== amtText(i) ? amtText(i) : '')}${ch && sw.always ? '<span class="tag kind">Always</span>' : ''}${ch?.note ? `<span class="swnote">${esc(ch.note)}</span>` : ''}</div>
        <div class="mact">${sk ? '' : `${mine && ch && !sw.always && canAlways(r, k) ? '<button type="button" class="btn sm" data-malways>Always use this</button>' : ''}<button type="button" class="btn sm ${open === k ? 'on' : ''}" data-mswap>${sw ? 'Undo swap' : 'Swap'}</button>`}<button type="button" class="btn sm ${sk ? 'primary' : ''}" data-mskip>${sk ? 'Put back' : 'Skip'}</button></div>
        ${open === k ? `<div class="swappick">${r.choices?.[k] ? choiceChips(r, k, m.swap[k], 1, more, mine) : ''}${kitchen(k).length ? `<div class="modsec">From my kitchen</div><div class="chips">${kitchen(k).map((f) => `<button type="button" class="chip" data-mfr="${f.id}">${esc(f.name)}${f.qty ? ` <span class="muted">${esc(f.qty)}</span>` : ''}</button>`).join('')}</div>` : ''}
          <div class="modadd"><input type="text" class="m-sw-n" placeholder="Use instead: light mayo, turkey bacon">${amtField(amt, { cls: 'm-sw-a' })}<button type="button" class="btn sm primary" data-muse>Use</button></div></div>` : ''}</li>`;
    }).join('')}${m.add.map((a, j) => `<li class="extra"><div class="grow"><span class="mname">+ ${esc(a.item)}</span>${amtPill('x' + j, amtText(a), '')}<span class="mamt mx">extra</span></div><div class="mact"><button type="button" class="btn sm" title="Take it off" data-mxdel="${j}">Remove</button></div></li>`).join('')}</ul>
      <div class="modsec">Add an extra</div>
      <div class="modadd"><input type="text" class="m-x-n" placeholder="Swiss cheese, avocado…">${amtField('1', { cls: 'm-x-a' })}<button type="button" class="btn sm" data-mxadd>${icon('plus')}Add</button></div>
      ${kcalEl ? '' : '<div class="m-kc"></div>'}`;
    let swFood = null, xFood = null;
    const sn = $('.m-sw-n', box), xn = $('.m-x-n', box);
    const ma = $('.m-amt .amt-n', box);
    if (ma) { ma.focus(); ma.select(); ma.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); $('[data-mamtok]', box).click(); } else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); amtOpen = null; draw(); } }; }
    if (sn) { foodSuggest(sn, (f) => { sn.value = shortFood(f); swFood = f; }); sn.addEventListener('input', () => { swFood = null; }); if (!r.choices?.[open]) sn.focus(); }
    foodSuggest(xn, (f) => { xn.value = shortFood(f); xFood = f; });
    xn.addEventListener('input', () => { xFood = null; });
    const addX = () => {
      const item = xn.value.trim(); if (!item) return xn.focus();
      m.add.push({ item, ...amtParts($('.m-x-a', box)), ...(xFood ? { food_id: xFood.id } : {}) });
      draw();
    };
    $('[data-mxadd]', box).onclick = addX;
    xn.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); addX(); } };
    if (sn) sn.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); $('[data-muse]', box).click(); } };
    $('[data-muse]', box)?.addEventListener('click', () => {
      const item = sn.value.trim(); if (!item) return sn.focus();
      m.swap[open] = { item, ...amtParts($('.m-sw-a', box)), ...(swFood ? { food_id: swFood.id } : {}) };
      m.own = m.own.filter((x) => x !== open);
      open = null; draw();
    });
    preview();
  };
  box.addEventListener('click', async (e) => {
    const li = e.target.closest('[data-mk]'), k = li && li.dataset.mk;
    const xd = e.target.closest('[data-mxdel]');
    if (xd) { m.add.splice(Number(xd.dataset.mxdel), 1); amtOpen = null; return draw(); }
    const ab = e.target.closest('[data-mamt]');
    if (ab) { amtOpen = ab.dataset.mamt; open = null; return draw(); }
    if (e.target.closest('[data-mamtx]')) { amtOpen = null; return draw(); }
    if (e.target.closest('[data-mamtok]')) {
      const id = amtOpen, v = amtParts($('.m-amt', box));
      amtOpen = null;
      if (id[0] === 'x' && !ings.some((x) => ingKey(x.item) === id)) { Object.assign(m.add[Number(id.slice(1))], v); return draw(); }
      const i = ings.find((x) => ingKey(x.item) === id), sw = m.swap[id];
      if (sw && !sameAs(id)) m.swap[id] = { ...sw, ...v }; // a real swap keeps its item, gets the new amount
      else if (!v.qty || amtText(v) === amtText(i)) delete m.swap[id]; // back to the recipe's amount
      else m.swap[id] = { item: i.item, ...v };
      return draw();
    }
    if (!k) return;
    if (e.target.closest('[data-more]')) { more = true; return draw(); }
    const pb = e.target.closest('[data-pick]');
    if (pb) { pickChoice(r, m, k, pb.dataset.pick, mine); open = null; return draw(); }
    if (e.target.closest('[data-malways]')) { if (await setAlways(r, m, k)) draw(); return; }
    if (e.target.closest('[data-mskip]')) {
      if (m.skip.includes(k)) m.skip = m.skip.filter((x) => x !== k); else { m.skip.push(k); delete m.swap[k]; m.own = m.own.filter((x) => x !== k); if (open === k) open = null; if (amtOpen === k) amtOpen = null; }
      return draw();
    }
    if (e.target.closest('[data-mswap]')) {
      if (m.swap[k] && !sameAs(k)) { if (r.choices?.[k]) pickChoice(r, m, k, '', mine); else delete m.swap[k]; return draw(); }
      open = open === k ? null : k; amtOpen = null; more = false;
      return openUp();
    }
    const fr = e.target.closest('[data-mfr]');
    if (fr) {
      const f = kitchen(k).find((x) => String(x.id) === fr.dataset.mfr);
      const i = ings.find((x) => ingKey(x.item) === k);
      m.swap[k] = { item: f.name, ...($('.m-sw-a', box) ? amtParts($('.m-sw-a', box)) : { qty: i.qty, unit: i.unit }), fridge_id: f.id };
      m.own = m.own.filter((x) => x !== k);
      open = null; draw();
    }
  });
  // The panel at once, and what the kitchen has for it when that is known
  const openUp = async () => {
    draw();
    if (!open || swaps) return;
    const k = open, typed = () => $('.m-sw-n', box)?.value;
    swaps = state.swapCache[r.id] = state.swapCache[r.id] || await api(`/api/recipes/${r.id}/swaps`, { nocache: true }).catch(() => []);
    if (open === k && kitchen(k).length && !typed()) draw();
  };
  openUp();
  if (opened) $(`[data-mk="${CSS.escape(opened)}"]`, box)?.scrollIntoView({ block: 'center' });
  if (mine && !state.always && r.choices) loadAlways().then(() => { if (state.always && Object.keys(m.swap).length && !amtOpen && !open) draw(); });
  return { get mods() { return modsOf(m); }, refresh: preview };
}
// Change a recipe for this cooking (recipe page and cook mode). onDone(mods) after Done.
function changeSheet(r, servings, onDone, { open = null, from } = {}) {
  const s = sheet(`<h2 style="margin-bottom:2px">Change ingredients</h2><p class="muted" style="margin-top:0">Skip or swap what you won't use this time. Made it then leaves skipped items in your kitchen and uses the swapped ones, and Log it counts the change.</p>
    <div id="cs-box"></div>${usualBox(r)}
    <div class="row end"><button class="btn" id="cs-clear">Clear changes</button><span class="m-kc" id="cs-kc"></span><span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="cs-done">Done</button></div>`, { wide: true, from });
  const ed = modsEditor($('#cs-box', s.el), r, state.cookMods[r.id], { getServings: () => servings, kcalEl: $('#cs-kc', s.el), opened: open });
  // Clear = the recipe as written, so also without what this person always uses
  $('#cs-clear', s.el).onclick = () => { state.cookMods[r.id] = { own: Object.keys(r.choices || {}).filter((k) => alwaysPick(r, k)) }; state.cookTouched[r.id] = true; s.close(true); onDone({}); };
  $('#cs-done', s.el).onclick = async () => {
    const m = ed.mods;
    if (modsKey(m) !== modsKey(state.cookMods[r.id])) state.cookTouched[r.id] = true;
    state.cookMods[r.id] = m;
    if ($('.m-usual', s.el).checked) await saveUsual(r.id, m);
    s.close(true); onDone(m);
  };
}
// Diary: change a logged recipe (servings, skips, swaps, extras); the server works the calories out again.
async function editMealSheet(e) {
  let r;
  try { r = await GET(`/api/recipes/${e.recipe_id}`); } catch (err) { return err.status === 404 ? entrySheet(e) : fail(err); } // 404: the recipe was deleted
  let sv = Number(e.servings) || 1;
  const pid = isMe(e.profile_id) ? 0 : e.profile_id;
  const s = sheet(`<h2 style="margin-bottom:8px">${esc(r.title)}</h2><p style="margin-top:0"><button type="button" class="btn sm" id="em-view">${icon('book')}View recipe</button></p>
    <div class="stack" style="margin-bottom:10px">${entryPhoto(e)}${!pid && e.photo_id && !(r.photos || []).some((p) => p.id === e.photo_id && p.shared)
      ? `<button type="button" class="btn sm" id="em-share" style="align-self:flex-start">${icon('upload')}Share this photo on the recipe</button>` : ''}${slotPick(e)}</div>
    <div class="modserv"><div class="grow"><b>Servings eaten</b><div class="sub muted" id="em-what"></div></div><div class="stepper"><button id="em-m" aria-label="Less">−</button>${stepInp('em-sv', 'Servings eaten')}<button id="em-p" aria-label="More">+</button></div></div>
    <div id="em-box"></div>${usualBox(r, pid)}
    <div class="row end"><span class="m-kc" id="em-kc"></span><span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="em-save">Save</button></div>`, { wide: true, pid });
  const ed = modsEditor($('#em-box', s.el), r, e.mods, { pid, getServings: () => sv, kcalEl: $('#em-kc', s.el) });
  const what = () => { $('#em-what', s.el).textContent = servingNote(sv, r.serving_size, r.servings); };
  what();
  const show = typedStep($('#em-sv', s.el), () => sv, (v) => { sv = v; what(); ed.refresh(); });
  const step = (d) => { sv = Math.max(0.25, sv + d); show(); what(); ed.refresh(); };
  $('#em-m', s.el).onclick = () => step(-0.25);
  $('#em-p', s.el).onclick = () => step(0.25);
  hydratePhotos(s.el);
  const pic = entryPhotoPick(s);
  $('#em-view', s.el).onclick = () => { s.close(); location.hash = `#/recipe/${r.id}`; };
  // A diary meal photo onto its recipe, where everyone can see it and vote (it then stays when the entry goes).
  if ($('#em-share', s.el)) $('#em-share', s.el).onclick = async (ev) => {
    const b = ev.currentTarget;
    try { await POST(`/api/photos/${e.photo_id}/share`, { shared: true, recipe_id: r.id }); b.remove(); toast('Shared on the recipe. Everyone can vote on it now.', 3500); } catch (err) { fail(err); }
  };
  $('#em-save', s.el).onclick = async (ev) => {
    const btn = ev.currentTarget;
    // Only what changed: sending servings or changes works the calories out again from today's recipe.
    const body = {}, slot = $('#de-slot', s.el).value;
    if (slot !== e.slot) body.slot = slot;
    if (sv !== (Number(e.servings) || 1) || modsKey(ed.mods) !== modsKey(e.mods)) Object.assign(body, { servings: sv, mods: ed.mods });
    btn.disabled = true;
    try {
      if (pic.picked) body.photo_id = await pic.upload(r.title);
      if (Object.keys(body).length) await PUT(`/api/diary/${e.id}`, body);
      if ($('.m-usual', s.el).checked) await saveUsual(r.id, ed.mods, pid);
      s.close(); toast('Updated'); render();
    } catch (err) { btn.disabled = false; fail(err); }
  };
}

// Cook mode: one step at a time in big type, the ingredients that step uses, a timer when the step
// says "20 minutes", swipe or arrow keys to move, and the screen kept awake. The last page offers
// Made it / Log it. Several timers can run at once, and they keep going if the sheet is closed.
let timers = []; // { key, rid, title, name, step, end, done }
let timerTick = 0, audio = null;
function audioCtx() { // made and woken on the Start tap, so it may sound later
  try { audio ||= new (window.AudioContext || window.webkitAudioContext)(); if (audio.state === 'suspended') audio.resume(); } catch { audio = null; }
  return audio;
}
function beep() {
  const a = audioCtx();
  if (a) [0, .35, .7].forEach((d) => { const o = a.createOscillator(), g = a.createGain(); o.frequency.value = 880; g.gain.setValueAtTime(.25, a.currentTime + d); g.gain.exponentialRampToValueAtTime(.001, a.currentTime + d + .3); o.connect(g).connect(a.destination); o.start(a.currentTime + d); o.stop(a.currentTime + d + .3); });
  if (navigator.vibrate) navigator.vibrate([300, 150, 300, 150, 300]);
}
const clock = (ms) => { const t = Math.ceil(ms / 1000), h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60; return `${h ? `${h}:${String(m).padStart(2, '0')}` : m}:${String(t % 60).padStart(2, '0')}`; };
// The list under the cook mode bar. Rebuilt only when a timer comes, goes or finishes, so a tap on
// Stop is never lost to the countdown.
function drawTimers() {
  const box = $('.ck-timers');
  if (!box) return;
  const rid = Number(box.dataset.rid);
  box.innerHTML = timers.map((t) => `<div class="cooktimer${t.done ? ' done' : ''}" data-k="${t.key}">${icon('clock')}<span class="ct-name">${esc(t.name)}<small>${t.rid === rid ? '' : `${esc(t.title)} · `}Step ${t.step}</small></span><b>${t.done ? "Time's up" : clock(t.end - Date.now())}</b><button type="button" class="btn sm">${t.done ? 'OK' : 'Stop'}</button></div>`).join('');
  $$('.cooktimer button', box).forEach((btn) => { btn.onclick = () => { timers = timers.filter((t) => t.key !== btn.parentElement.dataset.k); drawTimers(); }; });
}
function tickTimers() {
  const now = Date.now(), up = timers.filter((t) => !t.done && t.end <= now);
  if (up.length) {
    up.forEach((t) => { t.done = true; });
    drawTimers(); beep();
    // in cook mode the list says it; anywhere else, one message for all that just ended
    if (!topLayer()?.el?.querySelector('.ck-timers')) toast(`⏰ Time's up: ${up.map((t) => `${t.name} (step ${t.step})`).join(', ')}`, 8000);
  }
  $$('.cooktimer:not(.done)').forEach((el) => { const t = timers.find((x) => x.key === el.dataset.k); if (t) el.querySelector('b').textContent = clock(t.end - now); });
  if (!timers.some((t) => !t.done)) { clearInterval(timerTick); timerTick = 0; }
}
function startTimer(t, min) { // the same Start again restarts its timer
  audioCtx();
  timers = [...timers.filter((x) => x.key !== t.key), { ...t, end: Date.now() + min * 60000, done: false }];
  drawTimers();
  timerTick ||= setInterval(tickTimers, 500);
}
// Every time a step names, each with what it is for: "bacon 8 minutes, then eggs 3 minutes" is two
// timers. "1 hour 30 minutes" is one, and "stir every 5 minutes" is none.
function stepTimes(text, uses) {
  const re = /(\d+(?:\.\d+)?)(?:\s*(?:-|–|to)\s*(\d+(?:\.\d+)?))?[\s-]*(minutes?|mins?|hours?|hrs?)\b/gi;
  const found = [];
  for (const m of text.matchAll(re)) {
    const min = Number(m[2] || m[1]) * (/^h/i.test(m[3]) ? 60 : 1), prev = found[found.length - 1], end = m.index + m[0].length;
    if (prev && prev.hours && !/^h/i.test(m[3]) && /^\s*(?:and|,)?\s*$/i.test(text.slice(prev.end, m.index))) { Object.assign(prev, { min: prev.min + min, end, hours: false }); continue; }
    found.push({ min, at: m.index, end, hours: /^h/i.test(m[3]) });
  }
  let from = 0;
  return found.map((t) => {
    const before = text.slice(from, t.at); from = t.end;
    if (/\bevery\s*(?:\w+\s+)?$/i.test(before) || t.min > 600 || !t.min) return null;
    const clause = before.split(/[.;!]\s+/).filter((x) => /[a-z]{3}/i.test(x)).pop() || text;
    const hit = stepIngredients(clause, uses);
    const words = clause.replace(/^[^a-z0-9]+/i, '').replace(/^(?:(?:and|then)\s+)+/i, '').split(/\s+/).slice(0, 4).join(' ').replace(/[\s,]*\b(?:for|about|another|until|a|an|the)?[\s,(]*$/i, '');
    const name = hit.length === 1 ? hit[0].item.replace(/\(.*?\)/g, '').split(',')[0].trim() : words;
    return { min: t.min, name: name || 'Timer' };
  }).filter(Boolean);
}
const STOP = new Set('fresh large small medium chopped diced sliced minced ground boneless skinless whole extra virgin plus more taste divided optional cups pound ounces'.split(' '));
function stepIngredients(text, ings) {
  const t = ` ${text.toLowerCase().replace(/[^a-z ]/g, ' ')} `;
  return ings.filter((i) => (i.item || '').toLowerCase().replace(/\(.*?\)/g, '').split(/[^a-z]+/)
    .filter((w) => w.length > 2 && !STOP.has(w)).some((w) => t.includes(' ' + w.replace(/(es|s)$/, '')) ));
}
function cookMode(r, f, want) {
  const steps = r.steps, ph = stepPhases(steps), n = steps.length;
  state.cookStep = state.cookStep || {};
  let i = Math.min(state.cookStep[r.id] || 0, n);
  state.cookStart = state.cookStart || {};
  if (!i || !state.cookStart[r.id]) state.cookStart[r.id] = Date.now(); // for "cooked in 35 min" at the end
  let lock = null;
  const wake = async () => { try { lock = await navigator.wakeLock.request('screen'); } catch { lock = null; } };
  const onVis = () => { if (document.visibilityState === 'visible' && $('.cookmode')) wake(); };
  const s = sheet(`<div class="cook" id="ck">
      <div class="cook-top"><b class="ck-title">${esc(r.title)}</b><span class="spacer"></span><button type="button" class="btn sm ghost" id="ck-chg" title="Skip or swap an ingredient this time">${icon('edit')}<span class="wide-only">Changes</span></button></div>
      <div class="cook-bar"><i id="ck-bar"></i></div>
      <div class="ck-timers" data-rid="${r.id}"></div>
      <div id="ck-body" class="ck-body"></div></div>
    <div class="row"><span class="ck-nav"><button class="btn" id="ck-prev">${icon('left')}Previous</button><button class="btn primary" id="ck-next">Next${icon('right')}</button></span><button class="btn" data-close>Close</button></div>`,
  { wide: true, cls: 'cookmode', onClose: () => { if (lock) lock.release().catch(() => {}); document.removeEventListener('visibilitychange', onVis); document.removeEventListener('keydown', onKey); } });
  if ('wakeLock' in navigator) { wake(); document.addEventListener('visibilitychange', onVis); }
  const body = $('#ck-body', s.el);
  const draw = () => {
    state.cookStep[r.id] = i;
    $('#ck-bar', s.el).style.width = `${(Math.min(i, n) / n) * 100}%`;
    $('#ck-bar', s.el).classList.toggle('full', i >= n);
    $('#ck-prev', s.el).disabled = i === 0;
    $('#ck-next', s.el).style.visibility = i >= n ? 'hidden' : '';
    if (i >= n) {
      const took = state.cookStart[r.id] ? Math.round((Date.now() - state.cookStart[r.id]) / 60000) : 0;
      const phs = PHASES.filter(([k]) => ph.includes(k));
      const COLORS = ['var(--accent)', 'var(--accent-2)', 'var(--c-lunch)', 'var(--c-dinner)', 'var(--c-breakfast)'];
      const bits = Array.from({ length: 36 }, (_, k) => `<i style="--a:${(k * 360) / 36 + Math.random() * 8}deg;--d:${90 + Math.random() * 120}px;--c:${COLORS[k % COLORS.length]};--r:${Math.random() * 720 - 360}deg;--t:${0.9 + Math.random() * 0.6}s"></i>`).join('');
      const stat = (v, l) => `<div class="ck-stat"><b>${v}</b><span>${l}</span></div>`;
      body.innerHTML = `<div class="ck-done">
        <div class="ck-badge"><span class="ck-ring"></span><span class="ck-ring r2"></span><div class="ck-confetti" aria-hidden="true">${bits}</div><div class="ck-party">${icon('chef')}</div><span class="ck-stamp">${icon('check')}</span></div>
        <h2>All done. Enjoy!</h2>
        <div class="ck-stats">${stat(`${n}/${n}`, n === 1 ? 'step' : 'steps')}${took >= 1 && took <= 480 ? stat(minsLabel(took), 'cooking') : ''}${stat(fmtNum(want), want === 1 ? 'serving' : 'servings')}</div>
        ${phs.length > 1 ? `<div class="ck-phases">${phs.map(([k, l], j) => `<span class="tag ph-${k}" style="--i:${j}">${icon('check')}${l}</span>`).join('')}</div>` : ''}
        <p class="muted">Made it logs who ate it, and takes what it used out of your kitchen.</p>
        <div class="row" style="justify-content:center"><button class="btn primary" id="ck-made">${icon('check')}Made it</button><button class="btn" id="ck-log">${icon('diary')}Log it</button><button class="btn" id="ck-kit">${icon('snow')}Keep some</button></div></div>`;
      $('#ck-made', s.el).onclick = () => once('made', () => madeRecipe(r, want, state.cookMods[r.id], s));
      $('#ck-log', s.el).onclick = () => logSheet({ date: todayISO(), slot: cookSlotOf(r.id), recipe: r, mods: state.cookMods[r.id], from: s });
      $('#ck-kit', s.el).onclick = () => mealSheet({ name: r.title, recipe_id: r.id, n: want, loc: 'freezer', from: s });
      state.cookStep[r.id] = 0; delete state.cookStart[r.id];
      return;
    }
    // this time's changes: skipped items drop out, swaps show what's used instead
    const cm = modsOf(state.cookMods[r.id]);
    const st = steps[i], uses = stepIngredients(st.text, r.ingredients).filter((x) => !cm.skip.includes(ingKey(x.item)))
      .map((x) => { const sw = !x.is_alt && cm.swap[ingKey(x.item)], ch = choiceOf(r, ingKey(x.item), sw); return sw ? { ...x, item: ingKey(sw.item) === ingKey(x.item) && !ch ? x.item : `${sw.item} (for ${ingKey(x.item)})`, prep: ch?.prep || '', note: ch?.note, ...(sw.qty ? { qty: sw.qty, unit: sw.unit } : {}) } : x; });
    const notes = Swaps.stepNotes(r, cm)[i]; // what a swap changes here, next to the step as it's written
    const times = stepTimes(st.text, uses);
    const media = mediaHTML(st);
    body.innerHTML = `${media ? `<div class="ck-media">${media}</div>` : r.video_url && isHttp(r.video_url) ? `<button class="btn sm ghost ck-vbtn" id="ck-vid">${icon('play')}Watch the recipe video</button>` : ''}
      <div class="ck-step"><span class="ck-n">Step ${i + 1} of ${n}</span><span class="tag ph-${ph[i]}">${PHASES.find(([k]) => k === ph[i])[1]}</span></div>
      <p class="ck-text">${esc(st.text)}</p>
      ${notes.map((x) => `<p class="ck-note">${icon('swap')}<span><b>${esc(x.item)}:</b> ${esc(x.text)}</span></p>`).join('')}
      ${times.map((t, k) => `<button class="btn warm" data-timer="${k}">${icon('clock')}Start ${minsLabel(t.min)} timer${times.length > 1 ? ` · ${esc(t.name)}` : ''}</button>`).join('')}
      ${uses.length ? `<div class="ck-uses"><div class="muted">You'll need</div><ul>${uses.map((x) => `<li><b>${esc(scaleQty(x.qty, f))} ${esc(x.unit)}</b> ${esc(x.item)}${x.prep ? `<span class="muted">, ${esc(x.prep)}</span>` : ''}${x.note ? `<span class="swnote">${esc(x.note)}</span>` : ''}</li>`).join('')}</ul></div>` : ''}`;
    hydrateMedia(body);
    if ($('#ck-vid', s.el)) $('#ck-vid', s.el).onclick = (e) => { e.currentTarget.outerHTML = `<div class="ck-media">${mediaHTML({ video_url: r.video_url }, { loop: false })}</div>`; hydrateMedia(body); };
    const nx = steps[i + 1]; if (nx && nx.photo_id && !isClip(nx)) photoURL(nx.photo_id); // next picture ready before Next
    $$('[data-timer]', body).forEach((b) => { const k = Number(b.dataset.timer); b.onclick = () => startTimer({ key: `${r.id}-${i}-${k}`, rid: r.id, title: r.title, name: times[k].name, step: i + 1 }, times[k].min); });
  };
  const go = (d) => { i = Math.max(0, Math.min(n, i + d)); draw(); body.animate?.([{ opacity: 0, transform: `translateX(${d * 24}px)` }, { opacity: 1, transform: 'none' }], { duration: 200, easing: 'ease-out' }); };
  $('#ck-prev', s.el).onclick = () => go(-1);
  $('#ck-chg', s.el).onclick = () => changeSheet(r, want, () => { draw(); render(); });
  $('#ck-next', s.el).onclick = () => go(1);
  const onKey = (e) => { if (topLayer() !== s) return; if (e.key === 'ArrowRight') go(1); if (e.key === 'ArrowLeft') go(-1); };
  document.addEventListener('keydown', onKey);
  let x0 = null;
  body.addEventListener('pointerdown', (e) => { x0 = e.target.closest('video, iframe') ? null : e.clientX; }); // scrubbing isn't a swipe
  body.addEventListener('pointerup', (e) => { if (x0 != null && Math.abs(e.clientX - x0) > 60) go(e.clientX < x0 ? 1 : -1); x0 = null; });
  drawTimers();
  draw();
}

// Step phases: each step is Prep, Cook or Serve & store. A step's saved `phase` wins; blank means
// guess from its words (the first verb first, then any cooking/prep/serving word), and a step with
// no clue ("Season the beef") stays in the phase of the step before it.
const PHASES = [['prep', 'Prep'], ['cook', 'Cook'], ['finish', 'Serve & store']];
const PH_FINISH = /\b(serve|serving|garnish|plate|portion|divide|top with|sprinkle with|store|refrigerate|freeze|cool|enjoy|let (it )?(rest|cool|sit)|leftovers?)\b/i;
const PH_COOK = /\b(?:cook|bake|fry|fried|saut[eé]|simmer|boil|roast|grill|broil|brown|sear|heat|melt|steam|poach|toast|microwave|air ?fry|stir[- ]fry|reduce|crock ?pot|slow cooker|instant pot|pressure cook|skillet|pan|oven|until (?:golden|tender|done|browned|cooked|bubbl\w*))(?:s|es|ed|d|ing)?\b/i;
const PH_PREP = /\b(preheat|dice|chop|slice|mince|cube|julienne|peel|trim|grate|shred|zest|core|seed|wash|rinse|pat dry|drain|strain|soak|thaw|defrost|marinate|measure|whisk|beat|mix|combine|toss|line|grease|spray|set out|cut|crush|mash|press|halve|quarter)\w*/i;
function guessPhase(text, prev) {
  const t = String(text || '').trim();
  const first = (t.match(/^[a-z]+(?:\s+[a-z]+)?/i) || [''])[0];
  // Draining cooked food (pasta) is still cooking; draining a can of beans is prep.
  if (/^(drain|strain)/i.test(t) && prev === 'cook' && !/\b(beans?|cans?|canned|corn|chickpeas?|tomatoes|olives|tofu)\b/i.test(t)) return 'cook';
  for (const [ph, re] of [['finish', PH_FINISH], ['cook', PH_COOK], ['prep', PH_PREP]]) if (re.test(first) && first.search(re) === 0) return ph;
  if (PH_COOK.test(t)) return 'cook';
  if (PH_PREP.test(t)) return 'prep';
  if (PH_FINISH.test(t)) return 'finish';
  return prev || 'prep';
}
const stepPhases = (steps) => { let prev = ''; return steps.map((s) => (prev = s.phase || guessPhase(s.text, prev))); };

// Kitchen equipment a recipe needs, read from its title, steps and ingredients. Everyday things
// (knife, cutting board, bowls, spoons, plates) are left out. Specialty gear lists other ways to cook.
const EQUIPMENT = [
  { name: 'Slow cooker / crock pot', re: /\b(crock ?pot|slow[- ]cooker|slow cook)/i,
    alt: ['Dutch oven in the oven at 300°F (150°C): about half the slow-cooker "low" time, lid on', 'Heavy pot on the stove on the lowest simmer, lid on, stirring now and then', 'Pressure cooker / Instant Pot: about 1/4 of the time'] },
  { name: 'Pressure cooker / Instant Pot', re: /\b(instant ?pot|pressure[- ]cook|multi-?cooker)/i,
    alt: ['Slow cooker: about 4x the time on low', 'Dutch oven or heavy pot simmered on the stove, 2-3x the time'] },
  { name: 'Rice cooker', re: /\brice cooker/i,
    alt: ['Pot on the stove: boil, then lowest heat, lid on, 15-18 min, rest 10 min', 'Microwave: covered bowl, about 10 min on high + 5 min at half power', 'Oven: covered dish with boiling water, 375°F (190°C) for about 25 min'] },
  { name: 'Air fryer', re: /\bair[- ]?fr(y|ie)/i,
    alt: ['Oven at 25°F (15°C) hotter on a rack over a sheet pan, a few minutes longer', 'Skillet with a little oil, turning to crisp all sides'] },
  { name: 'Blender', re: /\b(blend|blender|smoothie|pur[eé]e)/i,
    alt: ['Immersion (stick) blender', 'Food processor', 'For soups: mash with a potato masher or fork'] },
  { name: 'Food processor', re: /\bfood processor|\bpulse\b/i,
    alt: ['Blender, in small batches', 'Chop finely by hand or grate on a box grater'] },
  { name: 'Stand or hand mixer', re: /\b(stand mixer|hand mixer|electric mixer|beat .*(until|till) (fluffy|stiff|peaks)|whip(ped)? cream)/i,
    alt: ['Whisk or wooden spoon by hand (takes longer; soften butter first)'] },
  { name: 'Waffle iron', re: /\bwaffle/i, alt: ['Cook the batter as pancakes in a skillet'] },
  { name: 'Grill', re: /\bgrill(ed|ing)?\b(?! pan)/i,
    alt: ['Grill pan or cast-iron skillet on high heat', 'Oven broiler, 4-6 in. from the heat, turning once'] },
  { name: 'Smoker', re: /\bsmoker\b/i, alt: ['Oven low and slow at 250°F (120°C) with smoked paprika or liquid smoke'] },
  { name: 'Sous vide', re: /\bsous[- ]vide/i, alt: ['Low oven (225-275°F) with a meat thermometer, then sear'] },
  { name: 'Dutch oven', re: /\bdutch oven/i, alt: ['Any heavy oven-safe pot with a lid', 'Covered casserole dish, wrapped tight with foil'] },
  { name: 'Wok', re: /\bwok\b|stir[- ]?fr(y|ie)/i, alt: ['Large skillet on high heat, cooking in small batches'] },
  { name: 'Cast-iron skillet', re: /\bcast[- ]iron/i, alt: ['Heavy stainless skillet (preheat well)'] },
  { name: 'Skillet / frying pan', re: /\b(skillet|frying pan|saut[eé]|pan[- ]fr|fry\b|fried|brown(ed|ing)?\b|sear)/i },
  { name: 'Pot / saucepan', re: /\b(saucepan|stock ?pot|\bpot\b|boil|simmer)/i },
  { name: 'Oven', re: /\b(oven|bake[ds]?|baking|roast(ed|ing)?|broil|°F|degrees)/i },
  { name: 'Baking sheet', re: /\b(baking sheet|sheet pan|cookie sheet)/i },
  { name: 'Baking dish / casserole', re: /\b(baking dish|casserole|9 ?x ?13|8 ?x ?8|loaf pan|muffin (tin|pan)|pie (dish|pan))/i },
  { name: 'Microwave', re: /\bmicrowave/i },
  { name: 'Colander / strainer', re: /\b(drain(ed)?|strain(er|ed)?|colander|rinse)/i },
  { name: 'Meat thermometer', re: /\b(thermometer|internal temp)/i },
  { name: 'Grater', re: /\b(grate[ds]?|grater|zest)/i },
  { name: 'Whisk', re: /\bwhisk/i },
  { name: 'Rolling pin', re: /\brolling pin|roll (the dough )?out/i },
  { name: 'Toaster', re: /\btoast(ed|er)?\b/i, alt: ['Skillet or under the oven broiler'] },
];
function recipeEquipment(r) {
  const text = [r.title, ...(r.steps || []).map((s) => s.text), ...(r.ingredients || []).map((i) => i.prep || '')].join('\n');
  const found = EQUIPMENT.filter((e) => e.re.test(text));
  // a specialty cooker already covers the plain pot it replaces
  if (found.some((e) => /Slow|Pressure|Rice cooker/.test(e.name)) && !/\b(saucepan|stove)/i.test(text)) return found.filter((e) => e.name !== 'Pot / saucepan');
  return found;
}
function equipmentCard(r) {
  const eq = recipeEquipment(r);
  if (!eq.length) return '';
  return `<div class="card"><h2>Equipment</h2><ul class="equip">${eq.map((e) => e.alt
    ? `<li><details><summary><b>${esc(e.name)}</b> <span class="muted">· no ${esc(e.name.split(' /')[0].toLowerCase())}?</span></summary><ul>${e.alt.map((a) => `<li>${esc(a)}</li>`).join('')}</ul></details></li>`
    : `<li>${esc(e.name)}</li>`).join('')}</ul></div>`;
}

// A food's icon (web/foodicons.js), or its first letter for what isn't food (paper towels).
const foodPic = (name) => FoodIcons.foodIcon(name) || `<span>${esc((name || '?').trim()[0] || '?')}</span>`;
// A small picture of one food on grocery, fridge and ingredient rows: the one uploaded for it (the server matches the
// name, 'White rice' -> rice), else its icon. Tapping it is how to upload one.
function ithumb(name, pid, tap = true, size = '') {
  const inner = pid ? `<img data-photo="${pid}" alt="">` : foodPic(name);
  return tap ? `<button type="button" class="ithumb ${size} ${pid ? '' : 'none'}" data-ipic="${esc(name)}" data-pid="${pid || ''}" aria-label="Picture of ${esc(name)}" title="Change picture">${inner}</button>`
    : `<span class="ithumb ${size} ${pid ? '' : 'none'}" aria-hidden="true">${inner}</span>`;
}
function ipicClick(e, from) {
  const b = e.target.closest('[data-ipic]'); if (!b) return false;
  itemPhotoSheet(b.dataset.ipic, from);
  return true;
}
// While a photo sheet is open, Ctrl+V with a picture on the clipboard (a screenshot, a copied image)
// uploads it like "Upload my own". The listener goes away once the sheet is closed.
const PASTE_HINT = matchMedia('(pointer: fine)').matches ? '<p class="muted" style="margin:0;font-size:.85rem">Or paste a picture with Ctrl+V.</p>' : '';
function onPasteImage(el, upload) {
  const h = (e) => {
    if (!el.isConnected) { document.removeEventListener('paste', h); return; }
    if (topLayer()?.el !== el) return; // another sheet is on top of it
    const item = [...(e.clipboardData?.items || [])].find((i) => i.kind === 'file' && i.type.startsWith('image/'));
    if (!item) return;
    e.preventDefault();
    const f = item.getAsFile();
    if (f) { toast('Uploading pasted picture...'); upload(f); }
  };
  document.addEventListener('paste', h);
}
const itemPicNote = (name) => `<p class="muted" id="ipnote" hidden style="margin:0;font-size:.85rem">Every "${esc(name)}" in the grocery list, kitchen and recipes uses this picture<span id="ipn"></span>. Tap ${icon('heart')} on your favourite.</p>`;
function itemPhotoSheet(name, from) {
  let changed = false;
  const s = sheet(`<h2>${esc(name)}</h2><div class="stack">
    <div id="ip" class="stack"></div>
    ${itemPicNote(name)}
    <div class="row"><label class="btn">${icon('upload')}Upload my own<input type="file" accept="image/*" hidden id="iu"></label></div>
    ${PASTE_HINT}
    <div class="row"><button class="btn danger" id="id">${icon('trash')}Remove</button><span class="spacer"></span><button class="btn" data-close>Close</button></div></div>`,
  { from, onClose: () => { if (changed) render(); } });
  itemPics(s, name, () => { changed = true; });
}

// The pictures of one food this household sees (GET /api/items/photos, the default first), in a sheet with #ip (the
// pictures, or the food's icon), itemPicNote, #iu (upload), #id (remove). The big one is the default
// or the one tapped in the strip; the hearts vote. A household's own picture is only its own, and its default; the ones
// everyone sees are the owner's to upload and remove. onChange runs after anything is saved.
function itemPics(s, name, onChange) {
  let list = [], sel = null, owner = false;
  const cur = () => list.find((x) => x.id === sel) || list[0] || null;
  const paint = () => {
    const box = $('#ip', s.el); if (!box) return;
    const c = cur();
    box.innerHTML = c ? `<img data-photo="${c.id}" alt="" class="ibig">${list.length > 1 || c.votes ? voteStrip(list, { sel: c.id, top: list[0].votes ? list[0].id : null }) : ''}${c.own && !c.shared ? '<p class="muted" style="margin:0">Your own picture: only your household sees it.</p>' : ''}`
      : `<div class="ibig iicon">${foodPic(name)}</div><p class="muted" style="margin:0">This is the built-in icon. Upload a picture to use that instead, wherever this food shows.</p>`;
    $('#ipnote', s.el).hidden = !c;
    $('#ipn', s.el).textContent = owner ? ', the one with the most votes' : ': your own if you add one, else the one with the most votes';
    $('#id', s.el).hidden = !(c && (c.can_change ?? (c.own || c.household_id == null)));
    hydratePhotos(box);
  };
  const load = async (show) => {
    try { list = await api(`/api/items/photos?name=${encodeURIComponent(name)}`, { nocache: true }); } catch (e) { fail(e); }
    if (show !== undefined) sel = show;
    paint();
  };
  const changed = async (show, msg) => {
    onChange(); await load(show);
    if (msg) toast(show && list[0] && list[0].id !== show ? `${msg}. Vote for it to make it the one everyone sees.` : msg, 3500);
  };
  $('#ip', s.el).onclick = async (e) => {
    const v = e.target.closest('[data-vote]'), f = e.target.closest('[data-vp]');
    if (v) { if (await castVote(list.find((x) => x.id === Number(v.dataset.vote)))) changed(); }
    else if (f) { sel = Number(f.dataset.vp); paint(); }
  };
  const upload = async (file) => {
    const fd = new FormData();
    fd.append('file', await shrinkImage(file)); fd.append('kind', 'personal'); fd.append('item', name);
    try { const x = await api('/api/photos', { method: 'POST', body: fd, timeout: 60000 }); await changed(x.id, x.shared === 0 ? 'Picture saved for your household' : 'Picture shared'); } catch (err) { fail(err); }
  };
  $('#iu', s.el).onchange = (e) => { const file = e.target.files[0]; if (file) upload(file); e.target.value = ''; };
  onPasteImage(s.el, upload);
  $('#id', s.el).onclick = async () => {
    const c = cur(); if (!c) return;
    try { await DEL(`/api/photos/${c.id}`); photoCache.delete(c.id); sel = null; await changed(undefined, 'Picture removed'); } catch (e) { fail(e); }
  };
  paint(); load();
  isOwner().then((yes) => { owner = yes; paint(); });
}

// ---- Photos from everyone: people share pictures of a recipe or a food and vote for their favourite
// (one each; voting for another moves it). The most-voted one is what everyone sees.
const voteN = (n) => `${n} vote${n === 1 ? '' : 's'}`;
function voteStrip(list, { sel = null, top = null, add = '' } = {}) {
  return `<div class="vstrip">${list.map((p) => `<figure class="vph ${p.id === top ? 'top' : ''} ${p.id === sel ? 'sel' : ''}" data-vp="${p.id}">
      <img data-photo="${p.id}" alt="${esc(p.caption || '')}" loading="lazy">${p.id === top ? `<span class="vtop" title="Most votes">${icon('crown')}</span>` : ''}
      ${p.votable ? `<button type="button" class="vote ${p.my_vote ? 'on' : ''}" data-vote="${p.id}" aria-pressed="${!!p.my_vote}" title="${p.my_vote ? 'Your favourite (tap to take back)' : 'Vote for this one'}">${icon('heart')}${p.votes || ''}</button>`
        : `<span class="vpriv" title="Only your household sees it">${icon('lock')}</span>`}</figure>`).join('')}${add}</div>`;
}
async function castVote(p) {
  if (!p) return false;
  if (!profileId()) { toast('Sign in to vote'); return false; }
  try {
    if (p.my_vote) await DEL(`/api/photos/${p.id}/vote`); else await POST(`/api/photos/${p.id}/vote`);
    toast(p.my_vote ? 'Vote taken back' : 'Voted for your favourite');
    return true;
  } catch (e) { fail(e); return false; }
}
// On a recipe page: its photos that everyone can see plus this household's own, most votes first.
function recipeVotes(r, cover) {
  const list = (r.photos || []).filter((p) => p.votable || p.own).sort((a, b) => b.votes - a.votes || (b.id === cover) - (a.id === cover));
  const top = list.find((p) => p.id === cover && p.votes) ? cover : null;
  return `<div class="card slim stack" id="rvotes"><div class="row" style="justify-content:space-between"><b>Photos from everyone</b>
      <span class="muted" style="font-size:.8rem">${list.some((p) => p.votable) ? `Tap ${icon('heart')} on your favourite: the most votes is the main photo` : 'Made this? Share how yours turned out'}</span></div>
    ${voteStrip(list, { top, add: `<label class="vph add" title="Share a photo of this recipe">${icon('camera')}<span>Share yours</span><input type="file" accept="image/*" hidden></label>` })}</div>`;
}
function wireVotes(box, r) {
  box.onclick = async (e) => {
    const v = e.target.closest('[data-vote]'), f = e.target.closest('[data-vp]');
    if (v) { e.preventDefault(); if (await castVote(r.photos.find((p) => p.id === Number(v.dataset.vote)))) render(); }
    else if (f) photoVoteSheet(r.photos.find((p) => p.id === Number(f.dataset.vp)), render, r);
  };
  $('input[type=file]', box).onchange = async (e) => {
    const file = e.target.files[0]; e.target.value = ''; if (!file) return;
    const fd = new FormData();
    fd.append('file', await shrinkImage(file)); fd.append('kind', 'personal'); fd.append('recipe_id', r.id); fd.append('shared', 'true');
    try { await api('/api/photos', { method: 'POST', body: fd, timeout: 60000 }); toast('Shared. Everyone can see it and vote now.', 3500); render(); } catch (err) { fail(err); }
  };
}
// One photo: who shared it, its votes; vote, or (this household's own) share / stop sharing / delete.
// On your own recipe (r.mine) you can also take anyone's photo off it.
function photoVoteSheet(p, onChange, r = null) {
  if (!p) return;
  const src = /^https?:/.test(p.source_url || '') ? `<a href="${esc(p.source_url)}" target="_blank" rel="noopener">${esc(p.caption || 'Photo source')}</a>` : esc(p.caption || '');
  const s = sheet(`<h2>${p.by ? `${esc(p.by)}’s photo` : /^ai:/.test(p.source_url || '') ? 'AI-generated' : p.source_url ? 'Found online' : 'Photo'}</h2><div class="stack">
    <img data-photo="${p.id}" alt="" class="bigphoto">
    ${src ? `<p class="muted" style="margin:0">${src}</p>` : ''}
    ${p.votable ? `<p style="margin:0"><b>${voteN(p.votes)}</b>${p.my_vote ? ' · your favourite' : ''}</p>`
      : '<p class="muted" style="margin:0">Only your household can see this one. Share it so everyone can see it and vote.</p>'}
    <div class="row">${p.own ? `<button class="btn danger" id="pv-del">${icon('trash')}Delete</button><button class="btn" id="pv-sh">${p.shared ? 'Stop sharing' : 'Share with everyone'}</button>`
      : r && r.mine ? `<button class="btn danger" id="pv-rm">${icon('trash')}Remove from recipe</button>` : ''}
      <span class="spacer"></span><button class="btn" data-close>Close</button>${p.votable ? `<button class="btn primary" id="pv-v">${icon('heart')}${p.my_vote ? 'Take back my vote' : 'Vote for this one'}</button>` : ''}</div></div>`);
  hydratePhotos(s.el);
  const done = (msg) => { toast(msg); s.close(); onChange(); };
  if ($('#pv-v', s.el)) $('#pv-v', s.el).onclick = async () => { if (await castVote(p)) { s.close(); onChange(); } };
  if ($('#pv-sh', s.el)) $('#pv-sh', s.el).onclick = async () => {
    try { await POST(`/api/photos/${p.id}/share`, { shared: !p.shared }); done(p.shared ? 'Only your household sees it now' : 'Shared with everyone'); } catch (e) { fail(e); }
  };
  if ($('#pv-del', s.el)) $('#pv-del', s.el).onclick = async () => {
    if (!(await confirmSheet(`Delete this photo${p.votes ? ` and its ${voteN(p.votes)}` : ''}?`, 'Delete'))) return;
    try { await DEL(`/api/photos/${p.id}`); photoCache.delete(p.id); done('Photo deleted'); } catch (e) { fail(e); }
  };
  if ($('#pv-rm', s.el)) $('#pv-rm', s.el).onclick = async () => {
    if (!(await confirmSheet(`Take this photo off ${r.title}${p.votes ? ` (its ${voteN(p.votes)} go too)` : ''}?`, 'Remove'))) return;
    try { await removeRecipePhoto(r, p); done('Photo removed from the recipe'); } catch (e) { fail(e); }
  };
}
// The recipe owner removing a photo: found-online ones are deleted, another household's only taken off the recipe.
function removeRecipePhoto(r, p) {
  photoCache.delete(p.id);
  return p.own || p.household_id == null ? DEL(`/api/photos/${p.id}`) : POST(`/api/recipes/${r.id}/photos/${p.id}/remove`);
}

// Tap an ingredient's picture slot on a recipe page: change the food's picture (saved at once, shown in
// place) and, on your own recipe, edit the amount, unit, name and prep (saved with Save).
function ingSheet(r, k) {
  const i = r.ingredients[k] && fixIng(r.ingredients[k]); if (!i) return;
  let changed = false;
  const name = i.item;
  const s = sheet(`<h2>${esc(name)}</h2><div class="stack">
    <div id="ip" class="stack"></div>
    ${itemPicNote(name)}
    <div class="row"><label class="btn">${icon('upload')}Upload my own<input type="file" accept="image/*" hidden id="iu"></label>
      <button class="btn danger" id="id">${icon('trash')}Remove</button></div>
    ${PASTE_HINT}
    <button class="btn" id="ifood" title="Package size, serving and nutrition of this food">${icon('edit')}Edit food details</button>
    ${r.mine ? `<div class="grid2"><label class="f"><span>Amount</span><input type="text" class="amt-n" id="iq" value="${esc(i.qty || '')}" placeholder="e.g. 1/2"></label>
      <label class="f"><span>Unit</span>${unitSelect(i.unit, { id: 'iun' })}</label></div>
      <label class="f"><span>Item</span><input type="text" id="ii" value="${esc(name)}"></label>
      <label class="f"><span>Prep / note</span><input type="text" id="ipr" value="${esc(i.prep || '')}" placeholder="e.g. chopped, optional"></label>`
    : '<p class="muted" style="margin:0;font-size:.85rem">This recipe isn\'t your household\'s. Use "Copy to edit" to change its ingredients.</p>'}
    <div class="row"><span class="spacer"></span><button class="btn" data-close>${r.mine ? 'Cancel' : 'Close'}</button>${r.mine ? `<button class="btn primary" id="is">${icon('check')}Save</button>` : ''}</div></div>`,
  { onClose: () => { if (changed) render(); } });
  itemPics(s, name, () => { changed = true; });
  // the food it is weighed against, as in Edit food; again after that changed something
  const say = () => rowDesc(s, name, { foods: api(`/api/foods/match?item=${encodeURIComponent(name)}&prep=${encodeURIComponent(i.prep || '')}&unit=${encodeURIComponent(i.unit || '')}`, { nocache: true }).then((x) => x.foods.slice(0, 1)) });
  say(); s.onBack = say;
  $('#ifood', s.el).onclick = () => foodSheet(i, r, s);
  if (r.mine) $('#is', s.el).onclick = async (e) => {
    const item = $('#ii', s.el).value.trim();
    if (!item) { toast('Give the ingredient a name'); $('#ii', s.el).focus(); return; }
    const ings = r.ingredients.map((x, n) => (n === k
      ? { ...x, qty: $('#iq', s.el).value.trim(), unit: unitFor($('#iun', s.el).value, $('#iq', s.el).value.trim()), item, prep: $('#ipr', s.el).value.trim() } : x));
    const b = e.currentTarget; b.disabled = true;
    try { await PUT(`/api/recipes/${r.id}`, { ingredients: ings }); changed = true; toast('Ingredient saved'); s.close(); }
    catch (err) { b.disabled = false; fail(err); }
  };
}

// Edit food: the catalog food an ingredient is weighed against (what the calorie estimate uses): name, package size
// (the 12 oz in the can), serving and nutrition per serving. A name with no catalog match starts a new food (the label
// endpoint). Foods are the household's own; changing a shared one (USDA) saves the household's own version of it, but
// the owner changes it for everyone. A recipe is weighed with the foods of the household it belongs to (`r`).
// Saving goes back to the ingredient it was opened from: its amount may be half typed.
async function foodSheet(ing, r, from) {
  let found, owner = false;
  try { ({ foods: found, keeper: owner } = await api(`/api/foods/match?item=${encodeURIComponent(ing.item)}&prep=${encodeURIComponent(ing.prep || '')}&unit=${encodeURIComponent(ing.unit || '')}`)); } catch (e) { return fail(e); }
  const nf = ([k, l, u]) => `<label class="f"><span>${l}${u ? ' ' + u : ''}</span><input type="number" inputmode="decimal" step="any" min="0" data-k="${k}"></label>`;
  const s = sheet(`<h2>Edit food</h2><div class="stack">
    <p class="muted" style="margin:0;font-size:.85rem" id="fd-note"></p>
    <label class="f" id="fd-pw" hidden><span>Which food</span><select id="fd-sel"></select></label>
    <label class="f"><span>Name</span><input type="text" id="fd-n"></label>
    <label class="f"><span>Description</span><textarea id="fd-d" class="descin" rows="2" maxlength="${RecipeParse.MAX_DESC}" placeholder="What it is and why you’d pick it"></textarea></label>
    <label class="f"><span>Package size</span><span id="fd-pk"></span></label>
    <small class="muted" id="fd-more" hidden></small>
    <div class="grid2"><label class="f"><span>Serving size</span><span id="fd-sv"></span></label>
      <label class="f"><span>Serving weight g</span><input type="number" inputmode="decimal" step="any" min="0" id="fd-g"></label></div>
    <b>Per serving</b>
    <div class="grid2 g4">${LABEL_FIELDS.map(nf).join('')}</div>
    <small class="muted" id="fd-who"></small>
    <small class="muted">The serving weight in grams is what lets the calorie estimate use these numbers.</small>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn primary" id="fd-s">Save</button></div></div>`, { from });
  const el = s.el;
  let cur = null, rest = [];
  const fill = (f) => {
    cur = f;
    $('#fd-note', el).textContent = f ? (f.source === 'usda' ? 'From the USDA food list.' : f.source === 'label' ? 'Saved from a label.' : f.shared ? 'From the food list.' : 'Your own food.')
      + ` Used by every recipe and list that matches "${ing.item}".` : `No food in the list matches "${ing.item}" yet. Fill this in to add it.`;
    $('#fd-who', el).textContent = (f && f.shared ? (owner ? 'Everyone uses this food: saving changes it for every household.' : 'Saving keeps your household\'s own version; other households don\'t see it.')
      : 'Only your household sees this food.') + (r && !r.mine ? ' This recipe\'s calories stay as they are, because another household added it: copy it to use your numbers.' : '');
    $('#fd-n', el).value = f ? f.name : ing.item;
    $('#fd-d', el).value = f?.description || '';
    const sizes = f && f.package ? f.package.split(/\s*·\s*/).filter(Boolean) : [];
    rest = sizes.slice(1);
    $('#fd-pk', el).innerHTML = pkgField(sizes[0] || '', { id: 'fd-p' });
    $('#fd-more', el).hidden = !rest.length;
    $('#fd-more', el).textContent = rest.length ? `Other sizes kept: ${rest.join(', ')}` : '';
    $('#fd-sv', el).innerHTML = amtField(f ? (f.serving || '').replace(/\s*\([\d.]+ g\)\s*$/, '') : '', { id: 'fd-sa' });
    $('#fd-g', el).value = f && f.serving_g != null ? f.serving_g : '';
    $$('[data-k]', el).forEach((i) => { i.value = f && f[i.dataset.k] != null ? f[i.dataset.k] : ''; });
  };
  if (found.length > 1) {
    $('#fd-pw', el).hidden = false;
    $('#fd-sel', el).innerHTML = found.map((f, n) => `<option value="${n}">${esc(f.name)}</option>`).join('');
    $('#fd-sel', el).onchange = (e) => fill(found[Number(e.target.value)]);
  }
  fill(found[0] || null);
  $('#fd-s', el).onclick = async (e) => {
    const name = $('#fd-n', el).value.trim();
    if (!name) { toast('Give the food a name'); $('#fd-n', el).focus(); return; }
    const body = { name, description: $('#fd-d', el).value.trim(), serving: amtValue($('#fd-sa', el)), serving_g: $('#fd-g', el).value.trim() || null,
      package: [pkgValue($('#fd-p', el)), ...rest].filter(Boolean).join(' · ') };
    $$('[data-k]', el).forEach((i) => { body[i.dataset.k] = i.value === '' ? null : Number(i.value); });
    const b = e.currentTarget; b.disabled = true;
    try {
      if (cur) await PUT(`/api/foods/${cur.id}`, body); else await POST('/api/foods/label', { ...body, brand: '' });
      s.leave(); toast(`Saved ${name}`); render();
    } catch (err) { b.disabled = false; fail(err); }
  };
}

// Tap the big photo on a recipe (or "Add a photo"): rename it, pick another of its photos,
// find one online, upload your own, or remove it.
function coverSheet(r, ph) {
  const others = r.photos.filter((x) => !ph || x.id !== ph.id);
  const preview = (id, caption) => `<img data-photo="${id}" alt="" style="border-radius:10px;max-height:40vh;object-fit:contain;margin:auto">
    <label class="f"><span>Caption</span><input type="text" id="cc" value="${esc(caption)}"></label>`;
  // "Find another online" only previews the new photo here; Save makes it the cover, Cancel throws it away.
  const found = []; let pick = null, keep = null;
  const s = sheet(`<h2>Recipe photo</h2><div class="stack">
    <div class="stack" id="cpv">${ph ? preview(ph.id, ph.caption) : '<p class="muted" style="margin:0">No photo yet.</p>'}</div>
    ${others.length ? `<div><div class="muted" style="margin-bottom:6px">Use another photo of this recipe</div><div class="pgrid">${others.map((x) => `<figure data-use="${x.id}"><img data-photo="${x.id}" alt=""></figure>`).join('')}</div></div>` : ''}
    <div class="row"><button class="btn" id="cf">${icon('image')}${ph ? 'Find another online' : 'Find one online'}</button>
      <label class="btn">${icon('upload')}Upload my own<input type="file" accept="image/*" hidden id="cu"></label></div>
    ${PASTE_HINT}
    <div class="row">${ph ? `<button class="btn danger" id="cd">${icon('trash')}Remove</button>` : ''}<span class="spacer"></span>
      <button class="btn" data-close id="ccx">${ph ? 'Cancel' : 'Close'}</button><button class="btn primary" id="ccs" ${ph ? '' : 'style="display:none"'}>Save</button></div></div>`,
  { wide: true, onClose: () => found.filter((id) => id !== keep).forEach((id) => DEL(`/api/photos/${id}`).catch(() => {})) });
  hydratePhotos(s.el);
  const setCover = async (id, msg) => {
    const res = await PUT(`/api/recipes/${r.id}`, { cover_photo_id: id });
    toast(res.cover_photo_id && res.cover_photo_id !== id ? 'Counted as your vote, but another photo still has more votes' : msg, 3500);
    s.close(); render();
  };
  $('#ccs', s.el).onclick = async () => {
    try {
      const caption = $('#cc', s.el).value;
      if (pick) {
        await PUT(`/api/photos/${pick}`, { caption }); keep = pick;
        if (ph && ph.source_url) { await DEL(`/api/photos/${ph.id}`).catch(() => {}); photoCache.delete(ph.id); } // drop the old automatic photo
        await setCover(pick, 'Photo changed');
      } else { await PUT(`/api/photos/${ph.id}`, { caption }); toast('Saved'); s.close(); render(); }
    } catch (e) { fail(e); }
  };
  $$('[data-use]', s.el).forEach((f) => f.onclick = async () => { try { await setCover(Number(f.dataset.use), 'Photo changed'); } catch (e) { fail(e); } });
  $('#cf', s.el).onclick = async (e) => {
    const b = e.currentTarget, label = ph || pick ? 'Find another online' : 'Find one online';
    b.disabled = true; b.lastChild.textContent = 'Looking...';
    try {
      const res = await api(`/api/recipes/${r.id}/find-photo`, { method: 'POST', body: {}, timeout: 90000 });
      if (!s.el.isConnected) { DEL(`/api/photos/${res.id}`).catch(() => {}); return; } // sheet closed while looking
      found.push(res.id); pick = res.id;
      $('#cpv', s.el).innerHTML = preview(res.id, res.caption || '');
      hydratePhotos($('#cpv', s.el));
      $('#ccs', s.el).style.display = ''; $('#ccx', s.el).textContent = 'Cancel';
      b.lastChild.textContent = 'Find another online';
    } catch (err) { b.lastChild.textContent = label; fail(err); }
    b.disabled = false;
  };
  const upload = async (file) => {
    const fd = new FormData();
    fd.append('file', await shrinkImage(file)); fd.append('kind', 'personal'); fd.append('caption', ''); fd.append('recipe_id', r.id); fd.append('shared', 'true');
    try { const up = await api('/api/photos', { method: 'POST', body: fd, timeout: 60000 }); await setCover(up.id, 'Photo uploaded'); } catch (err) { fail(err); }
  };
  $('#cu', s.el).onchange = (e) => { const file = e.target.files[0]; if (file) upload(file); };
  onPasteImage(s.el, upload);
  if ($('#cd', s.el)) $('#cd', s.el).onclick = async () => {
    try { await removeRecipePhoto(r, ph); toast('Photo removed'); s.close(); render(); } catch (e) { fail(e); }
  };
}

// The server skips what the fridge already has and lists only the rest.
function shopText(res) {
  const n = res.ids.length, k = res.from_fridge.length;
  return [n ? `${n} item${n === 1 ? '' : 's'} to the grocery list` : 'nothing to buy', k ? `${k} from the kitchen` : ''].filter(Boolean).join(', ');
}
const cap = (t) => t.replace(/^./, (c) => c.toUpperCase());
// '12 each' reads better as '12'.
const shortQty = (q) => String(q || '').replace(/(\d|[¼½¾⅓⅔]) each\b/g, '$1').trim();
async function addRecipeToGrocery(r, servings, mods) {
  try {
    const res = await POST(`/api/recipes/${r.id}/shop`, { servings, mods });
    toast(cap(shopText(res)), 6000, res.ids.length ? { label: 'Undo', run: () => undoGrocery(res) } : null, '#/grocery');
    return res;
  } catch (e) { fail(e); }
}
// Made it: the server takes what the meal used out of the fridge (pantry staples with no amount stay).
function madeToast(res) {
  if (res.already) return toast('Already marked as made');
  const undo = res.undo ? { label: 'Undo', run: async () => { try { await POST('/api/made/undo', { undo: res.undo }); toast('Put back'); render(); } catch (e) { fail(e); } } } : null;
  if (res.leftover) return toast(res.left ? `Ate it. ${res.left} left` : res.used.length ? 'Ate it. That was the last of it' : 'Ate it', 6000, undo, '#/fridge');
  const n = res.used.length;
  toast(n ? `Made it. Took ${n} item${n === 1 ? '' : 's'} out of the kitchen` : 'Made it. Nothing to take out of the kitchen', 6000,
    res.undo ? { label: 'Undo', run: async () => { try { await POST('/api/made/undo', { undo: res.undo }); toast('Put back'); render(); } catch (e) { fail(e); } } } : null, '#/fridge');
}
// Leftovers, every-day meals, drinks and plain notes are done in one tap. A meal that was cooked asks who ate it (whoAte).
const madeAtOnce = (x) => !!(x.leftover || x.repeat_id || !x.recipe_id || isDrink(x));
async function madePlan(x, from = null) {
  try {
    if (!madeAtOnce(x)) return await whoAte({ plan_id: x.id }, { slot: x.slot, from });
    const res = await POST(`/api/plan/${x.id}/made`); if (from) from.close(); madeToast(res); render();
  } catch (e) { fail(e); }
}
// Made it, and who ate it (GET and POST /api/made): what everybody had goes in their diary, except for people with the app,
// who get it offered (Log food, on top) and log it themselves. Guests only count. What is left goes in the kitchen as one
// meal. Alone, with one serving, there's nothing to ask. Nothing is marked as made before the button.
// q: { plan_id } or { recipe_id, servings }. more: what else goes along (mods, exact).
const madeKeys = {}; // one key per Made it, kept until the PC answers: tried again, it can't log or use anything twice
async function whoAte(q, { slot = '', more = {}, from = null } = {}) {
  const w = await api(`/api/made/who?${new URLSearchParams({ ...q, day: todayISO() })}`, { nocache: true });
  if (w.already) { if (from) from.close(); toast('Already marked as made'); return render(); }
  const made = w.servings, had0 = w.kept || 0, alone = w.people.length < 2, r2 = (v) => Math.round(v * 100) / 100;
  const what = JSON.stringify([q, w.date]), key = madeKeys[what] ||= [...crypto.getRandomValues(new Uint8Array(12))].map((b) => b.toString(16).padStart(2, '0')).join('');
  const n = Object.fromEntries(w.people.map((p) => [p.id, p.servings])), had = Object.fromEntries(w.people.map((p) => [p.id, p.logged || 0]));
  const more1 = (id) => Math.max(0, r2(n[id] - had[id])); // what isn't in their diary yet
  let guests = 0, kept = null, loc = 'fridge', stored = ''; // kept: the leftovers, once changed by hand
  const eaten = () => Object.values(n).reduce((a, b) => a + b, 0) + guests;
  const left = () => kept ?? Math.max(0, r2(made - had0 - eaten())); // had0: put in the kitchen with Keep some already
  const send = async (leftovers = {}) => {
    const a = await POST('/api/made', { key, ...q, ...more, date: todayISO(), slot, who: w.people.map((p) => ({ id: p.id, servings: more1(p.id) })), guests, leftovers });
    delete madeKeys[what];
    return a;
  };
  if (alone && made <= 1 && !had0) { const a = await send(); if (from) from.close(); madeSaid(a); return render(); }
  const row = (k, name, sub) => `<div class="whorow" data-w="${k}"><div class="grow"><b>${esc(name)}</b><div class="sub">${sub}</div></div><div class="stepper"><button type="button" data-d="-1" aria-label="Less for ${esc(name)}">−</button>${stepInp(`wa-${k}`, `Servings, ${esc(name)}`)}<button type="button" data-d="1" aria-label="More for ${esc(name)}">+</button></div></div>`;
  const under = (p) => { // what the number does: in whose diary it goes, or has gone already
    const to = p.me ? 'your diary' : p.app ? 'their diary' : `${esc(p.name)}'s diary`, x = more1(p.id);
    if (!had[p.id]) return p.app && !p.me ? 'Asked in the app' : `Goes in ${to}`;
    return !x ? `Already in ${to}` : p.app && !p.me ? `Asked for ${numText(x)} more in the app` : `${numText(x)} more goes in ${to}`;
  };
  const s = sheet(`<h2>Who ate it?</h2><p class="muted whotop">${esc(w.title)} · ${numText(made)} serving${made === 1 ? '' : 's'}${slot ? ` · ${esc(slot)}` : ''}${w.date !== todayISO() ? ` · ${fmtDay(w.date)}` : ''}</p>
    <div class="who">${w.people.map((p) => row(p.id, p.me ? 'You' : p.name, under(p))).join('')}${alone ? '' : row('g', 'Guests', 'Only counted')}</div>
    ${alone ? `<div style="margin-top:8px"><button type="button" class="btn sm" id="wa-g">${icon('plus')}Guests</button></div>` : ''}
    <div class="who" id="wa-lo">${row('l', 'Leftovers', had0 ? `${numText(had0)} kept already` : 'Go in your kitchen')}</div>
    <div class="stack" id="wa-kit"><div class="seg" id="wa-loc">${[['fridge', 'Fridge'], ['freezer', 'Freezer']].map(([k, l]) => `<button type="button" data-l="${k}">${l}</button>`).join('')}</div>
      <details class="mods"><summary><span class="grow"><b>How is it put away?</b> <span class="muted">(optional)</span></span>${icon('down')}</summary><div class="stack"><div class="seg wrap" id="wa-st">${Reheat.STORED.map(([k, l]) => `<button type="button" data-st="${k}">${l}</button>`).join('')}</div>
        <label class="f"><span>Description</span><input type="text" id="wa-d" placeholder="e.g. with a little sauce, no pasta"></label></div></details></div>
    <p class="banner" id="wa-say" role="status" hidden></p>
    <div class="row"><button type="button" class="btn sm" id="wa-plan">${icon('cal')}Save &amp; plan a day</button><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn primary" id="wa-go">Made it</button></div>`, { from, pid: 0 });
  const el = s.el, get = (k) => (k === 'g' ? guests : k === 'l' ? left() : n[k]);
  const set = (k, v) => { v = Math.max(0, r2(v)); if (k === 'g') guests = v; else if (k === 'l') kept = v; else n[k] = v; upd(k); };
  const shows = {};
  const wire = (box) => { const k = box.dataset.w, inp = $('input', box);
    shows[k] = typedStep(inp, () => get(k), (v) => set(k, v), 'input', true);
    box.onclick = (e) => { const b = e.target.closest('[data-d]'); if (!b) return; const v = get(k); // to the next half: 1.33 goes to 1½ or 1
      set(k, b.dataset.d > 0 ? Math.floor(v * 2 + 1.001) / 2 : Math.ceil(v * 2 - 1.001) / 2); shows[k](); }; };
  const upd = (typing) => {
    const all = r2(eaten() + left() + had0);
    if (typing !== 'l' && shows.l) shows.l();
    $('#wa-kit', el).hidden = $('#wa-plan', el).hidden = !left();
    $('#wa-say', el).hidden = all <= made + 0.01;
    $('#wa-say', el).textContent = `That's ${numText(all)} of the ${numText(made)} serving${made === 1 ? '' : 's'}.`;
    $$('#wa-loc [data-l]', el).forEach((b) => b.classList.toggle('on', b.dataset.l === loc));
    $$('.whorow', el).forEach((x) => x.classList.toggle('none', !get(x.dataset.w)));
    for (const p of w.people) if (had[p.id]) $(`[data-w="${p.id}"] .sub`, el).innerHTML = under(p);
  };
  $$('.whorow', el).forEach(wire); upd();
  if (alone) $('#wa-g', el).onclick = (e) => { e.target.closest('div').remove(); $('.who', el).insertAdjacentHTML('beforeend', row('g', 'Guests', 'Only counted')); wire($('[data-w="g"]', el)); set('g', 1); shows.g(); };
  $('#wa-loc', el).onclick = (e) => { const b = e.target.closest('[data-l]'); if (b) { loc = b.dataset.l; upd(); } };
  $('#wa-st', el).onclick = (e) => { const b = e.target.closest('[data-st]'); if (!b) return; stored = stored === b.dataset.st ? '' : b.dataset.st; $$('[data-st]', el).forEach((x) => x.classList.toggle('on', x.dataset.st === stored)); };
  const go = (plan) => once('who', async () => {
    try {
      const a = await send(left() ? { servings: left(), location: loc, stored, note: $('#wa-d', el).value.trim() } : {});
      s.close(); madeSaid(a); render();
      if (plan && a.left) planSheet({ date: addDays(todayISO(), 1), leftoverId: a.left.id });
    } catch (e) { fail(e); }
  });
  $('#wa-go', el).onclick = () => go(false);
  $('#wa-plan', el).onclick = () => go(true);
}
// What a Made it did, in the PC's words (a second try gets the first one's answer).
function madeSaid(a) {
  if (a.already) return toast('Already marked as made');
  const list = (l) => l.join(', ').replace(/, (?=[^,]*$)/, ' and '), me = a.logged.some((x) => x.me);
  const who = list([...(me ? ['you'] : []), ...a.logged.filter((x) => !x.me).map((x) => x.name)]);
  const did = [who && `logged for ${who}`, a.left && `${a.left.qty} in the ${a.left.location}`, a.used && `${a.used} item${a.used === 1 ? '' : 's'} out of the kitchen`].filter(Boolean);
  toast(`Made it${did.length ? `: ${did.join(', ')}` : ''}`, 7000, { label: 'Undo', run: async () => {
    try { const u = await POST('/api/made/undo', { undo: { made: a.id } }); toast(u.kept?.length ? `Put back, except ${list(u.kept)}: changed since` : 'Put back', u.kept?.length ? 6000 : 2400); refresh(); } catch (e) { fail(e); }
  } }, me ? diaryPage(a.date) : '#/fridge');
}
async function madeRecipe(r, servings, mods, from = null) {
  try {
    // Planned for today and not made yet: mark that one, so its set-aside fridge stock is what gets used.
    const today = await api(`/api/plan?start=${todayISO()}&end=${todayISO()}`, { nocache: true });
    const p = today.find((x) => x.recipe_id === r.id && !x.made_at && !x.leftover); // eating leftovers isn't cooking it
    // Changed by hand here: exactly these changes. Else a meal that was planned with changes keeps those.
    const more = !p ? { mods: modsOf(mods) } : state.cookTouched[r.id] ? { mods, exact: true } : modsEmpty(p.mods) ? { mods } : {};
    // Another number of servings set on the page than was planned: that is what was cooked.
    const other = p && state.recipeScale[r.id] && state.recipeScale[r.id] !== Number(p.servings);
    if (!isDrink(r) && !(p && p.repeat_id)) return await whoAte(p ? { plan_id: p.id, ...(other ? { servings } : {}) } : { recipe_id: r.id, servings }, { more, from,
      slot: p ? p.slot : cookSlotOf(r.id) || usualSlot(r, await lastSlots(profileId())) });
    const res = p ? await POST(`/api/plan/${p.id}/made`, more) : await POST(`/api/recipes/${r.id}/made`, { servings, mods });
    if (from) from.close();
    madeToast(res);
  } catch (e) { fail(e); }
}

// Take a meal off the plan. If it wasn't made, the server also takes back what it put on the grocery
// list (ticked items stay) and frees its kitchen set-asides. Asks first when items would come off,
// or always when ask is set.
async function unplanMeal(x, ask) {
  if (!x) return;
  if (x.repeat_id) return unplanRepeat(x);
  const n = x.made_at ? 0 : x.grocery_n || 0;
  const items = `${n} item${n === 1 ? '' : 's'}`;
  if ((ask || n) && !(await confirmSheet(`Take ${x.recipe_title || x.note || 'this'} off ${fmtDay(x.date)}'s plan?${n ? ` The ${items} it added to the grocery list ${n === 1 ? 'comes' : 'come'} off too.` : ''}`, 'Remove'))) return;
  try {
    const res = await DEL(`/api/plan/${x.id}`);
    const r = (res.removed || []).length, k = (res.reduced || []).length;
    toast(['Taken off the plan', r ? `${r} item${r === 1 ? '' : 's'} off the grocery list` : '', k ? `${k} with less to buy` : ''].filter(Boolean).join('. '));
    render();
  } catch (e) { fail(e); }
}

// An every-day meal: take off just this day, or stop it repeating (this day and the later ones go).
function unplanRepeat(x) {
  const t = esc(x.recipe_title || 'this meal');
  const s = sheet(`<h2>Take ${t} off the plan?</h2><div class="stack"><p class="muted">${t} is planned every day. Past days stay as they were.</p>
    <div class="row" style="flex-wrap:wrap"><span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn" id="ur-1">Just ${esc(fmtDay(x.date))}</button><button class="btn danger" id="ur-all">Stop every day</button></div></div>`);
  const go = async (stop) => {
    try {
      const res = await DEL(`/api/plan/${x.id}${stop ? '?stop=true' : ''}`); s.close();
      const r = (res.removed || []).length;
      toast(`${stop ? 'No longer every day' : 'Taken off ' + fmtDay(x.date)}${r ? `. ${r} item${r === 1 ? '' : 's'} off the grocery list` : ''}`);
      render();
    } catch (e) { fail(e); }
  };
  $('#ur-1', s.el).onclick = () => go(false);
  $('#ur-all', s.el).onclick = () => go(true);
}

async function undoGrocery(res) {
  try { await POST('/api/grocery/undo', { added: res.added || [], merged: res.merged || [] }); toast('Removed them again'); if (location.hash.startsWith('#/grocery')) render(); } catch (e) { fail(e); }
}

// Phone photos are huge; resize to 2000px JPEG before sending through the tunnel.
async function shrinkImage(file) {
  if (!/^image\/(jpeg|png|webp)$/.test(file.type) || file.size < 1.5e6) return file;
  try {
    const bmp = await createImageBitmap(file);
    const k = Math.min(1, 2000 / Math.max(bmp.width, bmp.height));
    const c = document.createElement('canvas'); c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
    const blob = await new Promise((res) => c.toBlob(res, 'image/jpeg', 0.86));
    return new File([blob], file.name.replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' });
  } catch { return file; }
}

// Units of measure: the same list as server/units.py, which cleans every amount the server stores.
// An amount is a number box + a unit dropdown (amtField), so only these units can be picked. A pack or piece
// size ("15 oz can", "4 oz each") is also a unit: the calorie estimate reads the weight in it.
const UNITS = ['tsp', 'tbsp', 'cup', 'fl oz', 'oz', 'lb', 'g', 'kg', 'ml', 'l', 'quart', 'pint', 'gallon',
  'can', 'jar', 'bottle', 'package', 'packet', 'bag', 'box', 'container', 'envelope',
  'bunch', 'head', 'clove', 'slice', 'piece', 'stick', 'sprig', 'stalk', 'ear', 'fillet', 'leaf', 'loaf',
  'strip', 'cube', 'scoop', 'serving', 'bowl', 'plate', 'pinch', 'dash', 'handful', 'small', 'medium', 'large', 'whole', 'each', 'to taste'];
const NO_PLURAL = new Set(['tsp', 'tbsp', 'fl oz', 'oz', 'lb', 'g', 'kg', 'ml', 'l', 'small', 'medium', 'large', 'whole', 'each', 'to taste']);
const IRREGULAR = { leaf: 'leaves', loaf: 'loaves', box: 'boxes', bunch: 'bunches', pinch: 'pinches', dash: 'dashes' };
const pluralUnit = (u) => IRREGULAR[u] || u + 's';
const UNIT_ALIAS = new Map();
UNITS.forEach((u) => { UNIT_ALIAS.set(u, u); if (!NO_PLURAL.has(u)) UNIT_ALIAS.set(pluralUnit(u), u); });
Object.entries({
  tsp: 'teaspoon teaspoons tsps ts', tbsp: 'tablespoon tablespoons tbsps tbs tbl tbls tblsp', cup: 'c',
  'fl oz': 'floz fluid_ounce fluid_ounces fl_ounce fl_ounces', oz: 'ounce ounces ozs', lb: 'lbs pound pounds',
  g: 'gram grams gr grs gm gms', kg: 'kgs kilo kilos kilogram kilograms', ml: 'mls milliliter milliliters millilitre millilitres',
  l: 'liter liters litre litres ltr', quart: 'qt qts', pint: 'pt pts', gallon: 'gal gals', package: 'pkg pkgs pk pack packs',
  piece: 'pc pcs', each: 'ea ct count', small: 'sm', medium: 'med md', large: 'lg lrg', clove: 'garlic_clove garlic_cloves', 'to taste': 'to_taste',
}).forEach(([u, ws]) => ws.split(' ').forEach((w) => UNIT_ALIAS.set(w.replace(/_/g, ' '), u)));
const CONTAINERS = ['can', 'jar', 'bottle', 'package', 'packet', 'bag', 'box', 'container', 'carton', 'tub', 'pouch'];
const UFRAC = { '½': '1/2', '⅓': '1/3', '⅔': '2/3', '¼': '1/4', '¾': '3/4', '⅕': '1/5', '⅛': '1/8', '⅜': '3/8', '⅝': '5/8', '⅞': '7/8', '⅙': '1/6', '⅚': '5/6' };
const NUMRE = String.raw`(?:\d+\s+\d+/\d+|\d+/\d+|\d*\.\d+|\d+)`;
const QTYRE = String.raw`${NUMRE}(?:\s*(?:-|–|to)\s*${NUMRE})?`;
const WT = String.raw`fl\.?\s*oz|oz|ounces?|lbs?|pounds?|g|grams?|kg|ml|l`;
const SIZED_RE = new RegExp(String.raw`^(\d+(?:\.\d+)?|\d+/\d+)\s*-?\s*(${WT})\.?(?:\s+(${CONTAINERS.join('|')}|each)(?:e?s)?)?$`, 'i');
const HAS_WT = new RegExp(String.raw`\d\s*-?\s*(?:${WT})\b`, 'i');
const fixFracs = (t) => String(t ?? '').replace(/(\d)\s*([½⅓⅔¼¾⅕⅛⅜⅝⅞⅙⅚])/g, (_, d, f) => `${d} ${UFRAC[f]}`).replace(/[½⅓⅔¼¾⅕⅛⅜⅝⅞⅙⅚]/g, (f) => UFRAC[f]).replace(/⁄/g, '/');
// 'half a bag' -> '1/2 bag', 'two cans' -> '2 cans' (only at the start, followed by more words)
const WORD_NUMS = [[String.raw`a\s+dozen|dozen`, '12'], [String.raw`half\s+(?:of\s+)?an?`, '1/2'], ['half', '1/2'], [String.raw`(?:a\s+)?quarter\s+(?:of\s+)?an?`, '1/4'], ['an?', 'a'], ['one', '1'], ['two', '2'],
  ['three', '3'], ['four', '4'], ['five', '5'], ['six', '6'], ['seven', '7'], ['eight', '8'], ['nine', '9'], ['ten', '10']];
function wordNum(t) { for (const [p, n] of WORD_NUMS) { const m = t.match(new RegExp(`^(?:${p})\\s+(?=\\S)`, 'i')); if (m) { const rest = t.slice(m[0].length); if (n === 'a' && !(canonUnit(rest.split(/\s+/)[0]) || sizedUnit(rest.split(/\s+/)[0]))) return t; return (n === 'a' ? '1' : n) + ' ' + rest; } } return t; }
// 'Tablespoons' -> 'tbsp', 'cans' -> 'can'; '' if it isn't a unit the app knows
function canonUnit(w) { return UNIT_ALIAS.get(String(w || '').toLowerCase().replace(/\./g, '').replace(/\s+/g, ' ').trim()) || ''; }
// '15-ounce can' -> '15 oz can', '4-ounce' -> '4 oz each'; '' if it isn't a size. bare=false: '16 oz' alone is an amount.
function sizedUnit(t, bare = true) {
  const m = String(t || '').replace(/[()]/g, '').trim().match(SIZED_RE);
  if (!m || (!bare && !m[3])) return '';
  return `${m[1]} ${canonUnit(m[2]) || m[2].toLowerCase()} ${(m[3] || 'each').toLowerCase()}`;
}
const isSized = (u) => !!u && !UNITS.includes(u) && sizedUnit(u) === u;
const lastNum = (q) => { const m = String(q || '').match(new RegExp(`(${NUMRE})\\s*$`)); if (!m) return null; const t = m[1].trim().split(/\s+/); return t.reduce((s, x) => s + (x.includes('/') ? x.split('/')[0] / x.split('/')[1] : +x), 0); };
// the unit as written after this amount: 2 cups, 1 cup, 2 tsp
function unitFor(u, qty) { if (!u || NO_PLURAL.has(u) || !UNITS.includes(u)) return u; const n = lastNum(qty); return n != null && n > 1 ? pluralUnit(u) : u; }
// the dropdown's value for a stored unit ('cups' -> 'cup')
const unitKey = (u) => canonUnit(u) || (isSized(u) ? u : '');
function unitWords(rest, extra) {
  rest = rest.trim(); if (!rest) return '';
  const s = sizedUnit(rest); if (s) return s;
  const c = canonUnit(rest); if (c) return c;
  const w = rest.split(/\s+/);
  for (const n of [2, 1]) if (w.length > n) { const k = canonUnit(w.slice(0, n).join(' ')); if (k) { extra.push(w.slice(n).join(' ')); return k; } }
  if (w.length > 1 && canonUnit(w[w.length - 1]) && !HAS_WT.test(rest)) { extra.push(w.slice(0, -1).join(' ')); return canonUnit(w[w.length - 1]); }
  extra.push(rest); return '';
}
const fmtFrac = (x) => { const whole = Math.floor(x), fr = x - whole; const [, s] = [[0, ''], [0.125, '1/8'], [0.25, '1/4'], [1 / 3, '1/3'], [0.375, '3/8'], [0.5, '1/2'], [0.625, '5/8'], [2 / 3, '2/3'], [0.75, '3/4'], [0.875, '7/8'], [1, '+1']].reduce((b, v) => (Math.abs(fr - v[0]) < Math.abs(fr - b[0]) ? v : b)); return s === '+1' ? String(whole + 1) : [whole || '', s].filter(Boolean).join(' ') || '0'; };
// Clean up a loosely typed or saved amount ("2 tsp" in the amount box, "12 ounce cup" as the unit): the number
// stays in qty, a known unit goes in unit, anything else is returned in prep so nothing is lost. Same as units.norm_ing.
function fixIng(i) {
  const extra = [];
  let q = wordNum(fixFracs(i.qty).trim()), u = fixFracs(i.unit).trim(), u1 = '';
  for (const part of [q, u]) if (!sizedUnit(part)) for (const m of part.matchAll(/\(([^)]*)\)/g)) if (m[1].trim()) extra.push(m[1].trim());
  if (!sizedUnit(q)) q = q.replace(/\([^)]*\)/g, ' ');
  if (!sizedUnit(u)) u = u.replace(/\([^)]*\)/g, ' ');
  if (q.includes(',')) { const k = q.indexOf(','); if (q.slice(k + 1).trim()) extra.push(q.slice(k + 1).trim()); q = q.slice(0, k); }
  if (u.includes(',')) { const k = u.indexOf(','); if (u.slice(k + 1).trim()) extra.push(u.slice(k + 1).trim()); u = u.slice(0, k); }
  q = q.trim(); u = u.replace(/\s+/g, ' ').trim();
  if (q && !u && sizedUnit(q, false)) { u = q; q = ''; }
  const m = q.match(new RegExp(`^(${QTYRE})\\s*(.*)$`, 'i'));
  if (m) {
    q = m[1].replace(/\s+/g, ' ').trim().replace(/\s*(?:–|to|-)\s*/gi, '-');
    let rest = m[2].trim();
    const mx = rest.match(new RegExp(`^[×x*]\\s*(${QTYRE})\\s*(.*)$`));
    const after = rest.replace(/^[×x*]\s*/, '');
    if (mx && sizedUnit(after)) rest = after;
    else if (mx && !/[-–]|to/.test(q + mx[1])) {
      const inner = [], ui = unitWords(mx[2], inner), a = lastNum(q), b = lastNum(mx[1]);
      if (a != null && b != null) { q = fmtFrac(a * b); rest = ''; u1 = ui; extra.push(...inner); } else rest = after;
    } else if (/^[×x*]\s*\d/.test(rest)) rest = after;
    if (rest) u1 = unitWords(rest, extra);
  } else if (q) { u1 = unitWords(q, extra); q = ''; }
  const u2 = u ? unitWords(u, extra) : '';
  if (u1 && u2 && u1 !== u2) extra.push(u1);
  const notes = [...(i.prep ? [i.prep] : []), ...extra.map((x) => x.replace(/^[\s,;]+|[\s,;]+$/g, '')).filter((x) => x && !String(i.prep || '').toLowerCase().includes(x.toLowerCase()))];
  const prep = notes.filter((x, n, a) => a.findIndex((y) => y.toLowerCase() === x.toLowerCase()) === n).join(', ');
  return { ...i, qty: q, unit: unitFor(u2 || u1, q), ...(prep || 'prep' in i ? { prep } : {}) };
}
// A grocery / kitchen amount: one qty + unit; extra words come back separately (the server puts them in the note).
function amtParse(t) {
  t = String(t || '').trim();
  if (t.includes(' + ')) return { qty: '', unit: '', extra: '', compound: t };
  const f = fixIng({ qty: t, unit: '', prep: '' });
  return { qty: f.qty, unit: f.unit, extra: f.prep };
}
const amtJoin = (qty, unit) => { const q = String(qty || '').trim(), u = unitFor(unit || '', qty); return q && /^\d/.test(u) ? `${q} × ${u}` : [q, u].filter(Boolean).join(' '); };
const AZ = (a, b) => a.localeCompare(b, undefined, { sensitivity: 'base' });
function unitSelect(cur, { cls = '', id = '', label = 'Unit', blank = 'no unit' } = {}) {
  const k = unitKey(cur || '');
  const list = [...(isSized(k) ? [...UNITS, k] : UNITS)].sort(AZ);
  return `<select class="${cls}" ${id ? `id="${id}"` : ''} aria-label="${esc(label)}"><option value="">${esc(blank)}</option>${list.map((u) => `<option value="${esc(u)}" ${u === k ? 'selected' : ''}>${esc(u)}</option>`).join('')}</select>`;
}
// Left untouched, the field sends back what was saved (a merged "1/2 tsp + 2 cups" stays whole).
const amtField = (text, { id = '', cls = '' } = {}) => {
  const a = amtParse(text);
  const hint = a.compound ? `Now ${a.compound}. Fill in to replace it.` : a.extra ? `Also: ${a.extra} (kept as a note)` : '';
  return `<span class="amt ${cls}" ${id ? `id="${id}"` : ''} data-o="${esc(text || '')}" data-p="${esc(a.qty + '|' + unitKey(a.unit))}"><input type="text" class="amt-n" placeholder="Qty" aria-label="Amount" value="${esc(a.qty)}">${unitSelect(a.unit, { cls: 'amt-u' })}${hint ? `<small class="muted amt-x">${esc(hint)}</small>` : ''}</span>`;
};
const amtParts = (w) => { const qty = $('.amt-n', w).value.trim(); return { qty, unit: unitFor($('.amt-u', w).value, qty) }; };
const amtValue = (w) => {
  const qty = $('.amt-n', w).value.trim(), u = $('.amt-u', w).value;
  return w.dataset.o != null && `${qty}|${u}` === w.dataset.p ? w.dataset.o : amtJoin(qty, u);
};
// A package size: number + weight/volume + what it comes in ('15 oz can'); the estimate reads the weight.
const PKG_UNITS = ['oz', 'fl oz', 'lb', 'g', 'kg', 'ml', 'l'];
const pkgField = (text, { id = '' } = {}) => {
  const m = (sizedUnit(text) || '').match(/^(\S+) (fl oz|\S+) (\S+)$/) || [];
  const [n, u, c] = [m[1] || '', m[2] || 'oz', m[3] && m[3] !== 'each' ? m[3] : ''];
  return `<span class="amt pkg" ${id ? `id="${id}"` : ''}><input type="text" class="amt-n" placeholder="Size" aria-label="Package size" value="${esc(n)}"><select class="pk-u" aria-label="Package unit">${[...PKG_UNITS].sort(AZ).map((x) => `<option ${x === u ? 'selected' : ''}>${x}</option>`).join('')}</select><select class="pk-c" aria-label="Comes in"><option value="">–</option>${[...CONTAINERS].sort(AZ).map((x) => `<option ${x === c ? 'selected' : ''}>${x}</option>`).join('')}</select>${text && !m[1] ? `<small class="muted amt-x">Was "${esc(text)}"</small>` : ''}</span>`;
};
const pkgValue = (w) => { const n = $('.amt-n', w).value.trim(); return n ? [n, $('.pk-u', w).value, $('.pk-c', w).value].filter(Boolean).join(' ') : ''; };
// numbers, fractions, decimals and ranges only in an amount box
document.addEventListener('input', (e) => { const i = e.target.closest?.('.amt-n'); if (i) { const v = i.value.replace(/[^\d./\s-]/g, ''); if (v !== i.value) i.value = v; } });
const TIME_OPTS = [5, 10, 15, 20, 25, 30, 40, 45, 60, 75, 90, 120, 180, 240, 360, 480];
const TAG_IDEAS = ['quick', 'high protein', 'healthy', 'vegetarian', 'vegan', 'gluten free', 'dairy free', 'low carb', 'kid friendly',
  'spicy', 'one pot', 'sheet pan', 'slow cooker', 'freezer friendly', 'comfort food', 'budget', 'date night', 'crowd pleaser'];
const minsLabel = (n) => (n < 60 ? `${n} min` : `${Math.floor(n / 60)} h${n % 60 ? ` ${n % 60} min` : ''}`);

// A dropdown with an "Other…" choice that turns into a text box in place (like the quantity sheet);
// clearing the box brings the list back. opts: values or [value, label]. The current value is always
// offered, so an unusual unit ("24oz Can") or time survives a save untouched.
function pickOrType(opts, cur, { cls = '', name = '', blank = null, type = 'text', placeholder = '', label = '', other = true } = {}) {
  cur = cur == null ? '' : String(cur);
  const list = opts.map((o) => (Array.isArray(o) ? o.map(String) : [String(o), String(o)]));
  if (cur && !list.some(([v]) => v === cur)) list.push([cur, cur]);
  return `<span class="pot ${cls}"><select ${name ? `name="${name}"` : ''} ${label ? `aria-label="${esc(label)}"` : ''}>${blank != null ? `<option value="">${esc(blank)}</option>` : ''}${list.map(([v, l]) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(l)}</option>`).join('')}${other ? '<option value="__other">Other…</option>' : ''}</select><input type="${type}" ${type === 'number' ? 'inputmode="decimal"' : ''} placeholder="${esc(placeholder)}" hidden></span>`;
}
const potValue = (w) => { const s = $('select', w), i = $('input', w); return s.hidden ? i.value.trim() : (s.value === '__other' ? '' : s.value); };
function bindPickOrType(root) {
  // remember the choice before Other… so tapping away from an empty box puts it back
  const keep = (e) => { const s = e.target.closest('.pot > select'); if (s && s.value !== '__other') s.dataset.prev = s.value; };
  root.addEventListener('focusin', keep); root.addEventListener('pointerdown', keep);
  root.addEventListener('change', (e) => {
    const s = e.target.closest('.pot > select'); if (!s) return;
    if (s.value !== '__other') { s.dataset.prev = s.value; return; }
    const i = s.nextElementSibling; s.hidden = true; i.hidden = false; i.value = ''; i.focus();
  });
  root.addEventListener('focusout', (e) => {
    const i = e.target.closest('.pot > input'); if (!i || i.value.trim()) return;
    const s = i.previousElementSibling; i.hidden = true; s.hidden = false; s.value = s.dataset.prev ?? (s.options[0].value === '__other' ? '' : s.options[0].value);
    s.dispatchEvent(new Event('change', { bubbles: true }));
  });
}

// Drag a row by its handle to move it. Pointer events, so it works with a finger on a phone as well as
// a mouse; the page scrolls when the row is dragged near the top or bottom. Arrow keys on a focused
// handle move it one place.
function sortable(list, rowSel, onMove) {
  const rows = () => [...list.children].filter((c) => c.matches(rowSel));
  list.addEventListener('pointerdown', (e) => {
    const h = e.target.closest('.handle'); if (!h || !list.contains(h) || e.button > 0) return;
    const row = h.closest(rowSel); if (!row) return;
    e.preventDefault();
    // Moving the row in the page drops pointer capture, so follow this pointer on the whole document.
    const pid = e.pointerId;
    row.classList.add('dragging'); list.classList.add('sorting');
    let y = e.clientY, raf = 0;
    const place = () => {
      const before = rows().find((c) => c !== row && y < c.getBoundingClientRect().top + c.getBoundingClientRect().height / 2);
      if (before) { if (row.nextElementSibling !== before) list.insertBefore(row, before); }
      else if (rows().pop() !== row) rows().pop().after(row);
    };
    const tick = () => {
      const edge = 90, bottom = innerHeight - (matchMedia('(min-width: 900px)').matches ? 70 : 150);
      if (y < edge) scrollBy(0, -Math.ceil((edge - y) / 6)); else if (y > bottom) scrollBy(0, Math.ceil((y - bottom) / 6));
      place(); raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    const move = (ev) => { if (ev.pointerId === pid) { y = ev.clientY; ev.preventDefault(); } };
    const up = (ev) => {
      if (ev.pointerId !== pid) return;
      cancelAnimationFrame(raf); row.classList.remove('dragging'); list.classList.remove('sorting');
      document.removeEventListener('pointermove', move); document.removeEventListener('pointerup', up); document.removeEventListener('pointercancel', up);
      if (onMove) onMove();
    };
    document.addEventListener('pointermove', move, { passive: false }); document.addEventListener('pointerup', up); document.addEventListener('pointercancel', up);
  });
  list.addEventListener('keydown', (e) => {
    const h = e.target.closest('.handle'); if (!h || !['ArrowUp', 'ArrowDown'].includes(e.key)) return;
    const row = h.closest(rowSel); e.preventDefault();
    if (e.key === 'ArrowUp' && row.previousElementSibling) row.previousElementSibling.before(row);
    if (e.key === 'ArrowDown' && row.nextElementSibling) row.nextElementSibling.after(row);
    h.focus(); if (onMove) onMove();
  });
}
const HANDLE = '<button type="button" class="handle" aria-label="Drag to move (or use the arrow keys)" title="Drag to move"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="6" r="1.6"/><circle cx="15" cy="6" r="1.6"/><circle cx="9" cy="12" r="1.6"/><circle cx="15" cy="12" r="1.6"/><circle cx="9" cy="18" r="1.6"/><circle cx="15" cy="18" r="1.6"/></svg></button>';

// The editor's per-step media button and sheet. A picture or clip is uploaded when picked (kind 'step',
// so it never becomes a cover or a gallery photo) and joins the step on Save; unused ones are swept.
function stepMediaLabel(s) {
  if (s.video_url) return `${icon('play')}<span>Video</span>`;
  if (s.photo_id) return isClip(s) ? `${icon('play')}<span>Clip</span>` : `<img class="sthumb" data-photo="${s.photo_id}" alt=""><span>Picture</span>`;
  if (s._img) return `<img class="sthumb" src="${esc(s._img)}" referrerpolicy="no-referrer" alt=""><span>Picture</span>`;
  return `${icon('image')}<span>Picture</span>`;
}
function stepMediaSheet(row) {
  const d = row.dataset;
  let cur = { photo_id: Number(d.pid) || null, media_type: d.mt, _img: d.img, video_url: d.vurl };
  const uploaded = []; let kept = Number(d.pid) || null;
  const prev = () => (cur.photo_id ? mediaHTML({ ...cur, video_url: '' }) : cur._img ? `<img src="${esc(cur._img)}" referrerpolicy="no-referrer" alt="">` : '<span class="muted">No picture yet</span>');
  const s = sheet(`<h2>Step picture or video</h2>
    <p class="muted" style="margin-top:0">${esc($('textarea', row).value.trim().slice(0, 140)) || 'This step'}</p>
    <div class="smprev" id="smp">${prev()}</div>
    <div class="row"><label class="btn" id="smpick">${icon('camera')}Photo or short clip<input type="file" accept="image/*,video/*" hidden></label><button type="button" class="btn ghost" id="smrm" ${cur.photo_id || cur._img ? '' : 'hidden'}>${icon('trash')}Remove picture</button></div>
    <label class="f" style="margin-top:12px"><span>Or a video link</span><input type="url" id="smurl" placeholder="YouTube link or a video file link" value="${esc(cur.video_url)}"></label>
    <small class="muted">A link shows instead of the picture. To play only part of it: YouTube links can have <b>&t=1m20s&end=95</b>, other links can end in <b>#t=20,35</b> (seconds).</small>
    <div class="row end" style="margin-top:10px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="smok">Done</button></div>`,
  { onClose: () => uploaded.filter((id) => id !== kept).forEach((id) => DEL(`/api/photos/${id}`).catch(() => {})) });
  const show = () => { $('#smp', s.el).innerHTML = prev(); $('#smrm', s.el).hidden = !(cur.photo_id || cur._img); hydrateMedia($('#smp', s.el)); };
  hydrateMedia($('#smp', s.el));
  $('#smpick input', s.el).onchange = async (e) => {
    let file = e.target.files[0]; if (!file) return;
    const vid = /^video\//.test(file.type);
    if (vid && file.size > 60 * 1024 * 1024) { toast('That clip is too big (60 MB max). Keep it under a minute.', 5000); return; }
    $('#smp', s.el).innerHTML = '<span class="spinner"></span>';
    try {
      if (!vid) file = await shrinkImage(file);
      const fd = new FormData(); fd.append('file', file); fd.append('kind', 'step');
      const up = await api('/api/photos', { method: 'POST', body: fd, timeout: vid ? 300000 : 60000 });
      uploaded.push(up.id);
      cur = { ...cur, photo_id: up.id, media_type: file.type, _img: '' };
    } catch (err) { fail(err); }
    show();
  };
  $('#smrm', s.el).onclick = () => { cur = { ...cur, photo_id: null, media_type: '', _img: '' }; show(); };
  $('#smok', s.el).onclick = () => {
    const url = $('#smurl', s.el).value.trim();
    if (url && !isHttp(url)) { toast('A video link starts with https://'); return; }
    cur.video_url = url; kept = cur.photo_id;
    Object.assign(d, { pid: cur.photo_id || '', mt: cur.media_type || '', img: cur._img || '', vurl: url });
    $('[data-media]', row).innerHTML = stepMediaLabel(cur); hydratePhotos(row);
    s.close();
  };
}

// Server import (strings) or pasted text -> the editor's recipe shape. Steps' sections from the
// page (HowToSection) aren't stored; ingredient groups become section headings. Long steps are cut into short ones, with
// the picture and video on the first (RecipeParse.splitDraft).
function draftRecipe(d) {
  const ings = (d.ingredients || []).map((x) => fixIng(typeof x === 'string' ? RecipeParse.parseIngLine(x) : x)).filter((i) => i.item);
  return { ...d, category: d.category || 'Mains', servings: d.servings || 4, ingredients: ings, video_url: d.video || '',
    // _img: the page's step picture, downloaded onto the step after Save
    steps: RecipeParse.splitDraft(d.steps).filter((s) => s.text).map((s) => ({ text: s.text, phase: '', _img: s.image || '', video_url: s.video || '' })) };
}

// To the editor for a new recipe, with what is known already (used once): title, url (read it there), draft (read already),
// file (a picture for the cover), paste (open the box for its text), plan: { date } = go on to Plan it once it's saved, and
// kitchen = offer to put it in the kitchen then (something you made).
async function newRecipe(known = {}) {
  const there = location.hash === '#/recipe/new', any = Object.values(known).some(Boolean);
  if (there && state.editing && (!any || !(await confirmSheet('Replace the recipe you are writing now?', 'Replace')))) return;
  state.newRecipe = known;
  if (there) render(); else location.hash = '#/recipe/new';
}
// + > Recipe, and Add on an empty Recipes list or search (with the name typed): from a link, a picture or written.
function addRecipeSheet({ title = '', from = null } = {}) {
  const s = sheet(`<h2>Add recipe</h2>${title ? `<p class="muted lwhen">${esc(title)}</p>` : ''}
    <div class="tiles">${tile('ar-link', 'Link', 'link', 'food')}${tile('ar-cam', 'Picture', 'camera', 'recipe')}${tile('ar-write', 'Write it', 'edit')}</div>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button></div>`, { from });
  $('#ar-link', s.el).onclick = () => linkSheet({ title, from: s });
  $('#ar-cam', s.el).onclick = () => pickPhoto(false).then((file) => { if (file) recipeFromPhoto(file, { title, from: s }); });
  $('#ar-write', s.el).onclick = () => { s.close(); newRecipe({ title }); };
}
// A recipe page's address: the PC reads the page, then the editor opens with it to check over and save.
function linkSheet({ title = '', file = null, plan = null, from = null } = {}) {
  const s = sheet(`<h2>Paste a link</h2><form id="lk-f"><div class="searchbox">${icon('link')}<input type="url" id="lk" inputmode="url" enterkeyhint="go" autocomplete="off" placeholder="A recipe page" aria-label="Recipe link"></div></form>
    <p class="muted" id="lk-no" style="margin:12px 0 0" hidden></p>
    <div class="row"><button type="button" class="btn sm" id="lk-text" hidden>${icon('copy')}Paste its text instead</button><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn primary" id="lk-go">Get recipe</button></div>`, { from });
  const inp = $('#lk', s.el), go = $('#lk-go', s.el);
  const known = (x) => { s.close(); newRecipe({ title, file, plan, shot: file && s.shot, ...x }); };
  const read = async () => {
    let url = inp.value.trim();
    if (!url) return inp.focus();
    if (!/^https?:\/\//i.test(url)) url = 'https://' + url;
    go.disabled = true; go.innerHTML = '<span class="spinner sm"></span>Reading…'; $('#lk-no', s.el).hidden = true;
    try {
      const d = await api('/api/recipes/import', { method: 'POST', body: { url }, timeout: 45000 });
      if (s.open) known({ draft: { ...draftRecipe(d), _image: d.image, _site: d.site }, file: d.image ? null : file });
    } catch (e) {
      if (!s.open) return;
      go.disabled = false; go.textContent = 'Get recipe';
      $('#lk-no', s.el).textContent = e.message; $('#lk-no', s.el).hidden = $('#lk-text', s.el).hidden = false;
    }
  };
  go.onclick = () => once('link', read);
  $('#lk-f', s.el).onsubmit = (e) => { e.preventDefault(); go.click(); };
  $('#lk-text', s.el).onclick = () => known({ paste: true });
}
// A picture of a dish, to find its recipe (from Recipe and Plan a meal). Where the scan is on for this device it names
// the dish, else the person types it. Either way "Which one?" opens, with the picture kept for a recipe written there.
async function recipeFromPhoto(file, { title = '', date, from = null } = {}) {
  const p = newShot(file, { day: date }), blob = await shotSmall(p);
  const which = (q, first, to) => pickRecipe({ title: 'Which one?', q, first, photo: blob, date, from: to, shot: p });
  if (!canScan() || !(await scanNotice())) return which(title, null, from);
  readPhoto(p, 'meal', from, (res, to) => {
    const meal = isMeal(res) && res.meal;
    if (!meal) toast('No meal found in that photo. Type its name.', 4000);
    which(meal ? meal.recipe_title || meal.description || '' : title, meal && meal.recipe_id, to);
  }, (e, to) => which(title, null, to));
}
// The recipes a name could mean, best first: the same name, all its words in the title (or the title's in it), then half
// or more of the words. strict: only the first two kinds, as a search box finds them.
function recipeMatches(name, recipes, strict = false) {
  const q = squash(name), words = new Set(foodWords(name));
  if (!q) return [...recipes];
  const score = (r) => {
    const t = squash(r.title);
    if (t === q) return 4;
    if (titleHas(r.title, name)) return 3;
    if (strict) return 0;
    if (t.length > 3 && titleHas(name, r.title)) return 2;
    const both = foodWords(r.title), n = both.filter((w) => words.has(w)).length;
    return both.length && n / Math.max(both.length, words.size) >= 0.5 ? 1 + n / both.length / 2 : 0;
  };
  return recipes.map((r) => [score(r), r]).filter(([k]) => k).sort((a, b) => b[0] - a[0]).map(([, r]) => r);
}
// Pick a recipe to plan (+ > Plan a meal, Add on a day), or the one a picture shows ("Which one?": photo, with the name
// already in the search; first: the recipe the scan recognised). pick(recipe, sheet) gets the choice; without it, Plan it opens.
function pickRecipe({ title = 'Plan a meal', q = '', first = null, photo = null, date = todayISO(), from = null, pick, shot } = {}) {
  const url = photo ? URL.createObjectURL(photo) : '';
  const s = sheet(`<div class="planhead">${url ? `<img class="qpic lg" src="${url}" alt="Your picture">` : ''}<h2 class="grow">${esc(title)}</h2>${url ? elseBtn(shot, from) : newChip()}</div>
    ${searchBox('pr-q', 'Search', q, !url)}
    <div class="qrows" id="pr-l"><p class="muted"><span class="spinner"></span></p></div>
    <div class="row"><button type="button" class="btn sm qx" id="pr-link">${icon('link')}Link</button><button type="button" class="btn sm qx" id="pr-write">${icon('edit')}Write it</button>${url ? '' : `<button type="button" class="btn sm qx" id="pr-ready">${icon('box')}Ready to eat</button>`}<button type="button" class="btn" data-close>Cancel</button></div>`,
  { from, shot, pid: 0, onClose: () => url && URL.revokeObjectURL(url) });
  elseWire(s, shot);
  const box = $('#pr-q', s.el), list = $('#pr-l', s.el), plan = pick ? null : { date };
  let all = null, guess = !!q; // guess: the name came with the picture, so near ones count too
  const draw = () => {
    if (!all) return;
    const t = box.value.trim();
    let xs = !t && state.tryNew && !url ? mainsFirst(all.filter((r) => !r.times)) : recipeMatches(t, all, !guess);
    if (t && !xs.length) xs = recipeMatches(t, all);
    if (guess && first) xs = [...xs.filter((r) => r.id === first), ...xs.filter((r) => r.id !== first)];
    list.innerHTML = xs.slice(0, 50).map((r) => qrow(`data-r="${r.id}"`, recipePic(r), r.title,
      [capFirst(haveText(r)), r.last_eaten ? 'had ' + fmtDay(r.last_eaten, { month: 'short', day: 'numeric' }) : r.mine ? 'Your recipes' : r.library ? 'Starter library' : ''].filter(Boolean).join(' · '), GO)).join('')
      || `<p class="muted">${!all.length ? 'No recipes yet. Add one from a link, or write it.' : t ? 'No match. Add it from a link, or write it.' : 'Nothing new left to try.'}</p>`;
    hydratePhotos(list);
  };
  // What there is food for comes first (/api/ideas); whose recipe it is comes from the recipe list.
  Promise.all([GET('/api/ideas?limit=-1'), GET('/api/recipes').catch(() => [])]).then(([ideas, rs]) => {
    const by = new Map(rs.map((r) => [r.id, r]));
    all = ideas.map((r) => ({ ...r, mine: (by.get(r.id) || {}).mine, library: (by.get(r.id) || {}).library }));
    draw();
  }).catch((e) => { list.innerHTML = `<p class="muted">${esc(e.message)}.</p>`; });
  box.oninput = () => { guess = false; draw(); };
  list.onclick = (e) => {
    const b = e.target.closest('[data-r]'); if (!b) return;
    const r = all.find((x) => x.id === Number(b.dataset.r));
    if (pick) pick(r, s); else planSheet({ date, recipe: r, from: s });
  };
  if ($('[data-cam]', s.el)) $('[data-cam]', s.el).onclick = () => pickPhoto(false).then((file) => { if (file) recipeFromPhoto(file, { date, from: s }); });
  $('#pr-link', s.el).onclick = () => linkSheet({ title: box.value.trim(), file: photo, plan, from: s });
  $('#pr-write', s.el).onclick = () => { const t = capFirst(box.value.trim()); s.close(); newRecipe({ title: t, file: photo, plan, shot: photo && s.shot }); };
  if ($('#pr-ready', s.el)) $('#pr-ready', s.el).onclick = () => planReady({ date, from: s });
  if ($('[data-trynew]', s.el)) $('[data-trynew]', s.el).onclick = (e) => {
    state.tryNew = !state.tryNew; ideaDeck.start = 0;
    e.currentTarget.classList.toggle('on', state.tryNew); e.currentTarget.setAttribute('aria-pressed', String(state.tryNew));
    draw();
  };
  return s;
}

// The editor. Everything is on one page in cards; ingredients are one readable line each (tap to
// change), with section headings as rows of their own, and rows and steps move by dragging.
function recipeEditor(main, r, opts = {}) {
  state.editing = true;
  const isNew = !r || !r.id;
  r = r || { title: opts.title || '', category: 'Mains', servings: 4, ingredients: [], steps: [], notes: '', tags: '', source: '', _file: opts.file || null };
  const calc = r.calc || {};
  r = { ...r, ingredients: r.ingredients.map(fixIng) };
  const ingSum = (i) => `${ithumb(i.item, i.photo_id, false, 'sm')}<span class="isum-t">${i.is_alt ? '<i class="or">or</i> ' : ''}${i.qty || i.unit ? `<b>${esc(amtJoin(i.qty, i.unit))}</b> ` : ''}${esc(i.item || 'New ingredient')}${i.prep ? `<span class="muted">, ${esc(i.prep)}</span>` : ''}${i.variety ? ` <span class="tag kind">${esc(i.variety)}</span>` : ''}</span>`;
  const kindList = (item) => { const v = Varieties.find(item || ''); return v ? 'vk-' + v.group.key.replace(/ /g, '-') : ''; };
  const isOil = (item) => /\boils?\s*$/i.test(ingKey(item || ''));
  const ingRow = (i = {}, open = false) => `<div class="irow${open ? ' open' : ''}" data-pid="${i.photo_id || ''}">${HANDLE}
    <div class="isum" role="button" tabindex="0" aria-expanded="${open}" title="Tap to change">${ingSum(i)}</div>
    <button type="button" class="btn sm icon ghost" data-rm title="Remove" aria-label="Remove">${icon('x')}</button>
    <div class="iedit">
      <label class="f a"><span>Amount</span><input type="text" class="q amt-n" placeholder="1 1/2" value="${esc(i.qty)}"></label>
      <label class="f b"><span>Unit</span>${unitSelect(i.unit, { cls: 'u-sel' })}</label>
      <label class="f c"><span>Ingredient</span><input type="text" class="i" placeholder="e.g. Chicken breast" value="${esc(i.item)}"></label>
      <label class="f d" ${kindList(i.item) || i.variety ? '' : 'hidden'}><span>Kind (recommended)</span><input type="text" class="v" placeholder="any" value="${esc(i.variety)}" ${kindList(i.item) ? `list="${kindList(i.item)}"` : ''}></label>
      <label class="f e"><span>Prep</span><input type="text" class="p" placeholder="chopped, drained..." value="${esc(i.prep)}"></label>
      <div class="f k" ${isOil(i.item) || i.eaten ? '' : 'hidden'}><span>Amount eaten <small class="muted">(for calories)</small></span>${amtField(i.eaten, { cls: 'ea' })}<small class="muted">Leave empty to count it all, or 1 tbsp a serving when it's oil for frying. 0 = none.</small></div>
      <label class="row g" style="gap:8px"><input type="checkbox" class="alt" ${i.is_alt ? 'checked' : ''}> Substitute for the one above (“or”)</label>
      <div class="row end h"><button type="button" class="btn sm" data-done>${icon('check')}Done</button></div>
    </div></div>`;
  const secRow = (name = '') => `<div class="secrow">${HANDLE}<input type="text" class="sname" placeholder="Section heading, e.g. Sauce (blank = no section)" value="${esc(name)}" aria-label="Section heading"><button type="button" class="btn sm icon ghost" data-rm title="Remove heading" aria-label="Remove heading">${icon('x')}</button></div>`;
  let ingHTML = '', sec = '';
  for (const i of r.ingredients) {
    if ((i.section || '') !== sec) { sec = i.section || ''; ingHTML += secRow(sec); }
    ingHTML += ingRow(i);
  }
  const phaseSel = (ph) => `<select class="ph" aria-label="Part of the recipe"><option value="">Auto</option>${PHASES.map(([k, l]) => `<option value="${k}" ${ph === k ? 'selected' : ''}>${l}</option>`).join('')}</select>`;
  const stepRow = (s = {}) => `<div class="srow" data-pid="${s.photo_id || ''}" data-mt="${esc(s.media_type || '')}" data-img="${esc(s._img || '')}" data-vurl="${esc(s.video_url || '')}">${HANDLE}<span class="snum"></span><textarea rows="1" placeholder="What to do">${esc(s.text)}</textarea><div class="slong"><span>This step is long.</span><button type="button" class="btn sm" data-split>Split it</button></div><div class="sctl">${phaseSel(s.phase)}<button type="button" class="btn sm ghost smedia" data-media>${stepMediaLabel(s)}</button><button type="button" class="btn sm icon ghost" data-rm title="Remove step" aria-label="Remove step">${icon('x')}</button></div></div>`;
  const cats = [...new Set([...CATEGORIES, ...(state.catNames || []), r.category].filter(Boolean))];
  const timeOpts = (cur) => [...new Set([...TIME_OPTS, ...(Number(cur) > 0 ? [Number(cur)] : [])])].sort((a, b) => a - b).map((n) => [n, minsLabel(n)]); // a saved 1515 is listed as 25 h 15 min
  const tags = (r.tags || '').split(',').map((t) => t.trim()).filter(Boolean);
  const typedNut = ['kcal_per_serving', 'protein_g', 'carbs_g', 'fat_g', 'sugar_g', 'added_sugar_g'].some((k) => r[k] != null && r[k] !== '');
  const nutField = (name, label, ck) => `<label class="f"><span>${label}</span><input type="number" inputmode="decimal" name="${name}" value="${esc(r[name])}" placeholder="${calc[ck] != null ? '~' + round(calc[ck]) + ' est.' : ''}"></label>`;
  // The cover: a photo picked here (uploaded on Save), else the recipe's own cover, else the imported page's picture.
  const curCover = (r.photos || []).find((x) => x.id === r.cover_photo_id) || (r.photos || [])[0];
  const coverSrc = r._file ? `<img src="${URL.createObjectURL(r._file)}" alt="">` : curCover ? `<img data-photo="${curCover.id}" alt="">`
    : r._image ? `<img src="${esc(r._image)}" alt="" referrerpolicy="no-referrer">` : '';
  const importCard = `<details class="card import" ${isNew && !opts.imported ? 'open' : ''}><summary><span class="imp-ic">${icon('spark')}</span><span><b>${isNew ? 'Start from a link' : 'Fill in from a link or text'}</b><small class="muted">Paste a recipe page and it fills everything in</small></span></summary>
      <div class="stack" style="margin-top:12px"><div class="row imp-row"><input type="url" id="imp-url" placeholder="https://… a recipe page" inputmode="url" enterkeyhint="go"><button type="button" class="btn primary" id="imp-go">Import</button></div>
      <div class="row"><button type="button" class="btn sm" id="imp-text">${icon('copy')}Paste the recipe text</button><small class="muted">for sites that block it, a message or a cookbook</small></div></div></details>`;
  main.innerHTML = topbar(isNew ? 'New recipe' : 'Edit recipe') + `
    <form id="ed" class="stack editor" autocomplete="off">
      ${opts.imported ? `<div class="banner imp-done">${r._image ? `<img src="${esc(r._image)}" alt="" referrerpolicy="no-referrer">` : icon('spark')}<div class="grow"><b>Imported${r._site ? ' from ' + esc(r._site) : ''}.</b> Check it over, then Save.${r._image && !r._file ? '<span class="ph-note"> The photo comes too.</span>' : ''}</div></div>` : ''}
      ${importCard}
      <div class="card stack">
        <div class="ed-head"><label class="ed-photo" title="${coverSrc ? 'Change photo' : 'Add a photo'}">${coverSrc}<span class="ed-photo-l">${icon('camera')}<small>${coverSrc ? '' : 'Add photo'}</small></span><input type="file" id="ed-file" accept="image/*" hidden></label>
        <input type="text" name="title" class="title-in" required placeholder="Recipe name" value="${esc(r.title)}" aria-label="Title"></div>
        <label class="f"><span>Description</span><textarea name="description" class="descin" rows="2" maxlength="${RecipeParse.MAX_DESC}" placeholder="What it is and why you’d pick it">${esc(r.description)}</textarea></label>
        <div class="grid3">
          <label class="f"><span>Category</span>${pickOrType(cats, r.category, { name: 'category', placeholder: 'New category' })}</label>
          <div class="f"><span>Servings</span><div class="stepper wide"><button type="button" data-sv="-1" aria-label="Fewer">−</button><input type="number" name="servings" step="0.5" min="0.5" value="${esc(r.servings)}" aria-label="Servings"><button type="button" data-sv="1" aria-label="More">+</button></div></div>
          <label class="f"><span>Serving size</span>${amtField(r.serving_size, { id: 'r-ss' })}</label>
          <label class="f"><span>Prep time</span>${pickOrType(timeOpts(r.prep_min), r.prep_min, { cls: 'tm', name: 'prep_min', blank: '–', type: 'number', placeholder: 'minutes' })}</label>
          <label class="f"><span>Cook time</span>${pickOrType(timeOpts(r.cook_min), r.cook_min, { cls: 'tm', name: 'cook_min', blank: '–', type: 'number', placeholder: 'minutes' })}</label>
          <div class="f"><span>Total</span><div class="total" id="tot"></div></div>
        </div>
        <div class="f"><span>Good for <small class="muted">any that fit, or none</small></span><div class="chips wrap" id="ed-good">${GOOD_FOR.map((m) => `<button type="button" class="chip ${catClass(m)} ${goodFor(r).includes(m) ? 'on' : ''}" data-g="${m}" aria-pressed="${goodFor(r).includes(m)}"><i class="cdot"></i>${m}</button>`).join('')}</div></div>
        <div class="f"><span>Tags</span><div class="tagbox" id="tagbox">${tags.map((t) => `<span class="tchip" data-t="${esc(t)}">${esc(t)}<button type="button" aria-label="Remove ${esc(t)}">${icon('x')}</button></span>`).join('')}<input type="text" id="tagin" list="tag-ideas" placeholder="Add a tag" enterkeyhint="done"></div>
          <div class="chips wrap" id="tagideas"></div></div>
        <datalist id="tag-ideas">${[...new Set([...(state.allTags || []), ...TAG_IDEAS])].map((t) => `<option value="${esc(t)}">`).join('')}</datalist>
        <label class="switch"><input type="checkbox" name="meal_prep" ${r.meal_prep ? 'checked' : ''}><i></i><span>Good for meal prep <small class="muted">keeps well, batch-friendly</small></span></label>
      </div>
      <details class="card nut" ${typedNut ? 'open' : ''}><summary><b>Nutrition per serving</b> <small class="muted" id="nutsum"></small></summary>
        <p class="muted" style="margin:10px 0">Optional. Leave a box empty and it's worked out from the ingredients${calc.kcal != null ? ` (about ${round(calc.kcal)} kcal now)` : ''}.</p>
        <div class="grid2 g4">${nutField('kcal_per_serving', 'Calories', 'kcal')}${nutField('protein_g', 'Protein g', 'protein_g')}${nutField('carbs_g', 'Carbs g', 'carbs_g')}${nutField('fat_g', 'Fat g', 'fat_g')}${nutField('sugar_g', 'Sugar g', 'sugar_g')}${nutField('added_sugar_g', 'Added sugar g', 'added_sugar_g')}</div></details>
      ${Varieties.GROUPS.map((g) => `<datalist id="vk-${g.key.replace(/ /g, '-')}">${g.kinds.map((x) => `<option value="${esc(x)}">`).join('')}</datalist>`).join('')}
      <div class="card"><div class="section-title" style="margin-top:0"><h2>Ingredients</h2><small class="muted" id="ingn"></small></div>
        <div id="ings" class="sortlist">${ingHTML}</div>
        <div class="quick"><input type="text" id="qadd" placeholder="Add: 2 cups flour, sifted" enterkeyhint="enter" aria-label="Add an ingredient"><button type="button" class="btn primary icon" id="qadd-go" aria-label="Add ingredient">${icon('plus')}</button></div>
        <div class="row" style="margin-top:8px"><button type="button" class="btn sm ghost" id="addsec">${icon('plus')}Section heading</button><button type="button" class="btn sm ghost" id="pastei">${icon('copy')}Paste a list</button><button type="button" class="btn sm ghost" id="lblscan" title="Photo of a package's Nutrition Facts">${icon('camera')}Scan a label</button><small class="muted grow hint-drag">Drag ⠿ to reorder · tap a row to change it</small></div></div>
      <div class="card"><div class="section-title" style="margin-top:0"><h2>Steps</h2><small class="muted" id="stepn"></small></div>
        <div id="steps" class="sortlist">${r.steps.map(stepRow).join('')}</div>
        <div class="quick"><textarea id="sadd" rows="1" placeholder="Add a step" aria-label="Add a step"></textarea><button type="button" class="btn primary icon" id="sadd-go" aria-label="Add step">${icon('plus')}</button></div></div>
      <div class="card stack"><label class="f"><span>Notes</span><textarea name="notes" placeholder="Tips, swaps, how it freezes...">${esc(r.notes)}</textarea></label>
        <label class="f"><span>Leftovers: reheat &amp; serve</span><textarea name="reheat" rows="2" placeholder="e.g. Freeze without the pasta; cook fresh spaghetti while it heats">${esc(r.reheat || '')}</textarea><small class="muted">Shown with the thaw and reheat steps when you plan leftovers.</small></label>
        <label class="f"><span>Source (link or where it came from)</span><input type="text" name="source" value="${esc(r.source)}"></label>
        <label class="f"><span>Recipe video (link, optional)</span><input type="url" name="video_url" placeholder="YouTube or video link: cook mode offers it on steps without their own" value="${esc(r.video_url)}"></label></div>
      ${r.id ? `<div class="row"><button type="button" class="btn danger" id="del">${icon('trash')}Delete recipe</button></div>` : ''}
      <div class="savebar"><button class="btn primary" type="submit">Save recipe</button><a class="btn" href="${r.id ? '#/recipe/' + r.id : '#/recipes'}">Cancel</a></div>
    </form>`;
  const form = $('#ed'), ings = $('#ings'), steps = $('#steps');
  bindPickOrType(form);
  hydratePhotos($('.ed-photo', form));
  if (r.id) $('#ed-file')._find = () => foundFile(() => api(`/api/recipes/${r.id}/find-photo`, { method: 'POST', body: {}, timeout: 90000 }));
  $('#ed-file').onchange = (e) => {
    const file = e.target.files[0]; if (!file) return;
    if (!file.type.startsWith('image/')) { toast('That isn’t a picture'); return; }
    r._file = file;
    const box = $('.ed-photo', form);
    $('img', box)?.remove();
    box.insertAdjacentHTML('afterbegin', `<img src="${URL.createObjectURL(file)}" alt="">`);
    $('small', box).textContent = ''; box.title = 'Change photo';
    $('.imp-done .ph-note')?.remove();
  };

  // ---- basics: servings stepper, total time, tags
  form.addEventListener('click', (e) => {
    const b = e.target.closest('[data-sv]'); if (!b) return;
    const inp = form.elements.servings, v = Number(inp.value) || 0, d = Number(b.dataset.sv);
    inp.value = Math.max(0.5, d > 0 ? (v >= 2 ? v + 1 : v + 0.5) : (v > 2 ? v - 1 : v - 0.5));
  });
  const total = () => { const t = (Number(potValue($('.pot:has([name=prep_min])', form))) || 0) + (Number(potValue($('.pot:has([name=cook_min])', form))) || 0); $('#tot').textContent = t ? minsLabel(t) : '–'; };
  form.addEventListener('change', total); form.addEventListener('input', (e) => { if (e.target.closest('.tm')) total(); }); total();
  $('#ed-good').onclick = (e) => {
    const b = e.target.closest('[data-g]'); if (b) b.setAttribute('aria-pressed', String(b.classList.toggle('on')));
  };
  const tagbox = $('#tagbox'), tagin = $('#tagin');
  const curTags = () => $$('.tchip', tagbox).map((c) => c.dataset.t);
  const drawIdeas = () => { const have = new Set(curTags().map((t) => t.toLowerCase())); $('#tagideas').innerHTML = TAG_IDEAS.filter((t) => !have.has(t)).slice(0, 6).map((t) => `<button type="button" class="chip sm" data-addtag="${esc(t)}">+ ${esc(t)}</button>`).join(''); };
  const addTag = (t) => {
    t = t.replace(/,/g, ' ').trim().toLowerCase(); if (!t || curTags().some((x) => x.toLowerCase() === t)) return;
    tagin.insertAdjacentHTML('beforebegin', `<span class="tchip" data-t="${esc(t)}">${esc(t)}<button type="button" aria-label="Remove ${esc(t)}">${icon('x')}</button></span>`); drawIdeas();
  };
  tagin.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); addTag(tagin.value); tagin.value = ''; }
    else if (e.key === 'Backspace' && !tagin.value) { const last = $$('.tchip', tagbox).pop(); if (last) { last.remove(); drawIdeas(); } }
  });
  tagin.addEventListener('change', () => { if (tagin.value.trim()) { addTag(tagin.value); tagin.value = ''; } }); // picked from the list
  tagbox.addEventListener('click', (e) => { const x = e.target.closest('.tchip button'); if (x) { x.parentElement.remove(); drawIdeas(); } else if (e.target === tagbox) tagin.focus(); });
  $('#tagideas').addEventListener('click', (e) => { const b = e.target.closest('[data-addtag]'); if (b) addTag(b.dataset.addtag); });
  drawIdeas();
  const nutSum = () => { const f = form.elements, v = [['kcal_per_serving', ' kcal'], ['protein_g', ' g protein'], ['carbs_g', ' g carbs'], ['fat_g', ' g fat'], ['sugar_g', ' g sugar'], ['added_sugar_g', ' g added sugar']].filter(([k]) => f[k].value).map(([k, u]) => f[k].value + u); $('#nutsum').textContent = v.length ? v.join(' · ') : (calc.kcal != null ? `estimated ~${round(calc.kcal)} kcal` : 'estimated from the ingredients'); };
  $('.nut').addEventListener('input', nutSum); nutSum();

  // ---- ingredients
  const counts = () => {
    const n = $$('.irow', ings).length, m = $$('.srow', steps).length;
    $('#ingn').textContent = n ? `${n} item${n === 1 ? '' : 's'}` : ''; $('#stepn').textContent = m ? `${m} step${m === 1 ? '' : 's'}` : '';
    $$('.srow', steps).forEach((row, k) => { $('.snum', row).textContent = k + 1; });
    const firstIng = $('.irow', ings); $$('.irow .alt', ings).forEach((c) => { c.disabled = c.closest('.irow') === firstIng; });
  };
  const rowData = (row) => ({ qty: $('.q', row).value.trim(), unit: unitFor($('.u-sel', row).value, $('.q', row).value.trim()), item: $('.i', row).value.trim(), prep: $('.p', row).value.trim(), variety: $('.v', row).value.trim(), eaten: $('.ea .amt-n', row).value.trim() ? amtValue($('.ea', row)) : '', is_alt: $('.alt', row).checked, photo_id: Number(row.dataset.pid) || null });
  const refresh = (row) => { $('.isum', row).innerHTML = ingSum(rowData(row)); hydratePhotos($('.isum', row)); };
  const openRow = (row, on = !row.classList.contains('open')) => {
    $$('.irow.open', ings).forEach((x) => { if (x !== row) { x.classList.remove('open'); $('.isum', x).setAttribute('aria-expanded', 'false'); } });
    row.classList.toggle('open', on); $('.isum', row).setAttribute('aria-expanded', String(on));
    if (on) { const i = $('.i', row); if (!i.value) i.focus(); }
  };
  ings.addEventListener('click', (e) => {
    const sum = e.target.closest('.isum'); if (sum) return openRow(sum.closest('.irow'));
    const done = e.target.closest('[data-done]'); if (done) { const row = done.closest('.irow'); refresh(row); openRow(row, false); }
  });
  ings.addEventListener('keydown', (e) => { const sum = e.target.closest('.isum'); if (sum && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); openRow(sum.closest('.irow')); } });
  ings.addEventListener('input', (e) => {
    const row = e.target.closest('.irow'); if (!row) return;
    if (e.target.matches('input.i')) { // the Kind box shows for items that have kinds (apples, pasta sauce...)
      const k = kindList(e.target.value), v = $('.v', row);
      v.closest('label').hidden = !k && !v.value.trim(); if (k) v.setAttribute('list', k);
      $('.f.k', row).hidden = !isOil(e.target.value) && !$('.ea .amt-n', row).value.trim();
    }
    refresh(row);
  });
  ings.addEventListener('change', (e) => { const row = e.target.closest('.irow'); if (row) refresh(row); });
  // Ingredient names suggest catalog foods; picking one just fills the name (qty/unit have their own fields).
  ings.addEventListener('focusin', (e) => { if (e.target.matches('input.i')) foodSuggest(e.target, (f) => { e.target.value = shortFood(f); e.target.dispatchEvent(new Event('input', { bubbles: true })); }); });
  sortable(ings, '.irow, .secrow', counts);
  const addLines = (text) => {
    const lines = String(text).split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    let section = null;
    for (const l of lines) {
      if (/:$/.test(l) && !/\d/.test(l)) { ings.insertAdjacentHTML('beforeend', secRow(l.replace(/:$/, '').replace(/^for the\s+/i, '').replace(/^./, (c) => c.toUpperCase()))); section = true; continue; }
      const p = fixIng(RecipeParse.parseIngLine(l)); if (p.item) ings.insertAdjacentHTML('beforeend', ingRow(p));
    }
    hydratePhotos(ings); counts();
    return section;
  };
  const qadd = $('#qadd');
  const addIng = (p) => {
    p = fixIng(p);
    ings.insertAdjacentHTML('beforeend', ingRow(p, !p.qty && !p.unit));
    const row = $('.irow:last-child', ings); hydratePhotos(row); counts();
    if (row.classList.contains('open')) $('.q', row).focus(); else qadd.focus();
  };
  // Type "2 cups flo" and the dropdown searches for "flo"; picking keeps the amount and prep typed.
  foodSuggest(qadd, (f) => { const p = RecipeParse.parseIngLine(qadd.value); qadd.value = ''; addIng({ ...p, item: shortFood(f) }); },
    { query: (t) => RecipeParse.parseIngLine(t).item || t });
  $('#lblscan').onclick = () => {
    const p = qadd.value.trim() ? RecipeParse.parseIngLine(qadd.value) : {};
    labelFood({ name: p.item || '', ...(({ qty, unit }) => ({ qty, unit }))(fixIng(p)) }, (ing) => {
      // The read runs in the background: the editor may be gone by then (the food is already on the food list)
      if (!qadd.isConnected) return toast(`Saved ${ing.item} to the food list. Add it from a recipe.`, 4000);
      qadd.value = ''; addIng(ing);
    });
  };
  const quickAdd = () => { if (!qadd.value.trim()) return; addLines(qadd.value); qadd.value = ''; qadd.focus(); };
  qadd.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); quickAdd(); } });
  qadd.addEventListener('paste', (e) => { const t = e.clipboardData.getData('text'); if (/\n/.test(t.trim())) { e.preventDefault(); addLines(t); toast('Added the pasted list'); } });
  $('#qadd-go').onclick = quickAdd;
  $('#addsec').onclick = () => { ings.insertAdjacentHTML('beforeend', secRow()); $('.secrow:last-child .sname', ings).focus(); counts(); };
  $('#pastei').onclick = () => {
    const s = sheet(`<h2>Paste ingredients</h2><p class="muted">One per line, like "2 cups flour, sifted". A line ending in ":" starts a section.</p><textarea id="pt" style="min-height:200px"></textarea><div class="row end" style="margin-top:10px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Add</button></div>`);
    $('#ok', s.el).onclick = () => { addLines($('#pt', s.el).value); s.close(); };
  };

  // ---- steps
  const grow = (ta) => { ta.style.height = 'auto'; ta.style.height = ta.scrollHeight + 2 + 'px'; };
  // The first option shows what the guess is right now, updated as steps are typed or moved.
  const autoLabels = () => { let prev = ''; $$('.srow', steps).forEach((row) => { const sel = $('.ph', row), g = guessPhase($('textarea', row).value, prev); prev = sel.value || g; sel.options[0].textContent = PHASES.find(([k]) => k === g)[1]; }); };
  // A step over the limit says so; Split it cuts it as an import does, when there is a safe place to cut.
  const markLong = (row) => {
    const t = $('textarea', row).value, long = RecipeParse.countWords(t) > RecipeParse.MAX_WORDS;
    row.classList.toggle('long', long);
    if (long) $('[data-split]', row).hidden = RecipeParse.splitStep(t).length < 2;
  };
  steps.addEventListener('input', (e) => { if (e.target.matches('textarea')) { grow(e.target); markLong(e.target.closest('.srow')); } autoLabels(); });
  steps.addEventListener('change', autoLabels);
  sortable(steps, '.srow', () => { counts(); autoLabels(); });
  // The row itself becomes the first part, so its picture and video stay where they were.
  const splitRow = (row) => {
    const ta = $('textarea', row), [first, ...rest] = RecipeParse.splitStep(ta.value), phase = $('.ph', row).value;
    ta.value = first;
    row.insertAdjacentHTML('afterend', rest.map((text) => stepRow({ text, phase })).join(''));
    $$('.srow', steps).forEach(markLong); $$('textarea', steps).forEach(grow); autoLabels(); counts();
  };
  const addSteps = (text) => { RecipeParse.splitSteps(text).forEach((t) => steps.insertAdjacentHTML('beforeend', stepRow({ text: t }))); $$('.srow', steps).forEach(markLong); $$('textarea', steps).forEach(grow); autoLabels(); counts(); };
  const sadd = $('#sadd');
  const stepAdd = () => { if (!sadd.value.trim()) return; addSteps(sadd.value); sadd.value = ''; grow(sadd); sadd.focus(); };
  sadd.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); stepAdd(); } });
  sadd.addEventListener('input', () => grow(sadd));
  sadd.addEventListener('paste', (e) => { const t = e.clipboardData.getData('text'); if (/\n/.test(t.trim())) { e.preventDefault(); addSteps(t); toast('Added the pasted steps'); } });
  $('#sadd-go').onclick = stepAdd;

  form.addEventListener('click', (e) => {
    const md = e.target.closest('[data-media]'); if (md) { stepMediaSheet(md.closest('.srow')); return; }
    const sp = e.target.closest('[data-split]'); if (sp) { splitRow(sp.closest('.srow')); return; }
    const rm = e.target.closest('[data-rm]'); if (!rm) return;
    rm.closest('.irow, .secrow, .srow').remove(); counts(); autoLabels();
  });
  hydratePhotos(ings); hydratePhotos(steps); counts(); autoLabels(); $$('.srow', steps).forEach(markLong);
  requestAnimationFrame(() => $$('textarea', steps).forEach(grow));

  // ---- read the form
  const collect = () => {
    const f = form.elements;
    const num = (v) => (v === '' || v == null ? null : Number(v));
    let section = '';
    const ingredients = [];
    for (const row of ings.children) {
      if (row.matches('.secrow')) { section = $('.sname', row).value.trim(); continue; }
      const d = rowData(row);
      ingredients.push({ qty: d.qty, unit: d.unit, item: d.item, prep: d.prep, section, is_alt: d.is_alt, variety: d.variety, eaten: d.eaten });
    }
    return {
      title: f.title.value.trim(), category: potValue($('.pot:has([name=category])', form)) || 'Mains', good_for: $$('#ed-good [data-g].on', form).map((b) => b.dataset.g).join(','), servings: num(f.servings.value) || 1,
      serving_size: amtValue($('#r-ss', form)),
      kcal_per_serving: num(f.kcal_per_serving.value), protein_g: num(f.protein_g.value), carbs_g: num(f.carbs_g.value), fat_g: num(f.fat_g.value), sugar_g: num(f.sugar_g.value), added_sugar_g: num(f.added_sugar_g.value),
      prep_min: num(potValue($('.pot:has([name=prep_min])', form))), cook_min: num(potValue($('.pot:has([name=cook_min])', form))),
      tags: curTags().join(', '), description: f.description.value.trim(), notes: f.notes.value, reheat: f.reheat.value.trim(), source: f.source.value, meal_prep: f.meal_prep.checked ? 1 : 0,
      video_url: f.video_url.value.trim(),
      ingredients, steps: $$('.srow', steps).map((row) => ({ text: $('textarea', row).value.trim(), phase: $('.ph', row).value, photo_id: Number(row.dataset.pid) || null, video_url: row.dataset.vurl })),
    };
  };

  // ---- import: from a link (the PC reads the page) or pasted text (read here)
  const applyDraft = async (d) => {
    const cur = collect();
    const hasList = cur.ingredients.some((i) => i.item) || cur.steps.some((s) => s.text);
    if (!isNew && hasList && !(await confirmSheet('Replace the ingredients and steps with the imported ones?', 'Replace'))) return;
    const merged = { ...r, ...cur };
    for (const [k, v] of Object.entries(d)) if (v != null && v !== '' && !(Array.isArray(v) && !v.length) && (isNew || k === 'ingredients' || k === 'steps' || merged[k] == null || merged[k] === '')) merged[k] = v;
    if (d.tags) merged.tags = [...new Set([...(cur.tags ? cur.tags.split(', ') : []), ...d.tags.split(', ')])].join(', ');
    merged.calc = r.calc; merged.photos = r.photos; merged._file = r._file;
    recipeEditor(main, merged, { imported: true, plan: opts.plan });
    scrollTo({ top: 0, behavior: 'smooth' });
  };
  const go = $('#imp-go'), url = $('#imp-url');
  const runImport = async () => {
    const u = url.value.trim(); if (!u) { url.focus(); return; }
    go.disabled = true; go.innerHTML = '<span class="spinner sm"></span>Reading…';
    try { const d = await api('/api/recipes/import', { method: 'POST', body: { url: u }, timeout: 45000 }); await applyDraft({ ...draftRecipe(d), _image: d.image, _site: d.site }); }
    catch (e) { fail(e); go.disabled = false; go.textContent = 'Import'; }
  };
  go.onclick = runImport;
  url.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); runImport(); } });
  if (opts.url) { url.value = opts.url; runImport(); }
  $('#imp-text').onclick = () => {
    const s = sheet(`<h2>Paste the recipe text</h2><p class="muted" style="margin-top:0">Select the whole recipe on the page (title, ingredients and steps) and paste it here. Headings like "Ingredients" and "Instructions" help.</p><textarea id="rt" style="min-height:260px" placeholder="Chicken Parmesan&#10;Serves 4&#10;&#10;Ingredients&#10;2 chicken breasts&#10;1 cup marinara...&#10;&#10;Instructions&#10;1. Heat the oven..."></textarea><div class="row end" style="margin-top:10px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Fill in</button></div>`, { wide: true });
    $('#ok', s.el).onclick = () => {
      const d = RecipeParse.parseRecipeText($('#rt', s.el).value);
      if (!d.ingredients.length && !d.steps.length) { toast('Couldn’t find ingredients or steps in that text'); return; }
      s.close(); applyDraft({ ...draftRecipe(d), _site: '' });
    };
  };

  if (opts.draft) applyDraft(opts.draft); // a link that was read already (linkSheet)
  if (opts.paste) $('#imp-text').onclick();

  if (r.id) $('#del').onclick = async () => { if (await confirmSheet(`Delete "${r.title}"?`)) { try { await DEL(`/api/recipes/${r.id}`); toast('Deleted'); location.hash = '#/recipes'; } catch (e) { fail(e); } } };
  form.onsubmit = async (e) => {
    e.preventDefault();
    const body = collect();
    // the page's step pictures, by the same rows as body.steps (the rows can still change while this saves)
    const items = $$('.srow', steps).map((row, pos) => ({ pos, url: row.dataset.img })).filter((x, k) => x.url && !body.steps[k].photo_id);
    const btn = $('[type=submit]', form); btn.disabled = true;
    try {
      const id = r.id || (await POST('/api/recipes', body)).id;
      if (r.id) await PUT(`/api/recipes/${r.id}`, body);
      // a photo picked in the editor becomes the cover
      if (r._file) {
        try {
          const fd = new FormData();
          fd.append('file', await shrinkImage(r._file)); fd.append('kind', 'personal'); fd.append('caption', ''); fd.append('recipe_id', id);
          const up = await api('/api/photos', { method: 'POST', body: fd, timeout: 60000 });
          await PUT(`/api/recipes/${id}`, { cover_photo_id: up.id });
        } catch (err) { toast('Saved, but the photo didn’t upload: ' + err.message, 4000); }
      // else the imported page's photo becomes the cover, unless the recipe already has one of your own
      } else if (r._image && !(r.photos || []).some((p) => p.kind === 'personal')) {
        try { await api(`/api/recipes/${id}/photo-url`, { method: 'POST', body: { url: r._image, page: body.source }, timeout: 60000 }); } catch (err) { toast('Saved, but the photo didn’t come: ' + err.message, 4000); }
      }
      // the step pictures download on the PC in the background; the live refresh shows them as they land
      if (items.length) api(`/api/recipes/${id}/step-photos`, { method: 'POST', body: { page: body.source, items }, timeout: 180000 }).catch(() => {});
      state.editing = false; location.hash = `#/recipe/${id}`;
      shotUsed(opts.shot);
      // Made for a day (from Plan a meal): on to Plan it. Any other new one: Plan it is offered.
      const planIt = (date) => planSheet({ date, recipe: { id, title: body.title, category: body.category, good_for: body.good_for, servings: body.servings } });
      if (isNew && opts.kitchen) toast('Saved', 6000, { label: 'Add to kitchen', run: () => mealSheet({ name: body.title, recipe_id: id, n: body.servings || undefined, unit: 'serving' }) });
      else toast('Saved', 2400, isNew && !opts.plan ? { label: 'Plan it', run: () => planIt(todayISO()) } : null);
      if (opts.plan) planIt(opts.plan.date);
    } catch (err) { btn.disabled = false; fail(err); }
  };
}

// ------------------------------------------------------------------ GROCERY
// Ticking an item means "bought it / already have it": it leaves the list and goes to the Fridge tab
// with a guessed use-by date (server/shelf_life.py). Undo puts it back.
// Or, with "When I tick: Put it in my cart" (this device, S 'gTick' = 'cart'), a tick only marks the row
// (grocery.checked = 1, "In the cart"); the receipt scan then adds what was bought to the kitchen and takes
// the cart rows it covers off the list (scanGrocerySheet, /api/fridge/bulk `cart`), so nothing is counted twice.
const cartMode = () => S.get('gTick', 'kitchen') === 'cart';
// Kinds (web/varieties.js): one "Apples" row with a Kind instead of a row per variety. A row shows the
// kind picked on it, else the one its name says ("Red onion"), else the household's usual kind.
function kindInfo(name, variety, prefs = {}) {
  const v = window.Varieties ? Varieties.find(name) : null;
  const usual = (v && prefs[v.group.key]) || '', implied = (v && v.implied) || '';
  const kind = variety || implied || usual;
  return { v, usual, implied, kind, show: kind && kind !== implied ? kind : '', isUsual: !!kind && kind === usual };
}
// Put on the grocery list: said, with Undo.
// p: the picture it came from, if any.
function listed(res, text, p) {
  shotUsed(p);
  toast(text, 6000, undoBtn(async () => { await POST('/api/grocery/undo', { added: res.added || [], merged: res.merged || [] }); shotUsed(p, false); }), '#/grocery');
}
// Bought: off the list and into the kitchen, said, with Undo (the row back as it was, ticked or not).
async function stockItem(id, variety) {
  const res = await POST(`/api/grocery/${id}/to-fridge`, { variety }), name = res.grocery.name;
  toast(res.fridge_id ? `${name} put away` : `${name} ticked off`, 6000, undoBtn(async () => {
    if (res.fridge_id) await DEL(`/api/fridge/${res.fridge_id}`);
    await POST('/api/grocery/restore', { rows: [res.grocery] });
  }), res.fridge_id ? '#/fridge' : null);
}
// Several items at once: one a line, the amount after a comma. s = the sheet they were typed in.
async function addPasted(text, s) {
  const list = text.split('\n').map((l) => l.replace(/^[-•*\s\u200b]+/, '').trim()).filter(Boolean).map((l) => {
    const k = l.lastIndexOf(',');
    if (k <= 0) return { name: l, qty: '' };
    const f = fixIng({ qty: l.slice(k + 1), prep: '' });
    return { name: l.slice(0, k).trim(), qty: amtJoin(f.qty, f.unit), ...(f.prep ? { note: f.prep } : {}) };
  });
  if (!list.length) return;
  try {
    const res = await POST('/api/grocery', { items: list });
    if (s) s.close();
    listed(res, `Added ${list.length} item${list.length === 1 ? '' : 's'}`, s && s.shot);
    refresh();
  } catch (e) { fail(e); }
}
// Add a list. initial = text already in the box (lines read from a screenshot in the background are put in it).
function listSheet(initial = '', from = null, shot) {
  const s = sheet(`<h2>Add a list</h2><p class="muted">One item per line. Put the amount after a comma, like "Chicken breasts, 2 lb". Headings or blank lines are fine to leave out. Or read a screenshot of a list (Google Keep, a spreadsheet, notes), then check it before adding.</p><textarea id="pg" aria-label="Your list" style="min-height:220px">${esc(initial)}</textarea><div class="row" style="margin-top:10px"><button class="btn" id="pg-shot" title="Screenshot or photo of a list. Read on this device, in the background.">${icon('camera')}From a screenshot</button>${elseBtn(shot, from)}<span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Add</button></div>`, { from, shot });
  s.list = true; elseWire(s, shot);
  $('#ok', s.el).onclick = () => once('list', () => addPasted($('#pg', s.el).value, s));
  $('#pg-shot', s.el).onclick = () => pickPhoto(false).then((file) => { if (file) { const p = newShot(file); readPhoto(p, 'list', s, listShow(p, $('#pg', s.el).value)); } });
}
// A picture of a list, read on the device (web/receipt.js, no AI): its lines go in the box of Add a list (after what was
// typed there before), for editing before Add.
const listShow = (p, before = '') => (lines, from) => {
  const open = from && from.list;
  if (!lines.length) {
    toast("Couldn't read a list in that picture", 4000);
    if (!from && before.trim()) listSheet(before); else if (!open && !(from && from.what === p)) whatSheet(p, from);
    return;
  }
  const text = (before.trim() ? before.trimEnd() + '\n' : '') + lines.join('\n');
  if (open) $('#pg', from.el).value = text; else listSheet(text, from, p);
  toast(`Read ${lines.length} item${lines.length === 1 ? '' : 's'}. Check them, then Add.`, 4000);
};
// The Groceries and Kitchen sheets of the + menu: suggestions that one tap adds, and a box to type anything else in.
// top / foot: HTML over the box and buttons in the bar. suggest() -> [{ name, sub, pic, run(s) }] (PLUS = one tap does it).
// add(name, s): what was typed, as it is. food(f, s): one from the food list, which asks how much. more(typed) -> more
// rows for what is typed ([{ name, sub, pic, run(s) }], each a next step). none: said when there's nothing to suggest.
function quickSheet({ title, top = '', foot = '', cam = null, none, from, suggest, add, food, more = async () => [] }) {
  const s = sheet(`<h2>${title}</h2>${top}<form id="q-f">${searchBox('q-q', 'Search or type', '', !!cam)}</form><div class="qrows" id="q-l"><p class="muted"><span class="spinner"></span></p></div>
    <div class="row">${foot}<button type="button" class="btn" data-close>Cancel</button></div>`, { from });
  const box = $('#q-q', s.el), list = $('#q-l', s.el);
  let known = null, found = [], shown = [], seq = 0, wait = 0;
  const typed = () => box.value.trim();
  const draw = () => {
    const t = typed();
    if (!t) shown = (known || []).slice(0, 12);
    else {
      const near = (known || []).filter((x) => titleHas(x.name, t)).slice(0, 5), names = new Set(near.map((x) => squash(x.name)));
      shown = [...(names.has(squash(t)) ? [] : [{ name: `Add “${t}”`, pic: itemPic(t), run: () => add(capFirst(t), s) }]), ...near, ...found.filter((x) => !names.has(squash(x.name)))];
    }
    list.innerHTML = shown.map((x, i) => qrow(`data-i="${i}"`, x.pic || itemPic(x.name, x.pid), capFirst(x.name), esc(x.sub || ''), x.go ? GO : PLUS)).join('')
      || (known ? `<p class="muted">${none}</p>` : '<p class="muted"><span class="spinner"></span></p>');
    hydratePhotos(list);
  };
  const search = async () => {
    const t = typed(), my = ++seq;
    if (t.length < 2) return;
    const [fs, xs] = await Promise.all([api('/api/foods?q=' + encodeURIComponent(t) + '&limit=20', { nocache: true }).catch(() => []), more(t).catch(() => [])]);
    if (my !== seq || !s.open) return;
    const seen = new Set();
    found = [...xs, ...fs.filter((f) => { const k = squash(shortFood(f)); return !seen.has(k) && seen.add(k); }).slice(0, 8)
      .map((f) => ({ name: shortFood(f), sub: f.name !== shortFood(f) ? f.name : f.package || f.food_group || '', go: true, run: () => food(f, s) }))];
    draw();
  };
  const run = (x) => (x.go ? x.run(s) : once('quick', async () => { try { await x.run(s); } catch (e) { fail(e); } }));
  box.oninput = () => { found = []; seq++; draw(); clearTimeout(wait); wait = setTimeout(search, 180); };
  $('#q-f', s.el).onsubmit = (e) => { e.preventDefault(); if (typed() && shown.length) run(shown[0]); };
  list.onclick = (e) => { const b = e.target.closest('[data-i]'); if (b && shown[b.dataset.i]) run(shown[b.dataset.i]); };
  if (cam) $('[data-cam]', s.el).onclick = () => cam(s);
  suggest().then((xs) => { known = xs; draw(); }).catch(() => { known = []; draw(); });
  return s;
}
// One food from the food list or a barcode: how much of it, then on the list or in the kitchen.
const groceryFood = (f, s) => foodQtySheet(f, { title: 'Add to the grocery list', from: s }, async (x) => { listed(await POST('/api/grocery', { name: x.name, qty: x.qty, note: x.note }), `${x.name} on the list`, s.shot); refresh(); });
const kitchenFood = (f, s) => foodQtySheet(f, { title: 'Put in my kitchen', withLoc: true, from: s }, async (x) => {
  const r = await POST('/api/fridge', x);
  shotUsed(s.shot);
  toast(`${x.name} put away`, 6000, undoBtn(async () => { await DEL(`/api/fridge/${r.id}`); shotUsed(s.shot, false); }), '#/fridge');
  refresh();
});
// + > Groceries: what's running out or bought often and isn't on the list yet.
function groceriesSheet(from) {
  const put = (body) => async (s) => { const r = await POST('/api/grocery', body); s.close(); listed(r, `${body.name} on the list`); refresh(); };
  const s = quickSheet({ title: 'Groceries', from, none: 'Type what to buy.', suggest: () => buyAgain(put), add: (name, s) => put({ name })(s),
    foot: `<button type="button" class="btn sm qx" id="q-list">${icon('copy')}Add a list</button>`,
    food: groceryFood,
    // With the photo scan on it sees food or a written list; without it, a list is read on the device.
    cam: (s) => pickPhoto(false).then((file) => { if (!file) return; if (canScan()) return foodsPhoto(file, s, 'buy'); const p = newShot(file); readPhoto(p, 'list', s, listShow(p)); }) });
  $('#q-list', s.el).onclick = () => listSheet('', s);
}
const sameFoodKey = (n) => foodWords(n).sort().join(' ') || squash(n);
async function buyAgain(put) {
  const [list, kit, pr] = await Promise.all([GET('/api/grocery'), GET('/api/fridge').catch(() => []), GET('/api/prices').catch(() => ({ groups: [] }))]);
  const skip = new Set(list.map((i) => sameFoodKey(i.name))), out = [];
  const add = (name, sub, body, pid) => { const k = sameFoodKey(name); if (!skip.has(k)) { skip.add(k); out.push({ name, sub, pid, run: put({ name, ...body }) }); } };
  const why = (it) => { const x = expInfo(it); return it.daily && it.daily.days <= 7 ? (it.daily.days <= 0 ? 'Not enough for today' : `Runs out ${dayName(it.daily.runout)}`) : it.level != null && it.level <= 0.25 ? 'Almost out' : x.d < 0 ? 'Expired' : ''; };
  const food = kit.filter((it) => !it.meal), enough = new Set(food.filter((it) => !why(it)).map((it) => sameFoodKey(it.name)));
  food.filter((it) => !enough.has(sameFoodKey(it.name))).forEach((it) => add(it.name, why(it), { qty: it.full || it.qty, aisle: it.aisle }, it.photo_id));
  enough.forEach((k) => skip.add(k));
  [...pr.groups].sort((a, b) => b.n - a.n).forEach((g) => add(g.name, g.n > 1 ? `Bought ${g.n} times` : 'Bought before', { aisle: g.aisle }));
  return out;
}
// + > Kitchen: what's on the grocery list (one tap = bought), or a picture of the food. Receipt and Ready-made meal are in the + menu itself.
function kitchenSheet(from) {
  const scan = canScan();
  quickSheet({ title: 'Put in my kitchen', from, none: 'Type what you have.',
    cam: scan ? (s) => pickPhoto(false).then((file) => { if (file) foodsPhoto(file, s, 'have'); }) : null,
    suggest: async () => {
      const [list, prefs] = await Promise.all([GET('/api/grocery'), GET('/api/varieties/prefs').catch(() => ({}))]);
      return [...list].sort((a, b) => b.checked - a.checked).map((i) => ({ name: i.name, pid: i.photo_id, sub: [i.checked ? 'In your cart' : 'On your list', shortQty(i.qty)].filter(Boolean).join(' · '),
        run: async (s) => { await stockItem(i.id, kindInfo(i.name, i.variety, prefs).kind); s.close(); refresh(); } }));
    },
    add: async (name, s) => { const r = await POST('/api/fridge', { name }); s.close(); toast(`${name} put away`, 6000, undoBtn(() => DEL(`/api/fridge/${r.id}`)), '#/fridge'); refresh(); },
    food: kitchenFood,
    // A dish they cooked: one of their recipes, or just its name.
    more: async (t) => [...recipeMatches(t, await GET('/api/recipes'), true).slice(0, 3).map((r) => ({ name: r.title, sub: 'A meal you cooked', pic: recipePic(r), go: true, run: (s) => mealSheet({ name: r.title, recipe_id: r.id, from: s }) })),
      { name: `“${capFirst(t)}” as a meal`, sub: 'Something you cooked', pic: `<span class="ithumb qpic" aria-hidden="true">${icon('fork')}</span>`, go: true, run: (s) => mealSheet({ name: capFirst(t), from: s }) }] });
}
async function viewGrocery(main) {
  // The planned meals too, to say what an item is for (the list still shows without them).
  const [items, prefs, pg, meals] = await Promise.all([GET('/api/grocery'), GET('/api/varieties/prefs').catch(() => ({})), GET('/api/prices/grocery').catch(() => ({})),
    GET(`/api/plan?start=${todayISO()}&end=${addDays(todayISO(), 28)}`).catch(() => [])]);
  const mealFor = (i) => { const p = i.recipe_id && meals.find((x) => x.recipe_id === i.recipe_id && !x.made_at && !x.leftover); return p ? `${i.recipe_title}, ${cap(dayName(p.date))}` : i.recipe_title; };
  const kinds = Object.fromEntries(items.map((i) => [i.id, kindInfo(i.name, i.variety, prefs)]));
  const open = items.filter((i) => !i.checked), done = items.filter((i) => i.checked);
  const byAisle = {};
  open.forEach((i) => (byAisle[i.aisle || 'Other'] = byAisle[i.aisle || 'Other'] || []).push(i));
  const order = [...AISLES, ...Object.keys(byAisle).filter((a) => !AISLES.includes(a))];
  // By store: each item under the store it's suggested at (cheapest, or the household's pick), in aisle order.
  const byStore = S.get('gByStore', false) && Object.keys(pg).length > 0;
  const storeOf = (i) => (pg[i.id] && pg[i.id].suggest && pg[i.id].suggest.store) || '';
  const sections = byStore
    ? [...new Set(open.map(storeOf))].sort((a, b) => (!a) - (!b) || a.localeCompare(b)).map((st) => [st || 'Anywhere',
      open.filter((i) => storeOf(i) === st).sort((a, b) => order.indexOf(a.aisle || 'Other') - order.indexOf(b.aisle || 'Other'))])
    : order.filter((a) => byAisle[a]).map((a) => [a, byAisle[a]]);
  const cart = cartMode();
  const chk = (i) => i.checked ? `<button class="check on" data-chk="${i.id}" aria-label="Take ${esc(i.name)} out of the cart" title="Take it out of the cart">${icon('check')}</button>`
    : cart ? `<button class="check" data-chk="${i.id}" aria-label="${esc(i.name)} is in my cart" title="In my cart"></button>`
      : `<button class="check" data-chk="${i.id}" aria-label="Got ${esc(i.name)}: move to kitchen" title="Got it: move to the kitchen"></button>`;
  const li = (i) => `<li class="swipe" data-row="${i.id}" tabindex="0">${swipeBg('fridge', i.checked || !cart ? 'Got it' : 'In cart')}<div class="swipe-in">${chk(i)}
    ${ithumb(i.name, i.photo_id)}<div class="grow"><div>${esc(capFirst(i.name))}${kinds[i.id].show ? ` <span class="tag kind" title="${kinds[i.id].isUsual ? 'Your usual kind' : 'Kind'}">${esc(kinds[i.id].show)}${kinds[i.id].isUsual ? ' ★' : ''}</span>` : ''}${i.qty ? ` <span class="muted">· ${esc(shortQty(i.qty))}</span>` : ''}</div>${i.recipe_title || i.note || i.need ? `<div class="sub">${esc([mealFor(i), i.need && `meals need ${shortQty(i.need)}`, i.note].filter(Boolean).join(' · '))}</div>` : ''}${!i.checked ? priceHint(pg[i.id], byStore) : ''}</div>
    ${DOTS}</div></li>`;
  main.innerHTML = topbar('Grocery list', `<button class="btn sm" id="gstores" title="Add a store, and see yours on the map">${icon('pin')}<span>Stores</span></button><button class="btn sm" id="pasteg" title="Add many items at once: type, paste, or read a screenshot of a list">${icon('plus')}<span>Add a list</span></button>`) + `
    ${filterButton()}
    ${open.length ? `<p class="muted hint">${cart ? 'Tick an item (or swipe it right) as it goes in your cart. After you shop, scan the receipt and what you bought goes to your <a href="#/fridge">kitchen</a> once.' : 'Tick an item (or swipe it right) once you have it and it moves to your <a href="#/fridge">kitchen</a>.'} Swipe left to remove. Tap for options, double tap to edit.</p>` : ''}
    <div class="card">${open.length ? sections.map(([h, list]) => `<div class="aisle">${esc(h)}</div><ul class="list">${list.map(li).join('')}</ul>`).join('') : '<div class="empty">List is empty. Add with the + button, or from a recipe or the meal plan.</div>'}</div>
    ${done.length ? `<div class="section-title"><h2>In the cart (${done.length})</h2><div class="row" style="gap:6px"><button class="btn sm primary" id="cartrc" title="Add what you bought from the receipt; the items it covers leave the list">${icon('cart')}Scan receipt</button><button class="btn sm" id="stockall" title="Move these to the kitchen without a receipt">${icon('fridge')}Move to kitchen</button></div></div>
      <p class="muted hint">Scan the receipt to add these to your kitchen with what you actually bought, or move them without one. Tap a tick to put an item back on the list.</p><div class="card"><ul class="list">${done.map(li).join('')}</ul></div>` : ''}
    ${items.length ? `<div class="row end" style="margin-top:14px">${open.length ? `<button class="btn sm" id="copy" title="Copy as text">${icon('copy')}Copy list</button><span class="spacer"></span>` : ''}<button class="btn sm ghost danger" id="clearall">Clear whole list</button></div>` : ''}`;
  // Got it: into the kitchen (with Undo). In cart: ticked, stays on the list (with Undo). Remove: off the list (with Undo).
  const setCart = async (id, on) => {
    const it = items.find((i) => i.id === id);
    try {
      await PUT(`/api/grocery/${id}`, { checked: on ? 1 : 0 });
      toast(on ? `${it.name} is in your cart` : `${it.name} is back on the list`, 6000, {
        label: 'Undo', run: async () => { try { await PUT(`/api/grocery/${id}`, { checked: on ? 0 : 1 }); render(); } catch (err) { fail(err); } },
      });
    } catch (err) { fail(err); }
    render();
  };
  const tick = (id) => {
    const it = items.find((i) => i.id === id);
    if (it && it.checked) return setCart(id, false);
    return cart ? setCart(id, true) : gotIt(id);
  };
  const gotIt = async (id) => {
    const row = $(`[data-row="${id}"]`, main), c = row && $('[data-chk]', row);
    if (c) { c.classList.add('on'); c.innerHTML = icon('check'); row.classList.add('leaving'); }
    try { await stockItem(id, kinds[id].kind); } catch (err) { fail(err); }
    render();
  };
  const remove = async (it) => {
    try {
      await DEL(`/api/grocery/${it.id}`);
      toast(`Removed ${it.name}`, 6000, { label: 'Undo', run: async () => { try { await POST('/api/grocery', { name: it.name, qty: it.qty, aisle: it.aisle, note: it.note, recipe_id: it.recipe_id, variety: it.variety }); render(); } catch (err) { fail(err); } } });
    } catch (err) { fail(err); }
    render();
  };
  const actions = (it) => rowDesc(actionSheet(it.name, [it.qty && esc(it.qty), it.recipe_title && 'for ' + esc(it.recipe_title)].filter(Boolean).join(' · '), [
    { icon: 'fridge', label: 'Got it: move to the kitchen', run: () => gotIt(it.id) },
    it.checked ? { icon: 'left', label: 'Take it out of the cart', run: () => setCart(it.id, false) }
      : cart ? { icon: 'cart', label: 'In my cart', run: () => setCart(it.id, true) } : null,
    { icon: 'upload', label: 'Share', run: () => shareItem(it.qty ? `${it.name} (${it.qty})` : it.name) },
    { icon: 'tag', label: pg[it.id]?.own?.startsWith('store:') ? `Store: ${pg[it.id].own.slice(6)}` : 'Set my store', next: true, run: (s) => groceryStoreSheet(it, pg[it.id], s) },
    { icon: 'edit', label: 'Edit details', next: true, run: (s) => groceryEdit(it, prefs, pg[it.id], s) },
    { icon: 'trash', label: 'Remove from list', danger: true, run: () => remove(it) },
  ]), it.name, { menu: true });
  main.onclick = async (e) => {
    if (ipicClick(e)) return;
    const c = e.target.closest('[data-chk]');
    if (c) tick(Number(c.dataset.chk));
  };
  // By store counts on the badge; what a tick does is a setting, so it doesn't.
  filterBadge($('#rfilt'), byStore ? 1 : 0);
  $('#rfilt').onclick = () => filterSheet({
    fields: `<label class="f"><span>When I tick an item</span><select id="gtick" data-k="tick">${filterOptions([['kitchen', 'Move it to my kitchen'], ['cart', 'Put it in my cart']], cart ? 'cart' : 'kitchen')}</select></label>
      ${Object.keys(pg).length ? '<h3 class="flabel">Sort</h3><div class="fonly" id="fonly"></div>' : ''}`,
    now: { tick: cart ? 'cart' : 'kitchen', fs: byStore ? ['store'] : [] }, blank: { tick: cart ? 'cart' : 'kitchen', fs: [] }, // Reset leaves the tick setting as saved
    draw: (d, el) => {
      $('#gtick', el).value = d.tick;
      if ($('#fonly', el)) $('#fonly', el).innerHTML = filterChip(d.fs.includes('store'), 'store', `${icon('tag')}By store`);
      return 'Show list';
    },
    apply: (d) => {
      if (Object.keys(pg).length) S.set('gByStore', d.fs.includes('store'));
      if ((d.tick === 'cart') !== cart) {
        S.set('gTick', d.tick);
        toast(d.tick === 'cart' ? 'Ticks now put items in your cart. Scan the receipt to add them to your kitchen.' : 'Ticks now move items to your kitchen', 4000);
      }
      render();
    },
  });
  if ($('#cartrc')) $('#cartrc').onclick = () => receiptImport();
  $$('li[data-row]', main).forEach((row) => {
    const it = items.find((i) => i.id === Number(row.dataset.row));
    itemGestures(row, { left: () => remove(it), right: () => (it.checked || !cart ? gotIt(it.id) : setCart(it.id, true)), tap: () => actions(it), dbl: () => groceryEdit(it, prefs, pg[it.id]) });
  });
  if ($('#stockall')) $('#stockall').onclick = async () => { try { for (const i of done) await POST(`/api/grocery/${i.id}/to-fridge`, { variety: kinds[i.id].kind }); toast(`Moved ${done.length} to the kitchen`); render(); } catch (e) { fail(e); } };
  if ($('#clearall')) $('#clearall').onclick = async () => { if (await confirmSheet('Clear the whole grocery list?', 'Clear')) { try { await POST('/api/grocery/clear', { all: true }); render(); } catch (e) { fail(e); } } };
  $('#gstores').onclick = () => addStoreSheet();
  $('#pasteg').onclick = () => listSheet();
  if ($('#copy')) $('#copy').onclick = async () => {
    const txt = order.filter((a) => byAisle[a]).map((a) => `${a}\n` + byAisle[a].map((i) => `- ${i.name}${kinds[i.id].show ? ', ' + kinds[i.id].show : ''}${i.qty ? ' (' + i.qty + ')' : ''}`).join('\n')).join('\n\n');
    try { await navigator.clipboard.writeText(txt); toast('Copied'); } catch { toast('Copy not allowed here'); }
  };
}
// ------------------------------------------------------------------ prices (saved from receipts)
// Each household's prices (shared with a shared grocery list). The server groups them by product: the
// barcode / produce code when it checks out, else the name. Packaged food is compared; fresh food
// (Produce, Meat & Seafood, Bakery & Bread) only shows prices unless a store is picked for it.
const money = (n) => '$' + Number(n || 0).toFixed(2);
const perUnit = (p) => (!p.unit || p.unit === 'ea' ? money(p.unit_price ?? p.paid) : `${money(p.unit_price)}/${p.unit}`);
function priceDay(d) {
  if (!d) return '';
  const t = new Date(d + 'T00:00'), old = Date.now() - t > 300 * 864e5;
  return t.toLocaleDateString(undefined, old ? { month: 'short', year: 'numeric' } : { month: 'short', day: 'numeric' });
}
function lev(a, b) {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++)
    d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
  return d[a.length][b.length];
}
// The store name read off a receipt -> one already used, when a long word nearly matches ("Kimberton Whole Fo").
function storeMatch(guess, known) {
  const g = String(guess || '').trim().toLowerCase();
  if (!g) return '';
  const words = (s) => s.toLowerCase().match(/[a-z]{4,}/g) || [], gw = words(g);
  return known.find((k) => k.toLowerCase() === g)
    || known.find((k) => words(k).some((w) => gw.some((x) => lev(w, x) <= (w.length >= 7 ? 2 : 1)))) || '';
}
const PICK_LABEL = { cheapest: 'Cheapest', none: 'Just show prices' };
const modeLabel = (m) => (m.startsWith('store:') ? m.slice(6) : PICK_LABEL[m] || m);
const aisleDefault = (a, d) => (d.no_compare.includes(a) ? 'none' : 'cheapest');
// Under a grocery row: where to buy it and what it cost. byStore: the heading names the store already.
function priceHint(p, byStore) {
  if (!p) return '';
  const sg = p.suggest, rest = (p.prices || []).filter((x) => !sg || x.store !== sg.store).slice(0, 2).map((x) => `${esc(x.store)} ${perUnit(x)}`);
  let head = '';
  if (sg) {
    const at = byStore ? '' : `<b>${esc(sg.store)}</b> `, pr = sg.unit_price != null ? perUnit(sg) : '';
    head = sg.why === 'pick' ? `${byStore ? 'Your store' : `Your store: ${at}`}${pr ? ' ' + pr : ''}` : sg.why === 'cheapest' ? `Cheapest${byStore ? '' : ' at'} ${at}${pr}` : `${at}${pr}`;
  }
  const text = [head, ...rest].filter(Boolean).join(' · ');
  return text ? `<div class="sub price-hint">${icon('tag')}${text}</div>` : '';
}
async function viewPrices(main) {
  const d = await GET('/api/prices');
  main.innerHTML = topbar('Prices', `<button class="btn sm" id="pr-set">${icon('sliders')}<span>Stores &amp; picks</span></button>`) + `
    <p class="muted hint">Saved from your receipts (+ → Receipt) and shared with your household. Packaged food is compared across stores; fresh food (produce, meat, bread) only shows its prices unless you pick a store for it in Stores &amp; picks.</p>
    ${d.groups.length ? `<input type="search" id="pr-q" placeholder="Search items or stores" value="${esc(S.get('priceQ', ''))}" style="margin-bottom:12px">` : ''}
    <div id="pr-list"></div>`;
  const row = (g) => {
    const sg = g.suggest, low = g.latest.length > 1 && g.latest[0].unit_price != null ? g.latest[0] : null;
    const say = sg ? (sg.why === 'pick' ? `Your store: ${esc(sg.store)}` : sg.why === 'cheapest' ? `Cheapest at ${esc(sg.store)}` : '') : g.mode === 'none' && g.latest.length > 1 ? 'Prices only (fresh food)' : '';
    const chips = g.latest.map((x) => `<span class="tag ${low && x === low ? 'best' : ''}" title="${esc(x.raw || '')}">${esc(x.store)} ${perUnit(x)}${x.regular > x.paid + 0.005 ? ' <i>sale</i>' : ''} <small class="muted">${priceDay(x.bought)}</small></span>`).join(' ');
    return `<li data-k="${esc(g.key)}" tabindex="0" style="cursor:pointer"><div class="grow"><div>${esc(g.name)}${say ? ` <span class="muted">· ${say}</span>` : ''}</div><div class="sub price-chips">${chips}</div></div>${GO}</li>`;
  };
  const draw = () => {
    const q = ($('#pr-q')?.value || '').trim().toLowerCase();
    const list = d.groups.filter((g) => !q || g.name.toLowerCase().includes(q) || g.latest.some((x) => x.store.toLowerCase().includes(q)));
    const by = {};
    list.forEach((g) => (by[g.aisle] = by[g.aisle] || []).push(g));
    $('#pr-list').innerHTML = !d.groups.length ? `<div class="card"><div class="empty">No prices yet. Read a receipt (+ → Receipt) and keep "Save the prices" ticked.</div></div>`
      : !list.length ? '<div class="card"><div class="empty">Nothing matches.</div></div>'
        : `<div class="card">${[...AISLES, ...Object.keys(by).filter((a) => !AISLES.includes(a))].filter((a) => by[a]).map((a) => `<div class="aisle">${esc(a)}</div><ul class="list">${by[a].map(row).join('')}</ul>`).join('')}</div>`;
  };
  draw();
  if ($('#pr-q')) $('#pr-q').oninput = () => { S.set('priceQ', $('#pr-q').value); draw(); };
  $('#pr-set').onclick = () => storesSheet(d);
  main.onclick = (e) => {
    const li = e.target.closest('li[data-k]');
    if (li) priceItemSheet(d.groups.find((g) => g.key === li.dataset.k), d);
  };
  main.onkeydown = (e) => { if (e.key === 'Enter' && e.target.matches('li[data-k]')) e.target.click(); };
}
async function priceItemSheet(g, d) {
  let hist;
  try { hist = await GET('/api/prices/item?key=' + encodeURIComponent(g.key)); } catch (e) { return fail(e); }
  const own = d.prefs[g.key] || '', aisleMode = d.prefs['aisle:' + g.aisle] || aisleDefault(g.aisle, d);
  const opts = [['', `As set for ${g.aisle} (${modeLabel(aisleMode)})`], ['cheapest', 'Cheapest'], ['none', 'Just show prices'], ...d.stores.map((st) => ['store:' + st.name, `Always ${st.name}`])];
  const s = sheet(`<h2>${esc(g.name)}</h2>
    <p class="muted" style="margin-top:-6px">${esc(g.aisle)}${g.key.startsWith('upc:') ? ` · barcode ${esc(g.key.slice(4))}` : g.key.startsWith('plu:') ? ` · produce code ${esc(g.key.slice(4))}` : ''}</p>
    <label class="f"><span>Where to buy it</span><select id="pi-m">${opts.map(([v, l]) => `<option value="${esc(v)}" ${v === own ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></label>
    <ul class="list" style="margin-top:10px">${hist.map((h) => `<li><div class="grow"><div><b>${esc(h.store)}</b> ${money(h.paid)}${h.unit !== 'ea' ? ` for ${h.qty} ${esc(h.unit)} (${money(h.unit_price)}/${esc(h.unit)})` : h.qty > 1 ? ` for ${h.qty} (${money(h.unit_price)} each)` : ''}${h.regular > h.paid + 0.005 ? ` <span class="muted">· regular ${money(h.regular)}</span>` : ''}</div>
      <div class="sub">${priceDay(h.bought)}${h.raw ? ' · ' + esc(h.raw) : ''}</div></div><button class="btn sm ghost icon" data-del="${h.id}" aria-label="Delete this price">${icon('trash')}</button></li>`).join('')}</ul>
    <div class="row" style="margin-top:12px"><button class="btn sm" id="pi-rn">${icon('edit')}Rename</button><button class="btn sm" id="pi-same" title="The same product under another name (another store's receipt)">Same item as…</button><span class="spacer"></span><button class="btn" data-close>Close</button></div>`, { onClose: () => render() });
  $('#pi-m', s.el).onchange = async (e) => { try { await PUT('/api/prices/pref', { key: g.key, value: e.target.value }); toast('Saved'); } catch (err) { fail(err); } };
  s.el.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-del]');
    if (!b) return;
    try { await DEL(`/api/prices/${b.dataset.del}`); b.closest('li').remove(); toast('Price deleted'); } catch (err) { fail(err); }
  });
  $('#pi-rn', s.el).onclick = () => {
    const r = sheet(`<h2>Rename</h2><label class="f"><span>Name</span><input type="text" id="rn-n" value="${esc(g.name)}"></label>
      <div class="row end" style="margin-top:12px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="rn-ok">Save</button></div>`);
    $('#rn-n', r.el).focus();
    $('#rn-ok', r.el).onclick = async () => {
      const name = $('#rn-n', r.el).value.trim(); if (!name) return;
      try { await PUT('/api/prices/rename', { key: g.key, name }); r.close(); s.close(); toast('Renamed'); } catch (err) { fail(err); }
    };
  };
  $('#pi-same', s.el).onclick = () => {
    const others = d.groups.filter((x) => x.key !== g.key);
    const m = sheet(`<h2>Same item as…</h2><p class="muted">Pick the same product as it's named on another receipt. Its prices are put together, and later receipts follow.</p>
      <input type="search" id="sm-q" placeholder="Search" value="${esc(g.name.split(' ').slice(-1)[0] || '')}"><ul class="list" id="sm-l" style="margin-top:8px"></ul>
      <div class="row end" style="margin-top:12px"><button class="btn" data-close>Cancel</button></div>`, { from: s });
    const fill = () => {
      const q = $('#sm-q', m.el).value.trim().toLowerCase();
      $('#sm-l', m.el).innerHTML = others.filter((x) => !q || x.name.toLowerCase().includes(q)).slice(0, 40)
        .map((x) => `<li data-to="${esc(x.key)}" style="cursor:pointer"><div class="grow">${esc(x.name)}<div class="sub">${x.latest.map((p) => `${esc(p.store)} ${perUnit(p)}`).join(' · ')}</div></div>${GO}</li>`).join('') || '<li class="muted">Nothing matches.</li>';
    };
    fill(); $('#sm-q', m.el).oninput = fill;
    $('#sm-l', m.el).onclick = async (e) => {
      const li = e.target.closest('[data-to]'); if (!li) return;
      try { await POST('/api/prices/merge', { from: g.key, to: li.dataset.to }); m.close(); toast('Put together'); } catch (err) { fail(err); }
    };
  };
}
// A store's place opens in Google Maps, in a new tab. Only ever a Google Maps address, whoever it came from.
function mapsLink(u) {
  try { const x = new URL(u); return x.protocol === 'https:' && /^(www|maps)\.google\.com$/.test(x.hostname) && !x.username ? x.href : ''; } catch { return ''; }
}
const saveStore = (body) => POST('/api/prices/stores', body);
const SHARE_NOTE = 'Other households can find this store. They never see who shared it.';
// Stores (add, rename, remove, where they are) and where to buy each aisle: cheapest, just show prices, or always one store.
function storesSheet(d, from = null) {
  const sel = (a) => {
    const cur = d.prefs['aisle:' + a] || aisleDefault(a, d);
    return `<label class="f"><span>${esc(a)}</span><select data-aisle="${esc(a)}">${[['cheapest', 'Cheapest'], ['none', 'Just show prices'], ...d.stores.map((st) => ['store:' + st.name, `Always ${st.name}`])]
      .map(([v, l]) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></label>`;
  };
  // An older PC says nothing about places: then there's only the name.
  const place = (st) => {
    if (st.place_id === undefined) return '';
    const url = mapsLink(st.maps_url);
    return `<div class="row stplace">${url ? `<a class="btn sm" href="${esc(url)}" target="_blank" rel="noopener">${icon('pin')}Maps</a>` : ''}<button type="button" class="btn sm" data-where>${url ? 'Change place' : `${icon('pin')}Add its place`}</button>
      ${st.place_id ? `<label class="switch" title="${SHARE_NOTE}"><input type="checkbox" data-share ${st.shared ? 'checked' : ''}><i></i><span>Help others find it</span></label>` : ''}</div>`;
  };
  const s = sheet(`<h2>Stores &amp; picks</h2>
    <b>Your stores</b>
    <ul class="list" id="st-l"></ul>
    <p class="muted" id="st-sn" style="margin:6px 0 0;font-size:.85rem">Help others find it: ${SHARE_NOTE.replace('this store', 'the store')}</p>
    <button type="button" class="btn" id="st-new" style="margin:10px 0 14px">${icon('plus')}Add a store</button>
    <div><b>Where to buy</b></div>
    <p class="muted" style="margin-top:4px">For each aisle: the cheapest store, just its prices (for food where quality matters more), or always one store. One item can differ: tap it on the Prices page.</p>
    <div class="grid2" id="st-a"></div>
    <div class="row end" style="margin-top:12px"><button class="btn" data-close>Close</button></div>`, { wide: true, from, onClose: () => refresh() });
  const draw = () => {
    $('#st-l', s.el).innerHTML = d.stores.map((st) => `<li class="strow" data-st="${esc(st.name)}"><div class="grow">${esc(st.name)}<div class="sub">${[st.address && esc(st.address), st.n ? `${st.n} price${st.n === 1 ? '' : 's'} · last ${priceDay(st.last)}` : 'No prices yet'].filter(Boolean).join(' · ')}</div></div>
      <button class="btn sm ghost icon" data-rn aria-label="Rename ${esc(st.name)}">${icon('edit')}</button><button class="btn sm ghost icon danger" data-rm aria-label="Remove ${esc(st.name)}">${icon('trash')}</button>${place(st)}</li>`).join('') || '<li class="muted">None yet: they\'re added when you save a receipt\'s prices, or here.</li>';
    $('#st-sn', s.el).hidden = !d.stores.some((st) => st.place_id);
    $('#st-a', s.el).innerHTML = AISLES.map(sel).join('');
  };
  s.stores = async () => { try { d = await api('/api/prices', { nocache: true }); if (s.open) draw(); } catch (e) { fail(e); } }; // after a change
  s.onBack = s.stores; draw();
  $('#st-new', s.el).onclick = () => addStoreSheet({ from: s });
  s.el.addEventListener('change', async (e) => {
    const a = e.target.dataset.aisle, v = e.target.value;
    if ('share' in e.target.dataset) {
      const name = e.target.closest('[data-st]').dataset.st, on = e.target.checked, put = (x) => saveStore({ name, shared: x });
      try { await put(on); toast(on ? `Others can find ${name}` : `${name} is no longer shared`, 6000, undoBtn(async () => { await put(!on); s.stores(); })); } catch (err) { fail(err); }
      return s.stores();
    }
    if (!a) return;
    try { await PUT('/api/prices/pref', { key: 'aisle:' + a, value: v === aisleDefault(a, d) ? '' : v }); d.prefs['aisle:' + a] = v; toast(`${a}: ${modeLabel(v)}`); } catch (err) { fail(err); }
  });
  s.el.addEventListener('click', async (e) => {
    const li = e.target.closest('[data-st]'); if (!li) return;
    const name = li.dataset.st, st = d.stores.find((x) => x.name === name);
    if (e.target.closest('[data-where]')) addStoreSheet({ store: st, from: s });
    else if (e.target.closest('[data-rm]')) {
      if (!(await confirmSheet(st.n ? `Remove ${name} and its ${st.n} saved price${st.n === 1 ? '' : 's'}?` : `Remove ${name}?`, 'Remove'))) return;
      try { await saveStore({ name, remove: true }); s.stores(); } catch (err) { fail(err); }
    } else if (e.target.closest('[data-rn]')) {
      const r = sheet(`<h2>Rename store</h2><label class="f"><span>Name</span><input type="text" id="sr-n" value="${esc(name)}"></label>
        <div class="row end" style="margin-top:12px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="sr-ok">Save</button></div>`);
      $('#sr-ok', r.el).onclick = async () => {
        const nn = $('#sr-n', r.el).value.trim(); if (!nn) return;
        try { await saveStore({ old: name, name: nn }); r.close(); s.stores(); } catch (err) { fail(err); }
      };
    }
  });
}
// Add a store, or say where one is (store). The search is Google Maps' where the PC has a key for it (/api/places on), and
// always the stores other households share. Without the search it's looked up in Google Maps itself and its link is pasted
// here, which the PC reads. Just a name is fine too, and all there is with an older PC.
function addStoreSheet({ store = null, from = null } = {}) {
  const s = sheet(`<h2>${store ? `Where is ${esc(store.name)}?` : 'Add a store'}</h2>${searchBox('st-q', 'Name or street', store ? store.name : '')}
    <div class="qrows" id="st-r" role="radiogroup" aria-label="Stores found"></div>
    <div id="st-maps" hidden><p class="muted" id="st-no" style="margin:10px 0 0" hidden></p>
      <div class="row stfoot"><span class="grow muted" id="st-src">Results from <span translate="no">Google Maps</span></span><button type="button" class="btn sm" id="st-lk">${icon('link')}Maps link</button></div>
      <div id="st-paste" hidden><a class="btn" id="st-find" target="_blank" rel="noopener">${icon('pin')}Find it in Google Maps</a>
        <form class="row" id="st-f"><input type="url" id="st-u" class="grow" inputmode="url" autocomplete="off" placeholder="Then paste its link here" aria-label="Google Maps link"><button class="btn" id="st-get">Use it</button></form></div></div>
    <div id="st-pick" hidden>${store ? '' : '<label class="f"><span>Name</span><input type="text" id="st-name" autocomplete="off"></label>'}<p class="muted" id="st-ad"></p>
      <label class="switch" id="st-sw"><input type="checkbox" id="st-sh" ${store && store.shared ? 'checked' : ''}><i></i><span>Help others find it <small class="muted">${SHARE_NOTE}</small></span></label></div>
    <div class="row">${store && store.maps_url ? '<button type="button" class="btn sm danger" id="st-off">Take it off the map</button>' : ''}${from ? '' : `<button type="button" class="btn sm" id="st-my">${icon('list')}My stores</button>`}<button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn primary" id="st-go">${store ? 'Save place' : 'Add store'}</button></div>`, { from });
  const box = $('#st-q', s.el), list = $('#st-r', s.el), go = $('#st-go', s.el);
  let on = false, places = true, found = [], picked = null, seq = 0, wait = 0;
  const typed = () => box.value.trim();
  const say = (t) => { $('#st-no', s.el).textContent = t; $('#st-no', s.el).hidden = !t; };
  const draw = () => {
    list.innerHTML = found.map((x, i) => `<button type="button" class="qrow strow2 ${x === picked ? 'on' : ''}" role="radio" aria-checked="${x === picked}" data-i="${i}"><span class="stpin">${icon('pin')}</span><span class="grow"><b>${esc(x.name)}</b><span class="sub">${esc([x.address, x.by && 'shared by another household'].filter(Boolean).join(' · '))}</span></span>${x === picked ? icon('check') : ''}</button>`).join('');
    $('#st-src', s.el).style.visibility = on && found.some((x) => !x.by && !x.linked) ? '' : 'hidden';
    $('.stfoot', s.el).hidden = !on;
    $('#st-find', s.el).href = 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(typed() || 'grocery store');
    $('#st-pick', s.el).hidden = !picked;
    if (picked) { $('#st-ad', s.el).textContent = picked.address || ''; $('#st-sw', s.el).hidden = !picked.place_id; }
    go.disabled = !!store && !picked;
  };
  const choose = (x) => { picked = x; if (x && !store) $('#st-name', s.el).value = x.name || typed(); draw(); };
  const paste = (show) => { $('#st-paste', s.el).hidden = !show; $('#st-lk', s.el).hidden = show; };
  const look = async () => {
    const q = typed(), my = ++seq;
    if (!places) return;
    const [g, o] = await Promise.all([on && q.length > 2 ? api('/api/places?q=' + encodeURIComponent(q), { nocache: true }).catch((e) => ({ err: e })) : null,
      q.length === 0 || q.length > 2 ? api('/api/stores/shared?q=' + encodeURIComponent(q), { nocache: true }).catch(() => []) : []]);
    if (my !== seq || !s.open) return;
    say(g && g.err ? g.err.message : g && !g.results.length && !o.length ? 'Nothing found. Try the street too, or paste its Maps link.' : '');
    if (g && (g.err || !g.results.length)) paste(true);
    const near = (g && g.results) || [], ids = new Set(near.map((x) => x.place_id));
    found = [...(picked && picked.linked ? [picked] : []), ...near.slice(0, 6), ...o.filter((x) => !ids.has(x.place_id)).slice(0, q ? 6 : 4).map((x) => ({ ...x, by: true }))];
    if (picked && !picked.linked) picked = found.find((x) => x.place_id === picked.place_id) || null;
    draw();
  };
  // Typing asks again after a pause; what was picked before no longer counts.
  box.oninput = () => { picked = null; seq++; draw(); clearTimeout(wait); wait = setTimeout(look, 400); };
  list.onclick = (e) => { const b = e.target.closest('[data-i]'); if (b) choose(found[b.dataset.i]); };
  $('#st-lk', s.el).onclick = () => { paste(true); $('#st-u', s.el).focus(); };
  $('#st-f', s.el).onsubmit = (e) => { e.preventDefault(); once('maps', async () => {
    const url = $('#st-u', s.el).value.trim(), b = $('#st-get', s.el); if (!url) return;
    b.disabled = true;
    try {
      const x = await api('/api/places/link', { method: 'POST', body: { url }, timeout: 30000 });
      if (!s.open) return;
      seq++; clearTimeout(wait); say('');
      const p = { ...x, linked: true };
      found = [p, ...found.filter((y) => !y.linked)]; choose(p);
    } catch (err) { if (s.open) say(err.message); } finally { b.disabled = false; }
  }); };
  // It's there (again): back to the list it was opened from, or the page.
  const done = (text, undo) => {
    if (from) s.leave(); else { s.close(); refresh(); }
    toast(text, 6000, undoBtn(async () => { await undo(); if (from && from.open) from.stores(); }));
  };
  const whereOf = (st) => ({ name: st.name, place_id: st.place_id || '', maps_url: st.maps_url || '', ...(st.place_id ? { shared: !!st.shared } : {}) });
  if ($('#st-off', s.el)) $('#st-off', s.el).onclick = () => once('store', async () => {
    try { await saveStore({ name: store.name, place_id: '', maps_url: '' }); done(`${store.name} is off the map`, () => saveStore(whereOf(store))); } catch (e) { fail(e); }
  });
  if ($('#st-my', s.el)) $('#st-my', s.el).onclick = async () => { try { const d = await GET('/api/prices'); if (s.open) storesSheet(d, s); } catch (e) { fail(e); } };
  go.onclick = () => once('store', async () => {
    const name = store ? store.name : picked ? $('#st-name', s.el).value.trim() : typed();
    if (!name) { toast('Type the store’s name'); return (picked ? $('#st-name', s.el) : box).focus(); }
    // A pasted link or a shared store has its address in the link; the search only gives the place.
    const where = !picked ? {} : picked.maps_url ? { place_id: picked.place_id || '', maps_url: picked.maps_url } : { place_id: picked.place_id };
    if (picked && picked.place_id) where.shared = $('#st-sh', s.el).checked;
    try {
      const had = store || (await api('/api/prices', { nocache: true })).stores.find((x) => x.name.toLowerCase() === name.toLowerCase());
      if (had && !store && !picked) return toast(`${had.name} is on your list already`);
      await saveStore({ name: had ? had.name : name, ...where });
      done(store ? `${name} has its place` : `${had ? had.name : name} added`, () => saveStore(had ? whereOf(had) : { name, remove: true }));
    } catch (e) { fail(e); }
  });
  draw(); paste(false);
  // Is the search on here? An older PC doesn't know places at all: then it's only a name.
  api('/api/places?q=', { nocache: true }).then((r) => { on = !!r.on; $('#st-maps', s.el).hidden = false; if (!on) paste(true); return look(); }, (e) => {
    places = ![404, 405].includes(e.status); $('#st-maps', s.el).hidden = !places; if (places) paste(true);
  });
  return s;
}
// A grocery item's own store, kept per food on the server ('food:' + its name's key), so "Eggs" set to
// Frederick's stays Frederick's on next week's list too. '' = as Stores & picks / the Prices page say.
function storeField(p, stores) {
  const own = p?.own || '', now = !own && p?.suggest?.store ? ` (now ${p.suggest.store})` : '';
  const opts = [['', `Not set${now}`], ...stores.map((n) => ['store:' + n, n]), ['cheapest', 'Cheapest store'], ['none', 'Just show prices']];
  if (own && !opts.some(([v]) => v === own)) opts.push([own, modeLabel(own)]);
  return `<label class="f"><span>My store for it</span><select id="gs-m">${opts.map(([v, l]) => `<option value="${esc(v)}" ${v === own ? 'selected' : ''}>${esc(l)}</option>`).join('')}<option value="__new">New store…</option></select></label>
    <label class="f" id="gs-nl" hidden><span>Store name</span><input type="text" id="gs-n" placeholder="e.g. Frederick's Meats"></label>`;
}
function storeFieldWire(el) {
  const sel = $('#gs-m', el);
  sel.onchange = () => { $('#gs-nl', el).hidden = sel.value !== '__new'; if (sel.value === '__new') $('#gs-n', el).focus(); };
  // The value to save, or null when "New store…" has no name yet.
  return () => (sel.value !== '__new' ? sel.value : $('#gs-n', el).value.trim() ? 'store:' + $('#gs-n', el).value.trim() : null);
}
const storeNames = () => GET('/api/prices/stores').catch(() => []);
async function saveFoodStore(name, p, value) {
  if (value === (p?.own || '')) return false;
  try { await PUT('/api/prices/pref', { food: name, value }); } catch (e) {
    // A server from before store picks (needs git pull + restart) answers 400 "key": it doesn't know `food`.
    if (e.status === 400 && e.message === 'key') throw new ApiError("Couldn't save the store: the server on your PC needs updating. Run git pull there, then restart MealPrepAPI.", 400, false);
    throw e;
  }
  return true;
}
async function groceryStoreSheet(it, p, from) {
  const s = sheet(`<h2>Where to buy ${esc(it.name)}</h2>
    <p class="muted" style="margin-top:-6px">It stays with this item on later lists too, and shows under it and in By store.</p>
    ${storeField(p, await storeNames())}
    <div class="row end" style="margin-top:12px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="gs-ok">Save</button></div>`, { from });
  const value = storeFieldWire(s.el);
  $('#gs-ok', s.el).onclick = async () => {
    const v = value(); if (v == null) return $('#gs-n', s.el).focus();
    try { if (await saveFoodStore(it.name, p, v)) toast(v.startsWith('store:') ? `${it.name}: ${v.slice(6)}` : 'Saved'); s.close(); render(); } catch (e) { console.error(e); toast(e.message || String(e), 8000); }
  };
}
// The nutrition of something bought as it is (a frozen pizza), on its edit sheet: typed in, or read off its label on this
// device. Kept on the food list under the item's name (source 'typed': never a recipe ingredient's match), which is where
// eating it from the kitchen and Log food find it. Only the household's own saved food of exactly that name is filled in
// or changed, never the shared list's "Eggs".
const nutriField = () => `<details class="mods" id="nu"><summary><span class="grow"><b>Nutrition</b> <span class="muted" id="nu-k"></span></span>${icon('down')}</summary>
    <div class="stack" style="margin-top:8px"><button type="button" class="btn" id="nu-cam" style="align-self:flex-start">${icon('camera')}Read the label</button>
      <img class="bigphoto" id="nu-pic" alt="The label" style="max-height:340px;object-fit:contain" hidden>
      <p class="muted" id="nu-say" style="margin:0" hidden></p>
      <div class="grid2"><div class="f"><span>Serving size</span><span id="nu-sv"></span></div>
        <label class="f"><span>Serving weight g</span><input type="number" inputmode="decimal" step="any" min="0" id="nu-g"></label></div>
      <b>Per serving</b>
      <div class="grid2 g4">${LABEL_FIELDS.map(([k, l, u]) => `<label class="f"><span>${l}${u ? ' ' + u : ''}</span><input type="number" inputmode="decimal" step="any" min="0" data-nk="${k}"></label>`).join('')}</div></div></details>`;
// Returns { ready(name), save(name) }: ready says if it can be saved (false: it said why), save writes only what changed.
function nutriWire(s, name0) {
  const el = s.el, boxes = $$('[data-nk]', el), g = $('#nu-g', el), key = (n) => n.trim().toLowerCase();
  const serving = (v) => { $('#nu-sv', el).innerHTML = amtField(v, { id: 'nu-s' }); };
  const values = () => ({ serving: amtValue($('#nu-s', el)), serving_g: g.value.trim() || null, ...Object.fromEntries(boxes.map((i) => [i.dataset.nk, i.value === '' ? null : Number(i.value)])) });
  const shown = () => JSON.stringify(values()), filled = () => Object.values(values()).some((v) => v != null && v !== '');
  const put = (f) => {
    serving((f.serving || '').replace(/\s*\([\d.]+ g\)\s*$/, ''));
    g.value = f.serving_g ?? '';
    boxes.forEach((i) => { i.value = f[i.dataset.nk] ?? ''; });
  };
  const kcal = () => { const v = values().kcal; $('#nu-k', el).textContent = v == null ? '' : `${round(v)} calories a serving`; };
  const find = async (n) => (await api('/api/foods?q=' + encodeURIComponent(n) + '&limit=100', { nocache: true }))
    .find((f) => key(f.name) === key(n) && f.household_id != null && ['typed', 'label', 'online'].includes(f.source)) || null;
  serving('');
  let was = shown(), touched = false;
  $('#nu', el).addEventListener('input', () => { touched = true; kcal(); });
  $('#nu', el).addEventListener('change', () => { touched = true; });
  // Typing or a label read before the answer is here wins over what was saved.
  const looked = find(name0).then((f) => { if (!f || touched || !s.open) return; put(f); was = shown(); kcal(); }).catch(() => {});
  $('#nu-cam', el).onclick = () => pickPhoto(false).then((file) => {
    if (!file || !s.open) return;
    const p = newShot(file, { of: {} }); // of: it's only for these boxes, so no Keep going
    const say = (r) => {
      if (!s.open) return;
      $('#nu-pic', el).src = shotUrl(p); $('#nu-pic', el).hidden = $('#nu-say', el).hidden = false;
      $('#nu-say', el).textContent = r?.found >= 5 ? 'Check the numbers against the label.' : r?.found ? 'Read some of it. Fill in the rest and check the numbers.'
        : 'Couldn’t read that one. Type the numbers in, or try a closer, straighter photo.';
      if (r?.found) { touched = true; put(r); kcal(); }
      $('#nu-pic', el).scrollIntoView({ block: 'start' });
    };
    readPhoto(p, 'label', s, say, () => say(null));
  });
  return {
    ready() {
      if (!filled() || shown() === was || values().kcal != null) return true;
      $('#nu', el).open = true; toast('Type the calories'); $('[data-nk="kcal"]', el).focus();
      return false;
    },
    async save(name) {
      await looked;
      if (shown() === was && (key(name) === key(name0) || values().kcal == null)) return;
      const cur = await find(name);
      if (!cur && !filled()) return;
      const body = { name, ...values() };
      if (cur) await PUT(`/api/foods/${cur.id}`, { ...body, package: cur.package || '' });
      else await POST('/api/foods/label', { ...body, typed: true });
    },
  };
}
function groceryEdit(it, prefs = {}, price = null, from = null) {
  const s = sheet(`<h2>Edit item</h2><div class="stack">
    <label class="f"><span>Item</span><input type="text" id="e-n" value="${esc(it.name)}"></label>
    <div id="e-kind" hidden><div class="grid2"><label class="f"><span>Kind</span><select id="e-k"></select></label>
      <label class="f" id="e-ol" hidden><span>Which kind</span><input type="text" id="e-ko" placeholder="e.g. SweeTango"></label></div>
      <label class="row" id="e-ul" style="gap:8px;margin-top:8px"><input type="checkbox" id="e-u"><span id="e-ut"></span></label></div>
    <div class="grid2"><div class="f"><span>Qty</span>${amtField(it.qty, { id: 'e-q' })}</div>
    <label class="f"><span>Aisle</span><select id="e-a">${[...new Set([...AISLES, it.aisle])].map((a) => `<option ${a === it.aisle ? 'selected' : ''}>${esc(a)}</option>`).join('')}</select></label></div>
    <label class="f"><span>Description</span><input type="text" id="e-no" value="${esc(it.note)}" placeholder="e.g. Prego three cheese"></label>
    ${it.checked ? '' : '<div id="e-st"></div>'}
    ${nutriField()}
    <div class="row"><button class="btn danger" id="e-d">${icon('trash')}Remove</button><span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="e-s">Save</button></div></div>`, { from });
  rowDesc(s, it.name);
  // Kind: "My usual (…)" / "Any kind" saves no kind on the row, so changing the usual one later follows.
  const sel = $('#e-k', s.el), other = $('#e-ko', s.el), box = $('#e-u', s.el);
  let k = null;
  const chosen = () => (sel.value === '__other' ? other.value.trim() : sel.value);
  const syncUsual = () => {
    const c = chosen();
    $('#e-ol', s.el).hidden = sel.value !== '__other';
    $('#e-ul', s.el).hidden = !k?.v || !c;
    if (k?.v) $('#e-ut', s.el).textContent = `My usual ${k.v.group.label.toLowerCase()}`;
    box.checked = !!c && c === k?.usual;
  };
  const fillKinds = (keep) => {
    k = kindInfo($('#e-n', s.el).value, it.variety, prefs);
    $('#e-kind', s.el).hidden = !k.v && !it.variety;
    const opts = [...new Set([...(k.v ? k.v.group.kinds : []), k.usual, it.variety].filter(Boolean))];
    const cur = keep ?? (it.variety || k.implied);
    sel.innerHTML = `<option value="">${k.usual ? `My usual (${esc(k.usual)})` : 'Any kind'}</option>`
      + opts.map((o) => `<option ${o === cur ? 'selected' : ''}>${esc(o)}</option>`).join('') + '<option value="__other">Other…</option>';
    syncUsual();
  };
  sel.onchange = () => { syncUsual(); if (sel.value === '__other') other.focus(); };
  other.oninput = syncUsual;
  let nt; $('#e-n', s.el).addEventListener('input', () => { clearTimeout(nt); nt = setTimeout(() => fillKinds(chosen()), 250); });
  fillKinds();
  const nutri = nutriWire(s, it.name), aisle = $('#e-a', s.el), isFoodAisle = () => aisle.value !== 'Household';
  (aisle.onchange = () => { $('#nu', s.el).hidden = !isFoodAisle(); })();
  let store = () => price?.own || '';
  if ($('#e-st', s.el)) storeNames().then((names) => { $('#e-st', s.el).innerHTML = storeField(price, names); store = storeFieldWire(s.el); });
  $('#e-s', s.el).onclick = async () => {
    const variety = $('#e-kind', s.el).hidden ? '' : chosen(), st = store();
    if (st == null) return $('#gs-n', s.el).focus();
    if (isFoodAisle() && !nutri.ready()) return;
    try {
      const name = $('#e-n', s.el).value.trim();
      await PUT(`/api/grocery/${it.id}`, { name, qty: amtValue($('#e-q', s.el)), aisle: $('#e-a', s.el).value, note: $('#e-no', s.el).value.trim(), variety });
      // Renamed: the store moves to the new name only when one is chosen (the old food keeps its own).
      if (name === it.name || !name) await saveFoodStore(it.name, price, st);
      else if (st) await saveFoodStore(name, null, st);
      if (isFoodAisle()) await nutri.save(name || it.name);
      if (k?.v && variety && box.checked !== (variety === k.usual)) await PUT('/api/varieties/prefs', { key: k.v.group.key, variety: box.checked ? variety : '' });
      s.close(); render();
    } catch (e) { fail(e); }
  };
  $('#e-d', s.el).onclick = async () => { try { await DEL(`/api/grocery/${it.id}`); s.close(); render(); } catch (e) { fail(e); } };
}

// ------------------------------------------------------------------ FRIDGE
// Everything bought (ticked on the grocery list) or added by hand, with a use-by date the server
// guesses from the food (raw chicken: 2 days, frozen: months). Freezing or thawing recalculates it;
// a date only needs typing to override the guess.
const LOCS = [['fridge', 'Fridge', 'fridge'], ['freezer', 'Freezer', 'snow'], ['pantry', 'Pantry', 'box']];
const LEVELS = [[1, 'Full'], [0.75, '¾'], [0.5, '½'], [0.25, '¼'], [0.1, 'Almost out']];
// What's left of a kitchen row, as a bar: green = free, striped = saved for planned meals, empty = used already (level
// from the server: qty / full). Amounts that can't be compared (a hold of "some", cups of a row in lb) show without it.
function freeBar(it) {
  const m = it.meal && mealLeft(it), pct = m && m.n ? Math.round(100 * m.free / m.n) : it.free_pct ?? null, wide = it.meal || it.level == null ? 100 : Math.max(4, Math.min(100, Math.round(it.level * 100)));
  if (pct == null && (it.meal || it.level == null)) return '';
  const free = Math.round(wide * (pct ?? 100) / 100), said = [wide < 100 && `About ${wide}% left of ${shortQty(it.full)}`, pct != null && pct < 100 && freeText(it)].filter(Boolean).join(', ');
  return `<span class="fbar ${!it.meal && it.level != null && it.level <= 0.25 ? 'low' : ''}" role="img" aria-label="${esc(said || 'All free')}" ${said ? `title="${esc(said)}"` : ''}><i style="width:${free}%"></i><i class="kept" style="width:${wide - free}%"></i></span>`;
}
// "4 free" at the end of a row some of which is saved for meals, or None free. '' = nothing saved, or it can't be said.
function freeText(it) {
  if (it.meal) { const m = mealLeft(it); return !m || !m.held ? '' : m.free ? `${m.free} free` : 'None free'; }
  return !it.held_qty || it.free_pct == null ? '' : it.free_pct > 0 ? `${shortQty(it.free_qty)} free` : 'None free';
}
// What it is saved for: "2 for Thu Egg fried rice", one line for each meal (an every-day one once).
function heldLines(it) {
  const by = new Map();
  (it.planned || []).forEach((u) => { const k = u.leftover ? '' : u.title || 'a meal'; by.set(k, [...(by.get(k) || []), u]); });
  const xs = [...by].map(([t, us]) => `${esc(shortQty(us[0].qty) || 'Some')} for ${esc(cap(dayName(us[0].date)))}${t ? ' ' + esc(t) : ''}${us.length > 1 ? ` and ${us.length - 1} more day${us.length === 2 ? '' : 's'}` : ''}`);
  return [...xs.slice(0, 3), ...(xs.length > 3 ? [`and ${xs.length - 3} more meals`] : [])].map((t) => `<div class="held">${icon('lock')}<span>${t}</span></div>`).join('');
}
// How it was bought (server/shelf_life.py PACKAGES); it changes the use-by date. '' = fresh / not said.
const PKGS = [['fresh', 'Fresh'], ['bag', 'Bag'], ['frozen', 'Frozen pack'], ['can', 'Can'], ['jar', 'Jar'], ['box', 'Box']];
const pkgLabel = (k) => (PKGS.find((p) => p[0] === k) || [])[1] || '';
function expInfo(it) {
  if (!it.expires_at) return { cls: 'ok', text: '' };
  const d = daysUntil(it.expires_at), frozen = it.location === 'freezer';
  const cls = d < 0 ? 'bad' : d <= (frozen ? 14 : 2) ? 'soon' : 'ok';
  const text = d < 0 ? `Expired ${-d} day${d === -1 ? '' : 's'} ago` : d === 0 ? 'Use today' : d === 1 ? 'Use by tomorrow'
    : d <= 6 ? `${d} days left` : d > 60 ? `Good till ${fmtDay(it.expires_at, { month: 'short', year: 'numeric' })}` : `Use by ${fmtDay(it.expires_at, { month: 'short', day: 'numeric' })}`;
  return { cls, text, d };
}
// Used by an every-day meal on the plan: when the kitchen's stock of it runs out (server _forecast).
function runOut(it) {
  const d = it.daily; if (!d || it.meal) return '';
  const cls = d.days <= 2 ? 'bad' : d.days <= 7 ? 'soon' : 'ok';
  const text = d.days <= 0 ? 'Not enough for today' : d.days === 1 ? 'Runs out tomorrow' : `Runs out ${fmtDay(d.runout, { month: 'short', day: 'numeric' })} (${d.days} days)`;
  return `<span class="exp exp-${cls} inrow" title="Every day in ${esc(d.uses.join(', '))}">${text}</span>`;
}
const fmtWhen = (ts) => (ts ? new Date(ts).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '');
// Select mode (fsel = Set of ids, null when off): tick several items, then act on them all at once
// from the bar at the bottom. Kept outside the view so the 5 s live refresh doesn't drop the ticks.
let fsel = null;
// Press and hold (or right-click) an item to start select mode with it ticked. fskip swallows the
// click that ends the same press, so it doesn't open or untick the item.
let fskip = false, fhold = null;
// The add box doubles as a search: what's typed there filters the list (name, description, kind).
// Kept outside the view so it survives re-renders; cleared once something is added.
let fq = '';
const fmatch = (it, q = fq) => { const t = `${it.name} ${it.note || ''} ${it.kind || ''}`.toLowerCase(); return q.toLowerCase().split(/\s+/).filter(Boolean).every((w) => t.includes(w)); };
// Filter the drawn rows while typing, without a re-render (which would close the suggestions).
function fridgeFilter(main, items) {
  const byId = new Map(items.map((i) => [i.id, i]));
  $$('li.fitem', main).forEach((li) => { const id = Number(li.dataset.pick || li.dataset.fid); li.hidden = !fmatch(byId.get(id) || { name: '' }); });
  let any = false;
  $$('[data-fsec]', main).forEach((sec) => { const on = $$('li.fitem', sec).some((li) => !li.hidden); sec.hidden = !on; any ||= on; });
  const none = $('#fnone', main);
  if (none) { none.hidden = any || !$$('li.fitem', main).length; none.querySelector('b').textContent = fq.trim(); }
}
function fridgeHold(main) {
  const cancel = () => { clearTimeout(fhold); fhold = null; };
  const start = (id) => { cancel(); fsel = new Set([id]); fskip = true; navigator.vibrate?.(30); render(); };
  main.onpointerdown = (e) => {
    fskip = false; cancel();
    if (fsel || e.button > 0 || e.target.closest('button,a,input,select')) return;
    const ed = e.target.closest('li[data-fid]'); if (!ed) return;
    const x0 = e.clientX, y0 = e.clientY, id = Number(ed.dataset.fid);
    const mv = (m) => { if (Math.hypot(m.clientX - x0, m.clientY - y0) > 10) end(); };
    const end = () => { cancel(); main.removeEventListener('pointermove', mv); main.removeEventListener('pointerup', end); main.removeEventListener('pointercancel', end); };
    main.addEventListener('pointermove', mv); main.addEventListener('pointerup', end); main.addEventListener('pointercancel', end);
    fhold = setTimeout(() => { end(); start(id); }, 500);
  };
  main.oncontextmenu = (e) => {
    const li = e.target.closest('li.fitem'); if (!li) return;
    e.preventDefault(); // no copy/share menu on a long press
    if (!fsel && li.dataset.fid) start(Number(li.dataset.fid));
  };
}
async function viewFridge(main) {
  const items = await GET('/api/fridge');
  const where = S.get('fridgeLoc', '');
  const all = where ? items.filter((i) => i.location === where) : items;
  const shown = all.filter((i) => fmatch(i));
  const alerts = items.filter((i) => expInfo(i).cls !== 'ok').length;
  if (fsel) fsel = new Set([...fsel].filter((id) => items.some((i) => i.id === id))); // drop ones someone else removed
  const row = (it) => {
    const x = expInfo(it);
    if (fsel) {
      const on = fsel.has(it.id);
      return `<li class="fitem sel exp-${x.cls} ${on ? 'picked' : ''}" data-pick="${it.id}"><span class="check ${on ? 'on' : ''}" aria-hidden="true">${on ? icon('check') : ''}</span>
        ${ithumb(it.name, it.photo_id, false)}<div class="grow"><div>${esc(it.name)}${it.qty ? ` <span class="muted">· ${esc(it.qty)}</span>` : ''}</div>${it.note ? `<div class="sub">${esc(it.note)}</div>` : ''}${x.text ? `<span class="exp exp-${x.cls} inrow">${x.text}</span>` : ''}<div class="sub">${it.location === 'freezer' && it.frozen_at ? 'Frozen ' + fmtWhen(it.frozen_at) : (it.meal && !isReady(it) ? 'Made ' : 'Got ') + fmtWhen(it.purchased_at)}${it.opened_at && !it.meal ? ' · opened' : ''}</div></div>${ftype(it)}</li>`;
    }
    return `<li class="fitem swipe exp-${x.cls}" data-fid="${it.id}" tabindex="0">${swipeBg('cart', 'Buy again')}<div class="swipe-in">${ithumb(it.name, it.photo_id)}<div class="grow"><div class="fname"><span>${esc(it.name)}${it.qty ? ` <span class="muted">· ${esc(shortQty(it.qty))}</span>` : ''}</span>${freeText(it) ? `<b class="${freeText(it) === 'None free' ? 'none' : ''}">${esc(freeText(it))}</b>` : ''}</div>${freeBar(it)}${heldLines(it)}${it.note ? `<div class="sub">${esc(it.note)}</div>` : ''}
      ${x.text ? `<span class="exp exp-${x.cls} inrow">${x.text}</span>` : ''}${runOut(it)}<div class="sub">${it.location === 'freezer' && it.frozen_at ? 'Frozen ' + fmtWhen(it.frozen_at) : (it.meal && !isReady(it) ? 'Made ' : 'Got ') + fmtWhen(it.purchased_at)}${it.opened_at && !it.meal ? ' · opened ' + fmtDay(it.opened_at, { month: 'short', day: 'numeric' }) : ''}${it.kind && !it.meal ? ' · ' + esc(it.kind) : ''}${it.package && !it.meal ? ' · ' + esc(pkgLabel(it.package)) : ''}${it.meal && it.stored ? ' · ' + esc(Reheat.storedLabel(it.stored).toLowerCase()) : ''}${it.expires_manual ? ' · date set by hand' : ''}${it.daily && !it.meal ? ' · every day in ' + esc(it.daily.uses.join(', ')) : ''}</div></div>
      ${ftype(it)}${DOTS}</div></li>`;
  };
  const nSel = fsel ? fsel.size : 0;
  const right = (fsel ? `<button class="btn primary" id="fselect" title="Leave select mode">Done</button>` : '');
  const secHead = (k, l, ic) => {
    const ids = shown.filter((i) => i.location === k).map((i) => i.id), all = fsel && ids.every((id) => fsel.has(id));
    return `<div class="section-title"><h2 class="row" style="gap:8px">${icon(ic)}${l}</h2>${fsel ? `<button class="btn sm ghost" data-pickall="${k}">${all ? 'Clear' : 'Select all'}</button>` : ''}</div>`;
  };
  main.innerHTML = topbar('My kitchen', right) + `
    ${fsel ? '' : `<form id="fadd" class="row" style="margin-bottom:12px;flex-wrap:nowrap"><input type="text" id="f-name" placeholder="Search or add something (leftovers, a gift...)" autocomplete="off" style="flex:3" value="${esc(fq)}">
      <select id="f-loc" style="flex:1;min-width:96px;width:auto"><option value="">Auto</option>${LOCS.map(([k, l]) => `<option value="${k}">${l}</option>`).join('')}</select>
      <button class="btn primary icon" aria-label="Add">${icon('plus')}</button></form>
      ${filterButton()}
      <p class="muted hint">Typing filters the list below. Cooked a batch? Type the recipe (or any dish) and pick it to add it as a meal.</p>`}
    ${fsel || !items.length ? '' : GESTURE_HINT('Buy again')}
    ${alerts ? `<div class="banner">${icon('fridge')}<span>${alerts} item${alerts === 1 ? '' : 's'} expired or close to it. They're at the top.</span></div>` : ''}
    ${fsel ? `<p class="muted hint">Tap items to pick them, then choose what to do below.</p>` : ''}
    ${fsel && fq.trim() ? `<p class="muted hint">Showing items matching “${esc(fq.trim())}”. <button class="btn sm ghost" id="fqclear">Show all</button></p>` : ''}
    <div class="card empty" id="fnone" ${shown.length || !all.length ? 'hidden' : ''}>Nothing here matches “<b>${esc(fq.trim())}</b>”. Press + to add it.</div>
    ${all.length ? LOCS.filter(([k]) => all.some((i) => i.location === k)).map(([k, l, ic]) => `<div data-fsec="${k}" ${shown.some((i) => i.location === k) ? '' : 'hidden'}>${secHead(k, l, ic)}
      <div class="card"><ul class="list">${all.filter((i) => i.location === k).map((i) => fmatch(i) ? row(i) : row(i).replace('<li ', '<li hidden ')).join('')}</ul></div></div>`).join('')
      : items.length ? `<div class="card empty"><h2>Nothing matches</h2><p>Try fewer filters.</p><button type="button" class="btn" id="fclear">Clear all filters</button></div>`
      : `<div class="card empty">Nothing here yet. Tick items on the <a href="#/grocery">grocery list</a> once you buy them, or tap the + button, and they show up here with a use-by date.</div>`}
    <p class="muted" style="font-size:.8rem;margin-top:14px">Use-by dates are typical home-storage times, worked out automatically. Trust your nose and the package too.</p>
    ${fsel ? `<div class="selbar" role="toolbar" aria-label="Selected items"><div class="selbar-in">
      <span class="selcount">${nSel} selected</span>
      <button class="btn sm" data-bulk="date" ${nSel ? '' : 'disabled'}>${icon('cal')}Bought date</button>
      <button class="btn sm" data-bulk="move" ${nSel ? '' : 'disabled'}>${icon('box')}Move to…</button>
      <button class="btn sm" data-bulk="opened" ${nSel ? '' : 'disabled'} title="Opened today: the use-by comes closer for foods that keep less once open">${icon('check')}Opened</button>
      <button class="btn sm" data-bulk="grocery" ${nSel ? '' : 'disabled'} title="Running low: add to the grocery list (they stay here)">${icon('cart')}Buy again</button>
      <button class="btn sm" data-bulk="used" ${nSel ? '' : 'disabled'}>${icon('check')}Used up</button>
      <button class="btn sm danger" data-bulk="toss" ${nSel ? '' : 'disabled'}>${icon('trash')}Tossed</button></div></div>` : ''}`;
  main.classList.toggle('has-selbar', !!fsel);
  fridgeHold(main);
  $('#fselect')?.addEventListener('click', () => { fsel = fsel ? null : new Set(); render(); });
  $('#fqclear')?.addEventListener('click', () => { fq = ''; render(); });
  $('#fclear')?.addEventListener('click', () => { S.set('fridgeLoc', ''); render(); });
  if (fsel) { main.onclick = (e) => fridgeSelectClick(e, items, shown); return; }
  $('#fadd').onsubmit = async (e) => {
    e.preventDefault();
    const name = $('#f-name').value.trim(); if (!name) return;
    try { await POST('/api/fridge', { name, location: $('#f-loc').value }); fq = ''; await render(); $('#f-name').focus(); } catch (err) { fail(err); }
  };
  $('#f-name').addEventListener('input', (e) => { fq = e.target.value; fridgeFilter(main, items); });
  $('#f-name').addEventListener('keydown', (e) => { if (e.key === 'Escape' && fq && !e.defaultPrevented) { e.target.value = fq = ''; fridgeFilter(main, items); } });
  foodSuggest($('#f-name'), (f) => foodQtySheet(f, { title: 'Add to my kitchen', withLoc: true, loc: $('#f-loc').value }, async (x) => {
    await POST('/api/fridge', x); fq = ''; toast(`Added ${x.name}`); render();
  }), { onMeal: (m) => { $('#f-name').value = fq = ''; mealSheet({ ...m, loc: $('#f-loc').value }); } });
  filterBadge($('#rfilt'), where ? 1 : 0);
  $('#rfilt').onclick = () => {
    const found = items.filter((i) => fmatch(i)), inLoc = (l) => (l ? found.filter((i) => i.location === l) : found).length;
    filterSheet({
      fields: '<label class="f"><span>Where</span><select id="fwhere" data-k="where"></select></label>',
      now: { where }, blank: { where: '' },
      draw: (d, el) => {
        $('#fwhere', el).innerHTML = filterOptions([['', 'All'], ...LOCS].map(([k, l]) => [k, `${l} (${inLoc(k)})`]), d.where);
        return showCount(inLoc(d.where), 'item');
      },
      apply: (d) => { S.set('fridgeLoc', d.where); render(); },
    });
  };
  main.onclick = async (e) => {
    if (fskip) { fskip = false; return; } // released a press-and-hold before select mode drew
    if (ipicClick(e)) return;
  };
  $$('li[data-fid]', main).forEach((li) => fridgeRowGestures(li, items.find((i) => i.id === Number(li.dataset.fid)), () => fskip));
}
// Undo for a /api/fridge/batch result: rows and meal set-asides back, anything it listed taken off.
const undoRows = (r) => ({ label: 'Undo', run: async () => { try { await POST('/api/fridge/batch', { action: 'restore', rows: r.before, uses: r.uses }); if (r.added || r.merged) await POST('/api/grocery/undo', { added: r.added || [], merged: r.merged || [] }); toast('Undone'); render(); } catch (err) { fail(err); } } });
// Select-mode taps: pick/unpick rows, select a whole section, or run a bulk action.
async function fridgeSelectClick(e, items, shown) {
  if (fskip) { fskip = false; return; } // the release of the press-and-hold that started select mode
  const pa = e.target.closest('[data-pickall]');
  if (pa) {
    const ids = shown.filter((i) => i.location === pa.dataset.pickall).map((i) => i.id);
    const all = ids.every((id) => fsel.has(id));
    ids.forEach((id) => (all ? fsel.delete(id) : fsel.add(id)));
    return render();
  }
  const pk = e.target.closest('[data-pick]');
  if (pk) { const id = Number(pk.dataset.pick); fsel.has(id) ? fsel.delete(id) : fsel.add(id); return render(); }
  const b = e.target.closest('[data-bulk]');
  if (!b || !fsel.size) return;
  const ids = [...fsel], picked = items.filter((i) => fsel.has(i.id)), n = ids.length, word = `${n} item${n === 1 ? '' : 's'}`;
  const run = async (body, msg, done = true) => {
    try { const r = await POST('/api/fridge/batch', { ids, ...body }); if (done) fsel = null; toast(msg, 6000, r.before ? undoRows(r) : { label: 'Undo', run: async () => { try { await POST('/api/grocery/undo', { added: r.added || [], merged: r.merged || [] }); toast('Undone'); } catch (err) { fail(err); } } }); render(); return true; } catch (err) { fail(err); return false; }
  };
  const k = b.dataset.bulk;
  if (k === 'date') {
    const frozen = picked.some((i) => i.location === 'freezer');
    const s = sheet(`<h2>Change dates for ${word}</h2><div class="stack">
      <label class="f"><span>Bought on</span><input type="date" id="bd-b" value="${todayISO()}"></label>
      ${frozen ? `<label class="row" style="gap:8px"><input type="checkbox" id="bd-fz"> Also set the frozen date (freezer items)</label>` : ''}
      <label class="row" style="gap:8px"><input type="checkbox" id="bd-x-on"> Set the use-by date by hand</label>
      <label class="f hide" id="bd-x-f"><span>Use by</span><input type="date" id="bd-x"></label>
      <small class="muted">Use-by dates are worked out again from the new date, except ones set by hand.</small>
      <div class="row"><span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="bd-s">Apply to ${word}</button></div></div>`);
    $('#bd-x-on', s.el).onchange = (ev) => $('#bd-x-f', s.el).classList.toggle('hide', !ev.target.checked);
    $('#bd-s', s.el).onclick = async () => {
      const set = {}, d = $('#bd-b', s.el).value;
      if (d) set.purchased_at = d;
      if (d && $('#bd-fz', s.el)?.checked) set.frozen_at = d;
      if ($('#bd-x-on', s.el).checked && $('#bd-x', s.el).value) set.expires_at = $('#bd-x', s.el).value;
      if (!Object.keys(set).length) return toast('Pick a date');
      if (await run({ action: 'set', set }, `Updated ${word}`)) s.close();
    };
  } else if (k === 'move') {
    const s = sheet(`<h2>Move ${word} to…</h2><div class="stack">${LOCS.map(([l, t, ic]) => `<button class="btn" data-to="${l}">${icon(ic)}${t}</button>`).join('')}
      <small class="muted">Use-by dates are worked out again (frozen keeps for months).</small><div class="row"><span class="spacer"></span><button class="btn" data-close>Cancel</button></div></div>`);
    s.el.onclick = async (ev) => { const t = ev.target.closest('[data-to]'); if (t && await run({ action: 'move', location: t.dataset.to }, `Moved ${word} to the ${t.dataset.to}`)) s.close(); };
  } else if (k === 'grocery') {
    run({ action: 'grocery' }, `${word} on the grocery list`);
  } else if (k === 'opened') {
    run({ action: 'set', set: { opened_at: todayISO() } }, `Marked ${word} opened`);
  } else if (k === 'used') {
    const s = sheet(`<h2>Used up ${word}</h2><div class="stack"><p class="muted">${picked.map((i) => esc(i.name)).join(', ')}</p>
      <div class="row" style="flex-wrap:wrap"><span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn" id="uu-r">${icon('cart')}Used up + buy again</button><button class="btn primary" id="uu-d">Used up</button></div></div>`);
    $('#uu-d', s.el).onclick = async () => { if (await run({ action: 'delete' }, `${word} used up`)) s.close(); };
    $('#uu-r', s.el).onclick = async () => { if (await run({ action: 'delete', grocery: true }, `${word} used up and on the grocery list`)) s.close(); };
  } else if (k === 'toss') {
    run({ action: 'delete' }, `Removed ${word}`);
  }
}
// Edit sheet: is it still sealed? Only for foods that keep less once open (yogurt, milk, a can...).
function opensRow(it) {
  if (it.meal || (it.opened_days == null && !it.opened_at)) return '';
  const on = !!it.opened_at, n = it.opened_days;
  return `<div class="f"><span style="font-size:.85rem;color:var(--ink-2);font-weight:500">Opened yet?</span>
    <div class="row" style="flex-wrap:wrap;gap:8px"><div class="seg" id="fe-op"><button type="button" data-o="0" class="${on ? '' : 'on'}">Sealed</button><button type="button" data-o="1" class="${on ? 'on' : ''}">Opened</button></div>
      <label class="row" id="fe-od" style="gap:6px" ${on ? '' : 'hidden'}><span class="muted">on</span><input type="date" value="${esc((it.opened_at || '').slice(0, 10))}" style="width:auto"></label></div>
    <small class="muted">${n ? `Once open it keeps about ${n} day${n === 1 ? '' : 's'}, so the use-by moves closer. ` : ''}Using some in a recipe marks it opened.</small></div>`;
}
// The tag on the right of a kitchen row: something bought, or a meal someone cooked.
const ftype = (it) => (isReady(it) ? '<span class="ftype meal" title="Ready-made meal: nothing to cook">Ready</span>'
  : it.meal ? '<span class="ftype meal" title="Homemade meal">Meal</span>' : ''); // bought items need no badge
const eatOne = (it) => it.meal && (countOf(it.qty)?.n || 0) > 1;
// Ate one container of a meal (or the last one / all of it): no "buy again", just Undo.
async function mealUsed(it, all = false) {
  const c = countOf(it.qty);
  const undo = { label: 'Undo', run: async () => { try { await POST('/api/fridge/batch', { action: 'restore', rows: [it] }); toast('Put back'); render(); } catch (err) { fail(err); } } };
  try {
    if (!all && c && c.n > 1) {
      const qty = withCount(c, c.n - 1);
      await PUT(`/api/fridge/${it.id}`, { qty });
      toast(`Ate one ${it.name}: ${qty} left`, 6000, undo);
    } else {
      await DEL(`/api/fridge/${it.id}`);
      toast(`${it.name} all eaten`, 6000, undo);
    }
    render();
  } catch (err) { fail(err); }
}
// The kitchen actions, for My kitchen rows.
const fridgeSub = (it) => { const x = expInfo(it); return [it.qty && esc(it.qty), x.text && `<span class="exp exp-${x.cls}">${x.text}</span>`].filter(Boolean).join(' · '); };
async function fridgeRemove(it) {
  try { const r = await POST('/api/fridge/batch', { ids: [it.id], action: 'delete' }); toast(`Removed ${it.name}`, 6000, undoRows(r)); } catch (err) { fail(err); }
  render();
}
async function fridgeBuyAgain(it) {
  try {
    const r = await POST('/api/grocery', { name: it.name, qty: it.full || it.qty, aisle: it.aisle });
    toast(`${it.name} is on the grocery list`, 6000, { label: 'Undo', run: async () => { try { await POST('/api/grocery/undo', { added: r.added || [], merged: r.merged || [] }); render(); } catch (err) { fail(err); } } });
    render(); // the cart badge
  } catch (err) { fail(err); }
}
async function fridgeUsedUp(it) {
  if (it.meal) return mealUsed(it, true);
  try {
    await POST('/api/fridge/batch', { ids: [it.id], action: 'delete' });
    toast(`${it.name} used up`, 6000, { label: 'Buy again', run: async () => { try { await POST('/api/grocery', { name: it.name, qty: it.full || it.qty, aisle: it.aisle }); toast('Added to the grocery list'); render(); } catch (err) { fail(err); } } });
  } catch (err) { fail(err); }
  render();
}
async function fridgeMove(it, to) {
  try { const r = await POST(`/api/fridge/${it.id}/move`, { location: to }); toast(`${to === 'freezer' ? 'Frozen' : 'Thawing'}: ${expInfo({ ...it, location: to, expires_at: r.expires_at }).text.toLowerCase()}`); render(); } catch (err) { fail(err); }
}
// Opened today: the use-by comes closer for foods that keep less once open; Undo seals it again.
async function fridgeOpened(it) {
  try {
    const r = await POST('/api/fridge/batch', { ids: [it.id], action: 'set', set: { opened_at: todayISO() } });
    const now = (await GET('/api/fridge')).find((i) => i.id === it.id);
    toast(`${it.name} opened${now ? ': ' + expInfo(now).text.toLowerCase() : ''}`, 6000, undoRows(r)); render();
  } catch (err) { fail(err); }
}
const fridgeDesc = (s, it, opt) => (it.meal ? mealDesc(s, it, it.name, opt) : rowDesc(s, it.name, opt));
function fridgeActions(it) {
  const frozen = it.location === 'freezer';
  fridgeDesc(actionSheet(it.name, fridgeSub(it), [
    eatOne(it) && { icon: 'check', label: `Ate one (${it.qty} left)`, run: () => mealUsed(it) },
    it.meal && { icon: 'cal', label: 'Plan it for a day', next: true, run: (s) => planSheet({ date: addDays(todayISO(), 1), leftoverId: it.id, from: s }) },
    it.meal && { icon: 'flame', label: 'How to thaw and reheat', next: true, run: (s) => reheatSheet({ title: it.name, recipe_id: it.recipe_id, src: it, from: s }) },
    { icon: 'check', label: it.meal ? 'All eaten' : 'Used it up', run: () => fridgeUsedUp(it) },
    frozen ? { icon: 'sun', label: 'Thaw in the fridge', run: () => fridgeMove(it, 'fridge') } : { icon: 'snow', label: 'Freeze it', run: () => fridgeMove(it, 'freezer') },
    !it.meal && { icon: 'cart', label: 'Add to grocery list', run: () => fridgeBuyAgain(it) },
    !it.meal && !it.opened_at && it.opened_days != null && !frozen && { icon: 'check', label: `Opened it (keeps ~${it.opened_days} days)`, run: () => fridgeOpened(it) },
    { icon: 'upload', label: 'Share', run: () => shareItem(it.qty ? `${it.name} (${it.qty})` : it.name) },
    { icon: 'edit', label: 'Edit details', next: true, run: (s) => fridgeEdit(it, s) },
    { icon: 'trash', label: 'Tossed it', danger: true, run: () => fridgeRemove(it) },
  ]), it, { menu: true });
}
function fridgeRowGestures(li, it, skip) {
  if (!it) return;
  itemGestures(li, { left: () => fridgeRemove(it), right: () => fridgeBuyAgain(it), rightKeep: true, tap: () => fridgeActions(it), dbl: () => fridgeEdit(it), skip });
}
function fridgeEdit(it, from) {
  const s = sheet(`<h2>${esc(it.name)}</h2><div class="stack">
    <div class="grid2"><label class="f"><span>Item</span><input type="text" id="fe-n" value="${esc(it.name)}"></label><div class="f"><span>Qty</span>${amtField(it.qty, { id: 'fe-q' })}</div></div>
    <div class="f"><span style="font-size:.85rem;color:var(--ink-2);font-weight:500">Meal or item/recipe?</span><div class="seg" id="fe-t"><button type="button" data-t="0" class="${it.meal ? '' : 'on'}">Item</button><button type="button" data-t="1" class="${it.meal ? 'on' : ''}">Meal</button></div></div>
    <div class="f"><span style="font-size:.85rem;color:var(--ink-2);font-weight:500">Where is it stored?</span><div class="seg" id="fe-l">${LOCS.map(([k, l]) => `<button type="button" data-l="${k}" class="${it.location === k ? 'on' : ''}">${l}</button>`).join('')}</div>
      <small class="muted">Moving it works out a new use-by date (frozen keeps for months).</small></div>
    <div class="f" id="fe-sw" ${it.meal ? '' : 'hidden'}><span style="font-size:.85rem;color:var(--ink-2);font-weight:500">How is it put away?</span><div class="seg wrap" id="fe-st">${Reheat.STORED.map(([k, l]) => `<button type="button" data-st="${k}" class="${it.stored === k ? 'on' : ''}">${l}</button>`).join('')}</div>
      <small class="muted">Used for the thaw and reheat steps.</small></div>
    <div class="f" id="fe-pw" ${it.meal ? 'hidden' : ''}><span style="font-size:.85rem;color:var(--ink-2);font-weight:500">How was it packaged?</span><div class="seg wrap" id="fe-p">${PKGS.map(([k, l]) => `<button type="button" data-p="${k}" class="${(it.package || 'fresh') === k ? 'on' : ''}">${l}</button>`).join('')}</div>
      <small class="muted">A frozen pack keeps for months and goes in the freezer; cans and jars keep a long time until opened.</small></div>
    <div class="stack" id="fe-uw" ${it.meal ? 'hidden' : ''} style="gap:10px">
      <div class="grid2"><div class="f"><span>Full container</span>${amtField(it.full, { id: 'fe-full' })}<small class="muted">Remembered for the next one you buy.</small></div>
        <div class="f"><span>How much is left?</span><div class="seg wrap" id="fe-lv">${LEVELS.map(([v, l]) => `<button type="button" data-v="${v}">${l}</button>`).join('')}</div><small class="muted">Sets Qty from the full size.</small></div></div>
      <div class="f"><span>Recipes measure it another way?</span><div class="row" style="flex-wrap:nowrap;gap:6px">${amtField(it.same_as?.[0] || '', { id: 'fe-sa' })}<b>=</b>${amtField(it.same_as?.[1] || '', { id: 'fe-sb' })}</div>
        <small class="muted">E.g. 2 tbsp = 1 oz. Then a recipe's spoonfuls come off the ounces in the jar.</small></div></div>
    <div class="grid2"><label class="f"><span>Bought</span><input type="date" id="fe-b" value="${esc((it.purchased_at || '').slice(0, 10))}"></label>${it.location === 'freezer' ? `<label class="f"><span>Frozen</span><input type="date" id="fe-fz" value="${esc((it.frozen_at || '').slice(0, 10))}"></label>` : ''}</div>
    ${opensRow(it)}
    <label class="f"><span>Use by</span><input type="date" id="fe-x" value="${esc(it.expires_at)}"><small class="muted">Worked out for you${it.kind ? ` (${esc(it.kind)})` : ''}. Changing the bought date works it out again; change this only if you know better.</small></label>
    <label class="f"><span>Description</span><input type="text" id="fe-no" value="${esc(it.note)}" placeholder="e.g. Prego three cheese"></label>
    <div class="row"><span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="fe-s">Save</button></div></div>`, { from });
  fridgeDesc(s, it);
  let meal = it.meal ? 1 : 0, pkg = it.package || 'fresh', stored = it.stored || '', loc = it.location;
  $('#fe-st', s.el).onclick = (e) => { const b = e.target.closest('[data-st]'); if (!b) return; stored = stored === b.dataset.st ? '' : b.dataset.st; $$('#fe-st [data-st]', s.el).forEach((x) => x.classList.toggle('on', x.dataset.st === stored)); };
  $('#fe-t', s.el).onclick = (e) => { const b = e.target.closest('[data-t]'); if (!b) return; meal = Number(b.dataset.t); $$('#fe-t [data-t]', s.el).forEach((x) => x.classList.toggle('on', x === b)); $('#fe-pw', s.el).hidden = $('#fe-uw', s.el).hidden = !!meal; $('#fe-sw', s.el).hidden = !meal; };
  // Full / 3/4 / 1/2 / 1/4: Qty = that much of the full container.
  $('#fe-lv', s.el).onclick = (e) => {
    const b = e.target.closest('[data-v]'); if (!b) return;
    const f = amtParts($('#fe-full', s.el)), n = lastNum(f.qty);
    if (!n || !f.unit) return toast('Fill in the full container first (e.g. 4 oz)');
    const q = $('#fe-q', s.el), sel = $('.amt-u', q), u = unitKey(f.unit);
    if (![...sel.options].some((o) => o.value === u)) sel.add(new Option(u, u));
    $('.amt-n', q).value = fmtFrac(n * Number(b.dataset.v)); sel.value = u;
    $$('#fe-lv [data-v]', s.el).forEach((x) => x.classList.toggle('on', x === b));
  };
  // Sealed / Opened: opened, it keeps only so many days (server shelf_life.opened_days).
  $('#fe-op', s.el)?.addEventListener('click', (e) => {
    const b = e.target.closest('[data-o]'); if (!b) return;
    $$('#fe-op [data-o]', s.el).forEach((x) => x.classList.toggle('on', x === b));
    const d = $('#fe-od', s.el); d.hidden = b.dataset.o !== '1'; if (!d.hidden && !$('input', d).value) $('input', d).value = todayISO();
  });
  $('#fe-p', s.el).onclick = (e) => { const b = e.target.closest('[data-p]'); if (!b) return; pkg = b.dataset.p; $$('#fe-p [data-p]', s.el).forEach((x) => x.classList.toggle('on', x === b)); };
  $('#fe-l', s.el).onclick = (e) => { const b = e.target.closest('[data-l]'); if (!b) return; loc = b.dataset.l; $$('#fe-l [data-l]', s.el).forEach((x) => x.classList.toggle('on', x === b)); };
  $('#fe-s', s.el).onclick = async () => {
    const body = { name: $('#fe-n', s.el).value.trim() || it.name, qty: amtValue($('#fe-q', s.el)), note: $('#fe-no', s.el).value.trim() };
    if (meal !== (it.meal ? 1 : 0)) body.meal = meal;
    if (!meal && pkg !== (it.package || 'fresh')) body.package = pkg === 'fresh' ? '' : pkg;
    if (meal && stored !== (it.stored || '')) body.stored = stored;
    const x = $('#fe-x', s.el).value; if (x && x !== it.expires_at) body.expires_at = x;
    const b = $('#fe-b', s.el).value; if (b && b !== (it.purchased_at || '').slice(0, 10)) body.purchased_at = b;
    const fz = $('#fe-fz', s.el)?.value; if (fz && fz !== (it.frozen_at || '').slice(0, 10)) body.frozen_at = fz;
    if ($('#fe-op', s.el) && !meal) {
      const o = $('#fe-op [data-o="1"]', s.el).classList.contains('on') ? ($('#fe-od input', s.el).value || todayISO()) : '';
      if (o !== (it.opened_at || '').slice(0, 10)) body.opened_at = o;
    }
    if (!meal) {
      const full = amtValue($('#fe-full', s.el)); if (full !== (it.full || '')) body.full = full;
      const a = amtValue($('#fe-sa', s.el)), c = amtValue($('#fe-sb', s.el));
      if (!!a !== !!c) return toast('Fill in both sides, e.g. 2 tbsp = 1 oz');
      if (a && c) body.same_as = [a, c]; else if ((it.same_as || []).length) body.same_as = [];
    }
    // Move first: it works out a new use-by date, and a date typed above still wins.
    try {
      if (loc !== it.location) await POST(`/api/fridge/${it.id}/move`, { location: loc });
      await PUT(`/api/fridge/${it.id}`, body); s.close(); render();
    } catch (e) { fail(e); }
  };
}

// ------------------------------------------------------------------ PHOTO SCAN
// Snap a photo: the PC asks Claude what's in it. Groceries go to a review list for the fridge;
// a plate of food becomes a diary entry with the photo (and optional leftovers in the fridge). See SNAP below for the flow.
// Only devices the owner approved (Settings > Photo scanning, with the PC's ADMIN_PIN) can scan.
const canScan = () => !!S.get('scanToken');
// Before the first scan on a device: where the photo goes, once (backlog item 8, "Photo scanning"). Resolves true to
// go ahead. From Settings (ask = false) it's only shown again, with Close.
function scanNotice(ask = true) {
  if (ask && S.get('scanNoticed')) return Promise.resolve(true);
  return new Promise((resolve) => {
    let go = false;
    const s = sheet(`<h2>${ask ? 'Before your first photo scan' : 'What a photo scan sends'}</h2><div class="stack">
      <p style="margin:0">Your photo goes to your Meal Prep server, which sends it to Anthropic's Claude AI with your recipe titles and today's meal plan, so it can tell what the food is.</p>
      <p style="margin:0">Anthropic uses it only to answer, not to train its AI. The photo isn't kept unless you save it with a diary entry.</p>
      <p style="margin:0">What comes back is an estimate. You check it before anything is saved.</p>
      <p class="muted" style="margin:0">You can turn scanning off for this device in Settings → Photo scanning.</p>
      <div class="row end">${ask ? '<button class="btn" data-close>Cancel</button><button class="btn primary" id="sn-ok">Scan it</button>' : '<button class="btn" data-close>Close</button>'}</div></div>`,
      { onClose: () => resolve(go) });
    if (ask) $('#sn-ok', s.el).onclick = () => { go = true; S.set('scanNoticed', true); s.close(); };
  });
}
let adminPin = ''; // remembered until the page reloads, never stored
function askPin(title, { label = null } = {}) {
  return new Promise((resolve) => {
    let out = null; // however it closes, there's an answer
    const s = sheet(`<h2>${esc(title)}</h2><div class="stack">
      ${label != null ? `<label class="f"><span>Name for this device</span><input type="text" id="pn-l" value="${esc(label)}" placeholder="Sam's phone"></label>` : ''}
      <label class="f"><span>Owner PIN</span><input type="password" id="pn-p" inputmode="numeric" autocomplete="off" value="${esc(adminPin)}"><small class="muted">ADMIN_PIN from the PC's .env.</small></label>
      <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary" id="pn-ok">OK</button></div></div>`, { onClose: () => resolve(out) });
    $('#pn-ok', s.el).onclick = () => { adminPin = $('#pn-p', s.el).value.trim(); const l = $('#pn-l', s.el); out = { pin: adminPin, label: l ? l.value.trim() : '' }; s.close(); };
  });
}
async function newScanToken(label) {
  const a = await askPin('Allow photo scanning', { label });
  if (!a) return null;
  try { return (await POST('/api/scan/devices', { pin: a.pin, label: a.label })).token; } catch (e) { if (e.status === 401) adminPin = ''; fail(e); return null; }
}
async function manageScanDevices() {
  const a = await askPin('Devices that can scan');
  if (!a) return;
  let list;
  try { list = await POST('/api/scan/devices/list', { pin: a.pin }); } catch (e) { if (e.status === 401) adminPin = ''; return fail(e); }
  const s = sheet(`<h2>Devices that can scan</h2>${list.length ? `<ul class="list">${list.map((d) => `<li><div class="grow">${esc(d.label)}<div class="sub">${d.uses || 0} photo${d.uses === 1 ? '' : 's'}${d.last_used ? ' · last ' + fmtWhen(d.last_used) : ''}</div></div><button class="btn sm danger" data-rev="${d.id}">Turn off</button></li>`).join('')}</ul>` : '<p class="muted">None yet.</p>'}
    <div class="row end" style="margin-top:12px"><button class="btn" data-close>Close</button></div>`);
  s.el.onclick = async (e) => {
    const b = e.target.closest('[data-rev]'); if (!b) return;
    try { await POST(`/api/scan/devices/${b.dataset.rev}/revoke`, { pin: a.pin }); b.closest('li').remove(); toast('Turned off. That device can no longer scan.'); } catch (err) { fail(err); }
  };
}
// ------------------------------------------------------------------ HOUSEHOLDS (owner only, with the PIN)
// What a household can share with yours. Shared = one list both households see and change.
const SHARES = [
  ['kitchen', 'Kitchen', 'one fridge, freezer and pantry list'],
  ['grocery', 'Grocery list', 'one shopping list, and the same usual kinds'],
  ['recipes', 'Recipes', 'each can edit the other\'s recipes, one set of stars'],
];
const shareBoxes = (h = {}) => SHARES.map(([k, l, d]) => `<label class="row" style="gap:8px;align-items:flex-start"><input type="checkbox" data-share="${k}"${h['share_' + k] ? ' checked' : ''}><span><b>${l}</b> <span class="muted">· ${d}</span></span></label>`).join('');
const readShares = (el) => Object.fromEntries($$('[data-share]', el).map((b) => [b.dataset.share, b.checked]));
const shareText = (h) => SHARES.filter(([k]) => h['share_' + k]).map(([, l]) => l.toLowerCase()).join(', ');
// The way into a household nobody can sign in to yet: an invite code for its first person.
function householdInvite(name, code, from) {
  const link = inviteURL(code);
  const s = sheet(`<h2>Invite people to ${esc(name)}</h2><div class="stack">
    <p class="muted" style="margin:0">Send this link privately to one person in ${esc(name)}. It works once, for 7 days: they make an account, pick <b>Join a household</b>, and then invite the rest from their own Settings → Invite someone.</p>
    <p class="muted" style="margin:0">It won't be shown again. Manage households can make a new one.</p>
    <label class="row" style="gap:8px"><input type="checkbox" id="hi-scan"> Let them use photo scanning</label>
    <input type="text" readonly value="${esc(link)}" id="hi-l">
    <div class="row end"><button class="btn" data-close>Close</button><button class="btn ${navigator.share ? '' : 'primary'}" id="hi-c">${icon('copy')}Copy</button>${navigator.share ? `<button class="btn primary" id="hi-s">${icon('upload')}Share</button>` : ''}</div></div>`, { from });
  let url = link, scanUrl = null; // one scan device per sheet, however often the box is ticked
  $('#hi-scan', s.el).onchange = async (e) => {
    if (!e.target.checked) { url = link; $('#hi-l', s.el).value = url; return; }
    if (scanUrl) { url = scanUrl; $('#hi-l', s.el).value = url; return; }
    try { const r = await POST('/api/scan/devices', { pin: adminPin, label: `${name} invite` }); url = scanUrl = inviteURL(code, r.token); $('#hi-l', s.el).value = url; }
    catch (err) { e.target.checked = false; if (err.status === 401) adminPin = ''; fail(err); }
  };
  $('#hi-c', s.el).onclick = async () => { try { await navigator.clipboard.writeText(url); toast('Invite link copied'); } catch { $('#hi-l', s.el).select(); } };
  if ($('#hi-s', s.el)) $('#hi-s', s.el).onclick = () => navigator.share({ title: 'Meal Prep', text: `Join ${name} on Meal Prep: open this link and make your account.`, url }).catch(() => {});
}
async function addHousehold() {
  let mine = state.profiles || [];
  if (!mine.length) { try { mine = await loadProfiles(); } catch { /* offline: no one to move */ } }
  let home = 'your household';
  try { home = (await api('/api/household', { nocache: true })).name || home; } catch { /* keep the generic name */ }
  const s = sheet(`<h2>Add a household</h2><div class="stack">
    <label class="f"><span>Name</span><input type="text" id="hn" placeholder="The Smiths"></label>
    <div class="stack" style="gap:6px"><b>Share with ${esc(home)}</b><small class="muted" style="margin-top:-4px">Ticked lists are one list for you and every household that shares it. Unticked ones are its own. You can change this later under Manage households.</small>${shareBoxes()}</div>
    ${mine.length ? `<div class="stack" style="gap:6px"><b>Move people there</b><small class="muted" style="margin-top:-4px">Optional. Their diary and weights go with them.</small>
      ${mine.map((p) => `<label class="row" style="gap:8px"><input type="checkbox" data-mv="${p.id}"> ${esc(p.name)}</label>`).join('')}</div>` : ''}
    <label class="f"><span>Owner PIN</span><input type="password" id="hn-pin" inputmode="numeric" autocomplete="off" value="${esc(adminPin)}"><small class="muted">ADMIN_PIN from the PC's .env.</small></label>
    <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary" id="hn-ok">${icon('plus')}Add household</button></div></div>`);
  $('#hn', s.el).focus();
  $('#hn-ok', s.el).onclick = async () => {
    const name = $('#hn', s.el).value.trim(); if (!name) { $('#hn', s.el).focus(); return toast('Give it a name'); }
    const pin = $('#hn-pin', s.el).value.trim(); if (!pin) { $('#hn-pin', s.el).focus(); return toast('Enter the owner PIN'); }
    const moves = $$('[data-mv]', s.el).filter((b) => b.checked).map((b) => Number(b.dataset.mv));
    let h;
    try { h = await POST('/api/households', { pin, name, share: readShares(s.el) }); adminPin = pin; }
    catch (e) { if (e.status === 401) adminPin = ''; return fail(e); }
    s.close();
    const moved = [];
    for (const pid of moves) {
      try { await POST(`/api/profiles/${pid}/move`, { pin, household_id: h.id }); moved.push(pid); } catch (e) { fail(e); }
    }
    if (moved.length) { if (moved.includes(S.get('profileId'))) dropCopies(); await loadProfiles().catch(() => {}); render(); }
    householdInvite(h.name, h.code);
  };
}
function householdSharing(h, pin, from, done) {
  const s = sheet(`<h2>What ${esc(h.name)} shares</h2><div class="stack">
    <p class="muted" style="margin:0">A shared list is one list for you and every household that shares it. Turning a list on adds ${esc(h.name)}'s items to yours. Turning it off keeps the list with you, and ${esc(h.name)} starts an empty one.</p>
    ${shareBoxes(h)}
    <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary" id="sh-ok">Save</button></div></div>`, { from });
  $('#sh-ok', s.el).onclick = async () => {
    const share = readShares(s.el);
    try { await POST(`/api/households/${h.id}/sharing`, { pin, share }); s.leave(); toast('Sharing saved'); done(share); } catch (e) { fail(e); }
  };
}
async function manageHouseholds() {
  const a = await askPin('Households');
  if (!a) return;
  let list;
  try { list = await POST('/api/households/list', { pin: a.pin }); } catch (e) { if (e.status === 401) adminPin = ''; return fail(e); }
  for (const h of list) h.name = `Household ${h.id}`; // the operator isn't told names
  const others = list.filter((h) => h.id !== 1);
  const mine = state.profiles;
  const people = (h) => (h.people ? `${h.people} ${h.people === 1 ? 'person' : 'people'}` : '');
  const shares = (h) => (shareText(h) ? `Shares ${shareText(h)} with you` : 'Shares nothing with you');
  const s = sheet(`<h2>Households</h2><ul class="list">${list.map((h) => `<li style="flex-wrap:wrap"><div class="grow" style="flex:1 1 200px">${esc(h.name)}${h.id === 1 ? ' (yours)' : ''}<div class="sub">${people(h) || 'No people yet'}</div>${h.id === 1 ? '' : `<div class="sub" data-hshares="${h.id}">${shares(h)}</div>`}</div>
      ${h.id === 1 ? '' : `<button class="btn sm" data-hshare="${h.id}">Sharing</button>${h.has_account ? '' : `<button class="btn sm" data-hkey="${h.id}">New invite link</button>`}${mine.length ? `<button class="btn sm" data-hmove="${h.id}">Move a person here</button>` : ''}<button class="btn sm danger" data-hdel="${h.id}">Remove</button>`}</li>`).join('')}</ul>
    ${others.length ? '' : '<p class="muted">No other households yet.</p>'}
    <div class="row end" style="margin-top:12px"><button class="btn" data-close>Close</button></div>`);
  const byId = (id) => others.find((h) => h.id === Number(id));
  s.el.onclick = async (e) => {
    const k = e.target.closest('[data-hkey]'), m = e.target.closest('[data-hmove]'), d = e.target.closest('[data-hdel]'), sh = e.target.closest('[data-hshare]');
    if (sh) {
      const h = byId(sh.dataset.hshare);
      householdSharing(h, a.pin, s, (share) => {
        for (const [key, on] of Object.entries(share)) h['share_' + key] = on ? 1 : 0;
        const el = $(`[data-hshares="${h.id}"]`, s.el); if (el) el.textContent = shares(h);
      });
    } else if (k) {
      const h = byId(k.dataset.hkey);
      try { householdInvite(h.name, (await POST(`/api/households/${h.id}/invite`, { pin: a.pin })).code, s); } catch (err) { fail(err); }
    } else if (m) {
      const h = byId(m.dataset.hmove);
      const ps = sheet(`<h2>Move a person to ${esc(h.name)}</h2><p class="muted">Their diary and weights go with them. Kitchen, grocery and plan items stay here.</p>
        <label class="f"><span>Person</span><select id="mv-p">${mine.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join('')}</select></label>
        <div class="row end" style="margin-top:12px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="mv-ok">Move</button></div>`, { from: s });
      $('#mv-ok', ps.el).onclick = async () => {
        const pid = Number($('#mv-p', ps.el).value);
        try {
          await POST(`/api/profiles/${pid}/move`, { pin: a.pin, household_id: h.id }); ps.close();
          if (pid === S.get('profileId')) dropCopies();
          await loadProfiles().catch(() => {});
          toast(`Moved to ${h.name}`); render();
        } catch (err) { fail(err); }
      };
    } else if (d) {
      removeHousehold(byId(d.dataset.hdel), a.pin, () => d.closest('li').remove());
    }
  };
}
// Remove a household: what goes and what stays, in the words of _remove_household (server/app.py).
function removeHousehold(h, pin, done) {
  const ul = (l) => `<ul style="margin:4px 0 0;padding-left:20px">${l.filter(Boolean).map((x) => `<li>${x}</li>`).join('')}</ul>`;
  const lists = [['kitchen', 'kitchen'], ['grocery', 'grocery list and prices']], shared = lists.filter(([k]) => h['share_' + k]).map(([, t]) => t);
  const s = sheet(`<h2>Remove ${esc(h.name)}?</h2><div class="stack">
    <div><b>This is deleted for good:</b>${ul([
    h.people ? `${h.people === 1 ? 'Its person' : `Its ${h.people} people`}, with ${h.people === 1 ? 'a' : 'their'} food ${h.people === 1 ? 'diary' : 'diaries'}, weights and details` : '',
    `Its ${lists.filter(([k]) => !h['share_' + k]).map(([, t]) => t + ', ').join('')}meal plan, notes and foods`,
    'Its recipes, also those in the starter library, and all its photos'])}</div>
    <div><b>This stays:</b>${ul([
    'Recipes of theirs that another household has planned or copied. That household can still open them, without the photos this one added. Only you can change them.',
    shared.length ? `The ${shared.join(' and ')} it shares with you: ${shared.length > 1 || shared[0] !== 'kitchen' ? 'they are' : 'it is'} yours` : '',
    h.has_account ? 'Their email sign-ins. They can join another household or start a new one.' : ''])}</div>
    <p style="margin:0"><b>It can't be undone.</b> <span class="muted">Copies stay in the nightly backups for a while, then they are gone too.</span></p>
    <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary danger" id="hr-ok">Remove</button></div></div>`);
  $('#hr-ok', s.el).onclick = async (e) => {
    e.target.disabled = true;
    try {
      const { kept } = await POST(`/api/households/${h.id}/delete`, { pin });
      s.close(); done();
      toast(`Removed ${h.name}.${kept ? ` ${kept === 1 ? '1 recipe stays' : `${kept} recipes stay`} for the households that use ${kept === 1 ? 'it' : 'them'}.` : ''}`, 4000);
    } catch (err) { e.target.disabled = false; fail(err); }
  };
}
// camera=false lets the phone offer the gallery too (a receipt screenshot), not only the camera; 'gallery' skips the camera.
// Two quick taps open it once. Never put this in once(): a camera that is cancelled doesn't answer.
let pickedAt = 0, picking = null; // picking: held on to, or the browser may drop it while the camera is open
function pickPhoto(camera = true) {
  return new Promise((resolve) => {
    if (Date.now() - pickedAt < 600) return;
    pickedAt = Date.now();
    const inp = picking = document.createElement('input');
    inp.type = 'file'; inp.accept = 'image/*'; if (camera === true) inp.setAttribute('capture', 'environment');
    inp.onchange = () => resolve(inp.files[0] || null);
    if (camera) inp.click(); else chooseImage(inp);
  });
}
// Android's picker for a plain image input shows only the gallery, so on a phone ask first: camera or photos.
// Same input either way, so its own change handler runs. Desktops open the file picker as before.
const TOUCH = matchMedia('(pointer: coarse)').matches;
function chooseImage(inp) {
  const open = (cam) => { if (cam) inp.setAttribute('capture', 'environment'); else inp.removeAttribute('capture'); inp._pk = true; inp.click(); inp._pk = false; };
  if (!TOUCH && !inp._find) return open(false); // desktops go straight to the file picker, unless there is a find-online choice
  const s = sheet(`<h2>Add a picture</h2><div class="row" style="flex-direction:column;align-items:stretch;gap:8px">
      ${TOUCH ? `<button class="btn primary" id="pk-cam">${icon('camera')}Take a photo</button>` : ''}<button class="btn ${TOUCH ? '' : 'primary'}" id="pk-gal">${icon('image')}${TOUCH ? 'Choose from photos' : 'Choose a file'}</button>${inp._find ? `<button class="btn" id="pk-web">${icon('search')}Find another online</button>` : ''}</div>
    <div class="row end" style="margin-top:12px"><button class="btn" data-close>Cancel</button></div>`);
  if (TOUCH) $('#pk-cam', s.el).onclick = () => { s.close(true); open(true); };
  $('#pk-gal', s.el).onclick = () => { s.close(true); open(false); };
  if (inp._find) $('#pk-web', s.el).onclick = async (e) => {
    const b = e.currentTarget; b.disabled = true; b.lastChild.textContent = 'Looking...';
    try {
      const file = await inp._find();
      s.close(true);
      const dt = new DataTransfer(); dt.items.add(file); inp.files = dt.files; inp.dispatchEvent(new Event('change'));
    } catch (err) { b.disabled = false; b.lastChild.textContent = 'Find another online'; fail(err); }
  };
}
// Find a picture online, then hold it as a plain file (so it is only saved when the form is) and drop the server's copy.
async function foundFile(find) {
  const res = await find();
  try {
    const blob = await api(`/api/photos/${res.id}/file`, { blob: true });
    return new File([blob], 'found.jpg', { type: blob.type || 'image/jpeg' });
  } finally { DEL(`/api/photos/${res.id}`).catch(() => {}); }
}
// "Upload my own", recipe cover, step picture: the same choice for every one-picture input on the page.
document.addEventListener('click', (e) => {
  const inp = e.target;
  if (!(inp instanceof HTMLInputElement) || inp.type !== 'file' || inp._pk || inp.multiple || inp.accept !== 'image/*' || (!TOUCH && !inp._find)) return;
  e.preventDefault(); chooseImage(inp);
}, true);
// Phone photos are 3-12 MB; 1568 px on the long side is all the model uses, and uploads fast.
async function scanImage(file, max = 1568) {
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' });
    const k = Math.min(1, max / Math.max(bmp.width, bmp.height));
    const c = document.createElement('canvas');
    c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
    return await new Promise((res) => c.toBlob(res, 'image/jpeg', 0.85));
  } catch { return file; }
}
// The photo scan (AI, on the PC): the picture shrunk, sent with what it should look for. Returns { res, blob }.
// pid: the person without the app it is about, so the scan goes by their usual changes and not this person's.
async function scanCall(file, mode, day, blob, pid) {
  blob = blob || await scanImage(file);
  const fd = new FormData();
  fd.append('file', blob, 'photo.jpg'); fd.append('mode', mode); fd.append('day', day || todayISO());
  if (pid) fd.append('profile_id', pid);
  try { return { res: await api('/api/scan', { method: 'POST', body: fd, timeout: 90000 }), blob }; } catch (e) {
    if (e.status === 401) { S.set('scanToken', null); render(); } // turned off by the owner
    throw e;
  }
}
// ------------------------------------------------------------------ SNAP: one picture, and what it is
// A picture on its way through the app: { file, got: { choice: what was read }, jobs: { choice: still being read }, asked (it
// went through "What is it?"), late (its id while it's kept for later), logged (its diary entry), and from where it was
// taken: date, slot, to, diary, pid (whose diary, when that isn't this device's person) }. What was read is kept with it, so going Back and tapping the same choice again never reads
// or pays twice. The sheets it goes through carry it (sheet's shot), so what is saved from any of them can say it was used.
const newShot = (file, more = {}) => ({ file, got: {}, jobs: {}, ...more });
const shotSmall = (p) => (p.small = p.small || scanImage(p.file)); // a promise
const shotUrl = (p) => (p.url = p.url || URL.createObjectURL(p.file));
const shotImg = (p) => `<img class="bigphoto shotpic" src="${shotUrl(p)}" alt="Your picture">`;
// Taken again: the same place in the app, another picture.
async function shotSwap(p, file) {
  const late = p.late;
  Object.assign(p, { file, small: null, url: '', got: {}, jobs: {} });
  if (late) { try { await lateDrop(p); await lateKeep(p); } catch { /* it's still here, only not for later */ } }
}
const wasAsked = (from) => { for (let x = from; x; x = x.from) if (x.what) return true; return false; };
// "Something else" on what a shortcut found: "What is it?" with the same picture.
const elseBtn = (p, from) => (p && !wasAsked(from) ? '<button type="button" class="btn sm" data-else>Something else</button>' : '');
function elseWire(s, p) { const b = $('[data-else]', s.el); if (b) b.onclick = () => whatSheet(p, s); }
const isMeal = (r) => !!(r && r.kind === 'meal' && r.meal), isFood = (r) => !!(r && r.kind === 'groceries' && r.items && r.items.length);

// What can be read off a picture. light: the PC does the work, so it doesn't wait for a text being read on this device.
// got: where the picture keeps its answers. The scan (auto, meal, groceries) is the paid AI: an answer also counts for
// "Identify it", and for what it turned out to be.
const readScan = (mode) => async (p, tick, got) => {
  const { res } = await scanCall(p.file, mode, p.day || p.date, await shotSmall(p), p.pid);
  if (isMeal(res)) got.auto = got.meal = res; else if (isFood(res)) got.auto = got.groceries = res;
  return res;
};
const READS = {
  auto: { title: 'Photo', say: 'Looking at your photo', light: true, run: readScan('auto') },
  meal: { title: 'Meal photo', say: 'Looking at your photo', light: true, run: readScan('meal') },
  groceries: { title: 'Grocery photo', say: 'Looking at your photo', light: true, run: readScan('groceries') },
  receipt: { title: 'Receipt', say: 'Reading the receipt', run: (p, tick) => readReceipt(p.file, tick) },
  label: { title: 'Label', say: 'Reading the label', run: (p, tick) => { const file = p.file; return Label.readLabel(file, tick, (up) => { if (p.file === file) Object.assign(p, { file: up, small: null, url: '' }); }); } },
  barcode: { title: 'Barcode', say: 'Looking for the barcode', light: true, run: (p) => Barcode.read(p.file) },
  list: { title: 'List', say: 'Reading the list', run: (p, tick) => Receipt.readList(p.file, tick) },
  shot: { title: 'Picture', say: 'Reading your picture', run: async (p, tick, got) => {
    const r = await Label.readShot(p.file, tick);
    // No numbers to read: the photo scan, where that's on, in the same go
    return !shotNumbers(r) && canScan() && S.get('scanNoticed') ? { r, scan: await readScan('meal')(p, tick, got) } : { r };
  } },
};
const shotNumbers = (r) => r.kcal != null || r.found >= 2;
// Read it, with a sheet that shows the picture meanwhile; show(result, from) then opens by itself. "Keep going" gives the same
// job to the tray (bgRead). Cancel and Back stop caring, but what it finds is still kept with the picture. failed(e, from):
// what to do when it couldn't be read; without it, "What is it?" with the picture, to try again or choose something else.
function readPhoto(p, kind, from, show, failed = null) {
  if (p.got[kind]) { bg.jobs = bg.jobs.filter((j) => j.shot !== p || j.read !== kind); bgPaint(); return show(p.got[kind], from); }
  const R = READS[kind], got = p.got, jobs = p.jobs;
  let job = jobs[kind], over = false;
  const s = sheet(`<h2 class="row"><span class="spinner"></span><span>${R.say}</span></h2>${shotImg(p)}<p class="muted" id="rd-p" style="margin:10px 0 0">&nbsp;</p>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button>${p.of || (from && from.sticky) ? '' : '<button type="button" class="btn primary" id="rd-go">Keep going</button>'}</div>`, { from, shot: p.of || p, onClose: () => {
    if (over) return;
    bg.jobs = bg.jobs.filter((j) => j !== job); bgPaint();
    if (job.status === 'queued') delete jobs[kind];
  } });
  const front = {
    tick: (x) => { if (x) $('#rd-p', s.el).textContent = `${Math.round(x * 100)}%`; },
    done: (r) => { over = true; s.leave(); show(r, from && from.open ? from : null); },
    fail: (e) => {
      over = true; if (!failed) p.failed = true;
      s.leave(); fail(e);
      if (failed) failed(e, from); else if (!(from && from.what === p)) whatSheet(p, from);
    },
  };
  if (job) { // left with Back or Cancel, or in the tray: this sheet waits for it again
    job.front = front;
    if (!bg.jobs.includes(job)) bg.jobs.push(job);
    bgPaint();
  } else {
    job = jobs[kind] = { kind: 'photo', read: kind, shot: p, title: R.title, light: R.light,
      run: async (tick) => { try { got[kind] = await R.run(p, tick, got); p.failed = false; lateGot(p); return got[kind]; } finally { delete jobs[kind]; } },
      review: (r) => show(r, p.asked ? whatSheet(p) : null),
      onFail: (e) => { p.failed = true; toast(e.message || String(e), 8000, { label: 'Try again', run: () => whatSheet(p) }); } };
    bgRead(job, front);
  }
  if ($('#rd-go', s.el)) $('#rd-go', s.el).onclick = () => { over = true; job.front = null; s.close(); bgPaint(); bgSay(job); };
}

// Snap: the camera (or the photos) opens right in the tap, and the menu stays until there is a picture (a cancelled camera
// never answers).
function snapNow(from, camera = true, pid = 0) { pickPhoto(camera).then((file) => { if (file) whatSheet(newShot(file, { pid }), from); }); }
// "What is it?": what to do with a picture. The AI runs only after Identify it and Groceries, which are there only where
// the scan is on for this device; elsewhere it's typed in, with the picture.
function whatSheet(p, from = null) {
  p.asked = true;
  const s = sheet(`<div id="wh"></div><div class="row end"><button type="button" class="btn" data-close>Cancel</button></div>`, { from, shot: p });
  s.what = p;
  const draw = () => {
    const scan = canScan(), tried = ['auto', 'meal'].filter((k) => p.got[k]), none = scan && tried.length > 0 && !isMeal(p.got.auto) && !isFood(p.got.auto);
    const big = (id, label, ic) => `<button type="button" class="tile big" id="${id}">${icon(ic)}${label}</button>`;
    $('#wh', s.el).innerHTML = `${shotImg(p)}<h2 class="whath">What is it?</h2>
      ${none ? '<p class="muted" style="margin:-6px 0 10px">No food found in it.</p>' : ''}
      ${scan && !none ? big('wh-id', 'Identify it', 'spark') : big('wh-log', 'Log it', 'fork')}
      ${scan && (none ? tried.length < 2 : p.failed) ? `<div class="row whmore">${none ? `<button type="button" class="btn sm" id="wh-re">${icon('spark')}It’s a meal: look again</button>` : `<button type="button" class="btn sm" id="wh-log">${icon('edit')}Type it in</button>`}</div>` : ''}
      <div class="tiles">${tile('wh-rec', 'Receipt', 'receipt', 'recipe')}${tile('wh-lab', 'Food label', 'tag', 'meal')}${tile('wh-bar', 'Barcode', 'barcode')}${scan ? tile('wh-groc', 'Groceries', 'cart') : ''}${tile('wh-list', 'Shopping list', 'list', 'water')}${tile('wh-pic', 'My photo', 'image', 'food')}${tile('wh-late', 'Later', 'clock')}${tile('wh-ready', 'Ready-made meal', 'box', scan ? 'span2' : 'wide')}</div>`;
    const on = (id, run) => { const b = $('#wh-' + id, s.el); if (b) b.onclick = run; };
    const look = (kind) => async () => { if (await scanNotice() && s.open) readPhoto(p, kind, s, scanShow(p)); };
    on('id', look('auto')); on('groc', look('groceries'));
    on('re', look(tried.includes('meal') ? 'auto' : 'meal'));
    on('log', () => typePhoto(p, s));
    on('rec', () => readPhoto(p, 'receipt', s, receiptShow(p)));
    on('lab', () => readPhoto(p, 'label', s, labelShow(p)));
    on('bar', () => readPhoto(p, 'barcode', s, productSheet));
    on('list', () => readPhoto(p, 'list', s, listShow(p)));
    on('pic', () => photoOfSheet(p, s));
    on('ready', () => readySheet({ from: s, shot: p }));
    on('late', () => once('later', async () => {
      if (p.late) { s.close(); return toast('Still waiting under the +'); }
      try { await lateKeep(p); } catch (e) { console.error(e); return toast('This device can’t keep photos right now', 3500); }
      s.close();
      toast('Kept for later', 6000, { label: 'Undo', run: () => lateDrop(p).then(() => toast('Undone'), fail) });
    }));
  };
  s.onBack = draw; draw();
  return s;
}
// ------------------------------------------------------------------ BARCODES
// Read on this device (web/barcode.js), from the camera, a photo or typed. Only the number goes to the server, which knows this
// household's own foods and else asks Open Food Facts. What the product is for is chosen after that (productSheet).
const SCAN_SAY = {
  start: 'Starting the camera…', on: 'Hold the barcode in the frame.', off: 'The camera is off.', dark: 'It’s dark. Get more light on it.',
  slow: 'Nothing yet. Hold it closer, flat and steady, or use a photo or the number.',
  refused: 'The camera isn’t allowed here. Allow it in your browser’s settings for this site, or use a photo or the number.',
  none: 'No camera found. Use a photo or the number.', busy: 'The camera won’t start. Another app may be using it. Use a photo or the number.',
  insecure: 'The camera only works on a secure (https) page. Use a photo or the number.',
  reader: 'The barcode reader couldn’t be loaded. Check your connection, or type the number.',
};
function barcodeSheet(from = null, pid = 0) {
  let last = null; // what was scanned: its number stays in the box, to try again
  const s = sheet(`<h2>Scan a barcode</h2><div class="stack">
    <div class="scanbox" id="sc-box"><video id="sc-v" playsinline muted aria-label="Camera"></video><span class="scanaim" aria-hidden="true"></span><button type="button" class="btn sm" id="sc-light" aria-pressed="false" hidden>${icon('bolt')}Light</button></div>
    <p class="scansay" id="sc-m" role="status"></p>
    <div class="row scanways"><button type="button" class="btn" id="sc-cam" hidden>${icon('camera')}Use the camera</button><button type="button" class="btn" id="sc-pic">${icon('image')}Use a photo</button></div>
    <form id="sc-f"><label class="f"><span>Or type the number under the bars</span><input type="text" inputmode="numeric" id="sc-n" maxlength="20" autocomplete="off"></label></form></div>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn primary" id="sc-go">Look it up</button></div>`, { from, pid, onClose: () => cam.close() });
  const at = (id) => $('#sc-' + id, s.el), box = at('n');
  let lit = false, photo = false; // photo: a picture is being read, so the camera stays off when that sheet goes
  const cam = Barcode.camera(at('v'), {
    onCode: (x) => { navigator.vibrate?.(60); next(x); },
    onState: (name, torch) => {
      const live = ['on', 'dark', 'light', 'slow'].includes(name);
      at('m').textContent = SCAN_SAY[name === 'light' ? 'on' : name];
      at('box').hidden = !live && name !== 'start';
      at('cam').hidden = live || name === 'start' || name === 'insecure';
      if (name === 'on') { lit = false; at('light').hidden = !torch; at('light').setAttribute('aria-pressed', 'false'); }
    },
  });
  const start = () => { at('m').textContent = SCAN_SAY.start; at('box').hidden = false; at('cam').hidden = true; at('light').hidden = true; cam.start(); };
  const off = () => { cam.stop(); at('m').textContent = SCAN_SAY.off; at('box').hidden = true; at('cam').hidden = false; };
  const next = (x) => { last = x; box.value = x.code; off(); productSheet(x, s); };
  at('cam').onclick = start;
  at('light').onclick = async () => { try { await cam.light(!lit); lit = !lit; at('light').setAttribute('aria-pressed', String(lit)); } catch { toast('The light can’t be turned on here'); } };
  // The camera goes off first: a phone's own camera app needs it, and a photo that isn't taken never answers.
  at('pic').onclick = () => { off(); pickPhoto(false).then((file) => { 
    if (!file || !s.open) return;
    const p = newShot(file, { pid });
    off(); photo = true;
    readPhoto(p, 'barcode', s, (x) => (s.open ? next(x) : productSheet(x, null, p)), () => {});
  }); };
  const typed = () => {
    const code = box.value.replace(/[\s-]/g, ''), kind = last && last.code === code ? last.kind : '';
    if (!Barcode.valid(code, kind)) { toast(code ? 'That number isn’t right. Check the digits under the bars.' : 'Type the number under the bars'); box.focus(); return; }
    next({ code, kind });
  };
  at('go').onclick = typed;
  at('f').onsubmit = (e) => { e.preventDefault(); typed(); };
  s.onBack = () => { if (photo) photo = false; else start(); };
  start();
}
// The product with that number: its name and numbers to check or fill in, then what it's for. It is saved on the food list with
// its number (this household's only), so the next scan finds it, corrections and all. What isn't known stays empty: never a 0.
const PRODUCT_MAIN = ['kcal', 'protein_g', 'carbs_g', 'fat_g'];
async function productSheet({ code, kind }, from, shot) {
  const s = sheet(`<div id="pr"><h2 class="row"><span class="spinner"></span><span>Looking it up</span></h2></div><div class="row end"><button type="button" class="btn" data-close>Cancel</button></div>`, { from, shot });
  let res;
  try { res = await api(`/api/foods/barcode?code=${encodeURIComponent(code)}&kind=${encodeURIComponent(kind || '')}`, { nocache: true, timeout: 25000 }); }
  catch (e) {
    if (!s.open) return;
    s.leave();
    return e.network ? toast('No connection to your Meal Prep server. Try again when it’s back.', 4000) : fail(e);
  }
  if (!s.open) return;
  const f = res.food, odd = f?.odd || [], named = (ks) => ks.map((k) => LABEL_FIELDS.find((x) => x[0] === k)[1].toLowerCase()).join(', ');
  const gone = f ? PRODUCT_MAIN.filter((k) => f[k] == null && !odd.includes(k)) : [];
  const theirs = f && f.source !== 'typed', shown = (k, v) => (k === 'kcal' ? Math.round(v) : Math.round(v * 10) / 10);
  const nf = (k) => { const [, l, u] = LABEL_FIELDS.find((x) => x[0] === k), v = f?.[k]; return `<label class="f"><span>${l}${u ? ' ' + u : ''}</span><input type="number" inputmode="decimal" step="any" min="0" data-k="${k}" value="${v == null ? '' : shown(k, v)}"></label>`; };
  const credit = `<a href="https://world.openfoodfacts.org/product/${encodeURIComponent(code)}" target="_blank" rel="noopener">Open Food Facts</a> (<a href="https://opendatacommons.org/licenses/odbl/1-0/" target="_blank" rel="noopener">ODbL</a>)`;
  $('#pr', s.el).innerHTML = `<h2>${f ? 'Check it' : res.down ? 'Add it yourself' : 'Not found: add it'}</h2><div class="stack">
    <p class="muted" style="margin:0">${res.from === 'yours' ? `You saved this one before.${theirs ? ` Numbers from ${credit}.` : ''}` : f ? `From ${credit}, entered by volunteers. Check it against your package.`
    : `${res.down ? 'Open Food Facts isn’t answering now. Go back to try again, or fill' : 'Fill'} it in from the package. The next scan then finds it.`}</p>
    ${gone.length ? `<p class="pnote" id="pr-gone">Missing: ${named(gone)}. Fill in from the package.</p>` : ''}${odd.length ? `<p class="pnote" id="pr-odd">Left out, it can’t be right: ${named(odd)}.</p>` : ''}
    <div class="grid2"><label class="f"><span>Food</span><input type="text" id="pr-n" maxlength="120" value="${esc(f?.name || '')}"></label>
      <label class="f"><span>Brand (optional)</span><input type="text" id="pr-b" maxlength="60" value="${esc(f?.brand || '')}"></label></div>
    <div class="grid2"><label class="f"><span>Serving size</span><input type="text" id="pr-s" maxlength="60" placeholder="1 bar" value="${esc(f?.serving_label || '')}"></label>
      <label class="f"><span>Serving weight g</span><input type="number" inputmode="decimal" step="any" min="0" id="pr-g" placeholder="55" value="${f?.serving_g ?? ''}"></label></div>
    <b>Per serving</b><div class="grid2 g4">${PRODUCT_MAIN.map(nf).join('')}</div>
    <details class="mods"><summary><span class="grow"><b>More numbers</b></span>${icon('down')}</summary><div class="grid2 g4">${LABEL_FIELDS.map((x) => x[0]).filter((k) => !PRODUCT_MAIN.includes(k)).map(nf).join('')}</div></details>
    <h3 style="margin:4px 0 0">What is it for?</h3>
    <div class="tiles">${tile('pr-log', 'Log it', 'fork', 'food')}${tile('pr-kit', 'Kitchen', 'fridge')}${tile('pr-groc', 'Groceries', 'cart')}</div>
    <small class="muted">Barcode ${esc(code)}</small></div>`;
  const at = (id) => $('#pr-' + id, s.el), boxes = $$('[data-k]', s.el), exact = {}, per100 = parseJSON(f?.per100, null);
  // A box holds a rounded number; the exact one is saved while it isn't changed.
  boxes.forEach((i) => { exact[i.dataset.k] = [i.value, f?.[i.dataset.k] ?? null]; });
  // Another serving weight: the numbers nobody typed go with it.
  at('g').onchange = () => {
    const g = Number(at('g').value); if (!per100 || !(g > 0)) return;
    boxes.forEach((i) => { const k = i.dataset.k; if (i.value !== exact[k][0] || per100[k] == null) return; const v = per100[k] * g / 100; i.value = shown(k, v); exact[k] = [i.value, v]; });
  };
  const read = () => {
    const b = { barcode: res.code, name: at('n').value.trim(), brand: at('b').value.trim(), serving: at('s').value.trim(), serving_g: at('g').value || null, package: f?.package || '', ...(!f || f.source === 'typed' ? { typed: true } : { online: true, origin: 'off' }) };
    boxes.forEach((i) => { const [v, x] = exact[i.dataset.k]; b[i.dataset.k] = i.value === v ? x : i.value === '' ? null : Number(i.value); });
    return b;
  };
  let kept = res.from === 'yours' ? f : null, was = kept ? JSON.stringify(read()) : ''; // saved already, as it is here
  const go = (run, eat) => () => once('product', async () => {
    const b = read(), now = JSON.stringify(b);
    if (!b.name) { toast('Give the food a name'); return at('n').focus(); }
    if (eat && b.kcal == null) { toast('Type the calories first'); return $('[data-k=kcal]', s.el).focus(); }
    if (now !== was) { try { kept = (await POST('/api/foods/label', b)).food; was = now; } catch (e) { return fail(e); } }
    if (s.open) await run(kept);
  });
  at('log').onclick = go((food) => logSheet({ date: s.shot?.date || todayISO(), slot: s.shot?.slot, food, from: s }), true);
  at('kit').onclick = go((food) => { kitchenFood(food, s); });
  at('groc').onclick = go((food) => { groceryFood(food, s); });
}
// Typed in, with the picture on the entry.
async function typePhoto(p, from) { logSheet({ date: p.date || todayISO(), slot: p.slot, custom: { photo: await shotSmall(p) }, shot: p, from }); }
// The picture buttons of the other sheets know what it is, so they skip the question.
// Food: recognised by the scan where that's on, else typed in with the picture.
async function foodPhoto(p, from) {
  if (canScan() && await scanNotice()) readPhoto(p, 'meal', from, scanShow(p)); else typePhoto(p, from);
}
// Groceries and Kitchen. to: 'have' or 'buy'.
async function foodsPhoto(file, from, to) {
  const p = newShot(file, { to });
  if (await scanNotice()) readPhoto(p, 'groceries', from, scanShow(p)); else whatSheet(p, from);
}
// A picture from the gallery in the Food sheet (a food app, a menu, a label): read on this device to fill in the numbers.
// One with no numbers to read goes to the photo scan where that's on.
const uploadShow = (p) => ({ r, scan }, from) => {
  if (scan) return scanShow(p)(scan, from);
  if (shotNumbers(r)) return logSheet({ date: p.date, slot: p.slot, custom: { ...r }, shot: p, from });
  if (canScan()) return foodPhoto(p, from); // asks first (scanNotice)
  toast('Couldn’t read any numbers there. Type them in.', 4000);
  typePhoto(p, from);
};
// What the scan found: a meal, food to put away or buy, or nothing.
const scanShow = (p) => (res, from) => {
  if (isMeal(res)) return mealResult(p, res.meal, from);
  if (from && from.found) return toast('No meal found in that photo', 3500); // "It's a meal" on the list of food
  if (isFood(res)) return scanGrocerySheet(res.items, null, { shot: p, from, to: p.to, diary: p.diary, date: p.date, slot: p.slot });
  toast('No food found in that photo', 3500);
  if (!(from && from.what === p)) whatSheet(p, from);
};
// A meal the scan recognised. A plain tap on Log it saves it as it was seen; Details has the portion, the meal, the date,
// the recipe and the leftovers. The second row is for something you made: a new recipe with this picture, the picture on a
// recipe you have, or the food in the kitchen. It stays open after each (New recipe goes to the editor), so one picture can do several.
function mealResult(p, m, from) {
  const pid = writeFor(pidOf(from, p));
  if (!pid) return;
  const e = p.edit = p.edit && p.edit.m === m ? p.edit : { m, name: m.recipe_title || m.description || 'Meal', recipe_id: m.recipe_id || null, slot: p.slot || timeSlot() };
  // The meal it's usually had at, when the scan knows the recipe.
  const known = p.slot || !m.recipe_id ? null : lastSlots(pid).then((x) => { if (x[m.recipe_id]) e.slot = x[m.recipe_id]; if (s.open) paint(); });
  const s = sheet(`${shotImg(p)}
    <div class="row rname"><h2 class="grow" id="rs-n"></h2><button type="button" class="btn icon" id="rs-fix" aria-label="Fix the name" title="Fix the name">${icon('edit')}</button></div>
    <form class="row rname" id="rs-f" hidden><input type="text" class="grow" id="rs-t" aria-label="What it is" autocomplete="off"><button class="btn">OK</button></form>
    <div class="row rsub"><span class="grow" id="rs-k"></span><button type="button" class="btn sm" id="rs-more">${icon('sliders')}Details</button><button type="button" class="btn sm" id="rs-lab" title="Take a picture of the Nutrition Facts on the back, for the real numbers">${icon('camera')}Nutrition label</button>${elseBtn(p, from)}</div>
    <div class="tiles">${tile('rs-log', 'Log it', 'check', 'food')}${tile('rs-get', 'Get recipe', 'book', 'recipe')}${tile('rs-plan', 'Plan it', 'cal', 'meal')}${tile('rs-new', 'New recipe', 'edit', 'recipe')}${tile('rs-pic', 'Recipe photo', 'image', 'food')}${tile('rs-kit', 'To kitchen', 'fridge', 'meal')}</div>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button></div>`, { from, shot: p, sticky: !from });
  const paint = () => {
    const on = !!p.logged, day = p.date && p.date !== todayISO() ? p.date : '';
    $('#rs-n', s.el).textContent = e.name;
    $('#rs-k', s.el).textContent = [m.kcal != null && `${m.label ? '' : 'About '}${round(m.kcal)} kcal${m.label ? ' from the label' : ''}`, e.recipe_id && !m.label && m.mods && modsSummary(m.mods), e.slot, day && fmtDay(day)].filter(Boolean).join(' · ');
    [['log', on, 'Log it', 'Logged'], ['pic', !!p.recipePic, 'Recipe photo', 'Photo added'], ['kit', !!p.kitchen, 'To kitchen', 'In kitchen']].forEach(([id, did, todo, done]) => {
      const b = $('#rs-' + id, s.el);
      b.classList.toggle('done', did); b.lastChild.textContent = did ? done : todo; b.setAttribute('aria-pressed', did);
    });
    $('#rs-more', s.el).hidden = $('#rs-lab', s.el).hidden = $('#rs-fix', s.el).hidden = on;
    $('[data-close]', s.el).textContent = shotSaved(p) ? 'Done' : 'Cancel';
    if (shotSaved(p)) s.sticky = false;
    if (on) { $('#rs-f', s.el).hidden = true; $('#rs-n', s.el).parentElement.hidden = false; }
  };
  p.paint = () => { if (s.open) paint(); };
  s.onBack = paint; paint(); elseWire(s, p);
  const name = (on) => { $('#rs-f', s.el).hidden = !on; $('#rs-n', s.el).parentElement.hidden = on; };
  const typed = () => { // a name typed over what the scan recognised: then it isn't that recipe either
    if ($('#rs-f', s.el).hidden) return;
    const t = $('#rs-t', s.el).value.trim();
    if (t && t !== e.name) { e.name = t; e.recipe_id = null; if (p.recipePic) p.recipePic.renamed = true; }
    name(false); paint();
  };
  $('#rs-fix', s.el).onclick = () => { name(true); $('#rs-t', s.el).value = e.name; $('#rs-t', s.el).focus(); };
  $('#rs-f', s.el).onsubmit = (ev) => { ev.preventDefault(); typed(); };
  $('#rs-more', s.el).onclick = () => { typed(); scanMealSheet(p, m, e, s); };
  $('#rs-lab', s.el).onclick = () => { typed(); labelOf(p, m, e, s); };
  $('#rs-log', s.el).onclick = () => { typed(); if (!p.logged) once('log', async () => {
    if (known) await known;
    try { await logMeal(p, m, { date: p.date || todayISO(), slot: e.slot, text: e.name + (m.amt || ''), recipe_id: e.recipe_id, servings: (e.recipe_id && m.servings) || 1, ...mealNumbers(m) }); } catch (err) { fail(err); }
  }); };
  const day = () => (p.date > todayISO() ? p.date : todayISO());
  const which = async () => pickRecipe({ title: 'Which one?', q: e.name, first: e.recipe_id, photo: await shotSmall(p), date: day(), from: s, shot: p });
  $('#rs-get', s.el).onclick = () => { typed(); which(); };
  // Straight to the day when it can only be one recipe; else the person picks.
  $('#rs-plan', s.el).onclick = () => { typed(); once('which', async () => {
    const all = await GET('/api/recipes').catch(() => []), near = recipeMatches(e.name, all, true);
    const r = all.find((x) => x.id === e.recipe_id) || near.find((x) => squash(x.title) === squash(e.name)) || (near.length === 1 ? near[0] : null);
    if (!s.open) return;
    if (r) planSheet({ date: day(), recipe: r, from: s }); else await which();
  }); };
  $('#rs-new', s.el).onclick = () => { typed(); once('which', async () => {
    const file = await shotSmall(p); if (!s.open) return;
    s.close(); newRecipe({ title: capFirst(e.name), file, shot: p, kitchen: !p.kitchen });
  }); };
  $('#rs-pic', s.el).onclick = () => { typed(); if (!p.recipePic) once('which', async () => {
    const photo = await shotSmall(p); if (!s.open) return;
    pickRecipe({ title: 'Photo for which recipe?', q: e.name, first: e.recipe_id, photo, from: s, shot: p,
      pick: (r, ps) => once('photo', async () => { try { if (await recipePhoto(p, r)) ps.leave(); } catch (err) { fail(err); } }) });
  }); };
  $('#rs-kit', s.el).onclick = () => { typed(); if (p.kitchen) return;
    mealSheet({ name: capFirst(e.name), recipe_id: e.recipe_id || (p.recipePic && !p.recipePic.renamed ? p.recipePic.id : null), unit: 'serving', from: s, saved: (id, name, loc) => {
      p.kitchen = id; p.paint?.(); shotUsed(p);
      toast(`${name} is in the ${loc}`, 6000, undoBtn(async () => { await DEL(`/api/fridge/${id}`); p.kitchen = 0; p.paint?.(); shotUnused(p); }), '#/fridge');
      refresh();
    } });
  };
}
// The food's name without how much of it: "Pepperoni flatbread, about a quarter of the pizza".
const justFood = (t) => t.replace(/,?\s+(about|around|roughly|approximately)\s.*$/i, '');
// The back of the package of what the scan found: a second picture, read on this device. Its numbers take the place of the
// estimate; the front stays the meal's picture. m is changed itself, so Log it, Details and a picture kept for later have them.
function labelOf(p, m, e, s, done = null) {
  pickPhoto(false).then((file) => {
    if (!file || !s.open) return;
    const use = (food, n, amt) => {
      Object.assign(m, { label: true, amt, description: food, recipe_id: null, recipe_title: '', servings: 1, portion_note: '' });
      for (const k of ENTRY_KEYS) m[k] = n[k];
      if (p.recipePic && food !== e.name) p.recipePic.renamed = true;
      e.name = food; e.recipe_id = null; lateGot(p);
      if (done) done();
    };
    const name = justFood(e.name), b = newShot(file, { of: p });
    readPhoto(b, 'label', s, labelShow(b, { name, use, note: m.portion_note || e.name.slice(name.length).replace(/^,?\s+/, '') }), () => {});
  });
}
// The picture on a recipe you have. Your own recipe gets it as its cover; another household's only gets it among its
// photos, seen by yours. Undo puts back the cover (and your vote) it had. False when the question was answered with no.
async function recipePhoto(p, { id }) {
  const r = await api(`/api/recipes/${id}`, { nocache: true });
  if (r.mine && r.library && !(await confirmSheet(`Use it as the picture of ${r.title}? Everyone sees it.`, 'Use it'))) return false;
  const pid = await uploadEntryPhoto(await shotSmall(p), { recipe_id: id });
  let cover = 0;
  if (r.mine) {
    try { cover = (await PUT(`/api/recipes/${id}`, { cover_photo_id: pid })).cover_photo_id; } catch (e) { await DEL(`/api/photos/${pid}`).catch(() => {}); throw e; }
  }
  p.recipePic = { id }; p.paint?.(); shotUsed(p);
  toast(!r.mine ? `Added to the photos of ${r.title}` : cover === pid ? `${r.title} has your picture` : 'Photo added, but another one has more votes', 6000, undoBtn(async () => {
    await DEL(`/api/photos/${pid}`);
    const voted = r.photos.find((x) => x.my_vote), old = r.photos.find((x) => x.id === r.cover_photo_id);
    if (r.mine && voted) await POST(`/api/photos/${voted.id}/vote`);
    if (r.mine && old && (await api(`/api/recipes/${id}`, { nocache: true })).cover_photo_id !== old.id) await PUT(`/api/recipes/${id}`, { cover_photo_id: old.id });
    p.recipePic = null; p.paint?.(); shotUnused(p);
  }), `#/recipe/${id}`);
  refresh();
  return true;
}
// The scan never knows the sugars, a label does.
const mealSugars = (m) => Object.fromEntries(['sugar_g', 'added_sugar_g'].filter((k) => m[k] != null).map((k) => [k, m[k]]));
const mealNumbers = (m) => ({ ...Object.fromEntries(['kcal', 'protein_g', 'carbs_g', 'fat_g'].map((k) => [k, m[k] == null ? null : Math.round(m[k])])), ...mealSugars(m) });
// The meal in the diary with its picture (private: not in the gallery), and what was left over in the kitchen. All of it or
// nothing; Undo takes all of it back.
async function logMeal(p, m, entry, left) {
  const fd = new FormData(), pid = p.pid || profileId();
  fd.append('file', await shotSmall(p), 'meal.jpg'); fd.append('kind', 'meal'); fd.append('caption', entry.text);
  const ph = await api('/api/photos', { method: 'POST', body: fd, timeout: 60000 });
  let r = null, lo = null;
  try {
    r = await POST('/api/diary', { profile_id: pid, note: m.portion_note || '', photo_id: ph.id, ...entry, ...(entry.recipe_id && m.mods && !m.label ? { mods: m.mods } : {}) });
    if (left) lo = await POST('/api/fridge', { ...left, location: 'fridge', meal: true });
  } catch (e) { await DEL(r ? `/api/diary/${r.id}` : `/api/photos/${ph.id}`).catch(() => {}); throw e; }
  p.logged = r.id; p.paint?.(); shotUsed(p);
  toast(`${entry.text} logged${forWho(pid)}${lo ? ', leftovers in the kitchen' : ''}`, 6000, undoBtn(async () => {
    await DEL(`/api/diary/${r.id}`); p.logged = 0; p.paint?.(); shotUnused(p);
    if (lo) await DEL(`/api/fridge/${lo.id}`);
  }), diaryPage(entry.date, pid));
  refresh();
}
// My photo: the picture for a recipe (this household's), a food (this household's; everyone's when the owner uploads it) or
// a meal in the diary.
function photoOfSheet(p, from) {
  const s = sheet(`<div class="planhead"><img class="qpic lg" src="${shotUrl(p)}" alt="Your picture"><h2 class="grow">Photo of</h2></div>
    ${searchBox('ph-q', 'Recipe, food or meal')}<div class="qrows" id="ph-l"><p class="muted"><span class="spinner"></span></p></div>
    <div class="row end"><button type="button" class="btn" data-close>Cancel</button></div>`, { from, shot: p });
  const box = $('#ph-q', s.el), list = $('#ph-l', s.el), pid = s.pid || profileId(), today = todayISO();
  let meals = [], recipes = [], foods = [], shown = [], ready = false, seq = 0, wait = 0;
  const day = (d) => (d === today ? 'Today' : d === addDays(today, -1) ? 'Yesterday' : fmtDay(d, { month: 'short', day: 'numeric' }));
  const put = async (text, up, undo) => {
    const id = await uploadEntryPhoto(await shotSmall(p), up);
    s.close(); shotUsed(p);
    toast(text, 6000, undoBtn(async () => { await (undo ? undo(id) : DEL(`/api/photos/${id}`)); shotUsed(p, false); }), up.recipe_id ? `#/recipe/${up.recipe_id}` : null);
    refresh();
  };
  const ofMeal = (e) => async () => {
    if (e.photo_id && !(await confirmSheet('Replace the picture it has now?', 'Replace'))) return;
    const id = await uploadEntryPhoto(await shotSmall(p), { tie: false, caption: entryName(e) });
    try { await PUT(`/api/diary/${e.id}`, { photo_id: id }); } catch (err) { await DEL(`/api/photos/${id}`).catch(() => {}); throw err; }
    s.close(); shotUsed(p);
    // the picture it had is gone from the PC, so that can't be undone
    toast('Picture added', e.photo_id ? 2400 : 6000, e.photo_id ? null : undoBtn(async () => { await PUT(`/api/diary/${e.id}`, { photo_id: null }); shotUsed(p, false); }), diaryPage(e.date, pid));
    refresh();
  };
  const ofFood = (name) => async () => {
    const mine = await isOwner();
    if (mine && !(await confirmSheet(`Use it as the picture of ${name}? Everyone sees it.`, 'Use it'))) return;
    await put(`${name} has your picture${mine ? '' : ' (only your household sees it)'}`, { item: name });
  };
  const draw = () => {
    if (!ready) return;
    const t = box.value.trim(), had = new Set();
    const rs = t ? recipeMatches(t, recipes, true).slice(0, 5) : recipes.filter((r) => r.last_eaten).sort((a, b) => b.last_eaten.localeCompare(a.last_eaten)).slice(0, 5);
    const fs = foods.filter((f) => { const k = squash(shortFood(f)); return !had.has(k) && had.add(k); }).slice(0, 8);
    shown = [...(t ? meals.filter((e) => titleHas(entryName(e), t)) : meals).slice(0, t ? 4 : 6).map((e) => ({ name: entryName(e), sub: `${day(e.date)}, ${e.slot.toLowerCase()}`, pic: itemPic(entryName(e), e.photo_id), run: ofMeal(e) })),
      ...rs.map((r) => ({ name: r.title, sub: 'Recipe', pic: recipePic(r), run: () => put(`Added to ${r.title}`, { recipe_id: r.id }) })),
      ...fs.map((f) => ({ name: shortFood(f), sub: 'Food', pic: itemPic(shortFood(f)), run: ofFood(shortFood(f)) })),
      ...(t && !had.has(squash(t)) ? [{ name: capFirst(t), sub: 'As a food', pic: itemPic(t), run: ofFood(capFirst(t)) }] : [])];
    list.innerHTML = shown.map((x, i) => qrow(`data-i="${i}"`, x.pic, x.name, esc(x.sub), GO)).join('') || '<p class="muted">Type a recipe, a food or a meal.</p>';
    hydratePhotos(list);
  };
  box.oninput = () => {
    foods = []; draw(); clearTimeout(wait);
    const t = box.value.trim(), my = ++seq;
    if (t.length > 1) wait = setTimeout(async () => { const fs = await api('/api/foods?q=' + encodeURIComponent(t) + '&limit=20', { nocache: true }).catch(() => []); if (my === seq && s.open) { foods = fs; draw(); } }, 180);
  };
  list.onclick = (e) => { const b = e.target.closest('[data-i]'); if (b) once('photo', async () => { try { await shown[b.dataset.i].run(); } catch (err) { fail(err); } }); };
  Promise.all([GET(`/api/diary?profile_id=${pid}&start=${addDays(today, -13)}&end=${today}`).catch(() => []), GET('/api/recipes').catch(() => [])]).then(([d, r]) => {
    meals = d.filter(entryName).sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id); recipes = r; ready = true; draw();
  });
}

// Later: pictures that wait on this device (IndexedDB) until there's time for them, only for the person who took them.
// They're counted on the +, and on top of its menu. One leaves when something was done with it (shotUsed); all of them go
// on sign-out and when the device is forgotten.
const later = { list: [], who: null };
const lateMe = () => (signedIn() && S.get('profileId') ? `${S.get('profileId')}@${apiBase()}` : '');
function lateStore(run) {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open('mealprep', 1);
    open.onupgradeneeded = () => open.result.createObjectStore('later', { keyPath: 'id', autoIncrement: true });
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const db = open.result, t = db.transaction('later', 'readwrite'), q = run(t.objectStore('later'));
      t.oncomplete = () => { db.close(); resolve(q && q.result); };
      t.onabort = () => { db.close(); reject(t.error); };
    };
  });
}
const lateCount = () => addBadge(later.list.length);
// Whose pictures these are is looked at each time the bar is drawn; another person's (or nobody's) are deleted.
async function lateLoad() {
  const who = later.who = lateMe();
  later.list = []; lateCount();
  try {
    if (!who) return void await lateClear();
    const all = await lateStore((o) => o.getAll());
    if (who !== lateMe()) return;
    const other = all.filter((x) => x.who !== who);
    if (other.length) await lateStore((o) => other.forEach((x) => o.delete(x.id)));
    later.list = all.filter((x) => x.who === who).map((x) => newShot(new File([x.data], 'photo.jpg', { type: x.type }), { late: x.id, at: x.at, got: x.got || {}, asked: true, pid: x.pid || 0 }));
  } catch (e) { console.warn('no photos kept for later here', e); }
  lateCount();
}
function lateClear() { later.list = []; lateCount(); return lateStore((o) => o.clear()); }
// Bigger than the scan needs: a receipt or a label still has to be readable.
async function lateKeep(p) {
  const pic = await scanImage(p.file, 2600), who = lateMe(), at = p.at || Date.now();
  p.late = await lateAdd(pic, who, at, p.got, p.pid);
  p.at = at;
  if (who === lateMe()) { later.list.push(p); later.list.sort((a, b) => a.at - b.at); lateCount(); }
}
async function lateAdd(pic, who, at, got, pid = 0) {
  const data = await pic.arrayBuffer();
  return lateStore((o) => o.add({ who, at, type: pic.type || 'image/jpeg', data, got: plain(got), pid }));
}
const plain = (x) => JSON.parse(JSON.stringify(x));
async function lateDrop(p) {
  const id = p.late; if (!id) return;
  p.late = 0; later.list = later.list.filter((x) => x !== p); lateCount();
  await lateStore((o) => o.delete(id));
}
// Cancel on a waiting picture means it isn't wanted any more. Back, or a tap outside, leaves it waiting.
function lateCancel(p) {
  if (p.late) lateDrop(p).then(() => toast('Photo removed', 6000, { label: 'Undo', run: () => lateKeep(p).then(() => toast('Undone'), fail) }), fail);
}
// What was read off one that waits is kept with it too, so a reload doesn't pay for it again.
function lateGot(p) {
  if (p.late) lateStore((o) => { const q = o.get(p.late); q.onsuccess = () => { if (q.result) o.put({ ...q.result, got: plain(p.got) }); }; }).catch(() => {});
}
// Something was saved from this picture (used = false: that was undone): it no longer waits, or it does again.
function shotUsed(p, used = true) {
  if (!p) return;
  if (used && p.late) { p.wasLate = true; lateDrop(p).catch(() => {}); } else if (!used && p.wasLate) { p.wasLate = false; lateKeep(p).catch(() => {}); }
}
// What the result sheet saved from it. Undoing one of several leaves the picture used.
const shotSaved = (p) => !!(p.logged || p.recipePic || p.kitchen);
const shotUnused = (p) => { if (!shotSaved(p)) shotUsed(p, false); };
// The menu's top row, and the list when there are several.
function lateRow(s) {
  const n = later.list.length, box = $('#ad-wait', s.el);
  box.innerHTML = n ? `<button type="button" class="waitrow" id="ad-late"><img src="${shotUrl(later.list[0])}" alt=""><span class="grow">${n} photo${n === 1 ? '' : 's'} waiting</span>${GO}</button>` : '';
  if (n) $('#ad-late', s.el).onclick = () => (later.list.length === 1 ? whatSheet(later.list[0], s) : lateSheet(s));
}
function lateSheet(from) {
  const s = sheet(`<h2>Photos waiting</h2><div id="lt"></div><div class="row end"><button type="button" class="btn" data-close>Cancel</button></div>`, { from });
  const draw = () => {
    if (!later.list.length) return s.leave();
    $('#lt', s.el).innerHTML = later.list.map((p, i) => {
      const d = new Date(p.at), day = isoDate(d);
      return `<div class="laterow"><button type="button" class="qrow" data-i="${i}"><img class="qpic lg" src="${shotUrl(p)}" alt=""><span class="grow"><b>${day === todayISO() ? 'Today' : fmtDay(day)}</b><span class="sub">${d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</span></span>${GO}</button>
        <button type="button" class="btn icon" data-rm="${i}" aria-label="Remove this photo" title="Remove">${icon('trash')}</button></div>`;
    }).join('');
  };
  $('#lt', s.el).onclick = (e) => {
    const b = e.target.closest('[data-i]'), rm = e.target.closest('[data-rm]');
    if (b) whatSheet(later.list[b.dataset.i], s);
    if (rm) once('later', async () => {
      const p = later.list[rm.dataset.rm]; if (!p) return;
      try { await lateDrop(p); } catch (err) { return fail(err); }
      toast('Photo removed', 6000, { label: 'Undo', run: () => lateKeep(p).then(() => { toast('Undone'); if (s.open) draw(); }, fail) });
      draw();
    });
  };
  s.onBack = draw; draw();
}

// Receipt: read on this device by Tesseract.js (web/receipt.js), no AI and nothing uploaded but the
// item names, which the PC sorts into fridge/freezer/pantry with use-by dates (non-food dropped).
async function receiptImport(from = null) {
  const file = await pickPhoto(false);
  if (file) { const p = newShot(file); readPhoto(p, 'receipt', from, receiptShow(p)); }
}
async function readReceipt(file, progress) {
  const r = await Receipt.readReceipt(file, progress);
  // Lines this household named before (fixed in this sheet, or renamed on Prices) read the same way again.
  const known = r.items.length ? await POST('/api/prices/names', { items: r.items.map((i) => ({ code: i.code || '', raw: i.raw })) }).catch(() => null) : null;
  if (known) r.items.forEach((i, n) => { if (known.names[n]) { i.name = known.names[n]; i.known = true; } });
  return { r, items: r.items.length ? (await POST('/api/fridge/preview', { items: r.items, date: r.date })).items : [] };
}
const receiptShow = (p) => async ({ r, items }, from) => {
  if (!items.length && !r.items.some((i) => i.price)) {
    const s = sheet(`<h2>No groceries found</h2><p class="muted">Couldn't read any food items on that receipt. A straight, well-lit photo of just the receipt works best, or a screenshot of a digital receipt.</p>
      <div class="row end" style="margin-top:12px">${elseBtn(p, from)}<button class="btn" data-close>Close</button><button class="btn primary" id="rc-again">Try another</button></div>`, { from, shot: p });
    elseWire(s, p);
    $('#rc-again', s.el).onclick = () => pickPhoto(false).then(async (file) => { if (file) { await shotSwap(p, file); if (from) s.leave(); else s.close(); readPhoto(p, 'receipt', from, receiptShow(p)); } });
    return;
  }
  // Items ticked into the cart on the grocery list: the receipt covers them, so they leave the list.
  const cart = await GET('/api/grocery').then((g) => g.filter((i) => i.checked)).catch(() => []);
  if (from && !from.open) return;
  scanGrocerySheet(items, null, { receipt: true, date: r.date && r.date <= todayISO() ? r.date : todayISO(), prices: r.items.filter((i) => i.price), total: r.total, adds: r.adds, store: r.store || '', cart, shot: p, from });
};
// Nutrition Facts label: read on this device (web/label.js, the receipt reader, no AI), checked in a sheet,
// then saved to the food catalog (POST /api/foods/label) so recipe estimates use the package's numbers.
// pre = { name, qty, unit } from what was typed; onAdd({ qty, unit, item }).
const LABEL_FIELDS = [['kcal', 'Calories', ''], ['fat_g', 'Fat', 'g'], ['sat_fat_g', 'Saturated fat', 'g'], ['carbs_g', 'Carbs', 'g'],
  ['fiber_g', 'Fiber', 'g'], ['sugar_g', 'Sugars', 'g'], ['added_sugar_g', 'Added sugars', 'g'], ['protein_g', 'Protein', 'g'], ['sodium_mg', 'Sodium', 'mg'],
  ['cholesterol_mg', 'Cholesterol', 'mg'], ['potassium_mg', 'Potassium', 'mg']];
async function labelFood(pre, onAdd, from) {
  const file = await pickPhoto(false);
  if (!file) return;
  if (from) from.close();
  bgRead({ kind: 'label', title: pre.name ? `${pre.name} label` : 'Label', run: (p) => Label.readLabel(file, p), review: (r) => labelFoodSheet(r, pre, onAdd) });
}
function labelFoodSheet(r, pre, onAdd) {
  const sv = (r.serving || '').match(/^([\d\s/.½¼¾⅓⅔]+)\s*(.*)$/), pk = (r.package || '').match(/^([\d.]+)\s*(fl oz|oz|lb|kg|g|ml|l)$/i);
  const amt0 = pre.qty || pre.unit ? { qty: pre.qty || '', unit: pre.unit || '' } : pk ? { qty: pk[1], unit: pk[2] } : r.package ? { qty: '1', unit: r.package }
    : sv ? { qty: sv[1].trim(), unit: sv[2] } : { qty: '', unit: '' };
  const amt = (({ qty, unit }) => ({ qty, unit }))(fixIng(amt0));
  const nf = ([k, l, u]) => `<label class="f"><span>${l}${u ? ' ' + u : ''}</span><input type="number" inputmode="decimal" step="any" min="0" data-k="${k}" value="${r[k] ?? ''}"></label>`;
  const s = sheet(`<h2>Food from a label</h2>
    <p class="muted">${r.found ? 'Check the numbers against the label: the reader can misread one.' : 'Couldn’t read a Nutrition Facts panel there. Type the numbers in, or try a closer, straighter photo of just the panel.'}</p>
    <div class="stack">
      <div class="grid2"><label class="f"><span>Food</span><input type="text" id="lb-n" placeholder="e.g. Black beans" value="${esc(pre.name || '')}"></label>
        <label class="f"><span>Brand (optional)</span><input type="text" id="lb-b" value=""></label></div>
      <div class="grid2"><label class="f"><span>Serving size</span>${amtField(r.serving, { id: 'lb-s' })}</label>
        <label class="f"><span>Serving weight g</span><input type="number" inputmode="decimal" step="any" min="0" id="lb-g" placeholder="55" value="${r.serving_g ?? ''}"></label></div>
      <label class="f"><span>Package</span>${pkgField(r.package, { id: 'lb-p' })}</label>
      <b>Per serving</b>
      <div class="grid2 g4">${LABEL_FIELDS.map(nf).join('')}</div>
      <b>In this recipe</b>
      <div class="grid2"><label class="f"><span>Amount</span><input type="text" class="amt-n" id="lb-q" placeholder="1" value="${esc(amt.qty)}"></label>
        <label class="f"><span>Unit</span>${unitSelect(amt.unit, { id: 'lb-u' })}</label></div>
      <small class="muted">Saved to the food list, so this recipe's calories (and any other recipe using it) come from the label. The serving weight in grams is what makes that work.</small>
      ${r.text ? `<details><summary class="muted">What the reader saw</summary><pre style="white-space:pre-wrap;font-size:12px">${esc(r.text)}</pre></details>` : ''}
      <div class="row end"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn" id="lb-again">${icon('camera')}Another photo</button><button type="button" class="btn primary" id="lb-go">Add ingredient</button></div></div>`);
  const el = s.el, v = (id) => $('#' + id, el).value.trim();
  if (!pre.name) $('#lb-n', el).focus();
  $('#lb-again', el).onclick = () => labelFood({ ...pre, name: v('lb-n') || pre.name }, onAdd, s);
  $('#lb-go', el).onclick = async () => {
    const name = v('lb-n');
    if (!name) { toast('Give the food a name'); $('#lb-n', el).focus(); return; }
    const body = { name, brand: v('lb-b'), serving: amtValue($('#lb-s', el)), serving_g: v('lb-g') || null, package: pkgValue($('#lb-p', el)) };
    $$('[data-k]', el).forEach((i) => { body[i.dataset.k] = i.value === '' ? null : Number(i.value); });
    try { await POST('/api/foods/label', body); } catch (e) { return fail(e); }
    s.close();
    onAdd({ qty: v('lb-q'), unit: unitFor(v('lb-u'), v('lb-q')), item: name });
    toast(`Saved ${name} to the food list`);
  };
}
// A grocery row and a receipt line name the same food: one's words (plurals folded, sizes and the like left out)
// are all in the other's ("Eggs" and "large brown eggs"). Only pre-ticks the In your cart list; the person checks it.
const FOOD_SKIP = new Set('fresh large small medium organic whole lb oz ct pk pack bag box can jar each the and of with'.split(' '));
const foodWords = (n) => (String(n || '').toLowerCase().match(/[a-z]+/g) || []).map((w) => w.length > 3 && w.endsWith('ies') ? w.slice(0, -3) + 'y'
  : w.length > 3 && w.endsWith('oes') ? w.slice(0, -2) : w.length > 2 && w.endsWith('s') && !w.endsWith('ss') ? w.slice(0, -1) : w).filter((w) => !FOOD_SKIP.has(w));
function sameFoodName(a, b) {
  const wa = foodWords(a), wb = foodWords(b);
  if (!wa.length || !wb.length) return false;
  return wa.every((w) => wb.includes(w)) || wb.every((w) => wa.includes(w));
}
function scanGrocerySheet(items, blob, opts) {
  const prices = opts.prices || [], cart = opts.cart || [], p = opts.shot;
  const onReceipt = (g) => items.find((it) => sameFoodName(g.name, it.name));
  const cartRow = (g) => { const m = onReceipt(g);
    return `<li class="scanrow" data-g="${g.id}"><input type="checkbox" class="sc-cart" ${m ? 'checked' : ''} aria-label="${esc(g.name)} is on this receipt">
    <div class="grow"><div>${esc(g.name)}${g.qty ? ` <span class="muted">· ${esc(g.qty)}</span>` : ''}</div><small class="muted">${m ? `On the receipt as ${esc(m.name)}` : 'Not found on the receipt: tick it if it is there'}</small></div></li>`; };
  const paidOf = (raw) => (prices.find((p) => p.raw === raw) || {}).price;
  const knownOf = (raw) => (prices.find((p) => p.raw === raw) || {}).known;
  const row = (it, i) => `<li class="scanrow" data-i="${i}"><input type="checkbox" class="sc-on" checked aria-label="Add ${esc(it.name)}">
    <div class="grow stack" style="gap:6px"><div class="grid2"><input type="text" class="sc-n" value="${esc(it.name)}" aria-label="Item">${amtField(it.qty, { cls: 'sc-q' })}</div>
    <div class="row" style="gap:8px"><select class="sc-l" style="width:auto">${LOCS.map(([k, l]) => `<option value="${k}" ${it.location === k ? 'selected' : ''}>${l}</option>`).join('')}</select><span class="muted sc-x" style="font-size:.8rem"></span></div>
    ${it.raw ? `<small class="muted">On the receipt: ${esc(it.raw)}${paidOf(it.raw) ? ` · <b>${money(paidOf(it.raw))}</b>` : ''}${knownOf(it.raw) ? ' · your name for it' : ''}</small>` : ''}</div></li>`;
  let buy = opts.to === 'buy'; // a picture (not a receipt) can also be of things to buy
  const s = sheet(`<h2>${icon(opts.receipt ? 'cart' : 'camera')} Found ${items.length} item${items.length === 1 ? '' : 's'}${opts.receipt ? ' on the receipt' : ''}</h2>
    ${opts.receipt ? '' : `<div class="gbtns two" id="sc-to" role="group" aria-label="What to do with them">${[['have', 'I have it'], ['buy', 'To buy']].map(([k, l]) => `<button type="button" class="chip gbtn" data-to="${k}">${l}</button>`).join('')}</div>`}
    <p class="muted" style="margin-top:0">Untick anything wrong, fix names or amounts, then add.${prices.length ? ' A name you fix is remembered for the next receipt.' : ''}</p>
    ${opts.receipt ? `<div class="grid2" style="margin-bottom:8px"><label class="f"><span>Bought on</span><input type="date" id="sc-date" value="${opts.date}" max="${todayISO()}"></label>
      ${prices.length ? `<label class="f"><span>Store</span><input type="text" id="sc-store" list="sc-stores" value="${esc(opts.store)}" placeholder="e.g. Giant" autocomplete="off"><datalist id="sc-stores"></datalist></label>` : ''}</div>
      ${prices.length ? `<label class="row" style="gap:8px;margin-bottom:8px"><input type="checkbox" id="sc-pr" checked><span>Save the prices of all ${prices.length} items (${money(prices.reduce((t, p) => t + p.price, 0))}) for <a href="#/prices">Prices</a></span></label>` : ''}
      ${prices.length && opts.total ? `<p class="muted" style="margin:0 0 8px">${opts.adds ? `Matches the receipt's total, ${money(opts.total)}.` : `<b>Doesn't add up to the receipt's total, ${money(opts.total)}.</b> A price or an item may be misread.`}</p>` : ''}` : ''}
    <ul class="list">${items.map(row).join('')}</ul>
    ${cart.length ? `<h3 style="margin:14px 0 4px">In your cart (${cart.length})</h3>
      <p class="muted" style="margin-top:0">Ticked ones are on this receipt, so they come off your grocery list and only the receipt's line goes in the kitchen. Unticked ones stay in your cart.</p>
      <ul class="list">${cart.map(cartRow).join('')}</ul>` : ''}
    <div class="row" style="margin-top:12px">${p && !opts.receipt ? `<button class="btn sm" id="sc-meal">It's a meal</button>` : ''}${elseBtn(p, opts.from)}<span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="sc-add">Add to kitchen</button></div>`, { wide: true, sticky: true, from: opts.from, shot: p, pid: 0 });
  s.found = true; elseWire(s, p);
  const upd = () => {
    $$('.scanrow', s.el).forEach((li) => {
      const it = items[li.dataset.i], loc = $('.sc-l', li).value;
      $('.sc-x', li).textContent = expInfo({ location: loc, expires_at: it.expires[loc] }).text;
      li.classList.toggle('off', !$('.sc-on', li).checked);
      $('.sc-l', li).parentElement.hidden = buy;
    });
    $$('#sc-to [data-to]', s.el).forEach((b) => { const on = (b.dataset.to === 'buy') === buy; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
    const n = $$('.sc-on', s.el).filter((c) => c.checked).length, pr = $('#sc-pr', s.el)?.checked;
    const nc = $$('.sc-cart', s.el).filter((c) => c.checked).length;
    $$('.sc-cart', s.el).forEach((c) => c.closest('li').classList.toggle('off', !c.checked));
    $('#sc-add', s.el).textContent = n ? (buy ? `Add ${n} to list` : `Add ${n} to kitchen`) : pr ? 'Save prices' : nc ? 'Clear cart items' : 'Nothing ticked';
    $('#sc-add', s.el).disabled = !n && !pr && !nc;
  };
  s.el.addEventListener('change', upd); upd();
  if ($('#sc-to', s.el)) $('#sc-to', s.el).onclick = (e) => { const b = e.target.closest('[data-to]'); if (b) { buy = b.dataset.to === 'buy'; upd(); } };
  // The store read off the receipt's top, matched to one already used ("Kimberton Whole Fo" -> the saved name).
  if ($('#sc-store', s.el)) GET('/api/prices/stores').then((known) => {
    $('#sc-stores', s.el).innerHTML = known.map((k) => `<option value="${esc(k)}">`).join('');
    const m = storeMatch($('#sc-store', s.el).value, known);
    if (m) $('#sc-store', s.el).value = m;
  }).catch(() => {});
  if ($('#sc-meal', s.el)) $('#sc-meal', s.el).onclick = () => readPhoto(p, 'meal', s, scanShow(p));
  $('#sc-add', s.el).onclick = () => once('found', async () => {
    const chosen = $$('.scanrow', s.el).filter((li) => $('.sc-on', li).checked)
      .map((li) => ({ name: $('.sc-n', li).value.trim(), qty: amtValue($('.sc-q', li)), location: $('.sc-l', li).value })).filter((x) => x.name);
    const savePrices = $('#sc-pr', s.el)?.checked, store = $('#sc-store', s.el)?.value.trim();
    if (savePrices && !store) { toast('Which store is the receipt from?'); $('#sc-store', s.el).focus(); return; }
    try {
      if (buy) {
        const r = await POST('/api/grocery', { items: chosen.map(({ name, qty }) => ({ name, qty })) });
        s.close(); listed(r, `${chosen.length} item${chosen.length === 1 ? '' : 's'} on the list`, p);
        return refresh();
      }
      let said = '';
      if (savePrices) {
        // Every priced line, food or not; a name fixed above is used for its line.
        const named = Object.fromEntries($$('.scanrow', s.el).map((li) => [items[li.dataset.i].raw, $('.sc-n', li).value.trim()]));
        const pr = await POST('/api/prices/receipt', { store, date: $('#sc-date', s.el).value, items: prices.map((p) => {
          const q = String(p.qty || '').match(/^([\d.]+)\s*(lb|kg)$/), name = named[p.raw] || p.name;
          return { name, raw: p.raw, code: p.code || '', paid: p.price, regular: p.regular ?? null, qty: q ? Number(q[1]) : p.count || 1, unit: q ? q[2] : 'ea',
            fixed: !!named[p.raw] && named[p.raw] !== p.name };
        }) });
        said = pr.saved ? `Saved ${pr.saved} price${pr.saved === 1 ? '' : 's'} at ${pr.store}` : pr.skipped ? 'Those prices were already saved' : '';
      }
      const covered = $$('.sc-cart', s.el).filter((c) => c.checked).map((c) => Number(c.closest('li').dataset.g));
      if (!chosen.length && !covered.length) { s.close(); shotUsed(p); toast(said || 'Nothing saved', 2400, null, said ? '#/prices' : null); return render(); }
      const r = await POST('/api/fridge/bulk', { items: chosen, date: opts.receipt ? $('#sc-date', s.el).value : '', ...(covered.length ? { cart: covered } : {}) });
      s.close(); shotUsed(p);
      const cleared = r.cleared || [];
      const what = [r.ids.length && `Added ${r.ids.length} to the kitchen`, cleared.length && `${cleared.length} cart item${cleared.length === 1 ? '' : 's'} off the list`].filter(Boolean).join(', ');
      toast(`${what}${said ? '. ' + said : ''}`, 6000, { label: 'Undo', run: async () => { try {
        for (const id of r.ids) await DEL(`/api/fridge/${id}`);
        if (cleared.length) await POST('/api/grocery/restore', { rows: cleared });
        shotUsed(p, false);
        toast(cleared.length ? 'Undone: back in your cart' : 'Removed from the kitchen'); render();
      } catch (e) { fail(e); } } }, r.ids.length ? '#/fridge' : '#/grocery');
      render();
      // A picture taken from the food diary: it's in the kitchen now, and some of it may be what's being eaten.
      if (opts.diary && !opts.receipt && r.ids.length) eatOffer(r.ids.map((id, i) => ({ id, ...chosen[i] })), opts, p ? await shotSmall(p) : blob);
    } catch (e) { fail(e); }
  });
}
// After a food diary picture went to the kitchen: log some of it now. The amount eaten comes off the kitchen
// (logSheet's kitchen step). With one item the picture goes with it, as that food's picture.
function eatOffer(items, { date, slot, shot }, blob) {
  const pid = pidOf(null, shot);
  const s = sheet(`<h2>Eating some now?</h2>
    <p class="muted" style="margin-top:0">${items.length === 1 ? 'It’s' : 'They’re'} in your kitchen. Pick what you’re having and how much, and that much comes off what’s in the kitchen.</p>
    <ul class="list">${items.map((x) => `<li data-k="${x.id}" style="cursor:pointer"><div class="grow">${esc(x.name)}${x.qty ? `<div class="sub">${esc(x.qty)}</div>` : ''}</div><span class="btn sm primary">Log some</span></li>`).join('')}</ul>
    <div class="row end" style="margin-top:12px"><button class="btn" data-close>Close</button></div>`, { pid });
  $('.list', s.el).onclick = (e) => {
    const li = e.target.closest('[data-k]'); if (!li) return;
    logSheet({ date: date || todayISO(), slot, kitchen: Number(li.dataset.k), photo: blob && items.length === 1 ? { file: blob } : undefined, from: s, pid });
  };
}
// Details of a meal the scan recognised (mealResult's e: its name, recipe and meal so far): how much, when, the recipe link and
// the leftovers. Log it goes back to the result.
const FROM_LABEL = 'From the label, for the servings you had.';
function scanMealSheet(p, m, e, from) {
  const num = (id, label, v, exact) => `<label class="f"><span>${label}</span><input type="number" step="any" min="0" id="${id}" value="${v == null ? '' : exact ? v : round(v)}"></label>`;
  const link = !!e.recipe_id;
  const s = sheet(`<h2>Log this meal for ${esc((personOf(p.pid) || currentProfile()).name)}</h2>
    <div class="stack" style="margin-top:10px">
      <label class="f"><span>What it is</span><input type="text" id="sm-t" value="${esc(link ? m.description || e.name : e.name + (m.amt || ''))}"></label>
      ${m.recipe_id ? `<p style="margin:0">Looks like <a href="#/recipe/${m.recipe_id}">${esc(m.recipe_title)}</a>. <label style="display:inline-flex;gap:6px;align-items:center"><input type="checkbox" id="sm-r" ${link ? 'checked' : ''}> link it</label></p>` : ''}
      ${m.portion_note ? `<p class="muted" style="margin:0;font-size:.85rem">${esc(m.portion_note)}</p>` : ''}
      <div class="grid2"><label class="f"><span>Meal</span><select id="sm-slot">${SLOTS.map((x) => `<option ${x === e.slot ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
        <label class="f"><span>Date</span><input type="date" id="sm-d" value="${p.date || todayISO()}"></label></div>
      <div class="grid2">${m.recipe_id ? num('sm-s', 'Servings', m.servings, true) : ''}${num('sm-k', 'Calories', m.kcal)}</div>
      <div class="grid2">${num('sm-p', 'Protein g', m.protein_g)}${num('sm-c', 'Carbs g', m.carbs_g)}</div>
      <div class="grid2">${num('sm-f', 'Fat g', m.fat_g)}<span></span></div>
      <button type="button" class="btn sm" id="sm-lab" style="align-self:flex-start">${icon('camera')}Nutrition label</button>
      <small class="muted" id="sm-h">${m.label ? FROM_LABEL : 'Amounts are estimates from the photo. Adjust if you know better.'}</small>
      <label class="row" style="gap:8px"><input type="checkbox" id="sm-lo"> Save leftovers to the kitchen</label>
      <div class="grid2 hide" id="sm-lob"><label class="f"><span>Leftovers</span><input type="text" id="sm-lon" value="Leftovers: ${esc(e.name)}"></label><div class="f"><span>How much</span>${amtField('', { id: 'sm-loq' })}</div></div>
      <div class="row end"><button class="btn" data-close>Cancel</button><button class="btn primary" id="sm-save">${icon('check')}Log it</button></div>
    </div>`, { wide: true, from });
  const per1 = (v) => (typeof v === 'number' && m.servings ? v / m.servings : null); // per serving; unknown stays unknown, never 0
  const per = m.recipe_id ? { k: per1(m.kcal), p: per1(m.protein_g), c: per1(m.carbs_g), f: per1(m.fat_g) } : null;
  if (per && $('#sm-s', s.el)) $('#sm-s', s.el).oninput = (ev) => { // servings changed: rescale the recipe's numbers
    const n = +ev.target.value || 0;
    [['sm-k', 'k'], ['sm-p', 'p'], ['sm-c', 'c'], ['sm-f', 'f']].forEach(([id, k]) => { if (per[k] != null) $('#' + id, s.el).value = round(per[k] * n); });
  };
  $('#sm-lab', s.el).onclick = () => {
    const t = $('#sm-t', s.el).value.trim();
    labelOf(p, m, t && !m.amt ? Object.assign(e, { name: t }) : e, s, () => {
      const set = (id, v) => { const i = $('#' + id, s.el); i.defaultValue = i.value = v ?? ''; };
      set('sm-t', e.name + (m.amt || ''));
      [['sm-k', 'kcal'], ['sm-p', 'protein_g'], ['sm-c', 'carbs_g'], ['sm-f', 'fat_g']].forEach(([id, k]) => set(id, m[k] == null ? '' : round(m[k])));
      $('#sm-r', s.el)?.closest('p').remove(); $('#sm-s', s.el)?.closest('label').remove(); // it's the package now, not the recipe
      $('#sm-h', s.el).textContent = FROM_LABEL;
    });
  };
  $('#sm-lo', s.el).onchange = (ev) => $('#sm-lob', s.el).classList.toggle('hide', !ev.target.checked);
  $('#sm-save', s.el).onclick = () => once('log', async () => {
    const val = (id) => { const v = $('#' + id, s.el)?.value; return v === '' || v == null ? null : +v; };
    const text = $('#sm-t', s.el).value.trim() || m.description, linked = m.recipe_id && $('#sm-r', s.el)?.checked;
    const date = $('#sm-d', s.el).value || todayISO(), slot = $('#sm-slot', s.el).value;
    try {
      await logMeal(p, m, { date, slot, text, recipe_id: linked ? m.recipe_id : null, servings: linked ? (val('sm-s') ?? 1) : 1, kcal: val('sm-k'), protein_g: val('sm-p'), carbs_g: val('sm-c'), fat_g: val('sm-f'), ...($('#sm-c', s.el).value === $('#sm-c', s.el).defaultValue ? mealSugars(m) : {}) },
        $('#sm-lo', s.el).checked ? { name: $('#sm-lon', s.el).value.trim() || 'Leftovers: ' + text, qty: amtValue($('#sm-loq', s.el)) } : null);
      Object.assign(e, { slot, recipe_id: linked ? m.recipe_id : null, name: linked ? m.recipe_title || text : text }); m.amt = ''; p.date = date; // the amount is in the name now
      s.leave();
    } catch (err) { fail(err); }
  });
}

// ------------------------------------------------------------------ PLAN
function weekStart(iso) { const d = new Date(iso + 'T12:00:00'); const dow = (d.getDay() + 6) % 7; return addDays(iso, -dow); }
// "This week", "Next week", "Last week", else the Monday's date.
function weekLabel(start) {
  const now = weekStart(todayISO());
  return start === now ? 'This week' : start === addDays(now, 7) ? 'Next week' : start === addDays(now, -7) ? 'Last week' : fmtDay(start, { month: 'short', day: 'numeric' });
}
// A month calendar where each row is a week; tapping one picks its Monday.
function weekSheet(start, go) {
  const s = sheet(`<h2>Choose a week</h2><div id="cal"></div>
    <div class="row end" style="margin-top:12px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="cal-now">This week</button></div>`);
  let month = addDays(start, 3).slice(0, 7); // the month most of the week is in
  const pick = (iso) => { s.close(); go(iso); };
  const draw = () => {
    const first = month + '-01';
    const rows = [];
    for (let w = weekStart(first); w.slice(0, 7) <= month; w = addDays(w, 7)) rows.push(w);
    $('#cal', s.el).innerHTML = `<div class="row" style="justify-content:space-between"><button class="btn sm icon" id="cal-p" aria-label="Previous month">${icon('left')}</button><strong>${fmtDay(first, { month: 'long', year: 'numeric' })}</strong><button class="btn sm icon" id="cal-n" aria-label="Next month">${icon('right')}</button></div>
      <div class="calrow calhead">${['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => `<span>${d}</span>`).join('')}</div>
      ${rows.map((w) => `<button type="button" class="calrow ${w === start ? 'sel' : ''}" data-week="${w}" aria-label="Week of ${fmtDay(w, { month: 'long', day: 'numeric' })}">${[...Array(7)].map((_, i) => { const d = addDays(w, i); return `<span class="${d.slice(0, 7) === month ? '' : 'out'} ${d === todayISO() ? 'today' : ''}">${Number(d.slice(8))}</span>`; }).join('')}</button>`).join('')}`;
    const step = (n) => { month = addDays(first, n).slice(0, 7); draw(); };
    $('#cal-p', s.el).onclick = () => step(-1); $('#cal-n', s.el).onclick = () => step(31);
    $$('[data-week]', s.el).forEach((b) => b.onclick = () => pick(b.dataset.week));
  };
  draw();
  $('#cal-now', s.el).onclick = () => pick(weekStart(todayISO()));
}
// Why a meal is suggested on the Plan page, in the order the server ranks them.
const whySuggested = (r) => [!r.times && (state.tryNew || r.tier === 4) ? 'new' : ['', '', 'have some', 'usual'][r.tier], haveText(r)].filter(Boolean).join(' · ').replace(/^./, (c) => c.toUpperCase());
async function viewPlan(main) {
  const start = state.planWeek || weekStart(todayISO()); // in memory only: opening the app shows this week
  const end = addDays(start, 6);
  const [plan, ideas, kitchen] = await Promise.all([GET(`/api/plan?start=${start}&end=${end}`), GET('/api/ideas?limit=-1').catch(() => []), GET('/api/fridge').catch(() => [])]);
  const days = [...Array(7)].map((_, i) => addDays(start, i));
  const today = todayISO(), tomorrow = addDays(today, 1);
  // What's already in this person's diary, so Log it isn't offered twice.
  const eaten = profileId() && start <= today ? await GET(`/api/diary?profile_id=${profileId()}&start=${start}&end=${end < today ? end : today}`).catch(() => []) : [];
  const logged = (x) => eaten.some((e) => e.date === x.date && e.slot === x.slot && (x.recipe_id ? e.recipe_id === x.recipe_id
    : !!x.note && !e.recipe_id && (e.text || '').toLowerCase().startsWith(x.note.toLowerCase())));
  // Tomorrow's meals still in the freezer: a reminder to thaw them tonight (tomorrow can be next week).
  const soon = start <= today && today <= end ? (tomorrow <= end ? plan : await GET(`/api/plan?start=${tomorrow}&end=${tomorrow}`).catch(() => [])) : [];
  const thaw = soon.filter((x) => x.date === tomorrow && frozenLo(x));
  const thawCard = thaw.map((x) => `<div class="thawnote">${icon('snow')}<span class="grow">Tomorrow's ${esc(x.slot.toLowerCase())}, <b>${esc(x.recipe_title || x.note)}</b>, is in the freezer. Move it to the fridge tonight to thaw.</span><button class="btn sm" data-thaw="${x.id}">Move it</button><button class="btn sm" data-reheat="${x.id}">How</button></div>`).join('');
  // Meals in My kitchen (ready-made or leftovers) with some not planned yet.
  const waiting = end < today ? [] : kitchen.filter((it) => it.meal && (mealLeft(it) ? mealLeft(it).free > 0 : !(it.planned || []).length))
    .sort((a, b) => (a.expires_at || '9').localeCompare(b.expires_at || '9'));
  const readyCard = !waiting.length ? '' : `<div class="card" id="readycard" style="margin-bottom:12px"><div class="section-title" style="margin-top:0"><h2>Ready to eat</h2><button class="btn sm primary" id="sched">${icon('cal')}Plan days</button></div>
    <p class="muted" style="margin:0 0 6px;font-size:.85rem">In My kitchen and not planned yet. Tap one to pick its day.</p>
    <ul class="list">${waiting.slice(0, 8).map((it) => { const c = mealLeft(it), x = expInfo(it); return `<li data-wait="${it.id}" tabindex="0" style="cursor:pointer"><div class="grow">${esc(it.name)}<div class="sub">${[isReady(it) ? 'ready-made' : 'leftovers', c ? `${c.free} to plan` : '', x.text ? `<span class="exp exp-${x.cls}">${x.text}</span>` : ''].filter(Boolean).join(' · ')}</div></div>${PLUS}</li>`; }).join('')}</ul>
    ${waiting.length > 8 ? `<p class="muted" style="margin:6px 0 0;font-size:.85rem">And ${waiting.length - 8} more.</p>` : ''}</div>`;
  // Suggested meals (not sides) that aren't already in this week. None for a week that's over.
  const planned = new Set(plan.map((x) => x.recipe_id));
  const mains = ideas.filter((r) => isMain(r) && !planned.has(r.id));
  const known = mains.filter((r) => r.tier !== 4);
  const sugg = state.tryNew ? mains.filter((r) => !r.times) : known.length ? known : mains;
  const shown = sugg.slice(0, state.suggN || 5);
  const suggCard = end < today || !ideas.length ? '' : `<div class="card" id="sugg" style="margin-bottom:12px"><div class="section-title" style="margin-top:0"><h2>Suggested meals</h2>${newChip()}</div>
    <ul class="list">${shown.map((r) => `<li data-sugg="${r.id}" tabindex="0" style="cursor:pointer"><div class="grow">${esc(r.title)}<div class="sub">${esc(whySuggested(r))}</div></div>${PLUS}</li>`).join('') || '<li class="muted">Nothing left to suggest this week.</li>'}</ul>
    ${sugg.length > shown.length ? '<button class="btn sm ghost" id="sugg-more">Show more</button>' : ''}</div>`;
  main.innerHTML = topbar('Meal plan', `<div class="row" style="gap:4px"><button class="btn sm icon" id="pw" aria-label="Previous week">${icon('left')}</button><button class="btn sm" id="tw" title="Choose a week">${weekLabel(start)}</button><button class="btn sm icon" id="nw" aria-label="Next week">${icon('right')}</button></div>`) + `
    <p class="muted" style="margin-top:-4px">${fmtDay(start, { month: 'long', day: 'numeric' })} to ${fmtDay(end, { month: 'long', day: 'numeric' })}</p>
    <div class="row" style="margin-bottom:12px"><button class="btn primary" id="wk2g" ${plan.length ? '' : 'disabled'}>${icon('cart')}Add this week to grocery list</button><button class="btn" id="fill">${icon('spark')}Fill empty dinners with ideas</button><button class="btn" id="readyadd" title="Meals you don't cook: a delivery box (Factor, CookUnity...) or food from family">${icon('box')}Add ready-made meals</button></div>
    ${thawCard}${readyCard}${suggCard}
    ${plan.length ? '<p class="muted hint">Tap a meal for options. Swipe left to remove, right once it\'s made.</p>' : ''}
    <div class="week">${days.map((d) => {
      const xs = plan.filter((p) => p.date === d);
      const kc = xs.reduce((s, x) => s + (x.kcal_per_serving || 0), 0);
      return `<div class="day ${d === today ? 'today' : ''}"><h3><a class="dayhead" href="${d === today ? '#/diary' : '#/diary/' + d}" title="Open the food diary for this day"><span>${fmtDay(d)}</span>${kc ? `<span>${round(kc)} kcal/pp</span>` : ''}</a></h3>
        ${xs.map((x) => `<div class="pitem swipe ${catClass(x.category)} ${x.made_at ? 'made' : ''}" data-pid="${x.id}" tabindex="0">${swipeBg('check', x.leftover ? 'Ate it' : 'Made it')}<div class="swipe-in"><div class="grow"><span class="ptitle">${esc(x.recipe_title || x.note)}</span><div class="muted" style="font-size:.75rem">${esc(x.slot)}${loTag(x)} · ${x.kcal_per_serving ? round(x.kcal_per_serving) + ' kcal' : 'no kcal set'}${x.repeat_id ? ' · every day' : ''}${frozenLo(x) ? ' · in the freezer' : ''}${x.made_at ? (x.leftover ? ' · eaten' : ' · made') : ''}${logged(x) ? ' · logged' : ''}</div></div>${DOTS}</div></div>`).join('')}
        <button class="btn sm ghost" data-addplan="${d}">${icon('plus')}Add</button></div>`;
    }).join('')}</div>`;
  const go = (iso) => { state.planWeek = iso === weekStart(todayISO()) ? null : iso; render(); };
  $('#pw').onclick = () => go(addDays(start, -7)); $('#nw').onclick = () => go(addDays(start, 7)); $('#tw').onclick = () => weekSheet(start, go);
  $$('[data-addplan]').forEach((b) => b.onclick = () => planSheet({ date: b.dataset.addplan }));
  // A suggestion goes on the first day still without a dinner; the sheet lets the day be changed.
  const free = days.find((d) => d >= today && !plan.some((p) => p.date === d && p.slot === 'Dinner')) || (start > today ? start : today);
  $$('[data-sugg]', main).forEach((li) => {
    li.onclick = () => planSheet({ date: free, recipe: ideas.find((r) => r.id === Number(li.dataset.sugg)) });
    li.onkeydown = (e) => { if (e.key === 'Enter') li.onclick(); };
  });
  const planFrom = start > today ? start : today;
  $('#readyadd').onclick = () => readySheet({ date: planFrom });
  if ($('#sched')) $('#sched').onclick = () => scheduleSheet({ start: planFrom });
  $$('[data-wait]', main).forEach((li) => {
    li.onclick = () => planSheet({ date: free, leftoverId: Number(li.dataset.wait) });
    li.onkeydown = (e) => { if (e.key === 'Enter') li.onclick(); };
  });
  if ($('#sugg [data-trynew]')) $('#sugg [data-trynew]').onclick = () => { state.tryNew = !state.tryNew; state.suggN = 0; ideaDeck.start = 0; render(); };
  if ($('#sugg-more')) $('#sugg-more').onclick = () => { state.suggN = shown.length + 10; render(); };
  const byId = (id) => plan.find((y) => String(y.id) === id);
  const said = (x, s) => mealDesc(s, x, x.note || '', { menu: true });
  // Same gestures as the food rows. A swipe slides the row away, so redraw afterwards: that puts it back
  // if the removal was cancelled or failed.
  $$('[data-pid]', main).forEach((el) => {
    const x = byId(el.dataset.pid);
    const made = async () => { await madePlan(x); render(); };
    const remove = async () => { await unplanMeal(x, false); render(); };
    itemGestures(el, { right: x.made_at ? null : made, left: remove, tap: () => said(x, actionSheet(x.recipe_title || x.note || 'Meal', `${esc(x.slot)} · ${fmtDay(x.date)} · ${fmtNum(x.servings)} serving${x.servings == 1 ? '' : 's'}`, [
      !x.made_at && (madeAtOnce(x) ? { icon: 'check', label: x.leftover ? 'Ate it' : 'Made it', run: made } : { icon: 'check', label: 'Made it', next: true, run: (s) => once('made', () => madePlan(x, s)) }),
      x.leftover && !x.made_at && { icon: 'flame', label: 'How to thaw and reheat', next: true, run: (s) => reheatPlan(x, s) },
      x.date <= today && (x.recipe_id || x.note) && profileId() && !logged(x) && { icon: 'plus', label: 'Log it', next: true, run: (s) => logPlanned(x, s) },
      x.recipe_id && { icon: 'book', label: 'Open recipe', run: () => { location.hash = `#/recipe/${x.recipe_id}`; } },
      { icon: 'diary', label: 'Open this day in the food diary', run: () => { location.hash = x.date === today ? '#/diary' : '#/diary/' + x.date; } },
      { icon: 'trash', label: 'Remove from plan', danger: true, run: remove },
    ])) });
  });
  const soonById = (id) => soon.find((y) => String(y.id) === id);
  $$('[data-thaw]', main).forEach((b) => b.onclick = () => { const x = soonById(b.dataset.thaw); if (x.source) fridgeMove({ ...x.source, meal: 1 }, 'fridge'); });
  $$('[data-reheat]', main).forEach((b) => b.onclick = () => reheatPlan(soonById(b.dataset.reheat)));
  // Meals are shopped for when they're planned; this catches ones planned before that.
  $('#wk2g').onclick = async () => {
    try {
      const res = await POST('/api/plan/shop', { start, end });
      if (!res.meals) return toast('Already done: planning a meal adds what it needs');
      toast(`${res.meals} meal${res.meals === 1 ? '' : 's'}: ${shopText(res)}`, 6000, res.ids.length ? { label: 'Undo', run: () => undoGrocery(res) } : null, '#/grocery');
    } catch (e) { fail(e); }
  };
  $('#fill').onclick = async () => {
    const empty = days.filter((d) => d >= today && !plan.some((p) => p.date === d && p.slot === 'Dinner'));
    if (!empty.length) return toast('Every dinner this week is planned');
    // Asked again for each day: the last pick has set food aside and now counts as recent.
    // With Try something new on, only never-had ones. One not yet in this week wins over a repeat.
    const used = new Set(planned);
    const next = async () => {
      const xs = await api('/api/ideas?limit=-1&good_for=Dinner', { nocache: true });
      const all = xs.filter(isMain); // not a side on its own
      const want = all.filter((r) => (state.tryNew ? !r.times : r.tier !== 4));
      const pool = want.length ? want : all.length ? all : xs;
      const r = pool.find((x) => !used.has(x.id)) || pool[0];
      if (r) used.add(r.id);
      return r;
    };
    if (!(await next())) return toast('No recipes are marked good for dinner yet');
    used.clear(); planned.forEach((id) => used.add(id));
    const all = { ids: [], added: [], merged: [], from_fridge: [] };
    for (const d of empty) {
      const r = await next(); if (!r) break;
      const res = await POST('/api/plan', { date: d, slot: 'Dinner', recipe_id: r.id, servings: 2 });
      if (res.shop) for (const k in all) all[k].push(...res.shop[k]);
    }
    toast(`Planned ${empty.length} dinners: ${shopText(all)}`, 6000, all.ids.length ? { label: 'Undo list', run: () => undoGrocery(all) } : null, all.ids.length ? '#/grocery' : null); render();
  };
}
// Dinner is what gets planned most, so it's the default for anything that suits it or doesn't say.
const planSlot = (r) => (isDrink(r) ? 'Drinks' : !goodFor(r).length && r?.category === 'Breakfast' ? 'Breakfast' : !goodFor(r).length || goodFor(r).includes('Dinner') ? 'Dinner' : goodFor(r)[0]);
// Put a meal on the plan. With a recipe: Plan it (planRecipe). With a meal that waits in My kitchen: planReady. Else pick
// the recipe first. mods: changes to the recipe ({ skip, swap, add }), used for what it takes and what to buy.
function planSheet({ date, recipe, leftoverId, mods, from }) {
  if (leftoverId) return planReady({ date, leftoverId, from });
  return recipe ? planRecipe({ date, recipe, mods, from }) : pickRecipe({ date, from });
}
// The next five days as chips, then any other date. pick(iso) runs when another day is chosen.
function dayPicker(box, date, pick) {
  const draw = () => {
    const near = [0, 1, 2, 3, 4].map((n) => addDays(todayISO(), n)), far = !near.includes(date), had = box.contains(document.activeElement);
    box.innerHTML = near.map((d) => `<button type="button" class="daychip ${d === date ? 'on' : ''}" data-day="${d}" aria-pressed="${d === date}" aria-label="${d === near[0] ? 'Today, ' : ''}${fmtDay(d)}">${fmtDay(d, { weekday: 'short' })}<small>${Number(d.slice(8))}</small></button>`).join('')
      + `<label class="daychip ${far ? 'on' : ''}">${far ? `${fmtDay(date, { month: 'short' })}<small>${Number(date.slice(8))}</small>` : `${icon('cal')}<small>Other</small>`}<input type="date" value="${date}" aria-label="Another date"></label>`;
    if (had) $('.on, .on input', box)?.focus();
  };
  const set = (d) => { if (d && d >= '2000' && d !== date) { date = d; draw(); pick(d); } };
  box.onclick = (e) => {
    const b = e.target.closest('[data-day]');
    if (b) set(b.dataset.day);
    else if (e.target.type === 'date') try { e.target.showPicker(); } catch { /* opens by itself */ }
  };
  box.onchange = (e) => { if (e.target.type === 'date') set(e.target.value); };
  draw();
}
const dayName = (d) => (d === todayISO() ? 'today' : d > todayISO() && d < addDays(todayISO(), 7) ? fmtDay(d, { weekday: 'short' }) : fmtDay(d, { month: 'short', day: 'numeric' }));
// To the week a day is in, on the Plan page.
function showPlan(day) { const w = weekStart(day); state.planWeek = w === weekStart(todayISO()) ? null : w; if (location.hash === '#/plan') render(); else location.hash = '#/plan'; }
// Plan it: the day, what is saved for it from the kitchen and what goes on the grocery list (/api/plan/preview works
// that out without saving; a row that's unticked is sent as skip). Servings, the meal and Every day are behind one
// button. A PC server from before the preview plans it as it always did, without the two lists.
function planRecipe({ date, recipe: r, mods, from }) {
  const today = todayISO(), off = new Set(); // unticked: 'have:key', 'buy:key'. Kept when the day or the servings change
  let n = Number(r.servings) || 2, typed = false, slot = planSlot(r), rep = false;
  let got = null, err = '', plain = false, seq = 0, timer = 0, busy = null, free = null;
  const s = sheet(`<div class="planhead">${recipePic(r).replace('qpic', 'qpic lg')}<div class="grow"><h2>${esc(r.title)}</h2><button type="button" class="btn sm" id="p-more" aria-expanded="false" aria-controls="p-box"></button></div>
      <button type="button" class="favbtn ${r.favorite ? 'on' : ''}" data-fav="${r.id}" aria-pressed="${!!r.favorite}" aria-label="Star" title="Star">${icon('star')}</button></div>
    <div class="stack planbox" id="p-box" hidden><div class="grid2"><div class="f"><span>Servings</span><div class="stepper"><button type="button" id="p-m" aria-label="Fewer">−</button>${stepInp('p-n', 'Servings')}<button type="button" id="p-p" aria-label="More">+</button></div></div>
        <label class="f"><span>Meal</span><select id="p-s">${SLOTS.map((x) => `<option ${x === slot ? 'selected' : ''}>${x}</option>`).join('')}</select></label></div>
      <label class="switch"><input type="checkbox" id="p-rep"><i></i><span>Every day <small class="muted">from this day on, like a morning coffee</small></span></label></div>
    <div class="daychips" id="p-days" role="group" aria-label="Day"></div>
    <div id="p-need"></div>
    <div class="row"><button type="button" class="btn sm" id="p-lo" hidden></button><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn primary" id="p-go">Plan it</button></div>`, { from, pid: 0 });
  const need = $('#p-need', s.el), more = $('#p-more', s.el), go = $('#p-go', s.el);
  const body = () => ({ date, slot, recipe_id: r.id, servings: n, ...(rep ? { repeat: 'daily' } : {}), ...(mods ? { mods } : {}) });
  const label = () => { more.innerHTML = `${fmtNum(n)} serving${n <= 1 ? '' : 's'}, ${slot.toLowerCase()}${rep ? ', every day' : ''}${icon('down')}`; };
  const row = (side, x) => {
    const k = `${side}:${x.key}`, on = !off.has(k);
    return `<button type="button" class="need" data-k="${esc(k)}" aria-pressed="${on}">${itemPic(x.item)}<span class="grow"><b>${esc(capFirst(x.item))}</b> <span class="muted">${esc(shortQty(x.list_qty || x.qty))}</span>${x.why ? `<span class="why">${esc(shortQty(x.why))}</span>` : ''}</span><span class="check ${on ? 'on' : ''}" aria-hidden="true">${icon('check')}</span></button>`;
  };
  const paint = () => {
    const wait = !got && !err, part = (side, cls, ic, t, xs, end = '') => (xs.length || end ? `<div class="needs ${cls}"><h3>${icon(ic)}${t}</h3>${xs.map((x) => row(side, x)).join('')}${end}</div>` : '');
    need.classList.toggle('stale', !wait && !!busy);
    if (plain) need.innerHTML = '';
    else if (wait) need.innerHTML = '<p class="muted"><span class="spinner sm"></span> Checking your kitchen</p>';
    else if (err) need.innerHTML = `<p class="muted">${esc(err)}. <button type="button" class="linkbtn" id="p-again">Try again</button></p>`;
    else {
      need.innerHTML = (modsEmpty(got.mods) ? '' : `<p class="muted hint">With <b>${esc(modsSummary(got.mods))}</b></p>`) + part('have', 'have', 'lock', 'Save from my kitchen', got.have) + part('buy', 'buy', 'cart', 'Add to groceries', got.buy,
        (got.low || []).length ? `<p class="why">Running low, so also: ${esc(got.low.map((x) => x.item).join(', '))}</p>` : '') || '<p class="muted">Nothing to save or buy.</p>';
    }
  };
  // Asked again a moment after the last change; only the newest answer counts. Plan it waits for it.
  let release = null;
  const ask = (ms = 350) => {
    label();
    if (plain) return;
    clearTimeout(timer); if (release) release();
    const my = ++seq;
    busy = new Promise((done) => {
      release = done;
      timer = setTimeout(async () => {
        try { const x = await POST('/api/plan/preview', body()); if (my === seq) { got = x; err = ''; } } catch (e) {
          if (my === seq) { if ([404, 405].includes(e.status)) plain = true; else err = e.message; }
        }
        if (my === seq) { busy = null; if (s.open) paint(); }
        done();
      }, ms);
    });
    paint();
  };
  need.onclick = (e) => {
    if (e.target.closest('#p-again')) { err = ''; got = null; return ask(0); }
    const b = e.target.closest('[data-k]'); if (!b) return;
    const k = b.dataset.k, on = off.has(k);
    if (on) off.delete(k); else off.add(k);
    b.setAttribute('aria-pressed', on); $('.check', b).classList.toggle('on', on);
  };
  more.onclick = () => { const b = $('#p-box', s.el); b.hidden = !b.hidden; more.setAttribute('aria-expanded', !b.hidden); };
  const show = typedStep($('#p-n', s.el), () => n, (v) => { typed = true; if (v !== n) { n = v; ask(); } });
  const step = (v) => { typed = true; n = v; show(); ask(); };
  $('#p-m', s.el).onclick = () => step(n > 1 ? Math.max(1, Math.ceil(n) - 1) : 0.5);
  $('#p-p', s.el).onclick = () => step(n < 1 ? 1 : Math.floor(n) + 1);
  $('#p-s', s.el).onchange = (e) => { slot = e.target.value; label(); };
  // An every-day meal is usually one serving (one coffee), unless the servings were set here.
  $('#p-rep', s.el).onchange = (e) => { rep = e.target.checked; if (!typed) { n = rep ? 1 : Number(r.servings) || 2; show(); } ask(); };
  dayPicker($('#p-days', s.el), date, (d) => { date = d; ask(); });
  go.onclick = () => once('plan', async () => {
    go.disabled = true;
    try {
      while (busy) await busy;
      if (!s.open) return;
      const keys = got ? [...got.have.map((x) => 'have:' + x.key), ...got.buy.map((x) => 'buy:' + x.key)] : [], skip = [...off].filter((k) => keys.includes(k));
      const res = await POST('/api/plan', { ...body(), ...(skip.length ? { skip } : {}) }), shop = res.shop, day = date;
      s.close(); shotUsed(s.shot);
      const saved = shop ? shop.from_fridge.length : 0, buy = shop ? shop.ids.length : 0;
      // Undo takes the meal off the plan (which frees its kitchen stock) and its items off the grocery list.
      toast([`Planned ${rep ? 'every day' : 'for ' + dayName(day)}`, saved && `${saved} saved`, buy && `${buy} to buy`].filter(Boolean).join(', '), 7000,
        [undoBtn(async () => { await DEL(`/api/plan/${res.id}${rep ? '?stop=true' : ''}`); if (shop) await POST('/api/grocery/undo', { added: shop.added || [], merged: shop.merged || [] }); shotUsed(s.shot, false); })], () => showPlan(day));
      refresh();
    } catch (e) { fail(e); } finally { go.disabled = false; }
  });
  // Some of this recipe is in the kitchen already: eat that instead.
  GET('/api/fridge').then((all) => {
    free = all.filter((it) => it.meal && it.recipe_id === r.id && (mealLeft(it) ? mealLeft(it).free > 0 : true));
    const b = $('#p-lo', s.el), c = free.reduce((t, it) => t + (mealLeft(it)?.free || 0), 0);
    if (!free.length) return;
    b.hidden = false; b.innerHTML = `${icon('box')}Ready to eat${c ? ` (${c} left)` : ''}`;
    b.onclick = () => planReady({ date, recipe: r, from: s });
  }).catch(() => {});
  ask(0);
  return s;
}
// Eat servings of a meal in My kitchen that day (leftovers, or a ready-made one): nothing to buy, and the servings are
// set aside on the kitchen row until Ate it.
function planReady({ date, recipe, leftoverId, from }) {
  // One serving (or container) each, not the whole batch a recipe makes.
  const s = sheet(`<h2>Ready to eat</h2><p class="muted" style="margin-top:0">Leftovers and ready-made meals in My kitchen. Tap one to eat it that day.</p>
    <div class="daychips" id="p-days" role="group" aria-label="Day"></div>
    <div class="grid2" style="margin:12px 0 4px"><label class="f"><span>Meal</span><select id="p-s">${SLOTS.map((x) => `<option ${x === planSlot(recipe) ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
      <label class="f"><span>How many</span><input type="number" id="p-n" step="0.5" min="0.5" value="${Math.max(1, (state.profiles || []).length)}"></label></div>
    <ul class="list picklist" id="p-lores"><li class="muted">Loading...</li></ul>
    <div class="row end"><button class="btn" data-close>Cancel</button></div>`, { from, pid: 0 });
  dayPicker($('#p-days', s.el), date, (d) => { date = d; });
  let nTyped = false;
  $('#p-n', s.el).oninput = () => { nTyped = true; };
  // This recipe's (or the one just saved) first.
  let meals = [];
  const loList = () => {
    const rank = (it) => (it.id === leftoverId ? 0 : recipe && it.recipe_id === recipe.id ? 1 : 2);
    const xs = [...meals].sort((x, y) => rank(x) - rank(y) || (x.expires_at || '').localeCompare(y.expires_at || ''));
    $('#p-lores', s.el).innerHTML = xs.map((it) => {
      const c = mealLeft(it), x = expInfo(it);
      const where = [it.location === 'freezer' ? 'Freezer' : 'Fridge', Reheat.storedLabel(it.stored).toLowerCase()].filter(Boolean).join(', ');
      return `<li data-lo="${it.id}" style="cursor:pointer" class="${it.id === leftoverId ? 'sel' : ''}"><div class="grow">${esc(it.name)}<div class="sub">${[it.qty ? esc(it.qty) + ' left' : '', c && c.held ? `${c.held} already planned` : '', esc(where), x.text ? `<span class="exp exp-${x.cls}">${x.text}</span>` : ''].filter(Boolean).join(' · ')}</div></div>${PLUS}</li>`;
    }).join('') || '<li class="muted">No meals in My kitchen yet. After Made it, save the leftovers, or add ready-made meals below.</li>';
    $('#p-lores', s.el).insertAdjacentHTML('beforeend', `<li data-addready style="cursor:pointer"><div class="grow"><b>Add ready-made meals</b><div class="sub">A delivery box (Factor, CookUnity...) or food from family</div></div>${GO}</li>`);
  };
  $('#p-lores', s.el).onclick = async (e) => {
    if (e.target.closest('[data-addready]')) return readySheet({ date, from: s });
    const li = e.target.closest('[data-lo]'); if (!li) return;
    const it = meals.find((x) => x.id === Number(li.dataset.lo)); if (!it) return;
    const c = mealLeft(it);
    let n = Number($('#p-n', s.el).value) || 1;
    if (c && c.free <= 0) return toast(`All of ${it.name} is already planned`);
    if (c && n > c.free) n = c.free;
    const d = date, asked = Number($('#p-n', s.el).value) || 1;
    once('plan', async () => { try {
      const res = await POST('/api/plan', { date: d, slot: $('#p-s', s.el).value, leftover_id: it.id, servings: n });
      s.close();
      toast(`Planned ${res.take || 'leftovers'} of ${it.name} for ${dayName(d)}${n < asked && nTyped ? " (all that's left)" : ''}`, 7000, [undoBtn(() => DEL(`/api/plan/${res.id}`))], () => showPlan(d));
      refresh();
    } catch (err) { fail(err); } });
  };
  GET('/api/fridge').then((all) => {
    meals = all.filter((it) => it.meal);
    loList();
  }).catch(() => { $('#p-lores', s.el).innerHTML = '<li class="muted">Couldn\'t load My kitchen.</li>'; });
}

// ------------------------------------------------------------------ LEFTOVERS: thaw and reheat
// How many are left in a kitchen meal row ("6 servings"), and how many planned leftovers already hold.
function mealLeft(it) {
  const c = countOf(it.qty); if (!c) return null;
  const held = (it.planned || []).reduce((t, u) => t + (countOf(u.qty)?.n || 0), 0);
  return { ...c, held, free: Math.max(0, c.n - held) };
}
// A planned meal from My kitchen: ready-made, else leftovers (the source row is gone once it's eaten).
// Log it on a planned meal. One with no recipe (ready-made, a gift): its food-list entry if one has the name, else typed in.
async function logPlanned(x, from) {
  try {
    if (x.recipe_id) return logSheet({ date: x.date, slot: x.slot, recipe: await GET(`/api/recipes/${x.recipe_id}`), from });
    const fs = await api('/api/foods?q=' + encodeURIComponent(x.note) + '&limit=10', { nocache: true }).catch(() => []);
    const f = fs.find((y) => y.name.toLowerCase() === x.note.toLowerCase());
    logSheet({ date: x.date, slot: x.slot, food: f, custom: f ? undefined : { text: x.note }, from });
  } catch (e) { fail(e); }
}
const loTag = (x) => (!x.leftover ? '' : isReady(x.source) ? ' · ready-made' : x.source || x.recipe_id ? ' · leftovers' : '');
const frozenLo = (x) => !!(x.leftover && !x.made_at && x.source && x.source.location === 'freezer');
function reheatPlan(x, from) {
  if (!x) return;
  reheatSheet({ title: x.recipe_title || x.note || 'Leftovers', recipe_id: x.recipe_id, src: x.source, servings: x.servings, date: x.date, note: x.reheat, from });
}
// The steps come from Reheat.guide (web/reheat.js) for the food, where it is and how it was put away;
// "Serve with" is the recipe's own note (recipes.reheat), plus starches the recipe uses that are often cooked fresh.
async function reheatSheet({ title, recipe_id, src, servings, date, note, from }) {
  src = src ? { ...src } : null;
  const s = sheet(`<h2>Reheat ${esc(title)}</h2><div class="stack" id="rh"></div>
    <div class="row end"><button class="btn" data-close>Close</button></div>`, { cls: 'reheat', from });
  let r = null;
  if (recipe_id) { try { r = await GET(`/api/recipes/${recipe_id}`); } catch { r = null; } }
  if (r && note == null) note = r.reheat;
  const draw = () => {
    const where = src ? src.location : 'fridge';
    const g = Reheat.guide({ name: `${title} ${src ? src.name : ''}`, location: where, stored: src ? src.stored : '' });
    const f = r && r.servings ? (Number(servings) || 1) / Number(r.servings) : 1;
    const sides = r ? Reheat.sides(r.ingredients || []) : [];
    const ol = (xs) => `<ol class="howto">${xs.map((t) => `<li>${esc(t)}</li>`).join('')}</ol>`;
    const due = date && where === 'freezer' && date > todayISO() ? `Planned for ${fmtDay(date)}: move it to the fridge by ${addDays(date, -1) === todayISO() ? 'tonight' : fmtDay(addDays(date, -1)) + ' night'}.` : '';
    $('#rh', s.el).innerHTML = `
      ${src ? `<p class="muted" style="margin:0">${[src.take || src.qty, where === 'freezer' ? 'in the freezer' : 'in the fridge', src.expires_at ? 'use by ' + fmtDay(src.expires_at, { month: 'short', day: 'numeric' }) : ''].filter(Boolean).map(esc).join(' · ')}</p>
        <div class="f"><span>How is it put away?</span><div class="seg wrap" id="rh-st">${Reheat.STORED.map(([k, l]) => `<button type="button" data-st="${k}" class="${src.stored === k ? 'on' : ''}">${l}</button>`).join('')}</div></div>` : ''}
      ${g.thaw.length ? `<h3>Thaw</h3>${due ? `<p style="margin:0"><b>${esc(due)}</b></p>` : ''}${ol(g.thaw)}${src && src.id ? `<button class="btn" id="rh-thaw">${icon('sun')}Move it to the fridge now</button>` : ''}` : ''}
      <h3>Reheat</h3>${ol(g.reheat)}
      ${r ? `<h3>Serve with</h3>
        ${note ? `<div>${md(note)}</div>` : ''}
        ${sides.length ? `<p class="muted" style="margin:0">Not kept with the leftovers? Cook fresh: ${sides.map((i) => `<b>${esc([scaleQty(i.qty, f), i.unit, i.item].filter(Boolean).join(' '))}</b>`).join(', ')}${f !== 1 ? ` (for ${fmtNum(Number(servings))} serving${servings == 1 ? '' : 's'})` : ''}.</p>` : ''}
        <details${note ? '' : ' open'}><summary class="muted">${note ? 'Change the note' : 'Add a note for next time'}</summary><div class="stack" style="margin-top:8px"><textarea id="rh-note" rows="2" placeholder="e.g. Cook fresh spaghetti while it heats">${esc(note || '')}</textarea><div class="row end"><button class="btn sm" id="rh-save">Save with the recipe</button></div></div></details>` : ''}
      <small class="muted">${g.safe.map(esc).join(' ')}</small>`;
    $('#rh-st', s.el)?.addEventListener('click', async (e) => {
      const b = e.target.closest('[data-st]'); if (!b || !src.id) return;
      const st = src.stored === b.dataset.st ? '' : b.dataset.st;
      try { await PUT(`/api/fridge/${src.id}`, { stored: st }); src.stored = st; draw(); } catch (err) { fail(err); }
    });
    if ($('#rh-thaw', s.el)) $('#rh-thaw', s.el).onclick = async () => {
      try { const res = await POST(`/api/fridge/${src.id}/move`, { location: 'fridge' }); src.location = 'fridge'; src.expires_at = res.expires_at; toast('Thawing in the fridge'); draw(); } catch (err) { fail(err); }
    };
    if ($('#rh-save', s.el)) $('#rh-save', s.el).onclick = async () => {
      const v = $('#rh-note', s.el).value.trim();
      try { await PUT(`/api/recipes/${recipe_id}`, { reheat: v }); note = v; toast('Saved with the recipe'); draw(); } catch (err) { fail(err); }
    };
  };
  draw();
}

// ------------------------------------------------------------------ DIARY (the home page)
// Food diary and the old Today page in one. The day is in the route (#/diary/2026-12-10) so a link can
// open any day; plain #/diary is always today, which also shows a few ideas.
function greeting() { const h = new Date().getHours(); return h < 5 ? 'Up late' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'; }
function dayWords(day) {
  const d = daysUntil(day);
  return d === -1 ? 'Yesterday' : d === 1 ? 'Tomorrow' : d < 0 ? `${-d} days ago` : `In ${d} days`;
}
async function viewDiary(main, [routeDay] = []) {
  const today = todayISO();
  const day = /^\d{4}-\d\d-\d\d$/.test(routeDay || '') ? routeDay : today;
  const isToday = day === today;
  const pid = viewedId(), p = viewedProfile();
  const other = viewingOther(), canEdit = !other || noApp(p); // everyone here keeps the diary of someone without the app
  if (!canEdit && p && !p.share_diary) {
    main.innerHTML = topbar('Food diary') + profileChips() + `<div class="card" style="margin-top:12px"><p class="muted" style="margin:0">${esc(p.name)} keeps their food diary to themselves. They can share it in Settings → Privacy.</p></div>`;
    bindProfileChips(main);
    return;
  }
  const [entries, ideas, water] = await Promise.all([
    pid ? GET(`/api/diary?profile_id=${pid}&start=${day}`) : [],
    isToday ? GET('/api/ideas?limit=-1').catch(() => []) : [],
    !other && hasWater() ? GET(`/api/water?profile_id=${pid}&date=${day}`).catch(() => null) : null,
  ]);
  if (isToday) loadIdeas(ideas, 4);
  const recipes = entries.some((e) => e.recipe_id) ? await GET('/api/recipes').catch(() => []) : [];
  const pics = Object.fromEntries(recipes.map((r) => [r.id, r.cover_photo_id || r.first_photo_id]));
  const who = nameInTitle();
  const wave = '<span aria-hidden="true">👋</span>';
  const title = who ? `${greeting()}, <span class="nowrap">${who} ${wave}</span>` : `${greeting()} ${wave}`;
  const sub = !isToday ? dayWords(day) : other ? `looking at ${esc(p.name)}'s day` : '';
  main.innerHTML = topbar(title) + `<div class="row daynav"><span>${fmtDay(day, { weekday: 'long' })}</span>
      <span class="daypick"><button class="btn icon" id="dp" aria-label="Previous day">${icon('left')}</button><input type="date" id="dd" value="${day}" aria-label="Day"><button class="btn icon" id="dn" aria-label="Next day">${icon('right')}</button></span>
      ${sub ? `<span>${sub}</span>` : ''}${isToday ? '' : '<button class="btn sm" id="dt">Back to today</button>'}</div>
    ${viewingBanner()}
    <div class="${ideas.length ? 'cols' : 'stack'}">
      <div class="stack">${calorieCard(p, entries, { cheer: isToday && !other })}${water && water.on ? waterCard(water) : ''}${diaryDay(entries, p, isToday, canEdit, pics)}</div>
      ${ideas.length ? `<div><div class="card" id="ideabox"><div class="section-title" style="margin-top:0"><h2><span aria-hidden="true">✨</span> Ideas</h2>${ideaArrows()}</div>
        <div style="margin-bottom:10px">${newChip()}</div>${noIdeas()}<div class="rgrid" id="ideas">${ideaCards()}</div></div></div>` : ''}
    </div>`;
  bindProfileChips(main); bindDiary(main, canEdit);
  const go = (d) => { location.hash = d === todayISO() ? '#/diary' : '#/diary/' + d; };
  $('#dp').onclick = () => go(addDays(day, -1)); $('#dn').onclick = () => go(addDays(day, 1));
  $('#dd').onchange = (e) => e.target.value && go(e.target.value);
  if ($('#dt')) $('#dt').onclick = () => go(todayISO());
  if ($('#w-8', main)) { $('#w-8', main).onclick = () => drink(day, 8); $('#w-more', main).onclick = () => waterSheet({ date: day }); }
  $$('[data-logslot]', main).forEach((b) => b.onclick = () => logSheet({ date: day, slot: b.dataset.logslot, pid: other ? pid : 0 }));
  bindIdeas();
}
function historyChart(byDay, from, to, target) {
  const days = []; for (let d = from; d <= to; d = addDays(d, 1)) days.push(d);
  const max = Math.max(target || 0, ...days.map((d) => byDay[d] || 0), 500) * 1.1;
  const W = 600, H = 160, bw = W / days.length;
  const y = (v) => H - 18 - (v / max) * (H - 30);
  const bars = days.map((d, i) => { const v = byDay[d] || 0; return v ? `<rect x="${i * bw + 2}" y="${y(v)}" width="${bw - 4}" height="${H - 18 - y(v)}" rx="3" fill="${target && v > target * 1.05 ? 'var(--warm)' : 'var(--accent)'}"><title>${fmtDay(d)}: ${round(v)} kcal</title></rect>` : ''; }).join('');
  const tl = target ? `<line x1="0" x2="${W}" y1="${y(target)}" y2="${y(target)}" stroke="var(--ink-2)" stroke-dasharray="4 4"/><text x="${W - 4}" y="${y(target) - 4}" text-anchor="end">target ${target}</text>` : '';
  const labels = [[0, 'start', 0], [Math.floor(days.length / 2), 'middle', bw / 2], [days.length - 1, 'end', bw]].map(([i, a, dx]) => `<text x="${i * bw + dx}" y="${H - 4}" text-anchor="${a}">${fmtDay(days[i], { month: 'short', day: 'numeric' })}</text>`).join('');
  return `<svg class="svgchart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Calories per day, last 30 days">${bars}${tl}${labels}</svg>`;
}

// ------------------------------------------------------------------ HEALTH
const PACES = [0.5, 1, 1.5, 2];
// Safe weekly pace from the form. Mirrors the server's Mifflin-St Jeor math. Losing: at most ~0.75% of
// body weight a week, a deficit of at most 25% of maintenance, never below the 1200/1500 kcal floor,
// and no faster than 1 lb/wk for the last 10 lb. Gaining: 0.5 lb/wk keeps it mostly lean.
function recommendPace(v) {
  const w = v.weight_lb, g = v.goal_weight_lb;
  if (!w || !g || Math.abs(g - w) < 1) return null;
  if (g > w) return { rate: 0.5, why: 'a slow gain keeps it mostly muscle, not fat' };
  // Soft limits round to the nearest half pound; the calorie floor is a hard limit.
  const half = (x) => Math.round(x * 2) / 2;
  let cap = Math.min(2, half(w * 0.0075)), why = `about 0.75% of your body weight a week`;
  if (w - g < 10 && cap > 1) { cap = 1; why = 'you are within 10 lb of your goal'; }
  if (v.height_in) {
    let age = 30;
    if (v.birthdate) { const b = new Date(v.birthdate), t = new Date(); age = t.getFullYear() - b.getFullYear() - ((t.getMonth() < b.getMonth() || (t.getMonth() === b.getMonth() && t.getDate() < b.getDate())) ? 1 : 0); }
    const pick = (m, f) => (v.sex === 'male' ? m : v.sex === 'female' ? f : (m + f) / 2); // '' = not given
    const bmr = 10 * w * 0.453592 + 6.25 * v.height_in * 2.54 - 5 * age + pick(5, -161);
    const tdee = bmr * ({ sedentary: 1.2, light: 1.375, moderate: 1.55, active: 1.725, very_active: 1.9 }[v.activity] || 1.375);
    const floor = pick(1500, 1200), byFloor = (tdee - floor) / 500, byPct = tdee * 0.25 / 500;
    if (half(byPct) < cap) { cap = half(byPct); why = 'it keeps the daily cut to about a quarter of your maintenance calories'; }
    if (byFloor < cap) { cap = byFloor; why = `it keeps you above ${floor} kcal a day`; }
  }
  return { rate: PACES.filter((x) => x <= cap + 1e-9).pop() || 0.5, why };
}

const ACTIVITIES = [['sedentary', 'Mostly sitting'], ['light', 'Light (1-3 workouts/wk)'], ['moderate', 'Moderate (3-5/wk)'], ['active', 'Active (6-7/wk)'], ['very_active', 'Very active / physical job']];
async function viewHealth(main) {
  await loadProfiles();
  const p = viewedProfile(), kept = noApp(p), other = viewingOther() && !kept; // kept: the household keeps it for them
  if (!p) { main.innerHTML = topbar('Health') + '<div class="empty">Sign in first.</div>'; return; }
  const st = p.stats || {};
  const weights = other && !p.share_weight ? [] : await GET(`/api/profiles/${p.id}/weights`);
  // The details form lives in a sheet; the page shows a one-line summary of it.
  const ht = p.height_in ? `${Math.floor(p.height_in / 12)} ft ${Math.round((p.height_in % 12) * 10) / 10} in` : '';
  const act = (ACTIVITIES.find(([k]) => k === p.activity) || [])[1];
  const summary = [ht, p.weight_lb && `${p.weight_lb} lb`, p.goal_weight_lb && `goal ${p.goal_weight_lb} lb`, p.goal_rate_lb_week && p.goal_weight_lb && `${p.goal_rate_lb_week} lb / week`, act].filter(Boolean).join(' · ');
  const todayW = weights.filter((w) => w.date === todayISO()).at(-1);
  main.innerHTML = topbar('Health') + `${profileChips()}
    <div class="card row" style="margin-top:12px;align-items:center"><div style="flex:1;min-width:0"><h2 style="margin:0">${esc(p.name)}</h2><div class="muted" style="font-size:.9rem">${esc(summary) || (kept ? 'No details. None are needed.' : 'No details yet')}</div></div>
      ${other && !p.share_profile ? '' : `<button class="btn" id="edit-me">${icon('edit')}${other ? 'See details' : kept ? 'Edit details' : 'Edit my details'}</button>`}</div>
    <div class="cols" style="margin-top:16px">
        <div class="card" id="targets">${targetsCard(p, other)}</div>
        <div class="card"><div class="section-title" style="margin-top:0"><h2>Weight</h2></div>
          ${weightChart(weights, p.goal_weight_lb)}
          ${other ? '' : `<form class="stack" id="wf" style="margin-top:10px;gap:6px">
            <label for="w-in" id="w-lbl" style="font-weight:600">Today's weight</label>
            <div class="row" style="flex-wrap:nowrap"><input type="number" id="w-in" step="0.1" inputmode="decimal" name="w" placeholder="lb, e.g. 160.4" style="flex:1;min-width:0"><button class="btn primary" id="w-btn">Log today's weight</button></div>
            <small class="muted">${todayW ? `Already logged ${todayW.weight_lb} lb today. ` : ''}Weighed on another day? <input type="date" name="date" value="${todayISO()}" max="${todayISO()}" aria-label="Day you weighed yourself" style="width:auto;padding:2px 6px;font-size:.85rem"></small></form>`}</div>
    </div>
    <div class="card" id="timeline" style="margin-top:16px"><p class="muted">Loading your timeline...</p></div>
    ${other && !p.share_diary ? '' : '<div class="card" id="last30" style="margin-top:16px" hidden></div>'}`;
  bindProfileChips(main);
  if ($('#edit-me')) $('#edit-me').onclick = () => detailsSheet(p, other);
  bindTargets(main, p, other);
  if ($('#wf')) {
    $('#wf').elements.date.onchange = (e) => {
      const d = e.target.value || todayISO(), today = d === todayISO();
      $('#w-lbl').textContent = today ? "Today's weight" : `Weight on ${fmtDay(d)}`;
      $('#w-btn').textContent = today ? "Log today's weight" : 'Log it';
    };
    $('#wf').onsubmit = async (e) => {
      e.preventDefault(); const fd = new FormData(e.target);
      if (!fd.get('w')) return;
      try { await POST(`/api/profiles/${p.id}/weights`, { date: fd.get('date') || todayISO(), weight_lb: Number(fd.get('w')) }); toast('Logged'); render(); } catch (err) { fail(err); }
    };
  }
  timeline($('#timeline'), p, weights);
  last30($('#last30'), p);
}
// Calories per day for the last 30 days; a day opens its diary.
async function last30(box, p) {
  if (!box) return;
  const today = todayISO(), from = addDays(today, -29);
  let hist;
  try { hist = await GET(`/api/diary?profile_id=${p.id}&start=${from}&end=${today}`); } catch { return; } // offline
  if (!box.isConnected) return;
  const byDay = {}; hist.forEach((e) => (byDay[e.date] = (byDay[e.date] || 0) + (+e.kcal || 0)));
  box.innerHTML = `<h2><span aria-hidden="true">📅</span> Last 30 days</h2>${historyChart(byDay, from, today, p.stats && p.stats.target_kcal)}
    <ul class="list" style="margin-top:8px">${Object.keys(byDay).sort().reverse().slice(0, 14).map((d) => `<li data-day="${d}" style="cursor:pointer"><span class="grow">${fmtDay(d)}</span><b>${round(byDay[d]).toLocaleString()}</b><span class="muted">kcal</span>${GO}</li>`).join('') || '<li class="muted">Nothing yet. Your days will show up here.</li>'}</ul>`;
  box.hidden = false;
  $$('[data-day]', box).forEach((li) => li.onclick = () => { location.hash = li.dataset.day === todayISO() ? '#/diary' : '#/diary/' + li.dataset.day; });
}
// Daily targets (backlog item 8): the person picks how they're worked out, and only "My own numbers" needs exact
// details. stats.mode is the server's answer (an unset choice is "own" once height and weight are in, else "standard").
const TARGET_MODES = [['standard', 'Standard day'], ['general', 'General profile'], ['own', 'My own numbers']]; // (someone without the app: Own numbers)
const AGE_BANDS = ['18-34', '35-54', '55+'];
function targetsCard(p, other) {
  if (other && !p.share_profile) return `<h2>Daily targets</h2><p class="muted">${esc(p.name)} keeps their details and targets to themselves.</p>`;
  const kept = noApp(p), st = p.stats || {}, mode = st.mode || 'own', water = (!other && p.water_on && p.water_goal_oz) || st.water_oz; // their own goal, else by weight
  const kv = (v, label) => (v == null ? '' : `<div><b>${v}</b><span>${label}</span></div>`);
  const pick = other ? '' : `<div class="seg" id="t-mode" style="margin:8px 0 10px">${TARGET_MODES.map(([k, l]) => `<button type="button" data-tm="${k}" class="${mode === k ? 'on' : ''}">${kept && k === 'own' ? 'Own numbers' : l}</button>`).join('')}</div>`;
  const why = {
    standard: `The Daily Values on US food labels: a 2,000 kcal day. Nothing about ${kept ? 'them' : 'you'} is needed.`,
    general: `Typical US height and weight for ${st.sex === 'male' ? 'men' : st.sex === 'female' ? 'women' : 'adults'} aged ${esc(st.age_band || '35-54')} (CDC), moderately active, keeping weight steady. No exact numbers needed.`,
    own: `Worked out from ${kept ? 'their' : 'your'} own details.`,
  }[mode];
  const general = mode === 'general' && !other ? `<div class="grid2" style="margin-bottom:10px">
      <label class="f"><span>Sex</span><select id="t-sex"><option value="">Prefer not to say</option><option value="female" ${p.sex === 'female' ? 'selected' : ''}>Female</option><option value="male" ${p.sex === 'male' ? 'selected' : ''}>Male</option></select></label>
      <label class="f"><span>Age</span><select id="t-age">${AGE_BANDS.map((b) => `<option value="${b}" ${(p.age_band || '35-54') === b ? 'selected' : ''}>${b}</option>`).join('')}</select></label></div>` : '';
  if (!st.complete) {
    return `<h2>Daily targets</h2>${pick}<p class="muted">Still needed: <b>${[!p.height_in && 'height', !p.weight_lb && 'current weight'].filter(Boolean).join(' and ') || 'height and weight'}</b>. ${other ? '' : kept ? 'Press Edit details to fill it in, or pick Standard day or General profile.' : 'Press Edit my details, fill it in and Save to see calorie and portion targets, or pick Standard day or General profile.'}</p>`;
  }
  return `<h2>Daily targets</h2>${pick}<p class="muted" style="margin-top:0;font-size:.85rem">${why}</p>${general}
    <div class="kv">${kv(st.target_kcal, `kcal / day${mode === 'own' ? ` to ${st.direction < 0 ? 'lose' : st.direction > 0 ? 'gain' : 'maintain'}` : ''}`)}
      ${mode === 'own' ? kv(st.tdee, 'maintenance kcal') + kv(st.bmr, 'resting burn (BMR)') : ''}
      ${kv(st.protein_g != null ? `${st.protein_g} g` : null, 'protein')}${kv(st.carbs_g != null ? `${st.carbs_g} g` : null, 'carbs')}${kv(st.fat_g != null ? `${st.fat_g} g` : null, 'fat')}${kv(st.added_sugar_g != null ? `${st.added_sugar_g} g` : null, 'added sugar at most')}
      ${mode === 'own' ? kv(st.bmi, 'BMI') : ''}${kv(water != null ? `${ozText(water)} oz` : null, 'water')}
      ${st.weeks_to_goal ? kv(st.weeks_to_goal, 'weeks to goal') : ''}</div>
    <h3 style="margin-top:14px">Per meal</h3><div class="kv">${Object.entries(st.per_meal || {}).map(([k, v]) => `<div><b>${v}</b><span>${k}</span></div>`).join('')}</div>
    ${st.floor_applied ? '<p class="banner" style="margin-top:12px">The pace you picked would go below a safe minimum, so the target is held at the floor. A slower pace is gentler.</p>' : ''}
    ${st.age_assumed ? '<p class="muted" style="font-size:.8rem">No birthday given, so this assumes age 30. Adding one is optional and only nudges the numbers a little.</p>' : ''}
    <p class="muted" style="font-size:.8rem;margin-bottom:0">${mode === 'standard' ? 'FDA Daily Values.' : 'Estimates from the Mifflin-St Jeor formula.'} A guide, not medical advice.</p>`;
}
function bindTargets(main, p, other) {
  if (other) return;
  const save = async (body) => { try { await PUT(`/api/profiles/${p.id}`, body); render(); } catch (e) { fail(e); } };
  const box = $('#targets', main);
  box.onclick = (e) => { const b = e.target.closest('[data-tm]'); if (b && b.dataset.tm !== (p.stats || {}).mode) save({ target_mode: b.dataset.tm }); };
  box.onchange = (e) => {
    if (e.target.id === 't-sex') save({ sex: e.target.value });
    if (e.target.id === 't-age') save({ age_band: e.target.value });
  };
}
// Yours, or (kept) the ones the household keeps for someone without the app: those can all be cleared again.
function detailsSheet(p, other) {
  const kept = noApp(p);
  const ft = p.height_in ? Math.floor(p.height_in / 12) : '', inch = p.height_in ? Math.round((p.height_in % 12) * 10) / 10 : '';
  const s = sheet(`<form class="stack" id="hf"><fieldset ${other ? 'disabled' : ''} style="border:0;padding:0;margin:0;min-width:0" class="stack">
        <h2>${esc(p.name)}'s details</h2>
        ${kept ? '<p class="muted" style="margin:0">Only for calorie targets, which are worked out for adults. All of it is optional.</p>' : ''}
        <div class="grid2"><label class="f"><span>Name</span><input type="text" name="name" value="${esc(p.name)}"></label>
          <label class="f"><span>Sex (for the BMR formula)</span><select name="sex"><option value="">Prefer not to say</option><option value="female" ${p.sex === 'female' ? 'selected' : ''}>Female</option><option value="male" ${p.sex === 'male' ? 'selected' : ''}>Male</option></select></label>
          <label class="f"><span>Birthday (optional)</span><input type="date" name="birthdate" value="${esc(p.birthdate)}"></label>
          <div class="f"><span style="font-size:.85rem;color:var(--ink-2);font-weight:500">Height</span><div class="row" style="flex-wrap:nowrap"><input type="number" name="ft" placeholder="ft" value="${ft}"><input type="number" step="0.5" name="in" placeholder="in" value="${inch}"></div></div>
          <label class="f"><span>Current weight (lb)</span><input type="number" step="0.1" inputmode="decimal" name="weight_lb" value="${esc(p.weight_lb)}"></label>
          <label class="f"><span>Goal weight (lb)</span><input type="number" step="0.1" inputmode="decimal" name="goal_weight_lb" value="${esc(p.goal_weight_lb)}"></label>
          <label class="f"><span>Pace</span><select name="goal_rate_lb_week">${PACES.map((v) => `<option value="${v}" ${Number(p.goal_rate_lb_week) === v ? 'selected' : ''}>${v} lb / week</option>`).join('')}</select><small class="muted" id="pace-hint"></small></label>
          <label class="f"><span>Activity</span><select name="activity">${ACTIVITIES.map(([v, l]) => `<option value="${v}" ${p.activity === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
        </div>
        </fieldset>
        ${other ? '' : kept ? '<div><button type="button" class="btn danger" id="d-clear">Clear these details</button></div>' : '<div><button type="button" class="btn ghost danger" id="dp">Delete my account</button></div>'}
      </form>
      <div class="row end">${other ? '<button class="btn" data-close>Close</button>' : '<button class="btn" data-close>Cancel</button><button class="btn primary" type="submit" form="hf">Save</button>'}</div>`, { wide: true });
  const hf = $('#hf', s.el);
  // Pace follows the recommendation while the other fields change, until a pace is picked by hand.
  // A saved pace slower than recommended is kept; a faster one is moved down to the safe pace.
  {
    const sel = hf.elements.goal_rate_lb_week, hint = $('#pace-hint', s.el);
    const read = () => {
      const fd = new FormData(hf), n = (k) => (fd.get(k) === '' ? null : Number(fd.get(k)));
      const h = fd.get('ft') === '' && fd.get('in') === '' ? null : (n('ft') || 0) * 12 + (n('in') || 0);
      return { sex: fd.get('sex'), birthdate: fd.get('birthdate'), height_in: h, weight_lb: n('weight_lb'), goal_weight_lb: n('goal_weight_lb'), activity: fd.get('activity') };
    };
    const first = recommendPace(read());
    let follow = !first || Number(sel.value) >= first.rate;
    const upd = () => {
      const r = recommendPace(read());
      [...sel.options].forEach((o) => o.textContent = `${o.value} lb / week${r && Number(o.value) === r.rate ? ' (recommended)' : ''}`);
      if (r && follow && !other) sel.value = String(r.rate);
      hint.textContent = r ? `Recommended ${r.rate} lb / week: ${r.why}.${Number(sel.value) > r.rate ? ' Your pick is faster than that.' : ''}` : '';
    };
    upd();
    hf.addEventListener('input', (e) => { if (e.target === sel) follow = false; upd(); });
    hf.addEventListener('change', (e) => { if (e.target === sel) follow = false; upd(); });
  }
  hf.onsubmit = async (e) => {
    e.preventDefault();
    if (other) return;
    const bdIn = hf.elements.birthdate;
    if (bdIn.validity.badInput) { toast('Birthday is incomplete. Fill in month, day and year.'); bdIn.focus(); return; }
    const fd = new FormData(hf);
    const n = (k) => (fd.get(k) === '' ? null : Number(fd.get(k)));
    const h = fd.get('ft') === '' && fd.get('in') === '' ? null : (n('ft') || 0) * 12 + (n('in') || 0);
    try {
      await PUT(`/api/profiles/${p.id}`, { name: fd.get('name'), sex: fd.get('sex'), birthdate: fd.get('birthdate') || null, height_in: h, weight_lb: n('weight_lb'), goal_weight_lb: n('goal_weight_lb'), goal_rate_lb_week: n('goal_rate_lb_week'), activity: fd.get('activity') });
      s.close(); toast('Saved'); render();
    } catch (err) { fail(err); }
  };
  if ($('#dp', s.el)) $('#dp', s.el).onclick = () => deleteAccountSheet(s);
  if ($('#d-clear', s.el)) $('#d-clear', s.el).onclick = async () => {
    if (!await confirmSheet(`Clear ${p.name}'s height, weights, goal, birthday and sex? Their food diary stays.`, 'Clear')) return;
    try { await DEL(`/api/profiles/${p.id}/details`); s.close(); toast('Cleared'); refresh(); } catch (err) { fail(err); }
  };
}
function weightChart(ws, goal) {
  if (ws.length < 2) return `<p class="muted">${ws.length ? `Logged ${ws[0].weight_lb} lb on ${fmtDay(ws[0].date)}. ` : ''}Weigh yourself every few days and log it below to see a trend.</p>`;
  const W = 600, H = 150, vals = ws.map((w) => w.weight_lb).concat(goal ? [goal] : []);
  const lo = Math.min(...vals) - 2, hi = Math.max(...vals) + 2;
  const t0 = new Date(ws[0].date).getTime(), t1 = new Date(ws.at(-1).date).getTime() || t0 + 1;
  const x = (d) => 8 + ((new Date(d).getTime() - t0) / Math.max(1, t1 - t0)) * (W - 16);
  const y = (v) => 10 + (1 - (v - lo) / (hi - lo)) * (H - 30);
  const pts = ws.map((w) => `${x(w.date)},${y(w.weight_lb)}`).join(' ');
  return `<svg class="svgchart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Weight trend">
    ${goal ? `<line x1="0" x2="${W}" y1="${y(goal)}" y2="${y(goal)}" stroke="var(--warm)" stroke-dasharray="4 4"/><text x="${W - 4}" y="${y(goal) - 4}" text-anchor="end">goal ${goal}</text>` : ''}
    <polyline points="${pts}" fill="none" stroke="var(--accent)" stroke-width="2.5" stroke-linejoin="round"/>
    ${ws.map((w) => `<circle cx="${x(w.date)}" cy="${y(w.weight_lb)}" r="3.5" fill="var(--accent)"><title>${fmtDay(w.date)}: ${w.weight_lb} lb</title></circle>`).join('')}
    <text x="8" y="${H - 4}">${fmtDay(ws[0].date, { month: 'short', day: 'numeric' })}</text><text x="${W - 8}" y="${H - 4}" text-anchor="end">${ws.at(-1).weight_lb} lb</text></svg>`;
}

// ------------------------------------------------------------------ TIMELINE (Health)
// Weight, calories by meal and macros on one shared day axis: three stacked panels (never two scales on one
// chart). Colours are their own validated set (the --c-* meal colours are too alike for a chart).
const TL_MEALS = [['Breakfast', '--tl-1'], ['Lunch', '--tl-2'], ['Dinner', '--tl-3'], ['Snack', '--tl-4'], ['Drinks', '--c-cocktail']];
const TL_MACROS = [['protein_g', 'Protein', '--tl-5'], ['carbs_g', 'Carbs', '--tl-6'], ['fat_g', 'Fat', '--tl-7']];
const TL_RANGES = [[14, '2 weeks'], [30, '30 days'], [90, '90 days']];
async function timeline(box, p, weights) {
  if (!box) return;
  const n = S.get('tlDays', 30), end = todayISO(), start = addDays(end, -(n - 1));
  let entries = [];
  try { entries = await GET(`/api/diary?profile_id=${p.id}&start=${start}&end=${end}`); } catch { /* offline: chart what we have */ }
  if (!box.isConnected) return;
  const st = p.stats && p.stats.complete ? p.stats : {};
  const days = []; for (let d = start; d <= end; d = addDays(d, 1)) days.push(d);
  const by = Object.fromEntries(days.map((d) => [d, { meals: [], kcal: 0, slot: {}, protein_g: 0, carbs_g: 0, fat_g: 0, w: null }]));
  entries.forEach((e) => {
    const o = by[e.date]; if (!o) return;
    const slot = SLOTS.includes(e.slot) ? e.slot : 'Snack', k = +e.kcal || 0;
    o.meals.push({ slot, name: e.recipe_title || e.text || 'Food', kcal: k, servings: e.recipe_id ? e.servings : null });
    o.kcal += k; o.slot[slot] = (o.slot[slot] || 0) + k;
    TL_MACROS.forEach(([f]) => (o[f] += +e[f] || 0));
  });
  weights.forEach((w) => { if (by[w.date]) by[w.date].w = w.weight_lb; });
  const target = st.target_kcal, tgt = { protein_g: st.protein_g, carbs_g: st.carbs_g, fat_g: st.fat_g };
  const logged = days.filter((d) => by[d].meals.length);

  // Geometry: one x for every panel, left gutter for the y labels.
  // Drawn at the card's own width (360-720) so the text stays readable on a phone.
  const W = Math.round(Math.max(340, Math.min(720, (box.clientWidth || 720) - 36))), L = 44, R = 12, bw = (W - L - R) / n;
  const cx = (i) => L + i * bw + bw / 2;
  const P1 = { top: 22, h: 90 }, P2 = { top: 150, h: 130 }, P3 = { top: 318, h: 90 }, H = P3.top + P3.h + 22;
  const grid = (P, y, label) => `<line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" stroke="var(--line)"/><text x="${L - 6}" y="${y + 4}" text-anchor="end">${label}</text>`;
  const title = (P, t) => `<text x="${L}" y="${P.top - 8}" class="tl-h">${t}</text>`;
  let svg = '';

  // 1. Weight: line through the weigh-ins in range, goal as a dashed reference.
  const ws = days.map((d, i) => [i, by[d].w]).filter(([, v]) => v != null);
  svg += title(P1, 'Weight (lb)');
  if (ws.length) {
    const vals = ws.map(([, v]) => v).concat(p.goal_weight_lb ? [p.goal_weight_lb] : []);
    const lo = Math.floor(Math.min(...vals) - 2), hi = Math.ceil(Math.max(...vals) + 2);
    const y = (v) => P1.top + (1 - (v - lo) / (hi - lo)) * P1.h;
    svg += grid(P1, y(hi), hi) + grid(P1, y(lo), lo);
    if (p.goal_weight_lb) svg += `<line x1="${L}" x2="${W - R}" y1="${y(p.goal_weight_lb)}" y2="${y(p.goal_weight_lb)}" stroke="var(--ink-2)" stroke-dasharray="4 4"/><text x="${W - R}" y="${y(p.goal_weight_lb) - 4}" text-anchor="end">goal ${p.goal_weight_lb}</text>`;
    svg += `<polyline points="${ws.map(([i, v]) => `${cx(i)},${y(v)}`).join(' ')}" fill="none" stroke="var(--tl-1)" stroke-width="2" stroke-linejoin="round"/>`;
    svg += ws.map(([i, v]) => `<circle cx="${cx(i)}" cy="${y(v)}" r="4" fill="var(--tl-1)" stroke="var(--surface)" stroke-width="2"/>`).join('');
    const [li, lv] = ws.at(-1); svg += `<text x="${Math.min(cx(li) + 7, W - R)}" y="${y(lv) - 8}" text-anchor="${cx(li) + 40 > W ? 'end' : 'start'}" class="tl-v">${lv}</text>`;
  } else svg += `<text x="${L + (W - L - R) / 2}" y="${P1.top + P1.h / 2}" text-anchor="middle">No weigh-ins in this range yet</text>`;

  // 2. Calories: bars stacked by meal (2px gaps), target line and an on-target band (90-110 %).
  const kmax = Math.max(target ? target * 1.25 : 0, ...days.map((d) => by[d].kcal), 500);
  const ky = (v) => P2.top + P2.h - (v / kmax) * P2.h;
  svg += title(P2, 'Calories by meal');
  if (target) svg += `<rect x="${L}" width="${W - L - R}" y="${ky(target * 1.1)}" height="${ky(target * 0.9) - ky(target * 1.1)}" fill="var(--ok-soft)"/>`;
  svg += grid(P2, ky(0), 0) + (target ? '' : grid(P2, ky(kmax / 1.1), round(kmax / 1.1)));
  days.forEach((d, i) => {
    let base = 0; const x = L + i * bw + Math.max(1, bw * 0.15), w = Math.max(2, bw * 0.7);
    TL_MEALS.forEach(([s, c]) => {
      const v = by[d].slot[s]; if (!v) return;
      const y0 = ky(base), y1 = ky(base + v); base += v;
      svg += `<rect x="${x}" y="${y1 + 1}" width="${w}" height="${Math.max(1, y0 - y1 - 2)}" rx="2" fill="var(${c})"/>`;
    });
    if (target && by[d].kcal > target * 1.1) svg += `<text x="${cx(i)}" y="${ky(by[d].kcal) - 3}" text-anchor="middle" class="tl-over">▲</text>`;
  });
  if (target) svg += `<line x1="${L}" x2="${W - R}" y1="${ky(target)}" y2="${ky(target)}" stroke="var(--ink-2)" stroke-dasharray="4 4"/><text x="${L - 6}" y="${ky(target) + 4}" text-anchor="end">${target}</text>`;

  // 3. Macros as % of each day's target, one shared 100 % line.
  svg += title(P3, target ? 'Protein, carbs, fat (% of target)' : 'Protein, carbs, fat (g)');
  const mv = (d, f) => (target ? (by[d][f] / tgt[f]) * 100 : by[d][f]);
  const mmax = Math.max(target ? 150 : 50, ...logged.flatMap((d) => TL_MACROS.map(([f]) => mv(d, f))));
  const my = (v) => P3.top + P3.h - (v / mmax) * P3.h;
  svg += grid(P3, my(0), target ? '0%' : 0);
  if (target) svg += `<line x1="${L}" x2="${W - R}" y1="${my(100)}" y2="${my(100)}" stroke="var(--ink-2)" stroke-dasharray="4 4"/><text x="${L - 6}" y="${my(100) + 4}" text-anchor="end">100%</text>`;
  TL_MACROS.forEach(([f, , c]) => {
    // Break the line on days with nothing logged, so a gap never reads as zero.
    const segs = []; let cur = [];
    days.forEach((d, i) => { if (by[d].meals.length) cur.push(`${cx(i)},${my(mv(d, f))}`); else if (cur.length) { segs.push(cur); cur = []; } });
    if (cur.length) segs.push(cur);
    segs.forEach((sg) => { svg += sg.length > 1 ? `<polyline points="${sg.join(' ')}" fill="none" stroke="var(${c})" stroke-width="2" stroke-linejoin="round"/>` : `<circle cx="${sg[0].split(',')[0]}" cy="${sg[0].split(',')[1]}" r="3" fill="var(${c})"/>`; });
  });

  // Day labels along the bottom, and the hover crosshair.
  const every = [1, 2, 7, 14, 30].find((e) => e * bw >= 56) || 30;
  days.forEach((d, i) => { if ((n - 1 - i) % every === 0) svg += `<text x="${cx(i)}" y="${H - 4}" text-anchor="middle">${fmtDay(d, { month: 'short', day: 'numeric' })}</text>`; });
  svg += `<line class="tl-x" x1="0" x2="0" y1="${P1.top - 4}" y2="${P3.top + P3.h}" stroke="var(--ink)" stroke-opacity=".35" visibility="hidden"/>`;

  const legend = (list, line) => list.map(([, l, c]) => `<span class="tl-key"><i style="background:var(${c})" class="${line ? 'ln' : ''}"></i>${l}</span>`).join('');
  const sum = logged.length ? Math.round(logged.reduce((a, d) => a + by[d].kcal, 0) / logged.length) : 0;
  const onT = target ? logged.filter((d) => by[d].kcal >= target * 0.9 && by[d].kcal <= target * 1.1).length : 0;
  box.innerHTML = `<div class="row" style="align-items:center"><h2 style="margin:0">Timeline</h2><span class="spacer"></span>
      <div class="seg" id="tl-r">${TL_RANGES.map(([k, l]) => `<button type="button" data-n="${k}" class="${k === n ? 'on' : ''}">${l}</button>`).join('')}</div></div>
    <p class="muted" style="margin:8px 0">${logged.length ? `Logged food on ${logged.length} of ${n} days, ${sum} kcal a day on average${target ? `; ${onT} ${onT === 1 ? 'day' : 'days'} in the target band (${Math.round(target * 0.9)}-${Math.round(target * 1.1)} kcal), ▲ = over it` : ''}.` : 'No food logged in this range yet.'}${target ? '' : ' Fill in your details above to see your targets here.'} Point at a day to see its meals; tap it to open that day's diary.</p>
    <div class="tl-legend">${legend(TL_MEALS.map(([s, c]) => [0, s, c]))}${legend(TL_MACROS, true)}${target ? '<span class="tl-key"><i class="band"></i>On target</span>' : ''}</div>
    <div class="tl-wrap"><svg class="svgchart tl" viewBox="0 0 ${W} ${H}" role="img" tabindex="0" aria-label="Timeline of weight, calories by meal and macros, last ${n} days. Use the arrow keys to move between days.">${svg}</svg><div class="tl-tip" hidden></div></div>
    <details style="margin-top:8px"><summary>Show as a table</summary><div style="overflow-x:auto"><table class="tl-table"><thead><tr><th>Day</th><th>Weight</th><th>kcal</th><th>Protein</th><th>Carbs</th><th>Fat</th><th>Meals</th></tr></thead><tbody>${days.slice().reverse().filter((d) => by[d].meals.length || by[d].w != null).map((d) => { const o = by[d]; return `<tr><td><a href="#/diary/${d}">${fmtDay(d)}</a></td><td>${o.w ?? ''}</td><td>${o.meals.length ? round(o.kcal) : ''}</td>${TL_MACROS.map(([f]) => `<td>${o.meals.length ? round(o[f]) + ' g' : ''}</td>`).join('')}<td>${o.meals.map((m) => `${esc(m.slot)}: ${esc(m.name)}`).join('; ')}</td></tr>`; }).join('') || '<tr><td colspan="7" class="muted">Nothing logged yet.</td></tr>'}</tbody></table></div></details>`;

  $$('#tl-r [data-n]', box).forEach((b) => b.onclick = () => { S.set('tlDays', +b.dataset.n); box.style.opacity = '.5'; timeline(box, p, weights); });
  const svgEl = $('svg.tl', box), tip = $('.tl-tip', box), xl = $('.tl-x', box);
  let cur = -1;
  const show = (i) => {
    cur = i; const d = days[i], o = by[d];
    xl.setAttribute('x1', cx(i)); xl.setAttribute('x2', cx(i)); xl.setAttribute('visibility', 'visible');
    tip.replaceChildren();
    const add = (tag, text, cls, color) => { const el = document.createElement(tag); if (cls) el.className = cls; if (color) { const k = document.createElement('i'); k.style.background = `var(${color})`; el.append(k); } el.append(text); tip.append(el); return el; };
    add('div', fmtDay(d), 'tt-d');
    if (o.w != null) add('div', `${o.w} lb`, 'tt-r', '--tl-1');
    if (o.meals.length) {
      add('div', `${round(o.kcal)} kcal${target ? ` of ${target} (${o.kcal > target * 1.1 ? 'over' : o.kcal < target * 0.9 ? 'under' : 'on target'})` : ''}`, 'tt-k');
      o.meals.forEach((m) => add('div', `${m.slot}: ${m.name}${m.servings && m.servings !== 1 ? ` ×${m.servings}` : ''} · ${round(m.kcal)} kcal`, 'tt-r', TL_MEALS.find(([s]) => s === m.slot)[1]));
      add('div', TL_MACROS.map(([f, l]) => `${l} ${round(o[f])}${tgt[f] ? `/${tgt[f]}` : ''} g`).join(' · '), 'tt-m');
    } else add('div', 'Nothing logged', 'tt-m');
    tip.hidden = false;
    const r = svgEl.getBoundingClientRect(), px = (cx(i) / W) * r.width;
    tip.style.left = Math.max(0, Math.min(px + 12 + tip.offsetWidth > r.width ? px - 12 - tip.offsetWidth : px + 12, r.width - tip.offsetWidth)) + 'px';
  };
  const hide = () => { cur = -1; tip.hidden = true; xl.setAttribute('visibility', 'hidden'); };
  const at = (ev) => { const r = svgEl.getBoundingClientRect(); return Math.max(0, Math.min(n - 1, Math.floor((((ev.clientX - r.left) / r.width) * W - L) / bw))); };
  svgEl.onpointermove = (ev) => { const i = at(ev); if (i !== cur) show(i); };
  svgEl.onpointerleave = (ev) => { if (ev.pointerType === 'mouse') hide(); };
  svgEl.onclick = (ev) => { const i = at(ev); if (ev.pointerType === 'mouse' || cur === i) location.hash = '#/diary/' + days[i]; else show(i); };
  svgEl.onblur = hide;
  svgEl.onkeydown = (ev) => {
    if (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight') { ev.preventDefault(); show(Math.max(0, Math.min(n - 1, (cur < 0 ? n : cur) + (ev.key === 'ArrowLeft' ? -1 : 1)))); }
    else if (ev.key === 'Enter' && cur >= 0) location.hash = '#/diary/' + days[cur];
    else if (ev.key === 'Escape') hide();
  };
}

// ------------------------------------------------------------------ PHOTOS
async function viewPhotos(main) {
  const kind = S.get('photoKind', '');
  const all = await GET('/api/photos');
  // Personal takes in diary and step pictures too (the same as the server's ?kind=personal).
  const ofKind = (k) => (!k ? all : all.filter((p) => (k === 'personal' ? ['personal', 'meal', 'step'].includes(p.kind) : p.kind === k)));
  const photos = ofKind(kind);
  main.innerHTML = topbar('Photos', `<button type="button" class="btn primary" id="up">${icon('upload')}<span>Upload</span></button>`) + `
    ${filterButton()}
    <div class="pgrid">${photos.map((p) => `<figure data-ph="${p.id}"><img data-photo="${p.id}" alt="${esc(p.caption)}" loading="lazy">${p.recipe_title || p.caption || p.item_key ? `<figcaption>${esc(p.recipe_title || p.caption || p.item_key)}</figcaption>` : ''}</figure>`).join('') || (all.length ? '<div class="empty"><h2>Nothing matches</h2><p>Try fewer filters.</p><button type="button" class="btn" id="pclear">Clear all filters</button></div>' : '<div class="empty">No photos yet. Upload one of a recipe, food or meal.</div>')}</div>`;
  filterBadge($('#rfilt'), kind ? 1 : 0);
  $('#rfilt').onclick = () => filterSheet({
    fields: '<label class="f"><span>Type</span><select id="fkind" data-k="kind"></select></label>',
    now: { kind }, blank: { kind: '' },
    draw: (d, el) => {
      $('#fkind', el).innerHTML = filterOptions([['', 'All'], ['personal', 'Personal'], ['professional', 'Professional']].map(([k, l]) => [k, `${l} (${ofKind(k).length})`]), d.kind);
      return showCount(ofKind(d.kind).length, 'photo');
    },
    apply: (d) => { S.set('photoKind', d.kind); render(); },
  });
  $('#pclear')?.addEventListener('click', () => { S.set('photoKind', ''); render(); });
  // every picture is of something, so Upload asks what (the same "Photo of" as after Snap)
  $('#up').onclick = () => pickPhoto(false).then((file) => { if (file) photoOfSheet(newShot(file)); });
  $$('[data-ph]').forEach((f) => f.onclick = () => photoLightbox(photos.find((p) => p.id === Number(f.dataset.ph))));
}
async function photoLightbox(p) {
  const recipes = await GET('/api/recipes');
  // A diary, step or food picture stays what it is: only its caption can change.
  const fixed = p.kind === 'meal' || p.kind === 'step' || !!p.item_key;
  const s = sheet(`<div class="stack"><img data-photo="${p.id}" alt="${esc(p.caption)}" style="border-radius:10px;max-height:60vh;object-fit:contain;margin:auto">
    <label class="f"><span>Caption</span><input type="text" id="pc" value="${esc(p.caption)}"></label>
    <div class="grid2" ${fixed ? 'hidden' : ''}><label class="f"><span>Type</span><select id="pk2"><option value="personal" ${p.kind === 'personal' ? 'selected' : ''}>Personal</option><option value="professional" ${p.kind === 'professional' ? 'selected' : ''}>Professional</option></select></label>
    <label class="f"><span>Recipe</span><select id="pr">${recipes.some((r) => r.id === p.recipe_id) ? '' : '<option value="">None</option>'}${recipes.map((r) => `<option value="${r.id}" ${r.id === p.recipe_id ? 'selected' : ''}>${esc(r.title)}</option>`).join('')}</select></label></div>
    <div class="row" id="prl"><button class="btn sm" id="pgo">${icon('book')}View recipe</button><button class="btn sm" id="ped">${icon('edit')}Edit recipe</button></div>
    <div class="row"><button class="btn danger" id="pd">${icon('trash')}Delete</button>${p.recipe_id && !fixed ? `<button class="btn" id="cov">Use as recipe cover</button>` : ''}<span class="spacer"></span><button class="btn" data-close>Close</button><button class="btn primary" id="ps">Save</button></div></div>`, { wide: true });
  hydratePhotos(s.el);
  // View/edit links follow the Recipe dropdown, so a just-picked recipe can be opened too.
  const rsel = $('#pr', s.el), rlinks = $('#prl', s.el);
  const syncLinks = () => { rlinks.style.display = rsel.value && !fixed ? '' : 'none'; };
  rsel.onchange = syncLinks; syncLinks();
  const go = (suffix) => { const id = rsel.value; if (!id) return; s.close(); location.hash = `#/recipe/${id}${suffix}`; };
  $('#pgo', s.el).onclick = () => go('');
  $('#ped', s.el).onclick = () => go('/edit');
  $('#ps', s.el).onclick = async () => { try { await PUT(`/api/photos/${p.id}`, { caption: $('#pc', s.el).value, ...(fixed ? {} : { kind: $('#pk2', s.el).value, recipe_id: $('#pr', s.el).value ? Number($('#pr', s.el).value) : null }) }); s.close(); render(); } catch (e) { fail(e); } };
  $('#pd', s.el).onclick = async () => { try { await DEL(`/api/photos/${p.id}`); photoCache.delete(p.id); s.close(); render(); } catch (e) { fail(e); } };
  if ($('#cov', s.el)) $('#cov', s.el).onclick = async () => { try { await PUT(`/api/recipes/${p.recipe_id}`, { cover_photo_id: p.id }); toast('Cover set'); s.close(); render(); } catch (e) { fail(e); } };
}

// ------------------------------------------------------------------ NOTES / IDEAS
async function viewNotes(main) {
  const notes = await GET('/api/notes');
  loadIdeas(await GET('/api/ideas?limit=-1'), 6);
  main.innerHTML = topbar('Ideas & notes', `<button class="btn primary" id="nn">${icon('plus')}<span>Note</span></button>`) + `
    <div id="ideabox"><div class="section-title" style="margin-top:0"><h2>Haven't had these in a while</h2>${ideaArrows()}</div>
    <div class="rgrid" id="ideas">${ideaCards()}</div></div>
    <div class="section-title"><h2>Meal prep ideas, guides and notes</h2></div>
    <div class="stack" id="notes">${notes.map((n) => `<div class="card"><div class="row"><h3 class="grow" style="margin:0">${esc(n.title)}</h3><span class="tag ${n.kind === 'idea' ? 'warm' : 'green'}">${esc(n.kind)}</span><button class="btn sm icon ghost" data-en="${n.id}" aria-label="Edit">${icon('edit')}</button></div>${md(n.body)}</div>`).join('') || '<div class="empty">No notes yet.</div>'}</div>`;
  $('#nn').onclick = () => noteSheet({});
  bindIdeas();
  $$('[data-en]').forEach((b) => b.onclick = () => noteSheet(notes.find((n) => n.id === Number(b.dataset.en))));
  // Each bullet is a food (or a few): tap for its picture, what's in the kitchen, and add to grocery.
  const lis = $$('#notes .prose li');
  lis.forEach((li) => { li.classList.add('nitem'); li.tabIndex = 0; li.setAttribute('role', 'button'); li.insertAdjacentHTML('beforeend', GO); });
  $('#notes').onclick = (e) => { const li = e.target.closest('li.nitem'); if (li && !e.target.closest('a')) noteItemSheet(li.textContent); };
  $('#notes').onkeydown = (e) => { const li = e.target.closest('li.nitem'); if (li && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); noteItemSheet(li.textContent); } };
  // a small picture or icon in front of each bullet (its first food), when there is one
  const firsts = lis.map((li) => noteItems(li.textContent).items[0] || '');
  const names = [...new Set(firsts.filter(Boolean))];
  if (!names.length) return;
  try {
    const found = await api('/api/items/lookup', { method: 'POST', body: { names }, nocache: true });
    const pic = Object.fromEntries(found.map((x) => [x.name, x.photo_id]));
    lis.forEach((li, i) => { if (firsts[i] && (pic[firsts[i]] || FoodIcons.foodIcon(firsts[i], true)) && li.isConnected) li.insertAdjacentHTML('afterbegin', ithumb(firsts[i], pic[firsts[i]], false, 'sm')); });
    hydratePhotos($('#notes'));
  } catch { /* server without /api/items/lookup yet: plain bullets */ }
}

// The foods in one note bullet. 'Whey Protein: A complete protein source' -> Whey protein;
// 'Nut Milk or Coconut Water: ...' and 'Cacao/Cacao Nibs: ...' -> both; 'Berry Blast: Berries,
// banana, spinach, and whey protein.' -> the listed foods (3+ means the head is just a name for the
// mix); '(e.g., strawberries, blueberries)' adds the examples. A list only counts when it starts right
// after the colon and every piece is a short name, so 'Source of omega-3s, fiber' isn't one.
const NOTE_STOP = /^(a|an|the|of|for|to|in|on|with|and|or|is|are|be|can|may|might|add|adds|has|have|help|helps|known|popular|also|good|great|rich|high|low|contains|provide|provides|offer|offers|give|gives|make|makes|support|supports|boost|boosts|source|etc|which|that|best|more|less|very|it|its)$/i;
function noteItems(text) {
  const line = String(text || '').trim().replace(/\.$/, '');
  const c = line.indexOf(':');
  const head = (c > 0 ? line.slice(0, c) : line).replace(/\s*\(.*?\)\s*/g, ' ').trim();
  let rest = c > 0 ? line.slice(c + 1).trim() : '';
  const split = (t) => t.split(/\s*,\s*(?:and\s+|or\s+)?|\s+and\s+|\s+or\s+/i).map((p) => p.trim().replace(/\.$/, ''));
  const food = (p) => p && p.split(/\s+/).length <= 3 && !p.split(/\s+/).some((w) => NOTE_STOP.test(w));
  const eg = [];
  rest = rest.replace(/\((?:e\.?g\.?|i\.?e\.?|like|such as)[,:]?\s*([^)]*)\)/gi, (m, x) => { eg.push(...split(x).filter(food)); return ' '; })
    .replace(/\s*\(.*?\)\s*/g, ' ').trim();
  const heads = head.split(/\s*\/\s*|\s+or\s+|\s*&\s*/i).map((s) => s.trim()).filter(Boolean);
  let list = [];
  if (rest) { const parts = split(rest); if (food(parts[0])) list = parts.filter(food); }
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  const items = [...(list.length >= 3 ? list : list.length === 2 ? [...heads, ...list] : heads), ...eg].map(cap);
  const seen = new Set();
  return { items: items.filter((x) => !seen.has(x.toLowerCase()) && seen.add(x.toLowerCase())), about: c > 0 ? line.slice(c + 1).trim() : '', head };
}
// Is catalog food f really this item? The search also finds 'Collards' for collagen and 'Ice cream
// sandwich' for sandwich: every word must be in the name's first two parts, and the part with the
// item's last word must start with one of its words, end with that word and add at most two more.
function catalogFits(item, f) {
  const words = (t) => (t.toLowerCase().match(/[a-z]+/g) || []).map((x) => x.replace(/ies$/, 'y').replace(/s$/, ''));
  const iw = words(item); if (!iw.length) return false;
  const parts = f.name.split(',').slice(0, 2).map(words);
  if (!iw.every((x) => parts.some((p) => p.includes(x)))) return false;
  const at = parts.findIndex((q) => q.includes(iw[iw.length - 1])), p = parts[at];
  // 'Seeds, chia seeds' and 'Spices, nutmeg' are fine; 'Bread, cinnamon' is bread
  if (at === 1 && !parts[0].every((x) => iw.includes(x) || /^(seed|nut|beverage|spice|seaweed|fish|vegetable|fruit|cereal)$/.test(x))) return false;
  const q = p.filter((x) => !/^(root|raw|fresh|whole|plain)$/.test(x)); // 'Ginger root' is ginger, 'Oat bran' isn't oats
  return iw.includes(p[0]) && q[q.length - 1] === iw[iw.length - 1] && p.filter((x) => !iw.includes(x)).length <= 2;
}
async function noteItemSheet(text) {
  const { items, about, head } = noteItems(text);
  const s = sheet(`<h2>${esc(head || text)}</h2><div class="stack">
    ${about ? `<p class="muted" style="margin:0">${esc(about)}</p>` : ''}
    <div class="stack" id="ni">${items.map((n, i) => `<div class="card ni" data-i="${i}"><div class="row"><span class="ithumb none" aria-hidden="true">${foodPic(n)}</span><h3 class="grow" style="margin:0">${esc(n)}</h3></div><div class="muted">Checking your kitchen...</div></div>`).join('')}</div>
    <div class="row end"><button class="btn" data-close>Close</button></div></div>`, { wide: true });
  let info = [];
  const look = async () => { try { info = await api('/api/items/lookup', { method: 'POST', body: { names: items }, nocache: true }); } catch { /* old server: names only */ } };
  await look();
  const foods = await Promise.all(items.map((n) => api('/api/foods?q=' + encodeURIComponent(n) + '&limit=5', { nocache: true }).then((r) => r.find((f) => catalogFits(n, f)) || null).catch(() => null)));
  const card = (n, i) => {
    const x = info.find((y) => y.name === n) || { kitchen: [], on_list: [] }, f = foods[i];
    const pic = `<button type="button" class="ni-pic ${x.photo_id ? '' : 'ni-none'}" data-ipic="${esc(n)}" data-pid="${x.photo_id || ''}" title="Change picture" aria-label="Picture of ${esc(n)}">${x.photo_id ? `<img data-photo="${x.photo_id}" alt="">` : foodPic(n)}</button>`;
    const where = (k) => (LOCS.find(([l]) => l === k.location) || [, 'Kitchen'])[1];
    const have = x.kitchen.map((k) => { const e = expInfo(k); return `<li><span class="grow">${esc(k.name)}${k.qty ? ` <span class="muted">· ${esc(k.qty)}</span>` : ''}${k.match === 'similar' ? ' <span class="tag">similar</span>' : ''}</span><span class="muted">${where(k)}</span>${e.text ? `<span class="exp exp-${e.cls}">${e.text}</span>` : ''}</li>`; }).join('');
    const nut = f && f.kcal != null ? `${esc(f.name)}: ${Math.round(f.kcal)} kcal${f.serving ? ' per ' + esc(f.serving) : ''}${f.protein_g != null ? ` · ${Math.round(f.protein_g)} g protein` : ''}` : '';
    const listed = x.on_list.length ? `<div class="sub">On your grocery list: ${x.on_list.map((g) => esc(g.name + (g.qty ? ' · ' + g.qty : ''))).join(', ')}</div>` : '';
    return `<div class="ni-grid">${pic}<div class="stack" style="gap:6px"><h3 style="margin:0">${esc(n)}</h3>${nut ? `<div class="muted">${nut}</div>` : ''}${f ? descLine(f.description) : ''}
      <div><strong>In my kitchen</strong>${have ? `<ul class="list ni-have">${have}</ul>` : '<div class="muted">None</div>'}</div>${listed}
      <div class="row"><button class="btn sm primary" data-add="${i}">${icon('cart')}Add to grocery</button></div></div></div>`;
  };
  const paint = () => { const box = $('#ni', s.el); if (!box) return; box.innerHTML = items.map((n, i) => `<div class="card ni">${card(n, i)}</div>`).join(''); hydratePhotos(box); };
  paint();
  s.onBack = () => look().then(paint); // a new picture, or one more on the grocery list
  $('#ni', s.el).onclick = async (e) => {
    if (ipicClick(e, s)) return;
    const b = e.target.closest('[data-add]'); if (!b) return;
    const i = Number(b.dataset.add), n = items[i], f = foods[i];
    const add = async (x) => { await POST('/api/grocery', { name: x.name, qty: x.qty, note: x.note }); toast(`Added ${x.name}`, 2400, null, '#/grocery'); const y = info.find((z) => z.name === n); if (y) y.on_list = [...y.on_list, { name: x.name, qty: x.qty }]; paint(); };
    // added: back to the note, whose other foods may be wanted too
    if (f) { const q = foodQtySheet({ ...f, name: n, source: 'note' }, { title: 'Add to the grocery list', from: s }, (x) => add(x).then(() => q.leave())); }
    else try { await add({ name: n, qty: '' }); } catch (err) { fail(err); }
  };
}
function noteSheet(n) {
  const s = sheet(`<h2>${n.id ? 'Edit note' : 'New note'}</h2><div class="stack">
    <label class="f"><span>Title</span><input type="text" id="nt" value="${esc(n.title)}"></label>
    <label class="f"><span>Kind</span><select id="nk">${['idea', 'meal prep', 'guide', 'note'].map((k) => `<option ${k === (n.kind || 'idea') ? 'selected' : ''}>${k}</option>`).join('')}</select></label>
    <label class="f"><span>Text (lines starting with "-" become bullets, "##" a heading)</span><textarea id="nb" style="min-height:200px">${esc(n.body)}</textarea></label>
    <div class="row">${n.id ? `<button class="btn danger" id="nd">${icon('trash')}Delete</button>` : ''}<span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="ns">Save</button></div></div>`, { wide: true });
  $('#ns', s.el).onclick = async () => {
    const body = { title: $('#nt', s.el).value.trim() || 'Untitled', kind: $('#nk', s.el).value, body: $('#nb', s.el).value };
    try { if (n.id) await PUT(`/api/notes/${n.id}`, body); else await POST('/api/notes', body); s.close(); render(); } catch (e) { fail(e); }
  };
  if (n.id) $('#nd', s.el).onclick = async () => { try { await DEL(`/api/notes/${n.id}`); s.close(); render(); } catch (e) { fail(e); } };
}

// ------------------------------------------------------------------ boot
// Invite link: #setup=<base64url of {"gist":..,"base":..,"code":..}>, with a single-use invite code (Settings > Invite
// someone), and "scan" when it lets them scan photos. Opening one stores the connection and lands on #/join.
function inviteURL(code, scan) {
  const b64 = btoa(JSON.stringify({ gist: S.get('gistUrl', ''), base: apiBase(), code, ...(scan ? { scan } : {}) })).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  return location.origin + location.pathname + '#setup=' + b64;
}
function applyInvite(text) {
  const cfg = Shared.readInvite(text);
  if (!cfg) return false;
  try {
    // Without a code there is nobody to join: a link from before accounts, which held the household's key ("key"), or one
    // that only connects a device to the PC. Whoever is signed in here stays that, and connected as they are.
    if (!cfg.code && signedIn()) { toast('You\'re signed in already. That link has nothing new.', 4000); return true; }
    signOut(); // whoever opened the link signs in as themselves
    S.set('inviteCode', cfg.code || null); // joinHousehold fills it in
    if (cfg.key && !cfg.code) S.set('oldSignIn', 'link'); else if (cfg.code) localStorage.removeItem('mp.oldSignIn');
    S.set('gistUrl', cfg.gist || '');
    S.set('apiBase', (cfg.base || '').replace(/\/+$/, '')); // the gist corrects it if the tunnel moved
    S.set('scanToken', cfg.scan || null); // photo scanning only if the owner allowed it in this invite
    return true;
  } catch { return false; }
}
// Opened with an invite link, or one pasted in the address bar of a page that is open.
function takeInvite() {
  if (!/^#(setup|invite)=/.test(location.hash)) return;
  const ok = applyInvite(location.hash);
  history.replaceState(null, '', location.pathname + (ok ? '#/join' : '#/diary')); // keep the code out of history
}
// Before accounts a device kept its household's key, and a token for the person who signed in with their name. Neither opens
// anything now. A device that was signed in that way drops its copies, as when signing out, and is told on the sign-in page.
function forgetOldSignIn() {
  if (!signedIn() && (S.get('personToken') || S.get('apiKey'))) { signOut(); S.set('oldSignIn', 'device'); }
  for (const k of ['apiKey', 'personToken', 'ownKey', 'legacyJoin', 'invite']) localStorage.removeItem('mp.' + k);
}
forgetOldSignIn();
takeInvite();
// Shared from another app (phone Share -> Meal Prep, manifest share_target): a recipe link opens the importer.
{
  const q = new URLSearchParams(location.search);
  const shared = q.get('url') || ((q.get('text') || '').match(/https?:\/\/\S+/) || [])[0];
  if (q.has('url') || q.has('text') || q.has('title')) history.replaceState(null, '', location.pathname + (shared ? '#/recipe/new' : location.hash));
  if (shared) state.newRecipe = { url: shared };
}
render();
syncHistory(); // a reload can land on a sheet's history entry with no sheet open
try { const said = sessionStorage.getItem('mp.said'); if (said) { sessionStorage.removeItem('mp.said'); toast(said, 6000); } } catch { /* private window */ }
if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('sw.js').catch(() => {});
