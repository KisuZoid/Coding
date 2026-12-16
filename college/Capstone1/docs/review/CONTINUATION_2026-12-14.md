# Capstone2 continuation handoff — 2026-12-14

Branch: `capstone2` (tag `capstone1-final` present). No commits/pushes/resets made.

## Pre-flight
- Read required docs/ADRs/review report.
- `ai` env OpenCV: `4.13.0`.
- Protected checkpoint SHA-256s recorded to `/tmp/c1_checksums_before.txt`; re-verified unchanged after work.
- Gates after fixes: `ruff check` PASS; `ruff format --check` PASS (96 files); `mypy apps/ ml/ tests/` PASS (96 files); `pytest tests/ -q -ra` PASS (`177 passed, 1 skipped, 11 warnings`).

## Phase 1 (fixed)
- F-001: `docs/review/segformer_offline_load.json` records isolated offline MiT-B1 load (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`): missing/unexpected/mismatched=0, matched_or_loaded=194, encoder_tensor_count=192, weight SHA-256 recorded. B0 not packaged; no B0 offline evidence.
- F-003: `ml/training/colab_sweep.py` now requires complete trial record (config+revision match, epochs_detail length==epochs, valid best miou/epoch) and loadable `best_checkpoint.pt` before reuse; incomplete/interrupted records rerun.
- F-006: `ml/training/class_stats.py` never overwrites tracked Capstone1 `ml/datasets/reports/train2017_class_stats.json`; derived cache writes to `ml/datasets/reports/capstone2/<split>_class_stats.json`. Tracked cache unchanged (`git diff` empty).
- ADR: `docs/decisions/0018-capstone2-class-stats-cache-and-research-deps.md`.
- Tests added: `tests/test_segformer.py::test_offline_mit_b1_load_has_zero_mismatch`, `tests/test_colab_sweep.py::test_incomplete_trial_record_is_not_reused`, `tests/test_verify_cardd.py::test_class_stats_does_not_overwrite_tracked_cache`.

## Phase 2 (status checklist)
- `docs/review/STATUS_CHECKLIST.md` written (DONE/PARTIAL/NOT STARTED with evidence).

## Phase 3 (external audit, STOP)
- Audited raw `datasets/external/` (untouched): `ai_proyect_car_damages_seg`, `car_damage_1`, `car_damage_2`.
- Outputs: `ml/datasets/reports/capstone2/<name>/audit.json`, contact sheets (`random_50.jpg`, `worst_20_blur_overlay.jpg`), `ml/datasets/reports/capstone2/audit_summary.json`.
- Summary: ai_proyect 2357 imgs/6619 anns, 323 CarDD leakage matches incl 13 val/test leaks (hard blocker); car_damage_1 4658/11805, 0 leaks by bounded check but BY-NC-SA + coarse labels; car_damage_2 1486/418, 0 leaks but 2444 missing masks/bboxes + opaque labels. No dataset admitted; no cardd_v2 built; no labels remapped.
- UNVERIFIED: visual semantic QA beyond contact sheets/heuristics; embedding near-dup not run; full cross-dataset near-dup not completed; licence compatibility beyond README text.

## Blocked / next
- STOP before Phase 4. Needs user reply `approved` to build `cardd_v2`.
- Safe next work while waiting: Phase 5 CarDD-only 5-epoch smokes (baseline/hybrid/SegFormer, batch 4, AMP, small subset stated) + `ml/evaluation/compare_runs.py` + small-damage wiring.
- Do not commit/push; do not touch protected Capstone1 evidence.
