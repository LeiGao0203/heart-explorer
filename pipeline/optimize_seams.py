"""Stage the 1.25 seam changes without modifying the 1.24 source package.

Run Blender in background with --python-exit-code 1 --python this-file
and pass -- BASELINE_1_24 ORIGINAL_LCX_BLEND OUTPUT_DIRECTORY.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'pipeline'), str(ROOT / 'addon'), str(ROOT / 'addon/medical_asset_builder')]
from cardiac_cycle import channel_weights
from medical_asset_builder.core import export_package
from repair_av_join import ACROSS, AROUND, LAYER, PARAMETERS, coordinates, pose, smooth, tally, triangles
from repair_lcx_join import HOST_STATIONS, NODE, barycentric, repair_lcx_join

VERSION = '1.25-anatomy'
PHASES = sorted(set(np.linspace(0, 1, 401).tolist() + [.115, .118, .13, .165, .335, .55, .557, .566, .575, .775, .78]))
RING_SIDES, RINGS = 8, 15
# Bounded midsubstance corrections in Blender coordinates, with both anchors fixed.
CORD_BENDS = {
    'lv': {
        28: (1, (-0.455991586, 0.189685598, -0.869534963)),
        56: (1, (0.524352665, 0.791889928, -0.312993001)),
        58: (0, (0.15401204, 0.04488715, 0.253506288)),
        59: (1, (0.517553867, 0.754314222, -0.403915793)),
        60: (0, (0.0, 0.223466912, -0.200156287)),
    },
    'rv': {
        18: (1, (-0.342452402, 0.469222516, -0.813975784)),
        62: (1, (0.127891832, -0.422632508, -0.406233274)),
    },
}



def shape_keys(obj):
    return {key.name: coordinates(key.data) for key in obj.data.shape_keys.key_blocks}


def write_keys(obj, data):
    for name, points in data.items():
        obj.data.shape_keys.key_blocks[name].data.foreach_set('co', points.ravel())
    obj.data.vertices.foreach_set('co', data['Basis'].ravel())
    obj.data.update()


def unit(vectors):
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)


def relieve_leaflet(points, group, opening_target):
    if points.shape != (2 * LAYER, 3):
        raise ValueError('Unexpected leaflet sheet topology')
    around = np.repeat(np.linspace(0, 1, AROUND), ACROSS)
    across = np.tile(np.linspace(0, 1, ACROSS), AROUND)
    corner = np.minimum(around, 1 - around)
    direction = np.where(around < .5, 1., -1.)
    middle = (points[:LAYER].astype(float) + points[LAYER:]) / 2
    grid = middle.reshape(AROUND, ACROSS, 3)
    around_tangent = unit(np.gradient(grid, axis=0).reshape(LAYER, 3))
    across_tangent = unit(np.gradient(grid, axis=1).reshape(LAYER, 3))
    mitral = group == 'heart.mitral'
    width = .16 if mitral else .12
    closed, opened = (.20, .32) if mitral else (.10, .20)
    corner_shift = (opened if opening_target else closed) * (1 - smooth(corner / width))
    corner_shift *= smooth(across / .36) * direction
    # Preserve existing shell thickness and feather the 40-micron inset toward the annulus.
    margin_shift = .04 * smooth((across - .60) / .40) * smooth(corner / .10) if mitral else 0.
    delta = (around_tangent * corner_shift[:, None] -
             across_tangent * np.broadcast_to(margin_shift, (LAYER,))[:, None]) / 1000
    result = (points + np.tile(delta, (2, 1))).astype(np.float32)
    result[::ACROSS] = points[::ACROSS]
    return result


def midsurface(points):
    return (points[:LAYER].astype(float) + points[LAYER:]) / 2


def match_chord_ends(obj, leaflets, corrected, bends):
    """Keep the original support rings and carry leaflet corrections to their attached cords."""
    before = shape_keys(obj)
    basis = before['Basis']
    tube_size = RINGS * RING_SIDES
    if len(basis) % tube_size:
        raise ValueError(f'Unexpected cord ring layout: {obj.name}')
    endpoints = basis.reshape(-1, RINGS, RING_SIDES, 3)[:, -1].mean(axis=1)
    surfaces = {}
    for name, (_, _, faces, keys) in leaflets.items():
        middle = midsurface(keys['Basis'])
        faces = faces[(faces < LAYER).all(axis=1)]
        surfaces[name] = (middle, faces, BVHTree.FromPolygons(middle, faces, all_triangles=True))
    after = {name: points.copy() for name, points in before.items()}
    gap, shift, residual = [], [], []
    # Apply at the last five rings, using full displacement only at the attachment.
    weights = np.repeat(smooth((np.arange(RINGS) - 9) / 5), RING_SIDES)[:, None]
    for i, end in enumerate(endpoints):
        projections = [(name, *tree.find_nearest(Vector(end))) for name, (_, _, tree) in surfaces.items()]
        name, hit, _, face, distance = min(projections, key=lambda row: row[-1])
        middle, faces, _ = surfaces[name]
        ids = faces[face]
        binding = barycentric(np.array(hit), middle[ids])
        source = leaflets[name][3]
        gap.append(distance * 1000)
        if distance > .0003 or set(before) != set(source):
            raise ValueError(f'Unrecognized cord attachment: {obj.name} #{i}')
        part = slice(i * tube_size, (i + 1) * tube_size)
        for key in before:
            displacement = binding @ (midsurface(corrected[name][key])[ids] - midsurface(source[key])[ids])
            after[key][part] = before[key][part] + weights * displacement
            shift.append(float(np.linalg.norm(displacement) * 1000))
            applied = (after[key][part][-RING_SIDES:] - before[key][part][-RING_SIDES:]).mean(axis=0)
            residual.append(float(np.linalg.norm(applied - displacement) * 1000))
    endpoint_indices = np.r_[0:RING_SIDES, (RINGS - 1) * RING_SIDES:tube_size]
    t = np.linspace(0, 1, RINGS)
    for tube, (profile, delta_mm) in bends.items():
        weights = np.sin(np.pi * t) ** 2
        if profile == 1:
            weights *= t / .7
        weights[[0, -1]] = 0
        delta = np.repeat(weights, RING_SIDES)[:, None] * np.asarray(delta_mm) / 1000
        if np.linalg.norm(delta, axis=1).max() > .001:
            raise ValueError(f'Cord bend exceeded 1 mm: {obj.name}/{tube}')
        part = slice(tube * tube_size, (tube + 1) * tube_size)
        for points in after.values():
            fixed = points[part][endpoint_indices].copy()
            points[part] += delta
            if not np.array_equal(fixed, points[part][endpoint_indices]):
                raise ValueError(f'Cord bend moved the attachment: {obj.name}/{tube}')
    if not all(np.array_equal(before[name].reshape(-1, RINGS, RING_SIDES, 3)[:, 0],
                              after[name].reshape(-1, RINGS, RING_SIDES, 3)[:, 0]) for name in before):
        raise ValueError('Cord support rings moved')
    write_keys(obj, after)
    return dict(tubes=len(endpoints), maximumSourceProjectionMm=max(gap),
                maximumCorrectionMm=max(shift), maximumTransferResidualMm=max(residual),
                supportRingsExact=True, locallyBentTubes=list(bends))


def check_lcx_motion(obj):
    keys = shape_keys(obj)
    faces = triangles(obj.data)
    def area(points):
        a, b, c = points[faces].transpose(1, 0, 2)
        return np.cross(b - a, c - a)
    rest = area(keys['Basis'].astype(float))
    magnitude = np.linalg.norm(rest, axis=1)
    if np.any(magnitude <= 1e-14):
        raise ValueError('LCX has degenerate triangles')
    ratio = 1.
    for phase in PHASES:
        normal = area(pose(keys, channel_weights(phase)).astype(float))
        if np.any(np.einsum('ij,ij->i', normal, rest) <= 0):
            raise ValueError(f'LCX triangle flips at phase {phase}')
        ratio = min(ratio, float((np.linalg.norm(normal, axis=1) / magnitude).min()))
    return dict(phaseCount=len(PHASES), reversedTriangles=0, minimumAreaRatio=ratio)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('original_lcx_blend', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    baseline, output = args.baseline.resolve(), args.output.resolve()
    if output in (baseline, ROOT / 'assets', ROOT / 'assets/atlas', ROOT / 'public/assets'):
        raise ValueError('Use a separate staging directory')
    asset = json.loads((baseline / 'heart.asset.json').read_text())
    if asset['assetVersion'] != '1.24-anatomy':
        raise ValueError('Expected the 1.24 teaching package')
    output.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.original_lcx_blend.resolve()), load_ui=False, use_scripts=False)
    lcx = repair_lcx_join(max_displacement_mm=.12, roots=tuple(HOST_STATIONS), sliver_tolerance_mm=.007)
    lcx['motion'] = check_lcx_motion(bpy.data.objects[NODE])
    with TemporaryDirectory(dir=output) as temporary:
        library = str(Path(temporary) / 'lcx.blend')
        bpy.data.libraries.write(library, {bpy.data.objects[NODE].data})
        bpy.ops.wm.open_mainfile(filepath=str(baseline / 'heart.blend'), load_ui=False, use_scripts=False)
        with bpy.data.libraries.load(library) as (source, imported):
            imported.meshes = source.meshes
        if len(imported.meshes) != 1:
            raise ValueError('Expected one repaired LCX mesh')
        bpy.data.objects[NODE].data = imported.meshes[0]

    inputs = {o.name: (o, o['structureId'], triangles(o.data), shape_keys(o))
              for o in bpy.context.scene.objects if o.get('structureId') in PARAMETERS}
    if len(inputs) != 5:
        raise ValueError('Expected all five AV leaflets')
    corrected = {name: {key: relieve_leaflet(points, group, key == 'valve_open')
                        for key, points in keys.items()}
                 for name, (_, group, _, keys) in inputs.items()}
    before = tally(inputs, {}, PHASES, channel_weights)
    after = tally(inputs, corrected, PHASES, channel_weights)
    for sid in PARAMETERS:
        if after['totals'][sid]['trianglePairs'] >= before['totals'][sid]['trianglePairs']:
            raise ValueError(f'Crossing count failed to improve: {sid}')
    for name, (obj, _, _, keys) in inputs.items():
        for key, points in keys.items():
            if not np.array_equal(points[::ACROSS], corrected[name][key][::ACROSS]):
                raise ValueError(f'Annular attachment moved: {name}/{key}')
        write_keys(obj, corrected[name])

    cords = {}
    for suffix, sid in [('lv', 'heart.mitral'), ('rv', 'heart.tricuspid')]:
        relevant = {name: row for name, row in inputs.items() if row[1] == sid}
        node = bpy.data.objects[f'heart.chordae_{suffix}__0']
        cords[node.name] = match_chord_ends(node, relevant, corrected, CORD_BENDS[suffix])

    export_package(bpy.context, output / 'heart.glb')
    staged = output / 'heart.asset.json'
    exported = {s['id']: s for s in json.loads(staged.read_text())['structures']}
    asset['assetVersion'] = VERSION
    for structure in asset['structures']:
        sid = structure['id']
        if sid in PARAMETERS or sid.startswith('heart.chordae_') or sid == 'heart.coronary_l':
            structure['bounds'] = exported[sid]['bounds']
        if sid == 'heart.coronary_l':
            part = next(p for p in structure['parts'] if p.get('node') == NODE)
            part['limit'] = ('All five source branches join the circumflex trunk. Proximal and distal '
                             'ports are preserved. The left-main junction remains unresolved.')
    asset['connectionRefinement'].update(
        scope='Local teaching geometry with bounded leaflet and LCX corrections.',
        circumflexBranchRoots=True, circumflexJoinedSourceRoots=5,
        atrioVentricularAnnularRowsPreserved=True, chordalLeafletMotionTransfer=True,
    )
    staged.write_text(json.dumps(asset, indent=2, ensure_ascii=False) + '\n')
    bpy.context.scene['medicalAsset'] = json.dumps(asset, ensure_ascii=False)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output / 'heart.blend'), compress=True)
    report = dict(baselineBlendSha256=hashlib.sha256((baseline / 'heart.blend').read_bytes()).hexdigest(),
                  assetVersion=VERSION, phaseCount=len(PHASES), before=before, after=after,
                  leafletsAnnularRowsExact=True, chordalAttachment=cords, circumflex=lcx)
    (output / 'seam-optimization.json').write_text(json.dumps(report, indent=2) + '\n')
    print('STAGED', output, 'CROSSINGS', before['totals'], after['totals'], 'CORDS', cords, flush=True)


if __name__ == '__main__':
    main()
