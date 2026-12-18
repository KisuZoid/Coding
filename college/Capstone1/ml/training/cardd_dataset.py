"""CarDD-COCO training dataset adapter for PyTorch (Phase 2).

Consumes :class:`ml.datasets.cardd_adapter.CarddAdapter` for metadata,
annotations, image loading, and mask rasterization, then applies resize and
normalization for training. Loading of image bytes stays lazy (per-sample),
and the dataset is split-scoped so train/val/test never mix.

Run inside the `ai` conda environment.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, NotRequired, TypedDict

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import Dataset

from ml.datasets.cardd_adapter import CarddAdapter, CarddImage
from ml.training.data_policy import (
    COPY_PASTE_CLASSES,
    AugmentationPolicy,
    degrade_capture,
    paste_instance,
)
from ml.training.label_overrides import apply_override, read_overrides

TARGET_SIZE = 512


class SegItem(TypedDict):
    image: torch.Tensor  # float32, 3xHxW in [0, 1]
    masks: torch.Tensor  # uint8,  NxHxW
    labels: torch.Tensor  # int64, N category ids
    image_id: int
    file_name: str
    native: NotRequired[np.ndarray]


class CarddInstanceSegDataset(Dataset[SegItem]):
    """PyTorch Dataset for CarDD-COCO instance segmentation."""

    def __init__(
        self,
        data_root: Path | str,
        split: str,
        target_size: int = TARGET_SIZE,
        allow_empty: bool = False,
        limit: int | None = None,
        seed: int = 0,
        augment: bool = False,
        augmentation_policy: AugmentationPolicy | None = None,
        copy_paste_probability: float = 0.0,
        crop_train: bool = False,
        label_overrides: Path | None = None,
        override_action: str | None = None,
        include_native: bool = False,
    ) -> None:
        self._adapter = CarddAdapter(data_root, split)
        self._target_size = target_size
        self._use_augment = augment
        self._augmentation_policy = augmentation_policy
        if not 0 <= copy_paste_probability <= 1 or (
            copy_paste_probability and split != "train2017"
        ):
            raise ValueError("Copy-paste requires the training split and probability in [0, 1]")
        self._copy_paste_probability = copy_paste_probability
        self._crop_train = crop_train and split == "train2017"
        self._include_native = include_native
        self._overrides = {
            key: row
            for key, row in read_overrides(label_overrides, split).items()
            if override_action is None or row["action"] == override_action
        }
        entries = [
            entry
            for entry in self._adapter.images()
            if self._overrides.get(entry.image_id, {}).get("action") != "drop"
        ]
        if not allow_empty:
            entries = [e for e in entries if e.annotations]
        self._entries = sorted(entries, key=lambda e: e.image_id)
        if limit is not None:
            rng = np.random.default_rng(seed)
            idx = rng.choice(len(self._entries), size=min(limit, len(self._entries)), replace=False)
            self._entries = [self._entries[int(i)] for i in idx]
            self._entries.sort(key=lambda e: e.image_id)

    def __len__(self) -> int:
        return len(self._entries)

    def image_keys(self) -> list[tuple[int, str]]:
        """Image IDs and filenames in dataset index order, without decoding pixels."""
        return [(entry.image_id, entry.file_name) for entry in self._entries]

    def _resize(self, img: np.ndarray, masks: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Resize image and masks together so correspondences are preserved."""
        if img.shape[0] == self._target_size and img.shape[1] == self._target_size:
            return img, masks
        target = (self._target_size, self._target_size)
        resized_img = cv2.resize(img, target, interpolation=cv2.INTER_LINEAR)
        resized_masks = np.zeros(
            (masks.shape[0], self._target_size, self._target_size), dtype=np.uint8
        )
        for i in range(masks.shape[0]):
            resized_masks[i] = cv2.resize(masks[i], target, interpolation=cv2.INTER_NEAREST)
        return resized_img, resized_masks

    @staticmethod
    def _augment(
        img: torch.Tensor, masks: torch.Tensor, policy: AugmentationPolicy | None = None
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """Light train-time augmentation, applied identically to image and masks.

        Random horizontal flip plus a small rotation and scale jitter (an affine
        warp shared by the image and masks so pixel correspondences are
        preserved) and a mild brightness/contrast jitter on the image only.
        Uses the global torch RNG so that seeding deterministic runs works and
        the transforms vary across epochs.
        """
        if torch.rand(1).item() < 0.5:
            img = torch.flip(img, dims=[2])
            masks = torch.flip(masks, dims=[2])

        height, width = img.shape[1:]
        angle = math.radians(8.0 * (2.0 * torch.rand(1).item() - 1.0))
        scale = 0.9 + 0.2 * torch.rand(1).item()
        tx = ty = 0.0
        if policy is not None:
            scale = policy.min_scale + (policy.max_scale - policy.min_scale) * torch.rand(()).item()
            tx, ty = ((torch.rand(2) * 2 - 1) * policy.max_translation).tolist()
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        theta = torch.tensor(
            [[cos_a * scale, -sin_a * scale, tx], [sin_a * scale, cos_a * scale, ty]],
            dtype=torch.float32,
        ).unsqueeze(0)
        grid = F.affine_grid(theta, [1, img.shape[0], height, width], align_corners=False)
        img = F.grid_sample(
            img.unsqueeze(0).float(),
            grid,
            mode="bilinear",
            padding_mode="border",
            align_corners=False,
        ).squeeze(0)
        masks = (
            F.grid_sample(
                masks.unsqueeze(0).float(),
                grid,
                mode="nearest",
                padding_mode="zeros",
                align_corners=False,
            )
            .squeeze(0)
            .round()
            .clamp(0.0, 1.0)
            .to(torch.uint8)
        )

        contrast = 1.0 + (policy.contrast_span if policy else 0.1) * (torch.rand(1).item() - 0.5)
        brightness = (policy.brightness_span if policy else 0.05) * (torch.rand(1).item() - 0.5)
        img = torch.clamp(img * contrast + brightness, 0.0, 1.0)
        return (degrade_capture(img, policy) if policy else img), masks

    def _read_item(self, index: int) -> SegItem:
        entry: CarddImage = self._entries[index]
        img = self._adapter.load_image(entry)
        masks = self._adapter.rasterize(entry)
        labels = np.array([a.category_id for a in entry.annotations], dtype=np.int64)

        if entry.image_id in self._overrides:
            masks, labels = apply_override(masks, labels, self._overrides[entry.image_id])
        if self._crop_train:
            height, width = img.shape[:2]
            jitter = 0.8 + 0.4 * torch.rand(()).item()
            side = min(height, width, round(self._target_size * jitter))
            top = int(torch.randint(height - side + 1, ()).item())
            left = int(torch.randint(width - side + 1, ()).item())
            img = img[top : top + side, left : left + side]
            masks = masks[:, top : top + side, left : left + side]
        native = img
        img, masks = self._resize(img, masks)
        img_normalized = img.astype(np.float32) / 255.0
        img_t = torch.from_numpy(np.transpose(img_normalized, (2, 0, 1))).contiguous()
        masks_t = torch.from_numpy(masks).to(torch.uint8)
        labels_t = torch.from_numpy(labels).to(torch.int64)

        item: SegItem = {
            "image": img_t,
            "masks": masks_t,
            "labels": labels_t,
            "image_id": entry.image_id,
            "file_name": entry.file_name,
        }
        if self._include_native:
            item["native"] = native
        return item

    def __getitem__(self, index: int) -> SegItem:
        item = self._read_item(index)
        if (
            len(self) > 1
            and self._copy_paste_probability
            and torch.rand(()).item() < self._copy_paste_probability
        ):
            donor_index = int(torch.randint(len(self) - 1, ()).item())
            donor = self._read_item(donor_index + (donor_index >= index))
            choices = [
                (i, cls)
                for i, cls in enumerate(donor["labels"].tolist())
                if cls in COPY_PASTE_CLASSES
            ]
            if choices:
                slot, label = choices[int(torch.randint(len(choices), ()).item())]
                item["image"], item["masks"], item["labels"] = paste_instance(
                    item["image"],
                    item["masks"],
                    item["labels"],
                    donor["image"],
                    donor["masks"][slot],
                    label,
                )
        if self._use_augment:
            item["image"], item["masks"] = self._augment(
                item["image"],
                item["masks"],
                self._augmentation_policy,
            )
        return item

    def category_ids(self) -> list[int]:
        """Return the sorted category ids present in this split."""
        return self._adapter.category_ids()


def collate_seg(batch: list[SegItem]) -> dict[str, Any]:
    """Stack a batch, padding instance masks/labels to the batch's max instance count.

    Images share one target resolution; instance counts vary per image. We pad
    with empty masks and label -1 so the batch is rectangular, mirroring common
    instance-segmentation collation.
    """
    images = torch.stack([item["image"] for item in batch])
    max_instances = max(item["masks"].shape[0] for item in batch)
    img_h, img_w = images.shape[2:]
    masks_padded = torch.zeros((len(batch), max_instances, img_h, img_w), dtype=torch.uint8)
    labels_padded = torch.full((len(batch), max_instances), fill_value=-1, dtype=torch.long)
    for i, item in enumerate(batch):
        n = item["masks"].shape[0]
        masks_padded[i, :n] = item["masks"]
        labels_padded[i, :n] = item["labels"]
    return {
        "image": images,
        "native": [item.get("native") for item in batch],
        "masks": masks_padded,
        "labels": labels_padded,
        "image_id": torch.tensor([item["image_id"] for item in batch]),
        "file_name": [item["file_name"] for item in batch],
    }
