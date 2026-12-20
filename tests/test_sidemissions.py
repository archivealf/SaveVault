"""Optional tasks recorded as done (engine/sidemissions.py, pull request #128 by NexusRisen, reworked for 1.51.0).

Synthetic saves first: which tasks a save offers, the refusals (choice groups, missables, tasks not offered or
withdrawn, the Experimental switch), the exact shape written, and the read-back check catching a wrong write. Then the
generated catalog against its rules, the app's PS5-only gate, and, when they are on this machine, game-written saves
at several chapters, where only the intended records may change."""
import copy
import json
import os
import pathlib
import sys
import unittest

TESTS = pathlib.Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))

import synth  # noqa: E402
import checklist  # noqa: E402
import featurelib as fl  # noqa: E402
import savedit  # noqa: E402
import sidemissions as SM  # noqa: E402
import sidemissionsdata as SMD  # noqa: E402
import tasks  # noqa: E402

OBJ = 0x02905077          # an objective task with a map entry (type 2)
OBJ2 = 0x03254783         # another objective task
OBJ_NOMAP = 0x03e164e7    # an objective task, its map entry left out of the save to see one added
MISSION = 0x028f9e1c      # Brother to Brother: a side mission (no objective), map pin
DUAL = 0x03cdad54         # Thrillbillies: type 3
CHOICE = 0xc313872d       # a choice-group option
BAD_DRIVER = 0x0aabbf63   # a Missed events missable
STORY = 0x0044803f        # a story record
TAGS = (0x35c1167e,)      # Chapter 3 in progress
OTHER = 0x12345601        # an objective the catalog doesn't hold


def script(sec, inner):
    return json.dumps({SM.SCRIPT: {fl.key(sec): {SM.INNER: inner}}}, separators=(',', ':')).encode()


def rec(h, t):
    return {SM.K_ID: {'$data': '0x%08x' % h}, SM.K_TYPE: t}


def ao(h, state, flags=0, time=1000):
    return {SM.K_AO_ID: {'$data': '0x%08x' % h}, '$0xa7840733': time, SM.K_AO_FLAGS: flags, SM.K_AO_STATE: state}


def pin(h, flags):
    return {SM.K_NAME: {'$data': '0x%08x' % h}, SM.K_STATEFLAGS: flags}


def build(records=(), objectives=(), active=(), pins=(), counter=1, medal_rows=()):
    rows = [('int32', 'sidetaskscompleted', 0, 'story000', counter)]
    for ln in checklist.LINES:
        rows.append(('float', 'totalprogressmade', ln['qual'], 'story000', 100.0 if ln['key'] == 'story' else 0.0))
    rows.append(('float', 'totalprogressmade', 0, 'story000', 50.0))
    for h in medal_rows:
        rows.append(('u8', 'highestmedal', 0, h, 0))
    recs = sorted(records, key=lambda x: SM._s32(x[0]))
    return synth.container([
        (fl.STATS, synth.stats_section(rows)),
        (SM.SEC_COMPLETION, script(SM.SEC_COMPLETION, {SM.K_RECORDS: [rec(h, t) for h, t in recs]})),
        (SM.SEC_AMBIENT, script(SM.SEC_AMBIENT, {'$0xf0bdb803': 0, SM.K_AO: [ao(*x) for x in objectives],
                                                  SM.K_ACTIVE: [{SM.K_AO_ID: {'$data': '0x%08x' % h}, '$0xbf79dde4': 0} for h in active]})),
        (SM.SEC_DISCOVERY, synth.code_section(SM.SEC_DISCOVERY, {SM.K_FLAGSTATE: [pin(*x) for x in pins]})),
        (0x8496351d, ('{"$0x7a47cb05":{"$0x8496351d":{"$0x87fcfc4b":[%s]}}}' % ','.join(
            '{"$0x964561c1":{"$data":"0x%08x"},"$0xc4a17a2d":0,"$0x75ccd129":0}' % t for t in TAGS)).encode()),
        (0xd9851844, b'{"$0x24d043f2":{"$0xd9851844":{"$0x45a134ec":{"$0xb1c573d9":"story flow, never touched"}}}}'),
    ])


def sample():
    """A Chapter 3 save: OBJ and OBJ_NOMAP offered (State 2, in the active list), OBJ2 withdrawn (State 0), CHOICE
    offered but a choice-group option, MISSION with its map pin up, DUAL with no pin (not offered), a story record."""
    return build(records=[(STORY, 1), (0x11111111, 2)],
                 objectives=[(OBJ, 2, 0), (OBJ_NOMAP, 2, 896, 2222), (OBJ2, 0, 0), (CHOICE, 2, 0), (OTHER, 2, 0)],
                 active=[OBJ, OBJ_NOMAP, CHOICE, OTHER],
                 pins=[(OBJ, 0x40), (MISSION, 0x40), (0x22222222, 0x80)],
                 medal_rows=[MISSION])


def states(b):
    return {int(x['id'], 16): x['state'] for x in SM.read(b)['tasks']}


class Offered(unittest.TestCase):
    def test_states_come_from_the_save(self):
        st = states(sample())
        self.assertEqual(st[OBJ], 'offered')
        self.assertEqual(st[OBJ_NOMAP], 'offered')
        self.assertEqual(st[OBJ2], 'withdrawn')
        self.assertEqual(st[MISSION], 'offered')            # its map pin is up
        self.assertEqual(st[DUAL], 'not_offered')           # no pin, no objective
        self.assertNotIn(CHOICE, st)                         # never in the catalog
        self.assertNotIn(BAD_DRIVER, st)

    def test_done_and_odd_shapes(self):
        b = build(records=[(OBJ, 2)], objectives=[(OBJ2, 3, 65)], pins=[(MISSION, 0xc0)])
        st = states(b)
        self.assertEqual(st[OBJ], 'done')
        self.assertEqual(st[OBJ2], 'refused')               # objective done with no record: not the game's shape
        self.assertEqual(st[MISSION], 'refused')            # map done with no record

    def test_read_counts(self):
        r = SM.read(sample())
        self.assertEqual(r['count']['offered'], 3)
        self.assertEqual(r['records'], 1)                    # the type-2 record only
        self.assertEqual(r['status'], 'experimental')


class Refusals(unittest.TestCase):
    def test_experimental_switch_required(self):
        for choice in ({'tasks': 'offered'}, {'tasks': 'offered', 'experimental': 'yes'}):
            with self.assertRaises(fl.FeatureError) as e:
                SM.apply(sample(), choice)
            self.assertEqual(str(e.exception), 'experimental_off')

    def test_refused_ids(self):
        for h, code in ((CHOICE, 'task_refused'), (BAD_DRIVER, 'task_refused'), (OBJ2, 'task_withdrawn'),
                        (DUAL, 'task_not_offered'), (OTHER, 'task_unknown'), (STORY, 'task_unknown')):
            with self.assertRaises(fl.FeatureError) as e:
                SM.apply(sample(), {'experimental': True, 'tasks': ['0x%08x' % h]})
            self.assertEqual(str(e.exception), code, hex(h))

    def test_bad_requests(self):
        for v in (None, 'all', [], ['zz'], [True], ['0x%08x' % OBJ] * (SM.MAX_PICK + 1), {'a': 1}):
            with self.assertRaises(fl.FeatureError, msg=repr(v)):
                SM.apply(sample(), {'experimental': True, 'tasks': v})
        with self.assertRaises(fl.FeatureError):
            SM.apply(sample(), ['0x%08x' % OBJ])

    def test_nothing_left(self):
        b = build(records=[(OBJ, 2)])
        self.assertEqual(SM.apply(b, {'experimental': True, 'tasks': ['0x%08x' % OBJ]}), (b, []))


class Writes(unittest.TestCase):
    def setUp(self):
        self.b = sample()
        self.out, self.log = SM.apply(self.b, {'experimental': True, 'tasks': 'offered'})
        self.s0, self.s1 = fl.Save(self.b), fl.Save(self.out)

    def test_records(self):
        recs = SM._docs(self.s1)[0]
        got = [(SM._id(e[SM.K_ID]), e[SM.K_TYPE]) for e in recs]
        want = sorted([(STORY, 1), (0x11111111, 2), (OBJ, 2), (OBJ_NOMAP, 2), (MISSION, 2)], key=lambda x: SM._s32(x[0]))
        self.assertEqual(got, want)
        self.assertEqual(self.log[0]['from'], 1)
        self.assertEqual(self.log[0]['to'], 4)

    def test_objectives(self):
        _, a, _ = SM._docs(self.s1)
        objs = {SM._id(e[SM.K_AO_ID]): e for e in a[SM.K_AO]}
        self.assertEqual((objs[OBJ][SM.K_AO_STATE], objs[OBJ][SM.K_AO_FLAGS]), (3, 0x41))
        self.assertEqual((objs[OBJ_NOMAP][SM.K_AO_STATE], objs[OBJ_NOMAP][SM.K_AO_FLAGS], objs[OBJ_NOMAP]['$0xa7840733']),
                         (3, 896 | 0x41, 2222))
        self.assertEqual(objs[OBJ2][SM.K_AO_STATE], 0)                    # withdrawn stays withdrawn
        self.assertEqual(objs[CHOICE][SM.K_AO_STATE], 2)                  # a choice option is never touched
        self.assertEqual([SM._id(e[SM.K_AO_ID]) for e in a[SM.K_ACTIVE]], [CHOICE, OTHER])
        # the element keeps its key order and text, only the two values change
        t = self.s1.text(SM.SEC_AMBIENT)
        self.assertIn(b'{"%s":{"$data":"0x%08x"},"$0xa7840733":2222,"%s":%d,"%s":3}'
                      % (SM.K_AO_ID.encode(), OBJ_NOMAP, SM.K_AO_FLAGS.encode(), 896 | 0x41, SM.K_AO_STATE.encode()), t)

    def test_map(self):
        pins = {SM._id(e[SM.K_NAME]): e[SM.K_STATEFLAGS] for e in SM._docs(self.s1)[2][SM.K_FLAGSTATE]}
        self.assertEqual(pins[OBJ], 0xc0)
        self.assertEqual(pins[MISSION], 0xc0)
        self.assertEqual(pins[OBJ_NOMAP], 0x80)                           # added: the game-written saves have one
        self.assertEqual(pins[0x22222222], 0x80)

    def test_stats(self):
        st = fl.Stats(self.s1.text(fl.STATS))
        self.assertEqual(st.value(*tasks.COUNTER), 4)                     # the recount of type 2 and 3 records
        self.assertAlmostEqual(st.value(*tasks.PCT), tasks.percent_for(4), places=4)
        self.assertEqual(st.value('highestmedal', 0, MISSION), 1)

    def test_other_sections_untouched(self):
        for sec in (0x8496351d, 0xd9851844):
            self.assertEqual(self.s0.text(sec), self.s1.text(sec))

    def test_again_changes_nothing(self):
        self.assertEqual(SM.apply(self.out, {'experimental': True, 'tasks': 'offered'}), (self.out, []))

    def test_counter_never_lowered(self):
        b = build(objectives=[(OBJ, 2)], active=[OBJ], pins=[(OBJ, 0x40)], counter=150)
        out, _ = SM.apply(b, {'experimental': True, 'tasks': 'offered'})
        self.assertEqual(fl.Stats(fl.Save(out).text(fl.STATS)).value(*tasks.COUNTER), 150)

    def test_through_savedit(self):
        out, log = savedit.apply(self.b, {'completion': {'sidemissions': {'experimental': True, 'tasks': ['0x%08x' % OBJ]}}})
        self.assertEqual(states(out)[OBJ], 'done')
        self.assertEqual(states(out)[MISSION], 'offered')
        self.assertTrue(any(x.get('step') == 'optional_tasks' for x in log))


class ReadBack(unittest.TestCase):
    """verify() compares the rebuilt save with what was meant, worked out apart from the text edit: a wrong write fails."""

    def plan(self, picked):
        b = sample()
        s = fl.Save(b)
        expect = SM._write(s, picked)
        return b, s, expect

    def test_good_write_passes(self):
        b, s, expect = self.plan([OBJ])
        SM.verify(b, s.build(), expect, {})

    def test_wrong_writes_fail(self):
        b, s, expect = self.plan([OBJ])
        good = s.build()
        cases = []
        e = copy.deepcopy(expect); e[0].append(rec(0x33333333, 2)); cases.append((good, e, {}))       # a record missing
        e = copy.deepcopy(expect); e[1][SM.K_ACTIVE] = []; cases.append((good, e, {}))               # active list differs
        e = copy.deepcopy(expect); e[2][SM.K_FLAGSTATE][0][SM.K_STATEFLAGS] = 0x40; cases.append((good, e, {}))
        cases.append((good, expect, {(fl.h('sidetaskscompleted'), 0, fl.h('story000')): 9}))       # a stat not written
        flow = fl.Save(good)
        flow.set_text(0xd9851844, flow.text(0xd9851844).replace(b'never', b'NEVER'))
        cases.append((flow.build(), expect, {}))                                                    # another section changed
        for out, e, stats in cases:
            with self.assertRaises(fl.FeatureError) as err:
                SM.verify(b, out, e, stats)
            self.assertEqual(str(err.exception), 'verify_failed')

    def test_unsorted_records_fail(self):
        b, s, expect = self.plan([OBJ])
        t = s.text(SM.SEC_COMPLETION)
        doc = json.loads(t)
        recs = doc[SM.SCRIPT][fl.key(SM.SEC_COMPLETION)][SM.INNER][SM.K_RECORDS]
        recs.reverse()
        s.set_text(SM.SEC_COMPLETION, json.dumps(doc, separators=(',', ':')).encode())
        e = copy.deepcopy(expect); e[0].reverse()
        with self.assertRaises(fl.FeatureError):
            SM.verify(b, s.build(), e, {})


class Catalog(unittest.TestCase):
    def test_rules(self):
        self.assertTrue(SMD.TASKS)
        for h, t in SMD.TASKS.items():
            self.assertNotIn(h, SMD.REFUSED)
            self.assertIn(t['type'], (2, 3))
            self.assertGreaterEqual(t['players'], 1)
        for h in (CHOICE, BAD_DRIVER, 0x4e808b50, 0x9e67a8e8, 0x1e92251a, 0xda61120c):
            self.assertIn(h, SMD.REFUSED)
        # every option and parent of the research's choice groups is refused
        import gen_sidemissions_manifest as gen
        for parent, opts in gen.CHOICE_GROUPS.items():
            for h in (parent,) + opts:
                self.assertIn(h, SMD.REFUSED)
        for h in gen.MISSABLES:
            self.assertIn(h, SMD.REFUSED)

    def test_module_is_the_generator_output(self):
        import gen_sidemissions_manifest as gen
        text = (ROOT / 'engine' / 'sidemissionsdata.py').read_text(encoding='utf-8')
        first = text.splitlines()[2]
        n, p = int(first.split(' from ')[1].split()[0]), int(first.split(' saves of ')[1].split()[0])
        self.assertEqual(gen.render(SMD.TASKS, SMD.REFUSED, n, p), text)

    def test_no_manifest_in_repo_root(self):
        self.assertFalse((ROOT / 'all_side_missions_manifest.json').exists())


class AppGate(unittest.TestCase):
    def test_ps5_only(self):
        import app
        b = sample()
        old = app.STATE.get('platform')
        try:
            app.STATE['platform'] = {'source': 'ps5'}
            self.assertIn('sidemissions', [k for k, _ in app.completion_readers(b)])
            for src in ('xbox', 'victory', 'whiplash'):
                app.STATE['platform'] = {'source': src}
                self.assertNotIn('sidemissions', [k for k, _ in app.completion_readers(b)])
                r = app.completion_preview({'file': 'x'}, {'completion': {'sidemissions': {'experimental': True, 'tasks': 'offered'}}})
                self.assertEqual(r['detail'], 'ps5_only')
        finally:
            app.STATE['platform'] = old


# ---------------------------------------------------------------- game-written saves (only on the owner's machine)
SAVES = '/home/helm/projects/gta-6-save/'
REAL = {
    'A0, Chapter 2': SAVES + 'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0000/SARC0000',
    'A2, Chapter 4': SAVES + 'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0002/SARC0002',
    'A6b, Chapter 5': SAVES + 'research_scratch/features/saves/A6b',
    'S5, Chapter 3': SAVES + 'saves/SARC0005',
    'B, Chapter 1': SAVES + 'research_scratch/timestamps/data/20261130-125040/dec/sdimg_SAVEDATASARC0007/SARC0007',
    'VIC, 100%': SAVES + 'research_scratch/megasave/vic100/dec/sdimg_SAVEDATASARC0000/sdimg_SAVEDATASARC0000/SARC0000',
    'D1, End of the Road': SAVES + 'saves/SARC0001',
}


@unittest.skipUnless(any(os.path.exists(p) for p in REAL.values()), 'the game-written saves are not on this machine')
class GameWritten(unittest.TestCase):
    def test_only_the_intended_records_change(self):
        for name, path in REAL.items():
            if not os.path.exists(path):
                continue
            with self.subTest(save=name):
                b = pathlib.Path(path).read_bytes()
                before = SM.read(b)
                offered = {int(x['id'], 16) for x in before['tasks'] if x['state'] == 'offered'}
                out, log = SM.apply(b, {'experimental': True, 'tasks': 'offered'})
                if not offered:
                    self.assertEqual(out, b)
                    continue
                s0, s1 = fl.Save(b), fl.Save(out)
                changed = {i for i, (x, y) in enumerate(zip(s0.secs, s1.secs)) if x != y}
                self.assertLessEqual(changed, {s0.index(x) for x in SM.EDITED})
                r0, a0, d0 = SM._docs(s0)
                r1, a1, d1 = SM._docs(s1)
                old = {SM._id(e[SM.K_ID]): e[SM.K_TYPE] for e in r0}
                new = {SM._id(e[SM.K_ID]): e[SM.K_TYPE] for e in r1}
                self.assertEqual({h: t for h, t in new.items() if h in old}, old)   # nothing old changed
                self.assertEqual(set(new) - set(old), offered)                      # exactly the offered ones added
                self.assertFalse(offered & set(SMD.REFUSED))
                o0 = {SM._id(e[SM.K_AO_ID]): e for e in a0[SM.K_AO]}
                o1 = {SM._id(e[SM.K_AO_ID]): e for e in a1[SM.K_AO]}
                for h, e in o0.items():
                    if h in offered:
                        self.assertEqual(o1[h][SM.K_AO_STATE], 3)
                    else:
                        self.assertEqual(o1[h], e)                                     # withdrawn and others as they were
                after = SM.read(out)
                self.assertEqual(after['count'].get('offered', 0), 0)
                self.assertEqual(after['count']['done'], before['count'].get('done', 0) + len(offered))
                self.assertEqual(fl.Stats(s1.text(fl.STATS)).value(*tasks.COUNTER),
                                 max(before['counter'] or 0, before['records'] + len(offered)))


if __name__ == '__main__':
    unittest.main()
