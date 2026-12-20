"""outfits, 1.50.0: a saved-outfit record the game emptied itself (its garments dropped at a load, its name kept) is a
leftover, and counts as an empty slot. A user's save had 20 of them across both characters and one real outfit, so Save
Garage said the outfits were full (Jason 'over', no room for Lucia) while the game listed that one outfit. A naked
outfit the player saved, named "Outfit", still counts as in use. On test_outfits' small synthetic save (no real save)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import outfits as O
import test_outfits as T

# labels of bundled outfits, as the user's save held them with no garments (Nudist, Officer XXX, Bird in the Hand, Soldier,
# Stripper, Get the Chop, The Cartel Heist, Mascot)
LABELS = (0xe4cdbfa1, 0xbae85d3d, 0x5f04e6e1, 0x0ce5d246, 0xfb4c383c, 0x55224cae, 0x0ce5d246, 0xe9816d77, 0x3cb9fd4b, 0x55224cae)
REAL = 0xe251a9c6


def leftovers(real=True):
    """Every outfit slot but e251a9c6 named with no garments; e251a9c6 holds a real outfit when `real`, else a leftover."""
    others = [s for s in O.OUTFIT_ORDER if s != REAL]
    over = {s: ((), label, 0) for s, label in zip(others, LABELS)}
    over[REAL] = ([(int(T.OWN[0], 16), 0x44e21c90), (int(T.OWN[1], 16), 0x44e21c90)], T.OUTFIT, 0) if real else ((), 0x3cb9fd4b, 0)
    return over


def rec(b, who, slot):
    t = fl.Save(b).text(O.SEC)
    return t[slice(*O._layout(t)[who][slot])]


class Leftovers(unittest.TestCase):
    def test_the_users_save_had_room(self):
        b = T.save(jason=leftovers(), lucia=leftovers(real=False))
        c = T.chars(b)
        # before 1.50.0: Jason 11 in use and 'over', Lucia 10 in use (a1205245 counted), no room for either
        self.assertEqual((c['jason']['inUse'], c['jason']['free'], c['jason']['over'], c['jason']['leftovers']), (1, 9, False, 10))
        self.assertEqual((c['lucia']['inUse'], c['lucia']['free'], c['lucia']['over'], c['lucia']['leftovers']), (0, 10, False, 11))
        slots = {s['slot']: s for s in c['jason']['outfitSlots']}
        self.assertEqual((slots['e251a9c6']['empty'], slots['e251a9c6']['leftover']), (False, False))
        self.assertTrue(all(s['empty'] and s['leftover'] for k, s in slots.items() if k != 'e251a9c6'))
        for who in ('lucia', 'jason'):
            self.assertTrue(all(o['state'] in ('add', 'has') for o in c[who]['outfits']))

    def test_an_add_writes_over_a_leftover(self):
        b = T.save(jason=leftovers(), lucia=leftovers(real=False))
        i = O.ORDER['jason'][0]
        out, log = O.apply(b, {'jason': [i]})
        lo = next(x for x in log if x['what'] == 'outfits')
        first = '%08x' % O.LISTED[0]
        self.assertEqual(lo['slots'], [first])
        self.assertEqual(rec(out, 'jason', O.LISTED[0]), O.outfit_text(O.BY_ID[i], O.LISTED[0]))
        self.assertEqual(rec(out, 'jason', REAL), rec(b, 'jason', REAL))             # the real outfit stays
        self.assertEqual(O.apply(out, {'jason': [i]}), (out, []))                     # again: nothing to do

    def test_fill_stops_at_the_limit_and_skips_slot_six(self):
        b = T.save(jason=leftovers(), lucia=leftovers(real=False))
        out, log = O.apply(b, {'lucia': 'all', 'jason': 'all'})
        got = {x['character']: x['slots'] for x in log if x['what'] == 'outfits'}
        self.assertEqual(got['lucia'], ['%08x' % s for s in O.LISTED])                # 10, every listed slot
        self.assertEqual(got['jason'], ['%08x' % s for s in O.LISTED if s != REAL])   # 9 more beside the real one
        for who in ('lucia', 'jason'):
            self.assertEqual(rec(out, who, O.HIDDEN), rec(b, who, O.HIDDEN))          # a1205245: never written
            c = T.chars(out)[who]
            self.assertEqual((c['inUse'], c['free']), (10, 0))

    def test_a_naked_outfit_named_outfit_still_counts(self):
        over = {s: ((), T.OUTFIT, 0) for s in O.OUTFIT_ORDER}                        # "Outfit" with no garments
        c = T.chars(T.save(jason=over))['jason']
        self.assertEqual((c['inUse'], c['free'], c['over'], c['leftovers']), (11, 0, True, 0))

    def test_clear_a_leftover(self):
        b = T.save(jason=leftovers())
        out, log = O.apply(b, {'jason': {'clear': ['%08x' % O.HIDDEN]}})
        self.assertEqual(rec(out, 'jason', O.HIDDEN), O.empty_text(O.HIDDEN))


if __name__ == '__main__':
    unittest.main()
