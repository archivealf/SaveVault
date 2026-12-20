# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Vicki's own outfits as ready-made Saved outfits for Lucia (1.64.0, vickioutfits; owner, tester dari.anis). Three
looks in engine/moddedlooks.py (l-md-vicki, l-md-vicki-street, l-md-vicki-beach), each built only from Vicki's own NPC
garments mined from her game data (saves/SARC0007's confirmed worn record and npcgarments.SWAPPED_LOOKS), not guessed.

They reuse the Tryhard and modded mechanism exactly: a list of [garment, state] the page puts into a free outfit slot
through the Outfit editor's own path, carrying allowUnwritten because the pieces are NPC garments (unverified_garment
otherwise). This pins: each look is defined and lucia-only; applies into a free slot on a clean save through the
ready-made path; round-trips (re-apply is a no-op); uses only garments the engine can write (no HIDES/DROPPED/not-shown
refusal, only unwritten_garment under the allow switch); does not disturb Lucia's other outfit slots or her look; and is
offered through the same page path and translated in all 15 languages. Experimental and NOT tested on a console."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on sys.path)
import equip
import featurelib as fl
import garmentdrops
import moddedlooks as M
import outfiteditor as X
import outfits as O
import outfitshare as S
import tryonpieces as TP
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
FREE = '563e915a'                                       # an outfit slot empty in the saved-outfits fixture
OTHER = '6d89bedc'                                      # another outfit slot, to prove the rest is left alone
VICKI_IDS = ('l-md-vicki', 'l-md-vicki-street', 'l-md-vicki-beach')


def look(oid):
    return next(lk for lk in M.LOOKS if lk['id'] == oid)


def edit(lk, slot=FREE, allow=None):
    t = M.target(lk)
    if allow is False:
        t.pop('allowUnwritten', None)
    return {lk['who']: {'slots': {slot: t}}}


def refusal(b, e):
    try:
        X.check(b, e)
    except fl.FeatureError as err:
        return str(err)
    return None


class Vicki(unittest.TestCase):
    def test_all_three_defined_for_lucia_only(self):
        for oid in VICKI_IDS:
            lk = look(oid)
            self.assertEqual(lk['who'], 'lucia')
            self.assertTrue(lk.get('allowUnwritten'))
            self.assertEqual(lk['combos'], ['npc_clothes'])
            self.assertIsNone(lk['base'])                            # a built look, not a whole game outfit
            self.assertNotIn('—', lk['title'])
        self.assertEqual(len({look(o)['id'] for o in VICKI_IDS}), 3)
        # distinct garment sets, no empty look
        for oid in VICKI_IDS:
            gs = [g for g, _ in look(oid)['kits']]
            self.assertEqual(len(gs), len(set(gs)))                  # no piece twice in one look
            self.assertTrue(gs)

    def test_npc_clothes_combo(self):
        c = M.COMBOS['npc_clothes']
        self.assertEqual(c['evidence'], 'game')
        self.assertTrue(c['blocked'])
        self.assertTrue(c['note'] and '—' not in c['note'] and len(c['note']) < 160)
        for oid in VICKI_IDS:
            self.assertTrue(M.experimental(look(oid)))

    def test_passes_the_outfit_editors_check_into_a_free_slot(self):
        b = T.save()
        for oid in VICKI_IDS:
            with self.subTest(oid):
                got = X.check(b, edit(look(oid)))['lucia'][FREE]
                self.assertEqual(set(got) - set(X.ALLOWED_CODES), set())
                self.assertEqual(got, ['unwritten_garment'])        # only the allow switch's own code
                self.assertNotIn('untested_state', got)

    def test_allow_unwritten_is_needed(self):
        b = T.save()
        for oid in VICKI_IDS:
            with self.subTest(oid):
                self.assertEqual(refusal(b, edit(look(oid), allow=False)), 'unverified_garment')

    def test_only_writable_garments_no_ps5_refusal(self):
        not_shown = set(TP.NOT_SHOWN.get('lucia', []))
        for oid in VICKI_IDS:
            for g, _ in look(oid)['kits']:
                with self.subTest(oid, garment=g):
                    self.assertNotIn(int(g, 16), X.HIDES_ANY)
                    self.assertNotIn(int(g, 16), equip.HIDES['lucia'])
                    self.assertNotIn(int(g, 16), garmentdrops.DROPPED)
                    self.assertNotIn(g, not_shown)                  # e.g. Vicki's dancer boots are left out

    def test_apply_round_trips_and_reads_back(self):
        for oid in VICKI_IDS:
            with self.subTest(oid):
                b = T.save()
                lk = look(oid)
                out, log = X.apply(b, edit(lk))
                self.assertEqual(log[-1]['what'], 'outfits')
                kits, label, flag = X._recs(X._entry(json.loads(fl.Save(out).text(O.SEC)), 'lucia'))[int(FREE, 16)]
                self.assertEqual([[X._hex(g), X._hex(s)] for g, s in kits], lk['kits'])
                self.assertEqual((X._hex(label), flag), (M.GENERIC, 0))
                self.assertEqual(X.apply(out, edit(lk)), (out, []))  # re-apply changes nothing

    def test_leaves_other_slots_and_the_look_alone(self):
        b = T.save()
        before = X.read(b)['characters']
        lk = look('l-md-vicki')
        out, _ = X.apply(b, edit(lk))
        after = X.read(out)['characters']
        bmap = {c['key']: c for c in before}
        amap = {c['key']: c for c in after}
        # jason untouched entirely
        self.assertEqual(json.dumps(bmap['jason'], sort_keys=True), json.dumps(amap['jason'], sort_keys=True))
        # lucia: only the free slot changed, every other slot and her current look are identical
        bl = {s['slot']: s for s in bmap['lucia']['slots']}
        al = {s['slot']: s for s in amap['lucia']['slots']}
        self.assertEqual(set(bl), set(al))
        for sl in bl:
            if sl == FREE:
                continue
            self.assertEqual(json.dumps(bl[sl], sort_keys=True), json.dumps(al[sl], sort_keys=True), sl)
        self.assertEqual(json.dumps(bmap['lucia'].get('current'), sort_keys=True),
                         json.dumps(amap['lucia'].get('current'), sort_keys=True))

    def test_share_code_round_trips(self):
        r = M.read()
        by = {x['id']: x for x in r['looks']['lucia']}
        for oid in VICKI_IDS:
            with self.subTest(oid):
                x = by[oid]
                d = S.decode(x['code'])
                self.assertEqual((d['character'], d['label'], d['flag'], d['kits']),
                                 ('lucia', M.GENERIC, 0, x['target']['kits']))

    def test_offered_on_the_page_and_translated(self):
        r = M.read()
        offered = {x['id'] for x in r['looks']['lucia']}
        for oid in VICKI_IDS:
            self.assertIn(oid, offered)
            x = next(x for x in r['looks']['lucia'] if x['id'] == oid)
            self.assertTrue(x['experimental'])
            self.assertEqual(x['group'], 'modded')
            self.assertEqual([c['id'] for c in x['combos']], ['npc_clothes'])
        texts = {look(o)['title'] for o in VICKI_IDS} | {M.COMBOS['npc_clothes']['note']}
        for lang, d in LANGS.items():
            for t in texts:
                with self.subTest(lang=lang, text=t):
                    self.assertTrue(d.get(t), 'missing')


if __name__ == '__main__':
    unittest.main()
