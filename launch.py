"""Save Vault 3.0 source launcher. Start one local authenticated web editor."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import venv
from uuid import uuid4
import webbrowser

ROOT=Path(__file__).resolve().parent

def check_python(executable, code):
    try:
        return subprocess.run([str(executable), "-c", code], capture_output=True,
                              text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def dependencies_ok(executable):
    result = check_python(executable, "import cryptography, psutil; from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes")
    return result is not None and result.returncode == 0


def environment_ok(env, executable):
    if not (env / "pyvenv.cfg").is_file() or not executable.is_file():
        return False
    result = check_python(executable, "import sys; print(sys.prefix)")
    return bool(result and result.returncode == 0 and
                os.path.normcase(os.path.realpath(result.stdout.strip())) ==
                os.path.normcase(os.path.realpath(env)))


def python_env():
    # The venv stays on the Windows local disk, even when ROOT is a UNC share.
    base = Path(os.environ.get("LOCALAPPDATA") or str(Path.home())) if os.name == "nt" else Path.home()
    root = base / ".save-vault"
    root.mkdir(parents=True, exist_ok=True)
    env = root / ("python-%d.%d" % sys.version_info[:2])
    executable = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    guard = acquire_lock(root)
    try:
        if not environment_ok(env, executable):
            if env.exists() or env.is_symlink():
                broken = env.with_name(env.name + ".broken-" + uuid4().hex[:12])
                env.rename(broken)
                print("Moved incomplete Python environment to", broken, flush=True)
            print("Creating isolated Python environment...", flush=True)
            venv.EnvBuilder(with_pip=True).create(env)
            if not environment_ok(env, executable):
                raise RuntimeError("New Python environment is invalid.")
        marker = env / "savevault-requirements"
        requirements = (ROOT / "requirements.txt").read_bytes()
        if not marker.is_file() or marker.read_bytes() != requirements or not dependencies_ok(executable):
            print("Installing required Python packages...", flush=True)
            # Local copy avoids pip having to resolve a requirements file over UNC.
            req = env / "savevault-install.txt"
            req.write_bytes(requirements)
            run = lambda *args: subprocess.run([str(executable), "-m", *args], check=True, cwd=env)
            pip = check_python(executable, "import pip")
            if not pip or pip.returncode:
                run("ensurepip", "--upgrade")
            run("pip", "install", "-r", str(req))
            if not dependencies_ok(executable):
                run("pip", "install", "--force-reinstall", "-r", str(req))
            if not dependencies_ok(executable):
                raise RuntimeError("Dependency import verification failed.")
            marker.write_bytes(requirements)
        return executable
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        raise SystemExit("Python setup failed: " + str(exc) +
                         "\nInstall standard Python from python.org, check internet access, then restart Save Vault. Your saves have not been changed.") from None
    finally:
        guard.close()

def acquire_lock(data):
    """Prevent two launched engines from mutating the same runtime directory."""
    f=open(data/".launch.lock","a+b")
    try:
        if os.name=="nt":
            import msvcrt
            if f.tell()==0:
                f.write(b"0");f.flush()
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        raise SystemExit("Save Vault is already using this runtime folder. Close its first window/terminal.")

def main():
    if sys.version_info < (3,10):
        raise SystemExit("Save Vault requires Python 3.10 or later.")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--use-current-python",action="store_true",help="Use current interpreter with dependencies already installed")
    parser.add_argument("--check-dependencies",action="store_true",help="Prepare Python and exit without starting the editor")
    parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--data",type=Path,default=Path.home()/".save-vault"/"console-editor")
    args=parser.parse_args()
    if not args.check_dependencies and not shutil.which("curl") and not shutil.which("curl.exe"):
        raise SystemExit("curl is required. Install it from your operating system's trusted package source.")
    if os.name!="nt": os.umask(0o077)
    env=dict(os.environ)
    # A fork should never inherit upstream release credentials or developer overrides.
    # Per-source authentication continues through the upstream sign-in UI.
    for k in list(env):
        if k.startswith(("SAVEGARAGE_","SAVEVAULT_")):
            env.pop(k,None)
    data=args.data.expanduser().resolve()
    data.mkdir(parents=True,exist_ok=True)
    lock=acquire_lock(data)
    env.update(SAVEGARAGE_DATA=str(data),SAVEGARAGE_HOST="127.0.0.1",SAVEGARAGE_LIFELINE="stdin",
               SAVEGARAGE_ALLOW="127.0.0.0/8",SAVEGARAGE_TOKEN=secrets.token_urlsafe(32),
               SAVEGARAGE_NO_BROWSER="1")
    token=env["SAVEGARAGE_TOKEN"]
    exe=Path(sys.executable) if args.use_current_python else python_env()
    if not dependencies_ok(exe):
        raise SystemExit("Missing required dependencies in selected Python environment.")
    if args.check_dependencies:
        print("Python dependencies verified.",flush=True)
        lock.close()
        return 0
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1",args.port))
        port=reservation.getsockname()[1]
    # The selected ephemeral port is unique at reservation time. The session
    # token prevents opening an unrelated service if another process races us.
    child=subprocess.Popen([str(exe),str(ROOT/"engine/main.py"),"--port",str(port),"--no-browser"],
                           cwd=ROOT,env=env,stdin=subprocess.PIPE)
    base=f"http://127.0.0.1:{port}"
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            if child.poll() is not None:
                raise SystemExit(f"Editor stopped during startup (exit {child.returncode}).")
            try:
                req=urllib.request.Request(base+"/",headers={"X-SaveGarage-Token":token})
                with opener.open(req,timeout=2) as response:
                    if b"Save Vault 3.0" in response.read():
                        break
            except (OSError,urllib.error.URLError):
                pass
            time.sleep(.2)
        else:
            raise SystemExit("Editor did not answer within 90 seconds.")
        # One-time token URL sets an HttpOnly session cookie then redirects.
        # Never write it to a persistent log.
        url=base+"/?sg_token="+token
        print("Save Vault 3.0 ready. Keep this terminal open. Ctrl+C stops it.",flush=True)
        if not args.no_browser:
            if not webbrowser.open(url):
                print("Open this local session URL:",url,flush=True)
        else:
            print("Open this local session URL:",url,flush=True)
        return child.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        if child.poll() is None:
            child.terminate()
            try: child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill();child.wait()
        if child.stdin: child.stdin.close()
        lock.close()

if __name__=="__main__":
    raise SystemExit(main())
