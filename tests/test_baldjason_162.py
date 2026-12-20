# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""baldjason-162 (GitHub #312, Hasta187, 1.61.0): the Bones look on Jason, every part ticked, kept Jason's own hair and
didn't show Bones's head tattoos. engine/charlooks.py THE BARBER'S HAIRSTYLE ROW (1.62.0, baldjason): cuts_style only
took Jason's barber hairstyle row out for a look whose hair held a kit not his own, and the bald looks (and three
more) write one of his own styles, so the row stayed and the game drew its style.

Checked here: the nine looks whose hair is only one of Jason's own styles now take the row out with Hair (and only
with Hair); 'own', the story disguise with his own style and the confirmed looks don't change; on three game-written
saves the row goes (no other barber row changes, his beard row among them), the look records hold the look's style,
the same edit again changes nothing and "Put back" gives the file back byte for byte; a row that already names the
look's style stays; every bald look's note ("the Hair part gives Jason his own shaved buzz cut") holds."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import barber as BB
import charlooks as L
import featurelib as fl
import money
import test_jasonlook_159 as J

# Jason's looks whose hair is only one of his own styles (1.61.0 left his barber row for every one of them).
# BALD is the bald characters, each with a LOOK_NOTES note promising his own shaved buzz cut (Induction Cut). The
# other own-style looks add their styles but carry no such note: bar_aviator1/Cullen/Jimmy (8e45b3e6, ee6f675b) have
# a body of their own, while francisco_delgado (npcadds-164) writes Induction Cut and is a 'people' look, face and
# hair only (empty body group), so it is an own-style look but not a buzz-cut-note bald one.
BALD = ('big_mike', 'bones', 'dardan', 'freddie', 'jermaine_dukes')             # Induction Cut cce8414e
OWN_STYLE = BALD + ('bar_aviator1', 'cullen', 'francisco_delgado', 'jimmy_de_santa')   # 8e45b3e6, ee6f675b, cce8414e
INDUCTION = 'cce8414e'
ALL = list(L.PARTS)


def go(b, **c):
    return L.apply(b, {'experimental': True, 'jason': c})


def styles(b):
    """{record: [hairstyle kits]} of Jason's look records."""
    t = fl.Save(b).text(L.LOOKS)
    return {'%08x' % s: sorted(k for k, _ in kits if k in L.look_styles('jason', {'hair': [[k, '']]}))
            for s, _, kits in L.records(t, 'jason')}


class Rule(unittest.TestCase):
    def test_the_looks(self):
        """Exactly these nine Jason looks write hair that is only his own style, and each takes the row out now with
        Hair (all parts, or Hair alone), never without it."""
        found = sorted(i for (w, i), p in L.PRESETS.items()
                       if w == 'jason' and i != 'own' and not p.get('cw') and p.get('src') not in ('own', 'story')
                       and L.look_styles(w, p)
                       and not any(L.ROLES.get(k) == 'hair' and k not in L.C.OWN[w] for k, _ in p['hair']))
        self.assertEqual(found, sorted(OWN_STYLE))
        for pid in OWN_STYLE:
            p = L.PRESETS[('jason', pid)]
            self.assertTrue(L.cuts_style('jason', p, ALL), pid)
            self.assertTrue(L.cuts_style('jason', p, ['hair']), pid)
            self.assertFalse(L.cuts_style('jason', p, ['face', 'body']), pid)
        for pid in BALD:
            self.assertEqual(L.look_styles('jason', L.PRESETS[('jason', pid)]), {INDUCTION}, pid)

    def test_unchanged_elsewhere(self):
        """'own', the story disguise wearing his own style and the confirmed looks keep the old answer; looks with hair
        not his own still take it out; a look whose hair part holds colours only doesn't."""
        self.assertFalse(L.cuts_style('jason', L.PRESETS[('jason', 'own')], ALL))
        for (w, i), p in L.PRESETS.items():
            if w == 'jason' and p.get('src') == 'story':
                self.assertFalse(L.cuts_style(w, p, ALL), i)
            if w == 'jason' and p.get('cw') and not L.recipe_of(p):
                self.assertFalse(L.cuts_style(w, p, ALL), i)
        for pid in J.JASON_LOOKS:
            self.assertTrue(L.cuts_style('jason', L.PRESETS[('jason', pid)], ALL), pid)
        self.assertFalse(L.cuts_style('jason', {'id': 'x', 'src': 'gen', 'hair': [['1aa4451f', L.BASE]]}, ALL))

    def test_the_note_holds(self):
        """Every Jason look note that promises his own shaved buzz cut is for a look that writes Induction Cut and takes
        the row out with Hair."""
        promised = [i for (w, i), n in L.LOOK_NOTES.items() if w == 'jason' and 'buzz cut' in n['note']]
        self.assertEqual(sorted(promised), sorted(BALD))
        for pid in promised:
            p = L.PRESETS[('jason', pid)]
            self.assertEqual(L.look_styles('jason', p), {INDUCTION}, pid)
            self.assertTrue(L.cuts_style('jason', p, ALL), pid)


@unittest.skipUnless(all(p.exists() for p in J.ROWS), 'the saves are not on this machine')
class OutAndBack(unittest.TestCase):
    def test_bones_every_part(self):
        """#312's case: Bones with every part on each game-written save with one barber hairstyle row. The row goes and
        only it (his beard, beard colour, hair colour and chest rows stay, Lucia's rows too), the look records hold
        Induction Cut alone, the same edit again changes nothing, and Put back gives the file back byte for byte."""
        for path in J.ROWS:
            b = path.read_bytes()
            own = L.read(b)['characters']['jason']['own']
            before, lucia = J.rows(b), J.rows(b, 'lucia')
            self.assertEqual(len(before['style']), 1, path.name)
            self.assertNotEqual(before['style'], [INDUCTION], path.name)
            out, log = go(b, preset='bones', parts=ALL)
            after = J.rows(out)
            self.assertEqual(after['style'], [], path.name)
            self.assertEqual({k: v for k, v in after.items() if k != 'style'},
                             {k: v for k, v in before.items() if k != 'style'}, path.name)
            self.assertEqual(J.rows(out, 'lucia'), lucia, path.name)
            self.assertEqual((log[0].get('styleRow'), log[0].get('styleItem')), ('out', before['style'][0]))
            self.assertTrue(all(v == [INDUCTION] for v in styles(out).values() if v), (path.name, styles(out)))
            self.assertEqual(go(out, preset='bones', parts=ALL), (out, []), path.name)
            back, blog = go(out, restore=own)
            self.assertEqual(back, b, path.name)
            self.assertEqual(blog[0].get('styleRow'), 'back', path.name)

    def test_every_look_with_his_own_style(self):
        """The other eight, with all parts and with Hair alone; face or body alone leave the row. francisco_delgado is
        a 'people' look, face and hair only (empty body group), so only the parts it defines are ticked on their own:
        asking the engine to write a part a look doesn't define is a bad_request (_choice), not asserted here."""
        b = J.ROWS[0].read_bytes()
        own = L.read(b)['characters']['jason']['own']
        before = J.rows(b)
        for pid in OWN_STYLE:
            p = L.PRESETS[('jason', pid)]
            for parts in [None, ['hair']] + [[g] for g in ('face', 'body') if p.get(g)]:
                c = {'preset': pid, **({'parts': parts} if parts else {})}
                out, log = go(b, **c)
                cut = parts in (None, ['hair'])
                self.assertEqual(J.rows(out)['style'], [] if cut else before['style'], (pid, parts))
                self.assertEqual(J.rows(out)['beard'], before['beard'], (pid, parts))
                self.assertEqual(log[0].get('styleRow'), 'out' if cut else None, (pid, parts))
                self.assertEqual(go(out, **c), (out, []), (pid, parts))
                back, blog = go(out, restore=own)
                self.assertEqual(back, b, (pid, parts))
                self.assertEqual(blog[0].get('styleRow'), 'back' if cut else None, (pid, parts))

    def test_a_row_naming_induction_cut_stays(self):
        """Jason's barber row already Induction Cut (bought at the barber): Bones leaves it, as cut_style's keep does
        for every look whose style the row names."""
        b, _ = BB.apply(J.ROWS[0].read_bytes(), {'jason': {'style': INDUCTION}})
        self.assertEqual(J.rows(b)['style'], [INDUCTION])
        out, log = go(b, preset='bones', parts=ALL)
        self.assertEqual(J.rows(out), J.rows(b))
        self.assertNotIn('styleRow', log[0])
        self.assertEqual(fl.Save(out).text(money.SEC_INV), fl.Save(b).text(money.SEC_INV))


if __name__ == '__main__':
    unittest.main()
