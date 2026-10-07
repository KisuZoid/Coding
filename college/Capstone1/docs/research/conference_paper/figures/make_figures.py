"""Reproducible figure generation for the AutoInspect-X conference paper.

Outputs (written next to this script):

    fig_architecture.pdf  -- structure diagram of HybridSegmentation
    fig_convergence.pdf   -- validation foreground mIoU vs. epoch
    fig_summary.pdf       -- controlled two-seed mean +/- sample SD bar chart

Numeric data source: ``ml/experiments/<id>/run_record.json`` only (plus the
``model`` field of the same records for parameter counts). The architecture
diagram is hand-laid-out from ``ml/models/resnet34_unet.py`` and
``ml/models/hybrid_segmentation.py`` and contains no measured values.

Run inside the ``ai`` conda environment:

    python docs/research/conference_paper/figures/make_figures.py
"""

from __future__ import annotations

import json
import re
import statistics
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Circle  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[4]
EXPERIMENTS = REPO_ROOT / "ml" / "experiments"
OUT_DIR = Path(__file__).resolve().parent

CONTROLLED = [
    ("final60_baseline_seed42", "ResNet34-U-Net", 42),
    ("final60_baseline_seed1337", "ResNet34-U-Net", 1337),
    ("final60_hybrid_seed42", "Hybrid", 42),
    ("final60_hybrid_seed1337", "Hybrid", 1337),
]
EXPLORATORY = "final100_hybrid_seed42"

C_BASE = "#0072B2"
C_HYBR = "#D55E00"
C_BG = "#444444"

plt.rcParams.update(
    {
        "font.family": "STIXGeneral",
        "mathtext.fontset": "stix",
        "font.size": 7,
        "axes.linewidth": 0.6,
        "axes.edgecolor": "#333333",
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.5,
        "ytick.major.size": 2.5,
        "pdf.fonttype": 42,
        "savefig.facecolor": "white",
    }
)


def load_run(experiment_id: str) -> dict[str, Any]:
    path = EXPERIMENTS / experiment_id / "run_record.json"
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def params_of(run: dict[str, Any]) -> int:
    match = re.search(r"params=(\d+)", str(run["model"]))
    if match is None:
        raise ValueError(f"no parameter count in model field: {run['model']!r}")
    return int(match.group(1))


def history(run: dict[str, Any]) -> list[tuple[int, float]]:
    return [
        (int(entry["epoch"]), float(entry["val"]["foreground_miou"]))
        for entry in run.get("epochs_detail", [])
        if "val" in entry
    ]


def best_point(run: dict[str, Any]) -> tuple[int, float]:
    return int(run["best_epoch"]), float(run["best_val_foreground_miou"])


def best_epoch_val(experiment_id: str) -> dict[str, Any]:
    """Validation metrics recorded at the run's best epoch.

    Prefers ``run_record.json``. Falls back to ``best_checkpoint.pt`` for runs
    whose ``epochs_detail`` is incomplete (``final60_hybrid_seed1337`` was
    resumed, so only the three post-resume epochs were recorded there).
    """
    run = load_run(experiment_id)
    best_epoch = int(run["best_epoch"])
    for entry in run.get("epochs_detail", []):
        if int(entry["epoch"]) == best_epoch and "val" in entry:
            val = entry["val"]
            return {
                "epoch": best_epoch,
                "source": "run_record",
                "foreground_miou": float(val["foreground_miou"]),
                "foreground_mdice": float(val["foreground_mdice"]),
                "pixel_accuracy": float(val["pixel_accuracy"]),
                "per_class": val["per_class"],
            }

    import torch  # local import: only needed for incomplete run records

    checkpoint = torch.load(
        EXPERIMENTS / experiment_id / "best_checkpoint.pt",
        map_location="cpu",
        weights_only=False,
    )
    if int(checkpoint["best_epoch"]) != best_epoch:
        raise ValueError(
            f"{experiment_id}: checkpoint best epoch {checkpoint['best_epoch']} "
            f"!= run record best epoch {best_epoch}"
        )
    val = checkpoint["val"]
    return {
        "epoch": best_epoch,
        "source": "best_checkpoint",
        "foreground_miou": float(val["foreground_miou"]),
        "foreground_mdice": float(val["foreground_mdice"]),
        "pixel_accuracy": float(val["pixel_accuracy"]),
        "per_class": val["per_class"],
    }


def sample_stats(values: list[float]) -> tuple[float, float]:
    return statistics.mean(values), statistics.stdev(values)


# --------------------------------------------------------------------------
# Figure 1 -- architecture
# --------------------------------------------------------------------------


def _box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    face: str,
    edge: str,
    size: float = 6.2,
    lw: float = 0.7,
    weight: str = "normal",
) -> FancyBboxPatch:
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.0,rounding_size=1.2",
        linewidth=lw,
        edgecolor=edge,
        facecolor=face,
        mutation_aspect=1.0,
    )
    ax.add_patch(patch)
    ax.text(
        x + w / 2.0,
        y + h / 2.0,
        text,
        ha="center",
        va="center",
        fontsize=size,
        color="#111111",
        linespacing=1.25,
        weight=weight,
    )
    return patch


def _arrow(
    ax: plt.Axes,
    start: tuple[float, float],
    end: tuple[float, float],
    color: str = "#333333",
    style: str = "-|>",
    lw: float = 0.8,
    connectionstyle: str = "arc3,rad=0.0",
) -> FancyArrowPatch:
    arrow = FancyArrowPatch(
        start,
        end,
        arrowstyle=style,
        mutation_scale=7,
        linewidth=lw,
        color=color,
        shrinkA=0.5,
        shrinkB=0.5,
        connectionstyle=connectionstyle,
        zorder=3,
    )
    ax.add_patch(arrow)
    return arrow


def figure_architecture() -> None:
    """Structure diagram of ``HybridSegmentation`` (all facts from the code)."""
    fig, ax = plt.subplots(figsize=(7.16, 3.6))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 106)
    ax.axis("off")

    enc_face, enc_edge = "#dce9f7", "#2f5f98"
    dec_face, dec_edge = "#e3f1dc", "#4a7a3a"
    tra_face, tra_edge = "#ffe6cc", "#c26a12"
    fus_face, fus_edge = "#fff2cc", "#a37b00"
    io_face, io_edge = "#f4f4f4", "#333333"
    aux_face, aux_edge = "#eceff1", "#607d8b"

    # Shared row centres: skip connections are drawn as horizontal arrows.
    r1, r2, r3, r4, r5 = 91.0, 78.0, 65.0, 52.0, 39.0
    rc5 = 25.0
    bh = 10.0
    lx, lw = 3.0, 18.0
    rx, rw = 64.0, 24.0
    head_w = 33.0
    ax_enc = lx + lw / 2.0
    ax_dec = rx + rw / 2.0

    ax.text(
        13.5,
        101.0,
        "ResNet34 encoder (ImageNet-pretrained)",
        ha="center",
        va="center",
        fontsize=6.4,
        color="#1c4a80",
        weight="bold",
    )
    ax.text(
        80.5,
        101.0,
        "U-Net-style decoder (shared)",
        ha="center",
        va="center",
        fontsize=6.4,
        color="#33612b",
        weight="bold",
    )

    # --- boundary boxes -----------------------------------------------------
    _box(
        ax,
        lx,
        r1 - bh / 2.0,
        lw,
        bh,
        "Input\nRGB $512\\times512$",
        io_face,
        io_edge,
        size=6.4,
    )
    _box(
        ax,
        rx,
        r1 - bh / 2.0,
        head_w,
        bh,
        "$\\times2$ up, conv, 32 @ $512^2$\n$1\\times1$ head $\\rightarrow$ 7-class mask",
        io_face,
        io_edge,
        size=6.4,
        weight="bold",
    )

    # --- encoder stages -----------------------------------------------------
    enc_rows = [
        (r2, "s0\n64 @ $256^2$"),
        (r3, "c2\n64 @ $128^2$"),
        (r4, "c3\n128 @ $64^2$"),
        (r5, "c4\n256 @ $32^2$"),
        (rc5, "c5\n512 @ $16^2$"),
    ]
    for y, label in enc_rows:
        _box(ax, lx, y - bh / 2.0, lw, bh, label, enc_face, enc_edge, size=6.4)

    # --- decoder stages -----------------------------------------------------
    dec_rows = [
        (r2, "$\\times2$ up + cat s0\nconv, 64 @ $256^2$"),
        (r3, "$\\times2$ up + cat c2\nconv, 64 @ $128^2$"),
        (r4, "$\\times2$ up + cat c3\nconv, 128 @ $64^2$"),
        (r5, "$\\times2$ up + cat c4\nconv, 256 @ $32^2$"),
    ]
    for y, label in dec_rows:
        _box(ax, rx, y - bh / 2.0, rw, bh, label, dec_face, dec_edge, size=6.0)

    # --- deep-supervision heads --------------------------------------------
    for y, label in ((r3, "aux head\n$128^2$"), (r4, "aux head\n$64^2$")):
        _box(ax, 90.0, y - 4.0, 9.0, 8.0, label, aux_face, aux_edge, size=5.6)
        _arrow(ax, (rx + rw, y), (90.0, y), color="#607d8b", lw=0.7)

    # --- bottleneck branch --------------------------------------------------
    _box(
        ax,
        24.0,
        rc5 - bh / 2.0,
        16.0,
        bh,
        "$1\\times1$ conv\n512 $\\rightarrow$ 256",
        enc_face,
        enc_edge,
        size=6.2,
    )
    _box(
        ax,
        24.0,
        7.0,
        34.0,
        10.0,
        "Transformer bottleneck (proposed):\n"
        "$16\\times16{=}256$ tokens, 4 blocks, 4 heads, $d{=}256$\n"
        "FFN 1024, Pre-LN, GELU, dropout 0.10, 2-D pos-emb",
        tra_face,
        tra_edge,
        size=5.8,
    )
    ax.add_patch(
        Circle(
            (54.0, rc5),
            4.6,
            facecolor=fus_face,
            edgecolor=fus_edge,
            linewidth=0.9,
            zorder=4,
        )
    )
    ax.text(
        54.0,
        rc5,
        "$\\oplus$",
        ha="center",
        va="center",
        fontsize=9,
        color="#7a5b00",
        zorder=5,
    )

    # --- encoder flow -------------------------------------------------------
    _arrow(ax, (ax_enc, r1 - bh / 2.0), (ax_enc, r2 + bh / 2.0))
    for upper, lower in zip(enc_rows[:-1], enc_rows[1:], strict=True):
        _arrow(ax, (ax_enc, upper[0] - bh / 2.0), (ax_enc, lower[0] + bh / 2.0))

    _arrow(ax, (lx + lw, rc5), (24.0, rc5))
    _arrow(ax, (ax_enc, rc5 - bh / 2.0), (30.0, 17.0))

    # --- branch to fusion ---------------------------------------------------
    _arrow(ax, (40.0, rc5), (49.4, rc5))
    _arrow(ax, (54.0, 17.0), (54.0, 20.4))
    _arrow(ax, (58.6, 27.5), (68.0, 34.0))

    # --- skip connections ---------------------------------------------------
    for y, _label in enc_rows[:-1]:
        _arrow(ax, (lx + lw, y), (rx, y), color="#2f5f98", lw=0.75)
    ax.text(
        (lx + lw + rx) / 2.0,
        81.6,
        "skip connections (CNN detail)",
        ha="center",
        va="center",
        fontsize=6.0,
        color="#2f5f98",
    )

    # --- decoder flow (bottom to top) ---------------------------------------
    for below, above in ((r5, r4), (r4, r3), (r3, r2), (r2, r1)):
        _arrow(
            ax,
            (ax_dec, below + bh / 2.0),
            (ax_dec, above - bh / 2.0),
            color="#33612b",
        )

    # --- legend -------------------------------------------------------------
    legend_items = [
        (enc_face, enc_edge, "CNN path"),
        (tra_face, tra_edge, "Transformer bottleneck"),
        (dec_face, dec_edge, "decoder + skip detail"),
        (aux_face, aux_edge, "deep-supervision heads"),
    ]
    x0 = 3.0
    for face, edge, label in legend_items:
        ax.add_patch(
            FancyBboxPatch(
                (x0, 1.0),
                3.4,
                3.4,
                boxstyle="round,pad=0.0,rounding_size=0.8",
                linewidth=0.7,
                edgecolor=edge,
                facecolor=face,
            )
        )
        ax.text(
            x0 + 4.4,
            2.7,
            label,
            ha="left",
            va="center",
            fontsize=6.0,
            color="#333333",
        )
        x0 += 5.8 + 1.3 * len(label)

    fig.savefig(OUT_DIR / "fig_architecture.pdf", bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


# --------------------------------------------------------------------------
# Figure 2 -- validation convergence
# --------------------------------------------------------------------------


def figure_convergence() -> None:
    fig, ax = plt.subplots(figsize=(3.45, 2.75))

    styles = {
        "final60_baseline_seed42": (C_BASE, "-", "Baseline, seed 42"),
        "final60_baseline_seed1337": (C_BASE, "--", "Baseline, seed 1337"),
        "final60_hybrid_seed42": (C_HYBR, "-", "Hybrid, seed 42"),
        "final60_hybrid_seed1337": (C_HYBR, ":", "Hybrid, seed 1337 (partial)"),
    }

    for experiment_id, (color, style, label) in styles.items():
        run = load_run(experiment_id)
        hist = history(run)
        epochs = [epoch for epoch, _ in hist]
        values = [value for _, value in hist]
        best_epoch, best_value = best_point(run)

        complete = len(hist) >= 50
        if complete:
            ax.plot(
                epochs,
                values,
                color=color,
                linestyle=style,
                linewidth=1.1,
                label=label,
                zorder=2,
            )
            ax.plot(
                [best_epoch],
                [best_value],
                marker="*",
                markersize=6.5,
                color=color,
                markeredgecolor="white",
                markeredgewidth=0.4,
                zorder=4,
            )
        else:
            ax.plot(
                epochs,
                values,
                color=color,
                linestyle="none",
                marker="o",
                markersize=3.4,
                markerfacecolor="white",
                markeredgewidth=0.9,
                label=label,
                zorder=3,
            )
            ax.plot(
                [best_epoch],
                [best_value],
                marker="*",
                markersize=6.5,
                color=color,
                markeredgecolor="white",
                markeredgewidth=0.4,
                zorder=4,
            )

    ax.set_xlabel("Epoch")
    ax.set_ylabel("Validation foreground mIoU")
    ax.set_xlim(0, 62)
    ax.set_ylim(0.0, 0.75)
    ax.grid(True, linewidth=0.4, color="#cccccc", zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(labelsize=6.5)
    ax.legend(
        loc="lower right",
        fontsize=5.7,
        frameon=False,
        handlelength=2.2,
        borderpad=0.2,
        labelspacing=0.35,
    )

    fig.tight_layout(pad=0.3)
    fig.savefig(OUT_DIR / "fig_convergence.pdf", bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


# --------------------------------------------------------------------------
# Figure 3 -- controlled two-seed summary
# --------------------------------------------------------------------------


def figure_summary() -> None:
    metrics = {experiment_id: best_epoch_val(experiment_id) for experiment_id, _, _ in CONTROLLED}

    groups = [
        (
            "Foreground mIoU",
            [
                metrics["final60_baseline_seed42"]["foreground_miou"],
                metrics["final60_baseline_seed1337"]["foreground_miou"],
            ],
            [
                metrics["final60_hybrid_seed42"]["foreground_miou"],
                metrics["final60_hybrid_seed1337"]["foreground_miou"],
            ],
        ),
        (
            "Foreground mean Dice",
            [
                metrics["final60_baseline_seed42"]["foreground_mdice"],
                metrics["final60_baseline_seed1337"]["foreground_mdice"],
            ],
            [
                metrics["final60_hybrid_seed42"]["foreground_mdice"],
                metrics["final60_hybrid_seed1337"]["foreground_mdice"],
            ],
        ),
    ]

    fig, ax = plt.subplots(figsize=(3.45, 2.75))
    bar_w = 0.3
    x_positions = [0.0, 1.0]
    offsets = [-bar_w / 2.0 - 0.01, bar_w / 2.0 + 0.01]

    for index, (name, base_vals, hybrid_vals) in enumerate(groups):
        center = x_positions[index]
        for offset, values, color in (
            (offsets[0], base_vals, C_BASE),
            (offsets[1], hybrid_vals, C_HYBR),
        ):
            mean, sd = sample_stats(values)
            ax.bar(
                center + offset,
                mean,
                width=bar_w,
                yerr=sd,
                capsize=2.5,
                error_kw={"elinewidth": 0.8, "capthick": 0.8},
                color=color,
                edgecolor="white",
                linewidth=0.5,
                alpha=0.85,
                zorder=2,
            )
            ax.plot(
                [center + offset - bar_w / 2.0, center + offset + bar_w / 2.0],
                [mean, mean],
                color="white",
                linewidth=0.8,
                zorder=3,
            )
            for value in values:
                ax.plot(
                    [center + offset],
                    [value],
                    marker="o",
                    markersize=2.8,
                    markerfacecolor="white",
                    markeredgecolor=color,
                    markeredgewidth=0.8,
                    zorder=4,
                )
            ax.text(
                center + offset,
                mean + sd + 0.018,
                f"{mean:.4f}\n$\\pm${sd:.4f}",
                ha="center",
                va="bottom",
                fontsize=5.5,
                color="#222222",
                linespacing=1.1,
            )

    ax.set_xticks(x_positions)
    ax.set_xticklabels([name for name, _, _ in groups], fontsize=6.5)
    ax.set_ylabel("Best validation score")
    ax.set_ylim(0.0, 0.95)
    ax.grid(True, axis="y", linewidth=0.4, color="#cccccc", zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(labelsize=6.5)

    handles = [
        plt.Rectangle((0, 0), 1, 1, facecolor=C_BASE, edgecolor="white"),
        plt.Rectangle((0, 0), 1, 1, facecolor=C_HYBR, edgecolor="white"),
    ]
    ax.legend(
        handles,
        ["ResNet34-U-Net ($n{=}2$)", "Hybrid ($n{=}2$)"],
        loc="upper left",
        fontsize=5.9,
        frameon=False,
        handlelength=1.4,
        borderpad=0.2,
        labelspacing=0.3,
    )

    fig.tight_layout(pad=0.3)
    fig.savefig(OUT_DIR / "fig_summary.pdf", bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def write_summary_json() -> None:
    """Dump the exact numbers used by the figures for audit purposes."""
    payload: dict[str, Any] = {"controlled": {}, "exploratory": {}}
    for experiment_id, model, seed in CONTROLLED:
        run = load_run(experiment_id)
        best_epoch, best_miou = best_point(run)
        val = best_epoch_val(experiment_id)
        payload["controlled"][experiment_id] = {
            "model": model,
            "seed": seed,
            "params": params_of(run),
            "best_epoch": best_epoch,
            "best_val_foreground_miou": best_miou,
            "best_val_foreground_mdice": val["foreground_mdice"],
            "best_val_pixel_accuracy": val["pixel_accuracy"],
            "best_val_per_class": val["per_class"],
            "metrics_source": val["source"],
            "history_epochs": [epoch for epoch, _ in history(run)],
            "early_stopped_at": run.get("early_stopped_at"),
            "peak_vram_mb": run.get("peak_vram_mb"),
            "git_revision": run.get("git_revision"),
        }
    expl = load_run(EXPLORATORY)
    payload["exploratory"][EXPLORATORY] = {
        "seed": expl["config"]["seed"],
        "params": params_of(expl),
        "best_epoch": expl["best_epoch"],
        "best_val_foreground_miou": expl["best_val_foreground_miou"],
        "completed": expl.get("completed"),
        "record_status": expl.get("record_status"),
    }
    (OUT_DIR / "figure_data.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    figure_architecture()
    figure_convergence()
    figure_summary()
    write_summary_json()
    for name in (
        "fig_architecture.pdf",
        "fig_convergence.pdf",
        "fig_summary.pdf",
        "figure_data.json",
    ):
        path = OUT_DIR / name
        print(f"{name}: {'ok' if path.exists() else 'MISSING'} ({path.stat().st_size if path.exists() else 0} bytes)")


if __name__ == "__main__":
    main()
