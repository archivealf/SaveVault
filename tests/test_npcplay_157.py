"""More "play as" characters for Character looks (1.57.0, experimental; dev_scratch/research/npcreskin/03-more-characters.md):
the characters players asked for on the Discord whose ped set has no display name get their name from the game's own
text (tools/charlooks_labels.tsv, read by tools/gen_charlooks.py), characters with no ped-parts output get their body
fit from their head drawables, and every new look is on its character's body with a whole look. Nothing here comes from
a save; the generator check runs only where the game data is on this machine."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import subprocess
import tempfile
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import charlooksworn as CW
from test_charlooks_157 import murmur64

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import gen_charlooks as G  # noqa: E402

LABELS = ROOT / 'tools' / 'charlooks_labels.tsv'
GAME = pathlib.Path('/home/helm/sandbox/gamefiles')
TEXT = GAME / 'out/text/data.rpf/data/lang/american_final.rpf'
RESEARCH = pathlib.Path('/home/helm/projects/gta-6-save/dev_scratch/research/npcreskin')
# The mod menu's 64-bit model keys of the characters asked for (MurmurHash3 of the model name; the names list's own
# hashes, gamefiles/names/clean_names.tsv)
KEYS = {'cs_nicole': 0x2d01873c887f0976, 'cs_tal_sr': 0xb4f612524ed9e2fb, 'cs_tal_kb': 0x4b5b3483dc519808,
        'cs_raul': 0x0520920fdf951443, 'cs_kordell_grant': 0x0e60896e7de02d39, 'cs_brian_heder': 0xb6912a80ed6c91a8,
        'cs_boobie_ike': 0x1ac332332a7e7c3f, 'cs_kyle': 0xf096e6b4aad30ec3, 'cs_raymond': 0x802a4242f58999e5,
        'cs_nastydimez_roxyrashad': 0x607d06da3e308a2c, 'cs_andrea': 0xe9648a99e2870f62}


def rows():
    out = {}
    for line in LABELS.read_text(encoding='utf-8').splitlines():
        line = line.split('#', 1)[0].strip()
        if line:
            m, t, h = line.split()
            out[m] = (t, h)
    return out


def var(*items, listed=None, vid='00000001'):
    return {'id': vid, 'listed': listed, 'items': [dict(it) for it in items]}


class Labels(unittest.TestCase):
    def test_file(self):
        """Every row is a model, a text table and an 8-digit label hash, each model once."""
        text = LABELS.read_text(encoding='utf-8')
        seen = set()
        for line in text.splitlines():
            line = line.split('#', 1)[0].strip()
            if not line:
                continue
            m, t, h = line.split()
            self.assertRegex(m, r'^(cs|u|hc|ig)_[a-z0-9_]+$')
            self.assertRegex(t, r'^[a-z0-9_]+$')
            self.assertRegex(h, r'^[0-9a-f]{8}$')
            self.assertNotIn(m, seen)
            seen.add(m)
        self.assertNotIn('\u2014', text)

    def test_read_from_the_games_text(self):
        """The name is the game's string for that label; a name called out in a scene loses its question mark; a label
        that isn't a plain name is refused."""
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / 'global.json').write_text(json.dumps(
                {'0x5A41B0C9': 'Nicole', '0x00000001': 'Not a ~1~ name', '0x00000002': 'What is going on here?'}))
            (pathlib.Path(d) / 'clb_tower.json').write_text(json.dumps({'0x6F4E3AEB': 'Raymond?'}))
            f = pathlib.Path(d) / 'labels.tsv'
            f.write_text('# x\ncs_nicole global 5a41b0c9\ncs_raymond clb_tower 6f4e3aeb  # comment\n')
            self.assertEqual(G.labels(str(f), d), {'cs_nicole': ('Nicole', 'global:5a41b0c9'),
                                                   'cs_raymond': ('Raymond', 'clb_tower:6f4e3aeb')})
            for bad in ('00000001', '00000002', '00000003'):
                f.write_text('cs_x global %s\n' % bad)
                with self.assertRaises(SystemExit):
                    G.labels(str(f), d)
        self.assertEqual(G.labels(None, None), {})

    @unittest.skipUnless(TEXT.is_dir(), 'the game text is not on this machine')
    def test_names_are_the_games(self):
        """Each offered character named by a label has the game's own string, read again here from the text table."""
        r = rows()
        for p in C.PRESETS:
            if p.get('label'):
                t, h = r[p['model']]
                self.assertEqual(p['label'], '%s:%s' % (t, h))
                s = json.loads((TEXT / ('%s.json' % t)).read_text(encoding='utf-8'))['0x%08X' % int(h, 16)].strip()
                self.assertEqual(p['name'], s.rstrip('?'), p['model'])


class Fit(unittest.TestCase):
    def test_fit_from_the_heads(self):
        """A character with no ped-parts output is on the body its head drawables name; none for two bodies or none."""
        head = {'item': 'aa', 'drawable': 'cs_nicole_head_fr1_asi_000_m_full', 'tags': {}}
        tag = {'item': 'bb', 'tags': {'1c114e61': ['cs_farmm_head_mr1_cau_000_m_full']}}
        eyes = {'item': 'cc', 'drawable': 'head_fr1_asi_000_m_eyes_full', 'tags': {}}
        shirt = {'item': 'dd', 'drawable': 'shirtcasual_mr1_002_full', 'tags': {}}
        self.assertEqual(G.fit_of([var(head, eyes)]), 'fr1')
        self.assertEqual(G.fit_of([var(tag), var(shirt, listed={'model': '1'})]), 'mr1')
        self.assertIsNone(G.fit_of([var(shirt)]))
        mb1 = {'item': 'ee', 'drawable': 'cs_kordell_head_mb1_afr_000_m_full', 'tags': {}}
        mr1 = {'item': 'ff', 'drawable': 'cs_kordell_head_mr1_afr_000_m_full', 'tags': {}}
        self.assertIsNone(G.fit_of([var(mb1), var(mr1)]))           # two bodies: not offered


class SexyyRed(unittest.TestCase):
    """The one new character with a working save ("Sexy Red as Lucia", 02-mandy-saves.md): its kits and render-cache
    entries come from that save (tools/gen_charlooksworn.py), its name from the game's label."""
    def test_confirmed(self):
        p = L.PRESETS[('lucia', 'tal_sr')]
        self.assertTrue(p['confirmed'])
        self.assertEqual(p['src'], 'save')
        self.assertEqual(p['name'], 'Sexyy Red')
        self.assertEqual(CW.LOOKS['tal_sr']['name'], p['name'])
        self.assertEqual(CW.LOOKS['tal_sr']['model'], 'cs_tal_sr')

    def test_drawn_pieces_are_hers(self):
        """The save's head, eyes, lashes, hair, hands and feet are the ones the generator picks from cs_tal_sr's own ped
        data (so the model is right), and every worn kit has the save's cache entry, in zone 12-21 or past 22."""
        w = CW.LOOKS['tal_sr']
        gen = next(p for p in C.PRESETS if p['model'] == 'cs_tal_sr')
        mine = {k for g in ('face', 'hair', 'body') for k, _ in gen[g]}
        for k in ('f65486ab', 'eb17e6f3', '81ba8d7b', 'ac692b37', 'd16402d4', '19c25032'):
            self.assertIn(k, mine)
            self.assertIn(k, [x for x, _ in w['worn']])
        self.assertEqual(sorted(w['cache']), sorted(w['zone'] + w['after']))
        self.assertEqual({k for k, _ in w['worn']}, set(w['zone'] + w['after']))
        for k, e in w['cache'].items():
            self.assertEqual(json.loads(e)['$0x65121749']['$data'], '0x' + k)


class NewLooks(unittest.TestCase):
    def test_model_keys(self):
        """The mod menu's model keys of the characters asked for are their model names' MurmurHash3."""
        for m, k in KEYS.items():
            self.assertEqual(murmur64(m), k, m)

    def test_labelled_looks_are_whole(self):
        """Every look named by a label is on its character's body (fr1 Lucia, mr1 Jason) with one face and a whole
        look, its kits are its own, and it is offered on the page with the rest."""
        r = rows()
        got = [p for p in C.PRESETS if p['model'] in r]
        self.assertEqual([p['model'] for p in got], ['cs_tal_sr'])      # only characters with a working save
        for p in got:
            self.assertEqual(p['fit'], {'lucia': 'fr1', 'jason': 'mr1'}[p['who']], p['id'])
            self.assertEqual(p['src'], 'game')
            roles = [C.ROLES[k] for g in ('face', 'hair', 'body') for k, _ in p[g]]
            for need in ('head', 'eyes', 'eyecaps', 'teeth', 'brows', 'hair', 'haircolour', 'hands', 'feet'):
                self.assertIn(need, roles, (p['id'], need))
            self.assertEqual(roles.count('head'), 1, p['id'])
            self.assertIn((p['who'], p['id']), L.PRESETS)
            self.assertTrue(L.PRESETS[(p['who'], p['id'])].get('confirmed'), p['id'])
            self.assertNotIn('\u2014', p['name'])
        ids = [(p['who'], p['id']) for p in C.PRESETS]
        self.assertEqual(len(ids), len(set(ids)))

    def test_old_looks_unchanged(self):
        """The looks offered before keep their ids, names and models (Vicki and Mandy from the community files)."""
        old = {'mandy': 'cs_mandy', 'vicki': 'cs_vicki', 'andrea': 'cs_andrea', 'andy': 'cs_andy', 'cal': 'cs_cal',
               'drequan': 'cs_drequan', 'valentina': 'cs_valentina', 'jason_old': 'cs_jason_old'}
        have = {p['id']: p for p in C.PRESETS}
        for pid, model in old.items():
            self.assertEqual(have[pid]['model'], model)
        self.assertEqual(have['mandy']['src'], 'pick')
        self.assertEqual(have['vicki']['src'], 'pick')


GEN = ['--vars', str(GAME / 'work/npcreskin157_vars'), '--vars', str(GAME / 'work/npcplay157/vars'),
       '--parts', str(GAME / 'work/npc152'), '--parts', str(GAME / 'work/npc2'), '--parts', str(GAME / 'out/peds'),
       '--lucia', str(GAME / 'out/peds/lucia_variations.json'), '--jason', str(GAME / 'out/peds/jason_variations.json'),
       '--lucia-look', str(GAME / 'out/peds/player_story000_00.look.json'),
       '--jason-look', str(GAME / 'out/peds/player_story000_01.look.json'),
       '--pick', 'cs_vicki=%s' % (RESEARCH / 'outfit_viki.xml'), '--pick', 'cs_mandy=%s' % (RESEARCH / 'outfit_mandy_as_lucia.xml'),
       '--labels', str(LABELS), '--text', str(TEXT)]


@unittest.skipUnless(all(os.path.exists(a) for a in GEN if a.startswith('/')) and
                     (GAME / 'work/npcplay157/vars').is_dir(), 'the game data is not on this machine')
class Generated(unittest.TestCase):
    def test_up_to_date(self):
        """engine/charlooksdata.py is what the generator makes from the game data."""
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_charlooks.py')] + GEN + ['--check'],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
