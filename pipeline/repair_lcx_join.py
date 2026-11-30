"""Conservative repair of three validated internal LCX source junctions.

Call repair_lcx_join() on a source-loaded Blender scene before joint export.
Only heart.coronary_l__2 changes. Its left-main junction is deliberately excluded.
The command-line path saves a candidate and audit to /tmp, never active assets.
All lengths are atlas-coordinate checks, not patient or tissue measurements.
"""
from pathlib import Path
import argparse
import hashlib
import json
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boundary_geometry import boundary_loops

NODE = 'heart.coronary_l__2'
SOURCE_SIZES = [2892, 732, 876, 1596, 1020, 1164]
HOST_STATIONS = {1:216, 2:192, 3:108, 4:132, 5:96}
VALIDATED_ROOTS = (3,4,5)


def components(mesh):
    parent = list(range(len(mesh.vertices)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for edge in mesh.edges:
        a,b = map(find, edge.vertices)
        parent[b] = a
    groups = {}
    for i in range(len(parent)):
        groups.setdefault(find(i), []).append(i)
    return sorted(groups.values(), key=min)


def signed_distance(tree, point):
    hit, normal, _, _ = tree.find_nearest(Vector(point))
    return float(np.dot(point-np.asarray(hit), normal))


def barycentric(point, triangle):
    a,b,c = triangle
    u,v,w = b-a,c-a,point-a
    uu,uv,vv,wu,wv = np.dot(u,u),np.dot(u,v),np.dot(v,v),np.dot(w,u),np.dot(w,v)
    det = uu*vv-uv*uv
    if abs(det) < 1e-24:
        raise ValueError('Degenerate source interpolation triangle')
    y,z = (vv*wu-uv*wv)/det,(uu*wv-uv*wu)/det
    weights = np.clip([1-y-z,y,z],0.,1.)
    return weights/np.sum(weights)


def repair_lcx_join(prepared=None, max_displacement_mm=0., blend_length_mm=1.5, *,
                    roots=VALIDATED_ROOTS, sliver_tolerance_mm=.0001):
    """Mutate the loaded candidate scene and return a serializable audit record.

    prepared, when supplied, may contain objects or (object, profile, name) rows.
    Current baked body morphs and source UVs are transferred to new seam samples.
    Existing vertex coordinates outside the collars are preferentially mapped
    exactly. A fresh joint normal/export audit is still required afterwards.
    """
    candidates = [r[0] if isinstance(r,(tuple,list)) else r for r in prepared] if prepared is not None else bpy.context.scene.objects
    obj = next((o for o in candidates if o.name == NODE), None)
    if obj is None or obj.type != 'MESH':
        raise ValueError('Expected the source LCX mesh '+NODE)
    if obj.vertex_groups:
        raise ValueError('LCX vertex groups require an explicit attribute transfer before repair')
    if max_displacement_mm > .12 or blend_length_mm > 1.5:
        raise ValueError('Candidate may not exceed the reviewed 0.12 mm / 1.5 mm envelope')
    if not roots or not set(roots) <= HOST_STATIONS.keys() or not 0 < sliver_tolerance_mm <= .007:
        raise ValueError('Unexpected source roots or sliver cleanup tolerance')
    source = obj.data
    p = np.asarray([v.co[:] for v in source.vertices], dtype=np.float64)
    groups = components(source)
    if [len(g) for g in groups] != SOURCE_SIZES:
        raise ValueError('LCX source component/station layout differs from the audited input')
    source.calc_loop_triangles()
    tri = np.asarray([t.vertices[:] for t in source.loop_triangles], dtype=np.int32)
    uv = {layer.name:np.asarray([[layer.data[i].uv[:] for i in t.loops] for t in source.loop_triangles]) for layer in source.uv_layers}
    keys = []
    if source.shape_keys:
        basis = np.asarray([v.co[:] for v in source.shape_keys.key_blocks[0].data])
        if not np.array_equal(basis,p):
            raise ValueError('LCX mesh coordinates must equal its Basis before repair')
        for key in list(source.shape_keys.key_blocks)[1:]:
            if key.relative_key != source.shape_keys.key_blocks[0]:
                raise ValueError('Only Basis-relative LCX morph channels are supported')
            keys.append(dict(name=key.name,delta=np.asarray([v.co[:] for v in key.data])-p,
                             value=key.value,slider_min=key.slider_min,slider_max=key.slider_max))
    raw = [p[g].reshape(-1,12,3) for g in groups]
    centres = [r.mean(1) for r in raw]
    modified = p.copy()
    temporary = []
    temp_materials = [bpy.data.materials.new('LCX candidate source'),bpy.data.materials.new('LCX temporary end caps')]
    saved_active = bpy.context.view_layer.objects.active
    saved_selected = list(bpy.context.selected_objects)
    try:
        trees = []
        for ids in groups:
            remap = {v:i for i,v in enumerate(ids)}
            faces = [[remap[v] for v in t] for t in tri if int(t[0]) in remap]
            mesh = bpy.data.meshes.new('LCX candidate work')
            mesh.from_pydata(p[ids],[],faces)
            for material in temp_materials:
                mesh.materials.append(material)
            bm = bmesh.new();bm.from_mesh(mesh)
            for face in bmesh.ops.holes_fill(bm,edges=[e for e in bm.edges if e.is_boundary],sides=0)['faces']:
                face.material_index = 1
            bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
            if bm.calc_volume(signed=True) < 0:
                bmesh.ops.reverse_faces(bm,faces=list(bm.faces))
            bm.to_mesh(mesh);bm.free()
            part = bpy.data.objects.new('LCX candidate work',mesh)
            obj.users_collection[0].objects.link(part);temporary.append(part)
            trees.append(BVHTree.FromPolygons([v.co for v in mesh.vertices],[f.vertices[:] for f in mesh.polygons]))
        collars = []
        for i in roots:
            station=HOST_STATIONS[i]
            root = centres[i][0]
            station_error = float(np.linalg.norm(root-centres[0][station]))
            if station_error > .000001:
                raise ValueError('LCX branch lacks its exact audited source host station')
            ring = raw[i][0]
            scale = 1.
            before = max(signed_distance(trees[0],point) for point in ring)
            while max(signed_distance(trees[0],root+(point-root)*scale) for point in ring) > -.00003:
                scale *= .95
                if scale < .75:
                    raise ValueError('LCX root would require excessive radial narrowing')
            distance = np.r_[0.,np.cumsum(np.linalg.norm(np.diff(centres[i],axis=0),axis=1))]
            t = np.clip(distance/(blend_length_mm/1000),0.,1.)
            factor = scale+(1-scale)*t*t*(3-2*t)
            authored = raw[i].copy()
            active = distance < blend_length_mm/1000
            authored[active] = centres[i][active,None]+(raw[i][active]-centres[i][active,None])*factor[active,None,None]
            displacement = float(np.linalg.norm(authored-raw[i],axis=2).max()*1000)
            if displacement > max_displacement_mm+1e-6:
                raise ValueError(f'LCX collar {i} exceeds the declared {max_displacement_mm} mm bound')
            modified[groups[i]] = authored.reshape(-1,3)
            for vertex,point in zip(temporary[i].data.vertices,authored.reshape(-1,3)):
                vertex.co = point
            temporary[i].data.update()
            collars.append(dict(component=i,hostComponent=0,sourceHostStation=station,
                sourceHostStationErrorMm=station_error*1000,sourceRootCenter=root.tolist(),
                sourceRootRadiusMm=float(np.linalg.norm(ring-root,axis=1).mean()*1000),
                scale=scale,maximumDisplacementMm=displacement,
                maximumCentreShiftMm=float(np.linalg.norm(authored.mean(1)-centres[i],axis=1).max()*1000),
                beyondCollarExact=bool(np.array_equal(authored[~active],raw[i][~active])),
                rootMaximumSignedBeforeMm=before*1000,
                rootMaximumSignedAfterMm=max(signed_distance(trees[0],x) for x in authored[0])*1000,
                blendLengthMm=blend_length_mm,measured=False))
        base = temporary[0]
        bpy.ops.object.select_all(action='DESELECT');base.select_set(True)
        bpy.context.view_layer.objects.active = base
        for i in roots:
            part=temporary[i]
            mod = base.modifiers.new('Exact LCX source branch union','BOOLEAN')
            mod.operation='UNION';mod.solver='EXACT';mod.object=part;mod.use_self=True
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bm=bmesh.new();bm.from_mesh(base.data)
        # Retain the two withheld branches as their exact original disconnected
        # surfaces. A plausible host station alone is insufficient when the
        # resulting transferred motion fails the full-cycle triangle checks.
        withheld=[i for i in range(1,len(groups)) if i not in roots]
        for i in withheld:bm.from_mesh(temporary[i].data)
        bmesh.ops.delete(bm,geom=[f for f in bm.faces if f.material_index==1],context='FACES')
        bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=1e-7)
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        # Exact intersections can create nanometre-height sliver triangles.
        # Clean only the known root neighbourhoods; no terminal rim is nearby.
        root_vectors=[Vector(c['sourceRootCenter']) for c in collars]
        local_faces={f for f in bm.faces if min((f.calc_center_median()-r).length for r in root_vectors)<.003}
        local_edges=[e for e in bm.edges if e.link_faces and all(f in local_faces for f in e.link_faces)]
        cleanup_before=(len(bm.verts),len(bm.faces))
        bmesh.ops.dissolve_degenerate(bm,dist=sliver_tolerance_mm/1000,edges=local_edges)
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        cleanup_after=(len(bm.verts),len(bm.faces))
        bm.to_mesh(base.data);bm.free()
        loops=boundary_loops(base.data)
        expected_components=1+len(withheld)
        expected_ports=7+len(withheld)
        if len(components(base.data))!=expected_components or sorted(map(len,loops))!=[12]*expected_ports:
            raise ValueError('LCX partial union must retain every distal port and both withheld root interfaces')
        q=np.asarray([v.co[:] for v in base.data.vertices])
        order=sorted(range(len(q)),key=lambda i:tuple(q[i]));remap={old:new for new,old in enumerate(order)}
        out_tri=[]
        for face in base.data.polygons:
            f=[remap[i] for i in face.vertices];first=f.index(min(f));out_tri.append(f[first:]+f[:first])
        q=q[order];out_tri=np.asarray(sorted(out_tri),dtype=np.int32)
        # Boolean calculations use float32 Blender vertices. Use those same
        # authored coordinates for motion/UV interpolation and surface checks.
        modified=modified.astype(np.float32).astype(np.float64)
        authored_tree=BVHTree.FromPolygons(modified,tri,all_triangles=True)
        kd=KDTree(len(modified))
        for i,point in enumerate(modified):kd.insert(Vector(point),i)
        kd.balance();mapping=[];exact=[];surface_error=0.
        for point in q:
            _,near,distance=kd.find(Vector(point))
            hit,_,face,error=authored_tree.find_nearest(Vector(point))
            surface_error=max(surface_error,float(error)*1000)
            mapping.append((face,barycentric(np.asarray(hit),modified[tri[face]])))
            exact.append(near if distance < 1e-8 else None)
        if surface_error > .002:
            raise ValueError('LCX output escapes its bounded authored input surface')
        transferred=[]
        for key in keys:
            d=np.asarray([key['delta'][i] if i is not None else weights@key['delta'][tri[face]]
                          for i,(face,weights) in zip(exact,mapping)])
            if not np.isfinite(d).all():raise ValueError('Nonfinite transferred LCX motion')
            transferred.append((key,d))
        mesh=bpy.data.meshes.new(NODE+' bounded continuous source lumen')
        mesh.from_pydata(q,[],out_tri.tolist());mesh.update()
        for material in source.materials:mesh.materials.append(material)
        for polygon in mesh.polygons:polygon.use_smooth=True
        for name,values in uv.items():
            layer=mesh.uv_layers.new(name=name)
            for loop in mesh.loops:
                face,weights=mapping[loop.vertex_index]
                layer.data[loop.index].uv=weights@values[face]
        obj.shape_key_clear();obj.data=mesh
        if keys:
            obj.shape_key_add(name='Basis')
            for source_key,d in transferred:
                key=obj.shape_key_add(name=source_key['name'])
                key.data.foreach_set('co',(q+d).astype(np.float32).ravel())
                key.slider_min=source_key['slider_min'];key.slider_max=source_key['slider_max'];key.value=source_key['value']
        final_loops=boundary_loops(mesh);terminals=[]
        for i,rings in enumerate(raw):
            ports=[('inlet',rings[0]),('distal',rings[-1])] if i==0 else [('distal',rings[-1])]
            if i in withheld:ports.append(('unrepaired_root',rings[0]))
            for role,ring in ports:
                _,index=min((float(np.linalg.norm(q[ids].mean(0)-ring.mean(0))),j) for j,ids in enumerate(final_loops))
                current=q[final_loops[index]]
                error=float(np.linalg.norm(ring[:,None]-current[None],axis=2).min(1).max()*1000)
                if error>.001:raise ValueError('LCX source terminal was modified')
                terminals.append(dict(component=i,role=role,loop=index,maximumSampleErrorMm=error))
        bm=bmesh.new();bm.from_mesh(mesh)
        topology=dict(components=len(components(mesh)),ports=len(final_loops),portSizes=list(map(len,final_loops)),
                      euler=len(bm.verts)-len(bm.edges)+len(bm.faces),
                      nonmanifoldEdges=sum(len(e.link_faces)>2 for e in bm.edges),wireEdges=sum(not e.link_faces for e in bm.edges))
        bm.free()
        if topology['euler']!=2*expected_components-expected_ports or topology['nonmanifoldEdges'] or topology['wireEdges']:
            raise ValueError('LCX candidate topology failed')
        return dict(node=NODE,method='Exact union of source LCX branch roots with bounded local sliver cleanup',
            sourceComponents=6,connectedComponents=expected_components,sourceCrossSectionSides=12,distalPorts=6,proximalPorts=1,
            repairedRootComponents=list(roots),remainingSeparatedRootComponents=withheld,unrepairedSourceInterfaces=len(withheld),
            maximumPermittedDisplacementMm=max_displacement_mm,collars=collars,sourceTerminals=terminals,
            maximumAuthoredSurfaceErrorMm=surface_error,exactMappedVertices=sum(i is not None for i in exact),
            generatedVertices=sum(i is None for i in exact),vertices=len(q),triangles=len(out_tri),topology=topology,
            localDegenerateCleanup=dict(radiusMm=3.,distanceToleranceMm=sliver_tolerance_mm,before=cleanup_before,after=cleanup_after),
            transferredMotionChannels=[k['name'] for k in keys],uvLayers=list(uv),
            centerlineExtended=False,wallThickness='not_reconstructed',measured=False,
            scope='Internal LCX geometry; the left-main junction is outside this reconstruction.')
    finally:
        for part in temporary:
            mesh=part.data;bpy.data.objects.remove(part,do_unlink=True)
            if mesh.users==0:bpy.data.meshes.remove(mesh)
        for material in temp_materials:
            if material.users==0:bpy.data.materials.remove(material)
        bpy.ops.object.select_all(action='DESELECT')
        for item in saved_selected:
            if item.name in bpy.context.view_layer.objects:item.select_set(True)
        bpy.context.view_layer.objects.active=saved_active


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',type=Path,default=Path(__file__).resolve().parents[1]/'assets/heart.blend')
    parser.add_argument('--output',type=Path,default=Path('/tmp/heart-lcx-candidate.blend'))
    parser.add_argument('--report',type=Path,default=Path('/tmp/heart-lcx-candidate.json'))
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    for dest in [args.output,args.report]:
        if not str(dest.resolve()).startswith('/private/tmp/'):
            raise ValueError('Standalone candidate outputs must remain under /tmp')
    bpy.ops.wm.open_mainfile(filepath=str(args.input),load_ui=False,use_scripts=False)
    report=repair_lcx_join()
    bpy.context.scene['lcxCandidateReport']=json.dumps(report,separators=(',',':'))
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output))
    args.report.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print('LCX_CANDIDATE',json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
