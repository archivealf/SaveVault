"""job-alerts (GitHub #607): while a job runs, the tab's title says where it is; and, only when the player turns it on
and the browser allows it, a notification when the page is hidden and the job needs them or ends. The functions run in
Node, cut from ui/app.js, with a stand-in page (document, Notification, localStorage)."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')

START = '  // job-alerts (GitHub #607)'


def part():
    if START not in JS:
        raise AssertionError('ui/app.js has no job-alerts section')
    p = JS[JS.index(START):]
    return p[:p.index('\n  }\n', p.index('  async function jobAlertsSet(on) {')) + 4]


SCRIPT = r"""
const notes = [], stored = {};
let listener = null, permission = 'granted', asked = 0;
globalThis.document = {title: 'Save Garage', hidden: false, addEventListener: (k, f) => { listener = f; }};
globalThis.window = {isSecureContext: true, focus() {}};
globalThis.localStorage = {getItem: k => stored[k] ?? null, setItem: (k, v) => { stored[k] = v; }};
globalThis.Notification = class { constructor(t, o) { notes.push([t, o.body]); }
  static get permission() { return permission; } static async requestPermission() { asked++; permission = 'granted'; return permission; } };
const T = s => s, S = {state: null};
let rendered = 0; const renderJob = () => { rendered++; };
const STAGE = {need_power: 'Press the PS5 power button', key_queue_wait: 'Waiting in the GarlicSaves queue',
  waiting_console: 'Waiting for Data Transfer on the PS5', transferring: 'Sending your save'};
""" + '%s' + r"""
const run = o => Object.assign({id: 7, kind: 'upload', status: 'running'}, o);
const out = {};
// the title: running, files, a long wait, then the end while hidden and once seen
jobAlerts(run({stage: 'key_queue_wait'})); out.queue = document.title;
jobAlerts(run({stage: 'transferring', progress: {files: 3, total: 6}})); out.files = document.title;
S.state = {job: run({status: 'done', stage: 'uploaded'})};
document.hidden = true; jobAlerts(S.state.job); out.doneHidden = document.title;
document.hidden = false; listener(); out.doneSeen = document.title;
jobAlerts({kind: 'upload', status: 'idle'}); out.idle = document.title;
// notifications: off by default, so none
document.hidden = true; jobAlerts(run({id: 8, stage: 'need_power'})); out.offNotes = notes.length;
// turned on (asks the browser once), then: only alert stages and the end, only while hidden, never twice for one state
permission = 'default';
jobAlertsSet(true).then(() => {
  out.asked = asked; out.stored = stored['sg.jobAlerts']; out.rendered = rendered;
  jobAlerts(run({id: 9, stage: 'key_queue_wait'}));          // not an alert stage
  jobAlerts(run({id: 9, stage: 'need_power'}));
  jobAlerts(run({id: 9, stage: 'need_power'}));               // the same state again
  document.hidden = false; jobAlerts(run({id: 9, stage: 'choose_account'}));   // the page is in front
  document.hidden = true; jobAlerts(run({id: 9, status: 'error', stage: 'transferring'}));
  out.notes = notes;
  // the switch in the job box
  out.btnOn = jobAlertsBtn(run({stage: 'need_power'}));
  out.btnDone = jobAlertsBtn(run({status: 'done'}));
  return jobAlertsSet(false);
}).then(() => {
  out.btnOff = jobAlertsBtn(run({stage: 'need_power'}));
  out.storedOff = stored['sg.jobAlerts'];
  permission = 'denied'; out.btnDenied = jobAlertsBtn(run({stage: 'need_power'}));
  delete globalThis.Notification; out.btnNone = jobAlertsBtn(run({stage: 'need_power'}));
  console.log(JSON.stringify(out));
});
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Alerts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = None
        if START not in JS:
            return
        out = subprocess.run(['node', '-e', SCRIPT % part()], capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr)
        cls.r = json.loads(out.stdout)

    def setUp(self):
        self.assertIsNotNone(self.r, 'ui/app.js has no job-alerts section')

    def test_the_title_says_where_the_job_is(self):
        self.assertEqual(self.r['queue'], 'Waiting in the GarlicSaves queue · Save Garage')
        self.assertEqual(self.r['files'], 'File 3 of 6 · Save Garage')
        self.assertEqual(self.r['doneHidden'], 'Done · Save Garage')    # waits in the title until the page is seen
        self.assertEqual(self.r['doneSeen'], 'Save Garage')
        self.assertEqual(self.r['idle'], 'Save Garage')

    def test_notifications_only_when_turned_on_and_needed(self):
        self.assertEqual(self.r['offNotes'], 0)                        # off by default
        self.assertEqual((self.r['asked'], self.r['stored'], self.r['rendered']), (1, '1', 1))
        self.assertEqual(self.r['notes'], [['Save Garage', 'Press the PS5 power button'], ['Save Garage', 'Didn’t work']])

    def test_the_switch(self):
        self.assertIn('data-act="job-alerts" data-on="0">Turn off', self.r['btnOn'])
        self.assertEqual(self.r['btnDone'], '')                         # only while a job runs
        self.assertIn('data-act="job-alerts" data-on="1">Notify me when this needs me or is done', self.r['btnOff'])
        self.assertEqual(self.r['storedOff'], '0')
        self.assertEqual(self.r['btnDenied'], '')                       # blocked in the browser: no button that does nothing
        self.assertEqual(self.r['btnNone'], '')                         # no notifications in this browser

    def test_the_page_uses_them(self):
        render = JS[JS.index('  function renderJob() {'):]
        render = render[:render.index('\n  }\n') + 4]
        self.assertIn('    jobAlerts(job);\n    renderStall();', render)
        self.assertIn('${jobAlertsBtn(job)}', render)
        self.assertIn("if (a === 'job-alerts') { jobAlertsSet(b.dataset.on === '1'); return; }", JS)


if __name__ == '__main__':
    unittest.main()
