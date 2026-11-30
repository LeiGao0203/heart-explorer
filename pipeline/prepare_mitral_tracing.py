"""Export unmarked, calibrated US planes for independent mitral tracing."""
import hashlib
import json

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

from compare_mitral_echo import ROOT, SEG_SHA, US_SHA, read_example_nrrd


def main():
    out = ROOT / 'qa/mitral-independent-tracing'
    out.mkdir(exist_ok=True)
    volume, us_axes, us_origin = read_example_nrrd('Mitral_US.seq.nrrd', US_SHA)
    _, axes, origin = read_example_nrrd('Mitral_f06_Leaflets.seg.nrrd', SEG_SHA)
    unit = axes / np.linalg.norm(axes, axis=0)
    # Use the same native comparison plane and field as the previous figure.
    # In the exported PNG, the column grows along I and the row against K.
    top = origin + axes[:, 1] * 67 + unit[:, 0] * 5 + unit[:, 2] * 45.8
    col, row = unit[:, 0] * .3, -unit[:, 2] * .3
    y, x = np.indices((187, 170))
    ras = top[:, None] + col[:, None] * x.ravel() + row[:, None] * y.ravel()
    ijk = np.linalg.solve(us_axes, ras - us_origin[:, None])
    meta = dict(sourceSHA256=US_SHA, planeGridSourceSHA256=SEG_SHA, planeJ=67,
                pixelCenterOriginRASmm=top.tolist(), columnStepRASmm=col.tolist(),
                rowStepRASmm=row.tolist(), width=170, height=187, frames={})
    for frame, seconds in [(6, .287), (11, .526)]:
        name = f'F{frame:02}'
        raw = map_coordinates(volume[frame], ijk, order=1).reshape(y.shape)
        file = out / (name + '.png')
        Image.fromarray(raw).save(file)
        assert np.array_equal(np.asarray(Image.open(file)), raw) and np.ptp(raw) > 0
        meta['frames'][name] = dict(index=frame, seconds=seconds,
                                    sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    (out / 'calibration.json').write_text(json.dumps(meta, indent=2) + '\n')


if __name__ == '__main__':
    main()
