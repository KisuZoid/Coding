"""Cross-fit the inference candidates and report paired image bootstrap intervals."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from ml.evaluation.accuracy_followup import AREAS, BIASES, THRESHOLDS
from ml.evaluation.accuracy_study import OUTPUT, RUNS
from ml.evaluation.calibration import summarize_calibration
from ml.evaluation.capstone1_checkpoints import CHECKPOINTS, DEFAULT, ENSEMBLES

REPS = 1000
FOLD_SEED = 2024


def foreground_iou(confusion: np.ndarray) -> np.ndarray:
    tp = np.diagonal(confusion, axis1=-1, axis2=-2)
    union = confusion.sum(-1) + confusion.sum(-2) - tp
    return np.asarray((tp[..., 1:] / union[..., 1:].clip(min=1)).mean(-1))


def paired(candidate: np.ndarray, baseline: np.ndarray, seed: int) -> dict[str, Any]:
    n = len(candidate)
    rng = np.random.default_rng(seed)
    counts = rng.multinomial(n, np.full(n, 1 / n), size=REPS)
    indices = (REPS, 7, 7)
    x = foreground_iou((counts @ candidate.reshape(n, 49)).reshape(indices))
    y = foreground_iou((counts @ baseline.reshape(n, 49)).reshape(indices))
    iou_candidate = float(foreground_iou(candidate.sum(0)))
    iou_base = float(foreground_iou(baseline.sum(0)))
    return {
        "candidate_miou": iou_candidate,
        "reference_miou": iou_base,
        "delta": iou_candidate - iou_base,
        "ci95": np.percentile(x - y, (2.5, 97.5)).tolist(),
    }


def ece_paired(candidate: np.ndarray, baseline: np.ndarray, seed: int) -> dict[str, Any]:
    n = len(candidate)
    weights = np.random.default_rng(seed).multinomial(n, np.full(n, 1 / n), size=REPS)

    def ece(values: np.ndarray) -> np.ndarray:
        count = values[..., 0, :].sum(-1)
        return np.asarray(np.abs(values[..., 1, :] - values[..., 2, :]).sum(-1) / count.clip(min=1))

    left = (weights @ candidate.reshape(n, -1)).reshape(REPS, 3, -1)
    right = (weights @ baseline.reshape(n, -1)).reshape(REPS, 3, -1)
    return {
        "delta": float(ece(candidate.sum(0)) - ece(baseline.sum(0))),
        "ci95": np.percentile(ece(left) - ece(right), (2.5, 97.5)).tolist(),
    }


def adjust(base: np.ndarray, removed: np.ndarray, choices: list[int]) -> np.ndarray:
    conf = base.copy()
    for label, choice in enumerate(choices, start=1):
        counts = removed[:, label - 1, choice, :]
        conf[:, :, label] -= counts
        conf[:, :, 0] += counts
    return conf


def choose_suppression(base: np.ndarray, removed: np.ndarray, noptions: int) -> list[int]:
    chosen = [0] * 6
    for label in range(6):
        candidates = [chosen[:label] + [option] + chosen[label + 1 :] for option in range(noptions)]
        chosen = max(candidates, key=lambda c: foreground_iou(adjust(base, removed, c).sum(0)))
    return chosen


def grade(folds: list[dict[str, Any]], overall: dict[str, Any]) -> str:
    if all(f["delta"] >= 0.005 and f["ci95"][0] > 0 for f in folds):
        return "ADOPT"
    if overall["delta"] <= -0.005 and overall["ci95"][1] < 0:
        return "HARMFUL"
    return "NOISE"


def run_metrics(arrays: dict[str, np.ndarray]) -> dict[str, Any]:
    cm, small = arrays["cm"].sum(0), arrays["sm"].sum(0)
    diag = cm.diagonal()
    total = cm.sum(0) + cm.sum(1)
    return {
        "miou": float(foreground_iou(cm)),
        "mdice": float((2 * diag[1:] / total[1:].clip(min=1)).mean()),
        "pixel_accuracy": float(diag.sum() / cm.sum()),
        "per_class_iou": (diag[1:] / (total - diag)[1:].clip(min=1)).tolist(),
        "small_miou": float(foreground_iou(small)),
        "confusion": cm.tolist(),
        "calibration": summarize_calibration(arrays["bins"], arrays["cm"]),
    }


def read(name: str) -> dict[str, np.ndarray]:
    with np.load(OUTPUT / f"{name}.npz") as arrays:
        return dict(arrays)


def summarize() -> dict[str, Any]:
    info = json.loads((OUTPUT / "validation.json").read_text())
    order = np.random.default_rng(FOLD_SEED).permutation(len(info["images"]))
    left, right = np.array_split(order, 2)
    folds = [(left, right), (right, left)]
    names = list(CHECKPOINTS) + [f"{n}_{v}" for n in CHECKPOINTS for v in ("flip", "multi")]
    names += [f"{n}_ema" for n in CHECKPOINTS] + list(ENSEMBLES)
    arrays = {name: read(name) for name in names}
    all_metrics = {name: run_metrics(value) for name, value in arrays.items()}
    interventions = {}

    def add(name: str, reference: str, held_out: np.ndarray, choices: list[Any]) -> None:
        baseline = arrays[reference]["cm"]
        sides = [
            {**paired(held_out[report], baseline[report], FOLD_SEED + index), "setting": choice}
            for index, ((_, report), choice) in enumerate(zip(folds, choices, strict=True))
        ]
        overall = paired(held_out, baseline, FOLD_SEED + 2)
        if name in arrays:
            for index, (_, report) in enumerate(folds):
                sides[index]["ece_delta"] = ece_paired(
                    arrays[name]["bins"][report],
                    arrays[reference]["bins"][report],
                    FOLD_SEED + index,
                )
            overall["ece_delta"] = ece_paired(
                arrays[name]["bins"], arrays[reference]["bins"], FOLD_SEED + 2
            )
        interventions[name] = {
            "reference": reference,
            "folds": sides,
            "overall": overall,
            "verdict": grade(sides, overall),
        }

    for name in CHECKPOINTS:
        for variant in ("flip", "multi", "ema"):
            key = f"{name}_{variant}"
            add(key, name, arrays[key]["cm"], [variant, variant])
        held = np.empty_like(arrays[name]["cm"])
        picked = []
        for tune, report in folds:
            winner = max(
                (name, f"{name}_flip", f"{name}_multi"),
                key=lambda x: foreground_iou(arrays[x]["cm"][tune].sum(0)),
            )
            held[report] = arrays[winner]["cm"][report]
            picked.append(winner)
        add(f"{name}_crossfit_tta", name, held, picked)
    for name in ENSEMBLES:
        add(name, DEFAULT, arrays[name]["cm"], [name, name])
    held = np.empty_like(arrays[DEFAULT]["cm"])
    picked = []
    for tune, report in folds:
        winner = max(
            (DEFAULT, *ENSEMBLES),
            key=lambda x: foreground_iou(arrays[x]["cm"][tune].sum(0)),
        )
        held[report] = arrays[winner]["cm"][report]
        picked.append(winner)
    add("crossfit_ensemble_choice", DEFAULT, held, picked)
    rules = read("rules")
    base = rules["bias"][:, 0]
    # All rules share one GPU pass. Check its baseline against the previous pass.
    assert abs(foreground_iou(base.sum(0)) - all_metrics[DEFAULT]["miou"]) < 0.002
    for name, options, slot in (
        ("background_bias", BIASES, None),
        ("probability_thresholds", THRESHOLDS, 0),
        ("minimum_area", AREAS, 1),
    ):
        held = np.empty_like(base)
        rule_choices: list[Any] = []
        for tune, report in folds:
            if slot is None:
                best = max(
                    range(len(options)), key=lambda i: foreground_iou(rules["bias"][tune, i].sum(0))
                )
                held[report] = rules["bias"][report, best]
                rule_choices.append(options[best])
            else:
                removed = rules["suppression"][:, slot]
                best_choices = choose_suppression(base[tune], removed[tune], len(options))
                held[report] = adjust(base[report], removed[report], best_choices)
                rule_choices.append([options[i] for i in best_choices])
        add(name, DEFAULT, held, rule_choices)
    for label in CHECKPOINTS:
        rec = json.loads((RUNS / label / "run_record.json").read_text())
        all_metrics[label]["recorded"] = rec["best_val_foreground_miou"]
    info.pop("images")
    info.pop("errors")
    return {
        "metrics": all_metrics,
        "interventions": interventions,
        "metadata": info,
        "post_screen_ms_per_image": float(rules["screening_ms"]),
        "fold_seed": FOLD_SEED,
        "bootstrap_reps": REPS,
    }


def main() -> None:
    destination = Path("ml/datasets/reports/capstone2/accuracy_summary.json")
    destination.write_text(json.dumps(summarize(), indent=2) + "\n", encoding="utf-8")
    print(destination)


if __name__ == "__main__":
    main()
