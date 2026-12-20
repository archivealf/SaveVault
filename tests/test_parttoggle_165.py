"""Part-by-part apply toggles for Character looks / NPC swap (1.65.0, parttoggle-165). The engine already writes a look
by group (charlooks.apply honours 'parts'); this is a UI feature: the "What to change" toggles (clPartsHtml) let the
player apply only some parts of a look, and 1.65.0 pairs them with the cache-coverage line (cachecover-165) so a part
that would load the game's default on a spawned ped carries a small caution marker and is the obvious one to untick.
Nothing is auto-unticked. This pins, offline, that the engine honours 'parts' (a proven look with parts=['hair'] writes
only the hair group, leaving the face and body as they were), that the UI wires the toggles into the same preset apply
payload with its guard rails, and that the new toggle-coverage strings are in every language. On test_charlooks' small
synthetic save (nothing here is a real save). Modelled on test_charlooks_157 and test_cachecover_165."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import featurelib as fl
import test_charlooks_157 as TC

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')

# the new user-facing strings the toggle gains in 1.65.0 (ui/app.js CL_PART_COV_NONE and CL_PART_COV_PART)
EN = ['Loads the game’s default', 'May load the game’s default']

PROVEN = 'mandy'   # a look confirmed by a working save (test_charlooks_157 / test_mandysave_157)


class EngineHonoursParts(unittest.TestCase):
    """charlooks.apply with 'parts' writes only the chosen groups: the UI relies on this to apply part by part."""

    def test_hair_alone_leaves_face_and_body(self):
        """A proven look with parts=['hair'] writes the hair group and nothing else: face and body stay as they were."""
        self.assertTrue(L.PRESETS[('lucia', PROVEN)]['confirmed'])     # a proven (console-confirmed) look
        b = TC.save()
        out, log = TC.go(b, preset=PROVEN, parts=['hair'])
        new, old = TC.kits(out, 'lucia', TC.LOOK), TC.kits(b, 'lucia', TC.LOOK)
        # every kit that is not in the hair group is byte-for-byte where it was (face and body untouched)
        self.assertEqual([k for k in new if L.group_of('lucia', k[0]) != 'hair'],
                         [k for k in old if L.group_of('lucia', k[0]) != 'hair'])
        # the look's own hair kits are all written into the hair group now
        hair_now = {k for k, _ in new if L.group_of('lucia', k) == 'hair'}
        for k, _ in L.PRESETS[('lucia', PROVEN)]['hair']:
            self.assertIn(k, hair_now)
        self.assertEqual(log[0]['parts'], ['hair'])
        self.assertEqual(L.read(out)['characters']['lucia']['now'], 'own')   # her own face is still on

    def test_body_part_untouched_when_not_picked(self):
        """The same, reading the groups directly: applying only hair never changes a body kit of the look."""
        b = TC.save()
        out, _ = TC.go(b, preset=PROVEN, parts=['hair'])
        new = {k for k, _ in TC.kits(out, 'lucia', TC.LOOK)}
        body = {k for k, _ in L.PRESETS[('lucia', PROVEN)]['body']}
        own_body = set(L.OWN_LOOK['lucia']['body'])
        self.assertTrue(body)                                          # the proven look has a body group
        self.assertFalse(body & new)                                  # none of its body kits were written
        self.assertTrue(own_body & new)                               # Lucia's own body kits are still there

    def test_empty_parts_is_refused(self):
        """Nothing to do: the engine refuses an apply with no parts (the UI never sends one; guard rail below)."""
        b = TC.save()
        with self.assertRaises(fl.FeatureError):
            L.apply(b, {'experimental': True, 'lucia': {'preset': PROVEN, 'parts': []}})


class UiWiring(unittest.TestCase):
    """The page builds the parts array from the toggles and sends it in the same preset apply payload (ui/app.js)."""

    def test_toggles_exist_in_npc_swap(self):
        # the "What to change" toggle set (clPartsHtml) is rendered in the NPC-swap pick section
        self.assertIn('clPartsHtml(who, list, pick, on || !!pick, c)', APP)
        self.assertIn('function clPartsHtml(who, list, pick, on, c)', APP)
        self.assertIn('data-cl-part=', APP)
        self.assertIn("<legend>${esc('What to change')}", APP)

    def test_parts_array_is_wired_into_the_apply_payload(self):
        # a toggle change rebuilds the ticked parts and writes them into the preset pick
        self.assertIn('const send = pick?.preset ? clPartsFor(preset, parts) : (parts.length ? parts : null);', APP)
        self.assertIn('d.charLooks[who] = {preset: pick.preset, parts: send', APP)
        # selecting a look seeds its parts from the ticked toggles (clPartsFor), and the save payload keeps them (clEdit)
        self.assertIn('parts: clPartsFor(p, S.wd.clParts?.[who] || CL_PARTS)', APP)
        self.assertIn('const parts = CL_PARTS.filter(p => (Array.isArray(v.parts) ? v.parts : CL_PARTS).includes(p));', APP)

    def test_guard_rail_no_empty_apply(self):
        # unticking the last part is refused, not sent as an empty apply
        self.assertIn("if (!send) { toast('Pick at least one part to change.'); el.checked = !el.checked; return; }", APP)

    def test_outfit_only_offered_where_the_look_has_it(self):
        # the clothes part is offered only where a confirmed look (or one with pieces) is in the list; otherwise face/hair/body
        self.assertIn("const offered = list.some(p => clCw(p) || clPieces(p)) ? CL_PARTS : CL_LOOK;", APP)
        self.assertIn("const CL_LOOK = ['face', 'hair', 'body'];", APP)

    def test_coverage_is_paired_with_the_toggles(self):
        # 1.65.0: a part whose coverage is not 'full' gets a caution marker on its toggle, without auto-unticking
        self.assertIn('const covMark = g =>', APP)
        self.assertIn('picked?.coverage?.parts', APP)
        self.assertIn('CL_PART_COV_NONE', APP)
        self.assertIn('CL_PART_COV_PART', APP)
        for s in EN:
            self.assertIn(s, APP)
        # the marker is appended inside each toggle's label
        self.assertIn('<span>${esc(partName(p))}</span>${covMark(p)}', APP)


class I18n(unittest.TestCase):
    """Every new string is in all 15 languages (match how the existing coverage strings are translated)."""

    def test_new_strings_in_every_language(self):
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (lang + '.json')).read_text(encoding='utf-8'))
            for s in EN:
                self.assertIn(s, d, (lang, s))
                self.assertTrue(d[s].strip(), (lang, s))

    def test_languages_have_the_same_keys(self):
        sets = {lang: set(json.loads((ROOT / 'ui' / 'i18n' / (lang + '.json')).read_text(encoding='utf-8'))) for lang in LANGS}
        base = sets['de']
        for lang, keys in sets.items():
            if lang == 'zh-CN':                                       # zh-CN carries three Windows-network keys of its own
                self.assertTrue(base <= keys, lang)
            else:
                self.assertEqual(keys, base, lang)


if __name__ == '__main__':
    unittest.main()
