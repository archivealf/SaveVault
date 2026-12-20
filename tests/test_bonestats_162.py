"""Bones's face and neck tattoos (1.62.0, bonestats-162; GitHub #312, Hasta187, PS5, 1.61.0: with Bones on Jason the
buzz cut, chest, torso and arm tattoos come through, the face and neck are bare).

What the game's data says (sandbox/gamefiles, read as data; nothing of it is in the repo):
* Bones's tattoos are decorations (the decoration catalogue, SixNG work/index/ped_decorations.json, category =
  the part they are drawn on: 378ad10c head, 3817131d upper body). Of his outfit's five decal kits, three carry the
  head records, his face and neck tattoos: 7981f253 (d5a5db07, the half skull over his face), e7a05f8b (4b184242,
  the skull piece of the head and neck) and cd07ec63 (fa4a321c on the head, and c284eb11 on the chest, the "M7"
  the player does see). The other two (2d3ce30b, f53f0f66) are upper-body records. All five are in the look already,
  in the look records, the worn record and the render cache.
* His outfit's nine skin overlays (tag 37192355) are skin-overlay presets of data.rpf's appearance library
  (struct 8a641355: a body zone, a mask and a tile): 162a12f0 a scar on the face, 9553b6b7 blemishes over the face,
  84a77b5c a slash scar on the body, the rest tints and skin shading 13 to 237 ped resources share. None is a tattoo,
  so they stay out (a look's skin overlays change the skin, module docstring of charlooks THE SKIN OF A LOOK).
So the missing face and neck tattoos aren't a kit the generator leaves out: the kits are written, and the cause is
in how the game draws head decorations on Jason (not known without a console test). These tests keep the head
tattoos in the look and the skin marks out of it, and the way back byte for byte."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import importlib.util
import json
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import featurelib as fl
import test_charlooks_157 as CL

ROOT = pathlib.Path(__file__).resolve().parents[1]
KEY = ('jason', 'bones')
HEAD_TATTOOS = ['cd07ec63', '7981f253', 'e7a05f8b']          # kits with a head decoration record (face and neck)
BODY_TATTOOS = ['2d3ce30b', 'f53f0f66']                      # upper-body records only
SKIN_MARKS = ['162a12f0', '84a77b5c', '9553b6b7', 'c90171fa', '0b4c03e5', '3036b76c', 'a2a8f72c', '2a7b538b',
              '4f020483']                                    # his outfit's skin overlays: scars, blemishes, shading
OTHER = ['2e2ae59f', '4c14f20c', 'a50c87dc', 'c03ab001']      # complexion, two skin-set kits, a groom kit
GAME = pathlib.Path('/home/helm/sandbox/gamefiles/work')
DECOS = GAME / 'index' / 'ped_decorations.json'
VARS = [GAME / 'npcall158/batches', GAME / 'npcplay157/vars', GAME / 'npcreskin157_vars', GAME / 'npcplay2_157/vars',
        GAME / 'gangpeds162/vars']
HAVE_GAME = DECOS.exists() and all(v.is_dir() for v in VARS) and (GAME / 'index/ped_models.json').exists()
HEAD_CAT = '378ad10c'


def gen():
    spec = importlib.util.spec_from_file_location('gen_charlooksnpc', ROOT / 'tools' / 'gen_charlooksnpc.py')
    sys.path.insert(0, str(ROOT / 'tools'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def kits(p, g):
    return [k for k, _ in p[g]]


class Look(unittest.TestCase):
    def test_head_tattoos_in_the_face_group(self):
        """The three kits with his face and neck tattoos are in the look, with the Face and make-up part, and worn."""
        p = L.PRESETS[KEY]
        face = kits(p, 'face')
        worn = kits(p, 'worn')
        for k in HEAD_TATTOOS + BODY_TATTOOS:
            self.assertIn(k, face, k)
            self.assertIn(k, worn, k)
            self.assertEqual(L.ROLES[k], 'decal', k)
            self.assertIn(k, L.ALL_CACHE, k)                 # a render-cache entry built from the game's data
        self.assertTrue(frozenset(HEAD_TATTOOS + BODY_TATTOOS) <= L.LOOK_NOTES[KEY]['tattoos'])

    def test_skin_marks_stay_out(self):
        """His outfit's skin overlays (scars, blemishes, shading), complexion and skin-set kits aren't in the look."""
        p = L.PRESETS[KEY]
        have = {k for g in L.GROUPS + ('worn',) for k in kits(p, g)}
        self.assertFalse(have & set(SKIN_MARKS + OTHER))

    def test_generator_takes_every_decal(self):
        """bald() takes every decal kit of the first outfit (the head ones too) and no skin overlay."""
        g = gen()
        vs = [{'id': 'h', 'listed': None, 'items': [{'item': 'aaaa0001', 'layer': 'c31870ed', 'drawable': 'x_head_mr1_000',
                                                       'tags': {'1c114e61': ['x_head_mr1_000']}}]},
              {'id': 'o', 'listed': {'model': 'm'}, 'items': [
                  {'item': 'aaaa0002', 'layer': 'c31870ed', 'decorations': ['d0000001']},
                  {'item': 'aaaa0003', 'layer': 'c31870ed', 'tags': {'37192355': ['e0000001'], 'ae947435': ['100']}}]}]
        kinds = g.G.classify(vs, {})
        look, _ = g.bald(vs, kinds, 'jason', {'face': [['aaaa0001', g.BASE]], 'hair': [], 'body': []})
        face = [k for k, _ in look['face']]
        self.assertIn('aaaa0002', face)
        self.assertNotIn('aaaa0003', face)


class Write(unittest.TestCase):
    def test_written_and_put_back(self):
        """Face and make-up alone writes the head tattoos into the look records, the worn record and the cache; the
        kept copy puts the save back byte for byte."""
        b = CL.save()
        r = L.read(b)
        for parts in (None, ['face']):
            choice = {'preset': 'bones'} if parts is None else {'preset': 'bones', 'parts': parts}
            out, _ = L.apply(b, {'experimental': True, 'jason': choice})
            self.assertTrue(set(HEAD_TATTOOS) <= {k for k, _ in CL.kits(out, 'jason', CL.LOOK)})
            st = L.worn_state(fl.Save(out).text(L.LOOKS), 'jason')
            self.assertTrue(set(HEAD_TATTOOS) <= {k for k, _ in st['kits'][-1]})
            self.assertTrue(set(HEAD_TATTOOS) <= {L._kitid(e) for e in st['cache'][1]})
            back, _ = L.apply(out, {'experimental': True, 'jason': {'restore': r['characters']['jason']['own']}})
            self.assertEqual(back, b)

    def test_jasons_own_skin_kept_not_his_marks(self):
        """Jason's own skin overlays stay (every working Jason save keeps them, KEEP_ROLES); they are skin tone and
        shading layers, none of them a decoration, so they draw no tattoo over Bones's."""
        own = [k for k, r in C.OWN['jason'].items() if r == 'overlay']
        self.assertTrue(own)
        p = L.PRESETS[KEY]
        for k in own:
            self.assertTrue(L.keeps_own('jason', k, p), k)
        self.assertNotIn('overlay', {L.ROLES.get(k) for k in HEAD_TATTOOS})


@unittest.skipUnless(HAVE_GAME, 'the game data is not on this machine')
class GameData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = gen()
        cls.data = cls.g.load_vars(VARS)
        cls.by_model = json.loads((GAME / 'index/ped_models.json').read_text())['by_model']
        cls.cat = {'%08x' % d['name']: '%08x' % d['category'] for d in json.loads(DECOS.read_text())['decorations']}

    def vars_of(self, model):
        return self.data['%x' % self.by_model[str(self.g.joaat(model))]['resource']]

    def test_which_kits_are_the_head_tattoos(self):
        """In Bones's data exactly 7981f253, e7a05f8b and cd07ec63 carry head decorations; his overlays carry none."""
        head = set()
        for v in self.vars_of('cs_bones'):
            for it in v['items']:
                if any(self.cat.get(d) == HEAD_CAT for d in it.get('decorations') or []):
                    head.add(it['item'])
                if '37192355' in (it.get('tags') or {}):
                    self.assertFalse(it.get('decorations'), it['item'])
        self.assertEqual(head, set(HEAD_TATTOOS))

    def test_no_bald_look_misses_a_decal(self):
        """Every bald look (BALD) has every decal kit (decorations on the overlay layer) of its first listed outfit,
        head ones included: Freddie, Big Mike, Dardan and Jermaine Dukes have no head decorations at all."""
        for m in sorted(self.g.BALD):
            vs = self.vars_of(m)
            first = next(v for v in vs if v.get('listed'))
            want = {it['item'] for it in first['items'] if it.get('decorations') and not it.get('drawable')
                    and it.get('layer') == 'c31870ed'}
            p = L.PRESETS[('jason', m[3:])]
            self.assertTrue(want <= set(kits(p, 'face')), m)
            if m != 'cs_bones':
                heads = {it['item'] for v in vs for it in v['items']
                         if any(self.cat.get(d) == HEAD_CAT for d in it.get('decorations') or [])}
                self.assertFalse(heads, m)


if __name__ == '__main__':
    unittest.main()
