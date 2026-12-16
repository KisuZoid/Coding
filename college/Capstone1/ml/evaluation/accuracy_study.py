"""Capstone2 local train/validation audit of the five hash-pinned Capstone1 checkpoints."""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import torch
from torch import Tensor, nn
from torch.nn import functional as F
from torch.utils.data import DataLoader

from ml.evaluation.capstone1_checkpoints import CHECKPOINTS, DEFAULT, ENSEMBLES, verify_checkpoint
from ml.evaluation.evaluate_run import forward_main_logits
from ml.evaluation.small_damage import SmallDamageSlice, area_quantile, instance_areas_by_image_id
from ml.training.cardd_dataset import CarddInstanceSegDataset, collate_seg
from ml.training.loss import class_targets
from ml.training.train import build_model

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "ml/experiments"
DATA = ROOT / "datasets/CarDD_COCO"
OUTPUT = RUNS / "analysis_c2_accuracy"


def load_verified(label: str) -> tuple[nn.Module, dict[str, Any]]:
    path = RUNS / label / "best_checkpoint.pt"
    verify_checkpoint(path, label)
    ckpt = torch.load(path, weights_only=True, map_location="cpu", mmap=True)
    arch = ckpt["model_arch"]
    if arch not in {"resnet34_unet", "hybrid_segmentation"}:
        raise ValueError(f"Unexpected architecture tag: {arch}")
    model = build_model(arch, 7, int(ckpt["base"]), False, None)
    model.load_state_dict(ckpt["model_state"], strict=True)
    return model.cuda().eval(), ckpt


def resized_logits(model: nn.Module, x: Tensor, scale: float, flip: bool) -> Tensor:
    if flip:
        x = x.flip((-1,))
    if scale != 1:
        n = round(x.shape[-1] * scale)
        x = F.interpolate(x, (n, n), mode="bilinear", align_corners=False)
    with torch.autocast("cuda", dtype=torch.float16):
        logits = forward_main_logits(model, x)
    logits = logits.float()
    if scale != 1:
        logits = F.interpolate(logits, (512, 512), mode="bilinear", align_corners=False)
    return logits.flip((-1,)) if flip else logits


def confusion(pred: Tensor, truth: Tensor) -> Tensor:
    return torch.bincount((truth * 7 + pred).flatten(), minlength=49).reshape(7, 7)


def batch_counts(prob: Tensor, truth: Tensor, small: Tensor) -> tuple[np.ndarray, ...]:
    confidence, prediction = prob.max(dim=1)
    metrics, small_metrics, calibration = [], [], []
    for p, y, s, c in zip(prediction, truth, small, confidence, strict=True):
        metrics.append(confusion(p, y))
        small_metrics.append(confusion(p, s))
        keep = p > 0
        bins = (c[keep] * 15).long().clamp(max=14)
        calibration.append(
            torch.stack(
                (
                    torch.bincount(bins, minlength=15),
                    torch.bincount(bins, weights=c[keep], minlength=15),
                    torch.bincount(bins, weights=(p[keep] == y[keep]).float(), minlength=15),
                )
            )
        )
    return tuple(
        torch.stack(values).cpu().numpy() for values in (metrics, small_metrics, calibration)
    )


def update_errors(
    errors: dict[str, Any],
    pred: np.ndarray,
    truth: np.ndarray,
    masks: np.ndarray,
    labels: np.ndarray,
    filename: str,
    cutoffs: tuple[float, float],
) -> None:
    def add(key: str, count: int = 1) -> None:
        if count:
            entry = errors.setdefault(key, [0, []])
            entry[0] += int(count)
            if filename not in entry[1] and len(entry[1]) < 12:
                entry[1].append(filename)

    for cls in range(1, 7):
        gt, found = truth == cls, pred == cls
        band = (
            cv2.morphologyEx(gt.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((7, 7), "uint8")) > 0
        )
        mismatch = gt ^ found
        add(f"{cls}/error_pixels", mismatch.sum())
        add(f"{cls}/trimap_pixels", (band & mismatch).sum())
        add(f"{cls}/class_confusion_pixels", (gt & (pred != cls) & (pred != 0)).sum())
        n, components, _, _ = cv2.connectedComponentsWithStats(found.astype("uint8"))
        for component in range(1, n):
            region = components == component
            if not np.any(gt & region) and not np.any(truth[region] > 0):
                add(f"{cls}/hallucinated")
    for raw_mask, label in zip(masks, labels, strict=True):
        if label < 1:
            continue
        mask = raw_mask.astype(bool)
        area = int(mask.sum())
        if not area:
            continue
        bucket = "small" if area < cutoffs[0] else "medium" if area < cutoffs[1] else "large"
        matched = (pred == label) & mask
        add(f"{label}/{bucket}_instances")
        add(f"{label}/{bucket}_missed_pixels", area - int(matched.sum()))
        add(f"{label}/{bucket}_pixels", area)
        if not matched.any():
            add(f"{label}/missed")
        elif bucket == "large":
            if matched.sum() / area < 0.8:
                add(f"{label}/large_under")
            _, components = cv2.connectedComponents((pred == label).astype("uint8"))
            ids = components[matched]
            component = int(np.bincount(ids).argmax())
            # Compare excess to the class union so a neighbour is not counted as overfill.
            if ((components == component) & (truth != label)).sum() > 0.2 * area:
                add(f"{label}/large_over")


@torch.inference_mode()
def validation() -> None:
    torch.backends.cudnn.benchmark = False
    cv2.setNumThreads(1)
    train_area = instance_areas_by_image_id(DATA, "train2017")
    cutoffs = (area_quantile(0.25, train_area), area_quantile(0.75, train_area))
    slice_ = SmallDamageSlice(cutoffs[0])
    val_area = instance_areas_by_image_id(DATA, "val2017")
    models = {}
    legacy = {}
    params = {}
    for label in CHECKPOINTS:
        model, ckpt = load_verified(label)
        models[label] = model
        params[label] = sum(p.numel() for p in model.parameters())
        shadow = ckpt.get("ema_state", {}).get("shadow", {})
        diff = sum(
            not torch.equal(value, ckpt["model_state"][key]) for key, value in shadow.items()
        )
        legacy[label] = {"shadow_tensors": len(shadow), "different": diff}
        if label == DEFAULT and diff:
            ema, _ = load_verified(label)
            ema.load_state_dict({**ckpt["model_state"], **shadow}, strict=True)
            models["hybrid42_saved_ema"] = ema
    print("Loaded verified checkpoints", legacy, flush=True)
    ds = CarddInstanceSegDataset(DATA, "val2017")
    loader = DataLoader(ds, batch_size=2, num_workers=2, collate_fn=collate_seg)
    slots: dict[str, list[tuple[np.ndarray, ...]]] = defaultdict(list)
    costs: dict[str, list[float]] = defaultdict(list)
    errors: dict[str, Any] = {}
    for batch_idx, batch in enumerate(loader):
        images = batch["image"].cuda()
        masks, labels = batch["masks"], batch["labels"]
        truth = class_targets(masks.cuda(), labels.cuda(), 7)
        small = torch.stack(
            [
                slice_.target_classes(
                    slice_.small_mask(m.numpy(), val_area[image_id]),
                    label.numpy(),
                )
                for m, label, image_id in zip(
                    masks, labels, batch["image_id"].tolist(), strict=True
                )
            ]
        ).cuda()
        plain = {}
        for name, model in models.items():
            start = time.perf_counter()
            logits = resized_logits(model, images, 1, False)
            prob = logits.softmax(1)
            torch.cuda.synchronize()
            costs[name].append((time.perf_counter() - start) * 1000 / len(images))
            plain[name] = prob
            slots[name].append(batch_counts(prob, truth, small))
            if name == DEFAULT:
                prediction = prob.argmax(1).cpu().numpy()
                for p, y, m, lab, filename in zip(
                    prediction,
                    truth.cpu().numpy(),
                    masks.numpy(),
                    labels.numpy(),
                    batch["file_name"],
                    strict=True,
                ):
                    update_errors(errors, p, y, m, lab, filename, cutoffs)
            if name not in CHECKPOINTS:
                continue
            start = time.perf_counter()
            flip = (logits + resized_logits(model, images, 1, True)) * 0.5
            flip_prob = flip.softmax(1)
            torch.cuda.synchronize()
            extra = (time.perf_counter() - start) * 1000 / len(images)
            costs[f"{name}/flip"].append(costs[name][-1] + extra)
            slots[f"{name}/flip"].append(batch_counts(flip_prob, truth, small))
            start = time.perf_counter()
            multi = 2 * flip
            for scale in (0.75, 1.25):
                multi = multi + resized_logits(model, images, scale, False)
                multi = multi + resized_logits(model, images, scale, True)
            multi_prob = (multi / 6).softmax(1)
            torch.cuda.synchronize()
            costs[f"{name}/multi"].append(
                costs[f"{name}/flip"][-1] + (time.perf_counter() - start) * 1000 / len(images)
            )
            slots[f"{name}/multi"].append(batch_counts(multi_prob, truth, small))
        for name, members in ENSEMBLES.items():
            start = time.perf_counter()
            prob = torch.stack([plain[member] for member in members]).mean(0)
            torch.cuda.synchronize()
            costs[name].append(
                sum(costs[member][-1] for member in members)
                + (time.perf_counter() - start) * 1000 / len(images)
            )
            slots[name].append(batch_counts(prob, truth, small))
        if batch_idx % 50 == 0:
            print(f"val: {min((batch_idx + 1) * 2, len(ds))}/{len(ds)}", flush=True)
    for name, results in slots.items():
        cm, sm, bins = (np.concatenate(part) for part in zip(*results, strict=True))
        np.savez_compressed(OUTPUT / (name.replace("/", "_") + ".npz"), cm=cm, sm=sm, bins=bins)
    info = {
        "images": ds.image_keys(),
        "cutoffs": cutoffs,
        "legacy": legacy,
        "parameters": params,
        "ms": {key: float(np.median(value[5:])) for key, value in costs.items()},
        "errors": errors,
        "peak_allocated_mb": torch.cuda.max_memory_allocated() / 1e6,
    }
    (OUTPUT / "validation.json").write_text(json.dumps(info), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["validation"])
    parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    validation()


if __name__ == "__main__":
    main()
