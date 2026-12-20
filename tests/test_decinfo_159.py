# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.59.0: "Decrypting this save…" says what the decrypt is at. Players saw a manual save read "Decrypting this save…"
for many minutes with nothing else; now:

  * the engine keeps, for a save decrypted in the background, what its decrypt last said (app.decrypt_note: which
    service has it, its place in GarlicSaves' queue, the try, the copy being opened) and since when the page has shown
    it decrypting, and sends both in the state it already sends (state.slots[].decryptInfo, app.decrypt_info): no new
    route and no new polling;
  * the page says it in the save rows ("Decrypting · in GarlicSaves’ queue · 4 min") and, in full, in the open save's
    panel, with GarlicSaves right now (only while the open save decrypts), what the player can do, and why it is slow
    when it is (down only with no worker online or no stats);
  * nothing names GarlicSaves' paid queue, nothing promises a time, and every new text is in all 14 languages.

GarlicSaves is faked: its job and its result (Garlic._job, Garlic._result) around the real Garlic.decrypt, so the
progress goes the way it goes in the app; nothing goes to the network."""
import io
import json
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import app  # noqa: E402
import garlic  # noqa: E402
import nodescript  # noqa: E402
from test_retry_decrypt import CONSOLE, make_download_session, make_jsav, write_decrypted_slot  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
DEC_BLOCK = JS[JS.index('  // a save not decrypted yet (1.56.0)'):JS.index('  // ask for a save to be decrypted (it was opened')]
GS_BLOCK = JS[JS.index('  // ---- GarlicSaves right now (1.59.0)'):JS.index('  // a "down" card, when GarlicSaves')]
FILES = ['sdimg_SAVEDATASARC%04d' % i for i in range(4)]
EM = chr(0x2014)


class FakeGarlicJob:
    """GarlicSaves' side of Garlic.decrypt: _job says what `now` says (on_progress) until its status is 'done';
    _result writes the decrypted copy (damaged once when `damaged` is set, and then the job starts queued again at
    position 2, as GarlicSaves would for the copy asked for again). The first `fast` jobs finish at once."""

    def __init__(self, fast=1):
        self.now = {'status': 'sending', 'position': None, 'damaged': False, 'fail': None}
        self.fast = fast
        self.jsav = make_jsav()

    def job(self, fields, src, filename, on_status, stop, on_progress, on_trouble):
        if self.fast > 0:
            self.fast -= 1
            return 'fast'
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if self.now['fail'] is not None:
                raise self.now['fail']
            st = self.now['status']
            if on_progress:
                on_progress({'job': 'j1', 'status': st, 'waited': 0.0, 'running': None,
                             'position': self.now['position'] if st in ('queued', 'pending') else None, 'eta': None})
            if st == 'done':
                return 'j1'
            time.sleep(0.02)
        raise garlic.JobTimedOut('test')

    def result(self, jid, z, stop=None):
        name = Path(z).name[:-4]
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / name
            write_decrypted_slot(dest, name, self.jsav, 'Mission ' + name[-4:])
            if self.now['damaged']:
                self.now.update(damaged=False, status='queued', position=2)
                (dest / app.inner_name(name)).write_bytes(b'ASAV' + b'\0' * 64)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w') as zf:
                for f in sorted(dest.rglob('*')):
                    if f.is_file():
                        zf.write(f, f.relative_to(Path(td)).as_posix())
            Path(z).write_bytes(buf.getvalue())


class Engine(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.fake = FakeGarlicJob()
        state = {'console': CONSOLE, 'paired': True, 'session': None, 'slots': [], 'skipped': [], 'users': [],
                 'readyToUpload': False, 'user': None, 'entryId': None, 'title': None, 'localEdit': False}
        self.ctx = [patch.object(app, 'DATA', self.root), patch.dict(app.STATE, state),
                    patch.dict(app.JOB, {'status': 'idle', 'log': [], 'crypto': {}}),
                    patch.object(app.G, 'reachable', return_value=True), patch.object(app.G, 'key', 'k' * 32),
                    patch.object(app.G, '_job', self.fake.job), patch.object(app.G, '_result', self.fake.result),
                    patch.object(app, 'W', app.G), patch.object(app, 'prefetch_choice', lambda slots: None),
                    patch.object(app, 'same_subnet', lambda host: True)]
        for c in self.ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx)])
        self.addCleanup(lambda: app.decrypts_idle(10))
        self.addCleanup(lambda: self.fake.now.update(status='done'))
        make_download_session(self.root, time.strftime('%Y%m%d-%H%M%S'),
                              accounts=[(44, '22222222', 'Player', 'PPSA01547', FILES)], chosen_entry=44)
        app.job_retry_decrypt()                 # the first save (the highest manual save) decrypted at once

    def slot(self, name):
        return next(s for s in app.public_state()['slots'] if s['file'] == name)

    def until(self, name, test, what):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            s = self.slot(name)
            if test(s):
                return s
            time.sleep(0.02)
        self.fail('%s: %r' % (what, self.slot(name)))

    def test_the_stages_of_one_save(self):
        name = FILES[1]
        self.assertNotIn('decryptInfo', self.slot(name))                  # waiting: not being decrypted
        self.assertTrue(app.request_decrypt(name))
        s = self.until(name, lambda s: (s.get('decryptInfo') or {}).get('stage') == 'sending', 'sending')
        self.assertEqual(s['decrypt'], 'running')
        self.assertEqual((s['decryptInfo']['try'], s['decryptInfo']['tries']), (1, app.DECRYPT_TRIES))
        self.fake.now.update(status='queued', position=5)
        s = self.until(name, lambda s: s['decryptInfo']['stage'] == 'queue', 'queued')
        self.assertEqual(s['decryptInfo']['position'], 5)
        self.assertTrue(s['decryptInfo']['garlic'])
        with app.LOCK:                                                    # shown decrypting for 4 minutes now
            app.any_slot(name)['decryptAsked'] -= 240
        self.assertGreaterEqual(self.slot(name)['decryptInfo']['waited'], 240)
        self.fake.now.update(status='running')
        s = self.until(name, lambda s: s['decryptInfo']['stage'] == 'working', 'running')
        self.assertIsNone(s['decryptInfo']['position'])
        # a damaged copy: asked for again, try 2 of 3, in GarlicSaves' queue again; the time shown goes on
        self.fake.now.update(damaged=True, status='done')
        s = self.until(name, lambda s: s['decryptInfo']['try'] == 2 and s['decryptInfo']['stage'] == 'queue', 'try 2')
        self.assertEqual(s['decryptInfo']['position'], 2)
        self.assertGreaterEqual(s['decryptInfo']['waited'], 240)
        self.fake.now.update(status='done')
        s = self.until(name, lambda s: not s.get('decrypt'), 'decrypted')
        self.assertNotIn('decryptInfo', s)
        for k in ('decryptAsked', 'decryptRun', 'decryptSince'):          # internal: never sent
            self.assertNotIn(k, s)

    def test_waiting_its_turn(self):
        self.fake.now.update(status='queued', position=9)
        for n in FILES[:3]:
            app.request_decrypt(n)
        running = [self.until(n, lambda s: (s.get('decryptInfo') or {}).get('stage') == 'queue', n) for n in FILES[:2]]
        self.assertEqual({s['decrypt'] for s in running}, {'running'})        # app.DECRYPT_AT_ONCE
        third = self.slot(FILES[2])
        self.assertEqual(third['decrypt'], 'queued')
        self.assertEqual(third['decryptInfo']['stage'], 'turn')
        self.assertEqual(third['decryptInfo']['waited'], 0)

    def test_a_failure_drops_it(self):
        name = FILES[1]
        app.request_decrypt(name)
        self.until(name, lambda s: s.get('decryptInfo'), 'started')
        self.fake.now['fail'] = garlic.NetworkError('no answer')
        s = self.until(name, lambda s: s.get('decrypt') == 'failed', 'failed')
        self.assertNotIn('decryptInfo', s)
        with app.LOCK:
            self.assertNotIn('decryptAsked', app.any_slot(name))
        self.fake.now['fail'] = None


class Note(unittest.TestCase):
    """app.decrypt_note: what each piece of news makes of the stage."""

    def run_news(self, *news):
        info = {}
        out = []
        for n in news:
            app.decrypt_note(info, n)
            out.append((info.get('stage'), info.get('position'), bool(info.get('garlic')), bool(info.get('pool'))))
        return info, out

    def test_garlicsaves_first_then_the_backup(self):
        info, out = self.run_news({'try': 1, 'tries': 3}, {'service': 'garlic', 'status': 'sending'},
                                  {'service': 'garlic', 'status': 'queued', 'position': 4},
                                  {'service': 'garlic', 'status': None},
                                  {'service': 'both', 'status': 'queued', 'position': 4, 'by': "Save Garage's backup service"},
                                  {'service': 'backup', 'by': "Save Garage's backup service"}, {'stage': 'opening'})
        self.assertEqual(out, [(None, None, False, False), ('sending', None, False, False), ('queue', 4, True, False),
                               ('queue', 4, True, False), ('both', None, True, False), ('fallback', None, True, False),
                               ('opening', None, True, False)])

    def test_the_backup_first_never_says_garlicsaves_failed(self):
        _, out = self.run_news({'try': 1, 'tries': 3}, {'service': 'garlic', 'status': 'sending'},
                               {'service': 'backup', 'by': 'a community console in the Save Garage pool'})
        self.assertEqual(out[-1], ('backup', None, False, True))

    def test_limits_workers_and_the_own_ps5(self):
        _, out = self.run_news({'service': 'garlic', 'status': 'sending'}, {'service': 'garlic', 'status': 'limited'},
                               {'service': 'garlic', 'status': 'processing'}, {'service': 'worker', 'status': 'running'},
                               {'service': 'bothWorker'})
        self.assertEqual([o[0] for o in out], ['sending', 'limited', 'working', 'worker', 'bothWorker'])

    def test_a_new_try_starts_over(self):
        info, _ = self.run_news({'try': 1, 'tries': 3}, {'service': 'garlic', 'status': 'sending'},
                                {'service': 'garlic', 'status': 'running'}, {'try': 2, 'tries': 3})
        self.assertEqual((info['attempt'], info['stage'], info['garlic']), (2, None, True))

    def test_queued_and_held(self):
        slot = {'decrypt': 'queued', 'decryptAsked': 100.0, 'decryptInfo': {}}
        with patch.dict(app.JOB, {'kind': 'patch', 'status': 'running'}):
            self.assertEqual(app.decrypt_info(slot, 400.0)['stage'], 'turn')
        with patch.dict(app.JOB, {'kind': 'recover', 'status': 'running'}):
            self.assertEqual(app.decrypt_info(slot, 400.0), {'stage': 'hold', 'position': None, 'pool': False, 'try': 1,
                                                             'tries': 3, 'garlic': False, 'waited': 300})
        self.assertIsNone(app.decrypt_info({'decrypt': 'waiting'}))
        self.assertIsNone(app.decrypt_info({'decrypt': 'failed', 'decryptAsked': 1.0}))

    def test_a_report_that_fails_changes_nothing(self):
        kw = {}
        with patch.object(app, 'W', app.G):
            kw = app.crypto_kw('x', 'decrypt', progress=False, report=lambda e: 1 / 0)
        kw['on_progress']({'status': 'queued'})                        # swallowed: the decrypt goes on
        with patch.object(app, 'W', object()):                          # a stand-in for W: nothing said, nothing passed
            said = []
            self.assertEqual(app.crypto_kw('x', 'decrypt', progress=False, report=said.append), {})
            self.assertEqual(said, [])


# the page's own code under Node: GarlicSaves right now and the decrypt texts, with the page's helpers stubbed
STUBS = r"""
const window = {}, document = {};
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const ic = id => `<svg data-i="${id}"></svg>`, $$ = () => [], problemCard = () => '<div class="pb"></div>';
const loading = t => `<div class="loading">${t}</div>`;
const closeOkSlot = () => '';     // 1.61.0's "You can close Save Garage" line: tests/test_qolsaves_161.py
const noPlaySlot = () => '';      // ps5changed-162's "Don't play GTA VI" line: tests/test_ps5changed_162.py
const isAuto = s => /sdmemory$/.test(s.file || '');
""" + JS[JS.index('  const label = s => isAuto(s)'):JS.index('\n', JS.index('  const label = s => isAuto(s)'))] + r"""
const pendingDec = s => !!s?.decrypt;
let S = {state: {slots: []}};
const slotOf = f => S.state.slots.find(x => x.file === f);
let asked = [];
globalThis.api = p => { asked.push(p); return Promise.resolve(globalThis.stats); };
"""


def node(body, slots, stats=None):
    script = STUBS + GS_BLOCK + DEC_BLOCK + '\nS.state.slots = %s; globalThis.stats = %s;\n' % (json.dumps(slots), json.dumps(stats)) + body
    out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout)


def text(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).replace(' ·', ' ·').strip()


STATS = {'ok': True, 'closed': True, 'cooldown': False, 'reopenIn': 0, 'freeQueued': 12, 'workers': 21, 'queued': 16,
         'decryptRate': 92, 'encryptRate': 93, 'age': 0}
DONE = {'file': 'sdimg_SAVEDATASARC0003', 'decrypt': None}


def dec(stage, **more):
    info = dict({'stage': stage, 'position': None, 'pool': False, 'try': 1, 'tries': 3, 'garlic': True, 'waited': 240}, **more)
    return {'file': 'sdimg_SAVEDATASARC0001', 'decrypt': 'queued' if stage in ('turn', 'hold') else 'running', 'decryptInfo': info}


# each stage: the panel's line and the row's short form (with 4 minutes waited)
STAGES = {
    'turn': ('Waiting its turn: Save Garage decrypts 2 saves at a time', 'waiting its turn'),
    'hold': ('Waiting until Save Garage finishes copying the download', 'waiting its turn'),
    'sending': ('Sending it to GarlicSaves', 'sending to GarlicSaves'),
    'queue': ('Waiting in GarlicSaves’ queue', 'in GarlicSaves’ queue'),
    'limited': ('Your sign-in reached GarlicSaves’ limit for now, so Save Garage waits, then carries on', 'waiting for GarlicSaves’ limit'),
    'working': ('A GarlicSaves worker is decrypting it', 'a GarlicSaves worker has it'),
    'both': ('Save Garage’s backup service is trying too, alongside GarlicSaves', 'backup service trying too'),
    'fallback': ('GarlicSaves couldn’t do it, so Save Garage’s backup service is trying', 'backup service trying'),
    'backup': ('Save Garage’s backup service is working on it', 'backup service has it'),
    'worker': ('Your PS5 is working on it', 'your PS5 has it'),
    'bothWorker': ('Your PS5 is trying too, alongside GarlicSaves', 'your PS5 trying too'),
    'opening': ('Downloaded, opening it', 'opening it'),
    'back': ('The backup service is busy, so Save Garage went back to GarlicSaves, which is taking jobs again',
             'back at GarlicSaves'),
}


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    def draw(self, slots, stats=None, after=''):
        return node("""(async () => {
          const first = S.state.slots.map(x => [decRow(x), decPanel(x)]);
          await new Promise(r => setTimeout(r, 5)); %s
          const then = S.state.slots.map(x => [decRow(x), decPanel(x)]);
          console.log(JSON.stringify({first, then, asked}));
        })();""" % after, slots, stats)

    def test_every_stage_in_the_row_and_the_panel(self):
        slots = [dec(k) for k in STAGES]
        for x, k in zip(slots, STAGES):
            x['file'] = 'f_' + k
        out = self.draw(slots + [DONE])
        for (row, panel), k in zip(out['first'], STAGES):
            self.assertEqual(text(row), 'Decrypting · %s · 4 min' % STAGES[k][1], k)
            self.assertIn('<strong>%s</strong>' % STAGES[k][0].replace('’', '’'), panel, k)
            self.assertIn('for 4 min', panel, k)
            self.assertIn('Nothing is lost: the download is on this computer.', panel)
            self.assertIn('Keep the save on your PS5 until right before you send it back.', panel)
            self.assertIn('You can keep editing other saves meanwhile.', panel)     # DONE is decrypted
            self.assertNotIn('Try again', panel)                                     # only when it is stale

    def test_pool_position_time_and_tries(self):
        out = self.draw([dec('queue', position=5, waited=30), dec('fallback', pool=True, waited=3725),
                         dec('queue', position=2, **{'try': 2})])
        (row0, panel0), (row1, panel1), (row2, panel2) = out['first']
        self.assertEqual(text(row0), 'Decrypting · in GarlicSaves’ queue')          # under a minute: no time in the row
        self.assertIn('Number 5 in the queue', panel0)
        self.assertIn('for under a minute', panel0)
        self.assertNotIn('You can keep editing other saves', panel0)              # no other save is decrypted
        self.assertEqual(text(row1), 'Decrypting · pool console trying · 1 h 2 min')
        self.assertIn('GarlicSaves couldn’t do it, so a community console in the Save Garage pool is trying', panel1)
        self.assertIn('for 1 h 2 min', panel1)
        self.assertEqual(text(row2), 'Decrypting · try 2 of 3 · 4 min')
        self.assertIn('Retrying (try 2 of 3): the copy that came back was damaged, so Save Garage asked again.', panel2)

    def test_without_decryptinfo_as_before(self):
        old = {'file': 'f', 'decrypt': 'running'}
        out = self.draw([old, dict(old, decryptStale=True), {'file': 'g', 'decrypt': 'waiting'}])
        self.assertEqual(out['first'][0], ['Decrypting this save…', '<div class="loading">Decrypting this save…</div>'])
        self.assertIn('This is taking much longer than usual.', out['first'][1][1])
        self.assertIn('data-act="decrypt-slot"', out['first'][1][1])
        self.assertEqual(out['asked'], [])                                     # nothing asked for without decryptInfo

    def test_the_live_line_only_while_decrypting(self):
        out = self.draw([dec('queue', position=3), DONE], STATS)
        self.assertEqual(out['asked'], ['/api/garlic/stats'])                  # once, while the save decrypts
        self.assertNotIn('GarlicSaves right now', out['first'][0][1])          # not until the answer is there
        self.assertIn('<span>GarlicSaves right now:</span> <span>free queue closed</span> · <span>12 waiting</span> · '
                      '<span>21 workers online</span>', out['then'][0][1])
        self.assertNotIn('GarlicSaves right now', ''.join(out['then'][0][0]))   # never in the row
        quiet = self.draw([DONE, {'file': 'w', 'decrypt': 'waiting'}], STATS)
        self.assertEqual(quiet['asked'], [])                                   # nothing decrypting: never asked
        own = self.draw([dec('worker')], STATS)                                # the user's own PS5 has it: not GarlicSaves'
        self.assertEqual(own['asked'], [])
        demo = node("""window.SG_DEMO = {}; decPanel(S.state.slots[0]); console.log(JSON.stringify(asked));""",
                    [dec('queue')], STATS)
        self.assertEqual(demo, [])                                             # never in the savegarage.dev demo

    def test_slow_says_why_and_down_only_when_it_is(self):
        def slow(stats, stage='queue'):
            return self.draw([dict(dec(stage), decryptStale=True)], stats)['then'][0]
        closed = slow(STATS)
        self.assertEqual(text(closed[0]), 'Decrypting · taking longer than usual · 4 min')
        self.assertIn('This is taking much longer than usual.', closed[1])
        self.assertIn('GarlicSaves is up, but its free queue is closed right now', closed[1])
        # #334: after 25 minutes (decryptStale) the panel keeps Try again, under the card, and says so plainly
        self.assertIn('Press Try again below to ask for it again from the start, or leave it waiting.', closed[1])
        self.assertRegex(closed[1], r'</div><div class="row"><button class="btn small" type="button" data-act="decrypt-slot"')
        self.assertEqual(app.DECRYPT_STALE, 25 * 60)
        self.assertNotRegex(text(closed[1]), r'\bdown\b')
        up = slow(dict(STATS, closed=False))[1]
        self.assertIn('GarlicSaves is up, but very busy right now', up)
        self.assertNotRegex(text(up), r'\bdown\b')
        none = slow(dict(STATS, workers=0))[1]
        self.assertIn('GarlicSaves looks down right now: it has no workers online.', none)
        failed = slow({'ok': False})[1]
        self.assertIn('GarlicSaves looks down right now: Save Garage couldn’t get its status.', failed)
        backup = slow(STATS, 'backup')[1]                                       # not GarlicSaves' wait: none of its words
        self.assertNotIn('GarlicSaves is up', backup)
        self.assertNotIn('looks down', backup)

    def test_where_the_name_goes(self):
        # #334: a save the game just wrote has its mission name inside the encrypted file: the row and the panel say
        # where it goes, and that saves decrypted before open at once
        out = self.draw([dec('queue'), DONE])
        self.assertIn('<p class="dec-name"><span>Manual save 2</span> · <span>mission name shows once it’s decrypted</span></p>',
                      out['first'][0][1])
        self.assertIn('Saves Save Garage has decrypted before open at once. Only new or changed saves wait for GarlicSaves.',
                      out['first'][0][1])
        row = JS[JS.index('    const row = `<div class="saves" role="group"'):JS.index("    // 1.56.0: a save not decrypted yet is decrypted when it is opened")]
        self.assertIn('''${decInfo(x) && !missionName(x) ? '<span class="t dec-name">name shows once decrypted</span>' ''', row)

    def test_patched_in_place(self):
        self.assertIn("safely('decrypting', decPatch);", JS)
        self.assertIn('data-dec-row="${esc(x.file)}"', DEC_BLOCK)
        self.assertIn('data-dec-info="${esc(s.file)}" aria-live="off"', DEC_BLOCK)
        self.assertIn('${S.copyTo[x.file] && decrypting(x) ? ` ${decState(x)', JS)   # the Copy to list too
        self.assertIn('.dec-info {', CSS)


class Rules(unittest.TestCase):
    def test_no_priority_no_promise_no_em_dash(self):
        from test_garlicstats_159 import but_for_holders       # 1.60.0: only the words for an account that has it
        self.assertNotIn('riorit', but_for_holders(DEC_BLOCK).lower())
        self.assertNotIn('http', DEC_BLOCK)
        self.assertNotIn(EM, DEC_BLOCK)
        self.assertNotRegex(DEC_BLOCK, r'About \$\{|minutes to go|left\b|ETA|eta\b')    # never a time to come
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        eng = src[src.index('def decrypt_note('):src.index('def _queue_decrypt(')]
        code = eng[eng.index('"""', eng.index('"""') + 3) + 3:]       # past its docstring, which names the stages
        self.assertNotIn('riorit', but_for_holders(code).lower())
        self.assertNotIn(EM, eng)

    def test_no_new_route_or_timer(self):
        self.assertNotRegex(DEC_BLOCK, r"api\(|setInterval|setTimeout")
        self.assertEqual(len(re.findall(r"\(\s*'/api/garlic/stats", JS)), 1)

    def test_documented(self):
        doc = (ROOT / 'docs' / 'API.md').read_text('utf-8')
        self.assertIn('decryptInfo', doc)


TEXTS = [t for pair in STAGES.values() for t in pair] + [
    'Decrypting', 'Decrypting it', 'for under a minute', 'for {0} min', 'for {0} h {1} min', '{0} min', '{0} h {1} min',
    'taking longer than usual', 'try {0} of {1}', 'Number {0} in the queue', 'This is taking much longer than usual.',
    'Waiting its turn: Save Garage decrypts {0} saves at a time',
    'Retrying (try {0} of {1}): the copy that came back was damaged, so Save Garage asked again.',
    'Press Try again below to ask for it again from the start, or leave it waiting.',
    'mission name shows once it’s decrypted', 'name shows once decrypted',
    'Saves Save Garage has decrypted before open at once. Only new or changed saves wait for GarlicSaves.',
    'You can keep editing other saves meanwhile.', 'Nothing is lost: the download is on this computer.',
    'Keep the save on your PS5 until right before you send it back.', 'Decrypting this save…', 'Try again',
    'A community console in the Save Garage pool is trying too, alongside GarlicSaves', 'pool console trying too',
    'GarlicSaves couldn’t do it, so a community console in the Save Garage pool is trying', 'pool console trying',
    'A community console in the Save Garage pool is working on it', 'pool console has it']
TEXTS += re.findall(r"^    (?:none|failed|closed|up|unknown): '([^']+)'", DEC_BLOCK, re.M)
TEXTS = [t for t in dict.fromkeys(TEXTS) if 'decrypts 2 saves' not in t]


class Languages(unittest.TestCase):
    def test_every_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        self.assertGreaterEqual(len(TEXTS), 50)
        for code, d in LANGS.items():
            for t in TEXTS:
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn(EM, d[t], (code, t))
                self.assertNotIn('riorit', d[t].lower(), (code, t))
                self.assertEqual(sorted(re.findall(r'\{\d\}', t)), sorted(re.findall(r'\{\d\}', d[t])), (code, t))
                if 'GarlicSaves' in t:
                    self.assertIn('GarlicSaves', d[t], (code, t))


if __name__ == '__main__':
    unittest.main()
