"""A play-as look takes the player's own facial hair out of the worn outfit too (1.58.0, beardfix-158; GitHub #312).

Hasta187: trying Jason looks, the beard Jason had on stayed and the look's stubble went on top. A look's face replaced
his in the look records (his beard among the face kits), but the worn record 9d26590d kept his own pieces: only another
look's came out of it. No game-written save on hand holds his beard there (the barber writes the look records, the game
writes no cache entry for the player's own kits), but Character glitches and the Barber can put one there. Now every
face look (hand-made and generated) takes his own beards, stubble, beard colours and skin overlays out of the worn
record, and Lucia's own brows and lashes when the look brings its own; the kept copy puts them back byte for byte.
Synthetic saves (test_mandysave_157's game-shaped PlayerAppearance) and, when they are on this machine, the game-written
saves with a barber beard."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import os
import unittest
import zipfile

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import money
import test_mandysave_157 as MS
import test_outfits as T

BASE = MS.BASE
LOOK, LOOK2, WORN = MS.LOOK, MS.LOOK2, MS.WORN
GARMENT = 0x239be3cc                                         # a garment: clothes stay
# the barber's 'Patchy Chevron & Goatee' as the game wears it (a2793f3a) in 'Dark Chestnut Brown' (the item kit
# 83aa2aea and its four shades), his own Short stubble 1f9f4954 and one of his own skin overlays 0a10293e
BEARD = ['a2793f3a', '83aa2aea', '1ca0b427', '95d358b0', 'd78b3d56', 'aa2d3930']
FACIAL = BEARD + ['1f9f4954', '0a10293e']
DEV = '/home/helm/projects/gta-6-save/saves/'
# game-written saves whose Jason wears a barber beard and its colour in his look records
REAL = [DEV + 'SARC0000', DEV + 'PPSA29660.zip!sdimg_SAVEDATASARC0014/SARC0014',
        DEV + '20261206-175125.zip!20261206-175125/dec/sdimg_SAVEDATASARC0001/SARC0001']


def h(k):
    return int(k, 16)


def jason_look():
    """Jason's base look as the game writes it with a barber beard in place of his story stubble."""
    o = L.OWN_LOOK['jason']
    face = [k for k in o['face'] if k != '1f9f4954']
    return [(h(k), BASE) for k in face + o['hair'] + BEARD + o['body']] + [(0x6f26d753, BASE)]


def save(jason_worn=(), lucia_worn=(), ptr=WORN):
    """Both characters' looks; the worn records hold a garment and the given kits (his beard, her brows)."""
    look = MS.her_look()
    luc = {LOOK: (look, 0, 0), LOOK2: (look[:12], 0, 0),
           WORN: ([(GARMENT, BASE)] + [(h(k), BASE) for k in lucia_worn], 0, 0)}
    jl = jason_look()
    jas = {LOOK: (jl, 0, 0), LOOK2: (jl, 0, 0), WORN: ([(GARMENT, BASE)] + [(h(k), BASE) for k in jason_worn], 0, 0)}
    return money.repad(T.save(app=MS.appearance(luc, jas, ptr)))


def jason_looks():
    return [p for (w, pid), p in L.PRESETS.items() if w == 'jason' and pid != 'own']


def go(b, who, **c):
    return L.apply(b, {'experimental': True, who: c})


def facial(kits, who='jason'):
    return [k for k in kits if L.grooming(who, k)]


class Data(unittest.TestCase):
    def test_grooming_kits(self):
        """His beards, stubble, beard colour kits and skin overlays are his facial hair; his head, clothes and hair
        colour aren't. Her brows and lashes are hers; her overlays and the barber's hair aren't."""
        for k in FACIAL + ['025f155a', '8580b9d6', 'df1c327e', '922b201d', '4f935c6b']:
            self.assertTrue(L.grooming('jason', k), k)
        for k in ('1ffa54dc', '90355d25', 'cce8414e', '1aa4451f', '%08x' % GARMENT, 'b9bab173'):
            self.assertIsNone(L.grooming('jason', k), k)
        for k in ('2e50b2e8', '5305781b', 'ed030e9a'):
            self.assertTrue(L.grooming('lucia', k), k)
        for k in ('9b098d4e', 'adb206b7', 'c3705dc9', '446b58a5'):
            self.assertIsNone(L.grooming('lucia', k), k)

    def test_beard_colour_with_the_beard(self):
        """Every kit of a beard colour is in the face group with the beard (1.57.0 put the shades in the hair group, so
        a face-only look left them)."""
        for k in BEARD + ['922b201d', '4f935c6b', 'ef637836', '458f434e', '7f232e65']:
            self.assertEqual(L.group_of('jason', k), 'face', k)
        self.assertEqual(L.group_of('jason', 'cce8414e'), 'hair')          # his hairstyle and colours stay hair
        self.assertEqual(L.group_of('jason', '1aa4451f'), 'hair')


    def test_no_look_wears_facial_hair(self):
        """No look's drawn pieces (the worn record's) are the player's own facial hair. 1.59.0 (jasonlook): Jason's
        looks wear their own brows and beards there (some are the barber's beard kits, as a2793f3a), and taking his
        facial hair out never takes one of them (own_grooming_out keeps the look's worn pieces)."""
        n = 0
        for (who, pid), p in L.PRESETS.items():
            worn = [k for k, _ in p.get('worn') or []]
            self.assertEqual([k for k in worn if L.grooming(who, k) and k in L.C.OWN[who]], [], (who, pid))
            if who == 'lucia':
                self.assertEqual([k for k in worn if L.grooming(who, k)], [], pid)
            self.assertEqual(L.own_grooming_out(who, [(k, '44e21c90') for k in worn], p), [(k, '44e21c90') for k in worn])
            n += sum(1 for k in worn if L.grooming(who, k))
        self.assertGreater(n, 300)


class Write(unittest.TestCase):
    def test_every_jason_look(self):
        """Every Jason look (hand-made and generated) on a save whose worn outfit holds his beard: the beard, its
        colour, his stubble and his overlay are out of the worn outfit and the look records, the clothes stay, the
        same edit again changes nothing, and the kept copy gives the save back byte for byte."""
        b = save(FACIAL)
        own = L.read(b)['characters']['jason']['own']
        self.assertEqual(MS.kits(b, WORN, 'jason'), ['%08x' % GARMENT] + FACIAL)
        n = 0
        for p in jason_looks():
            if 'face' not in L._choice('jason', {'preset': p['id']})[1][1] or p.get('community'):
                continue                    # (1.59.1: a community save's look wears its clothes: test_nikonicole_1591)
            out, log = go(b, 'jason', preset=p['id'])
            look = {k for g in L.GROUPS for k, _ in p[g]}
            worn = MS.kits(out, WORN, 'jason')
            self.assertEqual(worn[0], '%08x' % GARMENT, p['id'])
            mine = [k for k, _ in p.get('worn') or []]                   # 1.59.0: but its own brows and beards
            self.assertEqual([k for k in facial(worn) if k not in mine], [], p['id'])   # none of his facial hair there
            self.assertTrue(log[0]['worn'], p['id'])
            for slot in (LOOK, LOOK2):
                self.assertEqual([k for k in MS.kits(out, slot, 'jason') if k in BEARD and k not in look
                                  and not L.keeps_own('jason', k, p)], [], (p['id'], slot))   # 1.59.0: his beard colour stays
            cache = [x[L.P.K_KIT]['$data'][2:] for x in MS.ent(out, 'jason')[L.K_CACHE]]
            self.assertEqual([k for k in facial(cache) if k not in look], [], p['id'])
            self.assertEqual(go(out, 'jason', preset=p['id']), (out, []), p['id'])
            back, _ = go(out, 'jason', restore=own)
            self.assertEqual(back, b, p['id'])
            n += 1
        self.assertGreater(n, 700)

    def test_hand_made_and_generated(self):
        """(a) a hand-made look and (b) a generated one: his own facial hair out of the worn outfit, the look's drawn
        pieces after his clothes; Alex's own stubble (1f9f4954, his too) is in the look records only, as a look's brows
        and beards always are."""
        b = save(FACIAL)
        for pid in ('drequan', 'castro', 'abe_gonzales', 'alex', 's_m_x_aa_tacobomb_00'):
            p = L.PRESETS[('jason', pid)]
            out, _ = go(b, 'jason', preset=pid)
            worn = [k for k, _ in p['worn']]
            self.assertEqual(MS.kits(out, WORN, 'jason'), ['%08x' % GARMENT] + worn, pid)
            recs = MS.kits(out, LOOK, 'jason')
            look = {k for g in L.GROUPS for k, _ in p[g]}
            # 1.59.0 (jasonlook): his own skin overlays and beard colour stay in the look records (keeps_own), as the
            # working Jason saves keep them; his beards and stubble go
            self.assertEqual([k for k in facial(recs) if k not in look and not L.keeps_own('jason', k, p)], [], pid)
            self.assertNotIn('a2793f3a' if 'a2793f3a' not in look else '1f9f4954', recs, pid)

    def test_hair_only_keeps_the_beard(self):
        """A look of the hair only leaves his face, beard and stubble where they are."""
        b = save(FACIAL)
        out, _ = go(b, 'jason', preset='drequan', parts=['hair'])
        self.assertEqual(facial(MS.kits(out, WORN, 'jason')), FACIAL)
        self.assertEqual([k for k in MS.kits(out, LOOK, 'jason') if k in BEARD], BEARD)

    def test_face_only_takes_the_beard_colour(self):
        """A face-only look takes the beard out; his hair colours stay. 1.59.0 (jasonlook): his beard colour's kits
        stay too, as the working Jason saves (Kodak, Raymond) keep them, unless the look brings a beard colour."""
        b = save()
        out, _ = go(b, 'jason', preset='drequan', parts=['face'])
        recs = MS.kits(out, LOOK, 'jason')
        self.assertEqual([k for k in recs if k in BEARD], BEARD[1:])
        self.assertTrue(set(L.OWN_LOOK['jason']['hair']) <= set(recs))

    def test_over_another_look_and_own(self):
        """A look over another, then the kept copy: the original; the game's own look ('own') without a copy leaves his
        clothes in the worn outfit and no look piece."""
        b = save(FACIAL)
        own = L.read(b)['characters']['jason']['own']
        out, _ = go(b, 'jason', preset='drequan')
        out, _ = go(out, 'jason', preset='alex')
        direct, _ = go(b, 'jason', preset='alex')
        self.assertEqual(MS.kits(out, WORN, 'jason'), MS.kits(direct, WORN, 'jason'))
        back, _ = go(out, 'jason', restore=own)
        self.assertEqual(back, b)
        mine, _ = go(out, 'jason', preset='own')
        self.assertEqual(MS.kits(mine, WORN, 'jason'), ['%08x' % GARMENT])
        self.assertEqual(L.read(mine)['characters']['jason']['now'], 'own')

    def test_lucia_brows_and_lashes(self):
        """Lucia's own brows and lashes in the worn outfit go when the look brings its own (Annabelle: both; Nicole:
        lashes, her brows are the barber's Angled brows; Ali brings neither: the barber's brows and her lashes), each
        kind on its own; the copy gives the save back. (1.59.1: Nicole is a community save's look now, written as that
        save holds it, her clothes in the worn outfit: test_nikonicole_1591.)"""
        b = save(lucia_worn=('2e50b2e8', '5305781b'))
        own = L.read(b)['characters']['lucia']['own']
        for pid, left in (('annabelle', []), ('ali', ['2e50b2e8', '5305781b']), ('andy', ['2e50b2e8', '5305781b'])):
            p = L.PRESETS[('lucia', pid)]
            out, _ = go(b, 'lucia', preset=pid)
            worn = MS.kits(out, WORN)
            self.assertEqual(worn, ['%08x' % GARMENT] + left + [k for k, _ in p['worn']], pid)
            self.assertEqual(go(out, 'lucia', preset=pid), (out, []), pid)
            back, _ = go(out, 'lucia', restore=own)
            self.assertEqual(back, b, pid)

    def test_story_disguise_and_confirmed(self):
        """A story disguise changes his face too: his facial hair leaves the worn outfit, nothing goes in; a confirmed
        look takes her brows and lashes out with the face, as before."""
        b = save(FACIAL, lucia_worn=('2e50b2e8', '5305781b'))
        story = next(p for (w, _), p in L.PRESETS.items() if w == 'jason' and p['src'] == 'story')
        out, _ = go(b, 'jason', preset=story['id'])
        self.assertEqual(MS.kits(out, WORN, 'jason'), ['%08x' % GARMENT])
        out, _ = go(b, 'lucia', preset='mandy')
        self.assertEqual([k for k in facial(MS.kits(out, WORN), 'lucia') if k in ('2e50b2e8', '5305781b')], [])


def _read(path):
    if '!' in path:
        z, n = path.split('!')
        with zipfile.ZipFile(z) as f:
            return f.read(n)
    with open(path, 'rb') as f:
        return f.read()


@unittest.skipUnless(os.path.exists(DEV + 'SARC0000'), 'game-written saves not on this machine')
class RealSaves(unittest.TestCase):
    def test_barber_beard(self):
        """Game-written saves with a barber beard: no facial hair of his in the worn outfit or the cache before or after
        a hand-made and a generated look (the game keeps it in the look records), none left in the look records, and
        the kept copy gives the save back."""
        for path in REAL:
            if not os.path.exists(path.split('!')[0]):
                continue
            b = _read(path)
            r = L.read(b)['characters']['jason']
            self.assertEqual(r['now'], 'own', path)
            self.assertTrue([k for k in MS.kits(b, LOOK, 'jason') if L._bkind('jason', k) == 'beard'], path)
            self.assertEqual(facial(MS.kits(b, WORN, 'jason')), [], path)
            for pid in ('drequan', 'alex'):
                p = L.PRESETS[('jason', pid)]
                look = {k for g in L.GROUPS for k, _ in p[g]}
                for parts in (['face', 'hair', 'body'], ['face']):
                    out, _ = go(b, 'jason', preset=pid, parts=parts)
                    for slot, _, kits in L.records(L.fl.Save(out).text(L.LOOKS), 'jason'):
                        # 1.59.0: his own skin overlays and beard colour stay (keeps_own)
                        self.assertEqual([k for k, _ in kits if L.grooming('jason', k) and k not in look
                                          and not L.keeps_own('jason', k, p)], [], (path, pid, '%08x' % slot))
                    self.assertEqual([k for k in facial(MS.kits(out, WORN, 'jason')) if k not in look], [], (path, pid))
                    cache = [x[L.P.K_KIT]['$data'][2:] for x in MS.ent(out, 'jason')[L.K_CACHE]]
                    self.assertEqual([k for k in facial(cache) if k not in look], [], (path, pid))
                    back, _ = go(out, 'jason', restore=r['own'])
                    self.assertEqual(back, b, (path, pid, parts))


if __name__ == '__main__':
    unittest.main()
