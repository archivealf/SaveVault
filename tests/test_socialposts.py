"""socialposts (Missed events, issue #29): re-offering the 1010 x Grotti Collab sets exactly entry 89's PostStateFlags
in SocialMediaPostSaveData and nothing else. 'read' writes 1 (the forum method), 'delivered' writes 131075 (the
game-written delivered+read value). A save that predates the post is refused, re-applying changes nothing, and every
other post slot, the section's other keys and the save's other sections are left byte-for-byte as they were."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import savedit
import socialposts as S

COLLAB = 0x5f5eeb7e
EMPTY = 0x00000000


def social_section(slot89=(COLLAB, 0), n=200):
    """A ScriptSocialMedia section (ScriptSaveBlock 24d043f2 / 557e6aef / 45a134ec) with n post slots, the given
    (PostId, PostStateFlags) at slot 89, and a sibling key on each side of the post table, as the game writes it."""
    posts = []
    for i in range(n):
        if i == 89:
            pid, flags = slot89
        elif i in (87, 88):
            pid, flags = (0x2cb5862c if i == 87 else 0xf3c01442), 2097184
        else:
            pid, flags = (0x1000 + i if i < 80 else 0), (131074 if i < 5 else 0)
        posts.append('{"$0x08a36043":{"$data":"0x%08x"},"$0x56350faf":%d}' % (pid & fl.M32, flags))
    inner = ('{"$0x009680f7":{"$0xbd63ec24":0},"$0x480afae2":[%s],'
             '"$0x362c6e84":[{"$0x4353468b":{"$data":"0xdeadbeef"}}]}' % ','.join(posts))
    return ('{"$0x24d043f2":{"$0x557e6aef":{"$0x45a134ec":%s}}}' % inner).encode()


def save(slot89=(COLLAB, 0), with_stats=True):
    secs = [(S.SEC, social_section(slot89))]
    if with_stats:                                  # a second section, to prove it is left alone
        secs.insert(0, (fl.STATS, synth.stats_section([('int32', 'numworkoutscompleted', 0, 'story000', 3)])))
    return synth.container(secs)


def slot(b, idx=89):
    t = fl.Save(b).text(S.SEC)
    _, els = S._posts(t)
    return S._post_id(t, els[idx]), int(t[slice(*S._flags_span(t, els[idx]))])


class Read(unittest.TestCase):
    def test_present_with_the_collab_post(self):
        r = S.read(save())
        self.assertEqual(r['feature'], 'missedEvents')
        self.assertEqual(r['risk'], 'tested')
        self.assertEqual(r['values'], {'read': 1, 'delivered': 131075})
        ev = r['events'][0]
        self.assertEqual((ev['key'], ev['present'], ev['slot'], ev['flags'], ev['alreadyOn']),
                         ('collab1010', True, 89, 0, False))
        self.assertEqual(ev['post'], '5f5eeb7e')

    def test_already_on_when_flags_are_a_target_value(self):
        self.assertTrue(S.read(save((COLLAB, 1)))['events'][0]['alreadyOn'])
        self.assertTrue(S.read(save((COLLAB, 131075)))['events'][0]['alreadyOn'])
        self.assertFalse(S.read(save((COLLAB, 2097184)))['events'][0]['alreadyOn'])

    def test_not_present_before_the_post_is_registered(self):
        ev = S.read(save((EMPTY, 0)))['events'][0]
        self.assertFalse(ev['present'])
        self.assertIsNone(ev['flags'])


class Apply(unittest.TestCase):
    def test_read_mode_writes_one(self):
        b = save()
        nb, log = S.apply(b, {'collab1010': 'read'})
        self.assertEqual(slot(nb), (COLLAB, 1))
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['from'], log[0]['to'], log[0]['slot'], log[0]['mode']), (0, 1, 89, 'read'))

    def test_delivered_mode_writes_the_game_value(self):
        self.assertEqual(slot(S.apply(save(), {'collab1010': 'delivered'})[0]), (COLLAB, 131075))

    def test_true_means_the_default_mode(self):
        self.assertEqual(slot(S.apply(save(), {'collab1010': True})[0]), (COLLAB, 1))

    def test_changes_exactly_slot_89_and_nothing_else(self):
        b = save()
        nb, _ = S.apply(b, {'collab1010': 'read'})
        to, tn = fl.Save(b).text(S.SEC), fl.Save(nb).text(S.SEC)
        before, after = S._pairs(to), S._pairs(tn)
        self.assertEqual(len(before), len(after))
        diff = [i for i in range(len(before)) if before[i] != after[i]]
        self.assertEqual(diff, [89])                 # the one slot, and only its flags
        self.assertEqual(after[89], (COLLAB, 1))
        # the section's other sections of the save are byte-identical
        fa, fz = fl.Save(b), fl.Save(nb)
        rest_before = {e[0]: t for e, t in zip(fa.ents, fa.secs) if e[0] != S.SEC}
        rest_after = {e[0]: t for e, t in zip(fz.ents, fz.secs) if e[0] != S.SEC}
        self.assertEqual(rest_before, rest_after)
        # 0 -> 1 is one byte wide either way: the section texts differ in exactly one byte
        self.assertEqual(len(to), len(tn))
        self.assertEqual(sum(1 for x, y in zip(to, tn) if x != y), 1)

    def test_round_trip_and_idempotent(self):
        b = save()
        nb, _ = S.apply(b, {'collab1010': 'read'})
        nb2, log2 = S.apply(nb, {'collab1010': 'read'})
        self.assertEqual(nb2, nb)                     # applying the same choice again changes nothing
        self.assertEqual(log2, [])
        # a save already at the collab's delivered value is left alone by that mode
        d = save((COLLAB, 131075))
        self.assertEqual(S.apply(d, {'collab1010': 'delivered'}), (d, []))

    def test_empty_request_is_a_no_op(self):
        b = save()
        self.assertEqual(S.apply(b, {}), (b, []))
        self.assertEqual(S.apply(b, {'collab1010': False}), (b, []))

    def test_refused_when_the_post_is_not_in_the_save(self):
        with self.assertRaises(fl.FeatureError) as e:
            S.apply(save((EMPTY, 0)), {'collab1010': 'read'})
        self.assertEqual(str(e.exception), 'post_missing')

    def test_rejects_bad_mode_and_unknown_event(self):
        for bad in ({'collab1010': 'nope'}, {'collab1010': 'seen'}):
            with self.assertRaises(fl.FeatureError):
                S.apply(save(), bad)
        with self.assertRaises(fl.FeatureError) as e:
            S.apply(save(), {'mysteryevent': 'read'})
        self.assertEqual(str(e.exception), 'unknown_event')


class ThroughSavedit(unittest.TestCase):
    def test_completion_pipeline_writes_only_the_post_flag(self):
        b = save()
        nb, log = savedit.apply(b, {'completion': {'missedEvents': {'collab1010': 'read'}}})
        self.assertEqual(slot(nb), (COLLAB, 1))
        # the edit flows as a completion log entry, so Review and the saved-edits summary pick it up
        entry = next(x for x in log if x.get('step') == 'missed_event')
        self.assertEqual(entry['what'], 'completion')
        self.assertEqual(entry['label'], 'Re-offer: 1010 x Grotti Collab')
        # the stats section (and so the 100% figure) is untouched: a post flag is not a checklist line
        fa, fz = fl.Save(b), fl.Save(nb)
        self.assertEqual(fa.text(fl.STATS), fz.text(fl.STATS))

    def test_missed_events_is_a_completion_key_but_not_a_part(self):
        self.assertIn('missedEvents', savedit.COMPLETION_KEYS)
        self.assertNotIn('missedEvents', savedit.COMPLETION_PARTS)


if __name__ == '__main__':
    unittest.main()
