# ADR 0025 — Temperature scaling and confidence honesty

Status **PROPOSED**

Amend RQ2 under ADR 0022 to ask whether predicted-foreground class confidence is empirically calibrated and whether its image-mean can support selective prediction. Measure 15-bin foreground ECE, reliability and image-level coverage versus mean foreground IoU, including area under risk–coverage. Fit a positive scalar on half A by image-mean pixel NLL, report on B and swap, with paired ECE intervals. Use unscaled logits for segmentation and calibrated probabilities for confidence. Record optional temperature and foreground confidence threshold in a checkpoint-specific sidecar.

The candidate abstention threshold requires held-out confirmation. The amendment makes no claim about physical damage, human certainty, a class-specific guarantee, segmentation improvement, or a deployed behavior change.
