"""Offline synthetic archive tests: never starts the full editor or calls a console."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
from savevault_bridge.vault import Vault, VaultError
from test_xboxsave import jsav_like,section,CODE,SCRIPT

def sample_jsav():
    return jsav_like([(0x3000010d,section(CODE,0x3000010d,{"$data":12}))],[(0x1ed95b5e,section(SCRIPT,0x1ed95b5e,{"flag":True}))])

def add(v,name,raw,platform="PS5",extras=()):
    return v.add(dict(name=name,title=name,platform=platform,profile="Personal",build="test",notes=""), [("SARC0000",raw),*extras])

@pytest.fixture
def vault(tmp_path):
    return Vault(tmp_path/"vault.sqlite3")

def test_compare(vault):
    a=add(vault,"a",b"a"*256+b"xyz",extras=[("old",b"old")])
    b=add(vault,"b",b"a"*256+b"xY",extras=[("new",b"new")])
    out=vault.compare_detail(a["snapshot"],b["snapshot"],"SARC0000","256")
    assert out["page"]==dict(offset=256,total=259,left="78797a",right="7859",changed=2)
    assert {f["path"]:f["status"] for f in out["files"]}=={"SARC0000":"changed","old":"removed","new":"added"}
    for invalid in ["-1","257","512","banana"]:
        with pytest.raises(VaultError):
            vault.compare_detail(a["snapshot"],b["snapshot"],"SARC0000",invalid)

def choice(v,s,new):
    d=v.editor(s["id"],"SARC0000")["document"]
    f=next(f for g in d["groups"] for f in g["fields"] if f["kind"]=="int" and int(f["min"])<=new<=int(f["max"]) and f["value"]!=str(new))
    return dict(slot=s["id"],revision=s["revision"],path="SARC0000",changes=[dict(id=f["id"],value=str(new))])

def test_batch_and_history(vault):
    raw=sample_jsav()
    a=add(vault,"a",raw);b=add(vault,"b",raw)
    result=vault.batch_edit([choice(vault,a,19),choice(vault,b,21)])
    assert result["changed"]==2
    for before,entry in zip([a,b],result["results"]):
        after=entry["slot"]
        assert after["revision"]==2
        assert vault.export(before["snapshot"],"raw")[1]==raw
        assert vault.export(after["snapshot"],"raw")[1]!=raw
        assert vault.verify(after["snapshot"])["ok"]
        assert vault.inspect(after["id"])["history"][0]["kind"]=="batch-edit"
        assert vault.compare_detail(before["snapshot"],after["snapshot"])["files"][0]["status"]=="changed"
        semantic=vault.compare_detail(before["snapshot"],after["snapshot"],"SARC0000","0",True)
        assert len(semantic["fields"])==1 and semantic["fields"][0]["left"]=="12"
    events=vault.state()["recent"]
    assert len({e["operation"] for e in events if e["kind"]=="batch-edit"})==1

def test_batch_rollback(vault):
    a=add(vault,"a",sample_jsav());b=add(vault,"b",sample_jsav())
    first,second=choice(vault,a,19),choice(vault,b,21)
    second["changes"][0]["id"]="999999999"
    before=vault.state()
    with pytest.raises(VaultError): vault.batch_edit([first,second])
    assert vault.state()==before

def test_batch_guards(vault):
    a=add(vault,"a",sample_jsav());b=add(vault,"b",sample_jsav(),platform="Xbox Series X|S")
    e1,e2=choice(vault,a,19),choice(vault,b,21)
    for batch in ([e1,e1],[e1,e2],[e1], [e1,{**e2,"revision":0}]):
        with pytest.raises(VaultError):vault.batch_edit(batch)
    assert all(s["revision"]==1 for s in vault.state()["slots"])
