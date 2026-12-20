"""Niko's raid pieces (1.62.0, nikoraid). Discord, beigola (thread 1581858687155306578, "trying to give niko's outfit"):
render-cache entries for the pieces of Niko's (cs_hitman) coa_raid_00 outfit, like Kodak's chain, with the GarmentPreset,
Palette and tints of their kit records. engine/charlooks.py: NIKO'S RAID PIECES.

Checked here: the chain 708d30f7 (state f9c6ddd4), the tank top e9b04016 and the watch e6303fc8 are pieces of that
outfit only NPCs wear, each with a cache entry built from the game's data (tools/gen_charlookscache.py); the Cuban shirt
bc9e8ce4 (state d0e9dcbf) has none, its template carrying the run-time field 3b7601de. The Niko look (the recipe
confirmed on a PS5, written whole) stays exactly the recipe unless the pick asks for the pieces ('addPieces'); with
them the worn record and the cache carry them, Jason's T-shirt out; the same edit again changes nothing, the kept copy
gives the save back byte for byte, 'own', the recipe without them and another look take them out. Synthetic saves
(test_nikolook_160's), and the extracted game data and the wardrobe research when they are on this machine (read only)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import pickle
import subprocess
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlookscache as CC
import featurelib as fl
import items
import nikolookdata as NK
import npcdress as ND
import npcpiecedata as PD
import player as P
import test_nikolook_160 as N

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
CHAIN, TANK, WATCH, SHIRT = '708d30f7', 'e9b04016', 'e6303fc8', 'bc9e8ce4'
CHAIN_STATE, SHIRT_STATE = 'f9c6ddd4', 'd0e9dcbf'
PIECES = [(CHAIN, CHAIN_STATE), (TANK, L.BASE), (WATCH, L.BASE)]
TEE = 'afec22c6'                               # the recipe's T-shirt of Jason's (slot 025dd593, the tank top's)
LABEL = 'Add Niko’s chain, watch and tank top from his Operation Savage Glory outfit'
NOTE = ('They go into the outfit Jason has on, the tank top in place of his T-shirt. Niko’s open shirt from that outfit '
        'can’t go on: the game fills in part of its drawing data while it runs, so Save Garage can’t build it. '
        'Experimental, not tested on a PS5 yet.')
RESEARCH = pathlib.Path('/home/helm/projects/gta-6-save/GTA6-Wardrobe-Research-Developer-Handoff/data/derived')
RECORDS = pathlib.Path('/home/helm/sandbox/gamefiles/work/playaswrite158/records.pkl')
# what each built entry holds, from the kit's f795e8ba record and its template chain (GarmentPreset and tints the
# kit's own, Palette the first non-zero along the chain), and the kit layer of its first state
ENTRY = {CHAIN: ('00000000', '2071bb12', (59, 59, 59), '4a2f7f1d'),
         TANK: ('ef9954b7', 'a7c8d8e0', (0, 0, 0), '15793985'),
         WATCH: ('00000000', '2071bb12', (41, 10, 28), 'eaac68c0')}


def go(b, **c):
    return N.go(b, **c)


def worn(b):
    return L.worn_state(fl.Save(b).text(P.LOOKS), 'jason')


def sections(b):
    s = fl.Save(b)
    return [(e[0], t) for e, t in zip(s.ents, s.secs)]


class Data(unittest.TestCase):
    def test_pieces_of_nikos_outfit(self):
        """The four codes are garments Niko Bellic wears (npcpiecedata, from the wardrobe research), on Jason's body."""
        niko = PD.PEOPLE.index(('Niko Bellic', 'jason'))
        models = {CHAIN: 'necklacechain_mr1_015', SHIRT: 'shirtcuban_mr1_002', WATCH: 'watchcasual_mr1_001',
                  TANK: 'tanktopcasual_mr1_009'}
        for k, m in models.items():
            self.assertEqual(PD.PIECES[k][0], m, k)
            self.assertIn(niko, PD.PIECES[k][2], k)

    def test_npc_only(self):
        """No catalogue item, never wearable in a saved-outfit slot."""
        for k in (CHAIN, TANK, WATCH, SHIRT):
            self.assertNotIn(int(k, 16), items.ITEMS, k)
            self.assertFalse(L.slot_wearable('jason', k), k)

    def test_cache_entries(self):
        """Three entries built from the game's data, with the GarmentPreset, Palette and tints of the kit records, the
        worn state among their states and no field the game fills at run time; none for the shirt."""
        for k, (preset, palette, tints, layer) in ENTRY.items():
            d = json.loads(CC.entries()[k])
            self.assertEqual(d['$0x65121749']['$data'], '0x' + k)
            self.assertEqual(d['$0xe13ebaf8']['$data'], '0x' + preset, k)
            self.assertEqual(d['$0x5ecf9331']['$data'], '0x' + palette, k)
            self.assertEqual((d['$0xc4d75d79'], d['$0xf4fb3dec'], d['$0xab5d2a85']), tints, k)
            states = [s['$0x3eaddcd7']['$data'][2:] for s in d['$0xebacf18c']]
            self.assertIn(dict(PIECES)[k], states, k)
            self.assertEqual(d['$0xebacf18c'][0]['$0x1d52bc91']['$data'], '0x' + layer, k)
            self.assertTrue(all(s['$0x3b7601de'] == [] for s in d['$0xebacf18c']), k)
            self.assertEqual(L.ALL_CACHE[k], CC.entries()[k].encode())
        self.assertNotIn(SHIRT, CC.entries())
        self.assertNotIn(SHIRT, CC.SKIPPED)                # not a candidate at all: no look wears it

    def test_recipe_pieces(self):
        """Niko's pieces are the recipe look's, off by default; Kodak's chain stays the only LOOK_PIECES look."""
        d = L.RECIPE_PIECES[('jason', 'hitman')]
        self.assertEqual(set(L.RECIPE_PIECES), {('jason', 'hitman')})
        self.assertEqual(d['kits'], PIECES)
        self.assertEqual(d['slots'], {CHAIN: 'a94cdcc3', TANK: '025dd593', WATCH: '01add2ee'})
        self.assertEqual(items.ITEMS[int(TEE, 16)]['s'], d['slots'][TANK])
        self.assertEqual((d['label'], d['note']), (LABEL, NOTE))
        self.assertEqual(set(L.LOOK_PIECES), {('jason', 'tal_kb')})
        self.assertEqual(L.PIECE_KITS, {'958612ae', CHAIN, TANK, WATCH})
        self.assertLessEqual({CHAIN, TANK, WATCH}, L.WORN_KITS)
        self.assertLessEqual({CHAIN, TANK, WATCH}, ND.LOOK_CLOTHES)
        p = L.PRESETS[('jason', 'hitman')]
        self.assertTrue(p['recipe'] and p['whole'])
        self.assertNotIn('pieces', p)
        for v in (LABEL, NOTE):
            self.assertNotIn(chr(0x2014), v)
            self.assertNotIn(chr(0x2013), v)

    def test_read_offers_the_box_for_niko_only(self):
        e = {x['id']: x for x in L.read(N.save())['presets']['jason']}
        self.assertEqual(e['hitman']['addPieces'], {'kits': '708d30f7.f9c6ddd4 e9b04016 e6303fc8', 'label': LABEL,
                                                    'note': NOTE})
        self.assertEqual([k for k, x in e.items() if 'addPieces' in x], ['hitman'])
        self.assertFalse([x for w in L.WHO for x in L.generated()[w] if 'addPieces' in x])

    @unittest.skipUnless((RESEARCH / 'outfits.json').exists(), 'the wardrobe research is not on this machine')
    def test_coa_raid_00(self):
        """In the wardrobe research, coa_raid_00 is cs_hitman's third outfit and holds the four, in the states asked."""
        with open(RESEARCH / 'outfits.json', encoding='utf-8') as f:
            o = next(x for x in json.load(f) if x['model'] == 'cs_hitman' and x['name'] == 'coa_raid_00')
        parts = {x['id']: (x['state'] or '').lower().replace('0x', '') for x in o['parts']}
        self.assertEqual(parts[CHAIN], CHAIN_STATE)
        self.assertEqual(parts[SHIRT], SHIRT_STATE)
        self.assertEqual((parts[TANK], parts[WATCH]), ('', ''))
        order = [x['id'] for x in o['parts']]
        self.assertEqual([k for k in order if k in dict(PIECES)], [k for k, _ in PIECES])

    @unittest.skipUnless(RECORDS.exists(), 'the extracted game data is not on this machine')
    def test_game_records(self):
        """From the kit records: the shirt's record has its GarmentPreset, but its template chain carries 3b7601de, so no
        entry can be built; the three others build, and the generator gives engine/charlookscache.py byte for byte."""
        sys.path.insert(0, str(ROOT / 'tools'))
        import gen_charlookscache as G
        with open(RECORDS, 'rb') as f:
            recs = pickle.load(f)                    # Save Garage's own index of the game's records (the generator's)
        self.assertEqual('%08x' % recs[int(SHIRT, 16)]['GarmentPreset'], '453dcb4c')
        self.assertEqual(G.entry(recs, int(SHIRT, 16)), (None, 'runtime_field'))
        for k in ENTRY:
            self.assertEqual(G.entry(recs, int(k, 16))[0], CC.entries()[k], k)
        p = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_charlookscache.py'), '--meta', '/nonexistent',
                            '--pickle', str(RECORDS), '--check'], capture_output=True, text=True, timeout=300)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


class Write(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = N.save()
        cls.plain, cls.plog = go(cls.b, preset='hitman')
        cls.out, cls.log = go(cls.b, preset='hitman', addPieces=True)

    def test_default_is_the_recipe(self):
        """Without 'addPieces' (or with it false) the recipe as before: its worn record and its cache text."""
        st = worn(self.plain)
        self.assertEqual([k for k, _ in st['kits'][1]], NK.RECORDS[NK.ACTIVE])
        self.assertEqual(bytes(fl.Save(self.plain).text(P.LOOKS)[slice(*st['cache'][0])]), L.NK_CACHE)
        self.assertNotIn('pieces', self.plog[0])
        self.assertEqual(go(self.b, preset='hitman', addPieces=False), (self.plain, self.plog))

    def test_worn_record(self):
        """The recipe's worn record less Jason's T-shirt, with the chain, tank top and watch after it."""
        kits = worn(self.out)['kits'][1]
        want = [(k, NK.STATE) for k in NK.RECORDS[NK.ACTIVE] if k != TEE] + PIECES
        self.assertEqual(kits, want)
        self.assertEqual(self.log[0]['pieces'], [k for k, _ in PIECES])
        self.assertEqual((self.log[0]['worn'], self.log[0]['cache']), (True, True))

    def test_cache(self):
        """The recipe's 27 records with the three entries at 12 to 14; every other record's text is the recipe's."""
        t = fl.Save(self.out).text(P.LOOKS)
        st = worn(self.out)
        got = st['cache'][1]
        self.assertEqual(len(got), 27)
        self.assertEqual(got[12:15], [L.ALL_CACHE[k] for k, _ in PIECES])
        self.assertEqual(got[:12] + got[15:], L.NK_SPLIT[:12] + L.NK_SPLIT[15:])
        self.assertEqual(bytes(t[slice(*st['cache'][0])]), L.recipe_cache({**L.PRESETS[('jason', 'hitman')],
                                                                           'pieces': [list(x) for x in PIECES]}))
        self.assertEqual({k: v[1] for k, v in st['ptr'].items()}, {L.K_ACTIVE: '9d26590d', L.K_LAST: '9d26590d'})

    def test_rest_as_the_recipe(self):
        """Every section but PlayerAppearance is as the recipe writes it; in it only the worn record and the cache."""
        a, z = sections(self.plain), sections(self.out)
        self.assertEqual([x for x in a if x[0] != P.LOOKS], [x for x in z if x[0] != P.LOOKS])
        ja, jz = N.entry(self.plain), N.entry(self.out)
        self.assertEqual({k for k in ja if ja[k] != jz[k]}, {L.K_SAVED, L.K_CACHE})
        ra, rz = N.slots(self.plain), N.slots(self.out)
        self.assertEqual({s for s in ra if ra[s][1] != rz[s][1]}, {L.WORN})

    def test_same_edit_again(self):
        self.assertEqual(go(self.out, preset='hitman', addPieces=True), (self.out, []))
        self.assertEqual(go(self.b, preset='hitman', parts=['face'], addPieces=True), (self.out, self.log))

    def test_recipe_without_them(self):
        """The recipe without the pieces over it: the recipe exactly (the file keeps its size)."""
        back, log = go(self.out, preset='hitman')
        self.assertEqual(sections(back), sections(self.plain))
        self.assertNotIn('pieces', log[0])
        again, _ = go(self.plain, preset='hitman', addPieces=True)
        self.assertEqual(sections(again), sections(self.out))

    def test_put_back_byte_for_byte(self):
        own = N.own_copy(self.b)
        back, _ = go(self.out, restore=own)
        self.assertEqual(back, self.b)
        self.assertEqual(go(back, restore=own), (back, []))

    def test_own_and_another_look_take_them_out(self):
        for pid in ('own', 'tal_kb'):
            o, _ = go(self.out, preset=pid)
            st = worn(o)
            self.assertFalse({CHAIN, TANK, WATCH} & {k for k, _ in st['kits'][1]}, pid)
            self.assertFalse({CHAIN, TANK, WATCH} & {L._kitid(e) for e in st['cache'][1]}, pid)
            self.assertFalse(L.NK_ENTRIES & set(st['cache'][1]), pid)
        own = N.own_copy(self.b)
        del own['whole']                           # a copy without the recipe's part: the pieces still go
        o, _ = go(self.out, restore=own)
        self.assertFalse({CHAIN, TANK, WATCH} & {k for k, _ in worn(o)['kits'][1]})

    def test_now_and_npcdress(self):
        """Still Niko Bellic on the "now" line; npcdress sees the look on and the pieces as clothes, its guard writes
        nothing, and Wear it now keeps each piece unless a garment of Jason's goes on at its place."""
        self.assertEqual(L.read(self.out)['characters']['jason']['now'], 'hitman')
        nd = ND.read(self.out)['jason']
        self.assertTrue(nd['on'])
        for x in PIECES:
            self.assertIn(list(x), nd['clothes'])
        self.assertEqual(ND.rekeep(self.out, ND.hold(self.out)), (self.out, []))
        kits = worn(self.out)['kits'][1]
        self.assertEqual(ND.kept_pieces('jason', kits, []), {CHAIN, TANK, WATCH})
        self.assertEqual(ND.kept_pieces('jason', kits, [(TEE, L.BASE)]), {CHAIN, WATCH})
        necklace = next(i for i, e in items.ITEMS.items() if e.get('s') == 'a94cdcc3' and 'J' in e.get('c', ''))
        self.assertEqual(ND.kept_pieces('jason', kits, [('%08x' % necklace, L.BASE)]), {TANK, WATCH})

    def test_refused(self):
        """'addPieces' only as a bool, with a preset, for a recipe look that has them; nothing written."""
        for c in ({'preset': 'tal_kb', 'addPieces': True}, {'preset': 'hitman', 'addPieces': 1},
                  {'preset': 'own', 'addPieces': True}, {'restore': N.own_copy(self.b), 'addPieces': True}):
            with self.assertRaises(fl.FeatureError) as e:
                go(self.b, **c)
            self.assertEqual(e.exception.args[0], 'bad_request', c)


class Page(unittest.TestCase):
    def test_box(self):
        """NPC swap and Character looks: a box beside the whole look's fixed parts, with the engine's label and note,
        off unless ticked, carried with the pick ('addPieces') and kept for the next pick of such a look."""
        self.assertIn("const clAddP = p => !!(p?.addPieces && typeof p.addPieces.kits === 'string' && p.addPieces.kits);", APP)
        self.assertIn('data-cl-addpieces data-who="${who}"', APP)
        self.assertIn('${wholeNote}${clAddPiecesHtml(who, picked, pick, on)}${clOwnSkinHtml(who, list, pick, on)}${clRedrawHtml(who, list, pick, on)}</fieldset>', APP)
        self.assertIn("if (el.dataset.clAddpieces !== undefined && el.type === 'checkbox') onCharLooksAddPieces(el);", APP)
        self.assertIn("...(v.addPieces === true ? {addPieces: true} : {})", APP)
        self.assertEqual(APP.count("...(pk.addPieces ? {addPieces: true} : {})"), 2)
        self.assertIn("...(pick.addPieces ? {addPieces: true} : {})", APP)
        self.assertIn("...(clAddP(p) && S.wd.clAddPieces?.[who] ? {addPieces: true} : {})", APP)

    def test_words(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in (LABEL, NOTE):
                self.assertIn(k, d, code)
                self.assertTrue(d[k] and d[k] != k, code)
                self.assertNotIn(chr(0x2014), d[k], code)
                self.assertNotIn(chr(0x2013), d[k], code)
                for name in ('Niko', 'PS5' if k == NOTE else 'Niko', 'Jason' if k == NOTE else 'Niko'):
                    self.assertIn(name, d[k], (code, name))


if __name__ == '__main__':
    unittest.main()
