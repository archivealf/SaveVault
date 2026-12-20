"""Street encounters that won't come back (engine/encounters.py, 1.58.0, GitHub #193): AnthonyDB90 brought the Dumpster
Lawyer back on an Xbox by setting the ExpireTimes of his six FamilyCooldowns records from 4294967295 to 0, deleting
nothing and leaving FamilyEngagement alone. The option does exactly that, per family, under Completion > Experiments.

The synthetic tests run anywhere (no save data). The game-written checks read copies (in memory) of the owner's
playthrough saves on the development machine and are skipped where they aren't."""
import json
import os
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: E402  (puts engine on sys.path)

import encounters as E  # noqa: E402
import featurelib as fl  # noqa: E402
import money  # noqa: E402
import savedit  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
FEAT = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
NEVER = 4294967295
DUMP = 977476081                       # 0x3a4319f1, dumpsterped
CLERK = 0xdea69078                     # nervousclerk
VEHINF = 0x7e32d3bd                    # vehicleinfluencer
UNNAMED = 0x12345678
# (family, ExpireTimes, VariationIndices, Categories): the reporter's six Dumpster Lawyer records (variations 0 to 2 by
# categories 1 and 2) among other families: one with a known script name blocked for good, one on a running cooldown
# and one with no known name (1.58.0 offers none of them, only counts them)
RECORDS = [(CLERK, NEVER, 0, 1), (DUMP, NEVER, 0, 1), (DUMP, NEVER, 0, 2), (VEHINF, 95214, 0, 1), (DUMP, NEVER, 1, 1),
           (UNNAMED, NEVER, 0, 2), (DUMP, NEVER, 1, 2), (DUMP, NEVER, 2, 1), (CLERK, NEVER, 0, 2), (DUMP, NEVER, 2, 2),
           (VEHINF, 0, 0, 2)]


def arr(kind, xs):
    return {'$content': kind, '$data': list(xs)}


def cooldowns(records=RECORDS, engagement=True):
    p = {fl.key(0xc7328abf): {fl.key(0x98874c72): arr('int_array', [443564920]), E.K_EXPIRE: arr('int_array', [2944576])},
         E.K_FC: {E.K_NAMES: arr('int_array', [r[0] for r in records]), E.K_EXPIRE: arr('int_array', [r[1] for r in records]),
                  E.K_VAR: arr('char_array', [r[2] for r in records]), E.K_CAT: arr('char_array', [r[3] for r in records])}}
    if engagement:
        p[E.K_FE] = {E.K_NAMES: arr('int_array', [DUMP, CLERK]), E.K_ATTRACT: arr('char_array', [8, 1]),
                     E.K_ENGAGE: arr('char_array', [4, 1]), E.K_EXHAUST: arr('char_array', [4, 1])}
    p['$0x948aee30'] = arr('int64_array', [16810947524643733538])
    return synth.code_section(E.SEC, p)


def save(records=RECORDS, engagement=True):
    return synth.container([(money.SEC_STAT, synth.stats_section([('int32', 'completionstate', 'x', fl.STORY, 1)])),
                            (E.SEC, cooldowns(records, engagement))])


PICK = {'experimental': True, 'families': ['3a4319f1']}


def fam(r, name):
    return next(f for f in r['families'] if f['name'] == name)


class Read(unittest.TestCase):
    def test_preview(self):
        r = E.read(save())
        self.assertNotIn('problem', r)
        self.assertEqual(r['records'], 11)
        d = fam(r, 'Dumpster Lawyer')
        self.assertEqual((d['id'], d['script'], d['tested']), ('3a4319f1', 'dumpsterped', 'xbox'))
        self.assertEqual((d['records'], d['never'], d['timed'], d['free'], d['canReset']), (6, 6, 0, 0, True))
        self.assertEqual([(x['index'], x['variation'], x['category'], x['state']) for x in d['rows']],
                         [(1, 0, 1, 'never'), (2, 0, 2, 'never'), (4, 1, 1, 'never'), (6, 1, 2, 'never'), (7, 2, 1, 'never'), (9, 2, 2, 'never')])
        self.assertEqual(d['engagement'], {'attract': 8, 'engage': 4, 'exhaust': 4})
        self.assertEqual([f['id'] for f in r['families']], ['3a4319f1', '8cb946ac'])   # the tested ones only (1.61.0: + the VR guy, #412)
        self.assertEqual(r['others'], {'families': 3, 'records': 5, 'never': 3})   # counted, never named or offered
        self.assertNotIn('nervousclerk', json.dumps(r))
        self.assertNotIn('unnamed', r)

    def test_dumpster_lawyer_listed_before_he_comes(self):
        r = E.read(save([(CLERK, NEVER, 0, 1)], engagement=False))
        d = fam(r, 'Dumpster Lawyer')
        self.assertEqual((d['records'], d['canReset'], d['engagement']), (0, False, None))
        self.assertEqual([f['name'] for f in r['families']], ['Dumpster Lawyer', 'The VR guy (Key Lento)'])
        self.assertEqual(r['others'], {'families': 1, 'records': 1, 'never': 1})

    def test_layout_changed(self):
        bad = synth.container([(E.SEC, synth.code_section(E.SEC, {E.K_FC: {E.K_NAMES: arr('int_array', [DUMP]),
                                                                            E.K_EXPIRE: arr('int_array', [])}}))])
        self.assertEqual(E.read(bad)['problem'], 'layout_changed')
        with self.assertRaises(fl.FeatureError) as e:
            E.apply(bad, PICK)
        self.assertEqual(str(e.exception), 'layout_changed')

    def test_only_the_tested_families_are_offered(self):
        self.assertEqual(E.FAMILIES[DUMP], ('dumpsterped', 'Dumpster Lawyer', 'xbox'))
        self.assertEqual(set(E.FAMILIES), {DUMP, 0x8cb946ac})              # + the VR guy (1.61.0, #412)
        self.assertEqual(money.joaat('dumpsterped'), DUMP)


class Apply(unittest.TestCase):
    def test_resets_the_six_and_nothing_else(self):
        b = save()
        out, log = E.apply(b, PICK)
        before = json.loads(fl.Save(b).text(E.SEC))
        after = json.loads(fl.Save(out).text(E.SEC))
        fc0, fc1 = before[fl.CODE][fl.key(E.SEC)][E.K_FC], after[fl.CODE][fl.key(E.SEC)][E.K_FC]
        want = [0 if n == DUMP else e for n, e, _, _ in RECORDS]
        self.assertEqual(fc1[E.K_EXPIRE]['$data'], want)
        fc0[E.K_EXPIRE]['$data'] = want
        self.assertEqual(before, after)                                   # names, variations, categories, engagement kept
        self.assertEqual(fl.Save(out).text(money.SEC_STAT), fl.Save(b).text(money.SEC_STAT))
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['what'], log[0]['family'], log[0]['from'], log[0]['to']), ('encounters', '3a4319f1', 6, 0))
        self.assertEqual([(x['index'], x['variation'], x['category'], x['from'], x['to']) for x in log[0]['records']],
                         [(1, 0, 1, NEVER, 0), (2, 0, 2, NEVER, 0), (4, 1, 1, NEVER, 0), (6, 1, 2, NEVER, 0), (7, 2, 1, NEVER, 0), (9, 2, 2, NEVER, 0)])
        d = fam(E.read(out), 'Dumpster Lawyer')
        self.assertEqual((d['records'], d['never'], d['free'], d['canReset']), (6, 0, 6, False))
        self.assertEqual(E.apply(out, PICK), (out, []))                   # a second run changes nothing

    def test_only_the_expire_tokens_change(self):
        b = save()
        out, _ = E.apply(b, PICK)
        t0, t1 = fl.Save(b).text(E.SEC), fl.Save(out).text(E.SEC)
        self.assertEqual(t1, t0.replace(b'"$0x3fe7456c":{"$content":"int_array","$data":[4294967295,4294967295,4294967295,95214,4294967295,4294967295,4294967295,4294967295,4294967295,4294967295,0]}',
                                        b'"$0x3fe7456c":{"$content":"int_array","$data":[4294967295,0,0,95214,0,4294967295,0,0,4294967295,0,0]}'))

    def test_other_families_untouched(self):
        out, _ = E.apply(save(), PICK)
        ex = json.loads(fl.Save(out).text(E.SEC))[fl.CODE][fl.key(E.SEC)][E.K_FC][E.K_EXPIRE]['$data']
        self.assertEqual([ex[i] for i in (0, 3, 5, 8, 10)], [NEVER, 95214, NEVER, NEVER, 0])   # blocked or running, as they were
        self.assertEqual(E.read(out)['others'], {'families': 3, 'records': 5, 'never': 3})

    def test_through_savedit(self):
        b = save()
        out, log = savedit.apply(b, {'completion': {'encounters': PICK}})
        self.assertEqual(fam(E.read(out), 'Dumpster Lawyer')['never'], 0)
        self.assertTrue(any(x.get('step') == 'encounters' for x in log))
        self.assertIn('encounters', savedit.COMPLETION_KEYS)
        self.assertNotIn('encounters', savedit.COMPLETION_PARTS)          # no 100% line

    def test_refusals(self):
        b = save()
        for c, code in (({'families': ['3a4319f1']}, 'experimental_off'), ({'experimental': True, 'families': '3a4319f1'}, 'bad_request'),
                        ({'experimental': True, 'families': ['zz']}, 'bad_request'), ({'experimental': True, 'other': 1}, 'bad_request'),
                        ({'experimental': True, 'families': ['12345678']}, 'not_offered'),
                        ({'experimental': True, 'families': ['dea69078']}, 'not_offered'),       # named but untested
                        ({'experimental': True, 'families': ['3a4319f1', '7e32d3bd']}, 'not_offered'), ('all', 'bad_request')):
            with self.subTest(c=c), self.assertRaises(fl.FeatureError) as e:
                E.apply(b, c)
            self.assertEqual(str(e.exception), code)
        self.assertEqual(E.apply(b, None), (b, []))
        self.assertEqual(E.apply(b, {'experimental': True, 'families': []}), (b, []))


@unittest.skipUnless(os.path.isfile(FEAT + 'A6b'), 'playthrough A is not on this computer')
class GameWritten(unittest.TestCase):
    def test_the_lawyer_in_a_game_written_save(self):
        with open(FEAT + 'A6b', 'rb') as f:
            b = f.read()                     # a copy in memory: the file is never written
        d = fam(E.read(b), 'Dumpster Lawyer')
        self.assertEqual((d['records'], d['never']), (2, 2))
        out, log = E.apply(b, PICK)
        self.assertEqual(log[0]['from'], 2)
        s0, s1 = fl.Save(b), fl.Save(out)
        self.assertEqual([x for i, x in enumerate(s0.secs) if i != s0.index(E.SEC)],
                         [x for i, x in enumerate(s1.secs) if i != s1.index(E.SEC)])


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
    EN = ['Street encounters', 'Experimental: tested on an Xbox by a player', 'Reset the cooldowns that never end',
          'Will be reset. Save edits to apply it.', 'Nothing to reset: it can come back on its own.',
          'No records of it in this save yet: it hasn’t come up, so there is nothing to reset.',
          'Records in this save: {0}. Never ending: {1}. Running out on their own: {2}. Free: {3}.',
          'Some street encounters, like the Dumpster Lawyer, stop coming once you’ve played them: the game gives each of their records a cooldown that never ends.',
          'This clears those cooldowns, so the game can start the encounter again. No record is deleted, a cooldown that runs out on its own is left as it is, and how often you’ve met the encounter stays the same.',
          'Tested on an Xbox by a player with the Dumpster Lawyer: he came up again at a dumpster, and hiding in his dumpster worked again.',
          'Not known yet: whether his Dumpster K17 MCD comes again.',
          'Other encounter families in this save: {0}. Their records: {1}, never ending: {2}. They aren’t offered, because none of them is tested yet.',
          'Nothing to reset in this save', '1 can be reset', 'Street encounter reset: {0} (experimental)']
    GONE = ['The other encounters are listed by their names in the game’s scripts, and none of them is tested.',
            '1 more kind of encounter in this save has no known name, so it isn’t offered.',
            '{0} more kinds of encounter in this save have no known name, so they aren’t offered.',
            'Not known yet: whether his Dumpster K17 MCD comes again. Not tested on a PS5 yet.']   # 1.61.0: tested on a PS5 (#412)

    def test_wired_in(self):
        js = self.JS
        for s in ("cp3Fold('compEncounters'", 'data-act="enc-pick"', "if (a === 'enc-pick')", "d.encounters = {experimental: true, families: fams}",
                  "'completion.encounters': 'Street encounters'", "if (!b.checked && draftOf(S.slot).completion.encounters)",
                  "k !== 'encounters'", 'ecCount(c)', '<summary>Show details</summary><pre data-no-i18n>'):
            self.assertIn(s, js)
        exp = js[js.index('function cp3Exp('):js.index('function panelCompletion(')]
        self.assertIn("'Street encounters'", exp)                        # under Completion > Experiments
        body = js[js.index('function encounterReset('):js.index('const cp3Fold =')]
        self.assertIn('Other encounter families in this save: ${nf.format(o.families)}.', body)   # counted, no names
        self.assertNotIn("riskTag('caution')", body)
        for s in self.GONE[:2]:
            self.assertNotIn(s, js)
        self.assertNotIn('more kinds of encounter', js)
        self.assertIn("ecOk === 1 ? '1 can be reset' : `${nf.format(ecOk)} can be reset`", js)   # two families since 1.61.0
        app = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("('encounters', lambda: encounters.read(b))", app)

    def test_translated_in_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in self.EN:
                with self.subTest(lang=f.stem, s=s[:40]):
                    self.assertTrue(d.get(s) and d[s] != s and '\u2014' not in d[s])
                    self.assertEqual(sorted(re.findall(r'\{\d+\}', s)), sorted(re.findall(r'\{\d+\}', d[s])))
            for s in self.GONE:
                self.assertNotIn(s, d, f.stem)

    def test_no_em_dash(self):
        self.assertFalse(any('\u2014' in s for s in self.EN))
        self.assertNotIn('\u2014', (ROOT / 'engine' / 'encounters.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
