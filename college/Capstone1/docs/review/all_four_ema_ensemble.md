# All-four restored EMA ensemble — 2026-12-16

The ensemble averages the four controlled checkpoints’ softmax maps at equal weight. Each checkpoint passed its SHA-256 check. The run restored the saved EMA parameters with the original buffers and used one unflipped 512×512 view per member, batch size two, and CUDA FP16 autocast. Both references use the default hybrid’s restored EMA weights from the prior validation replay.

The 810 validation images retain the earlier image order and both 405-image halves from seed 2024. The 95% intervals resample paired images 1,000 times with the same seeds as before (2024 for B, 2025 for A, 2026 pooled). A setting passes the prior offline criterion only if both halves gain at least 0.005 foreground mIoU and both lower bounds are positive.

| Inference | Foreground mIoU | Foreground mDice | Small-damage mIoU | Foreground ECE | Median ms/image |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain hybrid EMA | 0.6702 | 0.7848 | 0.0355 | 0.1220 | 16.6 |
| Hybrid EMA multiscale | 0.6840 | 0.7947 | 0.0376 | 0.0895 | 108.2 |
| All-four EMA ensemble | 0.6908 | 0.8017 | 0.0395 | 0.0763 | 64.7 |

| Reference | Half B ΔmIoU [95% CI] | Half A ΔmIoU [95% CI] | Pooled ΔmIoU [95% CI] | Pooled ΔECE [95% CI] | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Plain hybrid EMA | +0.0182 [+0.0070, +0.0309] | +0.0231 [+0.0138, +0.0340] | +0.0206 [+0.0125, +0.0301] | -0.0457 [-0.0517, -0.0402] | Pass |
| Hybrid EMA multiscale | +0.0054 [-0.0053, +0.0164] | +0.0082 [-0.0038, +0.0216] | +0.0067 [-0.0016, +0.0156] | -0.0132 [-0.0185, -0.0085] | Within noise |

The exploratory ensemble used 105.02 million parameters and 0.94 GB peak allocated CUDA memory. Timing covers synchronized inference and fusion. Reference timings come from the prior replay.

[Machine-readable results and fold membership](../../ml/datasets/reports/capstone2/all_four_ema_ensemble.json)
