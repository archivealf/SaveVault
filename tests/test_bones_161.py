"""Bones on Jason (1.61.0, bones; owner's row: cs_bones, mm3_lo64 0x80A5A1F395CFDB51; Discord: "I wanna add bones tats",
"Get Bones save"). His game data has no hairstyle (bald), so 1.58.0's generator left him out ('incomplete: hair
haircolour'); tools/gen_charlooksnpc.py BALD now makes his look whole with Jason's own hair (a shaved buzz cut), his
own brows and the body decals of his outfit, which are his tattoos (his skin set is one 160 models share). Not tested
on a PS5: "Not tested yet", like every generated look. The look's note (charlooks.LOOK_NOTES) says how his tattoos
come, the Tattoos list counts them (look_tattoos), and the own look takes them off. On test_charlooks_157's small
synthetic save (nothing here comes from a real save)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import importlib.util
import json
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import test_charlooks_157 as CL

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
KEY = ('jason', 'bones')
HEAD = 'a18a0304'                                    # hc_cs_bones_head_mr1_lat_000_m
BROWS = '934d0ddf'                                   # browsangle_mr1_001_long, from his outfit
TATTOOS = ['2d3ce30b', 'cd07ec63', '7981f253', 'e7a05f8b', 'f53f0f66']   # his outfit's body decals
SNEAKERS = '207b8e64'                                # decorated, no drawable: classed 'tattoo' by the rule, his shoes


def gen():
    spec = importlib.util.spec_from_file_location('gen_charlooksnpc', ROOT / 'tools' / 'gen_charlooksnpc.py')
    sys.path.insert(0, str(ROOT / 'tools'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def kits(p, g):
    return [k for k, _ in p[g]]


class Data(unittest.TestCase):
    def test_the_owners_row(self):
        """cs_bones, the model the owner's row names: MurmurHash3 x64 low 64 0x80A5A1F395CFDB51, joaat 8f34e523."""
        g = gen()
        self.assertEqual(g.murmur64('cs_bones'), 0x80A5A1F395CFDB51)
        self.assertEqual(g.joaat('cs_bones'), 0x8f34e523)
        p = L.PRESETS[KEY]
        self.assertEqual((p['model'], p['name'], p['who'], p['kind'], p['fit']), ('cs_bones', 'Bones', 'jason', 'cast', 'mr1'))
        self.assertTrue(p['gen'])
        self.assertNotIn(('lucia', 'bones'), L.PRESETS)

    def test_his_look(self):
        """His head set, his brows and his tattoos in the face group; Jason's own hair; his skin and body shape."""
        p = L.PRESETS[KEY]
        face = kits(p, 'face')
        self.assertIn(HEAD, face)
        self.assertEqual(L.ROLES[HEAD], 'head')
        self.assertIn(BROWS, face)
        self.assertEqual(face[-len(TATTOOS):], TATTOOS)
        for k in TATTOOS:
            self.assertEqual(L.ROLES[k], 'decal', k)
            self.assertEqual(L.GROUP[L.ROLES[k]], 'face', k)
        self.assertNotIn(SNEAKERS, [k for g in L.GROUPS for k in kits(p, g)])
        self.assertEqual(kits(p, 'hair'), L.OWN_LOOK['jason']['hair'])
        self.assertTrue(all(k in C.OWN['jason'] for k in kits(p, 'hair')))
        roles = {L.ROLES.get(k) for k in kits(p, 'body')}
        self.assertTrue({'hands', 'feet', 'shape'} <= roles)
        self.assertFalse(p['faceOnly'])

    def test_the_generator_rule(self):
        """BALD names Bones (1.61.0, baldnpcs: and the other bald characters, test_baldnpcs_161); its own hair is the
        look the game gives each player (charlooks.OWN_LOOK)."""
        g = gen()
        self.assertIn('cs_bones', g.BALD)
        for who in L.WHO:
            self.assertEqual(g.OWN_HAIR[who], L.OWN_LOOK[who]['hair'], who)

    def test_needs_a_ps5_test(self):
        """Not proven, not confirmed by players: the page says "Not tested yet"."""
        p = L.PRESETS[KEY]
        self.assertFalse(L.proven(p))
        self.assertNotIn('bones', L.PLAYER_CONFIRMED)
        e = next(x for x in L.generated()['jason'] if x['id'] == 'bones')
        self.assertFalse(e['tested'])
        self.assertNotIn('playerConfirmed', e)
        self.assertEqual(e['model'], 'cs_bones')

    def test_the_note(self):
        """The look's note: his tattoos are part of his look (the face part), not tattoos, and he is bald."""
        d = L.LOOK_NOTES[KEY]
        self.assertEqual(sorted(d['tattoos']), sorted(TATTOOS))
        self.assertTrue(frozenset(TATTOOS) <= L.LOOK_TATTOOS)
        e = next(x for x in L.generated()['jason'] if x['id'] == 'bones')
        self.assertEqual(e['lookNote'], d['note'])
        for s in ('Face and make-up', 'Tattoos list', 'bald', 'own look back'):
            self.assertIn(s, d['note'])
        self.assertNotIn(chr(0x2014), d['note'])
        self.assertNotIn('lookNote', next(x for x in L.generated()['jason'] if x['id'] != 'bones'))


class Write(unittest.TestCase):
    def test_his_tattoos_come_with_the_look(self):
        """Written: the page says Bones is on, his tattoos are in the look records and the Tattoos list counts them;
        the kept copy puts the save back byte for byte, and Jason's own look takes them off."""
        b = CL.save()
        r = L.read(b)
        out, log = L.apply(b, {'experimental': True, 'jason': {'preset': 'bones'}})
        c = L.read(out)['characters']['jason']
        self.assertEqual(c['now'], 'bones')
        self.assertEqual(log[0]['look'], 'bones')
        written = {k for k, _ in CL.kits(out, 'jason', CL.LOOK)}
        self.assertTrue(set(TATTOOS) <= written)
        self.assertIn(HEAD, written)
        self.assertEqual(c['lookTattoos'], sorted(TATTOOS))
        self.assertEqual(L.read(b)['characters']['jason']['lookTattoos'], [])
        back, _ = L.apply(out, {'experimental': True, 'jason': {'restore': r['characters']['jason']['own']}})
        self.assertEqual(back, b)
        own, _ = L.apply(out, {'experimental': True, 'jason': {'preset': 'own'}})
        self.assertEqual(L.read(own)['characters']['jason']['lookTattoos'], [])
        self.assertFalse(set(TATTOOS) & {k for k, _ in CL.kits(own, 'jason', CL.LOOK)})

    def test_face_part_alone_brings_them(self):
        """The tattoos are in the face group: Face and make-up alone brings them; Hair and body alone don't."""
        b = CL.save()
        out, _ = L.apply(b, {'experimental': True, 'jason': {'preset': 'bones', 'parts': ['face']}})
        self.assertTrue(set(TATTOOS) <= {k for k, _ in CL.kits(out, 'jason', CL.LOOK)})
        out, _ = L.apply(b, {'experimental': True, 'jason': {'preset': 'bones', 'parts': ['hair', 'body']}})
        self.assertFalse(set(TATTOOS) & {k for k, _ in CL.kits(out, 'jason', CL.LOOK)})

    def test_own_skin_keeps_his_tattoos(self):
        """Keep the own skin (1.60.0) takes his skin out, never his tattoos."""
        p = L.own_skin(L.PRESETS[KEY])
        self.assertEqual(kits(p, 'face')[-len(TATTOOS):], TATTOOS)
        self.assertFalse([k for k in kits(p, 'body') if L.ROLES.get(k) in ('hands', 'feet')])


class Page(unittest.TestCase):
    def test_the_note_shows(self):
        """NPC swap's card, Character looks' row and the new Wardrobe's sheet show the engine's note."""
        self.assertIn("const clNote = p => (typeof p?.lookNote === 'string' && p.lookNote) || '';", APP)
        self.assertIn('<span class="ns-card-note">${esc(clNote(p))}</span>', APP)
        self.assertIn('<li class="cl-note">${esc(clNote(p))}</li>', APP)
        self.assertIn('note: clNote(p), aka: clAka(p), model: p.model', APP)   # 1.61.0 baldnpcs: 'aka'
        self.assertIn('<span class="wdx-ch-sub wdx-ch-note">${E(p.note)}</span>', INDEX)

    def test_search_finds_him(self):
        """NPC swap's search is on the name and the model name: "Bones" and "cs_bones" both find him."""
        self.assertIn("clFold(`${p.name} ${clAka(p)} ${p.model || ''}`).includes(w)", APP)   # 1.61.0 baldnpcs: 'aka'
        e = next(x for x in L.generated()['jason'] if x['id'] == 'bones')
        for q in ('bones', 'cs_bones'):
            self.assertIn(q, ('%s %s' % (e['name'], e['model'])).lower())

    def test_i18n(self):
        """The note in all 14 languages, without an em or en dash, the names kept."""
        note = L.LOOK_NOTES[KEY]['note']
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            v = d.get(note)
            self.assertTrue(v, code)
            self.assertNotIn(chr(0x2014), v, code)
            self.assertNotIn(chr(0x2013), v, code)
            self.assertIn('Bones', v, code)
            self.assertIn('Jason', v, code)


if __name__ == '__main__':
    unittest.main()
