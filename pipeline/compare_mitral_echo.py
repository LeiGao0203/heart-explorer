"""Render a qualitative mitral comparison for the fixed atlas and SlicerHeart example.

Run python3 pipeline/compare_mitral_echo.py from the repository. The two official
sample files and their origin are documented in qa/二尖瓣超声对照-1.25.md.
"""
import gzip
import hashlib
from pathlib import Path
import re
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
import numpy as np
from scipy.ndimage import map_coordinates

from audit_mitral_geometry import GLB, LEAFLETS, authored_quad_lineage, pose
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'addon/medical_asset_builder'))
from cardiac_cycle import channel_weights

REFERENCE = ROOT / 'assets/reference/slicerheart-mitral'
US_SHA = 'dfec24e4aa3820fc00a5303b80ea25a38784fc2ba3210a99c141a85136380042'
SEG_SHA = '67d43571d9266e8b056e14f5bd4099e5fffdcaf871786720a9d45b601be12814'
ATLAS_SHA = '7d74f0a1058064c5c87a6367b31e5e487d6a1ef14eeaf382502e9f4cceffce5b'
# Millimetres on slice J=67 of the oblique segmentation grid, in its I/K axes.
# Two estimated hinge endpoints determine the origin and AP line. The third
# point selects the side of that line containing the central closed leaflet tip.
REFERENCE_LANDMARKS = np.array([[23.0, 3.7], [43.1, 29.9], [30.2, 28.9]])
COLORS = ['#44edce', '#ffb95c']


def read_example_nrrd(name, expected):
    data = (REFERENCE / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f'Unexpected sample: {name}')
    header, compressed = data.split(b'\n\n', 1)
    fields = dict(line.split(':', 1) for line in header.decode().splitlines()
                  if not line.startswith('#') and ':' in line)
    sizes = tuple(map(int, fields['sizes'].split()))
    directions = np.array([np.fromstring(a, sep=',') for a in
                           re.findall(r'\(([^)]+)\)', fields['space directions'])]).T
    origin = np.fromstring(fields['space origin'].strip(' ()'), sep=',')
    if fields['space'].strip() == 'left-posterior-superior':
        directions = np.diag([-1, -1, 1]) @ directions
        origin *= [-1, -1, 1]
    volume = np.frombuffer(gzip.decompress(compressed), 'u1').reshape(sizes, order='F')
    return volume, directions, origin


def leaflet_surfaces(meshes, phase):
    result = []
    for mesh in meshes:
        points = pose(mesh, channel_weights(phase, 'av'))
        layers = points.reshape(2, 65, 25, 3)
        middle = layers.mean(axis=0).reshape(-1, 3) * 1000
        faces = mesh['triangles']
        result.append((middle, faces[(faces < len(middle)).all(axis=1)]))
    return result


def unit(v):
    return v / np.linalg.norm(v)


def atlas_to_section(closed):
    anterior, posterior = [p.reshape(65, 25, 3) for p, _ in closed]
    a, b, tip = anterior[32, 0], posterior[32, 0], anterior[32, -1]
    ap = unit(b - a)
    depth = unit(tip - a - ((tip - a) @ ap) * ap)
    atlas_axes = np.stack([ap, depth, np.cross(ap, depth)])
    ra, rb, rt = REFERENCE_LANDMARKS
    ref_ap = unit(rb - ra)
    ref_depth = unit(rt - ra - ((rt - ra) @ ref_ap) * ref_ap)
    ref_axes = np.stack([ref_ap, ref_depth])
    def transform(points):
        local = (points - (a + b) / 2) @ atlas_axes.T
        xy = local[:, :2] @ ref_axes + (ra + rb) / 2
        return np.column_stack([xy, local[:, 2]])
    return transform


def intersect_section(points, faces):
    # Return line segments of the triangle midsurface in the fixed comparison plane.
    tri = points[faces]
    triangles = tri[(tri[:, :, 2].min(axis=1) <= 1e-9) & (tri[:, :, 2].max(axis=1) >= -1e-9)]
    segments = []
    for vertices in triangles:
        hits = [v[:2] for v in vertices if abs(v[2]) <= 1e-9]
        for a, b in zip(vertices, np.roll(vertices, -1, axis=0)):
            if a[2] * b[2] < 0:
                hits.append((a + (b-a) * (-a[2] / (b[2]-a[2])))[:2])
        distinct = np.unique(np.round(hits, 8), axis=0)
        if len(distinct) == 2:
            segments.append(distinct)
    if not segments:
        raise ValueError('Slice misses a leaflet')
    return segments


def main():
    atlas = ROOT / 'archive/chord-opening-baseline/heart.glb'
    if hashlib.sha256(atlas.read_bytes()).hexdigest() != ATLAS_SHA:
        raise ValueError('This comparison is bound to the 1.25 atlas')
    glb = GLB(atlas)
    meshes = [glb.mesh(n) for n in LEAFLETS]
    for mesh in meshes:
        authored_quad_lineage(mesh, 64, 24)
    transform = atlas_to_section(leaflet_surfaces(meshes, .335))
    us, u_axes, u_origin = read_example_nrrd('Mitral_US.seq.nrrd', US_SHA)
    seg, s_axes, s_origin = read_example_nrrd('Mitral_f06_Leaflets.seg.nrrd', SEG_SHA)
    spacing = np.linalg.norm(s_axes, axis=0)
    x, z = np.meshgrid(np.arange(5, 56, .3), np.arange(-10, 46, .3))
    voxels = np.array([x/spacing[0], np.full_like(x, 67), z/spacing[2]]).reshape(3, -1)
    us_voxels = np.linalg.solve(u_axes, s_origin[:, None] + s_axes @ voxels - u_origin[:, None])
    labels = map_coordinates(seg, voxels, order=0).reshape(x.shape)
    extent = [x.min()-.15, x.max()+.15, z.min()-.15, z.max()+.15]
    font = Path('/System/Library/Fonts/Hiragino Sans GB.ttc')
    if font.exists():
        matplotlib.rcParams['font.family'] = FontProperties(fname=font).get_name()
    fig, axes = plt.subplots(2, 2, figsize=(8.6, 9.4))
    for row, (frame, phase, state) in enumerate([(6, .335, '闭合'), (11, .78, '开放候选')]):
        plane = map_coordinates(us[frame], us_voxels, order=1).reshape(x.shape)
        for col, ax in enumerate(axes[row]):
            ax.imshow(plane, origin='lower', extent=extent, cmap='gray', vmin=0, vmax=240)
            ax.set_axis_off()
            if col == 0 and frame == 6:
                for value, color in enumerate(COLORS, 1):
                    ax.contour(x, z, labels == value, levels=[.5], colors=[color], linewidths=.9)
            if col == 1:
                for (points, faces), color in zip(leaflet_surfaces(meshes, phase), COLORS):
                    ax.add_collection(LineCollection(intersect_section(transform(points), faces),
                                                     colors=color, linewidths=1.8))
            title = (f'超声 F{frame:02d} · ' + ('来源标注' if frame == 6 else '原始切面')
                     if col == 0 else f'同帧超声 + 图谱{state}姿态 {phase*100:g}%')
            ax.set_title(title, fontsize=11)
            ax.plot([8, 18], [-7, -7], color='white', lw=2)
            ax.text(8, -5.8, '10 mm', color='white', fontsize=8)
    fig.suptitle('二尖瓣 | 超声与 1.25 教学图谱的同切面对照', fontsize=16, y=.983)
    fig.legend([Line2D([0],[0],color=c,lw=3) for c in COLORS], ['前叶', '后叶'],
               loc='upper center', bbox_to_anchor=(.5,.952), ncol=2, frameon=False)
    fig.text(.5,.019,'跨个体、固定刚体粗配准 · F11 由序列外观选取，缺少该帧人工标注',ha='center',fontsize=10)
    fig.subplots_adjust(left=.03, right=.97, top=.90, bottom=.05, wspace=.035, hspace=.16)
    fig.savefig(ROOT / 'qa/二尖瓣超声对照-1.25.png', dpi=150)
    plt.close(fig)


if __name__ == '__main__':
    main()
