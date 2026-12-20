"""GitHub #190 / #209: the Xbox key-file download (engine/app.py xbox_fetch_keys) and the auto-updater both fetch
through engine/updater.py's Fetcher, which passed config/environment proxy straight to curl's -x. A blank, whitespace
or otherwise unusable proxy (a malformed HTTP(S)_PROXY, or Windows' own proxy switched on but blank) made curl reject
the argument and die ("curl exit 43"), so the download failed for users with no real proxy at all.

Fetcher now sanitises its proxy with garlic.clean_proxy in __init__ (the same fix as the GarlicSaves sign-in,
tests/test_signin43_156.py), so an unusable value means NO -x flag (curl goes direct) while a real proxy still gives
-x <proxy>. These tests build the actual curl argv Fetcher.get hands subprocess and assert its -x is never malformed."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import updater

# proxies curl would reject as a bad argument (exit 43/5): an empty host, or inner whitespace or a control character
BAD = ('https://', 'http://', 'socks5h://', 'http://:3128', 'http:///path', 'http://user:pw@',
       ' ', '\t', 'http://10.0.0.1 :3128', 'http://proxy host:8080', 'http://10.0.0.1:3128\x00', '\x7f', '', None)
# proxies curl can use: kept, with any surrounding whitespace or trailing newline stripped (not dropped)
GOOD = {
    'http://10.0.0.1:3128': 'http://10.0.0.1:3128',
    'https://proxy.example.net:443': 'https://proxy.example.net:443',
    'socks5h://10.0.0.1:1080': 'socks5h://10.0.0.1:1080',
    'http://user:pw@10.0.0.1:3128': 'http://user:pw@10.0.0.1:3128',
    '  http://10.0.0.1:3128  ': 'http://10.0.0.1:3128',     # surrounding whitespace is stripped
    'http://10.0.0.1:3128\r\n': 'http://10.0.0.1:3128',     # a trailing newline is stripped, the proxy kept
}

URL = 'https://api.github.com/repos/NotHGM/save-garage/releases/latest'


def malformed(arg):
    """Whether a value handed to curl's -x is one curl would reject: empty, or a host-less or whitespace/control value."""
    if not arg:
        return True
    if any(c.isspace() or ord(c) < 0x20 or ord(c) == 0x7f for c in arg):
        return True
    host = arg.split('://', 1)[1] if '://' in arg else arg
    host = host.rsplit('@', 1)[-1]
    return not host or host[0] in ':/'


def curl_cmd(proxy):
    """The real argv Fetcher.get builds for a GET, captured before any network (the stubbed Popen raises OSError, which
    get() turns into UpdateError('network'); the built cmd is what we assert on)."""
    seen = []

    def popen(cmd, **kw):
        seen.append(cmd)
        raise OSError(2, 'No such file or directory')
    f = updater.Fetcher(proxy=proxy, curl='curl', user_agent='test')
    with patch.object(updater.subprocess, 'Popen', popen):
        try:
            f.get(URL, limit=1 << 20, timeout=10)
        except updater.UpdateError:
            pass
    assert seen, 'Fetcher.get built no curl command'
    return seen[0]


class FetcherProxy(unittest.TestCase):
    def test_bad_proxy_never_reaches_curl(self):
        for v in BAD:
            self.assertEqual(updater.Fetcher(proxy=v).proxy, '', 'bad proxy %r not dropped' % (v,))
            cmd = curl_cmd(v)
            self.assertNotIn('-x', cmd, 'bad proxy %r reached curl -x' % (v,))
            for a in cmd:
                self.assertNotEqual(a, '', 'empty argument in %r' % (cmd,))

    def test_good_proxy_is_passed(self):
        for v, want in GOOD.items():
            self.assertEqual(updater.Fetcher(proxy=v).proxy, want)
            cmd = curl_cmd(v)
            self.assertIn('-x', cmd, 'good proxy %r did not reach curl' % (v,))
            got = cmd[cmd.index('-x') + 1]
            self.assertEqual(got, want)
            self.assertFalse(malformed(got), 'bad -x in %r' % (cmd,))


if __name__ == '__main__':
    unittest.main()
