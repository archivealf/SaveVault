"""Export progress (1.60.0, engine/progexport.py, GET /api/progress-export; Discord feature requests 1580970637080657981 and
1579992373004603393): a read-only JSON or CSV file of what a save has done and not done, for online map and checklist
trackers. It reuses what the Completion tab reads, gives a position only where the map data carries the save's own
key, never changes the save, and has nothing personal in it.

Synthetic saves (tests/synth.py), the ones the other completion tests use: a stats section with every stunt's rows
(test_stunt_counties, as test_reapply) and the collectible tables (test_collectibles2_kenton, as test_completion_100).
The owner's game-written save, when present, for the counts against the Completion tab's own."""
import csv
import email.message
import io
import json
import os
import pathlib
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import app
import collectibles2 as K
import completiondata
import money
import progexport
import savedit
import test_collectibles2_kenton as kenton
import test_stunt_counties as stunts

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
I18N = ROOT / 'ui' / 'i18n'
PLACES = progexport.load_places(ROOT / 'ui' / 'map' / 'places.json')
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW']
KEYS = (
    'Export progress',
    'For map and checklist trackers',
    'Download what this save has done and not done: stunts, collectibles, activities, missions and the completion checklist, each item marked done or not, with its place on the map where Save Garage knows it. Use it with an online map or checklist tracker.',
    'Read only: nothing in your save is changed, and the file has no account names or file paths in it. Edits you haven’t saved yet aren’t in it.',
    'Download JSON',
    'Download CSV',
    'Progress exported. Nothing in your save was changed.',
    'The progress couldn’t be exported from this save.',
)
REAL = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005'
CONSOLE = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}
SLOT = 'sdimg_SAVEDATASARC0001'
TOP = ('format', 'version', 'game', 'mode', 'app', 'exportedAt', 'overall', 'checklist', 'categories', 'items', 'missing')


def stunt_save(groups=('jumps',)):
    """Every stunt's rows, the given stunt types marked done the way the Completion tab marks them."""
    b = synth.container([(money.SEC_STAT, stunts.stats().encode())])
    return savedit.apply(b, {'stats': savedit.stunt_edits(stunts.EMPTY, list(groups))})[0] if groups else b


def export(b):
    with patch.dict(app.STATE, {'session': 'progexport-test'}):
        return app.progress_export(b)


def cat(doc, cid):
    return next(c for c in doc['categories'] if c['id'] == cid)


def items(doc, cid):
    return [i for i in doc['items'] if i['category'] == cid]


def request(path):
    """A GET to the app's handler, without a server, from this computer: (status, headers, body bytes)."""
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'GET', 'HTTP/1.1'
    h.requestline = 'GET %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
    h.do_GET()
    head, _, body = h.wfile.getvalue().partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    return int(lines[0].split()[1]), dict(x.split(': ', 1) for x in lines[1:] if ': ' in x), body


class Schema(unittest.TestCase):
    def setUp(self):
        self.doc = export(stunt_save())

    def test_top_level(self):
        d = self.doc
        self.assertEqual(tuple(d), TOP)
        self.assertEqual((d['format'], d['version'], d['game'], d['mode']), ('save-garage-progress', 1, 'Grand Theft Auto VI', 'story'))
        self.assertEqual(d['app'], {'name': 'Save Garage', 'version': app.VERSION})
        self.assertRegex(d['exportedAt'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        json.dumps(d)                                               # plain JSON all the way down

    def test_categories_and_items(self):
        for c in self.doc['categories']:
            self.assertEqual(set(c), {'id', 'name', 'section', 'done', 'total', 'listed'})
            self.assertIn(c['section'], progexport.SECTIONS)
            if c['listed']:
                its = items(self.doc, c['id'])
                self.assertEqual((len(its), sum(i['done'] for i in its)), (c['total'], c['done']), c['id'])
        ids = [i['id'] for i in self.doc['items']]
        self.assertEqual(len(ids), len(set(ids)), 'every item id is unique')
        for i in self.doc['items']:
            self.assertLessEqual({'id', 'name', 'category', 'done'}, set(i))
            self.assertLessEqual(set(i), {'id', 'name', 'category', 'done', 'group', 'x', 'y', 'z', 'mapId'})
            self.assertIsInstance(i['done'], bool)
            self.assertTrue(i['id'].startswith(i['category'] + ':'))
            self.assertTrue(i['name'])
            self.assertTrue(all(k in i for k in 'xyz') or not any(k in i for k in 'xyz'))

    def test_the_stunts_done_are_the_completion_tabs(self):
        self.assertEqual((cat(self.doc, 'stunt-jumps')['done'], cat(self.doc, 'stunt-jumps')['total']), (130, 130))
        for cid, n in (('base-jumps', 25), ('under-bridges', 202), ('knife-flights', 40)):
            self.assertEqual((cat(self.doc, cid)['done'], cat(self.doc, cid)['total']), (0, n), cid)
        self.assertEqual(sorted(i['id'] for i in items(self.doc, 'stunt-jumps')),
                         sorted('stunt-jumps:%08x' % h for h in completiondata.STUNT_JUMPS))

    def test_positions_only_where_the_map_has_the_saves_key(self):
        at = progexport._place_index(PLACES, 'stunt-jumps')
        jumps = items(self.doc, 'stunt-jumps')
        placed = [i for i in jumps if 'x' in i]
        self.assertEqual(len(placed), len(set(at) & {'%08x' % h for h in completiondata.STUNT_JUMPS}))
        self.assertGreater(len(placed), 100)
        for i in placed:
            w = at[i['id'].split(':')[1]]
            self.assertEqual((i['x'], i['y'], i['z'], i['mapId'], i['name']), (w['x'], w['y'], w['z'], w['mapId'], w['title']))
        self.assertFalse(any('x' in i for i in items(self.doc, 'base-jumps')), 'base jumps carry no key in the map data')
        self.assertTrue(all(re.fullmatch(r'Base jump \d+', i['name']) for i in items(self.doc, 'base-jumps')))

    def test_a_part_the_save_lacks_is_named_not_fatal(self):
        self.assertIn('hoops', self.doc['missing'])
        self.assertNotIn('stunts', self.doc['missing'])
        self.assertFalse(items(self.doc, 'hoops'))

    def test_ids_are_the_same_in_the_next_export(self):
        again = export(stunt_save(('jumps', 'bridges')))
        self.assertEqual([i['id'] for i in items(again, 'stunt-jumps')], [i['id'] for i in items(self.doc, 'stunt-jumps')])
        self.assertEqual(cat(again, 'under-bridges')['done'], 202)


class Collectibles(unittest.TestCase):
    def test_gold_doubloons_with_their_places(self):
        b = kenton.save(infinite={K.GOLD_DOUBLOONS[0]: (1795600000, K.DONE, 1, 0)})
        doc = export(b)
        d = items(doc, 'doubloons')
        self.assertEqual((len(d), cat(doc, 'doubloons')['done']), (99, 1))
        first = d[0]
        self.assertEqual((first['id'], first['done'], first['name']), ('doubloons:golddoubloonlocation001', True, 'Gold doubloon 1'))
        w = progexport._place_index(PLACES, 'doubloons', conv=int)[1]
        self.assertEqual((first['x'], first['y'], first['z'], first['mapId']), (w['x'], w['y'], w['z'], w['mapId']))
        self.assertFalse(any(i['done'] for i in d[1:]))

    def test_tables_read_in_bulk_are_counts(self):
        doc = export(kenton.save())
        for cid in ('magazines', 'cards', 'watches', 'kenton', 'meteorites'):
            c = cat(doc, cid)
            self.assertFalse(c['listed'], cid)
            self.assertFalse(items(doc, cid), cid)
        self.assertFalse([c for c in doc['categories'] if c['id'] == 'flamingos'], 'not checked how the game records one')

    def test_checklist_lines(self):
        doc = export(kenton.save(story_pct=12.5))
        lines = {x['id']: x for x in doc['checklist']}
        self.assertEqual(len(lines), 35)
        self.assertEqual((lines['story']['percent'], lines['story']['done']), (12.5, False))
        self.assertEqual(set(lines['stunts']), {'id', 'name', 'section', 'value', 'of', 'percent', 'done'})


class Csv(unittest.TestCase):
    def test_one_row_per_item(self):
        doc = export(stunt_save())
        rows = list(csv.reader(io.StringIO(progexport.to_csv(doc))))
        self.assertEqual(tuple(rows[0]), progexport.CSV_COLUMNS)
        self.assertEqual(len(rows) - 1, len(doc['items']))
        r = dict(zip(rows[0], rows[1]))
        first = doc['items'][0]
        self.assertEqual((r['id'], r['category'], r['category_name'], r['done']), (first['id'], 'stunt-jumps', 'Stunt jumps', '1'))
        self.assertEqual(r['x'], str(first.get('x', '')))

    def test_no_formula_cells(self):
        doc = {'categories': [{'id': 'c', 'name': '=SUM(A1)', 'section': 'other'}],
               'items': [{'id': 'c:1', 'name': '+cmd', 'category': 'c', 'done': False, 'group': '@x', 'x': -5, 'y': 1, 'z': 2}]}
        r = list(csv.reader(io.StringIO(progexport.to_csv(doc))))[1]
        self.assertEqual(r[1], "'=SUM(A1)")
        self.assertEqual((r[4], r[5], r[6], r[7]), ("'+cmd", "'@x", '0', '-5'))     # a coordinate stays a number

    def test_file_names(self):
        doc = {'exportedAt': '2026-12-12T10:20:30Z'}
        self.assertEqual(progexport.file_name(doc, 'csv'), 'save-garage-progress-20261212T102030.csv')
        self.assertEqual(progexport.file_name(doc, 'json'), 'save-garage-progress-20261212T102030.json')


class Endpoint(unittest.TestCase):
    """GET /api/progress-export answers with the file and leaves the save as it was. The save sits in a folder named
    like an account, to show that neither the folder nor the save's file name gets into the export."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = pathlib.Path(self.tmp.name) / 'PSN-SomePlayer123'
        self.folder.mkdir()
        self.path = self.folder / 'SARC0001'
        self.path.write_bytes(stunt_save())
        os.utime(self.path, (1700000000, 1700000000))
        self.before = (self.path.read_bytes(), self.path.stat().st_mtime, sorted(os.listdir(self.folder)))
        slot = {'file': SLOT, 'inner': 'SARC0001', 'dir': str(self.folder), 'modified': False}
        p = patch.dict(app.STATE, {'console': CONSOLE, 'session': str(self.folder), 'slots': [slot], 'localEdit': False})
        p.start()
        self.addCleanup(p.stop)
        app.CACHE.clear()

    def unchanged(self):
        self.assertEqual((self.path.read_bytes(), self.path.stat().st_mtime, sorted(os.listdir(self.folder))), self.before)

    def private(self, text):
        for word in ('SomePlayer123', 'PSN-', 'SARC0001', SLOT, self.tmp.name, 'C0151B94DE35', '192.0.2.10'):
            self.assertNotIn(word, text)

    def test_json(self):
        status, head, body = request('/api/progress-export?file=%s' % SLOT)
        self.assertEqual(status, 200)
        self.assertTrue(head['Content-Type'].startswith('application/json'))
        self.assertRegex(head['Content-Disposition'], r'^attachment; filename="save-garage-progress-\d{8}T\d{6}\.json"$')
        doc = json.loads(body)
        self.assertEqual(cat(doc, 'stunt-jumps')['done'], 130)
        self.private(body.decode('utf-8') + head['Content-Disposition'])
        self.unchanged()

    def test_csv(self):
        status, head, body = request('/api/progress-export?file=%s&format=csv' % SLOT)
        self.assertEqual(status, 200)
        self.assertTrue(head['Content-Type'].startswith('text/csv'))
        self.assertRegex(head['Content-Disposition'], r'^attachment; filename="save-garage-progress-\d{8}T\d{6}\.csv"$')
        rows = list(csv.reader(io.StringIO(body.decode('utf-8'))))
        self.assertEqual(tuple(rows[0]), progexport.CSV_COLUMNS)
        self.assertEqual(sum(1 for r in rows[1:] if r[0] == 'stunt-jumps' and r[6] == '1'), 130)
        self.private(body.decode('utf-8') + head['Content-Disposition'])
        self.unchanged()

    def test_refusals(self):
        self.assertEqual(request('/api/progress-export?file=%s&format=xml' % SLOT)[0], 400)
        self.assertEqual(request('/api/progress-export?file=nope')[0], 404)
        self.unchanged()


@unittest.skipUnless(os.path.exists(REAL), 'the owner\'s game-written save is not on this computer')
class RealSave(unittest.TestCase):
    def test_counts_match_the_completion_tab(self):
        b = pathlib.Path(REAL).read_bytes()
        doc = export(b)
        self.assertEqual(pathlib.Path(REAL).read_bytes(), b)
        self.assertEqual(doc['missing'], [])
        parts = {}
        for key, fn in app.completion_readers(b, parts):
            parts[key] = fn()
        groups = {g['id']: g for g in parts['stunts']['groups']}
        self.assertEqual(cat(doc, 'stunt-jumps')['done'], groups['jumps']['done'])
        self.assertEqual(cat(doc, 'under-bridges')['done'] + cat(doc, 'knife-flights')['done'], groups['bridges']['done'])
        self.assertEqual(cat(doc, 'hoops')['done'], parts['hoops']['scored'])
        self.assertEqual(cat(doc, 'challenges')['done'], parts['challenges']['done'])
        self.assertEqual(cat(doc, 'gang-operations')['done'], parts['gangs']['allGangs']['cleared'])
        self.assertEqual(cat(doc, 'meditations')['done'], parts['activities']['meditation']['done'])
        self.assertTrue(items(doc, 'story-missions') and all(i['done'] for i in items(doc, 'story-missions')[:10]))
        placed = sum(1 for i in doc['items'] if 'x' in i)
        self.assertGreater(placed, 400)


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text(encoding='utf-8')

    def test_the_fold_on_the_completion_tab(self):
        self.assertIn("cp3Fold('compExport', S.keep.compExport, 'Export progress', 'For map and checklist trackers', progressExportPart())", self.js)
        self.assertIn('data-act="progress-export" data-fmt="json"', self.js)
        self.assertIn('data-act="progress-export" data-fmt="csv"', self.js)
        self.assertIn("if (a === 'progress-export') { progressExport(b.dataset.fmt); return; }", self.js)
        self.assertIn("{tab: 'completion', find: 'Export progress'}", self.js)

    def test_it_only_downloads(self):
        i = self.js.index('async function progressExport(fmt)')
        body = self.js[i:self.js.index('\n  }\n', i)]
        self.assertIn("fetch('/api/progress-export?'", body)
        self.assertNotIn('draftOf', body)
        self.assertNotIn("method: 'POST'", body)

    def test_fourteen_languages(self):
        for lang in LANGS:
            d = json.loads((I18N / ('%s.json' % lang)).read_text(encoding='utf-8'))
            for k in KEYS:
                with self.subTest(lang=lang, key=k[:40]):
                    self.assertIn(k, d)
                    self.assertTrue(d[k])
                    self.assertNotIn('\u2014', d[k])
                    for word in ('Save Garage', 'JSON', 'CSV'):
                        if word in k:
                            self.assertIn(word, d[k])
        for k in KEYS:
            self.assertNotIn('\u2014', k)
            self.assertIn(k, self.js)


if __name__ == '__main__':
    unittest.main()
