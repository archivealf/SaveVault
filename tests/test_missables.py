"""socialposts' missables list (1.49.0): every event's state from the save, the 1010 post states that decide whether it
can be re-offered (missed / unopened / opened / done / not reached), the bits-only write, and the other events
(No Paws Clause, Bad Driver!). Bad Driver! is listed but never written; No Paws Clause's experimental re-offer
(1.50.0) has its own tests in test_nopaws.py. Synthetic saves first, then the real saves when they are on this
machine."""
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import savedit
import socialposts as S
from test_socialposts import COLLAB, EMPTY, social_section, slot

FLOW_CH = {n: h for h, n in S.CHAPTER_TAGS.items()}
FLOW_DONE = {n: h for h, n in S.CHAPTER_DONE_TAGS.items()}
KILL_ARTICLE, DONE_ARTICLE, KILL_POST, CLOSING_POST = 0xed837404, 0x91a0570c, 0x43eb0f17, 0x7ee3eb93
BAD_DRIVER = 0x0aabbf63


def tags_section(tags):
    """ContentTags 8496351d (code block) with these active tag ids, written as the game writes them."""
    rows = ','.join('{"$0x964561c1":{"$data":"0x%08x"},"$0xc4a17a2d":0,"$0x75ccd129":0}' % t for t in tags)
    return ('{"$0x7a47cb05":{"$0x8496351d":{"$0x87fcfc4b":[%s]}}}' % rows).encode()


def chapter_tags(cur=None, done=0):
    return ([FLOW_CH[cur]] if cur else []) + [FLOW_DONE[n] for n in range(1, done + 1)] + [0x12345678]


def news_section(articles):
    rows = ','.join('{"$0x4e58752b":{"$data":"0x%08x"},"$0x6fe7bcc4":0}' % a for a in articles)
    return ('{"$0x24d043f2":{"$0x94038a79":{"$0x45a134ec":{"$0xfd98f03c":[%s],'
            '"$0x0acab837":{"$0x4e58752b":{"$data":"0x00000000"},"$0x6fe7bcc4":0}}}}}' % rows).encode()


def completion_section(ids):
    rows = ','.join('{"$0xea0ddfb4":{"$data":"0x%08x"},"$0x56a4ee91":2}' % i for i in ids)
    return ('{"$0x24d043f2":{"$0x5299e475":{"$0x45a134ec":{"$0x7ed0c5af":[%s]}}}}' % rows).encode()


def social_with(slot89=(COLLAB, 0), extra=()):
    """The test_socialposts post table, with extra (slot, PostId, flags) rows written in."""
    t = social_section(slot89)
    for idx, pid, flags in extra:
        _, els = S._posts(t)
        s0, s1 = els[idx]
        t = t[:s0] + b'{"$0x08a36043":{"$data":"0x%08x"},"$0x56350faf":%d}' % (pid, flags) + t[s1:]
    return t


def save(slot89=(COLLAB, 0), tags=None, articles=None, records=None, extra=()):
    secs = [(S.SEC, social_with(slot89, extra))]
    if tags is not None:
        secs.append((S.SEC_TAGS, tags_section(tags)))
    if articles is not None:
        secs.append((S.SEC_NEWS, news_section(articles)))
    if records is not None:
        secs.append((S.SEC_COMPLETION, completion_section(records)))
    return synth.container(secs)


def events(b):
    return {e['key']: e for e in S.read(b)['events']}


class Chapter(unittest.TestCase):
    def test_reads_the_chapter_tags(self):
        self.assertEqual(S.chapter(fl.Save(save(tags=chapter_tags(3, 2)))), (3, 2))
        self.assertEqual(S.chapter(fl.Save(save(tags=chapter_tags(5, 4)))), (5, 4))
        self.assertEqual(S.read(save(tags=chapter_tags(4, 3)))['chapter'], [4, 3])

    def test_unknown_without_tags(self):
        self.assertIsNone(S.chapter(fl.Save(save())))                  # no ContentTags section at all
        self.assertIsNone(S.chapter(fl.Save(save(tags=[0x12345678]))))  # tags, but no chapter tag among them
        self.assertIsNone(S.read(save())['chapter'])


class CollabStates(unittest.TestCase):
    def test_missed_once_chapter_3_is_over(self):
        ev = events(save(tags=chapter_tags(4, 3)))['collab1010']
        self.assertEqual((ev['state'], ev['canReoffer'], ev['status']), ('missed', True, 'tested'))

    def test_unopened_in_chapter_3_or_when_the_chapter_is_unknown(self):
        for tags in (chapter_tags(3, 2), None):
            ev = events(save(tags=tags))['collab1010']
            self.assertEqual((ev['state'], ev['canReoffer']), ('unopened', True))

    def test_opened_post_is_not_offered(self):
        for flags in (1, 0x10000, 131075, 21):                      # Lucia seen, Jason seen, ours, a game value
            ev = events(save((COLLAB, flags), tags=chapter_tags(5, 4)))['collab1010']
            self.assertEqual((ev['state'], ev['canReoffer']), ('opened', False), flags)

    def test_delivered_but_never_opened_is_still_missed(self):
        ev = events(save((COLLAB, 131074), tags=chapter_tags(5, 4)))['collab1010']
        self.assertEqual((ev['state'], ev['canReoffer'], ev['alreadyOn']), ('missed', True, False))

    def test_done_when_the_closing_post_is_registered(self):
        ev = events(save((COLLAB, 0), tags=chapter_tags(3, 2), extra=[(95, CLOSING_POST, 131090)]))['collab1010']
        self.assertEqual((ev['state'], ev['canReoffer']), ('done', False))

    def test_not_reached_before_the_post(self):
        ev = events(save((EMPTY, 0), tags=chapter_tags(2, 1)))['collab1010']
        self.assertEqual((ev['state'], ev['canReoffer'], ev['present']), ('not_reached', False, False))


class BitsOnlyWrite(unittest.TestCase):
    def test_from_zero_it_writes_the_tested_values(self):
        self.assertEqual(slot(S.apply(save(tags=chapter_tags(5, 4)), {'collab1010': 'read'})[0]), (COLLAB, 1))
        self.assertEqual(slot(S.apply(save(), {'collab1010': 'delivered'})[0]), (COLLAB, 131075))

    def test_game_bits_are_kept(self):
        nb, log = S.apply(save((COLLAB, 131074)), {'collab1010': 'read'})
        self.assertEqual(slot(nb), (COLLAB, 131075))                 # delivered by the game, now also read
        self.assertEqual((log[0]['from'], log[0]['to']), (131074, 131075))

    def test_idempotent(self):
        b = save(tags=chapter_tags(5, 4))
        nb, _ = S.apply(b, {'collab1010': 'read'})
        self.assertEqual(S.apply(nb, {'collab1010': 'read'}), (nb, []))
        self.assertEqual(events(nb)['collab1010']['state'], 'opened')   # and no longer offered


class NoPawsClause(unittest.TestCase):
    def state(self, **kw):
        ev = events(save(**kw))['noPawsClause']
        self.assertFalse(ev['canReoffer'])          # no ScriptContentPersistent here: nothing the re-offer could remove
        self.assertEqual((ev['kind'], ev['name'], ev['label']), ('encounter', 'No Paws Clause', '4e808b50'))
        return ev['state'], ev['evidence']

    def test_missed_by_the_police_article(self):
        self.assertEqual(self.state(tags=chapter_tags(4, 3), articles=[KILL_ARTICLE, 0x11111111]),
                         ('missed', ['article', 'ed837404']))

    def test_the_follow_up_post_means_met_not_killed(self):
        # a rescued save has post 43eb0f17 too (events-research 2c): it reads done, and the article still wins
        self.assertEqual(self.state(tags=chapter_tags(4, 3), articles=[], extra=[(150, KILL_POST, 0)]),
                         ('done', ['post', '43eb0f17']))
        self.assertEqual(self.state(tags=chapter_tags(4, 3), articles=[KILL_ARTICLE], extra=[(150, KILL_POST, 0)]),
                         ('missed', ['article', 'ed837404']))

    def test_the_late_game_article_is_not_a_done_sign(self):
        # 91a0570c was read as "rescued" up to 1.49.0; it is generic late-game news (a killed save has it too)
        self.assertEqual(self.state(tags=chapter_tags(5, 4), articles=[DONE_ARTICLE]), ('open', None))
        self.assertEqual(self.state(tags=chapter_tags(5, 4), articles=[DONE_ARTICLE, KILL_ARTICLE]),
                         ('missed', ['article', 'ed837404']))
        self.assertNotIn(DONE_ARTICLE, [x for m in S.MISSABLES for r in ('missed', 'done') for _, x in m.get(r, ())])

    def test_open_from_chapter_3_without_either(self):
        self.assertEqual(self.state(tags=chapter_tags(3, 2), articles=[]), ('open', None))
        self.assertEqual(self.state(tags=chapter_tags(5, 4), articles=[]), ('open', None))

    def test_not_reached_before_chapter_3_and_unknown_without_tags(self):
        self.assertEqual(self.state(tags=chapter_tags(2, 1), articles=[]), ('not_reached', None))
        self.assertEqual(self.state(articles=[]), ('unknown', None))
        self.assertEqual(self.state(), ('unknown', None))                # no news section either


class BadDriver(unittest.TestCase):
    def state(self, **kw):
        ev = events(save(**kw))['badDriver']
        self.assertFalse(ev['canReoffer'])
        return ev['state']

    def test_done_by_its_record(self):
        self.assertEqual(self.state(tags=chapter_tags(5, 4), records=[BAD_DRIVER]), 'done')
        self.assertEqual(self.state(tags=chapter_tags(4, 3), records=[BAD_DRIVER]), 'done')

    def test_missed_once_chapter_4_is_over_without_the_record(self):
        self.assertEqual(self.state(tags=chapter_tags(5, 4), records=[0x22222222]), 'missed')

    def test_unknown_inside_chapter_4_or_without_the_records(self):
        self.assertEqual(self.state(tags=chapter_tags(4, 3), records=[]), 'unknown')
        self.assertEqual(self.state(tags=chapter_tags(5, 4)), 'unknown')   # no completion section: can't tell
        self.assertEqual(self.state(tags=chapter_tags(3, 2), records=[]), 'not_reached')


class DetectOnlyIsNeverWritten(unittest.TestCase):
    def test_apply_refuses_detect_only_events(self):
        b = save(tags=chapter_tags(5, 4), articles=[KILL_ARTICLE], records=[])
        for key in ('badDriver',):
            with self.assertRaises(fl.FeatureError) as e:
                S.apply(b, {key: True})
            self.assertEqual(str(e.exception), 'not_reofferable')
            with self.assertRaises(fl.FeatureError):
                savedit.apply(b, {'completion': {'missedEvents': {key: 'read'}}})

    def test_reading_never_changes_the_save(self):
        b = save(tags=chapter_tags(5, 4), articles=[KILL_ARTICLE], records=[BAD_DRIVER])
        S.read(b)
        self.assertEqual(S.apply(b, {}), (b, []))

    def test_every_event_has_a_key_name_state_and_window(self):
        for ev in S.read(save(tags=chapter_tags(5, 4), articles=[], records=[]))['events']:
            self.assertTrue(ev['key'] and ev['name'] and ev['state'] and ev['chapterWindow'])
            self.assertIn(ev['state'], ('missed', 'unopened', 'opened', 'done', 'done_likely', 'open', 'not_reached', 'unknown'))


# ---------------------------------------------------------------- the real saves (owner's playthrough A, other players)
ROOT = '/home/helm/projects/gta-6-save/'
A = ROOT + 'research_scratch/local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC000%d/SARC000%d'
OTHER_CH3 = ROOT + 'saves/SARC0005'                       # another player, Chapter 3, played the 1010 collab
HUNDRED = ROOT + 'research_scratch/megasave/vic100/dec/sdimg_SAVEDATASARC0000/sdimg_SAVEDATASARC0000/SARC0000'


def real(path):
    return events(open(path, 'rb').read())


@unittest.skipUnless(os.path.exists(A % (5, 5)), 'the real decrypted saves are not on this machine')
class RealSaves(unittest.TestCase):
    def test_playthrough_a_across_the_chapter_3_boundary(self):
        a0, a1, a2, a5 = (real(A % (i, i)) for i in (0, 1, 2, 5))
        self.assertEqual([a0[k]['state'] for k in ('collab1010', 'noPawsClause', 'badDriver')], ['not_reached'] * 3)
        self.assertEqual((a1['collab1010']['state'], a1['noPawsClause']['state']), ('unopened', 'open'))
        self.assertEqual((a2['collab1010']['state'], a2['noPawsClause']['state'], a2['badDriver']['state']), ('missed', 'missed', 'done'))
        self.assertEqual((a5['collab1010']['state'], a5['collab1010']['canReoffer']), ('missed', True))

    def test_re_offer_on_the_finished_save_changes_one_integer(self):
        b = open(A % (5, 5), 'rb').read()
        nb, log = S.apply(b, {'collab1010': 'read'})
        self.assertEqual((log[0]['slot'], log[0]['from'], log[0]['to']), (89, 0, 1))
        fa, fz = fl.Save(b), fl.Save(nb)
        self.assertEqual({e[0]: t for e, t in zip(fa.ents, fa.secs) if e[0] != S.SEC},
                         {e[0]: t for e, t in zip(fz.ents, fz.secs) if e[0] != S.SEC})
        self.assertEqual(events(nb)['collab1010']['state'], 'opened')
        self.assertEqual(S.apply(nb, {'collab1010': 'read'}), (nb, []))

    @unittest.skipUnless(os.path.exists(OTHER_CH3), 'no Chapter 3 save with the collab played')
    def test_collab_played_through_reads_done(self):
        self.assertEqual(real(OTHER_CH3)['collab1010']['state'], 'done')

    @unittest.skipUnless(os.path.exists(HUNDRED), 'no 100% save from another player')
    def test_hundred_percent_save(self):
        ev = real(HUNDRED)
        # met Chase (222ce3c0) with no sign he was killed: done (he survived), and not offered again
        self.assertEqual((ev['noPawsClause']['state'], ev['badDriver']['state']), ('done', 'missed'))
        self.assertFalse(ev['noPawsClause']['canReoffer'])


if __name__ == '__main__':
    unittest.main()
