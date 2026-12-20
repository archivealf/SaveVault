"""Tryhard and modded outfits (engine/moddedlooks.py, 1.53.0): every look, put into a free outfit slot of the
saved-outfits test's synthetic save (nothing from a real save), passes the Outfit editor's own check without
acknowledgeUnverified or allowUntested, only the looks that say so need allowUnwritten, none holds a piece a PS5 showed
hiding an outfit or dropped, apply writes it and the record read back is the look, its share code reads back as the
look, and the page offers it (the group, Add to a free slot through the Outfit editor, the translations)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import equip
import featurelib as fl
import garmentdrops
import moddedlooks as M
import outfiteditor as X
import outfits as O
import outfitshare as S
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
FREE = '563e915a'                                       # an outfit slot, empty in the fixture


def edit(lk, slot=FREE, allow=None):
    t = M.target(lk)
    if allow is False:
        t.pop('allowUnwritten', None)
    return {lk['who']: {'slots': {slot: t}}}


def code_of(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


class Looks(unittest.TestCase):
    def test_how_many(self):
        for who in ('lucia', 'jason'):
            n = len([lk for lk in M.LOOKS if lk['who'] == who and lk.get('group') != 'costume'])
            self.assertTrue(10 <= n <= 20, (who, n))
            co = len([lk for lk in M.LOOKS if lk['who'] == who and lk.get('group') == 'costume'])
            self.assertTrue(5 <= co <= 20, (who, co))                    # 1.54.0: the costume looks
        self.assertEqual(len({lk['id'] for lk in M.LOOKS}), len(M.LOOKS))
        self.assertEqual({lk.get('group') for lk in M.LOOKS}, {None, 'costume'})

    def test_every_look_passes_the_outfit_editors_check(self):
        b = T.save()
        for lk in M.LOOKS:
            with self.subTest(lk['id']):
                got = X.check(b, edit(lk))[lk['who']][FREE]
                # nothing to acknowledge; only the allow switch's own code, and only where the look sets it
                self.assertEqual(set(got) - set(X.ALLOWED_CODES), set())
                self.assertNotIn('untested_state', got)
                if got:
                    self.assertTrue(lk.get('allowUnwritten'))

    def test_allow_unwritten_only_where_it_is_needed(self):
        b = T.save()
        for lk in M.LOOKS:
            with self.subTest(lk['id']):
                refused = code_of(lambda: X.check(b, edit(lk, allow=False)))
                if lk.get('allowUnwritten'):
                    self.assertIn(refused, ('unowned_garment', 'unverified_garment'))
                    # a costume/try-on piece away from its outfit, the SWAT/tactical armour (1.64.0, tactical_kit), or
                    # an NPC garment (1.64.0, npc_clothes: Vicki's own clothes)
                    self.assertTrue({'costume_piece', 'costume_mix', 'costume_plus', 'try_on', 'tactical_kit', 'npc_clothes'} & set(lk['combos']))
                else:
                    self.assertIsNone(refused)

    def test_never_a_ps5_proven_refusal(self):
        import outfitdata as D
        by = {o['id']: o for o in D.OUTFITS}
        for lk in M.LOOKS:
            own = {g for g, _ in by[lk['base']]['kits']} if lk['base'] else set()
            for g, st in lk['kits']:
                with self.subTest(lk['id'], garment=g):
                    self.assertNotIn(int(g, 16), X.HIDES_ANY)
                    self.assertNotIn(int(g, 16), equip.HIDES[lk['who']])
                    if g not in own:                            # a game outfit's own pieces are as the game wrote them
                        self.assertNotIn(int(g, 16), garmentdrops.DROPPED)
                        self.assertNotEqual(g, 'a66d06e4')        # in each of Jason's outfits that went missing
            self.assertEqual(len({g for g, _ in lk['kits']}), len(lk['kits']))

    def test_written_and_read_back(self):
        for lk in M.LOOKS:
            with self.subTest(lk['id']):
                b = T.save()
                out, log = X.apply(b, edit(lk))
                self.assertEqual(log[-1]['what'], 'outfits')
                t = fl.Save(out).text(O.SEC)
                kits, label, flag = X._recs(X._entry(json.loads(t), lk['who']))[int(FREE, 16)]
                self.assertEqual([[X._hex(g), X._hex(s)] for g, s in kits], lk['kits'])
                self.assertEqual((X._hex(label), flag), (M.GENERIC, 0))
                self.assertEqual(X.apply(out, edit(lk)), (out, []))       # the same again changes nothing

    def test_share_codes(self):
        r = M.read()
        for who, looks in r['looks'].items():
            for x in looks:
                with self.subTest(x['id']):
                    d = S.decode(x['code'])
                    self.assertEqual((d['character'], d['label'], d['flag'], d['kits']), (who, M.GENERIC, 0, x['target']['kits']))

    def test_experimental_and_evidence(self):
        for lk in M.LOOKS:
            with self.subTest(lk['id']):
                self.assertTrue(set(lk['combos']) <= set(M.COMBOS))
                self.assertEqual(M.experimental(lk), bool(lk.get('allowUnwritten')) or bool(lk['combos']))
        for k, c in M.COMBOS.items():
            self.assertIn(c['evidence'], ('ps5', 'game', 'untested'))
            self.assertTrue(c['note'] and '—' not in c['note'] and len(c['note']) < 160, k)
        self.assertTrue(any(not M.experimental(lk) for lk in M.LOOKS))
        self.assertEqual({lk['who'] for lk in M.LOOKS if lk.get('anime')}, {'lucia'})

    def test_built_on_whole_game_outfits(self):
        import outfitdata as D
        by = {o['id']: o for o in D.OUTFITS}
        for lk in M.LOOKS:
            if lk['base']:
                with self.subTest(lk['id']):
                    o = by[lk['base']]
                    self.assertEqual(o['who'], lk['who'])
                    # 1.57.0: less the pieces only an owner can wear (outfits.OWNED_ONLY, the Body Armor vest)
                    base = [list(k) for k in o['kits'] if k[0] not in O.OWNED_ONLY.get(o['id'], ())]
                    self.assertEqual(lk['kits'][:len(base)], base)


class Page(unittest.TestCase):
    STRINGS = ['Tryhard and modded', 'Wardrobe pieces', 'Seen on a PS5', 'In the game’s own outfits', 'Not tested yet',
               'No anime mask is in the game’s files, so this look uses the closest mask there is.',
               'Experimental looks use a combination the game’s wardrobe doesn’t offer. The game may hide such an outfit.',
               'Goes into a free outfit slot through the Outfit editor.',
               'Added to Outfit {0} in the Outfit editor. Check it, then press Save edits to this save.',
               'In Outfit {0} (Outfit editor)',
               'Looks like GTA V’s modded and tryhard outfits for Lucia: masks, gloves, all black, and pieces the wardrobe won’t put together. Each goes into a free outfit slot through the Outfit editor, with all its checks, and can be shared with a code.',
               'Looks like GTA V’s modded and tryhard outfits for Jason: masks, gloves, all black, and pieces the wardrobe won’t put together. Each goes into a free outfit slot through the Outfit editor, with all its checks, and can be shared with a code.']

    def test_the_group_and_its_path(self):
        self.assertIn('${ofModded(s, c)}', APP)
        self.assertIn("api('/api/modded-looks')", APP)
        add = APP[APP.index("if (a === 'of-mdadd')"):]
        add = add[:add.index('return;\n    }')]
        self.assertIn('oeSet(s.file, who, slot,', add)                  # the Outfit editor's own path, no other
        self.assertNotIn('ofSetDraft', add)
        self.assertIn("if (kind === 'md')", APP)                        # shareable

    def test_translations(self):
        texts = set(self.STRINGS) | {lk['title'] for lk in M.LOOKS} | {c['note'] for c in M.COMBOS.values()}
        for t in texts:
            self.assertNotIn('—', t)
        for lang, d in LANGS.items():
            for t in texts:
                with self.subTest(lang=lang, text=t):
                    self.assertTrue(d.get(t), 'missing')


if __name__ == '__main__':
    unittest.main()
