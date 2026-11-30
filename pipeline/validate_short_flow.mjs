// Readable means an instance scale > .35 for this display check, not a clinical
// velocity threshold or proof of visibility from every camera orientation.
import * as T from 'three';
import {readFileSync,writeFileSync} from 'node:fs';
import {HeartViewer} from '../src/viewer.js';
import {visibleCoverage} from '../src/flow-visibility.js';
import {cycleState} from '../src/cycle.js';
const manifest=JSON.parse(readFileSync('public/assets/heart.asset.json'));
const baseline=JSON.parse(readFileSync('qa/baseline-v1.23/local-arrow-baseline-v1.23.json'));
const v=Object.create(HeartViewer.prototype);v.root=new T.Group();v.flowPaths=[];v.manifest=manifest;
v.structures=new Map(manifest.structures.map(s=>[s.id,{...s,offset:new T.Vector3(),meshes:s.nodes.map(name=>{const m=new T.Mesh();m.name=name;m.userData.structureId=s.id;return m})}]));
v.meshes=[...v.structures.values()].flatMap(s=>s.meshes);v.buildFlows();
const matrix=new T.Matrix4(),scale=new T.Vector3(),results=[];
for(const node of [...new Set(v.flowPaths.flatMap(f=>f.domain?.nodes||[]))]){
 for(const mesh of v.meshes)mesh.visible=mesh.name===node;
 for(const f of v.flowPaths)f.coverage=visibleCoverage(f,f.domain,v.structures,v.flowMeshIndex);
 if(!v.flowPaths.some(f=>f.coverage.ranges.length))continue;
 let blank=0,min=Infinity,max=0;
 for(let j=0;j<1000;j++){
  let count=0;
  for(const f of v.flowPaths){
   if(!f.coverage.ranges.length)continue;v.updateFlow(f,cycleState(j/1000));if(!f.arrows.visible)continue;
   for(let i=0;i<f.count;i++){f.arrows.getMatrixAt(i,matrix);scale.setFromMatrixScale(matrix);if(scale.x>.35)count++}
  }
  if(count===0)blank++;min=Math.min(min,count);max=Math.max(max,count);
 }
 results.push({node,frames:1000,framesWithoutReadableArrow:blank,baselineFramesWithoutReadableArrow:baseline.find(x=>x.node===node)?.framesWithoutReadableArrow,min,max});
}
const report={passed:results.every(r=>r.framesWithoutReadableArrow===0),viewerVersion:'1.24',assetVersion:manifest.assetVersion,scaleThreshold:.35,configurations:results.length,frames:1000*results.length,results,scope:'Rendered instance size at 1000 discrete phases per isolated source vessel with an existing flow guide. Camera occlusion and clinical flow are outside this numerical check.'};
writeFileSync('qa/short-flow-validation-v1.24.json',JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));if(!report.passed)throw Error('An isolated vessel lacks a readable directional cue');
