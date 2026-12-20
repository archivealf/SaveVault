"""Redneck 'Look 17' hand-built experimental NPC look (1.64.0, redneck17b-164; rebuilt 1.65.0, redneckfull-165): a
heavily-requested female redneck ambient ped (model 0x5d4c75e3a4f64366, her look 17 of 20) whose ped-variation data is
not on this machine, so tools/gen_charlooksnpc.py could not build her. She is carried as a hand-made best-effort look
in the hand-maintained engine/charlooks.py (EXPERIMENTAL), NOT in the generated engine/charlooksnpc.py block, so the
generator stays untouched. 1.64.0 wrote her face and hair only (a 'people' look), which left her with the player's own
skin tone and Lucia's body; 1.65.0 rebuilds her as a full 'cast' look from the authoritative dump of this exact ped
(Vice Outfit 17), so her complexion, hands, feet and her eight body-shape controls (her small, petite build) are all
written too. Best-effort accuracy is accepted (the hair colour may be wrong or default); safety is not: the look must
apply on the clean own save, write her full face, hair and body, round-trip byte for byte, be a no-op on a reapply, and
never touch any other look; the excluded kits (clothing, the make-up overlay/decal, and the kits our data gives no
role) must not be written. Modelled on test_charlooks_157 and test_lucianpc_162."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import charlooksnpc as NPC
import featurelib as fl
import test_charlooks_157 as TC

WHO = 'lucia'
PID = 'redneck17b'
LOOK = 0x3db5f65a
# her full look, from the dump (Vice Outfit 17, model 0x5d4c75e3a4f64366), classified by charlooksadd.classify
FACE = ['9aafe86d', '9a20772d', 'adb206b7', '85b3e49b', 'da4d2c04', 'ed030e9a', '69967828']   # 7, incl complexion
HAIR = ['d0ca3df5', '2610cc2d', 'b729b424']
BODY = ['806b7d17', '2d338191', 'b98321b7', '53f9a174', '1d7862a3', 'f4c409ac', '10ab62cb',   # hands, feet + 8 shape
        'e619434a', '0a287f71', 'e50b1137']
SHAPE = BODY[2:]                                           # her eight body-shape controls (role 'shape')
COMPLEXION = '69967828'
# never written: her clothing (a confirmed-save part), her make-up overlay/decal, and the kits our data gives no role
EXCLUDED = ['883a2724', '87f58d72', '11a1bdcf',            # clothing
            '9f50f269',                                    # make-up overlay/decal
            'dca87be2', '2f57e688', 'cf400ab1', 'ba216314', '20150ff9', 'abb428e3', '2dd24e78', '768f20fb',
            'bbb50fe2', '2cea4222', 'f9d4f535']            # unknown role
HEAD = '85b3e49b'
YACHT = 's_f_x_aa_yachtcrewmid_00'          # the existing 'people' look that shares her head 85b3e49b
DEV = pathlib.Path('/home/helm/projects/gta-6-save/saves')


def body_kits(b, who, slot=LOOK):
    return [k for k in TC.kits(b, who, slot) if L.group_of(who, k[0]) == 'body']


class Present(unittest.TestCase):
    def test_offered_as_a_full_lucia_cast_look(self):
        p = L.PRESETS[(WHO, PID)]
        self.assertEqual(p['who'], WHO)
        self.assertEqual(p['kind'], 'cast')               # a full look now, not a face-and-hair 'people' look
        self.assertFalse(p.get('faceOnly'))               # she brings her own hands and feet, so her body changes
        self.assertTrue(p.get('gen'))                     # the page marks it never tested on a console
        self.assertFalse(L.proven(p))
        self.assertIsNone(L.player_confirmed(p))
        self.assertEqual(p['model'], '0x5d4c75e3a4f64366')  # her 64-bit model id as a placeholder; display only
        self.assertNotIn((('jason', PID)), L.PRESETS)       # Lucia only

    def test_not_in_the_generated_block(self):
        """It is a hand-added look, so the generators are untouched (gen_charlooksnpc --check cannot run without the
        game ped data that is absent here; this pins that the look is carried outside both generated modules)."""
        self.assertNotIn(PID, [row[0] for row in NPC.LOOKS])
        self.assertNotIn((WHO, PID), {(d['who'], d['id']) for d in C.PRESETS})

    def test_face_hair_and_body_kits_are_what_was_set(self):
        p = L.PRESETS[(WHO, PID)]
        self.assertEqual([k for k, _ in p['face']], FACE)
        self.assertEqual([k for k, _ in p['hair']], HAIR)
        self.assertEqual([k for k, _ in p['body']], BODY)   # her full build, not empty
        self.assertEqual(p['outfit'], [])                   # her clothing is not written
        self.assertTrue(all(s == L.BASE for _, s in p['face'] + p['hair'] + p['body']))
        self.assertIn(COMPLEXION, [k for k, _ in p['face']])  # her skin tone is in the face group
        # all eight shape kits are role 'shape' already, so no redneck role map was needed
        for k in SHAPE:
            self.assertEqual(L.ROLES.get(k), 'shape')
        self.assertEqual(L.ROLES.get('806b7d17'), 'hands')
        self.assertEqual(L.ROLES.get('2d338191'), 'feet')
        # she writes skin kits of her own now, so the own-skin toggle is offered and the skin caveat shows
        self.assertTrue(L.own_skin_strips(p))
        self.assertTrue(L.skin_unsure(p))

    def test_catalogue_entry_has_the_experimental_note(self):
        e = next(x for x in L.read(TC.save())['presets'][WHO] if x['id'] == PID)
        self.assertEqual(e['name'], 'Redneck Pool (F)')
        self.assertTrue(e.get('gen'))
        self.assertFalse(e.get('tested'))
        self.assertEqual(e['parts'], ['face', 'hair', 'body'])
        self.assertEqual(e['kits'], {'face': 7, 'hair': 3, 'body': 10})
        self.assertTrue(e.get('skinUnsure'))
        self.assertTrue(e.get('ownSkin'))
        self.assertIn('lookNote', e)
        self.assertIn('experimental', e['lookNote'])
        self.assertNotIn('—', e['lookNote'])         # no em dash
        self.assertNotIn('–', e['lookNote'])         # no en dash


class Safety(unittest.TestCase):
    """On the small synthetic game-shaped save (nothing here is a real save)."""

    def go(self, b, **c):
        return L.apply(b, {'experimental': True, WHO: c})

    def test_applies_full_face_hair_and_body(self):
        b = TC.save()
        out, log = self.go(b, preset=PID)
        self.assertEqual(log[0]['parts'], ['face', 'hair', 'body'])
        self.assertEqual(log[0]['look'], PID)
        self.assertFalse(log[0]['tested'])
        self.assertFalse(log[0]['confirmed'])
        self.assertTrue(log[0]['experimental'])
        # her full face (incl complexion), hair and body kits are written into the look record
        now = dict(TC.kits(out, WHO, LOOK))
        for k in FACE + HAIR + BODY:
            self.assertEqual(now.get(k), L.BASE, k)
        self.assertEqual(L.now(WHO, L.records(fl.Save(out).text(L.LOOKS), WHO)), PID)

    def test_body_is_written_not_lucias(self):
        b = TC.save()
        out, _ = self.go(b, preset=PID)
        before, after = set(k for k, _ in body_kits(b, WHO)), set(k for k, _ in body_kits(out, WHO))
        self.assertNotEqual(before, after)                 # her build replaces Lucia's
        for k in BODY:
            self.assertIn(k, after)

    def test_excluded_kits_are_never_written(self):
        """Her clothing, her make-up overlay/decal 9f50f269 and the kits our data gives no role must not go into any
        record of hers: clothing is a confirmed-save part, an overlay/decal breaks the byte no-op, and the unknown
        kits are not ours to write."""
        b = TC.save()
        out, _ = self.go(b, preset=PID)
        now = dict(TC.kits(out, WHO, LOOK))
        for k in EXCLUDED:
            self.assertNotIn(k, now, k)

    def test_lucias_upper_body_skin_stays(self):
        """She brings no torso skin of her own, so Lucia's own upper-body skin c4a50ff5 stays as every look keeps it;
        there is no second torso-skin kit to fight it, so no DROP_OWN_KEEP entry is needed (that was only for Vicki)."""
        self.assertNotIn(('lucia', PID), L.DROP_OWN_KEEP)
        b = TC.save()
        if 'c4a50ff5' in dict(TC.kits(b, WHO, LOOK)):
            out, _ = self.go(b, preset=PID)
            self.assertIn('c4a50ff5', dict(TC.kits(out, WHO, LOOK)))

    def test_reapply_is_a_byte_no_op(self):
        b = TC.save()
        out, _ = self.go(b, preset=PID)
        self.assertEqual(self.go(out, preset=PID), (out, []))

    def test_round_trip_byte_exact(self):
        b = TC.save()
        own = L.read(b)['characters'][WHO]['own']
        out, _ = self.go(b, preset=PID)
        self.assertNotEqual(out, b)
        back, log = self.go(out, restore=own)
        self.assertEqual(back, b)
        self.assertEqual(log[0]['look'], 'restore')
        self.assertEqual(self.go(back, restore=own), (back, []))

    def test_own_skin_toggle_keeps_player_skin_but_still_builds_her(self):
        """With Keep the player's own skin ticked, her skin kits (complexion, hands, feet) are not written and the
        player's own stay, but her eight body-shape controls (her build) still apply and it still round-trips."""
        b = TC.save()
        out, _ = self.go(b, preset=PID, ownSkin=True)
        now = dict(TC.kits(out, WHO, LOOK))
        for k in SHAPE:
            self.assertEqual(now.get(k), L.BASE, k)         # her build is still written
        self.assertNotIn(COMPLEXION, now)                   # her skin tone is not forced
        self.assertNotIn('806b7d17', now)                   # her hands skin is not forced
        self.assertEqual(self.go(out, preset=PID, ownSkin=True), (out, []))
        own = L.read(b)['characters'][WHO]['own']
        back, _ = self.go(out, restore=own)
        self.assertEqual(back, b)

    def test_shared_head_disambiguates_from_yacht_crew(self):
        """Her head 85b3e49b is also Yacht Crew Mid (F)'s; now() tells them apart by the share of each look's kits the
        records hold. Her look resolves to her, and the Yacht Crew look still resolves to itself."""
        self.assertIn(HEAD, [k for k, _ in L.PRESETS[(WHO, YACHT)]['face']])
        b = TC.save()
        mine, _ = self.go(b, preset=PID)
        self.assertEqual(L.now(WHO, L.records(fl.Save(mine).text(L.LOOKS), WHO)), PID)
        yacht, _ = self.go(b, preset=YACHT)
        self.assertEqual(L.now(WHO, L.records(fl.Save(yacht).text(L.LOOKS), WHO)), YACHT)

    def test_does_not_disturb_jason_or_other_looks(self):
        b = TC.save()
        out, _ = self.go(b, preset=PID)
        # Jason's look record is untouched when the look is applied to Lucia
        jb = TC.kits(b, 'jason', LOOK)
        jo = TC.kits(out, 'jason', LOOK)
        self.assertEqual(jb, jo)


@unittest.skipUnless((DEV / 'SARC0000').exists(), 'clean own save not on this machine')
class OnCleanOwnSave(unittest.TestCase):
    """The hard safety gate on the clean own save saves/SARC0000 (read only)."""

    def setUp(self):
        self.b = (DEV / 'SARC0000').read_bytes()

    def go(self, b, **c):
        return L.apply(b, {'experimental': True, WHO: c})

    def test_applies_resolves_roundtrips_and_writes_her_body(self):
        b = self.b
        self.assertEqual(L.now(WHO, L.records(fl.Save(b).text(L.LOOKS), WHO)), 'own')
        before_body = set(k for k, _ in body_kits(b, WHO))
        out, log = self.go(b, preset=PID)
        self.assertEqual(log[0]['parts'], ['face', 'hair', 'body'])
        self.assertEqual(L.now(WHO, L.records(fl.Save(out).text(L.LOOKS), WHO)), PID)
        # her build is written, not left as the player's
        now = dict(TC.kits(out, WHO, LOOK))
        for k in FACE + HAIR + BODY:
            self.assertEqual(now.get(k), L.BASE, k)
        self.assertNotEqual(before_body, set(k for k, _ in body_kits(out, WHO)))
        for k in EXCLUDED:
            self.assertNotIn(k, now, k)
        # a second apply is a byte no-op
        self.assertEqual(self.go(out, preset=PID), (out, []))
        # the kept copy puts the save back byte for byte
        own = L.read(b)['characters'][WHO]['own']
        back, rlog = self.go(out, restore=own)
        self.assertEqual(back, b)
        self.assertEqual(rlog[0]['look'], 'restore')

    def test_other_characters_and_sections_untouched(self):
        b = self.b
        out, _ = self.go(b, preset=PID)
        s0, s1 = fl.Save(b), fl.Save(out)
        edited = {s0.index(L.LOOKS)}
        # 1.64.0: a hair-bearing look cuts the barber row, so the inventory section may change too; everything else
        # must be identical
        import money
        edited.add(s0.index(money.SEC_INV))
        self.assertEqual(len(s0.secs), len(s1.secs))
        for i, (x, y) in enumerate(zip(s0.secs, s1.secs)):
            if i not in edited:
                self.assertEqual(x, y, 'section %d changed unexpectedly' % i)


if __name__ == '__main__':
    unittest.main()
