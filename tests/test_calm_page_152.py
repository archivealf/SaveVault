"""1.52.0: a calmer page. One main action a step, the options most people never need folded under it (and kept open
once opened), long help in two lines with More help, one warning callout in view at a time, Step N of M with what comes
next, and errors that start with what to do. Static checks on ui/app.js, ui/styles.css and the 14 translations; no
browser."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
XB = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

NEW = ['Step {0} of {1}', 'Next:', 'More help', 'Less help', 'Why?', 'Advanced options', 'If sending fails', 'Show the saves',
       'Open a save on this computer', 'What you can change', 'What a re-pack does',
       'Check your internet connection, then try again. The decryption service (garlicsaves.com) can’t be reached.',
       'Go back to the PS5 home screen and try again. The power-button wait timed out.',
       'Wait a minute and try again. GarlicSaves’ key service didn’t answer in time, because its worker consoles are busy. Nothing is wrong with your PS5 or Save Garage.',
       'Wait a few minutes, then try again. GarlicSaves’ servers are down or overloaded right now. Nothing is wrong with your PS5 or Save Garage.',
       'Go back to the PS5 home screen, make sure no other tool is using Data Transfer, and try again. The PS5 didn’t answer.',
       'Wait a minute and try again. GarlicSaves is getting too many requests right now, so it is briefly limiting them. Nothing is wrong with your PS5 or Save Garage.']


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


class CalmPage(unittest.TestCase):
    def test_folds_are_kept_across_starts(self):
        self.assertIn("const KEEP_KEY = 'save-garage-open';", JS)
        self.assertIn('localStorage.setItem(KEEP_KEY, JSON.stringify(S.keep))', JS)
        self.assertIn('JSON.parse(localStorage.getItem(KEEP_KEY))', JS)

    def test_one_main_action_a_step(self):
        connect = between('function viewPSConnect()', 'const CAPS = [')
        self.assertIn('localFold()', connect)
        self.assertNotIn('openLocal()', connect)
        self.assertIn('<details class="caps" data-keep="caps"', connect)
        download = between('function viewDownload()', 'function overallOf(s)')
        self.assertIn("advanced('dlAdvanced', S.reuse,", download)
        self.assertIn('localFold()', download)
        pair = between('function viewPair()', '// Windows Firewall and pairing')
        self.assertIn("advanced('pairAdvanced', !keep || !!st.reachOut?.on,", pair)   # 1.60.0: open when Reach out to the PS5 is on (#333)
        # the picker's own upload is no longer a second primary button
        self.assertNotIn('btn small primary file-btn', JS)

    def test_send_options_fold_but_open_when_on(self):
        send = between('function viewSend()', 'const stallSlot')
        self.assertIn("advanced('sendAdvanced', S.ipv4 || !!st.console?.sendIpv4 || S.globalIpv6 || S.overwrite || !!st.reachOut?.on,", send)
        self.assertIn("'If sending fails')", send)
        for attr in ('data-ipv4-send', 'data-global-ipv6', 'data-overwrite-send'):
            self.assertLess(send.index("advanced('sendAdvanced'"), send.index(attr))
        self.assertLess(send.index('sendMusts(total)'), send.index("advanced('sendAdvanced'"))

    def test_musts_are_short_with_why(self):
        musts = between('const sendMusts', '// after a send-back')
        self.assertEqual(musts.count('class="why"'), 3)         # the power button, User data, Close GTA VI
        self.assertIn('Delete them on the PS5 first, then send again.</span>', musts)   # 0 of N files keeps its answer
        self.assertIn('data-act="musts-why"', musts)
        self.assertIn('.send-musts:not(.is-why) .why { display: none; }', CSS)

    def test_long_help_and_one_warning(self):
        self.assertIn('function clampLong()', JS)
        self.assertIn('function foldWarnings()', JS)
        skip = between('const CLAMP_SKIP', ';\n')
        for part in ('.callout', '[data-job]', '.send-musts'):
            self.assertIn(part, skip)                           # safety callouts and job boxes are never shortened
        # errors stay in view, and (1.56.0) don't delete yet; 1.57.1: the Send back step's I understand tick box (and any
        # callout with a tick box) and the save-ready card are never folded
        self.assertIn("'.info, .ok, [role=\"alert\"], .key-busy, [data-send-safe], [data-send-prep]'", JS)
        self.assertIn("!el.querySelector('input[type=\"checkbox\"], input[type=\"radio\"]')", JS)
        self.assertIn('.is-clamped {', CSS)

    def test_errors_put_details_under_show_details(self):
        job = between('function renderJob()', '// for an error a sign-in fixes')
        self.assertNotIn('<div class="detail">${esc(detail)}</div>', job)
        self.assertNotIn('<div class="detail">${esc(err.detail)}</div>', job)
        self.assertIn("jobProblem({...job.error, slot: job.error?.slot || job.slotFile, log: job.log || []}", job)   # 1.53.0: a problem card, its Show details

    def test_step_chip(self):
        self.assertIn('Step ${i + 1} of ${steps.length}', JS)
        self.assertEqual(JS.count('${stepChip('), 7)          # Connect, Sign in, Pair, Download and three Send back screens
        self.assertEqual(len(re.findall(r'chip">Step [1-6] of 6<', XB)), 6)

    def test_every_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW:
            self.assertNotIn('—', text)
            for code, d in LANGS.items():
                self.assertTrue(d.get(text), (code, text))
                self.assertNotIn('—', d[text])
                self.assertEqual(sorted(re.findall(r'\{\d\}', text)), sorted(re.findall(r'\{\d\}', d[text])), (code, text))


if __name__ == '__main__':
    unittest.main()
