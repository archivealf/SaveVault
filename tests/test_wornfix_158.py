"""1.58.0 (olireed on Discord, PS5, 1.57.0):
  1. after "add all clothes" the game's wardrobe ticked a T-shirt as worn while Jason wore a Hawaiian shirt, and picking
     the T-shirt left him shirtless. The outfit he has on held a garment he didn't own yet (the story dresses him in an
     undershirt it gives later); the bulk add gave it a row not marked worn. Now the Wardrobe's own adds leave such a
     garment out (items.py WORN NOW, worn_guard from savedit), and Remove owned clothing's 'wornFix' takes out a row an
     earlier add wrote (removeclothes.py);
  2. after a beard was added, Jason's beard couldn't be changed in the game. A beard added in the Hair category went in
     as a second row beside his own (items.py ONE BEARD ROW: now left out), Character glitches put a second beard kit
     beside his own (mmchar.py ONE BEARD: now replaced), a beard picked in the Barber leaves one per look (DOUBLED), and
     the Barber's beard reset leaves one beard kit per look and one row per facial hair slot (barber.py BEARD RESET).
The worn-outfit writes run on test_outfits' synthetic save (nothing from a real save); the beard ones on game-written
saves where they are on this machine, with the 1.57.0 behaviour put back by a patch to make the bad shapes."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import unittest
from unittest import mock

import synth  # noqa: F401  (puts engine/ on the path)
import barber as B
import featurelib as fl
import guns
import items
import mmchar
import money
import player as P
import removeclothes as RC
import savedit
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = 0x44e21c90
WORN = 0x9d26590d                                         # the game slot both characters have on in test_outfits' save
SAVES = '/home/helm/projects/gta-6-save/saves/'
LATE = SAVES + 'SARC0009'                                 # game-written: Jason with one row per barber slot, story stubble
STORY_TANK = SAVES + 'SARC0002'                           # game-written: Jason wears 'Regular Ringer Tank (White)' unowned
TANK = '31747345'
SEVERAL = SAVES + 'SARC0000 (2)'                          # edited: six beard rows, four beard colour rows
FULL_BEARD, PATCHY = 'dd236196', 'b5a160bd'


def rd(path):
    with open(path, 'rb') as f:
        return f.read()


def jason_garments(n):
    """n catalogue garments of Jason's, each at its own slot."""
    out, slots = [], set()
    for e in items.ITEMS.values():
        if e['k'] == 'clothing' and e['c'] == 'J' and e['l'] == 4 and e['s'] not in slots and 'itemdb' not in e['tg']:
            out.append(e['id'])
            slots.add(e['s'])
            if len(out) == n:
                return out


A, B2, C = jason_garments(3)


def worn_save(worn, owned=()):
    """test_outfits' save with Jason wearing `worn` (his game slot 9d26590d, the outfit he has on) and owning `owned`."""
    return T.save(jason={WORN: ([(int(g, 16), BASE) for g in worn], 0, 0)}, jason_owned=list(owned))


def owned(b, who):
    """The catalogue garments the character owns (rows), as 8 hex digits."""
    _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    return {'%08x' % h for h in items._State(invs[guns.NTH[who]], who).have if (items.ITEMS.get(h) or {}).get('k') == 'clothing'}


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


class WornNow(unittest.TestCase):
    def test_worn_kits_read(self):
        b = worn_save([A, B2])
        self.assertEqual(items.worn_kits(b)['jason'], {int(A, 16), int(B2, 16)})

    def test_guard_leaves_the_worn_piece_out(self):
        b = worn_save([A])
        add = {'add': [{'owner': 'jason', 'item': A}, {'owner': 'jason', 'item': C}]}
        out, log = items.apply(b, add, worn_guard=True)
        self.assertEqual(owned(out, 'jason'), {C})
        line = next(x for x in log if x.get('step') == 'worn_piece')
        self.assertEqual((line['character'], line['leftOut'], line['items']), ('jason', 1, [A]))
        self.assertTrue(line['label'].startswith('Clothes left out (Jason), part of the outfit he has on: '))
        self.assertEqual(next(x for x in log if x.get('label') == 'Items added (Jason)')['skipped'], {'worn_piece': 1})

    def test_only_the_worn_piece_left_nothing_written(self):
        b = worn_save([A])
        out, log = items.apply(b, {'add': [{'owner': 'jason', 'item': A}]}, worn_guard=True)
        self.assertEqual(out, b)
        self.assertEqual([x['step'] for x in log], ['worn_piece'])

    def test_without_the_guard_as_before(self):
        # the other callers (equip, the Outfit editor, Saved outfits) add a garment they then put on themselves
        b = worn_save([A])
        out, _ = items.apply(b, {'add': [{'owner': 'jason', 'item': A}]})
        self.assertEqual(owned(out, 'jason'), {A})

    def test_owned_worn_piece_is_has(self):
        b = worn_save([A], owned=[A])
        out, log = items.apply(b, {'add': [{'owner': 'jason', 'item': A}]}, worn_guard=True)
        self.assertEqual(out, b)
        self.assertFalse(any(x.get('step') == 'worn_piece' for x in log))

    def test_savedit_guards(self):
        b = worn_save([A])
        out, log = savedit.apply(b, {'items': {'add': [{'owner': 'jason', 'item': A}, {'owner': 'jason', 'item': C}]}})
        self.assertEqual(owned(out, 'jason'), {C})
        self.assertTrue(any(x.get('step') == 'worn_piece' for x in log))

    def test_unlock_all_clothing_leaves_it_out(self):
        b = worn_save([A])
        out, _ = items.apply(b, items.clothing_choice('jason'), worn_guard=True)
        have = owned(out, 'jason')
        self.assertNotIn(A, have)
        self.assertIn(C, have)


class WornFix(unittest.TestCase):
    def setUp(self):
        # what 1.57.0's bulk add left: the worn garment A with a row not marked worn, and C owned and not worn
        self.b, _ = items.apply(worn_save([A]), {'add': [{'owner': 'jason', 'item': A}, {'owner': 'jason', 'item': C}]})

    def test_status(self):
        st = RC.status(self.b)
        self.assertEqual(st['jason']['wornUnmarked'], [A])
        self.assertEqual(st['lucia']['wornUnmarked'], [])
        self.assertEqual(RC.status(worn_save([A]))['jason']['wornUnmarked'], [])      # not owned: nothing to fix

    def test_fix_takes_out_that_row_only(self):
        out, log = RC.apply(self.b, {'wornFix': ['jason']})
        self.assertEqual(owned(out, 'jason'), {C})
        self.assertEqual((log[0]['step'], log[0]['wornFix'], log[0]['label']), ('wornFix', [A], 'Clothing removed (Jason)'))
        self.assertEqual(fl.Save(out).text(P.LOOKS), fl.Save(self.b).text(P.LOOKS))   # the outfit keeps it on
        self.assertEqual(RC.status(out)['jason']['wornUnmarked'], [])
        self.assertEqual(RC.apply(out, {'wornFix': ['jason']}), (out, []))           # again: nothing

    def test_marked_worn_is_left(self):
        # a row the game marked worn (EquippedFlags true) is never offered
        t = fl.Save(self.b).text(money.SEC_INV)
        d = json.loads(t)
        inv = d[fl.CODE][fl.key(money.SEC_INV)][guns.K_INVS][1]
        wl = inv[items.K_WARDROBE]
        ids = items._column(wl[items.I])
        flags = wl[items.F]
        flags[ids.index(int(A, 16))] = True
        s = fl.Save(self.b)
        s.set_text(money.SEC_INV, json.dumps(d, separators=(',', ':')).encode())
        b2 = s.build()
        self.assertEqual(RC.status(b2)['jason']['wornUnmarked'], [])

    def test_saved_outfit_keeps_it(self):
        b = T.save(jason={WORN: ([(int(A, 16), BASE)], 0, 0), 0xe251a9c6: ([(int(A, 16), BASE)], T.OUTFIT, 0)})
        b, _ = items.apply(b, {'add': [{'owner': 'jason', 'item': A}]})
        self.assertEqual(RC.status(b)['jason']['wornUnmarked'], [])

    def test_bad_request(self):
        for bad in ({'wornFix': 'jason'}, {'wornFix': ['bob']}, {'other': []}):
            self.assertEqual(code(lambda: RC.apply(self.b, bad)), 'bad_request')

    def test_savedit_end_to_end(self):
        out, log = savedit.apply(self.b, {'removeClothing': {'wornFix': ['jason']}})
        self.assertEqual(owned(out, 'jason'), {C})


@unittest.skipUnless(os.path.exists(STORY_TANK), 'the game-written save is not on this machine')
class StoryUndershirt(unittest.TestCase):
    """saves/SARC0002: Jason wears an open short sleeve shirt (state d0e9dcbf) over 'Regular Ringer Tank (White)', a
    story garment he doesn't own yet."""
    def test_the_shape(self):
        b = rd(STORY_TANK)
        self.assertIn(int(TANK, 16), items.worn_kits(b)['jason'])
        self.assertNotIn(TANK, owned(b, 'jason'))

    def test_add_then_fix(self):
        b = rd(STORY_TANK)
        out, log = items.apply(b, {'add': [{'owner': 'jason', 'item': TANK}]}, worn_guard=True)
        self.assertEqual(out, b)
        self.assertIn('Regular Ringer Tank (White)', log[0]['label'])
        old, _ = items.apply(b, {'add': [{'owner': 'jason', 'item': TANK}]})        # what 1.57.0 wrote
        self.assertEqual(RC.status(old)['jason']['wornUnmarked'], [TANK])
        fixed, _ = RC.apply(old, {'wornFix': ['jason']})
        self.assertNotIn(TANK, owned(fixed, 'jason'))
        self.assertEqual(fl.Save(fixed).text(P.LOOKS), fl.Save(b).text(P.LOOKS))


# ---------------------------------------------------------------- the beard
def beard_rows(b):
    return B.read(b)['characters'][1]['rows']


@unittest.skipUnless(os.path.exists(LATE), 'the game-written save is not on this machine')
class OneBeardRow(unittest.TestCase):
    def setUp(self):
        self.b = rd(LATE)

    def test_a_second_beard_row_is_left_out(self):
        self.assertEqual(len(beard_rows(self.b)['beard']), 1)
        for item in (PATCHY, '30808f68'):                    # a beard, a beard colour
            if item not in {'%08x' % h for h in items.ITEMS}:
                continue
            out, log = items.apply(self.b, {'add': [{'owner': 'jason', 'item': item}]}, worn_guard=True)
            self.assertEqual(out, self.b)
            self.assertEqual(log[0]['step'], 'barber_slot')
            self.assertTrue(log[0]['label'].startswith('Facial hair left out (Jason), he has one already, pick it in the Barber: '))

    def test_first_row_still_goes_in_and_only_one(self):
        # a Jason with no facial hair row (after the Remove button) gets one: the first; a second in the same edit is left out
        b, _ = items.remove(self.b, {'remove': [{'owner': 'jason', 'item': h} for h in beard_rows(self.b)['beard']]})
        self.assertEqual(beard_rows(b)['beard'], [])
        out, log = items.apply(b, {'add': [{'owner': 'jason', 'item': PATCHY}, {'owner': 'jason', 'item': '8806044f'}]})
        self.assertEqual(beard_rows(out)['beard'], [PATCHY])
        self.assertEqual(next(x for x in log if x.get('step') == 'barber_slot')['items'], ['8806044f'])


@unittest.skipUnless(os.path.exists(LATE), 'the game-written save is not on this machine')
class OneBeardKit(unittest.TestCase):
    def setUp(self):
        self.b = rd(LATE)

    def two_beards(self):
        with mock.patch.object(mmchar, 'REPLACES', ('colour',)):             # 1.57.0's 'add': beside the one there
            out, _ = mmchar.apply(self.b, {'experimental': True, 'jason': {'add': [FULL_BEARD]}})
        return out

    def test_mmchar_add_replaces_the_beard(self):
        out, log = mmchar.apply(self.b, {'experimental': True, 'jason': {'add': [FULL_BEARD]}})
        c = B.read(out)['characters'][1]
        self.assertEqual(c['doubled'], [])
        self.assertIsNone(c['beardStuck'])
        self.assertEqual(c['current']['beard']['id'], FULL_BEARD)
        self.assertGreater(log[0]['replaced'], 0)

    def test_read_names_two_beards(self):
        c = B.read(self.two_beards())['characters'][1]
        self.assertTrue(c['beardStuck']['looks'])
        self.assertEqual(c['beardStuck']['rows'], {})
        self.assertTrue(all(x['kind'] == 'beard' and len(x['kits']) == 2 for x in c['doubled']))
        self.assertIsNone(B.read(self.b)['characters'][1]['beardStuck'])

    def test_barber_pick_leaves_one(self):
        b = self.two_beards()
        out, log = B.apply(b, {'jason': {'beard': '1f9f4954'}})
        c = B.read(out)['characters'][1]
        self.assertIsNone(c['beardStuck'])
        self.assertEqual(c['current']['beard']['id'], '1f9f4954')
        self.assertTrue(all('two beards' in m for m in log[0]['merged']) and log[0]['merged'])

    def test_reset_keeps_the_first(self):
        b = self.two_beards()
        before = B.read(b)['characters'][1]['doubled']
        out, log = B.apply(b, {'jason': {'beardReset': True}})
        c = B.read(out)['characters'][1]
        self.assertIsNone(c['beardStuck'])
        self.assertEqual(log[0]['label'], 'Beard reset (Jason)')
        self.assertEqual(sorted(log[0]['looks']), sorted(x['record'] for x in before))
        self.assertEqual(c['current']['beard']['id'], before[0]['kits'][0])
        self.assertEqual(fl.Save(out).text(money.SEC_INV), fl.Save(b).text(money.SEC_INV))   # one row each already
        self.assertEqual(B.apply(out, {'jason': {'beardReset': True}}), (out, []))          # again: nothing

    def test_reset_on_a_good_save_changes_nothing(self):
        self.assertEqual(B.apply(self.b, {'jason': {'beardReset': True}}), (self.b, []))

    def test_reset_requests(self):
        for bad in ({'lucia': {'beardReset': True}}, {'jason': {'beardReset': 'yes'}}):
            self.assertEqual(code(lambda: B.apply(self.b, bad)), 'bad_request')
        self.assertEqual(B.apply(self.b, {'jason': {'beardReset': False}}), (self.b, []))
        self.assertEqual(B.preview(self.b, {'jason': {'beardReset': True}}), {})


@unittest.skipUnless(os.path.exists(LATE), 'the game-written save is not on this machine')
class ResetRows(unittest.TestCase):
    def test_two_rows_from_the_hair_category(self):
        b = rd(LATE)
        with mock.patch.object(items, 'BEARD_SLOTS', frozenset()):           # 1.57.0: a beard went in beside his own
            two, _ = items.apply(b, {'add': [{'owner': 'jason', 'item': PATCHY}]})
        self.assertEqual(len(beard_rows(two)['beard']), 2)
        st = B.read(two)['characters'][1]['beardStuck']
        self.assertEqual(st, {'rows': {'beard': 2}, 'looks': []})
        out, log = B.apply(two, {'jason': {'beardReset': True}})
        self.assertEqual(beard_rows(out)['beard'], beard_rows(b)['beard'])  # his own row, the first, stays
        self.assertEqual(log[0]['rowsRemoved'], [PATCHY])
        self.assertTrue(any(x.get('label') == 'Items removed (Jason)' for x in log))
        self.assertEqual(fl.Save(out).text(P.LOOKS), fl.Save(two).text(P.LOOKS))
        self.assertEqual(B.read(out)['characters'][1]['beardStuck'], None)

    @unittest.skipUnless(os.path.exists(SEVERAL), 'the edited save is not on this machine')
    def test_several_rows_then_a_pick(self):
        b = rd(SEVERAL)
        self.assertEqual(code(lambda: B.apply(b, {'jason': {'beard': PATCHY}})), 'several_rows')
        out, log = B.apply(b, {'jason': {'beardReset': True, 'beard': PATCHY}})        # the reset goes first
        r = beard_rows(out)
        self.assertEqual((r['beard'], len(r['beardColour'])), ([PATCHY], 1))
        self.assertIsNone(B.read(out)['characters'][1]['beardStuck'])
        self.assertEqual([x['label'] for x in log if x.get('what') == 'barber'], ['Beard reset (Jason)', 'Beard (Jason)'])


class Page(unittest.TestCase):
    APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
    STRINGS = ('Jason’s beard may be stuck in the game', 'Reset his beard', 'Keep his beard as it is',
               'Clothes Jason has on that the wardrobe gets wrong', 'Clothes Lucia has on that the wardrobe gets wrong',
               'Fix it', 'Keep them as they are',
               'Beards and beard colours aren’t added here: Jason always has one, and a second one stops the barber changing his beard. Use the Barber.')
    LOG = ('Clothes left out (Lucia), part of the outfit she has on: {0}', 'Clothes left out (Jason), part of the outfit he has on: {0}',
           'Facial hair left out (Jason), he has one already, pick it in the Barber: {0}', 'Beard reset (Jason)',
           'Worn clothes taken out of the wardrobe list (Lucia)', 'Worn clothes taken out of the wardrobe list (Jason)')

    def test_wired(self):
        for s in ("data-act=\"bb-reset\"", "a === 'bb-reset'", "data-act=\"rc-wornfix\"", "a === 'rc-wornfix'", 'wdWornFix(s, who)',
                  "k === 'beardReset' && id === true", 'wornFix: [...a.removeClothing.wornFix]'):
            self.assertIn(s, self.APP, s)
        for s in self.STRINGS:
            self.assertIn(s, self.APP, s)

    def test_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for k in self.STRINGS + self.LOG:
                self.assertIn(k, d, (f.name, k))
                self.assertTrue(d[k] and '—' not in d[k], (f.name, k))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', d[k])), (f.name, k))

    def test_log_labels_match_the_engine(self):
        src = (ROOT / 'engine' / 'items.py').read_text('utf-8')
        self.assertIn("'Clothes left out (%s), part of the outfit %s has on: %s'", src)
        self.assertIn("'Facial hair left out (%s), he has one already, pick it in the Barber: %s'", src)


if __name__ == '__main__':
    unittest.main()
