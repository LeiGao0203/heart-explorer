#!/usr/bin/env python3
"""Read-only geometric baseline for the exported teaching mitral valve.

Requires Python 3, NumPy, SciPy and Node (to evaluate the actual src/cycle.js).
Only the requested JSON report is written; GLB, Blend and product code are read-only.

Examples:
  python3 pipeline/audit_mitral_geometry.py
  python3 pipeline/audit_mitral_geometry.py --candidate /path/to/heart.asset.json

For the audited 1.24 through 1.34 anatomy packages, the no-argument default compares
archive/connection-refinement-baseline/heart.asset.json with the active package
and writes qa/mitral-geometry-refined.json, preserving the old baseline report.
An explicit --asset remains strict and never substitutes another input.

The current authored leaflets are closed, two-layer 64-by-24 sheets, not open
surface meshes. Their documented construction is in the archived
anatomy_supplement.py:sheet / add_supplement. This tool validates that topology
before identifying hinge and free-edge samples. Candidates must retain the
baseline indexed topology and its known sheet boundary parameterization. This
is not a general anatomical boundary detector for remeshed valves. Distances below
are unsigned mesh diagnostics, not clinical coaptation or anatomical errors.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from itertools import combinations
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LEAFLETS = ('heart.mitral__anterior', 'heart.mitral__posterior')
DTYPES = {5120: '<i1', 5121: '<u1', 5122: '<i2', 5123: '<u2',
          5125: '<u4', 5126: '<f4'}
WIDTHS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4,
          'MAT2': 4, 'MAT3': 9, 'MAT4': 16}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class GLB:
    def __init__(self, path):
        self.path = Path(path).resolve()
        raw = self.path.read_bytes()
        if len(raw) < 20 or raw[:4] != b'glTF':
            raise ValueError('Not a GLB file: ' + str(path))
        _, version, length = struct.unpack_from('<III', raw)
        if version != 2 or length != len(raw):
            raise ValueError('Invalid GLB version or length')
        offset, self.doc, self.binary = 12, None, None
        while offset < len(raw):
            size, kind = struct.unpack_from('<II', raw, offset)
            payload = raw[offset + 8:offset + 8 + size]
            if len(payload) != size:
                raise ValueError('Truncated GLB chunk')
            if kind == 0x4E4F534A:
                self.doc = json.loads(payload)
            elif kind == 0x004E4942:
                self.binary = payload
            offset += size + 8
        if self.doc is None or self.binary is None:
            raise ValueError('GLB needs JSON and embedded BIN chunks')
        self.cache = {}

    def block(self, view_id, offset, count, dtype, width, stride=None):
        view = self.doc['bufferViews'][view_id]
        if view.get('buffer', 0) != 0:
            raise ValueError('External buffers are not supported')
        dtype = np.dtype(dtype)
        stride = stride or view.get('byteStride', dtype.itemsize * width)
        end = offset + (count - 1) * stride + dtype.itemsize * width if count else offset
        if offset < 0 or end > view['byteLength']:
            raise ValueError('Accessor exceeds its bufferView')
        return np.ndarray((count, width), dtype=dtype, buffer=self.binary,
                          offset=view.get('byteOffset', 0) + offset,
                          strides=(stride, dtype.itemsize)).copy()

    def accessor(self, index):
        if index in self.cache:
            return self.cache[index]
        a = self.doc['accessors'][index]
        width, dtype = WIDTHS[a['type']], DTYPES[a['componentType']]
        values = self.block(a['bufferView'], a.get('byteOffset', 0),
                            a['count'], dtype, width) if 'bufferView' in a else np.zeros((a['count'], width), dtype=dtype)
        if 'sparse' in a:
            s = a['sparse']
            if s['indices']['componentType'] not in (5121, 5123, 5125):
                raise ValueError('Sparse indices must use an unsigned integer type')
            indices = self.block(s['indices']['bufferView'], s['indices'].get('byteOffset', 0),
                                 s['count'], DTYPES[s['indices']['componentType']], 1).reshape(-1)
            if np.any(indices < 0) or np.any(indices >= a['count']) or np.any(indices[1:] <= indices[:-1]):
                raise ValueError('Invalid sparse indices')
            sparse = self.block(s['values']['bufferView'], s['values'].get('byteOffset', 0),
                                s['count'], dtype, width)
            values[indices] = sparse
        if a.get('normalized') and a['componentType'] != 5126:
            info = np.iinfo(values.dtype)
            values = values.astype(np.float64) / info.max
            if info.min < 0:
                values = np.maximum(values, -1.)
        if a['type'] == 'SCALAR':
            values = values.reshape(-1)
        if not np.isfinite(values).all():
            raise ValueError('Nonfinite GLB accessor: ' + str(index))
        self.cache[index] = values
        return values

    def mesh(self, name):
        nodes = [n for n in self.doc.get('nodes', []) if n.get('name') == name]
        if len(nodes) != 1:
            raise ValueError('Need exactly one node named ' + name)
        node = nodes[0]
        if (node.get('translation', [0, 0, 0]) != [0, 0, 0] or
                node.get('rotation', [0, 0, 0, 1]) != [0, 0, 0, 1] or
                node.get('scale', [1, 1, 1]) != [1, 1, 1] or
                ('matrix' in node and not np.allclose(np.array(node['matrix']).reshape(4, 4), np.eye(4)))):
            raise ValueError('Audit requires baked common-coordinate nodes: ' + name)
        # Ancestor transforms are also rejected; checking only this node would
        # silently measure a different space in a future candidate export.
        index = self.doc['nodes'].index(node)
        frontier = [index]
        visited = set()
        while frontier:
            child = frontier.pop()
            if child in visited:
                raise ValueError('Cyclic or multiply parented node hierarchy unsupported: ' + name)
            visited.add(child)
            for parent in self.doc['nodes']:
                if child not in parent.get('children', []):
                    continue
                transform_keys = {'matrix', 'translation', 'rotation', 'scale'} & parent.keys()
                if transform_keys:
                    raise ValueError('Transformed ancestor unsupported: ' + name)
                frontier.append(self.doc['nodes'].index(parent))
        mesh = self.doc['meshes'][node['mesh']]
        if any(abs(float(v)) > 1e-12 for v in mesh.get('weights', []) + node.get('weights', [])):
            raise ValueError('Nonzero default morph weights unsupported: ' + name)
        keys = mesh.get('extras', {}).get('targetNames', [])
        positions, triangles, targets, count = [], [], {k: [] for k in keys}, 0
        for primitive in mesh['primitives']:
            if primitive.get('mode', 4) != 4:
                raise ValueError('Only triangle primitives supported')
            p = self.accessor(primitive['attributes']['POSITION']).astype(np.float64)
            indices = self.accessor(primitive['indices']) if 'indices' in primitive else np.arange(len(p))
            positions.append(p)
            triangles.append(indices.reshape(-1, 3).astype(np.int64) + count)
            if len(primitive.get('targets', [])) != len(keys):
                raise ValueError('Morph target names/count differ: ' + name)
            for key, target in zip(keys, primitive.get('targets', [])):
                targets[key].append(self.accessor(target['POSITION']).astype(np.float64) if 'POSITION' in target else np.zeros_like(p))
            count += len(p)
        p, tri = np.concatenate(positions), np.concatenate(triangles)
        targets = {k: np.concatenate(v) for k, v in targets.items()}
        if np.any(tri < 0) or np.any(tri >= len(p)):
            raise ValueError('Triangle index out of range')
        return {'name': name, 'positions': p, 'triangles': tri, 'targets': targets,
                'sourceName': node.get('extras', {}).get('sourceName')}


def summarize(values):
    a = np.asarray(values, dtype=float).reshape(-1)
    if not len(a):
        return None
    return {'samples': int(len(a)), 'min': float(a.min()), 'median': float(np.median(a)),
            'p95': float(np.percentile(a, 95)), 'max': float(a.max()),
            'rms': float(np.sqrt(np.mean(a * a)))}


def pose(mesh, weights):
    result = mesh['positions'].copy()
    for key, value in weights.items():
        if abs(value) > 1e-15:
            if (key == 'chord_fan_open' or key.startswith('chord_root_bend_')) and key not in mesh['targets']:
                continue  # Optional per-chord routing target on the RV assembly.
            if key not in mesh['targets']:
                raise ValueError(f'Missing moving channel {key} on {mesh["name"]}')
            result += mesh['targets'][key] * value
    return result


def weld(mesh):
    # Exporter seam duplicates have exact equal positions. Do not tolerance-weld
    # nearby actual vertices or the very narrow authored commissural strips.
    p, first, inverse = np.unique(mesh['positions'], axis=0, return_index=True, return_inverse=True)
    targets = {}
    for key, values in mesh['targets'].items():
        if np.max(np.abs(values - values[first][inverse])) > 2e-8:
            raise ValueError('Morph discontinuity across exact rest-position duplicates: ' + key)
        targets[key] = values[first]
    return {**mesh, 'positions': p, 'triangles': inverse[mesh['triangles']], 'targets': targets,
            'exportedVertices': len(mesh['positions']),
            'sourceFirstIndices': first, 'sourceToWelded': inverse}


def topology_signature(mesh):
    triangles = np.sort(mesh['triangles'], axis=1)
    triangles = triangles[np.lexsort(triangles.T[::-1])]
    return hashlib.sha256(struct.pack('<QQ', len(mesh['positions']), len(triangles)) +
                          triangles.astype('<u8').tobytes()).hexdigest()


def authored_quad_lineage(mesh, nu, nv):
    """Prove indexed source-sheet cells while allowing their diagonal choice.

    The source authoring stores two row-major layers followed by no extra
    vertices. Every original quad must be covered by exactly two distinct
    triangles using those four corner identities. This does not allow a remesh.
    """
    count = (nu + 1) * (nv + 1)
    if len(mesh['positions']) != count * 2:
        raise ValueError('Authored quad lineage needs unchanged exported vertex count/order')
    quads = []
    for layer in (0, count):
        for i in range(nu):
            for j in range(nv):
                v = layer + i * (nv + 1) + j
                quads.append((v, v + nv + 1, v + nv + 2, v + 1))
    border = ([i * (nv + 1) for i in range(nu + 1)] +
              [nu * (nv + 1) + j for j in range(1, nv + 1)] +
              [i * (nv + 1) + nv for i in range(nu - 1, -1, -1)] + list(range(nv - 1, 0, -1)))
    quads += [(x, y, y + count, x + count) for x, y in zip(border, border[1:] + border[:1])]
    lookup = {tuple(sorted(tri)): i for i, quad in enumerate(quads) for tri in combinations(quad, 3)}
    found = [[] for _ in quads]
    for triangle in mesh['triangles']:
        key = tuple(sorted(int(v) for v in triangle))
        if key not in lookup:
            raise ValueError('Triangle leaves its original authored quad cell')
        found[lookup[key]].append(key)
    if any(len(rows) != 2 or rows[0] == rows[1] or len(set(rows[0]) | set(rows[1])) != 4 for rows in found):
        raise ValueError('Authored quad is not covered exactly once by two triangles')
    return {'verified': True, 'quadCells': len(quads), 'triangles': len(mesh['triangles']),
            'vertexOrder': 'Original row-major two-layer sheet; only quad diagonals may differ'}


def boundary(triangles):
    counts = Counter(tuple(sorted((int(a), int(b)))) for tri in triangles for a, b in zip(tri, np.roll(tri, -1)))
    edges = [e for e, n in counts.items() if n == 1]
    graph = {}
    for a, b in edges:
        graph.setdefault(a, []).append(b)
        graph.setdefault(b, []).append(a)
    return counts, graph


def sheet_edges(mesh, axis, thickness, nu, nv, pairing_reference=None, thickness_range=None, maximum_shift_mm=None):
    p, tri, d = mesh['positions'], mesh['triangles'], mesh['targets'].get('valve_open')
    if d is None:
        raise ValueError('Missing valve_open channel')
    if pairing_reference is None:
        from scipy.spatial import cKDTree
        distance, partner = cKDTree(p).query(p - axis * thickness)
        upper = distance < 2e-8
    else:
        reference_mesh, reference_edge = pairing_reference
        old_upper = reference_edge['upper']
        old_lower = reference_edge['partner'][old_upper]
        upper_ids = mesh['sourceToWelded'][reference_mesh['sourceFirstIndices'][old_upper]]
        lower_ids = mesh['sourceToWelded'][reference_mesh['sourceFirstIndices'][old_lower]]
        if len(np.unique(upper_ids)) != len(old_upper) or len(np.unique(lower_ids)) != len(old_lower):
            raise ValueError('Candidate changes the reference layer vertex identities')
        upper = np.zeros(len(p), dtype=bool)
        upper[upper_ids] = True
        partner = np.arange(len(p))
        partner[upper_ids], partner[lower_ids] = lower_ids, upper_ids
        vector = p[upper_ids] - p[lower_ids]
        actual_thickness = vector @ axis
        residual = np.linalg.norm(vector - actual_thickness[:, None] * axis, axis=1)
        low, high = thickness_range
        if np.any(residual > 2e-8) or np.any(actual_thickness < low - 2e-8) or np.any(actual_thickness > high + 2e-8):
            raise ValueError('Candidate paired layers leave the declared thickness interval or unchanged sheet-normal direction')
        mid_delta = ((p[upper_ids] + p[lower_ids]) * .5 -
                     (reference_mesh['positions'][old_upper] + reference_mesh['positions'][old_lower]) * .5)
        if maximum_shift_mm is not None and np.linalg.norm(mid_delta, axis=1).max() > maximum_shift_mm / 1000 + 2e-8:
            raise ValueError('Candidate exceeds the declared rest midsurface displacement')
        distance = np.zeros(len(p))
        distance[upper_ids] = residual
    expected = (nu + 1) * (nv + 1)
    if upper.sum() != expected or len(p) != expected * 2:
        raise ValueError(f'Unsupported paired sheet layout on {mesh["name"]}: {upper.sum()} upper / {len(p)} total; expected {expected} / {expected * 2}')
    if np.any(upper[partner[upper]]) or len(np.unique(partner[upper])) != expected:
        raise ValueError('Paired sheet layers must have a one-to-one upper/lower mapping')
    top = tri[np.all(upper[tri], axis=1)]
    if len(top) != nu * nv * 2:
        raise ValueError('Unsupported single-layer triangle count')
    counts, graph = boundary(top)
    if set(top.reshape(-1)) != set(np.flatnonzero(upper)) or any(n > 2 for n in counts.values()):
        raise ValueError('Single-layer faces must cover the layer without nonmanifold edges')
    if expected - len(counts) + len(top) != 1:
        raise ValueError('Single-layer sheet must have disk Euler characteristic')
    if len(graph) != 2 * (nu + nv) or any(len(v) != 2 for v in graph.values()):
        raise ValueError('Unsupported single-layer perimeter')
    loop, previous, current = [], None, min(graph)
    while current not in loop:
        loop.append(current)
        nxt = sorted(v for v in graph[current] if v != previous)[0]
        previous, current = current, nxt
    if current != loop[0] or len(loop) != len(graph):
        raise ValueError('Single-layer perimeter is not one simple cycle')
    fixed = np.linalg.norm(d[loop], axis=1) < 1e-8
    starts = [i for i in range(len(loop)) if fixed[i] and not fixed[i - 1]]
    if len(starts) != 1 or int(fixed.sum()) != nu + 1:
        raise ValueError('Unsupported hinge: zero-opening perimeter vertices must form one contiguous root')
    k = starts[0]
    loop = loop[k:] + loop[:k]
    if not np.all(np.linalg.norm(d[loop[:nu + 1]], axis=1) < 1e-8):
        raise ValueError('Hinge ordering failed')
    hinge = np.asarray(loop[:nu + 1], dtype=int)
    other = [int(hinge[-1])] + loop[nu + 1:] + [int(hinge[0])]
    free = np.asarray(other[nv:-nv], dtype=int)
    if len(free) != nu + 1:
        raise ValueError('Unsupported commissural-strip topology')
    upper_ids = np.flatnonzero(upper)
    mid = (p + p[partner]) * .5
    # Only upper-layer entries have valid lower partners. Restrict all midpoint
    # calculations to those entries; lower-side nearest matches are irrelevant.
    return {'hinge': hinge, 'free': free, 'upper': upper_ids, 'partner': partner,
            'triangles': top, 'midRest': mid,
            'layout': {'longitudinalSegments': nu, 'radialSegments': nv,
                       'singleLayerVertices': int(upper.sum()), 'perimeterVertices': len(graph),
                       'hingeSamples': len(hinge), 'freeEdgeSamples': len(free),
                       'pairingMaximumErrorMm': float(distance[upper].max() * 1000),
                       'authoredShellThicknessMm': thickness * 1000 if pairing_reference is None else None,
                       'measuredDisplayThicknessMm': summarize(((p[upper_ids] - p[partner[upper_ids]]) @ axis) * 1000),
                       'referenceRestMidsurfaceChangeMm': summarize(np.linalg.norm(mid_delta, axis=1) * 1000) if pairing_reference else None,
                       'pairingMethod': 'Reference-index layer pairs, checked one-to-one with declared normal and thickness interval' if pairing_reference else 'Uniform-normal-offset layer pairs'}}


def midsurface(mesh, edges, weights):
    points = pose(mesh, weights)
    return (points + points[edges['partner']]) * .5


def resample(polyline, n=201, trim=.05):
    lengths = np.r_[0., np.cumsum(np.linalg.norm(np.diff(polyline, axis=0), axis=1))]
    if lengths[-1] <= 0:
        raise ValueError('Collapsed free-edge polyline')
    s = np.linspace(trim * lengths[-1], (1 - trim) * lengths[-1], n)
    return np.column_stack([np.interp(s, lengths, polyline[:, i]) for i in range(3)])


def point_polyline_distance(points, line):
    a, ab = line[:-1], np.diff(line, axis=0)
    denom = np.einsum('ij,ij->i', ab, ab)
    t = np.einsum('psj,sj->ps', points[:, None, :] - a, ab) / np.maximum(denom, 1e-30)
    closest = a + np.clip(t, 0, 1)[..., None] * ab
    return np.linalg.norm(points[:, None, :] - closest, axis=2).min(axis=1)


def edge_distance(first, second):
    return {'anteriorToPosteriorMm': summarize(point_polyline_distance(resample(first), second) * 1000),
            'posteriorToAnteriorMm': summarize(point_polyline_distance(resample(second), first) * 1000),
            'symmetricMm': summarize(np.r_[point_polyline_distance(resample(first), second),
                                          point_polyline_distance(resample(second), first)] * 1000)}


def triangle_binding(points, mesh):
    """Exact brute-force closest point to every LV triangle at rest.

    Returned barycentric bindings follow the same triangles through the morphs.
    No nearest-centroid approximation or clinical attachment threshold is used.
    """
    triangles = mesh['positions'][mesh['triangles']]
    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    ab, ac = b - a, c - a
    d00 = np.einsum('ij,ij->i', ab, ab)
    d01 = np.einsum('ij,ij->i', ab, ac)
    d11 = np.einsum('ij,ij->i', ac, ac)
    denom = d00 * d11 - d01 * d01
    valid = denom > 1e-30
    bindings, weights, gaps = [], [], []
    for point in points:
        ap = point - a
        d20, d21 = np.einsum('ij,ij->i', ap, ab), np.einsum('ij,ij->i', ap, ac)
        u = np.zeros_like(denom)
        v = np.zeros_like(denom)
        np.divide(d11 * d20 - d01 * d21, denom, out=u, where=valid)
        np.divide(d00 * d21 - d01 * d20, denom, out=v, where=valid)
        bary = np.column_stack((1 - u - v, u, v))
        projected = np.einsum('ti,tij->tj', bary, triangles)
        distance = np.linalg.norm(projected - point, axis=1)
        distance[~(valid & np.all(bary >= -1e-12, axis=1))] = np.inf
        best = int(np.argmin(distance))
        best_distance, best_bary = distance[best], bary[best]
        for i, j in ((0, 1), (1, 2), (2, 0)):
            edge = triangles[:, j] - triangles[:, i]
            norm = np.einsum('ij,ij->i', edge, edge)
            t = np.clip(np.einsum('ij,ij->i', point - triangles[:, i], edge) / np.maximum(norm, 1e-30), 0, 1)
            nearest = triangles[:, i] + t[:, None] * edge
            dist = np.linalg.norm(nearest - point, axis=1)
            k = int(np.argmin(dist))
            if dist[k] < best_distance:
                best, best_distance = k, dist[k]
                best_bary = np.zeros(3)
                best_bary[i], best_bary[j] = 1 - t[k], t[k]
        bindings.append(best)
        weights.append(best_bary)
        gaps.append(best_distance)
    return np.asarray(bindings), np.asarray(weights), np.asarray(gaps)


def cycle_samples(count):
    named = {'atrialMid': .065, 'isovolumicContractionMid': .165,
             'ejectionMid': .335, 'isovolumicRelaxationMid': .51, 'fillingMid': .775}
    phases = sorted(set([float(p) for p in np.linspace(0, 1, count)] + list(named.values())))
    module = ROOT / 'src/cycle.js'
    javascript = ('import {cycleState,channelWeights,mitralInspectionPhases} from ' + json.dumps(module.as_uri()) + ';'
                  'let named=' + json.dumps(named) + ';named.inspectionOpen=mitralInspectionPhases.open;'
                  'named.inspectionClosed=mitralInspectionPhases.closed;'
                  'let phases=[...new Set(' + json.dumps(phases) + '.concat(Object.values(named)))].sort((a,b)=>a-b);'
                  'let samples=phases.map(phase=>{let c=cycleState(phase);'
                  'return {phase,stage:c.stage.id,av:c.av,weights:channelWeights(c,"av")};});'
                  'console.log(JSON.stringify({samples,named}));')
    result = subprocess.run([shutil.which('node') or 'node', '--input-type=module', '-e', javascript],
                            check=True, capture_output=True, text=True)
    result = json.loads(result.stdout)
    return result['samples'], result['named'], digest(module)


def audit(path, args, samples, named, fallback_manifest=None, required_topology=None, pairing_reference=None):
    path = Path(path).resolve()
    if path.suffix.lower() == '.json':
        manifest = json.loads(path.read_text())
        if manifest.get('units') != 'metres':
            raise ValueError('Manifest must declare metre units')
        asset = (path.parent / manifest['asset']).resolve()
        manifest_note = 'Metadata from this package manifest.'
    else:
        if fallback_manifest is None:
            raise ValueError('Provide a package manifest as baseline')
        manifest, asset = fallback_manifest, path
        manifest_note = 'GLB-only candidate: structure/axis metadata assumed from baseline; candidate anatomical metadata not independently supplied.'
    glb = GLB(asset)
    structure = next((s for s in manifest['structures'] if s['id'] == 'heart.mitral'), None)
    if structure is None:
        raise ValueError('Manifest has no heart.mitral structure')
    axis = np.asarray(structure['inspectionAxis'], dtype=float)
    if not np.isfinite(axis).all() or np.linalg.norm(axis) < 1e-12:
        raise ValueError('Invalid mitral inspection axis')
    axis /= np.linalg.norm(axis)
    raw_leaflets = [glb.mesh(name) for name in LEAFLETS]
    topology = [topology_signature(m) for m in raw_leaflets]
    quad_lineage = None
    if required_topology is not None and topology != required_topology:
        if not args.allow_authored_quad_retriangulation or not pairing_reference:
            raise ValueError('Candidate leaflet indexed topology/vertex ordering differs from baseline; supply a separately validated edge annotation before comparing a remesh')
        quad_lineage = [authored_quad_lineage(m, args.longitudinal_segments, args.radial_segments) for m in raw_leaflets]
    leaflets = [weld(m) for m in raw_leaflets]
    edges = [sheet_edges(m, axis, args.thickness_mm / 1000, args.longitudinal_segments,
                         args.radial_segments,
                         pairing_reference[i] if pairing_reference else None,
                         np.asarray(args.candidate_thickness_range_mm) / 1000 if pairing_reference else None,
                         args.max_rest_midsurface_shift_mm if pairing_reference and args.allow_authored_quad_retriangulation else None)
             for i, m in enumerate(leaflets)]
    lv = glb.mesh('heart.lv__0')
    for channel in ('ventricular_systole', 'atrial_systole', 'isovolumic_contraction', 'isovolumic_untwist'):
        if channel not in lv['targets']:
            raise ValueError('LV reference lacks body channel: ' + channel)
    binding = []
    geometry = []
    for mesh, edge, signature in zip(leaflets, edges, topology):
        hinge_rest = edge['midRest'][edge['hinge']]
        triangle_ids, bary, gaps = triangle_binding(hinge_rest, lv)
        bound_rest = np.einsum('pi,pij->pj', bary, lv['positions'][lv['triangles'][triangle_ids]])
        binding.append((triangle_ids, bary, bound_rest, hinge_rest))
        counts, _ = boundary(mesh['triangles'])
        p = edge['midRest'][edge['triangles']]
        areas = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) * .5
        geometry.append({'node': mesh['name'], 'sourceName': mesh['sourceName'],
                         'exportedVertices': mesh['exportedVertices'], 'exactWeldedVertices': len(mesh['positions']),
                         'exportedTopologySha256': signature,
                         'triangles': len(mesh['triangles']), 'shellBoundaryEdges': sum(n == 1 for n in counts.values()),
                         'shellNonmanifoldEdges': sum(n > 2 for n in counts.values()), 'edgeExtraction': edge['layout'],
                         'restMidsurfaceAreaMm2': float(areas.sum() * 1e6),
                         'restFreeEdgeLengthMm': float(np.linalg.norm(np.diff(edge['midRest'][edge['free']], axis=0), axis=1).sum() * 1000),
                         'restHingeLengthMm': float(np.linalg.norm(np.diff(hinge_rest, axis=0), axis=1).sum() * 1000),
                         'restHingeToLVSurfaceMm': summarize(gaps * 1000),
                         'hingeOpeningTargetDisplacementMm': summarize(np.linalg.norm(mesh['targets']['valve_open'][edge['hinge']], axis=1) * 1000)})
    rows = []
    for sample in samples:
        weights = sample['weights']
        mids = [midsurface(m, e, weights) for m, e in zip(leaflets, edges)]
        lv_points = pose(lv, {k: v for k, v in weights.items() if k in lv['targets']})
        attachments = []
        for mesh, edge, mid, (ids, bary, bound_rest, hinge_rest) in zip(leaflets, edges, mids, binding):
            bound = np.einsum('pi,pij->pj', bary, lv_points[lv['triangles'][ids]])
            hinge = mid[edge['hinge']]
            gap = np.linalg.norm(hinge - bound, axis=1) * 1000
            drift = np.linalg.norm((hinge - hinge_rest) - (bound - bound_rest), axis=1) * 1000
            attachments.append({'node': mesh['name'], 'hingeToBoundLVSurfaceMm': summarize(gap),
                                'relativeAttachmentDriftMm': summarize(drift)})
        rows.append({'phase': sample['phase'], 'stage': sample['stage'], 'avOpeningWeight': sample['av'],
                     'freeEdgeDistance': edge_distance(mids[0][edges[0]['free']], mids[1][edges[1]['free']]),
                     'attachments': attachments})
    opening_targets = []
    for value in (0., .25, .5, .75, 1.):
        mids = [midsurface(m, e, {'valve_open': value}) for m, e in zip(leaflets, edges)]
        opening_targets.append({'isolatedValveOpenWeight': value,
                                'freeEdgeDistance': edge_distance(mids[0][edges[0]['free']], mids[1][edges[1]['free']])})
    closed = [r for r in rows if r['avOpeningWeight'] <= 1e-8]
    metrics = {'closedGateSamples': len(closed),
               'maximumClosedFreeEdgeP95Mm': max(r['freeEdgeDistance']['symmetricMm']['p95'] for r in closed),
               'maximumClosedFreeEdgeDistanceMm': max(r['freeEdgeDistance']['symmetricMm']['max'] for r in closed),
               'maximumRelativeAttachmentDriftMm': max(a['relativeAttachmentDriftMm']['max'] for r in rows for a in r['attachments']),
               'maximumHingeToBoundLVSurfaceMm': max(a['hingeToBoundLVSurfaceMm']['max'] for r in rows for a in r['attachments'])}
    report = {'asset': str(asset), 'manifest': str(path) if path.suffix.lower() == '.json' else None,
              'metadataNote': manifest_note, 'assetVersion': manifest.get('assetVersion'),
              'assetSha256': digest(asset), 'assetBytes': asset.stat().st_size,
              'manifestSha256': digest(path) if path.suffix.lower() == '.json' else None,
              'structureCount': len(manifest['structures']),
              'meshCount': sum('mesh' in n for n in glb.doc['nodes']),
              'cycleSampleCount': len(rows),
              'authoredQuadLineage': quad_lineage,
              'geometry': geometry, 'summary': metrics,
              'representativeCycleStates': {name: next(r for r in rows if abs(r['phase'] - p) < 1e-10) for name, p in named.items()},
              'isolatedOpeningTargetSweep': opening_targets, 'cycleSamples': rows}
    return report, manifest, list(zip(leaflets, edges))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--asset', type=Path, help='Baseline package; explicit values disable the automatic archive comparison')
    parser.add_argument('--candidate', type=Path, help='Optional candidate package manifest or same-metadata GLB')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--phase-samples', type=int, default=101)
    parser.add_argument('--thickness-mm', type=float, default=.45, help='Verified authored sheet thickness, not tissue measurement')
    parser.add_argument('--longitudinal-segments', type=int, default=64)
    parser.add_argument('--radial-segments', type=int, default=24)
    parser.add_argument('--candidate-thickness-range-mm', nargs=2, type=float, metavar=('MIN', 'MAX'),
                        help='Allow candidate display-shell taper only with exact baseline indexed topology/layer lineage; e.g. .1 .45')
    parser.add_argument('--allow-authored-quad-retriangulation', action='store_true',
                        help='Permit only diagonal changes within proven original indexed quad cells')
    parser.add_argument('--max-rest-midsurface-shift-mm', type=float, default=0.,
                        help='Bound rest displacement when allowing authored quad retriangulation (default: unchanged)')
    args = parser.parse_args()
    automatic_default = False
    if args.asset is None:
        active = ROOT / 'public/assets/heart.asset.json'
        archived = ROOT / 'archive/connection-refinement-baseline/heart.asset.json'
        try:
            active_version = json.loads(active.read_text()).get('assetVersion')
        except (OSError, ValueError):
            active_version = None
        if not args.candidate and active_version in ('1.24-anatomy', '1.25-anatomy', '1.26-anatomy', '1.27-anatomy', '1.28-anatomy', '1.29-anatomy', '1.30-anatomy', '1.31-anatomy', '1.32-anatomy', '1.33-anatomy', '1.34-anatomy'):
            if not archived.exists():
                parser.error('Default comparison requires archive/connection-refinement-baseline/heart.asset.json; or specify --asset')
            args.asset, args.candidate = archived, active
            args.candidate_thickness_range_mm = args.candidate_thickness_range_mm or [.1, .45]
            args.allow_authored_quad_retriangulation = True
            if active_version in ('1.25-anatomy', '1.26-anatomy', '1.27-anatomy', '1.28-anatomy', '1.29-anatomy', '1.30-anatomy', '1.31-anatomy', '1.32-anatomy', '1.33-anatomy', '1.34-anatomy'):
                args.max_rest_midsurface_shift_mm = .25
            automatic_default = True
        else:
            args.asset = active
    if args.output is None:
        args.output = ROOT / ('qa/mitral-geometry-refined.json' if automatic_default else 'qa/mitral-geometry-baseline.json')
    if args.phase_samples < 3 or args.phase_samples > 10001 or args.thickness_mm <= 0:
        parser.error('Invalid sample count or shell thickness')
    if args.candidate_thickness_range_mm and (not args.candidate or not 0 < args.candidate_thickness_range_mm[0] <= args.candidate_thickness_range_mm[1]):
        parser.error('Candidate thickness interval needs --candidate and 0 < MIN <= MAX')
    if args.allow_authored_quad_retriangulation and not args.candidate_thickness_range_mm:
        parser.error('Authored quad diagonal allowance needs --candidate-thickness-range-mm')
    if not np.isfinite(args.max_rest_midsurface_shift_mm) or args.max_rest_midsurface_shift_mm < 0:
        parser.error('Maximum midsurface shift must be finite and nonnegative')
    output = args.output.resolve()
    if output.suffix.lower() != '.json' or any(output.is_relative_to(ROOT / protected) for protected in ('public', 'assets', 'src')):
        parser.error('Report output must be JSON outside source/product asset directories')
    if output in [p.resolve() for p in (args.asset, args.candidate) if p is not None]:
        parser.error('Report output must not overwrite an input')
    samples, named, cycle_hash = cycle_samples(args.phase_samples)
    report = {'schemaVersion': 1, 'auditCompleted': False, 'clinicalValidation': False,
              'scope': 'Unsigned geometric baseline of current authored mitral sheets and their exported teaching animation; no anatomy acceptance threshold.',
              'methods': {
                  'edgeExtraction': f'Exact duplicate-position weld; {args.thickness_mm:g} mm one-to-one paired layers along the manifest inspection axis; checked sheet/perimeter/hinge counts for the known {args.longitudinal_segments}x{args.radial_segments} authoring; fixed-opening hinge; remove {args.radial_segments} commissural edges at each end of its opposite perimeter. Candidate comparisons require the same indexed face topology and vertex ordering.',
                  'freeEdgeDistance': '201 equal-arclength samples over the central 90% of each midsurface free-edge polyline, both directions to all segments of the opposite complete free edge. This is not full-surface coaptation.',
                  'attachmentDrift': 'Each rest hinge midpoint bound to the exact closest point among all LV surface triangles. Fixed barycentric bindings follow the original LV triangle through actual morph weights. Relative displacement differences exclude initial separation.',
                  'cycle': 'Weights evaluated by Node importing the current src/cycle.js; no duplicated timing formula.',
                  'cycleScriptSha256': cycle_hash,
                  'authoredTopologySource': 'archive/2026-10-25-anatomy-only/retired/pipeline/anatomy_supplement.py: sheet and add_supplement',
                  'authoredShapeContext': 'The old generator gives the posterior free edge an authored normal displacement of 0.6 mm * sin(pi*u) * cos(6*pi*u). The measured edge-distance scale is therefore a source-shape regression diagnostic, not a measured regurgitant gap.',
                  'candidateThicknessRangeMm': args.candidate_thickness_range_mm,
                  'allowAuthoredQuadRetriangulation': args.allow_authored_quad_retriangulation,
                  'maximumRestMidsurfaceShiftMm': args.max_rest_midsurface_shift_mm,
                  'automaticAuditedDefaultComparison': automatic_default,
                  'archivedAuditReviewed': 'archive/2026-10-25-anatomy-only/retired/pipeline/audit_supplement.py'},
              'limitations': [
                  'No matched specimen measurements, independent expert review or anatomical error estimate.',
                  'Free-edge unsigned distances neither detect penetration nor certify coaptation, sealing, valve competence or hemodynamics.',
                  'Free-edge ends are excluded from distance sample distribution to avoid a trivial shared-commissure minimum; all opposite segments remain available as nearest targets.',
                  'Hinge is an authored geometric construction identified by the opening target, not a measured histological insertion line.',
                  'Attachment binding is a rest-closest-surface proxy, not a validated tissue correspondence. No chordal insertions or contact forces are audited.',
                  'Known sheet boundary parameterization is an explicit source-authoring assumption, not a general grid recognizer. Layer pairing, disk/perimeter/hinge counts are checked. Candidate comparisons additionally require identical indexed topology/vertex ordering. Remeshed candidates need a separately validated edge annotation.',
                  'Finite cycle sampling can miss between-sample extrema; actual playback uses qualitative precomputed morphs.',
                  'Only exported GLB positions and morphs are measured; the Blend file is not executed or changed.']} 
    try:
        baseline, manifest, reference_pairs = audit(args.asset, args, samples, named)
        if automatic_default and (baseline['assetVersion'] != '1.23-anatomy' or baseline['assetSha256'] != '131ce059f021708315599d0034102e0ad43daa19965a0330f7fb2dca3e190261'):
            raise ValueError('Audited default archive identity differs from the pinned 1.23 baseline')
        if args.allow_authored_quad_retriangulation:
            original_glb = GLB(baseline['asset'])
            for name in LEAFLETS:
                authored_quad_lineage(original_glb.mesh(name), args.longitudinal_segments, args.radial_segments)
        report['baseline'] = baseline
        if args.candidate:
            candidate, _, _ = audit(args.candidate, args, samples, named, manifest,
                                    [m['exportedTopologySha256'] for m in baseline['geometry']],
                                    reference_pairs if args.candidate_thickness_range_mm else None)
            report['candidate'] = candidate
            report['candidateMinusBaseline'] = {key: candidate['summary'][key] - value
                                                for key, value in baseline['summary'].items() if key != 'closedGateSamples'}
            report['comparisonNote'] = 'Signed metric differences only; lower unsigned distances do not independently establish better anatomy or contact.'
        report['auditCompleted'] = True
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        report['error'] = str(exc)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    print(json.dumps({'auditCompleted': report['auditCompleted'], 'output': str(args.output),
                      'summary': report.get('baseline', {}).get('summary'), 'error': report.get('error')}, indent=2))
    return 0 if report['auditCompleted'] else 1


if __name__ == '__main__':
    sys.exit(main())
