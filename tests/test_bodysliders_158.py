# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Body sliders (charlooks.py BODY SLIDERS, from expcodes' fork): the table, the pick's checks, and what a pick does to
a look record's kits."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'engine'))
import charlooks as L          # noqa: E402
import charlooksdata as C      # noqa: E402
import featurelib as fl        # noqa: E402

BY = {s['name']: s for s in L.SLIDERS}


def kit(name, amount):
    return next(k for a, k in BY[name]['opts'] if abs(a - amount) < 1e-6)


class Table(unittest.TestCase):
    def test_table(self):
        self.assertEqual(len(L.SLIDERS), 35)
        seen = set()
        for s in L.SLIDERS:
            self.assertRegex(s['id'], r'^[0-9a-f]{8}$')
            amounts = [a for a, _ in s['opts']]
            self.assertEqual(amounts, sorted(amounts), s['name'])
            self.assertTrue(all(-1.0 <= a <= 1.0 for a in amounts), s['name'])
            for _, k in s['opts']:
                self.assertEqual(L.SHAPE_LAYER[k], s['id'])          # a kit sits on its own control's layer
                self.assertNotIn(k, seen)
                seen.add(k)
                self.assertEqual(L.group_of('lucia', k), 'body')     # and is part of the body: a restore takes it out
        self.assertEqual(len({s['id'] for s in L.SLIDERS}), 35)

    def test_roles_untouched(self):
        for k, r in C.ROLES.items():                                 # the looks' own roles win over the table's
            self.assertEqual(L.ROLES[k], r)


class Pick(unittest.TestCase):
    def test_checks(self):
        s = BY['Chest: volume']
        good = {s['id']: kit('Chest: volume', 1.0)}
        self.assertEqual(L._choice('lucia', {'shape': good}), ('shape', None, None, None, good))
        self.assertEqual(L._choice('lucia', {'preset': 'own', 'shape': good})[4], good)
        self.assertEqual(L._choice('lucia', {'shape': {s['id']: ''}})[4], {s['id']: ''})
        other = kit('Weight: butt', 1.0)
        for bad in ({'shape': {}}, {'shape': {'zzzzzzzz': ''}}, {'shape': {s['id']: other}}, {'shape': {s['id']: 5}},
                    {'shape': good, 'parts': ['body']}, {'shape': good, 'restore': {'records': {'3db5f65a': [['00000001', L.BASE]]}}}, {}):
            with self.assertRaises(fl.FeatureError, msg=bad):
                L._choice('lucia', bad)


class Kits(unittest.TestCase):
    def setUp(self):
        own = C.OWN['lucia']
        body = [k for k, r in own.items() if L.GROUP.get(r) == 'body']
        face = [k for k, r in own.items() if L.GROUP.get(r) == 'face']
        self.kits = [(k, L.BASE) for k in face[:3] + body + ['12345678']]      # the last one: a kit no group holds

    def test_put_change_clear(self):
        cv, wb = BY['Chest: volume'], BY['Weight: butt']
        p = {cv['id']: kit('Chest: volume', 1.0), wb['id']: kit('Weight: butt', 0.8)}
        a = L.body_shape('lucia', self.kits, p)
        self.assertEqual([x for x in a if x[0] not in L.SLIDER_KITS], self.kits)      # nothing else moves or goes
        self.assertEqual({x[0] for x in a} - {x[0] for x in self.kits}, set(p.values()))
        self.assertEqual(L.body_shape('lucia', a, p), a)                               # the same pick again: no change
        self.assertEqual(a[-1], ('12345678', L.BASE))                                  # put in among the body's kits
        b = L.body_shape('lucia', a, {wb['id']: kit('Weight: butt', 0.4)})             # one slider moved: that kit only
        self.assertIn((kit('Weight: butt', 0.4), L.BASE), b)
        self.assertNotIn((kit('Weight: butt', 0.8), L.BASE), b)
        self.assertIn((kit('Chest: volume', 1.0), L.BASE), b)
        self.assertEqual(L.body_shape('lucia', b, {cv['id']: '', wb['id']: ''}), self.kits)   # taken out: as it was
        self.assertEqual(L.body_shape('lucia', self.kits, None), self.kits)

    def test_no_body(self):
        kits = [('12345678', L.BASE)]
        self.assertEqual(L.body_shape('lucia', kits, {BY['Chest: volume']['id']: kit('Chest: volume', 1.0)}), kits)


if __name__ == '__main__':
    unittest.main()
