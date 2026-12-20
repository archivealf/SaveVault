# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Screenshots of the Teleport tab's map for visual checks: every look x 2D/3D at the overview, Vice City downtown and
a coastline. python3 tools/map_shots.py OUT_DIR [BASE_URL]. Uses Playwright with /usr/bin/chromium (software GL)."""
import asyncio, os, sys, time
from playwright.async_api import async_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/mapv4/after'
BASE = sys.argv[2] if len(sys.argv) > 2 else 'http://192.168.1.177:7303/'
ONLY = os.environ.get('ONLY', '')            # e.g. "map" or "map_2d" to take a subset
VIEWS = {'over': None, 'vice': {'x': -1050, 'y': -250, 'dist': 2600}, 'coast': {'x': -7150, 'y': 950, 'dist': 3200}}
# VIEWSET=zoom: street-level spots (the same four the research overlays use) for checking roads against buildings
if os.environ.get('VIEWSET') == 'zoom':
    VIEWS = {'over': None, 'downtown': {'x': -900, 'y': -420, 'dist': 650}, 'beach': {'x': 1250, 'y': 1350, 'dist': 650},
             'ambrosia': {'x': -2796, 'y': 3685, 'dist': 650}, 'gellhorn': {'x': -6560, 'y': 4000, 'dist': 650},
             'vice': {'x': -1050, 'y': -250, 'dist': 2600}}
STYLES = os.environ.get('STYLES', 'sat,map,night').split(',')


async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/chromium',
                                    args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        pg = await b.new_page(viewport={'width': 1400, 'height': 1000})
        pg.on('console', lambda m: m.type in ('error', 'warning') and print('console', m.type, m.text[:200]))
        pg.on('pageerror', lambda e: print('pageerror', e))
        await pg.goto(BASE, wait_until='networkidle', timeout=90000)
        await pg.wait_for_timeout(2500)
        for sel in ['text=Open editor', 'text=Edit', '[data-step="edit"]']:
            try:
                await pg.click(sel, timeout=3000); break
            except Exception:
                pass
        await pg.wait_for_timeout(1500)
        t0 = time.time()
        await pg.click('text=Teleport', timeout=8000)
        await pg.wait_for_timeout(1200)
        await pg.screenshot(path=f'{OUT}/t0_1s.png')
        await pg.wait_for_function('() => { const e = document.querySelector(".lm3"); return e && e.lm3 && document.querySelector(".lm3-wait")?.hidden; }', timeout=90000)
        print('map ready after %.1f s' % (time.time() - t0))
        await pg.screenshot(path=f'{OUT}/t0_ready.png')
        # the map's own toolbar just under the page's sticky bar (the app does this itself since v4; harmless again)
        await pg.evaluate('() => { const m = document.querySelector(".lm3"), n = document.querySelector("[data-edit-nav]"); window.scrollBy(0, m.getBoundingClientRect().top - (n ? n.getBoundingClientRect().bottom : 0) - 8); }')
        await pg.wait_for_timeout(500)
        for style in STYLES:
            for dim in ['2d', '3d']:
                if ONLY and not f'{style}_{dim}'.startswith(ONLY):
                    continue
                await pg.click(f'.lm3-top [data-look="{style}"]', timeout=120000)
                await pg.click(f'.lm3-top [data-dim="{dim}"]', timeout=120000)
                for name, v in VIEWS.items():
                    if v is None:
                        await pg.click('.lm3 [data-act="home"]', timeout=120000)
                    else:
                        c = dict(v, tilt=0 if dim == '2d' else 50, bearing=0 if dim == '2d' else 20)
                        await pg.evaluate('c => document.querySelector(".lm3").lm3.jump(c)', c)
                        await pg.wait_for_timeout(800)   # a look's own first view can still be settling: jump again
                        await pg.evaluate('c => document.querySelector(".lm3").lm3.jump(c)', c)
                    await pg.wait_for_timeout(int(os.environ.get('WAIT', '7000')))
                    box = await pg.evaluate('() => { const r = document.querySelector(".lm3").getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }')
                    if name == 'over':
                        await pg.screenshot(path=f'{OUT}/{style}_{dim}_{name}_page.png', timeout=180000)
                    await pg.screenshot(path=f'{OUT}/{style}_{dim}_{name}.png', clip={'x': box[0], 'y': max(0, box[1]), 'width': box[2], 'height': min(box[3], 1000 - max(0, box[1]))}, timeout=180000)
        await b.close()

asyncio.run(main())
