"""Story outfits (1.53.0): ready-made saved outfits built from the game's own looks of Lucia and Jason
(tools/gen_gamewardrobe.py STORY OUTFITS, outfitdata rows with 'story'). The writer on a synthetic look (made up here:
nothing from the game's files), and every generated outfit on the saved-outfits test's synthetic save: accepted by the
Outfit editor's check as it is, written by Saved outfits into free slots, and read back as the same whole outfit."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import re
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import gamelabels
import outfitdata as D
import outfiteditor as X
import outfits as O
import test_outfits as T

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'tools'))
import gen_gamewardrobe as G  # noqa: E402

BASE = '44e21c90'
STORY = [o for o in D.OUTFITS if o.get('story')]
GAME_ORIGINALS = ('l-bunny-pyjamas-game', 'l-ch1-blue-crop-jeans-game', 'l-ch1-blue-crop-shorts-game')


def look(oid, parts):
    """A ped look of the game's shape: id and parts [{item, slot}]."""
    return {'id': oid, 'parts': [{'item': g, 'slot': sl, 'drawable': 'garment_s01_%s_fr1_000_001' % t} for g, sl, t in parts]}


def peds(looks, kinds, states=None, hair=()):
    """load_peds' shape for Lucia alone (Jason with no looks): variations, look and part kinds."""
    states = states or {}
    var = {}
    for lk in looks:
        items = [{'item': g, 'state': states.get(g, BASE)} for g in [p['item'] for p in lk['parts']] + list(hair)]
        items.append({'item': 'feedf00d', 'layer': G.APPEARANCE_LAYER, 'state': BASE})        # a hair colour setting
        var[lk['id']] = {'id': lk['id'], 'items': items}
    kind = {g: ('clothing', sl) for g, sl in kinds.items()}
    kind.update({h: ('hair', 'hair') for h in hair})
    return {'lucia': {'var': var, 'look': looks, 'kind': kind}, 'jason': {'var': {}, 'look': [], 'kind': {}}}


class Writer(unittest.TestCase):
    """story_rows on made-up looks: the game's kits and states, the hair left out, the whole-outfit rule, duplicates,
    the HIDES piece, names from the missions table, else by chapter, else 'Story look'."""

    def setUp(self):
        self.kinds = {'0000a001': 'top', '0000a002': 'bottom', '0000a003': 'feet', '0000a004': 'bracelet',
                      '0000a005': 'top', '0000a006': 'outer', '39fc8baa': 'armortorsomilitary', '0000a007': 'ankletsprison'}
        self.looks = [
            look('10000001', [('0000a001', 'top', 'tshirtcrewneck'), ('0000a002', 'bottom', 'pantsjeans'), ('0000a003', 'feet', 'shoessneakers')]),
            look('10000002', [('0000a001', 'top', 'tshirtcrewneck'), ('0000a002', 'bottom', 'pantsjeans'), ('0000a003', 'feet', 'shoessneakers')]),   # duplicate
            look('10000003', [('0000a001', 'top', 'tshirtcrewneck'), ('0000a002', 'bottom', 'pantsjeans'), ('0000a003', 'feet', 'shoessneakers'),
                              ('0000a004', 'bracelet', 'braceletchain')]),                     # near-duplicate (a bracelet more)
            look('10000004', [('0000a005', 'top', 'tanktopcasual')]),                          # no lower body: a partial
            look('10000005', [('0000a006', 'outer', 'jacketdenim'), ('0000a002', 'bottom', 'pantsjeans'), ('39fc8baa', 'armortorsomilitary', 'armortorsomilitary'),
                              ('0000a007', 'ankletsprison', 'ankletsprison')]),
        ]
        self.data = peds(self.looks, self.kinds, states={'0000a002': '7374b376'}, hair=('0000beef',))

    def rows(self, missions=None):
        return G.story_rows(self.data, [], {}, missions or {}, set())

    def test_kits_states_and_what_is_left_out(self):
        rows, left = self.rows()
        self.assertEqual([r['gameOutfit'] for r in rows], ['10000001', '10000005'])
        self.assertEqual(left['lucia'], {'a duplicate': 1, 'a near-duplicate': 1, 'not a whole outfit': 1, 'looks': 5, 'outfits': 2})
        r = rows[0]
        # the variation's garments in its order and states: no hair, no appearance setting
        self.assertEqual(r['kits'], [['0000a001', BASE], ['0000a002', '7374b376'], ['0000a003', BASE]])
        self.assertEqual((r['src'], r['story'], r['flag'], r['label'], r['name'], r['slot']), ('game', True, 0, 'cbe62f7c', None, '563e915a'))
        self.assertNotIn('tested', r)
        self.assertEqual(r['notes'], ['Built from the game’s own outfit, without the hair'])
        # the vest equip.HIDES lists for Lucia is taken out, with a note; the ankle monitor and the armour said
        r = rows[1]
        self.assertEqual([g for g, _ in r['kits']], ['0000a006', '0000a002', '0000a007'])
        self.assertIn('Without a piece that hid saved outfits on a PS5', r['notes'])
        self.assertIn('Includes her ankle monitor', r['notes'])

    def test_names_without_missions(self):
        rows, _ = self.rows()
        self.assertEqual([r['title'] for r in rows], ['Story look 01: T-shirt crew neck, Pants jeans', 'Story look 02: Jacket denim, Pants jeans'])
        self.assertEqual([r['group'] for r in rows], ['Story looks', 'Story looks'])
        self.assertEqual(rows[1]['descIds'], ['0000a006', '0000a002'])

    def test_names_from_the_missions_table(self):
        title = gamelabels.OWNER_LABELS[0x028f9e1c]                                   # Brother to Brother, csc_srs_bybst
        m = {('lucia', '10000001'): {'mission': title, 'missionId': 'csc_srs_bybst', 'chapter': 2, 'grade': 'confirmed', 'label': None},
             ('lucia', '10000005'): {'mission': 'Somewhere', 'missionId': None, 'chapter': 3, 'grade': 'unknown', 'label': None}}
        rows, _ = self.rows(m)
        self.assertEqual([(r['title'], r['group'], r['chapter'], r['label'], r['name']) for r in rows],
                         [(title, title, 2, '028f9e1c', title),                               # one look: the title alone
                          ('Chapter 3 look 01: Jacket denim, Pants jeans', 'Chapter 3', 3, 'cbe62f7c', None)])   # unknown grade

    def test_several_looks_of_one_mission_are_numbered(self):
        m = {('lucia', x): {'mission': 'Brother to Brother', 'missionId': 'csc_srs_bybst', 'chapter': 2, 'grade': 'likely', 'label': None}
             for x in ('10000001', '10000005')}
        rows, _ = self.rows(m)
        self.assertEqual([r['title'] for r in rows], ['Brother to Brother 01', 'Brother to Brother 02'])
        self.assertEqual([r['number'] for r in rows], [1, 2])

    def test_the_missions_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'lucia_look_missions.tsv'
            p.write_text('outfit_id\tlabel_hash\tlook_index\tmission_title\tmission_id\tchapter\tscene_or_script\tevidence\tgrade\n'
                         '0x10000001\t028f9e1c\t0\tBrother to Brother\tcsc_srs_bybst\tChapter 2\tx\ty\tConfirmed\n'
                         'nonsense\t\t\t\t\t\t\t\t\n', encoding='utf-8')
            got = G.read_missions(d)
        self.assertEqual(got, {('lucia', '10000001'): {'mission': 'Brother to Brother', 'missionId': 'csc_srs_bybst', 'chapter': 2,
                                                       'grade': 'confirmed', 'label': '028f9e1c'}})
        self.assertEqual(G.read_missions(None), {})

    def test_written_as_the_game_writes_its_own_outfit(self):
        rows, _ = self.rows()
        r = rows[0]
        rec = O.outfit_text(r, 0x563e915a)
        self.assertEqual(rec, b'{"$key":"0x563e915a","$0xfb5bb20d":[{"$0x65121749":{"$data":"0x0000a001"},"$0x3eaddcd7":{"$data":"0x44e21c90"}},'
                              b'{"$0x65121749":{"$data":"0x0000a002"},"$0x3eaddcd7":{"$data":"0x7374b376"}},'
                              b'{"$0x65121749":{"$data":"0x0000a003"},"$0x3eaddcd7":{"$data":"0x44e21c90"}}],'
                              b'"$0x890aca98":[],"$0xce95106e":{"$data":"0xcbe62f7c"},"$0xd690d968":0}')
        self.assertTrue(O.RECORD.fullmatch(rec))

    def test_python_literal(self):
        self.assertEqual(G.lit({'a': None, 'b': True, 'c': 'null true', 'd': [None, False]}),
                         '{"a":None,"b":True,"c":"null true","d":[None,False]}')


class Data(unittest.TestCase):
    def test_counts_and_fields(self):
        by = {w: [o for o in STORY if o['who'] == w] for w in ('lucia', 'jason')}
        self.assertGreater(len(by['lucia']), 150)
        self.assertGreater(len(by['jason']), 120)
        self.assertEqual(len({o['gameOutfit'] for o in STORY} | set()), len(STORY))
        originals = {o['gameOutfit'] for o in D.OUTFITS if o['id'] in GAME_ORIGINALS}
        self.assertFalse(originals & {o['gameOutfit'] for o in STORY})                  # the three PS5-tested ones once
        for o in STORY:
            with self.subTest(o['id']):
                self.assertEqual(o['src'], 'game')
                self.assertFalse(o.get('tested'))
                self.assertTrue(o['title'] and '—' not in o['title'])
                self.assertEqual(o['id'], '%s-look-%s' % (o['who'][0], o['gameOutfit']))
                self.assertIn(o['slot'], D.OUTFIT_SLOTS)
                self.assertTrue(o['group'])
                self.assertTrue(o['notes'] and o['notes'][0] == 'Built from the game’s own outfit, without the hair')
                self.assertTrue(set(o['descIds']) <= {g for g, _ in o['kits']})
                self.assertEqual(len(o['descIds']), len(o['descWords']))
                self.assertTrue(o['label'] == 'cbe62f7c' or int(o['label'], 16) in gamelabels.OWNER_LABELS or o['label'] in D.SHOWN_LABELS)
                if o['mission']:
                    self.assertRegex(o['title'], r'^%s( \d{2,3})?$' % re.escape(o['mission']))
                else:
                    self.assertRegex(o['title'], r'^(Chapter \d+|Story) look \d{2,3}: ')
                for g, _ in o['kits']:
                    self.assertNotIn(int(g, 16), X.equip.HIDES[o['who']])                # never a piece that hid an outfit
        for w in ('lucia', 'jason'):                                                       # no two the same, nor a bundled one
            kits = [frozenset(map(tuple, o['kits'])) for o in D.OUTFITS if o['who'] == w]
            self.assertEqual(len(kits), len(set(kits)))

    def test_all_leaves_them_out(self):
        adds, _, _ = O._choice({'lucia': 'all', 'jason': 'all'})
        self.assertFalse(any(O.BY_ID[i].get('story') for w in adds for i in adds[w]))
        self.assertTrue(all(i in adds['lucia'] for i in GAME_ORIGINALS))


class EveryOutfit(unittest.TestCase):
    """Each generated outfit on a save with free slots: the Outfit editor's check accepts it as it is (no
    acknowledgement, no override), Saved outfits writes it (ten at a time, into the empty listed slots), and the record
    read back is the outfit, accepted by the check again in the slot it went into."""

    def test_check_accepts_every_one(self):
        b = T.save()
        for o in STORY:
            with self.subTest(o['id']):
                kits = [k for k in o['kits'] if k[0] not in O.left_out(o, set())]      # as Saved outfits writes it here
                edit = {o['who']: {'slots': {'563e915a': {'kits': kits, 'label': o['label'], 'flag': 0}}}}
                self.assertEqual(X.check(b, edit), {o['who']: {'563e915a': []}})

    def test_written_by_saved_outfits_and_read_back(self):
        for who in ('lucia', 'jason'):
            mine = [o for o in STORY if o['who'] == who]
            for k in range(0, len(mine), 10):
                batch = mine[k:k + 10]
                b = T.save()
                out, log = O.apply(b, {who: [o['id'] for o in batch]})
                self.assertEqual(log[-1]['outfits'], [o['id'] for o in sorted(batch, key=lambda o: O.ORDER[who].index(o['id']))])
                c = next(x for x in O.read(out)['characters'] if x['key'] == who)
                at = {x['id']: x['at'] for x in c['outfits'] if x['id'] in {o['id'] for o in batch}}
                self.assertTrue(all(at.values()), at)
                t = fl.Save(out).text(O.SEC)
                recs = O._slots(t, O._layout(t)[who])
                edit = {who: {'slots': {}}}
                for o in batch:
                    gone = O.left_out(o, set())                 # 1.57.0: the vest the character doesn't own, left out
                    self.assertEqual(recs[int(at[o['id']], 16)], O.outfit_text(o, int(at[o['id']], 16), gone))
                    edit[who]['slots'][at[o['id']]] = {'kits': [k for k in o['kits'] if k[0] not in gone], 'label': o['label'], 'flag': 0}
                self.assertEqual(X.check(out, edit), {who: {s: [] for s in edit[who]['slots']}})
                self.assertEqual(X.apply(out, edit), (out, []))                     # the editor sees nothing to change


if __name__ == '__main__':
    unittest.main()
