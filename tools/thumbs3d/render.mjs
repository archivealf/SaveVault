// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Renders a 256 px picture of every garment of the Save Garage 3D models (the web3d export), for the 3D wardrobe
// editor's catalogue cards, with the app's own viewer in headless Chromium (no npm, nothing fetched but 127.0.0.1):
//
//   node tools/thumbs3d/render.mjs <web3d folder> <out folder> [--only lucia|jason] [--port 8921] [--hair] [--ids id,id]
//
// Writes <out>/<character>/<item id>.webp and <out>/manifest.json {"format": "save-garage-thumbs/1", "size": 256,
// "items": {"lucia": [item ids], "jason": [...]}}. Upload <out> as <assets>/thumbs/ beside manifest.json; the page
// reads <assets>/thumbs/manifest.json and shows a garment's picture when it is listed. Strand hair and body parts are
// left out (the catalogue doesn't list them). A colourway of a shared model (colours_baked false) is tinted with its
// preset_rgb, as the page does. A garment already rendered is kept (delete it to render it again).
// --hair renders the hairstyles instead (Story hairstyles' and the Barber's cards; beards, brows and lashes too since
// 1.55.0): each hair kit on its character's head, from the
// front, into <out>/hair/<character>/<item id>.webp and <out>/hair/manifest.json {"format":
// "save-garage-hair-thumbs/1", "size": 256, "items": {...}}; upload <out>/hair as <assets>/thumbs/hair/.
// --npc (1.61.0) renders the Character looks' faces instead (the assets' npc/index.json, save-garage-npc3d/1): one
// portrait per NPC model, its head and hair from the front three-quarter, into <out>/npc/<model hash>.webp (the model's
// hash as 8 lower-case hex digits) and <out>/npc/manifest.json {"format": "save-garage-npc-thumbs/1", "size": 256,
// "items": [hashes]}; upload <out>/npc as <assets>/thumbs/npc/ and list the hashes under "npc" in thumbs/manifest.json.
import http from 'node:http';
import { spawn } from 'node:child_process';
import { readFileSync, writeFileSync, mkdirSync, existsSync, statSync, rmSync } from 'node:fs';
import { join, resolve, extname, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const [, , W3, OUT, ...rest] = process.argv;
if (!W3 || !OUT) { console.error('usage: node tools/thumbs3d/render.mjs <web3d folder> <out folder> [--only lucia|jason] [--port 8921]'); process.exit(2); }
const arg = k => { const i = rest.indexOf(k); return i >= 0 ? rest[i + 1] : null; };
const NPC = rest.includes('--npc'), HAIR = rest.includes('--hair'), IDS = arg('--ids') ? new Set(arg('--ids').split(',')) : null;
const ONLY = arg('--only'), PORT = Number(arg('--port') || 8921), CDP = PORT + 1;
const REPO = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.glb': 'model/gltf-binary', '.json': 'application/json'};
const sleep = ms => new Promise(r => setTimeout(r, ms));

// a static server on 127.0.0.1: /ui/ from the repo, /assets/ from the web3d folder, / the render page
const srv = http.createServer((q, s) => {
  const p = decodeURIComponent(new URL(q.url, 'http://x').pathname);
  const f = p === '/' ? join(REPO, 'tools/thumbs3d/render.html') : p.startsWith('/ui/') ? join(REPO, p) : p.startsWith('/assets/') ? join(resolve(W3), p.slice(8)) : '';
  const root = p.startsWith('/assets/') ? resolve(W3) : REPO;
  if (!f || p.includes('..') || !resolve(f).startsWith(root) || !existsSync(f) || !statSync(f).isFile()) { s.writeHead(404); s.end(); return; }
  s.writeHead(200, {'Content-Type': TYPES[extname(f)] || 'application/octet-stream'}); s.end(readFileSync(f));
}).listen(PORT, '127.0.0.1');

const m = JSON.parse(readFileSync(join(W3, 'manifest.json'), 'utf8'));
const jobs = [];
for (const [k, list] of Object.entries(m.garments_by_item || {})) {
  const [who, id] = k.split(':');
  if ((ONLY && who !== ONLY) || (IDS && !IDS.has(id))) continue;
  if (HAIR) {
    // a hair kit on its character: the biggest file where the export has two (a short stub and the whole style)
    // 1.55.0: beards, brows and lashes too, for the Barber's cards
    const g = list.map(i => m.garments[i]).filter(x => x?.file && ['hair', 'beard', 'brows', 'lashes'].includes(x.slot) && x.character === who).sort((a, b) => (b.bytes || 0) - (a.bytes || 0))[0];
    const c = m.characters?.[who]?.base;
    if (g && c?.file) jobs.push({who, id, file: g.file, base: c.file, layers: c.mesh_layers || {}, layer: g.layer || '', hides: g.hides || []});
    continue;
  }
  const g = list.map(i => m.garments[i]).find(x => x?.file && !x.strand_hair && x.kind !== 'body');
  // a colourway of a shared model (colours_baked false) is drawn in its colour, as the page tints it
  if (g) jobs.push({who, id, file: g.file, tint: g.colours_baked === false && Array.isArray(g.preset_rgb) ? g.preset_rgb : null});
}
if (NPC) {
  jobs.length = 0;
  const ix = JSON.parse(readFileSync(join(W3, 'npc', 'index.json'), 'utf8')), seen = new Set();
  for (const who of ['lucia', 'jason']) for (const e of Object.values(ix.looks?.[who] || {})) {
    if (!/^[0-9a-f]{8}$/.test(e.hash || '') || seen.has(e.hash) || (ONLY && who !== ONLY)) continue;
    seen.add(e.hash);
    jobs.push({who: 'npc', id: e.hash, base: e.base.file, hair: e.hair?.file || null, layers: e.base.mesh_layers || {}});
  }
}
// --shard i/n: only every n-th job from the i-th (several renderers side by side; the manifest is then the shard's)
const SH = /^(\d+)\/(\d+)$/.exec(arg('--shard') || '');
if (SH) { const [i, k] = [Number(SH[1]), Number(SH[2])]; const all = jobs.splice(0); all.forEach((j, x) => { if (x % k === i) jobs.push(j); }); }
const DEST = NPC ? OUT : HAIR ? join(OUT, 'hair') : OUT;
const profile = `/tmp/sg-thumbs3d-${CDP}`;
rmSync(profile, {recursive: true, force: true});
const chrome = spawn('chromium', ['--headless=new', '--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist',
  `--remote-debugging-port=${CDP}`, `--user-data-dir=${profile}`, '--no-proxy-server', '--force-color-profile=srgb', 'about:blank'], {stdio: 'ignore', detached: true});
const stop = () => { try { process.kill(-chrome.pid, 'SIGTERM'); } catch { /* gone */ } srv.close(); };
process.on('exit', stop);
let url;
for (let i = 0; i < 100 && !url; i++) { try { url = (await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json()).find(t => t.type === 'page')?.webSocketDebuggerUrl; } catch { /* starting */ } if (!url) await sleep(200); }
const ws = new WebSocket(url); await new Promise(r => (ws.onopen = r));
let n = 0; const pend = new Map();
ws.onmessage = e => { const d = JSON.parse(e.data); if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); } };
const send = (method, params = {}) => new Promise(r => { const i = ++n; pend.set(i, r); ws.send(JSON.stringify({id: i, method, params})); });
const js = async x => (await send('Runtime.evaluate', {expression: x, awaitPromise: true, returnByValue: true})).result?.result?.value;
await send('Page.navigate', {url: `http://127.0.0.1:${PORT}/`});
for (let i = 0; i < 200 && (await js('document.title')) !== 'READY'; i++) await sleep(250);
const done = {lucia: [], jason: [], npc: []};
let made = 0, kept = 0, failed = 0;
for (const j of jobs) {
  const f = join(DEST, j.who, j.id + '.webp');
  if (existsSync(f)) { done[j.who].push(j.id); kept++; continue; }
  const d = await js(NPC ? `npcThumb(${JSON.stringify(j)}).catch(e => 'ERR ' + e.message)` : HAIR ? `hairThumb(${JSON.stringify(j)}).catch(e => 'ERR ' + e.message)` : `thumb(${JSON.stringify(j.file)}, ${JSON.stringify(j.tint)}).catch(e => 'ERR ' + e.message)`);
  if (typeof d !== 'string' || !d.startsWith('data:image/webp;base64,')) { failed++; console.error('failed', j.who, j.id, String(d).slice(0, 80)); continue; }
  mkdirSync(dirname(f), {recursive: true});
  writeFileSync(f, Buffer.from(d.split(',')[1], 'base64'));
  done[j.who].push(j.id); made++;
  if (made % 50 === 0) console.log(`${made} rendered`);
}
for (const k of Object.keys(done)) done[k].sort();
mkdirSync(DEST, {recursive: true});
if (NPC) writeFileSync(join(OUT, 'npc', SH ? `manifest.${SH[1]}.json` : 'manifest.json'), JSON.stringify({format: 'save-garage-npc-thumbs/1', size: 256, items: done.npc}));
else { delete done.npc; writeFileSync(join(DEST, 'manifest.json'), JSON.stringify({format: HAIR ? 'save-garage-hair-thumbs/1' : 'save-garage-thumbs/1', size: 256, items: done})); }
console.log(`${made} rendered, ${kept} kept, ${failed} failed, of ${jobs.length}`);
stop(); process.exit(failed ? 1 : 0);
