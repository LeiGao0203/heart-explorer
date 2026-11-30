import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,existsSync} from 'node:fs';
import {channelWeights,cycleState} from '../src/cycle.js';
const read=file=>readFileSync(new URL('../'+file,import.meta.url));
const manifest=JSON.parse(read('public/assets/heart.asset.json'));
const raw=read('public/assets/heart.glb');
const gltf=JSON.parse(raw.subarray(20,20+raw.readUInt32LE(12)).toString());

test('atlas metadata and actual mesh inventory contain only retained anatomy',()=>{
  assert.equal(manifest.structures.length,45);
  assert.equal(gltf.nodes.filter(n=>n.mesh!==undefined).length,67);
  assert.equal(manifest.myocardialFibers,undefined);
  const names=manifest.structures.flatMap(s=>s.nodes).sort();
  assert.deepEqual(gltf.nodes.filter(n=>n.mesh!==undefined).map(n=>n.name).sort(),names);
  assert.ok(names.every(name=>!name.includes('fibers_')));
  for(const capability of ['fiberArchitecture','independentImaging','stressSimulation'])assert.equal(manifest.productScope[capability],false);
});
test('baked chamber, valve, label and flow motion survives all cycle phases',()=>{
  for(const id of ['heart.la','heart.ra','heart.lv','heart.rv','heart.mitral','heart.tricuspid','heart.aortic_valve','heart.pulmonary_valve']){
    const s=manifest.structures.find(s=>s.id===id);
    assert.ok(s);
    for(const name of s.nodes){
      const node=gltf.nodes.find(n=>n.name===name),mesh=gltf.meshes[node.mesh];
      const channels=mesh.extras.targetNames;
      assert.ok(channels.includes(s.valveType?'valve_open':s.motion+'_systole'));
      assert.equal(mesh.primitives[0].targets.length,channels.length);
    }
    assert.ok(s.anchorMotionChannels);
  }
  for(let i=0;i<=100;i++){
    const weights=channelWeights(cycleState(i/100));
    for(const f of manifest.flowPaths)for(const [channel,deltas] of Object.entries(f.motionChannels)){
      assert.ok(Number.isFinite(weights[channel]));assert.equal(deltas.length,f.points.length);
    }
  }
});
test('retired pages and data cannot be included by the product build',()=>{
  for(const file of ['ct.html','mechanics.html','src/ct','src/mechanics','src/reference','public/ct','public/mechanics','public/assets/hipct','public/assets/baseline'])assert.equal(existsSync(new URL('../'+file,import.meta.url)),false,file);
  assert.ok(!read('vite.config.js').toString().includes("ct:'"));
  const scripts=JSON.parse(read('package.json')).scripts;
  assert.ok(Object.keys(scripts).every(key=>! /^(ct|mechanics|reference):/.test(key)));
});
