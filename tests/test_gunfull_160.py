"""A gun that holds as many versions as the game keeps, 1.60.0 (GitHub #364, squishynugget on Xbox, 1.59.5).

DWNPLY's K17, added from Guns, Character and edition weapons, never showed, while the Furry DW9 added in the same edit
did. Most saves hold 3 kits on the Klose K17 already (its standard kit, Caminos Signature K17, PTT Youngin$ K17), and
items.py's WHAT ONE GUN HOLDS (1.57.0) left a 4th kit out with only a log line; the Guns tab still offered it as tested
on a PS5, and the page didn't say it was left out. Game-written saves of other players hold more than 3 kits on some
guns (items.py MORE VERSIONS ON SOME GUNS: up to 8, 5 on the K17), so:
- the bound is per gun (items.kit_max, GAME_KITS), 3 on every other gun, and gungear's 'many_kits' follows it;
- variant_offers marks a gun at its bound ('full', 'kits', 'kitMax') and lists the versions that can be replaced for
  the new one ('replace', 'gunKey': gungear's Remove), and a gunGear Remove with the add in one edit swaps them;
- a kit left out still logs 'gun_full', now naming each gun and its count ('kitsFull'), app.summarize keeps that for
  the page, and the Save edits card shows it (gunFullNote).
Synthetic saves always; saves on the development machine (read only) where they are there."""
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import guns
import gungear
import items
import money as M
import savedit
from test_guns_copy_recipes import make_save
from test_variant_unlock_states import with_lists, POLYMER, POLYMER_KIT
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
K17 = '%08x' % POLYMER                                    # the Klose K17
CAMINOS, PTT, SAN4SAN, NITE, EJ, DWNPLY = '818f19bc', '97e22c2f', 'c8db537a', '64c5a615', '4e1ccd51', '520e3438'
KALINGA = 0x29eb8ae0                                      # the Fairview Kalinga .50 of zymdog's crash: still 3
DUKE556 = 0x298d4e30
GTA = '/home/helm/projects/gta-6-save/'
ISSUE_ZIP = GTA + 'saves/PPSA29660 Decrypted.zip'         # the K17 with 3 kits for both characters, as in #364
SARC0005 = GTA + 'saves/SARC0005'                         # a player's game-written save: 5 kits on the K17
SWAP = GTA + 'research/swapsaves-159/1580993976826335454-1580994040474636501/SARC0000'   # 4 story kits on the Duke 556


def kit_add(who, *kits):
    return {'add': [{'owner': who, 'item': k, 'gun': K17} for k in kits]}


def k17_save(*variants):
    """A synthetic save where Lucia has the K17 with its standard kit and the given variants."""
    b = with_lists(make_save())
    b, _ = items.apply(b, {'add': [{'owner': 'lucia', 'item': K17}]})
    if variants:
        b, _ = items.apply(b, kit_add('lucia', *variants))
    return b


def kits_of(b, who='lucia', gun=K17):
    g = gungear.read(b)[who]['guns'][gun]
    return [k['item'] for k in g['kits']], g['odd']


def offer(b, item, who='lucia'):
    _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
    vs, _ = items.variant_offers(invs[guns.NTH[who]], who)
    return next(v for v in vs if v['id'] == item)


class TheBoundIsPerGun(unittest.TestCase):
    def test_kit_max(self):
        self.assertEqual(items.kit_max(POLYMER), 5)
        self.assertEqual(items.kit_max(DUKE556), 8)
        self.assertEqual(items.kit_max(KALINGA), items.GAME_MAX_KITS)
        self.assertEqual(items.GAME_MAX_KITS, 3)
        self.assertTrue(all(n > items.GAME_MAX_KITS for n in items.GAME_KITS.values()))
        self.assertTrue(all(w in items.GUNS for w in items.GAME_KITS))     # each one a gun the catalogue knows

    def test_read_tells_the_page(self):
        r = items.read(with_lists(make_save()))
        self.assertEqual(r['kitMax'], 3)
        self.assertEqual(r['gunKitMax'][K17], 5)
        self.assertNotIn('%08x' % KALINGA, r['gunKitMax'])


class Issue364(unittest.TestCase):
    def test_dwnplys_k17_goes_on_a_k17_with_three_kits(self):
        b = k17_save(CAMINOS, PTT)
        self.assertEqual(len(kits_of(b)[0]), 3)
        v = offer(b, DWNPLY)
        self.assertEqual((v['kits'], v['kitMax'], v['full'], v['replace']), (3, 5, False, []))
        out, log = items.apply(b, kit_add('lucia', DWNPLY))
        kits, odd = kits_of(out)
        self.assertIn(DWNPLY, kits)
        self.assertEqual(len(kits), 4)
        self.assertEqual(odd, [])                                          # as game-written saves hold a K17
        self.assertFalse(any(x.get('step') == 'gun_full' for x in log))

    def test_up_to_five_then_left_out_and_said(self):
        b = k17_save(CAMINOS, PTT, SAN4SAN, NITE)
        self.assertEqual(len(kits_of(b)[0]), 5)
        self.assertEqual(kits_of(b)[1], [])
        out, log = items.apply(b, kit_add('lucia', DWNPLY))
        self.assertEqual(out, b)                                           # nothing written
        full = [x for x in log if x.get('step') == 'gun_full']
        self.assertEqual(len(full), 1)
        self.assertEqual(full[0]['kitsFull'], [{'gun': K17, 'name': 'Klose K17', 'kits': 5, 'max': 5,
                                                'items': [DWNPLY], 'labels': ["DWNPLY's K17"]}])
        self.assertEqual(full[0]['partsLeft'], 0)
        self.assertEqual(full[0]['character'], 'lucia')

    def test_the_page_keeps_what_it_needs(self):
        import app
        b = k17_save(CAMINOS, PTT, SAN4SAN, NITE)
        _, log = items.apply(b, kit_add('lucia', DWNPLY))
        line = next(x for x in app.summarize(log) if x.get('step') == 'gun_full')
        self.assertEqual(line['kitsFull'][0]['name'], 'Klose K17')
        self.assertEqual((line['character'], line['leftOut'], line['partsLeft']), ('lucia', 1, 0))


class AFullGunOffersASwap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = k17_save(CAMINOS, PTT, SAN4SAN, NITE)

    def test_the_offer_says_full_and_what_can_go(self):
        v = offer(self.b, DWNPLY)
        self.assertTrue(v['full'])
        self.assertEqual((v['kits'], v['kitMax'], v['gunKey']), (5, 5, K17))
        ids = [r['id'] for r in v['replace']]
        self.assertNotIn('%08x' % POLYMER_KIT, ids)                        # never the standard kit (gungear NEVER REMOVED)
        self.assertEqual(sorted(ids), sorted([CAMINOS, PTT, SAN4SAN, NITE]))
        self.assertTrue(all(r['label'] for r in v['replace']))

    def test_a_found_kit_is_not_offered(self):
        # a kit the character's AwardIds say the game gave stays (gungear 'award'); the offer follows gungear
        st_kits = {k['item'] for k in gungear.read(self.b)['lucia']['guns'][K17]['kits'] if k['remove'] is None}
        self.assertEqual({r['id'] for r in offer(self.b, DWNPLY)['replace']}, st_kits)

    def test_remove_and_add_in_one_edit(self):
        edit = {'gunGear': {'remove': [{'owner': 'lucia', 'gun': K17, 'item': CAMINOS}]}, 'items': kit_add('lucia', DWNPLY)}
        out, log = savedit.apply(self.b, edit)
        kits, odd = kits_of(out)
        self.assertIn(DWNPLY, kits)
        self.assertNotIn(CAMINOS, kits)
        self.assertEqual(len(kits), 5)
        self.assertEqual(odd, [])
        self.assertFalse(any(x.get('step') == 'gun_full' for x in log))
        self.assertTrue(any(x.get('step') == 'gun_items' for x in log))   # the Remove said too

    def test_the_kalinga_stays_at_three(self):
        b = with_lists(make_save())
        kal = '%08x' % KALINGA
        b, _ = items.apply(b, {'add': [{'owner': 'jason', 'item': kal}]})
        variants = [e['id'] for e in items.itemcatalog.ITEMS if e['k'] == 'weapon_kit' and not e.get('b') and kal in e.get('g', [])
                    and 'J' in e['c']]
        out, log = items.apply(b, {'add': [{'owner': 'jason', 'item': x, 'gun': kal} for x in variants]})
        self.assertEqual(len(kits_of(out, 'jason', kal)[0]), 3)
        self.assertTrue(any(x.get('step') == 'gun_full' for x in log))


class GungearFollowsTheBound(unittest.TestCase):
    def test_many_kits_past_the_guns_own_bound(self):
        b = k17_save(CAMINOS, PTT, SAN4SAN, NITE)
        self.assertNotIn('many_kits', kits_of(b)[1])
        from unittest import mock
        with mock.patch.dict(items.GAME_KITS, {POLYMER: 4}):
            self.assertIn('many_kits', kits_of(b)[1])


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class ThePage(unittest.TestCase):
    def test_save_edits_card_says_what_was_left_out(self):
        start, end = JS.index('  function gunFullNote(changes) {'), JS.index('\n  }\n', JS.index('  function gunFullNote(changes) {')) + 4
        changes = [{'kind': 'stat', 'label': 'x', 'step': 'gun_full', 'character': 'lucia', 'leftOut': 3, 'partsLeft': 2,
                    'kitsFull': [{'gun': K17, 'name': 'Klose K17', 'kits': 5, 'max': 5, 'items': [DWNPLY], 'labels': ["DWNPLY's K17"]}]},
                   {'kind': 'stat', 'label': 'Weapons added'}]
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
            json.dump(changes, f)
        try:
            script = """const C = require(%s);
              const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'), T = s => s, sign = k => '<svg/>';
              const whoName = w => w === 'jason' ? 'Jason' : 'Lucia';
              %s
              console.log(JSON.stringify([gunFullNote(C), gunFullNote([C[1]])]));""" % (json.dumps(f.name), JS[start:end])
            out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr[-2000:])
            html, none = json.loads(out.stdout)
        finally:
            os.unlink(f.name)
        self.assertEqual(none, '')
        self.assertIn('callout warn gun-full', html)
        self.assertIn("DWNPLY's K17 (Klose K17, Lucia: 5 versions)", html)
        self.assertIn('Not added, the gun already has as many versions as the game keeps on it:', html)
        self.assertIn('2 gun parts weren’t added', html)
        self.assertIn('data-no-i18n', html)                                # the names stay as the game writes them

    def test_the_card_and_whats_being_sent_use_it(self):
        self.assertIn('+ gunFullNote(changes)', JS)            # clSkipNote: the patch card and What's being sent (1.62.0: ahAfterNote sits before it)

    def test_a_full_gun_waits_for_a_version_to_replace(self):
        body = JS[JS.index('  const variantItem = (file, who, v) => {'):JS.index('  function variantsSection(s, G) {')]
        self.assertIn("blocked = v.full && !swap", body)
        self.assertIn("(ready && !blocked) || on ? '' : 'disabled'", body)
        self.assertIn("v.ps5Tested && !v.full ? T('tested on a PS5')", body)   # not claimed for a full gun
        self.assertIn('data-gvar-swap=', body)
        self.assertIn('gunGear', JS[JS.index('  function gvSwapSet('):JS.index('  const variantItem = ')])

    def test_every_new_text_in_every_language(self):
        keys = ['gun full', 'This gun already has {0} versions in this save, the most the game keeps.',
                'To add this one, pick a version to replace.', 'None of them can be taken out here, so this one can’t be added.',
                'Replace a version', 'Don’t replace any', 'Replace:', '{0} versions',
                'Not added, the gun already has as many versions as the game keeps on it:',
                '1 gun part wasn’t added: its gun already holds as many parts as the game keeps.',
                '{0} gun parts weren’t added: their gun already holds as many parts as the game keeps.',
                'To add a version anyway, pick one to replace under Guns, Character and edition weapons, or remove one under Wardrobe and gear, Weapon parts, What this gun has in this save.',
                'A gun keeps as many versions as the game itself keeps on it: {0} on most guns, up to {1} on the few where game saves show more. On a gun that already has that many, pick a version to replace, or the new one isn’t added. More than {2} on one gun isn’t tested on a PS5 yet.']
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for p in files:
            d = json.loads(p.read_text('utf-8'))
            for k in keys:
                self.assertIn(k, d, (p.stem, k[:40]))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', d[k])), (p.stem, k[:40]))
                self.assertNotIn(chr(0x2014), d[k])


class OnSavesHere(unittest.TestCase):
    """Saves on the development machine, read only; skipped elsewhere."""

    @unittest.skipUnless(os.path.isfile(ISSUE_ZIP), 'the #364-shaped save')
    def test_the_issue_save_gets_dwnplys_k17_for_both(self):
        b = zipfile.ZipFile(ISSUE_ZIP).read('sdimg_SAVEDATASARC0000/SARC0000')
        for who in ('lucia', 'jason'):
            self.assertEqual(len(kits_of(b, who)[0]), 3)
            self.assertFalse(offer(b, DWNPLY, who)['full'])
        out, log = items.apply(b, {'add': [{'owner': w, 'item': DWNPLY, 'gun': K17} for w in ('lucia', 'jason')]})
        self.assertFalse(any(x.get('step') == 'gun_full' for x in log))
        for who in ('lucia', 'jason'):
            self.assertIn(DWNPLY, kits_of(out, who)[0])

    @unittest.skipUnless(os.path.isfile(SARC0005), "a player's game-written save")
    def test_five_kits_on_the_k17_as_the_game_wrote_them(self):
        b = pathlib.Path(SARC0005).read_bytes()
        kits, odd = kits_of(b)
        self.assertEqual(len(kits), 5)
        self.assertNotIn('many_kits', odd)
        v = offer(b, DWNPLY)
        self.assertTrue(v['full'])
        self.assertNotIn(PTT, [r['id'] for r in v['replace']])             # a story kit the game recorded as found

    @unittest.skipUnless(os.path.isfile(SWAP), "a player's game-written save from the swap threads")
    def test_four_story_kits_on_the_duke_556(self):
        kits, odd = kits_of(pathlib.Path(SWAP).read_bytes(), 'lucia', '%08x' % DUKE556)
        self.assertEqual(len(kits), 4)
        self.assertNotIn('many_kits', odd)


if __name__ == '__main__':
    unittest.main()
