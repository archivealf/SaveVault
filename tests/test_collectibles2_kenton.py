"""collectibles2: Kenton's counter (numcollected.collectiblesetscompleted) and his 30 treasures (stateFlags 7 once
returned) are read, the KENTON line has its counter in the checklist, and turnedInCounts (the fifth column) is read and
never written."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import unittest

import synth
import checklist
import collectibles2 as K
import featurelib as fl
import tasks

ST = 'story000'
SAVE_TIME = 1796000000


def tables(unique=None, infinite=None):
    """The two tables with every key the module reads; unique/infinite: {key: entry tuple} to set."""
    u = (K.HOOPS + list(K.FLAMINGOS.values()) + K.AHOL + list(K.MAGAZINES.values()) + list(K.MAGAZINE_UNNAMED.values()) +
         list(K.BOOKSWAPS.values()) + list(K.WATCHES.values()) + list(K.MAGSTYLES.values()) + list(K.WYMAN.values()) +
         K.SCAN146 + list(K.KENTON_TREASURES) + list(K.WYMAN_SHELLS_ALL))
    u += [0x10000000 + i for i in range(K.N_ENTRIES['U'] - len(u))]
    i = K.CARDS + K.DOUBLOONS_OCIO + K.GOLD_DOUBLOONS + K.INF303
    i += [K.INF303[268]] * (K.N_ENTRIES['I'] - len(i))           # the game lists one key twice
    ue = [(unique or {}).get(k, (0, 0)) for k in u]
    ie = [(infinite or {}).get(k, (0, 0, 0, 0)) for k in i]

    def col(kind, vals):
        return {'$content': kind, '$data': vals}
    return {K.K_U: {K.K_KEYS: col('int_array', u), K.K_TIME: col('int64_array', [e[0] for e in ue]),
                    K.K_FLAGS: col('char_array', [e[1] for e in ue])},
            K.K_I: {K.K_KEYS: col('int_array', i), K.K_TIME: col('int64_array', [e[0] for e in ie]),
                    K.K_FLAGS: col('char_array', [e[1] for e in ie]), K.K_COUNT: col('int_array', [e[2] for e in ie]),
                    K.K_TURNED: col('int_array', [e[3] for e in ie])}}


def completion_section(ids):
    """ScriptGameCompletion with a record per content id (signed int32 order, as the game keeps them)."""
    s32 = lambda x: x - (1 << 32) if x & 0x80000000 else x                                       # noqa: E731
    rows = ','.join('{"$0xea0ddfb4":{"$data":"0x%08x"},"$0x56a4ee91":2}' % i for i in sorted(ids, key=s32))
    return ('{"$0x24d043f2":{"$0x5299e475":{"$0x45a134ec":{"$0x7ed0c5af":[%s]}}}}' % rows).encode()


KENTON_DONE = tuple(h for _, h, _ in K.KENTON_MISSIONS)      # Treasure Hunter - Rivals and Maritime Disputes played


def save(sets=0, kenton_pct=0.0, unique=None, infinite=None, story_pct=0.0, extra_rows=(), records=None):
    """records: content ids for a ScriptGameCompletion section (None: the save has none, as before 1.60.0)."""
    spawn = json.dumps({K.SCRIPT_BLOCK: {'$0xec2a7ce9': {'$0x45a134ec': {'$0xdee94c27': {'$0xebeb1c7f': SAVE_TIME}}}}},
                       separators=(',', ':')).encode()
    rows = [('int32', 'numcollected', q, ST, v) for q, v in (('collectiblesetscompleted', sets), (0x3207163f, 0),
                                                            ('collectiblecards', 0), ('collectibles', 0))]
    rows += [('int32', 'lifetimemoneyearned', q, ST, 0) for q in ('soldsportscards', 'soldkentontreasures')]
    rows += [('float', 'totalprogressmade', ln['qual'], ST,
              kenton_pct if ln['key'] == 'kenton' else story_pct if ln['key'] == 'story' else 0.0) for ln in checklist.LINES]
    rows += [('float', 'totalprogressmade', 0, ST, 0.0)] + list(extra_rows)
    secs = [(K.SEC, synth.code_section(K.SEC, tables(unique, infinite))), (K.SPAWN, spawn), (fl.STATS, synth.stats_section(rows))]
    if records is not None:
        secs.append((tasks.SEC_COMPLETION, completion_section(records)))
    return synth.container(secs)


def cat(b, key):
    return next(c for c in K.read(b)['categories'] if c['key'] == key)


RETURNED = {k: (1795601973 + n, K.RETURNED) for n, k in enumerate(K.KENTON_TREASURES)}
OCIO = dict(zip(K.DOUBLOONS_OCIO, [(1795600000, 5, 3, 0)] * 3 + [(1795600100, 5, 1, 0)]))


class Kenton(unittest.TestCase):
    def test_counter_name(self):
        self.assertEqual(fl.joaat('collectiblesetscompleted'), 0xdc34099e)
        self.assertEqual(fl.joaat('turnedInCounts'), 0x9607f9af)
        self.assertEqual(len(set(K.KENTON_TREASURES)), 30)

    def test_completed_sets_read(self):
        b = save(sets=6, kenton_pct=100.0, unique=RETURNED, infinite=OCIO)
        k = cat(b, 'kenton')
        self.assertEqual((k['counter'], k['counterMatches']), (6, True))
        self.assertEqual(k['treasures'], {'entries': 30, 'found': 30, 'returned': 30})
        self.assertEqual(k['doubloonPickupsOcio']['doubloons'], 10)
        self.assertEqual((k['found'], k['entries'], k['state']), (34, 34, 'experimental'))
        ln = next(x for x in checklist.read(b)['lines'] if x['key'] == 'kenton')
        self.assertEqual((ln['source'], ln['value'], ln['shown'], ln['counterMatchesPercent']), ('counter', 6, 5, True))

    def test_percentage_without_sets_does_not_match(self):
        b = save(sets=0, kenton_pct=100.0)
        self.assertIs(cat(b, 'kenton')['counterMatches'], False)
        ln = next(x for x in checklist.read(b)['lines'] if x['key'] == 'kenton')
        self.assertIs(ln['counterMatchesPercent'], False)

    def test_needs_the_experimental_opt_in(self):
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(save(), {'categories': ['kenton']})
        self.assertEqual(str(e.exception), 'unproven_format')

    def test_treasures_are_identified(self):
        self.assertTrue(set(K.KENTON_TREASURES) <= K._known_sets()[0])


class TurnedIn(unittest.TestCase):
    def setUp(self):
        self.turned = {k: (1795500000 + n, 5, 1, 1) for n, k in enumerate(K.CARDS[:39])}
        self.b = save(infinite=self.turned)

    def test_read(self):
        c = cat(self.b, 'cards')
        self.assertEqual((c['found'], c['turnedIn'], c['turnedInSum']), (39, 39, 39))
        self.assertEqual(K.read(self.b)['tables']['turnedIn'], 39)

    def test_apply_keeps_turned_in_entries_and_never_writes_the_column(self):
        out, log = K.apply(self.b, {'categories': ['cards'], 'card_items': 'skip'})
        tabs = K._tables(fl.Save(out).text(K.SEC))
        for k in K.CARDS[:39]:
            self.assertEqual(K._entry(tabs, 'I', tabs['I']['pos'][k][0]), self.turned[k])
        for k in K.CARDS[39:]:
            self.assertEqual(K._entry(tabs, 'I', tabs['I']['pos'][k][0]), (SAVE_TIME, 5, 1, 0))
        before = K._tables(fl.Save(self.b).text(K.SEC))
        self.assertEqual(before['I']['cols'][K.K_TURNED][1], tabs['I']['cols'][K.K_TURNED][1])
        self.assertEqual(next(x for x in log if x.get('what') == 'cards')['marked'], 480 - 39)


if __name__ == '__main__':
    unittest.main()
