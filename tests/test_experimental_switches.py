"""The experimental switches stay on (1.52.0): "whenever you save, the experimental switch turns itself off".

The Garage's Experimental switch (S.ga.exp) and Completion's "Include experiments" (S.compExp) were kept only in the
page's memory, so they read off again whenever the page loaded again (a restart, an update, the app opened again) even
though the Wardrobe's switch, kept in localStorage, stayed on. Both are kept in this browser now: the Garage's for every
save, Completion's per save (by its file), and Completion's reads on while the draft holds an experimental pick.
The helpers run here under Node with a stand-in localStorage."""
import json
import pathlib
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / 'ui' / 'app.js'


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


NODE = r"""
const store = {};
globalThis.localStorage = {getItem: k => k in store ? store[k] : null, setItem: (k, v) => { store[k] = String(v); }};
const S = {ga: {exp: null}, compExp: {}, drafts: {}};
const gaNeedsExp = () => false;
%s
%s
const out = {};
out.gaDefault = gaExpOn('a');
gaExpSet(true);
S.ga.exp = null;                                   // the page loads again
out.gaAfterLoad = gaExpOn('a');
gaExpSet(false); S.ga.exp = null;
out.gaOff = gaExpOn('a');
out.compDefault = compExpOn('f1');
compExpSet('f1', true);
S.compExp = {};                                    // the page loads again
out.compAfterLoad = [compExpOn('f1'), compExpOn('f2')];
compExpSet('f1', false); S.compExp = {};
out.compOff = compExpOn('f1');
S.drafts.f2 = {completion: {sidemissions: {experimental: true, tasks: ['x']}}};
out.compDraft = compExpOn('f2');
console.log(JSON.stringify(out));
"""


class Switches(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text(encoding='utf-8')

    @unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
    def test_kept_when_the_page_loads_again(self):
        ga = cut(self.js, "  const GA_EXP_KEY = ", "\n  function gaNeedsExp(")
        comp = cut(self.js, "  const COMP_EXP_KEY = ", "\n  // counter-only parts")
        out = json.loads(nodescript.run(['node', '-e', NODE % (ga, comp)], capture_output=True, text=True,
                                        check=True).stdout)
        self.assertEqual(out, {'gaDefault': False, 'gaAfterLoad': True, 'gaOff': False, 'compDefault': False,
                               'compAfterLoad': [True, False], 'compOff': False, 'compDraft': True})

    def test_every_use_goes_through_the_helpers(self):
        js = self.js
        self.assertNotIn('S.ga.exp = true', js)
        self.assertNotIn('S.ga.exp = false;\n', js)
        self.assertIn('    gaExpSet(false);\n    gaTidy(file);', js)
        self.assertNotIn('!!S.compExp[', js)
        self.assertNotIn('&& S.compExp[', js)
        self.assertIn("compExpSet(S.slot, b.checked);", js)
        self.assertIn("{ if (el.checked) gaExpSet(true); else gaExpOff(s.file); }", js)
        self.assertIn('limit: 60, exp: null,', js)


if __name__ == '__main__':
    unittest.main()
