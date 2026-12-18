"""Phase 7 evaluation harness: full-split metrics + qualitative outputs.

Loads a trained checkpoint (produced by `ml/training/train.py`) and computes,
for the validation and test splits, the full metric set implemented in
`ml/evaluation/metrics.py`:

  - overall: mean IoU, mean Dice, mean precision, mean recall, pixel accuracy;
  - per-class: IoU, Dice, precision, recall (channels 1..6);
  - small-damage slice: the same means restricted to small instances using the
    criterion in `ml/evaluation/small_damage.py`.

Writes `evaluation_summary.json` and, for a strided sample of images, a
qualitative montage (original / GT / prediction / overlay) into
`<out_dir>/evaluation/`. Active artifacts live outside git under `ml/experiments/`;
pilot and legacy provenance is recorded in `ml/experiments/registry.json` (the
`archive/experiments/` path is not present in this checkout, ADR 0015).

Example (`ai` env):

    python ml/evaluation/evaluate_run.py \\
        --data-root datasets/CarDD_COCO \\
        --run-dir ml/experiments/final60_hybrid_seed42 \\
        --num-examples 8
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

import cv2
import numpy as np
import torch

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.datasets.dataset_paths import dataset_version, resolve_data_root  # noqa: E402
from ml.evaluation.calibration import (  # noqa: E402
    CrossFitTemperature,
    checked_temperature,
    reliability_counts,
    selective_risk,
    summarize_calibration,
)
from ml.evaluation.capstone1_checkpoints import (  # noqa: E402
    ADOPTED_ENSEMBLES,
    ADOPTED_MULTISCALE,
    CHECKPOINTS,
    DEFAULT,
    ENSEMBLES,
    MULTISCALE_SCALES,
    MultiscaleFlip,
    SoftmaxEnsemble,
    restore_ema_shadow,
    verify_checkpoint,
)
from ml.evaluation.metrics import (  # noqa: E402
    confusion_matrix,
    mean_dice,
    mean_iou,
    mean_precision,
    mean_recall,
    per_class_dice,
    per_class_iou,
    per_class_precision,
    per_class_recall,
)
from ml.evaluation.resolution import evaluation_logits  # noqa: E402
from ml.evaluation.small_damage import (  # noqa: E402
    SizeMetrics,
    SmallDamageSlice,
    instance_areas_by_image_id,
    quantile_area,
    small_damage_summary,
)
from ml.models.cardd_hybrid import CarddHybrid  # noqa: E402
from ml.models.cardd_unet import CarddUNet  # noqa: E402
from ml.models.hybrid_segmentation import HybridSegmentation  # noqa: E402
from ml.models.resnet34_unet import ResNet34UNet  # noqa: E402
from ml.models.segformer import SEGFORMER_ARCH, SegFormerB1  # noqa: E402
from ml.training.cardd_dataset import (  # noqa: E402
    CarddInstanceSegDataset,
    collate_seg,
)
from ml.training.loss import aggregate_targets  # noqa: E402

CLASS_COLORS = {
    0: (0, 0, 0),  # background
    1: (0, 200, 255),  # dent
    2: (0, 128, 255),  # scratch
    3: (255, 0, 0),  # crack
    4: (255, 255, 0),  # glass shatter
    5: (180, 105, 255),  # lamp broken
    6: (0, 255, 0),  # tire flat
}


def git_revision() -> str:
    try:
        return (
            subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True)
            .strip()
            .splitlines()[0]
        )
    except subprocess.CalledProcessError:
        return "unknown"


def forward_main_logits(model: torch.nn.Module, images: torch.Tensor) -> torch.Tensor:
    """Main-head logits from any model in the checkpoint contract.

    The research models return ``(main, aux1, aux2)``; legacy models return a
    single logit tensor. This normalizes the difference for evaluation.
    """
    out = model(images)
    if isinstance(out, tuple | list):
        return cast(torch.Tensor, out[0])
    return cast(torch.Tensor, out)


def predict_logits(model: torch.nn.Module, images: torch.Tensor, flip_tta: bool) -> torch.Tensor:
    logits = forward_main_logits(model, images).float()
    if flip_tta:
        flipped = forward_main_logits(model, images.flip((-1,))).float()
        logits = (logits + flipped.flip((-1,))) * 0.5
    return logits


@torch.no_grad()
def evaluate_split(
    loader: torch.utils.data.DataLoader[Any],
    model: torch.nn.Module,
    device: torch.device,
    num_classes: int,
    small_slice: SmallDamageSlice,
    areas_by_id: dict[int, list[float]],
    flip_tta: bool = False,
    *,
    size_metrics: SizeMetrics | None = None,
    per_image_path: Path | None = None,
    eval_size: int | str = 512,
    temperature: float = 1.0,
    crossfit: bool = False,
) -> dict[str, Any]:
    """Full metrics + small-damage slice over one split."""
    model.eval()
    conf = torch.zeros(num_classes, num_classes, dtype=torch.long, device=device)
    small_conf = torch.zeros(num_classes, num_classes, dtype=torch.long, device=device)
    correct, n_pixels = 0, 0
    calibration = []
    image_confusions = []
    image_ids: list[int] = []
    image_names: list[str] = []
    legacy_confusions = []
    fitter = CrossFitTemperature() if crossfit else None

    for batch in loader:
        images = batch["image"].to(device)
        masks = batch["masks"]
        labels = batch["labels"]
        targets = aggregate_targets(masks, labels, num_classes).to(device)
        logits = evaluation_logits(
            images, batch.get("native"), eval_size, lambda x: predict_logits(model, x, flip_tta)
        )
        pred_classes = logits.argmax(dim=1)
        target_classes = targets.argmax(dim=1)

        confidence = (logits / temperature).softmax(1).gather(1, pred_classes[:, None])[:, 0]
        if fitter is not None:
            fitter.update(logits, pred_classes, target_classes)
        image_ids.extend(batch["image_id"].tolist())
        image_names.extend(batch["file_name"])
        for p, y, score in zip(pred_classes, target_classes, confidence, strict=True):
            image_cm = confusion_matrix(p, y, num_classes).long()
            image_confusions.append(image_cm.cpu().numpy())
            calibration.append(reliability_counts(score, p, y).cpu().numpy())
            conf += image_cm
        match = pred_classes == target_classes
        correct += int(match.sum())
        n_pixels += int(torch.numel(target_classes))

        for i, img_id in enumerate(batch["image_id"].tolist()):
            areas = areas_by_id.get(int(img_id), [])
            small_target = small_slice.target_classes(
                small_slice.small_mask(masks[i].numpy(), areas[: masks[i].shape[0]]),
                labels[i][: masks[i].shape[0]].numpy(),
            ).to(device)
            small_cm = confusion_matrix(pred_classes[i], small_target, num_classes).long()
            small_conf += small_cm
            if per_image_path is not None:
                legacy_confusions.append(small_cm.cpu().numpy())
            if size_metrics is not None:
                size_metrics.update(
                    pred_classes[i].cpu().numpy(),
                    target_classes[i].cpu().numpy(),
                    masks[i].numpy(),
                    labels[i].numpy(),
                    areas,
                )

    conf = conf.cpu()
    small_conf = small_conf.cpu()
    per_class: dict[str, dict[str, float]] = {}
    for c, (i, d, p, r) in enumerate(
        zip(
            per_class_iou(conf),
            per_class_dice(conf),
            per_class_precision(conf),
            per_class_recall(conf),
            strict=True,
        )
    ):
        per_class[str(c)] = {
            "iou": float(i),
            "dice": float(d),
            "precision": float(p),
            "recall": float(r),
        }

    summary = {
        "mean_iou": mean_iou(conf),
        "mean_dice": mean_dice(conf),
        "mean_precision": mean_precision(conf),
        "mean_recall": mean_recall(conf),
        "pixel_accuracy": correct / max(n_pixels, 1),
        "per_class": per_class,
        "n_pixels": float(n_pixels),
    }
    summary.update(small_damage_summary(small_conf))
    summary["legacy_small_damage_foreground_miou"] = summary["small_mean_iou"]
    if size_metrics is not None:
        summary["small_damage_v2"] = size_metrics.summary()
    if calibration:
        bins, matrices = np.stack(calibration), np.stack(image_confusions)
        summary["calibration"] = summarize_calibration(bins, matrices)
        summary["selective_prediction"] = selective_risk(bins, matrices)
        if fitter is not None:
            summary["temperature_crossfit"] = fitter.summarize(matrices, image_names)
        if per_image_path is not None:
            per_image_path.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(
                per_image_path,
                split="val2017",
                image_ids=image_ids,
                image_names=image_names,
                cm=matrices,
                bins=bins,
                sm=np.stack(legacy_confusions),
            )
    return summary


def examples_wanted(num_examples: int, written: int) -> bool:
    return written < num_examples


@torch.no_grad()
def write_examples(
    loader: torch.utils.data.DataLoader[Any],
    model: torch.nn.Module,
    device: torch.device,
    num_classes: int,
    num_examples: int,
    examples_dir: Path,
    label: str,
    flip_tta: bool = False,
    *,
    eval_size: int | str = 512,
) -> list[dict[str, Any]]:
    """Write montage images (original / GT / prediction / overlay) for a sample."""
    examples_dir.mkdir(parents=True, exist_ok=True)
    model.eval()
    written = 0
    if num_examples <= 0:
        return []
    for batch in loader:
        images = batch["image"].to(device)
        masks = batch["masks"]
        labels = batch["labels"]
        targets = aggregate_targets(masks, labels, num_classes).to(device)
        logits = evaluation_logits(
            images, batch.get("native"), eval_size, lambda x: predict_logits(model, x, flip_tta)
        )
        pred_classes = logits.argmax(dim=1).cpu()
        for i in range(images.shape[0]):
            if written >= num_examples:
                return []
            img_id = int(batch["image_id"][i])
            image_np = (images[i].cpu().permute(1, 2, 0).numpy() * 255).astype(np.uint8)
            gt = overlay_class_mask(image_np, targets[i].argmax(dim=0).cpu().numpy())
            pred = overlay_class_mask(image_np, pred_classes[i].numpy())
            both = overlay_class_mask(
                image_np,
                targets[i].argmax(dim=0).cpu().numpy(),
                pred_classes[i].numpy(),
            )
            montage = np.concatenate([np.hstack([image_np, gt]), np.hstack([pred, both])], axis=0)
            out = examples_dir / f"{label}_{img_id:06d}_{written:02d}.png"
            cv2.imwrite(str(out), cv2.cvtColor(montage, cv2.COLOR_RGB2BGR))
            written += 1
    return []


def overlay_class_mask(
    image: np.ndarray,
    gt: np.ndarray,
    pred: np.ndarray | None = None,
) -> np.ndarray:
    """Return a copy of `image` with class masks color-coded as an overlay.

    When `pred` is provided, ground truth is drawn as solid fill and prediction
    as colored edges, giving a single comparison overlay.
    """
    overlay = image.copy()
    if pred is None:
        for class_id, color in CLASS_COLORS.items():
            if class_id == 0:
                continue
            overlay[gt == class_id] = blend(overlay[gt == class_id], color, 0.6)
        return overlay
    for class_id, color in CLASS_COLORS.items():
        if class_id == 0:
            continue
        mask_gt = gt == class_id
        overlay[mask_gt] = blend(overlay[mask_gt], color, 0.55)
        edges = edge_of(pred == class_id)
        overlay[edges] = color
    return overlay


def blend(pixels: np.ndarray, color: tuple[int, int, int], alpha: float) -> np.ndarray:
    """Pixels (N,3) uint8 -> alpha-blend toward `color`."""
    blended = pixels.astype(np.float32) * (1.0 - alpha)
    blended += np.asarray(color, dtype=np.float32) * alpha
    return blended.astype(np.uint8)


def edge_of(mask: np.ndarray) -> np.ndarray:
    """Draw the boundary of a binary mask (dilate minus own pixels)."""
    kernel = np.ones((5, 5), np.uint8)
    return (cv2.dilate(mask.astype(np.uint8), kernel) - mask.astype(np.uint8)) > 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Phase 7 evaluation harness.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--data-root", type=Path, default=None)
    group.add_argument("--dataset", type=str, default=None, choices=["cardd", "cardd_v2"])
    parser.add_argument("--run-dir", required=True, type=Path, help="ml/experiments/<label>")
    parser.add_argument("--base", type=int, default=None, help="override base from checkpoint")
    parser.add_argument("--num-examples", type=int, default=8)
    parser.add_argument("--limit", type=int, default=None, help="limit images per split (dev)")
    parser.add_argument("--batch-size", type=int, default=2)
    advanced = parser.add_mutually_exclusive_group()
    advanced.add_argument("--multi-scale-tta", action="store_true")
    parser.add_argument("--ema-weights", action="store_true", help="plain restored archive EMA")
    advanced.add_argument(
        "--ema-multi-scale-tta",
        action="store_true",
        help="validation-only multiscale flip replay of the verified default hybrid EMA shadow",
    )
    advanced.add_argument(
        "--ema-all-four-ensemble",
        action="store_true",
        help="validation-only ensemble of the four verified controlled checkpoint EMA shadows",
    )
    advanced.add_argument("--ensemble", choices=ADOPTED_ENSEMBLES)
    parser.add_argument("--amp", action="store_true", help="CUDA FP16 inference for study replay")
    parser.add_argument("--eval-size", default="512", help="native or a multiple of 32")
    parser.add_argument("--save-per-image", action="store_true", help="validation only")
    temperatures = parser.add_mutually_exclusive_group()
    temperatures.add_argument("--temperature", type=float)
    temperatures.add_argument("--temperature-sidecar", type=Path)
    temperatures.add_argument("--fit-temperature", action="store_true", help="validation only")
    parser.add_argument("--member-temperatures", type=Path, help="JSON map by ensemble member")
    parser.add_argument("--output-dir", type=Path, help="override evaluation artefact directory")
    parser.add_argument("--split", choices=["val2017", "test2017"], default="val2017")
    parser.add_argument("--flip-tta", action=argparse.BooleanOptionalAction, default=None)
    args = parser.parse_args()
    if args.ema_multi_scale_tta and args.split != "val2017":
        parser.error("--ema-multi-scale-tta requires --split val2017")
    if args.ema_all_four_ensemble and args.split != "val2017":
        parser.error("--ema-all-four-ensemble requires --split val2017")
    if args.flip_tta and (
        args.multi_scale_tta
        or args.ema_multi_scale_tta
        or args.ensemble
        or args.ema_all_four_ensemble
    ):
        parser.error("Choose horizontal flip, multiscale flip, or an ensemble")
    return args


def load_ensemble(
    directory: Path,
    name: str,
    device: torch.device,
    *,
    restore_ema: bool = False,
    temperatures: dict[str, float] | None = None,
) -> tuple[SoftmaxEnsemble, list[dict[str, Any]]]:
    if temperatures is not None and set(temperatures) != set(ENSEMBLES[name]):
        raise ValueError("Member temperature keys must exactly match the ensemble")
    models: list[torch.nn.Module] = []
    members: list[dict[str, Any]] = []
    for label in ENSEMBLES[name]:
        path = directory / label / "best_checkpoint.pt"
        verify_checkpoint(path, label)
        data = torch.load(path, weights_only=True, map_location="cpu", mmap=True)
        arch = data["model_arch"]
        if arch == "resnet34_unet":
            model: torch.nn.Module = ResNet34UNet(pretrained=False)
        elif arch == "hybrid_segmentation":
            model = HybridSegmentation(pretrained=False)
        else:
            raise ValueError(f"Unexpected ensemble architecture: {arch}")
        config = data.get("config", {})
        normalize = config.get("imagenet_normalize", False)
        # Hash-pinned archived members all used the historical [0, 1] input.
        if normalize is not False or not isinstance(model, ResNet34UNet | HybridSegmentation):
            raise ValueError(f"Unexpected ImageNet normalisation for archived member {label}")
        model.encoder.imagenet_normalize = normalize
        temperature = checked_temperature(float(temperatures[label])) if temperatures else 1.0
        member = {
            "label": label,
            "checkpoint_sha256": CHECKPOINTS[label],
            "imagenet_normalize": normalize,
            "temperature": temperature,
            "weights_source": "restored_ema_shadow" if restore_ema else "checkpoint_model_state",
        }
        if restore_ema:
            member["ema_shadow_tensors"] = restore_ema_shadow(model, data)
        else:
            model.load_state_dict(data["model_state"], strict=True)
        members.append(member)
        models.append(model.to(device))
    return SoftmaxEnsemble(models, [item["temperature"] for item in members]), members


def main() -> None:
    args = parse_args()
    if args.eval_size != "native":
        if not args.eval_size.isdigit() or int(args.eval_size) < 32 or int(args.eval_size) % 32:
            raise SystemExit("--eval-size must be native or a positive multiple of 32")
        args.eval_size = int(args.eval_size)
    if args.fit_temperature and args.split != "val2017":
        raise SystemExit("--fit-temperature is restricted to validation")
    if args.save_per_image and args.split != "val2017":
        raise SystemExit("--save-per-image is restricted to validation")
    temperature = 1.0 if args.temperature is None else args.temperature
    calibration_sidecar: dict[str, Any] = {}
    if args.temperature_sidecar:
        calibration_sidecar = json.loads(args.temperature_sidecar.read_text())
        temperature = calibration_sidecar["temperature"]
    temperature = checked_temperature(float(temperature))
    member_temperatures = (
        json.loads(args.member_temperatures.read_text()) if args.member_temperatures else None
    )
    args.data_root = resolve_data_root(
        str(args.data_root) if args.data_root else None, args.dataset
    )
    run_dir = _REPO_ROOT / "ml" / "experiments" / args.run_dir.name
    if not run_dir.exists() and not args.run_dir.is_absolute():
        raise SystemExit(f"run dir not found: {args.run_dir}")
    run_dir = args.run_dir if args.run_dir.is_absolute() else run_dir
    ckpt_path = run_dir / "best_checkpoint.pt"
    if not ckpt_path.exists():
        raise SystemExit(f"missing checkpoint: {ckpt_path}")

    multiscale = args.multi_scale_tta or args.ema_multi_scale_tta
    ensemble = "all_four" if args.ema_all_four_ensemble else args.ensemble
    weights_source = "checkpoint_model_state"
    examples_dir = args.output_dir or run_dir / "evaluation"
    if args.ema_multi_scale_tta:
        if run_dir.name != DEFAULT:
            raise SystemExit(f"EMA multiscale replay requires the verified {DEFAULT} checkpoint")
        verify_checkpoint(ckpt_path, DEFAULT)
        weights_source = "restored_ema_shadow"
        examples_dir = args.output_dir or (run_dir.parent / f"analysis_{DEFAULT}_ema_multiscale")
        out = examples_dir / "evaluation_summary.json"
        if out.is_file():
            previous = json.loads(out.read_text(encoding="utf-8"))
            if (
                previous.get("weights_source") != weights_source
                or previous.get("tta_mode") != "multiscale_flip"
            ):
                raise SystemExit("Choose a separate --output-dir for the EMA multiscale results")

    if args.multi_scale_tta:
        if run_dir.name not in ADOPTED_MULTISCALE:
            raise SystemExit("Multiscale replay is limited to validated historical checkpoints")
        verify_checkpoint(ckpt_path, run_dir.name)
    if args.ema_weights:
        if run_dir.name not in CHECKPOINTS or ensemble or multiscale:
            raise SystemExit(
                "--ema-weights requires one verified legacy archive without multiscale"
            )
        verify_checkpoint(ckpt_path, run_dir.name)
        weights_source = "restored_ema_shadow"
        examples_dir = args.output_dir or (run_dir.parent / f"analysis_{run_dir.name}_ema_plain")
    if member_temperatures is not None and not ensemble:
        raise SystemExit("--member-temperatures requires an ensemble")
    if ensemble and run_dir.name != DEFAULT:
        raise SystemExit(f"Use {DEFAULT} as the ensemble reference run")
    if args.ema_all_four_ensemble:
        weights_source = "restored_ema_shadows"
        examples_dir = args.output_dir or (run_dir.parent / "analysis_all_four_ema_ensemble")
        out = examples_dir / "evaluation_summary.json"
        if out.is_file():
            previous = json.loads(out.read_text(encoding="utf-8"))
            if (
                previous.get("weights_source") != weights_source
                or previous.get("ensemble") != ensemble
            ):
                raise SystemExit("Choose a separate --output-dir for the all-four EMA results")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if args.amp and device.type != "cuda":
        raise SystemExit("--amp requires CUDA")
    probe = CarddInstanceSegDataset(args.data_root, "val2017", limit=1)
    num_classes = max(probe.category_ids()) + 1
    restore_single_ema = args.ema_multi_scale_tta or args.ema_weights
    ema_shadow_tensors = None
    members: list[dict[str, Any]] = []
    model: torch.nn.Module
    if ensemble:
        model, members = load_ensemble(
            run_dir.parent,
            ensemble,
            device,
            restore_ema=args.ema_all_four_ensemble,
            temperatures=member_temperatures,
        )
        flip_tta = False
        if not args.ema_all_four_ensemble:
            weights_source = "ensemble_member_model_states"
    else:
        ckpt = torch.load(
            ckpt_path,
            map_location="cpu" if restore_single_ema else device,
            weights_only=restore_single_ema,
        )
        base = args.base if args.base is not None else int(ckpt.get("base", 32))

        arch = ckpt.get("model_arch") or "cardd_unet"
        if arch in ("resnet34_unet", "baseline"):
            model = ResNet34UNet(num_classes=num_classes, pretrained=False).to(device)
        elif arch == SEGFORMER_ARCH:
            model = SegFormerB1(num_classes).to(device)
        elif arch in ("cardd_hybrid",):
            model = CarddHybrid(num_classes=num_classes, base=base).to(device)
        elif arch in ("hybrid_segmentation", "hybrid"):
            model = HybridSegmentation(num_classes=num_classes, pretrained=False).to(device)
        else:
            model = CarddUNet(num_classes=num_classes, base=base).to(device)
        if restore_single_ema:
            ema_shadow_tensors = restore_ema_shadow(model, ckpt)
        else:
            model.load_state_dict(ckpt["model_state"])
        config = ckpt.get("config", {})
        if isinstance(model, ResNet34UNet | HybridSegmentation):
            model.encoder.imagenet_normalize = config.get("imagenet_normalize", False)
        flip_tta = config.get("flip_tta", False) if args.flip_tta is None else args.flip_tta

    if multiscale:
        model = MultiscaleFlip(model)
        flip_tta = False
    tta_mode = "multiscale_flip" if multiscale else "flip" if flip_tta else "plain"

    threshold = quantile_area(0.25, str(args.data_root))  # train-split p25
    slice_ = SmallDamageSlice(threshold)
    p75 = quantile_area(0.75, str(args.data_root))

    results: dict[str, Any] = {
        "git_revision": git_revision(),
        "checkpoint": str(ckpt_path),
        "dataset_version": dataset_version(args.data_root),
        "small_damage_threshold_px512": threshold,
        "device": str(device),
    }
    mode_info = {
        "flip_tta": flip_tta,
        "tta_mode": tta_mode,
        "tta_scales": MULTISCALE_SCALES if multiscale else None,
        "weights_source": weights_source,
        "ensemble": ensemble,
        "amp": args.amp,
        "batch_size": args.batch_size,
        "eval_size": args.eval_size,
        "temperature": temperature,
        "temperature_sidecar": str(args.temperature_sidecar) if args.temperature_sidecar else None,
    }
    if ema_shadow_tensors is not None:
        mode_info["ema_shadow_tensors"] = ema_shadow_tensors
        mode_info["checkpoint_sha256"] = CHECKPOINTS[run_dir.name]
    if members:
        mode_info["ensemble_members"] = members
    if args.ema_all_four_ensemble:
        mode_info["prior_validation_comparison"] = {
            "reference": "default_hybrid_ema_multiscale",
            "metric": "foreground_miou",
            "verdict": "within_noise",
            "report": "docs/review/all_four_ema_ensemble.md",
        }
    if args.fit_temperature or calibration_sidecar.get("checkpoint_sha256"):
        with ckpt_path.open("rb") as stream:
            checkpoint_digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if calibration_sidecar and calibration_sidecar["checkpoint_sha256"] != checkpoint_digest:
            raise ValueError("Temperature sidecar was fitted for a different checkpoint")
    else:
        checkpoint_digest = None
    recorded_mode = calibration_sidecar.get("evaluation_mode", {})
    for key in ("weights_source", "tta_mode", "ensemble", "eval_size", "ensemble_members"):
        if key in recorded_mode and recorded_mode[key] != mode_info.get(key):
            raise ValueError(f"Temperature sidecar was fitted for a different {key}")
    results.update(mode_info)
    for split in (args.split,):
        ds = CarddInstanceSegDataset(
            args.data_root, split, limit=args.limit, include_native=args.eval_size == "native"
        )
        loader = torch.utils.data.DataLoader(
            ds, batch_size=args.batch_size, shuffle=False, num_workers=0, collate_fn=collate_seg
        )
        areas = instance_areas_by_image_id(args.data_root, split)
        with torch.autocast(device.type, enabled=args.amp, dtype=torch.float16):
            summary = evaluate_split(
                loader,
                model,
                device,
                num_classes,
                slice_,
                areas,
                flip_tta,
                size_metrics=SizeMetrics(threshold, p75),
                eval_size=args.eval_size,
                per_image_path=(
                    examples_dir / "val2017_per_image.npz" if args.save_per_image else None
                ),
                temperature=temperature,
                crossfit=args.fit_temperature,
            )
            write_examples(
                loader,
                model,
                device,
                num_classes,
                args.num_examples,
                examples_dir,
                split,
                flip_tta,
                eval_size=args.eval_size,
            )
        summary.update(mode_info, n_images=float(len(ds)))
        results[split] = summary
        if args.fit_temperature:
            examples_dir.mkdir(parents=True, exist_ok=True)
            fit = summary["temperature_crossfit"]
            sidecar = {
                "temperature": fit["full_validation_temperature"],
                "fit": "full validation after split-half cross-fit",
                "checkpoint": str(ckpt_path),
                "checkpoint_sha256": checkpoint_digest,
                "evaluation_mode": mode_info,
                "validation_size": len(ds),
            }
            (examples_dir / "temperature.json").write_text(
                json.dumps(sidecar, indent=2) + "\n", encoding="utf-8"
            )

    out = examples_dir / "evaluation_summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.is_file() and not (restore_single_ema or args.ema_all_four_ensemble):
        previous = json.loads(out.read_text(encoding="utf-8"))
        other = "test2017" if args.split == "val2017" else "val2017"
        if other in previous:
            results[other] = previous[other]
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"threshold p25px={threshold:.0f}")
    for split in (args.split,):
        r = results[split]
        print(
            f"{split}: mIoU={r['mean_iou']:.4f} mDice={r['mean_dice']:.4f} "
            f"mPrec={r['mean_precision']:.4f} mRec={r['mean_recall']:.4f} "
            f"pxAcc={r['pixel_accuracy']:.4f} smallIoU={r['small_mean_iou']:.4f} "
            f"smallRec={r['small_mean_recall']:.4f}"
        )
    print(f"summary -> {out}")

    # Additive: mirror key eval metrics into run_record.json for easier comparison.
    run_record_path = run_dir / "run_record.json"
    if run_dir.name.startswith("c2_") and run_record_path.exists():
        record = json.loads(run_record_path.read_text(encoding="utf-8"))
        if isinstance(record, dict):
            evaluation = record.get("evaluation")
            if not isinstance(evaluation, dict):
                evaluation = {}
            evaluation["dataset_version"] = results.get("dataset_version")
            for split in (args.split,):
                split_result = results.get(split)
                if isinstance(split_result, dict):
                    alternate = (
                        args.output_dir is not None
                        or args.eval_size != 512
                        or temperature != 1.0
                        or multiscale
                        or ensemble is not None
                    )
                    destination = evaluation
                    if alternate:
                        destination = evaluation.setdefault("modes", {}).setdefault(
                            str(examples_dir), {}
                        )
                    destination[split] = {
                        **mode_info,
                        "small_damage_v2": split_result.get("small_damage_v2"),
                        "selective_prediction": split_result.get("selective_prediction"),
                        "foreground_miou": split_result.get("mean_iou"),
                        "foreground_mdice": split_result.get("mean_dice"),
                        "small_damage_foreground_miou": split_result.get("small_mean_iou"),
                        "small_damage_foreground_mdice": split_result.get("small_mean_dice"),
                        "small_damage_threshold_px512": threshold,
                        "calibration": split_result.get("calibration"),
                        "flip_tta": split_result.get("flip_tta"),
                        "tta_mode": split_result.get("tta_mode"),
                        "tta_scales": split_result.get("tta_scales"),
                        "weights_source": split_result.get("weights_source"),
                        "ensemble": split_result.get("ensemble"),
                        "amp": split_result.get("amp"),
                    }
            record["evaluation"] = evaluation
            run_record_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
            print(f"run record updated -> {run_record_path}")


if __name__ == "__main__":
    main()
