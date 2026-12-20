// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's materials (lane A, private to viewer.js): what the models need on top of what their files say.
// - Normal maps: files made before 1.57 carry the game's DirectX maps (green down), so their Y is turned over here; the
//   fixed files (<stem>.n1.glb, the hd bases, HD+) are glTF maps already (04-hdplus-contract.md 1).
// - Skin: a soft scatter past the light's edge, tinted with the game's subsurface colour (extras.sg_skin.profile in the
//   HD+ files, the same skin_default profile otherwise), and a little less image-based shine. Cheap, no extra pass.
// - The neck and wrist seams: the body's skin meshes meet at duplicated vertices whose normals differ, which drew a line
//   around the neck; their normals are averaged where they meet.
// - Cross-fades: each piece's materials can dissolve in or out with a screen-space dither (two copies of one piece, web
//   and HD, fade one into the other with no pop and no sorting), and glow at the rim (the selected piece, a preview).
// - Pictures go to the graphics card one or two a frame before a piece is shown, so a try-on never stalls a frame.
// three.js comes in as an argument, so this file loads in Node with no DOM.
export const NAME = 'viewer-look';
export const LANE = 'A';

// the game's skin shaders in the bases (web and hd tiers have no sg_skin extras): body, hands and feet, and the head
export const SKIN_SHADERS = Object.freeze(['210fbc6a', '379efcef']);
const shaderOf = name => (/shader\d+_([0-9a-f]{8})/.exec(String(name || '')) || [])[1] || '';
export const isSkin = m => !!(m?.userData?.sg_skin || SKIN_SHADERS.includes(shaderOf(m?.name)));
// the game's skin_default scatter colour (ff0d21, linear) mixed towards white so it tints rather than paints
export function scatterColour(THREE, m) {
  const hex = String(m?.userData?.sg_skin?.profile?.scatter_color || 'ff0d21ff').slice(0, 6);
  const c = new THREE.Color().setRGB(parseInt(hex.slice(0, 2), 16) / 255, parseInt(hex.slice(2, 4), 16) / 255, parseInt(hex.slice(4, 6), 16) / 255);
  return new THREE.Color(1, 1, 1).lerp(c, 0.55).multiplyScalar(0.5);
}

const DIFFUSE = 'reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );';
// skin (1.57 studio pass): a pre-integrated look without a lookup table. Each colour channel is lit from its own
// normal, red from one close to the surface's own (light travels further in skin for red), blue from the detailed
// normal map's, and wrapped past the terminator by its own width (red most), so the shadow edge warms and softens while
// the specular keeps the HD+ normals' detail
const SKIN_DIFFUSE = `{
    vec3 sgL = directLight.direction;
    vec3 sgNL = vec3( dot( normalize( mix( geometryNormal, sgFlatN, 0.7 ) ), sgL ),
      dot( normalize( mix( geometryNormal, sgFlatN, 0.35 ) ), sgL ), dot( geometryNormal, sgL ) );
    vec3 sgD = saturate( ( sgNL + sgWrap ) / ( 1.0 + sgWrap ) );
    vec3 sgBand = sgScatter * 0.35 * max( sgD.r - saturate( sgNL.b ), 0.0 );
    reflectedLight.directDiffuse += ( sgD + sgBand ) * directLight.color * BRDF_Lambert( material.diffuseColor );
  }`;
const FADE = `
uniform float sgFade; uniform float sgFadeSide; uniform vec3 sgRim;
float sgHash( vec2 p ) { return fract( 52.9829189 * fract( dot( p, vec2( 0.06711056, 0.00583715 ) ) ) ); }
`;
// clothes over clothes (1.57 studio pass): a piece under another is drawn as if a few millimetres further from the
// camera (its depth only, the picture stays where it is), so where it pokes a little through what covers it, the outer
// piece wins. sgInset: metres; the body moves only where sginset (per vertex: not the hands and face) says so
const INSET_VERT = `
uniform float sgInset; uniform float sgInsetAll; attribute float sginset;
`;
const INSET_PROJECT = `#include <project_vertex>
  {
    float sgK = sgInset * ( sgInsetAll > 0.5 ? 1.0 : sginset );
    if ( sgK > 0.0 ) {
      vec4 sgQ = projectionMatrix * vec4( mvPosition.xyz + normalize( mvPosition.xyz ) * sgK, 1.0 );
      gl_Position.z = sgQ.z / sgQ.w * gl_Position.w;
    }
  }`;

// one piece's uniforms, shared by all its materials: fade (1 shown), fadeSide (0 fades in as fade goes 0 to 1, 1 fades
// out), rim (the glow colour, black for none)
// inset: how far under other pieces it is drawn (metres, viewer.js sets it from the game's layer masks)
export function pieceUniforms(THREE) {
  return {sgFade: {value: 1}, sgFadeSide: {value: 0}, sgRim: {value: new THREE.Color(0, 0, 0)}, sgInset: {value: 0}};
}
// the skin's wrap width per colour channel (red light travels furthest)
export const SKIN_WRAP = Object.freeze([0.3, 0.14, 0.1]);

// a mesh material patched with the piece's uniforms (and the skin's light when skin): compiled once per kind and shared
export function patchMaterial(THREE, m, U, {skin = false, base = false} = {}) {
  if (!m || m.isShaderMaterial) return m;
  const scatter = skin ? {value: scatterColour(THREE, m)} : null;
  // the body's inset is its own per material (viewer.js sets each body mesh's from what covers its layer)
  const inset = base ? (m.userData.sgInset ||= {value: 0}) : (U.sgInset || {value: 0});
  if (!base) m.userData.sgInset = inset;
  const all = {value: base ? 0 : 1};
  if (skin && 'envMapIntensity' in m) m.envMapIntensity = 0.65;
  m.onBeforeCompile = sh => {
    sh.uniforms.sgFade = U.sgFade; sh.uniforms.sgFadeSide = U.sgFadeSide; sh.uniforms.sgRim = U.sgRim;
    sh.uniforms.sgInset = inset; sh.uniforms.sgInsetAll = all;
    sh.vertexShader = sh.vertexShader.replace('void main() {', `${INSET_VERT}void main() {`).replace('#include <project_vertex>', INSET_PROJECT);
    let f = sh.fragmentShader;
    if (skin && scatter) {
      sh.uniforms.sgScatter = scatter;
      sh.uniforms.sgWrap = {value: new THREE.Vector3(...SKIN_WRAP)};
      const chunk = THREE.ShaderChunk.lights_physical_pars_fragment;
      if (chunk.includes(DIFFUSE)) {
        f = f.replace('#include <lights_physical_pars_fragment>', 'uniform vec3 sgScatter; uniform vec3 sgWrap; vec3 sgFlatN;\n' + chunk.replace(DIFFUSE, SKIN_DIFFUSE));
        f = f.replace('#include <normal_fragment_begin>', '#include <normal_fragment_begin>\n  sgFlatN = nonPerturbedNormal;');
      }
    }
    f = f.replace('void main() {', `${FADE}void main() {
  { float sgH = sgHash( gl_FragCoord.xy ); if ( sgFadeSide < 0.5 ? sgH >= sgFade : sgH < sgFade ) discard; }`);
    f = f.replace('#include <opaque_fragment>', `outgoingLight += sgRim * pow( 1.0 - saturate( abs( dot( normal, normalize( vViewPosition ) ) ) ), 2.5 );
  #include <opaque_fragment>`);
    sh.fragmentShader = f;
  };
  m.customProgramCacheKey = () => (skin ? 'sgwdx-skin-2' : 'sgwdx-2');
  m.needsUpdate = true;
  return m;
}

// the body's vertices that may be drawn inset under clothes: all but those of the hands and the face (their main bone),
// which sit in front of clothes (a hand against a jacket) and are never covered. A per-vertex attribute, sginset (0 or
// 1), made once per kept body
const NO_INSET = /hand|finger|head|facial|^fb_|jaw|lip|eye|brow|lid|tongue|cheek|nose/i;
export function markInset(THREE, root) {
  let n = 0;
  root.traverse(o => {
    if (!o.isSkinnedMesh || !o.geometry || o.geometry.getAttribute('sginset')) return;
    const g = o.geometry, si = g.getAttribute('skinIndex'), sw = g.getAttribute('skinWeight'), pos = g.getAttribute('position');
    if (!si || !sw || !pos) return;
    const names = o.skeleton.bones.map(b => NO_INSET.test(b?.name || ''));
    const a = new Uint8Array(pos.count);
    for (let i = 0; i < pos.count; i++) {
      let best = 0, w = -1;
      for (let k = 0; k < 4; k++) { const x = sw.getComponent(i, k); if (x > w) { w = x; best = si.getComponent(i, k); } }
      a[i] = names[best] ? 0 : 255;
    }
    g.setAttribute('sginset', new THREE.BufferAttribute(a, 1, true));
    n++;
  });
  return n;
}

// every material of a copy patched with its piece's uniforms; hair materials (ShaderMaterial) get the piece's and the
// view's uniform objects (a material's copy has copies of its uniforms). base: the body (its skin is lit as skin);
// raycast and lod: strand hair's pointer test and level of detail (a copy keeps neither)
export function patchTree(THREE, root, U, {base = false, shared = null, raycast = null, lod = null} = {}) {
  root.traverse(o => {
    if (!o.material) return;
    if (raycast && o.userData?.sgHair && o.geometry?.userData?.sgLine) o.raycast = raycast;
    if (lod && o.userData?.sgHair && o.geometry?.userData?.sgLod) o.onBeforeRender = lod;
    for (const m of [].concat(o.material)) {
      if (m.isShaderMaterial && m.userData?.sgHair) {
        Object.assign(m.uniforms, {sgFade: U.sgFade, sgFadeSide: U.sgFadeSide, sgRim: U.sgRim}, shared || {});
      } else if (o.isMesh) patchMaterial(THREE, m, U, {skin: base && isSkin(m), base});
    }
  });
}

// normal maps of a file read as glTF maps: a pre-1.57 file's are DirectX (green down), turned over once per kept model
export function fixNormals(root, greenUp) {
  let n = 0;
  root.traverse(o => {
    for (const m of [].concat(o.material || [])) {
      if (!m?.normalMap || m.userData.sgNormalFixed) continue;
      m.userData.sgNormalFixed = true;
      if (!greenUp) { m.normalScale.y = -m.normalScale.y; n++; }
    }
  });
  return n;
}

// the body's skin meshes meet at the neck, wrists and ankles at duplicated vertices: each such vertex takes the mean of
// their normals, so the light runs over the seam. Answers how many vertices changed
export function weldSeams(THREE, root, {test = isSkin, tol = 1e-4} = {}) {
  const meshes = [];
  root.traverse(o => { if (o.isMesh && [].concat(o.material).some(test) && o.geometry?.getAttribute('normal')) meshes.push(o); });
  if (meshes.length < 2) return 0;
  const key = (x, y, z) => `${Math.round(x / tol)},${Math.round(y / tol)},${Math.round(z / tol)}`;
  const at = new Map(), v = new THREE.Vector3();
  meshes.forEach((o, mi) => {
    const p = o.geometry.getAttribute('position'), M = o.isSkinnedMesh ? o.bindMatrix : null;
    for (let i = 0; i < p.count; i++) {
      v.set(p.getX(i), p.getY(i), p.getZ(i));
      if (M) v.applyMatrix4(M);
      const k = key(v.x, v.y, v.z);
      let list = at.get(k);
      if (!list) at.set(k, list = []);
      list.push(mi, i);
    }
  });
  let changed = 0;
  const n = new THREE.Vector3(), sum = new THREE.Vector3();
  for (const list of at.values()) {
    if (list.length < 4) continue;
    let many = false;
    for (let j = 2; j < list.length; j += 2) if (list[j] !== list[0]) { many = true; break; }
    if (!many) continue;
    sum.set(0, 0, 0);
    for (let j = 0; j < list.length; j += 2) {
      const a = meshes[list[j]].geometry.getAttribute('normal'), i = list[j + 1];
      sum.add(n.set(a.getX(i), a.getY(i), a.getZ(i)).normalize());
    }
    if (sum.lengthSq() < 1e-8) continue;
    sum.normalize();
    for (let j = 0; j < list.length; j += 2) {
      const a = meshes[list[j]].geometry.getAttribute('normal');
      a.setXYZ(list[j + 1], sum.x, sum.y, sum.z);
      a.needsUpdate = true;
      changed++;
    }
  }
  return changed;
}

// the pictures of a model sent to the graphics card a few a frame (a big one alone), before the model is shown
export async function uploadTextures(renderer, root, slicer) {
  if (!renderer?.initTexture) return 0;
  const seen = new Set();
  root.traverse(o => { for (const m of [].concat(o.material || [])) for (const v of Object.values(m || {})) if (v?.isTexture && v.image) seen.add(v); });
  let n = 0;
  for (const t of seen) {
    const im = t.image, px = (im.naturalWidth || im.width || 0) * (im.naturalHeight || im.height || 0);
    if (px >= 1024 * 1024) await slicer.frame(); else await slicer.yield();
    try { renderer.initTexture(t); n++; } catch { /* drawn as it comes, then */ }
  }
  return n;
}
