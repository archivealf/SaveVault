"""Freddie, Big Mike, Dardan and Jermaine Dukes on Jason (1.61.0, baldnpcs; Discord thread 1581335730398036019 asks for
"Freddie Gibbs"). Like Bones (test_bones_161), their game data has no hairstyle at all, so 1.58.0's generator left them
out ('incomplete: hair'); tools/gen_charlooksnpc.py BALD now makes each look whole with Jason's own hair (his shaved
buzz cut) and brings the body decals of their outfit or grooming set (tattoos or skin marks: the decorations have no
names) in the face group. Not tested on a PS5: "Not tested yet". Each look's note (charlooks.LOOK_NOTES) says how the
decals come and that the character has no hairstyle; the Tattoos list counts the decals (look_tattoos) and the own
look takes them off. Freddie is found as "Freddie Gibbs" too ('aka'). Kai, Ricky Billysgang, Chuck and the others
the generator names stay out. On test_charlooks_157's small synthetic save (nothing here comes from a real save)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import importlib.util
import json
import os
import shutil
import tempfile
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import test_charlooks_157 as CL
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
# id: (model, name, MurmurHash3 x64 low 64, joaat, head kit, the decals that come with the look)
LOOKS = {
    'freddie': ('cs_freddie', 'Freddie', 0x3C19DC56336CA738, 0x5d8b4eea, '624468db', ['8cd5268b', 'dbea0733']),
    'big_mike': ('cs_big_mike', 'Big Mike', 0x0FEB4E18559AAB0E, 0x4ab289f5, '2b20f54e', ['3e0977fa']),
    'dardan': ('cs_dardan', 'Dardan', 0xF86525C8B70A3672, 0xf4386436, 'efa924d9', ['8f7da0f0']),
    'jermaine_dukes': ('cs_jermaine_dukes', 'Jermaine Dukes', 0x72D28C71DBB149E0, 0x314f7c5f, '13f4991a',
                       ['67c9e614', '3e73af87', 'bd20cc39']),
}
# skipped for having no hairstyle but not added (gen_charlooksnpc.py BALD has why)
LEFT_OUT = ('cs_kai', 'cs_ricky_billysgang', 'cs_chuck', 'cs_club_vip_guest', 'cs_valentinabodyguard',
            'cs_dirtycop_01', 'cs_kent_andrews', 'cs_mangrove_hunter', 'cs_the_hitman', 'cs_papa_assistant_00',
            'cs_papa_assistant_01', 'cs_papa_audacity', 'cs_jasir')


def gen():
    spec = importlib.util.spec_from_file_location('gen_charlooksnpc', ROOT / 'tools' / 'gen_charlooksnpc.py')
    sys.path.insert(0, str(ROOT / 'tools'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def kits(p, g):
    return [k for k, _ in p[g]]


def entry(pid):
    return next(x for x in L.generated()['jason'] if x['id'] == pid)


class Data(unittest.TestCase):
    def test_models(self):
        """Each model name matches both of the menu's hashes; a Jason look of the story cast, generated."""
        g = gen()
        for pid, (model, name, mm, jo, _, _) in LOOKS.items():
            self.assertEqual(g.murmur64(model), mm, pid)
            self.assertEqual(g.joaat(model), jo, pid)
            p = L.PRESETS[('jason', pid)]
            self.assertEqual((p['model'], p['name'], p['who'], p['kind'], p['fit']), (model, name, 'jason', 'cast', 'mr1'))
            self.assertTrue(p['gen'], pid)
            self.assertNotIn(('lucia', pid), L.PRESETS)

    def test_the_generator_rule(self):
        """BALD: Bones and these four, nobody else; Kai and the rest stay out."""
        g = gen()
        self.assertEqual(g.BALD, frozenset({'cs_bones'} | {v[0] for v in LOOKS.values()}))
        models = {p['model'] for p in L.PRESETS.values()}
        for m in LEFT_OUT:
            self.assertNotIn(m, g.BALD)
            self.assertNotIn(m, models)

    def test_their_looks(self):
        """Their own head set and decals in the face group, Jason's own hair, hands and feet of their own."""
        for pid, (_, _, _, _, head, decals) in LOOKS.items():
            p = L.PRESETS[('jason', pid)]
            face = kits(p, 'face')
            self.assertIn(head, face, pid)
            self.assertEqual(L.ROLES[head], 'head')
            self.assertEqual([k for k in face if L.ROLES.get(k) == 'decal'], decals, pid)
            for k in decals:
                self.assertEqual(L.GROUP[L.ROLES[k]], 'face', k)
            self.assertTrue(any(L.ROLES.get(k) == 'brows' or C.OWN['jason'].get(k) == 'brows' for k in face), pid)
            self.assertEqual(kits(p, 'hair'), L.OWN_LOOK['jason']['hair'], pid)
            self.assertTrue(all(k in C.OWN['jason'] for k in kits(p, 'hair')))
            self.assertTrue({'hands', 'feet'} <= {L.ROLES.get(k) for k in kits(p, 'body')}, pid)
            self.assertFalse(p['faceOnly'], pid)
            self.assertTrue(p['outfit'], pid)

    def test_not_tested_yet(self):
        """Not proven, not confirmed by players: the page says "Not tested yet"."""
        for pid, (model, *_) in LOOKS.items():
            p = L.PRESETS[('jason', pid)]
            self.assertFalse(L.proven(p), pid)
            self.assertNotIn(pid, L.PLAYER_CONFIRMED)
            e = entry(pid)
            self.assertFalse(e['tested'], pid)
            self.assertNotIn('playerConfirmed', e)
            self.assertEqual(e['model'], model)

    def test_the_notes(self):
        """Each note: the decals come with the face part, not as tattoos, and the character has no hairstyle."""
        for pid, (_, name, _, _, _, decals) in LOOKS.items():
            d = L.LOOK_NOTES[('jason', pid)]
            self.assertEqual(sorted(d['tattoos']), sorted(decals), pid)
            self.assertTrue(d['tattoos'] <= L.LOOK_TATTOOS)
            self.assertEqual(entry(pid)['lookNote'], d['note'])
            for s in (name, 'Face and make-up', 'Tattoos list', 'no hairstyle', 'own look back', 'buzz cut'):
                self.assertIn(s, d['note'], pid)
            self.assertNotIn(chr(0x2014), d['note'])
            self.assertNotIn(chr(0x2013), d['note'])

    def test_aka(self):
        """Freddie's 'aka' is the name players use; nobody else has one."""
        self.assertEqual(entry('freddie')['aka'], 'Freddie Gibbs')
        self.assertEqual([x['id'] for w in L.WHO for x in L.generated()[w] if 'aka' in x], ['freddie'])


class Write(unittest.TestCase):
    def test_each_look_and_back(self):
        """Written: the look is on, its decals are in the look records and the Tattoos list counts them; the kept copy
        puts the save back byte for byte and Jason's own look takes them off."""
        b = CL.save()
        r = L.read(b)
        for pid, (_, _, _, _, head, decals) in LOOKS.items():
            out, log = L.apply(b, {'experimental': True, 'jason': {'preset': pid}})
            c = L.read(out)['characters']['jason']
            self.assertEqual(c['now'], pid)
            self.assertEqual(log[0]['look'], pid)
            written = {k for k, _ in CL.kits(out, 'jason', CL.LOOK)}
            self.assertTrue(set(decals) <= written, pid)
            self.assertIn(head, written)
            self.assertEqual(c['lookTattoos'], sorted(decals), pid)
            back, _ = L.apply(out, {'experimental': True, 'jason': {'restore': r['characters']['jason']['own']}})
            self.assertEqual(back, b, pid)
            own, _ = L.apply(out, {'experimental': True, 'jason': {'preset': 'own'}})
            self.assertEqual(L.read(own)['characters']['jason']['lookTattoos'], [])
            self.assertFalse(set(decals) & {k for k, _ in CL.kits(own, 'jason', CL.LOOK)}, pid)

    def test_face_part_brings_the_decals(self):
        """Face and make-up alone brings them; Hair and body alone don't."""
        b = CL.save()
        for pid, (*_, decals) in LOOKS.items():
            out, _ = L.apply(b, {'experimental': True, 'jason': {'preset': pid, 'parts': ['face']}})
            self.assertTrue(set(decals) <= {k for k, _ in CL.kits(out, 'jason', CL.LOOK)}, pid)
            out, _ = L.apply(b, {'experimental': True, 'jason': {'preset': pid, 'parts': ['hair', 'body']}})
            self.assertFalse(set(decals) & {k for k, _ in CL.kits(out, 'jason', CL.LOOK)}, pid)

    def test_own_skin_keeps_the_decals(self):
        """Keep the own skin (1.60.0) takes the skin out, never the decals."""
        for pid, (*_, decals) in LOOKS.items():
            p = L.own_skin(L.PRESETS[('jason', pid)])
            self.assertTrue(set(decals) <= set(kits(p, 'face')), pid)
            self.assertFalse([k for k in kits(p, 'body') if L.ROLES.get(k) in ('hands', 'feet')], pid)


SHEET_JS = r"""
const fs = require('node:fs');
const js = fs.readFileSync(process.argv[1], 'utf8');
const a = js.indexOf('const CHARS_PAGE'), b = js.indexOf('let charsTimer');
const {charsFind} = new Function(js.slice(a, b) + '\nreturn {charsFind};')();
const list = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = {};
for (const q of ['freddie gibbs', 'gibbs', 'freddie', 'cs_freddie', 'big mike', 'cs_big_mike', 'dardan', 'jermaine dukes'])
  out[q] = charsFind(list, q).map(p => p.id);
console.log(JSON.stringify(out));
"""


class Page(unittest.TestCase):
    def test_search_wiring(self):
        """NPC swap's and Character looks' searches and the Wardrobe sheet's search read 'aka' too."""
        self.assertIn("const clAka = p => (typeof p?.aka === 'string' && p.aka) || '';", APP)
        self.assertEqual(APP.count("clFold(`${p.name} ${clAka(p)} ${p.model || ''}`).includes(w)"), 2)
        self.assertIn('aka: clAka(p), model: p.model', APP)
        self.assertIn("fold(`${p.name} ${p.aka || ''} ${p.model || ''}`).includes(x)", INDEX)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_sheet_search_finds_them(self):
        """The sheet's search finds each by name and model name, and Freddie as "Freddie Gibbs"."""
        lst = [{'id': x['id'], 'name': x['name'], 'model': x['model'], 'aka': x.get('aka', '')} for x in L.generated()['jason']]
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'list.json')
            with open(f, 'w') as fh:
                json.dump(lst, fh)
            proc = nodescript.run(['node', '-e', SHEET_JS, str(ROOT / 'ui' / 'wardrobe' / 'index.js'), f],
                                  capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        r = json.loads(proc.stdout)
        for q in ('freddie gibbs', 'gibbs', 'freddie', 'cs_freddie'):
            self.assertIn('freddie', r[q], q)
        self.assertEqual(r['gibbs'], ['freddie'])
        self.assertIn('big_mike', r['big mike'])
        self.assertIn('big_mike', r['cs_big_mike'])
        self.assertIn('dardan', r['dardan'])
        self.assertIn('jermaine_dukes', r['jermaine dukes'])

    def test_i18n(self):
        """Each note in all 14 languages, without an em or en dash, the names kept."""
        for pid, (_, name, *_) in LOOKS.items():
            note = L.LOOK_NOTES[('jason', pid)]['note']
            for code in LANGS:
                d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
                v = d.get(note)
                self.assertTrue(v, (code, pid))
                self.assertNotIn(chr(0x2014), v, code)
                self.assertNotIn(chr(0x2013), v, code)
                self.assertIn(name, v, code)
                self.assertIn('Jason', v, code)


if __name__ == '__main__':
    unittest.main()
