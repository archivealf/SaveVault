"""Optional rendered smoke: install playwright. SAVEVAULT_TEST_CHROMIUM names an existing Chromium executable."""
import os, sys, subprocess, tempfile, signal, re, pathlib, json
from playwright.sync_api import sync_playwright, expect
root=pathlib.Path(__file__).resolve().parents[1]
python=pathlib.Path(sys.executable)
with tempfile.TemporaryDirectory(prefix="savevault-browser-") as tmp:
    path=pathlib.Path(tmp)/"SARC0000"
    subprocess.run([str(python),"-c","import sys;sys.path[:0]=['engine','vendor','tests'];from test_xbox_cloud import story_jsav;open(sys.argv[1],'wb').write(story_jsav())",str(path)],check=True,cwd=root)
    env=dict(os.environ,HOME=tmp,XDG_DATA_HOME=tmp)
    proc=subprocess.Popen([str(python),"launch.py","--use-current-python","--no-browser","--data",tmp+"/data"],env=env,cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=1)
    errors=[]
    try:
        for line in proc.stdout:
            m=re.search(r"Open this local session URL: (http://127\.0\.0\.1:\d+/\?sg_token=[A-Za-z0-9_-]+)",line)
            if m: url=m.group(1);break
        else: raise RuntimeError("No ready URL")
        base=url.split("/?")[0]
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get("SAVEVAULT_TEST_CHROMIUM"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage","--disable-gpu","--no-zygote"])
            page=browser.new_page(viewport={"width":1440,"height":1000})
            page.on("pageerror",lambda e:errors.append(str(e)))
            # UI smoke uses the loopback application only; no external requests.
            page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(base+"/") else route.abort())
            page.goto(url,wait_until="domcontentloaded",timeout=15000)
            page.locator("#main").wait_for(state="visible",timeout=15000)
            page.wait_for_function("document.querySelector('#main').innerText.trim().length > 40",timeout=15000)
            if os.environ.get("SAVEVAULT_SCREENSHOTS"):
                page.screenshot(path=os.path.join(os.environ["SAVEVAULT_SCREENSHOTS"], "connect.png"))
            expect(page.locator("#mast")).to_be_visible()
            page.get_by_role("link",name="Snapshot Vault").click()
            page.wait_for_url("**/vault/")
            page.locator("#importBtn").click()
            page.locator("input[type=file]").first.set_input_files(str(path))
            for k,v in {"importName":"Synthetic archive","importProfile":"Personal","importBuild":"fixture","importTitle":"Test story"}.items():
                page.locator("#"+k).fill(v)
            page.get_by_role("button",name="Create slot",exact=True).click()
            expect(page.locator("#slotTotal")).to_have_text("1",timeout=15000)
            page.locator("#fullEditBtn").click()
            page.get_by_role("button",name="Open copy",exact=True).click()
            page.wait_for_url(base+"/",timeout=15000)
            page.wait_for_function("document.querySelector('#main').innerText.trim().length > 40",timeout=15000)
            expect(page.locator("#studio-modules")).to_be_visible(timeout=15000)
            expect(page.locator("#studio-modules button[role=tab]")).to_have_count(16)
            shots=os.environ.get("SAVEVAULT_SCREENSHOTS")
            if shots: page.screenshot(path=os.path.join(shots,"overview.png"))
            page.locator("#tab-money").click()
            expect(page.locator("#tab-money")).to_have_attribute("aria-selected","true")
            expect(page.locator("#studio-context")).to_have_text("Money")
            expect(page.locator("#panel")).to_be_visible()
            if shots: page.screenshot(path=os.path.join(shots,"money.png"))
            page.locator("#tab-money").focus()
            page.keyboard.press("ArrowDown")
            expect(page.locator("#tab-ammo")).to_be_focused()
            page.keyboard.press("Enter")
            expect(page.locator("#tab-ammo")).to_have_attribute("aria-selected","true")
            page.locator("#tab-wardrobe").click()
            expect(page.locator("#tab-wardrobe")).to_have_attribute("aria-selected","true")
            page.locator("#tab-garage").click()
            expect(page.locator("#tab-garage")).to_have_attribute("aria-selected","true")
            page.locator("#studio-modules [data-tab=overview]").click()
            page.set_viewport_size({"width":390,"height":844})
            expect(page.locator("#studio-modules")).to_be_visible()
            if shots: page.screenshot(path=os.path.join(shots,"mobile.png"))
            page.get_by_role("link",name="Snapshot Vault").click()
            page.wait_for_url("**/vault/")
            page.locator("#captureBtn").click()
            page.locator("#captureProfile").fill("Personal")
            page.locator("#captureBuild").fill("fixture")
            page.locator("#captureName").fill("Captured copy")
            page.get_by_role("button",name="Capture snapshot",exact=True).click()
            expect(page.locator("#slotTotal")).to_have_text("2",timeout=15000)
            if shots:
                page.set_viewport_size({"width":1440,"height":1000})
                page.screenshot(path=os.path.join(shots,"archive.png"))
            assert not errors,errors
            print("Rendered Chromium E2E: full editor -> Vault -> import synthetic save -> open full editor -> capture saved copy -> 2 snapshots, no page errors: PASS")
            browser.close()
    finally:
        proc.send_signal(signal.SIGINT)
        try:proc.wait(timeout=18)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
