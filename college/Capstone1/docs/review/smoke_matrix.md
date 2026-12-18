# Capstone2 five-epoch training smoke matrix

RTX 3050 Laptop, CUDA FP16 AMP, batch four, seed 42, official CarDD. Each run used 16 training and eight validation images at 512. Limited controls shuffle without replacement; the exponent arm used its weighted sampler. Timings include each training and validation epoch and exclude checkpoint I/O. These runs measure local feasibility and loss behavior.

| Arm | Architecture | Allocated / reserved MB | Seconds per epoch | Training loss first → last | Non-finite batches | Crash |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| control | baseline | 1876 / 1978 | 1.28 | 0.641 → 0.561 | 0 | None |
| control | hybrid | 1995 / 2154 | 1.32 | 0.640 → 0.562 | 0 | None |
| control | segformer_b1 | 1864 / 2315 | 1.00 | 0.623 → 0.503 | 0 | None |
| crop | hybrid | 1995 / 2154 | 1.32 | 0.682 → 0.599 | 0 | None |
| normalization | hybrid | 1999 / 2156 | 1.32 | 0.642 → 0.544 | 0 | None |
| tversky | hybrid | 1995 / 2154 | 1.37 | 0.734 → 0.644 | 0 | None |
| sampler | hybrid | 1997 / 2156 | 1.33 | 0.629 → 0.553 | 0 | None |

The initial Tversky attempt failed on a mismatched helper signature. The corrected five-epoch run above completed. The native tiled, calibration and per-image flags also completed a combined four-image validation smoke. A CUDA one-step simulated interruption restored model parameters, EMA, optimizer, scaler, scheduled learning rate, CPU and CUDA RNG states, and epoch history.

## Historical 640-input single-step AMP probes

| Architecture | Batch two allocated / reserved MB | Batch four allocated / reserved MB | OOM |
| --- | ---: | ---: | --- |
| baseline | 1255 / 1344 | 2359 / 2592 | None |
| hybrid | 1320 / 1418 | 2461 / 2705 | None |
| segformer_b1 | 1321 / 1594 | 2549 / 3026 | None |

Batch four fit all three at 640 locally. Start at batch four on Colab and confirm the full-epoch timing. If memory forces batch two, freeze encoder BN and accumulate two batches per optimizer step. Keep the factorial at batch four. The hybrid interpolates its learned 16 × 16 positional grid to 20 × 20 at 640. MiT uses encoder LayerNorm. [Original measured probes](../../ml/datasets/reports/capstone2/accuracy_training_audit.json)
