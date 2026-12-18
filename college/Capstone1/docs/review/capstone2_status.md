# Capstone2 status

The Capstone1 validation scores were produced by EMA inference, but the archived model state used by the currently served default, `final60_hybrid_seed42`, contains raw training weights. EMA restoration reproduces the historical validation score. The raw-to-restored delta is a serving-mismatch finding. [Weight audit](weight_audit.md) · [Proposed serving ADR](../decisions/0024-proposed-ema-serving.md)

All-four restored EMA and EMA multiscale are within noise for foreground mIoU. All-four takes 64.7 ms/image versus 108.2 for multiscale, and has lower uncalibrated ECE (0.0763 versus 0.0895). These latency and calibration measurements support keeping all-four as an optional replay. The production API continues to load the original default. [All-four comparison](all_four_ema_ensemble.md) · [Master comparisons](validation_master_table.md)

[Temperature and selective confidence](calibration.md) records the split-half calibration evidence.

The external candidates remain rejected. The optional weak-label arm remains exploratory. Manual Colab training, human label decisions, and validation-locked final test evaluation remain pending. [Colab guide](../colab/TRAINING.md)

The unhashed Capstone2 `train2017_class_stats.json` is the derived fallback for original CarDD when there is no dataset manifest. It is distinct from the protected Capstone1 cache. The two hashed files are derived training caches keyed by the manifest bytes for manifest-backed datasets. [Cache selection](../../ml/training/class_stats.py)
