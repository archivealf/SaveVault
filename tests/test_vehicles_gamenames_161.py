"""1.61.0 (GitHub #437): the compendium key of the '67 Transgressor, the CB69 boat, the Streamer 216-C plane and the
Furrow TC2350 is joaat of the name the game saves (transgresso, cb69, 216cstream, furrowtc235), not of the model name.
With the model name a save that discovered one of them read 'Set without its items' for BASE MODEL VEHICLES (a page
counter one above its listed models). Synthetic saves, plus the game-written saves on this machine when present."""
import glob
import hashlib
import os
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import checklist
import compendium as CP
import featurelib as fl
import vehicles_compendium as V
from test_vehicles_all_discovered import veh_save

NAMES = {'transgressor': 'transgresso', 'calder': 'cb69', '216cstreamer': '216cstream', 'furrowtc2350': 'furrowtc235'}
SAVE_ROOTS = ['/home/helm/projects/gta-6-save/saves', '/home/helm/projects/gta-6-save/research']


def with_listed(model, key):
    """A save whose compendium lists `key` and whose page counter for `model` reads 1."""
    q = V.PAGE_OF[model][1]
    s = fl.Save(veh_save(base=1, pages={q: 1}))
    s.set_text(CP.SEC, CP._append(s.text(CP.SEC), CP.T_VEHICLES, [key], 1))
    return s.build()


def vehicles_line_agrees(r):
    return checklist.ITEM_CHECKS['vehicles'][1](r, None)[0]


def real_saves():
    seen = set()
    for p in sorted(x for r in SAVE_ROOTS for x in glob.glob(r + '/**/*', recursive=True)):
        if not os.path.isfile(p) or p.endswith(('.zip', '.rar', '.download')) or os.path.getsize(p) < 100000:
            continue
        with open(p, 'rb') as fh:
            b = fh.read()
        h = hashlib.sha1(b).digest()
        if h not in seen:
            seen.add(h)
            yield p, b


class GameNames(unittest.TestCase):
    def test_the_names_are_pinned(self):
        for model, name in NAMES.items():
            self.assertEqual(V.GAME_NAMES[model], name)
            self.assertEqual(V.key_of(model), fl.joaat(name))

    def test_a_save_with_each_discovered_is_not_flagged(self):
        for model, name in NAMES.items():
            with self.subTest(model=model):
                r = V.read(with_listed(model, fl.joaat(name)))
                cat = V.PAGE_OF[model][0]
                page = next((p for p in r['pages'] + r['extraPages'] if p['category'] == cat))
                self.assertEqual(page['listed'], 1)
                self.assertTrue(r['pagesConsistent'])
                self.assertTrue(vehicles_line_agrees(r))

    def test_the_model_name_key_is_not_the_vehicle(self):
        """The bug as reported: the long name's key does not count, so a base page reads out of step."""
        for model in ('transgressor', 'calder', '216cstreamer'):
            with self.subTest(model=model):
                r = V.read(with_listed(model, fl.joaat(model)))
                self.assertFalse(r['pagesConsistent'])
                self.assertFalse(vehicles_line_agrees(r))


class RealSaves(unittest.TestCase):
    def test_no_save_on_this_machine_is_flagged(self):
        n = 0
        for p, b in real_saves():
            try:
                r = V.read(b)
            except Exception:                      # not a save this reader takes
                continue
            n += 1
            with self.subTest(save=p):
                self.assertTrue(vehicles_line_agrees(r), [x['category'] for x in r['pages'] if not x['consistent']])
        if not n:
            self.skipTest('no game-written saves on this machine')


if __name__ == '__main__':
    unittest.main()
