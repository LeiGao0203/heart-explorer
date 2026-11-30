"""Stage the local connection repairs from the original authoring scene.

Run with Blender --background --factory-startup --disable-autoexec
--python pipeline/refine_connections.py -- BASELINE_DIRECTORY OUTPUT_DIRECTORY.
The baseline directory contains heart.blend and heart.asset.json. The output
directory is a separate staging area. The active project files are read-only.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'pipeline'), str(ROOT/'addon'), str(ROOT/'addon/medical_asset_builder')]
from medical_asset_builder.core import export_package
from cardiac_cycle import channel_weights
from repair_av_join import apply_av_clearance

VERSION = '1.24-anatomy'
AV_IDS = {'heart.mitral', 'heart.tricuspid'}


def metadata(manifest, exported, report):
    # Use the curated manifest as the authority for anatomical identity,
    # ordering, source history and route locations.
    manifest['assetVersion'] = VERSION
    output = {s['id']: s for s in exported['structures']}
    for structure in manifest['structures']:
        if structure['id'] in AV_IDS | {'heart.chordae_rv', 'heart.coronary_l'}:
            structure['bounds'] = output[structure['id']]['bounds']
    if 'circumflex' in report:
        left = next(s for s in manifest['structures'] if s['id']=='heart.coronary_l')
        part = next(p for p in left['parts'] if p.get('node')=='heart.coronary_l__2')
        part['limit'] = ('Three source branches now join the circumflex trunk. '
                         'The original distal ports are preserved. Two other branch roots remain separate, '
                         'and the left main junction is unresolved.')
    manifest['connectionRefinement'] = {
        'scope': 'Local teaching geometry. Source attachment nodes, structure identities, '
                 'and route control points are retained. Some contacts and unregistered joins remain.',
        'atrioVentricularLeaflets': sorted(AV_IDS),
        'tricuspidChordOpening': 'tricuspidChordae' in report,
        'circumflexBranchRoots': 'circumflex' in report,
    }
    return manifest


def main():
    arguments = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--av-only', action='store_true', help='Stage the leaflets independently for inspection')
    parser.add_argument('--skip-lcx', action='store_true', help='Stage the valve apparatus independently')
    args = parser.parse_args(arguments)
    baseline, output = args.baseline.resolve(), args.output.resolve()
    if output in (baseline, ROOT/'assets', ROOT/'assets/atlas', ROOT/'public/assets'):
        raise ValueError('Output must be a separate staging directory')
    output.mkdir(parents=True, exist_ok=True)

    blend = baseline/'heart.blend'
    before = json.loads((baseline/'heart.asset.json').read_text())
    if before['assetVersion'] != '1.23-anatomy':
        raise ValueError('This repair targets the 1.23-anatomy authoring baseline')
    bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False)
    objects = [obj for obj in bpy.context.scene.objects if obj.type=='MESH' and obj.get('structureId')]
    report = {
        'baselineBlendSha256':hashlib.sha256(blend.read_bytes()).hexdigest(),
        'scope':'Sampled geometric engineering checks, pending independent anatomy review.',
        'avLeaflets':apply_av_clearance(objects, channel_weights),
    }
    if not args.av_only:
        from repair_tv_chord_join import apply_tricuspid_chord_clearance
        if not args.skip_lcx:
            from repair_lcx_join import repair_lcx_join
            report['circumflex'] = repair_lcx_join()
        report['tricuspidChordae'] = apply_tricuspid_chord_clearance(channel_weights)
    print('LEAFLET_CROSSINGS', json.dumps({
        key:report['avLeaflets'][key]['totals'] for key in ('before','after')
    }), flush=True)
    export_package(bpy.context, output/'heart.glb')
    asset = output/'heart.asset.json'
    manifest = metadata(before, json.loads(asset.read_text()), report)
    asset.write_text(json.dumps(manifest, indent=2, ensure_ascii=False)+'\n')
    bpy.context.scene['medicalAsset'] = json.dumps(manifest,ensure_ascii=False)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output/'heart.blend'),compress=True)
    (output/'connection-refinement.json').write_text(json.dumps(report,indent=2)+'\n')
    print('STAGED_CONNECTION_REFINEMENT',str(output),flush=True)


if __name__ == '__main__':
    main()
