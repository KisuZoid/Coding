"""Pixel reliability conditional on the model predicting foreground."""

from __future__ import annotations

from typing import Any

import numpy as np
import torch
from torch import Tensor

BINS = 15


def reliability_counts(
    confidence: Tensor,
    prediction: Tensor,
    target: Tensor,
) -> Tensor:
    foreground = prediction > 0
    confidence = confidence[foreground]
    indices = (confidence * BINS).long().clamp(max=BINS - 1)
    return torch.stack(
        (
            torch.bincount(indices, minlength=BINS),
            torch.bincount(indices, weights=confidence, minlength=BINS),
            torch.bincount(
                indices,
                weights=(prediction[foreground] == target[foreground]).float(),
                minlength=BINS,
            ),
        )
    )


def summarize_calibration(bins: np.ndarray, cm: np.ndarray) -> dict[str, Any]:
    counts, confidence, correct = bins.sum(0)
    total = int(counts.sum())
    image_counts = bins[:, 0].sum(1)
    average_confidence = bins[:, 1].sum(1) / image_counts.clip(min=1)
    diagonal = np.diagonal(cm, axis1=-2, axis2=-1)[:, 1:]
    union = (cm.sum(-1) + cm.sum(-2))[:, 1:] - diagonal
    present = (union > 0).sum(1)
    iou = (diagonal / union.clip(min=1)).sum(1) / present.clip(min=1)
    valid = (image_counts > 0) & (present > 0)
    correlation = None
    if valid.sum() > 1 and np.std(average_confidence[valid]) > 0 and np.std(iou[valid]) > 0:
        correlation = float(np.corrcoef(average_confidence[valid], iou[valid])[0, 1])
    return {
        "foreground_prediction_pixels": total,
        "foreground_prediction_coverage": total / int(cm.sum()) if cm.sum() else 0.0,
        "ece_15": float(np.abs(confidence - correct).sum() / total) if total else None,
        "image_confidence_iou_pearson": correlation,
        "image_correlation_n": int(valid.sum()),
        "bins": [
            {
                "lo": i / BINS,
                "hi": (i + 1) / BINS,
                "count": int(n),
                "confidence": float(c / n) if n else None,
                "accuracy": float(a / n) if n else None,
            }
            for i, (n, c, a) in enumerate(zip(counts, confidence, correct, strict=True))
        ],
    }
