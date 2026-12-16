# ADR 0023 — Optional validation replay for supported inference variants

Accepted for offline evaluation · 2026-12-16

The fixed-half validation study uses 1,000 paired image-bootstrap draws. On both halves, a setting must gain at least 0.005 foreground mIoU and have a positive lower confidence bound. The archived default hybrid passed with horizontal flip and multiscale flip. Multiscale flip also passed for baseline seed 1337, hybrid seed 1337 and the exploratory final100 checkpoint. The optional multiscale replay checks the archive hash and averages logits over the original and flipped orientations at scales 0.75, 1.0 and 1.25.

The two controlled hybrid seeds, baseline seed 42 plus hybrid seed 42, and all four controlled checkpoints passed as exploratory ensembles against the plain default. Offline evaluation can average member softmax probabilities after verifying each archive hash. The command records TTA, ensemble selection and AMP alongside evaluation metrics and reliability data. The product uses the existing single-model default.

These comparisons used the tensors serialized in each archive's model_state. Reconstructing the saved EMA state reproduces the historical reported metrics. A separate default hybrid EMA replay found that multiscale flip passed the two-half criterion and horizontal flip was within noise. A later exploratory all-four EMA ensemble comparison passed against plain hybrid EMA and was within noise against hybrid EMA multiscale. [Ensemble replay](../review/all_four_ema_ensemble.md) [Validation replay](../review/default_hybrid_ema_tta.md) Bias, class probability thresholds and component removal showed gains within noise. No new decision-rule switch is warranted.

The evaluator exposes `--ema-multi-scale-tta` for validation of the verified default hybrid archive. The mode restores the saved EMA shadow over the checkpoint parameters and keeps the saved buffers. Its standalone evaluation summary records weight provenance and the six-view recipe separately from the controlled evaluation.

The evaluator also exposes `--ema-all-four-ensemble` for a validation-only replay of the four verified EMA archives. It stores the member provenance and the prior within-noise verdict against EMA multiscale in a dedicated evaluation summary.
