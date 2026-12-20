"""1.53.1: the Outfit editor showed "The 3D view isn't available here. The list shows what is worn." over a working 3D
view the first time it opened. The editor was drawn with its flat stage while the 3D models were still coming; the next
drawing's 3D slot (data-morph-own) took the placeholder's place by position, and morph() kept the placeholder's text as
the slot's own children. Now an element becoming (or no longer being) data-morph-own is put in whole, and the flat stage
shows a placeholder, not that line, while the models are still coming. morph() runs here, from ui/app.js, on a small
stand-in for the page's elements."""
import pathlib
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

APP = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
NO3D = 'The 3D view isn’t available here. The list shows what is worn.'


def morph_source():
    i = APP.index('  function morph(a, b) {')
    return APP[i:APP.index('\n  }\n', i) + 4]


DOM = r"""
class N {
  constructor(type, name, text) { this.nodeType = type; this.nodeName = name; this.tagName = name; this.nodeValue = text ?? null; this.attrs = new Map(); this.kids = []; this.parent = null; }
  get childNodes() { return this.kids; }
  get lastChild() { return this.kids[this.kids.length - 1] || null; }
  get attributes() { return [...this.attrs].map(([name, value]) => ({name, value})); }
  getAttribute(n) { return this.attrs.has(n) ? this.attrs.get(n) : null; }
  hasAttribute(n) { return this.attrs.has(n); }
  setAttribute(n, v) { this.attrs.set(n, String(v)); }
  removeAttribute(n) { this.attrs.delete(n); }
  querySelector() { return null; }
  insertBefore(n, ref) { if (n.parent) n.remove(); const i = ref ? this.kids.indexOf(ref) : -1; this.kids.splice(i < 0 ? this.kids.length : i, 0, n); n.parent = this; return n; }
  replaceWith(n) { const p = this.parent, i = p.kids.indexOf(this); if (n.parent) n.remove(); p.kids.splice(i, 1, n); n.parent = p; this.parent = null; }
  remove() { const p = this.parent; if (p) { p.kids.splice(p.kids.indexOf(this), 1); this.parent = null; } }
  get text() { return this.nodeType === 3 ? this.nodeValue : this.kids.map(k => k.text).join(''); }
}
const el = (name, attrs = {}, ...kids) => { const n = new N(1, name.toUpperCase()); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); for (const k of kids) n.insertBefore(typeof k === 'string' ? new N(3, '#text', k) : k, null); return n; };
const document = {activeElement: null};
"""

TEST = r"""
// the page: the flat stage drawn first
const flat = () => el('section', {class: 'w3e-view is-flat'}, el('div', {class: 'w3e-flat-empty'}, el('svg'), el('span', {}, NO3D)));
const stage = () => el('section', {class: 'w3e-view opv-3d'}, el('div', {class: 'opv-3d-slot', 'data-morph-own': ''}), el('div', {class: 'w3e-skel'}));
const root = el('div', {}, flat());
morph(root, el('div', {}, stage()));
const slot = root.kids[0].kids[0];
const out = {slotOwn: slot.hasAttribute('data-morph-own'), slotText: slot.text, slotKids: slot.kids.length, page: root.text};
// the live view inside the slot stays through later drawings
slot.insertBefore(el('canvas', {class: 'live'}), null);
morph(root, el('div', {}, stage()));
out.liveKept = root.kids[0].kids[0].kids.length === 1 && root.kids[0].kids[0].kids[0].getAttribute('class') === 'live';
// and back to flat (3D lost): the placeholder is drawn, the slot goes
morph(root, el('div', {}, flat()));
out.backToFlat = root.kids[0].kids[0].getAttribute('class') + '|' + root.text;
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class MorphOwn(unittest.TestCase):
    def test_placeholder_never_stays_in_the_3d_slot(self):
        script = 'const NO3D = %r;\n' % NO3D + DOM + morph_source() + TEST
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        import json
        out = json.loads(r.stdout)
        self.assertTrue(out['slotOwn'])
        self.assertEqual((out['slotText'], out['slotKids']), ('', 0))
        self.assertNotIn('isn’t available', out['page'])
        self.assertTrue(out['liveKept'])
        self.assertEqual(out['backToFlat'], 'w3e-flat-empty|' + NO3D)


class Wiring(unittest.TestCase):
    def test_the_flat_stage_waits_for_the_models(self):
        self.assertIn("const m3Coming = !S.models3d || S.models3d.loading;", APP)
        self.assertIn("m3Coming ? '<div class=\"w3e-skel\" aria-hidden=\"true\"><span></span></div>' : `<div class=\"w3e-flat-empty\">", APP)
        self.assertIn(NO3D, APP)


if __name__ == '__main__':
    unittest.main()
