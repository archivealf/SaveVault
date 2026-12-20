// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The NPC a character is dressed as, in 3D (lane A, private to viewer.js; 1.61.0, wdx3d-161). With an NPC look picked
// or in the save (host.npcLook: NPC swap's Character looks), the stage shows that look's own body, head and hair from
// the assets' NPC models instead of the player's: <assets>/npc/index.json (format save-garage-npc3d/1, made by the
// web3d export's npc161 step from the game files, as the characters' bases are). Per character and per look id:
//   base {file, bytes, triangles, joints, parts, mesh_layers, hd?}   head, eyes, eye caps, teeth, body skin (all joints)
//   hair {file, bytes, pieces}                                       strand hair, brows, lashes, beard (web density)
//   skin ['upper', 'lower']                                          whole body skins the base carries
// A look the assets don't have yet (or no index at all) keeps the player's own model, as before.
// No DOM, no three.js here: Node imports it (tests/test_wardrobe3d_npc3d.py).
export const NAME = 'viewer-npc';
export const LANE = 'A';
export const FORMAT = 'save-garage-npc3d/1';
export const INDEX = 'npc/index.json';
const FILE = /^(?!.*\.\.)npc\/[A-Za-z0-9_./-]{1,200}\.glb$/;
const ID = /^[a-z0-9_]{1,64}$/;
const HEX8 = /^[0-9a-f]{8}$/, HEX16 = /^[0-9a-f]{16}$/;
// the outfit's own body pieces a whole body skin of the NPC's stands for (the 3D slot words of the manifest)
export const SKIN_SLOTS = Object.freeze({upper: 'body upper', lower: 'body lower'});

// a file of the index as the page's Src ({url, size, meshopt}), only inside the assets address
function src(base, x) {
  if (!x || typeof x.file !== 'string' || !FILE.test(x.file)) return null;
  try {
    const url = new URL(x.file, base).href, n = Number(x.bytes);
    return url.startsWith(base) ? {url, size: Number.isFinite(n) && n > 0 ? n : 0, meshopt: true} : null;
  } catch { return null; }
}

// the index read and checked: {lucia: {id: Npc}, jason: {...}}, Npc = {base: {web, hd}, hair: {web} | null, layers,
// skin: [role]}; null when it isn't one
export function readIndex(doc, base) {
  if (!doc || typeof doc !== 'object' || doc.format !== FORMAT || typeof base !== 'string' || !base) return null;
  const out = {lucia: {}, jason: {}};
  for (const who of ['lucia', 'jason']) {
    const list = doc.looks?.[who];
    if (!list || typeof list !== 'object') continue;
    for (const [id, x] of Object.entries(list)) {
      if (!ID.test(id) || !x || typeof x !== 'object') continue;
      const web = src(base, x.base);
      if (!web) continue;
      const hd = src(base, x.base.hd);
      const layers = {};
      for (const [g, l] of Object.entries(x.base.mesh_layers || {}).slice(0, 64)) if (HEX16.test(g) && HEX8.test(l)) layers[g] = l;
      const hair = src(base, x.hair);
      out[who][id] = {id, base: {web, hd: hd || null}, hair: hair ? {web: hair, hd: null} : null, layers,
        skin: (Array.isArray(x.skin) ? x.skin : []).filter(r => r in SKIN_SLOTS)};
    }
  }
  return out;
}

// the look id the character is dressed as (host.npcLook's answer), or '' for the own look, a mix or none
export function lookId(npc) {
  return npc && !npc.own && !npc.mixed && typeof npc.id === 'string' && ID.test(npc.id) ? npc.id : '';
}

// the character entry the stage draws: the player's (app.js m3dManifest chars[who]) with the NPC's base and hair in
// place, its own mesh layers; the player's body shape poses stay (the same skeleton's bones). null: no NPC model
export function charFor(player, npc) {
  if (!player || !npc?.base?.web) return null;
  return {...player, base: {web: npc.base.web, hd: npc.base.hd || null}, hair: npc.hair || null, layers: npc.layers || {}, npc: npc.id,
    skin: npc.skin || []};
}

// whether an outfit piece is left out under the NPC's own body skin (the player's skin piece of that part of the body)
export function underSkin(C, g) {
  if (!C?.skin?.length || !g?.body) return false;
  return C.skin.some(r => SKIN_SLOTS[r] === g.slot);
}
