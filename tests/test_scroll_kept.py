"""1.51.0, the owner on the demo: scrolling the Wardrobe pulled him back to the top. Every pick (and the automatic check
after it) draws the screen again, which put the clothes picker's own list back at its top, and the wheel over the
3D character zoomed it instead of scrolling the page. The page keeps each panel's scroll across a drawing, and the
wheel over a 3D view on the page scrolls it unless Ctrl is held or the view has keyboard focus. The headless check
(scrolling, a pick, the list and the page staying put) is in the release's scratch scripts; this guards the wiring."""
import pathlib
import unittest

APP = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
CSS = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'styles.css').read_text(encoding='utf-8')


class ScrollKept(unittest.TestCase):
    def test_render_keeps_the_panels_scroll(self):
        self.assertIn('const scroll = window.scrollY, inner = keepScrolls(), editor = ', APP)
        self.assertIn('if (!newView) inner();', APP)
        self.assertIn('function keepScrolls() {', APP)

    def test_the_wheel_scrolls_the_page_over_a_3d_view(self):
        # 1.60.0 (garagebugs-160): every in-page 3D view, the Car Editor Studio keeps its own zoom
        self.assertIn("const v = e.target.closest?.('.opv-3d-view, [data-gp3d-host], [data-ge3d-host], [data-gn3d-host], [data-w3d-host], .m3d-canvas');", APP)
        self.assertIn("if (v.closest('.st-stage, .st-rz-host')) return;", APP)
        self.assertIn("if (!v || !main.contains(v) || e.ctrlKey || v.matches(':focus-visible')) return;", APP)
        self.assertIn('}, {capture: true, passive: true});', APP)

    def test_the_picker_hands_the_wheel_on_to_the_page(self):
        self.assertNotIn('.w3e-picker-body { max-height: calc(100vh - var(--bar-h, 0px) - 2rem); overflow: auto; overscroll-behavior: contain;', CSS)

    def test_the_picker_is_kept_not_drawn_again(self):
        # 1.52.0, pxapxo: "scrolling through the images list of items glitches, it teleports back up". Chrome's scroll
        # anchoring pulled the list up by a row as it scrolled, and each try-on replaced every tile. The list has no
        # anchoring, the drawing patches the picker in place (morph, keepEditor since 1.52.0's smooth pass) and the tiles keep their order.
        self.assertIn('overflow-anchor: none', CSS.split('.w3e-picker-body { max-height: calc(100vh', 1)[1].split('}', 1)[0])
        self.assertIn('function morph(a, b) {', APP)
        self.assertIn('function keepEditor(newView) {', APP)
        self.assertIn('const kept = editor ? editor() : false;', APP)
        self.assertIn('data-key="${esc(x.model)}"', APP)
        self.assertIn("W3E.order = {key: listKey, at: new Map(tiles.map((k, i) => [k.x.model, i]))};", APP)


def between(a, b):
    i = APP.index(a)
    return APP[i:APP.index(b, i)]


class EditorHoldsStill(unittest.TestCase):
    """1.52.0, the owner: "selecting clothes is really glitchy still and keeps jumping up". Measured with
    tools/wardrobe_steady.py: every pick moved the page by 100 to 470 pixels (17 of 25 actions at 1440x900 and at
    390x844). The More help shortening ran a frame after each drawing, after the page's scroll was put back, so the page
    grew and shrank under the pointer and Chrome's scroll anchoring followed it; the editor was drawn new each time. Now
    the whole editor is patched in place, the shortening runs before the scroll goes back, and the editor is anchored."""
    def test_the_whole_editor_is_kept_before_anything_mounts(self):
        render = between('function renderMain() {', 'window.SGPlatformChoice.setRefresh')
        self.assertLess(render.index('const kept = editor ? editor() : false;'), render.index('w3dMount();'))
        self.assertIn("main.querySelector('.w3e[data-w3e-who]')", between('function keepEditor(newView) {', '// a picker drawn new'))

    def test_the_3d_view_never_leaves_its_slot(self):
        self.assertIn('<div class="opv-3d-slot" data-morph-own></div>', APP)
        self.assertIn("if (a.hasAttribute('data-morph-own')) return;", between('function morph(a, b) {', 'function keepEditor('))

    def test_the_more_help_shortening_runs_before_the_scroll_goes_back(self):
        render = between('function renderMain() {', 'window.SGPlatformChoice.setRefresh')
        self.assertLess(render.index('clampLong(); foldWarnings();'), render.index('window.scrollTo(0, scroll);'))
        self.assertIn('if (kept) editor.anchor();', render)
        self.assertIn("'.w3e, ", between('const CLAMP_SKIP', ';\n'))

    def test_no_page_scroll_from_a_drawing(self):
        render = between('function renderMain() {', 'window.SGPlatformChoice.setRefresh')
        self.assertNotIn("scrollIntoView({block: 'nearest', inline: 'nearest'})", render)
        self.assertIn('savesRowShow();', render)

    def test_focus_in_the_wardrobe_never_scrolls(self):
        part = between('const W3 = {hidden: new Set()', 'const outfitArtSlug')
        part += between('function wdRender(full) {', 'async function oeAddHash(')
        part += between('async function onOutfitEditor(a, b) {', 'function oshReset(file)')
        self.assertNotIn('?.focus();', part)

    def test_the_measurement_is_in_the_repo(self):
        tool = (pathlib.Path(__file__).resolve().parent.parent / 'tools' / 'wardrobe_steady.py').read_text(encoding='utf-8')
        self.assertIn("observe({type: 'layout-shift', buffered: true})", tool)


if __name__ == '__main__':
    unittest.main()
