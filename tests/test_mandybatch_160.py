"""A character look written with other wardrobe edits in the same Save edits (1.60.0, mandybatch, GitHub #337).
BrokenDevice on a PS5: on 1.58.0, Mandy with Experimental saved outfits for Lucia and Jason in the same edit showed
Mandy's clothes and tattoo with Lucia's face; on 1.59.3, Mandy with 41 of Lucia's garments taken out (44 changes) showed
Lucia's face and probably her own clothes; on 1.59.5, Mandy alone on a fresh download showed the whole look.

The question was whether another edit in the batch undoes part of the look. It doesn't: savedit.apply (the function
Save edits runs, app.patch_prepare) applies the Character looks after the removals and the saved outfits, and the look's
records come out the same with or without them. Compared on the small synthetic save below and, when they are on this
machine, on game-written saves (read only): the worn record 9d26590d (the look's face pieces and clothes), every other
record that holds a head, the render cache and the two outfit pointers, for both characters, are equal; only the
inventory rows taken out, the saved-outfit slots filled and the unlock lists of the pieces added differ. The same held
with the 1.58.0 and 1.59.3 engines (checked by hand, not here). So nothing in the save explains the face; these tests
keep it that way."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import featurelib as fl
import items
import moddedlooks as M
import money
import outfits as O
import removeclothes as R
import savedit
import test_charlooks_157 as CL
import test_mandysave_157 as MS
import test_outfits as T
import test_remove_clothing as RC

MANDY = {'experimental': True, 'lucia': {'preset': 'mandy', 'parts': ['face', 'hair', 'body', 'outfit']}}
FACE = ('da41b1ae', '9342c964')                  # Mandy's head and eyes: in the worn record, with her clothes
LOOKS = {'lucia': 'l-co-devil', 'jason': 'j-md-bird-surgical'}    # Little devil and Black ops, the player's picks
DEV = '/home/helm/projects/gta-6-save/saves/'
REAL = [DEV + 'SARC0000', DEV + 'SARC0005']


def written(b, edits):
    """The save as Save edits writes it (savedit.apply, as app.patch_prepare calls it)."""
    return savedit.apply(b, edits)


def look_records(b):
    """Both characters' entries in PlayerAppearance less the saved-outfit slots: the worn record 9d26590d, every other
    record (the look records with a head among them), the render cache and the two outfit pointers."""
    doc = json.loads(fl.Save(b).text(L.LOOKS))
    out = {}
    for e in doc[fl.CODE][fl.key(L.LOOKS)][L.K_OUTFITS]:
        out[e['$key']] = dict(e, **{L.K_SAVED: [r for r in e[L.K_SAVED] if int(r['$key'], 16) not in L.OUTFIT_SLOTS]})
    return out


def worn(b, who='lucia'):
    return [k for k, _ in L.worn_state(fl.Save(b).text(L.LOOKS), who)['kits'][1]]


def changed(a, b):
    """The sections of b that differ from a's: 'looks', 'inventory' or the section's index."""
    sa, sb = fl.Save(a), fl.Save(b)
    names = {sa.index(L.LOOKS): 'looks', sa.index(money.SEC_INV): 'inventory'}
    return {names.get(i, i) for i, (x, y) in enumerate(zip(sa.secs, sb.secs)) if x != y}


def outfit_editor(b):
    """The Outfit editor's edit putting each player's look into the character's first free listed outfit slot."""
    out = {}
    for c in O.read(b)['characters']:
        who = c['key']
        free = [s['slot'] for s in c.get('outfitSlots') or [] if s['empty'] and s['listed'] and not s['worn']]
        out[who] = {'slots': {free[0]: M.target(next(x for x in M.LOOKS if x['id'] == LOOKS[who]))}}
    return out


def synthetic():
    """test_charlooks_157's synthetic save with Lucia owning 45 garments, one of them worn, in the outfit she wears."""
    own = RC.lucia_garments(45)
    look = CL.her_look()
    rec = {CL.LOOK: (look, 0, 0), CL.LOOK2: (look[:12], 0, 0), CL.OUTFIT: ([(0x239be3cc, CL.BASE)], T.OUTFIT, 0),
           L.WORN: ([(int(g, 16), CL.BASE) for g in own[:1]] + look[:4], 0, 0)}
    jl = [(int(k, 16), CL.BASE) for g in ('face', 'hair', 'body') for k in L.OWN_LOOK['jason'][g]]
    b = T.save(lucia_owned=own, app=MS.appearance(rec, {CL.LOOK: (jl, 0, 0)}))
    b = RC.wear(b, 'lucia', own[0])                     # worn, as the game marks the clothes she has on
    return b, own


class Batch:
    """The checks, for a save b: A (Mandy only), B (Mandy and 41 garment removals), B2 (Mandy and every garment
    removal offered), C (Mandy and the Outfit editor's Experimental looks for both characters) and BC (both)."""

    def variants(self, b):
        rem = R.status(b)['lucia']['items']
        self.assertGreaterEqual(len(rem), 41)
        return {'B': {'removeClothing': {'remove': [{'owner': 'lucia', 'item': h} for h in rem[:41]]}},
                'B2': {'removeClothing': {'all': ['lucia']}},
                'C': {'outfitEditor': outfit_editor(b)},
                'BC': {'removeClothing': {'all': ['lucia']}, 'outfitEditor': outfit_editor(b)}}

    def check(self, b):
        a, alog = written(b, {'charLooks': MANDY})
        self.assertEqual(a, L.apply(b, MANDY)[0])                      # A is the look's own write, nothing else
        for f in FACE:
            self.assertIn(f, worn(a))
        want = look_records(a)
        for name, ed in self.variants(b).items():
            with self.subTest(name):
                x, xlog = written(b, dict(ed, charLooks=MANDY))
                self.assertEqual(look_records(x), want)
                self.assertEqual(worn(x), worn(a))
                for f in FACE:
                    self.assertIn(f, worn(x))
                # the look's own log line is the same: records, worn record, cache, pointers
                self.assertEqual([y for y in xlog if y.get('what') == 'charlooks'],
                                 [y for y in alog if y.get('what') == 'charlooks'])
                # what differs is the other edits' own: inventory rows, saved-outfit slots, unlock lists
                self.assertIn('inventory', changed(a, x))
                if 'outfitEditor' not in ed:
                    self.assertEqual(changed(a, x), {'inventory'})
                # the same batch as the other edits first and the look in a second Save edits
                y, _ = written(b, ed)
                self.assertEqual(x, written(y, {'charLooks': MANDY})[0])


class Synthetic(Batch, unittest.TestCase):
    def test_order(self):
        """savedit.apply runs the Character looks after the removals, the Outfit editor and the saved outfits."""
        src = pathlib.Path(savedit.__file__).read_text(encoding='utf-8')
        body = src[src.index('def _apply('):src.index('def item_note')]
        at = body.index("edits.get('charLooks')")
        for k in ('removeItems', 'removeClothing', 'outfitEditor', 'equip', 'storyHair', 'barber', 'tattoos'):
            self.assertLess(body.index("edits.get('%s')" % k), at, k)
        self.assertLess(body.index('if saved_outfits:  '), at)

    def test_look_survives_the_batch(self):
        """On the synthetic save: B, B2, C and BC hold the same look records as A."""
        b, own = synthetic()
        self.assertEqual(worn(b, 'lucia')[:1], own[:1])
        self.check(b)
        a, _ = written(b, {'charLooks': MANDY})
        self.assertNotIn(own[0], worn(a))                  # her clothes there: Mandy's instead


@unittest.skipUnless(all(os.path.exists(p) for p in REAL), 'the game-written saves are not on this machine')
class Real(Batch, unittest.TestCase):
    def test_look_survives_the_batch(self):
        """On game-written saves (read only): B, B2, C and BC hold the same look records as A."""
        for p in REAL:
            with self.subTest(p), open(p, 'rb') as f:
                self.check(f.read())

    def test_with_cosmetics_removed(self):
        """Lucia's shop cosmetics taken out too (Wardrobe and gear's Remove, items.remove): the look records as A."""
        with open(REAL[0], 'rb') as f:
            b = f.read()
        rc = items.remove_choice(b, 'lucia')
        self.assertTrue(rc['remove'])
        a, _ = written(b, {'charLooks': MANDY})
        x, _ = written(b, {'charLooks': MANDY, 'removeItems': rc, 'removeClothing': {'all': ['lucia']}})
        self.assertEqual(look_records(x), look_records(a))


if __name__ == '__main__':
    unittest.main()
