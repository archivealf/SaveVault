"""levels: the top of the scale (levels.py TOP OF THE SCALE, 1.57.0; blackcat0173 on Discord: after Save Garage edits
both characters stay at low muscle and a lean body however much they train). No game-written save holds the top
strength (Lucia 4, Jason 3) beside a weight above 0: every one holds the body value 16 or 12 there, and Making Gainz
takes Lucia's weight down as it gives her strength 4. Up to 1.56 Save Garage wrote 17 to 19 for Lucia and 13 to 15 for
Jason ("Max all" kept the weight, a weight was taken at any strength, the repair kept it at the top), a body the game
draws low and can't move, since neither level can rise. On small synthetic saves shaped as the game writes the
physique record, the stats and PlayerCharacter's attributes (nothing here comes from a real save)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth
import featurelib as fl
import levels as L
import test_levels_body as TB
import test_levels_look as TL

TOP = {'lucia': 4, 'jason': 3}


def game_bodies(who):
    """The body values a game-written record holds for that character: any weight below the top strength, the weight 0
    at the top."""
    return {4 * s + w for s in range(TOP[who]) for w in range(L.WEIGHT_MAX + 1)} | {4 * TOP[who]}


def counters(b, who, a='weight'):
    st = fl.Stats(synth.sections(b)[fl.STATS])
    return tuple(st.value(k, a, L.OWNER[who]) for k in ('currentlevel', 'numlevelups', 'numleveldowns'))


class GameShapes(unittest.TestCase):
    def assert_game_shape(self, b, who):
        state = TB.state(b, who)
        strength, prog, weight = state[:3]
        self.assertIn(prog, game_bodies(who), (who, state))
        self.assertEqual(prog, 4 * strength + weight)
        self.assertEqual(state[3], weight)                                       # the stats' copy
        self.assertEqual(state[5], weight)                                       # ups - downs
        self.assertEqual(TL.slots(b, who), (L.MUSCLE_LOOK[who][strength], L.WEIGHT_LOOK[weight]))
        self.assertFalse(TB.body(b, who)['needsRepair'], (who, state))

    def test_every_write_stays_in_the_games_range(self):
        """Every strength, weight and repair choice from every starting body: only bodies a game-written save holds."""
        for who in TOP:
            for s0 in range(TOP[who] + 1):
                for w0 in (0, L.WEIGHT_MAX):
                    b = TL.save(strength=(s0, s0) if who == 'lucia' else (0, s0), weight=(w0, w0) if who == 'lucia' else (0, w0))
                    choices = [{'weight': w} for w in range(L.WEIGHT_MAX + 1)]
                    choices += [{'muscle': s} for s in range(TOP[who] + 1)]
                    choices += [{'body': s} for s in range(TOP[who] + 1)]
                    choices += [{'muscle': s, 'weight': w} for s in (TOP[who] - 1, TOP[who]) for w in range(L.WEIGHT_MAX + 1)]
                    for c in choices:
                        out, _ = L.apply(b, {who: c})
                        self.assert_game_shape(out, who)
                    out, _ = L.repair(b)
                    self.assert_game_shape(out, who)

    def test_max_all_drops_the_weight_as_the_story_does(self):
        """Lucia's fifth strength level from Save Garage before Making Gainz, at weight 1 (the owner's own Lucia held 1
        then): written as the mission writes it, 4 and 0, the weight's fall counted as a level-down."""
        b = TL.save(strength=(0, 2), weight=(1, 2))
        out, log = L.apply(b, {'lucia': {'muscle': 4}, 'jason': {'muscle': 3}})
        self.assertEqual(TB.state(out, 'lucia'), (4, 16, 0, 0, 4, 0))
        self.assertEqual(TB.state(out, 'jason'), (3, 12, 0, 0, 3, 0))
        self.assertEqual((TL.slots(out), TL.slots(out, 'jason')), ((100, 40), (100, 40)))
        self.assertEqual(counters(out, 'lucia'), (0, 1, 1))                      # ups 1 kept, downs 0 -> 1
        self.assertEqual(counters(out, 'jason'), (0, 2, 2))
        self.assertEqual(sorted((x['label'], x['from'], x['to']) for x in log),
                         [('Strength level (Jason)', 3, 4), ('Strength level (Lucia)', 1, 5),
                          ('Weight level (Jason)', 3, 1), ('Weight level (Lucia)', 2, 1)])
        self.assertEqual(L.apply(out, {'lucia': {'muscle': 4}, 'jason': {'muscle': 3}}), (out, []))   # again: nothing

    def test_a_weight_at_the_top_is_written_as_the_lowest(self):
        b = TL.save(strength=(4, 3), weight=(0, 0))
        self.assertEqual(L.apply(b, {'lucia': {'weight': 3}, 'jason': {'weight': 2}}), (b, []))
        out, _ = L.apply(b, {'lucia': {'muscle': 3, 'weight': 3}})               # below the top it is taken
        self.assertEqual(TB.state(out, 'lucia'), (3, 15, 3, 3, 3, 3))

    def test_counters_only_grow(self):
        """The game counts every level move up or down; a lower level adds to the downs, never takes from the ups."""
        b = TB.save(strength=(2, 1), weight=(3, 1), ups={('lucia', 'weight'): 3})
        out, _ = L.apply(b, {'lucia': {'weight': 1}, 'jason': {'cardio': 0}})
        self.assertEqual(counters(out, 'lucia'), (1, 3, 2))
        self.assertEqual(counters(out, 'jason', 'cardio'), (0, 1, 1))
        back, _ = L.apply(out, {'lucia': {'weight': 2}})
        self.assertEqual(counters(back, 'lucia'), (2, 4, 2))
        for x, y in zip(counters(b, 'lucia')[1:], counters(back, 'lucia')[1:]):
            self.assertGreaterEqual(y, x)


class Repair(unittest.TestCase):
    def test_a_locked_save_from_an_earlier_version(self):
        """What 1.53 to 1.56 wrote with "Max all" or the repair at the top: consistent copies, the body past the
        scale. Repair body finds it, keeps the weight a level below the top, and changes nothing the second time."""
        b = TL.save(strength=(4, 3), weight=(2, 1))
        self.assertEqual(TB.state(b, 'lucia')[:3], (4, 18, 2))
        lb, jb = TB.body(b), TB.body(b, 'jason')
        self.assertEqual((lb['problems'], jb['problems']), (['top_weight'], ['top_weight']))
        self.assertEqual((lb['pick'], lb['expected'], jb['pick'], jb['expected']), (3, 14, 2, 9))
        self.assertEqual(L.read(b)['repair'], {'lucia': {'body': 3}, 'jason': {'body': 2}})
        out, log = L.repair(b)
        self.assertEqual(TB.state(out, 'lucia'), (3, 14, 2, 2, 3, 2))
        self.assertEqual(TB.state(out, 'jason'), (2, 9, 1, 1, 2, 1))
        self.assertEqual((TL.slots(out), TL.slots(out, 'jason')), ((90, 80), (80, 60)))
        self.assertIn(('Strength level (Lucia)', 5, 4), [(x['label'], x['from'], x['to']) for x in log])
        self.assertIsNone(L.read(out)['repair'])
        self.assertEqual(L.repair(out), (out, []))
        top, _ = L.apply(b, {'lucia': {'body': 4}})                              # the top picked: the story's shape
        self.assertEqual((TB.state(top, 'lucia'), TL.slots(top)), ((4, 16, 0, 0, 4, 0), (100, 40)))

    def test_a_body_value_past_the_scale(self):
        """The body value alone past 4 x the top (the levels below it): both problems, repaired at the record's level."""
        b = TL.save(strength=(3, 2), weight=(1, 0), progress=(17, 13), slots={'lucia': (90, 60), 'jason': (80, 40)})
        self.assertEqual(TB.body(b)['problems'], ['body_value', 'top_weight'])
        self.assertEqual(TB.body(b, 'jason')['problems'], ['body_value', 'top_weight'])
        out, _ = L.repair(b)
        self.assertEqual(TB.state(out, 'lucia')[:3], (3, 13, 1))
        self.assertEqual(TB.state(out, 'jason')[:3], (2, 8, 0))

    def test_game_written_bodies_read_clean(self):
        for strength, weight in (((4, 3), (0, 0)), ((3, 2), (3, 3)), ((2, 1), (3, 2)), ((0, 0), (1, 0))):
            b = TL.save(strength=strength, weight=weight)
            self.assertIsNone(L.read(b)['repair'], (strength, weight))

    def test_jason_above_his_top_with_a_weight(self):
        b = TL.save(strength=(0, 4), weight=(0, 2), progress=(0, 18))
        self.assertEqual(TB.body(b, 'jason')['problems'], ['above_top', 'top_weight'])
        out, _ = L.repair(b)
        self.assertEqual(TB.state(out, 'jason'), (2, 10, 2, 2, 2, 2))


class Page(unittest.TestCase):
    ROOT = pathlib.Path(__file__).resolve().parents[1]
    NEW = ['At the top strength level the weight is set to the lowest, as in the game’s own saves.',
           'At the top strength level the game’s own saves always hold the lowest weight, so a higher one isn’t offered there.',
           'Lower the strength first to choose a higher weight.',
           'Strength is at the top level with a weight above the lowest, a body no save the game wrote holds.',
           'The game can draw such a body as low muscle and low fat, and neither level can rise to move it, so it stays locked.']
    TEMPLATE = 'Suggested: strength level {0}, which keeps the weight and leaves the gym room to raise strength again.'

    def test_the_page_says_it_in_12_languages(self):
        js = (self.ROOT / 'ui' / 'app.js').read_text('utf-8')
        langs = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((self.ROOT / 'ui' / 'i18n').glob('*.json'))}
        self.assertEqual(len(langs), 15)
        self.assertIn(self.TEMPLATE.replace('{0}', '${B.pick + 1}'), js)
        for t in self.NEW + [self.TEMPLATE]:
            if t in self.NEW:
                self.assertIn(t, js)
            self.assertNotIn('—', t)
            for code, d in langs.items():
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn('—', d[t])
                self.assertEqual('{0}' in d[t], '{0}' in t, (code, t))

    def test_the_page_offers_no_weight_at_the_top(self):
        js = (self.ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("atTop && v > 0 ? ' disabled' : ''", js)                  # the Weight buttons
        self.assertIn("B.problems?.includes('top_weight')", js)                   # Repair body names the lock
        self.assertEqual(js.count('ch.weight > 0) delete ch.weight'), 2)          # a strength or repair at the top drops a weight pick


if __name__ == '__main__':
    unittest.main()
