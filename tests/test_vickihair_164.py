"""Vicki's hair is her own MAGENTA/BLACK two-tone, not Light Blonde (1.64.0, vickihair-164; Discord thread
1581871338828603516, dari.anis on a PS5, with screenshots).

dari's breakthrough, verbatim: "VICKIS HAIR IS WHATS FUCKING HER UP ... its either black hair and tats OR sunburnt and
blonde hair - you have to make the magenta and black the main hair for vicki and not the blonde." When Vicki's hair is
her real magenta + black two-tone, her tattoos render and she looks correct; when the look brings Mandy's Light Blonde
through, she comes out sunburnt + blonde with no tattoos.

Root cause from the bytes: the bun 49ac91c5's render-cache entry holds a TWO-tone palette (two colour layers
0x44e21c90 + 0x612d31ea and a $0x12f85293 palette) - her magenta-over-black hair. The confirmed, genuinely game-drawn
Vicki save SARC0007 holds that entry at tint 0, where the two-tone draws. 1.62.0 (vickihair-162) wrote it at tint 255 on
the theory that 0 was a fixed black; dari's console showed that override replaces the two-tone with the external Light
Blonde colour kit 18661102 held in her look records. So 1.64.0 empties charlooks.HAIR_TINT: the bun is written with its
own tint 0 again, byte-identical to SARC0007 (a pure correction back to the confirmed save). 18661102 stays in the look
records exactly as SARC0007 holds it, but it has NO render-cache entry, so it is never the drawn colour; the lever was
the tint, not the kit list.

This pins the reverted behaviour so a future edit cannot re-introduce the blonde override:
  * HAIR_TINT is empty and tinted() is a no-op; the look's bun entry is byte-identical to the confirmed save's, tint 0;
  * the bun carries the two colour layers that make the magenta/black two-tone, and a non-empty palette;
  * a fresh apply writes the bun at tint 0 (byte-equal to SARC0007 when it is on the machine), keeps 18661102 in the
    records but writes NO render-cache entry for it (so it is never the drawn colour), keeps Vicki's tattoo/skin kits,
    and drops Lucia's own upper-body skin;
  * byte-reversible: taking the look off removes the bun entry; a second apply is a byte no-op.

The data-only class needs no save; the apply class is guarded/read-only on the game-written saves, like
tests/test_vickifix_164.py and tests/test_lookredraw_163.py, and skips otherwise."""
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import charlooksworn as CW
import featurelib as fl
import player as P

DEV = pathlib.Path('/home/helm/projects/gta-6-save/saves')
SARC0007 = DEV / 'SARC0007'                                   # confirmed, genuinely game-drawn Vicki (now == 'vicki')
OWN = [DEV / n for n in ('SARC0000', 'SARC0001', 'SARC0005', 'SARC0009')]   # clean game-written own saves
BUN, LIGHT_BLONDE, HAIRCOLOUR = '49ac91c5', '18661102', '103632d5'
TINTS = re.compile(rb'"\$0xc4d75d79":(\d+),"\$0xf4fb3dec":(\d+),"\$0xab5d2a85":(\d+),')


def tints(e):
    return tuple(int(x) for x in TINTS.search(bytes(e)).groups())


def go(b, parts=('face', 'hair', 'body')):
    return L.apply(b, {'experimental': True, 'lucia': {'preset': 'vicki', 'parts': list(parts)}})


def entries(b, who='lucia'):
    """{kit: raw entry bytes} of the character's render cache."""
    st = L.worn_state(fl.Save(b).text(P.LOOKS), who)
    return {L._kitid(e): bytes(e) for e in st['cache'][1]} if st['cache'] else {}


def rec_kits(b, who='lucia'):
    u = set()
    for _s, _sp, kl in L.records(fl.Save(b).text(L.LOOKS), who):
        if kl:
            u |= {k for k, _ in kl}
    return u


class HairData(unittest.TestCase):
    """No save needed: the reverted write is grounded in the confirmed look's own bytes."""

    def test_hair_tint_is_empty_and_tinted_is_a_noop(self):
        self.assertEqual(L.HAIR_TINT, frozenset())
        raw = CW.LOOKS['vicki']['cache'][BUN].encode()
        self.assertEqual(L.tinted(BUN, raw), raw)

    def test_look_writes_the_confirmed_bun_at_tint0(self):
        e, raw = L.CW_CACHE[BUN], CW.LOOKS['vicki']['cache'][BUN].encode()
        self.assertEqual(e, raw)                               # byte-identical to the confirmed save's bun
        self.assertEqual(tints(e), (0, 0, 0))
        self.assertEqual(L.ALL_CACHE[BUN], e)

    def test_bun_is_the_magenta_black_two_tone(self):
        d = json.loads(L.CW_CACHE[BUN])
        layers = d['$0xebacf18c']
        self.assertEqual(len(layers), 2)                                       # two colour layers = the two-tone
        self.assertEqual({l['$0x3eaddcd7']['$data'] for l in layers}, {'0x44e21c90', '0x612d31ea'})
        self.assertTrue(d['$0x12f85293'])                                      # a non-empty palette ($0x12f85293)

    def test_light_blonde_is_not_a_drawn_cache_entry(self):
        """The Light Blonde colour kit has no built render-cache entry, so it is never the drawn colour."""
        self.assertNotIn(LIGHT_BLONDE, L.CW_CACHE)
        self.assertNotIn(LIGHT_BLONDE, {k for d in CW.LOOKS.values() for k in d['cache']})


@unittest.skipUnless(SARC0007.exists(), 'confirmed game-drawn Vicki save not on this machine')
class HairApply(unittest.TestCase):
    def _own_saves(self):
        return [p for p in OWN if p.exists()
                and L.read(p.read_bytes())['characters']['lucia'].get('now') == 'own']

    def test_confirmed_save_bun_is_tint0(self):
        self.assertEqual(tints(entries(SARC0007.read_bytes())[BUN]), (0, 0, 0))

    def test_fresh_apply_writes_magenta_black_not_blonde(self):
        bun7 = entries(SARC0007.read_bytes())[BUN]
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            ce, rk = entries(fresh), rec_kits(fresh)
            self.assertEqual(tints(ce[BUN]), (0, 0, 0), (p.name, 'bun written at its own tint 0 (magenta/black)'))
            self.assertEqual(ce[BUN], bun7, (p.name, 'bun byte-identical to the confirmed SARC0007 bun'))
            self.assertIn(LIGHT_BLONDE, rk, (p.name, 'Light Blonde kit stays in the records, as SARC0007 holds it'))
            self.assertNotIn(LIGHT_BLONDE, ce, (p.name, 'Light Blonde has no cache entry, so it is never drawn'))
            for k in ('4ddc4266', '0e906361'):                 # Vicki's tattoo kit and her own skin (baked tattoos)
                self.assertIn(k, rk, (p.name, k, 'Vicki tattoo/skin kit must stay'))
            self.assertNotIn('c4a50ff5', rk, (p.name, "Lucia's own upper-body skin must be dropped for Vicki"))

    def test_byte_reversible_and_reapply_noop(self):
        own = self._own_saves()
        if not own:
            self.skipTest('no clean own save')
        for p in own:
            fresh, _ = go(p.read_bytes())
            self.assertIn(BUN, entries(fresh), p.name)
            off, _ = L.apply(fresh, {'experimental': True, 'lucia': {'preset': 'own', 'parts': ['face', 'hair', 'body']}})
            self.assertNotIn(BUN, entries(off), (p.name, 'taking the look off removes the bun entry'))
            again, log = go(fresh)
            self.assertEqual(again, fresh, (p.name, 'a second apply is a byte-exact no-op'))
            self.assertEqual(log, [], p.name)


if __name__ == '__main__':
    unittest.main()
