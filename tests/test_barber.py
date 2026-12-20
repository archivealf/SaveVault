"""The Barber (engine/barber.py, 1.55.0): hairstyles, hair colours, Jason's beards and beard colours, Lucia's brows and
lashes. The offer and choice checks run everywhere; the writes run on game-written saves on the development machine
(skipped where they aren't), each read back: the inventory row, the kits in the looks, the rest byte for byte.

The one game-written before-and-after pair of a barber visit (the owner's backups 20261124-052755: SARC0001, then
SARC0003 after Lucia bought 'Cecilia Chop') is the reference: the same pick on SARC0001 has to give her the row and the
look SARC0003 holds."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import unittest
import zipfile

import synth  # noqa: F401  (puts engine/ on the path)
import barber as B
import barberdata as BD
import featurelib as fl
import guns
import money
import player as P
import savedit
import storyhair as SH

SAVES = '/home/helm/projects/gta-6-save/saves/'
LATE = SAVES + 'SARC0009'                                 # game-written: Lucia and Jason with barber hair, story stubble
DEC = SAVES + 'dec.zip!sdimg_SAVEDATASARC0000/SARC0000'   # game-written: Jason's beard colour as its four shades only
SEVERAL = SAVES + 'SARC0000 (2)'                          # edited: several hair rows per slot
BACKUP = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
BEFORE, AFTER = BACKUP + 'sdimg_SAVEDATASARC0001/SARC0001', BACKUP + 'sdimg_SAVEDATASARC0003/SARC0003'
HAIR_SLOTS = (0x68146fbf, 0xc428c925, 0x1eeeb258, 0x104ddb0a)


def have(path):
    return os.path.exists(path.split('!')[0])


def load(path):
    if '!' in path:
        z, n = path.split('!')
        with zipfile.ZipFile(z) as f:
            return f.read(n)
    with open(path, 'rb') as f:
        return f.read()


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)


def rows(b, who):
    """{slot: [(item, guid)]} of the character's main-list rows at the barber slots."""
    _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    v = guns._view(invs[guns.NTH[who]], who)
    out = {}
    for r in v['rows']:
        if r['list'] == 1 and r['slot'] in HAIR_SLOTS:
            out.setdefault(r['slot'], []).append((r['item'], r['guid']))
    return out


def looks(b, who):
    """{record: [(kit, state)]} of the character's look records."""
    d = json.loads(fl.Save(b).text(P.LOOKS))
    e = next(x for x in d[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY[who])
    return {int(r['$key'], 16): [(int(k[P.K_KIT]['$data'], 16), int(k[P.K_KIT_STATE]['$data'], 16)) for k in r.get(P.K_KITS, [])]
            for r in e[P.K_SAVED]}


class Offer(unittest.TestCase):
    def test_each_characters_own_barber_and_story_kits(self):
        o = B.OFFER
        self.assertEqual(sum(1 for x in o['lucia']['style'] if x['source'] == 'barber'), len(BD.STYLES['lucia']))
        self.assertEqual(sum(1 for x in o['jason']['style'] if x['source'] == 'barber'), len(BD.STYLES['jason']))
        self.assertGreaterEqual(len(BD.STYLES['lucia']), 90)
        self.assertGreaterEqual(len(BD.STYLES['jason']), 120)
        self.assertEqual({x['id'] for x in o['lucia']['style'] if x['source'] == 'barber'} & {x['id'] for x in o['jason']['style']}, set())
        lucia_story = {x['id'] for x in o['lucia']['style'] if x['source'] == 'story'}
        self.assertTrue({'09ceab10', '44cb5cfa', 'a187dec1', '334ba74a'} <= lucia_story)     # the Tourist Trap wigs among them
        jason_story = {x['id'] for x in o['jason']['style'] if x['source'] == 'story'}
        self.assertTrue({'8e45b3e6', 'f9b3548c', 'd03f4354'} <= jason_story)                 # prison buzz cut, faux hawk, mullet
        self.assertIn('1f9f4954', {x['id'] for x in o['jason']['beard']})                     # his story stubble
        self.assertEqual(len(o['jason']['beardColour']), 5)
        self.assertEqual({x['id'] for x in o['jason']['beard'] if x['row']}, set(B.BEARD_WORN))
        self.assertEqual([x['id'] for x in o['lucia']['brows']], ['2e50b2e8', 'ed030e9a', '20eaffa6'])
        self.assertEqual(len(o['lucia']['lashes']), 4)
        for who in B.WHO:
            for kind, xs in o[who].items():
                self.assertEqual(len({x['id'] for x in xs}), len(xs), (who, kind))
                for x in xs:
                    self.assertTrue(x['name'] and '\u2014' not in x['name'], x)

    def test_colours_have_a_swatch(self):
        for who in B.WHO:
            for x in B.OFFER[who]['colour'] + B.OFFER[who].get('beardColour', []):
                sw = B.swatch(x['id'])
                self.assertIsNotNone(sw, x)
                self.assertRegex(sw[0], r'^#[0-9a-f]{6}$')
        self.assertIsNotNone(B.swatch('42a9a6b5')[1])          # 'Intense Blonde Balayage': a base and a highlight
        self.assertIsNone(B.swatch('ca00e972')[1])             # 'Dark Brown': one tone

    def test_story_rows_in_storyhair(self):
        ids = [i for i, _, _, _ in SH.STYLES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue({'09ceab10', '44cb5cfa'} <= set(ids))
        self.assertTrue(all(SH.is_style(int(i, 16)) for i, _, _, _ in SH.STYLES + SH.JASON_STYLES))
        self.assertEqual(SH.name(0x09ceab10), 'Disguise bob wig 1')


class Choice(unittest.TestCase):
    def test_refusals_in_plain_words(self):
        jason_only = next(i for i, _ in BD.STYLES['jason'])
        try:
            B._norm({'lucia': {'style': jason_only}})
            self.fail('not refused')
        except fl.FeatureError as e:
            self.assertEqual(str(e), 'not_offered')
            self.assertIn("Jason's", e.detail)
        self.assertEqual(code(lambda: B._norm({'lucia': {'beard': '1f9f4954'}})), 'not_offered')
        unknown = next(i for i, _ in BD.BEARDS if i not in B.BEARD_WORN)
        self.assertEqual(code(lambda: B._norm({'jason': {'beard': unknown}})), 'not_offered')
        self.assertEqual(code(lambda: B._norm({'jason': {'style': 'zz'}})), 'bad_request')
        self.assertEqual(code(lambda: B._norm({'bob': {'style': '0099fbbc'}})), 'bad_request')
        self.assertEqual(code(lambda: B._norm([])), 'bad_request')
        self.assertEqual(B._norm({'lucia': {'style': '0x0099FBBC'}})[0][2]['id'], '0099fbbc')


@unittest.skipUnless(have(LATE), 'the game-written saves are not on this machine')
class RealSave(unittest.TestCase):
    def test_round_trip_both_characters(self):
        b = load(LATE)
        edit = {'lucia': {'style': '0099fbbc', 'colour': '42a9a6b5', 'brows': 'ed030e9a'},
                'jason': {'style': '0666cda6', 'beard': 'b5a160bd', 'beardColour': '30808f68'}}
        r0 = {w: rows(b, w) for w in B.WHO}
        out, log = B.apply(b, edit)
        self.assertEqual(len(log), 6)
        self.assertTrue(all(x['experimental'] for x in log))
        # the inventory: one row per slot, the new item with a new GUID; nothing else in it changed
        r1 = {w: rows(out, w) for w in B.WHO}
        for who, slot, want in (('lucia', 0x68146fbf, 0x0099fbbc), ('lucia', 0xc428c925, 0x42a9a6b5), ('jason', 0x68146fbf, 0x0666cda6),
                                ('jason', 0x1eeeb258, 0xb5a160bd), ('jason', 0x104ddb0a, 0x458f434e)):
            self.assertEqual(len(r1[who][slot]), 1)
            self.assertEqual(r1[who][slot][0][0], want)
            self.assertNotEqual(r1[who][slot][0][1], r0[who][slot][0][1])
        self.assertEqual(r1['jason'][0xc428c925], r0['jason'][0xc428c925])          # not picked: the same row, GUID and all
        # the looks: every look with hair wears the picks, a kit's state kept, the beard colour as the game writes it
        for who in B.WHO:
            for rec, kits in looks(out, who).items():
                ids = [k for k, _ in kits]
                old = dict(looks(b, who)).get(rec)
                if not any(SH.is_style(k) or k in B.ALL_STYLES for k, _ in old or []):
                    self.assertEqual(kits, old)
                    continue
                if who == 'lucia':
                    self.assertIn(0x0099fbbc, ids)
                    self.assertIn(0x42a9a6b5, ids)
                    self.assertIn(0xed030e9a, ids)
                    self.assertNotIn(0x2e50b2e8, ids)
                else:
                    self.assertIn(0x0666cda6, ids)
                    self.assertIn(0xa2793f3a, ids)
                    self.assertNotIn(0x1f9f4954, ids)
                    i = ids.index(0x458f434e)
                    self.assertEqual(ids[i + 1:i + 5], [0x7f232e65, 0x5c4b22e5, 0x89976e69, 0x8d129233])
                self.assertEqual(len(kits) - len(old), 0 if who == 'lucia' else 5)    # Jason: his beard colour's 5 kits (his beard swapped)
        # every other section byte for byte
        s0, s1 = fl.Save(b), fl.Save(out)
        keep = {s0.index(P.LOOKS), s0.index(money.SEC_INV)}
        self.assertTrue(all(x == y for i, (x, y) in enumerate(zip(s0.secs, s1.secs)) if i not in keep))
        # read back, and the same edit again changes nothing
        rd = {c['key']: c for c in B.read(out)['characters']}
        self.assertEqual(rd['lucia']['current']['style']['id'], '0099fbbc')
        self.assertEqual(rd['jason']['current']['beard']['name'], 'Patchy Chevron & Goatee')
        self.assertEqual(rd['jason']['current']['beardColour']['id'], '458f434e')
        self.assertEqual(B.apply(out, edit), (out, []))
        # and through the whole-file path
        out2, _ = savedit.apply(b, {'barber': edit})
        self.assertEqual({w: [k for k, _ in looks(out2, w)[0x3db5f65a]] for w in B.WHO}, {w: [k for k, _ in looks(out, w)[0x3db5f65a]] for w in B.WHO})

    def test_a_story_style_changes_only_the_looks(self):
        """A story style changes her looks, and (1.60.0, hairfix) takes her hairstyle row out of the inventory, as the
        game keeps none beside a story style: nothing else in the inventory changes."""
        b = load(LATE)
        out, log = B.apply(b, {'lucia': {'style': '09ceab10'}})             # the Tourist Trap bob wig
        self.assertEqual(log[0]['source'], 'story')
        self.assertEqual((log[0]['styleRow'], log[0]['styleItem']), ('out', '04978c49'))
        t0, t1 = fl.Save(b).text(money.SEC_INV), fl.Save(out).text(money.SEC_INV)
        self.assertEqual(B.cut_style(t0, 'lucia')[0], t1)
        self.assertTrue(all(0x09ceab10 in [k for k, _ in kits] for kits in looks(out, 'lucia').values()
                            if any(SH.is_style(k) for k, _ in kits)))
        self.assertEqual(looks(out, 'jason'), looks(b, 'jason'))

    @unittest.skipUnless(have(DEC), 'dec.zip is not on this machine')
    def test_beard_colour_held_as_its_four_shades(self):
        b = load(DEC)
        out, _ = B.apply(b, {'jason': {'beardColour': 'ff32a24a'}})          # Blonde Ash, over Intense Jet Black's shades
        for rec, kits in looks(out, 'jason').items():
            ids = [k for k, _ in kits]
            if 0x55df024b in ids:
                i = ids.index(0x55df024b)
                self.assertEqual(ids[i:i + 4], [0x55df024b, 0x10a378ae, 0x17ac4f72, 0x11ab0a19])
                self.assertNotIn(0x4f935c6b, ids)
                self.assertEqual(len(ids), len(looks(b, 'jason')[rec]))            # the shades swapped, no item kit added
        self.assertEqual(rows(out, 'jason')[0x104ddb0a][0][0], 0x60f85e8e)

    @unittest.skipUnless(have(SEVERAL), 'saves/SARC0000 (2) is not on this machine')
    def test_several_rows_refused(self):
        self.assertEqual(code(lambda: B.apply(load(SEVERAL), {'jason': {'style': '0666cda6'}})), 'several_rows')


@unittest.skipUnless(have(BEFORE) and have(AFTER), "the owner's backups are not on this machine")
class LikeTheGame(unittest.TestCase):
    def test_the_same_pick_gives_what_the_game_wrote(self):
        before, after = load(BEFORE), load(AFTER)
        out, _ = B.apply(before, {'lucia': {'style': 'ae3555cf'}})              # 'Cecilia Chop', as she bought it
        ro, rg, rb = rows(out, 'lucia'), rows(after, 'lucia'), rows(before, 'lucia')
        self.assertEqual([i for i, _ in ro[0x68146fbf]], [i for i, _ in rg[0x68146fbf]])
        self.assertEqual(ro[0xc428c925], rg[0xc428c925])                       # her colour row, GUID and all, as the game kept it
        self.assertNotEqual(ro[0x68146fbf][0][1], rb[0x68146fbf][0][1])          # a new GUID, as the game gave one
        hair = lambda kits: sorted(k for k, _ in kits if SH.is_style(k) or SH.is_colour(k))
        self.assertEqual(hair(looks(out, 'lucia')[0x3db5f65a]), hair(looks(after, 'lucia')[0x3db5f65a]))


if __name__ == '__main__':
    unittest.main()
