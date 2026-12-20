"""Fix Lucia's look after a story hairstyle (engine/lookrepair.py, 1.51.0, experimental) and the story-hair write's
1.51.0 guard (storyhair._never_hair). On test_outfits' small synthetic save (nothing here comes from a real save), and on
a player's save from issue #116 when it is on this machine: piercings left in her looks that she isn't wearing come out,
a story style left in another state goes back to BASE, and nothing else changes. 1.52.0: stray piercings she doesn't
own come out of her outfits too (the saved-outfit slots and the outfit she has on), story earrings and owned ones stay."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import hairdata
import items
import lookrepair as L
import money as M
import player as P
import savedit
import storyhair as H
import test_outfits as T

BASE = 0x44e21c90
LOOK, LOOK2 = 0x3db5f65a, 0x2750d0b2                    # two of her game records that carry her hair
STYLE, COLOUR = 0xae3555cf, 0x42a9a6b5                  # a barber style and colour of hers
PIER = sorted(h for h, e in items.ITEMS.items() if e['k'] == 'piercing' and 'L' in e['c'] and e['l'] == 4)
STRAY, KEPT = PIER[0], PIER[1]                          # two catalogue piercings of hers
OUTFIT = 0x9dc7a0b3                                     # a saved-outfit slot (1.52.0: loses a stray piercing too)
WORN = 0x9d26590d                                       # the game slot she wears (ActiveOutfitSlot in the fixture)
OTHER = 0x5981c47e                                      # a StateName other than BASE


HEAD = 0x9b098d4e                                       # her head kit (lookrepair.HEADS)
FACE, ODD = 0x13cbed55, 0xa714bf1a                      # two more looks of hers, for the 1.52.0 cases


def looks(extra_style_state=None, worn_kits=(), extra=None):
    hair = [(STYLE, BASE), (COLOUR, BASE)]
    rec = {LOOK: ([(0x239be3cc, BASE), (STRAY, BASE)] + hair, 0, 0),
           LOOK2: ([(STRAY, BASE), (KEPT, BASE)] + hair, 0, 0),
           OUTFIT: ([(STRAY, BASE), (0x239be3cc, BASE)], T.OUTFIT, 0),
           WORN: (list(worn_kits) or [(0x239be3cc, BASE)], 0, 0)}
    if extra_style_state:
        rec[0x13cbed55] = ([(0xa187dec1, extra_style_state), (COLOUR, BASE)], 0, 0)
    rec.update(extra or {})
    return T.appearance(lucia=rec, jason={LOOK: ([(STRAY, BASE), (0xcce8414e, BASE)], 0, 0)})


def save(worn_flag=(), owned=(), active=None, **kw):
    """The fixture, KEPT (and owned) owned by Lucia (a wardrobe row), flagged worn when listed in worn_flag; active: the
    record her ActiveOutfitSlot names (the fixture's own: WORN)."""
    b = T.save(lucia_owned=['%08x' % h for h in (KEPT,) + tuple(owned)], app=looks(**kw))
    if active is not None:
        b = with_active(b, active)
    if worn_flag:
        s = fl.Save(b)
        doc = json.loads(s.text(M.SEC_INV))
        inv = doc[fl.CODE][fl.key(M.SEC_INV)][P.K_INVENTORIES][0]
        lst = inv[M.K_SUBLISTS[2]]
        ids = lst[M.K_ITEM]['$data'] if isinstance(lst[M.K_ITEM], dict) else lst[M.K_ITEM]
        lst[M.K_FLAG] = [i & 0xffffffff in worn_flag for i in ids]
        s.set_text(M.SEC_INV, json.dumps(doc, separators=(',', ':')).encode())
        b = s.build()
    return b


def with_active(b, slot):
    """The save with Lucia's ActiveOutfitSlot (and PreferredActiveOutfitSlot) naming slot."""
    s = fl.Save(b)
    t = s.text(P.LOOKS)
    at = t.index(b'"$key":"0x%08x"' % P.OUTFIT_KEY['lucia'])
    old = b'{"$data":"0x%08x"}' % WORN
    s.set_text(P.LOOKS, t[:at] + t[at:].replace(old, b'{"$data":"0x%08x"}' % slot, 2))
    return s.build()


def kits(b, who, slot):
    doc = json.loads(fl.Save(b).text(P.LOOKS))
    e = next(x for x in doc[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY[who])
    r = next(r for r in e[P.K_SAVED] if int(r['$key'], 16) == slot)
    return [(int(k[P.K_KIT]['$data'], 16), int(k[P.K_KIT_STATE]['$data'], 16)) for k in r[P.K_KITS]]


class Repair(unittest.TestCase):
    def test_a_stray_piercing_comes_out_of_her_hair_looks(self):
        b = save()
        r = L.read(b)
        self.assertIsNone(r['problem'])
        self.assertEqual(sorted((x['record'], x['kit'], x['action'], x['where']) for x in r['lucia']),
                         sorted([('%08x' % LOOK, '%08x' % STRAY, 'removed', 'look'), ('%08x' % LOOK2, '%08x' % STRAY, 'removed', 'look'),
                                 ('%08x' % LOOK2, '%08x' % KEPT, 'removed', 'look'),
                                 ('%08x' % OUTFIT, '%08x' % STRAY, 'removed', 'outfit')]))     # 1.52.0: not hers to wear
        out, log = L.apply(b)
        self.assertEqual(kits(out, 'lucia', LOOK), [(0x239be3cc, BASE), (STYLE, BASE), (COLOUR, BASE)])
        self.assertEqual(kits(out, 'lucia', LOOK2), [(STYLE, BASE), (COLOUR, BASE)])
        self.assertEqual(kits(out, 'lucia', OUTFIT), [(0x239be3cc, BASE)])                     # the outfit's garment stays
        self.assertEqual(kits(out, 'jason', LOOK), kits(b, 'jason', LOOK))                     # Jason: as he was
        self.assertEqual([(x['label'], x['from']) for x in log], [('Piercings taken out of her looks (Lucia)', 3),
                                                                   ('Piercings taken out of her outfits (Lucia)', 1)])
        self.assertEqual(L.apply(out), (out, []))                                             # again: nothing
        s0, s1 = fl.Save(b), fl.Save(out)
        for i, (x, y) in enumerate(zip(s0.secs, s1.secs)):
            if i != s0.index(P.LOOKS):
                self.assertEqual(x, y)

    def test_what_she_wears_stays(self):
        # in the outfit she has on (a piercing she owns), or marked worn in her wardrobe: kept, in her looks and outfits
        b = save(worn_flag={KEPT}, owned=(STRAY,), worn_kits=[(STRAY, BASE)])
        self.assertEqual(L.read(b)['lucia'], [])
        self.assertEqual(L.apply(b), (b, []))

    def test_a_story_style_left_in_another_state(self):
        b = save(worn_flag={KEPT}, owned=(STRAY,), worn_kits=[(STRAY, BASE)], extra_style_state=OTHER)
        self.assertEqual([(x['kit'], x['state'], x['action']) for x in L.read(b)['lucia']], [('a187dec1', '5981c47e', 'base')])
        out, log = L.apply(b)
        self.assertEqual(kits(out, 'lucia', 0x13cbed55), [(0xa187dec1, BASE), (COLOUR, BASE)])
        self.assertEqual(len(out), len(b))
        self.assertIn('base state', log[0]['label'])

    def test_through_story_hair_and_the_save_pipeline(self):
        b = save()
        out, log = savedit.apply(b, {'storyHair': {'lucia': {'repair': True}}})
        self.assertEqual(out, L.apply(b)[0])
        out2, log2 = H.apply(b, {'lucia': {'repair': True, 'style': 'a187dec1', 'colour': 'keep'}})
        self.assertEqual(kits(out2, 'lucia', LOOK), [(0x239be3cc, BASE), (0xa187dec1, BASE), (COLOUR, BASE)])
        self.assertEqual([x['feature'] for x in log2], ['lookrepair', 'lookrepair', 'storyhair'])
        with self.assertRaises(fl.FeatureError) as e:
            H.apply(b, {'lucia': {'repair': 'yes'}})
        self.assertEqual(str(e.exception), 'bad_request')
        self.assertIn('repair', H.read(b))

    def test_unknown_shapes_are_refused(self):
        b = save()
        s = fl.Save(b)
        t = s.text(P.LOOKS)
        kit = b'{"$0x65121749":{"$data":"0x%08x"},"$0x3eaddcd7":{"$data":"0x44e21c90"}}' % 0x239be3cc
        at = t.index(b'"$key":"0x%08x"' % P.OUTFIT_KEY['lucia'])
        i = t.index(kit, t.index(b'"0x%08x"' % LOOK, at))
        s.set_text(P.LOOKS, t[:i] + b'{"$0x3eaddcd7":{"$data":"0x44e21c90"},"$0x65121749":{"$data":"0x239be3cc"}}' + t[i + len(kit):])
        odd = s.build()
        self.assertEqual(L.read(odd)['problem'], 'look_layout')
        with self.assertRaises(fl.FeatureError) as e:
            L.apply(odd)
        self.assertEqual((str(e.exception), e.exception.detail), ('look_layout', '%08x' % LOOK))
        s = fl.Save(b)
        s.set_text(M.SEC_INV, b'{"CodeSaveBlock":{}}')
        self.assertEqual(L.read(s.build())['problem'], 'items_layout')


class FaceLooks(unittest.TestCase):
    """1.52.0 (presidentsdaughter, 6 Dec 2026): a stray piercing sits in her looks with her head and hair. A face look
    storyhair skips (two styles) still loses it, with its hair as it was; a skipped look without her head stays."""
    def test_a_skipped_face_look_loses_only_the_piercing(self):
        two = [(HEAD, BASE), (STYLE, BASE), (0xa187dec1, BASE), (COLOUR, BASE)]
        b = save(worn_flag={KEPT}, worn_kits=[(KEPT, BASE)],
                 extra={FACE: ([(HEAD, BASE), (STRAY, BASE), (STYLE, BASE), (0xa187dec1, BASE), (COLOUR, BASE)], 0, 0),
                        ODD: ([(STRAY, BASE), (STYLE, BASE), (0xa187dec1, BASE)], 0, 0)})
        self.assertIn(('%08x' % FACE, 'two_styles'), [(x['record'], x['reason']) for x in H.read(b)['characters'][0]['skipped']])
        r = L.read(b)
        self.assertIsNone(r['problem'])
        self.assertIn(('%08x' % FACE, '%08x' % STRAY, 'removed'), [(x['record'], x['kit'], x['action']) for x in r['lucia']])
        self.assertNotIn('%08x' % ODD, [x['record'] for x in r['lucia']])
        out, log = L.apply(b)
        self.assertEqual(kits(out, 'lucia', FACE), two)                                       # its hair: as it was
        self.assertEqual(kits(out, 'lucia', ODD), kits(b, 'lucia', ODD))                      # no head: as it was
        self.assertEqual(kits(out, 'lucia', OUTFIT), [(0x239be3cc, BASE)])
        self.assertEqual(L.apply(out), (out, []))

    def test_a_skipped_face_look_with_an_odd_kit_is_left_as_before(self):
        b = save(worn_flag={KEPT}, worn_kits=[(KEPT, BASE)],
                 extra={FACE: ([(HEAD, BASE), (STRAY, BASE), (STYLE, BASE), (0xa187dec1, BASE)], 0, 0)})
        s = fl.Save(b)
        t = s.text(P.LOOKS)
        kit = b'{"$0x65121749":{"$data":"0x%08x"},"$0x3eaddcd7":{"$data":"0x44e21c90"}}' % HEAD
        at = t.index(b'"0x%08x"' % FACE, t.index(b'"$key":"0x%08x"' % P.OUTFIT_KEY['lucia']))
        i = t.index(kit, at)
        s.set_text(P.LOOKS, t[:i] + b'{"$0x3eaddcd7":{"$data":"0x44e21c90"},"$0x65121749":{"$data":"0x%08x"}}' % HEAD + t[i + len(kit):])
        odd = s.build()
        self.assertNotIn('%08x' % FACE, [x['record'] for x in L.read(odd)['lucia']])
        out, _ = L.apply(odd)
        self.assertEqual(kits(out, 'lucia', FACE), kits(odd, 'lucia', FACE))


# presidentsdaughter's 6 (1.52.0): Left and Right Brow Hoop, Right Tragus Stud, Septum Ring & Studs, Left Upper Lobe Studs,
# Right Beauty Mark Stud, catalogue piercings she has no wardrobe row for
SIX = (0x1f6e891f, 0xdbf362ab, 0x86c2d59b, 0x0e31cc9f, 0x695465d5, 0x1a6c4856)
EAR = 0x4f4a1246                                        # Large Hoop Earrings: the story outfits' own earrings
STORY_OUTFIT = [(0x16a1d0f0, BASE), (0xf92ec956, BASE), (0xc616dc84, BASE), (EAR, BASE), (0x6539db49, BASE)]
OUTFIT2 = 0xe251a9c6                                    # another saved-outfit slot


class OutfitPiercings(unittest.TestCase):
    """1.52.0 (presidentsdaughter, 6 Dec 2026): after the repair took 6 piercings out of her look, they came back on a
    reload only while she wore a story outfit. A synthetic save in that state: her looks already clean, the 6 in the saved
    outfit she has on (an off-shoulder top, denim shorts, sandals and the story's hoop earrings) and in the game's copy
    of it."""
    def her_save(self, look_too=False, owned=()):
        six = [(h, BASE) for h in SIX]
        hair = [(HEAD, BASE), (STYLE, BASE), (COLOUR, BASE)]
        return save(owned=owned, active=OUTFIT, extra={
            LOOK: (hair + (six if look_too else []), 0, 0), LOOK2: (hair, 0, 0),
            OUTFIT: (STORY_OUTFIT + six, T.OUTFIT, 0),                                     # the outfit she has on
            OUTFIT2: ([(0x239be3cc, BASE), (KEPT, BASE), (EAR, BASE)], T.OUTFIT, 0),       # one of hers: as it is
            WORN: (STORY_OUTFIT[:3] + six[:2], 0, 0)})                                     # the game's copy of it

    def test_the_six_come_out_of_the_outfit_she_has_on(self):
        b = self.her_save()
        r = L.read(b)
        self.assertIsNone(r['problem'])
        self.assertEqual(sorted((x['record'], x['kit'], x['where'], x['worn']) for x in r['lucia']),
                         sorted([('%08x' % OUTFIT, '%08x' % h, 'outfit', True) for h in SIX] +
                                [('%08x' % WORN, '%08x' % h, 'outfit', False) for h in SIX[:2]]))
        out, log = L.apply(b)
        self.assertEqual(kits(out, 'lucia', OUTFIT), STORY_OUTFIT)                # the story outfit, its earrings too
        self.assertEqual(kits(out, 'lucia', WORN), STORY_OUTFIT[:3])
        for rec in (LOOK, LOOK2, OUTFIT2):
            self.assertEqual(kits(out, 'lucia', rec), kits(b, 'lucia', rec))
        self.assertEqual(kits(out, 'jason', LOOK), kits(b, 'jason', LOOK))
        self.assertEqual([(x['label'], x['from'], x['records']) for x in log],
                         [('Piercings taken out of her outfits (Lucia)', 8, sorted(['%08x' % OUTFIT, '%08x' % WORN]))])
        self.assertEqual(L.read(out)['lucia'], [])
        self.assertEqual(L.apply(out), (out, []))                                  # again: nothing
        s0, s1 = fl.Save(b), fl.Save(out)
        for i, (x, y) in enumerate(zip(s0.secs, s1.secs)):
            if i != s0.index(P.LOOKS):
                self.assertEqual(x, y)
        self.assertEqual(len(s1.text(P.LOOKS)), len(s0.text(P.LOOKS)) - 8 * len(b',{"$0x65121749":{"$data":"0x00000000"},"$0x3eaddcd7":{"$data":"0x44e21c90"}}'))

    def test_before_the_first_repair_they_leave_her_look_and_the_outfit(self):
        # 1.52.0's repair took them out of her look only: the outfit she has on wasn't counted as worn, and kept them
        b = self.her_save(look_too=True)
        out, _ = L.apply(b)
        self.assertEqual(kits(out, 'lucia', LOOK), [(HEAD, BASE), (STYLE, BASE), (COLOUR, BASE)])
        self.assertEqual(kits(out, 'lucia', OUTFIT), STORY_OUTFIT)

    def test_owned_worn_and_story_piercings_stay(self):
        # owned (a wardrobe row: the game's wardrobe can take it off), or marked worn: in the outfit and her look
        b = self.her_save(look_too=True, owned=SIX[:3])
        out, _ = L.apply(b)
        self.assertEqual(kits(out, 'lucia', OUTFIT), STORY_OUTFIT + [(h, BASE) for h in SIX[:3]])
        self.assertEqual(kits(out, 'lucia', LOOK), [(HEAD, BASE), (STYLE, BASE), (COLOUR, BASE)] + [(h, BASE) for h in SIX[:3]])
        self.assertEqual(kits(out, 'lucia', OUTFIT2), kits(b, 'lucia', OUTFIT2))  # KEPT owned, EAR a story earring
        b = save(worn_flag={SIX[0]}, owned=(SIX[0],), extra={OUTFIT: ([(SIX[0], BASE), (0x239be3cc, BASE)], T.OUTFIT, 0)})
        self.assertNotIn('%08x' % OUTFIT, [x['record'] for x in L.read(b)['lucia']])
        self.assertTrue(L.STORY_PIERCINGS['lucia'] <= L.story_piercings('lucia'))
        self.assertIn(EAR, L.story_piercings('lucia'))
        self.assertFalse(set(SIX) & L.story_piercings('lucia'))
        self.assertEqual(L.story_piercings('jason'), frozenset())

    def test_jason_and_a_record_in_another_layout(self):
        b = self.her_save()
        s = fl.Save(b)
        t = s.text(P.LOOKS)
        kit = b'{"$0x65121749":{"$data":"0x%08x"},"$0x3eaddcd7":{"$data":"0x44e21c90"}}' % 0x16a1d0f0
        i = t.index(kit, t.index(b'"0x%08x"' % OUTFIT, t.index(b'"$key":"0x%08x"' % P.OUTFIT_KEY['lucia'])))
        s.set_text(P.LOOKS, t[:i] + b'{"$0x3eaddcd7":{"$data":"0x44e21c90"},"$0x65121749":{"$data":"0x16a1d0f0"}}' + t[i + len(kit):])
        odd = s.build()
        self.assertEqual((L.read(odd)['problem'], L.read(odd)['detail']), ('look_layout', '%08x' % OUTFIT))
        with self.assertRaises(fl.FeatureError) as e:
            L.apply(odd)
        self.assertEqual(str(e.exception), 'look_layout')
        # Jason's outfits: never his to change here
        b = T.save(app=T.appearance(lucia={}, jason={OUTFIT: ([(SIX[0], BASE), (0x239be3cc, BASE)], T.OUTFIT, 0)}))
        self.assertEqual(L.apply(b), (b, []))

    def test_through_the_save_pipeline(self):
        b = self.her_save()
        out, log = savedit.apply(b, {'storyHair': {'lucia': {'repair': True}}})
        self.assertEqual(out, L.apply(b)[0])
        self.assertEqual(H.read(out)['repair']['lucia'], [])


class Guard(unittest.TestCase):
    """The story-hair write touches only hair style and hair colour kits (1.51.0)."""
    def test_never_hair(self):
        for h in PIER[:20]:
            self.assertFalse(H.is_style(h) or H.is_colour(h))
        self.assertFalse(H.is_colour(0x83aa2aea))                 # Jason's beard colour, named like a hair colour
        old = hairdata.STYLES
        try:                                                     # a table listing a piercing by mistake changes nothing
            hairdata.STYLES = old | {STRAY}
            self.assertFalse(H.is_style(STRAY))
            b = save()
            out, _ = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'keep'}})
            self.assertIn((STRAY, BASE), kits(out, 'lucia', LOOK))
        finally:
            hairdata.STYLES = old

    def test_verify_refuses_a_non_hair_token(self):
        b = save()
        t = fl.Save(b).text(P.LOOKS)
        pos = t.index(b'%08x' % STRAY)
        with self.assertRaises(fl.FeatureError):
            H._verify(t, t[:pos] + b'a187dec1' + t[pos + 8:], [(pos, STRAY, 0xa187dec1)], 'lucia', 0xa187dec1, 'keep')


SAVE116 = '/home/helm/sandbox/issue116/save/SARC0001'


class RealSave(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(SAVE116), "the issue #116 save is not on this machine")
    def test_issue_116_save(self):
        b = open(SAVE116, 'rb').read()
        r = L.read(b)
        self.assertEqual((r['problem'], [x['action'] for x in r['lucia']]), (None, ['removed', 'removed']))
        out, log = L.apply(b)
        self.assertEqual(L.read(out)['lucia'], [])
        self.assertEqual(H.read(out)['characters'][0]['style'], H.read(b)['characters'][0]['style'])   # her hair as it was


if __name__ == '__main__':
    unittest.main()
