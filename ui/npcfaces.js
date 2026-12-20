// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// NPC faces (1.61.0, npcfaces; a player on Discord: "is there not a way to preview NPC model faces before selecting?"):
// a round face portrait on each look a player can pick (NPC swap's cards, Character looks' rows, the new Wardrobe's
// Play as another character sheet), with a bigger picture on hover, on keyboard focus and on tap.
// The pictures are the 3D assets' face shots of the game's people (tools' NPC head export), one per model at
//   thumbs/npc/<joaat of the model name, 8 lowercase hex digits>.webp
// listed in thumbs/manifest.json under "npc" (items.npc, or npc at the top), on the assets origin the page's CSP allows
// for pictures. Without the list, or without a model in it, the row keeps the round initial it has always had (the
// default: nothing here needs a single picture). A picture that fails to load is taken out for the initial (an
// 'error' listener on the document, as the CSP allows no inline handlers), so a broken image never shows.
// Runs in the page (window.SGNpcFaces, read by ui/app.js and ui/wardrobe/index.js) and in Node (tests/test_npcfaces_161.py).
(() => {
  const HEX8 = /^[0-9a-f]{8}$/;
  const MAX = 20000;                       // more names than the game has people: a list past it is cut there
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  // the game's name hash (joaat) of a name, lowercase, as 8 hex digits
  function joaat(t) {
    let h = 0;
    for (const c of new TextEncoder().encode(String(t).toLowerCase())) { h = (h + c) >>> 0; h = (h + (h << 10)) >>> 0; h = (h ^ (h >>> 6)) >>> 0; }
    h = (h + (h << 3)) >>> 0; h = (h ^ (h >>> 11)) >>> 0; h = (h + (h << 15)) >>> 0;
    return h.toString(16).padStart(8, '0');
  }
  // a model's key in the list: the hash of its name ('cs_mandy'), or a hash given as one ('0x1a2b3c4d', '1a2b3c4d')
  function key(model) {
    const s = String(model ?? '').trim().toLowerCase();
    if (!s || s.length > 120) return '';
    const h = s.replace(/^0x/, '');
    if (HEX8.test(h)) return h;
    return /^[a-z0-9_.-]+$/.test(s) ? joaat(s) : '';
  }
  // thumbs/manifest.json (or the faces' own thumbs/npc/manifest.json) -> the Set of model hashes with a face picture (empty for anything else: no list, an older
  // list without "npc", another format, a malformed entry)
  function faces(manifest) {
    const out = new Set();
    const f = String(manifest?.format || '');
    if (!manifest || typeof manifest !== 'object' || !(f.startsWith('save-garage-thumbs/') || f.startsWith('save-garage-npc-thumbs/'))) return out;
    // thumbs/manifest.json: items.npc (or npc); thumbs/npc/manifest.json (tools/thumbs3d render.mjs --npc): items
    const list = f.startsWith('save-garage-npc-thumbs/') ? (Array.isArray(manifest.items) ? manifest.items : [])
      : Array.isArray(manifest.items?.npc) ? manifest.items.npc : Array.isArray(manifest.npc) ? manifest.npc : [];
    for (const x of list.slice(0, MAX)) {
      const h = typeof x === 'string' ? x.trim().toLowerCase().replace(/^0x/, '') : '';
      if (HEX8.test(h)) out.add(h);
    }
    return out;
  }
  const failed = new Set();                // pictures that didn't load in this page: not asked for again
  // the picture of a model, on the assets origin: '' when the list hasn't it (or it failed before)
  function url(model, set, base) {
    const k = key(model);
    if (!k || !set?.has?.(k) || !base) return '';
    try {
      const b = new URL(base), u = new URL(`thumbs/npc/${k}.webp`, b);
      if (u.origin !== b.origin || !/^https?:$/.test(u.protocol) || failed.has(u.href)) return '';
      return u.href;
    } catch { return ''; }
  }
  // a look's portrait: the fallback (the caller's round initial) as it is when there is no picture; else a button
  // with the initial underneath, the picture over it (lazy, its alt the name) and the bigger picture it shows on
  // hover, focus or tap. label: 'Face preview' in the page's language (the button reads "Face preview: Mandy")
  function html({name, url: src, fallback, label = 'Face preview', cls = ''} = {}) {
    const n = String(name ?? '').trim() || '?';
    const fb = fallback || `<span class="npcf-ini" aria-hidden="true">${esc(n.charAt(0).toUpperCase())}</span>`;
    if (!src) return fb;
    return `<button type="button" class="npcf${cls ? ' ' + esc(cls) : ''}" data-npcf aria-expanded="false" aria-label="${esc(`${label}: ${n}`)}" data-no-i18n>${fb}`
      + `<img class="npcf-img" src="${esc(src)}" alt="${esc(n)}" width="96" height="96" loading="lazy" decoding="async" data-npcf-img>`
      + `<span class="npcf-big" aria-hidden="true"><img src="${esc(src)}" alt="" width="256" height="256" loading="lazy" decoding="async" data-npcf-img>`
      + `<span class="npcf-big-n">${esc(n)}</span></span></button>`;
  }
  // a document's listeners, once: a picture in, a picture that failed (the button gives way to its initial), the
  // tap that opens and closes the bigger picture, and Escape, a tap elsewhere or leaving that close it. Escape hides
  // the bigger picture shown by hover or focus too (data-npcf-hide, until the pointer or the focus leaves), and only
  // then: a second Escape goes on to the sheet the list is in
  function install(doc) {
    if (!doc || doc.__sgNpcFaces) return false;
    doc.__sgNpcFaces = true;
    const all = () => [...doc.querySelectorAll('[data-npcf]')];
    const shut = keep => { for (const b of all()) if (b !== keep && b.getAttribute('aria-expanded') === 'true') b.setAttribute('aria-expanded', 'false'); };
    const reset = b => { b.removeAttribute('data-npcf-hide'); b.setAttribute('aria-expanded', 'false'); };
    doc.addEventListener('load', e => { const t = e.target; if (t?.matches?.('.npcf-img')) t.classList.add('is-in'); }, true);
    doc.addEventListener('error', e => {
      const t = e.target;
      if (!t?.matches?.('img[data-npcf-img]')) return;
      if (t.src) failed.add(t.src);
      const b = t.closest('[data-npcf]'), fb = b?.firstElementChild;
      if (b && fb && fb !== t) {
        const had = doc.activeElement === b, row = b.parentElement;
        b.replaceWith(fb);
        if (had) row?.querySelector('button:not([disabled]), a[href], input')?.focus?.();
      } else t.remove();
    }, true);
    doc.addEventListener('click', e => {
      const b = e.target?.closest?.('[data-npcf]');
      shut(b);
      if (!b) return;
      const open = b.getAttribute('aria-expanded') !== 'true' || b.hasAttribute('data-npcf-hide');
      b.removeAttribute('data-npcf-hide');
      b.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    doc.addEventListener('focusout', e => { if (e.target?.matches?.('[data-npcf]')) reset(e.target); });
    doc.addEventListener('mouseout', e => { const b = e.target?.closest?.('[data-npcf]'); if (b && !b.contains(e.relatedTarget)) b.removeAttribute('data-npcf-hide'); });
    doc.addEventListener('keydown', e => {
      if (e.key !== 'Escape') return;
      const a = doc.activeElement, shown = all().filter(b => !b.hasAttribute('data-npcf-hide')
        && (b.getAttribute('aria-expanded') === 'true' || b === a || b.matches(':hover')));
      if (!shown.length) return;
      e.preventDefault();                  // the bigger picture closes, not the sheet it is in
      for (const b of shown) { b.setAttribute('aria-expanded', 'false'); b.setAttribute('data-npcf-hide', ''); }
    }, true);
    return true;
  }

  const api = {joaat, key, faces, url, html, install, failed};
  if (typeof window !== 'undefined') { window.SGNpcFaces = api; if (typeof document !== 'undefined') install(document); }
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
