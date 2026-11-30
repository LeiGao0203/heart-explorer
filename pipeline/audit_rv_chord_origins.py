"""Trace RV chord numbers from the archived authoring records to the saved model.

Run in Blender from the project root with --python this-file -- OUTPUT.json.
"""
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline'))
from audit_mitral_geometry import GLB
from audit_seam_export import shape_keys

NODE = 'heart.chordae_rv__0'
SNAPSHOT = ROOT / 'archive/whole-model-baseline-1.29'
HISTORY = ROOT / 'archive/2026-10-25-anatomy-only/retired/public/assets/baseline'


def closed_groups(mesh):
    groups = {}
    points = mesh['positions'].reshape(63, 120, 3)
    faces = mesh['triangles']
    for i, tube in enumerate(points):
        local_faces = faces[faces[:, 0] // 120 == i] % 120
        groups.setdefault((tube.tobytes(), local_faces.tobytes()), []).append(i)
    return sorted(group for group in groups.values() if len(group) > 1)


def gltf_axes(x):
    points = x[..., [0, 2, 1]].copy()
    points[..., 2] *= -1
    return points


def rings(points):
    return points.reshape(63, 15, 8, 3).mean(axis=2)


def main(output):
    source = ROOT / 'qa/anatomy-supplement.json'
    attachments = [a for a in json.loads(source.read_text())['attachments']
                   if a.get('valve') == 'heart.tricuspid']
    current = GLB(SNAPSHOT / 'assets/atlas/heart.glb').mesh(NODE)
    earliest = GLB(HISTORY / 'heart-review-v1.1.glb').mesh(NODE)
    predecessor = GLB(HISTORY / 'heart.glb')
    assert all(n.get('name') != NODE for n in predecessor.doc['nodes'])
    groups = closed_groups(current)
    assert groups == closed_groups(earliest) and len(groups) == 19
    src_error = {}
    for field, pos, ring in [('start', earliest['positions'], 0),
                             ('closed', earliest['positions'], -1),
                             ('opened', earliest['positions'] + earliest['targets']['valve_open'], -1)]:
        ref = gltf_axes(np.array([a[field] for a in attachments]))
        src_error[field] = float(np.linalg.norm(ref - rings(pos)[:, ring], axis=1).max() * 1000)
    assert max(src_error.values()) < .00001
    bpy.ops.wm.open_mainfile(filepath=str(SNAPSHOT / 'assets/heart.blend'), load_ui=False, use_scripts=False)
    keys = shape_keys(bpy.data.objects[NODE])
    diff = {}
    for key, raw in keys.items():
        exported = current['positions'] if key == 'Basis' else current['targets'][key]
        coords = raw if key == 'Basis' else raw - keys['Basis']
        diff[key] = float(np.linalg.norm(gltf_axes(coords) - exported, axis=1).max() * 1000)
    assert max(diff.values()) < .0001
    phases = json.loads((SNAPSHOT / 'qa/chord-web-1.29.json').read_text())['candidate']['phaseSamples']
    grid = sorted(set(phases + [.335, .78]))
    js = ('import {cycleState,channelWeights} from "./src/cycle.js";'
          'console.log(JSON.stringify(' + json.dumps(grid) + '.map(p=>channelWeights(cycleState(p),"av"))))')
    weights = json.loads(subprocess.check_output(['node', '--input-type=module', '-e', js], cwd=SNAPSHOT))
    records = []
    for group in groups:
        branch = [attachments[i] for i in group]
        assert len({a['leaflet'] for a in branch}) == len(group)
        assert all(a['kind'] == 'marginal' for a in branch)
        assert all(a['start'] == branch[0]['start'] and a['closed'] == branch[0]['closed'] for a in branch)
        assert len({tuple(a['opened']) for a in branch}) == len(group)
        coords = current['positions'].reshape(63, 120, 3)[group]
        deltas = {k: v.reshape(63, 120, 3)[group] for k, v in current['targets'].items()}
        coincident_closed = 0
        fully_open_min = []
        for phase, w in zip(grid, weights):
            p = coords.copy()
            for key, arr in deltas.items():
                p += w[key] * arr
            if w['valve_open'] == 0:
                assert all(np.array_equal(p[0], other) for other in p[1:])
                coincident_closed += 1
            if w['valve_open'] == 1:
                tips = p[:, -8:].mean(axis=1)
                fully_open_min.append(min(np.linalg.norm(tips[i] - tips[j]) * 1000
                                          for i, j in itertools.combinations(range(len(group)), 2)))
        records.append(dict(tubes=group,attachments=branch,coincidentClosedSamples=coincident_closed,
                            minTipSeparationFullyOpenMm=min(fully_open_min)))
    near = []
    base = current['positions'].reshape(63, 120, 3)
    for i, j in itertools.combinations(range(63), 2):
        if any(i in group and j in group for group in groups):
            continue
        error = float(np.linalg.norm(base[i] - base[j], axis=1).max() * 1000)
        if error < .0001:
            near.append(dict(tubes=[i,j],maxVertexDistanceMm=error,
                leaflets=[attachments[i]['leaflet'],attachments[j]['leaflet']]))
    report = dict(nearCoincidentBasisPairs=near,nearToleranceMm=.0001,baseline='1.29-anatomy', earliestVerified='1.1', sourceSha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  commonOrigin='Separate marginal paths on opposing leaflet free edges use the same closed point, nearest papillary support and radius. The path constructor derives its entire closed tube from those inputs. Open leaflet targets are distinct.',
                  indexBase=0, earliestSourceRingErrorMm=src_error, blenderVsExportChannelErrorMm=diff,
                  trajectorySamples=len(grid), closedSamples=sum(w['valve_open']==0 for w in weights),
                  leafletOpeningSamples=sum(w['valve_open']==1 for w in weights),groups=records)
    output.write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    print('Verified',len(records),'groups across',len(grid),'sample positions')


if __name__ == '__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]))
