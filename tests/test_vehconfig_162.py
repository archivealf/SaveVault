# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""A parked car's configuration (garage.py A PARKED CAR'S CONFIGURATION; 1.62.0, Discord, mavisxe: "Config 2" on Donnie's
Blista, picked in the Garage editor, loaded in the game as before).

The Mod shop's and the car studio's Look list (Game configuration N) picks what the 3D view draws and nothing else. The
game-written saves on the development machine keep no configuration number for a car: the record's header is the spec
word (the model's base spec whatever the configuration), the model and the record's number; the row's OriginalPresets is
0 or, on a story or edition car, the NAME of the configuration it was built from; and the configuration is its part
words. So no write is offered, and the page says the list is shown only. Here: the saves (skipped where they aren't on
this machine), Save Garage's own configuration writes (whole new cars, synthetic save), and the page in every language."""

import glob
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: E402
import featurelib as fl  # noqa: E402
import garage as g  # noqa: E402
import garagelooks  # noqa: E402
import nodescript  # noqa: E402
from money import joaat as J  # noqa: E402
from test_garage_upgrades import _make_garage_save  # noqa: E402
from test_vehicles_all_discovered import veh_save  # noqa: E402

M32 = 0xffffffff
MARKER = 0x41c9fac3                    # a configuration's marker word, never in a game-written record
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
RESEARCH = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
SARCS = '/home/helm/projects/gta-6-save/backups/*/decrypted-original/sdimg_SAVEDATASARC*/SARC*'
VEHICLES_JSON = '/home/helm/sandbox/gamefiles/out/vehicles/vehicles/vehicles.json'   # the game's vehicle data (SixNG)
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
NOTE = re.search(r"const GE_CFG_NOTE = '([^']*)';", APP)


def game_saves():
    """The game-written saves on this machine (the research set less Save Garage's own _mod copies, and the decrypted
    originals), as [(name, bytes)]."""
    out = []
    if os.path.isdir(RESEARCH):
        out += [p for p in sorted(glob.glob(RESEARCH + '*')) if os.path.isfile(p) and not p.endswith('_mod')]
    out += sorted(glob.glob(SARCS))
    return [(os.path.basename(p), pathlib.Path(p).read_bytes()) for p in out]


SAVES = game_saves()


def records(b):
    """(record id, raw bytes) of every valid record of a save."""
    s = fl.Save(b)
    for rec in fl.payload(s.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]:
        raw = g._record_raw(rec)
        if raw is not None:
            yield rec[g.K_REC_ID] & M32, raw


@unittest.skipUnless(SAVES, 'no game-written save on this machine')
class GameWrittenSaves(unittest.TestCase):
    def test_the_record_header_holds_no_configuration(self):
        # size, 0, 10, 1, the spec word, the model, the number (u16), then the words' TLV at 26: nothing else, and the
        # spec is the model's base spec (or its police spec), the same for every configuration
        n = 0
        for name, b in SAVES:
            for rid, raw in records(b):
                m = g.MODELS.get(struct.unpack_from('<I', raw, 20)[0])
                if not m or not m.get('name'):
                    continue
                with self.subTest(save=name, record='%08x' % rid):
                    self.assertEqual(struct.unpack_from('<IIII', raw), (len(raw), 0, 10, 1))
                    self.assertIn(struct.unpack_from('<I', raw, 16)[0], (J(m['name'] + '_base_spec'), J(m['name'] + '_police_spec')))
                    self.assertEqual(struct.unpack_from('<I', raw, 26)[0], 1)
                    self.assertIsNotNone(g.record_words(raw))
                n += 1
        self.assertGreater(n, 100)

    def test_the_row_holds_no_configuration_number(self):
        # OriginalPresets is 0 on most cars; where it isn't, it is a hash (an edition car's delivered preset, a story
        # car's preset), never a small configuration number
        zero = other = 0
        for name, b in SAVES:
            for r in g._view(fl.Save(b).text(g.SEC_INV))['vehicles']:
                p = r['cols'][g.V_PRESET] & M32
                if p:
                    other += 1
                    self.assertGreater(p, 0xffff, name)
                else:
                    zero += 1
        self.assertGreater(zero, 100)
        self.assertGreater(zero, 3 * other)

    def test_the_marker_is_never_written(self):
        for name, b in SAVES:
            for rid, raw in records(b):
                self.assertNotIn(MARKER, g.record_words(raw) or (), (name, '%08x' % rid))


@unittest.skipUnless(SAVES and os.path.exists(VEHICLES_JSON), 'no game-written save or no game vehicle data on this machine')
class CarsAreConfigurationWords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(VEHICLES_JSON, encoding='utf-8') as f:
            d = json.load(f)
        word = lambda p: int(p, 16) if re.fullmatch(r'[0-9a-f]{8}', p) else J(p)
        cls.configs = {int(v['model_hash'], 16): (v['model'], [frozenset(map(word, c['parts'])) for c in v['configurations']])
                       for v in d['vehicles']}

    def test_a_car_is_its_configuration_s_words(self):
        # most game-written cars are one configuration of their model, less the marker and give or take a few words
        # (plate, upgrades, a part bought), under the base spec: the configuration lives in the words alone
        close, cfgs = {}, set()
        for name, b in SAVES:
            for rid, raw in records(b):
                spec, mh = struct.unpack_from('<II', raw, 16)
                if mh not in self.configs or not self.configs[mh][0]:
                    continue
                model, cs = self.configs[mh]
                ws = set(g.record_words(raw) or ())
                i = min(range(len(cs)), key=lambda k: len(cs[k] ^ ws))
                if len(cs[i] ^ ws) <= 25:
                    close[rid] = (model, i)
                    cfgs.add((model, i))
                    self.assertNotIn(MARKER, ws)
                    self.assertEqual(spec, J(model + '_base_spec'), (name, model, i))
        self.assertGreaterEqual(len(close), 20)
        self.assertGreaterEqual(len({i for _, i in cfgs if i}), 5)       # many configurations, never in the header

    def test_a_named_preset_is_the_configuration_the_car_was_built_from(self):
        # the rows whose OriginalPresets isn't 0 name a configuration: the game's configuration records (struct
        # 51019114) hold their name at +8 (sixng find-u32 and meta on packs.rpf, 14 Dec 2026): 25adc6c8 is the '80
        # Impaler's configuration 5, 8ef66517 the Dominator buggy's 4 (the Ultimate Edition car). The car's words are
        # that configuration's: the name goes with the words, never instead of them
        named = {0x25adc6c8: ('impaler6', 5), 0x8ef66517: ('dominatorbuggy', 4)}
        seen = set()
        for name, b in SAVES:
            s = fl.Save(b)
            raws = dict(records(b))
            for r in g._view(s.text(g.SEC_INV))['vehicles']:
                p = r['cols'][g.V_PRESET] & M32
                raw = raws.get(r['cols'][g.V_KEY] & M32)
                if p not in named or raw is None:
                    continue
                model, n = named[p]
                mh = struct.unpack_from('<I', raw, 20)[0]
                self.assertEqual(self.configs[mh][0], model)
                cs, ws = self.configs[mh][1], set(g.record_words(raw))
                self.assertEqual(min(range(len(cs)), key=lambda k: len(cs[k] ^ ws)), n, (name, model))
                self.assertLessEqual(len(cs[n] ^ ws), 25, (name, model))
                seen.add(p)
        self.assertEqual(seen, set(named))

    def test_two_configurations_differ_mostly_outside_the_mod_shop(self):
        # why no configuration is written onto a parked car: the '85 Blista's configurations 0 and 2 differ in over a
        # hundred words, most of them in no Mod shop slot (paint, trim, interior)
        import garagemods as gm
        blista = J('blista2')
        _, cs = self.configs[blista]
        slot = {w for x in gm.MODS[blista].values() for w in gm.words(x[0]) + gm.words(x[1])}
        diff = cs[0] ^ cs[2]
        self.assertGreater(len(diff), 100)
        self.assertGreater(len(diff - slot), 0.8 * len(diff))


class ConfigurationsAreWrittenAsParts(unittest.TestCase):
    """Save Garage's own configuration writes (GAME CONFIGURATION LOOKS) put a whole configuration in as a new car,
    the game's way: its words under the base spec, OriginalPresets 0, nothing that numbers the configuration."""

    def setUp(self):
        garage = fl.Save(_make_garage_save([]))
        compendium = fl.Save(veh_save())
        self.base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                                    [(entry[0], data) for entry, data in zip(compendium.ents, compendium.secs)])
        self.spots = [o['id'] for o in g.read(self.base)['spots'] if o['free'] and not o['experimental']]

    def test_two_configurations_of_one_model(self):
        comet = J('cometretro')
        keys = (J('cometretro_config_5'), J('cometretro_config_7'))
        out, _ = g.apply(self.base, {'experimental': True, 'add': [
            {'model': fl.hexid(comet), 'standout': fl.hexid(k), 'spot': s} for k, s in zip(keys, self.spots)]})
        save = fl.Save(out)
        rows = g._view(save.text(g.SEC_INV))['vehicles']
        self.assertEqual(len(rows), 2)
        self.assertEqual({r['cols'][g.V_PRESET] & M32 for r in rows}, {0})
        raws = [g._record_raw(r) for r in fl.payload(save.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]]
        self.assertEqual({struct.unpack_from('<II', raw, 16) for raw in raws}, {(J('cometretro_base_spec'), comet)})
        self.assertEqual({g.record_words(raw) for raw in raws}, {garagelooks.LOOKS[comet, k]['parts'] for k in keys})
        self.assertFalse(any(MARKER in g.record_words(raw) for raw in raws))


class ThePage(unittest.TestCase):
    def test_the_look_list_is_one_and_says_it_is_shown_only(self):
        self.assertIsNotNone(NOTE)
        self.assertEqual(APP.count('data-ge-sel="cfg"'), 1)                  # in geCfgSel only
        self.assertEqual(APP.count('${geCfgSel(src, cfgs)}'), 2)             # the Mod shop and the car studio
        body = APP[APP.index('function geCfgSel('):]
        body = body[:body.index('\n  }\n')]
        for s in ("T('Shown only, not written')", 'T(GE_CFG_NOTE)', 'aria-describedby="ge-cfg-note"', 'id="ge-cfg-note"'):
            self.assertIn(s, body)

    def test_a_pick_only_changes_the_3d_view(self):
        # the pick goes to E.cfg, which only geSource reads (the configuration the 3D view draws); no draft, no edit
        line = next(x for x in APP.splitlines() if "d.geSel === 'cfg'" in x)
        self.assertEqual(line.strip(), "if (d.geSel === 'cfg') { E.cfg[E.sel] = el.value; delete E.paint[E.sel]; }")
        self.assertEqual(len(re.findall(r'\bE\.cfg\[', APP)), 2)
        self.assertIn('const pick = E.cfg[car.id], s = slotOf(S.slot);', APP)

    def test_the_list_as_drawn(self):
        start = APP.index("  const GE_CFG_NOTE = ")
        end = APP.index('\n  }\n', APP.index('function geCfgSel(', start)) + 4
        js = '''const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const T = s => s, GE = {busy: false};
''' + APP[start:end] + '''
const gv = {configs: {'0': {}, '2': {}, '3': {emergency: true}}};
console.log(JSON.stringify([geCfgSel({gv, cfg: '2'}, ['0', '2', '3']), geCfgSel({gv, cfg: '0'}, ['0']), geCfgSel({one: 'x'}, [])]));'''
        r = nodescript.run(['node', '-e', js], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        many, one, none = json.loads(r.stdout)
        self.assertIn('Game configuration 2</option>', many)
        self.assertIn('<option value="2" selected>', many)
        self.assertIn('Police or emergency', many)
        self.assertIn('Shown only, not written', many)
        self.assertIn(NOTE.group(1), many)
        self.assertEqual((one, none), ('', ''))

    def test_every_language(self):
        en = NOTE.group(1)
        self.assertNotIn(chr(0x2014), en)
        self.assertNotIn(chr(0x2013), en)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text('utf-8'))
            with self.subTest(lang=code):
                for k in (en, 'Shown only, not written', 'Game configuration {0}', 'Look', 'Police or emergency'):
                    self.assertIn(k, d)
                v = d[en]
                self.assertNotEqual(v, en)
                self.assertIn('Save Garage', v)
                self.assertTrue('3D' in v or 'ثلاثي الأبعاد' in v, v)
                self.assertNotIn(chr(0x2014), v)
                self.assertNotIn(chr(0x2013), v)


if __name__ == '__main__':
    unittest.main()
