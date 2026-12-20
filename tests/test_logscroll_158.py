"""GitHub #311 (1.57.0, Windows): while a job ran, scrolling the Show details log jumped back to the top. The job box
(renderJob), the stall callout (renderStall) and the bar (renderPending) are drawn new whenever what they show changes,
every second or so while a job runs, and the log scrolls in its own box (details.log pre), so its place was lost; only
the first <details> was kept open. keepLogs(box) notes each <details>' open state, each scrolled box's place (and
whether it was at its end), the selected text and a log's focus before such a drawing and puts them back after it.
keepLogs runs here, from ui/app.js, on a small stand-in for the page's elements, through repeated drawings."""
import json
import pathlib
import shutil
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

APP = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')


def source(head):
    i = APP.index(head)
    return APP[i:APP.index('\n  }\n', i) + 4]


def between(a, b):
    i = APP.index(a)
    return APP[i:APP.index(b, i)]


# A small page: elements, text, a parser for the few tags the drawings below use, and a box model for scrolling: a
# <pre> line is 10 px high, a <pre> shows at most 100 px, nothing inside a closed <details> is shown.
DOM = r"""
const CSS = {escape: s => s};
let SEL = null;
class N {
  constructor(type, name, text) { this.nodeType = type; this.nodeName = name; this.tagName = name; this.nodeValue = text ?? null; this.attrs = new Map(); this.childNodes = []; this.parentNode = null; this._top = 0; this._left = 0; }
  get parentElement() { return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null; }
  get classList() { return (this.getAttribute('class') || '').split(/\s+/).filter(Boolean); }
  getAttribute(n) { return this.attrs.has(n) ? this.attrs.get(n) : null; }
  hasAttribute(n) { return this.attrs.has(n); }
  setAttribute(n, v) { this.attrs.set(n, String(v)); }
  removeAttribute(n) { this.attrs.delete(n); }
  get open() { return this.hasAttribute('open'); }
  set open(v) { if (v) this.setAttribute('open', ''); else this.removeAttribute('open'); }
  append(n) { n.parentNode = this; this.childNodes.push(n); return n; }
  get textContent() { return this.nodeType === 3 ? this.nodeValue : this.childNodes.map(k => k.textContent).join(''); }
  contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
  get isConnected() { return document.body.contains(this); }
  all() { const out = []; const walk = x => { for (const k of x.childNodes) if (k.nodeType === 1) { out.push(k); walk(k); } }; walk(this); return out; }
  matches(q) { const [tag, ...cls] = q.split('.'); const c = this.classList; return (tag === '*' || this.tagName.toLowerCase() === tag) && cls.every(x => c.includes(x)); }
  querySelectorAll(q) {
    const m = q.match(/^:scope > (\w+)\[([\w-]+)\]$/);
    if (m) return this.childNodes.filter(k => k.nodeType === 1 && k.tagName.toLowerCase() === m[1] && k.hasAttribute(m[2]));
    return this.all().filter(k => k.matches(q));
  }
  querySelector(q) { return this.querySelectorAll(q)[0] || null; }
  shown() { for (let x = this.parentNode; x && x !== document.body; x = x.parentNode) if (x.tagName === 'DETAILS' && !x.open && this.tagName !== 'SUMMARY') return false; return this.isConnected; }
  get scrollHeight() { return this.tagName === 'PRE' ? this.textContent.split('\n').length * 10 : 0; }
  get clientHeight() { return !this.shown() ? 0 : this.tagName === 'PRE' ? Math.min(100, this.scrollHeight) : 20; }
  get scrollTop() { return this._top; }
  set scrollTop(v) { this._top = Math.max(0, Math.min(v, this.scrollHeight - this.clientHeight)); }
  get scrollLeft() { return this._left; }
  set scrollLeft(v) { this._left = Math.max(0, v); }
  focus() { document.activeElement = this; }
  set innerHTML(html) {
    for (const k of this.childNodes) k.parentNode = null;
    this.childNodes = [];
    if (document.activeElement && !document.activeElement.isConnected) document.activeElement = document.body;
    if (SEL && SEL.anchorNode && !document.body.contains(SEL.anchorNode)) SEL.clear();      // as a browser does
    let at = this;
    for (const t of html.match(/<\/?[^>]+>|[^<]+/g) || []) {
      if (t.startsWith('</')) at = at.parentNode;
      else if (t.startsWith('<')) {
        const [, name, rest] = t.match(/^<(\w+)(.*)>$/s);
        const el = new N(1, name.toUpperCase());
        for (const [, k, , v] of rest.matchAll(/([\w-]+)(="([^"]*)")?/g)) el.setAttribute(k, v ?? '');
        at.append(el); at = el;
      } else at.append(new N(3, '#text', t));
    }
  }
}
const document = {body: new N(1, 'BODY')};
document.activeElement = document.body;
SEL = {
  rangeCount: 0, anchorNode: null, anchorOffset: 0, focusNode: null, focusOffset: 0,
  get isCollapsed() { return !this.rangeCount || (this.anchorNode === this.focusNode && this.anchorOffset === this.focusOffset); },
  clear() { this.rangeCount = 0; this.anchorNode = this.focusNode = null; },
  setBaseAndExtent(an, ao, fn, fo) { Object.assign(this, {rangeCount: 1, anchorNode: an, anchorOffset: ao, focusNode: fn, focusOffset: fo}); },
  getRangeAt() {
    const up = n => { const out = []; for (; n; n = n.parentNode) out.push(n); return out; };
    const b = up(this.focusNode);
    return {commonAncestorContainer: up(this.anchorNode).find(n => b.includes(n))};
  },
};
const getSelection = () => SEL;
const frames = [];
const requestAnimationFrame = f => frames.push(f);
const flush = () => { while (frames.length) frames.shift()(); };
"""

TEST = r"""
const out = {};
const box = document.body.append(new N(1, 'DIV'));
// the job box's drawing: what renderJob does, with a log of n lines; more is drawn around it as the job goes on
const lines = (n, from = 0) => Array.from({length: n}, (_, i) => 'line ' + (i + from)).join('\n');
const job = (n, extra = '', from = 0) => `<div class="job"><div class="stage">Downloading ${n}</div>${extra}<details class="log"><summary><span>Show details</span></summary><pre tabindex="0">${lines(n, from)}</pre></details></div>`;
const draw = html => { if (box.dataset === html) return; const back = keepLogs(box); box.innerHTML = html; box.dataset = html; back(); flush(); };
const pre = () => box.querySelector('pre');

draw(job(30));
out.closedAtFirst = box.querySelector('details').open;
box.querySelector('details').open = true;                      // Show details
pre().scrollTop = 120;                                         // scrolled into the middle of the log
const kept = [];
for (let i = 31; i <= 40; i++) { draw(job(i, i % 2 ? '<div class="detail">File 3 of 9</div>' : '')); kept.push([box.querySelector('details').open, pre().scrollTop]); }
out.middleKept = kept;

// at the end: it follows the log as it grows
pre().scrollTop = 1e9;
out.endBefore = pre().scrollTop;
const ends = [];
for (let i = 41; i <= 45; i++) { draw(job(i)); ends.push([pre().scrollTop, pre().scrollHeight - pre().clientHeight]); }
out.follow = ends;

// scrolled away from the end again: it stays there, no longer following
pre().scrollTop = 200;
draw(job(50));
out.leftEnd = pre().scrollTop;

// sideways too
pre().scrollLeft = 33;
draw(job(51));
out.left = pre().scrollLeft;

// closed by hand: stays closed, and its log isn't scrolled
box.querySelector('details').open = false;
draw(job(52));
out.closedKept = box.querySelector('details').open;

// every <details>, not only the first: an error card's Show details drawn open and closed by hand, a page button's
// <details> (data-act) follows the drawing, the log (the last here) opened
const two = n => job(n, '<details class="log pb-details" open><summary><span>Why</span></summary><pre>why</pre></details><details class="fold"><summary data-act="fold">More</summary><p>x</p></details>');
draw(two(53));
const ds = () => box.querySelectorAll('details');
ds()[0].open = false; ds()[1].open = true; ds()[2].open = true;
draw(two(54));
out.everyDetails = ds().map(d => d.open);

// the selected text stays selected while the text before it is unchanged
draw(job(60));
box.querySelector('details').open = true;
const t = pre().childNodes[0];
SEL.setBaseAndExtent(t, 7, t, 20);
draw(job(61));
out.sel = [SEL.rangeCount, SEL.anchorNode === pre().childNodes[0], SEL.anchorOffset, SEL.focusOffset, String(SEL.anchorNode && SEL.anchorNode.nodeValue.slice(7, 20))];
// backwards (focus before anchor) too
SEL.setBaseAndExtent(pre().childNodes[0], 30, pre().childNodes[0], 12);
draw(job(62));
out.selBack = [SEL.anchorOffset, SEL.focusOffset];
// the log drawn anew (other lines): nothing is selected rather than other text
SEL.setBaseAndExtent(pre().childNodes[0], 2, pre().childNodes[0], 9);
draw(job(62, '', 500));
out.selGone = SEL.rangeCount;

// the log keeps its keyboard focus
pre().focus();
draw(job(63));
out.focus = document.activeElement === pre();

// a box with no log, and from no log to a log: nothing to keep, nothing breaks
draw('<div class="job ok"><div class="stage">Done</div></div>');
draw(job(3));
out.fresh = [box.querySelector('details').open, pre().scrollTop];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class LogKeptAcrossDrawings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = DOM + source('  function keepLogs(box) {') + TEST
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_drawn_closed_at_first(self):
        self.assertFalse(self.out['closedAtFirst'])

    def test_a_scrolled_log_stays_put_through_every_drawing(self):
        self.assertEqual(self.out['middleKept'], [[True, 120]] * 10)

    def test_at_the_end_it_follows_the_log(self):
        self.assertEqual(self.out['endBefore'], 300)
        for top, end in self.out['follow']:
            self.assertEqual(top, end)
        self.assertEqual(self.out['follow'][-1][0], 350)

    def test_scrolled_back_up_it_stops_following(self):
        self.assertEqual(self.out['leftEnd'], 200)
        self.assertEqual(self.out['left'], 33)

    def test_every_details_keeps_its_state(self):
        self.assertFalse(self.out['closedKept'])
        self.assertEqual(self.out['everyDetails'], [False, False, True])

    def test_the_selection_stays(self):
        self.assertEqual(self.out['sel'], [1, True, 7, 20, 'line 1\nline 2'])
        self.assertEqual(self.out['selBack'], [30, 12])
        self.assertEqual(self.out['selGone'], 0)

    def test_the_log_keeps_focus(self):
        self.assertTrue(self.out['focus'])

    def test_a_new_log_starts_as_drawn(self):
        self.assertEqual(self.out['fresh'], [False, 0])


class Wiring(unittest.TestCase):
    def test_the_job_box_keeps_its_logs(self):
        job = between('  function renderJob() {', '\n  }\n')
        self.assertIn('const back = keepLogs(box);', job)
        self.assertLess(job.index('const back = keepLogs(box);'), job.index('box.innerHTML = html;'))
        self.assertLess(job.index('box.innerHTML = html;'), job.index('back();'))
        self.assertNotIn("querySelector('details')?.open", job)

    def test_the_stall_callout_and_the_bar_keep_theirs(self):
        self.assertIn('const back = keepLogs(box); box.innerHTML = html; box.dataset.html = html; back();', between('  function renderStall() {', '\n  }\n'))
        self.assertIn('const back = keepLogs(pendingEl); pendingEl.innerHTML = full; pendingEl.dataset.html = full; back();',
                      between('  function pendingFallback(e) {', '\n  }\n'))
        bar = between('  function renderPendingBar() {', '\n  }\n')
        self.assertIn("back = keepLogs(pendingEl);", bar)
        self.assertLess(bar.index('pendingEl.innerHTML = full;'), bar.index('back();'))

    def test_the_log_still_scrolls_in_its_own_box(self):
        css = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'styles.css').read_text(encoding='utf-8')
        self.assertIn('details.log pre { max-height: 14rem; overflow: auto;', css)


if __name__ == '__main__':
    unittest.main()
