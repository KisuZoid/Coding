"""Bounded GPU and CPU sanity probes for the CarDD training pipeline."""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter

import numpy as np
import torch
from torch import nn

from ml.datasets.cardd_adapter import CarddAdapter
from ml.evaluation.accuracy_study import DATA, OUTPUT, RUNS
from ml.evaluation.capstone1_checkpoints import CHECKPOINTS
from ml.evaluation.small_damage import area_quantile, instance_areas_by_image_id
from ml.training.cardd_dataset import CarddInstanceSegDataset, collate_seg
from ml.training.class_stats import get_train_class_stats
from ml.training.loss import ClassWeights, class_targets, dice_focal_loss, loss_terms
from ml.training.train import (
    TrainingConfig,
    WarmupCosineLR,
    _freeze_encoder_bn,
    build_model,
    build_optimizer,
    forward_outputs,
)

ARCHES = ("baseline", "hybrid", "segformer_b1")


def create_model(arch: str, pretrained: bool) -> nn.Module:
    path = "weights/mit-b1" if arch == "segformer_b1" else "weights/resnet34-b627a593.pth"
    return build_model(arch, 7, 0, pretrained, path if pretrained else None)


def cpu_audit() -> None:
    stats = get_train_class_stats(DATA)
    adapter = CarddAdapter(DATA, "train2017")
    by_id = {img.image_id: img for img in adapter.images()}
    counts = Counter(a.category_id for img in by_id.values() for a in img.annotations)
    classes = [
        set(a.category_id for a in by_id[image_id].annotations) for image_id in stats.image_ids
    ]
    sampler = torch.utils.data.WeightedRandomSampler(
        stats.sampling_weights, 200_000, generator=torch.Generator().manual_seed(42)
    )
    draws = np.bincount(list(sampler), minlength=len(classes))
    exposure = {}
    for cls in range(1, 7):
        selected = np.array([cls in group for group in classes])
        uniform = float(selected.mean())
        weighted = float(draws[selected].sum() / 200_000)
        exposure[cls] = [
            counts[cls],
            uniform,
            weighted,
            weighted / uniform,
            stats.foreground_weights[cls],
            weighted / uniform * stats.foreground_weights[cls],
        ]
    historical = {}
    for name in CHECKPOINTS:
        record = json.loads((RUNS / name / "run_record.json").read_text())
        config = record["config"]
        arch = config["model_arch"]
        model = create_model(arch, False)
        recipe = TrainingConfig(
            str(DATA),
            model_arch=arch,
            epochs=config["epochs"],
            warmup_epochs=config["warmup_epochs"],
            lr_backbone=config["lr_backbone"],
            lr_head=config["lr_head"],
            min_lr=config["min_lr"],
        )
        optimizer = build_optimizer(model, recipe)
        schedule = WarmupCosineLR(optimizer, recipe.warmup_epochs, recipe.epochs, recipe.min_lr)
        encoder = {id(p) for p in model.encoder.parameters()}
        assert {id(p) for p in optimizer.param_groups[0]["params"]} == encoder
        other = {id(p) for p in optimizer.param_groups[1]["params"]}
        assert encoder.isdisjoint(other)
        assert encoder | other == {id(p) for p in model.parameters()}
        if hasattr(model, "transformer"):
            assert {id(p) for p in model.transformer.parameters()} <= other
        rates = []
        for epoch in (0, recipe.warmup_epochs - 1, recipe.warmup_epochs, 30):
            schedule.step(epoch)
            lr = schedule.get_last_lr()
            assert lr == schedule.epoch_lrs(epoch)
            rates.append([epoch, *lr])
        assert math.isclose(rates[1][1] / rates[1][2], recipe.encoder_to_head_lr_ratio)
        history = [e for e in record.get("epochs_detail", []) if e.get("train")]
        historical[name] = {
            "epochs_present": len(history),
            "best_epoch": record["best_epoch"],
            "score": record["best_val_foreground_miou"],
            "lr": rates,
            "curve": [
                [e["epoch"], e["train"]["total_loss"], e["val"]["foreground_miou"]] for e in history
            ],
        }
    mask = torch.zeros(1, 1, 8, 8, dtype=torch.uint8)
    mask[:, :, 1:5, 1:5] = 1
    labels = torch.tensor([[1]])
    hw = torch.zeros(1, 7, 8, 8)
    target = torch.nn.functional.one_hot(class_targets(mask, labels, 7), 7).permute(0, 3, 1, 2)
    weights = ClassWeights(stats.foreground_weights, stats.background_weight)
    dice, focal = loss_terms(hw, target, weights.as_tensor(7, torch.device("cpu")))
    loss, levels = dice_focal_loss(
        hw, hw[:, :, ::2, ::2], hw[:, :, ::4, ::4], mask, labels, 7, weights
    )
    areas = instance_areas_by_image_id(DATA, "train2017")
    pixels_sampled = np.zeros(7)
    for image_id, frequency in zip(stats.image_ids, draws, strict=True):
        image = by_id[image_id]
        for annotation, area in zip(image.annotations, areas[image_id], strict=True):
            pixels_sampled[annotation.category_id] += frequency * area
    coeff = np.array([stats.foreground_weights[i] for i in range(1, 7)])
    uniform_pixels = np.array([stats.class_pixel_counts[i] for i in range(1, 7)])
    weighted_pixels = pixels_sampled[1:] * coeff
    pixel_exposure = [
        (uniform_pixels / uniform_pixels.sum()).tolist(),
        (pixels_sampled[1:] / pixels_sampled.sum()).tolist(),
        (weighted_pixels / weighted_pixels.sum()).tolist(),
    ]
    (OUTPUT / "cpu_audit.json").write_text(
        json.dumps(
            {
                "exposure": exposure,
                "legacy": historical,
                "threshold": area_quantile(0.25, areas),
                "known_loss": {
                    "dice": dice.item(),
                    "focal": focal.item(),
                    "combined": loss.item(),
                    **levels,
                },
                "class_pixels": stats.class_pixel_counts,
                "fg_instance_pixel_share_uniform_sampler_weighted_focal": pixel_exposure,
            }
        ),
        encoding="utf-8",
    )


def resolution(arch: str, batch: int) -> dict[str, object]:
    model = create_model(arch, False).cuda().train()
    encoder = model.encoder
    bn = [layer for layer in encoder.modules() if isinstance(layer, nn.BatchNorm2d)]

    def running_means() -> list[torch.Tensor]:
        return [mean.clone() for layer in bn if (mean := layer.running_mean) is not None]

    before = running_means()
    torch.cuda.reset_peak_memory_stats()
    try:
        images = torch.rand(batch, 3, 640, 640, device="cuda")
        with torch.autocast("cuda", dtype=torch.float16):
            logits, aux1, aux2 = forward_outputs(model, images)
            heads = [
                head.float().square().mean() for head in (logits, aux1, aux2) if head is not None
            ]
            loss = torch.stack(heads).mean()
        torch.autograd.backward(loss)
        assert logits.shape == (batch, 7, 640, 640)
        updated = sum(
            not torch.equal(old, current)
            for old, current in zip(before, running_means(), strict=True)
        )
        _freeze_encoder_bn(model)
        snapshot = running_means()
        with torch.no_grad(), torch.autocast("cuda", dtype=torch.float16):
            model(images)
        assert all(
            torch.equal(old, current)
            for old, current in zip(snapshot, running_means(), strict=True)
        )
        result = {
            "oom": False,
            "encoder_bn": len(bn),
            "bn_updated": updated,
            "frozen_unchanged": True,
        }
    except torch.cuda.OutOfMemoryError:
        result = {"oom": True}
    return {
        **result,
        "allocated_mb": torch.cuda.max_memory_allocated() / 1e6,
        "reserved_mb": torch.cuda.max_memory_reserved() / 1e6,
    }


def overfit(arch: str, steps: int) -> dict[str, object]:
    torch.manual_seed(42)
    dataset = CarddInstanceSegDataset(DATA, "train2017", target_size=128)
    metadata = CarddAdapter(DATA, "train2017").images()
    selected = []
    covered: set[int] = set()
    for index in np.random.default_rng(42).permutation(len(dataset)):
        classes = {ann.category_id for ann in metadata[index].annotations}
        if len(covered) == 6 or classes - covered:
            selected.append(int(index))
            covered |= classes
        if len(selected) == 8:
            break
    assert len(covered) == 6
    batch = collate_seg([dataset[i] for i in selected])
    x, masks, labels = (batch[k].cuda() for k in ("image", "masks", "labels"))
    truth = class_targets(masks, labels, 7)
    model = create_model(arch, True).cuda().train()
    _freeze_encoder_bn(model)
    weights = ClassWeights(foreground={i: 1.0 for i in range(1, 7)})
    config = TrainingConfig(str(DATA), model_arch=arch, lr_backbone=0.0002, lr_head=0.0006)
    optimizer = build_optimizer(model, config)
    scaler = torch.amp.GradScaler("cuda")  # type: ignore[attr-defined]
    points = []
    early = []
    torch.cuda.reset_peak_memory_stats()
    for step in range(steps):
        for group, lr in zip(
            optimizer.param_groups, (config.lr_backbone, config.lr_head), strict=True
        ):
            group["lr"] = lr * min(1.0, (step + 1) / 20)
        optimizer.zero_grad(set_to_none=True)
        with torch.autocast("cuda", dtype=torch.float16):
            main, aux1, aux2 = forward_outputs(model, x)
            loss, _ = dice_focal_loss(main, aux1, aux2, masks, labels, 7, weights)
        torch.autograd.backward(scaler.scale(loss))
        scaler.step(optimizer)
        scaler.update()
        value = float(loss.detach())
        if not math.isfinite(value):
            raise ValueError(f"Non-finite loss at step {step} for {arch}")
        if step < 5:
            early.append(value)
        if step % 25 == 0 or step + 1 == steps:
            points.append([float(step + 1), value])
        if step >= 25 and value < 0.05:
            points.append([float(step + 1), value])
            break
    model.eval()
    with torch.no_grad(), torch.autocast("cuda", dtype=torch.float16):
        main, aux1, aux2 = forward_outputs(model, x)
        final_loss, _ = dice_focal_loss(main, aux1, aux2, masks, labels, 7, weights)
    prediction = main.argmax(1)
    positive = truth > 0
    return {
        "initial_loss": statistics.mean(early),
        "last_training_loss": value,
        "eval_loss": float(final_loss),
        "steps": step + 1,
        "curve": points,
        "foreground_pixel_accuracy": float(
            (prediction[positive] == truth[positive]).float().mean()
        ),
        "peak_mb": torch.cuda.max_memory_allocated() / 1e6,
        "image_ids": batch["image_id"].tolist(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", choices=["cpu", "resolution", "overfit"])
    parser.add_argument("--arch", choices=ARCHES, default="hybrid")
    parser.add_argument("--batch", type=int, choices=[1, 2, 4], default=1)
    parser.add_argument("--steps", type=int, choices=[240, 360], default=360)
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if args.probe == "cpu":
        cpu_audit()
    else:
        result = (
            resolution(args.arch, args.batch)
            if args.probe == "resolution"
            else overfit(args.arch, args.steps)
        )
        path = OUTPUT / f"{args.probe}_{args.arch}_{args.batch}.json"
        path.write_text(json.dumps(result), encoding="utf-8")
        print(args.probe, args.arch, args.batch, {k: v for k, v in result.items() if k != "curve"})


if __name__ == "__main__":
    main()
