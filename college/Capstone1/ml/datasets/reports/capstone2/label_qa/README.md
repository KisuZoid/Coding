# Training annotation review

Review the contact sheets in order. They show 279 unique official **training** images, up to 30 per sheet. Green outlines are the existing CarDD polygons for the flagged classes. The CSV has one row per flagged class and reports the image ID, annotated class and disagreement score. A large score identifies a review candidate.

Enter any reviewed choices in the parent `label_overrides.json` list. Supply `image_id`, `action`, `reviewer` and ISO-format `date`. Review actions are `keep`, `drop`, `ignore_region` and `replace_mask_path`. For the last two add `source: "human"` and `replace_mask_path` pointing at a human-authored native-resolution NumPy array relative to the JSON file. An ignore mask uses 1 for ignored pixels and 0 elsewhere. A replacement mask uses class IDs 0–6. Original CarDD annotations remain the source archive.
