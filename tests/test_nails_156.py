"""1.56.0 (nails-156; vpndetection and zpd3 on Discord: "Lucia's nails are all bought and already applied, I can't take
them off or pick a different set"): the nail salon (nails.py). It reads Lucia's manicure and pedicure from the save
(not every option as applied), keeps the one nail polish she picks (taking the rest out) and takes them all off, back
to natural, unpolished nails. Built on the wardrobe/salon test pattern (test_outfits.save + savedit)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401
import featurelib as fl
import guns
import itemcatalog
import items
import money as M
import nails
import savedit
import test_outfits as T


def _nails(kind):
    slot = '908ce235' if kind == 'manicure' else '6d815602'
    k = 'nail_polish' if kind == 'manicure' else 'toenail_polish'
    return [e['id'] for e in itemcatalog.ITEMS if e['k'] == k and 'L' in e['c'] and e['s'] == slot]


MANI = _nails('manicure')[:4]
PEDI = _nails('pedicure')[:3]


class NailSalon(unittest.TestCase):
    def setUp(self):
        self.clean = T.save(lucia_owned=T.OWN)             # a save with no nail polish rows: natural nails
        self.b = savedit.apply(self.clean, {'items': {'add': [{'owner': 'lucia', 'item': i} for i in MANI + PEDI]}})[0]

    # ---- read: the actual state, not every option as applied
    def test_clean_save_reads_natural(self):
        c = nails.read(self.clean)['characters']['lucia']
        self.assertIsNone(c['problem'])
        for kind in ('manicure', 'pedicure'):
            self.assertEqual(c['kinds'][kind]['count'], 0)
            self.assertEqual(c['kinds'][kind]['rows'], [])
            self.assertIsNone(c['kinds'][kind]['applied'])

    def test_read_reports_owned_but_none_applied(self):
        c = nails.read(self.b)['characters']['lucia']['kinds']
        self.assertEqual(c['manicure']['count'], len(MANI))
        self.assertEqual(c['pedicure']['count'], len(PEDI))
        self.assertEqual({r['id'] for r in c['manicure']['rows']}, set(MANI))
        # "Add everything" rows are owned, none equipped: the page must not show them all as applied
        self.assertIsNone(c['manicure']['applied'])
        self.assertFalse(any(r['applied'] for r in c['manicure']['rows']))
        self.assertIsNone(c['pedicure']['applied'])

    def test_jason_has_no_nails(self):
        j = nails.read(self.b)['characters']['jason']['kinds']
        self.assertEqual(j['manicure']['count'], 0)
        self.assertEqual(j['pedicure']['count'], 0)

    # ---- pick a different set: keep one, take the rest out
    def test_keep_one_manicure_removes_the_rest(self):
        kept = MANI[1]
        out, log = nails.apply(self.b, {'lucia': {'manicure': kept}})
        c = nails.read(out)['characters']['lucia']['kinds']
        self.assertEqual(c['manicure']['count'], 1)
        self.assertEqual(c['manicure']['rows'][0]['id'], kept)
        self.assertEqual(c['pedicure']['count'], len(PEDI))   # the other slot is untouched
        self.assertEqual(next(l for l in log if l['feature'] == 'nails')['kept'], kept)
        guns._view(guns._inventories(fl.Save(out).text(M.SEC_INV))[1][0], 'lucia')   # inventory still valid

    def test_keep_one_each_in_one_edit(self):
        out, _ = nails.apply(self.b, {'lucia': {'manicure': MANI[0], 'pedicure': PEDI[2]}})
        c = nails.read(out)['characters']['lucia']['kinds']
        self.assertEqual((c['manicure']['count'], c['pedicure']['count']), (1, 1))
        self.assertEqual(c['manicure']['rows'][0]['id'], MANI[0])
        self.assertEqual(c['pedicure']['rows'][0]['id'], PEDI[2])

    # ---- Remove / none: back to natural, no polish row (the valid default a game save holds)
    def test_remove_clears_to_natural(self):
        out, _ = nails.apply(self.b, {'lucia': {'manicure': 'none', 'pedicure': 'none'}})
        c = nails.read(out)['characters']['lucia']['kinds']
        self.assertEqual(c['manicure']['count'], 0)
        self.assertEqual(c['pedicure']['count'], 0)
        # back to exactly the natural-nail inventory the clean save had
        self.assertEqual(synth.sections(out)[M.SEC_INV], synth.sections(self.clean)[M.SEC_INV])

    # ---- refusals and no-ops
    def test_pick_not_owned_refused(self):
        with self.assertRaises(fl.FeatureError) as cm:
            nails.apply(self.b, {'lucia': {'manicure': 'deadbeef'}})
        self.assertEqual(str(cm.exception), 'not_offered')

    def test_unknown_kind_refused(self):
        with self.assertRaises(fl.FeatureError) as cm:
            nails.apply(self.b, {'lucia': {'eyebrows': MANI[0]}})
        self.assertEqual(str(cm.exception), 'bad_request')

    def test_keeping_the_only_row_changes_nothing(self):
        once, _ = nails.apply(self.b, {'lucia': {'manicure': MANI[0], 'pedicure': PEDI[0]}})
        again, log = nails.apply(once, {'lucia': {'manicure': MANI[0], 'pedicure': PEDI[0]}})
        self.assertEqual(again, once)
        self.assertEqual(log, [])

    def test_remove_on_natural_save_is_a_noop(self):
        out, log = nails.apply(self.clean, {'lucia': {'manicure': 'none'}})
        self.assertEqual(out, self.clean)
        self.assertEqual(log, [])

    # ---- the whole pipeline (savedit), the way the page sends it
    def test_through_savedit(self):
        out, log = savedit.apply(self.b, {'nails': {'lucia': {'manicure': MANI[3], 'pedicure': 'none'}}})
        c = nails.read(out)['characters']['lucia']['kinds']
        self.assertEqual(c['manicure']['count'], 1)
        self.assertEqual(c['manicure']['rows'][0]['id'], MANI[3])
        self.assertEqual(c['pedicure']['count'], 0)
        self.assertTrue(any(l.get('feature') == 'nails' for l in log))


if __name__ == '__main__':
    unittest.main()
