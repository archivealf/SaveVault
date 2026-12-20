"""Niko Bellic on Jason and Nicole on Lucia from a community save (1.59.1, nikonicole-1591). engine/charlooks.py: LOOKS
FROM COMMUNITY SAVES; tools/gen_charlooksworn.py --community; engine/charlooksworn.py COMMUNITY.

Checked here: the two looks replace the generated `hitman` and `nicole` (one look each, named "Niko Bellic" and
"Nicole", the save's creator credited, "Not tested yet", never confirmed or proven); our write on a clean save gives the
save's look kits, its worn record (drawn pieces and clothes, in its order) and its render-cache entries byte for byte in
its order; Niko's own cache entries stay his (Kodak keeps Kodak's); the kept copy gives the save back byte for byte; the
page says where the look comes from, in every language. When the community save is on this machine (it stays where it
is: only kit ids and cache entries are compared), our write on clean game-written saves is compared with it.
1.60.0 (nikolook): Niko Bellic on Jason is now the recipe confirmed on a PS5 (tests/test_nikolook_160.py); here, the
1.59.1 save's Niko is still known (charlooks.LEGACY): the save reads as Niko Bellic, its data and entries stay, and
the Jason checks are what the recipe writes instead."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import hashlib
import importlib.util
import json
import pickle
import unittest
import zipfile

import synth  # noqa: F401  (puts engine on sys.path)
import barber as BB
import charlooks as L
import charlooksdata as C
import charlooksworn as CW
import featurelib as fl
import money
import player as P
import test_beardfix_158 as BF
import test_jasonlook_159 as JL
import test_mandysave_157 as MS

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = JL.LANGS
SAVE = JL.DEV / 'SARC0000 (5)'                     # the community save "Niko Bellic + Nicole" (owner's copy, untrusted)
SAVE_SHA = '28a3d591b4be18345f55b0cbdad83f49ad989f36d98b89e3925317346827b347'
PICKLE = JL.PICKLE
LOOKS = {'lucia': 'nicole', 'jason': 'hitman'}
NAMES = {'nicole': 'Nicole', 'hitman': 'Niko Bellic'}
# Kodak's (cs_tal_kb) kits in the save whose cache entries are Niko's (cs_hitman) own pieces with the kit id changed
DRAWN_AS = {'443db09c': '170f2941', '8473d44f': '8ef98587', 'c19cac13': '053530ba', '95ca904f': '934d0ddf'}
WORDS = ['From a community save', 'Written the way a community save holds it, with its clothes. Nobody has confirmed it '
         'in the game yet.', 'His clothes, in the outfit he wears']


def go(b, who, **c):
    return L.apply(b, {'experimental': True, who: c})


def data(who):
    return CW.COMMUNITY['%s/%s' % (who, LOOKS[who])]


def clean(who):
    """A synthetic save with the character's own look (test_mandysave_157 for Lucia, test_beardfix_158 for Jason)."""
    return MS.save() if who == 'lucia' else BF.save()


def state(b, who):
    t = fl.Save(b).text(P.LOOKS)
    st = L.worn_state(t, who)
    return ({s: [k for k, _ in kits] for s, _, kits in L.records(t, who)}, list(st['kits'][1]),
            [bytes(e) for e in st['cache'][1]], {k: v[1] for k, v in st['ptr'].items()})


def look_kits(who):
    p = L.PRESETS[(who, LOOKS[who])]
    return {k for g in L.GROUPS for k, _ in p[g]}


class Data(unittest.TestCase):
    def test_names_status_and_no_duplicates(self):
        """One look each, over the generated one: the name, 'community', never confirmed or proven; read() gives
        'fromSave' and 'tested' False and the generated list no longer has them. Nicole credits the save's creator and
        is "Not tested yet"; Niko Bellic (1.60.0) is the confirmed recipe, "Confirmed on PS5 (community)", no creator.
        1.60.0 (testedflips): players have seen Nicole in the game on a PS5, so she is "Confirmed by players" (no label
        of her own) with the note about the scars and smudged make-up they saw."""
        r = L.read(MS.save())
        for who, pid in LOOKS.items():
            p = L.PRESETS[(who, pid)]
            self.assertEqual(p['name'], NAMES[pid])
            self.assertEqual((p['src'], p['cw'], p['community'], p['gen']), ('community', True, True, False))
            self.assertEqual(p['about'], 'From a community save by 1djj' if who == 'lucia' else '')
            self.assertFalse(p.get('confirmed'))
            self.assertNotIn((who, pid), L.PROVEN)
            e = [x for x in r['presets'][who] if x['id'] == pid]
            self.assertEqual(len(e), 1)
            self.assertEqual((e[0]['name'], e[0]['src'], e[0]['fromSave'], e[0]['tested'], e[0]['confirmed']),
                             (NAMES[pid], 'community', True, False, False))
            if who == 'lucia':
                pc = {'platform': 'PS5', 'note': 'Some players see scars and smudged make-up on her',
                      'source': L.PLAYER_CONFIRMED['nicole']['source']}
                self.assertEqual(L.player_confirmed(p), pc)
                self.assertEqual(e[0]['playerConfirmed'], pc)
                self.assertNotIn('label', e[0]['playerConfirmed'])
            else:
                self.assertEqual(e[0]['playerConfirmed']['label'], 'Confirmed on PS5 (community)')
            self.assertIn('outfit', e[0]['parts'])
            self.assertFalse([x for x in L.generated()[who] if x['id'] == pid])
            self.assertEqual(sum(x['name'] == NAMES[pid] for x in r['presets'][who]), 1)
            self.assertEqual(len({x['id'] for x in r['presets'][who]}), len(r['presets'][who]))
        self.assertNotIn(('lucia', 'nicole'), CW.LOOKS)                       # not one of the confirmed looks

    def test_the_saves_kits(self):
        """The look kits are the save's (the character's own left out, Nicole's brows ed030e9a, one of Lucia's own
        brows kits, kept as the save has it); Niko's are Kodak's head, eyes, hair and brows with Niko's hands, feet,
        brows and clothes."""
        n = L.PRESETS[('lucia', 'nicole')]
        self.assertEqual([k for k, _ in n['face']], ['7283cce7', 'aab77ede', '363897d8', 'ed030e9a', 'bdee046e', 'a28df068', '14e0819e'])
        self.assertEqual([k for k, _ in n['hair']], ['05867ad9', 'ab69479f'])
        self.assertEqual(len(n['body']), 30)
        self.assertEqual([k for k, _ in n['outfit']], ['9e924043', '22b487e0', 'a81f31b0', '03397b6e', 'efaf92ce', '258d6501',
                                                       'c1115b40', '070ef40d', 'ec487e52'])
        # the 1.59.1 Niko, still known (1.60.0, charlooks.LEGACY): its look kits, and its outfit as the save has it
        j = data('jason')
        self.assertEqual([k for k, _ in j['face']], ['95ca904f', '443db09c', '8473d44f', 'ad50de1a', '10db4714', '29cc4614', '0b4c03e5'])
        self.assertEqual([k for k, _ in j['hair']], ['c19cac13'])
        self.assertEqual([k for k, _ in j['body']], ['c03ab001', '8c352341', '6326fdcb', 'c8679107', 'b654e5b7', '86ab54ee'])
        self.assertEqual(j['outfit'], [['c13e6c56', L.BASE], ['0e88fd75', L.BASE], ['e56230f8', '8b3a54bc'], ['38c22bfa', L.BASE],
                                       ['8b73b08d', '788c69c1']])
        self.assertEqual(L.LEGACY[('jason', 'hitman')], {k for g in L.GROUPS for k, _ in j[g] if k not in C.OWN['jason']})
        self.assertTrue(L.LEGACY[('jason', 'hitman')] <= L.WORN_KITS)
        for who, pid in LOOKS.items():
            d, p = data(who), L.PRESETS[(who, pid)]
            self.assertFalse({k for k, _ in d['worn']} & set(C.OWN[who]))       # never the player's own pieces
            self.assertFalse(set(d['cache']) & set(C.OWN[who]))
            self.assertEqual(set(d['cache']), set(d['zone'] + d['after'] + d['looked']))
            if who == 'lucia':
                self.assertEqual(p['worn'], d['worn'])

    def test_own_entries_stay_this_looks(self):
        """The 1.59.1 Niko's entries of Kodak's kit ids were his look's only: Kodak (tal_kb) writes the entries built
        from the game's data and read() tells the looks apart. 1.60.0: Niko writes the recipe's cache, none of those."""
        b = BF.save()
        kodak = L.PRESETS[('jason', 'tal_kb')]
        for k in DRAWN_AS:
            self.assertNotEqual(L.ALL_CACHE[k], data('jason')['cache'][k].encode(), k)
            self.assertNotIn(k, L.COMMUNITY_CACHE)
        out, _ = go(b, 'jason', preset='tal_kb')
        _, _, cache, _ = state(out, 'jason')
        got = {L._kitid(e): e for e in cache}
        for k, _ in kodak['worn']:
            self.assertEqual(got[k], L.ALL_CACHE[k], k)
        self.assertEqual(L.read(out)['characters']['jason']['now'], 'tal_kb')
        out, _ = go(b, 'jason', preset='hitman')
        _, _, cache, _ = state(out, 'jason')
        got = {L._kitid(e): e for e in cache}
        self.assertFalse(set(DRAWN_AS) & set(got))
        self.assertEqual(b'[' + b','.join(cache) + b']', L.NK_CACHE)
        self.assertEqual(L.read(out)['characters']['jason']['now'], 'hitman')
        over, _ = go(out, 'jason', preset='tal_kb')                         # Kodak over Niko: Kodak's own entries again
        got = {L._kitid(e): e for e in state(over, 'jason')[2]}
        for k in DRAWN_AS:
            self.assertEqual(got[k], L.ALL_CACHE[k], k)
        self.assertEqual(L.read(over)['characters']['jason']['now'], 'tal_kb')

    @unittest.skipUnless(PICKLE.exists(), 'the game data records are not on this machine')
    def test_drawn_as_niko(self):
        """Each of those four entries is the entry of Niko's own piece (built from the game's data) with the kit id
        changed: the head and eyes with every item of a tag, the hair and brows with the last item (1.58.0's rule)."""
        spec = importlib.util.spec_from_file_location('gen_charlookscache', ROOT / 'tools' / 'gen_charlookscache.py')
        G = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(G)
        recs = pickle.loads(PICKLE.read_bytes())
        for k, niko in DRAWN_AS.items():
            built = []
            for rule in (G.tags, G.last_tags):
                old, G.tags = G.tags, rule
                try:
                    built.append(G.entry(recs, int(niko, 16))[0].replace('0x' + niko, '0x' + k, 1))
                finally:
                    G.tags = old
            self.assertIn(data('jason')['cache'][k], built, k)


class Write(unittest.TestCase):
    def test_reproduces_the_save(self):
        """On a clean save: the look records hold the look's kits; the worn record ends with the save's worn pieces
        (drawn pieces and clothes) in the save's order; the cache has the save's entries byte for byte, its zone from
        entry 12 in the save's order and the rest past entry 22 in the save's order; both pointers on the worn record;
        the same edit again changes nothing. (Nicole; 1.60.0: Niko is the recipe, tests/test_nikolook_160.py)"""
        for who in ('lucia',):
            b = clean(who)
            d = data(who)
            out, log = go(b, who, preset=LOOKS[who])
            self.assertEqual(log[0]['parts'], list(L.PARTS))
            self.assertEqual((log[0]['confirmed'], log[0]['tested'], log[0]['players']), (False, False, True))   # testedflips
            recs, worn, cache, ptr = state(out, who)
            kits = look_kits(who)
            self.assertTrue(kits <= set(recs[MS.LOOK]), (who, kits - set(recs[MS.LOOK])))     # the base look record
            self.assertEqual([list(x) for x in worn if x[0] in {k for k, _ in d['worn']}], d['worn'], who)
            ids = [L._kitid(e) for e in cache]
            self.assertEqual(ids[L.CACHE_A:L.CACHE_A + len(d['zone'])], d['zone'][:L.CACHE_B], who)
            after = [k for k in ids if k in set(d['after'] + d['looked'])]
            self.assertEqual(after, d['after'] + d['looked'], who)
            for e in cache:
                k = L._kitid(e)
                if k in d['cache']:
                    self.assertEqual(e, d['cache'][k].encode(), (who, k))
            self.assertEqual(set(d['cache']) - set(ids), set(), who)
            self.assertEqual(ptr, {L.K_ACTIVE: '9d26590d', L.K_LAST: '9d26590d'})
            self.assertEqual(go(out, who, preset=LOOKS[who]), (out, []), who)
            self.assertEqual(L.read(out)['characters'][who]['now'], LOOKS[who])

    def test_put_back_byte_for_byte(self):
        """The kept copy gives the save back byte for byte, every part and alone; 'own' without a copy takes the
        look's pieces out of the worn record and the cache."""
        for who in L.WHO:
            b = clean(who)
            own = L.read(b)['characters'][who]['own']
            for parts in (None, ['face'], ['hair'], ['body'], ['outfit'], ['face', 'hair', 'body']):
                c = {'preset': LOOKS[who], **({'parts': parts} if parts else {})}
                out, _ = go(b, who, **c)
                self.assertNotEqual(out, b, (who, parts))
                back, log = go(out, who, restore=own)
                self.assertEqual(back, b, (who, parts))
                self.assertEqual(log[0]['look'], 'restore')
            out, _ = go(b, who, preset=LOOKS[who])
            back, _ = go(out, who, preset='own')
            _, worn, cache, _ = state(back, who)
            p = L.PRESETS[(who, LOOKS[who])]
            look = ({k for k, _ in data(who)['worn']} if who == 'lucia' else {k for g in L.GROUPS for k, _ in p[g]}) - {
                k for k, _ in p['outfit']}
            self.assertFalse(look & {k for k, _ in worn}, who)
            self.assertFalse(look & {L._kitid(e) for e in cache}, who)
            self.assertEqual(L.read(back)['characters'][who]['now'], 'own')

    def test_his_beard_goes_his_skin_stays(self):
        """Niko on a Jason with a barber beard worn: the beard and stubble leave the worn outfit and the look records.
        1.60.0: the recipe's lists are written whole, so of his facial kits only the skin overlay 0a10293e they hold
        stays (the barber beard colour kits go with the rest of his kits outside the lists)."""
        b = BF.save(BF.FACIAL)
        out, _ = go(b, 'jason', preset='hitman')
        self.assertFalse([k for k in BF.FACIAL if k in MS.kits(out, BF.WORN, 'jason')])
        recs = MS.kits(out, BF.LOOK, 'jason')
        self.assertNotIn('a2793f3a', recs)
        self.assertNotIn('1f9f4954', recs)
        self.assertEqual([k for k in BF.FACIAL if k in recs], ['0a10293e'])
        back, _ = go(out, 'jason', restore=L.read(b)['characters']['jason']['own'])
        self.assertEqual(back, b)

    def test_barber_row(self):
        """1.59.1's Niko kept Jason's barber hairstyle row, as the save does; 1.60.0's recipe takes it out."""
        p = L.PRESETS[('jason', 'hitman')]
        self.assertTrue(L.cuts_style('jason', p, list(L.PARTS)))


@unittest.skipUnless(SAVE.exists() and JL.PS5_ZIP.exists() and JL.ROWS[0].exists(),
                     'the community save or clean game-written saves are not on this machine')
class AgainstTheSave(unittest.TestCase):
    """Our write on clean game-written saves against the community save (kit ids and cache entries only)."""

    @classmethod
    def setUpClass(cls):
        cls.ref = SAVE.read_bytes()
        assert hashlib.sha256(cls.ref).hexdigest() == SAVE_SHA
        with zipfile.ZipFile(JL.PS5_ZIP) as z:
            cls.bases = {'zip SARC0002': z.read('sdimg_SAVEDATASARC0002/SARC0002'), 'SARC0001': JL.ROWS[0].read_bytes()}

    def test_reads_as_the_looks(self):
        r = L.read(self.ref)['characters']
        self.assertEqual((r['lucia']['now'], r['jason']['now']), ('nicole', 'hitman'))

    def test_against_the_save(self):
        report = []
        for who in ('lucia',):                     # (1.60.0: Jason's Niko is the recipe, tests/test_nikolook_160.py)
            kits = look_kits(who)
            own = set(C.OWN[who])
            rrecs, rworn, rcache, rptr = state(self.ref, who)
            rids = [L._kitid(e) for e in rcache]
            for name, b in self.bases.items():
                if L.read(b)['characters'][who]['now'] != 'own':
                    continue
                out, _ = go(b, who, preset=LOOKS[who])
                recs, worn, cache, ptr = state(out, who)
                for slot, ks in recs.items():
                    if slot not in rrecs:
                        continue
                    mine, theirs = [k for k in ks if k in kits], [k for k in rrecs[slot] if k in kits]
                    self.assertEqual(sorted(mine), sorted(theirs), (who, name, '%08x' % slot))
                    if mine != theirs:
                        report.append('%s %s %08x: the look kits in another order' % (who, name, slot))
                # the worn record: the save's, less the character's own pieces, in its order
                self.assertEqual([x for x in worn if x[0] not in own and x[0] in {k for k, _ in rworn}],
                                 [x for x in rworn if x[0] not in own], (who, name))
                left = [k for k, _ in rworn if k in own]
                if left:
                    report.append('%s %s worn: the save also wears %s of the character\'s own' % (who, name, left))
                # the cache: the save's look entries, byte for byte; from entry 12 those the save has in 12-21, in its
                # order; the ones it has in 0-11 past entry 22, as for the confirmed looks
                ids = [L._kitid(e) for e in cache]
                d = data(who)
                zone = [k for k in rids[L.CACHE_A:L.CACHE_A + L.CACHE_B] if k in d['zone']]
                self.assertEqual(zone, d['zone'], (who, name))
                self.assertEqual(ids[L.CACHE_A:L.CACHE_A + len(zone)], zone[:L.CACHE_B], (who, name))
                for part in ('after', 'looked'):
                    self.assertEqual([k for k in ids if k in d[part]], [k for k in rids if k in d[part]], (who, name, part))
                ours = [k for k in ids if k in d['cache']]
                if ours != [k for k in rids if k in d['cache']]:
                    report.append('%s %s cache: the same entries, %s of the save’s 0-11 past entry 22 (as for the '
                                  'confirmed looks)' % (who, name, len([k for k in rids[:L.CACHE_A] if k in d['cache']])))
                for e in cache:
                    if L._kitid(e) in data(who)['cache']:
                        self.assertIn(e, rcache, (who, name, L._kitid(e)))
                extra = [k for k in rids if k not in ids and k != '00000000' and (k in own or k in L.ALL_CACHE or k in kits)]
                if extra:
                    report.append('%s %s cache: the save also has entries for %s' % (who, name, extra))
                self.assertEqual(ptr, rptr, (who, name))
                if who == 'jason':
                    self.assertEqual(JL.rows(out), JL.rows(b), name)               # the barber rows as they were
                back, blog = go(out, who, restore=L.read(b)['characters'][who]['own'])
                want = b
                if name == 'zip SARC0002':
                    # 1.60.0 (piercings-160, test_piercings_160): this base is a Story hairstyles write of Chapter 2
                    # waves a187dec1 beside her barber row 1b4dbfc8 (a hairstyle row next to hair the barber doesn't
                    # sell: the piercings and the ponytail), so Put back leaves that row out. The only difference
                    # from the base is that row and its Items entry, taken out by the Remove write (cut_style).
                    s = fl.Save(b)
                    t, kept, _ = BB.cut_style(s.text(money.SEC_INV), who)
                    self.assertEqual(kept['item'], '1b4dbfc8')
                    s.set_text(money.SEC_INV, t)
                    want = s.build()
                    self.assertNotEqual(want, b)
                    self.assertEqual((blog[0]['styleRow'], blog[0]['styleItem']), ('left', '1b4dbfc8'), (who, name))
                else:                                   # its row names the hair she wears: the row comes back
                    self.assertEqual(blog[0].get('styleRow'), 'back', (who, name))
                self.assertEqual(back, want, (who, name))
        print('\nNiko Bellic and Nicole against the community save, what still differs:\n  ' + '\n  '.join(report))


class Page(unittest.TestCase):
    def test_words(self):
        """Where the look comes from (NPC swap), its note (Character looks), Jason's clothes part, in every language;
        a community look can take the clothes part and stays "not tested yet" with it."""
        self.assertIn("p.src === 'community' ? 'From a community save'", APP)
        self.assertIn("if (p.src === 'community' && !clPlayers(p)) notes.push(`<li>${esc('%s')}</li>`);" % WORDS[1], APP)
        self.assertIn("const clCw = p => !!(p?.confirmed || p?.fromSave);", APP)
        self.assertIn("(g !== 'outfit' || clCw(p) || clPieces(p))", APP)   # 1.60.0: or a look's pieces (Kodak's chain)
        self.assertIn("'%s'" % WORDS[2], APP)
        self.assertIn("(c.parts || []).includes('outfit') && c.confirmed !== false ? 'With her clothes'", APP)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in WORDS:
                self.assertIn(k, d, code)
                self.assertNotEqual(d[k], k, code)
                self.assertNotIn(chr(0x2014), d[k], code)
        for f in ('engine/charlooks.py', 'tools/gen_charlooksworn.py', 'tests/test_nikonicole_1591.py'):
            self.assertNotIn(chr(0x2014), (ROOT / f).read_text(encoding='utf-8'), f)


if __name__ == '__main__':
    unittest.main()
