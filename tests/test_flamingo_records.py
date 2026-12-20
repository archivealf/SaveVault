"""Read-only flamingo records from synthetic saves; no natural flamingo pickup or coordinates are assumed."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest
from unittest import mock

import synth
import collectibles2 as K
import featurelib as fl
import test_collectibles2_kenton as base


def save(unique=None, missing=(), duplicates=()):
    """Keep the full 722/887-column layout while changing individual synthetic records or keys."""
    payload = base.tables(unique=unique)
    u = payload[K.K_U]
    keys, times, flags = (u[k]['$data'] for k in (K.K_KEYS, K.K_TIME, K.K_FLAGS))
    for suffix in missing:
        keys[keys.index(K.FLAMINGOS[suffix])] = keys[-1]
    for n, (suffix, timestamp, flag) in enumerate(duplicates, 1):
        i = len(keys) - n                 # replace unnamed filler keys, keeping every column's length
        keys[i], times[i], flags[i] = K.FLAMINGOS[suffix], timestamp, flag
    s = fl.Save(base.save())
    s.set_text(K.SEC, synth.code_section(K.SEC, payload))
    return s.build()


def flamingos(b):
    return next(c for c in K.read(b)['categories'] if c['key'] == 'flamingos')


class FlamingoRecords(unittest.TestCase):
    def test_all_known_names_hashes_and_raw_indices(self):
        items = flamingos(save())['items']
        extra = '001b 001c 001d 004b 004c 006b 020b 021b 022b 022c 022d 026b 027b 028b 039b 041b 050b 052b'
        suffixes = {'%03da' % n for n in range(1, 108)} | set(extra.split())
        self.assertEqual(len(items), 125)
        self.assertEqual([x['suffix'] for x in items], sorted(suffixes))
        self.assertEqual(len({x['hash'] for x in items}), 125)
        for i, x in enumerate(items, len(K.HOOPS)):
            self.assertEqual(x['name'], 'pinkflamingoslocation' + x['suffix'])
            self.assertEqual(x['hash'], '%08x' % fl.joaat(x['name']))
            self.assertRegex(x['hash'], r'^[0-9a-f]{8}$')
            self.assertEqual(x['state'], 'zero')
            self.assertEqual(x['records'], [{'index': i, 'timestamp': 0, 'flags': 0}])
        hashes = {x['suffix']: x['hash'] for x in items}
        self.assertEqual({s: hashes[s] for s in ('001a', '001d', '107a')},
                         {'001a': 'd45befc0', '001d': '56eef4fc', '107a': '76cc2fcf'})

    def test_mixed_states_do_not_turn_unknown_or_missing_into_zero(self):
        unique = {K.FLAMINGOS[s]: e for s, e in {'001a': (123, 5), '001b': (0, 7), '001d': (0, 8),
                                                '002a': (456, 0), '005a': (0, 1)}.items()}
        c = flamingos(save(unique, missing=('003a',), duplicates=(('004a', 789, 5),)))
        items = {x['suffix']: x for x in c['items']}
        self.assertEqual({s: items[s]['state'] for s in ('001a', '001b', '001c', '001d', '002a', '003a', '004a', '005a')},
                         {'001a': 'recorded_found', '001b': 'recorded_found', '001c': 'zero', '001d': 'unknown',
                          '002a': 'unknown', '003a': 'missing', '004a': 'duplicate', '005a': 'unknown'})
        self.assertEqual(items['003a']['records'], [])
        self.assertEqual(items['001d']['records'][0]['flags'], 8)
        self.assertEqual(items['002a']['records'][0]['timestamp'], 456)
        zero = {x['suffix'] for x in c['items'] if x['state'] == 'zero'}
        self.assertEqual(len(zero), 118)
        self.assertTrue(zero.isdisjoint({'001d', '002a', '003a', '004a', '005a'}))
        # Existing aggregates still use the first record; the duplicate starts with an all-zero record.
        self.assertEqual((c['entries'], c['found'], c['otherState'], c['missing']), (125, 2, 3, 1))
        self.assertEqual((c['state'], c['needed']), ('experimental', 100))

    def test_duplicates_keep_every_record_and_override_found_state(self):
        c = flamingos(save({K.FLAMINGOS['001a']: (123, 5)},
                           duplicates=(('001a', 0, 0), ('001a', 456, 8))))
        item = next(x for x in c['items'] if x['suffix'] == '001a')
        self.assertEqual(item['state'], 'duplicate')
        self.assertEqual(item['records'], [{'index': len(K.HOOPS), 'timestamp': 123, 'flags': 5},
                                          {'index': 720, 'timestamp': 456, 'flags': 8},
                                          {'index': 721, 'timestamp': 0, 'flags': 0}])
        self.assertEqual((c['found'], c['otherState'], c['missing']), (1, 0, 0))

    def test_read_keeps_input_and_does_not_call_save_writers(self):
        b = bytearray(save({K.FLAMINGOS['001a']: (123, 5)}))
        before = bytes(b)
        with mock.patch.object(fl.Save, 'set_text', side_effect=AssertionError('read tried to edit a section')), \
                mock.patch.object(fl.Save, 'build', side_effect=AssertionError('read tried to rebuild the save')):
            c = flamingos(b)
        self.assertEqual(b, before)
        self.assertEqual(c['found'], 1)

    def test_changed_column_layout_is_still_refused(self):
        s = fl.Save(save())
        payload = fl.payload(s.text(K.SEC), K.SEC)
        payload[K.K_U][K.K_FLAGS]['$data'].pop()
        s.set_text(K.SEC, synth.code_section(K.SEC, payload))
        with self.assertRaises(fl.FeatureError) as e:
            K.read(s.build())
        self.assertEqual(str(e.exception), 'layout_changed')


if __name__ == '__main__':
    unittest.main()
