"""Weapon variants made equippable (engine/weaponunlocks.py; Necrul's PS5 report, 3 Dec 2026): a variant Save Garage
adds showed under Progress > Weapons > Variants but the weapon locker wouldn't equip it, because its state in the
save's unlock list (UnlockItemPackedDataArray) stayed 0. Changing it to 15 made it equippable on his PS5.

Synthetic saves (an inventory from test_guns_copy_recipes plus the four unlock-list sections):
- items.apply and guns.apply raise every owned variant to state | 15 (0 and 1 become 15, a higher bit stays), leave base
  kits, guns, unowned variants and every other list entry alone, report a variant in neither list as unlisted, rewrite
  only those tokens and are idempotent;
- a save written the 1.44.0 way (rows added, states left at 0) is reported (status) and repaired by the fixVariants edit,
  which changes nothing else and nothing the second time;
- unlock lists not as expected (an id in two lists, lengths that differ) are refused by apply and left alone by the
  item and gun edits; the app's patch_edits takes fixVariants as a boolean only.
The owner's real decrypted saves, when present: the invariant the fix copies (every owned variant at 15, the lists split
by id), and the K17 case on a real save."""
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth  # noqa: F401  (puts engine/ on the path)
import app
import featurelib as fl
import guns
import items
import money
import savedit
import weaponunlocks as wu
from test_guns_copy_recipes import make_save

A, B, C, D = 0x6df5d2cf, 0x7f587594, 0x038b7dfc, 0x84ca8078
K17, DONNIE, BONUS, SHOP = 0x520e3438, 0xd6587a06, 0x818f19bc, 0x64c5a615   # DWNPLY's K17, Donnie's H&L .38, ...
PETE = 0x2c65966e                                        # a variant nobody owns here
POLYMER, POLYMER_KIT = 0x5875b5dc, 0x8926a49b             # the K17's gun and its base kit
REVOLVER = 0xb0942fb7                                    # Donnie's gun
BLOCK = '$0x56585b94'


def signed(x):
    return x - (1 << 32) if x & 0x80000000 else x


def unlock_section(sec, block, pairs):
    col = lambda kind, vs: {'$content': kind, '$data': list(vs)} if vs else {'$content': kind}
    return synth.code_section(sec, {wu.K_IDS: col('int_array', [signed(i) for i, _ in pairs]),
                                    wu.K_STATES: col('char_array', [s for _, s in pairs]), BLOCK: block})


LISTS_A = [(0x11111111, 15), (K17, 0), (POLYMER, 0), (DONNIE, 18), (0x22222222, 2)]
LISTS_B = [(BONUS, 1), (POLYMER_KIT, 0), (PETE, 0), (0x33333333, 9)]


def with_lists(b, a=LISTS_A, bb=LISTS_B, extra=()):
    s = fl.Save(b)
    secs = [(e[0], t) for e, t in zip(s.ents, s.secs)]
    secs += [(A, unlock_section(A, 0, a)), (B, unlock_section(B, 1, bb)), (C, unlock_section(C, 2, [])),
             (D, unlock_section(D, 3, []))] + list(extra)
    return synth.container(secs)


def states(b):
    out = {}
    for e, t in zip(fl.Save(b).ents, fl.Save(b).secs):
        if e[0] in (A, B, C, D):
            pl = json.loads(t)[fl.CODE][fl.key(e[0])]
            out.update(zip([x & 0xffffffff for x in pl[wu.K_IDS].get('$data', [])], pl[wu.K_STATES].get('$data', [])))
    return out


def secs(b):
    s = fl.Save(b)
    return {e[0]: t for e, t in zip(s.ents, s.secs)}


ADD_K17 = {'add': [{'owner': 'lucia', 'item': '%08x' % POLYMER}, {'owner': 'lucia', 'item': '%08x' % K17},
                   {'owner': 'lucia', 'item': '%08x' % BONUS}, {'owner': 'lucia', 'item': '%08x' % SHOP},
                   {'owner': 'jason', 'item': '%08x' % REVOLVER}, {'owner': 'jason', 'item': '%08x' % DONNIE}]}


def old_version(b, choice):
    """items.apply as 1.44.0 wrote it: the rows, with the unlock states left as they were."""
    with mock.patch.object(wu, 'after_edit', lambda out: (out, [])):
        return items.apply(b, choice)


def lift_gun_limits(test):
    """ADD_K17 gives the polymer gun its base kit and three variants: 4 kits, past the 3 the game keeps on a gun, so
    since 1.57.0 items.apply leaves the 4th out (items.py WHAT ONE GUN HOLDS). These tests are about the unlock states
    of all three, so the limit is lifted for them (test_guns_gear_199 and test_gun_bulk_157 test the limit)."""
    p = mock.patch.multiple(items, GAME_MAX_KITS=999, GAME_MAX_PARTS=999, GAME_MAX_PER_SLOT=999)
    p.start()
    test.addCleanup(p.stop)


class AddingVariants(unittest.TestCase):
    def setUp(self):
        lift_gun_limits(self)
        self.b = with_lists(make_save())

    def test_items_apply_raises_the_added_variants_only(self):
        out, log = items.apply(self.b, ADD_K17)
        st = states(out)
        self.assertEqual((st[K17], st[BONUS], st[DONNIE]), (15, 15, 31))        # 0 and 1 to 15; bit 16 of 18 kept
        self.assertEqual((st[POLYMER], st[POLYMER_KIT], st[PETE]), (0, 0, 0))  # the gun, its base kit, an unowned variant
        before = states(self.b)
        self.assertEqual({k: v for k, v in st.items() if k not in (K17, BONUS, DONNIE)},
                         {k: v for k, v in before.items() if k not in (K17, BONUS, DONNIE)})
        self.assertEqual(list(st), list(before))                               # no id added, moved or dropped
        line = [x for x in log if x.get('step') == 'variant_unlock']
        self.assertEqual(len(line), 1)
        self.assertEqual(line[0]['label'], 'Weapon variants made equippable')
        self.assertEqual(line[0]['to'], 3)
        self.assertEqual(line[0]['states'], {'520e3438': [0, 15], '818f19bc': [1, 15], 'd6587a06': [18, 31]})
        self.assertEqual(line[0]['owners']['520e3438'], ['lucia'])
        self.assertEqual(line[0]['unlisted'], ['64c5a615'])                    # in neither list: not appended
        self.assertEqual(app.summarize(line), [{'kind': 'stat', 'label': 'Weapon variants made equippable', 'from': '', 'to': 3}])

    def test_only_the_state_tokens_change(self):
        mid, _ = old_version(self.b, ADD_K17)
        out, _ = items.apply(self.b, ADD_K17)
        x, y = secs(mid), secs(out)
        self.assertEqual(set(x), set(y))
        self.assertEqual({h for h in x if x[h] != y[h]}, {A, B})               # the inventory edit is the same as before
        ta, tb = x[A], y[A]
        self.assertEqual(tb, ta.replace(b'"$data":[15,0,0,18,2]', b'"$data":[15,15,0,31,2]'))

    def test_idempotent(self):
        out, _ = items.apply(self.b, ADD_K17)
        again, log = items.apply(out, ADD_K17)
        self.assertEqual((again, log), (out, []))
        self.assertEqual(wu.apply(out), (out, []))
        self.assertEqual(wu.status(out)['count'], 0)

    def test_guns_armory_variants_are_raised(self):
        b, _ = items.apply(self.b, {'add': [{'owner': 'lucia', 'item': '%08x' % POLYMER}]})
        self.assertEqual(states(b)[K17], 0)
        out, log = guns.apply(b, {'variants': {'lucia': 'all'}})
        st = states(out)
        self.assertEqual((st[K17], st[BONUS]), (0, 15))                        # the finishes seen in saves; the K17 is a named one
        self.assertEqual((st[POLYMER], st[POLYMER_KIT]), (0, 0))
        self.assertTrue(any(x.get('step') == 'variant_unlock' for x in log))
        out2, _ = guns.apply(out, {'variants': {'lucia': 'all'}, 'named': True})
        self.assertEqual(states(out2)[K17], 15)
        self.assertEqual(guns.apply(out2, {'variants': {'lucia': 'all'}, 'named': True}), (out2, []))

    def test_save_without_lists_is_left_alone(self):
        b = make_save()
        out, log = items.apply(b, ADD_K17)
        self.assertFalse(any(x.get('step') == 'variant_unlock' for x in log))
        self.assertEqual(wu.status(out), {'count': 0, 'ids': [], 'owned': 4, 'unlisted': 4, 'garments': 0,
                                          'stale': 0, 'staleIds': [], 'problem': None})


class RepairingOlderSaves(unittest.TestCase):
    def setUp(self):
        lift_gun_limits(self)
        self.old, _ = old_version(with_lists(make_save()), ADD_K17)

    def test_status_reports_the_locked_variants(self):
        st = wu.status(self.old)
        self.assertEqual((st['count'], sorted(st['ids']), st['owned'], st['unlisted'], st['problem']),
                         (3, ['520e3438', '818f19bc', 'd6587a06'], 4, 1, None))

    def test_fix_variants_edit(self):
        out, log = savedit.apply(self.old, {'fixVariants': True, 'money': [], 'ammo': [], 'stats': []})
        st = states(out)
        self.assertEqual((st[K17], st[BONUS], st[DONNIE], st[PETE]), (15, 15, 31, 0))
        x, y = secs(self.old), secs(out)
        self.assertEqual({h for h in x if x[h] != y[h]}, {A, B})
        self.assertEqual([l['step'] for l in log], ['variant_unlock'])
        self.assertEqual(wu.status(out)['count'], 0)
        again, log2 = savedit.apply(out, {'fixVariants': True, 'money': [], 'ammo': [], 'stats': []})
        self.assertEqual((again, log2), (out, []))

    def test_any_item_edit_repairs_them_too(self):
        out, log = items.apply(self.old, {'add': [{'owner': 'jason', 'item': '%08x' % POLYMER}]})
        self.assertEqual((states(out)[K17], states(out)[BONUS]), (15, 15))
        self.assertTrue(any(x.get('step') == 'variant_unlock' for x in log))

    def test_bad_choice(self):
        with self.assertRaises(fl.FeatureError) as e:
            wu.apply(self.old, {'variants': 'all'})
        self.assertEqual(str(e.exception), 'bad_request')

    def test_patch_edits(self):
        self.assertTrue(app.patch_edits({'fixVariants': True})['fixVariants'])
        self.assertNotIn('fixVariants', app.patch_edits({'fixVariants': False}))
        with self.assertRaises(ValueError):
            app.patch_edits({'fixVariants': 'yes'})


class Layout(unittest.TestCase):
    def check_refused(self, b):
        old, _ = old_version(b, ADD_K17)
        self.assertEqual(wu.status(old)['problem'], 'unlock_layout')
        with self.assertRaises(fl.FeatureError) as e:
            wu.apply(old)
        self.assertEqual(str(e.exception), 'unlock_layout')
        out, log = items.apply(b, ADD_K17)                                     # the items still go in, the lists stay
        self.assertEqual(out, old)
        self.assertFalse(any(x.get('step') == 'variant_unlock' for x in log))

    def test_id_in_two_lists(self):
        self.check_refused(with_lists(make_save(), bb=LISTS_B + [(K17, 0)]))

    def test_lengths_differ(self):
        b = with_lists(make_save())
        s = fl.Save(b)
        n = s.index(A)
        s.secs[n] = s.secs[n].replace(b'"$data":[15,0,0,18,2]', b'"$data":[15,0,0,18]')
        self.check_refused(s.build())


# ---------------------------------------------------------------- the owner's game-written saves, when present
ROOT = '/home/helm/projects/gta-6-save/'
REAL = [ROOT + p for p in (
    'research_scratch/timestamps/data/20261130-125040/dec/sdimg_sce_sdmemory/memory.dat',
    'research_scratch/timestamps/data/20261130-125040/dec/sdimg_SAVEDATASARC0008/SARC0008',
    'research_scratch/timestamps/data/20261127-131822/dec/sdimg_sce_sdmemory/memory.dat',
    'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_sce_sdmemory/memory.dat',
    'research_scratch/leonida/saves-2326/dec/sdimg_sce_sdmemory/memory.dat',
    'dev_scratch/testdata/consoles/C0151B94DE35/sessions/20261125-074227/dec/sdimg_SAVEDATASARC0007/SARC0007',
    'dev_scratch/testdata/consoles/C0151B94DE35/sessions/20261125-074227/dec/sdimg_SAVEDATASARC0006/SARC0006')]
HAVE = [p for p in REAL if os.path.isfile(p)]


@unittest.skipUnless(HAVE, 'the owner\'s decrypted saves are not on this computer')
class RealSaves(unittest.TestCase):
    def test_owned_variants_are_15_and_the_lists_split_by_id(self):
        for p in HAVE:
            b = open(p, 'rb').read()
            s = fl.Save(b)
            found, lists = wu._lists(s)
            self.assertEqual(sorted(s.ents[n][0] for n in lists), sorted([A, B, C, D]), p)
            owned = wu.owned(s)                                                # variants and garments (PR #100)
            have = {k: v for k, v in owned.items() if k in wu.VARIANT_KITS}
            self.assertTrue(have, p)
            self.assertEqual({k: found[k][2] for k in have}, {k: 15 for k in have}, p)
            garments = [found[k][2] for k in owned if k in wu.GARMENTS and k in found]
            self.assertTrue(garments, p)
            if 'leonida/' in p:                 # the game's autosave of an edit that gave every garment, rows only:
                self.assertIn(0, garments, p)   # the game keeps the edit's 0 (see GARMENTS in weaponunlocks.py)
                continue
            self.assertNotIn(0, garments, p)                                   # a played save: never listed at 0
            self.assertEqual(wu.status(b)['garments'], 0, p)
            self.assertEqual(wu.apply(b), (b, []), p)                          # a game-written save: nothing to raise

    @unittest.skipUnless(os.path.isfile(REAL[0]), 'the save is not on this computer')
    def test_k17_on_a_real_save(self):
        b = open(REAL[0], 'rb').read()
        add = {'add': [{'owner': 'lucia', 'item': '%08x' % K17}, {'owner': 'jason', 'item': '%08x' % K17}]}
        self.assertEqual(wu._lists(fl.Save(b))[0][K17][2], 0)
        old, _ = old_version(b, add)                                           # what 1.44.0 wrote: Necrul's save
        self.assertEqual(wu.status(old)['ids'], ['520e3438'])
        fixed, log = savedit.apply(old, {'fixVariants': True, 'money': [], 'ammo': [], 'stats': []})
        self.assertEqual(log[0]['states'], {'520e3438': [0, 15]})
        self.assertEqual(log[0]['owners'], {'520e3438': ['lucia', 'jason']})
        x, y = secs(old), secs(fixed)
        self.assertEqual({h for h in x if x[h] != y[h]}, {A})                  # the K17 is in 6df5d2cf
        new, _ = items.apply(b, add)                                           # this version: equippable at once
        self.assertEqual(new, fixed)


@unittest.skipUnless(HAVE, 'the owner\'s decrypted saves are not on this computer')
class HiddenGarments(unittest.TestCase):
    """Pull request #100 (Flailes): an owned garment listed at state 0 isn't shown in the wardrobe; it gets 15, as the
    game writes when it hands one out. Other states, unowned garments and unlisted garments are left alone."""
    def setUp(self):
        self.b = open(HAVE[-1], 'rb').read()
        s = fl.Save(self.b)
        found, _ = wu._lists(s)
        have = wu.owned(s)
        lucia = set(items.clothing_ids('lucia'))
        self.zero = [k for k in sorted(wu.GARMENTS) if k in found and found[k][2] == 0 and k not in have
                     and '%08x' % k in lucia][:2]
        self.assertEqual(len(self.zero), 2)
        self.pick = {'add': [{'owner': 'lucia', 'item': '%08x' % k} for k in self.zero[:1]]}

    def test_added_garment_is_shown(self):
        out, log = items.apply(self.b, self.pick)
        st = states(out)
        self.assertEqual((st[self.zero[0]], st[self.zero[1]]), (15, 0))        # the added one; an unowned one stays
        before = states(self.b)
        self.assertEqual({k for k in st if st[k] != before[k]}, {self.zero[0]})
        line = [x for x in log if x.get('label') == wu.GARMENT_LABEL]
        self.assertEqual(line[0]['states'], {'%08x' % self.zero[0]: [0, 15]})
        self.assertEqual(wu.status(out)['garments'], 0)

    def test_status_and_fix_for_an_older_save(self):
        old, _ = old_version(self.b, self.pick)                                # 1.45.0: the row, state left at 0
        self.assertEqual((wu.status(old)['garments'], wu.status(old)['count']), (1, 0))
        fixed, log = savedit.apply(old, {'fixVariants': True, 'money': [], 'ammo': [], 'stats': []})
        self.assertEqual(states(fixed)[self.zero[0]], 15)
        self.assertEqual([x['label'] for x in log], [wu.GARMENT_LABEL])
        self.assertEqual(wu.apply(fixed), (fixed, []))


if __name__ == '__main__':
    unittest.main()
