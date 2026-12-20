"""The 100% checklist's OPTIONAL TASKS line (pull request #38; research_scratch/megasave/notes/completion-checklist.md
1b.14): checklist.percent_for works the percentage out as the game does, 0.99 a task in three float32 steps, the same
as tasks.percent_for, and nothing rounds it up to 100."""
import pathlib
import struct
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts the engine on the path)
import checklist
import featurelib as fl
import tasks


def bits(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


class OptionalTasks(unittest.TestCase):
    def test_the_values_the_game_wrote(self):
        # the stored figure of game-written saves: A3's 58 tasks is the one float32(58 * 0.99) gets wrong
        for n, stored in ((22, 21.780001), (56, 55.440002), (58, 57.419998), (75, 74.25), (91, 90.090004), (94, 93.059998)):
            self.assertEqual(bits(checklist.percent_for('optionaltasks', n)), bits(stored), n)
        self.assertNotEqual(bits(fl.f32(58 * fl.f32(0.99))), bits(57.419998))

    def test_the_same_as_the_tasks_line(self):
        for n in range(0, 400):
            self.assertEqual(checklist.percent_for('optionaltasks', n), tasks.percent_for(n), n)

    def test_a_hundred_needs_102(self):
        self.assertEqual(checklist.percent_for('optionaltasks', 100), 99.0)
        self.assertEqual(bits(checklist.percent_for('optionaltasks', 101)), bits(99.99))     # not rounded up to 100
        self.assertEqual(checklist.percent_for('optionaltasks', 102), 100.0)
        self.assertEqual(checklist.percent_for('optionaltasks', 205), 100.0)

    def test_other_lines_as_before(self):
        self.assertEqual(checklist.percent_for('challenges', 13), fl.pct32(13, 70))


if __name__ == '__main__':
    unittest.main()
