"""levels: the body (levels.py THE BODY, BODY STUCK, 1.53.0). On small synthetic saves shaped as the game writes the
physique record and the stats (nothing here comes from a real save): the body value $0x98a91935 is 4 x strength +
weight (0 to 3), the weight sits in $0x1f03ac22 and the stats 'weight' rows, and every strength or weight write leaves
all the copies agreeing, as in a game-written save. The game moves the body value by steps and never works it out
again from the levels, so a body value an edit left apart from the levels stays stuck (a player's save: strength 4 and
weight 3, both at the top, with the body value 0). "Repair body after an edit" ('body' in the choice) writes the body
back at a strength the user picks."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth
import featurelib as fl
import levels as L


def save(strength=(0, 0), weight=(0, 0), progress=None, with_weight=True, stat_weight=None, ups=None, points=(0, 0),
         weight_points=(0, 0), stat_strength=None):
    progress = progress or tuple(4 * s + w for s, w in zip(strength, weight))
    stat_weight = stat_weight or weight
    stat_strength = stat_strength or strength
    recs = {}
    for i, who in enumerate(('lucia', 'jason')):
        r = {'$0xcd1245e5': 120274932, L.PROGRESS: progress[i]}
        if with_weight:
            r[L.WEIGHT_LEVEL], r[L.WEIGHT_POINTS] = weight[i], weight_points[i]
        r.update({'$0xd8540c1f': -22.0, L.LEVEL['muscle']: strength[i], L.POINTS['muscle']: points[i],
                  '$0x9e5680ec': 2, L.LEVEL['cardio']: 1, L.POINTS['cardio']: 38, '$0x62d12a89': 1,
                  L.LEVEL['focus']: 0, L.POINTS['focus']: 0, '$0x119dc4e7': 1568049065})
        recs[L.RECORD[who]] = r
    phys = json.dumps({'$0x24d043f2': {fl.key(L.SEC): {'$0x45a134ec': recs}}}, separators=(',', ':')).encode()
    rows = []
    for i, who in enumerate(('lucia', 'jason')):
        o = L.OWNER[who]
        for a, v in (('muscle', stat_strength[i]), ('cardio', 1), ('focus', 0)) + ((('weight', stat_weight[i]),) if with_weight else ()):
            u = (ups or {}).get((who, a), v)
            rows += [('int32', 'currentlevel', a, o, v), ('int32', 'numlevelups', a, o, u), ('int32', 'numleveldowns', a, o, u - v)]
    return synth.container([(L.SEC, phys), (fl.STATS, synth.stats_section(rows))])


def state(b, who):
    """(strength level, body value, record weight, stats weight, stats strength, ups - downs of the weight)."""
    _, ph, st = L._load(b)
    w, o = ph[who]['weight'], L.OWNER[who]
    return (ph[who]['muscle']['level'][1], ph[who]['muscle']['progress'][1], w and w['level'][1],
            st.value('currentlevel', 'weight', o), st.value('currentlevel', 'muscle', o),
            w and st.value('numlevelups', 'weight', o) - st.value('numleveldowns', 'weight', o))


def body(b, who='lucia'):
    return next(c for c in L.read(b)['characters'] if c['key'] == who)['body']


def record(b, who):
    return json.loads(synth.sections(b)[L.SEC])['$0x24d043f2'][fl.key(L.SEC)]['$0x45a134ec'][L.RECORD[who]]


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)


class Body(unittest.TestCase):
    def test_read_a_game_written_body(self):
        r = L.read(save(strength=(2, 1), weight=(3, 2)))                         # a player's gym-session save
        self.assertTrue(r['weightOffered'])
        self.assertEqual(r['weightMax'], 3)
        self.assertIsNone(r['repair'])
        lb, jb = (c['body'] for c in r['characters'])
        self.assertEqual((lb['value'], lb['weight'], lb['pick'], lb['expected'], lb['problems']), (11, 3, 2, 11, []))
        self.assertEqual((jb['value'], jb['expected'], jb['needsRepair']), (6, 6, False))
        self.assertFalse(r['characters'][0]['weight']['outOfRange'])

    def test_a_strength_level_up_as_the_game_writes_it(self):
        """The gym session (strength 1 to 2 at weight 3): the body value 7 to 11, the sessions counter back to 0."""
        b = save(strength=(1, 0), weight=(3, 0))
        out, log = L.apply(b, {'lucia': {'muscle': 2}})
        self.assertEqual(state(out, 'lucia'), (2, 11, 3, 3, 2, 3))
        before, after = record(b, 'lucia'), record(out, 'lucia')
        self.assertEqual({k for k in before if before[k] != after[k]}, {L.LEVEL['muscle'], L.PROGRESS, L.METER['muscle']})
        self.assertEqual(after[L.METER['muscle']], 0)
        self.assertEqual(record(out, 'jason'), record(b, 'jason'))
        st0, st1 = fl.Stats(synth.sections(b)[fl.STATS]), fl.Stats(synth.sections(out)[fl.STATS])
        for base in ('numlevelups', 'numleveldowns'):                             # the game's strength counters stay
            self.assertEqual(st1.value(base, 'muscle', 'charlucia'), st0.value(base, 'muscle', 'charlucia'))
        self.assertEqual([x['label'] for x in log], ['Strength level (Lucia)'])
        self.assertEqual(L.apply(out, {'lucia': {'muscle': 2}}), (out, []))       # again: nothing

    def test_cardio_moves_its_own_counter(self):
        out, _ = L.apply(save(), {'jason': {'cardio': 2}})
        self.assertEqual((record(out, 'jason')[L.METER['cardio']], record(out, 'jason')[L.METER['muscle']]), (0, 2))

    def test_choose_the_weight(self):
        b = save(strength=(1, 2))
        out, log = L.apply(b, {'jason': {'weight': 2}})
        self.assertEqual(state(out, 'jason'), (2, 10, 2, 2, 2, 2))
        self.assertEqual(state(out, 'lucia'), state(b, 'lucia'))
        self.assertEqual([x['label'] for x in log], ['Weight level (Jason)'])
        self.assertEqual(L.apply(out, {'jason': {'weight': 2}}), (out, []))
        out2, _ = L.apply(b, {'lucia': {'muscle': 3, 'weight': 3}})
        self.assertEqual(state(out2, 'lucia'), (3, 15, 3, 3, 3, 3))
        self.assertEqual(code(lambda: L.apply(b, {'lucia': {'weight': 4}})), 'out_of_range')
        self.assertEqual(code(lambda: L.apply(b, {'lucia': {'weight': True}})), 'bad_request')

    def test_withdrawn_switch(self):
        L.WEIGHT_OFFERED = False
        try:
            self.assertEqual(code(lambda: L.apply(save(), {'lucia': {'weight': 1}})), 'weight_withdrawn')
        finally:
            L.WEIGHT_OFFERED = True

    def test_the_stuck_save(self):
        """A player's save: strength 4 and weight 3, both at the top, the body value 0. The game can't add to either
        level, and it never works the body value out again, so the body stays at 0. The repair keeps the weight one
        strength level below the top (TOP OF THE SCALE: no game-written save holds the top strength with a weight)."""
        b = save(strength=(4, 3), weight=(3, 0), progress=(0, 12))
        self.assertEqual(body(b)['problems'], ['body_value', 'top_weight'])
        self.assertEqual(L.read(b)['repair'], {'lucia': {'body': 3}})
        out, log = L.repair(b)
        self.assertEqual(state(out, 'lucia'), (3, 15, 3, 3, 3, 3))               # the player's own weight kept
        top, _ = L.apply(b, {'lucia': {'body': 4}})                                # at the top: the story's shape
        self.assertEqual(state(top, 'lucia'), (4, 16, 0, 0, 4, 0))
        self.assertEqual(state(out, 'jason'), state(b, 'jason'))
        self.assertIsNone(L.read(out)['repair'])
        self.assertEqual(L.repair(out), (out, []))                                # again: nothing
        low, _ = L.apply(b, {'lucia': {'body': 2}})                                # room for the gym again
        self.assertEqual(state(low, 'lucia'), (2, 11, 3, 3, 2, 3))

    def test_the_1520_weight_edit_on_a_stuck_body(self):
        """1.52.0 wrote the weight into the body value's own strength part: on the stuck save, 0 + weight. Now the
        record's strength counts, and at the top strength the weight written is 0 (TOP OF THE SCALE)."""
        out, _ = L.apply(save(strength=(4, 0), weight=(3, 0), progress=(0, 0)), {'lucia': {'weight': 1}})
        self.assertEqual(state(out, 'lucia'), (4, 16, 0, 0, 4, 0))
        out, _ = L.apply(save(strength=(3, 0), weight=(3, 0), progress=(0, 0)), {'lucia': {'weight': 1}})
        self.assertEqual(state(out, 'lucia'), (3, 13, 1, 1, 3, 1))

    def test_an_older_strength_edit(self):
        """Up to 1.51.0 a strength edit wrote 4 x strength over a weight the game had given: thin, weight still 2."""
        b = save(strength=(4, 0), weight=(2, 0), progress=(16, 0))
        self.assertEqual(body(b)['problems'], ['body_value', 'top_weight'])
        out, log = L.repair(b)
        self.assertEqual(state(out, 'lucia'), (3, 14, 2, 2, 3, 2))               # the weight kept, a level below the top
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log],
                         [('Strength level (Lucia)', 5, 4), ('Weight level (Lucia)', 3, 3)])

    def test_a_1521_strength_edit(self):
        """1.52.1 counted 3 as out of range: 4 x 4 + 1 in the body value, 3 left in the record and the stats."""
        b = save(strength=(4, 2), weight=(3, 0), progress=(17, 8))
        self.assertEqual(body(b)['problems'], ['body_value', 'top_weight'])
        out, _ = L.repair(b)
        self.assertEqual(state(out, 'lucia'), (3, 15, 3, 3, 3, 3))

    def test_a_weight_no_game_writes(self):
        b = save(strength=(1, 0), weight=(5, 0), progress=(9, 0))
        self.assertEqual(body(b)['problems'], ['weight_range'])
        out, log = L.repair(b)
        self.assertEqual(state(out, 'lucia'), (1, 7, 3, 3, 1, 3))
        self.assertIn(('Weight level (Lucia)', 6, 4), [(x['label'], x['from'], x['to']) for x in log])

    def test_repair_at_a_lower_strength(self):
        b = save(strength=(4, 0), weight=(1, 0), progress=(16, 0))
        out, log = L.apply(b, {'lucia': {'body': 2}})
        self.assertEqual(state(out, 'lucia'), (2, 9, 1, 1, 2, 1))
        self.assertEqual(L.apply(out, {'lucia': {'body': 2}}), (out, []))
        self.assertEqual(L.apply(b, {'lucia': {'body': 2, 'muscle': 2}})[0], out)
        self.assertEqual(code(lambda: L.apply(b, {'lucia': {'body': 2, 'muscle': 3}})), 'bad_request')
        self.assertEqual(code(lambda: L.apply(b, {'jason': {'body': 4}})), 'out_of_range')   # Jason tops at 3

    def test_jason_above_his_top(self):
        b = save(strength=(0, 4), progress=(0, 16))
        self.assertEqual(body(b, 'jason')['problems'], ['above_top'])
        self.assertEqual(L.read(b)['repair'], {'jason': {'body': 3}})
        out, _ = L.repair(b)
        self.assertEqual(state(out, 'jason'), (3, 12, 0, 0, 3, 0))

    def test_weight_copies_and_points(self):
        b = save(strength=(2, 1), weight=(0, 0), stat_weight=(1, 0), points=(0, 5), weight_points=(3, 0),
                 ups={('lucia', 'weight'): 2})
        self.assertEqual(body(b)['problems'], ['weight_copies', 'points'])
        self.assertEqual(body(b, 'jason')['problems'], ['points'])
        out, _ = L.repair(b)
        self.assertEqual(state(out, 'lucia'), (2, 8, 0, 0, 2, 0))
        self.assertEqual((record(out, 'lucia')[L.WEIGHT_POINTS], record(out, 'jason')[L.POINTS['muscle']]), (0, 0))
        self.assertIsNone(L.read(out)['repair'])

    def test_stats_strength_copy(self):
        """A stats strength that differs from the record's is in game-written saves too: not a problem on its own, but a
        strength write sets it."""
        b = save(strength=(1, 0), stat_strength=(3, 0))
        self.assertFalse(body(b)['needsRepair'])
        out, _ = L.apply(b, {'lucia': {'body': 1}})
        self.assertEqual(state(out, 'lucia')[4], 1)

    def test_nothing_to_repair(self):
        for b in (save(), save(strength=(4, 3)), save(strength=(3, 2), weight=(1, 1)), save(strength=(2, 1), weight=(3, 2))):
            self.assertEqual(L.repair(b), (b, []))
            self.assertEqual(L.apply(b, {'lucia': {'body': body(b)['pick']}}), (b, []))

    def test_a_save_without_the_weight(self):
        b = save(with_weight=False, progress=(1, 0))
        self.assertIsNone(body(b))
        self.assertEqual(code(lambda: L.apply(b, {'lucia': {'body': 1}})), 'levels_layout')
        self.assertEqual(code(lambda: L.apply(b, {'lucia': {'weight': 1}})), 'levels_layout')
        out, _ = L.apply(b, {'lucia': {'muscle': 2}})                              # strength as before: 4 x the level
        self.assertEqual(state(out, 'lucia')[:2], (2, 8))
        self.assertEqual(L.apply(b, {'lucia': {'muscle': 0}}), (b, []))            # 1 at level 0 stays, as before


if __name__ == '__main__':
    unittest.main()
