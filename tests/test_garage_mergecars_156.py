# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Merge Cars (engine/garage.py PART SWAP; EXPERIMENTAL, largely not tested on a PS5). The feature, by
expcodes (github.com/expcodes/save-garage), was ported in with permission of the GPL-3.0 licence.

Checked here: the part-swap spec (_swap_spec: hex words only, put/drop deduped, a word in both kept only as put, a
tracker/marker/omitted word refused as mod_tracker, a non-hex word as mod_unknown_part, a bad shape as bad_request);
the request parse (_choice reads mmSwaps, rejects a duplicate key, needs no Experimental); the frozen 1.54 slot data
(mm_gmods154: SLOTS/MODS/slots()/words()/LOOSE_SLOT, and that no slot option is a tracker word); a round trip on a
copy of a real save (a donor model's part word written onto a parked car, one own word dropped, read back, the CRC
recomputed right, a game-written save re-reads, a second apply a no-op, a tracker word refused, no Experimental
needed); and the page's request and 3D wiring (pmRequest -> mmSwaps, the Merge Cars tab, viewer3d mmPick/fitForeign,
and the in-app credit to expcodes)."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage
import mm_gmods154 as g154
import money

ROOT = pathlib.Path(__file__).resolve().parents[1]
J = garage.J
M32 = 0xffffffff
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = SAVES + 'A6a'                     # game-written, end of story: a parked Comet S2 among others
COMET = 0xf01edcde                       # its record id in A6a
MARKER = '41c9fac3'                      # the Merge Cars / editor marker word, never written
ADV_TRACKER = 'bcd8a25f'                 # the advanced tracker word, never written
HAVE = os.path.exists(GAME)


def car(b, key=COMET):
    return next(c for c in garage.read(b)['vehicles'] if c['key'] == fl.hexid(key))


def donor_part(skip_model):
    """A bumper_f option word of some model other than skip_model (a plain part from another car)."""
    for mh, slots in g154.MODS.items():
        if mh != skip_model and 'bumper_f' in slots:
            return fl.hexid(g154.words(slots['bumper_f'][0])[0])
    raise RuntimeError('no donor part found')


class Spec(unittest.TestCase):
    def test_hex_only_and_dedup(self):
        # put deduped; a word in both put and drop is kept as a put only (never dropped after it is put)
        spec = garage._swap_spec({'put': ['7d32466e', '7d32466e'], 'drop': ['0a5f577b', '7d32466e']})
        self.assertEqual(spec['put'], [int('7d32466e', 16)])
        self.assertEqual(spec['drop'], [int('0a5f577b', 16)])
        self.assertEqual(spec['rows'], [])

    def test_tracker_marker_omitted_refused(self):
        for w in (MARKER, ADV_TRACKER):
            with self.assertRaises(fl.FeatureError) as e:
                garage._swap_spec({'put': [w]})
            self.assertEqual(str(e.exception), 'mod_tracker')
        # one word from each guarded set is refused the same way
        for s in (garage.TRACKER_WORDS, garage.TRACKER_ITEMS, garage.OMITTED_PARTS):
            if not s:
                continue
            w = fl.hexid(next(iter(s)))
            with self.assertRaises(fl.FeatureError) as e:
                garage._swap_spec({'put': [w]})
            self.assertEqual(str(e.exception), 'mod_tracker')

    def test_bad_requests(self):
        with self.assertRaises(fl.FeatureError) as e:
            garage._swap_spec({'put': ['zzzzzzzz']})
        self.assertEqual(str(e.exception), 'mod_unknown_part')
        for bad in (['x'], {'put': [], 'drop': [], 'extra': 1}, {'put': [], 'drop': []}):
            with self.assertRaises(fl.FeatureError) as e:
                garage._swap_spec(bad)
            self.assertEqual(str(e.exception), 'bad_request')

    def test_choice_parse(self):
        # mmSwaps is parsed into the request without needing Experimental (the page gates writing, not the engine)
        req = garage._choice({'mmSwaps': [{'key': fl.hexid(COMET), 'put': ['7d32466e'], 'drop': ['0a5f577b']}]})
        self.assertEqual(len(req['mmSwaps']), 1)
        self.assertEqual(req['mmSwaps'][0]['key'], COMET)
        self.assertEqual(req['mmSwaps'][0]['mmswap']['put'], [int('7d32466e', 16)])
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'mmSwaps': [{'key': fl.hexid(COMET), 'put': ['7d32466e']},
                                        {'key': fl.hexid(COMET), 'put': ['0a5f577b']}]})
        self.assertEqual(str(e.exception), 'bad_request')


class FrozenSlotData(unittest.TestCase):
    """mm_gmods154.py: the 1.54 slot tables the swap uses, and that they never offer a tracker word."""
    def test_shape(self):
        self.assertGreater(len(g154.MODS), 200)
        self.assertIn('bumper_f', dict(g154.SLOTS))
        self.assertIn('livery', dict(g154.SLOTS))
        self.assertEqual(g154.words('7d32466e9514316c'), (int('7d32466e', 16), int('9514316c', 16)))
        self.assertIsInstance(g154.LOOSE_SLOT, dict)
        self.assertEqual(g154.slots(0x12345678), {})
        some = next(iter(g154.MODS))
        sl = g154.slots(some)
        self.assertTrue(all(set(d) == {'options', 'stock', 'nullable'} for d in sl.values()))

    def test_no_tracker_in_options(self):
        guarded = set(garage.TRACKER_WORDS) | set(garage.TRACKER_ITEMS) | set(garage.OMITTED_PARTS)
        guarded |= {int(MARKER, 16), int(ADV_TRACKER, 16)}
        for mh, slots in g154.MODS.items():
            for suffix, (opts, _stock, _null) in slots.items():
                self.assertFalse(set(g154.words(opts)) & guarded, (hex(mh), suffix))


@unittest.skipUnless(HAVE, 'the game-written save A6a is not on this machine')
class OnARealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-mergecars156-')
        p = os.path.join(cls.tmp, 'A6a')
        shutil.copyfile(GAME, p)
        cls.b = open(p, 'rb').read()
        cls.before = car(cls.b)
        cls.model = int(cls.before['model'], 16)
        cls.put = donor_part(cls.model)                      # a part word from another model
        # a plain word the Comet's record holds now, to take out
        own = cls.before['mods']['words']
        guarded = {MARKER, ADV_TRACKER} | {fl.hexid(w) for w in garage.TRACKER_WORDS}
        cls.drop = next(w for w in own if w not in guarded and w != cls.put)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def merge(self, put, drop, exp=True, key=COMET):
        c = {'mmSwaps': [{'key': fl.hexid(key), 'put': put, 'drop': drop}]}
        if exp:
            c['experimental'] = True
        return c

    def test_round_trip_and_crc(self):
        out, log = garage.apply(self.b, self.merge([self.put], [self.drop]))
        # one experimental, untested log line naming the car and what moved
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['experimental'], log[0]['tested']), (True, False))
        self.assertIn('Parts from other cars', log[0]['label'])
        # only the save's vehicle section changed (no money/inventory)
        s0, s1 = fl.Save(self.b), fl.Save(out)
        self.assertEqual({e[0] for e, a, c in zip(s0.ents, s0.secs, s1.secs) if a != c}, {garage.SEC_VEH})
        # the donor part is in the record, the dropped word is gone, no tracker word crept in
        after = car(out)
        words_before, words_after = self.before['mods']['words'], after['mods']['words']
        self.assertIn(self.put, words_after)
        self.assertNotIn(self.drop, words_after)
        self.assertFalse(set(words_after) & {fl.hexid(w) for w in garage.TRACKER_WORDS} - set(words_before))
        self.assertTrue(after['modEdit'])
        # the save re-reads (garage.read above and fl.Save here both parse it); the CRC the editor wrote matches the
        # record content, so rewriting the read-back words is a no-op (a wrong CRC would change the bytes here)
        _v, recs = _records(out)
        raw = garage._record_raw(next(r for r in recs if r[garage.K_REC_ID] & M32 == COMET))
        raw2, _crc = garage.record_set_words(raw, list(garage.record_words(raw)))
        self.assertEqual(raw2, raw)

    def test_reapply_is_a_no_op(self):
        choice = self.merge([self.put], [self.drop])
        out, _ = garage.apply(self.b, choice)
        self.assertEqual(garage.apply(out, choice), (out, []))

    def test_tracker_word_refused(self):
        for w in (MARKER, ADV_TRACKER):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, self.merge([w], []))
            self.assertEqual(str(e.exception), 'mod_tracker')

    def test_no_experimental_needed(self):
        out, log = garage.apply(self.b, self.merge([self.put], [], exp=False))
        self.assertEqual(len(log), 1)
        self.assertIn(self.put, car(out)['mods']['words'])

    def test_a_car_not_parked_is_left_alone(self):
        ro = next((c for c in garage.read(self.b)['vehicles'] if c.get('key') and not c.get('modEdit')), None)
        if ro:
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, self.merge([self.put], [], key=int(ro['key'], 16)))
            self.assertEqual(str(e.exception), 'read_only')


def _records(b):
    s = fl.Save(b)
    return garage._view(s.text(garage.SEC_INV)), fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]


class ThePage(unittest.TestCase):
    def test_request_and_credit(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        viewer = (ROOT / 'ui' / 'viewer3d.js').read_text('utf-8')
        g3d = (ROOT / 'ui' / 'garage3d.js').read_text('utf-8')
        # the request: the Merge Cars draft (g.mm) becomes mmSwaps, beside the Mod shop's own partSwaps
        self.assertIn('const mmSwaps = Object.entries(g.mm || {}).map(', app)
        self.assertIn('...(mmSwaps.length ? {mmSwaps} : {})', app)
        # Merge Cars is its own Garage sub tab, separate from the Mod shop (studio)
        self.assertIn("['merge', 'Car Editor Studio', 'wrench'", app)    # 1.57.0: the tab opens the studio (expcodes' flow), the one car editor
        self.assertIn("sub === 'merge' ? mmEditor(s, plan)", app)
        # the 3D side: click a part and fit a foreign part
        self.assertIn('mmPick(x, y)', viewer)
        self.assertIn('mergeAssembly', g3d)
        # expcodes is credited in the app, and the keep-a-backup note is there
        self.assertIn('expcodes', app)
        self.assertIn('keep a backup of your save', app)
        for f in ('app.js', 'garage3d.js', 'viewer3d.js'):
            if shutil.which('node'):
                r = subprocess.run(['node', '--check', str(ROOT / 'ui' / f)], capture_output=True, text=True, encoding='utf-8', errors='replace')
                self.assertEqual(r.returncode, 0, r.stderr)


class ButtonsAreWired(unittest.TestCase):
    """Two users reported on 1.56.0 that the Garage "Merge Cars" controls "do nothing when clicked". The feature is the
    port from expcodes' fork (its Garage sub-tab mmEditor, plus pmAct/geAct/pmSelect). This is the same class of bug as GitHub #221
    (the Share & import tab that "did nothing" because its render threw): a control that looks live but silently no-ops.

    Guard here: the Merge Cars sub-tab routes to mmEditor and has a GA3_LEAD entry (so opening it cannot destructure
    undefined and throw, the #221 failure), and every data-act button the Merge Cars UI renders resolves to a real
    branch in its click handlers (pmAct for pm-*, geAct for ge-*). A rendered action with no handler branch is a dead
    button, which is exactly how "the button does nothing" looks to a user. The actions are pure Merge Cars ones (pm-*) plus the
    shared 3D-editor ones (ge-*); both handlers live in ui/app.js."""
    @classmethod
    def setUpClass(cls):
        cls.app = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def _fn_body(self, name):
        """The source of the function `name`, from its 'function name(' to the next top-level 'function ' (functions in
        app.js are indented two spaces inside the IIFE, so a two-space 'function' marks the next one)."""
        i = self.app.index('function %s(' % name)
        nxt = self.app.index('\n  function ', i + 1)
        return self.app[i:nxt]

    def test_merge_tab_opens(self):
        # the sub-tab is routed to its editor and (the #221 lesson) has a lead, so opening it renders instead of throwing
        self.assertIn("sub === 'merge' ? mmEditor(s, plan)", self.app)
        self.assertIn("['merge', 'Car Editor Studio', 'wrench'", self.app)    # 1.57.0: the tab opens the studio
        lead = self.app[self.app.index('const GA3_LEAD = {'):]
        lead = lead[:lead.index('\n  };')]
        self.assertIn('merge:', lead)

    def test_every_merge_button_has_a_handler(self):
        # the actions the handlers answer to: pm-* in pmAct, ge-* in geAct (each a `=== 'pm-x'`/`'ge-x'` or an includes-list)
        pm_body, ge_body = self._fn_body('pmAct'), self._fn_body('geAct')
        handled = set(re.findall(r"'(pm-[a-z0-9-]+)'", pm_body)) | set(re.findall(r"'(ge-[a-z0-9-]+)'", ge_body))
        # every pm-/ge- action the page renders: the literal data-act="..." buttons, plus the two the part tiles build
        # dynamically (pmTiles' last argument: pm-own for the car's own parts, pm-pick for a donor's parts)
        rendered = set(re.findall(r'data-act="(pm-[a-z0-9-]+|ge-[a-z0-9-]+)"', self.app))
        rendered |= set(re.findall(r"pmTiles\([^;]*?,\s*'(pm-[a-z0-9-]+)'\)", self.app))
        self.assertIn('pm-pick', rendered)   # the donor-part tile is really built (the main "add a merged part" button)
        self.assertIn('pm-own', rendered)
        missing = sorted(a for a in rendered if a not in handled)
        self.assertEqual(missing, [], 'Merge Cars / 3D-editor buttons with no handler branch (they would do nothing): %r' % missing)


LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
# the five new UX-clarity strings, verbatim as ui/app.js uses them (curly apostrophe U+2019)
MM_NO_CATALOGUE = ('Merge Cars fits parts from Save Garage’s 3D parts catalogue, and that catalogue hasn’t '
                   'loaded. Until it does, picking a part here does nothing, because the parts come from it. An offline '
                   'connection, or a firewall, antivirus or network filter blocking savegarage.dev, is the usual reason.')
MM_CATALOGUE_LOADING = 'Loading the 3D parts catalogue. Merge Cars needs it before you can pick parts.'
MM_CAR_NO_3D = 'This car has no 3D model yet, so there are no parts to merge onto it here.'
EXP_WHAT = ('Parts and liveries you fit from another car are saved even with Experimental off. Only changes to this '
            'car’s own parts need Experimental.')
EXP_FIX = ('Turn on Experimental at the top of the Garage tab to change this car’s own parts too. Parts from '
           'other cars are saved either way.')
NEW_STRINGS = [MM_NO_CATALOGUE, MM_CATALOGUE_LOADING, MM_CAR_NO_3D, EXP_WHAT, EXP_FIX]


class UxClarity(unittest.TestCase):
    """The "Merge Cars button does nothing" follow-up (branch mergefix-156). Two message changes so a control that
    silently no-ops is explained:

    1) When Save Garage's 3D parts catalogue (the assets manifest) has not loaded, the Workbench is inert: a
       pick stages nothing because src.gv is falsy. The empty state used to be a bare "Load the 3D view"; it now routes
       through mmNoParts, which names the real reason (the catalogue failed, with a Try again; it is still loading; or
       this car has no 3D model) and, for a failure, that an offline or blocked connection to the 3D assets is why.
    2) The Experimental-off caveat on the Merge Cars tab used to read as if nothing would save. It now says fitting
       another car's parts DOES save with Experimental off, and only this car's own-part changes need Experimental."""
    @classmethod
    def setUpClass(cls):
        cls.app = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def _fn_body(self, name):
        i = self.app.index('function %s(' % name)
        return self.app[i:self.app.index('\n  function ', i + 1)]

    def test_catalogue_prerequisite_replaces_bare_load_message(self):
        # the Workbench empty guard routes to mmNoParts instead of the bare "Load the 3D view" that left a pick unexplained
        self.assertIn('if (!src.gv || !ids.length || !G3D_MOD_SYNC) return mmNoParts(src);', self.app)
        self.assertNotIn('Load the 3D view (left) to use My Mods on this car.', self.app)
        body = self._fn_body('mmNoParts')
        # the three states are told apart: failed (offline/blocked, with Try again), still loading, no 3D model for this car
        self.assertIn('M?.error || M?.failed', body)
        self.assertIn('m3dFailNote', body)
        self.assertIn('m3d-retry', body)                       # a real action (handled at data-act="m3d-retry"), not a dead button
        for const in ('MM_NO_CATALOGUE', 'MM_CATALOGUE_LOADING', 'MM_CAR_NO_3D'):
            self.assertIn(const, body)
        # the failure message names the real cause rather than just "load the view"
        self.assertIn(MM_NO_CATALOGUE, self.app)
        self.assertIn('An offline connection, or a firewall, antivirus or network filter blocking savegarage.dev', self.app)

    def test_experimental_note_distinguishes_donor_merges_from_own_parts(self):
        # the Merge Cars tab's Experimental-off note: donor merges save either way, only own-part changes need Experimental
        self.assertIn(EXP_WHAT, self.app)
        self.assertIn(EXP_FIX, self.app)
        self.assertIn('Parts from other cars are saved either way.', self.app)
        # the old wording that implied nothing saves is gone from Merge Cars; 1.57.0 (studiomerge): the Mod shop it stayed in
        # is the Car Editor Studio now, which says what Merge Cars says (its merges save with Experimental off too)
        self.assertEqual(self.app.count('Mods and liveries aren’t written while Experimental is off.'), 0)
        self.assertEqual(self.app.count(EXP_WHAT), 2)

    def test_new_strings_translated_in_all_thirteen_languages(self):
        for s in NEW_STRINGS:
            for lang in LANGS:
                d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
                self.assertIn(s, d, (lang, s[:40]))
                self.assertTrue(d[s], (lang, s[:40]))
                self.assertNotIn('—', d[s], (lang, s[:40]))   # no em dash
                self.assertNotIn('–', d[s], (lang, s[:40]))   # no en dash


if __name__ == '__main__':
    unittest.main()
