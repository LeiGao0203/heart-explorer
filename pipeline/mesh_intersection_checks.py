"""Confirm transverse intersections after a BVH broad phase.

Coplanar contact and shared edges are excluded. This is a geometric diagnostic,
not a universal collision certificate; distances below one micrometre are ignored.
"""
from mathutils import Vector
from mathutils.geometry import intersect_ray_tri


def crossing_span(points, first, second, tolerance=1e-7):
    if any((points[a]-points[b]).length < tolerance for a in first for b in second):
        return 0.
    hits = []
    for edge_face, target in [(first, second), (second, first)]:
        triangle = [points[i] for i in target]
        ids = list(edge_face)
        for a, b in zip(ids, ids[1:]+ids[:1]):
            direction = points[b]-points[a]
            if direction.length < tolerance:
                continue
            hit = intersect_ray_tri(*triangle, direction, points[a], True)
            if hit is not None and tolerance < (hit-points[a]).dot(direction.normalized()) < direction.length-tolerance:
                hits.append(hit)
    return max(((a-b).length for a in hits for b in hits), default=0.)
