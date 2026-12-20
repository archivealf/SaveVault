"""Character looks, more working saves (1.57.0, experimental; dev_scratch/research/npcreskin/04-render-cache.md):
Valentina from a working "play as Valentina" save, Vicki from the full-body Vicki save, and Niko (the game's
cs_hitman) ready in the labels file but not offered.

No bytes of any community save are here: what the saves showed is written below as kit ids. The write is checked on
test_mandysave_157's synthetic PlayerAppearance (game-shaped cache of 23 entries) and, when they are on this machine,
on game-written saves (restore byte for byte)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import charlooksworn as CW
import mmchar
import test_mmchar_157 as MM
import test_mandysave_157 as MS
from test_charlooks_157 import REAL, go as go_who

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import gen_charlooksworn as GW  # noqa: E402

LABELS = ROOT / 'tools' / 'charlooks_labels.tsv'
TEXT = pathlib.Path('/home/helm/sandbox/gamefiles/out/text/data.rpf/data/lang/american_final.rpf')
APPAREL_CLASS = '0x3aa5d196'

# The Valentina save (kit ids): her head, eyes and hair (cs_valentina's own ped data: cs_valentina_head_fr1_cau_000,
# its eyes, hairbun_fr1_020), her dress, nose piercing, rings, necklace, watch, shoes and nails as the outfit, worn
# in 9d26590d with Mandy's hands, feet and lashes (the creator's template, as in the Vicki and Sexy Red saves)
VALENTINA = {
    'drawn': 'cc0ba891 58be41ae 999e33c4',
    'outfit': '280ef171 da26a2e7 335d8185 4f04ec27 210dae17 ac62c368 c5560645',
    'mandys': '806b7d17 2d338191 8ee41e40',
    'worn': '''280ef171 da26a2e7 335d8185 1283a1ae 917f47d3 c2e4d73b 3c8fc909 8989f992 3abddada 4f04ec27 210dae17
               ac62c368 cc0ba891 58be41ae 806b7d17 2d338191 8ee41e40 999e33c4 c5560645 d86bd72a''',
    'zone': 'cc0ba891 58be41ae 999e33c4 806b7d17 2d338191 ac62c368 8ee41e40 c5560645 c2e4d73b'}


def ids(text):
    return text.split()


class Valentina(unittest.TestCase):
    def test_confirmed(self):
        p = L.PRESETS[('lucia', 'valentina')]
        self.assertTrue(p['confirmed'])
        self.assertEqual((p['src'], p['note'], p['name'], p['model']), ('save', L.CW_NOTE, 'Valentina', 'cs_valentina'))
        self.assertEqual(CW.LOOKS['valentina']['model'], 'cs_valentina')
        m = {x['model']: x for x in mmchar.read(MM.synthetic())['models']}
        self.assertEqual(m['cs_valentina']['working'], 'valentina')      # the model swap's Valentina: this look

    def test_is_valentina_not_andrea(self):
        """The save's head, eyes and hair are cs_valentina's (the generator's own Valentina pick has them); none of
        Andrea's face or hair kits is in it."""
        w = CW.LOOKS['valentina']
        look = {k for g in ('face', 'hair', 'body') for k, _ in w[g]}
        gen = next(p for p in C.PRESETS if p['id'] == 'valentina')
        mine = {k for g in ('face', 'hair') for k, _ in gen[g]}
        for k in ids(VALENTINA['drawn']):
            self.assertIn(k, look)
            self.assertIn(k, mine)
        andrea = next(p for p in C.PRESETS if p['id'] == 'andrea')
        own = set(C.OWN['lucia'])
        self.assertFalse({k for g in ('face', 'hair') for k, _ in andrea[g]} - own & look)

    def test_data(self):
        w = CW.LOOKS['valentina']
        self.assertEqual([k for k, _ in w['worn']], ids(VALENTINA['worn']))
        self.assertEqual([k for k, _ in w['outfit']], ids(VALENTINA['outfit']))
        self.assertEqual(w['zone'], ids(VALENTINA['zone']))
        self.assertEqual(set(w['zone'] + w['after']), {k for k, _ in w['worn']})
        self.assertTrue(set(ids(VALENTINA['mandys'])) <= {k for k, _ in w['worn']})
        look = {k for g in ('face', 'hair', 'body') for k, _ in w[g]}
        for k, text in w['cache'].items():
            e = json.loads(text)
            self.assertEqual(e['$0x65121749']['$data'], '0x' + k)
            garment = any(t['$key'] == '0x2d497cdb' and t['$0x063fa3f2']['$data'] == APPAREL_CLASS
                          for t in e['$0x12f85293'])
            self.assertEqual(garment, k in ids(VALENTINA['outfit']), k)     # clothes are the outfit, never the look
            if garment:
                self.assertNotIn(k, look)
        for g in ('face', 'hair', 'body', 'worn', 'outfit'):
            self.assertTrue(all(s == '44e21c90' for _, s in w[g]))

    def test_shared_kits_same_entries(self):
        """A kit two working saves share has the same cache entry in both (Mandy's hands, feet and lashes)."""
        for k in ids(VALENTINA['mandys']):
            self.assertEqual(CW.LOOKS['valentina']['cache'][k], CW.LOOKS['mandy']['cache'][k])

    def test_whole_look(self):
        b = MS.save(ptr=MS.SAVED)
        out, log = MS.go(b, preset='valentina')
        worn = MS.kits(out, MS.WORN)
        self.assertEqual(worn, ids(VALENTINA['worn']))
        e = MS.ent(out)
        self.assertEqual((e[L.K_ACTIVE]['$data'], e[L.K_LAST]['$data']), ('0x9d26590d', '0x9d26590d'))
        c = MS.cache_ids(out)
        self.assertEqual(c[:L.CACHE_A], MS.cache_ids(b)[:L.CACHE_A])
        self.assertEqual(c[L.CACHE_A:L.CACHE_A + 9], ids(VALENTINA['zone']))       # the working save's places
        self.assertEqual(c[L.CACHE_A + 9], '%08x' % MS.HAT)                      # then what was in that zone
        self.assertEqual(c[L.CACHE_A + L.CACHE_B], '00000000')
        self.assertEqual(sorted(c[L.CACHE_A + L.CACHE_B + 1:]), sorted(CW.LOOKS['valentina']['after'] + CW.LOOKS['valentina']['looked']))
        for x in e[L.K_CACHE]:
            k = x['$0x65121749']['$data'][2:]
            if k in CW.LOOKS['valentina']['cache']:
                self.assertEqual(x, json.loads(CW.LOOKS['valentina']['cache'][k]))
        self.assertEqual(log[0]['look'], 'valentina')
        self.assertEqual(L.read(out)['characters']['lucia']['now'], 'valentina')
        self.assertEqual(MS.go(out, preset='valentina'), (out, []))

    def test_round_trip(self):
        b = MS.save(ptr=MS.SAVED)
        own = L.read(b)['characters']['lucia']['own']
        out, _ = MS.go(b, preset='valentina')
        out, _ = MS.go(out, preset='vicki', parts=['face'])
        back, _ = MS.go(out, restore=own)
        self.assertEqual(back, b)

    def test_face_only_leaves_her_clothes(self):
        b = MS.save()
        out, _ = MS.go(b, preset='valentina', parts=['face'])
        worn = MS.kits(out, MS.WORN)
        self.assertEqual(worn[:2], ['%08x' % MS.OWNGARMENT, '49b92d9f'])
        self.assertFalse(set(ids(VALENTINA['outfit'])) & set(worn))
        self.assertTrue({'cc0ba891', '58be41ae'} <= set(worn))


class FullBodyVicki(unittest.TestCase):
    def test_vicki_is_the_full_body_save(self):
        """Vicki's own complexion, bun, skin overlays, shape controls and tattoo (cs_vicki's ped data), Mandy's
        complexion 14e0819e and the lob hairstyle of the earlier Vicki save no longer."""
        w = CW.LOOKS['vicki']
        look = {k for g in ('face', 'hair', 'body') for k, _ in w[g]}
        for k in ids('3f39c350 49ac91c5 c05b9e31 85de0416 0a4780c5 c16b785b 535c3858 9187134f 4ddc4266'):
            self.assertIn(k, look)
        for k in ids('14e0819e 1e21faa6 e50b1137 1959e557'):
            self.assertNotIn(k, look)
        self.assertEqual([k for k, _ in w['outfit']], ids('c679fde8 2bef8f94 0505c0fb 614a8cef'))
        self.assertEqual(len(w['worn']), 22)
        self.assertEqual(set(w['zone'] + w['after']), {k for k, _ in w['worn']})


class Niko(unittest.TestCase):
    def test_ready_not_offered(self):
        """Niko Bellic is the game's cs_hitman ("Niko", global 7d6205d9): his row is in the labels file, commented out
        like the other characters waiting for render-cache entries, and no preset is offered."""
        lines = [x for x in LABELS.read_text(encoding='utf-8').splitlines() if 'cs_hitman' in x]
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith('#cs_hitman '))
        self.assertEqual(lines[0].split()[1:3], ['global', '7d6205d9'])
        self.assertFalse(any(p['model'] == 'cs_hitman' for p in C.PRESETS))

    @unittest.skipUnless((TEXT / 'global.json').exists(), 'the game text is not on this machine')
    def test_label_is_niko(self):
        t = json.loads((TEXT / 'global.json').read_text(encoding='utf-8'))
        self.assertEqual(t['0x7D6205D9'], 'Niko')


class Generator(unittest.TestCase):
    def test_garment_class(self):
        self.assertEqual(GW.APPAREL, '{"$key":"0x2d497cdb","$0x063fa3f2":{"$data":"%s"}}' % APPAREL_CLASS)
        self.assertEqual(GW.NAMES['valentina'], ('Valentina', 'cs_valentina'))


@unittest.skipUnless(all(os.path.exists(p) for p in REAL[:1]), 'game-written saves not on this machine')
class RealSaves(unittest.TestCase):
    def test_round_trip(self):
        """On game-written saves: each confirmed look, then the kept copy: the save back byte for byte."""
        for path in [p for p in REAL if os.path.exists(p)]:
            b = open(path, 'rb').read()
            r = L.read(b)['characters']['lucia']
            if r['problem'] or r['now'] != 'own':
                continue
            for pid in ('valentina', 'tal_sr', 'vicki'):
                out, log = go_who(b, 'lucia', preset=pid)
                self.assertTrue(log[0]['worn'] and log[0]['cache'], (path, pid))
                back, _ = go_who(out, 'lucia', restore=r['own'])
                self.assertEqual(back, b, (path, pid))


if __name__ == '__main__':
    unittest.main()
