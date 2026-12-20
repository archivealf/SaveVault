"""Issue #84: after an update the page must run the new version's interface, not the old one against the new engine.

Restart now installs an update while the page stays open, and the page used to carry on with the app.js it had loaded:
1.43.7's own Consumables tab never appeared and its picks still counted on Ammo, while the footer (from /api/state)
said 1.43.7. These tests check both halves of the fix:

- the engine serves index.html with every script and stylesheet URL carrying ?v=<version>, and nothing it serves may
  be cached (Cache-Control: no-store), so a page that loads again gets the new files;
- ui/app.js knows the version it is from (its own ?v=), and when /api/state reports another one it reloads itself once
  for that version, carrying the edits that weren't saved, the open save and tab, and the PS5 over the reload in
  sessionStorage. The reload logic runs under Node with small stubs when Node is installed."""
import email.message
import io
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app

APP_JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')


def get(path):
    """A GET to the app's handler, without a server, from this computer: (status, headers, body)."""
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'GET', 'HTTP/1.1'
    h.requestline = 'GET %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
    h.do_GET()
    head, _, body = h.wfile.getvalue().partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    headers = dict(line.split(': ', 1) for line in lines[1:] if ': ' in line)
    return int(lines[0].split()[1]), headers, body


class ServedPage(unittest.TestCase):
    def test_every_script_and_stylesheet_carries_the_version(self):
        status, headers, body = get('/')
        self.assertEqual(status, 200)
        self.assertEqual(headers.get('Cache-Control'), 'no-store')
        html = body.decode('utf-8')
        urls = re.findall(r'<(?:script|link)\b[^>]*\b(?:src|href)="([^"]+\.(?:js|css)(?:\?[^"]*)?)"', html)
        self.assertTrue(any(u.startswith('app.js') for u in urls), urls)
        for u in urls:
            self.assertTrue(u.endswith('?v=' + app.VERSION), u)

    def test_scripts_are_never_cached(self):
        for path in ('/app.js?v=' + app.VERSION, '/i18n.js', '/i18n/de.json'):
            status, headers, _ = get(path)
            self.assertEqual((status, headers.get('Cache-Control')), (200, 'no-store'), path)


class PageReloadsForANewVersion(unittest.TestCase):
    def test_the_page_reads_its_own_version_while_it_runs(self):
        # document.currentScript is only set while the script runs, so it must be read at the top level
        self.assertRegex(APP_JS, r"\n  const PAGE_VERSION = \(\(\) => \{ try \{ return new URL\(document\.currentScript\.src\)\.searchParams\.get\('v'\)")

    def test_on_state_checks_the_version_first(self):
        body = APP_JS.split('  function onState(st) {\n', 1)[1]
        first = body.split('\n')[:2]
        self.assertIn('pageVersion ||= st.version', first[0])
        self.assertIn('st.version !== pageVersion && !st.update?.restarting && reloadForVersion(st)) return;', first[1])

    def test_the_reload_does_not_ask_about_unsaved_edits(self):
        handler = APP_JS.split("window.addEventListener('beforeunload', e => {\n", 1)[1]
        self.assertTrue(handler.lstrip().startswith('if (reloading) return;'))

    def test_the_carried_state_is_taken_before_the_first_poll(self):
        start = APP_JS.rsplit('// ------------------------------------------------------------ start', 1)[1]
        self.assertLess(start.index('takeCarry();'), start.index('poll();'))

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_reload_and_carry_over_under_node(self):
        src = APP_JS.split("  const CARRY_KEY = ", 1)[1].split('  function onState(st) {', 1)[0]
        script = r"""
const store = new Map();
const sessionStorage = {getItem: k => store.has(k) ? store.get(k) : null, setItem: (k, v) => store.set(k, String(v)),
  removeItem: k => store.delete(k)};
let reloads = 0;
const location = {reload: () => { reloads++; }};
const SECTIONS = [['overview'], ['ammo'], ['consumables']];
const PAGE_VERSION = '1.43.6';
let S = {sig: 'sig1', drafts: {SLOT: {consumables: {lucia: ['vape']}}}, slot: 'SLOT', tab: 'ammo', restarting: {host: '192.0.2.10'}};
const CARRY_KEY = """ + src + r"""
const out = {};
out.first = reloadForVersion({version: '1.43.7'});
out.reloads1 = reloads;
out.reloadingFlag = reloading;
out.again = reloadForVersion({version: '1.43.7'});        // came back old: never a loop
out.reloads2 = reloads;
// the reloaded page
S = {tab: 'overview', restartDrafts: null, restarting: null};
takeCarry();
out.restartDrafts = S.restartDrafts;
out.tab = S.tab;
out.host = S.restarting && S.restarting.host;
out.down = S.restarting && S.restarting.down;
out.carryGone = !store.has(CARRY_KEY);
// a later version reloads again
out.next = reloadForVersion({version: '1.43.8'});
// no sessionStorage (private mode): stays on the page, nothing lost
sessionStorage.setItem = () => { throw new Error('quota'); };
out.noStorage = reloadForVersion({version: '1.43.9'});
console.log(JSON.stringify(out));
"""
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out['first'], True)
        self.assertEqual(out['reloads1'], 1)
        self.assertEqual(out['reloadingFlag'], True)
        self.assertEqual(out['again'], False)
        self.assertEqual(out['reloads2'], 1)
        self.assertEqual(out['restartDrafts'], {'sig': 'sig1', 'drafts': {'SLOT': {'consumables': {'lucia': ['vape']}}}, 'slot': 'SLOT'})
        self.assertEqual(out['tab'], 'ammo')
        self.assertEqual((out['host'], out['down']), ('192.0.2.10', True))
        self.assertTrue(out['carryGone'])
        self.assertEqual(out['next'], True)
        self.assertEqual(out['noStorage'], False)


if __name__ == '__main__':
    unittest.main()
