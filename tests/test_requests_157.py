# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Save Garage 1.57.0, three Discord requests (dev_scratch/research/requests-157.md):

  * the non-lethal ammo chapter 5 missions hand out on Missing ammo (ammo.NONLETHAL, savedit.AMMO_NONLETHAL): Rubber
    Pistol Ammo 100, Rubber Assault Rifle Ammo 300, Sniper Rifle Non-Lethal Ammo 80, the item catalogue's most at
    slotid_ammo; added only when picked one by one ('all' and copied 'all' leave them out); checked against the
    catalogue, the game's text and the one save on this machine that holds them (another console's), where present;
  * the pig police '95 Impaler SZ as a game configuration look (impaler5 configuration 8, tools/gen_garagevariants.py
    LOOKS), checked against the game's vehicle data where present and added to a real save, read back;
  * the "Anime Akane": not found in the Akane's game data here; a player's share code later showed it is the Akane's
    configuration 5, whose livery part liveries.json doesn't list. It is offered since (tests/test_anime_akane_157.py).
"""
import json
import os
import pathlib
import struct
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import ammo as A
import copyedits
import featurelib as fl
import garage as g
import garagemods
import garagevariants as gvar
import guns
import money as M
import savedit
import standout
from test_stash_bank_ammo import ammo_save
import test_garage_rebuild as tr

J = lambda x: M.joaat(x) & 0xffffffff
M32 = 0xffffffff
ROOT = pathlib.Path(__file__).resolve().parent.parent
GF = '/home/helm/sandbox/gamefiles/'
CATALOG = GF + 'work/itemdb/catalog_sp.json'
TEXT = GF + 'out/text/data.rpf/data/lang/american_final.rpf/idb_ammo.json'
VEHICLES = GF + 'out/vehicles/vehicles/vehicles.json'
LIVERIES = GF + 'out/vehicles/vehicles/liveries.json'
MEGA = '/home/helm/projects/gta-6-save/research_scratch/megasave/dec/sdimg_sce_sdmemory/sdimg_sce_sdmemory/memory.dat'
NONLETHAL = {'pistol_rubber': (0xc2a7045a, 100, 'Rubber Pistol Ammo'),
             'rifle_rubber': (0x30240037, 300, 'Rubber Assault Rifle Ammo'),
             'sniper_non_lethal': (0x8328416b, 80, 'Sniper Rifle Non-Lethal Ammo')}
SHOTGUN_BAG = 0x3df292d0                                    # ammo_shotgun_bag: unnamed in the game's text, left out
IMPALER5, PIG = J('impaler5'), J('impaler5_config_8')
PIG_ROOF, SCOOP, CYAN, PINK_FLAMES = 0xc8351e9e, J('impaler5_scoop'), 0x1696f267, 0x7da6ac13
AKANE = J('akane')


def ids(*types):
    return [fl.hexid(NONLETHAL[t][0]) for t in types]


class NonLethalAmmo(unittest.TestCase):
    def setUp(self):
        self.b = ammo_save({J('ammo_pistol'): 40}, {J('ammo_rifle_rubber'): 120})

    def test_tables(self):
        for t, (h, full, _) in NONLETHAL.items():
            self.assertEqual(J('ammo_' + t), h)
            self.assertEqual((savedit.AMMO_ITEMS[h], savedit.AMMO_NONLETHAL[t], A.FULL[h]), (t, full, full))
            self.assertNotIn(t, savedit.AMMO_FULL)                       # not a standard type
            self.assertNotIn(t, A.STANDARD)
        self.assertEqual(savedit.AMMO_LABELS['pistol_rubber'], 'Rubber pistol ammo')
        self.assertEqual(savedit.AMMO_LABELS['sniper_non_lethal'], 'Sniper rifle non-lethal ammo')
        self.assertNotIn(SHOTGUN_BAG, savedit.AMMO_ITEMS)
        self.assertEqual(A.ALL, [h for h in A.ORDER if savedit.AMMO_ITEMS[h] not in NONLETHAL])

    def test_read_lists_them_apart(self):
        r = A.read(self.b)
        lucia = {x['type']: x for x in r['characters'][0]['missing']}
        jason = {x['type']: x for x in r['characters'][1]['missing']}
        for t, (h, full, _) in NONLETHAL.items():
            self.assertEqual((lucia[t]['id'], lucia[t]['full'], lucia[t]['nonLethal'], lucia[t]['special'], lucia[t]['name']),
                             (fl.hexid(h), full, True, False, 'ammo_' + t))
        self.assertNotIn('rifle_rubber', jason)                          # Jason carries it already
        self.assertFalse(any(x['nonLethal'] for x in r['characters'][0]['missing'] if x['type'] in ('rifle', 'speargun')))

    def test_all_leaves_them_out(self):
        out, log = A.apply(self.b, {'lucia': 'all', 'jason': 'all'})
        self.assertFalse([x for x in log if x['type'] in NONLETHAL])
        left = {c['key']: [x['type'] for x in c['missing']] for c in A.read(out)['characters']}
        self.assertEqual(left, {'lucia': list(NONLETHAL), 'jason': ['pistol_rubber', 'sniper_non_lethal']})

    def test_picked_added_as_an_ammo_row_and_read_back(self):
        out, log = savedit.apply(self.b, {'missingAmmo': {'lucia': ids(*NONLETHAL), 'jason': ids('rifle_rubber', 'sniper_non_lethal')}})
        self.assertEqual([(x['character'], x['type'], x['from'], x['to']) for x in log],
                         [('lucia', 'pistol_rubber', 0, 100), ('lucia', 'rifle_rubber', 0, 300), ('lucia', 'sniper_non_lethal', 0, 80),
                          ('jason', 'sniper_non_lethal', 0, 80)])
        held = {(a['inv'], a['type']): (a['value'], a['full'], a['max'], a['label']) for a in savedit.ammo(fl.Save(out).text(M.SEC_INV))}
        self.assertEqual(held[(0, 'rifle_rubber')], (300, 300, 300, 'Rubber assault rifle ammo'))
        self.assertEqual(held[(1, 'rifle_rubber')], (120, 300, 300, 'Rubber assault rifle ammo'))   # carried already: left alone
        self.assertEqual(held[(1, 'sniper_non_lethal')][:3], (80, 80, 80))
        self.assertEqual(held[(0, 'pistol')][0], 40)
        inv0 = fl.payload(fl.Save(out).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS][0]
        st = A._State(inv0, 'lucia')                                      # one main-list row under the character's root
        m = inv0[M.K_MAIN]
        for t, (h, full, _) in NONLETHAL.items():
            i = m[M.K_ITEM]['$data'].index(h)
            self.assertEqual((m[M.K_SLOT]['$data'][i], m[M.K_QTY]['$data'][i], m[M.K_FLAG][i]), (J('slotid_ammo'), full, False))
            self.assertEqual(st.rows[h]['qty'], full)
        # the Ammo tab edits them up to their full load
        row = next(a for a in savedit.ammo(fl.Save(out).text(M.SEC_INV)) if a['inv'] == 0 and a['type'] == 'pistol_rubber')
        with self.assertRaises(savedit.SaveError):
            savedit.apply(out, {'ammo': [{'inv': 0, 'idx': row['idx'], 'value': 100, 'newValue': 101}]})
        again, log2 = savedit.apply(out, {'missingAmmo': {'lucia': ids(*NONLETHAL), 'jason': 'all'}})
        self.assertEqual(log2 and {x['type'] for x in log2} & set(NONLETHAL), set())
        self.assertEqual(A.apply(out, {'lucia': ids(*NONLETHAL)}), (out, []))

    def test_copied_all_leaves_them_out(self):
        dst = ammo_save({}, {})
        copied, skipped = copyedits.translate(self.b, dst, {'missingAmmo': {'lucia': 'all', 'jason': ids('pistol_rubber')}})
        self.assertEqual(skipped, [])
        self.assertFalse(set(copied['missingAmmo']['lucia']) & set(ids(*NONLETHAL)))
        self.assertEqual(copied['missingAmmo']['jason'], ids('pistol_rubber'))

    @unittest.skipUnless(os.path.isfile(CATALOG), "the game's item catalogue")
    def test_catalogue(self):
        d = json.load(open(CATALOG, encoding='utf-8'))
        cap = {}
        for e in d['0622eda3']['c53812ff']:
            x = e['063fa3f2']
            cap[x['e9806307'] & M32] = {s['ac2f285c'] & M32: s['9ea8b8f4'] for s in x.get('bb4d7354', [])}
        for t, (h, full, _) in NONLETHAL.items():
            self.assertEqual(cap[h][J('slotid_ammo')], full, t)
        for t, full in savedit.AMMO_FULL.items():                         # the same field is the standard types' full load
            if t in ('pistol', 'rifle', 'sniper', 'shotgun'):
                self.assertEqual(cap[J('ammo_' + t)][J('slotid_ammo')], full, t)
        self.assertIn(SHOTGUN_BAG, cap)

    @unittest.skipUnless(os.path.isfile(TEXT), "the game's text")
    def test_names_are_the_games(self):
        text = json.load(open(TEXT, encoding='utf-8'))
        for t, (h, _, name) in NONLETHAL.items():
            self.assertEqual(text['0x%08X' % h], name)
            self.assertEqual(savedit.AMMO_LABELS[t], name[:1] + name[1:].lower())    # the game's name in sentence case
        self.assertNotIn('0x%08X' % SHOTGUN_BAG, text)

    @unittest.skipUnless(os.path.isfile(MEGA), "another console's save (read only)")
    def test_the_save_that_holds_them(self):
        b = open(MEGA, 'rb').read()
        held = {(a['inv'], a['type']): a['value'] for a in savedit.ammo(fl.Save(b).text(M.SEC_INV))}
        invs = fl.payload(fl.Save(b).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS]
        for t, (h, full, _) in NONLETHAL.items():
            for n, who in ((0, 'lucia'), (1, 'jason')):
                self.assertEqual(held[(n, t)], full)
                self.assertEqual(A._State(invs[n], who).rows[h]['qty'], full)     # the shape every ammo row has
        self.assertFalse(any(x['nonLethal'] for c in A.read(b)['characters'] for x in c['missing']))


class PigPoliceImpaler(unittest.TestCase):
    def test_the_look(self):
        r = gvar.LOOKS[IMPALER5, PIG]
        self.assertEqual((r['spec'], r['item'], r['saved_preset']), (J('impaler5_base_spec'), g.MODELS[IMPALER5]['item'], 0))
        self.assertEqual((gvar.CONFIG[IMPALER5, PIG], standout.kind(IMPALER5, PIG)), (8, 'look'))
        self.assertIn((IMPALER5, PIG), standout.CONFIG_LOOKS)
        for w in (PIG_ROOF, SCOOP, CYAN, PINK_FLAMES):
            self.assertIn(w, r['parts'])
        self.assertFalse(g.OMITTED_PARTS.intersection(r['parts']) or standout.TRACKER_PARTS.intersection(r['parts']))
        self.assertEqual(r['children'], tuple(g._vehicle_child_rows(IMPALER5)))
        self.assertEqual(r['checksum'], standout.checksum(IMPALER5, PIG, r))
        self.assertEqual(g._standout_build(IMPALER5, PIG, r)['preset'], 0)
        self.assertNotIn(IMPALER5, {m for m, _ in list(gvar.STANDOUTS) + list(standout.RECIPES)})   # not a standout of the game

    @unittest.skipUnless(os.path.isfile(VEHICLES), "the game's vehicle data")
    def test_only_configuration_8_has_it(self):
        v = next(x for x in json.load(open(VEHICLES, encoding='utf-8'))['vehicles'] if x.get('model') == 'impaler5')
        word = lambda p: int(p, 16) if len(p) == 8 and all(c in '0123456789abcdef' for c in p) else J(p)
        with_it = [i for i, c in enumerate(v['configurations']) if {PIG_ROOF, SCOOP} <= {word(p) for p in c['parts']}]
        self.assertEqual(with_it, [8])
        self.assertEqual(v['configurations'][8]['colour']['rgb'], '#4d2d34')
        roof = next(m for m in v['mods'] if m['name'] == '%08x' % PIG_ROOF)
        self.assertEqual((roof['slot'], len(roof['elements'])), ('%08x' % J('roof'), 2))       # the ears and the light bar

    @unittest.skipUnless(os.path.exists(tr.REAL), 'the real decrypted save is not on this machine')
    def test_added_to_a_real_save(self):
        base = open(tr.REAL, 'rb').read()
        r0 = g.read(base)
        kinds = {p['id']: p['kind'] for p in r0['properties']}
        spot = next(o['id'] for o in r0['spots'] if o['free'] and not o['experimental'] and kinds[o['property']] == 'garage')
        row = next(x for x in r0['standouts'] if x['model'] == fl.hexid(IMPALER5) and x['preset'] == fl.hexid(PIG))
        self.assertEqual((row['look'], row['game'], row['config']), (True, False, 8))
        choice = {'experimental': True, 'add': [{'model': fl.hexid(IMPALER5), 'standout': fl.hexid(PIG), 'spot': spot}]}
        with self.assertRaisesRegex(fl.FeatureError, '^experimental_only$'):
            g.apply(base, dict(choice, experimental=False))
        out, log = g.apply(base, choice)
        car, = [v for v in g.read(out)['vehicles'] if v.get('spotId') == spot]
        recs = fl.payload(fl.Save(out).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
        raw, = [g._record_raw(x) for x in recs if x[g.K_REC_ID] & M32 == int(car['key'], 16)]
        rec = gvar.LOOKS[IMPALER5, PIG]
        self.assertEqual(struct.unpack_from('<II', raw, 16), (rec['spec'], IMPALER5))
        self.assertEqual(g.record_words(raw), rec['parts'])
        self.assertTrue(next(e for e in log if e.get('step') == 'vehicle')['experimental'])
        self.assertEqual(g.apply(out, choice), (out, []))


class AnimeAkane(unittest.TestCase):
    """requests-157.md found no anime Akane in liveries.json; a player's share code later showed it is configuration 5
    (offered since: tests/test_anime_akane_157.py). Its Mystery Paint Job stays in the Mod shop."""

    def test_offered_now(self):
        mine = sorted(r['name'] for (m, _), r in standout.ALL.items() if m == AKANE)
        self.assertEqual(mine, ['Anime Akane', "Cousin Carlo's Akane"])
        self.assertIn(0x8eabb35f, garagemods.words(garagemods.MODS[AKANE]['livery'][0]))   # its Mystery Paint Job, in the Mod shop
        self.assertEqual(garagemods.NAME[0x8eabb35f], 'Mystery Paint Job')

    @unittest.skipUnless(os.path.isfile(LIVERIES), "the game's livery data")
    def test_its_sticker_liveries(self):
        brands = json.load(open(LIVERIES, encoding='utf-8'))['vehicles']['akane']
        own = {s['part'] for b in brands if b.get('tags') for s in b['stickers']}
        self.assertEqual(own, {'1b3e3801', '9c775a67', 'a42104bf', 'bd1d3c91', 'cdaa5a4c', 'd4057129', 'ed3ff2a9',
                               'f73991d6', 'fe7f7f19'})                    # nine business ads: the anime one isn't listed
        self.assertNotIn('8eabb35f', {s['part'] for b in brands for s in b['stickers']})


class Page(unittest.TestCase):
    TEXTS = ('Rubber pistol ammo', 'Rubber assault rifle ammo', 'Sniper rifle non-lethal ammo',
             'Also new and not tested on a PS5 yet: the non-lethal ammo some chapter {0} missions hand out (rubber pistol and assault rifle ammo, and non-lethal sniper rifle ammo). Only a save from another console holds it, and whether your guns can load it outside those missions isn’t known, so it isn’t added with all the others. Add it one type at a time.',
             'New in this version: the pig police ’{0} Impaler SZ, with the pig ears and light bar on its roof and the front plow (game configuration {1}).')

    def test_page(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("c.missing.filter(x => !x.nonLethal && room-- > 0)", js)         # Add all missing leaves them out
        self.assertIn('!nonLethal.has(id)', js)
        self.assertIn('chapter 5 missions hand out', js)
        self.assertIn('the pig police ’95 Impaler SZ', js)

    def test_translated(self):
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for t in self.TEXTS:
                self.assertTrue(d.get(t), (f.name, t[:40]))
                self.assertNotIn('—', d[t])
        self.assertEqual(len(list((ROOT / 'ui' / 'i18n').glob('*.json'))), 15)


if __name__ == '__main__':
    unittest.main()
