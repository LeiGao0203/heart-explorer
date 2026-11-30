"""Keep normals continuous across semantic splits of a shared vascular surface.
Positions/topology are untouched. Normal deltas are averaged in absolute target
normal space, so the exported four-channel morphs retain the same shared seam.
"""
import numpy as np
import copy

def harmonize(document,binary,groups):
 if not groups:return binary,dict(groups=0,sharedPositions=0)
 # Exporters may deduplicate equal NORMAL accessors across morph channels.
 # Normal editing must not overwrite another channel through that shared buffer.
 original=bytes(binary);chunks=[original];offset=len(original);cloned=0
 def isolate(index):
  nonlocal offset,cloned
  a=document['accessors'][index];b=document['bufferViews'][a['bufferView']]
  if a['componentType']!=5126 or a['type']!='VEC3' or 'sparse' in a:raise ValueError('Unsupported vascular normal accessor')
  values=np.ndarray((a['count'],3),dtype='<f4',buffer=original,offset=b.get('byteOffset',0)+a.get('byteOffset',0),strides=(b.get('byteStride',12),4)).copy()
  payload=values.tobytes();view_index=len(document['bufferViews']);document['bufferViews'].append(dict(buffer=0,byteOffset=offset,byteLength=len(payload)))
  accessor=copy.deepcopy(a);accessor.update(bufferView=view_index,byteOffset=0);accessor.pop('min',None);accessor.pop('max',None)
  new_index=len(document['accessors']);document['accessors'].append(accessor);chunks.append(payload);offset+=len(payload);cloned+=1
  return new_index
 seen_meshes=set()
 for node in document['nodes']:
  if node.get('name') not in groups or 'mesh' not in node or node['mesh'] in seen_meshes:continue
  seen_meshes.add(node['mesh'])
  for primitive in document['meshes'][node['mesh']]['primitives']:
   primitive['attributes']['NORMAL']=isolate(primitive['attributes']['NORMAL'])
   for target in primitive.get('targets',[]):
    if 'NORMAL' in target:target['NORMAL']=isolate(target['NORMAL'])
 data=bytearray(b''.join(chunks));document['buffers'][0]['byteLength']=len(data);samples={};targets=[]
 def view(index):
  a=document['accessors'][index];b=document['bufferViews'][a['bufferView']]
  if a['componentType']!=5126 or a['type']!='VEC3' or 'sparse' in a:raise ValueError('Unsupported vascular normal accessor')
  return np.ndarray((a['count'],3),dtype='<f4',buffer=data,offset=b.get('byteOffset',0)+a.get('byteOffset',0),strides=(b.get('byteStride',12),4))
 for node in document['nodes']:
  name=node.get('name');group=groups.get(name)
  if group is None or 'mesh' not in node:continue
  mesh=document['meshes'][node['mesh']];names=mesh.get('extras',{}).get('targetNames',[])
  for primitive in mesh['primitives']:
   p=view(primitive['attributes']['POSITION']);normal=view(primitive['attributes']['NORMAL']);deltas={channel:view(target['NORMAL']) for channel,target in zip(names,primitive.get('targets',[])) if 'NORMAL' in target}
   for i,point in enumerate(p):samples.setdefault((group,*point.tolist()),[]).append((name,normal,deltas,i))
 shared=0;before=0.;after=0.
 for entries in samples.values():
  if len({e[0] for e in entries})<2:continue
  # Keep cut-rim and wall normals separate if a semantic split reaches a port.
  clusters=[]
  for entry in entries:
   n=entry[1][entry[3]].copy();cluster=next((c for c in clusters if n@c[0][1][c[0][3]]>.5),None)
   if cluster is None:clusters.append([entry])
   else:cluster.append(entry)
  for cluster in clusters:
   if len({e[0] for e in cluster})<2:continue
   originals=[e[1][e[3]].copy() for e in cluster];base=np.mean(originals,axis=0);base/=np.linalg.norm(base)
   channels=sorted(set.intersection(*(set(e[2]) for e in cluster)));values={}
   for channel in channels:
    normals=np.array([orig+e[2][channel][e[3]] for orig,e in zip(originals,cluster)]);normals/=np.linalg.norm(normals,axis=1)[:,None]
    before=max(before,float(np.rad2deg(np.arccos(np.clip(normals@normals[0],-1,1))).max()))
    mean=normals.mean(0);mean/=np.linalg.norm(mean);values[channel]=mean-base
   for name,normal,deltas,i in cluster:
    normal[i]=base
    for channel,value in values.items():deltas[channel][i]=value
   shared+=1
 return bytes(data),dict(groups=len(set(groups.values())),isolatedNormalAccessors=cloned,sharedPositions=shared,maximumTargetNormalSpreadBeforeDegrees=before,maximumSpreadAfterDegrees=after,scope='Normal continuity across matching semantic boundaries; no geometry, flow or clinical correction implied')
