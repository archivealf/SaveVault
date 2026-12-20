"""Earlier clothing edits that aren't on the PS5 (engine/wardrobecheck.py, app.wardrobe_check; 1.52.0, scaryie's
"wardrobe not loading in any saves" on Discord): the clothes an earlier download's saved edit added are looked for in
every save of a new download, and the page is told when no save has them ('missing') or another save does
('elsewhere'). On test_outfits' small synthetic save; no GarlicSaves, no PS5."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import synth  # noqa: F401  (puts engine on sys.path)
import app
import items
import savedit
import test_outfits as T
import wardrobecheck as W

CONSOLE = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}
UID = '1234567890'
MANUAL, AUTO = 'sdimg_SAVEDATASARC0009', 'sdimg_sce_sdmemory'


class Module(unittest.TestCase):
    def setUp(self):
        self.orig = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        self.choice = items.clothing_choice()
        self.edited, _ = savedit.apply(self.orig, {'items': self.choice})
        self.earlier = {'file': MANUAL, 'download': '20261205-220000', 'garments': W.added({'items': self.choice})}

    def test_added_is_clothing_only(self):
        g = W.added({'items': {'add': [{'owner': 'lucia', 'item': items.clothing_ids('lucia')[0]},
                                       {'owner': 'jason', 'item': 'zz'}, {'owner': 'nobody', 'item': '00000000'}]},
                     'money': []})
        self.assertEqual(W.total(g), 1)
        self.assertEqual(W.total(W.added(None)), 0)
        self.assertEqual(W.total(W.added({'items': 'all'})), 0)
        self.assertGreater(W.total(self.earlier['garments']), 1000)

    def test_missing(self):        # the PS5 sent back only saves without the clothes: scaryie's case
        r = W.check(self.earlier, [(MANUAL, self.orig), (AUTO, lambda: self.orig)])
        self.assertEqual((r['status'], r['file'], r['holding']), ('missing', MANUAL, []))

    def test_present(self):
        r = W.check(self.earlier, [(MANUAL, self.edited), (AUTO, self.orig)])
        self.assertEqual((r['status'], r['holding']), ('present', [MANUAL]))

    def test_elsewhere(self):       # the edit is on the PS5, in another slot than the one edited
        r = W.check(self.earlier, [(MANUAL, self.orig), (AUTO, self.edited)])
        self.assertEqual((r['status'], r['holding']), ('elsewhere', [AUTO]))

    def test_a_few_dropped_still_count(self):
        g = {w: set(v) for w, v in self.earlier['garments'].items()}
        g['lucia'] |= {0x0badf00d}                     # one the save never got: under 10 % of what was added
        r = W.check(dict(self.earlier, garments=g), [(MANUAL, self.edited)])
        self.assertEqual(r['status'], 'present')

    def test_nothing_to_check(self):
        self.assertIsNone(W.check(None, [(MANUAL, self.orig)])['status'])
        few = {'lucia': set(list(self.earlier['garments']['lucia'])[:W.MIN_GARMENTS - 1]), 'jason': set()}
        self.assertIsNone(W.check(dict(self.earlier, garments=few), [(MANUAL, self.orig)])['status'])

    def test_unreadable_save_makes_a_missing_result_inconclusive(self):
        r = W.check(self.earlier, [(MANUAL, b'JSAV not a save')])
        self.assertEqual(r['status'], 'unchecked')

    def test_skipped_save_makes_a_missing_result_inconclusive(self):
        r = W.check(self.earlier, [(MANUAL, self.orig)], incomplete=True)
        self.assertEqual(r['status'], 'unchecked')
        r = W.check(self.earlier, [(MANUAL, self.edited)], incomplete=True)
        self.assertEqual(r['status'], 'present')


def download(root, name, saves, edits=None, edited=None):
    """A download folder as app.py keeps it: orig/, dec/<image>/<inner>, lib/Saves/<uid>/, mod/<image>.edits.json and
    the edited copy mod/<image>/<inner>."""
    sess = root / 'consoles' / CONSOLE['hostId'] / 'sessions' / name
    (sess / 'orig').mkdir(parents=True)
    (sess / 'lib' / 'Saves' / UID).mkdir(parents=True)
    slots = []
    for image, data in saves.items():
        d = sess / 'dec' / image
        d.mkdir(parents=True)
        inner = 'memory.dat' if image == AUTO else image.replace('sdimg_SAVEDATA', '')
        (d / inner).write_bytes(data)
        slots.append({'file': image, 'dir': str(d), 'inner': inner})
    for image, e in (edits or {}).items():
        (sess / 'mod').mkdir(exist_ok=True)
        (sess / 'mod' / (image + app.SAVED_EDITS[0])).write_text(json.dumps(e), 'utf-8')
    for image, data in (edited or {}).items():
        (sess / 'mod' / image).mkdir(parents=True)
        (sess / 'mod' / image / ('memory.dat' if image == AUTO else image.replace('sdimg_SAVEDATA', ''))).write_bytes(data)
    return sess, slots


class App(unittest.TestCase):
    def setUp(self):
        self.orig = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        self.edits = {'items': items.clothing_choice()}
        self.edited, _ = savedit.apply(self.orig, self.edits)

    def run_check(self, root, sess, slots, uid=UID):
        app.CACHE.clear()
        with patch.object(app, 'DATA', root), patch.dict(app.STATE, {
                'session': str(sess), 'slots': slots, 'localEdit': False, 'selectionId': 'sel', 'console': CONSOLE,
                'user': {'id': uid}}):
            return app.wardrobe_check()

    def test_earlier_edit_missing_from_new_download(self):
        with TemporaryDirectory() as t:
            root = Path(t)
            download(root, '20261205-220000', {MANUAL: self.orig, AUTO: self.orig}, {MANUAL: self.edits})
            sess, slots = download(root, '20261206-010000', {MANUAL: self.orig, AUTO: self.orig})
            r = self.run_check(root, sess, slots)
            self.assertEqual((r['status'], r['file'], r['download']), ('missing', MANUAL, '20261205-220000'))

    def test_edit_landed(self):
        with TemporaryDirectory() as t:
            root = Path(t)
            download(root, '20261205-220000', {MANUAL: self.orig}, {MANUAL: self.edits}, {MANUAL: self.edited})
            sess, slots = download(root, '20261206-010000', {MANUAL: self.edited, AUTO: self.edited})
            self.assertEqual(self.run_check(root, sess, slots)['status'], 'present')

    def test_other_account_and_later_downloads_ignored(self):
        with TemporaryDirectory() as t:
            root = Path(t)
            other, _ = download(root, '20261205-220000', {MANUAL: self.orig}, {MANUAL: self.edits})
            (other / 'lib' / 'Saves' / UID).rename(other / 'lib' / 'Saves' / '999')     # another PS5 account's download
            sess, slots = download(root, '20261206-010000', {MANUAL: self.orig})
            download(root, '20261207-010000', {MANUAL: self.orig}, {MANUAL: self.edits})   # newer than the open one
            self.assertIsNone(self.run_check(root, sess, slots)['status'])

    def test_given_is_what_the_edited_copy_got(self):
        # the edit's own copies say what it gave: not the two garments Lucia had already, nor any it had no room for
        asked = W.added(self.edits)
        got = W.given(self.edits, self.orig, self.edited)
        self.assertEqual(W.total(asked) - W.total(got), len(T.OWN))
        short = {w: set(list(v)[:10]) for w, v in got.items()}
        with TemporaryDirectory() as t:
            root = Path(t)
            download(root, '20261205-220000', {MANUAL: self.orig}, {MANUAL: self.edits}, {MANUAL: self.edited})
            sess, slots = download(root, '20261206-010000', {MANUAL: self.orig})
            with patch.object(W, 'given', return_value=short):
                r = self.run_check(root, sess, slots)
            self.assertEqual((r['status'], r['garments']), ('missing', 20))

    def test_no_download(self):
        with patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False}):
            with self.assertRaises(app.Fail):
                app.wardrobe_check()


if __name__ == '__main__':
    unittest.main()
