"""Five exploratory CarDD trials for Colab. See ADR 0017 for the budget."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, replace
from pathlib import Path

import torch

from ml.models.segformer import SEGFORMER_ARCH
from ml.training.train import (
    TrainingConfig,
    git_revision,
    register_result,
    run_training,
)

STUDY_ID = "c2_tune_segformer_b1_v1"
EXPERIMENTS = Path(__file__).resolve().parents[1] / "experiments"


def record_is_complete(config: TrainingConfig, record: dict[str, object], revision: str) -> bool:
    cfg = record.get("config")
    if cfg != asdict(config) or record.get("git_revision") != revision:
        return False
    epochs = record.get("epochs_detail")
    if not isinstance(epochs, list) or len(epochs) != config.epochs:
        return False
    best = record.get("best_val_foreground_miou")
    if (
        not isinstance(best, int | float)
        or not math.isfinite(float(best))
        or not 0.0 <= float(best) <= 1.0
    ):
        return False
    best_epoch = record.get("best_epoch")
    return isinstance(best_epoch, int) and 0 <= best_epoch < config.epochs


def trial_configs(data_root: Path) -> dict[str, TrainingConfig]:
    reference = TrainingConfig(
        data_root=str(data_root.resolve()),
        model_arch=SEGFORMER_ARCH,
        pretrained_path="weights/mit-b1",
        sweep_id=STUDY_ID,
        seed=42,
        epochs=4,
        warmup_epochs=1,
        train_limit=512,
        class_sampling=False,
        batch_size=4,
        grad_accum=1,
        checkpoint_every=0,
        lr_backbone=1e-4,
        lr_head=3e-4,
        weight_decay=1e-4,
        dice_weight=0.5,
        train_size=512,
    )
    recipes = {
        "reference": reference,
        "lower_lr": replace(reference, lr_backbone=5e-5, lr_head=1.5e-4),
        "higher_decay": replace(reference, weight_decay=1e-3),
        "more_dice": replace(reference, dice_weight=0.7),
        "smaller_input": replace(reference, train_size=384),
    }
    return {
        name: replace(config, sweep_trial=name, experiment_label=f"{STUDY_ID}_{name}_seed42")
        for name, config in recipes.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    args = parser.parse_args()
    if not torch.cuda.is_available():
        parser.error("Select a Colab GPU runtime before launching the sweep.")
    scores: dict[str, float] = {}
    revision = git_revision()
    for name, config in trial_configs(args.data_root).items():
        directory = EXPERIMENTS / config.experiment_label
        record_path = directory / "run_record.json"
        checkpoint_path = directory / "best_checkpoint.pt"
        needs_run = True
        if record_path.exists():
            record = json.loads(record_path.read_text(encoding="utf-8"))
            if record.get("config") != asdict(config) or record.get("git_revision") != revision:
                raise ValueError(
                    f"Existing trial has a different recipe or source revision: {directory}"
                )
            needs_run = not (
                record_is_complete(config, record, revision) and checkpoint_path.is_file()
            )
            if needs_run:
                print(
                    f"Rerunning incomplete/interrupted trial: {config.experiment_label}", flush=True
                )
        if not record_path.exists():
            print(f"Starting {config.experiment_label}", flush=True)
        if needs_run:
            run_training(config)
            record = json.loads(record_path.read_text(encoding="utf-8"))
        if not record_is_complete(config, record, revision):
            raise ValueError(f"Incomplete trial record after run: {directory}")
        if not checkpoint_path.is_file():
            raise FileNotFoundError(f"Missing best checkpoint for {config.experiment_label}")
        # best checkpoint must load (prevents reusing truncated/corrupt files)
        torch.load(checkpoint_path, map_location="cpu", weights_only=False)
        score = float(record["best_val_foreground_miou"])
        # Recover the registry entry if Drive disconnected after saving the run record.
        register_result(EXPERIMENTS / "registry.json", record)
        scores[name] = score
    print("Exploratory trials ranked by best validation foreground mIoU")
    for name in sorted(scores, key=scores.__getitem__, reverse=True):
        print(f"{name:16} {scores[name]:.6f}")


if __name__ == "__main__":
    main()
