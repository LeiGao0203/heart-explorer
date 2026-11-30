"""Keep two inferior tricuspid chordae outside the septal leaflet as they open."""

import hashlib

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from repair_av_join import CHECK_PHASES, coordinates, intersection_spans, pose, triangles

NODE = 'heart.chordae_rv__0'
RING_SIZE = 8
RING_COUNT = 15
# Smooth clearance applied to each ring as a block. Both contact rings stay fixed.
ARC_WEIGHTS = [0., .00000915467131, .00019406066842, .0018715531301, .01151291633539,
               .0501022359144, .16103636409145, .38956799258569, .71317400826288,
               .98265305454216, 1., .71992683542777, .33059423441153, .06906723322247, 0.]
TUBES = {
    36: ((.002301274663847,.001069670089034,.001059453076905),
         '58a1e526ccdeb6bad2e19605cde56bbc0e01e430f48741176ea96c2e3be9686d'),
    37: ((.003853106689321,.002739598728893,-.000458985452229),
         '381b46f00eae2d5f330a70be28c958e3d71907999771399851c15b841a016b29'),
}


def data_for(obj):
    return {key.name: coordinates(key.data) for key in obj.data.shape_keys.key_blocks}


def surface(points, faces):
    return points, faces, BVHTree.FromPolygons(points, faces, all_triangles=True)


def apply_tricuspid_chord_clearance(channel_weights):
    obj = bpy.data.objects[NODE]
    source = data_for(obj)
    expected_vertices = 7560
    if len(source['Basis']) != expected_vertices:
        raise ValueError('Unexpected tricuspid chord topology')
    corrected = dict(source)
    corrected['valve_open'] = source['valve_open'].copy()
    faces = triangles(obj.data)
    tube_faces, sections = {}, {}
    size = RING_SIZE*RING_COUNT
    displacement_mm = {}

    for tube, (vector, baseline_hash) in TUBES.items():
        start = tube*size
        section = slice(start, start+size)
        fingerprint = hashlib.sha256(source['Basis'][section].astype('<f4').tobytes()).hexdigest()
        if fingerprint != baseline_hash:
            raise ValueError(f'Source coordinates are different for tube {tube}')
        local_faces = faces[((faces >= start) & (faces < start+size)).all(axis=1)]-start
        if len(local_faces) != 236:
            raise ValueError(f'Source topology is different for tube {tube}')
        tube_faces[tube] = local_faces
        sections[tube] = section
        shifts = np.repeat(np.asarray(ARC_WEIGHTS), RING_SIZE)[:, None]*np.asarray(vector)
        corrected['valve_open'][section] += shifts.astype(np.float32)
        displacement_mm[tube] = float(np.linalg.norm(shifts, axis=1).max()*1000)
        for ends in (slice(start,start+RING_SIZE),slice(start+size-RING_SIZE,start+size)):
            if not np.array_equal(corrected['valve_open'][ends], source['valve_open'][ends]):
                raise ValueError(f'Attachment changed for tube {tube}')

    leaflets = {}
    for name in ('inferior','septal'):
        leaflet = bpy.data.objects[f'heart.tricuspid__{name}']
        leaflets[name] = (data_for(leaflet), triangles(leaflet.data))
    results = []
    totals = {tube: dict(septalBefore=0,septalAfter=0,inferiorBefore=0,inferiorAfter=0) for tube in TUBES}
    for phase in CHECK_PHASES:
        weights = channel_weights(phase,'av')
        target = {name:surface(pose(keys,weights),f) for name,(keys,f) in leaflets.items()}
        old,new = pose(source,weights),pose(corrected,weights)
        for tube,section in sections.items():
            original, candidate = old[section],new[section]
            f = tube_faces[tube]
            endpoint = original[-RING_SIZE:].mean(axis=0)
            row = dict(tube=tube, phase=phase)
            before,after = surface(original,f),surface(candidate,f)
            for name,leaf in target.items():
                row[name+'Before'] = len(intersection_spans(before,leaf,away_from=endpoint))
                row[name+'After'] = len(intersection_spans(after,leaf,away_from=endpoint))
                totals[tube][name+'Before'] += row[name+'Before']
                totals[tube][name+'After'] += row[name+'After']
                if row[name+'After'] > row[name+'Before']:
                    raise ValueError(f'New remote chord crossing for tube {tube}, {name}, phase {phase}')
            results.append(row)
    for tube,item in totals.items():
        if item['septalAfter'] >= item['septalBefore']:
            raise ValueError(f'No clearance improvement for tube {tube}')
    obj.data.shape_keys.key_blocks['valve_open'].data.foreach_set('co',corrected['valve_open'].ravel())
    obj.data.update()
    return dict(node=NODE, poseCount=len(CHECK_PHASES), endpointRingsExact=True,
                sampledClearance={'minimumDistanceFromLeafletEndMm':1.,'minimumTransverseSpanMm':.01},
                largestOpenDisplacementMm=displacement_mm, totals=totals, phases=results)
