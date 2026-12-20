# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""tools/i18n_audit.py, the developer tool that audits ui/i18n/*.json and compares two releases. Every test builds its own
small repository in a temporary folder (malformed files included), so nothing here depends on the real translations: a
translation slip in a future release can't fail this suite. The one test on the real folder only checks that the tool
runs; it asserts nothing about what it finds."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL = ROOT / 'tools' / 'i18n_audit.py'
spec = importlib.util.spec_from_file_location('i18n_audit', TOOL)
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
HAVE_GIT = shutil.which('git') is not None

DE = {'Save Garage': 'Save Garage', 'Open the garage': 'Garage öffnen', 'Imported {0} cars.': '{0} Autos importiert.',
      '{0} of {1} added': '{1} Autos, davon {0} hinzugefügt', 'Lucia, km': 'Lucia, km', 'PS5': 'PS5',
      'Choose gta6_save_tool.py from the folder.': 'Wähle gta6_save_tool.py aus dem Ordner.',
      'Error code CE-100028-1 on the PS5': 'Fehlercode CE-100028-1 auf der PS5',
      'Press the button, then wait for the page.': 'Drücke die Taste und warte auf die Seite.'}
TR = {'Save Garage': 'Save Garage', 'Open the garage': 'Garajı aç', 'Imported {0} cars.': '{0} araç içe aktarıldı.',
      '{0} of {1} added': '{1} araçtan {0} tanesi eklendi', 'Lucia, km': 'Lucia, km', 'PS5': 'PS5',
      'Choose gta6_save_tool.py from the folder.': 'Klasörden gta6_save_tool.py dosyasını seçin.',
      'Error code CE-100028-1 on the PS5': 'PS5’te CE-100028-1 hata kodu',
      'Press the button, then wait for the page.': 'Düğmeye basın, sonra sayfayı bekleyin.'}


def dump(d):
    return ('{\n' + ',\n'.join(f'{json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}' for k, v in d.items()) + '\n}\n').encode('utf-8')


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='i18n_audit_')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = pathlib.Path(self.tmp)

    def write(self, files, html=None):
        d = self.root / 'ui' / 'i18n'
        d.mkdir(parents=True, exist_ok=True)
        for old in d.glob('*.json'):
            old.unlink()
        for code, data in files.items():
            (d / f'{code}.json').write_bytes(data if isinstance(data, bytes) else dump(data))
        if html is not None:
            (self.root / 'ui' / 'index.html').write_text(html, encoding='utf-8')

    def audit(self, files=None, **kw):
        if files is not None:
            self.write(files, kw.pop('html', None))
        repo = A.Repo(str(self.root))
        return A.audit(repo, kw.pop('keep', set()), kw.pop('only', []))

    def codes(self, res, lang=None):
        return sorted({(f['code'], f['key']) for f in res['findings'] if lang in (None, f['lang'])})

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        out.buffer = io.BytesIO()
        with contextlib.redirect_stderr(err):
            real = sys.stdout
            sys.stdout = out
            try:
                code = A.main(['--root', str(self.root), *args])
            finally:
                sys.stdout = real
        return code, out.buffer.getvalue().decode('utf-8'), err.getvalue()


class Structure(Fixture):
    def test_clean_files_have_no_findings_and_names_stay_in_english(self):
        res = self.audit({'de': DE, 'tr': TR})
        self.assertEqual(res['findings'], [])
        self.assertEqual(res['stats']['tr']['translated'], len(TR))
        self.assertEqual(res['stats']['tr']['kept_as_is'], 3)               # Save Garage, Lucia, km and PS5 stay in English

    def test_invalid_json_and_unicode_are_definite_errors(self):
        bad = {'de': DE, 'tr': dump(TR)[:-10], 'xx': b'{"a": "\xff"}', 'yy': dump(DE).replace(b'Garage \xc3\xb6ffnen', b'Garage \xef\xbf\xbdffnen'),
               'zz': b'{"Open the garage": "\\ud800 x"}', 'nn': b'{"Open the garage": NaN}'}
        res = self.audit(bad)
        got = {(f['lang'], f['code']) for f in res['findings'] if f['severity'] == 'error'}
        self.assertIn(('tr', 'invalid-json'), got)
        self.assertIn(('xx', 'invalid-unicode'), got)
        self.assertIn(('yy', 'invalid-unicode'), got)          # U+FFFD: text that was damaged on the way
        self.assertIn(('zz', 'invalid-unicode'), got)          # a lone surrogate can't be written as UTF-8
        self.assertIn(('nn', 'invalid-json'), got)             # JSON.parse refuses NaN
        self.assertFalse(res['stats']['tr']['readable'])
        self.assertNotIn(('tr', 'missing-key'), got)           # an unreadable file is one error, not hundreds

    def test_bom_is_only_a_warning(self):
        res = self.audit({'de': b'\xef\xbb\xbf' + dump(DE), 'tr': TR})
        self.assertEqual([(f['code'], f['severity']) for f in res['findings']], [('bom', 'warning')])

    def test_duplicate_keys_are_reported_with_their_lines(self):
        raw = dump(DE).replace(b'"PS5": "PS5"', b'"PS5": "PS5",\n"Open the garage": "Garage zwei"')
        res = self.audit({'de': raw, 'tr': TR})
        dup = [f for f in res['findings'] if f['code'] == 'duplicate-key']
        self.assertEqual([(f['lang'], f['key'], f['severity']) for f in dup], [('de', 'Open the garage', 'error')])
        self.assertIn('lines', dup[0]['message'])
        self.assertEqual(dup[0]['file'], 'ui/i18n/de.json')

    def test_empty_and_wrong_type_values(self):
        d = dict(TR, **{'Open the garage': '  ', 'PS5': 5})
        res = self.audit({'de': DE, 'tr': d})
        got = {(f['code'], f['key']) for f in res['findings']}
        self.assertEqual(got, {('empty-translation', 'Open the garage'), ('bad-value-type', 'PS5')})
        self.assertEqual(res['stats']['tr']['empty'], 2)

    def test_missing_key_and_a_key_only_one_language_has(self):
        de = dict(DE, **{'Only in German': 'Nur Deutsch', 'Press {0} times': 'Drücke {0} Mal', 'Press 5 times': 'Drücke 5 Mal'})
        tr = {k: v for k, v in TR.items() if k != 'PS5'}
        res = self.audit({'de': de, 'fr': dict(DE), 'tr': dict(tr, **{'Press {0} times': '{0} kez bas'})})
        got = {(f['lang'], f['code'], f['key'], f['severity']) for f in res['findings']}
        self.assertEqual(got, {('tr', 'missing-key', 'PS5', 'error'),                   # two other files have it
                               ('fr', 'missing-key', 'Press {0} times', 'error'),         # de and tr have it
                               ('de', 'extra-key', 'Only in German', 'warning'),           # one file alone: a warning, nothing missing elsewhere
                               ('de', 'extra-key', 'Press 5 times', 'warning')})
        self.assertEqual((res['stats']['tr']['missing'], res['stats']['de']['missing']), (1, 0))
        twin = [f for f in res['findings'] if f['key'] == 'Press 5 times'][0]
        self.assertIn("'Press {0} times'", twin['message'])             # a number written out, where the others have a placeholder

    def test_placeholders_missing_duplicated_modified_but_reordering_is_fine(self):
        for val, code in (('Autos importiert.', 'placeholder-missing'), ('{0} {0} Autos importiert.', 'placeholder-duplicated'),
                          ('{0} {1} Autos importiert.', 'placeholder-modified'), ('{ 0} Autos importiert.', 'placeholder-missing'),
                          ('{0 Autos importiert.', 'placeholder-missing')):
            with self.subTest(val=val):
                res = self.audit({'de': dict(DE, **{'Imported {0} cars.': val}), 'tr': TR})
                self.assertIn((code, 'Imported {0} cars.'), self.codes(res), val)
        res = self.audit({'de': dict(DE, **{'{0} of {1} added': '{0} von {1}', 'Imported {0} cars.': 'Autos: {0}'}), 'tr': TR})
        self.assertEqual(res['findings'], [])
        reordered = self.audit({'de': DE, 'tr': TR})                      # {1} before {0} in both files above
        self.assertEqual(reordered['findings'], [])

    def test_markup_must_match_and_be_balanced(self):
        key = 'Click <b>here</b> &amp; wait<br>'
        base = {'de': dict(DE, **{key: 'Hier <b>klicken</b> &amp; warten<br>'}), 'tr': dict(TR, **{key: 'Buraya <b>tıkla</b> &amp; bekle<br>'})}
        self.assertEqual(self.audit(base)['findings'], [])
        for val in ('Hier <b>klicken &amp; warten<br>', 'Hier <b>klicken</i> &amp; warten<br>', 'Hier klicken &amp; warten<br>',
                    'Hier <b>klicken</b> & warten<br>', 'Hier <b>klicken</b> &amp; warten<br> <'):
            with self.subTest(val=val):
                res = self.audit({'de': dict(DE, **{key: val}), 'tr': base['tr']})
                self.assertEqual([(f['code'], f['lang']) for f in res['findings']], [('broken-markup', 'de')], val)

    def test_technical_identifiers_must_survive_translation(self):
        k1, k2, k3 = 'Choose gta6_save_tool.py from the folder.', 'Error code CE-100028-1 on the PS5', 'Open https://savegarage.dev/guide now.'
        de = dict(DE, **{k1: 'Wähle gta6_save_tool aus dem Ordner.', k2: 'Fehlercode CE-100028 auf der PS5',
                         k3: 'Öffne https://savegarage.dev/guide jetzt.', '[data-act="upload"]': '[data-act="hochladen"]'})
        tr = dict(TR, **{k3: 'Şimdi https://savegarage.dev/guide adresini açın.', '[data-act="upload"]': '[data-act="upload"]'})
        res = self.audit({'de': de, 'tr': tr})
        self.assertEqual([(f['lang'], f['code'], f['key']) for f in res['findings'] if f['severity'] == 'error'],
                         [('de', 'technical-identifier-modified', k) for k in (k1, k2, '[data-act="upload"]')])
        self.assertEqual([f['code'] for f in res['findings'] if f['lang'] == 'tr'], [])    # a suffix after the identifier is fine

    def test_whitespace_at_the_edges(self):
        res = self.audit({'de': dict(DE, **{'Open the garage': 'Garage öffnen '}), 'tr': TR})
        self.assertEqual([(f['code'], f['severity']) for f in res['findings']], [('edge-whitespace', 'warning')])


class Regressions(Fixture):
    """Defects found in review of the first patch."""

    def test_lone_surrogate_gives_a_report_not_a_traceback(self):
        self.write({'de': DE, 'tr': TR, 'zz': b'{"Open the garage": "\\ud800 x", "Bad \\udfff key": "y"}'})
        for fmt in ('text', 'json', 'markdown'):
            with self.subTest(fmt=fmt):
                code, out, err = self.run_main('--all', '--format', fmt)
                self.assertEqual((code, err), (0, ''))
                self.assertIn('invalid-unicode', out)
                self.assertIn('\\ud800', out)                                  # shown escaped, as valid text
        code, _, _ = self.run_main('--all', '--strict', '--output', str(self.root / 'r.json'), '--format', 'json')
        self.assertEqual(code, 1)
        rep = json.loads((self.root / 'r.json').read_bytes().decode('utf-8'))
        self.assertTrue(any(f['code'] == 'invalid-unicode' and f['lang'] == 'zz' for f in rep['findings']))

    def test_a_key_only_one_file_has_is_still_checked(self):
        de = dict(DE, **{'Only null': None, 'Only empty': '  ', 'Only {0} here': 'Nur hier', 'Only <b>bold</b>': 'Nur <b>fett'})
        res = self.audit({'de': de, 'fr': dict(DE), 'tr': TR})
        got = {(f['code'], f['key']) for f in res['findings'] if f['severity'] == 'error'}
        self.assertEqual(got, {('bad-value-type', 'Only null'), ('empty-translation', 'Only empty'),
                               ('placeholder-missing', 'Only {0} here'), ('broken-markup', 'Only <b>bold</b>')})
        self.assertEqual(sum(1 for f in res['findings'] if f['code'] == 'extra-key'), 4)   # still advisory about the key itself
        self.assertEqual(res['stats']['de']['missing'] + res['stats']['tr']['missing'], 0)  # and nothing is missing elsewhere
        self.assertEqual(res['stats']['de']['translated'], len(DE))                         # extras are not counted in coverage

    def test_a_key_the_page_html_uses_is_required_everywhere(self):
        html = '<p>Open the garage</p><p>Page only text here.</p>'
        de = dict(DE, **{'Page only text here.': 'Nur Seitentext hier.', 'Lonely leftover': 'Einsam'})
        res = self.audit({'de': de, 'tr': TR, 'fr': dict(DE)}, html=html)
        got = {(f['lang'], f['code'], f['key'], f['severity']) for f in res['findings']}
        self.assertEqual(got, {('tr', 'missing-key', 'Page only text here.', 'error'), ('fr', 'missing-key', 'Page only text here.', 'error'),
                               ('de', 'extra-key', 'Lonely leftover', 'warning')})       # the ambiguous one stays a warning
        (self.root / 'ui' / 'index.html').unlink()
        self.assertEqual(self.audit({'de': de, 'tr': TR, 'fr': dict(DE)})['stats']['tr']['missing'], 0)   # without the HTML it is ambiguous


class Advisory(Fixture):
    def test_untranslated_text_is_a_warning_but_game_names_and_units_are_not(self):
        sentence = 'Press the button, then wait for the page.'
        res = self.audit({'de': dict(DE, **{sentence: sentence}), 'tr': TR})
        self.assertEqual([(f['lang'], f['code'], f['severity']) for f in res['findings']], [('de', 'untranslated-suspect', 'warning')])
        names = {'Car Editor Studio': 'Car Editor Studio', 'Hot rod': 'Hot rod', 'Jason, km': 'Jason, km', 'Ammu-Nation': 'Ammu-Nation',
                 'style="width:{0}%"': 'style="width:{0}%"', '3D model': '3D model'}
        res = self.audit({'de': dict(DE, **names), 'tr': dict(TR, **names)})
        self.assertEqual([f['key'] for f in res['findings']], ['Hot rod', 'Hot rod'])    # two lowercase words: for a person to judge
        res = self.audit({'de': dict(DE, **{sentence: sentence}), 'tr': TR}, keep={sentence.lower()})
        self.assertEqual(res['findings'], [])                                           # --keep: meant to stay

    def test_english_left_inside_a_translation_and_missing_script(self):
        k = 'Save the cars and wait for the page.'
        res = self.audit({'de': dict(DE, **{k: 'Speichere die Autos and wait for the page.'}), 'tr': dict(TR, **{k: 'Arabaları kaydet ve The Cartel Heist bitene kadar bekle.'}),
                          'ja': dict(DE, **{k: 'Save the cars and wait for the page.'}), 'ko': dict(DE, **{k: '자동차를 저장하세요'})})
        got = {(f['lang'], f['code']) for f in res['findings'] if f['key'] == k}
        self.assertIn(('de', 'mixed-language'), got)
        self.assertNotIn(('tr', 'mixed-language'), got)          # a title in English is the game's name
        self.assertIn(('ja', 'untranslated-suspect'), got)
        self.assertNotIn(('ko', 'untranslated-suspect'), got)

    def test_terminology_flags_a_term_translated_two_ways(self):
        keys = {f'Garage number {i}': f'Garaj numarası {i}' for i in range(30)}
        odd = {'Garage full': 'Otopark dolu', 'Garage empty': 'Otopark boş'}
        res = self.audit({'tr': {**TR, 'Garage': 'Garaj', **keys, **odd}, 'de': {**DE, 'Garage': 'Garage', **{k: v for k, v in keys.items()}, **odd}})
        t = [f for f in res['findings'] if f['code'] == 'terminology']
        self.assertEqual([(f['lang'], f['key'], f['severity']) for f in t], [('tr', 'Garage', 'warning')])
        self.assertEqual(t[0]['detail']['inconsistent'], ['Garage empty', 'Garage full'])

    def test_page_text_missing_from_every_locale_file(self):
        html = '<p>Open the garage</p><p>A brand new <b>sentence</b> here.</p><span data-no-i18n>Save Garage 2026</span><script>var a = "Hidden text here";</script>'
        res = self.audit({'de': DE, 'tr': TR}, html=html)
        self.assertEqual([(f['code'], f['key']) for f in res['findings']], [('html-source-uncollected', 'A brand new'), ('html-source-uncollected', 'here.'), ('html-source-uncollected', 'sentence')])

    def test_units_follow_ui_i18n_js(self):
        self.assertEqual(A.units('Imported 3 favourites.'), ['Imported {0} favourites.'])
        self.assertEqual(A.units('Nothing found. Try 5 words, like PS5.'), ['Nothing found.', 'Nothing found. Try {0} words, like PS5.', 'Try {0} words, like PS5.'])
        self.assertEqual(A.units('{1} of {0}'), ['{0} of {1}'])
        self.assertEqual(A.units('{0} 12%'), [])


class Reports(Fixture):
    def test_the_tool_never_writes_a_locale_file(self):
        self.write({'de': DE, 'tr': dump(TR)[:-9]})
        before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob('*') if p.is_file()}
        for fmt in ('text', 'json', 'markdown'):
            self.run_main('--all', '--format', fmt)
        self.assertEqual({p: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob('*') if p.is_file()}, before)

    def test_strict_fails_on_errors_only(self):
        self.write({'de': DE, 'fr': DE, 'tr': TR})
        self.assertEqual(self.run_main('--strict')[0], 0)
        self.write({'de': dict(DE, **{'Press the button, then wait for the page.': 'Press the button, then wait for the page.'}), 'fr': DE, 'tr': TR})
        code, out, _ = self.run_main('--strict', '--all')
        self.assertEqual(code, 0, 'a warning must not fail CI')
        self.assertIn('untranslated-suspect', out)
        self.write({'de': dict(DE, **{'Imported {0} cars.': 'Autos importiert.'}), 'fr': DE, 'tr': {k: v for k, v in TR.items() if k != 'PS5'}})
        self.assertEqual(self.run_main('--strict')[0], 1)
        self.assertEqual(self.run_main()[0], 0, 'without --strict the exit code is 0')
        self.assertEqual(self.run_main('--strict', '--ignore', 'placeholder-missing', '--ignore', 'missing-key')[0], 0)
        self.assertEqual(self.run_main('--strict', '--language', 'tr')[0], 1)

    def test_usage_problems_exit_with_2(self):
        self.write({'de': DE, 'tr': TR})
        for args in (['--language', 'en'], ['--language', 'xx'], ['--until', 'HEAD'], ['--ignore', 'nope'], ['--rev', 'v9', '--since', 'v1']):
            with self.subTest(args=args):
                code, _, err = self.run_main(*args)
                self.assertEqual(code, 2)
                self.assertIn('i18n_audit:', err)
        shutil.rmtree(self.root / 'ui')
        self.assertEqual(self.run_main()[0], 2)

    def test_coverage_json_and_markdown(self):
        tr = {k: v for k, v in TR.items() if k != 'PS5'}
        self.write({'de': DE, 'fr': DE, 'tr': tr})
        code, out, _ = self.run_main('--all', '--format', 'json')
        rep = json.loads(out)
        self.assertEqual(rep['languages'], ['de', 'fr', 'tr'])
        self.assertEqual(rep['summary']['per_language']['tr']['coverage_percent'], f'{100 * (len(DE) - 1) / len(DE):.2f}')
        self.assertEqual(rep['summary']['per_language']['de']['coverage_percent'], '100.00')
        f = [x for x in rep['findings'] if x['lang'] == 'tr'][0]
        self.assertEqual((f['file'], f['key'], f['code'], f['severity'], f['english']), ('ui/i18n/tr.json', 'PS5', 'missing-key', 'error', 'PS5'))
        md = self.run_main('--all', '--format', 'markdown')[1]
        self.assertIn('| tr |', md)
        self.assertIn('### tr: missing-key (definite error), 1', md)
        self.assertIn('| tr | 8 | 8 | 1 | 0 | 88.89 |', md)
        self.assertIn('key: PS5', md)
        txt = self.run_main('--language', 'tr')[1]
        self.assertIn('[ERROR] tr: missing-key', txt)
        self.assertNotIn('de.json', txt)

    def test_output_file_and_limit(self):
        many = {f'Garage text number {i} here': f'Garaj {i}' for i in range(40)}
        self.write({'de': {**DE, **many}, 'tr': {**TR, **{k: k for k in many}}})
        out = self.root / 'report.md'
        self.assertEqual(self.run_main('--all', '--format', 'markdown', '--output', str(out))[1], '')
        self.assertEqual(out.read_text('utf-8').count('Garage text number'), 80)          # 40 sentences, twice: no limit in markdown
        self.assertIn('... and 15 more', self.run_main('--language', 'tr', '--limit', '25')[1])

    def test_same_bytes_every_run_whatever_the_hash_seed(self):
        self.write({'de': DE, 'tr': {**TR, 'Press the button, then wait for the page.': 'Press the button, then wait for the page.'}})
        outs = set()
        for seed in ('0', '1', '12345'):
            for fmt in ('text', 'json', 'markdown'):
                r = subprocess.run([sys.executable, '-I', str(TOOL), '--root', str(self.root), '--all', '--format', fmt],
                                   capture_output=True, env={**os.environ, 'PYTHONHASHSEED': seed})
                outs.add((fmt, r.stdout))
        self.assertEqual(len(outs), 3)


@unittest.skipUnless(HAVE_GIT, 'git is not installed')
class Comparison(Fixture):
    def git(self, *args):
        subprocess.run(['git', '-C', self.tmp, '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', '-c', 'commit.gpgsign=false', *args],
                       check=True, capture_output=True)

    def commit(self, tag, files, html=None):
        self.write(files, html)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', tag)
        self.git('tag', tag)

    def setUp(self):
        super().setUp()
        self.git('init', '-q')
        old = 'The car is parked in the garage.'
        de1 = {**DE, old: 'Das Auto steht in der Garage.', 'Gone soon': 'Bald weg'}
        self.commit('v1', {'de': de1, 'fr': dict(de1), 'tr': {**TR, old: 'Araba garajda duruyor.', 'Gone soon': 'Yakında gidecek'}})
        new = 'The car is now parked in the garage.'
        de2 = {**{k: v for k, v in DE.items()}, new: 'Das Auto steht jetzt in der Garage.', 'Brand new text': 'Brandneuer Text',
               'Open the garage': 'Garage aufmachen', old: 'Das Auto steht in der Garage.'}
        self.commit('v2', {'de': de2, 'fr': dict(de2), 'tr': {**TR, old: 'Araba garajda duruyor.', new: 'Araba şimdi garajda duruyor.'}})
        self.new, self.old = new, old

    def compare(self, *args):
        code, out, err = self.run_main('--since', 'v1', '--until', 'v2', '--format', 'json', *args)
        self.assertEqual(code, 0, err)
        return json.loads(out)['comparison']

    def test_added_removed_modified_and_reworded(self):
        c = self.compare('--all')
        self.assertEqual([r['key'] for r in c['added']], ['Brand new text', self.new])
        self.assertEqual([r['key'] for r in c['removed']], ['Gone soon'])          # in no language file any more
        by = {r['key']: r for r in c['added']}
        self.assertEqual(by[self.new]['similar']['key'], self.old)
        self.assertIsNone(by['Brand new text']['similar'])
        self.assertEqual(by['Brand new text']['languages']['de'], {'status': 'translated', 'translation': 'Brandneuer Text', 'findings': []})
        self.assertEqual(by['Brand new text']['languages']['tr']['status'], 'missing')
        self.assertEqual(by['Brand new text']['languages']['tr']['findings'], ['missing-key'])
        self.assertEqual(by[self.new]['similar']['translations']['tr'], 'Araba garajda duruyor.')
        self.assertEqual([(x['lang'], x['key'], x['old'], x['new']) for x in c['translations_changed']],
                         [(lang, 'Open the garage', 'Garage öffnen', 'Garage aufmachen') for lang in ('de', 'fr')])
        self.assertEqual(c['per_language']['tr']['added_missing'], 1)
        self.assertEqual(c['per_language']['de']['keys_removed'], 1)       # Gone soon left the German file

    def test_one_language_report_shows_the_english_and_the_translation(self):
        code, out, _ = self.run_main('--since', 'v1', '--until', 'v2', '--language', 'tr', '--format', 'markdown')
        self.assertEqual(code, 0)
        self.assertIn('1. EN: Brand new text\n   TR (missing)', out)
        self.assertIn(f'EN: {self.new}\n   TR (translated): Araba şimdi garajda duruyor.', out)
        self.assertIn('similar earlier text', out)
        self.assertNotIn('Brandneuer', out)

    def test_working_tree_is_not_read_when_comparing_revisions(self):
        (self.root / 'ui' / 'i18n' / 'tr.json').write_bytes(b'not json at all')
        c = self.compare('--all')
        self.assertEqual(c['per_language']['tr']['added_missing'], 1)

    def test_revision_names_and_hashes_are_in_the_report_and_audit_rev(self):
        c = self.compare()
        head = subprocess.run(['git', '-C', self.tmp, 'rev-parse', 'v2'], capture_output=True, text=True).stdout.strip()
        self.assertEqual((c['until']['name'], c['until']['commit']), ('v2', head))
        code, out, _ = self.run_main('--rev', 'v1', '--format', 'json', '--strict')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['revision']['rev'], 'v1')
        code, out, _ = self.run_main('--format', 'json')                      # the working tree says which commit it sits on
        self.assertEqual(json.loads(out)['revision'], {'rev': 'working tree', 'commit': head, 'locale_files_modified': False})
        (self.root / 'ui' / 'i18n' / 'de.json').write_bytes(dump({'x': 'y'}))
        self.assertTrue(json.loads(self.run_main('--format', 'json')[1])['revision']['locale_files_modified'])
        self.git('checkout', '-q', '--', 'ui')
        code, _, err = self.run_main('--since', 'v1', '--until', 'v404')
        self.assertEqual(code, 2)
        self.assertIn('unknown revision', err)
        code, out, _ = self.run_main('--since', 'v1', '--format', 'json')       # --until defaults to HEAD
        self.assertEqual(json.loads(out)['comparison']['until']['name'], 'HEAD')


class RealFiles(unittest.TestCase):
    def test_the_tool_runs_on_the_real_translations(self):
        """Only that it runs and reads every file; what it finds is for a person to read."""
        repo = A.Repo(str(ROOT))
        res = A.audit(repo, set(), [])
        files = sorted(p.stem for p in (ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(sorted(res['stats']), files)
        self.assertTrue(all(st['readable'] for st in res['stats'].values()))


if __name__ == '__main__':
    unittest.main()
