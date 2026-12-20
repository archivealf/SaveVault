"""Dre'Quan on Jason: mixed reports, so not "Confirmed by players" any more (1.62.0, dreswap-162).

Discord, 1.60.x/1.61.0: asapd4 (thread 1581830294435139798, "it just changes my jason's hair and removes his beard,
doesn't change him to dre") and nuttinginher (thread 1581861546202505277, "it's just jason but bald"). Three players
saw the look on 1.59.x (charlooks.PLAYER_CONFIRMED, testedflips-160), and what Save Garage writes for it hasn't
changed since: the same bytes as 1.59.5 on the synthetic Jason save, every part, with his head, eyes, brows, lashes
and hair worn and cached. The game drew the hair and took the beard off (both written with the face and hair parts)
but kept Jason's face. By the testedflips rule (no report of the look failing since) Dre'Quan goes back to
"Not tested yet", and his look note (charlooks.LOOK_NOTES) says what some players see and to load the save again,
in all 14 languages."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import hashlib
import json
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import test_beardfix_158 as BF
import test_mandysave_157 as MS

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
KEY = ('jason', 'drequan')
# 1.59.5's write of Dre'Quan on test_beardfix_158's Jason save (sha256, first 16 hex digits), when players saw it work
WRITE_1595 = {None: '99bf768335cdd01a', ('face',): '40c2289804cdd68d', ('hair',): 'ccf2e97dcf83da48',
              ('face', 'hair'): '58acb54d92c9e4f4'}


def entry():
    return next(p for p in L.read(BF.save(BF.FACIAL))['presets']['jason'] if p['id'] == 'drequan')


class DreQuan(unittest.TestCase):
    def test_not_confirmed_by_players(self):
        """Dre'Quan is off PLAYER_CONFIRMED: no 'playerConfirmed', not proven, the log says players False; the other
        player-confirmed looks stay."""
        self.assertNotIn('drequan', L.PLAYER_CONFIRMED)
        self.assertIsNone(L.player_confirmed(L.PRESETS[KEY]))
        e = entry()
        self.assertNotIn('playerConfirmed', e)
        self.assertFalse(e['tested'])
        _, log = L.apply(BF.save(BF.FACIAL), {'experimental': True, 'jason': {'preset': 'drequan'}})
        self.assertFalse(log[0]['players'])
        for pid in ('hitman', 'andrea', 'nicole'):
            self.assertIn(pid, L.PLAYER_CONFIRMED)

    def test_the_note(self):
        """His card and row carry the note: what some players see and the load-again step; no dash, no tattoos."""
        d = L.LOOK_NOTES[KEY]
        self.assertEqual(d['tattoos'], frozenset())
        self.assertEqual(entry()['lookNote'], d['note'])
        for s in ('mixed', 'Dre’Quan', 'hair', 'beard', 'Jason’s own face', 'load the same save once more'):
            self.assertIn(s, d['note'])
        self.assertNotIn(chr(0x2014), d['note'])
        self.assertNotIn(chr(0x2013), d['note'])
        self.assertNotIn('aka', entry())

    def test_write_unchanged_since_confirmed(self):
        """The write is byte for byte 1.59.5's, every part checked; the face and hair go on worn and cached."""
        b = BF.save(BF.FACIAL)
        for parts, want in WRITE_1595.items():
            c = {'preset': 'drequan', **({'parts': list(parts)} if parts else {})}
            out, _ = L.apply(b, {'experimental': True, 'jason': c})
            self.assertEqual(hashlib.sha256(out).hexdigest()[:16], want, parts)
        out, _ = L.apply(b, {'experimental': True, 'jason': {'preset': 'drequan'}})
        worn = MS.kits(out, MS.WORN, 'jason')
        cache = {x.get('$0x65121749', {}).get('$data') for x in MS.ent(out, 'jason').get(L.K_CACHE) or []}
        for k in ('f4181c4f', 'b40b7730', '95ca904f', '4a5de794', 'bfe8c7d1'):   # head, eyes, brows, lashes, hair
            self.assertIn(k, worn, k)
            self.assertIn('0x' + k, cache, k)
            for slot in (MS.LOOK, MS.LOOK2):
                self.assertIn(k, MS.kits(out, slot, 'jason'), k)

    def test_i18n(self):
        """The note in all 14 languages, without an em or en dash, the names kept."""
        note = L.LOOK_NOTES[KEY]['note']
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            v = d.get(note)
            self.assertTrue(v, code)
            self.assertNotIn(chr(0x2014), v, code)
            self.assertNotIn(chr(0x2013), v, code)
            self.assertIn('Dre’Quan', v, code)
            self.assertIn('Jason', v, code)


if __name__ == '__main__':
    unittest.main()
