"""GitHub #313 (LauraWalker07, 1.58.0): Remove a garage. properties.remove takes a Vice City Real Estate garage Save
Garage gave back out of the save, the inverse of properties.give (engine/garage.py REMOVING A GARAGE): the property,
container and garage rows (Items and ParentGuids re-numbered), propertiesowned - 1 and one $0 Vice City Real Estate
ledger entry; the unlock state stays. Story, safehouse, edition and impound properties are refused (not_removable), a
garage a car stands in or belongs to is refused and the cars listed (garage_has_cars, never a car deleted), and one the
save can't show was given (not bought) is refused (not_given_by_save_garage). Synthetic saves for the mechanics; the
owner's corpus saves, when present, for give then remove byte for byte on each Real Estate garage."""
import json
import os
import pathlib
import re
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth
import test_garage_plates as gp
import copyedits
import featurelib as fl
import garage
import money

M32 = 0xffffffff
PREFIX = 0x5566778800000000
REAL_ESTATE = sorted(pid for pid, p in garage.PROPERTIES.items() if p['kind'] == 'garage' and p['sold'] and not p['storyGiven'])
PERSISTENCE, MITCHEL, OCEAN = 0x846ae545, 0x3ce76600, 0x1d285cdb
ROOT = pathlib.Path(__file__).resolve().parents[1]
CORPUS = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
EARLY = CORPUS + 'sdimg_SAVEDATASARC0000/SARC0000'          # owns no Real Estate garage, 26 ledger entries
MID = CORPUS + 'sdimg_SAVEDATASARC0004/SARC0004'            # owns none either, a full ledger (100 entries)
EDITED = '/home/helm/projects/gta-6-save/saves/SARC0009'     # a played save four garages were given to with Save Garage


def _col(content, vals):
    return {'$content': content, '$data': list(vals)}


def game_entry(eid, delta, balance, label=0, x706=0, owner=garage.LUCIA + 1):
    return {money.K_ENTRY: eid, money.K_OWNER: owner, '$0xf0e40798': {'$data': '0x00000000'}, '$0x37f7ebed': {'$data': '0x00000000'},
            '$0xd876c338': {'$data': '0x%08x' % label}, '$0xcfcdc72c': 0, '$0x706a1287': x706, money.K_DELTA: delta,
            money.K_BALANCE: balance}


def purchase(eid, price, balance):
    """A Vice City Real Estate purchase as the game writes one (owner Jason's account, the label's fixed value)."""
    return game_entry(eid, -price, balance, garage.REAL_ESTATE, garage.REAL_ESTATE_X706)


def make_save(props=(), cars=(), ledger=None, states=None, po=0):
    """A synthetic save: Lucia's inventory with the storages, each property of props [(pid, base GUID)] mounted in its
    layout at PREFIX | base (+ offsets), each car of cars [(model, pid, spot, key, prop column)] under that garage (or,
    pid None, on the phone list naming the prop column), a ledger with these checking entries, the unlock lists with
    these states (every Real Estate garage at 15 unless named) and propertiesowned."""
    main_rows, veh_rows, parents, items = [], [], [], []

    def p_idx(pg):
        if pg not in parents:
            parents.append(pg)
        return parents.index(pg)

    def add_main(guid, pg, item, slot):
        main_rows.append((guid, p_idx(pg), item & M32, slot & M32, 1, False))
        items.append(((len(main_rows) - 1) << 4) | 1)

    root, store, impound, excl, pool = (PREFIX | n for n in (1, 2, 3, 4, 5))
    add_main(root, root, garage.J('character'), garage.J('slotid_root'))
    add_main(store, root, garage.PROPERTY_STORAGE, garage.J('slotid_storage'))
    add_main(impound, root, garage.IMPOUND_STORAGE, garage.J('slotid_storage'))
    add_main(excl, root, garage.EXCLUSIVE, garage.J('slotid_storage'))
    add_main(pool, root, garage.VEHICLE_STORAGE_POOL, garage.J('slotid_storage'))
    garages = {}
    for pid, base in props:
        p = garage.PROPERTIES[pid]
        g = PREFIX | base
        add_main(g, store, pid, garage.S_PROPERTY)
        for cont, cslot, coff, gitem, goff in p['containers']:
            add_main(g + coff, g, cont, cslot)
            if gitem is not None:
                add_main(g + goff, g + coff, gitem, garage.S_GARAGE)
                garages.setdefault(pid, g + goff)
    for i, (model, pid, spot, key, prop) in enumerate(cars):
        m = next(x for x in garage.MODELS.values() if x['name'] == model)
        vg = PREFIX | (500 + i)
        parent = garages[pid] if pid is not None else pool
        veh_rows.append((vg, p_idx(parent), m['item'], garage.SPOT[spot] if pid is not None else 0, 1, False, 0,
                         garage._s32(garage.SPOT[spot]) if pid is not None else 0, 0x7000 + i, 0, 0, key, 32 if key else 0, 0,
                         garage._s32(prop), 0, 0, True, 0))
        items.append(((len(veh_rows) - 1) << 4) | 2)
    main_obj = {garage.G: _col('int64_array', [r[0] for r in main_rows]), garage.P: _col('int_array', [r[1] for r in main_rows]),
                garage.I: _col('uint_array', [r[2] for r in main_rows]), garage.S: _col('uint_array', [r[3] for r in main_rows]),
                garage.Q: _col('int_array', [r[4] for r in main_rows]), garage.F: [r[5] for r in main_rows]}
    veh_types = ('int64_array', 'int_array', 'uint_array', 'uint_array', 'int_array', None, 'int_array', 'int_array', 'int_array',
                 'int_array', 'int_array', 'int_array', 'uint_array', 'int_array', 'int_array', 'int_array', 'int_array', None, 'int_array')
    veh_obj = {k: [r[ci] for r in veh_rows] if veh_types[ci] is None else _col(veh_types[ci], [r[ci] for r in veh_rows])
               for ci, k in enumerate(garage.VEH_COLUMNS)}
    empty = {k: ([] if k == garage.F else _col('int_array', [])) for k in garage.MAIN_COLUMNS}
    inv0 = {garage.K_INV_ID: garage.LUCIA, money.K_MAIN: main_obj, garage.K_VEH: veh_obj, money.K_SUBLISTS[1]: dict(empty),
            money.K_SUBLISTS[2]: dict(empty), money.K_SUBLISTS[3]: dict(empty), money.K_ITEMS: _col('int_array', items),
            money.K_PARENTS: _col('int64_array', parents)}
    recs = [(key, 0, gp.record(spec=model)) for model, _p, _s, key, _x in cars if key]
    recs = [(k, __import__('zlib').crc32(raw) & M32, raw) for k, _c, raw in recs]
    secs = [(money.SEC_INV, synth.code_section(money.SEC_INV, {garage.K_INVS: [inv0]})), (garage.SEC_VEH, gp.section(recs)),
            (fl.STATS, synth.stats_section([('int32', 'propertiesowned', 0, fl.STORY, po)]))]
    if ledger is not None:
        book = {money.LEDGER_PENDING: [], money.LEDGER_CHECKING: list(ledger), money.LEDGER_SAVINGS: []}
        secs.append((money.SEC_LEDGER, json.dumps({garage.SCRIPT: {fl.key(money.SEC_LEDGER): {'$0x45a134ec': book}}},
                                                  separators=(',', ':')).encode()))
    st = {pid: 15 for pid in REAL_ESTATE}
    st.update(states or {})
    for sec in (0x6df5d2cf, 0x7f587594):
        ids = [pid for pid in st if garage.PROPERTIES[pid]['section'] == sec]
        secs.append((sec, synth.code_section(sec, {garage.K_UNLOCK_IDS: _col('int_array', ids),
                                                   garage.K_UNLOCK_STATES: _col('int_array', [st[pid] for pid in ids])})))
    return synth.container(secs)


def fresh(n=30):
    """A save with no Real Estate garage and n game entries in the checking ledger."""
    return make_save(ledger=[game_entry(i + 1, 100, 1000 + 100 * i) for i in range(n)])


def unown(b, *pids, **kw):
    return garage.apply(b, {'properties': dict({'remove': ['%08x' % p for p in pids]}, **kw), 'experimental': True})


def give(b, *pids, **kw):
    # 1.62.0: a garage the game doesn't show (garage.py NOT_IN_GAME, the Ocean Beach garage) is given only with experimental
    # 1.65.0 (#544): a story-breaking property (GIVE_BREAKS_KINDS or NOT_IN_GAME) needs the per-item confirm giveStory too
    story = ['%08x' % p for p in pids if garage._give_breaks_story(p)]
    exp = {'experimental': True} if story else {}
    props = dict({'give': ['%08x' % p for p in pids]}, **kw)
    if story:
        props['giveStory'] = story
    return garage.apply(b, dict({'properties': props}, **exp))


def checking(b):
    return garage._ledger(fl.Save(b).text(money.SEC_LEDGER))[money.LEDGER_CHECKING]


def refused(test, code, fn, *a, **kw):
    with test.assertRaises(fl.FeatureError) as e:
        fn(*a, **kw)
    test.assertEqual(str(e.exception), code)
    return getattr(e.exception, 'detail', None)


class Data(unittest.TestCase):
    def test_only_the_twelve_real_estate_garages(self):
        self.assertEqual(len(REAL_ESTATE), 12)
        self.assertEqual(sorted(pid for pid in garage.PROPERTIES if garage._unown_refusal(pid) is None), REAL_ESTATE)
        for pid, why in ((0x82398b06, 'story_given'), (0x72254fb4, 'story_given'), (0xbb1c2bf6, 'story_given'),
                         (0x03a8c82a, 'story_given'), (0x6a1e2fa5, 'story_given'), (0xa5e222d4, 'edition'),
                         (0x3a65e599, 'edition'), (0x6b73f22b, 'edition'), (0x85e736e9, 'safehouse'),
                         (0x01c675fb, 'safehouse'), (0x398a64a7, 'story'), (0x93e591d7, 'impound'), (0x54b80379, 'unavailable')):
            self.assertEqual(garage._unown_refusal(pid), why, '%08x' % pid)


class GiveThenRemove(unittest.TestCase):
    def test_byte_for_byte_for_each_real_estate_garage(self):
        b = fresh()
        for pid in REAL_ESTATE:
            for ledger in (True, False):
                with self.subTest(pid='%08x' % pid, ledger=ledger):
                    g, _ = give(b, pid, ledger=ledger)
                    self.assertNotEqual(g, b)
                    self.assertEqual(len(checking(g)), 31 if ledger else 30)
                    r, log = unown(g, pid, ledger=ledger)
                    self.assertEqual(money.repad(r), b)
                    main = next(x for x in log if x.get('step') == 'property_remove')
                    self.assertEqual((main['origin'], main['evidence'], main['experimental'], main['tested']), ('given', 'guids', True, False))

    def test_several_in_one_edit(self):
        # 1.62.0: not the Ocean Beach garage any more, which is given only with experimental (garage.py NOT_IN_GAME)
        SECOND = 0x4b6dc92f
        b = fresh()
        g, _ = give(b, PERSISTENCE, MITCHEL, SECOND)
        self.assertEqual(sum(garage._sg_entry(e) for e in checking(g)), 3)
        r, _ = unown(g, PERSISTENCE, MITCHEL, SECOND)
        self.assertEqual(money.repad(r), b)
        r2, _ = unown(g, MITCHEL)                                   # one of three: the newest $0 entry goes
        ids = [e[money.K_ENTRY] for e in checking(r2) if garage._sg_entry(e)]
        self.assertEqual(ids, [31, 32])
        p = {x['id']: x for x in garage.read(r2)['properties']}
        self.assertFalse(p['%08x' % MITCHEL]['owned'])
        self.assertTrue(p['%08x' % PERSISTENCE]['owned'] and p['%08x' % SECOND]['owned'])

    def test_every_record_changed_is_in_the_log(self):
        g, _ = give(fresh(), PERSISTENCE)
        _, log = unown(g, PERSISTENCE)
        steps = [x.get('step') or x.get('what') for x in log]
        self.assertEqual(steps.count('property_row'), 3)            # the property, its container and its garage_0N
        for s in ('property_remove', 'property_parents', 'property_items', 'property_unlock', 'property_ledger'):
            self.assertIn(s, steps)
        self.assertTrue(any(x.get('label') == 'Properties owned' and x['to'] == x['from'] - 1 for x in log))

    def test_unlock_state_is_kept(self):
        # a garage not on sale yet (state 0): the give puts it at 15, the remove leaves 15 (the state of a garage on
        # sale), so that one value is all that differs from the original
        b = make_save(ledger=[game_entry(1, 100, 1000)], states={PERSISTENCE: 0})
        g, _ = give(b, PERSISTENCE)
        r, log = unown(g, PERSISTENCE)
        a, c = synth.sections(b), synth.sections(money.repad(r))
        sec = garage.PROPERTIES[PERSISTENCE]['section']
        self.assertEqual({h for h in a if a[h] != c[h]}, {sec})
        unlock = lambda x: garage._context(fl.Save(x), garage._view(fl.Save(x).text(money.SEC_INV)))['unlock'][PERSISTENCE][0][3]
        self.assertEqual((unlock(b), unlock(g), unlock(r)), (0, 15, 15))
        self.assertEqual(next(x for x in log if x.get('step') == 'property_unlock')['to'], 15)

    def test_a_full_ledger(self):
        # a give to a list of 100 drops the oldest entry, which a remove can't bring back: 99 entries are left
        b = fresh(100)
        g, _ = give(b, PERSISTENCE)
        self.assertEqual(len(checking(g)), 100)
        r, _ = unown(g, PERSISTENCE)
        self.assertEqual(checking(r), checking(b)[1:])
        a, c = synth.sections(b), synth.sections(r)
        self.assertEqual({h for h in a if a[h] != c[h]}, {money.SEC_LEDGER})

    def test_ledger_false_keeps_the_entry(self):
        g, _ = give(fresh(), PERSISTENCE)
        r, log = unown(g, PERSISTENCE, ledger=False)
        self.assertEqual(checking(r), checking(g))
        self.assertIsNone(next(x for x in log if x.get('step') == 'property_remove')['ledger'])

    def test_not_owned_is_a_clean_no_op(self):
        b = fresh()
        out, log = unown(b, PERSISTENCE)
        self.assertEqual(out, b)
        self.assertEqual([x.get('skipped') for x in log], ['not_owned'])
        g, _ = give(b, PERSISTENCE)
        r, _ = unown(g, PERSISTENCE)
        self.assertEqual(unown(r, PERSISTENCE)[0], r)                   # removing again changes nothing


class Refusals(unittest.TestCase):
    def test_story_edition_and_safehouse_properties(self):
        b = fresh()
        for pid in (0x82398b06, 0x72254fb4, 0xbb1c2bf6, 0x03a8c82a, 0x6a1e2fa5, 0xa5e222d4, 0x3a65e599, 0x85e736e9, 0x93e591d7, 0x54b80379):
            with self.subTest(pid='%08x' % pid):
                detail = refused(self, 'not_removable', unown, b, pid)
                self.assertIn(garage.property_label(pid), detail)
        # even when the story gave it in this very save
        g = make_save(props=[(0x03a8c82a, 10)], ledger=[], po=1)
        refused(self, 'not_removable', unown, g, 0x03a8c82a)

    def test_experimental_only(self):
        g, _ = give(fresh(), PERSISTENCE)
        refused(self, 'experimental_only', garage.apply, g, {'properties': {'remove': ['%08x' % PERSISTENCE]}})

    def test_given_and_removed_in_one_edit(self):
        refused(self, 'bad_request', garage.apply, fresh(),
                {'properties': {'give': ['%08x' % PERSISTENCE], 'remove': ['%08x' % PERSISTENCE]}, 'experimental': True})

    def test_unknown_property(self):
        refused(self, 'unknown_property', unown, fresh(), 0x12345678)

    def test_a_car_parked_in_it(self):
        g2 = make_save(props=[(PERSISTENCE, 2000)], cars=[('chavosxs', PERSISTENCE, 0, 0x4242, PERSISTENCE)],
                       ledger=[game_entry(1, 100, 1000)], po=1)
        detail = refused(self, 'garage_has_cars', unown, g2, PERSISTENCE)
        self.assertIn(garage.model_label(garage.J('chavosxs')), detail)
        self.assertIn('spot 1', detail)
        r = next(p for p in garage.read(g2)['properties'] if p['id'] == '%08x' % PERSISTENCE)['removal']
        self.assertEqual((r['removable'], r['why'], len(r['cars'])), (False, 'garage_has_cars', 1))
        self.assertEqual(len(garage.read(g2)['vehicles']), 1)             # nothing was deleted
        # once the car is out (here by the existing Remove of a car), the garage goes, in the same edit too
        r2, _ = garage.apply(g2, {'remove': ['%08x:0' % PERSISTENCE], 'properties': {'remove': ['%08x' % PERSISTENCE]},
                                  'experimental': True})
        rd = garage.read(r2)
        self.assertEqual(rd['vehicles'], [])
        self.assertFalse(next(p for p in rd['properties'] if p['id'] == '%08x' % PERSISTENCE)['owned'])
        self.assertEqual(synth.sections(r2)[money.SEC_INV], synth.sections(make_save())[money.SEC_INV])

    def test_a_car_that_belongs_to_it(self):
        # a phone-list car naming the garage in its Properties column keeps it too
        b = make_save(props=[(PERSISTENCE, 2000)], cars=[('tulip', None, 0, 0x4242, PERSISTENCE)],
                      ledger=[game_entry(1, 100, 1000)], po=1)
        detail = refused(self, 'garage_has_cars', unown, b, PERSISTENCE)
        self.assertIn('phone list', detail)

    def test_bought_in_the_game(self):
        # mounted the game's way (no Save Garage GUID block) with its purchase in a full history: bought, so it stays
        b = make_save(props=[(PERSISTENCE, 40)], ledger=[game_entry(1, 100, 50000), purchase(2, 34000, 16000)], po=1)
        r = next(p for p in garage.read(b)['properties'] if p['id'] == '%08x' % PERSISTENCE)['removal']
        self.assertEqual((r['origin'], r['evidence'], r['why']), ('bought', 'paid_entries', 'not_given_by_save_garage'))
        detail = refused(self, 'not_given_by_save_garage', unown, b, PERSISTENCE)
        self.assertIn('bought in the game', detail)

    def test_cant_tell(self):
        # the same rows, a full ledger without its purchase in it: it may have been bought before the oldest entry
        b = make_save(props=[(PERSISTENCE, 40)], ledger=[game_entry(i + 1, 100, 1000) for i in range(100)], po=1)
        r = next(p for p in garage.read(b)['properties'] if p['id'] == '%08x' % PERSISTENCE)['removal']
        self.assertEqual((r['origin'], r['why']), ('unknown', 'not_given_by_save_garage'))
        refused(self, 'not_given_by_save_garage', unown, b, PERSISTENCE)

    def test_given_by_the_ledger(self):
        # rows the game's way but a history from the start with no purchase in it: nothing was bought (another editor)
        b = make_save(props=[(PERSISTENCE, 40)], ledger=[game_entry(1, 100, 1000)], po=1)
        r = next(p for p in garage.read(b)['properties'] if p['id'] == '%08x' % PERSISTENCE)['removal']
        self.assertEqual((r['origin'], r['evidence'], r['removable']), ('given', 'full_history', True))
        out, _ = unown(b, PERSISTENCE)
        self.assertFalse(next(p for p in garage.read(out)['properties'] if p['id'] == '%08x' % PERSISTENCE)['owned'])
        # and the $0 entries Save Garage wrote, one for each garage owned
        b2 = make_save(props=[(PERSISTENCE, 40)], ledger=[game_entry(i + 1, 100, 1000) for i in range(99)]
                       + [json.loads(garage._ledger_entry(100, 1000))], po=1)
        r2 = next(p for p in garage.read(b2)['properties'] if p['id'] == '%08x' % PERSISTENCE)['removal']
        self.assertEqual((r2['origin'], r2['evidence']), ('given', 'zero_entries'))

    def test_no_car_goes_into_a_garage_that_goes(self):
        g, _ = give(fresh(), PERSISTENCE)
        refused(self, 'bad_spot', garage.apply, g, {'add': [{'model': 'c1e908d2', 'spot': '%08x:0' % PERSISTENCE}],
                                                    'properties': {'remove': ['%08x' % PERSISTENCE]}, 'experimental': True})

    def test_nothing_written_on_a_refusal(self):
        g2 = make_save(props=[(PERSISTENCE, 2000), (OCEAN, 2010)], cars=[('chavosxs', PERSISTENCE, 0, 0x4242, PERSISTENCE)],
                       ledger=[game_entry(1, 100, 1000)], po=2)
        before = bytes(g2)
        refused(self, 'garage_has_cars', unown, g2, PERSISTENCE, OCEAN)
        self.assertEqual(g2, before)


class ReadAndPreview(unittest.TestCase):
    def test_read_says_what_can_go(self):
        g, _ = give(fresh(), PERSISTENCE)
        r = garage.read(g)
        self.assertEqual(r['garageRemoval']['ledger'], {'zero': 1, 'paid': [], 'complete': True, 'entries': 31})
        self.assertTrue(r['garageRemoval']['experimental'])
        p = {x['id']: x for x in r['properties']}
        rm = p['%08x' % PERSISTENCE]['removal']
        self.assertEqual((rm['removable'], rm['origin'], rm['evidence'], rm['rows'], rm['cars']), (True, 'given', 'guids', 3, []))
        self.assertIsNone(p['%08x' % MITCHEL]['removal'])                 # not owned

    def test_preview_writes_nothing(self):
        g, _ = give(fresh(), PERSISTENCE)
        out = garage.unown_preview(g, ['%08x' % PERSISTENCE])
        self.assertTrue(out['ok'])
        self.assertTrue(any(x.get('step') == 'property_ledger' for x in out['log']))
        bad = garage.unown_preview(g, ['82398b06'])
        self.assertEqual((bad['ok'], bad['refused']), (False, 'not_removable'))

    def test_never_copied_to_another_save(self):
        g, _ = give(fresh(), PERSISTENCE)
        out = copyedits._garage(g, {'properties': {'give': ['%08x' % OCEAN], 'remove': ['%08x' % PERSISTENCE]}}, [])
        self.assertEqual(out['properties'], {'give': ['%08x' % OCEAN]})


class Api(unittest.TestCase):
    """POST /api/garage/remove-preview through the app's handler, without a server."""
    def setUp(self):
        import tempfile
        import app
        import test_api_guards as ag
        self.app, self.request = app, ag.request
        self.tmp = tempfile.TemporaryDirectory()
        self.b = give(fresh(), PERSISTENCE)[0]
        (pathlib.Path(self.tmp.name) / 'SARC0001').write_bytes(self.b)
        self.slot = {'file': ag.SLOT, 'inner': 'SARC0001', 'dir': self.tmp.name, 'modified': False}
        self.state = {'console': ag.CONSOLE, 'session': self.tmp.name, 'slots': [self.slot], 'localEdit': False}
        app.CACHE.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, body):
        from unittest.mock import patch
        with patch.dict(self.app.STATE, self.state):
            return self.request('POST', '/api/garage/remove-preview', dict(body, file=self.slot['file']))

    def test_preview(self):
        status, out = self.post({'properties': ['%08x' % PERSISTENCE]})
        self.assertEqual(status, 200)
        self.assertTrue(out['ok'])
        self.assertEqual((pathlib.Path(self.tmp.name) / 'SARC0001').read_bytes(), self.b)   # nothing written
        self.assertEqual(self.post({'properties': ['82398b06']})[1]['refused'], 'not_removable')
        status, out = self.post({'properties': 'x'})
        self.assertEqual((status, out.get('error')), (409, 'bad_request'))


class Page(unittest.TestCase):
    APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
    LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

    def test_the_edit_and_the_preview(self):
        a = self.APP
        self.assertIn("...(unown.length ? {remove: unown} : {})", a)
        self.assertIn("api('/api/garage/remove-preview', {file, properties: pids})", a)
        self.assertIn('data-ga-unown="${esc(p.id)}"', a)
        for code in ('not_removable', 'garage_has_cars', 'not_given_by_save_garage'):
            self.assertIn('save_%s:' % code, a)

    def test_words_in_every_language(self):
        sys.path.insert(0, str(ROOT / 'tests'))
        words = ('Remove a garage', 'Given by Save Garage', 'Bought in the game', 'Who gave it isn’t clear', 'Will be removed',
                 'Can be removed', 'Preview what changes', 'Checking what would change…',
                 'Nothing is written until you save. Saving would change these records:',
                 'That garage can’t be removed: the story or an edition gives it.',
                 'A car belongs to that garage. Move it to another garage in the game first, then download the save again.',
                 'That garage stays: the save doesn’t show that Save Garage gave it, so it may have been bought in the game.')
        self.assertEqual(len(self.LANGS), 15)
        for w in words:
            self.assertIn(w, self.APP, w)
            for code, d in self.LANGS.items():
                with self.subTest(code=code, w=w[:30]):
                    self.assertTrue(d.get(w))
                    self.assertNotIn('—', d[w])
        k = 'The bank history has a {0} Vice City Real Estate entry for every garage you own, so none was bought.'
        for code, d in self.LANGS.items():
            self.assertEqual(re.findall(r'\{\d+\}', d[k]), ['{0}'], code)


@unittest.skipUnless(os.path.exists(EARLY) and os.path.exists(MID), 'the owner\'s 24 Nov 2026 backup is not on this machine')
class Corpus(unittest.TestCase):
    def test_early_save_byte_for_byte(self):
        # the ten garages on sale (unlock state 15) come back byte for byte, ledger or not; 4b6dc92f and 242f09fb aren't
        # on sale yet in this save (state 0): the give puts them at 15 and the remove keeps that, nothing else differs
        b = open(EARLY, 'rb').read()
        s = fl.Save(b)
        ctx = garage._context(s, garage._view(s.text(money.SEC_INV)))
        for pid in REAL_ESTATE:
            for ledger in (True, False):
                with self.subTest(pid='%08x' % pid, ledger=ledger):
                    g, _ = give(b, pid, ledger=ledger)
                    r, log = unown(g, pid, ledger=ledger)
                    state = ctx['unlock'][pid][0][3]
                    if state == 15:
                        self.assertEqual(money.repad(r), b)
                    else:
                        a, c = synth.sections(b), synth.sections(money.repad(r))
                        self.assertEqual({h for h in a if a[h] != c[h]}, {garage.PROPERTIES[pid]['section']})

    def test_full_ledger_save(self):
        b = open(MID, 'rb').read()
        for pid in (PERSISTENCE, 0x4b6dc92f):
            g, _ = give(b, pid, ledger=False)
            self.assertEqual(money.repad(unown(g, pid, ledger=False)[0]), b)
            g, _ = give(b, pid)                                         # the give dropped the oldest of 100 entries
            r, _ = unown(g, pid)
            a, c = synth.sections(b), synth.sections(money.repad(r))
            self.assertEqual({h for h in a if a[h] != c[h]}, {money.SEC_LEDGER})
            self.assertEqual(checking(r), checking(b)[1:])


@unittest.skipUnless(os.path.exists(EDITED), 'the edited corpus save is not on this machine')
class EditedSave(unittest.TestCase):
    def test_given_ones_go_bought_ones_stay(self):
        b = open(EDITED, 'rb').read()
        r = {p['id']: p['removal'] for p in garage.read(b)['properties'] if p['owned'] and p['removal'] and p['removal']['reason'] is None}
        given = sorted(k for k, x in r.items() if x['origin'] == 'given')
        self.assertEqual(given, ['1d285cdb', '242f09fb', '3bb3ec12', 'ba1ca319'])
        self.assertTrue(all(x['why'] == 'not_given_by_save_garage' for k, x in r.items() if k not in given))
        out, log = unown(b, *(int(k, 16) for k in given))
        p = {x['id']: x for x in garage.read(out)['properties']}
        self.assertFalse(any(p[k]['owned'] for k in given))
        self.assertEqual(sum(1 for x in log if x.get('step') == 'property_ledger'), 4)   # its four $0 entries
        self.assertEqual(sum(garage._sg_entry(e) for e in checking(out)), 0)
        garage._view(fl.Save(out).text(money.SEC_INV))
        refused(self, 'not_given_by_save_garage', unown, b, MITCHEL)


if __name__ == '__main__':
    unittest.main()
