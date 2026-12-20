"""Apply again (engine/reapply.py, GET /api/completion/reapply): a Completion line the save already reads as done is
offered again only when the page's pick for it would still change bytes, and applying that pick twice is idempotent.

Synthetic saves: the stunts line, from a stats section with every stunt done (as an older version wrote it, without the
county rows of pull request #101). The owner's game-written save, when present: every pick on it the 1.45 way (no hoop
map categories, the video games at the counter level, no stunt county rows), then what reapply.check offers, applied,
leaves nothing to offer, and applying it a second time gives the same bytes. The page's picks are checked against
ui/app.js (LINE_PICK), so the engine checks what the button sends."""
import os
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import money
import rangerewards
import reapply
import savedit
import test_stunt_counties as stunts

UI = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js'
REAL = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005'
ACTS = ['races', 'racechallenges', 'shootingranges', 'videogames', 'pool', 'minigolf', 'drones']
NEW_FULL = ('videogames', 'races', 'drones')      # the page's 'full' picks an older version wrote at the counter (#97; 1.49 records)


def stats_save(edits=None):
    """A save of one stats section with every stunt's rows, and the given stunt edits applied."""
    b = synth.container([(money.SEC_STAT, stunts.stats().encode())])
    return savedit.apply(b, {'stats': edits})[0] if edits else b


def apply_again(b, found):
    """b with every pick reapply.check found, as the page sends them: the parts in 'completion', the stunts as their
    stat edits and stuntDiscovery."""
    comp, stats = {}, []
    st_groups, st_opts = [], {}                 # the stunts line and the stunt ticks (#231): one stunt-edits call, as setStunts
    for key, x in found.items():
        if x['part'] == 'stunts':
            st_groups += [g for g in x['choice']['groups'] if g not in st_groups]
            st_opts.update(x['choice'].get('options') or {})
        elif x['part'] in ('robberies', 'fencing', 'activities2', 'collectibles', 'compendium') and x['part'] in comp:
            merged = 'categories' if x['part'] == 'collectibles' else 'groups' if x['part'] == 'compendium' else 'lines'
            comp[x['part']][merged] += x['choice'][merged]
            if x['part'] == 'activities2':
                comp[x['part']]['level'].update(x['choice']['level'])
                comp[x['part']]['unverified_ok'] = comp[x['part']].get('unverified_ok') or x['choice'].get('unverified_ok', False)
        else:
            comp[x['part']] = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
                               for k, v in x['choice'].items()}
    if st_groups:
        stats += savedit.stunt_edits(savedit.section(b, money.SEC_STAT), st_groups, st_opts)
        comp['stuntDiscovery'] = st_groups
    return savedit.apply(b, {'stats': stats, 'completion': comp})[0]


class Stunts(unittest.TestCase):
    def test_done_without_county_rows_is_offered(self):
        old = [e for e in savedit.stunt_edits(stunts.EMPTY, ['jumps', 'base', 'bridges']) if 'county' not in e['label']]
        b = stats_save(old)
        ids, n = reapply.stunts_choice(b)
        self.assertEqual(ids, ['jumps', 'base', 'bridges'])
        self.assertEqual(n, 10)                     # five county rows for the jumps and five for the bridges

    def test_applied_once_it_is_not_offered_again(self):
        b = stats_save(savedit.stunt_edits(stunts.EMPTY, ['jumps', 'base', 'bridges']))
        self.assertEqual(reapply.stunts_choice(b), (['jumps', 'base', 'bridges'], 0))
        self.assertEqual(savedit.stunt_edits(savedit.section(b, money.SEC_STAT), ['jumps', 'base', 'bridges']), [])

    def test_nothing_done_nothing_offered(self):
        self.assertEqual(reapply.stunts_choice(stats_save()), ([], 0))


class Picks(unittest.TestCase):
    def test_picks_match_the_page(self):
        """Each pick is the one the page's Apply again sends (ui/app.js LINE_PICK, pickRob, pickColl, FEAT_ALL)."""
        js = UI.read_text(encoding='utf-8')
        body = re.search(r'const LINE_PICK = \{(.*?)\};', js, re.S).group(1)
        page = {k: v.replace("'", '').replace(' ', '').split(',') for k, v in re.findall(r"(\w+): \[([^\]]*)\]", body)}
        part = {'rob': None, 'coll': 'collectibles', 'feat': None, 'comp': 'compendium', 'act': 'activities2'}
        for key, (p, choice) in reapply.PICKS.items():
            kind, *rest = page[key]
            want = rest[0] if part[kind] is None else part[kind]
            self.assertEqual(p, want, key)
            inner = rest[-1]
            if kind == 'rob':
                self.assertEqual(choice['lines'], [inner], key)
            elif kind == 'coll':
                self.assertEqual(choice['categories'], [inner], key)
            elif kind == 'comp':
                self.assertEqual(choice['groups'], [inner], key)
        for key in reapply.ACTIVITY_LINES:
            self.assertEqual(page[key], ['act', key])
        self.assertIn("hoops: {hoops: 'all', scored: true, county_counters: 'update'}", js)
        self.assertEqual(reapply.PICKS['hoops'][1], {'hoops': 'all', 'scored': True, 'county_counters': 'update'})

    def test_activity_level_follows_the_page(self):
        self.assertEqual(reapply.activity_choice({'key': 'videogames', 'confidence': 'verified'})['level'], {'videogames': 'full'})
        self.assertEqual(reapply.activity_choice({'key': 'pool', 'confidence': 'inferred'})['level'], {'pool': 'counter'})
        self.assertEqual(reapply.activity_choice({'key': 'races', 'confidence': 'experimental'}),
                         {'lines': ['races'], 'level': {'races': 'full'}, 'unverified_ok': True})
        self.assertEqual(reapply.activity_choice({'key': 'races', 'confidence': 'tested'}),      # PS5-tested, 4 Dec 2026
                         {'lines': ['races'], 'level': {'races': 'full'}, 'unverified_ok': False})
        raise_ = {'key': 'shootingranges', 'confidence': 'verified', 'belowGold': 3, 'counter': 42, 'of': 42}
        self.assertIsNone(reapply.choice('shootingranges', [raise_]))     # the page offers Raise to gold instead
        self.assertIsNone(reapply.choice('story'))
        # Bret's decks (#251): the page's counter pick, offered again on a save 1.56.0 left with the Total below 15
        self.assertEqual(reapply.choice('bret', [{'key': 'bret', 'confidence': 'counter_only'}]),
                         ('activities2', {'lines': ['bret'], 'level': {'bret': 'counter'}, 'unverified_ok': True}))


@unittest.skipUnless(os.path.isfile(REAL), 'the owner\'s decrypted save is not on this computer')
class RealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b = open(REAL, 'rb').read()
        ids = ['jumps', 'base', 'bridges']
        st = savedit.stunt_edits(savedit.section(b, money.SEC_STAT), ids)
        # this version's save with the experiments on: the stunt ticks too (#231), as the range rewards
        st_new = savedit.stunt_edits(savedit.section(b, money.SEC_STAT), ids, {'challenges': True, 'basePar': True})

        def everything(old):
            return {'robberies': {'lines': ['bankjobs', 'paydayloans', 'smashngrabs', 'stickups', 'vaults'], 'vaults': 'large'},
                    'fencing': {'lines': ['narcotics', 'jewelry', 'markedbills', 'vehicles'], 'character': 'lucia'},
                    'collectibles': {'categories': ['cards', 'magazines', 'watches'], 'card_items': 'skip', 'watch_items': 'skip'},
                    'activities': {'spots': 'all', 'character': 'lucia'},
                    'hoops': dict({'hoops': 'all', 'scored': True, 'county_counters': 'update'}, **({'map': 'skip', 'shots': 'skip', 'eris': False} if old else {})),
                    'vehicles': {'count': 'min'}, 'challenges': {'categories': 'all'}, 'compendium': {'groups': ['animals', 'weapons']},
                    'activities2': {'lines': ACTS, 'unverified_ok': not old, 'level': {
                        k: 'full' if k == 'shootingranges' or (k in NEW_FULL and not old) else 'counter' for k in ACTS}},
                    'stuntDiscovery': ids, **({} if old else {'rangeRewards': dict(rangerewards.PICK)})}
        cls.new = savedit.apply(b, {'stats': st_new, 'completion': everything(False)})[0]
        cls.old = savedit.apply(b, {'stats': [e for e in st if 'county' not in e['label']], 'completion': everything(True)})[0]

    def test_this_versions_save_has_nothing_to_apply_again(self):
        self.assertEqual(reapply.check(self.new), {})

    def test_an_older_versions_save_is_offered_what_it_misses(self):
        found = reapply.check(self.old)
        # #96, #101, #97, 1.49 records; 1.57.0 the shooting range rewards (gold on every course, none of the rewards)
        # and the stunt ticks of the map (#231: every jump and base jump marked done without them)
        self.assertEqual(set(found), {'hoops', 'stunts', 'videogames', 'races', 'drones', 'rangeRewards', 'stuntTicks'})
        self.assertEqual(found['stuntTicks']['choice'], {'groups': ['jumps', 'base'], 'options': {'challenges': True, 'basePar': True}})
        self.assertEqual(found['rangeRewards']['choice'], rangerewards.PICK)
        for k in ('races', 'drones'):
            self.assertEqual(found[k]['choice'], {'lines': [k], 'level': {k: 'full'}, 'unverified_ok': False})
        self.assertEqual(found['stunts']['choice'], {'groups': ['jumps', 'base', 'bridges']})
        self.assertEqual(found['videogames']['choice']['level'], {'videogames': 'full'})

    def test_applying_again_is_idempotent(self):
        found = reapply.check(self.old)
        once = apply_again(self.old, found)
        self.assertNotEqual(once, self.old)
        self.assertEqual(reapply.check(once), {})
        self.assertEqual(apply_again(once, found), once)                     # the same picks a second time: same bytes


if __name__ == '__main__':
    unittest.main()


class RaceChallengeMedals(unittest.TestCase):
    """1.52.0, issue #117: a save whose race challenges all read gold in the stats while the map's medal ints
    (activities2.RACE_MEDAL_INT) still read silver (Raise to gold before 1.51.0, the counter pick, or the game's own
    medal from before) is offered Apply again at 'full', which raises those ints; afterwards nothing is offered."""
    def save(self, medal=4, int_medal=2):
        import activities2 as A
        import test_activities2_medal_ints as MI
        rows = [('u8', 'highestmedal', c if isinstance(c, str) else c, 'story000', medal) for c, _ in A.RACE_CHALLENGES]
        rows += [('int32', 'numgoldmedals', 'racechallenges', 'story000', 13 if medal >= 4 else 0),
                 ('float', 'totalprogressmade', 'racechallenges', 'story000', 100.0 if medal >= 4 else 0.0)]
        gell = A.RACE_MEDAL_INT['gellhornracewaydragstrip']
        return synth.container([(money.SEC_STAT, synth.stats_section(rows)),
                                (A.SCRIPT_PERSISTENT, MI.persistent([(0x88bf5d7b, 11196), (gell, int_medal)])),
                                (0x3000010d, synth.empty_challenges())])

    def line(self, b):
        import activities2 as A
        return next(x for x in A.read(b)['lines'] if x['key'] == 'racechallenges')

    def test_offered_at_full_and_raises_the_map_medal(self):
        import activities2 as A
        import test_activities2_medal_ints as MI
        b = self.save()
        line = self.line(b)
        self.assertEqual((line['belowGold'], line['confidence']), (0, 'inferred'))
        part, pick = reapply.choice('racechallenges', [line])
        self.assertEqual((part, pick), ('activities2', {'lines': ['racechallenges'], 'level': {'racechallenges': 'full'}, 'unverified_ok': True}))
        self.assertEqual(reapply._changes(b, part, pick), 1)
        out, log = A.apply(b, pick)
        self.assertEqual(MI.ints(out)[A.RACE_MEDAL_INT['gellhornracewaydragstrip']], A.MEDAL_INT_GOLD)
        self.assertEqual([x['what'] for x in log], ['race_medals'])                   # the stats were gold already
        self.assertEqual(reapply._changes(out, *reapply.choice('racechallenges', [self.line(out)])), 0)

    def test_below_gold_keeps_raise_to_gold_and_the_counter_pick(self):
        b = self.save(medal=3)
        c = reapply.choice('racechallenges', [self.line(b)])
        self.assertTrue(c is None or c[1]['level'] == {'racechallenges': 'counter'})

    def test_the_page_keeps_apply_agains_level(self):
        js = UI.read_text(encoding='utf-8')
        self.assertIn("again?.[k]?.choice?.level?.[k] === 'full'", js)
        callers = re.findall(r'= actPick\(lines, cur, [^;]*;', js)
        self.assertEqual(len(callers), 3)
        self.assertTrue(all('again)' in c for c in callers), callers)               # every actPick caller passes it
