# ADR 0016 — SegFormer-B1 as the third Capstone2 architecture

Accepted 2026-12-14 for the research comparison. Release status is `NOT_TRAINED`.

## Decision

Use ImageNet-1K MiT-B1 with the stock SegFormer MLP decoder and a freshly initialized seven-class classifier. Two fresh 1×1 auxiliary heads on stages one and two preserve the existing supervision resolutions and Dice + Focal weights (0.75, 0.15, 0.10). The wrapper normalizes the shared RGB [0, 1] input with the source checkpoint's channel statistics and upsamples the main logits to the input size. The encoder and heads use the trainer's respective backbone and head learning rates.

- **Hardware fit.** B1 completed the training and validation smoke below the requested 3.3 GB threshold on the 4,096 MiB RTX 3050 Laptop GPU.
- **Comparison.** The three arms are the ResNet34 U-Net CNN, the ResNet34 hybrid with bottleneck transformer, and the hierarchical MiT transformer with an MLP decoder. The third comparison measures the complete architecture, including its decoder and pretrained initialization. Use the same official CarDD splits, 512×512 resize, training augmentation, class sampling, objective, optimizer, schedule and seeds 42, 1337 and 2024. All SegFormer runs use the architecture tag `segformer_b1`.
- **Dependencies.** The workstation's existing transformers 5.9.0 supplies MiT and the decoder. torch 2.5.1+cu121, CUDA packages and CI requirements are unchanged. The API loads transformers only when constructing this architecture.

## Measured variant selection

Measurements used separate processes, seed 42, five epochs, eight seeded CarDD train images and four validation images, physical batch four, accumulation one, FP16 CUDA autocast and GradScaler during training, AdamW, warmup, deep supervision and EMA validation in FP32. The train subset used the repository augmentation and shuffle. Both variants used the same train-derived class weights. The table gives maximum PyTorch allocated and reserved memory in decimal GB and whole-device used memory sampled with nvidia-smi every 50 ms. Epoch timing covers training and validation and excludes checkpoint I/O.

| MiT | Allocated GB | Reserved GB | Device peak MiB | Seconds per epoch, in order | Training loss, first → last | OOM |
| --- | ---: | ---: | ---: | --- | --- | --- |
| B0 | 1.269 | 1.523 | 1,592 | 1.03, 0.43, 0.44, 0.42, 0.42 | 0.6285 → 0.5610 | No |
| B1 | 1.866 | 2.315 | 2,346 | 0.88, 0.52, 0.51, 0.51, 0.51 | 0.6196 → 0.5368 | No |

Both probes completed with finite losses. B1's sampled device peak was 2.460 GB. These subset measurements establish feasibility at this resolution. Comparative accuracy awaits the controlled runs. Local probe logs are under `ml/experiments/smoke_segformer_selection/{b0,b1}/`. An independent five-epoch run through `--model segformer` produced the same B1 loss trajectory and allocator peak.

## Offline weights and checkpoint boundary

The upstream classification checkpoint has 194 tensors. Load the complete classification model locally, check all loading diagnostics, then transfer the 192 encoder tensors with strict key and shape checking. The two ImageNet classifier tensors belong to the source task. Both source checkpoints loaded with zero missing, unexpected or mismatched keys. The seven-class decoder and auxiliary heads initialize from the run seed.

| Source | Revision | SHA-256 of pytorch_model.bin |
| --- | --- | --- |
| [NVIDIA MiT-B0](https://huggingface.co/nvidia/mit-b0/tree/80983a413c30d36a39c20203974ae7807835e2b4) | `80983a413c30d36a39c20203974ae7807835e2b4` | `4af8348c2a802bf76115d34797ff5ce1d9f110bb8593c22d9b66d8bd7fa227fc` |
| [NVIDIA MiT-B1](https://huggingface.co/nvidia/mit-b1/tree/13ddceec4e8bdf401e7cd7acf5aebc526222518c) | `13ddceec4e8bdf401e7cd7acf5aebc526222518c` | `980b86b60db37b1b1528086f6c53d253d879e9e09ebe07397b40fd275738a3bf` |

The Colab archive carries the B1 checkpoint, configuration, processor metadata, model card and full NVIDIA licence under `weights/mit-b1/`. The licence restricts use to non-commercial research or evaluation. The package builder checks each asset hash. Serving a trained checkpoint reconstructs B1 locally and strictly restores its complete segmentation state. [NVIDIA SegFormer licence](https://github.com/NVlabs/SegFormer/blob/master/LICENSE)

Inspection of the trainer found that its saved state dictionary referenced live parameter storage. Restoring raw parameters after EMA validation also replaced the values queued for saving. New checkpoints serialize the actual EMA inference weights and keep separate optimizer-matched raw weights for resume. Legacy checkpoints remain readable. The five Capstone1 checkpoints and recorded metrics retain their original provenance.

The catalogue advertises one planned seed-42 entry and releases it only after checkpoint and result review. Smoke artefacts stay outside the registry. The default remains `final60_hybrid_seed42`.
