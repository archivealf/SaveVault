import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import slotreuse


class SaveReuseTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith('linux'), 'POSIX directory modes')
    def test_existing_cache_root_is_private_without_changing_the_parent(self):
        with TemporaryDirectory() as tmp:
            console = Path(tmp)
            console.chmod(0o755)
            for kind in ('slot-cache', 'resigned-cache'):
                leaf = console / kind / 'v2' / 'account'
                leaf.mkdir(parents=True)
                for path in (leaf, leaf.parent, leaf.parent.parent):
                    path.chmod(0o755)
                self.assertEqual(slotreuse.cache_scope(console, kind, 'account'), leaf)
                for path in (leaf, leaf.parent, leaf.parent.parent):
                    self.assertEqual(path.stat().st_mode & 0o777, 0o700)
            self.assertEqual(console.stat().st_mode & 0o777, 0o755)

    def test_reuse_checks_both_ciphertext_and_the_entire_plaintext_tree(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            saved = root / 'image'
            saved.write_bytes(b'first')
            dec = root / 'dec'
            dec.mkdir()
            (dec / 'SARC0001').write_bytes(b'payload')
            sidecar = dec / 'chives.dat'
            sidecar.write_bytes(b'packaging')
            cache = root / 'cache'
            slotreuse.remember_pair(cache, saved, dec, 'account')
            self.assertTrue(slotreuse.cached_dec(cache, saved, root / 'found'))
            self.assertIsNone(slotreuse.cached_image(cache, dec, 'different'))
            self.assertFalse(any('account' in p.name for p in cache.rglob('*')))
            out = slotreuse.cached_image(cache, dec, 'account')
            self.assertEqual(out.read_bytes(), b'first')
            out.write_bytes(b'wrong')
            self.assertIsNone(slotreuse.cached_image(cache, dec, 'account'))
            sidecar.write_bytes(b'different')
            self.assertIsNone(slotreuse.cached_image(cache, dec, 'account'))
            (out.parent / 'dec/chives.dat').write_bytes(b'wrong')
            self.assertFalse(slotreuse.cached_dec(cache, saved, root / 'corrupt'))
            saved.write_bytes(b'other')
            self.assertFalse(slotreuse.cached_dec(cache, saved, root / 'miss'))

    def test_index_names_stay_short_and_old_ones_still_count(self):
        # pull request #87: the index file is a 64-hex name (Windows MAX_PATH); one written before 1.45.0 under
        # "<account_key>-<tree hash>" (129 characters) is still read
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'image').write_bytes(b'first')
            dec = root / 'dec'
            dec.mkdir()
            (dec / 'SARC0001').write_bytes(b'payload')
            (dec / 'chives.dat').write_bytes(b'packaging')
            cache = root / 'cache'
            slotreuse.remember_pair(cache, root / 'image', dec, 'account')
            plain = slotreuse.tree_hash(dec)
            new = cache / slotreuse.index_key('account', plain)
            self.assertTrue(new.is_file())
            self.assertEqual(len(new.name), 64)
            new.rename(cache / (slotreuse.account_key('account') + '-' + plain))
            self.assertEqual(slotreuse.cached_image(cache, dec, 'account').read_bytes(), b'first')

    def test_incomplete_service_result_is_not_cached(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'image').write_bytes(b'img')
            (root / 'dec').mkdir()
            slotreuse.remember_pair(root / 'cache', root / 'image', root / 'dec', 'user')
            self.assertFalse((root / 'cache').exists())
            cached = root / 'cache' / slotreuse.digest(root / 'image') / 'dec'
            cached.mkdir(parents=True)
            (cached.parent / 'proof').write_text(slotreuse.tree_hash(cached))
            self.assertFalse(slotreuse.cached_dec(root / 'cache', root / 'image', root / 'out'))

    def test_marker_cleanup_is_best_effort(self):
        with TemporaryDirectory() as tmp:
            marker = Path(tmp) / '20261128-000000/orig/download.json'
            marker.parent.mkdir(parents=True)
            marker.touch()
            with patch.object(Path, 'unlink', side_effect=PermissionError):
                slotreuse.invalidate_group(Path(tmp))

    def test_download_checks_local_hash_timestamp_and_marker_invalidation(self):
        owner, title = '00000001', 'PPSA01547'
        path = '/user/home/' + owner + '/savedata_prospero/' + title + '/'
        with TemporaryDirectory() as tmp:
            sessions = Path(tmp) / 'sessions'
            orig = sessions / '20261128-000000/orig'
            orig.mkdir(parents=True)
            image = orig / 'sdimg_SAVEDATASARC0000'
            image.write_bytes(b'abc')
            files = [{'file': image.name, 'size': 3, 'sha256': slotreuse.digest(image), 'path': path + image.name}]
            manifest = {'1': {'files': files}, 'files': files}
            marker = orig / 'download.json'
            marker.write_text(json.dumps({'version': 2, 'manifest': manifest, 'stamp': [100]}))
            lib = sessions / '20261129-000000/lib'
            lib.mkdir(parents=True)
            with patch.object(slotreuse, 'identity', return_value=[101]):
                self.assertFalse(slotreuse.reuse_entry(lib, 1, path))
            with patch.object(slotreuse, 'identity', return_value=[100]):
                image.write_bytes(b'bad')
                self.assertFalse(slotreuse.reuse_entry(lib, 1, path))
                image.write_bytes(b'abc')
                slotreuse.invalidate_group(sessions)
                self.assertFalse(marker.exists())
                self.assertFalse(slotreuse.reuse_entry(lib, 1, path))
                marker.write_text(json.dumps({'version': 2, 'manifest': manifest, 'stamp': [100]}))
                self.assertEqual(slotreuse.reuse_entry(lib, 1, path), '20261128-000000')
                self.assertEqual((lib / 'Saves' / owner / title / image.name).read_bytes(), b'abc')
