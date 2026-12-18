"""Optional larger inputs and bounded native-resolution evaluation."""

from collections.abc import Callable
from typing import cast

import numpy as np
import torch
from torch import Tensor
from torch.nn import functional as F

TILE = 512
STRIDE = 384


def _starts(length: int) -> list[int]:
    last = max(0, length - TILE)
    return [*range(0, last, STRIDE), last]


def _native(image: np.ndarray, predict: Callable[[Tensor], Tensor], device: torch.device) -> Tensor:
    height, width = image.shape[:2]
    totals = torch.zeros((7, height, width))
    counts = torch.zeros((height, width))
    for top in _starts(height):
        for left in _starts(width):
            patch = image[top : top + TILE, left : left + TILE]
            h, w = patch.shape[:2]
            tensor = torch.from_numpy(np.ascontiguousarray(patch)).permute(2, 0, 1)
            tensor = tensor.to(device, torch.float32).div_(255)
            tensor = F.pad(tensor, (0, TILE - w, 0, TILE - h), mode="replicate")
            result = F.interpolate(
                predict(tensor[None]), (TILE, TILE), mode="bilinear", align_corners=False
            )
            totals[:, top : top + h, left : left + w] += result[0, :, :h, :w].cpu()
            counts[top : top + h, left : left + w] += 1
    return totals.div_(counts)[None]


def evaluation_logits(
    images: Tensor,
    native: list[np.ndarray] | None,
    size: int | str,
    predict: Callable[[Tensor], Tensor],
) -> Tensor:
    shape = images.shape[-2:]
    if size == "native":
        if native is None or any(image is None for image in native):
            raise ValueError("Native evaluation requires native RGB images in the dataset")
        return torch.cat(
            [
                F.interpolate(
                    _native(image, predict, images.device),
                    shape,
                    mode="bilinear",
                    align_corners=False,
                )
                for image in native
            ]
        ).to(images.device)
    size = int(size)
    if shape == (size, size):
        return predict(images)
    resized = F.interpolate(images, (size, size), mode="bilinear", align_corners=False)
    return cast(
        Tensor, F.interpolate(predict(resized), shape, mode="bilinear", align_corners=False)
    )
