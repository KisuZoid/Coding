"""Explicit, train-only human label decisions."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np


def read_overrides(path: Path | None, split: str) -> dict[int, dict[str, Any]]:
    if path is None or split != "train2017":
        return {}
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("Label overrides must be a list")
    result: dict[int, dict[str, Any]] = {}
    for row in rows:
        image_id = row["image_id"]
        if type(image_id) is not int or image_id in result:
            raise ValueError("Label overrides require unique integer image IDs")
        if row["action"] not in {"keep", "drop", "ignore_region", "replace_mask_path"}:
            raise ValueError("Unknown label override action")
        if not str(row["reviewer"]).strip():
            raise ValueError("Label overrides require a reviewer")
        date.fromisoformat(row["date"])
        if row["action"] in {"ignore_region", "replace_mask_path"}:
            if row.get("source") != "human":
                raise ValueError("Mask overrides must declare human provenance")
            row["mask_path"] = path.parent / row["replace_mask_path"]
        result[image_id] = row
    return result


def apply_override(
    masks: np.ndarray, labels: np.ndarray, decision: dict[str, Any]
) -> tuple[np.ndarray, np.ndarray]:
    action = decision["action"]
    if action not in {"ignore_region", "replace_mask_path"}:
        return masks, labels
    image_mask = np.load(decision["mask_path"], allow_pickle=False)
    max_class = 1 if action == "ignore_region" else 6
    if (
        image_mask.shape != masks.shape[1:]
        or not np.isin(image_mask, np.arange(max_class + 1)).all()
    ):
        raise ValueError("Human override mask has the wrong shape or class IDs")
    if action == "ignore_region":
        return np.concatenate((masks, image_mask.astype(np.uint8)[None])), np.append(labels, -100)
    classes = np.unique(image_mask)
    classes = classes[classes > 0].astype(np.int64)
    return (image_mask[None] == classes[:, None, None]).astype(np.uint8), classes
