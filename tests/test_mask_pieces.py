"""Masks in the Outfit editor (1.55.0, engine/tryonpieces.py MASKS, docs/outfit-notes.md "Masks"): the 27 masks the
owner's PS5 dropped from the wardrobe after a load, offered to try on instead of refused; other characters' ski masks,
neck gaiters, diving masks and tactical masks made for each body; and the car trunk tip (masks stay on when the outfit
is worn from the car trunk) on every outfit with a mask, the story looks' own masks included. Synthetic saves only."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import equip
import featurelib as fl
import gamewardrobeitems as GW
import garmentdrops
import garmentfamilies as F
import garmentnames as GN
import garments
import items
import outfiteditor as X
import outfits as O
import savedit
import test_outfits as T
import tryonpieces as P

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
TIP = 'Masks stay on when you wear the outfit from your car trunk: add the outfit to the trunk and change there.'
HEAD = 'Keep the mask on'
MASKS = [p for p in P.PIECES if p['sub'] == 'masks' and (p['dropped'] or p['fam'].split(':')[1].split('_')[0] in (
    'wrapbalaclava', 'wrapneckgaiter', 'masksdiving', 'maskstactical', 'masksrespirator') or p['model'] == 'masksnovelty_mr1_050')]
DROPPED = [p for p in MASKS if p['dropped']]
NPC = [p for p in MASKS if not p['dropped']]
BODY = {'jason': 'mr1', 'lucia': 'fr1'}
OTHER = {'jason': 'lucia', 'lucia': 'jason'}
EMPTY = '563e915a'                                                # an outfit slot, empty in the fixture
# the PS5's dropped mask ids (research_scratch/leonida/notes/garments-rejected.json, 2 Dec 2026)
DROPPED_IDS = {
    'jason': {'07d365ef', '4ffd3a23', '423b9ea0', '537cc122', '3b91d3f6', '6d3fb751', '5f059add', '6ee43aa6', 'a0446deb',
              '69267fb0', '5255520e', 'e987e8e6', '50e92edf', '3ed38ab4'},
    'lucia': {'bbf65c54', '696fb740', '585f151f', '32b227c2', '2080835f', '5ebd7fd8', 'd1ce4b4d', 'e708f5c2', '74629077',
              '60ce5f51', '8bbacef2', '324d2df4', 'd127451a'}}
# the story looks' own masks (garment families, no internal name known), which had no trunk tip before 1.55.0
STORY_MASKS = ('0876bfe0', 'c0de3d00', '5e75d4f2', 'a0bc0744', '53e6dc59', 'd50ad07c', '5d30586a')


def edit(who, kits, allow=None):
    target = {'kits': kits, 'label': 'cbe62f7c'}
    if allow is not None:
        target['allowUnwritten'] = allow
    return {who: {'slots': {EMPTY: target}}}


class Data(unittest.TestCase):
    def test_what_is_offered(self):
        # the neck gaiters were removed after the owner's PS5 test (colour variants only, none stay on)
        self.assertEqual(len(DROPPED), 27)
        self.assertEqual(len(NPC), 61)
        self.assertEqual(sum(1 for p in MASKS if p['who'] == 'jason'), 61)
        self.assertEqual(sum(1 for p in MASKS if p['who'] == 'lucia'), 27)
        self.assertFalse(any('gaiter' in p['model'] for p in MASKS))
        for who, ids in DROPPED_IDS.items():
            self.assertEqual({p['id'] for p in DROPPED if p['who'] == who}, ids)
        self.assertEqual(P.DROPPED_OK, {int(p['id'], 16) for p in DROPPED})
        for p in MASKS:
            with self.subTest(p['id']):
                self.assertEqual((p['cat'], p['sub'], p['state'], p['trunk']), ('hats', 'masks', P.BASE, True))
                self.assertIn('_%s_' % BODY[p['who']], p['drawable'])          # made for that character's body
                self.assertTrue(p['drawable'].startswith(p['model'] + '_'))
                self.assertRegex(p['model'], r'^(masks[a-z]+|wrapbalaclava|wrapneckgaiter)_(fr1|mr1)_\d{3}$')
                self.assertNotRegex(p['model'], r'helmet|armou?r|costume|wrapbandana')   # masks only
                self.assertIn('mask', p['words'])
                for s in (p['name'], p['what'], *p['words']):
                    self.assertNotIn('—', s)
                if p['rgb']:
                    self.assertRegex(p['rgb'], r'^#[0-9a-f]{6}$')

    def test_search_words(self):
        words = lambda kind: {w for p in MASKS if p['model'].startswith(kind) for w in p['words']}  # noqa: E731
        self.assertTrue({'ski mask', 'balaclava'} <= words('wrapbalaclava'))
        self.assertEqual(words('wrapneckgaiter'), set())          # the neck gaiters were removed (PS5 test)
        self.assertIn('diving mask', words('masksdiving'))
        self.assertIn('gas mask', words('masksrespirator'))
        for p in MASKS:                   # "covid mask" finds the surgical masks (garmentsearch.js PHRASES), not these
            self.assertNotIn('face mask', p['words'], p['id'])

    def test_neck_gaiters_are_no_longer_offered(self):
        # owner's PS5 test (8 Dec 2026): the gaiter colour variants don't stay on, and no plain gaiter exists, so all go
        for p in P.PIECES:
            self.assertFalse(p['model'].startswith('wrapneckgaiter'), p['id'])
        self.assertFalse(any('gaiter' in k for k in P.MASK_KINDS))
        for h in ('393838e6', '4d020a96', '9d752d98', '44e44527'):   # old cartel gaiter ids (Thiago, Raul, Lucia's)
            self.assertNotIn(h, items.TRY_ON)
            self.assertNotIn(h, P.BY_ID)
            self.assertIsNone(GN.label(h))
        # a save that already holds a removed gaiter still reads (the id is just an unknown garment now)
        save = T.save(jason={EMPTY: (((0x393838e6, 0x44e21c90),), 0, 0)})
        self.assertTrue(X.read(save))

    def test_the_dropped_masks_are_the_ps5s_ids(self):
        for p in DROPPED:
            with self.subTest(p['id']):
                i = int(p['id'], 16)
                self.assertIn(i, garmentdrops.DROPPED)
                self.assertRegex(p['internal'], r'^garment_s01_(masksnovelty|maskstactical)_(fr1|mr1)_\d{3}_\d{3}$')
                self.assertEqual('%08x' % fl.joaat(p['internal']), p['id'])
                self.assertIn('shop colour', p['name'])
                self.assertNotIn(i, items.ITEMS)
        self.assertEqual(len(garmentdrops.DROPPED), 934)                      # the drop list itself is unchanged

    def test_other_characters_masks_are_no_refused_piece(self):
        hides = {g for v in equip.HIDES.values() for g in v}
        for p in NPC:
            i = int(p['id'], 16)
            with self.subTest(p['id']):
                self.assertNotIn(i, items.ITEMS)
                self.assertNotIn(p['id'], GW.GAME_ITEMS)
                self.assertNotIn(i, garmentdrops.DROPPED)
                self.assertNotIn(i, hides)
                if p['internal']:
                    self.assertEqual('%08x' % fl.joaat(p['internal']), p['id'])
        # the item pieces worn by story characters (dev_scratch findings, wearables.md); the gaiters Raul and Thiago
        # wore were removed after the owner's PS5 test
        for h, who in (('457baaa0', "Dre'Quan"), ('30e97fb6', 'Emilio Rayos'), ('b8024552', 'Gabriel'), ('58ca7cb0', 'Andrea')):
            self.assertIn(who, P.BY_ID[h]['worn'], h)

    def test_one_name_per_family(self):
        by = {}
        for p in P.PIECES:
            by.setdefault(p['fam'], []).append(p['name'])
        for k, names in by.items():
            self.assertEqual(len(names), len(set(names)), k)

    def test_names_families_notes(self):
        for p in MASKS:
            with self.subTest(p['id']):
                self.assertEqual(GN.label(p['id']), p['name'])
                self.assertEqual(F.family(p['id'])['key'], p['fam'])
                note = garments.info(p['id'])['note']
                self.assertTrue(note.endswith(TIP), note)
                self.assertIn('may not stay on', note)
                self.assertEqual(items.TRY_ON[p['id']]['sub'], 'masks')
        # a shop colour of a model the catalogue sells joins its family
        self.assertIn('60ce5f51', F.family('99aad10d')['items'])               # Lucia's Hockey Mask
        self.assertIn('32b227c2', F.family('7b4ab8f2')['items'])               # Creepy Woman Mask
        self.assertIn('4ffd3a23', F.family('b93f835c')['items'])               # Jason's werewolf mask (try on)
        # the existing mask pieces carry the tip and sit under Masks too; a mascot head isn't told to use a trunk
        self.assertTrue(garments.info('04912531')['note'].endswith(TIP))
        self.assertEqual(items.TRY_ON['04912531']['sub'], 'masks')
        self.assertNotIn(TIP, garments.info('764295ab')['note'])
        self.assertNotIn(TIP, garments.info('846ee34e')['note'])                # an air tank: the bag line instead


class Trunk(unittest.TestCase):
    def test_every_mask_gets_the_tip(self):
        for p in MASKS:
            self.assertTrue(O.trunk_piece(p['id']) and O.mask_piece(p['id']), p['id'])
        for h in STORY_MASKS + ('44f79a15', '7b4ab8f2', '6fa0a94b', '796bab68', 'f402de5f'):
            self.assertTrue(O.trunk_piece(h) and O.mask_piece(h), h)
        self.assertTrue(set(STORY_MASKS) <= set(O.mask_ids()))

    def test_not_the_tanks_or_the_mascot_heads(self):
        for h in ('d28a15ab', '1f0413a1', '846ee34e'):                         # air tanks: the trunk tip, no mask tip
            self.assertTrue(O.trunk_piece(h), h)
            self.assertFalse(O.mask_piece(h), h)
        for h in ('b6f2da7a', 'c69879c5', '764295ab', 'f253ef95', '9851d678', 'ff589435'):
            self.assertFalse(O.mask_piece(h), h)
        self.assertTrue(set(O.mask_ids()) <= set(O.trunk_ids()))
        self.assertEqual(O.mask_ids(), sorted(set(O.mask_ids())))

    def test_the_editor_sends_them(self):
        r = X.read(T.save())
        self.assertEqual(r['maskPieces'], O.mask_ids())
        self.assertEqual(r['trunkPieces'], O.trunk_ids())


class Edit(unittest.TestCase):
    def test_masks_like_any_try_on_piece(self):
        b = T.save()
        for p in MASKS:
            kits = [[p['id'], '44e21c90']]
            with self.subTest(p['id']):
                got = lambda who, allow: X.check_pieces(b, edit(who, kits, allow))[who][EMPTY][p['id']]  # noqa: E731
                self.assertEqual(got(p['who'], None), ['unverified_garment'])
                self.assertEqual(got(p['who'], True), ['unwritten_garment'])     # the dropped ones too
                self.assertEqual(got(OTHER[p['who']], True), ['not_compatible'])

    def test_every_other_dropped_garment_stays_refused(self):
        b = T.save()
        others = sorted(g for g in garmentdrops.DROPPED if g not in P.DROPPED_OK)[:5]
        for g in others:
            h = '%08x' % g
            with self.subTest(h):
                got = X.check_pieces(b, edit('lucia', [[h, '44e21c90']], True))['lucia'][EMPTY][h]
                self.assertEqual(got, ['garment_dropped'])

    def test_written_with_the_allow_nothing_added_to_a_wardrobe(self):
        b = T.save()
        kits = [['bbf65c54', '44e21c90'], ['58ca7cb0', '44e21c90']]          # a dropped mask and Andrea's ski mask
        out, log = savedit.apply(b, {'outfitEditor': edit('lucia', kits, True)})
        c = next(c for c in X.read(out)['characters'] if c['key'] == 'lucia')
        got = next(s for s in c['slots'] if s['slot'] == EMPTY)['kits']
        self.assertEqual([k['id'] for k in got], ['bbf65c54', '58ca7cb0'])
        self.assertFalse([x for x in log if x.get('what') == 'items'])


class Page(unittest.TestCase):
    def test_the_tip(self):
        self.assertEqual(P.MASK_TIP, TIP)
        self.assertIn("const MASK_TIP = '%s';" % TIP, APP)
        self.assertNotIn('—', TIP)
        self.assertIn("const oeMasks = file => new Set(OE.data[file]?.maskPieces || []);", APP)
        self.assertIn('${maskHit ? maskTipNote() : kitHit ?', APP)                        # above the pieces (1.57.0: the try-on
        self.assertIn('esc(KIT_TIP)}</p></div></div>` : trunkHit ?', APP)                # kits' own tip comes before the general one)
        # What X has on (1.57.0, vickiboots: the top is a template now, as the Vicki's boots note (#263) can follow it)
        self.assertIn("? photoTipNote() : ''}${oeHasMask(s.file, cur.kits) ? maskTipNote() : ''}", APP)   # 1.61.0: after the Photo Studio note (#401)
        self.assertIn('<p class="w3e-save-trunk">${ic(\'car\')}<span>${esc(MASK_TIP)}</span></p>', APP)   # the Save box
        self.assertIn('const trunk = oeDraftMask(s.file) ?', APP)                          # the bar at the bottom
        # 1.61.0 (masks-161): a novelty head says HEAD_TIP in place of the car trunk tip (test_masks_161)
        self.assertIn("oeHeads(s.file).has(b.dataset.id) ? T(HEAD_TIP)", APP)
        self.assertIn(": oeMasks(s.file).has(b.dataset.id) ? T(MASK_TIP) : '';", APP)
        self.assertIn("const maskTip = oeHeads(s.file).has(id) ? HEAD_TIP : oeMasks(s.file).has(id) ? MASK_TIP : '';", APP)
        self.assertIn('<strong>%s</strong>' % HEAD, APP)

    def test_masks_under_hats_and_masks(self):
        self.assertIn("['masks', 'Masks', /mask|balaclava|gaiter/]", APP)
        self.assertIn("sub: /mask|balaclava|gaiter/.test(t) ? 'masks' : 'hats'", APP)
        acc = re.search(r"acc: \[(.*?)\]\],\n", APP, re.S).group(1)
        self.assertLess(acc.index("'masks'"), acc.index("'neck'"))                        # a neck gaiter is a mask

    def test_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for lang, d in LANGS.items():
            with self.subTest(lang):
                for k in (TIP, HEAD):
                    self.assertTrue(d.get(k), k)
                    self.assertNotIn('—', d[k])
                    self.assertNotEqual(d[k], k)


if __name__ == '__main__':
    unittest.main()
