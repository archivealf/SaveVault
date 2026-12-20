"""The criminal profile override (engine/player.py 'profileForce', 1.51.0). On the owner's PS5 (5 Dec 2026) Jason set to
Professional showed Professional, but Lucia still showed Irredeemable. Her profile level $0x5a5b3473 was 3 (the breaking
points: 'Lucia is now irredeemable. This is permanent'), Jason's 0. The override sets the level back to 0 and the score to
the profile picked (Professional, +4, when none is). Experimental, not tested on a PS5. On a minimal synthetic save, and
on the owner's level-3 save when it is on this computer (read only)."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_criminal_profile import save_bytes, chars, LEVEL  # noqa: E402

import featurelib as fl  # noqa: E402
import player  # noqa: E402
import savebrowse  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELD = '/home/helm/projects/gta-6-save/research_scratch/player-model/saves-1737/dec/sdimg_sce_sdmemory/memory.dat'


class ProfileForce(unittest.TestCase):
    def test_read_says_which_profile_is_held(self):
        c = chars(save_bytes(lucia=-100.0, jason=-60.0, lucia_level=3, jason_level=0))
        self.assertEqual((c['lucia']['profileHeld'], c['jason']['profileHeld']), (True, False))
        r = player.read(save_bytes())
        self.assertEqual((r['profileForceLevel'], r['risk']['profileForce']), (0, 'experimental'))

    def test_the_level_goes_to_0_and_the_score_to_professional(self):
        b = save_bytes(lucia=-100.0, lucia_level=3)
        out, log = player.apply(b, {'lucia': {'profileForce': True}})
        self.assertEqual([(x['label'], x['from'], x['to'], x.get('forced')) for x in log],
                         [('Criminal profile level (Lucia)', 3, 0, True), ('Criminal profile (Lucia)', -100.0, 4.0, True)])
        c = chars(out)
        self.assertEqual((c['lucia']['profile'], c['lucia']['profileLevel'], c['lucia']['profileHeld'], c['lucia']['profileTier']),
                         (4.0, 0, False, 'professional'))
        before, after = fl.Save(b).text(player.CHAR), fl.Save(out).text(player.CHAR)
        self.assertEqual(after.replace(b'"$0x177caa16":4.000000,"%s":0' % LEVEL.encode(),
                                       b'"$0x177caa16":-100.000000,"%s":3' % LEVEL.encode(), 1), before)   # nothing else
        self.assertEqual(player.apply(out, {'lucia': {'profileForce': True}})[1], [])                     # again: nothing

    def test_with_a_profile_picked(self):
        out, log = player.apply(save_bytes(lucia=-100.0, lucia_level=3), {'lucia': {'profileForce': True, 'profile': -25.0}})
        self.assertEqual((chars(out)['lucia']['profile'], chars(out)['lucia']['profileLevel']), (-25.0, 0))
        self.assertEqual(player.apply(out, {'lucia': {'profileForce': True, 'profile': -25.0}})[1], [])

    def test_refused_where_nothing_holds_the_profile(self):
        b = save_bytes(jason=-60.0, jason_level=0)
        for edit in ({'profileForce': True}, {'profileForce': 1}):
            with self.subTest(edit=edit), self.assertRaises(fl.FeatureError) as e:
                player.apply(b, {'jason': edit})
            self.assertEqual(str(e.exception), 'profile_not_held' if edit['profileForce'] is True else 'bad_request')

    def test_the_browser_keeps_the_level_read_only(self):
        b = save_bytes(lucia_level=3)
        with self.assertRaises(savebrowse.BrowseError) as e:
            savebrowse.apply(b, [{'section': '22a87829', 'path': ['$0x7a47cb05', '$0x22a87829', '$0xdad204f6', 0, LEVEL],
                                  'value': '3', 'newValue': 0}])
        self.assertEqual(str(e.exception), 'read_only')

    def test_the_page_offers_the_override_translated(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('data-what="profileForce"', js)
        self.assertIn('Override the hold', js)
        en = ['Override the hold', 'Its level is {0}.', 'The level will be set to {0}.',
              'Save Garage can override that: it sets the level back to {0}, as in every save that never broke, and the score '
              'to the profile picked here, or Professional ({1}) if none is picked.',
              'Experimental and not tested on a PS5: the game may still keep the profile irredeemable, or count the breaking '
              'points again.']
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s) and d[s] != s and '—' not in d[s], (f.name, s))


@unittest.skipUnless(os.path.exists(HELD), "the owner's level-3 save is not on this computer")
class OwnersSave(unittest.TestCase):
    def test_lucia_held_at_3_is_set_free_and_jason_is_left(self):
        b = open(HELD, 'rb').read()
        c = chars(b)
        self.assertEqual((c['lucia']['profile'], c['lucia']['profileLevel'], c['jason']['profileLevel']), (-100.0, 3, 0))
        out, log = player.apply(b, {'lucia': {'profileForce': True}})
        self.assertEqual(len(log), 2)
        c2 = chars(out)
        self.assertEqual((c2['lucia']['profile'], c2['lucia']['profileLevel']), (4.0, 0))
        self.assertEqual(c2['jason'], c['jason'])
        s1, s2 = fl.Save(b), fl.Save(out)
        self.assertEqual([e[0] for e, x, y in zip(s1.ents, s1.secs, s2.secs) if x != y], [player.CHAR])


if __name__ == '__main__':
    unittest.main()
