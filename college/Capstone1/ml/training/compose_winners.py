"""Compose screen winners that passed paired validation against a fixed hybrid control."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from ml.evaluation.paired import grade
from ml.training.colab_runs import HYBRID_CONTROL, PLAN


def compose(comparison: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    if comparison["reference_label"] not in {HYBRID_CONTROL, "c2_abl_reference_seed42"}:
        raise ValueError("Screens must use the fixed hybrid seed-42 reference")
    options: dict[str, list[str]] = {}
    winners = []
    rows = comparison["comparisons"]
    ranked = sorted(
        (label for label in plan["hybrid_priority"] if label in rows),
        key=lambda label: rows[label]["overall"]["delta"],
        reverse=True,
    )
    for label in ranked:
        row = rows[label]
        if row.get("verdict") != "ADOPT" or grade(row["folds"], row["overall"]) != "ADOPT":
            continue
        trial: dict[str, list[str]] = {}
        flag = ""
        for token in plan["trials"][label]:
            if token.startswith("--"):
                flag = token
                trial[flag] = []
            else:
                trial[flag].append(token)
        conflicts = any(key in options and options[key] != value for key, value in trial.items())
        conflicting_qa = "--override-action" in trial and "--override-action" in options
        if conflicts or conflicting_qa or all(options.get(k) == v for k, v in trial.items()):
            continue
        options.update(trial)
        winners.append(label)
    if not winners:
        raise ValueError("No eligible screening arm passed the noise rule")
    return {
        "selection": "paired_validation_screen",
        "reference": comparison["reference_label"],
        "winners": winners,
        "flags": [token for option, values in options.items() for token in (option, *values)],
        "n_comparisons": comparison["n_comparisons"],
        "family_wise_corrected": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparison", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = compose(json.loads(args.comparison.read_text()), json.loads(PLAN.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(args.output)


if __name__ == "__main__":
    main()
