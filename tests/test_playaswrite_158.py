"""Character looks written the way working "play as" saves hold a look (1.58.0, playaswrite; engine/charlooks.py
"EVERY LOOK THE WORKING SAVES' WAY", dev_scratch/research/playaswrite-158/README.md).

Every look but a story disguise now also puts the other character's drawn pieces into the outfit the character wears
(9d26590d), with a render-cache entry for each (charlookscache.py, built from the game's data by
tools/gen_charlookscache.py) and both outfit pointers on it; a confirmed look also gets its working save's entries for
look kits it doesn't wear. Checked here: the data (every look, both characters), the write and the byte-exact way back
on the synthetic save, Jason included, the three looks that had two hair colours, the page's words in every language,
and, when the community saves are on this machine, record-level equality of our write with each working save (the
saves' bytes stay there: only their kit ids and the game's cache entries are compared)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import collections
import json
import os
import re
import subprocess
import tempfile
import unittest
import zipfile

import synth  # noqa: F401  (puts engine on sys.path)
import barber as BB
import charlooks as L
import charlooksdata as C
import charlookscache as CC
import charlooksworn as CW
import featurelib as fl
import player as P
import test_charlooks_157 as CL
import test_mandysave_157 as MS

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
HOW = ('Every look also puts the other character’s face, hair and skin pieces into the outfit the character has on, with '
       'the game’s data for drawing them, the way saves that work on PS5 and Xbox hold a look. Only the looks confirmed '
       'by working saves have been seen in the game.')
SAVES = pathlib.Path('/home/helm/projects/gta-6-save/saves')
PS5_ZIP = SAVES / 'Grand_Theft_Auto_VI_PPSA01547_dec_MANDY.zip'
# the working saves and the look each is: the PS5 zip's SARC0012 (its SARC0002 is the same player before the look,
# the base every write here starts from: all four saves come from one creator's Lucia), the full-body Vicki save, the
# "Sexy Red as Lucia" save and the Valentina save (the owner's file "andrea")
COMMUNITY = (('mandy', 'zip:sdimg_SAVEDATASARC0012/SARC0012'), ('vicki', 'SARC0007'), ('tal_sr', 'SARC0000 (1) (1)'),
             ('valentina', 'andrea'))
DUMP = pathlib.Path('/home/helm/sandbox/gamefiles/work/playaswrite158/packsmeta')
PICKLE = DUMP.parent / 'records.pkl'                     # the records read from the dump (the dump itself is deleted)
LOOKS = [p for (w, pid), p in L.PRESETS.items() if pid != 'own']


def worn_looks():
    return [p for p in LOOKS if not p.get('cw') and p['src'] != 'story']    # (1.59.1: and a community save's, written as the save holds it)


def sample():
    by = collections.defaultdict(list)
    for p in worn_looks():
        by[(p['who'], p['src'], p.get('kind'))].append(p)
    return [x for v in by.values() for x in (v[0], v[-1])] + [L.PRESETS[k] for k in (
        ('lucia', 'andy'), ('jason', 'drequan'), ('jason', 'tal_kb'), ('lucia', 'andrea'), ('lucia', 'ali'))]   # (Nicole until 1.59.1)


class Data(unittest.TestCase):
    def test_every_look_wears_its_drawn_pieces(self):
        """Every look but a working save's and a story disguise wears its head (and eyes, hair, and hands and feet when
        it has its own skin), each with an entry; the player's own kits never; nothing left without an entry."""
        self.assertEqual(CC.SKIPPED, {})
        n = collections.Counter()
        for p in worn_looks():
            who, worn = p['who'], [k for k, _ in p['worn']]
            roles = [L.ROLES[k] for k in worn]
            self.assertIn('head', roles, p['id'])
            if any(L.ROLES.get(k) == 'hair' and k not in C.OWN[who] for k, _ in p['hair']):   # 80 wear her own style
                self.assertIn('hair', roles, p['id'])
            # the worn record's order (1.59.0: Jason's in the Hulk save's order, brows among them: L.worn_roles)
            self.assertEqual(roles, sorted(roles, key=L.worn_roles(who).index), p['id'])
            look = {k for g in L.GROUPS for k, _ in p[g]}
            for k in worn:
                self.assertIn(k, look)
                self.assertNotIn(k, C.OWN[who], (p['id'], k))
                self.assertIn(k, L.ALL_CACHE, (p['id'], k))
            self.assertEqual(worn, [k for k, _ in L.worn_candidates(p)], p['id'])
            if p.get('faceOnly') or p.get('kind') == 'people':
                self.assertFalse({'hands', 'feet'} & set(roles), p['id'])
            n[who] += 1
        self.assertGreater(n['lucia'], 500)
        self.assertGreater(n['jason'], 780)
        for p in LOOKS:
            if p.get('confirmed') or p['src'] == 'story':
                self.assertEqual(L.worn_candidates(p), [], p['id'])

    def test_entries(self):
        """Each built entry is a whole game entry of its own kit; a working save's bytes win where both exist."""
        e = CC.entries()
        self.assertGreater(len(e), 3000)
        for k, text in e.items():
            self.assertTrue(text.startswith('{"$0x65121749":{"$data":"0x%s"},"$0x080eec39":{"$data":"0x00000000"}' % k), k)
            self.assertEqual(set(json.loads(text)), set(json.loads(L.EMPTY_ENTRY)), k)
            self.assertNotIn(k, CW.LOOKS['mandy']['cache'])
        for k, v in L.CW_CACHE.items():
            self.assertEqual(L.ALL_CACHE[k], v)

    def test_one_hair_colour(self):
        """No look carries two of the Barber's hair colours (Bank Teller Mid (F), Yoga Sport (F) and Gym Staff High YH
        (F) did: the Barber then refused the record, save_barber_layout two_colours)."""
        for p in LOOKS:
            cols = [k for g in L.GROUPS for k, _ in p[g] if BB._kind(p['who'], int(k, 16)) == 'colour']
            self.assertLessEqual(len(cols), 1, (p['who'], p['id'], cols))
        for pid, keep in (('s_f_x_aa_banktellermid_00', 'ef4eaee8'), ('a_f_x_aa_yoga_sport_mixed_mid_00', 'ef4eaee8'),
                          ('s_f_x_yh_gymstaffhigh_00', '4df17c18')):
            self.assertIn(keep, [k for k, _ in L.PRESETS[('lucia', pid)]['hair']])

    def test_face_only(self):
        """A story character whose skin in the game's data is the player's own: face and hair only, said on the page."""
        fo = sorted(pid for (w, pid), p in L.PRESETS.items() if p.get('faceOnly'))
        self.assertIn('andrea', fo)
        self.assertEqual(len(fo), 9)
        for pid in fo:
            p = L.PRESETS[('lucia', pid)]
            self.assertTrue(all(k in C.OWN['lucia'] for k, _ in p['body'] if L.ROLES.get(k) in ('hands', 'feet')))
        r = L.read(MS.save())
        self.assertTrue(next(p for p in r['presets']['lucia'] if p['id'] == 'andrea')['faceOnly'])
        self.assertTrue(next(p for p in L.generated()['lucia'] if p['id'] == 'alicia')['faceOnly'])

    @unittest.skipUnless(DUMP.is_dir() or PICKLE.exists(), 'the game data dump is not on this machine')
    def test_generated_up_to_date(self):
        args = ['--meta', str(DUMP)] + (['--pickle', str(PICKLE)] if PICKLE.exists() else [])
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_charlookscache.py')] + args + ['--check'],
                           capture_output=True, text=True, timeout=1800)
        self.assertEqual(r.stdout.strip(), 'same', r.stderr[-2000:])


class Write(unittest.TestCase):
    def test_sample_both_characters(self):
        """A look goes in with its worn pieces, entries and pointers; the kept copy puts the save back byte for byte;
        'own' without the copy takes every piece and entry back out; the same edit again changes nothing."""
        b = MS.save(ptr=MS.SAVED)                               # she wears a saved outfit: the pointers move
        r = L.read(b)
        for p in sample():
            who = p['who']
            out, log = L.apply(b, {'experimental': True, who: {'preset': p['id']}})
            self.assertTrue(log[0]['worn'] and log[0]['cache'], p['id'])
            worn = [k for k, _ in p['worn'] if L._PRESET_KITS.get(k) in log[0]['parts']]
            self.assertEqual(MS.kits(out, MS.WORN, who), MS.kits(b, MS.WORN, who) + worn, p['id'])   # her clothes stay
            e = MS.ent(out, who)
            self.assertEqual((e[L.K_ACTIVE]['$data'], e[L.K_LAST]['$data']), ('0x9d26590d', '0x9d26590d'))
            ids = [x[P.K_KIT]['$data'][2:] for x in e[L.K_CACHE]]
            self.assertEqual(ids[:L.CACHE_A], [x[P.K_KIT]['$data'][2:] for x in MS.ent(b, who)[L.K_CACHE]][:L.CACHE_A])
            zr = L.zone_roles(who)                              # 1.59.0: Jason's in the Hulk save's order
            zone = sorted((k for k in worn if L.ROLES[k] in zr), key=lambda k: zr.index(L.ROLES[k]))[:L.CACHE_B]
            self.assertEqual(ids[L.CACHE_A:L.CACHE_A + len(zone)], zone)   # what doesn't fit follows entry 22
            for x in e[L.K_CACHE]:
                k = x[P.K_KIT]['$data'][2:]
                if k in worn:
                    self.assertEqual(x, json.loads(L.ALL_CACHE[k]))
            self.assertEqual(sorted(k for k in ids if k in L.ALL_CACHE), sorted(worn), p['id'])
            self.assertEqual(L.apply(out, {'experimental': True, who: {'preset': p['id']}}), (out, []))
            back, _ = L.apply(out, {'experimental': True, who: {'restore': r['characters'][who]['own']}})
            self.assertEqual(back, b, p['id'])
            own, _ = L.apply(out, {'experimental': True, who: {'preset': 'own'}})
            self.assertEqual(MS.kits(own, MS.WORN, who), MS.kits(b, MS.WORN, who), p['id'])
            self.assertEqual(MS.ent(own, who)[L.K_CACHE], MS.ent(b, who)[L.K_CACHE], p['id'])
            self.assertEqual(L.read(own)['characters'][who]['now'], 'own')

    def test_parts(self):
        """Hair alone wears the hair only; a look over another takes the first one's pieces and entries out."""
        b = MS.save()
        out, _ = L.apply(b, {'experimental': True, 'jason': {'preset': 'drequan', 'parts': ['hair']}})
        hair = [k for k, _ in L.PRESETS[('jason', 'drequan')]['worn'] if L.ROLES[k] == 'hair']
        self.assertEqual(MS.kits(out, MS.WORN, 'jason'), MS.kits(b, MS.WORN, 'jason') + hair)
        out, _ = L.apply(out, {'experimental': True, 'jason': {'preset': 'tal_kb'}})
        direct, _ = L.apply(b, {'experimental': True, 'jason': {'preset': 'tal_kb'}})
        self.assertEqual(MS.ent(out, 'jason'), MS.ent(direct, 'jason'))

    def test_round_trip_through_looks(self):
        """A generated look, a confirmed one over it, a Jason look, then both kept copies: the original save."""
        b = MS.save(ptr=MS.SAVED)
        r = L.read(b)
        out, _ = L.apply(b, {'experimental': True, 'lucia': {'preset': 'nicole'}})
        out, _ = L.apply(out, {'experimental': True, 'lucia': {'preset': 'vicki'}, 'jason': {'preset': 'raul'}})
        out, _ = L.apply(out, {'experimental': True, 'lucia': {'preset': 'andy', 'parts': ['face']}})
        back, _ = L.apply(out, {'experimental': True, 'lucia': {'restore': r['characters']['lucia']['own']},
                                'jason': {'restore': r['characters']['jason']['own']}})
        self.assertEqual(back, b)

    def test_no_worn_record_or_cache(self):
        """A save whose entry has no game-shaped cache: the look goes in without its entries (looksfix-158)."""
        out, log = L.apply(MS.save(cache_entries=[]), {'experimental': True, 'lucia': {'preset': 'nicole'}})
        self.assertEqual((log[0]['worn'], log[0]['cache'], log[0]['cacheSkipped']), (True, False, 'short'))

    @unittest.skipUnless(all(os.path.exists(p) for p in CL.REAL[:1]), 'game-written saves not on this machine')
    def test_real_saves(self):
        for path in [p for p in CL.REAL if os.path.exists(p)]:
            b = open(path, 'rb').read()
            r = L.read(b)
            for who, pid in (('lucia', 'andy'), ('jason', 'drequan'), ('lucia', 'a_f_y_aa_beach_swim_mixed_mid_00')):
                if (who, pid) not in L.PRESETS or not r['characters'][who]['own']:
                    continue
                out, log = L.apply(b, {'experimental': True, who: {'preset': pid}})
                self.assertTrue(log[0]['worn'] and log[0]['cache'], (path, pid))
                back, _ = L.apply(out, {'experimental': True, who: {'restore': r['characters'][who]['own']}})
                self.assertEqual(back, b, (path, pid))


def _entry(b, who='lucia'):
    d = fl.payload(fl.Save(b).text(P.LOOKS), P.LOOKS)
    return next(e for e in d[P.K_OUTFITS] if e.get('$key') == '0x%08x' % P.OUTFIT_KEY[who])


def _recs(e):
    return {r['$key'][2:]: [x[P.K_KIT]['$data'][2:] for x in r.get(P.K_KITS, [])] for r in e[P.K_SAVED]}


@unittest.skipUnless(PS5_ZIP.exists() and all((SAVES / f).exists() for _, f in COMMUNITY if not f.startswith('zip:')),
                     'the community saves are not on this machine')
class Community(unittest.TestCase):
    """Our write on the creator's own "before" save against each working save, record by record. What may differ is
    each player's own (their tattoos, piercings, nail polish, first-person hands, the creator's pendant and watch, the
    hats in the cache) and what the game itself keeps (timestamps, 13cbed55's clothes): kits the look doesn't name."""

    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(PS5_ZIP) as z:
            cls.base = z.read('sdimg_SAVEDATASARC0002/SARC0002')
            cls.saves = {pid: z.read(f[4:]) if f.startswith('zip:') else (SAVES / f).read_bytes() for pid, f in COMMUNITY}
        cls.rate = {}

    def test_records_match(self):
        for pid, _ in COMMUNITY:
            theirs = _entry(self.saves[pid])
            out, _ = L.apply(self.base, {'experimental': True, 'lucia': {'preset': pid}})
            ours = _entry(out)
            p = L.PRESETS[('lucia', pid)]
            look = {k for g in L.GROUPS + ('worn', 'outfit') for k, _ in p[g]}
            ro, rt = _recs(ours), _recs(theirs)
            for slot in ('3db5f65a', '2750d0b2', '13cbed55'):          # the look's kits: the same in every record
                mine = {k for k in ro[slot] if k in look and k not in C.OWN['lucia']}
                want = {k for k in rt[slot] if k in look and k not in C.OWN['lucia'] and L.group_of('lucia', k)}
                self.assertEqual(mine & want, want, (pid, slot))
            # the worn record: the working save's, less the creator's own kits (Lucia's pendant, watch, tattoo, overlays)
            self.assertEqual([k for k in ro['9d26590d'] if k not in C.OWN['lucia']],
                             [k for k in rt['9d26590d'] if k not in C.OWN['lucia'] and k not in ('4c8626cc', 'cb5ba5db')], pid)
            self.assertEqual((ours[L.K_ACTIVE], ours[L.K_LAST]), (theirs[L.K_ACTIVE], theirs[L.K_LAST]))
            # the cache: every entry the working save has for a kit of the look, byte for byte
            co = {x[P.K_KIT]['$data'][2:]: x for x in ours[L.K_CACHE]}
            want = [x for x in theirs[L.K_CACHE] if x[P.K_KIT]['$data'][2:] in look]
            self.assertTrue(want, pid)
            for x in want:
                kit = x[P.K_KIT]['$data'][2:]
                if kit in L.HAIR_TINT:
                    # 1.62.0 (vickihair-162): the bun's entry is the working save's with its three tints at 255
                    x = {**x, **{t: 255 for t in ('$0xc4d75d79', '$0xf4fb3dec', '$0xab5d2a85') if t in x}}
                self.assertEqual(co.get(kit), x, (pid, x[P.K_KIT]['$data']))
            back, blog = L.apply(out, {'experimental': True, 'lucia': {'restore': L.read(self.base)['characters']['lucia']['own']}})
            # 1.60.0 (piercings): this base wears Chapter 2 waves beside its barber row 1b4dbfc8, so Put back gives the
            # look records back and leaves the row out (test_piercings_160)
            self.assertEqual(fl.Save(back).text(L.LOOKS), fl.Save(self.base).text(L.LOOKS), pid)
            self.assertEqual((blog[0]['styleRow'], blog[0]['styleItem']), ('left', '1b4dbfc8'), pid)

    def test_shared_kits_take_the_working_saves_bytes(self):
        """Generated looks that share a piece with a working save (Mandy's and Sexyy Red's hands and feet, Mandy's
        lashes, Vicki's overlays) write that save's own entry for it."""
        n = 0
        for p in worn_looks():
            for k, _ in p['worn']:
                if k in L.CW_CACHE:
                    self.assertNotIn(k, CC.entries())
                    n += 1
        self.assertGreater(n, 0)


class Words(unittest.TestCase):
    def test_page(self):
        self.assertIn("esc('%s')" % HOW, APP)
        self.assertIn("faceOnly: !!p.faceOnly", APP)
        self.assertIn("p.faceOnly && p.kind !== 'people'", APP)
        self.assertIn("p.kind === 'people' || p.faceOnly", INDEX)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in (HOW, 'Face and hair only: Lucia’s own body stays.', 'Face and hair only: Jason’s own body stays.'):
                self.assertIn(k, d, code)
                self.assertNotEqual(d[k], k, code)
                self.assertNotIn(chr(0x2014), d[k], code)
        for f in ('engine/charlooks.py', 'engine/charlookscache.py', 'tools/gen_charlookscache.py', 'tests/test_playaswrite_158.py'):
            self.assertNotIn(chr(0x2014), (ROOT / f).read_text(encoding='utf-8'), f)

    def test_a_look_alone_is_an_edit(self):
        """Save edits with only a Character look picked (Discord 1580835771663908890, Xbox, 1.57.0: 'Error code:
        no_change' on an untouched manual save): the page's nothing-to-save check counts every part the edit can send,
        so a look, nails or a bank cleanup alone go to the engine."""
        i = APP.index('const draftList = d => (')
        sent = set(re.findall(r'\{([a-zA-Z]+): ', APP[i:APP.index('\n  // the Completion parts', i)]))
        sent -= {'items', 'removeItems', 'add', 'remove', 'bankRows', 'characters', 'experimental', 'force'}
        j = APP.index('const none = !d.money.length', APP.index('function saveSlot('))
        none = APP[j:APP.index(';', APP.index('!d.mmChar', j))]
        for k in sorted(sent | {'items', 'removeItems'}):
            self.assertRegex(none, r'\bd\.%s\b' % k, k)
        for k in ('charLooks', 'nails', 'slotsCleanup'):
            self.assertIn(k, sent)
        # and the engine takes such an edit as a change (an untouched save, every part ticked)
        b = MS.save()
        import savedit
        out, log = savedit.apply(b, {'charLooks': {'experimental': True, 'lucia': {'preset': 'andy', 'parts': ['face', 'hair', 'body']}}})
        self.assertNotEqual(out, b)
        self.assertTrue(any(x.get('what') == 'charlooks' for x in log))

    def test_same_keys_everywhere(self):
        keys = {code: set(json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))) for code in LANGS}
        for code in LANGS:                                      # zh-CN has a few Windows network keys of its own
            self.assertTrue(keys[code] >= keys['de'] if code == 'zh-CN' else keys[code] == keys['de'], code)


if __name__ == '__main__':
    unittest.main()
