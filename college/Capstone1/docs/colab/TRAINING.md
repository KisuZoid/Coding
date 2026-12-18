# Train AutoInspect-X on Google Colab

## Overview

Run the tiers in order and read each gate before spending more GPU time. The hours below are **ESTIMATE**, extrapolated from the workstation smoke matrix. Replace them with the Colab full-data projections before choosing your budget. [Measured smoke matrix](../review/smoke_matrix.md)

| Tier | Runs | Hours, ESTIMATE | Decision |
| --- | ---: | --- | --- |
| 1 · Controlled comparison | 9 | 27–36 | Compare baseline, hybrid, and SegFormer-B1 on original CarDD. |
| 2 · Single-factor and factorial screens | Up to 16 additional | Up to 48–64 | Keep screens that pass the paired validation rule. |
| 3 · Compose and confirm | 3 pilots and up to 2 additional seed runs | 9–20 | Confirm a composed recipe across seeds. |
| 4 · Optional research | 5 sweep trials, plus selected optional runs | Read the sweep ESTIMATE in the timing file and budget separately for full runs | Explore sensitivity, boundary loss, weak labels, or more seeds. |

The validation gate requires a foreground mIoU gain of at least 0.005 and a positive paired 95% CI on both halves and in the pooled result. A smaller gain or a CI including zero is within noise. The comparison output gives the number of tests. Intervals use 1,000 paired image resamples and are unadjusted for family-wise error.

## Build and check the upload package

On your local computer, open a terminal at the repository root. This packages the pinned pretrained weights and only the data needed before final selection.

```bash
python scripts/package_for_colab.py --include-train-val
cd dist/colab
ls -lh autoinspect-c2-training.zip autoinspect-cardd-train-val.zip
sha256sum autoinspect-c2-training.zip autoinspect-cardd-train-val.zip > SHA256SUMS
for bundle in autoinspect-c2-training.zip autoinspect-cardd-train-val.zip; do
  if unzip -Z1 "$bundle" | grep -Eq '(^|/)([.]env[^/]*|roboflow[.]md|storage|node_modules|test2017)(/|$)|instances_test2017[.]json|best_checkpoint[.]pt'; then
    echo "Unexpected archive entry in $bundle"
    exit 1
  fi
done
sha256sum -c SHA256SUMS
```

The builder prints exact byte sizes and SHA-256 hashes. Keep the datasets in private Drive storage. The separate final test archive is prepared after the validation selection is saved.

## Set up Colab and measure full-data timing

Create a notebook at [Google Colab](https://colab.research.google.com/). Use **Runtime → Change runtime type** to select a GPU. In Google Drive, create `MyDrive/AutoInspectX` and upload the two archives plus `SHA256SUMS`. Paste the following into a Python cell and run it.

```python
from google.colab import drive
drive.mount("/content/drive")
```

Paste the next block into a new cell, including `%%bash`. Each shell cell starts in a fresh shell. The files stay in Drive when the runtime disconnects.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX
sha256sum -c SHA256SUMS
mkdir -p c2-training
unzip -qn autoinspect-c2-training.zip -d c2-training
unzip -qn autoinspect-cardd-train-val.zip -d c2-training
cd c2-training
python -m pip install --index-url https://download.pytorch.org/whl/cu126 torch==2.7.1 torchvision==0.22.1
python -m pip install transformers==5.9.0 opencv-python-headless==4.13.0.92 numpy==2.2.6
nvidia-smi
python -c 'import cv2, torch, transformers; print(torch.__version__, cv2.__version__, transformers.__version__); assert torch.cuda.is_available()'
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
python -m ml.datasets.verify_cardd --data-root datasets/CarDD_COCO --training-only | tee dataset_verify.json
python -m ml.training.colab_runs --list
python -m ml.training.colab_runs smoke_c2_dry_segformer_b1_seed42 --print
python -m ml.training.colab_runs smoke_c2_dry_segformer_b1_seed42
python -m ml.training.colab_timing --output colab_timing.json
cat colab_timing.json
```

The data check verifies the training and validation annotation hashes and visits a full training epoch without a model. The timing command runs one full-data epoch per model and prints seconds and peak allocated and reserved VRAM. Read `projected_hours` in `colab_timing.json`. If the controlled tier exceeds your available hours, split it across sessions or record a reduced feasibility run and postpone the controlled comparison. If only later tiers exceed your budget, finish the control and defer lower-priority tiers.

## Tier 1 · Controlled comparison

Use original CarDD, the shared Capstone1 recipe, and seeds 42, 1337 and 2024. The current validated class sampler follows the intended recipe. ADR 0018 records the limitations of reconstructing legacy sampling. Train and save per-image validation counts for each run.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
runs=()
for model in baseline hybrid segformer_b1; do
  for seed in 42 1337 2024; do
    label="c2_${model}_seed${seed}"
    python -m ml.training.colab_runs "$label" --skip-nonfinite
    python -m ml.evaluation.evaluate_run --dataset cardd --run-dir "ml/experiments/$label" --split val2017 --amp --save-per-image
    runs+=("$label")
  done
done
python -m ml.evaluation.compare_runs --markdown "${runs[@]}" | tee tier1_summary.md
mkdir -p decisions
for seed in 42 1337 2024; do
  python -m ml.evaluation.compare_runs --pair "c2_baseline_seed$seed" "c2_hybrid_seed$seed" "c2_segformer_b1_seed$seed" --output "decisions/tier1_seed$seed.json"
done
```

**Gate.** Read the seed scores, mean and spread in `tier1_summary.md` and the paired `overall.delta`, `ci95`, and `verdict` in each seed file. A lone seed difference is insufficient evidence of architecture superiority. Begin screening after the full control is recorded, using hybrid seed 42 as the fixed reference.

## Tier 2 · Screen one change at a time

Start with the normalization × encoder BatchNorm factorial at batch four. The raw-input, frozen-BN controls are already in Tier 1, so each architecture needs three added cells. Run the remaining hybrid screens in the order in `hybrid_priority`. The cap includes three conditional label QA arms. Fill the human overrides file only after reviewing the flagged images and CSV. [Arm priority](../review/arm_priority.md) · [Label review instructions](../../ml/datasets/reports/capstone2/label_qa/README.md)

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
mkdir -p decisions
baseline_trials=()
for cell in imagenet_norm bn_train imagenet_norm_bn_train; do
  label="c2_abl_baseline_${cell}_seed42"
  python -m ml.training.colab_runs "$label" --skip-nonfinite
  python -m ml.evaluation.evaluate_run --dataset cardd --run-dir "ml/experiments/$label" --amp --save-per-image
  baseline_trials+=("$label")
done
python -m ml.evaluation.compare_runs --pair c2_baseline_seed42 "${baseline_trials[@]}" --output decisions/baseline_factorial.json
hybrid_trials=()
while read -r label; do
  python -m ml.training.colab_runs "$label" --skip-nonfinite
  python -m ml.evaluation.evaluate_run --dataset cardd --run-dir "ml/experiments/$label" --amp --save-per-image
  hybrid_trials+=("$label")
done < <(python - <<'PY'
import json
from pathlib import Path

plan = json.loads(Path("ml/training/ablation_plan.json").read_text())
overrides = json.loads(Path("ml/datasets/reports/capstone2/label_overrides.json").read_text())
actions = {row["action"] for row in overrides}
for label in plan["hybrid_priority"]:
    flags = plan["trials"][label]
    if "--override-action" not in flags or flags[flags.index("--override-action") + 1] in actions:
        print(label)
PY
)
python -m ml.evaluation.compare_runs --pair c2_hybrid_seed42 "${hybrid_trials[@]}" --output decisions/hybrid_screens.json
```

Run higher-resolution evaluations in separate outputs. Paired screening still uses the common reference grid. For the crop arm, the native evaluation tiles the original image and returns scores on that grid.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
python -m ml.evaluation.evaluate_run --dataset cardd --run-dir ml/experiments/c2_abl_crop_train_seed42 --amp --eval-size native --save-per-image --output-dir ml/experiments/c2_abl_crop_train_seed42/evaluation_native
for size in 640 native; do
  python -m ml.evaluation.evaluate_run --dataset cardd --run-dir ml/experiments/c2_abl_resolution640_seed42 --amp --eval-size "$size" --save-per-image --output-dir "ml/experiments/c2_abl_resolution640_seed42/evaluation_$size"
done
```

**Gate.** Read the factorial cell differences separately by model. In `decisions/hybrid_screens.json`, use `verdict: ADOPT` for promotion. Read the per-class crack, glass, and tire metrics before interpreting a sampling change. Record omitted or interrupted comparisons. If none pass, omit Tier 3.

## Tier 3 · Compose and confirm screening winners

The composer requires a passing paired comparison against the fixed hybrid control. Where winning flags conflict, it uses the larger pooled validation delta. Run the compatible recipe across all models at seed 42. This tests the combined recipe on the same validation data, so interpret the pilots as screening evidence.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
python -m ml.training.compose_winners decisions/hybrid_screens.json --output decisions/composed.json
for model in baseline hybrid segformer_b1; do
  label="c2_improved_${model}_seed42"
  python -m ml.training.colab_runs "$label" --composition decisions/composed.json --skip-nonfinite
  python -m ml.evaluation.evaluate_run --dataset cardd --run-dir "ml/experiments/$label" --amp --save-per-image
  python -m ml.evaluation.compare_runs --pair "c2_${model}_seed42" "$label" --output "decisions/compose_${model}_seed42.json"
done
```

**Gate.** Only if a pilot passes, repeat the passing model with the largest absolute validation foreground mIoU on the other two seeds. This cell selects it from validation only and exits when no pilot passes.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
model=$(python - <<'PY'
import json
from pathlib import Path

passing = []
for model in ("baseline", "hybrid", "segformer_b1"):
    path = Path(f"decisions/compose_{model}_seed42.json")
    result = json.loads(path.read_text())["comparisons"][f"c2_improved_{model}_seed42"]
    if result["verdict"] == "ADOPT":
        passing.append((result["overall"]["candidate_miou"], model))
if not passing:
    raise SystemExit("No composed pilot passed")
print(max(passing, key=lambda item: item[0])[1])
PY
)
runs=()
for seed in 42 1337 2024; do
  label="c2_improved_${model}_seed${seed}"
  python -m ml.training.colab_runs "$label" --composition decisions/composed.json --skip-nonfinite
  python -m ml.evaluation.evaluate_run --dataset cardd --run-dir "ml/experiments/$label" --amp --save-per-image
  python -m ml.evaluation.compare_runs --pair "c2_${model}_seed${seed}" "$label" --output "decisions/compose_${model}_seed${seed}.json"
  runs+=("$label")
done
python -m ml.evaluation.compare_runs --markdown "${runs[@]}" | tee decisions/composed_seed_spread.md
```

Read all three `verdict` values and the observed seed spread. The final selection admits this improved recipe only if all three matched comparisons pass. Otherwise keep the controlled choices.

## Tier 4 · Optional research

Run the bounded SegFormer sweep from ADR 0017, or the boundary-loss screen, when there is time. Keep each result labeled exploratory. Additional seeds require the same fixed validation policy and a distinct run label. Prepare the weak-label archive on your local computer and upload the zip and its checksum file separately.

```bash
python scripts/package_for_colab.py --include-external
cd dist/colab
sha256sum autoinspect-cardd-exploratory.zip > EXPLORATORY_SHA256SUMS
```

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
python -m ml.training.colab_sweep --data-root datasets/CarDD_COCO
python -m ml.training.colab_runs c2_abl_boundary_seed42 --skip-nonfinite
python -m ml.evaluation.evaluate_run --dataset cardd --run-dir ml/experiments/c2_abl_boundary_seed42 --amp --save-per-image
python -m ml.evaluation.compare_runs --pair c2_hybrid_seed42 c2_abl_boundary_seed42 --output decisions/boundary.json
```

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
(cd .. && sha256sum -c EXPLORATORY_SHA256SUMS)
unzip -qn ../autoinspect-cardd-exploratory.zip
python -m ml.training.colab_runs c2_external_hybrid_seed42 --skip-nonfinite
```

Run an extra control seed with the same trainer flags when you have budget. The final two arguments override the launcher’s printed seed and label.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
command=$(python -m ml.training.colab_runs c2_hybrid_seed42 --skip-nonfinite --print)
bash -c "$command --seed 4242 --label c2_hybrid_seed4242"
python -m ml.evaluation.evaluate_run --dataset cardd --run-dir ml/experiments/c2_hybrid_seed4242 --amp --save-per-image
python -m ml.evaluation.compare_runs --pair c2_hybrid_seed42 c2_hybrid_seed4242 --output decisions/extra_hybrid_seed.json
```

Use `compare_runs` to summarize the sweep trial records, then save counts and run a paired comparison for individual trials. **Gate.** Read the same paired deltas for boundary loss and optional trials. Keep these results separate from the preregistered final selection. The exploratory external arm cannot enter it.

## Disconnects, stop conditions, and validation options

Reopen the same notebook, mount Drive, and repeat the install commands if Colab allocated a fresh runtime. Continue from the most recent periodic checkpoint with the original recipe, total epochs, seed, AMP budget and batch configuration. For a composed label, pass the original composition file.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
label=c2_hybrid_seed42
checkpoint=$(find "ml/experiments/$label" -maxdepth 1 -name 'periodic_epoch_*.pt' | sort | tail -n 1)
test -n "$checkpoint"
python -m ml.training.colab_runs "$label" --skip-nonfinite --resume "$checkpoint"
```

Before a run, check the GPU, the printed command, and available Drive quota. Pause when Drive lacks space for the next checkpoint or results upload. The trainer stops after ten epochs without validation improvement or when the configured non-finite budget is breached. Investigate repeated skips or collapsing AMP scale before retrying. After each run, verify the best checkpoint, run record, epoch history, validation JSON, and per-image NPZ. Use one runtime per run directory.

Fit and inspect calibration on validation in a separate output directory. Read the before/after ECE and the held-out selective-prediction fields. The sidecar stores the full-validation temperature after the cross-fit. Keep mode and checkpoint fixed when applying that sidecar.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
python -m ml.evaluation.evaluate_run --dataset cardd --run-dir ml/experiments/c2_hybrid_seed42 --amp --fit-temperature --output-dir ml/experiments/c2_hybrid_seed42/evaluation_calibration
```

For optional archival replays, place the hash-verified historical archives in their original `ml/experiments/final*` run directories on Drive. These replays require the existing Capstone1 checkpoints. They leave the training bundles and deployed defaults separate.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
reference=ml/experiments/final60_hybrid_seed42
for mode in ema-weights ema-multi-scale-tta ema-all-four-ensemble; do
  python -m ml.evaluation.evaluate_run --dataset cardd --run-dir "$reference" --amp --save-per-image "--$mode" --output-dir "ml/experiments/replay_$mode"
done
python -m ml.evaluation.compare_runs --pair ml/experiments/replay_ema-weights/val2017_per_image.npz ml/experiments/replay_ema-multi-scale-tta/val2017_per_image.npz ml/experiments/replay_ema-all-four-ensemble/val2017_per_image.npz --output decisions/ema_replays.json
python -m ml.evaluation.compare_runs --pair ml/experiments/replay_ema-multi-scale-tta/val2017_per_image.npz ml/experiments/replay_ema-all-four-ensemble/val2017_per_image.npz --output decisions/ema_ensemble_vs_multiscale.json
```

All-four was within noise against EMA multiscale on accuracy. Its optional replay is motivated by the measured latency and calibration. [Prior validation replay](../review/all_four_ema_ensemble.md)

## Lock the selection, then evaluate test once

Select the recipe and architecture with the highest mean foreground mIoU across the specified validation seeds. A composed recipe is eligible only after it passes every matched seed comparison. Break ties in the listed architecture order with control first. Evaluate the winner’s seed-42 checkpoint, fixed in advance. A saved choice locks the digest and label.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
python - <<'PY'
import hashlib
import json
from pathlib import Path
from statistics import mean

record = Path("FINAL_TEST_SELECTION.json")
if record.exists():
    raise SystemExit("Selection locked. Reuse the saved choice.")
seeds = (42, 1337, 2024)
models = ("baseline", "hybrid", "segformer_b1")
experiments = Path("ml/experiments")

def score(label):
    summary = experiments / label / "evaluation" / "evaluation_summary.json"
    validation = json.loads(summary.read_text())["val2017"]
    if validation["n_images"] != 810 or validation["eval_size"] != 512:
        raise ValueError(f"Full reference-grid validation required for {label}")
    return validation["mean_iou"]

candidates = []
for model in models:
    labels = [f"c2_{model}_seed{seed}" for seed in seeds]
    candidates.append((mean(map(score, labels)), labels[0]))
for model in models:
    checks = [Path(f"decisions/compose_{model}_seed{seed}.json") for seed in seeds]
    labels = [f"c2_improved_{model}_seed{seed}" for seed in seeds]
    if all(path.is_file() for path in checks) and all(
        json.loads(path.read_text())["comparisons"][label]["verdict"] == "ADOPT"
        for path, label in zip(checks, labels)
    ):
        candidates.append((mean(map(score, labels)), labels[0]))
value, winner = max(candidates, key=lambda item: item[0])
checkpoint = experiments / winner / "best_checkpoint.pt"
with checkpoint.open("rb") as stream:
    digest = hashlib.file_digest(stream, "sha256").hexdigest()
with record.open("x") as stream:
    json.dump({"label": winner, "sha256": digest, "validation_mean_miou": value}, stream, indent=2)
print(record.read_text())
PY
```

Now prepare and upload the separate test archive and hash from your local repository.

```bash
python scripts/package_for_colab.py --include-final-test
cd dist/colab
sha256sum autoinspect-cardd-final-test.zip > FINAL_TEST_SHA256SUMS
```

Upload only the new final test archive and its checksum file. In Colab, run the locked evaluation. If a disconnect prevents the summary from being written, resume with the same selection and hash.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
test -f FINAL_TEST_SELECTION.json
(cd .. && sha256sum -c FINAL_TEST_SHA256SUMS)
unzip -qn ../autoinspect-cardd-final-test.zip
label=$(python - <<'PY'
import hashlib
import json
from pathlib import Path
from ml.datasets.verify_cardd import original_image_keys

saved = json.loads(Path("FINAL_TEST_SELECTION.json").read_text())
checkpoint = Path("ml/experiments") / saved["label"] / "best_checkpoint.pt"
with checkpoint.open("rb") as stream:
    if hashlib.file_digest(stream, "sha256").hexdigest() != saved["sha256"]:
        raise SystemExit("Selected checkpoint changed")
original_image_keys(Path("datasets/CarDD_COCO"), "test2017")
print(saved["label"])
PY
)
if [[ ! -f final_test/evaluation_summary.json ]]; then
  python -m ml.evaluation.evaluate_run --dataset cardd --run-dir "ml/experiments/$label" --split test2017 --amp --output-dir final_test
fi
```

## Download results and verify them

Create a ZIP in Drive from inside the training directory. It contains run records, models, validation outputs, decision files, and the final locked artifacts. Download it using Google Drive, extract into the repository root, and verify the manifest.

```bash
%%bash
set -euo pipefail
cd /content/drive/MyDrive/AutoInspectX/c2-training
find ml/experiments decisions final_test -type f \( -name best_checkpoint.pt -o -name run_record.json -o -name '*.json' -o -name '*.npz' -o -name '*.png' -o -name '*.md' \) -print0 |
  sort -z | xargs -0 sha256sum > RESULT_SHA256SUMS
sha256sum FINAL_TEST_SELECTION.json colab_timing.json dataset_verify.json tier1_summary.md >> RESULT_SHA256SUMS
cut -c 67- RESULT_SHA256SUMS | zip -q ../autoinspect-results.zip -@
zip -q ../autoinspect-results.zip RESULT_SHA256SUMS
```

```bash
unzip -n ~/Downloads/autoinspect-results.zip
sha256sum -c RESULT_SHA256SUMS
```

Send the analysis round the timing JSON, all run records and validation NPZ files, tier decisions and seed spread, any calibration sidecars/replay results, the selection JSON, the final test summary and the verified checksum manifest. Include any omitted arms, budget interruptions, and reviewer choices. The run folders belong under `ml/experiments/<label>/`.

## Troubleshooting

- **No GPU.** Change the runtime type and repeat the GPU check.
- **CUDA memory error.** Restart the runtime and time batch two with `--batch-size 2`. Use that option consistently for any reduced-batch comparison. Keep the BN factorial at batch four or defer it.
- **Missing checkpoint on resume.** Use a periodic checkpoint from the same label. The best checkpoint and periodic checkpoint serve different purposes.
- **Install or unzip failure.** Check Drive quota and the archive checksum before trying again. Preserve the existing experiment directories.
- **Label QA refuses to start.** Confirm that a reviewer decision exists for that action and any human-authored NumPy file is present beside the overrides file or at its recorded relative path.

## RESULTS — to be filled by the user

| Tier | Run | Seed | Validation foreground mIoU | Validation foreground mDice | Paired CI and verdict | Test foreground mIoU | Hours |
| --- | --- | --- | --- | --- | --- | --- | --- |
