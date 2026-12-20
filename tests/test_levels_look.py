"""levels: the look (levels.py THE LOOK, 1.54.0). Small synthetic saves shaped as the game writes the physique record,
the stats and PlayerCharacter's attributes (nothing here comes from a real save). Slots 29 (muscle) and 14 (BodyWeight)
are worked out by the game from the body value: 40, 60, 80, 90, 100 for Lucia's strength 0 to 4, 40, 60, 80, 100 for
Jason's 0 to 3, and 40, 60, 80, 100 for the weight 0 to 3. Every strength or weight write now sets them too, so a save
whose slots an earlier edit left at 40 ("everything low") holds the body the player picked; the repair offers itself
where they differ."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth
import featurelib as fl
import growth
import levels as L
import player
import test_levels_body as TB


def attrs_section(slots):
    """PlayerCharacter with each character's 37 attributes; slots: {who: (slot 29, slot 14)}."""
    players = []
    for who in ('lucia', 'jason'):
        a = [50] * 37
        a[0] = a[30] = 80
        a[L.SLOT_MUSCLE], a[L.SLOT_WEIGHT] = slots[who]
        players.append({'$0xacec22be': {'$data': '0x%08x' % fl.h(who)}, '$0x749dbb9e': {'$content': 'int_array', '$data': a}})
    return json.dumps({fl.CODE: {fl.key(growth.SEC): {'$0xdad204f6': players}}}, separators=(',', ':')).encode()


def save(slots=None, **kw):
    """test_levels_body.save with the attributes; the slots default to the ones the game works out from the body."""
    base = TB.save(**kw)
    secs = synth.sections(base)
    if slots is None:
        ph = json.loads(secs[L.SEC])['$0x24d043f2'][fl.key(L.SEC)]['$0x45a134ec']
        slots = {}
        for who in ('lucia', 'jason'):
            prog = ph[L.RECORD[who]][L.PROGRESS]
            slots[who] = (L.MUSCLE_LOOK[who][min(prog // 4, len(L.MUSCLE_LOOK[who]) - 1)], L.WEIGHT_LOOK[min(prog % 4, 3)])
    return synth.container([(L.SEC, secs[L.SEC]), (fl.STATS, secs[fl.STATS]), (growth.SEC, attrs_section(slots))])


def slots(b, who='lucia'):
    t = synth.sections(b)[growth.SEC]
    for p in json.loads(t)[fl.CODE][fl.key(growth.SEC)]['$0xdad204f6']:
        if p['$0xacec22be']['$data'] == '0x%08x' % fl.h(who):
            a = p['$0x749dbb9e']['$data']
            return a[L.SLOT_MUSCLE], a[L.SLOT_WEIGHT]


def attrs(b, who):
    t = synth.sections(b)[growth.SEC]
    for p in json.loads(t)[fl.CODE][fl.key(growth.SEC)]['$0xdad204f6']:
        if p['$0xacec22be']['$data'] == '0x%08x' % fl.h(who):
            return p['$0x749dbb9e']['$data']


class Look(unittest.TestCase):
    def test_a_game_written_save_reads_clean(self):
        """vitherenegade's gym-session save: Lucia strength 2, weight 3 (11: 80 and 100); Jason 1 and 2 (6: 60, 80)."""
        b = save(strength=(2, 1), weight=(3, 2))
        self.assertEqual((slots(b), slots(b, 'jason')), ((80, 100), (60, 80)))
        r = L.read(b)
        self.assertIsNone(r['repair'])
        lb = r['characters'][0]['body']
        self.assertEqual((lb['look'], lb['problems']), ({'muscle': 80, 'weight': 100}, []))

    def test_the_weight_writes_the_fat_slot(self):
        b = save(strength=(1, 3), weight=(0, 0))
        out, log = L.apply(b, {'lucia': {'weight': 3}})
        self.assertEqual(TB.state(out, 'lucia'), (1, 7, 3, 3, 1, 3))
        self.assertEqual(slots(out), (60, 100))
        self.assertEqual(slots(out, 'jason'), slots(b, 'jason'))
        before, after = attrs(b, 'lucia'), attrs(out, 'lucia')
        self.assertEqual([i for i in range(37) if before[i] != after[i]], [L.SLOT_WEIGHT])   # nothing else in the attributes
        self.assertEqual([x['label'] for x in log], ['Weight level (Lucia)'])
        self.assertEqual(L.apply(out, {'lucia': {'weight': 3}}), (out, []))      # again: nothing
        b = save(strength=(1, 2), weight=(0, 0))
        for w, fat in enumerate(L.WEIGHT_LOOK):
            self.assertEqual(slots(L.apply(b, {'jason': {'weight': w}})[0], 'jason'), (80, fat))

    def test_strength_writes_the_muscle_slot(self):
        b = save(strength=(0, 0), weight=(2, 1))
        for lvl, muscle in enumerate(L.MUSCLE_LOOK['lucia']):                   # the top level: weight 0, fat 40
            out, _ = L.apply(b, {'lucia': {'muscle': lvl}})
            self.assertEqual(slots(out), (muscle, 80 if lvl < 4 else 40))
        for lvl, muscle in enumerate(L.MUSCLE_LOOK['jason']):
            out, _ = L.apply(b, {'jason': {'muscle': lvl}})
            self.assertEqual(slots(out, 'jason'), (muscle, 60 if lvl < 3 else 40))

    def test_cardio_leaves_the_look(self):
        b = save(strength=(2, 1), weight=(3, 2), slots={'lucia': (40, 40), 'jason': (60, 80)})
        out, _ = L.apply(b, {'lucia': {'cardio': 3}})
        self.assertEqual(slots(out), (40, 40))

    def test_everything_low_after_an_older_edit(self):
        """The reports: the body value is right after a 1.53 edit or repair, but the slots still say 40 and 40 from the
        stuck body (strength 4, weight 3, body value 0), so the body looked low whatever weight was picked."""
        b = save(strength=(3, 0), weight=(3, 0), progress=(15, 0), slots={'lucia': (40, 40), 'jason': (40, 40)})
        lb = L.read(b)['characters'][0]['body']
        self.assertEqual((lb['problems'], lb['look']), (['look'], {'muscle': 40, 'weight': 40}))
        self.assertEqual(L.read(b)['repair'], {'lucia': {'body': 3}})
        out, log = L.repair(b)
        self.assertEqual(slots(out), (90, 100))
        self.assertEqual(TB.state(out, 'lucia'), TB.state(b, 'lucia'))           # the levels and the body value as they were
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log],
                         [('Strength level (Lucia)', 4, 4), ('Weight level (Lucia)', 4, 4)])
        self.assertIsNone(L.read(out)['repair'])
        self.assertEqual(L.repair(out), (out, []))
        out2, _ = L.apply(b, {'lucia': {'weight': 3}})                          # the weight already shown: writes the look
        self.assertEqual(slots(out2), (90, 100))

    def test_the_stuck_save(self):
        b = save(strength=(4, 3), weight=(3, 0), progress=(0, 12), slots={'lucia': (40, 40), 'jason': (100, 40)})
        self.assertEqual(TB.body(b)['problems'], ['body_value', 'top_weight', 'look'])
        out, _ = L.apply(b, {'lucia': {'body': 3}})
        self.assertEqual((TB.state(out, 'lucia')[:3], slots(out)), ((3, 15, 3), (90, 100)))
        self.assertEqual(slots(out, 'jason'), (100, 40))

    def test_skills_at_99_in_bodyweight(self):
        """Up to 1.53.1 the Skills edit raised slot 14 too; the game set it back to 40 from the body value."""
        b = save(strength=(2, 0), weight=(0, 0), slots={'lucia': (80, 99), 'jason': (40, 99)})
        self.assertEqual(L.read(b)['repair'], {'lucia': {'body': 2}, 'jason': {'body': 0}})
        out, _ = L.repair(b)
        self.assertEqual((slots(out), slots(out, 'jason')), ((80, 40), (40, 40)))

    def test_jason_above_his_top(self):
        b = save(strength=(0, 4), progress=(0, 16), slots={'lucia': (40, 40), 'jason': (40, 40)})
        out, _ = L.repair(b)
        self.assertEqual((TB.state(out, 'jason')[:2], slots(out, 'jason')), ((3, 12), (100, 40)))

    def test_without_the_attributes(self):
        """A save without PlayerCharacter (or a character missing there): the body is written as in 1.53, no look."""
        b = TB.save(strength=(1, 0), weight=(0, 0))
        self.assertIsNone(TB.body(b)['look'])
        out, _ = L.apply(b, {'lucia': {'weight': 2}})
        self.assertEqual(TB.state(out, 'lucia')[:3], (1, 6, 2))


class Page(unittest.TestCase):
    ROOT = pathlib.Path(__file__).resolve().parents[1]
    NEW = ['Choosing a level writes it with strength, the body value and the body fat and muscle values the game works out from them, so every copy agrees.',
           'The game still moves the weight up or down over time, from what they eat and how much they train.',
           'The body fat and muscle values don’t match the strength and weight levels, most likely after an earlier edit, so the body can look low whatever the levels say.']

    def test_the_page_says_it_in_12_languages(self):
        js = (self.ROOT / 'ui' / 'app.js').read_text('utf-8')
        langs = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((self.ROOT / 'ui' / 'i18n').glob('*.json'))}
        self.assertEqual(len(langs), 15)
        for t in self.NEW:
            self.assertIn(t, js)
            self.assertNotIn('—', t)
            for code, d in langs.items():
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn('—', d[t])
        self.assertIn("!c.body?.needsRepair", js)          # the weight shown is still written where the look is off


class SkillsLeaveTheBody(unittest.TestCase):
    def test_bodyweight_is_not_a_skill(self):
        self.assertNotIn(L.SLOT_WEIGHT, player.SKILL_SLOTS)
        self.assertNotIn(L.SLOT_MUSCLE, player.SKILL_SLOTS)
        for slot in (L.SLOT_WEIGHT, L.SLOT_MUSCLE):
            self.assertEqual(player.attribute_rule(b'', ('$data', slot)), player.CAPACITY_SET)


if __name__ == '__main__':
    unittest.main()
