"""Save Vault 2.0: local snapshot bridge for the upstream save editor."""
from __future__ import annotations

import hmac
import ipaddress
import json
import os
import re
import secrets
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, quote, urlsplit

from .vault import Vault, VaultError, MAX_BODY, MAX_PACK, decode_files, path_name, validate_files

TOKEN = secrets.token_urlsafe(32)
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
       "img-src 'self' data:; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
_DB = None
_DB_PATH = None
_DB_LOCK = Lock()


def store():
    global _DB, _DB_PATH
    path = Path(os.environ.get("SAVEVAULT_DB") or Path.home()/".save-vault"/"vault.sqlite3")
    with _DB_LOCK:
        if _DB is None or _DB_PATH != path:
            _DB = Vault(path)
            _DB_PATH = path
        return _DB


def gate(handler, api=False, write=False):
    if not ipaddress.ip_address(handler.client_address[0]).is_loopback:
        raise VaultError("The archive is only accessible on this computer.",403)
    if api and not hmac.compare_digest(handler.headers.get("X-Vault-Token","").encode("utf-8"),TOKEN.encode("ascii")):
        raise VaultError("Archive session expired. Reload this page.",403)
    if write and handler.headers.get("Origin") != "http://"+handler.headers.get("Host",""):
        raise VaultError("Same-origin request required.",403)


def live(app):
    with app.LOCK:
        state=app.STATE
        if not state.get("session"):
            return {"selection":"","slots":[]}
        platform="Xbox Series X|S" if state.get("xboxCloudSession") else "PS5" if not state.get("localEdit") else None
        return {"selection":state.get("selectionId"),"platform":platform,
                "slots":[{"file":s["file"],"name":s["inner"],"title":s.get("subtitle") or s["inner"],"modified":bool(s.get("modified"))}
                         for s in state.get("slots",[]) if not s.get("decrypt")]}


def capture(app, body):
    """Capture saved (never unsaved draft) plaintext bytes. Do not transfer them."""
    with app.LOCK:
        state=app.STATE
        if not state.get("session") or body.get("selection")!=state.get("selectionId"):
            raise VaultError("The open save changed. Refresh the capture dialog.",409)
        if app.JOB.get("status")=="running":
            raise VaultError("Wait until the full editor finishes its current operation.",409)
        slot=app.slot_by_file(body.get("file"))
        if slot is None:
            raise VaultError("Save is not open or decrypted.",404)
        platform="Xbox Series X|S" if state.get("xboxCloudSession") else "PS5" if not state.get("localEdit") else None
        meta=body.get("meta")
        if not isinstance(meta,dict) or (platform and meta.get("platform")!=platform):
            raise VaultError("Select the same platform as the open save.")
        name=slot["inner"]
        if not re.fullmatch(r"SARC[0-9]{4}|memory\.dat",name):
            raise VaultError("Unknown story-save filename.")
        if state.get("localEdit"):
            if slot.get("modified"):
                path=Path(state["session"])/"edited"/name
                if not path.is_file():
                    raise VaultError("The saved edited copy isn't available; keep the original.")
            else:
                path=Path(slot["dir"])/name
        elif slot.get("modified"):
            path=Path(state["session"])/"mod"/Path(slot["dir"]).name/name
            if not path.is_file():
                raise VaultError("The saved edited copy isn't available; keep the original.")
        else:
            path=Path(slot["dir"])/name
        if not path.is_file() or path.stat().st_size>app.MAX_RECOVERY:
            raise VaultError("The plaintext story file is missing or too large.")
        raw=path.read_bytes()
        try:
            app.validate_recovery(raw)
        except app.Fail:
            raise VaultError("The full editor could not validate this story payload.",422) from None
    return store().add(meta,[(name,raw)])


def open_full(app, body):
    path=path_name(body.get("path"))
    v=store()
    # Resolve the slot, revision and bytes together before loading into the
    # full editor. Opening uses an independent copy and keeps all history.
    with v.transaction() as db:
        slot=v._slot(db,body.get("slot"))
        v._expect(slot,body.get("revision"))
        _,entries=v._verified(db,slot["snapshot"])
        raw=next((r for p,r,_ in entries if p==path),None)
    if raw is None:
        raise VaultError("The selected file does not exist.",404)
    name=Path(path).name
    if not re.fullmatch(r"SARC[0-9]{4}|memory\.dat",name):
        name="SARC0000"
    with app.LOCK:
        if app.JOB.get("status")=="running" or app.STATE.get("localEdit"):
            raise VaultError("Finish or close the current full-editor file first.",409)
        try:
            app.validate_recovery(raw)
            app.open_decrypted(name, raw, subtitle="Vault archive")
        except app.Fail:
            raise VaultError("Not a supported decrypted story payload.",422) from None
    return {"ok":True,"name":name}


def handle(app,h,method):
    url=urlsplit(h.path)
    path=url.path
    api=path.startswith("/api/vault/")
    try:
        gate(h,api,method=="POST")
        if not api:
            if method!="GET":
                raise VaultError("Method not allowed.",405)
            name={"/vault/":"index.html","/vault/app.js":"app.js","/vault/style.css":"style.css"}.get(path)
            if name is None:
                raise VaultError("Page not found.",404)
            raw=(app.UI/"vault"/name).read_bytes()
            if name=="index.html":
                raw=raw.replace(b"__SESSION_TOKEN__",TOKEN.encode("ascii"))
            return h._send(200, raw=raw, ctype={"index.html":"text/html; charset=utf-8","app.js":"text/javascript; charset=utf-8","style.css":"text/css; charset=utf-8"}[name],
                           headers={"Content-Security-Policy":CSP,"Referrer-Policy":"no-referrer","X-Frame-Options":"DENY"})
        v=store()
        route=path.removeprefix("/api/vault/")
        if method=="GET":
            q=parse_qs(url.query)
            def g(k): return q.get(k,[""])[0]
            if route=="live": result=live(app)
            elif route=="state": result=v.state()
            elif route=="inspect": result=v.inspect(g("slot"))
            elif route=="editor": result=v.editor(g("slot"),g("path"))
            elif route=="compare": result=v.compare(g("source"),g("destination"))
            elif route=="compare-detail": result=v.compare_detail(g("left"),g("right"),g("path"),g("offset") or "0",g("fields")=="1")
            elif route=="verify": result=v.verify(g("snapshot"))
            elif route in ("export","export-story"):
                name,raw=(v.export_story(g("snapshot"),g("path")) if route=="export-story" else v.export(g("snapshot"),g("kind")))
                return h._send(200,raw=raw,ctype="application/octet-stream",headers={"Content-Disposition":"attachment; filename*=UTF-8''"+quote(name,safe="")})
            else: raise VaultError("Unknown archive route.",404)
        else:
            if h.headers.get_content_type()!="application/json":
                raise VaultError("JSON content required.",415)
            try: n=int(h.headers.get("Content-Length",""))
            except ValueError: raise VaultError("Content length required.",411) from None
            if not 1<=n<=MAX_BODY:
                raise VaultError("Request exceeds archive limit.",413)
            previous_timeout=h.connection.gettimeout()
            h.connection.settimeout(60)
            try:
                raw=h.rfile.read(n)
                if len(raw)!=n: raise ValueError
                body=json.loads(raw)
            except (ValueError,UnicodeError,TimeoutError): raise VaultError("Invalid request.") from None
            finally: h.connection.settimeout(previous_timeout)
            if not isinstance(body,dict): raise VaultError("Expected a JSON object.")
            g=body.get
            if route=="capture": result=capture(app,body)
            elif route=="open-full": result=open_full(app,body)
            elif route=="import": result=v.add(g("meta"),decode_files(g("files")))
            elif route=="import-pack": result=v.import_pack(decode_files([{"name":"snapshot.svpack","data":g("data")}],MAX_PACK)[0][1],g("name"))
            elif route=="edit-story": result=v.edit_story(g("slot"),g("revision"),g("path"),g("changes"))
            elif route=="batch-edit": result=v.batch_edit(g("edits"))
            elif route=="branch": result=v.branch(g("slot"),g("revision"),g("name"))
            elif route=="transfer": result=v.transfer(g("source"),g("destination"),g("source_revision"),g("destination_revision"),g("mode"))
            elif route=="restore": result=v.restore(g("slot"),g("snapshot"),g("revision"))
            elif route=="rename": result=v.rename(g("slot"),g("name"),g("revision"))
            else: raise VaultError("Unknown archive operation.",404)
        return h._send(200,result)
    except VaultError as exc:
        return h._send(exc.status,{"error":str(exc)})
