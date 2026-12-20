"""Reapplying the Vicki look over an imported Vicki save that has the body but the WRONG hair repairs the hair colour
(1.64.0, vickihairimport; Discord thread 1581871338828603516, dari.anis: "I have two imported saves with an accurate
Vicki could that be the reason why I can't get it anymore? ... Like I have two saves with her tats ... But Yerky gave
it to me and it's 100% end game. I want to do it on my chapter 2 save tho." One of her imported saves, a 100% "The End
of the Road" container, loads as a Vicki with the correct body and tattoos but the hair not fully drawn, because the
file lacks Vicki's own bun two-tone).

Her imported save (saves/0000-Save Game Data (1), an ASAV container decoded with the Xbox codec keys) already reads as
lucia now == 'vicki': it carries Vicki's body-shape kits (4f23a9d1/dd500b66/1da907af, the 1.63.1 fix) and Vicki's skin,
but its look records hold NO Light Blonde colour kit 18661102 and NO bun 49ac91c5, its render cache has NO bun entry at
all, and it still keeps Lucia's own upper-body skin c4a50ff5 (which the 1.63.0 vicki1to1 fix drops). That is why its
hair does not draw her own two-tone: the imported save is a partial/old Vicki, a data gap in the file she was given,
not what Save Garage's current Vicki writes.

This pins that reapplying Save Garage's current Vicki over such a save REPAIRS the hair colour, and does so without
touching the render cache's first zone (entries 0..CACHE_A-1, the game's own resolved entries, which this imported save
holds NO look entries in, so the lookredraw-163 render-cache limit does not bite here):
  * before: now == 'vicki', no 18661102, no bun kit, no bun cache entry, Lucia's own skin c4a50ff5 kept;
  * after a Vicki apply: 18661102 and the bun 49ac91c5 are in the records, the bun's render-cache entry carries its own
    tint 0 (the magenta/black two-tone; 1.64.0 vickihair revert, HAIR_TINT now empty), Lucia's own skin c4a50ff5 is
    dropped, the first cache zone is byte-for-byte the same (no stale entries of Save Garage's making), the save still
    reads as Vicki, and a second apply is a no-op.

The imported file has no bun entry at all (a data gap), so its hair does not draw Vicki's own two-tone; Save Garage's
Vicki writes her bun with its magenta/black two-tone (tint 0) and keeps 18661102 in the records as the confirmed save
holds it. Whether a repaired save then draws the colour in-game over an ALREADY game-drawn save is the lookredraw-163
render-cache limit and needs a PS5 A/B; this save is not that case (its first zone holds no look entries).

On the imported save and the Xbox codec keys when they are on this machine (read only); skips otherwise, like
tests/test_vickibody_163.py and tests/test_lookredraw_163.py."""
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import featurelib as fl

ROOT = pathlib.Path(__file__).resolve().parents[1]
KEYS_FILE = ROOT / 'data' / 'xbox' / 'keys.json'
IMPORTED = pathlib.Path('/home/helm/projects/gta-6-save/saves/0000-Save Game Data (1)')   # dari's imported Vicki, 100%
BUN, LIGHT_BLONDE, LUCIA_SKIN = '49ac91c5', '18661102', 'c4a50ff5'


def _jsav(path):
    import xboxsave
    b = path.read_bytes()
    if b[:4] == b'ASAV':
        return xboxsave.decode(b, xboxsave.parse_keys(KEYS_FILE.read_bytes()))[0]
    return b


def _rec_union(b, who='lucia'):
    t = fl.Save(b).text(L.LOOKS)
    u = set()
    for _s, _sp, kl in L.records(t, who):
        if kl:
            u |= {k for k, _ in kl}
    return u


def _zone1(b, who='lucia'):
    st = L.worn_state(fl.Save(b).text(L.LOOKS), who)
    return [L._kitid(e) for e in (st['cache'][1] or [])][:L.CACHE_A]


def _bun_tint(b, who='lucia'):
    """'255' / '0' when the bun's render-cache entry carries those tints, 'absent' when it has no entry."""
    st = L.worn_state(fl.Save(b).text(L.LOOKS), who)
    for e in (st['cache'][1] or []):
        if L._kitid(e) == BUN:
            eb = e if isinstance(e, bytes) else e.encode()
            return '255' if eb.count(L._TINT255) else '0' if eb.count(L._TINT0) else '?'
    return 'absent'


def _apply(b):
    return L.apply(b, {'experimental': True, 'lucia': {'preset': 'vicki', 'parts': ['face', 'hair', 'body']}})


@unittest.skipUnless(IMPORTED.exists() and KEYS_FILE.exists(),
                     'the imported Vicki save or the Xbox codec keys are not on this machine')
class VickiHairImport(unittest.TestCase):
    def setUp(self):
        self.b = _jsav(IMPORTED)

    def test_imported_save_is_vicki_with_wrong_hair(self):
        """The imported save reads as Vicki (body/tattoos) but holds the wrong-hair data gap: no Light Blonde, no bun,
        no bun cache entry, and Lucia's own upper-body skin still kept."""
        self.assertEqual(L.read(self.b)['characters']['lucia'].get('now'), 'vicki')
        u = _rec_union(self.b)
        self.assertNotIn(LIGHT_BLONDE, u)
        self.assertNotIn(BUN, u)
        self.assertEqual(_bun_tint(self.b), 'absent')
        self.assertIn(LUCIA_SKIN, u)
        # the lookredraw-163 render-cache limit does not apply: no look entries in the first zone
        self.assertEqual([k for k in _zone1(self.b) if k in L.ALL_CACHE], [])

    def test_apply_repairs_hair_without_touching_first_zone(self):
        """Reapplying Save Garage's Vicki writes the bun (its magenta/black two-tone at tint 0), keeps the Light Blonde
        kit in the records, drops Lucia's own skin, and leaves the render cache's first zone byte-for-byte unchanged."""
        before = _zone1(self.b)
        out, log = _apply(self.b)
        self.assertEqual(len(log), 1, 'the imported Vicki is a partial/old look, so the apply is not a no-op')
        u = _rec_union(out)
        self.assertIn(LIGHT_BLONDE, u)
        self.assertIn(BUN, u)
        self.assertEqual(_bun_tint(out), '0')
        self.assertNotIn(LUCIA_SKIN, u)
        self.assertEqual(_zone1(out), before, 'Save Garage must not touch the first cache zone')
        self.assertEqual(L.read(out)['characters']['lucia'].get('now'), 'vicki')

    def test_second_apply_is_noop(self):
        """Once repaired, applying Vicki again changes nothing (no duplicate kits, the way back stays exact)."""
        fixed, _ = _apply(self.b)
        again, log = _apply(fixed)
        self.assertEqual(again, fixed)
        self.assertEqual(log, [])


if __name__ == '__main__':
    unittest.main()
