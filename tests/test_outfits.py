"""outfits (the Wardrobe's Saved outfits): the bundled saved outfits copied into empty outfit slots, on a small synthetic
save shaped as the game writes PlayerSavedOutfits and the two characters' inventories (nothing here comes from a real
save; the outfits are outfitdata's): each outfit into the first empty outfit slot in the save's order with only the
record's key changed, never more than 10 filled (the game lists 10), never twice, the player's own outfit left alone,
the catalogue garments a character lacks added through the Wardrobe's add path first, nothing else touched, the same
edit again changing nothing, and the refusals. The nine PS5-tested 'leonida' outfits and placing outfits are in test_outfits_place.py."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import os
import unittest

import synth
import compendium
import copyedits
import featurelib as fl
import guns
import items
import money as M
import outfitdata as D
import outfits as O
import savedit

J = M.joaat
HIGH = 0x5eed0002                                                  # the console's high 32 bits
SP = (HIGH << 32) | 1
WEAR = '$0x9dac6294'
OUTFIT = 0xcbe62f7c                                                # the game's "Outfit" label, as it names a player's own
OWN = ['49b92d9f', 'ae5dbc02']                                     # two catalogue garments of Lucia's (her own outfit's)
EMPTY_REST = {'$0x6a7e136d': {'$data': '0x9d26590d'}, '$0x8272bc03': {'$data': '0x9d26590d'}, '$0x5e8a4ee1': [],
              '$0x65be54f8': True, '$0x80f2b967': [], '$0xcabbe057': [], '$0x86a96822': {}, '$0xfb82c1d0': 1, '$0x3d5b2169': {}}


def col(kind, vals):
    return {'$content': kind, '$data': vals} if vals else {'$content': kind}


def signed(g):
    return g - (1 << 64) if g >= 1 << 63 else g


def inventory(who, owned=()):
    """One character's inventory: sp_player, the character's row (list 5), its weapon container, the wardrobe container
    and one wardrobe-list row under it per owned garment (8 hex digits, catalogue items or the shop's vest)."""
    n = 0 if who == 'lucia' else 1
    root, base = (HIGH << 32) | (10 + n), 100 + 50 * n
    wardrobe = (HIGH << 32) | (base + 2)
    parents = [SP, root] + ([wardrobe] if owned else [])
    main = [(SP, 0, J('sp_player'), J('slotid_none'), 1), ((HIGH << 32) | base, 1, J('weapon_container'), J('slotid_weapon_container'), 1),
            (wardrobe, 1, J('wardrobe'), J('slotid_wardrobe'), 1)]
    # a garment the catalogue doesn't offer is the shop's Body Armor vest (outfits.OWNED_ONLY), at the vest's wardrobe slot
    wear = [((HIGH << 32) | (base + 10 + k), 2, int(g, 16),
             int(items.ITEMS[int(g, 16)]['s'], 16) if int(g, 16) in items.ITEMS else items.VEST_WORN_SLOT, 1) for k, g in enumerate(owned)]
    chars = [(root, 0, J('character'), J('slotid_character_%d' % n), 1)]

    def lst(rows, extra=()):
        out = {M.K_GUID: col('int64_array', [signed(r[0]) for r in rows]), M.K_PARENT: col('int_array', [r[1] for r in rows]),
               M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
               M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)}
        for k in extra:
            out[k] = col('int_array', [0] * len(rows)) if k not in guns.BOOL_COLUMNS else [False] * len(rows)
        return out
    entries = [(k << 4) | 1 for k in range(len(main))] + [(k << 4) | 4 for k in range(len(wear))] + [5]
    return {guns.K_INV_ID: guns.INVENTORY_ID[who] - (1 << 32), M.K_MAIN: lst(main), M.K_SUBLISTS[0]: lst([]),
            M.K_SUBLISTS[1]: lst([], guns.WEAPON_COLUMNS[6:]), M.K_SUBLISTS[2]: lst(wear, (WEAR,)), M.K_SUBLISTS[3]: lst(chars),
            M.K_ITEMS: col('int_array', entries), M.K_PARENTS: col('int64_array', [signed(p) for p in parents]), guns.K_HISTORY: []}


def record(slot, kits=(), label=0, flag=0):
    return {'$key': '0x%08x' % slot, '$0xfb5bb20d': [{'$0x65121749': {'$data': '0x%08x' % g}, '$0x3eaddcd7': {'$data': '0x%08x' % s}}
                                                    for g, s in kits],
            '$0x890aca98': [], '$0xce95106e': {'$data': '0x%08x' % label}, '$0xd690d968': flag}


def appearance(lucia=None, jason=None, entries=None):
    """PlayerAppearance: both characters' 31 records, empty but for {slot: (kits, label, flag)}; a game slot holds a kit."""
    def entry(h, over):
        recs = []
        for slot in O.SLOTS:
            kits, label, flag = (over or {}).get(slot, (((0x239be3cc, 0x44e21c90),) if slot == 0x1116fccb else (), 0, 0))
            recs.append(record(slot, kits, label, flag))
        return {'$key': '0x%08x' % h, '$0x05d6ce7c': recs, **EMPTY_REST}
    ents = entries if entries is not None else [entry(0x072b3ff4, jason), entry(0xd058819f, lucia)]
    return synth.code_section(O.SEC, {'$0x32fe6867': ents})


def save(lucia=None, jason=None, lucia_owned=(), jason_owned=(), app=None):
    """The container: the inventories, stats (an int64 row too, as copy-edits' money.scan reads that group), the compendium
    (its weapons list, empty: items.apply looks there for the guns it adds) and PlayerAppearance."""
    invs = [inventory('lucia', lucia_owned), inventory('jason', jason_owned)]
    inv_txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    stats = synth.stats_section([('int32', 'numused', 'adrenaline', 'story000', 4), ('int64', 'spent', 'clothes', 'story000', 5)])
    comp = synth.code_section(compendium.SEC, {compendium.K_LIST: [{compendium.K_TYPE: compendium.T_WEAPONS,
                                                                    compendium.K_NAMES: {'$content': 'int_array'},
                                                                    compendium.K_FLAGS: {'$content': 'int_array'}}]})
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, stats), (compendium.SEC, comp),
                            (O.SEC, app if app is not None else appearance(lucia, jason))])


def own_outfit():
    """Lucia's own outfit, as the game writes one she saves: in slot e251a9c6, named "Outfit"."""
    return {0xe251a9c6: ([(int(g, 16), 0x44e21c90) for g in OWN], OUTFIT, 0)}


def full_outfits():
    """Lucia's 11 outfit slots each holding an outfit of her own ("Outfit", two garments, a different second one each)."""
    full = {s: ([(int(OWN[0], 16), 0x44e21c90), (0x1000 + k, 0x44e21c90)], OUTFIT, 0) for k, s in enumerate(sorted(O.OUTFIT_SLOTS))}
    full.update(own_outfit())
    return full


def by(who, name):
    """The first of a character's outfits with that game name (the bundled one, where a 'leonida' one shares it)."""
    return next(o for o in D.OUTFITS if o['who'] == who and o['name'] == name)


def expected_fill(b, who, ids):
    """Where an add of `ids` (in outfitdata's order) should go in save b: in turn into the empty listed outfit slots in
    the save's order (never a1205245, which the game doesn't list), while fewer than 10 outfit slots are filled.
    -> [(id, slot int)]."""
    t = fl.Save(b).text(O.SEC)
    recs = O._slots(t, O._layout(t)[who])
    filled = sum(1 for s in O.OUTFIT_ORDER if recs[s] != O.empty_text(s))
    free = [s for s in O.OUTFIT_ORDER if recs[s] == O.empty_text(s) and s != 0xa1205245]
    room = max(0, 10 - filled)
    return list(zip(ids, free[:room]))


def chars(b):
    return {c['key']: c for c in O.read(b)['characters']}


def code(fn):
    """The refusal's code, or None when fn wasn't refused."""
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


class Data(unittest.TestCase):
    def test_outfits(self):
        self.assertEqual(len(D.SLOTS), 31)
        self.assertEqual(sorted(D.SLOTS), list(D.SLOTS))
        self.assertTrue(set(D.OUTFIT_SLOTS) <= set(D.SLOTS) and len(D.OUTFIT_SLOTS) == 11)
        named = [o for o in D.OUTFITS if o['src'] in ('both', 'mega')]
        modded = [o for o in D.OUTFITS if o['src'] == 'modded']
        for who, n, both in (('lucia', 10, 8), ('jason', 11, 9)):        # Lucia's "Officer XXX" taken out in 1.48.0
            mine = [o for o in named if o['who'] == who]
            self.assertEqual(len(mine), n)
            self.assertEqual(sorted(o['slot'] for o in mine), sorted(set(D.OUTFIT_SLOTS) - ({'ca6379ea'} if who == 'lucia' else set())))
            self.assertEqual(sum(o['src'] == 'both' for o in mine), both)
        self.assertNotIn('Officer XXX', {o['name'] for o in D.OUTFITS if o['who'] == 'lucia'})
        self.assertIn('Officer XXX', {o['name'] for o in D.OUTFITS if o['who'] == 'jason'})
        # six of Lucia's bundled outfits and the three bundled Nudists confirmed on a PS5 in 1.48.0; no other bundled one
        # but Lucia's bunny pyjamas (5 Dec 2026) and her two Chapter 1 blue crop top outfits (6 Dec 2026), built from the
        # game's own outfit data (src 'game'), confirmed on a PS5
        game_tested = ['l-bunny-pyjamas-game', 'l-ch1-blue-crop-jeans-game', 'l-ch1-blue-crop-shorts-game']
        self.assertEqual(sorted(o['id'] for o in D.OUTFITS if o.get('tested')),
                         sorted(['j-e251a9c6', 'l-563e915a', 'l-6d89bedc', 'l-880274e1', 'l-9c0b9d3b', 'l-9dc7a0b3', 'l-a1205245',
                                 'l-e251a9c6', 'l-fd375f91'] + game_tested))
        self.assertTrue(all(o['src'] in ('both', 'mega') or o['id'] in game_tested for o in D.OUTFITS if o.get('tested')))
        # notes: short English phrases for the cards, no em dash, each a non-empty list (the story outfits' in GameOutfits)
        noted = {o['id']: o['notes'] for o in D.OUTFITS if 'notes' in o and not o.get('story')}
        self.assertEqual(len(noted), 17)   # 1.52.0: + the two Chapter 1 blue crop top outfits
        for oid, notes in noted.items():
            self.assertTrue(notes and all(isinstance(n, str) and n and n == n.strip() and '\u2014' not in n for n in notes), oid)
        self.assertEqual(noted['l-fd375f91-ps5'], ['Goggles are saveable', 'Permanent gloves', 'Permanent boots', 'Armour is under Equipment'])
        # 1.49.0: three of Lucia's 'leonida' outfits, confirmed on the owner's PS5 on 4 Dec 2026
        self.assertEqual(noted['l-cooties-ps5'], ['Fishnet leggings'])
        self.assertEqual(noted['l-ca6379ea-ps5'], ['Permanent gloves', 'Combat belt', 'Utility trousers (black)'])
        self.assertEqual(noted['l-e251a9c6-ps5'], ['Skull bandana', 'Permanent gloves', 'Wear it from a car trunk to keep the bandana'])
        for code in ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr'):   # every note translated
            tr = json.loads((pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for oid, notes in noted.items():
                for n in notes:
                    self.assertTrue(tr.get(n), (code, oid, n))
        nudist = 'Undresses the character; the game may put underwear back after a load or cutscene.'
        self.assertEqual(sorted(o['id'] for o in D.OUTFITS if o['name'] == 'Nudist' and o.get('notes') == [nudist] and o.get('tested')),
                         ['j-e251a9c6', 'l-e251a9c6', 'l-fd375f91'])
        # the three community 'modded' outfits: the generic "Outfit" label (no readable name), every garment a
        # catalogue item for that character, each in a slot a bundled outfit already fills
        self.assertEqual(sorted((o['who'], o['slot']) for o in modded),
                         [('jason', 'e251a9c6'), ('jason', 'fd375f91'), ('lucia', 'e251a9c6')])
        for o in modded:
            self.assertIsNone(o['name'])
            self.assertEqual(int(o['label'], 16), OUTFIT)
            self.assertIn(o['slot'], D.OUTFIT_SLOTS)
            self.assertTrue(o['kits'] and all(O._catalog(g, o['who']) for g, _ in o['kits']))
        self.assertEqual(len({o['id'] for o in D.OUTFITS}), len(D.OUTFITS))              # ids unique though slots repeat
        for who in ('lucia', 'jason'):                                                    # no two outfits hold the same record
            self.assertEqual(len({O._body(O.outfit_text(o)) for o in D.OUTFITS if o['who'] == who}), len(O.ORDER[who]))
        for o in D.OUTFITS:
            self.assertTrue(o['kits'])
            self.assertIn(o['src'], ('both', 'mega', 'modded', 'leonida', 'game'))
            self.assertEqual(bool(o['name']), o['src'] != 'modded' and o['label'] != 'cbe62f7c')   # named unless 'modded' or a story look's "Outfit"
            if int(o['label'], 16) == OUTFIT:                                             # only 'modded' and story looks use the generic label
                self.assertTrue(o['src'] == 'modded' or o.get('story'), o['id'])
            self.assertEqual(O._body(O.outfit_text(o, 0x563e915a)), O._body(O.outfit_text(o)))   # another slot: only the key
            self.assertTrue(O.RECORD.fullmatch(O.outfit_text(o)))
            self.assertEqual(json.loads(O.outfit_text(o)), record(int(o['slot'], 16), [(int(g, 16), int(s, 16)) for g, s in o['kits']],
                                                                 int(o['label'], 16), o['flag']))
        for g, n in D.NAMES.items():
            self.assertEqual('%08x' % J(n), g)

    def test_every_label_is_one_the_game_shows(self):
        """PS5, 4 Dec 2026: Waitress's label (8c247d46, from a mission's own text table) showed a blank name. Every
        outfit here but the generic 'modded' ones carries a mission title (OWNER_LABELS) or a label from a shared text
        table (SHOWN_LABELS), under its name."""
        import gamelabels
        for o in D.OUTFITS:
            if o['src'] == 'modded' or (o.get('story') and o['label'] == 'cbe62f7c'):   # the game's own "Outfit"
                continue
            title = gamelabels.OWNER_LABELS.get(int(o['label'], 16))
            shown = D.SHOWN_LABELS.get(o['label'])
            self.assertTrue(title or shown, (o['id'], o['label']))
            self.assertEqual(o['name'], title or shown[0], o['id'])
            self.assertIn(shown[1] if shown else 'title', ('C0898', 'C0919', 'S0593', 'C1092', 'title'))
        waitress = next(o for o in D.OUTFITS if o['id'] == 'l-a1205245')
        self.assertIn("bunny_pyjamas: '(bunny pyjamas)'", (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8'))
        self.assertEqual((waitress['label'], waitress['name'], waitress['variant'], waitress['sourceLabel']),
                         ('%08x' % J('int_priso'), 'Coming Home', 'waitress', '8c247d46'))
        self.assertNotIn('8c247d46', {o['label'] for o in D.OUTFITS})
        js = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("waitress: '(waitress)'", js)


class Read(unittest.TestCase):
    def test_states(self):
        b = save(lucia=own_outfit(), lucia_owned=OWN)
        c = chars(b)
        # 'free' is the room under the game's 10 and 'empty' the listed slots empty (a1205245, which the game doesn't list,
        # left out): Lucia's 9 of the 10 listed (her own outfit fills one), Jason's 10
        self.assertEqual((c['lucia']['free'], c['lucia']['empty'], c['lucia']['inUse'], c['lucia']['over']), (9, 9, 1, False))
        self.assertEqual((c['jason']['free'], c['jason']['empty'], c['jason']['inUse'], c['jason']['over']), (10, 10, 0, False))
        self.assertEqual(O.read(b)['limit'], 10)
        ls = c['lucia']['outfitSlots']                                           # the 11 outfit slots, for the clear/replace controls
        self.assertEqual([s['slot'] for s in ls], sorted('%08x' % s for s in O.OUTFIT_SLOTS))
        self.assertEqual([(s['empty'], s['has']) for s in ls if not s['empty']], [(False, None)])   # only e251a9c6, her own outfit
        self.assertEqual(next(s for s in ls if s['slot'] == 'e251a9c6'), {'slot': 'e251a9c6', 'empty': False, 'has': None, 'listed': True,
                                                                         'leftover': False, 'worn': False, 'unknown': False, 'pieces': 2, 'number': 9, 'label': 'cbe62f7c',
                                                                         'labelName': 'Outfit', 'flag': 0, 'photoLocked': False, 'trunkPieces': [],
                                                                         'kits': [{'id': g, 'state': '44e21c90'} for g in OWN]})
        self.assertEqual([s['slot'] for s in ls if not s['listed']], ['a1205245'])  # the one the game's wardrobe doesn't list
        self.assertTrue(all(s['empty'] and s['has'] is None for s in c['jason']['outfitSlots']))     # Jason's are all empty
        states = {o['id']: o['state'] for o in c['lucia']['outfits']}
        # e251a9c6 holds her own outfit, but ten outfit slots are empty: every outfit can go into one of them
        self.assertEqual(states['l-e251a9c6'], 'add')
        self.assertTrue(all(st == 'add' for st in states.values()))
        self.assertEqual(sum(1 for o in c['lucia']['outfits'] if not o.get('story')), 32)
        self.assertTrue(all(o['at'] is None for o in c['lucia']['outfits']))
        self.assertTrue(all(o['state'] == 'add' for o in c['jason']['outfits']))
        self.assertEqual([o['number'] for o in c['jason']['outfits'] if not o.get('story')], list(range(1, 21)))   # 11 + 2 'modded' + 7 'leonida'
        self.assertEqual([o['number'] for o in c['lucia']['outfits'] if not o.get('story')], list(range(1, 33)))   # 1.50.0: + the bunny pyjamas ('game'); 1.52.0: + 2 Chapter 1
        modded = [o for o in c['jason']['outfits'] if o['src'] == 'modded']       # shown as "Outfit N" (no name)
        self.assertEqual([(o['number'], o['name']) for o in modded], [(12, None), (13, None)])
        self.assertTrue(all(g['catalog'] for o in modded for g in o['garments']))
        self.assertIsNone(c['lucia']['problem'])
        self.assertFalse(any(o['name'] == 'Officer XXX' for o in c['lucia']['outfits']))
        officer = next(o for o in c['jason']['outfits'] if o['name'] == 'Officer XXX')
        self.assertEqual((officer['tested'], officer['notes']), (False, []))
        diver = next(o for o in c['lucia']['outfits'] if o['name'] == 'Diver')     # tested on PS5 in 1.48.0, with notes
        self.assertEqual((diver['src'], diver['tested']), ('mega', True))
        self.assertEqual(diver['notes'], ['Permanent flippers', 'Wear it from a car trunk to keep the goggles and tank'])
        self.assertTrue(all(o['tested'] for o in c['lucia']['outfits'] if o['src'] == 'leonida'))
        diver = next(o for o in c['jason']['outfits'] if o['name'] == 'Diver')
        self.assertEqual([g['n'] for g in diver['garments'] if g['n']][:3],       # the watch named in 1.49.0
                         ['garment_s01_backpacktank_mr1_000_001', 'garment_s01_watchsports_mr1_000_001_003',
                          'garment_s01_gilettactical_mr1_000_001'])
        self.assertEqual(c['lucia']['items'], 3 + 2 + 1)                            # 3 main rows, 2 wardrobe rows, the character
        self.assertEqual(O.read(b)['risk'], 'experimental')

    def test_eleven_filled(self):
        """A save with all 11 outfit slots in use (the game lists 10): no room, and 'over' so the page warns."""
        c = chars(save(lucia=full_outfits(), lucia_owned=OWN))['lucia']
        self.assertEqual((c['free'], c['empty'], c['inUse'], c['over']), (0, 0, 11, True))
        self.assertTrue(all(o['state'] == 'slot_in_use' for o in c['outfits']))
        ten = {s: r for s, r in full_outfits().items() if s != 0xfefd631d}
        c = chars(save(lucia=ten, lucia_owned=OWN))['lucia']                    # 10 in use and one empty: no room either
        self.assertEqual((c['free'], c['empty'], c['inUse'], c['over']), (0, 1, 10, False))
        self.assertTrue(all(o['state'] == 'slot_in_use' for o in c['outfits']))

    def test_layout_problem(self):
        bad = save(app=appearance(lucia={0x563e915a: ([(1, 2)], OUTFIT, 0)}, jason={0x1116fccb: ([(1, 2)], OUTFIT, 0)}))   # a game slot named
        c = chars(bad)
        self.assertEqual(c['lucia']['problem'], 'outfits_layout')
        self.assertTrue(all(o['state'] is None for o in c['lucia']['outfits']))
        self.assertIsNone(c['lucia']['outfitSlots'])                             # unreadable: no per-slot occupancy
        self.assertIn('game slot 1116fccb is named', c['lucia']['problemDetail'])   # says why, not just "no"
        self.assertIsNone(chars(save())['lucia']['problemDetail'])
        # an outfit slot holding unnamed garments is that slot's problem only (UNKNOWN SLOTS, test_outfits_unknown_slot.py)
        odd = chars(save(app=appearance(lucia={0x563e915a: ([(1, 2)], 0, 0)})))['lucia']
        self.assertIsNone(odd['problem'])
        self.assertEqual(odd['unknownSlots'], [{'slot': '563e915a', 'number': O.OUTFIT_ORDER.index(0x563e915a) + 1, 'pieces': 1}])

    def test_layout_problem_says_which_check_failed(self):
        def detail(b):
            try:
                O._layout(fl.Save(b).text(O.SEC))
            except fl.FeatureError as e:
                return e.detail
        s = fl.Save(save())
        s.set_text(O.SEC, synth.code_section(O.SEC, {}))                          # a save before the outfits exist
        self.assertIn('no saved-outfit data', detail(s.build()))
        one = save(app=appearance())
        t = fl.Save(one).text(O.SEC)
        s = fl.Save(one)
        s.set_text(O.SEC, t.replace(b'"$0x5e8a4ee1"', b'"$0x5e8a4ee2"', 1))      # an unknown key in an entry
        self.assertIn('the entry has keys', detail(s.build()))

    def test_accepts_a_flag_other_than_0_or_1(self):
        # GTA VI writes outfit flags other than 0 or 1 (8 seen in a real save); a named outfit slot that carries one must
        # still read, not be rejected as an unknown layout
        ok = save(app=appearance(jason={0x563e915a: ([(0x239be3cc, 0x44e21c90)], 0xcbe62f7c, 8)}))
        c = chars(ok)
        self.assertIsNone(c['jason']['problem'])
        self.assertIsNotNone(c['jason']['outfitSlots'])


class Apply(unittest.TestCase):
    def setUp(self):
        self.b = save(lucia=own_outfit(), lucia_owned=OWN)

    def test_all(self):
        out, log = savedit.apply(self.b, {'outfits': {'lucia': 'all', 'jason': 'all'}})
        c = chars(out)
        # the outfits fill the empty listed slots from the first in the save's order, in outfitdata's order, until 10 are
        # filled: Jason's first ten (a1205245, the slot the game doesn't list, stays empty), and nine of Lucia's (her own
        # outfit is the tenth)
        fill = {who: expected_fill(self.b, who, O.ORDER[who]) for who in ('lucia', 'jason')}
        self.assertEqual([len(fill['lucia']), len(fill['jason'])], [9, 10])
        self.assertEqual([s for _, s in fill['jason']], list(O.LISTED))
        self.assertNotIn(0xa1205245, list(O.LISTED))
        self.assertEqual(dict(fill['lucia'])['l-e251a9c6'], 0xfd375f91)          # her Nudist: the eighth listed slot left, not its own
        self.assertEqual([o['id'] for o in c['jason']['outfits'] if o['state'] == 'has'], O.ORDER['jason'][:10])
        self.assertEqual([o['id'] for o in c['lucia']['outfits'] if o['state'] == 'has'], O.ORDER['lucia'][:9])
        self.assertTrue(all(o['state'] == 'slot_in_use' for who in ('lucia', 'jason') for o in c[who]['outfits'] if o['state'] != 'has'))
        self.assertEqual([(c[w]['free'], c[w]['empty'], c[w]['inUse']) for w in ('lucia', 'jason')], [(0, 0, 10), (0, 0, 10)])
        self.assertTrue(all(s['empty'] == (s['slot'] == 'a1205245') for w in ('lucia', 'jason') for s in c[w]['outfitSlots']))
        # Lucia's own outfit as it was, every record but the chosen ones' as it was, the rest of the section byte for byte
        t0, t1 = fl.Save(self.b).text(O.SEC), fl.Save(out).text(O.SEC)
        want = t0
        spans = O._layout(t0)
        for a, z, new in sorted(((spans[who][slot] + (O.outfit_text(O.BY_ID[i], slot),)) for who in fill for i, slot in fill[who]),
                                key=lambda x: -x[0]):
            want = want[:a] + new + want[z:]
        self.assertEqual(t1, want)
        # the catalogue garments each lacked, now in the wardrobe; the others aren't items and aren't added
        need = {who: {g for i, _ in fill[who] for g, _ in O.BY_ID[i]['kits'] if O._catalog(g, who)} - set(OWN if who == 'lucia' else ())
                for who in ('lucia', 'jason')}
        have = {c2['key']: set(c2['have']) for c2 in items.read(out)['characters']}
        for who in ('lucia', 'jason'):
            self.assertTrue(need[who] and need[who] <= have[who], who)
            self.assertEqual(have[who] - need[who] - set(OWN if who == 'lucia' else ()), set())
        self.assertEqual([(x['what'], x['label'], x['to']) for x in log],
                         [('items', 'Items added for saved outfits (Lucia)', len(need['lucia'])),
                          ('items', 'Items added for saved outfits (Jason)', len(need['jason'])),
                          ('outfits', 'Saved outfits added (Lucia)', 9), ('outfits', 'Saved outfits added (Jason)', 10)])
        lo = log[2]
        self.assertEqual((lo['itemsAdded'], lo['character'], len(lo['outfits']), lo['bytes']), (len(need['lucia']), 'lucia', 9, len(t1) - len(t0)))
        self.assertEqual(lo['slots'], ['%08x' % s for _, s in fill['lucia']])
        s0, s1 = synth.sections(self.b), synth.sections(out)
        self.assertEqual(s0[M.SEC_STAT], s1[M.SEC_STAT])                        # no stat changes
        again, log2 = savedit.apply(out, {'outfits': {'lucia': 'all', 'jason': 'all'}})
        self.assertEqual((again, log2), (out, []))                              # the same edit again changes nothing
        self.assertEqual(savedit.apply(self.b, {'outfits': {'lucia': 'all', 'jason': 'all'}})[0], out)

    def test_modded(self):
        """The three community 'modded' outfits go into the first empty slot; 'add all' from empty fills 10 slots with the
        bundled outfits, which come first in outfitdata's order, and leaves no room for the modded ones."""
        b = save()                                                              # every outfit slot empty
        jm = O.BY_ID['j-e251a9c6-m']
        self.assertEqual((jm['who'], jm['slot'], jm['name'], jm['src']), ('jason', 'e251a9c6', None, 'modded'))
        self.assertTrue(all(O._catalog(g, 'jason') for g, _ in jm['kits']))      # every garment a catalogue item
        out, log = O.apply(b, {'jason': [jm['id']]})
        c = chars(out)
        self.assertEqual(next(o for o in c['jason']['outfits'] if o['id'] == 'j-e251a9c6-m')['state'], 'has')
        t = fl.Save(out).text(O.SEC)
        a, z = O._layout(t)['jason'][0x563e915a]                                # the first outfit slot in the save's order
        self.assertEqual(t[a:z], O.outfit_text(jm, 0x563e915a))                 # the source record with that slot's key
        self.assertEqual([x['outfits'] for x in log if x['what'] == 'outfits'], [['j-e251a9c6-m']])
        self.assertEqual(O.apply(out, {'jason': [jm['id']]}), (out, []))        # the same edit again changes nothing
        out3 = O.apply(out, {'jason': 'all'})[0]                                # 'add all' fills nine more, leaves this one
        c3 = chars(out3)
        self.assertEqual(next(o for o in c3['jason']['outfits'] if o['id'] == 'j-e251a9c6-m')['state'], 'has')
        self.assertEqual((c3['jason']['free'], c3['jason']['inUse']), (0, 10))
        # 'add all' from empty: the bundled Nudist is among the first ten, the modded one is skipped, no double-write
        out2, _ = O.apply(b, {'jason': 'all'})
        c2 = chars(out2)
        self.assertEqual(next(o for o in c2['jason']['outfits'] if o['id'] == 'j-e251a9c6')['state'], 'has')
        self.assertEqual(next(o for o in c2['jason']['outfits'] if o['id'] == 'j-e251a9c6-m')['state'], 'slot_in_use')
        self.assertEqual((c2['jason']['free'], c2['jason']['inUse']), (0, 10))

    def test_some(self):
        dirt, nudist = by('jason', 'Dirt Bike'), by('lucia', 'Nudist')            # her first Nudist: its slot holds her outfit
        out, log = O.apply(self.b, {'jason': [dirt['id']], 'lucia': [nudist['id']]})
        self.assertEqual([x['label'] for x in log], ['Saved outfits added (Lucia)', 'Saved outfits added (Jason)'])
        self.assertEqual(log[0]['slots'], ['563e915a'])                          # the first empty outfit slot, not her own
        c = chars(out)
        self.assertEqual([o['name'] for o in c['jason']['outfits'] if o['state'] == 'has'], ['Dirt Bike'])
        n = next(o for o in c['lucia']['outfits'] if o['id'] == nudist['id'])
        self.assertEqual((n['state'], n['at']), ('has', '563e915a'))
        t0, t = fl.Save(self.b).text(O.SEC), fl.Save(out).text(O.SEC)
        a, z = O._layout(t)['lucia'][0x563e915a]
        self.assertEqual(t[a:z], O.outfit_text(nudist, 0x563e915a))              # the source record with that slot's key
        a, z = O._layout(t)['lucia'][0xe251a9c6]
        self.assertEqual(t[a:z], t0[slice(*O._layout(t0)['lucia'][0xe251a9c6])])   # her own outfit as it was
        self.assertEqual(synth.sections(out)[M.SEC_INV], synth.sections(self.b)[M.SEC_INV])   # no garment it can own: no item
        self.assertEqual(O.apply(out, {'lucia': [nudist['id']]}), (out, []))     # in the save already: written nowhere else
        self.assertEqual(O.apply(self.b, {'lucia': [], 'jason': []}), (self.b, []))
        self.assertEqual(O.apply(self.b, {}), (self.b, []))

    def test_owned_already(self):
        """Every catalogue garment owned: no inventory change at all."""
        jumpsuit = by('lucia', 'Jumpsuit')
        cat = [g for g, _ in jumpsuit['kits'] if O._catalog(g, 'lucia')]
        self.assertTrue(cat)
        b = save(lucia_owned=cat)
        out, log = O.apply(b, {'lucia': [jumpsuit['id']]})
        self.assertEqual([x['what'] for x in log], ['outfits'])
        self.assertEqual(synth.sections(out)[M.SEC_INV], synth.sections(b)[M.SEC_INV])

    def test_inventory(self):
        """A broken inventory refuses outfits whose garments it must add, and doesn't matter to the others."""
        s = fl.Save(self.b)
        t = s.text(M.SEC_INV)
        i = t.index(b'"$data":[1,', t.index(b'"%s":' % M.K_ITEMS.encode()))   # Lucia's first Items entry, now a row that doesn't exist
        s.set_text(M.SEC_INV, t[:i] + b'"$data":[513,' + t[i + len(b'"$data":[1,'):])
        broken = s.build()
        self.assertEqual(code(lambda: O.apply(broken, {'lucia': [by('lucia', 'Jumpsuit')['id']]})), 'inventory_damaged')
        out, log = O.apply(broken, {'lucia': [by('lucia', 'Police')['id']]})          # costume pieces only
        self.assertEqual(log[0]['label'], 'Saved outfits added (Lucia)')
        self.assertEqual(chars(broken)['lucia']['itemsProblem'], 'inventory_damaged')

    def test_item_limit(self):
        saved = items.ITEM_MAX, items.ITEM_HEADROOM
        try:
            items.ITEM_MAX, items.ITEM_HEADROOM = chars(self.b)['jason']['items'], 0   # Jason's inventory full: room for no new row
            self.assertEqual(code(lambda: O.apply(self.b, {'jason': [by('jason', 'Diver')['id']]})), 'item_limit')
            self.assertEqual(O.apply(self.b, {'jason': [by('jason', 'SWAT')['id']]})[1][0]['to'], 1)   # nothing to own: fits
        finally:
            items.ITEM_MAX, items.ITEM_HEADROOM = saved

    def test_refusals(self):
        b = self.b
        for bad in ({'lucia': 'some'}, {'lucia': [11]}, {'franklin': 'all'}, ['lucia'], {'lucia': {'a': 1}}, 'all'):
            self.assertEqual(code(lambda: O.apply(b, bad)), 'bad_request', bad)
        self.assertEqual(code(lambda: O.apply(b, {'lucia': [by('jason', 'SWAT')['id']]})), 'not_offered')
        self.assertEqual(code(lambda: O.apply(b, {'jason': ['j-00000000']})), 'not_offered')
        with self.assertRaises(savedit.SaveError):
            savedit.apply(b, {'outfits': {'lucia': ['x']}})

    def test_layouts(self):
        """Anything laid out otherwise is refused with nothing written."""
        def entry(h, recs, **change):
            e = {'$key': '0x%08x' % h, '$0x05d6ce7c': recs, **EMPTY_REST}
            for k, v in change.items():
                if v is None:
                    del e[k]
                else:
                    e[k] = v
            return e
        def recs(over=None):
            return [record(s, *(over or {}).get(s, ((), 0, 0))) for s in O.SLOTS]
        J_, L_ = 0x072b3ff4, 0xd058819f
        cases = {
            'swapped entries': [entry(L_, recs()), entry(J_, recs())],
            'one entry': [entry(J_, recs())],
            'a key missing': [entry(J_, recs(), **{'$0x3d5b2169': None}), entry(L_, recs())],
            '30 records': [entry(J_, recs()[:30]), entry(L_, recs())],
            'records out of order': [entry(J_, recs()[1:] + recs()[:1]), entry(L_, recs())],
            'a game slot named': [entry(J_, recs({0x1116fccb: ([(1, 2)], OUTFIT, 0)})), entry(L_, recs())],
            'a game slot\'s empty record with a flag': [entry(J_, recs({0x9d26590d: ((), 0, 1)})), entry(L_, recs())],
        }
        for what, ents in cases.items():
            b = save(app=appearance(entries=ents))
            self.assertEqual(code(lambda: O.apply(b, {'jason': 'all'})), 'outfits_layout', what)
        # a name without garments is a naked outfit the player saved (seen in a game-written save): accepted, and its slot
        # counts as in use, so an outfit is never written over it
        naked = save(app=appearance(entries=[entry(J_, recs({0x563e915a: ((), OUTFIT, 0)})), entry(L_, recs())]))
        o = chars(naked)['jason']
        self.assertIsNone(o['problem'])
        self.assertEqual(next(x for x in o['outfitSlots'] if x['slot'] == '563e915a')['empty'], False)
        b = save(app=appearance(entries=[entry(J_, recs()), entry(L_, recs())]))
        t = fl.Save(b).text(O.SEC)
        s = fl.Save(b)                                                           # a record with one more key
        s.set_text(O.SEC, t.replace(b'"$0xd690d968":0}', b'"$0xd690d968":0,"$0x00000001":0}', 1))
        self.assertEqual(code(lambda: O.apply(s.build(), {'jason': 'all'})), 'outfits_layout')
        s.set_text(O.SEC, t.replace(b'"$0xd690d968":0}', b'"$0xd690d968":2}', 1))   # a flag on a game slot's empty record (1116fccb)
        self.assertEqual(code(lambda: O.apply(s.build(), {'jason': 'all'})), 'outfits_layout')
        # the flag is a small number: the game writes 2 and 3 on player-saved outfits
        named = save(app=appearance(entries=[entry(J_, recs()), entry(L_, recs({0x9c0b9d3b: ([(0x0dcfc490, 0x44e21c90)], OUTFIT, 2),
                                                                                0x9dc7a0b3: ([(0x41102f7b, 0x44e21c90)], OUTFIT, 3)}))]))
        o = chars(named)['lucia']
        self.assertIsNone(o['problem'])
        # a named naked outfit with a number: not seen yet, but what the game would write for a second naked "Outfit"
        nn = save(app=appearance(entries=[entry(J_, recs({0x563e915a: ((), OUTFIT, 2)})), entry(L_, recs())]))
        self.assertIsNone(chars(nn)['jason']['problem'])
        t = fl.Save(named).text(O.SEC)
        for bad in (b'-1', b'1.0', b'true', b'"2"'):
            with self.subTest(flag=bad):
                s = fl.Save(named)
                s.set_text(O.SEC, t.replace(b'"$0xd690d968":2}', b'"$0xd690d968":' + bad + b'}', 1))
                self.assertEqual(code(lambda: O.apply(s.build(), {'jason': 'all'})), 'outfits_layout')
        s = fl.Save(b)
        s.set_text(O.SEC, t.replace(b'{"$data":"0x00000000"}', b'{"$data":"0X00000000"}', 1))
        self.assertEqual(code(lambda: O.apply(s.build(), {'jason': 'all'})), 'outfits_layout')


class ClearReplace(unittest.TestCase):
    """Clearing an outfit slot (write the empty record back) and replacing one (clear it, then add an outfit into it).
    Only the named slot's record is rewritten, clearing is idempotent, and an unexpected layout is refused."""
    def setUp(self):
        self.b = save(lucia=own_outfit(), lucia_owned=OWN)                   # Lucia's own outfit fills slot e251a9c6
        self.nud = by('lucia', 'Nudist')                                     # the bundled Nudist wants that same slot
        self.assertEqual(self.nud['slot'], 'e251a9c6')

    def test_clear_empties_slot(self):
        c0 = chars(self.b)['lucia']
        self.assertEqual((c0['free'], c0['inUse']), (9, 1))                  # the slot is in use to begin with (room for 9)
        self.assertFalse(next(s for s in c0['outfitSlots'] if s['slot'] == 'e251a9c6')['empty'])
        out, log = savedit.apply(self.b, {'outfits': {'lucia': {'clear': ['e251a9c6']}}})
        c = chars(out)['lucia']
        self.assertEqual((c['free'], c['empty'], c['inUse']), (10, 10, 0))   # one more empty slot now (room for 10)
        slot = next(s for s in c['outfitSlots'] if s['slot'] == 'e251a9c6')
        self.assertEqual((slot['empty'], slot['has']), (True, None))
        t0, t1 = fl.Save(self.b).text(O.SEC), fl.Save(out).text(O.SEC)
        a0, z0 = O._layout(t0)['lucia'][0xe251a9c6]
        self.assertEqual(t1[O._layout(t1)['lucia'][0xe251a9c6][0]:O._layout(t1)['lucia'][0xe251a9c6][1]], O.empty_text(0xe251a9c6))
        self.assertEqual(t1, t0[:a0] + O.empty_text(0xe251a9c6) + t0[z0:])   # exactly that one record changed, nothing else
        self.assertEqual(synth.sections(out)[M.SEC_INV], synth.sections(self.b)[M.SEC_INV])   # the inventory is untouched
        self.assertEqual([(x['what'], x['label'], x['to'], x['cleared']) for x in log],
                         [('outfits', 'Saved outfit slots cleared (Lucia)', 1, ['e251a9c6'])])

    def test_clear_idempotent(self):
        once, _ = savedit.apply(self.b, {'outfits': {'lucia': {'clear': ['e251a9c6']}}})
        twice, log = savedit.apply(once, {'outfits': {'lucia': {'clear': ['e251a9c6']}}})
        self.assertEqual((twice, log), (once, []))                           # clearing an empty slot writes nothing
        fresh = save()                                                       # every outfit slot already empty
        self.assertEqual(O.apply(fresh, {'lucia': {'clear': ['563e915a', 'fd375f91']}}), (fresh, []))

    def test_clear_then_add(self):
        """With every outfit slot in use an outfit can't be added. Clearing one leaves 10 filled, the most the game lists,
        so there is still no room; once two are cleared it goes into the first of them in the save's order (separate
        edits)."""
        self.b = save(lucia=full_outfits(), lucia_owned=OWN)                 # all 11 of Lucia's outfit slots in use
        self.assertEqual(chars(self.b)['lucia']['free'], 0)
        self.assertEqual(next(o for o in chars(self.b)['lucia']['outfits'] if o['id'] == self.nud['id'])['state'], 'slot_in_use')
        self.assertEqual(O.apply(self.b, {'lucia': [self.nud['id']]}), (self.b, []))   # no empty slot: nothing written
        one, _ = savedit.apply(self.b, {'outfits': {'lucia': {'clear': ['fd375f91']}}})
        self.assertEqual((chars(one)['lucia']['free'], chars(one)['lucia']['inUse']), (0, 10))
        self.assertEqual(next(o for o in chars(one)['lucia']['outfits'] if o['id'] == self.nud['id'])['state'], 'slot_in_use')
        self.assertEqual(O.apply(one, {'lucia': [self.nud['id']]}), (one, []))         # 10 filled: an 11th is never written
        cleared, _ = savedit.apply(one, {'outfits': {'lucia': {'clear': [self.nud['slot']]}}})
        self.assertEqual(next(o for o in chars(cleared)['lucia']['outfits'] if o['id'] == self.nud['id'])['state'], 'add')
        done, log = savedit.apply(cleared, {'outfits': {'lucia': [self.nud['id']]}})
        self.assertEqual(next(o for o in chars(done)['lucia']['outfits'] if o['id'] == self.nud['id'])['state'], 'has')
        t = fl.Save(done).text(O.SEC)
        a, z = O._layout(t)['lucia'][0xe251a9c6]                             # e251a9c6 comes before fd375f91 in the save
        self.assertEqual(t[a:z], O.outfit_text(self.nud))                    # the slot holds the chosen outfit, byte for byte
        self.assertEqual([x['label'] for x in log if x['what'] == 'outfits'], ['Saved outfits added (Lucia)'])
        self.assertEqual(chars(done)['lucia']['inUse'], 10)

    def test_never_more_than_ten(self):
        """An add never fills an 11th slot, in one edit or many: clearing two and adding three writes two."""
        self.b = save(lucia=full_outfits(), lucia_owned=OWN)
        three = [o['id'] for o in D.OUTFITS if o['who'] == 'lucia'][:3]
        out, log = O.apply(self.b, {'lucia': {'clear': ['563e915a', '6d89bedc', 'fd375f91'], 'add': three}})
        c = chars(out)['lucia']
        self.assertEqual((c['inUse'], c['free'], c['over']), (10, 0, False))  # 11 less 3 cleared, plus 2 written
        self.assertEqual(next(x for x in log if x['what'] == 'outfits' and 'outfits' in x)['slots'], ['563e915a', '6d89bedc'])
        self.assertEqual([o['state'] for o in c['outfits'] if o['id'] in three], ['has', 'has', 'slot_in_use'])
        self.assertEqual(O.apply(out, {'lucia': 'all'}), (out, []))

    def test_replace_with_eleven_filled(self):
        """A save that already has 11 filled keeps them: a replace (an outfit placed into a slot cleared in the same edit)
        fills no more slots, so it is written; an add on top of it is not."""
        self.b = save(lucia=full_outfits(), lucia_owned=OWN)
        nud2 = O.BY_ID['l-fd375f91']
        out, log = O.apply(self.b, {'lucia': {'clear': ['563e915a'], 'add': [self.nud['id'], nud2['id']],
                                              'place': {self.nud['id']: '563e915a'}}})
        c = chars(out)['lucia']
        self.assertEqual((c['inUse'], c['over']), (11, True))
        self.assertEqual(next(x for x in log if 'outfits' in x)['outfits'], [self.nud['id']])
        self.assertEqual({o['id']: o['state'] for o in c['outfits'] if o['id'] in (self.nud['id'], nud2['id'])},
                         {self.nud['id']: 'has', nud2['id']: 'slot_in_use'})

    def test_replace_round_trips(self):
        """A replace (clear + add of an outfit placed into that slot, in one edit) equals clearing then adding it there in
        turn, and applying it again changes nothing."""
        place = {self.nud['id']: self.nud['slot']}
        rep, log = savedit.apply(self.b, {'outfits': {'lucia': {'clear': [self.nud['slot']], 'add': [self.nud['id']], 'place': place}}})
        c = chars(rep)['lucia']
        self.assertEqual(next(o for o in c['outfits'] if o['id'] == self.nud['id'])['state'], 'has')
        slot = next(s for s in c['outfitSlots'] if s['slot'] == self.nud['slot'])
        self.assertEqual((slot['empty'], slot['has']), (False, self.nud['id']))
        t = fl.Save(rep).text(O.SEC)
        a, z = O._layout(t)['lucia'][int(self.nud['slot'], 16)]
        self.assertEqual(t[a:z], O.outfit_text(self.nud))
        step1, _ = savedit.apply(self.b, {'outfits': {'lucia': {'clear': [self.nud['slot']]}}})
        step2, _ = savedit.apply(step1, {'outfits': {'lucia': {'add': [self.nud['id']], 'place': place}}})
        self.assertEqual(rep, step2)                                         # the replace round-trips to the two edits
        self.assertEqual([x['label'] for x in log if x['what'] == 'outfits'], ['Saved outfits added (Lucia)'])
        self.assertEqual(savedit.apply(rep, {'outfits': {'lucia': {'clear': [self.nud['slot']], 'add': [self.nud['id']], 'place': place}}}), (rep, []))

    def test_unexpected_layout_refused(self):
        """A PlayerSavedOutfits laid out otherwise is refused (outfits_layout) with nothing written, clear or replace."""
        bad = save(app=appearance(lucia={0x1116fccb: ([(1, 2)], OUTFIT, 0)}))   # a game slot named
        for choice in ({'lucia': {'clear': ['e251a9c6']}},
                       {'lucia': {'clear': ['e251a9c6'], 'add': [self.nud['id']]}}):
            self.assertEqual(code(lambda: O.apply(bad, choice)), 'outfits_layout', choice)
        with self.assertRaises(savedit.SaveError):
            savedit.apply(bad, {'outfits': {'lucia': {'clear': ['e251a9c6']}}})

    def test_clear_refusals(self):
        b = self.b
        for bad in ({'lucia': {'clear': 'e251a9c6'}}, {'lucia': {'clear': [123]}}, {'lucia': {'clear': ['zzzzzzzz']}},
                    {'lucia': {'bogus': []}}, {'lucia': {'add': 'nope'}}):
            self.assertEqual(code(lambda: O.apply(b, bad)), 'bad_request', bad)
        self.assertEqual(code(lambda: O.apply(b, {'lucia': {'clear': ['1116fccb']}})), 'not_offered')   # a game slot, not an outfit slot
        self.assertEqual(code(lambda: O.apply(b, {'lucia': {'clear': ['00000000']}})), 'not_offered')


class Copy(unittest.TestCase):
    def test_copy_edits(self):
        """copyedits keeps the outfits the other save can take (translate itself runs on real saves in the dev test)."""
        dst = save(lucia=own_outfit(), lucia_owned=OWN)
        choice = {'lucia': [o['id'] for o in D.OUTFITS if o['who'] == 'lucia' and not o.get('story')], 'jason': [by('jason', 'SWAT')['id']]}
        skipped = []
        out = copyedits._outfits(dst, choice, skipped)
        # her own outfit and nine more make the 10 the game lists: the first nine of hers; the other 22 find no room
        self.assertEqual(out['lucia'], O.ORDER['lucia'][:9])
        self.assertEqual(out['jason'], [by('jason', 'SWAT')['id']])
        self.assertEqual(skipped, [{'part': 'outfits', 'label': 'Saved outfits (Lucia)', 'why': 'slot_in_use', 'count': 23}])
        self.assertEqual(copyedits.count({'outfits': out}), 10)
        done, _ = savedit.apply(dst, {'outfits': out})
        skipped = []
        self.assertEqual(copyedits._outfits(done, choice, skipped), {})          # what it has already is dropped
        self.assertEqual(skipped, [{'part': 'outfits', 'label': 'Saved outfits (Lucia)', 'why': 'slot_in_use', 'count': 23}])
        skipped = []
        self.assertEqual(copyedits._outfits(dst, {'jason': 'all'}, skipped), {'jason': O.ORDER['jason'][:10]})
        self.assertFalse(any(O.BY_ID[i].get('story') for i in O.ORDER['jason'][:20]))      # the story outfits come last
        bad = save(app=appearance(lucia={0x1116fccb: ([(1, 2)], OUTFIT, 0)}))     # a game slot named
        skipped = []
        self.assertEqual(copyedits._outfits(bad, choice, skipped), {})
        self.assertEqual(skipped, [{'part': 'outfits', 'label': 'Saved outfits', 'why': 'outfits_layout'}])
        self.assertIn('outfits', copyedits.PARTS)



class GameOutfits(unittest.TestCase):
    """1.50.0: ready-made outfits built from the game's own wardrobe definition (tools/gen_gamewardrobe.py, src 'game')."""
    GAME = [o for o in D.OUTFITS if o['src'] == 'game']

    def test_bunny_pyjamas(self):
        o = next(o for o in self.GAME if o['id'] == 'l-bunny-pyjamas-game')
        # the game's outfit 217 (fe59f3f4): bracelet, earrings, shorts, socks, T-shirt, all worn in the base state; not
        # the hair c3705dc9 every hidden Outfit Studio build had (docs/outfit-notes.md), nor its hair colour or the bra
        self.assertEqual((o['who'], o['gameOutfit'], o['label'], o['name'], o['variant']),
                         ('lucia', 'fe59f3f4', 'e5de4b4d', 'Overnight Charges', 'bunny_pyjamas'))
        self.assertEqual(o['kits'], [['6539db49', '44e21c90'], ['4f4a1246', '44e21c90'], ['eb09bc87', '44e21c90'],
                                     ['12510f45', '44e21c90'], ['0db60faf', '44e21c90']])
        self.assertNotIn('c3705dc9', {g for g, _ in o['kits']})

    def test_police_uniform_pieces_in_the_wardrobe(self):
        # Jason's police cap, uniform cap and duty shirt, from the game's own police outfits; slots from the layer every
        # catalogue garment on it shares (hats a037e99f, the duty shirt's tops f3c4b861 as garment_s01_shirtduty_mr1_005_003)
        got = {e['id']: (e['c'], e['s'], e['cat'], e['tg']) for e in items.ITEMS.values() if 'gamedata' in e['tg']}
        self.assertEqual(got, {'c8d69f59': ('J', 'a037e99f', 'hats', ['gamedata']), 'ac6b0b9b': ('J', 'a037e99f', 'hats', ['gamedata']),
                               '24323a74': ('J', 'f3c4b861', 'tops', ['gamedata']),
                               '8c8642bf': ('J', 'f5da1b9e', 'bags', ['gamedata', 'story'])})     # Jason Blue Surgeon Gloves (1.51.0)
        self.assertEqual(items.ITEMS[0x9319f3ea]['s'], 'f3c4b861')
        self.assertEqual(items.ITEMS[0xc8d69f59]['n'], 'garment_hatuniform_mr1_002_002_001')
        # the game's police outfit for Jason (43, e9687b60) is the bundled Police, kit for kit (the generator checks it)
        police = next(o for o in D.OUTFITS if o['id'] == 'j-fd375f91')
        self.assertEqual([g for g, _ in police['kits']], ['c8d69f59', '03b49e0f', 'cf058940', 'e928138c', '24323a74', '7714ce5e'])

    def test_only_the_three_ps5_ones_are_said_tested(self):
        # the bunny pyjamas: listed as Overnight Charges and wearable on the owner's PS5 (5 Dec 2026); the two Coming Home
        # blue crop top outfits the same (6 Dec 2026). None of the story outfits (1.53.0) is tested yet
        self.assertTrue(self.GAME)
        for o in self.GAME:
            self.assertEqual(o.get('tested', False), o['id'] in ('l-bunny-pyjamas-game', 'l-ch1-blue-crop-jeans-game',
                                                                  'l-ch1-blue-crop-shorts-game'), o['id'])
            self.assertIn(o['slot'], D.OUTFIT_SLOTS)
            self.assertTrue(o['notes'])

    def test_the_ps5_results_are_said_on_the_page(self):
        # 5 Dec 2026, the owner's PS5: the pyjamas listed and wearable (the card's title no longer says untested), and the
        # Outfit editor's Take off (pull request #114): Lucia's also-worn glasses came off and stayed off
        root = pathlib.Path(__file__).resolve().parent.parent
        app = (root / 'ui' / 'app.js').read_text(encoding='utf-8')
        en = ['Built from the game’s own outfit data.',
              'Take off clears the item’s worn mark in the wardrobe. On a PS5, Lucia’s glasses came off with it and stayed off after the game saved and loaded again. A hat isn’t tested yet.']
        for x in en:
            self.assertIn(x, app)
        self.assertIn("${riskTag('tested')} Take off clears the item’s worn mark", app)
        for f in sorted((root / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for x in en:
                self.assertTrue(d.get(x) and d[x] != x and '\u2014' not in d[x], (f.name, x))

    @unittest.skipUnless(all(os.path.isfile('/home/helm/sandbox/gamefiles/out/peds/' + f) for f in ('lucia_variations.json', 'jason_variations.json')),
                         'the game data is not on this machine')
    def test_the_generator_gives_the_modules(self):
        import subprocess
        root = pathlib.Path(__file__).resolve().parent.parent
        r = subprocess.run([sys.executable, '-I', str(root / 'tools' / 'gen_gamewardrobe.py'), '/home/helm/sandbox/gamefiles/out/peds',
                            '--missions', str(root / 'tools' / 'story_missions'), '--check'], capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
