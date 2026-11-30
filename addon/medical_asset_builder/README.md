# Medical Asset Builder 1.3

Blender 4.4 or newer. Tested with Blender 4.4.3 on Apple Silicon.

## Install and use the heart profile

1. In Blender, open **Edit → Preferences → Add-ons**. Use the menu at the upper right, **Install from Disk**, and select `medical_asset_builder-1.3.3.zip`. Enable **Medical Asset Builder**.
2. Open the supplied `assets/heart.blend`. The prepared file contains the heart geometry, metadata, editable shape keys, preview actions and educational flow curves. It contains no embedded Python texts.
3. In the 3D View, press **N**, then choose **Medical 3D**.
4. Select a mesh and choose **Read selected structure**. Stable IDs identify anatomy; several meshes may belong to one structure.
5. **Organize anatomical structures** groups registered meshes into semantic collections without moving them.
6. **Configure heart cycle preview** creates the reference 101-frame preview from the named morph channels. Play or scrub the Blender timeline.
7. **Validate Web compatibility**, choose a GLB output path, and **Export validated Web package**. Four sibling files are produced: `.glb`, `.asset.json`, `.validation.json`, and `.normals.json`. The browser needs the first two.

The exporter selects registered anatomy in the active scene, temporarily resets morph values for a neutral GLB, validates the staged output, and restores the creator's selection, visibility and pose. UI status and local authoring paths are excluded from GLB metadata. Existing output is left intact if validation fails before publication. Re-exporting an unchanged scene produces byte-identical GLB and metadata in the tested Blender version.

Meshes with an explicitly authored `vascularNormalGroup` retain common normals at exact shared positions across semantic splits, including morph targets. This requires the common coordinate frame enforced by scene validation. The exporter isolates normal buffers before editing so deduplicated accessors cannot alter another channel or an unrelated mesh. `.normals.json` records this operation; independent geometry and collision checks remain part of the organ-specific pipeline.

## Prepare another anatomical asset

Obtain source geometry with documented rights and anatomical provenance. Work in metres. Apply world transforms and bake topology modifiers **before** authoring morphs. Mesh geometry must share common anatomical coordinates. For the contract used by the reference viewer, Blender +X is patient left, +Z superior, and −Y anterior.

Select the meshes belonging to a structure, enter the display name, source, license and limitations, and save the metadata. An ID is generated once if the field is empty; keep it stable across revisions. Register each distinct anatomical structure separately. Existing metadata is preserved when editing common fields. The generic profile does not assert anatomical correctness.

An **editable morph target** starts with zero displacement. Sculpt or edit its vertices before export; a blank target is rejected. Heart channels include `atrial_systole`, `ventricular_systole`, `isovolumic_contraction`, `isovolumic_untwist`, `valve_open`, and four opening/body product targets. The installed preview and Web runtime share the same phase definitions. A future lung or other organ requires its own runtime channel mapping and anatomical validation; the heart timing must not be reused as respiratory timing.

Create a Curve with one POLY spline, edit its points in the common anatomical frame, then register source, optional intermediate valve IDs, destination, oxygenation and gate. Point order determines flow direction. Inspect placement against the actual anatomy. Metadata validation cannot prove lumen containment or physiological accuracy.

**Reduce selected static meshes** applies a Decimate modifier at the chosen ratio and supports Blender Undo. Morph meshes are deliberately preserved. Inspect small vessels and thin walls after optimization; triangle reduction is not an anatomical quality guarantee.

## Limits and diagnostics

- Full validation details appear in the **Text Editor → Medical Asset Validation** text block.
- Export requires registered meshes, stable IDs, source attribution, consistent group metadata, finite geometry, identity world transforms and valid flow references.
- Exported packages are checked independently of Blender for identities, morph compatibility, binary extents, reference integrity, and the heart's required circulation graph.
- Only Heart is a reviewed reference profile. A synthetic generic mesh was used to test reusable registration, optimization and export, not to claim another organ has been validated.
- Source AV valve and papillary/chordal anatomy is incomplete. Motion is an educational authoring layer, not measured biomechanics or CFD.
- Tested on Blender 4.4.3. Later Blender versions may change glTF output ordering or animation APIs; rerun the included integration tests before relying on reproducibility.

Code: GPL-3.0-or-later, see `COPYING.txt`. Anatomical assets are licensed separately and are not bundled in this add-on ZIP.
