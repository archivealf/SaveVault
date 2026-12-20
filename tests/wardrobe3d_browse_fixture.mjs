// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// A stand-in for lane C's data.js built on tests/fixtures/wardrobe3d_browse.json (every garment Lucia and Jason can
// browse, from the live assets manifest and the engine's catalogue: dev_scratch/wdx_d_fixture.py in the outer repo).
// It answers the data API of ui/wardrobe/CONTRACT.md with real names, categories, colourways, colour families, HD flags
// and thumbnails, and queries with browse.js's localQuery (the same rules as the contract's data.query, search through
// ui/garmentsearch.js). Used by tests/test_wardrobe3d_browse.py (Node) and the browse screenshot harness (Chromium).
// fromFixture(doc, {base, multiply}): multiply > 1 copies every model with new ids (the 6,000+ tile stress run).
export const CATS = [['tops', 'Tops'], ['bottoms', 'Bottoms'], ['full', 'Full outfits'], ['shoes', 'Shoes'], ['hats', 'Hats & masks'],
  ['glasses', 'Glasses'], ['jewellery', 'Jewellery'], ['under', 'Underwear & swim'], ['hair', 'Hair'], ['other', 'Other']];

const hex8 = n => (n >>> 0).toString(16).padStart(8, '0');

export function fromFixture(doc, {base = 'https://savegarage.dev/assets3d/', multiply = 1} = {}) {
  const items = {lucia: new Map(), jason: new Map()};
  for (const who of ['lucia', 'jason']) {
    let salt = 0;
    for (let k = 0; k < Math.max(1, multiply); k++) {
      const order = c => CATS.findIndex(x => x[0] === c);
      const models = [...doc.items[who]].sort((a, b) => order(a[2]) - order(b[2]));   // catalogue order: tops first
      for (const [model, name, cat, sub, part, fits, variants] of models) {
        const ids = variants.map(v => (k ? hex8(parseInt(v[0], 16) ^ (0x9e3779b1 * (k + 1)) ^ salt++) : v[0]));
        variants.forEach((v, j) => {
          const [, colourName, rgb, family, hd, m3d, thumb, owned, isNew, ownName] = v, id = ids[j];
          const src = `wardrobe/${who}/${v[0]}_${model}.glb`;
          items[who].set(id, {id, who, name: ownName || name, cat, sub, slot: null, part, model: k ? `${model}~${k}` : model,
            colours: ids, colour: {name: colourName || '', rgb: rgb || null, family: family || null}, fits, owned: !!owned, states: [],
            m3d: m3d ? {web: {url: base + src, size: 0, meshopt: true}, hd: hd ? {url: base + 'hd/' + src, size: 0, meshopt: true} : null, tint: null, layer: '', hides: [], hair: part === 'hair'} : null,
            thumb: thumb === 2 ? {url: `${base}thumbs/hair/${who}/${v[0]}.webp`} : thumb === 1 ? {url: `${base}thumbs/${who}/${v[0]}.webp`} : null,
            isNew: !!isNew});
        });
      }
    }
  }
  return items;
}

// a data instance (CONTRACT.md "data.js") over those items; localQuery and search come from the caller (browse.js, SGSearch)
export function createData(items, {localQuery, search, subs = {}, T = s => s, families = []} = {}) {
  const loaded = {lucia: false, jason: false};
  const list = who => [...items[who].values()];
  const fam = Object.fromEntries(families.map(f => [f[0], f[1]]));
  // what a search looks in: the name and colour (game text), the category, kind and colour family in English and the
  // page's language (lane C adds the garment names in the page's language from /api/garment-names)
  const texts = it => {
    const c = CATS.find(x => x[0] === it.cat)?.[1], k = subs[it.cat]?.[it.sub], f = fam[it.colour?.family];
    return [it.name, it.colour?.name, c, c && T(c), k, k && T(k), f, f && T(f), it.id];
  };
  return {
    async load(who) { loaded[who] = true; return {who, count: items[who].size, source: 'split'}; },
    ready: who => loaded[who],
    query(p = {}) {
      return localQuery(list(p.who || 'lucia'), p, {search: search(), texts});
    },
    item: (id, who = 'lucia') => items[who].get(id) || null,
    group(id, who = 'lucia') { const it = items[who].get(id); return it ? {model: it.model, ids: [...it.colours]} : null; },
    categories(who = 'lucia') {
      const n = {}, s = {};
      for (const it of items[who].values()) {
        if (it.colours[0] !== it.id) continue;          // one per model
        n[it.cat] = (n[it.cat] || 0) + 1;
        (s[it.cat] ||= {})[it.sub] = (s[it.cat][it.sub] || 0) + 1;
      }
      return CATS.map(([id, label]) => ({id, label, count: n[id] || 0,
        subs: Object.entries(s[id] || {}).map(([k, c]) => ({id: k, label: subs[id]?.[k] || k, count: c})).sort((a, b) => b.count - a.count)}));
    },
    thumb: (id, who = 'lucia') => items[who].get(id)?.thumb || null,
    storyLooks: async () => [],
    saveOutfits: async () => [],
    names: async () => ({}),
    dispose() {},
  };
}
