"""Small-damage evaluation slice (Phase 7).

Criterion (dataset-derived, defined and measured in this module):

  An instance is "small damage" when its resized-512 mask area is below the
  25th percentile of the *train split* per-instance mask-area distribution.

  Measured on CarDD-COCO train2017 (2026-09-08):
  p25 area at 512x512 ~= 3014 px, n = 6211 instances.
  This sits below the dent/scratch medians but above the crack median, so it
  captures exactly the "easy to miss" small tail (crack, small scratches, small
  dents) rather than labelling whole classes as small.

The slice aggregates per-class confusion only from the masks of small instances;
everything the model predicts everywhere else is counted against this target,
so the metrics reflect ability to land on the small regions specifically.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import Tensor

from ml.training.cardd_dataset import TARGET_SIZE


def quantile_area(q: float, data_root: str, split: str = "train2017") -> float:
    """Return the q-th percentile of per-instance mask area at 512x512 resize."""
    areas = instance_areas_by_image_id(Path(data_root), split)
    return area_quantile(q, areas)


def area_quantile(q: float, by_image: dict[int, list[float]]) -> float:
    return float(np.percentile([area for areas in by_image.values() for area in areas], 100 * q))


def instance_areas_by_image_id(data_root: Path, split: str) -> dict[int, list[float]]:
    from ml.datasets.cardd_adapter import CarddAdapter

    adapter = CarddAdapter(data_root, split)
    size = (TARGET_SIZE, TARGET_SIZE)
    return {
        image.image_id: [
            float(cv2.resize(mask, size, interpolation=cv2.INTER_NEAREST).sum())
            for mask in adapter.rasterize(image)
        ]
        for image in adapter.images()
    }


class SmallDamageSlice:
    """Filters per-instance masks to those below a given area threshold."""

    def __init__(self, threshold: float) -> None:
        self.threshold = threshold

    def small_mask(self, masks: np.ndarray, areas: Iterable[float]) -> np.ndarray:
        """Return a copy of `masks` (N, H, W) with large instances zeroed."""
        kept = np.zeros_like(masks)
        for i, area in enumerate(areas):
            if float(area) < self.threshold:
                kept[i] = masks[i]
        return kept

    def target_classes(self, small_masks: np.ndarray, labels: np.ndarray) -> Tensor:
        """Aggregate small-instance masks into a (H, W) class-index target."""
        h, w = small_masks.shape[1:]
        target = np.zeros((h, w), dtype=np.int64)
        for mask, label in zip(small_masks, labels, strict=True):
            if int(mask.sum()) > 0:
                target[mask > 0] = int(label)
        return torch.as_tensor(target, dtype=torch.long)


def small_damage_summary(confusion: Tensor) -> dict[str, float]:
    """Compact summary values for the small-damage slice."""
    from ml.evaluation.metrics import mean_dice, mean_iou, mean_precision, mean_recall

    return {
        "small_mean_iou": mean_iou(confusion),
        "small_mean_dice": mean_dice(confusion),
        "small_mean_precision": mean_precision(confusion),
        "small_mean_recall": mean_recall(confusion),
    }


class SizeMetrics:
    """Per-instance detection and IoU on ground-truth size domains."""

    def __init__(self, p25: float, p75: float) -> None:
        self.p25 = p25
        self.p75 = p75
        self.instances = np.zeros((7, 4), dtype=np.int64)
        self.components = np.zeros((7, 2), dtype=np.int64)
        self.confusion = np.zeros((3, 7, 7), dtype=np.int64)

    def update(
        self,
        pred: np.ndarray,
        truth: np.ndarray,
        masks: np.ndarray,
        labels: np.ndarray,
        areas: Iterable[float],
    ) -> None:
        domains = np.full(truth.shape, 3, dtype=np.uint8)
        small_truth = np.zeros((7, *truth.shape), dtype=bool)
        for mask, label, area in zip(masks, labels, areas, strict=False):
            if not 1 <= label <= 6:
                continue
            region = mask.astype(bool)
            pixels = int(region.sum())
            if not pixels:
                continue
            bucket = 0 if area < self.p25 else 1 if area < self.p75 else 2
            selected = region & (truth == label)
            domains[selected] = np.minimum(domains[selected], bucket)
            if bucket == 0:
                hit = int((region & (pred == label)).sum())
                self.instances[label] += (pixels, hit, 1, 2 * hit >= pixels)
                small_truth[label] |= region
        for bucket in range(3):
            keep = domains == bucket
            self.confusion[bucket] += np.bincount(
                truth[keep] * 7 + pred[keep], minlength=49
            ).reshape(7, 7)
        for label in range(1, 7):
            pixels = (pred == label).astype(np.uint8)
            if not pixels.any():
                continue
            _, components, stats, _ = cv2.connectedComponentsWithStats(pixels, connectivity=8)
            sizes = stats[1:, cv2.CC_STAT_AREA]
            overlap = np.bincount(components[small_truth[label]], minlength=len(stats))[1:]
            eligible = (sizes > 0) & (sizes < self.p25)
            self.components[label] += (eligible.sum(), (eligible & (2 * overlap >= sizes)).sum())

    def summary(self) -> dict[str, object]:
        def rate(numerator: int, denominator: int) -> float | None:
            return numerator / denominator if denominator else None

        buckets = {}
        for name, cm in zip(("small", "medium", "large"), self.confusion, strict=True):
            tp = cm.diagonal()
            union = cm.sum(0) + cm.sum(1) - tp
            rates = {str(i): rate(int(tp[i]), int(union[i])) for i in range(1, 7)}
            defined = [v for v in rates.values() if v is not None]
            buckets[name] = {
                "per_class_iou": rates,
                "foreground_miou": (sum(defined) / len(defined) if defined else None),
                "domain_pixels": int(cm.sum()),
            }
        per_class = {}
        for label in range(1, 7):
            pixels, hit, total, detected = (int(x) for x in self.instances[label])
            predicted, correct = (int(x) for x in self.components[label])
            per_class[str(label)] = {
                "small_instance_pixels": pixels,
                "small_instances": total,
                "small_instance_pixel_recall": rate(hit, pixels),
                "small_instance_detection_rate": rate(detected, total),
                "predicted_small_components": predicted,
                "small_component_precision": rate(correct, predicted),
            }
        return {
            "cutoffs_px512": [self.p25, self.p75],
            "per_class": per_class,
            "size_stratified_iou": buckets,
        }
