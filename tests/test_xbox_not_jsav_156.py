"""xbox_not_jsav, 1.56.0 (qyyg, Discord, 8 Dec 2026, Save Garage 1.55.0 on Windows: "the content is not JSAV", read as
"my save is damaged", then every save deleted in the game).

xbox_not_jsav means a container whose header checksum, integrity trailer (an HMAC over the header and the encrypted
data), padding, LZ4 block and both sizes are all right, and whose content still isn't a story save's JSAV. Only whoever
sealed it with the game's key values made it so. Save Garage never writes one:

- every writer checks the JSAV before sealing (xboxsave.encode) or decodes the container it was given first (convert,
  fit_slot, make_asav's 1 to 1 path), and decodes what it wrote again;
- Send to Xbox decodes every changed container with its trailer checked before anything goes out, and reads the cloud
  back after (uploads.execute, by SHA-256);
- an Xbox download whose saves include such a container is refused at Open editor, naming the slot now, with nothing
  written anywhere (this file);
- the 1.55.0 edits (tattoos, Barber, masks, Mod shop, parts from other cars, guns, cards, heist prep, radio, contacts)
  written into an Xbox container the way the Xbox editor does it read back as a JSAV, on a game-written save when the
  owner's saves and key file are on this machine.

The card says so: Save Garage can't read the save, nothing was sent and no save was changed, download again from the
Xbox cloud (or choose another copy) or check that it is a story save, in all 14 languages."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402  (puts engine/ on the path)
import app                                                # noqa: E402
import platforms as P                                     # noqa: E402
import xboxsave as X                                      # noqa: E402
from xbox_cloud.common import ToolError                   # noqa: E402
from xbox_cloud.controller import Controller              # noqa: E402
from test_xboxsave import KEYS, reseal, template          # noqa: E402
import test_problem_cards as PC                           # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BAD_SLOT = 'SARC0005'


def not_jsav_container(slot=BAD_SLOT, content=b'NOPE' + bytes(60)):
    """An Xbox story container sealed with the key values around something that isn't a JSAV: what another tool holding
    the keys could write. Every check before the JSAV's own passes."""
    x = X.encode(TX.story_jsav(), template(X.XBOX, slot=slot, index=int(slot[4:])), KEYS)
    packed = X.lz4_compress(content)
    return reseal(x, X.ctr_crypt(KEYS, X.pkcs7_pad(packed)), u32={0x18: X.HDR + len(packed), 0x1C: X.HDR + len(content)})


class CloudWithAnUnreadableSave(TX.MemoryStorage):
    def __init__(self):
        super().__init__()
        raw = not_jsav_container()
        self.add(BAD_SLOT + ',savedGame', {X.BLOB_DATA: raw, X.BLOB_HEADER: X.save_game_header(raw)})
        self.uploads = []

    def upload_atom(self, ident, raw, progress):
        self.uploads.append(ident)
        super().upload_atom(ident, raw, progress)


def tree(folder):
    """Every file under folder and its SHA-256: what a step wrote, if anything."""
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(folder).rglob('*')) if p.is_file()}


class TheContainer(unittest.TestCase):
    def assertCode(self, code, fn, *args, **kw):
        with self.assertRaises(X.XboxSaveError) as e:
            fn(*args, **kw)
        self.assertEqual(e.exception.code, code, str(e.exception))

    def test_everything_before_the_jsav_checks_out(self):
        raw = not_jsav_container()
        h = X.parse_header(raw)
        X.check_story_header(h, len(raw))
        self.assertEqual(X.save_tag(KEYS, raw[:h.end - X.TAG]), raw[h.end - X.TAG:h.end])
        self.assertCode('xbox_not_jsav', X.decode, raw, KEYS)
        self.assertCode('xbox_not_jsav', X.decode, not_jsav_container(content=b'JSA'), KEYS)     # too short to be one

    def test_no_writer_seals_one(self):
        raw, good = not_jsav_container(), X.encode(TX.story_jsav(), template(X.XBOX, slot='SARC0003'), KEYS)
        self.assertCode('xbox_not_jsav', X.encode, b'NOPE' + bytes(60), good, KEYS, version=X.XBOX)
        self.assertCode('xbox_not_jsav', X.encode, b'', good, KEYS, version=X.XBOX)
        self.assertCode('xbox_not_jsav', X.convert, raw, KEYS, X.PS5)
        self.assertCode('xbox_not_jsav', P.fit_slot, raw, KEYS, 'SARC0001')
        self.assertCode('xbox_not_jsav', P.newest, raw, b'NOPE', KEYS)
        self.assertCode('xbox_not_jsav', P.make_asav, b'NOPE' + bytes(60), KEYS, 'SARC0003', X.XBOX, template=good)
        self.assertCode('xbox_not_jsav', P.xbox_zip, raw, BAD_SLOT, b'NOPE' + bytes(60), KEYS)

    def test_a_file_from_this_computer_is_only_refused(self):
        raw = not_jsav_container()
        info = P.inspect(X.BLOB_DATA, raw)
        self.assertEqual(info['kind'], 'asav')
        self.assertCode('xbox_not_jsav', P.extract, X.BLOB_DATA, raw, 0, KEYS)


class TheXboxFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.old_state, self.old_job, self.old_previous = copy.deepcopy(app.STATE), copy.deepcopy(app.JOB), dict(app.LOCAL_PREVIOUS)
        self.patches = [patch.object(app, 'DATA', self.data), patch.object(app, 'xbox_keys', lambda: KEYS)]
        for p in self.patches:
            p.start()
        app.STATE.update(localEdit=False, session=None, slots=[], user=None, xboxCloudSession=None)
        app.JOB.update(status='idle')
        app.LOCAL_PREVIOUS.clear()
        self.c = Controller(app)
        self.c.storage = CloudWithAnUnreadableSave()
        self.patches.append(patch.object(app, '_XBOX_CLOUD', self.c))
        self.patches[-1].start()

    def tearDown(self):
        self.c.close()
        app.STATE.clear(); app.STATE.update(self.old_state)
        app.JOB.clear(); app.JOB.update(self.old_job)
        app.LOCAL_PREVIOUS.clear(); app.LOCAL_PREVIOUS.update(self.old_previous)
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_open_editor_refuses_naming_the_slot_and_writes_nothing(self):
        self.c.download()
        self.assertIn(BAD_SLOT, [s['slot'] for s in self.c.saves])             # listed: its header is a story save's
        before, cloud = tree(self.c.batch), copy.deepcopy(self.c.storage.objects)
        with self.assertRaises(X.XboxSaveError) as e:
            self.c.open_editor()
        self.assertEqual(e.exception.code, 'xbox_not_jsav')
        self.assertTrue(e.exception.detail.startswith(BAD_SLOT + ' ('), e.exception.detail)
        self.assertIn('the content is not JSAV', e.exception.detail)
        self.assertEqual(tree(self.c.batch), before)                             # the download as it came
        self.assertEqual(self.c.storage.objects, cloud)                          # and the cloud
        self.assertEqual(self.c.storage.uploads, [])
        self.assertFalse(app.STATE.get('xboxCloudSession'))

    def test_send_never_carries_it(self):
        self.c.download()
        save = next(s for s in self.c.saves if s['slot'] == 'SARC0003')
        before, cloud = tree(self.c.batch), copy.deepcopy(self.c.storage.objects)
        with self.assertRaises(X.XboxSaveError) as e:                            # a prepared file for a good slot
            self.c.import_prepared(save['container'], not_jsav_container(slot='SARC0003'))
        self.assertEqual(e.exception.code, 'xbox_not_jsav')
        self.assertEqual(tree(self.c.batch), before)
        (self.c.batch / save['dataPath']).write_bytes(not_jsav_container(slot='SARC0003'))   # put there by hand
        with self.assertRaises((X.XboxSaveError, ToolError)) as e:
            self.c.upload()
        self.assertEqual(getattr(e.exception, 'code', None), 'xbox_not_jsav', str(e.exception))
        self.assertEqual(self.c.storage.objects, cloud)
        self.assertEqual(self.c.storage.uploads, [])


# ---------------------------------------------------------------- the 1.55.0 edits on a game-written save, as Xbox
FEATURES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = [FEATURES + n for n in ('A6a', 'B7a')]
GTA = '/home/helm/projects/gta-6-save'
# heist prep's towers need a save in the middle of The Cartel Heist (test_progress_155: all three towers rigged, one
# taken out here)
ACTIVE3 = GTA + '/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0001/SARC0001'
KEY_FILE = os.environ.get('SAVEGARAGE_XBOX_KEYS') or '/home/helm/projects/gta-6-save/research_scratch/alfizari-review/gta6_save_tool.py.txt'


def real_keys():
    try:
        return X.parse_keys(open(KEY_FILE, 'rb').read())
    except (OSError, X.XboxSaveError):
        return None


def edits_155(b):
    """One edit per feature 1.55.0 added, built from what the save offers ({} for a feature it offers nothing for)."""
    import tattoos, barber, guns, phonecontacts, heistprep, garage, outfiteditor, tryonpieces
    out = {}
    t = tattoos.read(b)
    add = []
    for who in ('lucia', 'jason'):
        have = {x if isinstance(x, str) else x.get('id') for x in t['characters'][who].get('have') or []}
        add += [{'owner': who, 'item': o['id']} for o in t['offer'] if o['who'] == who and o['id'] not in have][:2]
    out['tattoos'] = {'tattoos': {'add': add}}
    br = barber.read(b)
    out['barber'] = {'barber': {w: {'style': br['offer'][w]['style'][1]['id']} for w in ('lucia', 'jason') if len(br['offer'][w].get('style') or []) > 1}}
    luc = next(c for c in outfiteditor.read(b)['characters'] if c['key'] == 'lucia')
    empty = next(s['slot'] for s in luc['slots'] if s['empty'])
    mask = next(p for p in tryonpieces.PIECES if p['sub'] == 'masks' and p['who'] == 'lucia')
    out['masks'] = {'outfitEditor': {'lucia': {'slots': {empty: {'kits': [[mask['id'], '44e21c90']], 'label': 'cbe62f7c', 'allowUnwritten': True}}}}}
    g = garage.read(b)
    car = next((v for v in g['vehicles'] if v.get('modEdit') and v.get('model') in g['mods']['models']), None)
    if car:
        now = car['mods']['slots']
        sl = next(s for s in g['mods']['models'][car['model']] if [o for o in s['options'] if o != (now.get(s['slot']) or {}).get('part')])
        pick = next(o for o in sl['options'] if o != (now.get(sl['slot']) or {}).get('part'))
        out['modshop'] = {'garage': {'mods': [{'key': car['key'], 'set': {sl['slot']: pick}}], 'experimental': True}}
        for d in garage.partswap_catalogue(car['model'])['donors']:
            parts = [x for x in garage.partswap_catalogue(car['model'], d['model'])['parts'] if x['grade'] != 'unsupported']
            if parts:
                out['partswap'] = {'garage': {'partSwaps': [{'key': car['key'], 'set': {parts[0]['slot']: parts[0]['part']}}], 'experimental': True}}
                break
    gc = {}
    for c in guns.read(b)['characters']:
        own = {x['id'] for x in c['experimentalOwned']}
        ids = [x['id'] for x in c['experimental'] if x['id'] not in own][:3]
        if ids:
            gc.setdefault('experimental', {})[c['key']] = ids
    if gc:
        out['guns'] = {'guns': gc}
    out['cards'] = {'completion': {'collectibles': {'categories': ['cards'], 'card_items': 'give', 'card_character': 'lucia', 'cards': 'all'}}}
    hp = heistprep.read(b)
    hc = {'towers': hp['towers']['of']} if hp['towers'].get('canRaise') else {}
    if (hp.get('intel') or {}).get('canAdd'):
        hc['intel'] = True
    if hc:
        out['heistprep'] = {'completion': {'heistPrep': hc}}
    out['radio'] = {'world': {'radio': {'unlock': 'all'}}}
    pc = phonecontacts.read(b)
    cc = {k: [x['id'] for x in pc[k]] for k in ('restore', 'add') if pc.get(k)}
    if cc:
        out['contacts'] = {'world': {'contacts': cc}}
    return out


def heist_saves():
    """(label, JSAV) of the saves heist prep can change."""
    from test_progress_155 import _drop_towers
    yield 'two towers', _drop_towers(open(ACTIVE3, 'rb').read(), (0x7bac3874,))


def xbox_round_trip(case, jsav, out, keys):
    """out written into an Xbox container of jsav as Controller.prepare_edits writes a modified slot, then read the way
    Open editor reads a download."""
    container = P.make_asav(jsav, keys, 'SARC0003', X.XBOX, title='round trip')
    raw = X.encode(out, container, keys, version=X.XBOX)
    back, h = X.decode(raw, keys)
    case.assertEqual(back, out)
    case.assertEqual(back[:4], b'JSAV')
    X.check_jsav(back)
    case.assertEqual((h.version, h.slot), (X.XBOX, 'SARC0003'))
    case.assertEqual(len(X.save_game_header(raw)), X.SGH_SIZE)


@unittest.skipUnless(all(os.path.exists(p) for p in GAME + [ACTIVE3]) and real_keys(), "the owner's game-written saves and key file aren't on this machine")
class The155EditsWrittenAsXbox(unittest.TestCase):
    def test_each_edit_reads_back_as_a_jsav(self):
        import savedit
        keys = real_keys()
        written = set()
        for path in GAME:
            jsav = open(path, 'rb').read()
            for feat, edit in edits_155(jsav).items():
                with self.subTest(save=os.path.basename(path), feature=feat):
                    out, log = savedit.apply(jsav, edit)
                    self.assertNotEqual(out, jsav, feat)
                    xbox_round_trip(self, jsav, out, keys)
                    written.add(feat)
        import heistprep
        for label, jsav in heist_saves():
            with self.subTest(save=label, feature='heistprep'):
                hp = heistprep.read(jsav)
                self.assertTrue(hp['towers']['canRaise'], label)
                out, log = savedit.apply(jsav, {'completion': {'heistPrep': {'towers': hp['towers']['of']}}})
                self.assertNotEqual(out, jsav)
                xbox_round_trip(self, jsav, out, keys)
                written.add('heistprep')
        self.assertEqual(written, {'tattoos', 'barber', 'masks', 'modshop', 'partswap', 'guns', 'cards', 'heistprep', 'radio', 'contacts'})


# ---------------------------------------------------------------- the card
@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class TheCard(unittest.TestCase):
    def test_says_nothing_was_sent_or_changed_and_what_to_do(self):
        file, xbox, other = PC.node("""console.log(JSON.stringify([
          problemOf({code: 'xbox_not_jsav', detail: 'the content is not JSAV'}),
          problemOf({code: 'xbox_not_jsav', detail: 'SARC0005 (Autosave): the content is not JSAV'}, {kind: 'xbox'}),
          problemOf({code: 'xbox_bad_tag'})]));""")
        for p in (file, xbox):
            self.assertEqual((p['title'], p['tone']), ('Save Garage can’t read this save', 'warn'))
            self.assertNotIn('damaged', p['title'])
            self.assertEqual(p['why'], 'Save Garage can’t read what’s inside this save, so it won’t open it. It may not be a story save, or it may be damaged.')
            self.assertEqual(p['steps'][0], 'Nothing was sent, and no save was changed.')
            self.assertIn('Check that it is a story save: the Autosave or a save you made in the game.', p['steps'])
            self.assertIn('Error code: xbox_not_jsav', p['raw'])
        self.assertIn('Choose another copy of the save.', file['steps'])
        self.assertIn('Download your saves again from the Xbox cloud, then open the editor.', xbox['steps'])
        self.assertNotIn('Choose another copy of the save.', xbox['steps'])
        self.assertEqual(xbox['fix'], {'xbox': 'download', 'label': 'Go to Download'})
        self.assertIn('SARC0005', xbox['raw'])
        self.assertEqual(other['title'], 'This save is damaged')                  # the other refusals keep their card

    def test_in_every_language(self):
        texts = ['Save Garage can’t read this save', 'Save Garage can’t read what’s inside this save, so it won’t open it. It may not be a story save, or it may be damaged.',
                 'Nothing was sent, and no save was changed.', 'Check that it is a story save: the Autosave or a save you made in the game.',
                 'Download your saves again from the Xbox cloud, then open the editor.', 'Choose another copy of the save.', 'Go to Download']
        self.assertEqual(len(PC.LANGS), 15)
        for code, d in PC.LANGS.items():
            for t in texts:
                with self.subTest(lang=code, text=t):
                    self.assertTrue(d.get(t))
                    self.assertNotIn('—', d[t])
        for t in texts[:5]:
            self.assertNotIn('—', t)

    def test_the_page_maps_the_code_to_it(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('xbox_not_jsav: PLAT_UNREADABLE', js)
        self.assertIn("if (raw === 'xbox_not_jsav' && ctx.kind === 'xbox')", js)
        r = subprocess.run(['node', '--check', str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == '__main__':
    unittest.main()
