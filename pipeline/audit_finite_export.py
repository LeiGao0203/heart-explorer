"""Check every exported float, including morph targets, after numerical warnings."""
import json
import math
import struct
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
raw = (ROOT / 'public/assets/heart.glb').read_bytes()
json_bytes = struct.unpack_from('<I', raw, 12)[0]
doc = json.loads(raw[20:20 + json_bytes])
binary = memoryview(raw)[28 + json_bytes:]
widths = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
count = 0
accessors = 0
failures = []
implicit_zero_values = 0
def check_rows(view_index, offset, rows, width, label):
    view = doc['bufferViews'][view_index]
    stride = view.get('byteStride', width * 4)
    start = view.get('byteOffset', 0) + offset
    for row in range(rows):
        values = struct.unpack_from('<' + 'f' * width, binary, start + row * stride)
        if not all(map(math.isfinite, values)):
            failures.append([label, row])
    return rows * width

for index, accessor in enumerate(doc['accessors']):
    if accessor['componentType'] != 5126:
        continue
    width = widths[accessor['type']]
    if 'bufferView' in accessor:
        count += check_rows(accessor['bufferView'], accessor.get('byteOffset', 0),
                            accessor['count'], width, str(index))
    else:
        implicit_zero_values += accessor['count'] * width
    if 'sparse' in accessor:
        sparse = accessor['sparse']
        values = sparse['values']
        count += check_rows(values['bufferView'], values.get('byteOffset', 0),
                            sparse['count'], width, str(index) + ':sparse')
    accessors += 1
report = dict(passed=not failures, floatAccessors=accessors, floatValues=count,
              implicitZeroValues=implicit_zero_values,
              nonFiniteRows=failures, glbSha256=hashlib.sha256(raw).hexdigest(),
              scope='All encoded GLB float values; does not validate physiological accuracy or explain host BLAS warnings.')
(ROOT / 'qa/finite-export-validation.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
assert report['passed']
