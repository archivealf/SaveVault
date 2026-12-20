"""Bags in the Outfit editor (after 1.54.0, engine/tryonpieces.py BAGS, docs/outfit-notes.md "Bags"): other characters'
waist bags and air tank colours to try on, the game's own air tanks (in every game-written save, in two of the game's
own outfit slots), the "for looks only" line, and the gloves the catalogue files under "bags" (its search words).
Synthetic saves only."""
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
import itemcatalog as IC
import items
import outfiteditor as X
import outfits as O
import savedit
import test_outfits as T
import tryonpieces as P

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
BAG_LINE = 'For looks only: a bag worn in an outfit holds nothing.'
BAGS = [p for p in P.PIECES if p['sub'] == 'bags']
BODY = {'jason': 'mr1', 'lucia': 'fr1'}
OTHER = {'jason': 'lucia', 'lucia': 'jason'}
EMPTY = '563e915a'                                                # an outfit slot, empty in the fixture
BASE = 0x44e21c90
TANK = {'jason': 0xd28a15ab, 'lucia': 0x1f0413a1}                  # the game's own air tanks
DIVE_SLOTS = (0x1d58649e, 0x687cb981)                              # the game's own slots that hold them in every save
GLOVES_SLOT = 'f5da1b9e'                                           # joaat('slotid_wardrobe_gloves')


def edit(who, kits, allow=None):
    target = {'kits': kits, 'label': 'cbe62f7c'}
    if allow is not None:
        target['allowUnwritten'] = allow
    return {who: {'slots': {EMPTY: target}}}


def game_save():
    """A save as the game writes the dive kits: each character's own tank (with its diving light) in the game's two slots."""
    light = {'jason': 0x04fe4273, 'lucia': 0x74c5e395}
    rec = lambda who: {s: (((TANK[who], BASE), (light[who], BASE)), 0, 0) for s in DIVE_SLOTS}  # noqa: E731
    return T.save(lucia=rec('lucia'), jason=rec('jason'))


class Data(unittest.TestCase):
    def test_what_is_offered(self):
        # the waist bags were removed after the owner's PS5 test (they don't appear in game); only the air tanks stay
        self.assertEqual(len(BAGS), 6)
        self.assertEqual(sum(1 for p in BAGS if p['who'] == 'jason'), 3)
        self.assertEqual(sum(1 for p in BAGS if p['who'] == 'lucia'), 3)
        self.assertFalse(any(p['model'].startswith('beltattachmentfannypack') for p in BAGS))
        kinds = {p['model'] for p in BAGS}
        self.assertEqual(kinds, {k[1] for k in P.BAG_KINDS.values()})
        for p in BAGS:
            with self.subTest(p['id']):
                self.assertEqual((p['cat'], p['sub'], p['state']), ('other', 'bags', P.BASE))
                self.assertIn('_%s_' % BODY[p['who']], p['drawable'])
                self.assertTrue(p['drawable'].startswith(p['model'] + '_'))
                self.assertRegex(p['model'], r'^(beltattachmentfannypack|backpacktank)_')
                self.assertEqual(p['trunk'], p['model'].startswith('backpacktank'))   # the tanks get the trunk tip
                self.assertIn('bag', p['words'])
                for s in (p['name'], p['what'], *p['words']):
                    self.assertNotIn('—', s)
                if p['rgb']:
                    self.assertRegex(p['rgb'], r'^#[0-9a-f]{6}$')

    def test_waist_bags_are_no_longer_offered(self):
        # owner's PS5 test (8 Dec 2026): a waist bag added by a save edit doesn't appear in game, so none is offered
        for p in P.PIECES:
            self.assertFalse(p['model'].startswith('beltattachmentfannypack'), p['id'])
        self.assertFalse(any(k.startswith('waist_') for k in P.BAG_KINDS))
        for h in ('551843d6', 'ce34983d', 'f50ee0e8', '06d14b15', 'f51add9f'):   # old waist bag ids
            self.assertNotIn(h, items.TRY_ON)
            self.assertNotIn(h, P.BY_ID)
            self.assertIsNone(GN.label(h))
        # a save that already holds a removed waist bag still reads (the id is just an unknown garment now)
        save = T.save(jason={EMPTY: (((0x551843d6, BASE),), 0, 0)})
        self.assertTrue(X.read(save))

    def test_no_backpack_or_duffle_model(self):
        # the game has no item for its backpack, duffle, tote or military bag models (docs/outfit-notes.md "Bags")
        for p in BAGS:
            self.assertFalse(re.match(r'backpack(casual|hiking|sling|sports|drawstring)|bagduffle|strapduffle|bagclip|bagstrap',
                                      p['model']), p['id'])
        for h in ('d28a15ab', '1f0413a1'):                                   # the game's own tanks aren't try-on pieces
            self.assertNotIn(h, items.TRY_ON)

    def test_one_colour_name_per_family(self):
        by = {}
        for p in BAGS:
            by.setdefault(p['fam'], []).append(p['name'])
        for k, names in by.items():
            self.assertEqual(len(names), len(set(names)), k)

    def test_never_a_wardrobe_item_or_a_refused_piece(self):
        hides = {g for v in equip.HIDES.values() for g in v}
        for p in BAGS:
            i = int(p['id'], 16)
            with self.subTest(p['id']):
                self.assertNotIn(i, items.ITEMS)
                self.assertNotIn(p['id'], GW.GAME_ITEMS)
                self.assertNotIn(p['id'], GW.NOT_OFFERED)
                self.assertNotIn(i, garmentdrops.DROPPED)
                self.assertNotIn(i, hides)

    def test_internal_names(self):
        named = {p['id']: p['internal'] for p in BAGS if p['internal']}
        self.assertEqual(named, {'0d04898d': 'garment_backpacktank_mr1_001_002_001'})
        for h, n in named.items():
            self.assertEqual('%08x' % fl.joaat(n), h)
        self.assertEqual('%08x' % fl.joaat('garment_s01_backpacktank_mr1_000_001'), 'd28a15ab')
        self.assertEqual('%08x' % fl.joaat('garment_s01_backpacktank_fr1_000_001'), '1f0413a1')
        self.assertEqual('%08x' % fl.joaat('slotid_wardrobe_bag_02'), 'a1577178')   # the Parachute Bag's wardrobe slot

    def test_try_on_entries_carry_the_subcategory(self):
        for p in BAGS:
            self.assertEqual(items.TRY_ON[p['id']]['sub'], 'bags')
        self.assertNotIn('sub', items.TRY_ON['c98f25b5'])
        self.assertNotIn('sub', items.TRY_ON['408405aa'])
        self.assertEqual(items.catalog()['tryOn']['846ee34e']['sub'], 'bags')

    def test_names_families_notes(self):
        for p in BAGS:
            with self.subTest(p['id']):
                self.assertEqual(GN.label(p['id']), p['name'])
                self.assertEqual(F.family(p['id'])['key'], p['fam'])
                note = garments.info(p['id'])['note']
                self.assertIn('For looks only: it holds nothing', note)
                self.assertIn('may not stay on', note)
        # the tank colours join the game's own tank's family, first in it
        self.assertEqual(F.family('846ee34e')['items'][0], 'd28a15ab')
        self.assertEqual(F.family('99de687d')['items'][0], '1f0413a1')
        self.assertIn('4dae84cd', F.family('d28a15ab')['items'])
        self.assertEqual(GN.label('846ee34e'), 'Air tank backpack (green)')
        self.assertIn('Worn in the game by Chart Friend', garments.info('4dae84cd')['note'])
        self.assertNotIn('For looks only', garments.info('408405aa')['note'])      # a costume piece: no bag line

    def test_trunk_tip(self):
        # every bag offered now is an air tank, which gets the car-trunk tip (the waist bags that didn't are gone)
        for h in ('846ee34e', '0d04898d', '99de687d', 'd28a15ab', '1f0413a1'):
            self.assertTrue(O.trunk_piece(h), h)
        for p in BAGS:
            self.assertTrue(O.trunk_piece(p['id']), p['id'])


class Edit(unittest.TestCase):
    def test_bags_like_any_try_on_piece(self):
        b = T.save()
        for p in BAGS:
            kits = [[p['id'], '44e21c90']]
            with self.subTest(p['id']):
                got = lambda who, allow: X.check_pieces(b, edit(who, kits, allow))[who][EMPTY][p['id']]  # noqa: E731
                self.assertEqual(got(p['who'], None), ['unverified_garment'])
                self.assertEqual(got(p['who'], True), ['unwritten_garment'])
                self.assertEqual(got(OTHER[p['who']], True), ['not_compatible'])

    def test_written_with_the_allow_nothing_added_to_a_wardrobe(self):
        b = T.save()
        kits = [['4dae84cd', '44e21c90'], ['846ee34e', '44e21c90']]
        out, log = savedit.apply(b, {'outfitEditor': edit('jason', kits, True)})
        c = next(c for c in X.read(out)['characters'] if c['key'] == 'jason')
        got = next(s for s in c['slots'] if s['slot'] == EMPTY)['kits']
        self.assertEqual([k['id'] for k in got], ['4dae84cd', '846ee34e'])
        self.assertFalse([x for x in log if x.get('what') == 'items'])

    def test_the_games_own_tank_is_evidence(self):
        # every game-written save holds each character's tank in the game's two dive slots: the editor accepts it for
        # that character; a piece outside a whole game outfit and not owned still needs the outfit's allow
        b = game_save()
        for who in ('jason', 'lucia'):
            kits = [['%08x' % TANK[who], '44e21c90']]
            with self.subTest(who):
                got = lambda allow: X.check_pieces(b, edit(who, kits, allow))[who][EMPTY]['%08x' % TANK[who]]  # noqa: E731
                self.assertEqual(got(None), ['unowned_garment'])
                self.assertEqual(got(True), ['unwritten_garment'])
        # the bundled Diver outfits (the mega save's, game-written) hold them too, so any save accepts them the same way
        import outfitdata as D
        self.assertTrue(any(o['name'] == 'Diver' and 'd28a15ab' in dict(o['kits']) for o in D.OUTFITS if o['who'] == 'jason'))
        self.assertTrue(any(o['name'] == 'Diver' and '1f0413a1' in dict(o['kits']) for o in D.OUTFITS if o['who'] == 'lucia'))
        self.assertEqual(X.check_pieces(T.save(), edit('jason', [['d28a15ab', '44e21c90']]))['jason'][EMPTY]['d28a15ab'],
                         ['unowned_garment'])


class Gloves(unittest.TestCase):
    def test_the_bags_category_holds_only_gloves(self):
        bags = [e for e in IC.ITEMS if e.get('cat') == 'bags']
        self.assertGreaterEqual(len(bags), 3)
        for e in bags:
            with self.subTest(e['id']):
                self.assertEqual(e['s'], GLOVES_SLOT)
                self.assertEqual(e['k'], 'clothing')
        self.assertEqual('%08x' % fl.joaat('slotid_wardrobe_gloves'), GLOVES_SLOT)

    def test_the_search_says_glove(self):
        src = APP[APP.index('const GG3_CAT_WORD = '):]
        words = dict(re.findall(r"(\w+): '([^']+)'", src[:src.index('};')]))
        self.assertEqual(words['bags'], 'glove')
        self.assertIn("const GG3_CAT_LABEL = {bags: 'Gloves'};", APP)
        self.assertIn('T(GG3_CAT_LABEL[e.cat] || WD_CATS.find(', APP)


class Page(unittest.TestCase):
    def test_bags_under_other_bags(self):
        self.assertIn("if (t) return {top: t.cat || 'full', sub: t.sub || 'more', type: 'costume', npc: true};", APP)
        self.assertIn("['bags', 'Bags', /bag|backpack|purse|satchel/]", APP)               # the game's tanks, by type word

    def test_the_line(self):
        self.assertIn("const BAG_LINE = '%s';" % BAG_LINE, APP)
        self.assertIn("const isBag = (who, id) => w3eCatOf(who, id).sub === 'bags';", APP)
        self.assertIn("${isBag(who, r.id) ? `<span class=\"w3e-lsub\">${esc(T(BAG_LINE))}</span>` : ''}", APP)
        self.assertIn("(tr.sub === 'bags' ? ' ' + T(BAG_LINE) : '')", APP)
        self.assertNotIn('—', BAG_LINE)

    def test_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for lang, d in LANGS.items():
            with self.subTest(lang):
                self.assertTrue(d.get(BAG_LINE), 'missing')
                self.assertNotIn('—', d[BAG_LINE])
                self.assertTrue(d.get('Gloves'))
                self.assertTrue(d.get('Bags'))


if __name__ == '__main__':
    unittest.main()
