"""Three small 1.61.0 fixes (smallfix-161).

1. GitHub #401: the game's Photo Studio greys out most options while Lucia's Stripper or a Nudist costume outfit is
   worn, as in a cutscene. The ready-made outfits and the Outfit editor say so on those outfits (outfits.py PHOTO LOCK,
   the page's PHOTO_TIP). Nothing written to a save changes.
2. GitHub #380: the Officer XXX outfit's "Uniform cap" (c8d69f59) is also found by "costume cap" (garmentnames.ALSO);
   its name stays.
3. Discord, 13 Dec 2026: the tail light tint's None did nothing. It wrote the word light_tint_rear_none (ef849027),
   which no save read holds; a car with no rear tint has no rear tint word. Now None takes the word out, as the stock
   does (garage.py REAR TINT NONE). The headlight tint's "No Tint" is a shop item the game writes and stays as it was.
Synthetic saves and copies of test saves in a temporary folder (skipped when the save is not on this computer)."""
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import garage
import garagemods as gm
import garmentnames as GN
import itemcatalog as IC
import items
import outfitdata as D
import outfiteditor as X
import outfits as O
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
PHOTO_TIP = 'The game locks Photo Studio while this outfit is worn. Change outfit to use it.'
STRIPPER, NUDIST = 0xfb4c383c, 0xe4cdbfa1
CAP = 'c8d69f59'
REAR_NONE, RED, FRONT_NONE = 0xef849027, 0x6d956233, 0x23ec9125
TEST_SAVE = ('/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
             'sdimg_SAVEDATASARC0005/SARC0005')
TEST_CAR = 0x190407df                     # its cc8a305c: no rear tint word, a model whose configurations have one
M32 = 0xffffffff


# ---------------------------------------------------------------- 1. Photo Studio (GitHub #401)
class PhotoLock(unittest.TestCase):
    def test_the_two_labels(self):
        self.assertEqual(O.PHOTO_LOCK_LABELS, ('e4cdbfa1', 'fb4c383c'))
        self.assertEqual({h: D.SHOWN_LABELS[h][0] for h in O.PHOTO_LOCK_LABELS}, {'e4cdbfa1': 'Nudist', 'fb4c383c': 'Stripper'})
        for h in (STRIPPER, NUDIST, 'FB4C383C', 'e4cdbfa1'):
            self.assertTrue(O.photo_locked(h), h)
        for h in (None, 0, 0xcbe62f7c, 'bae85d3d'):               # none, the generic "Outfit", Officer XXX
            self.assertFalse(O.photo_locked(h), h)

    def test_ready_made_outfits_say_it(self):
        r = O.read(T.save())
        locked = {o['id'] for c in r['characters'] for o in c['outfits'] if o['photoLocked']}
        want = {o['id'] for o in D.OUTFITS if o['name'] in ('Stripper', 'Nudist')}
        self.assertEqual(want, {'l-880274e1', 'j-e251a9c6', 'l-e251a9c6', 'l-fd375f91'})
        self.assertEqual(locked, want)

    def test_outfit_slots_say_it(self):
        b = T.save(lucia={0xe251a9c6: ([(0xc0c41438, 0x44e21c90)], NUDIST, 0),
                          0x880274e1: ([(0x5fbc5b9f, 0x44e21c90)], STRIPPER, 0)})
        c = next(c for c in O.read(b)['characters'] if c['key'] == 'lucia')
        on = {s['slot'] for s in c['outfitSlots'] if s['photoLocked']}
        self.assertEqual(on, {'e251a9c6', '880274e1'})
        self.assertEqual(X.read(b)['photoLockLabels'], ['e4cdbfa1', 'fb4c383c'])

    def test_page_says_it(self):
        self.assertIn("const PHOTO_TIP = '%s';" % PHOTO_TIP, APP)
        self.assertEqual(APP.count('${photoTipLi(o.photoLocked)}'), 2)            # both ready-made outfit lists
        self.assertIn('const photoHit = oePhotoLocked(D_, t?.label);', APP)        # an outfit slot in the Outfit editor
        self.assertIn('oePhotoLocked(D_, c.slots.find(x => x.slot === cur.slot)?.label) ? photoTipNote()', APP)   # the outfit worn
        self.assertIn("(D_?.photoLockLabels || []).includes(String(label).toLowerCase())", APP)


# ---------------------------------------------------------------- 2. "costume cap" (GitHub #380)
class CostumeCap(unittest.TestCase):
    def test_a_search_word_not_a_new_name(self):
        self.assertEqual(GN.ALSO[CAP], ['costume cap'])
        self.assertEqual(GN.LABELS[CAP][0], 'Uniform cap')
        self.assertIn(CAP, {e['id'] for e in IC.ITEMS})
        self.assertIs(items.catalog()['also'], GN.ALSO)
        officer = next(o for o in D.OUTFITS if o['who'] == 'jason' and o['name'] == 'Officer XXX')
        self.assertIn(CAP, dict(officer['kits']))

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_found_by_it(self):
        import test_tomas_pendant_157 as TP
        s = TP.Search()
        self.assertEqual(s.run_search('en', ['costume cap', 'Costume Cap', 'uniform cap', 'costume hat'], item=CAP),
                         [True, True, True, False])
        self.assertEqual(s.run_search('de', ['Kostümmütze'], item=CAP), [True])
        self.assertEqual(s.run_search('en', ['costume cap'], item='94bc036d'), [False])    # not on another item


# ---------------------------------------------------------------- 3. tail light tint None
def words_of(b, key):
    s = fl.Save(b)
    recs = fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
    r = next(r for r in recs if r[garage.K_REC_ID] & M32 == key)
    return list(garage.record_words(garage._record_raw(r)))


def mods(key, set_):
    return {'mods': [{'key': fl.hexid(key), 'set': {k: None if w is None else fl.hexid(w) for k, w in set_.items()}}],
            'experimental': True}


class RearTintNone(unittest.TestCase):
    def test_none_is_the_stock_on_every_model(self):
        self.assertEqual(garage.REAR_TINT_NONE, REAR_NONE)
        self.assertEqual(garage.J('light_tint_rear_none'), REAR_NONE)
        self.assertEqual(gm.NAME[REAR_NONE], 'None')
        for mh, d in gm.MODS.items():
            if 'light_tint_rear' in d:
                self.assertEqual(garage._check_mods(mh, [('light_tint_rear', REAR_NONE)]), {'light_tint_rear': (None, 0)})
                self.assertEqual(garage._check_mods(mh, [('light_tint_rear', RED)]), {'light_tint_rear': (RED, 0)})
        # forced on a model without the slot: nothing to write
        bare = next(mh for mh, d in gm.MODS.items() if 'light_tint_rear' not in d and 'light_tint_front' in d)
        self.assertEqual(garage._check_mods(bare, [('light_tint_rear', REAR_NONE)], force=True), {'light_tint_rear': (None, 0)})

    def test_headlight_no_tint_is_written_as_before(self):
        mh = next(mh for mh, d in gm.MODS.items() if 'light_tint_front' in d)
        self.assertEqual(gm.NAME[FRONT_NONE], 'No Tint')
        self.assertEqual(garage._check_mods(mh, [('light_tint_front', FRONT_NONE)]),
                         {'light_tint_front': (FRONT_NONE, gm.ITEM[FRONT_NONE])})

    @unittest.skipUnless(os.path.exists(TEST_SAVE), 'the test save is not on this computer')
    def test_on_a_copy_of_the_test_save(self):
        tmp = tempfile.mkdtemp(prefix='sg-smallfix161-')
        try:
            p = os.path.join(tmp, 'SARC0005')
            shutil.copyfile(TEST_SAVE, p)
            with open(p, 'rb') as fh:
                b = fh.read()
            w0 = words_of(b, TEST_CAR)
            rear = set(gm.words(gm.LISTS['light_tint_rear']))
            self.assertFalse(set(w0) & rear)                  # how the game keeps "no rear tint": no word at all
            red, _ = garage.apply(b, mods(TEST_CAR, {'light_tint_rear': RED}))
            self.assertEqual(words_of(red, TEST_CAR), w0 + [RED])
            none, _ = garage.apply(red, mods(TEST_CAR, {'light_tint_rear': REAR_NONE}))
            self.assertEqual(words_of(none, TEST_CAR), w0)    # the red word out, none written
            stock, _ = garage.apply(red, mods(TEST_CAR, {'light_tint_rear': None}))
            self.assertEqual(none, stock)                      # None writes what the stock writes
            self.assertEqual(garage.apply(b, mods(TEST_CAR, {'light_tint_rear': REAR_NONE})), (b, []))   # already none
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_page(self):
        self.assertIn("const GE_REAR_NONE = 'ef849027';", APP)
        self.assertIn("(sl.options || []).filter(p => !geNoneWord(sl, p) || p === keep)", APP)
        self.assertEqual(APP.count('geOptions(s.file, sl, cur)'), 3)                  # the Mod shop and both studio lists
        # the stock entry is None for the tail light tint: the Mod shop (its list and its names) and both studios
        self.assertEqual(APP.count("T(sl.slot === 'light_tint_rear' ? 'None' : 'Factory')"), 4)
        self.assertEqual(APP.count("T(sl.slot === 'light_tint_rear' ? 'None' : 'Stock')"), 2)
        self.assertIn("(sl.slot !== 'light_tint_rear' || p !== 'ef849027' || p === cur)", APP)     # the studio's full list too
        self.assertIn("if (k === 'lr' && w != null && (w >>> 0) === 0xef849027) w = null;", APP)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_lists_leave_the_word_out(self):
        import nodescript
        start = APP.index('  const GE_REAR_NONE = ')
        block = APP[start:APP.index('  function gePicks(', start)]
        script = ("const geName = (f, p) => ({ef849027: 'None', '6d956233': 'Red'})[p] || null, geGroup = () => null, "
                  "geWheelType = () => '';\n" + block + r"""
const assert = require('node:assert/strict');
const rear = {slot: 'light_tint_rear', options: ['6d956233', 'ef849027']}, front = {slot: 'light_tint_front', options: ['23ec9125']};
assert.deepEqual(geOptions('f', rear).map(o => o.p), ['6d956233']);
assert.deepEqual(geOptions('f', rear, 'ef849027').map(o => o.p).sort(), ['6d956233', 'ef849027']);
assert.deepEqual(geOptions('f', front).map(o => o.p), ['23ec9125']);
""")
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)


# ---------------------------------------------------------------- the words, in every language
class Text(unittest.TestCase):
    def test_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for k in (PHOTO_TIP, 'costume cap', 'None'):
            self.assertNotIn('—', k)
            for lang, d in LANGS.items():
                with self.subTest(lang=lang, key=k):
                    self.assertTrue(d.get(k), 'missing')
                    self.assertNotIn('—', d[k])
        self.assertNotIn(re.sub(r'\W', '', PHOTO_TIP), {re.sub(r'\W', '', LANGS[x][PHOTO_TIP]) for x in LANGS})   # translated


if __name__ == '__main__':
    unittest.main()
