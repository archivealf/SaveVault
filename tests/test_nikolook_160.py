"""Niko Bellic on Jason, written whole as a recipe confirmed on a PS5 holds it (1.60.0, nikolook-160). engine/charlooks.py:
NIKO BELLIC CONFIRMED ON PS5; engine/nikolookdata.py (tools/gen_nikolook.py).

Checked here, on a synthetic save (test_beardfix_158's Jason with a director section added: other owners' rows around
his) and, when they are on this machine, on game-written saves with his barber hairstyle row: the four records hold
34, 34, 20 and 38 kits (the copy the same as the base), Niko's head 170f2941 third in the worn record and Jason's
T-shirt last; the render cache is the recipe's 27 records, text for text (repeated keys and 64-bit references kept);
both outfit pointers, the armour flag and the sweat and dirt as the recipe sets them; Jason's director rows are the
recipe's two at the place of his first one; his hairstyle row is out; nothing else of the save changes; the same edit
again changes nothing; the kept copy (as the page keeps and sends it) gives the save back byte for byte; 'own' without
it takes the look's pieces and the recipe's cache entries out. The look is offered as "Confirmed on PS5 (community)"
with its note, in every language, and npcdress's guard and the "now" line see it."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import hashlib
import json
import re
import subprocess
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import barber as BB
import charlooks as L
import charlooksdata as C
import featurelib as fl
import guns
import money
import nikolookdata as NK
import npcdress as ND
import player as P
import test_beardfix_158 as BF
import test_jasonlook_159 as JL

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
WDX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
LANGS = JL.LANGS
RECIPE_JSON = pathlib.Path('/home/helm/projects/gta-6-save/dev_scratch/research/niko-160/niko.json')
SHA = '889563087a0f37c2bd4b3c8702e300c0ff9b96ffdd9621815fd785611989fee8'
OWNER = 120274932
DIRECTOR = 0x20c37cf5
OTHER = -799506017                                       # another owner's rows, as game-written saves hold them
WORDS = ['Confirmed on PS5 (community)', 'Load the edited slot from Load Game to see it',
         'Written whole, as confirmed on a PS5: Niko’s face, glasses, trousers and shoes with Jason’s own T-shirt.']
COUNTS = {0x3db5f65a: 34, 0x2750d0b2: 34, 0x9d26590d: 20, 0x13cbed55: 38}


def row(owner, n):
    return ('{"$0x6930c493":%d,"$0xac7773e7":0,"$0x477567c0":%s,"$0x1f53b786":true,"$0x5cceffc2":%d,"$0x8eb9f985":0,'
            '"$0x2bc9c355":true,"$0xde26ece4":2,"$0x29162931":{"$data":"0x00000000"},"$0x3b715a02":{"$data":"0x%s"}}'
            % (owner, 'true' if n else 'false', n, '44e21c90' if n else '00000000'))


DIR_ROWS = [row(OTHER, 1), row(OWNER, 0), row(OTHER, 2), row(OWNER, 1), row(OWNER, 2)]


def save():
    """test_beardfix_158's synthetic save (Jason's own look) with a director section: Jason's rows among others'."""
    s = fl.Save(BF.save())
    d = json.dumps({'$0x24d043f2': {'$0x20c37cf5': {'$0x45a134ec': {'$0xb77ca06f': []}}}}, separators=(',', ':'))
    d = d.replace('[]', '[' + ','.join(DIR_ROWS) + ']').encode()
    return money.repad(synth.container([(e[0], t) for e, t in zip(s.ents, s.secs)] + [(DIRECTOR, d)]))


def go(b, **c):
    return L.apply(b, {'experimental': True, 'jason': c})


def slots(b):
    return L._slots(fl.Save(b).text(P.LOOKS), 'jason')


def entry(b):
    """Jason's PlayerAppearance entry, every repeated key kept (a list of pairs at every object)."""
    t = fl.Save(b).text(P.LOOKS)
    m = L._entry(t, 'jason')
    return {k: t[vs:ve] for k, (vs, ve) in m.items()}


def pairs(raw):
    return json.loads(raw, object_pairs_hook=lambda p: p)


def director(b):
    _, rows = L.director_rows(fl.Save(b).text(DIRECTOR))
    return rows


def own_copy(b):
    """The kept copy as the page keeps it (localStorage: JSON) and sends it back."""
    return json.loads(json.dumps(L.read(b)['characters']['jason']['own']))


def appearance_changes(test, b, out, name=''):
    """In PlayerAppearance: Lucia's entry as it was and, in Jason's, only the four records, the pointers, the armour flag,
    the sweat and dirt (now 0) and the cache."""
    a, z = json.loads(fl.Save(b).text(P.LOOKS)), json.loads(fl.Save(out).text(P.LOOKS))
    ea, ez = (d[fl.CODE][fl.key(P.LOOKS)][L.K_OUTFITS] for d in (a, z))
    jkey = '0x%08x' % OWNER
    test.assertEqual([x for x in ea if x.get('$key') != jkey], [x for x in ez if x.get('$key') != jkey], name)
    a[fl.CODE][fl.key(P.LOOKS)][L.K_OUTFITS] = z[fl.CODE][fl.key(P.LOOKS)][L.K_OUTFITS] = None
    test.assertEqual(a, z, name)                                     # the rest of the section
    ja = next(x for x in ea if x['$key'] == jkey)
    jz = next(x for x in ez if x['$key'] == jkey)
    test.assertEqual(list(ja), list(jz), name)
    test.assertLessEqual({k for k in ja if ja[k] != jz[k]},
                         {L.K_SAVED, L.K_CACHE, L.K_ACTIVE, L.K_LAST, '$0x65be54f8', L.K_RPG}, name)
    ra = {r['$key']: r for r in ja[L.K_SAVED]}
    rz = {r['$key']: r for r in jz[L.K_SAVED]}
    test.assertEqual(list(ra), list(rz), name)
    test.assertLessEqual({k for k in ra if ra[k] != rz[k]}, {'0x%08x' % x for x in COUNTS}, name)
    if L.K_RPG in ja:
        test.assertLessEqual({k for k in ja[L.K_RPG] if ja[L.K_RPG][k] != jz[L.K_RPG][k]}, set(NK.FIELDS), name)
        for k in NK.FIELDS:
            if k in jz[L.K_RPG]:
                test.assertEqual(jz[L.K_RPG][k], 0, (name, k))
    if '$0x65be54f8' in jz:
        test.assertIs(jz['$0x65be54f8'], True, name)
    return ja, jz


def real():
    return [(p.name, p.read_bytes()) for p in JL.ROWS if p.exists()]


class Data(unittest.TestCase):
    def test_cache_text(self):
        """The cache is the recipe's text (its sha256), 27 records: the 12 entries in order, head third, then 15 empty
        ones. It holds repeated keys (which a parse and write again would lose) and 64-bit references."""
        self.assertEqual(hashlib.sha256(NK.CACHE.encode('ascii')).hexdigest(), SHA)
        self.assertEqual(NK.CACHE_SHA256, SHA)
        ids = [L._kitid(e) for e in L.NK_SPLIT]
        self.assertEqual(len(ids), 27)
        self.assertEqual(ids[:12], NK.CACHE_KITS)
        self.assertEqual(ids[2], '170f2941')
        self.assertEqual(ids[12:], ['00000000'] * 15)
        self.assertTrue(all(e == L.EMPTY_ENTRY for e in L.NK_SPLIT[12:]))
        twice = []
        json.loads(NK.CACHE, object_pairs_hook=lambda p: twice.append(len(p) - len({k for k, _ in p})) or dict(p))
        self.assertGreater(sum(twice), 0)                                 # repeated keys are there
        self.assertNotEqual(json.dumps(json.loads(NK.CACHE), separators=(',', ':')), NK.CACHE)
        self.assertEqual(len(re.findall(r'"0x[0-9a-f]{16}"', NK.CACHE)), 208)

    def test_lists(self):
        """The four lists: counts, the copy the same as the base, the story record the base and four extras, the head
        third and the T-shirt last in the worn record, the donor's jacket and undershirt left out, Jason's seven
        replaced kits gone."""
        r = NK.RECORDS
        self.assertEqual({int(k, 16): len(v) for k, v in r.items()}, COUNTS)
        self.assertEqual(r[NK.COPY], r[NK.BASE])
        self.assertEqual(r[NK.STORY], r[NK.BASE] + ['0e88fd75', 'c13e6c56', '38c22bfa', 'afec22c6'])
        self.assertEqual(r[NK.ACTIVE][2], '170f2941')
        self.assertEqual(r[NK.ACTIVE][-1], 'afec22c6')
        for x in NK.OMITTED_TOPS:
            self.assertFalse(any(x['kit'] in v for v in r.values()), x)
        for gone, kept in NK.REPLACED.items():
            self.assertFalse(any(gone in v for v in r.values()), gone)
            self.assertIn(kept, r[NK.BASE])
        self.assertEqual(NK.OWNER, int(NK.TARGET, 16))
        self.assertEqual(NK.OWNER, P.OUTFIT_KEY['jason'])

    @unittest.skipUnless(RECIPE_JSON.exists(), 'the recipe file is not on this machine')
    def test_generated_from_the_recipe(self):
        p = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_nikolook.py'), str(RECIPE_JSON), '--check'],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_the_look(self):
        """One Niko Bellic on Jason, over the generated one and the 1.59.1 community save's: written whole, "Confirmed on
        PS5 (community)" with its note, not proven by our console, no creator named."""
        p = L.PRESETS[('jason', 'hitman')]
        self.assertEqual((p['name'], p['recipe'], p['whole'], p['cw'], p['community'], p['gen']),
                         ('Niko Bellic', True, True, True, True, False))
        self.assertEqual(p['about'], '')
        self.assertNotIn(('jason', 'hitman'), L.PROVEN)
        self.assertNotIn(('jason', 'hitman'), L.COMMUNITY)
        self.assertIn(('jason', 'hitman'), L.LEGACY)
        pc = L.player_confirmed(p)
        self.assertEqual(pc, {'platform': 'PS5', 'note': WORDS[1], 'source': 'a community-confirmed recipe (PS5)',
                              'label': WORDS[0]})
        e = [x for x in L.read(save())['presets']['jason'] if x['id'] == 'hitman']
        self.assertEqual(len(e), 1)
        self.assertEqual(e[0]['playerConfirmed'], pc)
        self.assertEqual((e[0]['tested'], e[0]['fromSave'], e[0]['about']), (False, True, ''))
        self.assertEqual(e[0]['parts'], list(L.PARTS))
        self.assertFalse([x for x in L.generated()['jason'] if x['id'] == 'hitman'])
        self.assertFalse(L.skin_unsure(p))
        self.assertTrue(L.cuts_style('jason', p, list(L.PARTS)))


class Write(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = save()
        cls.out, cls.log = go(cls.b, preset='hitman')

    def test_four_counts_head_and_tshirt(self):
        r = slots(self.out)
        self.assertEqual({s: len(r[s][1]) for s in COUNTS}, COUNTS)
        self.assertEqual(r[0x2750d0b2][1], r[0x3db5f65a][1])
        worn = [k for k, _ in r[L.WORN][1]]
        self.assertEqual(worn[2], '170f2941')
        self.assertEqual(worn[-1], 'afec22c6')
        self.assertTrue(all(s == NK.STATE for x in COUNTS for _, s in r[x][1]))
        self.assertEqual(self.log[0]['parts'], list(L.PARTS))
        self.assertEqual((self.log[0]['players'], self.log[0]['tested'], self.log[0]['director']), (True, False, 'written'))

    def test_cache_27_records_text_for_text(self):
        t = fl.Save(self.out).text(P.LOOKS)
        st = L.worn_state(t, 'jason')
        self.assertEqual(len(st['cache'][1]), 27)
        self.assertEqual(bytes(t[slice(*st['cache'][0])]), NK.CACHE.encode('ascii'))
        self.assertEqual(hashlib.sha256(bytes(t[slice(*st['cache'][0])])).hexdigest(), SHA)
        self.assertEqual({k: v[1] for k, v in st['ptr'].items()}, {L.K_ACTIVE: '9d26590d', L.K_LAST: '9d26590d'})

    def test_only_jason_appearance_and_director_rows_change(self):
        """Every other section byte for byte; in PlayerAppearance Lucia's entry as it was and, in Jason's, only the four
        records, the pointers, the armour flag, the sweat and dirt and the cache; his director rows the recipe's at the
        place of his first, the others' in their order."""
        s0, s1 = fl.Save(self.b), fl.Save(self.out)
        changed = {s0.ents[i][0] for i in range(len(s0.secs)) if s0.secs[i] != s1.secs[i]}
        self.assertEqual(changed, {P.LOOKS, DIRECTOR})                 # (this save has no hairstyle row for him)
        appearance_changes(self, self.b, self.out)
        rows = director(self.out)
        self.assertEqual([r for r, o in rows if o != OWNER], [r.encode() for r in DIR_ROWS if '%d' % OWNER not in r])
        self.assertEqual([r for r, _ in rows], [DIR_ROWS[0].encode()] + L.NK_ROWS + [DIR_ROWS[2].encode()])

    def test_same_edit_again(self):
        self.assertEqual(go(self.out, preset='hitman'), (self.out, []))
        self.assertEqual(go(self.b, preset='hitman', parts=['face']), (self.out, self.log))   # whole, whatever is ticked

    def test_put_back_byte_for_byte(self):
        own = own_copy(self.b)
        self.assertEqual(set(own['whole']), {'records', 'cache', 'fields', 'director'})
        self.assertEqual(own['whole']['director'], {'rows': [[i, r] for i, r in enumerate(DIR_ROWS) if '%d' % OWNER in r],
                                                    'n': len(DIR_ROWS)})
        back, log = go(self.out, restore=own)
        self.assertEqual(back, self.b)
        self.assertEqual((log[0]['look'], log[0]['director'], log[0]['cache']), ('restore', 'back', True))
        self.assertEqual(go(back, restore=own), (back, []))

    def test_own_without_the_copy(self):
        """'own' without a copy: his own look in the records, Niko's pieces out of the worn record, the recipe's cache
        entries empty ones; the "now" line says his own look."""
        back, _ = go(self.out, preset='own')
        t = fl.Save(back).text(P.LOOKS)
        st = L.worn_state(t, 'jason')
        look = {k for g in L.GROUPS for k, _ in L.PRESETS[('jason', 'hitman')][g]}
        self.assertFalse(look & {k for k, _ in st['kits'][1]})
        self.assertFalse(L.NK_ENTRIES & set(st['cache'][1]))
        self.assertEqual(L.read(back)['characters']['jason']['now'], 'own')
        self.assertEqual(go(back, preset='own'), (back, []))
        # a copy kept before 1.60.0 (no 'whole'): the same for the cache
        own = own_copy(self.b)
        del own['whole']
        old, _ = go(self.out, restore=own)
        self.assertFalse(L.NK_ENTRIES & set(L.worn_state(fl.Save(old).text(P.LOOKS), 'jason')['cache'][1]))

    def test_another_look_over_it(self):
        """Kodak over Niko: his own entries in the zone, the recipe's entries out; the kept copy still puts the save back."""
        k, _ = go(self.out, preset='tal_kb')
        st = L.worn_state(fl.Save(k).text(P.LOOKS), 'jason')
        self.assertFalse(L.NK_ENTRIES & set(st['cache'][1]))
        self.assertEqual(L.read(k)['characters']['jason']['now'], 'tal_kb')

    def test_now_line_and_npcdress_guard(self):
        """The "now" line (read() 'now', npcnow) says Niko Bellic with his drawing data; npcdress sees the look on, its
        pieces with their entries, Jason's T-shirt and Niko's clothes as clothes, and its guard writes nothing."""
        c = L.read(self.out)['characters']['jason']
        self.assertEqual((c['now'], c['cacheMissing']), ('hitman', False))
        nd = ND.read(self.out)['jason']
        self.assertTrue(nd['on'])
        self.assertIn('170f2941', nd['pieces'])
        self.assertIn(['afec22c6', NK.STATE], nd['clothes'])
        for k in ('0e88fd75', 'c13e6c56', '38c22bfa', 'd770593c'):      # cargo trousers, sneakers, glasses, body hair
            self.assertIn([k, NK.STATE], nd['clothes'])
        held = ND.hold(self.out)
        self.assertEqual(set(held['jason']['entries']), {k for k in nd['pieces'] if k in NK.CACHE_KITS})
        self.assertEqual(ND.rekeep(self.out, held), (self.out, []))


@unittest.skipUnless(real(), 'the game-written saves are not on this machine')
class GameWritten(unittest.TestCase):
    """Game-written saves with Jason's own look and one barber hairstyle row (read only)."""

    def test_each(self):
        for name, b in real():
            out, log = go(b, preset='hitman')
            r = slots(out)
            self.assertEqual({s: len(r[s][1]) for s in COUNTS}, COUNTS, name)
            self.assertEqual([k for k, _ in r[L.WORN][1]][2], '170f2941', name)
            self.assertEqual(log[0]['styleRow'], 'out', name)
            self.assertEqual(JL.rows(out)['style'], [], name)
            for k in ('colour', 'beard', 'beardColour', 'chest'):
                self.assertEqual(JL.rows(out)[k], JL.rows(b)[k], (name, k))
            s0, s1 = fl.Save(b), fl.Save(out)
            changed = {s0.ents[i][0] for i in range(len(s0.secs)) if s0.secs[i] != s1.secs[i]}
            self.assertEqual(changed, {P.LOOKS, DIRECTOR, money.SEC_INV}, name)
            ja, jz = appearance_changes(self, b, out, name)
            self.assertIn(L.K_RPG, jz, name)
            self.assertEqual([jz[L.K_RPG][k] for k in NK.FIELDS], [0, 0, 0], name)
            self.assertNotEqual(ja[L.K_RPG], jz[L.K_RPG], name)          # (every one of these saves had sweat or dirt)
            self.assertEqual(log[0]['fields'], sorted(k for k in NK.FIELDS if ja[L.K_RPG][k] != 0), name)
            # the inventory: only Jason's, one row fewer
            _, i0 = guns._inventories(s0.text(money.SEC_INV))
            _, i1 = guns._inventories(s1.text(money.SEC_INV))
            self.assertEqual([x for n, x in enumerate(i0) if n != guns.NTH['jason']],
                             [x for n, x in enumerate(i1) if n != guns.NTH['jason']], name)
            rows0, rows1 = director(b), director(out)
            self.assertEqual([x for x in rows0 if x[1] != OWNER], [x for x in rows1 if x[1] != OWNER], name)
            self.assertEqual([x for x, o in rows1 if o == OWNER], L.NK_ROWS, name)
            at0 = next(i for i, (_, o) in enumerate(rows0) if o == OWNER)
            self.assertEqual([o for _, o in rows1][at0:at0 + 2], [OWNER, OWNER], name)
            st = L.worn_state(fl.Save(out).text(P.LOOKS), 'jason')
            self.assertEqual(len(st['cache'][1]), 27, name)
            self.assertEqual(go(out, preset='hitman'), (out, []), name)
            back, _ = go(out, restore=own_copy(b))
            self.assertEqual(back, b, name)
            self.assertEqual(L.read(out)['characters']['jason']['now'], 'hitman', name)


class Page(unittest.TestCase):
    def test_words(self):
        """The tag and the note of the report, the parts note, in every language; the kept copy's 'whole' kept and sent
        back; a whole look sends every part."""
        self.assertIn("const clPlayersLabel = p => (typeof p?.playerConfirmed?.label === 'string' && p.playerConfirmed.label) || 'Confirmed by players';", APP)
        self.assertIn("${sign('tested')}${esc(clPlayersLabel(p))}</span>", APP)
        self.assertIn("if (clPlayers(p) && p.playerConfirmed.note) notes.push(", APP)
        self.assertIn("if (p.src === 'community' && !clPlayers(p)) notes.push(", APP)
        self.assertIn("const CL_WHOLE_NOTE = '%s';" % WORDS[2], APP)
        self.assertIn("if (clWhole(p)) return [...CL_PARTS];", APP)
        self.assertIn("...(clWholeOk(own.whole) ? {whole: own.whole} : {})", APP)
        self.assertIn("...(clWholeOk(kept.whole) ? {whole: kept.whole} : {})", APP)
        self.assertIn("const whole = clWholeOk(v.restore.whole) ? {whole: v.restore.whole} : {};", APP)
        self.assertIn("gen: !!p.gen, playersLabel: clPlayers(p) ? clPlayersLabel(p) : '', whole: clWhole(p),", APP)
        self.assertIn("${E(p.playersLabel || 'Confirmed by players')}", WDX)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in WORDS:
                self.assertIn(k, d, code)
                self.assertNotEqual(d[k], k, code)
                self.assertNotIn(chr(0x2014), d[k], code)
        for f in ('engine/charlooks.py', 'engine/nikolookdata.py', 'tools/gen_nikolook.py', 'tests/test_nikolook_160.py'):
            text = (ROOT / f).read_text(encoding='utf-8')
            self.assertNotIn(chr(0x2014), text, f)


if __name__ == '__main__':
    unittest.main()
