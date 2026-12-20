"""1.61.0 plates (Discord 1577829112821583902, 1580131031313547345, 1580345770614202480): spaces where the game's own
plates have them, a blank plate behind Experimental, and the bulk plate tool on every car at once.

garage.py EXACT POSITIONS: 8 characters are the plate's 8 positions as typed (a space a blank position anywhere but the
8th), and every 8-character text the halves rules took lays out the same bytes as before. BLANK PLATE: only spaces is 8
spaces, written only with the edit's experimental (no game-written save holds one, so it isn't proven safe). The page
parses as the engine does (ui/app.js gaParsePlate, gaParseTyped under Node), offers the 8 positions box, drops a blank
plate when Experimental goes off, and the bulk tool asks before it applies, takes the cars being added too and says
what it skips. Texts in all 14 languages."""
import itertools
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
import zlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage
import nodescript

ROOT = pathlib.Path(__file__).resolve().parents[1]
M32 = 0xffffffff
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
SARC = ('/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
        'sdimg_SAVEDATASARC0005/SARC0005')
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
TEXTS = (
    'Type all 8 positions as they should look: a space is a blank position, anywhere but the last.',
    'Only spaces makes a blank plate: experimental, not tested on a PS5. The game may show the car’s registered plate instead.',
    'A blank plate is experimental: turn on Experimental at the top of the Garage tab to type one.',
    'All 8 positions',
    'Blank plate',
    'The last position of a plate can’t be blank, or the game shows the car’s registered plate instead. Type all 8 positions, a space for each blank one.',
    'To place spaces yourself, type all 8 positions: a space is a blank position, anywhere but the last.',
    'A car being added takes its plate design and frame in its own Mod shop.',
    'being added',
    'Change the plate on 1 car?',
    'Change the plate on {0} cars?',
    'Nothing is written until you save, and Undo puts the plates back.',
)


def bytes_or_err(t, blank=True):
    try:
        return garage.plate_bytes(t, blank).decode()
    except fl.FeatureError as e:
        return 'ERR:' + str(e)


class ExactPositions(unittest.TestCase):
    def test_spaces_where_typed(self):
        for t in ('  AB  CD', ' 1986  F', 'ODQ 2250', 'A B C DE', '2F    2F', '    2F2F', '       X', 'ABCD EFG',
                  'NZT  EST', 'PARTYGRL', ' PARTYGR'):
            self.assertEqual(garage.plate_bytes(t), t.encode(), t)
            self.assertEqual(garage.plate_text(garage.plate_bytes(t)), t, t)      # read() shows it as typed
            self.assertEqual(garage.plate_bytes(garage.plate_text(t.encode())), t.encode(), t)

    def test_nothing_written_before_changes(self):
        # every text of 8 the halves rules take lays out exactly as before (here every 8 of A, B and space)
        n = 0
        for t in map(''.join, itertools.product('AB ', repeat=8)):
            try:
                old = garage.plate_layout(*garage.plate_halves(t))
            except fl.FeatureError:
                continue
            n += 1
            self.assertEqual(garage.plate_bytes(t), old, repr(t))
        self.assertGreater(n, 50)
        # and shorter texts are read as before (their spaces between the halves)
        for t, b8 in (('2F 2F', b'2F    2F'), ('2F   2F', b'2F    2F'), ('AB CDE', b'AB   CDE'), ('PARTYGR', b' PARTYGR')):
            self.assertEqual(garage.plate_bytes(t), b8, t)

    def test_refused(self):
        for t, code in (('AB CD   ', 'plate_ends_blank'), ('PARTYGR ', 'plate_ends_blank'), (' BOB  RU', 'bad_plate'),
                        ('BOB   RU', 'bad_plate'), ('ab cd ef', 'plate_characters'), ('AB-CD EF', 'plate_characters'),
                        ('ABCDEFGHI', 'plate_too_long')):
            self.assertEqual(bytes_or_err(t), 'ERR:' + code, t)


class BlankPlate(unittest.TestCase):
    def test_only_with_experimental(self):
        for t in (' ', '   ', ' ' * 8):
            self.assertEqual(bytes_or_err(t, False), 'ERR:experimental_only', repr(t))
            self.assertEqual(garage.plate_bytes(t, True), b' ' * 8)
        self.assertEqual((garage.plate_text(b' ' * 8), garage.plate_state(b' ' * 8)), (' ' * 8, 'set'))
        self.assertIsNone(garage.plate_text(b'\0' * 8))                    # NULs are padding, not a blank plate
        model = fl.hexid(garage.J('comet7'))
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'plates': [{'key': '00005003', 'from': 'AR2  28X', 'to': ' ' * 8}]})
        self.assertEqual(str(e.exception), 'experimental_only')
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'add': [{'model': model, 'record': 'donor', 'plate': ' ' * 8}]})
        self.assertEqual(str(e.exception), 'experimental_only')
        r = garage._choice({'add': [{'model': model, 'record': 'donor', 'plate': ' ' * 8}], 'experimental': True})
        self.assertEqual(r['add'][0]['plate'], b' ' * 8)

    def test_written_and_read_back(self):
        from test_garage_upgrades import _make_garage_save
        b = _make_garage_save([{'model': 'comet7', 'spot': 0, 'key': 0x5003, 'plate': b'AR2  28X'}])
        out, log = garage.apply(b, {'plates': [{'key': '00005003', 'from': 'AR2  28X', 'to': ' ' * 8}], 'experimental': True})
        car = next(v for v in garage.read(out)['vehicles'] if v['key'] == '00005003')
        self.assertEqual((car['plate'], car['plateState'], car['plateEdit'], car['plateReverts']), (' ' * 8, 'set', True, True))
        self.assertEqual([e['step'] for e in log], ['plate'])
        # and back to a plate, from the blank one as read() showed it
        out2, _ = garage.apply(out, {'plates': [{'key': '00005003', 'from': ' ' * 8, 'to': 'SG1 TST'}]})
        self.assertEqual(next(v for v in garage.read(out2)['vehicles'] if v['key'] == '00005003')['plate'], 'SG1  TST')

    @unittest.skipUnless(os.path.isdir(SAVES), 'the owner\'s game-written saves are not on this machine')
    def test_no_game_written_save_holds_one(self):
        # why BLANK PLATE is experimental: every record of the game-written saves holds a plate, the placeholder or a
        # plate word's plate, never 8 spaces
        seen = 0
        for name in sorted(os.listdir(SAVES)):
            if name.endswith('_mod'):
                continue
            s = fl.Save(pathlib.Path(SAVES, name).read_bytes())
            for rec in fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]:
                raw = garage._record_raw(rec)
                p = garage.record_plate(raw) if raw else None
                if p:
                    seen += 1
                    self.assertNotEqual(p[2], b' ' * 8, name)
        self.assertGreater(seen, 100)


@unittest.skipUnless(os.path.exists(SARC), 'the test save is not on this machine')
class OnARealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-plates161-')
        p = os.path.join(cls.tmp, 'SARC0005')
        shutil.copyfile(SARC, p)
        cls.b = pathlib.Path(p).read_bytes()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def records(self, b):
        s = fl.Save(b)
        return fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]

    def test_spaces_change_only_the_plate_and_its_crc(self):
        out, _ = garage.apply(self.b, {'plates': [{'key': '958e300a', 'from': 'EN4  76T', 'to': '  AB  CD'}]})
        car = next(v for v in garage.read(out)['vehicles'] if v['key'] == '958e300a')
        self.assertEqual((car['plate'], car['plateReverts']), ('  AB  CD', False))
        for a, c in zip(self.records(self.b), self.records(out)):
            if a[garage.K_REC_ID] & M32 != 0x958e300a:
                self.assertEqual(a, c)
                continue
            raw0, raw1 = bytes(a[garage.K_REC_BYTES]['$data']), bytes(c[garage.K_REC_BYTES]['$data'])
            off = garage.record_plate(raw0)[1]
            self.assertEqual((raw0[off:off + 8], raw1[off:off + 8]), (b'EN4  76T', b'  AB  CD'))
            self.assertEqual(raw1[:off] + raw1[off + 8:], raw0[:off] + raw0[off + 8:])
            self.assertEqual(c[garage.K_REC_CRC] & M32, zlib.crc32(raw1) & M32)

    def test_a_blank_plate_needs_experimental(self):
        edit = {'plates': [{'key': 'a4cfd1e1', 'from': 'N9C  T4M', 'to': ' ' * 8}]}
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, edit)
        self.assertEqual(str(e.exception), 'experimental_only')
        out, _ = garage.apply(self.b, dict(edit, experimental=True))
        self.assertEqual(next(v for v in garage.read(out)['vehicles'] if v['key'] == 'a4cfd1e1')['plate'], ' ' * 8)


class Page(unittest.TestCase):
    NODE = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
const i = src.indexOf('  const GA_HALF = 3'), j = src.indexOf('  // the plate as the game lays it out');
var T = s => s;
eval(src.slice(i, j).replace(/^  const /gm, 'var ').replace(/^  function (\w+)/gm, 'var $1 = function'));
const texts = JSON.parse(process.argv[2]);
const say = h => !h ? null : h.error ? 'ERR:' + h.error : h.p8;
console.log(JSON.stringify({parse: texts.map(t => say(gaParsePlate(t))), typed: texts.map(t => say(gaParseTyped(t))),
  out: texts.map(t => { const h = gaParsePlate(t); return h.error ? null : gaPlateOut(h); }), say: gaPlateSay('        ')}));
"""
    TEXTS = ('  AB  CD', ' 1986  F', 'ODQ 2250', 'AB CD   ', ' BOB  RU', 'ABCD EFG', '        ', '   ', '2F 2F', 'NZT EST',
             'PARTYGRL', 'PARTYGR', ' PARTYGR', 'ab cd ef', '')

    @classmethod
    def setUpClass(cls):
        cls.js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_the_page_parses_as_the_engine(self):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        out = json.loads(nodescript.run(['node', '-e', self.NODE, str(ROOT / 'ui' / 'app.js'), json.dumps(self.TEXTS)],
                                        capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out['parse'], [bytes_or_err(t) for t in self.TEXTS])
        # the boxes that keep spaces: 8 characters or only spaces as typed, shorter ones as before (lower case is upper)
        self.assertEqual(out['typed'], [None if not t else bytes_or_err(t.upper() if len(t) == 8 or not t.strip()
                                                                         else ' '.join(t.upper().split())) for t in self.TEXTS])
        # the draft keeps a plate as read() will show it, the blank one as its 8 spaces
        want = [None if b.startswith('ERR:') else garage.plate_text(b.encode()) for b in out['parse']]
        self.assertEqual(out['out'], want)
        self.assertEqual(out['say'], 'Blank plate')

    def test_the_8_positions_box(self):
        self.assertIn('data-exact value=', self.js)
        self.assertIn('function gaPlateExactInput(el, typing, composing)', self.js)
        self.assertIn('if (el.dataset.exact !== undefined) gaPlateExactInput(el, true, e.isComposing)', self.js)
        self.assertIn("if (none && !typing && box.dataset.exact === '1') return;", self.js)   # the halves keep it
        # a blank plate: offered with Experimental on, sent with experimental, dropped when it goes off
        self.assertIn('const expOff = h && h.blank && !gaExpSaved();', self.js)
        blank = "(Object.values(g?.plates || {}).some(p => /^ +$/.test(p?.to || '')) || Object.values(g?.add || {}).some(a => /^ +$/.test(a?.plate || '')))"
        self.assertIn('    if ' + blank + ' return true;', self.js)
        self.assertIn('            ...(' + blank + ' ? {experimental: true} : {})};', self.js)
        off = self.js[self.js.index('function gaExpOff(file)'):]
        self.assertIn("if (/^ +$/.test(p?.to || '')) delete g.plates[k];", off[:2000])
        self.assertIn("if (/^ +$/.test(a.plate || '')) delete a.plate;", off[:2000])
        self.assertIn("save_plate_ends_blank: 'The last position", self.js)

    def test_the_bulk_tool(self):
        cars = self.js[self.js.index('function gbCars(file, adds = false)'):self.js.index('function gbText(')]
        self.assertIn("filter(([, a]) => a?.record === 'donor')", cars)                  # the cars being added
        apply = self.js[self.js.index('function gbApply(file)'):self.js.index('function gbAsk(file)')]
        self.assertIn('if (c.a) { undo.adds[c.ak] = c.a.plate ?? null; c.a.plate = p.text;', apply)
        ask = self.js[self.js.index('function gbAsk(file)'):self.js.index('function gbUndo(file)')]
        self.assertIn('return confirm(', ask)
        self.assertIn("T('Change the plate on {0} cars?')", ask)
        self.assertIn("if (!gbAsk(s.file)) return; gbApply(s.file);", self.js)
        undo = self.js[self.js.index('function gbUndo(file)'):self.js.index('function gbRefocus(')]
        self.assertIn('u.adds', undo)
        # build presets still take parked cars only
        self.assertIn('const cars = gbCars(file), classes', self.js)

    def test_translated_in_every_language(self):
        for t in TEXTS:
            self.assertIn(t, self.js)
            self.assertNotIn('—', t)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            self.assertEqual([t for t in TEXTS if t not in d], [], code)
            for t in TEXTS:
                self.assertNotIn('—', d[t], (code, t))
                self.assertEqual(sorted(re.findall(r'\{\d\}', d[t])), sorted(re.findall(r'\{\d\}', t)), (code, t))


if __name__ == '__main__':
    unittest.main()
