"""Foreground mIoU and paired image-bootstrap selection rules."""

from typing import Any

import numpy as np

REPS = 1000
FOLD_SEED = 2024


def foreground_iou(confusion: np.ndarray) -> np.ndarray:
    tp = np.diagonal(confusion, axis1=-1, axis2=-2)
    union = confusion.sum(-1) + confusion.sum(-2) - tp
    return np.asarray((tp[..., 1:] / union[..., 1:].clip(min=1)).mean(-1))


def paired(candidate: np.ndarray, baseline: np.ndarray, seed: int) -> dict[str, Any]:
    n = len(candidate)
    rng = np.random.default_rng(seed)
    counts = rng.multinomial(n, np.full(n, 1 / n), size=REPS)
    indices = (REPS, 7, 7)
    x = foreground_iou((counts @ candidate.reshape(n, 49)).reshape(indices))
    y = foreground_iou((counts @ baseline.reshape(n, 49)).reshape(indices))
    iou_candidate = float(foreground_iou(candidate.sum(0)))
    iou_base = float(foreground_iou(baseline.sum(0)))
    return {
        "candidate_miou": iou_candidate,
        "reference_miou": iou_base,
        "delta": iou_candidate - iou_base,
        "ci95": np.percentile(x - y, (2.5, 97.5)).tolist(),
    }


def grade(folds: list[dict[str, Any]], overall: dict[str, Any]) -> str:
    if (
        overall["delta"] >= 0.005
        and overall["ci95"][0] > 0
        and all(f["delta"] >= 0.005 and f["ci95"][0] > 0 for f in folds)
    ):
        return "ADOPT"
    if overall["delta"] <= -0.005 and overall["ci95"][1] < 0:
        return "HARMFUL"
    return "NOISE"


def ece_paired(candidate: np.ndarray, baseline: np.ndarray, seed: int) -> dict[str, Any]:
    n = len(candidate)
    weights = np.random.default_rng(seed).multinomial(n, np.full(n, 1 / n), size=REPS)

    def ece(values: np.ndarray) -> np.ndarray:
        count = values[..., 0, :].sum(-1)
        return np.asarray(np.abs(values[..., 1, :] - values[..., 2, :]).sum(-1) / count.clip(min=1))

    left = (weights @ candidate.reshape(n, -1)).reshape(REPS, 3, -1)
    right = (weights @ baseline.reshape(n, -1)).reshape(REPS, 3, -1)
    return {
        "delta": float(ece(candidate.sum(0)) - ece(baseline.sum(0))),
        "ci95": np.percentile(ece(left) - ece(right), (2.5, 97.5)).tolist(),
    }
