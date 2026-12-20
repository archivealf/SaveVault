"""1.56.0 Windows sign-in bug (tenhomerdanocu): the sign-in failed with signin_unreachable and Show details read
"curl exit code: 43 ... curl: (43) A libcurl function was given a bad argument". Exit 43 (a libcurl function was given
a bad argument) means the curl command Save Garage built was handed a value curl can't use, not a GarlicSaves outage.

On the sign-in curl line the User-Agent is sanitised (garlic.user_agent) and the URL is a constant/rstrip'd server; the
one free-form argument assembled from outside config or the environment is the proxy, passed raw to curl's -x. A proxy
with an empty host (Windows' own proxy switched on but blank, which getproxies() turns into 'https://'), or whitespace
or a control character in the value (a proxy pasted into config.json with a stray space or a trailing newline), makes
curl reject the argument: exit 43 on the Windows system curl, exit 5 ("Unsupported proxy syntax") on others.

clean_proxy now drops such a value (Save Garage goes straight to GarlicSaves) so curl is never given a bad -x, while a
real proxy still goes through. These tests build the actual curl command and assert its -x is never malformed."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garlic

NO_PROXY_ENV = {n: '' for n in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY',
                                'no_proxy', 'NO_PROXY')}

# proxies curl would reject as a bad argument (exit 43/5): an empty host, or inner whitespace or a control character
BAD = ('https://', 'http://', 'socks5h://', 'http://:3128', 'http:///path', 'http://user:pw@',
       ' ', '\t', 'http://10.0.0.1 :3128', 'http://proxy host:8080', 'http://10.0.0.1:3128\x00', '\x7f')
# proxies curl can use: kept, with any surrounding whitespace or trailing newline stripped (not dropped)
GOOD = {
    'http://10.0.0.1:3128': 'http://10.0.0.1:3128',
    'https://proxy.example.net:443': 'https://proxy.example.net:443',
    'socks5h://10.0.0.1:1080': 'socks5h://10.0.0.1:1080',
    'http://user:pw@10.0.0.1:3128': 'http://user:pw@10.0.0.1:3128',
    '10.0.0.1:3128': '10.0.0.1:3128',                       # no scheme: detect_proxy adds one later
    '  http://10.0.0.1:3128  ': 'http://10.0.0.1:3128',     # surrounding whitespace is stripped
    'http://10.0.0.1:3128 ': 'http://10.0.0.1:3128',        # a trailing space (pasted into config.json)
    'http://10.0.0.1:3128\r\n': 'http://10.0.0.1:3128',     # a trailing newline is stripped, the proxy kept
}

def malformed(arg):
    """Whether a value handed to curl's -x is one curl would reject: empty, or a host-less or whitespace/control value."""
    if not arg:
        return True
    if any(c.isspace() or ord(c) < 0x20 or ord(c) == 0x7f for c in arg):
        return True
    host = arg.split('://', 1)[1] if '://' in arg else arg
    host = host.rsplit('@', 1)[-1]
    return not host or host[0] in ':/'


class CleanProxy(unittest.TestCase):
    def test_a_bad_proxy_becomes_empty(self):
        for v in BAD:
            self.assertEqual(garlic.clean_proxy(v), '', 'expected %r dropped' % v)

    def test_a_good_proxy_is_kept(self):
        for v, want in GOOD.items():
            self.assertEqual(garlic.clean_proxy(v), want)

    def test_none_and_non_strings(self):
        self.assertEqual(garlic.clean_proxy(None), '')
        self.assertEqual(garlic.clean_proxy(''), '')


class GarlicDropsBadProxy(unittest.TestCase):
    def test_config_json_bad_proxy_is_dropped(self):
        with patch.dict(os.environ, NO_PROXY_ENV):
            for v in BAD:
                g = garlic.Garlic(proxy=v)
                self.assertEqual(g.proxy, '', 'config proxy %r reached curl' % v)
                self.assertIsNone(g.proxy_from)

    def test_config_json_good_proxy_is_kept(self):
        with patch.dict(os.environ, NO_PROXY_ENV):
            g = garlic.Garlic(proxy='http://10.0.0.2:8080')
            self.assertEqual((g.proxy, g.proxy_from), ('http://10.0.0.2:8080', 'config.json'))

    def test_windows_blank_proxy_server_is_dropped(self):
        # Windows' own proxy switched on but blank: getproxies() yields {'https': 'https://'}, an empty host for curl
        with patch.dict(os.environ, NO_PROXY_ENV), \
                patch.object(garlic.urllib.request, 'getproxies', lambda: {'https': 'https://', 'http': 'http://'}):
            self.assertEqual(garlic.Garlic.detect_proxy('https://garlicsaves.com', with_source=True), ('', None))
            self.assertEqual(garlic.Garlic().proxy, '')

    def test_env_proxy_with_a_stray_space_is_dropped(self):
        with patch.dict(os.environ, dict(NO_PROXY_ENV, https_proxy='http://10.0.0.1 :3128')):
            self.assertEqual(garlic.Garlic.detect_proxy('https://garlicsaves.com'), '')

    def test_a_real_env_proxy_still_works(self):
        with patch.dict(os.environ, dict(NO_PROXY_ENV, https_proxy='http://10.0.0.1:3128')):
            self.assertEqual(garlic.Garlic.detect_proxy('https://garlicsaves.com', with_source=True),
                             ('http://10.0.0.1:3128', 'https_proxy'))


class CurlArgs(unittest.TestCase):
    """Build the real sign-in and reachability curl commands and assert no argument is ever malformed."""

    def commands(self, g):
        seen = []

        def run(cmd, **kw):
            seen.append(cmd)
            raise OSError(2, 'No such file or directory')    # stop before any network, keep the built argv
        with patch.object(garlic.subprocess, 'run', run):
            with self.assertRaises(garlic.SignInError):
                g._device('/api/v1/device/code', {'name': 'Save Garage'})
            g.reachable()
        return [c for c in seen if '--version' not in c]      # the request commands, not the curl --version probe

    def assert_clean(self, cmd):
        # no empty argument, and if curl is given -x its value is a proxy curl can use
        for a in cmd:
            self.assertNotEqual(a, '', 'empty argument in %r' % (cmd,))
        if '-x' in cmd:
            self.assertFalse(malformed(cmd[cmd.index('-x') + 1]), 'bad -x in %r' % (cmd,))

    def test_bad_proxy_never_reaches_curl(self):
        with patch.dict(os.environ, NO_PROXY_ENV):
            for v in BAD:
                g = garlic.Garlic('https://127.0.0.1:9', proxy=v)
                g.user_agent = garlic.user_agent('1.56.0')
                cmds = self.commands(g)
                self.assertTrue(cmds)
                for cmd in cmds:
                    self.assertNotIn('-x', cmd, 'bad proxy %r reached curl -x' % v)
                    self.assert_clean(cmd)

    def test_good_proxy_is_passed(self):
        with patch.dict(os.environ, NO_PROXY_ENV):
            g = garlic.Garlic('https://127.0.0.1:9', proxy='http://10.0.0.1:3128')
            g.user_agent = garlic.user_agent('1.56.0')
            for cmd in self.commands(g):
                self.assertIn('-x', cmd)
                self.assertEqual(cmd[cmd.index('-x') + 1], 'http://10.0.0.1:3128')
                self.assert_clean(cmd)

    def test_user_agent_and_url_are_not_empty(self):
        with patch.dict(os.environ, NO_PROXY_ENV):
            g = garlic.Garlic('https://127.0.0.1:9')
            g.user_agent = garlic.user_agent('1.56.0')
            for cmd in self.commands(g):
                self.assertEqual(cmd[cmd.index('-A') + 1], 'SaveGarage/1.56.0 (+https://github.com/NotHGM/save-garage)')
                self.assert_clean(cmd)


if __name__ == '__main__':
    unittest.main()
