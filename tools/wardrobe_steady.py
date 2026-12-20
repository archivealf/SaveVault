"""The Wardrobe's Outfit editor holds still (1.52.0): a headless measurement of page jumps, list jumps and layout shift
while clothes are tried on, taken off, searched for, undone and checked.

The owner: "selecting clothes is really glitchy still and keeps jumping up". This script opens Wardrobe & gear, then
the Outfit editor (Lucia, Outfit 1), scrolls the page so the clothes picker is mid-screen and the picker's own list part
way down, and then does N random things a player does: tries clothes on (tiles and colour swatches), takes them off
(a worn tile, the picture or the bin in What you're wearing), picks a category, types a search and clears it, presses
Undo, clicks a row of What you're wearing, and waits for the automatic check; then it opens Wearing now and presses
Take off and Keep on, and goes back to Outfit 1. After each one it reads, on every painted
frame for 1.4 seconds: window.scrollY, the picker's and the 3D view's top, the picker list's scrollTop, the clicked
tile's top, and every 'layout-shift' entry. A jump is any frame where one of these moved by more than a pixel when
nothing the player did should move it (a new category or search may bring its list to the start: that is allowed once).

It needs a running Save Garage over a COPY of a test session, signed in to a fake GarlicSaves, and Playwright for
Python with a Chromium (the system one by default). The 3D models come from https://savegarage.dev/assets3d/.

  rm -rf /tmp/sg_steady && cp -a <test data> /tmp/sg_steady
  python3 -I tools/wardrobe_steady.py --serve /tmp/sg_steady --port 7347 &      (or run the engine yourself)
  python3 tools/wardrobe_steady.py --url http://127.0.0.1:7347/ --file sdimg_SAVEDATASARC0006 --n 50 --shots /tmp/shots

Exit status 0 when there were no jumps and the cumulative layout shift after the first load stayed under 0.02 at
1440x900 and 390x844."""
import argparse
import json
import os
import random
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# in the page from its first script: the layout shifts, and a sampler that reads the layout after each painted frame
PROBE = r"""
(() => {
  const d = n => !n ? '' : n.nodeType !== 1 ? '#' + n.nodeName : n.tagName.toLowerCase() + (n.id ? '#' + n.id : '') + [...n.classList].slice(0, 3).map(c => '.' + c).join('');
  const P = window.__steady = {ls: [], frames: null, anchor: null, from: 0};
  new PerformanceObserver(l => { for (const e of l.getEntries()) P.ls.push({t: e.startTime, v: e.value, recent: e.hadRecentInput,
    src: (e.sources || []).map(s => `${d(s.node)} ${Math.round(s.previousRect.y)}->${Math.round(s.currentRect.y)} h${Math.round(s.previousRect.height)}->${Math.round(s.currentRect.height)}`)}); })
    .observe({type: 'layout-shift', buffered: true});
  const top = sel => { const e = document.querySelector(sel); return e ? Math.round(e.getBoundingClientRect().top * 10) / 10 : null; };
  P.read = () => {
    const body = document.querySelector('.w3e-picker-body'), a = P.anchor && document.querySelector(P.anchor);
    const f = document.activeElement;
    return {y: Math.round(scrollY * 10) / 10, picker: top('.w3e-picker'), view: top('.w3e-view'), head: top('.w3e-grid'),
      list: body ? Math.round(body.scrollTop) : null, anchor: a ? Math.round(a.getBoundingClientRect().top * 10) / 10 : null,
      focus: f ? d(f) + (f.dataset?.act ? `[${f.dataset.act}]` : '') : '', h: document.documentElement.scrollHeight};
  };
  P.start = anchor => {
    P.anchor = anchor; P.frames = []; P.from = performance.now();
    const ch = new MessageChannel();
    ch.port1.onmessage = () => { if (P.frames) P.frames.push(P.read()); };
    const loop = () => { if (!P.frames) return; ch.port2.postMessage(0); requestAnimationFrame(loop); };   // after the frame is painted
    requestAnimationFrame(loop);
  };
  P.stop = () => { const f = P.frames; P.frames = null; return f; };
  P.shifts = since => P.ls.filter(e => e.t >= since);
})();
"""

WORDS = ['boot', 'jacket', 'black', 'hat', 'dress', 'red', 'jeans', 'bunny', 'shirt', 'gold']


def log(*a):
    print(*a, flush=True)


class Run:
    def __init__(self, page, size, shots, rnd, verbose):
        self.p, self.size, self.shots, self.rnd, self.verbose = page, size, shots, rnd, verbose
        self.jumps, self.list_jumps, self.actions, self.n_shot = [], [], [], 0
        self.phone = size[0] < 700

    def js(self, expr, arg=None):
        return self.p.evaluate(expr, arg)

    def shot(self, name):
        if not self.shots:
            return
        self.n_shot += 1
        self.p.screenshot(path=str(Path(self.shots) / f'{self.size[0]}-{self.n_shot:03d}-{name}.png'))

    def wait_idle(self, ms=400, limit=20000):
        """until nothing in main has changed for ms (the 3D pieces loading, the automatic check)"""
        self.js("""() => { window.__quiet = performance.now(); if (!window.__mo) { window.__mo = new MutationObserver(() => { window.__quiet = performance.now(); });
          window.__mo.observe(document.querySelector('main') || document.body, {subtree: true, childList: true, attributes: true, characterData: true}); } }""")
        t0 = time.time()
        while time.time() - t0 < limit / 1000:
            busy = self.js("() => document.querySelector('.opv-3d-spin:not([hidden])') ? performance.now() : window.__quiet")
            if self.js("() => performance.now()") - busy > ms:
                return
            self.p.wait_for_timeout(100)

    def open_editor(self, file):
        p = self.p
        p.wait_for_selector(f'[data-act="slot"][data-file="{file}"]', timeout=30000)
        p.click(f'[data-act="slot"][data-file="{file}"]')
        p.wait_for_timeout(400)
        p.click('[data-act="tab"][data-tab="wardrobe"]')
        p.wait_for_selector('[data-act="wd-sub"][data-sub="editor"]', timeout=30000)
        p.click('[data-act="wd-sub"][data-sub="editor"]')
        p.wait_for_selector('[data-act="oe-pick"]', timeout=30000)
        if self.js("() => !document.querySelector('[data-act=\"wd-who\"][data-who=\"lucia\"][aria-pressed=\"true\"], .w3e-whob.is-lucia[aria-pressed=\"true\"]')"):
            b = p.query_selector('.w3e-whob.is-lucia')
            if b:
                b.click()
                p.wait_for_timeout(500)
        p.click('[data-act="oe-pick"] >> nth=1')
        p.wait_for_selector('.w3e-tile[data-key]', state='attached', timeout=30000)
        if self.phone and not self.js("() => !!document.querySelector('.w3e-picker.is-open')"):
            p.click('[data-act="w3e-sheet"]')
        self.wait_idle(800)

    def place(self):
        """the page scrolled so the picker is mid-screen, its list part way down"""
        if self.phone:      # the picker is a sheet over the page: the page shows the 3D view under the head
            self.js("() => { const g = document.querySelector('.w3e-grid'); scrollTo(0, scrollY + g.getBoundingClientRect().top - 120); }")
        else:
            self.js("() => { const g = document.querySelector('.w3e-grid'); scrollTo(0, scrollY + g.getBoundingClientRect().top - innerHeight * 0.3); }")
        self.js("() => { const b = document.querySelector('.w3e-picker-body'); if (b) b.scrollTop = Math.min(b.scrollHeight - b.clientHeight, 420 + Math.random() * 300); }")
        self.p.wait_for_timeout(300)

    def visible(self, sel, inside_list=False):
        """the centres of the elements matching sel that are wholly on screen (and in the list's visible part)"""
        return self.js("""([sel, inList]) => {
          const b = document.querySelector('.w3e-picker-body')?.getBoundingClientRect(), bar = document.getElementById('pending');
          const bottom = Math.min(innerHeight, bar && !bar.hidden ? bar.getBoundingClientRect().top : innerHeight);
          const toast = document.querySelector('#toast.show')?.getBoundingClientRect();
          const sticky = document.querySelector('.w3e-search')?.getBoundingClientRect();
          return [...document.querySelectorAll(sel)].filter(e => !e.disabled && e.getClientRects().length).map(e => {
            const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
            if (r.top < 0 || r.bottom > bottom || r.width < 4) return null;
            if (inList && b && (r.top < b.top || r.bottom > b.bottom || (sticky && r.top < sticky.bottom + 2))) return null;
            if (toast && x > toast.left - 8 && x < toast.right + 8 && y > toast.top - 8 && y < toast.bottom + 8) return null;
            const hit = document.elementFromPoint(x, y);
            if (!hit || !(e === hit || e.contains(hit))) return null;
            const tile = e.closest('.w3e-tile, .w3e-wear');
            return {x, y, key: tile?.dataset.key ? `.w3e-tile[data-key="${CSS.escape(tile.dataset.key)}"]` : tile?.dataset.w3dRow ? `.w3e-wear[data-w3d-row="${CSS.escape(tile.dataset.w3dRow)}"]` : null,
              label: (e.getAttribute('aria-label') || e.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 50)};
          }).filter(Boolean);
        }""", [sel, inside_list])

    def act(self, kind):
        """one player action; returns (label, anchor selector, whether the list may move) or None when it can't be done here"""
        p, r = self.p, self.rnd
        if kind in ('tile', 'swatch', 'worn'):
            sel = {'tile': '.w3e-tile:not(.is-worn) .w3e-tpic', 'swatch': '.w3e-sw:not(.is-on)', 'worn': '.w3e-tile.is-worn .w3e-tpic'}[kind]
            xs = self.visible(sel, True)
            if not xs:
                return None
            x = r.choice(xs)
            return (f'{kind}: {x["label"]}', x['key'], False, lambda: p.mouse.click(x['x'], x['y']))
        if kind == 'cat':
            xs = self.visible('.w3e-catb:not(.is-on), .w3e-chip:not(.is-on)', True) or self.visible('.w3e-catb:not(.is-on)')
            if not xs:
                return None
            x = r.choice(xs)
            return (f'category: {x["label"]}', None, True, lambda: p.mouse.click(x['x'], x['y']))
        if kind == 'search':
            xs = self.visible('[data-w3e="q"]')
            if not xs:
                return None
            x, w = xs[0], r.choice(WORDS)

            def go():
                p.mouse.click(x['x'], x['y'])
                p.keyboard.press('Control+A')
                p.keyboard.type(w, delay=60)
            return (f'search: {w}', None, True, go)
        if kind == 'clear':
            if not self.js("() => !!document.querySelector('[data-w3e=\"q\"]')?.value"):
                return None
            xs = self.visible('[data-w3e="q"]')
            if not xs:
                return None
            x = xs[0]

            def go():
                p.mouse.click(x['x'], x['y'])
                p.keyboard.press('Escape')
            return ('clear the search', None, True, go)
        if kind == 'undo':
            xs = self.visible('.w3e-picker [data-act="oe-undo"]:not(:disabled), .w3e-save [data-act="oe-undo"]:not(:disabled), #toast.show [data-act="oe-undo"]')
            if not xs:
                return None
            x = r.choice(xs)
            return ('undo', None, False, lambda: p.mouse.click(x['x'], x['y']))
        if kind in ('wearrow', 'wearoff', 'weareye'):
            sel = {'wearrow': '.w3e-wear .w3e-lsub', 'wearoff': '.w3e-wear [data-act="oe-remove"]', 'weareye': '.w3e-wear [data-act="w3d-eye"]'}[kind]
            xs = self.visible(sel)
            if not xs:
                return None
            x = r.choice(xs)
            return (f'{kind}: {x["label"]}', x['key'] if kind != 'wearoff' else None, False, lambda: p.mouse.click(x['x'], x['y']))
        if kind == 'check':
            return ('wait for the automatic check', None, False, lambda: None)
        if kind in ('now', 'outfit1'):        # another outfit: Wearing now (Take off, Keep on) or back to Outfit 1
            xs = self.visible('[data-act="oe-pick"][data-slot="current"]' if kind == 'now' else '.w3e-slots > li:nth-child(2) [data-act="oe-pick"]')
            if not xs:
                return None
            x = xs[0]
            return (f'outfit: {x["label"] or kind}', None, True, lambda: p.mouse.click(x['x'], x['y']))
        if kind == 'takeoff':
            xs = self.visible('[data-act="oe-takeoff"], [data-act="oe-keepon"]')
            if not xs:
                return None
            x = r.choice(xs)
            return (f'take off / keep on: {x["label"]}', None, False, lambda: p.mouse.click(x['x'], x['y']))
        return None

    def step(self, kind):
        a = self.act(kind)
        if not a:
            return False
        label, anchor, list_moves, do = a
        before = self.js("() => __steady.read()")
        if anchor:
            self.js("a => { __steady.anchor = a; }", anchor)
            before = self.js("() => __steady.read()")
        t0 = self.js("() => performance.now()")
        self.js("a => __steady.start(a)", anchor)
        do()
        self.p.wait_for_timeout(1400)
        frames = self.js("() => __steady.stop()") or []
        self.wait_idle(300, 6000)
        after = self.js("() => __steady.read()")
        shifts = self.js("t => __steady.shifts(t)", t0)
        bad = []
        for f in frames + [after]:
            for k in ('y', 'picker', 'view', 'head'):
                if before[k] is not None and f[k] is not None and abs(f[k] - before[k]) > 1:
                    bad.append(f'{k} {before[k]}->{f[k]}')
            if anchor and before['anchor'] is not None and f['anchor'] is not None and abs(f['anchor'] - before['anchor']) > 1 and not list_moves:
                bad.append(f'clicked {before["anchor"]}->{f["anchor"]}')
        lists = [f['list'] for f in frames + [after] if f['list'] is not None]
        moves = [v for i, v in enumerate(lists) if abs(v - (lists[i - 1] if i else before['list'] or 0)) > 1]
        lbad = moves if not list_moves else moves[1:] if len(moves) > 1 else []
        rec = {'size': f'{self.size[0]}x{self.size[1]}', 'action': label, 'before': before, 'after': after,
               'page_jump': sorted(set(bad))[:6], 'list_jump': lbad[:6], 'shift': round(sum(s['v'] for s in shifts), 4),
               'cls': round(sum(s['v'] for s in shifts if not s['recent']), 4), 'sources': [x for s in shifts for x in s['src']][:6]}
        self.actions.append(rec)
        if bad:
            self.jumps.append(rec)
        if lbad:
            self.list_jumps.append(rec)
        flag = ('PAGE JUMP ' if bad else '') + ('LIST JUMP ' if lbad else '') + (f'SHIFT {rec["shift"]} ' if rec['shift'] else '')
        if self.verbose or flag:
            log(f'  {flag or "ok "}{label} | y {before["y"]}->{after["y"]} picker {before["picker"]}->{after["picker"]} view {before["view"]}->{after["view"]} '
                f'list {before["list"]}->{after["list"]} focus {after["focus"]}' + (f' | {rec["page_jump"][:3]} {rec["list_jump"][:3]} {rec["sources"][:3]}' if flag else ''))
        if self.shots and (len(self.actions) % 5 == 1 or bad or lbad):
            self.shot(f'{len(self.actions):02d}-{kind}')
        return True


def run_size(browser, url, file, size, n, seed, shots, verbose, video):
    phone = size[0] < 700
    ctx = browser.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2 if phone else 1, is_mobile=phone, has_touch=phone,
                              record_video_dir=video, record_video_size={'width': size[0], 'height': size[1]} if video else None)
    ctx.add_init_script(PROBE)
    ctx.add_init_script("try { localStorage.setItem('sg-w3e-drag-hint', '1'); sessionStorage.removeItem('sg-w3e-picker'); } catch {}")
    page = ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    R = Run(page, size, shots, random.Random(seed), verbose)
    R.open_editor(file)
    R.place()
    R.wait_idle(600)
    R.shot('start')
    t_load = page.evaluate("() => performance.now()")
    kinds = ['tile'] * 6 + ['swatch'] * 3 + ['worn'] * 2 + ['cat'] * 2 + ['search', 'clear', 'undo', 'undo', 'wearrow', 'wearoff', 'weareye', 'check']
    done = tries = 0
    while done < n and tries < n * 6:
        tries += 1
        k = R.rnd.choice(kinds)
        if R.step(k):
            done += 1
            if R.rnd.random() < 0.12:            # now and then the player scrolls the page or the list themselves
                R.place()
        elif k in ('tile', 'swatch') and tries % 4 == 0:
            R.place()
    # Wearing now: Take off and Keep on (what the game keeps outside the outfit), then back to Outfit 1
    if phone and page.evaluate("() => !!document.querySelector('.w3e-picker.is-open')"):
        page.click('[data-act="w3e-sheet"]')
        R.wait_idle(300)
    page.evaluate("() => { const h = document.querySelector('.w3e-head'); scrollTo(0, scrollY + h.getBoundingClientRect().top - 90); }")
    page.wait_for_timeout(300)
    if R.step('now'):
        R.wait_idle(600)
        page.evaluate("() => { const w = document.querySelector('.w3e-wearing'); scrollTo(0, scrollY + w.getBoundingClientRect().top - 160); }")
        page.wait_for_timeout(300)
        offs = sum(R.step('takeoff') for _ in range(4))
        log(f'  Wearing now: {offs} Take off / Keep on presses')
        page.evaluate("() => { const h = document.querySelector('.w3e-head'); scrollTo(0, scrollY + h.getBoundingClientRect().top - 90); }")
        page.wait_for_timeout(300)
        R.step('outfit1')
        done += 2 + offs
    shifts = page.evaluate("t => __steady.shifts(t)", t_load)
    cls = round(sum(s['v'] for s in shifts if not s['recent']), 4)
    total = round(sum(s['v'] for s in shifts), 4)
    ctx.close()
    return {'size': f'{size[0]}x{size[1]}', 'actions': done, 'page_jumps': len(R.jumps), 'list_jumps': len(R.list_jumps), 'cls': cls,
            'shift_all': total, 'errors': errors[:5], 'jump_detail': (R.jumps + R.list_jumps)[:12]}


def serve(data, port):
    """the engine over a copy of a test session: the console paired, GarlicSaves signed in (fake), encryption a copy"""
    os.environ.update(SAVEGARAGE_HOST='127.0.0.1', SAVEGARAGE_PORT=str(port), SAVEGARAGE_NO_BROWSER='1')
    sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
    import app
    app.DATA = Path(data)
    app.RESTORE_HOURS = 1e6
    app.STATE['console'] = {'host': '192.0.2.10', 'name': 'PS5', 'hostId': next(Path(data, 'consoles').iterdir()).name, 'firmware': '14230000'}
    app.STATE['paired'] = True
    app.STATE['network'] = {'ok': True, 'proxy': False}
    app.restore_session()
    app.G.reachable = lambda: True
    app.G.key = 'k' * 32
    app.same_subnet = lambda host: True
    app.G.encrypt = lambda zip_path, account, out_path, on_status=None: (shutil.copyfile(Path(app.STATE['session']) / 'orig' / Path(out_path).name, out_path), out_path)[1]
    log('test server on', port)
    app.ThreadingHTTPServer(('127.0.0.1', port), app.H).serve_forever()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--serve', metavar='DATA', help='run the test engine over this copy of the test data instead of measuring')
    ap.add_argument('--port', type=int, default=7347)
    ap.add_argument('--url', default='http://127.0.0.1:7347/')
    ap.add_argument('--file', default='sdimg_SAVEDATASARC0006', help='the save to open')
    ap.add_argument('--n', type=int, default=50, help='actions at each size')
    ap.add_argument('--seed', type=int, default=152)
    ap.add_argument('--sizes', default='1440x900,390x844')
    ap.add_argument('--shots', help='a folder for the screenshot sequence')
    ap.add_argument('--video', help='a folder for a video of each run')
    ap.add_argument('--json', help='write the full results here')
    ap.add_argument('--chromium', default=shutil.which('chromium') or shutil.which('chromium-browser'))
    ap.add_argument('-v', '--verbose', action='store_true')
    a = ap.parse_args()
    if a.serve:
        serve(a.serve, a.port)
        return 0
    from playwright.sync_api import sync_playwright
    for d in (a.shots, a.video):
        if d:
            Path(d).mkdir(parents=True, exist_ok=True)
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=a.chromium, args=['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        for i, s in enumerate(a.sizes.split(',')):
            w, h = map(int, s.split('x'))
            log(f'{w}x{h}:')
            r = run_size(b, a.url, a.file, (w, h), a.n, a.seed + i, a.shots, a.verbose, a.video)
            log(f'{r["size"]}: {r["actions"]} actions, {r["page_jumps"]} page jumps, {r["list_jumps"]} list jumps, CLS {r["cls"]} (all shifts {r["shift_all"]})'
                + (f', page errors {r["errors"]}' if r['errors'] else ''))
            out.append(r)
        b.close()
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1))
    ok = all(r['page_jumps'] == 0 and r['list_jumps'] == 0 and r['cls'] < 0.02 and not r['errors'] for r in out)
    log('PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
