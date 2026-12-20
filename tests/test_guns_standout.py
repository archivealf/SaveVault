"""Standout weapons (1.53.1, guns.py STANDOUT WEAPONS; vyriith's Xbox saves from just before and just after picking up
Lyle's H&L .38 Revolver, save-garage #156). The game's pickup changed, and Save Garage writes, exactly:
1. the kit row (0xb45b016e, qty 1, slot 0x27608c92) under the H&L .38 of BOTH characters: equipped on the character the
   save was made as (Jason), whose kit in use on that gun (0xd65874c6) went true -> false; not equipped for Lucia;
2. the award id 0x4d6ecbbf appended to both characters' AwardIds ($0x767f4a33 / $0x1234eb01), 1 to $0x1085b437;
3. the kit appended to the compendium's weapons ($0x1b02caf4[5].$0x872289a1, its flag 1);
4. its unlock state 0 -> 15 (0x6df5d2cf $0xd681b464).
Checked on synthetic saves shaped like the game's (and on the owner's game-written saves where they are): nothing else
in those sections changes, applying again changes nothing, an award id is never written twice, and what can't be
written the way the game writes it is refused. The award ids come from the game's award catalogue (weaponawards.py)."""
import json
import os
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import compendium
import copyedits
import featurelib as fl
import guns
import money as M
import savedit
import teleport
import weaponawards
import weaponunlocks as wu
from test_guns_copy_recipes import col, make_save
from test_variant_unlock_states import A, B, C, D, unlock_section

ROOT = pathlib.Path(__file__).resolve().parents[1]
J = M.joaat
LYLE, LYLE_AWARD, REVOLVER, KS = 0xb45b016e, 0x4d6ecbbf, 0xb0942fb7, 0x27608c92
RIDE_FREE, RIDE_FREE_AWARD = 0xdd6a1fb3, 0x27aea44a        # another standout finish of the H&L .38
LITTLE_FRIEND = 0x555e2464                                  # on the Wortham W-10, which nobody has here
JASON_KIT = 0xd65874c6                                      # the kit Jason had in use on the gun in vyriith's save
BASE_KIT = J('weaponkit_revolver_civilian_001')
REVOLVER_SPEC = J('weaponspec_revolver_civilian_default')
K_AW, K_IDS, K_CNT = '$0x767f4a33', '$0x1234eb01', '$0x1085b437'
OTHER_AWARDS = [0xbc4dc457, 0xc3366103, 0x35dacc09]         # awards already in the save (not weapons)
REAL = ['/home/helm/projects/gta-6-save/saves/SARC0005',
        '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005',
        '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0001/SARC0001']


def player(model):
    """PlayerPed and ScriptInitialSpawn as the game writes them (teleport.py reads the character from both)."""
    signed = model - (1 << 32) if model >= 1 << 31 else model
    p = '{"$x":-3170.608154,"$y":-6655.684082,"$z":3.280289}'
    ped = ('{"$0x7a47cb05":{"$0xe528fe31":{"$0x4e97df33":%d,"$0x0c928991":%s,"$0x2b1468f0":true,"$0x0834e1d0":155.306183,'
           '"$0x4802abf7":100.000000,"$0x1ab99a0d":772601983,"$0x1b02caf4":[]}}}' % (model, p)).encode()
    spawn = ('{"$0x24d043f2":{"$0xec2a7ce9":{"$0x45a134ec":{"$0xdee94c27":{"$0x2118c848":%s,"$0x72f469e2":%d,'
             '"$0xf9c3b122":0,"$0x353ff1e9":0,"$0xebc4f380":0.000000,"$0x98775f68":1568021826,"$0x6bc7b5af":false,'
             '"$0x5e5ae6ce":1795510198},"$0x9e1e8a1b":[{"$0x5f0b1a1e":0,"$0x0d9b8d5c":0}]}}}}' % (p, signed)).encode()
    return [(teleport.PED, ped), (teleport.SPAWN, spawn)]


def pickup_save(active='jason', lucia_gun=True, jason_gun=True, lucia_awards=None, jason_awards=None, lucia_kits=(),
                with_player=True, unlocks=((LYLE, 0), (RIDE_FREE, 0))):
    """vyriith's save just before the pickup, in small: both characters have the H&L .38 (Lucia its base kit in use,
    Jason the base kit and 0xd65874c6 in use), AwardIds with other awards in them, the compendium without the kit, the
    unlock lists with it at 0, and PlayerPed / ScriptInitialSpawn naming the character the save was made as."""
    lw = [(REVOLVER, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], [(-1, BASE_KIT, KS, 1, True)] + list(lucia_kits))]
    jw = [(REVOLVER, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['jason'],
           [(-1, BASE_KIT, KS, 1, False), (-1, JASON_KIT, KS, 1, True)])]
    b = make_save(lucia_w=lw if lucia_gun else (), jason_w=jw if jason_gun else (), comp_weapons=[REVOLVER_SPEC, BASE_KIT])
    s = fl.Save(b)
    secs = [(e[0], t) for e, t in zip(s.ents, s.secs)]
    out = []
    for h, t in secs:
        if h == M.SEC_INV:
            pl = json.loads(t)
            invs = pl[fl.CODE][fl.key(M.SEC_INV)][guns.K_INVS]
            for inv, ids in zip(invs, (OTHER_AWARDS if lucia_awards is None else lucia_awards,
                                       OTHER_AWARDS[:2] if jason_awards is None else jason_awards)):
                inv[K_AW] = {K_IDS: col('int_array', ids), K_CNT: col('int_array', [1] * len(ids))}
            t = json.dumps(pl, separators=(',', ':')).encode()
        out.append((h, t))
    out += [(A, unlock_section(A, 0, [(0x11111111, 15)] + list(unlocks))), (B, unlock_section(B, 1, [(0x33333333, 9)])),
            (C, unlock_section(C, 2, [])), (D, unlock_section(D, 3, []))]
    if with_player:
        out += player(fl.joaat('player_' + active))
    return synth.container(out)


def section(b, h):
    return json.loads(fl.Save(b).text(h))[fl.CODE][fl.key(h)]


def inventories(b):
    return section(b, M.SEC_INV)[guns.K_INVS]


def awards(inv):
    aw = inv[K_AW]
    return [x & fl.M32 for x in aw[K_IDS].get('$data', [])], aw[K_CNT].get('$data', [])


def unlock_states(b):
    out = {}
    for h in (A, B, C, D):
        pl = section(b, h)
        out.update(zip([x & fl.M32 for x in pl[wu.K_IDS].get('$data', [])], pl[wu.K_STATES].get('$data', [])))
    return out


def comp_weapons(b):
    return dict(compendium._lists(fl.Save(b).text(compendium.SEC)).get(compendium.T_WEAPONS, []))


def kit_rows(b, who, gun=REVOLVER):
    """{kit: (slot, qty, equipped)} under the character's gun row."""
    inv = inventories(b)[guns.NTH[who]]
    view = guns._view(inv, who)
    qty, flag = guns._column(inv[M.K_MAIN][guns.Q], False), guns._column(inv[M.K_MAIN][guns.F], True)
    g = next(r for r in view['rows'] if r['list'] == 3 and r['item'] == gun and r['slot'] == guns.OWNED_SLOT)
    return {r['item']: (r['slot'], qty[r['pos']], flag[r['pos']]) for r in view['rows'] if r['parent_guid'] == g['guid']}


def check_pickup(test, before, after, kit, award, slot, active):
    """after is before plus exactly what picking the kit up writes (the four changes above), for both characters."""
    sb, sa = fl.Save(before), fl.Save(after)
    changed = {e[0] for e, t0, t1 in zip(sb.ents, sb.secs, sa.secs) if t0 != t1}
    test.assertEqual(len(sb.ents), len(sa.ents))
    test.assertTrue({M.SEC_INV, compendium.SEC} <= changed, changed)
    # stats: the compendium's counters (studied.weapons), as compendium.py keeps them when the list grows
    test.assertTrue(changed <= {M.SEC_INV, compendium.SEC, M.SEC_STAT, A, B}, changed)
    i0, i1 = section(before, M.SEC_INV), section(after, M.SEC_INV)
    test.assertEqual({k: v for k, v in i0.items() if k != guns.K_INVS}, {k: v for k, v in i1.items() if k != guns.K_INVS})
    test.assertEqual(i0[guns.K_INVS][2:], i1[guns.K_INVS][2:])
    for who, n in guns.NTH.items():
        a, z = i0[guns.K_INVS][n], i1[guns.K_INVS][n]
        ids0, c0 = awards(a)
        ids1, c1 = awards(z)
        if award in ids0:
            test.assertEqual((ids1, c1), (ids0, c0), who)
        else:
            test.assertEqual(ids1, ids0 + [award], who)                         # appended once, at the end
            test.assertEqual(c1, c0 + [1], who)
        test.assertEqual(ids1.count(award), 1, who)
        k0, k1 = kit_rows(before, who, weaponawards.AWARDS[kit][1]), kit_rows(after, who, weaponawards.AWARDS[kit][1])
        if kit in k0:
            test.assertEqual(k0, k1, who)
            continue
        test.assertEqual(k1[kit], (slot, 1, who == active), who)
        for k, (sl, q, eq) in k0.items():                                       # the kit in use on that gun is put away
            test.assertEqual(k1[k], (sl, q, False if who == active else eq), (who, hex(k)))
        test.assertEqual(set(k1), set(k0) | {kit})
        test.assertEqual(sum(1 for r in k1.values() if r[2]), 1 if who == active else sum(1 for r in k0.values() if r[2]))
        rest0, rest1 = dict(a), dict(z)
        for d in (rest0, rest1):
            for k in (K_AW, M.K_MAIN, M.K_ITEMS, M.K_PARENTS):
                d.pop(k)
        test.assertEqual(rest0, rest1, who)                                     # nothing else in the inventory
        v0, v1 = guns._view(a, who), guns._view(z, who)
        test.assertEqual(len(v1['rows']), len(v0['rows']) + 1, who)
    c0, c1 = comp_weapons(before), comp_weapons(after)
    test.assertNotIn(kit, c0)
    test.assertEqual(c1, {**c0, kit: 1})
    test.assertEqual(list(c1)[-1], kit)                                         # appended
    u0, u1 = unlock_states(before), unlock_states(after)
    if kit in u0:
        test.assertEqual(u1, {**u0, kit: u0[kit] | 15})


class Table(unittest.TestCase):
    def test_lyles_award_from_the_games_catalogue(self):
        self.assertEqual(weaponawards.AWARDS[LYLE], (LYLE_AWARD, REVOLVER, KS))
        self.assertEqual(guns.STANDOUT[LYLE][0], 0x4d6ecbbf)

    def test_every_standout_weapon_has_its_own_award(self):
        self.assertEqual(len(weaponawards.AWARDS), 66)                  # 65 reward and ex-con kits, and Gil's Kalinga .50 (1.56.0)
        awards_ = [a for a, _, _ in weaponawards.AWARDS.values()]
        self.assertEqual(len(set(awards_)), len(awards_))
        src = (ROOT / 'engine' / 'weaponawards.py').read_text('utf-8')
        for k in weaponawards.AWARDS:
            name = re.search(r'0x%08x: \(.*\),\s+# (\S+)' % k, src).group(1)
            self.assertRegex(name, r'^weaponkit_.*_(reward|excon)_|^weaponkit_pistol_fiftycal_character_gil_01$', hex(k))
            self.assertEqual(J(name), k)

    def test_generator_in_step_when_the_game_file_is_here(self):
        zmt = pathlib.Path('/home/helm/sandbox/gamefiles/work/itemdb/catalog_awards_sp.zmt')
        if not zmt.is_file():
            self.skipTest("the owner's copy of the game's award catalogue")
        import importlib.util
        spec = importlib.util.spec_from_file_location('gen_weaponawards', ROOT / 'tools' / 'gen_weaponawards.py')
        gen_weaponawards = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gen_weaponawards)
        table, names = gen_weaponawards.build(zmt)
        self.assertEqual(gen_weaponawards.render(table, names), (ROOT / 'engine' / 'weaponawards.py').read_text('utf-8'))


class Pickup(unittest.TestCase):
    def test_vyriiths_diff(self):
        b = pickup_save()
        st = guns.read(b)['standout']
        self.assertEqual((st['active'], st['problem'], st['owned']), ('jason', None, 0))
        lyle = next(w for w in st['weapons'] if w['id'] == 'b45b016e')
        self.assertEqual((lyle['state'], lyle['label'], lyle['award'], lyle['gun'], lyle['rows']),
                         ('ready', "Lyle's H&L .38", '4d6ecbbf', 'b0942fb7', 2))
        out, log = guns.apply(b, {'standout': ['b45b016e']})
        check_pickup(self, b, out, LYLE, LYLE_AWARD, KS, 'jason')
        self.assertEqual(kit_rows(out, 'jason'), {BASE_KIT: (KS, 1, False), JASON_KIT: (KS, 1, False), LYLE: (KS, 1, True)})
        self.assertEqual(kit_rows(out, 'lucia'), {BASE_KIT: (KS, 1, True), LYLE: (KS, 1, False)})
        self.assertEqual(awards(inventories(out)[0]), (OTHER_AWARDS + [LYLE_AWARD], [1, 1, 1, 1]))
        self.assertEqual(awards(inventories(out)[1]), (OTHER_AWARDS[:2] + [LYLE_AWARD], [1, 1, 1]))
        self.assertEqual(unlock_states(out)[LYLE], 15)
        self.assertEqual(unlock_states(out)[RIDE_FREE], 0)
        entries = {x['character']: x for x in log if x.get('standout')}
        self.assertEqual(set(entries), {'lucia', 'jason'})
        self.assertTrue(entries['jason']['equipped'])
        self.assertFalse(entries['lucia']['equipped'])
        self.assertEqual(entries['lucia']['names'], ["Lyle's H&L .38"])
        self.assertEqual(guns.read(out)['standout']['owned'], 1)

    def test_idempotent(self):
        b = pickup_save()
        out, _ = guns.apply(b, {'standout': ['b45b016e']})
        again, log = guns.apply(out, {'standout': ['b45b016e']})
        self.assertEqual(again, out)
        self.assertFalse(log)
        every, _ = guns.apply(out, {'standout': 'all'})                         # the other H&L .38 finishes
        again, log = guns.apply(every, {'standout': 'all'})
        self.assertEqual(again, every)
        self.assertFalse(log)

    def test_made_as_lucia(self):
        b = pickup_save(active='lucia')
        out, _ = guns.apply(b, {'standout': ['b45b016e']})
        check_pickup(self, b, out, LYLE, LYLE_AWARD, KS, 'lucia')
        self.assertEqual(kit_rows(out, 'lucia'), {BASE_KIT: (KS, 1, False), LYLE: (KS, 1, True)})
        self.assertEqual(kit_rows(out, 'jason')[JASON_KIT], (KS, 1, True))          # Jason's finish in use stays
        self.assertEqual(kit_rows(out, 'jason')[LYLE], (KS, 1, False))

    def test_through_savedit(self):
        b = pickup_save()
        out, _ = savedit.apply(b, {'guns': {'standout': ['b45b016e']}})
        check_pickup(self, b, out, LYLE, LYLE_AWARD, KS, 'jason')

    def test_award_never_twice(self):
        # Lucia already has the award (but not the kit): the row is added, the award isn't written again
        b = pickup_save(lucia_awards=OTHER_AWARDS + [LYLE_AWARD])
        out, log = guns.apply(b, {'standout': ['b45b016e']})
        check_pickup(self, b, out, LYLE, LYLE_AWARD, KS, 'jason')
        self.assertEqual(awards(inventories(out)[0]), (OTHER_AWARDS + [LYLE_AWARD], [1, 1, 1, 1]))
        self.assertEqual({x['character']: x['awards'] for x in log if x.get('standout')}, {'lucia': 0, 'jason': 1})

    def test_one_character_already_has_it(self):
        # Lucia has the kit and the award: only Jason gets the row and the award
        b = pickup_save(lucia_awards=[LYLE_AWARD], lucia_kits=[(-1, LYLE, KS, 1, False)])
        out, log = guns.apply(b, {'standout': ['b45b016e']})
        check_pickup(self, b, out, LYLE, LYLE_AWARD, KS, 'jason')
        self.assertEqual({x['character'] for x in log if x.get('standout')}, {'jason'})

    def test_empty_award_list(self):
        b = pickup_save(jason_awards=[])
        out, _ = guns.apply(b, {'standout': ['b45b016e']})
        self.assertEqual(awards(inventories(out)[1]), ([LYLE_AWARD], [1]))

    def test_two_for_one_gun_the_last_is_in_use(self):
        b = pickup_save()
        out, _ = guns.apply(b, {'standout': ['dd6a1fb3', 'b45b016e']})
        jason = kit_rows(out, 'jason')
        self.assertEqual(sum(1 for r in jason.values() if r[2]), 1)
        self.assertTrue(jason[LYLE][2])                                              # picked up in turn: the last one is in use
        self.assertFalse(any(r[2] for k, r in kit_rows(out, 'lucia').items() if k in (LYLE, RIDE_FREE)))
        for inv in inventories(out)[:2]:
            ids, _ = awards(inv)
            self.assertEqual(ids[-2:], [RIDE_FREE_AWARD, LYLE_AWARD])
        again, log = guns.apply(out, {'standout': ['b45b016e', 'dd6a1fb3']})
        self.assertEqual(again, out)

    def test_all_writes_only_the_ready_ones(self):
        b = pickup_save()
        st = guns.read(b)['standout']
        ready = sorted(w['id'] for w in st['weapons'] if w['state'] == 'ready')
        self.assertIn('b45b016e', ready)
        self.assertNotIn('555e2464', ready)                                          # no W-10 for either
        lf = next(w for w in st['weapons'] if w['id'] == '555e2464')
        self.assertEqual((lf['state'], lf['needs']), ('needs_gun', ['Lucia', 'Jason']))
        out, log = guns.apply(b, {'standout': 'all'})
        self.assertFalse([w for w in guns.read(out)['standout']['weapons'] if w['state'] == 'ready'])
        self.assertEqual(guns.read(out)['standout']['owned'], len(ready))
        for inv in inventories(out)[:2]:
            ids, cnt = awards(inv)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(len(ids), len(cnt))


class Refused(unittest.TestCase):
    def assertRefused(self, b, choice, why, detail=None):
        with self.assertRaises(fl.FeatureError) as e:
            guns.apply(b, choice)
        self.assertEqual(str(e.exception), why)
        if detail:
            self.assertIn(detail, e.exception.detail)

    def test_not_a_standout_weapon(self):
        self.assertRefused(pickup_save(), {'standout': ['12345678']}, 'not_offered')
        self.assertRefused(pickup_save(), {'standout': [fl.hexid(BASE_KIT)]}, 'not_offered')

    def test_bad_requests(self):
        for bad in ('some', ['xyz'], [1], {'jason': ['b45b016e']}, 'b45b016e'):
            self.assertRefused(pickup_save(), {'standout': bad}, 'bad_request')

    def test_gun_missing(self):
        b = pickup_save(lucia_gun=False)
        lyle = next(w for w in guns.read(b)['standout']['weapons'] if w['id'] == 'b45b016e')
        self.assertEqual((lyle['state'], lyle['needs']), ('needs_gun', ['Lucia']))
        self.assertRefused(b, {'standout': ['b45b016e']}, 'not_offered', 'Lucia')
        self.assertRefused(pickup_save(), {'standout': ['555e2464']}, 'not_offered', 'W-10')
        out, log = guns.apply(b, {'standout': 'all'})                                # nothing ready: nothing written
        self.assertEqual(out, b)

    def test_no_character_in_the_save(self):
        b = pickup_save(with_player=False)
        st = guns.read(b)['standout']
        self.assertEqual((st['active'], st['problem']), (None, 'standout_character'))
        self.assertRefused(b, {'standout': ['b45b016e']}, 'standout_character')

    def test_gun_row_with_something_else_under_it(self):
        b = pickup_save(jason_gun=True, lucia_kits=[(-1, 0x12121212, 0x34343434, 1, False)])
        lyle = next(w for w in guns.read(b)['standout']['weapons'] if w['id'] == 'b45b016e')
        self.assertEqual(lyle['state'], 'layout')
        self.assertRefused(b, {'standout': ['b45b016e']}, 'not_offered')

    def test_award_ids_not_as_the_game_writes_them(self):
        b = pickup_save()
        s = fl.Save(b)
        t = s.text(M.SEC_INV).replace(b'"$0x1085b437":{"$content":"int_array","$data":[1,1]}', b'"$0x1085b437":{"$content":"int_array","$data":[1]}')
        self.assertNotEqual(t, s.text(M.SEC_INV))
        s.set_text(M.SEC_INV, t)
        bad = s.build()
        self.assertEqual(guns.read(bad)['standout']['problem'], 'guns_layout')
        self.assertRefused(bad, {'standout': ['b45b016e']}, 'guns_layout')


class CopyEdits(unittest.TestCase):
    def test_copied_where_ready(self):
        dst = pickup_save()
        skipped = []
        out = copyedits._guns(dst, {'standout': ['b45b016e', '555e2464']}, skipped)
        self.assertEqual(out, {'standout': ['b45b016e']})
        self.assertEqual(skipped, [{'part': 'guns', 'label': 'Standout weapons', 'why': 'not_offered', 'count': 1}])
        self.assertEqual(copyedits.count({'guns': {'standout': ['b45b016e', 'dd6a1fb3']}}), 2)


class Page(unittest.TestCase):
    # 1.57.0 (GitHub #271): the Standout and Legendary weapons lists are one Standout weapons list
    # (test_gunlists_271.py has its own strings)
    EN = ['Standout weapons', 'Fill ammo, add guns, standout weapons, finishes and parts.',
          '{0} standout weapons can be added.', '{0} standout weapon can be added.', '{0} standout weapons picked.',
          'Standout weapons added (Lucia and Jason)', 'Standout weapons added (Lucia)', 'Standout weapons added (Jason)',
          'These need their gun first, for Lucia, Jason or both:',
          'This save doesn’t say which character it was made as, so standout weapons can’t be added to it. Try a save the game wrote itself.',
          'tested on a PS5',
          'Marked tested on a PS5: it showed up in the game after Save Garage added it. The others aren’t tested on a PS5 yet. Marked edition: the game may only honour it on the edition that comes with it. Marked not seen in a game save: only edited saves have shown it so far.']

    def test_behind_the_switch_and_translated(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        sec = js[js.index('  function standoutSection('):js.index('  function setStandout(')]
        self.assertIn('Thanks to vyriith', sec)
        self.assertIn('As picking it up does: Lucia and Jason both get it, the way the game writes a pickup', sec)
        self.assertIn("${expOn ? standout : ''}", js)
        self.assertIn("riskTag('experimental')", sec)
        engine = (ROOT / 'engine' / 'guns.py').read_text('utf-8')
        for s in self.EN:
            if s.startswith('Standout weapons added ('):
                self.assertTrue(s in js or "'Standout weapons added (%s)' % NAME[who]" in engine, s)
                continue
            self.assertTrue(s.split('{0}')[-1].replace('H&L', 'H&amp;L') in js, s)
            self.assertNotIn('—', s)
        self.assertIn("T('tested on a PS5')", js)
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
                self.assertEqual(re.findall(r'\{\d\}', s), re.findall(r'\{\d\}', d[s]), (f.name, s))
        self.assertEqual(len(list((ROOT / 'ui' / 'i18n').glob('*.json'))), 15)


class RealSaves(unittest.TestCase):
    """The owner's game-written saves (skipped where they aren't): Lyle's H&L .38 written as vyriith's pickup was."""
    def test_lyle_on_real_saves(self):
        n = 0
        for p in REAL:
            if not os.path.isfile(p):
                continue
            b = open(p, 'rb').read()
            st = guns.read(b)['standout']
            lyle = next((w for w in st['weapons'] if w['id'] == 'b45b016e'), None)
            if st['problem'] or not lyle or lyle['state'] != 'ready':
                continue
            out, _ = guns.apply(b, {'standout': ['b45b016e']})
            check_pickup(self, b, out, LYLE, LYLE_AWARD, KS, st['active'])
            again, log = guns.apply(out, {'standout': ['b45b016e']})
            self.assertEqual(again, out)
            n += 1
        if not n:
            self.skipTest("the owner's game-written saves")


if __name__ == '__main__':
    unittest.main()
