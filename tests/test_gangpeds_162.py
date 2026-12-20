"""PTT Youngin$ and San4San hairstyles as Character looks (1.62.0, gangpeds; Discord: "can you add more ptt youngins and
sanfo variants (i need them for they hair)"). tools/gen_charlooksnpc.py EXTRA adds the PTT Youngin$ gang's four ped
models (the menu's list lacks them; found in the game's ped index by their names' joaat), and HAIR_VARIANTS offers every
other hair model the San4San and PTT models' outfits wear as a look of its own on the same face (charlooksnpc.HAIR).
Those looks share a head with another look (charlooksnpc.SHARED), so the page tells them apart by the share of each
look's kits the save holds (charlooks.now()). Data, the write and the put-back on test_charlooks_157's synthetic save,
the looks they share a face with still read as themselves, the render-cache entries and the NPC pieces of their outfits,
and, where the game data is on this machine, every hair model of those models reachable and the models' names checked
against the game's ped index."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import collections
import json
import re
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import charlooksnpc as NPC
import npcpieces
import test_charlooks_157 as CL

ROOT = pathlib.Path(__file__).resolve().parents[1]
GAME = pathlib.Path('/home/helm/sandbox/gamefiles/work')
VARS = [GAME / 'npcall158/batches', GAME / 'npcplay157/vars', GAME / 'npcreskin157_vars', GAME / 'npcplay2_157/vars',
        GAME / 'gangpeds162/vars']
HAVE_GAME = (GAME / 'index/ped_models.json').exists() and all(v.is_dir() for v in VARS)
# the PTT Youngin$ models and their joaat (the game's ped index has each)
PTT = {'g_f_y_pttyoungins_00': ('140e3a05', 'lucia', 'PTT Youngin$ (F)'),
       'g_f_y_pttyoungins_01': ('2293570f', 'lucia', 'PTT Youngin$ (F) #2'),
       'g_m_y_pttyoungins_00': ('9afc7788', 'jason', 'PTT Youngin$ (M)'),
       'g_m_y_pttyoungins_01': ('a40289a0', 'jason', 'PTT Youngin$ (M) #2')}
# look id -> how many other hairstyles it has (every hair model of its outfits but its own)
VARIANTS = {'g_f_m_san4san_00': 12, 'g_m_m_san4san_00': 15, 'ped_aca5cb57': 6, 'ped_01e08696': 6,
            'g_m_m_san4san_cooks_00': 1, 'g_f_y_pttyoungins_00': 11, 'g_f_y_pttyoungins_01': 8,
            'g_m_y_pttyoungins_00': 18, 'g_m_y_pttyoungins_01': 9}
DASH = chr(0x2014)                                       # no em dash anywhere (the owner's rule)
GEN = {p['id']: p for p in L.PRESETS.values() if p.get('gen')}


def heads(p):
    return {k for k, _ in p['face'] if (C.OWN[p['who']].get(k) or L.ROLES.get(k)) == 'head'}


def kits(p):
    return {k for g in L.GROUPS for k, _ in p[g] if k not in C.OWN[p['who']]}


def hair(p):
    return [k for k, _ in p['hair'] if L.ROLES.get(k) == 'hair']


class Data(unittest.TestCase):
    def test_ptt_looks(self):
        """The four PTT Youngin$ models are 'people' looks on their body, under the gang's name."""
        for model, (_jo, who, name) in PTT.items():
            p = GEN[model]
            self.assertEqual((p['model'], p['who'], p['kind'], p['name']), (model, who, 'people', name))
            self.assertEqual(p['body'], [])
            self.assertTrue(p['outfit'] and hair(p), model)
            self.assertIn(model, NPC.SHARED)                # every face of theirs is another look's too
            self.assertNotIn(model, NPC.HAIR)

    def test_hairstyle_looks(self):
        """Each other hairstyle of the San4San and PTT models is a look: the same model, body and face as its look, its
        own hair model, named "<look>, <hairstyle>", listed right after its look."""
        got = collections.Counter(NPC.HAIR.values())
        self.assertEqual(dict(got), VARIANTS)
        self.assertEqual(sum(VARIANTS.values()), 86)
        for vid, base in NPC.HAIR.items():
            p, b = GEN[vid], GEN[base]
            self.assertEqual((p['model'], p['who'], p['kind']), (b['model'], b['who'], 'people'), vid)
            self.assertTrue(vid.startswith(base + '_hair'), vid)
            self.assertEqual(heads(p), heads(b), vid)
            self.assertTrue(p['name'].startswith(b['name'] + ', '), p['name'])
            self.assertEqual(p['body'], [], vid)
            self.assertTrue(p['outfit'], vid)
            self.assertIn(vid, NPC.SHARED)
            self.assertNotIn(DASH, p['name'])
        for base in VARIANTS:                               # no two hairstyles of a model alike
            ids = [base] + [v for v, b in NPC.HAIR.items() if b == base]
            hs = [tuple(hair(GEN[i])) for i in ids]
            self.assertEqual(len(hs), len(set(hs)), base)
            names = [GEN[i]['name'] for i in ids]
            self.assertEqual(len(names), len(set(names)), base)
        order = [row[0] for row in NPC.LOOKS]
        for base in VARIANTS:
            at = order.index(base)
            n = VARIANTS[base]
            self.assertEqual({NPC.HAIR.get(i) for i in order[at + 1:at + 1 + n]}, {base}, base)

    def test_san4san_names(self):
        """The San4San looks as players search for them."""
        s4s = sorted(p['name'] for p in GEN.values() if p['name'].startswith('San4San'))
        self.assertEqual(len(s4s), 5 + 40)
        self.assertIn('San4San (F), Curly afro puffs', s4s)
        self.assertIn('San4San (M), Box braids', s4s)
        self.assertEqual(len([p for p in GEN.values() if p['name'].startswith('PTT Youngin$')]), 4 + 46)

    def test_shared_faces_told_apart(self):
        """Only the new looks share a head; any two looks of one body with a head in common never hold all of each
        other's kits, so now() can always say which one is on."""
        new = set(NPC.HAIR) | set(PTT)
        self.assertEqual(set(NPC.SHARED), new)
        exp = {pid for _, pid in L.EXPERIMENTAL_IDS}     # 1.64.0 (redneck17b-164): hand-added looks may share a head too
        for who in L.WHO:
            looks = [p for (w, pid), p in L.PRESETS.items() if w == who and pid != 'own' and p.get('src') != 'story'
                     and not p.get('community')]
            by_head = collections.defaultdict(list)
            for p in looks:
                for h in heads(p):
                    if h not in C.OWN[who]:
                        by_head[h].append(p)
            for h, ps in by_head.items():
                if len(ps) < 2:
                    continue
                self.assertTrue(any(p['id'] in new or p['id'] in exp for p in ps), (h, [p['id'] for p in ps]))
                for i, a in enumerate(ps):
                    for b in ps[i + 1:]:
                        ka, kb = kits(a), kits(b)
                        self.assertFalse(ka <= kb or kb <= ka, (a['id'], b['id']))

    def test_roles(self):
        """Their look kits have the roles of the look data (a hairstyle is 'hair'), none a shop item of the player's."""
        for vid in list(NPC.HAIR) + list(PTT):
            p = GEN[vid]
            for g in ('face', 'hair'):
                for k, _ in p[g]:
                    r = C.OWN[p['who']].get(k) or L.ROLES.get(k)
                    self.assertEqual(L.GROUP[r], g, (vid, k, r))


class Write(unittest.TestCase):
    def test_round_trip(self):
        """A PTT look and a hairstyle look go on (the page names them), wear their drawn pieces with the game's
        render-cache entries, and the kept copy puts the save back byte for byte."""
        b = CL.save()
        r = L.read(b)
        pick = list(PTT) + ['g_f_m_san4san_00_hair3', 'g_m_m_san4san_00_hair9', 'g_f_y_pttyoungins_00_hair2',
                            'g_m_y_pttyoungins_00_hair4', 'ped_aca5cb57_hair2']
        for pid in pick:
            p = GEN[pid]
            who = p['who']
            out, log = L.apply(b, {'experimental': True, who: {'preset': pid}})
            self.assertNotEqual(out, b, pid)
            self.assertEqual(L.read(out)['characters'][who]['now'], pid, pid)
            self.assertEqual(log[0]['look'], pid)
            for k, _ in p['worn']:
                self.assertIn(k, L.ALL_CACHE, (pid, k))
            self.assertTrue(set(hair(p)) <= {k for k, _ in p['worn']}, pid)
            back, _ = L.apply(out, {'experimental': True, who: {'restore': r['characters'][who]['own']}})
            self.assertEqual(back, b, pid)

    def test_from_one_hairstyle_to_another(self):
        """San4San (F), then one of her other hairstyles over it: the page names the hairstyle look, her hair is that
        one alone, and back to the first."""
        b = CL.save()
        out, _ = L.apply(b, {'experimental': True, 'lucia': {'preset': 'g_f_m_san4san_00'}})
        self.assertEqual(L.read(out)['characters']['lucia']['now'], 'g_f_m_san4san_00')
        out2, _ = L.apply(out, {'experimental': True, 'lucia': {'preset': 'g_f_m_san4san_00_hair3'}})
        self.assertEqual(L.read(out2)['characters']['lucia']['now'], 'g_f_m_san4san_00_hair3')
        held = {k for k, _ in CL.kits(out2, 'lucia', CL.LOOK)}
        self.assertTrue(set(hair(GEN['g_f_m_san4san_00_hair3'])) <= held)
        self.assertFalse(set(hair(GEN['g_f_m_san4san_00'])) & held)
        out3, _ = L.apply(out2, {'experimental': True, 'lucia': {'preset': 'g_f_m_san4san_00'}})
        self.assertEqual(L.read(out3)['characters']['lucia']['now'], 'g_f_m_san4san_00')

    def test_face_owners_still_named(self):
        """The looks whose face a PTT look shares still read as themselves."""
        b = CL.save()
        for model in PTT:
            p = GEN[model]
            for (w, pid), q in L.PRESETS.items():
                if w != p['who'] or pid in NPC.SHARED or pid == 'own' or not heads(p) & heads(q):
                    continue
                out, _ = L.apply(b, {'experimental': True, w: {'preset': pid}})
                self.assertEqual(L.read(out)['characters'][w]['now'], pid, (model, pid))


class Pieces(unittest.TestCase):
    def test_outfit_pieces_known(self):
        """The garments of the new looks' outfits are NPC pieces (Add by item code), with their wearers."""
        for pid in list(PTT) + ['g_f_m_san4san_00_hair3']:
            p = GEN[pid]
            known = [k for k, s in p['outfit'] if npcpieces.info(k)]
            self.assertTrue(known, pid)
        x = next(npcpieces.info(k) for k, _ in GEN['g_m_y_pttyoungins_00']['outfit'] if npcpieces.info(k))
        self.assertTrue(any(n.startswith('PTT Youngin$') for n in x['by']) or x['byCount'] > len(x['by']), x)


@unittest.skipUnless(HAVE_GAME, 'the game data is not on this machine')
class GameData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / 'tools'))
        import gen_charlooks as G
        import gen_charlooksnpc as N
        cls.G, cls.N = G, N
        cls.by_model = json.loads((GAME / 'index/ped_models.json').read_text())['by_model']
        cls.data = N.load_vars(VARS)

    def vs(self, jo):
        return self.data['%x' % self.by_model[str(int(jo, 16))]['resource']]

    def test_ptt_models_are_the_games(self):
        """Each PTT model name's joaat is a ped model of the game's index, with ped data on Lucia's or Jason's body."""
        N = self.N
        self.assertEqual({m for m, _ in N.EXTRA}, set(PTT))
        for model, (jo, who, _name) in PTT.items():
            self.assertEqual('%08x' % N.joaat(model), jo)
            self.assertIn(str(int(jo, 16)), self.by_model)
            vs = self.vs(jo)
            kinds = self.G.classify(vs, {})
            fits = {f for _, _, _, f in N.heads(vs, kinds)}
            self.assertEqual(fits, {'fr1' if who == 'lucia' else 'mr1'}, model)

    def test_every_hair_model_reachable(self):
        """Every hair model the outfits of those models wear is one look's hair (their own look's or a hairstyle
        look's), and every kit of those looks is in the model's own ped data."""
        N = self.N
        fill = {k for w in N.FILL.values() for ks in w.values() for k in ks}
        for base in VARIANTS:
            p = GEN[base]
            jo = p['model'][2:] if p['model'].startswith('0x') else '%08x' % N.joaat(p['model'])
            self.assertIn(jo, N.HAIR_VARIANTS)
            vs = self.vs(jo)
            kinds = self.G.classify(vs, {})
            styles = N.hair_styles(vs, kinds)
            ids = [base] + [v for v, b in NPC.HAIR.items() if b == base]
            self.assertEqual(sorted(h for h, _ in styles), sorted(hair(GEN[i])[0] for i in ids), base)
            have = {it['item'] for v in vs for it in v['items']}
            for i in ids:
                for g in ('face', 'hair', 'outfit'):
                    self.assertFalse([k for k, _ in GEN[i][g] if k not in have and k not in fill], (i, g))

    def test_hair_names(self):
        self.assertEqual(self.N.hair_name('hairafropuff_fr1_000_curly_l07_non_sb_m_full'), 'Curly afro puffs')
        self.assertEqual(self.N.hair_name('hairboxbraid_mr1_003_braided_l05_f02_non_n_full'), 'Box braids')
        self.assertEqual(self.N.hair_name('cs_annabelle_hairbob_fr1_000_curly_l05_non_sl_n_full'), 'Curly bob')


class Text(unittest.TestCase):
    def test_no_em_dash(self):
        for f in ('tools/gen_charlooksnpc.py', 'tests/test_gangpeds_162.py'):
            self.assertNotIn(DASH, (ROOT / f).read_text(encoding='utf-8'), f)
        self.assertTrue(all(re.fullmatch(r'[a-z0-9_]+', i) for i in NPC.HAIR))


if __name__ == '__main__':
    unittest.main()
