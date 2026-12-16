"""Opt-in training-only perturbations for the CarDD v2 improved arm."""

from dataclasses import dataclass

import torch
from torch import Tensor
from torch.nn import functional as F


@dataclass(frozen=True)
class AugmentationPolicy:
    min_scale: float = 0.85
    max_scale: float = 1.12
    max_translation: float = 0.05
    brightness_span: float = 0.16
    contrast_span: float = 0.28
    blur_probability: float = 0.15
    glare_probability: float = 0.12


IMPROVED_AUGMENTATION = AugmentationPolicy()
SMALL_DAMAGE_SAMPLING_BONUS = 0.5


def degrade_capture(image: Tensor, policy: AugmentationPolicy) -> Tensor:
    if torch.rand(()).item() < policy.blur_probability:
        image = F.avg_pool2d(
            F.pad(image.unsqueeze(0), (2, 2, 2, 2), mode="reflect"), 5, stride=1
        ).squeeze(0)
    if torch.rand(()).item() < policy.glare_probability:
        y = torch.linspace(0, 1, image.shape[-2]).unsqueeze(1)
        x = torch.linspace(0, 1, image.shape[-1])
        center = torch.rand(2)
        glare = torch.exp(-((x - center[0]).square() + (y - center[1]).square()) / 0.015)
        image = image + 0.45 * glare * (1.0 - image)
    return image


COPY_PASTE_CLASSES = (1, 2, 4)  # dent, scratch, glass shatter


def paste_instance(
    image: Tensor,
    masks: Tensor,
    labels: Tensor,
    donor_image: Tensor,
    donor_mask: Tensor,
    donor_label: int,
) -> tuple[Tensor, Tensor, Tensor]:
    """Paste a train mask at its source coordinates when the target has room."""
    region = donor_mask.bool()
    if donor_label not in COPY_PASTE_CLASSES or not region.any() or masks[:, region].any():
        return image, masks, labels
    composite = torch.where(region.unsqueeze(0), donor_image, image)
    return (
        composite,
        torch.cat((masks, donor_mask.unsqueeze(0))),
        torch.cat((labels, labels.new_tensor([donor_label]))),
    )
