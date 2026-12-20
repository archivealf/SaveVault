"""Load the file myself on the Xbox cloud steps, 1.57.0 (GitHub #209 and #285, abxenq).

On some Windows networks the key file download fails (curl exit 35, CRYPT_E_NO_REVOCATION_CHECK; a broken proxy), and
the Xbox steps only offered "Download the key file" and "Download format keys and open editor", so Xbox players were
stuck: the manual way, Load the file myself, was only in the "Open a save on this computer" fold-out. Now:
- wherever the Xbox steps ask for the key file (Operations, Edit, Open a save from this computer), Load the file myself
  sits next to the download, drawn by the fold-out's own picker (ui/app.js keysPicker, through the bridge);
- the file goes to the same route the fold-out uses (/api/xbox/keys, ui/app.js keysSend);
- a failed key download, whatever the error (the revocation check, a proxy, GitHub's answer, a timeout), gets the way
  round it under its card: the short how-to and the picker (ui/app.js keysManual), with the fold-out's own link.

The Xbox flow runs under Node with a fake bridge whose picker and how-to are ui/app.js's own functions."""
import json
from pathlib import Path
import re
import shutil
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
XB = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
KEYS_REPO = 'https://github.com/alfizari/GTA-6-Save-decrypt'
NEW = ('In your browser, open the GitHub page below and download gta6_save_tool.py.',
       'Choose Load the file myself, then choose gta6_save_tool.py.',
       'The window to choose the file can open behind Save Garage. If nothing happens, look for it on the taskbar.',
       'The window to choose the file can open behind Save Garage.',
       'If nothing happens, look for it on the taskbar.')


def between(src, a, b):
    i = src.index(a)
    return src[i:src.index(b, i)]


# ui/app.js's key file helpers (keysLink, keysPicker, keysManual), as the bridge hands them to the Xbox flow
HELPERS = between(JS, '  // where the key file comes from: alfizari', '  function keysBody() {')

SCRIPT = r"""
const handlers = {};
globalThis.window = {SGPlatformChoice: {getPlatform: () => 'xbox'}, confirm: () => true,
  SGProblem: {card: (e, o) => `<section class="pb-card" data-code="${e.code}" data-detail="${e.detail || ''}"></section>`}};
globalThis.document = {addEventListener: (k, f) => { handlers[k] = f; }, documentElement: {lang: 'en'}};
const ic = (n, x) => `<svg data-i="${n}"></svg>`;
const KEYS_REPO = %(repo)s;
%(helpers)s
%(xb)s
const F = window.SGXboxFlow;
const sleep = ms => new Promise(r => setTimeout(r, ms));
let keysOn = false, answers = {}, loaded = [], requests = [];
const cloud = () => ({connected: true, batch: 'b1', saves: [{container: 'c1', slot: 'SARC0001', title: 'Buck Me'}], keys: keysOn});
let job = {};
const bridge = {
  refresh() {},
  errText: c => 'page text of ' + c,
  keysPicker: off => keysPicker(off, 'data-xbox-keys-file', ''),
  keysManual: off => keysManual(off, 'data-xbox-keys-file', ''),
  loadKeys: async file => { loaded.push(file.name); if (answers.load) throw answers.load; keysOn = true; return {keys: true}; },
  request: async (path, body) => {
    requests.push(path);
    if (path === '/api/state') return {xboxCloud: cloud(), job};
    if (path === '/api/platform/inspect?name=s.zip') return {supported: true, id: 'u1', fileName: 's.zip', saves: [{id: 0, supported: true, slot: 'SARC0002'}]};
    const a = answers[path];
    if (a instanceof Error || (a && a.code)) throw a;
    return a || {};
  }};
F.bind(bridge);
handlers.change({target: {id: '', matches: s => s === '[data-xbox-ack]', checked: true}});      // the acknowledgement tick
const err = (code, detail) => Object.assign(new Error(code), {code, detail});
const show = step => { F.update({xboxCloud: cloud(), job}); if (step) F.go(step);
  const main = {dataset: {}, innerHTML: '', querySelector: () => null}; F.renderInto(main); return main.innerHTML; };
const render = () => { const main = {dataset: {}, innerHTML: '', querySelector: () => null}; F.update({xboxCloud: cloud(), job}); F.renderInto(main); return main.innerHTML; };
const click = action => handlers.click({target: {closest: s => s.includes('data-xbox-action') ? {dataset: {xboxAction: action}, disabled: false} : null},
  preventDefault() {}, stopImmediatePropagation() {}});
const pick = name => handlers.change({target: {id: '', matches: s => s === '[data-xbox-keys-file]', files: [{name, size: 10}], value: 'x'}});
(async () => {
  const out = {};
  out.ops = show('operations');
  out.edit = show('edit');
  // Open a save from this computer, with a save chosen: its key file download and the picker
  show('operations');
  handlers.change({target: {id: 'xbox-place-file', matches: () => false, files: [{name: 's.zip', size: 5}]}});
  await sleep(20);
  out.place = render();
  keysOn = true;
  out.opsKeys = show('operations'); out.editKeys = render();
  keysOn = false;
  // failures of the key download, whatever the error
  const failWith = async (action, e) => { answers['/api/xbox/keys'] = e; answers['/api/xbox-cloud/editor'] = e; click(action); await sleep(20); return render(); };
  F.go('operations');
  out.keysTls = await failWith('keys', err('tls_revocation_check', 'curl exit 35: CRYPT_E_NO_REVOCATION_CHECK'));
  out.keysProxy = await failWith('keys', err('xbox_keys_download', 'curl: (56) CONNECT tunnel failed, response 407'));
  out.keysTimeout = await failWith('keys', new Error('The operation was aborted due to timeout'));
  // Download format keys and open editor: the editor job ends with the key file download's error
  answers['/api/xbox/keys'] = undefined; answers['/api/xbox-cloud/editor'] = {job: 'j1'};
  job = {id: 'j1', kind: 'xbox-editor', status: 'error', error: {code: 'tls_revocation_check', detail: 'curl exit 35'}, log: []};
  F.go('edit');                                   // the Edit step opens the editor only with the key file set up
  click('editor'); await sleep(400);
  out.editorTls = render();
  // the same job seen again later (the page came back, nothing failed here): still the way round it
  F.go('edit'); out.editorJobOnly = render();
  // something else failed: no key file how-to
  answers['/api/xbox-cloud/signin'] = err('xbox_signed_out'); job = {};
  F.go('signin'); click('signin'); await sleep(20);
  out.other = render();
  // Load the file myself: the wrong file, then the right one
  F.go('operations'); answers.load = err('xbox_keys_unknown', 'no values');
  pick('readme.txt'); await sleep(20);
  out.wrong = render();
  answers.load = null;
  job = {id: 'j1', kind: 'xbox-editor', status: 'error', error: {code: 'xbox_keys_download', detail: 'x'}, log: []};
  pick('gta6_save_tool.py'); await sleep(20);
  out.right = render();
  // on the Edit step the editor opens once the key file is set up
  keysOn = false; job = {}; show('edit'); await sleep(20); requests = []; answers['/api/xbox-cloud/editor'] = {opened: true};
  pick('gta6_save_tool.py'); await sleep(20);
  out.editOpens = requests.slice();
  out.loaded = loaded;
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class XboxSteps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = SCRIPT % {'repo': json.dumps(KEYS_REPO), 'helpers': HELPERS, 'xb': XB}
        out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr[-3000:])
        cls.out = json.loads(out.stdout)

    PICKER = '<input type="file" data-xbox-keys-file'

    def row_with(self, html, needle):
        """The button row holding needle."""
        rows = re.findall(r'<div class="row">(.*?)</div>', html, re.S)
        return next((r for r in rows if needle in r), '')

    def test_load_the_file_myself_next_to_each_key_download(self):
        for k, download in (('ops', 'Download format keys and open editor'), ('edit', 'Download format keys and open editor'),
                            ('place', 'Download the key file')):
            row = self.row_with(self.out[k], download)
            self.assertTrue(row, k)
            self.assertIn('Load the file myself', row, k)
            self.assertIn(self.PICKER, row, k)
            self.assertNotIn('data-keys-manual', self.out[k], k)    # the how-to waits for a failed download

    def test_no_picker_once_the_key_file_is_set_up(self):
        for k in ('opsKeys', 'editKeys'):
            self.assertIn('Open editor', self.out[k])
            self.assertNotIn(self.PICKER, self.out[k], k)

    def test_any_failed_key_download_points_to_load_the_file_myself(self):
        for k, code in (('keysTls', 'tls_revocation_check'), ('keysProxy', 'xbox_keys_download'),
                        ('keysTimeout', 'xbox_cloud_failed'), ('editorTls', 'tls_revocation_check'),
                        ('editorJobOnly', 'tls_revocation_check'), ('wrong', 'xbox_keys_unknown')):
            html = self.out[k]
            self.assertIn(f'data-code="{code}"', html, k)
            card = html.index('class="pb-card"')
            manual = html.find('data-keys-manual')
            self.assertGreater(manual, card, k)                      # under the card
            how = html[manual:]
            for text in ('<h3>Load the file myself</h3>', NEW[0], NEW[1], NEW[2],
                         'Nothing in the file is run, and only the values are kept.', self.PICKER):
                self.assertIn(text, how, (k, text))
            # the fold-out's own link: the same text and source, and no other link
            self.assertEqual(re.findall(r'href="([^"]+)"', how), [KEYS_REPO], k)
            self.assertIn('alfizari/GTA-6-Save-decrypt', how)
        self.assertIn('CONNECT tunnel failed', self.out['keysProxy'])  # the exact error stays under Show details

    def test_other_failures_have_no_key_file_how_to(self):
        self.assertIn('data-code="xbox_signed_out"', self.out['other'])
        self.assertNotIn('data-keys-manual', self.out['other'])

    def test_the_file_goes_through_the_pages_own_route(self):
        self.assertEqual(self.out['loaded'], ['readme.txt', 'gta6_save_tool.py', 'gta6_save_tool.py'])
        right = self.out['right']
        self.assertIn('Key file ready', right)
        self.assertNotIn('pb-card', right)                           # the old key download's error is over
        self.assertNotIn(self.PICKER, right)
        self.assertIn('/api/xbox-cloud/editor', self.out['editOpens'])


class Page(unittest.TestCase):
    def test_one_picker_and_one_route(self):
        body = between(JS, '  function keysBody() {', '\n  }\n')
        self.assertIn('${keysPicker(!!busy)}', body)
        self.assertIn('${keysLink()}', body)
        self.assertEqual(JS.count('<span>Load the file myself</span>'), 1)           # drawn in one place
        self.assertEqual(JS.count("api('/api/xbox/keys'"), 1)                       # sent from one place
        self.assertIn('await keysSend(how, file);', between(JS, '  async function keysAction(', '\n  }\n'))
        bridge = between(JS, '  window.SGXboxFlow.bind({', '\n  });')
        for k in ("keysPicker: off => keysPicker(off, 'data-xbox-keys-file', '')", "keysManual: off => keysManual(off, 'data-xbox-keys-file', '')",
                  "loadKeys: file => keysSend('file', file)"):
            self.assertIn(k, bridge)
        self.assertNotIn('/api/xbox/keys', between(XB, '  async function loadKeys(', '\n  }\n'))

    def test_no_em_dash(self):
        for src in (HELPERS, between(XB, '  async function loadKeys(', '\n  }\n')):
            self.assertNotIn('—', src)


class Translations(unittest.TestCase):
    def test_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in NEW + ('Load the file myself', 'Key file ready', 'Nothing in the file is run, and only the values are kept.'):
                self.assertTrue(d.get(k), (f.stem, k))
                self.assertNotIn('—', d[k], (f.stem, k))
            for k in NEW[:2]:
                self.assertIn('gta6_save_tool.py', d[k], (f.stem, k))


if __name__ == '__main__':
    unittest.main()
