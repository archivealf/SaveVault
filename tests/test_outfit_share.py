"""Outfit share codes and outfit files (engine/outfitshare.py, ui/outfitshare.js, docs/outfit-share.md; 1.52.0, a
player's "share outfits via codes or through files"; 1.57.0 the shorter SG2 codes, SG1 still read): round trips, the page's and the engine's code and file being the
same, a typo anywhere caught by the checksum, the limits, someone else's malicious input (huge, bad hashes, script tags,
unknown fields), the other character's outfit, and an imported outfit going through the Outfit editor's own check (the
synthetic saves of test_outfits; nothing from a real save). The JavaScript half runs under Node when Node is installed."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import base64
import json
import random
import shutil
import struct
import subprocess
import unittest
import zlib

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import outfitdata as D
import outfiteditor as X
import outfitshare as S
import sharecode2 as sc2
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = ROOT / 'ui' / 'outfitshare.js'
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
SPARE = 0x6d89bedc                                                 # an outfit slot (empty in the fixture)
EMPTY_J = 0x563e915a
BASE = '44e21c90'
GENERIC = 'cbe62f7c'


def code_of(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


def bundled(who, name):
    return next(o for o in D.OUTFITS if o['who'] == who and o['name'] == name)


def raw_code(letter, body, version='SG1'):
    """A code with a correct checksum around any bytes (what a crafted code looks like)."""
    crc = zlib.crc32((version + letter).encode() + body) & 0xffffffff
    return '%s-%s-%s' % (version, letter, base64.urlsafe_b64encode(body + struct.pack('>I', crc)).decode().rstrip('='))


def rand_kits(n, seed=1):
    r = random.Random(seed)
    out, seen = [], set()
    while len(out) < n:
        g = r.getrandbits(32) or 1
        if g not in seen:
            seen.add(g)
            out.append(['%08x' % g, '%08x' % (r.getrandbits(32) or 1)])
    return out


CROCK = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'


def sg2_code(letter, fields):
    """An SG2 code from raw bit fields [(value, nbits)] with a correct checksum (what a crafted code looks like)."""
    w = sc2.Writer()
    for x, n in fields:
        w.put(x, n)
    return 'SG2-%s-%s' % (letter, sc2.to_crockford('SG2' + letter, *w.bits()))


class Code(unittest.TestCase):
    """1.57.0: encode writes SG2 (engine/sharecode2.py); every SG1 code still reads exactly as before."""

    def test_round_trip_every_bundled_outfit(self):
        for o in D.OUTFITS:
            with self.subTest(o['name']):
                want = {'character': o['who'], 'label': o['label'], 'flag': o['flag'], 'kits': [list(k) for k in o['kits']]}
                c = S.encode(o['who'], o['kits'], o['label'], o['flag'])
                self.assertRegex(c, r'^SG2-%s-[0-9A-HJKMNP-TV-Z]{1,5}(-[0-9A-HJKMNP-TV-Z]{1,5})*$' % ('L' if o['who'] == 'lucia' else 'J'))
                self.assertEqual(S.decode(c), want)
                old = S.encode_sg1(o['who'], o['kits'], o['label'], o['flag'])          # the SG1 code of 1.52.0 to 1.56.0
                self.assertTrue(old.startswith('SG1-'))
                self.assertEqual(S.decode(old), want)
                self.assertLess(len(c), len(old))

    def test_the_sg1_example_reads_as_it_did(self):
        # the documented example and an outfit a player shared (Discord), read as 1.56.0 read them
        self.assertEqual(S.decode('SG1-L-y-YvfAAAAUTiHJACXWG6WwDrKGmPAKUKekY'),
                         {'character': 'lucia', 'label': GENERIC, 'flag': 0, 'kits': [['5d61ba5b', BASE], ['eb28698f', BASE]]})
        old = 'SG1-J-9ZvCagAAAkTiHJD0-kD2CyoEMqYAmMRPMAADtJ4PAb37awUAa_vcGgCpbGSGAPY0P4cArXL7fgB4JMonAHs9wD0AyQbhyACvHFW5'
        o = S.decode(old)
        self.assertEqual((o['character'], o['label'], len(o['kits'])), ('jason', 'f59bc26a', 11))
        self.assertEqual(S.encode_sg1(o['character'], o['kits'], o['label'], o['flag']), old)
        new = S.encode(o['character'], o['kits'], o['label'], o['flag'])
        self.assertEqual(S.decode(new), o)
        self.assertLess(len(new), len(old) - 25)

    def test_examples_in_the_docs(self):
        doc = (ROOT / 'docs' / 'outfit-share.md').read_text('utf-8')
        lines = [x.strip() for x in doc.splitlines()]
        sg2 = [x for x in lines if x.startswith('SG2-') and ' ' not in x]
        sg1 = [x for x in lines if x.startswith('SG1-') and ' ' not in x]
        self.assertEqual(len(sg2), 2)
        self.assertEqual(S.decode(sg2[0]), S.decode('SG1-L-y-YvfAAAAUTiHJACXWG6WwDrKGmPAKUKekY'))
        self.assertIn('SG1-L-y-YvfAAAAUTiHJACXWG6WwDrKGmPAKUKekY', sg1)
        for c in sg2:
            o = S.decode(c)
            self.assertEqual(S.encode(o['character'], o['kits'], o['label'], o['flag']), c)
        self.assertEqual(S.decode(sg2[1]), S.decode(next(x for x in sg1 if x.startswith('SG1-J-'))))

    def test_sixty_garments_fit_a_chat_message(self):
        kits = rand_kits(60)                                       # every StateName different and no garment known: the longest
        c = S.encode('jason', kits, GENERIC, 999)
        self.assertLess(len(c), S.MAX_CODE)                        # and Discord's 2,000
        self.assertEqual(S.MAX_CODE, 1500)
        self.assertEqual(S.decode(c)['kits'], kits)
        self.assertEqual(len(S.encode_sg1('jason', kits, GENERIC, 999)), 742)
        self.assertEqual(code_of(lambda: S.encode('jason', rand_kits(61), GENERIC)), 'share_bad_code')

    def test_chat_wrapping_typing_and_case(self):
        c = S.encode('lucia', bundled('lucia', 'Police')['kits'], bundled('lucia', 'Police')['label'])
        want = S.decode(c)
        data = c[6:]
        for pasted in ('`%s`' % c, '```\n%s\n```' % c, '  %s\n' % c, c[:20] + '\n' + c[20:], '"%s"' % c, c.lower(),
                       c[:6] + data.replace('-', ''), c[:6] + data.replace('-', ' '), c[:6] + data.replace('0', 'O').replace('1', 'l'),
                       'Police look\nCode: **%s**.' % c, 'sg2-l-' + data.replace('1', 'I').lower()):
            self.assertEqual(S.decode(pasted), want, pasted)
        self.assertEqual(S.decode(S.encode('lucia', [['5d61ba5b', BASE]], GENERIC))['kits'], [['5d61ba5b', BASE]])

    def test_every_one_character_typo_is_caught(self):
        c = S.encode('lucia', bundled('lucia', 'Police')['kits'], bundled('lucia', 'Police')['label'])
        head = len('SG2-L-')
        for i in range(head, len(c)):
            if c[i] == '-':
                continue
            for ch in (CROCK[(CROCK.index(c[i]) + 1) % 32], CROCK[(CROCK.index(c[i]) + 17) % 32], 'U', '_', '+'):
                typo = c[:i] + ch + c[i + 1:]
                self.assertEqual(code_of(lambda: S.decode(typo)), 'share_checksum', (i, ch))
        flat = c[:head] + c[head:].replace('-', '')
        for i in range(head, len(flat) - 1):                       # a character left out, two swapped
            self.assertEqual(code_of(lambda: S.decode(flat[:i] + flat[i + 1:])), 'share_checksum')
            if flat[i] != flat[i + 1]:
                self.assertEqual(code_of(lambda: S.decode(flat[:i] + flat[i + 1] + flat[i] + flat[i + 2:])), 'share_checksum')
        self.assertEqual(code_of(lambda: S.decode(c[:-1])), 'share_checksum')
        self.assertEqual(code_of(lambda: S.decode(c + '0')), 'share_checksum')
        self.assertEqual(code_of(lambda: S.decode(c + 'A')), 'share_checksum')

    def test_sg1_typos_are_still_caught(self):
        c = S.encode_sg1('lucia', bundled('lucia', 'Police')['kits'], bundled('lucia', 'Police')['label'])
        head = len('SG1-L-')
        alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
        for i in range(head, len(c)):
            for ch in (alphabet[(alphabet.index(c[i]) + 1) % 64], alphabet[(alphabet.index(c[i]) + 37) % 64]):
                typo = c[:i] + ch + c[i + 1:]
                self.assertEqual(code_of(lambda: S.decode(typo)), 'share_checksum', (i, ch))
        for i in range(head, len(c) - 1):                          # a character left out, two swapped
            self.assertIn(code_of(lambda: S.decode(c[:i] + c[i + 1:])), ('share_checksum',))
            if c[i] != c[i + 1]:
                self.assertEqual(code_of(lambda: S.decode(c[:i] + c[i + 1] + c[i] + c[i + 2:])), 'share_checksum')
        self.assertEqual(code_of(lambda: S.decode(c[:head] + c[head:].replace('A', '+', 1) if 'A' in c[head:] else c + '+')), 'share_checksum')

    def test_the_character_and_version_are_under_the_checksum(self):
        c = S.encode('jason', bundled('jason', 'Diver')['kits'], bundled('jason', 'Diver')['label'])
        self.assertEqual(code_of(lambda: S.decode(c.replace('SG2-J-', 'SG2-L-'))), 'share_checksum')
        self.assertEqual(code_of(lambda: S.decode(c.replace('SG2-J-', 'SG2-X-'))), 'share_bad_code')
        self.assertEqual(code_of(lambda: S.decode(c.replace('SG2-', 'SG1-'))), 'share_checksum')   # read as SG1: not base64url's
        old = S.encode_sg1('jason', bundled('jason', 'Diver')['kits'], bundled('jason', 'Diver')['label'])
        self.assertEqual(code_of(lambda: S.decode(old.replace('SG1-J-', 'SG1-L-'))), 'share_checksum')
        self.assertEqual(code_of(lambda: S.decode(old.replace('SG1-', 'SG2-'))), 'share_checksum')

    def test_version_and_not_a_code(self):
        c = S.encode('lucia', [['5d61ba5b', BASE]], GENERIC)
        self.assertEqual(code_of(lambda: S.decode(c.replace('SG2-', 'SG3-'))), 'share_version')
        self.assertEqual(code_of(lambda: S.decode(c.replace('SG2-', 'SG0-'))), 'share_version')
        for bad, want in (('', 'share_empty'), ('   \n', 'share_empty'), (None, 'share_empty'), ('hello', 'share_not_code'),
                          ('SG2L' + c[5:], 'share_not_code'), ('https://example.com/SG2-L-AAAA', 'share_not_code'),
                          ('SG2-L-' + 'A' * 2000, 'share_too_long'), ('x' * 10 ** 6, 'share_too_long')):
            self.assertEqual(code_of(lambda: S.decode(bad)), want, repr(bad)[:40])

    def test_a_newer_table_set_is_share_version(self):
        n = sc2.SETS
        # set n + 1 (gamma(n)): a Save Garage whose tables grew wrote it; this one can't read it, and says so
        w = sc2.Writer()
        w.gamma(n)
        self.assertEqual(code_of(lambda: S.decode(sg2_code('L', [(w.v, w.n), (0, 2), (0, 1), (0, 6)]))), 'share_version')

    def test_crafted_sg2_codes_with_a_good_checksum(self):
        t = 1
        L = lambda name: sc2.ref_width(name, t)
        gi = sc2.index('garments', t)
        known = next(iter(gi))
        base = (sc2.index('states', t)[int(BASE, 16)], L('states'))
        lab = (sc2.index('labels', t)[int(GENERIC, 16)], L('labels'))
        head = [(1, 1), (1, 1), (0, 1)]                              # set 1, a name, no flag
        ok = head + [lab, (0b010, 3), base, (1, 6), (gi[known], L('garments'))]
        self.assertEqual(S.decode(sg2_code('L', ok))['kits'], [['%08x' % known, BASE]])
        n_g = sc2.D.VERSIONS[0]['garments']
        cases = {
            'bits left over': ok + [(0, 5)],
            'a 1 in the padding': ok + [(1, 1)],
            'short': ok[:-1],
            'garment index past the table': ok[:-1] + [(n_g + 1, L('garments'))],
            'a known garment written whole': ok[:-1] + [(n_g, L('garments')), (known, 32)],
            'zero garment': ok[:-1] + [(n_g, L('garments')), (0, 32)],
            'a garment twice': head + [lab, (0b010, 3), base, (2, 6), (gi[known], L('garments')), (gi[known], L('garments'))],
            'too many garments': head + [lab, (0b010, 3), base, (61, 6)] + [(i, L('garments')) for i in range(61)],
            'state index out of range': head + [lab, (0b011, 3), base, base, (1, 6), (gi[known], L('garments')), (2, 1)],
            'a state listed twice': head + [lab, (0b011, 3), base, base, (2, 6), (gi[known], L('garments')), (0, 1), (gi[known] + 1, L('garments')), (1, 1)],
            'a state not used': head + [lab, (0b011, 3), base, (0, L('states')), (1, 6), (gi[known], L('garments')), (0, 1)],
            'flag over 999': [(1, 1), (1, 1), (1, 1), lab, (1000, 10), (0b010, 3), base, (1, 6), (gi[known], L('garments'))],
            'flag bit and flag 0': [(1, 1), (1, 1), (1, 1), lab, (0, 10), (0b010, 3), base, (1, 6), (gi[known], L('garments'))],
            'garments without a name': [(1, 1), (0, 1), (0, 1), (0b010, 3), base, (1, 6), (gi[known], L('garments'))],
            'flag without garments': [(1, 1), (1, 1), (1, 1), lab, (1, 10), (1, 1), (0, 6)],
        }
        for what, fields in cases.items():
            with self.subTest(what):
                self.assertEqual(code_of(lambda: S.decode(sg2_code('L', fields))), 'share_bad_code')
        self.assertEqual(code_of(lambda: S.decode('SG2-L-' + '0' * 4)), 'share_checksum')   # nothing but a checksum's worth
        self.assertEqual(S.decode(sg2_code('J', [(1, 1), (0, 1), (0, 1), (1, 1), (0, 6)])),
                         {'character': 'jason', 'label': '00000000', 'flag': 0, 'kits': []})

    def test_crafted_sg1_codes_with_a_good_checksum(self):
        lab = struct.pack('>IHB', int(GENERIC, 16), 0, 1) + struct.pack('>I', int(BASE, 16))
        ok = lab + struct.pack('>B', 1) + struct.pack('>IB', 0x5d61ba5b, 0)
        self.assertEqual(S.decode(raw_code('L', ok))['kits'], [['5d61ba5b', BASE]])
        cases = {
            'trailing bytes': ok + b'\0',
            'short': ok[:-2],
            'state index out of range': lab + struct.pack('>B', 1) + struct.pack('>IB', 0x5d61ba5b, 1),
            'zero garment': lab + struct.pack('>B', 1) + struct.pack('>IB', 0, 0),
            'zero state': struct.pack('>IHB', int(GENERIC, 16), 0, 1) + struct.pack('>I', 0) + struct.pack('>B', 1) + struct.pack('>IB', 0x5d61ba5b, 0),
            'a garment twice': lab + struct.pack('>B', 2) + struct.pack('>IB', 0x5d61ba5b, 0) * 2,
            'too many garments': lab + struct.pack('>B', 61) + b''.join(struct.pack('>IB', 0x1000 + i, 0) for i in range(61)),
            'too many states': struct.pack('>IHB', int(GENERIC, 16), 0, 61) + b'\0\0\0\1' * 61 + b'\0',
            'flag over 999': struct.pack('>IHB', int(GENERIC, 16), 1000, 1) + ok[7:],
            'garments without a name': struct.pack('>IHB', 0, 0, 1) + ok[7:],
            'flag without garments': struct.pack('>IHBB', int(GENERIC, 16), 1, 0, 0),
            'empty': b'',
        }
        for what, body in cases.items():
            with self.subTest(what):
                self.assertEqual(code_of(lambda: S.decode(raw_code('L', body))), 'share_bad_code')
        self.assertEqual(S.decode(raw_code('J', struct.pack('>IHBB', 0, 0, 0, 0))), {'character': 'jason', 'label': '00000000', 'flag': 0, 'kits': []})


class File(unittest.TestCase):
    def outfit(self, who='lucia', name='Police'):
        o = bundled(who, name)
        return {'character': who, 'label': o['label'], 'flag': o['flag'], 'kits': [list(k) for k in o['kits']], 'name': name,
                'pieces': {o['kits'][0][0]: 'A piece'}}

    def test_round_trip_and_a_pack(self):
        pack = [self.outfit(), self.outfit('jason', 'Diver')]
        text = S.build_file(pack)
        self.assertEqual(json.loads(text)['format'], 'save-garage-outfits')
        self.assertEqual(S.parse_file(text), pack)
        self.assertEqual(S.parse_file(text.encode('utf-8')), pack)
        self.assertEqual(S.read({'file': text})['outfits'], pack)

    def test_the_earlier_export_is_read(self):
        b, _ = X.apply(T.save(), {'jason': {'slots': {'%08x' % EMPTY_J: {'kits': bundled('jason', 'Diver')['kits'], 'label': bundled('jason', 'Diver')['label']}}}})
        ex = X.export(b, 'jason', '%08x' % EMPTY_J)
        (o,) = S.parse_file(json.dumps(ex))
        self.assertEqual((o['character'], o['kits'], o['name']), ('jason', [list(k) for k in bundled('jason', 'Diver')['kits']], 'Diver'))

    def test_strict_reading(self):
        good = {'format': 'save-garage-outfits', 'version': 1, 'outfits': [self.outfit()]}

        def with_(fn):
            x = json.loads(json.dumps(good))
            fn(x)
            return json.dumps(x)
        o = lambda x: x['outfits'][0]
        cases = {
            'share_bad_file': [
                'not json', '[]', '{}', json.dumps({**good, 'format': 'other'}), json.dumps({**good, 'extra': 1}),
                with_(lambda x: o(x).update(extra=1)), with_(lambda x: o(x).update(character='bob')),
                with_(lambda x: o(x).update(character='__proto__')), with_(lambda x: o(x).pop('kits')),
                with_(lambda x: o(x).update(character=['lucia'])), with_(lambda x: o(x).update(character={'lucia': 1})),
                with_(lambda x: o(x).update(label='0xcbe62f7c')), with_(lambda x: o(x).update(label='cbe62f7')),
                with_(lambda x: o(x).update(label='zzzzzzzz')), with_(lambda x: o(x).update(label='cbe62f7c0')),
                with_(lambda x: o(x)['kits'].append(['1234567g', BASE])), with_(lambda x: o(x)['kits'].append([12345678, BASE])),
                with_(lambda x: o(x)['kits'].append(['12345678', 'abc'])), with_(lambda x: o(x)['kits'].append(['12345678'])),
                with_(lambda x: o(x)['kits'].append(['00000000', BASE])), with_(lambda x: o(x)['kits'].append(o(x)['kits'][0])),
                with_(lambda x: o(x).update(kits=rand_kits(61))), with_(lambda x: o(x).update(flag=1000)),
                with_(lambda x: o(x).update(flag=True)), with_(lambda x: o(x).update(flag=1.5)),
                with_(lambda x: o(x).update(name='<script>alert(1)</script>')), with_(lambda x: o(x).update(name='<img src=x onerror=alert(1)>')),
                with_(lambda x: o(x).update(name='x' * 101)), with_(lambda x: o(x).update(name='a\u0000b')),
                with_(lambda x: o(x).update(pieces={'5d61ba5b': '<b>'})), with_(lambda x: o(x).update(pieces={'0badf00d': 'not in it'})),
                with_(lambda x: o(x).update(pieces=['x'])), with_(lambda x: x.update(outfits=[])), with_(lambda x: x.update(outfits={})),
                '{"format": "save-garage-outfits", "version": 1, "outfits": [' * 2000, '{"a": NaN}',
                json.dumps({**good, '__proto__': {'x': 1}}),
            ],
            'share_version': [json.dumps({**good, 'version': 2}), json.dumps({**good, 'version': '1'})],
            'share_too_big': [json.dumps({**good, 'outfits': [self.outfit()] * 51}), ' ' * (S.MAX_FILE + 1) + json.dumps(good)],
        }
        for want, texts in cases.items():
            for t in texts:
                with self.subTest(want=want, text=t[:60]):
                    self.assertEqual(code_of(lambda: S.parse_file(t)), want)
        self.assertEqual(len(S.parse_file(json.dumps({**good, 'outfits': [self.outfit()] * 50}))), 50)
        self.assertEqual(code_of(lambda: S.parse_file(b'\xff\xfe')), 'share_bad_file')
        self.assertEqual(code_of(lambda: S.read({'nothing': 1})), 'share_empty')

    def test_upper_case_hashes_become_lower_case(self):
        x = self.outfit()
        x['kits'] = [[g.upper(), s.upper()] for g, s in x['kits']]
        (o,) = S.parse_file(json.dumps({'format': 'save-garage-outfits', 'version': 1, 'outfits': [{**x, 'pieces': {}}]}))
        self.assertEqual(o['kits'], [list(k) for k in bundled('lucia', 'Police')['kits']])


class ThroughTheEditorsCheck(unittest.TestCase):
    """An imported outfit is an Outfit editor target like any other: outfiteditor.check and apply decide."""

    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def put(self, b, who, slot, o, allow=False):
        return X.apply(b, {who: {'slots': {'%08x' % slot: S.target(o, allow)}}})

    def test_shared_from_one_save_into_another(self):
        o = bundled('jason', 'Diver')
        src, _ = X.apply(self.b, {'jason': {'slots': {'%08x' % EMPTY_J: {'kits': o['kits'], 'label': o['label']}}}})
        ex = X.export(src, 'jason', '%08x' % EMPTY_J)
        c = S.encode('jason', ex['kits'], ex['label'], ex['flag'])
        out, log = self.put(T.save(), 'jason', EMPTY_J, S.decode(c))           # another save
        self.assertEqual(X.export(out, 'jason', '%08x' % EMPTY_J), ex)
        (f,) = S.parse_file(S.build_file([S.decode(c)]))
        self.assertEqual(self.put(out, 'jason', EMPTY_J, f), (out, []))        # the same outfit again: nothing to write

    def test_catalogue_pieces_she_lacks_are_added_to_the_wardrobe(self):
        o = S.decode(S.encode('lucia', [['5d61ba5b', BASE], ['eb28698f', BASE], ['94a5a47a', BASE]], GENERIC))
        out, log = X.apply(self.b, {'lucia': {'slots': {'%08x' % SPARE: S.target(o)}, 'acknowledgeUnverified': True}})
        self.assertEqual([x['what'] for x in log], ['items', 'outfits'])

    def test_the_same_refusals_as_building_it_by_hand(self):
        gaiter = S.decode(S.encode('lucia', [['796bab68', BASE], ['5d61ba5b', BASE]], GENERIC))   # a costume piece she can't own
        e = {'lucia': {'slots': {'%08x' % SPARE: S.target(gaiter)}, 'acknowledgeUnverified': True}}
        self.assertEqual(code_of(lambda: X.apply(self.b, e)), 'unowned_garment')
        pieces = X.check_pieces(self.b, e)['lucia']['%08x' % SPARE]
        self.assertIn('unowned_garment', pieces['796bab68'])
        # the outfit's own allow switch, as in the editor
        e['lucia']['slots']['%08x' % SPARE] = S.target(gaiter, allow_unwritten=True)
        self.assertIn('unwritten_garment', X.check(self.b, e)['lucia']['%08x' % SPARE])
        for g, want in (('e54125f5', 'hides_outfit'), ('%08x' % sorted(X.garmentdrops.DROPPED)[0], 'garment_dropped')):
            o = S.decode(S.encode('lucia', [[g, BASE]], GENERIC))
            self.assertEqual(code_of(lambda: self.put(self.b, 'lucia', SPARE, o, True)), want)   # PS5-proven refusals stay, even allowed
            self.assertIsNotNone(code_of(lambda: self.put(self.b, 'lucia', SPARE, o)))
        bad_state = S.decode(S.encode('lucia', [['5d61ba5b', '12345678']], GENERIC))
        self.assertEqual(code_of(lambda: self.put(self.b, 'lucia', SPARE, bad_state)), 'bad_state')
        bad_label = S.decode(S.encode('lucia', [['5d61ba5b', BASE]], '12345678'))
        self.assertEqual(code_of(lambda: self.put(self.b, 'lucia', SPARE, bad_label)), 'bad_label')

    def test_jasons_outfit_cant_go_on_lucia(self):
        o = S.decode(S.encode('jason', [['f8511dd0', '7374b376']], GENERIC))     # one of Jason's catalogue T-shirts
        self.assertEqual(o['character'], 'jason')
        self.assertEqual(code_of(lambda: self.put(self.b, 'lucia', SPARE, o)), 'not_compatible')
        self.assertIn("This outfit is Jason’s, so it can’t go on Lucia", APP)                 # the page says so first
        self.assertIn("This outfit is Lucia’s, so it can’t go on Jason", APP)

    def test_the_worn_slot_is_never_a_target(self):
        o = S.decode(S.encode('lucia', [['5d61ba5b', BASE]], GENERIC))
        worn = X.read(self.b)['characters'][0]['current']['slot']
        self.assertEqual(code_of(lambda: X.apply(self.b, {'lucia': {'slots': {worn: S.target(o)}}})), 'not_offered')
        self.assertIn("sl.slot !== c.current?.slot", APP)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    """ui/outfitshare.js: the same codes and files as the engine's."""

    def js(self, body):
        script = f"const S = require({json.dumps(str(JS))});\nconst out = (() => {{ {body} }})();\nconsole.log(JSON.stringify(out));"
        r = subprocess.run(['node', '-'], input=script, capture_output=True, text=True, encoding='utf-8', timeout=60)   # on stdin: a long script is too long for argv
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_the_same_codes_as_the_engine(self):
        outfits = [(o['who'], [list(k) for k in o['kits']], o['label'], o['flag']) for o in D.OUTFITS]
        outfits += [('jason', rand_kits(60, 7), GENERIC, 999), ('lucia', [], '00000000', 0)]
        codes = self.js(f"return {json.dumps(outfits)}.map(([w, k, l, f]) => S.encode(w, k, l, f));")
        for (who, kits, label, flag), c in zip(outfits, codes):
            self.assertEqual(c, S.encode(who, kits, label, flag))
        back = self.js(f"return {json.dumps(codes)}.map(c => S.decode(c));")
        self.assertEqual(back, [S.decode(c) for c in codes])
        old = self.js(f"return {json.dumps(outfits)}.map(([w, k, l, f]) => S.encodeSG1(w, k, l, f));")   # the SG1 writer, kept
        self.assertEqual(old, [S.encode_sg1(*o) for o in outfits])
        self.assertEqual(self.js(f"return {json.dumps(old)}.map(c => S.decode(c));"), back)

    def test_the_same_refusals(self):
        c = S.encode('lucia', bundled('lucia', 'Police')['kits'], bundled('lucia', 'Police')['label'])
        good = S.build_file([{'character': 'lucia', 'label': GENERIC, 'flag': 0, 'kits': [['5d61ba5b', BASE]], 'name': 'x'}])
        lab = struct.pack('>IHB', int(GENERIC, 16), 0, 1) + struct.pack('>I', int(BASE, 16))
        c1 = S.encode_sg1('lucia', bundled('lucia', 'Police')['kits'], bundled('lucia', 'Police')['label'])
        ok = [(1, 1), (1, 1), (0, 1), (sc2.index('labels', 1)[int(GENERIC, 16)], sc2.ref_width('labels', 1)), (0b010, 3),
              (sc2.index('states', 1)[int(BASE, 16)], sc2.ref_width('states', 1)), (1, 6), (5, sc2.ref_width('garments', 1))]
        inputs = [c[:10] + ('B' if c[10] != 'B' else 'C') + c[11:], c[:-1], c.replace('SG2-L-', 'SG2-J-'), c.replace('SG2', 'SG3'),
                  c.lower(), c.replace('-', ' ').replace('SG2 L ', 'SG2-L-'), c + 'U', c[:-1] + '_',
                  sg2_code('L', ok), sg2_code('L', ok + [(0, 5)]), sg2_code('L', ok[:-1]), sg2_code('L', [(0, 1), (0, 1)]),
                  c1[:10] + ('B' if c1[10] != 'B' else 'C') + c1[11:], c1[:-1], c1.replace('SG1-L-', 'SG1-J-'), c1,
                  'hello', '', 'SG1-L-' + 'A' * 2000, c1[:-1] + '+', raw_code('L', lab + b'\x01' + struct.pack('>IB', 0x5d61ba5b, 3)),
                  raw_code('L', lab + b'\x01' + struct.pack('>IB', 0x5d61ba5b, 0) + b'\0'), '`%s`' % c]
        got = self.js(f"return {json.dumps(inputs)}.map(t => {{ try {{ S.decode(t); return null; }} catch (e) {{ return e.code; }} }});")
        self.assertEqual(got, [code_of(lambda: S.decode(t)) for t in inputs])
        files = [good, good.replace('"name": "x"', '"name": "<script>alert(1)</script>"'), good.replace('"5d61ba5b"', '"5d61ba5"'),
                 good.replace('"5d61ba5b"', '"0x5d61ba5b"'), good.replace('"flag": 0', '"flag": 0, "extra": 1'), good.replace('"version": 1', '"version": 2'),
                 json.dumps({'format': 'save-garage-outfits', 'version': 1, 'outfits': [json.loads(good)['outfits'][0]] * 51}), 'nope',
                 good.replace('"flag": 0', '"flag": 0, "__proto__": {"x": 1}'), good.replace('"character": "lucia"', '"character": "constructor"'),
                 ' ' * (S.MAX_FILE + 1) + good, good.replace('"character": "lucia"', '"character": ["lucia"]')]
        got = self.js(f"return {json.dumps(files)}.map(t => {{ try {{ return S.parseFile(t).length; }} catch (e) {{ return e.code; }} }});")
        want = []
        for t in files:
            try:
                want.append(len(S.parse_file(t)))
            except fl.FeatureError as e:
                want.append(str(e))
        self.assertEqual(got, want)
        self.assertEqual(want[0], 1)

    def test_files_the_page_writes_the_engine_reads(self):
        pack = [{'character': 'lucia', 'label': GENERIC, 'flag': 0, 'kits': [['5d61ba5b', BASE]], 'name': 'Bunny <night>\nout',
                 'pieces': {'5d61ba5b': 'Fishnet Tights (Black)'}},
                {'character': 'jason', 'label': GENERIC, 'flag': 1, 'kits': rand_kits(60, 3), 'name': 'x' * 300}]
        text, name = self.js(f"return [S.buildFile({json.dumps(pack)}), S.fileName('Lucia-Bunny <pj> ../../x')];")
        got = S.parse_file(text)
        self.assertEqual(got[0]['name'], 'Bunny  night  out')                    # cleaned, never refused for the sender's own words
        self.assertEqual(len(got[1]['name']), 100)
        self.assertEqual([o['kits'] for o in got], [o['kits'] for o in pack])
        self.assertTrue(name.endswith('.sgoutfit.json') and '/' not in name and '<' not in name and '..' not in name)


class Page_(unittest.TestCase):
    """Static checks on the page: the module is loaded, the Share buttons are where the brief puts them, and the new
    texts are in all 14 languages."""
    NEW = ['Share', 'Copy code', 'Download file', 'Import a shared outfit', 'Open outfit file', 'Read the code', 'Outfit code',
           'Put it in', 'Put it in this outfit', 'Outfits in this file', 'Name in the game:', 'replaced', 'Outfit {0} (empty)',
           'Paste a code first, or open an outfit file.',
           'This code doesn’t add up: a character is wrong or missing. Copy the whole code again and paste it, or if you typed it, check each character.',
           'That isn’t an outfit code. Outfit codes start with SG2-L- or SG1-L- (Lucia), SG2-J- or SG1-J- (Jason).',
           'From a code (SG2-… or SG1-…) or an outfit file.',
           'This code or file was made by a newer version of Save Garage. Update Save Garage, then try again.',
           'This outfit is Jason’s, so it can’t go on Lucia: their clothes don’t fit each other. Switch to Jason to import it.',
           'This outfit is Lucia’s, so it can’t go on Jason: their clothes don’t fit each other. Switch to Lucia to import it.',
           'Switch to Jason', 'Switch to Lucia', 'This outfit passes the Outfit editor’s check.',
           'Imported into Outfit {0}. Check it, then press Save edits to this save.']

    def test_loaded_before_app_js(self):
        html = (ROOT / 'ui' / 'index.html').read_text('utf-8')
        self.assertLess(html.index('src="outfitshare.js"'), html.index('src="app.js"'))
        # 1.57.0: the short codes' tables and code before it (ui/sharecode2.js)
        self.assertLess(html.index('src="sharecode2-data.js"'), html.index('src="sharecode2.js"'))
        self.assertLess(html.index('src="sharecode2.js"'), html.index('src="outfitshare.js"'))

    def test_share_buttons_and_import(self):
        self.assertIn("oshMenu(`of:${c.key}:${o.id}`", APP)                        # each ready-made outfit
        self.assertIn("oshMenu(`ofs:${who}:${r.slot}`", APP)                       # each of Your outfit slots
        self.assertIn("oshMenu(`oe:${who}:${sel}`", APP)                           # the Outfit editor
        self.assertIn("api('/api/outfit-editor/import', kind === 'code' ? {code: text} : {file: text})", APP)
        self.assertIn("oeSet(s.file, who, OSH.slot, oshTarget(o, c, OSH.slot))", APP)   # the editor's own path, never a write
        self.assertIn("api('/api/outfit-editor/check', {file, edit})", APP)

    def test_translated(self):
        self.assertEqual(len(LANGS), 15)
        for lang, d in LANGS.items():
            for k in self.NEW:
                with self.subTest(lang=lang, key=k):
                    self.assertTrue(d.get(k), k)


if __name__ == '__main__':
    unittest.main()
