# Capstone2 smoke matrix — 2026-12-16

RTX 3050 Laptop, CUDA FP16 AMP, batch four, five epochs, seed 42. Each run uses a 16-image training subset and eight validation images from curated CarDD v2. The control shuffles without replacement. The improved arm samples with replacement and applies stronger augmentation and 544-pixel training. Validation uses 512 pixels. Times average the five logged training and validation epochs and exclude checkpoint I/O. Local throughput varied with concurrent verification.

| Arm | Architecture | Allocated / reserved VRAM (MB) | Mean s/epoch | Train loss, first → last | Non-finite loss / crash |
| --- | --- | ---: | ---: | ---: | --- |
| control | baseline | 1876 / 1978 | 3.38 | 0.6406 → 0.5616 | None / none |
| control | hybrid | 1995 / 2154 | 4.12 | 0.6399 → 0.5518 | None / none |
| control | segformer_b1 | 1864 / 2315 | 5.19 | 0.6225 → 0.5033 | None / none |
| improved | baseline | 2075 / 2259 | 7.26 | 0.6247 → 0.5699 | None / none |
| improved | hybrid | 2206 / 2378 | 5.79 | 0.6280 → 0.5416 | None / none |
| improved | segformer_b1 | 2085 / 2355 | 5.11 | 0.6287 → 0.5550 | None / none |

All six runs completed and wrote best-checkpoint small-damage validation metrics. The subsets establish feasibility only. The initial pass used for the Colab estimate averaged 3.51–4.84 seconds per epoch.
