"""Trace the seven net increases to individual local triangle indices in three exports.

Run in Blender with -- /path/to/candidate.glb /path/to/report.json.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline'))
from audit_chord_midsegments import posed
from audit_mitral_geometry import GLB
from audit_seam_export import surface, intersection_spans


def face_pairs(points, indices, left, right):
    a, b = [surface(points[i], indices[i]) for i in (left, right)]
    local_triangle = np.array([[0, 1, 2]])
    result = set()
    for i, j in a[2].overlap(b[2]):
        first = surface(a[0][a[1][i]], local_triangle)
        second = surface(b[0][b[1][j]], local_triangle)
        if len(intersection_spans(first, second)):
            result.add((i, j))
    return result


def audit(candidate, output):
    paths = [ROOT/f'archive/chord-joint-baseline-{v}/heart.glb' for v in ('1.30', '1.31')] + [candidate]
    reference = json.loads(paths[1].with_name('rv-joint-midpoints-1.31.json').read_text())
    rows = reference['increasedCounts']
    meshes = [GLB(path).mesh('heart.chordae_rv__0') for path in paths]
    faces = meshes[0]['triangles']
    assert all(np.array_equal(mesh['triangles'], faces) for mesh in meshes)
    local = [faces[faces[:,0]//120 == i] % 120 for i in range(63)]
    phases = [r['phase'] for r in rows]
    script = ('import {cycleState,channelWeights} from "./src/cycle.js";console.log(JSON.stringify('
              + json.dumps(phases) + '.map(p=>channelWeights(cycleState(p),"av"))))')
    weights = json.loads(subprocess.check_output(['node','--input-type=module','-e',script],cwd=ROOT))
    checks = []
    for row, w in zip(rows, weights):
        left, right = row['pair']
        old, previous, current = [face_pairs(posed(m,w).reshape(63,120,3), local, left, right) for m in meshes]
        assert (len(old), len(previous)) == (row['before'], row['after'])
        removed = sorted((previous - old) - current)
        checks.append(dict(phase=row['phase'], pair=row['pair'], counts=[len(x) for x in (old,previous,current)],
                           gainedIn131=sorted(previous-old), originalGainsRemoved=removed,
                           newAgainst131=sorted(current-previous), removedAgainst131=sorted(previous-current)))
    report = dict(versions=['1.30','1.31','1.32'], sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths],
                  faceIndex='zero-based local triangle index on each chord', checks=checks)
    report['passed'] = len(checks)==7 and all(r['originalGainsRemoved'] and r['counts'][2]<=r['counts'][0] for r in checks)
    output.write_text(json.dumps(report,indent=2)+'\n')
    if not report['passed']:
        raise ValueError('A tracked excess remains in the candidate')


if __name__ == '__main__':
    audit(*(Path(s) for s in sys.argv[sys.argv.index('--')+1:]))
