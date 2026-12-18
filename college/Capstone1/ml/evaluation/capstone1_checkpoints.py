"""Hash-pinned Capstone1 checkpoints approved for local study."""

import hashlib
from collections.abc import Mapping
from pathlib import Path

import torch

CHECKPOINTS = {
    "final60_baseline_seed42": "15250984d94d96fe2c69d3d730d2325550543b418543d6a5affbe43a628a3a55",
    "final60_baseline_seed1337": "a85e4728410655d8fa6d0106cbea0d31382f2b485b63a48b3aa69ec503d16c88",
    "final60_hybrid_seed42": "0594465317dc70d9ca75d85241a1321b1c209da2833b9b600adb4407e3f6cfc5",
    "final60_hybrid_seed1337": "c858575c64dd664530c12c4273615647a9027292c698a660172b1184e9a8b296",
    "final100_hybrid_seed42": "53821c7835ce4a005d02f7a085c0d86d09fb314a2f4b45daa21aefe1d5711644",
}
DEFAULT = "final60_hybrid_seed42"
ENSEMBLES = {
    "baseline_seeds": ("final60_baseline_seed42", "final60_baseline_seed1337"),
    "hybrid_seeds": ("final60_hybrid_seed42", "final60_hybrid_seed1337"),
    "baseline_hybrid": ("final60_baseline_seed42", DEFAULT),
    "all_four": tuple(CHECKPOINTS)[:4],
}


ADOPTED_ENSEMBLES = ("hybrid_seeds", "baseline_hybrid", "all_four")
ADOPTED_MULTISCALE = (
    "final60_baseline_seed1337",
    "final60_hybrid_seed42",
    "final60_hybrid_seed1337",
    "final100_hybrid_seed42",
)
MULTISCALE_SCALES = (0.75, 1.0, 1.25)


def verify_checkpoint(path: Path, label: str) -> None:
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != CHECKPOINTS[label]:
            raise ValueError(f"Checkpoint SHA-256 mismatch: {label}")


def restore_ema_shadow(model: torch.nn.Module, checkpoint: Mapping[str, object]) -> int:
    """Restore EMA parameters together with the checkpoint's original buffers."""
    ema_state = checkpoint.get("ema_state")
    shadow = ema_state.get("shadow") if isinstance(ema_state, Mapping) else None
    state = checkpoint.get("model_state")
    if not isinstance(shadow, Mapping) or not shadow or not isinstance(state, Mapping):
        raise ValueError("Checkpoint lacks a usable EMA shadow and model state")

    parameters = dict(model.named_parameters())
    unexpected = shadow.keys() - parameters.keys()
    missing = {name for name, param in parameters.items() if param.requires_grad} - shadow.keys()
    if missing or unexpected:
        raise ValueError(
            f"Incomplete EMA parameter mapping: missing={sorted(missing)}, "
            f"unexpected={sorted(unexpected)}"
        )
    model.load_state_dict({**state, **shadow}, strict=True)
    return len(shadow)


class SoftmaxEnsemble(torch.nn.Module):
    """Return log probabilities for an equal-weight average of member softmax outputs."""

    def __init__(
        self, models: list[torch.nn.Module], temperatures: list[float] | None = None
    ) -> None:
        super().__init__()
        self.models = torch.nn.ModuleList(models)
        self.temperatures = temperatures if temperatures is not None else [1.0] * len(models)
        if len(self.temperatures) != len(models):
            raise ValueError("Expected one temperature per ensemble member")

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        probabilities = []
        for model, temperature in zip(self.models, self.temperatures, strict=True):
            output = model(x)
            logits = output[0] if isinstance(output, tuple | list) else output
            probabilities.append((logits.float() / temperature).softmax(1))
        return torch.stack(probabilities).mean(0).clamp_min(1e-30).log()


class MultiscaleFlip(torch.nn.Module):
    """Average logits for three scales and two orientations at reference size."""

    def __init__(self, model: torch.nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        from torch.nn.functional import interpolate

        height, width = x.shape[-2:]
        views = []
        for scale in MULTISCALE_SCALES:
            resized = x
            if scale != 1:
                dimensions = (round(height * scale), round(width * scale))
                resized = interpolate(x, size=dimensions, mode="bilinear", align_corners=False)
            for flip in (False, True):
                output = self.model(resized.flip((-1,)) if flip else resized)
                logits = output[0] if isinstance(output, tuple | list) else output
                logits = logits.float()
                if scale != 1:
                    logits = interpolate(
                        logits, (height, width), mode="bilinear", align_corners=False
                    )
                views.append(logits.flip((-1,)) if flip else logits)
        return torch.stack(views).mean(0)
