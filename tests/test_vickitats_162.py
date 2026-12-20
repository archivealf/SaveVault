"""Vicki look tattoos (1.63.0, vickitats-162; Discord dari.anis and others, GitHub #400/#424).

Players reported the Vicki look loaded with no tattoos and only a mark on Lucia's right hand. This pins what the look
writes:
  * Vicki's own tattoo kit 4ddc4266 (role 'tattoo') is written in her body group;
  * her own make-up decals 9349b1d7/56c8472f and Mandy's make-up decals bdee046e/a28df068 (MAKEUP_DECALS) are in her
    face group; the hand mark players see is the Mandy pair, already surfaced in the Tattoos list by #424 and removed
    by the own look;
  * Lucia's own tattoos and decals stay (KEEP_ROLES), but since 1.63.0 (vicki1to1) the Vicki look alone no longer
    keeps her upper-body skin c4a50ff5 (DROP_OWN_KEEP): the full-body Vicki save (SARC0007) holds none, so Vicki's own
    skin and its upper-body tattoos carry instead of Lucia's hiding them (666_mastema);
  * the other four confirmed/community looks built on the Mandy save are unchanged (they still keep c4a50ff5).
The look's row (LOOK_NOTES) now says all of this. Game-render confirmation on a console is still advisable. On
test_charlooks_157's small synthetic save (nothing here comes from a real save)."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import charlooksdata as C
import test_charlooks_157 as CL

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
MAKEUP = ['a28df068', 'bdee046e']                 # Mandy's make-up decals (sorted), the "hand tattoo"
VICKI_OWN_DECALS = ['56c8472f', '9349b1d7']       # Vicki's own make-up decals (kept, wanted)
VICKI_TATTOO = '4ddc4266'                          # Vicki's one transferable own tattoo
UPPER_BODY_SKIN = 'c4a50ff5'                        # Lucia's own upper-body skin, kept (KEEP_KITS)

# The exact tattoo-role and decal-role kits each Lucia look built on the Mandy save writes (face + body). Pinned so a
# future change to any confirmed/community look's tattoo or decal layer is caught.
EXPECT = {
    'mandy':     ([], MAKEUP),
    'tal_sr':    ([], MAKEUP),
    'valentina': (['3c8fc909'], MAKEUP),
    'vicki':     ([VICKI_TATTOO], sorted(MAKEUP + VICKI_OWN_DECALS)),
    'nicole':    (['3c8fc909'], MAKEUP),
}


def role(k):
    return L.ROLES.get(k) or C.OWN['lucia'].get(k) or '?'


class Written(unittest.TestCase):
    def test_tattoo_and_decal_layer_of_every_look(self):
        """Each look's written tattoo-role and decal-role kits (face + body) match the pinned set, unchanged."""
        for pid, (tats, decs) in EXPECT.items():
            p = L.PRESETS[('lucia', pid)]
            kits = [k for k, _ in p['face']] + [k for k, _ in p['body']]
            self.assertEqual(sorted(k for k in kits if role(k) == 'tattoo'), sorted(tats), pid)
            self.assertEqual(sorted(k for k in kits if role(k) == 'decal'), sorted(decs), pid)

    def test_vicki_writes_her_tattoo_and_decals(self):
        """Applying Vicki puts her tattoo and all four decals in Lucia's look records; the Tattoos list surfaces the
        tattoo and the two Mandy decals (not Vicki's own two, which are wanted make-up)."""
        out, log = CL.go(CL.save(), 'lucia', preset='vicki', parts=['face', 'hair', 'body'])
        written = {k for k, _ in CL.kits(out, 'lucia', CL.LOOK)}
        self.assertIn(VICKI_TATTOO, written)
        self.assertTrue(set(MAKEUP + VICKI_OWN_DECALS) <= written)
        tat = L.read(out, lazy=True)['characters']['lucia']['lookTattoos']
        # 1.63.0 (vickidecal, GitHub #400/#424): Mandy's base body decal d7ecebfc is surfaced too
        self.assertEqual(sorted(tat), sorted([VICKI_TATTOO] + MAKEUP + ['d7ecebfc']))
        self.assertFalse(set(VICKI_OWN_DECALS) & set(tat))      # Vicki's own make-up is not offered for removal

    def test_vicki_tattoo_is_not_in_the_worn_record(self):
        """Vicki's tattoo lives in the look records and the cache (it renders from the body layer), not the worn/outfit
        record. This matches the proven full-body Vicki save and is pinned so a 'put it in the worn record' change is a
        deliberate decision, not an accident."""
        out, _ = CL.go(CL.save(), 'lucia', preset='vicki', parts=['face', 'hair', 'body'])
        worn = {k for k, _ in CL.kits(out, 'lucia', L.WORN)}
        self.assertNotIn(VICKI_TATTOO, worn)

    def test_lucia_own_tattoos_and_decals_kept_but_upper_skin_dropped(self):
        """A confirmed look keeps Lucia's own tattoos and decals (KEEP_ROLES); the Vicki look alone no longer keeps her
        upper-body skin (1.63.0 vicki1to1, DROP_OWN_KEEP c4a50ff5) so Vicki's own skin and its tattoos carry. Every
        other look still keeps c4a50ff5 (KEEP_KITS)."""
        p = L.PRESETS[('lucia', 'vicki')]
        own_tat = next(k for k, r in C.OWN['lucia'].items() if r == 'tattoo')
        own_dec = next(k for k, r in C.OWN['lucia'].items() if r == 'decal')
        self.assertIsNone(L.look_group('lucia', own_tat, p))
        self.assertIsNone(L.look_group('lucia', own_dec, p))
        self.assertEqual(L.look_group('lucia', UPPER_BODY_SKIN, p), 'body')   # dropped for Vicki, not kept as her own
        self.assertIn(UPPER_BODY_SKIN, L.KEEP_KITS)                           # still a keep kit for every other look
        self.assertEqual(L.DROP_OWN_KEEP[('lucia', 'vicki')], frozenset({UPPER_BODY_SKIN}))
        # Vicki's own kits still go in
        self.assertEqual(L.look_group('lucia', VICKI_TATTOO, p), 'body')
        for k in MAKEUP + VICKI_OWN_DECALS:
            self.assertEqual(L.look_group('lucia', k, p), 'face', k)


class Note(unittest.TestCase):
    def test_note_covers_the_skin_hair_and_removal(self):
        d = L.LOOK_NOTES[('lucia', 'vicki')]
        note = d['note']
        self.assertEqual(d['tattoos'], frozenset())             # Vicki's own decals are not offered for removal
        for s in ('Vicki', 'own skin', 'carry over', 'own look back', 'magenta',
                  'black', 'not tested'):                        # 1.64.0: her own two-tone, no Light Blonde / Barber
            self.assertIn(s, note, s)
        self.assertNotIn('Light Blonde', note)
        self.assertNotIn(chr(0x2014), note)
        self.assertNotIn(chr(0x2013), note)
        e = next(p for p in L.read(CL.save())['presets']['lucia'] if p['id'] == 'vicki')
        self.assertEqual(e['lookNote'], note)
        self.assertTrue(e['confirmed'])

    def test_i18n_all_languages(self):
        note = L.LOOK_NOTES[('lucia', 'vicki')]['note']
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            v = d.get(note)
            self.assertTrue(v, code)
            self.assertNotIn(chr(0x2014), v, code)
            self.assertNotIn(chr(0x2013), v, code)
            for name in ('Vicki', 'dari.anis'):              # stable across languages (Lucia is declined in some)
                self.assertIn(name, v, (code, name))


if __name__ == '__main__':
    unittest.main()
