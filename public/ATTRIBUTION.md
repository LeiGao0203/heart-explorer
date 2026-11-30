# Heart Explorer anatomical asset attribution

**“BodyParts3D - The Database Center for Life Science - CC-BY-SA 2.1 Japan”**

**“Z-Anatomy - The libre 3D atlas of anatomy - CC-BY-SA 4.0”**

Original model: Kousaku OKUBO / Database Center for Life Science. Z-Anatomy design, 3D and anatomy: Gauthier KERVYN; the full upstream contributor notice is preserved in `licenses/Z-Anatomy-LICENSE.txt`.

- Source repository: https://github.com/Z-Anatomy/Models-of-human-anatomy
- Pinned commit: `b22c56c340eaf72d8031e5c364b6ceb38da44cd6`
- Source archive: `Z-Anatomy.zip`, 86,734,957 bytes
- Archive SHA-256: `e029688545627bd0214b269e1063143abb580aad72b2c2445d6d8a9a0d9da736`
- Git blob SHA-1: `f43cabc6f366b2a6058dd2ed4a2b3c7b9b2492cb`
- Original BodyParts3D source: https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html
- Adapted geometry license: https://creativecommons.org/licenses/by-sa/4.0/
- Original attribution license: https://creativecommons.org/licenses/by-sa/2.1/jp/

Baseline changes: heart-only selection; baked source transforms and curve geometry; one subdivision level for chamber surfaces; crops at the displayed ends of major vessel segments; smooth normals and tissue materials; stable identity metadata; qualitative chamber/leaflet morph targets; illustrative flow curves. The preserved baseline contains incomplete source AV leaflets and attached chordal strands. The current review asset replaces these incomplete assemblies and adds the reference reconstructions and selectable surface regions described below.

Source hierarchy correction: `Posterior leaflet of left atrioventricular valve` was parented beneath the right AV valve in the source. It is mapped to `heart.mitral` using its explicit source object identity, not by inheriting the erroneous parent grouping. Exact per-mesh mappings and source parents appear in `qa/heart-build.json`.

Clinical background used for original short descriptions and cycle relationships:

- OpenStax, Anatomy and Physiology 2e, [19.1 Heart Anatomy](https://openstax.org/books/anatomy-and-physiology-2e/pages/19-1-heart-anatomy)
- OpenStax, Anatomy and Physiology 2e, [19.3 Cardiac Cycle](https://openstax.org/books/anatomy-and-physiology-2e/pages/19-3-cardiac-cycle)

No OpenStax figure, photograph or textbook passage is reproduced in the application. These are factual reference citations, not a claim of endorsement or clinical validation.


## 2026-09-10 teaching reconstruction update

AV leaflet/chordal reconstructions and an additional LV papillary group are authored adaptations fitted to source atlas attachment geometry. They are not extracted from a patient or the HiP-CT donor. Reference anatomy: [Pozzoli et al., 2018](https://doi.org/10.3389/fcvm.2018.00080), [Ho and Nihoyannopoulos, 2006](https://doi.org/10.1136/hrt.2005.077875). Septal surface regions retain source vertices; moderator-band shape is a representative reconstruction. Authored atlas adaptations continue under CC BY-SA 4.0. See `archive/2026-10-25-anatomy-only/retired/docs/ANATOMY_RECONSTRUCTION.md` for exact boundaries.



## Atrial details, asset 1.2-review

Representative fossa floor/limbus, crista, right atrial pectinate bundles, Eustachian and Thebesian flaps are authored atlas adaptations, with separately identified Todaro and Koch topographic landmarks. References: [Barbero and Ho, 2017](https://doi.org/10.1007/s00399-017-0535-x), [adult septal morphometry, 2025](https://doi.org/10.1002/ccd.31304) (published abstract only). Authored dimensions are not measurements of this atlas donor. These adaptations retain CC BY-SA 4.0; no article figure is reproduced.

Central fibrous candidates informed by [De Paulis and Salica, 2019](https://doi.org/10.21037/acs.2019.04.16) and [Tretter et al., 2023](https://doi.org/10.21037/acs-2023-avs2-0040) failed source-registration review and are excluded from the runtime and authoring product. Research citations do not confer donor-specific geometry accuracy. See `archive/2026-10-25-anatomy-only/retired/docs/ATRIAL_DETAILS.md`.


## Coronary ostial topology repair, asset 1.3-review

The original ascending aortic and coronary lumen surfaces are joined at their existing intersections, with internal obstructing faces removed. The right coronary input's self-intersecting branch surfaces are resolved by the same exact union. Temporary endpoint caps are removed after the operation. Face identity is retained to restore independently selectable aorta and coronary objects. Ostial rims are display markers, not measured arterial wall tissue. Source atlas geometry and these adaptations retain CC BY-SA 4.0. Source-named aortic and pulmonary cusps are now separately selectable.

Anatomical context: [Fibrous Skeleton of the Heart, RadioGraphics 2017](https://doi.org/10.1148/rg.2017170004) (public abstract and figure captions), [Septal Atrioventricular Junction Region, RadioGraphics 2016](https://doi.org/10.1148/rg.2016160010). No article figures or substantial text are reproduced. Details and the unresolved central fibrous registration are documented in `archive/2026-10-25-anatomy-only/retired/docs/AORTIC_ROOT_REPAIR.md`.


## 1.4-review: ventricular aortomitral surface and attachment consistency

The aortomitral ventricular surface is a selection of 226 original LV faces (273 unchanged vertices) from the same Z-Anatomy / BodyParts3D source. Its regional margins are author-selected with reference to [Tretter et al. 2023](https://www.annalscts.com/article/view/17037/html) and [RadioGraphics 2016](https://pubs.rsna.org/doi/10.1148/rg.2016160010). It is not a separate fibrous-tissue volume or validated histological boundary. No article figures are redistributed. The adapted geometry remains CC BY-SA 4.0.

Educational ventricular morphs now preserve source valve-opening attachments with a documented spatial attenuation field. The radial deformation formula also avoids a fixed minimum-radius collapse near the axis. These are authored consistency changes, not measured annular or myocardial mechanics.


## 2026-10-25 anatomy edition

Six myocardial tract meshes and the independent imaging/mechanics interfaces were removed. All retained anatomy and precomputed motion bytes are unchanged. Historical animation authoring provenance remains in the asset metadata and archived documentation. The current edition does not distribute the independent image datasets.
