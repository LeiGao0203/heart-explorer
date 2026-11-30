"""Export a fresh candidate from the frozen parent baseline; vectors are in glTF millimetres.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python pipeline/refine_rv_joint_paths.py -- CONTROL.json CANDIDATE_DIRECTORY
"""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'pipeline'))
from audit_seam_export import shape_keys
from optimize_seams import export_package


def add_root_bends(obj, before, edits):
    from medical_asset_builder.cardiac_cycle import ROOT_CENTERS, ROOT_WIDTH, ROOT_MORPH_SCALE
    from medical_asset_builder.core import configure_root_bend_preview
    if edits['profile'] != dict(centers=ROOT_CENTERS, width=ROOT_WIDTH, morphScale=ROOT_MORPH_SCALE):
        raise ValueError('Player and control profiles differ')
    controls = edits['openingOffsetsGltfMm']
    if set(controls) != set(ROOT_CENTERS):
        raise ValueError('Missing root bend channels')
    touched = set()
    for name, tubes in controls.items():
        if name in before:
            raise ValueError(f'Root bend already exists: {name}')
        key = obj.shape_key_add(name=name, from_mix=False)
        key.relative_key = obj.data.shape_keys.key_blocks['Basis']
        points = before['Basis'].copy().reshape(63,15,8,3)
        for tube, rings in tubes.items():
            if int(tube) not in (55,56,57,62):
                raise ValueError(f'Unexpected tube {tube}')
            for ring, xyz in rings.items():
                offset = np.asarray(xyz, dtype=float)
                if not 1 <= int(ring) <= 7 or offset.shape != (3,) or not np.isfinite(offset).all():
                    raise ValueError(f'Invalid interior offset: {tube}/{ring}')
                points[int(tube),int(ring)] += offset[[0,2,1]] * [0.001,-0.001,0.001]
            touched.add(int(tube))
        # Encode small but nonzero displacements at full precision. The player
        # divides the weight by the same power of two.
        basis = before['Basis'].reshape(points.shape)
        stored = basis + (points - basis) * ROOT_MORPH_SCALE
        key.data.foreach_set('co', stored.ravel())
    obj.data.update()
    configure_root_bend_preview(obj)
    return touched


def stage(control, out):
    edits=json.loads(control.read_text())
    root_bends = 'openingOffsetsGltfMm' in edits
    parent = '1.31' if root_bends else '1.30'
    base=ROOT/f'archive/chord-joint-baseline-{parent}'
    hashes=json.loads((base/'SHA256.json').read_text())
    for name in ('heart.blend','heart.glb','heart.asset.json'):
        if hashlib.sha256((base/name).read_bytes()).hexdigest()!=hashes[name]:
            raise ValueError(f'{parent} snapshot hash mismatch: {name}')
    if edits['baseGlbSha256']!=hashes['heart.glb']:
        raise ValueError('Control points require a different source mesh')
    out.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.open_mainfile(filepath=str(base/'heart.blend'),load_ui=False,use_scripts=False)
    obj=bpy.data.objects['heart.chordae_rv__0']
    before=shape_keys(obj)
    if root_bends:
        changed = add_root_bends(obj, before, edits)
    else:
        from medical_asset_builder.core import configure_chord_fan_preview
        from cardiac_cycle import chord_fan_weight
        low, high = edits['lateOpeningRange']
        if (chord_fan_weight(low),chord_fan_weight(high))!=(0,1) or abs(chord_fan_weight((low+high)/2)-.5)>1e-8:
            raise ValueError('Motion profile differs from the candidate controls')
        fan=obj.shape_key_add(name='chord_fan_open',from_mix=False)
        fan.relative_key=obj.data.shape_keys.key_blocks['Basis']
        changed=set()
        for key,controls in [('valve_open',edits['ringOffsetsGltfMm']),('chord_fan_open',edits['lateRingOffsetsGltfMm'])]:
            reference=before[key] if key in before else before['Basis']
            points=reference.copy().reshape(63,15,8,3)
            for tube,values in controls.items():
                d=np.asarray(values,dtype=float)
                if d.shape!=(15,3) or not np.isfinite(d).all() or np.any(d[[0,-1]]):
                    raise ValueError(f'Invalid displacement field for tube {tube}')
                blender=d[:,[0,2,1]].copy()
                blender[:,1]*=-1
                points[int(tube)]+=blender[:,None,:]/1000
                changed.add(int(tube))
            obj.data.shape_keys.key_blocks[key].data.foreach_set('co',points.ravel())
        obj.data.update()
        configure_chord_fan_preview(obj)
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    after=shape_keys(obj)
    editable = set(edits['openingOffsetsGltfMm']) if root_bends else {'valve_open', 'chord_fan_open'}
    for key,current in after.items():
        prev=before.get(key,before['Basis'])
        if key not in editable and not np.array_equal(prev,current):
            raise ValueError(f'Unexpected change to {key}')
        if not np.array_equal(prev.reshape(63,15,8,3)[:,[0,14]],current.reshape(63,15,8,3)[:,[0,14]]):
            raise ValueError('Attachment-ring drift in '+key)
    asset=json.loads((base/'heart.asset.json').read_text())
    if root_bends:
        asset['assetVersion']='1.32-anatomy'
        asset['animation']['channels']=sorted(set(asset['animation']['channels']) | set(edits['profile']['centers']))
        asset['connectionRefinement']['rvMidpointOpeningPaths']=dict(parent='1.31-anatomy',indexBase=0,
            adjustedTubes=sorted(changed), targetPairs=[[55,57],[56,57],[56,62]], profile=edits['profile'])
    else:
        asset['assetVersion']='1.31-anatomy'
        asset['animation']['channels']=sorted(set(asset['animation']['channels']) | {'chord_fan_open'})
        asset['connectionRefinement']['rvJointOpeningPaths']=dict(parent='1.30-anatomy',indexBase=0,
            targetPairs=[[48,61],[56,62]],adjustedTubes=sorted(changed),lateOpeningRange=[low,high])
    bpy.context.scene['medicalAsset']=json.dumps(asset,ensure_ascii=False)
    export_package(bpy.context,out/'heart.glb')
    (out/'heart.asset.json').write_text(json.dumps(asset,indent=2,ensure_ascii=False)+'\n')
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(out/'heart.blend'),compress=True)
    (out/'chord-motion-check.json').write_text(json.dumps(edits,indent=2)+'\n')


if __name__=='__main__':
    stage(*(Path(s).resolve() for s in sys.argv[sys.argv.index('--')+1:]))
