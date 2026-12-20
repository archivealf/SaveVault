"""1.61.0 (GitHub #400): with Vicki's look on Lucia (NPC swap, engine charlooks.py), the Barber refused her hair colour
with "Play past the prologue, save, and try again". Vicki's bun 49ac91c5 is another character's hair kit, which the
Barber didn't know as hair, so every look read as holding none (barber_no_hair). engine barber.py HAIR FROM A
CHARACTER LOOK:
  * a look's hair kit (charlooksdata / charlooksnpc role 'hair') is a hairstyle to the Barber;
  * a hair colour swaps the barber colour kit such a look holds (Vicki's and Mandy's Light Blonde 18661102, as the
    working saves hold it); the outfit she wears holds the hair and no colour there, and is left as it is;
  * a look whose hair has no barber colour (most looks from the game's data) refuses a colour as barber_look_hair,
    whose words say why, unless a Barber hairstyle is picked with it;
  * another character's face with no hair known is barber_look_face, not barber_no_hair.
On test_charlooks_157's synthetic save (nothing from a real save) and, where it is on this machine, on the full-body
Vicki save players report working on PS5 and Xbox."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import barber as B
import charlooks as L
import featurelib as fl
import test_charlooks_157 as TC

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
VICKI_SAVE = '/home/helm/projects/gta-6-save/saves/Vicky full body'      # the working full-body Vicki save (#400's look)
BUN, LIGHT_BLONDE, WORN = '49ac91c5', '18661102', '9d26590d'
COLOUR, STYLE = 'afa8b4c2', 'e5b081a3'                    # Lucia's barber 'Intense Dark Brown' and 'Straight Classic'
LOOK = '%08x' % TC.LOOK
KEYS = ('This hair comes with another character’s look from NPC swap, and this look has no hair colour the Barber '
        'can change. An NPC swap look that comes with its own hair colour can be recoloured here after you write it. '
        'To recolour this hair, put the character’s own look back in NPC swap, or pick a Barber hairstyle first.',
        'Put Lucia’s own look back in NPC swap, then try again.',
        'Put Jason’s own look back in NPC swap, then try again.',
        'Hair from another character’s look',
        'This character wears another character’s look from NPC swap, and the Barber can’t tell which part of it is the '
        'hair, so the hair is left as it is.')


def lucia(b):
    return B.read(b)['characters'][0]


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)


def kits(b, slot):
    return [k for k, _ in TC.kits(b, 'lucia', int(slot, 16))]


class LookHair(unittest.TestCase):
    def test_vicki_colour(self):
        """#400: Vicki's look on Lucia, and the Barber's hair colour goes on in place of her Light Blonde."""
        b, _ = TC.go(TC.save(), preset='vicki')
        c = lucia(b)
        self.assertIsNone(c['problem'])                                 # was barber_no_hair ("play past the prologue")
        self.assertEqual(c['lookHair'], {'recolour': True})
        self.assertEqual(c['current']['style'], {'id': BUN, 'name': None, 'look': True})
        self.assertEqual(c['current']['colour']['id'], LIGHT_BLONDE)
        out, log = B.apply(b, {'lucia': {'colour': COLOUR}})
        new, old = kits(out, LOOK), kits(b, LOOK)
        self.assertEqual(new, [COLOUR if k == LIGHT_BLONDE else k for k in old])     # swapped in place, nothing else
        self.assertIn(BUN, new)
        self.assertEqual(kits(out, WORN), kits(b, WORN))                # the outfit she wears: hair, no colour, as it was
        self.assertEqual(log[0]['skipped'], [WORN + ' look_hair'])
        self.assertEqual(lucia(out)['rows']['colour'], [COLOUR])
        self.assertEqual(B.apply(out, {'lucia': {'colour': COLOUR}}), (out, []))     # the same edit again: nothing

    def test_vicki_style(self):
        """A Barber hairstyle replaces the look's hair kit, and a colour picked with it goes on too."""
        b, _ = TC.go(TC.save(), preset='vicki')
        out, _ = B.apply(b, {'lucia': {'style': STYLE, 'colour': COLOUR}})
        for slot in (LOOK, WORN):
            self.assertNotIn(BUN, kits(out, slot))
            self.assertIn(STYLE, kits(out, slot))
        self.assertIn(COLOUR, kits(out, LOOK))
        c = lucia(out)
        self.assertNotIn('lookHair', c)
        self.assertEqual((c['rows']['style'], c['rows']['colour']), ([STYLE], [COLOUR]))

    def test_look_without_a_barber_colour(self):
        """A look from the game's data whose hair colour no barber sells: the colour is refused in words that say why,
        and goes on with a Barber hairstyle picked first."""
        b, _ = TC.go(TC.save(), preset='andrea')
        c = lucia(b)
        self.assertIsNone(c['problem'])
        self.assertEqual(c['lookHair'], {'recolour': False})
        self.assertTrue(c['current']['style']['look'])
        self.assertEqual(code(lambda: B.apply(b, {'lucia': {'colour': COLOUR}})), 'barber_look_hair')
        out, _ = B.apply(b, {'lucia': {'style': STYLE, 'colour': COLOUR}})
        self.assertEqual(lucia(out)['current']['colour']['id'], COLOUR)

    def test_face_without_known_hair(self):
        """Another character's face and no hair the Barber knows: barber_look_face, not 'play past the prologue'."""
        own = [k for k in TC.her_look() if B._kind('lucia', k[0]) != 'style']
        head = next(int(k, 16) for k, _ in L.PRESETS[('lucia', 'andrea')]['face'] if L._role('lucia', k) == 'head')
        b = TC.save({TC.LOOK: (own + [(head, TC.BASE)], 0, 0)})
        if any(B._has_hair(r) for r in B._records(fl.Save(b).text(B.LOOKS), 'lucia')):
            self.skipTest('the synthetic save holds hair in another look')
        self.assertEqual(lucia(b)['problem'], 'barber_look_face')
        self.assertEqual(code(lambda: B.apply(b, {'lucia': {'colour': COLOUR}})), 'barber_look_face')

    def test_own_look_unchanged(self):
        b = TC.save()
        c = lucia(b)
        self.assertIsNone(c['problem'])
        self.assertNotIn('lookHair', c)
        self.assertNotIn('look', c['current']['style'])

    def test_look_hair_is_hair(self):
        """Every look's hair kit is a hairstyle to the Barber, and none is a kit storyhair rules out as hair."""
        for (who, pid), p in L.PRESETS.items():
            for k, _ in p['hair']:
                if L._role(who, k) == 'hair':
                    self.assertEqual(B._kind(who, int(k, 16)), 'style', (who, pid, k))

    @unittest.skipUnless(os.path.exists(VICKI_SAVE), 'the working Vicki save is not on this machine')
    def test_working_vicki_save(self):
        b = pathlib.Path(VICKI_SAVE).read_bytes()
        c = lucia(b)
        self.assertIsNone(c['problem'])
        self.assertEqual(c['current']['style']['id'], BUN)
        out, log = B.apply(b, {'lucia': {'colour': COLOUR}})
        self.assertEqual(log[0]['records'], 3)                          # 3db5f65a, 2750d0b2, 13cbed55
        self.assertEqual(log[0]['skipped'], [WORN + ' look_hair'])
        self.assertEqual(lucia(out)['current']['colour']['id'], COLOUR)
        self.assertEqual(lucia(out)['rows']['colour'], [COLOUR])
        s0, s1 = fl.Save(b), fl.Save(out)
        keep = {s0.index(B.LOOKS), s0.index(B.money.SEC_INV)}
        for i, (x, y) in enumerate(zip(s0.secs, s1.secs)):
            if i not in keep:
                self.assertEqual(x, y)


class Page(unittest.TestCase):
    def test_words(self):
        self.assertIn("save_barber_look_hair: '%s'" % KEYS[0], APP)
        self.assertIn("save_barber_look_face: '%s'" % KEYS[4], APP)
        for k in KEYS:
            self.assertIn(k, APP)
            self.assertNotIn(chr(0x2014), k)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text(encoding='utf-8'))
            for k in KEYS:
                self.assertTrue(d.get(k), (lang, k))
                self.assertNotIn(chr(0x2014), d[k])
                for name in ('Lucia', 'Jason'):
                    self.assertEqual(name in k, name in d[k], (lang, k))


if __name__ == '__main__':
    unittest.main()
