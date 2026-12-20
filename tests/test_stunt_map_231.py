"""Stunt jumps done in Save Garage but not on the game's map (GitHub #231, obossip-pixel, PS5, 1.56.0).

The map's card for a stunt jump is its challenge with a tick box (then Top Speed and the distance record), for a base
jump Par Time Beaten. Mark all done wrote completionstate 1, what the game writes for a jump landed without its
challenge, so Progress > Stunts read every jump done while each card's box stayed empty. The game ticks it with
completionstate 3, the 'challenges' / 'basePar' options of savedit.stunt_edits, which 1.57.0 puts on the page as the
experiment "Stunt challenges on the map", with Apply again (reapply.py 'stuntTicks') for a save an editor marked done
without the tick. The jump's rows in the stats are its only per-jump record (the real-save checks below).
"""
import json
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import completiondata as cd
import featurelib as fl
import money
import reapply
import savedit
import test_stunt_counties as stunts

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')
ST = 'story000'
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves'
PLAYER = '/home/helm/projects/gta-6-save/saves'
GAME_WRITTEN = ('A0', 'A1', 'A2', 'A3', 'A4', 'A5', 'A6a', 'A6b', 'B7a', 'B7b')
ALL_JUMPS = ['jumps', 'base', 'bridges']
PICK = {'groups': ['jumps', 'base'], 'options': {'challenges': True, 'basePar': True}}


def stats_save(edits=None):
    b = synth.container([(money.SEC_STAT, stunts.stats().encode())])
    return savedit.apply(b, {'stats': edits})[0] if edits else b


def played_save():
    """Every stunt done in the game without its challenge: state 1, with a best run (as each game-written done stunt)."""
    rows = []
    for h in cd.STUNT_JUMPS + cd.BASE_JUMPS + cd.BRIDGES_AND_KNIFE_FLIGHTS:
        rows += [('bool', 'found', h, ST, True), ('int32', 'completionstate', h, ST, 1), ('int32', 'numtimescompleted', h, ST, 1)]
        rows += [('float', f, h, ST, 12.5) for f in stunts.BEST_RUN]
        if h in cd.BASE_JUMPS:
            rows.append(('bool', 'partimecompleted', h, ST, False))
    return synth.container([(money.SEC_STAT, synth.stats_section(rows))])


def groups(b):
    return {g['id']: g for g in savedit.stunts(savedit.section(b, money.SEC_STAT))['groups']}


def value(b, base, qual):
    return savedit._stunt_index(savedit.section(b, money.SEC_STAT))(base, qual)['value']


OLD_WRITE = stats_save(savedit.stunt_edits(stunts.EMPTY, ALL_JUMPS))       # what 1.56.0's Mark every stunt done wrote


class Reads(unittest.TestCase):
    def test_tick_option_and_marked_unticked(self):
        g = groups(OLD_WRITE)
        self.assertEqual({k: g[k]['extraOption'] for k in g}, {'jumps': 'challenges', 'base': 'basePar', 'bridges': None})
        self.assertEqual({k: (g[k]['done'], g[k]['doneExtra'], g[k]['markedUnticked']) for k in g},
                         {'jumps': (130, 0, 130), 'base': (25, 0, 25), 'bridges': (242, 0, 0)})

    def test_played_stunts_are_not_marked(self):
        g = groups(played_save())
        self.assertEqual({k: g[k]['markedUnticked'] for k in g}, {'jumps': 0, 'base': 0, 'bridges': 0})
        self.assertEqual(g['jumps']['done'], 130)

    def test_nothing_done(self):
        g = groups(stats_save())
        self.assertEqual({k: g[k]['markedUnticked'] for k in g}, {'jumps': 0, 'base': 0, 'bridges': 0})


class Ticks(unittest.TestCase):
    """The tick written the way the game writes it: completionstate 3 and the counters, nothing made up."""
    def test_written_as_the_game_does(self):
        edits = savedit.stunt_edits(savedit.section(OLD_WRITE, money.SEC_STAT), PICK['groups'], PICK['options'])
        b = savedit.apply(OLD_WRITE, {'stats': edits})[0]
        g = groups(b)
        self.assertEqual((g['jumps']['doneExtra'], g['base']['doneExtra'], g['bridges']['doneExtra']), (130, 25, 0))
        self.assertEqual(value(b, 'stuntjumpchallengescompleted', 'stuntjumps'), 130)
        self.assertEqual(value(b, 'partimescompleted', 'basejumps'), 25)
        self.assertTrue(all(value(b, 'partimecompleted', h) is True for h in cd.BASE_JUMPS))
        self.assertTrue(all(value(b, 'completionstate', h) == 1 for h in cd.BRIDGES_AND_KNIFE_FLIGHTS))
        run = {fl.h(f) for f in stunts.BEST_RUN}
        self.assertFalse([e for e in edits if savedit.stat_rows(stunts.EMPTY)[1]['base'][e['base']] in run])
        self.assertTrue(all(value(b, f, h) == 0 for f in stunts.BEST_RUN for h in cd.STUNT_JUMPS[:5]))

    def test_tick_alone_marks_done_too(self):
        edits = savedit.stunt_edits(stunts.EMPTY, ['jumps'], {'challenges': True})
        b = stats_save(edits)
        g = groups(b)
        self.assertEqual((g['jumps']['done'], g['jumps']['doneExtra']), (130, 130))
        self.assertEqual(value(b, 'uniquestuntscompleted', 'stuntjumps'), 130)


class ApplyAgain(unittest.TestCase):
    """A save 1.56.0 marked: offered the ticks under 'stuntTicks'; once applied, nothing more, the same bytes again."""
    def test_offered_then_not(self):
        found = reapply.check(OLD_WRITE)
        self.assertEqual(found['stuntTicks']['part'], 'stunts')
        self.assertEqual(found['stuntTicks']['choice'], PICK)
        self.assertGreater(found['stuntTicks']['changes'], 155)
        sec = savedit.section(OLD_WRITE, money.SEC_STAT)
        out = savedit.apply(OLD_WRITE, {'stats': savedit.stunt_edits(sec, PICK['groups'], PICK['options'])})[0]
        self.assertNotIn('stuntTicks', reapply.check(out))
        self.assertEqual(savedit.stunt_edits(savedit.section(out, money.SEC_STAT), PICK['groups'], PICK['options']), [])

    def test_not_offered_for_the_players_own_jumps(self):
        self.assertNotIn('stuntTicks', reapply.check(played_save()))     # landed in the game without the challenge
        self.assertNotIn('stuntTicks', reapply.check(stats_save()))      # nothing done

    def test_only_types_all_done(self):
        some = [e for e in savedit.stunt_edits(stunts.EMPTY, ['jumps'])
                if e['qual'] != savedit.stat_rows(stunts.EMPTY)[1]['qual'].index(cd.STUNT_JUMPS[0])]
        b = stats_save(some)
        self.assertEqual(groups(b)['jumps']['done'], 129)
        self.assertNotIn('stuntTicks', reapply.check(b))

    def test_one_type(self):
        b = stats_save(savedit.stunt_edits(stunts.EMPTY, ['base']))
        self.assertEqual(reapply.check(b)['stuntTicks']['choice'], {'groups': ['base'], 'options': {'basePar': True}})


def _load(p):
    ents, secs, *_ = money._load(open(p, 'rb').read())
    return {e[0]: s for e, s in zip(ents, secs)}


@unittest.skipUnless(os.path.isdir(SAVES), "the development machine's saves are not here")
class RealSaves(unittest.TestCase):
    """The evidence in savedit's THE MAP note, on the owner's game-written saves (playthroughs A and B)."""
    def test_the_stats_are_the_jumps_only_record(self):
        hexes = [b'%08x' % h for h in cd.STUNT_JUMPS]
        decs = [str(h).encode() for h in cd.STUNT_JUMPS] + [str(h - (1 << 32)).encode() for h in cd.STUNT_JUMPS if h >= 1 << 31]
        for n in GAME_WRITTEN:
            d = _load(os.path.join(SAVES, n))
            self.assertEqual(d[0x00894282], b'{"$0x7a47cb05":{"$0x00894282":{"$0x5e5f88c2":true}}}', n)   # StuntJumps
            for k, t in d.items():
                if k != fl.STATS:
                    self.assertFalse([x for x in hexes + decs if x in t], (n, '%08x' % k))

    def test_challenge_counter_counts_the_threes(self):
        for n in GAME_WRITTEN:
            sec = _load(os.path.join(SAVES, n))[fl.STATS]
            g = {x['id']: x for x in savedit.stunts(sec)['groups']}
            self.assertEqual(g['jumps']['doneExtra'], savedit._stunt_index(sec)('stuntjumpchallengescompleted', 'stuntjumps')['value'], n)

    def test_game_done_stunts_have_a_best_run(self):
        for n in GAME_WRITTEN:
            g = {x['id']: x for x in savedit.stunts(_load(os.path.join(SAVES, n))[fl.STATS])['groups']}
            self.assertEqual([g[k]['markedUnticked'] for k in g], [0, 0, 0], n)
            self.assertNotIn('stuntTicks', reapply.check(open(os.path.join(SAVES, n), 'rb').read()), n)

    @unittest.skipUnless(os.path.isfile(os.path.join(PLAYER, 'SARC0001')), "the player's save is not here")
    def test_base_jumps_under_par_as_the_game_writes_them(self):
        sec = _load(os.path.join(PLAYER, 'SARC0001'))[fl.STATS]
        ref = savedit._stunt_index(sec)
        three = [h for h in cd.BASE_JUMPS if ref('completionstate', h)['value'] == 3]
        self.assertEqual(len(three), 2)
        self.assertTrue(all(ref('partimecompleted', h)['value'] is True for h in three))
        self.assertEqual(ref('partimescompleted', 'basejumps')['value'], 2)
        self.assertEqual(ref('partimescompleted', 'totalstunts')['value'], 0)


class Page(unittest.TestCase):
    EN = ['Stunt challenges on the map', 'All ticked', '{0} not ticked yet',
          'On the game’s map, each stunt jump shows its challenge with a tick box, and each base jump shows Par Time Beaten.',
          'The game ticks it when you land the jump with its challenge, or beat the par time.',
          'Mark all done counts a stunt as done the way landing it does, so the game’s Stunts progress reads it done while the box on the map stays empty.',
          'This ticks the box the way the game records it, and marks the stunt done too.',
          'Top speed, distance and best time stay at 0, because Save Garage doesn’t make up a run you didn’t do.',
          'Under-the-bridge and knife flights are left as they are, because no save shows how the game records their challenges.',
          'Stunt jump challenges done: {0} of {1}', 'Base jump par times beaten: {0} of {1}', 'Tick the {0} left',
          'Will be ticked. Save edits to apply it.', 'Save Garage marked some of these done without the tick on the map.',
          'On the game’s map, a stunt jump marked done here keeps its challenge box empty, and a base jump its Par Time Beaten box.',
          'To tick them too, see Stunt challenges on the map under Experiments.']

    def test_wired_in(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for s in ('data-act="stunt-tick"', 'data-act="stunt-tick-again"', "cp3Fold('compStuntTicks'",
                  "const STUNT_TICK = {jumps: 'challenges', base: 'basePar'};", "api('/api/stunt-edits', {file, groups, ...(Object.keys(options).length ? {options} : {})",
                  'again?.stuntTicks', "if (!b.checked && S.stuntTick[S.slot]?.size)", '!!S.stuntTick?.[file]?.size'):
            self.assertIn(s, js)
        for s in self.EN:
            if '{' not in s:
                self.assertIn(s, js)
        self.assertEqual(savedit.STUNT_EXTRA_OPTION, {'jumps': 'challenges', 'base': 'basePar'})

    def test_translated_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s) and d[s] != s and '—' not in d[s], (code, s))
                self.assertEqual([s.count('{%d}' % i) for i in range(3)], [d[s].count('{%d}' % i) for i in range(3)], (code, s))

    def test_tested_on_a_ps5(self):
        """1.58.0: obossip-pixel confirmed it on a PS5 (#231): the fold says so, and no longer says not tested."""
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        body = js[js.index('function stuntTicks('):js.index('const cp3Fold =')]
        self.assertIn("<h3>Stunt challenges on the map</h3>${riskTag('ps5Player')}", body)
        self.assertNotIn("riskTag('experimental')", body)
        self.assertNotIn('not tested on a PS5', body)
        tested = 'Tested on a PS5 by obossip-pixel: the challenge boxes and Par Time Beaten showed ticked on the game’s map.'
        self.assertIn(tested, body)
        self.assertIn("ps5Player: `<span class=\"risk caution\">${sign('caution')}Experimental: tested on a PS5 by a player</span>`", js)
        self.assertIn("Turn on Experimental at the top of this tab.", body)          # still under Experiments, still gated
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in (tested, 'Experimental: tested on a PS5 by a player'):
                self.assertTrue(d.get(s) and d[s] != s and '\u2014' not in d[s], (code, s))

    def test_no_em_dash(self):
        self.assertFalse(any('—' in s for s in self.EN))
        for f in ('engine/reapply.py',):
            self.assertNotIn('—', (ROOT / f).read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
