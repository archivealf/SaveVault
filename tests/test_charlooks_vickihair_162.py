"""Vicki's hair (1.62.0 vickihair-162, then REVERTED in 1.64.0 vickihair-164; Discord thread 1581871338828603516,
dari.anis and "a lot of us").

1.62.0 read "her hair just stays black" as a fixed tint 0 on the bun 49ac91c5's render-cache entry and wrote 255 there
so the look's Light Blonde colour kit would show (charlooks.HAIR_TINT). 1.64.0: dari on a PS5, with screenshots, showed
that direction was WRONG. The bun's own entry holds a TWO-tone palette (two colour layers 0x44e21c90 + 0x612d31ea, a
$0x12f85293 palette): Vicki's real magenta-over-black hair. At its confirmed-save tint 0 (the exact bytes SARC0007
holds - verified from the save) that two-tone draws and her tattoos render; writing 255 made the game override it with
the external Light Blonde 18661102, so she came out sunburnt and blonde with no tattoos. So HAIR_TINT is now EMPTY and
the bun is written with its own tint 0 again, byte-identical to SARC0007 (a pure correction back to the confirmed save).
18661102 stays in the look records as the save holds it, but it has NO render-cache entry, so it is never the drawn
colour. The Barber no longer tints the bun (its two-tone draws on its own). The look's row says so (LOOK_NOTES).
Every other hair of a working look save still carries 255 (Mandy's 4f8b73eb, Valentina's 999e33c4, Sexyy Red's
ac692b37); only Vicki's bun is tint 0, as its own two-tone needs.
Synthetic saves (test_charlooks_157, test_mandysave_157) and, where it is on this machine, the working Vicki save."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import barber as B
import charlooks as L
import charlooksworn as CW
import featurelib as fl
import test_charlooks_157 as TC

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
VICKI_SAVE = '/home/helm/projects/gta-6-save/saves/Vicky full body'      # the working full-body Vicki save
BUN, LIGHT_BLONDE = '49ac91c5', '18661102'
COLOUR = 'afa8b4c2'                                       # Lucia's barber 'Intense Dark Brown'
TINTS = re.compile(rb'"\$0xc4d75d79":(\d+),"\$0xf4fb3dec":(\d+),"\$0xab5d2a85":(\d+),')


def entries(b, who='lucia'):
    """{kit: raw entry bytes} of the character's render cache."""
    st = L.worn_state(fl.Save(b).text(L.LOOKS), who)
    return {L._kitid(e): e for e in st['cache'][1]} if st['cache'] else {}


def tints(e):
    return tuple(int(x) for x in TINTS.search(e).groups())


_BUN0 = CW.LOOKS['vicki']['cache'][BUN].encode()                          # the confirmed save's bun (tint 0, two-tone)
_BUN255 = _BUN0.replace(b'"$0xc4d75d79":0,"$0xf4fb3dec":0,"$0xab5d2a85":0,',
                        b'"$0xc4d75d79":255,"$0xf4fb3dec":255,"$0xab5d2a85":255,')


def wrote_255(b):
    """A save as 1.62.0 to 1.63.x wrote the Vicki look: the bun's entry forced to tint 255 (the reverted-away bug that
    made the game override her magenta/black two-tone with the external Light Blonde)."""
    s = fl.Save(b)
    t = s.text(L.LOOKS)
    assert t.count(_BUN0) == 1
    s.set_text(L.LOOKS, t.replace(_BUN0, _BUN255))
    return s.build()


class Tints(unittest.TestCase):
    def test_working_saves_hair_tints(self):
        """The working saves' own entries: Vicki's bun alone has the fixed tint 0; Mandy's, Valentina's and Sexyy Red's
        hair 255."""
        for pid, d in CW.LOOKS.items():
            for k, e in d['cache'].items():
                if L.ROLES.get(k) == 'hair':
                    self.assertEqual(tints(e.encode()), (0, 0, 0) if k == BUN else (255, 255, 255), (pid, k))

    def test_bun_written_at_confirmed_tint0(self):
        """1.64.0: the entry the Vicki look writes is the working save's bun byte for byte, tint 0 and all. Its two
        colour layers are the magenta-over-black two-tone, and HAIR_TINT/tinted() no longer touch it."""
        e, raw = L.CW_CACHE[BUN], CW.LOOKS['vicki']['cache'][BUN].encode()
        self.assertEqual(e, raw)                               # byte-identical to the confirmed save's bun (tint 0)
        self.assertEqual(tints(e), (0, 0, 0))
        self.assertEqual(L.HAIR_TINT, frozenset())
        self.assertEqual(L.tinted(BUN, raw), raw)              # tinted() is a no-op
        self.assertEqual(L.ALL_CACHE[BUN], e)
        self.assertEqual(json.loads(e)['$0xa41d353b'], 0)
        layers = json.loads(e)['$0xebacf18c']                  # two colour layers = the two-tone
        self.assertEqual({l['$0x3eaddcd7']['$data'] for l in layers}, {'0x44e21c90', '0x612d31ea'})
        for k, v in L.CW_CACHE.items():                        # every entry: the working saves' own bytes, untouched
            self.assertEqual(v, next(d['cache'][k] for d in CW.LOOKS.values() if k in d['cache']).encode(), k)

    def test_vicki_write(self):
        """The Vicki look's write: the bun worn, its entry at tint 0 (the magenta/black two-tone); Light Blonde stays
        in the look records (as SARC0007 holds it) but has no render-cache entry, so it is never the drawn colour."""
        out, log = TC.go(TC.save(), preset='vicki')
        self.assertTrue(log[0]['cache'])
        self.assertEqual(tints(entries(out)[BUN]), (0, 0, 0))
        self.assertIn(LIGHT_BLONDE, [k for k, _ in TC.kits(out, 'lucia', TC.LOOK)])
        self.assertNotIn(LIGHT_BLONDE, entries(out))           # Light Blonde is not a render-cache entry

    def test_corrects_an_old_255_write(self):
        """A save written the 1.62-1.63 way (bun tint 255): writing Vicki again brings the bun back to tint 0 (the one
        entry changes), matching a fresh write; Lucia's own look back takes the entry out; a second write is a no-op."""
        b, _ = TC.go(TC.save(), preset='vicki')
        old = wrote_255(b)
        self.assertEqual(tints(entries(old)[BUN]), (255, 255, 255))
        out, log = TC.go(old, preset='vicki')
        self.assertEqual(tints(entries(out)[BUN]), (0, 0, 0))
        self.assertEqual(out, b)                               # corrected back to the confirmed (fresh) write
        self.assertTrue(log[0]['cache'])
        own, _ = TC.go(old, preset='own')
        self.assertNotIn(BUN, entries(own))
        self.assertEqual(TC.go(out, preset='vicki'), (out, []))

    def test_barber_leaves_the_two_tone_alone(self):
        """1.64.0: the Barber no longer tints the bun. A Barber colour over the Vicki look sets Lucia's colour kit but
        leaves the bun's two-tone entry untouched (no 'hairTint' in the log), and the rest of the cache is unchanged."""
        b, _ = TC.go(TC.save(), preset='vicki')
        out, log = B.apply(b, {'lucia': {'colour': COLOUR}})
        self.assertEqual(B.read(out)['characters'][0]['current']['colour']['id'], COLOUR)
        self.assertNotIn('hairTint', log[0])
        self.assertEqual(entries(out), entries(b))             # the bun's two-tone (and every entry) is left as it is
        self.assertEqual(tints(entries(out)[BUN]), (0, 0, 0))
        self.assertEqual(B.apply(out, {'lucia': {'colour': COLOUR}}), (out, []))

    def test_other_looks_unchanged(self):
        """Mandy's write: no entry changed (her hair is 255 in her working save already)."""
        out, _ = TC.go(TC.save(), preset='mandy')
        for k, e in entries(out).items():
            if k in CW.LOOKS['mandy']['cache']:
                self.assertEqual(e, CW.LOOKS['mandy']['cache'][k].encode(), k)

    @unittest.skipUnless(os.path.exists(VICKI_SAVE), 'the working Vicki save is not on this machine')
    def test_working_vicki_save(self):
        """1.64.0: the working Vicki save holds the bun's entry at tint 0 (its own two-tone), and the look now writes
        exactly that - byte for byte. The Barber no longer touches it, and writing the look again changes no entry."""
        b = pathlib.Path(VICKI_SAVE).read_bytes()
        e0 = entries(b)
        self.assertEqual(tints(e0[BUN]), (0, 0, 0))
        self.assertEqual(e0[BUN], L.CW_CACHE[BUN])             # the save's bun == what the look writes
        out, log = B.apply(b, {'lucia': {'colour': COLOUR}})
        e1 = entries(out)
        self.assertNotIn('hairTint', log[0])
        self.assertEqual([k for k in e0 if e0[k] != e1.get(k)], [])   # the Barber changes no cache entry
        out2, log2 = TC.go(b, preset='vicki')
        e2 = entries(out2)
        self.assertEqual(e2[BUN], L.CW_CACHE[BUN])
        self.assertEqual([k for k in e0 if e0[k] != e2.get(k)], [])   # writing the look again changes no entry


class Note(unittest.TestCase):
    def test_note(self):
        """1.64.0: the Vicki look's row says her hair is her own magenta/black two-tone (not the blonde), and that the
        two-tone is not console-tested yet; no Barber line, no dash."""
        note = L.LOOK_NOTES[('lucia', 'vicki')]['note']
        e = next(p for p in L.read(TC.save())['presets']['lucia'] if p['id'] == 'vicki')
        self.assertEqual(e['lookNote'], note)
        self.assertTrue(e['confirmed'])
        for s in ('Vicki', 'magenta', 'black', 'not tested', 'dari.anis'):
            self.assertIn(s, note)
        self.assertNotIn('Light Blonde', note)                 # the blonde direction is gone
        self.assertNotIn('Barber', note)                       # the bun draws its own two-tone
        self.assertNotIn(chr(0x2014), note)
        self.assertNotIn(chr(0x2013), note)
        self.assertEqual(L.LOOK_NOTES[('lucia', 'vicki')]['tattoos'], frozenset())

    def test_i18n(self):
        note = L.LOOK_NOTES[('lucia', 'vicki')]['note']
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            v = d.get(note)
            self.assertTrue(v, code)
            self.assertNotIn(chr(0x2014), v, code)
            self.assertNotIn(chr(0x2013), v, code)
            self.assertIn('Vicki', v, code)


class Skin(unittest.TestCase):
    """1.63.0 (vicki1to1; dari.anis): the full-body Vicki save (SARC0007) writes Vicki's own upper-body skin 0e906361
    and holds NO c4a50ff5 (Lucia's own upper-body skin, a KEEP_KIT); her upper-body tattoos are drawn on that skin. The
    Vicki look now matches the save: it drops the c4a50ff5 keep so Vicki's skin and its tattoos carry. The Mandy save
    keeps c4a50ff5, so Mandy and every other look are unchanged."""
    def test_dropped_keep_is_vicki_only(self):
        self.assertEqual(L.dropped_keep('lucia', {'id': 'vicki'}), frozenset({'c4a50ff5'}))
        self.assertEqual(L.dropped_keep('lucia', {'id': 'mandy'}), frozenset())
        self.assertEqual(L.dropped_keep('lucia', {'id': 'andrea'}), frozenset())
        self.assertIn('c4a50ff5', L.KEEP_KITS)                       # Lucia's own upper-body skin, kept by other looks

    def test_look_group_moves_c4a50ff5_for_vicki_only(self):
        pv, pm = L.PRESETS[('lucia', 'vicki')], L.PRESETS[('lucia', 'mandy')]
        self.assertTrue(pv['confirmed'] and pm['confirmed'])
        self.assertEqual(L.look_group('lucia', 'c4a50ff5', pv), 'body')   # Vicki: written over by her own 0e906361
        self.assertIsNone(L.look_group('lucia', 'c4a50ff5', pm))          # Mandy: kept, as its working save keeps it
        for p in (pv, pm):                                                # the two strand colours stay for both
            self.assertIsNone(L.look_group('lucia', '776b20b8', p))
            self.assertIsNone(L.look_group('lucia', '72c83830', p))

    def test_vicki_write_carries_her_skin_and_tattoo(self):
        """On a synthetic Lucia with her own skin: picking Vicki drops c4a50ff5 and brings Vicki's own upper and lower
        body skin, her tattoo and her skin overlays. Mandy keeps Lucia's upper-body skin."""
        b = TC.save()
        self.assertIn('c4a50ff5', [k for k, _ in TC.kits(b, 'lucia', TC.LOOK)])     # the base has Lucia's own
        out, _ = TC.go(b, preset='vicki')
        new = [k for k, _ in TC.kits(out, 'lucia', TC.LOOK)]
        self.assertNotIn('c4a50ff5', new)                                           # Lucia's upper-body skin gone
        for k in ('0e906361', '322b75c7', '4ddc4266', 'c05b9e31', '85de0416'):      # Vicki's skin, feet, tattoo, overlays
            self.assertIn(k, new, k)
        m, _ = TC.go(b, preset='mandy')
        self.assertIn('c4a50ff5', [k for k, _ in TC.kits(m, 'lucia', TC.LOOK)])     # Mandy keeps it

    @unittest.skipUnless(os.path.exists(VICKI_SAVE), 'the working Vicki save is not on this machine')
    def test_working_vicki_save_has_no_c4a50ff5(self):
        """The ground truth: the full-body Vicki save holds Vicki's own 0e906361 and no c4a50ff5 anywhere."""
        t = fl.Save(pathlib.Path(VICKI_SAVE).read_bytes()).text(L.LOOKS)
        s = bytes(t).decode('latin1')
        self.assertEqual(s.count('c4a50ff5'), 0)
        self.assertGreater(s.count('0e906361'), 0)


if __name__ == '__main__':
    unittest.main()
