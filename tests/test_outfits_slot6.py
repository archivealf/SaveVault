"""outfits: a1205245, the sixth outfit slot in the save's order, is the one the game's wardrobe doesn't list (Jason's
Soldier and Lucia's Waitress there didn't show on a PS5, docs/outfit-notes.md). 1.48.0 filled from the first empty slot
and kept the last one, fefd631d, for the slot left out, so with the first five in use an added outfit went into
a1205245 and never showed, for both characters ("slot 6 doesn't work, slot 11 does", vitriolzz). Now an outfit never
goes there: not by the first-empty fill, not by a place or a replace; it can still be emptied. On test_outfits' small
synthetic save, and on the game-written saves on this machine when they are here."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import os
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import outfits as O
import test_outfits as T

SIX = 0xa1205245
FIRST_FIVE = O.OUTFIT_ORDER[:5]
GAME = ['/home/helm/projects/gta-6-save/saves/SARC0005',
        '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_sce_sdmemory/memory.dat',
        '/home/helm/projects/gta-6-save/research_scratch/discord_saves/outfit_issue/SARC0000']


def rec(b, who, slot):
    t = fl.Save(b).text(O.SEC)
    return t[slice(*O._layout(t)[who][slot])]


def own(slots):
    """Outfits of the character's own ("Outfit", two garments each) in these slots."""
    return {s: ([(int(T.OWN[0], 16), 0x44e21c90), (0x2000 + k, 0x44e21c90)], T.OUTFIT, 0) for k, s in enumerate(slots)}


class SlotSix(unittest.TestCase):
    def test_sixth_slot_is_the_hidden_one(self):
        self.assertEqual(O.OUTFIT_ORDER[5], SIX)
        self.assertEqual(O.HIDDEN, SIX)
        self.assertEqual(len(O.LISTED), O.LIMIT)
        self.assertNotIn(SIX, O.LISTED)

    def test_first_five_in_use_next_goes_to_the_seventh(self):
        for who in ('lucia', 'jason'):
            b = T.save(**{who: own(FIRST_FIVE)})
            i = O.ORDER[who][0]
            out, log = O.apply(b, {who: [i]})
            lo = next(x for x in log if x['what'] == 'outfits')
            self.assertEqual(lo['slots'], ['b8a05664'], who)                 # 1.48.0: a1205245
            self.assertEqual(rec(out, who, SIX), O.empty_text(SIX))

    def test_fills_ten_listed_slots_and_never_the_sixth(self):
        out, log = O.apply(T.save(), {'lucia': 'all', 'jason': 'all'})
        for x in (x for x in log if x['what'] == 'outfits'):
            self.assertEqual(x['slots'], ['%08x' % s for s in O.LISTED])
        for who in ('lucia', 'jason'):
            self.assertEqual(rec(out, who, SIX), O.empty_text(SIX))
            c = T.chars(out)[who]
            self.assertEqual((c['inUse'], c['empty'], c['free']), (10, 0, 0))

    def test_place_or_replace_into_the_sixth_is_refused(self):
        i = O.ORDER['lucia'][0]
        self.assertEqual(T.code(lambda: O.apply(T.save(), {'lucia': {'add': [i], 'place': {i: 'a1205245'}}})), 'not_offered')
        full = T.save(lucia=T.full_outfits(), lucia_owned=T.OWN)
        rep = {'lucia': {'add': [i], 'clear': ['a1205245'], 'place': {i: 'a1205245'}}}
        self.assertEqual(T.code(lambda: O.apply(full, rep)), 'not_offered')

    def test_an_outfit_already_there_can_be_emptied_and_still_counts(self):
        """A save 1.48.0 put an outfit into a1205245: it counts towards the 10 (the game's own count may include it),
        the page sees it as unlisted, and clearing it frees room for a listed slot."""
        b = T.save(jason=own(O.LISTED[:9] + (SIX,)))
        c = T.chars(b)['jason']
        self.assertEqual((c['inUse'], c['empty'], c['free']), (10, 1, 0))
        self.assertEqual([s['listed'] for s in c['outfitSlots'] if s['slot'] == 'a1205245'], [False])
        i = O.ORDER['jason'][0]
        self.assertEqual(O.apply(b, {'jason': [i]}), (b, []))                   # no room under the 10
        out, log = O.apply(b, {'jason': {'add': [i], 'clear': ['a1205245']}})
        self.assertEqual(rec(out, 'jason', SIX), O.empty_text(SIX))
        self.assertEqual(next(x for x in log if x.get('outfits'))['slots'], ['%08x' % O.LISTED[9]])

    @unittest.skipUnless(any(os.path.exists(p) for p in GAME), 'no game-written save on this machine')
    def test_game_written_saves(self):
        for p in GAME:
            if not os.path.exists(p):
                continue
            with open(p, 'rb') as f:
                b = f.read()
            for who in ('lucia', 'jason'):
                self.assertEqual(rec(b, who, SIX), O.empty_text(SIX), (p, who))     # the game itself never fills it
                c = T.chars(b)[who]
                open_ = [o['id'] for o in c['outfits'] if o['state'] == 'add']
                if not open_:
                    continue
                out, log = O.apply(b, {who: open_})
                self.assertEqual(rec(out, who, SIX), O.empty_text(SIX), (p, who))
                written = [s for x in log if x.get('outfits') for s in x['slots']]
                self.assertNotIn('a1205245', written)
                self.assertEqual(T.chars(out)[who]['inUse'], 10, (p, who))
                self.assertEqual(T.code(lambda: O.apply(b, {who: {'add': open_[:1], 'place': {open_[0]: 'a1205245'}}})),
                                 'not_offered')


if __name__ == '__main__':
    unittest.main()
