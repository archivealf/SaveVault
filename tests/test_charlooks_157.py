"""Character looks (engine/charlooks.py, 1.57.0, experimental): another character's face, hair and body in Lucia's or
Jason's look records, and their own look put back. On test_outfits' small synthetic save (nothing here comes from a
real save) and, when they are on this machine, on game-written saves: the community files decode to the game's data,
the look goes in by group and nothing else moves, a restore gives the original save back byte for byte, the
Experimental gate holds, and the page's words are in every language."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import featurelib as fl
import player as P
import savedit
import test_outfits as T
import test_mandysave_157 as MS
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')
BASE = 0x44e21c90
LOOK, LOOK2 = 0x3db5f65a, 0x2750d0b2                       # her base look and another look the game keeps with her face
OUTFIT = 0x9dc7a0b3                                         # a saved-outfit slot: never written
DEV = '/home/helm/projects/gta-6-save/'
REAL = [DEV + 'saves/SARC0000', DEV + 'saves/SARC0001', DEV + 'saves/SARC0005', DEV + 'saves/robinguy-fixed/SARC0005']

# The two community outfit files (item, variant) as they are, in their order; f0f1xxxx are the menu's own entries
VICKI = """11d8b4d8 44e21c90 112b02cc 44e21c90 614a8cef 44e21c90 f55c61e5 44e21c90 25a82663 3b8f741e 0505c0fb 44e21c90
4d156356 44e21c90 49ac91c5 44e21c90 0e906361 44e21c90 322b75c7 44e21c90 adb206b7 44e21c90 d8e95667 44e21c90
e76ee9cc 44e21c90 9a20772d 44e21c90 b233fc57 44e21c90 85de0416 44e21c90 9349b1d7 44e21c90 56c8472f 44e21c90
103632d5 44e21c90 3f39c350 44e21c90 c05b9e31 44e21c90 535c3858 44e21c90 4a8df156 44e21c90 3845e72b 44e21c90
55bc168d 44e21c90 01f83d44 44e21c90 9187134f 44e21c90 9c73231c 44e21c90 c16b785b 44e21c90 0a4780c5 44e21c90
222a479c 9dbbfb97 2ad6cf0d 44e21c90 72c83830 44e21c90 0f7c9d2b 44e21c90 4ddc4266 44e21c90 f0f10001 5c6a2490
f0f10200 b2f35c25 f0f10201 3f800000"""
MANDY = """da41b1ae 44e21c90 9342c964 44e21c90 adb206b7 44e21c90 9a20772d 44e21c90 806b7d17 44e21c90 2d338191 44e21c90
bdee046e 44e21c90 a28df068 44e21c90 14e0819e 44e21c90 e50b1137 44e21c90 e2cf81e3 44e21c90 78dbdd55 44e21c90
1959e557 44e21c90 a58d2940 44e21c90 e98904df 44e21c90 75d96b01 44e21c90 ca9a0cef 44e21c90 ba26c63b 44e21c90
e180d739 44e21c90 03ff7512 44e21c90 53f9a174 44e21c90 f7b47268 0ca9532a bcb9eef9 44e21c90 4c8626cc 44e21c90
2bef8f94 44e21c90 9a933fc0 44e21c90 4f8b73eb 44e21c90 00f906ae 44e21c90 ec487e52 44e21c90 7733f39e 44e21c90
8ee41e40 44e21c90 0a2d00a2 44e21c90 72c83830 44e21c90 f2399373 44e21c90 e043fc8f 44e21c90 4ede6da6 44e21c90
5821a41a 44e21c90 b88e9961 44e21c90 5d788b10 44e21c90 f0f10001 5c6a2490 f0f10200 b2f35c25 f0f10201 3f800000"""
# 01-decode.md's roles for the pieces that make the look (the rest of each file is the outfit)
DECODED = {
    'vicki': {'e76ee9cc': 'head', 'd8e95667': 'eyes', 'adb206b7': 'eyecaps', '9a20772d': 'teeth', 'b233fc57': 'brows',
              '4d156356': 'lashes', '85de0416': 'overlay', 'c05b9e31': 'overlay', '9349b1d7': 'decal', '56c8472f': 'decal',
              '3f39c350': 'complexion', '49ac91c5': 'hair', '103632d5': 'haircolour', '2ad6cf0d': 'haircolour',
              '72c83830': 'haircolour', '0e906361': 'hands', '322b75c7': 'feet', '535c3858': 'shape', '4a8df156': 'shape',
              '3845e72b': 'shape', '55bc168d': 'shape', '01f83d44': 'shape', '9187134f': 'shape', '9c73231c': 'shape',
              'c16b785b': 'shape', '0a4780c5': 'shape', '4ddc4266': 'tattoo'},
    'mandy': {'da41b1ae': 'head', '9342c964': 'eyes', 'adb206b7': 'eyecaps', '9a20772d': 'teeth', '7733f39e': 'brows',
              '8ee41e40': 'lashes', 'bdee046e': 'decal', 'a28df068': 'decal', '14e0819e': 'complexion', '4f8b73eb': 'hair',
              '0a2d00a2': 'haircolour', '72c83830': 'haircolour', '5d788b10': 'haircolour', '806b7d17': 'hands',
              '2d338191': 'feet', '75d96b01': 'build', 'e50b1137': 'shape', 'e2cf81e3': 'shape', '78dbdd55': 'shape',
              '1959e557': 'shape', 'a58d2940': 'shape', 'e98904df': 'shape', 'ca9a0cef': 'shape', 'ba26c63b': 'shape',
              'e180d739': 'shape', '03ff7512': 'shape', '53f9a174': 'shape', '4ede6da6': 'tattoo', '5821a41a': 'tattoo',
              'b88e9961': 'tattoo'}}


def pairs(text):
    v = text.split()
    return list(zip(v[0::2], v[1::2]))


def murmur64(name):
    """The low 64 bits of MurmurHash3 x64_128 (seed 0) of a name: the mod menu's model key (01-decode.md)."""
    data, m = name.encode(), (1 << 64) - 1
    c1, c2 = 0x87c37b91114253d5, 0x4cf5ad432745937f

    def rotl(x, r):
        return ((x << r) | (x >> (64 - r))) & m

    def fmix(k):
        k ^= k >> 33
        k = (k * 0xff51afd7ed558ccd) & m
        k ^= k >> 33
        k = (k * 0xc4ceb9fe1a85ec53) & m
        return k ^ (k >> 33)
    h1 = h2 = 0
    n = len(data) // 16
    for i in range(n):
        k1, k2 = struct.unpack_from('<QQ', data, i * 16)
        k1 = rotl((k1 * c1) & m, 31) * c2 & m
        h1 = ((rotl(h1 ^ k1, 27) + h2) * 5 + 0x52dce729) & m
        k2 = rotl((k2 * c2) & m, 33) * c1 & m
        h2 = ((rotl(h2 ^ k2, 31) + h1) * 5 + 0x38495ab5) & m
    tail = data[n * 16:]
    k1 = k2 = 0
    for i in range(len(tail) - 1, -1, -1):
        if i >= 8:
            k2 = (k2 << 8) | tail[i]
        else:
            k1 = (k1 << 8) | tail[i]
    if len(tail) > 8:
        h2 ^= rotl((k2 * c2) & m, 33) * c1 & m
    if tail:
        h1 ^= rotl((k1 * c1) & m, 31) * c2 & m
    h1 ^= len(data)
    h2 ^= len(data)
    h1 = (h1 + h2) & m
    h2 = (h2 + h1) & m
    h1, h2 = fmix(h1), fmix(h2)
    return (h1 + h2) & m


def her_look():
    """Lucia's base look as the game writes it (the role kits of OWN_LOOK in the game's order) with the kits a look
    keeps: first-person hands 343c3d48, body hair 1058a252, the bra 49400ca6, nails 70dae552, a nail polish 27297d1b."""
    h = lambda x: int(x, 16)                                                      # noqa: E731
    o = L.OWN_LOOK['lucia']
    return ([(h(k), BASE) for k in o['face'][:4]] + [(0x343c3d48, BASE)] + [(h(k), BASE) for k in o['body'][:2]]
            + [(h(k), BASE) for k in o['face'][4:6]] + [(0x1058a252, BASE), (0x49400ca6, BASE), (0x70dae552, BASE)]
            + [(h(k), BASE) for k in o['face'][6:]] + [(h(k), BASE) for k in o['body'][2:]] + [(0x27297d1b, BASE)]
            + [(h(k), BASE) for k in o['hair']])


def save(extra=None):
    look = her_look()
    rec = {LOOK: (look, 0, 0), LOOK2: (look[:12], 0, 0), OUTFIT: ([(0x239be3cc, BASE)], T.OUTFIT, 0)}
    rec.update(extra or {})
    jl = [(int(k, 16), BASE) for g in ('face', 'hair', 'body') for k in L.OWN_LOOK['jason'][g]] + [(0x6f26d753, BASE)]
    return T.save(app=MS.appearance(rec, {LOOK: (jl, 0, 0)}))          # with the game's 23-entry render cache


def kits(b, who, slot):
    doc = json.loads(fl.Save(b).text(P.LOOKS))
    e = next(x for x in doc[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY[who])
    r = next(r for r in e[P.K_SAVED] if r['$key'] == '0x%08x' % slot)
    return [(k[P.K_KIT]['$data'][2:], k[P.K_KIT_STATE]['$data'][2:]) for k in r[P.K_KITS]]


def go(b, who='lucia', **c):
    return L.apply(b, {'experimental': True, who: c})


class Decode(unittest.TestCase):
    def test_model_keys(self):
        """The files' 64-bit model keys are the model names' MurmurHash3 (01-decode.md)."""
        self.assertEqual(murmur64('cs_vicki'), 0x63073D1EE4A0783A)
        self.assertEqual(murmur64('cs_mandy'), 0x95460BFDB3907738)
        self.assertEqual(murmur64('player_story000_00'), 0x6B13B6B43F959856)
        self.assertEqual(murmur64('cra_frog_bullcssmmghh_m_00'), 0xE822A22C68E824A8)
        self.assertEqual(fl.joaat('base'), 0x44e21c90)          # the variant almost every item has: StateName 'base'
        self.assertEqual(fl.joaat('true'), 0xb2f35c25)
        self.assertEqual(struct.unpack('<f', struct.pack('<I', 0x3F800000))[0], 1.0)

    def test_files_are_the_presets(self):
        """Every game item of each file is in its pick in the generated data (look group or outfit) in the file's state,
        in order; the three menu entries aren't; and each look piece has the role 01-decode.md gives it. (The write uses
        the working saves' looks for these two instead: test_mandysave_157.)"""
        for pid, text in (('vicki', VICKI), ('mandy', MANDY)):
            p = next(x for x in C.PRESETS if x['id'] == pid)
            self.assertTrue(L.PRESETS[('lucia', pid)]['confirmed'])
            self.assertEqual(p['src'], 'pick')
            items = [(h, s) for h, s in pairs(text) if not h.startswith('f0f1')]
            self.assertEqual(len(pairs(text)) - len(items), 3)
            got = [tuple(k) for g in ('face', 'hair', 'body', 'outfit') for k in p[g]]
            self.assertEqual(sorted(got), sorted(items), pid)
            look = {k: g for g in ('face', 'hair', 'body') for k, _ in p[g]}
            self.assertEqual({k: C.ROLES[k] for k in look}, DECODED[pid], pid)
            for k, g in look.items():
                self.assertEqual(L.GROUP[DECODED[pid][k]], g, (pid, k))
            for k, s in p['outfit']:
                self.assertNotIn(k, C.ROLES, (pid, k))

    def test_shared_pieces(self):
        """The eye caps and teeth are the same items as Lucia's own; the heads are not."""
        for k in ('adb206b7', '9a20772d', '72c83830'):
            self.assertIn(k, C.OWN['lucia'])
        for k in ('e76ee9cc', 'd8e95667', 'da41b1ae', '9342c964'):
            self.assertNotIn(k, C.OWN['lucia'])
            self.assertIn(C.ROLES[k], L.HEAD_ROLES)

    def test_presets_fit_the_body(self):
        """Every preset is on its character's body, with a whole look (01-decode.md's selection rule)."""
        self.assertGreaterEqual(len([p for p in C.PRESETS if p['who'] == 'lucia']), 2)
        self.assertGreaterEqual(len([p for p in C.PRESETS if p['who'] == 'jason']), 1)
        for p in C.PRESETS:
            self.assertEqual(p['fit'], {'lucia': 'fr1', 'jason': 'mr1'}[p['who']], p['id'])
            roles = {C.ROLES[k] for g in ('face', 'hair', 'body') for k, _ in p[g]}
            need = ('head', 'eyes', 'eyecaps', 'teeth', 'hair') if p['src'] == 'story' else \
                ('head', 'eyes', 'eyecaps', 'teeth', 'brows', 'hair', 'haircolour', 'hands', 'feet')
            for r in need:
                self.assertIn(r, roles, (p['id'], r))
            self.assertEqual(len([k for k, _ in p['face'] if C.ROLES[k] == 'head']), 1, p['id'])    # one face
            if p['src'] == 'story':                                     # the game's own disguise: her own kits only
                self.assertFalse(p['body'])
                for g in ('face', 'hair'):
                    for k, _ in p[g]:
                        self.assertIn(k, C.OWN[p['who']], (p['id'], k))
            for g in ('face', 'hair', 'body', 'outfit'):
                for k, s in p[g]:
                    self.assertTrue(re.fullmatch('[0-9a-f]{8}', k) and re.fullmatch('[0-9a-f]{8}', s), (p['id'], k, s))

    def test_own_look(self):
        """The game's own look of each character is made of their own kits, each in its group."""
        for who in L.WHO:
            for g, ks in L.OWN_LOOK[who].items():
                for k in ks:
                    self.assertEqual(L.GROUP[C.OWN[who][k]], g, (who, k))


class Write(unittest.TestCase):
    def test_vicki_on_lucia(self):
        """A look from the game's data (Andrea; Vicki and Mandy are the working saves' looks, test_mandysave_157)."""
        b = save()
        out, log = go(b, preset='andrea')
        new = kits(out, 'lucia', LOOK)
        p = L.PRESETS[('lucia', 'andrea')]
        want = [tuple(k) for k in p['face']]
        self.assertEqual(new[:len(want)], want)                       # her face's place: the start of the record
        for g in ('face', 'hair', 'body'):
            for k in p[g]:
                self.assertIn(tuple(k), new)
        for k in L.OWN_LOOK['lucia']['face'] + L.OWN_LOOK['lucia']['body']:
            if k not in {x for g in ('face', 'hair', 'body') for x, _ in p[g]}:
                # 1.59.0 (jasonlook): her own skin overlays, make-up and upper-body skin stay, as the working saves keep them
                (self.assertIn if L.keeps_own('lucia', k, p) else self.assertNotIn)(k, [x for x, _ in new])
        kept = [k for k in kits(b, 'lucia', LOOK) if L.group_of('lucia', k[0]) is None]
        self.assertEqual([k for k in new if L.group_of('lucia', k[0]) is None], kept)   # kept kits, in their order
        self.assertEqual([x for x, _ in kept], ['343c3d48', '1058a252', '49400ca6', '70dae552', '27297d1b'])
        self.assertEqual(log[0]['records'], sorted(['%08x' % LOOK, '%08x' % LOOK2]))
        self.assertTrue(log[0]['experimental'])
        self.assertEqual(kits(out, 'lucia', OUTFIT), kits(b, 'lucia', OUTFIT))          # a saved outfit: never
        self.assertEqual(kits(out, 'jason', LOOK), kits(b, 'jason', LOOK))              # the other character: never
        s0, s1 = fl.Save(b), fl.Save(out)
        for i, (x, y) in enumerate(zip(s0.secs, s1.secs)):
            if i != s0.index(P.LOOKS):
                self.assertEqual(x, y)
        self.assertEqual(L.read(out)['characters']['lucia']['now'], 'andrea')
        self.assertEqual(go(out, preset='andrea'), (out, []))                           # the same edit again: nothing

    def test_parts(self):
        """Only the groups picked change: hair alone leaves her face and body as they were."""
        b = save()
        out, _ = go(b, preset='andrea', parts=['hair'])
        new, old = kits(out, 'lucia', LOOK), kits(b, 'lucia', LOOK)
        self.assertEqual([k for k in new if L.group_of('lucia', k[0]) != 'hair'], [k for k in old if L.group_of('lucia', k[0]) != 'hair'])
        self.assertEqual([k for k in new if L.group_of('lucia', k[0]) == 'hair'], [tuple(k) for k in L.PRESETS[('lucia', 'andrea')]['hair']])
        self.assertEqual(L.read(out)['characters']['lucia']['now'], 'own')               # her own face is still on

    def test_round_trip_byte_exact(self):
        """Apply a look (and another over it), then put the kept copy back: the save is the original, byte for byte."""
        b = save()
        own = L.read(b)['characters']['lucia']['own']
        self.assertEqual(set(own['records']), {'%08x' % LOOK, '%08x' % LOOK2, '9d26590d'})    # and the worn record
        self.assertEqual(own['size'], len(b))
        out, _ = go(b, preset='vicki')
        out, _ = go(out, preset='mandy', parts=['face', 'body'])
        self.assertIsNone(L.read(out)['characters']['lucia']['own'])                    # not her own look: no copy offered
        self.assertGreater(len(out), len(b))                                           # the looks made the file longer
        back, log = go(out, restore=own)
        self.assertEqual(back, b)
        self.assertEqual(log[0]['look'], 'restore')
        self.assertEqual(go(back, restore=own), (back, []))
        # without the size, the content is the same and the file keeps the longer length (zeros), as any edit
        loose, _ = go(out, restore={'records': own['records']})
        self.assertEqual(loose[:len(b)], b)
        self.assertEqual(loose[len(b):], b'\0' * (len(loose) - len(b)))

    def test_round_trip_through_savedit(self):
        b = save()
        own = L.read(b)['characters']['lucia']['own']
        out, log = savedit.apply(b, {'charLooks': {'experimental': True, 'lucia': {'preset': 'vicki', 'parts': ['face', 'hair', 'body']}}})
        self.assertTrue(any(x.get('what') == 'charlooks' for x in log))
        back, _ = savedit.apply(out, {'charLooks': {'experimental': True, 'lucia': {'restore': own}}})
        self.assertEqual(back, b)

    def test_own_without_a_copy(self):
        """The game's own look put back from OWN_LOOK: her face, hair and body are hers again."""
        b = save()
        out, _ = go(b, preset='vicki')
        back, _ = go(out, preset='own')
        new = [k for k, _ in kits(back, 'lucia', LOOK)]
        for g in ('face', 'hair', 'body'):
            for k in L.OWN_LOOK['lucia'][g]:
                self.assertIn(k, new)
        self.assertFalse({k for k in new if k in C.ROLES and k not in C.OWN['lucia']})
        self.assertEqual(L.read(back)['characters']['lucia']['now'], 'own')

    def test_story_face(self):
        """Lucia's story disguise (story look 36, an older woman's head and a straight bob, from her own data): face and
        hair change, her hands and feet stay, and the page can tell it apart from her own look."""
        p = L.PRESETS[('lucia', 'story_d5a7889f')]
        b = save()
        out, log = go(b, preset=p['id'])
        self.assertEqual(log[0]['parts'], ['face', 'hair'])
        new = [k for k, _ in kits(out, 'lucia', LOOK)]
        self.assertIn('abc637da', new)
        self.assertNotIn('144e6ee3', new)
        for k in L.OWN_LOOK['lucia']['body']:
            self.assertIn(k, new)
        self.assertEqual(L.read(out)['characters']['lucia']['now'], p['id'])
        self.assertTrue(any(x['id'] == 'story_76ecf0d2' for x in C.PRESETS if x['who'] == 'jason'))

    def test_jason(self):
        jp = next(p for p in C.PRESETS if p['who'] == 'jason' and p['src'] == 'game')
        b = save()
        out, log = go(b, 'jason', preset=jp['id'])
        self.assertEqual(log[0]['character'], 'jason')
        self.assertIn(tuple(next(k for k in jp['face'] if C.ROLES[k[0]] == 'head')), kits(out, 'jason', LOOK))
        self.assertIn(('6f26d753', '%08x' % BASE), kits(out, 'jason', LOOK))            # his first-person hands stay
        self.assertEqual(kits(out, 'lucia', LOOK), kits(b, 'lucia', LOOK))

    def test_refused(self):
        b = save()
        for bad in ({'lucia': {'preset': 'vicki'}}, {'experimental': False, 'lucia': {'preset': 'vicki'}}):
            with self.assertRaises(fl.FeatureError) as e:                     # the Experimental gate
                L.apply(b, bad)
            self.assertEqual(str(e.exception), 'experimental_off')
        with self.assertRaises(savedit.SaveError) as e:
            savedit.apply(b, {'charLooks': {'lucia': {'preset': 'vicki'}}})
        self.assertEqual(str(e.exception), 'experimental_off')
        jp = next(p for p in C.PRESETS if p['who'] == 'jason' and p['src'] == 'game')
        with self.assertRaises(fl.FeatureError) as e:
            go(b, preset=jp['id'])                                             # a man's look on Lucia
        self.assertEqual((str(e.exception), e.exception.detail), ('not_offered', 'jason'))
        for c in ({'preset': 'nobody'}, {'preset': 'vicki', 'parts': ['face', 'nose']}, {'preset': 'vicki', 'parts': []},
                  {'restore': {'records': {'3db5f65a': [['zz', '44e21c90']]}}}, {'preset': 'vicki', 'restore': {}}, [],
                  {'restore': {'records': {'3db5f65a': [['239be3cc', '44e21c90']]}, 'size': -1}}):
            with self.assertRaises(fl.FeatureError) as e:
                L.apply(b, {'experimental': True, 'lucia': c})
            self.assertIn(str(e.exception), ('bad_request', 'not_offered'), c)
        own = L.read(b)['characters']['lucia']['own']
        out, _ = go(b, preset='vicki')
        bad = {k: v + [['2d1479a3', '44e21c90']] for k, v in own['records'].items()}   # a kept kit the save doesn't hold
        with self.assertRaises(fl.FeatureError) as e:
            go(out, restore={'records': bad})
        self.assertEqual(str(e.exception), 'restore_mismatch')
        with self.assertRaises(fl.FeatureError) as e:
            go(out, restore={'records': {'%08x' % OUTFIT: [['239be3cc', '44e21c90']]}})
        self.assertEqual(str(e.exception), 'restore_mismatch')                 # a saved outfit is never a look
        nohead = T.save(app=T.appearance(lucia={LOOK: ([(0x239be3cc, BASE)], 0, 0)}))
        with self.assertRaises(fl.FeatureError) as e:
            go(nohead, preset='vicki')
        self.assertEqual(str(e.exception), 'no_look')
        self.assertEqual(L.read(nohead)['characters']['lucia']['problem'], 'no_look')

    def test_outfit_targets(self):
        """The outfit each preset offers is an Outfit editor target that allows unwritten pieces, in states the game
        writes; a piece in another state is listed as left out."""
        r = L.read(save())
        v = next(p for p in r['presets']['lucia'] if p['id'] == 'vicki')
        self.assertEqual(v['outfit']['allowUnwritten'], True)
        self.assertEqual(v['outfit']['label'], 'cbe62f7c')
        self.assertEqual(v['left'], [])                                   # the working save's outfit: all in 'base'
        a = next(p for p in r['presets']['lucia'] if p['id'] == 'andrea')
        self.assertTrue(all(k[1] in L.OUTFIT_STATES for k in a['outfit']['kits']))
        self.assertTrue(all(k[1] not in L.OUTFIT_STATES for k in a['left']))
        self.assertFalse(any(p['id'] == 'own' and p['outfit'] for p in r['presets']['lucia']))


@unittest.skipUnless(all(os.path.exists(p) for p in REAL[:1]), 'game-written saves not on this machine')
class RealSaves(unittest.TestCase):
    def test_round_trip(self):
        """On game-written saves: every look record with her face changes, and the kept copy gives the save back byte
        for byte."""
        for path in [p for p in REAL if os.path.exists(p)]:
            b = open(path, 'rb').read()
            for who, pid in (('lucia', 'vicki'), ('lucia', 'mandy'), ('jason', next(p['id'] for p in C.PRESETS if p['who'] == 'jason' and p['src'] == 'game'))):
                r = L.read(b)['characters'][who]
                if r['problem'] or r['now'] != 'own':
                    continue
                out, log = go(b, who, preset=pid)
                self.assertEqual(log[0]['records'], sorted(r['records']), (path, who))
                back, _ = go(out, who, restore=r['own'])
                self.assertEqual(back, b, (path, who, pid))

PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = js.slice(js.indexOf('  // ---- Character looks'), js.indexOf('  // ---- Experimental options'));
const store = {};
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {}, slot: 'f'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, sign: r => `<sign:${r}>`, EXP: false,
  WD_EXP_GO: 'Turn on Experimental options', wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`,
  ERR: {}, D: {}, draftOf: f => ctx.D, mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f'}), toast: (m) => { ctx.last = m; },
  wdRender() {}, $: () => null, CSS: {escape: s => s}, localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
  JSON, Object, Array, Number, console,
};
ctx.wdExp = () => ctx.EXP;
vm.runInNewContext(src + '\nthis.api = {wdCharLooksStage, onCharLooks, clEdit, clCount, clKept};', ctx);
const A = ctx.api;
const off = A.wdCharLooksStage({file: 'f'}, 'lucia');
ctx.EXP = true;
const on = A.wdCharLooksStage({file: 'f'}, 'lucia');
(async () => {
  const names = (on.match(/data-no-i18n>([^<]+)</g) || []).length;
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'vicki'}});
  const staged = JSON.stringify(ctx.D.charLooks), kept = !!A.clKept('f', 'lucia'), keptCopy = A.clKept('f', 'lucia');
  ctx.EXP = false;
  ctx.D = {};
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'vicki'}});
  console.log(JSON.stringify({offDisabled: (off.match(/data-act="cl-use"[^>]*disabled/g) || []).length, offButtons: (off.match(/data-act="cl-use"/g) || []).length,
    onDisabled: (on.match(/data-act="cl-use"[^>]*disabled/g) || []).length, staged, kept, names, gatedStage: JSON.stringify(ctx.D.charLooks || null),
    keptRecords: Object.keys(keptCopy?.records || {}).sort(), keptWorn: keptCopy?.worn || null}));
})();
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageRun(unittest.TestCase):
    def test_gate_and_stage(self):
        """The block drawn by the page's own code from read(): with Experimental options off, every "Use this look" is
        disabled and a click stages nothing; on, a click stages the look and keeps her own look's copy first."""
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:            # as GET /api/items has it: the hand-made looks (1.58.0: the generated
                json.dump(L.read(save(), lazy=True), fh)   # ones come once, GET /api/charlooks/presets; test_npcall_158)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        r = json.loads(proc.stdout)
        n = len([p for p in C.PRESETS if p['who'] == 'lucia']) + sum(w == 'lucia' for w, _ in L.COMMUNITY)   # 1.59.1: Nicole
        self.assertEqual((r['offButtons'], r['offDisabled'], r['onDisabled']), (n, n, 0))
        # Vicki is a look confirmed by working saves: her clothes go into the outfit she wears too (part 'outfit')
        self.assertEqual(json.loads(r['staged']), {'lucia': {'preset': 'vicki', 'parts': ['face', 'hair', 'body', 'outfit']}})
        self.assertTrue(r['kept'])
        # the kept copy has the worn record and the two outfit pointers (a confirmed look changes them; restore puts them back)
        own = L.read(save())['characters']['lucia']['own']
        self.assertIn('9d26590d', r['keptRecords'])
        self.assertEqual(r['keptRecords'], sorted(own['records']))
        self.assertEqual(r['keptWorn'], own.get('worn'))
        self.assertEqual(r['gatedStage'], 'null')
        self.assertEqual(r['names'], n)


class Page(unittest.TestCase):
    EN = ['Character looks', 'Face and make-up', 'Hair', 'Body and skin', 'What to change', 'Use this look', 'Picked',
          'Remove pick', 'Add the outfit to a free slot', 'Experimental', 'Look now:',
          'Lucia’s look now: her own.', 'Lucia’s look now: a mix of looks.', 'Jason’s look now: his own.', 'Jason’s look now: a mix of looks.',
          'Put another man’s face, hair and body on Jason, from the game’s own data for that character, and put Jason’s own look back.',
          'Put another character’s face, hair and body on Lucia, such as Vicki or Mandy, from the game’s own data for that character, and put Lucia’s own look back.',
          'Experimental, not tested on a PS5.',
          'The game may not show the new look, or may show it broken (no face, or the wrong skin). Keep a backup of your save.',
          'The look goes into the character’s own look records, the place the game keeps their face, hair and body, written the way the game writes them. Clothes, tattoos and make-up bought in the game, nails and the first-person hands stay as they are. The outfit is a separate button: it goes into a free saved-outfit slot through the Outfit editor.',
          'Other characters’ pieces haven’t stayed on the player in earlier tests: the game swapped clothes from other characters for the player’s own after a reload. If the look doesn’t show, or looks broken, put the own look back.',
          'Her clothes, in the outfit she wears', 'Load the save as Jason, then switch to Lucia.',
          'If the look doesn’t show, load the save a second time.', 'Another save slot may keep the look until you load that slot again.',
          'A look that matches a save confirmed working on PS5 and Xbox is written the way that save holds it: the face, hair and body, the outfit she wears, and the game’s own data for drawing those pieces. Leave out her clothes to keep the ones Lucia has on.',
          'Before the first look is saved, Save Garage keeps a copy of the character’s own look in this browser, and “Put back” writes it back exactly. Without that copy (another browser or computer), it puts back the look the game gives the character at the start.',
          'While another character’s look is on, the Barber and Story hairstyles can’t change the hair: put the own look back first.',
          'Character looks can’t read this save.', 'Lucia’s look can’t be changed in this save', 'Jason’s look can’t be changed in this save',
          'Jason’s own look goes back when you save.', 'Lucia’s own look goes back when you save.',
          'Put Jason’s own look back', 'Put Lucia’s own look back',
          'Put back the look the game gives Jason', 'Put back the look the game gives Lucia',
          'No character looks for this body yet.',
          'To see the new look in the game:', 'If anything still looks wrong, put the own look back.',
          'Pick at least one part to change.', 'Look picked. It is written when you save.',
          'The look from a community outfit file, checked piece by piece against the game’s data for this character.',
          'The game’s own disguise for Jason in a story look, made only of his own pieces.',
          'The game’s own disguise for Lucia in a story look, made only of her own pieces.',
          'One piece of the outfit is left out: the game wears it in a way it never writes for the player.',
          '{0} pieces of the outfit are left out: the game wears them in a way it never writes for the player.',
          '{0} look pieces from the game’s data', 'outfit of {0} pieces',
          'Put another character’s face, hair and body on Lucia or Jason:', '(Character looks)',
          'This character’s look records in this save aren’t stored the way the game writes them, so their look is left as it is.',
          'None of this character’s look records in this save holds a face yet. Play past the prologue, save, and try again.',
          'The kept copy of the own look doesn’t match this save any more (the game changed the look since). Use “Put back the look the game gives” instead.',
          'Character looks are experimental: turn on Experimental options in Wardrobe and gear first.']

    def test_translated_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s) and '\u2014' not in d[s], (code, s))
                self.assertEqual(s.count('{0}'), d[s].count('{0}'), (code, s))

    def test_strings_are_the_pages(self):
        """Each string is in the page as written (a {0} where the page puts a number)."""
        for s in self.EN:
            probe = s.split('{0}')[0] if '{0}' in s else s
            self.assertIn(probe.split('“')[0][:60], APP, s)

    def test_gate(self):
        """The page stages a look only with Experimental options on, and sends it with experimental: true."""
        self.assertIn("on = wdExp() || !!pick", APP)
        self.assertIn("else if (!wdExp() && a !== 'cl-outfit') return;", APP)
        self.assertIn("{charLooks: {experimental: true, ...clEdit(d.charLooks)}}", APP)
        self.assertIn("charLooks: 'Character looks'", APP)

    def test_no_em_dash(self):
        for f in ('engine/charlooks.py', 'engine/charlooksdata.py', 'tools/gen_charlooks.py'):
            self.assertNotIn('\u2014', (ROOT / f).read_text(encoding='utf-8'), f)
        self.assertFalse(any('\u2014' in s for s in self.EN))

    def test_mod_menu_not_named(self):
        """The product doesn't name the mod menu or the community files' author."""
        a = APP.index('// ---- Character looks')
        texts = {f: (ROOT / f).read_text(encoding='utf-8') for f in ('engine/charlooks.py', 'engine/charlooksdata.py', 'tools/gen_charlooks.py')}
        texts['ui/app.js'] = APP[a:APP.index('// ---- Experimental options', a)]
        for f, t in texts.items():
            self.assertFalse('leonida' in t.lower() or 'rezz' in t.lower(), f)


if __name__ == '__main__':
    unittest.main()
