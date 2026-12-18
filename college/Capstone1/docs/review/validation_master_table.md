# Validation comparison against the archived raw and restored EMA default

CarDD official validation only. The same 810 image IDs and truth counts were paired in 76 comparisons. Half B is shown before half A. Each interval is a pooled 95% paired image bootstrap with 1,000 resamples. Verdicts use the 0.005 minimum and both held-out intervals. The comparisons are unadjusted for family-wise error.

The latency and memory columns use an isolated RTX 3050 Laptop CUDA FP16 replay at batch two, with one warmup and four synchronized batches of official validation images at the reference grid. Mixture rules use the slower and larger profile across the two selected settings. Accuracy and reliability use the full split. Legacy full-validation timings remain in the machine-readable record where available. Component metrics were replayed in three modes.

| Variant | mIoU | mDice | ECE | Legacy small mIoU | Raw Δ B, A and pooled CI | EMA Δ B, A and pooled CI | ms/image | Allocated / reserved MB |
| --- | ---: | ---: | ---: | ---: | --- | --- | ---: | --- |
| final60_baseline_seed42 | 0.6582 | 0.7767 | 0.1237 | 0.0368 | -0.0127, -0.0015; [-0.0213, +0.0073]; noise | -0.0163, -0.0076; [-0.0250, +0.0003]; noise | 15.8 | 544 / 667 |
| final60_baseline_seed1337 | 0.6666 | 0.7842 | 0.1147 | 0.0400 | +0.0003, +0.0036; [-0.0117, +0.0138]; noise | -0.0034, -0.0025; [-0.0153, +0.0077]; noise | 15.5 | 545 / 671 |
| final60_hybrid_seed42 | 0.6651 | 0.7786 | 0.1280 | 0.0357 | +0.0000, +0.0000; [+0.0000, +0.0000]; noise | -0.0036, -0.0061; [-0.0102, +0.0005]; noise | 16.4 | 573 / 707 |
| final60_hybrid_seed1337 | 0.6713 | 0.7868 | 0.1169 | 0.0370 | +0.0053, +0.0062; [-0.0072, +0.0206]; noise | +0.0017, +0.0001; [-0.0104, +0.0130]; noise | 16.5 | 573 / 698 |
| final100_hybrid_seed42 | 0.6652 | 0.7806 | 0.1325 | 0.0352 | +0.0028, -0.0028; [-0.0078, +0.0072]; noise | -0.0008, -0.0089; [-0.0109, +0.0008]; noise | 16.5 | 573 / 703 |
| final60_baseline_seed42_flip | 0.6654 | 0.7823 | 0.1132 | 0.0378 | -0.0074, +0.0072; [-0.0136, +0.0140]; noise | -0.0110, +0.0011; [-0.0168, +0.0075]; noise | 31.1 | 565 / 667 |
| final60_baseline_seed42_multi | 0.6699 | 0.7855 | 0.0898 | 0.0394 | -0.0026, +0.0120; [-0.0095, +0.0187]; noise | -0.0062, +0.0059; [-0.0133, +0.0121]; noise | 100.3 | 777 / 1036 |
| final60_baseline_seed1337_flip | 0.6738 | 0.7897 | 0.1025 | 0.0404 | +0.0051, +0.0121; [-0.0033, +0.0214]; noise | +0.0015, +0.0060; [-0.0075, +0.0148]; noise | 31.1 | 566 / 671 |
| final60_baseline_seed1337_multi | 0.6793 | 0.7938 | 0.0796 | 0.0411 | +0.0110, +0.0180; [+0.0018, +0.0270]; noise | +0.0074, +0.0119; [-0.0023, +0.0205]; noise | 100.2 | 778 / 1040 |
| final60_hybrid_seed42_flip | 0.6765 | 0.7876 | 0.1153 | 0.0365 | +0.0090, +0.0130; [+0.0063, +0.0164]; adopt | +0.0054, +0.0069; [+0.0009, +0.0128]; noise | 33.1 | 596 / 707 |
| final60_hybrid_seed42_multi | 0.6800 | 0.7894 | 0.0939 | 0.0373 | +0.0141, +0.0157; [+0.0084, +0.0215]; adopt | +0.0105, +0.0096; [+0.0032, +0.0178]; noise | 107.2 | 808 / 1078 |
| final60_hybrid_seed1337_flip | 0.6800 | 0.7937 | 0.1052 | 0.0381 | +0.0103, +0.0186; [+0.0018, +0.0290]; noise | +0.0067, +0.0125; [-0.0008, +0.0210]; noise | 33.2 | 596 / 698 |
| final60_hybrid_seed1337_multi | 0.6852 | 0.7974 | 0.0862 | 0.0394 | +0.0161, +0.0239; [+0.0076, +0.0330]; noise | +0.0125, +0.0178; [+0.0042, +0.0263]; noise | 107.2 | 808 / 1070 |
| final100_hybrid_seed42_flip | 0.6739 | 0.7877 | 0.1210 | 0.0373 | +0.0091, +0.0082; [+0.0006, +0.0169]; noise | +0.0055, +0.0021; [-0.0027, +0.0101]; noise | 33.2 | 595 / 703 |
| final100_hybrid_seed42_multi | 0.6785 | 0.7906 | 0.0994 | 0.0373 | +0.0134, +0.0133; [+0.0049, +0.0218]; adopt | +0.0098, +0.0072; [+0.0008, +0.0155]; noise | 107.2 | 807 / 1074 |
| final60_baseline_seed42_ema | 0.6677 | 0.7841 | 0.1210 | 0.0372 | -0.0051, +0.0101; [-0.0106, +0.0144]; noise | -0.0087, +0.0040; [-0.0133, +0.0083]; noise | 15.4 | 544 / 667 |
| final60_baseline_seed1337_ema | 0.6681 | 0.7850 | 0.1157 | 0.0390 | -0.0006, +0.0064; [-0.0097, +0.0156]; noise | -0.0043, +0.0003; [-0.0139, +0.0096]; noise | 15.4 | 545 / 671 |
| final60_hybrid_seed42_ema | 0.6702 | 0.7848 | 0.1220 | 0.0355 | +0.0036, +0.0061; [-0.0005, +0.0102]; noise | +0.0000, +0.0000; [+0.0000, +0.0000]; noise | 16.5 | 573 / 707 |
| final60_hybrid_seed1337_ema | 0.6732 | 0.7881 | 0.1338 | 0.0367 | +0.0028, +0.0118; [-0.0060, +0.0224]; noise | -0.0008, +0.0057; [-0.0091, +0.0149]; noise | 16.5 | 573 / 698 |
| final100_hybrid_seed42_ema | 0.6715 | 0.7862 | 0.1248 | 0.0347 | +0.0056, +0.0070; [-0.0010, +0.0135]; noise | +0.0020, +0.0009; [-0.0029, +0.0057]; noise | 16.5 | 573 / 703 |
| baseline_seeds | 0.6750 | 0.7906 | 0.0805 | 0.0389 | +0.0055, +0.0142; [-0.0045, +0.0231]; noise | +0.0019, +0.0081; [-0.0066, +0.0167]; noise | 31.2 | 668 / 776 |
| hybrid_seeds | 0.6847 | 0.7956 | 0.0859 | 0.0385 | +0.0199, +0.0187; [+0.0115, +0.0281]; adopt | +0.0162, +0.0126; [+0.0082, +0.0218]; adopt | 33.2 | 702 / 818 |
| baseline_hybrid | 0.6805 | 0.7926 | 0.0790 | 0.0381 | +0.0122, +0.0188; [+0.0068, +0.0236]; adopt | +0.0085, +0.0127; [+0.0037, +0.0173]; noise | 32.2 | 690 / 803 |
| all_four | 0.6895 | 0.8007 | 0.0662 | 0.0399 | +0.0217, +0.0271; [+0.0137, +0.0361]; adopt | +0.0181, +0.0210; [+0.0105, +0.0294]; adopt | 64.3 | 932 / 1036 |
| ema_flip | 0.6783 | 0.7911 | 0.1118 | 0.0367 | +0.0097, +0.0153; [+0.0062, +0.0196]; adopt | +0.0061, +0.0092; [+0.0037, +0.0125]; noise | 33.2 | 596 / 707 |
| ema_multiscale | 0.6840 | 0.7947 | 0.0895 | 0.0376 | +0.0164, +0.0210; [+0.0119, +0.0260]; adopt | +0.0128, +0.0149; [+0.0078, +0.0200]; adopt | 107.2 | 808 / 1078 |
| ema_all_four | 0.6908 | 0.8017 | 0.0763 | 0.0395 | +0.0218, +0.0292; [+0.0151, +0.0369]; adopt | +0.0182, +0.0231; [+0.0125, +0.0301]; adopt | 64.3 | 932 / 1036 |
| temperature_plain_ema | 0.6702 | 0.7848 | 0.0558 | 0.0355 | +0.0036, +0.0061; [-0.0005, +0.0102]; noise | +0.0000, +0.0000; [+0.0000, +0.0000]; noise | 16.6 | 573 / 707 |
| temperature_ensemble_ema | 0.6908 | 0.8017 | 0.0393 | 0.0395 | +0.0218, +0.0292; [+0.0151, +0.0369]; adopt | +0.0182, +0.0231; [+0.0125, +0.0301]; adopt | 64.7 | 932 / 1036 |
| final60_baseline_seed42_crossfit_tta | 0.6699 | 0.7855 | 0.0898 | 0.0394 | -0.0026, +0.0120; [-0.0095, +0.0187]; noise | -0.0062, +0.0059; [-0.0133, +0.0121]; noise | 100.3 | 777 / 1036 |
| final60_baseline_seed1337_crossfit_tta | 0.6793 | 0.7938 | 0.0796 | 0.0411 | +0.0110, +0.0180; [+0.0018, +0.0270]; noise | +0.0074, +0.0119; [-0.0023, +0.0205]; noise | 100.2 | 778 / 1040 |
| final60_hybrid_seed42_crossfit_tta | 0.6800 | 0.7894 | 0.0939 | 0.0373 | +0.0141, +0.0157; [+0.0084, +0.0215]; adopt | +0.0105, +0.0096; [+0.0032, +0.0178]; noise | 107.2 | 808 / 1078 |
| final60_hybrid_seed1337_crossfit_tta | 0.6852 | 0.7974 | 0.0862 | 0.0394 | +0.0161, +0.0239; [+0.0076, +0.0330]; noise | +0.0125, +0.0178; [+0.0042, +0.0263]; noise | 107.2 | 808 / 1070 |
| final100_hybrid_seed42_crossfit_tta | 0.6785 | 0.7906 | 0.0994 | 0.0373 | +0.0134, +0.0133; [+0.0049, +0.0218]; adopt | +0.0098, +0.0072; [+0.0008, +0.0155]; noise | 107.2 | 807 / 1074 |
| crossfit_ensemble_choice | 0.6895 | 0.8007 | 0.0662 | 0.0399 | +0.0217, +0.0271; [+0.0137, +0.0361]; adopt | +0.0181, +0.0210; [+0.0105, +0.0294]; adopt | 64.3 | 932 / 1036 |
| background_bias | 0.6653 | 0.7783 | — | — | -0.0002, +0.0007; [-0.0007, +0.0011]; noise | -0.0038, -0.0054; [-0.0103, +0.0013]; noise | 16.6 | 573 / 707 |
| probability_thresholds | 0.6674 | 0.7797 | — | — | +0.0008, +0.0034; [-0.0001, +0.0048]; noise | -0.0028, -0.0027; [-0.0093, +0.0041]; noise | 16.7 | 573 / 707 |
| minimum_area | 0.6646 | 0.7779 | — | — | +0.0002, -0.0014; [-0.0012, +0.0000]; noise | -0.0034, -0.0075; [-0.0107, +0.0000]; noise | 26.0 | 573 / 707 |

[Isolated GPU profile and image IDs](../../ml/datasets/reports/capstone2/inference_profile.json) · [Machine-readable comparisons](../../ml/datasets/reports/capstone2/master_validation_comparison.json) and [three-model instance measurements](../../ml/datasets/reports/capstone2/validation_closure.json).
