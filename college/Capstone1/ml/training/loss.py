"""Shared training losses and target aggregation for CarDD segmentation.

`aggregate_targets` and `cross_entropy_loss` are shared by the smoke trainer and
the real training entrypoint so the target/loss semantics cannot diverge
between the two paths.

Run inside the `ai` conda environment.

## Loss correction history

- Phase 4: `bce_loss` over positive pixels only — degenerate (ADR 0007 retracted).
- Phase 8a: BCE with `pos_weight=4` over all pixels — still incompatible with
  argmax decoding (background is a *never-set* channel in `aggregate_targets`,
  so BCE pushes it below every damage channel). See ADR 0008.
- Phase 8b (current): class-weighted softmax cross-entropy over the argmax of
  the aggregated target. Background is a real class; decode = argmax, exactly
  the confusion-metric decode. This is the standard semantic-segmentation
  objective.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import torch
import torch.nn.functional as F
from torch import Tensor

DICE_SMOOTH = 1e-6  # soft Dice smoothing (architecture spec 19A)
FOCAL_GAMMA = 2.0  # Focal loss gamma (architecture spec 19A)
DEEP_SUPERVISION_WEIGHTS = (0.75, 0.15, 0.10)  # main, aux1, aux2
BACKGROUND_PIXEL_WEIGHT = 0.1  # fixed reduced background weight (spec 19A)


@dataclass(frozen=True)
class ClassWeights:
    """Pixel-class weights for the Focal term, derived from the train split.

    ``foreground`` maps CarDD category id (1..6) to its weight; ``background``
    is the fixed reduced weight applied to class 0.
    """

    foreground: dict[int, float]
    background: float = BACKGROUND_PIXEL_WEIGHT

    def as_tensor(self, num_classes: int, device: torch.device) -> Tensor:
        weights = torch.full((num_classes,), 1.0, device=device)
        weights[0] = self.background
        for class_id, value in self.foreground.items():
            if 1 <= class_id < num_classes:
                weights[class_id] = value
        return weights


def aggregate_targets(masks: Tensor, labels: Tensor, num_classes: int) -> Tensor:
    """Aggregate per-instance masks into per-class binary targets (B, C, H, W).

    `masks` is (B, N, H, W) uint8 per-instance; `labels` is (B, N) int64 with
    -1 marking padded instances. Padded instances have all-zero masks, so OR
    aggregation ignores them. Class channels are indexed by the dataset
    category id; channel 0 (background) is never set (its pixels are the
    complement of all damage channels).
    """
    b, _n, h, w = masks.shape
    targets = torch.zeros(b, num_classes, h, w, device=masks.device, dtype=masks.dtype)
    for i in range(_n):
        cls = labels[:, i]
        m = masks[:, i]
        for c in range(1, num_classes):
            sel = cls == c
            if bool(sel.any()):
                targets[sel, c] = torch.maximum(targets[sel, c], m[sel])
    return targets


def class_targets(masks: Tensor, labels: Tensor, num_classes: int) -> Tensor:
    """Return the argmax class-index target (B, H, W) long, background = class 0.

    Built from `aggregate_targets`, so overlapping damage classes collapse to a
    single label per pixel — the same decode the evaluation harness uses.
    """
    return aggregate_targets(masks, labels, num_classes).argmax(dim=1)


def cross_entropy_loss(
    logits: Tensor,
    masks: Tensor,
    labels: Tensor,
    num_classes: int,
) -> Tensor:
    """Softmax cross-entropy between logits and the argmax class target.

    Background is class 0. Uses the same decode as the evaluation harness
    (argmax), so training and metric semantics match. Uniform weighting is the
    default baseline; a weighted variant can be added behind an ADR later.
    """
    targets = class_targets(masks, labels, num_classes)
    return F.cross_entropy(logits, targets)


def resize_targets_nearest(targets: Tensor, size: tuple[int, int]) -> Tensor:
    """Nearest-neighbour resize of per-class target channels to `size`.

    Used to bring full-resolution targets to the auxiliary-head resolutions
    (architecture spec 8 / 19A). Returns the input unchanged when already at
    the right resolution.
    """
    if targets.shape[-2:] == size:
        return targets
    return cast(Tensor, F.interpolate(targets, size=size, mode="nearest"))


PIXEL_IGNORE_INDEX = -100


def loss_terms(
    logits: Tensor,
    targets: Tensor,
    weights: Tensor,
    smooth: float = DICE_SMOOTH,
    gamma: float = FOCAL_GAMMA,
    *,
    valid: Tensor | None = None,
) -> tuple[Tensor, Tensor]:
    """Return foreground Dice and weighted Focal. False validity masks all loss gradients."""
    log_probs = torch.log_softmax(logits.float(), dim=1)
    probs = log_probs.exp()
    indices = targets.argmax(dim=1)
    log_pt = log_probs.gather(1, indices.unsqueeze(1)).squeeze(1)
    focal = -(weights[indices] * (1.0 - log_pt.exp()).pow(gamma) * log_pt)
    if valid is not None:
        probs = probs * valid.unsqueeze(1)
        targets = targets * valid.unsqueeze(1)
        focal = (focal * valid).sum() / valid.sum().clamp_min(1)
    else:
        focal = focal.mean()
    pred = probs[:, 1:]
    gold = targets[:, 1:]
    dims = (0, 2, 3)
    overlap = (pred * gold).sum(dim=dims)
    support = pred.sum(dim=dims) + gold.sum(dim=dims)
    dice = 1.0 - (2.0 * overlap + smooth) / (support + smooth)
    return dice.sum() / max(dice.numel(), 1), focal


def level_loss(
    logits: Tensor,
    targets: Tensor,
    weights: Tensor,
    smooth: float = DICE_SMOOTH,
    gamma: float = FOCAL_GAMMA,
    *,
    dice_weight: float = 0.5,
    valid: Tensor | None = None,
) -> Tensor:
    dice, focal = loss_terms(logits, targets, weights, smooth, gamma, valid=valid)
    return dice_weight * dice + (1.0 - dice_weight) * focal


def auxiliary_objective(
    logits: Tensor,
    target: Tensor,
    valid: Tensor | None,
    name: str,
    *,
    alpha: float = 0.3,
    beta: float = 0.7,
    gamma: float = 1.33,
) -> Tensor:
    """Optional Lovasz foreground Jaccard surrogate or trimap cross-entropy."""
    if name in {"tversky", "focal_tversky"}:
        probs = logits.float().softmax(1)[:, 1:]
        gold = F.one_hot(target, logits.shape[1]).permute(0, 3, 1, 2)[:, 1:].float()
        if valid is not None:
            probs = probs * valid[:, None]
            gold = gold * valid[:, None]
        dims = (0, 2, 3)
        tp = (probs * gold).sum(dims)
        fp = (probs * (1.0 - gold)).sum(dims)
        fn = ((1.0 - probs) * gold).sum(dims)
        smooth = 1e-6
        err = (1.0 - (tp + smooth) / (tp + alpha * fp + beta * fn + smooth)).clamp_min(0)
        focal = torch.pow(err, gamma) if name == "focal_tversky" else err
        return focal.mean()
    if name == "boundary":
        planes = F.one_hot(target, logits.shape[1]).permute(0, 3, 1, 2).float()
        band = (F.max_pool2d(planes, 5, 1, 2) + F.max_pool2d(-planes, 5, 1, 2)).amax(1) > 0
        if valid is not None:
            # Exclude the ignore boundary as well as the ignored pixels.
            band = band & (F.max_pool2d((~valid).unsqueeze(1).float(), 5, 1, 2)[:, 0] == 0)
        return (F.cross_entropy(logits.float(), target, reduction="none") * band).sum() / (
            band.sum().clamp_min(1)
        )
    if name != "lovasz":
        raise ValueError(f"Unknown additional loss {name!r}")
    probs = logits.float().softmax(1).transpose(1, 3)
    target = target.transpose(1, 2)
    if valid is not None:
        selection = valid.transpose(1, 2)
        probs, target = probs[selection], target[selection]
    else:
        probs, target = probs.reshape(-1, logits.shape[1]), target.reshape(-1)
    terms = []
    for cls in range(1, logits.shape[1]):
        foreground = (target == cls).float()
        if foreground.any():
            errors = (foreground - probs[:, cls]).abs()
            ordered, order = errors.sort(descending=True)
            foreground = foreground[order]
            intersection = foreground.sum() - foreground.cumsum(0)
            union = foreground.sum() + (1.0 - foreground).cumsum(0)
            jaccard = 1.0 - intersection / union
            gradient = torch.cat((jaccard[:1], jaccard[1:] - jaccard[:-1]))
            terms.append(torch.dot(ordered, gradient))
    return torch.stack(terms).mean() if terms else logits.sum() * 0


def dice_focal_loss(
    main_logits: Tensor,
    aux1_logits: Tensor | None,
    aux2_logits: Tensor | None,
    masks: Tensor,
    labels: Tensor,
    num_classes: int,
    weights: ClassWeights,
    smooth: float = DICE_SMOOTH,
    gamma: float = FOCAL_GAMMA,
    *,
    dice_weight: float = 0.5,
    deep_supervision: bool = True,
    extra_loss: str | None = None,
    extra_weight: float = 0.0,
    tversky: tuple[float, float, float] = (0.3, 0.7, 1.33),
) -> tuple[Tensor, dict[str, float]]:
    """Deep-supervised Dice + Focal training objective.

    Sums the per-level objective with the locked weights 0.75 / 0.15 / 0.10.
    Auxiliary targets are nearest-neighbour resized to the head resolution.
    `aux1_logits` / `aux2_logits` may be ``None`` (legacy single-output
    models, in which case only the main objective is used).

    Returns the total loss plus a per-level breakdown for logging.
    """
    targets = aggregate_targets(masks, labels, num_classes).float().to(main_logits.device)
    weight_tensor = weights.as_tensor(num_classes, main_logits.device)
    ignore = labels == PIXEL_IGNORE_INDEX
    valid = None
    if ignore.any():
        valid = ~((masks.bool() & ignore[..., None, None]).any(1)).to(main_logits.device)

    def validity_at(logits: Tensor) -> Tensor | None:
        if valid is None:
            return None
        return resize_targets_nearest(valid[:, None].float(), (logits.shape[-2], logits.shape[-1]))[
            :, 0
        ].bool()

    main_scale = level_loss(
        main_logits,
        targets,
        weight_tensor,
        smooth=smooth,
        gamma=gamma,
        dice_weight=dice_weight,
        valid=valid,
    )
    total = DEEP_SUPERVISION_WEIGHTS[0] * main_scale if deep_supervision else main_scale
    parts: dict[str, float] = {"main": float(main_scale.item())}

    if deep_supervision and aux1_logits is not None:
        t1 = resize_targets_nearest(targets, (int(aux1_logits.shape[2]), int(aux1_logits.shape[3])))
        a1 = level_loss(
            aux1_logits,
            t1,
            weight_tensor,
            smooth=smooth,
            gamma=gamma,
            dice_weight=dice_weight,
            valid=validity_at(aux1_logits),
        )
        total = total + DEEP_SUPERVISION_WEIGHTS[1] * a1
        parts["aux1"] = float(a1.item())
    if deep_supervision and aux2_logits is not None:
        t2 = resize_targets_nearest(targets, (int(aux2_logits.shape[2]), int(aux2_logits.shape[3])))
        a2 = level_loss(
            aux2_logits,
            t2,
            weight_tensor,
            smooth=smooth,
            gamma=gamma,
            dice_weight=dice_weight,
            valid=validity_at(aux2_logits),
        )
        total = total + DEEP_SUPERVISION_WEIGHTS[2] * a2
        parts["aux2"] = float(a2.item())
    if extra_loss is not None and extra_weight > 0:
        alpha, beta, gamma = tversky
        extra = auxiliary_objective(
            main_logits,
            targets.argmax(1),
            valid,
            extra_loss,
            alpha=alpha,
            beta=beta,
            gamma=gamma,
        )
        total = total + extra_weight * extra
        parts[extra_loss] = float(extra.item())
    return total, parts
