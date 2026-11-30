"""Engine-independent Medical Asset Contract v1 validation; no Blender imports."""
import json,struct,math,hashlib
from pathlib import Path

class AssetValidationError(ValueError):pass

def read_glb(path):
 data=Path(path).read_bytes()
 if data[:4]!=b'glTF' or len(data)<20:raise AssetValidationError('Not a binary glTF asset')
 _,version,length=struct.unpack_from('<III',data)
 if version!=2 or length!=len(data):raise AssetValidationError('Invalid glTF header or truncated buffer')
 size,kind=struct.unpack_from('<II',data,12)
 if kind!=0x4E4F534A:raise AssetValidationError('Missing glTF JSON chunk')
 doc=json.loads(data[20:20+size]);offset=20+size
 binary=b''
 if offset<len(data):
  count,kind=struct.unpack_from('<II',data,offset)
  if kind!=0x004E4942:raise AssetValidationError('Missing glTF BIN chunk')
  binary=data[offset+8:offset+8+count]
 return doc,binary,data

def validate(path):
 path=Path(path);m=json.loads(path.read_text());errors=[];warnings=[]
 def check(condition,message):
  if not condition:errors.append(message)
 def motion_vectors(channels,count,label):
  allowed={'atrial_systole','ventricular_systole','isovolumic_contraction','isovolumic_untwist'}
  check(isinstance(channels,dict),'Invalid motion channels: '+label)
  if not isinstance(channels,dict):return
  for name,vectors in channels.items():
   check(name in allowed,'Unknown body motion channel: '+label+' / '+name)
   check(isinstance(vectors,list) and len(vectors)==count and all(isinstance(v,list) and len(v)==3 and all(isinstance(x,(int,float)) and math.isfinite(x) for x in v) for v in vectors),'Invalid motion vectors: '+label+' / '+name)
 check(m.get('contractVersion')=='1.0','Unsupported contract version')
 check(m.get('units')=='metres','Asset must declare metre units')
 asset=m.get('asset','');check(bool(asset) and not Path(asset).is_absolute() and '..' not in Path(asset).parts,'Asset reference must stay within package')
 if errors:raise AssetValidationError('; '.join(errors))
 g,binary,data=read_glb(path.parent/asset)
 ids=[s['id'] for s in m['structures']];check(len(ids)==len(set(ids)),'Duplicate structure identities')
 mesh_nodes=[n for n in g.get('nodes',[]) if 'mesh' in n]
 nodes={n.get('name'):n for n in mesh_nodes};used=[];triangles=0;morphs=0
 check(len(mesh_nodes)==len(nodes),'Duplicate mesh node names')
 for s in m['structures']:
  if 'anchorMotionChannels' in s:
   motion_vectors({k:[v] for k,v in s['anchorMotionChannels'].items()},1,s['id'])
  check(bool(s.get('name')) and bool(s.get('sources')),'Missing identity or provenance: '+s['id'])
  for field in ['anchor','explode']:
   check(len(s.get(field,[]))==3 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in s.get(field,[])),f'Invalid {field}: {s["id"]}')
  for name in s['nodes']:
   check(name in nodes,'Missing node '+name)
   if name not in nodes:continue
   n=nodes[name];used.append(name);check(n.get('extras',{}).get('structureId')==s['id'],'Identity mismatch '+name)
   check(not n.get('matrix') or n['matrix']==[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1],'Mesh must use common anatomical coordinates: '+name)
   check(n.get('translation',[0,0,0])==[0,0,0] and n.get('scale',[1,1,1])==[1,1,1] and n.get('rotation',[0,0,0,1])==[0,0,0,1],'Unbaked node transform '+name)
   mesh=g['meshes'][n['mesh']]
   keys=mesh.get('extras',{}).get('targetNames',[])
   if s.get('motion'):check(s['motion']+'_systole' in keys,'Missing contraction channel: '+name)
   if s.get('valveType'):check('valve_open' in keys,'Missing valve channel: '+name)
   for prim in mesh['primitives']:
    check(prim.get('mode',4)==4,'Non-triangle primitive '+name)
    pos=g['accessors'][prim['attributes']['POSITION']]
    check(all(math.isfinite(x) for x in pos.get('min',[])+pos.get('max',[])),'Non-finite bounds '+name)
    for lo,hi in zip(pos.get('min',[]),pos.get('max',[])):check(-.5<lo<=hi<.5,'Implausible metre-space bounds '+name)
    if 'indices' in prim:triangles+=g['accessors'][prim['indices']]['count']//3
    for target_index,target in enumerate(prim.get('targets',[])):
     morphs+=1;acc=g['accessors'][target['POSITION']]
     check(acc['count']==pos['count'],'Morph vertex count mismatch '+name)
     moving=any(abs(v)>1e-7 for v in acc.get('min',[])+acc.get('max',[]))
     channel=keys[target_index] if target_index<len(keys) else ''
     stationary=(s.get('motionModel')=='shared_spatial_field' and channel!='valve_open' and channel in s.get('stationaryChannelsByNode',{}).get(name,[]))
     check(moving or stationary,'Zero displacement morph '+name+' / '+channel)
     check(not (moving and stationary),'Stationary declaration disagrees with morph '+name+' / '+channel)
 check(set(used)==set(nodes),'Unregistered or repeated mesh node references')
 check(len(used)==len(set(used)),'A node belongs to multiple structures')
 for view in g.get('bufferViews',[]):check(view.get('byteOffset',0)+view['byteLength']<=len(binary),'Buffer view exceeds binary')
 check(not any('uri' in x for x in g.get('buffers',[])),'External buffer dependency')
 edges=set();flow_ids=[f['id'] for f in m.get('flowPaths',[])];check(len(flow_ids)==len(set(flow_ids)),'Duplicate flow identities')
 for f in m.get('flowPaths',[]):
  if 'motionChannels' in f:motion_vectors(f['motionChannels'],len(f['points']),f['id'])
  route=[f['fromStructure']]+f.get('viaStructures',[])+[f['toStructure']]
  check(all(id in ids for id in route),'Broken flow anatomical reference '+f['id'])
  check(f['gate'] in ['venous','av','semilunar'],'Unknown flow phase gate')
  check(len(f['points'])>=2 and all(len(p)==3 and all(math.isfinite(v) for v in p) for p in f['points']),'Invalid flow path '+f['id'])
  check(f['oxygenation'] in ['oxygenated','deoxygenated'],'Missing oxygenation identity')
  edges.update(zip(route,route[1:]))
 if m.get('profile')=='heart':
  routes=[['heart.svc','heart.ra','heart.tricuspid','heart.rv','heart.pulmonary_valve','heart.pulmonary_trunk','heart.rpa'],['heart.ivc','heart.ra'],['heart.pulmonary_trunk','heart.lpa'],['heart.pv_right','heart.la','heart.mitral','heart.lv','heart.aortic_valve','heart.aorta'],['heart.pv_left','heart.la']]
  for route in routes:
   for edge in zip(route,route[1:]):check(edge in edges,'Missing circulation edge: '+' → '.join(edge))
  check(('heart.ra','heart.la') not in edges and ('heart.rv','heart.lv') not in edges,'Unexpected cross-septal flow')
 warnings.extend(m.get('limitations',[]))
 report=dict(passed=not errors,errors=errors,warnings=warnings,structures=len(ids),meshes=len(nodes),triangles=triangles,morphPrimitives=morphs,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),flowPaths=len(m.get('flowPaths',[])),circulationEdges=sorted([list(e) for e in edges]))
 if errors:raise AssetValidationError(json.dumps(report,indent=2))
 return report
if __name__=='__main__':
 import sys
 root=Path(__file__).resolve().parents[1];path=Path(sys.argv[1]) if len(sys.argv)>1 else root/'public/assets/heart.asset.json'
 report=validate(path);(root/'qa/asset-validation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
