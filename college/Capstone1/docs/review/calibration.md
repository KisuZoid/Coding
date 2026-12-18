# Validation confidence calibration

Fit one positive scalar per model from a fixed grid by image-mean pixel negative log likelihood. Fit on half A and report on B, then reverse the roles. Reliability is conditional on predicted foreground. Confidence takes the calibrated probability of the original argmax, so the confusion matrices and accuracy are unchanged. The paired ECE intervals use both historical halves and 1,000 resamples. Two model comparisons were made without family-wise correction.

| Model | Temperature B / A | ECE before → after | ΔECE [95% CI] | Foreground mIoU | AURC before → after |
| --- | --- | --- | --- | ---: | --- |
| plain EMA | 2.00 / 2.00 | 0.1220 → 0.0558 | -0.0662 [-0.0696, -0.0631] | 0.6702 | 0.2540 → 0.2638 |
| ensemble EMA | 1.60 / 1.60 | 0.0763 → 0.0393 | -0.0370 [-0.0389, -0.0351] | 0.6908 | 0.2324 → 0.2345 |

Plain EMA ECE improves while its image-level AURC rises. Pixel calibration and the ability to rank images by quality are separate outcomes.

| Model | Threshold B / A at target 90% coverage | Held-out coverage B / A | Held-out mean IoU B / A |
| --- | --- | --- | --- |
| plain EMA | 0.736 / 0.745 | 91.1% / 87.7% | 0.596 / 0.596 |
| ensemble EMA | 0.679 / 0.703 | 92.6% / 87.4% | 0.610 / 0.627 |

Proposed `low_confidence` threshold for restored hybrid EMA is 0.74 at T = 2.0, using the mean calibrated confidence over predicted foreground pixels. The two thresholds were estimated on their fitting halves and applied to the opposite halves. The reported threshold proposal averages their thresholds. The production threshold remains untouched.

| Coverage target | Plain EMA mean IoU | All-four EMA mean IoU |
| ---: | ---: | ---: |
| 25% | 0.835 | 0.862 |
| 50% | 0.724 | 0.750 |
| 75% | 0.644 | 0.669 |
| 90% | 0.594 | 0.618 |
| 100% | 0.555 | 0.581 |

| Calibrated bin | Plain count / confidence / accuracy | All-four count / confidence / accuracy |
| --- | --- | --- |
| 0.000–0.067 | — | — |
| 0.067–0.133 | — | — |
| 0.133–0.200 | — | — |
| 0.200–0.267 | — | 294 / 0.262 / 0.259 |
| 0.267–0.333 | 1,991 / 0.326 / 0.354 | 4,485 / 0.306 / 0.495 |
| 0.333–0.400 | 79,622 / 0.376 / 0.354 | 111,351 / 0.376 / 0.404 |
| 0.400–0.467 | 265,547 / 0.439 / 0.387 | 348,898 / 0.438 / 0.435 |
| 0.467–0.533 | 1,329,641 / 0.505 / 0.402 | 1,916,550 / 0.507 / 0.459 |
| 0.533–0.600 | 1,592,287 / 0.567 / 0.436 | 2,122,967 / 0.566 / 0.496 |
| 0.600–0.667 | 1,736,845 / 0.634 / 0.484 | 2,818,579 / 0.636 / 0.580 |
| 0.667–0.733 | 2,089,514 / 0.701 / 0.535 | 1,982,738 / 0.698 / 0.630 |
| 0.733–0.800 | 2,841,741 / 0.769 / 0.604 | 1,686,848 / 0.767 / 0.667 |
| 0.800–0.867 | 4,231,036 / 0.836 / 0.697 | 2,117,104 / 0.835 / 0.718 |
| 0.867–0.933 | 8,478,911 / 0.905 / 0.824 | 4,022,386 / 0.905 / 0.789 |
| 0.933–1.000 | 32,280,974 / 0.974 / 0.963 | 36,672,856 / 0.983 / 0.964 |

[Before and after reliability, exact thresholds and intervals](../../ml/datasets/reports/capstone2/calibration_crossfit.json) · [Proposed RQ2 amendment](../decisions/0025-proposed-temperature-confidence.md)
