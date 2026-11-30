// Local-only preview with a detached lifetime and an exact asset identity check.
import {spawn} from 'node:child_process';
import {open,readFile,mkdir,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import http from 'node:http';
import {createHash} from 'node:crypto';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const base='http://127.0.0.1:4173';
const manifestPath=path.join(root,'dist/assets/heart.asset.json');
const expected=await readFile(manifestPath);
const sha=b=>createHash('sha256').update(b).digest('hex');
function get(route){return new Promise((resolve,reject)=>{
 const req=http.get(base+route,{timeout:4000},res=>{const parts=[];res.on('data',x=>parts.push(x));res.on('end',()=>res.statusCode===200?resolve({body:Buffer.concat(parts),type:res.headers['content-type']}):reject(Error(`HTTP ${res.statusCode}: ${route}`)));});
 req.on('timeout',()=>req.destroy(Error('Local server timeout')));req.on('error',reject);
});}
async function verify(){
 const m=await get('/assets/heart.asset.json');
 if(!m.type?.includes('json'))throw Error('Asset manifest MIME type is incorrect');
 if(sha(m.body)!==sha(expected))throw Error('Port 4173 serves a different manifest. No existing process was stopped.');
 const manifest=JSON.parse(m.body);const index=await get('/');
 if(!index.type?.includes('text/html')||!index.body.toString().includes('<div id="app"></div>'))throw Error('Invalid application document');
 const js=index.body.toString().match(/<script[^>]+src="([^"]+)"/);if(!js)throw Error('Missing runtime script');
 const runtime=await get(js[1]);if(!runtime.type?.includes('javascript'))throw Error('Runtime MIME type is incorrect');
 const runtimeDisk=await readFile(path.join(root,'dist',js[1]));if(sha(runtime.body)!==sha(runtimeDisk))throw Error('Served runtime differs from the production build');
 const glb=await get('/assets/'+manifest.asset);const disk=await readFile(path.join(root,'dist/assets',manifest.asset));
 if(sha(glb.body)!==sha(disk))throw Error('Served model differs from the production asset');
 return {url:base,assetVersion:manifest.assetVersion,structures:manifest.structures.length,modelBytes:glb.body.length,modelSha256:sha(glb.body),manifestSha256:sha(m.body),runtime:js[1],runtimeSha256:sha(runtime.body),checkedAt:new Date().toISOString(),passed:true};
}
try{const result=await verify();await mkdir(path.join(root,'qa'),{recursive:true});await writeFile(path.join(root,'qa/site-status.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result,null,2));process.exit(0);}catch(error){
 if(process.argv[2]==='status'){console.error(error.message);process.exit(1);}
 if(!['ECONNREFUSED','ECONNRESET'].includes(error.code)){console.error(error.message);process.exit(1);}
}
await mkdir(path.join(root,'qa'),{recursive:true});
const log=await open(path.join(root,'qa/site-server.log'),'a');
const child=spawn(process.execPath,[path.join(root,'node_modules/vite/bin/vite.js'),'preview','--host','127.0.0.1','--port','4173','--strictPort'],{cwd:root,detached:true,stdio:['ignore',log.fd,log.fd]});
child.unref();await log.close();
let last;
for(let i=0;i<30;i++){
 await new Promise(resolve=>setTimeout(resolve,250));
 try{const result={...await verify(),pid:child.pid};await writeFile(path.join(root,'qa/site-server.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result,null,2));process.exit(0);}catch(error){last=error;}
}
console.error('Unable to start local preview: '+last?.message+'. See qa/site-server.log.');process.exit(1);
