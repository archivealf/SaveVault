"""The unsaved-edits bar with a time-of-day edit must not throw when the save's world readout has no clock (cpt.wool,
1.59.5 macOS: save_unexpected from renderPendingBar, app.js:27201:86 = now.clock.hour on a world without a clock)."""
import os
import re
import unittest

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ui', 'app.js')


class ClockBar(unittest.TestCase):
    def test_time_of_day_row_guards_the_clock(self):
        src = open(APP, encoding='utf-8').read()
        row = re.search(r"\{label: 'Time of day', value: ([^`]*)`", src)
        self.assertIsNotNone(row)
        self.assertEqual(row.group(1).strip(), 'now?.clock ?')

    def test_no_unguarded_clock_reads_in_the_bar(self):
        src = open(APP, encoding='utf-8').read()
        self.assertNotIn("value: now ? `${two(now.clock.hour)}", src)


if __name__ == '__main__':
    unittest.main()
