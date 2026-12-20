"""The criminal profile on the World tab (engine/player.py). The shown profile depends on two fields in a character's
attribute set: the score $0x177caa16 (a float, -100 to +4) and the breaking-point level $0x5a5b3473 (an int, 0 to 3).
The page offers all six profile states as presets and lets the level be set on its own. Professional (+4) and Hardened
(-25) are PS5-confirmed; Violent, Psycho, the breaking-point stages and Irredeemable are experimental presets whose
scores still need PS5/Xbox confirmation. Everything here runs on a minimal synthetic save, not a real one."""
import json
import pathlib
import re
import struct
import sys
import unittest

ENGINE = pathlib.Path(__file__).resolve().parents[1] / 'engine'
sys.path.insert(0, str(ENGINE))

import featurelib as fl
import money
import player
import savebrowse

LEVEL = '$0x5a5b3473'
ROOT = pathlib.Path(__file__).resolve().parents[1]

# the six presets, in the order the page lists them: (key, score, breaking-point level)
PRESETS = [('professional', 4.0, 0), ('hardened', -25.0, 0), ('violent', -55.0, 0),
           ('psycho', -100.0, 0), ('psycho_breaking', -100.0, 2), ('irredeemable', -100.0, 3)]


def save_bytes(lucia=-25.0, jason=-60.0, lucia_level=0, jason_level=3):
    """A two-character save with each character's profile score and breaking-point level set (score as the float the
    game writes, six decimals), plus an empty PlayerAppearance and Inventory so read() has every section it reaches."""
    players = [{'$0xacec22be': {'$data': '0x%08x' % fl.h(name)}, '$0x749dbb9e': {'$content': 'int_array', '$data': [50] * 37},
                '$0x177caa16': '@%f' % v, LEVEL: lv} for name, v, lv in (('lucia', lucia, lucia_level), ('jason', jason, jason_level))]
    char = {'$0x7a47cb05': {'$0x22a87829': {'$0xdad204f6': players, '$0xab1347a3': 85, '$0x41319109': 100, '$0xe32a3fbf': 0,
                                            '$0x650b110b': 2, '$0x5a51aa09': False, '$0xa166f47a': False}}}
    text = re.sub(rb'"@(-?[0-9]+\.[0-9]+)"', rb'\1', json.dumps(char, separators=(',', ':')).encode())
    sections = [(player.CHAR, text), (player.LOOKS, b'{"$0x7a47cb05":{"$0x9653b39d":{}}}'), (money.SEC_INV, b'{}')]
    head = bytearray(b'JSAV' + struct.pack('<III', 3, len(sections), 0) + b'\0' * (20 * len(sections)))
    entries = []
    for h, t in sections:
        entries.append([h, 1, 0, len(head), len(t)])
        head += t
    for i, e in enumerate(entries):
        struct.pack_into('<IIIII', head, 16 + 20 * i, *e)
    return bytes(head)


def chars(b):
    return {c['key']: c for c in player.read(b)['characters']}


class CriminalProfile(unittest.TestCase):
    def test_read_names_the_tier_from_score_and_level(self):
        # the level decides first: 3 is Irredeemable, 1 and 2 are a breaking point, then the level-0 score decides
        c = chars(save_bytes(lucia=-25.0, jason=-60.0))        # jason default level is 3
        self.assertEqual((c['lucia']['profile'], c['lucia']['profileTier'], c['lucia']['profileLevel']), (-25.0, 'hardened', 0))
        self.assertEqual((c['jason']['profile'], c['jason']['profileTier'], c['jason']['profileLevel']), (-60.0, 'irredeemable', 3))
        self.assertEqual(chars(save_bytes(lucia=4.0))['lucia']['profileTier'], 'professional')
        self.assertEqual(chars(save_bytes(lucia=-55.0, lucia_level=0))['lucia']['profileTier'], 'violent')
        self.assertEqual(chars(save_bytes(lucia=-100.0, lucia_level=0))['lucia']['profileTier'], 'psycho')
        self.assertEqual(chars(save_bytes(lucia=-100.0, lucia_level=1))['lucia']['profileTier'], 'psycho_breaking')
        self.assertEqual(chars(save_bytes(lucia=-100.0, lucia_level=2))['lucia']['profileTier'], 'psycho_breaking')
        self.assertEqual(chars(save_bytes(lucia=4.0, lucia_level=3))['lucia']['profileTier'], 'irredeemable')
        # a level-0 score the mapping doesn't cover stays unnamed
        self.assertIsNone(chars(save_bytes(lucia=0.25, lucia_level=0))['lucia']['profileTier'])
        self.assertIsNone(chars(save_bytes(lucia=-60.0, lucia_level=0))['lucia']['profileTier'])

    def test_read_exposes_the_six_presets_and_the_ranges(self):
        r = player.read(save_bytes())
        self.assertEqual([(p['key'], p['value'], p['level']) for p in r['profiles']], PRESETS)
        self.assertEqual([p['tested'] for p in r['profiles']], [True, True, False, False, False, False])
        self.assertEqual((r['profileMin'], r['profileMax']), (-100.0, 4.0))
        self.assertEqual((r['profileLevelMin'], r['profileLevelMax']), (0, 3))
        self.assertEqual(r['risk']['profileLevel'], 'experimental')

    def test_every_preset_round_trips(self):
        b = save_bytes(lucia=-25.0, jason=-25.0, lucia_level=0, jason_level=0)
        for key, score, level in PRESETS:
            with self.subTest(preset=key):
                out, log = player.apply(b, {'lucia': {'profile': score, 'profileLevel': level}})
                c = chars(out)['lucia']
                self.assertEqual((c['profile'], c['profileLevel'], c['profileTier']), (score, level, key))
                # applying the same edit again finds nothing to do
                self.assertEqual(player.apply(out, {'lucia': {'profile': score, 'profileLevel': level}})[1], [])
                # coming back to Professional clears the level to 0 as well
                back = chars(player.apply(out, {'lucia': {'profile': 4.0, 'profileLevel': 0}})[0])['lucia']
                self.assertEqual((back['profile'], back['profileLevel'], back['profileTier'], back['profileHeld']), (4.0, 0, 'professional', False))

    def test_the_level_can_be_set_on_its_own(self):
        b = save_bytes(lucia=-25.0, lucia_level=0)
        # a bare level change writes only $0x5a5b3473 and logs it once
        out, log = player.apply(b, {'lucia': {'profileLevel': 2}})
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log], [('Criminal profile level (Lucia)', 0, 2)])
        self.assertIn(b'"$0x177caa16":-25.000000,"$0x5a5b3473":2', out)
        self.assertEqual((chars(out)['lucia']['profileLevel'], chars(out)['lucia']['profileTier']), (2, 'psycho_breaking'))
        before, after = fl.Save(b).text(player.CHAR), fl.Save(out).text(player.CHAR)
        self.assertEqual(after.replace(b'"$0x5a5b3473":2', b'"$0x5a5b3473":0', 1), before)   # the score and everything else untouched
        # setting the level to the value it already holds changes nothing
        self.assertEqual(player.apply(out, {'lucia': {'profileLevel': 2}})[1], [])

    def test_the_level_and_the_score_write_together(self):
        b = save_bytes(lucia=-25.0, lucia_level=0)
        out, log = player.apply(b, {'lucia': {'profile': -100.0, 'profileLevel': 3}})
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log],
                         [('Criminal profile level (Lucia)', 0, 3), ('Criminal profile (Lucia)', -25.0, -100.0)])
        self.assertEqual((chars(out)['lucia']['profile'], chars(out)['lucia']['profileLevel']), (-100.0, 3))

    def test_the_level_range_is_clamped(self):
        b = save_bytes(lucia=-25.0, lucia_level=0)
        for bad in (-1, 4, 7):
            with self.subTest(level=bad), self.assertRaises(fl.FeatureError) as e:
                player.apply(b, {'lucia': {'profileLevel': bad}})
            self.assertEqual(str(e.exception), 'out_of_range')
        for bad in (1.5, '2', True, None):
            with self.subTest(level=bad):
                if bad is None:
                    self.assertEqual(player.apply(b, {'lucia': {'profileLevel': None}})[1], [])   # None means no edit
                    continue
                with self.assertRaises(fl.FeatureError) as e:
                    player.apply(b, {'lucia': {'profileLevel': bad}})
                self.assertEqual(str(e.exception), 'bad_value')

    def test_a_hand_set_level_cannot_be_combined_with_the_override(self):
        with self.assertRaises(fl.FeatureError) as e:
            player.apply(save_bytes(lucia_level=3), {'lucia': {'profileForce': True, 'profileLevel': 2}})
        self.assertEqual(str(e.exception), 'bad_request')
        # the override with level 0 is the same as the override alone, so it is allowed
        self.assertTrue(player.apply(save_bytes(lucia_level=3), {'lucia': {'profileForce': True, 'profileLevel': 0}})[1])

    def test_the_score_range_is_clamped(self):
        b = save_bytes()
        for v in (4.01, 9.0, -100.5):
            with self.subTest(score=v), self.assertRaises(fl.FeatureError) as e:
                player.apply(b, {'jason': {'profile': v}})
            self.assertEqual(str(e.exception), 'out_of_range')
        self.assertEqual(len(player.apply(b, {'jason': {'profile': -100.0}})[1]), 1)

    def test_professional_leaves_a_level_0_character_alone(self):
        b = save_bytes()
        out, log = player.apply(b, {'lucia': {'profile': 4.0}})
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log], [('Criminal profile (Lucia)', -25.0, 4.0)])
        self.assertIn(b'"$0x177caa16":4.000000,"$0x5a5b3473":0', out)
        self.assertEqual(chars(out)['jason']['profileLevel'], 3)                 # jason untouched
        self.assertEqual(player.apply(out, {'lucia': {'profile': 4.0}})[1], [])

    def test_the_level_is_read_only_in_the_save_data_browser(self):
        b = save_bytes()
        path = ['$0x7a47cb05', '$0x22a87829', '$0xdad204f6', 1, LEVEL]
        with self.assertRaises(savebrowse.BrowseError) as e:
            savebrowse.apply(b, [{'section': '22a87829', 'path': path, 'value': '3', 'newValue': 0}])
        self.assertEqual(str(e.exception), 'read_only')
        out, _ = savebrowse.apply(b, [{'section': '22a87829', 'path': path[:-1] + ['$0x177caa16'], 'value': '-60.000000', 'newValue': 4}])
        self.assertEqual(chars(out)['jason']['profile'], 4.0)

    def test_the_page_offers_the_six_states_and_a_level_control(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('<select data-world-profile', js)
        self.assertIn('<select data-world-profile-level', js)
        self.assertNotIn("what: 'profile', who: c.key, label: 'Score'", js)      # the old raw-number field is gone
        for key, _, _ in PRESETS:
            self.assertIn('%s:' % key, js)                                       # every preset keys an option label

    def test_the_ps5_result_is_said_per_character(self):
        # the owner's PS5 (5 Dec 2026): Jason set to Professional showed Professional, Lucia still showed Irredeemable
        self.assertEqual(player.read(save_bytes())['risk']['profile'], {'jason': 'tested', 'lucia': 'experimental'})
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("worldField('Criminal profile', P.risk?.profile?.[c.key] || 'experimental', help,", js)
        en = ['Tested on a PS5 for Jason: set to Professional, he showed as Professional.',
              'On a PS5, Lucia set to Professional still showed as Irredeemable: like the relationship, her profile may stay where the story holds it.']
        for s in en:
            self.assertIn(s, js)
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s) and d[s] != s and '—' not in d[s], (f.name, s))
                self.assertIn('Professional', d[s])


if __name__ == '__main__':
    unittest.main()
