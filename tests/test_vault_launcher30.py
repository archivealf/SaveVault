"""Launcher checks with temporary paths, no package downloads or editor launch."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import sys
import pytest

spec=importlib.util.spec_from_file_location("vault_launch",Path(__file__).resolve().parents[1]/"launch.py")
launch=importlib.util.module_from_spec(spec)
spec.loader.exec_module(launch)

def test_missing_pyvenv_config(tmp_path):
    exe=tmp_path/"python"
    exe.touch()
    assert not launch.environment_ok(tmp_path,exe)

def test_prefix_must_match(tmp_path,monkeypatch):
    exe=tmp_path/"python"
    exe.touch()
    (tmp_path/"pyvenv.cfg").touch()
    monkeypatch.setattr(launch,"check_python",lambda *_:SimpleNamespace(returncode=0,stdout=str(tmp_path.parent)))
    assert not launch.environment_ok(tmp_path,exe)
    monkeypatch.setattr(launch,"check_python",lambda *_:SimpleNamespace(returncode=0,stdout=str(tmp_path)))
    assert launch.environment_ok(tmp_path,exe)

def test_stale_environment_repaired(tmp_path,monkeypatch):
    monkeypatch.setattr(launch.Path,"home",lambda:tmp_path)
    monkeypatch.setenv("LOCALAPPDATA",str(tmp_path))
    root=tmp_path/".save-vault"
    env=root/("python-%d.%d"%sys.version_info[:2])
    exe=env/("Scripts/python.exe" if launch.os.name=="nt" else "bin/python")
    exe.parent.mkdir(parents=True);exe.write_text("broken")
    user_file=root/"vault.sqlite3";user_file.write_text("preserved")
    class FakeBuilder:
        def __init__(self,with_pip): assert with_pip
        def create(self,p):
            exe.parent.mkdir(parents=True)
            exe.write_text("new")
            (p/"pyvenv.cfg").touch()
            (p/"savevault-requirements").write_bytes((launch.ROOT/"requirements.txt").read_bytes())
    monkeypatch.setattr(launch.venv,"EnvBuilder",FakeBuilder)
    monkeypatch.setattr(launch,"check_python",lambda *_:SimpleNamespace(returncode=0,stdout=str(env)))
    assert launch.python_env()==exe
    backups=list(root.glob(env.name+".broken-*"))
    assert len(backups)==1
    assert (backups[0]/exe.relative_to(env)).read_text()=="broken"
    assert user_file.read_text()=="preserved"
