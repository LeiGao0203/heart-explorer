import './validate_scope.mjs';
import './validate_flow_domains.mjs';
// Bundle the very same runtime and validated asset into an offline, double-click HTML.
import {build} from 'esbuild';
import {readFile,mkdir,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const result=await build({entryPoints:[path.join(root,'src/main.js')],bundle:true,format:'esm',target:'es2022',minify:true,write:false,outdir:path.join(root,'releases'),legalComments:'inline'});
const js=result.outputFiles.find(f=>f.path.endsWith('.js')).text;
const css=result.outputFiles.find(f=>f.path.endsWith('.css')).text;
const manifest=await readFile(path.join(root,'public/assets/heart.asset.json'),'utf8');
const glb=(await readFile(path.join(root,'public/assets/heart.glb'))).toString('base64');
const safe=text=>text.replace(/<\/script/gi,'<\\/script');
const html=`<!doctype html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="基于成人心脏图谱的交互工具，探索解剖结构、心动周期与血流方向。"><title>心脏探索 · 解剖图谱</title><style>${css}</style></head><body><div id="app"></div><script type="application/json" id="medical-asset-manifest">${safe(manifest)}</script><script type="application/octet-stream" id="medical-asset-glb">${glb}</script><script type="module">${safe(js)}</script></body></html>`;
await mkdir(path.join(root,'releases'),{recursive:true});
await writeFile(path.join(root,'releases/Heart-Explorer.html'),html);
console.log(`Offline Heart-Explorer.html: ${(Buffer.byteLength(html)/1e6).toFixed(2)} MB; no external runtime requests.`);
