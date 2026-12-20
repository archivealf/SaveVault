"""Add all for one gun, and what Reset leaves, 1.57.0 (zymdog, Discord thread 1580418976624672789, Save Garage 1.56.0).

After Add all in this category for several guns (Wardrobe and gear, Weapon parts) the game crashed, the gun's panel
said "Not as the game writes it", and the crash with the Fairview Kalinga .50 (the Deagle) stayed after Reset to the
standard kit. What was found:
- items.apply wrote every pick: on the Kalinga .50 its standard kit and all three variants (Gil's, Convict, Black Eagle
  Import), 4 kits where no game-written save has more than 3 kits or 2 variants on a gun; on guns with many parts 6 to
  13 rows in one slot. Now a kit past the 3rd, a part past a kit's 34th row or a slot's 5th is left out ('gun_full'),
  and the page's Add all for one gun picks within those bounds, with one camo and no story variant (wdGearBulk).
- Reset took the kit rows out, but the unlock lists kept the removed variants at 15 (owned) with no row of them left,
  which no game-written save holds (weaponunlocks.py A VARIANT NOBODY HOLDS ANY MORE). Remove and Reset now put such a
  variant back as one nobody owns, and "Fix weapon variants taken out of guns" repairs a save 1.56.0 left that way.

Synthetic saves always; the owner's game-written saves (read only) where they are on this machine."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import guns
import gungear
import items
import savedit
import weaponunlocks as wu
from test_guns_copy_recipes import make_save
from test_guns_gear_199 import A6AS, CARBINE, GAME, ZIP, give_everything, zip_save
from test_variant_unlock_states import K17, POLYMER, PETE, with_lists, states
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
KALINGA = '29eb8ae0'                                      # weaponspec_pistol_fiftycal_default, Fairview Kalinga .50
GILS, CONVICT, BLACK_EAGLE = '64572c77', '51d3a2e9', '9d09b5d0'
FAIRVIEW_KIT = items.GUNS[int(KALINGA, 16)]['kit']


def shape(b, who, gun):
    """(kits, the most rows under one kit, the most rows in one slot, camo rows) of the gun's first row."""
    g = gungear.read(b)[who]['guns'][gun]
    per = [len([p for p in k['parts'] if p['slot'] == s]) for k in g['kits'] for s in {p['slot'] for p in k['parts']}]
    camos = max([len([p for p in k['parts'] if p['kind'] == 'camo']) for k in g['kits']] or [0])
    return len(g['kits']), max([len(k['parts']) for k in g['kits']] or [0]), max(per or [0]), camos


def ui_add_all(b, who, gun, story=False):
    """What the page's Add all in this category picks for one gun (wdGearBulk), run under Node on the real catalogue
    and what the save holds for the gun (items.read)."""
    c = next(x for x in items.read(b)['characters'] if x['key'] == who)
    have = c['guns'].get(gun)
    fits = [e for e in items.SHOWN_ITEMS if gun in (e.get('g') or [])]
    base = [e for e in fits if e.get('b')]
    factory = {p[0] for p in items.itemcatalog.GUNS[gun].get('p', [])}

    def offered_(e):                                    # the page's wdGear: what the gun can still take
        if not have:
            return not (e.get('b') or e['id'] in factory)
        if e['k'] == 'weapon_kit':
            return (not have['base'] if e.get('b') else True) and e['id'] not in have['kits']
        return e['id'] not in have['parts'] and not (not have['base'] and e['id'] in factory)
    offered = [e for e in fits if offered_(e)]
    data = {'have': have, 'fits': fits, 'offered': offered, 'guns': {gun: items.itemcatalog.GUNS[gun]}, 'story': story, 'gun': gun}
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(data, f)
    try:
        fn = JS[JS.index('  const GUN_MAX = '):JS.index('  function wdAddAll(')]
        script = """const D = require(%s);
          const S = {wd: {story: D.story}}, WDX = {byId: new Map(D.fits.map(e => [e.id, e])), guns: D.guns, fits: {[D.gun]: D.fits}};
          const wdChar = () => ({guns: D.have ? {[D.gun]: D.have} : {}}), draftOf = () => ({items: {}});
          const wdKey = (w, id, g) => w + ':' + id + ':' + g;
          %s
          console.log(JSON.stringify(wdGearBulk('f', 'jason', D.gun, D.offered).map(e => e.id)));""" % (json.dumps(f.name), fn)
        out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr[-2000:])
        return json.loads(out.stdout), base
    finally:
        os.unlink(f.name)


class EngineStopsAtWhatTheGameKeeps(unittest.TestCase):
    def test_a_fourth_kit_is_left_out_and_logged(self):
        b = with_lists(make_save())
        add = {'add': [{'owner': 'lucia', 'item': '%08x' % POLYMER}] + [
            {'owner': 'lucia', 'item': e['id'], 'gun': '%08x' % POLYMER} for e in items.itemcatalog.ITEMS
            if e['k'] == 'weapon_kit' and not e.get('b') and '%08x' % POLYMER in e.get('g', []) and 'L' in e['c']]}
        self.assertGreaterEqual(len(add['add']) - 1, 3)                     # the polymer gun has 3 variants or more
        out, log = items.apply(b, add)
        kits, _, _, _ = shape(out, 'lucia', '%08x' % POLYMER)
        most = items.kit_max(POLYMER)                                       # 1.60.0 (#364): 5 on the K17, as game saves hold it
        self.assertEqual(kits, most)                                        # its base kit and the variants up to that
        full = [x for x in log if x.get('step') == 'gun_full']
        self.assertEqual(len(full), 1)
        self.assertEqual(full[0]['leftOut'], len(add['add']) - most)
        self.assertTrue(full[0]['label'].startswith('Gun items left out (Lucia), past what the game keeps for one gun: '))
        again, log2 = items.apply(out, add)                                 # nothing more goes in the second time
        self.assertEqual(again, out)

    @unittest.skipUnless(os.path.isfile(ZIP), "the owner's game-written 20261206-175125 saves")
    def test_add_all_for_the_carbine_stays_within_the_game_shape(self):
        b = zip_save()
        out, log = items.apply(b, give_everything(b, 'lucia', CARBINE))     # 1.55.0's every kit, part and camo
        kits, most, slot, _ = shape(out, 'lucia', CARBINE)
        # 1.60.0 (#364): the Duke 556's own bound, 8 kits as game-written saves hold it (items.py MORE VERSIONS ON SOME GUNS)
        self.assertLessEqual(kits, items.kit_max(int(CARBINE, 16)))
        self.assertTrue(all(x <= y for x, y in zip((most, slot), (34, 5))))
        self.assertTrue(any(x.get('step') == 'gun_full' for x in log))
        self.assertEqual(gungear.read(out)['lucia']['guns'][CARBINE]['odd'], [])
        guns.check_kept(guns.held_weapons(b), guns.held_weapons(out))       # nothing the gun had changed


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
@unittest.skipUnless(os.path.isfile(A6AS), "the owner's game-written A6as save")
class ThePagesAddAllForOneGun(unittest.TestCase):
    """The Kalinga .50 as the game wrote it in A6as: only Gil's kit, in use."""
    @classmethod
    def setUpClass(cls):
        cls.b = open(A6AS, 'rb').read()

    def test_the_kalinga_gets_what_the_game_keeps(self):
        picks, base = ui_add_all(self.b, 'jason', KALINGA)
        kinds = [items.ITEMS[int(x, 16)]['k'] for x in picks]
        self.assertEqual(picks[0], FAIRVIEW_KIT)                            # its standard kit first, so parts fit
        self.assertNotIn(GILS, picks)                                       # held already
        self.assertNotIn(BLACK_EAGLE, picks)                                # a story variant, story items off
        self.assertIn(CONVICT, picks)                                       # Gil's and Convict: 2 variants
        self.assertEqual(kinds.count('camo'), 1)
        out, log = items.apply(self.b, {'add': [{'owner': 'jason', 'item': x, 'gun': KALINGA} for x in picks]})
        g = gungear.read(out)['jason']['guns'][KALINGA]
        self.assertEqual(g['odd'], [])                                      # as the game writes a gun
        self.assertFalse(any(x.get('step') == 'gun_full' for x in log))     # the page picked within the bounds
        kits, most, slot, camos = shape(out, 'jason', KALINGA)
        self.assertLessEqual((kits, most, slot, camos), (3, 34, 5, 1))

    def test_with_story_items_still_two_variants(self):
        picks, _ = ui_add_all(self.b, 'jason', KALINGA, story=True)
        self.assertEqual(len([x for x in picks if x in (CONVICT, BLACK_EAGLE)]), 1)


class ResetTakesOutWhatTheAddWrote(unittest.TestCase):
    def setUp(self):
        self.b = with_lists(make_save())
        self.add = {'add': [{'owner': 'lucia', 'item': '%08x' % POLYMER}, {'owner': 'lucia', 'item': '%08x' % K17}]}

    def test_remove_puts_the_variant_back_as_unowned(self):
        out, _ = items.apply(self.b, self.add)
        self.assertEqual(states(out)[K17], 15)
        back, log = gungear.apply(out, {'remove': [{'owner': 'lucia', 'gun': '%08x' % POLYMER, 'item': '%08x' % K17}]})
        self.assertEqual(states(back)[K17], 0)
        self.assertEqual(states(back), states(self.b))                      # every state as before the add
        line = [x for x in log if x.get('step') == 'variant_unheld']
        self.assertEqual((line[0]['ids'], line[0]['states']), (['%08x' % K17], {'%08x' % K17: [15, 0]}))
        self.assertEqual(wu.status(back)['stale'], 0)

    def test_reset_too(self):
        out, _ = items.apply(self.b, self.add)
        back, _ = gungear.apply(out, {'reset': [{'owner': 'lucia', 'gun': '%08x' % POLYMER}]})
        self.assertEqual(states(back)[K17], 0)

    def test_a_variant_the_other_character_still_holds_stays_owned(self):
        add = {'add': self.add['add'] + [{'owner': 'jason', 'item': '%08x' % POLYMER}, {'owner': 'jason', 'item': '%08x' % K17}]}
        out, _ = items.apply(self.b, add)
        back, log = gungear.apply(out, {'remove': [{'owner': 'lucia', 'gun': '%08x' % POLYMER, 'item': '%08x' % K17}]})
        self.assertEqual(states(back)[K17], 15)
        self.assertFalse(any(x.get('step') == 'variant_unheld' for x in log))


class RepairingASaveResetBefore157(unittest.TestCase):
    def setUp(self):
        b = with_lists(make_save())
        out, _ = items.apply(b, {'add': [{'owner': 'lucia', 'item': '%08x' % POLYMER}, {'owner': 'lucia', 'item': '%08x' % K17}]})
        with mock.patch.object(wu, 'after_removal', lambda b: (b, [])):     # 1.56.0's Remove: the state stays at 15
            self.old, _ = gungear.apply(out, {'remove': [{'owner': 'lucia', 'gun': '%08x' % POLYMER, 'item': '%08x' % K17}]})

    def test_status_and_fix(self):
        self.assertEqual(states(self.old)[K17], 15)
        st = wu.status(self.old)
        self.assertEqual((st['stale'], st['staleIds'], st['count']), (1, ['%08x' % K17], 0))
        fixed, log = savedit.apply(self.old, {'fixVariants': True})
        self.assertEqual(states(fixed)[K17], 0)
        self.assertEqual(wu.status(fixed)['stale'], 0)
        self.assertIn('Weapon variants no longer held, no longer marked owned', [x.get('label') for x in log])
        again, log2 = wu.apply(fixed)
        self.assertEqual((again, log2), (fixed, []))

    def test_the_next_item_edit_fixes_it_too(self):
        out, log = items.apply(self.old, {'add': [{'owner': 'jason', 'item': '%08x' % POLYMER}]})
        self.assertEqual(states(out)[K17], 0)
        self.assertTrue(any(x.get('step') == 'variant_unheld' for x in log))

    def test_the_games_own_unheld_kit_and_unreadable_inventories_are_left_alone(self):
        b = with_lists(make_save(), bb=[(0xfa12e791, 15), (PETE, 15)])
        self.assertEqual(wu.status(b)['staleIds'], ['%08x' % PETE])        # fa12e791: the game holds it so itself
        with mock.patch.object(wu, 'held', lambda s: None):
            self.assertEqual(wu.status(b)['stale'], 0)


@unittest.skipUnless(all(os.path.isfile(p) for p in GAME), "the owner's game-written saves")
class GameSaves(unittest.TestCase):
    def test_no_game_save_has_a_stale_variant(self):
        import glob
        paths = GAME + sorted(glob.glob('/home/helm/projects/gta-6-save/backups/*/decrypted-original/*/SARC*'))
        for p in paths:
            with self.subTest(p=p[-40:]):
                self.assertEqual(wu.status(open(p, 'rb').read())['stale'], 0)

    def test_the_kalinga_after_add_all_and_reset(self):
        # zymdog's case on A6as (Gil's Kalinga .50 only): Add all as 1.56.0 picked it (every kit, no any-gun camo),
        # then Reset: no variant is left marked owned, and the unlock lists are as the game wrote them
        b = open(A6AS, 'rb').read()
        with mock.patch.multiple(items, GAME_MAX_KITS=999, GAME_MAX_PARTS=999, GAME_MAX_PER_SLOT=999):
            ch = give_everything(b, 'jason', KALINGA, anycamo=False)
            ch['add'].insert(0, {'owner': 'jason', 'item': FAIRVIEW_KIT, 'gun': KALINGA})
            out, _ = items.apply(b, ch)
        self.assertIn('many_kits', gungear.read(out)['jason']['guns'][KALINGA]['odd'])
        self.assertEqual(wu.status(out)['stale'], 0)
        back, _ = savedit.apply(out, {'gunGear': {'reset': [{'owner': 'jason', 'gun': KALINGA}]}})
        self.assertEqual(gungear.read(back)['jason']['guns'][KALINGA]['odd'], [])
        s0, s1 = fl.Save(b), fl.Save(back)
        f0, _ = wu._lists(s0)
        f1, _ = wu._lists(s1)
        variants = lambda f: {k: v[2] for k, v in f.items() if k in wu.VARIANT_KITS}
        self.assertEqual(variants(f1), variants(f0))
        self.assertEqual(wu.status(back)['stale'], 0)


class Page(unittest.TestCase):
    def test_wired(self):
        self.assertIn("for (const e of c === 'gear' ? wdGearBulk(file, who, g, shown ? list : list.filter(wdBulkOK)) : list)", JS)
        self.assertIn("all.disabled = cat === 'gear' && W.gun ? !wdGearBulk(", JS)
        self.assertIn('Fix weapon variants taken out of guns (${nf.format(st)})', JS)
        self.assertIn("variantStates?.stale ? [{label: 'Weapon variants no longer held, no longer marked owned'", JS)

    def test_translated(self):
        keys = ('Add all in this category picks only what the game itself keeps on one gun: up to {0} kits with at most {1} weapon variants (character and story variants only with story items on), one camo, {2} parts for one slot and {3} under the standard kit. Save Garage leaves out anything past that when it saves.',
                'Save Garage leaves out anything past that when it saves.',
                'A weapon variant taken out of this gun is still marked as owned in this save, which the game never writes.',
                'Fix weapon variants taken out of guns ({0})', 'Weapon variants no longer held, no longer marked owned',
                'Gun items left out (Lucia), past what the game keeps for one gun: {0}',
                'Gun items left out (Jason), past what the game keeps for one gun: {0}',
                'This marks each one as not owned again, as the game keeps a variant nobody has.',
                'Reset and Remove do it themselves from now on.')
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (f.stem, k))
                self.assertNotIn('—', d[k])


if __name__ == '__main__':
    unittest.main()
