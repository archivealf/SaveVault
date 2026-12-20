"""robberies: the vault default includes Fleeca - Tequesta (a small bank with a vault), a vault on its own is written as
the game writes a vault job (0x80800), kiosks are read with the convenience stores' counter but never marked, and each
checklist line is checked against the sum of its per-type counters."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import robberies as R

ST = 'story000'
QUALS = sorted({q for q, _, _ in R.ALL_TYPES.values()} | {'clothingstorerobberylocations'} | set(R.STICKUP_MAYBE) |
               {'bankrobbery', 'paydayloanrobbery', 'smashngrabsrobbery', 'holdupsrobbery'})
TEQUESTA, KIOSK, OCEAN_BEACH_SMALL = 0x22c7ce5a, 0x4694facc, 0x2b180578


def save(flags=None, counters=None, vaults=None):
    """flags {location: StateFlags}; counters {85209c63 qualifier: value}; vaults {bank qualifier: robbedvaultsunique}."""
    flags, counters, vaults = flags or {}, counters or {}, vaults or {}
    disc = synth.code_section(R.SEC_DISC, {R.K_FLAGSTATE: [{R.K_NAME: {'$data': '0x%08x' % h}, R.K_FLAGS: v}
                                                          for h, v in flags.items()]})
    rows = [('int32', R.FULLYHIT, 0, ST, sum(1 for v in flags.values() if v & R.HIT))]
    rows += [('int32', R.FULLYHIT, q, ST, counters.get(q, 0)) for q in QUALS]
    bank_q = [R.TYPES[t][0] for t in R.BANK_TYPES]
    for base in ('robbedvaultsunique', 'robbedvaults'):
        rows += [('int32', base, 0, ST, sum(vaults.values()))] + [('int32', base, q, ST, vaults.get(q, 0)) for q in bank_q]
    # registers and safes: every game-written save has these rows, at 0 before the first one is taken
    type_q = sorted({x[0] for x in R.TYPES.values()})
    for base in ('robbedtillsunique', 'robbedtills', 'robbedsafesunique', 'robbedsafes'):
        rows += [('int32', base, 0, ST, 0)] + [('int32', base, q, ST, 0) for q in type_q]
    rows += [('float', 'totalprogressmade', pq, ST, 0.0) for _, _, _, pq, _, _ in R.LINES.values() if pq]
    rows += [('float', 'totalprogressmade', 0, ST, 0.0)]
    return synth.container([(R.SEC_DISC, disc), (fl.STATS, synth.stats_section(rows))])


def lines(b):
    return {x['key']: x for x in R.read(b)['lines']}


def flags_of(b):
    return {x['id']: x['flags'] for x in R.read(b)['locations']}


class VaultDefault(unittest.TestCase):
    def test_default_includes_tequesta(self):
        self.assertIn(TEQUESTA, R.VAULT_BANKS)
        self.assertNotIn('large', [x for x in R.BY_ID[TEQUESTA][4]])
        self.assertEqual(len(R.LIKELY_VAULTS), 13)
        self.assertTrue(set(R.VAULT_BANKS) <= set(R.LIKELY_VAULTS) and set(R.LARGE_BANKS) <= set(R.LIKELY_VAULTS))
        self.assertEqual(R.targets({'lines': ['vaults']})[1], list(R.LIKELY_VAULTS))
        # what the UI sends: 'large' is the old name of the default
        self.assertEqual(R.targets({'lines': ['vaults'], 'vaults': 'large'})[1], list(R.LIKELY_VAULTS))
        self.assertEqual(R.targets({'lines': ['vaults'], 'vaults': 'known'})[1], list(R.VAULT_BANKS))

    def test_vault_alone_is_a_vault_job(self):
        out, _ = R.apply(save(), {'lines': ['vaults']})
        f = flags_of(out)
        self.assertEqual({f[fl.hexid(h)] for h in R.LIKELY_VAULTS}, {'0x80800'})     # hit + vault, not fully hit
        st = synth.stats_of(out)
        self.assertEqual(st.value('robbedvaultsunique'), 13)
        self.assertTrue(lines(out)['vaults']['itemsAgree'])

    def test_fully_hit_bank_gets_the_games_vault_value(self):
        out, _ = R.apply(save({OCEAN_BEACH_SMALL: 0x80680}, {'fleecabanklocations': 1, 'bankrobbery': 1}),
                         {'lines': ['vaults'], 'vaults': [fl.hexid(OCEAN_BEACH_SMALL)]})
        self.assertEqual(flags_of(out)[fl.hexid(OCEAN_BEACH_SMALL)], '0x80e80')


class Kiosks(unittest.TestCase):
    def test_kiosk_counts_with_the_convenience_counter(self):
        b = save({KIOSK: 0x80080}, {'conveniencestorerobberylocations': 1, 'holdupsrobbery': 1})
        r = R.read(b)
        conv = next(t for t in r['types'] if t['type'] == 'convenience')
        self.assertEqual((conv['fullyHit'], conv['kiosksFullyHit'], conv['consistent']), (0, 1, True))
        self.assertTrue(r['itemsAgree'])
        loc = next(x for x in r['locations'] if x['id'] == fl.hexid(KIOSK))
        self.assertEqual((loc['type'], loc['writable']), ('kiosk', False))

    def test_kiosk_is_never_marked(self):
        with self.assertRaises(fl.FeatureError) as e:
            R.apply(save(), {'locations': [fl.hexid(KIOSK)]})
        self.assertEqual(str(e.exception), 'not_offered')
        out, _ = R.apply(save(), {'lines': ['convenience', 'stickups']})
        self.assertIsNone(flags_of(out)[fl.hexid(KIOSK)])
        st = synth.stats_of(out)
        self.assertEqual(st.value(R.FULLYHIT, 'conveniencestorerobberylocations'), 71)     # the 71 table stores only

    def test_five_new_locations(self):
        new = {0xb489bb73: 'ammunation', 0x685c3489: 'ammunation', 0x9da91dea: 'deli', 0x155acc78: 'deli', KIOSK: 'kiosk'}
        for h, typ in new.items():
            self.assertEqual(R.BY_ID[h][1], typ)
            self.assertEqual(fl.joaat(R.BY_ID[h][3]), h)        # the cracked name is the location's hash
            self.assertNotIn(h, R.WRITABLE_IDS)


class LineChecks(unittest.TestCase):
    def test_game_consistent_save_agrees(self):
        b = save({0x63149819: 0x80080, 0x7ce0aade: 0x80280},            # a convenience and a liquor store, fully hit
                 {'conveniencestorerobberylocations': 1, 'liquorstorerobberylocations': 1,
                  'clothingstorerobberylocations': 1, 'fastfoodjointrobberylocations': 1, 'holdupsrobbery': 3})
        ln = lines(b)
        self.assertEqual((ln['stickups']['typesMin'], ln['stickups']['typesMax']), (3, 3))
        self.assertTrue(all(x['itemsAgree'] for x in ln.values()))

    def test_lines_set_without_locations_disagree(self):
        # the 100% save's pattern: 22 / 7 / 34 / 50 and 8 vaults over a handful of real locations
        b = save({0x2b180578: 0x80680}, {'fleecabanklocations': 1, 'bankrobbery': 22, 'paydayloanrobbery': 7,
                                         'smashngrabsrobbery': 34, 'holdupsrobbery': 50})
        ln = lines(b)
        for k in ('bankjobs', 'paydayloans', 'smashngrabs', 'stickups'):
            self.assertIs(ln[k]['typesConsistent'], False, k)
            self.assertIs(ln[k]['itemsAgree'], False, k)
        self.assertEqual((ln['bankjobs']['typesMin'], ln['bankjobs']['value']), (1, 22))
        self.assertIs(R.read(b)['itemsAgree'], False)

    def test_counter_above_its_flags_disagrees(self):
        ln = lines(save({}, {'jewelrystorerobberylocations': 2, 'smashngrabsrobbery': 2}))
        self.assertIs(ln['smashngrabs']['typesConsistent'], True)
        self.assertIs(ln['smashngrabs']['locationsConsistent'], False)
        self.assertIs(ln['smashngrabs']['itemsAgree'], False)

    def test_default_edit_keeps_every_line_in_agreement(self):
        out, _ = R.apply(save(), {})
        self.assertTrue(R.read(out)['itemsAgree'])
        f = flags_of(out)
        self.assertEqual({f[fl.hexid(h)] for h in R.LIKELY_VAULTS}, {'0x80e80'})    # registers and safe taken too


class LiquorAndFastFood(unittest.TestCase):
    """Pull request #102: Dutch Courage is the 14th liquor store, a save that counted it as a convenience store is put
    right, and fast food joints are read but never marked (the game's value for one isn't known)."""
    LIQUOR = [x[0] for x in R.LOCATIONS if x[1] == 'liquor']

    def test_dutch_courage_is_a_liquor_store(self):
        self.assertEqual(R.BY_ID[R.DUTCH_COURAGE][1], 'liquor')
        self.assertEqual(len(self.LIQUOR), 14)
        self.assertEqual(len([x for x in R.LOCATIONS if x[1] == 'convenience']), 71)

    def test_miscount_is_moved_back(self):
        # as an older Save Garage left it: all 14 flagged, Dutch Courage counted on the convenience stores
        b = save({h: 0x80080 for h in self.LIQUOR}, {'liquorstorerobberylocations': 13,
                                                     'conveniencestorerobberylocations': 1, 'holdupsrobbery': 14})
        liq = next(t for t in R.read(b)['types'] if t['type'] == 'liquor')
        self.assertEqual((liq['dutchCourageOnConvenience'], liq['consistent']), (True, False))
        out, log = R.apply(b, {'lines': ['liquor']})
        st = synth.stats_of(out)
        self.assertEqual((st.value(R.FULLYHIT, 'liquorstorerobberylocations'),
                          st.value(R.FULLYHIT, 'conveniencestorerobberylocations'),
                          st.value(R.FULLYHIT, 'holdupsrobbery')), (14, 0, 14))
        self.assertEqual([x['what'] for x in log if x['what'] != 'stat'], ['counter'])     # no location changes
        self.assertTrue(lines(out)['liquor']['itemsAgree'])
        self.assertEqual(R.apply(out, {'lines': ['liquor']}), (out, []))

    def test_game_counted_liquor_store_is_left_alone(self):
        b = save({h: 0x80080 for h in self.LIQUOR}, {'liquorstorerobberylocations': 14,
                                                     'conveniencestorerobberylocations': 0, 'holdupsrobbery': 14})
        self.assertFalse(next(t for t in R.read(b)['types'] if t['type'] == 'liquor')['dutchCourageOnConvenience'])
        self.assertEqual(R.apply(b, {'lines': ['liquor']}), (b, []))

    def test_fast_food_is_read_only(self):
        joint = next(x[0] for x in R.LOCATIONS if x[1] == 'fastfood')
        self.assertNotIn(joint, R.WRITABLE_IDS)
        with self.assertRaises(fl.FeatureError) as e:
            R.apply(save(), {'locations': [fl.hexid(joint)]})
        self.assertEqual(str(e.exception), 'not_offered')
        for choice, code in (({'lines': ['fastfood']}, 'unknown_line'), ({'lines': ['stickups'], 'stickups': 'all'}, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                R.apply(save(), choice)
            self.assertEqual(str(e.exception), code)
        out, _ = R.apply(save(), {})
        self.assertTrue(all(flags_of(out)[fl.hexid(x[0])] is None for x in R.LOCATIONS if x[1] == 'fastfood'))

    def test_hanks_waffles_alone_is_consistent(self):
        b = save({}, {'fastfoodjointrobberylocations': 1, 'holdupsrobbery': 1})
        ff = next(t for t in R.read(b)['types'] if t['type'] == 'fastfood')
        self.assertEqual((ff['montage'], ff['consistent'], ff['writable']), ("Hank's Waffles", True, False))
        self.assertTrue(lines(b)['stickups']['itemsAgree'])


if __name__ == '__main__':
    unittest.main()
