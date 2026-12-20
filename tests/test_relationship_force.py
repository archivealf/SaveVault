"""The relationship override (engine/player.py, issue #75). When the story has locked (or switched off) the Jason & Lucia
relationship, the value can't be set the ordinary way; 'relationshipForce' clears the lock, maxes the value to the save's
own cap and sets relationshipLevel to the top level the game shows (4 of 4). Experimental, not PS5-tested."""
import json
import pathlib
import struct
import sys
import unittest

ENGINE = pathlib.Path(__file__).resolve().parents[1] / 'engine'
sys.path.insert(0, str(ENGINE))

import featurelib as fl
import money
import player


def save_bytes(value=85, cap=100, low=0, level=2, locked=True, disabled=False):
    """A minimal save: the two characters' attribute sets and the pair's relationship fields in the CHAR section, plus
    empty PlayerAppearance and Inventory sections so player.read() can run."""
    players = [{'$0xacec22be': {'$data': '0x%08x' % fl.h(name)},
                '$0x749dbb9e': {'$content': 'int_array', '$data': [50] * 37}} for name in ('lucia', 'jason')]
    char = {'$0x7a47cb05': {'$0x22a87829': {
        '$0xdad204f6': players,
        '$0xab1347a3': value, '$0x41319109': cap, '$0xe32a3fbf': low,
        '$0x650b110b': level, '$0x5a51aa09': locked, '$0xa166f47a': disabled}}}
    looks = {'$0x7a47cb05': {'$0x9653b39d': {}}}
    sections = [(player.CHAR, json.dumps(char, separators=(',', ':')).encode()),
                (player.LOOKS, json.dumps(looks, separators=(',', ':')).encode()),
                (money.SEC_INV, b'{}')]
    head = bytearray(b'JSAV' + struct.pack('<III', 3, len(sections), 0) + b'\0' * (20 * len(sections)))
    entries = []
    for h, text in sections:
        entries.append([h, 1, 0, len(head), len(text)])
        head += text
    out = bytearray(head)
    for i, e in enumerate(entries):
        struct.pack_into('<IIIII', out, 16 + 20 * i, *e)
    return bytes(out)


class RelationshipForce(unittest.TestCase):
    def test_read_reports_the_lock_and_the_top_level(self):
        R = player.read(save_bytes())['relationship']
        self.assertEqual(R['problem'], 'relationship_locked')
        self.assertEqual((R['value'], R['level'], R['locked']), (85, 2, True))
        self.assertEqual(player.read(save_bytes())['relationshipForceLevel'], player.REL_FORCE_LEVEL)

    def test_force_unlocks_maxes_the_value_and_sets_level_4(self):
        out, log = player.apply(save_bytes(value=85, cap=100, level=2), {'relationshipForce': True})
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['label'], log[0]['from'], log[0]['to'], log[0]['forced']), ('Relationship', 85, 100, True))
        R = player.read(out)['relationship']
        self.assertIsNone(R['problem'])
        self.assertEqual((R['value'], R['level'], R['locked'], R['disabled']), (100, player.REL_FORCE_LEVEL, False, False))

    def test_force_maxes_to_the_saves_own_cap(self):
        # a cap of 69 (early story) means the value goes to 69, not past it; the level still reaches the top
        out, _ = player.apply(save_bytes(value=52, cap=69, level=1, locked=True), {'relationshipForce': True})
        R = player.read(out)['relationship']
        self.assertEqual((R['value'], R['level']), (69, player.REL_FORCE_LEVEL))

    def test_force_also_clears_the_disabled_flag(self):
        out, log = player.apply(save_bytes(locked=False, disabled=True), {'relationshipForce': True})
        self.assertTrue(log)
        R = player.read(out)['relationship']
        self.assertEqual((R['locked'], R['disabled'], R['level']), (False, False, player.REL_FORCE_LEVEL))

    def test_force_is_idempotent(self):
        out, _ = player.apply(save_bytes(), {'relationshipForce': True})
        again, log = player.apply(out, {'relationshipForce': True})
        self.assertEqual(log, [])
        self.assertEqual(again, out)

    def test_force_works_on_an_unlocked_save_too(self):
        out, log = player.apply(save_bytes(value=60, cap=100, level=1, locked=False), {'relationshipForce': True})
        self.assertTrue(log)
        R = player.read(out)['relationship']
        self.assertEqual((R['value'], R['level']), (100, player.REL_FORCE_LEVEL))

    def test_a_value_edit_is_still_refused_while_locked(self):
        with self.assertRaises(fl.FeatureError) as e:
            player.apply(save_bytes(locked=True), {'relationship': 50})
        self.assertEqual(str(e.exception), 'relationship_locked')

    def test_the_value_and_the_override_together_are_refused(self):
        with self.assertRaises(fl.FeatureError) as e:
            player.apply(save_bytes(), {'relationship': 50, 'relationshipForce': True})
        self.assertEqual(str(e.exception), 'bad_request')

    def test_force_must_be_true(self):
        with self.assertRaises(fl.FeatureError) as e:
            player.apply(save_bytes(), {'relationshipForce': 1})
        self.assertEqual(str(e.exception), 'bad_request')


if __name__ == '__main__':
    unittest.main()
