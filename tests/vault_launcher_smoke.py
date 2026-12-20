"""Optional real-service smoke, with an isolated temporary home."""
import os, sys, subprocess, tempfile, json, time, signal, urllib.request, urllib.error, http.cookiejar, re
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="savevault-smoke-") as tmp:
    env=dict(os.environ,HOME=tmp,XDG_DATA_HOME=tmp)
    proc=subprocess.Popen([sys.executable,"launch.py","--use-current-python","--no-browser","--data",tmp+"/data"],env=env,cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=1)
    try:
        for line in proc.stdout:
            m=re.search(r"Open this local session URL: (http://127\.0\.0\.1:\d+/\?sg_token=[A-Za-z0-9_-]+)",line)
            if m: url=m.group(1);break
            if proc.poll() is not None: raise RuntimeError("Launcher exited early: "+str(proc.returncode))
        else: raise RuntimeError("Launcher did not produce its ready URL")
        base=url.split("/?")[0]
        no_proxy=urllib.request.ProxyHandler({})
        opener=urllib.request.build_opener(no_proxy,urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        try: urllib.request.build_opener(no_proxy).open(base+"/api/state",timeout=5)
        except urllib.error.HTTPError as e: assert e.code==403
        else: raise RuntimeError("Unauthenticated endpoint allowed")
        with opener.open(url,timeout=10) as r: html=r.read()
        assert b"Save Vault 2.1" in html and b"Snapshot Vault" in html
        with opener.open(base+"/api/state",timeout=10) as r: state=json.load(r)
        assert state["version"]=="1.66.0"
        with opener.open(base+"/vault/",timeout=10) as r: vault_html=r.read().decode()
        assert "Capture open save" in vault_html and "Open full editor" in vault_html
        token=re.search(r'name="vault-token" content="([^"]+)"',vault_html).group(1)
        req=urllib.request.Request(base+"/api/vault/state",headers={"X-Vault-Token":token})
        with opener.open(req,timeout=10) as r: assert json.load(r)["slots"]==[]
        print("Real launcher, session-cookie handshake, unauthorized 403, upstream state and integrated Vault state: PASS")
    finally:
        proc.send_signal(signal.SIGINT)
        try: proc.wait(timeout=18)
        except subprocess.TimeoutExpired: proc.kill();proc.wait()
