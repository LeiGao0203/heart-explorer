import * as THREE from 'three';

const clamp = x => Math.max(0,Math.min(1,x));
const smooth = (a,b,p) => {const t=clamp((p-a)/(b-a));return t*t*(3-2*t)};
const pulse = (a,b,p) => {const t=clamp((p-a)/(b-a));return 4*t*(1-t)};
// Authored forward-flow cues. Progress is the integral of a positive profile,
// not a velocity measurement or a conserved particle simulation.
export function flowKinematics(profile,phase) {
  const p=((phase%1)+1)%1;
  if(profile==='av')return {progress:.3*smooth(0,.115,p)+.7*smooth(.575,.93,p),strength:Math.max(pulse(0,.115,p),pulse(.575,.93,p))};
  if(profile==='semilunar')return {progress:smooth(.225,.445,p),strength:pulse(.225,.445,p)};
  if(profile==='arterial')return {progress:.25*p+.75*smooth(.225,.55,p),strength:.3+.7*pulse(.225,.55,p)};
  return {progress:p+.15*Math.sin(4*Math.PI*p)/(4*Math.PI),strength:.7+.2*Math.cos(4*Math.PI*p)};
}
export function arrowFraction(progress,index,count) {return ((progress*4+index)/count)%1}

// Linear interpolation is intentional: it cannot overshoot the audited route.
// Reuse all vectors and buffers when deforming and sampling a moving route.
export class FlowRoute {
  constructor(points,motionChannels={}) {
    this.base=points.map(p=>new THREE.Vector3(...p));this.points=this.base.map(p=>p.clone());
    this.channels=Object.entries(motionChannels).map(([name,d])=>[name,d.map(p=>new THREE.Vector3(...p))]);
    this.lengths=new Float64Array(points.length);this.update({});
  }
  update(weights) {
    let length=0;
    this.points.forEach((p,i)=>{p.copy(this.base[i]);for(const [name,d] of this.channels)p.addScaledVector(d[i],weights[name]??0);if(i)length+=p.distanceTo(this.points[i-1]);this.lengths[i]=length});
    this.length=length;
  }
  sample(t,position,tangent) {
    const d=clamp(t)*this.length;let lo=1,hi=this.points.length-1;
    while(lo<hi){const mid=(lo+hi)>>1;if(this.lengths[mid]<d)lo=mid+1;else hi=mid}
    const span=this.lengths[lo]-this.lengths[lo-1];position.lerpVectors(this.points[lo-1],this.points[lo],span?(d-this.lengths[lo-1])/span:0);
    tangent.subVectors(this.points[lo],this.points[lo-1]).normalize();
  }
}
export function flowSegments(flow) {
  const vascular=flow.lumenSegments?.[0];
  // Stop only the transvalvular segment when an outflow valve closes. Arterial
  // compliance supports downstream flow; these cues are qualitative only.
  if(flow.gate==='semilunar'&&flow.viaStructures?.length&&vascular?.fromIndex>0)return [
    {fromIndex:0,toIndex:vascular.fromIndex,profile:'semilunar'},
    {fromIndex:vascular.fromIndex,toIndex:flow.points.length-1,profile:'arterial'}
  ];
  return [{fromIndex:0,toIndex:flow.points.length-1,profile:flow.flowProfile||flow.gate}];
}
export function flowConnected(flow,structures) {
  return [flow.fromStructure,...(flow.viaStructures||[]),flow.toStructure].every(id=>structures.get(id)?.meshes.some(m=>m.visible)&&!(structures.get(id).offset?.lengthSq()>1e-10))
    && (flow.lumenSegments||[]).every(s=>s.nodes.every(n=>[...structures.values()].some(v=>v.meshes.some(m=>m.name===n&&m.visible))));
}
