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
