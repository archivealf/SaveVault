"""Removing every tattoo (tattooclear, Discord 12 Dec 2026).

sxk.de: 'When i hit the Button "Remove all Tattoos etc." it doesn't work in the Game. Both Characters still have
tattoos.' The button under Tools & hair ("Remove <who>'s hair, make-up and tattoos", items.remove) only ever takes out
catalogue tattoos; the parlour tattoos bought in the game (none in the catalogue) stay, rows and kits, and the page
didn't say so. removable_status now names them ('tattoosLeft'), and the page offers the Tattoos list's take-off for all
of them (tattoos.apply 'remove'), which leaves no row, no kit in any look record and no id in PlayerAppearance.

mzoe8466: after an NPC swap Lucia had the look's tattoo and nothing took it off. A look's own tattoos are in no tattoo
list; charlooks.read names them ('lookTattoos') and putting the own look back takes them out."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks
import featurelib as fl
import items
import player as P
import savedit
import tattoos

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANY = '/home/helm/projects/gta-6-save/saves/SARC0000 (2)'      # Lucia 17 tattoos, Jason 16, game-written
PLAIN = ('/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
         'sdimg_SAVEDATASARC0005/SARC0005')                         # game-written, no tattoos
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')


def _has(b):
    """{who: sorted ids of every tattoo the character has (owned or worn)} as tattoos.read sees them."""
    out = {}
    for who, c in tattoos.read(b)['characters'].items():
        hv = {**(c.get('have') or {}), **(c.get('otherHave') or {})}
        out[who] = sorted(h for h, v in hv.items() if v['owned'] or v['worn'])
    return out


def _take_all(b, ids):
    """What the page's "Take off all of <who>'s tattoos" stages: a Tattoos list take-off for each."""
    return {'remove': [{'owner': w, 'item': h} for w in sorted(ids) for h in ids[w]]}


@unittest.skipUnless(os.path.exists(MANY), 'needs the game-written save SARC0000 (2)')
class RemoveButtonLeavesGameTattoos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = pathlib.Path(MANY).read_bytes()
        cls.have = _has(cls.b)
        cls.st = items.removable_status(cls.b)

    def test_the_button_leaves_the_bought_tattoos_and_says_which(self):
        self.assertEqual(len(self.have['lucia']), 17)
        self.assertEqual(len(self.have['jason']), 16)
        for who in ('lucia', 'jason'):
            left = self.st[who]['tattoosLeft']
            self.assertFalse(set(left) & set(self.st[who]['items']), who)
            self.assertEqual(sorted(left + [h for h in self.st[who]['items'] if h in self.have[who]]), self.have[who], who)
        self.assertEqual(len(self.st['lucia']['tattoosLeft']), 17)     # none of hers is in the catalogue
        self.assertEqual(len(self.st['jason']['tattoosLeft']), 15)     # one of his is, and the button takes it
        out, _ = items.remove(self.b, items.remove_choice(self.b))
        after = _has(out)
        self.assertEqual(after, {w: self.st[w]['tattoosLeft'] for w in ('lucia', 'jason')})   # exactly those stay
        self.assertEqual({w: x['tattoosLeft'] for w, x in items.removable_status(out).items()}, after)

    def test_taking_all_off_leaves_nothing_the_game_draws(self):
        out, log = savedit.apply(self.b, {'removeItems': items.remove_choice(self.b),
                                          'tattoos': _take_all(self.b, {w: self.st[w]['tattoosLeft'] for w in self.st})})
        self.assertEqual(_has(out), {'lucia': [], 'jason': []})
        st = items.removable_status(out)
        self.assertEqual((st['lucia']['tattoosLeft'], st['jason']['tattoosLeft']), ([], []))
        self.assertEqual(sum(1 for x in log if x.get('step') == 'tattoos'), 17 + 16)
        # no row at the tattoo slot, and no tattoo id left anywhere in PlayerAppearance (look records, worn record,
        # render cache)
        rep = items.salon_report(out)['characters']
        for who in ('lucia', 'jason'):
            self.assertNotIn('1e13e02c', rep[who]['slots'], who)
        t = fl.Save(out).text(P.LOOKS)
        for h in self.have['lucia'] + self.have['jason']:
            self.assertNotIn(b'0x' + h.encode(), t, h)
        r = tattoos.read(out)['characters']
        self.assertEqual(r['lucia']['lookKits'], tattoos.read(self.b)['characters']['lucia']['lookKits'] - 17)
        self.assertEqual(r['jason']['lookKits'], tattoos.read(self.b)['characters']['jason']['lookKits'] - 16)

    def test_the_take_off_alone_is_every_tattoo(self):
        out, _ = tattoos.apply(self.b, _take_all(self.b, self.have))
        self.assertEqual(_has(out), {'lucia': [], 'jason': []})


@unittest.skipUnless(os.path.exists(PLAIN), 'needs the decrypted test save SARC0005')
class PlainSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = pathlib.Path(PLAIN).read_bytes()

    def test_no_tattoos_nothing_left(self):
        st = items.removable_status(self.b)
        self.assertEqual((st['lucia']['tattoosLeft'], st['jason']['tattoosLeft']), ([], []))

    def test_parlour_tattoos_are_left_and_named(self):
        luc = [o['id'] for o in tattoos.offer() if o['who'] == 'lucia' and int(o['id'], 16) not in items.ITEMS][:2]
        b, _ = tattoos.apply(self.b, {'add': [{'owner': 'lucia', 'item': h} for h in luc]})
        st = items.removable_status(b)['lucia']
        self.assertEqual(st['tattoosLeft'], sorted(luc))
        self.assertNotIn('tattoo', st['byKind'])
        out, _ = tattoos.apply(b, _take_all(b, {'lucia': st['tattoosLeft']}))
        self.assertEqual(_has(out)['lucia'], [])

    def test_a_looks_tattoo_is_named_and_the_own_look_takes_it_off(self):
        # 1.63.0 (mandydecal, GitHub #424): Vicki carries her own tattoo 4ddc4266 and Mandy's two make-up decals
        # (MAKEUP_DECALS, drawn on skin, role 'decal'). 1.63.0 (vickidecal, GitHub #400/#424): and Mandy's base body
        # decal d7ecebfc (BODY_DECALS). All four now named so the own look can take them off.
        out, _ = charlooks.apply(self.b, {'experimental': True, 'lucia': {'preset': 'vicki', 'parts': ['face', 'hair', 'body']}})
        c = charlooks.read(out, lazy=True)['characters']
        self.assertEqual(c['lucia']['lookTattoos'], ['4ddc4266', 'a28df068', 'bdee046e', 'd7ecebfc'])
        self.assertEqual(c['jason']['lookTattoos'], [])
        self.assertEqual(_has(out)['lucia'], [])                       # in no tattoo list
        for h in (b'0x4ddc4266', b'0xa28df068', b'0xbdee046e', b'0xd7ecebfc'):
            self.assertIn(h, fl.Save(out).text(P.LOOKS))               # all four are in the look records
        back, _ = charlooks.apply(out, {'experimental': True, 'lucia': {'preset': 'own', 'parts': ['face', 'hair', 'body']}})
        self.assertEqual(charlooks.read(back, lazy=True)['characters']['lucia']['lookTattoos'], [])
        for h in (b'0x4ddc4266', b'0xa28df068', b'0xbdee046e', b'0xd7ecebfc'):
            self.assertNotIn(h, fl.Save(back).text(P.LOOKS))           # the own look takes all four off
        self.assertEqual(charlooks.read(self.b, lazy=True)['characters']['lucia']['lookTattoos'], [])


class LookTattoos(unittest.TestCase):
    def test_only_a_looks_own_tattoo_kits(self):
        tat = next(k for k, r in charlooks.ROLES.items() if r == 'tattoo' and k not in charlooks.C.OWN['lucia'])
        own = next(k for k, r in charlooks.C.OWN['lucia'].items() if r == 'tattoo')
        head = next(k for k, r in charlooks.C.OWN['lucia'].items() if r == 'head')
        recs = [(0x3db5f65a, (0, 0), [(head, 'x'), (tat, 'x'), (own, 'x')]), (0x2750d0b2, (0, 0), None)]
        self.assertEqual(charlooks.look_tattoos('lucia', recs), [tat])


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_remove_button_says_what_stays_and_offers_all(self):
        m = re.search(r'function wdTattoosLeft\(s, who\) \{(.*?)\n  \}', self.js, re.S)
        self.assertTrue(m)
        body = m.group(1)
        for s in ('tattoosLeft', 'ttAllOffBtn(s.file, who)', 'ttLookNote(s.file, who)', 'the ones bought in the game'):
            self.assertIn(s, body)
        self.assertIn('const why = wdTattoosLeft(s, who) + salonDetails(s, who)', self.js)   # shown with nothing to remove too
        self.assertIn('${wdTattoosLeft(s, who)}', self.js)

    def test_tattoos_list_has_take_off_all_and_the_look_note(self):
        self.assertIn('<div class="mm-pe-foot tt-all">${ttAllOffBtn(s.file, who)}', self.js)
        self.assertIn('ttLookNote(s.file, who) + allBar', self.js)
        m = re.search(r"if \(a === 'wd-tt-off'\) \{(.*?)\n      \}\n", self.js, re.S)
        self.assertTrue(m)
        self.assertIn("op: 'remove'", m.group(1))
        self.assertIn('wdExp()', m.group(1))                          # taking a tattoo off stays experimental

    def test_strings_in_every_language(self):
        keys = ['Keep Lucia’s tattoos', 'Keep Jason’s tattoos', 'Take off all of Lucia’s tattoos ({0})',
                'Take off all of Jason’s tattoos ({0})',
                '{0} of Lucia’s tattoos come with the look from NPC swap, so no tattoo button here takes them off.',
                '{0} of Jason’s tattoos come with the look from NPC swap, so no tattoo button here takes them off.',
                'Putting Lucia’s own look back in NPC swap takes them off, with the rest of that look.',
                'Putting Jason’s own look back in NPC swap takes them off, with the rest of that look.',
                '{0} of Lucia’s tattoos stay on: the ones bought in the game, which this button leaves.',
                '{0} of Jason’s tattoos stay on: the ones bought in the game, which this button leaves.',
                'To take every tattoo off, use the button below or Clothing & style > Tattoos.',
                'Taking a tattoo off is experimental.']
        for k in keys:
            self.assertIn(max(re.split(r'\{\d+\}', k), key=len), self.js, k)       # the page writes it
            self.assertNotIn(chr(0x2014), k)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            for k in keys:
                self.assertIn(k, d, (code, k))
                self.assertTrue(d[k], (code, k))
                self.assertNotIn(chr(0x2014), d[k], (code, k))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', d[k])), (code, k))


if __name__ == '__main__':
    unittest.main()
