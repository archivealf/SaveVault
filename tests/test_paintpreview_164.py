# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The 3D showroom's Paint colour picker is PREVIEW ONLY (GitHub #491, #365; Discord). The input (data-m3d-paint) is
wired to the showroom viewer's setPaint, which recolours the 3D render and never writes to the save (viewer3d.js
Showroom.setPaint only touches mesh materials). Users picked a colour there, sent the car to the console and it spawned
in its old colour, thinking paint was broken.

The real paint write is the experimental Paint finish in the Car Editor Studio (geFinishUi; the ge-finish handler's
g.finish[key]). This 1.64.0 fix adds a note under the preview picker (M3D_PAINT_NOTE) saying the colour is a preview
that is not saved and pointing to the Paint finish, and ties it to the input with aria-describedby. It does NOT change
any paint write. Here: the note is present and wired to the preview control, the preview stays preview-only, the real
paint-finish write line is unchanged, and the note is in every one of the 15 languages with no em or en dashes."""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
NOTE = re.search(r"const M3D_PAINT_NOTE = '([^']*)';", APP)
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')
EMDASH, ENDASH = chr(0x2014), chr(0x2013)


class TheNote(unittest.TestCase):
    def test_the_note_constant_exists_once(self):
        self.assertIsNotNone(NOTE, 'M3D_PAINT_NOTE not found')
        self.assertEqual(APP.count('const M3D_PAINT_NOTE = '), 1)

    def test_the_english_note_says_preview_not_saved_and_points_to_the_paint_finish(self):
        en = NOTE.group(1)
        low = en.lower()
        self.assertIn('preview', low)
        self.assertIn('not saved', low)
        self.assertIn('Paint finish', en)                 # the real write control
        self.assertIn('Car Editor Studio', en)            # where it lives
        self.assertNotIn(EMDASH, en)
        self.assertNotIn(ENDASH, en)

    def test_the_note_is_drawn_once_and_tied_to_the_preview_input(self):
        # one note paragraph, carrying the translated string, with the id the input points at
        self.assertEqual(APP.count('id="m3d-paint-note"'), 1)
        self.assertEqual(APP.count('T(M3D_PAINT_NOTE)'), 1)
        self.assertIn('<p class="note m3d-paint-note" id="m3d-paint-note">', APP)
        # the colour input is described by the note
        self.assertIn('data-m3d-paint aria-describedby="m3d-paint-note"', APP)
        self.assertEqual(APP.count('aria-describedby="m3d-paint-note"'), 1)

    def test_the_note_shows_exactly_when_the_preview_picker_shows(self):
        # the picker and the note share the one gate, so the note never shows without the picker or the reverse
        self.assertEqual(APP.count('veh && (r.paint?.length || gv) ?'), 2)


class StillPreviewOnly(unittest.TestCase):
    def test_the_picker_only_recolours_the_3d_view(self):
        # the input is wired to the showroom viewer's setPaint and nothing else; no draft, no save write
        self.assertIn("if (e.target.matches('[data-m3d-paint]')) viewer?.setPaint(e.target.value);", APP)

    def test_showroom_setpaint_writes_to_no_save(self):
        # viewer3d.js Showroom.setPaint recolours mesh materials and stores the preview colour; it never calls a save
        v = (ROOT / 'ui' / 'viewer3d.js').read_text('utf-8')
        body = v[v.index('  setPaint(rgb, draw = true) {', v.index('class Showroom') if 'class Showroom' in v else 0):]
        # cut to the end of the method (the next method at two-space indent)
        body = body[:body.index('\n  clear() {')]
        for bad in ('fetch(', '/api/', 'g.finish', 'gaDraft', 'POST', 'save('):
            self.assertNotIn(bad, body, f'showroom setPaint must not {bad!r}')


class RealWriteUnchanged(unittest.TestCase):
    def test_the_paint_finish_write_line_is_intact(self):
        # the experimental Paint finish write (ge-finish handler): the one real paint write, untouched by this fix
        self.assertIn("if (it === car.v.paintFinish.item) delete g.finish[car.v.key]; else g.finish[car.v.key] = it;", APP)
        self.assertIn("if (a === 'ge-finish') {", APP)


class EveryLanguage(unittest.TestCase):
    def test_the_note_is_translated_in_all_15_languages(self):
        en = NOTE.group(1)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text('utf-8'))
            with self.subTest(lang=code):
                self.assertIn(en, d, f'{code} missing the note')
                v = d[en]
                self.assertNotEqual(v, en, f'{code} left the note in English')
                self.assertTrue(v.strip() == v and v, f'{code} note is blank or padded')
                self.assertIn('Car Editor Studio', v)     # the studio name is a kept proper noun
                self.assertNotIn(EMDASH, v)
                self.assertNotIn(ENDASH, v)


if __name__ == '__main__':
    unittest.main()
