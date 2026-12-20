"""Gun parts for a gun with no standard kit (1.52.1; corepanic, 100ip, muzzylord and 0_cbz on Discord, 6 Dec 2026: "A part
is for a gun with no standard kit to fit it on" blocked every save). A part, camo or finish goes under the gun's
standard kit; a gun held with only a reward kit (the Little Friend W-10's micro SMG) has none. The part is now left out
with a log line naming the gun, and the rest of the edit is written; no weapon, kit or part the save holds changes.
Until 1.53.0 the Guns tab also added the Kozlov KVGA-12 and six other More guns with only a reward or edition kit; they
come with the shop's standard kit now (gamekits.py), so their parts fit; so does the Goodwin LMG 6 since 1.55.0 (until then
Francisco's story kit only).
On the synthetic saves of test_guns_keep_rewards.py, and on the owner's game-written saves where they are (skipped
elsewhere)."""
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import guns
import itemcatalog
import items
import money as M
import savedit
from test_guns_keep_rewards import reward_save, everything

MICRO = '241c85a2'                                   # weaponspec_smg_micro_default: Lucia holds it with reward kits only
MICRO_PART = '1878be48'                               # one of its attachments, not a factory part
KOZLOV = '62315124'                                   # weaponspec_shotgun_auto_default: More guns, the shop's kit since 1.53.0
KOZLOV_PART = '0e4e3ca1'
# a gun Jason gets from the catalogue's recipe (the synthetic save has no wardrobe to take a garment)
OTHER_GUN = next(w for w, g in sorted(itemcatalog.GUNS.items()) if g.get('kit') and not g.get('u') and w not in (MICRO, KOZLOV)
                 and 'J' in next(e['c'] for e in itemcatalog.ITEMS if e['id'] == w))
GAME_SAVES = ['/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC0001/SARC0001',
              '/home/helm/projects/gta-6-save/research_scratch/timestamps/data/20261130-125040/dec/sdimg_SAVEDATASARC0008/SARC0008']


def parts_under(b, who, gun):
    """Every item under any kit of the character's rows of that gun."""
    _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
    st = items._State(invs[guns.NTH[who]], who)
    kids = st.kids
    out = set()
    for r in st.view['rows']:
        if r['list'] == 3 and r['item'] == int(gun, 16):
            for k in kids[r['guid']]:
                out |= {c['item'] for c in kids[k['guid']]}
    return out


class NoStandardKit(unittest.TestCase):
    def setUp(self):
        self.b = reward_save()

    def test_part_alone_is_left_out_with_a_note(self):
        out, log = items.apply(self.b, {'add': [{'owner': 'lucia', 'item': MICRO_PART, 'gun': MICRO}]})
        self.assertEqual(out, self.b)                                       # nothing the game can't hold is written
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]['step'], 'no_base_kit')
        self.assertEqual(log[0]['leftOut'], 1)
        self.assertEqual(log[0]['parts'], [{'item': MICRO_PART, 'gun': MICRO}])
        self.assertIn('Gun parts left out (Lucia), no standard kit to fit them on: ', log[0]['label'])

    def test_rest_of_the_edit_is_written(self):
        choice = {'add': [{'owner': 'lucia', 'item': MICRO_PART, 'gun': MICRO}, {'owner': 'jason', 'item': OTHER_GUN}]}
        out, log = savedit.apply(self.b, {'items': choice})
        want, _ = savedit.apply(self.b, {'items': {'add': [{'owner': 'jason', 'item': OTHER_GUN}]}})
        self.assertNotEqual(out, self.b)
        self.assertEqual(out, want)                                         # exactly the other gun, the part left out
        self.assertTrue(any(x.get('step') == 'no_base_kit' for x in log))
        self.assertEqual(guns.held_weapons(out)['lucia'], guns.held_weapons(self.b)['lucia'])   # her reward kits stay as they were
        self.assertNotIn(int(MICRO_PART, 16), parts_under(out, 'lucia', MICRO))

    def test_with_the_standard_kit_picked_the_part_fits(self):
        base = itemcatalog.GUNS[MICRO]['kit']
        choice = {'add': [{'owner': 'lucia', 'item': MICRO_PART, 'gun': MICRO}, {'owner': 'lucia', 'item': base, 'gun': MICRO}]}
        out, log = items.apply(self.b, choice)
        self.assertFalse(any(x.get('step') == 'no_base_kit' for x in log))
        self.assertIn(int(MICRO_PART, 16), parts_under(out, 'lucia', MICRO))
        guns.check_kept(guns.held_weapons(self.b), guns.held_weapons(out), strict=False)

    def test_classify_still_names_it(self):
        _, res = items.classify(self.b, {'add': [{'owner': 'lucia', 'item': MICRO_PART, 'gun': MICRO}]})
        self.assertEqual(res, ['no_base_kit'])

    def test_more_guns_pick_with_its_parts(self):
        # the Guns tab adds the Kozlov KVGA-12 by its recipe (1.53.0: the shop's standard kit and its parts, gamekits.py)
        # and the Wardrobe and gear section has its attachments picked: the part goes under that kit, nothing left out
        c = next(x for x in guns.read(self.b)['characters'] if x['key'] == 'jason')
        self.assertIn(KOZLOV, [g['id'] for g in c['experimental']])
        edits = {'guns': {'experimental': {'jason': [KOZLOV]}},
                 'items': {'add': [{'owner': 'jason', 'item': KOZLOV_PART, 'gun': KOZLOV}]}}
        out, log = savedit.apply(self.b, edits)
        self.assertFalse([x for x in log if x.get('step') == 'no_base_kit'])
        self.assertIn(int(KOZLOV_PART, 16), parts_under(out, 'jason', KOZLOV))

    def test_everything_and_every_part_saves(self):
        gch = everything(self.b)
        add = [{'owner': 'lucia', 'item': MICRO_PART, 'gun': MICRO}, {'owner': 'jason', 'item': KOZLOV_PART, 'gun': KOZLOV}]
        before = guns.held_weapons(self.b)
        out, log = savedit.apply(self.b, {'guns': gch, 'items': {'add': add}})
        guns.check_kept(before, guns.held_weapons(out))                    # strict: nothing held is changed
        self.assertEqual(sum(x['leftOut'] for x in log if x.get('step') == 'no_base_kit'), 1)    # the micro SMG's only
        self.assertIn(int(KOZLOV_PART, 16), parts_under(out, 'jason', KOZLOV))


@unittest.skipUnless(all(os.path.exists(p) for p in GAME_SAVES), "the owner's game-written saves aren't here")
class GameSaves(unittest.TestCase):
    def test_guns_everything_with_every_gear_pick(self):
        for path in GAME_SAVES:
            b = open(path, 'rb').read()
            gch = everything(b)
            add = []
            for who in ('lucia', 'jason'):
                picked = set(gch.get(who, [])) | set(gch['experimental'].get(who, []))
                for g in sorted(picked):
                    rec = itemcatalog.GUNS.get(g) or {}
                    factory = {p[0] for p in rec.get('p', [])}
                    add += [{'owner': who, 'item': e['id'], 'gun': g} for e in itemcatalog.ITEMS
                            if g in (e.get('g') or []) and e['k'] in items.PART_KINDS and e['id'] not in factory
                            and 'anycamo' not in e['tg']                # 1.55.0: left out of the bulk adds, one at a time
                            and ('L' if who == 'lucia' else 'J') in e['c']]
            before = guns.held_weapons(b)
            out, log = savedit.apply(b, {'guns': gch, 'items': {'add': add}})
            self.assertNotEqual(out, b)
            guns.check_kept(before, guns.held_weapons(out))
            # until 1.55.0 the Goodwin LMG 6 came with Francisco's story kit only, so its camos were left out; since it
            # comes with the shop's standard kit (gamekits.py) every gun the Guns tab adds has a kit for its parts
            self.assertFalse(any(x.get('step') == 'no_base_kit' for x in log), path)


if __name__ == '__main__':
    unittest.main()
