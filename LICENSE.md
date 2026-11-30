# License boundaries

- Original Web runtime and packaging code (`src/`, `index.html`, Web build configuration and `pipeline/package_web.mjs`): MIT, see `licenses/MIT.txt`.
- Blender Medical Asset Builder and Blender authoring/validation pipeline: GPL-3.0-or-later, see `addon/medical_asset_builder/COPYING.txt`.
- Adapted anatomical geometry, the prepared Blender scene, geometry-derived morphs, flow annotations and anatomical asset metadata: CC BY-SA 4.0, with Z-Anatomy and BodyParts3D attribution. See `public/ATTRIBUTION.md` and the upstream license notice in `public/licenses/Z-Anatomy-LICENSE.txt`.
- Three.js: MIT. Lucide: ISC (and included applicable Feather icon notice). Their notices are retained in `public/licenses/` and the offline bundle.

The combined offline HTML contains code and an anatomical asset under these separate licenses. Packaging them together does not remove the model's attribution/share-alike requirements. The original Z-Anatomy full-body archive includes other components with their own terms; the heart-only derivative does not include the excluded kidney, inner ear, brain or cranial-nerve models mentioned in that archive's notice.
