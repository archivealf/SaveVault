# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.58.0: the page asks again by itself after savegarage.dev's gate refused the 3D models list (ui/app.js m3dLoad,
M3D_REASK, m3dRefused). Found checking the gate before enforcing it (dev_scratch/research/assetgate-enforce-check.md):
1.57.0 kept a refusal for the whole session, so after the site switched the gate back (or rotated its key) a player had
to find Try again in the Outfit editor or reload. Runs the page's own m3dLoad and m3dRenew in Node with a stand-in
engine and site."""
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
NODE = shutil.which('node')


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


CODE = cut(APP, '  const M3D_REASK = ', '  // ---- fetching the Save Garage assets (1.56.0)')

# the engine (api) answers from `engine`, a list used in turn (the last one repeats); the site (m3dManifest) answers
# 200 or the status in `site` for a base; m3dErrInfo is reduced to what m3dLoad keeps
HARNESS = r"""
const S = {state: {}, models3d: null, tab: 'wardrobe'};
let M3X = null, now = 1000000;
Date.now = () => now;
const location = {href: 'http://127.0.0.1:7283/'};
const viewFor = () => 'edit', renderMain = () => {};
console.info = () => {};
const calls = [], reads = [];
let engine = [], site = {};
const api = async path => { calls.push(path); const a = engine[Math.min(calls.length - 1, engine.length - 1)]; if (a === 'down') throw Object.assign(new Error('x'), {code: 'request_failed'}); return JSON.parse(JSON.stringify(a)); };
const m3dManifest = async base => { reads.push(base); const s = site[base] ?? 200; if (s !== 200) throw Object.assign(new Error('3D assets: http'), {kind: s === 'cors' ? 'cors' : 'http', status: s === 'cors' ? 0 : s}); return {web3d: true}; };
const m3dErrInfo = (e, base) => ({kind: e.kind, status: e.status || 0, tries: 1, where: base, offline: false});
const G1 = 'https://savegarage.dev/assets3d/g/1797120000.AAAAAAAAAAAAAAAAAAAAAA/', G2 = 'https://savegarage.dev/assets3d/g/1797206400.BBBBBBBBBBBBBBBBBBBBBB/';
const PLAIN = 'https://savegarage.dev/assets3d/';
const granted = base => ({assets: {base, gate: {state: 'ok', expires: 1797120000, renewAt: 1797076800}}});
const without = state => ({assets: {base: PLAIN, gate: {state}}});
const state = () => ({calls: [...calls], reads: [...reads], ok: !!S.models3d?.manifest, status: S.models3d?.error?.status ?? null, gate: S.models3d?.assets?.gate?.state ?? null});
%s
"""


def node(body):
    r = nodescript.run([NODE, '-e', HARNESS % CODE + '\n(async () => {\n' + body + '\n})().catch(e => { console.error(e); process.exit(1); });'],
                       capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr or r.stdout)
    return json.loads(r.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class ReAsk(unittest.TestCase):
    def test_a_refused_grant_is_renewed_at_once_and_the_list_loads(self):
        # the site rotated its key (or the grant ran out): the old grant is refused, the engine's new one works
        out = node("engine = [granted(G1), granted(G2)]; site = {[G1]: 403};\n"
                   "await m3dLoad(); console.log(JSON.stringify(state()));")
        self.assertEqual(out['calls'], ['/api/models3d', '/api/models3d?renew=1'])
        self.assertEqual(out['reads'], [
            'https://savegarage.dev/assets3d/g/1797120000.AAAAAAAAAAAAAAAAAAAAAA/',
            'https://savegarage.dev/assets3d/g/1797206400.BBBBBBBBBBBBBBBBBBBBBB/'])
        self.assertTrue(out['ok'])
        self.assertIsNone(out['status'])

    def test_a_grant_refused_again_is_renewed_only_once(self):
        out = node("engine = [granted(G1)]; site = {[G1]: 403};\n"
                   "await m3dLoad(); const a = state(); await m3dLoad(); console.log(JSON.stringify([a, state()]));")
        first, second = out
        self.assertEqual(first['calls'], ['/api/models3d', '/api/models3d?renew=1'])
        self.assertFalse(first['ok'])
        self.assertEqual(first['status'], 403)
        self.assertEqual(second['calls'], first['calls'])          # within the minute: nothing asked again

    def test_without_a_grant_the_page_asks_again_a_minute_later_and_loads_once_the_site_lets_it(self):
        # the engine had no grant (network), enforce refused the plain address; then the site switched the gate back
        out = node("engine = [without('network')]; site = {[PLAIN]: 403};\n"
                   "await m3dLoad(); const a = state();\n"
                   "now += 30000; await m3dLoad(); const b = state();\n"
                   "site = {}; now += 31000; await m3dLoad(); console.log(JSON.stringify([a, b, state()]));")
        a, b, c = out
        self.assertEqual(a['calls'], ['/api/models3d'])           # no immediate renewal: there was no grant to renew
        self.assertEqual(a['status'], 403)
        self.assertEqual(b['calls'], a['calls'])                  # 30 s later: not yet
        self.assertEqual(c['calls'], ['/api/models3d', '/api/models3d?renew=1'])
        self.assertTrue(c['ok'])

    def test_a_block_page_without_a_grant_counts_as_refused(self):
        # Cloudflare's block (rule 2) has no CORS header: the page sees 'cors'
        out = node("engine = [without('clock')]; site = {[PLAIN]: 'cors'};\n"
                   "await m3dLoad(); now += 61000; await m3dLoad(); console.log(JSON.stringify(state()));")
        self.assertEqual(out['calls'], ['/api/models3d', '/api/models3d'])   # status 0: asked again, no ?renew

    def test_other_failures_and_the_demo_are_not_asked_again(self):
        out = node("engine = [granted(G1)]; site = {[G1]: 404};\n"
                   "await m3dLoad(); now += 120000; await m3dLoad(); const a = state();\n"
                   "calls.length = 0; reads.length = 0; S.models3d = null; engine = ['down']; site = {'http://127.0.0.1:7283/assets3d/': 403};\n"
                   "await m3dLoad(); now += 120000; await m3dLoad(); console.log(JSON.stringify([a, state()]));")
        a, demo = out
        self.assertEqual(a['calls'], ['/api/models3d'])           # a 404 isn't the gate
        self.assertEqual(demo['calls'], ['/api/models3d'])        # no engine, no gate state: nothing asked again
        self.assertEqual(demo['reads'], ['http://127.0.0.1:7283/assets3d/'])

    def test_no_timer(self):
        self.assertNotIn('setInterval', CODE)
        self.assertNotIn('setTimeout', CODE)


if __name__ == '__main__':
    unittest.main()
