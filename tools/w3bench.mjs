// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's performance judge (lane I; ui/wardrobe/CONTRACT.md section 11). It reads the budgets from the
// tree under test (ui/wardrobe/index.js BUDGETS, imported in Node: the contract makes every module load with no DOM),
// so the numbers always come from the code, and judges what tests/ui/wardrobe3d/run.py measured in the browser:
//
//   node tools/w3bench.mjs --root <save-garage tree> --metrics <metrics.json>    judged metrics, JSON on stdout
//   node tools/w3bench.mjs --root <save-garage tree> --budgets                    the budgets, JSON on stdout
//   node tools/w3bench.mjs --root <tree> --metrics <file> --table                 a readable table instead
//
// A metric is {view, name, value, budget, kind, unit, note}: budget is a dotted path into BUDGETS ('frameMs.phone',
// 'gpuBytes.web'), kind is 'hard' (over budget: FAIL), 'timing' (over budget: WARN, since the harness renders with
// SwiftShader on a busy machine), 'zero' (must be 0) or 'info' (no budget). Answers [{view, name, value, limit,
// status, detail}]. No three.js, no browser and nothing written: Node only.
import {pathToFileURL} from 'node:url';
import {readFileSync} from 'node:fs';
import {resolve, join} from 'node:path';

export function pick(budgets, path) {
  if (!path) return undefined;
  let v = budgets;
  for (const k of String(path).split('.')) {
    if (v == null || typeof v !== 'object' || !(k in v)) return undefined;
    v = v[k];
  }
  return typeof v === 'number' ? v : undefined;
}

const fmt = (v, unit) => {
  if (typeof v !== 'number') return String(v);
  if (unit === 'B') return v >= 2 ** 20 ? `${(v / 2 ** 20).toFixed(1)} MB` : `${(v / 1024).toFixed(1)} KB`;
  return `${Math.round(v * 100) / 100}${unit ? ' ' + unit : ''}`;
};

// one metric against the budgets: {view, name, value, limit, status, detail}
export function judge(m, budgets) {
  const limit = pick(budgets, m.budget);
  const note = m.note ? ` (${m.note})` : '';
  const out = {view: m.view, name: m.name, value: m.value, limit: limit ?? null};
  if (m.kind === 'info') return {...out, status: 'INFO', detail: fmt(m.value, m.unit) + note};
  if (m.kind === 'zero') {
    const ok = m.value === 0;
    return {...out, limit: 0, status: ok ? 'PASS' : 'FAIL', detail: `${fmt(m.value, m.unit)}, budget 0${note}`};
  }
  if (limit === undefined) return {...out, status: 'WARN', detail: `${fmt(m.value, m.unit)}: no budget "${m.budget}" in index.BUDGETS${note}`};
  if (typeof m.value !== 'number' || !Number.isFinite(m.value)) return {...out, status: 'FAIL', detail: `not measured${note}`};
  const over = m.value > limit + 1e-9;
  const status = !over ? 'PASS' : m.kind === 'timing' ? 'WARN' : 'FAIL';
  return {...out, status, detail: `${fmt(m.value, m.unit)} of ${fmt(limit, m.unit)}${note}`};
}

export async function budgetsOf(root) {
  const m = await import(pathToFileURL(join(resolve(root), 'ui/wardrobe/index.js')).href);
  if (!m.BUDGETS || typeof m.BUDGETS !== 'object') throw new Error('ui/wardrobe/index.js exports no BUDGETS');
  return m.BUDGETS;
}

async function main(argv) {
  const arg = k => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : undefined; };
  const root = arg('--root') || '.';
  const budgets = await budgetsOf(root);
  if (argv.includes('--budgets')) { process.stdout.write(JSON.stringify(budgets, null, 1) + '\n'); return 0; }
  const file = arg('--metrics');
  if (!file) { process.stderr.write('usage: node tools/w3bench.mjs --root <tree> (--budgets | --metrics <file> [--table])\n'); return 2; }
  const metrics = JSON.parse(readFileSync(file, 'utf8'));
  const out = (Array.isArray(metrics) ? metrics : []).map(m => judge(m, budgets));
  if (argv.includes('--table')) {
    for (const r of out) process.stdout.write(`${r.status.padEnd(5)} ${String(r.view).padEnd(8)} ${r.name}: ${r.detail}\n`);
  } else process.stdout.write(JSON.stringify(out) + '\n');
  return out.some(r => r.status === 'FAIL') ? 1 : 0;
}

if (import.meta.url === pathToFileURL(process.argv[1] || '').href) {
  main(process.argv.slice(2)).then(c => { process.exitCode = c; }, e => { process.stderr.write(String(e?.stack || e) + '\n'); process.exitCode = 2; });
}
