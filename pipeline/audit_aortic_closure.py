"""Compare semilunar crossings, fixed attachments and central ray coverage in exported assets.

Blender --background --python audit_aortic_closure.py -- CANDIDATE.glb OUTPUT.json
"""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'pipeline'))
from audit_semilunar_closure import central_rays, channel_weights, coverage, posed, scan, surface
from audit_seam_export import intersection_spans
from refine_aortic_closure import BASE, NAMES
from verify_connection_package import GLB, mesh_names, unchanged


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(path, out):
    old, new = GLB(BASE/'heart.glb'), GLB(path)
    if mesh_names(old) != mesh_names(new):
        raise ValueError('Mesh inventory differs')
    changed = sorted(n for n in mesh_names(old) if not unchanged(old.mesh(n), new.mesh(n)))
    if changed != NAMES:
        raise ValueError(f'Unexpected changed meshes: {changed}')
    before, after = [[g.mesh(n) for n in NAMES] for g in [old, new]]
    w = channel_weights(.47, 'semilunar')
    closed = [posed(m, w) for m in before]
    centers = np.vstack(closed).mean(0)
    orig, axis, radius = central_rays(closed)
    cusp_trees = scan(before, closed)[1]
    aorta = [old.mesh(f'heart.aorta__{k}') for k in range(6)]
    walls = [surface(posed(m, w), m['triangles'])[2] for m in aorta]
    attachments, locked = [], []
    for i, (m, n) in enumerate(zip(before, after)):
        assert np.array_equal(m['triangles'], n['triangles']) and set(n['targets']) == set(m['targets']) | {'aortic_coaptation'}
        p = closed[i]
        near = np.array([min(t[2].find_nearest(Vector(v))[3] for j, t in enumerate(cusp_trees) if i != j) for v in p])*1000
        wall = np.array([min(t.find_nearest(Vector(v))[3] for t in walls) for v in p])*1000
        excursion = np.linalg.norm(m['targets']['valve_open'], axis=1)*1000
        fixed = (near >= 1.5) | (wall <= 2) | (excursion <= 3)
        delta = n['targets']['aortic_coaptation']
        moved = np.any(delta != 0, axis=1)
        assert np.array_equal(m['positions'], n['positions']) and not delta[fixed].any()
        assert all(np.array_equal(v, n['targets'][k]) for k, v in m['targets'].items())
        locked.append(fixed)
        attachments.append(dict(vertices=len(p), moved=int(moved.sum()), protected=int(fixed.sum()),
                                minMovedRootDistanceMm=float(wall[moved].min()),
                                minMovedOpeningExcursionMm=float(excursion[moved].min()),
                                maxMovedOppositeCuspDistanceMm=float(near[moved].max())))
    original = json.loads((ROOT/'qa/semilunar-closure-trials-1.29.json').read_text())['aortic_valve']['rows']
    assert len(original) == len(set(r['phase'] for r in original)) == 300
    rows = []
    for record in original:
        ph = record['phase']
        w = channel_weights(ph, 'semilunar')
        p, q = [[posed(m, w) for m in parts] for parts in [before, after]]
        b, bt = scan(before, p)
        a, at = scan(after, q)
        assert [r['pairs'] for r in b] == [r['pairs'] for r in record['intersections']]
        shift = Vector(np.vstack(p).mean(0)-centers)
        groups = [orig, [v+shift for v in orig]]
        samples = []
        for rays in groups:
            old_mask, new_mask = [coverage(trees, rays, axis) for trees in [bt, at]]
            samples.append(dict(oldUncovered=int((~old_mask).sum()), newUncovered=int((~new_mask).sum()),
                                newlyUncovered=int((old_mask & ~new_mask).sum())))
        disp = [np.linalg.norm(x.astype(float)-y, axis=1)*1000 for x, y in zip(p, q)]
        # Self-query returns both orientations of each non-adjacent triangle pair.
        self_hits = [[len(intersection_spans(t, t))//2 for t in group] for group in [bt, at]]
        rows.append(dict(phase=ph, opening=w['valve_open'], before=b, after=a, centralRays=samples,
                         selfCrossings=self_hits, maxShiftMm=max(float(d.max()) for d in disp),
                         maxFixedShiftMm=max(float(d[lock].max()) for d, lock in zip(disp, locked))))
    result = dict(baseline=digest(BASE/'heart.glb'), candidate=digest(path), changed=changed,
                  unchangedMeshCount=len(mesh_names(old))-len(changed), attachments=attachments,
                  referencePhase=.47, spacingMm=.1, rayCount=len(orig), radiusMm=radius,
                  projections=['original fixed reference disk', 'same disk following baseline cusp centroid'],
                  rows=rows)
    out.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    check(*(Path(s) for s in sys.argv[sys.argv.index('--')+1:]))
