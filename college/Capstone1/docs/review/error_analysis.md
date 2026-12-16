# CarDD validation error analysis — 2026-12-16

Full validation, 810 images, archived raw H42, plain 512×512 FP16 inference. Confusion rows are true labels and columns are predictions. Counts are pixels.

| True ↓ / predicted → | background | dent | scratch | crack | glass shatter | lamp broken | tire flat |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| background | 149,696,464 | 3,403,332 | 2,530,211 | 44,116 | 535,907 | 1,137,835 | 432,375 |
| dent | 2,631,015 | 8,079,612 | 637,207 | 2,975 | 53,020 | 14,560 | 0 |
| scratch | 2,814,513 | 505,942 | 8,660,833 | 10,042 | 57,875 | 17,088 | 3,080 |
| crack | 187,113 | 3,283 | 18,808 | 134,674 | 0 | 2,940 | 0 |
| glass shatter | 526,670 | 65 | 0 | 0 | 19,770,627 | 337 | 0 |
| lamp broken | 722,270 | 20,223 | 1,045 | 14 | 311 | 5,428,712 | 0 |
| tire flat | 125,334 | 0 | 0 | 0 | 0 | 0 | 4,126,212 |

Missed means an annotated instance has zero same-class overlap. A hallucination is a predicted connected component without any foreground truth overlap. Class confusion counts annotated pixels predicted as another foreground class. The trimap is a 3-pixel-per-side band around the true semantic boundary. Large mask diagnostics use less than 80% same-class coverage or excess pixels outside same-class truth greater than 20% of instance area in the dominant predicted component. Categories can overlap.

| Class | IoU | Missed instances | Hallucinated components | Class-confusion pixels | Trimap share of class error pixels | Large under / over |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| dent | 0.5263 | 73 | 192 | 707,762 | 12.1% | 34 / 38 |
| scratch | 0.5677 | 105 | 355 | 594,027 | 17.5% | 36 / 26 |
| crack | 0.3334 | 49 | 127 | 25,031 | 44.1% | 0 / 0 |
| glass shatter | 0.9439 | 2 | 98 | 402 | 22.1% | 5 / 2 |
| lamp broken | 0.7391 | 11 | 86 | 21,593 | 13.3% | 9 / 1 |
| tire flat | 0.8804 | 2 | 52 | 0 | 22.1% | 1 / 0 |

Size cutoffs use the training-mask p25 (3,013.5 pixels) and p75 (35,308.5 pixels). The rates below count annotated instance pixels missed by the same class. Instance overlap can count a pixel more than once.

| Class | Small missed / size | Medium missed / size | Large missed / size | Small share of missed pixels |
| --- | ---: | ---: | ---: | ---: |
| dent | 51.8% | 32.6% | 26.6% | 1.6% |
| scratch | 54.5% | 33.0% | 22.5% | 5.1% |
| crack | 55.8% | 63.8% | 0.0% | 29.7% |
| glass shatter | 0.0% | 45.3% | 2.4% | 0.0% |
| lamp broken | 64.1% | 16.4% | 10.6% | 0.5% |
| tire flat | 25.8% | 14.4% | 2.3% | 0.9% |

### Review filenames

- **Missed** — 000034.jpg, 000038.jpg, 000254.jpg, 000492.jpg, 000614.jpg, 000641.jpg, 000748.jpg, 000853.jpg, 000858.jpg, 000891.jpg, 000892.jpg, 000935.jpg
- **Hallucinated** — 000034.jpg, 000035.jpg, 000080.jpg, 000086.jpg, 000102.jpg, 000103.jpg, 000105.jpg, 000157.jpg, 000159.jpg, 000193.jpg, 000243.jpg, 000244.jpg
- **Class confusion** — 000016.jpg, 000034.jpg, 000035.jpg, 000038.jpg, 000086.jpg, 000193.jpg, 000350.jpg, 000356.jpg, 000381.jpg, 000385.jpg, 000423.jpg, 000426.jpg
- **Boundary band** — 000016.jpg, 000034.jpg, 000035.jpg, 000038.jpg, 000047.jpg, 000080.jpg, 000086.jpg, 000103.jpg, 000159.jpg, 000193.jpg, 000254.jpg, 000268.jpg
- **Large under-segmentation** — 000103.jpg, 000350.jpg, 000655.jpg, 000860.jpg, 000931.jpg, 000990.jpg, 001260.jpg, 001489.jpg, 001525.jpg, 001850.jpg, 002070.jpg, 002115.jpg
- **Large over-segmentation** — 000350.jpg, 000356.jpg, 000475.jpg, 000491.jpg, 000495.jpg, 000572.jpg, 000641.jpg, 000653.jpg, 000990.jpg, 001171.jpg, 001172.jpg, 001428.jpg
