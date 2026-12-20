"""Lucia's story hairstyles (engine/storyhair.py), on small synthetic saves shaped as the game writes the characters'
SavedOutfits records (nothing here comes from a real save). Her hair is two kits, a style at catalogue slot 68146fbf
and a colour at c428c925, in each of her game records; the edit swaps the style's KitName (and with colour 'story' the
colour's) in every one of them, and nothing else: not Jason, not a saved outfit, not another section."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import os
import re
import unittest

import synth
import featurelib as fl
import gamenames
import hairdata
import money as M
import player as P
import savedit
import storyhair as H

BASE = 0x44e21c90
SHIRT = M.joaat('garment_s01_tanktopcasual_fr1_000_028')
STYLE, COLOUR = 0xae3555cf, 0x42a9a6b5                  # a catalogue (barber) style and colour of Lucia's, at their slots
OTHER_STYLE = 0xdeea2f5c                                 # another catalogue style of hers
J_STYLE, J_COLOUR = 0xcce8414e, 0xca00e972               # Jason's hair, which must never change
WAVES, BRAID, PONYTAIL, STORY_COLOUR = 0xa187dec1, 0x6680f06e, 0xc3705dc9, 0xb9691420
OUTFIT_SLOT = 0x9dc7a0b3                                 # one of the 11 saved-outfit slots
GAME_RECORDS = (0x3db5f65a, 0x13cbed55, 0x2750d0b2, 0xa714bf1a)


def record(slot, kits, label=0, state=BASE):
    return {'$key': '0x%08x' % slot,
            P.K_KITS: [{P.K_KIT: {'$data': '0x%08x' % k}, P.K_KIT_STATE: {'$data': '0x%08x' % (state if k in (STYLE, COLOUR, OTHER_STYLE) else BASE)}} for k in kits],
            '$0x890aca98': [], '$0xce95106e': {'$data': '0x%08x' % label}, '$0xd690d968': 0}


def entry(who, records):
    return {'$key': '0x%08x' % P.OUTFIT_KEY[who], P.K_SAVED: records, P.K_ACTIVE: {'$data': '0x9d26590d'}}


def lucia_records(style=STYLE, colour=COLOUR, state=BASE, extra=None):
    """Her four game records with hair (as the owner's saves have them), one without, and a named saved outfit that
    lists a hair kit of its own."""
    recs = [record(s, [SHIRT] + ([colour] if colour else []) + ([style] if style else []), state=state) for s in GAME_RECORDS]
    recs.append(record(0x1116fccb, [SHIRT]))
    recs.append(record(OUTFIT_SLOT, [SHIRT, PONYTAIL, STORY_COLOUR], label=0x845ad609))
    for i, kits in (extra or {}).items():
        recs[i] = record(GAME_RECORDS[i], kits, state=state)
    return recs


def save(lucia=None, jason=None):
    jason = jason if jason is not None else [record(s, [J_COLOUR, J_STYLE]) for s in GAME_RECORDS[:3]]
    looks = synth.code_section(P.LOOKS, {P.K_OUTFITS: [entry('jason', jason), entry('lucia', lucia if lucia is not None else lucia_records())]})
    other = synth.code_section(P.CHAR, {'$0x12345678': [1, 2, 3]})
    return synth.container([(P.CHAR, other), (P.LOOKS, looks)])


def kits_of(b, who):
    """{record slot: [KitName ints]} of one character."""
    doc = json.loads(fl.Save(b).text(P.LOOKS))
    e = next(x for x in doc[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY[who])
    return {int(r['$key'], 16): [int(k[P.K_KIT]['$data'], 16) for k in r[P.K_KITS]] for r in e[P.K_SAVED]}


def token_swap(b, swaps):
    """The PS5-tested method, done by hand: each old KitName token replaced by the new one in Lucia's game records only."""
    s = fl.Save(b)
    t = s.text(P.LOOKS)
    at = t.index(b'"$key":"0x%08x"' % P.OUTFIT_KEY['lucia'])
    stop = t.index(b'"$key":"0x%08x"' % OUTFIT_SLOT, at)
    mid = t[at:stop]
    for old, new in swaps.items():
        mid = mid.replace(b'{"$0x65121749":{"$data":"0x%08x"}' % old, b'{"$0x65121749":{"$data":"0x%08x"}' % new)
    s.set_text(P.LOOKS, t[:at] + mid + t[stop:])
    return s.build()


class Read(unittest.TestCase):
    def test_current_hair_and_styles(self):
        r = H.read(save())
        c, = r['characters']
        self.assertEqual((c['key'], c['style'], c['colour'], c['records'], c['problem']), ('lucia', '%08x' % STYLE, '%08x' % COLOUR, 4, None))
        self.assertEqual([x['id'] for x in r['styles']][:9], ['a187dec1', '6680f06e', '15a16cb0', '45cbd48b', 'f7d5f3de',
                                                          'a1d959d6', 'afbc682d', '1b4a8b04', 'c3705dc9'])
        # 1.55.0: the Tourist Trap wigs and her other story hair kits after them, none tested yet
        self.assertEqual([x['id'] for x in r['styles']][9:11], ['09ceab10', '44cb5cfa'])
        self.assertEqual(len(r['styles']), 35)
        self.assertEqual([x['tested'] for x in r['styles']], [True] * 4 + [False] * 31)   # PS5: the first four (3-4 Dec 2026)
        self.assertEqual(r['storyColour'], 'b9691420')

    def test_a_story_style_is_named(self):
        c, = H.read(save(lucia_records(style=WAVES, colour=STORY_COLOUR)))['characters']
        self.assertEqual((c['styleName'], c['colourName']), ('Chapter 2 waves', 'Story dark'))

    def test_no_hair_is_a_problem_not_an_error(self):
        c, = H.read(save(lucia_records(style=None, colour=None)))['characters']
        self.assertEqual((c['problem'], c['records']), ('no_hair', 0))


class Apply(unittest.TestCase):
    def test_swaps_style_and_colour_in_every_record(self):
        b = save()
        out, log = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        k = kits_of(out, 'lucia')
        for s in GAME_RECORDS:
            self.assertEqual(k[s], [SHIRT, STORY_COLOUR, WAVES], '%08x' % s)
        self.assertEqual([x['label'] for x in log], ['Story hairstyle (Lucia)', 'Story hair colour (Lucia)'])
        self.assertEqual((log[0]['from'], log[0]['to'], log[0]['records']), ('Cecilia Chop', 'Chapter 2 waves', 4))
        self.assertEqual(log[1]['from'], 'Intense Blonde Balayage')          # 1.52.0: the game's name

    def test_only_those_tokens_change(self):
        b = save()
        out, _ = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        self.assertEqual(out, token_swap(b, {STYLE: WAVES, COLOUR: STORY_COLOUR}))   # the PS5-tested result, byte for byte
        self.assertEqual(len(out), len(b))
        diff = [i for i, (x, y) in enumerate(zip(b, out)) if x != y]
        self.assertTrue(diff)
        self.assertLessEqual(len(diff), 8 * 2 * len(GAME_RECORDS))
        s0, s1 = fl.Save(b), fl.Save(out)
        self.assertEqual(s0.text(P.CHAR), s1.text(P.CHAR))                               # the other section as it was
        self.assertEqual(kits_of(out, 'jason'), kits_of(b, 'jason'))                      # Jason's hair as it was
        self.assertEqual(kits_of(out, 'lucia')[OUTFIT_SLOT], [SHIRT, PONYTAIL, STORY_COLOUR])   # the saved outfit as it was
        self.assertEqual(kits_of(out, 'lucia')[0x1116fccb], [SHIRT])

    def test_keep_colour(self):
        out, log = H.apply(save(), {'lucia': {'style': '6680f06e', 'colour': 'keep'}})
        for s in GAME_RECORDS:
            self.assertEqual(kits_of(out, 'lucia')[s], [SHIRT, COLOUR, BRAID])
        self.assertEqual(len(log), 1)

    def test_colour_defaults_to_keep(self):
        a, _ = H.apply(save(), {'lucia': {'style': '6680f06e'}})
        b, _ = H.apply(save(), {'lucia': {'style': '6680f06e', 'colour': 'keep'}})
        self.assertEqual(a, b)

    def test_found_by_slot_whatever_the_old_kit(self):
        # one record with another barber style, one with a story style: each record's style kit is found and swapped
        b = save(lucia_records(extra={1: [SHIRT, COLOUR, OTHER_STYLE], 2: [WAVES, SHIRT, STORY_COLOUR]}))
        out, log = H.apply(b, {'lucia': {'style': '45cbd48b', 'colour': 'story'}})
        k = kits_of(out, 'lucia')
        self.assertEqual(k[GAME_RECORDS[1]], [SHIRT, STORY_COLOUR, 0x45cbd48b])
        self.assertEqual(k[GAME_RECORDS[2]], [0x45cbd48b, SHIRT, STORY_COLOUR])
        self.assertEqual(log[0]['from'], 'Cecilia Chop; Chapter 2 waves; Straight Bob')

    def test_idempotent(self):
        edit = {'lucia': {'style': 'a187dec1', 'colour': 'story'}}
        once, _ = H.apply(save(), edit)
        twice, log = H.apply(once, edit)
        self.assertEqual(twice, once)
        self.assertEqual(log, [])

    def test_the_menu_captured_styles(self):
        for h in (0xf7d5f3de, 0xa1d959d6, 0xafbc682d, 0x1b4a8b04):
            with self.subTest(style='%08x' % h):
                b = save()
                out, _ = H.apply(b, {'lucia': {'style': '%08x' % h, 'colour': 'keep'}})
                self.assertEqual(out, token_swap(b, {STYLE: h}))

    def test_back_to_the_default_ponytail(self):
        out, _ = H.apply(save(lucia_records(style=WAVES, colour=STORY_COLOUR)), {'lucia': {'style': 'c3705dc9', 'colour': 'keep'}})
        for s in GAME_RECORDS:
            self.assertEqual(kits_of(out, 'lucia')[s], [SHIRT, STORY_COLOUR, PONYTAIL])

    def test_through_the_save_pipeline(self):
        b = save()
        out, log = savedit.apply(b, {'storyHair': {'lucia': {'style': '15a16cb0', 'colour': 'story'}}})
        self.assertEqual(out, token_swap(b, {STYLE: 0x15a16cb0, COLOUR: STORY_COLOUR}))
        self.assertEqual({x['what'] for x in log}, {'storyhair'})


class Refused(unittest.TestCase):
    def refused(self, code, b, edit):
        with self.assertRaises(fl.FeatureError) as e:
            H.apply(b, edit)
        self.assertEqual(str(e.exception), code)
        with self.assertRaises(fl.FeatureError) as e:            # and the save pipeline writes nothing either
            savedit.apply(b, {'storyHair': edit})
        self.assertEqual(str(e.exception), code)

    def test_no_hair_kit(self):
        self.refused('no_hair', save(lucia_records(style=None, colour=None)), {'lucia': {'style': 'a187dec1', 'colour': 'keep'}})

    def test_story_colour_without_a_colour_kit(self):
        self.refused('no_hair', save(lucia_records(colour=None)), {'lucia': {'style': 'a187dec1', 'colour': 'story'}})

    def test_only_a_saved_outfit_has_hair(self):
        recs = [r for r in lucia_records(style=None, colour=None)]
        self.refused('no_hair', save(recs), {'lucia': {'style': 'a187dec1'}})

    def test_two_style_kits_in_one_record(self):
        # 1.51.0: that look is skipped, byte for byte as it was, and the others are changed
        b = save(lucia_records(extra={0: [SHIRT, COLOUR, STYLE, OTHER_STYLE]}))
        out, log = H.apply(b, {'lucia': {'style': 'a187dec1'}})
        k = kits_of(out, 'lucia')
        self.assertEqual(k[GAME_RECORDS[0]], [SHIRT, COLOUR, STYLE, OTHER_STYLE])
        for sl in GAME_RECORDS[1:]:
            self.assertEqual(k[sl], [SHIRT, COLOUR, WAVES])
        self.assertEqual(log[0]['skipped'], ['%08x two_styles' % GAME_RECORDS[0]])
        # with every look like that, nothing to change, and the rule and the record are named
        only = save([record(GAME_RECORDS[0], [SHIRT, COLOUR, STYLE, OTHER_STYLE])])
        with self.assertRaises(fl.FeatureError) as e:
            H.apply(only, {'lucia': {'style': 'a187dec1'}})
        self.assertEqual((str(e.exception), e.exception.detail), ('no_hair', 'two_styles (record %08x)' % GAME_RECORDS[0]))
        c, = H.read(only)['characters']
        self.assertEqual((c['problem'], c['problemReason'], c['problemRecord']), ('no_hair', 'two_styles', '%08x' % GAME_RECORDS[0]))

    def test_hair_kit_not_at_base(self):
        # 1.51.0: a look whose hair is in another state gets the style, its state kept, its colour as the game wrote it
        b = save(lucia_records(state=0x1e2f0834))
        c, = H.read(b)['characters']
        self.assertEqual((c['problem'], c['records'], len(c['otherState'])), (None, 4, 4))
        out, log = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        doc = json.loads(fl.Save(out).text(P.LOOKS))
        e = next(x for x in doc[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY['lucia'])
        r0 = next(r for r in e[P.K_SAVED] if r['$key'] == '0x%08x' % GAME_RECORDS[0])
        self.assertEqual([(k[P.K_KIT]['$data'], k[P.K_KIT_STATE]['$data']) for k in r0[P.K_KITS]],
                         [('0x%08x' % SHIRT, '0x44e21c90'), ('0x%08x' % COLOUR, '0x1e2f0834'), ('0x%08x' % WAVES, '0x1e2f0834')])
        self.assertEqual(len(log), 1)                                  # no colour line: every colour kept
        self.assertEqual(len(log[0]['otherState']), 4)
        self.assertEqual(H.apply(out, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})[0], out)

    def test_not_a_story_style(self):
        self.refused('not_offered', save(), {'lucia': {'style': 'deea2f5c'}})

    def test_jason(self):
        self.refused('not_offered', save(), {'jason': {'style': 'a187dec1'}})

    def test_bad_requests(self):
        for edit in ({'lucia': {'style': 'a187dec1', 'colour': 'pink'}}, {'lucia': 'a187dec1'}, {'lucia': {'style': 5}}, ['lucia']):
            with self.subTest(edit=edit), self.assertRaises(fl.FeatureError) as e:
                H.apply(save(), edit)
            self.assertEqual(str(e.exception), 'bad_request')


# A late-story save (Chapter 3 on): the game has given Lucia hair the barber doesn't sell, so the item catalogue doesn't
# list it. These are the kits a game-written save past Chapter 1 holds in her base look record (4 Dec 2026).
LATE_STYLE, LATE_COLOUR = 0xa6beb8f3, 0xfc48b3fd       # 'Hair Ponytail 000 Wavy L08 000', 'Brown Light 000'
LATE_BODY, LATE_NAILS = 0x4f23a9d1, 0xe2c5d158         # her body type and nails, which must never change
BOB, LILAC = 0x9ab945d0, 0x0e566bda                   # her story bob groom_s01_hairbob_fr1_001_wavy_l05_f03_000, 'Lilac 000'
LATE_SAVE = '/home/helm/projects/gta-6-save/saves/SARC0005'


def late_records():
    """Her look records as a late-story save has them: the colour and style apart, with her nails and body type between."""
    recs = [record(s, [SHIRT, LATE_NAILS, LATE_COLOUR, LATE_BODY, LATE_STYLE]) for s in GAME_RECORDS[:2]]
    recs.append(record(0x1116fccb, [SHIRT]))
    recs.append(record(OUTFIT_SLOT, [SHIRT, PONYTAIL, STORY_COLOUR], label=0x845ad609))
    return recs


class LateStory(unittest.TestCase):
    def test_late_story_hair_is_found(self):
        c, = H.read(save(late_records()))['characters']
        self.assertEqual((c['style'], c['colour'], c['records'], c['problem']), ('a6beb8f3', 'fc48b3fd', 2, None))
        # named, not shown as a hash (1.49.0: hairdata.NAMES)
        self.assertEqual((c['styleName'], c['colourName']), ('Wavy Ponytail', 'Light Brown'))
        self.assertEqual(c['names'], {'a6beb8f3': 'Wavy Ponytail', 'fc48b3fd': 'Light Brown'})

    def test_story_bob_and_lilac_are_named(self):
        c, = H.read(save(lucia_records(extra={0: [SHIRT, LILAC, BOB]})))['characters']
        self.assertEqual((c['styleName'], c['colourName']), ('Undercut Curly Bob', 'Lilac'))

    def test_late_story_swap(self):
        b = save(late_records())
        out, log = H.apply(b, {'lucia': {'style': '6680f06e', 'colour': 'story'}})
        k = kits_of(out, 'lucia')
        for s in GAME_RECORDS[:2]:
            self.assertEqual(k[s], [SHIRT, LATE_NAILS, STORY_COLOUR, LATE_BODY, BRAID])
        self.assertEqual(out, token_swap(b, {LATE_STYLE: BRAID, LATE_COLOUR: STORY_COLOUR}))
        self.assertEqual((log[0]['from'], log[1]['from']), ('Wavy Ponytail', 'Light Brown'))
        self.assertEqual(H.apply(out, {'lucia': {'style': '6680f06e', 'colour': 'story'}})[0], out)

    def test_base_record_hair_the_catalogue_doesnt_know(self):
        # 1.48.0 showed the other records' barber bob as her hair and changed only them; now each record is found
        b = save(lucia_records(extra={0: [SHIRT, LILAC, BOB]}))
        c, = H.read(b)['characters']
        self.assertEqual((c['style'], c['colour'], c['records']), ('9ab945d0', '0e566bda', 4))
        out, _ = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        for s in GAME_RECORDS:
            self.assertEqual(kits_of(out, 'lucia')[s][-2:], [STORY_COLOUR, WAVES], '%08x' % s)

    def test_jason_shaped_colours_in_one_record_keep_their_colours(self):
        # beard and brow colours share the hair colours' names; two in one of her records is not a layout to guess at:
        # 1.51.0 left that look as it was; 1.58.0 changes its style and leaves its two colours as they are (the others
        # are changed as before)
        b = save(lucia_records(extra={0: [SHIRT, COLOUR, LATE_COLOUR, STYLE]}))
        out, _ = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        self.assertEqual(kits_of(out, 'lucia')[GAME_RECORDS[0]], [SHIRT, COLOUR, LATE_COLOUR, WAVES])
        self.assertEqual(kits_of(out, 'lucia')[GAME_RECORDS[1]], [SHIRT, STORY_COLOUR, WAVES])

    @unittest.skipUnless(os.path.exists(LATE_SAVE), "the late-story save is not on this machine")
    def test_real_late_story_save(self):
        b = open(LATE_SAVE, 'rb').read()
        c, = H.read(b)['characters']
        self.assertEqual((c['style'], c['colour'], c['problem']), ('a6beb8f3', 'fc48b3fd', None))
        self.assertEqual((c['styleName'], c['colourName']), ('Wavy Ponytail', 'Light Brown'))
        self.assertEqual(c['names']['a6beb8f3'], 'Wavy Ponytail')
        out, _ = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        c, = H.read(out)['characters']
        self.assertEqual((c['style'], c['colour']), ('a187dec1', 'b9691420'))


KEPT_SAVE = '/home/helm/projects/gta-6-save/saves/robinguy-fixed/SARC0005'
MODDED_SAVE = '/home/helm/projects/gta-6-save/saves/SARC0002'


def raw_save(lucia_text):
    """A save whose Lucia entry's SavedOutfits is the given JSON text (for kit layouts json.dumps wouldn't write)."""
    b = save()
    s = fl.Save(b)
    t = s.text(P.LOOKS)
    at = t.index(b'"$key":"0x%08x"' % P.OUTFIT_KEY['lucia'])
    a = t.index(b'"%s":' % P.K_SAVED.encode(), at) + len(P.K_SAVED) + 3
    depth, i = 0, a
    while True:
        depth += {ord('['): 1, ord(']'): -1}.get(t[i], 0)
        i += 1
        if depth == 0:
            break
    s.set_text(P.LOOKS, t[:a] + lucia_text + t[i:])
    return s.build()


class Variants(unittest.TestCase):
    """1.51.0 (presidentsdaughter, "Lucia's hair in this save doesn't look the way Save Garage expects"): the save shapes
    the 86 saves on the development machine show, and the ones the reader must not guess at, each with its reason."""

    def test_a_mission_look_in_another_state(self):
        # as in two players' saves (saves/SARC0005 (1), robinguy-fixed): her look a714bf1a holds the story ponytail
        # a6beb8f3 at StateName 5981c47e with the story colour; the other three looks are at BASE
        recs = lucia_records()
        recs[3] = record(GAME_RECORDS[3], [SHIRT, STORY_COLOUR, LATE_STYLE], state=0x5981c47e)
        recs[3][P.K_KITS][2][P.K_KIT_STATE]['$data'] = '0x5981c47e'
        b = save(recs)
        c, = H.read(b)['characters']
        self.assertEqual((c['problem'], c['records'], c['style']), (None, 4, '%08x' % STYLE))
        self.assertEqual(c['otherState'], [{'record': '%08x' % GAME_RECORDS[3], 'kit': '%08x' % LATE_STYLE, 'state': '5981c47e'}])
        out, log = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        k = kits_of(out, 'lucia')
        for sl in GAME_RECORDS[:3]:
            self.assertEqual(k[sl], [SHIRT, STORY_COLOUR, WAVES])
        self.assertEqual(k[GAME_RECORDS[3]], [SHIRT, STORY_COLOUR, WAVES])           # the style, at its own state
        self.assertIn('"$0x65121749":{"$data":"0x%08x"},"$0x3eaddcd7":{"$data":"0x5981c47e"}' % WAVES, fl.Save(out).text(P.LOOKS).decode())
        self.assertEqual(out, token_swap_only(token_swap_only(b, {STYLE: WAVES, COLOUR: STORY_COLOUR}, GAME_RECORDS[:3]),
                                              {LATE_STYLE: WAVES}, GAME_RECORDS[3:]))
        self.assertEqual(log[0]['records'], 4)

    def test_one_look_only(self):
        # the saves surveyed hold one to four looks with hair; with only the base look, that one is swapped
        b = save([record(GAME_RECORDS[0], [SHIRT, COLOUR, STYLE]), record(OUTFIT_SLOT, [SHIRT, PONYTAIL, STORY_COLOUR], label=0x845ad609)])
        out, _ = H.apply(b, {'lucia': {'style': '1b4a8b04', 'colour': 'keep'}})
        self.assertEqual(kits_of(out, 'lucia')[GAME_RECORDS[0]], [SHIRT, COLOUR, 0x1b4a8b04])
        self.assertEqual(kits_of(out, 'lucia')[OUTFIT_SLOT], [SHIRT, PONYTAIL, STORY_COLOUR])

    def test_other_kit_layouts(self):
        kit = lambda h, extra='': ('{"$0x3eaddcd7":{"$data":"0x44e21c90"}%s,"$0x65121749":{"$data":"0x%08x"}}' % (extra, h))
        recs = ','.join('{"$key":"0x%08x","%s":[%s,%s,%s],"$0x890aca98":[],"$0xce95106e":{"$data":"0x00000000"},"$0xd690d968":0}'
                        % (sl, P.K_KITS, kit(SHIRT, ',"$0x11111111":1'), kit(COLOUR), kit(STYLE)) for sl in GAME_RECORDS)
        b = raw_save(('[' + recs + ']').encode())
        c, = H.read(b)['characters']
        self.assertEqual((c['problem'], c['style'], c['colour'], c['records']), (None, '%08x' % STYLE, '%08x' % COLOUR, 4))
        out, _ = H.apply(b, {'lucia': {'style': '6680f06e', 'colour': 'story'}})
        self.assertEqual(kits_of(out, 'lucia')[GAME_RECORDS[0]], [SHIRT, STORY_COLOUR, BRAID])
        self.assertEqual(len(out), len(b))
        # a hair kit whose KitName isn't written the game's way (upper-case digits) is not guessed at
        bad = raw_save(('[{"$key":"0x%08x","%s":[{"$0x65121749":{"$data":"0x%08X"},"$0x3eaddcd7":{"$data":"0x44e21c90"}}],'
                        '"$0x890aca98":[],"$0xce95106e":{"$data":"0x00000000"},"$0xd690d968":0}]' % (GAME_RECORDS[0], P.K_KITS, STYLE)).encode())
        c, = H.read(bad)['characters']
        self.assertEqual((c['problem'], c['problemReason'], c['problemRecord']), ('no_hair', 'kit_layout', '%08x' % GAME_RECORDS[0]))

    def test_reasons(self):
        two = save(lucia_records(extra={0: [SHIRT, COLOUR, STYLE, OTHER_STYLE]}))
        self.assertEqual(H.read(two)['characters'][0]['skipped'], [{'record': '%08x' % GAME_RECORDS[0], 'reason': 'two_styles'}])
        cols = save(lucia_records(extra={0: [SHIRT, COLOUR, LATE_COLOUR, STYLE]}))
        c = H.read(cols)['characters'][0]                                    # 1.58.0: not skipped, its colours named
        self.assertEqual((c['skipped'], c['twoColours']), ([], [{'record': '%08x' % GAME_RECORDS[0], 'kits': ['%08x' % COLOUR, '%08x' % LATE_COLOUR]}]))
        rec = lucia_records()
        del rec[1][P.K_KITS]                                                 # a look without its kits list
        c, = H.read(save(rec))['characters']
        self.assertEqual((c['problem'], c['records'], c['skipped']), (None, 3, [{'record': '%08x' % GAME_RECORDS[1], 'reason': 'record_layout'}]))
        none = save(lucia_records(style=None))
        self.assertEqual([H.read(none)['characters'][0][k] for k in ('problem', 'problemReason')], ['no_hair', 'style_unknown'])
        with self.assertRaises(fl.FeatureError) as e:
            H.apply(none, {'lucia': {'style': 'a187dec1'}})
        self.assertEqual((str(e.exception), e.exception.detail), ('no_hair', 'style_unknown'))

    def test_a_piercing_is_never_hair(self):
        # Discord (Patch): "a random piercing in her hair". No catalogue piercing, wherever it sits, is a style or colour
        pier = [h for h, e in H.items.ITEMS.items() if e['k'] == 'piercing']
        self.assertTrue(pier)
        self.assertFalse([h for h in pier if H.is_style(h) or H.is_colour(h)])
        b = save(lucia_records(extra={0: [SHIRT, pier[0], COLOUR, STYLE]}))
        out, _ = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        self.assertEqual(kits_of(out, 'lucia')[GAME_RECORDS[0]], [SHIRT, pier[0], STORY_COLOUR, WAVES])

    def test_entries(self):
        looks = lambda entries: synth.container([(P.LOOKS, synth.code_section(P.LOOKS, {P.K_OUTFITS: entries}))])
        jason = entry('jason', [record(GAME_RECORDS[0], [J_COLOUR, J_STYLE])])
        missing = looks([jason])
        twice = looks([jason, entry('lucia', lucia_records()), entry('lucia', lucia_records())])
        self.assertEqual(H.read(missing)['characters'][0]['problemReason'], 'entry_missing')
        self.assertEqual(H.read(twice)['characters'][0]['problemReason'], 'entry_twice')
        for b, why in ((missing, 'entry_missing'), (twice, 'entry_twice')):
            with self.assertRaises(fl.FeatureError) as e:
                H.apply(b, {'lucia': {'style': 'a187dec1'}})
            self.assertEqual((str(e.exception), e.exception.detail), ('hair_layout', why))

    @unittest.skipUnless(os.path.exists(KEPT_SAVE), 'the players\' saves are not on this machine')
    def test_real_saves(self):
        b = open(KEPT_SAVE, 'rb').read()
        c, = H.read(b)['characters']
        self.assertEqual((c['problem'], c['records'], [k['record'] for k in c['otherState']]), (None, 4, ['a714bf1a']))
        out, _ = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        c2, = H.read(out)['characters']
        self.assertEqual((c2['style'], c2['colour'], c2['styles']), ('a187dec1', 'b9691420', ['a187dec1']))
        self.assertEqual(c2['otherState'], [{'record': 'a714bf1a', 'kit': 'a187dec1', 'state': '5981c47e'}])
        if os.path.exists(MODDED_SAVE):                    # a colour and no hairstyle Save Garage knows
            c, = H.read(open(MODDED_SAVE, 'rb').read())['characters']
            self.assertEqual((c['problem'], c['problemReason'], c['colour']), ('no_hair', 'style_unknown', '1121b4aa'))



def token_swap_only(b, swaps, slots):
    """token_swap, in the given records only."""
    s = fl.Save(b)
    t = s.text(P.LOOKS)
    at = t.index(b'"$key":"0x%08x"' % P.OUTFIT_KEY['lucia'])
    for sl in slots:
        a = t.index(b'"$key":"0x%08x"' % sl, at)
        z = t.index(b'"$0xd690d968"', a)
        mid = t[a:z]
        for old, new in swaps.items():
            mid = mid.replace(b'{"$0x65121749":{"$data":"0x%08x"}' % old, b'{"$0x65121749":{"$data":"0x%08x"}' % new)
        t = t[:a] + mid + t[z:]
    s.set_text(P.LOOKS, t)
    return s.build()


class Names(unittest.TestCase):
    """hairdata.NAMES (tools/gen_hairnames.py): a readable name for every hair kit storyhair can find."""
    def test_every_kit_is_named(self):
        self.assertEqual(set(hairdata.NAMES), {'%08x' % h for h in hairdata.STYLES | hairdata.COLOURS})
        for x, n in hairdata.NAMES.items():
            self.assertTrue(isinstance(n, str) and n == n.strip() and '0x' not in n and '\u2014' not in n, x)

    def test_style_names_read_as_type_texture_length_style(self):
        rx = re.compile(r"[A-Z][a-z]+( [a-z]+)?, (straight|wavy|curly|braided|twisted) \((shaved|very short|short|ear length|"
                        r"chin length|shoulder length|collarbone length|long|very long)\), style \d+(, fringe \d)?(, variant \d+)?"
                        r"( \([^)]+\))?")
        story = {i for i, _, _, _ in H.STYLES}
        for h in hairdata.STYLES:
            x = '%08x' % h
            if x not in story:
                self.assertRegex(hairdata.NAMES[x], rx)
        self.assertEqual(hairdata.NAMES['ae3555cf'], 'Bob, wavy (shoulder length), style 6')   # groom_s01_hairbob_fr1_006_wavy_l06_000
        self.assertEqual(hairdata.NAMES['79c71a69'], 'Cornrows, braided (collarbone length), style 4 (Cooties)')

    def test_colour_names_are_the_games_labels(self):
        for h in hairdata.COLOURS:
            self.assertRegex(hairdata.NAMES['%08x' % h], r'^[A-Z][a-z]+( [A-Z][a-z]+)? \d{3}$')

    def test_name_order(self):
        self.assertEqual(H.name(WAVES), 'Chapter 2 waves')                 # a story style keeps its own name
        self.assertEqual(H.name(STORY_COLOUR), 'Story dark')
        self.assertEqual(H.name(LATE_STYLE), 'Wavy Ponytail')   # 1.52.0: the game's name
        self.assertIsNone(H.name(SHIRT))

    def test_the_games_own_names_come_first(self):
        # 1.52.0: a hair kit the game's item database names reads by the game's name (gamenames.py)
        self.assertEqual(H.name(0xafa8b4c2), 'Intense Dark Brown')          # the barber's colour, was 'Brown Dark 001'
        self.assertEqual(H.name(0x04978c49), 'Long Straight Ponytail')      # was 'Ponytail, straight (long), style 36'
        self.assertEqual(H.name(WAVES), 'Chapter 2 waves')                 # the game has no name for a story style

    def test_names_decide_nothing(self):
        # display only: with no names at all, the same kits are found and the same bytes written
        b = save(late_records())
        edit = {'lucia': {'style': '6680f06e', 'colour': 'story'}}
        want = H.apply(b, edit)[0]
        old, old_game = hairdata.NAMES, gamenames.ITEMS
        try:
            hairdata.NAMES, gamenames.ITEMS = {}, {}
            c, = H.read(b)['characters']
            self.assertEqual((c['style'], c['colour'], c['styleName'], c['names']), ('a6beb8f3', 'fc48b3fd', None, {}))
            out, log = H.apply(b, edit)
            self.assertEqual(out, want)
            self.assertEqual((log[0]['from'], log[1]['from']), ('a6beb8f3', 'fc48b3fd'))
        finally:
            hairdata.NAMES, gamenames.ITEMS = old, old_game


class App(unittest.TestCase):
    def test_patch_edits_and_summary(self):
        import app
        edits = app.patch_edits({'storyHair': {'lucia': {'style': 'a187dec1', 'colour': 'story'}}})
        self.assertEqual(edits['storyHair'], {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        with self.assertRaises(ValueError):
            app.patch_edits({'storyHair': ['lucia']})
        _, log = savedit.apply(save(), edits)
        self.assertEqual([c['label'] for c in app.summarize(log)], ['Story hairstyle (Lucia)', 'Story hair colour (Lucia)'])


WEB3D = '/home/helm/sandbox/gamefiles/web3d/manifest.json'


class Preview(unittest.TestCase):
    """1.51.0: each story hairstyle and her current hair get a View in 3D button from the Save Garage 3D assets (the web3d
    export holds the game's hair models by hair kit) or GTA VI Explorer; the page reads the export's hair entries."""
    def test_page_wiring(self):
        app = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        for s in ("const view3d = (id, name, compact = true) => id ? (m3dBtn('garment', id, {title: name, sub: T('Lucia’s hair'), compact, wear: true}) || '') : '';",
                  "j.garments.filter(g => g && g.slot === 'hair' && typeof g.item_id === 'string')",
                  # 1.51.0 polish: the button sits in the card's own action row (none where a style has no model), the
                  # dialog opens with the hair on Lucia, and a kit the export has twice uses its biggest file
                  '${b3d ? `<div class="sh-acts">${b3d}</div>` : \'\'}', "wear = wearable && info.wear === '1'",
                  "(a.slot === 'hair' && b.slot === 'hair' ? (Number(b.bytes) || 0) - (Number(a.bytes) || 0) : 0)",
                  "thumbs/hair/manifest.json", 'function shDetails(c) {'):
            self.assertIn(s, app)

    @unittest.skipUnless(os.path.exists(WEB3D), 'the web3d export is not on this machine')
    def test_every_story_style_has_a_model(self):
        m = json.load(open(WEB3D))
        hair = {g['item_id'] for g in m['garments'] if g.get('character') == 'lucia' and g.get('slot') == 'hair' and g.get('file')}
        self.assertEqual({i for i, _, _, _ in H.STYLES} - hair, set())


if __name__ == '__main__':
    unittest.main()
