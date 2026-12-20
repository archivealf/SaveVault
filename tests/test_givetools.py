import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401
import featurelib as fl
import givetools as GT
import guns
import money as M
import savedit
import test_outfits as T
import weaponunlocks as wu
from test_variant_unlock_states import A, B, C, D, unlock_section

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402

SNAP, KEY, AWARD = fl.joaat('tool_snap_gun'), fl.joaat('tool_key_cloner'), 0x38da323f
KEY_AWARD, KEY_EXTRA = 0x8970c92f, 0x05be160e
SLOT = fl.joaat('slotid_tool')
CROWBAR = fl.joaat('tool_crowbar')
K_AW, K_IDS, K_CNT = guns.K_AWARDS, guns.K_AWARD_IDS, guns.K_AWARD_COUNTS
OTHER = [0x11112222, 0x33334444]
PICK = {'experimental': True, 'give': ['snapgun']}


def col(kind, vals):
    return {'$content': kind, '$data': vals} if vals else {'$content': kind}


def tool_save(lucia_has=False, jason_has=False, lucia_award=False, acquired=False, unique=8, with_acquired=True):
    b = T.save()
    s = fl.Save(b)
    pl = json.loads(s.text(M.SEC_INV))
    invs = pl[fl.CODE][fl.key(M.SEC_INV)][guns.K_INVS]
    for nth, inv in enumerate(invs):
        inv[K_AW] = {K_IDS: col('int_array', OTHER + ([AWARD] if nth == 0 and lucia_award else [])),
                     K_CNT: col('int_array', [1] * (len(OTHER) + (1 if nth == 0 and lucia_award else 0)))}
    s.set_text(M.SEC_INV, json.dumps(pl, separators=(',', ':')).encode())
    b = s.build()
    for who, has in (('lucia', lucia_has), ('jason', jason_has)):
        s = fl.Save(b)
        t = s.text(M.SEC_INV)
        _, invs = guns._inventories(t)
        root = guns._view(invs[guns.NTH[who]], who)['root']
        batch = M.RowBatch(t, guns.NTH[who])
        p = batch.parent_index(root)
        batch.add_row(p, CROWBAR, SLOT, 1)
        if has:
            batch.add_row(p, SNAP, SLOT, 1)
        s.set_text(M.SEC_INV, batch.flush())
        b = s.build()
    stats = [('int32', 'numused', 'adrenaline', 'story000', 4), ('u8', 'uniqueequipmentacquired', 0, 'story000', unique),
             ('bool', 'acquired', 'keycloner', 'story000', False), ('bool', 'acquired', 'slimjim', 'story000', True)]
    if with_acquired:
        stats.append(('bool', 'acquired', 'snapgun', 'story000', acquired))
    s = fl.Save(b)
    secs = [(e[0], synth.stats_section(stats) if e[0] == M.SEC_STAT else t) for e, t in zip(s.ents, s.secs)]
    secs += [(A, unlock_section(A, 0, [(0x11111111, 15), (SNAP, 6 if lucia_has or jason_has else 0)])),
             (B, unlock_section(B, 1, [(KEY, 0), (KEY_EXTRA, 0), (fl.joaat('tool_slim_jim'), 6)])),
             (C, unlock_section(C, 2, [])), (D, unlock_section(D, 3, []))]
    return synth.container(secs)


def rows(b, who, item):
    _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
    inv = invs[guns.NTH[who]]
    v = guns._view(inv, who)
    q = guns._column(inv[M.K_MAIN][M.K_QTY], False)
    f = guns._column(inv[M.K_MAIN][M.K_FLAG], True)
    return [(r['list'], r['slot'], r['parent_guid'] == v['root'], q[r['pos']], f[r['pos']]) for r in v['rows'] if r['item'] == item]


def awards(b, who):
    _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
    ids, cnt = guns._award_ids(invs[guns.NTH[who]])
    return list(zip(ids, cnt))


def state(b, item):
    return wu._lists(fl.Save(b))[0][item][2]


def stat(b, base, qual=0):
    groups, _, where = GT._stats(b)
    g, r = where[(fl.joaat(base), fl.joaat(qual) if qual else 0)]
    return groups[g]['value'][r]


class GiveSnapGun(unittest.TestCase):
    def setUp(self):
        self.old = tool_save()

    def test_the_four_changes_the_game_makes(self):
        out, log = GT.apply(self.old, PICK)
        for who in ('lucia', 'jason'):
            self.assertEqual(rows(out, who, SNAP), [(1, SLOT, True, 1, False)], who)
            self.assertEqual(awards(out, who), [(a, 1) for a in OTHER] + [(AWARD, 1)], who)
        self.assertEqual(state(out, SNAP), 6)
        self.assertIs(stat(out, 'acquired', 'snapgun'), True)
        self.assertEqual(stat(out, 'uniqueequipmentacquired'), 9)
        self.assertTrue(any(x.get('step') == 'giveTools' for x in log))

    def test_nothing_else_changes(self):
        out, _ = GT.apply(self.old, PICK)
        s0, s1 = fl.Save(self.old), fl.Save(out)
        changed = {e[0] for e, a, z in zip(s0.ents, s0.secs, s1.secs) if a != z}
        self.assertEqual(changed, {M.SEC_INV, M.SEC_STAT, A})
        self.assertEqual(stat(out, 'acquired', 'slimjim'), True)
        self.assertEqual(stat(out, 'numused', 'adrenaline'), 4)
        self.assertEqual(state(out, KEY), 0)
        for who in ('lucia', 'jason'):
            self.assertEqual(rows(out, who, CROWBAR), rows(self.old, who, CROWBAR))

    def test_applying_again_changes_nothing(self):
        out, _ = GT.apply(self.old, PICK)
        again, log = GT.apply(out, PICK)
        self.assertEqual(again, out)
        self.assertEqual(log, [])

    def test_read(self):
        r = GT.read(self.old)
        self.assertIsNone(r['problem'])
        snap = next(t for t in r['tools'] if t['id'] == 'snapgun')
        self.assertEqual((snap['lucia'], snap['jason'], snap['state'], snap['acquired'], snap['canGive']), (False, False, 0, False, True))
        snap = next(t for t in GT.read(GT.apply(self.old, PICK)[0])['tools'] if t['id'] == 'snapgun')
        self.assertEqual((snap['lucia'], snap['jason'], snap['state'], snap['acquired'], snap['canGive']), (True, True, 6, True, False))

    def test_through_savedit(self):
        out, log = savedit.apply(self.old, {'giveTools': PICK, 'money': [], 'ammo': [], 'stats': []})
        self.assertEqual(rows(out, 'jason', SNAP), [(1, SLOT, True, 1, False)])
        self.assertEqual(stat(out, 'uniqueequipmentacquired'), 9)


class OneAlreadyHasIt(unittest.TestCase):
    def test_only_the_other_character_gets_a_row(self):
        old = tool_save(lucia_has=True, lucia_award=True, acquired=True, unique=9)
        out, _ = GT.apply(old, PICK)
        self.assertEqual(len(rows(out, 'lucia', SNAP)), 1)
        self.assertEqual(rows(out, 'jason', SNAP), [(1, SLOT, True, 1, False)])
        self.assertEqual(awards(out, 'lucia'), awards(old, 'lucia'))
        self.assertEqual(awards(out, 'jason'), [(a, 1) for a in OTHER] + [(AWARD, 1)])
        self.assertEqual(stat(out, 'uniqueequipmentacquired'), 9)
        self.assertEqual(state(out, SNAP), 6)


class KeyCloner(unittest.TestCase):
    def test_row_award_unlocks_and_stat(self):
        old = tool_save()
        out, _ = GT.apply(old, {'experimental': True, 'give': ['keycloner']})
        for who in ('lucia', 'jason'):
            self.assertEqual(rows(out, who, KEY), [(1, SLOT, True, 1, False)])
            self.assertEqual(awards(out, who), awards(old, who) + [(KEY_AWARD, 1)])
        self.assertEqual(state(out, KEY), 2)
        self.assertEqual(state(out, KEY_EXTRA), 6)
        self.assertIs(stat(out, 'acquired', 'keycloner'), True)
        self.assertEqual(stat(out, 'uniqueequipmentacquired'), 9)

    def test_both_at_once_count_two(self):
        out, _ = GT.apply(tool_save(), {'experimental': True, 'give': ['snapgun', 'keycloner']})
        self.assertEqual(stat(out, 'uniqueequipmentacquired'), 10)


class Refusals(unittest.TestCase):
    def code(self, b, choice):
        with self.assertRaises(fl.FeatureError) as e:
            GT.apply(b, choice)
        return str(e.exception)

    def test_refused(self):
        b = tool_save()
        self.assertEqual(self.code(b, {'give': ['snapgun']}), 'experimental_off')
        self.assertEqual(self.code(b, {'experimental': True, 'give': ['crowbar']}), 'bad_request')
        self.assertEqual(self.code(b, {'experimental': True, 'give': 'snapgun'}), 'bad_request')
        self.assertEqual(self.code(b, {'experimental': True, 'give': ['snapgun'], 'x': 1}), 'bad_request')
        self.assertEqual(self.code(tool_save(with_acquired=False), PICK), 'tools_layout')

    def test_nothing_picked_is_no_edit(self):
        b = tool_save()
        self.assertEqual(GT.apply(b, {'experimental': True, 'give': []}), (b, []))


class Wired(unittest.TestCase):
    def test_app_and_page(self):
        self.assertEqual(app.patch_edits({'giveTools': PICK})['giveTools'], PICK)
        with self.assertRaises(ValueError):
            app.patch_edits({'giveTools': ['snapgun']})
        src = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("out['giveTools'] = givetools.read(b)", src)
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for s in ('data-act="wd-give-tool"', "a === 'wd-give-tool'", '${gtBlock(s)}',
                  'giveTools: {experimental: true, give: [...d.giveTools]}', '!d.giveTools', "giveTools: 'Give tools early'"):
            self.assertIn(s, js)


if __name__ == '__main__':
    unittest.main()
