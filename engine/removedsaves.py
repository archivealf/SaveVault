# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Remove a save from the set a download sends back, and put it back (1.60.1, Discord #support, flexstore., macOS).

THE PROBLEM
  A player with 7 saves had one that crashed the game after a car edit. Every send-back, and every older download
  opened again, carried all of its saves to the PS5, the crashing one too, and there was no way to leave one out.

WHAT THE PS5 DOES WITH A SAVE THAT ISN'T SENT
  A download's saves come back to the PS5 as one Data Transfer entry: the GTA VI title folder
  (/user/home/<user>/savedata_prospero/PPSA01547/), one encrypted image per save (sdimg_SAVEDATASARC0000 ...
  sdimg_SAVEDATASARC0014 the manual saves, sdimg_sce_sdmemory the Autosave, sdimg_SAVEDATAPlayer and
  sdimg_SAVEDATASettingsProfileSettings the profile and settings), listed in lib/Transfer-Metadata/manifest.json and
  sent one after the other by vendor/poc/dt_source.py from the upload manifest dt_metadata writes. The PS5 takes the
  transfer only once the GTA VI save is deleted on it: while it still has one it "has nothing to receive" (the Send back
  step's delete step, ui/app.js; the experimental Replace without deleting is the one exception). So after a send-back
  the PS5 holds exactly the images that were sent, and a save left out of the send is gone from the PS5.
  The game finds its saves by their images (engine/encsave.py; the Xbox and PC builds the same way, by container,
  engine/platforms.py): no index lists the slots, so a set without one manual slot is what a player who never used that
  slot has. The images' sizes are summed from the files sent (dt_metadata.create_filtered_metadata), and the entry's
  final GFP5 header names only the entry, not its files.

WHAT THIS DOES
  The download is never changed: orig/ (the original copies), dec/, mod/ and lib/ stay exactly as they are, so the backup
  check that guards every send-back (app.backup_ready) and Undo all edits work as before. A removed save is a small record
  in the download's own removed/ folder (removed/<image>.json). The page no longer lists it for editing, and the
  send-back builds its transfer from a copy of the library without it (send_library). Put it back deletes the record.
  Only a manual save can be removed (sdimg_SAVEDATASARCnnnn): never the Autosave, which Continue loads, never the profile
  or settings, never a name with a path in it, and never the last story save of a download."""
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

FOLDER = 'removed'
AUTOSAVE = 'sdimg_sce_sdmemory'
REMOVABLE = re.compile(r'sdimg_SAVEDATASARC[0-9]{4}')
STORY = re.compile(r'sdimg_(?:SAVEDATASARC[0-9]{4}|sce_sdmemory)')


class Refused(ValueError):
    """A removal or put back that isn't made: code is the page's error code (bad_slot, remove_autosave,
    remove_last_save, removed_folder)."""

    def __init__(self, code, detail=''):
        super().__init__(code if not detail else '%s: %s' % (code, detail))
        self.code, self.detail = code, detail


def check_name(name):
    """name, when it is a manual save's image name; Refused otherwise (the Autosave: remove_autosave)."""
    if not isinstance(name, str):
        raise Refused('bad_slot')
    if name == AUTOSAVE:
        raise Refused('remove_autosave')
    if not REMOVABLE.fullmatch(name):
        raise Refused('bad_slot')
    return name


def _folder(sess):
    """The download's removed/ folder (not made here). A link or a file in its place is refused."""
    folder = Path(sess) / FOLDER
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        raise Refused('removed_folder', 'not a folder')
    return folder


def _record(sess, name):
    return _folder(sess) / (check_name(name) + '.json')


def records(sess):
    """The saves removed from the download, in file order: [{'file', 'removedAt', ...what remove kept}]. A record that
    can't be read still counts (the save stays out until it is put back): only its name is known then."""
    try:
        folder = _folder(sess)
    except Refused:
        return []
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(folder.glob('*.json')):
        name = path.name[:-len('.json')]
        if not REMOVABLE.fullmatch(name) or path.is_symlink() or not path.is_file():
            continue
        try:
            rec = json.loads(path.read_text('utf-8'))
            rec = rec if isinstance(rec, dict) else {}
        except (OSError, ValueError):
            rec = {}
        rec['file'] = name
        out.append(rec)
    return out


def names(sess):
    """The image names of the saves removed from the download."""
    return {r['file'] for r in records(sess)}


def remove(sess, name, story, info=None):
    """Take the manual save name out of the download's send set: its record written in removed/. story: the story saves
    of the download (image names) that the page lists. Refused: a name that isn't one of them (bad_slot), the Autosave
    (remove_autosave), the last story save left (remove_last_save). Returns the record."""
    check_name(name)
    story = {s for s in story if isinstance(s, str) and STORY.fullmatch(s)}
    if name not in story:
        raise Refused('bad_slot')
    if not story - names(sess) - {name}:
        raise Refused('remove_last_save')
    folder = _folder(sess)
    folder.mkdir(exist_ok=True)
    rec = {k: v for k, v in (info or {}).items() if k in ('inner', 'title', 'savedAt') and isinstance(v, (str, int, float))}
    rec.update(file=name, removedAt=int(time.time()))
    with tempfile.NamedTemporaryFile('w', dir=folder, prefix='.%s.' % name, suffix='.part', delete=False,
                                     encoding='utf-8') as tmp:
        json.dump(rec, tmp)
    os.replace(tmp.name, folder / (name + '.json'))
    return rec


def put_back(sess, name):
    """Put a removed save back in the send set: its record deleted. bad_slot when it isn't removed."""
    path = _record(sess, name)
    if path.is_symlink() or not path.is_file():
        raise Refused('bad_slot')
    path.unlink()
    try:
        path.parent.rmdir()                     # removed/ goes with its last record
    except OSError:
        pass


def send_library(lib, entry_id, leave_out, dest):
    """The transfer library to send from: lib itself when no image of entry entry_id is in leave_out, else a copy at dest
    (made fresh) with the entry's manifests listing only the other images, and those images (hard links, or copies where
    links can't be made). Returns (library, [image names left out]). lib is only read. Refused('remove_last_save')
    when no story save would be left."""
    from poc.dt_layout import existing_payload, payload_candidates
    lib, dest = Path(lib), Path(dest)
    meta = lib / 'Transfer-Metadata'
    doc = json.loads((meta / 'manifest.json').read_text('utf-8'))
    entry = doc[str(entry_id)]
    files = entry['files']
    left = [it['file'] for it in files if it.get('file') in leave_out]
    if not left:
        return lib, []
    kept = [dict(it) for it in files if it.get('file') not in leave_out]
    if not any(STORY.fullmatch(it.get('file', '')) for it in kept):
        raise Refused('remove_last_save')
    if dest.is_symlink() or dest.is_file():
        dest.unlink()
    elif dest.exists():
        shutil.rmtree(dest)
    out = dest / 'Transfer-Metadata'
    out.mkdir(parents=True)
    for extra in ('metadata.db', 'user-registry.json'):
        if (meta / extra).is_file():
            shutil.copyfile(meta / extra, out / extra)
    sent = dict(entry, files=kept)
    (out / 'manifest.json').write_text(json.dumps({str(entry_id): sent}, indent=2) + '\n', 'utf-8')
    (out / str(int(entry_id))).mkdir()
    (out / str(int(entry_id)) / 'manifest.json').write_text(
        json.dumps({'entry_id': int(entry_id), 'files': kept, str(entry_id): sent}, indent=2) + '\n', 'utf-8')
    for item in kept:
        src = existing_payload(lib, entry_id, item)
        if src is None:
            raise Refused('bad_slot', 'missing from the library: %s' % item['file'])
        target = payload_candidates(dest, entry_id, item)[0]
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(src, target)
        except OSError:
            shutil.copyfile(src, target)
    return dest, left
