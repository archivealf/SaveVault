"""The update prompt (1.49.0): a release's notes for the page, Update and restart (a version the user chooses, which
installs even with automatic updates off), Skip this version, and the endpoints behind them. Nothing here reaches a
network: GitHub's answer comes from a stand-in fetcher and the download from a stand-in stage()."""
import email.message
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import bootstrap
import updater

CURRENT, NEXT = '1.48.0', '1.49.0'
ASSET = updater.ASSETS['linux'].format(v=NEXT)
NOTES = ('Save Garage 1.49.0 adds a proper update prompt.\r\n\r\n### Updates\r\n- **Update and restart** in one click.\r\n'
         '- Release notes ‮right here‬.\x07\r\n')


def release(version=NEXT, body=NOTES, name='Save Garage 1.49.0', **kw):
    rel = {'tag_name': 'v' + version, 'draft': False, 'prerelease': False, 'name': name, 'body': body,
           'assets': [{'name': n, 'size': 1000, 'state': 'uploaded'} for n in (ASSET, updater.SUMS, updater.SIG)]}
    rel.update(kw)
    return rel


class Fetch:
    """Answers the releases/latest request with `rel` (an UpdateError to fail it)."""

    def __init__(self, rel):
        self.rel, self.calls = rel, 0

    def get(self, url, limit, timeout, accept='*/*', **kw):
        self.calls += 1
        if isinstance(self.rel, Exception):
            raise self.rel
        return json.dumps(self.rel).encode()


class TmpLayout(updater.Layout):
    """A Linux release build whose data folder is a temporary one."""

    def __init__(self, data, mode='install', why=None):
        super().__init__(Path(data), mode=mode, why=why, flavour='linux', install=Path(data),
                         build={'version': CURRENT, 'flavour': 'linux'}, desktop=True)
        self._data = Path(data)

    @property
    def data(self):
        return self._data


def write_staged(update_dir, version=NEXT):
    d = Path(update_dir) / 'staged'
    d.mkdir(parents=True, exist_ok=True)
    (d / 'staged.json').write_text(json.dumps({'version': version, 'flavour': 'linux', 'asset': ASSET, 'sha256': '0' * 64,
                                               'build': {'version': version}, 'files': {'SaveGarage/SaveGarage': 'a' * 64},
                                               'staged': int(time.time()), 'attempts': 0}))


class FakeStage:
    """Stands in for updater.stage(): records the call, can look at stop() half way, and stages the version."""

    def __init__(self, result='ready', error=None, during=None):
        self.result, self.error, self.during, self.calls, self.stopped = result, error, during, 0, None

    def __call__(self, fetch, source, layout, rel, update_dir, progress=None, key=None, stop=None, phase=None):
        self.calls += 1
        if progress:
            progress(500)
        if self.during:
            self.during()
        self.stopped = bool(stop and stop())
        if self.stopped:
            raise updater.UpdateError('cancelled')
        if phase:
            phase('verify')
        if self.error:
            raise updater.UpdateError(self.error)
        write_staged(update_dir, rel['version'])
        return self.result


class Notes(unittest.TestCase):
    def test_clean_text(self):
        self.assertEqual(updater.clean_text(None, 100), ('', False))
        self.assertEqual(updater.clean_text(['x'], 100), ('', False))
        self.assertEqual(updater.clean_text('a\r\nb\rc', 100), ('a\nb\nc', False))
        # control characters and text-direction overrides go; tabs and line ends stay
        self.assertEqual(updater.clean_text('x\x00y\x1b[31m‮evil⁦‏\tz﻿', 100), ('xy[31mevil\tz', False))
        self.assertEqual(updater.clean_text('  Save   Garage\n1.49.0 ', 100, one_line=True), ('Save Garage 1.49.0', False))

    def test_long_notes_are_cut_at_a_line_end(self):
        text = '\n'.join('- line %03d with some words in it' % i for i in range(1000))
        out, cut = updater.clean_text(text, 2000)
        self.assertTrue(cut)
        self.assertLessEqual(len(out), 2000)
        self.assertTrue(text.startswith(out))
        self.assertTrue(out.endswith('in it'))
        one, cut = updater.clean_text('x' * 5000, 2000)                 # no line end to cut at
        self.assertEqual((len(one), cut), (2000, True))

    def test_latest_release_carries_the_notes_as_plain_text(self):
        rel = updater.latest_release(Fetch(release()), updater.Source())
        self.assertEqual(rel['version'], NEXT)
        self.assertEqual(rel['title'], 'Save Garage 1.49.0')
        self.assertEqual(rel['notes'], 'Save Garage 1.49.0 adds a proper update prompt.\n\n### Updates\n- **Update and '
                                       'restart** in one click.\n- Release notes right here.')
        self.assertFalse(rel['cut'])
        for bad in (None, 42, {'x': 1}):                                # anything but text: no notes, the check still works
            rel = updater.latest_release(Fetch(release(body=bad, name=bad)), updater.Source())
            self.assertEqual((rel['version'], rel['title'], rel['notes']), (NEXT, '', ''))
        rel = updater.latest_release(Fetch(release(body='y' * (updater.NOTES_LIMIT + 50))), updater.Source())
        self.assertEqual((len(rel['notes']), rel['cut']), (updater.NOTES_LIMIT, True))

    def test_the_updater_keeps_the_notes_of_a_newer_release_only(self):
        with tempfile.TemporaryDirectory() as td:
            u = updater.Updater(CURRENT, TmpLayout(td, mode='notify', why='checkout'), fetch=Fetch(release()))
            self.assertIsNone(u.notes()['version'])
            u.check(manual=True)
            n = u.notes()
            self.assertEqual((n['version'], n['title'], n['cut']), (NEXT, 'Save Garage 1.49.0', False))
            self.assertIn('**Update and restart**', n['notes'])
            self.assertEqual(n['url'], 'https://github.com/NotHGM/save-garage/releases/tag/v1.49.0')
            u.fetch = Fetch(release(version=CURRENT))                   # this version is the latest: nothing to show
            u.check(manual=True)
            self.assertIsNone(u.notes()['version'])


class Choices(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.layout = TmpLayout(self.td.name)
        self.upd = Path(self.td.name) / 'update'

    def make(self, **kw):
        return updater.Updater(CURRENT, self.layout, fetch=Fetch(release()), **kw)

    def test_with_automatic_updates_off_nothing_downloads_until_the_user_chooses(self):
        u, stage = self.make(auto=False), FakeStage()
        with mock.patch.object(updater, 'stage', stage):
            u.check(manual=True)
            p = u.public()
            self.assertEqual((p['status'], p['latest'], p['action'], p['chosen']), ('available', NEXT, 'install', None))
            self.assertEqual(stage.calls, 0)
            self.assertFalse(u.ready())
            self.assertIsNone(u.install_now())
            self.assertTrue(u.manual and u.want)
            u.check(manual=True)
        p = u.public()
        self.assertEqual(stage.calls, 1)
        self.assertEqual((p['status'], p['action'], p['chosen'], p['phase']), ('ready', 'restart', NEXT, None))
        self.assertTrue(u.ready())                                      # off, but chosen: Restart installs it
        u.set_auto(False)                                               # turning it off again keeps the user's choice
        self.assertTrue((self.upd / 'staged' / 'staged.json').is_file())
        self.assertEqual(u.public()['status'], 'ready')

    def test_turning_updates_off_still_drops_what_they_downloaded_on_their_own(self):
        u = self.make(auto=True)
        with mock.patch.object(updater, 'stage', FakeStage()):
            u.check()
        self.assertEqual((u.public()['status'], u.public()['chosen']), ('ready', None))
        u.set_auto(False)
        self.assertFalse((self.upd / 'staged').exists())
        self.assertEqual(u.public()['status'], 'available')
        self.assertFalse(u.ready())

    def test_update_and_restart_while_it_downloads_marks_that_version(self):
        u = self.make(auto=True)
        u.st.update(status='downloading', latest=NEXT, progress=10, total=1000)
        self.assertIsNone(u.install_now())
        self.assertEqual(u.chosen, NEXT)
        self.assertFalse(u.want)                                        # no second download

    def test_a_skipped_version_is_not_downloaded_on_its_own(self):
        u, stage = self.make(auto=True, skip=NEXT), FakeStage()
        with mock.patch.object(updater, 'stage', stage):
            u.check()
            p = u.public()
            self.assertEqual((p['status'], p['skip'], p['action']), ('available', NEXT, 'install'))
            self.assertEqual(stage.calls, 0)
            u.install_now()                                             # but the user can still choose it
            u.check(manual=True)
        self.assertEqual((stage.calls, u.public()['status'], u.chosen), (1, 'ready', NEXT))

    def test_skipping_drops_a_staged_copy_and_ends_its_download(self):
        u = self.make(auto=True)
        with mock.patch.object(updater, 'stage', FakeStage()):
            u.check()
        self.assertTrue(u.ready())
        u.set_skip(NEXT)
        self.assertFalse((self.upd / 'staged').exists())
        self.assertEqual((u.public()['status'], u.ready()), ('available', False))
        u.set_skip(None)
        self.assertIsNone(u.skip)
        # skipped half way through a download: stage's stop() says so and it ends
        u2, stage = self.make(auto=True), FakeStage()
        stage.during = lambda: u2.set_skip(NEXT)
        with mock.patch.object(updater, 'stage', stage):
            u2.check()
        self.assertTrue(stage.stopped)
        self.assertEqual(u2.public()['status'], 'available')
        self.assertFalse((self.upd / 'staged').exists())

    def test_skipping_a_chosen_version_takes_the_choice_back(self):
        u = self.make(auto=False)
        u.check(manual=True)
        u.install_now()
        with mock.patch.object(updater, 'stage', FakeStage()):
            u.check(manual=True)
        self.assertEqual(u.chosen, NEXT)
        u.set_skip(NEXT)
        self.assertIsNone(u.chosen)
        self.assertFalse(u.ready())

    def test_a_staged_skipped_version_is_dropped_at_start_up(self):
        write_staged(self.upd)
        u = self.make(auto=True, skip=NEXT)
        self.assertFalse((self.upd / 'staged').exists())
        self.assertEqual(u.public()['status'], 'idle')

    def test_a_failed_download_can_be_tried_again(self):
        u = self.make(auto=False)
        u.check(manual=True)
        u.install_now()
        with mock.patch.object(updater, 'stage', FakeStage(error='bad_checksum')):
            u.check(manual=True)
        p = u.public()
        self.assertEqual((p['status'], p['error'], p['action']), ('failed', 'bad_checksum', 'install'))
        self.assertIsNone(u.install_now())                               # Try again
        with mock.patch.object(updater, 'stage', FakeStage()):
            u.check(manual=True)
        self.assertEqual(u.public()['status'], 'ready')

    def test_what_this_copy_cannot_install_offers_the_download_page(self):
        u = updater.Updater(CURRENT, TmpLayout(self.td.name, mode='notify', why='checkout'), fetch=Fetch(release()))
        u.check(manual=True)
        self.assertEqual((u.public()['status'], u.public()['action']), ('available', 'download'))
        self.assertEqual(u.install_now(), 'not_installable')
        # a version the bootstrap gave up on, or one that needs a new Python runtime
        (self.upd).mkdir(parents=True, exist_ok=True)
        updater.write_json(self.upd / 'state.json', {'failed': {'version': NEXT, 'reason': 'start_failed'}})
        u = self.make(auto=True)
        self.assertEqual((u.public()['status'], u.public()['action']), ('failed', 'download'))
        self.assertEqual(u.install_now(), 'not_installable')
        updater.write_json(self.upd / 'state.json', {'manual': NEXT})
        u = self.make(auto=True)
        u.check(manual=True)
        self.assertEqual((u.public()['error'], u.public()['action']), ('runtime', 'download'))

    def test_nothing_newer_nothing_to_install(self):
        u = updater.Updater(CURRENT, self.layout, fetch=Fetch(release(version=CURRENT)))
        u.check(manual=True)
        self.assertEqual((u.public()['status'], u.public()['action']), ('current', None))
        self.assertEqual(u.install_now(), 'no_update')

    def test_the_phase_shows_the_checks_after_the_download(self):
        u, seen = self.make(auto=True), []

        def stage(fetch, source, layout, rel, update_dir, progress=None, key=None, stop=None, phase=None):
            seen.append(u.public()['phase'])
            phase('verify')
            seen.append(u.public()['phase'])
            write_staged(update_dir)
            return 'ready'
        with mock.patch.object(updater, 'stage', stage):
            u.check()
        self.assertEqual(seen, ['download', 'verify'])
        self.assertIsNone(u.public()['phase'])


class Restart(unittest.TestCase):
    def run_restart(self, chosen):
        got = {}

        def execve(path, cmd, env):
            got['env'] = env
            raise SystemExit
        with mock.patch.object(updater.os, 'execve', execve), mock.patch.object(updater.os, 'name', 'posix'), \
                mock.patch.dict(os.environ, {updater.CHOSEN_ENV: 'stale'}):
            with self.assertRaises(SystemExit):
                updater.restart_process(chosen=chosen)
        return got['env']

    def test_the_chosen_version_goes_to_the_next_start(self):
        self.assertEqual(self.run_restart(NEXT).get(updater.CHOSEN_ENV), NEXT)
        self.assertNotIn(updater.CHOSEN_ENV, self.run_restart(None))
        self.assertNotIn(updater.CHOSEN_ENV, self.run_restart('../x'))


class Bootstrap(unittest.TestCase):
    """bootstrap._run installs a staged update with automatic updates on, or when it is the version the user chose; a
    skipped version only when chosen."""

    def run_boot(self, config, chosen=None):
        with tempfile.TemporaryDirectory() as td:
            layout = TmpLayout(td)
            write_staged(Path(td) / 'update')
            (Path(td) / 'config.json').write_text(json.dumps(config))
            env = {updater.CHOSEN_ENV: chosen} if chosen else {}
            installs = []
            with mock.patch.object(updater, 'detect', return_value=layout), \
                    mock.patch.object(bootstrap, 'installed_version', return_value=CURRENT), \
                    mock.patch.object(bootstrap, '_recover', return_value=None), \
                    mock.patch.object(bootstrap, '_install', lambda *a: installs.append(a[2]['version'])), \
                    mock.patch.object(updater, 'others_running', return_value=False), \
                    mock.patch.object(bootstrap, 'port_free', return_value=True), \
                    mock.patch.dict(os.environ, env):
                os.environ.pop(updater.TRIAL_ENV, None)
                try:
                    bootstrap._run(ROOT)
                finally:
                    updater.release_run_lock()
                self.assertNotIn(updater.CHOSEN_ENV, os.environ)        # never passed on
            return installs, (Path(td) / 'update' / 'staged').exists()

    def test_automatic_updates_on(self):
        self.assertEqual(self.run_boot({}), ([NEXT], True))

    def test_automatic_updates_off(self):
        self.assertEqual(self.run_boot({'autoUpdate': False}), ([], False))
        self.assertEqual(self.run_boot({'autoUpdate': False}, chosen=NEXT), ([NEXT], True))
        self.assertEqual(self.run_boot({'autoUpdate': False}, chosen='1.50.0'), ([], False))   # another version

    def test_skipped_version(self):
        self.assertEqual(self.run_boot({'skipVersion': NEXT}), ([], False))
        self.assertEqual(self.run_boot({'skipVersion': '1.48.5'}), ([NEXT], True))
        self.assertEqual(self.run_boot({'skipVersion': NEXT, 'autoUpdate': False}, chosen=NEXT), ([NEXT], True))


class Endpoints(unittest.TestCase):
    """POST /api/update/install, /api/update/settings {"skip"}, GET /api/update/notes."""

    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app

    def request(self, method, path, body=None):
        app = self.app
        data = json.dumps(body or {}).encode() if method == 'POST' else b''
        h = app.H.__new__(app.H)
        h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
        h.requestline = '%s %s HTTP/1.1' % (method, path)
        h.headers = email.message.Message()
        h.headers['Host'] = 'localhost'
        if method == 'POST':
            h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
        h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
        (h.do_POST if method == 'POST' else h.do_GET)()
        head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
        return int(head.split()[1]), json.loads(answer)

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        app = self.app
        self.u = updater.Updater(CURRENT, TmpLayout(self.td.name), auto=False, fetch=Fetch(release()))
        for p in (mock.patch.object(app, 'UPDATER', self.u), mock.patch.object(app, 'DATA', Path(self.td.name)),
                  mock.patch.dict(app.CFG, {}), mock.patch.dict(app.STATE, {'localEdit': False, 'console': None})):
            p.start()
            self.addCleanup(p.stop)

    def config(self):
        return json.loads((Path(self.td.name) / 'config.json').read_text())

    def test_notes(self):
        self.assertEqual(self.request('GET', '/api/update/notes')[1]['version'], None)
        self.u.check(manual=True)
        status, n = self.request('GET', '/api/update/notes')
        self.assertEqual((status, n['version'], n['title']), (200, NEXT, 'Save Garage 1.49.0'))
        self.assertNotIn('‮', n['notes'])

    def test_install(self):
        self.assertEqual(self.request('POST', '/api/update/install'), (409, {'error': 'no_update', 'detail': ''}))
        self.u.check(manual=True)
        with mock.patch.object(self.u, 'wake') as wake:
            status, state = self.request('POST', '/api/update/install')
        self.assertEqual((status, state['status'], state['latest'], state['auto']), (200, 'checking', NEXT, False))
        wake.set.assert_called_once()
        self.assertTrue(self.u.want)
        # a file open on its own: still allowed (it writes nothing of the save)
        with mock.patch.dict(self.app.STATE, {'localEdit': True}), mock.patch.object(self.u, 'wake'):
            self.assertEqual(self.request('POST', '/api/update/install')[0], 200)
        self.u.layout.mode = 'notify'
        self.assertEqual(self.request('POST', '/api/update/install')[1]['error'], 'not_installable')

    def test_skip_setting(self):
        status, state = self.request('POST', '/api/update/settings', {'skip': NEXT})
        self.assertEqual((status, state['skip']), (200, NEXT))
        self.assertEqual(self.config(), {'skipVersion': NEXT})
        self.assertEqual(self.u.skip, NEXT)
        status, state = self.request('POST', '/api/update/settings', {'skip': None})
        self.assertEqual((status, state['skip']), (200, None))
        self.assertEqual(self.config(), {})
        status, state = self.request('POST', '/api/update/settings', {'auto': True, 'skip': NEXT})
        self.assertEqual((state['auto'], state['skip']), (True, NEXT))
        self.assertEqual(self.config(), {'skipVersion': NEXT, 'autoUpdate': True})
        for bad in ({'skip': '1.49'}, {'skip': '../../x'}, {'skip': 149}, {'auto': 'yes'}, {}):
            self.assertEqual(self.request('POST', '/api/update/settings', bad)[1]['error'], 'bad_request', bad)
        self.assertEqual(self.config(), {'skipVersion': NEXT, 'autoUpdate': True})


if __name__ == '__main__':
    unittest.main()
