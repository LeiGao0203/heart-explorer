"""Temporary, motion-following vessel volumes for display checks only."""
import bpy,bmesh,numpy as np
from boundary_geometry import boundary_loops
CHANNELS=['ventricular_systole','atrial_systole','isovolumic_contraction','isovolumic_untwist']
def closed_domain(nodes,objects,counts):
 points=[];delta=[];faces=[];lookup={}
 for name in nodes:
  o=objects[name];n=counts.get(name,len(o.data.vertices));local={}
  for i in range(n):
   key=tuple(o.data.vertices[i].co)
   if key not in lookup:
    lookup[key]=len(points);points.append(key);delta.append([np.array(o.data.shape_keys.key_blocks[k].data[i].co)-key for k in CHANNELS])
   local[i]=lookup[key]
  faces.extend([local[v] for v in p.vertices] for p in o.data.polygons if max(p.vertices)<n)
 mesh=bpy.data.meshes.new('Temporary visible-vessel domain');mesh.from_pydata(points,[],faces);mesh.update()
 bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.holes_fill(bm,edges=[e for e in bm.edges if e.is_boundary],sides=0);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
 if all(e.is_manifold for e in bm.edges):
  if bm.calc_volume(signed=True)<0:bmesh.ops.reverse_faces(bm,faces=list(bm.faces))
  bm.to_mesh(mesh);bm.free();faces=[p.vertices[:] for p in mesh.polygons];bpy.data.meshes.remove(mesh);return np.asarray(points),np.asarray(delta),faces
 bm.free()
 loops=boundary_loops(mesh)
 # Explicit fan caps avoid holes_fill adding a diagonal already present in the
 # source partition. Only star-shaped projected contours are accepted.
 for ids in loops:
  ring=np.asarray(points)[ids];centre=ring.mean(0);_,_,vh=np.linalg.svd(ring-centre,full_matrices=False);xy=(ring-centre)@vh[:2].T
  cross=xy[:,0]*np.roll(xy[:,1],-1)-xy[:,1]*np.roll(xy[:,0],-1);sign=1 if cross.sum()>0 else -1
  if np.min(cross*sign)<-1e-12:
   bpy.data.meshes.remove(mesh);raise ValueError('Non-star-shaped temporary cap: '+str(nodes))
  index=len(points);points.append(centre);delta.append(np.asarray(delta)[ids].mean(0))
  faces.extend([ids[i],ids[(i+1)%len(ids)],index] for i in range(len(ids)))
 mesh.clear_geometry();mesh.from_pydata(points,[],faces);mesh.update();bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
 if bm.calc_volume(signed=True)<0:bmesh.ops.reverse_faces(bm,faces=list(bm.faces))
 closed=all(e.is_manifold for e in bm.edges);bm.to_mesh(mesh);bm.free();faces=[p.vertices[:] for p in mesh.polygons];bpy.data.meshes.remove(mesh)
 if not closed:raise ValueError('Open display domain: '+str(nodes))
 return np.asarray(points),np.asarray(delta),faces

