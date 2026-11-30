"""Derive conservative display permissions from unchanged moving vessel lumens.
No model, route or deformation is authored here. Temporary caps are never saved.
"""
import bpy,bmesh,sys,json,hashlib,itertools
import numpy as np
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'addon/medical_asset_builder'))
from cardiac_cycle import channel_weights
sys.path.insert(0,str(R/'pipeline'))
from boundary_geometry import boundary_loops
CHANNELS=['ventricular_systole','atrial_systole','isovolumic_contraction','isovolumic_untwist']
PHASES=sorted(set(np.linspace(0,1,41).tolist()+[.115,.13,.20,.225,.32,.445,.47,.55,.575,.68,.91]))
MARGIN=.00112 # 1.055 mm arrow sphere + at most .05 mm sample distance + reserve.
bpy.ops.wm.open_mainfile(filepath=str(R/'assets/heart.blend'),load_ui=False,use_scripts=False)
m=json.loads((R/'public/assets/heart.asset.json').read_text());counts={r['node']:r['originalVertices'] for r in json.loads((R/'qa/assembly-refinement.json').read_text())['vesselWalls']}
objects={o.name:o for o in bpy.context.scene.objects if o.type=='MESH' and o.get('structureId')}
convert=lambda p:np.asarray(p)[:,[0,2,1]]*np.array([1,-1,1])
weights=[np.array([channel_weights(float(p))[k] for k in CHANNELS]) for p in PHASES]

from flow_domain_geometry import closed_domain
def domain(nodes):return closed_domain(nodes,objects,counts)

out=dict(version=1,assetVersion=m['assetVersion'],sourceHashes={p:hashlib.sha256((R/p).read_bytes()).hexdigest() for p in ['public/assets/heart.glb','public/assets/heart.asset.json']},cycleStates=PHASES,sampleSpacingMm=.1,minimumCentreClearanceMm=MARGIN*1000,scope='Display permissions only. Source lumens are temporarily capped; routes, anatomy and motion are unchanged. Zero edge masks designate chamber/valve guides requiring their original connected structures.',paths={})
report=[];models={};rejected=[];ray=Vector((.813,.331,.479)).normalized()
for f in m['flowPaths']:
 edge_masks=[0]*(len(f['points'])-1);nodes=list(dict.fromkeys(n for s in f['lumenSegments'] for n in s['nodes']));p=convert(f['points']);d=np.array([convert(f['motionChannels'][k]) for k in CHANNELS]);cache={};query_count=0
 vascular_edges=[i for s in f['lumenSegments'] for i in range(s['fromIndex'],s['toIndex'])]
 # Use actual deformed edge lengths to maintain <= 0.1 mm spacing at every pose.
 samples={}
 for i in vascular_edges:
  maximum=max(np.linalg.norm((p[i+1]+w@d[:,i+1])-(p[i]+w@d[:,i])) for w in weights);t=np.linspace(0,1,int(np.ceil(maximum/.0001))+1)
  samples[i]=(p[i][None]*(1-t[:,None])+p[i+1][None]*t[:,None],d[:,i,None]*(1-t[None,:,None])+d[:,i+1,None]*t[None,:,None])
 def safe(mask):
  global query_count
  if mask in cache:return cache[mask]
  key=tuple(nodes[j] for j in range(len(nodes)) if mask&(1<<j))
  if not key:return set()
  if key not in models:
   try:models[key]=domain(key)
   except ValueError:
    # A cut source partition need not define an independently closed volume.
    # Never grant a local display permission from an invalid closure.
    rejected.append(list(key));cache[mask]=set();return cache[mask]
  points,delta,faces=models[key];valid=set(vascular_edges)
  for w in weights:
   if not valid:break
   q=points+np.einsum('k,nkj->nj',w,delta);tree=BVHTree.FromPolygons(q,faces)
   for i in list(valid):
    base,modes=samples[i];xyz=base+np.einsum('k,knj->nj',w,modes)
    for x in xyz:
     query_count+=1;v=Vector(x);nearest=tree.find_nearest(v)
     if nearest[3]<MARGIN:valid.remove(i);break
     hit,n,_,_=tree.ray_cast(v,ray)
     if hit is None or n.dot(ray)<=0:valid.remove(i);break
  cache[mask]=valid;return valid
 if nodes:
  full=(1<<len(nodes))-1
  if safe(full)!=set(vascular_edges):raise ValueError('Full source lumen failed display envelope: '+f['id'])
  for i in vascular_edges:edge_masks[i]=full
  # Test the smallest usable source domains directly. Some intermediate unions
  # have open seams even though an individual distal vessel closes correctly.
  for size in range(1,len(nodes)):
   for bits in itertools.combinations(range(len(nodes)),size):
    candidate=sum(1<<j for j in bits)
    pending=[i for i in vascular_edges if edge_masks[i].bit_count()>size]
    if not pending:break
    valid=safe(candidate)
    for i in pending:
     if i in valid:edge_masks[i]=candidate
 out['paths'][f['id']]=dict(nodes=nodes,edgeMasks=edge_masks)
 stats=dict(path=f['id'],vesselEdges=len(vascular_edges),masks=sorted(set(edge_masks)),testedDomains=len(cache),queries=query_count);report.append(stats);print(json.dumps(stats),flush=True)
(R/'src/flow-domains.json').write_text(json.dumps(out,separators=(',',':'))+'\n')
(R/'qa/flow-domain-build.json').write_text(json.dumps(dict(passed=True,scope=out['scope'],sourceHashes=out['sourceHashes'],cycleStates=len(PHASES),sampleSpacingMm=.1,minimumCentreClearanceMm=MARGIN*1000,paths=report,temporaryDomains=len(models),rejectedNonClosedDomains=rejected),indent=2))
print('FLOW_DOMAINS_COMPLETE',len(models),flush=True)
