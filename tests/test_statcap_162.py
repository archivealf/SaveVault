# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Stat editor caps and exposure (statcap-162; Discord: doublepumpsformlkalan thread 1582175140802863265,
hedge.hogs 1581380603104727182, "can't edit past 99 / past 255 to finish some stats").

Two offline, data-backed fixes:
* A u8 stat is one unsigned byte, so its field holds 0-255. The editor used to cap it at 127 (engine coerce) and 99
  (the All stats browser), below the field's own width, so byte-sized completion counters could not reach the value a
  player needed. coerce now accepts the full byte range and still refuses 256.
* The pool and magazines/books completion percentages (totalprogressmade.pool and .booksandmagazines, shown in the
  game as POOL OPPONENTS DEFEATED and MAGAZINES, BOOKS & COMICS FOUND) are now featured in the Stats editor's Progress
  group, like the overall, story and styles percentages, so players do not have to hunt for them in All stats.

Synthetic saves only."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import money as M
import savedit


def section(rows):
    """A stats section from [(kind, base, qual, owner, value)]."""
    return synth.stats_section(rows)


def change_for(txt, kind, base, qual, owner, old, new):
    """Build the change dict the page sends for one stat row, as savedit._apply_stats expects it."""
    groups, tables = savedit.stat_rows(txt)
    bh, qh, oh = M.joaat(base) & 0xffffffff, (M.joaat(qual) & 0xffffffff) if qual else 0, owner
    for g, G in groups.items():
        if G['type'] != kind:
            continue
        for r in range(len(G['value'])):
            if (tables['base'][G['base'][r]], tables['qual'][G['qual'][r]], G['owner'][r]) == (bh, qh, oh):
                return {'group': g, 'row': r, 'base': G['base'][r], 'qual': G['qual'][r], 'owner': G['owner'][r],
                        'value': old, 'newValue': new, 'label': base}
    raise AssertionError('row not found')


class Coerce(unittest.TestCase):
    def test_u8_full_unsigned_byte(self):
        # the field is one unsigned byte: 0-255, not the old signed 0-127
        self.assertEqual(savedit.TYPE_RANGE['u8'], (0, 255))
        for v in (0, 100, 127, 128, 200, 255):
            self.assertEqual(savedit.coerce('u8', v), v)

    def test_u8_rejects_above_byte(self):
        with self.assertRaises(savedit.SaveError):
            savedit.coerce('u8', 256)
        with self.assertRaises(savedit.SaveError):
            savedit.coerce('u8', -1)

    def test_other_types_unchanged(self):
        self.assertEqual(savedit.TYPE_RANGE['int16'], (0, 2 ** 15 - 1))
        self.assertEqual(savedit.TYPE_RANGE['int32'], (0, 2 ** 31 - 1))
        self.assertEqual(savedit.TYPE_RANGE['u32'], (0, 2 ** 32 - 1))


class ByteStatRoundTrip(unittest.TestCase):
    def test_u8_raise_past_old_cap(self):
        rows = [('u8', 'numarcadegametypesstarted', 0, 0, 50)]
        txt = section(rows)
        b = synth.container([(M.SEC_STAT, txt)])
        for target in (128, 200, 255):
            ch = change_for(txt, 'u8', 'numarcadegametypesstarted', 0, 0, 50, target)
            out, log = savedit.apply(b, {'stats': [ch]})
            groups, tables = savedit.stat_rows(synth.sections(out)[M.SEC_STAT])
            vals = next(G['value'] for G in groups.values() if G['type'] == 'u8')
            self.assertIn(target, vals)
            self.assertTrue(any(e['to'] == target for e in log))

    def test_u8_256_refused(self):
        rows = [('u8', 'numarcadegametypesstarted', 0, 0, 50)]
        txt = section(rows)
        b = synth.container([(M.SEC_STAT, txt)])
        ch = change_for(txt, 'u8', 'numarcadegametypesstarted', 0, 0, 50, 256)
        with self.assertRaises(Exception):
            savedit.apply(b, {'stats': [ch]})


class PoolAndBooksFeatured(unittest.TestCase):
    def build(self):
        rows = [('float', 'totalprogressmade', 0, 0, 94.5),
                ('float', 'totalprogressmade', 'story', 0, 90.0),
                ('float', 'totalprogressmade', 'styles', 0, 100.0),
                ('float', 'totalprogressmade', 'pool', 0, 50.0),
                ('float', 'totalprogressmade', 'booksandmagazines', 0, 66.666672)]
        return section(rows)

    def test_pool_and_books_are_featured(self):
        feat = {f['id']: f for f in savedit.featured(self.build())}
        self.assertIn('pool_pct', feat)
        self.assertIn('books_pct', feat)
        self.assertEqual(feat['pool_pct']['category'], 'progress')
        self.assertEqual(feat['books_pct']['category'], 'progress')
        self.assertEqual(feat['pool_pct']['unit'], 'percent')
        self.assertEqual(feat['pool_pct']['max'], 100)
        self.assertEqual(feat['books_pct']['max'], 100)
        self.assertEqual(feat['pool_pct']['entries'][0]['value'], 50.0)

    def test_pool_and_books_round_trip(self):
        txt = self.build()
        b = synth.container([(M.SEC_STAT, txt)])
        ch = change_for(txt, 'float', 'totalprogressmade', 'pool', 0, 50.0, 100.0)
        out, log = savedit.apply(b, {'stats': [ch]})
        groups, _ = savedit.stat_rows(synth.sections(out)[M.SEC_STAT])
        vals = next(G['value'] for G in groups.values() if G['type'] == 'float')
        self.assertIn(100.0, vals)


if __name__ == '__main__':
    unittest.main()
