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


def _image_scores(bins: np.ndarray, cm: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    support = bins[:, 0].sum(1)
    confidence = bins[:, 1].sum(1) / support.clip(min=1)
    tp = np.diagonal(cm, axis1=-2, axis2=-1)[:, 1:]
    union = (cm.sum(-1) + cm.sum(-2))[:, 1:] - tp
    iou = (tp / union.clip(min=1)).sum(1) / (union > 0).sum(1).clip(min=1)
    return confidence, iou


def selective_risk(bins: np.ndarray, cm: np.ndarray) -> dict[str, Any]:
    """Confidence-ranked image retention. Empty foreground predictions rank last."""
    confidence, iou = _image_scores(bins, cm)
    order = np.argsort(-confidence, kind="stable")
    n = len(order)
    if not n:
        return {"aurc": None, "curve": []}
    ranked = np.cumsum(iou[order]) / np.arange(1, n + 1)
    curve = []
    for target in (0.25, 0.50, 0.75, 0.90, 1.0):
        keep = max(1, round(target * n))
        threshold = float(confidence[order[keep - 1]])
        # Apply the threshold to all tied images so it can be reproduced in inference.
        selected = (confidence >= threshold) if threshold else np.ones(n, dtype=bool)
        curve.append(
            {
                "coverage": float(selected.mean()),
                "mean_iou": float(iou[selected].mean()),
                "confidence_threshold": threshold,
            }
        )
    return {"aurc": float((1 - ranked).mean()), "curve": curve}


def checked_temperature(value: float) -> float:
    if not np.isfinite(value) or value <= 0:
        raise ValueError("Temperature must be positive and finite")
    return value


TEMPERATURES = (0.55, 0.7, 0.85, 1.0, 1.15, 1.35, 1.6, 2.0, 2.5)


class CrossFitTemperature:
    """Image-mean pixel NLL and reliability counts for scalar temperature candidates."""

    def __init__(self) -> None:
        self.losses: list[np.ndarray] = []
        self.bins: list[np.ndarray] = []

    def update(self, logits: Tensor, prediction: Tensor, truth: Tensor) -> None:
        losses, bins = [], []
        for temperature in TEMPERATURES:
            log_prob = (logits / temperature).log_softmax(1)
            loss = -log_prob.gather(1, truth[:, None])[:, 0].mean((-2, -1))
            confidence = log_prob.gather(1, prediction[:, None])[:, 0].exp()
            losses.append(loss.cpu().numpy())
            bins.append(
                torch.stack(
                    [
                        reliability_counts(q, p, y)
                        for q, p, y in zip(confidence, prediction, truth, strict=True)
                    ]
                )
                .cpu()
                .numpy()
            )
        self.losses.extend(np.stack(losses, axis=1))
        self.bins.extend(np.stack(bins, axis=1))

    def summarize(self, cm: np.ndarray, names: list[str]) -> dict[str, Any]:
        from ml.evaluation.paired import FOLD_SEED, ece_paired

        if len(cm) < 2:
            raise ValueError("Temperature cross-fitting requires at least two validation images")
        order = np.argsort(names)
        a, b = np.array_split(order[np.random.default_rng(FOLD_SEED).permutation(len(cm))], 2)
        nll, bins = np.stack(self.losses), np.stack(self.bins)
        plain = bins[:, TEMPERATURES.index(1.0)]
        fitted = np.empty_like(plain)
        folds = []
        for i, (train, held) in enumerate(((a, b), (b, a))):
            choice = int(nll[train].mean(0).argmin())
            fitted[held] = bins[held, choice]
            tuned = selective_risk(bins[train, choice], cm[train])
            threshold = tuned["curve"][3]["confidence_threshold"]
            conf, iou = _image_scores(fitted[held], cm[held])
            selected = conf >= threshold
            folds.append(
                {
                    "temperature": TEMPERATURES[choice],
                    "ece_delta": ece_paired(fitted[held], plain[held], FOLD_SEED + i),
                    "threshold_for_90pct_training_half_coverage": threshold,
                    "held_threshold_coverage": float(selected.mean()),
                    "held_threshold_mean_iou": float(iou[selected].mean())
                    if selected.any()
                    else None,
                }
            )
        return {
            "folds": folds,
            "candidate_temperatures": TEMPERATURES,
            "before": summarize_calibration(plain, cm),
            "after": summarize_calibration(fitted, cm),
            "pooled_ece_delta": ece_paired(fitted, plain, FOLD_SEED + 2),
            "before_selective": selective_risk(plain, cm),
            "after_selective": selective_risk(fitted, cm),
            "full_validation_temperature": TEMPERATURES[int(nll.mean(0).argmin())],
            "segmentation_predictions_preserved": True,
        }
