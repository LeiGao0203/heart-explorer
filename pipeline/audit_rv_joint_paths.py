"""Compare jointly moved RV chord surfaces, always posing both members of each pair.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python pipeline/audit_rv_joint_paths.py -- OLD.glb NEW.glb REPORT.json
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
from audit_seam_export import intersection_spans, shape_keys, surface

TARGETS = {(48, 61), (56, 62)}
NODE = 'heart.chordae_rv__0'


def read_edit_source(path, mesh, phases):
    import bpy
    from cardiac_cycle import chord_fan_weight
    from medical_asset_builder.cardiac_cycle import ROOT_CENTERS, ROOT_MORPH_SCALE, root_bend
    from medical_asset_builder.core import root_bend_expression
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()),load_ui=False,use_scripts=False)
    obj=bpy.data.objects[NODE]
    keys=shape_keys(obj)
    if set(keys)-{'Basis'}!=set(mesh['targets']):
        raise ValueError('Edit source and export have different channels')
    errors={}
    for key,raw in keys.items():
        coords=raw if key=='Basis' else raw-keys['Basis']
        gltf=coords[:,[0,2,1]].copy()
        gltf[:,2]*=-1
        exported=mesh['positions'] if key=='Basis' else mesh['targets'][key]
        errors[key]=float(np.linalg.norm(gltf-exported,axis=1).max()*1000)
    if max(errors.values())>.0001:
        raise ValueError('Edit source and export differ in '+str(path))
    action=obj.data.shape_keys.animation_data.action
    curves={k:action.fcurves.find(obj.data.shape_keys.key_blocks[k].path_from_id('value'))
            for k in mesh['targets'] if k not in ROOT_CENTERS}
    frame=np.asarray(phases)*100+1
    timeline={k:[float(fn.evaluate(t)) for t in frame] for k,fn in curves.items()}
    preview_error=0.
    if 'chord_fan_open' in timeline:
        desired=[chord_fan_weight(x) for x in timeline['valve_open']]
        preview_error=float(np.abs(np.array(desired)-timeline['chord_fan_open']).max())
        if preview_error>.003:raise ValueError('New Blender preview channel does not track its opening curve')
    root_preview_error = 0.
    root_names = [name for name in ROOT_CENTERS if name in mesh['targets']]
    if root_names:
        sk = obj.data.shape_keys
        opening_path = sk.key_blocks['valve_open'].path_from_id('value')
        for name in root_names:
            curve = sk.animation_data.drivers.find(sk.key_blocks[name].path_from_id('value'))
            if curve is None or curve.mute:
                raise ValueError(f'Missing active native driver for {name}')
            driver = curve.driver
            target = driver.variables[0].targets[0]
            if (not driver.is_simple_expression or driver.expression != root_bend_expression(ROOT_CENTERS[name])
                or len(driver.variables) != 1 or target.id != sk or target.data_path != opening_path):
                raise ValueError(f'Unexpected native opening driver for {name}')
        # Exercise both directions, endpoints, peaks and supports on the saved scene.
        test_frames = np.r_[1.,34.5,79.,101.,np.linspace(12.,14.,101),np.linspace(56.,59.,151)]
        for t in test_frames:
            bpy.context.scene.frame_set(int(t), subframe=t-int(t))
            opening = sk.key_blocks['valve_open'].value
            for name in root_names:
                desired = root_bend(opening, ROOT_CENTERS[name])
                error = abs(sk.key_blocks[name].value-desired)*ROOT_MORPH_SCALE
                root_preview_error=max(root_preview_error,error)
        if root_preview_error > 1e-5:
            raise ValueError(f'Native root-bend weight mismatch: {root_preview_error}')
    return dict(maxRootBendWeightError=root_preview_error,blendSha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                channelMaxCoordinateErrorMm=errors,maxPreviewRoutingWeightError=preview_error),timeline


def audit(old_path, new_path, output, midpoints=False, quarter_points=False):
    baseline = ROOT/'archive/chord-joint-baseline-1.30'
    version = json.loads(old_path.with_name('heart.asset.json').read_text())['assetVersion']
    if version not in ('1.30-anatomy', '1.31-anatomy', '1.32-anatomy'):
        raise ValueError(f'No frozen chord census for {version}')
    parent = version.split('-')[0]
    reference = ROOT/f'archive/chord-joint-baseline-{parent}'
    focus = TARGETS | ({(12,18)} if parent == '1.32' else set())
    previous = json.loads((reference/f'chord-middle-census-{parent}.json').read_text())
    historic = json.loads((ROOT/'archive/chord-joint-baseline-1.31/rv-joint-midpoints-1.31.json').read_text()) if parent == '1.31' else {}
    watched = {(r['phase'], *r['pair']): r for r in historic.get('increasedCounts', [])}
    if parent == '1.32':
        previous_seven = json.loads((reference/'rv-joint-midpoints-1.32.json').read_text())['historicalMidpointChecks']
        watched = {(r['phase'], *r['pair']):dict(before=r['original130'], after=r['candidate']) for r in previous_seven}
    recorded = []
    grid85 = json.loads((baseline/'chord-middle-census-1.30.json').read_text())['originalPhases']
    grid783 = json.loads((baseline/'chord-web-1.30.json').read_text())['candidate']['phaseSamples']
    assert len(grid85) == 85 and len(grid783) == 783 and set(grid85) <= set(grid783)
    grids = {'85': grid85, '783': grid783}
    if midpoints:
        grids = {'additional782': [(a + b) / 2 for a, b in zip(grid783, grid783[1:])]}
    if quarter_points:
        interleaved = sorted(grid783 + [(a+b)/2 for a,b in zip(grid783, grid783[1:])])
        grids = {'additional1564': [(a+b)/2 for a,b in zip(interleaved, interleaved[1:])]}
    phases = list(dict.fromkeys(phase for grid in grids.values() for phase in grid))
    old, new = GLB(old_path), GLB(new_path)
    ma, mb = (g.mesh(NODE) for g in (old, new))
    assert np.array_equal(ma['positions'], mb['positions']) and np.array_equal(ma['triangles'], mb['triangles'])
    edit_sources={}
    timelines=[]
    for label,glb,mesh in [('before',old_path,ma),('after',new_path,mb)]:
        edit_sources[label],timeline=read_edit_source(glb.with_suffix('.blend'),mesh,phases)
        timelines.append(timeline)
    if any(timelines[0][k]!=timelines[1][k] for k in timelines[0]):
        raise ValueError('An existing native preview curve changed')
    changed = set()
    for key, v in mb['targets'].items():
        prev = ma['targets'].get(key, np.zeros_like(v))
        mask = np.any(prev != v, axis=1)
        if mask.any():
            changed.update(map(int, np.where(mask)[0] // 120))
            assert not mask.reshape(-1,15,8)[:,[0,14]].any()
    if not changed: raise ValueError('No candidate edits')
    n = len(ma['positions']) // 120
    local = [ma['triangles'][ma['triangles'][:,0]//120 == i] % 120 for i in range(n)]
    mids = [f[(f.min(1)//8>=4) & (f.max(1)//8<=10)] for f in local]
    pairs = sorted(focus | {tuple(sorted((i,j))) for i in changed for j in range(n) if i!=j})
    pairs = sorted(set(pairs) | {(i,j) for _,i,j in watched})
    adjacent = {node['name']:old.mesh(node['name']) for node in old.doc['nodes']
                if node.get('name','').startswith(('heart.tricuspid__','heart.papillary_rv','heart.rv__'))}
    targets = {str(i)+'/'+str(j):[] for i,j in sorted(focus)}
    expected = {r['phase']:r['hits'] for r in previous['rows'] if r['side']=='rv'}
    js = ('import {cycleState,channelWeights} from "./src/cycle.js";console.log(JSON.stringify('
          +json.dumps(phases)+'.map(p=>channelWeights(cycleState(p),"av"))))')
    weights = json.loads(subprocess.check_output(['node','--input-type=module','-e',js],cwd=ROOT))
    exceptions=[];decreases={}; peak=0.; anchored=0.;closed=0.;cosine=1.;length=0.
    by_phase=dict(zip(phases,weights))
    for phase in phases:
        w=by_phase[phase]
        a,b = [posed(m,w).reshape(n,120,3) for m in (ma,mb)]
        mean_center = lambda t: t.reshape(15,8,3).astype(float).mean(axis=1)
        by_id = {}
        for i in changed:
            diff=np.linalg.norm(a[i].astype(float)-b[i],axis=1)*1000
            peak=max(peak,float(diff.max()))
            anchored=max(anchored,float(diff[:8].max()),float(diff[-8:].max()))
            if not w['valve_open']: closed=max(closed,float(diff.max()))
            if not diff.any():continue
            lens=[np.linalg.norm(np.diff(mean_center(p),axis=0),axis=1).sum()*1000 for p in (a[i],b[i])]
            length=max(length,float(abs(lens[0]-lens[1])))
            normals=[]
            for p in (a[i],b[i]):
                x,y,z=p[local[i]].astype(float).transpose(1,0,2)
                normals_i=np.cross(y-x,z-x);norm=np.linalg.norm(normals_i,axis=1)
                if norm.min()<1e-14: raise ValueError(f'Degenerate triangle {phase} / {i}')
                normals.append(normals_i/norm[:,None])
            cosine=min(cosine,float(np.min((normals[0]*normals[1]).sum(1))))
        def mesh(i,before,mid):
            old_pose = before or i not in changed or np.array_equal(a[i],b[i])
            key=(i,old_pose,mid)
            if key not in by_id:by_id[key]=surface((a if old_pose else b)[i],(mids if mid else local)[i])
            return by_id[key]
        def compare(label,i,j,m,c0,c1):
            if c1>c0: exceptions.append(dict(phase=phase,kind=label,pair=[i,j],region=m,before=c0,after=c1))
            if c1<c0:
                key=f'{label}/{i}/{j}/{m}'
                decreases[key]=decreases.get(key,0)+c0-c1
        for i,j in pairs:
            target=(i,j) in focus
            follow = watched.get((phase, i, j))
            if not target and follow is None and np.array_equal(a[i],b[i]) and np.array_equal(a[j],b[j]):continue
            row=[phase]
            for mid in (True,False):
                surfaces=[(mesh(i,before,mid),mesh(j,before,mid)) for before in (True,False)]
                c1=len(intersection_spans(*surfaces[1]))
                # Count every before/after sample so reductions and regressions are visible.
                c0=c1 if all(x is y for x,y in zip(*surfaces)) else len(intersection_spans(*surfaces[0]))
                if mid and phase in expected and c0!=expected[phase].get(f'{i}-{j}',[0])[0]:
                    raise ValueError(f'Baseline failed to reproduce at {phase}: {i}/{j}')
                compare('chords',i,j,'middle' if mid else 'full',c0,c1)
                row.extend([c0,c1])
                if not mid and follow is not None:
                    if c0 != follow['after']:
                        raise ValueError(f'{parent} midpoint count changed at {phase} / {i}/{j}')
                    recorded.append({'phase':phase, 'pair':[i,j], 'original130':follow['before'],
                                     'baseline'+parent.replace('.',''):c0, 'candidate':c1})
            if target:targets[f'{i}/{j}'].append(row)
        if np.array_equal(a,b):continue
        for name,m in adjacent.items():
            env=surface(posed(m,w),m['triangles'])
            for i in changed:
                if np.array_equal(a[i],b[i]):continue
                masks=[('full',None)]
                if name.startswith('heart.tricuspid__'):
                    masks.append(('outsideTip1mm',a[i,-8:].mean(axis=0)))
                for region,tip in masks:
                    counts=[len(intersection_spans(mesh(i,before,False),env,away_from=tip)) for before in (True,False)]
                    compare('structure',i,name,region,*counts)
    summary={}
    for pair,rows in targets.items():
        data={r[0]:r[1:] for r in rows}
        summary[pair]={}
        for label,grid in grids.items():
            arr=np.array([data[p] for p in grid])
            summary[pair][label]=dict(middlePairs=arr[:,:2].sum(0).tolist(),fullPairs=arr[:,2:].sum(0).tolist(),
                                      middleHitPhases=(arr[:,:2]>0).sum(0).tolist(),fullHitPhases=(arr[:,2:]>0).sum(0).tolist())
    report=dict(baselineSha256=hashlib.sha256(old_path.read_bytes()).hexdigest(),candidateSha256=hashlib.sha256(new_path.read_bytes()).hexdigest(),
                editSources=edit_sources,originalPreviewCurvesExact=True,changedTubes=sorted(changed),comparedChordPairs=len(pairs),adjacentStructures=sorted(adjacent),targetSummary=summary,
                newPositivePairsByPhase=[r for r in exceptions if r['before']==0],increasedCounts=exceptions,
                reductions=decreases,sampleGrids=list(grids),endpointMaxMm=anchored,closedMaxMm=closed,maxMoveMm=peak,maxLengthChangeMm=length,
                minimumNormalCosine=cosine,rowColumns=['phase','midBefore','midAfter','fullBefore','fullAfter'],rows=targets)
    if parent in ('1.31','1.32'):
        report['historicalMidpointChecks'] = recorded
        if midpoints and (len(recorded) != len(watched) or len(watched) != 7):
            raise ValueError('Missing one of the seven midpoint comparisons')
    resolved = all(r['candidate'] <= r['original130'] for r in recorded)
    report['passed']=resolved and not exceptions and anchored==closed==0 and cosine>0 and all(item['middlePairs'][1]==0 for group in summary.values() for item in group.values())
    output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(summary,'increases',len(exceptions),'new',len(report['newPositivePairsByPhase']),flush=True)
    if not report['passed']:raise ValueError('Candidate failed joint regression checks')


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('report', type=Path)
    sampling = parser.add_mutually_exclusive_group()
    sampling.add_argument('--midpoints', action='store_true')
    sampling.add_argument('--quarter-points', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    audit(args.baseline, args.candidate, args.report, args.midpoints, args.quarter_points)
