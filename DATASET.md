# Dataset: Potential Dysgraphia Handwriting Dataset

> **Classification task:** potential dysgraphia vs low potential dysgraphia.
> This is a handwriting-based **research classification task**, not a medical
> diagnosis. Class names are used exactly as provided by the dataset — they
> are never renamed or reframed as "dyslexia" or any other condition.

## Source & location

- Local folder name on disk: `data/raw/Dataset_Dysgraphia_Handwriting/`
  (the folder is named differently from "Potential Dysgraphia Handwriting
  Dataset" but contains the expected class structure).
- Class subfolders: `Low Potential Dysgraphia/`, `Potential Dysgraphia/`.
- `data/raw/` is never modified, moved, renamed, or deleted by any script in
  this project — all preparation scripts only *read* from it and *copy* into
  `data/processed/`.

## Inspection results

Produced by `python -m ml.data_prep.inspect_dataset` (backend/, venv active).
Full machine-readable output: `results/dataset_inspection/inspection_report.json`.
Sample grid: `results/dataset_inspection/sample_grid.png`.

| | Low Potential Dysgraphia | Potential Dysgraphia | Total |
|---|---|---|---|
| Images | 135 | 114 | **249** |
| Format | JPEG | JPEG | |
| Color mode | Grayscale (`L`) | Grayscale (`L`) | |
| Width (min/max/mean) | 396 / 1377 / 1020px | 700 / 1434 / 1174px | |
| Height (min/max/mean) | 55 / 360 / 156px | 77 / 448 / 195px | |
| Corrupt files | 0 | 0 | 0 |

Notable characteristics discovered by inspecting actual pixels (not assumed):
- Every image has a **distinct resolution** — these are variable-size
  handwriting *line crops*, not fixed-size page scans. Aspect ratios range
  from roughly 7:1 to 25:1 (wide/short).
- Images are **inverted scans**: white ink on a black background, not the
  more typical black-on-white. Preprocessing was designed around this (see
  below); `configs/model_config.yaml`'s `cnn.invert_to_dark_on_light` exists
  as an opt-in switch if a future dataset needs standard polarity.
- Class distribution is mildly imbalanced (54% / 46%) — handled with a
  class-weighted training loss, not oversampling.

## Participant IDs: not determinable

Filenames follow a simple per-class sequential counter: `LPD (1).jpg` ...
`LPD (135).jpg`, `PD (1).jpg` ... `PD (114).jpg`. Every index is unique within
its class, there is no repeated or shared key across any two files (e.g. no
`_a`/`_b` suffixes), and there is no accompanying metadata file (no CSV, no
participant list).

**Conclusion:** the numbering reflects file order, not confirmed participant
identity. It is not possible, from this dataset as provided, to determine
whether any two images came from the same participant. Per the project
requirement, **no participant IDs were invented.**

**Consequence:** the train/val/test split is performed at **image level**
(stratified by class, not by participant), using
`python -m ml.data_prep.split_dataset`. This is the documented limitation:
if, contrary to the filename evidence, some participants did contribute
multiple images, an image-level split could theoretically place samples from
the same participant in different splits. There is no way to detect or
correct for this given the information available in the dataset.

## Split methodology

- Stratified image-level split, ~70/15/15 (train/val/test), fixed seed (42).
- Implementation: `sklearn.model_selection.train_test_split`, applied twice
  (train vs. holdout, then holdout split into val/test), stratified by class
  both times.
- No oversampling of the validation or test sets. No synthetic duplication.
- Full split manifest (participant_id column present but empty/documented,
  filename, original path, processed path, class label, split) saved to
  `results/dataset_inspection/split_manifest.csv`.

Actual split produced (verified, not assumed):

| split | low_potential_dysgraphia | potential_dysgraphia | total |
|---|---|---|---|
| train | 94 | 80 | 174 (69.9%) |
| val | 20 | 17 | 37 (14.9%) |
| test | 21 | 17 | 38 (15.3%) |

Leakage check (same filename appearing in more than one split): **PASS, none
found.**

`data/processed/` is a derived artifact — re-running `split_dataset.py` wipes
and regenerates it deterministically from `data/raw/` + the fixed seed.

## Preprocessing

Shared by training (val/test), evaluation, and live inference (`ml/cnn/preprocessing.py`):

1. Decode, convert to RGB (3-channel, required by the pretrained backbone).
2. **Polarity normalization**: auto-inverts images whose background looks light (mean
   brightness > 127) so real-world photos (dark ink on light paper) reach the model in the
   same polarity as the training scans (light ink on a dark background), instead of assuming
   every upload already matches the training convention.
3. **Autocrop to content**: crops to the bounding box of non-background pixels, trimming empty
   page margins/background from a full-page or paragraph photo closer to the tight line-crop
   framing of the training images (not a full fix for multi-line photos, just a reduction in
   the composition gap).
4. **Letterbox resize**: resize preserving aspect ratio, then pad to a square
   canvas (224×224) with black padding — chosen instead of a naive squash-resize
   specifically because of the extreme aspect-ratio variation noted above;
   squashing would distort stroke proportions, which are meaningful for this task.
5. Normalize using the configured backbone's own mean/std (sourced from its Hugging Face
   `AutoImageProcessor`, not hardcoded — see `configs/model_config.yaml`'s `cnn.hf_checkpoint`).
6. No denoising — the source images are already clean digital scans (confirmed
   during inspection), and smoothing risks blurring the stroke-level
   irregularity that is the actual classification signal.

## Augmentation (training split only)

Mild, deliberately conservative — handwriting orientation/structure is
meaningful, so no flips and nothing aggressive:
- Random rotation: ±5°
- Random translation: ±3%
- Random scale: 97%–103%
- Brightness/contrast jitter: ±15%

Validation, test, and live inference use the **same non-augmented transform**
(`build_eval_transform`), so a served prediction is preprocessed identically
to how the model was evaluated.

## Leakage audit and leakage-controlled split

A later perceptual-hash audit (`ml/analysis/robustness_audit.py`) found 138
cross-split image pairs at Hamming distance ≤5, indicating the image-level
split above may place near-identical handwriting samples in different splits
despite passing the filename-level check. A group-aware, visually-verified
leakage-controlled split was subsequently built
(`ml/data_prep/split_dataset_leakage_free.py`) and a new baseline model
retrained and evaluated on it. See
`results/leakage_free_evaluation/LEAKAGE_AUDIT_AND_REBASELINE.md` for the full
findings, method, and before/after comparison. The original split above and
`handwriting_cnn_best.pt` remain unmodified for reproducibility.

## Candidate public datasets (for future/comparative work — not fetched)

Documented in `data/README.md` for literature-review purposes; not used for
this training run since a dataset was already provided.
