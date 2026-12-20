"""Tattoo rows and the Remove button (ririlicious.png, Discord #issues, 7 Dec 2026, Save Garage 1.54.0 on a PS5: "i tried
the remove button in the editor but nothing happens"). Her "Why the salon may be stuck" listed 18 of Lucia's tattoos
as "unlisted: <id> at tattoos, not in the catalogue (the Remove button takes it out)", and pressing Remove left every
one. The button never takes out a tattoo the catalogue doesn't list (a character owns many tattoos in a game-written
save: story, reward and parlour ones), so the line was wrong: such a row is now 'tattoo_left', said as the button
leaving it, and a save that only holds the game's own tattoos no longer reads as unusual."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import os
import re
import unittest
from unittest import mock

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import itemcatalog
import items
import money as M
import savedit
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANY = '/home/helm/projects/gta-6-save/saves/SARC0000 (2)'      # Lucia 17 tattoos, Jason 16, game-written
# one of the tattoos in her report: Lucia's "Fast Life" (Outline), a parlour tattoo the catalogue doesn't list
FAST_LIFE = '7535b8e4'
assert int(FAST_LIFE, 16) not in items.ITEMS


def _swap_item(b, old_hex, new_hex):
    s = fl.Save(b)
    t = s.text(M.SEC_INV)
    old, new = str(int(old_hex, 16)).encode(), str(int(new_hex, 16)).encode()
    assert t.count(old) == 1, old_hex
    s.set_text(M.SEC_INV, t.replace(old, new))
    return s.build()


def _tattoo_rows(b, who='lucia'):
    return items.salon_report(b)['characters'][who]['slots'].get('%08x' % items.TATTOO_SLOT, [])


class ReportSaysTheButtonLeavesIt(unittest.TestCase):
    """A synthetic save with one of Lucia's parlour tattoos the catalogue doesn't list, owned as the game owns one."""

    def setUp(self):
        cat = next(e['id'] for e in itemcatalog.ITEMS if e['k'] == 'tattoo' and 'L' in e['c'])
        b = savedit.apply(T.save(lucia_owned=T.OWN), {'items': {'add': [{'owner': 'lucia', 'item': cat}]}})[0]
        self.b = _swap_item(b, cat, FAST_LIFE)

    def test_flag_is_tattoo_left_not_unlisted(self):
        flags = items.salon_report(self.b)['characters']['lucia']['flags']
        self.assertIn({'flag': 'tattoo_left', 'slot': '1e13e02c', 'item': FAST_LIFE}, flags)
        self.assertFalse([f for f in flags if f['flag'] == 'unlisted' and f['item'] == FAST_LIFE])

    def test_the_button_really_leaves_it(self):
        rows = _tattoo_rows(self.b)
        self.assertEqual([(r['item'], r['listed'], r['removable']) for r in rows], [(FAST_LIFE, False, False)])
        st = items.removable_status(self.b)['lucia']
        self.assertNotIn(FAST_LIFE, st['items'])
        out, _ = items.remove(self.b, {'remove': items.remove_choice(self.b, 'lucia')['remove']})
        self.assertEqual([r['item'] for r in _tattoo_rows(out)], [FAST_LIFE])


@unittest.skipUnless(os.path.exists(MANY), 'needs the game-written save SARC0000 (2)')
class GameWrittenTattoos(unittest.TestCase):
    """Lucia's 17 tattoos in a game-written save: none in the catalogue, none 'unlisted', each left by the button."""

    def test_no_line_says_the_button_takes_a_tattoo_out(self):
        b = open(MANY, 'rb').read()
        rep = items.salon_report(b)['characters']['lucia']
        rows = _tattoo_rows(b)
        self.assertEqual(len(rows), 17)
        self.assertFalse([f for f in rep['flags'] if f['flag'] == 'unlisted' and f['slot'] == '1e13e02c'])
        self.assertEqual(sorted(f['item'] for f in rep['flags'] if f['flag'] == 'tattoo_left'),
                         sorted(r['item'] for r in rows))


class PageLine(unittest.TestCase):
    """The page's Show details text: a tattoo_left line never says the button takes it out, and the flag doesn't make
    a save of the game's own tattoos look unusual."""

    def setUp(self):
        self.js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_tattoo_left_line(self):
        m = re.search(r"tattoo_left: f => `([^`]*)`", self.js)
        self.assertIsNotNone(m)
        self.assertIn('the Remove button leaves it', m.group(1))
        self.assertNotIn('takes it out', m.group(1))

    def test_not_counted_as_odd(self):
        self.assertTrue("f.flag !== 'worn_not_owned' && f.flag !== 'tattoo_left'" in self.js, "f.flag !== 'worn_not_owned' && f.flag !== 'tattoo_left'")


# ---------------------------------------------------------------- 1.55.0: the Remove button takes a tattoo's kits too
ROWS_ONLY = '/home/helm/projects/gta-6-save/saves/SARC0000 (3)'    # Jason holds six of Lucia's catalogue tattoos, no kit
CAT_LUCIA = '4ea24b17'                  # a catalogue tattoo of Lucia's pool, seen owned and worn in game-written saves
import tattoos as TT  # noqa: E402
assert (items.ITEMS[int(CAT_LUCIA, 16)]['k'], TT.OFFER[int(CAT_LUCIA, 16)]['who']) == ('tattoo', 'lucia')


def _kits_of(b, who, h):
    """The look records of `who` that hold a kit for tattoo h."""
    pl = fl.payload(fl.Save(b).text(TT.LOOKS), TT.LOOKS)
    kh = lambda x: int(x['$data'] if isinstance(x, dict) else x, 16)
    e = next(x for x in pl[TT.K_OUTFITS] if kh(x['$key']) == TT.P.OUTFIT_KEY[who])
    return [kh(r['$key']) for r in e[TT.K_SAVED] if any(kh(k[TT.K_KIT]) == int(h, 16) for k in r.get(TT.K_KITS) or [])]


def _row_only_remove(b, who, h):
    """What 1.54.0's button did: the rows out, the kits left (items.remove with the tattoo path unavailable)."""
    with mock.patch.object(TT, 'apply', side_effect=fl.FeatureError('tattoo_layout')):
        return items.remove(b, {'remove': [{'owner': who, 'item': h}]})[0]


@unittest.skipUnless(os.path.exists(MANY), 'needs the game-written save SARC0000 (2)')
class RemoveTakesTheKits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = open(MANY, 'rb').read()
        cls.added = TT.apply(cls.b, {'add': [{'owner': 'lucia', 'item': CAT_LUCIA}]})[0]     # owned and worn

    def test_the_button_takes_the_row_and_every_kit(self):
        self.assertTrue(_kits_of(self.added, 'lucia', CAT_LUCIA))
        self.assertIn(CAT_LUCIA, items.removable_status(self.added)['lucia']['items'])
        out, log = savedit.apply(self.added, {'removeItems': items.remove_choice(self.added, 'lucia')})
        self.assertEqual(_kits_of(out, 'lucia', CAT_LUCIA), [])
        self.assertNotIn(CAT_LUCIA, TT.read(out)['characters']['lucia']['have'])
        self.assertTrue(any(l.get('step') == 'tattoos' and l['item'] == CAT_LUCIA for l in log))
        # her 17 parlour tattoos stay, rows and kits: the button never takes the game's own tattoos
        self.assertEqual({h: v for h, v in TT.read(out)['characters']['lucia']['have'].items()},
                         {h: v for h, v in TT.read(self.b)['characters']['lucia']['have'].items()})

    def test_before_the_fix_the_kit_stayed_and_kept_it_on(self):
        left = _row_only_remove(self.added, 'lucia', CAT_LUCIA)
        self.assertEqual(TT.read(left)['characters']['lucia']['have'][CAT_LUCIA], {'owned': False, 'worn': True, 'flag': False})
        self.assertTrue(_kits_of(left, 'lucia', CAT_LUCIA))

    def test_a_kit_an_earlier_remove_left_is_offered_reported_and_taken_off(self):
        left = _row_only_remove(self.added, 'lucia', CAT_LUCIA)
        st = items.removable_status(left)['lucia']
        self.assertIn(CAT_LUCIA, st['items'])
        self.assertEqual(st['wornOnly'], 1)
        self.assertGreaterEqual(st['byKind'].get('tattoo', 0), 1)
        flags = items.salon_report(left)['characters']['lucia']['flags']
        self.assertIn({'flag': 'tattoo_worn', 'slot': '1e13e02c', 'item': CAT_LUCIA, 'listed': True}, flags)
        out, _ = items.remove(left, {'remove': [{'owner': 'lucia', 'item': CAT_LUCIA}]})
        self.assertEqual(_kits_of(out, 'lucia', CAT_LUCIA), [])
        self.assertEqual(items.removable_status(out)['lucia']['wornOnly'], 0)

    def test_the_tattoos_list_takes_off_her_own_parlour_tattoos(self):
        own = sorted(h for h, v in TT.read(self.b)['characters']['lucia']['have'].items() if v['owned'])
        self.assertEqual(len(own), 17)
        out, log = TT.apply(self.b, {'remove': [{'owner': 'lucia', 'item': h} for h in own]})
        c = TT.read(out)['characters']
        self.assertEqual(c['lucia']['have'], {})
        self.assertEqual([r['item'] for r in _tattoo_rows(out)], [])
        self.assertEqual(c['jason']['have'], TT.read(self.b)['characters']['jason']['have'])
        self.assertEqual(len(log), 17)

    def test_a_garment_id_is_never_taken_off_as_a_tattoo(self):
        g = next(e['id'] for e in itemcatalog.ITEMS if e['k'] == 'clothing' and 'L' in e['c'])
        with self.assertRaises(fl.FeatureError) as cm:
            TT.apply(self.b, {'remove': [{'owner': 'lucia', 'item': g}]})
        self.assertEqual(str(cm.exception), 'not_offered')
        with self.assertRaises(fl.FeatureError) as cm:
            TT.apply(self.b, {'remove': [{'owner': 'jason', 'item': '82b672d2'}]})
        self.assertEqual(str(cm.exception), 'not_offered')


@unittest.skipUnless(os.path.exists(ROWS_ONLY), 'needs SARC0000 (3)')
class OtherCharactersTattoos(unittest.TestCase):
    """Jason holds six of Lucia's catalogue tattoos (an old "Add everything"): the Tattoos list lists them to take off."""

    def test_listed_and_taken_off_never_added(self):
        b = open(ROWS_ONLY, 'rb').read()
        c = TT.read(b)['characters']['jason']
        self.assertEqual(len(c['other']), 6)
        self.assertEqual(set(c['otherHave']), set(c['other']))
        self.assertTrue(all(v['owned'] and not v['worn'] for v in c['otherHave'].values()))
        out, log = TT.apply(b, {'remove': [{'owner': 'jason', 'item': h} for h in c['other']]})
        self.assertEqual(TT.read(out)['characters']['jason']['other'], [])
        self.assertEqual(len(log), 6)
        with self.assertRaises(fl.FeatureError) as cm:
            TT.apply(b, {'add': [{'owner': 'jason', 'item': c['other'][0]}]})
        self.assertEqual(str(cm.exception), 'not_offered')


class PageWiring(unittest.TestCase):
    def setUp(self):
        self.js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_other_tattoos_are_listed_and_only_taken_off(self):
        self.assertTrue('+ ttOtherList(s, who)' in self.js, '+ ttOtherList(s, who)')
        self.assertTrue("el.checked ? (both || other ? null : 'add')" in self.js, "el.checked ? (both || other ? null : 'add')")
        self.assertTrue('c?.otherHave?.[item]' in self.js, 'c?.otherHave?.[item]')

    def test_tattoo_worn_line(self):
        self.assertTrue('tattoo_worn: f =>' in self.js, 'tattoo_worn: f =>')


if __name__ == '__main__':
    unittest.main()
