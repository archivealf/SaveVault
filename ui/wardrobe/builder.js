// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's outfit builder (lane E; ui/wardrobe/CONTRACT.md, "builder.js"). It keeps one draft outfit per
// character in the store (every change is one store.commit, so one undo step) and decides, from the engine's own data,
// what putting a piece on means:
//  - The rules come from GET /api/outfit-editor (host.outfitEditor: engine/outfiteditor.py read()) and nothing else: the
//    wardrobe slot of each garment (its 'slot' in the save's records, else the catalogue's through data.item), the slot
//    pairs the game wears together ('layers', outfiteditor.LAYERS: trousers over underwear, socks under shorts), the two
//    pieces it wears at one slot ('pieceLayers': fishnet tights with underwear), and the pairs of slots the save's own
//    records and the game's whole outfits hold together. Two pieces at one wardrobe slot never stay together (the
//    engine's slot_clash), a piece replaces what covers the same part of the body in 3D (as the Outfit editor's picker
//    does, app.js w3dDress), a one-piece takes off tops and bottoms, and a pair the game wears together always stays,
//    as does underwear under a piece at another slot.
//  - The way a piece is worn (StateName) is the one the game writes for it: the save's records, 'shown', 'modelStates',
//    'guessStates' (in that order, as app.js w3dDress), else /api/equip, else the one way the other colours of its model
//    are worn. A piece with more than one such way gets a small toggle on its chip (tucked in, open, hood up...). A null
//    state in the draft means "the game's way"; target() resolves it.
//  - Each worn piece's status comes from the engine's check (POST /api/outfit-editor/check, run by itself a moment after
//    each change, check_pieces' codes per garment), and before that, or for a piece not worn yet (Browse's tiles), from
//    the same evidence the check reads (the page's w3eStatus rule). STATUS words: safe, added (saving adds it to the
//    wardrobe), experimental (let through by a switch, or a try-on piece), refused (with the reason and its fix),
//    unknown (no check, no engine).
//  - The three experimental switches are offered where they help, and only there (GitHub #263, where the per-character
//    "Allow pieces with an untested way of wearing" was turned on for a piece that needed the per-outfit "Allow pieces
//    the game hasn't given Lucia"): a piece the game hasn't given the character gets "Allow it for this outfit"
//    (allowUnwritten), a piece marked Not tested yet gets "Allow pieces with an untested way of wearing" (allowUntested),
//    any other untested way of wearing gets "Save this way of wearing anyway" (acknowledgeUnverified). The switches'
//    panel says which pieces each one covers, and says so when the one that is on covers nothing and the other is needed.
//  - Writing goes through the page: stage() hands the target to host.stageSlot (the Outfit editor's draft, app.js oeSet)
//    and the page's Save edits writes it with the engine's checks, unchanged.
// The Wearing strip (mount) is the text alternative of the 3D view: one low chip per piece with its picture, name,
// status and way of wearing, and a take-off cross. The selected piece's details sit under the strip: its whole name,
// kind and colour, how it's worn, favourite, hide in the 3D view, keep through Randomise and Clear, take off, and what
// needs doing. The chips are one Tab stop (roving tabindex: arrows, Home and End move, Delete takes off, Esc closes the
// details). The pieces that need attention and the outfit's switches fold under "Problems and options" (1.60.0).
// No DOM, window or storage at import time; everything reaches the page through ctx.
export const NAME = 'builder';
export const LANE = 'E';
// the actions apply() takes ({type, who?, ...}); CONTRACT.md lists their fields. 'untested' {on} and 'acknowledge' {on}
// are the character's experimental options (the engine's allowUntested and acknowledgeUnverified)
export const ACTIONS = Object.freeze(['wear', 'remove', 'state', 'hide', 'pin', 'clear', 'load', 'slot', 'label', 'allow', 'untested', 'acknowledge']);
// a piece's status words (tile marks, chips, the footer count)
export const STATUS = Object.freeze(['safe', 'added', 'experimental', 'refused', 'unknown']);

const HEX8 = /^[0-9a-f]{8}$/;
const BASE = '44e21c90';                        // the StateName 'base' (equip.BASE)
const GENERIC = 'cbe62f7c';                     // the game's "Outfit" name (outfiteditor.GENERIC)
const MAX_KITS = 60;                            // outfiteditor.MAX_KITS (the engine's own number wins when read)
const CHECK_DELAY = 350;                        // ms after a change before the engine's check (app.js oeAutoCheck)
// the underwear slots (equip.SLOT_NAME): slotid_wardrobe_undergarments_lower and _upper, which a one-piece keeps
const UNDER = new Set(['75eb6957', '3edc3c10']);
const ONE_PIECE = new Set(['top', 'bottom', 'full']);   // the 3D parts a one-piece ('full') takes off, and that take it off
// the engine's codes for one garment that are never written (outfiteditor.HARD_CODES), and the two of them the outfit's
// allowUnwritten lets through as 'unwritten_garment'
const HARD = ['hides_outfit', 'garment_dropped', 'not_shown', 'not_compatible', 'bad_state', 'unverified_garment', 'unowned_garment'];
const ALLOWABLE = new Set(['unverified_garment', 'unowned_garment']);
// the codes of a whole outfit that stop a write (outfiteditor.check raises them for the slot, not for a garment)
const OUTFIT_CODES = new Set(['slot_clash', 'too_many_kits', 'slot_worn', 'slot_unknown', 'unnamed_outfit', 'bad_label', 'unverified_flag', 'not_offered', 'bad_request', 'outfits_layout']);
// StateName words (equip.STATE_WORDS, joaat), for when the engine's list of names isn't read
const STATE_WORD = {'44e21c90': 'base', '026594cd': 'down', 'ebfd59b5': 'raised', '9c783318': 'open', '9ed83011': 'hooddown',
  '1465a09b': 'hatcapbackwards', fa6fcbe5: 'var_001', f4fa40f6: 'var_003', cf0f312f: 'tucked_short_tshirt', '7374b376': 'tucked_long_tshirt',
  '89d84801': 'holster_right_alt', '0ca9532a': 'no_belt', f8a80346: 'tucked_mid_tshirt', a03cdd16: 'hoodup', '30f6ae8b': 'gloves_alt',
  '07b2e66b': 'var_002', e5b8a1a9: 'state_002', cc446f8f: 'var_007', b84fc004: 'up_helmet'};

// L marks the page's English words (translated as they appear in the page; tests/test_wardrobe3d_builder.py checks each
// has all 12 languages)
const L = s => s;
const STATE_LABEL = {base: L('Standard'), down: L('Pulled down'), raised: L('Pulled up'), open: L('Worn open'), hooddown: L('Hood down'), hoodup: L('Hood up'),
  hatcapbackwards: L('Backwards'), tucked_short_tshirt: L('Tucked in'), tucked_long_tshirt: L('Tucked in'), tucked_mid_tshirt: L('Tucked in'),
  holster_right_alt: L('Holster on the right'), no_belt: L('No belt'), gloves_alt: L('Other style'), up_helmet: L('Visor up'), state_002: L('Second style')};
const STYLE_N = L('Style {0}');                 // var_001, var_002...: "Style 1", "Style 2"; also a way nobody has named yet
const NONAME = L('Piece (no name yet)');        // a piece nobody has named (not in the catalogue, the save or the game's lists)
// the status words as the strip shows them: [icon, English label]
const BADGE = {safe: ['check', L('OK')], added: ['plus', L('Will be added to your wardrobe')], experimental: ['sign-caution', L('Experimental')],
  refused: ['lock', L('Can’t be saved')], unknown: ['help', L('Not checked yet')]};
// the icon of a piece without a picture, by its 3D part
const PART_ICON = {top: 'shirt', outer: 'shirt', full: 'hanger', bottom: 'pants', feet: 'shoe', hat: 'hat', mask: 'hat', accessory: 'gem',
  neck: 'gem', watch: 'time', bracelet: 'gem', gloves: 'hanger', hair: 'scissors', beard: 'scissors'};

const fill = (s, args) => String(s).replace(/\{(\d+)\}/g, (m, i) => (args[i] ?? m));
const uniq = a => [...new Set(a)];

export function create(ctx = {}) {
  const store = ctx.store, bus = ctx.bus, host = ctx.host || {};
  const esc = typeof ctx.esc === 'function' ? ctx.esc : s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  // a text for outside the page's DOM (an <option>, which the page's translator skips): the numbers or names put in
  // first, then translated whole (the page's keys hold {0} where the text has a number or a name)
  const tt = (s, ...a) => { const f = fill(s, a); try { const x = typeof host.T === 'function' ? host.T(f) : f; return x == null ? f : String(x); } catch { return f; } };
  const offs = [];
  let moreOpen = false;                           // "Problems and options" opened (1.60.0: folded until opened)
  let diffOpen = false;                           // the comparison's lists opened
  let focusId = null;                             // the chip last focused (the strip's one Tab stop)
  let langWas = null;                             // the page language the strip was drawn in ("Style n" is put in it here)
  let el = null, timer = 0, rules = null, rulesFor = null, rulesRaw = null, loading = null, expWas = null, disposed = false;
  const seq = {lucia: 0, jason: 0};
  const published = {lucia: 0, jason: 0};          // the newest check whose answer is in the strip
  const retries = {};                              // reads of the save's outfits asked again while they load, by file
  const eq = {lucia: new Map(), jason: new Map()};   // /api/equip answers by garment: {known, compatible, slot, state, owned} | null
  const names = {lucia: new Map(), jason: new Map()};
  const asked = {lucia: new Set(), jason: new Set()};

  const who_ = w => (w === 'lucia' || w === 'jason' ? w : store?.get().who || 'lucia');
  const now = who => store.outfit(who_(who));
  const file = () => { try { return typeof host.file === 'function' ? host.file() || '' : ''; } catch { return ''; } };
  const engine = () => !host.demo && typeof host.api === 'function' && !!file();
  const experimental = () => { try { return !!host.experimental?.(); } catch { return false; } };
  // 1.64.0 (noshow-164, GitHub #297): the save's platform. A noshow='xbox' piece is hard-refused only on an Xbox save;
  // on a PS5 or unknown/PS5-default save it is treated as a try-on piece the experimental switch can let through.
  const targetXbox = () => { try { return host.platform?.() === 'xbox'; } catch { return false; } };
  const ext = () => store?.ext ? store.ext('E') : {};
  const lang = () => { try { return typeof host.lang === 'function' ? host.lang() || 'en' : 'en'; } catch { return 'en'; } };

  // ------------------------------------------------------------------ the engine's data (GET /api/outfit-editor)
  function readRules(d) {
    const chars = {};
    for (const c of Array.isArray(d?.characters) ? d.characters : []) {
      if (c?.key !== 'lucia' && c?.key !== 'jason') continue;
      const wslot = new Map(), seen = new Map(), pairs = new Set(), recs = [];
      for (const r of [c.current, ...(c.slots || [])]) {
        if (!r || r.unknown) continue;                                    // an outfit slot Save Garage doesn't know: no evidence
        const kits = Array.isArray(r.kits) ? r.kits : [];
        for (const k of kits) {
          if (!HEX8.test(k?.id || '')) continue;
          if (HEX8.test(k.slot || '')) wslot.set(k.id, k.slot);
          if (HEX8.test(k.state || '') && !seen.has(k.id)) seen.set(k.id, k.state);
        }
        recs.push(kits.map(k => k?.id));
      }
      chars[c.key] = {raw: c, problem: c.problem || (c.current ? '' : 'outfits_layout'), wslot, seen, pairs, recs,
        owned: Array.isArray(c.owned) ? new Set(c.owned) : null, shown: c.shown || {}, untested: new Set(c.untested || []),
        noShow: new Set(Array.isArray(c.noShow) ? c.noShow : []),      // 1.57.0 (GitHub #297): refused as not_shown
        model: c.modelStates || {}, guess: c.guessStates || {}, whole: Array.isArray(c.wholeOutfits) ? c.wholeOutfits : [],
        stateNames: new Map((c.states || []).filter(s => HEX8.test(s?.hash || '')).map(s => [s.hash, s.name || ''])),
        labels: Array.isArray(c.labels) ? c.labels : []};
    }
    return {raw: d, chars, layers: Array.isArray(d?.layers) ? d.layers : [], pieceLayers: Array.isArray(d?.pieceLayers) ? d.pieceLayers : [[], []],
      maxKits: Number.isInteger(d?.maxKits) ? d.maxKits : MAX_KITS, generic: HEX8.test(d?.generic || '') ? d.generic : GENERIC};
  }
  // the slot pairs a character's records and the game's whole outfits wear together (wardrobe slots as far as known)
  function pairsOf(w) {
    const C = rules?.chars[w];
    if (!C) return new Set();
    if (C.pairsDone) return C.pairs;
    for (const ids of [...C.recs, ...C.whole]) {
      const sl = uniq((ids || []).map(id => wslot(id, w)).filter(Boolean)).sort();
      for (let i = 0; i < sl.length; i++) for (let j = i + 1; j < sl.length; j++) C.pairs.add(sl[i] + '|' + sl[j]);
    }
    C.pairsDone = true;
    return C.pairs;
  }
  // the rules of the open save: the page's own copy (app.js OE.data, read once per save and again after a write, which
  // is a new object), so asking again is cheap; null without an engine or while they are being read (the page draws
  // again when they are: host:update)
  function ensure() {
    const f = file();
    if (!engine() || typeof host.outfitEditor !== 'function') { rules = null; rulesRaw = null; rulesFor = f; return Promise.resolve(null); }
    // asked again while a read is on its way (the page drew again when the rules arrived): read once more after it, so
    // the answer that arrived meanwhile is never missed
    if (loading?.file === f) { loading.again = true; return loading.p; }
    const p = Promise.resolve().then(() => host.outfitEditor(false)).then(d => {
      if (disposed || file() !== f) return null;
      // still on its way: ask again shortly (the page also draws again when it comes, but a drawing can come while
      // the editor is busy elsewhere), for a minute at most
      if (!d || d.loading) { if (d?.loading && (retries[f] = (retries[f] || 0) + 1) <= 120) setTimeout(() => { if (!disposed && file() === f) ensure(); }, 500); return rulesFor === f ? rules : null; }
      if (d === rulesRaw && rulesFor === f) { if (rules) seedAll(); return rules; }
      if (rulesFor !== f || rulesRaw) { eq.lucia.clear(); eq.jason.clear(); }      // another save, or this one written again
      rulesRaw = d; rulesFor = f;
      rules = d.failed ? null : readRules(d);
      if (rules) onRules();
      return rules;
    }).catch(() => null).finally(() => {
      if (loading?.p !== p) return;
      const again = loading.again;
      loading = null;
      if (again && !disposed) ensure();
    });
    loading = {file: f, p};
    return p;
  }
  // each character's starting draft: what the save shows them wearing, while their draft is empty and has no history
  // (store.seed refuses otherwise, so this never replaces work). Asked after every read of the rules, as the shell may
  // have started the drafts over (another save) after the rules first arrived.
  function seedAll() {
    if (!store?.seed) return;
    for (const w of ['lucia', 'jason']) {
      const C = char(w);
      if (!C) continue;
      // 1.60.0 (npcdress): an NPC look's face, hair and skin in the outfit worn (lookPieces) aren't clothes to dress with
      const look = new Set(Array.isArray(C.raw.current?.lookPieces) ? C.raw.current.lookPieces : []);
      const cur = (C.raw.current?.kits || []).filter(k => HEX8.test(k?.id || '') && !look.has(k.id));
      if (cur.length) store.seed(w, {who: w, slot: null, label: null, flag: 0, allowUnwritten: false,
        pieces: cur.map(k => ({id: k.id, state: HEX8.test(k.state || '') ? k.state : null, hidden: false, pinned: false}))});
    }
  }
  // after the rules arrive: each character's starting draft (what the save shows them wearing, no undo step), the save's
  // outfit to compare with, the lookups the rules leave open, a check
  function onRules() {
    seedAll();
    for (const w of ['lucia', 'jason']) if (char(w)) fillSaved(w);
    const w = who_();
    lookups(w);
    publish(w, null);
    schedule(w);
    render();
  }

  // ------------------------------------------------------------------ what is known of one garment
  const item = (id, w) => { try { return ctx.data?.item?.(id, w) || null; } catch { return null; } };
  const m3d = (id, w) => { try { return host.models3d?.()?.manifest?.items?.[w]?.[id] || null; } catch { return null; } };
  // its wardrobe slot (hex): the save's (as the engine reads it), else the catalogue's, else the engine's lookup
  const wslot = (id, w) => rules?.chars[w]?.wslot.get(id) || item(id, w)?.slot || eq[w].get(id)?.slot || null;
  const part = (id, w) => item(id, w)?.part || m3d(id, w)?.slot || '';
  const model = (id, w) => item(id, w)?.model || m3d(id, w)?.drawable || id;
  const char = w => (rules?.chars[w] && !rules.chars[w].problem && rulesFor === file() ? rules.chars[w] : null);
  // whether two wardrobe slots are a pair the engine says the game wears together (outfiteditor.LAYERS)
  const layerPair = (a, z) => a !== z && (rules?.layers || []).some(p => Array.isArray(p) && p.includes(a) && p.includes(z));
  // two pieces at one wardrobe slot that the game draws on two layers (the engine's TIGHTS and UNDIES)
  function pieceLayer(g, x) {
    const [t, u] = rules?.pieceLayers || [[], []];
    return !!(t && u && ((t.includes(g) && u.includes(x)) || (t.includes(x) && u.includes(g))));
  }
  // what putting g on does to the worn piece x: 'slot' (same wardrobe slot), 'part' (covers the same part in 3D),
  // 'one' (a one-piece and a top or a bottom) take x off; 'layer' keeps x though it would otherwise come off (a pair
  // the game wears together); null leaves x alone
  function clash(g, x, w) {
    const a = wslot(g, w), z = wslot(x, w), pg = part(g, w), px = part(x, w);
    if (a && z && a === z) return pieceLayer(g, x) ? 'layer' : 'slot';
    let r = null;
    if (pg && px) {
      if (pg === 'accessory' || px === 'accessory') r = pg === px && model(g, w) === model(x, w) ? 'part' : null;
      else if (pg === px) r = 'part';
      else if ((pg === 'full' && ONE_PIECE.has(px)) || (px === 'full' && ONE_PIECE.has(pg))) r = 'one';
    }
    if (!r || !a || !z) return r;
    // a pair the game wears together stays: the engine's LAYERS, and underwear under what is at another slot (LAYERS
    // pairs the lower one with trousers and skirts; the upper one goes under tops the same way, and the check never
    // refuses two slots). Two pieces of one part of the body also stay when a record of the game's holds both slots (a
    // T-shirt under a shirt); a one-piece doesn't, as dresses share their slot with trousers, which tops are worn with.
    const layered = layerPair(a, z) || UNDER.has(a) !== UNDER.has(z);
    return layered || (r === 'part' && pairsOf(w).has([a, z].sort().join('|'))) ? 'layer' : r;
  }
  // the way the game wears it when nothing else is said (app.js w3dDress's order), or null when nothing knows
  function gameState(id, w) {
    const C = char(w), o = now(w);
    if (C) {
      const rec = o.slot ? C.raw.slots?.find(s => s.slot === o.slot)?.kits?.find(k => k.id === id) : null;
      const st = rec?.state || C.seen.get(id) || C.shown[id]?.[0] || C.model[id] || C.guess[id];
      if (HEX8.test(st || '')) return st;
    }
    const e = eq[w].get(id);
    if (HEX8.test(e?.state || '')) return e.state;
    if (C) {                                                            // the one way the other colours of its model are worn
      let ids = [];
      try { ids = ctx.data?.group?.(id, w)?.ids || []; } catch { ids = []; }
      const sib = uniq(ids.filter(x => x !== id).flatMap(x => C.shown[x] || []));
      if (sib.length === 1) return sib[0];
    }
    const s = item(id, w)?.states?.[0];
    return HEX8.test(s || '') ? s : null;
  }
  // a worn piece's StateName as it will be written: the one picked, else the game's, else BASE (which the check flags
  // when it is wrong); null only without the engine's data, when nothing can be written anyway
  const stateOf = (p, w) => (HEX8.test(p.state || '') ? p.state : gameState(p.id, w) || (char(w) ? BASE : null));
  // the ways of wearing a piece the game writes for it (the toggle shows when there is more than one)
  function wearStates(p, w) {
    const C = char(w), def = gameState(p.id, w);
    const list = C ? [...(C.shown[p.id] || []), def, p.state] : [...(item(p.id, w)?.states || []), def, p.state];
    return uniq(list.filter(s => HEX8.test(s || '')));
  }
  function stateWord(h, w) {
    const word = char(w)?.stateNames.get(h) || STATE_WORD[h] || '';
    const n = /^var_0*(\d+)$/.exec(word);
    return STATE_LABEL[word] || (n ? fill(STYLE_N, [n[1]]) : '');
  }
  // a piece's ways of wearing in words: [{h, word, named}]. A way nobody has named yet (a StateName hash with no word)
  // is "Style n", n its place in the list unless another way already shows that number; its code is only a tooltip
  function ways(p, w) {
    const opts = wearStates(p, w), words = opts.map(h => stateWord(h, w)), used = new Set(words.filter(Boolean));
    return opts.map((h, i) => {
      if (words[i]) return {h, word: words[i], named: true};
      let n = i + 1;
      while (used.has(fill(STYLE_N, [n]))) n++;
      const word = fill(STYLE_N, [n]);
      used.add(word);
      return {h, word, named: false, n};
    });
  }
  // a way's words in the page: a named one is translated as it appears; "Style n" with its code as the tooltip is put
  // in the page's language here (the tooltip's code must not be translated, so the element is data-no-i18n)
  function wayHtml(x, w) {
    if (x.named) return esc(x.word);
    return `<span data-no-i18n title="0x${esc(x.h.toUpperCase())}">${esc(tt(STYLE_N, x.n))}</span>`;
  }
  // its name: the page's language when the catalogue has it, else the save's readable name, else its hash
  const named = (id, w) => nameOf(id, w) !== '0x' + id.toUpperCase();
  function nameOf(id, w) {
    const n = names[w].get(id) || item(id, w)?.name;
    if (n) return n;
    const C = rules?.chars[w];
    for (const r of C ? [C.raw.current, ...(C.raw.slots || [])] : []) {
      const k = r?.kits?.find(x => x.id === id);
      if (k && (k.label || k.name)) return k.label || k.name;
    }
    return '0x' + id.toUpperCase();
  }
  // names in the page's language for pieces worn (data.names, once per piece)
  function askNames(w) {
    const ids = now(w).pieces.map(p => p.id).filter(id => !names[w].has(id) && !asked[w].has(id));
    if (!ids.length || typeof ctx.data?.names !== 'function') return;
    ids.forEach(id => asked[w].add(id));
    Promise.resolve().then(() => ctx.data.names(ids, w)).then(r => {
      let any = false;
      for (const [id, n] of Object.entries(r || {})) if (typeof n === 'string' && n) { names[w].set(id, n); any = true; }
      if (any && !disposed) render();
    }).catch(() => {});
  }
  // the engine's lookup of worn pieces the rules leave open (no wardrobe slot or no way of wearing known): /api/equip
  async function lookups(w) {
    if (!engine() || !rules) return;
    const f = file();
    const open = now(w).pieces.map(p => p.id).filter(id => !eq[w].has(id) && (!wslot(id, w) || !gameState(id, w))).slice(0, 24);
    for (const id of open) {
      eq[w].set(id, null);
      let r = null;
      try { r = (await host.api(`/api/equip?file=${encodeURIComponent(f)}&who=${w}&hash=${id}`))?.item || null; } catch { r = null; }
      if (disposed || file() !== f) return;
      eq[w].set(id, r ? {known: !!r.known, compatible: !!r.compatible, slot: HEX8.test(r.slot || '') ? r.slot : null,
        state: HEX8.test(r.state || '') ? r.state : null, owned: !!r.owned} : null);
    }
    if (open.length) { publish(w, ext().checks?.[w] || null); render(); }
  }

  // ------------------------------------------------------------------ status
  // whether the character's own catalogue has it (true), the catalogue or the try-on list says it is someone else's
  // (false), or nothing here knows (null)
  function mine(id, w) {
    const C = char(w), it = item(id, w), e = eq[w].get(id);
    if (it?.fits === 'own' || (C && (id in C.model || id in C.guess || C.untested.has(id)))) return true;
    if (e?.known) return !!e.compatible;
    if (it?.fits === 'kit' || it?.fits === 'npc') return false;
    return null;
  }
  // a piece's status before (or without) the engine's check, from the same evidence (app.js w3eStatus):
  // {s: STATUS, code}
  function estimate(id, w, o = now(w)) {
    const C = char(w), it = item(id, w), kit = it?.fits === 'kit' || it?.fits === 'npc';
    if (!C) return kit ? {s: 'experimental', code: 'try_on'} : {s: 'unknown', code: ''};
    if (C.noShow.has(id) && targetXbox()) return {s: 'refused', code: 'not_shown'};     // Xbox: a player's console never showed it; on PS5 it falls through as a try-on piece
    // seen: the game wrote it for this character (its states in the evidence, or a piece of one of its whole outfits,
    // bundled and story looks included)
    const seen = !!C.shown[id] || C.whole.some(x => x.includes(id)), my = mine(id, w), owned = C.owned ? C.owned.has(id) : true;
    if (!seen && my === false) return o.allowUnwritten ? {s: 'experimental', code: 'unwritten_garment'} : {s: 'refused', code: 'unverified_garment'};
    if (!seen && my == null) return {s: 'unknown', code: ''};
    const ids = new Set([...o.pieces.map(p => p.id), id]);
    const kept = !!(o.slot && C.raw.slots?.find(s => s.slot === o.slot)?.kits?.some(k => k.id === id));
    if (!owned && !my && !kept && !C.whole.some(x => x.includes(id) && x.every(g => ids.has(g)))) {
      return o.allowUnwritten ? {s: 'experimental', code: 'unwritten_garment'} : {s: 'refused', code: 'unowned_garment'};
    }
    if (C.untested.has(id)) {
      const p = o.pieces.find(x => x.id === id), st = p ? stateOf(p, w) : C.guess[id];
      if (o.allowUntested && (st === C.guess[id] || st === BASE)) return {s: 'experimental', code: 'untested_state'};
      return o.acknowledgeUnverified ? {s: 'experimental', code: 'unknown_state'} : {s: 'refused', code: 'unknown_state'};
    }
    if (!owned && my) return {s: 'added', code: ''};
    return kit ? {s: 'experimental', code: 'try_on'} : {s: 'safe', code: ''};
  }
  // a worn piece's status from the engine's codes for it (check_pieces)
  function fromCodes(id, codes, w, o) {
    const hard = HARD.find(c => codes.includes(c));
    if (hard) return {s: 'refused', code: hard};
    if (codes.includes('unknown_state')) return o.acknowledgeUnverified ? {s: 'experimental', code: 'unknown_state'} : {s: 'refused', code: 'unknown_state'};
    if (codes.includes('unwritten_garment')) return {s: 'experimental', code: 'unwritten_garment'};
    if (codes.includes('untested_state')) return {s: 'experimental', code: 'untested_state'};
    const e = estimate(id, w, o);
    return e.s === 'added' || e.code === 'try_on' ? e : {s: 'safe', code: ''};
  }
  // the statuses of the worn pieces, from a check (or the estimate) into the store, and check:result on the bus
  function publish(w, res) {
    if (!store) return;
    const o = now(w), slot = res?.slot, pc = res?.pieces?.[w]?.[slot] || null, detail = {};
    for (const p of o.pieces) detail[p.id] = pc?.[p.id] ? fromCodes(p.id, pc[p.id], w, o) : estimate(p.id, w, o);
    const blocking = [];
    if (res?.refused) {
      const code = String(res.refused);
      if (code === 'slot_clash') {                                       // the pieces that share a wardrobe slot
        const by = {};
        for (const p of o.pieces) { const s = wslot(p.id, w); if (s) (by[s] ||= []).push(p.id); }
        for (const ids of Object.values(by)) if (ids.length > 1 && !(ids.length === 2 && pieceLayer(ids[0], ids[1]))) for (const id of ids) detail[id] = {s: 'refused', code: 'slot_clash'};
      } else if (HARD.includes(code) && HEX8.test(String(res.detail || '').slice(0, 8)) && detail[String(res.detail).slice(0, 8)]) {
        detail[String(res.detail).slice(0, 8)] = {s: 'refused', code};
      }
      blocking.push(code);
    }
    for (const d of Object.values(detail)) if (d.s === 'refused' && d.code) blocking.push(d.code);
    const probs = res?.problems?.[w]?.[slot] || [];
    if (probs.includes('unknown_label') && !o.acknowledgeUnverified) blocking.push('unknown_label');
    if (o.pieces.length > (rules?.maxKits || MAX_KITS)) blocking.push('too_many_kits');
    if (engine() && !o.slot && o.pieces.length) blocking.push('no_slot');
    const x = ext();
    (x.detail ||= {})[w] = detail;
    (x.checks ||= {})[w] = res || null;
    const words = Object.fromEntries(Object.entries(detail).map(([id, d]) => [id, d.s]));
    const st = store.get();
    store.set({status: {...st.status, [w]: words}, ...(res !== undefined && w === st.who ? {check: res} : {})});
    bus?.emit('check:result', {who: w, pieces: words, blocking: uniq(blocking)});
  }
  // a piece's STATUS word: the check's for a worn piece, else what wearing it would be (Browse's tiles)
  function status(id, who) {
    const w = who_(who);
    if (!store || !HEX8.test(id || '')) return 'unknown';
    const s = store.get().status[w]?.[id];
    if (s && now(w).pieces.some(p => p.id === id)) return s;
    return estimate(id, w).s;
  }
  const detailOf = (id, w) => ext().detail?.[w]?.[id] || estimate(id, w);

  // ------------------------------------------------------------------ the engine's check
  // a free outfit slot to check a draft against while none is picked (the check needs one; nothing is written)
  function probeSlot(w) {
    const C = char(w);
    const ok = (C?.raw.slots || []).filter(s => s.listed !== false && !s.unknown && s.slot !== C.raw.current?.slot);
    return (ok.find(s => s.empty) || ok[0])?.slot || null;
  }
  function edit(w, slot) {
    const o = now(w);
    return {[w]: {slots: {[slot]: target(w)}, ...(o.acknowledgeUnverified ? {acknowledgeUnverified: true} : {}), ...(o.allowUntested ? {allowUntested: true} : {})}};
  }
  async function check(who) {
    const w = who_(who);
    if (!store) return null;
    await ensure();
    if (!engine() || !char(w)) { publish(w, null); return null; }
    const o = now(w);
    if (!o.pieces.length) { publish(w, null); return null; }
    const slot = o.slot || probeSlot(w);
    if (!slot) { publish(w, null); return null; }
    const body = {file: file(), edit: edit(w, slot)}, sent = JSON.stringify(body.edit), n = ++seq[w];
    let r;
    try { r = await host.api('/api/outfit-editor/check', body); } catch (e) { r = {refused: e?.code || 'request_failed', detail: e?.detail || null}; }
    if (disposed) return null;
    const res = {...(r && typeof r === 'object' ? r : {}), who: w, slot, probe: !o.slot};
    // changed again meanwhile: that one is checked. 1.60.0 (outfitsize-160): only a change to the edit drops a result;
    // another check of the same edit started meanwhile (the one a change schedules, while Write to save's own check was
    // on its way) answers the same, and dropping it left Write to save refusing from a check the strip never showed
    if (JSON.stringify(edit(w, slot)) !== sent || (n !== seq[w] && published[w] > n)) return res;
    published[w] = n;
    publish(w, res);
    render();
    return res;
  }
  function schedule(w) {
    clearTimeout(timer);
    if (!engine()) return;
    timer = setTimeout(() => { check(w); }, CHECK_DELAY);
  }

  // ------------------------------------------------------------------ the draft
  function fillSaved(w) {
    if (!store) return;
    const C = char(w);
    let saved = null;
    if (C) {
      const o = now(w), sl = o.slot ? C.raw.slots?.find(s => s.slot === o.slot) : null, rec = sl || (o.slot ? null : C.raw.current);
      if (rec) {
        saved = {who: w, slot: sl ? sl.slot : null, label: sl && HEX8.test(sl.label || '') && sl.label !== '00000000' ? sl.label : null,
          flag: sl?.flag || 0, allowUnwritten: false, allowUntested: false, acknowledgeUnverified: false,
          pieces: (rec.kits || []).filter(k => HEX8.test(k?.id || '') && (sl || !(rec.lookPieces || []).includes(k.id)))   // not an NPC look's pieces (npcdress)
            .map(k => ({id: k.id, state: HEX8.test(k.state || '') ? k.state : null, hidden: false, pinned: false}))};
      }
    }
    const st = store.get();
    if (JSON.stringify(st.saved[w]) !== JSON.stringify(saved)) store.set({saved: {...st.saved, [w]: saved}});
  }
  const normPiece = p => ({id: p.id, state: HEX8.test(p.state || '') ? p.state : null, hidden: !!p.hidden, pinned: !!p.pinned});
  // a one-line note of a step for the toast and the screen reader (English; the page translates it as it shows it)
  function said(w, on, off, kept) {
    const nm = ids => ids.map(id => nameOf(id, w)).join(', ');
    return [on.length ? fill('Now wearing {0}.', [nm(on)]) : '', off.length ? fill(on.length ? 'Took off {0} to make room.' : 'You took off {0}.', [nm(off)]) : '',
      kept.length ? fill('Kept {0}, as the game wears them together.', [nm(kept)]) : ''].filter(Boolean).join(' ');
  }
  function tell(text, toast) {
    if (!text) return;
    bus?.emit('announce', {text});
    if (toast) bus?.emit('toast', {text, kind: 'info', undo: true});
  }
  // one action -> one undo step (false when nothing changed, the action is unknown or isn't allowed)
  function apply(a = {}) {
    if (!store || !a || !ACTIONS.includes(a.type)) return false;
    const w = who_(a.who), o = now(w), ps = o.pieces;
    const has = id => ps.some(p => p.id === id);
    const one = (id, f) => ps.map(p => (p.id === id ? {...p, ...f(p)} : p));
    let next = null, label = '', note = '', toast = false;
    switch (a.type) {
      case 'wear': {
        if (!HEX8.test(a.id || '')) return false;
        // forceunlock-165: a.force (from the NPC clothes "Add any item" / try-on flow) lets a piece the game hasn't
        // given this character be written as 'unwritten_garment' without first turning on the Experimental switch. The
        // engine's validity gates (bad_state, not_compatible, not_shown on Xbox, hides_outfit, garment_dropped) still
        // refuse an impossible write; only the UX gate is gone.
        // forcelocalscope-166: two scopes on that default force. (1) A body/skin, body-hair, legs-that-are-skin or full
        // outfit piece (a.skin) carries its own body skin and resets the character's face and torso, so it is NOT forced
        // by default like ordinary clothing: it still needs the outfit's Experimental switch (o.allowUnwritten) on first.
        // (2) The switch is turned on only when the forced piece actually needs it (an unverified / unowned / NPC piece),
        // not for every NPC-clothes tile (a plain catalogue piece reached through NPC clothes no longer flips the whole
        // outfit's switch). The engine's allowUnwritten is per outfit slot, so it stays the outfit's one flag.
        const st = HEX8.test(a.state || '') ? a.state : null;
        // the forced piece needs the slot's allowUnwritten only when it is NOT a plain game-given / addable catalogue
        // piece: a try-on or NPC piece, an unverified or unowned piece, or one nothing here knows (estimate's codes,
        // mirroring app.js oeAddHash's `!!tr || !!np || (!known.name && !st)`). A safe or addable piece reached through
        // NPC clothes keeps the switch as it was, so it no longer flips the whole outfit's allowUnwritten.
        const est = a.force ? estimate(a.id, w, o) : null;
        const needsAllow = !!est && (est.s === 'unknown'
          || ['try_on', 'unverified_garment', 'unowned_garment', 'unwritten_garment'].includes(est.code));
        // a body/skin, body-hair, legs-that-are-skin or full-outfit piece that would be FORCED (needsAllow) is soft-
        // blocked until the outfit's Experimental switch is on: it carries its own body skin and resets the face/torso.
        // An owned or addable full-body piece (a dress the game gave this character) is not forced, so it is not blocked.
        if (needsAllow && a.skin && !o.allowUnwritten) {
          bus?.emit('toast', {text: 'A body, skin or full-outfit piece can reset the character’s face and body. Turn on “Allow pieces the game hasn’t given” (Experimental) for this outfit first.', kind: 'error'});
          return false;
        }
        const force = needsAllow ? {allowUnwritten: true} : {};
        if (has(a.id)) {                                                  // worn already: only a new way of wearing it
          if (!st || ps.find(p => p.id === a.id).state === st) { if (needsAllow && !o.allowUnwritten) { next = {...o, ...force}; label = 'Changed an option'; break; } return false; }
          next = {...o, ...force, pieces: one(a.id, () => ({state: st}))}; label = 'Changed how it’s worn';
          break;
        }
        const off = [], kept = [];
        for (const p of ps) { const r = clash(a.id, p.id, w); if (r === 'layer') kept.push(p.id); else if (r) off.push(p.id); }
        if (ps.length - off.length + 1 > (rules?.maxKits || MAX_KITS)) { bus?.emit('toast', {text: 'That’s too many pieces for one outfit.', kind: 'error'}); return false; }
        next = {...o, ...force, pieces: [...ps.filter(p => !off.includes(p.id)), {id: a.id, state: st, hidden: false, pinned: false}]};
        label = 'Put on'; note = said(w, [a.id], off, kept); toast = off.length > 0;
        break;
      }
      case 'remove':
        if (!has(a.id)) return false;
        next = {...o, pieces: ps.filter(p => p.id !== a.id)}; label = 'Took off'; note = said(w, [], [a.id], []);
        break;
      case 'state':
        if (!has(a.id) || (a.state != null && !HEX8.test(a.state))) return false;
        next = {...o, pieces: one(a.id, () => ({state: a.state || null}))}; label = 'Changed how it’s worn';
        break;
      case 'hide':
        if (!has(a.id)) return false;
        next = {...o, pieces: one(a.id, () => ({hidden: !!a.hidden}))}; label = a.hidden ? 'Hid' : 'Showed';
        break;
      case 'pin':
        if (!has(a.id)) return false;
        next = {...o, pieces: one(a.id, () => ({pinned: !!a.pinned}))}; label = a.pinned ? 'Pinned' : 'Unpinned';
        break;
      case 'clear': {
        const left = ps.filter(p => a.keepPinned && p.pinned);
        next = {...o, pieces: left}; label = 'Cleared';
        if (left.length < ps.length) { note = 'Outfit cleared.'; toast = true; }
        break;
      }
      case 'load': {
        const x = a.outfit;
        if (!x || !Array.isArray(x.pieces)) return false;
        const seen = new Set(), pieces = [];
        for (const p of x.pieces) if (p && HEX8.test(p.id || '') && !seen.has(p.id)) { seen.add(p.id); pieces.push(normPiece(p)); }
        const flag = Number.isInteger(x.flag) && x.flag >= 0 && x.flag <= 999 ? x.flag : 0;
        // the outfit's own switch comes with the look; the character's two options stay as they are
        next = {...o, slot: HEX8.test(x.slot || '') ? x.slot : o.slot, label: HEX8.test(x.label || '') ? x.label : null, flag,
          allowUnwritten: !!x.allowUnwritten, pieces};
        label = 'Loaded a look'; note = 'Loaded a look.';
        break;
      }
      case 'slot':
        if (a.slot != null && !HEX8.test(a.slot)) return false;
        next = {...o, slot: a.slot || null}; label = 'Picked an outfit slot';
        break;
      case 'label':
        if (a.label != null && !HEX8.test(a.label)) return false;
        next = {...o, label: a.label || null}; label = 'Named the outfit';
        break;
      case 'allow': next = {...o, allowUnwritten: !!a.on}; label = 'Changed an option'; break;
      case 'untested': next = {...o, allowUntested: !!a.on}; label = 'Changed an option'; break;
      case 'acknowledge': next = {...o, acknowledgeUnverified: !!a.on}; label = 'Changed an option'; break;
      default: return false;
    }
    const ok = store.commit(next, {who: w, label});
    if (ok) tell(note, toast);
    return ok;
  }
  const undo = who => store?.undo(who) || false;
  const redo = who => store?.redo(who) || false;
  // the draft against the save's outfit (the outfit slot it goes into, else what the character wears now):
  // {added: [id], removed: [id], changed: [{id, from, to}]}, ways of wearing compared as they will be written
  function diff(who) {
    const w = who_(who), o = now(w), s = store.get().saved[w]?.pieces || [];
    const was = new Map(s.map(p => [p.id, p])), is = new Map(o.pieces.map(p => [p.id, p]));
    return {added: [...is.keys()].filter(id => !was.has(id)), removed: [...was.keys()].filter(id => !is.has(id)),
      changed: [...is.values()].filter(p => was.has(p.id)).map(p => ({id: p.id, from: was.get(p.id).state, to: stateOf(p, w)}))
        .filter(x => x.from && x.to && x.from !== x.to)};
  }
  // the engine's target for the draft (outfiteditor.py _target): {kits: [[id, state]], label, flag, allowUnwritten?}.
  // A piece whose way of wearing nothing knows (no engine data) is left out: it can't be written anyway.
  function target(who) {
    const w = who_(who), o = now(w);
    const kits = o.pieces.map(p => [p.id, stateOf(p, w)]).filter(k => k[1]);
    return {kits, label: HEX8.test(o.label || '') ? o.label : rules ? rules.generic : '00000000', flag: kits.length ? o.flag || 0 : 0,
      ...(o.allowUnwritten && kits.length ? {allowUnwritten: true} : {})};
  }
  // what stops Write to save, from a check of the draft (res: its answer; else the last one): [{code, ids, need}], the
  // engine's refusal first, then each refused piece's code with the pieces that have it, then the outfit's name. need:
  // the switch that lets them through (needs(): 'allow', 'untested', 'ack'), '' when none can
  function blockers(who, res) {
    const w = who_(who), o = now(w), det = ext().detail?.[w] || {}, out = [];
    if (res === undefined) res = ext().checks?.[w] || null;
    const add = (code, id, need) => {
      let x = out.find(b => b.code === code);
      if (!x) out.push(x = {code, ids: [], need: need || ''});
      if (id && !x.ids.includes(id)) x.ids.push(id);
    };
    const has = id => o.pieces.some(p => p.id === id);
    if (res?.refused && res.refused !== 'request_failed') {
      const code = String(res.refused), g = String(res.detail || '').slice(0, 8);
      add(code, HEX8.test(g) && has(g) ? g : null, ALLOWABLE.has(code) ? 'allow' : '');
    }
    for (const p of o.pieces) {
      const d = det[p.id];
      if (d?.s === 'refused' && d.code) add(d.code, p.id, needs(p.id, w, d));
    }
    if ((res?.problems?.[w]?.[res?.slot || o.slot] || []).includes('unknown_label') && !o.acknowledgeUnverified) add('unknown_label', null, 'ack');
    return out;
  }
  // Write to save: the draft into its outfit slot as an edit of this save (host.stageSlot, the Outfit editor's draft);
  // the page's Save edits writes it with the engine's checks. Answers {ok, code}.
  async function stage(who) {
    const w = who_(who), o = now(w);
    const done = r => { bus?.emit('write:done', {who: w, ...r}); return r; };
    if (!store || typeof host.stageSlot !== 'function' || !engine()) return done({ok: false, code: 'no_engine'});
    if (!o.slot) return done({ok: false, code: 'no_slot'});
    if (!o.pieces.length) return done({ok: false, code: 'empty_outfit'});
    await ensure();
    if (char(w)?.raw.current?.slot === o.slot) return done({ok: false, code: 'slot_worn'});
    const res = await check(w);
    // 1.60.0 (outfitsize-160): what stops it comes from this check, with the pieces and the switch that lets them
    // through, so the refusal can name them; "Problems and options" opens on them
    const bad = blockers(w, res)[0];
    if (bad) {
      if (el && !moreOpen) { moreOpen = true; render(); }
      return done({ok: false, code: bad.code, ids: bad.ids, names: bad.ids.filter(id => named(id, w)).map(id => nameOf(id, w)), need: bad.need});
    }
    const opts = {allowUntested: !!o.allowUntested, acknowledgeUnverified: !!o.acknowledgeUnverified};
    try { host.stageSlot(w, o.slot, target(w), opts); } catch (e) { return done({ok: false, code: e?.code || 'stage_failed'}); }
    // the character's two options live in the page's draft too (app.js oeDraft): a page that doesn't take them yet says so
    let d = null;
    try { d = host.editorDraft?.(w) || null; } catch { d = null; }
    if (d && (opts.allowUntested && !d.allowUntested || opts.acknowledgeUnverified && !d.acknowledgeUnverified)) return done({ok: false, code: 'options_not_staged'});
    return done({ok: true, code: ''});
  }

  // ------------------------------------------------------------------ the Wearing strip
  const ic = (name, cls = 'icon') => `<svg class="${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  function pic(id, w) {
    let t = null;
    try { t = ctx.data?.thumb?.(id, w) || null; } catch { t = null; }
    if (!t) {
      const m = host.models3d?.(), base = m?.assets?.base;
      if (base && m?.manifest?.thumbs?.[w]?.has?.(id)) { try { t = {url: new URL(`thumbs/${w}/${id}.webp`, base).href}; } catch { t = null; } }
    }
    if (t?.url) return `<img class="wdx-chip-pic" src="${esc(t.url)}" alt="" loading="lazy" decoding="async" crossorigin="anonymous">`;
    // a sprite sheet's cell, scaled to the chip's picture whatever its size (percentages of the sheet, as Browse does)
    if (t?.sheet && t.sw > 0 && t.sh > 0 && t.w > 0 && t.h > 0) {
      const px = t.sw > t.w ? (t.x / (t.sw - t.w)) * 100 : 0, py = t.sh > t.h ? (t.y / (t.sh - t.h)) * 100 : 0;
      return `<span class="wdx-chip-pic" aria-hidden="true" style="background-image:url(&quot;${esc(t.sheet)}&quot;);background-size:${(t.sw / t.w) * 100}% ${(t.sh / t.h) * 100}%;background-position:${px}% ${py}%"></span>`;
    }
    return `<span class="wdx-chip-pic wdx-is-icon" aria-hidden="true">${ic(PART_ICON[part(id, w)] || 'hanger')}</span>`;
  }
  const badge = (s, words = false) => { const [i, t] = BADGE[s] || BADGE.unknown; return `<span class="wdx-badge wdx-is-${s}">${ic(i)}<span class="${s === 'safe' && !words ? 'vh' : 'wdx-badge-t'}">${t}</span></span>`; };
  function seg(p, w) {
    const list = ways(p, w);
    if (list.length < 2) return '';
    const cur = stateOf(p, w), words = list.map(x => x.word);
    const b = x => {
      const twin = x.named && words.indexOf(x.word) !== words.lastIndexOf(x.word);
      const text = `${wayHtml(x, w)}${twin ? ` <span class="wdx-seg-raw" data-no-i18n>${esc(char(w)?.stateNames.get(x.h) || STATE_WORD[x.h] || x.h)}</span>` : ''}`;
      return `<button type="button" class="wdx-seg-b" data-wdx-b="state" data-wdx-id="${p.id}" data-wdx-state="${x.h}" aria-pressed="${x.h === cur}">${text}</button>`;
    };
    return `<div class="wdx-seg-row"><span class="wdx-seg-l" id="wdx-seg-l">How it’s worn</span><div class="wdx-seg" role="group" aria-labelledby="wdx-seg-l">${list.map(b).join('')}</div></div>`;
  }
  // a way of wearing picked that the 3D export has no model of (it has one per piece: the usual way)
  const shownUsual = (p, w) => HEX8.test(p.state || '') && p.state !== gameState(p.id, w) && !(item(p.id, w)?.m3d?.states || []).includes(p.state);
  // a piece's name for its chip and the details: a piece nobody has named yet (not in the catalogue, the save or the
  // game's lists) says so in words; its code is only in the details (1.60.0: no raw codes on the chips)
  function nameHtml(id, w, cls, title = true) {
    const n = nameOf(id, w);
    if (named(id, w)) return `<span class="${cls}" data-no-i18n${title ? ` title="${esc(n)}"` : ''}>${esc(n)}</span>`;
    return `<span class="${cls} wdx-noname">${NONAME}</span>`;
  }
  // the heart (1.58.0): this colour of the piece kept as a favourite of the character (looks.js keeps it; ui/favpieces.js)
  const canFav = () => typeof ctx.looks?.isFavourite === 'function';
  const isFav = (id, w) => { try { return !!ctx.looks.isFavourite('item', id, w); } catch { return false; } };
  function favBtn(id, w, k) {
    if (!canFav()) return '';
    const on = isFav(id, w), words = on ? 'Remove from favourites' : 'Add to favourites';
    return k === 'fav' ? `<button type="button" class="wdx-ib wdx-fav${on ? ' wdx-is-on' : ''}" data-wdx-b="fav" data-wdx-id="${id}" aria-pressed="${on}" title="${words}">${ic('heart')}<span class="vh">Favourite</span></button>`
      : `<button type="button" class="btn small quiet wdx-fav${on ? ' wdx-is-on' : ''}" data-wdx-b="fav-sel" data-wdx-id="${id}" aria-pressed="${on}">${ic('heart')}<span>Favourite</span></button>`;
  }
  function toggleFav(id) {
    const w = store.get().who, on = !isFav(id, w);
    bus?.emit('item:fav', {id, on, who: w, from: NAME});        // looks.js keeps it (its handler runs now)
    bus?.emit('announce', {text: on ? 'Added to favourites.' : 'Removed from favourites.'});
    render();
  }
  // a small mark on a chip (pinned, hidden, the usual way in 3D): an icon with its words for screen readers and a tooltip
  const flag = (icon, words) => `<span class="wdx-chip-flag" title="${words}">${ic(icon)}<span class="vh">${words}</span></span>`;
  // one chip (1.60.0: one low row, about 56 px): picture, name on one line, status and way of wearing under it, marks;
  // the piece's buttons are in the details under the strip. Only one chip is in the Tab order (tab); the cross is for a
  // pointer (the keyboard has Delete on the chip and "Take it off" in the details)
  function chip(p, w, sel, tab) {
    const d = detailOf(p.id, w), nm = esc(nameOf(p.id, w)), list = ways(p, w), cur = stateOf(p, w);
    const way = list.length > 1 ? list.find(x => x.h === cur) : null;
    const flags = (p.pinned ? flag('pin', 'Kept when you randomise or clear') : '') + (p.hidden ? flag('eyeoff', 'Hidden in the 3D view') : '')
      + (shownUsual(p, w) ? flag('info', 'Usual way in 3D') : '');
    return `<li class="wdx-chip wdx-is-${d.s}${sel ? ' wdx-is-sel' : ''}${p.hidden ? ' wdx-is-hidden' : ''}" data-wdx-piece="${p.id}">
      <button type="button" class="wdx-chip-main" data-wdx-b="select" data-wdx-id="${p.id}" aria-pressed="${sel}" aria-keyshortcuts="Delete" tabindex="${tab ? 0 : -1}">${pic(p.id, w)}<span class="wdx-chip-txt">${nameHtml(p.id, w, 'wdx-chip-name')}<span class="wdx-chip-sub">${badge(d.s)}${way ? `<span class="wdx-chip-way">${wayHtml(way, w)}</span>` : ''}${flags}</span></span></button>
      <button type="button" class="wdx-chip-x" data-wdx-b="off" data-wdx-id="${p.id}" tabindex="-1" title="Take it off">${ic('x')}<span class="vh">Take it off</span> ${named(p.id, w) ? `<span class="vh" data-no-i18n>${nm}</span>` : `<span class="vh">${NONAME}</span>`}</button></li>`;
  }
  // the selected piece's details under the strip: its whole name, kind, colour (and its code when it has no name), how
  // it's worn, its buttons (favourite, hide in the 3D view, keep through Randomise and Clear, take off) and what needs doing
  function insp(id, w) {
    const p = now(w).pieces.find(x => x.id === id);
    if (!p) return '';
    const d = detailOf(id, w), x = why(id, w, d), it = item(id, w);
    const cat = (ctx.exports?.data?.CATEGORIES || []).find(c => c[0] === it?.cat)?.[1] || '', col = it?.colour?.name || '';
    const code = named(id, w) ? '' : `<span class="wdx-chip-code" data-no-i18n>0x${esc(id.toUpperCase())}</span>`;
    const meta = cat || col || code ? `<span class="wdx-prob-meta">${cat ? `<span>${esc(cat)}</span>` : ''}${col ? `<span data-no-i18n>${esc(col)}</span>` : ''}${code}</span>` : '';
    const tog = (k, on, icon, words) => `<button type="button" class="btn small quiet wdx-insp-b" data-wdx-b="${k}" data-wdx-id="${id}" aria-pressed="${on}">${ic(icon)}<span>${words}</span></button>`;
    const acts = favBtn(id, w, 'fav-sel') + tog('hide', !!p.hidden, p.hidden ? 'eyeoff' : 'eye', 'Hide in the 3D view')
      + tog('pin', !!p.pinned, 'pin', 'Keep it when you randomise or clear') + (d.s === 'refused' ? '' : btn('off', id, 'minus', 'Take it off'));
    // one wrapping row on a wide screen (name, how it's worn, buttons), so the strip grows by about one line
    return `<section class="wdx-insp wdx-is-${d.s}" aria-label="Selected piece">
      <div class="wdx-insp-h">${nameHtml(id, w, 'wdx-prob-n', false)} ${badge(d.s, true)}${meta}</div>
      ${seg(p, w)}<div class="wdx-insp-acts">${acts}</div>
      <button type="button" class="wdx-ib wdx-insp-x" data-wdx-b="unselect" data-wdx-id="${id}" aria-label="Close" title="Close">${ic('x')}</button>
      ${x.text ? `<p class="wdx-prob-t">${x.text}</p>` : ''}${x.three ? `<p class="wdx-note">${x.three}</p>` : ''}${x.fix ? `<div class="wdx-prob-fix">${x.fix}</div>` : ''}</section>`;
  }
  const btn = (act, id, icon, text, extra = '') => `<button type="button" class="btn small" data-wdx-b="${act}"${id ? ` data-wdx-id="${id}"` : ''}${extra}>${ic(icon)}<span>${text}</span></button>`;
  // the pieces of the smallest whole game outfit a piece comes with that the draft doesn't hold (outfiteditor UNOWNED)
  function rest(id, w) {
    const C = char(w), have = new Set(now(w).pieces.map(p => p.id));
    const ws = (C?.whole || []).filter(x => x.includes(id)).sort((a, b) => a.length - b.length);
    return ws.length ? ws[0].filter(g => !have.has(g)) : null;
  }
  // which experimental switch lets a refused piece through: 'allow' (the outfit's), 'untested' or 'ack' (the
  // character's), or '' (none can)
  function needs(id, w, d) {
    if (d.s !== 'refused') return '';
    if (ALLOWABLE.has(d.code)) return 'allow';
    if (d.code === 'unknown_state') {
      const C = char(w), p = now(w).pieces.find(x => x.id === id), st = p ? stateOf(p, w) : null;
      return C?.untested.has(id) && (st === C.guess[id] || st === BASE) ? 'untested' : 'ack';
    }
    return '';
  }
  // what is wrong with a piece (or what is special about it), in words, with the buttons that fix it
  function why(id, w, d) {
    const jason = w === 'jason', exp = experimental(), p = now(w).pieces.find(x => x.id === id);
    const usual = p && char(w)?.shown[id]?.[0];
    const off = btn('off', id, 'minus', 'Take it off');
    const gate = '<p class="wdx-note">Take it off. Or, at your own risk, turn on Experimental options at the top of Wardrobe and gear and allow it there.</p>';
    let text = '', fix = '';
    switch (d.s === 'refused' || d.s === 'experimental' ? d.code : d.s) {
      case 'not_compatible': text = 'Made for the other character’s body, so it can’t be saved in this outfit.'; break;
      case 'hides_outfit': text = 'A PS5 showed this piece hiding a whole outfit, so it can’t be saved.'; break;
      case 'garment_dropped': text = 'A PS5 dropped this piece from the wardrobe after a load, so it can’t be saved.'; break;
      case 'not_shown': text = 'Doesn’t show on Xbox (player test): the game never showed this piece on the character, so it can’t be saved.'; break;
      case 'bad_state': text = 'This way of wearing it is a value the game never writes.'; break;
      case 'slot_clash': text = 'It sits at the same place on the body as another piece, which hides the outfit in the game. Keep one of them.'; break;
      case 'unverified_garment': text = jason ? 'The game hasn’t given this piece to Jason in any save Save Garage knows.' : 'The game hasn’t given this piece to Lucia in any save Save Garage knows.'; break;
      case 'unowned_garment': text = jason ? 'Jason doesn’t own this piece and it can’t be added to the wardrobe: it only comes with one of the game’s own outfits.'
        : 'Lucia doesn’t own this piece and it can’t be added to the wardrobe: it only comes with one of the game’s own outfits.'; break;
      case 'unknown_state': text = needs(id, w, {s: 'refused', code: 'unknown_state'}) === 'untested'
        ? 'Save Garage doesn’t know yet how the game wears this piece in an outfit, so saving is refused.' : 'This way of wearing it isn’t one the game has used for this piece.'; break;
      case 'unwritten_garment': text = 'You allowed a piece the game hasn’t given this character. The game may hide the outfit or drop the piece.'; break;
      case 'untested_state': text = 'You allowed pieces with an untested way of wearing. The game may hide the outfit or show this piece differently.'; break;
      case 'try_on': text = 'A try-on piece made for someone else. It isn’t tested on a console: the game may swap it back or drop it.'; break;
      case 'added': text = jason ? 'Jason doesn’t own this piece yet. Saving adds it to his wardrobe too, so the outfit can use it. This is experimental and not tested on a PS5 yet.'
        : 'Lucia doesn’t own this piece yet. Saving adds it to her wardrobe too, so the outfit can use it. This is experimental and not tested on a PS5 yet.'; break;
      case 'unknown': text = engine() ? 'Save Garage checks the outfit a moment after each change.' : 'Checked when you open this look in the app with a save.'; break;
      default: text = '';
    }
    if (d.s === 'experimental' && d.code === 'unknown_state') text = 'You allowed untested ways of wearing. The game may show this piece differently.';
    if (d.s === 'refused') {
      const n = needs(id, w, d);
      if (n === 'allow') {
        const r = d.code === 'unowned_garment' ? rest(id, w) : null;
        fix = off + (r?.length ? btn('rest', id, 'plus', 'Add the rest of its outfit') : '') + btn('sw-allow', '', 'check-circle', 'Allow it for this outfit', ' data-wdx-on="1"');
      } else if (n === 'untested') {
        fix = exp ? off + btn('sw-untested', '', 'check-circle', 'Allow pieces with an untested way of wearing', ' data-wdx-on="1"') : gate + off;
      } else if (n === 'ack') {
        const back = usual && usual !== stateOf(p, w) ? btn('state', id, 'restore', 'Wear it the usual way', ` data-wdx-state="${usual}"`) : '';
        fix = back + (exp ? btn('sw-ack', '', 'check-circle', 'Save this way of wearing anyway', ' data-wdx-on="1"') + off : off) + (exp || back ? '' : gate);
      } else {
        const back = d.code === 'bad_state' && usual ? btn('state', id, 'restore', 'Wear it the usual way', ` data-wdx-state="${usual}"`) : '';
        fix = (d.code === 'slot_clash' ? '' : '<p class="wdx-note">No option can let this piece through.</p>') + back + off;
      }
    }
    return {text, fix, three: p && shownUsual(p, w) ? 'The 3D view shows the usual way of wearing it.' : ''};
  }
  // a piece's row under the strip: what needs attention, and for the selected piece always (its whole name, kind and
  // colour, which the chip cuts short)
  function noteRow(id, w, sel) {
    const d = detailOf(id, w), x = why(id, w, d);
    if (!sel && !x.text && !x.fix && !x.three) return '';
    const it = item(id, w), cat = sel ? (ctx.exports?.data?.CATEGORIES || []).find(c => c[0] === it?.cat)?.[1] || '' : '', col = sel ? it?.colour?.name || '' : '';
    const meta = cat || col ? `<p class="wdx-prob-meta">${cat ? `<span>${esc(cat)}</span>` : ''}${col ? `<span data-no-i18n>${esc(col)}</span>` : ''}</p>` : '';
    return `<li class="wdx-prob wdx-is-${d.s}${sel ? ' wdx-is-sel' : ''}"><p class="wdx-prob-h">${nameHtml(id, w, 'wdx-prob-n', false)} ${badge(d.s)}${sel ? favBtn(id, w, 'fav-sel') : ''}</p>${meta}
      ${x.text ? `<p class="wdx-prob-t">${x.text}</p>` : ''}${x.three ? `<p class="wdx-note">${x.three}</p>` : ''}${x.fix ? `<div class="wdx-prob-fix">${x.fix}</div>` : ''}</li>`;
  }
  // the three experimental switches, each with the pieces it lets through, shown when Experimental is on, one of them
  // is, or a piece needs one (GitHub #263: the right one, where it is needed)
  function switches(w) {
    const o = now(w), jason = w === 'jason', exp = experimental();
    const by = {allow: [], untested: [], ack: []};
    for (const p of o.pieces) {
      const d = detailOf(p.id, w);
      const k = d.s === 'refused' ? needs(p.id, w, d) : d.code === 'unwritten_garment' ? 'allow' : d.code === 'untested_state' ? 'untested' : d.s === 'experimental' && d.code === 'unknown_state' ? 'ack' : '';
      if (k) by[k].push(p.id);
    }
    // the outfit's name when the game hasn't used it here (the check's unknown_label): the third switch saves it
    const badName = !o.acknowledgeUnverified && (ext().checks?.[w]?.problems?.[w]?.[ext().checks?.[w]?.slot] || []).includes('unknown_label');
    const wantAny = by.allow.length || by.untested.length || by.ack.length || badName;
    if (!engine() || !char(w) || !(exp || o.allowUnwritten || o.allowUntested || o.acknowledgeUnverified || wantAny)) return '';
    const tags = ids => ids.map(id => named(id, w) ? `<span class="wdx-tag" data-no-i18n>${esc(nameOf(id, w))}</span>` : `<span class="wdx-tag">${NONAME}</span>`).join(' ');
    const list = (k, wrong) => by[k].length || (k === 'ack' && badName)
      ? `<p class="wdx-sw-for"><span>Needed for:</span> ${tags(by[k])}${k === 'ack' && badName ? ' <span class="wdx-tag">The outfit’s name</span>' : ''}</p>`
      : wrong ? '' : '<p class="wdx-sw-for">Nothing in this outfit needs this.</p>';
    const allowName = jason ? 'Allow pieces the game hasn’t given Jason (this outfit only)' : 'Allow pieces the game hasn’t given Lucia (this outfit only)';
    const refusedIds = k => o.pieces.filter(p => { const d = detailOf(p.id, w); return d.s === 'refused' && needs(p.id, w, d) === k; }).map(p => p.id);
    const refusedBy = k => refusedIds(k).length > 0;
    // a switch that is on and covers nothing while another one is needed: which one, and for which pieces (GitHub #263;
    // 1.60.0, outfitsize-160: without "Nothing in this outfit needs this" above it, which read as if nothing were needed)
    const sw = (k, on, label, help, enabled, wrong, need) => `<div class="wdx-sw${on ? ' wdx-is-on' : ''}"><label class="toggle"><input type="checkbox" role="switch" data-wdx-b="sw-${k}" ${on ? 'checked' : ''} ${enabled ? '' : 'disabled'}><span class="wdx-track" aria-hidden="true"></span> <span>${label}</span></label>
      <p class="wdx-note">${help}</p>${list(k, wrong)}${wrong ? `<p class="wdx-sw-wrong">${ic('sign-caution')}<span>${wrong}</span> ${tags(refusedIds(need))}</p>` : ''}</div>`;
    const untestedOff = !exp && !o.allowUntested, ackOff = !exp && !o.acknowledgeUnverified;
    return `<section class="wdx-exp" aria-labelledby="wdx-exp-h"><h4 id="wdx-exp-h">${ic('sign-caution')}<span>Experimental options for this outfit</span></h4>
      ${sw('allow', o.allowUnwritten, allowName, jason ? 'For pieces the game hasn’t given Jason, such as other characters’ clothes. This outfit only.' : 'For pieces the game hasn’t given Lucia, such as other characters’ clothes. This outfit only.',
        o.pieces.length > 0, o.allowUnwritten && !by.allow.length && refusedBy('untested') ? 'The pieces that can’t be saved need “Allow pieces with an untested way of wearing” instead.' : '', 'untested')}
      ${sw('untested', o.allowUntested, 'Allow pieces with an untested way of wearing', jason ? 'For Jason’s own pieces marked Not tested yet: no outfit the game wrote shows how he wears them.' : 'For Lucia’s own pieces marked Not tested yet: no outfit the game wrote shows how she wears them.',
        !untestedOff, o.allowUntested && !by.untested.length && refusedBy('allow') ? (jason ? 'The pieces that can’t be saved need “Allow pieces the game hasn’t given Jason (this outfit only)” instead.' : 'The pieces that can’t be saved need “Allow pieces the game hasn’t given Lucia (this outfit only)” instead.') : '', 'allow')}
      ${sw('ack', o.acknowledgeUnverified, 'Also save untested ways of wearing a piece and untested names', 'For a way of wearing or a name the game hasn’t used here.', !ackOff, '')}
      ${untestedOff || ackOff ? '<p class="wdx-note">Turn on Experimental options at the top of Wardrobe and gear first.</p>' : ''}</section>`;
  }
  // the comparison with the save: a short line in the strip's head (1.60.0), its lists in a panel it opens
  function diffHtml(w) {
    const st = store.get(), s = st.saved[w];
    if (!s) return {head: '', panel: ''};
    const d = diff(w), o = now(w);
    const C = char(w), i = o.slot ? (C?.raw.slots || []).findIndex(x => x.slot === o.slot) : -1;
    const head = i >= 0 ? fill('Compared with Outfit {0}:', [i + 1]) : w === 'jason' ? 'Compared with what Jason wears now:' : 'Compared with what Lucia wears now:';
    if (!d.added.length && !d.removed.length && !d.changed.length) return {head: `<p class="wdx-diff"><span class="vh">${head}</span> <span>Same as the save.</span></p>`, panel: ''};
    const nm = ids => ids.map(id => `<li>${nameHtml(id, w, '', false)}</li>`).join('');
    const part_ = (n, key, ids) => (n ? `<div><h5>${fill(key, [n])}</h5><ul>${nm(ids)}</ul></div>` : '');
    const sum = [d.added.length ? fill('{0} added', [d.added.length]) : '', d.removed.length ? fill('{0} taken off', [d.removed.length]) : '',
      d.changed.length ? fill('{0} worn differently', [d.changed.length]) : ''].filter(Boolean).map(x => `<span>${x}</span>`).join(' · ');
    return {head: `<button type="button" class="wdx-diff wdx-wear-tog" data-wdx-b="diff" aria-expanded="${diffOpen}" aria-controls="wdx-diff-p"><span class="vh">${head}</span> ${sum}${ic('chevron-down', 'icon wdx-tog-i')}</button>`,
      panel: `<div class="wdx-diff-l" id="wdx-diff-p" ${diffOpen ? '' : 'hidden'}><p class="wdx-diff-h">${head}</p>${part_(d.added.length, '{0} added', d.added)}${part_(d.removed.length, '{0} taken off', d.removed)}${part_(d.changed.length, '{0} worn differently', d.changed.map(x => x.id))}</div>`};
  }
  function slotPick(w) {
    const C = char(w);
    if (!C) return '';
    const o = now(w), cur = C.raw.current?.slot;
    const opts = (C.raw.slots || []).map((s, i) => [s, i]).filter(([s]) => s.listed !== false && !s.unknown && s.slot !== cur)
      .map(([s, i]) => `<option value="${s.slot}" data-no-i18n ${s.slot === o.slot ? 'selected' : ''}>${esc(tt('Outfit {0}', i + 1) + (s.labelName && String(s.labelName).trim().toLowerCase() !== 'outfit' ? ': ' + s.labelName : '') + (s.empty ? ' ' + tt('(empty)') : ''))}</option>`);
    return `<label class="wdx-slot"><span>Write into</span><select data-wdx-b="slot"><option value="" data-no-i18n>${esc(tt('Pick an outfit slot'))}</option>${opts.join('')}</select></label>`;
  }
  // the chip in the Tab order: the one last focused, else the selected one, else the first
  function rovingId(o, sel) {
    return [focusId, sel].find(id => id && o.pieces.some(p => p.id === id)) || o.pieces[0]?.id || null;
  }
  function html() {
    const st = store.get(), w = st.who, o = now(w), sel = st.selected, tab = rovingId(o, sel);
    const chips = o.pieces.length ? o.pieces.map(p => chip(p, w, p.id === sel, p.id === tab)).join('') : '<li class="wdx-chips-empty">Nothing on yet. Pick clothes in Browse, or start from a look.</li>';
    // the selected piece's details under the strip, then (folded, 1.60.0) every other piece that needs attention
    // (refused, then experimental) and the outfit's switches
    const rank = {refused: 0, experimental: 1, added: 2, unknown: 3, safe: 4};
    const det = sel && o.pieces.some(p => p.id === sel) ? insp(sel, w) : '';
    const notes = o.pieces.filter(p => p.id !== sel && ['refused', 'experimental'].includes(detailOf(p.id, w).s))
      .sort((a, b) => rank[detailOf(a.id, w).s] - rank[detailOf(b.id, w).s]).map(p => noteRow(p.id, w, false)).join('');
    const sw = switches(w), refused = o.pieces.filter(p => detailOf(p.id, w).s === 'refused').length;
    const exp = o.pieces.filter(p => detailOf(p.id, w).s === 'experimental').length;
    const count = (n, s) => (n ? `<span class="wdx-badge wdx-is-${s}">${ic(BADGE[s][0])}<span>${n}</span><span class="vh">${BADGE[s][1]}</span></span>` : '');
    const moreB = notes || sw ? `<button type="button" class="wdx-wear-tog" data-wdx-b="more" aria-expanded="${!!moreOpen}" aria-controls="wdx-more-p"><span>Problems and options</span> ${count(refused, 'refused')} ${count(exp, 'experimental')}${ic('chevron-down', 'icon wdx-tog-i')}</button>` : '';
    const more = notes || sw ? `<div class="wdx-more" id="wdx-more-p" ${moreOpen ? '' : 'hidden'}>${notes ? `<ul class="wdx-probs">${notes}</ul>` : ''}${sw}</div>` : '';
    const df = diffHtml(w);
    return `<div class="wdx-wear-head"><h3 class="wdx-wear-h">Wearing</h3><span class="wdx-wear-n">${o.pieces.length === 1 ? '1 piece' : `${o.pieces.length} pieces`}</span>
        ${df.head}${moreB}<span class="wdx-wear-end">${slotPick(w)}<button type="button" class="btn small quiet" data-wdx-b="clear" ${o.pieces.length ? '' : 'disabled'}>${ic('trash')}<span>Clear all</span></button></span></div>
      <ul class="wdx-chips" data-wdx-chips>${chips}</ul>
      ${det}${df.panel}${more}`;
  }
  function render() {
    if (!el || disposed || !store) return;
    const box = el.querySelector('[data-wdx-wear]');
    if (!box) return;
    const a = typeof document !== 'undefined' ? document.activeElement : null;
    const keep = a && box.contains(a) ? {b: a.dataset?.wdxB, id: a.dataset?.wdxId || '', s: a.dataset?.wdxState || ''} : null;
    langWas = lang();
    // the chips' pictures are kept across drawings (a new <img> can flash empty for a frame while it decodes)
    const all = sel => (typeof box.querySelectorAll === 'function' ? [...box.querySelectorAll(sel)] : []);
    const pics = new Map(all('[data-wdx-piece]').map(li => [li.dataset.wdxPiece, li.querySelector('.wdx-chip-pic')]));
    box.innerHTML = html();
    for (const li of all('[data-wdx-piece]')) {
      const o = pics.get(li.dataset.wdxPiece), n = li.querySelector('.wdx-chip-pic');
      if (o && n && typeof n.replaceWith === 'function' && o.outerHTML === n.outerHTML) n.replaceWith(o);
    }
    if (keep?.b) {
      const q = `[data-wdx-b="${keep.b}"]${keep.id ? `[data-wdx-id="${keep.id}"]` : ''}${keep.s ? `[data-wdx-state="${keep.s}"]` : ''}`;
      (box.querySelector(q) || (keep.id ? box.querySelector(`[data-wdx-b="select"][data-wdx-id="${keep.id}"]`) : null) || (keep.b === 'off' ? box.querySelector('[data-wdx-b="select"]') : null))?.focus({preventScroll: true});
    }
  }
  function select(id) {
    const cur = store.get().selected, next = id && id !== cur ? id : null;
    store.set({selected: next});
    bus?.emit('item:select', {id: next});
  }
  function onClick(e) {
    const b = e.target.closest?.('[data-wdx-b]');
    if (!b || !el?.contains(b) || b.tagName === 'SELECT' || b.tagName === 'INPUT') return;
    const k = b.dataset.wdxB, id = b.dataset.wdxId, o = now();
    if (k === 'more') { moreOpen = !moreOpen; render(); return; }
    if (k === 'diff') { diffOpen = !diffOpen; render(); return; }
    if (k === 'unselect') { focusId = id || focusId; select(null); return; }
    if (k === 'select') { focusId = id; select(id); }
    else if (k === 'fav' || k === 'fav-sel') toggleFav(id);
    else if (k === 'off') apply({type: 'remove', id});
    else if (k === 'hide') apply({type: 'hide', id, hidden: !o.pieces.find(p => p.id === id)?.hidden});
    else if (k === 'pin') apply({type: 'pin', id, pinned: !o.pieces.find(p => p.id === id)?.pinned});
    else if (k === 'state') apply({type: 'state', id, state: b.dataset.wdxState});
    else if (k === 'clear') apply({type: 'clear', keepPinned: o.pieces.some(p => p.pinned)});
    else if (k === 'rest') {
      const ids = rest(id, store.get().who) || [];
      if (ids.length) apply({type: 'load', outfit: {...o, pieces: [...o.pieces, ...ids.map(g => ({id: g, state: null, hidden: false, pinned: false}))]}});
    } else if (k === 'sw-allow') apply({type: 'allow', on: true});
    else if (k === 'sw-untested') apply({type: 'untested', on: true});
    else if (k === 'sw-ack') apply({type: 'acknowledge', on: true});
  }
  function onChange(e) {
    const b = e.target.closest?.('[data-wdx-b]');
    if (!b || !el?.contains(b)) return;
    const k = b.dataset.wdxB;
    if (k === 'slot') apply({type: 'slot', slot: b.value || null});
    else if (k === 'sw-allow') apply({type: 'allow', on: b.checked});
    else if (k === 'sw-untested') apply({type: 'untested', on: b.checked});
    else if (k === 'sw-ack') apply({type: 'acknowledge', on: b.checked});
  }
  // the chips' keys: arrows go to the next or previous piece (mirrored right to left), Delete takes it off
  function onKey(e) {
    if (e.key === 'Escape' && store.get().selected && el?.contains(e.target) && !e.target.closest?.('select')) {
      e.preventDefault();                                   // Esc closes the details, focus back on its chip
      const id = store.get().selected;
      focusId = id;
      select(null);
      el.querySelector(`[data-wdx-b="select"][data-wdx-id="${id}"]`)?.focus({preventScroll: true});
      return;
    }
    const b = e.target.closest?.('[data-wdx-b="select"]');
    if (!b || !el?.contains(b) || e.ctrlKey || e.metaKey || e.altKey) return;
    const all = [...el.querySelectorAll('[data-wdx-b="select"]')], i = all.indexOf(b);
    const rtl = typeof getComputedStyle === 'function' && getComputedStyle(b).direction === 'rtl';
    let to = -1;
    if (e.key === 'ArrowRight') to = rtl ? i - 1 : i + 1;
    else if (e.key === 'ArrowLeft') to = rtl ? i + 1 : i - 1;
    else if (e.key === 'Home') to = 0;
    else if (e.key === 'End') to = all.length - 1;
    else if (e.key === 'Delete' || e.key === 'Backspace') {
      e.preventDefault();
      const nextId = all[i + 1]?.dataset.wdxId || all[i - 1]?.dataset.wdxId;
      focusId = nextId || null;
      apply({type: 'remove', id: b.dataset.wdxId});
      el.querySelector(`[data-wdx-b="select"][data-wdx-id="${nextId}"]`)?.focus({preventScroll: true});
      return;
    }
    if (to < 0 || to >= all.length) return;
    e.preventDefault();
    rove(all[to]);
  }
  // the strip's one Tab stop moves with the focus (roving tabindex)
  function rove(b) {
    if (!b || !el) return;
    for (const x of el.querySelectorAll('[data-wdx-b="select"][tabindex="0"]')) if (x !== b) x.tabIndex = -1;
    b.tabIndex = 0;
    focusId = b.dataset.wdxId || null;
    b.focus({preventScroll: true});
    b.scrollIntoView?.({block: 'nearest', inline: 'nearest'});
  }
  function onFocus(e) {
    const b = e.target.closest?.('[data-wdx-b="select"]');
    if (b && el?.contains(b) && b.tabIndex !== 0) rove(b);
  }

  // the Wearing strip into its region (the shell's 'wearing' element; null in Node: rules and checks only)
  function mount(region) {
    el = region || null;
    if (el) {
      ctx.css?.('builder.css');
      el.insertAdjacentHTML('beforeend', '<div class="wdx-wear" data-wdx-wear></div>');
      el.addEventListener('click', onClick);
      el.addEventListener('change', onChange);
      el.addEventListener('keydown', onKey);
      el.addEventListener('focusin', onFocus);
      offs.push(() => { el?.removeEventListener('click', onClick); el?.removeEventListener('change', onChange); el?.removeEventListener('keydown', onKey); el?.removeEventListener('focusin', onFocus); });
    }
    if (bus) {
      // a tile already worn takes it off (Browse's one click either way, 1.60.0: item:try with off)
      offs.push(bus.on('item:try', d => apply(d?.off ? {type: 'remove', id: d?.id, who: d?.who} : {type: 'wear', id: d?.id, who: d?.who, state: d?.state, force: d?.force, skin: d?.skin})));
      offs.push(bus.on('look:wear', d => apply({type: 'load', outfit: d?.look?.outfit, who: d?.look?.who})));
      offs.push(bus.on('write:request', d => { stage(d?.who); }));
      offs.push(bus.on('viewer:pick', d => { if (HEX8.test(d?.id || '') && now().pieces.some(p => p.id === d.id)) { store.set({selected: d.id}); bus.emit('item:select', {id: d.id}); } }));
      offs.push(bus.on('outfit:change', d => {
        const w = who_(d?.who);
        if (store.get().selected && !now(w).pieces.some(p => p.id === store.get().selected)) store.set({selected: null});
        fillSaved(w); askNames(w); publish(w, null); lookups(w); schedule(w); render();
      }));
      offs.push(bus.on('item:fav', d => { if (d?.from !== NAME) Promise.resolve().then(render); }));   // a heart elsewhere (after looks.js kept it)
      offs.push(bus.on('char:change', d => { const w = who_(d?.who); fillSaved(w); askNames(w); publish(w, ext().checks?.[w] || null); lookups(w); schedule(w); render(); }));
      offs.push(bus.on('host:update', () => {
        const exp = experimental();
        ensure().then(() => { if (exp !== expWas) { expWas = exp; render(); } });
        if (!engine() || lang() !== langWas) render();
      }));
    }
    if (store?.subscribe) offs.push(store.subscribe(() => render(), ['selected', 'who']));
    expWas = experimental();
    askNames(who_());
    render();
    ensure();
  }
  function dispose() {
    disposed = true;
    clearTimeout(timer);
    for (const f of offs.splice(0)) { try { f(); } catch { /* gone already */ } }
    el?.querySelector?.('[data-wdx-wear]')?.remove?.();
    el = null;
  }
  return {mount, apply, undo, redo, diff, target, status, check, stage, blockers, dispose};
}
