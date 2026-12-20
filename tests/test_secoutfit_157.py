"""1.57.0: the security guard uniform (Discord feature requests, thread 1580552543149359214: "the security shirt from act 4"
and "the private security outfit ... the one from the port area in Vice City", for Lucia and Jason).

  * The act 4 security shirt is the Headliners security T-shirt of the chapter 4 story look Headliners, already offered
    for both (outfitdata, garments.py).
  * The guards' uniform (s_m_x_aa_securityguard_00 on Jason's body, s_f_x_aa_securityguard_00 on Lucia's, and the
    warehouse guards) was not offered: its polo, cargo trousers, cap and Lucia's duty belt are try-on pieces now
    (tryonpieces.py SECURITY GUARD UNIFORM), each for its own body only, and the whole uniform is a "Security guard"
    costume look for each (moddedlooks.COSTUME_LOOKS), experimental. Not the guards' boots (GitHub #263).
Synthetic saves only (test_outfits)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import shutil
import subprocess
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import equip
import gamewardrobeitems as GW
import garmentdrops
import garmentfamilies as F
import garmentnames as GN
import garments
import itemcode
import items
import moddedlooks as M
import outfitdata as D
import outfiteditor as X
import outfits as O
import savedit
import test_outfits as T
import test_wearables_157 as W
import tryonpieces as P
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
EMPTY = '563e915a'                                                # an outfit slot, empty in test_outfits' fixture
BASE = '44e21c90'
BODY = {'jason': 'mr1', 'lucia': 'fr1'}
OTHER = {'jason': 'lucia', 'lucia': 'jason'}
# the guards' ped data (SixNG ped-parts): item -> (who, model)
GUARDS = {'18c35e07': ('jason', 'tshirtpolo_mr1_003'), '2ab5d7df': ('jason', 'tshirtpolo_mr1_003'),
          '230f4b5f': ('jason', 'pantscargo_mr1_000'), '1d320b58': ('jason', 'pantscargo_mr1_000'),
          '7660646d': ('jason', 'hatcapcasual_mr1_001'),
          '65601d69': ('lucia', 'tshirtpolo_fr1_003'), '2c462b1b': ('lucia', 'tshirtpolo_fr1_003'),
          '6e46059e': ('lucia', 'pantscargo_fr1_000'), 'a415dd52': ('lucia', 'pantscargo_fr1_000'),
          '8820ed70': ('lucia', 'hatcapcasual_fr1_001'), '6d9f056e': ('lucia', 'hatcapcasual_fr1_001'),
          '1cd3b40f': ('lucia', 'beltattachmentpolice_fr1_000')}
BOOTS = ('73102655', '30184e05')                                  # the guards' tactical boots (Jason's, Lucia's): not offered
LOOKS = {lk['id']: lk for lk in M.LOOKS}


def edit(who, kits, allow=None):
    target = {'kits': kits, 'label': 'cbe62f7c'}
    if allow is not None:
        target['allowUnwritten'] = allow
    return {who: {'slots': {EMPTY: target}}}


class Headliners(unittest.TestCase):
    def test_the_act_4_security_shirt_is_already_offered(self):
        for look, tee in (('l-look-d24b705e', '0ba2a683'), ('j-look-b98c283c', '37291f24')):
            o = next(o for o in D.OUTFITS if o['id'] == look)
            with self.subTest(look):
                self.assertEqual((o['mission'], o['chapter'], o['story']), ('Headliners', 4, True))
                self.assertIn(tee, [g for g, _ in o['kits']])
                self.assertEqual(GN.label(tee), 'Headliners security T-shirt (black)')
                self.assertIn('SECURITY', garments.info(tee)['note'])


class Pieces(unittest.TestCase):
    def test_what_is_offered(self):
        self.assertEqual({p['id']: (p['who'], p['model']) for p in P.SECURITY}, GUARDS)
        self.assertEqual(sum(1 for p in P.SECURITY if p['who'] == 'jason'), 5)
        self.assertEqual(sum(1 for p in P.SECURITY if p['who'] == 'lucia'), 7)
        for p in P.SECURITY:
            with self.subTest(p['id']):
                self.assertIs(P.BY_ID[p['id']], p)
                self.assertIn('_%s_' % BODY[p['who']], p['drawable'])          # made for that character's body
                self.assertTrue(p['drawable'].startswith(p['model'] + '_'))
                self.assertEqual((p['state'], p['trunk'], p['dropped'], p['offered']), (BASE, False, False, True))
                self.assertNotEqual(p['cat'], 'shoes')                           # no other character's shoes (#263)
                self.assertIn('security', p['words'])
                self.assertIn(p['colour'], p['words'])
                self.assertTrue(p['name'].endswith('(costume, %s)' % p['colour']))
                self.assertRegex(p['rgb'], r'^#[0-9a-f]{6}$')
                for s in (p['name'], p['what'], *p['words']):
                    self.assertNotIn('—', s)
                self.assertEqual(items.TRY_ON[p['id']], dict({'who': p['who'], 'cat': p['cat'], 'words': p['words']},
                                                             **({'sub': p['sub']} if p['sub'] else {})))
        self.assertEqual(P.BY_ID['8820ed70']['sub'], 'hats')                     # Hats & masks > Hats

    def test_never_a_wardrobe_item_or_a_refused_piece(self):
        hides = {g for v in equip.HIDES.values() for g in v}
        for p in P.SECURITY:
            i = int(p['id'], 16)
            with self.subTest(p['id']):
                self.assertNotIn(i, items.ITEMS)
                self.assertNotIn(p['id'], GW.GAME_ITEMS)
                self.assertNotIn(i, garmentdrops.DROPPED)
                self.assertNotIn(i, hides)
                self.assertFalse(any(p['id'] in [g for g, _ in o['kits']] for o in D.OUTFITS))
                self.assertNotIn(p['id'], items.clothing_ids(p['who']))

    def test_not_the_guards_boots(self):
        for h in BOOTS:
            self.assertNotIn(h, items.TRY_ON)
            self.assertNotIn(h, P.BY_ID)
            # 1.60.0 (npccodes): named as an NPC piece now ('npc'), which no way adds: still never offered
            self.assertIn(itemcode.lookup(h)['route'], ('none', 'npc'))

    def test_families_names_notes(self):
        for p in P.SECURITY:
            with self.subTest(p['id']):
                f = F.family(p['id'])
                self.assertEqual((f['who'], f['model']), (p['who'], p['model']))
                self.assertIn(p['id'], f['items'])
                self.assertEqual(GN.label(p['id']), p['name'])
                g = garments.info(p['id'])
                self.assertEqual((g['label'], g['who'], g['inCatalogue']), (p['name'], [p['who']], False))
                self.assertIn('may not stay on', g['note'])
                self.assertNotIn(P.KIT_TIP, g['note'])
                self.assertFalse(O.trunk_piece(p['id']))
        # the caps join the caps of the same model the game already gives (Jason's story caps, Lucia's)
        self.assertIn('218da4f6', F.family('7660646d')['items'])
        self.assertIn('33355c07', F.family('8820ed70')['items'])
        by = {}
        for p in P.PIECES:
            by.setdefault(p['fam'], []).append(p['name'])
        for k, names in by.items():
            self.assertEqual(len(names), len(set(names)), k)

    def test_add_by_item_code(self):
        for p in P.SECURITY:
            with self.subTest(p['id']):
                r = itemcode.lookup(p['id'])
                self.assertEqual((r['route'], r['who'], r['name']), ('outfit', [p['who']], p['name']))

    def test_written_like_any_try_on_piece_on_its_own_body_only(self):
        b = T.save()
        for p in P.SECURITY:
            kits = [[p['id'], BASE]]
            with self.subTest(p['id']):
                got = lambda who, allow: X.check_pieces(b, edit(who, kits, allow))[who][EMPTY][p['id']]  # noqa: E731
                self.assertEqual(got(p['who'], None), ['unverified_garment'])
                self.assertEqual(got(p['who'], True), ['unwritten_garment'])
                self.assertEqual(got(OTHER[p['who']], True), ['not_compatible'])


class Looks(unittest.TestCase):
    def test_a_security_guard_look_for_each(self):
        for lid, who in (('j-co-security', 'jason'), ('l-co-security', 'lucia')):
            lk = LOOKS[lid]
            with self.subTest(lid):
                self.assertEqual((lk['who'], lk['title'], lk['group']), (who, 'Security guard', 'costume'))
                self.assertTrue(lk['allowUnwritten'])
                self.assertIn('try_on', lk['combos'])
                self.assertTrue(M.experimental(lk))
                ids = [g for g, _ in lk['kits']]
                tried = [g for g in ids if g in items.TRY_ON]
                self.assertEqual(len(tried), {'jason': 3, 'lucia': 4}[who])
                for g in tried:
                    self.assertEqual(items.TRY_ON[g]['who'], who)
                self.assertFalse(set(ids) & set(BOOTS))
        self.assertIn(['03b49e0f', 'f4fa40f6'], LOOKS['j-co-security']['kits'])   # his Police duty belt, as the game wears it
        self.assertIn(['f4f941c2', '1e2f0834'], LOOKS['l-co-security']['kits'])   # her shop boots, the guards' own model

    def test_pass_the_check_and_are_written(self):
        b = T.save()
        for lid in ('j-co-security', 'l-co-security'):
            lk = LOOKS[lid]
            with self.subTest(lid):
                got = X.check(b, {lk['who']: {'slots': {EMPTY: M.target(lk)}}})[lk['who']][EMPTY]
                self.assertEqual(set(got) - set(X.ALLOWED_CODES), set())
                self.assertNotIn('untested_state', got)
                out, log = savedit.apply(b, {'outfitEditor': {lk['who']: {'slots': {EMPTY: M.target(lk)}}}})
                c = next(c for c in X.read(out)['characters'] if c['key'] == lk['who'])
                kits = next(s for s in c['slots'] if s['slot'] == EMPTY)['kits']
                self.assertEqual([k['id'] for k in kits], [g for g, _ in lk['kits']])
                worn = {x for x, _ in W.wardrobe(out, lk['who'])}
                self.assertFalse(worn & {int(g, 16) for g in GUARDS})           # no try-on piece added to a wardrobe

    def test_title_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for lang, d in LANGS.items():
            with self.subTest(lang):
                self.assertTrue(d.get('Security guard'))
                self.assertNotEqual(d['Security guard'], 'Security guard')
                self.assertNotIn('—', d['Security guard'])


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Search(unittest.TestCase):
    def test_security_finds_the_pieces(self):
        docs = {p['id']: [p['name'], 'costume', p['id']] + p['words'] for p in P.PIECES}
        script = (f"const S = require({json.dumps(str(ROOT / 'ui' / 'garmentsearch.js'))});\n"
                  f"const docs = {json.dumps(docs)};\n"
                  "const out = {};\n"
                  "for (const q of ['security', 'security guard', 'private security', 'polo']) { const m = S.compile(q, {partial: true}); "
                  "out[q] = Object.entries(docs).filter(([, t]) => m.full(m.test(S.prep(t)))).map(([h]) => h); }\n"
                  "console.log(JSON.stringify(out));")
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        for q in ('security', 'security guard', 'private security'):
            self.assertEqual(set(got[q]) & set(GUARDS), set(GUARDS), q)
        self.assertIn('65601d69', got['polo'])


if __name__ == '__main__':
    unittest.main()
