# Capstone2 External Dataset Audit Summary

Date: 2026-12-14  
Scope: audit only (no download, no training). Raw datasets in `datasets/external/` were not modified.

## Discovery / source table

| Dataset folder | Source (from README) | Version/date (README) | Licence (README) | Access/export evidence (README) | Splits present | Images | Annotations | Original classes | Notes |
|---|---|---|---|---|---|---:|---:|---|---|
| `ai_proyect_car_damages_seg` | https://universe.roboflow.com/ai-proyect/car-damages-segmentation | v2, 2025-03-11 6:38pm | CC BY 4.0 | Exported via Roboflow 2026-10-28 (as written) | train/valid/test | 2357 | 6619 | car-damages, Broken part, Corrosion, Cracked, Dent, Missing part, Paint chip, Scratch, cracked_glass, scratch_dent, tire_flat | README declares 640x640 stretch and 3x augmentation (flip/rotation/shear/brightness). |
| `car_damage_1` | https://universe.roboflow.com/claimautomation/damage-clean-v1 | v1, 2026-10-06 1:58pm | BY-NC-SA 4.0 | Exported via Roboflow 2026-12-14 | train/valid/test | 4658 | 11805 | damage, Damage, Major-Dent, Minor-Dent, Scratch | README declares auto-orient only, no augmentation. Non-commercial licence. |
| `car_damage_2` | https://universe.roboflow.com/cardamage2/car-damage_2 | v1, 2022-07-07 7:44pm | CC BY 4.0 | Exported via Roboflow 2023-02-10 | train/test (no valid) | 1486 | 418 | cardamage, 0, 1, 2, Car-Damage | README declares 416x416 stretch + augmentations; COCO export but many missing masks. |

UNVERIFIED: licence legal compatibility beyond README text; actual rights holder/permission; capture provenance; whether any image is private/copyright-restricted.

## Audit method

- Parsed COCO annotations from each split (`_annotations.coco.json`).
- Image integrity/stats via OpenCV/Python: unreadable files, width/height/aspect, blur (Laplacian variance), brightness/contrast, simple overlay-edge heuristic.
- Mask checks: decode polygon segmentation, zero-area masks, polygon outside-image coordinates, border-touch, mask area ratio, overlap images, large-mask ratio (>0.5 image).
- Small-instance share uses the existing project criterion from `ml/evaluation/small_damage.py` (CarDD train p25 at 512x512 = 3013.5 px): mask resized to 512x512 and counted as small when area < 3013.5.
- Duplicates/leakage: SHA-256 exact + pHash/dHash near-duplicate signals vs CarDD train/val/test. `ai_proyect_car_damages_seg` audit recorded full near-dup/leakage examples; car_damage_1/2 used bounded bucketed near-check for runtime.
- Contact sheets generated (50 random + 20 worst by blur/overlay heuristic) per dataset under `ml/datasets/reports/capstone2/<dataset>/contact_sheets/`.
- Not run: embedding near-duplicate check (no new dependency/model added). Full cross-dataset near-dup not completed. Manual visual semantic QA of every image not performed.

## Per-dataset numbers

### ai_proyect_car_damages_seg
- Totals: 2357 images, 6619 annotations. Splits: train 2133, valid 173, test 51.
- Integrity: unreadable 0, missing annotations 0, zero-area masks 0, polygons outside image 0, missing mask/bbox 0, RLE unhandled 0, duplicate annotation IDs observed (>=50 sample recorded).
- Image stats (see `audit.json`): 640x640 dominant (stretch export per README), blur/brightness/contrast/overlay heuristics recorded.
- Class counts: Scratch 2432, Paint chip 1187, Dent 984, scratch_dent 536, Broken part 431, cracked_glass 313, Cracked 282, Corrosion 193, tire_flat 138, Missing part 123.
- Small-instance share (512px criterion): Scratch 0.6945, Paint chip 0.8256, Cracked 0.8617, Corrosion 0.7202, Dent 0.2764, scratch_dent 0.1269, cracked_glass 0.1789, Broken part 0.2622, Missing part 0.3496, tire_flat 0.0.
- Overlap images: 576. Large masks (>0.5): 64.
- Duplicates inside dataset: exact pHash groups 14, exact dHash groups 15.
- Leakage vs CarDD: 323 matches total, **13 involve CarDD val/test** (hard blocker). Examples include near-matches to CarDD test2017/val2017 files (see audit.json).

### car_damage_1
- Totals: 4658 images, 11805 annotations. Splits: train 4028, valid 313, test 317.
- Integrity: unreadable 0, zero-area 0, outside-image 0, missing mask/bbox 0, RLE 0, duplicate annotation IDs observed (>=50 sample recorded).
- Class counts: Scratch 6178, Damage 2578, Major-Dent 1594, Minor-Dent 1455.
- Small-instance share: Scratch 0.8244, Major-Dent 0.3890, Minor-Dent 0.6715, Damage 0.5120.
- Overlap images: 763. Large masks (>0.5): 4.
- Duplicates inside dataset: exact pHash 0, dHash 0.
- Leakage vs CarDD: 0 exact/near by bounded check.

### car_damage_2
- Totals: 1486 images, 418 annotations. Splits: train 1437, test 49, no valid.
- Integrity: unreadable 0, zero-area 0, outside-image 0, **missing mask/bbox 2444**, RLE 0, duplicate annotation IDs observed (>=50 sample recorded).
- Class counts: 0=1449, 1=580, Car-Damage=418, 2=415.
- Small-instance share: 0/1/2 = 0.0, Car-Damage 0.3756.
- Overlap images: 0. Large masks (>0.5): 0.
- Duplicates inside dataset: exact pHash groups 3, dHash 0.
- Leakage vs CarDD: 0 exact/near by bounded check.

## Proposed class mapping (proposal only; no relabeling performed)

| External class | CarDD target | Decision | Rationale |
|---|---|---|---|
| Scratch (ai_proyect, car_damage_1) | scratch | CANDIDATE (weak) | Name match; semantic equivalence UNVERIFIED. |
| Dent (ai_proyect) | dent | CANDIDATE (weak) | Name match. |
| Cracked (ai_proyect) | crack | CANDIDATE (weak) | Name suggests crack; visual confirmation UNVERIFIED. |
| cracked_glass (ai_proyect) | glass shatter / EXCLUDE | UNVERIFIED | Crack vs shatter ambiguous; do not silently map. |
| Paint chip (ai_proyect) | EXCLUDE (ignore index) | EXCLUDE | No CarDD class; do not map to background. |
| Broken part / Missing part / tire_flat / Corrosion / car-damages (ai_proyect) | EXCLUDE (ignore index) | EXCLUDE | No CarDD equivalent / meta label. |
| scratch_dent (ai_proyect) | EXCLUDE (or manual split only) | UNVERIFIED | Mixed label; unsafe for automatic mapping. |
| Major-Dent / Minor-Dent (car_damage_1) | dent | CANDIDATE (weak) | Severity not in CarDD taxonomy. |
| Damage / damage (car_damage_1) | EXCLUDE (ignore index) | EXCLUDE | Generic label. |
| 0 / 1 / 2 / Car-Damage (car_damage_2) | UNMAPPED / EXCLUDE | EXCLUDE | Opaque labels and missing masks. |

## Admission recommendation

| Dataset | Recommendation | Why |
|---|---|---|
| `ai_proyect_car_damages_seg` | **REJECT for cardd_v2 (now)** | 13 CarDD val/test near-duplicates/leaks and 323 total CarDD matches; duplicate IDs; augmentation/stretch artifacts; mixed classes; visual mask quality UNVERIFIED. Could be reconsidered only after removing all CarDD val/test/train duplicates, cleaning IDs, manual/visual QA, and class mapping ADR. |
| `car_damage_1` | **REJECT for controlled cardd_v2** | BY-NC-SA 4.0 licence constraint (non-commercial/share-alike) requires explicit decision; coarse labels do not cleanly map to CarDD 6 classes; duplicate IDs; visual QA UNVERIFIED. |
| `car_damage_2` | **REJECT** | 2444 missing masks/bboxes; opaque class labels; no valid split; not segmentation-ready. |

**No external dataset admitted.** `cardd_v2` was not built as an augmented dataset.

## What could / could not be verified visually

- Could verify by generated evidence: contact sheets (random 50 + worst 20 per dataset), overlay images, numeric integrity/stats, leakage counts, class counts.
- Could not verify: semantic correctness of every mask against damage pixels, ambiguous class meaning (e.g. cracked_glass vs glass shatter, scratch_dent), watermark/content licensing, and full visual cleanliness of all 8501 images. Manual visual review remains required before any admission.
