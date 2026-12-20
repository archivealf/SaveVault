"""The tracker removal in the Garage (engine/garagetracker.py, garage.py TRACKER REMOVAL; 1.48.0, experimental).

"¡Dale Mamba!" (task e3d0f7e5), Randy's optional mission, unlocks the removal of advanced trackers. The edit writes the
values the game wrote across that mission in the owner's saves (SARC0003 -> SARC0004 of the 24 Nov 2026 backup): the
unlock list 6df5d2cf's 74113c00 set to 15 and 143011d4 given the bit 2, the bit 0x40 of the showroomcontact entry
7915dfdf in ScriptAmbientObjective, and the ScriptContentPersistent bools 1b81b212 and 247feca8 true (appended at the
end of the list where missing). On a PS5 (4 Dec 2026) a car Save Garage added could be modded at a mod shop after it.

Synthetic saves for the mechanics (a value already in place, a bool present as false, an empty bool list, the mission
done, too early, bad layouts), and the owner's backup saves (when present) for the byte-for-byte match with the image
tested on the PS5 and the whole Garage path."""
import json
import os
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import copyedits
import featurelib as fl
import garage
import garagetracker as gt
import savedit

SCRIPT, DATA = '$0x24d043f2', '$0x45a134ec'
BACKUP = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
TESTED = '/home/helm/sandbox/tracker-test/built/'
HAVE_BACKUP = all(os.path.exists(BACKUP + 'sdimg_SAVEDATASARC000%d/SARC000%d' % (n, n)) for n in (0, 3, 4, 5))
HAVE_TESTED = os.path.exists(TESTED + 'test.SARC0001') and os.path.exists(TESTED + 'control.SARC0001')


def backup(n):
    return open(BACKUP + 'sdimg_SAVEDATASARC000%d/SARC000%d' % (n, n), 'rb').read()


def script_section(sec, inner):
    return json.dumps({SCRIPT: {fl.key(sec): {DATA: inner}}}, separators=(',', ':')).encode()


def make(task_done=False, unlock=(0, 0), ao=61, bools=None, other=b'{"x":1}'):
    """A small save with the four sections the edit reads, and one more it must leave alone. ao=None: no
    showroomcontact entry yet. bools: the ScriptContentPersistent list as [(hash text, value)]."""
    recs = [{'$0xea0ddfb4': {'$data': '0x80c53aad'}, '$0x56a4ee91': 1}]
    if task_done:
        recs.append({'$0xea0ddfb4': {'$data': '0xe3d0f7e5'}, '$0x56a4ee91': 2})
    ids = [0x11111111, 0x74113c00, 0x22222222, 0x143011d4]
    states = [15, unlock[0], 3, unlock[1]]
    unl = synth.code_section(gt.SEC_UNLOCK, {fl.key('UnlockItemHashArray'): {'$content': 'int_array', '$data': ids},
                                              fl.key('UnlockItemPackedDataArray'): {'$content': 'char_array', '$data': states}})
    entries = [{'$0xe30a73b2': {'$data': '0x829a9fec'}, '$0x4b621302': 15, '$0xaf496451': 0, '$0xb9f874c4': 0}]
    if ao is not None:
        entries.append({'$0xe30a73b2': {'$data': '0x7915dfdf'}, '$0x4b621302': ao, '$0xaf496451': 0, '$0xb9f874c4': 7})
    bl = [('0x68ff6a35', True), ('0xc5abdb83', False)] if bools is None else bools
    return synth.container([
        (0x5299e475, script_section(0x5299e475, {'$0x7ed0c5af': recs})),
        (gt.SEC_UNLOCK, unl),
        (gt.SEC_AO, script_section(gt.SEC_AO, {'$0xf0bdb803': entries})),
        (gt.SEC_SCP, script_section(gt.SEC_SCP, {'$0x7e28a2a9': [{'$0x6098a50e': {'$data': h}, '$0xf4e53011': v} for h, v in bl]})),
        (0x12345678, other)])


def docs(b):
    s = fl.Save(b)
    return {e[0]: t for e, t in zip(s.ents, s.secs)}


def values(b):
    s = fl.Save(b)
    found, _ = __import__('weaponunlocks')._lists(s)
    ao = json.loads(s.text(gt.SEC_AO))[SCRIPT][fl.key(gt.SEC_AO)][DATA]['$0xf0bdb803']
    scp = json.loads(s.text(gt.SEC_SCP))[SCRIPT][fl.key(gt.SEC_SCP)][DATA]['$0x7e28a2a9']
    return ({k: found[k][2] for k in (0x74113c00, 0x143011d4)},
            [e['$0x4b621302'] for e in ao if e['$0xe30a73b2']['$data'] == '0x7915dfdf'],
            [(x['$0x6098a50e']['$data'], x['$0xf4e53011']) for x in scp])


class Mechanics(unittest.TestCase):
    def test_writes_the_game_values_and_nothing_else(self):
        b = make()
        self.assertEqual(gt.read(b)['state'], 'available')
        out, log = gt.apply(b)
        un, ao, scp = values(out)
        self.assertEqual(un, {0x74113c00: 15, 0x143011d4: 2})
        self.assertEqual(ao, [61 | 0x40])
        self.assertEqual(scp, [('0x68ff6a35', True), ('0xc5abdb83', False), ('0x1b81b212', True), ('0x247feca8', True)])
        a, c = docs(b), docs(out)
        self.assertEqual({h for h in a if a[h] != c[h]}, {gt.SEC_UNLOCK, gt.SEC_AO, gt.SEC_SCP})
        self.assertEqual(a[0x12345678], c[0x12345678])
        self.assertEqual(a[0x5299e475], c[0x5299e475])
        self.assertEqual([x['part'] for x in log], ['unlock', 'unlock', 'ambientObjective', 'bool', 'bool'])
        self.assertTrue(all(x['experimental'] and x['step'] == 'tracker' for x in log))
        # the showroom contact's other fields stay as they were
        e = [x for x in json.loads(fl.Save(out).text(gt.SEC_AO))[SCRIPT][fl.key(gt.SEC_AO)][DATA]['$0xf0bdb803']
             if x['$0xe30a73b2']['$data'] == '0x7915dfdf'][0]
        self.assertEqual((e['$0xaf496451'], e['$0xb9f874c4']), (0, 7))

    def test_idempotent(self):
        out, _ = gt.apply(make())
        self.assertEqual(gt.read(out)['state'], 'unlocked')
        self.assertEqual(gt.apply(out), (out, []))

    def test_only_what_is_missing(self):
        # 143011d4 keeps its other bits (OR 2), a bit already set stays, a bool there as false is set in place
        b = make(unlock=(15, 5), ao=127, bools=[('0x247feca8', False), ('0x68ff6a35', True)])
        out, log = gt.apply(b)
        un, ao, scp = values(out)
        self.assertEqual(un, {0x74113c00: 15, 0x143011d4: 7})
        self.assertEqual(ao, [127])
        self.assertEqual(scp, [('0x247feca8', True), ('0x68ff6a35', True), ('0x1b81b212', True)])
        self.assertEqual([(x['part'], x['id']) for x in log], [('unlock', '143011d4'), ('bool', '1b81b212'), ('bool', '247feca8')])
        self.assertEqual(docs(b)[gt.SEC_AO], docs(out)[gt.SEC_AO])

    def test_an_empty_bool_list(self):
        out, _ = gt.apply(make(bools=[]))
        self.assertEqual(values(out)[2], [('0x1b81b212', True), ('0x247feca8', True)])

    def test_mission_done_is_skipped(self):
        b = make(task_done=True)
        self.assertEqual(gt.read(b)['state'], 'done')
        out, log = gt.apply(b)
        self.assertEqual(out, b)
        self.assertEqual([x.get('skipped') for x in log], ['mission_done'])

    def test_too_early(self):
        b = make(ao=None)
        self.assertEqual(gt.read(b)['state'], 'too_early')
        with self.assertRaises(fl.FeatureError) as e:
            gt.apply(b)
        self.assertEqual(str(e.exception), 'tracker_too_early')

    def test_layouts_refused(self):
        for b in (make(ao='61'), make(bools=[('0x1b81b212', True), ('0x1b81b212', False)]), make(bools=[('0x1b81b212', 1)])):
            self.assertEqual(gt.read(b)['state'], 'layout')
            with self.assertRaises(fl.FeatureError) as e:
                gt.apply(b)
            self.assertEqual(str(e.exception), 'tracker_layout')


class GaragePath(unittest.TestCase):
    def test_choice(self):
        self.assertTrue(garage._choice({'tracker': True})['tracker'])
        self.assertFalse(garage._choice({})['tracker'])
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'tracker': 'yes'})
        self.assertEqual(str(e.exception), 'bad_request')

    def test_read_reports_the_state(self):
        r = gt.read(make())
        self.assertEqual((r['state'], r['experimental'], r['tested'], r['task']), ('available', True, True, 'e3d0f7e5'))
        self.assertIn('ambientObjective', r['missing'])


@unittest.skipUnless(HAVE_BACKUP, 'the owner\'s 24 Nov 2026 backup is not on this machine')
class OwnerSaves(unittest.TestCase):
    def test_states(self):
        self.assertEqual(gt.read(backup(0))['state'], 'too_early')     # Chapter 1: no showroom contact yet
        self.assertEqual(gt.read(backup(3))['state'], 'available')     # Dirty Work, the last save before the mission
        self.assertEqual(gt.read(backup(4))['state'], 'done')          # the first save after it
        self.assertEqual(garage.read(backup(5))['tracker']['state'], 'done')

    def test_same_values_as_the_game_wrote(self):
        out, _ = gt.apply(backup(3))
        un, ao, scp = values(out)
        g_un, g_ao, g_scp = values(backup(4))
        self.assertEqual(un, g_un)
        self.assertEqual(ao, g_ao)
        self.assertTrue({('0x1b81b212', True), ('0x247feca8', True)} <= set(g_scp) & set(scp))

    def test_whole_garage_path_and_done_save_untouched(self):
        b = backup(3)
        out, log = savedit.apply(b, {'garage': {'tracker': True}})
        self.assertEqual(gt.read(out)['state'], 'unlocked')
        self.assertEqual(len([x for x in log if x.get('step') == 'tracker']), 5)
        self.assertEqual(savedit.apply(out, {'garage': {'tracker': True}})[0], out)
        b5 = backup(5)
        self.assertEqual(garage.apply(b5, {'tracker': True})[0], b5)

    def test_copy_carries_it_only_where_it_can_go(self):
        edits, skipped = copyedits._garage(backup(3), {'tracker': True}, []), []
        self.assertEqual(edits, {'tracker': True})
        self.assertEqual(copyedits._garage(backup(5), {'tracker': True}, skipped), {})
        self.assertEqual([x['why'] for x in skipped], ['tracker_done'])

    @unittest.skipUnless(HAVE_TESTED, 'the PS5 test images are not on this machine')
    def test_byte_for_byte_the_image_tested_on_the_ps5(self):
        # build.py made the test image as the control (Dirty Work with a Toros added) plus these edits
        control, test = open(TESTED + 'control.SARC0001', 'rb').read(), open(TESTED + 'test.SARC0001', 'rb').read()
        self.assertEqual(garage.apply(control, {'tracker': True})[0], test)


if __name__ == '__main__':
    unittest.main()
