"""Consumables, 1.57.0 (Discord "Molly", dihhzillaa: "add molly to our consumables from the Adventures in Babysitting
mission"). The molly of that mission is commodity_molly (f7e34c21): drug loot the item database keeps only in a stash
bag or the shared slot, never in a pocket, with no use, and in no save, so it isn't offered. Checked here:
  * the Coke Baggie (86c4f67d) is offered with the rest, to 1 (the most on a game-written row);
  * five pocket consumables of the item database no game-written save holds (Trauma Kit, First Aid Kit, Energy Bar,
    Veterinary Pills, Pet Snacks x10) are offered as experimental: only when picked, never in 'all', to the pocket
    slot's stack limit, written as the rest are;
  * molly and the other drug commodities are refused (not_offered);
  * the Trunk Editor's Consumables group takes the Coke Baggie, not the experimental five;
  * on the development machine's saves, when present: Jason's game-written Coke Baggie reads as full, and every
    consumable applies to a game-written save and again changes nothing;
  * the page (the Experimental switch, Fill all leaving the five out) and all 14 languages."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import test_consumables as TC
import consumables as C
import featurelib as fl
import garage
import money as M
import savedit

J = M.joaat
ROOT = pathlib.Path(__file__).resolve().parent.parent
COKE = 0x86c4f67d
MOLLY, ECSTASY = J('commodity_molly'), J('commodity_ecstasy')
KITS = {'trauma_kit': ('consumable_pocket_trauma_kit_001', 0x5d2bdb2e, 10),
        'first_aid_kit': ('consumable_pocket_first_aid_kit_001', 0xd2801c3f, 10),
        'energy_bar': ('consumable_pocket_health_bar_001', 0x71368dcf, 10),
        'vet_pills': ('consumable_pocket_vet_pills_001', 0xa6d437af, 2),
        'pet_snacks': ('consumable_pocket_petsnack_001', 0x98c9086d, 10)}
GAME = pathlib.Path('/home/helm/projects/gta-6-save')
COKE_SAVE = GAME / 'research_scratch/timestamps/data/20261130-125040/dec/sdimg_SAVEDATASARC0007/SARC0007'
STORY_SAVE = GAME / 'backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0000/SARC0000'
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


class Table(unittest.TestCase):
    def test_molly_is_drug_loot_not_a_consumable(self):
        self.assertEqual(MOLLY, 0xf7e34c21)                        # "Molly" in the game's commodity text (idb_commodity)
        self.assertEqual(ECSTASY, 0xed5fee9f)
        for h in (MOLLY, ECSTASY):
            self.assertNotIn(h, C.MOST)

    def test_coke_baggie_with_the_rest(self):
        self.assertEqual(C.CONSUMABLES[-1], ('coke', COKE, 1))
        self.assertIn(COKE, C.ORDER)
        self.assertNotIn(COKE, C.EXP)
        self.assertEqual(C.LABEL[COKE], 'Coke Baggie')

    def test_the_experimental_five(self):
        self.assertEqual({k: (h, m) for k, h, m in C.EXPERIMENTAL}, {k: (h, m) for k, (_, h, m) in KITS.items()})
        for k, (name, h, _) in KITS.items():
            self.assertEqual(J(name), h, k)                         # each internal name joaat-checked
            self.assertEqual(C.NAMES[h], name)
        self.assertEqual(C.EXP, {h for _, h, _ in KITS.values()})
        self.assertFalse(C.EXP & set(C.ORDER))                     # never in 'all'
        self.assertEqual([C.LABEL[h] for _, h, _ in KITS.values()],
                         ['Trauma Kit', 'First Aid Kit', 'Energy Bar', 'Veterinary Pills', 'Pet Snacks x10'])

    def test_trunk_editor_takes_the_offered_ones(self):
        ids = [x['id'] for x in garage._trunk_items() if x['group'] == 'Consumables']
        self.assertEqual(ids, [fl.hexid(h) for h in C.ORDER])
        self.assertEqual(next(x for x in garage._trunk_items() if x['id'] == '86c4f67d')['maxQty'], 1)


class CokeBaggie(unittest.TestCase):
    def test_a_game_row_of_one_is_full(self):
        b = TC.save({}, {COKE: 1})
        self.assertEqual(TC.state(b)['jason']['coke'], (1, 'full'))
        self.assertEqual(TC.state(b)['lucia']['coke'], (0, 'add'))
        self.assertEqual(C.apply(b, {'jason': [fl.hexid(COKE)]}), (b, []))

    def test_added_as_the_game_holds_it(self):
        b = TC.save({ZOMBIX: 2}, {})
        out, log = C.apply(b, {'lucia': [fl.hexid(COKE)]})
        rows, _ = TC.main_rows(out, 0)
        self.assertEqual(rows[-1][2:], (COKE, J('slotid_pocket'), 1, False))
        self.assertEqual([(x['label'], x['from'], x['to'], x['added'], x['experimental']) for x in log],
                         [('Coke Baggie (Lucia)', 0, 1, True, False)])


ZOMBIX = TC.ZOMBIX


class Experimental(unittest.TestCase):
    def setUp(self):
        self.b = TC.save({ZOMBIX: 2, KITS['vet_pills'][1]: 1}, {})

    def test_read(self):
        r = {x['key']: x for x in C.read(self.b)['characters'][0]['consumables']}
        self.assertEqual((r['vet_pills']['value'], r['vet_pills']['max'], r['vet_pills']['state'], r['vet_pills']['experimental']),
                         (1, 2, 'raise', True))
        self.assertEqual((r['trauma_kit']['state'], r['trauma_kit']['name']), ('add', 'consumable_pocket_trauma_kit_001'))
        self.assertIsNone(r['coke']['name'])                        # its internal name isn't known
        self.assertFalse(r['zombix']['experimental'])

    def test_all_leaves_them(self):
        out, log = C.apply(self.b, {'lucia': 'all', 'jason': 'all'})
        st = TC.state(out)
        for k in KITS:
            self.assertEqual(st['jason'][k], (0, 'add'), k)
        self.assertEqual(st['lucia']['vet_pills'], (1, 'raise'))
        self.assertFalse(any(x['experimental'] for x in log))

    def test_picked_one_at_a_time(self):
        ids = [fl.hexid(h) for _, h, _ in KITS.values()]
        out, log = savedit.apply(self.b, {'consumables': {'lucia': ids}})
        self.assertEqual([(x['label'], x['from'], x['to'], x['added'], x['experimental']) for x in log],
                         [('Trauma Kit (Lucia)', 0, 10, True, True), ('First Aid Kit (Lucia)', 0, 10, True, True),
                          ('Energy Bar (Lucia)', 0, 10, True, True), ('Veterinary Pills (Lucia)', 1, 2, False, True),
                          ('Pet Snacks x10 (Lucia)', 0, 10, True, True)])
        old, _ = TC.main_rows(self.b, 0)
        new, _ = TC.main_rows(out, 0)
        self.assertEqual(len(new), len(old) + 4)                    # the Veterinary Pills raised in place
        for o, n in zip(old, new):
            self.assertEqual(n, o[:4] + (2,) + o[5:] if o[2] == KITS['vet_pills'][1] else o)
        self.assertEqual([r[2:] for r in new[len(old):]],
                         [(h, J('slotid_pocket'), m, False) for k, (_, h, m) in KITS.items() if k != 'vet_pills'])
        self.assertEqual(TC.main_rows(out, 1), TC.main_rows(self.b, 1))
        self.assertEqual(savedit.apply(out, {'consumables': {'lucia': ids}}), (out, []))   # again: nothing

    def test_molly_and_drug_loot_refused(self):
        for h in (MOLLY, ECSTASY, 0x8f9d8cfa, 0xafe9dbaa):         # Molly, Ecstasy, Pills, the Acid Baggie
            self.assertEqual(code(lambda: C.apply(self.b, {'lucia': [fl.hexid(h)]})), 'not_offered', '%08x' % h)


@unittest.skipUnless(COKE_SAVE.is_file() and STORY_SAVE.is_file(), "the development machine's saves are not here")
class RealSaves(unittest.TestCase):
    def test_jasons_game_written_coke_baggie(self):
        b = COKE_SAVE.read_bytes()
        st = TC.state(b)
        self.assertEqual(st['jason']['coke'], (1, 'full'))
        self.assertFalse(any(c['problem'] for c in C.read(b)['characters']))

    def test_every_one_on_a_game_written_save(self):
        b = STORY_SAVE.read_bytes()
        ids = [fl.hexid(h) for _, h, _ in C.ALL]
        out, log = savedit.apply(b, {'consumables': {'lucia': ids, 'jason': ids}})
        self.assertTrue(log)
        for c in C.read(out)['characters']:
            self.assertIsNone(c['problem'])
            self.assertTrue(all(x['state'] in ('full', 'over') for x in c['consumables']), c['key'])
        self.assertEqual(savedit.apply(out, {'consumables': {'lucia': ids, 'jason': ids}}), (out, []))


class Page(unittest.TestCase):
    EN = ['If a character has none of one, it is added, which takes one inventory slot. The Driip Vape, the Joint, the two Manifesticks and the Coke Baggie are included alongside Adrenaline, Zombix, Cigarettes and the Macizo Cigar. Tested on a PS5 for Lucia’s Adrenaline and Zombix; the rest take the same route but haven’t been checked yet.',
          'Molly, from Adventures in Babysitting, isn’t a pocket item in the game. It’s drug loot that goes in stash bags to be sold, and it can’t be used, so it can’t be added here.',
          'Shows more pocket items from the game’s own item list that no save the game wrote has held. They are filled to the most that list allows, one at a time, and left out of Fill all. Never seen in a save and not tested on a PS5: keep a backup of your save.']
    OLD = 'The Coke Baggie isn’t offered yet (its item isn’t in the names).'

    def test_wired_in(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for s in ("const CONS_EXP_KEY = 'sg-consumables-experimental';", 'data-cons-exp', 'if (el.dataset.consExp !== undefined)',
                  "c.consumables.filter(x => !x.experimental || expOn || x.id in mine)",
                  "c.consumables.filter(x => !x.experimental && !(x.id in cur) && (x.state === 'raise' || (x.state === 'add' && room-- > 0)))",
                  "${x.experimental ? ` <span class=\"wd-tag mammo-new\">${esc(T('Never seen in a save'))}</span>` : ''}",
                  'return head + acts + expBar + '):
            self.assertIn(s, js)
        for s in self.EN:
            self.assertIn(s, js)
        self.assertNotIn(self.OLD, js)

    def test_translated_in_every_language(self):
        for code_ in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code_ + '.json')).read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s) and d[s] != s and '—' not in d[s], (code_, s))
            self.assertTrue(d.get('Experimental') and d.get('Never seen in a save'), code_)
            self.assertFalse(any(self.OLD in k for k in d), code_)

    def test_no_em_dash(self):
        self.assertNotIn('—', (ROOT / 'engine' / 'consumables.py').read_text(encoding='utf-8'))
        self.assertFalse(any('—' in s for s in self.EN))


if __name__ == '__main__':
    unittest.main()
