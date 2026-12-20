# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Crash-prone vehicle warnings (1.56.0, branch crashwarn-156). Several added vehicles and ScooterBrothers calls are
reported to crash the game when spawned or called (dev_scratch/research/tested-matrix.md, 8 Dec 2026): the '20 Marshall,
the police Lamborghini / Sovereign 107 and the Police Riot on police spec, the Police Riot added on its own, the
Pulsebike, and the aircraft / APC / helicopters called with ScooterBrothers (Buzzard, APC, P-996 LAZER, ...). The owner
keeps every feature on and the default ScooterBrothers call stays ticked; Save Garage writes exactly what it wrote
before. The only change is one calm in-app warning (CRASH_WARN_TEXT) on those cards, with a keep-a-backup line. These
tests check the warning is carried for each listed crash-prone vehicle / call and NOT for an unaffected one, and that the
string is wired into the page and present in all 14 languages with no em dash."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth
import featurelib as fl
import garage as g
import standout
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
I18N = ROOT / 'ui' / 'i18n'
LANGS = ['de', 'nl', 'fr', 'es', 'pt-BR', 'it', 'pl', 'ru', 'ar', 'ja', 'ko', 'zh-CN', 'zh-TW', 'tr']

MARSHALL = 0x49863e9c
PULSEBIKE = 0x0535315e
RIOT = 0xb822a1aa
SOVEREIGN = 0x0aaa8b43
ALLANDER = 0xe8ee6ce3        # an ordinary garage car: unaffected
BISON1800 = 0x17b17bf8       # has a police spec, but is NOT reported crash-prone (PS5-tested, #155)
BUZZARD = 0x2f03547b
LAZER = 0xb39b0ae6
APC = 0x2189d250


def _read():
    garage = fl.Save(_make_garage_save([]))
    compendium = fl.Save(veh_save())
    base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                           [(entry[0], data) for entry, data in zip(compendium.ents, compendium.secs)])
    return g.read(base)


class Table(unittest.TestCase):
    def test_tables_hold_exactly_the_curated_entries(self):
        # one clearly-named place, easy to extend as reports are confirmed or cleared
        self.assertEqual(g.CRASH_WARN_MODELS, frozenset({MARSHALL, PULSEBIKE, RIOT}))
        self.assertEqual(g.CRASH_WARN_POLICE_SPEC, frozenset({SOVEREIGN, RIOT}))

    def test_warning_text_is_calm_and_keeps_a_backup_line(self):
        self.assertIn('crash', g.CRASH_WARN_TEXT.lower())
        self.assertIn('backup', g.CRASH_WARN_TEXT.lower())
        self.assertNotIn('—', g.CRASH_WARN_TEXT)


class Payload(unittest.TestCase):
    def setUp(self):
        self.out = _read()
        self.byid = {c['model']: c for c in self.out['catalogue']}

    def entry(self, mh):
        return self.byid['%08x' % mh]

    def test_page_carries_the_warning_text(self):
        self.assertEqual(self.out['crashWarnText'], g.CRASH_WARN_TEXT)

    def test_spawn_crash_models_flagged(self):
        for mh in (MARSHALL, PULSEBIKE, RIOT):
            self.assertTrue(self.entry(mh)['crashWarn'], hex(mh))

    def test_police_spec_crash_models_flagged(self):
        for mh in (SOVEREIGN, RIOT):
            self.assertTrue(self.entry(mh)['crashWarnSpec'], hex(mh))
        # Police Riot's police spec carries the warning only through crashWarnSpec, its plain add through crashWarn
        self.assertTrue(self.entry(RIOT)['crashWarn'] and self.entry(RIOT)['crashWarnSpec'])

    def test_scooterbrothers_aircraft_and_apc_are_callable(self):
        # the call warning rides the "callable" flag (the whole aircraft/military call category is reported crash-prone)
        for mh in (BUZZARD, LAZER, APC):
            self.assertTrue(self.entry(mh)['callable'], hex(mh))

    def test_called_aircraft_standouts_flagged(self):
        called = [s for s in self.out['standouts'] if s['called']]
        self.assertTrue(called)
        self.assertTrue(all(s['crashWarn'] for s in called))

    def test_unaffected_vehicles_not_flagged(self):
        a = self.entry(ALLANDER)
        self.assertFalse(a['crashWarn'] or a['crashWarnSpec'] or a['callable'])
        # a police-spec car that is not reported crash-prone must not carry the spec warning
        self.assertFalse(self.entry(BISON1800)['crashWarnSpec'])
        self.assertIn(BISON1800, g.POLICE_SPEC)        # it does offer police spec, it is just not crash-prone
        # a standout that is driven out, not called, carries no crash warning
        driven = [s for s in self.out['standouts'] if not s['called']]
        self.assertTrue(driven)
        self.assertTrue(all(not s['crashWarn'] for s in driven))


class Wiring(unittest.TestCase):
    def test_pick_card_renders_the_warning(self):
        # the per-card helper is wired into the pick list and reads the page's crashWarnText through T()
        self.assertIn('gaCrashWarn', UI)
        self.assertIn('gaCrashWarn(s.file, a, m, so)', UI)
        self.assertIn('crashWarnText', UI)
        # the predicate covers add/spawn, police spec and both call shapes (a road car's slot and a called standout)
        self.assertIn("m?.crashWarn || (a.policeSpec && m?.crashWarnSpec) || a.slotModel || so?.called", UI)


class Strings(unittest.TestCase):
    def test_new_string_in_all_thirteen_languages(self):
        self.assertEqual(len(sorted(I18N.glob('*.json'))), 15)
        for code in LANGS:
            d = json.loads((I18N / (code + '.json')).read_text(encoding='utf-8'))
            self.assertIn(g.CRASH_WARN_TEXT, d, code)
            self.assertTrue(d[g.CRASH_WARN_TEXT].strip(), code)
            self.assertNotIn('—', d[g.CRASH_WARN_TEXT], code)      # no em dash in user-facing text


if __name__ == '__main__':
    unittest.main()
