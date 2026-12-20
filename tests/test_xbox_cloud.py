"""Synthetic cloud protocol and editor round trips; never contacts Xbox or uses player data."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'vendor'))
import app
import xboxsave as X
from xbox_cloud import backup, uploads, workspaces
from xbox_cloud.common import GTA6_TITLE_ID, ToolError, require_gta6
from xbox_cloud.controller import Controller, gta_vi
from xbox_cloud import discovery, native_bridge, transport
from test_xboxsave import KEYS, sample_jsav, template, jsav_like, section, SCRIPT
from test_money_cash import save as cash_save


def story_jsav(cash=12):
    ents, secs, _, _, _ = app.money._load(cash_save((cash, 34)))
    return jsav_like([(e[0], text) for e, text in zip(ents, secs)],
                     [(app.money.SEC_LEDGER, section(SCRIPT, app.money.SEC_LEDGER, {'$0x45a134ec': {}}))])


class MemoryStorage:
    def __init__(self):
        self.target = {'xuid': '1000', 'title_id': GTA6_TITLE_ID, 'scid': '00000000-0000-0000-0000-00007952987a',
                       'pfn': 'Example.Game_0000000000000', 'name': 'Grand Theft Auto VI'}
        self.identity = SimpleNamespace(xuid='1000', validate=lambda: None)
        self.http = SimpleNamespace(audit=SimpleNamespace(environment='mock'), mock=True, close=lambda: None)
        self.objects, self.entries, self.versions, self.writes = {}, {}, {}, []
        self.locked = False
        for slot, percent in [('SARC0003', 53.46), ('SARC0015', 99.0)]:
            raw = X.encode(story_jsav(), template(X.XBOX, slot=slot, percent=percent), KEYS)
            self.add(slot + ',savedGame', {X.BLOB_DATA: raw, X.BLOB_HEADER: X.save_game_header(raw), 'unknown': b'untouched'})

    def add(self, name, files):
        atoms = []
        for k, data in files.items():
            ident = str(uuid.uuid4()).upper() + ',binary'
            self.objects[ident] = data
            atoms.append({'name': k, 'atom': ident, 'size': len(data)})
        self.entries[name] = {'atoms': atoms, 'untouchedField': {'future': [1, 2]}}
        self.versions[name] = 1

    def list_containers(self):
        return ([{'fileName': n, 'displayName': n, 'etag': str(self.versions[n])} for n in self.entries], [])

    def manifest(self, name):
        m = copy.deepcopy(self.entries[name])
        return m, SimpleNamespace(content=json.dumps(m).encode(), headers={'etag': str(self.versions[name])})

    def download(self, atom):
        return self.objects[atom]

    def acquire_lock(self):
        self.locked = True

    def release_lock(self, uploaded=False):
        self.locked = False

    def upload_atom(self, ident, raw, progress):
        self.objects[ident + ',binary'] = raw

    def update(self, container, manifest, etag):
        name = container['fileName']
        if str(self.versions[name]) != etag:
            raise ToolError('stale version')
        self.entries[name] = copy.deepcopy(manifest)
        self.versions[name] += 1
        self.writes.append(name)


class CloudRoundTrips(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.old_state, self.old_job, self.old_previous = copy.deepcopy(app.STATE), copy.deepcopy(app.JOB), dict(app.LOCAL_PREVIOUS)
        self.patches = [patch.object(app, 'DATA', self.data), patch.object(app, 'xbox_keys', lambda: KEYS)]
        for p in self.patches:
            p.start()
        app.STATE.update(localEdit=False, session=None, slots=[], user=None, xboxCloudSession=None)
        app.JOB.update(status='idle')
        app.LOCAL_PREVIOUS.clear()
        self.c = Controller(app)
        self.c.storage = MemoryStorage()

    def tearDown(self):
        self.c.close()
        app.STATE.clear(); app.STATE.update(self.old_state)
        app.JOB.clear(); app.JOB.update(self.old_job)
        app.LOCAL_PREVIOUS.clear(); app.LOCAL_PREVIOUS.update(self.old_previous)
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_download_progress_pairing_and_editor_context(self):
        app.STATE['session'] = 'previous-playstation-session'
        self.c.download()
        self.assertEqual([s['percent'] for s in self.c.saves], [53.46, 99])
        self.c.open_editor()
        self.assertEqual(len(app.STATE['slots']), 2)
        self.assertTrue(app.STATE['localEdit'])
        self.assertFalse(app.is_ps5_session())
        self.assertNotIn('sidemissions', dict(app.completion_readers(b'')))
        self.assertEqual(app.STATE['slots'][1]['percent'], 99)
        self.c.leave_editor()
        self.assertEqual(app.STATE['session'], 'previous-playstation-session')
        self.c.open_editor()
        self.assertTrue(self.c.public()['editorActive'])

    def change_moderate_save(self):
        self.c.download()
        save = self.c.saves[0]
        raw = X.encode(story_jsav(20), template(X.XBOX, percent=53.46), KEYS)
        (self.c.batch / save['dataPath']).write_bytes(raw)
        return save, raw

    def test_upload_readback_restore_and_unselected_container(self):
        s, raw = self.change_moderate_save()
        untouched = copy.deepcopy(self.c.storage.entries['SARC0015,savedGame'])
        self.c.upload()
        self.assertEqual(self.c.transfer['status'], 'verified')
        self.assertTrue(self.c.public()['canRestore'])
        self.assertEqual(self.c.storage.writes, [s['container']])
        self.assertEqual(self.c.storage.entries['SARC0015,savedGame'], untouched)
        self.assertEqual(self.c.storage.entries[s['container']]['untouchedField'], {'future': [1, 2]})
        self.c.upload(restore=True)
        self.assertEqual(self.c.storage.writes, [s['container'], s['container']])
        manifest, _ = self.c.storage.manifest(s['container'])
        original = (self.c.batch / s['original']).read_bytes()
        data = next(a for a in manifest['atoms'] if a['name'] == X.BLOB_DATA)
        self.assertEqual(self.c.storage.download(data['atom']), original)
        self.assertFalse(self.c.storage.locked)

    def test_changed_cloud_refused_before_any_write(self):
        self.change_moderate_save()
        self.c.storage.versions[self.c.saves[0]['container']] += 1
        with self.assertRaises(ToolError):
            self.c.upload()
        self.assertEqual(self.c.storage.writes, [])
        self.assertEqual(self.c.transfer['status'], 'error')
        self.assertFalse(self.c.storage.locked)

    def test_mismatched_account_refused(self):
        self.change_moderate_save()
        self.c.storage.identity.xuid = '1001'
        with self.assertRaises(ToolError):
            self.c.upload()
        self.assertEqual(self.c.storage.writes, [])

    def test_wrong_slot_and_tampered_backup_refused(self):
        s, _ = self.change_moderate_save()
        wrong = X.encode(sample_jsav(), template(X.XBOX, slot='SARC0010'), KEYS)
        (self.c.batch / s['dataPath']).write_bytes(wrong)
        with self.assertRaisesRegex(ToolError, 'xbox_slot_mismatch'):
            self.c.upload()
        self.assertEqual(self.c.storage.writes, [])
        (self.c.batch / s['original']).write_bytes(b'tampered')
        with self.assertRaises(ToolError):
            backup.verify(self.c.batch)

    def test_latest_download_only_and_unique_timestamp(self):
        self.c.download(); first = self.c.batch
        self.c.download(); second = self.c.batch
        self.assertNotEqual(first, second)
        self.assertTrue((first / 'backup.json').is_file())
        self.assertEqual(len(self.c.public()['saves']), 2)

    def test_prepared_import_preserves_other_saved_edits(self):
        self.c.download()
        self.c.open_editor()
        slot = app.STATE['slots'][0]
        item = slot['items'][0]
        app.job_patch(slot['file'], {'money': [{'inv':item['inv'], 'idx':item['idx'], 'value':item['value'], 'newValue':20}]})
        prepared = X.encode(story_jsav(50), template(X.XBOX, slot='SARC0015'), KEYS)
        self.c.import_prepared(self.c.saves[1]['container'], prepared)
        self.assertIsNone(self.c.editor)
        first, _ = X.decode((self.c.batch / self.c.saves[0]['dataPath']).read_bytes(), KEYS)
        self.assertEqual(app.money.scan(first)['items'][0]['value'], 20)
        self.assertEqual(len(self.c.prepare_edits()), 2)

    def test_repeated_local_backup_uses_distinct_timestamp_folders(self):
        self.c.download()
        result = SimpleNamespace(returncode=0, stdout=str(self.data/'exports'))
        with patch('xbox_cloud.controller.subprocess.run', return_value=result) as run, \
                patch('xbox_cloud.native_bridge.powershell', return_value='C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'):
            self.c.choose_backup(); first = self.c.exported
            self.c.choose_backup(); second = self.c.exported
        self.assertNotEqual(first, second)
        self.assertEqual(run.call_args[0][0][0], 'C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe')
        self.assertTrue((first/'backup.json').exists())
        self.assertTrue((second/'backup.json').exists())

    def test_partial_upload_has_prewrite_restore(self):
        self.change_moderate_save()
        original = self.c.storage.update
        def uncertain(*args):
            original(*args)
            raise ToolError('connection lost after index write')
        with patch.object(self.c.storage, 'update', uncertain):
            with self.assertRaises(ToolError):
                self.c.upload()
        self.assertTrue(self.c.public()['canRestore'])
        self.assertEqual(self.c.transfer['status'], 'error')
        self.c.upload(restore=True)
        self.assertEqual(self.c.transfer['status'], 'verified')

    def test_local_backup_preserves_original_and_edited_files(self):
        self.change_moderate_save()
        self.c.prepare_edits()
        dest = workspaces.copy_workspace(self.c.batch, self.data / 'copy')
        self.assertEqual(backup.verify(dest), backup.verify(self.c.batch))
        self.assertEqual(workspaces.describe(dest), workspaces.describe(self.c.batch))

    def test_exact_game_selection(self):
        for name in ('Grand Theft Auto VI', 'GTA 6', 'Grand Theft Auto 6'):
            self.assertTrue(gta_vi(name))
        for name in ('Grand Theft Auto V', 'GTA Online', 'GTA VI fan trailer'):
            self.assertFalse(gta_vi(name))


ROOT = Path(__file__).resolve().parents[1]
SCID = '00000000-0000-0000-0000-00007952987a'
STORE = 'https://titlestorage.xboxlive.com/connectedstorage/users/xuid(1000)/scids/' + SCID


class FakeBroker:
    """Answers like the native broker, keeping what it was asked; never starts PowerShell or contacts anything."""
    def __init__(self, titles=()):
        self.state = {'xuid': '1000', 'gamertag': 'Tester', 'server_profile_verified': True}
        self.target = {'xuid': '1000'}
        self.stream = object()
        self.sent, self.titles = [], list(titles)

    def exchange(self, payload):
        self.sent.append(payload)
        body = json.dumps({'titles': self.titles}).encode() if 'titlehub' in payload['url'] else b'{}'
        import base64
        return {'status': 200, 'headers': {'ETag': '"1"'}, 'body_base64': base64.b64encode(body).decode()}

    def close(self):
        self.stream = None


class SecurityFixes(unittest.TestCase):
    """The changes made while reviewing pull request #120."""

    def test_only_gta6_is_a_target(self):
        good = {'title_id': GTA6_TITLE_ID, 'scid': SCID}
        self.assertIs(require_gta6(good), good)
        for bad in ({'title_id': '2000', 'scid': SCID}, {'title_id': GTA6_TITLE_ID, 'scid': str(uuid.UUID(int=1))}, {}):
            with self.assertRaisesRegex(ToolError, 'xbox_game_missing'):
                require_gta6(bad)

    def test_discovery_keeps_gta6_only(self):
        gta = {'titleId': GTA6_TITLE_ID, 'name': 'Grand Theft Auto VI', 'scid': SCID, 'pfn': 'RockstarGamesInc.28872443D20A7_k2ss7vbb13xte'}
        other = {'titleId': '1234', 'name': 'GTA VI', 'scid': str(uuid.UUID(int=2)), 'pfn': 'Other.Game_abc'}
        fake = {'titleId': '99', 'name': 'Grand Theft Auto VI', 'scid': '00000000-0000-0000-0000-000000000099', 'pfn': 'Fake.Game_abc'}
        games = discovery.discover(FakeBroker([other, gta, fake]))
        self.assertEqual([g['id'] for g in games], [GTA6_TITLE_ID])
        self.assertEqual(games[0]['target']['xuid'], '1000')

    def test_addresses_allowlist(self):
        self.assertEqual(transport.check_url(STORE + '?maxItems=100'), 'broker')
        self.assertEqual(transport.check_url(STORE + '/atoms/X?commit=true&continuationToken=ab%2Fcd'), 'broker')
        self.assertEqual(transport.check_url('https://abc123.blob.core.windows.net/c/x?sv=1&sig=a%2Fb%2B%3D&comp=block'), 'blob')
        for bad in (STORE + '/../../scids/other', STORE + '/%2e%2e/x', STORE + '/a%2Fb', STORE + '#x', STORE + '\\x',
                    'http://titlestorage.xboxlive.com/connectedstorage/x', 'https://titlestorage.xboxlive.com:444/connectedstorage/x',
                    'https://u@titlestorage.xboxlive.com/connectedstorage/x', 'https://titlestorage.xboxlive.com/other',
                    'https://profile.xboxlive.com/users/me', 'https://evil.example/connectedstorage/x',
                    'https://blob.core.windows.net.evil.example/x', 'https://a.b.blob.core.windows.net/x', 'https://example.com/'):
            with self.assertRaises(ToolError, msg=bad):
                transport.check_url(bad)

    def test_transport_routes_and_strips_credentials(self):
        broker, direct = FakeBroker(), []
        t = transport.Transport(broker, direct=lambda *a: direct.append(a) or transport.Response(201, {}, b''))
        r = t.request('GET', STORE + '/SARC0003,savedGame', stage='ReadManifest',
                      headers={'Authorization': 'x', 'Signature': 'y', 'Cookie': 'z', 'x-xbl-pfn': 'p'})
        self.assertEqual(r.headers['etag'], '"1"')
        self.assertEqual(broker.sent[0]['headers'], {'x-xbl-pfn': 'p'})
        t.request('PUT', 'https://abc123.blob.core.windows.net/c/x?sig=a', stage='UploadBlocks', data=b'1', expected=(201,))
        self.assertEqual(len(direct), 1)
        self.assertEqual(len(broker.sent), 1)
        with self.assertRaises(ToolError):
            t.request('GET', 'https://example.com/', stage='x')
        self.assertEqual((len(direct), len(broker.sent)), (1, 1))      # refused before anything was sent

    def test_storage_refuses_other_titles_and_blob_hosts(self):
        from xbox_cloud.storage import Storage
        ident = SimpleNamespace(xuid='1000', validate=lambda: None, sandbox='RETAIL', relying_party='', signer=None,
                                device_present=None, token=SimpleNamespace(authorization_header=lambda: 'm'))
        target = {'xuid': '1000', 'title_id': GTA6_TITLE_ID, 'scid': SCID, 'pfn': 'P.Q_r'}
        with self.assertRaises(ToolError):
            Storage(transport.Transport(FakeBroker()), ident, dict(target, title_id='2000'))
        s = Storage(transport.Transport(FakeBroker()), ident, target)
        for uri in ('https://evil.example/x', 'http://abc.blob.core.windows.net/x', 'https://abc.blob.core.windows.net.evil.example/x'):
            s.http = SimpleNamespace(request=lambda *a, uri=uri, **k: transport.Response(200, {}, json.dumps({'blobUri': uri}).encode()))
            with self.assertRaisesRegex(ToolError, 'Untrusted BlobUri'):
                s.get_uri('A', 1)

    def test_broker_command_line(self):
        with tempfile.TemporaryDirectory() as root:
            exe = Path(root) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b'')
            with patch.dict('os.environ', {'SystemRoot': root}):
                cmd = native_bridge.broker_command('C:/sg/launch.ps1', 'C:/d/target.json', 'C:/d/state.json', 'XboxSaveTransfer-' + 'a' * 32)
                self.assertEqual(cmd[0], str(exe))                     # by full path, never found on PATH or in the current folder
                self.assertNotIn('-Command', cmd)
                for args in (('C:/sg/launch.ps1', 'C:/d"x/target.json', 'C:/d/state.json', 'XboxSaveTransfer-' + 'a' * 32),
                             ('C:/sg/launch.ps1', 'C:/d/target.json', 'C:/d/state.json', 'XboxSaveTransfer-x" -Command y')):
                    with self.assertRaises(ToolError):
                        native_bridge.broker_command(*args)

    def test_broker_scripts(self):
        broker = (ROOT / 'engine/xbox_cloud/windows/native_storage_broker.ps1').read_text('utf-8')
        launch = (ROOT / 'engine/xbox_cloud/windows/launch_xbox_app_broker.ps1').read_text('utf-8')
        for text in (broker, launch):
            self.assertIn("ValidatePattern('^XboxSaveTransfer-[0-9a-f]{32}$')", text)
            for word in ('Invoke-WebRequest', 'Invoke-RestMethod', 'DownloadString', 'DownloadFile', 'Start-BitsTransfer',
                         'RunAs', 'Set-ExecutionPolicy', 'ScheduledTask', 'New-ItemProperty', 'Set-ItemProperty', 'CurrentVersion\\Run',
                         'New-Service', 'Add-MpPreference', 'Invoke-Expression', 'iex ', 'EncodedCommand'):
                self.assertNotIn(word, text)
        self.assertIn('WaitForConnectionAsync', broker)                # gives up when nothing connects
        self.assertNotIn('WaitForConnection()', broker)
        self.assertIn("'7952987a'", broker)                           # GTA VI only
        self.assertIn('Test-BrokerUrl', broker)
        self.assertIn('FullControl', broker)                          # the pipe: this Windows user only
        self.assertIn('SetAccessRuleProtection($true, $false)', broker)

    def test_no_new_dependency(self):
        reqs = (ROOT / 'requirements.txt').read_text()
        self.assertNotIn('httpx', reqs)
        import ast
        allowed = set(sys.stdlib_module_names)
        for f in (ROOT / 'engine/xbox_cloud').glob('*.py'):
            for node in ast.walk(ast.parse(f.read_text('utf-8'))):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    names = [node.module]
                else:
                    continue
                for name in names:
                    self.assertIn(name.split('.')[0], allowed, f.name)

    def test_cloud_writes_need_confirmation_and_windows(self):
        c = Controller(app)
        if os.name != 'nt':     # on Windows a confirmed upload is let through and starts a real job (GitHub #280)
            with self.assertRaises(app.Fail) as e:
                c.dispatch('upload', {'confirmed': True})
            self.assertEqual(e.exception.code, 'xbox_windows_required')
        fake_os = SimpleNamespace(name='nt', startfile=lambda p: None)
        with patch('xbox_cloud.controller.os', fake_os):
            for action, body in (('upload', {}), ('restore', {'confirmed': 1}), ('upload', {'confirmed': 'true'})):
                with self.assertRaises(app.Fail) as e:
                    c.dispatch(action, body)
                self.assertEqual(e.exception.code, 'xbox_confirm_needed')
            for action, body in (('folder', {'which': '../x'}), ('nothing', {})):
                with self.assertRaises(app.Fail) as e:
                    c.dispatch(action, body)
                self.assertEqual(e.exception.code, 'bad_request')

    def test_state_keeps_the_account_on_this_computer(self):
        cloud = app.xbox_cloud()
        cloud.identity = {'gamertag': 'Tester', 'xuid': '1000'}
        try:
            app.REQUEST.loopback = False
            self.assertEqual(app.public_state()['xboxCloud'], {'supported': False})
            app.REQUEST.loopback = True
            self.assertEqual(app.public_state()['xboxCloud']['identity']['xuid'], '1000')
        finally:
            cloud.identity = None
            app.REQUEST.loopback = False

    def test_xbox_cloud_endpoints_are_local_only(self):
        for client, ok in (('127.0.0.1', True), ('192.168.1.20', False)):
            h = SimpleNamespace(client_address=(client, 1), path='/api/xbox-cloud/upload', command='POST',
                                headers={'Host': '127.0.0.1:7283'})
            with patch.object(app, 'ALLOW_NETS', [app.ipaddress.ip_network('0.0.0.0/0')]):
                self.assertEqual(app.H._local_only(h, token=False), ok)


class WayBackText(unittest.TestCase):
    """The page no longer says saves can't go back onto an Xbox: on Windows it points to the cloud transfer."""
    REPO = Path(__file__).resolve().parents[1]
    EN = ['These files can’t go onto an Xbox console by themselves, because Xbox cloud storage refuses uploads from other apps.',
          'To send an edited save back to your Xbox, use the experimental Xbox cloud transfer on this PC: on the Connect step, click Choose your console, then Xbox Series X|S.',
          'Saves can go back onto an Xbox console only with the experimental Xbox cloud transfer, which works only in Save Garage on Windows, on the PC itself.',
          'Xbox cloud storage refuses uploads from other apps.',
          'So here, from an Xbox to a PS5 is one way.',
          'From an Xbox to a PS5 is one way here, because Xbox cloud storage refuses uploads from other apps.']

    def test_page_and_every_language(self):
        app_js = (self.REPO / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertNotIn('back onto an Xbox console yet', app_js)
        self.assertIn("window.SGPlatformChoice?.isSupported() === true", app_js)
        files = sorted((self.REPO / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for s in self.EN:
            self.assertIn(s, app_js)
            for f in files:
                d = json.loads(f.read_text(encoding='utf-8'))
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
                self.assertFalse(any('back onto an Xbox console yet' in k for k in d), f.name)

    def test_readme(self):
        readme = ' '.join((self.REPO / 'UPSTREAM-README.md').read_text(encoding='utf-8').split())   # wrapped lines read as one
        self.assertNotIn("can't go back onto an Xbox console yet", readme)
        # 1.50.0: saving back to an Xbox works on Windows, said in Other platforms, with the steps (the 1.57.0 README
        # rewrite dropped the old per-version "new in 1.50.0" list)
        self.assertIn('- **Back to an Xbox (Windows, experimental, tested by players):** saving back to an Xbox works on '
                      'Windows.', readme)
        self.assertIn('choose **Xbox Series X|S**; sign in through the Xbox app', readme)
        # 1.51.0: tested on Xbox by players (LotteWS on a Series X, NeoK182, jays8043, others), still Windows only
        self.assertIn('Tested on Xbox by players, not by us: LotteWS on an Xbox', readme)
        for name in ('NeoK182', 'jays8043'):
            self.assertIn(name, readme)
        self.assertNotIn('not tested by us.**', readme)

    def test_tested_by_players_ui(self):
        # 1.51.0: the Xbox steps and the console choice say it is tested by players, in every language; the account-risk
        # note and the acknowledgement tick stay
        js = (self.REPO / 'ui' / 'xbox-download.js').read_text(encoding='utf-8')
        choice = (self.REPO / 'ui' / 'platform-choice.js').read_text(encoding='utf-8')
        tag = 'Experimental, tested by players, Windows only'
        note = ('Tested on Xbox by players: LotteWS on an Xbox Series X; NeoK182 on Windows x64, whose money edits and '
                '1010 x Grotti Collab re-offer worked; jays8043, whose 1010 x Grotti Collab event worked through the '
                'send-back to Xbox; ViolenTech, whose heavily edited PS5 save (100% story, body changes, outfits, '
                'the Vicki look) loaded on a stock Xbox through Open a save from this computer; and other players who '
                'report that it works.')
        self.assertIn(tag, js)
        self.assertIn(tag, choice)
        self.assertIn(note, js)
        self.assertNotIn('Not tested by us.', js)
        self.assertIn('Microsoft doesn’t offer this to other apps, so it may stop working at any time.', js)
        self.assertIn('I understand this is experimental, and I have a copy of my save', js)
        for f in sorted((self.REPO / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in (tag, note):
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
            self.assertNotIn('Tested on an Xbox Series X by LotteWS. Not tested by us.', d)
            self.assertNotIn('Experimental, Windows only', d)


if __name__ == '__main__':
    unittest.main()
