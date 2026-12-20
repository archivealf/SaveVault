"""levels: setting strength also writes the physique record's $0x98a91935, strength progress in quarter levels
(the level is floor(value / 4) in every game-written record), as 4 x the level, the start of it."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import unittest

import synth
import featurelib as fl
import levels as L

ST = 'story000'


def save(strength=(0, 0), progress=(0, 0), cardio=(0, 0)):
    recs = {}
    for i, who in enumerate(('lucia', 'jason')):
        recs[L.RECORD[who]] = {L.LEVEL['muscle']: strength[i], L.POINTS['muscle']: 0, L.LEVEL['cardio']: cardio[i],
                               L.POINTS['cardio']: 7, L.LEVEL['focus']: 0, L.POINTS['focus']: 0,
                               L.PROGRESS: progress[i], '$0x00000001': 1.5}
    phys = json.dumps({'$0x24d043f2': {fl.key(L.SEC): {'$0x45a134ec': recs}}}, separators=(',', ':')).encode()
    rows = []
    for i, who in enumerate(('lucia', 'jason')):
        o = L.OWNER[who]
        for a, v in (('muscle', strength[i]), ('cardio', cardio[i]), ('focus', 0)):
            rows += [('int32', 'currentlevel', a, o, v), ('int32', 'numlevelups', a, o, v), ('int32', 'numleveldowns', a, o, 0)]
    return synth.container([(L.SEC, phys), (fl.STATS, synth.stats_section(rows))])


def strength(b, who):
    _, ph, _ = L._load(b)
    return ph[who]['muscle']['level'][1], ph[who]['muscle']['progress'][1]


class StrengthProgress(unittest.TestCase):
    def test_written_as_the_start_of_the_level(self):
        for v in range(5):
            out, log = L.apply(save(), {'lucia': {'muscle': v}})
            self.assertEqual(strength(out, 'lucia'), (v, 4 * v))
            self.assertEqual(strength(out, 'jason'), (0, 0))
            self.assertTrue(L.read(out)['characters'][0]['levels']['muscle']['progressConsistent'])

    def test_only_the_tokens_change(self):
        b = save()
        out, _ = L.apply(b, {'lucia': {'muscle': 3}})
        t0, t1 = synth.sections(b)[L.SEC], synth.sections(out)[L.SEC]
        self.assertEqual(t1, t0.replace(b'"%s":0,' % L.LEVEL['muscle'].encode(), b'"%s":3,' % L.LEVEL['muscle'].encode(), 1)
                         .replace(b'"%s":0,' % L.PROGRESS.encode(), b'"%s":12,' % L.PROGRESS.encode(), 1))

    def test_progress_inside_the_level_is_kept(self):
        b = save(progress=(1, 0))                          # level 0 with a quarter of progress, as a game save had
        out, log = L.apply(b, {'lucia': {'muscle': 0}})
        self.assertEqual((out, log), (b, []))

    def test_an_older_edit_is_repaired(self):
        b = save(strength=(4, 0), progress=(0, 0))         # strength 4 with 0, as Save Garage 1.36 left it
        self.assertFalse(L.read(b)['characters'][0]['levels']['muscle']['progressConsistent'])
        out, log = L.apply(b, {'lucia': {'muscle': 4}})
        self.assertEqual(strength(out, 'lucia'), (4, 16))
        self.assertEqual(len(log), 1)
        self.assertEqual(L.apply(out, {'lucia': {'muscle': 4}}), (out, []))

    def test_cardio_alone_leaves_progress(self):
        out, _ = L.apply(save(progress=(5, 0), strength=(1, 0)), {'lucia': {'cardio': 3}})
        self.assertEqual(strength(out, 'lucia'), (1, 5))


if __name__ == '__main__':
    unittest.main()
