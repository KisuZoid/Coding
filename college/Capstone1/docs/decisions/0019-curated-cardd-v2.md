# ADR 0019 — Curate CarDD training metadata

Accepted 2026-12-16. Correct 25 discrepant COCO area fields in a derived training manifest using polygon area. Preserve all image memberships, polygons, categories and held-out annotation bytes. The source masks are REAL GROUND TRUTH. Corrected metadata area is a DERIVED FEATURE in source-image pixel units.

All three external candidates are excluded from the control and improved arms. A separate optional exploratory view retains 558 deduplicated images for exactly mapped dent, scratch and tire-flat labels, treated as WEAK LABEL. It preserves the same held-out splits. The hash threshold is a perceptual heuristic and its labels carry no claim of semantic validation or endpoint performance.
