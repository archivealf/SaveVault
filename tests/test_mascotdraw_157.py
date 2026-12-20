"""1.57.0 (branch mascotdraw-157), GitHub #297 (xlukesmashx-dot, Xbox): the Costume look "Orange mascot" didn't show.
The orange animal suit 408405aa never showed on Jason, head or not; the colour 7 tail 7fe398da showed black, or went
with the paws; the orange head showed. The suit and the tail are flagged "Won't show in the game" in the pickers (app.js
w3eStatus/w3ePieceSt/w3eWhy, wardrobe/builder.js). 1.64.0 (noshow-164, GitHub #297): the refusal is platform-gated.
They stay refused on Xbox ('not_shown', tryonpieces.NO_SHOW), and on any target without the outfit's experimental switch;
on a PS5 / unknown / PS5-default target WITH the switch they are let through as 'unwritten_garment', like any other try-on
piece the game hasn't given, since a PS5 keeps pieces an Xbox strips. The look is now Jason's own Mascot outfit with the
orange head, marked untested. Synthetic saves only."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import garments
import items
import moddedlooks as M
import outfitdata as D
import outfiteditor as X
import savedit
import test_outfits as T
import tryonpieces as P

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
APP = (UI / 'app.js').read_text('utf-8')
BUILDER = (UI / 'wardrobe' / 'builder.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((UI / 'i18n').glob('*.json'))}
EMPTY = '563e915a'                                              # an outfit slot, empty in the fixture
SUIT, TAIL, PAWS, HEAD = '408405aa', '7fe398da', '31e1a092', 'c69879c5'
MASCOT = next(o for o in D.OUTFITS if o['id'] == 'j-9dc7a0b3')  # Jason's game outfit "Mascot"
WHY = 'Doesn’t show on Xbox (player test): the game never showed this piece on the character, so it can’t be saved.'
NEW_TEXT = (
    'Mascot with the orange head',
    'Jason’s Mascot outfit with the orange head. The head showed on an Xbox; this mix is not tested yet.',
    WHY,
    'One piece doesn’t show on Xbox (player test). Take it off to save.',
    'It holds a garment that doesn’t show on Xbox (player test): the game never showed it on the character. It stays refused even for this outfit. Remove it.',
    'A garment in the edit doesn’t show on Xbox (player test): the game never showed it on the character, so nothing was written. Remove it.',
)


def edit(who, kits, allow=None):
    target = {'kits': kits, 'label': 'cbe62f7c'}
    if allow is not None:
        target['allowUnwritten'] = allow
    return {'outfitEditor': {who: {'slots': {EMPTY: target}}}}


def refusal(fn):
    try:
        fn()
    except savedit.SaveError as e:
        return str(e), getattr(e, 'detail', None)
    return None


class NotShown(unittest.TestCase):
    def setUp(self):
        self.b = T.save()

    def test_the_two_pieces_and_only_them(self):
        self.assertEqual(P.NO_SHOW, {SUIT: 'xbox', TAIL: 'xbox'})
        self.assertEqual(P.NO_SHOW_IDS, {'jason': [SUIT, TAIL], 'lucia': []})
        self.assertIn('Doesn’t show on Xbox (player test)', P.NO_SHOW_NOTE)
        self.assertNotIn('—', P.NO_SHOW_NOTE)
        for g in (SUIT, TAIL):
            self.assertIn(g, items.TRY_ON)                              # still listed in the pickers, flagged
            self.assertIn(P.NO_SHOW_NOTE, garments.info(g)['note'])
        for g in (PAWS, HEAD, '6515cecd'):                             # the paws (mixed), the head (shown), the pink suit
            self.assertNotIn(g, P.NO_SHOW)

    def test_platform_gated_with_the_outfits_allow(self):
        # 1.64.0 (noshow-164, GitHub #297): Xbox and no-switch stay refused; a PS5/default target with the switch on
        # lets the piece through as any other try-on piece the game hasn't given ('unwritten_garment').
        for g in (SUIT, TAIL):
            kits = [[g, P.BY_ID[g]['state']]]
            with self.subTest(g):
                # no experimental switch: refused on every platform (the engine default is a non-Xbox target)
                self.assertEqual(X.check_pieces(self.b, edit('jason', kits, None)['outfitEditor'])['jason'][EMPTY][g], ['not_shown'])
                self.assertEqual(refusal(lambda: savedit.apply(self.b, edit('jason', kits, None))), ('not_shown', g))
                # switch on, Xbox target: still refused
                e_xbox = edit('jason', kits, True); e_xbox['outfitEditor']['xbox'] = True
                self.assertEqual(X.check_pieces(self.b, e_xbox['outfitEditor'])['jason'][EMPTY][g], ['not_shown'])
                self.assertEqual(refusal(lambda: savedit.apply(self.b, e_xbox)), ('not_shown', g))
                # switch on, PS5/default target: let through as unwritten_garment, nothing refused
                e_ps5 = edit('jason', kits, True)
                self.assertEqual(X.check_pieces(self.b, e_ps5['outfitEditor'])['jason'][EMPTY][g], ['unwritten_garment'])
                self.assertIsNone(refusal(lambda: savedit.apply(self.b, e_ps5)))
                # on Lucia it is still the other body's piece
                self.assertEqual(X.check_pieces(self.b, edit('lucia', kits, True)['outfitEditor'])['lucia'][EMPTY][g], ['not_compatible'])
        self.assertIn('not_shown', X.HARD_CODES)

    def test_read_lists_them_for_the_pickers(self):
        r = X.read(self.b)
        c = {x['key']: x for x in r['characters']}
        self.assertEqual(c['jason']['noShow'], [SUIT, TAIL])
        self.assertEqual(c['lucia']['noShow'], [])

    def test_no_look_wears_them(self):
        for lk in M.LOOKS:
            for g, _ in lk['kits']:
                self.assertNotIn(g, P.NO_SHOW, lk['id'])


class OrangeLook(unittest.TestCase):
    def test_the_mascot_outfit_with_the_orange_head(self):
        lk = next(x for x in M.LOOKS if x['id'] == 'j-co-mascot-orange')
        self.assertEqual(lk['title'], 'Mascot with the orange head')
        own = {g: s for g, s in MASCOT['kits']}
        want = dict(own)
        del want['b6f2da7a']                                            # the Mascot's own head ...
        want[HEAD] = M.BASE                                             # ... in orange, the colour that showed
        self.assertEqual({g: s for g, s in lk['kits']}, want)
        self.assertEqual(len(lk['kits']), len(want))
        self.assertTrue(lk['allowUnwritten'] and M.experimental(lk))
        self.assertIn('orange_head', lk['combos'])
        self.assertEqual(M.COMBOS['orange_head']['evidence'], 'untested')   # marked untested on the page
        self.assertIn('not tested yet', M.COMBOS['orange_head']['note'])

    def test_it_passes_the_check_with_the_allow_only(self):
        lk = next(x for x in M.LOOKS if x['id'] == 'j-co-mascot-orange')
        got = X.check(T.save(), {'jason': {'slots': {EMPTY: M.target(lk)}}})['jason'][EMPTY]
        self.assertEqual(set(got) - set(X.ALLOWED_CODES), set())


class Page(unittest.TestCase):
    def test_app_flags_and_says_why(self):
        st = APP[APP.index('  function w3eStatus('):]
        st = st[:st.index('\n  }\n')]
        self.assertIn("c?.noShow?.includes(id) && oeTargetXbox()) return {k: 'no', why: 'noshow'}", st.split('\n')[1])   # 1.64.0: Xbox only
        self.assertIn("if (has('not_shown')) return {k: 'no', why: 'noshow'};", APP)
        self.assertIn("st.why === 'noshow' ? ['is-no', 'sign-caution', 'Won’t show in the game', esc('%s')]" % WHY, APP)
        self.assertIn("'hides_outfit', 'bad_state', 'not_shown']", APP)          # OE_PIECE: Take it off
        for t in NEW_TEXT[3:]:
            self.assertIn(t, APP)
        self.assertRegex(APP, r"\|hides_outfit\|not_shown\|")                       # the outfit's problem card family

    def test_new_wardrobe_refuses_it_before_and_after_the_check(self):
        self.assertIn("'garment_dropped', 'not_shown',", BUILDER.split('const HARD = ', 1)[1].split('\n', 1)[0])
        self.assertIn("if (C.noShow.has(id) && targetXbox()) return {s: 'refused', code: 'not_shown'};", BUILDER)   # 1.64.0: Xbox only
        self.assertIn("case 'not_shown': text = '%s'" % WHY, BUILDER)

    def test_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for t in NEW_TEXT:
            self.assertNotIn('—', t)
        for lang, d in LANGS.items():
            for t in NEW_TEXT:
                with self.subTest(lang=lang, text=t[:30]):
                    self.assertTrue(d.get(t), 'missing')
                    self.assertNotIn('—', d[t])


if __name__ == '__main__':
    unittest.main()
