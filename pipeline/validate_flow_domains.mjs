import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const domains=JSON.parse(await readFile(path.join(root,'src/flow-domains.json'),'utf8'));
for(const [file,expected] of Object.entries(domains.sourceHashes)){
 const actual=createHash('sha256').update(await readFile(path.join(root,file))).digest('hex');
 if(actual!==expected)throw Error(`Flow display permissions are stale for ${file}. Rebuild with pipeline/build_flow_domains.py in Blender.`);
}
const m=JSON.parse(await readFile(path.join(root,'public/assets/heart.asset.json'),'utf8'));
const names=new Set(m.structures.flatMap(s=>s.nodes));
if(m.flowPaths.length!==Object.keys(domains.paths).length)throw Error('Flow permission route count differs');
for(const f of m.flowPaths){
 const d=domains.paths[f.id];if(!d||d.edgeMasks.length!==f.points.length-1||d.nodes.some(n=>!names.has(n)))throw Error(`Invalid flow permission table: ${f.id}`);
 for(const mask of d.edgeMasks)if(!Number.isInteger(mask)||mask<0||mask>=2**d.nodes.length)throw Error(`Invalid node mask: ${f.id}`);
 for(const s of f.lumenSegments)for(let i=s.fromIndex;i<s.toIndex;i++)if(!d.edgeMasks[i])throw Error(`Missing vascular permission: ${f.id}/${i}`);
}
console.log('Flow display permissions match the source model and route manifest.');
