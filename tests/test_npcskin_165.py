"""The skin tone of a face-and-hair swap (1.65.0, npcskin-165, GitHub #539: "Skin tone is tanned with vicki", the
sunburnt head and neck-seam problem).

A "look" is lists of kit ids grouped face/hair/body/outfit. complexion is a FACE-group role (GROUP), so a 'people' or
faceOnly swap, which writes the look's face group, used to strip the player's own complexion and put nothing back: the
record was left with no complexion and the body dropped to a wrong default tone under the new head (sunburnt, neck
seam). keeps_own now keeps the player's own complexion unless the look brings its own (a look with its own complexion,
most 'cast' looks, still replaces it as before). Confirmed looks go through look_group's confirmed branch, not
keeps_own, and all carry their own complexion, so they are untouched.

The player's own complexion lives in a kit only for Jason (OWN_LOOK['jason'] has complexion 55a08b23; Lucia's base look
carries none), so the engine side is proven here on Jason. This changes save bytes for the face-and-hair looks that
carry no complexion and needs a PS5 A/B before the notes call it fixed; it round-trips byte for byte and a reapply is a
no-op, which is what this offline guard pins. Also: eye colour is not modelled in the save, so a look cannot change it;
that is covered by the in-app note only (FACE_LOOK_NOTE). On the small synthetic game-shaped save (nothing here is a
real save)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import featurelib as fl
import test_charlooks_157 as TC

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW', 'vi')
OWN_CX = '55a08b23'                                   # Jason's own complexion kit (OWN_LOOK['jason'], C.OWN)
PEOPLE = 'a_m_m_no_flushers_00'                       # a Jason 'people' look: face and hair only, no complexion of its own
CAST_CX = 'andres_deleon'                             # a Jason 'cast' look (src 'game') that brings its own complexion


def go(b, who='jason', **c):
    return L.apply(b, {'experimental': True, who: c})


def jkits(b, slot=TC.LOOK):
    return [k for k, _ in TC.kits(b, 'jason', slot)]


def brings_complexion(p):
    who = p['who']
    return any((C.OWN[who].get(k) or L.ROLES.get(k)) == 'complexion' for g in L.GROUPS for k, _ in p.get(g) or [])


class TheNote(unittest.TestCase):
    def test_wording_is_plain_and_has_no_dashes(self):
        self.assertEqual(L.FACE_LOOK_NOTE, 'This is a face and hair look. The neck and skin tone may not perfectly '
                                           'match the body, and eye colour is not changed.')
        self.assertNotIn('—', L.FACE_LOOK_NOTE)   # no em dash
        self.assertNotIn('–', L.FACE_LOOK_NOTE)   # no en dash
        self.assertIn('eye colour is not changed', L.FACE_LOOK_NOTE)

    def test_people_and_faceonly_looks_carry_it(self):
        """Every 'people' or faceOnly look without a LOOK_NOTES note of its own gets FACE_LOOK_NOTE; nothing else does."""
        for (who, pid), p in L.PRESETS.items():
            note = L.look_note(p).get('lookNote')
            is_face = (p.get('kind') == 'people' or p.get('faceOnly')) and (who, pid) not in L.LOOK_NOTES
            if is_face:
                self.assertEqual(note, L.FACE_LOOK_NOTE, (who, pid))
            elif (who, pid) not in L.LOOK_NOTES:
                self.assertIsNone(note, (who, pid))

    def test_a_looks_own_note_wins(self):
        """A look with its own LOOK_NOTES note keeps it (the bald NPCs, redneck, Vicki), not the generic one."""
        p = L.PRESETS[('jason', 'bones')]
        self.assertIn(('jason', 'bones'), L.LOOK_NOTES)
        self.assertEqual(L.look_note(p)['lookNote'], L.LOOK_NOTES[('jason', 'bones')]['note'])
        self.assertNotEqual(L.look_note(p)['lookNote'], L.FACE_LOOK_NOTE)

    def test_cast_look_has_no_note(self):
        self.assertNotIn('lookNote', L.look_note(L.PRESETS[('jason', CAST_CX)]))

    def test_read_surfaces_it(self):
        e = next(x for x in L.read(TC.save())['presets']['jason'] if x['id'] == PEOPLE)
        self.assertEqual(e['lookNote'], L.FACE_LOOK_NOTE)

    def test_note_in_every_language(self):
        import json
        for code in LANGS:
            m = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            self.assertIn(L.FACE_LOOK_NOTE, m, code)


class KeepsOwnComplexion(unittest.TestCase):
    def test_people_look_brings_no_complexion(self):
        p = L.PRESETS[('jason', PEOPLE)]
        self.assertEqual(p['kind'], 'people')
        self.assertFalse(brings_complexion(p))
        self.assertEqual(C.OWN['jason'].get(OWN_CX), 'complexion')
        self.assertTrue(L.keeps_own('jason', OWN_CX, p))       # kept: the look brings no complexion of its own

    def test_cast_look_with_complexion_still_replaces(self):
        p = L.PRESETS[('jason', CAST_CX)]
        self.assertTrue(brings_complexion(p))
        self.assertFalse(L.keeps_own('jason', OWN_CX, p))      # replaced: the look brings its own complexion

    def test_invariant_across_every_jason_look(self):
        """For every Jason look that goes through keeps_own (not confirmed, not own/story), the player's own complexion
        is kept exactly when the look brings none."""
        for (who, pid), p in L.PRESETS.items():
            if who != 'jason' or p.get('confirmed') or p.get('cw') or p.get('src') in ('own', 'story'):
                continue
            self.assertEqual(L.keeps_own('jason', OWN_CX, p), not brings_complexion(p), pid)


class Safety(unittest.TestCase):
    def test_people_swap_keeps_the_players_own_complexion(self):
        b = TC.save()
        self.assertIn(OWN_CX, jkits(b))
        out, log = go(b, preset=PEOPLE)
        self.assertEqual(log[0]['parts'], ['face', 'hair'])
        after = jkits(out)
        self.assertIn(OWN_CX, after)                           # not stripped (was the sunburnt bug)
        self.assertEqual(after.count(OWN_CX), 1)

    def test_body_is_not_touched(self):
        b = TC.save()
        body = lambda k: [x for x in k if L.group_of('jason', x) == 'body']   # noqa: E731
        out, _ = go(b, preset=PEOPLE)
        self.assertEqual(body(jkits(b)), body(jkits(out)))

    def test_reapply_is_a_byte_no_op(self):
        b = TC.save()
        out, _ = go(b, preset=PEOPLE)
        self.assertEqual(go(out, preset=PEOPLE), (out, []))

    def test_round_trip_byte_exact(self):
        b = TC.save()
        own = L.read(b)['characters']['jason']['own']
        out, _ = go(b, preset=PEOPLE)
        self.assertNotEqual(out, b)
        back, log = go(out, restore=own)
        self.assertEqual(back, b)
        self.assertEqual(log[0]['look'], 'restore')
        self.assertEqual(go(back, restore=own), (back, []))

    def test_cast_look_still_replaces_the_complexion(self):
        b = TC.save()
        p = L.PRESETS[('jason', CAST_CX)]
        look_cx = next(k for g in L.GROUPS for k, _ in p.get(g) or []
                       if (C.OWN['jason'].get(k) or L.ROLES.get(k)) == 'complexion')
        out, _ = go(b, preset=CAST_CX)
        after = jkits(out)
        self.assertNotIn(OWN_CX, after)                        # the player's own is replaced, as before
        self.assertIn(look_cx, after)                          # the look's own complexion is written


if __name__ == '__main__':
    unittest.main()
