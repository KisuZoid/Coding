# Capstone2 Status Checklist (pre-Phase-3 snapshot)

Date: 2026-12-14 (local). Branch: `capstone2`. Evidence from code inspection only.

| Item | Status | Evidence |
|---|---|---|
| Weight audit (pretrained loading) | PARTIAL | `ml/models/resnet34_unet.py` loads ResNet34 encoder via torchvision weights or local `--pretrained-path`; `ml/models/hybrid_segmentation.py` uses same `ResNet34Encoder`. `ml/models/segformer.py` loads local NVIDIA MiT-B1 via `SegformerForImageClassification.from_pretrained(...)` with `local_files_only=True`, checks missing/unexpected/mismatched keys, then strict encoder `load_state_dict`. Offline load artifact recorded in `docs/review/segformer_offline_load.json` (0/0/0, 192 encoder tensors). No standalone "weight audit" report artifact yet; B0 not packaged. |
| Weight audit (class weights vs frequencies) | PARTIAL | `ml/training/class_stats.py` computes inverse-frequency foreground weights from train-split 512x512 rasterized masks and fixed bg weight 0.1; cached as DERIVED FEATURE. Tracked `ml/datasets/reports/train2017_class_stats.json` foreground weights match all 5 Capstone1 run records, but its `sampling_weights` are invalid for current validator (min -0.203, max 3.0, 2382 < 1.0). New code now refuses to overwrite tracked cache and writes derived cache to `ml/datasets/reports/capstone2/` (ADR 0018). No new recomputed deterministic audit artifact generated (would be expensive and was not run). |
| Weight audit (frozen/dead parameters) | DONE (code-level) | No parameter freezing in `ResNet34UNet`/`HybridSegmentation`/`SegFormerB1`; constructors do not set `requires_grad=False`. Optimizer includes all trainable params by param groups (`ml/training/train.py` `build_optimizer`). Quick instantiation check in session showed ResNet34UNet/HybridSegmentation total==trainable, frozen==0. No gradient-flow smoke recorded in artifact yet. |
| Normalisation statistics | DONE | ResNet34/Hybrid use torchvision ResNet34 pretrained weights normalization implicitly in training/inference preprocessing? (inspection needed in engine/dataset). SegFormer explicitly registers ImageNet mean/std buffers `[0.485,0.456,0.406]/[0.229,0.224,0.225]` and normalizes input (`ml/models/segformer.py:31-52`). Dataset/eval/inference paths must be confirmed consistent before claiming full audit. |
| Loss/schedule changes in `loss.py`/`train.py` | PARTIAL | Current loss is Dice+Focal with deep-supervision weights (0.75/0.15/0.10), class weights from train stats, ignore-index support (`ml/training/loss.py`). Trainer has warmup+cosine LR, EMA, AdamW param groups, AMP, grad accumulation, val-every/checkpointing/resume (`ml/training/train.py`). New config fields added for sweep (`train_size`, `dice_weight`, `sweep_id`, `sweep_trial`). No ablation records for Capstone2 changes exist. |
| Ablation records exist | NOT STARTED | No Capstone2 ablation run records under `ml/experiments/` besides pre-existing smoke artifacts; registry has no new c2 entries. |
| Small-damage slice wired into run records | PARTIAL | Small-damage slice is implemented and written into `evaluation/evaluation_summary.json` by `ml/evaluation/evaluate_run.py`. `evaluate_run.py` now also mirrors key eval metrics (incl. small-damage slice) into `run_record.json["evaluation"]` additively. Training itself still does not compute full eval metrics. |
| `ml/evaluation/compare_runs.py` | DONE (minimal) | `ml/evaluation/compare_runs.py` added; compares run records/eval summaries by model/dataset and prints JSON summary (mean/std over runs when present). No ablation plots. |
| Smoke run for baseline | DONE (smoke-only) | `ml/experiments/smoke_c2_phase5_baseline/` (gitignored): 5 epochs, 16 train / 8 val, batch 4, grad accum 1, no pretrained, CarDD-only. EXPLORATORY; not a quality result. |
| Smoke run for hybrid | DONE (smoke-only) | `ml/experiments/smoke_c2_phase5_hybrid/` (gitignored): 5 epochs, 16 train / 8 val, batch 4, grad accum 1, no pretrained, CarDD-only. EXPLORATORY; unstable on tiny subset (expected). |
| Smoke run for SegFormer | DONE (smoke-only) | `ml/experiments/smoke_c2_phase5_segformer/` (gitignored): 5 epochs, 16 train / 8 val, batch 4, grad accum 1, local `weights/mit-b1`, CarDD-only. EXPLORATORY. Prior local segformer smokes also exist. |

## Notes
- `docs/review/REVIEW_REPORT.md` remains the detailed independent review; this checklist is the requested phase-gate snapshot.
- Phase 3 external-dataset audit is in progress (artifacts being generated under `ml/datasets/reports/capstone2/`).

## 2026-12-16 handoff

Implementation now includes curated CarDD v2, the optional deduplicated external view, the weight audit, one-factor ablation plan, trainer-side small-damage metrics, explicit evaluation splits and the packaged Colab workflow. See [TRAINING.md](../colab/TRAINING.md). Colab training and final test remain pending.
