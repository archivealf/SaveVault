"""checklist: each line says whether the item data behind it agrees (itemsAgree), from the module parts /api/completion
already reads; a line set without its items reads false, a line no reader can check reads null."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import checklist
import featurelib as fl

ST = 'story000'


def save(pct=None, counters=None):
    pct, counters = pct or {}, counters or {}
    rows = [('float', 'totalprogressmade', ln['qual'], ST, pct.get(ln['key'], 0.0)) for ln in checklist.LINES]
    rows += [('float', 'totalprogressmade', 0, ST, 0.0)]
    done = set()
    for ln in checklist.LINES:
        if ln['counter'] and ln['counter'] not in done:
            done.add(ln['counter'])
            b, q, o = ln['counter']
            rows.append(('int32', b, q, o, counters.get(ln['key'], 0)))
    return synth.container([(fl.STATS, synth.stats_section(rows))])


def parts(**over):
    """Module results as the readers return them (only the fields the checks read), all in agreement."""
    rob = [{'key': k, 'value': 0, 'typesMin': 0, 'typesMax': 0, 'locationsConsistent': True, 'itemsAgree': True}
           for k in ('bankjobs', 'paydayloans', 'smashngrabs', 'stickups', 'vaults', 'convenience')]
    act = [{'key': k, 'counter': 0, 'done': 0, 'consistent': True}
           for k in ('videogames', 'races', 'racechallenges', 'shootingranges', 'pool', 'minigolf', 'drones')]
    act.append({'key': 'bret', 'counter': 0, 'done': 0, 'animalsSold': 0, 'consistent': True})
    p = {'story': 0,
         'tasks': {'counter': {'value': 0, 'records': 0, 'consistent': True}},
         'gangs': {'sectionsInSync': True, 'allGangs': {'countersMatchLocations': True},
                   'gangs': [{'countersMatchLocations': True}], 'locations': []},
         'robberies': {'lines': rob},
         'fencing': {'lines': [{'key': k, 'charactersConsistent': True, 'fencesConsistent': True}
                               for k in ('narcotics', 'jewelry', 'markedbills', 'vehicles')]},
         'collectibles': {'categories': [{'key': 'kenton', 'counter': 0, 'treasures': {'found': 0, 'returned': 0},
                                          'doubloonPickupsOcio': {'doubloons': 0}},
                                         {'key': 'underwater', 'family146Found': 0}],
                          'lines': {'magazines': {'identifiedFound': 0}, 'styles': {'identifiedFound': 0}},
                          'tables': {'unidentifiedFound': 0}},
         'activities': {'meditation': {'done': 0, 'counters': {'unique': 0, 'consistent': True}}},
         'activities2': {'lines': act},
         'hoops': {'scored': 0, 'counters': {'scored': {'all': 0, 'consistent': True}}},
         'stunts': {'uniqueTotal': 0, 'groups': [{'done': 0}]},
         'challenges': {'done': 0, 'counter': {'value': 0, 'consistent': True}, 'categories': [{'consistent': True}]},
         'vehicles': {'pagesConsistent': True, 'pages': []},
         'compendium': {'counters': {g: {'studied': 0, 'standard': 0, 'listedCounting': 0, 'listed': 0, 'consistent': True}
                                     for g in ('animals', 'weapons')}}}
    p.update(over)
    return p


def lines(r):
    return {x['key']: x for x in r['lines']}


class ItemsAgree(unittest.TestCase):
    def test_everything_in_step(self):
        r = checklist.read(save(), parts=parts())
        ln = lines(r)
        no_reader = {'cardsets', 'waink', 'flamingos_or_playlists_1', 'flamingos_or_playlists_2'}
        self.assertEqual(set(r['items']['unknown']), no_reader)
        self.assertEqual(r['items']['disagree'], [])
        self.assertEqual(r['items']['agree'], len(checklist.LINES) - len(no_reader))
        self.assertEqual((ln['bankjobs']['itemsAgree'], ln['bankjobs']['itemsSource']), (True, 'robberies'))
        self.assertEqual(ln['story']['itemsSource'], 'tasks')
        self.assertIsNone(ln['cardsets']['itemsAgree'])

    def test_lines_set_without_their_items(self):
        p = parts()
        p['robberies']['lines'][0].update(value=22, typesMin=2, typesMax=2, itemsAgree=False)
        p['stunts'] = {'uniqueTotal': 397, 'groups': [{'done': 34}]}
        bret = next(x for x in p['activities2']['lines'] if x['key'] == 'bret')
        bret.update(done=15, animalsSold=7)                              # 15 decks need 45 animals sold to Bret
        p['collectibles']['categories'][0].update(counter=6)              # 6 Kenton sets with no treasure found
        r = checklist.read(save(pct={'underwater': 100.0}), parts=p)      # 33 / 33 with no discovery found
        self.assertEqual(sorted(r['items']['disagree']), ['bankjobs', 'bret', 'kenton', 'stunts', 'underwater'])
        ln = lines(r)
        self.assertEqual(ln['bankjobs']['itemsDetail']['typesMin'], 2)
        self.assertEqual(ln['stunts']['itemsDetail'], {'counter': 397, 'completed': 34})

    def test_completed_kenton_sets_are_backed_by_their_items(self):
        p = parts()
        p['collectibles']['categories'][0].update(counter=6, treasures={'found': 30, 'returned': 30},
                                                  doubloonPickupsOcio={'doubloons': 10})
        self.assertTrue(lines(checklist.read(save(), parts=p))['kenton']['itemsAgree'])

    def test_optional_counter_may_lag_but_not_lead(self):
        lag = parts(tasks={'counter': {'value': 0, 'records': 1, 'consistent': False}})    # the game recounts later
        self.assertTrue(lines(checklist.read(save(), parts=lag))['optionaltasks']['itemsAgree'])
        lead = parts(tasks={'counter': {'value': 97, 'records': 94, 'consistent': False}})
        self.assertFalse(lines(checklist.read(save(), parts=lead))['optionaltasks']['itemsAgree'])

    def test_story_percentage_from_records(self):
        ok = checklist.read(save(pct={'story': 17.82}), parts=parts(story=18))
        self.assertTrue(lines(ok)['story']['itemsAgree'])
        bad = checklist.read(save(pct={'story': 100.0}), parts=parts(story=18))
        self.assertFalse(lines(bad)['story']['itemsAgree'])

    def test_a_part_that_failed_cannot_tell(self):
        r = checklist.read(save(), parts=parts(gangs=None, robberies=None))
        ln = lines(r)
        for k in ('gangs', 'bankjobs', 'vaults'):
            self.assertIsNone(ln[k]['itemsAgree'], k)

    def test_items_off(self):
        r = checklist.read(save(), items=False)
        self.assertNotIn('items', r)
        self.assertNotIn('itemsAgree', r['lines'][0])


if __name__ == '__main__':
    unittest.main()
