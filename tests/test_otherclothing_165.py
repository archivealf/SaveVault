"""NPC clothes (1.65.0, npcclothesui; renamed from "Other Clothing Items" in 1.66.0 npcclothesname): the Browse section that lists EVERY garment in the 3D manifest (not
just the per-character wardrobe split), with slot filters, a Lucia / Jason / Both character filter, text search, and
an "Add any item" arbitrary-hash control. Checks, in Node with no DOM: the catalogue is built from the full manifest
(a mocked tiny manifest, NPC-only and body pieces included), the slot -> friendly-filter map covers every slot value,
and the add-any-hash path accepts an arbitrary HEX8. Plus the source toggle in browse.js, the apply through the
builder's item:try flow, and the new words in all 15 languages. Nothing here reads or writes a save."""
import json
import re
import shutil
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
WD = ROOT / 'ui' / 'wardrobe'
OTHER_JS = (WD / 'browse-other.js').read_text('utf-8')
BROWSE_JS = (WD / 'browse.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')

# the manifest slots the spec enumerates, and the friendly filter each must fall under
SLOT_TO_FILTER = {
    'top': 'tops', 'bottom': 'bottoms', 'feet': 'shoes', 'outer': 'outerwear', 'hat': 'hats', 'full': 'full',
    'neck': 'neck', 'gloves': 'gloves', 'mask': 'masks', 'watch': 'watches', 'bracelet': 'bracelets',
    'accessory': 'accessories', 'hair': 'hair', 'beard': 'beards',
    'head': 'other', 'lashes': 'other', 'eyes': 'other', 'teeth': 'other', 'brows': 'other',
    'body_upper': 'other', 'body_lower': 'other', 'body_hair': 'other', 'something_new': 'other'}

NEW_STRINGS = [
    'NPC clothes',
    'These are NPC-only and other non-shop garments, so a piece can be experimental and may not show in the game yet. A forced NPC piece only applies when you turn on Try NPC-only clothes in Wear it now.',
    'Your wardrobe', 'What to browse', 'Add any item',
    'Type or paste an item code (8 hex)', 'Both characters',
    'Outerwear', 'Neck', 'Gloves', 'Masks', 'Watches', 'Bracelets', 'Beards',
    'Every clothing item in the game, other characters’ pieces included. Try one on, or paste any item code below. Some have no 3D model yet, and writing one needs Experimental options turned on.',
    'The game has no wearable state for this on your character.',
    'Made for another character. A PS5 may drop it from a saved outfit.',
    'Your Xbox save never shows this one.']


def node(body):
    pre = "const M = await import(%s);\n" % json.dumps((WD / 'browse-other.js').as_uri())
    r = nodescript.run([NODE, '--input-type=module', '-e', pre + body], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Catalogue(unittest.TestCase):
    def test_built_from_the_full_manifest(self):
        """catalogFrom lists every garment the manifest holds for the character, NPC-only and body pieces included,
        each with its raw slot and whether a 3D file is there; a garment with no src.web is still listed (placeholder)."""
        out = node('''
const man = {items: {lucia: {
  "0a0a0a0a": {slot: "top", src: {web: {url: "a.glb"}}, n: "tanktopcropped_fr1_004"},
  "0b0b0b0b": {slot: "accessory", src: {web: {url: "b.glb"}}},
  "0c0c0c0c": {slot: "body_upper", src: {web: {url: "c.glb"}}, body: true},
  "0d0d0d0d": {slot: "feet"},
  "nothex": {slot: "top", src: {web: {url: "z.glb"}}}
}, jason: {"0e0e0e0e": {slot: "hat", src: {web: {url: "e.glb"}}}}}};
const l = M.catalogFrom(man, "lucia"), j = M.catalogFrom(man, "jason");
const byId = Object.fromEntries(l.map(e => [e.id, e]));
console.log(JSON.stringify({
  n: l.length, jn: j.length,
  ids: l.map(e => e.id).sort(),
  topName: byId["0a0a0a0a"].name, topFilter: byId["0a0a0a0a"].filter,
  accFilter: byId["0b0b0b0b"].filter, bodyFilter: byId["0c0c0c0c"].filter,
  npcOnlyHasModel: byId["0d0d0d0d"].hasModel, npcOnlyName: byId["0d0d0d0d"].name,
  topHasModel: byId["0a0a0a0a"].hasModel}));''')
        self.assertEqual(out['n'], 4, 'the bad id is dropped, the other four (body piece included) are listed')
        self.assertEqual(out['jn'], 1)
        self.assertEqual(out['ids'], ['0a0a0a0a', '0b0b0b0b', '0c0c0c0c', '0d0d0d0d'])
        self.assertEqual(out['topName'], 'tanktopcropped_fr1_004')
        self.assertEqual(out['topFilter'], 'tops')
        self.assertEqual(out['accFilter'], 'accessories')
        self.assertEqual(out['bodyFilter'], 'other', 'body and face pieces fall under Other')
        self.assertTrue(out['topHasModel'])
        self.assertFalse(out['npcOnlyHasModel'], 'a garment with no 3D file is listed but marked no-model')
        self.assertEqual(out['npcOnlyName'], '0d0d0d0d', 'an unnamed garment falls back to its hash')

    def test_empty_manifest_is_safe(self):
        out = node('console.log(JSON.stringify({a: M.catalogFrom(null, "lucia"), b: M.catalogFrom({}, "jason")}));')
        self.assertEqual(out['a'], [])
        self.assertEqual(out['b'], [])

    def test_slot_to_filter_covers_every_slot(self):
        out = node('''
const slots = %s;
const keys = M.SLOT_FILTERS.map(f => f[0]);
const map = Object.fromEntries(slots.map(s => [s, M.filterOf(s)]));
console.log(JSON.stringify({map, keys, outsideKeys: Object.values(map).filter(v => !keys.includes(v))}));''' % json.dumps(list(SLOT_TO_FILTER)))
        self.assertEqual(out['outsideKeys'], [], 'every slot maps to a known filter chip')
        for slot, want in SLOT_TO_FILTER.items():
            self.assertEqual(out['map'][slot], want, slot)

    def test_add_any_hash_accepts_arbitrary_hex8(self):
        out = node('''
const ok = ["deadbeef", "0badf00d", "00000000", "ffffffff"].map(h => M.HEX8.test(h));
const bad = ["xyz", "123", "deadbeeff", "DEADBEEF", "0xdeadbee"].map(h => M.HEX8.test(h));
console.log(JSON.stringify({ok, bad}));''')
        self.assertEqual(out['ok'], [True, True, True, True], 'any 8 lower-hex item code is accepted')
        self.assertEqual(out['bad'], [False, False, False, False, False], 'non-HEX8 is rejected (upper/0x are normalised before this)')

    def test_create_runs_with_no_dom(self):
        # create() and mount(null) must not touch the DOM (the contract's rule for every module), as the other
        # wardrobe tests check of their modules
        out = node('''
const inst = M.create({host: {}, t: s => s, esc: s => s});
inst.mount(null); inst.refresh(); inst.deactivate(); inst.dispose();
console.log(JSON.stringify({api: ["mount","activate","deactivate","refresh","focusSearch","dispose"].every(k => typeof inst[k] === "function")}));''')
        self.assertTrue(out['api'])


class Wiring(unittest.TestCase):
    def test_sources_the_full_manifest_not_the_split(self):
        self.assertIn('catalogFrom', OTHER_JS)
        self.assertIn('manifest.items[who]', OTHER_JS.replace('?.', '.').replace('.[', '['))
        self.assertIn('host.loadModels3d', OTHER_JS)

    def test_tries_on_through_the_builder_flow(self):
        self.assertIn("emit('item:try'", OTHER_JS)
        self.assertRegex(OTHER_JS, r"emit\('item:try',\s*\{id,\s*who:")
        # 3D preview reuses the shared viewer (item:preview), not a parallel renderer
        self.assertIn("emit('item:preview'", OTHER_JS)

    def test_add_any_item_control(self):
        self.assertIn('Add any item', OTHER_JS)
        self.assertIn('data-wdx-oc-add', OTHER_JS)
        self.assertIn('Type or paste an item code (8 hex)', OTHER_JS)

    def test_honest_limits_mapped(self):
        for honest_code in ('bad_state', 'not_compatible', 'not_shown'):
            self.assertIn(honest_code, OTHER_JS)
        self.assertIn('The game has no wearable state for this on your character.', OTHER_JS)

    def test_placeholder_when_no_model(self):
        # a garment whose manifest file is missing shows a placeholder, never a broken viewer tile
        self.assertIn('wdx-is-ph', OTHER_JS)
        self.assertIn('hasModel', OTHER_JS)

    def test_browse_toggle(self):
        self.assertIn('data-wdx-src="other"', BROWSE_JS)
        self.assertIn('NPC clothes', BROWSE_JS)
        self.assertIn('Your wardrobe', BROWSE_JS)
        self.assertIn("import('./browse-other.js'", BROWSE_JS)

    def test_licence_and_no_dashes(self):
        self.assertTrue(OTHER_JS.startswith('// Save Garage - Copyright (C) 2026 NotHGM'))
        for ch in ('—', '–'):
            self.assertNotIn(ch, OTHER_JS)
            self.assertNotIn(ch, BROWSE_JS)


class Words(unittest.TestCase):
    def test_new_strings_in_every_language(self):
        for s in NEW_STRINGS:
            for codename, d in LANGS.items():
                with self.subTest(lang=codename, s=s):
                    self.assertIn(s, d)
                    for ch in ('—', '–'):
                        self.assertNotIn(ch, d[s])


if __name__ == '__main__':
    unittest.main()
