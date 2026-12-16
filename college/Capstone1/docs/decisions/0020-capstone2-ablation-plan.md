# ADR 0020 — Record one-factor ablations

Accepted 2026-12-16. Use the versioned hybrid, seed 42, the same CarDD lists and validation criterion, and a shared 60-epoch schedule and batch configuration. Vary one setting per named arm in the ablation plan. Class weights, loss mix, warmup, rates, EMA, deep supervision, flip TTA, normalization, augmentation, sampling and resolution are configurable. Validation is at 512 pixels.

Small damage uses the strict training-area 25th percentile at 512×512 from the existing slice. Training ends with a validation pass of the best saved weights and records both foreground metrics, per-class scores and the small-damage slice. These settings carry no empirical improvement claim.
