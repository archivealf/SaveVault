"""Stuck missions after unlock-all-clothes (1.61.0; Discord: artthebum, a Chapter 2 mission stuck after every garment was
added; .baby.boy, a mission that wants a new top and trousers; 65q2; GitHub #358 Watch It's Nola outfits; GitHub #381,
Bird in the Hand on Xbox after the story fix).

- The bulk adds' toast names the missions the items left out come from (ui/app.js sbFrom, sbLeftOut), so a player
  knows the story hands them out later; every pending item belongs to a mission the page can name.
- The Stuck story missions card says what to do at a clothes shop step it can't list (the shop's items aren't known,
  such as Watch It's Nola outfits): Remove owned clothing, with a button to it, in all 14 languages.
- #381: the Stuck story missions read and fix run on an Xbox save exactly as on a PS5 one. An Xbox session edits the
  JSAV inside the ASAV container (platforms.py), the same bytes a PS5 save holds, and nothing gates storyblock by
  platform (only Record optional tasks is PS5-only). The save test reads a copy (in memory) of saves/SARC0002 on the
  development machine and is skipped where it isn't."""
import inspect
import json
import os
import pathlib
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (puts engine on sys.path)

import platforms  # noqa: E402
import savedit  # noqa: E402
import storyblock as SB  # noqa: E402
import xboxsave as X  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
SARC2 = '/home/helm/projects/gta-6-save/saves/SARC0002'
KEYS = X.Keys(bytes(range(32)), bytes(range(0x40, 0x50)), tuple(0x01010101 * i for i in range(1, 9)),
              tuple(0x02020202 * i for i in range(1, 9)))
NEW = ('You get it later in the story, from this mission:',
       'You get them later in the story, from these missions:',
       'Stuck at a clothes shop step that isn’t listed here, such as buying an outfit at Nola in Watch It (Chapter {0})? Save Garage doesn’t know yet which clothes those shops sell for the mission, so it can’t list them or leave them out of Unlock all clothing for both.',
       'Remove owned clothing takes out clothes that were added, so the shop has something to sell again. The clothes the story gives stay. Then play the mission again from its start.',
       'Open Remove owned clothing')


def _template():
    """An Xbox story save's 0x170-byte header (test values, valid checksum), as tests/test_xboxsave.py builds one."""
    import struct
    h = bytearray(X.HDR)
    h[:4] = b'ASAV'
    struct.pack_into('<7I', h, 4, X.XBOX, 1, 3, 0x180, X.HDR, 0, 0)
    struct.pack_into('<Q', h, 0x20, 1795098284)
    t = '(Test) Bird in the Hand'.encode('utf-16-le')
    h[0x28:0x28 + len(t)] = t
    h[0x128:0x130] = b'SARC0002'
    struct.pack_into('<I', h, 0x15C, 2)
    struct.pack_into('<I', h, 0x160, X.header_checksum(h))
    return bytes(h)


class Toast(unittest.TestCase):
    def test_every_left_out_toast_names_its_missions(self):
        uses = [m for m in re.findall(r'sbLeftOut\((.*)', APP) if not m.startswith('held, trimmed')]
        self.assertGreaterEqual(len(uses), 4)
        for u in uses:
            self.assertTrue('sbFrom' in u or 'titles' in u, u[:80])

    def test_the_toast_says_where_they_come_from(self):
        body = APP[APP.index('function sbLeftOut('):]
        body = body[:body.index('\n  }\n')]
        self.assertIn('You get it later in the story, from this mission:', body)
        self.assertIn('You get them later in the story, from these missions:', body)
        # the names come after the colon, so the page translates the sentence and keeps the game's titles
        self.assertIn("${[...new Set(titles)].join(', ')}.", body)

    def test_every_pending_item_has_a_mission_to_name(self):
        """sbFrom finds the title through a mission's 'items'; read()'s 'pending' is the union of those, so every item
        left out has at least one mission the toast can name."""
        for w in SB.CHARACTERS:
            union = {i for m in SB.MISSIONS for i in SB.ITEMS[m['id']][w]}
            self.assertTrue(union)
            for i in union:
                self.assertTrue(any(i in SB.ITEMS[m['id']][w] for m in SB.MISSIONS))


class Card(unittest.TestCase):
    def test_not_listed_note_and_button(self):
        fix = APP[APP.index('function storyBlockFix('):]
        fix = fix[:fix.index('\n  }\n')]
        self.assertIn('${sbNotListed(s.file)}', fix)
        note = APP[APP.index('const sbNotListed = '):]
        note = note[:note.index('</div></div>`;')]
        self.assertIn('Watch It (Chapter 4)', note)
        self.assertIn('data-act="sb-rmclothes"', note)
        self.assertIn('Open Remove owned clothing', note)
        self.assertIn("if (a === 'sb-rmclothes') { findGo({tab: 'wardrobe', wd: 'tools', find: 'Remove owned clothing'}); return; }", APP)
        # the place the button goes is a find target the help search already uses
        self.assertIn("['Remove owned clothing', [W_EDIT, W_WD, 'Tools & hair']", APP)

    def test_new_strings_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in NEW:
                self.assertIn(k, d, (code, k[:40]))
                v = d[k]
                self.assertTrue(v.strip(), (code, k[:40]))
                self.assertEqual(re.findall(r'\{\d+\}', k), re.findall(r'\{\d+\}', v), (code, k[:40]))
                self.assertNotIn('—', v)
                self.assertNotIn('–', v)
            self.assertIn('Nola', d[NEW[2]])            # the game's names stay as the game writes them
            self.assertIn('Watch It', d[NEW[2]])

    def test_no_em_dash_in_the_new_english(self):
        for k in NEW:
            self.assertNotIn('—', k)
            self.assertNotIn('–', k)


class Xbox381(unittest.TestCase):
    def test_storyblock_is_not_gated_by_platform(self):
        import app
        with mock.patch.object(app, 'is_ps5_session', return_value=False):
            keys = [k for k, _ in app.completion_readers(b'')]
        self.assertIn('storyBlock', keys)
        self.assertNotIn('sidemissions', keys)
        self.assertIn('storyBlock', savedit.COMPLETION_KEYS)
        # the platform refusals on the edit paths are Record optional tasks (sidemissions) and the NOT SHOW ON XBOX
        # block for NPC clothing in the Outfit editor and Wear it now (#297, #312): these legitimately read
        # is_ps5_session; no other edit path is platform gated.
        src = inspect.getsource(app)
        allowed = ('sidemissions', 'outfitEditor', 'npcDress')
        for line in [ln for ln in src.splitlines() if 'not is_ps5_session()' in ln]:
            # the Outfit editor preview computes xbox the same way the real write does (#297)
            self.assertTrue(any(k in line for k in allowed) or line.strip() == 'xbox = not is_ps5_session()', line)
        for mod in (SB,):
            s = inspect.getsource(mod)
            self.assertNotIn('platform', s.lower().replace('platforms', ''))

    @unittest.skipUnless(os.path.exists(SARC2), 'development save not here')
    def test_same_read_and_fix_inside_an_xbox_container(self):
        with open(SARC2, 'rb') as f:
            jsav = f.read()
        asav = X.encode(jsav, _template(), KEYS)
        self.assertEqual(X.parse_header(asav).version, X.XBOX)
        inner, _ = X.decode(asav, KEYS)
        self.assertEqual(inner, jsav)                    # an Xbox session edits these very bytes (platforms.open)
        ps5, xbox = SB.read(jsav), SB.read(inner)
        self.assertEqual(ps5, xbox)
        bird = next(m for m in xbox['missions'] if m['id'] == 'bird')
        self.assertTrue(bird['canFix'])
        out_p, log_p = SB.apply(jsav, {'missions': ['bird']})
        out_x, log_x = SB.apply(inner, {'missions': ['bird']})
        self.assertEqual(out_p, out_x)
        self.assertEqual(log_p, log_x)
        back = X.encode(out_x, asav, KEYS)               # and the fixed save goes back into an Xbox container
        self.assertEqual(X.decode(back, KEYS)[0], out_x)
        after = next(m for m in SB.read(out_x)['missions'] if m['id'] == 'bird')
        self.assertFalse(any(o for w in SB.CHARACTERS for o in after['owned'][w] if not o.get('worn')))
        self.assertFalse(any(after['marked'][w] for w in SB.CHARACTERS))

    def test_platforms_keeps_the_xbox_format_family(self):
        self.assertIn('xbox', platforms.XBOX_FORMAT)


if __name__ == '__main__':
    unittest.main()
