# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""uilag-160 (Discord thread 1581215514028539944, kekdbycasper, Windows: "since 1.58 my save garage has been incredibly
laggy with like a 2 second delay"). The page's steady costs, measured with Playwright on SARC0005 (dev_scratch notes of
the branch), and what 1.60.0 does about each:

- every poll (once a second, on every step, for as long as the page is open) wrote the same footer text, the same
  hidden and aria-current attributes, the masthead pictures' data-step and the update pill's title again. Each write
  was a change to the page: the translation's and the calmer screens' observers ran and the page was laid out again
  each second. Now a poll that brings nothing new changes nothing (setText, setHidden, setAttr);
- the translation tried each text without an exact translation (garment names, numbers, texts translated sentence by
  sentence) against every template, over 1,300 regular expressions, each time the text was drawn again. Its answers
  are kept now until the language changes;
- the Teleport map, once opened, went on drawing its 3D view (and loading satellite tiles into it) on every other tab:
  a map out of the page isn't drawn now, and is drawn again when it is put back;
- a page that can't be seen (a minimised window, another browser tab) asks for the state every 5 s, and at once when
  it is shown again;
- with the system's "less transparency" setting (Windows: Transparency effects off), the bars are solid instead of
  blurring what scrolls under them, and the garment pictures have no soft shadow;
- the engine works out each save's note key (1.58.0, #306) once per download, not for every save on every poll with
  the state's lock held."""
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine'), str(ROOT / 'vendor')]
import nodescript  # noqa: E402

UI = ROOT / 'ui'
APP = (UI / 'app.js').read_text('utf-8')
I18N = (UI / 'i18n.js').read_text('utf-8')
CSS = (UI / 'styles.css').read_text('utf-8')
SCENE = (UI / 'map3d' / 'scene.js').read_text('utf-8')
FLAT = (UI / 'map3d' / 'flat.js').read_text('utf-8')


def fn(src, name):
    """The body of `function name(` in src, up to the next function at the same indent."""
    m = re.search(r'\n( *)(?:async )?function %s\(' % re.escape(name), src)
    assert m, name
    end = re.search(r'\n%s(?:async )?function |\n%s(?:const|let) ' % (m.group(1), m.group(1)), src[m.end():])
    return src[m.start():m.end() + (end.start() if end else len(src))]


class IdlePollChangesNothing(unittest.TestCase):
    """A poll whose state is the same as the last one's leaves the page alone."""

    def test_the_helpers_compare_before_writing(self):
        self.assertIn("const setText = (el, v) => { if (el && el.textContent !== v) el.textContent = v; };", APP)
        self.assertIn("const setHidden = (el, v) => { if (el && el.hidden !== !!v) el.hidden = !!v; };", APP)
        body = fn(APP, 'setAttr')
        self.assertIn("if (m[name] === v && el.hasAttribute(name)) return;", body)   # what was written, not what the translation made of it

    def test_footer_route_and_pill_write_only_changes(self):
        foot, route, pill, upd = fn(APP, 'renderFoot'), fn(APP, 'renderRoute'), fn(APP, 'renderUpdatePill'), fn(APP, 'renderUpdate')
        self.assertIn("setText($('#version')", foot)
        self.assertIn("setHidden($('#quit')", foot)
        self.assertNotRegex(foot, r"\$\('#version'\)\.textContent = |\$\('#quit'\)\.hidden = ")
        self.assertIn("setAttr($('#help-pill'), 'aria-current'", route)
        self.assertNotIn('.setAttribute(', route)
        self.assertIn("setAttr(pill, 'title', aria)", pill)
        self.assertNotRegex(pill, r"pill\.title = |pill\.hidden = |setAttribute\(")
        self.assertNotRegex(upd, r"box\.hidden = ")

    def test_the_sun_and_the_masthead_art_are_set_only_when_they_move(self):
        sun, art = fn(APP, 'placeSun'), fn(APP, 'mastArt')
        self.assertIn("if (routeEl.style.getPropertyValue('--sun') !== sun)", sun)
        self.assertIn("if (routeEl.style.getPropertyValue('--lit') !== lit)", sun)
        self.assertIn("if (i !== on && i.dataset.step !== '') i.dataset.step = ''", art)

    def test_each_part_a_poll_draws_keeps_its_last_drawing(self):
        # the other parts onState draws each poll already compare with their last drawing (dataset.html, decSrc, mainKey)
        self.assertIn("if (statusEl.dataset.html !== html)", fn(APP, 'renderStatus'))
        self.assertIn("if (ol.dataset.html !== html)", fn(APP, 'renderRoute'))
        self.assertIn("if (key === S.mainKey) return;", fn(APP, 'renderMain'))
        self.assertIn("if (x && el.decSrc !== html)", fn(APP, 'decPatch'))


class HiddenPageAsksLess(unittest.TestCase):
    def test_poll_interval(self):
        self.assertIn("const POLL_MS = 1000, POLL_HIDDEN_MS = 5000;", APP)
        self.assertIn("pollTimer = setTimeout(poll, document.hidden ? POLL_HIDDEN_MS : POLL_MS)", APP)
        poll = fn(APP, 'poll')
        self.assertIn('pollNext();', poll)
        self.assertNotIn('setTimeout(poll, 1000)', APP)

    def test_shown_again_asks_at_once_without_a_second_loop(self):
        self.assertIn("document.addEventListener('visibilitychange', () => { if (!document.hidden && !polling && pollTimer) { clearTimeout(pollTimer); pollTimer = setTimeout(poll, 0); } });", APP)

    def test_the_engine_keeps_a_hidden_page_open(self):
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertRegex(src, r"time\.time\(\) - LAST_SEEN\['t'\] > (\d+)")
        self.assertGreaterEqual(int(re.search(r"time\.time\(\) - LAST_SEEN\['t'\] > (\d+)", src).group(1)), 60)


class TranslationKeepsItsAnswers(unittest.TestCase):
    def test_kept_and_forgotten_with_the_language(self):
        self.assertIn('if (seenOne.has(t)) return seenOne.get(t);', I18N)
        self.assertIn('exact = new Map(); tpls = []; seenOne.clear();', I18N)

    def test_same_answers_as_without_keeping(self):
        """In Node, with the page's i18n.js and two small dictionaries: the same text gives the same translation drawn
        once or many times, a template's numbers still change, and another language never gets the first one's words."""
        script = r'''
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
const dicts = {es: {'Saved': 'Guardado', 'Bank {0}': 'Banco {0}', 'Garage {0} of {1} full': 'Garaje {0} de {1} lleno'},
               de: {'Saved': 'Gespeichert', 'Bank {0}': 'Bank {0} (de)'}};
let observer = null;
global.window = global; global.NodeFilter = {SHOW_ELEMENT: 1, SHOW_TEXT: 4, FILTER_ACCEPT: 1, FILTER_REJECT: 2};
global.localStorage = {getItem: () => null, setItem() {}};
global.MutationObserver = class { constructor(f) { observer = f; } observe() {} takeRecords() { return []; } };
global.document = {readyState: 'complete', documentElement: {}, body: null, title: '', getElementById: () => null};
global.fetch = async url => ({json: async () => dicts[/i18n\/(\w+)\.json/.exec(url)[1]]});
eval(src);
(async () => {
  const I = window.SGI18N, out = [];
  await I.setLang('es');
  for (let i = 0; i < 3; i++) out.push(I.tr('Saved'), I.tr('Bank 5'), I.tr('Bank 7'), I.tr('Garage 3 of 10 full'), I.tr('Pegasus Turismo'), I.tr('Saved. Bank 2'));
  await I.setLang('de');
  out.push(I.tr('Saved'), I.tr('Bank 5'), I.tr('Garage 3 of 10 full'), I.tr('Pegasus Turismo'));
  await I.setLang('en');
  out.push(I.tr('Saved'));
  console.log(JSON.stringify(out));
})();
'''
        r = nodescript.run(['node', '-e', script, str(UI / 'i18n.js')], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        es = ['Guardado', 'Banco 5', 'Banco 7', 'Garaje 3 de 10 lleno', None, 'Saved. Banco 2']   # 'Saved.' has no text of its own
        self.assertEqual(got[:18], es * 3)
        self.assertEqual(got[18:], ['Gespeichert', 'Bank 5 (de)', None, None, None])


class MapOutOfThePageIsNotDrawn(unittest.TestCase):
    def test_3d_and_2d(self):
        self.assertIn('const redraw = () => { if (!frame && !disposed && active && renderer.domElement.isConnected) frame = requestAnimationFrame(render); };', SCENE)
        self.assertIn('const request = () => { if (!frame && !disposed && active && canvas.isConnected) frame = requestAnimationFrame(draw); };', FLAT)

    def test_put_back_draws_it_again(self):
        # tpMount puts the kept map into the new drawing and resizes it; resize asks for a frame, now in the page
        mount = fn(APP, 'tpMount')
        self.assertIn('host.append(S.tpMap.el)', mount)
        self.assertIn('S.tpMap.resize?.();', mount)
        self.assertRegex(SCENE, r'function resize\(\) \{[^}]*request\(\);')
        self.assertRegex(FLAT, r'function resize\(\) \{')


class LessTransparency(unittest.TestCase):
    def block(self):
        m = re.search(r'@media \(prefers-reduced-transparency: reduce\) \{(.*?)\n\}', CSS, re.S)
        self.assertIsNotNone(m)
        return m.group(1)

    def test_no_blur_and_no_picture_shadow(self):
        b = self.block()
        self.assertIn('*, *::before, *::after, ::backdrop { -webkit-backdrop-filter: none !important; backdrop-filter: none !important; }', b)
        self.assertIn('.edit-nav { background-color: rgb(16 15 39) !important; }', b)
        self.assertIn(':root[data-theme="light"] .edit-nav { background-color: rgb(247 244 241) !important; }', b)
        self.assertIn(':is(.w3e-img, .w3e-limg, .w3e-mimg, .gg3-img, .wd3-mos-img):not(.is-ic), img.wd3-catpic { filter: none; }', b)

    def test_the_look_is_unchanged_without_the_setting(self):
        # the sticky bar still blurs and the pictures keep their shadow for everyone else
        self.assertRegex(CSS, r'\.edit-nav \{[^}]*backdrop-filter: blur\(10px\);')
        self.assertRegex(CSS, r':is\(\.w3e-img, \.w3e-limg, \.w3e-mimg, \.gg3-img, \.wd3-mos-img\):not\(\.is-ic\), img\.wd3-catpic \{\s*filter: drop-shadow')
        self.assertEqual(CSS.count('@media (prefers-reduced-transparency'), 1)


class NoteKeysOncePerDownload(unittest.TestCase):
    def test_worked_out_once(self):
        import app
        calls = []
        real = app.download_note_key

        def counted(sess, name, owner=None):
            calls.append((sess, name, owner))
            return 'k-%s-%s' % (Path(sess).name, name)
        app._NOTE_KEYS.clear()
        state = {'session': '/tmp/sg-uilag/consoles/C0151B94DE35/sessions/20261201-120000', 'localEdit': False,
                 'user': {'id': '1447854c'}, 'console': {'hostId': 'C0151B94DE35'}}
        slots = [{'file': 'sdimg_SAVEDATASARC%04d' % i, 'inner': 'SARC%04d' % i} for i in range(6)]
        with mock.patch.dict(app.STATE, state), mock.patch.object(app, 'download_note_key', counted):
            first = [app.slot_note_key(s) for s in slots]
            for _ in range(20):                          # twenty polls
                self.assertEqual([app.slot_note_key(s) for s in slots], first)
            self.assertEqual(len(calls), 6)
            app.STATE['session'] = state['session'].replace('120000', '130000')   # another download
            self.assertNotEqual(app.slot_note_key(slots[0]), first[0])
            app.STATE['user'] = {'id': '2bcd0001'}                                   # another user of the PS5
            app.slot_note_key(slots[0])
            self.assertEqual(len(calls), 8)
        self.assertIs(app.download_note_key, real)
        app._NOTE_KEYS.clear()

    def test_a_file_open_on_its_own_still_reads_its_key_file(self):
        import app
        with mock.patch.dict(app.STATE, {'session': '/tmp/sg-uilag/decrypted-edits/x', 'localEdit': True}), \
                mock.patch.object(app, 'file_note_key', return_value='f') as f:
            app.slot_note_key({'file': 'SARC0001', 'inner': 'SARC0001'})
            app.slot_note_key({'file': 'SARC0001', 'inner': 'SARC0001'})
        self.assertEqual(f.call_count, 2)


if __name__ == '__main__':
    unittest.main()
