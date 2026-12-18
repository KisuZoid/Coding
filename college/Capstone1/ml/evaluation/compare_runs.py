"""Compare Capstone1/Capstone2 run records and evaluation summaries."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean, pstdev
from typing import Any

import numpy as np

from ml.evaluation.paired import FOLD_SEED, REPS, grade, paired

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS = REPO_ROOT / "ml" / "experiments"


def _load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return data


def _maybe(path: Path) -> dict[str, Any] | None:
    return _load_json(path) if path.exists() else None


def collect_run(run_dir: Path) -> dict[str, Any]:
    record = _load_json(run_dir / "run_record.json")
    eval_summary = _maybe(run_dir / "evaluation" / "evaluation_summary.json")
    cfg = record.get("config", {}) if isinstance(record.get("config"), dict) else {}
    label = run_dir.name
    if label.startswith(("c2_abl_", "c2_tune_")):
        arm = cfg.get("sweep_trial") or label.split("_seed")[0]
    elif label.startswith(("c2_improved_", "c2_external_")):
        arm = label.split("_")[1]
    elif label.startswith("smoke_"):
        arm = "smoke"
    else:
        arm = "capstone2_control" if label.startswith("c2_") else "capstone1"
    row: dict[str, Any] = {
        "run": label,
        "arm": arm,
        "model_arch": record.get("model_arch") or cfg.get("model_arch"),
        "dataset_version": record.get("dataset_version")
        or cfg.get("dataset")
        or record.get("dataset"),
        "seed": cfg.get("seed"),
        "status": record.get("status", "RECORDED"),
        "best_val_foreground_miou": record.get("best_val_foreground_miou"),
        "best_epoch": record.get("best_epoch"),
        "flip_tta": cfg.get("flip_tta"),
    }
    training_val = record.get("validation_best")
    if training_val is None:
        training_val = next(
            (
                epoch.get("val")
                for epoch in record.get("epochs_detail", [])
                if epoch.get("epoch") == record.get("best_epoch")
            ),
            {},
        )
    if isinstance(training_val, dict):
        row["val2017_fg_miou"] = training_val.get("mean_iou", training_val.get("foreground_miou"))
        row["val2017_fg_mdice"] = training_val.get(
            "mean_dice", training_val.get("foreground_mdice")
        )
        row["val2017_small_fg_miou"] = training_val.get("small_mean_iou")
        row["val2017_per_class_iou"] = training_val.get("per_class")
        row["val2017_calibration"] = training_val.get("calibration")
        row["val2017_small_damage_v2"] = training_val.get("small_damage_v2")
    if eval_summary:
        for split in ("val2017", "test2017"):
            split_data = eval_summary.get(split)
            if not isinstance(split_data, dict):
                continue
            row[f"{split}_fg_miou"] = split_data.get("mean_iou", split_data.get("foreground_miou"))
            row[f"{split}_fg_mdice"] = split_data.get(
                "mean_dice", split_data.get("foreground_mdice")
            )
            row[f"{split}_small_fg_miou"] = split_data.get(
                "small_mean_iou", split_data.get("small_damage_foreground_miou")
            )
            row[f"{split}_calibration"] = split_data.get("calibration")
            row[f"{split}_small_damage_v2"] = split_data.get("small_damage_v2")
            row[f"{split}_flip_tta"] = split_data.get("flip_tta", row["flip_tta"])
            row[f"{split}_per_class_iou"] = split_data.get(
                "per_class", split_data.get("per_class_iou")
            )
    return row


def summarize(rows: list[dict[str, Any]], group_by: list[str]) -> list[dict[str, Any]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        key = tuple(row.get(k) for k in group_by)
        groups.setdefault(key, []).append(row)
    out = []
    for key, items in sorted(groups.items(), key=lambda kv: str(kv[0])):
        vals = [
            float(i["best_val_foreground_miou"])
            for i in items
            if i.get("best_val_foreground_miou") is not None
        ]
        summary: dict[str, Any] = {k: v for k, v in zip(group_by, key, strict=True)}
        summary["n"] = len(items)
        summary["runs"] = [i["run"] for i in items]
        if vals:
            summary["best_val_fg_miou_mean"] = mean(vals)
            summary["best_val_fg_miou_range"] = [min(vals), max(vals)]
            summary["seed_scores"] = {
                str(item["seed"]): item["best_val_foreground_miou"]
                for item in items
                if item["seed"] is not None and item["best_val_foreground_miou"] is not None
            }
            summary["best_val_fg_miou_std"] = pstdev(vals) if len(vals) > 1 else 0.0
        out.append(summary)
    return out


def _read_counts(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    with np.load(path, allow_pickle=False) as archive:
        if str(archive["split"]) != "val2017":
            raise ValueError(f"Expected validation counts in {path}")
        names, identities, counts = archive["image_names"], archive["image_ids"], archive["cm"]
    if (
        counts.shape != (len(names), 7, 7)
        or len(names) < 2
        or len(names) != len(identities)
        or len(set(names)) != len(names)
        or len(set(identities)) != len(identities)
        or (counts < 0).any()
        or not np.issubdtype(counts.dtype, np.integer)
    ):
        raise ValueError(f"Invalid per-image confusion matrices in {path}")
    order = np.argsort(names)
    return names[order], identities[order], counts[order]


def pair_counts(reference: Path, candidate: Path) -> dict[str, Any]:
    ref_names, ref_ids, baseline = _read_counts(reference)
    cand_names, cand_ids, result = _read_counts(candidate)
    if (
        not np.array_equal(ref_names, cand_names)
        or not np.array_equal(ref_ids, cand_ids)
        or not np.array_equal(baseline.sum(2), result.sum(2))
    ):
        raise ValueError("Paired comparison requires the same validation images and truth counts")
    halves = np.array_split(np.random.default_rng(FOLD_SEED).permutation(len(baseline)), 2)
    folds = [
        paired(result[ids], baseline[ids], FOLD_SEED + index)
        for index, ids in enumerate(reversed(halves))
    ]
    overall = paired(result, baseline, FOLD_SEED + 2)
    verdict = grade(folds, overall)
    return {
        "reference": str(reference),
        "candidate": str(candidate),
        "n_images": len(baseline),
        "folds": folds,
        "overall": overall,
        "verdict": verdict,
        "interpretation": {"ADOPT": "outside noise", "NOISE": "within noise", "HARMFUL": "harmful"}[
            verdict
        ],
    }


def run_counts(label: str) -> Path:
    path = Path(label)
    if path.is_file():
        return path
    if not path.is_dir():
        path = EXPERIMENTS / label
    return path / "evaluation" / "val2017_per_image.npz"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="*", help="Run dirs or names under ml/experiments")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--accuracy-study", type=Path, help="cross-fitted local accuracy summary")
    parser.add_argument(
        "--pair",
        nargs="+",
        metavar="RUN",
        help="reference followed by one or more run directories or NPZ paths",
    )
    parser.add_argument("--output", type=Path, help="write paired JSON to this path")
    args = parser.parse_args()
    if args.pair:
        if len(args.pair) < 2:
            parser.error("--pair requires a reference and at least one candidate")
        reference, *candidates = args.pair
        comparisons = {
            label: pair_counts(run_counts(reference), run_counts(label)) for label in candidates
        }
        result = {
            "reference_label": reference,
            "comparisons": comparisons,
            "n_comparisons": len(comparisons),
            "bootstrap_reps": REPS,
            "fold_seed": FOLD_SEED,
            "family_wise_corrected": False,
        }
        serialized = json.dumps(result, indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(serialized + "\n", encoding="utf-8")
        print(serialized)
        return
    run_dirs = [Path(r) if Path(r).exists() else EXPERIMENTS / r for r in args.runs]
    if not run_dirs:
        run_dirs = sorted(
            p
            for p in EXPERIMENTS.iterdir()
            if (p / "run_record.json").exists() and not p.name.startswith("smoke_")
        )
    rows = [collect_run(p) for p in run_dirs]
    grouped = summarize(rows, ["arm", "model_arch", "dataset_version"])
    payload: dict[str, Any] = {
        "runs": rows,
        "by_model_dataset": grouped,
        "notes": [
            "Foreground metrics exclude background.",
            "Capstone1 vs Capstone2 and CarDD-only vs cardd_v2 must be compared separately.",
            "No superiority claim from two seeds; report mean/std only as observed values.",
        ],
    }
    study = _load_json(args.accuracy_study) if args.accuracy_study else {}
    if study:
        payload["accuracy_study"] = study
    if args.markdown:
        print("| Arm | Architecture | Dataset | Runs | Validation foreground mIoU mean ± SD |")
        print("| --- | --- | --- | ---: | ---: |")
        for row in grouped:
            score = row.get("best_val_fg_miou_mean")
            display = "—" if score is None else f"{score:.4f} ± {row['best_val_fg_miou_std']:.4f}"
            print(
                f"| {row['arm']} | {row['model_arch']} | {row['dataset_version']} | "
                f"{row['n']} | {display} |"
            )
        print()
        print("| Run | Validation mDice | Small-damage mIoU | Per-class validation IoU |")
        print("| --- | ---: | ---: | --- |")
        for row in rows:
            values = row.get("val2017_per_class_iou") or {}
            scores = ", ".join(
                f"{k}={v['iou'] if isinstance(v, dict) else v:.4f}"
                for k, v in sorted(values.items())
                if k != "0"
            )
            dice = row.get("val2017_fg_mdice")
            small = row.get("val2017_small_fg_miou")
            print(
                f"| {row['run']} | {dice if dice is not None else '—'} | "
                f"{small if small is not None else '—'} | {scores or '—'} |"
            )
        if study:
            print("\n| Intervention | Held-out pooled delta | Paired 95% CI | Verdict |")
            print("| --- | ---: | ---: | --- |")
            for name, result in study["interventions"].items():
                effect = result["overall"]
                lo, hi = effect["ci95"]
                verdict = "within noise" if result["verdict"] == "NOISE" else result["verdict"]
                print(f"| {name} | {effect['delta']:+.4f} | [{lo:+.4f}, {hi:+.4f}] | {verdict} |")
            print("\n| Output | Flip TTA | ECE | Confidence/IoU Pearson r |")
            print("| --- | --- | ---: | ---: |")
            for name, example in study["metrics"].items():
                calibration = example["calibration"]
                tta = name.endswith(("_flip", "_multi"))
                ece = calibration["ece_15"]
                corr = calibration["image_confidence_iou_pearson"]
                print(f"| {name} | {tta} | {ece:.4f} | {corr:.4f} |")
    else:
        print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
