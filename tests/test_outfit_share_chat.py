"""Shared outfit codes from a chat (1.54.0, Discord, 7 Dec 2026): Pxrp posts outfits in #pxrps-creations as
"<name>\\nCode: SG1-L-...", and players reported the codes "don't work". What was wrong, and what this covers (1.57.0:
the same for the shorter SG2 codes Save Garage now writes):

  * a code pasted with the chat's formatting (the whole message with its name and "Code:", bold, underline, spoiler,
    strike-through and quote markdown, a full stop after it, a line break inside it, a phone's dashes and invisible
    characters) is found in the text (outfitshare.candidates), by the engine and the page alike, and a broken one is
    still caught by the checksum;
  * a code carries the sharer's own slot's flag (Pxrp's: 2 and 1) and name (5a23b5d0, a label his save has), which the
    Outfit editor's check refuses in another save (unverified_flag, bad_label): outfitshare.fit puts them right for the
    slot it goes into, the page the same way (SGOutfitShare.fit);
  * every one of the codes holds costume pieces the importing character can't be given (unowned_garment): they go in
    only with the outfit's "Allow pieces the game hasn't given" switch, which the import now turns on for the outfit,
    saying which pieces need it, and a refused save offers "Allow it for this outfit";
  * Clothing & style's search: piercings (catalogue list 1) can be added again, and a costume piece says why it can't
    be (no wardrobe item in the game's item database: the Cartel Heist bodysuits, items.ONLY_IN).

Synthetic saves, and the owner's game-written saves where they are on this machine (skipped elsewhere)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import shutil
import subprocess
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import gamewardrobeitems as GW
import items
import outfiteditor as X
import outfitshare as S
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = ROOT / 'ui' / 'outfitshare.js'
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
BASE = '44e21c90'
GENERIC = 'cbe62f7c'
SPARE = 0x6d89bedc                                                 # an outfit slot (empty in the fixture)

# the ten codes Pxrp posted in #pxrps-creations (6-7 Dec 2026), as posted: name, then "Code: ..."
PXRP = [
    ("Tactical PJ's", 'SG1-L-y-YvfAACA0TiHJACZZTNHi8INAfpG5bxAMz_zu8ADbYPrwDrCbyHABJRD0UAXfeMbgECwEmsAgNdYWs'),
    ('Cooties V2', 'SG1-L-WiO10AACAh4vCDRE4hyQB2Ap3-0AzP_O7wF5a6toAekblvEBEaG9zwFdYbpbATwbH5kBhKefNw'),
    ('Pink Powerranger type shi', 'SG1-L-6YFtdwAAAUTiHJAHJbrAiwBoquDSABAvLS4AzP_O7wDpG5bxAPu3h5oAqp3s7wAT4aYE'),
    ('White Cooties', 'SG1-L-5d5LTQAAA0TiHJDr_Vm1Hi8INAldYbpbABGhvc8AE3dOXgBGFfhsACbG8-UAzP_O7wAK4ll7AHlrq2gBbet7cAJTWjTq'),
    ('Mall Rats V2', 'SG1-L-hFrWCQAAAkTiHJAeLwg0Bk9KEkYAd9pf-wBGFfhsAG3re3ABeWuraADM_87vALM67gg'),
    ('Night Ops', 'SG1-L-bXkg-AAABETiHJAeLwg0yGGZVfioA0YK6RuW8QDM_87vAOV4PxABQzZyDAC2bbYeAEbDiAECpuRaxgAsHPsBABlvWk8AhglCAQMSmqwa'),
    ('Biker Reimagined', 'SG1-L-y-YvfAABA0TiHJBMKB9yHi8INAdlOdtJAO4VbX4BvG_sZABt63twAsz_zu8AVL9fLAA2Z1K8AFeMrKE'),
    ('Dump Him (Black)', 'SG1-L-y-YvfAAAAkTiHJAeLwg0CHlrq2gAutNmFAARob3PAEYV-GwAKSjGlABdYbpbAGOTtnQAbet7cAHBqAGq'),
    ('White Cooties (fixed fishnets)', 'SG1-L-5d5LTQAAA0TiHJDr_Vm1Hi8INAoRob3PAEYV-GwAJsbz5QDM_87vAAriWXsAeWuraAFt63twApP3V5AAXWG6WwBIN61bAH55NsY'),
    ('Long awaited **Twitter** outfit', 'SG1-L-BQ9uNwAAAkTiHJDr_Vm1CRGhvc8AX7xbnwDM_87vAF1hulsAs0jFYgCqnezvAD7zLn0A6RuW8QB5a6toAfBZMb0'),
]
GAME_SAVES = ['/home/helm/projects/gta-6-save/research_scratch/timestamps/data/20261130-125040/dec/sdimg_SAVEDATASARC0008/SARC0008',
              '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005']


def code_of(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


def pasted(c):
    """The ways players paste a code from Discord."""
    return {
        'the whole message': "Tactical PJ's\nCode: " + c,
        'bold': '**%s**' % c, 'underline': '__%s__' % c, 'spoiler': '||%s||' % c, 'strike': '~~%s~~' % c,
        'quote': '> ' + c, 'code block': '```\n%s\n```' % c, 'quoted': '“%s”' % c,
        'a full stop after it': 'Code: %s.' % c, 'no space after Code:': 'Code:' + c,
        'wrapped mid-code': c[:25] + '\n' + c[25:], 'wrapped, then a comment': c[:40] + '\n' + c[40:] + '\nlmk if it works',
        'a comment on the next line': c + '\nnice fit', 'a zero-width space': c[:12] + '​' + c[12:],
        'a phone’s dashes': c.replace('-', '‐'), 'lower-case prefix': 'sg1-l-' + c[6:], 'spaced prefix': 'SG1 - L - ' + c[6:],
        'a non-breaking space': c[:30] + ' ' + c[30:],
    }


class PastedFromAChat(unittest.TestCase):
    def test_every_pxrp_code_as_posted(self):
        for name, c in PXRP:
            with self.subTest(name):
                o = S.decode(c)
                self.assertEqual(o['character'], 'lucia')
                self.assertEqual(S.decode('%s\nCode: %s' % (name, c)), o)     # the whole message, copied

    def test_every_pxrp_outfit_as_an_sg2_code(self):
        # 1.57.0: the same outfits as the shorter SG2 codes Save Garage now writes, pasted the same ways
        for name, c in PXRP:
            with self.subTest(name):
                o = S.decode(c)
                c2 = S.encode(o['character'], o['kits'], o['label'], o['flag'])
                self.assertTrue(c2.startswith('SG2-L-'))
                self.assertLess(len(c2), len(c))
                self.assertEqual(S.decode('%s\nCode: %s' % (name, c2)), o)
                for what, text in pasted(c2).items():
                    self.assertEqual(S.decode(text.replace('sg1-l-', 'sg2-l-').replace('SG1 - L - ', 'SG2 - L - ')), o, what)

    def test_chat_formatting_is_tolerated(self):
        c = PXRP[0][1]
        want = S.decode(c)
        for what, text in pasted(c).items():
            with self.subTest(what):
                self.assertEqual(S.decode(text), want)

    def test_still_caught(self):
        c = PXRP[0][1]
        self.assertEqual(code_of(lambda: S.decode(c[:-1] + '.')), 'share_checksum')            # a character lost
        self.assertEqual(code_of(lambda: S.decode('Code: ' + c[:30] + 'x' + c[31:])), 'share_checksum')
        self.assertEqual(code_of(lambda: S.decode('see https://example.com/' + c)), 'share_not_code')   # inside a link
        self.assertEqual(code_of(lambda: S.decode('xSG1-L-AAAA')), 'share_not_code')             # inside a word
        self.assertEqual(code_of(lambda: S.decode('Code: ' + c.replace('SG1', 'SG3'))), 'share_version')
        self.assertEqual(code_of(lambda: S.decode('Code: ' + c.replace('SG1-L', 'SG1-X'))), 'share_bad_code')
        self.assertEqual(code_of(lambda: S.decode('Code: SG1-L-' + 'A' * 2000)), 'share_too_long')
        self.assertEqual(code_of(lambda: S.decode('just words')), 'share_not_code')
        self.assertEqual(S.candidates('a\n' + c + '\nb c')[:3], [c, c + 'b', c + 'bc'])        # what follows: tried piece by piece


class Fit(unittest.TestCase):
    def test_flag_and_name_fitted_to_the_slot(self):
        o = S.decode(PXRP[1][1])                                     # Cooties V2: flag 2, the name 5a23b5d0
        self.assertEqual((o['flag'], o['label']), (2, '5a23b5d0'))
        x, notes = S.fit(o, [GENERIC, 'e9816d77'], 0)
        self.assertEqual((x['flag'], x['label'], x['kits']), (0, GENERIC, o['kits']))
        self.assertEqual(notes, [{'what': 'flag', 'from': 2, 'to': 0}, {'what': 'label', 'from': '5a23b5d0', 'to': GENERIC}])
        x, notes = S.fit(o, ['5A23B5D0'], 2)                         # the slot's own flag, a name the save has: kept
        self.assertEqual((x['flag'], x['label'], notes), (2, '5a23b5d0', []))
        self.assertEqual(S.fit({'character': 'lucia', 'label': '00000000', 'flag': 0, 'kits': []}, [], 0)[1], [])
        self.assertEqual(o['flag'], 2)                               # the read outfit itself is left alone

    def test_through_the_editors_check(self):
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        o = {'character': 'lucia', 'label': '5a23b5d0', 'flag': 2, 'kits': [['ccffceef', BASE], ['5d61ba5b', BASE]]}
        e = lambda t: {'lucia': {'slots': {'%08x' % SPARE: t}, 'acknowledgeUnverified': True}}
        self.assertEqual(code_of(lambda: X.check(b, e(S.target(o)))), 'unowned_garment')        # the police duty belt
        self.assertEqual(code_of(lambda: X.check(b, e(S.target(o, True)))), 'bad_label')        # the sharer's name
        names = [l['hash'] for l in next(c for c in X.read(b)['characters'] if c['key'] == 'lucia')['labels']]
        x, _ = S.fit(o, names, 0)
        self.assertEqual(code_of(lambda: X.check(b, e({**S.target(o, True), 'label': x['label']}))), 'unverified_flag')
        self.assertEqual(X.check(b, e(S.target(x, True)))['lucia']['%08x' % SPARE], ['unwritten_garment'])


@unittest.skipUnless(all(os.path.exists(p) for p in GAME_SAVES), "the owner's game-written saves aren't here")
class PxrpCodesInGameWrittenSaves(unittest.TestCase):
    """Each code as the import puts it in now (fitted, its allow switch on) passes the check in a game-written save;
    without the switch each is refused for a piece Lucia can't be given."""

    def test_codes(self):
        for path in GAME_SAVES:
            b = open(path, 'rb').read()
            lucia = next(c for c in X.read(b)['characters'] if c['key'] == 'lucia')
            slot = next(s['slot'] for s in lucia['slots'] if s['empty'] and s['listed'] and s['slot'] != (lucia['current'] or {}).get('slot'))
            names = [l['hash'] for l in lucia['labels']]
            for name, c in PXRP:
                with self.subTest(save=path[-8:], code=name):
                    o = S.decode(c)
                    x, _ = S.fit(o, names, next(s['flag'] for s in lucia['slots'] if s['slot'] == slot))
                    pieces = X.check_pieces(b, {'lucia': {'slots': {slot: S.target(x)}}})['lucia'][slot]
                    self.assertTrue(any('unowned_garment' in v or 'unverified_garment' in v for v in pieces.values()))
                    self.assertIsNotNone(code_of(lambda: X.check(b, {'lucia': {'slots': {slot: S.target(x)}, 'acknowledgeUnverified': True}})))
                    probs = X.check(b, {'lucia': {'slots': {slot: S.target(x, True)}, 'acknowledgeUnverified': True}})['lucia'][slot]
                    self.assertIn('unwritten_garment', probs)
                    self.assertTrue(set(probs) <= {'unwritten_garment', 'unknown_state', 'unknown_label', 'untested_state'})


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageReadsTheSame(unittest.TestCase):
    def js(self, body):
        script = f"const S = require({json.dumps(str(JS))});\nconst out = (() => {{ {body} }})();\nconsole.log(JSON.stringify(out));"
        r = subprocess.run(['node', '-'], input=script, capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_the_same_readings(self):
        c = PXRP[0][1]
        inputs = list(pasted(c).values()) + ['%s\nCode: %s' % n for n in PXRP] + [
            c[:-1] + '.', 'see https://example.com/' + c, 'xSG1-L-AAAA', c.replace('SG1', 'SG3'), 'SG1-L-' + 'A' * 2000, 'just words', '', '  ',
            'a\n' + c + '\nb c']
        o = S.decode(c)
        c2 = S.encode(o['character'], o['kits'], o['label'], o['flag'])          # 1.57.0: the same, as an SG2 code
        inputs += [x.replace('sg1-l-', 'sg2-l-').replace('SG1 - L - ', 'SG2 - L - ') for x in pasted(c2).values()] + [
            c2[:-1] + '.', c2 + '\nlooks good', c2.replace('-', ' ').replace('SG2 L ', 'SG2-L-'), c2.lower(), 'SG2-L-' + 'A' * 2000]
        got = self.js(f"return {json.dumps(inputs)}.map(t => {{ try {{ return [S.decode(t), S.candidates(t)]; }} catch (e) {{ return e.code; }} }});")
        want = []
        for t in inputs:
            try:
                want.append([S.decode(t), S.candidates(t)])
            except fl.FeatureError as e:
                want.append(str(e))
        self.assertEqual(got, want)

    def test_the_same_fit(self):
        o = S.decode(PXRP[1][1])
        cases = [([GENERIC], 0), (['5a23b5d0'], 2), (['5A23B5D0'], 0), ([], 2)]
        got = self.js(f"const o = {json.dumps(o)}; return {json.dumps(cases)}.map(([l, f]) => S.fit(o, l, f));")
        self.assertEqual(got, [list(S.fit(o, l, f)) for l, f in cases])


class PageAndCatalogue(unittest.TestCase):
    NEW = ['Turned on for this outfit, because {0} can’t be given these pieces as wardrobe items:',
           'Shared outfits like this one have been worn on a PS5, but the game may still hide the outfit or drop a piece when the save loads.',
           'The code has flag {0}, a number from the sharer’s own outfit slot, so it goes in with 0.',
           'Its name in the game ({0}) isn’t one this save uses, so it goes in named Outfit.',
           'Worn in a way this save hasn’t shown for them yet:',
           'To save it as it was shared, turn this on. It counts for all of {0}’s outfits.',
           'Allow it for this outfit',
           'One piece may not show in the game, so the outfit can’t be saved with it yet. Take it off, or press Allow it for this outfit (experimental).',
           'One piece can’t be added to the wardrobe, and outfits mixed with pieces like that were hidden in the game. Take it off, or press Allow it for this outfit (experimental).',
           'Press Take it off, or Allow it for this outfit to keep it. Allowed pieces are experimental: the game may hide the outfit or drop the piece.',
           'Take it off, put back the rest of the game outfit it comes with, or press Allow it for this outfit (experimental).',
           'Allowed for this outfit. Pieces the game hasn’t given can now be saved in it (experimental).',
           'Allowed for this outfit. Press Save edits to this save again.',
           'The game has no wardrobe item for this piece, so it can’t be added to the wardrobe or given by the story. It only comes with {0}. Wear it in an outfit: try it on in the Outfit editor, or wear the whole look from Saved outfits.',
           'The game has no wardrobe item for this piece, so it can’t be added to the wardrobe or given by the story. Wear it in an outfit: try it on in the Outfit editor.',
           'Save Garage doesn’t add this piece to the wardrobe. Wear it in an outfit: try it on in the Outfit editor.']

    def test_import_turns_the_outfits_switch_on(self):
        self.assertIn("oeSet(s.file, who, OSH.slot, oshTarget(o, c, OSH.slot))", APP)
        self.assertIn("if (need.length) { OSH.allow = true; OSH.autoAllow = need;", APP)
        self.assertIn("OSH.allow || OSH.allowSet ? [] : oshNeedsAllow(r, who, slot)", APP)    # never against the player's own choice
        self.assertIn("window.SGOutfitShare.fit(o, (c?.labels || []).map(l => l.hash)", APP)
        self.assertIn('data-osh="ack"', APP)

    def test_refused_save_offers_the_switch(self):
        self.assertIn("OE_ALLOW = new Set(['unverified_garment', 'unowned_garment'])", APP)
        self.assertIn('data-act="oe-allow-goto"', APP)
        self.assertIn("a === 'oe-allow-on'", APP)

    def test_costume_pieces_say_why(self):
        for h in ('410a292f', 'c92ee3d2'):                           # the Cartel Heist bodysuits: no item database row
            self.assertNotIn(h, GW.GAME_ITEMS)
            self.assertNotIn(int(h, 16), items.ITEMS)
            self.assertEqual(items.ONLY_IN[h], {'in': ['The Cartel Heist'], 'db': None})
        self.assertIn('onlyIn', items.catalog())
        self.assertFalse(set(items.ONLY_IN) & {'%08x' % i for i in items.ITEMS})
        self.assertFalse(set(items.ONLY_IN) & set(items.TRY_ON))

    def test_piercings_can_be_added_from_the_search(self):
        ps = [e for e in items.ITEMS.values() if e['k'] == 'piercing' and e['l'] == 1]
        self.assertTrue(ps)
        self.assertIn("const gg3Can = (e, code) => !!e && e.c.includes(code) && (e.l === 4 || e.k === 'piercing');", APP)
        self.assertIn("canAdd = mineFam && gg3Can(e, code) && !own", APP)

    def test_translated(self):
        self.assertEqual(len(LANGS), 15)
        for lang, d in LANGS.items():
            for k in self.NEW:
                with self.subTest(lang=lang, key=k[:40]):
                    self.assertTrue(d.get(k), k)
                    self.assertNotIn('—', d[k])
        for k in self.NEW:
            self.assertNotIn('—', k)


if __name__ == '__main__':
    unittest.main()
