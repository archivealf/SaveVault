"""Body sliders: combine Wardrobe controls with the 1.64 scale fallback."""
import shutil
import unittest
from pathlib import Path

import nodescript

ROOT = Path(__file__).resolve().parents[1]
CHECK = r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read = p => readFileSync(p, 'utf8');
const three = read('ui/vendor/three/build/three.module.min.js');
const source = read('ui/body-preview.js').replace("import * as THREE from 'three';", '')
  .replace(/^import .* from '\.\/.*';/gm, '');
const moduleUrl = code => 'data:text/javascript;base64,' + Buffer.from(code).toString('base64');
globalThis.THREE = await import(moduleUrl(three));
globalThis.bodyPose = (await import(moduleUrl(read('ui/body3d.js')))).bodyPose;
const {heelDrop, frameBody, bindControls, previewPose, controlName, poseDelta, blendPose} = await import(moduleUrl(source));
// A flat shoe or a missing sole should leave the foot alone.
assert.equal(heelDrop(-1.015, -1.006), 0);
assert.equal(heelDrop(Infinity, -1.006), 0);
assert.ok(Math.abs(heelDrop(-1.078, -1.006) - .064) < .0001);
const bone = (x, y) => ({getWorldPosition:p => p.set(x, y, 0)});
const bones = new Map([['SKEL_Head',bone(.02,.7)],['SKEL_Pelvis',bone(0,0)],
                       ['SKEL_L_Foot',bone(.15,-.9)],['SKEL_R_Foot',bone(-.15,-.9)]]);
const camera = {fov:35,aspect:1};
const view = new THREE.Vector3(0,0,1);
const framing = {base:{bones},frame(){},camera,view,
                 home:{target:new THREE.Vector3(.43,0,0),position:new THREE.Vector3()}};
frameBody(framing);
assert.ok(Math.abs(framing.home.target.x) < .01);
assert.ok(framing.home.position.z > 3);
const home = () => [new THREE.Vector3(5,0,0), new THREE.Quaternion(), new THREE.Vector3(1,1,1)];
const rest = new Map([['chest', home()], ['head', home()]]);
const endpoint = (x, scale = 1) => ({chest:{t:[x,0,0], s:[scale,1,1]}, head:{t:[10,0,0]}});
const delta = (x, scale) => poseDelta(rest, endpoint(2), endpoint(x, scale));
const controls = new Map([['gcbreasts+1',delta(4,2)], ['gcchestheight+1',delta(3)],
                          ['gcweightchest+1',delta(6)], ['gcweightchest-1',delta(-1)]]);
const mix = values => blendPose(rest, controls, values);
assert.deepEqual(mix({'Chest: volume':0}).bones, {});
const combo = mix({'Chest: volume':.5, 'Chest: height':1}).bones;
assert.deepEqual(Object.keys(combo), ['chest']);
assert.deepEqual(combo.chest.t, [7,0,0]);
assert.deepEqual(combo.chest.s, [1.5,1,1]);
assert.equal(mix({'Weight: chest':-1}).bones.chest.t[0], 2);
assert.equal(mix({'Chest: volume':-1}).bones.chest.s[0], .5);
assert.deepEqual(mix({'Chest: lift':1}).fallback, {'Chest: lift':1});
assert.equal(rest.get('chest')[0].x, 5);
const {sliders} = JSON.parse(read('engine/bodysliders.json'));
for (const {name} of sliders) assert(controlName(name), name);
assert.equal(controlName('Breasts: plastic'), 'gcplasticbreasts');
assert.equal(controlName('Breasts: spacing'), 'gcbreastspacing');
assert.equal(controlName('Belly: roundness'), 'gcbellyround');
assert.deepEqual(previewPose(rest, new Map(), {'Chest: volume':1}), bodyPose({'Chest: volume':1}));
const full = previewPose(rest, controls, {'Chest: volume':1, 'Weight: belly':1});
assert.deepEqual(full.bones.chest.s, [2,1,1]);
assert.deepEqual(full.bones.SKEL_Spine_Root, bodyPose({'Weight: belly':1}).bones.SKEL_Spine_Root);
assert.deepEqual(previewPose(rest, controls, {'Chest: volume':1}).bones, {chest:{t:[7,0,0],r:[0,0,0,1],s:[2,1,1]}});
assert.deepEqual(previewPose(rest, controls, {}), {bones:{}});
assert.throws(() => poseDelta(rest, endpoint(2), endpoint(Infinity)));

// Missing neutral translations come from the player, not the NPC.
// Player moves from 2 to 4, so a swapped rig starting at 5 must end at 7.
const [position, quaternion, scale] = home();
position.x = 2;
const viewer = {base:{rest}, open:async () => ({
  traverse:visit => visit({isBone:true, name:'chest', position, quaternion, scale})
})};
const player = {base:{web:{}}, poses:{neutral:'zero', 'gcbreasts+1':'plus'}};
globalThis.fetch = async url => ({ok:true, json:async () => ({bones:url === 'zero' ? {} : endpoint(4)})});
globalThis.requestAnimationFrame = queueMicrotask;
let released = false;
let ready;
const done = new Promise(resolve => { ready = resolve; });
const apply = bindControls(viewer, player, new AbortController().signal, ready, () => { released = true; });
await done;
assert.ok(released);
assert.equal(apply({'Chest: volume':1}).bones.chest.t[0], 7);

// Preview comparisons must never stage a swap or equip an outfit.
const app = read('ui/app.js');
const choices = app.slice(app.indexOf('const B3_REGIONS'), app.indexOf('function b3dFilter('));
const draft = {charLooks:{lucia:{preset:'vicki'}}};
const R = {characters:{lucia:{now:'own',shape:{vol:'saved'}}}, presets:{lucia:[{id:'vicki',name:'Vicki'}]},
           sliders:[{id:'vol',name:'Chest: volume',opts:[[.2,'saved']]}]};
const menus = {}, ph = {querySelector:key => menus[key] ||= {replaceChildren(){}}};
const B3 = {};
Function('B3','draft','R','ph','assert', `
  const S = {items:{copy:{charLooks:R}}}, slotOf = () => ({file:'copy'}), draftOf = () => draft;
  const T = x => x, whoName = T, clEdit = T, clNowOf = () => null, b3dLook = () => '';
  const OE = {data:{copy:true}}, oeChar = () => ({current:{kits:[{id:'tank'}]},slots:[{slot:1}]});
  const oeSlotLabel = () => ({t:{kits:[['dress']]}}), b3dSync = () => {}, b3dFilter = () => {};
  function Option() {}
  ${choices}
  const update = () => b3dChoices('lucia',ph);
  update();
  assert.equal(B3.selection.model,'vicki');
  assert.deepEqual(B3.saved,{'Chest: volume':.2});
  const select = (key, value) => {
    const el = ph.querySelector('[data-b3d-'+key+']');
    el.value = value;
    el.onchange();
  };
  select('model','own');
  select('fit','current');
  assert.deepEqual(B3.selection.ids,['tank']);
  select('fit','slot-1');
  assert.deepEqual(B3.selection.ids,['dress']);
  assert.deepEqual(draft,{charLooks:{lucia:{preset:'vicki'}}});
  draft.charLooks.lucia = {restore:true};
  update();
  assert.equal(B3.selection.model,'own');
  assert.equal(B3.choice.fit,'');
`)(B3,draft,R,ph,assert);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Preview(unittest.TestCase):
    def test_shape(self):
        result = nodescript.run(['node', '--input-type=module', '-e', CHECK], cwd=ROOT,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr[-1200:])


class Guards(unittest.TestCase):
    def test_b3dfilter_guards_a_collapsed_slider_list(self):
        # the slider list (.cl-sl-list) is only rendered when the sliders section is open; the 3D preview button shows
        # regardless, so b3dFilter must not dereference a null .cl-sl-list (would throw inside the render).
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        body = app[app.index('function b3dFilter('):app.index('function b3dFilter(') + 900]
        self.assertNotIn(".querySelector('.cl-sl-list').children", body)
        self.assertIn("grid.querySelector('.cl-sl-list')", body)   # still looked up, but guarded
        self.assertIn('if (list)', body)
