# ADR 0021 — Define the controlled and improved arms

Accepted 2026-12-16. The controlled arm trains baseline, hybrid and SegFormer-B1 on original CarDD at 512 pixels using the common Capstone1 training recipe and seeds 42, 1337 and 2024. Each backbone keeps its documented input contract. The improved arm uses curated CarDD v2, stronger training-only augmentation, a small-instance sampling bonus and 544-pixel training. The hybrid interpolates its learned position grid at other training sizes. Validation remains at 512 pixels.

Select a single final test checkpoint by highest full-validation foreground mIoU among the nine Tier 1 runs. Resolve ties by baseline, hybrid, SegFormer order and then ascending seed. The combined improved arm and subset smoke runs carry no claim of attribution, comparative accuracy or superiority.
