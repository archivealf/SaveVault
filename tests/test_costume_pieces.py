"""Other characters' costume pieces to try on, Jason's and Lucia's (1.54.0, engine/tryonpieces.py, merged into
items.TRY_ON) and the costume looks built with them (engine/moddedlooks.py, group 'costume'). Display data (names,
families, notes, search words) for the page; never a catalogue item, so never added to a wardrobe; an outfit holding one
is written only with the outfit's allowUnwritten, refused plainly without, and refused on the other character (made for
the other body). Synthetic saves only."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import shutil
import subprocess
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import equip
import featurelib as fl
import gamewardrobeitems as GW
import garmentdrops
import garmentfamilies as F
import garmentnames as GN
import garments
import items
import moddedlooks as M
import outfiteditor as X
import outfits as O
import savedit
import test_outfits as T
import tryonpieces as P
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
EMPTY = '563e915a'                                                # an outfit slot, empty in the fixture
BODY = {'jason': 'mr1', 'lucia': 'fr1'}
OTHER = {'jason': 'lucia', 'lucia': 'jason'}
LINES = {'jason': 'Not part of Jason’s own wardrobe in the game: it may not stay on. Untested, keep a copy of your save.',
         'lucia': 'Not part of Lucia’s own wardrobe in the game: it may not stay on. Untested, keep a copy of your save.'}
COSTUME = [lk for lk in M.LOOKS if lk.get('group') == 'costume']


def edit(who, kits, allow=None):
    target = {'kits': kits, 'label': 'cbe62f7c'}
    if allow is not None:
        target['allowUnwritten'] = allow
    return {'outfitEditor': {who: {'slots': {EMPTY: target}}}}


def refusal(fn):
    try:
        fn()
    except savedit.SaveError as e:
        return str(e), getattr(e, 'detail', None)
    return None


class Pieces(unittest.TestCase):
    def test_how_many_and_whose(self):
        self.assertEqual(len(P.PIECES), len(P.BY_ID))
        self.assertGreaterEqual(sum(1 for p in P.PIECES if p['who'] == 'jason'), 40)
        self.assertGreaterEqual(sum(1 for p in P.PIECES if p['who'] == 'lucia'), 15)
        for p in P.PIECES:
            with self.subTest(p['id']):
                if not p['offered']:                                            # 1.57.0: Vicki's boots (GitHub #263)
                    self.assertNotIn(p['id'], items.TRY_ON)
                else:
                    self.assertEqual(items.TRY_ON[p['id']], dict({'who': p['who'], 'cat': p['cat'], 'words': p['words']},
                                                                 **({'sub': p['sub']} if p['sub'] else {})))   # the bags: 'sub'
                self.assertIn('_%s_' % BODY[p['who']], p['drawable'])           # made for that character's body
                self.assertIn('_%s_' % BODY[p['who']], p['model'] + '_')
                self.assertIn(p['cat'], ('full', 'tops', 'bottoms', 'shoes', 'hats', 'glasses', 'under', 'other',
                                         'jewellery'))                       # 1.57.0: neckwear, watches, necklaces
                self.assertIn(p['state'], (P.BASE, P.LACED))
        self.assertIn('c98f25b5', items.TRY_ON)                                   # the 1.53.1 suit stays

    def test_never_a_wardrobe_item_or_a_refused_piece(self):
        hides = {g for v in equip.HIDES.values() for g in v}
        for p in P.PIECES:
            i = int(p['id'], 16)
            with self.subTest(p['id']):
                self.assertNotIn(i, items.ITEMS)
                self.assertNotIn(p['id'], GW.GAME_ITEMS)                         # not in the game's item database either
                self.assertEqual(i in garmentdrops.DROPPED, p['dropped'])          # 1.55.0: only the dropped masks
                self.assertNotIn(i, hides)
                self.assertNotIn(p['id'], items.clothing_ids(p['who']))

    def test_internal_names_match_their_ids(self):
        named = [p for p in P.PIECES if p['internal']]
        self.assertGreaterEqual(len(named), 45)
        for p in named:
            with self.subTest(p['id']):
                self.assertEqual('%08x' % fl.joaat(p['internal']), p['id'])
                self.assertTrue(p['internal'].startswith('garment_'))
        # the pattern, on the Mascot outfit's own pieces
        self.assertEqual('%08x' % fl.joaat('garment_costumeanimal_mr1_004_003_006'), '6df7e091')
        self.assertEqual('%08x' % fl.joaat('costumetail_mr1_000_compression_ws00_full'), '80051ac2')   # the tail's drawable

    def test_names_families_and_notes(self):
        for p in P.PIECES:
            with self.subTest(p['id']):
                self.assertEqual(GN.label(p['id']), p['name'])
                self.assertEqual(items.catalog()['labels'][p['id']][4], 'costume')
                f = F.family(p['id'])
                self.assertEqual((f['who'], f['model']), (p['who'], p['model']))
                self.assertIn(p['id'], f['items'])
                g = garments.info(p['id'])
                self.assertEqual((g['label'], g['who'], g['inCatalogue']), (p['name'], [p['who']], False))
                if not p['offered']:                                            # 1.57.0: no longer offered (#263)
                    self.assertIn(P.NOT_SHOWN_NOTE, g['note'])
                elif p['noshow']:                                               # 1.57.0: refused, not shown (#297)
                    self.assertIn(P.NO_SHOW_NOTE, g['note'])
                    self.assertIn('Doesn’t show on Xbox (player test)', g['note'])
                else:
                    self.assertIn('may not stay on', g['note'])
                    self.assertIn('a PS5 dropped it' if p['dropped'] else 'other characters only', g['note'])   # 1.55.0 masks
                for s in (g['note'], p['name'], *p['words']):
                    self.assertNotIn('—', s)
        # the Mascot costume's other colours join its families
        self.assertEqual(F.family('408405aa')['items'][:1], ['6df7e091'])
        self.assertEqual(F.family('c69879c5')['key'], F.family('b6f2da7a')['key'])
        self.assertIn('came off even from a car trunk', garments.info('764295ab')['note'])

    def test_trunk_tip_for_masks_not_mascot_heads(self):
        self.assertTrue(O.trunk_piece('04912531'))                              # rabbit mask
        self.assertTrue(O.trunk_piece('7f442986'))                              # Lucia's bunny masquerade mask
        for g in ('c69879c5', '764295ab', 'f253ef95', 'b6f2da7a', '5275975e'):   # mascot heads, antlers
            self.assertFalse(O.trunk_piece(g), g)
        self.assertTrue({'04912531', 'c961c1de'} <= set(O.trunk_ids()))


class Edit(unittest.TestCase):
    def setUp(self):
        self.b = T.save()

    def test_each_piece_only_with_the_outfits_allow_and_only_on_its_character(self):
        for p in P.PIECES:
            kits = [[p['id'], p['state']]]
            with self.subTest(p['id']):
                pieces = lambda who, allow: X.check_pieces(self.b, edit(who, kits, allow)['outfitEditor'])[who][EMPTY][p['id']]  # noqa: E731
                if p['noshow']:                                                 # 1.57.0 (#297): refused without the allow.
                    # 1.64.0 (noshow-164, #297): the noshow='xbox' block is platform-gated. On a non-Xbox target (the
                    # default here, no xbox flag) the experimental allow now lets these try-on pieces through as any
                    # other unwritten piece; without the allow they stay not_shown. On Xbox they stay not_shown both
                    # ways (test_noshow_164 covers the Xbox path).
                    self.assertEqual(pieces(p['who'], None), ['not_shown'])
                    self.assertEqual(pieces(p['who'], True), ['unwritten_garment'])
                    self.assertEqual(pieces(OTHER[p['who']], True), ['not_compatible'])
                    continue
                self.assertEqual(pieces(p['who'], None), ['unverified_garment'])
                self.assertEqual(pieces(p['who'], True), ['unwritten_garment'])
                self.assertEqual(pieces(OTHER[p['who']], True), ['not_compatible'])

    def test_written_with_the_allow_and_refused_without(self):
        for pid in ('8a8f4553', '7f442986'):                                    # the mermaid tail, Lucia's bunny mask
            p = P.BY_ID[pid]
            with self.subTest(pid):
                kits = [[pid, p['state']]]
                self.assertEqual(refusal(lambda: savedit.apply(self.b, edit(p['who'], kits))), ('unverified_garment', pid))
                self.assertEqual(refusal(lambda: savedit.apply(self.b, edit(OTHER[p['who']], kits, True))), ('not_compatible', pid))
                out, log = savedit.apply(self.b, edit(p['who'], kits, True))
                c = next(c for c in X.read(out)['characters'] if c['key'] == p['who'])
                got = next(s for s in c['slots'] if s['slot'] == EMPTY)['kits']
                self.assertEqual([(k['id'], k['label']) for k in got], [(pid, p['name'])])
                self.assertFalse([x for x in log if x.get('what') == 'items'])     # nothing added to a wardrobe


class Looks(unittest.TestCase):
    def test_furry_and_other_costume_looks_for_both(self):
        furry = {'jason': 0, 'lucia': 0}
        for lk in COSTUME:
            if any('furry' in items.TRY_ON.get(g, {}).get('words', []) or g in ('ad37e894', '6df7e091') for g, _ in lk['kits']):
                furry[lk['who']] += 1
        self.assertGreaterEqual(furry['jason'], 5)
        self.assertGreaterEqual(furry['lucia'], 3)
        for who in ('jason', 'lucia'):
            self.assertGreaterEqual(sum(1 for lk in COSTUME if lk['who'] == who), 8)

    def test_try_on_looks_are_experimental_and_say_why(self):
        for lk in COSTUME:
            uses = [g for g, _ in lk['kits'] if g in items.TRY_ON]
            with self.subTest(lk['id']):
                if uses:
                    self.assertTrue(lk.get('allowUnwritten'))
                    self.assertIn('try_on', lk['combos'])
                    self.assertTrue(M.experimental(lk))
                    for g in uses:
                        self.assertEqual(items.TRY_ON[g]['who'], lk['who'])
                heads = [g for g in uses if 'mascot head' in items.TRY_ON[g]['words']]
                self.assertEqual(bool(heads), 'mascot_head' in lk['combos'])

    def test_pass_the_check_with_the_allow_only(self):
        b = T.save()
        for lk in COSTUME:
            with self.subTest(lk['id']):
                got = X.check(b, {lk['who']: {'slots': {EMPTY: M.target(lk)}}})[lk['who']][EMPTY]
                self.assertEqual(set(got) - set(X.ALLOWED_CODES), set())
                self.assertNotIn('untested_state', got)

    def test_trunk_tip_on_masked_looks(self):
        r = {lk['id']: lk for v in M.read()['looks'].values() for lk in v}
        self.assertEqual(r['j-co-bunny']['trunkPieces'], ['04912531'])
        self.assertEqual(r['l-co-bunny']['trunkPieces'], ['7f442986'])
        self.assertEqual(r['j-co-mascot-orange']['trunkPieces'], [])            # a mascot head: no tip
        self.assertEqual(r['j-co-doctor']['trunkPieces'], ['a5897208'])
        self.assertEqual({lk['group'] for lk in r.values()}, {'modded', 'costume'})


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Search(unittest.TestCase):
    """The pickers search the name, 'costume' and TRY_ON's words with ui/garmentsearch.js; Find a feature finds the
    Costume looks and the Outfit editor."""
    def test_furry_mascot_animal_costume_onesie(self):
        docs = {p['id']: [p['name'], 'costume', p['id']] + p['words'] for p in P.PIECES}
        queries = {'furry': '408405aa', 'mascot': 'c69879c5', 'animal': 'b93f835c', 'costume': '38a6b07a',
                   'onesie': 'ae55c064', 'fursuit': '6515cecd', 'mermaid': '8a8f4553', 'bunny': '7f442986',
                   'werewolf': 'b93f835c', 'antlers': '5275975e', 'firefighter': 'fd2bb3ed', 'maid': '38a6b07a'}
        script = (f"const S = require({json.dumps(str(ROOT / 'ui' / 'garmentsearch.js'))});\n"
                  f"const docs = {json.dumps(docs)}, qs = {json.dumps(list(queries))};\n"
                  "const out = {};\n"
                  "for (const q of qs) { const m = S.compile(q, {partial: true}); "
                  "out[q] = Object.entries(docs).filter(([, t]) => m.full(m.test(S.prep(t)))).map(([h]) => h); }\n"
                  "console.log(JSON.stringify(out));")
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        for q, h in queries.items():
            with self.subTest(q):
                self.assertIn(h, got[q])
        self.assertGreaterEqual(len(got['furry']), 15)

    def test_find_a_feature(self):
        src = APP[APP.index('  const W_EDIT = '):APP.index('  let findDlg = null')]
        script = ("const T = s => s; const HELP = [['connect', 'Connecting and pairing', 'console', 0, [['x', 'x', '']]]];\n" + src +
                  "\nconst top = q => findResults(q).slice(0, 4).map(e => e.t);\n"
                  "console.log(JSON.stringify(Object.fromEntries(['furry', 'mascot', 'onesie', 'costume', 'animal costume', 'werewolf'].map(q => [q, top(q)]))));")
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        for q, res in got.items():
            with self.subTest(q):
                self.assertTrue({'Costume looks', 'Outfit editor'} & set(res), res)


class Page(unittest.TestCase):
    def test_the_line_names_the_character(self):
        self.assertIn('const tryOnLine = id =>', APP)
        for line in LINES.values():
            self.assertIn(line, APP)
        self.assertNotIn('T(TRY_ON_LINE)', APP)

    def test_costume_looks_have_their_own_list(self):
        mod = APP[APP.index('  function ofModded(s, c) {'):]
        mod = mod[:mod.index('\n  }\n')]
        self.assertIn("lk.group === 'costume'", mod)
        self.assertIn('<h4>Costume looks</h4>', mod)
        self.assertIn("find: 'Costume looks'", APP)

    def test_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        texts = ({LINES['lucia'], 'Costume looks', M.COMBOS['try_on']['note'], M.COMBOS['mascot_head']['note']}
                 | {lk['title'] for lk in COSTUME}
                 | {f'Furry, mascot and animal costumes and a few uniforms for {w}. Most use pieces only other characters wear '
                    'in the game: the look allows them for its outfit, and the game may drop them.' for w in ('Lucia', 'Jason')})
        for t in texts:
            self.assertNotIn('—', t)
        for lang, d in LANGS.items():
            for t in texts:
                with self.subTest(lang=lang, text=t[:30]):
                    self.assertTrue(d.get(t), 'missing')
                    self.assertNotIn('—', d[t])
        self.assertIn('Furry, mascot and animal costumes and a few uniforms for ${whoName(c.key)}.', APP)


if __name__ == '__main__':
    unittest.main()
