"""Print, start, or resume one configured Colab run."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

PLAN = Path(__file__).with_name("ablation_plan.json")
EXPERIMENTS = Path("ml/experiments")
MODELS = ("baseline", "hybrid", "segformer_b1")


def command(label: str, epochs: int) -> list[str]:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if label in plan["trials"]:
        return [*plan["base"], *plan["trials"][label], "--label", label]
    for model in MODELS:
        for arm in ("controlled", "improved", "external", "dry"):
            for seed in (42, 1337, 2024):
                expected = (
                    f"c2_{model}_seed{seed}"
                    if arm == "controlled"
                    else f"smoke_c2_dry_{model}_seed{seed}"
                    if arm == "dry"
                    else f"c2_{arm}_{model}_seed{seed}"
                )
                if expected != label:
                    continue
                dataset = "cardd" if arm in {"controlled", "dry"} else "cardd_v2"
                data_args = ["--dataset", dataset]
                if arm == "external":
                    data_args = ["--data-root", "datasets/cardd_v2_external"]
                weights = (
                    "weights/mit-b1" if model == "segformer_b1" else "weights/resnet34-b627a593.pth"
                )
                flags = []
                if arm == "improved":
                    flags = [
                        "--strong-augmentation",
                        "--small-damage-sampling",
                        "--train-size",
                        "544",
                    ]
                if arm == "dry":
                    flags = ["--train-limit", "16", "--val-limit", "8", "--checkpoint-every", "0"]
                return [
                    *data_args,
                    "--model",
                    model,
                    "--label",
                    label,
                    "--seed",
                    str(seed),
                    "--epochs",
                    str(1 if arm == "dry" else epochs),
                    "--batch-size",
                    "4",
                    "--grad-accum",
                    "1",
                    "--pretrained-path",
                    weights,
                    *flags,
                ]
    raise ValueError(f"Unknown configured label {label!r}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--print", dest="show", action="store_true")
    args = parser.parse_args()
    flags = command(args.label, args.epochs)
    if args.resume is not None:
        if args.resume.resolve().parent != (EXPERIMENTS / args.label).resolve():
            parser.error("Resume checkpoint must belong to the selected experiment")
        flags.extend(["--resume", str(args.resume)])
    argv = [sys.executable, "-m", "ml.training.train", *flags]
    if args.show:
        print(shlex.join(argv))
    elif (EXPERIMENTS / args.label / "run_record.json").is_file():
        print(f"Completed: {args.label}")
    else:
        subprocess.run(argv, check=True)


if __name__ == "__main__":
    main()
