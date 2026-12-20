// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Renders the Garage's car pictures from the Save Garage 3D models (the web3d export), with the app's own Showroom
// and garage3d.js in headless Chromium (no npm, nothing fetched but 127.0.0.1):
//
//   node tools/carpics/render.mjs <web3d folder> <out folder> --garage <GET /api/garage answer, any save>
//        [--port 8931] [--only hash,hash] [--limit N] [--set v1] [--shard i/n] [--every 10]
//
// Every configuration of every model in the manifest, plus the Standout Vehicles that are a configuration with other
// parts (engine/standoutdata.py) and the police looks whose kit livery isn't their configuration's own. Each picture
// is the car in its configuration's paint (a neutral grey where it has none) with its own parts and livery, from the
// front left (3/4), in the studio light of the 3D views, on the light backdrop of the garment pictures, as WebP:
// <out>/<set>/<model hash>/<key>-640.webp (640 x 360) and -320.webp (320 x 180).
// <out>/manifest.json {"format": "save-garage-carpics/1", "set", "sizes": [640, 320], "configs": {hash: [n]},
//   "models": {catalogue hash: key}, "standouts": {"model:preset": key}, "police": {look id: key}} lists only pictures
// that are on disk, so it can be published while a run goes on. Keys are "<hash>/<n>" (a configuration),
// "<hash>/s<preset>" (a standout's own parts) and "<hash>/p<look id>" (a police look with its kit livery).
// A picture already on disk is kept (resume: run the same command again). Progress goes to stdout; failures to
// <out>/failed.json. --shard i/n renders every n-th picture from the i-th (0-based), so n runs on n ports share the
// work; any of them, or a run with --limit 0 and nothing left, writes the manifest of everything on disk. A picture
// whose standout parts have no 3D model is drawn without them and listed in <out>/approx.json. The catalogue (models, standouts, police looks) is the same in every save's /api/garage answer.
import http from 'node:http';
import { spawn, execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync, mkdirSync, existsSync, statSync, rmSync, renameSync } from 'node:fs';
import { join, resolve, extname, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const [, , W3, OUT, ...rest] = process.argv;
const arg = k => { const i = rest.indexOf(k); return i >= 0 ? rest[i + 1] : null; };
if (!W3 || !OUT || !arg('--garage')) { console.error('usage: node tools/carpics/render.mjs <web3d folder> <out folder> --garage <garage.json> [--port 8931] [--only h,h] [--limit N] [--set v1]'); process.exit(2); }
const PORT = Number(arg('--port') || 8931), CDP = PORT + 1, LIMIT = Number(arg('--limit') || 0), SET = arg('--set') || 'v1';
const ONLY = arg('--only') ? new Set(arg('--only').split(',')) : null;
const [SHARD, SHARDS] = (arg('--shard') || '0/1').split('/').map(Number);
if (!(SHARDS >= 1 && SHARD >= 0 && SHARD < SHARDS)) { console.error('--shard i/n, 0 <= i < n'); process.exit(2); }
if (!/^v\d{1,3}$/.test(SET)) { console.error('--set: v1, v2 ...'); process.exit(2); }
const REPO = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.glb': 'model/gltf-binary', '.json': 'application/json'};
const sleep = ms => new Promise(r => setTimeout(r, ms));
const now = () => new Date().toISOString().slice(0, 19) + 'Z';
const {readGarage, closestConfig, modsFromWords} = await import(join(REPO, 'ui/garage3d.js'));

// the jobs, from the manifest and the catalogue
const M = JSON.parse(readFileSync(join(W3, 'manifest.json'), 'utf8'));
const GV = readGarage(M, 'http://127.0.0.1/assets/');
const CAT = JSON.parse(readFileSync(arg('--garage'), 'utf8'));
const ALIAS = M.vehicle_aliases || {};
const RECIPES = JSON.parse(execFileSync('python3', ['-I', join(REPO, 'tools/carpics/recipes.py')], {encoding: 'utf8'}));
const hashOf = m => (GV[ALIAS[m]] ? ALIAS[m] : m);
// a model's own picture: its first configuration that isn't a police or emergency one (the Mod shop's first car)
const firstOf = gv => Object.keys(gv.configs).find(k => !gv.configs[k].emergency) ?? Object.keys(gv.configs)[0];
const jobs = new Map(), plan = {models: {}, standouts: {}, police: {}};
const add = (key, j) => { if (!jobs.has(key)) jobs.set(key, {key, ...j}); };
const sameAsConfig = (gv, n, mods) => Object.entries(mods).every(([sl, p]) => gv.configs[n].slots[sl] === p);
const want = h => !ONLY || ONLY.has(h);
for (const h of Object.keys(GV)) { const n = firstOf(GV[h]); if (n != null && want(h)) { add(`${h}/${n}`, {h, n, mods: {}, why: 'model'}); plan.models[h] = `${h}/${n}`; } }
for (const m of CAT.catalogue || []) { const h = hashOf(m.model), gv = GV[h]; if (gv && plan.models[h]) plan.models[m.model] = plan.models[h]; }
for (const [a, h] of Object.entries(ALIAS)) if (plan.models[h]) plan.models[a] ||= plan.models[h];
for (const p of CAT.policeLooks || []) {
  const h = hashOf(p.model), gv = GV[h];
  if (!gv || !want(h)) continue;
  const n = p.config != null && gv.configs[String(p.config)] ? String(p.config) : firstOf(gv);
  const liv = p.kit?.livery, mods = liv && gv.mods[liv] ? {[gv.mods[liv].slot]: liv} : {};
  const key = sameAsConfig(gv, n, mods) ? `${h}/${n}` : `${h}/p${p.id}`;
  add(key, {h, n, mods: sameAsConfig(gv, n, mods) ? {} : mods, why: 'police'});
  plan.police[p.id] = key;
}
for (const s of CAT.standouts || []) {
  const h = hashOf(s.model), gv = GV[h], id = s.model + ':' + s.preset;
  if (!gv || !want(h)) continue;
  if (s.config != null && gv.configs[String(s.config)]) { add(`${h}/${s.config}`, {h, n: String(s.config), mods: {}, why: 'standout'}); plan.standouts[id] = `${h}/${s.config}`; continue; }
  const words = RECIPES[id];
  if (!words) continue;
  const n = closestConfig(gv, words), mods = modsFromWords(gv, n, words);
  const key = Object.keys(mods).length ? `${h}/s${s.preset}` : `${h}/${n}`;
  add(key, {h, n, mods, why: 'standout'});
  plan.standouts[id] = key;
}
for (const h of Object.keys(GV)) if (want(h)) for (const n of Object.keys(GV[h].configs)) add(`${h}/${n}`, {h, n, mods: {}, why: 'config'});
const all = [...jobs.values()];
const fileOf = (key, w) => join(OUT, SET, `${key}-${w}.webp`);
const done = j => existsSync(fileOf(j.key, 640)) && existsSync(fileOf(j.key, 320));
let todo = all.filter((j, i) => i % SHARDS === SHARD && !done(j));
if (LIMIT) todo = todo.slice(0, LIMIT);
console.log(`${now()} carpics${SHARDS > 1 ? ` shard ${SHARD}/${SHARDS}` : ''}: ${all.length} pictures (${all.length - all.filter(j => !done(j)).length} on disk), ${todo.length} to render this run`);

function readJson(f) { try { return JSON.parse(readFileSync(join(OUT, f), 'utf8')); } catch { return {}; } }
function writeManifest() {
  const have = new Set(all.filter(done).map(j => j.key)), configs = {};
  for (const k of have) { const [h, n] = k.split('/'); if (/^\d+$/.test(n)) (configs[h] ||= []).push(Number(n)); }
  for (const h of Object.keys(configs)) configs[h].sort((a, b) => a - b);
  const keep = o => Object.fromEntries(Object.entries(o).filter(([, k]) => have.has(k)).sort());
  const out = {format: 'save-garage-carpics/1', generated: now(), set: SET, sizes: [640, 320], width: 640, height: 360,
    backdrop: 'radial-gradient(75% 75% at 50% 40%, #f3f4f7, #d9dce3)', view: '3/4 front left', total: have.size,
    configs, models: keep(plan.models), standouts: keep(plan.standouts), police: keep(plan.police),
    approx: Object.keys(readJson('approx.json')).filter(k => have.has(k)).sort()};
  mkdirSync(OUT, {recursive: true});
  writeFileSync(join(OUT, 'manifest.json.tmp' + SHARD), JSON.stringify(out));
  renameSync(join(OUT, 'manifest.json.tmp' + SHARD), join(OUT, 'manifest.json'));
  return out;
}
if (!todo.length) { const o = writeManifest(); console.log(`${now()} carpics: nothing to render; manifest lists ${o.total}`); process.exit(0); }

// a static server on 127.0.0.1: /ui/ from the repo, /assets/ from the web3d folder, / the render page
const srv = http.createServer((q, s) => {
  const p = decodeURIComponent(new URL(q.url, 'http://x').pathname);
  const f = p === '/' ? join(REPO, 'tools/carpics/render.html') : p.startsWith('/ui/') ? join(REPO, p) : p.startsWith('/assets/') ? join(resolve(W3), p.slice(8)) : '';
  const root = p.startsWith('/assets/') ? resolve(W3) : REPO;
  if (!f || p.includes('..') || !resolve(f).startsWith(root) || !existsSync(f) || !statSync(f).isFile()) { s.writeHead(404); s.end(); return; }
  s.writeHead(200, {'Content-Type': TYPES[extname(f)] || 'application/octet-stream'}); s.end(readFileSync(f));
}).listen(PORT, '127.0.0.1');

const profile = `/tmp/sg-carpics-${CDP}`;
let chrome, ws, n = 0, pend = new Map();
const send = (method, params = {}) => new Promise((r, x) => { const i = ++n; pend.set(i, r); try { ws.send(JSON.stringify({id: i, method, params})); } catch (e) { pend.delete(i); x(e); } });
const js = async (x, ms = 180000) => {
  const r = await Promise.race([send('Runtime.evaluate', {expression: x, awaitPromise: true, returnByValue: true}), sleep(ms).then(() => ({timeout: true}))]);
  if (r.timeout) throw new Error('timed out');
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description?.split('\n')[0] || 'page error');
  return r.result?.result?.value;
};
const stopChrome = () => { try { ws?.close(); } catch { /* closed */ } try { process.kill(-chrome.pid, 'SIGKILL'); } catch { /* gone */ } };
// a fresh browser (at the start, and after a crash, a hang or every 300 cars: swiftshader's memory only grows)
async function startChrome() {
  if (chrome) stopChrome();
  rmSync(profile, {recursive: true, force: true});
  chrome = spawn('/usr/bin/chromium', ['--headless=new', '--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist',
    `--remote-debugging-port=${CDP}`, `--user-data-dir=${profile}`, '--no-proxy-server', '--force-color-profile=srgb', '--disable-background-timer-throttling',
    '--window-size=1400,900', 'about:blank'], {stdio: 'ignore', detached: true});
  let url;
  for (let i = 0; i < 150 && !url; i++) { try { url = (await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json()).find(t => t.type === 'page')?.webSocketDebuggerUrl; } catch { /* starting */ } if (!url) await sleep(200); }
  if (!url) throw new Error('chromium did not start');
  ws = new WebSocket(url); await new Promise((r, x) => { ws.onopen = r; ws.onerror = x; });
  pend = new Map();
  ws.onmessage = e => { const d = JSON.parse(e.data); if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); } };
  await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-reduced-motion', value: 'reduce'}]});
  await send('Page.navigate', {url: `http://127.0.0.1:${PORT}/`});
  for (let i = 0; i < 240 && (await js('document.title', 5000).catch(() => '')) !== 'READY'; i++) await sleep(250);
  const k = await js(`init('/assets/')`);
  if (!k) throw new Error('the page read no cars from the manifest');
}
process.on('exit', () => { stopChrome(); srv.close(); });
process.on('SIGTERM', () => { writeManifest(); process.exit(143); });
process.on('SIGINT', () => { writeManifest(); process.exit(130); });

// failures and approximations by key, read again before each write (other shards write them too)
const note = (f, k, x) => { const o = readJson(f); if (x) o[k] = x; else delete o[k]; writeFileSync(join(OUT, f + '.tmp' + SHARD), JSON.stringify(o, null, 1)); renameSync(join(OUT, f + '.tmp' + SHARD), join(OUT, f)); };
let made = 0, bad = 0, since = 0;
const t0 = Date.now();
await startChrome();
for (const j of todo) {
  if (since >= 300) { await startChrome(); since = 0; }
  let r, err = '';
  for (let tries = 0; tries < 2 && !r; tries++) {
    try { r = await js(`shot(${JSON.stringify({h: j.h, n: j.n, mods: j.mods})})`); }
    catch (e) { err = String(e.message || e); await startChrome().catch(e2 => { err += '; restart: ' + e2.message; }); since = 0; }
  }
  if (!r?.big?.startsWith('data:image/webp;base64,') || !r?.small?.startsWith('data:image/webp;base64,')) {
    bad++; note('failed.json', j.key, {error: err || 'no picture', at: now()});
    console.log(`${now()} failed ${j.key} (${j.why}): ${err.slice(0, 160)}`);
    continue;
  }
  if (readJson('failed.json')[j.key]) note('failed.json', j.key, null);
  if (r.missing?.length) note('approx.json', j.key, {missing: r.missing, why: j.why});
  mkdirSync(dirname(fileOf(j.key, 640)), {recursive: true});
  // the small one last: a key counts as done once both are on disk
  writeFileSync(fileOf(j.key, 640), Buffer.from(r.big.split(',')[1], 'base64'));
  writeFileSync(fileOf(j.key, 320), Buffer.from(r.small.split(',')[1], 'base64'));
  made++; since++;
  if (made % (Number(arg('--every')) || 10) === 0 || made === todo.length) {
    const rate = (Date.now() - t0) / 1000 / made, left = todo.length - made - bad;
    console.log(`${now()} ${made}/${todo.length} rendered, ${bad} failed, ${rate.toFixed(1)} s each, about ${(left * rate / 3600).toFixed(1)} h left (last ${j.key}; ms load,first draw,draw,encode ${r.ms})`);
  }
  if (made % 50 === 0) writeManifest();
}
const o = writeManifest();
console.log(`${now()} carpics: ${made} rendered, ${bad} failed this run; manifest lists ${o.total} of ${all.length}`);
process.exit(bad ? 1 : 0);
