# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Save Garage 1.57.0: the Anime Akane (Discord request; dev_scratch/research/animeakane-157.md).

A player (dangar._.) shared the car from their own save as a Save Garage car code. CODE below is that code with only
its plate changed to a neutral one (SGV  157): no account or console value is in a car code. It holds the Akane with
OriginalPresets 06e1588a, which is the name of the Akane's configuration 5 in the game's vehicle data, and the words of
that configuration. Its livery part 31c04842 is the anime wrap. So the car is offered as a game configuration look
(tools/gen_garagevariants.py LOOKS, keyed and written with 06e1588a as the Comet S2 hardtop is), marked as found
through a player's save (FROM_SAVE). The code itself also goes in through Garage > Share & import and lands the same
build as the player's car. Checked against the game's data where it is on this machine.
"""
import json
import os
import pathlib
import struct
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import garage as g
import garageplates as gpl
import garagevariants as gvar
import money as M
import standout
import vehicleshare as vs
import test_garage_rebuild as tr

J = lambda x: M.joaat(x) & 0xffffffff
M32 = 0xffffffff
ROOT = pathlib.Path(__file__).resolve().parent.parent
GF = '/home/helm/sandbox/gamefiles/'
VEHICLES = GF + 'out/vehicles/vehicles/vehicles.json'
LIVERIES = GF + 'out/vehicles/vehicles/liveries.json'
# packs.rpf@946a010 decoded with SixNG's `meta --dump --instances` (the Akane's configuration records, struct 51019114)
AKANE_META = GF + 'out/akane_meta/meta/packs/946a010.json'
AKANE, ANIME = J('akane'), 0x06e1588a
ANIME_LIVERY, STREET_RIMS = 0x31c04842, J('rim_street_020')
LOZSPEED = 0xeeb3a1b8               # a small sticker part (slot 5461695b) on the player's car, not in configuration 5
PICKS = {0x63bb6afb, 0x58b554bc, 0x80b9ac3b, 0x4e6785f5}   # configuration 5's part group picks the player's car lacks
PLATE_WORD = 0xe2ad0394             # configuration 5's plate_text word: a shared code never carries one with its plate
# the player's code, plate made neutral (the only change: vs.decode of both gives the same car but for 'plate')
CODE = ('SGV1-h3fuQ4NwrEUnUYAAAhiABOc2cJzIK6_YcCdAFkeJcebEMh_ggID-bUmaIJcxqptLhXLs-ohFF4_IBbGA3mlPIuBPgCYBj_yZ-sMBD4v'
        'Jwtn0miCw_SHnVhEnTZlaADNzig7XW1FQvIY6V8kBY0mGbkyZD-V45_PkEdkb_kHPExeDFoAQdP4yoo_fQLZVsQKv6qLioYBOX-yrc9vHfn3OBd'
        'DitV6rIZsL2RDeftA3HW_K_kJPlrIzeb_i7MNR7M-BBgO4FHiBcHpOVafckqo2_kfO9G9MYLqP5JPwmn0lKaNngxNbYvipjDxfNuqIjlA1z31CH'
        'kydk174XUPCbGM_oLyna2Py2MmPMcBIQobCDxgX4CKAHcsAqtFk94BRDwokFmuo6xAwDJFfp2gQ0ujpjCmfMpsGkAIWZC6itjVWz6K9JjQuoWDXg'
        'Y_3WdDcBUAHjHbJuHEwAHDQAFkAbjlhp9YH_g0ADCIMY0UqpJIihOb1G9d0lABUhAAYeADQGEAYPN3C7UodgAmOAAaOkttBUDGwAIHyyiJVSiQAx'
        'WSBUA')


def word(p):
    return int(p, 16) if len(p) == 8 and all(c in '0123456789abcdef' for c in p) else J(p)


class TheLook(unittest.TestCase):
    def test_the_look(self):
        r = gvar.LOOKS[AKANE, ANIME]
        self.assertEqual(r['name'], 'Anime Akane')
        self.assertEqual((r['spec'], r['item'], r['saved_preset']), (J('akane_base_spec'), g.MODELS[AKANE]['item'], ANIME))
        self.assertEqual((gvar.CONFIG[AKANE, ANIME], standout.kind(AKANE, ANIME), standout.config(AKANE, ANIME)), (5, 'look', 5))
        self.assertIn((AKANE, ANIME), standout.CONFIG_LOOKS)
        self.assertIn((AKANE, ANIME), gvar.FROM_SAVE)
        self.assertEqual(set(gvar.FROM_SAVE), {(AKANE, ANIME)})                 # the only look found that way
        for w in (ANIME_LIVERY, STREET_RIMS):
            self.assertIn(w, r['parts'])
        self.assertFalse(g.OMITTED_PARTS.intersection(r['parts']) or standout.TRACKER_PARTS.intersection(r['parts']))
        self.assertEqual(r['children'], tuple(g._vehicle_child_rows(AKANE)))
        self.assertEqual(r['checksum'], standout.checksum(AKANE, ANIME, r))
        self.assertEqual(g._standout_build(AKANE, ANIME, r)['preset'], ANIME)  # written as the game keeps it
        self.assertEqual(sorted(x['name'] for (m, _), x in standout.ALL.items() if m == AKANE),
                         ['Anime Akane', "Cousin Carlo's Akane"])
        self.assertIn('anime wrap', standout.note(AKANE, ANIME))

    def test_share_codes_unchanged(self):
        # a garagevariants look is no base a code's words are written against, so no code made before reads differently
        self.assertNotIn(ANIME, [k for _, k, _ in vs.bases(AKANE)])


class TheCode(unittest.TestCase):
    def setUp(self):
        self.car = vs.decode(CODE)

    def test_decodes(self):
        c = self.car
        self.assertEqual((c['model'], c['preset'], c['name'], c['plate']), ('%08x' % AKANE, '%08x' % ANIME,
                                                                         ['00000000', '00000000'], 'SGV  157'))
        self.assertEqual((len(c['words']), len(c['rows'])), (156, 20))
        self.assertIsNone(vs._code_base(CODE))                                  # raw words: no Save Garage build needed
        self.assertEqual(vs.decode(vs.encode(c)), c)

    def test_it_is_configuration_5(self):
        look = gvar.LOOKS[AKANE, ANIME]['parts']
        words = [int(w, 16) for w in self.car['words']]
        # the look's words in the look's order, less the part group picks and the plate word, plus one sticker at the end
        self.assertEqual(words, [w for w in look if w not in PICKS | {PLATE_WORD}] + [LOZSPEED])
        self.assertIn(PLATE_WORD, gpl.PLATE_TEXT_WORDS)
        self.assertIn(ANIME_LIVERY, words)

    def test_rows(self):
        rows = [(int(a, 16), int(b, 16), e, q) for a, b, e, q in self.car['rows']]
        self.assertEqual(rows[0][:2], (J('vehicle_trunk_storage_2'), g.S_TRUNK))
        vmod = {J('slotid_vmod_akane_base_' + s): s for s in ('rims', 'wheel_rim_size', 'plate_base', 'plate_front_rear',
                                                            'exhaust_vfx', 'light_tint_front', 'transmission', 'intakes',
                                                            'brakediscs')}
        named = {vmod[s] for _, s, _, _ in rows if s in vmod}
        self.assertEqual(len(named), 9)                                          # the mod rows of its fitted parts
        self.assertTrue(all(q == 1 and not e for _, _, e, q in rows))

    def test_catalogue_names_it(self):
        chk = vs.catalogue_check(vs.check_car(self.car))
        self.assertEqual((chk['label'], chk['variant']), ('Akane', 'Anime Akane'))

    def test_summary(self):
        sm = vs.summary(self.car)
        self.assertEqual((sm['plate'], sm['words'], sm['rows'], sm['trunk']), ('SGV  157', 156, 20, 2))
        self.assertIn('Rims', sm['parts'])


@unittest.skipUnless(os.path.exists(tr.REAL), 'the real decrypted save is not on this machine')
class IntoARealSave(unittest.TestCase):
    def setUp(self):
        self.b = open(tr.REAL, 'rb').read()
        r0 = g.read(self.b)
        kinds = {p['id']: p['kind'] for p in r0['properties']}
        self.spot = next(o['id'] for o in r0['spots'] if o['free'] and not o['experimental'] and kinds[o['property']] == 'garage')
        self.r0 = r0

    def record(self, out, key):
        recs = fl.payload(fl.Save(out).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
        raw, = [g._record_raw(x) for x in recs if x[g.K_REC_ID] & M32 == int(key, 16)]
        row = next(rr for rr in g._view(fl.Save(out).text(g.SEC_INV))['vehicles'] if rr['cols'][g.V_KEY] & M32 == int(key, 16))
        return raw, row['cols'][g.V_PRESET] & M32

    def test_listed(self):
        row = next(x for x in self.r0['standouts'] if x['model'] == fl.hexid(AKANE) and x['preset'] == fl.hexid(ANIME))
        self.assertEqual((row['name'], row['look'], row['game'], row['config'], row['fromSave']), ('Anime Akane', True, False, 5, True))
        self.assertFalse(any(x['fromSave'] for x in self.r0['standouts'] if x is not row))

    def test_added_as_a_look(self):
        choice = {'experimental': True, 'add': [{'model': fl.hexid(AKANE), 'standout': fl.hexid(ANIME), 'spot': self.spot}]}
        with self.assertRaisesRegex(fl.FeatureError, '^experimental_only$'):
            g.apply(self.b, dict(choice, experimental=False))
        out, log = g.apply(self.b, choice)
        car, = [v for v in g.read(out)['vehicles'] if v.get('spotId') == self.spot]
        raw, preset = self.record(out, car['key'])
        rec = gvar.LOOKS[AKANE, ANIME]
        self.assertEqual(struct.unpack_from('<II', raw, 16), (rec['spec'], AKANE))
        self.assertEqual(g.record_words(raw), rec['parts'])
        self.assertEqual(preset, ANIME)
        self.assertTrue(next(e for e in log if e.get('step') == 'vehicle')['experimental'])
        self.assertEqual(g.apply(out, choice), (out, []))

    def test_the_code_goes_in_as_shared(self):
        # FALLBACK (Garage > Share & import): the player's code lands the player's build, read back exactly
        p = vs.preview(self.b, vs.decode(CODE), target={'spot': self.spot})
        self.assertIsNone(p['refused'])
        self.assertEqual(p['check']['variant'], 'Anime Akane')
        self.assertNotIn('refused', p['trial'])
        out, log = g.apply(self.b, {'shared': [{'code': CODE, 'spot': self.spot}], 'experimental': True})
        step = next(e for e in log if e.get('step') == 'shared')
        self.assertEqual(step['plate'], 'SGV  157')
        self.assertEqual(vs.export(out, step['key'], parking=True)['car'], vs.decode(CODE))
        raw, preset = self.record(out, step['key'])
        self.assertEqual(preset, ANIME)
        self.assertEqual(g.record_words(raw)[-1], LOZSPEED)


@unittest.skipUnless(os.path.isfile(VEHICLES), "the game's vehicle data")
class GameData(unittest.TestCase):
    def setUp(self):
        self.v = next(x for x in json.load(open(VEHICLES, encoding='utf-8'))['vehicles'] if x.get('model') == 'akane')

    def test_only_configuration_5_has_the_anime_livery(self):
        with_it = [i for i, c in enumerate(self.v['configurations']) if ANIME_LIVERY in map(word, c['parts'])]
        self.assertEqual(with_it, [5])
        c5 = [word(p) for p in self.v['configurations'][5]['parts']]
        self.assertEqual(tuple(w for w in c5 if w != 0x41c9fac3), gvar.LOOKS[AKANE, ANIME]['parts'])
        self.assertEqual(self.v['configurations'][5]['rim'], 'rim_street_020')

    @unittest.skipUnless(os.path.isfile(LIVERIES), "the game's livery data")
    def test_liveries_json_does_not_list_it(self):
        # why the first search missed it: liveries.json follows the variation brands, and none names this part
        brands = json.load(open(LIVERIES, encoding='utf-8'))['vehicles']['akane']
        self.assertNotIn('%08x' % ANIME_LIVERY, {s['part'] for b in brands for s in b['stickers']})

    @unittest.skipUnless(os.path.isfile(AKANE_META), "the Akane's configuration records (SixNG meta dump)")
    def test_06e1588a_is_configuration_5s_name(self):
        recs = json.load(open(AKANE_META, encoding='utf-8'))['instances']['51019114']
        named = [r for r in recs if r['name'] == ANIME]
        self.assertEqual(len(named), 1)
        self.assertEqual(named[0]['defaultMods'], [word(p) for p in self.v['configurations'][5]['parts']])
        self.assertEqual((named[0]['handling'], named[0]['itemId']), (AKANE, 0))      # an ordinary configuration


class Page(unittest.TestCase):
    TEXTS = ('Also new: the Anime Akane, the Akane with the anime wrap that is parked at a house in the Keys (game configuration {0}). A player found it in their own save and shared it as a car code.',
             'Found in a player’s own save: they shared this car as a code, and it turned out to be one of the game’s own versions of the Akane.')

    def test_page(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('v.look && v.fromSave ?', js)
        self.assertIn('the Anime Akane, the Akane with the anime wrap', js)
        self.assertIn("const GA_FROM_SAVE = '%s';" % self.TEXTS[1], js)

    def test_translated(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for t in self.TEXTS:
                self.assertTrue(d.get(t), (f.name, t[:40]))
                self.assertNotIn('—', d[t])
                self.assertEqual('{0}' in t, '{0}' in d[t])


if __name__ == '__main__':
    unittest.main()
