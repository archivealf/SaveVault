"""1.52.0, players on 1.51.0 (presidentsdaughter, scaryie, sternward_, youtubetzkg, bippiddyy, aj61710, shiigetswicked):
"changes u make aren't appearing", outfits and piercing removal, with Save Garage saying the edits were saved and the
send-back ending without an error. presidentsdaughter's edited Autosave "Credit Check" had no piercings exported for
VIctory (dated now since 1648fdc) and still had them on the PS5.

End to end, offline: the real app flow (patch_prepare, encrypt_slot, the slot cache, import_slot with the real
poc.dt_local_saves import) with the real localworker.LocalWorker codec (JSAV <-> ASAV with chives.dat as the template,
as GarlicSaves and the PS5 helper do it) against a fake helper on 127.0.0.1 whose "PFS seal" is a readable image, and the
real garlic.FailoverGarlic race. Each scenario takes the exact image the send-back would serve from the transfer library,
decrypts it again and checks it holds the edited save, and that the save is dated now.

What was found: every path delivers the edited bytes (the normal path, the backup service, the slow-GarlicSaves race,
"Save edits to all saves", Copy to other saves, a cloud re-pack after an edit). But the edited save kept the time of the
save it was made from (the encrypt copies chives.dat's container header), so the game took it as older than any save it
wrote since: Continue loaded a newer, unedited save, and its next autosave went over an edited Autosave. The send-back
now dates an edited save now (app.date_edited), as the encrypted-file and VIctory exports do.

1.56.0: Save edits keeps the edited save on this computer, and the send-back encrypts it, once, as it starts
(app.encrypt_pending): each scenario saves, then starts the send-back's encrypt (send), then checks the image."""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
import encsave as E  # noqa: E402
import garlic  # noqa: E402
import localworker  # noqa: E402
import money  # noqa: E402
import xboxsave as X  # noqa: E402
from fake_helper import Helper, entries_of, zip_of  # noqa: E402
from test_encrypted_saves import KEYSTONE, ICON, sfo  # noqa: E402
from test_platforms import money_jsav  # noqa: E402
from test_xboxsave import KEYS, template  # noqa: E402

OWNER, TITLE, ENTRY = '1447854c', 'PPSA01547', 111
MANUAL, OTHER, AUTO = 'sdimg_SAVEDATASARC0003', 'sdimg_SAVEDATASARC0001', 'sdimg_sce_sdmemory'
OLD = {MANUAL: 1795098284, OTHER: 1795000000, AUTO: 1795200000}      # each save's own time, as the game wrote it
ACCOUNT = '0' * 16
BLOCK = 0x10000


# ---------------------------------------------------------------- a helper whose PFS seal can be read back
def seal(files, tag):
    """A fake save image: the PFS header's version, magic and block count (what app.allocation_warning checks), the
    service's tag, then a ZIP of the raw files the helper was given, padded to whole 64 KiB blocks."""
    body = zip_of(files)
    size = -(-(0x40 + 4 + len(body)) // BLOCK) * BLOCK
    b = bytearray(size)
    struct.pack_into('<Q', b, 0, 2)
    b[8:12] = E.PFS_MAGIC
    b[0x10:0x18] = tag.ljust(8, b'\0')[:8]
    struct.pack_into('<Q', b, E.PFS_HDR_BLOCKS, size // BLOCK)
    struct.pack_into('<I', b, 0x40, len(body))
    b[0x44:0x44 + len(body)] = body
    return bytes(b)


def unseal(image):
    n = struct.unpack_from('<I', image, 0x40)[0]
    return {k: v for k, (v, _) in entries_of(image[0x44:0x44 + n]).items()}


def tag_of(image):
    return image[0x10:0x18].rstrip(b'\0')


def helper(test, tag, delay=0.0):
    """A fake PS5 helper: encrypt seals what it is given (the raw inner files LocalWorker made), decrypt gives them back."""
    def script(peer):
        job = peer.begin()
        data = peer.input(job)
        if delay:
            time.sleep(delay)
        if job['operation'] == 'encrypt':
            files = {k: v for k, (v, _) in entries_of(data).items()}
            name = next(iter(files)).split('/')[0]
            peer.result(job, zip_of({name: seal(files, tag)}))
        else:
            (name, (image, _)), = entries_of(data).items()
            peer.result(job, zip_of(unseal(image)))
        peer.status(job, 'done')
    h = Helper(test, script)
    h.worker.keys = KEYS
    h.worker.job_timeout = 20
    return h


# ---------------------------------------------------------------- GarlicSaves and the backup service, on fake helpers
class StubGarlic(garlic.Garlic):
    """Stands in for GarlicSaves in garlic.FailoverGarlic's race (it must be a Garlic to race): its encrypt is a helper's,
    after a wait in the queue (status 'queued', which the race hedges on), or fails with a 503."""

    def __init__(self, worker, queued=0.0, fail=False):        # no HTTP client at all
        self.worker, self.queued, self.fail = worker, queued, fail
        self.stop, self.calls, self._busy = None, 0, False

    def queue_busy(self):
        return self._busy

    def set_queue_busy(self, busy):
        self._busy = busy

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None, *, stop=None, on_progress=None, on_trouble=None):
        self.calls += 1
        if self.fail:
            raise garlic.Unavailable(503)
        end = time.monotonic() + self.queued
        while time.monotonic() < end:
            if on_progress:
                on_progress({'status': 'queued', 'waited': 1000})
            if stop is not None and stop.wait(0.02):
                raise garlic.Cancelled()
        return self.worker.encrypt(workspace_zip, account_id_hex, out_path, on_status)

    def decrypt(self, image_path, out_dir, on_status=None, **kw):
        return self.worker.decrypt(image_path, out_dir, on_status)


class StubRelay:
    """Stands in for relayworker.RelayCrypto, the backup service: idle, one helper of its own."""
    SERVICE = "Save Garage's backup service"

    def __init__(self, worker):
        self.worker, self.calls = worker, 0

    def status(self):
        return 'idle'

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None, **kw):
        self.calls += 1
        return self.worker.encrypt(workspace_zip, account_id_hex, out_path, on_status)


# ---------------------------------------------------------------- a download, as Save Garage keeps it
def gfp5(entry, path=None, size=0, final=False):
    h = bytearray(1304)
    struct.pack_into('<II', h, 0, 0x35504647, entry)
    if final:
        h[274] = 1
    else:
        struct.pack_into('<Q', h, 240, size)
        struct.pack_into('<Q', h, 0xD0, OLD[path.rsplit('/', 1)[1]])
        p = path.encode()
        h[276:276 + len(p)] = p
    return h.hex()


def raw_folder(name, jsav):
    """The raw files of a save image (what the helper's own decrypt gives): the save file in the game's ASAV container,
    param.sfo, keystone, chives.json."""
    inner = app.inner_name(name)
    if name == AUTO:
        asav = X.to_ps5_autosave_file(X.encode(jsav, template(slot='SARC0015', index=15, autosave=True,
                                                               title='(Autosave) Credit Check', when=OLD[name]), KEYS))
    else:
        asav = X.encode(jsav, template(slot=inner, title='(Test) Credit Check', when=OLD[name]), KEYS)
    files = {'%s/%s' % (name, inner): asav, '%s/sce_sys/param.sfo' % name: sfo(),
             '%s/sce_sys/keystone' % name: KEYSTONE,
             '%s/chives.json' % name: json.dumps({'encrypted_name': name}).encode()}
    if name != AUTO:
        files['%s/sce_sys/icon0.png' % name] = ICON
    return files


class Download:
    """A session folder as a download leaves it: lib/ (the transfer library the send-back serves, with GFP5 headers),
    orig/ (the images downloaded) and dec/ (each one decrypted by the worker)."""

    def __init__(self, test, worker):
        self.tmp = Path(tempfile.mkdtemp(prefix='sg-arrive-'))
        test.addCleanup(shutil.rmtree, self.tmp, True)
        self.sess = sess = self.tmp / 'sessions' / '20261206-120000'
        saves = sess / 'lib' / 'Saves' / OWNER / TITLE
        saves.mkdir(parents=True)
        (sess / 'orig').mkdir()
        rows = []
        self.jsav = {MANUAL: money_jsav(cash=500, bank=15000), OTHER: money_jsav(cash=7, bank=900),
                     AUTO: money_jsav(cash=20, bank=40000)}
        for name, jsav in self.jsav.items():
            image = seal(raw_folder(name, jsav), b'ps5')
            (saves / name).write_bytes(image)
            (sess / 'orig' / name).write_bytes(image)
            path = '/user/home/%s/savedata_prospero/%s/%s' % (OWNER, TITLE, name)
            rows.append({'path': path, 'file': name, 'size': len(image), 'sha256': '', 'header': gfp5(ENTRY, path, len(image))})
        entry = {'files': rows, 'final_header': gfp5(ENTRY, final=True)}
        meta = sess / 'lib' / 'Transfer-Metadata'
        (meta / str(ENTRY)).mkdir(parents=True)
        (meta / 'manifest.json').write_text(json.dumps({str(ENTRY): entry}))
        (meta / str(ENTRY) / 'manifest.json').write_text(json.dumps({'entry_id': ENTRY, 'files': rows, str(ENTRY): entry}))
        slots = []
        for name in self.jsav:
            top = Path(worker.decrypt(str(sess / 'orig' / name), str(sess / 'dec')))
            slots.append(app.read_slot(name, top))
        self.slots = slots
        self.state = {'session': str(sess), 'slots': slots, 'user': {'id': OWNER, 'name': 'u'}, 'title': TITLE,
                      'entryId': ENTRY, 'console': {'hostId': 'TESTCONSOLE'}, 'localEdit': False, 'readyToUpload': False,
                      'selectionId': 'sel'}

    def served(self, name):
        """The image the send-back serves for this save: the transfer library's payload for it (poc.dt_layout)."""
        sys.path.insert(0, str(ROOT / 'vendor'))
        from poc.dt_layout import existing_payload
        from poc.dt_metadata import load_manifest
        entry_id, entry = load_manifest(self.sess / 'lib', ENTRY)
        item = next(i for i in entry['files'] if i['file'] == name)
        return existing_payload(self.sess / 'lib', entry_id, item).read_bytes()


def cash_edit(jsav, plus):
    bank = next(i for i in money.scan(jsav)['items'] if i['kind'] == 'cash')
    return {'money': [{'inv': bank['inv'], 'idx': bank['idx'], 'value': bank['value'], 'newValue': bank['value'] + plus}]}


def cash_of(jsav):
    return next(i for i in money.scan(jsav)['items'] if i['kind'] == 'cash')['value']


class Arrive(unittest.TestCase):
    def setUp(self):
        self.ps5 = helper(self, b'garlic')
        self.dl = Download(self, self.ps5.worker)
        self.ctx = [patch.dict(app.STATE, self.dl.state), patch.dict(app.JOB, {'log': [], 'slotCount': None}),
                    patch.object(app, 'DATA', self.dl.tmp), patch.object(app, 'W', self.ps5.worker)]
        for c in self.ctx:
            c.__enter__()
        self.addCleanup(lambda: [c.__exit__(None, None, None) for c in reversed(self.ctx)])
        self.t0 = int(time.time())

    def arrived(self, name, bank, tag=None):
        """The served image of save name, decrypted again: it holds the edited save (bank) and is dated now."""
        image = self.dl.served(name)
        if tag is not None:
            self.assertEqual(tag_of(image), tag)
        orig = (self.dl.sess / 'orig' / name).read_bytes()
        self.assertNotEqual(image, orig, '%s: the original image would be sent' % name)
        out = Path(tempfile.mkdtemp(dir=self.dl.tmp))
        top = Path(self.ps5.worker.decrypt(self._write(image, name), str(out)))
        got = (top / app.inner_name(name)).read_bytes()
        self.assertEqual(cash_of(got), bank, '%s: the edit is not in the image sent' % name)
        mod = self.dl.sess / 'mod' / name / app.inner_name(name)
        self.assertEqual(got, mod.read_bytes())
        h = X.parse_header(X.unwrap_slayer((top / 'chives.dat').read_bytes()))
        before = X.parse_header(X.unwrap_slayer((Path(app.slot_by_file(name)['dir']) / 'chives.dat').read_bytes()))
        self.assertEqual((h.title, h.slot, h.autosave), (before.title, before.slot, before.autosave))
        self.assertEqual(before.time, OLD[name])
        self.assertGreaterEqual(h.time, self.t0, '%s keeps its old time %d: the game takes it as older' % (name, h.time))
        self.assertEqual(app.slot_by_file(name)['editedAt'], app.savetimes.iso(h.time))     # what the Done screen shows
        return image

    def send(self):
        """What a send-back does first since 1.56.0: the saves edited since they were last encrypted, encrypted once."""
        return app.encrypt_pending(self.dl.sess)

    def _write(self, image, name):
        d = Path(tempfile.mkdtemp(dir=self.dl.tmp))
        (d / name).write_bytes(image)
        return str(d / name)

    def edit(self, name, plus):
        return cash_edit(self.dl.jsav[name], plus), cash_of(self.dl.jsav[name]) + plus

    # ---- the paths
    def test_normal_manual_save(self):
        edits, bank = self.edit(MANUAL, 1234)
        app.job_patch(MANUAL, edits)
        self.assertEqual(self.dl.served(MANUAL), (self.dl.sess / 'orig' / MANUAL).read_bytes())   # not encrypted yet
        self.assertEqual(self.send(), 1)
        self.arrived(MANUAL, bank, b'garlic')
        self.assertTrue(app.slot_by_file(MANUAL)['modified'])

    def test_normal_autosave(self):
        edits, bank = self.edit(AUTO, 4321)
        app.job_patch(AUTO, edits)
        self.send()
        self.arrived(AUTO, bank, b'garlic')

    def test_second_edit_of_the_same_save(self):
        # a save edited, then edited again (always from the original, with the earlier edits sent again): the last wins
        edits, _ = self.edit(MANUAL, 10)
        app.job_patch(MANUAL, edits)
        edits, bank = self.edit(MANUAL, 99)
        app.job_patch(MANUAL, edits)
        self.assertEqual(self.send(), 1)                # one encrypt for both saves of the edits
        self.arrived(MANUAL, bank)

    def test_the_slot_cache_never_gives_the_unedited_image(self):
        # the same edit twice: an image from the cache is the edited one, and a different edit is never a cache hit
        edits, bank = self.edit(MANUAL, 55)
        app.job_patch(MANUAL, edits)
        self.send()
        first = self.dl.served(MANUAL)
        app.job_patch(MANUAL, edits)
        self.send()
        self.arrived(MANUAL, bank)
        other, bank2 = self.edit(MANUAL, 56)
        app.job_patch(MANUAL, other)
        self.send()
        self.assertNotEqual(self.dl.served(MANUAL), first)
        self.arrived(MANUAL, bank2)

    def test_save_edits_to_all_saves(self):
        e1, b1 = self.edit(MANUAL, 1)
        e2, b2 = self.edit(AUTO, 2)
        e3, b3 = self.edit(OTHER, 3)
        with patch.dict(app.JOB, {'slotCount': 3}):
            app.job_patch_many([(AUTO, e2), (MANUAL, e1), (OTHER, e3)])
        self.assertEqual(self.send(), 3)
        for name, bank in ((MANUAL, b1), (AUTO, b2), (OTHER, b3)):
            self.arrived(name, bank)

    def test_copy_to_other_saves(self):
        # Copy to other saves stages the same picks on the other saves; the page then saves them with patch-many
        e1, b1 = self.edit(MANUAL, 777)
        plus = {n: cash_of(self.dl.jsav[n]) + 777 for n in (AUTO, OTHER)}
        items = [(MANUAL, e1)] + [(n, cash_edit(self.dl.jsav[n], 777)) for n in (AUTO, OTHER)]
        app.job_patch_many(items)
        self.send()
        self.arrived(MANUAL, b1)
        for n in (AUTO, OTHER):
            self.arrived(n, plus[n])

    def test_cloud_repack_after_an_edit(self):
        # the edited save is not re-packed from its original (cloudcheck refuses a modified slot), and a re-pack of
        # another save leaves the edited one's image as it is
        import cloudcheck
        edits, bank = self.edit(MANUAL, 31)
        app.job_patch(MANUAL, edits)
        self.send()
        sent = self.dl.served(MANUAL)
        rows = cloudcheck.check([(s['file'], s['dir'], bool(s.get('modified'))) for s in self.dl.slots],
                                str(self.dl.sess / 'orig'), str(self.dl.sess / 'lib' / 'Saves' / OWNER / TITLE))['slots']
        self.assertFalse(next(r for r in rows if r['file'] == MANUAL)['fixable'])
        fixable = {'slots': [{'file': OTHER, 'fixable': True, 'problems': ['room'], 'repacked': False, 'flagged': True},
                             {'file': MANUAL, 'fixable': False, 'problems': [], 'repacked': True, 'flagged': False}]}
        with patch.object(app, 'cloud_check', return_value=fixable):
            app.job_repack([OTHER], 'sel')
        self.assertEqual(self.send(), 1)                # the re-packed save only: the edited one is encrypted already
        self.assertEqual(self.dl.served(MANUAL), sent)
        self.arrived(MANUAL, bank)
        with patch.object(app, 'cloud_check', return_value=fixable), self.assertRaises(app.Fail):
            app.job_repack([MANUAL], 'sel')

    # ---- GarlicSaves with the backup service (garlic.FailoverGarlic)
    def failover(self, garlic_queued=0.0, garlic_fails=False, backup_delay=0.0):
        backup = helper(self, b'backup', delay=backup_delay)
        g, r = StubGarlic(self.ps5.worker, queued=garlic_queued, fail=garlic_fails), StubRelay(backup.worker)
        w = garlic.FailoverGarlic(g, r, allowed=lambda: True)
        w.HEDGE_AFTER = w.EARLY_AFTER = 0.05
        w.TICK = 0.02
        return w, g, r

    def test_backup_service_when_garlicsaves_fails(self):
        w, g, r = self.failover(garlic_fails=True)
        edits, bank = self.edit(MANUAL, 808)
        with patch.object(app, 'W', w):
            app.job_patch(MANUAL, edits)
            self.send()
        self.assertEqual((g.calls, r.calls), (1, 1))
        self.arrived(MANUAL, bank, b'backup')

    def test_slow_garlicsaves_race_backup_wins(self):
        w, g, r = self.failover(garlic_queued=3.0)
        edits, bank = self.edit(AUTO, 909)
        with patch.object(app, 'W', w):
            app.job_patch(AUTO, edits)
            self.send()
        self.assertEqual(r.calls, 1)
        self.arrived(AUTO, bank, b'backup')
        time.sleep(0.2)                                 # GarlicSaves' try was stopped; nothing of it replaces the image
        self.arrived(AUTO, bank, b'backup')

    def test_slow_backup_race_garlicsaves_wins(self):
        w, g, r = self.failover(garlic_queued=0.3, backup_delay=2.0)
        edits, bank = self.edit(MANUAL, 606)
        with patch.object(app, 'W', w):
            app.job_patch(MANUAL, edits)
            self.send()
        self.arrived(MANUAL, bank, b'garlic')
        time.sleep(2.5)                                 # the backup's late result is thrown away, never imported
        self.arrived(MANUAL, bank, b'garlic')
        enc = self.dl.sess / 'enc'
        self.assertEqual(sorted(p.name for p in enc.iterdir()), [MANUAL])

    def test_all_saves_two_at_once_through_the_race(self):
        w, g, r = self.failover(garlic_queued=0.5)
        e1, b1 = self.edit(MANUAL, 5)
        e2, b2 = self.edit(AUTO, 6)
        with patch.object(app, 'W', w), patch.dict(app.JOB, {'slotCount': 2}):
            app.job_patch_many([(MANUAL, e1), (AUTO, e2)])
            self.send()
        self.arrived(MANUAL, b1)
        self.arrived(AUTO, b2)

    def test_saving_again_and_again_encrypts_once_at_the_send_back(self):
        # 1.56.0: three Save edits of one save while trying things out, then the send-back: one encrypt (before: three)
        calls = []
        real = self.ps5.worker.encrypt

        def encrypt(*a, **kw):
            calls.append(a[0])
            return real(*a, **kw)
        bank = None
        with patch.object(self.ps5.worker, 'encrypt', side_effect=encrypt):
            for plus in (10, 20, 30):
                edits, bank = self.edit(MANUAL, plus)
                app.job_patch(MANUAL, edits)
            self.assertEqual(calls, [])
            self.assertTrue(app.encrypt_pending_path(self.dl.sess, MANUAL).is_file())
            self.assertEqual(self.send(), 1)
            self.assertEqual(self.send(), 0)            # a send-back tried again: nothing to encrypt again
        self.assertEqual(len(calls), 1)
        self.assertFalse(app.encrypt_pending_path(self.dl.sess, MANUAL).is_file())
        self.arrived(MANUAL, bank)


class Dating(unittest.TestCase):
    """app.date_edited on its own: only the container's time and checksum change, never back in time, and a chives.dat
    it can't read is left as it is."""

    def test_time_only(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            asav = X.encode(money_jsav(), template(when=OLD[MANUAL]), KEYS)
            chives = localworker._slayer_wrap('SARC0003', asav)
            (mod / 'chives.dat').write_bytes(chives)
            with patch.dict(app.JOB, {'log': []}):
                when = app.date_edited(mod, MANUAL)
            out = (mod / 'chives.dat').read_bytes()
            self.assertEqual(len(out), len(chives))
            h, h0 = X.parse_header(X.unwrap_slayer(out)), X.parse_header(asav)
            self.assertTrue(h.checksum_ok)
            self.assertEqual((h.time, h.title, h.slot), (when, h0.title, h0.slot))
            self.assertGreaterEqual(when, int(time.time()) - 5)
            # the template's save as it was (its trailer is the old header's: the encrypt seals the container anew,
            # with this header, as the encrypted-file export's build_workspace has done since 1.50.0)
            self.assertEqual(X.decode(X.unwrap_slayer(out), KEYS, check_tag=False)[0], money_jsav())
            self.assertEqual(out[:-X.TAG][len(chives) - len(asav) + X.HDR:], chives[:-X.TAG][len(chives) - len(asav) + X.HDR:])

    def test_unreadable_is_left(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            (mod / 'chives.dat').write_bytes(b'SLAYER1\0' + bytes(40))
            with patch.dict(app.JOB, {'log': []}):
                self.assertIsNone(app.date_edited(mod, MANUAL))
                self.assertIn('keeps the time', app.JOB['log'][-1]['m'])
            self.assertEqual((mod / 'chives.dat').read_bytes(), b'SLAYER1\0' + bytes(40))


if __name__ == '__main__':
    unittest.main()
