"""The item cap after sviviid's report (Discord, 1.56.0 and 1.57.0): Lucia had 5,891 Items entries, past the 5,792 Save
Garage writes. Removing her unused garments (Remove owned clothing) together with a car for Jason was refused as
"Lucia's inventory is full", so nothing was written and the count never went down; the page's counts didn't go down
for staged removals either, and nothing said what the 5,891 were.

Now (1.57.1): savedit.apply takes the removals out before the parts that add rows, and an edit may leave an inventory
with as many Items entries as it had when the edit began (money.edit_start), so removing 50 garments makes room for a
car in the same edit; the Garage's refusal says every vehicle is in Lucia's inventory (garage.VEHICLES_NOTE); the Garage
trunk's contents keep the same cap as every other add; invslots.py says what takes each character's slots and can take
out the bank rows the game never spends from (another editor's "$1,000,000,000" bank); the page subtracts staged
removals from its counts and says it all in 14 languages. Synthetic saves, and the corpus saves where this computer has
them (skipped otherwise)."""
import json
import os
import pathlib
import shutil
import sys
import unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import garage
import invslots
import items
import money as M
import removeclothes as R
import savedit
import test_outfits as T
from test_remove_clothing import lucia_garments, owned

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = '/home/helm/projects/gta-6-save/research_scratch/'
REAL = P + 'local_save_structure/data/decrypted-original/sdimg_sce_sdmemory/memory.dat'      # 50 garments to offer
VIC100 = P + 'megasave/vic100/dec/sdimg_sce_sdmemory/sdimg_sce_sdmemory/memory.dat'        # 665 unused bank rows
SVIVIID = 5891
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')


def fill(b, n=SVIVIID):
    """b with Lucia's inventory filled to n Items entries by pocket rows (past the cap: as another editor leaves it)."""
    have = M.item_counts(b)[0]
    with mock.patch.object(items, 'ITEM_HEADROOM', 100000):
        b, added = items.add_pocket_rows(b, 'lucia', [0x10000000 + i for i in range(n - have)])
    assert M.item_counts(b)[0] == n
    return b


def refusal(fn):
    try:
        fn()
    except (fl.FeatureError, M.SaveError) as e:
        return str(e), getattr(e, 'detail', None)
    return None


class Floor(unittest.TestCase):
    def test_edit_start(self):
        self.assertEqual(M.item_cap(5900, who='lucia'), 5900)
        with M.edit_start({'lucia': 6000}):
            self.assertEqual(M.item_cap(5900, who='lucia'), 6000)     # what she had when the edit began
            self.assertEqual(M.item_cap(5900, who='jason'), 5900)
            self.assertEqual(M.item_cap(5900), 5900)                  # no character: as before
            self.assertFalse(M.item_over(5900, 100, who='lucia'))
            self.assertTrue(M.item_over(5900, 101, who='lucia'))
            self.assertEqual(M.item_detail('lucia', 5900, 101), 'lucia: 5900 in use, 101 to add, at most 6000')
        self.assertEqual(M.item_cap(5900, who='lucia'), 5900)         # only for the edit
        self.assertEqual(M.item_cap(10, who='lucia'), 5792)


class SameEdit(unittest.TestCase):
    """Lucia at 5,891 on the small synthetic save, with four garments to remove."""

    @classmethod
    def setUpClass(cls):
        cls.plain = lucia_garments(4)
        cls.new = lucia_garments(10)[4:]
        cls.b = fill(T.save(lucia=T.own_outfit(), lucia_owned=T.OWN + cls.plain))

    def test_removal_alone_lowers_the_count(self):
        self.assertEqual(R.status(self.b)['lucia']['count'], 4)
        out, _ = savedit.apply(self.b, {'removeClothing': {'all': ['lucia']}})
        self.assertEqual(M.item_counts(out)[0], SVIVIID - 4)

    def test_removal_makes_room_for_adds_in_the_same_edit(self):
        # 1.57.0 refused this: the Wardrobe's add was checked against 5,891 before the removal ran
        out, log = savedit.apply(self.b, {'removeClothing': {'all': ['lucia']},
                                          'items': {'add': [{'owner': 'lucia', 'item': i} for i in self.new[:3]]}})
        self.assertEqual(M.item_counts(out)[0], SVIVIID - 1)
        self.assertEqual(owned(out, 'lucia'), set(T.OWN + self.new[:3]))   # "all" took out only what was there before

    def test_never_past_what_it_had(self):
        e = refusal(lambda: savedit.apply(self.b, {'removeClothing': {'all': ['lucia']},
                                                  'items': {'add': [{'owner': 'lucia', 'item': i} for i in self.new[:5]]}}))
        self.assertEqual(e, ('item_limit', 'lucia: 5887 in use, 5 to add, at most 5891'))
        e = refusal(lambda: savedit.apply(self.b, {'items': {'add': [{'owner': 'lucia', 'item': self.new[0]}]}}))
        self.assertEqual(e, ('item_limit', 'lucia: 5891 in use, 1 to add, at most 5891'))   # adds alone: as before

    def test_slots_status(self):
        st = invslots.status(self.b)
        for who in ('lucia', 'jason'):
            c = st[who]
            self.assertEqual(sum(c['groups'].values()), c['items'], who)
            self.assertEqual(c['bankRows'], 0)
        self.assertEqual(st['lucia']['items'], SVIVIID)
        self.assertEqual(st['lucia']['cap'], SVIVIID)
        self.assertGreaterEqual(st['lucia']['groups']['clothing'], 4)
        self.assertGreaterEqual(st['lucia']['groups']['other'], SVIVIID - 600)   # the pocket rows
        self.assertEqual(refusal(lambda: invslots.apply(self.b, {'bankRows': ['lucia']}))[0], 'not_offered')
        for bad in ({'bankRows': ['bob']}, {'bankRows': 'lucia'}, {'other': 1}, []):
            self.assertEqual(refusal(lambda: invslots.apply(self.b, bad))[0], 'bad_request', bad)


@unittest.skipUnless(os.path.isfile(REAL), 'the playthrough save is not on this computer')
class Garage(unittest.TestCase):
    """sviviid's case on a real playthrough save filled to 5,891: the removals and a car in one edit."""

    @classmethod
    def setUpClass(cls):
        cls.b = fill(open(REAL, 'rb').read())
        r = garage.read(cls.b)
        cls.model = next(c['model'] for c in r['catalogue'] if not c['owned'] and c['tag'] == 'garage_seen'
                         and not c['noRecord'] and not c['special'])

    def test_car_alone_says_the_vehicles_are_lucias(self):
        e = refusal(lambda: savedit.apply(self.b, {'garage': {'add': [{'model': self.model}]}}))
        self.assertEqual(e[0], 'item_limit')
        self.assertRegex(e[1], r'^lucia: 5891 in use, \d+ to add, at most 5891; vehicles of both characters are kept in lucia\'s inventory$')

    def test_car_with_removals_goes_through(self):
        self.assertEqual(R.status(self.b)['lucia']['count'], 50)
        out, log = savedit.apply(self.b, {'removeClothing': {'all': ['lucia']}, 'garage': {'add': [{'model': self.model}]}})
        n = M.item_counts(out)[0]
        self.assertLess(n, SVIVIID)
        self.assertGreater(n, SVIVIID - 50)
        self.assertTrue(any(x.get('label') == 'Clothing removed (Lucia)' for x in log))


@unittest.skipUnless(os.path.isfile(VIC100), 'the 100% save is not on this computer')
class Bank(unittest.TestCase):
    """The "100%" save passed around: 665 money rows after the first under BuckMe's $1,500,000 box."""

    @classmethod
    def setUpClass(cls):
        cls.b = open(VIC100, 'rb').read()

    def test_status(self):
        c = invslots.status(self.b)['lucia']
        self.assertEqual((c['bankRows'], c['bankNow'], c['bankAfter']), (665, 4146040, 1646040))
        self.assertEqual(sum(c['groups'].values()), c['items'])
        self.assertGreaterEqual(c['groups']['money'], 665)
        self.assertEqual(invslots.status(self.b)['jason']['bankRows'], 0)

    def test_cleanup(self):
        n0 = M.item_counts(self.b)[0]
        stats0 = M.scan(self.b)['stats']
        out, log = savedit.apply(self.b, {'slotsCleanup': {'bankRows': ['lucia']}})
        bank = next(x for x in M.scan(out)['items'] if x['kind'] == 'bank')
        self.assertEqual((bank['value'], bank['extraRows']), (1646040, 0))
        self.assertEqual(M.item_counts(out)[0], n0 - 663)            # 665 out, 2 first rows the bank edit gave
        self.assertEqual(M.item_counts(out)[1], M.item_counts(self.b)[1])
        s = M.scan(out)
        spend = [i for i, sid in enumerate(s['statIds']) if sid == s['statBases']['checking']]
        self.assertEqual([s['stats'][i] for i in spend], [stats0[i] for i in spend])   # what the game spends: unchanged
        self.assertEqual(s['ledger_last']['balance'], 1646040)
        x = next(x for x in log if x.get('step') == 'slotsCleanup')
        self.assertEqual((x['from'], x['to'], x['experimental']), (n0, n0 - 663, True))
        self.assertEqual(x['label'], 'Unused bank rows taken out (Lucia): 663 inventory slots freed')
        self.assertEqual(invslots.status(out)['lucia']['bankRows'], 0)
        self.assertEqual(refusal(lambda: invslots.apply(out, {'bankRows': ['lucia']}))[0], 'not_offered')


class App(unittest.TestCase):
    def test_patch_edits(self):
        import app
        self.assertEqual(app.patch_edits({'slotsCleanup': {'bankRows': ['lucia']}})['slotsCleanup'], {'bankRows': ['lucia']})
        with self.assertRaises(ValueError):
            app.patch_edits({'slotsCleanup': ['lucia']})
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn("out['slots'] = invslots.status(b)", src)
        self.assertIn("for part in ('removeItems', 'removeClothing', 'slotsCleanup'):", src)   # the Completion preview

    def test_order(self):
        src = (ROOT / 'engine' / 'savedit.py').read_text('utf-8')
        body = src[src.index('def _apply('):]
        for part in ('removeItems', 'removeClothing', 'slotsCleanup'):
            self.assertLess(body.index("edits.get('%s')" % part), body.index("edits.get('garage')"), part)
        self.assertLess(body.index("edits.get('raw')"), body.index("edits.get('removeItems')"))   # rows named by index first
        g = (ROOT / 'engine' / 'garage.py').read_text('utf-8')
        self.assertNotIn("> ITEM_BUDGET:\n                    raise fl.FeatureError('item_limit')", g)


NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const line = a => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf('\n', i) + 1); };
const take = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return src.slice(i, j); };
const nf = {format: n => Number(n).toLocaleString('en-US')}, esc = s => String(s), ic = () => '', riskTag = () => '[exp]';
const whoName = k => k === 'jason' ? 'Jason' : 'Lucia';
let DRAFT = {};
const draftOf = () => DRAFT, S = {items: {}, garage: {}};
const WDX = {max: 5492, headroom: 300};
const wdChar = (f, w) => S.items[f]?.characters?.find(c => c.key === w);
const wdEstimate = () => ({rows: 0}), consRows = () => 0, missingAmmoRows = () => 0, ofRows = () => 0;
let GA = 0;
const gaEstimate = () => ({rows: GA});
eval(line('  const itemNum =') + take('  const itemFullText =', '  const itemExpText') + line('  const itemLimitDetail =') + line('  const itemLimitGroups =') + line('  const CARS_IN_LUCIA =')
  + line('  const ITEM_SEEN') + line('  const itemCap =') + line('  const scCount =') + line('  const scReview =')
  + grab('luciaSlots') + grab('jasonSlots') + grab('rmSlotRows') + take('  const SLOT_GROUPS =', '  function wdSlotsPanel(') + grab('wdSlotsPanel') + `
const out = {};
S.items.f = {characters: [{key: 'lucia', items: 5891}, {key: 'jason', items: 3000}],
  removableClothing: {lucia: {count: 120}, jason: {count: 7}},
  slots: {lucia: {items: 5891, cap: 5891, bankRows: 665, bankNow: 4146040, bankAfter: 1646040,
                  groups: {clothing: 2000, looks: 50, weapons: 2100, vehicles: 700, money: 700, other: 341}},
          jason: {items: 3000, cap: 5792, bankRows: 0, groups: {clothing: 1500, looks: 20, weapons: 1400, vehicles: 0, money: 3, other: 77}}}};
out.before = [luciaSlots('f'), jasonSlots('f')];
DRAFT = {removeClothes: {all: ['lucia'], pick: {'jason:a': {owner: 'jason', item: 'a'}}}, removeItems: {'lucia:b': {owner: 'lucia', item: 'b'}}, slotsCleanup: {bankRows: ['lucia']}};
out.after = [luciaSlots('f'), jasonSlots('f')];
out.review = scReview(DRAFT.slotsCleanup, 'f');
out.panel = wdSlotsPanel({file: 'f'}, 'lucia');
out.panelJ = wdSlotsPanel({file: 'f'}, 'jason');
out.cars = itemFullText('lucia', 5891, 7, 5891, true, itemLimitDetail("lucia: 5891 in use, 7 to add, at most 5891; vehicles of both characters are kept in lucia's inventory").cars);
out.plain = itemFullText('lucia', 5492, 400, 5792, true, itemLimitDetail('lucia: 5492 in use, 400 to add, at most 5792').cars);
console.log(JSON.stringify(out));`);
"""


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import nodescript
        r = nodescript.run(['node', '-e', NODE, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr[-2000:]
        cls.out = json.loads(r.stdout)

    def test_counts_go_down_with_staged_removals(self):
        self.assertEqual(self.out['before'], [5891, 3000])
        self.assertEqual(self.out['after'], [5891 - 120 - 1 - 665, 3000 - 1])
        self.assertEqual(self.out['review'], [{'label': 'Unused bank rows taken out (Lucia)', 'value': '', 'newValue': 665}])

    def test_panel(self):
        p = self.out['panel']
        self.assertLess(p.index('Weapons, their kits and parts'), p.index('Clothing'))     # the most first
        self.assertIn('Lucia has 5,891 items, and Save Garage writes at most 5,891.', p)
        self.assertIn('With the picks: 5,105.', p)
        self.assertIn('Every vehicle, Jason’s too, is kept in Lucia’s inventory in the save', p)
        self.assertIn('BuckMe then shows $1,646,040 instead of $4,146,040: the money the game can spend.', p)
        self.assertIn('Keep the bank rows', p)                     # staged
        self.assertIn('data-act="sc-bank"', p)
        j = self.out['panelJ']
        self.assertNotIn('Vehicles and properties', j)            # none of Jason's
        self.assertNotIn('sc-bank', j)
        self.assertIn('To make room, remove owned clothing he doesn’t use (below)', j)

    def test_car_sentence_only_for_cars(self):
        self.assertTrue(self.out['cars'].endswith(' Every vehicle, Jason’s too, is kept in Lucia’s inventory in the save, so cars count against her items. '
                                                  'To make room, remove owned clothing she doesn’t use (Wardrobe and gear, Tools & hair), take items out from under her guns (Weapon parts, What this gun has in this save), or pick fewer items.'))
        self.assertNotIn('Every vehicle', self.out['plain'])

    def test_wired(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for s in ("...(scCount(d.slotsCleanup) ? {slotsCleanup: {bankRows: [...d.slotsCleanup.bankRows]}} : {}),",
                  "if (a === 'sc-bank' || a === 'slots-go') { onSlots(a, b); return; }",
                  "const fixes = [wdWornFix(s, who), wdSlotsPanel(s, who),", "${slotsGoBtn('lucia')}", "scReview(d.slotsCleanup, s.file)",
                  "+ '|' + rcKey(e?.removeClothing) + scKey(e?.slotsCleanup) + '|'"):
            self.assertIn(s, js)
        self.assertNotIn('—', js[js.index('  const SLOT_GROUPS ='):js.index('  // "Remove owned clothing" (1.52.0')])


class Translated(unittest.TestCase):
    def test_every_language(self):
        sys.path.insert(0, '/home/helm/projects/gta-6-save/dev_scratch/i18n')
        keys = ['Every vehicle, Jason’s too, is kept in Lucia’s inventory in the save, so cars count against her items.',
                'See what takes the slots', 'Hair, make-up, tattoos and other wardrobe items', 'Weapons, their kits and parts',
                'Vehicles and properties (both characters’)', 'Money (bank and cash)', 'Other items (pockets, collectibles, phone)',
                'Unused bank rows', '{0} money rows sit under one of BuckMe’s boxes, left by another editor’s money.',
                'The game never spends from them.', 'Taking them out frees about {0} slots.',
                'BuckMe then shows {0} instead of {1}: the money the game can spend.', 'Keep the bank rows',
                'Take out the unused bank rows ({0})', 'Lucia has {0} items, and Save Garage writes at most {1}.',
                'Jason has {0} items, and Save Garage writes at most {1}.', 'With the picks: {0}.',
                'To make room, remove owned clothing she doesn’t use (below), or take items out from under her guns (Weapon parts, What this gun has in this save).',
                'To make room, remove owned clothing he doesn’t use (below), or take items out from under his guns (Weapon parts, What this gun has in this save).',
                'Save Garage never takes out story items, items being worn or items in a saved outfit.',
                'Unused bank rows taken out (Lucia)', 'Unused bank rows taken out (Jason)',
                'Unused bank rows taken out (Lucia): {0} inventory slots freed', 'Unused bank rows taken out (Jason): {0} inventory slots freed',
                'Inventory slots', 'Clothing']
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text('utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (code, k))
                self.assertNotIn('—', d[k])
                self.assertEqual(('{0}' in k, '{1}' in k), ('{0}' in d[k], '{1}' in d[k]), (code, k))


if __name__ == '__main__':
    unittest.main()
