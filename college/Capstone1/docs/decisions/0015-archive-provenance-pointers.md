# ADR 0015 — Provenance pointers after the archive tree removal

Status: **Accepted** (2026-10-08).

## Context

A sweep for stale references (2026-10-08) found that the current checkout
contains no `archive/` directory, while several current-state documents still
pointed readers at it:

- `archive/docs/`, `archive/legacy-code/`, `archive/IEEE-conference-template-062824/`,
  and `archive/README.md` were tracked and were deleted by commit `c606e12`
  ("modified", 2026-09-25). They remain recoverable from Git history
  (`0480d35..c606e12^`).
- `archive/experiments/` (git-ignored) and `archive/cinematic/legacy-public-4/`
  were never tracked and are absent from the working tree, so the pilot
  experiment directories and cinematic frames 085–240 are not present on this
  machine. `public/4` retains the 84 live frames 001–084, and the empty
  directories `storage/models/pilot15_baseline` and
  `storage/models/pilot15_hybrid` are the only surviving pilot paths.
- Pilot and legacy provenance does survive in the tracked
  `ml/experiments/registry.json` (status `SUPERSEDED`, with `status_reason`
  text per entry).

Two related factual errors were found in the same sweep:

1. `docs/research/implementation-alignment.md` described
   `ml/experiments/*/run_record.json` and `ml/experiments/registry.json` as
   "ignored". They are tracked in Git (committed before the
   `ml/experiments/` ignore rule); only weights and untracked new files under
   that directory are ignored.
2. The `status_reason` of `pilot15_baseline` in the registry still said, in
   the present tense, "demo default is pilot15_hybrid per the research plan".
   The demo default is `final60_hybrid_seed42` (ADR 0012), and
   `pilot15_hybrid` is itself marked `SUPERSEDED` by the controlled catalogue.

ADR 0012's consequence bullet "Legacy pilot references remain available under
`archive/experiments/`" no longer holds for this checkout.

## Decision

1. Current-state documentation must not assert availability of any `archive/`
   path. Provenance pointers are `ml/experiments/registry.json` for pilot and
   legacy runs, Git history (`0480d35..c606e12^`) for the deleted archive
   documents, and `docs/decisions/` for decisions.
2. The `archive/` tree is not recreated, and no live artifact is moved into
   it, unless content is actually restored from a source of record.
3. Documentation describes the tracked/ignored split precisely: the five
   `run_record.json` files and `registry.json` are tracked; checkpoints,
   datasets, weights, and `storage/` remain git-ignored.
4. The registry `status_reason` text of `pilot15_baseline` is corrected to
   past tense. No metric, status, ID, or experiment record field is changed.
5. ADR 0012 is not edited; this ADR records the correction of its
   `archive/experiments/` consequence bullet. The five-model catalogue
   decision itself is unchanged.
6. The research report's citations to `archive/docs/*` (lines naming
   `cost-multimodal-data-readiness.md` and `segmentation-experiment-config.md`)
   are left unchanged as written, because they are historical provenance
   statements; this ADR records that those files now resolve only through Git
   history.

## Consequences

- A reader following the repository map, run book, or alignment document lands
  on paths that exist, and pilot/legacy provenance is findable through the
  registry and Git history instead of a missing directory.
- No measurement, catalogue entry, or run status changes; this ADR is a
  documentation-integrity correction only.
- If the deleted archive content or the pilot/cinematic artifacts are restored
  from an external backup later, the affected documentation lines can point
  back to `archive/` again under a new ADR.
