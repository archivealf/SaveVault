"""Adding guns is experimental, and added guns go to the car's trunk (1.53.0). PS5 tests of 6 Dec 2026: no added gun was in
the weapon wheel (rounds 1 and 2), which holds only carried weapons; in round 4 the added Duke 1922 and Girardi Super400
were in the car's trunk and the Duke was taken and holstered, and the added grenade and sticky bomb were in the wheel.
Every way the page adds a gun row the character doesn't have (the offered list, More guns, Copy guns, the guns of
Everything, weapons in Wardrobe and gear) waits for an Experimental switch, whose line says where they go; ammo, and
finishes and parts for guns a character owns, don't. Guns are written stored, as the game writes a bought one; thrown
weapons carried. The switch helper runs here under Node with a stand-in localStorage."""
import json
import pathlib
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401  (puts engine/ on the path)
import guns
from test_guns_copy_recipes import make_save
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / 'ui' / 'app.js'
LINE = 'Added guns go to your car’s trunk, like guns you buy: open the trunk to take one. Grenades, sticky bombs, Molotovs and Flash Grenades go straight to the weapon wheel. Finishes, ammo and parts for guns you already own work as before.'
TEXTS = [LINE, 'Everything: every finish and part', 'Add guns a character doesn’t have (they go to the car’s trunk):',
         'Adds guns a character doesn’t have yet, each with the kit and default parts the game gives a gun you buy. Tested on '
         'a PS5: a Duke {0} added this way was in the car’s trunk, and Jason took it and carried it. Only guns whose parts '
         'Save Garage has seen the game write are offered, and nothing a character already has is changed. Each gun takes a '
         'few inventory slots, up to {1} in all.']


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


NODE = r"""
const store = {};
globalThis.localStorage = {getItem: k => k in store ? store[k] : null, setItem: (k, v) => { store[k] = String(v); }};
const S = {gunsExp: null, drafts: {}};
const draftOf = f => S.drafts[f] ||= {guns: {}};
%s
%s
const out = {};
out.off = gunsExpOn('a');
S.drafts.b = {guns: {experimental: {jason: ['62315124']}}};
out.withPicks = gunsExpOn('b');
S.drafts.c = {guns: {variants: {lucia: 'all'}, mods: {lucia: 'all'}, discover: true}};
out.armoryOnly = gunsExpOn('c');
gunsExpSet(true); S.gunsExp = null;                  // the page loads again
out.kept = gunsExpOn('a');
console.log(JSON.stringify(out));
"""


class Engine(unittest.TestCase):
    def test_read_says_where_they_go(self):
        G = guns.read(make_save())
        self.assertIs(G['addWorking'], True)
        self.assertEqual(G['addedTo'], 'trunk')

    def test_written_stored_thrown_carried(self):
        # a gun lands stored (Locations 0, no attach point), where the game keeps a bought one: the car's trunk; a long
        # gun written carried was put back in storage by the game (round 4), so nothing is written carried but the
        # thrown weapons, which the game writes carried and which showed in the wheel
        b = make_save()
        c = {x['key']: x for x in guns.read(b)['characters']}
        picks = {who: [g['id'] for g in c[who]['offered']] for who in ('lucia', 'jason')}
        out, _ = guns.apply(b, picks)
        _, invs = guns._inventories(guns.fl.Save(out).text(guns.SEC))
        seen = 0
        for who, _, nth in guns.CHARACTERS:
            inv = invs[nth]
            v = guns._view(inv, who)
            col = lambda k: guns._column(inv[guns.K_WEAPONS][k], False)
            for r in v['rows']:
                if r['list'] != 3:
                    continue
                seen += 1
                at, loc, src = col(guns.ATTACH)[r['pos']], col(guns.LOCATIONS)[r['pos']], col(guns.SOURCES)[r['pos']]
                if r['slot'] == guns.UNOWNED_SLOT:
                    self.assertEqual((at, loc, src), (0xffffffff, guns.INVENTORY_ID[who], 0))
                else:
                    self.assertEqual((at, loc, src), (0xffffffff, 0, guns.INVENTORY_ID[who]))
        self.assertGreater(seen, 10)


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text(encoding='utf-8')

    def test_the_line(self):
        self.assertIn("const GUNS_EXP_LINE = '%s';" % LINE, self.js)

    def test_gun_adds_wait_for_the_switch(self):
        sec = cut(self.js, '  function gunsSection(s, d) {', '\n  // ---- standout weapons')
        self.assertIn("riskTag('experimental')", sec)
        self.assertNotIn('show up in the loadout', sec)
        self.assertNotIn('weapon wheel yet', self.js)
        self.assertIn('data-guns-exp', sec)
        self.assertIn("const adds = expOn ? `<div class=\"fields\">${rows}</div>${copySection}${expSection}` : '';", sec)
        self.assertIn("${expOn ? standout : ''}${armory}", sec)   # standout weapons wait too (1.53.1, one list in 1.57.0); finishes, parts and discovery stay
        done = cut(self.js, "    if (a === 'guns-complete' || a === 'guns-complete-clear') {", "    if (a === 'guns-all'")
        self.assertIn('gunsExpOn(s.file)', done)
        wd = cut(self.js, '  function wdOffered(', '\n  // a weapon variant')
        self.assertIn('if (!wdExp() && !wdPicks(file, who).some(', wd)

    @unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
    def test_switch(self):
        helpers = cut(self.js, '  const gunPicksOf = ', '\n  // the armory switches')
        sw = cut(self.js, "  const GUNS_EXP_KEY = ", "\n  // the armory switches")
        helpers = helpers.replace(sw, '')
        out = json.loads(nodescript.run(['node', '-e', NODE % (helpers, sw)], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out, {'off': False, 'withPicks': True, 'armoryOnly': False, 'kept': True})

    def test_translated(self):
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for t in TEXTS:
                self.assertTrue(d.get(t), (f.name, t[:40]))
                self.assertNotIn('—', d[t])


if __name__ == '__main__':
    unittest.main()
