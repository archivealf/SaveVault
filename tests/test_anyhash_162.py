"""Custom hash (1.62.0, anyhash-162; the owner: "please also add the option to put any hash on a model aswell to use
in-game and make sure they know it may not work etc"). engine/charlookshash.py has the rules, charlooks.py the write.

Checked on the synthetic saves of test_mandysave_157 (a game-shaped PlayerAppearance with the worn record and the
game's 23-entry render cache): each part written to the right records (and the worn record and render cache where a
look's piece of that part goes), the cache entry when the repo has one, an unknown hash (refused without "Write it
anyway", written without drawing data with it), "Put back" restoring the file byte for byte after custom hashes (and
the other ways back taking them out), the format parsing, the refusals and the override, the page's section, its Find
a feature entry, and its words in every language."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import shutil
import tempfile
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import barber as BB
import charlooks as L
import charlooksdata as C
import charlookshash as AH
import featurelib as fl
import items
import money
import nodescript
import player as P
import savedit
import test_mandysave_157 as MS

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
BASE = '44e21c90'
LOOK, LOOK2, WORN, SAVED = MS.LOOK, MS.LOOK2, MS.WORN, MS.SAVED
# Lucia's own kits in the synthetic look (charlooks.OWN_LOOK): head, eyes, brows, hairstyle, story hair colour
HER_HEAD, HER_EYES, HER_BROWS, HER_HAIR, HER_COLOUR = '144e6ee3', '9b098d4e', '2e50b2e8', 'c3705dc9', 'b9691420'
HIS_HEAD, HIS_BROW, HIS_BEARD = '1ffa54dc', '025f155a', '1f9f4954'
MANDY_HEAD, MANDY_HAIR, MANDY_BROWS, LIGHT_BLONDE = 'da41b1ae', '4f8b73eb', '7733f39e', '18661102'
KODAK_HEAD, KODAK_BROWS, KODAK_CHAIN = '443db09c', '95ca904f', '958612ae'
UNKNOWN, UNKNOWN2 = 'abcdef12', '12345678'
NECKLACE = 'a94cdcc3'


def go(b, who='lucia', **c):
    return L.apply(b, {'experimental': True, who: c})


def custom(b, who='lucia', hashes=None, *entries):
    c = {'custom': list(entries)}
    if hashes:
        c['hashes'] = hashes
    return go(b, who, **c)


def kits(b, slot, who='lucia'):
    return MS.kits(b, slot, who)


def cache(b, who='lucia'):
    st = L.worn_state(fl.Save(b).text(L.LOOKS), who)
    return {L._kitid(e): e for e in st['cache'][1]}


def ptrs(b, who='lucia'):
    e = MS.ent(b, who)
    return e[L.K_ACTIVE]['$data'], e[L.K_LAST]['$data']


def first_ok(who, part, role):
    """A kit of another character the repo knows as `part` for this body (from the looks' roles), with a cache entry
    first when there is one."""
    ks = sorted(k for k, r in L.ROLES.items() if r == role and k not in C.OWN[who] and AH.verdict(who, part, k)[0] == 'ok')
    return next((k for k in ks if k in L.ALL_CACHE), ks[0])


def catalogue_piece(who, slot, n=0):
    code = items.WHO_CODE[who]
    ks = sorted('%08x' % h for h, e in items.ITEMS.items() if e.get('l') == 4 and e.get('s') == slot and code in e.get('c', '')
                and e['k'] == 'clothing')
    return ks[n]


def own_copy(b, who='lucia'):
    own = L.read(b)['characters'][who]['own']
    r = {'records': own['records'], 'size': own['size']}
    if own.get('worn'):
        r['worn'] = own['worn']
    return r


def strip(b, who):
    """The looks section as JSON with this character's look records, worn record, render cache and pointers taken out:
    what a custom hash must leave exactly as it was."""
    doc = json.loads(fl.Save(b).text(L.LOOKS))
    e = next(x for x in doc[fl.CODE][fl.key(L.LOOKS)][L.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY[who])
    heads = {'%08x' % s for s, _, _ in L.records(fl.Save(b).text(L.LOOKS), who)} | {'%08x' % WORN}
    for r in e[L.K_SAVED]:
        if r['$key'][2:] in heads:
            r[L.K_KITS] = None
    for k in (L.K_CACHE, L.K_ACTIVE, L.K_LAST):
        e.pop(k, None)
    return doc


class Parse(unittest.TestCase):
    def test_formats(self):
        """0xABCDEF12, abcdef12 (8 hex digits), a whole number (signed or not, 32-bit) and a name the game hashes."""
        h = 0xabcdef12
        for t in ('0xABCDEF12', '0xabcdef12', 'abcdef12', 'ABCDEF12', ' abcdef12 ', str(h), str(h - (1 << 32))):
            self.assertEqual(AH.parse(t)[0], h, t)
        self.assertEqual(AH.parse('0xABCDEF12')[1], 'hex')
        self.assertEqual(AH.parse(str(h))[1], 'decimal')
        self.assertEqual(AH.parse('0x1f'), (0x1f, 'hex'))
        self.assertEqual(AH.parse('12345678'), (0x12345678, 'hex'))      # 8 digits: a kit id, as the page writes them
        self.assertEqual(AH.parse('1234'), (1234, 'decimal'))
        self.assertEqual(AH.parse('-1'), (0xffffffff, 'decimal'))
        self.assertEqual(AH.parse('base'), (0x44e21c90, 'name'))           # joaat('base'), the StateName of most kits
        self.assertEqual(AH.parse('BASE'), (0x44e21c90, 'name'))           # the game hashes names in lower case
        self.assertEqual(AH.parse('garment_s01_x')[1], 'name')

    def test_not_a_hash(self):
        for t in ('', '   ', '0', '0x0', '00000000', '0x123456789', '4294967296', '-2147483649', 'héllo', 'two words',
                  '0xZZ', None, 12345, 'x' * 97, '$0x12345678'):
            self.assertIsNone(AH.parse(t), t)


class Knows(unittest.TestCase):
    def test_known_parts(self):
        """What the repo knows of a kit: the looks' roles, the player's own kits, the Barber's kinds, the catalogue."""
        self.assertEqual(AH.verdict('lucia', 'head', MANDY_HEAD)[0], 'ok')
        self.assertEqual(AH.verdict('lucia', 'hair', MANDY_HAIR)[0], 'ok')
        self.assertEqual(AH.verdict('lucia', 'haircolour', LIGHT_BLONDE)[0], 'ok')
        self.assertEqual(AH.verdict('lucia', 'brows', MANDY_BROWS)[0], 'ok')
        self.assertEqual(AH.verdict('jason', 'beard', HIS_BEARD)[0], 'ok')
        self.assertEqual(AH.verdict('jason', 'brows', HIS_BROW)[0], 'ok')
        self.assertEqual(AH.verdict('jason', 'piece', KODAK_CHAIN)[0], 'ok')
        self.assertEqual(AH.verdict('lucia', 'head', HER_EYES), ('wrong_part', AH.known('lucia', HER_EYES)))
        self.assertEqual(AH.known('lucia', HER_EYES)['what'], 'eyes')
        self.assertEqual(AH.verdict('jason', 'head', MANDY_HEAD)[0], 'other_body')
        self.assertEqual(AH.verdict('lucia', 'head', UNKNOWN), ('unknown', None))

    def test_names(self):
        self.assertEqual(AH.name_of('lucia', MANDY_HEAD), 'Mandy: head')
        self.assertEqual(AH.name_of('lucia', LIGHT_BLONDE), 'Light Blonde')
        self.assertEqual(AH.name_of('lucia', HER_HAIR), 'Default ponytail')
        self.assertIsNone(AH.name_of('lucia', UNKNOWN))

    def test_check(self):
        """GET /api/charlooks/hash's answer: the hash, its name or none, whether it fits, its drawing data."""
        r = AH.check('lucia', 'head', '0x' + MANDY_HEAD.upper())
        self.assertEqual((r['hash'], r['how'], r['name'], r['verdict'], r['cache'], r['worn']),
                         (MANDY_HEAD, 'hex', 'Mandy: head', 'ok', True, True))
        r = AH.check('lucia', 'hair', str(int(UNKNOWN, 16)))
        self.assertEqual((r['hash'], r['how'], r['name'], r['verdict'], r['cache']), (UNKNOWN, 'decimal', None, 'unknown', False))
        self.assertEqual(AH.check('lucia', 'head', HER_EYES)['verdict'], 'wrong_part')
        self.assertEqual(AH.check('lucia', 'head', 'nope nope'), {'verdict': 'bad'})
        self.assertFalse(AH.check('lucia', 'skin', first_ok('lucia', 'skin', 'complexion'))['worn'])
        neck = catalogue_piece('lucia', NECKLACE)
        self.assertEqual(AH.check('lucia', 'piece', neck, '025dd593')['slot'], NECKLACE)   # a catalogue piece: its own slot
        self.assertEqual(AH.check('lucia', 'piece', UNKNOWN, NECKLACE)['slot'], NECKLACE)
        with self.assertRaises(fl.FeatureError):
            AH.check('lucia', 'beard', HIS_BEARD)                                    # no beard part for Lucia
        self.assertIn("if path == '/api/charlooks/hash':", (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8'))


class Parts(unittest.TestCase):
    """Each part, written where a look's own kit of that part goes."""

    def setUp(self):
        self.b = MS.save()

    def written(self, out, log, who='lucia'):
        self.assertEqual(log[-1]['look'], 'custom')
        self.assertEqual(kits(out, SAVED, who), kits(self.b, SAVED, who))         # a saved outfit: never
        self.assertEqual(strip(out, who), strip(self.b, who))                       # nothing else of the section
        s0, s1 = fl.Save(self.b), fl.Save(out)
        i = s0.index(L.LOOKS)
        self.assertEqual([x for j, x in enumerate(s0.secs) if j != i], [x for j, x in enumerate(s1.secs) if j != i])

    def test_head(self):
        out, log = custom(self.b, 'lucia', None, {'part': 'head', 'hash': MANDY_HEAD})
        self.written(out, log)
        for slot in (LOOK, LOOK2):                       # in place of her head, in both records that hold one
            a, z = kits(self.b, slot), kits(out, slot)
            self.assertEqual(z, [MANDY_HEAD if k == HER_HEAD else k for k in a])
        self.assertEqual(kits(out, WORN), kits(self.b, WORN) + [MANDY_HEAD])          # drawn: worn too
        self.assertEqual(cache(out)[MANDY_HEAD], L.ALL_CACHE[MANDY_HEAD])            # with its render-cache entry
        self.assertEqual(log[0]['custom'], [{'hash': MANDY_HEAD, 'part': 'head', 'slot': None, 'name': 'Mandy: head',
                                             'anyway': False, 'worn': True, 'cache': True}])
        self.assertNotIn('noDrawing', log[0])
        self.assertEqual(log[0]['records'], ['%08x' % LOOK2, '%08x' % LOOK])
        self.assertEqual(go(out, custom=[{'part': 'head', 'hash': MANDY_HEAD}]), (out, []))   # the same again: nothing

    def test_hair(self):
        out, log = custom(self.b, 'lucia', None, {'part': 'hair', 'hash': MANDY_HAIR})
        self.written(out, log)
        self.assertEqual(kits(out, LOOK), [MANDY_HAIR if k == HER_HAIR else k for k in kits(self.b, LOOK)])
        self.assertEqual(kits(out, LOOK2), kits(self.b, LOOK2))       # no hair in that record: none added (as a look)
        self.assertEqual(kits(out, WORN)[-1], MANDY_HAIR)
        self.assertEqual(cache(out)[MANDY_HAIR], L.ALL_CACHE[MANDY_HAIR])
        # nothing but the look parts: the barber's hairstyle row (the inventory) is never touched
        self.assertEqual(fl.Save(out).text(money.SEC_INV), fl.Save(self.b).text(money.SEC_INV))

    def test_hair_colour_brows_skin(self):
        """The hair colour, Lucia's brows and the skin tone: the look records only (no look wears them)."""
        skin = first_ok('lucia', 'skin', 'complexion')
        for part, kit, was in (('haircolour', LIGHT_BLONDE, HER_COLOUR), ('brows', MANDY_BROWS, HER_BROWS), ('skin', skin, None)):
            out, log = custom(self.b, 'lucia', None, {'part': part, 'hash': kit})
            self.written(out, log)
            self.assertEqual(kits(out, WORN), kits(self.b, WORN), part)
            self.assertEqual(cache(out), cache(self.b), part)
            a, z = kits(self.b, LOOK), kits(out, LOOK)
            if was:
                self.assertEqual(z, [kit if k == was else k for k in a], part)
            else:                                        # her records hold no skin tone: after the face group's last kit
                face = [i for i, k in enumerate(a) if L.group_of('lucia', k) == 'face']
                self.assertEqual(z, a[:face[-1] + 1] + [kit] + a[face[-1] + 1:])

    def test_overlay_and_tattoo_go_in_beside(self):
        ov = first_ok('lucia', 'overlay', 'overlay')
        out, log = custom(self.b, 'lucia', None, {'part': 'overlay', 'hash': ov}, {'part': 'tattoo', 'hash': UNKNOWN2, 'anyway': True})
        self.written(out, log)
        a, z = kits(self.b, LOOK), kits(out, LOOK)
        self.assertEqual(len(z), len(a) + 2)                       # nothing taken out
        self.assertEqual([k for k in z if k not in (ov, UNKNOWN2)], a)
        last_ov = max(i for i, k in enumerate(a) if C.OWN['lucia'].get(k) == 'overlay')
        self.assertEqual(z[last_ov + 1], ov)                       # beside her last overlay
        self.assertEqual(kits(out, WORN)[-2:], [ov, UNKNOWN2])
        self.assertEqual(log[0]['noDrawing'], [UNKNOWN2] if ov in L.ALL_CACHE else [ov, UNKNOWN2])

    def test_piece(self):
        """A piece of the outfit worn: the worn record only, in place of her catalogue piece on that slot."""
        n1, n2 = catalogue_piece('lucia', NECKLACE, 0), catalogue_piece('lucia', NECKLACE, 1)
        b = MS.save(worn=((MS.OWNGARMENT, int(BASE, 16)), (int(n1, 16), int(BASE, 16)), (0x49b92d9f, int(BASE, 16))))
        out, log = custom(b, 'lucia', None, {'part': 'piece', 'hash': n2})
        self.assertEqual(kits(out, WORN), ['%08x' % MS.OWNGARMENT, n2, '49b92d9f'])
        self.assertEqual(kits(out, LOOK), kits(b, LOOK))
        self.assertEqual(log[0]['custom'][0]['slot'], NECKLACE)
        out, log = custom(b, 'lucia', None, {'part': 'piece', 'hash': UNKNOWN, 'slot': NECKLACE, 'anyway': True})
        self.assertEqual(kits(out, WORN), ['%08x' % MS.OWNGARMENT, UNKNOWN, '49b92d9f'])
        out, log = custom(b, 'lucia', None, {'part': 'piece', 'hash': UNKNOWN, 'anyway': True})   # no slot: beside
        self.assertEqual(kits(out, WORN), kits(b, WORN) + [UNKNOWN])

    def test_jason(self):
        """Jason: his brows (not his beard), his beard, his head, Kodak's chain with its entry."""
        b = self.b
        out, log = custom(b, 'jason', None, {'part': 'brows', 'hash': KODAK_BROWS})
        z = kits(out, LOOK, 'jason')
        self.assertIn(KODAK_BROWS, z)
        self.assertNotIn(HIS_BROW, z)
        self.assertIn(HIS_BEARD, z)                                 # his beard stays
        self.assertEqual(cache(out, 'jason')[KODAK_BROWS], L.ALL_CACHE[KODAK_BROWS])   # his looks wear brows
        beard = next('%08x' % h for h in sorted(BB.BEARD_KITS) if '%08x' % h != HIS_BEARD
                     and AH.verdict('jason', 'beard', '%08x' % h)[0] == 'ok')
        out, log = custom(b, 'jason', None, {'part': 'beard', 'hash': beard})
        z = kits(out, LOOK, 'jason')
        self.assertEqual(z, [beard if k == HIS_BEARD else k for k in kits(b, LOOK, 'jason')])
        out, log = custom(b, 'jason', None, {'part': 'head', 'hash': KODAK_HEAD}, {'part': 'piece', 'hash': KODAK_CHAIN})
        self.assertEqual(kits(out, LOOK, 'jason'), [KODAK_HEAD if k == HIS_HEAD else k for k in kits(b, LOOK, 'jason')])
        self.assertEqual(kits(out, WORN, 'jason')[-2:], [KODAK_HEAD, KODAK_CHAIN])
        for k in (KODAK_HEAD, KODAK_CHAIN):
            self.assertEqual(cache(out, 'jason')[k], L.ALL_CACHE[k])
        self.assertEqual(kits(out, LOOK), kits(b, LOOK))            # Lucia's look: untouched

    def test_own_kit_isnt_worn(self):
        """A kit of the player's own goes into the look records only (no look and no game save wears one)."""
        out, log = custom(self.b, 'jason', None, {'part': 'beard', 'hash': HIS_BEARD})
        self.assertEqual(out, self.b)
        self.assertEqual(log, [])

    def test_pointers(self):
        """A drawn piece with an entry: both outfit pointers on the worn record, as for a look; without one, left."""
        b = MS.save(ptr=SAVED)
        out, _ = custom(b, 'lucia', None, {'part': 'head', 'hash': MANDY_HEAD})
        self.assertEqual(ptrs(out), ('0x%08x' % WORN,) * 2)
        out, _ = custom(b, 'lucia', None, {'part': 'head', 'hash': UNKNOWN, 'anyway': True})
        self.assertEqual(ptrs(out), ('0x%08x' % SAVED,) * 2)

    def test_with_a_look(self):
        """Picked with a look: the look first, then the hash (a second pass), as two lines of the log."""
        vicki_head = first_ok('lucia', 'head', 'head')
        out, log = go(self.b, preset='mandy', parts=['face', 'hair', 'body'], custom=[{'part': 'head', 'hash': vicki_head}])
        self.assertEqual([x['look'] for x in log], ['mandy', 'custom'])
        z = kits(out, LOOK)
        self.assertIn(vicki_head, z)
        self.assertNotIn(MANDY_HEAD, z)
        self.assertIn(MANDY_HAIR, z)


class Unknown(unittest.TestCase):
    def test_unknown_needs_anyway(self):
        b = MS.save()
        with self.assertRaises(fl.FeatureError) as e:
            custom(b, 'lucia', None, {'part': 'hair', 'hash': UNKNOWN})
        self.assertEqual((str(e.exception), e.exception.detail), ('hash_unknown', UNKNOWN))
        out, log = custom(b, 'lucia', None, {'part': 'hair', 'hash': '0x' + UNKNOWN.upper(), 'anyway': True})
        self.assertEqual(kits(out, LOOK), [UNKNOWN if k == HER_HAIR else k for k in kits(b, LOOK)])
        self.assertEqual(kits(out, WORN)[-1], UNKNOWN)
        self.assertNotIn(UNKNOWN, cache(out))                       # no drawing data: none written
        self.assertEqual(cache(out), cache(b))
        x = log[0]
        self.assertEqual((x['custom'][0]['anyway'], x['custom'][0]['name'], x['custom'][0]['cache']), (True, None, False))
        self.assertEqual(x['noDrawing'], [UNKNOWN])
        self.assertIn("without the game's drawing data", x['note'])
        self.assertIn('may not show', x['note'])

    def test_known_wrong_part_has_no_override(self):
        b = MS.save()
        for part, kit, code in (('head', HER_EYES, 'hash_wrong_part'), ('tattoo', MANDY_HAIR, 'hash_wrong_part'),
                                ('piece', MANDY_HEAD, 'hash_wrong_part')):
            for anyway in (False, True):
                with self.assertRaises(fl.FeatureError) as e:
                    custom(b, 'lucia', None, {'part': part, 'hash': kit, 'anyway': anyway})
                self.assertEqual(str(e.exception), code)
        with self.assertRaises(fl.FeatureError) as e:
            custom(b, 'lucia', None, {'part': 'head', 'hash': HER_EYES})
        self.assertEqual(e.exception.detail, HER_EYES + ':eyes')
        with self.assertRaises(fl.FeatureError) as e:
            custom(b, 'jason', None, {'part': 'head', 'hash': MANDY_HEAD, 'anyway': True})
        self.assertEqual(str(e.exception), 'hash_other_body')

    def test_bad_requests(self):
        b = MS.save()
        bad = [
            ({'part': 'head', 'hash': 'xyz!'}, 'hash_bad'), ({'part': 'head', 'hash': '0'}, 'hash_bad'),
            ({'part': 'head', 'hash': '0x123456789'}, 'hash_bad'), ({'part': 'eyes', 'hash': MANDY_HEAD}, 'bad_request'),
            ({'part': 'beard', 'hash': HIS_BEARD}, 'bad_request'),                    # no beard part for Lucia
            ({'part': 'head', 'hash': MANDY_HEAD, 'slot': NECKLACE}, 'bad_request'),  # a slot is a piece's
            ({'part': 'piece', 'hash': UNKNOWN, 'slot': 'deadbeef', 'anyway': True}, 'bad_request'),
            ({'part': 'head', 'hash': MANDY_HEAD, 'anyway': 'yes'}, 'bad_request'),
            ({'part': 'head', 'hash': MANDY_HEAD, 'name': 'x'}, 'bad_request')]
        for e, code in bad:
            with self.assertRaises(fl.FeatureError, msg=e) as x:
                custom(b, 'lucia', None, e)
            self.assertEqual(str(x.exception), code, e)
        for c in ({'custom': []}, {'custom': [{'part': 'head', 'hash': MANDY_HEAD}] * 2},
                  {'custom': [{'part': 'head', 'hash': MANDY_HEAD}, {'part': 'head', 'hash': first_ok('lucia', 'head', 'head')}]},
                  {'custom': [{'part': 'head', 'hash': MANDY_HEAD}], 'hashes': [['xyz', 'head']]},
                  {'custom': [{'part': 'head', 'hash': MANDY_HEAD}], 'hashes': [[UNKNOWN, 'eyes']]},
                  {'custom': [{'part': 'head', 'hash': MANDY_HEAD}], 'restore': own_copy(b)},
                  {'shape': {}, 'hashes': [[UNKNOWN, 'hair']]}):
            with self.assertRaises(fl.FeatureError, msg=c) as x:
                go(b, **c)
            self.assertEqual(str(x.exception), 'bad_request', c)
        with self.assertRaises(fl.FeatureError) as x:
            L.apply(b, {'lucia': {'custom': [{'part': 'head', 'hash': MANDY_HEAD}]}})
        self.assertEqual(str(x.exception), 'experimental_off')

    def test_no_face_left(self):
        """A write that would leave a record without a head or eyes the repo knows is refused ("Put back" finds the
        look by one): her eyes marked as an earlier custom head, then an unknown head over them."""
        b = MS.save()
        with self.assertRaises(fl.FeatureError) as x:
            custom(b, 'lucia', [[HER_EYES, 'head']], {'part': 'head', 'hash': UNKNOWN, 'anyway': True})
        self.assertEqual(str(x.exception), 'hash_no_face')


class PutBack(unittest.TestCase):
    MIX = [{'part': 'head', 'hash': MANDY_HEAD}, {'part': 'hair', 'hash': UNKNOWN, 'anyway': True},
           {'part': 'haircolour', 'hash': LIGHT_BLONDE}, {'part': 'tattoo', 'hash': UNKNOWN2, 'anyway': True},
           {'part': 'piece', 'hash': 'deadbeef', 'slot': NECKLACE, 'anyway': True}]
    HASHES = [[MANDY_HEAD, 'head'], [UNKNOWN, 'hair'], [LIGHT_BLONDE, 'haircolour'], [UNKNOWN2, 'tattoo'],
              ['deadbeef', 'piece', NECKLACE]]

    def test_restore_byte_for_byte(self):
        """The own look's copy (read() 'own', kept before the first hash) with the hashes written: the file comes back
        byte for byte, through charlooks and through savedit, for Lucia and Jason; the check says it matches."""
        b = MS.save()
        for who, mix, hashes in (('lucia', self.MIX, self.HASHES),
                                 ('jason', [{'part': 'head', 'hash': KODAK_HEAD}, {'part': 'piece', 'hash': KODAK_CHAIN},
                                            {'part': 'hair', 'hash': UNKNOWN, 'anyway': True}],
                                  [[KODAK_HEAD, 'head'], [KODAK_CHAIN, 'piece'], [UNKNOWN, 'hair']])):
            own = own_copy(b, who)
            out, log = go(b, who, custom=mix)
            self.assertNotEqual(out, b)
            r = dict(own, hashes=hashes)
            self.assertEqual(L.restore_check(out, who, r)['match'], True, who)
            back, log = go(out, who, restore=r)
            self.assertEqual(back, b, who)
            self.assertEqual(log[0]['look'], 'restore')
            back2, _ = savedit.apply(out, {'charLooks': {'experimental': True, who: {'restore': r}}})
            self.assertEqual(back2, b, who)

    def test_restore_without_the_list(self):
        """Without the hashes, a kit the repo doesn't know looks like the player's own: the exact restore says the
        copy doesn't match (the page always sends them with the copy it keeps them with)."""
        b = MS.save()
        out, _ = go(b, custom=self.MIX)
        with self.assertRaises(fl.FeatureError) as x:
            go(out, restore=own_copy(b))
        self.assertEqual(str(x.exception), 'restore_mismatch')
        known, _ = go(b, custom=[{'part': 'head', 'hash': MANDY_HEAD}])       # known kits only: as for a look
        self.assertEqual(go(known, restore=own_copy(b))[0], b)

    def test_other_ways_back(self):
        """'own' (the look the game gives) and "Put it back anyway" take every hash out with 'hashes'."""
        b = MS.save()
        out, _ = go(b, custom=self.MIX)
        mine = {h for h, *_ in self.HASHES}
        back, _ = go(out, preset='own', parts=['face', 'hair', 'body'], hashes=self.HASHES)
        for slot in (LOOK, LOOK2, WORN):
            self.assertFalse(mine & set(kits(back, slot)), slot)
        back, log = go(out, restore=dict(own_copy(b), anyway=True, hashes=self.HASHES))
        self.assertTrue(log[0].get('anyway'))
        for slot in (LOOK, LOOK2, WORN):
            self.assertFalse(mine - {'deadbeef'} & set(kits(back, slot)), slot)
        self.assertEqual(L.read(back)['characters']['lucia']['now'], 'own')

    def test_later_hash_replaces_an_unknown_one(self):
        """A second custom hash of the same part takes the place of an earlier one the repo doesn't know ('hashes')."""
        b = MS.save()
        out, _ = go(b, custom=[{'part': 'hair', 'hash': UNKNOWN, 'anyway': True}])
        out2, _ = go(out, custom=[{'part': 'hair', 'hash': MANDY_HAIR}], hashes=[[UNKNOWN, 'hair']])
        self.assertEqual(kits(out2, LOOK), [MANDY_HAIR if k == HER_HAIR else k for k in kits(b, LOOK)])
        self.assertNotIn(UNKNOWN, kits(out2, WORN))
        self.assertEqual(cache(out2)[MANDY_HAIR], L.ALL_CACHE[MANDY_HAIR])
        # a look picked over them takes them out with its parts
        out3, _ = go(out, preset='mandy', parts=['hair'], hashes=[[UNKNOWN, 'hair']])
        self.assertNotIn(UNKNOWN, kits(out3, LOOK))
        self.assertNotIn(UNKNOWN, kits(out3, WORN))


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const cut = (a, z) => js.slice(js.indexOf(a), js.indexOf(z));
const src = cut('  // ---- Character looks', '  // ---- Play as another character');
const store = {};
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {}, slot: 'f', tab: 'npcswap'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, sign: r => `<sign:${r}>`, EXP: false,
  WD_EXP_GO: 'Turn on Experimental options', wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`,
  ERR: {}, D: {}, draftOf: f => ctx.D, mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f'}), toast: (m) => { ctx.last = m; },
  wdRender() {}, $: () => null, CSS: {escape: s => s}, localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
  api: async () => ({}), document: {addEventListener() {}}, JSON, Object, Array, Number, Set, console, setTimeout,
};
ctx.wdExp = () => ctx.EXP;
vm.runInNewContext(src + '\nthis.api2 = {nsHashHtml, onCharLooks, clEdit, clKept, clRestoreOf, ahHashes};', ctx);
const A = ctx.api2, c = R.characters.lucia;
const off = A.nsHashHtml({file: 'f'}, 'lucia', c, null, false);
ctx.EXP = true;
const on = A.nsHashHtml({file: 'f'}, 'lucia', c, null, true);
(async () => {
  await A.onCharLooks('cl-ah-add', {dataset: {who: 'lucia'}, ahEntry: {part: 'head', hash: 'da41b1ae'}});
  await A.onCharLooks('cl-ah-add', {dataset: {who: 'lucia'}, ahEntry: {part: 'hair', hash: 'abcdef12', anyway: true}});
  await A.onCharLooks('cl-ah-add', {dataset: {who: 'lucia'}, ahEntry: {part: 'hair', hash: '4f8b73eb'}});   // one hair: the new one
  const staged = A.clEdit(ctx.D.charLooks), kept = A.clKept('f', 'lucia');
  const listed = A.nsHashHtml({file: 'f'}, 'lucia', c, staged.lucia, true);
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'mandy'}});
  const withLook = A.clEdit(ctx.D.charLooks);
  await A.onCharLooks('cl-restore', {dataset: {who: 'lucia'}});
  const back = A.clEdit(ctx.D.charLooks);
  console.log(JSON.stringify({off, on, staged, kept: !!kept, custom: kept && kept.custom, listed, withLook, back}));
})();
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageRun(unittest.TestCase):
    def test_section_and_pick(self):
        """The section drawn by the page's own code: off without Experimental options, the warning before; a hash added
        keeps the own look first and remembers the hash; one per part; kept with a look; the way back sends them."""
        b = MS.save()
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(L.read(b, lazy=True), fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        r = json.loads(proc.stdout)
        for h in (r['off'], r['on']):
            self.assertIn('Custom hash', h)
            self.assertIn('Experimental: a custom hash may not work.', h)
            self.assertIn('may make the game load the character oddly', h)
            self.assertIn('Always keep the backup of your save. To undo it, put Lucia’s own look back above.', h)
            self.assertIn('<risk:experimental>', h)
        self.assertIn('Turn on Experimental options at the top of this page to add a custom hash.', r['off'])
        self.assertEqual(r['off'].count('disabled'), 3)                         # the part, the hash box, Check
        self.assertNotIn('disabled', r['on'])
        self.assertNotIn('data-ah-part data-who="lucia" disabled', r['on'])
        self.assertNotIn('value="beard"', r['on'])                              # Jason's part only
        self.assertEqual(r['staged'], {'lucia': {'custom': [{'part': 'head', 'hash': 'da41b1ae'}, {'part': 'hair', 'hash': '4f8b73eb'}],
                                                 'hashes': [['da41b1ae', 'head'], ['abcdef12', 'hair'], ['4f8b73eb', 'hair']]}})
        self.assertTrue(r['kept'])
        self.assertEqual(r['custom'], [['da41b1ae', 'head'], ['abcdef12', 'hair'], ['4f8b73eb', 'hair']])
        self.assertIn('Picked, written when you save', r['listed'])
        self.assertIn('0xDA41B1AE', r['listed'])
        self.assertEqual(r['withLook']['lucia']['preset'], 'mandy')             # a look picked: the hashes stay with it
        self.assertEqual(r['withLook']['lucia']['custom'], r['staged']['lucia']['custom'])
        self.assertEqual(r['withLook']['lucia']['hashes'], r['custom'])
        self.assertNotIn('custom', r['back']['lucia'])                          # the way back: no hashes picked ...
        self.assertEqual(r['back']['lucia']['restore']['hashes'], r['custom'])  # ... and the ones written sent with it
        # what the page sends, the engine takes
        out, log = L.apply(b, {'experimental': True, **r['staged']})
        self.assertEqual([x['look'] for x in log], ['custom'])
        own = L.read(b)['characters']['lucia']['own']
        back, _ = L.apply(out, {'experimental': True, 'lucia': {'restore': {**r['back']['lucia']['restore'], 'records': own['records'],
                                                                                 'size': own['size'], 'worn': own.get('worn')}}})
        self.assertEqual(back, b)


class Page(unittest.TestCase):
    def test_section_in_npc_swap(self):
        """Under the looks in NPC swap, behind Experimental options, with the warning after Save edits too."""
        panel = APP[APP.index('  function panelNpcSwap(s) {'):APP.index('  // open NPC swap (for a character')]
        self.assertIn('nsHashHtml(s, who, c, pick, on)', panel)
        self.assertIn('ahAfterNote(changes)', APP)
        self.assertIn("c.look === 'custom'", APP)
        for k in ('save_hash_bad', 'save_hash_wrong_part', 'save_hash_other_body', 'save_hash_unknown', 'save_hash_no_face'):
            self.assertIn(k + ':', APP)

    def test_find_a_feature(self):
        """Find a feature finds it for "hash", "custom hash", "any hash", "code on character" and "model hash" (the English
        words are searched in every language, and the translated ones too), and a pasted hash offers it."""
        find = APP[APP.index("    ['Custom hash', [W_EDIT, 'NPC swap']"):]
        words = find[find.index("'") + len("'Custom hash', [W_EDIT, 'NPC swap'], '") - 1:].split("'")[1]
        for w in ('hash', 'custom hash', 'any hash', 'code on character', 'model hash'):
            self.assertIn(w, words)
        self.assertIn("find: 'Custom hash'", find[:find.index('\n')])
        self.assertIn("r('Put this hash on Lucia or Jason', [W_EDIT, 'NPC swap'], {tab: 'npcswap', find: 'Custom hash', paste: {ah: c.code}}", APP)
        self.assertIn('if (p.ah) Object.assign(S.wd.ah ||= {}, {text: p.ah, r: null});', APP)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            self.assertTrue(d.get('Custom hash'), code)
            self.assertIn('hash', d[words].split(), code)

    def test_words_in_every_language(self):
        """Every new string in all 14 languages, no em or en dash, the names kept."""
        keys = [
            'Custom hash', 'Experimental: a custom hash may not work.',
            'Save Garage writes the hash into the part you pick, the way a look’s own piece of that part is written. A hash the game doesn’t expect for that part may not show, may show wrongly, or may make the game load the character oddly.',
            'Always keep the backup of your save. To undo it, put Lucia’s own look back above.',
            'Always keep the backup of your save. To undo it, put Jason’s own look back above.',
            'Custom hashes are in Lucia’s look. If the game doesn’t show them, shows them wrongly or loads her oddly, put her own look back in NPC swap and send the save again, or use your backup.',
            'Custom hashes are in Jason’s look. If the game doesn’t show them, shows them wrongly or loads him oddly, put his own look back in NPC swap and send the save again, or use your backup.',
            'Unknown hash', 'Write it anyway. I know it may not work.', 'Check this hash', 'Add this hash', 'Face (the head)',
            'A piece of the outfit worn', 'Make-up or a skin overlay', 'Skin tone', '{0} custom hashes picked', 'Lucia: {0} custom hashes',
            'Jason: {0} custom hash', 'Put this hash on Lucia or Jason', 'Turn on Experimental options at the top of this page to add a custom hash.',
            'Save Garage doesn’t know this hash, so it can’t check that it is a kit for this part.',
            'That isn’t a hash. Type 0x and up to 8 hex digits, 8 hex digits, a whole number, or a name.']
        for k in keys:
            if '{0}' not in k:
                self.assertIn(k, APP)
            self.assertNotIn('\u2014', k)
            self.assertNotIn('\u2013', k)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in keys:
                v = d.get(k)
                self.assertTrue(v, (code, k))
                self.assertNotIn('\u2014', v, (code, k))
                self.assertNotIn('\u2013', v, (code, k))
                for name in ('Save Garage', 'Lucia', 'Jason'):
                    self.assertLessEqual(name in k, name in v, (code, name, k))
                self.assertEqual(k.count('{0}'), v.count('{0}'), (code, k))
        for s in (L.__doc__, AH.__doc__):
            self.assertNotIn('\u2014', s)

    def test_release_note(self):
        p = pathlib.Path('/home/helm/projects/gta-6-save/dev_scratch/release_notes/1.62.0.md')
        if not p.exists():
            self.skipTest('release notes are not on this machine')
        t = p.read_text(encoding='utf-8')
        line = next((x for x in t.splitlines() if 'Custom hash' in x), '')
        self.assertIn('xperimental', line)
        self.assertNotIn('\u2014', line)


if __name__ == '__main__':
    unittest.main()
