# ADR 0014 — Restore the transposed hybrid seed-42 checkpoints

Status: **Accepted** (2026-10-08).

## Context

During the conference-paper cross-check (2026-10-08) the stored
`best_checkpoint.pt` files of the two seed-42 hybrid entries were found to hold
each other's run:

| Directory | Held `config.experiment_label` | `config.epochs` | `epoch` | `best_val_fg_miou` |
|---|---|---:|---:|---:|
| `ml/experiments/final60_hybrid_seed42/` | `final100_hybrid_seed42` | 100 | 58 | 0.6715497971 |
| `ml/experiments/final100_hybrid_seed42/` | `final60_hybrid_seed42` | 60 | 49 | 0.6701672077 |

The `run_record.json` files were correctly placed and internally consistent with
their experiment IDs, and the record-derived metrics published in `TASKS.md`,
`MEMORY.md`, and `docs/research/conference_paper/paper.pdf` come from those
records, so no reported measurement was affected. The defect was independently
confirmed by `tests/test_model_integration.py::test_engine_loads_hybrid_checkpoint_on_cpu`,
which asserts `epoch == 49` for `ml/experiments/final60_hybrid_seed42/best_checkpoint.pt`
and failed while that file held the epoch-58 checkpoint.

The file placement does matter at runtime: `apps/api/model_catalog.py` resolves
each catalogue ID to its own directory's `best_checkpoint.pt`, and
`DEFAULT_MODEL_ID` is `final60_hybrid_seed42`, so the demo was able to serve the
epoch-58 weights while reporting the 60-epoch entry. `ml/inference/engine.py`
derives `experiment_id` from the parent directory name and does not compare it
with `config.experiment_label`, so nothing failed loudly.

Both files' modification times (2026-09-26 00:55 and 00:56, after the last run
record of 2026-09-25 19:34) are consistent with a single transposing move.

## Decision

1. The two files are restored so each experiment directory holds the checkpoint
   whose `config.experiment_label`, `config.epochs`, `epoch`, and
   `best_val_fg_miou` agree with that directory's `run_record.json`. File
   identity before and after is recorded by MD5:
   `227f18a6be4d49c7ab122a729267bf52` is the 60-epoch run's checkpoint
   (epoch 49) and `25b8da5552c745517ccd846b8a0258ef` is the exploratory
   run's checkpoint (epoch 58).
2. `run_record.json`, `ml/experiments/registry.json`, and every metric derived
   from them are left untouched; no metric is recomputed or reinterpreted.
3. The catalogue metadata (`best_val_foreground_miou`, `best_epoch`) continues
   to be read from the run records, which did not change.
4. A regression test asserts, for every catalogue entry whose checkpoint is
   locally present, that the checkpoint's `experiment_label`, `epochs`, and
   `model_arch` match the catalogue spec and that its `epoch` and
   `best_val_fg_miou` match the run record.
5. The 60-epoch and 100-epoch runs are not merged, re-run, or re-labelled; the
   exploratory entry keeps `PARTIAL_RECONSTRUCTED_FROM_CHECKPOINTS` and
   `completed: false`.

## Consequences

- The default served model (`final60_hybrid_seed42`) again carries the
  epoch-49 checkpoint it is labelled with, instead of the epoch-58 exploratory
  weights; catalogue-reported metrics are unchanged because they never read the
  checkpoint file.
- The previously failing integration test passes, and the new guard test makes
  a future transposition fail fast in CI-style runs.
- The conference paper is unaffected: all of its values are read from the run
  records, and its cross-check paragraph states that provenance.
- Local experiment storage remains git-ignored; only this record of the
  correction is committed.
