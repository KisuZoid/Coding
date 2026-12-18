# ADR 0026 — Small-damage metrics

Status **ACCEPTED**

Preserve legacy small-damage foreground mIoU as a named continuity measure. Report per-class small-instance pixel recall, detection at half coverage, small-component precision and fixed-grid size-domain IoU alongside it. Determine cutoff areas from training annotations only. The legacy score includes predicted damage outside small truth and the size-domain measure explicitly restricts support. [Definitions](../review/small_damage_metric.md)

These metrics characterize rasterized annotations and predictions. They make no claim about calibrated physical area or object-level performance under a different detection definition.
