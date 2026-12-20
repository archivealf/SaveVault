"""1.53.0: every error is one problem card (ui/app.js problemOf / problemCard): a plain title, Why this happened, How to
fix it as numbered steps, a fix button where one exists, and the raw text under Show details with Copy details. These
tests run the page's own mapping under Node: the PS5's answers named from the details (0x8002000d, 0x11, 0x17), every
code the page knows and every code the save path refuses with get a card with steps, unknown codes get a helpful
generic one, the fix is the action that failed, and every text of the cards is in all 14 languages."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
XB = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
I18N = (ROOT / 'ui' / 'i18n.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
sys.path.insert(0, str(Path(__file__).resolve().parent))


def between(src, a, b):
    i = src.index(a)
    return src[i:src.index(b, i)]


# the module and what it reads (ERR, SIGNIN_ERR, SIGNIN_BACK), with the page's helpers stubbed
STUBS = r"""
const window = {}, document = {};
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const ic = id => `<svg data-i="${id}"></svg>`, sign = k => `<svg data-sign="${k}"></svg>`, $$ = () => [], toast = () => {}, motionOK = () => false;
const PS5_TRANSFER = 'Settings, then System, then System Software, then Data Transfer';
const helpLink = (g, e, t) => `<button data-act="go" data-view="help" data-help="${g}" data-entry="${e || ''}">${t}</button>`;
const guideLink = (topic, text = 'Read more on savegarage.dev') => `<a data-guide="${topic}" href="https://savegarage.dev" target="_blank" rel="noopener noreferrer">${text}</a>`;
const HELP_ERR = {console_not_found: ['connect', 'not-found'], pair_failed: ['connect', 'not-listed'], upload_failed: ['send', 'nw']};
const GUIDE_ERR = {pair_failed: 'ce-112025', upload_failed: 'nw', xbox_not_jsav: 'not-jsav', permission: 'linux'};
const badRequestMessage = (part, field) => `The edit for ${part} didn’t match this save.`;
"""
MODULE = between(JS, '  // GarlicSaves limits the jobs it takes', '  const IPV4_KEY')


def node(body):
    script = STUBS + MODULE + '\n' + body
    out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout)


HEX = re.compile(r'0x[0-9a-f]+|\b[0-9a-f]{8}\b', re.I)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Mapping(unittest.TestCase):
    def test_the_ps5s_answers_are_named(self):
        out = node("""console.log(JSON.stringify([
          problemOf({code: 'download_failed', detail: 'A0 failed: 0x8002000d'}, {kind: 'download'}),
          problemOf({code: 'console_rejected', detail: 'client rejected Data Transfer with result 0x11. Stored pairing may be for a different PSN user; pair this PS5 again.'}),
          problemOf({code: 'console_rejected', detail: 'client rejected Data Transfer with a hardware mismatch (0x17). Power request used hardware ID 2'}),
          problemOf({code: 'download_failed', detail: 'no files'}, {kind: 'download'}),
          problemOf({code: 'pair_failed', detail: 'PermissionError: [Errno 13] Permission denied'}, {kind: 'pair'})]));""")
        self.assertEqual([p['key'] for p in out], ['ps5_list_denied', 'ps5_user_unknown', 'ps5_hw_mismatch', 'download_no_files', 'permission'])
        self.assertEqual(out[0]['title'], 'Your PS5 didn’t let Save Garage see your saves')
        self.assertIn('Forget pairing', ' '.join(map(str, out[0]['steps'])))
        self.assertIn('A0 failed: 0x8002000d', out[0]['raw'])           # the PS5's own words stay, under Show details
        self.assertIn('Error code: download_failed', out[0]['raw'])
        self.assertEqual(out[1]['fix']['go'], {'view': 'pair'})
        self.assertIn('sudo sysctl -w net.ipv4.ip_unprivileged_port_start=1004', json.dumps(out[4]['steps']))
        for p in out:
            self.assertNotRegex(p['title'], HEX)

    def test_the_fix_is_the_action_that_failed(self):
        out = node("""const f = (c, kind, ctx) => problemOf({code: c}, {kind, ...ctx}).fix;
          console.log(JSON.stringify({pair: f('pair_failed', 'pair'), dl: f('console_timeout', 'download'), up: f('upload_failed', 'upload'),
            key: f('key_disabled', 'download'), fw: problemOf({code: 'pair_failed'}, {kind: 'pair', os: 'win'}).fix2,
            nofw: problemOf({code: 'pair_failed'}, {kind: 'pair', os: ''}).fix2 || null, find: f('console_not_found', 'connect'),
            gun: f('save_no_base_kit', 'patch'), outfit: f('save_unowned_garment', 'patch'), plate: f('save_plate_characters', 'patch'),
            xdenied: f('xbox_cloud_denied', 'xbox'), xchanged: f('xbox_cloud_changed', 'xbox')}));""")
        self.assertEqual(out['pair'], {'act': 'pair', 'label': 'Start pairing again'})
        self.assertEqual(out['dl'], {'act': 'download', 'label': 'Download again'})
        self.assertEqual(out['up'], {'act': 'upload', 'label': 'Send again'})
        self.assertEqual(out['key']['act'], 'signin')
        self.assertEqual(out['key']['data'], {'back': 'download'})          # signed in, back to Download
        self.assertEqual(out['fw']['act'], 'fw-allow')
        self.assertIsNone(out['nofw'])
        self.assertEqual(out['find']['act'], 'discover')
        self.assertEqual(out['gun']['go'], {'tab': 'wardrobe', 'wd': 'weapons'})
        self.assertEqual(out['outfit']['go'], {'tab': 'wardrobe', 'wd': 'editor'})
        self.assertEqual(out['plate']['go'], {'tab': 'garage', 'ga': 'mine'})
        self.assertEqual(out['xdenied']['xbox'], 'signin')
        self.assertEqual(out['xchanged']['xbox'], 'download')
        self.assertIn('data-xbox-go', XB + JS)

    def test_send_back_on_14_40_says_so(self):
        out = node("""console.log(JSON.stringify([problemOf({code: 'upload_failed'}, {kind: 'upload', firmware: '14.40'}).steps,
          problemOf({code: 'upload_failed'}, {kind: 'upload', firmware: '14.23'}).steps]));""")
        self.assertIn('14.40', json.dumps(out[0]))
        self.assertNotIn('14.40', json.dumps(out[1]))
        self.assertEqual(out[0][-1], 'Send again.')

    def test_backup_service_refusals_and_a_changed_ps5_are_named(self):
        # 1.55.0: the backup service's 401 (this computer's clock, outside the relay's window) and 403 (not an official or
        # a recent enough build), however the step that asked it wraps the error, and the PS5's identity check
        cases = [({'code': 'internal', 'detail': 'BackupClockError("backup service: this computer\'s date and time look wrong, so it refused the '
                                                  'request (HTTP 401, the clock is about 7 minutes behind)")'}, {'kind': 'download'}),
                 ({'code': 'resign_failed', 'detail': "sdimg_SAVEDATASARC0000: backup service: this computer's date and time look wrong, "
                                                      "so it refused the request (HTTP 401)"}, {'kind': 'upload'}),
                 ({'code': 'internal', 'detail': 'BackupRefused("backup service: it doesn\'t take requests from this copy of Save Garage, '
                                                 'which isn\'t an official release or is too old (HTTP 403)")'}, {}),
                 ({'code': 'download_failed', 'detail': 'Selected console identity changed; discover and pair it again'}, {'kind': 'download'}),
                 ({'code': 'internal', 'detail': 'garlic: HTTP 401'}, {}),
                 # the job's ending when the key relay refused for the clock and GarlicSaves failed too (engine/app.py clock_first)
                 ({'code': 'backup_clock', 'detail': "backup service: this computer's date and time look wrong, so it refused the key "
                                                     "request (HTTP 401, the clock is about 3 hours ahead); then key_timeout"}, {'kind': 'pair'})]
        out = node('console.log(JSON.stringify(%s.map(([e, c]) => problemOf(e, c))));' % json.dumps(cases))
        self.assertEqual([p['key'] for p in out], ['backup_clock', 'backup_clock', 'backup_refused', 'console_changed', 'internal', 'backup_clock'])
        self.assertTrue(out[5]['why'].endswith('This computer’s clock is about 3 hours ahead.'))
        self.assertEqual(out[5]['fix'], {'act': 'pair', 'label': 'Start pairing again'})
        clock, plain, refused, changed = out[:4]
        self.assertEqual(clock['why'], 'Your computer’s date and time look wrong, so the backup service refused the request. '
                                       'This computer’s clock is about 7 minutes behind.')
        self.assertEqual(plain['why'], 'Your computer’s date and time look wrong, so the backup service refused the request.')
        self.assertEqual(clock['steps'][0], ['Set the date and time to automatic.', 'Windows: Settings, Time and language. Mac: System Settings, General, Date and time.'])
        self.assertEqual(clock['tone'], 'warn')
        self.assertEqual(clock['fix'], {'act': 'download', 'label': 'Download again'})
        self.assertEqual(plain['fix'], {'act': 'upload', 'label': 'Send again'})
        self.assertIn('Error code: internal', clock['raw'])                        # the engine's own words stay, under Show details
        self.assertIn('HTTP 401', clock['raw'])
        self.assertIn('Update Save Garage', ' '.join(refused['steps']))
        self.assertEqual(refused['tone'], 'bad')
        self.assertIn('for example after a system update or a reset', changed['why'])
        self.assertEqual(changed['fix'], {'go': {'view': 'connect'}, 'label': 'Go to Connect'})
        self.assertIn('Find my PS5', changed['steps'][0])
        self.assertIn('Selected console identity changed', changed['raw'])
        for p in out[:4]:
            for t in [p['title'], p['why']] + [x for s in p['steps'] for x in (s if isinstance(s, list) else [s])]:
                self.assertNotIn('—', t)
        # the hint's words are the engine's (relayworker.describe_skew): every unit and way it gives
        out = node("""console.log(JSON.stringify(['2 minutes behind', '3 hours ahead', '12 days behind'].map(w =>
          problemOf({code: 'internal', detail: 'backup service: refused the request (HTTP 401, the clock is about ' + w + ')'}).why)));""")
        self.assertTrue(out[1].endswith('This computer’s clock is about 3 hours ahead.'))
        self.assertTrue(out[2].endswith('This computer’s clock is about 12 days behind.'))

    def test_unknown_errors_get_a_helpful_card(self):
        out = node("""console.log(JSON.stringify(problemOf({code: 'brand_new_code', detail: 'Traceback: boom', log: [{m: 'line one'}]})));""")
        self.assertEqual(out['title'], 'Something went wrong')
        self.assertTrue(out['why'])
        self.assertIn('Copy details', ' '.join(out['steps']))
        self.assertEqual(out['raw'], 'Error code: brand_new_code\nTraceback: boom\nline one')

    def test_every_code_the_page_knows_has_a_card(self):
        out = node("""const codes = [...Object.keys(ERR), ...Object.keys(SIGNIN_ERR).map(k => 'signin_' + k)];
          console.log(JSON.stringify(codes.map(c => [c, problemOf({code: c}, {kind: 'download', errText: x => ERR[x] || SIGNIN_ERR[x.replace(/^signin_/, '')]})])));""")
        self.assertGreater(len(out), 250)
        for code, p in out:
            self.assertTrue(p['title'], code)
            self.assertTrue(p['why'], code)
            self.assertTrue(p['steps'], code)
            self.assertLessEqual(len(p['steps']), 5, code)
            self.assertIn(p['tone'], ('bad', 'warn'), code)
            self.assertNotRegex(p['title'], HEX, code)
            self.assertLessEqual(len(p['title']), 64, code)
            for t in [p['title']] + [x for s in p['steps'] for x in (s if isinstance(s, list) else [s])]:     # (Why can be an older ERR text)
                self.assertNotIn('—', t, code)
        known = {c for c, p in out if p['title'] != 'Something went wrong'}
        for c in ('console_not_found', 'pair_failed', 'garlic_unreachable', 'key_disabled', 'power_timeout', 'decrypt_bad', 'upload_failed',
                  'save_unowned_garment', 'save_no_base_kit', 'save_autosave_too_big', 'xbox_keys_missing', 'platform_no_saves', 'enc_cow_failed'):
            self.assertIn(c, known)

    def test_every_refusal_of_the_save_path_has_a_card(self):
        from test_save_errors import engine_codes
        codes = sorted(engine_codes())
        out = node('console.log(JSON.stringify(%s.map(c => problemOf(c, {kind: "patch"}))));' % json.dumps(codes))
        for c, p in zip(codes, out):
            self.assertTrue(p['steps'] and p['why'] and p['title'], c)
            self.assertNotEqual(p['title'], 'Something went wrong', c)

    def test_the_card(self):
        out = node("""console.log(JSON.stringify([problemCard({code: 'pair_failed', detail: 'x'}, {ctx: {kind: 'pair'}}), problemCard('save_no_base_kit', {compact: true, close: true, level: 3})]));""")
        a, b = out
        for part in ('class="pb-card pb-bad"', 'role="alert"', 'Why this happened', 'How to fix it', '<ol class="pb-steps">',
                     'data-act="pair"', 'Start pairing again', 'Show details', 'data-act="pb-copy"', 'Copy details', 'data-no-i18n', 'tabindex="-1"', 'aria-labelledby="pb-'):
            self.assertIn(part, a)
        self.assertIn('<h2 class="pb-title"', a)
        self.assertIn('pb-warn pb-compact', b)
        self.assertIn('<h3 class="pb-title"', b)
        self.assertIn('data-act="pb-close"', b)
        self.assertIn('data-act="pb-go"', b)
        self.assertEqual(a, node("console.log(JSON.stringify(problemCard({code: 'pair_failed', detail: 'x'}, {ctx: {kind: 'pair'}})))"))   # no redraw on a poll


class Wiring(unittest.TestCase):
    def test_every_error_place_uses_the_card(self):
        job = between(JS, 'function renderJob()', '// for an error a sign-in fixes')
        self.assertIn("jobProblem(err, kinds[0]", job)
        self.assertIn("jobProblem({...job.error", job)
        self.assertNotIn('class="job err"><div class="stage">', job)
        self.assertIn('pbReveal(box, k)', job)
        self.assertIn('patchError(job.error, s, job.slotCount > 1, job.log || [])', JS)
        self.assertIn("problemCard({code: 'signin_'", JS)
        for gone in ('esc(platErr(f.error))', 'esc(platErr(S.keysError))', 'esc(platErr(P.error))', "esc(ERR[E.error] || ERR.internal)",
                     'toast(ERR[e.code] || ERR.internal)', 'toast(ERR[err.code] || ERR.internal)', 'Windows Firewall blocks Save Garage</strong>'):
            self.assertNotIn(gone, JS)
        self.assertIn('window.SGProblem = Object.freeze(', JS)
        self.assertIn('window.SGProblem', XB)
        self.assertIn('P.card(e,', XB)

    def test_errors_stay_and_are_announced(self):
        toast = between(JS, '  function toast(msg, kind, action) {', '  // a request that failed away')
        self.assertIn("if (k !== 'error') toast.t = setTimeout", toast)
        self.assertIn("'alert'", toast)
        self.assertIn('pbRevealAll(main)', JS)
        for act in ('pb-close', 'pb-copy', 'pb-go'):
            self.assertIn(f"if (a === '{act}')", JS)

    def test_one_css_block_at_the_end(self):
        i = CSS.index('/* ================================================================ problem cards (1.53.0, pb-)')
        self.assertNotIn('.pb-', CSS[:i])
        for rule in ('.pb-card {', '.pb-card.pb-warn {', '.pb-steps li::before {', '.pb-raw pre {', '.toast.pb-toast {', '@media (forced-colors: active)'):
            self.assertIn(rule, CSS[i:])


def card_texts():
    """Every English text the cards can show: the module's strings, run through i18n.js's own keys (numbers as {0})."""
    tpl = between(I18N, '  const NUM =', '  const SPLIT') + between(I18N, '  const norm =', '  // the units a text') + between(I18N, '  // placeholders numbered', '\n  let lang')
    return node(tpl + """
      const texts = new Set(['Why this happened', 'How to fix it', 'Show details', 'Copy details', 'Close', 'Problem:', 'Needs your attention:', 'More help', 'Problem']);
      const add = s => { if (typeof s === 'string' && /[A-Za-z]{2}/.test(s) && !/^sudo /.test(s)) texts.add(s); };   // (a command stays as it is)
      const walk = p => { if (!p) return; add(p.title); add(p.why); for (const s of p.steps || []) (Array.isArray(s) ? s : [s]).forEach(add); add(p.fix?.label); add(p.fix2?.label); };
      Object.values(PB).forEach(walk); PB_FAMILY.forEach(([, p]) => walk(p));
      walk(problemOf({code: 'upload_failed'}, {firmware: '14.40', kind: 'upload'})); walk(problemOf({code: 'pair_failed', detail: 'PermissionError'}));
      walk(problemOf({code: 'pair_failed'}, {os: 'win'})); for (const r of Object.values(PB_RETRY)) add(r[1]);
      console.log(JSON.stringify([...texts].map(t => renumber(templateOf(t)))));""") + EXTRA


# the cards built in place (firewall, Autosave, rate limit) and the xbox flow's
EXTRA = ['Windows Firewall blocks Save Garage', 'A rule in Windows Firewall blocks the PS5’s connections to Save Garage, so pairing and sending back can fail with CE-{0}-{1}.',
         'Open Windows Security, then Firewall & network protection.', 'Choose Allow an app through firewall.', 'Allow Python or Save Garage on private networks.',
         'Come back and choose Check again.', 'The firewall rules couldn’t be added', 'Windows didn’t let Save Garage add its two rules.',
         'Open Help, Connecting and pairing.', 'Add the rule by hand, as it shows.', 'Start pairing again.',
         'This computer’s network is set to Public', 'Windows Firewall treats a Public network as untrusted, so rules for private networks don’t apply to it.',
         'If this is your home network, open Settings, then Network & internet.', 'Choose Wi-Fi or Ethernet, then pick your network.', 'Set Network profile type to Private.',
         'Another firewall is installed', 'Security suites such as Avast or Norton have their own firewall, which Windows Firewall rules don’t change.',
         'Open your security suite’s settings.', 'Allow Save Garage on your home network.', 'Or allow these from the PS5:', 'TCP ports {0} and {1}, and UDP port {2}.',
         'The Autosave would get too big', 'Save the edits to every save but the Autosave.', 'Save this manual save on its own.', 'Or leave the Autosave out, or pick fewer items for it.',
         'Wait until then.', 'Copied.', 'Save Garage couldn’t change this setting']
# the backup service's clock hint (problemOf, from relayworker.describe_skew's words)
EXTRA += ['This computer’s clock is about {0} %s %s.' % (unit, way) for unit in ('minutes', 'hours', 'days') for way in ('ahead', 'behind')]


class EveryTextInEveryLanguage(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_every_card_text_in_every_language(self):
        texts = card_texts()
        self.assertGreater(len(texts), 150)
        self.assertEqual(len(LANGS), 15)
        missing = {code: [t for t in texts if not d.get(t)] for code, d in LANGS.items()}
        self.assertEqual({c: m for c, m in missing.items() if m}, {})
        for code, d in LANGS.items():
            for t in texts:
                self.assertNotIn('—', d[t], (code, t))
                self.assertEqual(sorted(re.findall(r'\{\d\}', t)), sorted(re.findall(r'\{\d\}', d[t])), (code, t))


if __name__ == '__main__':
    unittest.main()
