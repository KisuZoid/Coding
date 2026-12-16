# ADR 0017 — Bounded SegFormer-B1 fine-tuning on CarDD

Accepted 2026-12-14. Trial settings are experimental assumptions. Results await execution on Colab.

## Budget and design

Use the pretrained SegFormer-B1 selected in ADR 0016 to screen a reference recipe plus four one-factor changes. Fix seed 42, physical and effective batch four, accumulation one, AMP, four epochs and one warmup epoch followed by cosine decay. Each trial uses the same seeded sample of 512 official training images, shuffled with augmentation. The maximum is 128 optimizer steps per epoch, 512 per trial and 2,560 for the sweep. The limited training set uses ordinary shuffle. Class-loss weights are derived once from the full official training split at the reference 512×512 scale.

The reference encoder/head peak rates are 0.0001/0.0003, AdamW decay is 0.0001, the Dice/Focal mix is 0.50/0.50, and training resolution is 512×512. Test half of both peak rates together to retain their 1:3 ratio, tenfold weight decay, a 0.70/0.30 Dice/Focal mix, and 384×384 training resolution in four independent trials. The smaller size tests training scale within the existing input-memory budget. The objective applies the same mix at every output scale, with the ADR 0013 deep-supervision coefficients. Each trial starts independently from the packaged ImageNet weights. External datasets are outside this study.

## Model selection and provenance

Rank by the best EMA validation foreground mIoU over the four epochs, using all official validation images on the same 512×512 evaluation grid. Keep the test split frozen. Ties retain plan order, beginning with the reference. Single-seed subset results are exploratory. The confirmatory experiment requires a separate full-data multi-seed run.

The launcher identifies every trial with the versioned sweep ID and a distinct label. The trainer serializes the full training config, both loss coefficients, fixed objective settings, optimizer and schedule, effective sampling, AMP, validation size and metric, actual split counts, epoch history and source revision. Run records and registry entries carry exploratory status. The Colab archive includes the launcher and this decision. Completed trials can be reused from the same recipe and bundle on a later Colab session.
