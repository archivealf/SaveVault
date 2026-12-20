"""Shooting range rewards (engine/rangerewards.py, 1.57.0, experimental; Discord "Firing Range", sviviid: "They show
on the map as all gold but I don't have any of the rewards"). Save Garage's shooting ranges line writes the medals,
counters and records, not the twelve rewards the game gives for gold on every course. A game-written save holds each
reward as its award id in the playing character's AwardIds (count 1, once per save) and the ids it unlocks at 15 in
the unlock lists, placed by the id's low 16 bits. Checked here:
  * the rewards are given on completion (the shooting ranges line and the rewards in one edit);
  * applying again changes nothing, and a reward already given (on either character) is never given again;
  * a save already at gold without them is offered them by Apply again (reapply.py), and afterwards not;
  * the refusals; the page and all 14 languages;
  * on the development machine's saves, when present: the write lands every id where VIC's game-written lists hold it,
    and the reward table is the game's award catalogue."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import activities2 as A
import challenges
import featurelib as fl
import guns
import money as M
import rangerewards as RR
import reapply
import savedit
import test_activities2_medals as MED
from test_guns_copy_recipes import make_save
from test_guns_standout import player, K_AW, K_IDS, K_CNT

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')
B0, B1 = 0x6df5d2cf, 0x7f587594                     # the unlock lists' blocks 0 and 1 (2 and 3 are always empty)
B2, B3 = 0x038b7dfc, 0x84ca8078
OTHER_AWARDS = [0xbc4dc457, 0xc3366103]
TATTOOS = (0x0b405a7c, 0x1d4dfe97, 0x0274b368, 0xf80a9e94)       # listed at 0 before, as in every save without them
BASE = (0x3b209582, 0x6c7d23b8, 0x0d05319f, 0x5dd5e66d)          # the exclusive guns' base guns and ammo, listed at 14
DEV = '/home/helm/projects/gta-6-save/'
SG_GOLD = DEV + 'research_scratch/discord_saves/outfit_issue/SARC0000'      # 42 golds Save Garage wrote, no rewards
VIC = DEV + 'research_scratch/megasave/vic100/dec/sdimg_SAVEDATASARC0000/sdimg_SAVEDATASARC0000/SARC0000'
SARC0001 = DEV + 'saves/SARC0001'                                              # 85%, every course won in play
AWARDS_ZMT = '/home/helm/sandbox/gamefiles/work/itemdb/catalog_awards_sp.zmt'


def _unlocks(block, pairs):
    """An unlock-list block as the game writes it (unsigned ids)."""
    col = lambda kind, vs: {'$content': kind, '$data': list(vs)} if vs else {'$content': kind}
    return {challenges.K_UNLOCK_IDS: col('int_array', [u for u, _ in pairs]),
            challenges.K_UNLOCK_STATES: col('char_array', [s for _, s in pairs]), RR.K_BLOCK: block}


def lists_before(extra=()):
    """Blocks 0 and 1 in the game's order (by low 16 bits), with fillers around where the rewards go, the tattoos at 0
    and the base guns at 14."""
    pairs = [(0x11110010, 15), (0x22221000, 0), (0x33335000, 14), (0x44448000, 0), (0x55558800, 2),
             (0x6666890a, 0), (0x7777a000, 18), (0x8888d000, 0), (0x9999fff0, 14)]
    pairs += [(u, 0) for u in TATTOOS] + [(u, 14) for u in BASE] + list(extra)
    pairs = sorted(pairs, key=lambda p: p[0] & 0xffff)
    return ([p for p in pairs if RR.block_of(p[0]) == 0], [p for p in pairs if RR.block_of(p[0]) == 1])


def save(medal=4, active='jason', lucia_awards=(), jason_awards=(), with_player=True, extra_unlocks=()):
    """A save with every shooting-range course at `medal` (the counters as a game save holds them), both characters'
    AwardIds, the unlock lists and PlayerPed naming the character the save was made as."""
    stats = fl.Save(MED.save(medal, MED.ALL_GOLD if medal >= 4 else MED.NONE))
    b0, b1 = lists_before(extra_unlocks)
    s = fl.Save(make_save())
    out = []
    for e, t in zip(s.ents, s.secs):
        if e[0] == M.SEC_INV:
            pl = json.loads(t)
            for inv, ids in zip(pl[fl.CODE][fl.key(M.SEC_INV)][guns.K_INVS],
                                (OTHER_AWARDS + list(lucia_awards), OTHER_AWARDS[:1] + list(jason_awards))):
                inv[K_AW] = {K_IDS: {'$content': 'int_array', '$data': list(ids)}, K_CNT: {'$content': 'int_array', '$data': [1] * len(ids)}}
            t = json.dumps(pl, separators=(',', ':')).encode()
        if e[0] == M.SEC_STAT:
            continue
        out.append((e[0], t))
    out += [(fl.STATS, stats.text(fl.STATS)), (challenges.SEC, stats.text(challenges.SEC))]
    out += [(B0, synth.code_section(B0, _unlocks(0, b0))), (B1, synth.code_section(B1, _unlocks(1, b1))),
            (B2, synth.code_section(B2, _unlocks(2, []))), (B3, synth.code_section(B3, _unlocks(3, [])))]
    if with_player:
        out += player(fl.joaat('player_' + active))
    return synth.container(out)


def blocks(b):
    return {blk: list(zip(ids, st)) for blk, (_, ids, st) in RR._blocks(fl.Save(b)).items()}


def awards(b):
    """{who: [(award, count)]}."""
    _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
    return {who: list(zip(*guns._award_ids(invs[nth]))) for who, _, nth in guns.CHARACTERS}


ALL_UNLOCKS = [u for _, _, _, ids in RR.REWARDS for u in ids]


class Table(unittest.TestCase):
    def test_twelve_rewards_and_their_unlocks(self):
        self.assertEqual(len(RR.REWARDS), 12)
        self.assertEqual(len(ALL_UNLOCKS), 27)
        self.assertEqual(len(set(ALL_UNLOCKS)), 27)                       # no id is unlocked by two rewards
        self.assertTrue(all(RR.block_of(u) is not None for u in ALL_UNLOCKS))   # none falls in the blocks' gap
        kinds = [k for _, _, k, _ in RR.REWARDS]
        self.assertEqual((kinds.count('gun'), kinds.count('finish'), kinds.count('wrap'), kinds.count('tattoo')), (2, 3, 5, 2))
        # the exclusive guns' purchase awards and the Hillinger M306 TMR (the game's own, #378) are not written
        for a in (0xe15eae81, 0x14994e3a, 0x7ca7119e):
            self.assertNotIn(a, RR.AWARDS)

    def test_block_rule(self):
        self.assertEqual([RR.block_of(u) for u in (0x7cb117e3, 0xc2198643, 0x619a96e0, 0x10ada8f2)], [0, 0, 1, 1])
        self.assertIsNone(RR.block_of(0x000088e0))

    @unittest.skipUnless(os.path.isfile(AWARDS_ZMT), "the game's award catalogue is not on this computer")
    def test_the_table_is_the_games_award_catalogue(self):
        sys.path.insert(0, str(ROOT / 'tools'))
        from gen_gamenames import KEY, VALUE, Pso
        root = Pso(pathlib.Path(AWARDS_ZMT).read_bytes()).root_obj()
        cat = {e[KEY]: e[VALUE] for e in root[0x94f14fc3][0x43b7248b]}
        flags = {0xd86924b3, 0x02589ef2, 0x74e82225}                    # UF_VISIBLE, UF_UNLOCKED, UF_PURCHASABLE
        for a, _, _, ids in RR.REWARDS:
            gives = cat[a][0xf64f10f4]
            self.assertEqual(gives[0xc53812ff], [], '%08x gives no item' % a)
            unl = gives[0xd7010b19]
            self.assertEqual(sorted(x[0xe9806307] for x in unl), sorted(ids), '%08x' % a)
            self.assertTrue(all({f[0xe9806307] for f in x[0x67d26872]} == flags for x in unl))


class Give(unittest.TestCase):
    def test_reads_what_is_missing(self):
        r = RR.read(save())
        self.assertEqual((r['gold'], r['courses'], r['given'], r['missing'], r['eligible'], r['canGive'], r['problem']),
                         (42, 42, 0, 12, True, True, None))
        self.assertEqual(r['risk'], 'experimental')

    def test_given_the_way_the_game_records_them(self):
        b = save()
        out, log = RR.apply(b, RR.PICK)
        aw = awards(out)
        # every award once, on the character the save was made as, with a count of 1; the other one untouched
        self.assertEqual(aw['jason'], [(OTHER_AWARDS[0], 1)] + [(a, 1) for a, _, _, _ in RR.REWARDS])
        self.assertEqual(aw['lucia'], awards(b)['lucia'])
        before, after = blocks(b), blocks(out)
        state = {u: s for blk in after.values() for u, s in blk}
        for u in ALL_UNLOCKS:
            want = 14 if u in BASE else 15                               # listed at 14 already: left as it is
            self.assertEqual(state[u], want, '%08x' % u)
        for blk, pairs in after.items():
            self.assertTrue(all(RR.block_of(u) == blk for u, _ in pairs))
            lows = [u & 0xffff for u, _ in pairs]
            self.assertEqual(lows, sorted(lows))                          # the game's order
            # every entry that was there is still there, in order; only the rewards' states changed
            kept = [(u, s) for u, s in pairs if u in dict(before[blk])]
            self.assertEqual([u for u, _ in kept], [u for u, _ in before[blk]])
            self.assertEqual([(u, s) for u, s in kept if u not in TATTOOS], [(u, s) for u, s in before[blk] if u not in TATTOOS])
        self.assertEqual(sum(len(v) for v in after.values()) - sum(len(v) for v in before.values()), 27 - len(TATTOOS) - len(BASE))
        self.assertEqual(log[0]['what'], 'range_rewards')
        self.assertEqual((log[0]['from'], log[0]['to'], log[0]['character'], log[0]['experimental']), (0, 12, 'jason', True))
        self.assertEqual(sorted(log[0]['raised']), sorted(fl.hexid(u) for u in TATTOOS))
        r = RR.read(out)
        self.assertEqual((r['given'], r['missing'], r['canGive']), (12, 0, False))

    def test_other_sections_byte_for_byte(self):
        b = save()
        out, _ = RR.apply(b, RR.PICK)
        o, n = fl.Save(b), fl.Save(out)
        changed = {o.ents[i][0] for i, (x, y) in enumerate(zip(o.secs, n.secs)) if x != y}
        self.assertEqual(changed, {M.SEC_INV, B0, B1})

    def test_on_lucia_when_the_save_is_hers(self):
        out, log = RR.apply(save(active='lucia'), RR.PICK)
        self.assertEqual(log[0]['character'], 'lucia')
        self.assertEqual(awards(out)['jason'], [(OTHER_AWARDS[0], 1)])

    def test_applying_again_changes_nothing(self):
        once, _ = RR.apply(save(), RR.PICK)
        self.assertEqual(RR.apply(once, RR.PICK), (once, []))

    def test_never_given_twice(self):
        # Lucia won the Griffin rewards in the game (the tattoo, the DSG, a wrap), as in saves/SARC0001
        mine = [0xc6746711, 0x0bf0ba90, 0x1f8c7cee]
        given = [u for a, _, _, ids in RR.REWARDS if a in mine for u in ids if u not in TATTOOS + BASE]
        b = save(lucia_awards=mine, extra_unlocks=[(u, 15) for u in given])
        r = RR.read(b)
        self.assertEqual((r['given'], r['missing']), (3, 9))
        self.assertEqual({x['character'] for x in r['rewards'] if x['given']}, {'lucia'})
        out, log = RR.apply(b, RR.PICK)
        aw = awards(out)
        self.assertEqual([a for a, _ in aw['lucia']], OTHER_AWARDS + mine)
        self.assertFalse(set(mine) & {a for a, _ in aw['jason']})
        self.assertEqual(len(log[0]['awards']), 9)
        every = [a for who in aw.values() for a, _ in who if a in RR.AWARDS]
        self.assertEqual(sorted(every), sorted(RR.AWARDS))                 # each once in the whole save

    def test_all_given_is_left_alone(self):
        everything = [a for a, _, _, _ in RR.REWARDS]
        b = save(jason_awards=everything)
        self.assertEqual(RR.apply(b, RR.PICK), (b, []))
        self.assertFalse(RR.read(b)['canGive'])


class Refused(unittest.TestCase):
    def code(self, b, choice=RR.PICK):
        with self.assertRaises(fl.FeatureError) as cm:
            RR.apply(b, choice)
        return str(cm.exception)

    def test_refusals(self):
        self.assertEqual(self.code(save(medal=3)), 'range_not_gold')       # 42 silver: not the rewards' goal
        self.assertEqual(self.code(save(), {'give': 'all'}), 'experimental_off')
        self.assertEqual(self.code(save(), {'experimental': True, 'give': 'some'}), 'bad_request')
        self.assertEqual(self.code(save(), {'experimental': True, 'give': 'all', 'x': 1}), 'bad_request')
        self.assertEqual(self.code(save(with_player=False)), 'range_character')
        self.assertEqual(RR.apply(save(), {'experimental': True}), (save(), []))   # nothing picked
        r = RR.read(save(medal=3))
        self.assertEqual((r['eligible'], r['canGive'], r['missing']), (False, False, 12))


class Completion(unittest.TestCase):
    """Through savedit, as the page sends it."""
    LINE = {'lines': ['shootingranges'], 'level': {'shootingranges': 'full'}, 'unverified_ok': False}

    def test_given_on_completion(self):
        b = save(medal=0)
        out, _ = savedit.apply(b, {'completion': {'activities2': self.LINE, 'rangeRewards': dict(RR.PICK)}})
        r = RR.read(out)
        self.assertEqual((r['gold'], r['given'], r['missing']), (42, 12, 0))

    def test_alone_on_a_save_below_gold_is_refused(self):
        with self.assertRaises(savedit.SaveError):
            savedit.apply(save(medal=0), {'completion': {'rangeRewards': dict(RR.PICK)}})
        with self.assertRaises(savedit.SaveError):
            savedit.apply(save(), {'completion': {'rangeRewards': {'give': 'all'}}})

    def test_a_completion_part_with_no_100_percent_line(self):
        self.assertIn('rangeRewards', savedit.COMPLETION_KEYS)
        self.assertNotIn('rangeRewards', savedit.COMPLETION_PARTS)


class ApplyAgain(unittest.TestCase):
    """A save 1.56.0 completed: every course gold, no rewards. Apply again offers them; afterwards nothing."""
    def test_offered_then_not(self):
        b = save()
        found = reapply.check(b)
        self.assertEqual(found.get('rangeRewards'), {'part': 'rangeRewards', 'choice': RR.PICK, 'changes': 1})
        out, _ = savedit.apply(b, {'completion': {'rangeRewards': found['rangeRewards']['choice']}})
        self.assertEqual(RR.read(out)['missing'], 0)
        self.assertNotIn('rangeRewards', reapply.check(out))
        self.assertEqual(savedit.apply(out, {'completion': {'rangeRewards': dict(RR.PICK)}})[0], out)

    def test_not_offered_below_gold_or_when_given(self):
        self.assertNotIn('rangeRewards', reapply.check(save(medal=3)))
        self.assertNotIn('rangeRewards', reapply.check(save(jason_awards=[a for a, _, _, _ in RR.REWARDS])))


@unittest.skipUnless(os.path.isfile(SG_GOLD) and os.path.isfile(VIC), "the development machine's saves are not here")
class RealSaves(unittest.TestCase):
    def test_lands_where_the_game_put_them(self):
        def where(b):
            out = {}
            for blk, (_, ids, st) in RR._blocks(fl.Save(b)).items():
                for i, (u, s) in enumerate(zip(ids, st)):
                    out[u] = (blk, s, ids[i - 1] if i else None, ids[i + 1] if i + 1 < len(ids) else None)
            return out
        b = open(SG_GOLD, 'rb').read()
        self.assertEqual((RR.read(b)['gold'], RR.read(b)['given']), (42, 0))
        out, _ = RR.apply(b, RR.PICK)
        mine, vic = where(out), where(open(VIC, 'rb').read())
        for u in ALL_UNLOCKS:
            self.assertEqual(mine[u][0], vic[u][0], '%08x block' % u)
            self.assertEqual(mine[u][2:], vic[u][2:], '%08x neighbours' % u)
            # VIC's one difference: 0274b368 at 14, the "new" flag dropped once the tattoo was seen in the game
            self.assertEqual(mine[u][1], vic[u][1] if u != 0x0274b368 else 15, '%08x state' % u)
        self.assertEqual(RR.apply(out, RR.PICK), (out, []))

    def test_game_completed_saves_have_them_all(self):
        for p in (VIC, SARC0001):
            if not os.path.isfile(p):
                continue
            b = open(p, 'rb').read()
            r = RR.read(b)
            self.assertEqual((r['gold'], r['given'], r['canGive']), (42, 12, False), p)
            self.assertEqual(RR.apply(b, RR.PICK), (b, []))


class Page(unittest.TestCase):
    EN = ['Shooting range rewards', 'All given', '{0} not given yet', 'Every range reward is already in this save.',
          'Courses with gold: {0} of {1}.',
          'The rewards go with gold on every course. Pick the shooting ranges under Activities too, or win the rest in the game.',
          'Give the {0} missing range rewards', 'Exclusive gun', 'Gun wrap', 'Tattoo with no name in the game’s text',
          'Given', 'Not given yet',
          'Gold at the shooting ranges comes with rewards: the exclusive Pocketblast DSG and Nightmare KZ-59, the Stainless Steel, Gold Plating and Bronze Plating finishes, five gun wraps and two tattoos, to buy or apply at the range stores and the tattoo parlour.',
          'The game gives them when a challenge ends at a range, so gold that Save Garage wrote has none of them until you start a challenge at each range.',
          'This gives them the way the game records them: on the character this save was made as, once each, only with gold on every course.',
          'Range rewards in this save: {0} of {1}', 'Shooting range rewards given (experimental)',
          '{0} of {1} range rewards in this save.',
          'To get the rest, start a challenge at each range in the game and quit it or fail it. Don’t finish it: a finished run below gold sets the medal back down. Each range’s rewards unlock after that, one range at a time. Or give them under Experiments, Shooting range rewards.',
          'The shooting range rewards go with gold on all {0} courses. Pick the shooting ranges under Activities too, or win the rest in the game first.',
          'This save doesn’t say which character it was made as, so the shooting range rewards can’t be given. Try a save the game wrote itself.',
          'This save’s inventory or unlock lists don’t look the way Save Garage expects, so the shooting range rewards are left out.',
          'Will be given. Save edits to apply it.']
    KEPT = ('Finish', 'Tattoo')                     # the page's own words already (German keeps "Finish" and "Tattoo")

    def test_wired_in(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for s in ('data-act="rr-give"', "cp3Fold('compRangeRewards'", "d.rangeRewards = {experimental: true, give: 'all'}",
                  "if (!b.checked && draftOf(S.slot).completion.rangeRewards)", "k !== 'rangeRewards'", 'rrCount(c)',
                  "${l.key === 'shootingranges' ? rrNote(s) : ''}", 'save_range_not_gold', 'save_range_character',
                  'save_range_rewards_layout'):
            self.assertIn(s, js)
        for s in self.EN:
            if '{' not in s:
                self.assertIn(s, js)
        app = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("('rangeRewards', lambda: rangerewards.read(b))", app)

    def test_translated_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s) and d[s] != s and '\u2014' not in d[s], (code, s))
                self.assertEqual(sorted(s.count('{%d}' % i) for i in range(3)), sorted(d[s].count('{%d}' % i) for i in range(3)), (code, s))
            for s in self.KEPT:
                self.assertTrue(d.get(s), (code, s))

    def test_no_em_dash(self):
        self.assertNotIn('\u2014', (ROOT / 'engine' / 'rangerewards.py').read_text(encoding='utf-8'))
        self.assertFalse(any('\u2014' in s for s in self.EN))


if __name__ == '__main__':
    unittest.main()
