# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's calmer layout (wardroberedo-162, the owner: "cluttered and overwhelming"): the stage first, one side
panel with two tabs (Browse, Looks), one dock under them (the Wearing strip, then the status, Share and Write to save as
the one primary action), the bar's rarely used tools in one More menu, the stage's tools as two quiet groups (Lighting
and Photo mode at the top, the camera dock at the floor). Every tool is still there, one press away. Runs the shell in
Node with the stand-in DOM of test_wardrobe3d_shell.py, plus source checks of the stage modules and the CSS."""
import json
import re
import unittest
from pathlib import Path

from test_wardrobe3d_shell import FAKE_DOM, NODE, WD, Shell as ShellBase, node

INDEX = (WD / 'index.js').read_text('utf-8')
CSS = (WD / 'shell.css').read_text('utf-8')
VIEWER = (WD / 'viewer.js').read_text('utf-8')
VCSS = (WD / 'viewer.css').read_text('utf-8')
LIGHTING = (WD / 'lighting.js').read_text('utf-8')
LCSS = (WD / 'lighting.css').read_text('utf-8')
APPEARANCE = (WD.parent / 'appearance.css').read_text('utf-8')
HTML = (WD.parent / 'index.html').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((WD.parent / 'i18n').glob('*.json'))}
EM = '—'


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Structure(ShellBase):
    # (the base class's own tests run in test_wardrobe3d_shell.py; load_tests below picks this file's only)
    def test_bar_side_panel_and_dock(self):
        out = self.run_shell('''
const sh = q('[data-wdx-shell]');
// the bar: who, Play as another character, Undo and Redo, More; nothing else in view
const bar = q('[data-wdx-region="bar"]'), more = q('[data-wdx-more-p]');
out.inMore = more.querySelectorAll('[data-wdx-quality], button[data-wdx-quick], [data-wdx-keys], [data-wdx-classic], [data-wdx-chars]').map(e => e.dataset.wdxQuality !== undefined ? 'quality' : e.dataset.wdxQuick !== undefined ? 'quick' : e.dataset.wdxKeys !== undefined ? 'keys' : e.dataset.wdxClassic !== undefined ? 'classic' : 'chars');
out.moreHidden = more.hidden;
out.classicOutside = root.querySelectorAll('[data-wdx-classic]').filter(e => !e.closest('[data-wdx-more-p]')).length;
out.railToggle = !!q('[data-wdx-rail-toggle]');
// the side panel: two tabs, Browse and Looks inside it, one shown
const side = q('[data-wdx-side]');
out.tabs = side.querySelectorAll('[data-wdx-side-tab]').map(b => [b.dataset.wdxSideTab, b.getAttribute('role'), b.getAttribute('aria-selected'), b.getAttribute('aria-controls')]);
out.panelsInSide = ['looks', 'browse'].map(k => !!side.querySelector('[data-wdx-panel-of="' + k + '"]'));
out.inert0 = [q('[data-wdx-panel-of="browse"]').inert, q('[data-wdx-panel-of="looks"]').inert];
fire(root, 'click', q('[data-wdx-side-tab="looks"]'));
out.afterLooks = [sh.dataset.wdxPanel, q('[data-wdx-side-tab="looks"]').getAttribute('aria-selected'), q('[data-wdx-panel-of="browse"]').inert, q('[data-wdx-panel-of="looks"]').inert];
fire(root, 'click', q('[data-wdx-skip="browse"]')); await sleep(30);
out.skipBrowse = sh.dataset.wdxPanel;
// no Play as another character card in Looks any more: the model picker lives in the Characters sheet
out.card = !!q('.wdx-chars-card');
out.npcInSheet = !!q('[data-wdx-npc]');
fire(root, 'click', q('.wdx-chars-b')); await sleep(10);
out.npcInDialog = !!q('[data-wdx-npc]')?.closest('[data-wdx-chars-dlg]');
q('[data-wdx-chars-dlg]').close();
// the dock: Share and Write to save at the strip's end; one primary action
out.acts = q('.wdx-acts').children.map(b => b.dataset.wdxShare !== undefined ? 'share' : b.dataset.wdxWrite !== undefined ? 'write' : '?');
out.sumEmpty = q('[data-wdx-sum]').dataset.wdxEmpty;
// the More menu opens, Esc closes it again with focus back on its button
fire(root, 'click', q('[data-wdx-more]'));
out.opened = [more.hidden, q('[data-wdx-more]').getAttribute('aria-expanded')];
fire(root, 'keydown', q('[data-wdx-keys]'), {key: 'Escape'});
out.closed = [more.hidden, q('[data-wdx-more]').getAttribute('aria-expanded'), globalThis.__focus === q('[data-wdx-more]')];
// a press on an item closes it and does the item's thing
fire(root, 'click', q('[data-wdx-more]'));
fire(root, 'click', q('[data-wdx-keys]'));
out.keys = [more.hidden, q('[data-wdx-keys-dlg]').open];
q('[data-wdx-keys-dlg]').close();
fire(root, 'click', q('[data-wdx-more]'));
fire(root, 'click', q('.wdx-quick-b'));
out.quick = [more.hidden, sh.dataset.wdxQuick, root.querySelectorAll('button[data-wdx-quick]').map(b => b.getAttribute('aria-pressed'))];
''')
        self.assertEqual(sorted(out['inMore']), ['chars', 'classic', 'keys', 'quality', 'quick'])
        self.assertTrue(out['moreHidden'], 'More starts closed')
        self.assertEqual(out['classicOutside'], 0, 'the classic editor is in More only')
        self.assertFalse(out['railToggle'], 'no Looks rail beside the stage any more')
        self.assertEqual(out['tabs'], [['browse', 'tab', 'true', 'wdx-p-browse'], ['looks', 'tab', 'false', 'wdx-p-looks']])
        self.assertEqual(out['panelsInSide'], [True, True])
        self.assertEqual(out['inert0'], [False, True], 'the hidden tab is out of the Tab order')
        self.assertEqual(out['afterLooks'], ['looks', 'true', True, False])
        self.assertEqual(out['skipBrowse'], 'browse', 'Skip to Browse opens its tab')
        self.assertFalse(out['card'])
        self.assertTrue(out['npcInDialog'], 'the model picker is in the Characters sheet')
        self.assertEqual(out['acts'], ['share', 'write'])
        self.assertEqual(out['sumEmpty'], 'true')
        self.assertEqual(out['opened'], [False, 'true'])
        self.assertEqual(out['closed'], [True, 'false', True])
        self.assertEqual(out['keys'], [True, True])
        self.assertEqual(out['quick'], [True, 'true', ['true', 'true']], 'the bar shows Quick mode while it is on')


class Css(unittest.TestCase):
    def test_grid_gives_the_stage_the_room(self):
        shell = CSS[CSS.index('.wdx-shell {'):CSS.index('}', CSS.index('.wdx-shell {'))]
        self.assertIn('grid-template-areas: "bar bar" "stage side" "wear foot";', shell)
        self.assertIn('grid-template-columns: minmax(min(360px, 100%), 1fr) var(--wdx-browse-w);', shell)
        self.assertNotIn('--wdx-rail-w', CSS, 'no Looks rail column')
        # one tab at a time beside the stage; the phone keeps its sheet (the side panel's parts join its grid)
        self.assertIn('.wdx-shell:not([data-wdx-layout="phone"])[data-wdx-panel="looks"] .wdx-p-browse', CSS)
        self.assertIn('.wdx-shell[data-wdx-layout="phone"] .wdx-side { display: contents; }', CSS)
        self.assertIn('.wdx-shell[data-wdx-layout="tablet"][data-wdx-drawer="true"] .wdx-side', CSS)
        self.assertIn('.wdx-shell[data-wdx-photo="true"] :is(.wdx-side, .wdx-wearbox, .wdx-foot, .wdx-grip) { display: none; }', CSS)

    def test_quiet_stage_tools(self):
        # the camera presets behind one button; turntable, idle, arms out and reset as the dock's keys
        self.assertIn('data-wdx-cam-menu', VIEWER)
        self.assertIn('data-wdx-cam-pop', VIEWER)
        dock = VIEWER[VIEWER.index('<div class="wdx-cams"'):VIEWER.index('</div>\n    </div>`);')]
        for k in ('data-wdx-spin', 'data-wdx-idle', 'data-wdx-arms', 'data-wdx-reset', 'data-wdx-turn', 'data-wdx-zoom'):
            self.assertIn(k, dock)
        self.assertIn('${CAMERAS.map(camBtn).join(\'\')}', dock, 'the seven presets, in the panel')
        self.assertIn('aria-labelledby="wdx-cam-l wdx-cam-now"', VIEWER, 'its name holds the words it shows')
        # Lighting and Photo mode: two buttons, the moods, backdrops and lights as tabs in one panel
        self.assertIn('data-wdx-lt-main', LIGHTING)
        self.assertIn('role="tablist"', LIGHTING)
        self.assertEqual(len(re.findall(r'class="wdx-lt-btn', LIGHTING)), 2)
        self.assertIn('backdrop-filter', VCSS)
        self.assertIn('@container wdx-booth (max-width: 520px)', LCSS)

    def test_stage_is_night_on_light(self):
        # the booth stays dark on the light theme, in every colour-vision set (the page's list of night places)
        self.assertEqual(APPEARANCE.count('.w3e-view, .w3e-fav, .wdx-stage,'), 5)

    def test_icons_and_words(self):
        for i in ('i-wind', 'i-camera', 'i-dots'):
            self.assertIn('id="%s"' % i, HTML)
        words = ('Idle animation', 'Idle animation is off while your system asks for less motion.', 'More', 'Lighting', 'Camera presets',
                 '3D quality', 'Quick mode', 'Wardrobe panels', 'Photo mode', 'Lighting mood', 'Backdrop', 'Extra lights')
        for code, d in LANGS.items():
            for w in words:
                self.assertIn(w, d, (code, w))
                self.assertNotIn(EM, d[w], (code, w))

    def test_reduced_motion_and_focus(self):
        self.assertIn('@media (prefers-reduced-motion: reduce)', CSS)
        self.assertIn('.wdx :focus-visible', CSS)
        self.assertIn('.wdx-side-t[aria-selected="true"]', CSS)
        self.assertIn("@media (prefers-reduced-motion: no-preference) { .wdx-cam-pop:not([hidden])", VCSS)


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(Css))
    if NODE:
        suite.addTest(Structure('test_bar_side_panel_and_dock'))
    return suite


if __name__ == '__main__':
    unittest.main()
