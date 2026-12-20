"""Which cloud container a send writes, 1.58.0 (drewsilverhand, Discord thread 1580809227742609440, 1.57.0 on Windows).

Send to Xbox stopped at xbox_uploading with xbox_cloud_failed "Select one exact container fileName from the backup
index". A send reads the cloud's container list again first and looks the save's container up there by fileName
(backup.select_container); the message meant none (or more than one) had that name. Now:
- none: xbox_save_not_in_cloud (deleted on the Xbox, or an older download than the cloud), with its own card;
- the same name in other upper/lower case only: used for a send of edits, where the version and manifest must still be
  exactly the download's (otherwise xbox_cloud_changed); never for a restore, never next to an exact match;
- two different list entries of one name: xbox_save_ambiguous; the same entry listed twice (paging) is one container;
- Show details names the fileName and the counts, never the account.

Fakes only: never contacts Xbox, starts PowerShell or uses player data."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402  (puts engine/ on the path)
import test_problem_cards as PC                           # noqa: E402
from xbox_cloud import backup, errors                     # noqa: E402
from xbox_cloud.common import ToolError                   # noqa: E402
from xbox_cloud.errors import CodedError                  # noqa: E402
from xbox_cloud.storage import Storage                    # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NAME = 'SARC0003,savedGame'


def index(*names):
    return {'containers': [{'container': {'fileName': n, 'etag': '1'}, 'atoms': []} for n in names]}


class Select(unittest.TestCase):
    def code(self, data, name=NAME, **kw):
        with self.assertRaises(CodedError) as e:
            backup.select_container(data, name, **kw)
        return e.exception

    def test_exactly_one(self):
        data = index('SARC0001,savedGame', NAME)
        self.assertIs(backup.select_container(data, NAME, 'cloud'), data['containers'][1])

    def test_none_in_the_cloud(self):
        e = self.code(index('SARC0001,savedGame', 'SARC0015,savedGame'), where='cloud')
        self.assertEqual(e.code, 'xbox_save_not_in_cloud')
        self.assertTrue(e.detail.startswith(NAME + ': 0 container(s) in the Xbox cloud'), e.detail)
        self.assertIn('0 more only in other upper/lower case', e.detail)
        self.assertIn('it lists 2: SARC0001,savedGame, SARC0015,savedGame', e.detail)
        self.assertEqual(errors.classify(e), ('xbox_save_not_in_cloud', e.detail))

    def test_none_in_the_download_is_the_slot_card(self):
        self.assertEqual(self.code(index('SARC0001,savedGame')).code, 'xbox_no_such_slot')

    def test_empty_cloud(self):
        e = self.code(index(), where='cloud')
        self.assertEqual(e.code, 'xbox_save_not_in_cloud')
        self.assertIn('it lists 0: none', e.detail)

    def test_other_case_only_when_asked(self):
        data = index('sarc0003,savedgame')
        self.assertIs(backup.select_container(data, NAME, 'cloud', fold_case=True), data['containers'][0])
        e = self.code(data, where='cloud')                 # a restore never takes it
        self.assertEqual(e.code, 'xbox_save_not_in_cloud')
        self.assertIn('1 more only in other upper/lower case (sarc0003,savedgame)', e.detail)

    def test_exact_next_to_other_case_is_refused(self):
        for fold in (False, True):
            e = self.code(index(NAME, 'sarc0003,SAVEDGAME'), where='cloud', fold_case=fold)
            self.assertEqual(e.code, 'xbox_save_ambiguous')
            self.assertIn(NAME + ': 1 container(s)', e.detail)

    def test_two_in_other_case_are_refused(self):
        e = self.code(index('sarc0003,savedgame', 'SARC0003,SAVEDGAME'), where='cloud', fold_case=True)
        self.assertEqual(e.code, 'xbox_save_ambiguous')
        self.assertIn('2 more only in other upper/lower case', e.detail)

    def test_two_exact_are_refused(self):
        e = self.code(index(NAME, NAME), where='cloud', fold_case=True)
        self.assertEqual(e.code, 'xbox_save_ambiguous')
        self.assertIn(NAME + ': 2 container(s)', e.detail)

    def test_a_long_list_is_shortened(self):
        e = self.code(index(*['SARC%04d,savedGame' % i for i in range(30)]), name='X', where='cloud')
        self.assertIn('it lists 30:', e.detail)
        self.assertIn('SARC0019,savedGame, and 10 more', e.detail)
        self.assertNotIn('SARC0020', e.detail)


class ListContainers(unittest.TestCase):
    def storage(self, *pages):
        s = Storage.__new__(Storage)
        replies = iter(pages)
        def call(method, suffix='', **kw):
            body = next(replies)
            return SimpleNamespace(json=lambda: body, content=json.dumps(body).encode())
        s.call = call
        return s

    def test_the_same_entry_twice_is_one_container(self):
        a = {'fileName': NAME, 'etag': '1', 'clientFileTime': '2026-12-10T10:00:00Z'}
        s = self.storage({'blobs': [a], 'pagingInfo': {'continuationToken': 't1'}},
                         {'blobs': [dict(a), {'fileName': 'SARC0015,savedGame', 'etag': '4'}]})
        containers, pages = s.list_containers()
        self.assertEqual([c['fileName'] for c in containers], [NAME, 'SARC0015,savedGame'])
        self.assertEqual(len(pages), 2)                     # the raw pages stay as the cloud gave them

    def test_two_different_entries_of_one_name_are_refused(self):
        s = self.storage({'blobs': [{'fileName': NAME, 'etag': '1'}, {'fileName': NAME, 'etag': '2'}]})
        with self.assertRaises(CodedError) as e:
            s.list_containers()
        self.assertEqual(e.exception.code, 'xbox_save_ambiguous')
        self.assertIn(NAME, e.exception.detail)

    def test_a_nameless_entry_is_still_refused(self):
        with self.assertRaises(ToolError):
            self.storage({'blobs': [{'etag': '1'}]}).list_containers()


class Sends(unittest.TestCase):
    """A whole send against the synthetic cloud (test_xbox_cloud.MemoryStorage)."""
    setUp, tearDown = TX.CloudRoundTrips.setUp, TX.CloudRoundTrips.tearDown
    change_moderate_save = TX.CloudRoundTrips.change_moderate_save

    def rename(self, old, new):
        st = self.c.storage
        st.entries[new] = st.entries.pop(old)
        st.versions[new] = st.versions.pop(old)

    def failed(self, restore=False):
        with self.assertRaises(ToolError) as e:
            self.c.upload(restore)
        self.assertFalse(self.c.storage.locked)             # the lock is given back
        self.assertEqual(self.c.transfer['status'], 'error')
        return errors.classify(e.exception)

    def test_a_save_deleted_on_the_xbox(self):
        s, _ = self.change_moderate_save()
        st = self.c.storage
        del st.entries[s['container']], st.versions[s['container']]
        before = copy.deepcopy(st.entries)
        code, detail = self.failed()
        self.assertEqual(code, 'xbox_save_not_in_cloud')
        self.assertTrue(detail.startswith(s['container'] + ': 0 container(s) in the Xbox cloud'), detail)
        self.assertIn('it lists 1: SARC0015,savedGame', detail)
        self.assertNotIn(st.identity.xuid, detail)          # no account in Show details
        self.assertEqual(st.writes, [])
        self.assertEqual(st.entries, before)
        self.assertIsNone(self.c.restore_point)

    def test_the_cloud_name_in_other_case_same_version_is_sent_there(self):
        s, raw = self.change_moderate_save()
        cloud = s['container'].lower()
        self.rename(s['container'], cloud)
        self.c.upload()
        self.assertEqual(self.c.transfer['status'], 'verified')
        st = self.c.storage
        self.assertEqual(st.writes, [cloud])
        self.assertNotIn(s['container'], st.entries)        # nothing new made under the download's name
        data = next(a for a in st.entries[cloud]['atoms'] if a['name'] == TX.X.BLOB_DATA)
        self.assertEqual(st.objects[data['atom']], raw)
        journal = json.loads(next((self.c.root / 'transfers').glob('*/journal.json')).read_text('utf-8'))
        self.assertIn({'name': s['container'], 'cloud': cloud},
                      [{k: e[k] for k in ('name', 'cloud')} for e in journal['events'] if e['stage'] == 'CloudNameCase'])
        self.assertEqual([c['name'] for c in journal['containers']], [cloud])

    def test_the_cloud_name_in_other_case_with_a_new_version_is_a_changed_save(self):
        s, _ = self.change_moderate_save()
        self.rename(s['container'], s['container'].upper())
        self.c.storage.versions[s['container'].upper()] += 1
        code, _ = self.failed()
        self.assertEqual(code, 'xbox_cloud_changed')
        self.assertEqual(self.c.storage.writes, [])

    def test_a_restore_never_takes_another_case(self):
        s, _ = self.change_moderate_save()
        self.c.upload()
        self.c.storage.writes.clear()
        self.rename(s['container'], s['container'].lower())
        code, detail = self.failed(restore=True)
        self.assertEqual(code, 'xbox_save_not_in_cloud')
        self.assertIn('1 more only in other upper/lower case (%s)' % s['container'].lower(), detail)
        self.assertEqual(self.c.storage.writes, [])

    def test_the_cloud_lists_the_save_twice(self):
        s, _ = self.change_moderate_save()
        st = self.c.storage
        listed = st.list_containers
        st.list_containers = lambda: (listed()[0] + [{'fileName': s['container'], 'displayName': 'old', 'etag': '9'}], [])
        code, detail = self.failed()
        self.assertEqual(code, 'xbox_save_ambiguous')
        self.assertIn(s['container'], detail)
        self.assertEqual(st.writes, [])


class Page(unittest.TestCase):
    CODES = ('xbox_save_not_in_cloud', 'xbox_save_ambiguous')

    def test_messages(self):
        js = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
        table = js[js.index('const errors={'):]
        for code in self.CODES:
            self.assertIn('\n    %s:' % code, table[:table.index('};')])

    @unittest.skipUnless(PC.shutil.which('node'), 'Node.js is not installed')
    def test_cards(self):
        out = PC.node("""const x = c => problemOf({code: c, detail: 'SARC0003,savedGame: 0 container(s)'}, {kind: 'xbox'});
          console.log(JSON.stringify({gone: x('xbox_save_not_in_cloud'), twice: x('xbox_save_ambiguous')}));""")
        self.assertEqual(out['gone']['title'], 'This save isn’t in your Xbox cloud any more')
        self.assertEqual(out['twice']['title'], 'Your Xbox cloud lists this save more than once')
        for card in out.values():
            self.assertEqual(card['tone'], 'warn')
            self.assertEqual(card['fix'], {'xbox': 'download', 'label': 'Go to Download'})
            self.assertIn('Nothing was sent, and no save was changed.', card['why'])
            self.assertIn('Download the saves again.', card['steps'])
            self.assertIn('SARC0003,savedGame: 0 container(s)', card['raw'])

    KEYS = (
        'This save isn’t in your Xbox cloud any more',
        'Just before sending, Save Garage reads your Xbox cloud saves again, and the save you edited wasn’t there under its name. It may have been deleted on the Xbox, or the download you edited is older than the saves there now. Nothing was sent, and no save was changed.',
        'Or open your save file again and put it in a slot of the new download.',
        'Your Xbox cloud lists this save more than once',
        'Xbox cloud storage lists more than one save under this save’s name, so Save Garage can’t tell which one your Xbox uses. It sends nothing rather than risk writing the wrong one. Nothing was sent, and no save was changed.',
        'This save isn’t in your Xbox cloud any more: it may have been deleted on the Xbox, or this download is older than your saves there. Nothing was sent, and no save was changed. Download your Xbox saves again, make your edits on the new download, then send.',
        'Xbox cloud storage lists this save more than once, so Save Garage can’t tell which one your Xbox uses. Nothing was sent, and no save was changed. Close GTA VI on your Xbox, wait a few minutes, download your Xbox saves again, then send.',
    )

    def test_every_language(self):
        js = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8') + (ROOT / 'ui' / 'app.js').read_text('utf-8')
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for k in self.KEYS:
            self.assertIn("'%s'" % k, js)
            self.assertNotIn('\u2014', k)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in self.KEYS:
                self.assertTrue(d.get(k), (f.stem, k[:50]))
                self.assertNotIn('\u2014', d[k])


if __name__ == '__main__':
    unittest.main()
