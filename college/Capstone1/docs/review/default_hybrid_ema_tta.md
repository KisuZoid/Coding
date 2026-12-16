# Default hybrid EMA test-time augmentation — 2026-12-16

Restored all 199 saved EMA tensors onto the hash-verified final60_hybrid_seed42 checkpoint, retaining its original buffers. Ran the same 810 CarDD validation images at 512×512 with batch size two and CUDA FP16 autocast. Horizontal flip averages the two logits. Multiscale flip averages original and flipped logits at 0.75×, 1× and 1.25×.

The two ordered 405-image halves use the original seed 2024 and image order. Each interval uses 1,000 paired image-bootstrap resamples of the foreground confusion counts. Bootstrap seeds are 2024 for held-out B, 2025 for held-out A and 2026 for the pooled result. The original criterion requires delta ≥0.005 and a positive lower interval bound on both halves.

| Inference | Foreground mIoU | Foreground mDice | Small-damage mIoU | Foreground ECE | Median ms/image |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain EMA | 0.6702 | 0.7848 | 0.0355 | 0.1220 | 16.6 |
| Horizontal flip | 0.6783 | 0.7911 | 0.0367 | 0.1118 | 33.4 |
| Multiscale flip | 0.6840 | 0.7947 | 0.0376 | 0.0895 | 108.2 |

| Comparison against plain EMA | Held-out B ΔmIoU [95% CI] | Held-out A ΔmIoU [95% CI] | Pooled ΔmIoU [95% CI] | Pooled ΔECE [95% CI] | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Horizontal flip | +0.0061 [-0.0008, +0.0137] | +0.0092 [+0.0035, +0.0149] | +0.0081 [+0.0037, +0.0125] | -0.0102 [-0.0134, -0.0072] | Within noise |
| Multiscale flip | +0.0128 [+0.0034, +0.0230] | +0.0149 [+0.0073, +0.0226] | +0.0138 [+0.0078, +0.0200] | -0.0325 [-0.0377, -0.0281] | Pass |
| Choose on the other half | +0.0128 [+0.0034, +0.0230] | +0.0149 [+0.0073, +0.0226] | +0.0138 [+0.0078, +0.0200] | -0.0325 [-0.0377, -0.0281] | Pass |

Cross-fitting selected multiscale flip on A for evaluation on B, multiscale flip on B for evaluation on A.

Plain EMA mIoU is 0.670184; its prior replay measured 0.670184. Per-image confusion counts match exactly.

[Machine-readable results and exact fold membership](../../ml/datasets/reports/capstone2/default_hybrid_ema_tta.json)
