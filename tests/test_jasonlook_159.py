"""The play-as look write for Jason (1.59.0, jasonlook-159; GitHub #331: on Xbox, 1.58.0, Cal changed Jason's body but
not his face or hair). engine/charlooks.py: THE PLAYER'S OWN SKIN STAYS, BROWS AND BEARDS, THE BARBER'S HAIRSTYLE ROW,
A LOOK WRITTEN WITHOUT ITS RENDER-CACHE ENTRIES; dev_scratch/research/npcswap-159/README.md the research.

Checked here: every look keeps the player's own skin overlays, make-up, decals and hair colours (and Jason's barber
colour kits) the way the confirmed looks do; Jason's looks wear and cache their brows and beards in the game-written
Hulk save's order; a Jason look with hair of its own takes his barber hairstyle row out and the kept copy puts it back
byte for byte; the render cache's tags carry every item (raw bytes against the working saves' own entries); the four
confirmed Lucia looks write exactly what 1.58.0 wrote; the page says to load the manual save again and warns about a
look written without its render-cache entries. When the community saves are on this machine (they stay where they are:
only kit ids and the game's own cache entries are compared), Farm Monster Man written on a clean Jason save is compared
with the game-written Hulk & Vicki Xbox save, the reference that works."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import hashlib
import importlib.util
import json
import os
import pickle
import re
import unittest
import zipfile

import synth  # noqa: F401  (puts engine on sys.path)
import barber as BB
import charlooks as L
import charlooksdata as C
import charlookscache as CC
import charlooksworn as CW
import featurelib as fl
import guns
import money
import player as P
import test_beardfix_158 as BF
import test_mandysave_157 as MS

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
DEV = pathlib.Path('/home/helm/projects/gta-6-save/saves')
PS5_ZIP = DEV / 'Grand_Theft_Auto_VI_PPSA01547_dec_MANDY.zip'
HULK = DEV / '0000-Save Game Data'                       # the game-written Hulk & Vicki Xbox save (owner's copy)
KEYS = ROOT.parent / 'save-garage' / 'data' / 'xbox' / 'keys.json'
if not KEYS.exists():
    KEYS = pathlib.Path('/home/helm/projects/gta-6-save/save-garage/data/xbox/keys.json')
PICKLE = pathlib.Path('/home/helm/sandbox/gamefiles/work/playaswrite158/records.pkl')
# game-written saves whose Jason has one barber hairstyle row (and his own look on)
ROWS = [DEV / 'SARC0001', DEV / 'SARC0005', DEV / 'SARC0002']
# 1.61.0 (npcapply): the load words are now three steps (test_npcapply_161); the second is the "load it again" one
LOAD = 'Still look like Jason or Lucia, or have the old hair? Load that same save once more. The game sometimes builds the old look on the first load. Nothing in the save changes between loads.'
SKIP = {w: '%s’s look was written, but without the game’s drawing data for it, because this save’s data is laid out in '
           'a way Save Garage hasn’t seen. The game may not show it. Keep a backup.' % P.NAME[w] for w in L.WHO}
NOW_WARN = 'Written without the game’s drawing data'
# 1.58.0's write of the four confirmed looks on test_mandysave_157's synthetic save (sha256, first 16 hex digits),
# every part: the tag fix and the new rules must leave these byte for byte
# 1.62.0 (vickihair-162): Vicki's whole look and hair part changed on purpose: the bun's cache entry 49ac91c5 was
# written with tint 255 instead of the working save's fixed 0 (charlooks HAIR_TINT); every other part is unchanged.
# 1.64.0 (vickihair-164, commit d21325b2): that tint-255 theory was WRONG. The bun's own entry holds Vicki's real
# magenta-over-black two-tone, which only draws at its confirmed tint 0 (SARC0007's own bytes); tint 255 made the game
# override it with Light Blonde, so she came out blonde with no tattoos. HAIR_TINT is now empty, so the bun is written
# at its own tint 0 again, byte-identical to the confirmed save. The same two hashes moved back: the whole look
# a943e3983d836ea4 -> dcabbac77d96fad5 and the hair part 37fedc72198f2586 -> 76ee31c3d193036b; face, body and outfit
# stand. This is a pure correction back to SARC0007, proven by charlooksworn: ALL_CACHE['49ac91c5'] is that save's bytes.
CONFIRMED = {
    ('mandy', None): 'd322b0999ed014bd', ('mandy', 'face'): '0f01492ec04a7007', ('mandy', 'hair'): '89f8a360df0e8842',
    ('mandy', 'body'): '9ac7d20d504baf84', ('mandy', 'outfit'): 'b0b1fdf5a9758f6d',
    ('vicki', None): 'dcabbac77d96fad5', ('vicki', 'face'): '99cd69239ab7a2b6', ('vicki', 'hair'): '76ee31c3d193036b',
    ('vicki', 'body'): '9c37e0114c1a5b1f', ('vicki', 'outfit'): '07be4935edeb7de8',   # 1.63.0 vicki1to1 + 1.63.1 vickibody: body + whole
    ('tal_sr', None): '9a4c9eb2bbabf3b6', ('tal_sr', 'face'): '0c8c1e05259d5752', ('tal_sr', 'hair'): 'c5e2f2279c2c8c99',
    ('tal_sr', 'body'): '7651e12722f1d3b3', ('tal_sr', 'outfit'): '3530c040212e9442',
    ('valentina', None): '5aca81280126bc3d', ('valentina', 'face'): 'd3f49538d69511b8',
    ('valentina', 'hair'): 'c31017f259690810', ('valentina', 'body'): '55e6e2eb3dabb955',
    ('valentina', 'outfit'): '40674e80d811bed9'}
JASON_LOOKS = ('cal', 'tal_kb', 'raymond', 'kyle_monster', 'drequan', 'dwnply')


def go(b, who, **c):
    return L.apply(b, {'experimental': True, who: c})


def rows(b, who='jason'):
    _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    st = BB._state(invs, who)
    return {k: ['%08x' % r['item'] for r in BB._rows(st, sl)] for k, sl in list(BB.SLOT.items()) + [('chest', BB.CHEST_SLOT)]}


def tool():
    spec = importlib.util.spec_from_file_location('gen_charlookscache', ROOT / 'tools' / 'gen_charlookscache.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class OwnSkin(unittest.TestCase):
    def test_jason_keeps_his_skin_and_colours(self):
        """Every Jason look of another character keeps his own skin overlays, decals, hair colours and his barber
        beard colour kits in the look records; his beard, stubble and hairstyle go; his eye caps and teeth stay unless
        the look brings its own (Farm Monster Man's teeth 36b6a071, as the Hulk save has them)."""
        b = BF.save(BF.FACIAL)
        o = L.OWN_LOOK['jason']
        skin = [k for k in o['face'] if C.OWN['jason'][k] in ('overlay', 'decal')]
        colours = [k for k in o['hair'] if C.OWN['jason'][k] == 'haircolour']
        self.assertEqual(len(skin), 10)
        for pid in JASON_LOOKS:
            p = L.PRESETS[('jason', pid)]
            out, _ = go(b, 'jason', preset=pid)
            for slot in (BF.LOOK, BF.LOOK2):
                recs = MS.kits(out, slot, 'jason')
                for k in skin + colours + BF.BEARD[1:]:                # the beard colour's item kit and its four shades
                    self.assertEqual(recs.count(k), 1, (pid, k))
                for k in ('a2793f3a', '1f9f4954', 'cce8414e'):         # his barber beard, his stubble, his hairstyle
                    self.assertNotIn(k, recs, (pid, k))
                teeth = [k for k in recs if (C.OWN['jason'].get(k) or L.ROLES.get(k)) == 'teeth']
                self.assertEqual(len(teeth), 1, (pid, teeth))
                self.assertEqual(teeth, ['36b6a071'] if pid == 'kyle_monster' else ['9bb292b4'], pid)
                self.assertEqual(len(recs), len(set(recs)), pid)        # no kit twice
            self.assertEqual(go(out, 'jason', preset=pid), (out, []), pid)

    def test_lucia_generated_looks_keep_hers(self):
        """A Lucia look that isn't a working save's keeps her skin overlays, upper-body skin and strand colours, as the
        confirmed looks do; 'own' and a story disguise put every kit of their groups back, as before."""
        b = MS.save()
        o = L.OWN_LOOK['lucia']
        keep = [k for k in o['face'] if C.OWN['lucia'][k] == 'overlay'] + ['c4a50ff5', '776b20b8', '72c83830']
        for pid in ('andy', 'andrea', 'nicole', 'annabelle'):
            out, _ = go(b, 'lucia', preset=pid)
            recs = MS.kits(out, MS.LOOK)
            for k in keep:
                self.assertEqual(recs.count(k), 1, (pid, k))
            for k in ('144e6ee3', '9b098d4e', '2e50b2e8', 'c3705dc9'):    # her head, eyes, brows, hairstyle: replaced
                self.assertNotIn(k, recs, (pid, k))
        story = next(p for (w, _), p in L.PRESETS.items() if w == 'lucia' and p['src'] == 'story')
        for k in o['face']:
            self.assertIsNotNone(L.look_group('lucia', k, story), k)
            self.assertIsNotNone(L.look_group('lucia', k, L.PRESETS[('lucia', 'own')]), k)

    def test_confirmed_looks_unchanged(self):
        """The four confirmed Lucia looks write exactly what 1.58.0 wrote, every part, and the copy puts them back.
        One exception since 1.63.0 (vicki1to1): the Vicki look's body (and so its whole-look) now drops Lucia's own
        upper-body skin c4a50ff5 to match the full-body Vicki save, so those two hashes moved; the others stand.
        1.63.1 (vickibody) moved the same two hashes again: the Vicki body now also writes the three body kits the
        confirmed save SARC0007 holds that the generator cannot tag (LOOK_BODY_EXTRA: shape control 4f23a9d1 and the
        further controls dd500b66, 1da907af). face, hair and outfit are untouched.
        1.64.0 (vickihair-164, commit d21325b2) moved the Vicki whole-look and hair hashes once more, this time back:
        the 1.62.0 tint-255 theory was wrong, so HAIR_TINT is now empty and the bun 49ac91c5 is written at its own
        tint 0 again, byte-identical to SARC0007. whole a943e3983d836ea4 -> dcabbac77d96fad5, hair
        37fedc72198f2586 -> 76ee31c3d193036b; face, body and outfit stand."""
        b = MS.save()
        own = L.read(b)['characters']['lucia']['own']
        for (pid, part), want in sorted(CONFIRMED.items(), key=str):
            c = {'preset': pid, **({'parts': [part]} if part else {})}
            out, _ = go(b, 'lucia', **c)
            self.assertEqual(hashlib.sha256(out).hexdigest()[:16], want, (pid, part))
            back, _ = go(out, 'lucia', restore=own)
            self.assertEqual(back, b, (pid, part))

    def test_working_save_cache_bytes_unchanged(self):
        """The confirmed looks' entries are their working saves' own bytes (charlooksworn), not built ones."""
        for k, v in L.CW_CACHE.items():
            self.assertEqual(L.ALL_CACHE[k], v)
            self.assertNotIn(k, CC.entries())


class Brows(unittest.TestCase):
    def test_jason_looks_wear_their_brows(self):
        """Every Jason look with brows of its own wears them, each with a cache entry, in the Hulk save's order; Lucia's
        looks don't (her working saves wear none); the player's own brows never."""
        n = 0
        for (who, pid), p in L.PRESETS.items():
            if pid == 'own' or p.get('cw') or p['src'] == 'story':      # (1.59.1: a community save's look wears its save's)
                continue
            worn = [k for k, _ in p['worn']]
            brows = [k for g in L.GROUPS for k, _ in p[g] if L.ROLES.get(k) == 'brows' and k not in C.OWN[who]]
            if who == 'lucia':
                self.assertFalse([k for k in worn if L.ROLES.get(k) == 'brows'], pid)
                continue
            self.assertEqual(sorted(k for k in worn if L.ROLES.get(k) == 'brows'), sorted(brows), pid)
            for k in brows:
                self.assertIn(k, L.ALL_CACHE, (pid, k))
            roles = [L.ROLES[k] for k in worn]
            self.assertEqual(roles, sorted(roles, key=L.JASON_WORN_ROLES.index), pid)
            n += bool(brows)
        self.assertGreater(n, 700)

    def test_written_and_cached(self):
        """Cal and Kodak on a save: the brows are in the worn record and in the cache (hair, brows, head, eyes, feet,
        hands from entry 12), the same edit again changes nothing, the copy gives the save back."""
        b = BF.save()
        own = L.read(b)['characters']['jason']['own']
        for pid in ('cal', 'tal_kb', 'kyle_monster'):
            p = L.PRESETS[('jason', pid)]
            out, log = go(b, 'jason', preset=pid)
            self.assertTrue(log[0]['cache'], pid)
            worn = MS.kits(out, BF.WORN, 'jason')
            brows = [k for k, _ in p['face'] if L.ROLES.get(k) == 'brows' and k not in C.OWN['jason']]
            self.assertTrue(brows, pid)
            self.assertTrue(set(brows) <= set(worn), pid)
            ids = [x[P.K_KIT]['$data'][2:] for x in MS.ent(out, 'jason')[L.K_CACHE]]
            zone = ids[L.CACHE_A:L.CACHE_A + L.CACHE_B]
            look = [k for k in zone if k in L.ALL_CACHE and L.ROLES.get(k) in L.JASON_ZONE_ROLES]
            self.assertEqual([L.ROLES[k] for k in look][:2], ['hair', 'brows'], pid)
            self.assertEqual([L.ROLES[k] for k in look], sorted((L.ROLES[k] for k in look), key=L.JASON_ZONE_ROLES.index))
            self.assertEqual(go(out, 'jason', preset=pid), (out, []), pid)
            back, _ = go(out, 'jason', restore=own)
            self.assertEqual(back, b, pid)

    def test_farm_monster_man_as_the_save_holds_it(self):
        """Farm Monster Man: the Hulk save's kits (its body decal 17438c7f and skin set 3ad03430 the generated look
        lacked, no strand colours of the character's) and the game's own entries of its worn pieces."""
        p = L.PRESETS[('jason', 'kyle_monster')]
        self.assertTrue(p['gen'] and p['save'])
        self.assertEqual([k for k, _ in p['worn']], CW.JASON['kyle_monster']['worn'])
        self.assertEqual([k for k, _ in p['worn']], ['44c7c716', 'f859b0c3', 'fb235731', '47c590ab', '01cf8d8c', '647fada3', '17438c7f'])
        self.assertEqual(CW.JASON['kyle_monster']['zone'], ['44c7c716', 'f859b0c3', '01cf8d8c', '647fada3', 'fb235731', '47c590ab', '17438c7f'])
        for k in CW.JASON['kyle_monster']['zone']:
            self.assertEqual(L.ALL_CACHE[k], CW.JASON['kyle_monster']['cache'][k].encode())
            self.assertNotIn(k, CC.entries())
        self.assertNotIn(('jason', 'kyle_monster'), L.PROVEN)                    # still "Not tested yet"
        r = L.read(MS.save())
        self.assertFalse(next(x for x in L.generated()['jason'] if x['id'] == 'kyle_monster')['tested'])
        self.assertTrue(r['characters']['jason'])


class Tags(unittest.TestCase):
    def test_every_item(self):
        """tools/gen_charlookscache.py writes every item of a tag, one repeated key per item, in the built entries."""
        G = tool()
        out = G.tags([[{'Key': 0x3a57a0fc, 'Item': [1, 2, 3]}, {'Key': 0x1c114e61, 'Item': [4]}]])
        self.assertEqual(G.ser(out), '[{"$key":"0x1c114e61","$0x063fa3f2":{"$data":"0x00000004"}},{"$key":"0x3a57a0fc",'
                         '"$0x063fa3f2":{"$data":"0x00000001"},"$0x063fa3f2":{"$data":"0x00000002"},'
                         '"$0x063fa3f2":{"$data":"0x00000003"}}]')
        multi = [k for k, v in CC.entries().items() if re.search(r'"\$key":"0x[0-9a-f]{8}","\$0x063fa3f2":\{[^}]*\},"\$0x063fa3f2"', v)]
        self.assertGreater(len(multi), 500)                                        # hair, make-up, overlays, lashes...

    @unittest.skipUnless(PICKLE.exists(), 'the game data records are not on this machine')
    def test_raw_bytes_against_working_saves(self):
        """The working saves' own entries (charlooksworn: their raw bytes, a repeated key kept) of pieces whose tags
        have several items: the every-item rule gives each byte for byte, the last-item rule (1.58.0) none."""
        G = tool()
        recs = pickle.loads(PICKLE.read_bytes())
        every = last = n = 0
        for d in list(CW.LOOKS.values()) + list(CW.JASON.values()):
            for k, raw in d['cache'].items():
                ch = G.chain(recs, int(k, 16))
                if not ch or not any(len(t['Item']) > 1 for c in ch for t in c.get('PropertyTags') or []):
                    continue
                built = G.entry(recs, int(k, 16))[0]
                if built is None:                                   # a garment whose entry holds the game's memory
                    continue
                n += 1
                old = G.tags
                G.tags = G.last_tags
                try:
                    built_last = G.entry(recs, int(k, 16))[0]
                finally:
                    G.tags = old
                every += built == raw
                last += built_last == raw
                if built == raw:                                    # parsed, both rules look alike: why 1.58.0 missed it
                    self.assertEqual(json.loads(built_last), json.loads(raw))
        self.assertGreater(n, 20)
        self.assertEqual(last, 0)
        self.assertGreaterEqual(every, n - 3)                               # the Hulk's head, brows and body decal

    @unittest.skipUnless(PICKLE.exists(), 'the game data records are not on this machine')
    def test_generated_up_to_date(self):
        import subprocess
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_charlookscache.py'), '--meta', str(PICKLE.parent / 'packsmeta'),
                            '--pickle', str(PICKLE), '--check'], capture_output=True, text=True, timeout=1800)
        self.assertEqual(r.stdout.strip(), 'same', r.stderr[-2000:])


@unittest.skipUnless(all(p.exists() for p in ROWS), 'game-written saves not on this machine')
class BarberRow(unittest.TestCase):
    def test_out_and_back(self):
        """A Jason look with hair of its own takes his one hairstyle row out (no other row changes, Lucia's neither);
        face or body alone leave it; the same edit again changes nothing; the kept copy puts it back byte for byte."""
        for path in ROWS:
            b = path.read_bytes()
            r = L.read(b)['characters']['jason']
            self.assertEqual(r['now'], 'own', path)
            own = r['own']
            self.assertTrue(own.get('barber'), path)
            before, lucia = rows(b), rows(b, 'lucia')
            self.assertEqual(len(before['style']), 1)
            for pid, parts in [(x, None) for x in JASON_LOOKS] + [(x, y) for x in ('cal', 'kyle_monster')
                                                                   for y in (['hair'], ['face'], ['body'])]:
                if True:
                    c = {'preset': pid, **({'parts': parts} if parts else {})}
                    out, log = go(b, 'jason', **c)
                    after = rows(out)
                    cut = parts in (None, ['hair'])
                    self.assertEqual(after['style'], [] if cut else before['style'], (path.name, pid, parts))
                    self.assertEqual({k: v for k, v in after.items() if k != 'style'}, {k: v for k, v in before.items() if k != 'style'})
                    self.assertEqual(rows(out, 'lucia'), lucia)
                    self.assertEqual(log[0].get('styleRow'), 'out' if cut else None, (pid, parts))
                    self.assertEqual(go(out, 'jason', **c), (out, []), (path.name, pid, parts))
                    back, blog = go(out, 'jason', restore=own)
                    self.assertEqual(back, b, (path.name, pid, parts))
                    self.assertEqual(blog[0].get('styleRow'), 'back' if cut else None)

    def test_copy_checked(self):
        """The copy goes back only into the save it came from: another row there now is refused, a damaged copy is a
        bad request, and Lucia's choice can't carry one."""
        b = ROWS[0].read_bytes()
        own = L.read(b)['characters']['jason']['own']
        out, _ = go(b, 'jason', preset='cal')
        bad = {**own, 'barber': {**own['barber'], 'row': own['barber']['row'] + ['oops']}}
        with self.assertRaises(fl.FeatureError) as e:
            go(out, 'jason', restore=bad)
        self.assertEqual(str(e.exception), 'bad_request')
        with self.assertRaises(fl.FeatureError) as e:               # (1.60.0: Lucia's copy can carry her row too)
            go(out, 'lucia', restore={'records': {'3db5f65a': [['144e6ee3', '44e21c90']]}, 'barber': bad['barber']})
        self.assertEqual(str(e.exception), 'bad_request')
        t = fl.Save(b).text(money.SEC_INV)
        other = {**own['barber'], 'guid': '1'}
        with self.assertRaises(fl.FeatureError) as e:
            L.put_style(t, 'jason', other)                   # his row is there and isn't the copy's
        self.assertEqual(str(e.exception), 'restore_mismatch')
        cut, copy, _ = L.cut_style(t, 'jason')
        self.assertEqual(copy, own['barber'])
        self.assertEqual(L.put_style(cut, 'jason', copy), t)

    def test_lucia_and_own_keep_rows(self):
        """'own' never touches a row, and a Lucia look never touches Jason's. (1.60.0, hairfix: a Lucia look with hair
        takes her own hairstyle row out, test_hairfix_160; until then her looks kept it.)"""
        b = ROWS[0].read_bytes()
        for who, pid in (('lucia', 'andy'), ('lucia', 'mandy'), ('jason', 'own'), ('lucia', 'own')):
            out, log = go(b, who, preset=pid)
            self.assertEqual(rows(out), rows(b), pid)
            lucia = rows(b, 'lucia')
            self.assertEqual(rows(out, 'lucia'), {**lucia, 'style': []} if pid != 'own' else lucia, pid)


def _hulk():
    import xboxsave
    out, _ = xboxsave.decode(HULK.read_bytes(), xboxsave.parse_keys(KEYS.read_bytes()))
    return out


@unittest.skipUnless(HULK.exists() and KEYS.exists() and PS5_ZIP.exists() and ROWS[0].exists(),
                     'the Hulk & Vicki save, the Xbox keys or a clean save are not on this machine')
class HulkReference(unittest.TestCase):
    """Farm Monster Man written on clean Jason saves against the game-written Hulk & Vicki save (the reference)."""

    @classmethod
    def setUpClass(cls):
        cls.ref = _hulk()
        with zipfile.ZipFile(PS5_ZIP) as z:
            cls.bases = {'zip SARC0002': z.read('sdimg_SAVEDATASARC0002/SARC0002'), 'SARC0001': ROWS[0].read_bytes()}

    def test_against_the_reference(self):
        p = L.PRESETS[('jason', 'kyle_monster')]
        look = {k for g in L.GROUPS for k, _ in p[g]}
        t = fl.Save(self.ref).text(P.LOOKS)
        ref_recs = {s: [k for k, _ in kits] for s, _, kits in L.records(t, 'jason')}
        ref_st = L.worn_state(t, 'jason')
        ref_worn = [k for k, _ in ref_st['kits'][1]]
        ref_cache = [bytes(e) for e in ref_st['cache'][1]]
        self.assertEqual(rows(self.ref)['style'], [])                             # the reference has no hairstyle row
        report = []
        for name, b in self.bases.items():
            out, log = go(b, 'jason', preset='kyle_monster')
            t2 = fl.Save(out).text(P.LOOKS)
            ours = {s: [k for k, _ in kits] for s, _, kits in L.records(t2, 'jason')}
            st = L.worn_state(t2, 'jason')
            for slot, kits in ours.items():
                if slot not in ref_recs:
                    continue
                theirs = ref_recs[slot]
                mine = [k for k in kits if k in look]
                want = [k for k in theirs if k in look]
                self.assertEqual(sorted(mine), sorted(want), (name, '%08x' % slot))  # the look's kits, every record
                if mine != want:
                    report.append('%s %08x: the look kits in another order (ours %s, the save %s)' % (name, slot, mine, want))
                extra = [k for k in theirs if k not in look and k not in kits and k not in C.OWN['jason']]
                if extra:
                    report.append('%s %08x: the save also holds %s' % (name, slot, extra))
            # the worn record: the look's pieces, in the save's order, after what the character had on
            worn = [k for k, _ in st['kits'][1]]
            self.assertEqual([k for k in worn if k in look], [k for k in ref_worn if k in look], name)
            report.append('%s worn: the save also wears its clothes %s (the Outfit editor adds an outfit)'
                          % (name, [k for k in ref_worn if k not in look]))
            # the cache: the look's entries from entry 12 in the save's order, byte for byte
            ids = [L._kitid(e) for e in st['cache'][1]]
            ref_ids = [L._kitid(e) for e in ref_cache]
            self.assertEqual(ids[L.CACHE_A:L.CACHE_A + 7], ref_ids[L.CACHE_A:L.CACHE_A + 7], name)
            for e in st['cache'][1]:
                k = L._kitid(e)
                if k in look:
                    self.assertIn(bytes(e), ref_cache, (name, k))
            self.assertEqual({k: v[1] for k, v in st['ptr'].items()}, {k: v[1] for k, v in ref_st['ptr'].items()})
            self.assertEqual(rows(out)['style'], [], name)                     # no hairstyle row, as in the save
            # his own skin, as the save keeps it in his base look
            base0 = MS.kits(b, 0x3db5f65a, 'jason')
            for k in ('0a10293e', '404369b4', '4763f298', '879757f2', '97cea2b6', '9b355f82', 'af03009b', 'af85056d',
                      '32fe9e34', 'b543c553', '1aa4451f', '38c92bd2', 'bb795106', 'bdbfef4d'):
                self.assertIn(k, ref_recs[0x3db5f65a], k)
                if k in base0:
                    self.assertIn(k, ours[0x3db5f65a], (name, k))
        print('\nFarm Monster Man against the Hulk save, what still differs:\n  ' + '\n  '.join(report))


@unittest.skipUnless(PS5_ZIP.exists(), 'the PS5 saves are not on this machine')
class MixedEdit(unittest.TestCase):
    def test_outfit_and_tattoo_keep_the_head(self):
        """GitHub #337 (Mandy's outfit and tattoo showed, her face didn't): Mandy with her outfit in a saved-outfit slot
        (the Outfit editor, Experimental outfits) and a tattoo in the same edit, or an outfit edit saved afterwards,
        leaves the worn record, its head pieces, their cache entries and the outfit pointers as the look alone writes
        them (savedit runs Character looks after the outfit and tattoo parts; neither touches 9d26590d or the cache)."""
        import savedit
        import tattoos
        with zipfile.ZipFile(PS5_ZIP) as z:
            b = z.read('sdimg_SAVEDATASARC0002/SARC0002')
        look = {'experimental': True, 'lucia': {'preset': 'mandy'}}
        mandy = next(p for p in L.read(b)['presets']['lucia'] if p['id'] == 'mandy')
        slot = {'563e915a': {'kits': [list(k) for k in mandy['outfit']['kits']], 'label': 'cbe62f7c', 'flag': 0,
                             'allowUnwritten': True}}
        tat = next(x['id'] for x in tattoos.read(b)['offer'] if x['who'] == 'lucia' and not x['retired'])

        def state(x):
            st = L.worn_state(fl.Save(x).text(P.LOOKS), 'lucia')
            return st['kits'][1], st['cache'][1], {k: v[1] for k, v in st['ptr'].items()}
        alone = state(savedit.apply(b, {'charLooks': look})[0])
        self.assertTrue({'da41b1ae', '9342c964'} <= {k for k, _ in alone[0]})                 # Mandy's head and eyes
        self.assertTrue({'da41b1ae', '9342c964'} <= {L._kitid(e) for e in alone[1]})
        for extra in ({'tattoos': {'add': [{'owner': 'lucia', 'item': tat}]}},
                      {'outfitEditor': {'lucia': {'slots': slot, 'allowUntested': True}}},
                      {'tattoos': {'add': [{'owner': 'lucia', 'item': tat}]},
                       'outfitEditor': {'lucia': {'slots': slot, 'allowUntested': True}}}):
            out, log = savedit.apply(b, {**extra, 'charLooks': look})
            self.assertEqual(state(out), alone, sorted(extra))
            self.assertFalse([x for x in log if x.get('cacheSkipped')], sorted(extra))
        out, _ = savedit.apply(b, {'charLooks': look})
        later, _ = savedit.apply(out, {'outfitEditor': {'lucia': {'slots': slot, 'allowUntested': True}}})
        self.assertEqual(state(later), alone)


class Page(unittest.TestCase):
    def test_words(self):
        """The page says to load the manual save again (How it works, shared by NPC swap and Character looks) and warns
        where a look was written without its render-cache entries; every language has the words."""
        self.assertIn("const CL_STEP_AGAIN = '%s';" % LOAD, APP)
        self.assertIn('${clSteps(false)}', APP[APP.index('const clHowFold'):APP.index('const clHowFold') + 3000])
        for w in L.WHO:
            self.assertIn("'%s'" % SKIP[w], APP)
        self.assertIn('clSkipNote((st.slots || []).find(x => x.file === job.slotFile)?.changes)', APP)
        self.assertIn('cw?.cacheMissing && CL_SKIP[who]', APP)
        self.assertIn("...(kept.barber ? {barber: kept.barber} : {})", APP)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in [LOAD, NOW_WARN] + list(SKIP.values()):
                self.assertIn(k, d, code)
                self.assertNotEqual(d[k], k, code)
                self.assertNotIn(chr(0x2014), d[k], code)
        for f in ('engine/charlooks.py', 'tools/gen_charlookscache.py', 'tools/gen_charlooksworn.py', 'tests/test_jasonlook_159.py'):
            self.assertNotIn(chr(0x2014), (ROOT / f).read_text(encoding='utf-8'), f)


class CacheSkipped(unittest.TestCase):
    def test_said_where_the_result_shows(self):
        """A look written without its render-cache entries (a cache shorter than the game's): the change list keeps
        'cacheSkipped' for the page, and read() says 'cacheMissing' for that character (GitHub #328)."""
        import app
        b = MS.save(cache_entries=MS.cache()[:L.CACHE_N - 2])
        out, log = go(b, 'lucia', preset='andy')
        self.assertEqual(log[0]['cacheSkipped'], 'short')
        ch = app.summarize(log)
        self.assertEqual((ch[0]['feature'], ch[0]['character'], ch[0]['cacheSkipped']), ('charlooks', 'lucia', 'short'))
        c = L.read(out)['characters']['lucia']
        self.assertEqual(c['now'], 'andy')
        self.assertTrue(c['cacheMissing'])
        ok, _ = go(MS.save(), 'lucia', preset='andy')
        self.assertFalse(L.read(ok)['characters']['lucia']['cacheMissing'])
        self.assertNotIn('cacheMissing', L.read(MS.save())['characters']['lucia'])


if __name__ == '__main__':
    unittest.main()
