# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.61.0 (GitHub #380): a save waiting 460 minutes in the decrypt line showed "Usually a few minutes. Keep this page
open." next to the wait. A job waiting in a line (GarlicSaves' queue, the backup service's line, the key gate) or
running past 10 minutes no longer promises a few minutes; a short job still does."""
import json
import re
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import nodescript  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')


def waits_fn():
    m = re.search(r'const jobWaitsInLine = (job => [^\n]+);', JS)
    assert m, 'jobWaitsInLine is in ui/app.js'
    return m.group(1)


@unittest.skipUnless(shutil.which('node'), 'needs node')
class FewMinutes(unittest.TestCase):
    def judge(self, jobs):
        script = 'const f = %s;\nconsole.log(JSON.stringify(%s.map(f)));' % (waits_fn(), json.dumps(jobs))
        out = nodescript.run([shutil.which('node'), '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_a_job_in_a_line_or_long_running_doesnt_promise_minutes(self):
        jobs = [
            {'kind': 'download', 'elapsed': 30},                                    # a short download: still says it
            {'kind': 'download', 'elapsed': 27600, 'line': {'state': 'waiting'}},   # #380: 460 minutes in the line
            {'kind': 'upload', 'elapsed': 40, 'queue': {'position': 12}},          # GarlicSaves' queue
            {'kind': 'download', 'elapsed': 20, 'stage': 'key_gate'},              # the key gate
            {'kind': 'upload', 'elapsed': 900},                                     # past 10 minutes
        ]
        self.assertEqual(self.judge(jobs), [False, True, True, True, True])

    def test_the_job_box_uses_it(self):
        self.assertIn("JOB_TIME[job.kind] && !noFiles && !jobWaitsInLine(job) ? st3Time(JOB_TIME[job.kind]) : ''", JS)


if __name__ == '__main__':
    unittest.main()
