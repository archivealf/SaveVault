"""Story missions not finished yet keep their clothes and guns out of the bulk adds, and the experimental way out for a
mission already stuck on them (engine/storyblock.py, 1.58.0; Discord, 1.57.0: Bird in the Hand's wardrobe showed only
Exit after every garment was added, Gear Up's gun shop had nothing to sell after every gun was added).

The data tests run anywhere. The save tests read copies (in memory) of saves on the development machine and are skipped
where they aren't: the owner's game-written playthrough A (A0 to A6a), saves/SARC0002 (an edited Chapter 3 save that
holds the Bird in the Hand garments) and A6a for the gun rows. Nothing from a save is kept here."""
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (puts engine on sys.path)

import featurelib as fl  # noqa: E402
import guns  # noqa: E402
import itemcatalog  # noqa: E402
import items  # noqa: E402
import money  # noqa: E402
import savedit  # noqa: E402
import storyblock as SB  # noqa: E402
import weapontypes  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
FEAT = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME_A = [FEAT + n for n in ('A0', 'A1', 'A2', 'A3', 'A4', 'A5', 'A6a')]
BEFORE_BIRD = FEAT + 'A3'                    # game-written, Chapter 4: Bird in the Hand still to come
END = FEAT + 'A6a'                           # game-written, the story finished
SARC2 = '/home/helm/projects/gta-6-save/saves/SARC0002'
BIRD, GEARUP = 0x5f04e6e1, 0x5cb7db5c


def _load(p):
    with open(p, 'rb') as f:
        return f.read()                      # a copy in memory: the file is never written


def _inv(b):
    _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    return invs


def _n_items(inv):
    return len(items._column(inv[money.K_ITEMS]))


class Data(unittest.TestCase):
    def test_each_mission_names_its_items(self):
        n = {m: {w: len(v) for w, v in SB.ITEMS[m].items()} for m in SB.BY_ID}
        self.assertEqual(n['bird'], {'lucia': 16, 'jason': 13})          # left out: the 5 bird garments and the 24 just before
        self.assertEqual({w: len(v) for w, v in SB.FIX['bird'].items()}, {'lucia': 3, 'jason': 2})   # fixed: its own 5 (#381)
        self.assertEqual(n['gearup'], {'lucia': 0, 'jason': 32})         # Jason's mission
        self.assertEqual(n['thrillbillies'], {'lucia': 23, 'jason': 21})
        self.assertEqual(n['creditcheck'], {'lucia': 2, 'jason': 2})
        self.assertEqual(n['hiddencharges'], {'lucia': 27, 'jason': 32})
        self.assertEqual(n['toomuchbaggage'], {'lucia': 29, 'jason': 24})
        self.assertEqual(n['freshevidence'], {'lucia': 0, 'jason': 1})
        self.assertEqual(SB.BY_ID['bird']['done'], (BIRD,))
        self.assertEqual(SB.BY_ID['gearup']['done'], (GEARUP,))

    def test_every_story_garment_but_the_cellerica_cap_has_one_mission(self):
        owner = {}
        for m in SB.MISSIONS:
            for w, hs in SB.ITEMS[m['id']].items():
                for h in hs:
                    self.assertNotIn((w, h), owner, (m['id'], '%08x' % h))
                    owner[(w, h)] = m['id']
        left = sorted(e['id'] for e in itemcatalog.ITEMS if e['k'] == 'clothing' and 'story' in e['tg']
                      and not any(h == int(e['id'], 16) for _, h in owner))
        self.assertEqual(left, ['8d2fbcf5'])                          # Climbing the Cellerichain's cap: no reliable record

    def test_gear_up_guns_are_the_shops_longarms(self):
        self.assertEqual(len(set(SB.GEARUP_GUNS)), len(SB.GEARUP_GUNS))
        for h in SB.GEARUP_GUNS:
            with self.subTest(gun='%08x' % h):
                self.assertIn(weapontypes.WEAPONS[h][0], ('assault_rifle', 'tactical_rifle', 'small_game_rifle', 'sniper_rifle',
                                                          'shotgun', 'machine_gun', 'launcher'))
                self.assertEqual(items.ITEMS[h]['k'], 'weapon')        # the catalogue gives it, so a bulk add could

    def test_progress_unknown_pends_nothing(self):
        with mock.patch.object(SB, '_done', return_value=None):
            r = SB.read(b'')
        self.assertFalse(r['known'])
        self.assertEqual(r['pending'], {'lucia': [], 'jason': []})
        with mock.patch.object(SB, '_done', return_value=None), self.assertRaises(fl.FeatureError) as e:
            SB.apply(b'', {'missions': ['bird']})
        self.assertEqual(str(e.exception), 'progress_unknown')

    def test_bad_requests(self):
        for c in ({'missions': 'bird'}, {'missions': [1]}, {'other': 1}, 'bird'):
            with self.subTest(c=c), self.assertRaises(fl.FeatureError) as e:
                SB.apply(b'', c)
            self.assertEqual(str(e.exception), 'bad_request')
        with self.assertRaises(fl.FeatureError) as e:
            SB.apply(b'', {'missions': ['nowhere']})
        self.assertEqual(str(e.exception), 'not_offered')
        self.assertEqual(SB.apply(b'x', None), (b'x', []))
        self.assertEqual(SB.apply(b'x', {'missions': []}), (b'x', []))

    def test_a_completion_key_not_a_part(self):
        self.assertIn('storyBlock', savedit.COMPLETION_KEYS)
        self.assertNotIn('storyBlock', savedit.COMPLETION_PARTS)


@unittest.skipUnless(all(os.path.exists(p) for p in GAME_A), 'playthrough A is not on this computer')
class GameWritten(unittest.TestCase):
    def test_no_save_the_game_wrote_owns_a_missions_items_before_it(self):
        """The mechanism's evidence: in every game-written save of playthrough A, a mission not done yet has none of its
        items owned (the story hands them out at the mission or just before it)."""
        for p in GAME_A:
            r = SB.read(_load(p))
            self.assertTrue(r['known'])
            for m in r['missions']:
                if not m['done']:
                    with self.subTest(save=p[-3:], mission=m['id']):
                        self.assertEqual(m['owned'], {'lucia': [], 'jason': []})
                        self.assertFalse(m['canFix'])

    def test_before_bird_in_the_hand_its_items_are_pending(self):
        r = SB.read(_load(BEFORE_BIRD))
        bird = next(m for m in r['missions'] if m['id'] == 'bird')
        self.assertFalse(bird['done'])
        pend = {w: set(v) for w, v in r['pending'].items()}
        for w in ('lucia', 'jason'):
            self.assertTrue(set(bird['items'][w]) <= pend[w])
        self.assertIn('5071bd4a', pend['lucia'])                           # Lucia's tactical trousers
        self.assertEqual(r['roomCap'], items.ITEM_MAX - money.ITEM_RESERVE)

    def test_a_finished_story_pends_nothing(self):
        r = SB.read(_load(END))
        self.assertTrue(all(m['done'] for m in r['missions']))
        self.assertEqual(r['pending'], {'lucia': [], 'jason': []})
        self.assertEqual(SB.apply(_load(END), {'missions': [m['id'] for m in SB.MISSIONS]})[1], [])


@unittest.skipUnless(os.path.exists(SARC2), 'saves/SARC0002 is not on this computer')
class StuckOnClothes(unittest.TestCase):
    def test_bird_in_the_hand_offered_then_fixed(self):
        b = _load(SARC2)
        bird = next(m for m in SB.read(b)['missions'] if m['id'] == 'bird')
        self.assertTrue(bird['canFix'])
        self.assertEqual({w: len(v) for w, v in bird['owned'].items()}, {'lucia': 3, 'jason': 2})   # its own 5 (#381)
        before = _inv(b)
        out, log = SB.apply(b, {'missions': ['bird']})
        self.assertEqual([(x['character'], x['to']) for x in log], [('lucia', 3), ('jason', 2)])
        self.assertTrue(all(x['items'] and x['mission'] == 'bird' for x in log))
        after = _inv(out)
        self.assertEqual(_n_items(after[0]), _n_items(before[0]) - 3)
        self.assertEqual(_n_items(after[1]), _n_items(before[1]) - 2)
        for w, _, n in items.CHARACTERS:
            guns._view(after[n], w)                                          # still as the game lays it out
            gone = set(SB.FIX['bird'][w])
            self.assertFalse(gone & items._State(after[n], w).have)
            self.assertEqual(items._State(before[n], w).have - items._State(after[n], w).have, gone)
            self.assertTrue(set(SB.ITEMS['bird'][w]) - gone <= items._State(after[n], w).have)   # Starting From Zero's stay
        s1, s2 = fl.Save(b), fl.Save(out)
        for h, *_ in s1.ents:                                                # every other section byte for byte
            if h != money.SEC_INV:
                self.assertEqual(s1.text(h), s2.text(h), '%08x' % h)
        bird2 = next(m for m in SB.read(out)['missions'] if m['id'] == 'bird')
        self.assertFalse(bird2['canFix'])
        self.assertEqual(SB.apply(out, {'missions': ['bird']}), (out, []))   # a second run changes nothing

    def test_one_mission_only(self):
        b = _load(SARC2)
        out, log = SB.apply(b, {'missions': ['creditcheck']})
        self.assertEqual(sorted(x['to'] for x in log), [2, 2])
        r = {m['id']: m for m in SB.read(out)['missions']}
        self.assertFalse(r['creditcheck']['canFix'])
        self.assertTrue(r['bird']['canFix'] and r['hiddencharges']['canFix'])

    def test_through_savedit_as_a_completion_key(self):
        b = _load(SARC2)
        out, log = savedit.apply(b, {'completion': {'storyBlock': {'missions': ['bird']}}})
        self.assertEqual(sum(x['to'] for x in log if x.get('mission') == 'bird'), 5)
        self.assertFalse(next(m for m in SB.read(out)['missions'] if m['id'] == 'bird')['canFix'])

    def test_a_worn_garment_stays(self):
        b = _load(SARC2)
        real = SB._holdings

        def wearing(bb):
            h = real(bb)
            have, worn, carried = h['lucia']
            h['lucia'] = (have, worn | {0x5071bd4a}, carried)               # Lucia wearing her tactical trousers
            return h
        with mock.patch.object(SB, '_holdings', wearing):
            out, log = SB.apply(b, {'missions': ['bird']})
        kept = [x for x in log if x.get('kept')]
        self.assertEqual([(x['character'], x['kept'], len(x['items'])) for x in kept], [('lucia', 'worn', 1)])
        self.assertIn(0x5071bd4a, items._State(_inv(out)[0], 'lucia').have)


@unittest.skipUnless(os.path.exists(END), 'A6a is not on this computer')
class StuckOnGuns(unittest.TestCase):
    def test_remove_guns_takes_stored_guns_whole(self):
        b = _load(END)
        t = fl.Save(b).text(money.SEC_INV)
        before = _inv(b)
        v0 = guns._view(before[1], 'jason')
        t2, res = items.remove_guns(t, {'jason': set(SB.GEARUP_GUNS)})
        self.assertEqual(set(res), {'jason'})
        self.assertTrue(res['jason']['removed'] and res['jason']['carried'])  # A6a: some carried, the rest in the trunk
        _, after = guns._inventories(t2)
        v1 = guns._view(after[1], 'jason')                                   # the game's rules still hold
        self.assertEqual(v1['history'], v0['history'])                       # OwnedWeaponsHistory untouched
        self.assertEqual(after[0], before[0])                                # Lucia's inventory untouched
        left = {r['item'] for r in v1['rows'] if r['list'] == 3} & set(SB.GEARUP_GUNS)
        self.assertEqual(left, set(res['jason']['carried']))
        self.assertLess(_n_items(after[1]), _n_items(before[1]) - len(res['jason']['removed']))   # kits and parts went too
        self.assertEqual(items.remove_guns(t2, {'jason': set(SB.GEARUP_GUNS)})[0], t2)

    def test_gear_up_not_done_offers_and_removes_jasons_longarms(self):
        b = _load(END)
        real = SB._done
        with mock.patch.object(SB, '_done', lambda bb: real(bb) - {GEARUP}):
            r = SB.read(b)
            gear = next(m for m in r['missions'] if m['id'] == 'gearup')
            self.assertFalse(gear['done'])
            self.assertTrue(gear['canFix'])
            self.assertEqual(gear['owned']['lucia'], [])
            self.assertTrue(set(r['pending']['jason']) >= {'%08x' % h for h in SB.GEARUP_GUNS})
            out, log = SB.apply(b, {'missions': ['gearup']})
        done = [x for x in log if not x.get('kept')]
        kept = [x for x in log if x.get('kept')]
        self.assertEqual([x['character'] for x in done], ['jason'])
        self.assertEqual([(x['character'], x['kept']) for x in kept], [('jason', 'carried')])
        self.assertIn('H&L Mediator Rifle', done[0]['items'] + kept[0]['items'])
        self.assertEqual(_inv(out)[0], _inv(b)[0])


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_every_bulk_add_leaves_pending_items_out(self):
        js = self.JS
        add_all = js[js.index('function wdAddAll('):js.index('function sbTrim(')]
        self.assertIn('const pend = sbPend(file, who)', add_all)
        self.assertIn('if (pend.has(e.id)) { held++; heldIds.push(e.id); continue; }', add_all)   # 1.61.0: named in the toast
        self.assertIn('sbTrim(file, who, added)', add_all)
        clothing = js[js.index('function wdAddClothing('):js.index('function wdRender(')]
        self.assertIn('if (pend.has(e.id)) { held++; titles.push(...sbFrom(file, who, [e.id])); continue; }', clothing)
        guns_all = js[js.index("if (a === 'guns-all' || a === 'guns-none') {"):][:1200]
        self.assertIn('list.filter(g => !pend.has(g.id))', guns_all)
        complete = js[js.index("if (a === 'guns-complete' || a === 'guns-complete-clear') {"):][:1600]
        self.assertIn('.filter(ok)', complete)

    def test_warning_and_fix_are_on_the_page(self):
        js = self.JS
        self.assertIn('${sbNote(s.file)}', js)
        self.assertIn('${gearUp}', js)
        self.assertIn("cp3Fold('compStoryBlock'", js)
        self.assertIn('data-act="sb-pick"', js)
        self.assertIn("if (a === 'sb-pick')", js)
        self.assertIn("'completion.storyBlock': 'Stuck story missions'", js)

    def test_strings_in_all_13_languages(self):
        en = ['Stuck story missions', 'Remove them', 'Story missions not finished yet in this save:',
              'Adding everything can block story missions. It is best done after finishing the story.',
              '{0} item was left out: a story mission this save hasn’t finished yet still gives or sells it.',
              '{0} items were left out: story missions this save hasn’t finished yet still give or sell them.',
              'Pick them one by one if you want them now.', 'Pick it on its own if you want it now.',
              '{0} more were left out to keep {1} inventory slots free for what the story gives later.',
              'Takes out {0} of the guns this mission sells, each with its kits and parts, so the shop has one to sell again.',
              'Takes out {0} of the clothes the story gives or sells for this mission, so the game can hand them out again.',
              'Chapter {0}, not finished in this save.', 'No story mission this save hasn’t finished has its items owned already.']
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                with self.subTest(lang=f.stem, s=s[:40]):
                    self.assertTrue(d.get(s) and d[s] != s and '\u2014' not in d[s])
                    self.assertEqual(sorted(__import__('re').findall(r'\{\d+\}', s)), sorted(__import__('re').findall(r'\{\d+\}', d[s])))
        for s in en:                                                         # each one is the page's own text
            self.assertIn(s.split('{0}')[-1].split('{1}')[-1][:30], self.JS)

    def test_no_em_dash_in_the_new_code(self):
        self.assertNotIn('\u2014', (ROOT / 'engine' / 'storyblock.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
