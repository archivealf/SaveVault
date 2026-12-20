# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's QA harness itself (lane I): the budget judge (tools/w3bench.mjs), the static checks, the picture
diff and the reports of tests/ui/wardrobe3d/run.py. No browser and no engine here: run.py drives those."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BENCH = ROOT / 'tools/w3bench.mjs'


def load_run():
    spec = importlib.util.spec_from_file_location('wdx_qa_run', HERE / 'run.py')
    m = importlib.util.module_from_spec(spec)
    sys.modules['wdx_qa_run'] = m
    spec.loader.exec_module(m)
    return m


R = load_run()


def bench(metrics, *extra):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(metrics, f)
    try:
        r = subprocess.run(['node', str(BENCH), '--root', str(ROOT), '--metrics', f.name, *extra], capture_output=True,
                           text=True, timeout=60)
    finally:
        Path(f.name).unlink()
    return r


class W3Bench(unittest.TestCase):
    def test_syntax(self):
        for f in (BENCH, HERE / 'probe.js'):
            r = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_budgets_come_from_index(self):
        r = subprocess.run(['node', str(BENCH), '--root', str(ROOT), '--budgets'], capture_output=True, text=True, timeout=60)
        b = json.loads(r.stdout)
        self.assertEqual(b['drawCalls'], 150)
        self.assertEqual(b['frameMs']['phone'], 33)
        self.assertEqual(b['domTiles'], 60)

    def test_judge(self):
        r = bench([
            {'view': 'desktop', 'name': 'draws ok', 'value': 120, 'budget': 'drawCalls', 'kind': 'hard'},
            {'view': 'desktop', 'name': 'draws over', 'value': 151, 'budget': 'drawCalls', 'kind': 'hard'},
            {'view': 'phone', 'name': 'frame over', 'value': 40, 'budget': 'frameMs.phone', 'kind': 'timing', 'unit': 'ms'},
            {'view': 'phone', 'name': 'idle', 'value': 3, 'budget': None, 'kind': 'zero'},
            {'view': 'phone', 'name': 'heap', 'value': 3, 'budget': None, 'kind': 'info'},
            {'view': 'phone', 'name': 'unknown', 'value': 3, 'budget': 'nope.x', 'kind': 'hard'},
            {'view': 'desktop', 'name': 'gpu', 'value': 100 << 20, 'budget': 'gpuBytes.web', 'kind': 'hard', 'unit': 'B'},
        ])
        self.assertEqual(r.returncode, 1)                 # one FAIL at least
        got = {m['name']: m['status'] for m in json.loads(r.stdout)}
        self.assertEqual(got, {'draws ok': 'PASS', 'draws over': 'FAIL', 'frame over': 'WARN', 'idle': 'FAIL',
                               'heap': 'INFO', 'unknown': 'WARN', 'gpu': 'PASS'})

    def test_table(self):
        r = bench([{'view': 'desktop', 'name': 'tiles', 'value': 40, 'budget': 'domTiles', 'kind': 'hard'}], '--table')
        self.assertEqual(r.returncode, 0)
        self.assertIn('PASS', r.stdout)
        self.assertIn('40 of 60', r.stdout)


class Static(unittest.TestCase):
    def tree(self, files):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(d, ignore_errors=True))
        for name, text in files.items():
            p = d / 'ui/wardrobe' / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, 'utf-8')
        return d

    def run_static(self, files):
        d = self.tree(files)
        res = R.Results()
        R.check_static(res, {'label': 'main', 'kind': 'tree', 'path': str(d), 'commit': '', 'dirty': 0}, d)
        return {i['name']: i for i in res.items}

    def test_clean_module(self):
        got = self.run_static({
            'viewer.js': "export const NAME = 'viewer';\nexport const LANE = 'A';\n// eval( in a comment is fine\n"
                         "export function create() { return {dispose() {}}; }\n",
            'viewer.css': '.wdx .wdx-view { margin-inline-start: 4px; }\n@media (max-width: 600px) { .wdx-view { inset-inline: 0; } }\n',
        })
        for name, i in got.items():
            if i['status'] not in ('PASS', 'INFO', 'SKIP'):
                self.fail('%s: %s %s' % (name, i['status'], i['detail']))

    def test_finds_problems(self):
        got = self.run_static({
            'browse.js': "export const NAME = 'browse';\nexport const LANE = 'D';\nexport function create() {\n"
                         "  const w = new Worker('x.js'); return {x: eval('1'), html: '<b data-act=\"x\">'};\n}\n",
            'looks.js': "import x from './browse.js';\nexport const NAME = 'looks';\n",
            'browse.css': '.wdx .wdx-tile { margin-left: 4px; text-align: right; }\n.tile { color: red; }\n',
            'share.js': "export const NAME = 'share'; export const LANE = 'G'; export function create() { return {t: 'a \u2014 b'}; }\n",
        })
        js = got['CSP-safe JS (no eval, Function, workers, WebAssembly, static import, data-act)']
        self.assertEqual(js['status'], 'FAIL')
        for what in ('eval(', 'a Web Worker', 'a static import', 'data-act'):
            self.assertIn(what, js['detail'])
        self.assertEqual(got['CSS selectors start with .wdx']['status'], 'FAIL')
        self.assertIn('.tile', got['CSS selectors start with .wdx']['detail'])
        phys = got['logical CSS properties (RTL)']
        self.assertEqual(phys['status'], 'WARN')
        self.assertIn('margin-left', phys['detail'])
        self.assertIn('text-align', phys['detail'])
        self.assertEqual(got['no em dash (wardrobe files, added translations)']['status'], 'FAIL')
        self.assertEqual(got['modules load in Node, no DOM']['status'], 'FAIL')     # looks.js imports a sibling

    def test_clean_room_list_names_nothing(self):
        for h in R.CLEAN_ROOM:
            self.assertRegex(h, r'^[0-9a-f]{64}$')


class Pictures(unittest.TestCase):
    def test_diff(self):
        from PIL import Image
        d = Path(tempfile.mkdtemp())
        a, b, c = d / 'a.png', d / 'b.png', d / 'c.png'
        Image.new('RGB', (100, 100), (10, 10, 10)).save(a)
        Image.new('RGB', (100, 100), (10, 10, 10)).save(b)
        im = Image.new('RGB', (100, 100), (10, 10, 10))
        for x in range(50):
            for y in range(10):
                im.putpixel((x, y), (200, 200, 200))
        im.save(c)
        self.assertEqual(R.img_diff(a, b), 0.0)
        self.assertAlmostEqual(R.img_diff(a, c), 0.05)
        res = R.Results()
        R.distinct(res, 'desktop', 'presets', {'one': a, 'two': b, 'three': c})
        self.assertEqual(res.items[0]['status'], 'FAIL')
        self.assertIn('one = two', res.items[0]['detail'])


class Reports(unittest.TestCase):
    def test_report_and_status(self):
        d = Path(tempfile.mkdtemp())
        res = R.Results()
        res.add('csp', 'desktop', 'no CSP violations', 'PASS', 'none')
        res.add('perf', 'desktop', 'draw calls per frame (max)', 'FAIL', '151 of 150', value=151)
        s = {'lane': 'main', 'source': 'main', 'commit': 'abc12345', 'dirty': 0, 'when': '2026-12-10 04:00 UTC',
             'seconds': 1, 'views': ['desktop'], 'checks': ['csp'], 'items': res.items, 'metrics': []}
        md = R.report_md(s)
        self.assertLess(md.index('FAIL'), md.index('PASS'))      # failures first
        (d / 'main').mkdir()
        (d / 'main/results.json').write_text(json.dumps(s))
        st = R.status_md(d, d / 'status.md').read_text()
        self.assertIn('| main | abc12345 |', st)
        self.assertIn('csp:PASS', st)
        self.assertIn('perf:FAIL', st)
        self.assertNotIn('\u2014', st)


if __name__ == '__main__':
    unittest.main()
