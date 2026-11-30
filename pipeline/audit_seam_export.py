"""Read back exported valve, chord and vascular surfaces in Blender."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from optimize_seams import PHASES, RING_SIDES, RINGS, check_lcx_motion, shape_keys
from repair_av_join import PARAMETERS, intersection_spans, pose, tally, triangles
from cardiac_cycle import channel_weights
from repair_lcx_join import NODE, components
from boundary_geometry import boundary_loops


def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path.resolve()))


def surface(points, faces):
    return points, faces, BVHTree.FromPolygons(points, faces, all_triangles=True)


def read_valves():
    return {obj.name: (obj, obj['structureId'], triangles(obj.data), shape_keys(obj))
            for obj in bpy.context.scene.objects if obj.get('structureId') in PARAMETERS}


def read_lcx():
    obj = bpy.data.objects[NODE]
    # GLTF can duplicate vertices by UV/normal, so use exact positions as topology identity.
    points = shape_keys(obj)['Basis']
    unique, mapping = np.unique(points, axis=0, return_inverse=True)
    faces = mapping[triangles(obj.data)]
    mesh = bpy.data.meshes.new('LCX audit weld')
    mesh.from_pydata(unique, [], faces)
    loops = boundary_loops(mesh)
    if sorted(map(len, loops)) != [12] * 7:
        raise ValueError('The export did not preserve all seven LCX ports')
    if len(components(mesh)) != 1:
        raise ValueError('The exported LCX has disconnected components')
    report = check_lcx_motion(obj)
    report.update(connectedComponents=1, ports=len(loops))
    return report


def chord_crossings(blend):
    bpy.ops.wm.open_mainfile(filepath=str(blend.resolve()), load_ui=False, use_scripts=False)
    valves = read_valves()
    result = {}
    size = RING_SIDES * RINGS
    phases = sorted(set(np.linspace(0, 1, 81).tolist() + [.118, .13, .557, .566]))
    for suffix, sid in [('lv', 'heart.mitral'), ('rv', 'heart.tricuspid')]:
        obj = bpy.data.objects[f'heart.chordae_{suffix}__0']
        keys, faces = shape_keys(obj), triangles(obj.data)
        by_tube = []
        for i in range(len(keys['Basis']) // size):
            first, end = i * size, (i + 1) * size
            tube = faces[((faces >= first) & (faces < end)).all(axis=1)] - first
            by_tube.append((slice(first, end), tube))
        rows = []
        for phase in phases:
            weights = channel_weights(phase, 'av')
            surfaces = [surface(pose(k, weights), f) for _, group, f, k in valves.values() if group == sid]
            points = pose(keys, weights)
            counts = []
            for index, tube in by_tube:
                p = points[index]
                endpoint = p[-RING_SIDES:].mean(axis=0)
                cord = surface(p, tube)
                counts.append(sum(len(intersection_spans(cord, leaflet, away_from=endpoint))
                                  for leaflet in surfaces))
            rows.append(counts)
        result[suffix] = np.array(rows)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    load(args.baseline / 'heart.glb')
    old = tally(read_valves(), {}, PHASES, channel_weights)['totals']
    load(args.candidate / 'heart.glb')
    new = tally(read_valves(), {}, PHASES, channel_weights)['totals']
    if any(row['trianglePairs'] for row in new.values()):
        raise ValueError(f'Residual exported leaflet crossings: {new}')
    lcx = read_lcx()
    old_cords = chord_crossings(args.baseline / 'heart.blend')
    new_cords = chord_crossings(args.candidate / 'heart.blend')
    cords = {side: {'sampleCount': len(new_cords[side]), 'before': int(old_cords[side].sum()),
                    'after': int(new_cords[side].sum()),
                    'newTubePhaseCrossings': int(((old_cords[side] == 0) & (new_cords[side] > 0)).sum()),
                    'previouslyRepairedTricuspidTubes': new_cords[side][:, [36, 37]].sum(axis=0).tolist()
                    if side == 'rv' else []}
             for side in old_cords}
    if any(row['newTubePhaseCrossings'] or row['after'] >= row['before'] for row in cords.values()):
        raise ValueError(f'Cord clearance regressed: {cords}')
    print('AUDIT', old, new, lcx, cords, flush=True)
    report = dict(phaseCount=len(PHASES), crossingsBefore=old, crossingsAfter=new,
                  scope='Leaflet transverse triangle segments above 0.01 mm, excluding shared vertices and coplanar contact. Cord checks exclude the final 1 mm around each leaflet end.',
                  chordCrossings=cords, circumflex=lcx)
    (args.candidate / 'seam-export-audit.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
