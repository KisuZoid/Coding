# Capstone2 local accuracy report — 2026-12-16

All accuracy comparisons use CarDD validation only. Train was used for loss, sampling, and label review. Inputs are 512×512, batch 2, with CUDA FP16 autocast. B is ResNet34 U-Net, H is HybridSegmentation, and H100 is the exploratory final100 checkpoint.

## 1. Reproduction

| Checkpoint | Recorded mIoU | Plain archive mIoU | EMA mIoU | EMA mDice | EMA pixel accuracy | EMA small mIoU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B42 | 0.6677 | 0.6582 | 0.6677 | 0.7841 | 0.9235 | 0.0372 |
| B1337 | 0.6681 | 0.6666 | 0.6681 | 0.7850 | 0.9248 | 0.0390 |
| H42 | 0.6702 | 0.6651 | 0.6702 | 0.7848 | 0.9245 | 0.0355 |
| H1337 | 0.6732 | 0.6713 | 0.6732 | 0.7881 | 0.9223 | 0.0367 |
| H100 | 0.6715 | 0.6652 | 0.6715 | 0.7862 | 0.9250 | 0.0347 |

All five recorded scores reproduce from the matching EMA shadow within 0.00005. Serving and legacy evaluation read the archive model_state, whose trained parameter tensors differ from EMA. Restoring EMA closes the reproduction discrepancy. Existing Capstone1 checkpoint payloads and product behavior retain their provenance.

## 2. Error and calibration findings

Raw H42 foreground IoU by class (dent, scratch, crack, glass, lamp, tire) is 0.5263, 0.5677, 0.3334, 0.9439, 0.7391, 0.8804. Its full-validation small-damage mIoU is 0.0357, versus 0.6651 overall. Misses are concentrated in particular classes and small masks. The breakdown includes foreground/background and cross-class confusion, boundary bands and large-mask coverage. [Error analysis](error_analysis.md)

### Foreground reliability, raw H42 and all-four ensemble

| Bin | Raw pixels | Raw confidence / accuracy | Ensemble pixels | Ensemble confidence / accuracy |
| --- | ---: | --- | ---: | --- |
| 0.00–0.07 | 0 | — | 0 | — |
| 0.07–0.13 | 0 | — | 0 | — |
| 0.13–0.20 | 0 | — | 0 | — |
| 0.20–0.27 | 1 | 0.2607 / 0.0000 | 141 | 0.2621 / 0.0071 |
| 0.27–0.33 | 178 | 0.3177 / 0.6292 | 2,314 | 0.3021 / 0.2498 |
| 0.33–0.40 | 16,275 | 0.3771 / 0.3491 | 44,014 | 0.3772 / 0.3745 |
| 0.40–0.47 | 54,741 | 0.4384 / 0.3422 | 137,074 | 0.4382 / 0.3848 |
| 0.47–0.53 | 494,161 | 0.5123 / 0.3710 | 1,293,294 | 0.5103 / 0.4783 |
| 0.53–0.60 | 832,414 | 0.5667 / 0.3863 | 1,520,565 | 0.5657 / 0.4882 |
| 0.60–0.67 | 868,696 | 0.6338 / 0.4041 | 1,417,917 | 0.6336 / 0.5268 |
| 0.67–0.73 | 965,553 | 0.7007 / 0.4266 | 1,825,616 | 0.7028 / 0.5726 |
| 0.73–0.80 | 1,148,752 | 0.7679 / 0.4530 | 2,486,825 | 0.7610 / 0.6287 |
| 0.80–0.87 | 1,536,031 | 0.8354 / 0.4874 | 1,568,676 | 0.8333 / 0.6670 |
| 0.87–0.93 | 2,596,508 | 0.9040 / 0.5409 | 2,017,175 | 0.9030 / 0.7089 |
| 0.93–1.00 | 47,119,928 | 0.9938 / 0.8963 | 40,752,520 | 0.9945 / 0.9460 |

Raw default ECE is 0.1280. Flip ECE is 0.1153, multiscale 0.0939, and all-four 0.0662. Mean foreground confidence vs image IoU Pearson r is 0.6848 for raw H42 and 0.6821 for all-four. All model reliability bins and per-class IoUs are in the [machine-readable report](../../ml/datasets/reports/capstone2/accuracy_summary.json).

## 3. Inference interventions

Fixed 405/405 image halves (seed 2024). Where a setting was selected, tune on A and report on B, then swap. Both reported deltas and the pooled result use paired images. The table gives the paired 1,000-resample pooled 95% interval. Each half’s interval is in the machine-readable report. ADOPT requires both half deltas ≥0.005 and both lower bounds >0. NOISE means within noise. Each TTA/EMA delta uses that checkpoint’s raw plain output. Ensemble and decision-rule deltas use raw plain H42. An ensemble verdict concerns exploratory evaluation.

| Variant | Held-out B / A ΔmIoU | Pooled ΔmIoU [95% CI] | ΔECE | Est. local ms/image | Verdict |
| --- | ---: | --- | ---: | ---: | --- |
| B42_flip | +0.0053 / +0.0088 | +0.0073 [+0.0037, +0.0110] | -0.0105 | 31.4 | NOISE |
| B42_multi | +0.0101 / +0.0136 | +0.0117 [+0.0059, +0.0178] | -0.0339 | 101.4 | ADOPT |
| B42_ema | +0.0076 / +0.0116 | +0.0095 [+0.0047, +0.0146] | -0.0027 | 15.6 | ADOPT |
| B42_crossfit_tta | +0.0101 / +0.0136 | +0.0117 [+0.0059, +0.0178] | — | 101.4 | ADOPT |
| B1337_flip | +0.0048 / +0.0085 | +0.0072 [+0.0029, +0.0118] | -0.0122 | 31.4 | NOISE |
| B1337_multi | +0.0107 / +0.0144 | +0.0126 [+0.0062, +0.0187] | -0.0352 | 101.4 | ADOPT |
| B1337_ema | -0.0009 / +0.0028 | +0.0015 [-0.0018, +0.0047] | +0.0010 | 15.6 | NOISE |
| B1337_crossfit_tta | +0.0107 / +0.0144 | +0.0126 [+0.0062, +0.0187] | — | 101.4 | ADOPT |
| H42_flip | +0.0090 / +0.0130 | +0.0114 [+0.0063, +0.0164] | -0.0127 | 33.5 | ADOPT |
| H42_multi | +0.0141 / +0.0157 | +0.0149 [+0.0084, +0.0215] | -0.0341 | 108.2 | ADOPT |
| H42_ema | +0.0036 / +0.0061 | +0.0051 [-0.0005, +0.0102] | -0.0060 | 16.6 | NOISE |
| H42_crossfit_tta | +0.0141 / +0.0157 | +0.0149 [+0.0084, +0.0215] | — | 108.2 | ADOPT |
| H1337_flip | +0.0050 / +0.0124 | +0.0088 [+0.0042, +0.0133] | -0.0117 | 33.4 | NOISE |
| H1337_multi | +0.0108 / +0.0177 | +0.0140 [+0.0076, +0.0206] | -0.0307 | 108.2 | ADOPT |
| H1337_ema | -0.0025 / +0.0055 | +0.0019 [-0.0028, +0.0060] | +0.0169 | 16.6 | NOISE |
| H1337_crossfit_tta | +0.0108 / +0.0177 | +0.0140 [+0.0076, +0.0206] | — | 108.2 | ADOPT |
| H100_flip | +0.0063 / +0.0111 | +0.0087 [+0.0034, +0.0139] | -0.0115 | 33.4 | ADOPT |
| H100_multi | +0.0107 / +0.0161 | +0.0133 [+0.0060, +0.0199] | -0.0331 | 108.2 | ADOPT |
| H100_ema | +0.0028 / +0.0098 | +0.0063 [+0.0025, +0.0104] | -0.0077 | 16.6 | NOISE |
| H100_crossfit_tta | +0.0107 / +0.0161 | +0.0133 [+0.0060, +0.0199] | — | 108.2 | ADOPT |
| baseline_seeds | +0.0055 / +0.0142 | +0.0098 [-0.0045, +0.0231] | -0.0475 | 31.4 | NOISE |
| hybrid_seeds | +0.0199 / +0.0187 | +0.0195 [+0.0115, +0.0281] | -0.0421 | 33.4 | ADOPT |
| baseline_hybrid | +0.0122 / +0.0188 | +0.0153 [+0.0068, +0.0236] | -0.0490 | 32.4 | ADOPT |
| all_four | +0.0217 / +0.0271 | +0.0244 [+0.0137, +0.0361] | -0.0618 | 64.8 | ADOPT |
| crossfit_ensemble_choice | +0.0217 / +0.0271 | +0.0244 [+0.0137, +0.0361] | — | 64.8 | ADOPT |
| background_bias | -0.0002 / +0.0007 | +0.0002 [-0.0007, +0.0011] | — | 26.0 extra, screening¹ | NOISE |
| probability_thresholds | +0.0008 / +0.0034 | +0.0022 [-0.0001, +0.0048] | — | 26.0 extra, screening¹ | NOISE |
| minimum_area | +0.0002 / -0.0014 | -0.0005 [-0.0012, +0.0000] | — | 26.0 extra, screening¹ | NOISE |

¹ Decision-rule cost covers the combined grid-screening computation, not deployment of a single rule. Inference timings are batch-two median synchronized model/merge latency. Ensemble parameter counts are the sum of member counts.
- baseline_seeds: 49.16 million parameters.
- hybrid_seeds: 55.87 million parameters.
- baseline_hybrid: 52.51 million parameters.
- all_four: 105.02 million parameters.

## 4. Training-pipeline findings

Encoder/head LR is 1:3 at peak (0.0001/0.0003). Warmup starts at 0.00002/0.00006. Zero-based epoch 30 gives 0.00005754/0.00017178 with the common cosine floor. Bottleneck attention uses the head group. The actual ratio is now serialized.

A fixed zero-logit batch gave main Dice 0.969697, Focal 0.287224 and combined deep-supervision loss 0.628460. The main/aux mixes were 0.628460/0.628460/0.628460 for this pattern. Explicit ignored mask footprints now contribute zero gradient; padding remains empty. The gathered Focal loss preserves class weighting and avoids allocating dense one-hot copies. The dataset’s train annotation counts are 225 tire flat, 651 crack and 494 lamp broken. The small-damage cutoff is exactly 3,013.5 resized pixels (strict comparison).

| Class | Uniform image exposure | 200k sampler exposure | Focal class weight | Exposure multiplier × Focal weight |
| --- | ---: | ---: | ---: | ---: |
| dent | 44.1% | 47.2% | 0.504 | 0.54× |
| scratch | 53.5% | 55.0% | 0.508 | 0.52× |
| crack | 15.4% | 35.2% | 3.131 | 7.15× |
| glass shatter | 16.7% | 13.4% | 0.398 | 0.32× |
| lamp broken | 17.4% | 22.1% | 0.685 | 0.87× |
| tire flat | 7.8% | 6.8% | 0.773 | 0.68× |

The last column is an exposure proxy, not a gradient measurement. Crack is strongly boosted. Tire-flat and glass-shatter exposure drops, despite low instance counts. Relative sampling favors small total crack pixel area more than rare occurrence by image. Crack accounts for 0.57% of foreground instance pixels under uniform images, 1.41% after sampling, and 7.90% after also applying its class weight under equal per-pixel Focal difficulty.

Recorded seed spread is 0.00046 for baseline and 0.00300 for hybrid. Best epochs (zero-based) are 44/50 and 49/47. The final100 best is 58. B42, B1337 and H42 retain 55/60/60 epoch rows; H1337 retains three continuation rows and H100 lacks usable epoch loss history. Histories contain training loss and validation IoU in different units. A same-metric epoch train–validation gap cannot be reconstructed. [Measured curves and optimizer audit](../../ml/datasets/reports/capstone2/accuracy_training_audit.json)

Train review used both strongest reproduced EMA snapshots. It retained **279 images** and 394 class rows (dent 121, scratch 187, crack 56, glass shatter 4, lamp broken 23, tire flat 3). Both models had to agree on a disagreement at confidence ≥0.90, with at least 64 pixels and normalized disagreement NLL ≥0.50. The top 40 previews show the original image, annotation, and agreed disagreement. These are model-based review candidates. [CSV](../../ml/datasets/reports/capstone2/label_noise_candidates.csv) · [Contact sheet](../../ml/datasets/reports/capstone2/label_noise_contact_sheet.jpg)

At the saved best epochs, train-only replay measured H1337 0.8567 train / 0.6732 validation (gap +0.1835). H100 0.8733 train / 0.6715 validation (gap +0.2017). These checkpoint gaps are distinct from the unavailable same-metric epoch history.

### Final sanity checks

Eight fixed train images at 128×128 with the same supervised objective and uniform Focal weights. The diagnostic LR warmed up to encoder/head 0.0002/0.0006. An initial 0.001/0.003 stress configuration hit non-finite baseline loss at step 5. The bounded warmup replay stayed finite. The baseline reached 99.92% foreground pixel accuracy and eval loss 0.0732 but used the full 360-step budget without meeting the 0.05 training stop target.

| Model | Updates | Initial loss → held-in eval loss | Foreground pixel accuracy | 640×640 AMP allocated MB (B1/B2/B4) |
| --- | ---: | --- | ---: | --- |
| baseline | 360 | 0.6667 → 0.0732 | 99.92% | 703 / 1255 / 2359 |
| hybrid | 296 | 0.6681 → 0.0524 | 99.87% | 750 / 1320 / 2461 |
| segformer_b1 | 170 | 0.6912 → 0.0499 | 99.65% | 709 / 1321 / 2549 |

All nine forward/backward probes fit. At batch four peak reserved memory was 2.59 GB (baseline), 2.71 GB (hybrid), and 3.03 GB (SegFormer). The hybrid interpolated its learned 16×16 position grid to 20×20. Below batch four, all 36 encoder BN running means changed when left in training mode and stayed fixed under the current freeze. Keep the pretrained ResNet encoder BN frozen at small batches. MiT uses LayerNorm in its encoder.

## 5. Ranked Colab arms (NEEDS COLAB)

1. Uniform sampling and uniform Focal class weights, separately against the reference. They isolate the observed exposure and loss-weight imbalance.
2. 640-pixel training with common validation resolution. The small-damage gap motivates a detail ablation rather than an accuracy promise.
3. Copy-paste, followed by scheduled boundary loss and then Lovász. Sparse misses and boundary error justify separate tests without combining objectives.
4. Encoder/head LR ratio 1:2 and 1:6 independently, because the head and attention share the higher rate. No rate was selected by local training.

## 6. Pending evidence

The default hybrid’s restored EMA state has a separate validation replay. Multiscale flip passed on both halves (+0.0138 pooled foreground mIoU). Horizontal flip was within noise under the two-half rule (+0.0081 pooled, with one half’s interval crossing zero). [Default hybrid EMA replay](default_hybrid_ema_tta.md)

The all-four restored EMA ensemble reached 0.6908 validation foreground mIoU. It passed against plain hybrid EMA (+0.0206 pooled) and was within noise against hybrid EMA multiscale (+0.0067 pooled, 95% CI −0.0016 to +0.0156). [Ensemble replay](all_four_ema_ensemble.md)

Full-data training gains, other EMA ensemble recipes, label correctness for review candidates, and out-of-domain generalization remain unverified. The CarDD test split stayed closed.
