"""Locate chord-to-leaflet crossings in the authored Blender model.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python pipeline/locate_chord_crossings.py -- assets/heart.blend /tmp/chord-crossings.json
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_seam_export import RINGS, RING_SIDES, channel_weights, intersection_spans, pose
from audit_seam_export import read_valves, shape_keys, surface, triangles


def phase_samples(dense=False):
    original = sorted(set(np.linspace(0, 1, 81).tolist() + [.118, .13, .557, .566]))
    if not dense:
        return original
    # Retain the original float for every shared sample.
    grid = {round(p, 7): p for p in original}
    for step in [*range(0, 4001, 20), *range(460, 521), *range(2200, 2301)]:
        grid.setdefault(step / 4000, step / 4000)
    return sorted(grid.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blend', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--dense', action='store_true', help='Add full-cycle and AV transition samples')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()), load_ui=False, use_scripts=False)
    phases = phase_samples(args.dense)
    valves = read_valves()
    report = dict(blendSha256=hashlib.sha256(args.blend.read_bytes()).hexdigest(),
                  phaseSamples=phases, indexBase=0, results={})
    for side, group in [('lv', 'heart.mitral'), ('rv', 'heart.tricuspid')]:
        chord = bpy.data.objects[f'heart.chordae_{side}__0']
        keys, faces = shape_keys(chord), triangles(chord.data)
        size = RINGS * RING_SIDES
        tubes, remainder = divmod(len(keys['Basis']), size)
        if remainder or np.any(faces.min(axis=1) // size != faces.max(axis=1) // size):
            raise ValueError('Unexpected tube topology')
        tube_faces = [faces[faces[:, 0] // size == i] % size for i in range(tubes)]
        members = [v for v in valves.values() if v[1] == group]
        if any(not np.allclose(m.matrix_world, chord.matrix_world) for m, _, _, _ in members) or not np.allclose(chord.matrix_world.to_scale(), 1):
            raise ValueError('Objects must share an unscaled coordinate frame')
        rows = []
        for sample_index, phase in enumerate(phases):
            weights = channel_weights(phase, 'av')
            leaflets = [(m.name, surface(pose(k, weights), f)) for m, _, f, k in members]
            points = pose(keys, weights).reshape(tubes, size, 3)
            for i, p in enumerate(points):
                tube = surface(p, tube_faces[i])
                endpoint = p[-RING_SIDES:].mean(axis=0)
                for name, leaflet in leaflets:
                    spans = intersection_spans(tube, leaflet, away_from=endpoint)
                    if len(spans):
                        rows.append(dict(sample=sample_index, tube=i, leaflet=name,
                                         pairs=len(spans), maxSpanMm=float(spans.max())))
        report['results'][side] = dict(object=chord.name, tubeCount=tubes, hits=rows,
                                       trianglePairs=sum(row['pairs'] for row in rows))
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
