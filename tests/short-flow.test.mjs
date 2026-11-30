import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {readFileSync} from 'node:fs';
import {HeartViewer} from '../src/viewer.js';
import {visibleCoverage} from '../src/flow-visibility.js';
import {cycleState} from '../src/cycle.js';
const manifest=JSON.parse(readFileSync(new URL('../public/assets/heart.asset.json',import.meta.url)));
function isolated(node){
 const v=Object.create(HeartViewer.prototype);v.root=new THREE.Group();v.flowPaths=[];v.manifest=manifest;
 v.structures=new Map(manifest.structures.map(s=>[s.id,{...s,offset:new THREE.Vector3(),meshes:s.nodes.map(name=>{const m=new THREE.Mesh();m.name=name;m.visible=name===node;m.userData.structureId=s.id;return m})}]));
 v.meshes=[...v.structures.values()].flatMap(s=>s.meshes);v.buildFlows();for(const f of v.flowPaths)f.coverage=visibleCoverage(f,f.domain,v.structures,v.flowMeshIndex);return v;
}
test('short isolated pulmonary veins retain a readable forward cue at 1000 phases',()=>{
 const matrix=new THREE.Matrix4(),scale=new THREE.Vector3(),position=new THREE.Vector3(),nearest=new THREE.Vector3(),forward=new THREE.Vector3(),tangent=new THREE.Vector3(),segment=new THREE.Line3();
 for(const node of ['heart.pv_right__1','heart.pv_left__0','heart.pv_left__1']){
  const v=isolated(node),f=v.flowPaths.find(f=>f.coverage.localSpan);assert.ok(f,node);
  const [a,b]=f.coverage.localSpan;
  for(let p=0;p<1000;p++){
   v.updateFlow(f,cycleState(p/1000));let readable=0;
   for(let i=0;i<f.count;i++){
    f.arrows.getMatrixAt(i,matrix);scale.setFromMatrixScale(matrix);assert.ok(scale.x<=1.000001);if(scale.x>.35)readable++;if(scale.x<1e-7)continue;
    assert.ok(i<2,'Only two local cues');position.setFromMatrixPosition(matrix);let best=Infinity;
    for(let j=a;j<b;j++){segment.set(f.route.points[j],f.route.points[j+1]);segment.closestPointToPoint(position,true,nearest);const d=nearest.distanceTo(position);if(d<best){best=d;tangent.subVectors(segment.end,segment.start).normalize()}}
    assert.ok(best<1e-7,'Actual centre stays on the permitted polyline');forward.set(0,0,1).transformDirection(matrix);assert.ok(forward.dot(tangent)>.99999,'Forward, not reversed');
   }
   assert.ok(readable>0,`${node} phase ${p}`);
  }
 }
});
test('short-span cues replay paused states and taper away at the route loop',()=>{
 const v=isolated('heart.pv_right__1'),f=v.flowPaths.find(f=>f.coverage.localSpan);v.updateFlow(f,cycleState(.335));const paused=Array.from(f.arrows.instanceMatrix.array);
 for(const phase of [.99,.16,.4,.0,.7])v.updateFlow(f,cycleState(phase));v.updateFlow(f,cycleState(.335));assert.deepEqual(Array.from(f.arrows.instanceMatrix.array),paused);
 const matrix=new THREE.Matrix4(),scale=new THREE.Vector3();
 for(const phase of [0,1-1e-9]){v.updateFlow(f,cycleState(phase));f.arrows.getMatrixAt(0,matrix);scale.setFromMatrixScale(matrix);assert.ok(scale.x<1e-7,'Wrapping cue disappears');f.arrows.getMatrixAt(1,matrix);scale.setFromMatrixScale(matrix);assert.ok(scale.x>.35,'Other cue remains legible')}
});
test('full routes, long vascular intervals and valve connectors keep the original marker layout',()=>{
 for(const node of ['heart.aorta__0','heart.rpa__0','heart.svc__0']){const v=isolated(node);assert.ok(v.flowPaths.every(f=>!f.coverage.localSpan),node)}
 const v=isolated('heart.pv_right__1');for(const m of v.meshes)m.visible=true;
 for(const f of v.flowPaths){f.coverage=visibleCoverage(f,f.domain,v.structures,v.flowMeshIndex);assert.equal(f.coverage.localSpan,null)}
});
