"""Validation-only EMA and decision-rule replay, plus train-only noise candidates."""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image, ImageDraw
from torch.utils.data import DataLoader

from ml.evaluation.accuracy_study import (
    DATA,
    OUTPUT,
    batch_counts,
    load_verified,
    resized_logits,
)
from ml.evaluation.capstone1_checkpoints import CHECKPOINTS, DEFAULT
from ml.evaluation.small_damage import SmallDamageSlice, instance_areas_by_image_id
from ml.training.cardd_dataset import CarddInstanceSegDataset, collate_seg
from ml.training.loss import class_targets

BIASES = (0.0, -0.6, -0.3, 0.3, 0.6)
THRESHOLDS = (0.0, 0.5, 0.65, 0.8, 0.9)
AREAS = (0, 16, 32, 64, 128, 256)


def suppress_counts(
    prediction: np.ndarray,
    confidence: np.ndarray,
    target: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    thresholds = np.zeros((6, len(THRESHOLDS), 7), dtype=np.int32)
    areas = np.zeros((6, len(AREAS), 7), dtype=np.int32)
    for cls in range(1, 7):
        predicted = prediction == cls
        if not predicted.any():
            continue
        actual = target[predicted]
        score = confidence[predicted]
        _, components, stats, _ = cv2.connectedComponentsWithStats(predicted.astype("uint8"))
        size = stats[:, cv2.CC_STAT_AREA][components[predicted]]
        for index, cutoff in enumerate(THRESHOLDS):
            thresholds[cls - 1, index] = np.bincount(actual[score < cutoff], minlength=7)
        for index, cutoff in enumerate(AREAS):
            areas[cls - 1, index] = np.bincount(actual[size < cutoff], minlength=7)
    return thresholds, areas


@torch.inference_mode()
def ema_and_rules() -> None:
    cv2.setNumThreads(1)
    metadata = json.loads((OUTPUT / "validation.json").read_text())
    slice_ = SmallDamageSlice(metadata["cutoffs"][0])
    areas = instance_areas_by_image_id(DATA, "val2017")
    ds = CarddInstanceSegDataset(DATA, "val2017")
    models = {}
    for name in CHECKPOINTS:
        model, checkpoint = load_verified(name)
        model.load_state_dict(
            {**checkpoint["model_state"], **checkpoint["ema_state"]["shadow"]}, strict=True
        )
        models[name] = model
    plain, _ = load_verified(DEFAULT)
    data = DataLoader(ds, batch_size=2, num_workers=2, collate_fn=collate_seg)
    scores: dict[str, list[tuple[np.ndarray, ...]]] = {name: [] for name in models}
    post_data: list[np.ndarray] = []
    suppression: list[np.ndarray] = []
    cost_ms = []
    for index, batch in enumerate(data):
        x = batch["image"].cuda()
        masks, labels = batch["masks"], batch["labels"]
        truth = class_targets(masks.cuda(), labels.cuda(), 7)
        small = torch.stack(
            [
                slice_.target_classes(slice_.small_mask(m.numpy(), areas[image_id]), label.numpy())
                for m, label, image_id in zip(
                    masks, labels, batch["image_id"].tolist(), strict=True
                )
            ]
        ).cuda()
        for name, model in models.items():
            p = resized_logits(model, x, 1, False).softmax(1)
            scores[name].append(batch_counts(p, truth, small))
        logits = resized_logits(plain, x, 1, False)
        start = time.perf_counter()
        counts = []
        for bias in BIASES:
            biased = logits.clone()
            biased[:, 0] += bias
            counts.append(batch_counts(biased.softmax(1), truth, small)[0])
        post_data.append(np.stack(counts, axis=1))
        confidence, prediction = logits.softmax(1).max(1)
        for p, c, y in zip(
            prediction.cpu().numpy(), confidence.cpu().numpy(), truth.cpu().numpy(), strict=True
        ):
            thresholds, area = suppress_counts(p, c, y)
            pad = np.zeros((6, len(AREAS), 7), dtype=np.int32)
            pad[:, : len(THRESHOLDS)] = thresholds
            suppression.append(np.stack((pad, area)))
        cost_ms.append((time.perf_counter() - start) * 1000 / len(x))
        if index % 75 == 0:
            print(f"EMA/post: {min((index + 1) * 2, len(ds))}/{len(ds)}", flush=True)
    for name, values in scores.items():
        cm, sm, bins = (np.concatenate(part) for part in zip(*values, strict=True))
        np.savez_compressed(OUTPUT / f"{name}_ema.npz", cm=cm, sm=sm, bins=bins)
    np.savez_compressed(
        OUTPUT / "rules.npz",
        bias=np.concatenate(post_data),
        suppression=np.stack(suppression),
        screening_ms=np.median(cost_ms[5:]),
    )


def iou(cm: np.ndarray) -> float:
    tp = cm.diagonal()
    union = cm.sum(0) + cm.sum(1) - tp
    return float((tp / np.maximum(union, 1))[1:].mean())


@torch.inference_mode()
def label_candidates() -> None:
    """Rank annotation disagreements on train. Keep only compact preview tiles for top 40."""
    ranked = sorted(
        CHECKPOINTS,
        key=lambda name: iou(np.load(OUTPUT / f"{name}_ema.npz")["cm"].sum(0)),
        reverse=True,
    )[:2]
    models = []
    for name in ranked:
        model, checkpoint = load_verified(name)
        model.load_state_dict(
            {**checkpoint["model_state"], **checkpoint["ema_state"]["shadow"]}, strict=True
        )
        models.append(model)
    train_confusions = [torch.zeros((7, 7), dtype=torch.int64, device="cuda") for _ in models]
    ds = CarddInstanceSegDataset(DATA, "train2017")
    loader = DataLoader(ds, batch_size=2, num_workers=2, collate_fn=collate_seg)
    rows: list[tuple[str, int, int, int, float]] = []
    previews: list[tuple[float, int, str, Image.Image]] = []
    palette = np.array(
        [
            [0, 0, 0],
            [255, 100, 90],
            [255, 209, 90],
            [194, 131, 255],
            [10, 230, 208],
            [99, 141, 255],
            [100, 225, 110],
        ],
        dtype=np.uint8,
    )
    for index, batch in enumerate(loader):
        x = batch["image"].cuda()
        truth = class_targets(batch["masks"].cuda(), batch["labels"].cuda(), 7)
        p1, p2 = [resized_logits(model, x, 1, False).softmax(1) for model in models]
        c1, a = p1.max(1)
        c2, b = p2.max(1)
        for distribution, prediction in zip(train_confusions, (a, b), strict=True):
            distribution += torch.bincount(
                (truth * 7 + prediction).flatten(), minlength=49
            ).reshape(7, 7)

        confident = (c1 >= 0.9) & (c2 >= 0.9) & (a == b) & (a != truth)
        per_pixel = -0.5 * (
            p1.gather(1, truth[:, None]).squeeze(1).clamp_min(1e-7).log()
            + p2.gather(1, truth[:, None]).squeeze(1).clamp_min(1e-7).log()
        )
        for i, name in enumerate(batch["file_name"]):
            pixel_mask = confident[i]
            support = ((truth[i] != 0) | (a[i] != 0) | (b[i] != 0)).sum().item()
            if int(pixel_mask.sum()) < 64 or not support:
                continue
            score = float((per_pixel[i] * pixel_mask).sum() / support)
            if score < 0.50:
                continue
            top = False
            for cls in range(1, 7):
                suggested = int((pixel_mask & (a[i] == cls)).sum())
                supplied = int((pixel_mask & (truth[i] == cls)).sum())
                if max(suggested, supplied) < 64:
                    continue
                rows.append((name, cls, suggested, supplied, round(score, 6)))
                top = True
            if top and (len(previews) < 40 or score > min(row[0] for row in previews)):
                rgb = (x[i].cpu().permute(1, 2, 0).numpy() * 255).astype("uint8")
                actual, predicted = truth[i].cpu().numpy(), a[i].cpu().numpy()
                active = pixel_mask.cpu().numpy()
                tile = Image.new("RGB", (288, 113), "#1c2026")
                for col, overlay in enumerate((None, actual, np.where(active, predicted, 0))):
                    pixels = rgb.copy()
                    if overlay is not None:
                        match = overlay > 0
                        pixels[match] = (
                            0.35 * pixels[match] + 0.65 * palette[overlay[match]]
                        ).astype("uint8")
                    tile.paste(Image.fromarray(pixels).resize((96, 96)), (96 * col, 0))
                ImageDraw.Draw(tile).text((4, 98), f"{name}  score {score:.3f}", fill="white")
                previews.append((score, int(batch["image_id"][i]), name, tile))
                previews.sort(key=lambda entry: (-entry[0], entry[1]))
                del previews[40:]
        if index % 200 == 0:
            print(f"Train noise: {min((index + 1) * 2, len(ds))}/{len(ds)}", flush=True)
    report = Path("ml/datasets/reports/capstone2")
    with (report / "label_noise_candidates.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "file",
                "class_id",
                "predicted_disagreement_pixels",
                "annotated_disagreement_pixels",
                "weighted_disagreement_nll",
            ]
        )
        rows.sort(key=lambda row: (-row[4], row[0], row[1]))
        writer.writerows(rows)
    sheet = Image.new("RGB", (1152, 44 + 113 * ((len(previews) + 3) // 4)), "#1c2026")
    ImageDraw.Draw(sheet).text(
        (10, 12),
        "TRAIN label-review candidates | original / annotation / confident disagreement",
        fill="white",
    )
    for n, (_, _, _, tile) in enumerate(previews):
        sheet.paste(tile, ((n % 4) * 288, 44 + (n // 4) * 113))
    sheet.save(report / "label_noise_contact_sheet.jpg", quality=90)
    (OUTPUT / "noise.json").write_text(
        json.dumps(
            {
                "models": ranked,
                "weights": "saved_ema",
                "training_miou": {
                    name: iou(matrix.cpu().numpy())
                    for name, matrix in zip(ranked, train_confusions, strict=True)
                },
                "score_floor": 0.5,
                "images": len({row[0] for row in rows}),
                "class_rows": len(rows),
                "examples": [row[2] for row in previews],
            }
        ),
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["rules", "noise"])
    if parser.parse_args().stage == "rules":
        ema_and_rules()
    else:
        label_candidates()


if __name__ == "__main__":
    main()
