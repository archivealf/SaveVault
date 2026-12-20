"""Xbox cloud requests that get no answer, 1.57.0.

- GitHub #264 (astheypass, Save Garage 1.56.0, Xbox Series X): Download found the saves, then failed with
  "ListContainers: network failure (OSError)" and the card said to check the internet connection. A bare OSError on a
  storage request is the pipe to the Xbox app's sign-in on this PC (the native broker) failing, not the internet, and
  each retry wrote to the same dead pipe.
- bacon.24 (Discord): "AcquireLock: network failure (OSError)" at xbox_uploading, the same on Send.

Now a request whose link to the broker failed is sent again on a new broker, one whose connection broke off or timed out
on a new connection, one the Xbox app gave no sign-in for with a renewed one, a bounded number of times with a pause,
and only when that can't repeat what the cloud already did. What is left says which it was: xbox_broker_closed,
xbox_network (no connection could be opened), xbox_connection_dropped, xbox_cloud_timeout, xbox_signin_expired.

Fakes only: never contacts Xbox, starts PowerShell or uses player data."""
import base64
import json
from pathlib import Path
import re
import socket
import sys
import tempfile
import unittest
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402,F401  (puts engine/ on the path)
import test_problem_cards as PC                           # noqa: E402
from xbox_cloud import errors, native_bridge, transport   # noqa: E402
from xbox_cloud.common import GTA6_TITLE_ID, LinkLost, ToolError   # noqa: E402
from xbox_cloud.storage import Storage                    # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCID = '00000000-0000-0000-0000-00007952987a'
TARGET = {'xuid': '1000', 'title_id': GTA6_TITLE_ID, 'scid': SCID, 'pfn': 'P.Q_r'}
SECRET = 'XBL3.0 x=1000;secret-token-value'
BLOB = 'https://abcdef.blob.core.windows.net/c/x?sig=1'


def reply(status=200, body=None, headers=None):
    raw = json.dumps(body if body is not None else {}).encode()
    return {'status': status, 'headers': headers or {'etag': '"1"'}, 'body_base64': base64.b64encode(raw).decode()}


def native(stage, kind, hresult='0x80131500', message='x', **extra):
    return dict({'native_error': kind, 'hresult': hresult, 'stage': stage, 'diagnostic': message}, **extra)


def cloud(command):
    """Xbox cloud storage, as the broker would answer it."""
    url, method = command['url'], command['method']
    if method == 'GET' and '?maxItems' in url:
        return reply(body={'blobs': [{'fileName': 'SARC0001,savedGame'}, {'fileName': 'SARC0002,savedGame'}]})
    if method == 'PUT' and '/lock?' in url:
        return reply(body={'lockId': 'x'})
    if method == 'DELETE':
        return reply(204)
    return reply()


class Pipe:
    """One broker's pipe. Fails its write (the broker had stopped) or its read (the answer never came) when told;
    otherwise each line written is answered by `answers` (a list of answers or functions, used in turn, then `cloud`)."""
    def __init__(self, answers=(), fail_write=None, fail_read=None):
        self.answers, self.fail_write, self.fail_read = list(answers), fail_write, fail_read
        self.sent, self.closed = [], False

    def write(self, raw):
        if self.fail_write:
            raise self.fail_write
        self.sent.append(json.loads(raw))

    def flush(self):
        pass

    def readline(self):
        if self.fail_read:
            raise self.fail_read
        command = self.sent[-1]
        if command.get('command') == 'close':
            return b'{"closed":true}\n'
        answer = self.answers.pop(0) if self.answers else cloud
        answer = answer(command) if callable(answer) else answer
        return json.dumps(answer).encode() + b'\n'

    def close(self):
        self.closed = True


def make_broker(*pipes):
    """A NativeBroker on the first pipe; each restart takes the next one (none left: the start fails)."""
    pipes = list(pipes)
    b = native_bridge.NativeBroker.__new__(native_bridge.NativeBroker)
    b.target = dict(TARGET)
    b.state = {'xuid': '1000', 'gamertag': 'Tester', 'server_profile_verified': True}
    b.stream, b.job, b.dropped, b.restarts, b.launch_notes = pipes.pop(0), None, False, 0, []

    def launch():
        if not pipes:
            raise errors.CodedError('xbox_signed_out', 'Native broker initialization failed: no account')
        b.stream, b.dropped = pipes.pop(0), False
    b._launch = launch
    return b


def make_storage(broker, lock_file=None):
    logs = []
    t = transport.Transport(broker, log=logs.append)
    t.sleeps = []
    t.sleep = t.sleeps.append
    s = Storage(t, native_bridge.NativeIdentity(broker), dict(TARGET), lock_file=lock_file)
    return s, logs


def sent(pipe, stage_url=''):
    return [c for c in pipe.sent if c.get('command') == 'http' and stage_url in c['url']]


class ListContainersReconnects(unittest.TestCase):
    """#264: the broker stopped between Connect and Download."""
    def test_a_dead_pipe_is_never_used_again(self):
        dead = Pipe(fail_write=OSError(22, 'Invalid argument'))
        fresh = Pipe()
        broker = make_broker(dead, fresh)
        s, logs = make_storage(broker)
        containers, _ = s.list_containers()
        self.assertEqual([c['fileName'] for c in containers], ['SARC0001,savedGame', 'SARC0002,savedGame'])
        self.assertTrue(dead.closed)
        self.assertEqual(dead.sent, [])                        # the write failed: nothing left
        self.assertEqual(len(sent(fresh, '?maxItems')), 1)     # sent once, on the new broker
        self.assertEqual(broker.restarts, 1)
        self.assertEqual(s.http.sleeps, [1])                   # a pause first
        text = '\n'.join(logs)
        self.assertIn('ListContainers, try 1 of 3: lost the link to the Xbox app on this PC (OSError, errno 22)', text)
        self.assertIn('starting the link to the Xbox app again', text)
        self.assertIn('ListContainers got an answer on try 2 of 3', text)

    def test_a_link_that_keeps_failing_says_so(self):
        pipes = [Pipe(fail_write=OSError(22, 'Invalid argument')) for _ in range(3)]
        broker = make_broker(*pipes)
        s, logs = make_storage(broker)
        with self.assertRaises(errors.NetFailure) as e:
            s.list_containers()
        code, detail = errors.classify(e.exception)
        self.assertEqual(code, 'xbox_broker_closed')           # not xbox_network: not the internet
        self.assertEqual(detail, 'ListContainers: lost the link to the Xbox app on this PC (OSError, errno 22); 3 tries, '
                                 'a new link to the Xbox app for each try')
        self.assertEqual(broker.restarts, 2)
        self.assertEqual(s.http.sleeps, [1, 3])                # bounded, with a growing pause
        self.assertTrue(all(p.closed for p in pipes))

    def test_a_broker_that_wont_start_again_says_why(self):
        broker = make_broker(Pipe(fail_write=BrokenPipeError(32, 'Broken pipe')))
        s, logs = make_storage(broker)
        with self.assertRaises(errors.CodedError) as e:
            s.list_containers()
        self.assertEqual(e.exception.code, 'xbox_signed_out')   # the new broker's own reason
        self.assertIn('starting the link to the Xbox app again failed (xbox_signed_out)', '\n'.join(logs))
        self.assertTrue(broker.dropped)                          # the next request tries again

    def test_a_lost_answer_to_a_read_is_asked_again(self):
        lost = Pipe(fail_read=OSError(22, 'Invalid argument'))
        fresh = Pipe()
        s, _ = make_storage(make_broker(lost, fresh))
        s.list_containers()
        self.assertEqual(len(sent(lost, '?maxItems')) + len(sent(fresh, '?maxItems')), 2)

    def test_the_session_counts_as_connected_while_it_restarts(self):
        broker = make_broker(Pipe(fail_write=OSError(22, 'x')), Pipe())
        identity = native_bridge.NativeIdentity(broker)
        broker.drop()
        identity.validate()                                      # Storage.call goes on to start a new one
        broker.close()
        with self.assertRaises(ToolError):
            identity.validate()                                  # closed on purpose: not connected


class AcquireLockReconnects(unittest.TestCase):
    """bacon.24: AcquireLock: network failure (OSError), at Send."""
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.lock_file = Path(self.dir.name) / 'locks.json'

    def tearDown(self):
        self.dir.cleanup()

    def test_a_request_that_never_left_is_sent_on_a_new_broker(self):
        dead, fresh = Pipe(fail_write=OSError(22, 'Invalid argument')), Pipe()
        s, _ = make_storage(make_broker(dead, fresh), self.lock_file)
        s.acquire_lock()
        puts = sent(fresh, '/lock?')
        self.assertEqual(len(puts), 1)
        self.assertEqual(puts[0]['headers']['x-xbl-lock-ext'], s.lock_ext)    # the id kept on disk
        self.assertEqual(s.remembered_lock()['ext'], s.lock_ext)
        s.release_lock()
        self.assertEqual([c['method'] for c in sent(fresh, '/lock')], ['PUT', 'DELETE'])
        self.assertIsNone(s.remembered_lock())

    def test_a_lost_answer_is_not_sent_again_and_the_lock_is_still_given_back(self):
        lost, fresh = Pipe(fail_read=OSError(22, 'Invalid argument')), Pipe()
        broker = make_broker(lost, fresh)
        s, logs = make_storage(broker, self.lock_file)
        with self.assertRaises(errors.NetFailure) as e:
            s.acquire_lock()
        ext = s.lock_ext
        self.assertTrue(ext)                                     # the cloud may have given it: still ours to give back
        self.assertEqual(s.remembered_lock()['ext'], ext)
        self.assertEqual(len(sent(lost, '/lock?')), 1)           # asked once only
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_broker_closed')
        self.assertIn('not sent again: it may have reached Xbox cloud storage', str(e.exception))
        self.assertTrue(broker.dropped)
        # the send's tidy-up (uploads.execute's finally): on a new broker, with the same id
        s.release_lock()
        deletes = sent(fresh, '/lock?newSaves')
        self.assertEqual([d['headers']['x-xbl-lock-ext'] for d in deletes], [ext])
        self.assertIsNone(s.remembered_lock())

    def test_a_connection_that_broke_off_at_acquire_lock(self):
        pipe = Pipe([native('HttpSend', 'System.Net.Sockets.SocketException', '0x80004005',
                            'Eine vorhandene Verbindung wurde vom Remotehost geschlossen', socket_error=10054)])
        s, _ = make_storage(make_broker(pipe), self.lock_file)
        with self.assertRaises(errors.NetFailure) as e:
            s.acquire_lock()
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_connection_dropped')
        self.assertIn('socket 10054', str(e.exception))
        self.assertEqual(len(sent(pipe, '/lock?')), 1)           # a PUT that may have reached the cloud isn't repeated
        self.assertTrue(s.lock_ext)                              # and is given back
        s.release_lock()
        self.assertIsNone(s.remembered_lock())

    def test_no_connection_at_all_is_tried_again(self):
        unreachable = native('HttpSend', 'System.Net.WebException', '0x80131509', 'Der Remotename konnte nicht aufgelöst werden',
                             web_status='NameResolutionFailure')
        pipe = Pipe([unreachable, unreachable])
        s, _ = make_storage(make_broker(pipe), self.lock_file)
        s.acquire_lock()                                          # never left this PC, so the same PUT again is safe
        self.assertEqual(len(sent(pipe, '/lock?')), 3)
        pipe = Pipe([unreachable] * 3)
        s, _ = make_storage(make_broker(pipe), self.lock_file)
        with self.assertRaises(errors.NetFailure) as e:
            s.acquire_lock()
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_network')
        self.assertIn('web NameResolutionFailure', str(e.exception))


class MidUpload(unittest.TestCase):
    def test_an_upload_block_goes_again_on_a_new_connection(self):
        calls = []
        def direct(method, url, headers, body, timeout):
            calls.append(body)
            if len(calls) == 1:
                raise ConnectionResetError(10054, 'An existing connection was forcibly closed')
            return transport.Response(201, {}, b'')
        t = transport.Transport(None, direct=direct)
        t.sleep = lambda s: None
        t.request('PUT', BLOB, stage='UploadBlocks', data=b'block', expected=(201,), retry=True)
        self.assertEqual(calls, [b'block', b'block'])            # each call opens its own connection (_direct)

    def test_upload_blocks_that_keep_breaking_off(self):
        def direct(*a):
            raise urllib.error.URLError(ConnectionResetError(10054, 'reset'))
        t = transport.Transport(None, direct=direct)
        t.sleep = lambda s: None
        with self.assertRaises(errors.NetFailure) as e:
            t.request('PUT', BLOB, stage='UploadBlocks', data=b'b', expected=(201,), retry=True)
        self.assertEqual(errors.classify(e.exception), ('xbox_connection_dropped',
                         'UploadBlocks: the connection to Xbox cloud storage dropped (URLError/ConnectionResetError, '
                         'errno 10054); 3 tries, a new connection for each try'))

    def test_the_broker_stopping_before_commit(self):
        dead, fresh = Pipe(fail_write=OSError(22, 'Invalid argument')), Pipe()
        s, _ = make_storage(make_broker(dead, fresh))
        s.call('POST', '/atoms/A?commit=true', stage='CommitAtom', body={'blockIds': ['AAAAAA=='], 'size': 1},
               expected=(200, 201, 204))
        self.assertEqual(len(sent(fresh, 'commit=true')), 1)

    def test_a_read_that_broke_off_asks_for_a_new_connection(self):
        dropped = native('HttpSend', 'System.IO.IOException', '0x80131620', 'x', web_status='ReceiveFailure')
        pipe = Pipe([dropped])
        s, logs = make_storage(make_broker(pipe))
        s.download('11111111-2222-3333-4444-555555555555')
        tries = sent(pipe, '11111111')
        self.assertEqual([c.get('fresh_connection') for c in tries], [None, True])
        self.assertIn('trying again on a new connection', '\n'.join(logs))

    def test_no_answer_in_time(self):
        slow = native('HttpSend', 'System.Threading.Tasks.TaskCanceledException', '0x8013153B', 'A task was canceled.')
        pipe = Pipe([slow] * 3)
        s, _ = make_storage(make_broker(pipe))
        with self.assertRaises(errors.NetFailure) as e:
            s.manifest('SARC0001,savedGame')
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_cloud_timeout')
        self.assertEqual(len(sent(pipe, 'SARC0001')), 3)


class SignInRunsOut(unittest.TestCase):
    def test_a_token_the_xbox_app_wouldnt_give_is_renewed(self):
        pipe = Pipe([native('GetNativeCredentials', 'System.Exception', '0x8015DC0B')])
        s, logs = make_storage(make_broker(pipe))
        s.list_containers()
        tries = sent(pipe, '?maxItems')
        self.assertEqual([c.get('force_refresh') for c in tries], [None, True])
        self.assertIn('trying again with a renewed sign-in', '\n'.join(logs))

    def test_a_401_is_asked_again_with_a_renewed_token(self):
        pipe = Pipe([reply(401)])
        s, _ = make_storage(make_broker(pipe))
        s.acquire_lock()                                         # refused, so sending it again repeats nothing
        self.assertEqual([c.get('force_refresh') for c in sent(pipe, '/lock?')], [None, True])

    def test_a_sign_in_that_stays_gone(self):
        no_token = native('GetNativeCredentials', 'System.Exception', '0x8015DC0B')
        first, second = Pipe([no_token, no_token]), Pipe([no_token])
        broker = make_broker(first, second)
        s, _ = make_storage(broker)
        with self.assertRaises(errors.NetFailure) as e:
            s.list_containers()
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_signin_expired')
        self.assertIn('asked for a renewed sign-in', str(e.exception))
        self.assertEqual(broker.restarts, 1)                     # the third try was a new sign-in altogether
        self.assertEqual([c.get('force_refresh') for c in sent(second, '?maxItems')], [True])

    def test_still_401_after_renewing(self):
        pipe = Pipe([reply(401), reply(401)])
        s, _ = make_storage(make_broker(pipe))
        with self.assertRaises(transport.ServiceError) as e:
            s.list_containers()
        self.assertEqual(e.exception.status, 401)
        self.assertEqual(len(sent(pipe, '?maxItems')), 2)


class Details(unittest.TestCase):
    def test_no_token_reaches_the_log_or_the_error(self):
        pipes = [Pipe(fail_write=OSError(22, 'Invalid argument')) for _ in range(3)]
        broker = make_broker(*pipes)
        t = transport.Transport(broker, log=[].append)
        logs = []
        t.log, t.sleep = logs.append, lambda s: None
        url = 'https://titlestorage.xboxlive.com/connectedstorage/users/xuid(1000)/scids/%s?maxItems=100' % SCID
        with self.assertRaises(errors.NetFailure) as e:
            t.request('GET', url, stage='ListContainers', headers={'Authorization': SECRET, 'Signature': SECRET}, retry=True)
        text = '\n'.join(logs) + str(e.exception) + json.dumps(t.audit.events)
        self.assertNotIn('secret', text)
        self.assertNotIn('Invalid argument', text)               # the message is left out, the numbers kept
        self.assertNotIn('titlestorage', '\n'.join(logs) + str(e.exception))
        self.assertEqual([ev.get('failure') for ev in t.audit.events if ev.get('failure')], ['link'] * 3)

    def test_the_pipe_tells_a_request_that_never_left_from_a_lost_answer(self):
        b = make_broker(Pipe(fail_write=OSError(22, 'x')))
        with self.assertRaises(LinkLost) as e:
            b.exchange({'command': 'http'})
        self.assertEqual((e.exception.sent, e.exception.kind), (False, 'OSError, errno 22'))
        b = make_broker(Pipe(fail_read=ConnectionResetError(10054, 'x')))
        with self.assertRaises(LinkLost) as e:
            b.exchange({'command': 'http'})
        self.assertTrue(e.exception.sent)
        b = make_broker(Pipe())
        b.stream.readline = lambda: b''
        with self.assertRaises(LinkLost) as e:
            b.exchange({'command': 'http'})
        self.assertTrue(e.exception.sent)
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_broker_closed')   # if it ever got out as it is

    def test_the_brokers_numbers_reach_the_message(self):
        b = make_broker(Pipe([native('HttpSend', 'System.Net.WebException', '0x80131509', 'x', web_status='ConnectFailure',
                                     socket_error=10061)]))
        with self.assertRaises(ToolError) as e:
            b.exchange({'command': 'http', 'url': 'u', 'method': 'GET'})
        self.assertTrue(str(e.exception).endswith('[web ConnectFailure] [socket 10061]'))
        self.assertEqual(errors.native_kind(str(e.exception)), 'unreachable')

    def test_which_kind(self):
        for text, kind in (
                ('Native request failed: 0x80004005 / HttpSend / System.Net.Sockets.SocketException / x [socket 10054]', 'dropped'),
                ('Native request failed: 0x80004005 / HttpSend / System.Net.Sockets.SocketException / x [socket 10061]', 'unreachable'),
                ('Native request failed: 0x80004005 / HttpSend / System.Net.Sockets.SocketException / x [socket 10060]', 'timeout'),
                ('Native request failed: 0x80131509 / HttpSend / System.Net.WebException / x [web NameResolutionFailure]', 'unreachable'),
                ('Native request failed: 0x80131509 / HttpSend / System.Net.WebException / x [web ReceiveFailure]', 'dropped'),
                ('Native request failed: 0x80072EE7 / HttpSend / HttpRequestException / x', 'unreachable'),
                ('Native request failed: 0x80131500 / HttpSend / HttpRequestException / something we never saw', 'dropped'),
                ('Native request failed: 0x8015DC0B / GetNativeCredentials / System.Exception / x', 'signin'),
                ('Native request failed: 0x80131501 / / RuntimeException / Broker target outside confirmed account/title', None)):
            self.assertEqual(errors.native_kind(text), kind, text)
        for exc, kind in ((socket.gaierror(11001, 'x'), 'unreachable'), (ConnectionRefusedError(10061, 'x'), 'unreachable'),
                          (urllib.error.URLError(socket.gaierror(-2, 'x')), 'unreachable'), (TimeoutError(), 'timeout'),
                          (ConnectionResetError(10054, 'x'), 'dropped'), (BrokenPipeError(32, 'x'), 'dropped'),
                          (OSError(22, 'x'), 'dropped')):
            self.assertEqual(errors.socket_kind(exc), kind, exc)

    def test_the_broker_script_honours_both_asks(self):
        ps = (ROOT / 'engine/xbox_cloud/windows/native_storage_broker.ps1').read_text('utf-8')
        self.assertIn('$command.fresh_connection -eq $true', ps)
        self.assertIn('($command.force_refresh -eq $true)', ps)
        self.assertIn('$reply.web_status = [string]$e.Status', ps)
        self.assertIn('$reply.socket_error = [int]$e.ErrorCode', ps)
        self.assertEqual(ps.count('function New-HttpClient'), 1)
        self.assertNotIn('HttpClientHandler]::new()', ps[ps.index('$client = New-HttpClient'):])


@unittest.skipUnless(PC.shutil.which('node'), 'Node.js is not installed')
class Cards(unittest.TestCase):
    def test_each_says_what_happened(self):
        out = PC.node("""const x = code => problemOf({code, detail: 'x'}, {kind: 'xbox', retry: ['download', 'Try again']});
          console.log(JSON.stringify({link: x('xbox_broker_closed'), net: x('xbox_network'), drop: x('xbox_connection_dropped'),
            token: x('xbox_signin_expired'), slow: x('xbox_cloud_timeout'), out: x('xbox_signed_out')}));""")
        titles = {k: v['title'] for k, v in out.items()}
        self.assertEqual(len(set(titles.values())), len(titles), titles)       # six different cards
        self.assertEqual(titles['link'], 'The link to the Xbox app stopped')
        self.assertEqual(titles['drop'], 'The connection to Xbox cloud storage kept dropping')
        self.assertEqual(titles['token'], 'The Xbox app’s sign-in ran out')
        self.assertIn('This isn’t your internet connection.', out['link']['why'])
        self.assertNotIn('VPN', json.dumps(out['link']) + json.dumps(out['token']))
        self.assertIn('VPN', json.dumps(out['net']))                           # only where the evidence says so
        for k in ('link', 'net', 'drop', 'token'):
            self.assertEqual(out[k]['fix'], {'xboxAct': 'download', 'label': 'Try again'}, k)

    def test_translations(self):
        keys = set()
        for code in ('xbox_broker_closed', 'xbox_signin_expired', 'xbox_network', 'xbox_connection_dropped'):
            keys.add(TX_ERRORS()[code])
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        block = js[js.index('    xbox_network: {'):js.index('    xbox_cloud_timeout: {')]
        keys |= {k for k in re.findall(r"'([^']+)'", block) if ' ' in k}
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (f.stem, k))
                self.assertNotIn('\u2014', d[k])


def TX_ERRORS():
    import test_xbox_errors
    return test_xbox_errors.ui_errors()


if __name__ == '__main__':
    unittest.main()
