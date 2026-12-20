# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Missions tab (missions-162; owner's request): the story's chapters and missions, which a save has done, up next,
and the load menu's story percentage, read only (engine/missions.py, ui/app.js panelMissions).

- The list: chapter counts, no mission or record twice, every title the game's own (gamelabels / tasks), bios the
  game's replay text, no em dash.
- read(): done from the completion records (any variant), from the stats where the game writes no record, parts,
  up next, the chapter, the percentage, unknown records listed and never a crash, unreadable records said.
- The owner's game-written playthrough saves (skipped where they aren't): every story record named, the percentage
  what the records give, no mission done before its chapter, and the same read inside an Xbox container.
- The page under Node: tabs, filters, search, sort, spoilers, the pictures and their fallback, game names kept out
  of translation; the new words in all 14 languages; the tab in Find a feature and the API.
- The missions' pictures (GTABase.com's, tools/gen_missionimages.py): the mapping names only missions the list has, no
  picture twice, every mission accounted for; a card shows its picture (16:9, lazy, alt the title) for a mission done
  or not, and its drawn band without one or when it fails; the credit line at the bottom of the tab and in Credits.
- Descriptions: every mission has the game's replay text or a short summary written from its GTABase.com page
  (engine/missionbios_gtabase.py), or is on the no-description list with a reason; the game's text kept, the source
  recorded (bioSource, data-bio-src), short plain text with no em dash or smart quotes, hidden until played unless the
  switch is on; the credit says "Mission images and some descriptions"; the words in all 14 languages, old ones gone."""
import json
import os
import pathlib
import re
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (puts engine on sys.path)
import nodescript  # noqa: E402

import gamelabels  # noqa: E402
import missionbios  # noqa: E402
import missionbios_gtabase as G  # noqa: E402
import missions as MS  # noqa: E402
import tasks  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME_ONLY = ('A0', 'A1', 'A2', 'A3', 'A4', 'A5', 'A5as', 'A6a', 'A6as', 'A6b', 'A6c_as', 'B7a', 'B7as_a', 'B7as_b', 'B7b')
NEW = ('Missions', 'The chapter you’re in', 'Up next:', '{0} of {1} story missions done in this chapter',
       '{0} of {1} in the whole story', 'Story finished', 'All {0} story missions are done.', 'Story progress on the load menu',
       'Story progress on the load menu: {0}', 'Chapters', 'You’re here', 'Not played yet', 'Find a mission', 'Filter',
       'Story order', 'Not played first', 'Show what happens in missions not played yet', 'Up next',
       'Side mission, counts for the story', '{0} of {1} parts done', 'Best time', 'Less',
       'No mission here matches that search.', 'How Save Garage reads this',
       'Save Garage can’t read this save’s mission records, so no mission is marked done.',
       '{0} story records in this save aren’t named here yet.', '{0} of {1} story missions done', '{0} of {1} side missions done',
       'Mission images and some descriptions:',
       'Mission titles are the game’s own text, in English, and so are most descriptions. Where the game has none, the '
       'description is a short summary written from GTABase.com’s mission guide. The chapter pictures are the game’s loading screens.')
NEW_CREDITS = ('Mission images and descriptions', 'The mission pictures on the Missions tab are from GTABase.com, resized.',
               'Some mission descriptions are short summaries written for Save Garage from GTABase.com’s mission guides, in '
               'English. The others are the game’s own text.')   # the Credits view
GONE = ('Mission images:', 'Mission images',                     # replaced by the words above (descriptions credited too)
        'Mission titles and descriptions are the game’s own text, in English. The chapter pictures are the game’s loading screens.')
NO_BIO = {'com_dlr_cook', 'ant_recov'}   # neither the game's replay text nor a GTABase.com page to write from
MAPPING = ROOT / 'tools' / 'missionimages_gtabase.json'
STAGED = pathlib.Path('/home/helm/sandbox/gamefiles/web3d/staging162/missions')
CREDIT_URL = 'https://www.gtabase.com/gta-6/missions/'


def _read(recs=None, stats=None, chapter=(1, 0), pct=None):
    """read() on a save whose completion records, stats rows, chapter tags and percentage are given."""
    with mock.patch.object(MS.fl, 'Save', lambda b: object()), \
            mock.patch.object(MS, '_records', return_value=recs), mock.patch.object(MS, '_stats', return_value=stats or {}), \
            mock.patch.object(MS, '_chapter', return_value=chapter), mock.patch.object(MS, '_percent', return_value=pct):
        return MS.read(b'')


def _by(r):
    return {m['id']: m for m in r['missions']}


class List(unittest.TestCase):
    def test_chapter_counts(self):
        main = [sum(1 for m in MS.MISSIONS if m['chapter'] == c and not m['optional']) for c in MS.CHAPTERS]
        side = [sum(1 for m in MS.MISSIONS if m['chapter'] == c and m['optional']) for c in MS.CHAPTERS]
        self.assertEqual(main, [23, 14, 25, 27, 8])
        self.assertEqual(sum(main), 97)
        self.assertEqual(side, [0, 2, 1, 0, 1])
        self.assertEqual([m['chapter'] for m in MS.MISSIONS], sorted(m['chapter'] for m in MS.MISSIONS))   # in chapter order

    def test_no_duplicates(self):
        ids = [m['id'] for m in MS.MISSIONS]
        self.assertEqual(len(ids), len(set(ids)))
        recs = [r for m in MS.MISSIONS for p in m['parts'] for r in p['records']]
        self.assertEqual(len(recs), len(set(recs)))
        for r in recs:
            self.assertTrue(0 < r <= 0xffffffff)
        for m in MS.MISSIONS:
            self.assertTrue(m['parts'])
            for p in m['parts']:
                self.assertTrue(p['records'] or p['owner'])      # something in the save says it is done

    def test_titles_are_the_games(self):
        known = dict(gamelabels.OWNER_LABELS)
        known.update(tasks.STORY_TITLES)
        for m in MS.MISSIONS:
            names = {known.get(h) for p in m['parts'] for h in (p['owner'],) + p['records']} - {None}
            self.assertIn(m['title'], names, m['id'])
            self.assertNotIn('—', m['title'])

    def test_bios(self):
        bios = missionbios.BIOS
        self.assertGreaterEqual(len(bios), 50)
        self.assertLessEqual(set(bios), {m['bio'] for m in MS.MISSIONS})
        for k, v in bios.items():
            self.assertTrue(v.strip(), k)
            self.assertNotIn('~', v)                             # the game's formatting codes are out
            self.assertNotIn('—', v)
        self.assertTrue(bios['mtl_cont'].startswith('Vicki has figured out Jason and Lucia'))
        for f in ('missions.py', 'missionbios.py'):
            self.assertNotIn('—', (ROOT / 'engine' / f).read_text(encoding='utf-8'))


class Descriptions(unittest.TestCase):
    """Every mission has a description (the game's replay text, else a summary written from GTABase.com's page) or is
    listed in missionbios_gtabase.NO_BIO with the reason; the game's own text is never replaced."""
    def test_every_mission_has_one_or_a_reason(self):
        game, summ = missionbios.BIOS, G.SUMMARIES
        for m in MS.MISSIONS:
            with self.subTest(m=m['id']):
                has = m['bio'] in game or m['bio'] in summ
                self.assertNotEqual(has, m['id'] in G.NO_BIO)
        self.assertEqual(set(G.NO_BIO), NO_BIO)
        for k, why in G.NO_BIO.items():
            self.assertIn(k, MS.BY_ID)
            self.assertGreater(len(why), 40)
            self.assertIn('GTABase', why)
        self.assertEqual(len(MS.MISSIONS), 101)
        self.assertEqual(sum(1 for m in MS.MISSIONS if m['bio'] in game), 59)
        self.assertEqual(sum(1 for m in MS.MISSIONS if m['bio'] not in game and m['bio'] in summ), 40)

    def test_the_games_text_is_kept(self):
        self.assertEqual(set(G.SUMMARIES) & set(missionbios.BIOS), set())   # a summary only where the game has none
        self.assertLessEqual(set(G.SUMMARIES), {m['bio'] for m in MS.MISSIONS})

    def test_sources_recorded(self):
        self.assertEqual(G.SOURCE, {'name': 'GTABase.com', 'url': CREDIT_URL, 'kind': 'gtabase-summary'})
        slugs = {k: v['slug'] for k, v in json.loads(MAPPING.read_text(encoding='utf-8'))['missions'].items()}
        for k, v in G.SUMMARIES.items():
            with self.subTest(k=k):
                self.assertEqual(set(v), {'text', 'slug'})
                self.assertEqual(v['slug'], slugs[k])                  # the page the images map names for it
        r = _by(_read(recs={}))
        self.assertEqual((r['mtl_cont']['bioSource'], r['mtl_cont']['bio']), ('game', missionbios.BIOS['mtl_cont']))
        self.assertEqual(r['ban_pkbmb']['bioSource'], 'game')            # Hidden Charges: ft_ban_distr's text
        self.assertEqual((r['int_chase']['bioSource'], r['int_chase']['bio']), ('gtabase-summary', G.SUMMARIES['int_chase']['text']))
        for k in NO_BIO:
            self.assertEqual((r[k]['bio'], r[k]['bioSource']), (None, None))
        src = [x['bioSource'] for x in r.values()]
        self.assertEqual((src.count('game'), src.count('gtabase-summary'), src.count(None)), (59, 40, 2))

    def test_short_plain_and_clean(self):
        for k, v in G.SUMMARIES.items():
            t = v['text']
            with self.subTest(k=k):
                self.assertEqual(t, t.strip())
                self.assertEqual(t, ' '.join(t.split()))
                self.assertTrue(25 <= len(t.split()) <= 45, len(t.split()))
                self.assertLessEqual(len(re.findall(r'[.!?](?=\s|$)', t.replace('Inc.', 'Inc'))), 2)   # one or two sentences
                self.assertTrue(t.endswith('.'))
                for c in '—–‘’“”~<>"':                                # no dashes, smart quotes, markup or game codes
                    self.assertNotIn(c, t)
        for f in ('missionbios_gtabase.py', 'missions.py', 'missionbios.py'):
            self.assertNotIn('—', (ROOT / 'engine' / f).read_text(encoding='utf-8'))
        for v in missionbios.BIOS.values():
            self.assertNotIn('—', v)


class Read(unittest.TestCase):
    def test_nothing_done(self):
        r = _read(recs={})
        self.assertTrue(r['known'])
        self.assertFalse(any(m['done'] for m in r['missions']))
        self.assertEqual(r['upNext'], 'int_prolo')
        self.assertEqual(r['records'], 0)
        self.assertEqual(r['percentFromRecords'], 0)
        self.assertEqual([c['of'] for c in r['chapters']], [23, 14, 25, 27, 8])

    def test_records_and_variants(self):
        r = _by(_read(recs={0x62131f35: 1, 0x98c85f2a: 1, 0x03da4607: 1, 0xab5b5242: 1, 0x8d56c37d: 1, 0x32367abd: 1}))
        self.assertTrue(r['int_prolo']['done'])
        self.assertTrue(r['int_chase']['done'])
        self.assertTrue(r['ft_amuco']['done'])                    # ft_amuco_second_interaction
        self.assertTrue(r['rob_boat_j']['done'])                  # Jason's Crosstown Traffic record
        self.assertTrue(r['mny_hotel']['done'])                   # mny_hotel_autolaunch
        self.assertEqual(r['int_chase']['source'], 'record')

    def test_stats_when_the_game_writes_no_record(self):
        B = MS.B_MEDAL
        r = _by(_read(recs={}, stats={0x43449fd5: (1, 306944), 0xbcb712d0: (0, 0)}))
        self.assertTrue(r['mtl_ambul']['done'])
        self.assertEqual(r['mtl_ambul']['source'], 'stats')
        self.assertEqual(r['mtl_ambul']['bestTime'], 306944)
        self.assertFalse(r['cti_mech_stfc']['done'])              # medal 0: not passed
        self.assertTrue(B)

    def test_parts(self):
        r = _by(_read(recs={0x3ad0562c: 1, 0xf17f1279: 1}))
        dp = r['ant_intro']
        self.assertEqual((dp['done'], dp['parts'], dp['partsDone']), (False, 3, 2))
        r = _by(_read(recs={0x3ad0562c: 1, 0xf17f1279: 1, 0xde5b4ebf: 1}))
        self.assertTrue(r['ant_intro']['done'])
        self.assertFalse(r['ant_recov']['done'])                  # its recovery: chapter 4

    def test_up_next_and_chapter(self):
        done = {h: 1 for m in MS.MISSIONS if m['chapter'] == 1 for p in m['parts'] for h in p['records'][:1]}
        r = _read(recs=done, chapter=(2, 1), pct=22.77)
        self.assertEqual(r['chapter'], 2)
        self.assertEqual(r['chapterDone'], 1)
        self.assertEqual(r['upNext'], 'mtl_wake')
        self.assertEqual(r['chapters'][0]['done'], 23)
        self.assertEqual(r['percent'], 22.77)
        # no chapter tags: the first chapter with a main mission left
        r = _read(recs=done, chapter=None)
        self.assertEqual((r['chapter'], r['chapterDone']), (2, None))
        # an optional mission is never up next
        self.assertNotIn(r['upNext'], {m['id'] for m in MS.MISSIONS if m['optional']})

    def test_story_finished(self):
        every = {h: 1 for m in MS.MISSIONS for p in m['parts'] for h in p['records'][:1]}
        every.update({0x43449fd5: 1, 0xbcb712d0: 1})          # no harm: not records of a mission (unknown)
        r = _read(recs=every, stats={0x43449fd5: (1, 1), 0xbcb712d0: (1, 1)}, chapter=(5, 4))
        self.assertIsNone(r['upNext'])
        self.assertTrue(all(c['done'] == c['of'] for c in r['chapters']))
        self.assertEqual(r['unknown'], ['43449fd5', 'bcb712d0'])

    def test_unknown_records_and_types(self):
        r = _read(recs={0xdeadbeef: 1, 0x0badf00d: 2, 0x12345678: 3})
        self.assertEqual(r['unknown'], ['12345678', 'deadbeef'])  # story (1, 3) only; optional tasks aren't story
        self.assertEqual(r['records'], 2)
        self.assertAlmostEqual(r['percentFromRecords'], tasks.percent_for(2))

    def test_unreadable(self):
        r = _read(recs=None, stats={0x43449fd5: (1, 5)})
        self.assertFalse(r['known'])
        self.assertFalse(any(m['done'] for m in r['missions']))
        self.assertIsNone(r['upNext'])
        self.assertIsNone(r['records'])

    def test_garbage_bytes_dont_crash(self):
        for b in (b'', b'JSAV', b'\x00' * 64):
            try:
                r = MS.read(b)
            except Exception as e:                                # the container itself unreadable: a clean error
                self.assertNotIsInstance(e, (TypeError, AttributeError, IndexError))
            else:
                self.assertFalse(r['known'])


def _save(n):
    with open(SAVES + n, 'rb') as f:
        return f.read()


def _have(*names):
    return all(os.path.isfile(SAVES + n) for n in names)


@unittest.skipUnless(_have('A0'), 'the owner’s playthrough saves are not on this computer')
class GameWritten(unittest.TestCase):
    def test_every_story_record_is_named(self):
        for n in GAME_ONLY:
            if not _have(n):
                continue
            with self.subTest(save=n):
                r = MS.read(_save(n))
                self.assertTrue(r['known'])
                self.assertEqual(r['unknown'], [])
                self.assertAlmostEqual(r['percent'], r['percentFromRecords'], places=4)

    def test_chapters_agree_with_the_saves(self):
        for n in GAME_ONLY:
            if not _have(n):
                continue
            with self.subTest(save=n):
                r = MS.read(_save(n))
                cur = r['chapter']
                for m in r['missions']:
                    if m['optional']:
                        continue
                    if m['chapter'] > cur:
                        self.assertFalse(m['done'], m['id'])
                    if m['chapter'] < cur:
                        self.assertTrue(m['done'], m['id'])

    def test_known_points(self):
        r = MS.read(_save('A0'))                       # chapter 2, saved at Slam Dunk
        self.assertEqual((r['chapter'], r['upNext']), (2, 'mtl_mont'))
        self.assertEqual([(c['done'], c['of']) for c in r['chapters']][:2], [(23, 23), (10, 14)])
        self.assertTrue(_by(r)['mtl_pain']['done'])
        if _have('A6b'):
            r = MS.read(_save('A6b'))                  # the 100% playthrough
            self.assertIsNone(r['upNext'])
            self.assertEqual(r['records'], 103)
            self.assertEqual(r['percent'], 100.0)
            self.assertTrue(all(c['done'] == c['of'] for c in r['chapters']))
            # a best time for every mission done whose stats row the save holds (3 have none: Donnie's Drop, Dubious
            # Provenance's recovery, Blood Sweat and Gear)
            self.assertEqual(sorted(m['id'] for m in r['missions'] if m['done'] and not m['bestTime']),
                             ['ant_recov', 'com_up_bbwor', 'cti_pil_rd_bc_parent'])
        if _have('B7as_b'):
            r = MS.read(_save('B7as_b'))               # the second playthrough, chapter 1
            self.assertEqual((r['chapter'], r['chapters'][0]['done']), (1, 8))

    def test_same_inside_an_xbox_container(self):
        import xboxsave as X
        keys = X.Keys(bytes(range(32)), bytes(range(0x40, 0x50)), tuple(0x01010101 * i for i in range(1, 9)),
                      tuple(0x02020202 * i for i in range(1, 9)))
        h = bytearray(X.HDR)
        h[:4] = b'ASAV'
        struct.pack_into('<7I', h, 4, X.XBOX, 1, 3, 0x180, X.HDR, 0, 0)
        struct.pack_into('<Q', h, 0x20, 1795098284)
        t = '(Test) Slam Dunk'.encode('utf-16-le')
        h[0x28:0x28 + len(t)] = t
        h[0x128:0x130] = b'SARC0000'
        struct.pack_into('<I', h, 0x15C, 2)
        struct.pack_into('<I', h, 0x160, X.header_checksum(h))
        jsav = _save('A0')
        inner, _ = X.decode(X.encode(jsav, bytes(h), keys), keys)
        self.assertEqual(MS.read(inner), MS.read(jsav))


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const D = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = js.slice(js.indexOf('  // ---- Missions (1.62.0'), js.indexOf('  // ---- after the edit view renders'));
const listeners = {};
const ctx = {
  S: {missions: {f: D.full}, slot: 'f', tab: 'missions', keep: {}, models3d: null},
  esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf2: new Intl.NumberFormat('en-US', {maximumFractionDigits: 2}),
  api: async () => ({assets: {base: ''}}), m3dFetchJson: async () => null, slotOf: f => ({file: f}), panel: () => '',
  $: () => null, main: {querySelector: () => null, contains: () => true}, location: {href: 'http://127.0.0.1:7299/'}, URL, CSS: {escape: s => s},
  document: {addEventListener(k, f) { (listeners[k] ||= []).push(f); }, activeElement: null, dir: 'ltr'},
  JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date, Intl,
};
vm.runInNewContext(src + '\nthis.api = {panelMissions, msList, msCard, msArt, MS};', ctx);
const A = ctx.api, out = {};
out.full = A.panelMissions({file: 'f'});
A.MS.f = 'left'; out.left = A.msList(D.full, 2).map(m => m.id);
A.MS.f = 'done'; out.done = A.msList(D.full, 2).map(m => m.id);
A.MS.f = 'all'; A.MS.q = 'SLAM'; out.q = A.msList(D.full, 2).map(m => m.id);
A.MS.q = ''; A.MS.sort = 'name'; out.name = A.msList(D.full, 2).map(m => m.title);
A.MS.sort = 'left'; out.leftFirst = A.msList(D.full, 2).map(m => m.done);
A.MS.sort = 'order';
A.MS.ch.f = 3; out.ch3 = A.panelMissions({file: 'f'}); A.MS.ch.f = undefined;
A.MS.spoil = true; out.spoil = A.panelMissions({file: 'f'}); A.MS.spoil = false;
ctx.S.missions.f = D.unknown; out.unknown = A.panelMissions({file: 'f'});
ctx.S.missions.f = D.done; out.finished = A.panelMissions({file: 'f'});
ctx.S.missions.f = D.full;
A.MS.art = {'2': {file: 'missions/chapter-2.webp', sm: 'missions/chapter-2-sm.webp'}}; A.MS.artBase = 'https://savegarage.dev/assets3d/';
out.art = A.panelMissions({file: 'f'});
A.MS.pics = {mtl_wake: 'missions/m/mtl_wake.webp', mtl_drive: 'missions/m/mtl_drive.webp'};
out.pics = A.panelMissions({file: 'f'});
const cls = new Set(['ms-band', 'has-pic']), band = {classList: {remove: c => cls.delete(c)}};
let removed = 0;
const img = {matches: q => q === 'img[data-ms-img]', closest: q => q === '.ms-band' ? band : null, remove() { removed++; }};
const other = {matches: () => false, closest: () => band, remove() { removed += 100; }};
for (const f of listeners.error) { f({target: img}); f({target: other}); }
out.fallback = {removed, hasPic: cls.has('has-pic'), band: [...cls]};
A.MS.pics = {};
out.listeners = Object.fromEntries(Object.entries(listeners).map(([k, v]) => [k, v.length]));
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        some = {h: 1 for m in MS.MISSIONS if m['chapter'] == 1 for p in m['parts'] for h in p['records'][:1]}
        some.update({0x3c9b93b4: 1, 0x91e56ead: 1, 0x03cdad54: 3, 0x3ad0562c: 1})
        full = _read(recs=some, stats={0x91e56ead: (1, 1224878)}, chapter=(2, 1), pct=24.75)
        every = {h: 1 for m in MS.MISSIONS for p in m['parts'] for h in p['records'][:1]}
        every.update({0xdeadbeef: 1, 0x12345678: 3})
        done = _read(recs=every, stats={0x43449fd5: (1, 1), 0xbcb712d0: (1, 1)}, chapter=(5, 4), pct=100.0)
        unknown = _read(recs=None, chapter=(3, 2))
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'd.json')
            with open(f, 'w') as fh:
                json.dump({'full': full, 'done': done, 'unknown': unknown}, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=120)
        if proc.returncode:
            raise AssertionError(proc.stderr)
        cls.r = json.loads(proc.stdout)

    def test_hero_and_tabs(self):
        h = self.r['full']
        self.assertIn('Up next:', h)
        self.assertIn('<span data-no-i18n>Ambulance Chaser</span>', h)        # the game's title, kept out of translation
        self.assertIn('aria-label="Story progress on the load menu: 24.75%"', h)
        self.assertEqual(h.count('role="tab"'), 5)
        self.assertEqual(h.count('aria-selected="true"'), 1)
        self.assertIn('id="ms-tab-2" aria-selected="true"', h)
        self.assertIn('role="tabpanel" aria-labelledby="ms-tab-2"', h)
        self.assertIn('You’re here', h)
        self.assertIn('2 of 14 story missions done in this chapter', h)
        self.assertIn('25 of 97 in the whole story', h)
        self.assertIn('1 of 2 side missions done', h)
        self.assertIn('Best time', h)
        self.assertIn('>20:25<', h)                                          # 1,224,878 ms
        self.assertIn('Side mission, counts for the story', h)
        for t in re.findall(r'<h4 class="ms-card-t"([^>]*)>', h):
            self.assertIn('data-no-i18n', t)

    def test_chapter_tab(self):
        h = self.r['ch3']
        self.assertIn('id="ms-tab-3" aria-selected="true"', h)
        self.assertIn('1 of 3 parts done', h)                                # Dubious Provenance

    def test_filters_search_sort(self):
        self.assertNotIn('mtl_wake', self.r['left'])
        self.assertIn('mtl_ambul', self.r['left'])
        self.assertEqual(set(self.r['done']), {'mtl_wake', 'mtl_pain', 'mtl_mud'})
        self.assertEqual(self.r['q'], ['mtl_pain'])
        self.assertEqual(self.r['name'], sorted(self.r['name']))
        self.assertEqual(self.r['leftFirst'], sorted(self.r['leftFirst']))

    def test_spoilers(self):
        bio = missionbios.BIOS['mtl_drive']                                   # Girls' Trip: not played in this save
        esc = bio.replace("'", '&#39;')
        self.assertNotIn(esc, self.r['full'])
        self.assertIn(esc, self.r['spoil'])
        played = missionbios.BIOS['mtl_wake'] if 'mtl_wake' in missionbios.BIOS else None
        if played:
            self.assertIn(played.replace("'", '&#39;')[:40], self.r['full'])
        # a GTABase summary follows the same switch: What's in the Bag? is done (shown), Breakfast Run isn't (hidden)
        wake = G.SUMMARIES['mtl_wake']['text'].replace("'", '&#39;')
        self.assertIn('id="ms-bio-mtl_wake" data-bio-src="gtabase-summary" data-no-i18n>' + wake + '</p>', self.r['full'])
        mont = G.SUMMARIES['mtl_mont']['text'].replace("'", '&#39;')
        self.assertNotIn(mont, self.r['full'])
        self.assertIn('data-bio-src="gtabase-summary" data-no-i18n>' + mont + '</p>', self.r['spoil'])
        self.assertIn('id="ms-bio-mtl_drive" data-bio-src="game" data-no-i18n>', self.r['spoil'])
        for t in re.findall(r'<p class="ms-bio[^"]*"[^>]*>', self.r['spoil']):
            self.assertRegex(t, r'data-bio-src="(game|gtabase-summary)" data-no-i18n')

    def test_pictures_and_fallback(self):
        self.assertNotIn('<img', self.r['full'])                              # no pictures: the drawn skies
        self.assertEqual(self.r['full'].count('class="ms-sky"'), 6)
        a = self.r['art']
        self.assertIn('<img data-ms-img src="https://savegarage.dev/assets3d/missions/chapter-2.webp"', a)
        self.assertIn('src="https://savegarage.dev/assets3d/missions/chapter-2-sm.webp" alt="" width="800" height="400" loading="lazy"', a)
        self.assertEqual(a.count('<img'), 2)                                 # chapter 2 only: the others keep their sky
        self.assertEqual(self.r['listeners'].get('error'), 1)
        self.assertNotIn('class="ms-pic"', a)                                 # no mission pictures in the manifest

    def test_mission_pictures(self):
        h = self.r['pics']
        cards = dict(re.findall(r'<li class="ms-card ([^"]*)">\s*(<div class="ms-band.*?</div>)', h, re.S))
        self.assertEqual(h.count('class="ms-pic"'), 2)
        wake = '<img data-ms-img class="ms-pic" src="https://savegarage.dev/assets3d/missions/m/mtl_wake.webp" alt="What&#39;s in the Bag?" data-no-i18n width="640" height="360" loading="lazy" decoding="async">'
        self.assertIn('<div class="ms-band has-pic">' + wake, h)
        # Girls' Trip isn't played in this save: its picture shows anyway (no spoiler switch), on a dimmed card
        self.assertRegex(h, r'<li class="ms-card is-left">\s*<div class="ms-band has-pic"><img data-ms-img class="ms-pic" src="https://savegarage\.dev/assets3d/missions/m/mtl_drive\.webp" alt="Girls&#39; Trip"')
        self.assertNotIn('missions/m/mtl_drive.webp', self.r['full'])
        # the others keep the drawn band with their number, and the number is never read out
        plain = [b for b in re.findall(r'<div class="ms-band[^"]*">.*?</div>', h, re.S) if 'has-pic' not in b]
        self.assertTrue(plain)
        for b in plain:
            self.assertNotIn('<img', b)
            self.assertIn('<span class="ms-band-n fig" aria-hidden="true">', b)
        self.assertTrue(cards)
        css = (ROOT / 'ui' / 'styles.css').read_text(encoding='utf-8')
        self.assertIn('.ms-band.has-pic { height: auto; aspect-ratio: 16 / 9; }', css)
        self.assertIn('.ms-card.is-left .ms-pic.is-in { opacity: .55; filter: grayscale(.65); }', css)

    def test_a_picture_that_fails_falls_back_to_the_band(self):
        f = self.r['fallback']
        self.assertEqual(f['removed'], 1)                                    # only the mission picture, nothing else
        self.assertFalse(f['hasPic'])
        self.assertEqual(f['band'], ['ms-band'])

    def test_credit_line(self):
        line = f'<p class="ms-credit">Mission images and some descriptions: <a href="{CREDIT_URL}" target="_blank" rel="noopener noreferrer" data-no-i18n>GTABase.com</a></p>'
        for k in ('full', 'pics', 'unknown', 'finished', 'ch3'):
            with self.subTest(k=k):
                h = self.r[k]
                self.assertIn(line, h)
                self.assertTrue(h.rstrip().endswith(line))                     # the bottom of the tab
                self.assertEqual(re.findall(r'href="([^"]+)"', h), [CREDIT_URL])   # the only link on the tab
        block = APP[APP.index('  // ---- Missions (1.62.0'):APP.index('  // ---- after the edit view renders')]
        self.assertEqual(set(re.findall(r'https?://[^\s\'"`<]+', block)) - {CREDIT_URL}, set())
        cr = APP[APP.index('  function viewCredits()'):APP.index('  // ---- Help (issue #31)')]
        self.assertIn('<h2 id="cr-missions">Mission images and descriptions</h2>', cr)
        self.assertIn('<p>Some mission descriptions are short summaries written for Save Garage from GTABase.com’s mission guides', cr)
        self.assertIn("outLink(MS_CREDIT, 'gtabase.com/gta-6/missions')", cr)
        self.assertIn("const MS_CREDIT = 'https://www.gtabase.com/gta-6/missions/';", APP)
        credits = (ROOT / 'CREDITS.md').read_text(encoding='utf-8')
        self.assertIn(f"[GTABase.com's GTA 6 missions guide]({CREDIT_URL})", credits)
        self.assertIn('the Missions tab says "Mission images and some descriptions: GTABase.com"', credits)
        self.assertIn('| **Mission descriptions** for the 40 story missions the game has no replay text for '
                      '(`engine/missionbios_gtabase.py`) | Short summaries written for Save Garage', credits)

    def test_unreadable_and_finished(self):
        self.assertIn('Save Garage can’t read this save’s mission records, so no mission is marked done.', self.r['unknown'])
        self.assertNotIn('Up next:', self.r['unknown'])
        f = self.r['finished']
        self.assertIn('Story finished', f)
        self.assertIn('All 97 story missions are done.', f)
        self.assertIn('2 story records in this save aren’t named here yet.', f)

    def test_wired_in(self):
        self.assertIn("['missions', 'Missions', 'flag']", APP)
        self.assertIn("const MORE_TOOLS = ['missions',", APP)
        self.assertIn("if (S.tab === 'missions') return S.missions[s.file]?.failed", APP)
        self.assertIn("await api('/api/missions?file=' + encodeURIComponent(file))", APP)
        self.assertRegex(APP, r"\['Missions', \[W_EDIT\], '[^']*story missions[^']*', \{tab: 'missions'\}\]")
        src = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("if path == '/api/missions':", src)
        self.assertIn('return self._send(200, missions.read(slot_bytes(slot)))', src)


class Images(unittest.TestCase):
    """The mapping of our missions to GTABase.com's pictures (tools/gen_missionimages.py map)."""
    @classmethod
    def setUpClass(cls):
        cls.m = json.loads(MAPPING.read_text(encoding='utf-8'))

    def test_every_mapped_id_exists_and_no_picture_twice(self):
        got = self.m['missions']
        self.assertTrue(set(got) <= set(MS.BY_ID))
        for k in ('image', 'slug'):
            vals = [x[k] for x in got.values()]
            self.assertEqual(len(vals), len(set(vals)), k)
        for mid, x in got.items():
            self.assertEqual(x['title'], MS.BY_ID[mid]['title'])
            self.assertRegex(mid, r'^[a-z0-9_]+$')
            self.assertRegex(x['image'], r'^[a-z0-9-]+$')

    def test_every_mission_accounted_for(self):
        got, un, no = set(self.m['missions']), set(self.m['unmatched']), set(self.m['noImage'])
        self.assertEqual(got | un | no, set(MS.BY_ID))
        self.assertFalse(got & un or got & no or un & no)
        self.assertIn('ant_recov', un)                         # GTABase's Dubious Provenance is the chapter 3 one only
        self.assertEqual(self.m['missions']['ant_intro']['slug'], 'dubious-provenance')
        self.assertEqual(self.m['missions']['cti_pil_rd_bc_parent']['slug'], 'clean-up-after-donnie')   # findings' rename
        self.assertEqual(self.m['source']['url'], CREDIT_URL)

    @unittest.skipUnless((STAGED / 'manifest.json').exists(), 'the staged pictures are not on this machine')
    def test_staged_pictures(self):
        man = json.loads((STAGED / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(man['format'], 'save-garage-missions-art/1')
        self.assertEqual(set(man['chapters']), {'1', '2', '3', '4', '5'})
        self.assertEqual(set(man['missions']), set(self.m['missions']))
        self.assertEqual(man['credit']['url'], CREDIT_URL)
        for mid, x in man['missions'].items():
            self.assertEqual(x['file'], f'missions/m/{mid}.webp')
            p = STAGED / 'm' / f'{mid}.webp'
            self.assertTrue(p.is_file(), mid)
            self.assertLessEqual(x['w'], 640)
            self.assertEqual(p.read_bytes()[8:12], b'WEBP')


class Words(unittest.TestCase):
    def test_strings_in_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in GONE:
                self.assertNotIn(k, d, code)                         # no stale entry left behind
            for k in NEW + NEW_CREDITS:
                with self.subTest(lang=code, k=k[:40]):
                    v = d.get(k)
                    self.assertTrue(v and v.strip())
                    self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', v)))
                    self.assertNotIn('—', v)
                    self.assertNotIn('–', v)

    def test_every_new_word_is_on_the_page(self):
        block = APP[APP.index('  // ---- Missions (1.62.0'):APP.index('  // ---- after the edit view renders')]
        for k in NEW:
            if k == 'Missions':
                continue
            probe = k.split('{')[0].strip() or k.split('}')[-1].strip()
            self.assertIn(probe[:30].replace('’', '’'), block, k)
        for k in NEW_CREDITS:
            self.assertIn(k, APP[APP.index('  function viewCredits()'):APP.index('  // ---- Help (issue #31)')])

    def test_no_em_dash(self):
        block = APP[APP.index('  // ---- Missions (1.62.0'):APP.index('  // ---- after the edit view renders')]
        self.assertNotIn('—', block)
        css = (ROOT / 'ui' / 'styles.css').read_text(encoding='utf-8')
        self.assertNotIn('—', css[css.index('1.62.0 Missions'):])


if __name__ == '__main__':
    unittest.main()
