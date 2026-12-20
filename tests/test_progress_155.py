"""1.55.0 progress edits, all experimental: heist prep (engine/heistprep.py: the bank and airport boards read only, and
the cell towers rigged in Hidden Charges, issue #123), radio tracks (engine/radio.py, board card gta-main-55) and phone
contacts (engine/phonecontacts.py). On copies (read only) of decrypted saves on this computer, skipped when they aren't
here; nothing from a save is kept in the repository.

Each write is checked by reading the result back: the edited list is the old one with exactly the change, every other
byte of the section and every other section stays as it was, and a second run changes nothing."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (puts engine on sys.path)

import featurelib as fl  # noqa: E402
import heistprep as HP  # noqa: E402
import phonecontacts as PC  # noqa: E402
import radio as RA  # noqa: E402
import savedit  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
GTA = '/home/helm/projects/gta-6-save'
BK = GTA + '/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC000%d/SARC000%d'
# the owner's playthrough: SARC0001 is The Cartel Heist under way with all three towers rigged; SARC0002 has the bank
# heist done; SARC0005 is late in the story
ACTIVE3, BANKDONE, LATE = BK % (1, 1), BK % (2, 2), BK % (5, 5)
EARLY = GTA + '/saves/SARC0000 (3)'           # the bank heist under way, before Hidden Charges
SAVES = [ACTIVE3, BANKDONE, LATE, EARLY, GTA + '/saves/SARC0001', GTA + '/saves/SARC0002', GTA + '/saves/SARC0005']
HERE = all(os.path.exists(p) for p in SAVES)


def _load(p):
    with open(p, 'rb') as f:
        return f.read()                          # a copy in memory: the file is never written


def _sec_diff(a, b):
    """The section hashes whose bytes differ between two files."""
    x, y = fl.Save(a), fl.Save(b)
    return {e[0] for e, s, t in zip(x.ents, x.secs, y.secs) if s != t}


def _drop_towers(b, ids):
    """A copy of b with the tower records of ids taken out of ScriptHeist (as if fewer towers were rigged)."""
    s = fl.Save(b)
    t = s.text(HP.SEC)
    _, recs, _ = HP._records(t)
    for h, u, (a, z), _ in sorted(recs, key=lambda r: -r[2][0]):
        if u in ids:
            if t[z:z + 1] == b',':
                t = t[:a] + t[z + 1:]
            else:
                t = t[:a - 1] + t[z:]
    s.set_text(HP.SEC, t)
    return s.build()


@unittest.skipUnless(HERE, 'the decrypted saves are not on this computer')
class Heists(unittest.TestCase):
    def test_board_readout(self):
        r = HP.read(_load(LATE))
        st = {h['key']: h for h in r['heists']}
        self.assertEqual((st['bank']['state'], st['airport']['state']), ('done', 'done'))
        self.assertTrue(st['bank']['finaleReady'] and st['airport']['finaleReady'])
        self.assertEqual(r['towers']['count'], 3)
        self.assertEqual([h['unknownUnlocks'] for h in r['heists']], [[], []])
        e = HP.read(_load(EARLY))
        st = {h['key']: h for h in e['heists']}
        self.assertEqual((st['bank']['state'], st['airport']['state']), ('active', 'not_started'))
        self.assertEqual((e['towers']['canRaise'], e['towers']['why']), (False, 'no_towers'))
        self.assertEqual([x['done'] for x in st['bank']['steps']], [True, False, True, False])

    def test_offered_only_before_the_finale_with_one_or_two_towers(self):
        self.assertEqual(HP.read(_load(ACTIVE3))['towers']['why'], 'all_towers')
        self.assertEqual(HP.read(_load(BANKDONE))['towers']['why'], 'heist_done')
        self.assertEqual(HP.read(_load(GTA + '/saves/SARC0002'))['towers']['why'], 'not_active')
        b = _load(BANKDONE)                       # three towers already: nothing to do, nothing refused
        self.assertEqual(HP.apply(b, {'towers': 3}), (b, []))
        for p in (GTA + '/saves/SARC0002', EARLY, _drop_towers(b, (0x7bac3874,))):
            with self.subTest(p=p if isinstance(p, str) else 'bank done, two towers'):
                with self.assertRaises(fl.FeatureError) as c:
                    HP.apply(_load(p) if isinstance(p, str) else p, {'towers': 3})
                self.assertEqual(str(c.exception), 'towers_not_now')

    def test_towers_raised_from_one_and_from_two(self):
        b = _load(ACTIVE3)
        for gone, start in (((0x69d514c6, 0x7bac3874), 1), ((0x7bac3874,), 2)):
            one = _drop_towers(b, gone)
            r = HP.read(one)['towers']
            self.assertEqual((r['count'], r['canRaise']), (start, True))
            for n in range(start + 1, 4):
                with self.subTest(start=start, n=n):
                    out, log = HP.apply(one, {'towers': n})
                    self.assertEqual(log[0]['to'], n)
                    self.assertEqual(HP.read(out)['towers']['count'], n)
                    self.assertEqual(_sec_diff(one, out), {HP.SEC})
                    self.assertEqual(HP.apply(out, {'towers': n}), (out, []))
            # three towers from one: the records match the game's own list byte for byte
            if start == 1:
                out, _ = HP.apply(one, {'towers': 3})
                self.assertEqual(fl.Save(out).text(HP.SEC), fl.Save(b).text(HP.SEC))

    def test_bad_requests(self):
        b = _load(ACTIVE3)
        for c in ({'towers': 0}, {'towers': 4}, {'towers': True}, {'towers': '3'}, {'other': 1}, []):
            with self.subTest(c=c):
                with self.assertRaises(fl.FeatureError):
                    HP.apply(b, c)

    def test_through_savedit(self):
        one = _drop_towers(_load(ACTIVE3), (0x69d514c6, 0x7bac3874))
        out, log = savedit.apply(one, {'completion': {'heistPrep': {'towers': 3}}})
        self.assertEqual(HP.read(out)['towers']['count'], 3)
        self.assertIn('heistPrep', savedit.COMPLETION_KEYS)
        self.assertNotIn('heistPrep', savedit.COMPLETION_PARTS)


@unittest.skipUnless(HERE, 'the decrypted saves are not on this computer')
class Radio(unittest.TestCase):
    def test_music_then_all(self):
        for p in SAVES:
            with self.subTest(p=p):
                b = _load(p)
                r = RA.read(b)
                _, rows = RA._rows(fl.Save(b).text(RA.SEC))
                out, log = RA.apply(b, {'unlock': 'music'})
                r2 = RA.read(out)
                self.assertEqual((r2['lockedMusic'], r2['lockedTalk'], r2['rows']), (0, r['lockedTalk'], r['rows']))
                _, rows2 = RA._rows(fl.Save(out).text(RA.SEC))
                self.assertEqual([x[:2] for x in rows2], [x[:2] for x in rows])
                self.assertTrue(all(x[2] or x[0] == RA.VCRR for x in rows2))
                self.assertEqual(_sec_diff(b, out), {RA.SEC} if r['lockedMusic'] else set())
                self.assertEqual(RA.apply(out, {'unlock': 'music'}), (out, []))
                every, _ = RA.apply(b, {'unlock': 'all'})
                self.assertEqual(RA.read(every)['lockedTalk'], 0)

    def test_the_game_flips_in_place(self):
        # SARC0004 -> SARC0005 of the playthrough: a row went from false to true where it stood
        a, b = RA._rows(fl.Save(_load(BK % (4, 4))).text(RA.SEC))[1], RA._rows(fl.Save(_load(LATE)).text(RA.SEC))[1]
        self.assertEqual([x[:2] for x in b[:len(a)]], [x[:2] for x in a])
        self.assertTrue(any(not x[2] and y[2] for x, y in zip(a, b)))

    def test_through_savedit(self):
        b = _load(LATE)
        out, _ = savedit.apply(b, {'world': {'radio': {'unlock': 'music'}}})
        self.assertEqual(RA.read(out)['lockedMusic'], 0)
        with self.assertRaises(savedit.SaveError):
            savedit.apply(b, {'world': {'radio': {'unlock': 'everything'}}})


@unittest.skipUnless(HERE, 'the decrypted saves are not on this computer')
class Contacts(unittest.TestCase):
    def test_restore_and_add(self):
        b = _load(BANKDONE)
        r = PC.read(b)
        names = {x['name'] for x in r['restore']}
        self.assertTrue({'Nicole', 'Fleeca bank manager'} <= names)
        self.assertIn('Giorgio', {x['name'] for x in r['add']})
        pick = {'restore': [x['id'] for x in r['restore']], 'add': [x['id'] for x in r['add']]}
        out, log = PC.apply(b, pick)
        r2 = PC.read(out)
        self.assertEqual((r2['restore'], r2['add']), ([], []))
        self.assertEqual(r2['contacts'], r['contacts'] + len(pick['add']))
        self.assertEqual(_sec_diff(b, out), {PC.SEC, PC.SEC_E})
        _, rows, _ = PC._contacts(fl.Save(out).text(PC.SEC))
        by = {x[0]: x for x in rows}
        self.assertEqual(by[0xd3d89735][1], [0x87435872, 0x1786051b])            # Nicole: Jason's and Lucia's phones
        self.assertEqual(by[0x0f450ed3][1:3], ([0x87435872, 0x1786051b], False))  # Giorgio, added
        _, er = PC._e_rows(fl.Save(out).text(PC.SEC_E))
        self.assertEqual([x[0] for x in er], sorted(x[0] for x in er))
        self.assertEqual(next(x for x in er if x[0] == 0x0f450ed3)[1:3], (1, 2))
        self.assertEqual(PC.apply(out, {}), (out, []))
        with self.assertRaises(fl.FeatureError) as c:
            PC.apply(out, {'add': ['0f450ed3']})
        self.assertEqual(str(c.exception), 'contact_not_offered')

    def test_the_game_appends_contacts_and_sorts_the_list(self):
        # SARC0004 -> SARC0005: five contacts appended, earlier rows where they were; e576e2f2 kept sorted
        a = PC._contacts(fl.Save(_load(BK % (4, 4))).text(PC.SEC))[1]
        b = PC._contacts(fl.Save(_load(LATE)).text(PC.SEC))[1]
        self.assertEqual([x[0] for x in b[:len(a)]], [x[0] for x in a])
        self.assertEqual(len(b) - len(a), 5)
        for p in SAVES:
            ks = [x[0] for x in PC._e_rows(fl.Save(_load(p)).text(PC.SEC_E))[1]]
            self.assertEqual(ks, sorted(ks))

    def test_refusals(self):
        b = _load(LATE)
        for c, code in (({'add': ['12345678']}, 'unknown_contact'), ({'add': ['not hex']}, 'bad_request'),
                        ({'add': ['01d27a98']}, 'contact_not_offered'), ({'restore': ['01d27a98']}, 'contact_not_offered'),
                        ({'add': ['0f450ed3', '0f450ed3']}, 'bad_request'), ({'x': []}, 'bad_request')):
            with self.subTest(c=c):
                with self.assertRaises(fl.FeatureError) as e:
                    PC.apply(b, c)
                self.assertEqual(str(e.exception), code)

    def test_never_offers_the_players(self):
        self.assertNotIn(0x072b3ff4, PC.CONTACTS)
        self.assertNotIn(0xd058819f, PC.CONTACTS)
        for cid, (name, code, _) in PC.CONTACTS.items():
            self.assertTrue(code and set(code) <= set(PC.SIMS), name)

    def test_through_savedit(self):
        b = _load(BANKDONE)
        out, log = savedit.apply(b, {'world': {'contacts': {'restore': ['d3d89735']}}})
        self.assertFalse(any(x['id'] == 'd3d89735' for x in PC.read(out)['restore']))


class Page(unittest.TestCase):
    def test_wired_in_and_translated(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for s in ('${radioPhoneGroup(s)}', 'heistPrep(s)', 'data-act="hp-towers"', 'data-act="ct-pick"', "data-what=\"radio\""):
            self.assertIn(s, js)
        app = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("'radio', 'contacts'", app)
        self.assertIn("('heistPrep', lambda: heistprep.read(b))", app)
        en = ['Heist prep', 'Radio tracks', 'Phone contacts', 'Radio and phone', 'Cell towers in Hidden Charges',
              'Rig all {0} towers', 'Rig {0} towers', 'Ready for the finale', 'Plan step {0}', 'Cell towers rigged: {0} of {1}',
              'Unlock locked music tracks ({0})', 'Taken off the phones by the story:', 'Add a contact this save doesn’t have ({0})']
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s) and d[s] != s and '—' not in d[s], (f.name, s))


if __name__ == '__main__':
    unittest.main()
