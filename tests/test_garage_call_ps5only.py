# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""A ScooterBrothers call on a save that isn't a PS5 one (1.55.0, domfix-155; reworded 1.56.0, armedxbox-195). The
first player confirmation came on an Xbox (GitHub #195, bruhmometum): a called P-996 LAZER arrived and its weapons
fired, picked on the weapon wheel, though the swap only held while on the ground. An earlier Xbox report (Discord
#issues, 7 Dec 2026, 1.54.0) had one crash while being delivered, so the note still asks for a backup. Save Garage
writes an Xbox save's vehicles exactly as a PS5 one's, so the page shows the note on an Xbox (or PC build) save:
under a call being added, under an aircraft standout's call, and on an aircraft standout's card. The option itself
stays, and the GA_CALL_PS5_ONLY const name is kept from when this was a PS5-only warning."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
NOTE = ('On an Xbox a player confirmed this works: a P-996 LAZER called this way arrived, and its weapons worked when '
        'picked on the weapon wheel, but only briefly while on the ground. An earlier Xbox report had one crash while '
        'being delivered, so keep a copy of your save before you try it.')
KEY = NOTE.replace('P-996', 'P-{0}')          # the translation key: numbers are {0}, {1}, ... (ui/i18n.js)

UI_SCRIPT = r'''
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const esc = x => String(x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const T = x => x;
let platform = 'ps5';                                   // the Xbox flow (xboxUI) or the open save's platform.source
const S = {drafts: {}, garage: {}, state: null};
const xboxUI = () => platform === 'xbox-cloud';
const otherPlatform = p => !!p && p !== 'ps5';
const models = [{model: 'c1e908d2', label: 'Banshee', slotCar: true}, {model: 'b39b0ae6', label: 'P-996 LAZER', callable: true}];
const X = {models, byId: new Map(models.map(m => [m.model, m])), standouts: new Map()};
eval(take('  const gaCallOk', '  // the cars picked to add') + `
  const lazer = {uid: 3, model: 'b39b0ae6', slotModel: 'c1e908d2'};
  const note = esc(GA_CALL_PS5_ONLY);
  const on = (src, xbox) => { platform = xbox ? 'xbox-cloud' : 'ps5'; S.state = src === undefined ? null : {platform: src ? {source: src} : null}; };
  // a PS5 save, a save opened before the platform is known, a PS5 file: no note
  for (const [src, xbox] of [['ps5', false], [undefined, false], [null, false]]) {
    on(src, xbox);
    assert.ok(!gaNotPs5(), String(src));
    assert.ok(!gaCallNotes(X, lazer).includes(note) && !gaStandoutNotes(X, lazer).includes(note));
    assert.equal(gaCallPs5Only(), '');
  }
  // the Xbox cloud flow, an Xbox file, VIctory and Whiplash: the note, first, as a warning
  for (const [src, xbox] of [[null, true], ['xbox', false], ['victory', false], ['whiplash', false]]) {
    on(src, xbox);
    assert.ok(gaNotPs5(), String(src));
    const n = gaCallNotes(X, lazer), s = gaStandoutNotes(X, lazer);
    assert.ok(n.startsWith('<p class="note warn ga-call-note ga-call-ps5">' + note + '</p>'), n);
    assert.ok(s.startsWith('<p class="note warn ga-call-note ga-call-ps5">' + note + '</p>'), s);
    assert.ok(n.includes(esc(GA_CALL_NOTE)) && n.includes(esc(GA_CALL_TESTED)));       // the PS5 notes stay
    assert.equal(gaCallPs5Only('ga-card-note'), '<p class="note warn ga-card-note ga-call-ps5">' + note + '</p>');
    // the option itself stays: the box is offered and keeps its road car's slot
    assert.ok(gaCallSelect(X, 's:x', lazer).includes('data-ga-call="s:x"') && gaCallSelect(X, 's:x', lazer).includes('selected>Banshee<'));
  }
`);
'''


class Text(unittest.TestCase):
    def test_note_in_page(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn("const GA_CALL_PS5_ONLY = '%s';" % NOTE, app)
        self.assertNotIn('—', NOTE)
        # the three places a call is shown: a call being added, an aircraft standout's call and its card
        self.assertIn('const gaCallNotes = (X, a) => `${gaCallPs5Only()}', app)
        self.assertIn('const gaStandoutNotes = (X, a) => `${gaCallPs5Only()}', app)
        self.assertIn("v.called ? `${gaCallPs5Only('ga-card-note')}", app)

    def test_translated(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            self.assertTrue(d.get(KEY), f.name)
            self.assertNotIn('—', d[KEY], f.name)
            self.assertEqual(re.findall(r'\{\d\}', d[KEY]), ['{0}'], f.name)
            self.assertIn('LAZER', d[KEY], f.name)
            self.assertIn('Xbo', d[KEY], f.name)                   # Polish declines it (Xboksie)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    def test_ps5_only_note(self):
        result = nodescript.run(['node', '-e', UI_SCRIPT, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True,
                                timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
