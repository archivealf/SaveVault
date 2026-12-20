"""Cache-coverage preview for Character looks / NPC swap (engine/charlooks.py cache_coverage, 1.65.0, cachecover-165):
a read-only report, before any transfer, of which parts of a look will render on a spawned ped and which load the
game's default. A spawned ped draws each part from the render cache: a drawn kit (a zone drawable of the other
character, plus its hair colour) renders only when it has a built render-cache entry (ALL_CACHE); one without falls
back to the character's default (wrong hair colour, Lucia's or Jason's own body). This pins that the proven community
looks (Mandy, Vicki, ...) read as fully covered the way a console shows them, that a look with uncached kits names the
uncached parts and the missing kits, and that the hand-made experimental redneck17b look reports its uncached hair
colour honestly. On test_charlooks' small synthetic save (nothing here is a real save). Modelled on
test_redneck17_164 and test_charlooks_157."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import test_charlooks_157 as TC

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')
# the new strings the card shows (ui/app.js CL_COV_FULL and CL_COV_MISS)
EN = [
    'The whole look will show in the game.',
    'The face loads the game’s default.',
    'Part of the face loads the game’s default.',
    'The hair loads the game’s default.',
    'The hair colour may load the game’s default.',
    'The body loads the game’s default.',
    'Part of the body loads the game’s default.',
]

REDNECK = 'redneck17b'
REDNECK_HAIR_MISSING = ['2610cc2d', 'b729b424']   # her two hair-colour kits, neither in ALL_CACHE


def coverage_of(who, pid):
    return L.cache_coverage(L.PRESETS[(who, pid)])


class Shape(unittest.TestCase):
    def test_every_preset_has_a_well_formed_coverage(self):
        """Each bucket's cached/total/missing agree, and 'full' and 'parts' follow face/hair/body only."""
        for (who, pid), p in L.PRESETS.items():
            c = L.cache_coverage(p)
            self.assertEqual(set(c), {'full', 'parts', 'face', 'hair', 'body', 'skin'}, (who, pid))
            self.assertEqual(set(c['parts']), set(L.GROUPS), (who, pid))
            for g in ('face', 'hair', 'body', 'skin'):
                b = c[g]
                self.assertEqual(set(b), {'cached', 'total', 'missing'}, (who, pid, g))
                self.assertEqual(b['cached'] + len(b['missing']), b['total'], (who, pid, g))
                self.assertTrue(all(k not in L.ALL_CACHE for k in b['missing']), (who, pid, g))
            for g in L.GROUPS:
                b = c[g]
                self.assertEqual(c['parts'][g],
                                 'full' if not b['total'] or not b['missing'] else
                                 'none' if not b['cached'] else 'partial', (who, pid, g))
            self.assertEqual(c['full'], all(not c[g]['missing'] for g in L.GROUPS), (who, pid))

    def test_pure_and_read_only(self):
        """It needs no save and returns the same for the same look (no mutation)."""
        p = L.PRESETS[('lucia', REDNECK)]
        before = json.dumps(p, sort_keys=True)
        a, b = L.cache_coverage(p), L.cache_coverage(p)
        self.assertEqual(a, b)
        self.assertEqual(json.dumps(p, sort_keys=True), before)

    def test_distinguishes_full_partial_none(self):
        """The whole set reports all three outcomes, so the preview is not a single blanket verdict."""
        seen = {c['parts'][g] for p in L.PRESETS.values() for g in L.GROUPS
                for c in (L.cache_coverage(p),)}
        self.assertEqual(seen, {'full', 'partial', 'none'})


class ProvenLooksAreFull(unittest.TestCase):
    def test_every_proven_look_reads_face_hair_body_full(self):
        """A look proven on a console (charlooks.PROVEN: Vicki, Mandy, ...) renders whole, so every part is 'full'."""
        self.assertTrue(L.PROVEN)
        for who, pid in L.PROVEN:
            c = coverage_of(who, pid)
            self.assertTrue(c['full'], (who, pid, c))
            self.assertEqual(c['parts'], {'face': 'full', 'hair': 'full', 'body': 'full'}, (who, pid))
            for g in L.GROUPS:
                self.assertEqual(c[g]['missing'], [], (who, pid, g))


class UncachedPartsNamed(unittest.TestCase):
    def test_redneck17b_reports_its_uncached_hair_colour_honestly(self):
        """The hand-made experimental look (model 0x5d4c75e3a4f64366): its face renders and the player keeps their own
        body, but its hair colour kits have no render-cache entry, so the hair reads 'partial' and names them."""
        p = L.PRESETS[('lucia', REDNECK)]
        self.assertEqual(p['model'], '0x5d4c75e3a4f64366')
        c = L.cache_coverage(p)
        self.assertFalse(c['full'])
        self.assertEqual(c['parts']['face'], 'full')
        self.assertEqual(c['parts']['hair'], 'partial')       # the hair shape is cached, its colour is not
        self.assertEqual(c['parts']['body'], 'full')          # a people look: body is the player's own, nothing to draw
        self.assertEqual(sorted(c['hair']['missing']), sorted(REDNECK_HAIR_MISSING))
        self.assertTrue(all(k not in L.ALL_CACHE for k in c['hair']['missing']))
        self.assertGreaterEqual(c['hair']['cached'], 1)       # her hair shape kit is cached

    def test_a_look_with_an_uncached_part_lists_the_missing_kits(self):
        """Somewhere a part is 'none' (every drawn kit of it is uncached): it names the kits and none is in ALL_CACHE."""
        none_part = None
        for (who, pid), p in L.PRESETS.items():
            c = L.cache_coverage(p)
            for g in L.GROUPS:
                if c['parts'][g] == 'none':
                    none_part = (who, pid, g, c[g])
                    break
            if none_part:
                break
        self.assertIsNotNone(none_part)
        who, pid, g, b = none_part
        self.assertEqual(b['cached'], 0, (who, pid, g))
        self.assertTrue(b['missing'], (who, pid, g))
        self.assertTrue(all(k not in L.ALL_CACHE for k in b['missing']), (who, pid, g))

    def test_own_kits_do_not_count(self):
        """The player's own kits are the default and always draw, so they are never a missing drawn kit."""
        for (who, pid), p in L.PRESETS.items():
            c = L.cache_coverage(p)
            for g in L.GROUPS:
                self.assertFalse(any(k in C.OWN[who] for k in c[g]['missing']), (who, pid, g))


class InThePayload(unittest.TestCase):
    def test_coverage_rides_on_the_read_presets_payload(self):
        """read()'s presets (the NPC-swap list; GET /api/items feeds it, GET /api/charlooks/presets the generated
        looks) carries 'coverage' for a generated look and for a proven community look alike."""
        presets = L.read(TC.save())['presets']['lucia']
        rk = next(x for x in presets if x['id'] == REDNECK)
        self.assertIn('coverage', rk)
        self.assertEqual(rk['coverage']['parts']['hair'], 'partial')
        vk = next(x for x in presets if x['id'] == 'vicki')
        self.assertIn('coverage', vk)
        self.assertTrue(vk['coverage']['full'])

    def test_generated_looks_carry_coverage(self):
        """GET /api/charlooks/presets (charlooks.generated): every generated look has 'coverage'."""
        gen = L.generated()
        self.assertTrue(gen['lucia'])
        for who, looks in gen.items():
            for e in looks:
                self.assertIn('coverage', e, (who, e['id']))
                self.assertIn('full', e['coverage'])


class Strings(unittest.TestCase):
    APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_strings_are_on_the_page(self):
        for s in EN:
            self.assertIn(s, self.APP, s)

    def test_translated_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in EN:
                self.assertTrue(d.get(s), (code, s))
                self.assertNotIn('—', d[s], (code, s))   # no em dash
                self.assertNotIn('–', d[s], (code, s))   # no en dash

    def test_no_em_or_en_dash_in_the_strings(self):
        for s in EN:
            self.assertNotIn('—', s)
            self.assertNotIn('–', s)


if __name__ == '__main__':
    unittest.main()
