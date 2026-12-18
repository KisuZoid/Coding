# ADR 0024 — Serve a provenance-tracked EMA derivative

Status **PROPOSED**

The archived raw hybrid is the served default. The validation protocol used EMA, and restoration from the verified archive recovers its recorded result. If approved, derive a new checkpoint under the git-ignored `weights/serving/final60_hybrid_seed42_ema/` path. Copy the unchanged buffers and replace parameter values using the saved EMA shadow. Record the source and derived SHA-256, architecture, state coverage, data and split, Git revision, and validation reproduction in a sidecar before considering a serving switch. Keep the existing checkpoint immutable.

The reproduced validation score establishes restoration of historical evaluation behavior. The proposal makes no claim of new Capstone1 accuracy, test performance, or production approval.
