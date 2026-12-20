# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""hairfix-160: with Hair ticked a Lucia look gave her "a face full of piercings" at every load and the hair didn't
stick, and a story hairstyle (Chapter 2 waves) went back to a ponytail with the same piercings after a save in the game
(a player's report, 1.59.1, the generated looks and the hand-made ones alike). engine/charlooks.py THE BARBER'S
HAIRSTYLE ROW and engine/barber.py STORY STYLES AND THE HAIRSTYLE ROW have the evidence: the game keeps no hairstyle row
beside hair the barber doesn't sell, and Save Garage's writes left her row there.
Checked here: the shape of the saves (every unedited save with a row wears its style; every one with a story style has
no row; the before save of the confirmed looks is the bad shape), then the fixed writes: a Lucia look with Hair, a
story style from the Barber and from Story hairstyles take her one hairstyle row out (and only that), the same edit
again changes nothing, "Put back" gives the file back byte for byte, and the page says it under the parts."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import unittest
import zipfile

import synth  # noqa: F401  (puts engine on sys.path)
import barber as BB
import charlooks as L
import featurelib as fl
import guns
import money
import storyhair as SH
import test_charlooks_157 as CL

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
SAVES = pathlib.Path('/home/helm/projects/gta-6-save/saves')
PS5_ZIP = SAVES / 'Grand_Theft_Auto_VI_PPSA01547_dec_MANDY.zip'
# one player's PS5 slots, as the game wrote them: 'Welcome to Vice City' (row and hair a6beb8f3, the barber's "Wavy
# Ponytail"), 'Girls' Trip' (Chapter 2 waves a187dec1, no row), 'Swamped' (story ponytail 02b84ee7, no row)
SLOTS = SAVES / '5C843C43F326.zip'
SLOT = ('5C843C43F326/slot-cache/v2/7753facdca52230da840564bc55548e74adf742afe205a5f4c62e67fe4abc6ad/PPSA01547/'
        'sdimg_SAVEDATASARC%s/%s/dec/SARC%s')
SLOT_DIRS = {'0002': 'bbbd74f1e2031cb30824530c64dda44e6087c83d5832233d726ca38b62832e53',
             '0001': '6248a7484db5fb82f8bc85570e28a83bab101d36c2b1da0d8226bfd9c0550d12',
             '0000': '83bc39f204979d02d0dfe4f145a79930ff4846317279cbec0cabd4d3d7811df5'}
EARLY = SAVES / 'SARC0005'                     # game-written, early story: row and hair a6beb8f3 ("Wavy Ponytail")
NOTE = ('With Hair, her barber hairstyle comes out of her inventory, as in saves where she wears hair the barber doesn’t '
        'sell. Putting her own look back returns it. Not tested on a console yet: if piercings show or the hair changes '
        'back after a save in the game, write the look again without Hair.')


def go(b, who='lucia', **c):
    return L.apply(b, {'experimental': True, who: c})


def rows(b, who='lucia'):
    _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    st = BB._state(invs, who)
    return {k: ['%08x' % r['item'] for r in BB._rows(st, sl)] for k, sl in BB.SLOT.items()}


def styles(b, who='lucia'):
    """{record: [hairstyle kits]} of the character's looks (records with a head), and the worn record's."""
    t = fl.Save(b).text(L.LOOKS)
    out = {'%08x' % s: [k for k, _ in kits if SH.is_style(int(k, 16))] for s, _, kits in L.records(t, who)}
    st = L.worn_state(t, who)
    out['worn'] = [k for k, _ in st['kits'][1] if SH.is_style(int(k, 16)) or L.ROLES.get(k) == 'hair']
    out['cache'] = [L._kitid(e) for e in st['cache'][1] if L.ROLES.get(L._kitid(e)) == 'hair']
    return out


def base():
    with zipfile.ZipFile(PS5_ZIP) as z:
        return z.read('sdimg_SAVEDATASARC0002/SARC0002')


def slot(n):
    with zipfile.ZipFile(SLOTS) as z:
        return z.read(SLOT % (n, SLOT_DIRS[n], n))


@unittest.skipUnless(PS5_ZIP.exists() and SLOTS.exists(), 'the saves are not on this machine')
class Shapes(unittest.TestCase):
    def test_the_game_takes_the_row_out_for_story_hair(self):
        """One player's slots in story order: the barber row with its own style, then Chapter 2 waves and no row, then
        a story ponytail and no row."""
        want = {'0002': (['a6beb8f3'], 'a6beb8f3'), '0001': ([], 'a187dec1'), '0000': ([], '02b84ee7')}
        for n, (row, hair) in want.items():
            b = slot(n)
            self.assertEqual(rows(b)['style'], row, n)
            self.assertEqual(set(styles(b)['3db5f65a']), {hair}, n)

    def test_the_bad_shape(self):
        """The base save of the confirmed looks (a Story hairstyles write of Chapter 2 waves) and 1.59.1's looks: a
        barber row beside hair the barber doesn't sell. The working Vicki, Sexyy Red, Valentina and Nicole saves hold
        none."""
        b = base()
        self.assertEqual(rows(b)['style'], ['1b4dbfc8'])                       # 'Long Wavy Side Part'
        self.assertEqual(set(styles(b)['3db5f65a']), {'a187dec1'})             # Chapter 2 waves
        for name in ('SARC0007', 'SARC0000 (1) (1)', 'andrea', 'SARC0000 (5)'):
            w = (SAVES / name).read_bytes()
            self.assertEqual(rows(w)['style'], [], name)
            self.assertTrue(styles(w)['worn'], name)                             # the look's hair, worn and cached
            self.assertEqual(styles(w)['worn'], styles(w)['cache'][:len(styles(w)['worn'])], name)


@unittest.skipUnless(PS5_ZIP.exists(), 'the saves are not on this machine')
class Looks(unittest.TestCase):
    LOOKS = ('andy', 'alicia', 'g_f_m_finalchapter_00', 'mandy', 'vicki', 'nicole')   # game, gen, gen with her own
    # Chapter 2 waves, confirmed (a working save with a row, one without), a community save's

    def test_hair_takes_the_row_out(self):
        b = base()
        own = L.read(b)['characters']['lucia']['own']
        self.assertEqual(own['barber']['item'], '1b4dbfc8')                    # the kept copy has Lucia's row too
        before = rows(b)
        for pid in self.LOOKS:
            p = L.PRESETS[('lucia', pid)]
            for parts in (['face', 'hair'], ['hair'], None):
                c = {'preset': pid, **({'parts': parts} if parts else {})}
                out, log = go(b, **c)
                self.assertEqual(rows(out), {**before, 'style': []}, (pid, parts))
                self.assertEqual((log[0]['styleRow'], log[0]['styleItem']), ('out', '1b4dbfc8'), (pid, parts))
                # the records, the worn record and the cache agree: the look's hairstyle, the row is gone
                hair = L.look_styles('lucia', p)
                s = styles(out)
                self.assertTrue(all(set(v) == hair for k, v in s.items() if k not in ('worn', 'cache') and v), (pid, s))
                drawn = {k for k, _ in (p.get('worn') or [])} & hair
                self.assertEqual(set(s['worn']) & hair, drawn, pid)            # her own story style: not worn, as hers
                self.assertEqual(set(s['cache']), drawn, pid)
                self.assertEqual(go(out, **c), (out, []), (pid, parts))
                # 1.60.0 (piercings): this base holds the row beside Chapter 2 waves (the bad shape), so Put back gives
                # her records back and leaves the row out (test_piercings_160 has a base whose row comes back)
                back, blog = go(out, restore=own)
                self.assertEqual(fl.Save(back).text(L.LOOKS), fl.Save(b).text(L.LOOKS), (pid, parts))
                self.assertEqual(rows(back), {**before, 'style': []}, (pid, parts))
                self.assertEqual((blog[0]['styleRow'], blog[0]['styleItem']), ('left', '1b4dbfc8'))

    def test_face_or_body_alone_leave_it(self):
        b = base()
        for pid, parts in (('andy', ['face']), ('mandy', ['face', 'body', 'outfit']), ('alicia', ['face'])):
            out, log = go(b, preset=pid, parts=parts)
            self.assertEqual(rows(out), rows(b), pid)
            self.assertNotIn('styleRow', log[0])

    def test_own_and_jason_as_before(self):
        b = base()
        out, log = go(b, preset='own')
        self.assertEqual(rows(out), rows(b))
        for pid in ('mandy', 'andy'):
            self.assertFalse(L.cuts_style('lucia', L.PRESETS[('lucia', pid)], ['face', 'body']))
        # 1.60.0 (nikolook): Niko Bellic is now the recipe confirmed on a PS5, which takes Jason's row out (until then
        # a community save's look that kept it)
        self.assertTrue(L.cuts_style('jason', L.PRESETS[('jason', 'hitman')], list(L.PARTS)))
        self.assertTrue(L.cuts_style('jason', L.PRESETS[('jason', 'cal')], ['hair']))

    def test_a_row_naming_the_looks_hair_stays(self):
        t = fl.Save(base()).text(money.SEC_INV)
        self.assertEqual(L.cut_style(t, 'lucia', {'1b4dbfc8'}), (t, None, 'same'))

    def test_without_a_row_nothing_more(self):
        """A save with no row (the synthetic one) is written as before: the four confirmed looks' hash pins
        (test_jasonlook_159) hold."""
        b = CL.save()
        out, log = go(b, preset='andy')
        self.assertNotIn('styleRow', log[0])
        self.assertNotIn('barber', L.read(b)['characters']['lucia']['own'] or {})


@unittest.skipUnless(PS5_ZIP.exists() and EARLY.exists(), 'the saves are not on this machine')
class StoryStyles(unittest.TestCase):
    def test_barber_story_style(self):
        with zipfile.ZipFile(PS5_ZIP) as z:
            b = z.read('sdimg_SAVEDATASARC0014/SARC0014')                     # row and hair 1b4dbfc8
        self.assertEqual(rows(b)['style'], ['1b4dbfc8'])
        out, log = BB.apply(b, {'lucia': {'style': 'a187dec1'}})
        self.assertEqual(rows(out), {**rows(b), 'style': []})
        self.assertEqual(set(styles(out)['3db5f65a']), {'a187dec1'})
        self.assertEqual((log[0]['styleRow'], log[0]['styleItem']), ('out', '1b4dbfc8'))
        self.assertEqual(BB.apply(out, {'lucia': {'style': 'a187dec1'}}), (out, []))
        # a barber style puts a row in again, as buying one does
        out2, _ = BB.apply(out, {'lucia': {'style': 'eac54d48'}})
        self.assertEqual(rows(out2)['style'], ['eac54d48'])
        # a barber style over its own row: nothing to take out
        self.assertEqual(BB.apply(b, {'lucia': {'style': '1b4dbfc8'}}), (b, []))

    def test_story_hairstyles(self):
        b = EARLY.read_bytes()
        self.assertEqual(rows(b)['style'], ['a6beb8f3'])                       # the ponytail she went back to
        edit = {'lucia': {'style': 'a187dec1', 'colour': 'story'}}
        out, log = SH.apply(b, edit)
        self.assertEqual(rows(out), {**rows(b), 'style': []})
        self.assertEqual(set(styles(out)['3db5f65a']), {'a187dec1'})
        self.assertEqual((log[0]['styleRow'], log[0]['styleItem']), ('out', 'a6beb8f3'))
        self.assertEqual(SH.apply(out, edit), (out, []))
        s0, s1 = fl.Save(b), fl.Save(out)
        keep = {s0.index(L.LOOKS), s0.index(money.SEC_INV)}
        self.assertTrue(all(x == y for i, (x, y) in enumerate(zip(s0.secs, s1.secs)) if i not in keep))

    def test_an_older_write_is_repaired_by_the_same_pick(self):
        """The base save already wears Chapter 2 waves beside its row: the same pick takes the row out alone."""
        b = base()
        out, log = SH.apply(b, {'lucia': {'style': 'a187dec1'}})
        self.assertEqual(fl.Save(out).text(L.LOOKS), fl.Save(b).text(L.LOOKS))
        self.assertEqual(rows(out)['style'], [])
        self.assertEqual(log[0]['styleRow'], 'out')


class Page(unittest.TestCase):
    def test_note_under_the_parts(self):
        self.assertIn("const CL_HAIR_NOTE = '%s';" % NOTE, APP)
        self.assertIn("who === 'lucia' && parts.includes('hair')", APP)
        self.assertIn("const barber = clRowOk(v.restore.barber) ? {barber: v.restore.barber} : {};", APP)

    def test_translated(self):
        split = re.compile(r'(?<=[.!?…:])\s+(?=[A-Z0-9"“\'‘$(¡¿])')
        texts = [NOTE, 'Gives Lucia a hairstyle from the story, which the barber doesn’t sell. It is swapped in each of '
                       'her looks in this save, and her barber hairstyle comes out of her inventory, as the game does '
                       'when the story gives her one. Her saved outfits stay as they are.',
                 'A story style for Lucia also takes her barber hairstyle out of her inventory, as the game does when '
                 'the story gives her one. Pick a barber style here or at a salon to get one back.']
        for t in texts[1:]:
            self.assertIn(t, APP)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for t in texts:
                for s in split.split(t):
                    self.assertTrue(d.get(s), (code, s))
                    self.assertNotIn(chr(0x2014), d[s])


if __name__ == '__main__':
    unittest.main()
