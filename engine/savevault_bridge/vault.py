"""Save Vault: local, offline story-save snapshots and atomic slot operations."""
from __future__ import annotations

import base64
import binascii
import contextlib
import datetime as dt
import hashlib
import io
import json
import re
import sqlite3
import stat
import unicodedata
import zipfile
from pathlib import Path
from uuid import uuid4

PLATFORMS = ("PS5", "Xbox Series X|S")
MAX_BYTES = 64 * 1024 * 1024
MAX_FILES = 512
MAX_BODY = 91 * 1024 * 1024
MAX_SLOTS = 512
MAX_MANIFEST = 512 * 1024
MAX_PACK = MAX_BYTES + MAX_MANIFEST + 1024 * 1024

class VaultError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def label(value, name, limit=100, allow_empty=False):
    if not isinstance(value, str):
        raise VaultError(f"{name} must be text.")
    value = value.strip()
    if (not value and not allow_empty) or len(value) > limit or any(ord(x) < 32 or ord(x) == 127 for x in value):
        raise VaultError(f"{name} must be {'0' if allow_empty else '1'}–{limit} printable characters.")
    return value

def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{32}", value):
        raise VaultError("Invalid record identifier.")
    return value

def revision(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise VaultError("Invalid slot revision.")
    return value

def path_name(value):
    if not isinstance(value, str) or not value:
        raise VaultError("Invalid file path.")
    try:
        if len(value.encode("utf-8")) > 512: raise VaultError("File path is too long.")
    except UnicodeError:
        raise VaultError("File path is not valid Unicode.") from None
    if value != unicodedata.normalize("NFC", value):
        raise VaultError("File paths must use normalised Unicode.")
    parts = value.split("/")
    for part in parts:
        if (not part or part in (".", "..") or part[-1] in ". " or
            any(ord(c) < 32 or ord(c) == 127 or c in '\\:*?"<>|' for c in part) or
            len(part.encode("utf-8")) > 240 or
            re.fullmatch(r"(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])", part.split(".")[0], re.I)):
            raise VaultError(f"Unsafe or non-portable file path: {value}")
    return value

def validate_files(files):
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        raise VaultError(f"Select between 1 and {MAX_FILES} files.")
    seen, directories = set(), set()
    total, result = 0, []
    for item in files:
        if not isinstance(item, tuple) or len(item) != 2 or not isinstance(item[1], bytes):
            raise VaultError("Invalid file entry.")
        name, data = path_name(item[0]), item[1]
        p = name.casefold()
        prefixes = {p.rsplit("/", n)[0] for n in range(1, p.count("/") + 1)}
        if p in seen or p in directories or prefixes & seen:
            raise VaultError(f"Conflicting file path: {name}")
        seen.add(p); directories.update(prefixes)
        total += len(data)
        if total > MAX_BYTES:
            raise VaultError("A snapshot may contain at most 64 MiB of data.", 413)
        result.append((name, data, digest(data)))
    return sorted(result, key=lambda r: r[0])

def decode_files(entries, limit=MAX_BYTES):
    if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_FILES:
        raise VaultError("Select at least one local file (maximum 512).")
    files, total = [], 0
    for item in entries:
        if not isinstance(item, dict) or not isinstance(item.get("data"), str):
            raise VaultError("Invalid uploaded file.")
        encoded = item["data"]
        if len(encoded) > ((limit - total + 2)//3)*4:
            raise VaultError("Upload exceeds the size limit.", 413)
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise VaultError("File data could not be decoded.") from None
        total += len(raw)
        if total > limit:
            raise VaultError("Upload exceeds the size limit.", 413)
        files.append((item.get("name"), raw))
    return files

SCHEMA = """
CREATE TABLE IF NOT EXISTS blobs(hash TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(
 id TEXT PRIMARY KEY, created TEXT NOT NULL, platform TEXT NOT NULL,
 profile TEXT NOT NULL, build TEXT NOT NULL, title TEXT NOT NULL, notes TEXT NOT NULL,
 fingerprint TEXT NOT NULL, bytes INTEGER NOT NULL, file_count INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS files(
 snapshot TEXT NOT NULL REFERENCES snapshots(id), path TEXT NOT NULL,
 hash TEXT NOT NULL REFERENCES blobs(hash), size INTEGER NOT NULL,
 PRIMARY KEY(snapshot,path));
CREATE TABLE IF NOT EXISTS slots(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, current TEXT NOT NULL REFERENCES snapshots(id),
 revision INTEGER NOT NULL, updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT NOT NULL, kind TEXT NOT NULL,
 slot TEXT NOT NULL REFERENCES slots(id), before_id TEXT REFERENCES snapshots(id),
 after_id TEXT NOT NULL REFERENCES snapshots(id), operation TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_slot ON events(slot,seq DESC);
PRAGMA user_version=1;
"""

def fingerprint(entries):
    # Includes every relative path, payload digest and size in canonical order.
    tree = [[name, sha, len(raw)] for name, raw, sha in entries]
    return digest(json.dumps(tree, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

class Vault:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with contextlib.closing(self.connect()) as db:
            if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
                raise VaultError("Vault schema is unsupported.")
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=12, isolation_level=None)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        db.row_factory = sqlite3.Row
        return db

    @contextlib.contextmanager
    def transaction(self, write=False):
        with contextlib.closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    @staticmethod
    def _meta(meta):
        if not isinstance(meta, dict) or meta.get("platform") not in PLATFORMS:
            raise VaultError("Select PS5 or Xbox Series X|S.")
        return (meta["platform"], label(meta.get("profile"), "Profile alias"),
                label(meta.get("build"), "Game build"), label(meta.get("title"), "Save label"),
                label(meta.get("notes", ""), "Notes", 1000, True))

    @staticmethod
    def _snapshot(db, sid):
        row = db.execute("SELECT * FROM snapshots WHERE id=?", (identifier(sid),)).fetchone()
        if row is None:
            raise VaultError("Snapshot does not exist.", 404)
        return dict(row)

    @staticmethod
    def _slot(db, sid):
        row = db.execute("""SELECT slots.id, slots.name, slots.revision, slots.updated,
          snapshots.id AS snapshot, platform,profile,build,title,notes,fingerprint,bytes,file_count
          FROM slots JOIN snapshots ON current=snapshots.id WHERE slots.id=?""",
          (identifier(sid),)).fetchone()
        if row is None:
            raise VaultError("Slot does not exist.", 404)
        return dict(row)

    @staticmethod
    def _expect(slot, expected):
        if slot["revision"] != revision(expected):
            raise VaultError("Slot changed in another window. Refresh and try again.", 409)

    @staticmethod
    def _scope(value):
        return tuple(value[k] for k in ("platform", "profile", "build"))

    @staticmethod
    def _same_scope(a, b):
        if Vault._scope(a) != Vault._scope(b):
            raise VaultError("Slots must have the same platform, profile alias and game build. No platform conversion or account reassignment is performed.", 409)

    @staticmethod
    def _event(db, kind, slot, before, after, op):
        db.execute("INSERT INTO events(time,kind,slot,before_id,after_id,operation) VALUES(?,?,?,?,?,?)",
                   (now(), kind, slot, before, after, op))

    @staticmethod
    def _make_slot(db, sid, name, kind, op):
        if db.execute("SELECT COUNT(*) FROM slots").fetchone()[0] >= MAX_SLOTS:
            raise VaultError("This vault has reached its 512-slot limit.")
        slot = uuid4().hex
        db.execute("INSERT INTO slots VALUES(?,?,?,?,?)", (slot, name, sid, 1, now()))
        Vault._event(db, kind, slot, None, sid, op)
        return Vault._slot(db, slot)

    def add(self, meta, files):
        platform, profile, build, title, notes = self._meta(meta)
        name = label(meta.get("name"), "Slot name")
        entries = validate_files(files)
        sid, op = uuid4().hex, uuid4().hex
        with self.transaction(True) as db:
            db.execute("INSERT INTO snapshots VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (sid, now(), platform, profile, build, title, notes,
                       fingerprint(entries), sum(len(x[1]) for x in entries), len(entries)))
            for path, raw, sha in entries:
                db.execute("INSERT OR IGNORE INTO blobs VALUES(?,?)", (sha, raw))
                db.execute("INSERT INTO files VALUES(?,?,?,?)", (sid, path, sha, len(raw)))
            self._verified(db, sid)
            return self._make_slot(db, sid, name, "import", op)

    @staticmethod
    def _verified(db, sid):
        snap = Vault._snapshot(db, sid)
        rows = list(db.execute("""SELECT path,files.hash,size,data
          FROM files JOIN blobs ON files.hash=blobs.hash WHERE snapshot=? ORDER BY path""",(sid,)))
        entries = []
        for row in rows:
            raw = row["data"]
            if len(raw) != row["size"] or digest(raw) != row["hash"]:
                raise VaultError("Snapshot failed SHA-256 verification. Restore from an independent backup.", 409)
            entries.append((row["path"], raw, row["hash"]))
        if (len(entries) != snap["file_count"] or sum(len(x[1]) for x in entries) != snap["bytes"] or
            fingerprint(entries) != snap["fingerprint"]):
            raise VaultError("Snapshot manifest failed verification.", 409)
        try:
            validate_files([(x[0], x[1]) for x in entries])
        except VaultError:
            raise VaultError("Snapshot contains invalid file paths.", 409) from None
        return snap, entries

    def verify(self, sid):
        with self.transaction() as db:
            snap, entries = self._verified(db, sid)
            return {"ok": True, "files": len(entries), "bytes": snap["bytes"], "fingerprint": snap["fingerprint"]}

    def state(self):
        with self.transaction() as db:
            slots = [self._slot(db, row[0]) for row in db.execute("SELECT id FROM slots ORDER BY updated DESC,id")]
            recent = [dict(r) for r in db.execute("""SELECT events.*, slots.name FROM events
              JOIN slots ON events.slot=slots.id ORDER BY seq DESC LIMIT 20""")]
            return {"slots": slots, "recent": recent,
                    "storage": db.execute("SELECT COALESCE(SUM(length(data)),0) FROM blobs").fetchone()[0]}

    def inspect(self, slot_id):
        with self.transaction() as db:
            slot = self._slot(db, slot_id)
            files = [dict(r) for r in db.execute("SELECT path,hash,size FROM files WHERE snapshot=? ORDER BY path",
                                                  (slot["snapshot"],))]
            history = [dict(r) for r in db.execute("""SELECT events.seq,events.time,events.kind,events.after_id AS snapshot,
                snapshots.title,snapshots.bytes,snapshots.fingerprint
                FROM events JOIN snapshots ON events.after_id=snapshots.id
                WHERE slot=? ORDER BY seq DESC""", (slot_id,))]
            return {"slot": slot, "files": files, "history": history}

    def editor(self, slot_id, path=""):
        from .editor import JSAV
        with self.transaction() as db:
            slot = self._slot(db, slot_id)
            _, entries = self._verified(db, slot["snapshot"])
            candidates = [name for name, raw, _ in entries if raw.startswith(b"JSAV")]
            result = {"slot":slot, "candidates":candidates}
            if path:
                path_name(path)
                selected = next((raw for name,raw,_ in entries if name==path), None)
                if selected is None:
                    raise VaultError("Save file does not exist.",404)
                result["document"] = JSAV(selected).describe()
                result["path"] = path
            return result

    def edit_story(self, slot_id, expected, path, changes):
        with self.transaction(True) as db:
            slot = self._slot(db,slot_id)
            self._expect(slot,expected)
            return self._edit_story(db,slot,path,changes,"edit",uuid4().hex)

    def _edit_story(self, db, slot, path, changes, kind, operation):
        from .editor import JSAV
        path_name(path)
        snap, entries = self._verified(db,slot["snapshot"])
        selected = next((raw for name,raw,_ in entries if name==path), None)
        if selected is None:
            raise VaultError("Save file does not exist.",404)
        edited, count = JSAV(selected).edit(changes)
        entries = validate_files([(name,edited if name==path else raw) for name,raw,_ in entries])
        sid = uuid4().hex
        db.execute("INSERT INTO snapshots VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (sid,now(),snap["platform"],snap["profile"],snap["build"],snap["title"],snap["notes"],
                    fingerprint(entries),sum(len(x[1]) for x in entries),len(entries)))
        for name,raw,sha in entries:
            db.execute("INSERT OR IGNORE INTO blobs VALUES(?,?)",(sha,raw))
            db.execute("INSERT INTO files VALUES(?,?,?,?)",(sid,name,sha,len(raw)))
        self._verified(db,sid)
        db.execute("UPDATE slots SET current=?,revision=revision+1,updated=? WHERE id=?",
                   (sid,now(),slot["id"]))
        self._event(db,kind,slot["id"],slot["snapshot"],sid,operation)
        return {"slot":self._slot(db,slot["id"]),"changed":count}

    def batch_edit(self, edits):
        """One transaction, independently addressed fields, immutable originals."""
        if not isinstance(edits,list) or not 2 <= len(edits) <= 8:
            raise VaultError("Select 2–8 slots.")
        with self.transaction(True) as db:
            selected, seen = [], set()
            for edit in edits:
                if not isinstance(edit,dict):
                    raise VaultError("Invalid batch entry.")
                slot = self._slot(db,edit.get("slot"))
                if slot["id"] in seen:
                    raise VaultError("A batch cannot edit the same slot twice.")
                seen.add(slot["id"])
                self._expect(slot,edit.get("revision"))
                if selected:
                    self._same_scope(selected[0][0],slot)
                selected.append((slot,edit))
            operation = uuid4().hex
            results = []
            for slot,edit in selected:
                result = self._edit_story(db,slot,edit.get("path"),edit.get("changes"),"batch-edit",operation)
                if not result["changed"]:
                    raise VaultError("Every selected slot must contain an actual change.")
                results.append(result)
            return {"operation":operation,"results":results,"changed":sum(r["changed"] for r in results)}

    def compare_detail(self, first, second, path="", offset="0", fields=False):
        """Compare immutable verified snapshots; only return one bounded byte page."""
        with self.transaction() as db:
            a, left = self._verified(db,first)
            b, right = self._verified(db,second)
            x = {p:(raw,sha) for p,raw,sha in left}
            y = {p:(raw,sha) for p,raw,sha in right}
            files = []
            for name in sorted(x.keys() | y.keys()):
                l,r = x.get(name),y.get(name)
                files.append({"path":name,"status":"added" if l is None else "removed" if r is None else
                              "same" if l[1]==r[1] else "changed",
                              "left":None if l is None else {"size":len(l[0]),"hash":l[1]},
                              "right":None if r is None else {"size":len(r[0]),"hash":r[1]}})
            result = {"files":files,"compatible":self._scope(a)==self._scope(b)}
            if path:
                path_name(path)
                if path not in x and path not in y:
                    raise VaultError("File not found in either snapshot.",404)
                if not isinstance(offset,str) or not re.fullmatch(r"[0-9]{1,9}",offset):
                    raise VaultError("Invalid byte offset.")
                start = int(offset)
                l = x.get(path,(b"",None))[0]
                r = y.get(path,(b"",None))[0]
                total = max(len(l),len(r))
                if start >= max(1,total) or start % 256:
                    raise VaultError("Offset must be an existing 256-byte page.")
                lp,rp = l[start:start+256],r[start:start+256]
                result["page"] = {"offset":start,"total":total,"left":lp.hex(),"right":rp.hex(),
                                  "changed":sum(i>=len(lp) or i>=len(rp) or lp[i]!=rp[i]
                                                for i in range(max(len(lp),len(rp))))}
                if fields:
                    from .editor import JSAV
                    if not result["compatible"]:
                        raise VaultError("Field comparisons require matching platform, profile and build.")
                    if path not in x or path not in y:
                        raise VaultError("Field comparisons require a story file on both sides.")
                    def collect(raw):
                        doc = JSAV(raw).describe()
                        index, duplicated = {}, set()
                        for group in doc["groups"]:
                            for f in group["fields"]:
                                key = (group["id"], f["path"], f["kind"], f["name"])
                                if key in index:
                                    duplicated.add(key)
                                index[key] = f["value"]
                        for key in duplicated:
                            index.pop(key,None)
                        return index, duplicated, doc["limited"] or any(g.get("limited") for g in doc["groups"])
                    li,ld,ll = collect(l)
                    ri,rd,rl = collect(r)
                    result["fields"] = [{"group":k[0],"path":k[1],"kind":k[2],"name":k[3],
                                         "left":li.get(k),"right":ri.get(k)}
                                        for k in sorted((li.keys() | ri.keys()) - ld - rd)
                                        if li.get(k)!=ri.get(k)]
                    result["fields_limited"] = bool(ll or rl or ld or rd)
            return result

    def export_story(self, snapshot_id, path):
        from .editor import JSAV
        path_name(path)
        with self.transaction() as db:
            _, entries = self._verified(db,snapshot_id)
            raw = next((data for name,data,_ in entries if name==path),None)
            if raw is None:
                raise VaultError("Save file does not exist.",404)
            JSAV(raw)
            return path.rsplit("/",1)[-1]+".jsav", raw

    def compare(self, first, second):
        with self.transaction() as db:
            a, b = self._slot(db, first), self._slot(db, second)
            fa, fb = {}, {}
            for result, target in ((fa, a), (fb, b)):
                for r in db.execute("SELECT path,hash,size FROM files WHERE snapshot=?", (target["snapshot"],)):
                    result[r["path"]] = dict(r)
            changes = []
            for p in sorted(fa.keys() | fb.keys()):
                x, y = fa.get(p), fb.get(p)
                changes.append({"path": p, "status": ("added" if y is None else "removed" if x is None else
                    "same" if x["hash"] == y["hash"] else "changed"), "source": x, "destination": y})
            return {"compatible": self._scope(a) == self._scope(b), "files": changes, "source_revision":a["revision"],
                    "destination_revision":b["revision"]}

    def branch(self, slot_id, expected, name):
        with self.transaction(True) as db:
            slot = self._slot(db, slot_id)
            self._expect(slot, expected)
            self._verified(db, slot["snapshot"])
            return self._make_slot(db, slot["snapshot"], label(name, "New slot name"), "branch", uuid4().hex)

    def transfer(self, source_id, target_id, source_rev, target_rev, mode):
        if source_id == target_id or mode not in ("copy", "exchange"):
            raise VaultError("Choose two different slots and a valid operation.")
        with self.transaction(True) as db:
            source, target = self._slot(db, source_id), self._slot(db, target_id)
            self._expect(source, source_rev); self._expect(target, target_rev)
            self._same_scope(source, target)
            if source["snapshot"] == target["snapshot"]:
                raise VaultError("Both slots already contain this snapshot.", 409)
            self._verified(db, source["snapshot"]); self._verified(db, target["snapshot"])
            op = uuid4().hex
            writes = [(target, source["snapshot"])]
            if mode == "exchange":
                writes.append((source, target["snapshot"]))
            for slot, new in writes:
                db.execute("UPDATE slots SET current=?,revision=revision+1,updated=? WHERE id=?",
                           (new, now(), slot["id"]))
                self._event(db, mode, slot["id"], slot["snapshot"], new, op)
            return {"source": self._slot(db, source_id), "destination": self._slot(db, target_id)}

    def restore(self, slot_id, snapshot_id, expected):
        with self.transaction(True) as db:
            slot = self._slot(db, slot_id)
            self._expect(slot, expected)
            identifier(snapshot_id)
            if snapshot_id == slot["snapshot"]:
                raise VaultError("This snapshot is already active.")
            if not db.execute("SELECT 1 FROM events WHERE slot=? AND after_id=?", (slot_id,snapshot_id)).fetchone():
                raise VaultError("Snapshot is not part of this slot's history.", 409)
            snap, _ = self._verified(db, snapshot_id)
            self._same_scope(slot, snap)
            db.execute("UPDATE slots SET current=?,revision=revision+1,updated=? WHERE id=?",
                       (snapshot_id,now(),slot_id))
            self._event(db,"restore",slot_id,slot["snapshot"],snapshot_id,uuid4().hex)
            return self._slot(db,slot_id)

    def rename(self, slot_id, name, expected):
        with self.transaction(True) as db:
            slot = self._slot(db,slot_id)
            self._expect(slot,expected)
            db.execute("UPDATE slots SET name=?,revision=revision+1,updated=? WHERE id=?",
                       (label(name,"Slot name"),now(),slot_id))
            return self._slot(db,slot_id)

    def export(self, sid, kind):
        with self.transaction() as db:
            snap, entries = self._verified(db,sid)
            safe = re.sub(r"[^a-zA-Z0-9_-]+","-",snap["title"]).strip("-")[:60] or "snapshot"
            if kind == "raw" and len(entries) == 1 and "/" not in entries[0][0]:
                return entries[0][0], entries[0][1]
            if kind not in ("raw","pack"):
                raise VaultError("Unknown export type.")
            output=io.BytesIO()
            with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
                if kind == "pack":
                    manifest={"format":"save-vault-snapshot-v1","metadata":
                        {k:snap[k] for k in ("platform","profile","build","title","notes")},
                        "fingerprint":snap["fingerprint"],
                        "files":[{"path":p,"size":len(raw),"sha256":sha} for p,raw,sha in entries]}
                    z.writestr("manifest.json",json.dumps(manifest,ensure_ascii=False).encode("utf-8"))
                for path,raw,_ in entries:
                    z.writestr(("files/" if kind=="pack" else "")+path,raw)
            return safe+(".svpack" if kind=="pack" else ".zip"),output.getvalue()

    def import_pack(self, raw, name):
        if len(raw)>MAX_PACK:
            raise VaultError("Archive is too large.",413)
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                infos=z.infolist()
                if not 2 <= len(infos) <= MAX_FILES+1 or len({i.filename for i in infos}) != len(infos):
                    raise VaultError("Invalid snapshot archive entries.")
                byname={i.filename:i for i in infos}
                if "manifest.json" not in byname or byname["manifest.json"].file_size>MAX_MANIFEST:
                    raise VaultError("Missing or oversized manifest.")
                if any(i.is_dir() or stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1 for i in infos):
                    raise VaultError("Directories, links and encrypted archive entries are unsupported.")
                manifest=json.loads(z.read("manifest.json"))
                if not isinstance(manifest,dict) or manifest.get("format")!="save-vault-snapshot-v1":
                    raise VaultError("This is not a Save Vault snapshot.")
                items=manifest.get("files")
                if not isinstance(items,list) or not 1<=len(items)<=MAX_FILES:
                    raise VaultError("Invalid archive file list.")
                raw_files=[]; paths={"manifest.json"}; total=0
                for item in items:
                    if not isinstance(item,dict):
                        raise VaultError("Invalid archive manifest entry.")
                    p=path_name(item.get("path"))
                    member="files/"+p
                    if member in paths or member not in byname:
                        raise VaultError("Duplicate or missing archive file.")
                    paths.add(member); size=byname[member].file_size; total+=size
                    if total>MAX_BYTES or size!=item.get("size"):
                        raise VaultError("Archive size does not match its manifest or exceeds limit.")
                    data=z.read(member)
                    if digest(data)!=item.get("sha256"):
                        raise VaultError("Archive checksum mismatch.")
                    raw_files.append((p,data))
                if paths!=set(byname) or fingerprint(validate_files(raw_files))!=manifest.get("fingerprint"):
                    raise VaultError("Archive manifest mismatch.")
                if not isinstance(manifest.get("metadata"),dict):
                    raise VaultError("Invalid archive metadata.")
                meta=dict(manifest["metadata"],name=name)
        except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeError, RuntimeError, ValueError, NotImplementedError, OSError, EOFError) as exc:
            raise VaultError("Snapshot archive is invalid or unsupported.") from exc
        return self.add(meta,raw_files)
