# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""npcadds-164: the chapter-4 body builders the owner asked for by name, added as NPC-swap looks. Nate Bozer,
Francisco Delgado and Kordell Grant are the game's bigger male body (mb1), Raina Koleva the bigger female body (fb1),
not the player's mr1/fr1, so each is offered as a FACE-AND-HAIR-ONLY look on the matching player body (the player's own
body and skin stay): gen_charlooksnpc.BIGBODY / bigbody(). Francisco is shaved (no hairstyle in his data), so his look
keeps the player's own hair, as the bald characters do. These are generated and never console-tested (Experimental).
This pins them present, face-and-hair-only, built from the model's own ped data (no fabricated kit), gated behind
Experimental, and round-tripping byte for byte on test_charlooks_157's synthetic save."""
import pathlib
import sys
unittest_dir = str(pathlib.Path(__file__).resolve().parent)
sys.path.insert(0, unittest_dir)

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import charlooksnpc as NPC
import test_charlooks_157 as CL

# (id, who): the four looks npcadds-164 adds, and whether the model is shaved (own hair) or wears its own data hair
ADDED = {
    ('jason', 'nate_bozer'): 'cs_nate_bozer',
    ('jason', 'francisco_delgado'): 'cs_francisco_delgado',
    ('jason', 'kordell_grant'): 'cs_kordell_grant',
    ('lucia', 'raina_koleva'): 'cs_raina_koleva',
}


def role(who, k):
    return C.OWN[who].get(k) or L.ROLES.get(k)


class Present(unittest.TestCase):
    def test_all_four_offered(self):
        """The four looks are generated NPC looks of the right body and model, not hand-made, not confirmed."""
        for (who, pid), model in ADDED.items():
            self.assertIn((who, pid), L.PRESETS, pid)
            p = L.PRESETS[(who, pid)]
            self.assertEqual(p['model'], model, pid)
            self.assertTrue(p.get('gen'), pid)              # generated, not a hand-made look
            self.assertEqual(p['kind'], 'people', pid)      # a face-and-hair-only look
            self.assertFalse(p.get('confirmed'), pid)       # never console-tested (Experimental)

    def test_face_and_hair_only(self):
        """A whole face (head, eyes, eye caps, teeth, brows, and lashes on Lucia) and a hairstyle with a colour, but no
        body kit at all: the player's own body and skin stay."""
        for (who, pid), _ in ADDED.items():
            p = L.PRESETS[(who, pid)]
            self.assertEqual(p['body'], [], pid)            # own body stays
            roles = {role(who, k) for g in ('face', 'hair') for k, _ in p[g]}
            need = {'head', 'eyes', 'eyecaps', 'teeth', 'brows', 'hair', 'haircolour'} | ({'lashes'} if who == 'lucia' else set())
            self.assertTrue(need <= roles, (pid, sorted(need - roles)))
            heads = [k for k, _ in p['face'] if role(who, k) == 'head']
            self.assertEqual(len(heads), 1, pid)            # one head set
            self.assertNotIn(heads[0], C.OWN[who], pid)     # not the player's own head

    def test_unique_heads(self):
        """No two of the four share a head, and none is another offered look's head: Look now can tell them apart."""
        heads = {}
        for (who, pid), _ in ADDED.items():
            h = next(k for k, _ in L.PRESETS[(who, pid)]['face'] if role(who, k) == 'head')
            self.assertNotIn((who, h), heads, (pid, heads.get((who, h))))
            heads[(who, h)] = pid
        for (w, pid), p in L.PRESETS.items():
            if (w, pid) in ADDED or pid == 'own':
                continue
            for k, _ in p['face']:
                if role(w, k) == 'head':
                    self.assertNotIn((w, k), heads, (pid, heads.get((w, k))))


class Write(unittest.TestCase):
    def test_round_trip(self):
        """Each look goes in on the synthetic save (the page then reports it on), changes face and hair only (her own
        body stays), and the kept own copy puts the save back byte for byte."""
        b = CL.save()
        r = L.read(b)
        for (who, pid), _ in ADDED.items():
            body_before = [k for k, _ in CL.kits(b, who, CL.LOOK) if L.GROUP.get(role(who, k)) == 'body']
            out, log = L.apply(b, {'experimental': True, who: {'preset': pid}})
            self.assertNotEqual(out, b, pid)
            self.assertEqual(L.read(out)['characters'][who]['now'], pid, pid)
            self.assertEqual(log[0]['look'], pid, pid)
            self.assertEqual(log[0]['parts'], ['face', 'hair'], pid)       # a people look: no body
            body_after = [k for k, _ in CL.kits(out, who, CL.LOOK) if L.GROUP.get(role(who, k)) == 'body']
            self.assertEqual(body_after, body_before, pid)                 # her own body untouched
            back, _ = L.apply(out, {'experimental': True, who: {'restore': r['characters'][who]['own']}})
            self.assertEqual(back, b, pid)

    def test_behind_experimental(self):
        """Offered only with Experimental on, like every generated look."""
        b = CL.save()
        with self.assertRaises(L.fl.FeatureError) as e:
            L.apply(b, {'jason': {'preset': 'nate_bozer'}})
        self.assertEqual(str(e.exception), 'experimental_off')


if __name__ == '__main__':
    unittest.main()
