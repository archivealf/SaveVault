"""What a gun holds, with a Remove per item, Use this kit / Fit and Reset to the standard kit (1.56.0, GitHub #199,
louieuser on Xbox: the game crashed after everything was given for one gun, and the page had no way back), and ONE
FITTED PER SLOT for the adds (items.py, guns.py). Also notrockstargames on Discord ("lost all my gold camos"): no gun
edit drops or unfits a part the player had; Legendary weapons put the reward kit in use, and 'use' puts the old kit
back. On the synthetic saves of test_guns_keep_rewards.py, and on the owner's game-written saves where they are on this
machine (read only, skipped elsewhere); an Xbox container round trip with test_xboxsave's test keys."""
import json
import os
import pathlib
import sys
import unittest
import zipfile
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import guns
import gungear
import itemcatalog
import items
import money as M
import savedit
import weaponawards
from test_guns_keep_rewards import reward_save, with_awards, CURSED, LITTLE_FRIEND

ROOT = pathlib.Path(__file__).resolve().parents[1]
ZIP = '/home/helm/projects/gta-6-save/saves/20261206-175125.zip'      # game-written (gamekits.py, gen_weaponcamos.py)
ZIP_SAVE = '20261206-175125/dec/sdimg_SAVEDATASARC0002/SARC0002'
A6AS = '/home/helm/projects/gta-6-save/research_scratch/features/saves/A6as'   # game-written; Jason holds two rows of three guns
GAME = [A6AS, '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC0001/SARC0001',
        '/home/helm/projects/gta-6-save/research_scratch/timestamps/data/20261130-125040/dec/sdimg_SAVEDATASARC0008/SARC0008']
CARBINE = '298d4e30'                                         # weaponspec_autorifle_carbine_default (Duke 556)


def zip_save():
    with zipfile.ZipFile(ZIP) as z:
        return z.read(ZIP_SAVE)


def slots(b, who):
    """{gun key: {kit guid: {slot: [fitted flags]}}} for every gun of the character."""
    _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
    st = items._State(invs[guns.NTH[who]], who)
    out = {}
    for w in st.guns:
        for i, row in enumerate(gungear._gun_rows(st, w)):
            per = {}
            for k in st.kids[row['guid']]:
                d = defaultdict(list)
                for c in st.kids[k['guid']]:
                    d[c['slot']].append(st.eq[c['guid']] is True)
                per[k['guid']] = dict(d)
            out[gungear._gun_key(w, i)] = per
    return out


def give_everything(b, who, gun, anycamo=True):
    """1.55.0's Add all in this category for one gun (Weapon parts): every kit, part, camo and finish that fits it."""
    code = items.WHO_CODE[who]
    return {'add': [{'owner': who, 'item': e['id'], 'gun': gun} for e in itemcatalog.ITEMS
                    if e['k'] in ('weapon_kit', 'attachment', 'camo', 'finish') and gun in e.get('g', []) and code in e['c']
                    and not e.get('b') and (anycamo or 'anycamo' not in e['tg'])]}


def inv_text(b):
    return fl.Save(b).text(M.SEC_INV)


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.b = reward_save()

    def test_read_lists_kits_and_why_they_stay(self):
        g = gungear.read(self.b)['lucia']['guns']
        micro, knife = g['241c85a2'], g['8d6185fc']
        self.assertEqual(micro['reset'], {'ok': False, 'why': 'no_standard_kit', 'rows': 0, 'flags': 0})
        self.assertEqual([(k['equipped'], k['remove']) for k in micro['kits']], [(True, 'no_standard_kit'), (False, None)])
        self.assertEqual([(k['standard'], k['remove']) for k in knife['kits']], [(True, 'standard_kit'), (False, None)])
        self.assertTrue(knife['reset']['ok'])

    def test_removing_the_kit_in_use_puts_the_standard_kit_in_use(self):
        out, log = savedit.apply(self.b, {'gunGear': {'remove': [{'owner': 'lucia', 'gun': '8d6185fc', 'item': '%08x' % CURSED}]}})
        k = gungear.read(out)['lucia']['guns']['8d6185fc']['kits']
        self.assertEqual([(x['standard'], x['equipped']) for x in k], [(True, True)])
        self.assertEqual(log[0]['label'], 'Gun items removed (Lucia)')
        # read back: the inventory still keeps every rule the game keeps
        guns._view(guns._inventories(inv_text(out))[1][0], 'lucia')

    def test_reset_is_the_same_as_removing_the_variant(self):
        a, _ = gungear.apply(self.b, {'reset': [{'owner': 'lucia', 'gun': '8d6185fc'}]})
        b, _ = gungear.apply(self.b, {'remove': [{'owner': 'lucia', 'gun': '8d6185fc', 'item': '%08x' % CURSED}]})
        self.assertEqual(a, b)
        again, log = gungear.apply(a, {'reset': [{'owner': 'lucia', 'gun': '8d6185fc'}]})
        self.assertEqual((again, log), (a, []))                         # nothing left to do

    def test_never_removed(self):
        std = '%08x' % M.joaat('weaponkit_melee_knife_fixed_001')
        for choice, why in (({'remove': [{'owner': 'lucia', 'gun': '8d6185fc', 'item': std}]}, 'standard_kit'),
                            ({'remove': [{'owner': 'lucia', 'gun': '241c85a2', 'item': '71ce2f14'}]}, 'no_standard_kit'),
                            ({'reset': [{'owner': 'lucia', 'gun': '241c85a2'}]}, 'no standard kit')):
            with self.subTest(why):
                with self.assertRaises(fl.FeatureError) as e:
                    savedit.apply(self.b, {'gunGear': choice})
                self.assertEqual(str(e.exception), 'not_offered')

    def test_a_found_weapon_stays(self):
        award = weaponawards.AWARDS[CURSED][0]
        b = with_awards(self.b, [award])
        k = gungear.read(b)['lucia']['guns']['8d6185fc']['kits']
        self.assertEqual([(x['award'], x['remove']) for x in k], [(False, 'standard_kit'), (True, 'award')])
        out, _ = gungear.apply(b, {'reset': [{'owner': 'lucia', 'gun': '8d6185fc'}]})
        k = gungear.read(out)['lucia']['guns']['8d6185fc']['kits']
        self.assertEqual([(x['standard'], x['equipped']) for x in k], [(True, True), (False, False)])   # kept, not in use

    def test_use_puts_a_kit_back_in_use(self):
        out, log = gungear.apply(self.b, {'use': [{'owner': 'lucia', 'gun': '241c85a2', 'item': '%08x' % LITTLE_FRIEND}]})
        k = gungear.read(out)['lucia']['guns']['241c85a2']['kits']
        self.assertEqual([x['equipped'] for x in k], [False, True])
        self.assertEqual(log[0]['label'], 'Gun items put back in use (Lucia)')
        with self.assertRaises(fl.FeatureError) as e:                   # not both taken out and put in use
            gungear.apply(self.b, {'use': [{'owner': 'lucia', 'gun': '8d6185fc', 'item': '%08x' % CURSED}],
                                   'remove': [{'owner': 'lucia', 'gun': '8d6185fc', 'item': '%08x' % CURSED}]})
        self.assertEqual(str(e.exception), 'not_offered')

    def test_bad_requests(self):
        for c in ({'remove': 'x'}, {'what': []}, {'reset': [{'owner': 'lucia'}]}, {'remove': [{'owner': 'lucia', 'gun': 'zz', 'item': '1'}]},
                  {'reset': [{'owner': 'nobody', 'gun': '8d6185fc'}]}, {'reset': [{'owner': 'lucia', 'gun': '8d6185fc#0'}]}):
            with self.subTest(c):
                with self.assertRaises(fl.FeatureError) as e:
                    gungear.apply(self.b, c)
                self.assertEqual(str(e.exception), 'bad_request')
        with self.assertRaises(fl.FeatureError) as e:
            gungear.apply(self.b, {'reset': [{'owner': 'jason', 'gun': '8d6185fc'}]})
        self.assertEqual(str(e.exception), 'gun_not_owned')

    def test_the_app_passes_it_on(self):
        import app
        e = app.patch_edits({'gunGear': {'reset': [{'owner': 'lucia', 'gun': '8d6185fc'}]}})
        self.assertEqual(e['gunGear'], {'reset': [{'owner': 'lucia', 'gun': '8d6185fc'}]})
        with self.assertRaises(ValueError):
            app.patch_edits({'gunGear': ['x']})


@unittest.skipUnless(os.path.isfile(ZIP), "the owner's game-written 20261206-175125 saves")
class GiveEverythingForOneGun(unittest.TestCase):
    """The #199 case on a game-written save: 1.55.0's Add all for Lucia's Duke 556."""
    @classmethod
    def setUpClass(cls):
        cls.b = zip_save()

    def test_a_game_save_holds_nothing_odd(self):
        for who, v in gungear.read(self.b).items():
            self.assertEqual({k: g['odd'] for k, g in v['guns'].items() if g['odd']}, {}, who)

    def test_every_slot_has_exactly_one_part_fitted(self):
        out, _ = items.apply(self.b, give_everything(self.b, 'lucia', CARBINE))
        for kit, per in slots(out, 'lucia')[CARBINE].items():
            for slot, fl_ in per.items():
                self.assertEqual(sum(fl_), 1, '%08x' % slot)
        guns.check_kept(guns.held_weapons(self.b), guns.held_weapons(out))   # nothing the gun had changed

    def test_the_old_shape_is_marked_and_reset_undoes_it_byte_for_byte(self):
        # what 1.55.0 and 1.56.0 wrote, past what the game keeps on a gun (1.57.0 leaves that out: items.py WHAT ONE GUN
        # HOLDS), built here with the limits lifted
        from unittest.mock import patch
        with patch.multiple(items, GAME_MAX_KITS=999, GAME_MAX_PARTS=999, GAME_MAX_PER_SLOT=999):
            out, _ = items.apply(self.b, give_everything(self.b, 'lucia', CARBINE))
        g = gungear.read(out)['lucia']['guns'][CARBINE]
        self.assertTrue({'many_camos', 'many_kits', 'many_parts', 'many_in_slot'} <= set(g['odd']), g['odd'])
        self.assertGreater(g['reset']['rows'], 200)
        back, log = savedit.apply(out, {'gunGear': {'reset': [{'owner': 'lucia', 'gun': CARBINE}]}})
        self.assertEqual(inv_text(back), inv_text(self.b))                 # the inventory exactly as the game wrote it
        self.assertEqual([x['step'] for x in log if x.get('step', '').startswith('gun_')], ['gun_reset', 'gun_items'])
        self.assertEqual(gungear.read(back)['lucia']['guns'][CARBINE]['reset']['why'], 'done')

    def test_removing_a_fitted_part_fits_another_in_its_slot(self):
        out, _ = items.apply(self.b, give_everything(self.b, 'lucia', CARBINE, anycamo=False))
        g = gungear.read(out)['lucia']['guns'][CARBINE]
        std = next(k for k in g['kits'] if k['standard'])
        part = next(p for p in std['parts'] if p['equipped'] and p['remove'] is None
                    and sum(1 for q in std['parts'] if q['slot'] == p['slot']) > 1)
        out2, _ = gungear.apply(out, {'remove': [{'owner': 'lucia', 'gun': CARBINE, 'kit': std['item'], 'item': part['item']}]})
        std2 = next(k for k in gungear.read(out2)['lucia']['guns'][CARBINE]['kits'] if k['standard'])
        same = [p for p in std2['parts'] if p['slot'] == part['slot']]
        self.assertNotIn(part['item'], [p['item'] for p in same])
        self.assertEqual(sum(p['equipped'] for p in same), 1)
        fac = next(p for p in std['parts'] if p['factory'])
        with self.assertRaises(fl.FeatureError):
            gungear.apply(out, {'remove': [{'owner': 'lucia', 'gun': CARBINE, 'kit': std['item'], 'item': fac['item']}]})

    def test_fit_another_part(self):
        out, _ = items.apply(self.b, give_everything(self.b, 'lucia', CARBINE, anycamo=False))
        std = next(k for k in gungear.read(out)['lucia']['guns'][CARBINE]['kits'] if k['standard'])
        part = next(p for p in std['parts'] if not p['equipped'])
        out2, _ = gungear.apply(out, {'use': [{'owner': 'lucia', 'gun': CARBINE, 'kit': std['item'], 'item': part['item']}]})
        std2 = next(k for k in gungear.read(out2)['lucia']['guns'][CARBINE]['kits'] if k['standard'])
        same = [p for p in std2['parts'] if p['slot'] == part['slot']]
        self.assertEqual([p['item'] for p in same if p['equipped']], [part['item']])

    def test_xbox_container_round_trip(self):
        import xboxsave as X
        from test_xboxsave import KEYS, template
        out, _ = items.apply(self.b, give_everything(self.b, 'lucia', CARBINE))
        try:
            box = X.encode(out, template(version=X.XBOX), KEYS)
        except X.XboxSaveError as e:
            self.skipTest('not a JSAV the container takes: %s' % e)
        jsav, h = X.decode(box, KEYS)
        self.assertEqual(h.version, X.XBOX)
        fixed, _ = savedit.apply(jsav, {'gunGear': {'reset': [{'owner': 'lucia', 'gun': CARBINE}]}})
        back, _ = X.decode(X.encode(fixed, box, KEYS), KEYS)
        self.assertEqual(inv_text(back), inv_text(self.b))


@unittest.skipUnless(all(os.path.isfile(p) for p in GAME), "the owner's game-written saves")
class GameSaves(unittest.TestCase):
    def test_no_game_save_is_odd(self):
        for p in GAME:
            for who, v in gungear.read(open(p, 'rb').read()).items():
                with self.subTest(p=p[-40:], who=who):
                    self.assertEqual({k: g['odd'] for k, g in v['guns'].items() if g['odd']}, {})

    def test_guns_everything_fits_one_part_per_slot_and_keeps_every_flag(self):
        for p in GAME:
            b = open(p, 'rb').read()
            out, _ = savedit.apply(b, {'guns': {'complete': True, 'named': True}})
            guns.check_kept(guns.held_weapons(b), guns.held_weapons(out))       # strict: flags too
            for who in ('lucia', 'jason'):
                for key, per in slots(out, who).items():
                    for kit, d in per.items():
                        for slot, fl_ in d.items():
                            self.assertEqual(sum(fl_), 1, (p[-30:], who, key, '%08x' % slot))

    def test_two_rows_of_one_gun(self):
        g = gungear.read(open(A6AS, 'rb').read())['jason']['guns']
        self.assertIn(CARBINE + '#2', g)
        self.assertEqual((g[CARBINE + '#2']['weapon'], g[CARBINE + '#2']['row']), (CARBINE, 1))

    def test_gold_camos_legendary_takes_guns_off_their_kit_and_use_puts_them_back(self):
        # notrockstargames (Discord, 8 Dec 2026): no row is lost; the kits in use go off, and 'use' undoes it exactly
        b = open(A6AS, 'rb').read()
        out, _ = savedit.apply(b, {'guns': {'legendary': {'lucia': 'all', 'jason': 'all'}}})
        h0, h1 = guns.held_weapons(b), guns.held_weapons(out)
        guns.check_kept(h0, h1, strict=False)
        off = {w: [g for g, r in h0[w].items() if r[5] and not h1[w][g][5]] for w in h0}
        self.assertTrue(all(h1[w][g][1] == h0[w][g][1] for w in off for g in off[w]))
        self.assertTrue(all(off.values()))
        _, invs = guns._inventories(inv_text(out))
        use = []
        for w, gs in off.items():
            st = items._State(invs[guns.NTH[w]], w)
            for g in gs:
                row = h0[w][g][3]
                gun = st.view['by_guid'][row]['item']
                i = [r['guid'] for r in gungear._gun_rows(st, gun)].index(row)
                use.append({'owner': w, 'gun': gungear._gun_key(gun, i), 'item': '%08x' % h0[w][g][1]})
        back, _ = savedit.apply(out, {'gunGear': {'use': use}})
        h2 = guns.held_weapons(back)
        self.assertEqual({w: {g: h2[w][g] for g in rows} for w, rows in h0.items()}, h0)

    def test_the_other_gun_edits_change_nothing_a_character_had(self):
        for p in GAME:
            b = open(p, 'rb').read()
            edits = [{'guns': {'variants': {'lucia': 'all', 'jason': 'all'}, 'named': True}},
                     {'guns': {'mods': {'lucia': 'all', 'jason': 'all'}}}, {'fixVariants': True},
                     {'items': {'add': [x for w in ('lucia', 'jason') for g in sorted(gungear.read(b)[w]['guns'])
                                        if '#' not in g for x in give_everything(b, w, g, anycamo=False)['add']]}}]
            for e in edits:
                with self.subTest(p=p[-30:], edit=list(e)[0]):
                    out, _ = savedit.apply(b, e)
                    guns.check_kept(guns.held_weapons(b), guns.held_weapons(out))   # strict: every flag kept


class Page(unittest.TestCase):
    APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
    TEXTS = ['What this gun has in this save', 'Reset to the standard kit', 'Keep this gun as it is', 'Use this kit', 'Fit',
             'Not as the game writes it', 'Gun items removed (Lucia)', 'Gun items removed (Jason)',
             'Guns reset to the standard kit (Lucia)', 'Guns reset to the standard kit (Jason)',
             'Gun items put back in use (Lucia)', 'Gun items put back in use (Jason)', 'Reset takes it out', 'Goes with its kit',
             'Standard kit: stays', 'Standard part: stays', 'Found in the game: stays', 'Weapon parts',
             'A gun part for a slot with nothing fitted is fitted, as the game fits a part you buy.',
             'More than one camo. The game keeps one, fitted.']

    def test_wired(self):
        for k in ('gunGear: ggEdit(d.gunGear)', "ggKey(e?.gunGear)", "a.startsWith('gg-')", 'ggReview(d.gunGear)',
                  "ggPanel(s, who, W.gun)", "!e.tg.includes('anycamo')"):
            self.assertIn(k, self.APP)

    def test_translated(self):
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for t in self.TEXTS:
                self.assertTrue(d.get(t), (f.name, t))
                self.assertNotIn('—', d[t])


if __name__ == '__main__':
    unittest.main()
