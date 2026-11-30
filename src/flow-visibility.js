// Display permissions are derived from the source lumens, not screen-space bounds.
// A nonzero edge mask names the vessel meshes needed to contain that arrow.
export function visibleCoverage(flow,domain,structures,meshIndex,previous) {
  const nodes=domain?.nodes||[];
  const settled=s=>s&&!(s.offset?.lengthSq()>1e-10);
  const readyNode=name=>{const mesh=meshIndex.get(name);return mesh?.visible&&settled(structures.get(mesh.userData.structureId))};
  let visibleMask=0;nodes.forEach((name,i)=>{if(readyNode(name))visibleMask|=1<<i});
  const chain=[flow.fromStructure,...(flow.viaStructures||[]),flow.toStructure];
  let connected=chain.every(id=>{const s=structures.get(id);return settled(s)&&s.meshes.some(m=>m.visible)});
  // A connector needs its own source vessel at the junction, never an unrelated
  // arch or pulmonary branch. This also distinguishes the two veins in a group.
  for(const segment of flow.lumenSegments||[]){
    const edge=segment.fromIndex===0?segment.toIndex-1:segment.fromIndex;
    const mask=domain?.edgeMasks[edge]||0;
    if((visibleMask&mask)!==mask)connected=false;
  }
  const signature=visibleMask+(connected?2**nodes.length:0);
  if(previous?.signature===signature)return previous;
  const start=flow.sourceStartIndex||0,n=flow.route.points.length-1,ranges=[];let from=null;
  for(let i=0;i<n;i++){
    const mask=domain?.edgeMasks[start+i]||0;
    const visible=mask?(visibleMask&mask)===mask:connected;
    if(visible&&from===null)from=i;
    if(from!==null&&(!visible||i===n-1)){ranges.push([from,visible&&i===n-1?i+1:i]);from=null}
  }
  const complete=ranges.length===1&&ranges[0][0]===0&&ranges[0][1]===n;
  let localSpan=null;
  // A short isolated vascular interval otherwise spends most of its cycle
  // between the widely spaced markers on the original, longer route.
  // Choose from the resting length so deformation cannot toggle layouts.
  if(!complete&&ranges.length===1&&['arterial','venous'].includes(flow.profile)){
    const [a,b]=ranges[0];let length=0,vascular=true;
    for(let i=a;i<b;i++){length+=flow.route.base[i].distanceTo(flow.route.base[i+1]);vascular&&=!!domain?.edgeMasks[start+i]}
    if(vascular&&length>0&&length<=.012)localSpan=[a,b];
  }
  return {signature,ranges,complete,localSpan};
}
export function markerCoverageScale(route,ranges,fraction) {
  if(ranges.length===1&&ranges[0][0]===0&&ranges[0][1]===route.points.length-1)return Math.min(1,fraction*route.length/.002,(1-fraction)*route.length/.002);
  const distance=fraction*route.length;
  for(const [from,to] of ranges){const a=route.lengths[from],b=route.lengths[to];if(distance>=a&&distance<=b)return Math.max(0,Math.min(1,(distance-a)/.002,(b-distance)/.002))}
  return 0;
}
export function applyLineCoverage(flow) {
  let length=0;const buffer=flow.line.geometry.index;
  for(const [from,to] of flow.coverage.ranges){const part=flow.fullIndices.subarray(from*30,to*30);buffer.array.set(part,length);length+=part.length}
  flow.line.geometry.setDrawRange(0,length);buffer.needsUpdate=true;
}
