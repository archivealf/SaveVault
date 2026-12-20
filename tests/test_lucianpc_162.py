"""Lucia's NPC looks written without the game's drawing data (1.62.0, lucianpc-162; GitHub #442 Unlucky1300 and #427
TBradshaww, both Xbox on 1.61.0): every Lucia NPC look, Valentina and Mandy too, gave "written without the game's
drawing data" (charlooks 'cacheSkipped' 'layout'), on a fresh manual save too, and only her skin, hair colour, body
and tattoos changed; Jason's looks on the same saves were written whole, and putting her own look back didn't help.

A first write (no look entry in the render cache) was written only when taking the look off again gives the cache
back byte for byte, and the way back closes the holes of the second zone (entries 12-21) and past entry 22. The game
empties an entry where it is when a piece goes (the holes of entries 0-11 in the game-written saves), and Lucia nearly
always has entries of her own in that zone (her caps), behind a look's entries, where Jason's is empty. One emptied
entry there gave 'layout' on every write after. Now the way back may also give the game's entries back with the holes
closed (charlooks.closed(); module docstring HOLES IN THE RENDER CACHE).

TBradshaww found no "because ..." line under Show details: a finished Save edits job showed the short note but not
the job's log, so the reason never showed (PS5 and Xbox alike). It shows under the note now, and a long note is logged
in whole lines (app.log_lines) instead of being cut at 300 characters.

Synthetic saves (test_mandysave_157's game-shaped PlayerAppearance) and, where they are on this machine, the clean
game-written saves earlier work used (read only)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import unittest
from unittest.mock import patch

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import featurelib as fl
import player as P
import test_mandysave_157 as MS

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEV = pathlib.Path('/home/helm/projects/gta-6-save/saves')
CLEAN = [DEV / n for n in ('SARC0000', 'SARC0000 (2)', 'SARC0001', 'SARC0005', 'SARC0009')]
HOLED = [DEV / n for n in ('SARC0000', 'SARC0000 (2)', 'SARC0001')]     # Lucia has entries of her own in zone 2
CAP = 0x55555555                                                         # one of hers, behind a hole


def go(b, who, **c):
    return L.apply(b, {'experimental': True, who: c})


def cache(b, who='lucia'):
    """The character's render cache entries, as bytes."""
    return L.worn_state(fl.Save(b).text(L.LOOKS), who)['cache'][1]


def holed():
    """A game-shaped cache with a hole in the second zone: her cap first, an emptied entry, another entry of hers."""
    c = MS.cache()
    c[L.CACHE_A + 2] = MS.entry_json(CAP)
    return c


def emptied(b, who):
    """The save as the game writes it back when the pieces of a look leave: each look entry emptied where it is (as the
    holes in entries 0-11 of the game-written saves show it); everything else as it was."""
    s = fl.Save(b)
    t = s.text(L.LOOKS)
    span, ent = L.worn_state(t, who)['cache']
    new = [L.EMPTY_ENTRY if L._kitid(e) in L.ALL_CACHE else e for e in ent]
    s.set_text(L.LOOKS, t[:span[0]] + b'[' + b','.join(new) + b']' + t[span[1]:])
    return s.build()


def theirs(entries):
    """The cache's entries that aren't empty and no look holds, in their order."""
    return [e for e in entries if L._kitid(e) != '00000000' and L._kitid(e) not in L.ALL_CACHE]


class Closed(unittest.TestCase):
    def test_canonical_cache_is_itself(self):
        """A cache laid out the way the game-written saves are: closed() gives it back as it is."""
        c = [json.dumps(x, separators=(',', ':')).encode() for x in MS.cache()]
        self.assertEqual(L.closed(c), c)

    def test_holes_closed(self):
        """The holes of the second zone close up; entries 0-11 and 22 stay; every other entry is kept in its order."""
        c = [json.dumps(x, separators=(',', ':')).encode() for x in holed()]
        got = L.closed(c)
        self.assertEqual(len(got), len(c))
        self.assertEqual(got[:L.CACHE_A], c[:L.CACHE_A])
        self.assertEqual(got[L.CACHE_A + L.CACHE_B], c[L.CACHE_A + L.CACHE_B])
        self.assertEqual(theirs(got), theirs(c))
        self.assertEqual([L._kitid(e) for e in got[L.CACHE_A:L.CACHE_A + 3]], ['%08x' % MS.HAT, '%08x' % CAP, '00000000'])

    def test_empties_past_entry_22_dropped(self):
        c = [json.dumps(x, separators=(',', ':')).encode() for x in MS.cache()]
        c += [L.EMPTY_ENTRY, json.dumps(MS.entry_json(CAP), separators=(',', ':')).encode(), L.EMPTY_ENTRY]
        got = L.closed(c)
        self.assertEqual(theirs(got), theirs(c))
        self.assertEqual(len(got), L.CACHE_N)              # the cap fills the zone's first free entry

    def test_not_for_other_caches(self):
        """None for an empty entry written otherwise than the game's, a short cache, or a cache with a look's entries."""
        odd = MS.cache()
        odd[L.CACHE_A + 4] = {**json.loads(L.EMPTY_ENTRY), '$0xc4d75d79': 0}
        enc = lambda xs: [json.dumps(x, separators=(',', ':')).encode() for x in xs]     # noqa: E731
        self.assertIsNone(L.closed(enc(odd)))
        self.assertIsNone(L.closed(enc(MS.cache())[:20]))
        look = enc(MS.cache())
        look[L.CACHE_A + 1] = L.CW_CACHE[next(iter(L.CW_CACHE))]
        self.assertIsNone(L.closed(look))


class HoledCache(unittest.TestCase):
    """The synthetic save with a hole in the second zone (Lucia's and Jason's entries both get it)."""
    def test_lucia_looks_written_whole(self):
        for pid in ('valentina', 'mandy', 'vicki'):
            for parts in (['face', 'hair'], ['face', 'hair', 'body'], ['hair', 'body'], ['face']):
                with self.subTest(look=pid, parts=parts):
                    b = MS.save(ptr=MS.SAVED, cache_entries=holed())
                    before = cache(b)
                    out, log = go(b, 'lucia', preset=pid, parts=parts)
                    self.assertNotIn('cacheSkipped', log[0])
                    self.assertNotIn('note', log[0])
                    self.assertTrue(log[0]['cache'])
                    after = cache(out)
                    self.assertEqual(theirs(after), theirs(before))      # her cap and her other entry stay, in order
                    self.assertEqual(after[:L.CACHE_A], before[:L.CACHE_A])
                    self.assertFalse(L.read(out)['characters']['lucia'].get('cacheMissing'))
                    self.assertEqual(go(out, 'lucia', preset=pid, parts=parts), (out, []))   # the same edit again

    def test_jason_the_same(self):
        b = MS.save(ptr=MS.SAVED, cache_entries=holed())
        out, log = go(b, 'jason', preset='drequan')
        self.assertNotIn('cacheSkipped', log[0])
        self.assertTrue(log[0]['cache'])

    def test_put_back_closes_the_holes(self):
        """Put back with the kept copy: the save as it was, its cache with the holes closed (the same entries)."""
        b = MS.save(ptr=MS.SAVED, cache_entries=holed())
        own = json.loads(json.dumps(L.read(b)['characters']['lucia']['own']))      # as the page keeps it
        out, _ = go(b, 'lucia', preset='valentina')
        back, log = go(out, 'lucia', restore=own)
        self.assertNotIn('cacheSkipped', log[0])
        self.assertEqual(cache(back), L.closed(cache(b)))
        self.assertEqual(L.read(back)['characters']['lucia']['now'], 'own')
        s0, s1 = fl.Save(b), fl.Save(back)
        d0, d1 = json.loads(s0.text(P.LOOKS)), json.loads(s1.text(P.LOOKS))
        e0, e1 = (next(x for x in d[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY['lucia'])
                  for d in (d0, d1))
        e0.pop(L.K_CACHE), e1.pop(L.K_CACHE)
        self.assertEqual(d0, d1)                                 # everything else as the game wrote it
        own2, _ = go(out, 'lucia', preset='own')
        self.assertEqual(L.read(own2)['characters']['lucia']['now'], 'own')

    def test_other_odd_caches_still_skipped(self):
        """An empty entry the game wrote otherwise still has no exact way back: the look goes in without its entries."""
        odd = holed()
        odd[L.CACHE_A + 4] = {**json.loads(L.EMPTY_ENTRY), '$0xc4d75d79': 0}
        b = MS.save(ptr=MS.SAVED, cache_entries=odd)
        out, log = go(b, 'lucia', preset='valentina')
        self.assertEqual(log[0]['cacheSkipped'], 'layout')
        self.assertEqual(cache(out), cache(b))


@unittest.skipUnless(all(p.exists() for p in CLEAN), 'the clean game-written saves are not on this machine')
class RealSaves(unittest.TestCase):
    def test_clean_saves_unchanged(self):
        """Every clean save on hand is laid out the game's way already: closed() changes none of their caches, so a
        look's write there is what it was."""
        for p in CLEAN:
            b = p.read_bytes()
            for who in L.WHO:
                c = cache(b, who)
                with self.subTest(save=p.name, who=who):
                    self.assertEqual(L.closed(c), c)

    def test_look_after_the_game_emptied_one(self):
        """#442 and #427: a look written, its entries emptied where they are (the game writing the save back), then
        Valentina or Mandy: written whole for Lucia as for Jason (1.61.0: 'layout' for her on all three saves), and
        after Put back ('own', which leaves such a cache as it is) too."""
        for p in HOLED:
            b0 = p.read_bytes()
            for who, first, then in (('lucia', 'debora', 'valentina'), ('lucia', 'valentina', 'mandy'),
                                     ('jason', 'abe_gonzales', 'alex')):
                with self.subTest(save=p.name, look=then):
                    b1, log = go(b0, who, preset=first, parts=['hair'])
                    self.assertTrue(log[0]['cache'])
                    b2 = emptied(b1, who)
                    if who == 'lucia':                           # her entries behind the emptied one: a hole
                        self.assertNotEqual(L.closed(cache(b2, who)), cache(b2, who))
                    for b in (b2, go(b2, who, preset='own', parts=['face', 'hair', 'body'])[0]):
                        out, log = go(b, who, preset=then, parts=['face', 'hair', 'body'])
                        self.assertNotIn('cacheSkipped', log[0])
                        self.assertTrue(log[0]['cache'])
                        self.assertEqual(theirs(cache(out, who)), theirs(cache(b, who)))
                        self.assertEqual(L.read(out)['characters'][who]['now'], then)
                        self.assertFalse(L.read(out)['characters'][who].get('cacheMissing'))


class ShowDetails(unittest.TestCase):
    def test_finished_job_shows_its_log_under_the_note(self):
        """The finished Save edits job: the CL_SKIP note, then Show details with the job's log (the "because" line)."""
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        m = re.search(r"\} else if \(job\.status === 'done'\) \{(.*?)\n        \}", app, re.S)
        self.assertTrue(m)
        self.assertIn('clSkipNote(', m.group(1))
        self.assertIn("skipNote.includes('cl-skip') ? logBlock(job)", m.group(1))

    def test_long_note_logged_whole(self):
        import app
        label = 'Shopkeeper Convenience Store Franchise (F) look (Lucia)'        # the longest look name
        note = ('%s: the look was written without its render-cache entries, because %s. The game may not draw it until it '
                'adds them itself.' % (label, L.CACHE_SKIP['layout']))
        self.assertGreater(len(note), 300)
        lines = []
        with patch.object(app, 'log', lines.append):
            app.log_lines(note)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(len(x) <= 300 for x in lines))
        self.assertEqual(' '.join(lines), note)
        self.assertIn('because ' + L.CACHE_SKIP['layout'], ' '.join(lines))
        lines.clear()
        with patch.object(app, 'log', lines.append):
            app.log_lines('short line')
        self.assertEqual(lines, ['short line'])

    def test_patch_logs_the_reason(self):
        """Save edits (app.patch_prepare, an Xbox download's save among them) puts the look's note in the job log."""
        src = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        body = src[src.index('def patch_prepare('):src.index('def date_edited(')]
        self.assertIn("x.get('what') == 'charlooks' and x.get('note')", body)
        self.assertIn("log_lines(str(x['note']))", body)
        self.assertLess(body.index("log_lines(str(x['note']))"), body.index("if STATE.get('localEdit')"))


if __name__ == '__main__':
    unittest.main()
