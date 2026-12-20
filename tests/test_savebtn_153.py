"""Save edits always answers, and unsaved edits are kept across a restart (1.53.0, Discord, 6 Dec 2026: "pressing Save
edits to this save does nothing", Save Garage 1.52.0, PS5 and Xbox).

The page: every way through Save edits ends in a save job (its progress in the bar) or a message next to the button. A
job of another kind running, a click while the first is still on its way, an exception building the request (a draft
from an older version), the Outfit editor's check failing or outliving a switch of save, a request the engine refused or
that never got an answer, a question a browser answered No by itself (confirm): each is said now. A drawing problem
elsewhere on the page never stops the bar from showing a save's progress or its error.

Unsaved edits: each save's draft is kept in the data folder (engine/drafts.py, /api/drafts) and in localStorage, under
the save's draftKey (its file name and bytes), offered back after a restart with Keep them or Discard, and never for
another save. Synthetic saves only."""
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app                                                # noqa: E402
import drafts                                             # noqa: E402
import test_platforms                                     # noqa: E402
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
NODE = shutil.which('node')


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


def node(script):
    r = nodescript.run([NODE, '-e', script], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


# ------------------------------------------------------------------ the engine: the draft store
class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = drafts.Store(Path(self.tmp.name) / 'drafts')

    def tearDown(self):
        self.tmp.cleanup()

    def test_put_get_drop(self):
        k = drafts.key_for('sdimg_SAVEDATASARC0005', b'abc')
        self.assertRegex(k, r'^[0-9a-f]{32}$')
        self.assertEqual(self.store.get([k]), {})
        self.store.put(k, 'sdimg_SAVEDATASARC0005', {'money': {'1:2': {'newValue': 5}}}, 1, ['3:4'])
        rec = self.store.get([k])[k]
        self.assertEqual((rec['file'], rec['count'], rec['stunts'], rec['draft']),
                         ('sdimg_SAVEDATASARC0005', 1, ['3:4'], {'money': {'1:2': {'newValue': 5}}}))
        self.store.drop(k)
        self.assertEqual(self.store.get([k]), {})

    def test_the_key_is_the_save(self):
        a = drafts.key_for('sdimg_SAVEDATASARC0005', b'abc')
        self.assertEqual(a, drafts.key_for('sdimg_SAVEDATASARC0005', b'abc'))
        self.assertNotEqual(a, drafts.key_for('sdimg_SAVEDATASARC0005', b'abd'))      # a newer download of it
        self.assertNotEqual(a, drafts.key_for('sdimg_SAVEDATASARC0004', b'abc'))      # another slot

    def test_bad_keys_and_shapes_are_refused(self):
        for key in ('../x', 'A' * 32, '', None, 'ab'):
            with self.assertRaises(drafts.DraftError):
                self.store.put(key, 'f', {})
        k = 'a' * 32
        with self.assertRaises(drafts.DraftError):
            self.store.put(k, 'f', ['not', 'a', 'draft'])
        with self.assertRaises(drafts.DraftError):
            self.store.put(k, 'f', {'raw': {'x': 'y' * (drafts.MAX_DRAFT + 10)}})
        self.assertEqual(list(Path(self.store.dir).glob('*')), [])

    def test_nothing_named_like_a_credential_is_kept(self):
        k = 'b' * 32
        self.store.put(k, 'f', {'money': {}, 'token': 'x', 'world': {'garlicPassword': 1, 'time': {'hour': 3}}, 'Authorization': 'y'})
        self.assertEqual(self.store.get([k])[k]['draft'], {'money': {}, 'world': {'time': {'hour': 3}}})

    def test_old_and_too_many_go(self):
        now = time.time()
        old = 'c' * 32
        self.store.put(old, 'f', {}, now=now - drafts.MAX_AGE - 10)
        self.store.put('d' * 32, 'f', {}, now=now)
        self.assertEqual(self.store.get([old]), {})
        with patch.object(drafts, 'MAX_FILES', 3):
            keys = ['%032x' % i for i in range(6)]
            for n, k in enumerate(keys):
                self.store.put(k, 'f', {}, now=now + n)
            kept = set(self.store.get(keys))
        self.assertEqual(kept, set(keys[-3:]))                                         # the newest
        with patch.object(drafts, 'MAX_TOTAL', 400):
            big = {'raw': {'x': 'y' * 300}}
            self.store.put('e' * 32, 'f', big, now=now + 50)
            self.store.put('f' * 32, 'f', big, now=now + 60)
            self.assertIn('f' * 32, self.store.get(['f' * 32]))                       # the one just kept stays
            self.assertEqual(self.store.get(['e' * 32]), {})


# ------------------------------------------------------------------ the engine: /api/drafts and /api/patch
class Api(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.patches = [patch.object(app, 'DATA', self.data), patch.dict(app.JOB, {'status': 'idle'}),
                        patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None,
                                               'xboxCloudSession': None}),
                        patch.dict(app.LOCAL_PREVIOUS, {}, clear=True)]
        for p in self.patches:
            p.start()
        self.srv = None
        self.start()

    def tearDown(self):
        self.stop()
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def start(self):
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def stop(self):
        if self.srv:
            self.srv.shutdown(); self.srv.server_close(); self.srv = None

    def call(self, method, path, body=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=60)
        conn.request(method, path, json.dumps(body) if body is not None else None,
                     {'Content-Type': 'application/json', 'Host': '127.0.0.1'})
        r = conn.getresponse()
        out = json.loads(r.read() or b'{}')
        conn.close()
        return r.status, out

    def open(self, cash=500):
        """A save opened on its own (localEdit), as /api/local-open does; a restart forgets what was open."""
        app.STATE.update(session=None, slots=[], localEdit=False, platform=None)
        app.LOCAL_PREVIOUS.clear()
        app.open_decrypted('SARC0005', test_platforms.money_jsav(cash=cash))
        return app.STATE['slots'][0]

    def test_a_draft_comes_back_after_a_restart_for_that_save_only(self):
        slot = self.open()
        key = app.scoped_draft_key(slot)       # #517: a file opened on its own keys by its bytes, so my edits resume
        draft = {'money': {'1:2': {'inv': 1, 'idx': 2, 'value': 500, 'newValue': 999}}, 'ammo': {}}
        self.assertEqual(self.call('POST', '/api/drafts', {'key': key, 'file': slot['file'], 'count': 1, 'draft': draft})[0], 200)
        self.assertTrue((self.data / 'drafts' / (key + '.json')).is_file())             # in the data folder
        # Save Garage closed and started again; the same file opened again: a new session, the same save
        self.stop(); self.start()
        again = self.open()
        self.assertNotEqual(again['dir'], slot['dir'])
        self.assertEqual(app.scoped_draft_key(again), key)
        st, out = self.call('GET', '/api/drafts?keys=' + key)
        self.assertEqual(st, 200)
        self.assertEqual(out['drafts'][key]['draft'], draft)
        self.assertIn('draftKey', self.call('GET', '/api/state')[1]['slots'][0])
        # a newer copy of the save (it changed in the game): another key, and the old draft isn't offered for it
        newer = self.open(cash=501)
        newer_key = app.scoped_draft_key(newer)
        self.assertNotEqual(newer_key, key)
        self.assertEqual(self.call('GET', '/api/drafts?keys=%s,%s' % (key, newer_key))[1]['drafts'], {})
        st, out = self.call('POST', '/api/drafts', {'key': key, 'draft': draft})
        self.assertEqual((st, out['error']), (409, 'bad_slot'))                          # only a save open now
        # Discard
        self.open()
        self.assertEqual(self.call('POST', '/api/drafts', {'key': key, 'draft': None})[0], 200)
        self.assertEqual(self.call('GET', '/api/drafts?keys=' + key)[1]['drafts'], {})

    def test_a_draft_too_big_is_refused_before_it_is_read(self):
        slot = self.open()
        st, out = self.call('POST', '/api/drafts', {'key': app.scoped_draft_key(slot), 'draft': {'raw': {'x': 'y' * (2 * drafts.MAX_DRAFT + 1)}}})
        self.assertEqual((st, out['error']), (409, 'draft_too_big'))

    def test_patch_for_a_save_that_is_not_open_is_said_before_any_job(self):
        self.open()
        before = app.JOB.get('id')
        st, out = self.call('POST', '/api/patch', {'slot': 'sdimg_SAVEDATASARC0009', 'selectionId': app.STATE['selectionId']})
        self.assertEqual((st, out['error']), (409, 'bad_slot'))
        st, out = self.call('POST', '/api/patch', {'selectionId': app.STATE['selectionId']})
        self.assertEqual((st, out['error']), (400, 'bad_request'))                    # the page says save_unexpected
        self.assertEqual(app.JOB.get('id'), before)
        st, out = self.call('POST', '/api/patch', {'slot': app.STATE['slots'][0]['file'], 'selectionId': 'old'})
        self.assertEqual((st, out['error']), (409, 'selection_changed'))

    def test_read_slot_keys_by_the_bytes(self):
        a, b = self.data / 'a', self.data / 'b'
        for f, cash in ((a, 1), (b, 1)):
            f.mkdir()
            (f / 'SARC0001').write_bytes(test_platforms.money_jsav(cash=cash))
        # read_slot keys a save's bytes as draftBase; the draftKey folds in the download scope on top (scoped_draft_key)
        ka = app.read_slot('sdimg_SAVEDATASARC0001', a, standalone=True)['draftBase']
        self.assertEqual(ka, app.read_slot('sdimg_SAVEDATASARC0001', b, standalone=True)['draftBase'])
        (b / 'SARC0001').write_bytes(test_platforms.money_jsav(cash=2))
        self.assertNotEqual(ka, app.read_slot('sdimg_SAVEDATASARC0001', b, standalone=True)['draftBase'])


# ------------------------------------------------------------------ the page: Save edits
SAVE_HARNESS = r"""
const out = {};
let confirms = 0; globalThis.confirm = () => { confirms++; return false; };
const L = (o = {}) => ({money: [], ammo: [], stats: [], world: {}, raw: [], completion: {}, guns: {}, ...o});
const S = {slot: 'A', drafts: {}, stuntKeys: {}, detail: {}, saving: null, localError: null, saveAsk: null,
  state: {selectionId: 'sel', job: {status: 'idle'}, slots: [{file: 'A', modified: false}, {file: 'B', modified: false}]}};
let RUN = false; const running = () => RUN;
const STAGE = {downloading: 'Downloading'};
const slotOf = f => S.state.slots.find(s => s.file === f);
let DL = {};
const draftOf = f => f;
const draftList = f => { if (DL[f] === 'throw') throw new TypeError('Cannot convert undefined or null to object (an old draft)'); return DL[f] || L(); };
const compCount = () => 0, gunCount = () => 0, ttCount = () => 0, bbCount = () => 0, bbEdit = () => ({});
const mustSignIn = () => false, goSignIn = () => {};
let gate = async () => true; const oeGate = f => gate(f);
let calls = [], apiImpl = async () => ({job: 1});
const api = (p, b) => { if (b === undefined) return Promise.resolve({}); calls.push([p, b.slot]); return apiImpl(p, b); };   // a GET: /api/state
let states = 0; const onState = () => { states++; };
const renderPending = () => {}, renderJob = () => {}, toast = () => {};
const ERR = {save_unexpected: 'Something went wrong saving.'};
const tick = () => new Promise(r => setTimeout(r, 2));
const reset = () => { S.saving = null; S.localError = null; S.saveAsk = null; S.slot = 'A'; calls = []; RUN = false; DL = {}; S.state.slots[0].modified = false; gate = async () => true; apiImpl = async () => ({job: 1}); };
%s
(async () => {
  reset(); RUN = true; S.state.job = {status: 'running', kind: 'download', stage: 'downloading'};
  out.busy = [saveSlot('A'), S.localError, calls.length]; S.state.job = {status: 'idle'};
  reset(); out.none = [saveSlot('A'), S.localError.code];
  reset(); S.state.slots[0].modified = true; out.restore = [saveSlot('A'), S.saveAsk, confirms];
  reset(); out.badSlot = [saveSlot('Z'), S.localError.code];
  reset(); DL.A = L({stats: [{group: 1, row: 2}]});
  out.risky = [saveSlot('A'), S.saveAsk.kind, calls.length, confirms];
  out.riskyYes = [saveSlot('A', {risky: true}), calls.slice(), !!S.saving];
  await tick(); await tick(); out.riskyAfter = [S.saving, states];
  reset(); DL.A = L({money: [{inv: 1, idx: 2, newValue: 3}]});
  let release; apiImpl = () => new Promise(r => { release = r; });
  out.double = [saveSlot('A'), saveSlot('A'), calls.length];
  release({job: 1}); await tick(); await tick(); out.doubleAfter = S.saving;
  reset(); DL.A = L({outfitEditor: {jason: {}}}); gate = async () => { throw new Error('boom in the check'); };
  saveSlot('A'); await tick(); await tick(); out.gateThrows = [S.localError.code, /boom in the check/.test(S.localError.detail), S.saving];
  reset(); DL.A = L({outfitEditor: {jason: {}}}); let pass; gate = () => new Promise(r => { pass = r; });
  saveSlot('A'); out.checking = !!S.saving; S.slot = 'B'; pass(true); await tick(); await tick(); out.switched = calls.slice();
  reset(); DL.A = L({outfitEditor: {jason: {}}}); gate = async () => false;
  saveSlot('A'); await tick(); await tick(); out.gateRefused = [S.saving, calls.length];
  reset(); DL.A = 'throw'; out.crash = [saveGuard(() => saveSlot('A')), S.localError.code, /an old draft/.test(S.localError.detail)];
  for (const [name, err] of [['bad', Object.assign(new Error('bad_request'), {code: 'bad_request', detail: "KeyError('slot')"})],
                             ['net', new TypeError('Failed to fetch')],
                             ['sel', Object.assign(new Error('selection_changed'), {code: 'selection_changed', detail: ''})],
                             ['outfit', Object.assign(new Error('save_unowned_garment'), {code: 'save_unowned_garment', detail: '563e915a', part: 'outfitEditor'})]]) {
    reset(); DL.A = L({money: [{inv: 1, idx: 2, newValue: 3}]}); apiImpl = async () => { throw err; };
    saveSlot('A'); await tick(); await tick(); out[name] = [S.localError.code, S.localError.detail, S.localError.part || null, S.saving];
  }
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(NODE, 'Node is not on this computer')
class SaveClick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fn = cut(JS, '  function saveCurrentSlot(checked = false) {', '\n  // the Garage')
        cls.out = node(SAVE_HARNESS % fn)

    def test_another_job_running_is_said(self):
        ok, err, n = self.out['busy']
        self.assertFalse(ok)
        self.assertEqual((err['code'], err['detail'], n), ('busy', 'Downloading', 0))

    def test_nothing_to_save_is_said(self):
        self.assertEqual(self.out['none'], [False, 'no_change'])
        self.assertEqual(self.out['badSlot'], [False, 'bad_slot'])

    def test_questions_are_asked_in_the_bar_not_with_confirm(self):
        ok, ask, confirms = self.out['restore']
        self.assertEqual((ok, ask['kind'], ask['file'], confirms), (False, 'restore', 'A', 0))
        ok, kind, n, confirms = self.out['risky']
        self.assertEqual((ok, kind, n, confirms), (False, 'risky', 0, 0))
        ok, calls, saving = self.out['riskyYes']
        self.assertEqual((ok, calls, saving), (True, [['/api/patch', 'A']], True))
        self.assertEqual(self.out['riskyAfter'], [None, 1])         # the state read at once: the job's progress shows

    def test_a_second_click_starts_no_second_save(self):
        self.assertEqual(self.out['double'], [True, False, 1])
        self.assertIsNone(self.out['doubleAfter'])

    def test_the_outfit_check(self):
        self.assertEqual(self.out['gateThrows'], ['save_unexpected', True, None])
        self.assertTrue(self.out['checking'])                       # Saving… while the check runs
        self.assertEqual(self.out['switched'], [['/api/patch', 'A']])    # the save clicked for, after a switch
        self.assertEqual(self.out['gateRefused'], [None, 0])

    def test_an_exception_is_said_with_its_details(self):
        self.assertEqual(self.out['crash'], [False, 'save_unexpected', True])

    def test_failed_requests_are_said(self):
        self.assertEqual(self.out['bad'], ['save_unexpected', "bad_request: KeyError('slot')", None, None])
        self.assertEqual(self.out['net'][0], 'request_failed')
        self.assertEqual(self.out['sel'][0], 'selection_changed')
        self.assertEqual(self.out['outfit'][:3], ['save_unowned_garment', '563e915a', 'outfitEditor'])


# ------------------------------------------------------------------ the page: keeping drafts
KEEP_HARNESS = r"""
const out = {}, store = {};
globalThis.localStorage = {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = String(v); }};
globalThis.addEventListener = () => {}; globalThis.document = {addEventListener: () => {}, visibilityState: 'visible'};
const S = {drafts: {}, stuntKeys: {}, state: null};
const norm = x => JSON.stringify(x && x.money && Object.keys(x.money).length ? x.money : {});
const draftList = d => ({money: d.money});
const editCount = d => Object.keys(d.money).length;
const dirty = s => norm(draftList(S.drafts[s.file])) !== norm(s.applied);
const safely = (w, f) => f(); const renderKeep = () => {};
let server = {}, posts = [], getFails = false;
const api = (p, b) => {
  if (b === undefined) return getFails ? Promise.reject(new TypeError('Failed to fetch')) : Promise.resolve({drafts: Object.fromEntries(Object.entries(server).filter(([k]) => p.includes(k)))});
  posts.push(JSON.parse(JSON.stringify(b))); return Promise.resolve({ok: true});
};
const tick = () => new Promise(r => setTimeout(r, 0));
%s
(async () => {
  const slots = [{file: 'A', draftKey: 'ka', applied: null}, {file: 'B', draftKey: 'kb', applied: null},
                 {file: 'C', draftKey: 'kc', applied: {money: {s: 1}}}, {file: 'D', draftKey: 'kd', applied: null}, {file: 'E', draftKey: 'ke', applied: null}];
  S.state = {slots};
  server = {ka: {key: 'ka', at: 100, count: 1, draft: {money: {x: 1}}},          // an unsaved edit: offered
            kc: {key: 'kc', at: 100, draft: {money: {s: 1}}},                    // all saved since: dropped
            kd: {key: 'kd', at: 100, draft: 'garbage'}};                         // can't be read: dropped
  S.drafts = {E: {money: {e: 2}}};
  server.ke = {key: 'ke', at: 100, draft: {money: {e: 2}}};                      // here already (Restart now)
  dkState(S.state);
  dkFlush(false); out.beforeAsked = posts.length;                                // nothing written before the answer
  await tick(); await tick(); await tick();
  out.offers = Object.keys(DK.offers); out.offerA = DK.offers.ka && [DK.offers.ka.file, DK.offers.ka.count, DK.offers.ka.draft.ammo];
  out.drops = posts.filter(b => b.draft === null).map(b => b.key).sort();
  posts = [];
  S.drafts.A = {money: {}};                                                      // the seeded draft: never over the offer
  S.drafts.B = {money: {y: 7}};
  dkFlush(false);
  out.firstFlush = posts.map(b => [b.key, b.count, b.draft && b.draft.money]);
  out.local = Object.keys(JSON.parse(store['save-garage-drafts'])).sort();
  posts = []; dkFlush(false); out.again = posts.length;                          // unchanged: not sent again
  // a new download of the same save opens in this page (its drafts start again): what is kept isn't dropped unasked
  dkForget(); const keepB = S.drafts.B; S.drafts = {}; posts = []; dkFlush(false); out.afterNewDownload = posts.length; S.drafts.B = keepB;
  DK.asked.kb = true; DK.sent.kb = JSON.stringify(keepB);
  S.drafts.B = {money: {}}; dkFlush(false); out.saved = posts.map(b => [b.key, b.draft]);   // all saved or discarded: dropped
  out.localAfter = Object.keys(JSON.parse(store['save-garage-drafts'])).sort();
  // the data folder couldn't be read: the copy in this browser
  for (const k of Object.keys(DK.asked)) delete DK.asked[k];
  for (const k of Object.keys(DK.offers)) delete DK.offers[k];
  store['save-garage-drafts'] = JSON.stringify({kb: {key: 'kb', at: 5, count: 1, draft: {money: {z: 1}}}});
  getFails = true; S.state = {slots: [{file: 'B', draftKey: 'kb', applied: null}]}; S.drafts = {};
  dkState(S.state); await tick(); await tick(); await tick();
  out.fromLocal = Object.keys(DK.offers);
  out.fixed = [draftFix({money: {a: 1}, ammo: null, world: [1]}).ammo, draftFix({money: {a: 1}, world: [1]}).world, draftFix('x'), draftFix([])];
  out.fixAll = Object.keys(draftsFix({A: {money: {}}, B: 'bad', C: null}));
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(NODE, 'Node is not on this computer')
class KeepDrafts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = cut(JS, '  const DRAFT_PARTS = ', '  // the calm banner over the Edit step')
        cls.out = node(KEEP_HARNESS % code)

    def test_offers_and_drops(self):
        o = self.out
        self.assertEqual(o['beforeAsked'], 0)
        self.assertEqual(o['offers'], ['ka'])
        self.assertEqual(o['offerA'], ['A', 1, {}])                  # a part missing from an older draft comes back empty
        self.assertEqual(o['drops'], ['kc', 'kd'])

    def test_kept_while_unsaved_dropped_once_saved(self):
        o = self.out
        self.assertEqual(o['firstFlush'], [['kb', 1, {'y': 7}]])     # the offered one (ka) and the one here already (ke) left alone
        self.assertEqual(o['local'], ['kb'])
        self.assertEqual(o['again'], 0)
        self.assertEqual(o['afterNewDownload'], 0)
        self.assertEqual(o['saved'], [['kb', None]])
        self.assertEqual(o['localAfter'], [])

    def test_the_browser_copy_when_the_data_folder_has_none(self):
        self.assertEqual(self.out['fromLocal'], ['kb'])

    def test_old_drafts_are_made_whole(self):
        self.assertEqual(self.out['fixed'], [{}, {}, None, None])
        self.assertEqual(self.out['fixAll'], ['A'])


BANNER_HARNESS = r"""
const S = {state: {slots: [{file: 'A', draftKey: 'ka'}, {file: 'B', draftKey: 'kb'}]}};
const DK = {offers: {ka: {file: 'A', at: 1765000000, count: 3}, kz: {file: 'Z', at: 1, count: 1}}};
let view = 'edit'; const viewFor = () => view;
const el = {dataset: {}, setAttribute() {}, hidden: false, innerHTML: ''};
globalThis.document = {createElement: () => el, documentElement: {lang: 'en'}};
const main = {before() {}};
const T = s => s, ic = n => '<svg ' + n + '>', esc = s => String(s), nf = new Intl.NumberFormat('en-US');
const slotLine = s => '<span class="slot-line">' + s.file + '</span>';
%s
renderKeep(); const a = el.innerHTML, shown = !el.hidden;
DK.offers.ka.count = 1; renderKeep(); const one = el.innerHTML;
view = 'download'; renderKeep();
console.log(JSON.stringify({a, shown, one, hidden: el.hidden}));
"""


@unittest.skipUnless(NODE, 'Node is not on this computer')
class Banner(unittest.TestCase):
    def test_the_banner(self):
        out = node(BANNER_HARNESS % cut(JS, '  let keepEl = null;', '\n  // a numeric input cell'))
        self.assertTrue(out['shown'])
        self.assertRegex(out['a'], r'You have 3 unsaved changes from [^<]+\.')
        self.assertIn('class="slot-line">A<', out['a'])
        self.assertNotIn('>Z<', out['a'])                            # another save's draft: not offered here
        self.assertIn('data-act="sv3-keep" data-key="ka"', out['a'])
        self.assertIn('data-act="sv3-drop" data-key="ka"', out['a'])
        self.assertIn('Keep them', out['a'])
        self.assertRegex(out['one'], r'You have 1 unsaved change from [^<]+\.')
        self.assertTrue(out['hidden'])                                # only on the Edit step


# ------------------------------------------------------------------ the page: the wiring
class Wiring(unittest.TestCase):
    NEW = ['Something went wrong saving. Copy details and send them to us.', 'Something went wrong saving',
           'Save Garage ran into something it didn’t expect before it could start saving. Your edits are still here.',
           'Try Save edits to this save again.', 'Save edits waits for the task running now. It works again when that ends.',
           'Changes not saved yet', 'Unsaved changes', 'You have 1 unsaved change from {0}.', 'You have {0} unsaved changes from {1}.',
           'They weren’t saved before Save Garage closed or the page reloaded. Keep them to carry on where you left off.', 'Keep them',
           'Your changes are back. Save them when you’re ready.']

    def test_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for s in self.NEW:
            self.assertNotIn('—', s)
            self.assertIn(s.split('{')[0], JS)
            for f in files:
                d = json.loads(f.read_text('utf-8'))
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
        for f in files:                                  # one key a line, as the delta scripts write them
            lines = f.read_text('utf-8').split('\n')
            self.assertEqual((lines[0], lines[-1]), ('{', '}'), f.name)
            self.assertEqual(len(lines) - 2, len(json.loads(f.read_text('utf-8'))), f.name)

    def test_no_confirm_on_the_way_to_a_save(self):
        body = cut(JS, '  function saveSlot(file, opts = {}) {', '\n  // a Save edits refusal said in the bar')
        self.assertNotIn('confirm(', body)
        self.assertIn("if (a === 'save') { saveGuard(() => saveSlot(S.slot)); return; }", JS)

    def test_the_bar_always_draws(self):
        self.assertIn('try { renderPendingBar(); } catch (e) { pendingFallback(e); }', JS)
        on = cut(JS, '  function onState(st) {', '\n  function safely(')
        self.assertIn('dkForget();', on)
        for part in ("safely('main', renderMain)", "safely('job', renderJob)", 'renderPending();', "safely('drafts', () => dkState(st))"):
            self.assertIn(part, on)
        self.assertIn("try { onState(st); } catch (e) { console.error('State', e); window.SGBoot?.problem(e); }", cut(JS, '  async function poll() {', '\n  }\n'))
        bar = cut(JS, '  function renderPendingBar() {', '\n  // the bar leaves when')
        # 1.57.0 (pendslot-157): the question also when nothing is unsaved (Undo these edits, Discard of a save with saved edits)
        self.assertIn("localErrLine(gate, s) + (isDirty || S.saveAsk?.kind === 'undo' ? saveAskLine(S.saveAsk, s) : '') + (isDirty ? saveWaitLine(st) : '')", bar)
        self.assertIn("busy = running() || !!S.saving", bar)

    def test_quit_and_restart_keep_the_drafts_first(self):
        self.assertIn("dkFlush(false).then(() => api('/api/quit', {}))", JS)
        self.assertIn("dkFlush(false).then(() => api('/api/update/restart', {}))", JS)

    def test_the_css_block(self):
        css = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
        block = css[css.index('/* ================================================================ sv3-'):]
        self.assertIn('.pending .sv3-msg { order: -1; }', block)      # on a phone, the message on top of the bar
        self.assertIn('.sv3-keep', block)

    def test_script_parses(self):
        if not NODE:
            self.skipTest('Node is not on this computer')
        subprocess.run([NODE, '--check', str(ROOT / 'ui' / 'app.js')], check=True)


if __name__ == '__main__':
    unittest.main()
