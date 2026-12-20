# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""sharecodemodel-164 (Discord #vehicle-support, threads SLED HOSS 1581183661271678986, Titan Marshall, weaponized v2):
a shared SGV2 vehicle code "looks fine" (it decodes to the right model and words) but imports as a plain base car, or is
pasted onto a car of another model, and the player is confused. The decode is not changed; the import message is.

engine/vehicleshare.notes() now adds a 'stock' note when a code's record is exactly the model's stock build (no custom
parts): a car built in the game but never parked and saved first shares this way, so the honest message says the record
is stock and may have come from a car that was not saved first. The import card (ui/app.js vshNotes/vshCard) also names
the model the code is for on the success line, and when a code is pasted to replace a car of another model it says so
plainly. No change to how an existing code decodes: a custom build still carries all its words and gets no stock note."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py and the engine, when run on its own

import synth  # noqa: F401 (puts engine/ on the path)
import garage as g
import garagemods as gm
import garagestock as gs
import vehicleshare as vs
import test_vehicle_share as tv

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')
KEY = tv.KEY

# the new English strings the import card draws (checked on the page and in every language)
STRINGS = (
    'This code is for:',
    'This code is a different model from the car it replaces.',
    'The spot will hold the code’s model, not the one there now.',
    'This code’s record is the model’s stock build: no custom parts, upgrades or mod rows.',
    'If you expected a custom build, the car it was shared from may not have been saved in the game first '
    '(a car built but never parked and saved shares as its stock version), or a different code was shared.',
)


def a_stock_model():
    """A model Save Garage has a stock build for, with a readable label: the car dict of exactly that stock build."""
    for mh in sorted(gs.STOCK):
        if mh in g.MODELS and vs._base(mh, vs.BASE_STOCK, 0):
            words = vs._base(mh, vs.BASE_STOCK, 0)
            car = {'model': '%08x' % mh, 'preset': '00000000', 'name': ['00000000', '00000000'],
                   'plate': vs.PLACEHOLDERS[0], 'words': ['%08x' % w for w in words], 'rows': []}
            return mh, vs.check_car(car)
    raise unittest.SkipTest('no model with a stock build')


class TheStockNote(unittest.TestCase):
    def test_a_stock_record_notes_the_unsaved_state(self):
        mh, car = a_stock_model()
        kinds = [n['kind'] for n in vs.notes(car)]
        self.assertIn('stock', kinds)

    def test_a_custom_record_has_no_stock_note(self):
        # tv.a_car() is a Chavos XS with custom words; the full car_save export carries many more
        self.assertNotIn('stock', [n['kind'] for n in vs.notes(vs.check_car(tv.a_car()))])
        x = vs.export(tv.car_save(), KEY)['car']
        self.assertNotIn('stock', [n['kind'] for n in vs.notes(x)])

    def test_one_added_word_is_no_longer_stock(self):
        mh, car = a_stock_model()
        car2 = vs.check_car(dict(car, words=car['words'] + ['13572468']))
        self.assertNotIn('stock', [n['kind'] for n in vs.notes(car2)])

    def test_the_decode_is_unchanged(self):
        # a real custom code still decodes to every word and row (no stock note, nothing dropped on the way in)
        x = vs.export(tv.car_save(), KEY)
        back = vs.decode(x['code'])
        self.assertEqual(back['words'], x['car']['words'])
        self.assertEqual(back['model'], x['car']['model'])


class ModelAndDroppedParts(unittest.TestCase):
    """Importing a code for model X onto a car of another model reports the model and the parts that did not fit."""
    def setUp(self):
        self.b = tv.car_save()                           # Chavos XS at key 1001, Comet S2 at key 1002 (another model)
        self.mh = tv.H['chavosxs']
        mine, own = gm.slots(self.mh), vs._own_words(self.mh)
        owners, where = vs._body_index()
        others = [w for w in sorted(owners) if self.mh not in owners[w] and w not in own]
        self.left = next('%08x' % w for w in others if not any(s in mine for s in where[w]))
        x = vs.export(self.b, KEY)['car']
        self.car = dict(x, words=x['words'] + [self.left])   # a part of another car, with no slot on the Chavos XS

    def test_the_message_names_the_model_and_the_dropped_part(self):
        # onto the Comet S2's spot (a different model): the check names the Chavos XS and the note lists the dropped part
        p = vs.preview(self.b, self.car, {'replace': '00001002'})
        self.assertIsNone(p['refused'])
        self.assertEqual(p['check']['label'], g.model_label(self.mh))
        skipped = next(n for n in p['notes'] if n['kind'] == 'parts_skipped')
        self.assertEqual(skipped['words'], [self.left])
        self.assertIn('log', p['trial'])                 # the whole edit was tried on this save


class TheImportCard(unittest.TestCase):
    def setUp(self):
        self.app = UI.read_text('utf-8')

    def test_the_success_line_names_the_model(self):
        self.assertIn("T('This code is for:')", self.app)

    def test_the_replace_mismatch_note(self):
        self.assertIn("repl.v.model !== x.car.model", self.app)
        self.assertIn("T('This code is a different model from the car it replaces.')", self.app)
        self.assertIn("The spot will hold the code’s model, not the one there now.", self.app)

    def test_the_stock_note_is_drawn(self):
        self.assertIn("n.kind === 'stock'", self.app)
        self.assertIn("This code’s record is the model’s stock build", self.app)

    def test_in_all_15_languages(self):
        for k in STRINGS:
            self.assertIn("'%s'" % k, self.app)
            self.assertNotIn('—', k)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for k in STRINGS:
                self.assertTrue(d.get(k), (lang, k[:40]))
                self.assertNotIn('—', d[k])


if __name__ == '__main__':
    unittest.main()
