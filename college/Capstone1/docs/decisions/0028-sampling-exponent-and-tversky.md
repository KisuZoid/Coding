# ADR 0028 — Sampling exponent and Tversky screens

Status **ACCEPTED**

Apply the exponent to the existing image sampling weights. Zero gives uniform probability with replacement and one preserves the existing weighted law. Retain the existing shuffled no-replacement switch for compatibility. Add independently recorded loss weight caps and optional foreground Tversky/Focal-Tversky with configurable false-positive and false-negative costs. Compare one change at a time against the fixed control, with held-out paired evidence.

Measured exposure is the count of sampled images containing a class. It establishes neither gradient exposure nor a causal gain in crack recall.
