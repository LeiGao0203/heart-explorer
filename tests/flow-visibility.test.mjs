import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {readFileSync} from 'node:fs';
import {visibleCoverage,markerCoverageScale,applyLineCoverage} from '../src/flow-visibility.js';
import {HeartViewer} from '../src/viewer.js';
import {HeartViewer as PreviousViewer} from '../qa/baseline-v1.22/src/viewer.js';
import {cycleState} from '../src/cycle.js';
const manifest=JSON.parse(readFileSync(new URL('../public/assets/heart.asset.json',import.meta.url)));
const domains=JSON.parse(readFileSync(new URL('../src/flow-domains.json',import.meta.url)));
function scene(){
 const v=Object.create(HeartViewer.prototype);v.root=new THREE.Group();v.flowPaths=[];v.manifest=manifest;v.structures=new Map(manifest.structures.map(s=>[s.id,{...s,offset:new THREE.Vector3(),meshes:s.nodes.map(name=>{const m=new THREE.Mesh();m.name=name;m.userData.structureId=s.id;return m})}]));v.meshes=[...v.structures.values()].flatMap(s=>s.meshes);v.buildFlows();return v;
}
function coverage(v){for(const f of v.flowPaths){f.coverage=visibleCoverage(f,f.domain,v.structures,v.flowMeshIndex,f.coverage);applyLineCoverage(f)}}
function isolate(v,names){for(const m of v.meshes)m.visible=names.includes(m.name);coverage(v)}
function visibleEdges(v){return v.flowPaths.reduce((n,f)=>n+f.coverage.ranges.reduce((sum,[a,b])=>sum+b-a,0),0)}

test('isolated caval and pulmonary veins retain only their own vascular intervals',()=>{
 for(const node of ['heart.svc__0','heart.ivc__0','heart.pv_right__0','heart.pv_right__1','heart.pv_left__0','heart.pv_left__1']){
  const v=scene();isolate(v,[node]);assert.ok(visibleEdges(v)>0,node);
  for(const f of v.flowPaths)for(const [a,b] of f.coverage.ranges)for(let i=a;i<b;i++){
   const mask=f.domain.edgeMasks[f.sourceStartIndex+i];assert.ok(mask>0,'No detached atrial tail');const names=f.domain.nodes.filter((n,j)=>mask&(1<<j));assert.deepEqual(names,[node]);
  }
 }
});
test('local pulmonary arteries show their own route without the other lung or ventricle',()=>{
 for(const node of ['heart.lpa__0','heart.rpa__0']){const v=scene();isolate(v,[node]);assert.ok(visibleEdges(v)>0,node);for(const f of v.flowPaths)if(f.profile==='semilunar')assert.deepEqual(f.coverage.ranges,[])}
});
test('hiding an unrelated arch branch preserves the other locally supported intervals',()=>{
 const v=scene();coverage(v);for(const m of v.meshes)if(m.name==='heart.aorta__2')m.visible=false;coverage(v);
 assert.ok(v.flowPaths.filter(f=>f.id==='lv_aorta'&&f.profile==='arterial').some(f=>f.coverage.ranges.length));
});
test('unsupported coronary selections are empty and do not acquire invented guides',()=>{
 const v=scene();isolate(v,['heart.coronary_l__1']);assert.equal(visibleEdges(v),0);
});
test('coverage refreshes at a paused phase; restoration recovers the exact original buffers',()=>{
 const v=scene(),c=cycleState(.65);coverage(v);for(const f of v.flowPaths)v.updateFlow(f,c);
 const originals=v.flowPaths.map(f=>Array.from(f.arrows.instanceMatrix.array));isolate(v,['heart.svc__0']);for(const f of v.flowPaths)v.updateFlow(f,c);
 assert.ok(v.flowPaths.some((f,i)=>JSON.stringify(Array.from(f.arrows.instanceMatrix.array))!==JSON.stringify(originals[i])));
 for(const m of v.meshes)m.visible=true;coverage(v);v.flowPaths.forEach((f,i)=>{v.updateFlow(f,c);assert.deepEqual(Array.from(f.arrows.instanceMatrix.array),originals[i]);assert.equal(f.line.geometry.drawRange.count,f.fullIndices.length)});
});
test('full-heart lines, markers and pulse strengths remain identical to v1.22 at every checked phase',()=>{
 const v=scene();coverage(v);const old=Object.create(PreviousViewer.prototype);old.root=new THREE.Group();old.flowPaths=[];old.manifest=manifest;old.buildFlows();assert.equal(old.flowPaths.length,v.flowPaths.length);
 for(const phase of domains.cycleStates){const c=cycleState(phase);v.flowPaths.forEach((f,i)=>{const p=old.flowPaths[i];v.updateFlow(f,c);old.updateFlow(p,c);assert.deepEqual(f.line.geometry.attributes.position.array,p.line.geometry.attributes.position.array);assert.deepEqual(f.arrows.instanceMatrix.array,p.arrows.instanceMatrix.array);assert.equal(f.arrows.material.opacity,p.arrows.material.opacity);assert.equal(f.arrows.visible,p.arrows.visible)})}
});
test('geometry draws exactly the authorized edge triangles and masks arrow centres elsewhere',()=>{
 const v=scene();isolate(v,['heart.lpa__0']);for(const f of v.flowPaths){v.updateFlow(f,cycleState(.34));const expected=f.coverage.ranges.flatMap(([a,b])=>Array.from(f.fullIndices.subarray(a*30,b*30)));assert.deepEqual(Array.from(f.line.geometry.index.array.slice(0,f.line.geometry.drawRange.count)),expected);for(let j=0;j<100;j++){const t=j/100,scale=markerCoverageScale(f.route,f.coverage.ranges,t);assert.ok(scale>=0&&scale<=1);if(scale>0)assert.ok(f.coverage.ranges.some(([a,b])=>t*f.route.length>f.route.lengths[a]&&t*f.route.length<f.route.lengths[b]))}}
});
test('displaced vessels are not granted local flow until reassembled',()=>{
 const v=scene();isolate(v,['heart.svc__0']);assert.ok(visibleEdges(v)>0);v.structures.get('heart.svc').offset.set(.01,0,0);coverage(v);assert.equal(visibleEdges(v),0);v.structures.get('heart.svc').offset.set(0,0,0);coverage(v);assert.ok(visibleEdges(v)>0);
});
