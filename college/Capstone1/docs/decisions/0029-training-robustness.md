# ADR 0029 — Bounded non-finite training losses

Status **ACCEPTED**

The explicit robustness flag skips non-finite loss batches before backward, retains previously accumulated finite gradients, and logs skipped counts and AMP scale each epoch. Abort at the configured consecutive limit or when the cumulative count exceeds the configured budget. Persist count history and reconstruct the epoch-indexed scheduler when restoring the raw optimizer-matched training state, EMA, optimizer, scaler and RNG.

The budget limits a recoverable failure mode. It makes no claim about convergence, corrupt inputs or exact GPU reproducibility across runtimes.
