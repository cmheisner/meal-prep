'use strict';
/* Deleting an account without the app (delete-account.html). The address can go on a store page.
 * It signs in for itself, for this one thing: the token stays in memory, works for 30 minutes at most (`brief`) and is ended on
 * Cancel, on leaving the page and by the deletion. The app's own sign-in on this device isn't read or changed, unless the
 * account that was deleted is the one the app uses here: then what the app saved of it goes too.
 * The server's address is never taken from this page's own link: whoever made the link would get the password. */
(() => {
  const $ = (s, el = document) => el.querySelector(s), { esc } = Shared;
  const meta = (n) => ($(`meta[name="mealprep-${n}"]`).content || '').trim();
  const saved = (k) => { try { return JSON.parse(localStorage.getItem('mp.' + k)) || ''; } catch { return ''; } }; // the app's settings, only read
  const where = $('#where'), form = $('#in'), say = $('#say');
  let base = '', gist = '', token = '', password = '', email = '', open = null;

  // ---- where the server is: this page comes from it, else the address filled in at release, else what the app has here
  function find() {
    base = location.pathname.startsWith('/app/') ? location.origin : meta('server') || String(saved('apiBase'));
    base = base.replace(/\/+$/, '');
    gist = meta('server') || location.pathname.startsWith('/app/') ? '' : String(saved('gistUrl'));
    known();
  }
  function known() { const ok = !!(base || gist); where.hidden = ok; form.hidden = !ok; }
  where.onsubmit = (e) => {
    e.preventDefault();
    const text = where.link.value.trim(), inv = Shared.readInvite(text);
    if (inv) { base = String(inv.base || '').replace(/\/+$/, ''); gist = String(inv.gist || ''); }
    else if (/^https:\/\/gist\.github\.com\//i.test(text)) gist = text;
    if (!base && !gist) { where.link.setCustomValidity('That isn\'t an invite link.'); where.link.reportValidity(); return; }
    known(); form.email.focus();
  };
  where.link.oninput = () => where.link.setCustomValidity('');

  class Problem extends Error { constructor(msg, status = 0) { super(msg); this.status = status; } }
  const OFFLINE = 'Can\'t reach Meal Prep right now. Nothing was deleted. Try again in a few minutes.';
  async function once(path, body, timeout) {
    const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), timeout), headers = {};
    if (token) headers.Authorization = 'Bearer ' + token;
    if (body) headers['Content-Type'] = 'application/json';
    let res;
    try { res = await fetch(base + path, { method: body ? 'POST' : 'GET', headers, body: body && JSON.stringify(body), signal: ctl.signal, cache: 'no-store' }); }
    catch { throw new Problem(OFFLINE); } finally { clearTimeout(t); }
    if ([502, 503, 504, 530].includes(res.status)) throw new Problem(OFFLINE); // the tunnel is up, the server behind it isn't
    const j = await res.json().catch(() => null);
    if (!res.ok || !j) throw new Problem((j && typeof j.detail === 'string' && j.detail) || 'That didn\'t work. Try again.', res.status || 500);
    return j;
  }
  async function ask(path, body, timeout = 20000) {
    try { if (!base) throw new Problem(OFFLINE); return await once(path, body, timeout); }
    catch (e) { // the address may have changed since it was saved: the Gist has the new one
      if (e.status || !gist) throw e;
      const now = await Shared.gistAddress(gist).catch(() => '');
      if (!now || now === base) throw e;
      base = now;
      return once(path, body, timeout);
    }
  }

  // ---- the sign-in of this page
  function signOut() {
    const was = token;
    token = ''; password = '';
    if (was) fetch(base + '/api/auth/logout', { method: 'POST', headers: { Authorization: 'Bearer ' + was, 'Content-Type': 'application/json' }, body: '{}', keepalive: true }).catch(() => {});
  }
  function start() { signOut(); if (open) open.close(); form.reset(); note(''); form.hidden = false; $('#go').disabled = false; known(); }
  window.addEventListener('pagehide', signOut);
  window.addEventListener('pageshow', (e) => { if (e.persisted && $('#done').hidden) start(); }); // back to a kept page: from the beginning
  function note(text) { say.textContent = text; say.hidden = !text; }

  form.onsubmit = async (e) => {
    e.preventDefault();
    const b = $('#go');
    if (b.disabled) return;
    b.disabled = true; note(''); email = form.email.value.trim();
    try {
      token = (await ask('/api/auth/login', { email, password: form.password.value, label: 'Delete account page', brief: true })).token;
      password = form.password.value;
      await preview();
    } catch (err) { signOut(); note(err.message); }
    form.password.value = ''; b.disabled = false;
  };

  // ---- a sheet, with the same bar as the app's: the main action in the middle, Cancel on the right
  function sheet(html, main, close, danger = false) {
    if (open) open.close();
    const el = document.createElement('div'); el.className = 'scrim';
    el.innerHTML = `<div class="sheet" role="dialog" aria-modal="true" tabindex="-1"><div class="sheet-body">${html}</div><div class="sheet-foot"><div class="sheet-bar">${main ? `<button class="btn primary sb-main ${danger ? 'danger' : ''}" data-main>${main}</button>` : ''}<button class="btn" data-close>${close}</button></div></div></div>`;
    document.body.append(el); document.body.style.overflow = 'hidden';
    const back = document.activeElement, bg = $('main'); bg.inert = true;
    const s = { el, close() { el.remove(); document.body.style.overflow = ''; bg.inert = false; open = null; if (back) back.focus(); } };
    el.onkeydown = (e) => { if (e.key === 'Escape') $('[data-close]', el).click(); };
    $('.sheet', el).focus();
    return open = s;
  }

  async function preview(said = '') {
    const w = await ask('/api/auth/delete');
    if (w.blocked) {
      signOut();
      const s = sheet(`<h2>Delete my account</h2><p>${esc(w.blocked)}</p>`, '', 'Close');
      $('[data-close]', s.el).onclick = () => s.close();
      return;
    }
    const words = Shared.leaving(w, email);
    const s = sheet(`<h2>Delete my account</h2><div class="stack">${said ? `<p class="banner" style="margin:0" role="alert">${esc(said)}</p>` : ''}${words.html}</div>`, words.button, 'Cancel', true);
    const no = $('[data-close]', s.el), yes = $('[data-main]', s.el);
    no.onclick = () => { signOut(); s.close(); note('Nothing was deleted. You\'re signed out of this page.'); };
    yes.onclick = async () => {
      yes.disabled = no.disabled = true; yes.textContent = 'Deleting...';
      try {
        await ask('/api/auth/delete', { password, erase_household: w.erases_household }, 60000);
        return done(w.backup_days);
      } catch (err) {
        if (err.status === 409) return preview(err.message).catch((x) => { signOut(); s.close(); note(x.message); }); // it says something else now
        if (!err.status) { // no answer: it may have been done all the same
          const gone = await ask('/api/auth/delete').then(() => false, (x) => (x.status === 401 ? true : null));
          if (gone) return done(w.backup_days);
          if (gone === null) err = new Problem('No answer came, so we can\'t tell if it was done. Try to sign in here in a few minutes: if that email has no account any more, it is deleted.');
        }
        if (err.status === 401 && /^sign in/i.test(err.message)) err = new Problem('This page was signed out. Sign in again: if that email has no account any more, it is deleted.');
        signOut(); s.close(); note(err.message);
      }
    };
  }

  function done(days) {
    token = ''; password = ''; // the server ended it with the account
    if (open) open.close();
    // The app on this device, if it was this account's: nothing of it stays here. An app that is open notices and shows its sign-in page.
    if (String((saved('account') || {}).email || '').toLowerCase() === email.toLowerCase()) {
      Shared.forgetSaved();
      try { indexedDB.deleteDatabase('mealprep'); } catch { /* none */ }
    }
    for (const x of ['#in', '#facts', '#cant', '#lead']) $(x).hidden = true;
    const box = $('#done'); box.hidden = false;
    box.innerHTML = `<h2>Your account is deleted</h2><p style="margin:0"><b>${esc(email)}</b> has no Meal Prep account any more, and what you were shown is gone.</p>
      <p style="margin:0">The nightly backups lose it too within about ${Number(days) || 30} days.</p>
      <p class="muted" style="margin:0">You're signed out everywhere. There's nothing left to do: you can close this page and remove the app.</p>`;
    window.scrollTo(0, 0);
  }

  // ---- forgotten password: a code by email, then a new password, then on to what will be deleted
  $('#forgot').onclick = () => {
    let sent = false;
    const s = sheet(`<h2>Reset your password</h2><form class="stack" id="fp">
      <label class="f"><span>Email</span><input type="email" name="email" autocomplete="username" value="${esc(form.email.value.trim())}" required></label>
      <div class="stack" id="fp-2" hidden><p class="muted" style="margin:0">If that email has an account, a 6-digit code is on its way. It works for 15 minutes. Look in the spam folder too.</p>
        <label class="f"><span>Code</span><input type="text" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6"></label>
        <label class="f"><span>New password</span><input type="password" name="password" autocomplete="new-password"><small class="muted">At least 8 characters. Your devices are signed out.</small></label></div>
      <p class="banner" style="margin:0" id="fp-say" role="alert" hidden></p></form>`, 'Send me a code', 'Cancel');
    const f = $('#fp', s.el), b = $('[data-main]', s.el), tell = (t) => { $('#fp-say', s.el).textContent = t; $('#fp-say', s.el).hidden = !t; };
    $('[data-close]', s.el).onclick = () => s.close();
    b.onclick = () => f.requestSubmit();
    f.onsubmit = async (e) => {
      e.preventDefault();
      if (b.disabled) return;
      b.disabled = true; tell('');
      try {
        email = f.email.value.trim();
        if (!sent) {
          await ask('/api/auth/forgot', { email });
          if (open !== s) return;
          sent = true; $('#fp-2', s.el).hidden = false; f.code.required = f.password.required = true; f.email.readOnly = true; b.textContent = 'Save and continue'; f.code.focus();
        } else {
          const pw = f.password.value;
          const r = await ask('/api/auth/reset', { email, code: f.code.value.trim(), password: pw, label: 'Delete account page', brief: true });
          token = r.token; password = pw;
          if (open !== s) return signOut(); // Cancel meanwhile
          form.email.value = email;
          await preview();
        }
      } catch (err) { if (token) { signOut(); s.close(); note(err.message); } else tell(err.message); }
      b.disabled = false;
    };
    f.email.focus();
  };

  const contact = meta('contact');
  if (contact) {
    const link = `<a href="mailto:${esc(contact)}?subject=Delete%20my%20Meal%20Prep%20account">${esc(contact)}</a>`;
    $('[data-help]').innerHTML = `write to ${link}, from the email address of the account if you can. We help you back in, or delete the account for you.`;
    $('[data-contact]').innerHTML = `No link any more? Write to ${link}.`;
  }
  const theme = saved('theme');
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme;
  find();
})();
