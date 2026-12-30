// What the app (app.js) and the page for deleting an account without it (delete-account.js) both need: where the server is,
// what deleting an account takes with it, and clearing a device. Nothing here runs by itself or saves anything.
const Shared = (() => {
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // The server's address from the Gist the PC writes it in ('' = none there; throws when it can't be reached).
  async function gistAddress(gist) {
    const g = String(gist || '').trim();
    if (!g) return '';
    let url = '';
    const m = g.match(/gist\.github\.com\/([^/]+)\/([0-9a-f]+)/i);
    const id = (m && m[2]) || (g.match(/^([0-9a-f]{20,})$/i) || [])[1];
    if (id) {
      // The API is not CDN-cached, so it sees a new URL right away.
      const res = await fetch(`https://api.github.com/gists/${id}`, { cache: 'no-store' });
      if (res.ok) {
        const j = await res.json();
        const file = Object.values(j.files || {}).find((f) => /meal/i.test(f.filename)) || Object.values(j.files || {})[0];
        url = (file && file.content || '').trim();
      } else if (m) {
        // Rate limited: the raw URL (no commit id) can lag a few minutes but has no limit.
        url = (await (await fetch(`https://gist.githubusercontent.com/${m[1]}/${id}/raw/mealprep-url.txt?t=${Date.now()}`, { cache: 'no-store' })).text()).trim();
      }
    } else {
      url = (await (await fetch(g + (g.includes('?') ? '&' : '?') + 't=' + Date.now(), { cache: 'no-store' })).text()).trim();
    }
    return /^https?:\/\/\S+$/.test(url) ? url.replace(/\/+$/, '') : '';
  }

  // What an invite link says ({ gist, base, code, scan }), or null when the text isn't one.
  function readInvite(text) {
    const m = String(text || '').match(/#(?:setup|invite)=([A-Za-z0-9+/=_-]+)/);
    if (!m) return null;
    try {
      const cfg = JSON.parse(atob(m[1].replace(/-/g, '+').replace(/_/g, '/')));
      return cfg.gist || cfg.base ? cfg : null;
    } catch { return null; }
  }

  // GET /api/auth/delete in words, as two lists: what goes and what stays. button: what the red button says.
  function leaving(w, email) {
    const names = (l) => l.map((n) => `<b>${esc(n)}</b>`).join(', ').replace(/, (?=[^,]*$)/, ' and ');
    const c = w.counts, n = (x, one, many) => `${x.toLocaleString()} ${x === 1 ? one : many}`, li = (x) => (x ? `<li>${x}</li>` : '');
    const all = w.erases_household, hh = w.household && `<b>${esc(w.household.name)}</b>`;
    const goes = li(`Your account, <b>${esc(email)}</b>, and its sign-in on all your devices`)
      + (w.person ? li(`Your food diary (${n(c.diary, 'entry', 'entries')}), your weights (${c.weights.toLocaleString()}), your water, your details, your votes, your usual changes to recipes and what you always use`)
        + li('Your meal photos, and photos you added that aren\'t of a recipe or a food') : '')
      + (all ? li(`Your whole household, ${hh}, since nobody else in it can sign in: its ${[['kitchen', 'kitchen'], ['grocery', 'grocery list and prices']].filter(([k]) => !w.shared_lists.includes(k)).map(([, t]) => t + ', ').join('')}meal plan, notes and foods, ${n(c.recipes, 'recipe', 'recipes')} and ${n(c.photos, 'photo', 'photos')}, also what you shared with everyone`)
        + li(w.without_app.length && `${names(w.without_app)}, who ${w.without_app.length === 1 ? 'doesn\'t' : 'don\'t'} sign in to the app: their diary and weights go too`) : '');
    const stays = (w.stays_for.length ? li(`For ${names(w.stays_for)} in ${hh}: the kitchen, grocery list, meal plan, notes, prices, foods and recipes`)
        + li('Photos you added to a recipe or a food, without your name. The ones you shared with everyone stop being shared') : '')
      + (all ? li(w.shared_lists.length && `The ${w.shared_lists.join(' and ')}${w.shared_lists[1] ? ' lists' : w.shared_lists[0] === 'grocery' ? ' list' : ''} you share with the owner's household: they are that household's`)
        + li('If another household planned, logged or copied one of your recipes: its name in their plan and diary, and their own copy, without your photos') : '');
    const list = (t, l) => (l ? `<div><b>${t}</b><ul style="margin:4px 0 0;padding-left:20px">${l}</ul></div>` : '');
    return { html: `${list('This is deleted for good:', goes)}${list('This stays:', stays)}
      <p style="margin:0"><b>It can't be undone.</b> <span class="muted">Copies stay in the nightly backups for up to about ${w.backup_days} days, then they are gone too.</span></p>`,
    button: all ? 'Delete everything' : 'Delete my account' };
  }

  // The account is deleted: this device keeps only how to reach the server, and the look.
  function forgetSaved() {
    for (const k of Object.keys(localStorage)) if (k.startsWith('mp.') && !['mp.gistUrl', 'mp.apiBase', 'mp.theme'].includes(k)) localStorage.removeItem(k);
  }

  return { esc, gistAddress, readInvite, leaving, forgetSaved };
})();
