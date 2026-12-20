"""1.57.0, a Discord thread (elputoshars on Xbox, and a second player; GitHub #211 on Xbox too): Lucia's ready-made "The
Cartel Heist", added to a save with free outfit slots, never showed in her wardrobe, while Jason's "The Cartel Heist"
added the same way did, and the page offered no choice of slot for hers as it did for his.

The cause (outfits.py PIECES ONLY AN OWNER CAN WEAR): her record holds aa9decef, the Body Armor vest the gun shop sells
her (player.VEST), an item of the game's item database that Save Garage can't give; every PS5 test that listed the outfit
ran on a save where she owned it. His holds a costume colour of his armour that is no item. So a piece like that is
written only for a character who owns it, and the outfit goes in without it otherwise: the rest of the record exactly as
bundled, into a listed slot, as a working Lucia outfit is. The slot choice: an empty slot under Your outfit slots now
offers the ready-made outfits ('place' into it), not only a slot in use. On test_outfits' synthetic save, wrapped as an
Xbox save (xboxsave.py, made-up keys), and on a real game-written save without a vest when it is on this machine (read
only)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import os
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import moddedlooks as M
import outfitdata as D
import outfiteditor as X
import outfits as O
import player
import savedit
import xboxsave
import test_outfits as T
import test_xboxsave as XT

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
HEIST = O.BY_ID['l-e251a9c6-ps5']                               # Lucia's ready-made The Cartel Heist (PS5-tested)
JHEIST = O.BY_ID['j-6d89bedc-ps5']                              # Jason's, which showed for the same player
WORKING = O.BY_ID['l-9dc7a0b3-ps5']                             # Lucia's Mall Rats: a PS5-tested outfit without the vest
VEST = 'aa9decef'                                               # garment_s01_armortorsomilitary_fr1_000_001
# a real game-written save of the second playthrough (no vest for either character), read only, when on this machine
NO_VEST_SAVE = '/home/helm/projects/gta-6-save/research_scratch/features/saves/B7a'


def rec(b, who, slot):
    t = fl.Save(b).text(O.SEC)
    return t[slice(*O._layout(t)[who][slot])]


def char(b, who):
    return next(c for c in O.read(b)['characters'] if c['key'] == who)


def game_jsav(b):
    """test_outfits' synthetic save laid out as the game writes a JSAV (test_xboxsave.jsav_like: the body the Xbox
    container needs), the same sections in the same order."""
    return XT.jsav_like(list(synth.sections(b).items()), [])


def as_xbox(jsav):
    """The JSAV as an Xbox save and back (xboxsave.py, made-up keys): what the page edits for an Xbox player."""
    xbox = xboxsave.convert(xboxsave.encode(jsav, XT.template(), XT.KEYS), XT.KEYS, xboxsave.XBOX)
    out, h = xboxsave.decode(xbox, XT.KEYS)
    assert h.version == xboxsave.XBOX
    return xbox, out


class Cause(unittest.TestCase):
    def test_the_vest_is_the_one_piece_only_an_owner_can_wear(self):
        self.assertEqual('%08x' % player.VEST['lucia'], VEST)
        self.assertEqual(O.OWNED_ONLY['l-e251a9c6-ps5'], (VEST,))
        self.assertNotIn(JHEIST['id'], O.OWNED_ONLY)                    # his armour 82c4094b is no item
        self.assertIn('82c4094b', [g for g, _ in JHEIST['kits']])
        self.assertFalse(O.owned_only('82c4094b', 'jason'))
        self.assertNotIn(WORKING['id'], O.OWNED_ONLY)
        # every outfit with such a piece: the vest in Lucia's three with it and three story looks, and three colours of
        # Jason's vest in three story looks; nothing else of any bundled or story outfit
        self.assertEqual(O.OWNED_ONLY, {
            'l-ca6379ea-ps5': (VEST,), 'l-e251a9c6-ps5': (VEST,), 'l-fd375f91-ps5': (VEST,),
            'l-look-339f26c8': (VEST,), 'l-look-309c70d9': (VEST,), 'l-look-87b361d0': (VEST,),
            'j-look-39149815': ('03fc7fc1',), 'j-look-7f513617': ('2a434c52',), 'j-look-05993367': ('3cb0712c',)})
        for o in D.OUTFITS:
            for g, _ in o['kits']:
                self.assertEqual(O.owned_only(g, o['who']), g in O.OWNED_ONLY.get(o['id'], ()), (o['id'], g))

    def test_left_out_only_when_not_owned(self):
        self.assertEqual(O.left_out(HEIST, set()), [VEST])
        self.assertEqual(O.left_out(HEIST, None), [VEST])               # inventory unreadable: left out
        self.assertEqual(O.left_out(HEIST, {int(VEST, 16)}), [])
        self.assertEqual(O.left_out(JHEIST, set()), [])


class OnAnXboxSave(unittest.TestCase):
    """The player's case: Lucia has her own outfit and no vest; The Cartel Heist and Mall Rats added in one edit."""

    def setUp(self):
        self.ps5 = game_jsav(T.save(lucia=T.own_outfit(), lucia_owned=T.OWN))
        self.xbox, self.jsav = as_xbox(self.ps5)
        self.assertEqual(self.jsav, self.ps5)
        self.edit = {'outfits': {'lucia': [HEIST['id'], WORKING['id']]}}

    def test_lands_in_a_saved_slot_as_a_working_outfit_does(self):
        out, log = savedit.apply(self.jsav, self.edit)
        lo = next(x for x in log if x['what'] == 'outfits')
        at = dict(zip(lo['outfits'], (int(s, 16) for s in lo['slots'])))
        self.assertEqual(set(at), {HEIST['id'], WORKING['id']})
        for slot in at.values():
            self.assertIn(slot, O.LISTED)                               # a listed outfit slot, never slot 6
        self.assertEqual(lo['leftOut'], {HEIST['id']: [VEST]})
        # the working outfit: its bundled record, only the key changed; the Cartel Heist: the same, less the vest
        self.assertEqual(rec(out, 'lucia', at[WORKING['id']]), O.outfit_text(WORKING, at[WORKING['id']]))
        heist = rec(out, 'lucia', at[HEIST['id']])
        self.assertEqual(heist, O.outfit_text(HEIST, at[HEIST['id']], [VEST]))
        self.assertNotIn(VEST.encode(), heist)
        label, flag, kits = O._what(heist)
        self.assertEqual((label, flag), (int(HEIST['label'], 16), HEIST['flag']))
        self.assertEqual([g for g, _ in kits], [g for g, _ in HEIST['kits'] if g != VEST])
        self.assertEqual(kits, [tuple(k) for k in HEIST['kits'] if k[0] != VEST])     # states and order as bundled
        for r in (heist, rec(out, 'lucia', at[WORKING['id']])):
            self.assertTrue(O.RECORD.fullmatch(r))                      # the game's record shape, as the working one
            self.assertFalse(O._unknown(r) or O._leftover(0, r))
        # read back: both in the save, at their slots, neither offered again
        c = char(out, 'lucia')
        st = {o['id']: o for o in c['outfits']}
        self.assertEqual((st[HEIST['id']]['state'], st[HEIST['id']]['at']), ('has', '%08x' % at[HEIST['id']]))
        self.assertEqual((st[WORKING['id']]['state'], st[WORKING['id']]['at']), ('has', '%08x' % at[WORKING['id']]))
        self.assertEqual(st[HEIST['id']]['leftOut'], [VEST])
        self.assertNotIn(VEST, [g['id'] for g in st[HEIST['id']]['garments']])
        self.assertEqual(c['inUse'], 3)                                 # her own and the two
        self.assertEqual(savedit.apply(out, self.edit), (out, []))      # again: nothing
        # the Xbox save and the PS5 one get the same edit, and the result goes back into the Xbox container
        self.assertEqual(savedit.apply(self.ps5, self.edit)[0], out)
        back = xboxsave.encode(out, self.xbox, XT.KEYS)
        self.assertEqual(xboxsave.parse_header(back).version, xboxsave.XBOX)
        self.assertEqual(xboxsave.decode(back, XT.KEYS)[0], out)

    def test_with_the_vest_owned_the_record_is_the_tested_one(self):
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN + [VEST])
        out, log = O.apply(b, {'lucia': [HEIST['id']]})
        slot = int(next(x for x in log if x['what'] == 'outfits')['slots'][0], 16)
        self.assertEqual(rec(out, 'lucia', slot), O.outfit_text(HEIST, slot))     # byte for byte as PS5-tested
        self.assertNotIn('leftOut', next(x for x in log if x['what'] == 'outfits'))
        self.assertEqual(next(o for o in char(b, 'lucia')['outfits'] if o['id'] == HEIST['id'])['leftOut'], [])

    def test_the_chosen_empty_slot(self):
        """The slot picker: an empty slot named for it ('place', what the page sends from an empty slot's choice)."""
        out, log = O.apply(self.jsav, {'lucia': {'add': [HEIST['id']], 'clear': ['fefd631d'], 'place': {HEIST['id']: 'fefd631d'}}})
        self.assertEqual(next(x for x in log if x['what'] == 'outfits')['slots'], ['fefd631d'])
        self.assertEqual(rec(out, 'lucia', 0xfefd631d), O.outfit_text(HEIST, 0xfefd631d, [VEST]))
        self.assertEqual([x['what'] for x in log], ['outfits'])        # the empty slot's clear writes nothing of its own

    def test_a_copy_written_before_counts_as_in_the_save(self):
        """A save that holds the whole record already (written by 1.56.0) has the outfit: not written a second time."""
        b = T.save(lucia={0x9c0b9d3b: ([(int(g, 16), int(s, 16)) for g, s in HEIST['kits']], int(HEIST['label'], 16), 0)})
        self.assertEqual(next(o for o in char(b, 'lucia')['outfits'] if o['id'] == HEIST['id'])['state'], 'has')
        self.assertEqual(O.apply(b, {'lucia': [HEIST['id']]}), (b, []))

    def test_jason_is_as_before(self):
        out, log = O.apply(self.jsav, {'jason': [JHEIST['id']]})
        slot = int(next(x for x in log if x['what'] == 'outfits')['slots'][0], 16)
        self.assertEqual(rec(out, 'jason', slot), O.outfit_text(JHEIST, slot))


class OutfitEditor(unittest.TestCase):
    def test_the_vest_needs_owning_there_too(self):
        slot = '563e915a'
        full = {'lucia': {'slots': {slot: {'kits': HEIST['kits'], 'label': HEIST['label'], 'flag': 0}}}}
        less = {'lucia': {'slots': {slot: {'kits': [k for k in HEIST['kits'] if k[0] != VEST], 'label': HEIST['label'], 'flag': 0}}}}
        b = T.save()
        with self.assertRaises(fl.FeatureError) as e:
            X.check(b, full)
        self.assertEqual((str(e.exception), e.exception.detail), ('unowned_garment', VEST))
        self.assertEqual(X.check(b, less), {'lucia': {slot: []}})        # without it: a whole game outfit still
        self.assertEqual(X.check(T.save(lucia_owned=[VEST]), full), {'lucia': {slot: []}})

    def test_modded_looks_built_on_it_leave_it_out(self):
        for lk in M.LOOKS:
            if lk['base'] in O.OWNED_ONLY:
                with self.subTest(lk['id']):
                    self.assertFalse(set(O.OWNED_ONLY[lk['base']]) & {g for g, _ in lk['kits']})
                    t = M.target(lk)
                    self.assertEqual(X.check(T.save(), {lk['who']: {'slots': {'563e915a': t}}}), {lk['who']: {'563e915a': []}})


@unittest.skipUnless(os.path.isfile(NO_VEST_SAVE), 'the game-written save without a vest is not on this machine')
class RealSave(unittest.TestCase):
    def test_a_game_written_save_without_the_vest(self):
        b = open(NO_VEST_SAVE, 'rb').read()                             # read only: the result stays in memory
        self.assertNotIn(int(VEST, 16), O._have(b, 'lucia') or set())
        before = char(b, 'lucia')
        if not before['free']:
            self.skipTest('no free outfit slot for Lucia in this save')
        out, log = savedit.apply(b, {'outfits': {'lucia': [HEIST['id'], WORKING['id']]}})
        lo = next(x for x in log if x['what'] == 'outfits')
        at = dict(zip(lo['outfits'], (int(s, 16) for s in lo['slots'])))
        self.assertEqual(rec(out, 'lucia', at[HEIST['id']]), O.outfit_text(HEIST, at[HEIST['id']], [VEST]))
        self.assertEqual(rec(out, 'lucia', at[WORKING['id']]), O.outfit_text(WORKING, at[WORKING['id']]))
        st = {o['id']: o['state'] for o in char(out, 'lucia')['outfits']}
        self.assertEqual((st[HEIST['id']], st[WORKING['id']]), ('has', 'has'))


class Page(unittest.TestCase):
    STRINGS = ['Saved without the body armour: Lucia doesn’t own it, and the game may not show a saved outfit with a piece she doesn’t own.',
               'Saved without the body armour: Jason doesn’t own it, and the game may not show a saved outfit with a piece he doesn’t own.',
               'To choose the slot a ready-made outfit goes into, pick the outfit on an empty slot.',
               'Goes into the outfit slot you chose when you save.']

    def test_strings_and_translations(self):
        for t in self.STRINGS:
            self.assertIn(t, APP)
            self.assertNotIn('—', t)
        for lang, d in LANGS.items():
            for t in self.STRINGS:
                with self.subTest(lang=lang, text=t[:40]):
                    self.assertTrue(d.get(t), 'missing')
                    self.assertNotIn('—', d[t])

    def test_an_empty_slot_offers_the_ready_made_outfits(self):
        row = APP[APP.index('function ofSlotRow('):]
        row = row[:row.index('\n  }\n')]
        self.assertIn('Leave it empty', row)
        self.assertIn('Put ${esc(titleDisp(o))} here', row)
        main = APP[APP.index('function ofMain('):]
        self.assertIn("r.listed !== false && !r.unknown && !r.worn", main[:main.index('\n  }\n')])
        self.assertIn('o.leftOut?.length', APP)


if __name__ == '__main__':
    unittest.main()
