"""Measure 12 tracked through-interface sections and compare central projected polygons.

python3 pipeline/audit_aortic_sections.py CANDIDATE.glb OUTPUT.json
"""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from shapely import get_parts, linestrings, polygonize, polygons, union_all
from shapely.affinity import translate
from shapely.geometry import Point, Polygon

from audit_mitral_geometry import GLB
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'addon/medical_asset_builder'))
from cardiac_cycle import channel_weights

PAIRS = [(0, 1), (0, 2), (1, 2)]
# On the first cusp of each pair: nearest triple junction, farthest contacting
# commissural vertex within 0.45 mm of the other cusp in the closed baseline.
LANDMARKS = [(454, 378), (454, 432), (215, 385)]
STATIONS = [.2, .4, .6, .8]


def position(mesh, weights):
    p = mesh['positions'].copy()
    for key, delta in mesh['targets'].items():
        p += weights[key]*delta
    return p.astype('f').astype(float)


def cut(points, faces, origin, normal, axes):
    p = (points-origin)*1000
    tri = p[faces]
    dist = tri @ normal
    selected = (dist.min(1) < 0) & (dist.max(1) > 0)
    if not selected.any():
        return Polygon()
    tri, dist = tri[selected], dist[selected]
    end, end_dist = np.roll(tri, -1, axis=1), np.roll(dist, -1, axis=1)
    crossing = (dist < 0) != (end_dist < 0)
    hits = tri[crossing] + (end-tri)[crossing]*(dist[crossing]/(dist-end_dist)[crossing])[:, None]
    lines = linestrings(np.round(hits @ axes.T, 6).reshape(-1, 2, 2))
    section = union_all(get_parts(polygonize(get_parts(union_all(lines)))))
    if section.is_empty or not section.is_valid:
        raise ValueError('Invalid or missing section')
    return section


def sections(points, tracked, faces, axis):
    data = []
    for (a, b), (first, last) in zip(PAIRS, LANDMARKS):
        start, end = tracked[a][[first, last]]
        travel = end-start
        travel -= axis*(travel @ axis)
        travel /= np.linalg.norm(travel)
        axes = np.stack([np.cross(axis, travel), axis])
        for station in STATIONS:
            origin = start*(1-station)+end*station
            u, v = [cut(points[i], faces[i], origin, travel, axes) for i in [a, b]]
            joint = u.intersection(v)
            components = [part for part in get_parts(joint) if not part.is_empty]
            width = max((part.bounds[3]-part.bounds[1] for part in components), default=0.)
            gap = None if u.is_empty or v.is_empty else u.distance(v)
            data.append([gap, len(components), width])
    return data


def footprint(points, faces, center, axes):
    patches = [polygons((((p-center)*1000) @ axes.T)[f]) for p, f in zip(points, faces)]
    return union_all(np.concatenate(patches))


def run(candidate, out):
    base = ROOT/'archive/aortic-closure-baseline-1.33/heart.glb'
    if hashlib.sha256(base.read_bytes()).hexdigest() != 'cc5d3b72c9dbf60ad782e79b97e73ec2354c6688d0cb1ae10a8df606baa3520b':
        raise ValueError('Section landmarks require the fixed 1.33 vertex identities')
    groups = [[g.mesh(f'heart.aortic_valve__{i}') for i in range(3)] for g in [GLB(base), GLB(candidate)]]
    faces = [m['triangles'] for m in groups[0]]
    assert all(np.array_equal(f, m['triangles']) for f, m in zip(faces, groups[1]))
    xyz = np.vstack([position(m, channel_weights(.47, 'semilunar')) for m in groups[0]])
    center = xyz.mean(0)
    axes = np.linalg.svd(xyz-center, full_matrices=False)[2]
    radius = .30*np.ptp((xyz-center) @ axes[:2].T, axis=0).min()*1000
    disk = Point(0, 0).buffer(radius, quad_segs=256)
    rows = []
    refs = json.loads((ROOT/'qa/semilunar-closure-trials-1.29.json').read_text())['aortic_valve']['rows']
    for row in refs:
        ph = row['phase']
        w = channel_weights(ph, 'semilunar')
        old, new = [[position(m, w) for m in group] for group in groups]
        record = dict(phase=ph, opening=w['valve_open'])
        record['before'], record['after'] = [sections(p, old, faces, axes[2]) for p in [old, new]]
        silhouettes = [footprint(p, faces, center, axes[:2]) for p in [old, new]]
        shift = ((np.vstack(old).mean(0)-center)*1000) @ axes[:2].T
        record['newlyUncoveredPolygonMm2'] = [silhouettes[0].difference(silhouettes[1]).intersection(region).area
                                               for region in [disk, translate(disk, *shift)]]
        rows.append(record)
    out.write_text(json.dumps(dict(candidate=hashlib.sha256(candidate.read_bytes()).hexdigest(),
                                   pairOrder=PAIRS, fractions=STATIONS, baselineLandmarks=LANDMARKS,
                                   fields=['minimumGapMm', 'contactComponents', 'longestComponentAxialSpanMm'],
                                   polygonDomain='1024-sided central disk, fixed and centroid-following',
                                   rows=rows), indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    run(*(Path(s) for s in sys.argv[1:]))
