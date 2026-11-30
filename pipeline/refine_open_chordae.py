"""Stage the next set of opening-only chordal bends against an audited Blender file.

Run in background Blender with --python this-file -- BASELINE_DIR OUTPUT_DIR.
BASELINE_DIR contains heart.blend, heart.glb and heart.asset.json from an audited revision.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_seam_export import channel_weights, intersection_spans, pose, shape_keys, surface, triangles
from optimize_seams import RINGS, RING_SIDES, export_package
from locate_chord_crossings import phase_samples

# Peak ring displacement (mm), profile exponent, direction in Blender axes.
BENDS_1_26 = {
    'lv': {
        57: (2.1, 9, [-.078310676, -.110597223, -.990775287]),
        56: (.4, 9, [.871712446, .462911129, -.160719424]),
    },
    'rv': {18: (.9, 12, [.629007971, .042392215, .776242148])},
}
REVISIONS = {
    '1.25-anatomy': ('1.26-anatomy', 'e8c73408de1e4c47eb35634e0fafb589bb71c59b098e497af1f7892c5834611d', BENDS_1_26),
    '1.26-anatomy': ('1.27-anatomy', 'e2de1f8fca752452e841c5af23e361d56f1aa4e5c1c4fa73e3633d201055d458',
                    {'lv': {28: (1.5, 12, [-.22082770254049272, -.9214975040399155, .3194956585603218])}}),
    '1.27-anatomy': ('1.28-anatomy', '95b9fad550a40dfffe1af50ac7650a6f65dd16ea970994536d8eb5cf3f1f2149',
                    {'lv': {59: (.04, 20, [.683857774499782, .35297825607804817, -.6385490544917479])}}),
    '1.28-anatomy': ('1.29-anatomy', '69e443da69c7404dd1fcca771b19d5406d0e092899544d03e5bda5ddf448439b',
                    {'rv': {
                        17: (2., 25, [.16831422174741875, -.8888794262277343, -.42610290821187163]),
                        61: (2., 7, [.3559157814263871, .05466927227209836, -.9329175886437576]),
                        62: (2., 1, [-.05031548561637602, -.6477551076189083, -.7601852882428104]),
                    }}),
}
TUBE = RINGS * RING_SIDES


def apply_bends(obj, bends, start_rings):
    keys = shape_keys(obj)
    source = keys['valve_open']
    opened = source.copy().reshape(-1, RINGS, RING_SIDES, 3)
    for index, (amplitude, power, direction) in bends.items():
        start = start_rings.get(index, 0)
        t = np.zeros(RINGS)
        t[start:] = np.linspace(0., 1., RINGS - start)
        profile = np.sin(np.pi * t) ** 1.5 * t ** power
        profile[[0, -1]] = 0
        offset = (profile / profile.max())[:, None, None] * np.asarray(direction) * amplitude / 1000
        opened[index, 1:-1] += offset[1:-1]
    obj.data.shape_keys.key_blocks['valve_open'].data.foreach_set('co', opened.ravel())
    obj.data.update()
    result = shape_keys(obj)
    mask = np.zeros(opened.shape[:3], dtype=bool)
    mask[list(bends), 1:-1] = True
    delta = result['valve_open'] - source
    if np.any(delta.reshape(opened.shape)[~mask]) or any(
            not np.array_equal(keys[k], result[k]) for k in keys if k != 'valve_open'):
        raise ValueError('A coordinate outside the selected opening bends changed')
    return keys, result


def neighbour_check(points, faces, focal):
    tubes = [surface(p, f) for p, f in zip(points, faces)]
    pairs = {}
    for i in focal:
        for j, other in enumerate(tubes):
            if j == i or (j in focal and j < i):
                continue
            count = len(intersection_spans(tubes[i], other))
            if count:
                pairs[f'{min(i,j)}-{max(i,j)}'] = count
    return pairs


def check_motion(obj, bends, old, new, phases):
    faces = triangles(obj.data)
    if np.any(faces.min(axis=1) // TUBE != faces.max(axis=1) // TUBE):
        raise ValueError('Face spans multiple authored tubes')
    local = [faces[faces[:, 0] // TUBE == i] % TUBE for i in range(len(old['Basis']) // TUBE)]
    rows = []
    for phase in phases:
        w = channel_weights(phase, 'av')
        a, b = [pose(k, w).reshape(-1, TUBE, 3) for k in (old, new)]
        if not np.array_equal(a[:, :RING_SIDES], b[:, :RING_SIDES]) or not np.array_equal(
                a[:, -RING_SIDES:], b[:, -RING_SIDES:]) or (w['valve_open'] == 0 and not np.array_equal(a, b)):
            raise ValueError(f'Anchor or closed-pose change at {phase}')
        worst = 1.
        for i in bends:
            normals = []
            for points in (a, b):
                u, v, x = points[i][local[i]].astype(float).transpose(1, 0, 2)
                n = np.cross(v-u, x-u)
                length = np.linalg.norm(n, axis=1)
                if np.any(length < 1e-14):
                    raise ValueError('Degenerate chord triangle')
                normals.append(n / length[:, None])
            worst = min(worst, float((normals[0] * normals[1]).sum(axis=1).min()))
        before, after = [neighbour_check(p, local, bends) for p in (a, b)]
        if worst <= 0 or any(n > before.get(pair, 0) for pair, n in after.items()):
            raise ValueError(f'Local triangle reversal or increased inter-chord crossings: {phase} {before} {after}')
        rows.append(dict(phase=phase, minNormalCosine=worst, interChordBefore=before, interChordAfter=after))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    base, out = args.baseline.resolve(), args.output.resolve()
    blend = base / 'heart.blend'
    asset = json.loads((base/'heart.asset.json').read_text())
    if asset['assetVersion'] not in REVISIONS:
        raise ValueError('Unexpected source manifest')
    version, baseline_hash, edits = REVISIONS[asset['assetVersion']]
    if base == out or (out/'heart.blend').exists() or hashlib.sha256(blend.read_bytes()).hexdigest() != baseline_hash:
        raise ValueError('Use the audited Blender input and a new output directory')
    start_rings = {'rv': {62: 11}} if version == '1.29-anatomy' else {}
    phases = phase_samples(dense=version == '1.29-anatomy')
    report = dict(baselineBlendSha256=baseline_hash, bends=edits, startRings=start_rings, phases={})
    bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False)
    for side, bends in edits.items():
        obj = bpy.data.objects[f'heart.chordae_{side}__0']
        old, new = apply_bends(obj, bends, start_rings.get(side, {}))
        report['phases'][side] = check_motion(obj, bends, old, new, phases)
    out.mkdir(parents=True, exist_ok=True)
    asset['assetVersion'] = version
    history = asset['connectionRefinement'].setdefault('chordalOpeningBends', {'indexBase': 0})
    for side, bends in edits.items():
        history.setdefault(side, []).extend(bends)
    bpy.context.scene['medicalAsset'] = json.dumps(asset, ensure_ascii=False)
    export_package(bpy.context, out/'heart.glb')
    (out/'heart.asset.json').write_text(json.dumps(asset, ensure_ascii=False, indent=2) + '\n')
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(out/'heart.blend'), compress=True)
    (out/'chord-motion-check.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
