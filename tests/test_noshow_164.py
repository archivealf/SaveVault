# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Platform-gate the NOT SHOW ON XBOX block, 1.64.0 (noshow-164, GitHub #297; HGM). A try-on piece flagged
noshow='xbox' (the orange Mascot suit 408405aa and its colour 7 tail 7fe398da) came from a single Xbox player test.
Until now the Outfit editor and Wear it now refused it in every outfit on EVERY platform ('not_shown', a hard refusal
even with the experimental switch on), even on a PS5, which keeps pieces an Xbox strips.

This pins the new behaviour:
  * Xbox save: the piece stays refused as 'not_shown', experimental switch or not (no regression).
  * PS5 / unknown / PS5-default save (the engine default) WITH the slot's experimental switch (allowUnwritten): the
    piece is let through the SAME verify / round-trip guards every other try-on piece uses, written as
    'unwritten_garment', and the same edit again changes nothing.
  * Experimental switch off: still refused on every platform.
  * A noshow reason other than 'xbox' (none ship today, so it is simulated) stays refused on every platform.
Both write paths that read tryonpieces.NO_SHOW are covered: the Outfit editor (engine/outfiteditor.py) and Wear it now
(engine/npcdress.py). NOT TESTED ON A PS5: the piece may still not draw on a console."""
import pathlib
import sys
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import featurelib as fl
import money
import npcdress as N
import savedit
import tryonpieces as TP
import outfiteditor as X
import test_outfits as T

MASCOT = '408405aa'                                               # the orange Mascot animal suit (Jason), noshow='xbox'
TAIL = '7fe398da'                                                 # the orange Mascot colour-7 tail (Jason), noshow='xbox'
PINK = '6515cecd'                                                 # the same suit model in pink: NOT a noshow piece
BASE = '44e21c90'
EMPTY_J = 0x563e915a                                              # a Jason outfit slot (empty in the fixture)


def code(fn):
    try:
        fn()
    except savedit.SaveError as e:                               # FeatureError is one
        return str(e)
    return None


def slot_of(b, who, slot):
    c = {x['key']: x for x in X.read(b)['characters']}[who]
    return next(s for s in c['slots'] if s['slot'] == '%08x' % slot)


class DataShape(unittest.TestCase):
    def test_only_xbox_reason_ships_today(self):
        self.assertEqual(set(TP.NO_SHOW.values()), {'xbox'})
        self.assertEqual(TP.NO_SHOW_XBOX_INT, TP.NO_SHOW_INT)     # every shipped noshow is xbox-only, so all relaxable
        self.assertEqual({int(MASCOT, 16), int(TAIL, 16)}, TP.NO_SHOW_INT)


class OutfitEditor(unittest.TestCase):
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def edit(self, piece=MASCOT, allow=True, xbox=None, slot=EMPTY_J, ack=False):
        t = {'kits': [[piece, BASE]], 'label': 'cbe62f7c'}
        if allow is not None:
            t['allowUnwritten'] = allow
        e = {'jason': {'slots': {'%08x' % slot: t}, 'acknowledgeUnverified': ack}}
        if xbox is not None:
            e['xbox'] = xbox
        return e

    def test_xbox_still_refuses(self):
        for piece in (MASCOT, TAIL):
            with self.subTest(piece=piece):
                self.assertEqual(code(lambda: X.apply(self.b, self.edit(piece, allow=True, xbox=True))), 'not_shown')

    def test_experimental_off_still_refuses(self):
        # on a PS5 target too: without the slot's experimental switch the piece is refused as before
        for allow in (None, False):
            with self.subTest(allow=allow):
                self.assertEqual(code(lambda: X.apply(self.b, self.edit(MASCOT, allow=allow, xbox=False))), 'not_shown')

    def test_ps5_experimental_allows_and_round_trips(self):
        for piece in (MASCOT, TAIL):
            with self.subTest(piece=piece):
                e = self.edit(piece, allow=True, xbox=False)
                self.assertEqual(X.check(self.b, e), {'jason': {'%08x' % EMPTY_J: ['unwritten_garment']}})
                out, log = X.apply(self.b, e)
                self.assertIn(piece, [k['id'] for k in slot_of(out, 'jason', EMPTY_J)['kits']])
                self.assertEqual(log[-1]['unverified'], ['unwritten_garment'])
                self.assertEqual(X.apply(out, e), (out, []))      # the same edit again changes nothing (round-trip)

    def test_default_platform_is_ps5(self):
        # no top-level 'xbox' key: the engine default is the non-Xbox / PS5-default side, so the switch lets it through
        out, _ = X.apply(self.b, self.edit(MASCOT, allow=True))
        self.assertIn(MASCOT, [k['id'] for k in slot_of(out, 'jason', EMPTY_J)['kits']])

    def test_non_xbox_reason_refused_everywhere(self):
        # simulate a stronger reason: the pink suit flagged noshow but NOT as xbox-only. It must stay refused on a PS5
        # even with the experimental switch on (only an 'xbox' reason is platform-gated).
        no_show_int = TP.NO_SHOW_INT | {int(PINK, 16)}
        with mock.patch.object(TP, 'NO_SHOW_INT', no_show_int), \
             mock.patch.object(TP, 'NO_SHOW_XBOX_INT', TP.NO_SHOW_XBOX_INT):   # pink absent from the xbox-only set
            self.assertEqual(code(lambda: X.apply(self.b, self.edit(PINK, allow=True, xbox=False))), 'not_shown')
            self.assertEqual(code(lambda: X.apply(self.b, self.edit(PINK, allow=True, xbox=True))), 'not_shown')

    def test_xbox_refusal_writes_nothing(self):
        # byte no-op on the refusal path: a refused edit raises and leaves the save untouched
        base = X.read(self.b)
        self.assertEqual(code(lambda: X.apply(self.b, self.edit(MASCOT, allow=True, xbox=True))), 'not_shown')
        self.assertEqual(X.read(self.b), base)

    def test_through_the_save_pipeline(self):
        # savedit carries the top-level xbox flag straight through to outfiteditor.apply
        out, _ = savedit.apply(self.b, {'outfitEditor': self.edit(MASCOT, allow=True, xbox=False)})
        self.assertIn(MASCOT, [k['id'] for k in slot_of(out, 'jason', EMPTY_J)['kits']])
        self.assertEqual(code(lambda: savedit.apply(self.b, {'outfitEditor': self.edit(MASCOT, allow=True, xbox=True)})), 'not_shown')


class WearItNow(unittest.TestCase):
    """The same gate in npcdress.plan (Wear it now's forced pieces). The shipped noshow pieces are Jason's; this uses a
    Lucia-incompatible catalogue item made a noshow piece for the fixture, so the forced (npc_only -> force) path reaches
    the not_shown gate on Mandy's Lucia look."""
    @classmethod
    def setUpClass(cls):
        import test_mandybatch_160 as MB
        import test_npcforce_163 as NF
        import test_forcewear_164 as FW
        cls.NF, cls.MANDY, cls.WHO, cls.ST = NF, NF.MANDY, NF.WHO, NF.STATE
        b, _ = MB.synthetic()
        cls.a, _ = savedit.apply(b, {'charLooks': NF.MANDY})
        cls.item, _slot = FW.find_not_compatible(cls.a)           # a catalogue item Lucia can't normally wear

    def _patched(self, xbox_only):
        ids = dict(TP.NO_SHOW_IDS, **{self.WHO: sorted(TP.NO_SHOW_IDS[self.WHO] + [self.item])})
        xi = TP.NO_SHOW_XBOX_INT | ({int(self.item, 16)} if xbox_only else set())
        return mock.patch.multiple(TP, NO_SHOW_IDS=ids, NO_SHOW_XBOX_INT=xi)

    def edit(self, xbox):
        return {'experimental': True, 'force': True, 'xbox': xbox, self.WHO: {'kits': [[self.item, self.ST]]}}

    def test_xbox_refuses(self):
        with self._patched(xbox_only=True):
            self.assertEqual(code(lambda: N.apply(self.a, self.edit(xbox=True))), 'not_shown')

    def test_ps5_allows(self):
        with self._patched(xbox_only=True):
            out, _ = N.apply(self.a, self.edit(xbox=False))
            self.assertIn(self.item, {k for k, _ in self.NF.worn(out, self.WHO)})   # written into the worn record
            json.loads(fl.Save(out).text(L.LOOKS))

    def test_non_xbox_reason_refused_on_ps5(self):
        with self._patched(xbox_only=False):
            self.assertEqual(code(lambda: N.apply(self.a, self.edit(xbox=False))), 'not_shown')

    def test_xbox_flag_must_be_a_bool(self):
        self.assertEqual(code(lambda: N.apply(self.a, {'experimental': True, 'xbox': 'yes',
                                                       self.WHO: {'kits': [[self.item, self.ST]]}})), 'bad_request')


if __name__ == '__main__':
    unittest.main()
