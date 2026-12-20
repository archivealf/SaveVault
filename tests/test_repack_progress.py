"""1.52.0: a running Re-pack from "Check my saves for cloud problems" keeps the page on the Send back step, where that
check and its job box are; before, flowView sent any running job it didn't know to the Edit step, so the progress showed
nowhere. Static checks on ui/app.js, and flowView's job routing run in node when node is there."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')


def routing():
    """flowView's {job kind: step} table for a running job, as written in ui/app.js."""
    # retrydec-161: a redecrypt job (Open a save on this computer) stays on its own step, so the line also says so
    m = re.search(r"if \(job\.status === 'running'(?: && job\.kind !== 'redecrypt')?\) return (\{[^}]*\})\[job\.kind\] \|\| '(\w+)';", JS)
    return m


class RepackProgress(unittest.TestCase):
    def test_a_running_repack_routes_to_the_send_step(self):
        m = routing()
        self.assertIsNotNone(m)
        table = dict(re.findall(r"(\w+): '(\w+)'", m.group(1)))
        self.assertEqual(table.get('repack'), 'send')
        self.assertEqual(m.group(2), 'edit')

    def test_the_send_step_holds_the_check_with_the_repack_job_box(self):
        send = JS[JS.index('function viewSend()'):JS.index('const stallSlot')]
        self.assertIn('${CLOUD_HOST}', send)
        draw = JS[JS.index('function cloudDraw()'):JS.index('const CLOUD_HOST')]
        self.assertIn("jobBox('repack')", draw)
        fix = JS[JS.index('function cloudFix()'):JS.index('function viewSend()')]
        self.assertIn("S.manualView = 'send'", fix)
        self.assertNotIn("jobBox('repack')", JS[JS.index('function viewEdit()'):JS.index('function viewEdit()') + 20000])

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_flowview_in_node(self):
        m = routing()
        src = 'const t = %s; const f = k => t[k] || %s; console.log(JSON.stringify([f("repack"), f("patch"), f("upload"), f("x")]));' % (
            m.group(1), json.dumps(m.group(2)))
        out = nodescript.run(['node', '-e', src], capture_output=True, text=True, timeout=30).stdout
        self.assertEqual(json.loads(out), ['send', 'edit', 'send', 'edit'])


if __name__ == '__main__':
    unittest.main()
