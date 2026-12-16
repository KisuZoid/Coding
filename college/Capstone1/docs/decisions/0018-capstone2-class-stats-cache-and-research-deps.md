# ADR 0018 — Capstone2 class-stats cache handling and research-only dependencies

Accepted 2026-12-14.

## Context

Capstone2 continues the in-place upgrade from Capstone1. Two review findings
required an explicit decision:

- `ml/datasets/reports/train2017_class_stats.json` is tracked Capstone1
  evidence. Its foreground loss weights match all five Capstone1 run records
  (`class_weights` identical in every `final60_*` and `final100_*` run record),
  but its `sampling_weights` fail the current validator (`min=-0.203...`,
  `max=3.0`, 2382 values below 1.0; the validator requires every weight to be
  finite and in `[1.0, 3.0]`). The old loader accepted the file because it only
  checked split/shape/range loosely; the current code rejects it and would
  recompute.
- The `roboflow` package was installed into the local `ai` conda environment by
  the user only to download external datasets for Capstone2. It is not needed by
  training, evaluation, the API, or CI.

## Decision

- Treat `ml/datasets/reports/train2017_class_stats.json` as read-only Capstone1
  evidence. Never overwrite it.
- `ml/training/class_stats.get_train_class_stats()` may read the tracked file.
  If it is invalid for the current validator, the function recomputes
  statistics from the requested training split and writes the derived cache to
  `ml/datasets/reports/capstone2/<split>_class_stats.json` (or an explicit
  non-tracked `cache_path`).
- Capstone1 controlled runs used the foreground class weights recorded in their
  run records/checkpoints; those records remain the evidence source. The
  tracked JSON's invalid sampling-weight field means the Capstone1 training code
  path cannot be reconstructed from this file alone beyond those recorded
  weights; this is documented, not silently "fixed" by rewriting the file.
- `roboflow` is research-only/local-download tooling. It must not be added to
  `requirements-ci.txt` or runtime dependencies in `pyproject.toml`. No Roboflow
  API key is stored in the repository.

## Consequences

- New Capstone2 runs leave Capstone1 evidence untouched and record their own
  derived cache under `ml/datasets/reports/capstone2/`.
- Any report/paper claim that depends on Capstone1 sampling behaviour must cite
  run records/checkpoints, not the invalid legacy sampling-weight field.
