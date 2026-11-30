"""Regression: repairing a seam must not overwrite deduplicated unrelated normals."""
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'addon/medical_asset_builder'))
from seam_normals import harmonize

document = dict(nodes=[], meshes=[], accessors=[], bufferViews=[], buffers=[{}])
chunks = []


def add(value):
    payload = np.array([value], dtype='<f4').tobytes()
    view = len(document['bufferViews'])
    document['bufferViews'].append(dict(buffer=0, byteOffset=sum(map(len, chunks)), byteLength=len(payload)))
    document['accessors'].append(dict(bufferView=view, componentType=5126, type='VEC3', count=1))
    chunks.append(payload)
    return len(document['accessors'])-1


position = add([0, 0, 0])
shared_delta = add([0, .2, 0])
for name, normal in [('seam_a', [1, 0, 0]), ('seam_b', [.8660254, .5, 0]), ('unrelated', [0, 0, 1])]:
    document['nodes'].append(dict(name=name, mesh=len(document['meshes'])))
    document['meshes'].append(dict(extras=dict(targetNames=['systole']), primitives=[dict(
        attributes=dict(POSITION=position, NORMAL=add(normal)), targets=[dict(NORMAL=shared_delta)])]))
binary = b''.join(chunks)
document['buffers'][0]['byteLength'] = len(binary)
repaired, report = harmonize(document, binary, {'seam_a': 'junction', 'seam_b': 'junction'})
assert report['sharedPositions'] == 1
# Original buffers are still referenced by an unrelated mesh. Copy-on-write must
# preserve every one of these bytes, including its position and morph normal.
assert repaired[:len(binary)] == binary
indices = [m['primitives'][0]['targets'][0]['NORMAL'] for m in document['meshes']]
assert len(set(indices)) == 3 and indices[-1] == shared_delta
normals = []
for mesh in document['meshes'][:2]:
    primitive = mesh['primitives'][0]
    values = []
    for index in [primitive['attributes']['NORMAL'], primitive['targets'][0]['NORMAL']]:
        accessor = document['accessors'][index]
        view = document['bufferViews'][accessor['bufferView']]
        values.append(np.frombuffer(repaired, '<f4', count=3, offset=view['byteOffset']))
    normals.append(values[0]+values[1])
assert np.array_equal(*normals)
assert abs(np.linalg.norm(normals[0])-1) < 1e-6
print('NORMAL_SEAM_ALIAS_REGRESSION_PASSED')
