# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0, supportvip-160: VIP beside Support. The Support dialog (panel) and the Done screen's support card show an "Or
get VIP" block under the tip choices: what VIP on the Save Garage Discord is, its price, that it doesn't speed up
decryption or change any queue, and a Get VIP link to savegarage.dev/vip that opens in the browser like the tips. The
Help answer "How can I support Save Garage?" says so in one line. The masthead has a VIP pill beside the Support heart
and the footer a Get VIP link beside "Support the project", both links to savegarage.dev/vip. The once-per-version
question after a send-back offers Support Save Garage and Get VIP, with Not now where the keyboard starts. When the
question and the Edit-home nudge come up is unchanged. Every new text is in all 14 languages.

Runs the page's own supportBody and supportCard in Node."""
import json
import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
HTML = (ROOT / 'ui' / 'index.html').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')

VIP_URL = 'https://savegarage.dev/vip'
LABEL = 'Or get VIP'
WHAT = 'VIP on the Save Garage Discord: the VIP role with its own icon, GIFs in chat and an exclusive VIP chat. £15, paid once.'
NO_SPEED = 'It’s a way to support Save Garage: it doesn’t speed up decryption or change any queue.'
BUTTON = 'Get VIP'
HELP_LINE = ('You can also get VIP on the Save Garage Discord, £15 paid once, with Get VIP below. It’s a way to support Save '
             'Garage: it doesn’t speed up decryption or change any queue.')
PILL_NAME = 'Get VIP on the Save Garage Discord'
NEW_TEXTS = (LABEL, WHAT, NO_SPEED, BUTTON, HELP_LINE, PILL_NAME)
OUT = 'target="_blank" rel="noopener noreferrer"'


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


CODE = cut(APP, '  const SUPPORT_URL = ', '  // the dialog is in the page only while it is open')
HARNESS = r"""
const S = {state: {version: '1.60.0'}};
const ic = (id, flip) => `<svg class="icon" aria-hidden="true"><use href="#i-${id}"/></svg>`;
const running = () => false;
%s
console.log(JSON.stringify({panel: supportBody('panel'), ask: supportBody('ask'), card: supportCard()}));
"""


def render():
    r = nodescript.run([NODE, '-e', HARNESS % CODE], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr or r.stdout)
    return json.loads(r.stdout.strip().splitlines()[-1])


def vip_block(html):
    i = html.index('<div class="vip-pick"')
    return html[i:html.index('</div></div>', i) + len('</div></div>')]


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Rendered(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = render()

    def check_block(self, html, label_id):
        self.assertEqual(html.count('class="vip-pick"'), 1)
        self.assertLess(html.index('class="tip-pick"'), html.index('class="vip-pick"'))     # under the tips
        b = vip_block(html)
        self.assertIn(f'role="group" aria-labelledby="{label_id}"', b)
        self.assertIn(f'<p class="tip-label" id="{label_id}">{LABEL}</p>', b)
        self.assertIn(f'<p class="vip-text">{WHAT}</p>', b)
        self.assertIn(f'<p class="vip-text">{NO_SPEED}</p>', b)
        links = re.findall(r'<a [^>]*>', b)
        self.assertEqual(len(links), 1)
        a = links[0]
        self.assertIn(f'href="{VIP_URL}"', a)
        self.assertIn('target="_blank" rel="noopener noreferrer"', a)                     # the browser, like the tips
        self.assertIn('data-act="vip"', a)
        self.assertIn(f'{BUTTON}</a>', b)
        self.assertEqual(re.findall(r'https?://[^"\s<]+', b), [VIP_URL])                 # savegarage.dev only
        self.assertNotRegex(b, r'(?i)garlic|priority|faster|skip')
        self.assertNotIn('—', b)

    def test_the_support_dialog_shows_vip_under_the_tips(self):
        self.check_block(self.out['panel'], 'vip-label-dialog')

    def test_the_done_card_shows_vip_under_the_tips(self):
        self.check_block(self.out['card'], 'vip-label-card')

    def test_the_send_back_question_offers_support_and_vip(self):
        ask = self.out['ask']
        self.assertIn('Your save is back on the PS5', ask)
        self.assertNotIn('vip-pick', ask)                                                 # the buttons, not the panel's block
        acts = re.findall(r'<(button|a) [^>]*data-act="([^"]+)"[^>]*>', ask)
        self.assertEqual([a for _, a in acts], ['support-open', 'vip', 'support-later'])
        self.assertIn('Support Save Garage</button>', ask)
        vip = re.search(r'<a [^>]*data-act="vip"[^>]*>', ask).group(0)
        self.assertIn(f'href="{VIP_URL}"', vip)
        self.assertIn(OUT, vip)
        self.assertIn(f'{BUTTON}</a>', ask)
        self.assertIn('Not now</button>', ask)
        self.assertEqual(ask.count('data-first'), 1)                                      # Not now, where the keyboard starts
        self.assertRegex(ask, r'<button [^>]*data-act="support-later" data-first>Not now</button>')
        self.assertNotRegex(ask, r'(?i)garlic|priority')


class Masthead(unittest.TestCase):
    def test_the_vip_pill_is_beside_the_support_heart(self):
        side = HTML[HTML.index('<div class="mast-side">'):HTML.index('<nav class="route"')]
        sup, vip = side.index('id="support-pill"'), side.index('id="vip-pill"')
        self.assertLess(sup, vip)
        self.assertEqual(side[side.index('</button>', sup):vip].count('<button'), 0)        # nothing between them
        pill = re.search(r'<a [^>]*id="vip-pill"[^>]*>.*?</a>', side).group(0)
        self.assertIn('class="mast-pill"', pill)
        self.assertIn(f'href="{VIP_URL}"', pill)
        self.assertIn(OUT, pill)
        self.assertIn('data-act="vip"', pill)
        self.assertIn(f'aria-label="{PILL_NAME}"', pill)
        self.assertIn(f'title="{PILL_NAME}"', pill)
        self.assertIn('<use href="#i-gem"/>', pill)
        self.assertIn('<span class="mast-pill-label" data-no-i18n>VIP</span>', pill)
        self.assertIn('id="support-pill" type="button" data-act="support"', side)           # Support still opens the dialog

    def test_the_footer_has_get_vip_beside_support(self):
        foot = HTML[HTML.index('<footer'):]
        i = foot.index('data-act="support"')
        link = re.search(r'<a [^>]*data-act="vip"[^>]*>.*?</a>', foot[i:]).group(0)
        self.assertIn(f'href="{VIP_URL}"', link)
        self.assertIn(OUT, link)
        self.assertTrue(link.endswith(f'{BUTTON}</a>'))

    def test_the_pill_fits_a_phone_and_is_a_plain_link(self):
        self.assertIn('a.mast-pill { text-decoration: none; }', CSS)
        phone = CSS[CSS.index('#support-pill .mast-pill-label { position: absolute;'):]
        phone = phone[:phone.index('}\n/* Clickable')]
        self.assertIn('#vip-pill { position: relative; z-index: 1; inset: auto; width: 2rem; padding: 0; justify-content: center; }', phone)
        self.assertIn('#vip-pill .mast-pill-label { position: absolute; width: 1px; height: 1px;', phone)


class Source(unittest.TestCase):
    def test_help_answer_mentions_vip_in_one_line(self):
        help_tips = cut(APP, "      ['tips', 'How can I support Save Garage?',", ']]]];')
        self.assertEqual(help_tips.count(HELP_LINE), 1)
        self.assertIn(f'href="{VIP_URL}" target="_blank" rel="noopener noreferrer" data-act="vip"', help_tips)
        self.assertIn(f'{BUTTON}</a>', help_tips)

    def test_the_vip_link_counts_as_following_a_tip(self):
        self.assertIn("if (a === 'tip' || a === 'vip' || a === 'roles') {", APP)
        h = cut(APP, "if (a === 'tip' || a === 'vip' || a === 'roles') {", "if (b.tagName === 'A') return;")
        self.assertIn('supportSeen();', h)
        self.assertIn("if (b.closest('dialog')) setTimeout(supportClose);", h)

    def test_the_nudge_and_the_question_keep_their_timing(self):
        self.assertIn("const supportNudgeShow = () => { const v = S.state?.version, p = prefs(); return !!(v && p && "
                      "!firstRun() && !running() && p.nudged !== v && p.asked !== v); };", APP)
        self.assertIn('const SUPPORT_WAIT = 3800;', APP)
        self.assertNotIn('vip', cut(APP, '  const supportNudge = () =>', "  // the dialog's content:").lower())

    def test_styles(self):
        for sel in ('.vip-pick {', '.vip-pick > * {', '.vip-text {'):
            self.assertIn(sel, CSS)

    def test_no_em_dash_and_no_other_service_in_the_new_texts(self):
        for t in NEW_TEXTS:
            self.assertNotIn('—', t)
            self.assertNotRegex(t, r'(?i)garlic|priority')


class Translations(unittest.TestCase):
    def test_every_language_has_every_new_text(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in NEW_TEXTS:
                with self.subTest(lang=code, key=k[:30]):
                    v = d.get(k)
                    self.assertTrue(v and v.strip())
                    self.assertNotEqual(v, k)                                            # translated, not English
                    if 'VIP' in k:
                        self.assertIn('VIP', v)
                    self.assertEqual('£15' in v, '£15' in k)                              # the price as it is
                    if 'Save Garage' in k:
                        self.assertIn('Save Garage', v)
                    if 'Discord' in k:
                        self.assertIn('Discord', v)
                    self.assertNotIn('—', v)
                    self.assertNotIn('–', v)
                    self.assertNotRegex(v, r'(?i)garlic|priority|https?:')


if __name__ == '__main__':
    unittest.main()
