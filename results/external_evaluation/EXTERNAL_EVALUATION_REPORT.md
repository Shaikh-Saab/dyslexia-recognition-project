# Phase 4: External Domain Evaluation & Framing/Preprocessing Analysis

> **Scope note:** this document concerns the handwriting CNN screening model
> only. All outputs are experimental/preliminary risk indicators and model
> predictions, not a medical diagnosis. Class names (`low_potential_dysgraphia`,
> `potential_dysgraphia`) are used exactly as provided by the dataset.

Model used throughout: the frozen leakage-controlled checkpoint,
`models/cnn/handwriting_cnn_leakage_free_best.pt`. Not retrained, not
fine-tuned, weights and decision threshold unchanged. Preprocessing
(`ml/cnn/preprocessing.py`) unchanged. The 60 external images were used for
evaluation only — never added to training, never used to tune anything.

## 1. Executive Summary

The dominant finding of this phase is **not** ink color, brightness, or
contrast — all three were measured and shown to have little to no effect on
this model. It is a **fundamental content-scale mismatch**: the training
dataset consists of tightly-cropped *single lines* of handwriting (mean
aspect ratio 7.4, ~3.6 estimated lines), while the real external images are
*full notebook-page photos* (mean aspect ratio 1.3, ~17 estimated lines).
When a 17-line page is letterboxed into the same 224×224 canvas built for a
single line, individual letters shrink to a few pixels and become visually
illegible — confirmed directly in `preprocessed_comparison_grid.png`. This
plausibly explains both why letterbox-fill-fraction sensitivity is roughly
3x higher on external images than internal ones (15.5% vs. 5.4% flip rate)
and why the model predicts `potential_dysgraphia` at high confidence on the
large majority of external images regardless of which folder they came from
(85.7% of `normal/`-folder images, 100% of `potential_dysgraphia/`-folder
images). A confirmed pre-existing checkpoint-selection bug was fixed and
verified; live and offline inference are confirmed to produce identical
predictions end-to-end.

## 2. External Dataset Description

60 images (30 `normal/`, 30 `potential_dysgraphia/`) at
`data/external_eval/white_background_black_ink/`. No metadata exists — the
only label signal is folder placement. Full inventory:
`DATASET_INVENTORY.md`. Key findings: 2 confirmed exact-duplicate pairs
(excluded from aggregate statistics only, never deleted); 3
printed/typeset images and 1 font-rendered placeholder image misfiled as
`normal/` handwriting; visible evidence (a tutorial-account watermark on 3
images, a forum username signature, a self-reported non-clinical dysgraphia
mention) that both folders were informally curated by visual resemblance
rather than a documented labeling protocol. **Per this evidence and explicit
user confirmation, folder labels are treated as uncertain**: this report does
not compute accuracy/precision/recall/F1/ROC-AUC as a validated external
performance measure (Section 6). No participant metadata exists;
participant-level independence could not be verified.

## 3. Internal Baseline

Re-ran the production pipeline on `data/processed_leakage_free/test/` (37
images): **accuracy 86.49%, precision 87.50%, recall 82.35%, F1 84.85%,
ROC-AUC 95.29%** — reproduced exactly (max metric difference 0.0), confirming
the reference point before any external analysis proceeded.

## 4. Website Pipeline Verification

- **Checkpoint**: `resolve_checkpoint_path()` resolves to
  `handwriting_cnn_leakage_free_best.pt` — confirmed, not assumed. (This was a
  known-fixed issue from Phase 3; reverified here, not silently re-changed.)
- **End-to-end verification**: 5 representative external images were sent
  both directly through `ml.cnn.inference.predict_image` and through an
  in-process `TestClient` call to the real `POST /assess/handwriting`
  endpoint. **All 5 predictions and confidences matched exactly** between the
  two paths. The website is confirmed to be using the intended
  leakage-controlled checkpoint and identical preprocessing to offline
  evaluation.

## 5. External Predictions

All 60 images were run through the production pipeline; full per-image
results in `predictions.csv`. All preprocessing succeeded (0 failures,
including on the 3 printed/typeset images and the font-rendered
placeholder — the model produces *a* prediction on non-handwriting content
too, since nothing in the pipeline detects that distinction; see Section 12).

## 6. External Performance

**External accuracy was not calculated because reliable ground-truth labels
were unavailable** (Section 2). Instead, Section 5's predictions are
described by folder group only:

| Group | n | Mean probability | % predicted potential_dysgraphia |
|---|---|---|---|
| `normal/` | 28 | 0.727 | 85.7% |
| `potential_dysgraphia/` | 30 | 0.876 | 100% |

This is a **descriptive group comparison, not a validated accuracy measure**.
If folder labels were taken at face value, this would look like very poor
discrimination (the model predicts the positive class for the large majority
of *both* groups). Given the domain-shift evidence in Sections 7-11, the more
defensible reading is that the model is responding to the external images'
shared visual characteristics (full-page photos, not the labels), not
successfully distinguishing the two folders. This is discussed further in
Section 13.

## 7. Internal vs. External Image Statistics

| Feature | Internal test | External |
|---|---:|---:|
| Mean width | 1044.8 px | 966.7 px |
| Mean height | 162.9 px | 964.4 px |
| Mean aspect ratio | 7.44 | 1.27 |
| Mean brightness (raw, stored polarity) | 24.0 | 194.6 |
| Mean contrast (std) | 73.0 | 38.8 |
| Mean content fraction (post-autocrop) | 0.83 | 0.999 |

The aspect-ratio gap (7.44 vs. 1.27) is the standout figure: internal images
are wide, short single lines; external images are near-square full-page
photos. The brightness gap (24.0 vs. 194.6) simply reflects the known,
already-handled polarity difference (dark-background training scans vs.
white-paper photos). Content fraction near 1.0 for external images confirms
autocrop finds almost no blank margin to trim on a full page filled edge to
edge, unlike the internal line-crops which retain some margin (0.83).

## 8. Preprocessed Image Comparison

`raw_comparison_grid.png` / `preprocessed_comparison_grid.png` show internal
and external examples side by side, before and after the full production
pipeline. **After preprocessing, the two domains do *not* look similar.**
Internal images remain large and legible (a single line filling most of the
224-pixel width). External images — being multi-paragraph photos — are
shrunk so far that individual letters collapse into a few pixels of
texture, effectively illegible even to a human looking at the same 224×224
tensor the model receives. This directly supports **CASE C** (external images
remain substantially different after preprocessing → preprocessing redesign
is a strong Phase 5 candidate), specifically around content scale, not
ink color or polarity (which do converge well — see Sections 10-11).

## 9. Framing / Cropping Sensitivity

| Perturbation | Flip rate | Mean prob. shift |
|---|---|---|
| Extra margin (+30%) | 5.2% | 0.059 |
| Trim right/bottom 5% | 3.4% | 0.058 |
| Trim left/top 5% | 5.2% | 0.051 |
| Tighter framing, 5% all sides | 5.2% | 0.073 |

Comparable in magnitude to Phase 3's internal-test numbers (0-16.2%) — framing
perturbations alone are not dramatically worse on external images than
internal ones, though max single-image probability swings reach 0.33-0.40.

## 10. Letterbox Sensitivity

| Fill fraction | Flip rate (external) | Flip rate (internal, Phase 3) |
|---|---|---|
| 0.70 | **15.5%** | 5.4% |
| 0.85 | 3.4% | 5.4% |
| 1.00 (production default) | 0.0% | 0.0% |

At fill_fraction 0.70, external images are **roughly 3x more sensitive** than
internal test images. Combined with Section 8's visual finding, this is
consistent with external images already sitting closer to an "illegibility
cliff" at the default fill fraction — shrinking them further pushes more of
them across a prediction-changing threshold than it does for internal
single-line images, which have more resolution headroom to begin with.

## 11. Content Scale / Density

| | Internal | External |
|---|---:|---:|
| Estimated line count (row-wise ink-density projection, no OCR) | 3.6 ± 2.3 | **16.9 ± 12.1** |

External images average **~4.7x more estimated lines** than internal training
images. This is the most direct, quantified confirmation of the Section 1/8
finding: the model was trained on single-line crops and is being asked to
process full-page, multi-paragraph photos through the same fixed-size
pipeline.

## Ink Color / Color Confound (Phase 4 Extension)

- **Class × ink-color balance** (heuristic classification from foreground-pixel
  RGB, no OCR): `normal/` skews blue/other (13 blue, 12 other, 3 black-or-gray
  of 28); `potential_dysgraphia/` skews black/gray (22 black-or-gray, 3 blue,
  5 other of 30). **This is a real class/ink-color imbalance** — a potential
  *dataset-construction* confound (e.g., pencil is more common in younger
  children's schoolwork, which dominates the `potential_dysgraphia/` folder).
- **Preprocessing neutralization verified empirically** (not just read from
  code): `_normalize_contrast` was confirmed, via a direct pixel-level R==G==B
  check on both a black-ink and a blue-ink sample, to already collapse every
  image to a grayscale-derived representation *before* the letterbox/model
  stage.
- **Controlled experiment** (original color vs. explicit grayscale vs.
  grayscale+autocontrast, all through the full production pipeline, n=58):
  grayscale vs. original flip rate **0.0%**; color-normalized vs. original
  flip rate **0.0%** (mean probability shift 0.007, negligible). **Ink color
  provably does not affect this model's predictions** — the class/ink-color
  imbalance noted above is a data-construction characteristic to be aware of,
  not something the CNN itself is shown to exploit.

## 12. Individual Case Analysis

Labels are uncertain, so no image below is called a "failure" — these are
behavioral examples only:

- **Highest-confidence `potential_dysgraphia/`-folder prediction**:
  `dysgraphia_26.png`, predicted `potential_dysgraphia` at 99.6% confidence.
- **Highest-confidence `normal/`-folder prediction** (i.e., most confidently
  predicted `low_potential_dysgraphia`): `Normal_3.jpg`, at 68.9% confidence —
  notably, one of only 4 of 28 `normal/`-folder images predicted low at all.
- **Most borderline prediction**: `Normal_11.jpg`, 51.4% confidence — a
  genuine near-tie.
- **Flagged non-handwriting example**: `Normal_1.jpg` (a printed book page,
  not handwriting) was predicted `potential_dysgraphia` at **93.2%
  confidence**. Nothing in the current pipeline detects that this input isn't
  handwriting at all — the OCR text-detection gate passes it (printed text is
  easily detected as text), and the CNN produces a fully confident, entirely
  meaningless prediction on non-handwriting content. This is a real, concrete
  risk for the live website: a user photographing the wrong kind of document
  would receive a confident but meaningless result today.

## 13. Main Findings

**Does the model generalize from the published dataset to the type of
handwriting images the website is intended to receive?** Based only on what
was measured:

- **Preprocessing/pipeline correctness is not the problem.** The live website
  is confirmed to use the correct checkpoint and produces byte-for-byte
  identical predictions to offline evaluation (Section 4).
- **Ink color and (per Phase 3) brightness/contrast are not meaningful
  sensitivities of this model** (Section 11, Phase 3 Sections 4-5) — despite
  being real dataset-construction characteristics worth documenting, they are
  not shown to drive prediction behavior.
- **Content scale is the best-supported explanation for poor real-world
  behavior.** External images are ~4.7x denser (line count) and have a
  fundamentally different aspect ratio than anything the model was trained
  on. After the current preprocessing, external images are visually
  degraded to the point of near-illegibility in the 224×224 representation
  the CNN actually sees (Section 8) — a plausible, direct mechanistic
  explanation for why the model defaults toward one class (`potential_dysgraphia`)
  on the large majority of external images regardless of folder (Section 6),
  and why letterbox-fraction changes are amplified on external images
  (Section 10).
- This supports **CASE C** (external images remain substantially different
  after preprocessing) most strongly, with **CASE D** (content-scale/density
  mismatch) as essentially the same finding viewed through a different lens.
  **CASE A does not apply** (no live/offline mismatch). **CASE B** applies
  only to the polarity/ink-color dimension specifically, not to content scale.

## 14. Limitations

- **Label reliability**: folder labels are self-declared with no documented
  protocol; Section 6's group comparison is descriptive, not a validated
  accuracy measure, and should not be read as either confirming or refuting
  the model's real-world diagnostic value.
- **Sample size**: 58 independent external images (after excluding 2 exact
  duplicates) is small; individual percentages in Sections 6, 9, 10 correspond
  to only a handful of images each.
- **Participant independence unverified**: no metadata exists; at least 2
  confirmed and several suspected near-duplicates/same-source images reduce
  effective independence further (Section 2, `DATASET_INVENTORY.md`).
- **Source/provenance heterogeneity**: at least 3 `normal/`-folder images are
  not handwriting at all, and 3 more come from a single tutorial account —
  the 30 "normal" images are not 30 independent, representative samples.
- **No clinical validation of any kind** has been performed at any phase of
  this project; all outputs remain experimental screening predictions.
- **Dataset acquisition confounds** identified in Phase 1 (brightness/contrast
  ROC-AUC 0.81) remain present in the original training data and are not
  addressed by this phase.

## 15. Phase 5 Recommendation

**Do not implement yet** — recommending only. Based on the evidence above:

**OPTION B/C (content-scale-aware preprocessing) is the best-supported
candidate.** Specifically: investigate whether the letterbox/framing logic
can adapt to multi-line input (e.g., detecting and cropping to a single
representative line, or resizing to preserve a minimum per-character pixel
resolution regardless of total line count) before deciding on a specific
redesign. This should be evaluated as its own isolated experiment, the same
way Phase 2 isolated leakage and Phase 3/4 isolated preprocessing robustness.

**OPTION E (acquire more representative labeled external data) is a
necessary parallel step**, independent of any preprocessing change: a
credible external evaluation (documented protocol, verified handwriting
content, known provenance) is needed before any external "performance"
number can be trusted at all.

**Not recommended as a priority**: ink-color-specific preprocessing changes
(Section: Ink Color) — proven not to matter to this model. Architecture
changes (**OPTION F**) are not supported by any evidence gathered in Phases
1-4; the observed behavior is well-explained by data/preprocessing factors
without needing to invoke the model architecture itself.

## 16. Files Created / Modified

**New**: `backend/ml/analysis/external_evaluation.py`;
`results/external_evaluation/{audit_report.json, EXTERNAL_EVALUATION_REPORT.md,
dataset_inventory.json, DATASET_INVENTORY.md, predictions.csv,
content_type_review_grid.png, raw_comparison_grid.png,
preprocessed_comparison_grid.png, prediction_distribution.png,
framing_sensitivity.png, letterbox_sensitivity.png,
image_statistics_comparison.png}`.

**Modified**: `backend/ml/analysis/perturbation_utils.py` (added
`trim_edges_left_top`, `tighter_framing`, `adjust_brightness`,
`adjust_contrast`, `resize_raw`, moved from `domain_shift_audit.py`),
`backend/ml/analysis/domain_shift_audit.py` (imports the moved helpers
instead of defining them inline; behavior unchanged, re-verified via clean
import).

**Never touched**: `data/external_eval/` source images (read-only throughout —
duplicates and non-handwriting images flagged, never deleted/moved/renamed),
CNN architecture/weights, decision threshold, `ml/cnn/preprocessing.py`
function bodies, `frontend/`, `ml/nlp/`, `ml/fusion/`, training data.
`backend/.env` was reverified (not re-changed) — already correctly set to the
leakage-controlled checkpoint from Phase 3.

## 17. Test Results

`cd backend && python -m pytest tests -v`: **21 passed, 1 failed** — identical
to the Phase 3 result. The failure
(`test_assess_handwriting_returns_valid_response_shape`) is the same
pre-existing, already-diagnosed issue (the OCR gate correctly rejects a
content-free synthetic test fixture, before CNN inference is ever reached) —
unaffected by anything in this phase, confirmed unchanged.
