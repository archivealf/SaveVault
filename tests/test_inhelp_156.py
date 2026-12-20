"""In-app help and clearer error links (1.56.0, branch inhelp-156).

The error cards and the key steps (Sign in, Pair, Download, Edit, Send back) each carry a short link out to the exact
savegarage.dev guide or FAQ section, mirroring the Discord helper's anchors. These tests check the topic -> URL map
resolves to the right page for the recurring error cases and the steps, that the error card renders the guide link, and
that both new link strings exist in all 14 language files with no em dash."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
I18N = ROOT / 'ui' / 'i18n'
LANGS = ['de', 'nl', 'fr', 'es', 'pt-BR', 'it', 'pl', 'ru', 'ar', 'ja', 'ko', 'zh-CN', 'zh-TW', 'tr']
NEW_STRINGS = ['Read more on savegarage.dev', 'See this step on savegarage.dev']

# the recurring errors the branch set out to cover: error code -> the exact page its card must link to
EXPECTED_ERR = {
    'pair_failed': 'https://savegarage.dev/faq#ce-112025-1',           # pairing not found / CE-112025-1
    'ps5_auth_timeout': 'https://savegarage.dev/guide#download',       # 0x12 and the power step
    'power_closed': 'https://savegarage.dev/guide#download',
    'upload_stalled': 'https://savegarage.dev/guides/send-back#nw-errors',   # send-back NW-10225x
    'upload_failed': 'https://savegarage.dev/guides/send-back#nw-errors',
    'decrypt_failed': 'https://savegarage.dev/guides/send-back#garlicsaves', # GarlicSaves busy/down
    'key_rate_limited': 'https://savegarage.dev/guides/send-back#garlicsaves',
    'garlic_unreachable': 'https://savegarage.dev/guide#sign-in',      # decryption service / sign-in reach
    'save_item_limit': 'https://savegarage.dev/guides/money#limits',   # item limit
    'xbox_cloud_locked': 'https://savegarage.dev/guide#xbox',          # Xbox cloud lock (409)
    'xbox_cloud_changed': 'https://savegarage.dev/faq#xbox-cloud-changed',   # "save changed"
    'xbox_not_jsav': 'https://savegarage.dev/guide#troubleshooting',   # not JSAV
    'permission': 'https://savegarage.dev/guide#linux-notes',          # Linux
}
EXPECTED_STEPS = {
    'signin': 'https://savegarage.dev/guide#sign-in',
    'pair': 'https://savegarage.dev/guide#pair',
    'download': 'https://savegarage.dev/guide#download',
    'edit': 'https://savegarage.dev/guide#edit',
    'send': 'https://savegarage.dev/guides/send-back#send',
}

NODE = r"""
const GUIDE_SITE = 'https://savegarage.dev';
%s
%s
const guideUrl = topic => GUIDE[topic] ? GUIDE_SITE + GUIDE[topic] : '';
const err = {};
for (const code of Object.keys(GUIDE_ERR)) err[code] = guideUrl(GUIDE_ERR[code]);
const steps = {};
for (const t of ['signin','pair','download','edit','send']) steps[t] = guideUrl(t);
console.log(JSON.stringify({err, steps}));
"""


def literal(name):
    """The `const NAME = { ... };` object literal text from app.js (single level, no nested braces)."""
    m = re.search(r'const %s = (\{[^{}]*\});' % re.escape(name), UI, re.S)
    assert m, name
    return 'const %s = %s;' % (name, m.group(1))


class GuideLinks(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
    def test_error_cards_resolve_to_the_right_page(self):
        out = json.loads(nodescript.run(['node', '-e', NODE % (literal('GUIDE'), literal('GUIDE_ERR'))],
                                        capture_output=True, text=True, check=True).stdout)
        for code, url in EXPECTED_ERR.items():
            self.assertEqual(out['err'].get(code), url, code)
        for topic, url in EXPECTED_STEPS.items():
            self.assertEqual(out['steps'].get(topic), url, topic)
        # every mapped error resolves to a real savegarage.dev page (no empty URL from a typo in a topic key)
        for code, url in out['err'].items():
            self.assertTrue(url.startswith('https://savegarage.dev/'), (code, url))

    def test_card_renders_the_guide_link(self):
        # problemOf fills p.guide from the code; problemCard puts the guide link in the action row
        self.assertIn('p.guide ||= GUIDE_ERR[raw] || GUIDE_ERR[code]', UI)
        self.assertIn("p.guide && !opts.noHelp ? guideLink(p.guide) : ''", UI)
        # the link opens savegarage.dev in the browser, not in the app, and is safe
        self.assertIn("const guideLink = (topic, text = 'Read more on savegarage.dev')", UI)
        self.assertIn('href="${u}" target="_blank" rel="noopener noreferrer"', UI)

    def test_key_steps_carry_the_affordance(self):
        for topic in EXPECTED_STEPS:
            self.assertIn("stepGuide('%s')" % topic, UI, topic)

    def test_firewall_and_garlicsaves_cards_link_out(self):
        # the Windows Firewall cards (built outside problemOf) carry the firewall guide explicitly
        self.assertEqual(UI.count("guide: 'firewall'"), 2)
        # the "GarlicSaves is busy" callout links to the GarlicSaves messages page (or sign-in when unreachable)
        self.assertRegex(UI, r"guideLink\(k\.why === 'unreachable' \? 'signin' : 'garlicsaves'\)")


class Strings(unittest.TestCase):
    def test_new_strings_in_all_thirteen_languages(self):
        self.assertEqual(len(sorted(I18N.glob('*.json'))), 15)
        for code in LANGS:
            d = json.loads((I18N / (code + '.json')).read_text(encoding='utf-8'))
            for s in NEW_STRINGS:
                self.assertIn(s, d, (code, s))
                self.assertTrue(d[s].strip(), (code, s))
                self.assertNotIn('—', d[s], (code, s))      # no em dash in user-facing text
                self.assertIn('savegarage.dev', d[s], (code, s))  # the domain is kept, not translated away


if __name__ == '__main__':
    unittest.main()
