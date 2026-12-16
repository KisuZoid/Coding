# Train AutoInspect-X on Google Colab

## 1. What you are about to do

Train ResNet34 U-Net, HybridSegmentation and SegFormer-B1. Tier 1 uses original CarDD and the controlled recipe. Tier 2 enables curated CarDD v2 and the improved data policy. Tier 3 contains optional exploratory runs. Results are measured only after the Colab runs complete.

## 2. Build the upload package locally

From the repository root, run the following. Add --include-external if you want the optional exploratory dataset.

```bash
python scripts/package_for_colab.py --include-data
cd dist/colab
ls -lh autoinspect-*.zip
sha256sum autoinspect-*.zip > SHA256SUMS
for bundle in autoinspect-*.zip; do
  if unzip -Z1 "$bundle" | grep -Eq '(^|/)([.]env[^/]*|roboflow[.]md|storage|node_modules|external)(/|$)|best_checkpoint[.]pt'; then
    echo "Unexpected archive entry in $bundle"
    exit 1
  fi
done
```

The builder prints the byte size and SHA-256 for each zip. The code and weights archive is approximately 126 MiB. The original CarDD archive is approximately 2.9 GiB. The optional exploratory archive contains the selected external images and derived annotations. The explicit allowlists exclude credentials, application storage, Node dependencies, Capstone1 checkpoints and raw external datasets. Treat the dataset archives as private research material.

## 3. Set up Colab

Create a notebook at colab.research.google.com. Under **Runtime → Change runtime type**, choose a GPU such as T4. In Google Drive, create `MyDrive/AutoInspectX` and upload the zip files and SHA256SUMS there. Open a Python cell and run:

```python
from google.colab import drive
drive.mount("/content/drive")
```

Run the following in a shell cell. The working directory is on Drive so records and checkpoints survive a disconnect.

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX
sha256sum -c SHA256SUMS
mkdir -p c2-training
unzip -oq autoinspect-c2-training.zip -d c2-training
unzip -oq autoinspect-cardd.zip -d c2-training
cd c2-training
python -m pip install --index-url https://download.pytorch.org/whl/cu126 torch==2.7.1 torchvision==0.22.1
python -m pip install transformers==5.9.0 opencv-python-headless==4.13.0.92 numpy==2.2.6
nvidia-smi
python -c 'import cv2, torch, transformers; print(torch.__version__, cv2.__version__, transformers.__version__); assert torch.cuda.is_available()'
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
python -m ml.datasets.verify_cardd --data-root datasets/CarDD_COCO
python -m ml.datasets.build_cardd_v2 --data-root datasets/CarDD_COCO --output datasets/cardd_v2
python -m ml.training.colab_runs smoke_c2_dry_segformer_b1_seed42
```

The integrity command visits the full training split without a model and verifies the held-out JSON bytes. The one-epoch dry run uses 16 training and 8 validation images. It writes a checkpoint and record under `ml/experiments/smoke_c2_dry_segformer_b1_seed42/`.

## 4. Train in this order

Commands write the best checkpoint, five-epoch periodic checkpoints and a run record under `ml/experiments/<label>/`. Use one runtime per Drive experiment directory. The run launcher prints its expanded trainer command when passed `--print`.

**ESTIMATE, extrapolated from workstation smokes.** At 16 train and 8 validation images, measured epochs averaged approximately 3.5–4.9 seconds in the initial matrix. Multiplying by the full-training ratio of 2,816/16 gives roughly 10–15 minutes per full epoch, or 10–15 hours per 60-epoch run at the same throughput. Hardware, Drive I/O and early stopping affect actual Colab time. The same estimate applies to the 60-epoch ablations. For the shorter sweep, scaling each smoke epoch by the larger of 512/16 and 810/8 gives an upper planning estimate of about 2.8 hours for 20 epochs at comparable throughput. An external run with 3,374 train images is estimated at 12–18 hours.

### Tier 1 · Controlled comparison

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
for model in baseline hybrid segformer_b1; do
  for seed in 42 1337 2024; do
    python -m ml.training.colab_runs "c2_${model}_seed${seed}"
  done
done
```

### Tier 2 · Improved recipe

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
for model in baseline hybrid segformer_b1; do
  python -m ml.training.colab_runs "c2_improved_${model}_seed42"
done
```

### Tier 3 · Optional experiments

Start with the seed-42 ablation reference, then isolate uniform sampling and uniform loss class weights. The local sampler audit found a strong crack boost and lower exposure for tire flat and glass shatter. The 640-pixel arm tests input detail. The copy-paste arm tests a train-only perturbation of dent, scratch and glass shatter at probability 0.25, skipping target masks with overlap. Lovász and the scheduled boundary loss are separate arms. The boundary term starts after warmup and ramps over five epochs. The peak encoder/head ratio arms are 1:2 and 1:6 around the historical 1:3.

Copy one or more labels in priority order to run only those arms. The launcher uses the exact flags in the ablation plan.

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
for label in c2_abl_reference_seed42 c2_abl_uniform_sampling_seed42 c2_abl_class_weights_seed42 c2_abl_resolution640_seed42; do
  python -m ml.training.colab_runs "$label"
done
```

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
python -m ml.training.colab_sweep --data-root datasets/CarDD_COCO
for model in baseline hybrid segformer_b1; do
  for seed in 1337 2024; do
    python -m ml.training.colab_runs "c2_improved_${model}_seed${seed}"
  done
done
python -c 'import json; print("\n".join(json.load(open("ml/training/ablation_plan.json"))["trials"]))' |
while read -r label; do
  python -m ml.training.colab_runs "$label"
done
```

To run the optional external comparison, upload the selected-images archive alongside the other zips. The cell uses the same hybrid recipe as the ablation reference and adds the selected WEAK LABEL images to the curated train split. Attribution and source hashes are in the exploratory manifest.

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
unzip -oq ../autoinspect-cardd-exploratory.zip
test -f datasets/cardd_v2_external/manifest.json
python -m ml.training.colab_runs c2_external_hybrid_seed42
```

## 5. Resume after a disconnect

Reconnect the GPU, mount Drive and rerun the interrupted label with its latest periodic checkpoint. For example, epoch index 0004 is the save after five epochs.

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
python -m ml.training.colab_runs c2_baseline_seed42   --resume ml/experiments/c2_baseline_seed42/periodic_epoch_0004.pt
```

Use the same label, options and total epoch budget. For another run, replace the label and checkpoint filename together. The launcher skips labels with completed records. Resume an interrupted label before continuing the tier loop. If interruption happened before the first periodic save, restart that label. The short sweep retries its unfinished trial from pretrained initialization.

## 6. Evaluate validation, then test once

Full-run evaluation uses the stored best checkpoint and its recorded flip-TTA setting. Keep plain inference for the controlled comparison. The explicit `--flip-tta` and `--no-flip-tta` switches reproduce exploratory runs with horizontal flip or plain inference. Optional subset sweep trials also get full validation in this cell.

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
for record in ml/experiments/c2_*/run_record.json; do
  root=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["config"]["data_root"])' "$record")
  python -m ml.evaluation.evaluate_run --data-root "$root" --run-dir "$(dirname "$record")" --split val2017
done
```

For local research replay with the original Capstone1 archives, the following validation-only commands write to distinct analysis directories. The code checks the archive hashes before the adopted multiscale and ensemble paths. The Colab training archive excludes these historical checkpoints.

```bash
python -m ml.evaluation.evaluate_run --dataset cardd --run-dir final60_hybrid_seed42 --split val2017 --amp --multi-scale-tta --output-dir ml/experiments/analysis_multiscale
python -m ml.evaluation.evaluate_run --dataset cardd --run-dir final60_hybrid_seed42 --split val2017 --amp --ensemble all_four --output-dir ml/experiments/analysis_all_four
```

### Optional default hybrid EMA replay

To run the measured EMA multiscale recipe on Colab, copy the original Capstone1 `final60_hybrid_seed42/best_checkpoint.pt` to `ml/experiments/final60_hybrid_seed42/` inside the extracted code bundle. On a local checkout with that checkpoint already present, run the same Python command from the repository root.

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
python -m ml.evaluation.evaluate_run --dataset cardd --run-dir final60_hybrid_seed42 --split val2017 --amp --ema-multi-scale-tta --num-examples 0
```

The opt-in flag verifies the archive, restores its EMA parameters alongside the saved buffers, and averages original and flipped logits at 0.75×, 1×, and 1.25×. The validation results go to `ml/experiments/analysis_final60_hybrid_seed42_ema_multiscale/evaluation_summary.json`. The summary records the EMA source, checkpoint hash, tensor count, TTA scales, and AMP setting. Download it separately from the controlled run results.

### Optional all-four EMA ensemble

For this validation-only replay, place the original `best_checkpoint.pt` in each of these directories under the extracted bundle’s `ml/experiments/`: `final60_baseline_seed42/`, `final60_baseline_seed1337/`, `final60_hybrid_seed42/`, and `final60_hybrid_seed1337/`. For a local replay, run the Python command from the repository root.

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
python -m ml.evaluation.evaluate_run --dataset cardd --run-dir final60_hybrid_seed42 --split val2017 --amp --ema-all-four-ensemble --num-examples 0
```

The flag verifies all four hashes, restores each EMA shadow over its checkpoint parameters, and averages the four single-view softmax maps. It saves a separate `evaluation_summary.json` under `ml/experiments/analysis_all_four_ema_ensemble/`, including each member’s hash and EMA tensor count. The prior paired validation gain over EMA multiscale was **within noise** (+0.0067 foreground mIoU, 95% CI −0.0016 to +0.0156). Keep this replay separate from Tier 1 selection.

### Select the final checkpoint

**Selection rule.** Consider the nine Tier 1 checkpoints after all nine full validation evaluations are complete. Select the highest foreground mIoU. Break ties by baseline, hybrid, SegFormer-B1, then by seed 42, 1337, 2024. The cell writes the chosen label before opening test and refuses to choose again while that selection exists. If a disconnect prevents writing test results, reuse the saved label.

```bash
%%bash
set -eu
cd /content/drive/MyDrive/AutoInspectX/c2-training
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
test ! -e FINAL_TEST_SELECTION.txt
python - <<'PY'
import json
from pathlib import Path
runs = []
for model in ("baseline", "hybrid", "segformer_b1"):
    for seed in (42, 1337, 2024):
        label = f"c2_{model}_seed{seed}"
        path = Path("ml/experiments") / label / "evaluation/evaluation_summary.json"
        summary = json.loads(path.read_text())["val2017"]
        assert summary["n_images"] == 810
        runs.append((summary["mean_iou"], label))
Path("FINAL_TEST_SELECTION.txt").write_text(max(runs, key=lambda row: row[0])[1] + "\n")
PY
winner=$(cat FINAL_TEST_SELECTION.txt)
python -m ml.evaluation.evaluate_run --dataset cardd --run-dir "ml/experiments/$winner" --split test2017
```

## 7. Bring results back to the repository

For each completed label, download its `best_checkpoint.pt`, `run_record.json` and `evaluation/` directory. Put them under `ml/experiments/<label>/` locally. Keep FINAL_TEST_SELECTION.txt with your report. Generate checksums on Colab from inside the training directory and verify the copied files from the local repository root.

```bash
find ml/experiments -path 'ml/experiments/c2_*' -type f   \( -name best_checkpoint.pt -o -name run_record.json -o -path '*/evaluation/*' \)   -print0 | sort -z | xargs -0 sha256sum > RESULT_SHA256SUMS
```

After copying RESULT_SHA256SUMS and the files, run:

```bash
sha256sum -c RESULT_SHA256SUMS
python -m ml.evaluation.compare_runs --markdown > capstone2_comparison.md
python -m ml.evaluation.compare_runs --json > capstone2_comparison.json
python -m ml.evaluation.compare_runs --markdown --accuracy-study ml/datasets/reports/capstone2/accuracy_summary.json > capstone2_with_local_accuracy.md
```

## 8. Troubleshooting

- **Out of memory.** Restart the GPU runtime, check its memory with nvidia-smi and retry. If a smaller physical batch is needed, choose another GPU for the prescribed recipe or use batch two and accumulation two in a separately labelled recipe with the same settings across all compared arms.
- **Disconnect.** Mount Drive again and use the resume command. Keep the experiment directory and the original code bundle together.
- **Drive quota.** Check free space before uploading. Copy completed results locally and retain only the periodic files needed for further resume.
- **Slow dataloader.** Copy the dataset to Colab local disk, keep the code and output directory on Drive, and point the trainer at the local dataset via --data-root. Apply the same path and worker policy across runs.
- **Version mismatch.** Run the pinned install cell and restart the runtime if modules were already imported. Then remount Drive and recheck the installed versions.

## 9. RESULTS — to be filled by the user

| Arm | Model | Seeds | Validation foreground mIoU | Validation foreground mDice | Small-damage mIoU | Final test foreground mIoU |
| --- | --- | --- | --- | --- | --- | --- |
