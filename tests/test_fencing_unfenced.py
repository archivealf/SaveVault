"""fencing: a car sold at Pay 'n' Spray counts towards soldvehicles for story000 and the character but for no fence
contact (issue #112), so the VEHICLES FENCED line of an unedited save must not read as set without its items; the
other three categories still need the contacts to add up exactly."""
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import checklist
import fencing

ST = 'story000'
LME = 'lifetimemoneyearned'
REAL = ['/home/helm/projects/gta-6-save/saves/SARC0005',
        '/home/helm/projects/gta-6-save/research_scratch/discord_saves/outfit_issue/SARC0000']


def save(sold):
    """sold: {category qualifier: {owner: dollars}}; every other owner row is 0."""
    owners = [ST, 'charlucia', 'charjason'] + list(fencing.FENCES)
    rows = []
    for q, _, _ in fencing.LINES.values():
        rows += [('int64', LME, q, o, sold.get(q, {}).get(o, 0)) for o in owners]
        rows.append(('float', 'totalprogressmade', q, ST, 0.0))
    rows += [('int64', LME, 'soldfence', o, 0) for o in owners]
    rows += [('int64', LME, 0, o, 0) for o in (ST, 'charlucia', 'charjason')]
    rows += [('int32', 'fenced', 'vehicle', o, 0) for o in [ST] + list(fencing.FENCES)]
    rows.append(('float', 'totalprogressmade', 0, ST, 0.0))
    return synth.container([(synth.fl.STATS, synth.stats_section(rows)), (0x3000010d, synth.empty_challenges())])


def line(b, key):
    return next(x for x in fencing.read(b)['lines'] if x['key'] == key)


# issue #112's unedited autosave: 9 cars / $78,775 sold at Pay 'n' Spray, credited to no contact
PNS = {'soldvehicles': {ST: 287010, 'charlucia': 154240, 'charjason': 132770, 'randy': 178195, 'moses': 30040}}


class PayNSpray(unittest.TestCase):
    def test_vehicles_sold_outside_the_fences_agree(self):
        x = line(save(PNS), 'vehicles')
        self.assertTrue(x['charactersConsistent'])
        self.assertTrue(x['fencesConsistent'])
        self.assertEqual(x['notByFence'], 78775)

    def test_checklist_line_is_not_flagged(self):
        b = save(PNS)
        r = checklist.read(b, parts={'fencing': fencing.read(b)})
        ln = next(x for x in r['lines'] if x['key'] == 'vehiclesfenced')
        self.assertTrue(ln['itemsAgree'])
        self.assertNotIn('vehiclesfenced', r['items']['disagree'])
        self.assertEqual(ln['itemsDetail'], {'byCharacter': True, 'byFence': True, 'notByFence': 78775})

    def test_fences_above_the_total_still_disagree(self):
        bad = {'soldvehicles': dict(PNS['soldvehicles'], randy=300000)}
        self.assertFalse(line(save(bad), 'vehicles')['fencesConsistent'])

    def test_other_categories_still_need_every_dollar_at_a_fence(self):
        drugs = {'solddrugs': {ST: 70180, 'charlucia': 43460, 'charjason': 26720, 'tyrone': 46800}}
        x = line(save(drugs), 'narcotics')
        self.assertFalse(x['fencesConsistent'])
        self.assertEqual(x['notByFence'], 23380)
        drugs['solddrugs']['yasmani'] = 23380
        self.assertTrue(line(save(drugs), 'narcotics')['fencesConsistent'])

    def test_counter_only_edit_still_disagrees(self):
        x = line(save({'soldvehicles': {ST: 200000}}), 'vehicles')     # story000 set, no character behind it
        self.assertFalse(x['charactersConsistent'])

    @unittest.skipUnless(any(os.path.exists(p) for p in REAL), 'no game-written save with Pay \'n\' Spray sales here')
    def test_game_written_saves_agree(self):
        for p in REAL:
            if os.path.exists(p):
                with open(p, 'rb') as f:
                    for x in fencing.read(f.read())['lines']:
                        self.assertTrue(x['charactersConsistent'] and x['fencesConsistent'], (p, x['key']))


if __name__ == '__main__':
    unittest.main()
