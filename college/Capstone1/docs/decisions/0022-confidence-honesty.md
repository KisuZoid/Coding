# ADR 0022 — Operational definition of confidence honesty

Status **PROPOSED** · 2026-12-16

Define RQ2 confidence honesty as the agreement between predicted-class softmax confidence and observed pixel correctness, conditional on predictions in a damage class. Measure pixelwise expected calibration error in 15 equal-width bins, with pixel-weighted absolute reliability gaps. Publish each bin's support, mean confidence and empirical accuracy. Report foreground prediction coverage, and pair calibration with foreground segmentation and small-damage measures so suppression of difficult pixels stays visible.

Also report Pearson correlation across eligible images between mean foreground prediction confidence and image foreground IoU averaged over classes present in the prediction or annotation. Report the sample size and the number of pixels contributing to calibration. Images without foreground predictions have undefined mean foreground confidence.

For tuning, split whole validation images with the predeclared seed, tune on one half and report on the other, then swap. Bootstrap paired images to respect spatial dependence. Evaluate any real calibration protocol on data kept outside selection. These measurements characterize observed agreement on CarDD and do not establish generalization or calibrated workshop confidence.
