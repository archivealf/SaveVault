"""New bridge checks. Only synthetic saves and a loopback HTTP server."""
import copy
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vendor"))

import app
from savevault_bridge import routes
from savevault_bridge.vault import VaultError
from test_xbox_cloud import story_jsav


@pytest.fixture
def setup(tmp_path,monkeypatch):
    data=tmp_path/"runtime";data.mkdir()
    monkeypatch.setattr(app,"DATA",data)
    monkeypatch.setattr(app,"STATE",copy.deepcopy(app.STATE))
    monkeypatch.setattr(app,"JOB",copy.deepcopy(app.JOB))
    monkeypatch.setattr(app,"LOCAL_PREVIOUS",{})
    monkeypatch.setenv("SAVEVAULT_DB",str(tmp_path/"vault.sqlite3"))
    app.STATE.update(session=str(data/"session"),selectionId="test",localEdit=False,xboxCloudSession=None)
    app.JOB["status"]="idle"
    dec=data/"session"/"dec"/"sdimg_SAVEDATASARC0000";dec.mkdir(parents=True)
    payload=story_jsav()
    (dec/"SARC0000").write_bytes(payload)
    slot=app.read_slot("sdimg_SAVEDATASARC0000",dec,standalone=True)
    app.STATE["slots"]=[slot]
    return payload,slot

def metadata(platform="PS5"):
    return {"name":"Test save","title":"Test","platform":platform,"profile":"Personal","build":"test-build","notes":"Synthetic"}

def body(slot, platform="PS5"):
    return {"selection":"test","file":slot["file"],"meta":metadata(platform)}

def test_capture_original_and_modified(setup):
    original,slot=setup
    result=routes.capture(app,body(slot))
    restored=routes.store().export(result["snapshot"],"raw")[1]
    assert restored==original
    # PS5's prepared edit is separate from the downloaded dec file.
    mod=Path(app.STATE["session"])/"mod"/Path(slot["dir"]).name
    mod.mkdir(parents=True)
    edited=story_jsav(cash=1234)
    (mod/slot["inner"]).write_bytes(edited);slot["modified"]=True
    result2=routes.capture(app,body(slot))
    assert routes.store().export(result2["snapshot"],"raw")[1]==edited
    assert Path(slot["dir"],slot["inner"]).read_bytes()==original
    assert routes.store().export(result["snapshot"],"raw")[1]==original

def test_capture_xbox_local_edited(setup):
    _,slot=setup
    app.STATE.update(localEdit=True,xboxCloudSession="synthetic")
    slot["modified"]=True
    edit=Path(app.STATE["session"])/"edited"
    edit.mkdir()
    data=story_jsav(cash=434)
    (edit/slot["inner"]).write_bytes(data)
    result=routes.capture(app,body(slot,"Xbox Series X|S"))
    assert routes.store().export(result["snapshot"],"raw")[1]==data
    with pytest.raises(VaultError):routes.capture(app,body(slot,"PS5"))

def test_capture_fails_closed(setup):
    _,slot=setup
    bad=body(slot);bad["selection"]="stale"
    with pytest.raises(VaultError):routes.capture(app,bad)
    app.JOB["status"]="running"
    with pytest.raises(VaultError):routes.capture(app,body(slot))
    app.JOB["status"]="idle"
    slot["modified"]=True
    with pytest.raises(VaultError):routes.capture(app,body(slot))
    assert not routes.store().state()["slots"]

def test_open_verified_copy(setup):
    original,slot=setup
    saved=routes.capture(app,body(slot))
    request={"slot":saved["id"],"revision":1,"path":"SARC0000"}
    with patch.object(app,"open_decrypted",wraps=app.open_decrypted) as fn:
        reply=routes.open_full(app,request)
    assert reply["ok"] and fn.called
    assert Path(app.STATE["session"],"dec","sdimg_SAVEDATASARC0000","SARC0000").read_bytes()==original
    assert routes.store().export(saved["snapshot"],"raw")[1]==original
    with pytest.raises(VaultError):routes.open_full(app,request) # active copy must close first

def test_bad_archive_and_revision(setup):
    _,slot=setup
    saved=routes.capture(app,body(slot))
    with pytest.raises(VaultError):routes.open_full(app,{"slot":saved["id"],"revision":2,"path":"SARC0000"})
    bogus=routes.store().add(metadata(),[("bad.dat",b"ASAV" + bytes(64))])
    with pytest.raises(VaultError):routes.open_full(app,{"slot":bogus["id"],"revision":1,"path":"bad.dat"})

def test_http_checks(setup,monkeypatch):
    _,slot=setup
    monkeypatch.setattr(app,"TOKEN","test-token-"+("x"*32))
    with ThreadingHTTPServer(("127.0.0.1",0),app.H) as http:
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        root="http://127.0.0.1:"+str(http.server_port)
        def req(path, body=None, vault_token=True, upstream_token=True, origin=None):
            headers={}
            if upstream_token: headers["X-SaveGarage-Token"]=app.TOKEN
            if vault_token: headers["X-Vault-Token"]=routes.TOKEN
            data=None
            if body is not None:
                headers.update({"Content-Type":"application/json","Origin":origin or root})
                data=json.dumps(body).encode()
            request=urllib.request.Request(root+path,headers=headers,data=data)
            with urllib.request.urlopen(request,timeout=10) as response:
                return response.read()
        try:
            page=req("/vault/")
            assert b"Capture open save" in page and b"Open full editor" in page and b"Save Vault" in page
            for bad in ({"upstream_token":False},{"vault_token":False}):
                with pytest.raises(urllib.error.HTTPError) as exc:
                    req("/api/vault/state",**bad)
                assert exc.value.code==403
            with pytest.raises(urllib.error.HTTPError) as exc:
                req("/api/vault/capture",body(slot),origin="https://example.org")
            assert exc.value.code==403
            fresh=json.loads(req("/api/vault/live"))
            assert fresh["slots"][0]["file"]==slot["file"]
            saved=json.loads(req("/api/vault/capture",body(slot)))
            assert saved["id"] and saved["platform"]=="PS5"
            assert json.loads(req("/api/vault/state"))["slots"][0]["id"]==saved["id"]
        finally:
            http.shutdown();thread.join(5)
