# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Join Discord (1.62.0, discordtab-162; the owner: "a join discord tab aswell"): a pill in the masthead opens a page of
its own (a SIDE view, like Help and Credits) with the community line, the invite, where to go for help, ideas and the
status channel, and a safety note.

- The masthead: the pill beside Help (Support and VIP still side by side), the Discord mark in the sprite, lit while the
  page is open, the mark alone on a phone, in the row rather than the corner.
- The page under Node: the invite is discord-invite.js's (the vanity, or the permanent invite when the vanity is gone),
  tagged data-sg-discord so SGDiscord updates it, opened in a new window (the desktop apps' system browser); channel
  names kept out of translation; no other link on the page.
- Find a feature finds it for discord, community, support, help chat and the like, in English and in every language.
- Every word the page and the pill show is in all 14 languages, with no em dash.
- The desktop apps (where their sources are on this machine) hand target=_blank links to the system browser."""
import html.parser
import json
import pathlib
import re
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nodescript  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
HTML = (ROOT / 'ui' / 'index.html').read_text(encoding='utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text(encoding='utf-8')
INVITE_JS = ROOT / 'ui' / 'discord-invite.js'
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
I18N = {c: json.loads((ROOT / 'ui' / 'i18n' / f'{c}.json').read_text(encoding='utf-8')) for c in LANGS}
VANITY, FALLBACK = 'https://discord.gg/savegarage', 'https://discord.gg/7EMQKtMX48'
OUT = 'target="_blank" rel="noopener noreferrer"'
DESKTOP = pathlib.Path('/home/helm/projects/gta-6-save/desktop')
WORDS = ('discord community server chat help chat live help support forum ask a question talk to people join invite link '
         'feature requests idea ideas suggest status down outage not working share outfits cars saves updates news')
NEW = ('Join Discord', 'Community', 'Join the Save Garage Discord',
       'The Save Garage community: get help, share outfits, cars and saves, ask for features, and see updates and the live status channel.',
       'Join the Discord', 'Opens in your browser.', 'Where to go', 'Need help?',
       'Post in the support channels: this one for the app itself, or the one for your topic, like cars or outfits. Say what you tried and what you see.',
       'Have an idea?', 'Ask for a feature there, and see what others have asked for.', 'Is something down?',
       'The status channel shows live whether GarlicSaves and Save Garage’s own services are up.', 'Stay safe.',
       'Save Garage staff never DM you first asking for money or logins, and never ask you to paste commands. Anyone who does isn’t staff: don’t reply, and tell a moderator.',
       'Ask for help on Discord', WORDS)


def cut(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


class Texts(html.parser.HTMLParser):
    """The texts i18n.js translates in a piece of markup: text nodes and title/aria-label/alt, outside data-no-i18n."""
    VOID = {'br', 'img', 'input', 'hr', 'meta', 'link', 'use', 'source'}

    def __init__(self):
        super().__init__()
        self.stack, self.out = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        skip = 'data-no-i18n' in a or (self.stack and self.stack[-1])
        if not skip:
            self.out += [a[k] for k in ('title', 'aria-label', 'alt') if a.get(k)]
        if tag not in self.VOID:
            self.stack.append(bool(skip))

    def handle_endtag(self, tag):
        if tag not in self.VOID and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        t = ' '.join(data.split())
        if t and re.search('[A-Za-z]{2}', t) and not (self.stack and self.stack[-1]):
            self.out.append(t)


def texts(markup):
    p = Texts()
    p.feed(markup)
    return p.out


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8'), inviteJs = fs.readFileSync(process.argv[2], 'utf8');
const T = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const out = {};
// discord-invite.js as the page loads it, with a localStorage, a fetch and the links it updates
function invite(ok) {
  const store = new Map(), links = [{href: '', setAttribute(k, v) { this[k] = v; }}];
  const g = {localStorage: {getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, v)},
    document: {readyState: 'loading', addEventListener() {}, querySelectorAll: q => q === 'a[data-sg-discord]' ? links : []},
    fetch: async () => ({ok}), JSON, Date, Promise};
  g.globalThis = g;
  vm.runInNewContext(inviteJs, g);
  return {D: g.SGDiscord, links};
}
const view = js.slice(js.indexOf('  // ---- Join Discord (1.62.0'), js.indexOf('  // ---- end Join Discord'));
function page(D) {
  const ctx = {esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
    ic: (n, f) => `<svg class="icon${f ? ' icon--flip' : ''}" aria-hidden="true"><use href="#i-${n}"/></svg>`,
    window: {SGDiscord: D}};
  vm.runInNewContext("const dcInvite = () => (window.SGDiscord ? window.SGDiscord.url() : 'https://discord.gg/savegarage');\n" + view + '\nthis.out = viewDiscord();', ctx);
  return ctx.out;
}
(async () => {
  const live = invite(true), dead = invite(false);
  out.page = page(live.D);
  out.noScript = page(undefined);
  out.resolvedLive = await live.D.resolve();
  out.resolvedDead = await dead.D.resolve();
  out.linkDead = dead.links[0].href;
  out.pageDead = page(dead.D);
  // Find a feature, from its list to its search, with the page's words in one language (T: {lang: dict})
  const find = js.slice(js.indexOf('  const W_EDIT = '), js.indexOf('  let findDlg = null'));
  out.find = {};
  for (const [lang, dict] of Object.entries(T)) {
    const ctx = {HELP: [], T: s => (dict[s] ?? s), String, Object, Array, Number, JSON, Math};
    vm.runInNewContext(find + '\nthis.f = findResults; this.FIND = FIND;', ctx);
    out.find[lang] = {};
    for (const q of dict.__queries) out.find[lang][q] = ctx.f(q).slice(0, 8).map(e => [e.t, JSON.stringify(e.go)]);
  }
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
"""


def first_word_but_discord(s):
    return next(w for w in s.split() if w != 'discord')


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile, os
        dicts = {'en': {'__queries': ['discord', 'community', 'support', 'help chat', 'discord server', 'feature requests',
                                      'status down', 'outage', 'invite']}}
        for c in LANGS:
            d = {k: I18N[c][k] for k in NEW}
            local = I18N[c][WORDS].split()
            # the language's own words: its word for community, its title for the page, and its help-chat words
            d['__queries'] = [first_word_but_discord(I18N[c][WORDS]), I18N[c]['Join Discord'].lower(), local[-1], 'discord']
            dicts[c] = d
        with tempfile.TemporaryDirectory() as td:
            f = os.path.join(td, 'T.json')
            with open(f, 'w', encoding='utf-8') as fh:
                json.dump(dicts, fh, ensure_ascii=False)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), str(INVITE_JS), f],
                                  capture_output=True, text=True, timeout=120)
        if proc.returncode:
            raise AssertionError(proc.stderr)
        cls.r = json.loads(proc.stdout)
        cls.dicts = dicts

    def test_the_join_button_is_the_tagged_invite_in_a_new_window(self):
        p = self.r['page']
        btn = re.findall(r'<a [^>]*data-sg-discord[^>]*>', p)
        self.assertEqual(len(btn), 1)
        self.assertIn('class="btn primary"', btn[0])
        self.assertIn(f'href="{VANITY}"', btn[0])
        self.assertIn(OUT, btn[0])
        self.assertIn('<span>Join the Discord</span>', p)
        self.assertIn('<use href="#i-discord"/>', p)
        self.assertIn('Opens in your browser.', p)
        self.assertEqual(p.count('class="btn primary"'), 1)                      # one primary on the page
        self.assertIn(f'href="{VANITY}"', self.r['noScript'])                   # discord-invite.js not loaded yet

    def test_the_invite_fails_over_to_the_permanent_one(self):
        self.assertEqual(self.r['resolvedLive'], VANITY)
        self.assertEqual(self.r['resolvedDead'], FALLBACK)
        self.assertEqual(self.r['linkDead'], FALLBACK)                          # tagged links updated in place
        self.assertIn(f'href="{FALLBACK}" data-sg-discord', self.r['pageDead'])  # and the page drawn after uses it

    def test_no_other_link_on_the_page(self):
        urls = set(re.findall(r'https?://[^"\'\s<>]+', self.r['page']))
        self.assertEqual(urls, {VANITY})
        view = cut(APP, '  // ---- Join Discord (1.62.0', '  // ---- end Join Discord')
        self.assertEqual(set(re.findall(r'https?://[^"\'\s<>`)]+', view)), set())   # the URL only from dcInvite()
        self.assertIn('${esc(dcInvite())}', view)

    def test_what_the_page_says(self):
        p = self.r['page']
        self.assertIn('<h1 id="dc-h">Join the Save Garage Discord</h1>', p)
        self.assertIn('The Save Garage community: get help, share outfits, cars and saves, ask for features, and see updates and the live status channel.', p)
        for h, chan in (('Need help?', '#general-support'), ('Have an idea?', '#feature-requests'), ('Is something down?', '#service-status')):
            self.assertRegex(p, rf'<h3>{re.escape(h)}</h3><p class="dc-chan" data-no-i18n>{re.escape(chan)}</p><p>')
        self.assertEqual(p.count('<li class="dc-place">'), 3)
        self.assertIn('<div class="callout danger dc-safe"><strong>Stay safe.</strong> <span>Save Garage staff never DM you first asking for money or logins, and never ask you to paste commands.', p)
        self.assertIn('data-act="go" data-view="back">Continue', p)
        self.assertNotIn('—', p)
        self.assertNotIn('–', p)

    def test_every_word_on_the_page_is_translated(self):
        words = set(texts(self.r['page'])) - {'Continue'}
        self.assertTrue(words)
        self.assertLessEqual(words, set(NEW))
        for c in LANGS:
            for w in words | {'Continue'}:
                self.assertTrue(I18N[c].get(w), (c, w))

    def test_find_a_feature_in_english(self):
        f = self.r['find']['en']
        for q in ('discord', 'community', 'support', 'help chat', 'discord server', 'feature requests', 'status down', 'outage', 'invite'):
            titles = [t for t, _ in f[q]]
            self.assertTrue({'Join Discord', 'Ask for help on Discord'} & set(titles), (q, titles))
            go = dict(f[q])[next(t for t in titles if t in ('Join Discord', 'Ask for help on Discord'))]
            self.assertEqual(json.loads(go), {'view': 'discord'})
        self.assertEqual(f['discord'][0][0], 'Join Discord')                   # first for "discord"

    def test_find_a_feature_in_every_language(self):
        for c in LANGS:
            for q, res in self.r['find'][c].items():
                titles = [t for t, _ in res]
                self.assertTrue({'Join Discord', 'Ask for help on Discord'} & set(titles), (c, q, titles))


class Masthead(unittest.TestCase):
    def side(self):
        return HTML[HTML.index('<div class="mast-side">'):HTML.index('<nav class="route"')]

    def test_the_pill_is_beside_help(self):
        side = self.side()
        pill = re.search(r'<button [^>]*id="discord-pill"[^>]*>.*?</button>', side).group(0)
        self.assertIn('class="mast-pill"', pill)
        self.assertIn('type="button" data-act="go" data-view="discord"', pill)
        self.assertIn('<use href="#i-discord"/>', pill)
        self.assertIn('<span class="mast-pill-label">Join Discord</span>', pill)
        self.assertIn('title="Join Discord"', pill)
        h, d, s, v = (side.index(f'id="{x}-pill"') for x in ('help', 'discord', 'support', 'vip'))
        self.assertLess(h, d)
        self.assertLess(d, s)
        self.assertEqual(side[side.index('</button>', h):d].count('<button'), 1)   # nothing between Help and it
        self.assertEqual(side[side.index('</button>', s):v].count('<button'), 0)   # Support and VIP still together

    def test_the_discord_mark_is_in_the_sprite(self):
        sprite = HTML[HTML.index('sprite:start'):HTML.index('sprite:end')]
        self.assertEqual(sprite.count('<symbol id="i-discord" viewBox="0 0 24 24">'), 1)
        self.assertIn('Discord marks from Simple Icons, CC0', sprite)
        self.assertIn('**GitHub and Discord marks** | [Simple Icons](https://simpleicons.org) | CC0', (ROOT / 'CREDITS.md').read_text(encoding='utf-8'))

    def test_lit_while_open_and_a_side_view(self):
        self.assertIn("const SIDE = ['credits', 'help', 'usage', 'discord'];", APP)
        route = cut(APP, '  function renderRoute() {', 'const steps = stepsOf(st);')
        self.assertIn("setAttr($('#help-pill'), 'aria-current', viewFor(st) === 'help' ? 'page' : 'false');", route)
        self.assertIn("setAttr($('#discord-pill'), 'aria-current', viewFor(st) === 'discord' ? 'page' : 'false');", route)
        self.assertIn('usage: viewUsage, discord: viewDiscord})[view]();', APP)
        self.assertIn("const key = view === 'help' || view === 'discord' ? view : [view,", APP)
        self.assertIn("if (!['help', 'credits', 'usage', 'discord'].includes(view)) { clampLong(); foldWarnings(); }", APP)

    def test_help_has_a_way_there(self):
        h = cut(APP, '  function viewHelp() {', '  // a Help link:')
        self.assertIn('<button type="button" class="btn small quiet" data-act="go" data-view="discord">${ic(\'discord\')}Join Discord</button>', h)

    def test_find_entries(self):
        self.assertIn(f"  const DC_WORDS = '{WORDS}';", APP)
        self.assertIn("    ['Join Discord', [], DC_WORDS, {view: 'discord'}],", APP)
        self.assertIn("    ['Ask for help on Discord', [], DC_WORDS, {view: 'discord'}],", APP)

    def test_a_phone_shows_the_mark_alone_in_the_row(self):
        block = cut(CSS, '/* ==== Join Discord (1.62.0', '/* ==== end Join Discord ==== */')
        phone = cut(block, '@media (max-width: 600px) {', '\n}\n')
        self.assertIn('#discord-pill { position: relative; z-index: 1; inset: auto; width: 2rem; padding: 0; justify-content: center; }', phone)
        self.assertIn('#discord-pill .mast-pill-label { position: absolute; width: 1px; height: 1px;', phone)
        self.assertIn(':root[data-theme="light"] :is(#discord-pill, .dc-head .chip) .icon', block)


class Words(unittest.TestCase):
    def test_all_14_languages(self):
        for c in LANGS:
            for k in NEW:
                v = I18N[c].get(k)
                self.assertTrue(v, (c, k[:40]))
                self.assertNotIn('—', v, c)
                self.assertNotIn('–', v, c)
                for name in ('Save Garage', 'GarlicSaves', 'Discord'):
                    if name in k:
                        self.assertIn(name, v, (c, name, k[:40]))
            self.assertIn('discord', I18N[c][WORDS].split(), c)           # "discord" typed as it is still finds it
            self.assertNotEqual(I18N[c][WORDS], WORDS, c)                   # and the language's own words are there

    def test_the_masthead_words(self):
        for t in texts(self.side()):
            for c in LANGS:
                self.assertTrue(I18N[c].get(t), (c, t))

    def side(self):
        return HTML[HTML.index('<div class="mast-side">'):HTML.index('<nav class="route"')]

    def test_no_em_dash_in_the_new_code(self):
        view = cut(APP, '  // ---- Join Discord (1.62.0', '  // ---- end Join Discord')
        block = cut(CSS, '/* ==== Join Discord (1.62.0', '/* ==== end Join Discord ==== */')
        for s in (view, block, WORDS):
            self.assertNotIn('—', s)
            self.assertNotIn('–', s)


@unittest.skipUnless(DESKTOP.is_dir(), 'the desktop apps\' sources are not on this machine')
class Desktop(unittest.TestCase):
    """target=_blank, as the Join the Discord link is, goes to the system browser in both desktop apps."""

    def test_windows_hands_new_windows_and_other_sites_to_the_browser(self):
        f = DESKTOP / 'windows' / 'src' / 'SaveGarage.Desktop' / 'WebHost.cs'
        if not f.is_file():
            self.skipTest('no Windows app source')
        src = f.read_text(encoding='utf-8')
        nw = cut(src, 'core.NewWindowRequested += (_, e) =>', '};')
        self.assertIn('e.Handled = true;', nw)
        self.assertIn('OpenExternal(e.Uri);', nw)
        nav = cut(src, 'core.NavigationStarting += (_, e) =>', '};')
        self.assertIn('e.Cancel = true;', nav)
        self.assertIn('OpenExternal(e.Uri);', nav)
        ext = cut(src, 'public static void OpenExternal(string uri)', '\n    }\n')
        self.assertIn('u.Scheme is not ("http" or "https" or "mailto")', ext)
        self.assertIn('UseShellExecute = true', ext)

    def test_macos_hands_new_windows_and_other_sites_to_the_browser(self):
        f = DESKTOP / 'macos' / 'shell' / 'Sources' / 'WebWindow.swift'
        if not f.is_file():
            self.skipTest('no macOS app source')
        src = f.read_text(encoding='utf-8')
        create = cut(src, 'func webView(_ webView: WKWebView, createWebViewWith', 'return nil')
        self.assertIn('if let url = navigationAction.request.url, !isEngine(url) { openOutside(url) }', create)
        out = cut(src, 'private func openOutside(_ url: URL) {', '\n    }\n')
        self.assertIn('["http", "https", "mailto"]', out)
        self.assertIn('NSWorkspace.shared.open(url)', out)


if __name__ == '__main__':
    unittest.main()
