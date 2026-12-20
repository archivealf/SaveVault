# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's shell (lane H, ui/wardrobe/index.js and shell.css, CONTRACT.md section 6 "index.js" and 8): the
layouts by width (desktop, compact, tablet, phone), the footer's status words, the bar and footer controls (Lucia or
Jason, Undo and Redo, 3D quality with HD+ only when the assets have it, Share, Write to save and its demo wording, the
phone's tab bar and sheet grip), the Write sheet going through the Outfit editor's path only (builder slot action,
write:request, host.stageSlot), keyboard shortcuts that never fire while typing, the live region, the logical-only CSS
(Arabic mirrors), the app.js side (host.outfitSlots, the reveal on switching on, the HD+ tier read by m3dManifest only
in its known format), the new icons, and the shell's words in all 14 languages. Runs the shell in Node with a small
stand-in DOM (no browser)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
WD = UI / 'wardrobe'
INDEX = (WD / 'index.js').read_text('utf-8')
CSS = (WD / 'shell.css').read_text('utf-8')
APP = (UI / 'app.js').read_text('utf-8')
HTML = (UI / 'index.html').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((UI / 'i18n').glob('*.json'))}
NODE = shutil.which('node')
EM = '\u2014'

# the shell's words (dev_scratch/i18n/delta_158_wdx_h.py adds them in every language)
WORDS = (
    'Back to the page', 'Open the editor full screen', 'Keyboard shortcuts', 'Resize the panel', 'Wardrobe panels',
    'Try things on. Nothing changes in your save until you write it.', 'Nothing on yet. Pick clothes in Browse, or start from a look.',
    '1 piece on.', '{0} pieces on.', '{0} safe', '{0} will be added', '{0} experimental', '{0} refused', '{0} not checked yet',
    'Loading {0} of {1}', 'HD {0} of {1}', 'Write to save', 'Write to a save (in the app)', 'Write', 'Highest (HD+)',
    'Writing needs the Save Garage app',
    'The demo can’t change a save. Everything else works here: dress Lucia and Jason, share the look as a code and take photos.',
    'Download Save Garage', 'Keep exploring', 'Open a save first',
    'Pick one of your saves, then come back here to put this outfit into one of its outfit slots.', 'Nothing to write yet',
    'Put something on first. Pick clothes in Browse, or start from a look.', 'Write this outfit to your save', 'Reading the outfit slots…',
    'Comes on', 'Comes off', 'Worn differently', 'This is the outfit as it is in your save.',
    'This save has no outfit slot the editor can write to.', 'Some pieces can’t be written. Take off the ones marked refused first.',
    'Experimental pieces are in this outfit. The game may not show them.',
    'This puts the outfit in your edits, as the Outfit editor does. Nothing is written until you press Save edits to this save.',
    'Add to my edits', 'Saved outfits is changing this slot. Pick another one, or undo it there first.', 'This slot is free.',
    'This replaces the outfit in this slot.', 'It’s in outfit {0} now. Press Save edits to this save to write it.',
    'Writing needs the Save Garage app.', 'Pick an outfit slot first.', 'The outfit didn’t reach your edits. Try again.',
    'The outfit couldn’t go into your edits. The Outfit editor shows why.', 'Anywhere in the editor', 'On the 3D view', 'In Browse',
    'Search the clothes', 'Show the keyboard shortcuts', 'Close a panel, a drawer or Photo mode', 'Turn the character', 'Zoom in or out',
    'Camera presets', 'Reset the camera', 'Move between tiles', 'Put it on', 'Preview it on the model', 'Add to or remove from favourites',
    'Dressing Lucia.', 'Dressing Jason.', 'Panel lowered.', 'Panel at half height.', 'Panel raised to full height.',
    'The 3D view stopped and switched to Simple quality.', 'Part of the editor had a problem. The rest still works.')
# words the page had already (their translations are reused)
OLD_WORDS = ('Looks', 'Browse', 'Wearing', 'Lucia or Jason', 'Undo', 'Redo', '3D quality', 'Share', 'Close', 'Cancel', 'Outfit slot',
             'Outfit {0}', 'Empty', 'Simple', 'Normal', 'High', '3D view')


def node(script):
    r = nodescript.run([NODE, '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
    if r.returncode != 0 or 'did not close' in r.stderr:      # a module's dispose failing is a failure too
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


# a tiny stand-in DOM, enough for the shell: elements parsed from the shell's HTML by data attributes only (the shell
# finds everything by [data-wdx-*] selectors), events by delegation on the root
FAKE_DOM = r'''
class El {
  constructor(tag, attrs = {}, parent = null) { this.tagName = tag.toUpperCase(); this.attrs = attrs; this.parentNode = parent; this.children = []; this.dataset = {};
    this.listeners = {}; this.style = {setProperty() {}, removeProperty() {}}; this.hidden = 'hidden' in attrs; this.disabled = 'disabled' in attrs; this._text = '';
    this.classList = {set: new Set((attrs.class || '').split(/\s+/).filter(Boolean)), add: c => this.classList.set.add(c), remove: c => this.classList.set.delete(c),
      contains: c => this.classList.set.has(c), toggle: (c, on) => (on ?? !this.classList.set.has(c)) ? this.classList.set.add(c) : this.classList.set.delete(c)};
    for (const [k, v] of Object.entries(attrs)) if (k.startsWith('data-')) this.dataset[k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = v; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  set textContent(t) { this._text = String(t); this.children = []; }
  get value() { if (this.tagName === 'SELECT') { const o = this.children.find(c => 'selected' in c.attrs) || this.children[0]; return o?.attrs.value ?? ''; } return this.attrs.value ?? ''; }
  set value(v) { this.attrs.value = v; }
  get open() { return 'open' in this.attrs; }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k.startsWith('data-')) this.dataset[k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; } removeAttribute(k) { delete this.attrs[k]; } hasAttribute(k) { return k in this.attrs; }
  set innerHTML(h) { this.children = []; parse(String(h), this); } get innerHTML() { return this.children.length ? 'x' : ''; }
  insertAdjacentHTML(_, h) { parse(String(h), this); }
  *all() { for (const c of this.children) { yield c; yield* c.all(); } }
  matches(sel) { return sel.split(',').some(s => one(this, s.trim())); }
  closest(sel) { for (let e = this; e; e = e.parentNode) if (e.matches && e.matches(sel)) return e; return null; }
  querySelector(sel) { for (const e of this.all()) if (e.matches(sel)) return e; return null; }
  querySelectorAll(sel) { return [...this.all()].filter(e => e.matches(sel)); }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); } removeEventListener(t, f) { this.listeners[t] = (this.listeners[t] || []).filter(x => x !== f); }
  focus() { globalThis.__focus = this; } showModal() { this.attrs.open = ''; } close() { delete this.attrs.open; }
  remove() { if (this.parentNode) this.parentNode.children = this.parentNode.children.filter(c => c !== this); this.parentNode = null; }
  append(...els) { for (const e of els) { e.parentNode = this; this.children.push(e); } }
  get offsetParent() { return this.parentNode; } getBoundingClientRect() { return {height: 300}; }
}
function one(el, s) {
  const m = /^([a-z0-9]+)?((?:\[[^\]]+\]|\.[a-z0-9-]+|:not\([^)]*\))*)$/i.exec(s); if (!m) return false;
  if (m[1] && el.tagName !== m[1].toUpperCase()) return false;
  for (const part of m[2].match(/\[[^\]]+\]|\.[a-z0-9-]+|:not\([^)]*\)/gi) || []) {
    if (part.startsWith('.')) { if (!el.classList.contains(part.slice(1))) return false; continue; }
    if (part.startsWith(':not(')) { if (one(el, part.slice(5, -1))) return false; continue; }
    const a = /^\[([a-z0-9-]+)(?:="([^"]*)")?\]$/i.exec(part); if (!a) return false;
    if (!(a[1] in el.attrs) && !(a[1].startsWith('data-') && el.dataset[a[1].slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] !== undefined)) return false;
    if (a[2] !== undefined) { const v = a[1].startsWith('data-') ? el.dataset[a[1].slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] : el.attrs[a[1]]; if (v !== a[2]) return false; }
  }
  return true;
}
const VOID = new Set(['input', 'img', 'br', 'hr', 'use', 'link', 'meta']);
function parse(h, root) {
  let cur = root;
  const re = /<\/?([a-z0-9]+)((?:\s+[a-z0-9:-]+(?:="[^"]*")?)*)\s*\/?>|([^<]+)/gi;
  for (let m; (m = re.exec(h));) {
    if (m[3]) { if (m[3].trim()) cur._text += m[3]; continue; }
    if (m[0].startsWith('</')) { cur = cur.parentNode || root; continue; }
    const attrs = {}; for (const a of m[2].matchAll(/([a-z0-9:-]+)(?:="([^"]*)")?/gi)) attrs[a[1]] = a[2] ?? '';
    const el = new El(m[1], attrs, cur); cur.children.push(el);
    if (!VOID.has(m[1].toLowerCase()) && !m[0].endsWith('/>')) cur = el;
  }
}
function fire(root, type, target, extra = {}) {
  const e = {type, target, key: '', ctrlKey: false, shiftKey: false, metaKey: false, altKey: false, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...extra};
  for (const f of root.listeners[type] || []) f(e);
  return e;
}
const mem = new Map();
globalThis.localStorage = {getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v))};
globalThis.sessionStorage = {getItem: k => mem.get('s:' + k) ?? null, setItem: (k, v) => mem.set('s:' + k, String(v))};
'''


class Pure(unittest.TestCase):
    @unittest.skipUnless(NODE, 'Node.js is not installed')
    def test_layouts_and_status_words(self):
        out = node('''
const I = await import(%s);
console.log(JSON.stringify({w: [390, 699, 700, 1023, 1024, 1279, 1280, 2560].map(I.layoutFor), sheets: I.SHEETS,
  counts: I.statusCounts({pieces: [{id: 'a'}, {id: 'b'}, {id: 'c'}, {id: 'd'}]}, {pieces: {a: 'safe', b: 'refused', c: 'safe'}}),
  none: I.statusCounts({pieces: []}, null), q: I.QUALITY_CHOICES.map(x => x[0]), keys: I.SHORTCUTS.map(x => x[0])}));''' % json.dumps((WD / 'index.js').as_uri()))
        self.assertEqual(out['w'], ['phone', 'phone', 'tablet', 'tablet', 'compact', 'compact', 'desktop', 'desktop'])
        self.assertEqual(out['sheets'], ['peek', 'half', 'full'])
        self.assertEqual(out['counts'], [['refused', 1], ['safe', 2], ['unknown', 1]], 'refused first, every piece counted once')
        self.assertEqual(out['none'], [])
        self.assertEqual(out['q'], ['simple', 'web', 'hd', 'hdp'])
        self.assertIn('Ctrl+Z', out['keys'])
        self.assertIn('/', out['keys'])
        self.assertIn('?', out['keys'])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Shell(unittest.TestCase):
    def run_shell(self, body, demo=False, file='SAVE1'):
        return node(FAKE_DOM + '''
globalThis.window = {innerWidth: 1280, innerHeight: 900, addEventListener() {}};
const I = await import(%s);
const toasts = [], staged = [];
const SLOTS = [{slot: '00001001', number: 1, listed: true, name: '', empty: false, pieces: 4, free: false, edited: false, staged: null},
  {slot: '00001002', number: 2, listed: true, name: 'Beach day', empty: true, pieces: 0, free: true, edited: false, staged: null},
  {slot: '00001003', number: 3, listed: true, name: '', empty: true, pieces: 0, free: true, edited: false, staged: 'replace'}];
const host = {contract: 1, demo: %s, file: () => %s, who: () => 'lucia', T: s => s, quality: () => 'web', setQuality(q) { host.q = q; },
  models3d: () => (host.hdp ? {manifest: {hdplus: {format: 'save-garage-hdplus/1'}}} : {manifest: {}}),
  toast: (t, k) => toasts.push([t, k]), outfitSlots: () => SLOTS, editorDraft: () => ({slots: {}}),
  // the engine as the real builder (lane E) reads it: the save's outfits, a check with no problem, no other call
  outfitEditor: async () => (host.file() ? {characters: [{key: 'lucia', current: {slot: '00001009', kits: []}, labels: [], states: [], shown: {},
    owned: [], untested: [], modelStates: {}, guessStates: {}, slots: SLOTS.map(x => ({slot: x.slot, empty: x.empty, kits: [], label: '00000000', flag: 0}))}]} : null),
  api: async (p, body) => { calls.push(p); if (p.startsWith('/api/outfit-editor/check')) return {problems: {}, pieces: {}}; throw Object.assign(new Error('no'), {code: 'not_here'}); },
  stageSlot: (w, s, t, o) => staged.push([w, s, t, o])};
const calls = [];
const root = new El('div');
const h = await I.mount(root, host);
const {ctx} = h, q = s => root.querySelector(s), sleep = ms => new Promise(r => setTimeout(r, ms));
const out = {};
%s
I.unmount();
out.after = root.children.length;
console.log(JSON.stringify(out));''' % (json.dumps((WD / 'index.js').as_uri()), json.dumps(demo), json.dumps(file), body))

    def test_mount_draws_every_region_and_the_bar(self):
        out = self.run_shell('''
out.regions = root.querySelectorAll('[data-wdx-region]').map(e => e.dataset.wdxRegion);
out.layout = q('[data-wdx-shell]').dataset.wdxLayout;
out.who = q('[data-wdx-who][aria-pressed="true"]').dataset.wdxWho;
out.undo = q('[data-wdx-undo]').disabled;
out.status = q('[data-wdx-status]').textContent;
out.quality = q('[data-wdx-quality]').children.map(o => o.attrs.value);
host.hdp = true; I.update();
out.qualityHdp = q('[data-wdx-quality]').children.map(o => o.attrs.value);
fire(root, 'click', q('[data-wdx-who="jason"]')); await sleep(80);
out.exports = [typeof ctx.exports.viewer.AUTO_FRAME, Array.isArray(ctx.exports.data.CATEGORIES), Object.isFrozen(ctx.exports)];
out.who2 = ctx.store.get().who; out.tube = q('[data-wdx-shell]').dataset.wdxWhoNow; out.live = q('[data-wdx-region="live"]').textContent;
''')
        self.assertEqual(sorted(out['regions']), sorted(['bar', 'looks', 'stage', 'browse', 'wearing', 'footer', 'overlay', 'live']))
        self.assertEqual(out['layout'], 'desktop')
        self.assertEqual(out['who'], 'lucia')
        self.assertTrue(out['undo'])
        self.assertEqual(out['status'], 'Try things on. Nothing changes in your save until you write it.')
        self.assertEqual(out['quality'], ['simple', 'web', 'hd'], 'no HD+ without the tier')
        self.assertEqual(out['qualityHdp'], ['simple', 'web', 'hd', 'hdp'])
        self.assertEqual([out['who2'], out['tube'], out['live']], ['jason', 'jason', 'Dressing Jason.'])
        self.assertEqual(out['after'], 0)
        self.assertEqual(out['exports'], ['object', True, True])

    def test_footer_counts_undo_and_keys(self):
        out = self.run_shell('''
ctx.bus.emit('item:try', {id: '0008a1ae', who: 'lucia'}); ctx.bus.emit('item:try', {id: '11111111', who: 'lucia'});
ctx.bus.emit('check:result', {who: 'lucia', pieces: {'0008a1ae': 'safe', '11111111': 'experimental'}, blocking: []});
out.status = q('[data-wdx-status]').textContent;
out.counts = q('[data-wdx-counts]').children.map(li => li.textContent);
out.undoOn = !q('[data-wdx-undo]').disabled;
fire(root, 'keydown', q('[data-wdx-stage]') || q('[data-wdx-region="stage"]'), {key: 'z', ctrlKey: true});
out.afterUndo = ctx.store.outfit().pieces.length;
const box = new El('input', {type: 'search'}, q('[data-wdx-region="browse"]'));
fire(root, 'keydown', box, {key: 'y', ctrlKey: true});
out.typing = ctx.store.outfit().pieces.length;
fire(root, 'keydown', q('[data-wdx-region="stage"]'), {key: 'y', ctrlKey: true});
out.afterRedo = ctx.store.outfit().pieces.length;
fire(root, 'keydown', q('[data-wdx-region="stage"]'), {key: '?'});
out.keysOpen = q('[data-wdx-keys-dlg]').open;
ctx.bus.emit('viewer:progress', {loaded: 2, total: 2, hd: {done: 1, total: 3}});
out.load = q('[data-wdx-load-t]').textContent;
ctx.bus.emit('toast', {text: 'Took off the jacket.', kind: 'info', undo: true});
out.snack = !q('[data-wdx-snack]').hidden;
fire(root, 'click', q('[data-wdx-snack-undo]'));
out.snackUndo = ctx.store.outfit().pieces.length;
ctx.bus.emit('toast', {text: 'Hello.'});
out.toasts = toasts;
''')
        self.assertEqual(out['status'], '2 pieces on.')
        self.assertEqual(out['counts'], ['1 experimental', '1 safe'])
        self.assertTrue(out['undoOn'])
        self.assertEqual(out['afterUndo'], 1)
        self.assertEqual(out['typing'], 1, 'no shortcut while typing in a text box')
        self.assertEqual(out['afterRedo'], 2)
        self.assertTrue(out['keysOpen'])
        self.assertEqual(out['load'], 'HD 1 of 3')
        self.assertTrue(out['snack'])
        self.assertEqual(out['snackUndo'], 1)
        self.assertEqual(out['toasts'], [['Hello.', 'info']])

    def test_write_goes_through_the_outfit_editor_path(self):
        out = self.run_shell('''
ctx.bus.emit('item:try', {id: '0008a1ae', who: 'lucia'});
fire(root, 'click', q('[data-wdx-write]')); await sleep(30);
const dlg = q('[data-wdx-write-dlg]');
out.open = dlg.open; out.slot = dlg.querySelector('[data-wdx-slot]').children.map(o => [o.attrs.value, 'selected' in o.attrs]);
out.go = !dlg.querySelector('[data-wdx-write-go]').disabled;
fire(root, 'click', dlg.querySelector('[data-wdx-write-go]')); await sleep(60);
out.staged = staged; out.draftSlot = ctx.store.outfit().slot; out.toasts = toasts; out.closed = !dlg.open; out.calls = calls;
''')
        self.assertTrue(out['open'])
        self.assertEqual([v for v, sel in out['slot'] if sel], ['00001002'], 'the first free slot')
        self.assertTrue(out['go'])
        self.assertEqual(len(out['staged']), 1, 'host.stageSlot once, through the builder')
        who, slot, target, opts = out['staged'][0]
        self.assertEqual([who, slot], ['lucia', '00001002'])
        self.assertEqual([k[0] for k in target['kits']], ['0008a1ae'], "the builder's target (it picks the state and label)")
        self.assertEqual(set(opts), {'allowUntested', 'acknowledgeUnverified'})
        self.assertIn('/api/outfit-editor/check', out['calls'], "the builder checks with the engine before it stages")
        self.assertEqual(out['draftSlot'], '00001002')
        self.assertEqual(out['toasts'], [['It’s in outfit 2 now. Press Save edits to this save to write it.', 'ok']])
        self.assertTrue(out['closed'])

    def test_write_in_the_demo_and_without_a_save(self):
        demo = self.run_shell('''
fire(root, 'click', q('[data-wdx-write]')); await sleep(20);
out.label = q('[data-wdx-write-t]').textContent; out.h = q('[id="wdx-write-h"]').textContent;
out.link = q('[data-wdx-write-dlg]').querySelector('a').attrs.href; out.staged = staged; out.writes = calls.filter(p => p.includes('check'));''', demo=True)
        self.assertEqual(demo['label'], 'Write to a save (in the app)')
        self.assertEqual(demo['h'], 'Writing needs the Save Garage app')
        self.assertEqual(demo['link'], '/download')
        self.assertEqual(demo['staged'], [])
        self.assertEqual(demo['writes'], [], 'no engine check in the demo')
        none = self.run_shell('''
fire(root, 'click', q('[data-wdx-write]')); await sleep(20);
out.h = q('[id="wdx-write-h"]').textContent; out.aria = q('[data-wdx-write]').attrs['aria-disabled'];''', file='')
        self.assertEqual(none, {'h': 'Open a save first', 'aria': 'true', 'after': 0})

    def test_phone_sheet_and_tabs(self):
        out = self.run_shell('''
window.innerWidth = 390; for (const f of []) f();
''')
        self.assertEqual(out['after'], 0)
        out = node(FAKE_DOM + '''
globalThis.window = {innerWidth: 390, innerHeight: 844, addEventListener() {}};
const I = await import(%s);
const root = new El('div');
await I.mount(root, {who: () => 'lucia', file: () => '', T: s => s, models3d: () => null});
const q = s => root.querySelector(s), sh = q('[data-wdx-shell]'), out = {};
out.layout = sh.dataset.wdxLayout; out.full = sh.dataset.wdxFull; out.rail = sh.dataset.wdxRail;
fire(root, 'click', q('[data-wdx-full-off]')); out.inline = sh.dataset.wdxFull;
fire(root, 'click', q('[data-wdx-tab="looks"]')); out.tab = [sh.dataset.wdxFull, sh.dataset.wdxPanel];
fire(root, 'click', q('[data-wdx-grip]')); out.grip = sh.dataset.wdxSheet;
fire(root, 'keydown', q('[data-wdx-grip]'), {key: 'ArrowDown'}); out.down = sh.dataset.wdxSheet;
fire(root, 'keydown', q('[data-wdx-region="stage"]'), {key: 'Escape'}); out.esc = sh.dataset.wdxSheet;
out.inert = [q('[data-wdx-panel-of="browse"]').inert, q('[data-wdx-panel-of="looks"]').inert];
I.unmount();
console.log(JSON.stringify(out));''' % json.dumps((WD / 'index.js').as_uri()))
        self.assertEqual([out['layout'], out['full'], out['rail']], ['phone', 'true', 'closed'])
        self.assertEqual(out['inline'], 'false')
        self.assertEqual(out['tab'], ['true', 'looks'], 'a tab opens the sheet full screen')
        self.assertEqual(out['grip'], 'full')
        self.assertEqual(out['down'], 'half')
        self.assertEqual(out['esc'], 'half')
        self.assertEqual(out['inert'], [True, False], 'the other panel is out of the tab order')


class Css(unittest.TestCase):
    def test_logical_properties_only(self):
        self.assertNotRegex(CSS, r'(?<![-\w])(left|right|margin-left|margin-right|padding-left|padding-right|border-left|border-right|width|height)\s*:')
        self.assertNotRegex(CSS, r'text-align:\s*(left|right)')
        self.assertNotIn(EM, CSS)
        for sel in re.findall(r'(?m)^([^@/{}\s][^{]*)\{', CSS):
            for part in sel.split(','):
                part = part.strip()
                if part.startswith(('from', 'to', ':root')):
                    continue
                self.assertTrue(part.startswith(('.wdx', '[dir="rtl"] .wdx')), part)

    def test_layouts_reduced_motion_and_mirroring(self):
        for layout in ('tablet', 'phone'):
            self.assertIn(f'[data-wdx-layout="{layout}"]', CSS)
        self.assertIn('[data-wdx-full="true"]', CSS)
        self.assertIn('[data-wdx-photo="true"]', CSS)
        self.assertIn('prefers-reduced-motion: reduce', CSS)
        self.assertIn('[dir="rtl"] .wdx .wdx-flip { transform: scaleX(-1); }', CSS)
        self.assertIn('[dir="rtl"] .wdx-shell { --wdx-dir: -1; }', CSS)
        self.assertIn('position: sticky; inset-block-end: 0', CSS, 'the footer sticks')
        self.assertIn('html:has(.wdx-shell[data-wdx-full="true"]) { overflow: hidden; }', (UI / 'styles.css').read_text('utf-8'))

    def test_icons(self):
        for i in ('undo', 'redo', 'keyboard', 'panel', 'flask', 'share', 'cube'):
            self.assertIn(f'<symbol id="i-{i}" ', HTML)
        for i in set(re.findall(r"icon\('([a-z-]+)'", INDEX)):
            self.assertIn(f'<symbol id="i-{i}" ', HTML, i)


class App(unittest.TestCase):
    def test_host_outfit_slots_and_reveal(self):
        body = cut(APP, '  function nw3Host() {', '\n  }\n')
        self.assertIn('outfitSlots: who => {', body)
        self.assertIn('free: oeFree(f, who, c, sl)', body)
        self.assertIn("staged: oeStaged(f, who, sl.slot)?.by || null", body)
        self.assertIn('NW3.reveal = el.checked;', APP)
        self.assertIn("NW3.inst = inst; nw3Reveal();", APP)
        self.assertIn("card?.scrollIntoView({block: 'start'", cut(APP, '  function nw3Reveal() {', '\n  }\n'))

    @unittest.skipUnless(NODE, 'Node.js is not installed')
    def test_hdplus_tier_read_only_in_its_format(self):
        fn = cut(APP, '  async function m3dManifest(base)', '  // the 3D quality (ui/quality3d.js')
        consts = ''.join(re.search(r'(  const %s = [^\n]+\n)' % n, APP).group(1) for n in ('M3D_FILE', 'M3D_HEX'))
        out = node('''
%s
let G3D_MOD_SYNC = null, GN3_SYNC = null, J = null;
const m3dFetchJson = async url => (url.endsWith('/manifest.json') && !url.includes('thumbs') && !url.includes('carpics') ? JSON.parse(J) : null);
const g3dModule = async () => ({readGarage: () => ({}), readCargo: () => ({})}), gn3Module = async () => ({}), gaCarpics = () => null;
const m3dErr = k => new Error(k);
%s
const man = fmt => ({format: 'save-garage-web3d/1', ...(fmt ? {hdplus: {format: fmt, totals: {garments: 1}}} : {}),
  characters: {lucia: {base: {file: 'characters/lucia/base.glb', bytes: 9, hd: {file: 'hd/characters/lucia/base.glb', bytes: 99}, hdp: {file: 'hdp/characters/lucia/base.glb', bytes: 999}},
    hair: {file: 'characters/lucia/base_hair.glb', bytes: 8, hdp: {file: 'hdp/characters/lucia/hair.glb', bytes: 80, face: {file: 'hdp/characters/lucia/face_hair.glb', bytes: 40}}}}},
  garments: [{character: 'lucia', item_id: '0008a1ae', slot: 'top', file: 'g/a.glb', bytes: 5, hdp: {file: 'hdp/g/a.glb', bytes: 50}}],
  garments_by_item: {'lucia:0008a1ae': [0]}});
const base = 'https://assets.example/a/';
J = JSON.stringify(man('save-garage-hdplus/1')); const on = await m3dManifest(base);
J = JSON.stringify(man('save-garage-hdplus/2')); const later = await m3dManifest(base);
J = JSON.stringify(man(null)); const off = await m3dManifest(base);
console.log(JSON.stringify({on: [on.hdplus, on.chars.lucia.base.hdp?.url, on.items.lucia['0008a1ae'].src.hdp?.url, on.chars.lucia.base.hd.url],
  hair: [on.chars.lucia.hair.hdp?.url, on.chars.lucia.hair.hdpFace?.url, on.chars.lucia.hair.hdpFace?.size, 'hdpFace' in on.chars.lucia.base, 'hdpFace' in off.chars.lucia.hair],
  later: [later.hdplus, 'hdp' in later.chars.lucia.base, 'hdp' in later.items.lucia['0008a1ae'].src], off: [off.hdplus, 'hdp' in off.items.lucia['0008a1ae'].src]}));''' % (consts, fn))
        self.assertEqual(out['on'], [{'format': 'save-garage-hdplus/1', 'totals': {'garments': 1}}, 'https://assets.example/a/hdp/characters/lucia/base.glb',
                                     'https://assets.example/a/hdp/g/a.glb', 'https://assets.example/a/hd/characters/lucia/base.glb'])
        # the HD+ hair is a scalp file and a face file (brows, lashes): both are kept, so the scalp never sits over the web
        # tier's face hair
        self.assertEqual(out['hair'], ['https://assets.example/a/hdp/characters/lucia/hair.glb', 'https://assets.example/a/hdp/characters/lucia/face_hair.glb',
                                       40, False, False])
        self.assertEqual(out['later'], [None, False, False], 'an unknown HD+ format is never read')
        self.assertEqual(out['off'], [None, False])


class Search(unittest.TestCase):
    @unittest.skipUnless(NODE, 'Node.js is not installed')
    def test_fold_keeps_words_whole(self):
        """ui/garmentsearch.js (shared; lane D's report): a combining mark NFKD splits off (an Arabic hamza, a Japanese
        voiced mark) goes, instead of becoming a space inside the word"""
        out = nodescript.run([NODE, '-e', '''
const src = require('fs').readFileSync(%s, 'utf8'); globalThis.window = {}; new Function(src)();
console.log(JSON.stringify(['قبعة أنيقة', 'سؤال', 'ガウン', 'Café'].map(window.SGSearch.fold)));''' % json.dumps(str(UI / 'garmentsearch.js'))],
                             capture_output=True, text=True, timeout=60, check=True).stdout
        self.assertEqual(json.loads(out), ['قبعة انيقة', 'سوال', 'カウン', 'cafe'])


class Words(unittest.TestCase):
    def test_in_the_shell(self):
        for w in WORDS + OLD_WORDS:
            probe = w.replace('{0}', '').replace('{1}', '')
            self.assertTrue(w in INDEX or all(p in INDEX for p in probe.split()) , w)

    def test_all_languages(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for w in WORDS + OLD_WORDS:
                with self.subTest(code=code, text=w[:40]):
                    v = d.get(w)
                    self.assertTrue(v, 'missing')
                    self.assertNotIn(EM, v)
                    self.assertEqual(sorted(re.findall(r'\{\d\}', w)), sorted(re.findall(r'\{\d\}', v)))

    def test_no_em_dash(self):
        for f in ('index.js', 'bus.js', 'shell.css', 'CONTRACT.md'):
            self.assertNotIn(EM, (WD / f).read_text('utf-8'), f)


if __name__ == '__main__':
    unittest.main()
