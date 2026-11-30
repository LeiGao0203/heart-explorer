"""Compare two exports at the actual viewer weights; run in Blender.

--python pipeline/audit_chord_midsegments.py -- BASE.glb CANDIDATE.glb OUTPUT.json
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline'))
from audit_mitral_geometry import GLB
from audit_seam_export import intersection_spans, surface

FOCUS = {'rv':(17,5),'lv':(57,49)}


def posed(mesh, weights):
    p = mesh['positions'].copy()
    for key, delta in mesh['targets'].items():
        p += weights[key]*delta
    return p.astype('f')


def audit(oldpath, newpath, output):
    qa = ROOT/'archive/whole-model-baseline-1.29/qa'
    grids = {str(n):json.loads((qa/name).read_text())['phaseSamples']
             for n,name in [(85,'chord-crossings-1.29.json'),(392,'chord-dense-1.29.json')]}
    grids['783'] = json.loads((qa/'chord-web-1.29.json').read_text())['candidate']['phaseSamples']
    phases = sorted(set(grids['783']+[.335,.78]))
    expr = ('import {channelWeights,cycleState} from "./src/cycle.js";console.log(JSON.stringify('
            +json.dumps(phases)+'.map(p=>channelWeights(cycleState(p),"av"))))')
    weights = json.loads(subprocess.check_output(['node','--input-type=module','-e',expr],cwd=ROOT))
    old,new = GLB(oldpath),GLB(newpath)
    report = dict(baselineSha256=hashlib.sha256(oldpath.read_bytes()).hexdigest(),
                  candidateSha256=hashlib.sha256(newpath.read_bytes()).hexdigest(),sides={},exceptions=[])
    for side,(focus,partner) in FOCUS.items():
        name=f'heart.chordae_{side}__0'
        oldmesh,newmesh=old.mesh(name),new.mesh(name)
        meshes=[oldmesh,newmesh]
        faces=oldmesh['triangles']
        local=[faces[faces[:,0]//120==i]%120 for i in range(len(oldmesh['positions'])//120)]
        middle=[f[(f.min(axis=1)//8>=4)&(f.max(axis=1)//8<=10)] for f in local]
        valves='heart.tricuspid__' if side=='rv' else 'heart.mitral__'
        nearby={node['name']:old.mesh(node['name']) for node in old.doc['nodes']
                if node.get('name','').startswith((valves,f'heart.papillary_{side}',f'heart.{side}__'))}
        rows={}; mincos=1.;peak=0.;max_length=0.; anchor=0.; closed=0.
        for phase,w in zip(phases,weights):
            a,b=[posed(m,w).reshape(-1,120,3) for m in meshes]
            delta=np.linalg.norm((b[focus]-a[focus]).astype(float),axis=1)*1000
            peak=max(peak,float(delta.max()));anchor=max(anchor,float(max(delta[:8].max(),delta[-8:].max())))
            if not w['valve_open']:closed=max(closed,float(delta.max()))
            center_a,center_b=[t.reshape(15,8,3).mean(axis=1) for t in (a[focus],b[focus])]
            lengths=[np.linalg.norm(np.diff(t,axis=0),axis=1).sum()*1000 for t in (center_a,center_b)]
            max_length=max(max_length,float(abs(lengths[1]-lengths[0])))
            ownmid=[surface(p[focus],middle[focus]) for p in (a,b)]
            other=surface(a[partner],middle[partner])
            rows[phase]=[len(intersection_spans(s,other)) for s in ownmid]
            if not np.any(delta):continue
            normals=[]
            for t in (a[focus],b[focus]):
                x,y,z=t[local[focus]].astype(float).transpose(1,0,2)
                n=np.cross(y-x,z-x); areas=np.linalg.norm(n,axis=1)
                if areas.min()<1e-14:raise ValueError('Degenerate triangle')
                normals.append(n/areas[:,None])
            mincos=min(mincos,float(np.sum(normals[0]*normals[1],axis=1).min()))
            ownfull=[surface(p[focus],local[focus]) for p in (a,b)]
            neighbours=[(i,surface(t,local[i]),None) for i,t in enumerate(a) if i!=focus]
            neighbours.extend((k,surface(posed(m,w),m['triangles']),a[focus,-8:].mean(axis=0)
                               if k.startswith(valves) else None) for k,m in nearby.items())
            for key,s,end in neighbours:
                changed=len(intersection_spans(ownfull[1],s,away_from=end))
                if changed:
                    baseline=len(intersection_spans(ownfull[0],s,away_from=end))
                    if changed>baseline:report['exceptions'].append([side,phase,'full',key,baseline,changed])
            for i,t in enumerate(a):
                if i==focus:continue
                s=surface(t,middle[i])
                if len(intersection_spans(ownmid[1],s)) and not len(intersection_spans(ownmid[0],s)):
                    report['exceptions'].append([side,phase,'newMiddlePair',i])
        summary={}
        for n,grid in grids.items():
            counts=np.array([rows[p] for p in grid])
            summary[n]=dict(trianglePairTotals=counts.sum(0).tolist(),affectedPhaseCounts=(counts>0).sum(0).tolist())
        report['sides'][side]=dict(tube=focus,partner=partner,summary=summary,rows=[[p,*r] for p,r in rows.items()],
            endpointMaxMm=anchor,closedPoseMaxMm=closed,peakDisplacementMm=peak,minNormalCosine=mincos,
            maxCenterlineLengthChangeMm=max_length)
        print(side,summary,'exceptions',len(report['exceptions']),flush=True)
    report['passed']=not report['exceptions'] and all(s['minNormalCosine']>0 and s['endpointMaxMm']==s['closedPoseMaxMm']==0
        and s['summary']['783']['trianglePairTotals'][1]==0 for s in report['sides'].values())
    output.write_text(json.dumps(report,indent=2)+'\n')
    if not report['passed']:raise ValueError('Candidate requires review; see output')


if __name__=='__main__':
    audit(*(Path(p) for p in sys.argv[sys.argv.index('--')+1:]))
