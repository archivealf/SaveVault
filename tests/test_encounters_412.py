"""The VR guy at the Key Lento house in Street encounters (engine/encounters.py, 1.61.0, GitHub #412): luezoid brought
him back on a PS5 by setting the ExpireTimes of his two FamilyCooldowns records (family 0x8cb946ac, joaat
'vrsexsession', VariationIndices 0 / Categories 1 and 4 / Categories 2) from 4294967295 to 0, nothing else. The option
does exactly that, the same way as the Dumpster Lawyer's (#193), and the page says which console each was tested on.

Synthetic saves only (tests/synth.py); the save builders are the #193 tests' own."""
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: E402,F401  (puts engine on sys.path)
import test_encounters_193 as T193  # noqa: E402

import encounters as E  # noqa: E402
import featurelib as fl  # noqa: E402
import money  # noqa: E402
import savedit  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
NEVER = T193.NEVER
VR = 0x8cb946ac
DUMP, CLERK, VEHINF = T193.DUMP, T193.CLERK, T193.VEHINF
# the reporter's two VR guy records among the #193 records, and a third on a running cooldown (it keeps its time)
RECORDS = T193.RECORDS + [(VR, NEVER, 0, 1), (VR, 51234, 2, 1), (VR, NEVER, 4, 2)]
PICK_VR = {'experimental': True, 'families': ['8cb946ac']}
PICK_BOTH = {'experimental': True, 'families': ['3a4319f1', '8cb946ac']}
NAME = 'The VR guy (Key Lento)'


def save(records=RECORDS):
    return T193.save(records)


def expires(b):
    return json.loads(fl.Save(b).text(E.SEC))[fl.CODE][fl.key(E.SEC)][E.K_FC][E.K_EXPIRE]['$data']


class Family(unittest.TestCase):
    def test_offered_as_tested_on_a_ps5(self):
        self.assertEqual(money.joaat('vrsexsession'), VR)
        self.assertEqual(E.FAMILIES[VR], ('vrsexsession', NAME, 'ps5'))
        self.assertEqual(E.VRGUY, VR)
        self.assertEqual(E.FAMILIES[DUMP][2], 'xbox')                    # the Dumpster Lawyer stays Xbox-tested

    def test_read(self):
        r = E.read(save())
        v = T193.fam(r, NAME)
        self.assertEqual((v['id'], v['script'], v['tested']), ('8cb946ac', 'vrsexsession', 'ps5'))
        self.assertEqual((v['records'], v['never'], v['timed'], v['free'], v['canReset']), (3, 2, 1, 0, True))
        self.assertEqual([(x['index'], x['variation'], x['category'], x['state']) for x in v['rows']],
                         [(11, 0, 1, 'never'), (12, 2, 1, 'timed'), (13, 4, 2, 'never')])
        self.assertIsNone(v['engagement'])                               # no FamilyEngagement entry for him here
        self.assertEqual(r['others'], {'families': 3, 'records': 5, 'never': 3})   # he is no longer counted there

    def test_listed_before_he_comes(self):
        v = T193.fam(E.read(save(T193.RECORDS)), NAME)
        self.assertEqual((v['records'], v['canReset']), (0, False))


class Apply(unittest.TestCase):
    def test_resets_his_never_ending_records_only(self):
        b = save()
        out, log = E.apply(b, PICK_VR)
        want = [0 if n == VR and e == NEVER else e for n, e, _, _ in RECORDS]
        self.assertEqual(expires(out), want)
        self.assertEqual(want[12], 51234)                                # a running cooldown keeps its time
        self.assertEqual([expires(out)[i] for i, r in enumerate(RECORDS) if r[0] == DUMP], [NEVER] * 6)   # not picked
        before, after = json.loads(fl.Save(b).text(E.SEC)), json.loads(fl.Save(out).text(E.SEC))
        before[fl.CODE][fl.key(E.SEC)][E.K_FC][E.K_EXPIRE]['$data'] = want
        self.assertEqual(before, after)                                  # names, variations, categories, engagement kept
        self.assertEqual(fl.Save(out).text(money.SEC_STAT), fl.Save(b).text(money.SEC_STAT))
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['family'], log[0]['from'], log[0]['to'], log[0]['label']),
                         ('8cb946ac', 2, 0, 'Street encounter reset: %s (experimental)' % NAME))
        self.assertEqual([(x['index'], x['variation'], x['category'], x['from'], x['to']) for x in log[0]['records']],
                         [(11, 0, 1, NEVER, 0), (13, 4, 2, NEVER, 0)])
        v = T193.fam(E.read(out), NAME)
        self.assertEqual((v['never'], v['timed'], v['free'], v['canReset']), (0, 1, 2, False))
        self.assertEqual(E.apply(out, PICK_VR), (out, []))               # a second run changes nothing

    def test_both_families(self):
        out, log = E.apply(save(), PICK_BOTH)
        want = [0 if n in (DUMP, VR) and e == NEVER else e for n, e, _, _ in RECORDS]
        self.assertEqual(expires(out), want)
        self.assertEqual([(x['family'], x['from']) for x in log], [('3a4319f1', 6), ('8cb946ac', 2)])
        self.assertEqual(E.read(out)['others'], {'families': 3, 'records': 5, 'never': 3})

    def test_through_savedit(self):
        out, log = savedit.apply(save(), {'completion': {'encounters': PICK_VR}})
        self.assertEqual(T193.fam(E.read(out), NAME)['never'], 0)
        self.assertTrue(any(x.get('step') == 'encounters' for x in log))

    def test_refusals(self):
        b = save()
        for c, code in (({'families': ['8cb946ac']}, 'experimental_off'),
                        ({'experimental': True, 'families': ['8cb946ac', 'dea69078']}, 'not_offered')):
            with self.subTest(c=c), self.assertRaises(fl.FeatureError) as e:
                E.apply(b, c)
            self.assertEqual(str(e.exception), code)


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
    EN = ['Experimental: tested by players on an Xbox and a PS5', NAME, '{0} can be reset',
          'Not known yet: whether his Dumpster K17 MCD comes again.',
          'Tested on a PS5 by a player with the VR guy at the Key Lento house: he came back on the second visit, and the player got the safe and its watch.']

    def test_each_family_says_where_it_was_tested(self):
        body = self.JS[self.JS.index('function encounterReset('):self.JS.index('const cp3Fold =')]
        self.assertIn("riskTag(f.tested === 'ps5' ? 'ps5Player' : 'xboxPlayer')", body)
        self.assertIn("<h3>Street encounters</h3>${riskTag('xboxPs5Players')}", body)
        self.assertIn('<span>${esc(f.name)}</span>', body)               # translated where it has a translation
        self.assertNotIn('Not tested on a PS5 yet', body)
        for s in self.EN[3:]:
            self.assertIn('<span>%s</span>' % s, body)
        self.assertIn("xboxPs5Players: `<span class=\"risk caution\">${sign('caution')}Experimental: tested by players on an Xbox and a PS5</span>`", self.JS)
        self.assertIn('Experimental: tested on a PS5 by a player', self.JS)   # ps5Player, already translated

    def test_translated_in_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in self.EN + ['Experimental: tested on a PS5 by a player']:
                with self.subTest(lang=f.stem, s=s[:40]):
                    self.assertTrue(d.get(s) and d[s] != s and '—' not in d[s])
                    self.assertEqual(sorted(re.findall(r'\{\d+\}', s)), sorted(re.findall(r'\{\d+\}', d[s])))
            self.assertIn('Key Lento', d[NAME], f.stem)                  # the place keeps the game's name

    def test_no_em_dash(self):
        self.assertFalse(any('—' in s for s in self.EN))


if __name__ == '__main__':
    unittest.main()
