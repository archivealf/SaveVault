"""1.58.0 (Discord #support, 1.57.0): "Sign in to GarlicSaves" still failed with curl exit 43 after 1.57.0 cleaned the
proxy it hands to -x. What else could still reach curl, and what the details now say:
  * curl reads http_proxy, https_proxy and ALL_PROXY itself when it gets no -x: a broken one that clean_proxy had
    dropped from -x still broke curl through its environment (curl_env now cleans it or leaves it out), and ALL_PROXY
    was never looked at;
  * a proxy clean_proxy kept that curl still refuses: a port out of range, a scheme curl doesn't take as a proxy (a PAC
    file's address), a password with @, # or / typed as it is (now %-encoded, so curl finds the host);
  * exit 43: Show details names the argument curl turns down (curl run again with them one at a time), never its value.
Runs curl only against 127.0.0.1 (a fake GarlicSaves, or a fake curl script); nothing goes to the network."""
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import garlic
import updater
from test_garlic190_signin import NO_PROXY_ENV, FakeGarlicSaves, first_code, free_port, proxy_env


class CleanProxy(unittest.TestCase):
    def test_what_curl_refuses_is_dropped(self):
        for v in ('http://127.0.0.1:99999', 'http://proxy:0', 'http://proxy:abc', 'http://proxy:', 'pac+http://wpad/proxy.pac',
                  'ftp://proxy:21', 'socks6://proxy:1080', 'http://[::1', 'http://[::1]x', 'http://pro]xy:80'):
            self.assertEqual(garlic.clean_proxy(v), '', v)

    def test_what_curl_takes_is_kept(self):
        for v in ('http://proxy.corp:3128', 'proxy.corp:3128', 'HTTP://Proxy:80', 'https://proxy:443', 'socks://p:1080',
                  'socks4a://p:1080', 'socks5h://user:pass@p:1080', 'http://[::1]:8080', 'http://u:a%40b@p:1', 'http://p:1/'):
            self.assertEqual(garlic.clean_proxy(v), v, v)

    def test_a_password_typed_as_it_is(self):
        self.assertEqual(garlic.clean_proxy('http://user:p@ss@proxy:8080'), 'http://user:p%40ss@proxy:8080')
        self.assertEqual(garlic.clean_proxy('http://user:p#ss@proxy:8080'), 'http://user:p%23ss@proxy:8080')
        self.assertEqual(garlic.clean_proxy('http://user:p/ss@proxy:8080'), 'http://user:p%2Fss@proxy:8080')
        self.assertEqual(garlic.clean_proxy('http://user:100%@proxy:8080'), 'http://user:100%25@proxy:8080')

    @unittest.skipUnless(shutil.which('curl'), 'needs curl')
    def test_curl_takes_the_cleaned_proxy(self):
        # the raw value: curl exit 5 (unsupported proxy syntax); cleaned: curl tries the proxy (nothing there: exit 7)
        dead, port = free_port(), free_port()
        raw = 'http://user:p#ss@127.0.0.1:%d' % dead
        run = lambda p: garlic.subprocess.run(['curl', '-q', '-sS', '-m', '5', '-o', os.devnull, '-x', p, 'http://127.0.0.1:%d/' % port],
                                              capture_output=True, env=dict(os.environ, **NO_PROXY_ENV)).returncode
        self.assertEqual(run(raw), 5)
        self.assertEqual(run(garlic.clean_proxy(raw)), 7)


class ProxyVariables(unittest.TestCase):
    def test_curl_env_cleans_or_leaves_out(self):
        env = proxy_env(HTTPS_PROXY='https://', ALL_PROXY='http://user:p#ss@proxy:1', http_proxy='http://proxy:3128')
        with patch.dict(os.environ, env):
            self.assertEqual(garlic.proxy_env_problems(), {'HTTPS_PROXY': '', 'ALL_PROXY': 'http://user:p%23ss@proxy:1'})
            e = garlic.curl_env()
            self.assertNotIn('HTTPS_PROXY', e)
            self.assertEqual(e['ALL_PROXY'], 'http://user:p%23ss@proxy:1')
            self.assertEqual(e['http_proxy'], 'http://proxy:3128')
        with patch.dict(os.environ, proxy_env(http_proxy='http://proxy:3128')):
            self.assertIsNone(garlic.curl_env())                         # nothing to change: curl gets this process's own

    @unittest.skipUnless(shutil.which('curl'), 'needs curl')
    def test_sign_in_with_a_broken_variable(self):
        # 1.57.0: clean_proxy dropped it from -x, and curl read it itself: exit 5 (the reported exit 43 on other curls)
        srv = FakeGarlicSaves()
        self.addCleanup(srv.shutdown)
        for name, value in (('http_proxy', 'http://:3128'), ('ALL_PROXY', 'socks5h://'), ('all_proxy', 'http://127.0.0.1:99999')):
            with self.subTest(name), patch.dict(os.environ, proxy_env(**{name: value})):
                g = garlic.Garlic(srv.url)
                self.assertEqual(g.proxy, '')
                self.assertEqual(first_code(g), 'ABCD-EFGH')

    def test_details_name_the_variable_never_its_value(self):
        with patch.dict(os.environ, proxy_env(HTTPS_PROXY='http://secret@pro xy:1')):
            g = garlic.Garlic('http://127.0.0.1:%d' % free_port())
            d = g.diagnose(garlic.NetworkError('network: x', 7, 'curl: (7) no'))
        self.assertIn('HTTPS_PROXY unusable, left out for curl', d)
        self.assertNotIn('secret', d)

    def test_the_updater_runs_curl_in_that_environment(self):
        seen = {}

        def popen(cmd, **kw):
            seen.update(kw)
            raise OSError('stop')
        with patch.dict(os.environ, proxy_env(HTTPS_PROXY='https://')), patch.object(updater.subprocess, 'Popen', popen):
            f = updater.Fetcher('')
            f._run = updater.subprocess
            with self.assertRaises(updater.UpdateError):
                f.get('https://github.com/x', 10, 5)
        self.assertNotIn('HTTPS_PROXY', seen['env'])


@unittest.skipIf(os.name == 'nt', 'the fake curl is a shell script')
class Exit43Named(unittest.TestCase):
    """A fake curl that exits 43 when it sees one argument (or a proxy variable), else 7 (can't connect)."""

    def fake(self, rule):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = os.path.join(d, 'curl')
        with open(p, 'w') as f:
            f.write('#!/bin/sh\ncat >/dev/null\n%s\nfor a in "$@"; do case "$a" in %s) exit 43;; esac; done\necho "curl: (7) no" >&2\nexit 7\n'
                    % (rule[1] if rule[0] == 'env' else '', rule[1] if rule[0] == 'arg' else '__none__'))
        os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        return p

    def signin_detail(self, curl, **kw):
        g = garlic.Garlic('http://127.0.0.1:%d' % free_port(), **kw)
        g.curl = curl
        with self.assertRaises(garlic.SignInError) as c:
            first_code(g)
        return c.exception.detail

    def test_the_proxy(self):
        with patch.dict(os.environ, NO_PROXY_ENV):
            d = self.signin_detail(self.fake(('arg', '-x')), proxy='http://user:secret@127.0.0.1:%d' % free_port())
        self.assertIn('curl exit code: 43', d)
        self.assertIn('curl refused: the proxy (-x; where it is set: the proxy line below)', d)
        self.assertNotIn('secret', d)

    def test_the_user_agent(self):
        with patch.dict(os.environ, NO_PROXY_ENV):
            self.assertIn('curl refused: the User-Agent (-A)', self.signin_detail(self.fake(('arg', '-A'))))

    def test_the_request_body(self):
        with patch.dict(os.environ, NO_PROXY_ENV):
            self.assertIn('curl refused: the request body (-K)', self.signin_detail(self.fake(('arg', '-K'))))

    def test_a_proxy_variable(self):
        with patch.dict(os.environ, proxy_env(ALL_PROXY='socks5h://127.0.0.1:%d' % free_port())):
            d = self.signin_detail(self.fake(('env', '[ -n "$ALL_PROXY" ] && exit 43')))
        self.assertIn('curl refused: a proxy variable curl reads itself (ALL_PROXY)', d)
        self.assertNotIn('127.0.0.1', d)

    def test_not_found_again(self):
        # the sign-in got 43, and none of the tries brings it back: said plainly
        p = self.fake(('arg', '__never__'))
        with patch.dict(os.environ, NO_PROXY_ENV):
            g = garlic.Garlic('http://127.0.0.1:%d' % free_port())
            g.curl = p
            out = g.diagnose(garlic.NetworkError('network: x', 43, 'curl: (43) A libcurl function was given a bad argument'))
        self.assertIn("curl refused: none of the sign-in's arguments alone", out)


if __name__ == '__main__':
    unittest.main()
