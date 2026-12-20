"""storyfixes (Story fixes, experimental): "Raul won't call Lucia (Chapter 4)" moves flow step 0x377F9929 from
FlowNodeSaveData back to FlowCommandSaveData {Id, ActivationCount 1, TriggeredResults 0}, only on a save that is in
Chapter 4 after Heavy Lifting, without Making Gainz, with that step a FlowNode. Every other section, every other flow
record and every byte of ScriptFlow outside the two lists stay as they were; every other state is refused."""
import json
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import savedit
import socialposts
import storyfixes as F

RAUL = 0x377f9929                       # 931109161
HEAVY, PHOTO, GAINZ = F.HEAVY_LIFTING, F.PHOTO_SHOOT, F.MAKING_GAINZ
FLOW_CH = {n: h for h, n in socialposts.CHAPTER_TAGS.items()}
FLOW_DONE = {n: h for h, n in socialposts.CHAPTER_DONE_TAGS.items()}


def s32(x):
    return x - (1 << 32) if x & 0x80000000 else x


def flow_section(cmds, nodes, flow_version=4099):
    """ScriptFlow d9851844 as the game writes it: FlowSaveData {state, commands, nodes, activations, operations, guids}
    with both lists sorted by signed Id. cmds: [(id, activation, triggered)], nodes: [id]."""
    cmds = sorted(((s32(i), a, r) for i, a, r in cmds))
    nodes = sorted(s32(i) for i in nodes)
    c = ','.join('{"$0xe30a73b2":%d,"$0xfd24cf9c":%d,"$0x7c27f103":%d}' % x for x in cmds)
    n = ','.join('{"$0xe30a73b2":%d}' % i for i in nodes)
    state = ('{"$0x53149a19":%d,"$0xe30a73b2":1532948478,"$0xacec22be":0,"$0x8ef931f5":true,"$0x35500787":false,'
             '"$0x0b7eba0f":0}' % flow_version)
    rest = ('"$0xab5cbcd4":[{"$0xa809de4f":0,"$0x0ecd6383":0,"$0x0ca56c64":0}],'
            '"$0x7abacb52":[{"$0xa809de4f":0,"$0x0ecd6383":0,"$0x58b8514d":0,"$0x4c968e5e":false}],'
            '"$0x93206268":[{"$0x7ba4461c":{"$data":"e9c8ff73-bac1-4ab1-9112-9bf353d531ab"}}]')
    inner = '{"$0xb1c573d9":{"$0x34a340f1":%s,"$0xaabfe8db":[%s],"$0xe528edb8":[%s],%s},"$0xd0b8cea6":[]}' % (state, c, n, rest)
    return ('{"$0x24d043f2":{"$0xd9851844":{"$0x45a134ec":%s}}}' % inner).encode()


def tags_section(cur, done):
    tags = ([FLOW_CH[cur]] if cur else []) + [FLOW_DONE[n] for n in range(1, done + 1)] + [0x12345678]
    rows = ','.join('{"$0x964561c1":{"$data":"0x%08x"},"$0xc4a17a2d":0,"$0x75ccd129":0}' % t for t in tags)
    return ('{"$0x7a47cb05":{"$0x8496351d":{"$0x87fcfc4b":[%s]}}}' % rows).encode()


def completion_section(ids):
    rows = ','.join('{"$0xea0ddfb4":{"$data":"0x%08x"},"$0x56a4ee91":1}' % i for i in sorted(ids, key=s32))
    return ('{"$0x24d043f2":{"$0x5299e475":{"$0x45a134ec":{"$0x7ed0c5af":[%s]}}}}' % rows).encode()


BASE_CMDS = [(0x80c53aad, 1, 0), (0x377f0001, 3, 0), (0x37800000, 1, 136), (0x7fff0000, 1, 8)]
BASE_NODES = [0x80000001, 0x00000005, 0x377f9000, 0x37a79549, 0x7ffffff0]


def save(cmds=BASE_CMDS, nodes=BASE_NODES + [RAUL], ch=(4, 3), records=(HEAVY, PHOTO, 0x0aabbf63)):
    secs = [(fl.STATS, synth.stats_section([('int32', 'numworkoutscompleted', 0, 'story000', 3)])),
            (socialposts.SEC_TAGS, tags_section(*ch)),
            (F.SEC, flow_section(cmds, nodes)),
            (socialposts.SEC_COMPLETION, completion_section(records))]
    return synth.container(secs)


def lists(b):
    d = json.loads(fl.Save(b).text(F.SEC))[F.SCRIPT][fl.key(F.SEC)][F.INNER][F.K_FLOW]
    return ([(e[F.K_ID] & fl.M32, e[F.K_ACT], e[F.K_TRIG]) for e in d[F.K_CMDS]],
            [e[F.K_ID] & fl.M32 for e in d[F.K_NODES]])


def fix(b):
    return F.read(b)['fixes'][0]


class Read(unittest.TestCase):
    def test_stuck(self):
        r = F.read(save())
        self.assertEqual((r['feature'], r['risk'], r['chapter']), ('storyFixes', 'experimental', [4, 3]))
        f = r['fixes'][0]
        self.assertEqual((f['key'], f['flowId'], f['flow'], f['state'], f['canFix'], f['status']),
                         ('raulCall', '377f9929', 'node', 'stuck', True, 'reported'))
        self.assertEqual((f['heavyLifting'], f['photoShoot'], f['makingGainz']), (True, True, False))

    def test_states(self):
        cases = [
            (dict(records=(HEAVY, PHOTO, GAINZ)), 'done'),                         # Raul has called
            (dict(nodes=BASE_NODES, cmds=BASE_CMDS + [(RAUL, 1, 0)]), 'armed'),    # waiting for the call
            (dict(nodes=BASE_NODES), 'no_sign'),                                   # no sign of this bug
            (dict(ch=(3, 2), nodes=BASE_NODES, records=()), 'not_reached'),
            (dict(ch=(4, 3), records=(PHOTO,)), 'not_reached'),                    # Heavy Lifting not done
            (dict(ch=(5, 4)), 'unknown'),                                          # past Chapter 4 without Making Gainz
            (dict(ch=(None, 0)), 'unknown'),                                       # no chapter tags
            (dict(cmds=BASE_CMDS + [(RAUL, 1, 0)]), 'unknown'),                    # in both lists: never game-written
        ]
        for kw, want in cases:
            with self.subTest(kw=kw):
                f = fix(save(**kw))
                self.assertEqual(f['state'], want)
                self.assertEqual(f['canFix'], want == 'stuck')

    def test_photo_shoot_is_reported_not_required(self):
        f = fix(save(records=(HEAVY,)))
        self.assertEqual((f['state'], f['photoShoot']), ('stuck', False))

    def test_no_flow_section(self):
        b = synth.container([(fl.STATS, synth.stats_section([('int32', 'numworkoutscompleted', 0, 'story000', 3)]))])
        self.assertEqual(F.read(b)['problem'], 'layout_changed')


class Apply(unittest.TestCase):
    def test_moves_the_node_to_a_command_and_nothing_else(self):
        b = save()
        nb, log = F.apply(b, {'raulCall': True})
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['fix'], log[0]['flowId'], log[0]['from'], log[0]['to'], log[0]['activationCount'],
                          log[0]['triggeredResults']), ('raulCall', '377f9929', 'FlowNode', 'FlowCommand', 1, 0))
        cmds, nodes = lists(nb)
        self.assertEqual(cmds, [(i & fl.M32, a, r) for i, a, r in sorted(BASE_CMDS + [(RAUL, 1, 0)], key=lambda x: s32(x[0]))])
        self.assertEqual(nodes, [i for i in sorted(BASE_NODES, key=s32)])
        # the exact text: the node record and its comma gone, the command record in its sorted place
        old, new = fl.Save(b).text(F.SEC), fl.Save(nb).text(F.SEC)
        want = old.replace(b'{"$0xe30a73b2":931109161},', b'').replace(
            b'{"$0xe30a73b2":931069953,"$0xfd24cf9c":3,"$0x7c27f103":0},',
            b'{"$0xe30a73b2":931069953,"$0xfd24cf9c":3,"$0x7c27f103":0},{"$0xe30a73b2":931109161,"$0xfd24cf9c":1,"$0x7c27f103":0},')
        self.assertNotEqual(want, old)
        self.assertEqual(new, want)
        # every other section byte for byte
        fa, fz = fl.Save(b), fl.Save(nb)
        self.assertEqual([e[0] for e in fa.ents], [e[0] for e in fz.ents])
        for e, x, y in zip(fa.ents, fa.secs, fz.secs):
            if e[0] != F.SEC:
                self.assertEqual(x, y)
        self.assertEqual(fix(nb)['state'], 'armed')

    def test_applying_twice_changes_nothing(self):
        nb, _ = F.apply(save(), {'raulCall': True})
        self.assertEqual(F.apply(nb, {'raulCall': True}), (nb, []))

    def test_node_and_command_at_the_ends_of_their_lists(self):
        # the node is the last one (comma before it goes) and the command goes first or last
        for cmds in ([(0x40000000, 1, 0)], [(0x10000000, 1, 0)], []):
            with self.subTest(cmds=cmds):
                b = save(cmds=cmds, nodes=[0x00000001, RAUL])
                nb, _ = F.apply(b, {'raulCall': True})
                c, n = lists(nb)
                self.assertEqual(n, [1])
                self.assertEqual(c, sorted(cmds + [(RAUL, 1, 0)], key=lambda x: s32(x[0])))
                json.loads(fl.Save(nb).text(F.SEC))
        nb, _ = F.apply(save(nodes=[RAUL]), {'raulCall': True})                 # the only node
        self.assertEqual(lists(nb)[1], [])
        self.assertIn(b'"$0xe528edb8":[]', fl.Save(nb).text(F.SEC))

    def test_through_savedit(self):
        b = save()
        nb, log = savedit.apply(b, {'completion': {'storyFixes': {'raulCall': True}}})
        self.assertEqual(fix(nb)['state'], 'armed')
        self.assertTrue(any(x.get('step') == 'story_fix' for x in log))
        self.assertIn('storyFixes', savedit.COMPLETION_KEYS)
        self.assertNotIn('storyFixes', savedit.COMPLETION_PARTS)

    def test_refusals(self):
        for kw, state in ((dict(records=(HEAVY, PHOTO, GAINZ)), 'done'), (dict(nodes=BASE_NODES), 'no_sign'),
                          (dict(ch=(3, 2), records=()), 'not_reached'), (dict(ch=(5, 4)), 'unknown'),
                          (dict(cmds=BASE_CMDS + [(RAUL, 1, 0)]), 'unknown')):
            with self.subTest(kw=kw):
                with self.assertRaises(fl.FeatureError) as e:
                    F.apply(save(**kw), {'raulCall': True})
                self.assertEqual((str(e.exception), e.exception.detail), ('fix_not_applicable', state))
        for choice, code in (({'nope': True}, 'unknown_fix'), ({'raulCall': 'yes'}, 'bad_request'), (['raulCall'], 'bad_request')):
            with self.subTest(choice=choice):
                with self.assertRaises(fl.FeatureError) as e:
                    F.apply(save(), choice)
                self.assertEqual(str(e.exception), code)
        self.assertEqual(F.apply(save(), {}), (save(), []))
        self.assertEqual(F.apply(save(), {'raulCall': False}), (save(), []))

    def test_unexpected_records_are_refused(self):
        b = save()
        s = fl.Save(b)
        t = s.text(F.SEC).replace(b'{"$0xe30a73b2":931109161}', b'{"$0xe30a73b2":931109161,"$0x12345678":1}')
        s.set_text(F.SEC, t)
        with self.assertRaises(fl.FeatureError) as e:
            F.apply(s.build(), {'raulCall': True})
        self.assertEqual(str(e.exception), 'layout_changed')
        s = fl.Save(b)                                   # a command record with another key order
        first = s32(0x80c53aad)
        t = s.text(F.SEC).replace(b'{"$0xe30a73b2":%d,"$0xfd24cf9c":1,"$0x7c27f103":0}' % first,
                                  b'{"$0xfd24cf9c":1,"$0xe30a73b2":%d,"$0x7c27f103":0}' % first)
        self.assertNotEqual(t, fl.Save(b).text(F.SEC))
        s.set_text(F.SEC, t)
        with self.assertRaises(fl.FeatureError) as e:
            F.apply(s.build(), {'raulCall': True})
        self.assertEqual(str(e.exception), 'layout_changed')


# ---------------------------------------------------------------- the real saves (owner's playthrough A, other players)
ROOT = '/home/helm/projects/gta-6-save/'
A = ROOT + 'research_scratch/local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC000%d/SARC000%d'
OTHERS = [ROOT + 'research_scratch/megasave/vic100/dec/sdimg_SAVEDATASARC0000/sdimg_SAVEDATASARC0000/SARC0000',
          ROOT + 'research_scratch/newsaves/extracted/DECRYPTED/sdimg_SAVEDATASARC0000/SARC0000',
          ROOT + 'saves/SARC0000 (2)']


def stuck_copy(b):
    """A copy of a real Chapter 4 save after Making Gainz, with the Making Gainz completion record taken out: the shape
    a stuck save has (no stuck save is on disk). Test fixture only."""
    s = fl.Save(b)
    t = s.text(socialposts.SEC_COMPLETION)
    rec = b'{"$0xea0ddfb4":{"$data":"0x5184743f"},"$0x56a4ee91":1},'
    assert t.count(rec) == 1
    s.set_text(socialposts.SEC_COMPLETION, t.replace(rec, b''))
    return s.build()


@unittest.skipUnless(os.path.exists(A % (2, 2)), 'the real decrypted saves are not on this machine')
class RealSaves(unittest.TestCase):
    def test_playthrough_a(self):
        states = {i: fix(open(A % (i, i), 'rb').read()) for i in range(6)}
        self.assertEqual([states[i]['state'] for i in (0, 1)], ['not_reached', 'not_reached'])
        for i in (2, 3, 4, 5):                       # Chapter 4 and 5 after Raul's call: the step is a finished node
            self.assertEqual((states[i]['state'], states[i]['flow'], states[i]['makingGainz']), ('done', 'node', True))

    def test_a_save_past_the_call_is_refused(self):
        b = open(A % (2, 2), 'rb').read()
        with self.assertRaises(fl.FeatureError) as e:
            F.apply(b, {'raulCall': True})
        self.assertEqual((str(e.exception), e.exception.detail), ('fix_not_applicable', 'done'))

    def test_other_players_never_have_the_step(self):
        for p in OTHERS:
            if os.path.exists(p):
                with self.subTest(p=p):
                    f = fix(open(p, 'rb').read())
                    self.assertEqual((f['state'], f['flow']), ('done', 'absent'))

    def test_fix_on_a_stuck_copy_of_a_real_save(self):
        b = stuck_copy(open(A % (2, 2), 'rb').read())
        self.assertEqual(fix(b)['state'], 'stuck')
        nb, log = F.apply(b, {'raulCall': True})
        fa, fz = fl.Save(b), fl.Save(nb)
        self.assertEqual(len(fa.secs), 82)
        changed = [e[0] for e, x, y in zip(fa.ents, fa.secs, fz.secs) if x != y]
        self.assertEqual(changed, [F.SEC])                                   # the other 81 sections byte for byte
        old, new = fa.text(F.SEC), fz.text(F.SEC)
        node = b'{"$0xe30a73b2":931109161},'
        cmd = b'{"$0xe30a73b2":931109161,"$0xfd24cf9c":1,"$0x7c27f103":0},'
        self.assertEqual(old.count(node), 1)
        self.assertNotIn(b'931109161', new.replace(cmd, b''))
        self.assertEqual(len(new), len(old) - len(node) + len(cmd))
        c0, n0 = lists(b)
        c1, n1 = lists(nb)
        self.assertEqual(sorted(c1, key=lambda x: s32(x[0])), c1)
        self.assertEqual(set(c1) - set(c0), {(RAUL, 1, 0)})
        self.assertEqual(len(c1), len(c0) + 1)
        self.assertEqual(n1, [x for x in n0 if x != RAUL])
        self.assertEqual(json.loads(old)[F.SCRIPT][fl.key(F.SEC)][F.INNER][F.K_FLOW][F.K_STATE],
                         json.loads(new)[F.SCRIPT][fl.key(F.SEC)][F.INNER][F.K_FLOW][F.K_STATE])
        self.assertEqual(fix(nb)['state'], 'armed')
        self.assertEqual(F.apply(nb, {'raulCall': True}), (nb, []))


if __name__ == '__main__':
    unittest.main()
