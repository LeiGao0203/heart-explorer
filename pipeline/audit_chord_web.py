"""Check the exported chord/leaflet meshes with the actual Web cycle weights.

Run with system Python (NumPy, SciPy), Node and background Blender available.
Arguments: baseline.glb candidate.glb baseline-dense.json report.json.
The control uses the original 85 phases. The candidate uses the dense grid
plus one previously untested midpoint per interval.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VALVES = {
    'lv': ('heart.mitral__anterior', 'heart.mitral__posterior'),
    'rv': ('heart.tricuspid__anterior', 'heart.tricuspid__inferior', 'heart.tricuspid__septal'),
}


def scan(work, label):
    from audit_seam_export import surface, intersection_spans

    states = json.loads((work / f'{label}-states.json').read_text())
    hits = []
    with np.load(work / f'{label}.npz') as archive:
        values = dict(archive)
    for side, leaflets in VALVES.items():
        node = f'heart.chordae_{side}__0'
        tube_count, remainder = divmod(len(values[node + '/base']), 120)
        faces = values[node + '/faces']
        if remainder or np.any(faces.min(axis=1) // 120 != faces.max(axis=1) // 120):
            raise ValueError('Unexpected exported chord topology')
        indices = [faces[faces[:, 0] // 120 == i] % 120 for i in range(tube_count)]
        for sample, weights in enumerate(states):
            def posed(name):
                p = values[name + '/base'].copy()
                for key, w in weights.items():
                    delta = values.get(name + '/' + key)
                    if delta is not None and w:
                        p += w * delta
                return p.astype(np.float32)
            leaf_surfaces = [(leaf, surface(posed(leaf), values[leaf + '/faces'])) for leaf in leaflets]
            for tube, points in enumerate(posed(node).reshape(tube_count, 120, 3)):
                chord = surface(points, indices[tube])
                end = points[-8:].mean(axis=0)
                for leaf, leaflet in leaf_surfaces:
                    spans = intersection_spans(chord, leaflet, away_from=end)
                    if len(spans):
                        hits.append(dict(sample=sample, side=side, tube=tube, leaflet=leaf, pairs=len(spans)))
    (work / f'{label}-hits.json').write_text(json.dumps(hits))


def prepare(work, label, path, phases):
    from audit_mitral_geometry import GLB
    glb = GLB(path)
    values = {}
    for side, leaflets in VALVES.items():
        for name in (f'heart.chordae_{side}__0', *leaflets):
            mesh = glb.mesh(name)
            values[name + '/base'] = mesh['positions']
            values[name + '/faces'] = mesh['triangles']
            values.update({name + '/' + key: arr for key, arr in mesh['targets'].items()})
    np.savez(work / f'{label}.npz', **values)
    js = ('import {cycleState,channelWeights} from "./src/cycle.js";'
          'console.log(JSON.stringify(' + json.dumps(phases)
          + '.map(p=>channelWeights(cycleState(p),"av"))))')
    weights = subprocess.check_output(['node', '--input-type=module', '-e', js], cwd=ROOT)
    (work / f'{label}-states.json').write_bytes(weights)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('baseline', 'candidate', 'dense_report', 'output'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    dense = json.loads(args.dense_report.read_text())['phaseSamples']
    original = sorted(set(np.linspace(0, 1, 81).tolist() + [.118, .13, .557, .566]))
    if not set(original).issubset(dense) or sorted(set(dense)) != dense:
        raise ValueError('Dense grid must be ordered and include all 85 original phases')
    candidate_grid = sorted(dense + [(a+b)/2 for a, b in zip(dense, dense[1:])])
    report = {}
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        for label, path, phases in [('baseline', args.baseline, original),
                                    ('candidate', args.candidate, candidate_grid)]:
            prepare(work, label, path, phases)
            subprocess.run(['blender', '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1',
                            '--python', str(Path(__file__).resolve()), '--', '--worker', str(work), label], check=True)
            report[label] = dict(glbSha256=hashlib.sha256(path.read_bytes()).hexdigest(), phaseSamples=phases,
                                 hits=json.loads((work / f'{label}-hits.json').read_text()))
    args.output.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    if '--worker' in sys.argv:
        sys.path.insert(0, str(ROOT / 'pipeline'))
        scan(Path(sys.argv[-2]), sys.argv[-1])
    else:
        main()
