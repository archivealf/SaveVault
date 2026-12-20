"""vodkawrite-162 (Discord thread 1581954378477211700, sentinel_lyons, Windows): saving changes into VODKA's save folder
"didn't apply", the next open said only "Error code: bad_slot", and only running Save Garage as administrator wrote
the save. A write VODKA's folder refuses now says why, with the folder (vodka_write_denied, _readonly, _locked, ...),
VODKA's own files stay exactly as they were, the folder made for the try is taken out again, a version is reported
written only once it reads back as the save and as the list shows it, and a VODKA save that doesn't read says what is
wrong with it and where Save Garage's copy is (vodka_unreadable).

Every VODKA folder here is synthetic (test_vodka_161's helpers: made-up key values, made-up saves), no game data."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import shutil
import stat
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_vodka_161 as T161
from test_vodka_161 import V, P, X, KEYS, USER, SCID, money_jsav, template, snapshot, xbox_save, make_vodka, commit, \
    story_blobs, JS, LANGS, between, node, PA

REL = USER + '/' + SCID


def denied(path=None, winerror=None):
    """The PermissionError Windows gives for a refused write ([WinError 5] Access is denied), as Python raises it."""
    e = PermissionError(13, 'Access is denied', str(path) if path else None)
    if winerror is not None:
        e.winerror = winerror
    return e


class Refused(unittest.TestCase):
    """write_slot when this computer refuses the write, at each step: VODKA's files as they were, nothing of Save
    Garage's left in VODKA's folder, and the error says what refused it and where."""
    setUp, edited = T161.Write.__dict__['setUp'], T161.Write.__dict__['edited']

    def assert_untouched(self, before):
        self.assertEqual(snapshot(self.data), before)                              # VODKA's files, byte for byte
        self.assertEqual(V.read_slot(self.data, self.rel, 'SARC0003')[0], self.a3)   # the original still opens

    def test_permission_error_making_the_version_folder(self):
        before = snapshot(self.data)
        real = pathlib.Path.mkdir

        def mkdir(p, *a, **k):
            if p.name.endswith('.new'):
                raise denied(p, 5)
            return real(p, *a, **k)
        with patch.object(V, 'system_name', return_value='windows'), patch.object(pathlib.Path, 'mkdir', mkdir), \
                self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_write_denied')
        self.assertEqual(e.exception.info['path'], str(self.prov / P.container_folder('SARC0003')))
        self.assertIn('Access is denied', e.exception.detail)
        self.assert_untouched(before)
        self.assertFalse(self.backups.exists())                                     # refused before any copy was made

    def test_controlled_folder_access_refusing_the_files(self):
        """Controlled Folder Access lets the folder be made and refuses the files in it ([WinError 5])."""
        before = snapshot(self.data)
        with patch.object(V, 'system_name', return_value='windows'), \
                patch.object(V, '_write_flushed', side_effect=denied('x', 5)), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_write_denied')
        self.assertNotIn('left', e.exception.info)
        self.assert_untouched(before)

    def test_under_program_files_the_card_says_so(self):
        env = {'ProgramFiles': str(self.data.parent)}
        with patch.dict(os.environ, env), patch.object(V, 'system_name', return_value='windows'), \
                patch.object(V, '_write_flushed', side_effect=denied('x', 5)), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual((e.exception.code, e.exception.info.get('programFiles')), ('vodka_write_denied', True))

    def test_linux_refusal_has_its_own_code(self):
        with patch.object(V, 'system_name', return_value='linux'), \
                patch.object(V, '_write_flushed', side_effect=denied('x')), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_write_denied_linux')

    def test_a_replace_that_fails_after_every_file_was_written(self):
        before = snapshot(self.data)
        for err, code in ((denied('v4', 5), 'vodka_write_denied'), (denied('v4', 32), 'vodka_write_locked'),
                          (OSError(28, 'No space left on device'), 'vodka_disk_full'), (OSError(5, 'I/O error'), 'vodka_write_failed')):
            with self.subTest(code=code), patch.object(V, 'system_name', return_value='windows'), \
                    patch.object(V.os, 'replace', side_effect=err), self.assertRaises(V.VodkaError) as e:
                V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
            self.assertEqual(e.exception.code, code)
            self.assert_untouched(before)                                           # no v4.new left behind either

    def test_a_temp_folder_that_cannot_be_removed_is_named(self):
        c = self.prov / P.container_folder('SARC0003')
        with patch.object(V, 'system_name', return_value='windows'), patch.object(V.os, 'replace', side_effect=denied('v4', 5)), \
                patch.object(V.shutil, 'rmtree'), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.info['left'], str(c / 'v4.new'))
        self.assertEqual(V.current(c)['number'], 3)                                 # a .new folder VODKA skips and removes
        self.assertEqual(V.read_slot(self.data, self.rel, 'SARC0003')[0], self.a3)

    def test_a_first_write_refused_leaves_no_empty_slot_folder(self):
        new = X.encode(money_jsav(cash=5), template(version=X.XBOX, slot='SARC0006', index=6), KEYS)
        before = snapshot(self.data)
        real = pathlib.Path.mkdir

        def mkdir(p, *a, **k):
            if p.name.endswith('.new'):
                raise denied(p, 5)
            return real(p, *a, **k)
        with patch.object(V, 'system_name', return_value='windows'), patch.object(pathlib.Path, 'mkdir', mkdir), \
                self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0006', new, self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_write_denied')
        self.assertEqual(snapshot(self.data), before)                              # the slot folder made for it is gone

    @unittest.skipIf(os.name == 'nt' or (hasattr(os, 'geteuid') and os.geteuid() == 0), 'needs POSIX permissions, not root')
    def test_a_read_only_folder(self):
        c = self.prov / P.container_folder('SARC0003')
        before = snapshot(self.data)
        os.chmod(c, 0o555)
        self.addCleanup(os.chmod, c, 0o755)
        with self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_write_readonly')
        self.assertEqual(e.exception.info['path'], str(c))
        os.chmod(c, 0o755)
        self.assert_untouched(before)
        out = V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)   # writable again
        self.assertEqual((out['version'], out['verified']), (4, True))

    def test_a_file_marked_read_only_on_windows(self):
        """Windows' read-only attribute (FILE_ATTRIBUTE_READONLY) on the file a refused write names."""
        ro = SimpleNamespace(st_file_attributes=V.READ_ONLY_ATTR, st_mode=stat.S_IFREG | 0o444, st_uid=0)
        folder = self.prov / P.container_folder('SARC0003')
        with patch.object(V.os, 'stat', return_value=ro):
            got = V.write_error(denied(folder / 'v3' / '0', 5), folder, system='windows')
        self.assertEqual(got.code, 'vodka_write_readonly')
        rw = SimpleNamespace(st_file_attributes=0x10, st_mode=stat.S_IFDIR | 0o777, st_uid=0)   # a folder's own mark: not it
        with patch.object(V.os, 'stat', return_value=rw):
            self.assertEqual(V.write_error(denied(folder, 5), folder, system='windows').code, 'vodka_write_denied')

    def test_a_backup_that_fails_takes_the_version_folder_out_again(self):
        before = snapshot(self.data)
        with patch.object(V, 'backup', side_effect=V.VodkaError('vodka_backup_failed', '0')), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'vodka_backup_failed')
        self.assert_untouched(before)


class Verified(unittest.TestCase):
    """Never reported written unless it reads back; a version Save Garage wrote can't be the next open's problem."""
    setUp, edited = T161.Write.__dict__['setUp'], T161.Write.__dict__['edited']

    def test_a_written_version_reads_and_lists_as_the_save(self):
        new = self.edited()
        out = V.write_slot(self.data, self.rel, 'SARC0003', new, self.backups, is_running=False)
        self.assertTrue(out['verified'])
        row = next(r for r in V.list_saves(self.data)['saves'] if r['slot'] == 'SARC0003')
        self.assertEqual((row['version'], row['supported'], row['why']), (out['version'], True, None))
        self.assertEqual(V.read_slot(self.data, self.rel, 'SARC0003')[0], new)

    def test_one_that_does_not_read_back_and_cannot_be_renamed_is_made_incomplete(self):
        c = self.prov / P.container_folder('SARC0003')
        real = V.os.replace
        calls = []

        def replace(a, b):
            calls.append((a, b))
            if len(calls) == 2:                                                     # the rename back to v4.new
                raise denied(a, 5)
            return real(a, b)
        with patch.object(V, '_written_ok', return_value=None), patch.object(V.os, 'replace', replace), \
                self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'xbox_verify_failed')
        self.assertFalse((c / 'v4' / 'manifest').exists())                          # torn: VODKA and Save Garage skip it
        self.assertEqual(V.current(c)['number'], 3)
        self.assertEqual(V.read_slot(self.data, self.rel, 'SARC0003')[0], self.a3)

    def test_one_that_cannot_be_taken_out_at_all_is_named(self):
        c = self.prov / P.container_folder('SARC0003')
        real = V.os.replace
        calls = []

        def replace(a, b):
            calls.append(a)
            if len(calls) == 2:
                raise denied(a, 5)
            return real(a, b)
        with patch.object(V, '_written_ok', return_value=None), patch.object(V.os, 'replace', replace), \
                patch.object(V.os, 'unlink', side_effect=denied('manifest', 5)), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual((e.exception.code, e.exception.info['folder']), ('vodka_not_removed', str(c / 'v4')))

    def test_a_short_file_is_caught(self):
        """A blob that isn't the bytes written (a write cut short) is never reported as written."""
        real = V._write_flushed

        def short(path, data):
            return real(path, data[:-1] if path.name == '1' else data)
        with patch.object(V, '_write_flushed', short), self.assertRaises(V.VodkaError) as e:
            V.write_slot(self.data, self.rel, 'SARC0003', self.edited(), self.backups, is_running=False)
        self.assertEqual(e.exception.code, 'xbox_verify_failed')
        self.assertEqual(V.read_slot(self.data, self.rel, 'SARC0003')[0], self.a3)


class Api(unittest.TestCase):
    """/api/vodka/write and /api/vodka/open on a real server (test_vodka_161.VodkaApi's harness)."""
    setUpClass = PA.PlatformApi.__dict__['setUpClass']
    setUp = T161.VodkaApi.__dict__['setUp']
    vopen = T161.VodkaApi.__dict__['vopen']
    with_keys, call, save_edit = (PA.PlatformApi.__dict__[k] for k in ('with_keys', 'call', 'save_edit'))

    def test_a_refused_write_answers_what_refused_it(self):
        self.with_keys()
        st = self.vopen()
        self.save_edit(st, 4242)
        before = snapshot(self.vdata)
        with patch.object(V, 'system_name', return_value='windows'), patch.object(V, '_write_flushed', side_effect=denied('0', 5)):
            code, r = self.call('POST', '/api/vodka/write', {'selectionId': st['selectionId'], 'root': str(self.vdata)})
        self.assertEqual((code, r['error']), (409, 'vodka_write_denied'))           # never internal, never a 200
        self.assertEqual(r['vodka']['path'], str(self.prov / P.container_folder('SARC0003')))
        self.assertEqual(snapshot(self.vdata), before)

    def test_a_written_save_opens_again(self):
        self.with_keys()
        st = self.vopen()
        edited = self.save_edit(st, 777)
        code, out = self.call('POST', '/api/vodka/write', {'selectionId': st['selectionId'], 'root': str(self.vdata)})
        self.assertEqual((code, out.get('verified')), (200, True), out)
        code, _ = self.call('POST', '/api/local-close', {'selectionId': st['selectionId']})
        self.assertEqual(code, 200)
        st = self.vopen()                                                          # the next open: no bad_slot, the edit
        self.assertEqual(st['platform']['vodka']['version'], out['version'])
        asav = V.read_slot(self.vdata, REL, 'SARC0003')[0]
        self.assertEqual(X.decode(asav, KEYS)[0], edited)

    def test_a_save_that_does_not_read_says_why_and_where_the_copy_is(self):
        self.with_keys()
        st = self.vopen()
        self.save_edit(st, 99)
        code, out = self.call('POST', '/api/vodka/write', {'selectionId': st['selectionId'], 'root': str(self.vdata)})
        self.assertEqual(code, 200, out)
        self.call('POST', '/api/local-close', {'selectionId': st['selectionId']})
        c = self.prov / P.container_folder('SARC0003')
        newest = c / ('v%d' % out['version'])
        (newest / '1').write_bytes(b'\0' * len((newest / '1').read_bytes()))      # its Save Game Header, damaged
        code, r = self.call('POST', '/api/vodka/open', {'root': str(self.vdata), 'provider': REL, 'slot': 'SARC0003'})
        self.assertEqual((code, r['error']), (409, 'vodka_unreadable'))
        self.assertEqual(r['vodka']['why'], 'platform_header_mismatch')
        self.assertEqual(r['vodka']['folder'], str(newest))
        kept = pathlib.Path(r['vodka']['backup'])
        self.assertEqual(kept, pathlib.Path(out['backup']) / c.name / 'v3')        # the version Save Garage replaced
        self.assertEqual((kept / '0').read_bytes(), self.a3)

    def test_a_save_whose_files_do_not_read_says_so(self):
        self.with_keys()
        with patch.object(V, 'read_slot', side_effect=denied('0', 5)):
            code, r = self.call('POST', '/api/vodka/open', {'root': str(self.vdata), 'provider': REL, 'slot': 'SARC0003'})
        self.assertEqual((code, r['error'], r['vodka']['why']), (409, 'vodka_unreadable', 'vodka_read_failed'))
        self.assertNotIn('backup', r['vodka'])                                      # no copy kept of this slot yet


# ---------------------------------------------------------------- the page
CODES = ('vodka_write_denied', 'vodka_write_denied_linux', 'vodka_write_readonly', 'vodka_write_locked', 'vodka_disk_full',
         'vodka_write_failed', 'vodka_not_removed', 'vodka_unreadable', 'vodka_read_failed')
CARDS = CODES[:-1]


class Page(unittest.TestCase):
    def test_every_code_has_its_words_and_its_card_in_every_language(self):
        pb = between('  const PB = {', '\n  };\n')
        for code in CODES:
            m = re.search(r"\n    %s: '([^']*)'," % code, JS)
            self.assertTrue(m, code)
            texts = [m.group(1)]
            if code in CARDS:
                card = re.search(r"\n    %s: \{(?:tone: 'warn', )?title: '([^']*)', why: null,\s*steps: \[(.*?)\]\}," % code, pb, re.S)
                self.assertTrue(card, code)
                texts += [card.group(1)] + re.findall(r"'([^']{6,})'", card.group(2))
            for t in texts:
                self.assertNotIn('\u2014', t)
                for lang, d in LANGS.items():
                    self.assertTrue(d.get(t) and d[t] != t, (lang, t))
                    self.assertNotIn('\u2014', d[t], (lang, t))
                    self.assertEqual('VODKA' in d[t], 'VODKA' in t, (lang, t))
        self.assertEqual(len(LANGS), 15)

    def test_the_error_keeps_what_the_engine_said(self):
        self.assertIn("if (data && data.vodka && typeof data.vodka === 'object') e.vodka = data.vodka;", JS)
        self.assertIn("catch (e) { P.error = vodkaFail(e); if (e.code === 'xbox_keys_missing') platLoad(true); }", JS)
        self.assertIn("vodkaBusy = null; vodkaErr = vodkaFail(e);", JS)
        self.assertIn("problemCard(vodkaErr, {level: 3, ctx: {errText: platErr, perm: false}})", JS)
        self.assertIn("...(dest === 'vodka' ? {perm: false} : {})", JS)
        self.assertIn("if (/^vodka_/.test(raw) && e.vodka && typeof e.vodka === 'object') p.vodka = {...e.vodka, code: raw};", JS)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_lines_under_why(self):
        block = between('  const pbPath = ', '  // what a zip or folder with no story save holds')
        script = r"""const esc = s => String(s ?? ''), PLAT_DAMAGED = 'damaged';
const ERR = {platform_slot_mismatch: 'mismatch'};
""" + block + r"""
console.log(JSON.stringify({
  denied: pbVodka({code: 'vodka_write_denied', path: 'C:\\Program Files\\VODKA\\data\\7952987A\\saves\\u\\c\\SARC0003~x', programFiles: true}),
  left: pbVodka({code: 'vodka_write_locked', path: 'D:\\v', left: 'D:\\v\\v4.new'}),
  bad: pbVodka({code: 'vodka_unreadable', why: 'platform_slot_mismatch', folder: 'D:\\v\\v4', backup: 'C:\\sg\\b\\v3', path: 'D:\\data'}),
  odd: pbVodka({code: 'vodka_unreadable', why: 'something_new', folder: 'D:\\v\\v4'}),
  gone: pbVodka({code: 'vodka_not_removed', path: 'D:\\v', folder: 'D:\\v\\v4'}),
  none: pbVodka(null)}));"""
        out = node(script)
        self.assertIn('VODKA’s save folder:</span> <code dir="ltr" data-no-i18n>C:\\Program Files\\VODKA', out['denied'])
        self.assertIn('This folder is inside Program Files', out['denied'])
        self.assertIn('VODKA removes it itself', out['left'])
        self.assertIn('D:\\v\\v4.new', out['left'])
        self.assertIn('What’s wrong with it:</span> <span>mismatch</span>', out['bad'])
        self.assertIn('The version that doesn’t read:</span> <code dir="ltr" data-no-i18n>D:\\v\\v4</code>', out['bad'])
        self.assertIn('A copy Save Garage kept of this save:</span> <code dir="ltr" data-no-i18n>C:\\sg\\b\\v3</code>', out['bad'])
        self.assertNotIn('D:\\data', out['bad'])
        self.assertIn('<span>damaged</span>', out['odd'])
        self.assertNotIn('A copy Save Garage kept', out['odd'])
        self.assertIn('The folder to delete:</span> <code dir="ltr" data-no-i18n>D:\\v\\v4</code>', out['gone'])
        self.assertEqual(out['none'], '')


if __name__ == '__main__':
    unittest.main()
