"""Local clearance for the authored AV leaflet shells in the curated Blender scene."""

from itertools import combinations

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

# Each authored leaflet is a pair of structured sheets with matching vertices.
AROUND, ACROSS = 65, 25
LAYER = AROUND * ACROSS
PARAMETERS = {
    'heart.mitral': dict(minimum=.40, commissure_width=.18, free_edge=.90),
    'heart.tricuspid': dict(minimum=.24, commissure_width=.19, free_edge=.75),
}
OPEN_RELIEF_MM = .15
CHECK_PHASES = sorted(set(np.linspace(0, 1, 101).tolist() + [.065, .118, .165, .335, .557, .566, .775, .78]))


def coordinates(data):
    values = np.empty(len(data) * 3, dtype=np.float32)
    data.foreach_get('co', values)
    return values.reshape(-1, 3)


def triangles(mesh):
    mesh.calc_loop_triangles()
    indices = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get('vertices', indices)
    return indices.reshape(-1, 3)


def smooth(value):
    value = np.clip(value, 0, 1)
    return value * value * (3 - 2 * value)


def leaflet_inputs(objects):
    result = {}
    for obj in objects:
        group = obj.get('structureId')
        if group not in PARAMETERS:
            continue
        keys = {key.name: coordinates(key.data) for key in obj.data.shape_keys.key_blocks}
        basis = keys['Basis']
        if len(basis) != 2 * LAYER or any(len(key) != len(basis) for key in keys.values()):
            raise ValueError(f'Sheet topology changed: {obj.name}')
        offset = basis[LAYER:] - basis[:LAYER]
        measured = np.linalg.norm(offset, axis=1)
        expected = .00045 if group == 'heart.mitral' else .00032
        if np.max(np.abs(measured - expected)) > 2e-7 or np.max(np.linalg.norm(offset-offset[0], axis=1)) > 2e-7:
            raise ValueError(f'Unrecognized source shell pairing: {obj.name}')
        if 'valve_open' not in keys:
            raise ValueError(f'Missing opening target: {obj.name}')
        result[obj.name] = (obj, group, triangles(obj.data), keys)
    if len(result) != 5:
        raise ValueError('Expected two mitral and three tricuspid leaflets')
    return result


def relief(keys, group):
    # Curve coordinates come from the verified authoring topology. Across=0
    # is the annular attachment. At either end of Around is a commissure.
    around = np.repeat(np.linspace(0, 1, AROUND), ACROSS)
    across = np.tile(np.linspace(0, 1, ACROSS), AROUND)
    seam_distance = np.minimum(around, 1-around)
    settings = PARAMETERS[group]
    corner = (1-smooth(seam_distance/settings['commissure_width']))*smooth(across/.30)
    free_edge = settings['free_edge']*smooth((across-.76)/.24)
    thickness_factor = (1-(1-settings['minimum'])*np.maximum(corner, free_edge))[:, None]
    opening_weight = (1-smooth(seam_distance/.05))*smooth(across/.30)
    toward_interior = np.where(around < .5, 1., -1.)
    result = {}
    for name, source in keys.items():
        p = source.astype(np.float64)
        middle = (p[:LAYER]+p[LAYER:])/2
        half_thickness = (p[LAYER:]-p[:LAYER])/2*thickness_factor
        if name == 'valve_open':
            # Pull only the opening target away from its neighbouring shell.
            # The closed mid-surfaces and all annular rows retain their positions.
            tangent = np.gradient(middle.reshape(AROUND, ACROSS, 3), axis=0).reshape(LAYER, 3)
            tangent /= np.maximum(np.linalg.norm(tangent, axis=1), 1e-9)[:, None]
            middle += tangent*(toward_interior*opening_weight*OPEN_RELIEF_MM/1000)[:, None]
        updated = np.concatenate([middle-half_thickness, middle+half_thickness]).astype(np.float32)
        updated[::ACROSS] = source[::ACROSS]
        if not np.isfinite(updated).all():
            raise ValueError(f'Nonfinite leaflet coordinates in {name}')
        result[name] = updated
    return result


def intersection_spans(first, second, away_from=None):
    """Confirm cross-surface segments in mm after Blender's BVH query."""
    pa, fa, ta = first
    pb, fb, tb = second
    pairs = np.asarray(ta.overlap(tb), dtype=int)
    if not pairs.size:
        return np.empty(0)
    a = pa[fa[pairs[:, 0]]].astype(np.float64)*1000
    b = pb[fb[pairs[:, 1]]].astype(np.float64)*1000
    shared = np.any(np.linalg.norm(a[:, :, None]-b[:, None, :], axis=-1) <= .0001, axis=(1, 2))
    hits, valid = [], []
    # Test all three finite edge segments in both directions. Coplanar
    # overlaps and shared vertices are outside this crossing metric.
    for edges, target in [(a, b), (b, a)]:
        start = edges
        direction = np.roll(edges, -1, axis=1)-edges
        e1 = target[:, 1]-target[:, 0]
        e2 = target[:, 2]-target[:, 0]
        p = np.cross(direction, e2[:, None])
        det = np.einsum('nij,nj->ni', p, e1)
        nonparallel = np.abs(det)>1e-10
        inv = np.divide(1., det, out=np.zeros_like(det), where=nonparallel)
        offset = start-target[:, :1]
        u = inv*np.einsum('nij,nij->ni', offset, p)
        q = np.cross(offset, e1[:, None])
        v = inv*np.einsum('nij,nij->ni', q, direction)
        t = inv*np.einsum('nij,nj->ni', q, e2)
        good = nonparallel & (u >= -1e-7) & (v >= -1e-7) & (u+v <= 1+1e-7) & (t >= -1e-7) & (t <= 1+1e-7)
        hits.append(start+t[:, :, None]*direction)
        valid.append(good)
    hits = np.concatenate(hits, axis=1)
    valid = np.concatenate(valid, axis=1)
    lengths = np.zeros(len(a))
    midpoints = np.zeros((len(a),3)) if away_from is not None else None
    for i, j in combinations(range(6), 2):
        distance = np.linalg.norm(hits[:, i]-hits[:, j], axis=1)
        keep = (distance > lengths) & valid[:, i] & valid[:, j] & ~shared
        lengths[keep] = distance[keep]
        if midpoints is not None:
            midpoints[keep] = (hits[keep,i]+hits[keep,j])/2
    confirmed = lengths > .01
    if away_from is not None:
        confirmed &= np.linalg.norm(midpoints-away_from*1000, axis=1)>1
    return lengths[confirmed]


def pose(keys, weights):
    basis = keys['Basis']
    points = basis.copy()
    for name, target in keys.items():
        weight = weights.get(name, 0)
        if name != 'Basis' and weight:
            points += (target-basis)*weight
    return points


def tally(inputs, replacement, phases, channel_weights):
    totals = {}
    per_phase = []
    for phase in phases:
        groups = {group: [] for group in PARAMETERS}
        weights = channel_weights(float(phase), 'av')
        for name, (_, group, faces, keys) in inputs.items():
            points = pose(replacement.get(name, keys), weights)
            tree = BVHTree.FromPolygons(points, faces, all_triangles=True)
            groups[group].append((points, faces, tree))
        row = dict(phase=float(phase))
        for group, members in groups.items():
            lengths = np.concatenate([intersection_spans(a,b) for a,b in combinations(members,2)])
            result = dict(trianglePairs=len(lengths), summedSpanMm=float(lengths.sum()),
                          longestSpanMm=float(lengths.max(initial=0)))
            row[group] = result
            total = totals.setdefault(group, dict(trianglePairs=0,summedSpanMm=0.,longestSpanMm=0.))
            total['trianglePairs'] += result['trianglePairs']
            total['summedSpanMm'] += result['summedSpanMm']
            total['longestSpanMm'] = max(total['longestSpanMm'],result['longestSpanMm'])
        per_phase.append(row)
    return dict(totals=totals, phases=per_phase)


def apply_av_clearance(objects, channel_weights):
    inputs = leaflet_inputs(objects)
    changed = {name: relief(keys, group) for name, (_,group,_,keys) in inputs.items()}
    before = tally(inputs, {}, CHECK_PHASES, channel_weights)
    after = tally(inputs, changed, CHECK_PHASES, channel_weights)
    preservation = {}
    for name, (obj, group, _, keys) in inputs.items():
        updated = changed[name]
        if not all(np.array_equal(updated[key][::ACROSS],data[::ACROSS]) for key,data in keys.items()):
            raise ValueError(f'Annular coordinates changed: {name}')
        maximum = max(float(np.linalg.norm(p-keys[key],axis=1).max()) for key,p in updated.items())
        if maximum > .0004:
            raise ValueError(f'Leaflet adjustment exceeds 0.4 mm: {name}')
        for key,data in updated.items():
            obj.data.shape_keys.key_blocks[key].data.foreach_set('co',data.ravel())
        obj.data.vertices.foreach_set('co',updated['Basis'].ravel())
        obj.data.update()
        preservation[name] = dict(annularRowsExactInEveryTarget=True, maximumTargetChangeMm=maximum*1000)
    for group in PARAMETERS:
        old,new=before['totals'][group],after['totals'][group]
        if new['trianglePairs'] >= old['trianglePairs'] or new['summedSpanMm'] >= old['summedSpanMm']:
            raise ValueError(f'AV overlap score did not improve: {group}')
    return dict(test='Cross-surface triangle intersections >0.01 mm; not a penetration-depth or sealing measurement.',
                poseCount=len(CHECK_PHASES), openCommissureReliefMm=OPEN_RELIEF_MM,
                settings=PARAMETERS, preserved=preservation, before=before, after=after)
