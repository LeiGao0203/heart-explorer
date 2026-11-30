import {readFile, readdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const manifest=JSON.parse(await readFile(path.join(root,'public/assets/heart.asset.json'),'utf8'));
if(manifest.structures.length!==45||manifest.structures.some(s=>s.geometryRole==='fiber_tracts')||manifest.myocardialFibers)throw Error('The product must contain only the 45 retained anatomy structures.');
for(const key of ['fiberArchitecture','independentImaging','stressSimulation'])if(manifest.productScope?.[key]!==false)throw Error('Unexpected product capability: '+key);
for(const [folder,allowed] of [['public',['ATTRIBUTION.md','assets','heart.svg','licenses']],['public/assets',['anatomy-references.json','heart.asset.json','heart.glb','heart.validation.json']]]){
  for(const entry of await readdir(path.join(root,folder)))if(!allowed.includes(entry)&&entry!=='.DS_Store')throw Error('Unreviewed public resource: '+folder+'/'+entry);
}
console.log('Product scope: 45 anatomy structures, baked teaching animation and illustrative flow.');
