# MEMORY.md — AutoInspect-X

Compact record of the current repository facts. Historical reasoning and old
experiment results remain in the ADRs, archived documents, and Git history.

> **Integrity anchor:** four controlled runs use the two available seeds
> `42` and `1337`; this is not a completed three-seed study. The
> `final100_hybrid_seed42` record is exploratory and
> `PARTIAL_RECONSTRUCTED_FROM_CHECKPOINTS`. No architecture superiority,
> statistical significance, or completed final-100 claim is supported.

## Current state — 2026-09-25

- Product scope is photo-first vehicle damage segmentation with an honesty
  contract. Repair cost, repair action, hidden damage, physical cm² area, and
  the questionnaire flow are out of scope under ADR 0011.
- The backend exposes an explicit five-model catalogue through `GET /models`.
  The frontend loads the catalogue and persists the selected model in the
  inspection session.
- `final60_hybrid_seed42` is the current default. `MODEL_PATH` and
  `MODEL_VERSION` remain legacy/custom compatibility settings, not the normal
  catalogue path.
- Session model selection is accepted before analysis and locked once
  inspection evidence exists. Unknown IDs return `MODEL_NOT_FOUND`; locked
  changes return `MODEL_SELECTION_LOCKED`.
- `ml/inference/engine.py` dispatches from checkpoint `model_arch` metadata and
  reports the selected model ID. The API does not import training code.

## Conference paper — 2026-10-08

- `docs/research/conference_paper/paper.tex` + `paper.pdf` is a 6-page IEEE
  conference paper (exactly 6 compiled pages), 16 references drawn from
  `docs/research/references.bib`, sections I–VII plus abstract, index terms,
  and acknowledgment. Compiles with
  `tectonic -X compile paper.tex` from inside the directory.
- Figures: `conference_paper/figures/make_figures.py` regenerates all three
  figures (and `figure_data.json`) from `run_record.json` only; it uses a
  matplotlib-native text-extent audit for overlap checking because
  `pdftotext -bbox` reports false overlaps for STIX (CID TrueType) text.
- Content contract honored: controlled four-run comparison only, exploratory
  `final100_hybrid_seed42` reported separately as partial, no significance or
  superiority claim, no test-split number, no small-damage slice result (the
  slice is defined but absent from every run record), no cost/area claims.
- Verified: 6 pages, 0 overfull boxes, 0 unresolved citations, all section
  headings, both tables, three figures, and every reported number re-derived
  from the run records (per-class deltas computed from unrounded values).
- Preamble uses `mathptmx` + `[T1]{fontenc}` so the body is Times-compatible
  (NimbusRom) and figures use STIX; without them Tectonic falls back to Latin
  Modern and emits `TU/ptm` font warnings.

## Active model evidence

| Model ID | Architecture | Seed | Status | Best val foreground mIoU | Best epoch |
|---|---|---:|---|---:|---:|
| `final60_baseline_seed42` | ResNet34UNet | 42 | CONTROLLED | 0.6676585078 | 44 |
| `final60_baseline_seed1337` | ResNet34UNet | 1337 | CONTROLLED | 0.6681153178 | 50 |
| `final60_hybrid_seed42` | HybridSegmentation | 42 | CONTROLLED | 0.6701672077 | 49 |
| `final60_hybrid_seed1337` | HybridSegmentation | 1337 | CONTROLLED | 0.6731674075 | 47 |
| `final100_hybrid_seed42` | HybridSegmentation | 42 | EXPLORATORY | 0.6715497971 | 58 |

The final-100 record contains a best checkpoint and periodic evidence observed
at epochs 54–84, but no complete history or termination reason. It is not a
matched comparison. The hybrid seed-1337 run retains its resume metadata.

## Evidence and storage

- CarDD-COCO official split counts measured locally: train `2,816`, validation
  `810`, test `374`.
- CarDD segmentation labels are REAL GROUND TRUTH for the dataset; model
  outputs are MODEL PREDICTION; image-relative area ratios are DERIVED
  FEATURES.
- Active experiment directories retain `best_checkpoint.pt` and
  `run_record.json` only. The run records and `ml/experiments/registry.json`
  are tracked; checkpoints, weights, datasets, `.env`, and storage content are
  git-ignored.
- Pilot and legacy experiment provenance lives in `ml/experiments/registry.json`
  (entries marked `SUPERSEDED`). No `archive/` tree exists in this checkout;
  the deleted archive documents are recoverable from Git history `c606e12^`
  (ADR 0015).
- The local `.env` was changed to use `MODEL_ID=final60_hybrid_seed42`; it also
  contains a secret credential and remains ignored.
- The live cinematic scene 4 retains 84 OCR-audited frames. Frames 085–240,
  which contained obsolete repair-action and repair-cost copy, were removed
  from the repository and are not served.

## Product contract

1. Create a session and optionally select a catalogue model.
2. Upload one photo.
3. Run the capture-quality gate.
4. On rejection, return `QUALITY_FAILED` with retake guidance and no mask.
5. On acceptance, run the selected architecture and return predicted classes,
   normalized area ratios, confidence, honesty flags, model metadata, and an
   overlay.
6. Optionally store consent and continue grounded chat.

The assistant is LangChain ChatGroq when configured, otherwise the
`StubAssistant`. It is not the segmentation model and cannot create ground
truth or cost/repair claims.

## Current validation

Verified on 2026-09-25 with the `ai` conda environment (Python 3.12.13) and
Node 22, on commit `931822c` plus the current uncommitted working tree:

- Backend: `ruff check` and `ruff format --check` clean over
  `apps/ ml/ tests/ conftest.py`; `mypy` strict clean over `apps/ ml/ tests/`
  (89 files); full `pytest tests/` green — 147 passed, 10 warnings.
- Frontend: `npm run lint -- --max-warnings=0`, `npm run typecheck`, and
  `npm run build` all pass.
- Browser E2E: full Playwright run green — 34 passed, 8 skipped. The skips are
  the intentional desktop-only engine journeys repeated on tablet and mobile;
  the desktop journeys ran against the real
  `final60_hybrid_seed42` checkpoint.
- Documentation: `docs/research/literature_review.tex` compiles with Tectonic to
  a 10-page PDF with 30 references and no unresolved citations. Remaining
  output is Underfull-box typography plus Tectonic's known `.bbl`-change rerun
  loop, neither of which affects content.
- Deliverables: `Capstone report/` regenerates to 82 A4 pages with a converged
  TOC (49 rows), LOF (22 rows) and 15 code listings whose longest source lines
  survive rendering; `AutoInspect-X_Capstone.pptx` has 17 slides with no
  remaining pilot-era metric, seed-count or cost claim.
- The `public/4/` textual OCR audit is complete; direct visual interpretation
  was unavailable in the current tool environment.

Two environment-driven defects were found and fixed while running the matrix:
the repository `.env` (git-ignored) leaked `MODEL_ID` into API tests that
exercise the legacy configured-checkpoint route, and the header connectivity
chip is intentionally hidden below the `sm` breakpoint, which the shell and
responsive specs asserted as visible on every viewport.

## 2026-10-08 follow-up session

- Resolved the transposed hybrid seed-42 checkpoints. After the swap, each
  directory's `best_checkpoint.pt` matches its run record (label, epochs, seed,
  arch, epoch, best value). MD5 identities are recorded in ADR 0014; run
  records were not touched. `final60_hybrid_seed42` serves epoch-49
  (0.6701672077) and `final100_hybrid_seed42` holds epoch-58 (0.6715497971).
  A guard test (`test_checkpoint_provenance_matches_catalogue_entry`, 5 cases)
  now fails fast on any future mismatch.
- Swept stale references: the registry `status_reason` of `pilot15_baseline`
  no longer says "demo default is pilot15_hybrid" (the default is
  `final60_hybrid_seed42`, ADR 0012); docs no longer describe the run records/
  registry as "ignored" (they are tracked; weights stay ignored); ADR ranges
  now read `0001–0015`; deck slide 13 archive/ lines were reworded; and
  `evaluate_run.py`/`small_damage.py` no longer cite the deleted
  `docs/research/segmentation-experiment-config.md`.
- ADR 0015 records that no `archive/` tree exists in this checkout: pilot and
  legacy provenance lives in the tracked `ml/experiments/registry.json`; the
  deleted archive documents are recoverable from Git history
  `0480d35..c606e12^`; cinematic frames 085–240 and the pilot experiment
  directories are not present on this machine.
- Full gates re-run green 2026-10-08: `pytest` 151 passed / 1 skipped; `ruff`
  clean; `mypy` clean; Next.js `build` pass; Playwright 34 passed / 8
  intentional skips.

## Open items

- Lock the RQ2 confidence-honesty operational definition.
- Decide whether a third controlled seed and a reproducible `research_summary.md`
  are required before making a comparative claim.
- Recover final-100 history only from an original log or rerun; do not invent
  missing epochs.
- `research_summary.md` and the report/presentation regeneration tooling are not
  in the repository: the report and deck are produced by an out-of-tree
  generator kept outside the worktree. Decide whether that generator should be
  committed so the deliverables are reproducible from the repository alone.
- The `Capstone report/` `.docx` and `Group Report/` PDFs match the catalogue
  numbers but still say "thirteen ADRs" and that the 156 unused frames "were
  moved to archive/"; both are stale (fifteen ADRs; no archive tree, ADR 0015).
  Fix in the next document pass by the user; the files are user-managed
  `.docx`/PDF deliverables, not repository code.

## Invariants

- Keep REAL GROUND TRUTH, WEAK LABEL, SYNTHETIC LABEL, DERIVED FEATURE,
  MODEL PREDICTION, and ASSUMPTION distinct.
- Do not add cost-like output or physical-area claims without a new ADR.
- Do not claim superiority from the current two-seed values.
- Do not commit secrets, checkpoints, datasets, or ignored experiment files.
- Archive superseded material with provenance; do not silently delete it.

## Capstone2 — 2026-12-14 — SegFormer-B1

- ADR 0016 records both five-epoch feasibility probes on the 4 GB RTX 3050 Laptop. At 512×512, batch four and AMP, measured device peaks were 1,592 MiB (B0) and 2,346 MiB (B1). Local smoke subsets comprised eight train and four validation images. The official test images were excluded.
- Training accepts `--model segformer` and writes `segformer_b1`. Evaluation and inference reconstruct that exact variant. The sixth catalogue entry, `c2_segformer_b1_seed42`, is pending and unavailable for inspection. The default is `final60_hybrid_seed42`.
- The offline zip includes original, hash-verified pretrained weights for all three arms. An isolated, network-blocked load matched all 192 B1 encoder tensors and produced seven full-resolution logits. The segmentation and deep-supervision heads initialize for each seed. Existing transformers 5.9.0 supplied the model.
- Fixed EMA checkpoint serialization for future runs and retained legacy resume compatibility. Local smoke runs skip the registry. The five Capstone1 checkpoints matched their preflight SHA-256 hashes.
- The tracked CarDD class-statistics cache contains old sampling weights rejected by the existing trainer. The bundle derives a fresh cache from the official train split on first use. The tracked cache retains its original contents.
- Baseline tooling note: the two Ruff commands in CLAUDE.md mention a missing root conftest.py. The actual source trees pass. `tests/conftest (2).py` is an unused path bootstrap that points to the tests directory. Separate cleanup is recommended. No packages installed during this task.

## Capstone2 — 2026-12-14 — optional fine-tuning sweep

- The Colab training archive includes `ml/training/colab_sweep.py`. ADR 0017 specifies five independent SegFormer-B1 trials using seed 42, a shared 512-image CarDD training subset and four epochs each. Validation uses the full official validation split at 512×512 throughout.
- The four exploratory changes are lower backbone/head peak learning rates, higher AdamW decay, a different Dice/Focal mix at all three supervision levels, and 384×384 training inputs. The reference mix and training size are 0.50/0.50 and 512×512.
- Trial configs and run records identify the sweep, trial, actual loss settings, effective data and optimizer settings, and source revision. Results use separate labels and exploratory registry entries. The trainer writes JSON through a temporary file so completed records survive interrupted writes.
- Local work covered configuration, loader and loss tests, packaging, lint and type checks. No local sweep trial, measured tuning score or new dependency was produced.

## Capstone2 — 2026-12-14 — continuation session (phase-gated)

- Pre-flight/gates (verified): branch `capstone2`, tag `capstone1-final`; OpenCV 4.13.0 in `ai` env; 5 Capstone1 checkpoint SHA-256s recorded in `/tmp/c1_checksums_before.txt` and unchanged after work. Gates: ruff PASS, ruff format PASS, mypy PASS (96 files), pytest PASS (`177 passed, 1 skipped, 11 warnings`).
- Phase 1 fixes landed: `docs/review/segformer_offline_load.json` proves offline MiT-B1 load missing/unexpected/mismatched=0 (192 encoder tensors, hash recorded; B0 not packaged). `ml/training/colab_sweep.py` rejects incomplete/interrupted trials (needs complete record + loadable checkpoint). `ml/training/class_stats.py` never overwrites tracked Capstone1 cache; derived cache goes to `ml/datasets/reports/capstone2/<split>_class_stats.json`. Tests added for all three.
- ADR 0018 records: tracked `train2017_class_stats.json` foreground weights match all 5 Capstone1 run records, but sampling weights are invalid for current validator (min -0.2030484838127009, max 3.0, 2382 < 1.0; requires finite [1.0,3.0]); roboflow is research-only/local-download only, not runtime/CI dep.
- Phase 2 checklist: `docs/review/STATUS_CHECKLIST.md` (compare_runs.py missing; ablations missing; small-damage only in evaluation_summary.json; no fresh 5-epoch Capstone2 smoke matrix; B0 not packaged).
- Phase 3 audit (STOP gate): audited `datasets/external/ai_proyect_car_damages_seg`, `car_damage_1`, `car_damage_2`; wrote per-dataset `audit.json`, contact sheets, `audit_summary.json` under `ml/datasets/reports/capstone2/`. Recommendation: reject all for controlled `cardd_v2` now. ai_proyect has 323 CarDD near-dups incl 13 val/test leaks + mixed classes/augmentation artifacts; car_damage_1 is BY-NC-SA + coarse labels; car_damage_2 has 2444 missing masks/bboxes + opaque labels. No dataset admitted; no cardd_v2 built; no labels remapped.
- UNVERIFIED: visual semantic QA beyond contact sheets/heuristics; embedding near-dup not run; full cross-dataset near-dup not completed; licence compatibility beyond README.
- Phase 4 (no admission): built local CarDD-only `datasets/cardd_v2/` control (gitignored; val/test identical to CarDD; manifest excludes all 3 external datasets). Added `ml/datasets/dataset_paths.py` and `--dataset` support in train/eval (records `dataset_version`). No external images/labels merged.
- Phase 5 (smoke-only): added `ml/evaluation/compare_runs.py` and additive eval-metric mirroring into `run_record.json` on evaluation. Ran 5-epoch CarDD-only smokes (batch 4, grad accum 1, AMP/CUDA, 16/8 subset, seed 42) for baseline/hybrid/SegFormer in gitignored `smoke_c2_phase5_*` dirs; not registered. EXPLORATORY only.
- Phase 6 partial: Colab guide + package manifest updated; ruff/mypy/pytest PASS (`181 passed, 1 skipped`); 5 Capstone1 checkpoint SHA-256s unchanged. Still blocked on explicit external-dataset admission for real augmented cardd_v2.

## Capstone2 — 2026-12-16 — pre-Colab completion

- ADRs 0019–0021 define curated CarDD v2, the one-factor ablation plan and the controlled and improved arms. Curation changes area metadata only. The 810 validation and 374 test annotations are byte-identical. The optional external arm contains 558 deduplicated weak-label images and is kept separate.
- Weight audit confirmed strict ResNet34 initialization, effective historical foreground weights and all five saved best-epoch/validation records. The unused ResNet classifier is frozen. Optional ImageNet normalization is tracked across training, evaluation and inference.
- Training computes best-checkpoint small-damage validation metrics, records augmentation and sampling, and saves checkpoints atomically with resume history and RNG state. Evaluation defaults to validation. The SegFormer entry requires its checkpoint and matching full controlled run record.
- The Colab guide defines a validation-only selection rule for one final test checkpoint. Local outputs in smoke directories are feasibility checks. Colab experiments and final results await the user.

## Capstone2 — 2026-12-16 — validation-only accuracy study

- Checkpoint audit found EMA versus raw serialized weights are distinct for all five Capstone1 archives. Applying their saved EMA shadows recovers every recorded score within 0.00005.
- H42 flip and multiscale replay pass the two-half threshold on raw served weights. The all-four ensemble also passes as exploratory evaluation. The three tuned decision-rule families stay within noise. ADR 0022 proposes foreground reliability metrics. ADR 0023 records the evaluation-only adoptees.
- The training audit records actual 1:3 peak encoder/head LR, CarDD train p25 area 3,013.5 px, and uneven exposure from the audited sampler. The ignore footprint regression, AMP loss audit, copy-paste and optional objective flags are covered, and Colab contains one-factor arms. Test-split data was excluded from local analysis and gates.

## Capstone2 — 2026-12-16 — default hybrid EMA TTA

- Plain H42 EMA reproduced the earlier per-image confusion matrices exactly. The pooled change was +0.0138 for multiscale and +0.0081 for horizontal flip. Only multiscale passed both validation halves. The replay used the original folds, paired bootstrap and checkpoint buffers. [Replay evidence](docs/review/default_hybrid_ema_tta.md)

## Capstone2 — EMA multiscale CLI

- `python -m ml.evaluation.evaluate_run --dataset cardd --run-dir final60_hybrid_seed42 --split val2017 --amp --ema-multi-scale-tta` replays the verified default hybrid with its restored EMA weights and six TTA views. The result is written to `ml/experiments/analysis_final60_hybrid_seed42_ema_multiscale/evaluation_summary.json`. The production inference path is separate.

## Capstone2 — All-four restored EMA replay

- Equal softmax averaging of all four controlled EMA shadows reached 0.6908 validation foreground mIoU, 0.0763 foreground ECE and 64.7 ms/image. It passed both halves against plain EMA (+0.0206 pooled). Its gain versus EMA multiscale was within noise (+0.0067 pooled, 95% CI −0.0016 to +0.0156). [Replay evidence](docs/review/all_four_ema_ensemble.md)

## Capstone2 — All-four EMA evaluation CLI

- `--ema-all-four-ensemble` averages the four verified checkpoints’ single-view probabilities after restoring each EMA shadow. The validation summary lives under `ml/experiments/analysis_all_four_ema_ensemble/` and records the prior within-noise comparison with EMA multiscale.

### Capstone2 closure — 2026-12-16

- The restored default EMA reproduces the Capstone1 recorded score; the API serves the archived raw weights. Serving EMA is proposed in ADR 0024. Optional all-four versus EMA multiscale is within noise on accuracy, with lower measured latency and ECE for all-four.
- Validation-only evidence, training flags, paired selection tools, short smoke results and manual Colab gates are indexed in [Capstone2 status](docs/review/capstone2_status.md). Human label overrides default to empty.
