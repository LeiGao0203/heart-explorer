"""Verify the staged joins and preserve flow permissions only for identical inputs."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np

from audit_mitral_geometry import GLB

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'addon/medical_asset_builder'))
from asset_validation import validate

LEAFLETS = {
    'heart.mitral__anterior', 'heart.mitral__posterior', 'heart.tricuspid__anterior',
    'heart.tricuspid__inferior', 'heart.tricuspid__septal',
}


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compact(path):
    glb = GLB(path)
    doc = deepcopy(glb.doc)
    if any(doc.get(key) for key in ('animations','images','skins')) or len(doc['buffers'])!=1:
        raise ValueError('Unexpected buffer consumers in the curated export')

    accessor_map, view_map = {}, {}
    accessors, views = [], []
    payload = bytearray()

    def view_index(old):
        if old not in view_map:
            view = deepcopy(glb.doc['bufferViews'][old])
            if view.get('buffer',0)!=0:
                raise ValueError('External GLB buffer')
            start = view.get('byteOffset',0)
            size = view['byteLength']
            payload.extend(b'\0'*(-len(payload)%4))
            view['byteOffset'] = len(payload)
            contents = glb.binary[start:start+size]
            if len(contents)!=size:
                raise ValueError('Truncated buffer view')
            payload.extend(contents)
            view_map[old] = len(views)
            views.append(view)
        return view_map[old]

    def accessor_index(old):
        if old not in accessor_map:
            accessor = deepcopy(glb.doc['accessors'][old])
            if 'bufferView' in accessor:
                accessor['bufferView'] = view_index(accessor['bufferView'])
            if 'sparse' in accessor:
                for name in ('indices','values'):
                    entry = accessor['sparse'][name]
                    entry['bufferView'] = view_index(entry['bufferView'])
            accessor_map[old] = len(accessors)
            accessors.append(accessor)
        return accessor_map[old]

    for mesh in doc['meshes']:
        for primitive in mesh['primitives']:
            if primitive.get('extensions'):
                raise ValueError('Unexpected primitive extensions')
            if 'indices' in primitive:
                primitive['indices'] = accessor_index(primitive['indices'])
            for attributes in [primitive['attributes'], *primitive.get('targets',[])]:
                for name,index in attributes.items():
                    attributes[name] = accessor_index(index)
    payload.extend(b'\0'*(-len(payload)%4))
    doc.update(accessors=accessors,bufferViews=views,buffers=[dict(byteLength=len(payload))])
    header = json.dumps(doc,separators=(',',':'),ensure_ascii=False).encode()
    header += b' '*(-len(header)%4)
    path.write_bytes(struct.pack('<III',0x46546c67,2,28+len(header)+len(payload))
                     +struct.pack('<II',len(header),0x4e4f534a)+header
                     +struct.pack('<II',len(payload),0x004e4942)+payload)


def mesh_names(glb):
    return {node['name'] for node in glb.doc['nodes'] if 'mesh' in node}


def unchanged(before, after):
    return (np.array_equal(before['positions'],after['positions'])
            and np.array_equal(before['triangles'],after['triangles'])
            and before['targets'].keys()==after['targets'].keys()
            and all(np.array_equal(value,after['targets'][key]) for key,value in before['targets'].items()))


def atrial_seams(glb, manifest):
    """Verify the exported rims coincide in the rest mesh and each body morph."""
    result = {}
    for atrium, key in [('heart.ra__0', 'cavoatrialContinuity'),
                       ('heart.la__0', 'venoatrialContinuity')]:
        chamber = glb.mesh(atrium)
        by_position = {tuple(p): i for i, p in enumerate(chamber['positions'])}
        for repair in manifest[key]:
            name = repair['node']
            vessel = glb.mesh(name)
            matches = [(by_position[tuple(p)], i) for i, p in enumerate(vessel['positions'])
                       if tuple(p) in by_position]
            if len({i for i, _ in matches}) != repair['sharedVertexCount']:
                raise ValueError(f'Unexpected shared atrial rim size: {name}')
            if chamber['targets'].keys() != vessel['targets'].keys():
                raise ValueError(f'Morph channels differ at shared atrial rim: {name}')
            left, right = np.array(matches).T
            if any(not np.array_equal(chamber['targets'][k][left], vessel['targets'][k][right])
                   for k in chamber['targets']):
                raise ValueError(f'Shared atrial rim separates during a morph: {name}')
            result[name] = dict(sharedPositions=repair['sharedVertexCount'], morphDisplacementGapMm=0)
    return result


def verify(baseline, staged):
    old_path, new_path = baseline/'heart.glb', staged/'heart.glb'
    if old_path.resolve()==new_path.resolve() or new_path.resolve()==ROOT/'public/assets/heart.glb':
        raise ValueError('Verify a separate staging directory')
    before, after = (json.loads((folder/'heart.asset.json').read_text()) for folder in (baseline,staged))
    if before['flowPaths']!=after['flowPaths']:
        raise ValueError('A route changed. Rebuild every affected flow permission.')
    source_permissions = json.loads((baseline/'flow-domains.json').read_text())
    source_paths = {'public/assets/heart.glb':old_path,'public/assets/heart.asset.json':baseline/'heart.asset.json'}
    if source_permissions['sourceHashes']!={name:file_hash(path) for name,path in source_paths.items()}:
        raise ValueError('The baseline flow permissions do not match their original assets')
    source_mesh, candidate_mesh = GLB(old_path),GLB(new_path)
    before_names, after_names = mesh_names(source_mesh),mesh_names(candidate_mesh)
    if before_names!=after_names:
        raise ValueError('Existing selection identities must be retained')
    opening_edits = {
        '1.26-anatomy': {'lv': (56, 57), 'rv': (18,)},
        '1.27-anatomy': {'lv': (28,)},
        '1.28-anatomy': {'lv': (59,)},
        '1.29-anatomy': {'rv': (17, 61, 62)},
        '1.30-anatomy': {'lv': (57,), 'rv': (17,)},
        '1.33-anatomy': {'rv': (18,)},
    }
    if after['assetVersion'] == '1.33-anatomy' and before['assetVersion'] != '1.32-anatomy':
        raise ValueError('The RV 12/18 correction requires the 1.32 baseline')
    if after['assetVersion'] in opening_edits:
        report_path = staged/'chord-motion-check.json'
        edited = opening_edits[after['assetVersion']]
        permitted = {f'heart.chordae_{side}__0' for side in edited}
        for side, tubes in edited.items():
            name = f'heart.chordae_{side}__0'
            old, new = source_mesh.mesh(name), candidate_mesh.mesh(name)
            if (not np.array_equal(old['positions'], new['positions'])
                or not np.array_equal(old['triangles'], new['triangles'])
                or old['targets'].keys() != new['targets'].keys()):
                raise ValueError(f'Chord rest mesh, topology or channels changed: {name}')
            vertex = np.arange(len(old['positions']))
            interior = np.isin(vertex // 120, tubes) & (vertex % 120 >= 8) & (vertex % 120 < 112)
            for key, value in old['targets'].items():
                moved = (new['targets'][key] != value).any(axis=1)
                if key == 'valve_open':
                    if moved[~interior].any() or set(vertex[moved] // 120) != set(tubes):
                        raise ValueError(f'Unexpected opening displacement: {name}')
                elif moved.any():
                    raise ValueError(f'Unexpected change in {name}/{key}')
    elif after['assetVersion'] == '1.32-anatomy':
        if before['assetVersion'] != '1.31-anatomy':
            raise ValueError('Midpoint repair requires the 1.31 baseline')
        report_path = staged/'chord-motion-check.json'
        controls = json.loads(report_path.read_text())['openingOffsetsGltfMm']
        name = 'heart.chordae_rv__0'
        permitted = {name}
        old, new = source_mesh.mesh(name), candidate_mesh.mesh(name)
        if (not np.array_equal(old['positions'],new['positions'])
            or not np.array_equal(old['triangles'],new['triangles'])
            or set(new['targets']) != set(old['targets']) | set(controls)):
            raise ValueError('RV base, topology or channels differ from the declared edit')
        for key,delta in old['targets'].items():
            if not np.array_equal(delta,new['targets'][key]):
                raise ValueError(f'Existing motion changed: {key}')
        for key,tubes in controls.items():
            basis = old['positions'].astype(np.float32).reshape(63,15,8,3)
            points = basis.copy()
            for tube,rings in tubes.items():
                if int(tube) not in (55,56,57,62): raise ValueError('Unexpected chord')
                for ring,offset in rings.items():
                    if not 1 <= int(ring) <= 7: raise ValueError('Unexpected chord ring')
                    points[int(tube),int(ring)] += np.asarray(offset)*.001
            encoded = basis + (points-basis) * after['connectionRefinement']['rvMidpointOpeningPaths']['profile']['morphScale']
            if not np.array_equal((encoded-basis).reshape(-1,3),new['targets'][key]):
                raise ValueError(f'Exported displacement differs from control rings for {key}')
    elif after['assetVersion'] == '1.31-anatomy':
        if before['assetVersion'] != '1.30-anatomy':
            raise ValueError('Joint opening routes must be compared with 1.30')
        report_path = staged/'chord-motion-check.json'
        name = 'heart.chordae_rv__0'
        permitted = {name}
        old, new = source_mesh.mesh(name), candidate_mesh.mesh(name)
        allowed = {'valve_open': {32,47,61}, 'chord_fan_open': {4,56,57}}
        if (not np.array_equal(old['positions'],new['positions'])
            or not np.array_equal(old['triangles'],new['triangles'])
            or set(new['targets']) != set(old['targets']) | {'chord_fan_open'}):
            raise ValueError('Unexpected joint routing topology or morph channels')
        for key, arr in new['targets'].items():
            original = old['targets'].get(key, np.zeros_like(arr))
            moved = np.any(arr != original,axis=1)
            vertices = np.flatnonzero(moved)
            if set(vertices//120) != allowed.get(key,set()) or np.any((vertices%120 < 8) | (vertices%120 >= 112)):
                raise ValueError('Unexpected joint routing displacement in '+key)
    elif after['assetVersion'] == '1.25-anatomy':
        report_path = staged/'seam-optimization.json'
        permitted = LEAFLETS | {'heart.coronary_l__2', 'heart.chordae_lv__0', 'heart.chordae_rv__0'}
    else:
        report_path = staged/'connection-refinement.json'
        permitted = LEAFLETS.copy()
    report = json.loads(report_path.read_text())
    if report_path.name == 'connection-refinement.json':
        if 'circumflex' in report:
            permitted.add('heart.coronary_l__2')
        if 'tricuspidChordae' in report:
            permitted.add('heart.chordae_rv__0')
    changed = {n for n in before_names if not unchanged(source_mesh.mesh(n),candidate_mesh.mesh(n))}
    if changed!=permitted:
        raise ValueError(f'Unexpected geometric change list: {sorted(changed ^ permitted)}')

    domains = {n for d in source_permissions['paths'].values() for n in d['nodes']}
    if changed & domains:
        raise ValueError('A vascular display domain changed. Recompute its clearance.')
    if after['assetVersion'] == '1.25-anatomy':
        report['atrialVascularSeams'] = atrial_seams(candidate_mesh, after)
    compact(new_path)
    package = validate(staged/'heart.asset.json')
    h = {name:file_hash(staged/path.name) for name,path in source_paths.items()}
    source_permissions.update(assetVersion=after['assetVersion'],sourceHashes=h)
    (staged/'flow-domains.json').write_text(json.dumps(source_permissions,indent=2)+'\n')
    (staged/'heart.validation.json').write_text(json.dumps(package,indent=2)+'\n')
    report['release'] = dict(assetVersion=after['assetVersion'],changedNodes=sorted(changed),
                             unchangedNodes=len(before_names)-len(changed),sameRouteCoordinatesAndTargets=True,
                             identicalVascularDomainNodes=sorted(domains),sourceHashes=h)
    report_path.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report['release'],indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline',type=Path)
    parser.add_argument('staged',type=Path)
    args=parser.parse_args()
    verify(args.baseline.resolve(),args.staged.resolve())
