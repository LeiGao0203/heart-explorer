"""Stage the 1.30 interior-only chord edits from the verified 1.29 archive.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python pipeline/refine_chord_midsegments.py -- OUTPUT_DIRECTORY
"""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline'))
from optimize_seams import export_package
from audit_seam_export import shape_keys

# Side, tube, intersecting neighbour, stationary end rings of the bend, and
# peak displacement in mm in exported glTF axes. Animates with AV opening.
BENDS = [
    ('lv',57,49,1,13, .3, [-.11627107579170758,-.897255895805863,.42592592592592593]),
    ('rv',17,5,3,11, 1.8, [.5103932961540508,-.32467043558939024,.7962962962962963]),
]


def main(out, controls=None):
    if controls is None:
        parent, version = '1.29', '1.30'
        archive = ROOT/'archive/whole-model-baseline-1.29'
        baseline_blend = archive/'assets/heart.blend'
        atlas = archive/'assets/atlas'
        edits = [dict(side=s,tube=t,neighbour=n,fixedBendRings=[a,b],peakMm=v,directionGltf=d)
                 for s,t,n,a,b,v,d in BENDS]
    else:
        parent, version = '1.32', '1.33'
        archive = ROOT/'archive/chord-joint-baseline-1.32'
        baseline_blend, atlas = archive/'heart.blend', archive
        definition = json.loads(controls.read_text())
        edits = definition['edits']
        if [(e['side'],e['tube'],e['neighbour']) for e in edits] != [('rv',18,12)]:
            raise ValueError('Expected the right ventricular 12/18 repair')
    hashes = json.loads((archive/'SHA256.json').read_text())
    for path in (baseline_blend,atlas/'heart.glb',atlas/'heart.asset.json'):
        if hashlib.sha256(path.read_bytes()).hexdigest() != hashes[str(path.relative_to(archive))]:
            raise ValueError(f'Unexpected baseline file: {path}')
    asset = json.loads((atlas/'heart.asset.json').read_text())
    if asset['assetVersion'] != parent+'-anatomy':
        raise ValueError(f'Expected version {parent}')
    if controls and definition['baseGlbSha256'] != hashes['heart.glb']:
        raise ValueError('Controls reference a different baseline')
    out.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.open_mainfile(filepath=str(baseline_blend),load_ui=False,use_scripts=False)
    for edit in edits:
        side,tube = edit['side'],edit['tube']
        if controls:
            offsets = np.asarray(edit['ringOffsetsGltfMm'],dtype=float)
        else:
            lo,hi = edit['fixedBendRings']
            ring = np.arange(lo+1, hi)
            offsets = np.zeros((15,3))
            offsets[ring] = (np.sin(np.pi*(ring-lo)/(hi-lo))**2)[:,None] * edit['peakMm'] * np.array(edit['directionGltf'])
        if offsets.shape != (15,3) or not np.isfinite(offsets).all() or np.any(offsets[[0,-1]]):
            raise ValueError('Both attachment rings must be fixed')
        obj = bpy.data.objects[f'heart.chordae_{side}__0']
        coords = shape_keys(obj)['valve_open'].reshape(-1,15,8,3)
        coords[tube] += offsets[:,None,[0,2,1]] * [0.001,-0.001,0.001]
        obj.data.shape_keys.key_blocks['valve_open'].data.foreach_set('co',coords.ravel())
        obj.data.update()
    asset['assetVersion'] = version+'-anatomy'
    entry = 'rv12and18Opening' if controls else 'chordMidsegmentBends'
    asset['connectionRefinement'][entry] = dict(parent=parent+'-anatomy',indexBase=0,edits=edits)
    bpy.context.scene['medicalAsset']=json.dumps(asset,ensure_ascii=False)
    export_package(bpy.context,out/'heart.glb')
    (out/'heart.asset.json').write_text(json.dumps(asset,indent=2,ensure_ascii=False)+'\n')
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(out/'heart.blend'),compress=True)
    (out/'chord-motion-check.json').write_text(json.dumps(dict(edits=edits),indent=2)+'\n')


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--controls', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    main(args.output.resolve(), args.controls)
