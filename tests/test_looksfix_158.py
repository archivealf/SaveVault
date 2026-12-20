"""Character looks never fail the save because of the render cache (1.58.0, looksfix-158).

Discord (scooter50kubov, PS5, 1.57.0): Valentina or Mandy gave "save_looks_layout / cache / stage: patching" on a
fresh download too, while a money edit saved fine. 1.57.0 refused the whole edit when the character's render cache
($0xcabbe057) was missing, shorter than the game's 23 entries, held an entry it couldn't read, or was laid out so that
taking the look off again couldn't give it back byte for byte. Now the look, the worn record and the pointers are
written, the cache stays exactly as the game wrote it, and the log says why (the job's Show details). Synthetic saves
only (test_mandysave_157's game-shaped PlayerAppearance with each odd cache)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import featurelib as fl
import player as P
import savedit
import test_mandysave_157 as MS

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOOKS = (('lucia', 'mandy'), ('lucia', 'valentina'), ('lucia', 'andy'), ('lucia', 'nicole'), ('jason', 'drequan'))


def odd_caches():
    """(name, the cache entries as JSON, the reason the write gives)."""
    gap = MS.cache()
    gap[L.CACHE_A + 3] = MS.entry_json(0x33333333)              # a hole in the second zone (1.62.0: written, below)
    other_empty = MS.cache()
    other_empty[L.CACHE_A + 4] = {**json.loads(L.EMPTY_ENTRY), '$0xc4d75d79': 0}   # an empty entry the game wrote otherwise
    reordered = MS.cache()
    e = MS.entry_json(0x44444444)
    reordered[L.CACHE_A + 1] = {k: e[k] for k in reversed(list(e))}   # its kit not first: not the game's way
    # 1.62.0 (lucianpc, GitHub #442): a hole the game leaves no longer skips the entries (test_lucianpc_162)
    return (('empty', [], 'short'), ('short', MS.cache()[:20], 'short'), ('gap', gap, None),
            ('other empty', other_empty, 'layout'), ('reordered', reordered, 'entry'))


def entry(b, who):
    return MS.ent(b, who)


def without_cache(b, who):
    """The save with the character's render cache taken out of its entry (the game always writes one)."""
    s = fl.Save(b)
    d = json.loads(s.text(P.LOOKS))
    e = next(x for x in d[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY[who])
    del e[L.K_CACHE]
    s.set_text(P.LOOKS, json.dumps(d, separators=(',', ':'), ensure_ascii=False).encode())
    return s.build()


class OddCache(unittest.TestCase):
    def check(self, b, who, pid, why):
        r = L.read(b)
        out, log = L.apply(b, {'experimental': True, who: {'preset': pid}})
        self.assertEqual(log[0]['cacheSkipped'], why, (who, pid))
        self.assertFalse(log[0]['cache'])
        self.assertTrue(log[0]['worn'])
        self.assertIn(L.CACHE_SKIP[why], log[0]['note'])
        self.assertNotIn(chr(0x2014), log[0]['note'])
        self.assertEqual(entry(out, who).get(L.K_CACHE), entry(b, who).get(L.K_CACHE))     # as the game wrote it
        worn = [k for k, _ in L.PRESETS[(who, pid)]['worn'] if L._PRESET_KITS.get(k) in log[0]['parts']]
        self.assertTrue(set(worn) <= set(MS.kits(out, MS.WORN, who)), (who, pid))
        e = entry(out, who)
        self.assertEqual((e[L.K_ACTIVE]['$data'], e[L.K_LAST]['$data']), ('0x9d26590d', '0x9d26590d'))
        self.assertEqual(L.read(out)['characters'][who]['now'], pid)
        self.assertEqual(L.apply(out, {'experimental': True, who: {'preset': pid}}), (out, []))   # nothing more
        back, _ = L.apply(out, {'experimental': True, who: {'restore': r['characters'][who]['own']}})
        self.assertEqual(back, b, (who, pid))
        own, _ = L.apply(out, {'experimental': True, who: {'preset': 'own'}})
        self.assertEqual(L.read(own)['characters'][who]['now'], 'own')

    def test_odd_caches(self):
        for name, cache, why in odd_caches():
            for who, pid in LOOKS:
                with self.subTest(cache=name, look=pid):
                    b = MS.save(ptr=MS.SAVED, cache_entries=cache)   # Jason's entry gets the same cache
                    if why is None:                                  # written whole (test_lucianpc_162)
                        out, log = L.apply(b, {'experimental': True, who: {'preset': pid}})
                        self.assertTrue(log[0]['cache'])
                        self.assertNotIn('cacheSkipped', log[0])
                        continue
                    self.check(b, who, pid, why)

    def test_recipe_put_back_on_odd_caches(self):
        """1.60.0: Niko Bellic (a recipe, written whole) replaces any cache, and the kept copy's 'whole' holds the cache
        as the game wrote it, empty or not the game's way too: "Put back" gives the save back byte for byte (the copy's
        check refused an empty or reordered cache, so Put back failed there, Dre'Quan's own look too)."""
        for name, cache, _ in odd_caches():
            with self.subTest(cache=name):
                b = MS.save(ptr=MS.SAVED, cache_entries=cache)
                own = json.loads(json.dumps(L.read(b)['characters']['jason']['own']))   # as the page keeps it
                self.assertIn('cache', own['whole'])
                out, log = L.apply(b, {'experimental': True, 'jason': {'preset': 'hitman'}})
                self.assertTrue(log[0]['cache'])
                back, _ = L.apply(out, {'experimental': True, 'jason': {'restore': own}})
                self.assertEqual(back, b)

    def test_no_cache_at_all(self):
        for who, pid in LOOKS:
            with self.subTest(look=pid):
                self.check(without_cache(MS.save(ptr=MS.SAVED), who), who, pid, 'missing')

    def test_game_shaped_cache_still_written(self):
        """A cache laid out the game's way still gets the entries (nothing skipped, no note)."""
        b = MS.save()
        out, log = L.apply(b, {'experimental': True, 'lucia': {'preset': 'valentina'}})
        self.assertTrue(log[0]['cache'])
        self.assertNotIn('cacheSkipped', log[0])
        self.assertNotIn('note', log[0])

    def test_her_face_held_in_the_worn_record(self):
        """6 of the 137 game-written saves on hand hold Lucia's whole face in the outfit she wears. A look that isn't a
        working save's was refused there by the read-back (verify_failed: the same edit again moved its drawn pieces);
        now it goes in, again changes nothing, another look over it and the kept copy are exact."""
        b = MS.save(ptr=MS.SAVED, worn=tuple(MS.her_look()))
        r = L.read(b)
        for pid in ('andy', 'nicole', 's_f_x_aa_banktellermid_00', 'valentina'):
            with self.subTest(look=pid):
                out, log = L.apply(b, {'experimental': True, 'lucia': {'preset': pid}})
                self.assertEqual(L.apply(out, {'experimental': True, 'lucia': {'preset': pid}}), (out, []))
                for other in ('andy', 'nicole', 'mandy'):
                    o2, _ = L.apply(out, {'experimental': True, 'lucia': {'preset': other}})
                    self.assertEqual(L.read(o2)['characters']['lucia']['now'], other, (pid, other))
                    self.assertEqual(L.apply(o2, {'experimental': True, 'lucia': {'preset': other}}), (o2, []))
                    gone = {k for k, _ in L.PRESETS[('lucia', pid)]['worn']} - {k for k, _ in L.PRESETS[('lucia', pid)].get('outfit') or []} - {k for g in L.GROUPS for k, _ in L.PRESETS[('lucia', other)][g]}
                    self.assertFalse(gone & set(MS.kits(o2, MS.WORN)), (pid, other))
                back, _ = L.apply(out, {'experimental': True, 'lucia': {'restore': r['characters']['lucia']['own']}})
                self.assertEqual(back, b)
                own, _ = L.apply(out, {'experimental': True, 'lucia': {'preset': 'own'}})
                self.assertEqual(L.read(own)['characters']['lucia']['now'], 'own')

    def test_through_savedit_and_the_job_log(self):
        """Through the save's edit (as Save edits sends it), with the reason in the job's log lines."""
        b = MS.save(cache_entries=MS.cache()[:20])
        out, plog = savedit.apply(b, {'charLooks': {'experimental': True, 'lucia': {'preset': 'mandy'}}})
        x = next(x for x in plog if x.get('what') == 'charlooks')
        self.assertEqual(x['cacheSkipped'], 'short')
        app = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("if x.get('what') == 'charlooks' and x.get('note'):", app)
        self.assertIn("log_lines(str(x['note']))", app)          # 1.62.0 (lucianpc-162): the note in whole lines


if __name__ == '__main__':
    unittest.main()
