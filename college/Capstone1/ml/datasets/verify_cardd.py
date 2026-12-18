"""Verify the original CarDD splits and one complete model-free training epoch."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import torch

from ml.training.cardd_dataset import TARGET_SIZE, CarddInstanceSegDataset
from ml.training.loss import class_targets
from ml.training.train import TrainingConfig, make_train_loader

# Original COCO files, independently checked against shawnmichael/CarDD revision
# d38e8074bc48895cdb9d975929a78fd6fae62d7f. Hash raw bytes, including whitespace.
ORIGINAL_SHA256 = {
    "train2017": "175052757f0c85a5fe7bf3d0f3d3b27fcfd5e2d7ed0246309f5ea1864ee9637a",
    "val2017": "25d445e2da4d86a14390d419d8147a1ace97f8f71f2e37cd2e7c6be79398a8d2",
    "test2017": "130cde81a32820cd83091e78bdbce236753c7675306da004b88bf54bad130a71",
}


def original_image_keys(root: Path, split: str) -> list[tuple[int, str]]:
    path = root / "annotations" / f"instances_{split}.json"
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ORIGINAL_SHA256[split]:
        raise ValueError(f"{path.name}: bytes differ from the original CarDD manifest")
    return [(row["id"], row["file_name"]) for row in json.loads(raw)["images"]]


def verify_held_out(
    root: Path, splits: tuple[str, ...] = ("val2017", "test2017")
) -> dict[str, int]:
    counts = {}
    for split in splits:
        expected = original_image_keys(root, split)
        dataset = CarddInstanceSegDataset(root, split)
        if dataset.image_keys() != expected:
            raise ValueError(f"{split}: dataset membership or order differs from the original list")
        counts[split] = len(expected)
    return counts


def check_batch(batch: dict[str, Any], size: int) -> torch.Tensor:
    """Validate the collated tensors before and after the trainer's class-target conversion."""
    images, masks, labels = batch["image"], batch["masks"], batch["labels"]
    n = len(batch["file_name"])
    if n == 0 or images.shape != (n, 3, size, size) or images.dtype != torch.float32:
        raise ValueError("expected float32 RGB images with shape [B, 3, H, W]")
    if batch["image_id"].shape != (n,) or batch["image_id"].dtype != torch.int64:
        raise ValueError("expected one int64 image ID per image")
    if not torch.isfinite(images).all() or images.min() < 0 or images.max() > 1:
        raise ValueError("image values must be finite and in [0, 1]")
    if labels.ndim != 2 or labels.shape[0] != n or labels.dtype != torch.int64:
        raise ValueError("expected int64 instance labels with shape [B, N]")
    if masks.shape != (n, labels.shape[1], size, size) or masks.dtype != torch.uint8:
        raise ValueError("expected uint8 instance masks with shape [B, N, H, W]")
    if (masks > 1).any():
        raise ValueError("instance masks must be binary")
    padding = labels == -1
    if ((~padding) & ((labels < 1) | (labels > 6))).any() or padding.all(dim=1).any():
        raise ValueError("expected CarDD instance labels 1 through 6 and -1 only for padding")
    if masks[padding].any() or (padding[:, :-1] & ~padding[:, 1:]).any():
        raise ValueError("padding must be trailing and have empty masks")
    targets = class_targets(masks, labels, 7)
    if targets.shape != (n, size, size) or targets.dtype != torch.int64:
        raise ValueError("expected int64 semantic targets with shape [B, H, W]")
    if targets.min() < 0 or targets.max() > 6:
        raise ValueError("semantic labels must be in [0, 6]")
    return targets


def verify_epoch(
    loader: Iterable[dict[str, Any]], expected: list[tuple[int, str]], size: int
) -> dict[str, Any]:
    remaining = set(expected)
    instances = batches = max_slots = 0
    pixels = torch.zeros(7, dtype=torch.int64)
    for batch in loader:
        targets = check_batch(batch, size)
        for key in zip(batch["image_id"].tolist(), batch["file_name"], strict=True):
            if key not in remaining:
                raise ValueError(f"duplicate or unexpected training image {key}")
            remaining.remove(key)
        pixels += torch.bincount(targets.flatten(), minlength=7)
        labels = batch["labels"]
        instances += int((labels != -1).sum())
        max_slots = max(max_slots, labels.shape[1])
        batches += 1
    if remaining:
        raise ValueError(f"epoch omitted {len(remaining)} training images")
    return {
        "batches": batches,
        "unique_images": len(expected),
        "instances": instances,
        "max_instance_slots": max_slots,
        "semantic_classes_seen": pixels.nonzero().flatten().tolist(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--training-only",
        action="store_true",
        help="verify train and validation without opening test",
    )
    parser.add_argument("--original-root", type=Path, help="original pool for curated CarDD v2")
    args = parser.parse_args()
    root = args.data_root
    held_splits = ("val2017",) if args.training_only else ("val2017", "test2017")
    held_out = verify_held_out(root, held_splits)
    expected = original_image_keys(args.original_root or root, "train2017")
    train_path = root / "annotations/instances_train2017.json"
    train_hash = hashlib.sha256(train_path.read_bytes()).hexdigest()
    if args.original_root is not None:
        manifest = json.loads((root / "manifest.json").read_bytes())
        if manifest["annotation_sha256"]["train2017"] != train_hash:
            raise ValueError("Curated training annotations differ from the manifest")
    config = TrainingConfig(
        str(root),
        seed=42,
        batch_size=4,
        num_workers=args.workers,
        augment_train=True,
        class_sampling=False,
    )
    torch.manual_seed(config.seed)
    loader = make_train_loader(root, config, sampler_weights=None)
    start = time.monotonic()
    result = verify_epoch(loader, expected, TARGET_SIZE)
    elapsed = time.monotonic() - start
    if verify_held_out(root, held_splits) != held_out:
        raise ValueError("held-out split lists changed during verification")
    print(
        json.dumps(
            {
                "dataset": "cardd_v2" if args.original_root else "CarDD-COCO",
                "seed": config.seed,
                "batch_size": config.batch_size,
                "workers": config.num_workers,
                "input_size": TARGET_SIZE,
                "augmentation": True,
                "sampling": "shuffle without replacement",
                "train2017": result,
                "epoch_seconds": round(elapsed, 2),
                "held_out_images": held_out,
                "annotation_sha256": {split: ORIGINAL_SHA256[split] for split in held_splits}
                | {"train2017": train_hash},
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
