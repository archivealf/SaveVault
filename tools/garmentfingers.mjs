// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Which glove models leave the fingertips bare (1.53.0, tools/gen_garmentfamilies.py --fingers): reads each glove's 3D
// model (Save Garage's own web3d export, the GLB files the manifest names) and counts the vertices whose strongest
// skin weight is on a fingertip joint (SKEL_<side>_Finger13, 23, 33, 43: the last joint of each finger). A glove whose
// mesh has (next to) none there is fingerless. Thumbs are left out: every glove covers the thumb's last joint.
//
//   node tools/garmentfingers.mjs <web3d dir with manifest.json> > fingers.json
//
// Writes {"format": "save-garage-fingers/1", "models": {drawable hash: {"tips": n, "total": n}}}. Reads files only.
import { MeshoptDecoder } from '../ui/vendor/meshoptimizer/meshopt_decoder_reference.js';
import fs from 'fs';
import path from 'path';

const CT = {5120: [Int8Array, 1], 5121: [Uint8Array, 1], 5122: [Int16Array, 2], 5123: [Uint16Array, 2], 5125: [Uint32Array, 4], 5126: [Float32Array, 4]};
const NC = {SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16};
const TIP = /^SKEL_[LR]_Finger[1-4]3$/;

function count(file) {
  const b = fs.readFileSync(file), jl = b.readUInt32LE(12), g = JSON.parse(b.subarray(20, 20 + jl).toString());
  const bin = b.subarray(20 + jl + 8);
  const views = g.bufferViews.map(v => {
    const e = v.extensions?.EXT_meshopt_compression;
    if (!e) return {buf: new Uint8Array(bin.subarray(v.byteOffset || 0, (v.byteOffset || 0) + v.byteLength)), stride: v.byteStride};
    const o = new Uint8Array(e.count * e.byteStride);
    MeshoptDecoder.decodeGltfBuffer(o, e.count, e.byteStride, bin.subarray(e.byteOffset || 0, (e.byteOffset || 0) + e.byteLength), e.mode, e.filter);
    return {buf: o, stride: e.byteStride};
  });
  const read = i => {
    const a = g.accessors[i], v = views[a.bufferView], [T, sz] = CT[a.componentType], n = NC[a.type], st = v.stride || sz * n;
    const dv = new DataView(v.buf.buffer, v.buf.byteOffset, v.buf.byteLength), out = [];
    const get = {1: T === Int8Array ? 'getInt8' : 'getUint8', 2: T === Int16Array ? 'getInt16' : 'getUint16', 4: T === Float32Array ? 'getFloat32' : 'getUint32'}[sz];
    for (let k = 0; k < a.count; k++) {
      const row = [];
      for (let c = 0; c < n; c++) row.push(dv[get]((a.byteOffset || 0) + k * st + c * sz, true));
      out.push(row);
    }
    return out;
  };
  const names = g.nodes.map(n => n.name || '');
  let tips = 0, total = 0;
  for (const node of g.nodes) {
    if (node.mesh === undefined || node.skin === undefined) continue;
    const J = g.skins[node.skin].joints;
    for (const p of g.meshes[node.mesh].primitives) {
      if (p.attributes.JOINTS_0 === undefined) continue;
      const j = read(p.attributes.JOINTS_0), w = read(p.attributes.WEIGHTS_0);
      for (let k = 0; k < j.length; k++) {
        let bi = 0;
        for (let c = 1; c < 4; c++) if (w[k][c] > w[k][bi]) bi = c;
        total++;
        if (TIP.test(names[J[j[k][bi]]])) tips++;
      }
    }
  }
  return {tips, total};
}

const dir = process.argv[2];
const man = JSON.parse(fs.readFileSync(path.join(dir, 'manifest.json'), 'utf8'));
const models = {};
for (const g of man.garments || []) {
  if (g.slot !== 'gloves' || !g.file || !/^[0-9a-f]{8}$/.test(g.drawable_hash || '') || g.stand_in || models[g.drawable_hash]) continue;
  models[g.drawable_hash] = count(path.join(dir, g.file));
}
process.stdout.write(JSON.stringify({format: 'save-garage-fingers/1', models}, null, 1) + '\n');
