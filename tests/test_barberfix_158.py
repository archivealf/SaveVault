"""1.58.0 (Discord #support, 1.57.0 Windows): "save_barber_layout / two_colours (record 3db5f65a) / stage: patching".
A look holding two hair colours made the Barber's hair colour skip it, and with every look like that the whole save
failed. Character glitches (from expcodes' fork) put the second colour there ('add' put a kit into every look beside the one it had);
Character looks never did. Now:
  * the Barber's hair colour (or hairstyle) leaves one in such a look, the one picked, and says which looks in 'merged'
    (read(): 'doubled');
  * Story hairstyles changes the style of such a look and leaves its colours as they are ('twoColours'), instead of
    skipping it;
  * Character glitches' 'add' of a hair colour replaces the look's colour;
  * Character looks never leaves two (a preset's hair colour replaces the record's, whatever group lists it).
The writes run on test_storyhair's synthetic save (Character looks on test_mandysave_157's, which has the outfit she
wears and the render cache; nothing from a real save) and, where it is on this machine, on a game-written save end to
end."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import barber as B
import charlooks as CL
import charlooksdata as C
import featurelib as fl
import mmchar
import money
import player as P
import savedit
import storyhair as SH
import test_mandysave_157 as MS
import test_outfits as TO
import test_storyhair as TS

LATE = '/home/helm/projects/gta-6-save/saves/SARC0009'      # game-written: Lucia with barber hair (test_barber's)
LIGHT_BLONDE = 0x18661102
ROOT = pathlib.Path(__file__).resolve().parents[1]
NOTE = ('Some of the looks in this save hold two hair colours or two hairstyles, which only an edited save has. '
        'A hair colour or hairstyle picked here leaves one in each look: the one picked.')


def doubled_save():
    """test_storyhair's four looks of hers, each with a second hair colour after its own (as Character glitches left it)."""
    recs = TS.lucia_records()
    for r in recs:
        if r['$key'] in ['0x%08x' % s for s in TS.GAME_RECORDS]:
            r[P.K_KITS].append({P.K_KIT: {'$data': '0x%08x' % LIGHT_BLONDE}, P.K_KIT_STATE: {'$data': '0x%08x' % TS.BASE}})
    return TS.save(recs)


def doubled_worn_save():
    """test_mandysave_157's save (her looks, the outfit she wears and the game's render cache), both her looks with a
    second hair colour after her own (as Character glitches left it)."""
    look = MS.her_look() + [(LIGHT_BLONDE, MS.BASE)]
    rec = {MS.LOOK: (look, 0, 0), MS.LOOK2: (look, 0, 0), MS.WORN: ([(MS.OWNGARMENT, MS.BASE), (0x49b92d9f, MS.BASE)], 0, 0),
           MS.SAVED: ([(MS.OWNGARMENT, MS.BASE)], TO.OUTFIT, 0)}
    jl = [(int(k, 16), MS.BASE) for g in ('face', 'hair', 'body') for k in CL.OWN_LOOK['jason'][g]]
    return money.repad(TO.save(app=MS.appearance(rec, {MS.LOOK: (jl, 0, 0)})))


def colours_of(kits):
    return [k for k in kits if SH.is_colour(k)]


class BarberLeavesOne(unittest.TestCase):
    def plan_write(self, b, picks):
        t = fl.Save(b).text(P.LOOKS)
        plans = {'lucia': B._plan_looks(t, 'lucia', [(k, B.BY_ID['lucia'][k][v]) for k, v in picks.items()])}
        t2 = B._write_looks(t, plans)
        B._verify_looks(t, t2, plans)
        return t, t2, plans['lucia']

    def test_read_names_the_looks(self):
        c = B.read(doubled_save())['characters'][0]
        self.assertEqual(c['problem'], None)
        self.assertEqual([x['record'] for x in c['doubled']], ['%08x' % s for s in TS.GAME_RECORDS])
        self.assertEqual(c['doubled'][0], {'record': '%08x' % TS.GAME_RECORDS[0], 'kind': 'colour',
                                           'kits': ['%08x' % TS.COLOUR, '%08x' % LIGHT_BLONDE]})

    def test_a_colour_leaves_one(self):
        b = doubled_save()
        t, t2, plan = self.plan_write(b, {'colour': 'b9691420'})       # the story colour: kits only, no inventory row
        self.assertEqual(plan['skipped'], [])
        self.assertEqual(sorted(plan['changed']), sorted(TS.GAME_RECORDS))
        self.assertEqual(sorted(s for s, _, _ in plan['merged']), sorted(TS.GAME_RECORDS))
        json.loads(t2)
        d = json.loads(t2)
        e = next(x for x in d[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY['lucia'])
        for r in e[P.K_SAVED]:
            kits = [int(k[P.K_KIT]['$data'], 16) for k in r.get(P.K_KITS, [])]
            if int(r['$key'], 16) in TS.GAME_RECORDS:
                self.assertEqual(kits, [TS.SHIRT, SH.STORY_COLOUR, TS.STYLE])  # the first colour's place, the other out
        # read back: one colour each, nothing doubled; the same pick again changes nothing
        b2 = fl.Save(b)
        b2.set_text(P.LOOKS, t2)
        out = b2.build()
        self.assertEqual(B.read(out)['characters'][0]['doubled'], [])
        _, t3, plan2 = self.plan_write(out, {'colour': 'b9691420'})
        self.assertEqual((plan2['changed'], t3), ([], fl.Save(out).text(P.LOOKS)))

    def test_a_style_alone_leaves_the_colours(self):
        _, _, plan = self.plan_write(doubled_save(), {'style': '09ceab10'})
        self.assertEqual((plan['merged'], plan['skipped'], len(plan['changed'])), ([], [], 4))

    def test_two_styles_leave_one_too(self):
        recs = TS.lucia_records(extra={0: [TS.SHIRT, TS.COLOUR, TS.STYLE, TS.OTHER_STYLE]})
        _, t2, plan = self.plan_write(TS.save(recs), {'style': '09ceab10', 'colour': 'b9691420'})
        self.assertEqual(plan['merged'], [(TS.GAME_RECORDS[0], 'style', [TS.STYLE, TS.OTHER_STYLE])])
        self.assertEqual(plan['skipped'], [])

    @unittest.skipUnless(os.path.exists(LATE), 'the game-written save is not on this machine')
    def test_the_reported_failure(self):
        # the report's shape: Character glitches added Light Blonde to every look, then a Barber hair colour
        b, log = mmchar.apply(open(LATE, 'rb').read(), {'experimental': True, 'lucia': {'add': ['18661102']}})
        self.assertEqual(log[0]['replaced'], 4)                       # 1.58.0: it took the place of her colour
        self.assertEqual(B.read(b)['characters'][0]['doubled'], [])
        # a save that already has two (from 1.57.0's Character glitches): the Barber leaves one, through savedit too
        t = fl.Save(open(LATE, 'rb').read()).text(P.LOOKS)
        t = mmchar_add_beside(t)
        s = fl.Save(open(LATE, 'rb').read())
        s.set_text(P.LOOKS, t)
        two = s.build()
        self.assertEqual(len(B.read(two)['characters'][0]['doubled']), 4)
        for edit in ({'lucia': {'colour': 'afa8b4c2'}}, {'lucia': {'style': '0099fbbc', 'colour': '42a9a6b5'}}):
            out, log = B.apply(two, edit)
            merged = [x for e in log for x in e['merged']]
            self.assertEqual(len(merged), 4)
            self.assertTrue(all('two hair colours' in x and x.endswith('now one') for x in merged))
            self.assertEqual(B.read(out)['characters'][0]['doubled'], [])
            self.assertEqual(B.apply(out, edit), (out, []))
        out, _ = savedit.apply(two, {'barber': {'lucia': {'colour': 'afa8b4c2'}}})
        self.assertEqual(B.read(out)['characters'][0]['current']['colour']['id'], 'afa8b4c2')


def mmchar_add_beside(t):
    """What 1.57.0's Character glitches 'add' did with Light Blonde: the kit after every look's own kits."""
    kit = (mmchar.KIT_TXT % (LIGHT_BLONDE, P.KIT_BASE)).encode()
    for slot, a, z, names, texts in sorted(mmchar._records(t, 'lucia'), key=lambda r: -r[1]):
        if any(SH.is_colour(n) for n in names if n is not None):
            t = t[:a] + b'[' + b','.join(texts + [kit]) + b']' + t[z:]
    return t


class StoryHairChangesTheStyle(unittest.TestCase):
    def test_two_colours_in_every_look(self):
        b = doubled_save()
        c = SH.read(b)['characters'][0]
        self.assertEqual((c['problem'], c['skipped'], len(c['twoColours'])), (None, [], 4))
        for colour in ('keep', 'story'):
            out, log = SH.apply(b, {'lucia': {'style': 'a187dec1', 'colour': colour}})
            for sl in TS.GAME_RECORDS:
                kits = TS.kits_of(out, 'lucia')[sl]
                self.assertIn(0xa187dec1, kits)
                self.assertEqual(colours_of(kits), [TS.COLOUR, LIGHT_BLONDE])     # left as they are
            self.assertEqual(sorted(log[0]['twoColours']), sorted('%08x' % s for s in TS.GAME_RECORDS))
            self.assertEqual(len(out), len(b))

    def test_two_styles_still_skipped(self):
        only = TS.save([TS.record(TS.GAME_RECORDS[0], [TS.SHIRT, TS.COLOUR, TS.STYLE, TS.OTHER_STYLE])])
        with self.assertRaises(fl.FeatureError) as e:
            SH.apply(only, {'lucia': {'style': 'a187dec1'}})
        self.assertEqual(e.exception.detail, 'two_styles (record %08x)' % TS.GAME_RECORDS[0])


class CharacterLooksNeverLeavesTwo(unittest.TestCase):
    def test_no_preset_leaves_the_looks_own_beside_its_own(self):
        # every look on offer, the ones added later included: what the preset puts in replaces the record's own
        # hairstyle and hair colour, never goes in beside them. (A preset may bring two colours of its own, as some of
        # the game's people wear a colour and a balayage: the Barber leaves one when a colour is picked there.)
        own = {'lucia': [('144e6ee3', CL.BASE), ('c3705dc9', CL.BASE), ('b9691420', CL.BASE), ('776b20b8', CL.BASE)],
               'jason': [(k, CL.BASE) for g in CL.GROUPS for k in CL.OWN_LOOK['jason'][g]]}
        for (who, pid), p in CL.PRESETS.items():
            parts = [g for g in CL.GROUPS if p[g]]
            out = CL.reskin(who, own[who], p, parts)
            brought = {k for g in parts for k, _ in p[g]}
            for kind in B.DOUBLED:
                if any(B._kind(who, int(k, 16)) == kind for k in brought):
                    left = [k for k, _ in out if B._kind(who, int(k, 16)) == kind and k not in brought]
                    self.assertEqual(left, [], (who, pid, kind))

    def test_a_colour_put_in_replaces_the_records(self):
        rec = [('144e6ee3', CL.BASE), ('c3705dc9', CL.BASE), ('b9691420', CL.BASE), ('776b20b8', CL.BASE)]
        p = CL.PRESETS[('lucia', 'mandy')]
        out = CL.reskin('lucia', rec, p, ['hair'])
        self.assertEqual([k for k, _ in out if B._kind('lucia', int(k, 16)) == 'colour'], ['18661102'])
        # a preset that lists a hair colour in another group (a data slip): still one colour in the look
        odd = {**p, 'face': p['face'] + [['afa8b4c2', CL.BASE]]}
        out = CL.reskin('lucia', rec, odd, ['face'])
        self.assertEqual([k for k, _ in out if B._kind('lucia', int(k, 16)) == 'colour'], ['afa8b4c2'])
        # a look with two (from Character glitches) gets one
        two = rec + [('18661102', CL.BASE)]
        out = CL.reskin('lucia', two, p, ['hair'])
        self.assertEqual([k for k, _ in out if B._kind('lucia', int(k, 16)) == 'colour'], ['18661102'])

    def test_whole_look_on_the_synthetic_save(self):
        # 1.58.0 (playaswrite): a look also wears its pieces in the outfit she has on, so the save needs that record
        # and the game's render cache (a save without them is refused, test_playaswrite_158): test_mandysave_157's
        # synthetic save, both her looks holding a second hair colour after her own
        b = doubled_worn_save()
        for sl in (MS.LOOK, MS.LOOK2):
            self.assertEqual(len([k for k in MS.kits(b, sl) if B._kind('lucia', int(k, 16)) == 'colour']), 2)
        written = 0
        for (who, pid), p in CL.PRESETS.items():
            # 1.65.0 (forcelooks-165): the raw-worn experimental looks (Alien, Mangrove) write only the worn record and
            # render cache, never the look records, so they do not perform the barber doubled-colour collapse this test
            # exercises; they are a documented exception (their own safety is in test_forcelooks_165.py).
            if who != 'lucia' or not p['hair'] or (who, pid) in CL.RAWWORN_IDS:
                continue
            out, _ = CL.apply(b, {'experimental': True, 'lucia': {'preset': pid, 'parts': ['hair']}})
            written += 1
            for sl in (MS.LOOK, MS.LOOK2, MS.WORN):
                kits = MS.kits(out, sl)
                self.assertLessEqual(len([k for k in kits if B._kind('lucia', int(k, 16)) == 'colour']), 1, (pid, sl))
        self.assertGreater(written, 5)


class Words(unittest.TestCase):
    def test_the_note_in_every_language(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn(NOTE, app)
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            self.assertIn(NOTE, d, f.name)
            self.assertNotIn('—', d[NOTE])


if __name__ == '__main__':
    unittest.main()
