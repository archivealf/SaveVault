"""1.52.0, two wardrobe reports on Discord against 1.51.0, on test_outfits' small synthetic save (nothing from a real save).

1. "All I did was take something off": Save failed with "Something went wrong" and just 05040263 (save_unowned_garment).
   Taking a piece off a game outfit left a costume piece of it outside the whole game outfit. A piece the slot's record
   holds already in this save now stays writable there (outfiteditor.py KEPT PIECES); a refusal of one outfit names the
   outfit (part 'outfitEditor', field '<who>:<slot>'), and the page says which piece, whose outfit, and opens it.
2. "You remove them, they still show", "then they are just randomly back", "removing them doesn't create a space": a
   removed outfit is the game's empty record when saved and frees its slot, the same edit again changes nothing, and on
   the page one view of the slots shows it gone in Saved outfits and the Outfit editor at once, keeps it gone through
   Clear picks, frees it for a new outfit in the Outfit editor (taking over the Remove, which Undo puts back)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import shutil
import subprocess
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import outfiteditor as X
import outfitdata as D
import outfits as O
import savedit
import test_outfits as T
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPARE = 0x6d89bedc
OTHER = 0x563e915a
GAITER = '796bab68'                                             # The Cartel Heist neck gaiter: a costume piece, no wardrobe item
VEST = 'aa9decef'                                               # her Body Armor vest, in that outfit: an owner's piece (1.57.0)


def bundled(who, name):
    return next(o for o in D.OUTFITS if o['who'] == who and o['name'] == name)


def slot_of(b, who, slot):
    return next(s for s in next(c for c in X.read(b)['characters'] if c['key'] == who)['slots'] if s['slot'] == '%08x' % slot)


def refusal(fn):
    try:
        fn()
    except savedit.SaveError as e:
        return e
    return None


class TakeOffAPiece(unittest.TestCase):
    def setUp(self):
        # Lucia's The Cartel Heist in SPARE, as the game (or a bundled copy) wrote it: every piece of the game outfit
        self.o = bundled('lucia', 'The Cartel Heist')
        self.assertIn(GAITER, [g for g, _ in self.o['kits']])
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN + [VEST])     # she owns the vest it holds (outfits.OWNED_ONLY)
        self.b, _ = X.apply(b, {'lucia': {'slots': {'%08x' % SPARE: {'kits': self.o['kits'], 'label': self.o['label']}}}})

    def target(self, kits):
        return {'kits': kits, 'label': self.o['label']}

    def test_taking_a_piece_off_keeps_the_rest(self):
        rest = [k for k in self.o['kits'] if k[0] != next(g for g, _ in self.o['kits'] if g != GAITER)]
        edit = {'lucia': {'slots': {'%08x' % SPARE: self.target(rest)}, 'acknowledgeUnverified': True}}
        for codes in X.check_pieces(self.b, edit)['lucia']['%08x' % SPARE].values():
            self.assertNotIn('unowned_garment', codes)
        out, log = savedit.apply(self.b, {'outfitEditor': edit})
        self.assertEqual([k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']], [g for g, _ in rest])
        self.assertIn(GAITER, [k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']])

    def test_not_into_another_outfit(self):
        mix = [[GAITER, dict(self.o['kits'])[GAITER]], [T.OWN[0], '44e21c90']]
        e = refusal(lambda: X.apply(self.b, {'lucia': {'slots': {'%08x' % OTHER: self.target(mix)}, 'acknowledgeUnverified': True}}))
        self.assertEqual(str(e), 'unowned_garment')
        self.assertEqual((e.detail, e.part, e.field), (GAITER, 'outfitEditor', 'lucia:%08x' % OTHER))

    def test_the_proven_refusals_stay(self):
        hid = next(iter(X.equip.HIDES['lucia']))                        # a piece a PS5 showed hiding a whole outfit
        kits = self.o['kits'][1:] + [['%08x' % hid, '44e21c90']]
        e = refusal(lambda: X.apply(self.b, {'lucia': {'slots': {'%08x' % SPARE: self.target(kits)}, 'acknowledgeUnverified': True}}))
        self.assertEqual((str(e), e.field), ('hides_outfit', 'lucia:%08x' % SPARE))

    def test_the_job_error_names_the_outfit(self):
        """What app.patch_prepare puts in the job's error: the code, the garment, and part/field for the page."""
        mix = [[GAITER, dict(self.o['kits'])[GAITER]], [T.OWN[0], '44e21c90']]
        e = refusal(lambda: savedit.apply(self.b, {'outfitEditor': {'lucia': {'slots': {'%08x' % OTHER: self.target(mix)},
                                                                               'acknowledgeUnverified': True}}}))
        self.assertEqual((str(e), getattr(e, 'detail', None), getattr(e, 'part', None), getattr(e, 'field', None)),
                         ('unowned_garment', GAITER, 'outfitEditor', 'lucia:%08x' % OTHER))


class RemoveFreesTheSlot(unittest.TestCase):
    def test_removed_is_empty_frees_room_and_stays_gone(self):
        b = T.save(lucia=T.full_outfits(), lucia_owned=T.OWN)
        c = T.chars(b)['lucia']
        self.assertEqual((c['inUse'], c['free']), (11, 0))
        clear = '%08x' % SPARE
        out, _ = savedit.apply(b, {'outfits': {'lucia': {'add': [], 'clear': [clear]}}})
        t = fl.Save(out).text(O.SEC)
        self.assertEqual(O._slots(t, O._layout(t)['lucia'])[SPARE], O.empty_text(SPARE))   # the game's own empty record
        c = T.chars(out)['lucia']
        self.assertEqual(c['inUse'], 10)
        self.assertTrue(next(x for x in c['outfitSlots'] if x['slot'] == clear)['empty'])
        self.assertTrue(slot_of(out, 'lucia', SPARE)['empty'])               # the Outfit editor reads it empty too
        self.assertEqual(savedit.apply(out, {'outfits': {'lucia': {'add': [], 'clear': [clear]}}})[1], [])   # again: nothing

    def test_a_removed_slot_takes_a_new_outfit(self):
        b = T.save(lucia={**T.full_outfits(), 0xa1205245: ((), 0, 0)}, lucia_owned=T.OWN)   # 10 filled, slot 6 empty
        self.assertEqual(T.chars(b)['lucia']['free'], 0)
        o = T.by('lucia', 'Nudist')
        out, log = savedit.apply(b, {'outfits': {'lucia': {'add': [o['id']], 'clear': ['%08x' % SPARE]}}})
        self.assertEqual(next(x for x in T.chars(out)['lucia']['outfits'] if x['id'] == o['id'])['state'], 'has')
        # the Outfit editor takes over a removed slot instead (the page drops the Remove: never both, outfit_slot_twice)
        target = {'kits': [[T.OWN[0], '44e21c90']], 'label': 'cbe62f7c'}
        both = {'outfits': {'lucia': {'add': [], 'clear': ['%08x' % SPARE]}}, 'outfitEditor': {'lucia': {'slots': {'%08x' % SPARE: target}}}}
        self.assertEqual(str(refusal(lambda: savedit.apply(b, both))), 'outfit_slot_twice')
        out, _ = savedit.apply(b, {'outfitEditor': {'lucia': {'slots': {'%08x' % SPARE: target}}}})
        self.assertEqual([k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']], [T.OWN[0]])

    def test_the_outfit_being_worn_stays(self):
        """outfits.py THE OUTFIT BEING WORN: Lucia wears her saved outfit in e251a9c6 directly; a Remove of it (as an older
        version saved one) is left out with a line in the log, the other Remove goes through."""
        own = 0xe251a9c6
        def entry(h, over, active=0x9d26590d):
            recs = [T.record(sl, *over.get(sl, (((0x239be3cc, 0x44e21c90),) if sl == 0x1116fccb else (), 0, 0))) for sl in O.SLOTS]
            return {'$key': '0x%08x' % h, '$0x05d6ce7c': recs, **{**T.EMPTY_REST, '$0x6a7e136d': {'$data': '0x%08x' % active}}}
        lucia = {**T.own_outfit(), SPARE: ([(int(T.OWN[1], 16), 0x44e21c90)], O.OUTFIT_LABEL, 0)}
        app = T.appearance(entries=[entry(0x072b3ff4, {}), entry(0xd058819f, lucia, active=own)])
        b = T.save(app=app, lucia_owned=T.OWN)
        sl = {x['slot']: x for x in T.chars(b)['lucia']['outfitSlots']}
        self.assertEqual((sl['%08x' % own]['worn'], sl['%08x' % SPARE]['worn']), (True, False))
        out, log = O.apply(b, {'lucia': {'add': [], 'clear': ['%08x' % own, '%08x' % SPARE]}})
        sl = {x['slot']: x for x in T.chars(out)['lucia']['outfitSlots']}
        self.assertEqual((sl['%08x' % own]['empty'], sl['%08x' % SPARE]['empty']), (False, True))
        self.assertEqual([x.get('kept') for x in log if x.get('kept')], ['%08x' % own])

    def test_the_outfit_editor_marks_leftovers(self):
        b = T.save(lucia={**T.own_outfit(), SPARE: ((), 0xe4cdbfa1, 0), OTHER: ((), O.OUTFIT_LABEL, 0)})
        self.assertEqual((slot_of(b, 'lucia', SPARE)['leftover'], slot_of(b, 'lucia', SPARE)['empty']), (True, False))
        self.assertFalse(slot_of(b, 'lucia', OTHER)['leftover'])               # a naked outfit the player saved: in use


def block(app, start, end):
    a = app.index(start)
    return app[a:app.index(end, a)]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageModel(unittest.TestCase):
    """The page's own helpers, run in Node with the rest stubbed: Saved outfits' draft and the Outfit editor's."""

    def run_js(self, body, oe=None, outfits=None, slots=None):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        parts = [block(app, '  const ofWho = v =>', '  const ofCount = '),
                 block(app, '  const ofSetDraft = ', '  const draftList = '),
                 block(app, '  const oeOrig = ', '  function oeKitInfo('),
                 "  const ofTrim = () => {};\n"]
        script = r"""
const toast = m => { out.toast = m; }, out = {};
const S = {drafts: {f: {outfits: """ + json.dumps(outfits or {}) + r""", outfitEditor: """ + json.dumps(oe or {}) + r"""}}};
const draftOf = f => S.drafts[f];
const OE = {hist: {}, check: {}};
const SL = """ + json.dumps(slots or []) + r""";
const C = {slots: SL};
const oeChar = () => C, oeAutoCheck = () => {};
const ofWornSlot = (file, who, slot) => (C.worn || []).includes(slot);
const oeDraft = (file, who) => { const d = draftOf(file); d.outfitEditor ||= {}; return d.outfitEditor[who] ||= {slots: {}}; };
const oeStaged = (file, who, slot) => { const pl = ofPlaces(file, who);
  return Object.values(pl).includes(slot) ? {by: 'replace'} : ofClears(file, who).includes(slot) ? {by: 'clear'} : null; };
""" + ''.join(parts) + body + "\nconsole.log(JSON.stringify(out));"
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    SLOTS = [{'slot': '563e915a', 'empty': False, 'leftover': False, 'listed': True, 'kits': [{'id': '49b92d9f', 'state': '44e21c90'}], 'label': 'cbe62f7c', 'flag': 0},
             {'slot': '6d89bedc', 'empty': False, 'leftover': True, 'listed': True, 'kits': [], 'label': 'e4cdbfa1', 'flag': 0},
             {'slot': 'a1205245', 'empty': True, 'leftover': False, 'listed': False, 'kits': [], 'label': '00000000', 'flag': 0}]

    def test_removed_reads_empty_and_free_in_the_outfit_editor(self):
        o = self.run_js(r"""
out.before = [oeNow('f', 'lucia', C, '563e915a') !== null, oeFree('f', 'lucia', C, SL[0])];
ofSetDraft('f', 'lucia', [], ['563e915a']);
out.after = [oeNow('f', 'lucia', C, '563e915a'), oeFree('f', 'lucia', C, SL[0]), oeFree('f', 'lucia', C, SL[1]), oeFree('f', 'lucia', C, SL[2])];
""", slots=self.SLOTS)
        self.assertEqual(o['before'], [True, False])
        self.assertEqual(o['after'], [None, True, True, False])          # removed: empty; a leftover: free; slot 6: never

    def test_the_outfit_being_worn_is_never_gone(self):
        o = self.run_js(r"""
C.worn = ['563e915a'];
ofSetDraft('f', 'lucia', [], ['563e915a']);                 // a Remove an older version saved for the worn slot
out.r = [oeNow('f', 'lucia', C, '563e915a') !== null, oeFree('f', 'lucia', C, SL[0])];
""", slots=self.SLOTS)
        self.assertEqual(o['r'], [True, False])

    def test_a_new_outfit_takes_over_the_remove_and_undo_puts_it_back(self):
        o = self.run_js(r"""
ofSetDraft('f', 'lucia', [], ['563e915a']);
oeSet('f', 'lucia', '563e915a', {kits: [['ae5dbc02', '44e21c90']], label: 'cbe62f7c', flag: 0});
out.set = [ofClears('f', 'lucia'), draftOf('f').outfitEditor.lucia.slots['563e915a'].kits.length, out.toast || null];
oeUndoStep('f');
out.undone = [ofClears('f', 'lucia'), Object.keys(draftOf('f').outfitEditor.lucia?.slots || {})];
""", slots=self.SLOTS)
        self.assertEqual(o['set'], [[], 1, None])                         # never both (outfit_slot_twice), no refusal toast
        self.assertEqual(o['undone'], [['563e915a'], []])

    def test_a_replace_still_belongs_to_saved_outfits(self):
        o = self.run_js(r"""
ofSetDraft('f', 'lucia', ['l-x'], ['563e915a'], {'l-x': '563e915a'});
oeSet('f', 'lucia', '563e915a', null);
out.r = [out.toast, ofClears('f', 'lucia')];
""", slots=self.SLOTS)
        self.assertEqual(o['r'], ['Saved outfits is changing this outfit. Undo it there first.', ['563e915a']])

    def test_clear_picks_keeps_the_removes(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        none = block(app, "    else if (a === 'of-none') {", '    wdRender(true);')
        self.assertIn('ofSetDraft(s.file, who, [], ofClears(s.file, who).filter(', none)


class PageWords(unittest.TestCase):
    def setUp(self):
        self.app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_both_views_and_the_counts(self):
        self.assertIn("if (r.by === 'clear') return {o: null, kits: [], label: null};", self.app)       # Your outfit slots
        self.assertIn("return slot in d ? d[slot] : oeGone(file, who, slot) ? null : oeOrig(c, slot); };", self.app)   # the editor
        for f in ("owned: ready.filter(o => ofHas(c, o)).length,", "const ofCan = (c, o) => !ofHas(c, o) &&"):
            self.assertIn(f, self.app)
        self.assertNotIn("o.state === 'has' ? 'Already", self.app)

    def test_a_refused_outfit_says_which_and_opens_it(self):
        # 1.53.0: the refusal is a problem card, its Why the outfit's own words and its fix the way to it
        self.assertIn("const oe = oeErrHtml(e);", self.app)
        self.assertIn("whyHtml: oe, fixHtml: oe ? oeFixButton(e) : ''", self.app)
        self.assertIn("jobProblem({...job.error, slot: job.error?.slot || job.slotFile", self.app)
        self.assertIn('data-act="oe-goto"', self.app)
        self.assertIn("if (a === 'oe-goto' || a === 'oe-allow-goto') {", self.app)
        self.assertIn("if (d.outfitEditor && !opts.checked) {", self.app)            # the editor's check before Save edits
        for w in ('Lucia', 'Jason'):
            for t in ('%s’s Outfit {0} can’t be saved yet.' % w, 'Take it off, or put back the rest of the game outfit it comes with.',
                      'Open this outfit in the Outfit editor', 'Its slot is free: dress the character here to make a new outfit in it.'):
                for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
                    self.assertTrue(json.loads(f.read_text('utf-8')).get(t), (f.name, t))


if __name__ == '__main__':
    unittest.main()
