"""1.52.0 (Pilliwinx, 6 Dec 2026): the Xbox cloud transfer can put someone else's save into one of your own slots
(Open a save from this computer on the Operations step), and the Download step remembers the last download.

Fake Xbox cloud data only (MemoryStorage of test_xbox_cloud.py, made-up key values); nothing contacts an Xbox."""
import copy
import io
import json
from pathlib import Path
import struct
import sys
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as T
from test_xbox_cloud import MemoryStorage, story_jsav, app, X, KEYS, template
from xbox_cloud.controller import Controller
import platforms as P

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')


def someone_elses(slot='SARC0006', version=X.XBOX, title='Buck Me', cash=777, autosave=False):
    """A story save another player made in another slot ("Buck Me" in SARC0006, as Pilliwinx had it)."""
    return X.encode(story_jsav(cash), template(version, slot=slot, title=title, index=int(slot[4:]), percent=13.86,
                                               autosave=autosave), KEYS)


class Cloud(unittest.TestCase):
    """test_xbox_cloud's fake cloud and data folder, without its tests."""
    setUp, tearDown = T.CloudRoundTrips.setUp, T.CloudRoundTrips.tearDown


class FitSlot(unittest.TestCase):
    def test_only_the_slot_fields_change_and_the_game_data_is_kept(self):
        other = someone_elses()
        out = P.fit_slot(other, KEYS, 'SARC0003')
        h, oh = X.parse_header(out), X.parse_header(other)
        self.assertEqual((h.slot, h.index, h.autosave, h.version), ('SARC0003', 3, 0, X.XBOX))
        self.assertEqual((h.title, h.time, h.list_param, h.percent), (oh.title, oh.time, oh.list_param, oh.percent))
        self.assertTrue(h.checksum_ok)
        self.assertEqual(out[X.HDR:-X.TAG], other[X.HDR:-X.TAG])            # the encrypted game data, byte for byte
        self.assertEqual(X.decode(out, KEYS)[0], X.decode(other, KEYS)[0])
        # only the slot's name, number and the checksum differ in the header
        diff = {i for i in range(X.HDR) if out[i] != other[i]}
        allowed = set(range(X.OFF_SLOT, X.OFF_AUTOSAVE)) | set(range(X.OFF_INDEX, X.OFF_INDEX + 4)) | \
            set(range(X.OFF_CHECKSUM, X.OFF_CHECKSUM + 4))
        self.assertTrue(diff <= allowed, sorted(diff - allowed))
        # the Save Game Header has no slot field: only its hash of the data (and its own chained hash) differ
        a, b = X.read_save_game_header(X.save_game_header(out)), X.read_save_game_header(X.save_game_header(other))
        self.assertEqual({k: v for k, v in a.items() if k != 'dataHash'}, {k: v for k, v in b.items() if k != 'dataHash'})

    def test_autosave_and_ps5_saves(self):
        ps5_auto = someone_elses('SARC0015', X.PS5, '(Auto) Buck Me', autosave=True)
        out = P.fit_slot(X.to_ps5_autosave_file(ps5_auto), KEYS, 'SARC0003')
        h = X.parse_header(out)
        self.assertEqual((h.slot, h.index, h.autosave, h.version, len(out)), ('SARC0003', 3, 0, X.XBOX, h.end))
        back = P.fit_slot(someone_elses(), KEYS, 'SARC0015')
        self.assertEqual((X.parse_header(back).autosave, X.parse_header(back).index), (0x10000, 15))

    def test_damaged_or_wrong_save_refused(self):
        other = bytearray(someone_elses())
        other[X.HDR + 5] ^= 1
        with self.assertRaises(X.XboxSaveError) as e:
            P.fit_slot(bytes(other), KEYS, 'SARC0003')
        self.assertEqual(e.exception.code, 'xbox_bad_tag')
        with self.assertRaises(X.XboxSaveError) as e:
            P.fit_slot(someone_elses(), KEYS, 'SARC0003', expect=story_jsav(1))
        self.assertEqual(e.exception.code, 'xbox_container_mismatch')
        with self.assertRaises(X.XboxSaveError):
            P.fit_slot(someone_elses(), KEYS, '../x')


class PlaceInSlot(Cloud):
    def upload(self, name, data):
        return app.platform_store(name, data)

    def target(self):
        return next(s for s in self.c.saves if s['slot'] == 'SARC0003')

    def sent(self, container):
        manifest, _ = self.c.storage.manifest(container)
        blobs = {a['name']: self.c.storage.download(a['atom']) for a in manifest['atoms']}
        return blobs[X.BLOB_DATA], blobs[X.BLOB_HEADER], blobs['unknown']

    def test_someone_elses_save_goes_into_my_slot_and_is_sent(self):
        self.c.download()
        target = self.target()
        other = someone_elses()
        info = self.upload('Save Game Data', other)
        self.assertTrue(info['supported'])
        self.c.place(info['id'], 0, target['container'])
        data = (self.c.batch / target['dataPath']).read_bytes()
        self.assertEqual(X.parse_header(data).slot, 'SARC0003')
        self.assertEqual(X.decode(data, KEYS)[0], X.decode(other, KEYS)[0])
        pub = next(s for s in self.c.public()['saves'] if s['container'] == target['container'])
        self.assertEqual(pub['title'], 'Buck Me')
        self.assertEqual(pub['replaced']['replacing'], '(Test) Slam Dunk')
        self.assertEqual(pub['replaced']['slot'], 'SARC0006')
        # the download's own backup is untouched; Send replaces this slot only, after a fresh backup
        self.assertNotEqual((self.c.batch / target['original']).read_bytes(), data)
        untouched = copy.deepcopy(self.c.storage.entries['SARC0015,savedGame'])
        self.c.upload()
        self.assertEqual(self.c.storage.writes, [target['container']])
        self.assertEqual(self.c.storage.entries['SARC0015,savedGame'], untouched)
        blob, header, unknown = self.sent(target['container'])
        self.assertEqual((blob, header, unknown), (data, X.save_game_header(data), b'untouched'))
        self.assertTrue(self.c.public()['canRestore'])

    def test_from_a_zip_and_from_a_folder_zip(self):
        self.c.download()
        target = self.target()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            raw = someone_elses()
            z.writestr('SARC0006/Save Game Data', raw)
            z.writestr('SARC0006/Save Game Header', X.save_game_header(raw))
        info = self.upload('Buck Me.zip', buf.getvalue())
        self.assertEqual(info['kind'], 'xbox-zip')
        self.c.place(info['id'], 0, target['container'])
        self.assertEqual(X.parse_header((self.c.batch / target['dataPath']).read_bytes()).title, 'Buck Me')
        self.assertEqual(len(self.c.prepare_edits()), 1)

    def test_decrypted_ps5_save_uses_the_header_it_replaces(self):
        self.c.download()
        target = self.target()
        jsav = story_jsav(31)
        info = self.upload('SARC0001', jsav)
        self.c.place(info['id'], 0, target['container'])
        data = (self.c.batch / target['dataPath']).read_bytes()
        h = X.parse_header(data)
        self.assertEqual((h.slot, h.version), ('SARC0003', X.XBOX))
        self.assertEqual(X.decode(data, KEYS)[0], jsav)

    def test_prepared_save_of_another_slot_now_fits(self):
        self.c.download()
        target = self.target()
        self.c.import_prepared(target['container'], someone_elses('SARC0010'))
        data = (self.c.batch / target['dataPath']).read_bytes()
        self.assertEqual(X.parse_header(data).slot, 'SARC0003')
        self.assertEqual(len(self.c.prepare_edits()), 1)

    def test_refusals(self):
        with self.assertRaisesRegex(Exception, 'xbox_no_download'):
            self.c.place('x', 0, 'SARC0003,savedGame')
        self.c.download()
        info = self.upload('Save Game Data', someone_elses())
        with self.assertRaisesRegex(Exception, 'xbox_no_such_slot'):
            self.c.place(info['id'], 0, 'SARC0099,savedGame')
        with self.assertRaisesRegex(Exception, 'xbox_no_such_save'):
            self.c.place(info['id'], True, self.target()['container'])
        with self.assertRaises(X.XboxSaveError):
            self.c.place(info['id'], 5, self.target()['container'])
        with patch.object(app, 'xbox_keys', lambda: None):
            with self.assertRaisesRegex(Exception, 'xbox_keys_missing'):
                self.c.place(info['id'], 0, self.target()['container'])
        bad = bytearray(someone_elses())
        bad[-1] ^= 1
        info = self.upload('Save Game Data', bytes(bad))
        with self.assertRaises(X.XboxSaveError):
            self.c.place(info['id'], 0, self.target()['container'])
        self.assertEqual(self.c.prepare_edits(), [])          # nothing was put in a slot

    def test_dispatch_names_the_action(self):
        self.assertIn("'place': lambda: self.place(", (ROOT / 'engine/xbox_cloud/controller.py').read_text('utf-8'))


class LastDownload(Cloud):
    def again(self):
        c = Controller(app)
        c.storage = self.c.storage
        return c

    def test_coming_back_shows_the_last_download(self):
        self.c.download()
        first = self.c.batch
        c = self.again()
        pub = c.public()
        self.assertEqual(c.batch, first)
        self.assertTrue(pub['restored'])
        self.assertEqual(pub['folder'], str(first))
        self.assertEqual([s['slot'] for s in pub['saves']], ['SARC0003', 'SARC0015'])
        self.assertFalse(self.c.public()['restored'])         # a download made now says Download complete
        with patch('xbox_cloud.controller.os.startfile', create=True) as start:
            c.open_folder('download')
        start.assert_called_once_with(str(first))
        c.open_editor()                                        # and it opens and sends as the download did
        self.assertEqual(len(app.STATE['slots']), 2)

    def test_newest_complete_download_of_this_account(self):
        self.c.download()
        older = self.c.batch
        self.c.download()
        newer = self.c.batch
        (newer / 'backup.json').write_text('{}')               # damaged: passed over
        (self.c.root / 'downloads' / 'not-a-download').mkdir()
        self.assertEqual(self.again().batch, older)
        c = Controller(app)
        c.batch = None                                          # as a sign-in leaves it
        c.restore_last('1001')                                  # another account's: not shown
        self.assertIsNone(c.batch)

    def test_a_save_put_in_a_slot_is_still_shown_after_coming_back(self):
        self.c.download()
        target = next(s for s in self.c.saves if s['slot'] == 'SARC0003')
        info = app.platform_store('Save Game Data', someone_elses())
        self.c.place(info['id'], 0, target['container'])
        saves = {s['container']: s for s in self.again().public()['saves']}
        self.assertEqual(saves[target['container']]['title'], 'Buck Me')
        self.assertEqual(saves[target['container']]['replaced']['from'], 'Save Game Data')

    def test_times_on_the_cards(self):
        times = {'SARC0003,savedGame': '2026-12-05T18:12:36.1234567Z', 'SARC0015,savedGame': None}
        listed = MemoryStorage.list_containers
        def with_times(storage):
            got, pages = listed(storage)
            for c in got:
                if times.get(c['fileName']):
                    c['clientFileTime'] = times[c['fileName']]
            return got, pages
        with patch.object(MemoryStorage, 'list_containers', with_times):
            self.c.download()
        saves = {s['slot']: s for s in self.c.public()['saves']}
        self.assertEqual(saves['SARC0003']['savedAt'], '2026-11-19T14:24:44+00:00')    # the game's own header time
        self.assertTrue(saves['SARC0003']['cloudAt'].startswith('2026-12-05T18:12:36'))
        self.assertIsNone(saves['SARC0015']['cloudAt'])


class Page(unittest.TestCase):
    NEW = ['Open a save from this computer',
           'Someone else’s save, or your own from another platform: a file, the folder holding Save Game Data and Save Game Header, or a zip.',
           'Save to put on your Xbox', 'Save to put on your Xbox:', 'Slot to replace', 'This slot will be replaced:', 'Xbox account:',
           'The save there is replaced when you choose Send to Xbox. Your download stays as it was, and Send to Xbox downloads a fresh backup first, so Restore backup can put the old save back.',
           'Only the slot’s name and number change, so the game accepts the save in this slot. The game data stays exactly as it is.',
           'Xbox saves carry no account signature that Save Garage knows of: they are sealed with the game’s own key, which is the same for every player. If the game also checks inside the save who made it, that can’t be changed here. This is experimental, and tested on an Xbox by a player: a heavily edited PS5 save put in a slot here loaded fine on a stock Xbox, with its 100% story, body changes, outfits and the Vicki look (the look needed the save loaded again, as on a PS5). Keep a copy of your save.',
           'Put it in this slot', 'File:', 'From:', 'Saved in the game:', 'Stored in the Xbox cloud:',
           'Put here from this computer. It replaces the old save in this slot when you choose Send to Xbox.',
           'Last download, kept on this computer. Download saves again before you send if you played since.',
           'The save is in the slot. Choose Send to Xbox to put it on your Xbox.',
           'A save in the editable folder belongs to another slot. Use Open a save from this computer instead: it makes the save fit the slot you choose.',
           'That slot isn’t in this download any more. Download Xbox saves again.', 'Choose a save from the file first.']

    def test_page_and_every_language(self):
        self.assertNotIn('The prepared save belongs to a different slot or platform.', JS)
        self.assertIn("bridge.request('/api/xbox-cloud/place'", JS)
        self.assertIn("'/api/platform/inspect?'", JS)
        self.assertIn('webkitdirectory', JS)
        self.assertIn('zipFolder: files => folderZip(files)', (ROOT / 'ui' / 'app.js').read_text('utf-8'))
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for s in self.NEW:
            self.assertIn(s, JS)
            self.assertNotIn('—', s)
            for f in files:
                d = json.loads(f.read_text('utf-8'))
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])


if __name__ == '__main__':
    unittest.main()
