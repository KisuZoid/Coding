"""Print, start, or resume one configured Colab run."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

from ml.training.label_overrides import read_overrides

PLAN = Path(__file__).with_name("ablation_plan.json")
EXPERIMENTS = Path("ml/experiments")
MODELS = ("baseline", "hybrid", "segformer_b1")
SEEDS = (42, 1337, 2024)
HYBRID_CONTROL = "c2_hybrid_seed42"


def command(label: str, epochs: int, composition: Path | None = None) -> list[str]:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if label in plan["trials"]:
        flags = [*plan["base"], *plan["trials"][label], "--label", label, "--epochs", str(epochs)]
        if label.startswith("c2_abl_baseline_"):
            flags.extend(("--model", "baseline"))
        return flags
    for model in MODELS:
        for arm in ("controlled", "improved", "external", "dry"):
            for seed in SEEDS:
                expected = (
                    f"c2_{model}_seed{seed}"
                    if arm == "controlled"
                    else f"smoke_c2_dry_{model}_seed{seed}"
                    if arm == "dry"
                    else f"c2_{arm}_{model}_seed{seed}"
                )
                if expected != label:
                    continue
                dataset = "cardd"
                data_args = ["--dataset", dataset]
                if arm == "external":
                    data_args = ["--data-root", "datasets/cardd_v2_external"]
                weights = (
                    "weights/mit-b1" if model == "segformer_b1" else "weights/resnet34-b627a593.pth"
                )
                flags = []
                if arm == "improved":
                    if composition is None:
                        raise ValueError("Improved runs require --composition from compose_winners")
                    recipe = json.loads(composition.read_text())
                    if recipe.get("selection") != "paired_validation_screen" or not recipe.get(
                        "winners"
                    ):
                        raise ValueError("Composition must record one or more screening winners")
                    flags = recipe["flags"]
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
    parser.add_argument("label", nargs="?")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--composition", type=Path)
    parser.add_argument("--batch-size", type=int, choices=(2, 4))
    parser.add_argument("--skip-nonfinite", action="store_true")
    parser.add_argument("--patience", type=int, default=10)
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--print", dest="show", action="store_true")
    args = parser.parse_args()
    if args.list:
        plan = json.loads(PLAN.read_text())
        for model in MODELS:
            for seed in SEEDS:
                print(f"c2_{model}_seed{seed}")
        print(*plan["trials"], sep="\n")
        print(
            "Additional templates: c2_improved_<model>_seed<seed> (requires --composition), "
            "c2_external_<model>_seed<seed>, smoke_c2_dry_<model>_seed<seed>"
        )
        return
    if args.label is None:
        parser.error("provide a run label or --list")
    flags = command(args.label, args.epochs, args.composition)
    if args.batch_size:
        flags.extend(
            ("--batch-size", str(args.batch_size), "--grad-accum", str(4 // args.batch_size))
        )
    flags.extend(("--patience", str(args.patience)))
    if args.skip_nonfinite:
        flags.append("--skip-nonfinite")
    if "--override-action" in flags and not args.show:
        path = Path(flags[flags.index("--label-overrides") + 1])
        action = flags[flags.index("--override-action") + 1]
        if not any(row["action"] == action for row in read_overrides(path, "train2017").values()):
            parser.error(f"No human review entries for {action}; populate {path} first")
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
