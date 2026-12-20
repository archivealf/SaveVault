// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// The Save Garage Discord invite, with a failover. This is the one place the two URLs live: the vanity invite is used
// by default, and the older permanent invite is used only when the vanity cannot be resolved. The page asks Discord's
// public API whether the vanity invite is alive, at most once every TTL (cached), and points every link tagged
// data-sg-discord at the chosen URL. Links start on the best value known without a network call (the vanity, or the
// last cached result) and are updated in place once the check returns. Loaded before app.js; attaches window.SGDiscord.
(() => {
  const PRIMARY = 'https://discord.gg/savegarage';          // the vanity invite, preferred
  const FALLBACK = 'https://discord.gg/7EMQKtMX48';         // the older permanent invite, used only if the vanity is dead
  const CODE = 'savegarage';                                // the vanity invite code, resolved against Discord's API
  const API = 'https://discord.com/api/v10/invites/' + CODE;
  const TTL_MS = 12 * 60 * 60 * 1000;                       // re-check at most twice a day, never on every click
  const STORE_KEY = 'sg.discordInvite';

  const store = (() => { try { return typeof localStorage !== 'undefined' ? localStorage : null; } catch { return null; } })();
  let mem = null;                                           // { url, ts } for this page, backed by localStorage

  // the URL to use given whether the vanity resolved: true -> vanity, anything else -> the fallback
  const pick = ok => (ok ? PRIMARY : FALLBACK);

  function cached() {
    if (mem) return mem;
    try { const raw = store && store.getItem(STORE_KEY); if (raw) { const v = JSON.parse(raw); if (v && v.url) return (mem = v); } } catch {}
    return null;
  }
  function remember(url) {
    mem = { url, ts: Date.now() };
    try { store && store.setItem(STORE_KEY, JSON.stringify(mem)); } catch {}
    return url;
  }
  const fresh = () => { const c = cached(); return !!c && Date.now() - (c.ts || 0) < TTL_MS; };

  // the best invite known right now without a network call; the vanity until a check says otherwise
  const url = () => { const c = cached(); return (c && c.url) || PRIMARY; };

  // ask Discord whether the vanity invite resolves; true only on a 2xx, false on any error, 404 or network failure
  async function check(fetchImpl) {
    const f = fetchImpl || (typeof fetch !== 'undefined' ? fetch : null);
    if (!f) return false;
    try { const res = await f(API, { method: 'GET', headers: { Accept: 'application/json' } }); return !!(res && res.ok); }
    catch { return false; }
  }

  // point every tagged Discord link at the chosen URL (DOM only; no-op outside a browser)
  function apply(u) {
    if (typeof document === 'undefined') return;
    for (const a of document.querySelectorAll('a[data-sg-discord]')) a.setAttribute('href', u);
  }

  // the URL to use, checking Discord at most once per TTL and caching the result; updates the page's links in place
  async function resolve(fetchImpl) {
    if (fresh()) { const u = url(); apply(u); return u; }
    const chosen = remember(pick(await check(fetchImpl)));
    apply(chosen);
    return chosen;
  }

  const api = { PRIMARY, FALLBACK, CODE, url, pick, check, apply, resolve, _ttlMs: TTL_MS, _storeKey: STORE_KEY };
  globalThis.SGDiscord = api;

  if (typeof document !== 'undefined') {
    const go = () => { try { resolve(); } catch {} };          // confirm the vanity in the background; links update when it returns
    if (document.readyState !== 'loading') go(); else document.addEventListener('DOMContentLoaded', go);
  }
})();
