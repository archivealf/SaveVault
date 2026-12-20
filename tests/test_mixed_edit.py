# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""A large mixed edit, built part by part the way the page builds it, through app.patch_edits and savedit.apply on real
saves (S1N1S73R, 1.50.0: "The edit didn't match this save", FAIL save_bad_request with 38 changes on a VCIA Takedown
save). Each part the page offers is picked as a player would: World (special meter, skills, the criminal profile, the
vest, levels, bars, relationship, map, time, armour, Teleport), the Garage (Remove tracker, the tracker removal, a
police look and a police variant), Completion (the missed events the page offers, No Paws Clause among them, the cheats,
the story fixes), the Outfit editor (what each character has on, with the also-worn items, copied into an empty slot)
and Take off. No part may be refused as bad_request, alone or all together.

The cause found this way: the Outfit editor writes an outfit whose catalogue garments the character lacks through the
Wardrobe's add (items.apply), whose log ends with weaponunlocks' unlock line, which has no character; outfiteditor.py
relabelled every 'items' line and failed on that one with a KeyError, which savedit turned into bad_request.

And a bad_request now says which part and what in it (savedit.named): part, field and detail, to the page's message."""
import copy
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
import featurelib as fl  # noqa: E402
import money  # noqa: E402
import savedit  # noqa: E402

SAVES = '/home/helm/projects/gta-6-save/'
# the save the mixed edit found the cause on (an Outfit editor copy that adds catalogue garments), and two others
REAL = [SAVES + 'research_scratch/newsaves/extracted/PPSA29660_Decrypted/sdimg_SAVEDATASARC0000/SARC0000',
        SAVES + 'research_scratch/local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005',
        SAVES + 'research_scratch/features/saves/B7a']
HAVE = [p for p in REAL if os.path.exists(p)]


def page_edit(b):
    """The /api/patch body the page sends for a player who picks every part below on save b (its draftList shapes)."""
    import player, levels, growth, garage, socialposts, outfiteditor, teleport, storyfixes
    w = {}
    P = player.read(b)
    for c in P['characters']:
        ch = {}
        if not c.get('attributesProblem') and c.get('skills'):
            if c['meter'] < P['meterFull']:
                ch['meter'] = 'full'                                    # world-fill meter
            if min(c['skills']) < P['skillChoices'][-1]:
                ch['skills'] = P['skillChoices'][-1]                    # world-fill skills, data-to
        if c.get('profile') is not None:                                # the criminal profile dropdown: Number(option.value)
            other = [x['value'] for x in P['profiles'] if x['value'] != c['profile']]
            if other:
                ch['profile'] = int(other[0]) if float(other[0]).is_integer() else other[0]
        V = c.get('vest') or {}
        if V.get('canWear'):
            ch['wearVest'] = True
        elif V.get('state') == 'can_add':
            ch['vest'] = True
        if ch:
            w[c['key']] = ch
    R = P['relationship']
    if R.get('problem') in ('relationship_locked', 'relationship_disabled') and R.get('value') is not None:
        w['relationshipForce'] = True
    elif not R.get('problem') and R['value'] < R['cap']:
        w['relationship'] = R['cap']
    L = levels.read(b)
    lv = {c['key']: {a: x['max'] for a, x in c['levels'].items() if x['value'] != x['max'] or x['stuck']} for c in L.get('characters') or []}
    if any(lv.values()):
        w['levels'] = {k: v for k, v in lv.items() if v}
    G = growth.read(b)
    gv = {c['key']: {q: x['max'] for q, x in c['capacities'].items() if x and (x['value'] != x['max'] or x.get('consistent') is False)}
          for c in G.get('characters') or []}
    if any(gv.values()):
        w['growth'] = {k: v for k, v in gv.items() if v}
    w.update(fog='known', time={'hour': 3, 'minute': 7}, armour='full')
    T = teleport.read(b)
    if not T.get('problem'):
        w['teleport'] = {'spot': T['spots'][0]['id']}                   # tpPickSpot
    body = {'money': [], 'ammo': [], 'stats': [], 'raw': [], 'guns': {}, 'world': w}
    # the Garage (gaEdit): Remove tracker, the tracker removal, a police look and a police variant
    Ga = garage.read(b)
    if not Ga.get('problem'):
        g = {}
        un = [v['key'] for v in Ga['vehicles'] if v.get('trackerEdit') and v.get('key')]
        if un:
            g['untrack'] = un
        if (Ga.get('tracker') or {}).get('state') == 'available':                # gaTidy: only then
            g['tracker'] = True
        add = []
        looks = [x for x in Ga.get('policeLooks') or [] if not x.get('variant')]
        if looks:
            add.append({'model': looks[0]['model'], 'police': True})
        var = next((m for m in Ga['catalogue'] if m.get('policeVariants') and m['tag'] != 'garage_unseen'), None)
        if var:
            add.append({'model': var['model'], 'police': True, 'variant': var['policeVariants'][0]['id']})
        add = add[:max(0, min(Ga.get('freeSpots') or 0, Ga['maxVehicles'] - len(Ga['vehicles'])))]   # gaCanAdd: a free spot each
        if add:
            g.update(add=add, experimental=True)
        if g:
            body['garage'] = g
    # Completion: the missed events with a switch (me-pick: 'read' for a post, true for No Paws Clause), the cheats, the
    # story fixes offered
    comp = {'cheats': {'cheats': 'all', 'story_flag': True}}
    me = {ev['key']: 'read' if ev['kind'] == 'post' else True for ev in socialposts.read(b).get('events') or []
          if ev.get('canReoffer', ev.get('kind') == 'post' and ev.get('present'))}
    if me:
        comp['missedEvents'] = me
    sf = {f['key']: True for f in storyfixes.read(b).get('fixes') or [] if f.get('canFix')}
    if sf:
        comp['storyFixes'] = sf
    body['completion'] = comp
    # the Outfit editor (oe-from-current, with the also-worn items) and Take off (oe-takeoff: takeOffKept)
    oe, eq = {}, {}
    for c in outfiteditor.read(b)['characters']:
        if c.get('problem'):
            continue
        cur = c['current']
        empty = next((sl for sl in c['slots'] if sl.get('listed') is not False and sl.get('empty')), None)
        kits = [[k['id'], k['state']] for k in cur['kits']] + [[h, '44e21c90'] for h in cur.get('wornElsewhere') or []]
        if empty and kits:
            oe[c['key']] = {'slots': {empty['slot']: {'kits': kits, 'label': 'cbe62f7c', 'flag': 0}}, 'acknowledgeUnverified': True}
        if cur.get('takeOff'):
            eq[c['key']] = {'equip': [], 'unequip': cur['takeOff'][:8], 'addIfMissing': False, 'acknowledgeUnverified': False,
                            'takeOffKept': True}
    if oe:
        body['outfitEditor'] = oe
    if eq:
        body['equip'] = eq
    return body


@unittest.skipUnless(HAVE, "the owner's saves are not on this machine")
class MixedEditTests(unittest.TestCase):
    def test_every_part_together_is_taken(self):
        for p in HAVE:
            b = open(p, 'rb').read()
            body = page_edit(b)
            edits = app.patch_edits(copy.deepcopy(body))
            with self.subTest(save=p):
                try:
                    out, log = savedit.apply(b, edits)
                except money.SaveError as e:
                    self.fail('%s: %s %s' % (p, e, getattr(e, 'detail', '')))
                self.assertTrue(log)
                self.assertNotEqual(out, b)

    @unittest.skipUnless(os.path.exists(REAL[0]), 'the save the cause was found on is not on this machine')
    def test_the_outfit_editor_adding_catalogue_garments(self):
        # the cause: a copy of what Lucia and Jason have on, whose garments they don't hold as wardrobe items, goes in
        # with the Wardrobe's add, and its unlock line (no character) broke the relabelling
        b = open(REAL[0], 'rb').read()
        oe = page_edit(b)['outfitEditor']
        out, log = savedit.apply(b, {'outfitEditor': oe})
        labels = [x['label'] for x in log]
        self.assertTrue(any(x.startswith('Items added for edited outfits (') for x in labels), labels)
        self.assertTrue(any(x.get('what') == 'items' and not x.get('character') for x in log), labels)   # the unlock line, kept
        again, log2 = savedit.apply(out, {'outfitEditor': oe})
        self.assertEqual(again, out)                                    # applying it again changes nothing

    def test_a_bad_request_names_the_part_and_the_field(self):
        b = open(HAVE[0], 'rb').read()
        cases = [({'garage': {'add': [{'model': 'zz'}]}}, 'garage', 'garage.py line'),
                 ({'garage': {'untrack': 'all'}}, 'garage', 'garage.py line'),
                 ({'world': {'teleport': {'spot': 'nowhere'}}}, 'world.teleport', 'teleport.py line'),
                 ({'world': {'lucia': {'meter': 'half'}}}, 'world.lucia', 'player.py line'),
                 ({'equip': {'lucia': {'unequip': 'x'}}}, 'equip', 'equip.py line'),
                 ({'completion': {'missedEvents': {'noPawsClause': 'delivered'}}}, 'completion.missedEvents', 'socialposts.py line'),
                 ({'outfitEditor': {'lucia': {'slots': {'563e915a': {'kits': [['1', '2'], ['1', '3']], 'label': 'cbe62f7c'}}}}},
                  'outfitEditor', 'outfiteditor.py line')]
        for edit, part, where in cases:
            with self.subTest(part=part):
                with self.assertRaises(money.SaveError) as e:
                    savedit.apply(b, edit)
                self.assertEqual(str(e.exception), 'bad_request')
                self.assertEqual(e.exception.part, part)
                self.assertTrue(e.exception.detail.startswith(part + ': '), e.exception.detail)
                self.assertIn(where, e.exception.detail)
                self.assertTrue(e.exception.field)


class NamedTests(unittest.TestCase):
    """savedit.named without a save: what a refusal of each kind says."""

    def test_a_feature_refusal_and_a_check_error(self):
        def refuse():
            raise fl.FeatureError('bad_request')
        with self.assertRaises(money.SaveError) as e:
            savedit._step('garage', refuse)
        self.assertEqual((str(e.exception), e.exception.part), ('bad_request', 'garage'))
        self.assertRegex(e.exception.detail, r"^garage: refused \(test_mixed_edit\.py line \d+\)$")
        self.assertRegex(e.exception.field, r'^test_mixed_edit\.py line \d+$')

        def with_detail():
            raise fl.FeatureError('bad_request', "add[0]: 'variant' needs police")
        with self.assertRaises(money.SaveError) as e:
            savedit._step('garage', with_detail)
        self.assertEqual(e.exception.field, "add[0]: 'variant' needs police")

        with self.assertRaises(savedit.SaveError) as e:
            savedit._step('world.levels', lambda: {}['jason'])
        self.assertEqual(e.exception.part, 'world.levels')
        self.assertEqual(e.exception.field, "KeyError: 'jason'")

    def test_other_refusals_are_left_as_they_are(self):
        def stale():
            raise fl.FeatureError('stale_item', 'detail')
        with self.assertRaises(money.SaveError) as e:
            savedit._step('garage', stale)
        self.assertEqual(str(e.exception), 'stale_item')
        self.assertIsNone(getattr(e.exception, 'part', None))
        self.assertEqual(e.exception.detail, 'detail')

    def test_the_job_carries_part_and_field_to_the_page(self):
        err = savedit.named(savedit.SaveError('bad_request'), 'outfitEditor', KeyError('character'))
        slot = {'dir': '/x', 'inner': 'SARC0000', 'file': 'f'}
        with patch.dict(app.STATE, {'session': '/tmp'}), patch.object(app, 'slot_by_file', return_value=slot), \
                patch.object(app, 'stage'), patch.object(app.Path, 'read_bytes', return_value=b''), \
                patch.object(savedit, 'apply', side_effect=err):
            with self.assertRaises(app.Fail) as f:
                app.job_patch('f', {})
        self.assertEqual((f.exception.code, f.exception.part, f.exception.field),
                         ('save_bad_request', 'outfitEditor', "KeyError: 'character'"))
        self.assertTrue(f.exception.detail.startswith("outfitEditor: KeyError: 'character'"))
        with patch.object(app, 'log'), patch.dict(app.JOB):
            app.JOB['status'] = 'idle'
            app.start_job('patch', lambda: (_ for _ in ()).throw(f.exception))
            for _ in range(200):
                if app.JOB['status'] != 'running':
                    break
                import time
                time.sleep(0.01)
            self.assertEqual(app.JOB['error']['part'], 'outfitEditor')
            self.assertEqual(app.JOB['error']['field'], "KeyError: 'character'")

    def test_the_page_names_the_part(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("if (raw === 'save_bad_request' && e.part) p.why = badRequestMessage(e.part, e.field);", js)   # 1.53.0: the problem card's Why
        for part in ('garage', 'outfitEditor', 'equip', "'completion.missedEvents'", "'world.teleport'"):
            self.assertIn(part + ':', js[js.index('const BAD_PART'):js.index('function badRequestMessage')])
        import json
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for k in ('The edit for {0} didn’t match this save ({1}).', 'The edit for {0} didn’t match this save.',
                      'Reload the page and try again.'):
                self.assertTrue(d.get(k), (f.name, k))
                self.assertEqual(d[k].count('{'), k.count('{'))
                self.assertNotIn('—', d[k])


if __name__ == '__main__':
    unittest.main()
