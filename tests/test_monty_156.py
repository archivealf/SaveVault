"""1.56.0 (GitHub #13, patriktokos' finding): Monty's intel, the heist prep Story fix (engine/heistprep.py). When Monty
dies in The Missing Link before he gives anything up, the save lacks the bank unlock fa0ce8b8 that the game otherwise
writes right after The Missing Link's d27a069b. The fix adds it there as one {cab3254f, fa0ce8b8} record, only while The
Cartel Heist is under way, after The Missing Link and before the finale, and only when it is missing.

Synthetic saves (built here) and, when they are on this computer, copies (read only, in memory) of decrypted
game-written saves: a save of the owner's playthrough and one of another playthrough, each with the record taken out
and put back (the result is the game's own file byte for byte), and the one game-written save we have without it
(DECRYPTED.zip, The Cartel Heist done there, so the fix isn't offered). Nothing from a save is kept in the repository.
Each write is read back, every other byte and section stays as it was, and a second run changes nothing."""
import json
import os
import pathlib
import sys
import unittest
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: E402  (puts engine on sys.path)

import featurelib as fl  # noqa: E402
import heistprep as HP  # noqa: E402
import savedit  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
GTA = '/home/helm/projects/gta-6-save'
BK = GTA + '/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC000%d/SARC000%d'
ACTIVE3, BANKDONE = BK % (1, 1), BK % (2, 2)      # the owner's playthrough: The Cartel Heist under way; done
EARLY = GTA + '/saves/SARC0000 (3)'               # the bank heist under way, before The Missing Link
OTHER = GTA + '/saves/SARC0001'                   # another playthrough, the bank heist done, with the intel
NO_INTEL_ZIP = (GTA + '/saves/DECRYPTED.zip', 'sdimg_SAVEDATASARC0000/SARC0000')   # without it, The Cartel Heist done
ACTIVE_ZIP = (GTA + '/saves/20261206-175125.zip', '20261206-175125/dec/sdimg_SAVEDATASARC0002/SARC0002')   # a third
HERE = all(os.path.exists(p) for p in (ACTIVE3, BANKDONE, EARLY, OTHER))

BANK, ML, INTEL = 0xcab3254f, 0xd27a069b, 0xfa0ce8b8
# The Cartel Heist under way with the bank unlocks of a game-written save (the owner's, all three towers), less the intel
BANK_UNLOCKS = [0x7835c38e, 0xa36b473f, 0x8cafa4ca, 0x82a7d7b1, 0x730dab74, 0xf452267f, ML, 0x18b477ff, 0x9005659c]
TOWER_PAIRS = [(h, x) for x in (0x57837023, 0x69d514c6, 0x7bac3874) for h in (0, BANK)]
OTHER_SEC = 0x0635cbd9


def _load(p):
    with open(p, 'rb') as f:
        return f.read()                           # a copy in memory: the file is never written


def _from_zip(z, name):
    with zipfile.ZipFile(z) as f:
        return f.read(name)                       # read in memory, nothing extracted


def _heist_text(recs, active=(BANK,), keys=('$0x6af8802a', '$0x7f8ac802')):
    def rec(h, u):
        v = {'$0x6af8802a': h, '$0x7f8ac802': u}
        return '{' + ','.join('"%s":{"$data":"0x%08x"}' % (k, v[k]) for k in keys) + '}'
    lst = ','.join(rec(h, u) for h, u in recs) or rec(0, 0)
    act = ','.join('{"$0xe30a73b2":{"$data":"0x%08x"}}' % a for a in active)
    return ('{"$0x24d043f2":{"$0xe9bcf3c7":{"$0x45a134ec":{"$0x13d56f77":[%s],"$0xa68c48d1":[%s],'
            '"$0x0be2a3c2":[{"$0xe30a73b2":{"$data":"0x88a512ae"}}]}}}}' % (lst, act)).encode()


def _save(recs, active=(BANK,), keys=('$0x6af8802a', '$0x7f8ac802')):
    other = synth.code_section(OTHER_SEC, {'$0x11111111': [1, 2, 3]})
    return synth.container([(OTHER_SEC, other), (HP.SEC, _heist_text(recs, active, keys))])


def _pairs(b):
    return [(h, u) for h, u, _, _ in HP._records(fl.Save(b).text(HP.SEC))[1]]


def _sec_diff(a, b):
    x, y = fl.Save(a), fl.Save(b)
    return {e[0] for e, s, t in zip(x.ents, x.secs, y.secs) if s != t}


def _drop(b, unlock):
    """A copy of b with the record {cab3254f, unlock} taken out of ScriptHeist (as if Monty had died early)."""
    s = fl.Save(b)
    t = s.text(HP.SEC)
    for h, u, (a, z), _ in HP._records(t)[1]:
        if (h, u) == (BANK, unlock):
            t = t[:a] + t[z + 1:] if t[z:z + 1] == b',' else t[:a - 1] + t[z:]
            break
    else:
        raise AssertionError('no such record')
    s.set_text(HP.SEC, t)
    return s.build()


NO_INTEL = [(BANK, u) for u in BANK_UNLOCKS] + TOWER_PAIRS


class Synthetic(unittest.TestCase):
    def test_offered_and_added_right_after_the_missing_link(self):
        b = _save(NO_INTEL)
        r = HP.read(b)['intel']
        self.assertEqual(r, {'have': False, 'canAdd': True, 'why': None})
        out, log = HP.apply(b, {'intel': True})
        want = list(NO_INTEL)
        want.insert(want.index((BANK, ML)) + 1, (BANK, INTEL))
        self.assertEqual(_pairs(out), want)
        self.assertEqual(log, [{'what': 'heist_intel', 'label': "Monty's intel (The Cartel Heist)", 'from': 'missing',
                                'to': 'recorded', 'added': ['fa0ce8b8']}])
        self.assertEqual(HP.read(out)['intel'], {'have': True, 'canAdd': False, 'why': 'has_intel'})
        # the record is written as the game writes it, right after d27a069b's, and nothing else moves
        t0, t1 = fl.Save(b).text(HP.SEC), fl.Save(out).text(HP.SEC)
        ml = b'{"$0x6af8802a":{"$data":"0xcab3254f"},"$0x7f8ac802":{"$data":"0xd27a069b"}}'
        new = b',{"$0x6af8802a":{"$data":"0xcab3254f"},"$0x7f8ac802":{"$data":"0xfa0ce8b8"}}'
        self.assertEqual(t1, t0.replace(ml, ml + new))
        self.assertEqual(_sec_diff(b, out), {HP.SEC})
        # twice changes nothing
        self.assertEqual(HP.apply(out, {'intel': True}), (out, []))
        # the towers and the board readout are as they were
        self.assertEqual(HP.read(out)['towers'], HP.read(b)['towers'])
        self.assertEqual(HP.read(out)['heists'][0]['steps'], HP.read(b)['heists'][0]['steps'])

    def test_the_save_key_order_is_kept(self):
        keys = ('$0x7f8ac802', '$0x6af8802a')
        b = _save(NO_INTEL, keys=keys)
        out, _ = HP.apply(b, {'intel': True})
        self.assertIn(b'{"$0x7f8ac802":{"$data":"0xd27a069b"},"$0x6af8802a":{"$data":"0xcab3254f"}},'
                      b'{"$0x7f8ac802":{"$data":"0xfa0ce8b8"},"$0x6af8802a":{"$data":"0xcab3254f"}}',
                      fl.Save(out).text(HP.SEC))

    def test_with_the_towers_in_one_edit(self):
        one_tower = [(BANK, u) for u in BANK_UNLOCKS] + [(0, 0x57837023), (BANK, 0x57837023)]
        b = _save(one_tower)
        out, log = HP.apply(b, {'intel': True, 'towers': 3})
        self.assertEqual([x['what'] for x in log], ['heist_intel', 'heist_towers'])
        r = HP.read(out)
        self.assertEqual((r['intel']['have'], r['towers']['count']), (True, 3))
        self.assertEqual(HP.apply(out, {'intel': True, 'towers': 3}), (out, []))

    def test_only_while_the_heist_is_under_way_after_the_missing_link(self):
        cases = {'heist_done': _save(NO_INTEL + [(BANK, 0x52635a90), (BANK, HP.COMPLETE)], active=(0,)),
                 'not_active': _save(NO_INTEL, active=(0,)),
                 'no_missing_link': _save([(BANK, 0x7835c38e), (BANK, 0x8cafa4ca), (BANK, 0x82a7d7b1)]),
                 'out_of_step': _save(NO_INTEL + [(0, INTEL)])}
        for why, b in cases.items():
            with self.subTest(why=why):
                self.assertEqual(HP.read(b)['intel'], {'have': False, 'canAdd': False, 'why': why})
                with self.assertRaises(fl.FeatureError) as c:
                    HP.apply(b, {'intel': True})
                self.assertEqual((str(c.exception), c.exception.detail), ('intel_not_now', why))
        # the airport heist under way: not the bank's
        b = _save(NO_INTEL, active=(0xcd6c768e,))
        self.assertEqual(HP.read(b)['intel']['why'], 'not_active')

    def test_a_save_with_the_intel_is_left_as_it_is(self):
        have = list(NO_INTEL)
        have.insert(have.index((BANK, ML)) + 1, (BANK, INTEL))
        for active, extra in (((BANK,), []), ((0,), [(BANK, 0x52635a90), (BANK, HP.COMPLETE)])):
            b = _save(have + extra, active=active)
            self.assertEqual(HP.read(b)['intel'], {'have': True, 'canAdd': False, 'why': 'has_intel'})
            self.assertEqual(HP.apply(b, {'intel': True}), (b, []))
        b = _save(NO_INTEL)
        for c in ({'intel': False}, {'intel': None}, {}):
            self.assertEqual(HP.apply(b, c), (b, []))

    def test_bad_requests(self):
        b = _save(NO_INTEL)
        for c in ({'intel': 1}, {'intel': 'yes'}, {'intel': [True]}, {'monty': True}, {'intel': True, 'towers': 9}, []):
            with self.subTest(c=c):
                with self.assertRaises(fl.FeatureError) as e:
                    HP.apply(b, c)
                self.assertEqual(str(e.exception), 'bad_request')

    def test_a_layout_it_doesnt_know_is_refused(self):
        b = _save([(BANK, ML)] + NO_INTEL[1:])            # d27a069b twice
        with self.assertRaises(fl.FeatureError) as c:
            HP.apply(b, {'intel': True})
        self.assertEqual(str(c.exception), 'layout_changed')

    def test_through_savedit(self):
        b = _save(NO_INTEL)
        out, log = savedit.apply(b, {'completion': {'heistPrep': {'intel': True}}})
        self.assertTrue(HP.read(out)['intel']['have'])
        self.assertTrue(any(x.get('step') == 'heist_intel' for x in log))
        self.assertEqual(_sec_diff(b, out), {HP.SEC})


@unittest.skipUnless(HERE, 'the decrypted saves are not on this computer')
class RealSaves(unittest.TestCase):
    def test_read(self):
        self.assertEqual(HP.read(_load(ACTIVE3))['intel'], {'have': True, 'canAdd': False, 'why': 'has_intel'})
        self.assertEqual(HP.read(_load(BANKDONE))['intel'], {'have': True, 'canAdd': False, 'why': 'has_intel'})
        self.assertEqual(HP.read(_load(OTHER))['intel'], {'have': True, 'canAdd': False, 'why': 'has_intel'})
        self.assertEqual(HP.read(_load(EARLY))['intel'], {'have': False, 'canAdd': False, 'why': 'no_missing_link'})

    def test_round_trip_is_the_games_own_file(self):
        """Take the intel out of a game-written save with The Cartel Heist under way, then add it back: the result is the
        game's own file byte for byte."""
        saves = [('owner', _load(ACTIVE3))]
        if os.path.exists(ACTIVE_ZIP[0]):
            saves.append(('another playthrough', _from_zip(*ACTIVE_ZIP)))
        for name, b in saves:
            with self.subTest(save=name):
                lacking = _drop(b, INTEL)
                self.assertEqual(HP.read(lacking)['intel'], {'have': False, 'canAdd': True, 'why': None})
                out, log = HP.apply(lacking, {'intel': True})
                self.assertEqual([x['what'] for x in log], ['heist_intel'])
                self.assertEqual(_sec_diff(lacking, out), {HP.SEC})
                self.assertEqual(out, b)
                self.assertEqual(HP.apply(out, {'intel': True}), (out, []))
                # and the same through the save path
                out2, _ = savedit.apply(lacking, {'completion': {'heistPrep': {'intel': True}}})
                self.assertEqual(fl.Save(out2).text(HP.SEC), fl.Save(b).text(HP.SEC))

    def test_done_or_early_saves_are_refused(self):
        for p, why in ((BANKDONE, None), (EARLY, 'no_missing_link')):
            b = _load(p)
            if why is None:
                self.assertEqual(HP.apply(b, {'intel': True}), (b, []))     # has it: nothing to do
            else:
                with self.assertRaises(fl.FeatureError) as c:
                    HP.apply(b, {'intel': True})
                self.assertEqual(c.exception.detail, why)
        # the done heist with the intel taken out: too late
        with self.assertRaises(fl.FeatureError) as c:
            HP.apply(_drop(_load(BANKDONE), INTEL), {'intel': True})
        self.assertEqual(c.exception.detail, 'heist_done')

    @unittest.skipUnless(os.path.exists(NO_INTEL_ZIP[0]), 'DECRYPTED.zip is not on this computer')
    def test_the_game_written_save_without_the_intel(self):
        """DECRYPTED.zip: The Missing Link and The Cartel Heist done, fa0ce8b8 missing and every other bank unlock in the
        game's order. Read as such; the fix isn't offered (the heist is done) and the save is left as it is."""
        b = _from_zip(*NO_INTEL_ZIP)
        pairs = [u for h, u in _pairs(b) if h == BANK]
        self.assertIn(ML, pairs)
        self.assertNotIn(INTEL, pairs)
        self.assertEqual(pairs[pairs.index(ML) + 1], 0x18b477ff)
        self.assertEqual(HP.read(b)['intel'], {'have': False, 'canAdd': False, 'why': 'heist_done'})
        with self.assertRaises(fl.FeatureError) as c:
            HP.apply(b, {'intel': True})
        self.assertEqual((str(c.exception), c.exception.detail), ('intel_not_now', 'heist_done'))


class Page(unittest.TestCase):
    EN = ['Monty’s intel (vault time)', 'Story fix for The Missing Link.',
          'If Monty died before he answered Raul’s questions, the save has no record of his intel, and The Cartel Heist plays without it: the crew has to guess which lockboxes to open.',
          'Adds his intel the way the game records it, right after The Missing Link.',
          'Whether it also gives the vault its extra time isn’t known yet.', 'This save already has Monty’s intel.',
          'His intel only matters before its finale.', 'Monty’s intel can only be added after The Missing Link and before the finale.',
          'The Missing Link isn’t done yet in this save.',
          'Play it first: if Monty answers all of Raul’s questions, the game records his intel itself.',
          'This save’s record of Monty’s intel isn’t laid out the way the game writes it, so it’s left alone.',
          'Add Monty’s intel', 'Monty’s intel will be added.', 'After loading the save: start The Cartel Heist.', 'Keep a copy of the save without the fix.',
          'What it changes: one heist unlock, fa0ce8b8, under the bank heist, right after The Missing Link’s own (d27a069b).',
          'Nothing else in the save changes.', 'Monty’s intel can be added in this save', 'Cell towers and Monty’s intel can be added in this save',
          'Monty’s intel can only be added while The Cartel Heist is under way, after The Missing Link and before the finale.',
          # already there from earlier releases, used again
          'Only before the finale.', 'Experimental: not tested on a PS5, so keep a backup of your save.', 'Save edits to apply it.',
          'This save is left as it is.', 'The Cartel Heist is already done in this save.', 'The bank heist isn’t under way in this save.']

    def test_wired_in(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for s in ('data-act="hp-intel"', '${heistIntel(s, C, exp)}', "a === 'hp-intel'", 'save_intel_not_now:',
                  "(c?.heistPrep?.intel ? 1 : 0)", 'HP_INTEL_WHY'):
            self.assertIn(s, js)
        src = (ROOT / 'engine' / 'heistprep.py').read_text(encoding='utf-8')
        self.assertIn("raise fl.FeatureError('intel_not_now', detail=why)", src)

    def test_every_text_in_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in self.EN:
                with self.subTest(lang=f.stem, s=s):
                    self.assertTrue(d.get(s) and d[s] != s, 'missing')
                    self.assertNotIn('—', d[s])
                    if 'fa0ce8b8' in s:
                        self.assertIn('fa0ce8b8', d[s])
                        self.assertIn('d27a069b', d[s])


if __name__ == '__main__':
    unittest.main()
