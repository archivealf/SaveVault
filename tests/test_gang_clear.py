"""Clear gang operations already found (gangs.py, THE SAFE SUBSET; 1.51.0, from pull request #128's follow-up by
NexusRisen, tested on a PS5 by him). Experimental.

Only a location the game has a record of, found in all three places (stats, Enterprises Status 0x10 with
TasksUnlocked, map flag 0x200), one of the 39, in step, with every item seen there taken, is offered; it is cleared the
way the game-written saves hold a cleared one (Status 0x8be / 0x8ba without 0x400, every Task resolved at Progress 1,
map flags 0x380 / 0x280, stats cleared with a hit, the counters recounted, never lowered). Tipped-only, unregistered
and partly looted locations are refused; no record or map entry is ever made; written twice, nothing changes; the
other sections stay byte for byte. Issue #116: a hideout stuck on an owned luxury watch is offered and its watch slot
taken. Synthetic saves; copies of the game-written saves when they are on this computer."""
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import checklist
import featurelib as fl
import gangs as G
import collectibles2 as K
import hideoutwatches as HW

ST = 'story000'
EXP = {'clear_found': 'all', 'experimental': True}
FOUND = 'compoundkoltbowlingalley'          # found, every seen item taken: offered (tipped: 0x3e, map 0x300)
UNTIPPED = 'compoundkoltstashhouse'         # found without a tip: offered (0x32, map 0x200)
TIPPED = 'compoundkoltabandonedhotel'       # a tip only: refused (not_found)
LOOT = 'compoundkoltandassociatesdocks'     # found, an item seen and not taken: refused (items_left)
WATCH = 'compoundguardiabrothersstagingpoint'   # issue #116: only its Crowex watch left, owned
WATSON = 'compoundlapolillanegrasafehouse'  # 1.52.1: only its Blanc & Giroux watch left, garment not mapped
CLEARED = 'compoundkoltworkvangarage'       # cleared by the game
STILT = 'compoundkingfishersstilthouse'     # not one of the 39: refused
OTHER = 0x13572468                          # an unrelated Discovery entry
TRAP = 'compoundpttyhouselockup'           # 1.55.0 (#116, 7 Dec 2026): robbed, recovering, only its watch left
PALMER = 'compoundlapolillanegrafishwarehouse'  # 1.57.0 (gangs.py PALMER): its Crowex watch left, maybe its safe too
SAFE, CROWEX, BG, BG_TRAP = 0x3825210a, 0xb0f0574a, 0x415c4713, 0xee789964


def o(n):
    return G._owner(n)


def build(watch_owned=True, watson=False, trap=None, extra_rows=(), extra_sections=(), palmer=None):
    """trap: None, or Southside Trap House as lulu1125088's 7 Dec 2026 save holds it (#116): robbed once, its one item
    (a Blanc & Giroux watch) not taken, the record's hit bit dropped while it recovers ({'recovery': False} leaves
    RecoveryTimestamp out, 'status' overrides 0x23e)."""
    st = {o(FOUND): (1, 0, 1, 1), o(UNTIPPED): (1, 0, 0, 0), o(TIPPED): (0, 0, 0, 0), o(LOOT): (1, 0, 0, 0),
          o(WATCH): (1, 0, 1, 3), o(CLEARED): (1, 1, 1, 1), o(STILT): (1, 0, 0, 0)}
    slots = {o(FOUND): [(G.SLOTS[1], SAFE, True)], o(LOOT): [(G.SLOTS[0], SAFE, False)],
             o(WATCH): [(G.SLOTS[0], SAFE, True), (G.SLOTS[1], SAFE, True), (G.SLOTS[2], CROWEX, False), (G.SLOTS[3], SAFE, True)],
             o(CLEARED): [(G.SLOTS[1], SAFE, True)]}
    if watson:                                  # as lulu1125088's save holds it: 3 items taken, the watch left
        st[o(WATSON)] = (1, 0, 3, 3)
        slots[o(WATSON)] = [(G.SLOTS[0], SAFE, True), (G.SLOTS[1], SAFE, True), (G.SLOTS[2], SAFE, True), (G.SLOTS[3], BG, False)]
    if trap is not None:
        st[o(TRAP)] = (1, 0, 1, 0)
        slots[o(TRAP)] = [(G.SLOTS[1], BG_TRAP, False)]
    if palmer is not None:                      # palmer: {'safe': taken or not}; as the game-written saves hold it
        st[o(PALMER)] = (1, 0, 0, 1 + palmer['safe'])
        slots[o(PALMER)] = [(G.SLOTS[0], SAFE, palmer['safe']), (G.SLOTS[1], 0x0368ccbe, False), (G.SLOTS[3], 0x15c91700, True)]
    rows, sums = [], {}
    for name, gang, *_ in G.LOCATIONS:
        h = o(name)
        d, c, hits, items = st.get(h, (0, 0, 0, 0))
        rows += [('bool', 'ganglocationdiscovered', 0, h, bool(d)), ('bool', 'ganglocationcleared', 0, h, bool(c)),
                 ('int32', 'successfulhits', 0, h, hits), ('int32', 'uniqueitemsfound', 0, h, items)]
        for q in G.SLOTS:
            sl = next((x for x in slots.get(h, []) if x[0] == q), None)
            rows += [('bool', G.B_SLOT_TAKEN, q, h, bool(sl and sl[2])), ('u32', G.B_SLOT_ITEM, q, h, sl[1] if sl else 0)]
        if gang:
            g = sums.setdefault(gang, [0, 0, 0, 0, 0])
            for i, v in enumerate((d, c, hits, items, bool(hits))):
                g[i] += v
    tot = [sum(g[i] for g in sums.values()) for i in range(5)]
    for key, q, _, _ in G.GANGS:
        g = sums.get(key, [0] * 5)
        rows += [('int32', b, q, ST, g[i]) for i, b in enumerate(('ganglocationsdiscovered', 'ganglocationscleared',
                                                                     'successfulhits', 'uniqueitemsfound', 'uniquehits'))]
    rows += [('int32', b, 'allgangs', ST, tot[i]) for i, b in enumerate(('ganglocationsdiscovered', 'ganglocationscleared',
                                                                          'successfulhits', 'uniqueitemsfound', 'uniquehits'))]
    for base in ('valuestolen', 'uniqueencounters', 'kills'):
        rows += [('int32', base, q, ST, 0) for _, q, _, _ in G.GANGS] + [('int32', base, 'allgangs', ST, 0)]
    rows += [('int32', 'successfulhits', 'allgangs', 'withpartner', 0)]
    rows += [('float', 'totalprogressmade', ln['qual'], ST, fl.pct32(tot[1], 39) if ln['key'] == 'gangs' else 0.0)
             for ln in checklist.LINES]
    rows += [('float', 'totalprogressmade', 0, ST, 0.0)] + list(extra_rows)

    def rec(name, status, tasks, unlocked=True, tip=True):
        r = {G.K_ID: o(name), G.K_STATUS: status, fl.key('TasksUnlocked'): unlocked,
             G.K_TASKS: [{G.K_ID: 0x1000 + i, G.K_TASK_PROGRESS: p, G.K_TASK_RESOLVED: res} for i, (p, res) in enumerate(tasks)]}
        if tip:
            r[G.K_TIP] = 0xc9e1fd05
        return r
    ent = {G.K_DATA: [rec(FOUND, 0x4be, [(1, True), (0, False)]), rec(UNTIPPED, 0x32, [], tip=False),
                      rec(TIPPED, 0x26, [], unlocked=False), rec(LOOT, 0x3e, [(0, False)]),
                      rec(WATCH, 0xbe, [(1, True), (1, True), (1, True), (0, False)]),
                      rec(CLEARED, 0x8be, [(1, True)]), rec(STILT, 0x3e, [])]
                     + ([rec(WATSON, 0xbe, [(1, True), (1, True), (1, True), (0, False)])] if watson else [])
                     + ([dict(rec(TRAP, trap.get('status', 0x23e), [(0, False)]), **{
                         fl.key('EngagedTimestamp'): 1574789982, fl.key('AttackedTimestamp'): 1574791302,
                         G.K_ROBBED: 1574791303, fl.key('CooldownTimestamp'): 0, fl.key('RestockTimestamp'): 1574964103,
                         **({G.K_RECOVERY: 1574964103} if trap.get('recovery', True) else {})})] if trap is not None else [])
                     + ([rec(PALMER, 0x3e, [(1, True), (int(palmer['safe']), palmer['safe']), (0, False)])] if palmer is not None else []),
           G.K_GANGS: [{G.K_ID: q, G.K_KNOWN: True} for _, q, _, _ in G.GANGS]}
    fs = [(o(FOUND), 0x700), (o(UNTIPPED), 0x200), (o(TIPPED), 0x100), (o(LOOT), 0x300), (o(WATCH), 0x300),
          (o(CLEARED), 0x380), (o(STILT), 0x300), (OTHER, 0xc0)] + ([(o(WATSON), 0x300)] if watson else []) \
        + ([(o(TRAP), 0x300)] if trap is not None else []) + ([(o(PALMER), 0x300)] if palmer is not None else [])
    dis = {G.K_DISCOVERED: [], G.K_CATS: [], G.K_FLAGSTATE: [{G.K_NAME: {'$data': '0x%08x' % h}, G.K_STATEFLAGS: f} for h, f in fs]}
    b = synth.container([(fl.STATS, synth.stats_section(rows)), (G.SEC_ENTERPRISES, synth.code_section(G.SEC_ENTERPRISES, ent)),
                         (G.SEC_DISCOVERY, synth.code_section(G.SEC_DISCOVERY, dis)), (0x3000010d, synth.empty_challenges())]
                        + list(extra_sections))
    owned = {'lucia': {HW.J(HW.LOCATION_GARMENT[WATCH][1])} if watch_owned else set(), 'jason': set()}
    return b, owned


def loc(r, name):
    return next(x for x in r['locations'] if x['id'] == fl.hexid(o(name)))


class GangClear(unittest.TestCase):
    def setUp(self):
        self.b, owned = build()
        p = mock.patch.object(HW, '_owned', return_value=(owned, {'lucia': set(), 'jason': set()}))
        p.start()
        self.addCleanup(p.stop)

    def test_what_is_offered(self):
        r = G.read(self.b)
        why = {n: loc(r, n)['clearWhy'] for n in (FOUND, UNTIPPED, TIPPED, LOOT, WATCH, CLEARED, STILT)}
        self.assertEqual(why, {FOUND: None, UNTIPPED: None, TIPPED: 'not_found', LOOT: 'items_left', WATCH: None,
                               CLEARED: 'cleared', STILT: 'not_counted'})
        self.assertEqual(loc(r, WATCH)['watch116'], [fl.hexid(G.SLOTS[2])])
        self.assertEqual(sorted(r['clearFound']['offered']), sorted(fl.hexid(o(n)) for n in (FOUND, UNTIPPED, WATCH)))
        self.assertTrue(all(x['clearWhy'] == 'no_record' for x in r['locations']
                            if x['counted'] and o(x['owner']) not in {o(n) for n in (FOUND, UNTIPPED, TIPPED, LOOT, WATCH, CLEARED)}))

    def test_unmapped_hideout_with_its_brand_owned(self):
        # 1.52.1 (lulu1125088 on #116, #138): Watson Bay Safehouse's watch garment isn't known; offered once both
        # characters own every Blanc & Giroux watch a game-written save has shown, else left as it was
        b, owned = build(watson=True)
        full = {w: owned[w] | set(HW._watches(w, 'blancgiroux')) for w in owned}
        with mock.patch.object(HW, '_owned', return_value=(full, {'lucia': set(), 'jason': set()})):
            x = loc(G.read(b), WATSON)
            self.assertEqual((x['clearWhy'], x['watch116'], x['watch116Basis']), (None, [fl.hexid(G.SLOTS[3])], 'brand'))
            self.assertEqual(loc(G.read(b), WATCH)['watch116Basis'], 'known')
            out, log = G.apply(b, EXP)
            self.assertIn(fl.hexid(o(WATSON)), [x['id'] for x in log if x['what'] == 'gang_clear'])
            after = loc(G.read(out), WATSON)
            self.assertTrue(after['cleared'] and after['inSync'])
            self.assertTrue(all(sl['taken'] for sl in after['items']))
            self.assertEqual(G.apply(out, EXP), (out, []))
        game = {h for h in HW._watches('jason', 'blancgiroux') if 'game' in HW.items.ITEMS[h]['tg']}
        short = dict(full, jason=full['jason'] - {sorted(game)[0]})           # Jason lacks one he could still be given
        with mock.patch.object(HW, '_owned', return_value=(short, {'lucia': set(), 'jason': set()})):
            self.assertEqual(loc(G.read(b), WATSON)['clearWhy'], 'items_left')
        with mock.patch.object(HW, '_owned', return_value=(owned, {'lucia': set(), 'jason': set()})):
            self.assertEqual(loc(G.read(b), WATSON)['clearWhy'], 'items_left')

    def test_watch_not_owned_is_refused(self):
        b, owned = build(watch_owned=False)
        with mock.patch.object(HW, '_owned', return_value=(owned, {'lucia': set(), 'jason': set()})):
            self.assertEqual(loc(G.read(b), WATCH)['clearWhy'], 'items_left')

    def test_clear_all(self):
        out, log = G.apply(self.b, EXP)
        self.assertEqual(sorted(x['id'] for x in log if x['what'] == 'gang_clear'), sorted(fl.hexid(o(n)) for n in (FOUND, UNTIPPED, WATCH)))
        ent = {e[G.K_ID]: e for e in fl.payload(fl.Save(out).text(G.SEC_ENTERPRISES), G.SEC_ENTERPRISES)[G.K_DATA]}
        self.assertEqual(ent[o(FOUND)][G.K_STATUS], 0x8be)                     # 0x4be: 0x400 gone, tip kept
        self.assertEqual(ent[o(UNTIPPED)][G.K_STATUS], 0x8ba)                  # 0x32: the game's untipped clear
        self.assertEqual(ent[o(WATCH)][G.K_STATUS], 0x8be)
        self.assertEqual([(t[G.K_TASK_PROGRESS], t[G.K_TASK_RESOLVED]) for t in ent[o(FOUND)][G.K_TASKS]], [(1, True), (1, True)])
        for n in (TIPPED, LOOT, CLEARED, STILT):                               # left as they were
            self.assertEqual(ent[o(n)], {e[G.K_ID]: e for e in fl.payload(fl.Save(self.b).text(G.SEC_ENTERPRISES),
                                                                           G.SEC_ENTERPRISES)[G.K_DATA]}[o(n)])
        dis = fl.payload(fl.Save(out).text(G.SEC_DISCOVERY), G.SEC_DISCOVERY)
        fs = {G._hash(e[G.K_NAME]): e[G.K_STATEFLAGS] for e in dis[G.K_FLAGSTATE]}
        self.assertEqual(len(dis[G.K_FLAGSTATE]), 8)                           # nothing appended
        self.assertEqual((fs[o(FOUND)], fs[o(UNTIPPED)], fs[o(WATCH)]), (0x380, 0x280, 0x380))
        self.assertEqual((fs[o(TIPPED)], fs[o(LOOT)], fs[OTHER]), (0x100, 0x300, 0xc0))
        st = synth.stats_of(out)
        for n in (FOUND, UNTIPPED, WATCH):
            self.assertTrue(st.value('ganglocationcleared', 0, o(n)))
            self.assertGreaterEqual(st.value('successfulhits', 0, o(n)), 1)
        self.assertTrue(st.value(G.B_SLOT_TAKEN, G.SLOTS[2], o(WATCH)))         # issue #116: the watch taken
        self.assertEqual(st.value('uniqueitemsfound', 0, o(WATCH)), 4)
        self.assertFalse(st.value(G.B_SLOT_TAKEN, G.SLOTS[0], o(LOOT)))
        r = G.read(out)
        self.assertEqual(r['checklist']['value'], 4)
        self.assertTrue(r['checklist']['percentConsistent'] and r['sectionsInSync'] and r['allGangs']['countersMatchLocations'])
        self.assertTrue(all(g['countersMatchLocations'] for g in r['gangs']))
        self.assertEqual(G.apply(out, EXP), (out, []))                         # written twice: nothing changes
        s0, s1 = fl.Save(self.b), fl.Save(out)
        self.assertEqual(s0.text(0x3000010d), s1.text(0x3000010d))

    def test_one_by_one_and_refusals(self):
        out, log = G.apply(self.b, {'clear_found': [fl.hexid(o(UNTIPPED))], 'experimental': True})
        self.assertEqual([x['id'] for x in log if x['what'] == 'gang_clear'], [fl.hexid(o(UNTIPPED))])
        self.assertFalse(loc(G.read(out), FOUND)['cleared'])
        for n in (TIPPED, LOOT, STILT):
            with self.assertRaises(fl.FeatureError) as e:
                G.apply(self.b, {'clear_found': [fl.hexid(o(n))], 'experimental': True})
            self.assertEqual(str(e.exception), 'gang_not_offered')
        self.assertEqual(G.apply(self.b, {'clear_found': [fl.hexid(o(CLEARED))], 'experimental': True}), (self.b, []))
        with self.assertRaises(fl.FeatureError) as e:
            G.apply(self.b, {'clear_found': 'all'})
        self.assertEqual(str(e.exception), 'gang_experimental_off')
        for bad in ({'clear_found': 'all', 'experimental': True, 'x': 1}, {'clear_found': 3, 'experimental': True}):
            with self.assertRaises(fl.FeatureError) as e:
                G.apply(self.b, bad)
            self.assertEqual(str(e.exception), 'bad_request')

    def test_with_the_counter_pick(self):
        out, log = G.apply(self.b, dict(EXP, counter_only=True))
        self.assertEqual(synth.stats_of(out).value('ganglocationscleared', 'allgangs'), 39)
        self.assertTrue(loc(G.read(out), FOUND)['cleared'])

    def test_hideout_watch_repair_has_nothing_left(self):
        out, _ = G.apply(self.b, EXP)
        r = G.read(out)
        self.assertTrue(all(sl['taken'] for sl in loc(r, WATCH)['items']))


class TrapHouse116(unittest.TestCase):
    """lulu1125088's Southside Trap House (#116, 7 Dec 2026, Save Garage 1.54.0), reproduced: the game dropped the hit
    bit while the robbed hideout recovers (Status 0x23e, successfulhits 1), which kept it out of the clear as out of
    step, and once she removed the watches the repair listed neither the garment nor the brand rule could offer it; its
    watch key is marked found by a bulk edit (gangs.py ROBBED AND RECOVERING, KEY MARKED)."""
    NONE = ({'lucia': set(), 'jason': set()}, {'lucia': set(), 'jason': set()})

    def brand(self):
        return ({w: set(HW._watches(w, 'blancgiroux')) for w in ('lucia', 'jason')}, self.NONE[1])

    def test_robbed_and_recovering_is_in_step(self):
        b, _ = build(trap={})
        with mock.patch.object(HW, '_owned', return_value=self.NONE):
            x = loc(G.read(b), TRAP)
            self.assertTrue(x['inSync'] and x['enterprise']['recovering'])
            self.assertEqual((x['hits'], x['enterprise']['hit'], x['clearWhy']), (1, False, 'items_left'))
            self.assertTrue(G.read(b)['sectionsInSync'])
            b2, _ = build(trap={'recovery': False})                       # no recovery: out of step as before
            self.assertEqual(loc(G.read(b2), TRAP)['clearWhy'], 'out_of_step')
            b3, _ = build(trap={'status': 0xbe})                          # the bit kept: in step either way
            self.assertTrue(loc(G.read(b3), TRAP)['inSync'])
        rec = {'hit': False, 'cleared': False, 'recovering': True}
        self.assertTrue(G.hit_in_step(rec, 1, False))
        self.assertFalse(G.hit_in_step(rec, 1, True))                     # the stats say cleared, the record doesn't
        self.assertFalse(G.hit_in_step(dict(rec, recovering=False), 1, False))
        self.assertFalse(G.hit_in_step({'hit': False, 'cleared': True, 'recovering': True}, 1, True))

    def check_cleared(self, b, out, log):
        self.assertEqual([x['id'] for x in log if x['what'] == 'gang_clear'], [fl.hexid(o(TRAP))])
        ent = {e[G.K_ID]: e for e in fl.payload(fl.Save(out).text(G.SEC_ENTERPRISES), G.SEC_ENTERPRISES)[G.K_DATA]}
        self.assertEqual(ent[o(TRAP)][G.K_STATUS], 0x8be)                  # 0x200 dropped: the settled cleared record
        self.assertEqual([(t[G.K_TASK_PROGRESS], t[G.K_TASK_RESOLVED]) for t in ent[o(TRAP)][G.K_TASKS]], [(1, True)])
        x = loc(G.read(out), TRAP)
        self.assertTrue(x['cleared'] and x['inSync'] and x['enterprise']['cleared'])
        self.assertEqual((x['items'], x['itemsFound'], x['mapFlags']), ([{'slot': fl.hexid(G.SLOTS[1]), 'item': 'Blanc & Giroux Watch', 'taken': True}], 1, '0x380'))
        r = G.read(out)
        self.assertTrue(r['sectionsInSync'] and all(g['countersMatchLocations'] for g in r['gangs']))
        self.assertEqual(next(g for g in r['gangs'] if g['key'] == 'ptty')['counters']['cleared'], 1)
        self.assertEqual(G.apply(out, {'clear_found': [fl.hexid(o(TRAP))], 'experimental': True}), (out, []))

    def test_cleared_on_the_brand_rule_before_the_watches_go(self):
        b, _ = build(trap={})
        with mock.patch.object(HW, '_owned', return_value=self.brand()):
            x = loc(G.read(b), TRAP)
            self.assertEqual((x['clearWhy'], x['watch116'], x['watch116Basis']), (None, [fl.hexid(G.SLOTS[1])], 'brand'))
            out, log = G.apply(b, {'clear_found': [fl.hexid(o(TRAP))], 'experimental': True})
            self.check_cleared(b, out, log)

    def test_cleared_on_the_marked_key_after_the_watches_go(self):
        b, _ = build(trap={})
        with mock.patch.object(HW, '_owned', return_value=self.NONE):
            self.assertEqual(loc(G.read(b), TRAP)['clearWhy'], 'items_left')        # no key marked: pick it up
            with mock.patch.object(G, '_watch_keys', return_value={TRAP: True}):
                x = loc(G.read(b), TRAP)
                self.assertEqual((x['clearWhy'], x['watch116Basis']), (None, 'key'))
                out, log = G.apply(b, {'clear_found': [fl.hexid(o(TRAP))], 'experimental': True})
                self.check_cleared(b, out, log)
        with mock.patch.object(HW, '_owned', side_effect=KeyError('no inventory')), \
                mock.patch.object(G, '_watch_keys', return_value={TRAP: True}):
            self.assertEqual(loc(G.read(b), TRAP)['watch116Basis'], 'key')        # the wardrobe unreadable: the key alone

    def test_the_key_read_and_a_save_edit_with_the_key_repair(self):
        # the collectibles section as collectibles2 reads it: the trap house's key (blancgiroux010) found with a bulk
        # edit's stamp. The key repair and the clear in one edit: the clear runs first, so the key stays found next to
        # the slot taken, as the game pairs them
        import collectibles2 as K
        import savedit
        import test_collectibles_155 as C
        key = K.WATCHES[dict(K.HIDEOUT_WATCHES)[TRAP]]
        coll = C.base.save(unique=C.swept([key]))
        rows = [('int32', 'numcollected', q, ST, 0) for q in ('collectiblesetscompleted', 0x3207163f, 'collectiblecards')]
        rows += [('int32', 'numcollected', 'collectibles', ST, 41)]
        b, _ = build(trap={}, extra_rows=rows,
                     extra_sections=[(K.SEC, fl.Save(coll).text(K.SEC)), (K.SPAWN, fl.Save(coll).text(K.SPAWN))])
        self.assertEqual(G._watch_keys_found(b), {TRAP})
        self.assertEqual([x['owner'] for x in K.read(b)['repairs']['hideoutWatches']['stuck']], [TRAP])
        rep = {'categories': [], 'repair': ['hideout_watches'], 'experimental': ['hideoutwatches']}
        with mock.patch.object(HW, '_owned', return_value=self.NONE):
            self.assertEqual(loc(G.read(b), TRAP)['watch116Basis'], 'key')
            out, log = savedit.apply(b, {'completion': {'gangs': {'clear_found': [fl.hexid(o(TRAP))], 'experimental': True},
                                                        'collectibles': rep}})
            self.assertTrue(loc(G.read(out), TRAP)['cleared'])
            self.assertEqual(C.entries(out, 'U', [key]), [(C.SWEEP, K.DONE)])  # left found
            self.assertEqual(K.read(out)['repairs']['hideoutWatches']['stuck'], [])
            alone, _ = savedit.apply(b, {'completion': {'collectibles': rep}})  # the key repair alone (1.55.0)
            self.assertEqual(C.entries(alone, 'U', [key]), [(0, 0)])
            self.assertEqual(loc(G.read(alone), TRAP)['clearWhy'], 'items_left')


P = '/home/helm/projects/gta-6-save/'
SAVES = [P + 'research_scratch/features/saves/A6a', P + 'research_scratch/features/saves/B7a', P + 'saves/SARC0001',
         P + 'saves/SARC0002', '/home/helm/sandbox/issue116/save/SARC0001']
LULU = '/home/helm/sandbox/untrusted/watches/x/SARC0001'   # lulu1125088's save attached to #116 (not in the repository)


@unittest.skipUnless(all(os.path.exists(p) for p in SAVES), 'the game-written saves are not on this computer')
class RealSaves(unittest.TestCase):
    def test_copies(self):
        for p in SAVES:
            with self.subTest(p):
                b = pathlib.Path(p).read_bytes()
                r0 = G.read(b)
                out, log = G.apply(b, EXP)
                r1 = G.read(out)
                n = sum(1 for x in r0['locations'] if x['canClear'] and x.get('watch116Basis') != 'give')   # PALMER: picked alone
                self.assertEqual(sum(1 for x in log if x['what'] == 'gang_clear'), n)
                self.assertEqual(sum(1 for x in r1['locations'] if x['counted'] and x['cleared']),
                                 sum(1 for x in r0['locations'] if x['counted'] and x['cleared']) + n)
                self.assertEqual(r1['sectionsInSync'], r0['sectionsInSync'])
                self.assertEqual(r1['allGangs']['countersMatchLocations'], r0['allGangs']['countersMatchLocations'])
                self.assertEqual(G.apply(out, EXP), (out, []))
                s0, s1 = fl.Save(b), fl.Save(out)
                changed = {e[0] for e, x, y in zip(s0.ents, s0.secs, s1.secs) if x != y}
                # gangs.py PALMER: a hideout whose watch the clear takes also gets its collectible key marked
                keyed = any(x.get('watchKeyMarked') for x in log)
                self.assertLessEqual(changed, {G.SEC_ENTERPRISES, G.SEC_DISCOVERY, fl.STATS} | ({K.SEC} if keyed else set()))

    def test_issue_116_save(self):
        b = pathlib.Path(SAVES[-1]).read_bytes()
        r = G.read(b)
        self.assertEqual(sorted(x['label'] for x in r['locations'] if x.get('watch116')),
                         ['Casa Guardia', 'Saber Shipping Facility', 'Watson Bay Safehouse'])   # 1.52.1: the unmapped one too
        self.assertEqual(loc(r, WATSON)['watch116Basis'], 'brand')
        out, _ = G.apply(b, EXP)
        self.assertEqual(HW.read(out)['locations'], [])                       # nothing left stuck on a watch
        self.assertEqual(HW.apply(out, {'locations': 'all'}), (out, []))

    @unittest.skipUnless(os.path.exists(LULU), "lulu1125088's save (#116, 6 Dec 2026) is not on this computer")
    def test_lulu_save(self):
        b = pathlib.Path(LULU).read_bytes()
        r = G.read(b)
        self.assertEqual([(x['label'], x['watch116Basis']) for x in r['locations'] if x.get('watch116')],
                         [('Watson Bay Safehouse', 'brand')])
        out, _ = G.apply(b, EXP)
        self.assertTrue(loc(G.read(out), WATSON)['cleared'])
        self.assertEqual(G.read(out)['sectionsInSync'], True)
        self.assertEqual(G.apply(out, EXP), (out, []))


if __name__ == '__main__':
    unittest.main()
