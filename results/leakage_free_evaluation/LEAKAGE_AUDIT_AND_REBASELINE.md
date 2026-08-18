# Leakage Audit & Leakage-Controlled CNN Baseline

> **Scope note:** this document concerns the handwriting CNN screening model
> only. It reports experimental model predictions, not a medical diagnosis.
> Class names (`low_potential_dysgraphia`, `potential_dysgraphia`) are used
> exactly as provided by the dataset.

## 1. Background

A prior robustness/leakage audit (`backend/ml/analysis/robustness_audit.py` ->
`results/robustness_audit/audit_report.json`) found that the original
train/val/test split (`ml/data_prep/split_dataset.py`: stratified,
**image-level**, `sklearn.train_test_split`, seed 42, 70/15/15) had **138
cross-split image pairs** at perceptual-hash Hamming distance <=5 (out of 64
bits). Filename-level duplicate checking had passed (no identical filename
appears in two splits), but the perceptual hash -- computed after the same
polarity-normalization and autocrop steps used in production -- flagged
substantial near-duplicate overlap between splits.

This dataset has **no participant or session metadata**: filenames are a
simple per-class sequential counter (`LPD (1).jpg` ... `LPD (135).jpg`,
`PD (1).jpg` ... `PD (114).jpg`), confirmed via `ml/data_prep/inspect_dataset.py`
and documented in `DATASET.md`. A true participant-level split was therefore
not possible; this phase instead builds a **group-aware, visually-verified
near-duplicate split** as a conservative proxy.

## 2. Dataset / split findings

**Method.** The audit's own threshold (Hamming distance <=5) was treated as a
*candidate* filter, not an automatic grouping rule. Every same-class pair at
distance <=2 (26 pairs -- the highest-confidence tier of the 138 flagged
pairs) was individually opened and visually compared, cross-referencing the
legible sentence text. This dataset turns out to contain at least three
standard handwriting-copying prompts that recur across many raw images:
*"Baju itu baru dibeli oleh emak."*, *"Burung itu berada di dalam sangkar.
Sangkar baru itu milik bapa."*, and *"Saya suka bermain basikal pada waktu
lapang. Basikal itu dibeli oleh ayah saya. Roda basikal saya berwarna hijau
dan putih."*

Of the 26 inspected pairs: **22 (85%) were genuine visual duplicates/near-duplicates**
(same sentence, visually matching handwriting), and **4 (15%) were hash false
positives** -- low Hamming distance despite genuinely different sentence
content. One of these, `LPD (122).jpg` [Burung content] vs `LPD (87).jpg`
[Basikal content] at Hamming distance **0**, is almost certainly the "one
flagged exact-hash pair...manually inspected and appeared unrelated" case:
the perceptual hash is not perfect. Conversely, one genuine duplicate --
`LPD (122).jpg` vs `LPD (131).jpg`, both "Burung..." -- sits at Hamming
distance **7**, *above* the audit's own <=5 threshold, and was confirmed only
by direct visual/content comparison plus the task's own prior manual finding.

Given a measured ~15% false-positive rate even in the closest, most-trustworthy
tier, automatically extending the raw <=5 threshold to the much larger and
weaker distance-3-5 tier (the bulk of the 138 flagged pairs) was judged
unreliable and was **deliberately not done** -- doing so risks building
"groups from obviously unrelated false positives," which the project spec
explicitly warns against. **Groups were therefore built only from
individually visually-confirmed pairs**, not from raw hash-distance closure.
This is a conservative, methodologically honest choice: some probable
duplicates are left ungrouped (documented below) rather than risking
incorrect grouping.

**Result: 5 confirmed visual-duplicate groups, covering 24 of 249 raw images (~10%).**

| Group | Content | Members |
|---|---|---|
| `group_baju_01` | "Baju itu baru dibeli oleh emak." | 10 images: LPD 100, 112, 103, 118, 130, 91, 94, 19, 7, 67 |
| `group_burung_01` | "Burung itu berada di dalam sangkar..." | 5 images: LPD 131, 41, 110, 68, 122 |
| `group_basikal_01` | "Saya suka bermain basikal..." | 5 images: LPD 12, 42, 30, 87, 54 |
| `group_basikal_02` | "Saya suka bermain basikal..." | 2 images: LPD 111, 33 |
| `group_basikal_03` | "Saya suka bermain basikal..." | 2 images: LPD 132, 36 |

The remaining 225 raw images were treated as independent singleton groups.
Four confirmed false-positive pairs (`LPD (122)`/`LPD (87)`, `LPD (100)`/`LPD (113)`,
`LPD (46)`/`LPD (59)`, `LPD (55)`/`LPD (59)`) were explicitly excluded from
grouping. One pair (`LPD (53).jpg` vs `PD (97).jpg`) shares the same "Burung..."
content across *different class labels* -- an interesting data characteristic
(the same standard prompt was evidently used when collecting both classes) but
not a valid grouping candidate, since a group cannot span classes. All 138
flagged pairs, their category (confirmed / likely-unverified / possible false
positive), and rationale are recorded in `results/leakage_audit/suspicious_pairs_review.csv`
and `pair_classification.json`; a visual contact sheet of the closest pairs is
at `results/leakage_audit/contact_sheet.png`.

**Participant-level metadata was unavailable; visual near-duplicate grouping
was therefore used as a conservative proxy.** This does not prove true
participant-level independence -- only that the specific near-duplicates found
by direct inspection no longer cross a split boundary.

## 3. Leakage-controlled split

Built by `ml/data_prep/split_dataset_leakage_free.py`, using a group-aware
greedy stratified split (`ml/data_prep/group_split.py`): every one of the 230
groups (5 confirmed duplicate groups + 225 singletons) is assigned atomically
to a single split, targeting 70/15/15 with per-class deficit minimization.
Seed 42 (matches project convention), fully deterministic.

| Split | low_potential_dysgraphia | potential_dysgraphia | Total | % |
|---|---|---|---|---|
| train | 95 | 80 | 175 | 70.3% |
| val | 20 | 17 | 37 | 14.9% |
| test | 20 | 17 | 37 | 14.9% |

230 groups total (5 confirmed duplicate groups covering 24 images, 225
singletons). Actual proportions are within 0.3 percentage points of the
70/15/15 target -- group constraints did not force a meaningful deviation.
New manifest: `results/dataset_inspection/leakage_free_split_manifest.csv`
(original `split_manifest.csv` preserved, untouched). New processed dataset:
`data/processed_leakage_free/{train,val,test}/{class}/`.

## 4. Leakage verification

Run automatically by `split_dataset_leakage_free.py` before any files were
written to the manifest as final; also independently re-checked by
`ml/data_prep/group_split.py:verify_no_cross_split_leakage`, decoupled from the
split algorithm itself.

```
Exact duplicate violations: 0
Confirmed duplicate-group violations: 0
Known near-duplicate-group violations: 0
```

All checks passed on the first run.

## 5. Model training

- **Architecture**: unchanged -- `microsoft/swin-tiny-patch4-window7-224`
  (frozen backbone) + HF's own re-initialized 2-class classification head.
  Only the classifier head is trainable (1,538 / 27,520,892 parameters).
- **Preprocessing**: unchanged -- polarity normalization, autocrop-to-content,
  per-image contrast normalization, letterbox resize to 224x224, backbone-native
  mean/std normalization. Training split adds the existing mild augmentation
  (±5° rotation, ±3% translation, 97-103% scale, ±15% brightness/contrast jitter).
- **Optimizer**: Adam, lr=0.001, weight_decay=0.0001, batch size 16.
- **Epochs**: 30 configured, 30 run (no early stop triggered), early-stopping
  patience 7 on val_loss. Best checkpoint selected by lowest val_loss only
  (epoch 25, val_loss=0.5562) -- never by test-set performance.
- **Seed**: 42.
- **Trained from scratch**: a fresh classification head on the original
  pretrained backbone -- the existing `handwriting_cnn_best.pt` was never
  loaded or fine-tuned.
- **Checkpoint**: `models/cnn/handwriting_cnn_leakage_free_best.pt` (separate
  from the original `handwriting_cnn_best.pt`, which is untouched).

## 6. Old vs. new performance

| Metric | Original split (potentially leaky) | Leakage-controlled split | Delta |
|---|---|---|---|
| Accuracy | 0.8421 | 0.8649 | +0.0228 |
| Precision | 0.9231 | 0.8750 | -0.0481 |
| Recall | 0.7059 | 0.8235 | +0.1176 |
| F1 | 0.8000 | 0.8485 | +0.0485 |
| ROC-AUC | 0.8039 | 0.9529 | +0.1490 |
| Test samples | 38 | 37 | -1 |

Full machine-readable version: `results/leakage_free_evaluation/before_after_comparison.json`.

## 7. Interpretation

The leakage-controlled model did **not** perform worse than the original --
if anything, most metrics (accuracy, recall, F1, ROC-AUC) came out somewhat
higher, with precision slightly lower. This does **not** mean the leakage
finding was unimportant, and it should not be read as evidence the original
split was fine. Several honest caveats apply:

- The confirmed leakage affected a modest fraction of the dataset (24 of 249
  images, ~10%, in 5 groups), and only some of those 24 images' original
  splits actually changed under the new group-aware assignment. A leakage
  effect of this size is plausible but not guaranteed to produce a large,
  detectable accuracy drop, especially against a 37-38 image test set.
- With test sets this small, a difference of a few correctly/incorrectly
  classified images moves accuracy by multiple percentage points. The test
  sets before and after are also not the same 38 images, so this is not a
  paired comparison -- some of the swing is ordinary sampling variance from
  evaluating on a different, similarly-sized random subset.
- Because grouping here was built from directly visually-confirmed pairs only
  (not a blanket hash-threshold rule), an unknown number of additional
  same-content duplicates almost certainly remain undetected among the
  distance-3-5 pairs that were not individually inspected (documented as
  category C in `pair_classification.json`). The leakage-controlled split
  should therefore be read as **less leaky than the original, not proven
  leakage-free**.
- Both the original and leakage-controlled numbers may still be inflated by
  the acquisition/visual confound documented below (Section 8) -- that
  confound is present in both splits equally, so it does not explain the
  direction of this particular before/after difference, but it does mean
  neither number should be read as a clean measure of handwriting-content
  classification ability.

**Bottom line**: the leakage found was real and worth fixing, but on this
dataset it did not turn out to be the dominant driver of the model's
previously reported accuracy. The leakage-controlled numbers above are the
more defensible baseline going forward, precisely because they are not
inflated by the specific near-duplicates that were found and removed -- not
because they are dramatically different from the old numbers.

## 8. Remaining problems (not addressed in this phase)

- **Brightness/contrast confounding**: single raw-pixel features predict class
  label with `mean_brightness` ROC-AUC=0.811 and `contrast_std` ROC-AUC=0.812,
  using zero handwriting content. The two class folders differ systematically
  in acquisition/scan conditions (see `results/robustness_audit/audit_report.json`
  `class_confound_audit`).
- **Letterbox/padding sensitivity**: `fill_fraction=0.7` produces a 15.8%
  prediction flip rate, `fill_fraction=0.85` produces 10.5%; raw aspect ratio
  alone predicts class with ROC-AUC=0.68. Border/padding thickness may act as
  a shortcut feature.
- **Polarity dependence when normalization is bypassed**: 13.2% flip rate and
  a 7.9-point accuracy drop if the deployed polarity-normalization step is
  skipped (0% flip rate with it in place, confirming the current preprocessing
  masks this underlying sensitivity rather than resolving it).
- **Small dataset size**: 249 raw images total, 24 of them in confirmed
  duplicate groups; splits of 175/37/37 leave limited statistical power,
  especially for the test-set metrics above.
- **No external/out-of-distribution validation**: all reported numbers are
  from held-out splits of the same source dataset, not an independent sample.
- **Grouping coverage limitation** (Section 7): visual verification covered
  only the distance <=2 tier; likely additional near-duplicates remain
  undetected among the unverified distance 3-5 pairs.

## 9. Recommended next phase (not implemented here)

Per the phased roadmap (Phase 1 audit -> **Phase 2, this document** -> Phase 3
preprocessing/domain robustness -> Phase 4 augmentation/model improvements ->
Phase 5 external validation -> Phase 6 final writeup), candidates for Phase 3
include: standardizing acquisition conditions or normalizing away the
brightness/contrast confound, redesigning the letterbox/padding scheme to
remove border-thickness as a usable shortcut, and/or extending visual
duplicate-group verification to the distance 3-5 tier left unresolved here.
No architecture, preprocessing, or model changes should be made until these
are explicitly scoped and evaluated in isolation, the same way this phase
isolated the effect of leakage removal alone.

## 10. Files created / modified

See the top-level task summary for the complete list; key outputs are under
`results/leakage_audit/`, `results/dataset_inspection/leakage_free_split_manifest.csv`,
`data/processed_leakage_free/`, `models/cnn/handwriting_cnn_leakage_free_best.pt`,
and `results/leakage_free_evaluation/`.
