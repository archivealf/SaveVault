# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.53.0 speed work: every faster path gives what the slower one gave. money.RowBatch writes the bytes _parent_index
and _add_row write one row at a time; featurelib's scanner finds the spans the byte loop found; TextMemo answers as
the function does; a section that parsed isn't parsed again but a broken one still fails; a cached read being built is
built once; the page's estimate of a save's time left comes from this computer's recent saves only, and its words are
in every language. Synthetic data only."""
import json
import pathlib
import random
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor'), str(pathlib.Path(__file__).resolve().parent)]
import featurelib as fl  # noqa: E402
import money as M  # noqa: E402

LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')


def col(kind, vals):
    return {'$content': kind, '$data': list(vals)}


def inventory_text(n_inv=2, rows=6):
    """A section text with n_inv inventories, each a main list of rows, Items, ParentGuids and the four other lists."""
    invs = []
    for k in range(n_inv):
        base = 1000 * (k + 1)
        guids = [base + i for i in range(rows)]
        inv = {M.K_MAIN: {M.K_GUID: col('int64_array', guids), M.K_PARENT: col('int_array', [0] * rows),
                          M.K_ITEM: col('int_array', [7] * rows), M.K_SLOT: col('int_array', [9] * rows),
                          M.K_QTY: col('int64_array', [1] * rows), M.K_FLAG: [False] * rows}}
        for j, key in enumerate(M.K_SUBLISTS):
            inv[key] = {M.K_GUID: col('int64_array', [base + 500 + j])}
        inv[M.K_ITEMS] = col('int_array', [(i << 4) | 1 for i in range(rows)])
        inv[M.K_PARENTS] = col('int64_array', [guids[0]])
        invs.append(inv)
    return json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': invs}}}, separators=(',', ':')).encode()


class RowBatchSameBytes(unittest.TestCase):
    def one_by_one(self, txt, nth, plan):
        for parent, item, slot, qty, eq in plan:
            txt, pi = M._parent_index(txt, nth, parent)
            txt, _, g = M._add_row(txt, nth, M._inventory(txt, nth), pi, item, slot, qty, equipped=eq)
        return txt

    def batched(self, txt, nth, plan):
        b = M.RowBatch(txt, nth)
        for parent, item, slot, qty, eq in plan:
            b.add_row(b.parent_index(parent), item, slot, qty, equipped=eq)
        return b.flush(), b.v

    def test_the_same_bytes_and_view_as_one_row_at_a_time(self):
        random.seed(153)
        for nth in (0, 1):
            txt = inventory_text()
            base = 1000 * (nth + 1)
            plan, known = [], [base + i for i in range(6)]
            for i in range(40):                 # parents old and new, the new rows' own Guids among them
                parent = random.choice(known)
                plan.append((parent, random.randrange(1, 2 ** 31), random.randrange(1, 2 ** 31), random.randrange(1, 99), i % 3 == 0))
                known.append(None)
            # the Guids the rows get are the old maximum plus one, two, ... (after the sublists' ones): name them
            seq = self.one_by_one(txt, nth, [(p if p is not None else base, *rest) for p, *rest in plan[:1]])
            first_new = M._inventory(seq, nth)['guid'][-1]
            plan = [(p if p is not None else first_new, *rest) for p, *rest in plan]
            want = self.one_by_one(txt, nth, plan)
            got, view = self.batched(txt, nth, plan)
            self.assertEqual(got, want)
            fresh = M._inventory(got, nth)
            for k in ('guid', 'parent', 'item', 'slot', 'qty', 'parents', 'items_n', 'used'):
                self.assertEqual(view[k], fresh[k], k)

    def test_text_edited_between_flushes(self):
        txt = inventory_text()
        b = M.RowBatch(txt, 0)
        b.add_row(b.parent_index(1000), 5, 6, 1)
        t = b.flush()
        b.txt = t.replace(b'"$0x7a47cb05"', b'"$0x7a47cb05"', 1)       # what a caller may splice in between
        b.add_row(b.parent_index(1001), 5, 6, 1)
        want = self.one_by_one(self.one_by_one(txt, 0, [(1000, 5, 6, 1, False)]), 0, [(1001, 5, 6, 1, False)])
        self.assertEqual(b.flush(), want)


def old_value_end(t, i):
    def string_end(i):
        i += 1
        while True:
            c = t[i]
            if c == 0x5c:
                i += 2
            elif c == 0x22:
                return i + 1
            else:
                i += 1
    c = t[i]
    if c == 0x22:
        return string_end(i)
    if c in b'{[':
        depth = 0
        while True:
            c = t[i]
            if c == 0x22:
                i = string_end(i)
                continue
            if c in b'{[':
                depth += 1
            elif c in b'}]':
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
    j = i
    while t[j] not in b',}]':
        j += 1
    return j


class Scanner(unittest.TestCase):
    def outcome(self, fn, t, i):
        try:
            return fn(t, i)
        except IndexError:
            return 'IndexError'

    def test_the_same_spans_as_the_byte_loop(self):
        random.seed(7)
        words = [b'"a"', b'"\\\\"', b'"x\\"y"', b'"]}"', b'"[{"', b'123', b'-1.500000', b'true', b'null', b'"\\\\\\""', b'""']

        def value(d=0):
            r = random.random()
            if d > 3 or r < 0.4:
                return random.choice(words)
            if r < 0.7:
                return b'[' + b','.join(value(d + 1) for _ in range(random.randrange(4))) + b']'
            return b'{' + b','.join(b'"k%d":' % k + value(d + 1) for k in range(random.randrange(4))) + b'}'
        for _ in range(300):
            t = value()
            for cut in (len(t), max(1, len(t) - 1), max(1, len(t) // 2)):     # broken texts too
                u = t[:cut]
                for i in range(len(u)):
                    if u[i] in b'{["':
                        self.assertEqual(self.outcome(fl.value_end, u, i), self.outcome(old_value_end, u, i), (u, i))


class Memo(unittest.TestCase):
    def test_answers_as_the_function_and_copies(self):
        calls = []

        def f(t):
            calls.append(t)
            if t == b'bad':
                raise ValueError('no')
            return {'n': len(t)}
        m = fl.TextMemo(f, size=2, copy=dict)
        a = m(b'abc')
        a['n'] = 99                                      # a caller changing its copy changes nothing remembered
        self.assertEqual(m(bytes(bytearray(b'abc'))), {'n': 3})
        self.assertEqual(len(calls), 1)
        for _ in range(2):
            with self.assertRaises(ValueError):
                m(b'bad')
        self.assertEqual(len(calls), 3)                   # an exception is never remembered
        m(b'x'), m(b'y'), m(b'abc')
        self.assertEqual(calls[-1], b'abc')              # only the last `size` texts are kept

    def test_rebuild_still_refuses_a_section_that_does_not_parse(self):
        ok = json.dumps({'a': [1, 2]}).encode()
        M._parses(ok)
        M._parses(ok)
        with self.assertRaises(ValueError):
            M._parses(b'{"a":[1,2}')


class SingleBuild(unittest.TestCase):
    def test_a_read_being_built_is_built_once(self):
        import app
        builds = []

        def build():
            builds.append(1)
            time.sleep(0.2)
            return {'x': 1}
        with patch.dict(app.STATE, {'session': 'sess-speed'}), patch.dict(app.CACHE, clear=True):
            out = []
            threads = [threading.Thread(target=lambda: out.append(app.cached(('items', 'f'), build))) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(len(builds), 1)
            self.assertEqual(out, [{'x': 1}] * 4)
            self.assertEqual(app.CACHE_BUILDING, {})


class Estimate(unittest.TestCase):
    def setUp(self):
        import app
        self.app = app
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [patch.object(app, 'DATA', pathlib.Path(self.tmp.name)), patch.object(app, 'STAGE_TIMES', None),
                        patch.dict(app.JOB)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def run_job(self, waits):
        app = self.app

        def fn():
            for s, secs in waits:
                app.stage(s)
                time.sleep(secs)
            app.stage('ready_to_upload')
        with patch.object(app, 'kill_proc'):
            app.start_job('patch', fn)
            while app.JOB['status'] == 'running':
                time.sleep(0.01)

    def test_nothing_to_go_on_until_a_save_was_made(self):
        app = self.app
        job = {'kind': 'patch', 'status': 'running', 'stage': 'encrypting', 'stageSince': time.time(), 'crypto': {}}
        self.assertIsNone(app.job_estimate(job, time.time()))
        self.run_job([('patching', 0.05), ('encrypting', 0.3), ('importing', 0.05)])
        saved = json.loads((pathlib.Path(self.tmp.name) / 'stage-times.json').read_text())
        self.assertEqual(sorted(saved), sorted(app.TIMED_STAGES))
        self.assertAlmostEqual(saved['encrypting'][0], 0.3, delta=0.15)
        e = app.job_estimate(job, time.time())
        self.assertEqual(e, {'seconds': 1, 'late': False})
        job['stageSince'] = time.time() - 100            # far past the usual time: said so, no number pretending
        self.assertTrue(app.job_estimate(job, time.time())['late'])
        job.update(stageSince=time.time(), crypto={'f': {'eta': 40}})   # GarlicSaves' own ETA counts first
        self.assertEqual(app.job_estimate(job, time.time())['seconds'], 40)
        for other in ({'kind': 'download'}, {'slotCount': 3}, {'status': 'done'}, {'stage': 'ready_to_upload'}):
            self.assertIsNone(app.job_estimate(dict(job, **other), time.time()), other)

    def test_a_reused_image_is_not_counted(self):
        self.run_job([('patching', 0.01), ('importing', 0.01)])          # no encrypt: the cached image was used
        self.assertFalse((pathlib.Path(self.tmp.name) / 'stage-times.json').exists())

    def test_the_page_gets_seconds_only(self):
        app = self.app
        with patch.dict(app.JOB, {'kind': 'patch', 'status': 'running', 'stage': 'patching', 'started': time.time() - 3,
                                  'stageSince': time.time() - 2, 'timings': [('patching', 1.0)], 'crypto': {}, 'log': []}):
            job = app.public_state()['job']
        self.assertEqual((job['elapsed'], job['stageElapsed'], job['estimate']), (3, 2, None))
        for k in ('started', 'stageSince', 'timings'):
            self.assertNotIn(k, job)


class Words(unittest.TestCase):
    def test_new_words_in_every_language(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for w in ('Taking longer than usual', 'Estimated from your recent saves', 'About {0} s to go', 'About {0} min {1} s to go'):
            if '{' not in w:
                self.assertIn(w, js)
            for lang in LANGS:
                table = json.loads((ROOT / 'ui' / 'i18n' / (lang + '.json')).read_text('utf-8'))
                self.assertIn(w, table, (lang, w))
                self.assertNotIn(chr(0x2014), table[w])


if __name__ == '__main__':
    unittest.main()
