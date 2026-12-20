# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""kerosene-165: "Add a character (Kerosene)" (engine/charlooksadd.py). A player pastes ONE ped-appearance JSON dump
(the SixNG / mod-menu character format, the same shape as the Vice Outfit JSON files) and it appears in the Character
looks list as a look they can apply this editing session only. Nothing is written to the generated catalogue or to
disk: the look lives in the app session (a session_scope, charlooks.py) and never leaks into the module PRESETS other
sessions share.

These tests prove: a dump parses into the right groups by OUR role data with unknown-role kits dropped and clothing /
make-up kits counted but not written; a malformed dump is refused cleanly; a session look lists in the presets and
applies then restores byte for byte on a synthetic save, with a reapply a no-op; the session cap is enforced; and a
session look never reaches the module PRESETS (another session cannot resolve it)."""
import json
import pathlib
import sys

unittest_dir = str(pathlib.Path(__file__).resolve().parent)
sys.path.insert(0, unittest_dir)

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksadd as A
import charlooksdata as C
import featurelib as fl
import test_charlooks_157 as CL

HEAD, EYES, EYECAPS = '3cd8ba84', '9a20772d', 'adb206b7'    # face kits with roles our data knows (from JOH hostess data)
# a face our data classifies but that is not any one catalogue look's whole face (so now() resolves to this look, not a
# preset it would otherwise tie with): bella_npc15 shares the head, but holds a kit this look lacks, so its share is
# lower and this session look wins the now() tiebreak
FACE = [HEAD, EYES, EYECAPS, '0729c39e', '2c95832e']
HAIR = ['9b192bf8', 'd7a20425', '076fa456', '103632d5']
UNKNOWN = 'deadbeef'                                        # a kit no role of ours knows -> dropped 'unknown'
MAKEUP = '9f50f269'                                         # Lucia's own make-up overlay -> counted, not written ('skin')
OUTFIT = '883a2724'                                         # a clothing piece -> counted, not written ('outfit')
HAIRCOL = '776b20b8'                                        # one of Lucia's strand colours (hair group)


def role(who, k):
    return C.OWN[who].get(k) or L.ROLES.get(k)


def dump(items=None, hair=True, **extra):
    its = [{'item': '0x' + k, 'var': '0x44e21c90'} for k in (FACE + HAIR if items is None else items)]
    if items is None:
        its += [{'item': '0x' + k, 'var': '0x44e21c90'} for k in (UNKNOWN, MAKEUP, OUTFIT)]
    d = {'name': 'Test NPC', 'model_hash64': '0x08DF843E0D78A193', 'items': its}
    if hair:
        d['hair_color_primary'] = '0x' + HAIRCOL
    d.update(extra)
    return json.dumps(d)


class Parse(unittest.TestCase):
    def test_groups_by_our_role_unknown_dropped(self):
        """Every kept kit lands in the group OUR role data gives it; the unknown kit, the clothing kit and the make-up
        overlay are dropped and reported, each with its reason. Nothing is guessed or fabricated."""
        p, dropped = A.build('lucia', dump(), None)
        self.assertEqual([k for k, _ in p['face']], FACE)
        self.assertIn(HAIRCOL, [k for k, _ in p['hair']])        # the hair colour key is used
        for g in ('face', 'hair'):
            for k, _ in p[g]:
                self.assertEqual(L.GROUP.get(role('lucia', k)) or L.group_of('lucia', k), g, (g, k))
        self.assertEqual(p['body'], [])
        self.assertEqual(p['outfit'], [])
        reasons = {d['kit']: d['reason'] for d in dropped}
        self.assertEqual(reasons.get(UNKNOWN), 'unknown')
        self.assertEqual(reasons.get(OUTFIT), 'outfit')          # a look's clothes are a confirmed-save part only
        self.assertEqual(reasons.get(MAKEUP), 'skin')            # make-up is kept beside the player's own, not written

    def test_people_shape_and_id(self):
        p, _ = A.build('lucia', dump(), None)
        self.assertEqual(p['kind'], 'people')                    # no body kit
        self.assertEqual(p['who'], 'lucia')
        self.assertTrue(p['id'].startswith('import_'), p['id'])
        self.assertTrue(p.get('imported'))
        self.assertEqual(p['model'], '0x08DF843E0D78A193')

    def test_optional_name_default(self):
        self.assertEqual(A.build('lucia', dump(), '  My Girl ')[0]['name'], 'My Girl')
        self.assertEqual(A.build('lucia', dump(), None)[0]['name'], 'Test NPC')     # the dump's name
        self.assertEqual(A.build('lucia', dump(name=''), '')[0]['name'], 'Imported character')

    def test_bad_dump_refused_cleanly(self):
        for bad in ('not json at all', '{}', '[]', '{"items": []}', '{"items": [{"item": "0xzz"}]}', '', '   '):
            with self.assertRaises(fl.FeatureError) as e:
                A.build('lucia', bad, None)
            self.assertEqual(str(e.exception), 'bad_request', bad[:20])

    def test_deeply_nested_json_refused_not_crash(self):
        """Deeply nested JSON makes json.loads raise RecursionError (not ValueError); parse must still refuse it as
        bad_request, never let the RecursionError escape (it would become a 500 at the endpoint)."""
        deep = '{"a":' * 40000 + '1' + '}' * 40000
        with self.assertRaises(fl.FeatureError) as e:
            A.build('lucia', deep, None)
        self.assertEqual(str(e.exception), 'bad_request')

    def test_no_placeable_kit_refused(self):
        """A dump whose only items are clothing/unknown (nothing lands in face/hair/body) is refused no_kits."""
        with self.assertRaises(fl.FeatureError) as e:
            A.build('lucia', dump(items=[UNKNOWN, OUTFIT], hair=False), None)
        self.assertEqual(str(e.exception), 'no_kits')

    def test_bad_who(self):
        with self.assertRaises(fl.FeatureError):
            A.build('nobody', dump(), None)

    def test_item_cap(self):
        many = [UNKNOWN] * (A.MAX_ITEMS + 50) + FACE
        p, _ = A.build('lucia', dump(items=many), None)
        self.assertTrue(p['face'])                               # it still parses; the item read is capped, no crash

    def test_murmur_model_key(self):
        """murmur3_64 reproduces the menu's 64-bit model key (verified values)."""
        self.assertEqual('%016x' % A.murmur3_64('cs_vicki'), '63073d1ee4a0783a')
        self.assertEqual('%016x' % A.murmur3_64('cs_mandy'), '95460bfdb3907738')


class LineFormat(unittest.TestCase):
    """FORMAT A, the Kerosene "Saved NPCs" line (the primary one): npc.N=MODEL|look:K,=KIT:STATE,..."""
    def line(self, model='cs_lucia_x', n=1, k=2, pairs=None):
        ps = pairs if pairs is not None else [(k2, '44e21c90') for k2 in FACE + HAIR] + [(UNKNOWN, '44e21c90')]
        return 'npc.%d=%s|look:%d,=%s' % (n, model, k, ','.join('=%s:%s' % (a, b) for a, b in ps))

    def test_second_field_is_a_category_kit_taken_at_base(self):
        """The value after the colon in a line is the kit's component CATEGORY, not a StateName, so the kit is taken at
        BASE. (Proven from the data: for the same ped the line's 2nd field never equals the JSON var, which is BASE.)"""
        e = A.parse('npc.1=cs_vicki|look:2,=25f7f467:e42fa6f7,=d0145b07:d7c6badd')
        self.assertEqual(e[0]['model'], 'cs_vicki')
        self.assertEqual(e[0]['look'], 2)
        self.assertEqual(e[0]['items'], [['25f7f467', L.BASE], ['d0145b07', L.BASE]])

    def test_malformed_pairs_dropped_not_fixed(self):
        """A token that is not KIT:CATEGORY (both 8 hex) is dropped; a leading '=' and blanks are tolerated. The kept
        kits are at BASE, not the category."""
        e = A.parse('npc.9=cs_vicki|look:1,=25f7f467:e42fa6f7,=,=zzzz:1111,=d0145b07,=614a8cef:b7f3eca1')
        self.assertEqual(e[0]['items'], [['25f7f467', L.BASE], ['614a8cef', L.BASE]])

    def test_several_lines_each_a_look(self):
        txt = self.line(model='cs_a', n=1) + '\n' + self.line(model='cs_b', n=2)
        self.assertEqual(len(A.parse(txt)), 2)

    def test_builds_and_classifies_like_json(self):
        p, dropped = A.build('lucia', self.line(), None)
        self.assertEqual([k for k, _ in p['face']], FACE)
        self.assertEqual({d['kit']: d['reason'] for d in dropped}.get(UNKNOWN), 'unknown')
        self.assertEqual(p['name'], 'cs_lucia_x look 2')     # default name: the model and look number
        self.assertEqual(p['model'], 'cs_lucia_x')

    def test_add_every_line_in_one_paste(self):
        store = {}
        out = A.add(store, 'lucia', self.line(model='cs_a', n=1) + '\n' + self.line(model='cs_b', n=2), None)
        self.assertEqual(len(out), 2)
        self.assertEqual(len(store), 2)

    def test_plain_text_refused(self):
        for bad in ('hello', 'npc.1 has no pipe', 'just,some,commas'):
            with self.assertRaises(fl.FeatureError) as e:
                A.parse(bad)
            self.assertEqual(str(e.exception), 'bad_request', bad)


class Session(unittest.TestCase):
    def setUp(self):
        self.b = CL.save()
        self.p, _ = A.build('lucia', dump(), None)
        self.key = ('lucia', self.p['id'])
        self.scope = {self.key: self.p}

    def test_lists_in_presets_only_in_scope(self):
        self.assertFalse(any(e.get('id') == self.p['id'] for e in L.generated()['lucia']))
        with L.session_scope(self.scope):
            g = L.generated()['lucia']
            hit = [e for e in g if e.get('id') == self.p['id']]
            self.assertEqual(len(hit), 1)
            self.assertTrue(hit[0].get('custom'))
        self.assertFalse(any(e.get('id') == self.p['id'] for e in L.generated()['lucia']))

    def test_applies_and_restores_byte_exact(self):
        with L.session_scope(self.scope):
            r = L.read(self.b)
            out, log = L.apply(self.b, {'experimental': True, 'lucia': {'preset': self.p['id']}})
            self.assertNotEqual(out, self.b)
            self.assertEqual(log[0]['look'], self.p['id'])
            self.assertEqual(log[0]['parts'], ['face', 'hair'])
            self.assertEqual(L.read(out)['characters']['lucia']['now'], self.p['id'])
            again, _ = L.apply(out, {'experimental': True, 'lucia': {'preset': self.p['id']}})
            self.assertEqual(again, out)                         # a reapply changes nothing
            back, _ = L.apply(out, {'experimental': True, 'lucia': {'restore': r['characters']['lucia']['own']}})
            self.assertEqual(back, self.b)                       # the kept own copy restores byte for byte

    def test_does_not_leak_into_module_presets(self):
        """A session look never reaches the module PRESETS, and another session (no scope) cannot resolve it."""
        self.assertNotIn(self.key, L.PRESETS)
        with L.session_scope(self.scope):
            L.apply(self.b, {'experimental': True, 'lucia': {'preset': self.p['id']}})
        self.assertNotIn(self.key, L.PRESETS)
        with self.assertRaises(fl.FeatureError) as e:
            L.apply(self.b, {'experimental': True, 'lucia': {'preset': self.p['id']}})
        self.assertEqual(str(e.exception), 'not_offered')

    def test_body_kits_written_when_known(self):
        """A dump with known body-group kits writes a body part too (not only face and hair)."""
        items = FACE + HAIR + ['07d27af3', '492eee75']          # two of Lucia's own body kits (known body roles)
        p, _ = A.build('lucia', dump(items=items), None)
        self.assertEqual(p['kind'], 'cast')
        self.assertTrue(p['body'])


class Cap(unittest.TestCase):
    def test_session_cap_enforced(self):
        store = {}
        for i in range(A.MAX):
            A.add(store, 'lucia', dump(model_hash64='0x%016x' % (i + 1)), 'n%d' % i)
        self.assertEqual(len(store), A.MAX)
        with self.assertRaises(fl.FeatureError) as e:
            A.add(store, 'lucia', dump(model_hash64='0xaaaaaaaaaaaaaaaa'), 'overflow')
        self.assertEqual(str(e.exception), 'too_many')
        # re-adding an existing look (its dump again, same key) is allowed at the cap: it replaces, it does not grow
        A.add(store, 'lucia', dump(model_hash64='0x%016x' % 1), 'n0 again')
        self.assertEqual(len(store), A.MAX)


if __name__ == '__main__':
    unittest.main()
