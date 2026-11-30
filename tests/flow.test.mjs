import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {FlowRoute,flowKinematics,arrowFraction,flowSegments,flowConnected} from '../src/flow.js';
import {cycleState} from '../src/cycle.js';
import {HeartViewer} from '../src/viewer.js';

test('forward flow stops across closed valves throughout the cycle',()=>{
 for(let i=0;i<10000;i++){
  const p=i/10000,c=cycleState(p),a=flowKinematics('av',p),s=flowKinematics('semilunar',p);
  if(a.strength>0)assert.equal(c.av,1);
  if(s.strength>0)assert.equal(c.semilunar,1);
  assert.ok(!(a.strength>0&&s.strength>0));
 }
 for(const [a,b] of [[.13,.20],[.47,.55]])for(const profile of ['av','semilunar'])assert.equal(flowKinematics(profile,a+1e-8).progress,flowKinematics(profile,b-1e-8).progress);
});
test('all profiles move forward and downstream flow persists between ejections',()=>{
 for(const profile of ['av','semilunar','arterial','venous']){
  let previous=-1;
  for(let i=0;i<10000;i++){const k=flowKinematics(profile,i/10000);assert.ok(k.progress>=previous);assert.ok(k.strength>=0&&k.strength<=1);previous=k.progress}
 }
 for(const p of [.16,.51,.75]){assert.equal(flowKinematics('semilunar',p).strength,0);assert.ok(flowKinematics('arterial',p).strength>0);assert.ok(flowKinematics('venous',p).strength>0)}
});
test('scrubbing reproduces arrow positions independently of play history; looping preserves the marker set',()=>{
 const snapshot=p=>['av','semilunar','arterial','venous'].map(profile=>Array.from({length:7},(_,i)=>arrowFraction(flowKinematics(profile,p).progress,i,7)));
 const expected=snapshot(.65);[.01,.31,.78,.2,.99,.12].forEach(snapshot);assert.deepEqual(snapshot(.65),expected);
 for(const profile of ['av','semilunar','arterial','venous']){
  const at=p=>Array.from({length:7},(_,i)=>arrowFraction(flowKinematics(profile,p).progress,i,7)).sort((a,b)=>a-b);
  assert.ok(at(0).every(x=>at(1-1e-10).some(y=>Math.min(Math.abs(x-y),1-Math.abs(x-y))<1e-7)));
 }
});
test('route interpolation uses actual segment lengths and stays on the deformed polyline',()=>{
 const r=new FlowRoute([[0,0,0],[1,0,0],[1,3,0]],{shift:[[0,0,1],[0,0,1],[0,0,1]]});const p=new THREE.Vector3(),d=new THREE.Vector3();r.update({shift:.7});r.sample(.5,p,d);assert.deepEqual(p.toArray(),[1,1,.7]);assert.deepEqual(d.toArray(),[0,1,0]);r.update({});r.sample(.25,p,d);assert.deepEqual(p.toArray(),[1,0,0]);
 for(let t=0;t<=1;t+=.001){r.sample(t,p,d);assert.ok(p.y===0||p.x===1)}
});
test('semilunar segments split after the valve; arterial branches have no fictitious valve gate',()=>{
 const f={points:Array(20),gate:'semilunar',viaStructures:['aortic'],lumenSegments:[{fromIndex:8}]};assert.deepEqual(flowSegments(f),[{fromIndex:0,toIndex:8,profile:'semilunar'},{fromIndex:8,toIndex:19,profile:'arterial'}]);assert.equal(flowSegments({...f,viaStructures:[],flowProfile:'arterial'})[0].profile,'arterial');
});
test('hidden vessel parts and missing endpoints suppress orphan flow paths',()=>{
 const structures=new Map([['vein',{meshes:[{name:'vein_0',visible:true},{name:'vein_1',visible:true}]}],['atrium',{meshes:[{name:'atrium',visible:true}]}]]);
 const f={fromStructure:'vein',toStructure:'atrium',lumenSegments:[{nodes:['vein_0']}]};assert.equal(flowConnected(f,structures),true);structures.get('vein').meshes[0].visible=false;assert.equal(flowConnected(f,structures),false);structures.get('vein').meshes[0].visible=true;structures.get('vein').offset=new THREE.Vector3(.01,0,0);assert.equal(flowConnected(f,structures),false);structures.get('vein').offset.set(0,0,0);assert.equal(flowConnected(f,structures),true);structures.get('atrium').meshes[0].visible=false;assert.equal(flowConnected(f,structures),false);
});
test('actual renderer buffers reproduce paused phases and place cones on their direction guides',()=>{
 const viewer=Object.create(HeartViewer.prototype);viewer.root=new THREE.Group();viewer.flowPaths=[];viewer.manifest={flowPaths:[{id:'test',oxygenation:'deoxygenated',gate:'venous',points:[[0,0,0],[.01,0,0],[.01,.03,0]],motionChannels:{atrial_systole:[[0,0,.001],[0,0,.001],[0,0,.001]]}}]};viewer.buildFlows();const f=viewer.flowPaths[0];viewer.updateFlow(f,cycleState(.65));const first=Array.from(f.arrows.instanceMatrix.array),line=Array.from(f.line.geometry.attributes.position.array);viewer.updateFlow(f,cycleState(.31));viewer.updateFlow(f,cycleState(.65));assert.deepEqual(Array.from(f.arrows.instanceMatrix.array),first);assert.deepEqual(Array.from(f.line.geometry.attributes.position.array),line);assert.ok(first.every(Number.isFinite));
 const matrix=new THREE.Matrix4(),p=new THREE.Vector3(),d=new THREE.Vector3(),forward=new THREE.Vector3(),center=new THREE.Vector3();const k=flowKinematics(f.profile,.65);
 for(let i=0;i<f.count;i++){f.arrows.getMatrixAt(i,matrix);center.setFromMatrixPosition(matrix);f.route.sample(arrowFraction(k.progress,i,f.count),p,d);assert.ok(center.distanceTo(p)<1e-8);forward.set(0,0,1).transformDirection(matrix);assert.ok(forward.dot(d)>.99999)}
});
