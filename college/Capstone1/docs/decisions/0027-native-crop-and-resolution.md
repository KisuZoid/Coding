# ADR 0027 — Native crops and resolution screens

Status **ACCEPTED**

Add an explicit training-only crop with scale jitter and optional larger-input or overlapping tiled native evaluation. Score predicted logits back on the common CarDD reference grid. Record both training and evaluation sizes. Reuse the interpolated hybrid position grid. Keep batch four for the BN factorial and freeze encoder BN at smaller microbatches.

Single-step VRAM probes and short smokes establish feasibility on the measured hardware. The decision makes no claim of an accuracy improvement or full Colab runtime.
