# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.64.0, crsupport-164: Custom Roles beside Support and VIP. The Support dialog (panel) and the Done screen's support
card show an "Or get a custom role" block under the VIP block: what a custom role on the Save Garage Discord is (your
own name and colour, cosmetic only with no extra permissions), its price, that it doesn't speed up decryption or change
any queue, and a Get a custom role link to savegarage.dev/custom-roles that opens in the browser like the tips and VIP.
The Help answer "How can I support Save Garage?" says so in one line. The VIP and tip options are unchanged, and the
once-per-version question after a send-back does not show the new block. Every new text is in all 15 languages.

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
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')

ROLES_URL = 'https://savegarage.dev/custom-roles'
LABEL = 'Or get a custom role'
WHAT = 'A custom role on the Save Garage Discord: your own name and colour, cosmetic only with no extra permissions. £10, paid once.'
NO_SPEED = 'It’s a way to support Save Garage: it doesn’t speed up decryption or change any queue.'
BUTTON = 'Get a custom role'
HELP_LINE = ('Or get a custom role on the Save Garage Discord, £10 paid once, with Get a custom role below: your own name '
             'and colour, cosmetic only with no extra permissions. It’s a way to support Save Garage: it doesn’t speed up '
             'decryption or change any queue.')
NEW_TEXTS = (LABEL, WHAT, BUTTON, HELP_LINE)
OUT = 'target="_blank" rel="noopener noreferrer"'


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


CODE = cut(APP, '  const SUPPORT_URL = ', '  // the dialog is in the page only while it is open')
HARNESS = r"""
const S = {state: {version: '1.64.0'}};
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


def roles_block(html):
    i = html.index('<div class="roles-pick"')
    return html[i:html.index('</div></div>', i) + len('</div></div>')]


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Rendered(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = render()

    def check_block(self, html, label_id):
        self.assertEqual(html.count('class="roles-pick"'), 1)
        self.assertEqual(html.count('class="vip-pick"'), 1)                               # VIP still there, unchanged
        self.assertLess(html.index('class="vip-pick"'), html.index('class="roles-pick"'))  # under the VIP block
        b = roles_block(html)
        self.assertIn(f'role="group" aria-labelledby="{label_id}"', b)
        self.assertIn(f'<p class="tip-label" id="{label_id}">{LABEL}</p>', b)
        self.assertIn(f'<p class="vip-text">{WHAT}</p>', b)
        self.assertIn(f'<p class="vip-text">{NO_SPEED}</p>', b)
        self.assertIn('cosmetic only', b)                                                 # honest: cosmetic, no permissions
        links = re.findall(r'<a [^>]*>', b)
        self.assertEqual(len(links), 1)
        a = links[0]
        self.assertIn(f'href="{ROLES_URL}"', a)
        self.assertIn(OUT, a)                                                             # the browser, like the tips and VIP
        self.assertIn('data-act="roles"', a)
        self.assertIn(f'{BUTTON}</a>', b)
        self.assertEqual(re.findall(r'https?://[^"\s<]+', b), [ROLES_URL])                # savegarage.dev only
        self.assertNotRegex(b, r'(?i)garlic|priority|faster|skip')
        self.assertNotIn('—', b)

    def test_the_support_dialog_shows_custom_roles_under_vip(self):
        self.check_block(self.out['panel'], 'roles-label-dialog')

    def test_the_done_card_shows_custom_roles_under_vip(self):
        self.check_block(self.out['card'], 'roles-label-card')

    def test_the_send_back_question_does_not_show_the_roles_block(self):
        self.assertNotIn('roles-pick', self.out['ask'])


class Source(unittest.TestCase):
    def test_help_answer_mentions_custom_roles_in_one_line(self):
        help_tips = cut(APP, "      ['tips', 'How can I support Save Garage?',", ']]]];')
        self.assertEqual(help_tips.count(HELP_LINE), 1)
        self.assertIn(f'href="{ROLES_URL}" target="_blank" rel="noopener noreferrer" data-act="roles"', help_tips)
        self.assertIn(f'{BUTTON}</a>', help_tips)

    def test_the_roles_link_counts_as_following_a_tip(self):
        self.assertIn("if (a === 'tip' || a === 'vip' || a === 'roles') {", APP)
        h = cut(APP, "if (a === 'tip' || a === 'vip' || a === 'roles') {", "if (b.tagName === 'A') return;")
        self.assertIn('supportSeen();', h)
        self.assertIn("if (b.closest('dialog')) setTimeout(supportClose);", h)

    def test_the_roles_url_is_the_one_place_it_points(self):
        self.assertEqual(APP.count(ROLES_URL), 2)                                         # the rolesChoice const and the Help link

    def test_styles(self):
        self.assertIn('.roles-pick', CSS)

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
                    self.assertNotEqual(v, k)                                             # translated, not English
                    self.assertEqual('£10' in v, '£10' in k)                              # the price as it is
                    if 'Save Garage' in k:
                        self.assertIn('Save Garage', v)
                    if 'Discord' in k:
                        self.assertIn('Discord', v)
                    self.assertNotIn('—', v)
                    self.assertNotIn('–', v)
                    self.assertNotRegex(v, r'(?i)garlic|priority|https?:')


if __name__ == '__main__':
    unittest.main()
