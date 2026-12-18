"""Research training entrypoint for the baseline-vs-hybrid ablation (spec v3).

Supports the controlled comparison required by
``docs/architecture/cnn-transformer-segmentation.md``:

    --model baseline  -> ResNet34UNet   (pretrained ResNet34 + shared decoder)
    --model hybrid    -> HybridSegmentation (ResNet34 + bottleneck Transformer
                                             + additive fusion + same decoder)

    --model segformer  -> SegFormer-B1 (ImageNet MiT + MLP decoder)

All three architectures use the same training pipeline:

    dataset -> dataloader -> Dice+Focal loss -> AdamW (2 LR groups)
    -> 5-epoch warmup + cosine decay -> EMA -> validation -> checkpoint

Training protocol (locked in the spec, Sections 8-16):

- effective batch size 4 (physical batch x gradient accumulation)
- mixed precision + GradScaler, gradient accumulation
- encoder BN running statistics frozen for small physical batches
- EMA weights used for validation, checkpoint selection and the saved artefact
- class-aware sampling on the training split only
- best-checkpoint selection on validation foreground mIoU
- early stopping after 10 epochs without validation mIoU improvement
- run record + experiment registry for reproducibility

Legacy runnable models ``cardd_unet`` / ``cardd_hybrid`` remain selectable
(their forward returns a single logit tensor; the shared pipeline treats them
as main-only outputs).

Run inside the `ai` conda environment:

    python ml/training/train.py \\
        --data-root datasets/CarDD_COCO \\
        --model baseline --label baseline_r34

    python ml/training/train.py \\
        --data-root datasets/CarDD_COCO \\
        --model hybrid --label hybrid_ct
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import subprocess
import sys
import time
from collections.abc import Iterator, Sized
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, cast

import torch
from torch import nn

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.datasets.dataset_paths import (  # noqa: E402
    dataset_manifest_hash,
    dataset_version,
    resolve_data_root,
)
from ml.evaluation.evaluate_run import evaluate_split, predict_logits  # noqa: E402
from ml.evaluation.metrics import (  # noqa: E402
    confusion_matrix,
    mean_dice,
    mean_iou,
    per_class_dice,
    per_class_iou,
)
from ml.evaluation.small_damage import (  # noqa: E402
    SizeMetrics,
    SmallDamageSlice,
    area_quantile,
    instance_areas_by_image_id,
)
from ml.models.cardd_hybrid import CarddHybrid  # noqa: E402
from ml.models.cardd_unet import CarddUNet  # noqa: E402
from ml.models.hybrid_segmentation import HybridSegmentation  # noqa: E402
from ml.models.resnet34_unet import ResNet34UNet  # noqa: E402
from ml.models.segformer import MIT_B1_WEIGHTS, SEGFORMER_ARCH, SegFormerB1  # noqa: E402
from ml.training.cardd_dataset import (  # noqa: E402
    TARGET_SIZE,
    CarddInstanceSegDataset,
    collate_seg,
)
from ml.training.class_stats import get_train_class_stats  # noqa: E402
from ml.training.data_policy import (  # noqa: E402
    COPY_PASTE_CLASSES,
    IMPROVED_AUGMENTATION,
    SMALL_DAMAGE_SAMPLING_BONUS,
)
from ml.training.ema import EMA  # noqa: E402
from ml.training.loss import (  # noqa: E402
    DEEP_SUPERVISION_WEIGHTS,
    DICE_SMOOTH,
    FOCAL_GAMMA,
    ClassWeights,
    aggregate_targets,
    dice_focal_loss,
)

LEGACY_ARCHES = {"cardd_unet", "CarddUNet", "cardd_hybrid", "CarddHybrid"}


@dataclass
class TrainingConfig:
    """Reproducible experiment settings (recorded verbatim per run)."""

    data_root: str
    dataset: str | None = None
    split: str = "train2017"
    model_arch: str = "hybrid_segmentation"
    epochs: int = 60
    batch_size: int = 2
    grad_accum: int = 2
    base: int = 0
    lr_backbone: float = 1e-4
    lr_head: float = 3e-4
    encoder_to_head_lr_ratio: float = field(init=False)
    weight_decay: float = 1e-4
    warmup_epochs: int = 5
    min_lr: float = 1e-6
    patience: int = 10
    ema_decay: float = 0.999
    train_limit: int | None = None
    val_limit: int | None = None
    augment_train: bool = True
    class_sampling: bool = True
    pretrained: bool = True
    pretrained_path: str | None = None
    freeze_encoder_bn: bool = True
    checkpoint_every: int = 5
    seed: int = 0
    num_workers: int = 0
    experiment_label: str = "research"
    resume: Path | None = None
    train_size: int = TARGET_SIZE
    dice_weight: float = 0.5
    strong_augmentation: bool = False
    small_damage_sampling: bool = False
    uniform_class_weights: bool = False
    deep_supervision: bool = True
    use_ema: bool = True
    flip_tta: bool = False
    imagenet_normalize: bool = False
    copy_paste_probability: float = 0.0
    extra_loss: str | None = None
    extra_loss_weight: float = 0.1
    crop_train: bool = False
    sampling_exponent: float = 1.0
    class_weight_cap: float | None = None
    tversky_alpha: float = 0.3
    tversky_beta: float = 0.7
    tversky_gamma: float = 1.33
    label_overrides: str | None = None
    override_action: str | None = None
    skip_nonfinite: bool = False
    nonfinite_consecutive_limit: int = 5
    nonfinite_fraction: float = 0.005
    sweep_id: str | None = None
    sweep_trial: str | None = None

    def __post_init__(self) -> None:
        if self.lr_head <= 0 or self.lr_backbone <= 0:
            raise ValueError("Learning rates must be positive")
        self.encoder_to_head_lr_ratio = self.lr_backbone / self.lr_head
        if (
            self.extra_loss not in {None, "boundary", "lovasz", "tversky", "focal_tversky"}
            or not 0 <= self.extra_loss_weight <= 1
        ):
            raise ValueError("Choose one supported additional loss with weight in [0, 1]")
        if not math.isfinite(self.sampling_exponent) or self.sampling_exponent < 0:
            raise ValueError("Sampling exponent must be nonnegative and finite")
        if self.class_weight_cap is not None and not 0 < self.class_weight_cap < math.inf:
            raise ValueError("Class-weight cap must be positive and finite")
        if (
            not 0 < self.tversky_alpha <= 1
            or not 0 < self.tversky_beta <= 1
            or not 0 < self.tversky_gamma < math.inf
        ):
            raise ValueError("Tversky alpha and beta must lie in (0,1] and gamma must be positive")
        if self.nonfinite_consecutive_limit < 1 or not 0 < self.nonfinite_fraction <= 1:
            raise ValueError("Invalid non-finite budget")
        if not 0 <= self.copy_paste_probability <= 1:
            raise ValueError("Copy-paste probability must be in [0, 1]")
        if not 0.0 <= self.dice_weight <= 1.0:
            raise ValueError("dice_weight must be a finite fraction between 0 and 1")
        if self.train_size < 32 or self.train_size % 32:
            raise ValueError("train_size must be a positive multiple of 32")
        if self.strong_augmentation and not self.augment_train:
            raise ValueError("Strong augmentation requires training augmentation")
        if self.small_damage_sampling and not self.class_sampling:
            raise ValueError("Small-damage sampling requires sampling to be enabled")


class WarmupCosineLR:
    """Linear warmup followed by cosine decay to a minimum LR (spec 11).

    Applied once per epoch; ``step(epoch)`` writes the exact LR into each
    parameter group so the backbone and head groups decay to their own floors.
    """

    def __init__(
        self, optimizer: torch.optim.Optimizer, warmup_epochs: int, total_epochs: int, min_lr: float
    ) -> None:
        self.optimizer = optimizer
        self.warmup_epochs = max(0, warmup_epochs)
        self.total_epochs = max(self.warmup_epochs + 1, total_epochs)
        self.min_lr = max(0.0, min_lr)
        self._peak_lrs = [float(group["lr"]) for group in optimizer.param_groups]

    def epoch_lrs(self, epoch: int) -> list[float]:
        if epoch < self.warmup_epochs:
            factor = (epoch + 1) / self.warmup_epochs
            return [peak * factor for peak in self._peak_lrs]
        fraction = (epoch - self.warmup_epochs) / max(1, self.total_epochs - self.warmup_epochs)
        cosine = 0.5 * (1.0 + math.cos(math.pi * min(1.0, fraction)))
        return [self.min_lr + (peak - self.min_lr) * cosine for peak in self._peak_lrs]

    def step(self, epoch: int) -> None:
        for group, lr in zip(self.optimizer.param_groups, self.epoch_lrs(epoch), strict=True):
            group["lr"] = lr

    def get_last_lr(self) -> list[float]:
        return [float(group["lr"]) for group in self.optimizer.param_groups]


def build_model(
    arch: str,
    num_classes: int,
    base: int,
    pretrained: bool,
    pretrained_path: str | None,
) -> nn.Module:
    arch_l = arch.lower()
    if arch_l in {"resnet34_unet", "baseline"}:
        return ResNet34UNet(
            num_classes=num_classes, pretrained=pretrained, weights_path=pretrained_path
        )
    if arch_l in {"hybrid_segmentation", "hybrid"}:
        return HybridSegmentation(
            num_classes=num_classes, pretrained=pretrained, weights_path=pretrained_path
        )
    if arch_l in {"segformer", SEGFORMER_ARCH}:
        weights = Path(pretrained_path) if pretrained_path else MIT_B1_WEIGHTS
        return SegFormerB1(num_classes, weights_path=weights if pretrained else None)
    if arch_l == "cardd_unet":
        return CarddUNet(num_classes=num_classes, base=base)
    if arch_l == "cardd_hybrid":
        return CarddHybrid(num_classes=num_classes, base=base)
    raise ValueError(f"unknown model_arch: {arch}")


def git_revision() -> str:
    bundle_revision = _REPO_ROOT / "SOURCE_REVISION"
    if bundle_revision.is_file():
        return bundle_revision.read_text(encoding="utf-8").strip()
    try:
        return (
            subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True)
            .strip()
            .splitlines()[0]
        )
    except subprocess.CalledProcessError:
        return "unknown"


def seed_all(seed: int) -> None:
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def build_optimizer(model: nn.Module, config: TrainingConfig) -> torch.optim.Optimizer:
    encoder = getattr(model, "encoder", None)
    backbone_params = list(encoder.parameters()) if isinstance(encoder, nn.Module) else []
    backbone_ids = {id(param) for param in backbone_params}
    other_params = [param for param in model.parameters() if id(param) not in backbone_ids]
    groups: list[dict[str, Any]] = []
    if backbone_params:
        groups.append(
            {
                "params": backbone_params,
                "lr": config.lr_backbone,
                "weight_decay": config.weight_decay,
            }
        )
    groups.append(
        {"params": other_params, "lr": config.lr_head, "weight_decay": config.weight_decay}
    )
    return torch.optim.AdamW(groups)


@contextlib.contextmanager
def _amp_context(use_amp: bool) -> Iterator[None]:
    if use_amp:
        with torch.autocast(device_type="cuda", dtype=torch.float16):
            yield
    else:
        yield


def _freeze_encoder_bn(model: nn.Module) -> None:
    """Freeze ResNet34 BatchNorm running statistics (spec 12, small batches)."""
    encoder = getattr(model, "encoder", None)
    if not isinstance(encoder, nn.Module):
        return
    for child in encoder.modules():
        if isinstance(child, nn.BatchNorm2d):
            child.eval()


def forward_outputs(
    model: nn.Module, images: torch.Tensor
) -> tuple[torch.Tensor, torch.Tensor | None, torch.Tensor | None]:
    out = model(images)
    if isinstance(out, tuple | list):
        main = cast(torch.Tensor, out[0])
        aux1 = out[1] if len(out) > 1 else None
        aux2 = out[2] if len(out) > 2 else None
        return main, aux1, aux2
    return cast(torch.Tensor, out), None, None


def make_train_loader(
    data_root: Path,
    config: TrainingConfig,
    sampler_weights: list[float] | None,
    small_image_ids: set[int] | None = None,
    sampler_image_ids: list[int] | None = None,
) -> torch.utils.data.DataLoader[Any]:
    ds = CarddInstanceSegDataset(
        data_root,
        split="train2017",
        target_size=config.train_size,
        limit=config.train_limit,
        seed=config.seed,
        augment=config.augment_train,
        augmentation_policy=IMPROVED_AUGMENTATION if config.strong_augmentation else None,
        copy_paste_probability=config.copy_paste_probability,
        crop_train=config.crop_train,
        label_overrides=Path(config.label_overrides) if config.label_overrides else None,
        override_action=config.override_action,
    )
    sampler: torch.utils.data.Sampler[int] | None = None
    shuffle = True
    if sampler_weights is not None and sampler_image_ids is not None:
        aligned = dict(zip(sampler_image_ids, sampler_weights, strict=True))
        sampler_weights = [aligned[image_id] for image_id, _ in ds.image_keys()]
    if sampler_weights is not None:
        sampler_weights = [weight**config.sampling_exponent for weight in sampler_weights]
    if small_image_ids is not None:
        existing = sampler_weights or [1.0] * len(ds)
        sampler_weights = [
            weight * (1 + SMALL_DAMAGE_SAMPLING_BONUS if image_id in small_image_ids else 1.0)
            for (image_id, _), weight in zip(ds.image_keys(), existing, strict=True)
        ]
    if sampler_weights is not None:
        sampler = torch.utils.data.WeightedRandomSampler(
            sampler_weights, num_samples=len(ds), replacement=True
        )
        shuffle = False
    return torch.utils.data.DataLoader(
        ds,
        batch_size=config.batch_size,
        shuffle=shuffle,
        sampler=sampler,
        num_workers=config.num_workers,
        drop_last=False,
        collate_fn=collate_seg,
    )


def make_val_loader(data_root: Path, config: TrainingConfig) -> torch.utils.data.DataLoader[Any]:
    ds = CarddInstanceSegDataset(
        data_root, split="val2017", limit=config.val_limit, seed=config.seed, augment=False
    )
    return torch.utils.data.DataLoader(
        ds,
        batch_size=config.batch_size,
        shuffle=False,
        num_workers=config.num_workers,
        drop_last=False,
        collate_fn=collate_seg,
    )


@dataclass
class NonFiniteBudget:
    max_total: int
    consecutive_limit: int = 5
    total: int = 0
    consecutive: int = 0

    def observe(self, finite: bool) -> bool:
        if finite:
            self.consecutive = 0
            return True
        self.total += 1
        self.consecutive += 1
        if self.consecutive >= self.consecutive_limit or self.total > self.max_total:
            raise ValueError(
                f"Non-finite loss budget exceeded: total={self.total}, "
                f"consecutive={self.consecutive}"
            )
        return False


def train_epoch(
    loader: torch.utils.data.DataLoader[Any],
    model: nn.Module,
    optimizer: torch.optim.Optimizer,
    scaler: Any,
    ema: EMA,
    device: torch.device,
    num_classes: int,
    weights: ClassWeights,
    config: TrainingConfig,
    extra_weight: float = 0.0,
    budget: NonFiniteBudget | None = None,
) -> dict[str, float]:
    """One training epoch over the loader (mixed precision + accumulation)."""
    model.train()
    use_amp = scaler is not None

    def _step() -> None:
        if scaler is not None:
            scaler.step(optimizer)
            scaler.update()
        else:
            optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        if config.use_ema:
            ema.update(model)

    totals: dict[str, float] = {}
    count = 0
    skipped = 0
    accum = 0
    fwd_ms = 0.0
    bwd_ms = 0.0
    for batch in loader:
        images = batch["image"].to(device)
        masks = batch["masks"].to(device)
        labels = batch["labels"].to(device)
        if config.freeze_encoder_bn:
            _freeze_encoder_bn(model)

        t0 = time.perf_counter()
        with _amp_context(use_amp):
            main_logits, aux1_logits, aux2_logits = forward_outputs(model, images)
            loss, parts = dice_focal_loss(
                main_logits,
                aux1_logits,
                aux2_logits,
                masks,
                labels,
                num_classes,
                weights,
                dice_weight=config.dice_weight,
                deep_supervision=config.deep_supervision,
                extra_loss=config.extra_loss,
                extra_weight=extra_weight,
                tversky=(config.tversky_alpha, config.tversky_beta, config.tversky_gamma),
            )
            loss = loss / float(config.grad_accum)
        t1 = time.perf_counter()
        finite = math.isfinite(float(loss.detach()))
        if budget is not None:
            if not budget.observe(finite):
                skipped += 1
                continue
        elif not finite:
            raise ValueError("Non-finite training loss. Enable --skip-nonfinite to use the budget.")
        if scaler is not None:
            scaler.scale(loss).backward()
        else:
            loss.backward()  # type: ignore[no-untyped-call]
        t2 = time.perf_counter()

        fwd_ms += t1 - t0
        bwd_ms += t2 - t1
        accum += 1
        count += 1
        for key, value in parts.items():
            totals[key] = totals.get(key, 0.0) + value
        totals["total"] = totals.get("total", 0.0) + float(loss.item()) * float(config.grad_accum)
        if accum % config.grad_accum == 0:
            _step()
            accum = 0
    if accum > 0:
        _step()

    stats: dict[str, float] = {
        "n_batches": float(count),
        "nonfinite_batches": float(skipped),
        "nonfinite_consecutive": float(budget.consecutive if budget else 0),
        "amp_scale": float(scaler.get_scale()) if scaler is not None else 1.0,
    }
    stats["total_loss"] = totals.get("total", 0.0) / max(count, 1)
    stats["main_loss"] = totals.get("main", 0.0) / max(count, 1)
    stats["aux1_loss"] = totals.get("aux1", 0.0) / max(count, 1)
    stats["aux2_loss"] = totals.get("aux2", 0.0) / max(count, 1)
    stats["fwd_secs"] = fwd_ms
    stats["bwd_secs"] = bwd_ms
    if config.extra_loss is not None:
        stats[config.extra_loss + "_loss"] = totals.get(config.extra_loss, 0.0) / max(count, 1)
        stats["extra_weight"] = extra_weight
    return stats


@torch.no_grad()
def evaluate(
    loader: torch.utils.data.DataLoader[Any],
    model: nn.Module,
    device: torch.device,
    num_classes: int,
    flip_tta: bool = False,
) -> dict[str, Any]:
    """Validation under the EMA weights: per-class + foreground metrics."""
    model.eval()
    conf = torch.zeros(num_classes, num_classes, dtype=torch.long, device=device)
    correct, n_pixels = 0, 0
    for batch in loader:
        images = batch["image"].to(device)
        masks = batch["masks"].to(device)
        labels = batch["labels"].to(device)
        targets = aggregate_targets(masks, labels, num_classes)
        main_logits = predict_logits(model, images, flip_tta)
        pred_classes = main_logits.argmax(dim=1)
        target_classes = targets.argmax(dim=1)
        conf += confusion_matrix(pred_classes, target_classes, num_classes).to(device).long()
        match = pred_classes == target_classes
        correct += int(match.sum())
        n_pixels += int(torch.numel(target_classes))

    conf = conf.cpu()
    per_class = {
        str(c): {"iou": float(v), "dice": float(d)}
        for c, (v, d) in enumerate(zip(per_class_iou(conf), per_class_dice(conf), strict=True))
    }
    return {
        "foreground_miou": mean_iou(conf),
        "foreground_mdice": mean_dice(conf),
        "pixel_accuracy": correct / max(n_pixels, 1),
        "per_class": per_class,
        "n_pixels": float(n_pixels),
    }


def save_checkpoint(
    path: Path,
    model: nn.Module,
    ema: EMA,
    optimizer: torch.optim.Optimizer,
    config: TrainingConfig,
    epoch: int,
    best_val_fg_miou: float,
    val: dict[str, Any],
    class_weights: dict[int, float],
    scaler: Any = None,
    best_epoch: int = -1,
    epochs_since_improvement: int = 0,
    epochs_detail: list[dict[str, Any]] | None = None,
) -> None:
    """Save the artefact using the EMA weights (engine-compatible contract)."""
    # state_dict() aliases live parameters. Use independent EMA tensors for inference
    # and retain the optimizer-matched raw parameters for resuming training.
    raw_state = model.state_dict()
    ema_state = ema.state_dict()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "model_state": {**raw_state, **ema_state["shadow"]} if config.use_ema else raw_state,
        "training_model_state": raw_state,
        "model_arch": config.model_arch,
        "base": config.base,
        "epoch": epoch,
        "best_val_fg_miou": best_val_fg_miou,
        "best_epoch": best_epoch,
        "epochs_since_improvement": epochs_since_improvement,
        "val": val,
        "ema_state": ema_state,
        "optimizer_state": optimizer.state_dict(),
        "scaler_state": scaler.state_dict() if scaler is not None else None,
        "config": {k: str(v) if isinstance(v, Path) else v for k, v in asdict(config).items()},
        "class_weights": class_weights,
        "git_revision": git_revision(),
        "epochs_detail": epochs_detail or [],
        "rng_cpu": torch.get_rng_state(),
        "rng_cuda": torch.cuda.get_rng_state() if next(model.parameters()).is_cuda else None,
    }
    with TemporaryDirectory(dir=path.parent) as staging:
        temporary = Path(staging) / path.name
        torch.save(payload, temporary)
        temporary.replace(path)


def restore_training_state(
    checkpoint: dict[str, Any],
    model: nn.Module,
    ema: EMA,
    optimizer: torch.optim.Optimizer,
    scaler: Any,
    scheduler: WarmupCosineLR,
    device: torch.device,
) -> tuple[int, list[dict[str, Any]]]:
    """Restore the optimizer-matched state and reconstruct the next epoch's LR."""
    model.load_state_dict(checkpoint.get("training_model_state", checkpoint["model_state"]))
    ema.load_state_dict(checkpoint["ema_state"])
    optimizer.load_state_dict(checkpoint["optimizer_state"])
    if scaler is not None and checkpoint.get("scaler_state") is not None:
        scaler.load_state_dict(checkpoint["scaler_state"])
    if checkpoint.get("rng_cpu") is not None:
        torch.set_rng_state(checkpoint["rng_cpu"].cpu())
    if device.type == "cuda" and checkpoint.get("rng_cuda") is not None:
        torch.cuda.set_rng_state(checkpoint["rng_cuda"].cpu())
    start_epoch = int(checkpoint["epoch"]) + 1
    scheduler.step(start_epoch)
    return start_epoch, checkpoint.get("epochs_detail", [])


def atomic_json_write(path: Path, payload: object) -> None:
    """Atomically write JSON so disconnects do not leave partial records."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as staging:
        temporary = Path(staging) / path.name
        temporary.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        temporary.replace(path)


def _write_json(path: Path, payload: object) -> None:
    atomic_json_write(path, payload)


def register_result(registry_path: Path, record: dict[str, Any]) -> None:
    label = record["config"]["experiment_label"]
    if label.startswith("smoke_"):
        return
    data = json.loads(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else []
    if any(previous.get("experiment_id") == record["experiment_id"] for previous in data):
        return
    entry = {
        key: record[key]
        for key in ("experiment_id", "config", "best_val_foreground_miou", "git_revision")
    }
    if label.startswith("c2_"):
        entry["project"] = "Capstone2"
    if "status" in record:
        entry["status"] = record["status"]
    atomic_json_write(registry_path, [*data, entry])


def parse_args() -> TrainingConfig:
    parser = argparse.ArgumentParser(description="CarDD segmentation training.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--data-root", type=Path, default=None)
    group.add_argument("--dataset", type=str, default=None, choices=["cardd", "cardd_v2"])
    parser.add_argument(
        "--label",
        default="research",
        type=str,
        help="experiment directory under ml/experiments/<label>",
    )
    parser.add_argument(
        "--resume",
        type=Path,
        default=None,
        help="resume training from a checkpoint",
    )
    parser.add_argument(
        "--model",
        default="hybrid",
        choices=[
            "baseline",
            "resnet34_unet",
            "hybrid",
            "hybrid_segmentation",
            "segformer",
            SEGFORMER_ARCH,
            "cardd_unet",
            "cardd_hybrid",
        ],
    )
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--grad-accum", type=int, default=2)
    parser.add_argument("--base", type=int, default=0)
    parser.add_argument("--lr-backbone", type=float, default=1e-4)
    parser.add_argument("--lr-head", type=float, default=3e-4)
    parser.add_argument(
        "--lr",
        type=float,
        default=None,
        help="legacy alias: sets both LR groups to this value",
    )
    parser.add_argument(
        "--train-size", type=int, default=TARGET_SIZE, help="square training input in pixels"
    )
    parser.add_argument(
        "--dice-weight", type=float, default=0.5, help="Dice fraction; Focal uses the remainder"
    )
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--warmup-epochs", type=int, default=5)
    parser.add_argument("--min-lr", type=float, default=1e-6)
    parser.add_argument("--patience", type=int, default=10)
    parser.add_argument("--ema-decay", type=float, default=0.999)
    parser.add_argument("--train-limit", type=int, default=None)
    parser.add_argument("--val-limit", type=int, default=None)
    parser.add_argument("--no-augment", action="store_true")
    parser.add_argument("--no-class-sampling", action="store_true")
    parser.add_argument("--no-pretrained", action="store_true")
    parser.add_argument("--pretrained-path", type=str, default=None)
    parser.add_argument("--no-freeze-encoder-bn", action="store_true")
    parser.add_argument("--checkpoint-every", type=int, default=5)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--strong-augmentation", action="store_true")
    parser.add_argument("--small-damage-sampling", action="store_true")
    parser.add_argument("--uniform-class-weights", action="store_true")
    parser.add_argument("--no-deep-supervision", action="store_true")
    parser.add_argument("--no-ema", action="store_true")
    parser.add_argument("--flip-tta", action="store_true")
    parser.add_argument("--imagenet-normalize", action="store_true")
    parser.add_argument("--copy-paste-probability", type=float, default=0.0)
    parser.add_argument("--extra-loss", choices=["lovasz", "boundary", "tversky", "focal_tversky"])
    parser.add_argument("--extra-loss-weight", type=float, default=0.1)
    parser.add_argument("--crop-train", action="store_true")
    parser.add_argument("--sampling-exponent", type=float, default=1.0)
    parser.add_argument("--class-weight-cap", type=float)
    parser.add_argument("--tversky-alpha", type=float, default=0.3)
    parser.add_argument("--tversky-beta", type=float, default=0.7)
    parser.add_argument("--tversky-gamma", type=float, default=1.33)
    parser.add_argument("--label-overrides")
    parser.add_argument("--override-action", choices=["drop", "ignore_region", "replace_mask_path"])
    parser.add_argument("--skip-nonfinite", action="store_true")
    parser.add_argument("--nonfinite-consecutive-limit", type=int, default=5)
    parser.add_argument("--nonfinite-fraction", type=float, default=0.005)
    args = parser.parse_args()

    lr_backbone = args.lr_backbone
    lr_head = args.lr_head
    if args.lr is not None:
        lr_backbone = args.lr
        lr_head = args.lr

    data_root = resolve_data_root(str(args.data_root) if args.data_root else None, args.dataset)
    return TrainingConfig(
        data_root=str(data_root),
        dataset=args.dataset,
        model_arch=SEGFORMER_ARCH if args.model == "segformer" else args.model,
        epochs=args.epochs,
        batch_size=args.batch_size,
        grad_accum=args.grad_accum,
        base=args.base,
        lr_backbone=lr_backbone,
        lr_head=lr_head,
        weight_decay=args.weight_decay,
        train_size=args.train_size,
        dice_weight=args.dice_weight,
        warmup_epochs=args.warmup_epochs,
        min_lr=args.min_lr,
        patience=args.patience,
        ema_decay=args.ema_decay,
        train_limit=args.train_limit,
        val_limit=args.val_limit,
        augment_train=not args.no_augment,
        class_sampling=not args.no_class_sampling,
        pretrained=not args.no_pretrained,
        pretrained_path=args.pretrained_path,
        freeze_encoder_bn=not args.no_freeze_encoder_bn,
        checkpoint_every=args.checkpoint_every,
        seed=args.seed,
        num_workers=args.num_workers,
        experiment_label=args.label,
        resume=args.resume,
        strong_augmentation=args.strong_augmentation,
        small_damage_sampling=args.small_damage_sampling,
        uniform_class_weights=args.uniform_class_weights,
        deep_supervision=not args.no_deep_supervision,
        use_ema=not args.no_ema,
        flip_tta=args.flip_tta,
        imagenet_normalize=args.imagenet_normalize,
        copy_paste_probability=args.copy_paste_probability,
        extra_loss=args.extra_loss,
        extra_loss_weight=args.extra_loss_weight,
        crop_train=args.crop_train,
        sampling_exponent=args.sampling_exponent,
        class_weight_cap=args.class_weight_cap,
        tversky_alpha=args.tversky_alpha,
        tversky_beta=args.tversky_beta,
        tversky_gamma=args.tversky_gamma,
        label_overrides=args.label_overrides,
        override_action=args.override_action,
        skip_nonfinite=args.skip_nonfinite,
        nonfinite_consecutive_limit=args.nonfinite_consecutive_limit,
        nonfinite_fraction=args.nonfinite_fraction,
    )


def run_training(config: TrainingConfig) -> None:
    seed_all(config.seed)
    data_root = Path(config.data_root)
    dataset_name = dataset_version(data_root)
    use_cuda = torch.cuda.is_available()
    device = torch.device("cuda" if use_cuda else "cpu")
    scaler: Any = torch.amp.GradScaler("cuda", enabled=True) if use_cuda else None  # type: ignore[attr-defined]

    probe = CarddInstanceSegDataset(data_root, split=config.split, limit=1, seed=config.seed)
    num_classes = max(probe.category_ids()) + 1  # background + 6 CarDD classes
    model: nn.Module = build_model(
        config.model_arch,
        num_classes,
        config.base,
        config.pretrained,
        config.pretrained_path,
    ).to(device)

    if isinstance(model, ResNet34UNet | HybridSegmentation):
        model.encoder.imagenet_normalize = config.imagenet_normalize
    if config.uniform_class_weights:
        foreground_weights = dict.fromkeys(range(1, num_classes), 1.0)
        weights = ClassWeights(foreground=foreground_weights, background=1.0)
    else:
        weights = ClassWeights(foreground={}, background=0.1)
    if config.class_sampling or not config.uniform_class_weights:
        stats = get_train_class_stats(data_root, config.split)
        if not config.uniform_class_weights:
            weights = ClassWeights(
                foreground=stats.foreground_weights, background=stats.background_weight
            )
    if config.class_weight_cap is not None:
        weights = ClassWeights(
            {
                label: min(value, config.class_weight_cap)
                for label, value in weights.foreground.items()
            },
            weights.background,
        )
    train_areas = instance_areas_by_image_id(data_root, config.split)
    small_threshold = area_quantile(0.25, train_areas)
    small_image_ids = None
    if config.small_damage_sampling:
        small_image_ids = {
            image_id
            for image_id, areas in train_areas.items()
            if any(0 < a < small_threshold for a in areas)
        }
    sampler_weights: list[float] | None
    if config.class_sampling and (config.train_limit is None or config.sampling_exponent != 1.0):
        sampler_weights = stats.sampling_weights
        print("class-aware sampling: enabled (train split statistic)")
    else:
        sampler_weights = None
        print("class-aware sampling: disabled (limited run or flag)")

    optimizer = build_optimizer(model, config)
    scheduler = WarmupCosineLR(
        optimizer,
        warmup_epochs=config.warmup_epochs,
        total_epochs=config.epochs,
        min_lr=config.min_lr,
    )
    ema = EMA(model, decay=config.ema_decay)
    train_loader = make_train_loader(
        data_root,
        config,
        sampler_weights,
        small_image_ids,
        stats.image_ids if sampler_weights is not None else None,
    )
    budget = (
        NonFiniteBudget(
            max(1, math.floor(config.nonfinite_fraction * len(train_loader) * config.epochs)),
            config.nonfinite_consecutive_limit,
        )
        if config.skip_nonfinite
        else None
    )
    val_loader = make_val_loader(data_root, config)

    n_params = sum(p.numel() for p in model.parameters())
    print(
        f"device={device} model={config.model_arch} params={n_params} "
        f"train={len(cast(Sized, train_loader.dataset))} "
        f"val={len(cast(Sized, val_loader.dataset))} "
        f"effective_batch={config.batch_size * config.grad_accum}"
    )
    print(f"foreground weights={ {cid: round(v, 3) for cid, v in weights.foreground.items()} }")

    out_dir = _REPO_ROOT / "ml" / "experiments" / config.experiment_label
    out_dir.mkdir(parents=True, exist_ok=True)

    epochs_detail: list[dict[str, Any]] = []
    best_miou = -1.0
    best_epoch = -1
    epochs_since_improvement = 0
    early_stopped_at: int | None = None
    start_epoch = 0

    if config.resume is not None:
        resume_path = Path(config.resume)
        if not resume_path.exists():
            raise FileNotFoundError(f"Resume checkpoint not found: {resume_path}")

        checkpoint = torch.load(
            resume_path,
            map_location=device,
            weights_only=False,
        )

        if checkpoint.get("model_arch") != config.model_arch:
            raise ValueError(
                f"Checkpoint architecture {checkpoint.get('model_arch')!r} "
                f"does not match requested model {config.model_arch!r}"
            )

        checkpoint_config = checkpoint.get("config", {})
        for key in (
            "train_size",
            "dice_weight",
            "lr_backbone",
            "lr_head",
            "weight_decay",
            "seed",
            "strong_augmentation",
            "small_damage_sampling",
            "uniform_class_weights",
            "deep_supervision",
            "use_ema",
            "flip_tta",
            "imagenet_normalize",
            "copy_paste_probability",
            "extra_loss",
            "extra_loss_weight",
            "crop_train",
            "sampling_exponent",
            "class_weight_cap",
            "tversky_alpha",
            "tversky_beta",
            "tversky_gamma",
            "label_overrides",
            "override_action",
            "skip_nonfinite",
            "nonfinite_consecutive_limit",
            "nonfinite_fraction",
            "freeze_encoder_bn",
            "warmup_epochs",
            "min_lr",
        ):
            if key in checkpoint_config and checkpoint_config[key] != getattr(config, key):
                raise ValueError(f"Resume requires the original {key}")
        checkpoint_epochs = int(checkpoint_config.get("epochs", config.epochs))

        if checkpoint_epochs != config.epochs:
            raise ValueError(
                f"Resume checkpoint was created with epochs={checkpoint_epochs}, "
                f"but current run requests epochs={config.epochs}. "
                "Use the same total epoch count when resuming."
            )

        start_epoch, epochs_detail = restore_training_state(
            checkpoint,
            model,
            ema,
            optimizer,
            scaler,
            scheduler,
            device,
        )
        if budget is not None and epochs_detail:
            budget.total = sum(int(e["train"].get("nonfinite_batches", 0)) for e in epochs_detail)
            budget.consecutive = int(epochs_detail[-1]["train"].get("nonfinite_consecutive", 0))
        best_miou = float(checkpoint.get("best_val_fg_miou", -1.0))
        best_epoch = int(checkpoint.get("best_epoch", checkpoint["epoch"]))
        epochs_since_improvement = int(checkpoint.get("epochs_since_improvement", 0))

        print(
            f"resuming from {resume_path} "
            f"(completed through epoch {start_epoch - 1:02d}, "
            f"best fg-mIoU={best_miou:.4f})"
        )

        if start_epoch >= config.epochs:
            raise ValueError(
                f"Checkpoint is already at epoch {start_epoch - 1}, "
                f"which reaches the configured maximum of {config.epochs} epochs."
            )
    if use_cuda:
        torch.cuda.reset_peak_memory_stats()

    for epoch in range(start_epoch, config.epochs):
        scheduler.step(epoch)
        epoch_start = time.perf_counter()

        weight = config.extra_loss_weight
        if config.extra_loss == "boundary":
            weight *= min(1.0, max(0, epoch - config.warmup_epochs + 1) / 5)
        tr = train_epoch(
            train_loader,
            model,
            optimizer,
            scaler,
            ema,
            device,
            num_classes,
            weights,
            config,
            weight if config.extra_loss is not None else 0.0,
            budget,
        )

        if config.use_ema:
            ema.apply_shadow(model)
        val = evaluate(val_loader, model, device, num_classes, config.flip_tta)
        if config.use_ema:
            ema.restore(model)

        elapsed = time.perf_counter() - epoch_start
        lr_now = scheduler.get_last_lr()
        epochs_detail.append(
            {
                "epoch": epoch,
                "lr": [round(v, 8) for v in lr_now],
                "train": tr,
                "val": val,
                "elapsed_secs": round(elapsed, 2),
                "ema": config.use_ema,
            }
        )
        improved = float(val["foreground_miou"]) > best_miou + 1e-6
        if improved:
            best_miou = float(val["foreground_miou"])
            best_epoch = epoch
            epochs_since_improvement = 0
            save_checkpoint(
                out_dir / "best_checkpoint.pt",
                model,
                ema,
                optimizer,
                config,
                epoch,
                best_miou,
                val,
                weights.foreground,
                scaler,
                best_epoch,
                epochs_since_improvement,
                epochs_detail,
            )
        else:
            epochs_since_improvement += 1

        if config.checkpoint_every > 0 and (epoch + 1) % config.checkpoint_every == 0:
            save_checkpoint(
                out_dir / f"periodic_epoch_{epoch:04d}.pt",
                model,
                ema,
                optimizer,
                config,
                epoch,
                best_miou,
                val,
                weights.foreground,
                scaler,
                best_epoch,
                epochs_since_improvement,
                epochs_detail,
            )

        print(
            f"epoch {epoch:02d} lr={lr_now[0]:.2e}/{lr_now[-1]:.2e} "
            f"train_loss={tr['total_loss']:.4f} val_fgIoU={val['foreground_miou']:.4f} "
            f"val_fgDice={val['foreground_mdice']:.4f} acc={val['pixel_accuracy']:.4f} "
            f"skipped={int(tr['nonfinite_batches'])} amp_scale={tr['amp_scale']:.0f} "
            f"[{elapsed:.1f}s]",
            flush=True,
        )

        if epochs_since_improvement >= config.patience:
            early_stopped_at = epoch
            print(f"early stopping: no fg-mIoU improvement for {config.patience} epochs")
            break

    peak_reserved_mb = float(torch.cuda.max_memory_reserved()) / 1e6 if use_cuda else 0.0
    best = torch.load(out_dir / "best_checkpoint.pt", map_location="cpu", weights_only=True)
    model.load_state_dict(best["model_state"])
    del best, ema
    best_val = evaluate_split(
        val_loader,
        model,
        device,
        num_classes,
        SmallDamageSlice(small_threshold),
        instance_areas_by_image_id(data_root, "val2017"),
        config.flip_tta,
        size_metrics=SizeMetrics(small_threshold, area_quantile(0.75, train_areas)),
    )
    peak_vram_mb = float(torch.cuda.max_memory_allocated()) / 1e6 if use_cuda else 0.0
    record: dict[str, Any] = {
        "experiment_id": f"{config.experiment_label}-{datetime.now(UTC):%Y%m%d-%H%M%S}",
        "config": asdict(config),
        "dataset": "CarDD-COCO official splits",
        "dataset_version": dataset_name,
        "dataset_manifest_sha256": dataset_manifest_hash(
            data_root, splits=("train2017", "val2017")
        ),
        "dataset_provenance_splits": ["train2017", "val2017"],
        "validation_best": best_val,
        "best_val_foreground_mdice": best_val["mean_dice"],
        "best_val_per_class": best_val["per_class"],
        "small_damage": {
            "threshold_px512": small_threshold,
            "foreground_miou": best_val["small_mean_iou"],
            "foreground_mdice": best_val["small_mean_dice"],
        },
        "ema": config.use_ema,
        "peak_reserved_mb": peak_reserved_mb,
        "sampling_mode": (
            "weighted_with_replacement"
            if sampler_weights is not None or small_image_ids
            else "shuffle_without_replacement"
        ),
        "nonfinite_batches": sum(
            int(e["train"].get("nonfinite_batches", 0)) for e in epochs_detail
        ),
        "amp_scale": float(scaler.get_scale()) if scaler is not None else 1.0,
        "copy_paste_augmentation": {
            "probability": config.copy_paste_probability,
            "classes": COPY_PASTE_CLASSES,
            "source_split": "train2017",
            "composite_label_evidence": "SYNTHETIC LABEL",
        }
        if config.copy_paste_probability
        else None,
        "augmentation_policy": asdict(IMPROVED_AUGMENTATION)
        if config.strong_augmentation
        else None,
        "small_damage_sampling_bonus": SMALL_DAMAGE_SAMPLING_BONUS
        if config.small_damage_sampling
        else 0.0,
        "model": (f"{config.model_arch} num_classes={num_classes} params={n_params}"),
        "device": str(device),
        "git_revision": git_revision(),
        "class_weights": weights.foreground,
        "background_weight": weights.background,
        "class_sampling": sampler_weights is not None or small_image_ids is not None,
        "objective": {
            "name": "foreground_dice_multiclass_focal_v1",
            "dice_weight": config.dice_weight,
            "focal_weight": 1.0 - config.dice_weight,
            "dice_smooth": DICE_SMOOTH,
            "focal_gamma": FOCAL_GAMMA,
            "deep_supervision_weights": DEEP_SUPERVISION_WEIGHTS
            if config.deep_supervision
            else (1.0, 0.0, 0.0),
        },
        "optimizer": {
            "name": "AdamW",
            "betas": optimizer.defaults["betas"],
            "eps": optimizer.defaults["eps"],
        },
        "lr_schedule": "linear_warmup_cosine",
        "amp": "cuda_float16" if use_cuda else "disabled",
        "validation_split": "val2017",
        "validation_size": TARGET_SIZE,
        "selection_metric": "best_val_foreground_miou",
        "train_images": len(cast(Sized, train_loader.dataset)),
        "val_images": len(cast(Sized, val_loader.dataset)),
        "effective_batch_size": config.batch_size * config.grad_accum,
        "peak_vram_mb": peak_vram_mb,
        "epochs_detail": epochs_detail,
        "best_val_foreground_miou": best_miou,
        "best_epoch": best_epoch,
        "early_stopped_at": early_stopped_at,
        "ema_decay": config.ema_decay,
        "note": "Foreground metrics exclude background. EMA usage is recorded explicitly.",
    }
    if (
        config.experiment_label.startswith("c2_")
        and config.train_limit is None
        and config.val_limit is None
    ):
        record["status"] = "CONTROLLED"
    if config.sweep_id is not None or config.experiment_label.startswith(
        ("c2_abl_", "c2_improved_", "c2_external_")
    ):
        record["status"] = "EXPLORATORY"
    _write_json(out_dir / "run_record.json", record)
    register_result(out_dir.parent / "registry.json", record)
    print(f"run record written to {out_dir / 'run_record.json'}")
    print(f"best val foreground mIoU={best_miou:.4f} (epoch {best_epoch})")


def main() -> None:
    run_training(parse_args())


if __name__ == "__main__":
    main()
