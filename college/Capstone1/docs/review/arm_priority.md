# Colab screen priority

Run the two architecture-specific normalization and encoder BatchNorm factorials first. Their historical setting interacts with pretrained input statistics, and the GPU probe confirmed that all 36 ResNet encoder BN running means change when unfrozen. Hold batch four. Cost is three extra full runs per architecture. The risk is noisy train-mode running statistics.

| Order | Hybrid arm | Evidence and expected effect | Risk and cost |
| ---: | --- | --- | --- |
| 1 | Tversky, then focal-Tversky | Crack precision 0.702 and recall 0.388 point toward missed pixels. Penalizing false negatives may recover thin crack pixels. | New false positives may erase the recall benefit. One run per objective. |
| 2 | Cap the largest Focal class weights | Crack already gets a 3.13 loss weight alongside sampling. A cap probes whether heavy exposure destabilizes precision or distracts from other classes. | Crack recall may decline. One run. |
| 3 | Sampling exponent 0.5, then 0 | Existing sampling overexposes crack and reduces the share of glass and tire images. **Reversed crack hypothesis:** uniform sampling is expected to lower crack recall, with potential improvements to tire or glass. | Exposure is measured, while the model response remains a hypothesis. One run per setting. |
| 4 | Native random crops | Many cracks are narrow on the 512 grid, and small instances have substantial misses. Preserving local detail might recover them. | Cropping removes context, and native eval adds tile latency. One training run and separate validation replays. |
| 5 | Train at 640 | Higher input resolution may preserve thin structures. | Higher memory/latency. One training run with matched-size and native validation. |
| 6 | Human label QA | Candidate outliers and far dent/scratch false positives justify review. | Annotation versus model errors require a human. Use separately verified reviewed drops, ignored regions or masks, one arm per populated decision class. |

The boundary-loss arm remains optional. At 10 px most dent/scratch background false positives remain outside the margin, so boundary loss has a weaker first-pass target. Remove earlier broad augmentation, copy-paste and optimizer screens from the capped queue. The tuned SegFormer sweep and weak-label external arm remain separate. [Error analysis](error_analysis.md) · [Sampling evidence](../../ml/datasets/reports/capstone2/sampling_exposure.json) · [Smoke matrix](smoke_matrix.md)
