# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Body sliders keep the beard (1.60.0, slidebeard, GitHub #202, MartinXJason, PS5, Mac app 1.59.5: after a sliders edit
Jason's long beard was gone in the game while the barber still showed it; picking another beard and then his again
brought it back). charlooks.body_shape(): the slider kits go after the record's last body-shape kit, but never after the
first hair or facial hair kit the barber writes (GROOM_FIRST), as the barber's own re-pick leaves them:
- every kit that was there stays, byte for byte and in its order, the beard, its colour and shades, the hair, make-up
  and tattoos included; only the slider kits are new, and they come before every hair and beard kit;
- the layout that broke (the game's own build kit after the barber's beard, as in saves/SARC0005) gets the sliders
  before the beard, and a slider kit an earlier version put after it moves ahead with the next sliders edit;
- the same edit again changes nothing, taking the sliders out gives the record (and the file) back as it was;
- on game-written saves when they are on this machine: every look record of both characters, in and out."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import glob
import hashlib
import os
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import featurelib as fl
import test_bodysliders_1591 as T
import test_charlooks_157 as CL

B = L.BASE
# Jason's look record 3db5f65a in saves/SARC0005 (game-written), its last 11 kits: the sorted body and face, then what
# the barber appended (hair colour, the story beard 1f9f4954, a beard colour and its four shades), then the game's own
# build kit 01b58f25 (layer 1e047664), then the hairstyle
TAIL = ['bf43d9dd', 'c8c73da0', 'ddad5194', '09002d44', '1f9f4954', '922b201d', '4f935c6b', 'ef637836', '515bc092',
        '3821c17d', '01b58f25', '43376406']
HEAD = ['025f155a', '0a10293e', '1aa4451f', '1ffa54dc', '25789079', 'b9bab173']    # brows ... feet, hands


def record():
    return [(k, B) for k in HEAD + TAIL]


def groom(who, kits):
    return [i for i, (k, _) in enumerate(kits) if L._bkind(who, k) in L.GROOM_FIRST]


def sliders(kits):
    return [i for i, (k, _) in enumerate(kits) if k in L.SLIDER_KITS]


class Order(unittest.TestCase):
    def test_the_layout_that_broke(self):
        kits = record()
        self.assertEqual(L._bkind('jason', '1f9f4954'), 'beard')
        self.assertIn('01b58f25', L.SHAPE_LAYER)                         # the build kit comes after the beard
        self.assertLess(TAIL.index('1f9f4954'), TAIL.index('01b58f25'))
        p = T.pick(Muscle_back=0.6, Muscle_biceps=1.0, Weight_shoulder=0.5)
        new = L.body_shape('jason', kits, p)
        self.assertEqual([x for x in new if x[0] not in L.SLIDER_KITS], kits)      # nothing else moves or goes
        self.assertEqual({new[i][0] for i in sliders(new)}, set(p.values()))
        self.assertLess(max(sliders(new)), min(groom('jason', new)))             # before the hair colour and the beard
        self.assertEqual(new[max(sliders(new)) + 1][0], '09002d44')
        self.assertEqual(L.body_shape('jason', new, p), new)                     # the same edit again: nothing
        self.assertEqual(L.body_shape('jason', new, T.out_of(p)), kits)          # taken out: as it was

    def test_no_hair_after_the_body(self):
        """A record whose barber kits all come after its last body-shape kit: as before (right after that kit)."""
        kits = [(k, B) for k in HEAD + ['01b58f25', 'bf43d9dd', '09002d44', '1f9f4954', '43376406']]
        p = T.pick(Chest_volume=1.0)
        new = L.body_shape('jason', kits, p)
        self.assertEqual(new[len(HEAD) + 1][0], p[next(iter(p))])
        self.assertEqual([x for x in new if x[0] not in L.SLIDER_KITS], kits)

    def test_an_earlier_versions_write_heals(self):
        """1.59.x put the sliders after the beard there: the next sliders edit moves them ahead of it."""
        kits = record()
        old = T.pick(Muscle_back=0.6, Weight_neck=0.4)
        at = len(HEAD) + TAIL.index('01b58f25') + 1                              # after the build kit, as 1.59.x
        broken = kits[:at] + [(k, B) for _, k in sorted(old.items())] + kits[at:]
        self.assertGreater(max(sliders(broken)), min(groom('jason', broken)))
        p = T.pick(Muscle_biceps=1.0)
        new = L.body_shape('jason', broken, p)
        self.assertLess(max(sliders(new)), min(groom('jason', new)))
        self.assertEqual({new[i][0] for i in sliders(new)}, set(old.values()) | set(p.values()))
        self.assertEqual([x for x in new if x[0] not in L.SLIDER_KITS], kits)
        self.assertEqual(L.body_shape('jason', new, p), new)

    def test_lucia_hair(self):
        """Lucia's hairstyle and hair colour stay after the sliders too."""
        style = next(k for k in ('%08x' % h for h in L.BB.ALL_STYLES) if L._bkind('lucia', k) == 'style')
        kits = [(k, B) for k in HEAD] + [(style, B), ('01b58f25', B)]
        new = L.body_shape('lucia', kits, T.pick(Weight_butt=0.8))
        self.assertLess(max(sliders(new)), min(groom('lucia', new)))
        self.assertEqual([x for x in new if x[0] not in L.SLIDER_KITS], kits)


def real_saves():
    roots = [CL.DEV + 'saves', CL.DEV + 'research']
    seen = set()
    for p in sorted(x for r in roots for x in glob.glob(r + '/**/*', recursive=True)):
        if not os.path.isfile(p) or p.endswith(('.zip', '.rar', '.download')) or os.path.getsize(p) < 100000:
            continue
        with open(p, 'rb') as fh:
            b = fh.read()
        h = hashlib.sha1(b).digest()
        if h not in seen:
            seen.add(h)
            yield p, b


class RealSaves(unittest.TestCase):
    def test_every_look_record(self):
        """Game-written saves (when on this machine): after a sliders-only edit every look record holds exactly the
        kits it held (the beard's byte for byte) plus the slider kits, none after a hair or beard kit; the drawn
        outfit, the cache and the rest of the save don't change; taking them out gives the file back."""
        p = T.pick(Chest_volume=0.7, Weight_belly=-1.0, Muscle_back=0.6, Weight_neck=0.3)
        seen = beard = 0
        for path, b in real_saves():
            try:
                r = L.read(b)
            except Exception:
                continue
            for who in L.WHO:
                c = r['characters'][who]
                if c['problem']:
                    continue
                t = fl.Save(b).text(L.LOOKS)
                if any(k in L.SLIDER_KITS for _, _, ks in L.records(t, who) for k, _ in ks or []):
                    continue                              # a save with body kits written already (community saves)
                out, _ = CL.go(b, who, shape=p)
                T.others_same(self, b, out)
                t2 = fl.Save(out).text(L.LOOKS)
                for (s, _, k1), (_, _, k2) in zip(L.records(t, who), L.records(t2, who)):
                    self.assertEqual([x for x in k2 if x[0] not in L.SLIDER_KITS], k1, (path, who, s))
                    g = groom(who, k2)
                    if g and sliders(k2):
                        self.assertLess(max(sliders(k2)), min(g), (path, who, '%08x' % s))
                    beard += any(L._bkind(who, k) == 'beard' for k, _ in k1)
                st, st2 = L.worn_state(t, who), L.worn_state(t2, who)
                self.assertEqual((st['kits'] or [0, 0])[1], (st2['kits'] or [0, 0])[1])
                self.assertEqual((st['cache'] or [0, 0])[1], (st2['cache'] or [0, 0])[1])
                back, _ = CL.go(out, who, shape=T.out_of(p), size=len(b))
                self.assertEqual(back, b, (path, who))
                seen += 1
        if not seen:
            self.skipTest('no game-written saves on this machine')
        self.assertGreater(beard, 0)


if __name__ == '__main__':
    unittest.main()
