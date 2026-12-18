# Small-damage segmentation metrics

All masks are evaluated on the fixed 512 × 512 CarDD grid. Original polygon area is scaled to that grid. The original training instances set p25 = 3,013.5 px and p75 = 35,308.5 px. Small is strictly below p25, medium starts at p25, and large starts at p75. Predictions at other resolutions are resized to the reference grid as logits before class assignment.

**Legacy small-damage foreground mIoU** retains the historical protocol. Only masks from small instances are painted into a target map, in annotation order, with the later mask winning overlaps. Every other pixel, including medium and large damage, becomes background. The full image prediction is compared with this target without masking its support. Pixel confusion counts are summed across images before taking the unweighted mean of all six foreground IoUs. The raw default scores 0.0357. Correct predictions on larger damage can contribute legacy false positives, and the denominator includes the full prediction footprint.

The error analysis measures the fraction of pixels in annotated small instances whose predicted class differs from that instance’s class. Its reported 52–64% misses correspond to roughly 36–48% recall for the classes discussed. It does not use the legacy IoU denominator, and overlapping truth masks can contribute more than once.

| Added metric | Definition |
| --- | --- |
| Per-class small-instance pixel recall | Sum same-class predicted pixels within each small instance, divided by the sum of the small instance masks’ pixels. Overlapping instances contribute independently. |
| Per-class instance detection | Fraction of small instances with a same-class prediction on at least half of their rasterized pixels. |
| Per-class predicted small-component precision | Eight-connected components in each predicted class with area below p25 qualify. A qualifying component counts as correct when at least half of its area is inside the union of same-class small truth. |
| Size-stratified foreground mIoU | Keep only pixels in each ground-truth bucket whose instance class agrees with the canonical semantic target. When two qualifying instances overlap, use the smaller bucket. Pool the restricted confusion over images and macro-average foreground classes with a nonempty union. A prediction on background truth is outside this domain. |

Absent denominators are represented by JSON null. The legacy score, new metrics and evaluated support are available together. [Three-mode validation evidence](../../ml/datasets/reports/capstone2/validation_closure.json)
