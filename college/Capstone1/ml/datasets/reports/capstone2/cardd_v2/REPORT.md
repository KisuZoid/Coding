# Curated CarDD v2 — 2026-12-16

Train has 2,816 images and 6,211 annotations. Source masks are REAL GROUND TRUTH. Polygon areas and the audit counts are DERIVED FEATURES.

| Check | Finding | Action |
| --- | --- | --- |
| COCO area metadata differs by more than 2% | 25 | Recomputed 25 area fields from the original polygons |
| Empty or zero-area rasterized masks | 0 | Keep all masks |
| Tiny masks at 512×512, 1–4 pixels | 0 | Keep all masks |
| Duplicate IDs or exact duplicate annotation payloads | 0 | Keep all annotations |
| Width/height outside [0.5, 2] | 9 | Keep images to preserve data coverage |
| Train annotations by class | dent 1,806, scratch 2,560, crack 651, glass shatter 475, lamp broken 494, tire flat 225 | Preserve label frequencies in the controlled arm |
| Small-instance slice at 512×512 | 1,553 of 6,211 (25.0%) below 3,013.5 pixels | Optional 1.5× sampling factor for images containing a small instance |

The builder references original images and emits the derived annotations and manifest. The raw 810-image validation and 374-image test manifests match the originals byte for byte. The masks and class IDs in the training manifest are preserved as supplied.

The improved recipe enables photometric changes, flipping, affine scale/crop, mild blur and localized glare during training, plus small-damage sampling and 544-pixel training. The capture perturbations approximate effects targeted by the input-quality gate. Validation uses 512 pixels.

## External decision

All three audited exports are excluded from the control and improved arms. ai_proyect had 323 documented CarDD near-duplicate matches, including 13 held-out leaks, and ambiguous categories. car_damage_1 had coarse labels and CC BY-NC-SA terms. car_damage_2 had 2,444 missing mask/bbox records and opaque labels.

The default-off exploratory ai_proyect arm exhaustively compared eligible images with all 4,000 CarDD images, using pHash/dHash Hamming distance ≤8 against eight rotated or reflected views and matching original filename stems. Of 2,357 candidates, 1,398 contained missing or ambiguous classes, 401 matched CarDD or an earlier accepted source, and 558 remained. Every retained image contains only Scratch, Dent or tire_flat labels. The build reassigns COCO IDs and pins source image hashes. The retained polygons are WEAK LABEL. Perceptual deduplication and class-name mapping do not establish visual annotation quality. [Source export, CC BY 4.0](https://universe.roboflow.com/ai-proyect/car-damages-segmentation)

## Model-free epoch

Batch size four yielded 704 batches covering all 2,816 train images once. The verifier checked 6,211 collated instances, finite RGB values, binary masks, padding and all seven semantic classes. The pass took 276.53 seconds with two workers during concurrent local checks.
