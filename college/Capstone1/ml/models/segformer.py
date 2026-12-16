"""SegFormer-B1 with ImageNet MiT initialization and CarDD deep supervision."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path
from typing import cast

import torch
from torch import Tensor, nn
from torch.nn import functional as F

SEGFORMER_ARCH = "segformer_b1"
MIT_B1_WEIGHTS = Path(__file__).resolve().parents[2] / "weights" / "mit-b1"


class SegFormerB1(nn.Module):
    """Accept the shared RGB [0, 1] input and return three scales of logits."""

    def __init__(self, num_classes: int = 7, weights_path: Path | None = None) -> None:
        super().__init__()
        # The five trained catalogue models also run in the smaller CPU CI environment.
        hf = import_module("transformers")
        widths = [64, 128, 320, 512]
        config = hf.SegformerConfig(hidden_sizes=widths, num_labels=num_classes)
        network = hf.SegformerForSemanticSegmentation(config)
        self.encoder: nn.Module = network.segformer
        self.decode_head: nn.Module = network.decode_head
        self.aux1 = nn.Conv2d(widths[0], num_classes, 1)
        self.aux2 = nn.Conv2d(widths[1], num_classes, 1)
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))
        if weights_path is not None:
            # Transformers maps NVIDIA's original tensor names to its current layout.
            # Validate the complete ImageNet model before transferring only its encoder.
            source_config = hf.SegformerConfig.from_pretrained(weights_path, local_files_only=True)
            state = torch.load(
                weights_path / "pytorch_model.bin", map_location="cpu", weights_only=True
            )
            source, info = hf.SegformerForImageClassification.from_pretrained(
                None,
                config=source_config,
                state_dict=state,
                local_files_only=True,
                output_loading_info=True,
            )
            if any(info.values()):
                raise ValueError(f"Incomplete MiT classification checkpoint: {info}")
            self.encoder.load_state_dict(source.segformer.state_dict(), strict=True)

    def forward(self, images: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        features = self.encoder((images - self.mean) / self.std, output_hidden_states=True)
        stages = features.hidden_states
        logits = self.decode_head(stages)
        main = F.interpolate(logits, size=images.shape[-2:], mode="bilinear", align_corners=False)
        return cast(Tensor, main), self.aux1(stages[0]), self.aux2(stages[1])
