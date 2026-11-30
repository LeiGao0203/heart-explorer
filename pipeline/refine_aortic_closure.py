"""Build a local closed-pose correction on the pinned 1.33 aortic cusp shells.

Run Blender in background with --python this-file -- NEW_OUTPUT_DIRECTORY.
The additive correction fades smoothly to zero by 1% opening.
"""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline'))
from audit_semilunar_closure import channel_weights, posed, scan, surface
from audit_mitral_geometry import GLB
from optimize_seams import export_package, shape_keys
from medical_asset_builder.core import configure_aortic_preview
from verify_connection_package import compact

BASE = ROOT / 'archive/aortic-closure-baseline-1.33'
NAMES = [f'heart.aortic_valve__{i}' for i in range(3)]
PAIRS = [(0, 1), (0, 2), (1, 2)]


def ramp(x):
    t = np.clip(x, 0, 1)
    return t*t*(3-2*t)


def displacement(glb, controls):
    meshes = [glb.mesh(name) for name in NAMES]
    weights = channel_weights(.47, 'semilunar')
    points = [posed(m, weights) for m in meshes]
    trees = scan(meshes, points)[1]
    wall = []
    for k in range(6):
        m = glb.mesh(f'heart.aorta__{k}')
        wall.append(surface(posed(m, weights), m['triangles'])[2])
    xyz = np.vstack(points).astype(float)
    center = xyz.mean(0)
    axis = np.linalg.svd(xyz-center, full_matrices=False)[2][-1]
    # Orient toward the positive superior direction in exported glTF axes.
    if axis[1] < 0:
        axis *= -1
    distances, support = [], []
    for i, p in enumerate(points):
        d = np.array([[t[2].find_nearest(Vector(v))[3]*1000 if j != i else np.inf
                       for j, t in enumerate(trees)] for v in p])
        root = np.array([min(t.find_nearest(Vector(v))[3] for t in wall)*1000 for v in p])
        excursion = np.linalg.norm(meshes[i]['targets']['valve_open'], axis=1)*1000
        support.append(ramp((1.5-d.min(1))/1.2)*ramp((root-2)/1.5)*ramp((excursion-3)/2))
        distances.append(d)
    # Use the actual closed cusp samples to fit the right/noncoronary interface.
    cloud = []
    for i, j in [(1, 2), (2, 1)]:
        for v in points[i][distances[i][:, j] < .45]:
            closest = trees[j][2].find_nearest(Vector(v))[0]
            cloud.append((v + np.array(closest))/2)
    origin = np.mean(cloud, axis=0)
    normal = np.linalg.svd(cloud-origin, full_matrices=False)[2][-1]
    normal *= np.sign((points[1].mean(0)-origin) @ normal)
    # Fixed baseline landmarks at the central junction and commissural end.
    start, end = points[1][215], points[1][385]
    ray = (end-start).copy()
    ray -= axis * (ray @ axis)
    ray /= ray @ ray
    offsets = []
    for i, p in enumerate(points):
        height = (p-center) @ axis * 1000
        slide = np.zeros(len(p))
        for (a, b), (amp, level, side) in zip(PAIRS, controls['pairBands'], strict=True):
            if i in (a, b):
                j = b if i == a else a
                face = ramp((1.65-distances[i][:, j])/1.3)
                slide += (1 if i == a else -1)*amp*face*ramp(.55+side*(height-level)/2.5)
        shift = slide[:, None]*axis
        if i in (1, 2):
            along = (p-start) @ ray
            local = ramp((along-.42)/.36)*ramp((1.9-distances[i][:, 3-i])/1.2)
            sign = 1 if i == 2 else -1
            shift += sign*controls['peripheralMedialShiftMm']*local[:, None]*normal
        offsets.append(shift * support[i][:, None]/1000)
    return meshes, offsets


def main(out):
    hashes = json.loads((BASE/'SHA256.json').read_text())
    for name in ('heart.glb', 'heart.blend', 'heart.asset.json'):
        if hashlib.sha256((BASE/name).read_bytes()).hexdigest() != hashes[name]:
            raise ValueError(f'1.33 baseline changed: {name}')
    controls = json.loads((ROOT/'pipeline/aortic_closure_controls.json').read_text())
    if hashes['heart.glb'] != controls['baseGlbSha256']:
        raise ValueError('Controls do not reference the archived 1.33 export')
    out.mkdir(parents=True, exist_ok=False)
    meshes, offsets = displacement(GLB(BASE/'heart.glb'), controls)
    bpy.ops.wm.open_mainfile(filepath=str(BASE/'heart.blend'), load_ui=False, use_scripts=False)
    for name, mesh, offset in zip(NAMES, meshes, offsets):
        obj = bpy.data.objects[name]
        keys = shape_keys(obj)
        basis = keys['Basis']
        lookup = {tuple(v): j for j, v in enumerate(mesh['positions'].astype('f'))}
        xyz = np.asarray([tuple(obj.matrix_world @ Vector(v)) for v in basis])
        ix = [lookup[tuple(v)] for v in (xyz[:, [0, 2, 1]]*[1, 1, -1]).astype('f')]
        if len(set(ix)) != len(offset):
            raise ValueError('Editable and export cusp vertex identities differ')
        delta = offset[ix][:, [0, 2, 1]]*[1, -1, 1]
        delta = delta @ np.asarray(obj.matrix_world.to_3x3().inverted()).T
        key = obj.shape_key_add(name='aortic_coaptation', from_mix=False)
        key.data.foreach_set('co', (basis+delta).astype('f').ravel())
        configure_aortic_preview(obj)
        obj.data.update()
    asset = json.loads((BASE/'heart.asset.json').read_text())
    asset['assetVersion'] = '1.34-anatomy'
    asset['animation']['channels'] = sorted([*asset['animation']['channels'], 'aortic_coaptation'])
    asset['connectionRefinement']['aorticClosure'] = controls
    bpy.context.scene['medicalAsset'] = json.dumps(asset, ensure_ascii=False)
    export_package(bpy.context, out/'heart.glb')
    compact(out/'heart.glb')
    (out/'heart.asset.json').write_text(json.dumps(asset, indent=2, ensure_ascii=False)+'\n')
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(out/'heart.blend'), compress=True)


if __name__ == '__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve())
