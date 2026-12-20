"""The garments the story gives, tagged 'story' (1.49.0, tools/gen_storyitems.py), so Add everything and Unlock all
clothing for both leave them out by default: after every garment was added in Chapter 4, the first Chapter 5 mission,
Bird in the Hand, got stuck at its wardrobe step (Discord, adrian_tortuganinja). Checked here: the catalogue holds
exactly the tool's groups, each with its note; Bird in the Hand's own garments are among them; the engine's
clothing_ids / clothing_choice leave them out with story=False and an edit with that choice gives none of them; the page
leaves 'story' items out of both bulk buttons. Synthetic save only (test_outfits), nothing from a real save."""
import importlib.util
import pathlib
import re
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import itemcatalog
import items
import outfitdata as D
import savedit
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('gen_storyitems', ROOT / 'tools' / 'gen_storyitems.py')
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)

BIRD = {'lucia': {'5071bd4a', '572496a3', '86094201'},      # tactical trousers, combat boots, crewneck T-shirt
        'jason': {'9e2ff786', 'a66d06e4'}}                   # tactical trousers, hiking boots
CODE = {'lucia': 'L', 'jason': 'J'}


class Catalogue(unittest.TestCase):
    def test_matches_the_tool(self):
        text = (ROOT / 'engine' / 'itemcatalog.py').read_text(encoding='utf-8')
        new, n = G.build(text)
        self.assertEqual(new, text)                          # tools/gen_storyitems.py --check
        self.assertEqual(n, 191)                             # 133 + Credit Check's four masks (1.49.0) + 8 around Thrillbillies and the Cellerica cap (1.50.0) + Fresh Evidence's gloves (1.51.0) + the Mud Club stall's 44 (1.52.0)
        self.assertEqual(G.build(new)[0], new)               # idempotent

    def test_tagged_garments(self):
        want = G.wanted()
        story = {e['id']: e for e in itemcatalog.ITEMS if 'story' in e['tg'] and e['l'] == 4}
        self.assertEqual(set(story), set(want))
        for i, e in story.items():
            g, note, who = want[i]
            self.assertEqual(e['sn'], note)
            self.assertIn(CODE[who], e['c'])
            self.assertEqual(e['k'], 'clothing')
            self.assertEqual(e['tg'][-1], 'story')
            self.assertIn(e['tg'][0], ('game', 'edited', 'gamedata'))   # gamedata: Jason Blue Surgeon Gloves (1.51.0)
        # 'sn' only on these, and the weapon kits keep their own 'story' tags (no note)
        self.assertEqual({e['id'] for e in itemcatalog.ITEMS if 'sn' in e}, set(want))
        self.assertEqual(sum(1 for e in itemcatalog.ITEMS if 'story' in e['tg'] and e['k'] == 'weapon_kit'), 47)

    def test_bird_in_the_hand(self):
        for who, ids in BIRD.items():
            for i in ids:
                e = items.ITEMS[int(i, 16)]
                self.assertIn('story', e['tg'])
                self.assertIn('Bird in the Hand', e['sn'])
            # the bundled Bird in the Hand outfit (the mission's label, coa_helis) holds exactly these catalogue garments
            o = next(o for o in D.OUTFITS if o['who'] == who and o['label'] == '5f04e6e1')
            owned = {k for k, _ in o['kits'] if int(k, 16) in items.ITEMS and items.ITEMS[int(k, 16)]['l'] == 4
                     and int(k, 16) not in items.OWNER_ONLY}         # 1.57.0: the vest, offered on its own, never by an outfit
            self.assertEqual(owned, ids)

    def test_notes_name_a_mission_or_window(self):
        for g, d in G.STORY.items():
            self.assertRegex(d['note'], r'Bird in the Hand|Chapter \d|Fresh Evidence')   # Fresh Evidence: its chapter isn't known yet
            self.assertNotIn('—', d['note'])             # no em dashes


class MudClubStall(unittest.TestCase):
    """1.52.0, issue #129: the Mud Club merch stall's stock (Thrillbillies' "Buy a new outfit at the merch stall"), from
    the game's shop catalogue, is story-tagged, so Unlock all clothing for both leaves it out by default."""
    NAMED = {'6413ce09': 'L', '5871bdc2': 'J', '87421b52': 'J',          # Mud Club Cap
             '62ae0a73': 'J', '916767e5': 'J',                           # Thrillbilly Mud Club T-Shirt
             'a76cb8ab': 'L', '65540ede': 'L', 'e055d3ce': 'J'}          # Mud Club Girls Tank, Mud Club Bikini Top, Mudflaps Tank

    def test_the_stall_group(self):
        d = G.STORY['mudstall']
        self.assertEqual((len(d['lucia'].split()), len(d['jason'].split())), (23, 21))
        self.assertIn('merch stall', d['note'])
        self.assertIn('Thrillbillies', d['note'])
        for h, who in self.NAMED.items():
            e = items.ITEMS[int(h, 16)]
            self.assertIn('story', e['tg'])
            self.assertIn('merch stall', e['sn'])
            self.assertIn(who, e['c'])

    def test_left_out_of_unlock_all_clothing_by_default(self):
        stall = {int(h, 16) for who in ('lucia', 'jason') for h in G.STORY['mudstall'][who].split()}
        for who in ('lucia', 'jason'):
            self.assertFalse(stall & set(int(i, 16) if isinstance(i, str) else i for i in items.clothing_ids(who, story=False)))
            self.assertTrue(stall & set(int(i, 16) if isinstance(i, str) else i for i in items.clothing_ids(who, story=True)))


class CreditCheckMasks(unittest.TestCase):
    """1.49.0: the four masks of Credit Check's planning room (two pairs, the game gives the one picked) are story items."""
    MASKS = {'ac5c6ab0': ('J', 'garment_s01_masksnovelty_mr1_053_001'),   # Old People: old man
             '7da2183b': ('L', 'garment_s01_masksnovelty_fr1_055_001'),   # Old People: old woman
             '96ca337c': ('J', 'garment_s01_masksnovelty_mr1_027_001'),   # Caricature
             '295fd6ea': ('L', 'garment_s01_masksnovelty_fr1_027_001')}   # Caricature

    def test_tagged_story_with_the_mission(self):
        for h, (who, name) in self.MASKS.items():
            e = items.ITEMS[int(h, 16)]
            self.assertEqual('%08x' % items.fl.joaat(e['n']), h)
            self.assertEqual((e['n'], e['c'], e['s'], e['cat'], e['tg']), (name, who, '31ef8d0c', 'hats', ['game', 'story']))
            self.assertIn('Credit Check', e['sn'])
            self.assertEqual(G.wanted()[h][0], 'masks')
        for who in ('lucia', 'jason'):
            mine = {h for h, (w, _) in self.MASKS.items() if w == CODE[who]}
            self.assertFalse(mine & set(items.clothing_ids(who, story=False)))   # Add everything leaves them out
            self.assertTrue(mine <= set(items.clothing_ids(who)))


class LuxuryWatches(unittest.TestCase):
    """1.50.0, issue #116: the luxury watches (garment_s01_watch*) are tagged 'watch', and the bulk adds leave them out by
    default, as they do story items."""

    def test_every_watch_is_tagged(self):
        watches = {e['id'] for e in itemcatalog.ITEMS if e['l'] == 4 and e.get('n', '').startswith('garment_s01_watch')}
        self.assertEqual(len(watches), 26)
        self.assertEqual({e['id'] for e in itemcatalog.ITEMS if 'watch' in e['tg']}, watches)
        self.assertIn('watch', itemcatalog.TAGS)

    def test_left_out_unless_included(self):
        for who in ('lucia', 'jason'):
            all_ids, no_watch = items.clothing_ids(who), items.clothing_ids(who, watches=False)
            watch = {i for i in all_ids if 'watch' in items.ITEMS[int(i, 16)]['tg']}
            self.assertEqual(len(watch), {'lucia': 14, 'jason': 12}[who])
            self.assertEqual(set(no_watch), set(all_ids) - watch)
            both = set(items.clothing_ids(who, story=False, watches=False))
            self.assertFalse(both & watch)
            self.assertFalse(any('story' in items.ITEMS[int(i, 16)]['tg'] for i in both))
        ids = {a['item'] for a in items.clothing_choice(watches=False)['add']}
        self.assertFalse(any('watch' in items.ITEMS[int(i, 16)]['tg'] for i in ids))


class MudClub(unittest.TestCase):
    """1.50.0: the garments given around Thrillbillies, Billy's Mud Club race (Chapter 2), are story items: a player who
    added all clothing without story items found the mission wouldn't start. Lucia's casual cap 8d2fbcf5, first found
    with them, is Climbing the Cellerichain's (the game's intro scene of that mission puts it on her): its own group."""
    IDS = {'lucia': {'57091078', '6970846a'},
           'jason': {'2ee206ee', '3a8aaeef', '9c4880c9', 'ac0c448a', 'aec558f3', 'f927f34a'}}

    def test_left_out_without_story_items(self):
        for who, ids in self.IDS.items():
            for i in ids:
                e = items.ITEMS[int(i, 16)]
                self.assertEqual((e['l'], e['c'], e['tg']), (4, CODE[who], ['game', 'story']))
                self.assertIn('Mud Club', e['sn'])
                self.assertEqual(G.wanted()[i][0], 'mudclub')
            self.assertFalse(ids & set(items.clothing_ids(who, story=False)))
            self.assertTrue(ids <= set(items.clothing_ids(who)))

    def test_cellerica_cap(self):
        e = items.ITEMS[0x8d2fbcf5]
        self.assertEqual((e['n'], e['l'], e['c'], e['tg']), ('garment_s01_hatcapcasual_fr1_009_003', 4, 'L', ['game', 'story']))
        self.assertIn('Climbing the Cellerichain', e['sn'])
        self.assertEqual(G.wanted()['8d2fbcf5'][:3:2], ('cellerica', 'lucia'))
        self.assertNotIn('8d2fbcf5', items.clothing_ids('lucia', story=False))
        self.assertEqual(G.STORY['cellerica']['jason'].split(), [])


class Engine(unittest.TestCase):
    def test_clothing_ids(self):
        for who in ('lucia', 'jason'):
            all_ids, no_story = items.clothing_ids(who), items.clothing_ids(who, story=False)
            story = {i for i in all_ids if 'story' in items.ITEMS[int(i, 16)]['tg']}
            self.assertEqual(set(no_story), set(all_ids) - story)
            self.assertTrue(BIRD[who] <= story)
            self.assertEqual(len(story), sum(1 for _, _, w in G.wanted().values() if w == who))
        self.assertEqual(items.clothing_choice(), items.clothing_choice(story=True))   # the default is unchanged

    def test_unlock_without_story(self):
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        out, log = savedit.apply(b, {'items': items.clothing_choice(story=False)})
        for who, code in (('lucia', 'L'), ('jason', 'J')):
            have = items._State(items.guns._inventories(items.fl.Save(out).text(items.SEC))[1][items.NTH[who]], who).have
            story = {int(i, 16) for i, (_, _, w) in G.wanted().items() if w == who}
            self.assertFalse(have & story)                   # no story garment was given
            self.assertTrue({int(i, 16) for i in items.clothing_ids(who, story=False)} <= have)
        st = items.clothing_status(out)
        self.assertEqual(st['lucia']['missing'], sum(1 for _, _, w in G.wanted().values() if w == 'lucia'))


class Page(unittest.TestCase):
    def test_bulk_buttons_leave_story_out(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("const wdBulkOK = e => (S.wd.story || !e.tg.includes('story')) && (S.wd.watch || !e.tg.includes('watch')) && !e.tg.includes('anycamo')\n"
                      "    && !(e.k === 'piercing' && e.l === 1) && e.s !== WD_VEST_SLOT;", js)   # 1.55.0: and the camos for any gun; 1.57.0: and the shop's piercings; 1.64.0: and a bought body armour vest
        add_all = re.search(r'function wdAddAll\(.*?\n  \}\n', js, re.S).group(0)
        clothing = re.search(r'function wdAddClothing\(.*?\n  \}\n', js, re.S).group(0)
        self.assertIn('wdBulkOK(e)', add_all)                # Add everything
        self.assertIn('!wdBulkOK(e)', clothing)              # Unlock all clothing for both
        self.assertIn('story: false', js)                    # "Include story items" starts off
        self.assertIn('watch: false', js)                    # and "Include luxury watches"
        self.assertIn("t === 'story' && e.sn", js)           # the note shows on the Story tag


class FreshEvidenceGloves(unittest.TestCase):
    """1.51.0 (.pedro22 on Discord): Jason Blue Surgeon Gloves 0x8C8642BF from Fresh Evidence. In the game's data the blue
    disposable gloves (glovesdisposable_mr1_000) of two of Jason's outfits, in no save on the development machine: added
    by tools/gen_gamewardrobe.py (gamedata, the catalogue's gloves slot) and tagged story by tools/gen_storyitems.py."""
    def test_in_the_catalogue(self):
        e = items.ITEMS[0x8c8642bf]
        self.assertEqual((e['k'], e['l'], e['c'], e['s'], e['cat'], e['tg']), ('clothing', 4, 'J', 'f5da1b9e', 'bags', ['gamedata', 'story']))
        self.assertIn('Fresh Evidence', e['sn'])
        self.assertIn('Not tested on a PS5', e['sn'])
        self.assertEqual(G.wanted()['8c8642bf'][0], 'freshevidence')

    def test_named_and_found(self):
        import garmentnames
        import equip
        self.assertEqual(garmentnames.label(0x8c8642bf), 'Jason Blue Surgeon Gloves')
        self.assertIn('8c8642bf', items.clothing_ids('jason'))
        self.assertNotIn('8c8642bf', items.clothing_ids('lucia'))
        self.assertEqual(equip.SLOT_NAME[0xf5da1b9e], 'slotid_wardrobe_gloves')


if __name__ == '__main__':
    unittest.main()
