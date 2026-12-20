# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""npcapply-161 (about 11 players, the top report of the 1.61.0 scan, dev_scratch/bugs_now_1613.md 1): after an NPC
swap they loaded in as plain Jason or Lucia, or the hair stayed. What worked for them, said in this order after a swap
(NPC swap, Character looks and their How it works, Help) and on the Send back Done screen for a save sent with a look:
1. Load Game and the save that was edited, not Continue or the Autosave (a look is written into that save only);
2. still the old look: load that same save once more (nothing in the save changes between loads: research npcreskin
   02-mandy-saves.md, open question 1);
3. then a manual save in the game as the new look.
An edited Autosave is loaded with Continue instead (the Done screen's own Autosave warning stays)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import shutil
import unittest

import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
HEAD = 'To see the new look in the game:'
LOAD = 'Open Load Game and pick the save you edited. Not Continue, and not the Autosave: only the save you edited has the new look.'
AUTO = 'Load it with Continue before you load anything else.'
AGAIN = ('Still look like Jason or Lucia, or have the old hair? Load that same save once more. The game sometimes builds '
         'the old look on the first load. Nothing in the save changes between loads.')
KEEP = 'Then make a manual save in the game as the new look, and load that save from now on.'
WRONG = 'If anything still looks wrong, put the own look back.'
PIERCE = ('Face piercings bought at the shop come off with another character’s face, as in the saves that work on PS5 '
          'and Xbox. Putting the own look back returns them.')
NEW = [HEAD, LOAD, AGAIN, KEEP, WRONG, PIERCE]


def between(a, z):
    i = APP.index(a)
    return APP[i:APP.index(z, i)]


class Words(unittest.TestCase):
    def test_constants(self):
        for name, text in (('CL_STEPS_H', HEAD), ('CL_STEP_LOAD', LOAD), ('CL_STEP_AUTO', AUTO), ('CL_STEP_AGAIN', AGAIN),
                           ('CL_STEP_KEEP', KEEP), ('CL_STEP_WRONG', WRONG), ('CL_PIERCE_OFF', PIERCE)):
            self.assertIn("const %s = '%s';" % (name, text), APP)
        steps = between('const clSteps = ', '\n  //')
        self.assertIn('[auto ? CL_STEP_AUTO : CL_STEP_LOAD, CL_STEP_AGAIN, CL_STEP_KEEP]', steps)   # in this order
        self.assertNotIn('CL_LOAD', APP)
        self.assertNotIn('After loading the save, check the face, hair and body', APP)

    def test_after_a_swap(self):
        """NPC swap and Character looks say the steps under the looks, and How it works (shared by both) too."""
        ns = between('  function panelNpcSwap(s) {', '\n  }\n')
        self.assertIn('<div class="note cl-after">${clSteps(clAuto(s))}<p>${esc(CL_STEP_WRONG)}</p></div>', ns)
        self.assertEqual(APP.count('${clSteps(clAuto(s))}<p>${esc(CL_STEP_WRONG)}</p>'), 2)
        how = between('const clHowFold', '\n  //')
        self.assertIn('${clSteps(false)}', how)
        self.assertIn('${esc(CL_PIERCE_OFF)}', how)

    def test_help(self):
        play = between("['play-as', 'How do I play as Mandy, Vicki or another character?'", "['not-in-game'")
        self.assertLess(play.index(LOAD), play.index(AGAIN))
        self.assertLess(play.index(AGAIN), play.index(KEEP))
        self.assertNotIn('load the save a second time. Another', play)

    def test_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for text in NEW + [AUTO]:
                self.assertIn(text, d, code)
                self.assertTrue(d[text] and d[text] != text, (code, text))
                self.assertNotIn('—', d[text])
                if 'Jason' in text:
                    self.assertIn('Jason', d[text], code)              # the names stay as the game writes them
            self.assertNotIn('—', ''.join(NEW))


# loadGuide with the few page helpers it uses, on three sends: a manual save with a look, the Autosave with a look,
# a manual save with other edits only
GUIDE_JS = r"""
const fs = require('fs'), src = fs.readFileSync(process.argv[1], 'utf8');
const cut = (a, z) => { const i = src.indexOf(a); return src.slice(i, src.indexOf(z, i)); };
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const S = {overwrite: false}, label = x => x.label, encName = x => x.file, missionName = x => x.m, saved = () => '';
const code = cut('  const CL_STEPS_H', '\n  // 1.59.0 (jasonlook, GitHub #328)') + cut('  const PCT_NOTE', '  // turning IPv6 on');
const f = new Function('esc', 'S', 'label', 'encName', 'missionName', 'saved', code + '\nreturn loadGuide;');
const loadGuide = f(esc, S, label, encName, missionName, saved);
const look = {feature: 'charlooks', character: 'lucia', look: 'vicki', label: 'Vicki look (Lucia)'};
const out = [
  loadGuide({slots: [{file: 'sdimg_SAVEDATASARC0001', label: 'Manual save 1', m: 'A', modified: true, changes: [look]}]}),
  loadGuide({slots: [{file: 'sdimg_sce_sdmemory', label: 'Autosave', m: 'B', modified: true, changes: [look]}]}),
  loadGuide({slots: [{file: 'sdimg_SAVEDATASARC0001', label: 'Manual save 1', m: 'C', modified: true, changes: [{feature: 'money'}]}]}),
  loadGuide({slots: [{file: 'sdimg_SAVEDATASARC0002', label: 'Manual save 2', m: 'D', modified: true, changes: [{feature: 'mmchar', label: 'Player model swap'}]}]}),
  loadGuide({slots: [{file: 'sdimg_SAVEDATASARC0001', label: 'Manual save 1', m: 'E', modified: true, changes: [{...look, look: 'restore'}]}]})];
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class DoneScreen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        proc = nodescript.run(['node', '-e', GUIDE_JS, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stderr
        cls.manual, cls.auto, cls.other, cls.model, cls.back = json.loads(proc.stdout)

    @staticmethod
    def text(html):
        return re.sub(r'\s+', ' ', html.replace('&#39;', "'"))

    def test_a_look_on_a_manual_save(self):
        h = self.text(self.manual)
        self.assertIn('load-swap', h)
        for t in (HEAD, LOAD, AGAIN, KEEP, WRONG):
            self.assertIn(t, h)
        self.assertLess(h.index(LOAD), h.index(AGAIN))
        self.assertLess(h.index(AGAIN), h.index(KEEP))
        self.assertLess(h.index('Pick it from Load Game'), h.index(HEAD))     # under the general steps
        self.assertNotIn(AUTO, h)

    def test_a_look_on_the_autosave(self):
        h = self.text(self.auto)
        self.assertIn(AUTO, h)
        self.assertNotIn(LOAD, h)
        self.assertLess(h.index(AUTO, h.index(HEAD)), h.index(AGAIN))
        self.assertIn('You edited the Autosave.', h)                         # its own warning stays

    def test_model_swap_too(self):
        self.assertIn(LOAD, self.text(self.model))

    def test_not_for_other_edits(self):
        for h in (self.other, self.back):                                    # nothing about looks, or the own look back
            self.assertNotIn(HEAD, self.text(h))
            self.assertNotIn('load-swap', h)


if __name__ == '__main__':
    unittest.main()
