"""Enumerate all same-side midsegment intersections on the original 85-phase grid.

Run in Blender with --python this-file -- GLB OUTPUT.json.
"""
import itertools
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'pipeline'))
from audit_mitral_geometry import GLB
from audit_chord_midsegments import posed
from audit_seam_export import channel_weights, intersection_spans, surface
from locate_chord_crossings import phase_samples


def main(path,out):
    model=GLB(path)
    report={'originalPhases':phase_samples(),'inspectionPhases':[.335,.78],'rows':[]}
    for side in ('lv','rv'):
        mesh=model.mesh(f'heart.chordae_{side}__0')
        faces=mesh['triangles']
        middle=[]
        for i in range(len(mesh['positions'])//120):
            tube=faces[faces[:,0]//120==i]%120
            middle.append(tube[(tube.min(axis=1)//8>=4)&(tube.max(axis=1)//8<=10)])
        for phase in sorted(set(report['originalPhases']+report['inspectionPhases'])):
            positions=posed(mesh,channel_weights(phase,'av')).reshape(-1,120,3)
            surfaces=[surface(p,f) for p,f in zip(positions,middle)]
            hits={}
            for i,j in itertools.combinations(range(len(positions)),2):
                spans=intersection_spans(surfaces[i],surfaces[j])
                if len(spans):
                    hits[f'{i}-{j}']=[len(spans),float(spans.max())]
            report['rows'].append(dict(side=side,phase=phase,hits=hits))
    out.write_text(json.dumps(report,separators=(',',':'))+'\n')


if __name__=='__main__':
    main(*(Path(x) for x in sys.argv[sys.argv.index('--')+1:]))
