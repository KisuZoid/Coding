"""Time one full CarDD training epoch per architecture on Colab."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

from ml.training.colab_runs import EXPERIMENTS, MODELS, command


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("colab_timing.json"))
    parser.add_argument("--batch-size", type=int, choices=(2, 4), default=4)
    parser.add_argument("--print", action="store_true", help="print commands without training")
    args = parser.parse_args()
    rows = {}
    for model in MODELS:
        label = f"smoke_c2_full_epoch_{model}_b{args.batch_size}"
        flags = command(f"c2_{model}_seed42", 1)
        flags.extend(
            (
                "--label",
                label,
                "--batch-size",
                str(args.batch_size),
                "--grad-accum",
                str(4 // args.batch_size),
                "--checkpoint-every",
                "0",
                "--skip-nonfinite",
            )
        )
        argv = [sys.executable, "-m", "ml.training.train", *flags]
        if args.print:
            print(shlex.join(argv))
            continue
        subprocess.run(argv, check=True)
        record = json.loads((EXPERIMENTS / label / "run_record.json").read_text())
        epoch = record["epochs_detail"][0]
        rows[model] = {
            "seconds_per_epoch": epoch["elapsed_secs"],
            "peak_allocated_mb": record["peak_vram_mb"],
            "peak_reserved_mb": record["peak_reserved_mb"],
            "nonfinite_batches": record["nonfinite_batches"],
        }
        print(model, rows[model])
    if args.print:
        return
    baseline, hybrid, segformer = [rows[model]["seconds_per_epoch"] for model in MODELS]
    plan = json.loads(Path(__file__).with_name("ablation_plan.json").read_text())
    # Use upper epoch budgets; early stops and screen omissions reduce actual time.
    estimates = {
        "controlled": 60 * 3 * (baseline + hybrid + segformer) / 3600,
        "screens_capped": 60 * (len(plan["hybrid_priority"]) * hybrid + 3 * baseline) / 3600,
        "compose_and_repeat": 60
        * (baseline + hybrid + segformer + 2 * max(baseline, hybrid, segformer))
        / 3600,
        "optional_sweep_only_conservative": 4 * 5 * segformer / 3600,
    }
    result = {
        "projection": "ESTIMATE",
        "batch_size": args.batch_size,
        "amp": True,
        "models": rows,
        "projected_hours": estimates,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"ESTIMATE -> {args.output}")


if __name__ == "__main__":
    main()
