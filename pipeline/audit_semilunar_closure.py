"""Measure closed cusp crossings and central projected coverage in two local pose trials.

Run in Blender with --python this-file -- GLB OUTPUT.json. No mesh is written.
"""
import itertools
import json
from pathlib import Path
import sys

import numpy as np
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'pipeline'))
from audit_mitral_geometry import GLB
from audit_seam_export import channel_weights, intersection_spans, surface


def posed(mesh,w):
    p=mesh['positions'].copy()
    for k,d in mesh['targets'].items():
        p+=w[k]*d
    return p.astype('f')


def scan(ms,points):
    surfaces=[surface(p,m['triangles']) for p,m in zip(points,ms)]
    hits=[]
    for a,b in itertools.combinations(range(3),2):
        spans=intersection_spans(surfaces[a],surfaces[b])
        hits.append(dict(cusps=[a,b],pairs=len(spans),maxSpanMm=float(spans.max(initial=0))))
    return hits,surfaces


def central_rays(points):
    xyz=np.vstack(points).astype(float)
    center=xyz.mean(axis=0)
    _,_,axes=np.linalg.svd(xyz-center,full_matrices=False)
    xy=np.einsum("ni,ki->nk",xyz-center,axes[:2])
    if not np.isfinite(xy).all():raise ValueError("Invalid projected cusp coordinates")
    radius=.30*np.min(np.ptp(xy,axis=0))
    spacing=.0001
    samples=np.arange(-radius,radius,spacing)
    origins=[Vector(center+x*axes[0]+y*axes[1]-.05*axes[2])
             for x in samples for y in samples if x*x+y*y<radius*radius]
    return origins,Vector(axes[2]),radius*1000


def coverage(surfaces,origins,direction):
    return np.array([any(g[2].ray_cast(v,direction,.1)[0] is not None for g in surfaces)
                     for v in origins])



def contact_weights(points,meshes,trees):
    # Blend the correction to zero beyond 1.5 mm from the original
    # opposite cusp. The existing near-stationary attachment zone is locked.
    fields=[]
    for i,(p,m) in enumerate(zip(points,meshes)):
        distance=np.array([min(s[2].find_nearest(Vector(v))[3] for j,s in enumerate(trees) if i!=j)*1000 for v in p])
        t=np.clip((1.5-distance)/1.2,0,1)
        field=t*t*(3-2*t)
        field[np.linalg.norm(m['targets']['valve_open'],axis=1)<.0005]=0
        fields.append(field[:,None])
    return fields

def main(path,out):
    model=GLB(path); report={}
    dense=sorted(set([i/100 for i in range(100)]+[.118,.335,.445,.557,.566]+
                     [i/4000 for i in range(800,901)]+[i/4000 for i in range(1780,1881)]))
    for valve,worst in [('aortic_valve',.47),('pulmonary_valve',.58)]:
        ms=[model.mesh(f'heart.{valve}__{i}') for i in range(3)]
        rows=[]
        for phase in dense:
            w=channel_weights(phase,'semilunar');p=[posed(m,w) for m in ms]
            hits,_=scan(ms,p)
            rows.append(dict(phase=phase,opening=w['valve_open'],intersections=hits))
        w=channel_weights(worst,'semilunar')
        base=[posed(m,w) for m in ms];origins,direction,radius=central_rays(base)
        _,trees=scan(ms,base);cover=coverage(trees,origins,direction)
        trials=[]
        for change in [.01,.03,.05,.08,.1]:
            # Diagnostic only: perturb the opening shape at the closed rest pose.
            p=[(t+change*m['targets']['valve_open']).astype('f') for t,m in zip(base,ms)]
            hits,trees=scan(ms,p);new=coverage(trees,origins,direction)
            trials.append(dict(openingShapeFraction=change,intersections=hits,
                peakShiftMm=max(float(np.linalg.norm(a-b,axis=1).max()*1000) for a,b in zip(p,base)),
                newlyUncoveredAreaMm2=round(float((cover & ~new).sum())*.01,4)))
        fields=contact_weights(base,ms,scan(ms,base)[1])
        local=[]
        for change in [.03,.05,.08,.1,.15]:
            p=[(t+change*f*m['targets']['valve_open']).astype('f') for t,m,f in zip(base,ms,fields)]
            hits,trees=scan(ms,p);new=coverage(trees,origins,direction)
            local.append(dict(openingShapeFraction=change,intersections=hits,
                peakShiftMm=max(float(np.linalg.norm(a-b,axis=1).max()*1000) for a,b in zip(p,base)),
                newlyUncoveredAreaMm2=round(float((cover & ~new).sum())*.01,4)))
        report[valve]=dict(localContactTrials=local,rows=rows,referencePhase=worst,projectionRadiusMm=radius,rayCount=len(cover),
            raySpacingMm=.1,baseUncoveredAreaMm2=round(float((~cover).sum())*.01,4),trials=trials)
    report['method']='Transverse segments over 0.01 mm. A supplemental geometric coverage screen uses parallel rays on a central disk normal to the closed mesh least-variance axis. This projected area is view-dependent and is not flow or a measurement of leakage.'
    out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    main(*(Path(x) for x in sys.argv[sys.argv.index('--')+1:]))
