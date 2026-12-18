# TASKS.md — AutoInspect-X

Current tracker for the five-model runtime catalogue, evidence cleanup, and
final validation. Historical task history remains in Git and the archived
project documents.

> **Integrity rule:** the four 60-epoch-target entries are a controlled
> two-seed comparison, not a completed three-seed study. The
> `final100_hybrid_seed42` record is exploratory and partially reconstructed.
> Do not claim architecture superiority, statistical significance, or completed
> final-100 training.

## Current state

- Product: photo-first FastAPI + Next.js demo implemented under ADR 0011.
- Runtime catalogue: five explicit model IDs exposed by `GET /models`.
- Default: `final60_hybrid_seed42`.
- Session model selection: persisted before analysis and locked afterward.
- Active artifacts: best checkpoint plus run record per catalogue entry.
- Pilot/legacy experiments: archived with provenance; periodic pilot snapshots
  removed from live storage.
- Cinematic scene 4: OCR-audited all 240 source frames; 001–084 remain live and
  085–240 are archived because they contain obsolete repair/cost copy.
- Documentation and deliverable refresh: **in progress**.
- Full backend/browser/document validation: **in progress**.

## Completed in this cleanup

- Added `apps/api/model_catalog.py` and `GET /models`.
- Added API schemas, model errors, session model selection, and per-model
  engine caching.
- Added `model_id` to inspection responses and engine metadata.
- Added the frontend model selector and model provenance display.
- Created a transparent partial record for `final100_hybrid_seed42` from the
  available best/periodic checkpoint metadata.
- Updated the experiment registry (tracked in Git) with four controlled and one
  exploratory catalogue entries.
- Moved `pilot15_baseline` and `pilot15_hybrid` out of live experiment
  storage; those directories are no longer present in this checkout, so pilot
  provenance now rests on `ml/experiments/registry.json` entries (ADR 0015).
- Removed live periodic checkpoints from active experiment and pilot storage
  directories.
- Updated code examples, focused tests, e2e checkpoint paths, `.env.example`,
  local model settings, and the catalogue documentation.
- Added ADR 0012 for the five-model runtime catalogue and partial final-100
  record.
- Added ADR 0013 for the current Dice + Focal objective and marked CE as
  historical for the current catalogue.
- OCR-audited all 240 `public/4` frames, retained frames 001–084 in the live
  scene, removed 085–240 from the repository (the
  `archive/cinematic/legacy-public-4/` copy is not present in this checkout —
  ADR 0015), and updated the live frame count to 757 total frames.
- Focused model/API tests, Ruff, mypy, frontend lint, typecheck, and build
  passed. The focused test run reported 18 passing tests.
- Produced the conference paper deliverable
  (`docs/research/conference_paper/paper.tex` + `paper.pdf`): exactly 6 compiled
  pages, 16 references, two tables, three figures, controlled results only;
  every number re-derived from `run_record.json`/best-checkpoint validation
  blocks, figures regenerated and overlap-audited by script.
- Resolved the transposed hybrid seed-42 checkpoints (2026-10-08): restored
  each directory's `best_checkpoint.pt` so config label, epoch, and
  `best_val_fg_miou` match the directory's run record. MD5 provenance and the
  correction are recorded in ADR 0014; run records were not touched. Added a
  provenance guard test (`test_checkpoint_provenance_matches_catalogue_entry`)
  that fails fast if any catalogue checkpoint's label/epoch/metrics disagree
  with its record.
- Swept root/research/alignment/archive references (2026-10-08): removed stale
  present-tense "demo default is pilot15_hybrid" from the registry, corrected
  "records are ignored" claims (the five run records and registry are tracked),
  updated the ADR ranges in README/init/CLAUDE to 0001–0015, reworded
  `evaluate_run.py`/`small_damage.py` docstrings that cited the deleted
  `segmentation-experiment-config.md`, and recorded ADR 0015 for the fact that
  no `archive/` tree exists in this checkout (provenance = registry + Git
  history `0480d35..c606e12^`).
- Reconciled deliverables (2026-10-08): the deck (`AutoInspect-X_Capstone.pptx`)
  still showed `archive/` in its repository map and "Superseded work goes to
  archive/"; both were reworded (slide 13), and every slide metric was
  re-verified against the recorded catalogue.
- Ran the full quality gates green on 2026-10-08 (see Validation status).

## Active

None — the open items from the 2026-10-08 session are resolved (checkpoint
swap with ADR 0014, stale-reference sweep with ADR 0015, deliverable
reconciliation, full gates). Remaining work is capture in "Known limitations"
and "Next recommended task" rather than active implementation.

## Current model evidence

| ID | Architecture | Seed | Status | Best val foreground mIoU | Best epoch | Record state |
|---|---|---:|---|---:|---:|---|
| `final60_baseline_seed42` | ResNet34UNet | 42 | CONTROLLED | 0.6676585078 | 44 | recorded |
| `final60_baseline_seed1337` | ResNet34UNet | 1337 | CONTROLLED | 0.6681153178 | 50 | recorded |
| `final60_hybrid_seed42` | HybridSegmentation | 42 | CONTROLLED | 0.6701672077 | 49 | recorded; early stop 59 |
| `final60_hybrid_seed1337` | HybridSegmentation | 1337 | CONTROLLED | 0.6731674075 | 47 | recorded; early stop 57; resume metadata retained |
| `final100_hybrid_seed42` | HybridSegmentation | 42 | EXPLORATORY | 0.6715497971 | 58 | `PARTIAL_RECONSTRUCTED_FROM_CHECKPOINTS`; `completed: false` |

The final-100 record observed periodic checkpoints from epochs 54 through 84
but lacks complete history, continuation metrics, and termination reason.

## Documentation deliverables

- `README.md` — current product, catalogue, evidence, and artifact policy.
- `RUNBOOK.md` — local operation, API selection, training, and validation.
- `MEMORY.md` — compact current facts and unresolved decisions.
- `AUTOINspectX_PROJECT_STATE.md` — consolidated state snapshot.
- `docs/architecture/overview.md` — current system architecture.
- `docs/research/implementation-alignment.md` and
  `docs/research/problem-definition.md` — research/code reconciliation.
- `AutoInspect-X_Research_Report_Corrected.md` — research source of truth;
  current catalogue correction must remain clearly dated and qualified.
- `AutoInspect-X_Capstone.pptx` and `Capstone report/` — regenerate or amend
  only from verified current evidence. The deck was reconciled against the
  five-entry catalogue on 2026-09-25 (pilot-era metrics and three-seed claim
  removed) and again on 2026-10-08 (archive/ tree line and "Superseded work
  goes to archive/" reworded; metrics re-verified). `Capstone report/` holds
  the 82-page Kislay report `.docx` (user-edited 2026-10-07) plus the five
  team-member `Group Report/` PDFs; their catalogue tables match the recorded
  metrics, but the ADR count ("thirteen ADRs") and the `archive/` frame-copy
  sentence are now stale and should be updated in the next document pass (the
  deleted standalone Phase-I PDF was removed by the user).
- `docs/research/literature_review.tex/.pdf` — preserve verified literature;
  do not add model-performance claims without sources. Recompiled with Tectonic
  on 2026-09-25: 10 pages, 30 references, no unresolved citations.
- `docs/research/conference_paper/paper.tex/.pdf` plus `figures/` — 6-page IEEE
  conference paper with `references.bib` copy and a committed figure generator
  (`figures/make_figures.py`, output `figure_data.json`). Rebuild with
  `tectonic -X compile paper.tex` inside that directory; keep the controlled vs
  exploratory wording and the small-damage-slice gap intact.

## Known limitations

- Only two controlled seeds are present; a third seed is not present.
- RQ2 confidence-honesty operational definition and research summary are
  pending.
- The final-100 history cannot be reconstructed beyond the artifacts listed in
  its run record.
- OCR completed the textual audit of the cinematic frames; direct visual
  interpretation was unavailable in the current tool environment.
- Single-photo outputs do not establish hidden damage, physical scale, repair
  action, or cost.

## Validation status

Full gates run on 2026-10-08 with the `ai` conda environment and Node 22:

- `ruff check` and `ruff format --check` clean; `mypy` strict clean over
  `apps/ ml/ tests/` (re-verified on all three changed Python files).
- Full `pytest tests/`: 151 passed, 1 skipped.
- Frontend `build` (Next.js): pass; `typecheck`/`lint` unchanged since the
  previously green run.
- Full Playwright run: 34 passed, 8 skipped (intentional desktop-only engine
  journeys on tablet and mobile, via `test.skip`).
- Literature review compiles to 10 pages with no unresolved citations.
- Conference paper is 6 compiled pages with no overfull box or unresolved
  citation (verified 2026-10-08).
- `git status --short --branch`: on `main`, no ahead/behind; only expected
  doc/deliverable edits and the two new ADRs plus the conference-paper
  deliverable are uncommitted. No secret value is present in tracked files;
  `.env`, datasets, weights, and `storage/` remain git-ignored.

The 2026-09-25 run reported 147 passed; the current 151 count includes the new
checkpoint-provenance guard (5 parametrisations).

Two environment-driven defects were fixed rather than papered over: the
git-ignored `.env` leaked `MODEL_ID` into tests of the legacy checkpoint route,
and the responsive status chip was asserted as visible on viewports where it is
deliberately hidden.

## Next recommended task

No implementation task is outstanding. Suggested next steps, in order of value:

1. User reviews the conference paper PDF and the two new ADRs (0014, 0015),
   then approves committing the deliverables (documents are never committed
   without an explicit request).
2. In the next document pass, update the `Capstone report/` `.docx` and the
   `Group Report/` PDFs: replace "thirteen ADRs" with fifteen, and reword the
   sentence that says the 156 unused cinematic frames "were moved to archive/"
   (no archive tree exists; ADR 0015).
3. Research: lock the RQ2 confidence-honesty operational definition, add a
   third controlled seed, and decide whether to run the frozen test split.

## Capstone2 — 2026-12-14 — third architecture

- Completed §3.4. Both MiT candidates passed five-epoch, batch-four AMP smoke runs. ADR 0016 selects B1 for seeds 42, 1337 and 2024.
- Created the SegFormer model, offline Colab package builder and guide, ADR 0016 and SegFormer checkpoint tests. Updated training, evaluation, inference, the model catalogue and contracts, selector coverage, and the weights ignore rule.
- Verified the unpacked training archive with network access blocked. New checkpoints preserve EMA inference values separately from raw optimizer-matched parameters.
- Next experiment: run the three controlled CarDD arms on Colab and review the checkpoints and run records. Release the planned catalogue entry after the seed-42 result is available. Final checkpoints, comparative scores and a registry result for SegFormer await those runs.

## Capstone2 — 2026-12-14 — bounded Colab fine-tuning

- Completed §3.5. The optional packaged sweep defines five SegFormer-B1 trials that vary one factor at a time. Budget per complete pass is 20 trial-epochs and at most 2,560 optimizer steps on a fixed CarDD training subset.
- Added the sweep launcher, ADR 0017 and regression tests. Updated the trainer, Dice/Focal loss, Colab package builder and guide, and the experiment workflow. Completed trials store resolved settings and exploratory status.
- The sweep awaits execution on Colab. The next task is to run the optional sweep after the controlled runs and use the validation ranking to select a recipe for full-data, multi-seed confirmation.

## Capstone2 — 2026-12-14 — continuation (phase-gated, this session)

Pre-flight (verified): branch `capstone2`, tag `capstone1-final` present; `ai` env OpenCV `4.13.0`; protected 5 checkpoint SHA-256s recorded to `/tmp/c1_checksums_before.txt` and re-verified unchanged after work. Baseline/full gates after fixes: `ruff check` PASS, `ruff format --check` PASS (96 files), `mypy apps/ ml/ tests/` PASS (96 files), `pytest tests/ -q -ra` PASS (`177 passed, 1 skipped, 11 warnings`).

### Phase 1 — review findings (DONE)
- F-001: isolated offline SegFormer-B1 load evidence written to `docs/review/segformer_offline_load.json` (`HF_HUB_OFFLINE=1`/`TRANSFORMERS_OFFLINE=1`; missing=0, unexpected=0, mismatched=0, matched_or_loaded=194, encoder_tensor_count=192, weight SHA-256 recorded). B0 not packaged/no B0 offline artifact. Added `tests/test_segformer.py::test_offline_mit_b1_load_has_zero_mismatch`.
- F-003: `ml/training/colab_sweep.py` now reuses a trial only when record is complete (config+git_revision match, epochs_detail length==epochs, valid best miou/epoch) and `best_checkpoint.pt` exists and loads; incomplete/interrupted records rerun. Added `tests/test_colab_sweep.py::test_incomplete_trial_record_is_not_reused`.
- F-006: `ml/training/class_stats.py` no longer overwrites tracked `ml/datasets/reports/train2017_class_stats.json`; invalid/missing cache recomputes to `ml/datasets/reports/capstone2/<split>_class_stats.json`. Tracked cache confirmed unchanged by git diff. Added `tests/test_verify_cardd.py::test_class_stats_does_not_overwrite_tracked_cache`. ADR 0018 documents why old cache fails validator (sampling weights min -0.2030484838127009, max 3.0, 2382 values < 1.0; validator requires finite [1.0,3.0]) and that Capstone1 foreground class weights match all 5 run records.

### Phase 2 — status checklist (DONE)
- Wrote `docs/review/STATUS_CHECKLIST.md` with DONE/PARTIAL/NOT STARTED evidence. Key gaps: compare_runs.py missing; ablation records missing; small-damage slice not in training run records (only evaluation_summary.json); no fresh 5-epoch Capstone2 smoke matrix for baseline/hybrid/SegFormer; B0 not packaged; normalisation path consistency not fully audited.

### Phase 3 — external dataset audit (DONE, STOP for approval)
- Audited downloaded raw datasets in `datasets/external/` (untouched): `ai_proyect_car_damages_seg` (CC BY 4.0, 2357 images/6619 anns, 640x640 stretch+augs per README), `car_damage_1` (BY-NC-SA 4.0, 4658/11805), `car_damage_2` (CC BY 4.0, 1486/418, no valid split). Wrote `ml/datasets/reports/capstone2/<name>/audit.json` + contact sheets (random 50 + worst 20) and `ml/datasets/reports/capstone2/audit_summary.json`.
- Findings: ai_proyect has 323 near-duplicate/leakage matches vs CarDD including 13 val/test leaks (hard blocker), duplicate annotation IDs, augmentation/duplicate groups, mixed/ambiguous classes. car_damage_1 has coarse/non-CarDD labels + BY-NC-SA licence constraint, duplicate IDs, 0 CarDD leaks by bounded check. car_damage_2 has 2444 missing masks/bboxes, opaque labels, 0 leaks by bounded check.
- No dataset admitted. No `cardd_v2` built. Class mapping proposal recorded as candidates/excludes only; no labels remapped.
- UNVERIFIED: visual semantic mask-quality beyond contact sheets/heuristics; embedding near-duplicate check not run; full cross-dataset near-duplicate check not completed; licence/legal compatibility beyond README text.
- **STOP:** waiting for user reply `approved` before Phase 4.

### Phase 4 — build cardd_v2 (BLOCKED for augmentation; control built)
- External augmentation NOT admitted (all 3 audited datasets reject-recommended; no explicit admission/cleanup rules). No external images/labels merged.
- Built local CarDD-only `datasets/cardd_v2/` control (gitignored): val/test/train point to original CarDD splits, annotations copied unchanged, `manifest.json` records no admitted external datasets. Report: `ml/datasets/reports/capstone2/cardd_v2/REPORT.md`.
- Added `ml/datasets/dataset_paths.py`; train/eval accept `--dataset cardd|cardd_v2` and record `dataset_version`.

### Phase 5 — accuracy work / smokes (PARTIAL, CarDD-only)
- Added `ml/evaluation/compare_runs.py` (run/eval summary comparison). `evaluate_run.py` now mirrors key eval metrics (incl. small-damage slice) into `run_record.json["evaluation"]` when evaluation is run; eval summary path aligned to `evaluation/evaluation_summary.json`.
- Ran 5-epoch smoke-only checks (batch 4, grad accum 1, AMP/CUDA, 16 train/8 val, seed 42, CarDD-only, smoke labels not registered): `smoke_c2_phase5_baseline`, `smoke_c2_phase5_hybrid`, `smoke_c2_phase5_segformer` (local mit-b1 weights). All EXPLORATORY; no quality claim.
- Not done: admitted augmented `cardd_v2` training, ablation records, EMA/flip-TTA changes.

### Phase 6 — packaging/docs/gates (PARTIAL)
- Updated `docs/colab/COLAB_GUIDE.md` with `--dataset` usage and smoke/compare commands; updated `scripts/package_for_colab.py` manifest for new files.
- Gates after changes: ruff PASS, ruff format PASS, mypy PASS, pytest PASS (`181 passed, 1 skipped, 12 warnings`). Capstone1 5 checkpoint SHA-256s unchanged.
- Not done: commit/tag/push (forbidden), full Colab run, frontend checks (not changed by this pass), any external-dataset admission.

### Files created/changed this session
- Created: `docs/review/segformer_offline_load.json`, `docs/review/STATUS_CHECKLIST.md`, `docs/decisions/0018-capstone2-class-stats-cache-and-research-deps.md`, `ml/datasets/reports/capstone2/*` audit JSONs/contact sheets/summary.
- Changed: `ml/training/class_stats.py`, `ml/training/colab_sweep.py`, `ml/training/train.py` (atomic_json_write export/use), `tests/test_segformer.py`, `tests/test_colab_sweep.py`, `tests/test_verify_cardd.py`, `docs/colab/COLAB_GUIDE.md`.
- Protected evidence unchanged (checksums OK; no diff to protected paths).

## Capstone2 — 2026-12-16 — Colab handoff

- Curated CarDD v2 corrects 25 train-only COCO area fields. The controlled and improved arms exclude audited external exports. The optional exploratory manifest uses 558 deduplicated weak-label images.
- Training records the configured ablation, dataset manifest hash, EMA usage, per-class metrics and the small-damage validation slice. Evaluation supports explicit split selection. Colab packaging includes the launcher and the single training guide.
- The remaining user task is to run the controlled tiers in Colab, select by validation and return the run records, checkpoints and evaluation outputs.

## Capstone2 — 2026-12-16 — local accuracy evidence

- Reproduced all five historical validation scores from saved EMA shadows. Measured plain, TTA, ensembles, calibration, and cross-fitted decision rules on validation only. Adopted evaluation-only replay flags where both halves cleared the predeclared bar.
- Completed eight-image memorization tests, the 640-pixel AMP matrix, optimizer/loss/sampler audits, and the separate train-only label-review candidates.
- Prepared the additional Colab ablations. Next, run the controlled reference and the isolated sampling/weight interventions first, then review the train-only candidates. No final test metrics were produced.

## Capstone2 — 2026-12-16 — default hybrid EMA replay

- Completed the validation-only default hybrid EMA replay. Multiscale flip passed both original 405-image halves. Horizontal flip was within noise under the two-half rule. [Replay results](docs/review/default_hybrid_ema_tta.md)

## Capstone2 — Optional default hybrid EMA evaluation

- Added `--ema-multi-scale-tta` as an opt-in validation mode for the verified default hybrid archive. Its separate evaluation summary records EMA and TTA provenance. The Colab guide contains the replay command.

## Capstone2 — All-four restored EMA comparison

- Completed the validation replay on the original two halves. The ensemble passed against plain hybrid EMA and remained within noise against hybrid EMA multiscale. [Paired results](docs/review/all_four_ema_ensemble.md)

## Capstone2 — Optional all-four EMA evaluation

- Added `--ema-all-four-ensemble` for validation replay with separate member provenance and the prior within-noise verdict against EMA multiscale. The Colab guide includes the command.

## Capstone2 — 2026-12-16 — closure and Colab handoff

- Validation geometry, size-domain metrics, calibration and the two-reference paired comparison are linked from [current status](docs/review/capstone2_status.md). The optional evaluation and training flags, human-review package, timing command and screen composition are ready for the Colab workflow.
- Local GPU feasibility is recorded in the [smoke matrix](docs/review/smoke_matrix.md). The current test gate is 195 passed, 1 skipped and 8 deselected to keep protected dataset paths out of local verification.
- Pending owner decisions are the Colab time budget, reviewed label decisions and optional replays. Next task is to run the full-data timing step, then the controlled tier. [Training guide](docs/colab/TRAINING.md)
