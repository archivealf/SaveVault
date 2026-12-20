# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""npcimport-165: the community's "add an NPC from a hash line" method, incorporated safely. An older community/AI
upload of charlooksnpc.py added about twenty-two new looks. engine/charlooksnpc.py is generated and verified against
tools/gen_charlooksnpc.py (test_npcall_158.test_generated_up_to_date), so it cannot be hand-edited; and the generated
catalogue's invariants are one look per model (unless a registered face or hair variant), a unique head per look, and a
known role for every face/hair/body kit. Most of the upload's new looks are extra outfits of models the generator
already offers (the Nine1Nine dancers and bartenders) or of the hand-made Mandy, so they clash with those invariants
and need the generator's ped data to add properly: they are left out and reported, not forced in.

Two of the upload's looks have a model no existing look uses, so they are carried as hand-added EXPERIMENTAL looks in
charlooks.py (like redneck17b), the sanctioned home for best-effort looks that are not from the generator. bella_npc15
came as a RAW hash line (npc.15=0x08DF843E0D78A193|look:11,=KIT:CAT,...); each kit was bucketed into face/hair/outfit
by the same rules as the generator (charlooksdata.ROLES and charlooksnpc's own JOH rows), a kit whose group we cannot
determine is dropped (bella drops none), and like every model of many people the body group is empty and every skin
kit is dropped, so the player keeps their own body and skin (skin_unsure stays off). pg_tattoo_artist came as a proper
row. Both are generated/never-console-tested (Experimental). This pins them present and face-and-hair-only, keeps
skin_unsure off, keeps the four chapter-4 NPCs the older upload lacked, and round-trips byte for byte."""
import pathlib
import re
import sys

unittest_dir = str(pathlib.Path(__file__).resolve().parent)
sys.path.insert(0, unittest_dir)

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import test_charlooks_157 as CL

ADDED = {
    'bella_npc15': '0x08DF843E0D78A193',
    'pg_tattoo_artist': 's_f_x_pg_tattooparlour_casual_mixed_low_00',
}
# the four chapter-4 NPCs the older upload lacked: they must still be offered
KEEP = {('jason', 'nate_bozer'), ('jason', 'francisco_delgado'), ('jason', 'kordell_grant'), ('lucia', 'raina_koleva')}
HEX = re.compile(r'^[0-9a-f]{8}$')


def role(who, k):
    return C.OWN[who].get(k) or L.ROLES.get(k)


class Present(unittest.TestCase):
    def test_offered_as_experimental_people_looks(self):
        for pid, model in ADDED.items():
            self.assertIn(('lucia', pid), L.PRESETS, pid)
            self.assertIn(('lucia', pid), L.EXPERIMENTAL_IDS, pid)   # hand-added, not the generated catalogue
            p = L.PRESETS[('lucia', pid)]
            self.assertEqual(p['model'], model, pid)
            self.assertTrue(p.get('gen'), pid)                       # marked never console-tested (Experimental)
            self.assertEqual(p['kind'], 'people', pid)
            self.assertFalse(p.get('confirmed'), pid)
            self.assertFalse(p.get('cw'), pid)

    def test_unique_models_not_in_the_generated_catalogue(self):
        """Each one's model is used by no other offered look: it does not clash with the one-look-per-model rule."""
        for pid, model in ADDED.items():
            others = [q['id'] for (w, i), q in L.PRESETS.items() if q.get('model') == model and i != pid]
            self.assertEqual(others, [], (pid, others))

    def test_four_chapter4_npcs_kept(self):
        for who, pid in KEEP:
            self.assertIn((who, pid), L.PRESETS, pid)

    def test_charlooksnpc_not_hand_edited(self):
        """The generated catalogue stays generator-shaped: neither new id is in it (they live in charlooks.py)."""
        import charlooksnpc as NPC
        ids = {r[0] for r in NPC.LOOKS}
        for pid in ADDED:
            self.assertNotIn(pid, ids, pid)


class Parse(unittest.TestCase):
    def test_people_contract_face_and_hair_only(self):
        """A model of many people is face and hair only: no body, no outfit, and no skin kit of its own, so the
        player's own body and skin stay (skin_unsure off)."""
        for pid in ADDED:
            p = L.PRESETS[('lucia', pid)]
            self.assertEqual(p['body'], [], pid)
            self.assertEqual(p['outfit'], [], pid)
            self.assertFalse(L.skin_unsure(p), pid)
            skin = [k for g in ('face', 'hair') for k, _ in p[g] if role('lucia', k) in L.SKIN_ROLES]
            self.assertEqual(skin, [], (pid, skin))

    def test_every_kept_kit_has_a_known_role(self):
        """Every face/hair kit is a well-formed id whose role charlooksdata.ROLES knows, and so lands in the right
        group: the upload's kits whose group we could not verify (including garment kits it mislabelled as face) were
        dropped, nothing was guessed or fabricated."""
        for pid in ADDED:
            p = L.PRESETS[('lucia', pid)]
            for g in ('face', 'hair'):
                for k, s in p[g]:
                    self.assertRegex(k, HEX, (pid, g, k))
                    self.assertRegex(s, HEX, (pid, g, k, s))
                    self.assertIsNotNone(role('lucia', k), (pid, g, k))   # a role our data knows
                    self.assertEqual(L.GROUP[role('lucia', k)], g, (pid, g, k))

    def test_bella_has_a_whole_face_and_a_hairstyle(self):
        """The parsed raw line kept a whole head set and a hairstyle: a real face swap, not a fragment."""
        p = L.PRESETS[('lucia', 'bella_npc15')]
        froles = {role('lucia', k) for k, _ in p['face']}
        self.assertIn('head', froles)
        self.assertIn('eyes', froles)
        self.assertTrue(any(role('lucia', k) == 'hair' for k, _ in p['hair']))
        self.assertTrue(any(role('lucia', k) == 'haircolour' for k, _ in p['hair']))


class Write(unittest.TestCase):
    def test_round_trip(self):
        """Each look goes in on the synthetic save, changes face and hair only (her own body stays), and the kept own
        copy puts the save back byte for byte."""
        b = CL.save()
        r = L.read(b)
        for pid in ADDED:
            body_before = [k for k, _ in CL.kits(b, 'lucia', CL.LOOK) if L.GROUP.get(role('lucia', k)) == 'body']
            out, log = L.apply(b, {'experimental': True, 'lucia': {'preset': pid}})
            self.assertNotEqual(out, b, pid)
            self.assertEqual(L.read(out)['characters']['lucia']['now'], pid, pid)
            self.assertEqual(log[0]['look'], pid, pid)
            self.assertEqual(log[0]['parts'], ['face', 'hair'], pid)
            body_after = [k for k, _ in CL.kits(out, 'lucia', CL.LOOK) if L.GROUP.get(role('lucia', k)) == 'body']
            self.assertEqual(body_after, body_before, pid)            # her own body untouched
            back, _ = L.apply(out, {'experimental': True, 'lucia': {'restore': r['characters']['lucia']['own']}})
            self.assertEqual(back, b, pid)

    def test_reapply_is_a_no_op(self):
        b = CL.save()
        out, _ = L.apply(b, {'experimental': True, 'lucia': {'preset': 'bella_npc15'}})
        again, _ = L.apply(out, {'experimental': True, 'lucia': {'preset': 'bella_npc15'}})
        self.assertEqual(again, out)

    def test_behind_experimental(self):
        b = CL.save()
        with self.assertRaises(L.fl.FeatureError) as e:
            L.apply(b, {'lucia': {'preset': 'bella_npc15'}})
        self.assertEqual(str(e.exception), 'experimental_off')


if __name__ == '__main__':
    unittest.main()
