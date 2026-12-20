# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #608: QR codes for addresses meant for another device (ui/qr.js; the GarlicSaves sign-in link and, in the
footer, the editor's own address when the page is open at a home-network address).

ui/qr.js runs in Node. What a QR reader needs is checked module by module: the finder, timing and alignment patterns,
the dark module, the format information (level M and the mask, with its BCH code, in both copies) and, from version 7,
the version information; then the data itself, read back out of the matrix (unmask, zigzag, de-interleave, mode,
length, bytes) and its error-correction codewords recomputed. Every mask and versions 1 to 10."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QR = ROOT / 'ui' / 'qr.js'
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
HTML = (ROOT / 'ui' / 'index.html').read_text('utf-8')

TEXTS = ['A', 'http://192.168.1.20:7283/', 'https://garlicsaves.com/link?code=ABCD-1234', 'Olá, São Paulo — ação ✓ 日本'] + \
    ['https://example.com/' + 'x' * (n - 20) for n in (60, 100, 120, 140, 160, 200, 211)]

BLOCKS = {1: (10, [(1, 16)]), 2: (16, [(1, 28)]), 3: (26, [(1, 44)]), 4: (18, [(2, 32)]), 5: (24, [(2, 43)]),
          6: (16, [(4, 27)]), 7: (18, [(4, 31)]), 8: (22, [(2, 38), (2, 39)]), 9: (22, [(3, 36), (2, 37)]),
          10: (26, [(4, 43), (1, 44)])}
ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46],
         10: [6, 28, 50]}
MASKS = [lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0, lambda r, c: (r + c) % 3 == 0,
         lambda r, c: (r // 2 + c // 3) % 2 == 0, lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
         lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0, lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0]


def bch(value, poly, shift):
    r = value << shift
    while r.bit_length() >= poly.bit_length():
        r ^= poly << (r.bit_length() - poly.bit_length())
    return (value << shift) | r


# GF(256), x^8 + x^4 + x^3 + x^2 + 1
EXP, LOG = [0] * 512, [0] * 256
x = 1
for i in range(255):
    EXP[i], LOG[x] = x, i
    x <<= 1
    if x & 256:
        x ^= 0x11d
for i in range(255, 512):
    EXP[i] = EXP[i - 255]


def rs_ec(data, n):
    g = [1]
    for i in range(n):
        nxt = [0] * (len(g) + 1)
        for j, c in enumerate(g):
            nxt[j] ^= c
            nxt[j + 1] ^= EXP[LOG[c] + i] if c else 0
        g = nxt
    r = list(data) + [0] * n
    for i in range(len(data)):
        c = r[i]
        if c:
            for j, gj in enumerate(g):
                r[i + j] ^= EXP[LOG[gj] + LOG[c]] if gj else 0
    return r[len(data):]


def function_modules(v):
    """The set of (row, col) that are not data, for version v."""
    n = 17 + 4 * v
    f = set()
    for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= r0 + r < n and 0 <= c0 + c < n:
                    f.add((r0 + r, c0 + c))
    for i in range(n):
        f.add((6, i))
        f.add((i, 6))
    a = ALIGN[v]
    for i, r in enumerate(a):
        for j, c in enumerate(a):
            if (i, j) in ((0, 0), (0, len(a) - 1), (len(a) - 1, 0)):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    f.add((r + dr, c + dc))
    for i in range(9):
        f.add((8, i))
        f.add((i, 8))
    for i in range(8):
        f.add((8, n - 1 - i))
        f.add((n - 1 - i, 8))
    if v >= 7:
        for i in range(18):
            a_, b_ = i // 3, n - 11 + i % 3
            f.add((a_, b_))
            f.add((b_, a_))
    return f


def read_back(m):
    """(version, mask, text bytes) read out of the matrix as a QR reader would, checking every codeword."""
    n = len(m)
    v = (n - 17) // 4
    # format information, first copy
    pos = [(i, 8) for i in range(6)] + [(7, 8), (8, 8), (8, 7)] + [(8, 14 - i) for i in range(9, 15)]
    bits = sum(m[r][c] << i for i, (r, c) in enumerate(pos))
    pos2 = [(8, n - 1 - i) for i in range(8)] + [(n - 15 + i, 8) for i in range(8, 15)]
    bits2 = sum(m[r][c] << i for i, (r, c) in enumerate(pos2))
    assert bits == bits2, 'the two format copies differ'
    raw = bits ^ 0x5412
    assert bch(raw >> 10, 0x537, 10) == raw, 'format BCH'
    level, mask = raw >> 13, (raw >> 10) & 7
    assert level == 0, 'level M'
    if v >= 7:
        vb = sum(m[i // 3][n - 11 + i % 3] << i for i in range(18))
        vb2 = sum(m[n - 11 + i % 3][i // 3] << i for i in range(18))
        assert vb == vb2 == bch(v, 0x1f25, 12), 'version information'
    f = function_modules(v)
    stream = []
    right, up = n - 1, True
    while right > 0:
        if right == 6:
            right = 5
        for k in range(n):
            r = n - 1 - k if up else k
            for c in (right, right - 1):
                if (r, c) not in f:
                    stream.append(m[r][c] ^ MASKS[mask](r, c))
        right -= 2
        up = not up
    cw = [sum(b << (7 - j) for j, b in enumerate(stream[i:i + 8])) for i in range(0, len(stream) // 8 * 8, 8)]
    ec, groups = BLOCKS[v]
    sizes = [d for count, d in groups for _ in range(count)]
    blocks = [[] for _ in sizes]
    at = 0
    for i in range(max(sizes)):
        for b, s in enumerate(sizes):
            if i < s:
                blocks[b].append(cw[at])
                at += 1
    for i in range(ec):
        for b in range(len(sizes)):
            blocks[b].append(cw[at])
            at += 1
    data = []
    for b, s in zip(blocks, sizes):
        assert b[s:] == rs_ec(b[:s], ec), 'error-correction codewords'
        data += b[:s]
    bits = ''.join(format(x, '08b') for x in data)
    assert bits[:4] == '0100', 'byte mode'
    ln = 8 if v < 10 else 16
    length = int(bits[4:4 + ln], 2)
    body = bits[4 + ln:4 + ln + 8 * length]
    return v, mask, bytes(int(body[i:i + 8], 2) for i in range(0, len(body), 8))


SCRIPT = r"""
const {matrix, svg} = require(process.argv[1]);
const texts = JSON.parse(process.argv[2]);
const out = {codes: texts.map(t => matrix(t).map(r => r.map(Number))),
  masks: [...Array(8).keys()].map(k => matrix(texts[1], k).map(r => r.map(Number))),
  tooLong: matrix('y'.repeat(300)), svg: svg('http://192.168.1.20:7283/', 'QR code of <this> address'), none: svg('y'.repeat(300))};
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Codes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = None
        if QR.is_file():
            out = subprocess.run(['node', '-e', SCRIPT, str(QR), json.dumps(TEXTS)], capture_output=True, text=True)
            if out.returncode:
                raise AssertionError(out.stderr)
            cls.r = json.loads(out.stdout)

    def setUp(self):
        self.assertIsNotNone(self.r, 'ui/qr.js is missing')

    def check_patterns(self, m):
        n = len(m)
        v = (n - 17) // 4
        self.assertEqual(n, 17 + 4 * v)
        for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):
            for r in range(7):
                for c in range(7):
                    ring = max(abs(r - 3), abs(c - 3))
                    self.assertEqual(m[r0 + r][c0 + c], int(ring != 2))
        for i in range(8, n - 8):
            self.assertEqual((m[6][i], m[i][6]), (int(i % 2 == 0),) * 2)
        self.assertEqual(m[n - 8][8], 1)                                   # the dark module

    def test_every_text_reads_back(self):
        for text, m in zip(TEXTS, self.r['codes']):
            with self.subTest(text=text[:30]):
                self.check_patterns(m)
                v, mask, got = read_back(m)
                self.assertEqual(got, text.encode('utf-8'))
        versions = [read_back(m)[0] for m in self.r['codes']]
        self.assertEqual(min(versions), 1)
        self.assertEqual(max(versions), 10)
        self.assertIn(7, versions)                                          # with version information

    def test_every_mask(self):
        for k, m in enumerate(self.r['masks']):
            self.assertEqual(read_back(m)[1:], (k, TEXTS[1].encode()))

    def test_too_long_gets_no_code(self):
        self.assertIsNone(self.r['tooLong'])
        self.assertEqual(self.r['none'], '')

    def test_the_svg(self):
        s = self.r['svg']
        self.assertTrue(s.startswith('<svg class="qr" viewBox="0 0 33 33" role="img" aria-label="QR code of &lt;this&gt; address"'))
        self.assertIn('<rect width="33" height="33" fill="#fff"/>', s)             # a four-module quiet zone, light
        self.assertNotIn('<script', s)


class Page(unittest.TestCase):
    def test_loaded_before_the_page(self):
        self.assertLess(HTML.index('<script defer src="qr.js"></script>'), HTML.index('<script defer src="app.js"></script>'))

    def test_where_it_shows(self):
        self.assertIn("${qrOf(link, 'QR code of the GarlicSaves address', 'Or scan it with your phone’s camera.')}", JS)
        self.assertIn('<details class="foot-qr" id="foot-qr" hidden>', HTML)
        self.assertIn('  lanQr();\n', JS)
        start = JS.index('  const PRIVATE_V4 = ')
        rx = JS[start:JS.index('\n', start)]
        hosts = ['192.168.1.20', '10.0.0.5', '172.16.4.2', '172.31.255.1', '127.0.0.1', 'localhost', '172.32.0.1',
                 '8.8.8.8', 'example.com', '192.168.1.20.evil.com']
        if shutil.which('node'):
            out = subprocess.run(['node', '-e', rx + '; console.log(JSON.stringify(%s.map(h => PRIVATE_V4.test(h))))'
                                  % json.dumps(hosts)], capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(out.stdout), [True] * 4 + [False] * 6)
        self.assertIn('if (!box || !PRIVATE_V4.test(location.hostname)) return;', JS)   # not on 127.0.0.1 or a public address


if __name__ == '__main__':
    unittest.main()
