"""Character looks, Mandy and Vicki as the working community saves have them (engine/charlooks.py "WHAT A WORKING SAVE
HOLDS", engine/charlooksworn.py, tools/gen_charlooksworn.py; dev_scratch/research/npcreskin/02-mandy-saves.md).

No bytes of any community save are here. The facts the saves showed are written below as small lists of kit ids
(WORKING): what Lucia's base look record and the outfit she wears hold, and the order of the render cache. The saves
are a synthetic PlayerAppearance (test_outfits' shapes) with a game-shaped render cache of 23 entries made of the
game's empty entry and two made-up kits. The checks: the look goes in as the working saves have it (her own skin
overlays, eye caps, teeth, upper-body skin and strand colours kept), the worn record, the pointers and the cache are
written the same way, the way back is byte for byte (with the kept copy, through savedit too, and the cache without
one), the parts, the refusals, and the page's new words in every language."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import charlooksworn as CW
import featurelib as fl
import mmchar
import money
import test_mmchar_157 as MM
import outfits as O
import player as P
import savedit
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')
BASE = 0x44e21c90
LOOK, LOOK2, WORN, SAVED = 0x3db5f65a, 0x2750d0b2, 0x9d26590d, 0xe251a9c6
PROP, HAT, OWNGARMENT = 0x11111111, 0x22222222, 0x239be3cc     # made-up cache kits; a catalogue garment of hers

# What the working saves hold (kit ids only; the Mandy save has two slots with the same look; the Vicki save is the
# full-body one: Vicki's face, hair, overlays, skin, body shape and tattoo on Mandy's brows, make-up and build)
WORKING = {
    'mandy': {
        # Lucia's base look record 3db5f65a: the other character's kits (in the record's order)
        'look': '''da41b1ae 9342c964 806b7d17 2d338191 8ee41e40 4f8b73eb d7ecebfc 58ed26d1 7733f39e bdee046e a28df068
                   14e0819e e50b1137 e2cf81e3 78dbdd55 1959e557 a58d2940 e98904df 75d96b01 ca9a0cef ba26c63b e180d739
                   03ff7512 53f9a174 18661102''',
        # ... and her own kits it keeps
        'kept': '''9df06b83 c4a50ff5 1058a252 49400ca6 446b58a5 70dae552 57a44e85 6b138f66 568c336a 311dcee0 20b0fcc8
                   117d2b10 09ee558b 3556a951 c59b1098 776b20b8 adb206b7 9a20772d 72c83830''',
        # the outfit she wears 9d26590d, the other character's kits (her own pendant and watch there left out)
        'worn': '9ace2691 0f041bfd 8824ce5a da41b1ae 9342c964 806b7d17 2d338191 8ee41e40 4f8b73eb ec487e52 d7ecebfc 58ed26d1',
        # the render cache's entries 12-21, and those after entry 22 (the player's own hats and glasses left out)
        'zone': 'da41b1ae 9342c964 4f8b73eb 806b7d17 2d338191 9ace2691 0f041bfd 8824ce5a 8ee41e40 ec487e52',
        'after': 'd7ecebfc 58ed26d1'},
    'vicki': {                                  # the full-body Vicki save: her own overlays, hair, shape and tattoo
        'look': '''c05b9e31 85de0416 9349b1d7 56c8472f e76ee9cc d8e95667 4d156356 7733f39e bdee046e a28df068 3f39c350
                   103632d5 49ac91c5 18661102 0a4780c5 c16b785b 535c3858 4a8df156 3845e72b ce4dee0e b6eb5ca8 c4f3abea
                   0e906361 322b75c7 d7ecebfc a18db6f1 55bc168d e2cf81e3 78dbdd55 01f83d44 9c73231c e98904df 75d96b01
                   ca9a0cef ba26c63b e180d739 9187134f 53f9a174 4ddc4266''',
        # 1.63.0 (vicki1to1): the full-body Vicki save holds NO c4a50ff5 (Lucia's own upper-body skin); the look writes
        # Vicki's own skin 0e906361 instead, so her tattoos carry. Her strand colours and overlays she keeps as before.
        'kept': '''9df06b83 1058a252 49400ca6 446b58a5 70dae552 57a44e85 6b138f66 568c336a 311dcee0 20b0fcc8
                   117d2b10 09ee558b 3556a951 c59b1098 776b20b8 adb206b7 9a20772d 72c83830''',
        'gone': 'c4a50ff5',                         # 1.63.0 (vicki1to1): not kept for Vicki, unlike the Mandy-body looks
        'worn': '''0a4780c5 c16b785b 535c3858 4a8df156 3845e72b c05b9e31 ce4dee0e 85de0416 9349b1d7 56c8472f c679fde8
                   2bef8f94 0505c0fb e76ee9cc d8e95667 0e906361 322b75c7 4d156356 49ac91c5 614a8cef d7ecebfc a18db6f1''',
        'zone': 'e76ee9cc d8e95667 49ac91c5 0e906361 322b75c7 c679fde8 2bef8f94 0505c0fb 4d156356 614a8cef',
        'after': '0a4780c5 c16b785b 535c3858 4a8df156 3845e72b d7ecebfc a18db6f1 c05b9e31 ce4dee0e 85de0416 9349b1d7 56c8472f'}}
GONE = '144e6ee3 9b098d4e 2e50b2e8 5305781b c3705dc9 b9691420 492eee75 07d27af3 5ba5864b'    # hers, not in those records
OUTFIT_ONLY = {'mandy': '9ace2691 0f041bfd 8824ce5a ec487e52', 'vicki': 'c679fde8 2bef8f94 0505c0fb 614a8cef'}


def ids(text):
    return text.split()


def entry_json(kit):
    """A cache entry of the game's shape for a made-up kit (the game's empty entry with a kit id in it)."""
    return json.loads(L.EMPTY_ENTRY.replace(b'"0x00000000"', b'"0x%08x"' % kit, 1))


def cache(zone_b=(HAT,)):
    """A game-shaped render cache: 12 entries (a prop first), 10 (the player's hat first), 1."""
    out = [json.loads(L.EMPTY_ENTRY) for _ in range(L.CACHE_N)]
    out[0] = entry_json(PROP)
    for i, k in enumerate(zone_b):
        out[L.CACHE_A + i] = entry_json(k)
    return out


def her_look():
    """Lucia's base look as the game writes it (the role kits of OWN_LOOK) with the kits a look keeps: first-person
    hands 343c3d48, body hair 1058a252, the bra 49400ca6, nails 70dae552, a nail polish 27297d1b."""
    h = lambda x: int(x, 16)                                                      # noqa: E731
    o = L.OWN_LOOK['lucia']
    return ([(h(k), BASE) for k in o['face'][:4]] + [(0x343c3d48, BASE)] + [(h(k), BASE) for k in o['body'][:2]]
            + [(h(k), BASE) for k in o['face'][4:6]] + [(0x1058a252, BASE), (0x49400ca6, BASE), (0x70dae552, BASE)]
            + [(h(k), BASE) for k in o['face'][6:]] + [(h(k), BASE) for k in o['body'][2:]] + [(0x27297d1b, BASE)]
            + [(h(k), BASE) for k in o['hair']])


def appearance(lucia, jason, ptr=WORN, cache_entries=None):
    def entry(h, over, mine):
        recs = []
        for slot in O.SLOTS:
            kits, label, flag = over.get(slot, (((0x239be3cc, BASE),) if slot == 0x1116fccb else (), 0, 0))
            recs.append(T.record(slot, kits, label, flag))
        rest = dict(T.EMPTY_REST)
        if mine:
            rest.update({L.K_ACTIVE: {'$data': '0x%08x' % ptr}, L.K_LAST: {'$data': '0x%08x' % ptr},
                         L.K_CACHE: cache() if cache_entries is None else cache_entries})
        return {'$key': '0x%08x' % h, '$0x05d6ce7c': recs, **rest}
    # Jason's entry has the outfit pointers and the game's 23-entry cache too, as in every game-written save (1.58.0:
    # every look writes the worn record and the cache, Jason's too)
    return synth.code_section(O.SEC, {'$0x32fe6867': [entry(0x072b3ff4, jason, True), entry(0xd058819f, lucia, True)]})


def save(ptr=WORN, cache_entries=None, worn=((OWNGARMENT, BASE), (0x49b92d9f, BASE))):
    look = her_look()
    rec = {LOOK: (look, 0, 0), LOOK2: (look[:12], 0, 0), WORN: (list(worn), 0, 0),
           SAVED: ([(OWNGARMENT, BASE)], T.OUTFIT, 0)}
    jl = [(int(k, 16), BASE) for g in ('face', 'hair', 'body') for k in L.OWN_LOOK['jason'][g]]
    return money.repad(T.save(app=appearance(rec, {LOOK: (jl, 0, 0)}, ptr, cache_entries)))   # padded as the game pads


def ent(b, who='lucia'):
    doc = json.loads(fl.Save(b).text(P.LOOKS))
    return next(x for x in doc[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY[who])


def kits(b, slot, who='lucia'):
    r = next(r for r in ent(b, who)[P.K_SAVED] if r['$key'] == '0x%08x' % slot)
    return [k[P.K_KIT]['$data'][2:] for k in r[P.K_KITS]]


def cache_ids(b):
    return [x[P.K_KIT]['$data'][2:] for x in ent(b)[L.K_CACHE]]


def go(b, **c):
    return L.apply(b, {'experimental': True, 'lucia': c})


class Data(unittest.TestCase):
    def test_looks_are_the_working_saves(self):
        """The generated data holds exactly what the working saves showed (WORKING), and its cache entries are whole
        game entries of those kits."""
        for pid, w in WORKING.items():
            d = CW.LOOKS[pid]
            self.assertEqual([k for g in ('face', 'hair', 'body') for k, _ in d[g]].__len__(), len(ids(w['look'])))
            self.assertEqual(sorted(k for g in ('face', 'hair', 'body') for k, _ in d[g]), sorted(ids(w['look'])), pid)
            self.assertEqual([k for k, _ in d['worn']], ids(w['worn']), pid)
            self.assertEqual([k for k, _ in d['outfit']], ids(OUTFIT_ONLY[pid]), pid)
            self.assertEqual(d['zone'], ids(w['zone']), pid)
            self.assertEqual(d['after'], ids(w['after']), pid)
            for g in ('face', 'hair', 'body', 'worn', 'outfit'):
                self.assertTrue(all(s == '%08x' % BASE for _, s in d[g]), (pid, g))
            for k, text in d['cache'].items():
                e = json.loads(text)
                self.assertEqual(e[P.K_KIT]['$data'], '0x' + k)
                self.assertTrue(text.startswith('{"$0x65121749":{"$data":"0x%s"}' % k))
            self.assertEqual(set(d['cache']), set(ids(w['zone']) + ids(w['after']) + d['looked']))
            # 1.58.0: the save's entries for look kits it doesn't wear (the full-body Vicki save's own shape controls,
            # complexion, hair colour and tattoo) are kept too: look kits, never worn
            look = {k for g in ('face', 'hair', 'body') for k, _ in d[g]}
            self.assertTrue(all(k in look and k not in ids(w['worn']) for k in d['looked']), pid)
            for k in ids(w['kept']):
                self.assertTrue(k in C.OWN['lucia'] or L.group_of('lucia', k) is None or k in L.KEEP_KITS, (pid, k))

    def test_vicki_keeps_mandys_grooming(self):
        """The full-body Vicki save keeps Mandy's brows, make-up, build, the Light Blonde colour and one body decal;
        her complexion, hair, overlays and shape controls are Vicki's own."""
        m, v = CW.LOOKS['mandy'], CW.LOOKS['vicki']
        shared = set(ids('7733f39e bdee046e a28df068 75d96b01 18661102 d7ecebfc'))
        own = set(ids('3f39c350 49ac91c5 0a4780c5 c16b785b 9187134f 4ddc4266'))      # cs_vicki's ped data
        self.assertTrue(own <= {k for g in ('face', 'hair', 'body') for k, _ in v[g]})
        self.assertFalse(own & {k for g in ('face', 'hair', 'body') for k, _ in m[g]})
        self.assertTrue(shared <= {k for g in ('face', 'hair', 'body') for k, _ in v[g]})
        self.assertTrue(shared <= {k for g in ('face', 'hair', 'body') for k, _ in m[g]})
        self.assertEqual(v['cache']['d7ecebfc'], m['cache']['d7ecebfc'])          # the same kit, the same entry

    def test_presets(self):
        for pid in ('mandy', 'vicki'):
            p = L.PRESETS[('lucia', pid)]
            self.assertEqual((p['src'], p['confirmed']), ('save', True))
            self.assertEqual(p['note'], L.CW_NOTE)
            r = next(x for x in L.read(save())['presets']['lucia'] if x['id'] == pid)
            self.assertEqual((r['confirmed'], r['parts']), (True, ['face', 'hair', 'body', 'outfit']))
            self.assertEqual([k for k, _ in r['outfit']['kits']], ids(OUTFIT_ONLY[pid]))
        self.assertFalse(L.PRESETS[('lucia', 'andrea')].get('confirmed'))
        # the community-file picks stay in the generated data (01-decode.md), only the write uses the saves' looks
        self.assertEqual(next(p for p in C.PRESETS if p['id'] == 'mandy')['src'], 'pick')

    def test_model_swap_isnt_what_they_do(self):
        """The working saves keep PlayerPed as it was: the model swap's Vicki points at the Character looks look."""
        m = {x['model']: x for x in mmchar.read(MM.synthetic())['models']}
        self.assertEqual(m['cs_vicki']['working'], 'vicki')
        self.assertIsNone(m['player_lucia']['working'])


class Write(unittest.TestCase):
    def check_look(self, b, out, pid):
        w = WORKING[pid]
        for slot in (LOOK, LOOK2):
            new = kits(out, slot)
            if slot == LOOK:                                    # LOOK2 holds her face and hair only: those groups
                self.assertTrue(set(ids(w['look'])) <= set(new), (pid, slot))
            old = kits(b, slot)
            for k in old:                                       # every kit of hers the working saves keep stays
                if k in ids(w['kept']) or k in ('343c3d48', '27297d1b'):
                    self.assertIn(k, new, (pid, slot, k))
            for k in ids(GONE) + ids(w.get('gone', '')):     # 1.63.0 (vicki1to1): Vicki's own gone kits (c4a50ff5) too
                self.assertNotIn(k, new, (pid, slot, k))
            self.assertEqual(len(new), len(set(new)))

    def test_whole_look(self):
        """All four parts (the default): the records, the worn record, both pointers and the cache as the working
        saves have them."""
        for pid in WORKING:
            b = save(ptr=SAVED)                                 # she wears a saved outfit: the pointers move to 9d26590d
            out, log = go(b, preset=pid)
            self.check_look(b, out, pid)
            self.assertEqual(kits(out, WORN), ids(WORKING[pid]['worn']))            # her clothes there: the look's
            e = ent(out)
            self.assertEqual((e[L.K_ACTIVE]['$data'], e[L.K_LAST]['$data']), ('0x9d26590d', '0x9d26590d'))
            c = cache_ids(out)
            self.assertEqual(c[:L.CACHE_A], cache_ids(b)[:L.CACHE_A])               # the first zone: as it was
            self.assertEqual(c[L.CACHE_A:L.CACHE_A + L.CACHE_B], ids(WORKING[pid]['zone']))
            self.assertEqual(c[L.CACHE_A + L.CACHE_B], '00000000')
            looked = CW.LOOKS[pid]['looked']                    # look kits the working save has an entry for (1.58.0)
            self.assertEqual(c[L.CACHE_A + L.CACHE_B + 1:], ['%08x' % HAT] + ids(WORKING[pid]['after']) + looked)
            self.assertEqual(len(c), L.CACHE_N + 1 + len(ids(WORKING[pid]['after'])) + len(looked))   # the hat, then the rest after 22
            for x in e[L.K_CACHE]:
                k = x[P.K_KIT]['$data'][2:]
                if k in CW.LOOKS[pid]['cache']:             # the working save's entry (1.62.0: Vicki's bun with
                    self.assertEqual(x, json.loads(L.CW_CACHE[k]))           # tints 255, charlooks.HAIR_TINT)
            self.assertEqual(kits(out, SAVED), kits(b, SAVED))                      # a saved outfit: never
            self.assertEqual(ent(out, 'jason'), ent(b, 'jason'))                    # the other character: never
            s0, s1 = fl.Save(b), fl.Save(out)
            for i, (x, y) in enumerate(zip(s0.secs, s1.secs)):
                if i != s0.index(P.LOOKS):
                    self.assertEqual(x, y)
            self.assertEqual(log[0]['look'], pid)
            self.assertTrue(log[0]['worn'] and log[0]['cache'] and log[0]['confirmed'] and log[0]['experimental'])
            self.assertEqual(log[0]['pointers'], [L.K_ACTIVE, L.K_LAST])
            self.assertEqual(L.read(out)['characters']['lucia']['now'], pid)
            self.assertEqual(go(out, preset=pid), (out, []))                        # the same edit again: nothing

    def test_without_the_outfit(self):
        """face, hair and body (what the page sends): the worn record gets the drawn pieces next to her clothes."""
        b = save()
        out, _ = go(b, preset='mandy', parts=['face', 'hair', 'body'])
        drawn = [k for k in ids(WORKING['mandy']['worn']) if k not in ids(OUTFIT_ONLY['mandy'])]
        self.assertEqual(kits(out, WORN), ['%08x' % OWNGARMENT, '49b92d9f'] + drawn)
        self.assertEqual(cache_ids(out)[L.CACHE_A:L.CACHE_A + L.CACHE_B],              # 6 drawn pieces, the hat, 2 decals
                         [k for k in ids(WORKING['mandy']['zone']) if k in drawn] + ['%08x' % HAT]
                         + ids(WORKING['mandy']['after']) + ['00000000'])
        self.assertEqual(len(cache_ids(out)), L.CACHE_N)

    def test_face_only(self):
        b = save()
        out, log = go(b, preset='vicki', parts=['face'])
        face = ['c05b9e31', '85de0416', '9349b1d7', '56c8472f', 'e76ee9cc', 'd8e95667', '4d156356']   # overlays worn too
        self.assertEqual(kits(out, WORN), ['%08x' % OWNGARMENT, '49b92d9f'] + face)
        self.assertEqual(cache_ids(out)[L.CACHE_A:L.CACHE_A + 9],         # + her complexion's entry (CW 'looked', 1.58.0)
                         ['e76ee9cc', 'd8e95667', '4d156356', '%08x' % HAT] + face[:4] + ['3f39c350'])
        self.assertEqual(len(cache_ids(out)), L.CACHE_N)
        new = kits(out, LOOK)
        self.assertIn('c3705dc9', new)                         # her hair and body stay
        self.assertIn('492eee75', new)
        self.assertEqual(log[0]['parts'], ['face'])

    def test_outfit_is_a_confirmed_part(self):
        b = save()
        out, log = go(b, preset='andrea', parts=['face', 'outfit'])
        self.assertEqual(log[0]['parts'], ['face'])
        drawn = [k for k, _ in L.PRESETS[('lucia', 'andrea')]['worn'] if L.group_of('lucia', k) == 'face']
        self.assertTrue(drawn)                                  # 1.58.0: her face's drawn pieces, not her clothes
        self.assertEqual(kits(out, WORN), kits(b, WORN) + drawn)
        with self.assertRaises(fl.FeatureError):
            go(b, preset='mandy', parts=['shoes'])

    def test_round_trip_byte_exact(self):
        """Mandy, then Vicki over it, then another look, then the kept copy back: the original, byte for byte (the
        pointers too)."""
        b = save(ptr=SAVED)
        own = L.read(b)['characters']['lucia']['own']
        self.assertEqual(own['records']['%08x' % WORN], [['%08x' % OWNGARMENT, '%08x' % BASE], ['49b92d9f', '%08x' % BASE]])
        self.assertEqual(own['worn'], {'active': '%08x' % SAVED, 'last': '%08x' % SAVED})
        out, _ = go(b, preset='mandy')
        out, _ = go(out, preset='vicki', parts=['face', 'body'])
        out, _ = go(out, preset='andrea', parts=['hair'])
        self.assertIsNone(L.read(out)['characters']['lucia']['own'])
        back, log = go(out, restore=own)
        self.assertEqual(back, b)
        self.assertEqual(log[0]['look'], 'restore')
        self.assertEqual(go(back, restore=own), (back, []))

    def test_round_trip_through_savedit(self):
        b = save()
        own = L.read(b)['characters']['lucia']['own']
        out, log = savedit.apply(b, {'charLooks': {'experimental': True, 'lucia': {'preset': 'mandy'}}})
        self.assertTrue(any(x.get('what') == 'charlooks' for x in log))
        back, _ = savedit.apply(out, {'charLooks': {'experimental': True, 'lucia': {'restore': own}}})
        self.assertEqual(back, b)

    def test_copy_without_pointers(self):
        """A copy kept before the pointers were in it (or one the page dropped them from): her looks, the worn record
        and the cache go back; the pointers stay on 9d26590d."""
        b = save(ptr=SAVED)
        own = L.read(b)['characters']['lucia']['own']
        out, _ = go(b, preset='mandy')
        back, _ = go(out, restore={'records': own['records'], 'size': own['size']})
        self.assertEqual(ent(back)[L.K_ACTIVE]['$data'], '0x9d26590d')
        e0, e1 = ent(b), ent(back)
        for k in (L.K_ACTIVE, L.K_LAST):
            e0.pop(k), e1.pop(k)
        self.assertEqual(e0, e1)

    def test_own_without_a_copy(self):
        """The game's own look: the drawn pieces leave the worn record (her clothes there stay: the look's) and the
        cache is the one the game wrote, byte for byte."""
        b = save()
        out, _ = go(b, preset='mandy', parts=['face', 'hair', 'body'])
        back, _ = go(out, preset='own')
        self.assertEqual(kits(back, WORN), kits(b, WORN))
        self.assertEqual(ent(back)[L.K_CACHE], ent(b)[L.K_CACHE])
        self.assertEqual(L.read(back)['characters']['lucia']['now'], 'own')
        out, _ = go(b, preset='mandy')                                   # with the outfit: her clothes there are Mandy's
        back, _ = go(out, preset='own')
        self.assertEqual(kits(back, WORN), ids(OUTFIT_ONLY['mandy']))
        self.assertEqual(cache_ids(back)[L.CACHE_A:L.CACHE_A + 6], [k for k in ids(WORKING['mandy']['zone'])
                                                                    if k in ids(OUTFIT_ONLY['mandy'])] + ['%08x' % HAT, '00000000'])

    def test_another_look_takes_the_drawn_pieces_off(self):
        """Mandy's drawn pieces and entries go; the other look's come in (1.58.0: every look wears its pieces)."""
        b = save()
        out, _ = go(b, preset='mandy', parts=['face', 'hair', 'body'])
        out, _ = go(out, preset='andrea')
        self.assertEqual(kits(out, WORN), kits(b, WORN) + [k for k, _ in L.PRESETS[('lucia', 'andrea')]['worn']])
        self.assertFalse(set(cache_ids(out)) & set(CW.LOOKS['mandy']['cache']) - set(L.GEN_CACHE))
        direct, _ = go(b, preset='andrea')
        self.assertEqual(ent(out)[L.K_CACHE], ent(direct)[L.K_CACHE])

    def test_refused(self):
        # 1.58.0 (looksfix): a cache that can't be changed safely no longer refuses the edit: the look goes in without
        # its entries and the log says why (tests/test_looksfix_158.py)
        short = save(cache_entries=[])
        for pid in ('mandy', 'andrea'):
            out, log = go(short, preset=pid)
            self.assertEqual((log[0]['cache'], log[0]['cacheSkipped']), (False, 'short'))
            self.assertEqual(ent(out)[L.K_CACHE], [])
        story = 'story_d5a7889f'                                        # her own pieces: no cache needed
        self.assertNotIn('cacheSkipped', go(short, preset=story)[1][0])
        gap = cache()                                                   # a cache the way back couldn't rebuild exactly
        gap[L.CACHE_A + 3] = entry_json(0x33333333)
        # 1.62.0 (lucianpc, GitHub #442): a hole alone is written now (closed(), test_lucianpc_162); an empty entry
        # the game writes otherwise still can't come back
        gap[L.CACHE_A + 4] = {**json.loads(L.EMPTY_ENTRY), '$0xc4d75d79': 0}
        out, log = go(save(cache_entries=gap), preset='vicki')
        self.assertEqual(log[0]['cacheSkipped'], 'layout')
        self.assertEqual(ent(out)[L.K_CACHE], gap)
        with self.assertRaises(fl.FeatureError):
            go(save(), restore={'records': {'3db5f65a': []}, 'worn': {'active': 'zz'}})
        with self.assertRaises(fl.FeatureError) as e:
            L.apply(save(), {'lucia': {'preset': 'mandy'}})
        self.assertEqual(str(e.exception), 'experimental_off')


class Page(unittest.TestCase):
    def test_note_and_restore(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("esc('%s')" % L.CW_NOTE, app)
        self.assertIn('worn: own.worn', app)                       # the kept copy keeps the pointers
        self.assertIn('worn: kept.worn', app)                      # and the restore sends them
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            self.assertIn(L.CW_NOTE, d, code)
            self.assertNotEqual(d[L.CW_NOTE], L.CW_NOTE, code)
            self.assertNotIn('\u2014', d[L.CW_NOTE])
        self.assertFalse(re.search('\u2014', (ROOT / 'engine' / 'charlooks.py').read_text(encoding='utf-8')))


if __name__ == '__main__':
    unittest.main()
